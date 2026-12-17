"""Frontier Stereo: plays music from a folder on your PC, with stereo buttons inside EVE Frontier.

The music plays on your PC only. The buttons show in the game's GHOST PROTOCOL window (CCP's own interface for
outside programs); nothing touches the chain or the game servers beyond what Ghost Protocol itself does.

Run:   py stereo.py            (first run asks for a music folder)
       py stereo.py --pick     (choose another folder)
In-game chat (your own lines only): !stereo (show buttons again), !next, !prev, !pause, !play, !vol 50,
!shuffle, !folder (pick another folder), !quit (stop the stereo).
It runs without a window and stops by itself when the game closes. Log: %APPDATA%\\FrontierStereo\\stereo.log
No Python packages needed: audio goes through Windows' own MCI player (MP3, WAV, WMA, M4A).
"""
import ctypes, json, os, queue, random, subprocess, sys, threading, time

PROGRAM = "stereo"
SCOPES = "player,chat"
EXTS = (".mp3", ".wav", ".wma", ".m4a")
CFG_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "FrontierStereo")
CFG_FILE = os.path.join(CFG_DIR, "config.json")
DEFAULT_EXE = r"C:\CCP\EVE Frontier\stillness\bin64\ghostprotocol.exe"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0


LOG_FILE = os.path.join(CFG_DIR, "stereo.log")


def log(*a):
    line = " ".join([time.strftime("%Y-%m-%d %H:%M:%S")] + [str(x) for x in a])
    if sys.stdout:  # None in the windowless exe
        try: print(line, flush=True)
        except Exception: pass
    try:
        os.makedirs(CFG_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def message(text, title="Frontier Stereo"):
    """A plain Windows message box (the exe has no window to print to)."""
    log(text)
    ctypes.windll.user32.MessageBoxW(None, text, title, 0x40 | 0x40000)  # info icon, topmost


def single_instance():
    """False if another Frontier Stereo is already running."""
    ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\FrontierStereo")
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


# ---------- settings ----------
def load_cfg():
    try:
        with open(CFG_FILE, encoding="utf8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_cfg(cfg):
    os.makedirs(CFG_DIR, exist_ok=True)
    with open(CFG_FILE, "w", encoding="utf8") as f:
        json.dump(cfg, f, indent=1)


def pick_folder(start=None):
    import tkinter
    from tkinter import filedialog
    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    path = filedialog.askdirectory(title="Frontier Stereo: pick your music folder", initialdir=start or os.path.expanduser("~\\Music"))
    root.destroy()
    return path or None


def scan(folder):
    out = []
    for d, _, files in os.walk(folder):
        out += [os.path.join(d, f) for f in files if f.lower().endswith(EXTS)]
    return sorted(out, key=str.lower)


# ---------- Windows MCI audio ----------
class Player:
    def __init__(self):
        self.mci = ctypes.windll.winmm.mciSendStringW
        self.open_ok = False

    def cmd(self, s):
        buf = ctypes.create_unicode_buffer(256)
        err = self.mci(s, buf, 255, 0)
        return err, buf.value

    def load(self, path, volume):
        self.stop()
        err, _ = self.cmd(f'open "{path}" type mpegvideo alias song')
        if err:
            return False
        self.open_ok = True
        self.volume(volume)
        self.cmd("play song")
        return True

    def volume(self, v):
        if self.open_ok:
            self.cmd(f"setaudio song volume to {int(v) * 10}")

    def pause(self):
        self.cmd("pause song")

    def resume(self):
        self.cmd("resume song")

    def mode(self):
        return self.cmd("status song mode")[1] if self.open_ok else ""

    def stop(self):
        if self.open_ok:
            self.cmd("stop song")
            self.cmd("close song")
        self.open_ok = False


# ---------- Ghost Protocol ----------
class Ghost:
    def __init__(self, exe):
        self.exe = exe
        self.cwd = os.path.dirname(exe)

    def call(self, command, args=None, timeout=150):
        try:
            r = subprocess.run([self.exe, "--program", PROGRAM, "call-json"], input=json.dumps({"command": command, "arguments": args or {}}),
                               capture_output=True, text=True, encoding="utf8", cwd=self.cwd, timeout=timeout, creationflags=NO_WINDOW)
            return json.loads(r.stdout or r.stderr or "{}")
        except Exception as e:
            return {"code": -1, "message": str(e)}

    def clients(self):
        try:
            r = subprocess.run([self.exe, "list"], capture_output=True, text=True, cwd=self.cwd, timeout=20, creationflags=NO_WINDOW)
            return json.loads(r.stdout or "[]")
        except Exception:
            return []

    def pair(self):
        subprocess.run([self.exe, "--program", PROGRAM, "pair", "--scopes", SCOPES], cwd=self.cwd, creationflags=NO_WINDOW)


# ---------- the stereo ----------
class Stereo:
    def __init__(self, cfg, ghost):
        self.cfg, self.ghost = cfg, ghost
        self.player = Player()
        self.q = queue.Queue()
        self.tracks, self.order, self.pos = [], [], 0
        self.paused = False
        self.reopen = threading.Event()
        self.me = None
        self.events_proc = None
        self.load_folder(cfg.get("folder"))

    # music
    def load_folder(self, folder):
        self.player.stop()
        self.tracks = scan(folder) if folder and os.path.isdir(folder) else []
        self.order = list(range(len(self.tracks)))
        if self.cfg.get("shuffle", True):
            random.shuffle(self.order)
        self.pos = 0
        log(f"{len(self.tracks)} tracks in {folder}")

    def name(self):
        if not self.tracks:
            return "nothing"
        return os.path.splitext(os.path.basename(self.tracks[self.order[self.pos]]))[0]

    def start(self, announce=True):
        tries = 0
        while self.tracks and tries < len(self.tracks):
            path = self.tracks[self.order[self.pos]]
            if self.player.load(path, self.cfg.get("volume", 60)):
                self.paused = False
                log("Playing:", self.name())
                if announce:
                    self.notify(f"♪ Now playing: {self.name()}")
                return
            log("Can't play (skipped):", path)
            self.pos = (self.pos + 1) % len(self.tracks)
            tries += 1
        self.notify(f"Frontier Stereo: no playable music in {self.cfg.get('folder')}. Pick another folder with !folder in chat.")

    def step(self, d):
        if self.tracks:
            self.pos = (self.pos + d) % len(self.tracks)
            self.start()

    def set_volume(self, v):
        self.cfg["volume"] = max(0, min(100, int(v)))
        self.player.volume(self.cfg["volume"])
        save_cfg(self.cfg)

    def toggle(self):
        if not self.player.open_ok:
            self.start()
        elif self.paused:
            self.player.resume(); self.paused = False
        else:
            self.player.pause(); self.paused = True

    def choose_folder(self):
        f = pick_folder(self.cfg.get("folder"))
        if f:
            self.cfg["folder"] = f
            save_cfg(self.cfg)
            self.load_folder(f)
            self.start()

    def handle(self, c):
        a = c.split()
        k = a[0].lower() if a else ""
        if k in ("next", "skip"): self.step(1)
        elif k == "prev": self.step(-1)
        elif k in ("pause", "play", "toggle"):
            if k == "toggle" or (k == "pause") != self.paused: self.toggle()
        elif k == "vol" and len(a) > 1:
            try: self.set_volume(a[1])
            except ValueError: pass
        elif k == "down": self.set_volume(self.cfg.get("volume", 60) - 10)
        elif k == "up": self.set_volume(self.cfg.get("volume", 60) + 10)
        elif k == "shuffle":
            self.cfg["shuffle"] = not self.cfg.get("shuffle", True); save_cfg(self.cfg)
            self.load_folder(self.cfg.get("folder")); self.start()
            self.notify("Shuffle " + ("on" if self.cfg["shuffle"] else "off"))
        elif k == "folder": self.choose_folder()
        elif k == "stereo": self.reopen.set()
        elif k in ("quit", "exit", "stop"): self.quit("Frontier Stereo is off. Start it again from Frontier Stereo.exe.")

    def quit(self, text):
        log("Quit:", text)
        self.player.stop()
        if self.events_proc:
            try: self.events_proc.kill()
            except Exception: pass
        self.ghost.call("notify_player", {"text": text[:500]}, timeout=10)
        os._exit(0)

    def watch_game(self):
        """Stops the stereo once the game has been closed for ~20 s."""
        missing = 0
        while True:
            time.sleep(10)
            missing = 0 if self.ghost.clients() else missing + 1
            if missing >= 2:
                log("Game closed: stopping.")
                self.player.stop()
                if self.events_proc:
                    try: self.events_proc.kill()
                    except Exception: pass
                os._exit(0)

    # game side
    def notify(self, text):
        threading.Thread(target=self.ghost.call, args=("notify_player", {"text": text[:500]}), daemon=True).start()

    def buttons(self):
        """Keeps the stereo buttons up in the GHOST PROTOCOL window. Closing the window hides them until !stereo."""
        BTN = {"⏯ Play / Pause": "toggle", "⏭ Next": "next", "🔉 Quieter": "down", "🔊 Louder": "up"}
        while True:
            state = "paused" if self.paused else "playing"
            q = f"♪ Frontier Stereo · {state}: {self.name()} · volume {self.cfg.get('volume', 60)}%"
            t0 = time.time()
            r = self.ghost.call("ask_player", {"question": q[:300], "options": list(BTN)})
            if r.get("outcome") == "answered" and r.get("answer") in BTN:
                self.q.put(BTN[r["answer"]])
                time.sleep(0.4)  # let the player thread apply it before the next question shows
            elif r.get("outcome") == "no_answer" and time.time() - t0 < 110:
                log("Buttons closed in game; type !stereo in chat to bring them back.")
                self.reopen.clear(); self.reopen.wait()
            elif "code" in r:
                log("Ghost Protocol:", r.get("message") or r)
                time.sleep(10)

    def chat(self):
        """Own chat lines starting with ! control the stereo."""
        while True:
            try:
                p = self.events_proc = subprocess.Popen([self.ghost.exe, "--program", PROGRAM, "events", "--events", "chat_message"], stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, encoding="utf8", cwd=self.ghost.cwd, creationflags=NO_WINDOW)
                for line in p.stdout:
                    try: ev = json.loads(line)
                    except ValueError: continue
                    pl = ev.get("payload", ev)
                    text = str(pl.get("text", "")).strip()
                    if str(pl.get("sender_id")) == str(self.me) and text.startswith("!"):
                        self.q.put(text[1:])
            except Exception as e:
                log("chat listener:", e)
            time.sleep(10)

    def run(self):
        cl = self.ghost.clients()
        if cl:
            self.me = cl[0].get("character_id")
        threading.Thread(target=self.buttons, daemon=True).start()
        threading.Thread(target=self.chat, daemon=True).start()
        threading.Thread(target=self.watch_game, daemon=True).start()
        self.start()
        while True:
            try:
                while True: self.handle(self.q.get_nowait())
            except queue.Empty:
                pass
            if self.player.open_ok and not self.paused and self.player.mode() == "stopped":
                self.step(1)
            time.sleep(0.25)


def main():
    if not single_instance():
        message("Frontier Stereo is already running.\n\nIn game chat: !folder picks another folder, !quit stops it.")
        return
    cfg = load_cfg()
    exe = cfg.get("ghostprotocol", DEFAULT_EXE)
    if not os.path.isfile(exe):
        message(f"Can't find ghostprotocol.exe at\n{exe}\n\nSet \"ghostprotocol\" in\n{CFG_FILE}\nto its path (your EVE Frontier folder, stillness\\bin64).")
        return
    ghost = Ghost(exe)
    if not ghost.clients():
        message("EVE Frontier isn't running, or Ghost Protocol is off.\n\nStart the game (Settings > GHOST PROTOCOL > tick 'Allow external programs'), then start Frontier Stereo again.")
        return
    pick = "--pick" in sys.argv or not cfg.get("folder")
    while True:
        if pick:
            f = pick_folder(cfg.get("folder"))
            if not f:
                return
            cfg["folder"] = f
            save_cfg(cfg)
        if scan(cfg["folder"]):
            break
        message(f"No MP3, WAV, WMA or M4A files in\n{cfg['folder']}\n\nPick another folder.")
        pick = True
    r = ghost.call("notify_player", {"text": "♪ Frontier Stereo connected. Type !quit in chat to stop it."})
    if (r.get("data") or {}).get("code") == "not_paired":
        message("First run: Frontier Stereo will now ask the game to pair.\n\nIn game, click Allow in the GHOST PROTOCOL prompt.")
        ghost.pair()
    log("Started with", cfg["folder"])
    Stereo(cfg, ghost).run()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as e:
        message(f"Frontier Stereo stopped with an error:\n{e}\n\nDetails: {LOG_FILE}")
