# Frontier Stereo

Music from a folder on your PC, with stereo buttons inside EVE Frontier. The buttons show up in the game's
**GHOST PROTOCOL** window, which is CCP's own interface for outside programs. Nothing goes on chain, and only you hear it.

## Setup (once)
1. Unzip the folder anywhere.
2. In game: **Settings > GHOST PROTOCOL**, then tick **Allow external programs**.
3. Start the game, then double-click **Frontier Stereo.exe**. If Windows shows "Windows protected your PC", click
   **More info**, then **Run anyway**. The exe isn't code-signed, so Windows doesn't recognize it. Closing its black
   window stops the music.
   (Using the source instead: install Python 3, then run **Frontier Stereo.cmd**.)
4. Pick your music folder. It can be any folder, and subfolders count too. Supported files: MP3, WAV, WMA, M4A.
5. The first time, the game asks you to pair the program "stereo". Click **Allow**.

## Using it
- In the GHOST PROTOCOL window: **⏯ Play / Pause**, **⏭ Next**, **🔉 Quieter**, **🔊 Louder**.
- When you close that window, the buttons hide. Type `!stereo` in any chat channel to bring them back.
- Chat commands only react to your own lines: `!next`, `!prev`, `!pause`, `!play`, `!vol 50`, `!shuffle`, `!folder`
  (`!folder` picks another folder).
- To pick a different folder from the start, run `"Frontier Stereo.exe" --pick` from a command prompt, or type `!folder` in chat.
- Settings are saved in `%APPDATA%\FrontierStereo\config.json`. If your game is not in `C:\CCP\EVE Frontier`, set
  `"ghostprotocol"` there to the path of `stillness\bin64\ghostprotocol.exe`.

## No music?
Put MP3s in a folder and pick it. Free, legal sources include: the YouTube Audio Library (download), Free Music Archive,
Pixabay Music, and Incompetech (Kevin MacLeod).

Note: `!` commands typed in a public chat channel are seen by everyone in it.
