@echo off
rem Frontier Stereo: music from your own folder, with buttons in EVE Frontier's GHOST PROTOCOL window.
rem Start the game first. Add  --pick  after stereo.py below to choose a different music folder.
cd /d "%~dp0"
set PYTHONIOENCODING=utf8
where py >nul 2>nul && (py -u stereo.py %*) || (python -u stereo.py %*)
pause
