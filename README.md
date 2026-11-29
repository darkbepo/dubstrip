<p align="center">
  <img src="docs/icon.png" width="96" alt="DubStrip icon">
</p>

<h1 align="center">DubStrip</h1>

<p align="center">
  Remove foreign-language dubs and commentary tracks from your movies and shows.<br>
  Lossless: video and the remaining audio are left untouched.
</p>

<p align="center">
  <img src="docs/screenshot-dark.png" alt="DubStrip">
</p>

## Features

- Scans `.mkv`, `.mp4` and `.avi` files, grouped by show, season and episode
- Pick the languages to keep from a grid of flags
- Tick or untick whole shows, seasons, episodes or single tracks
- Identifies untagged tracks by listening to them (optional, with faster-whisper)
- No re-encoding: video and the remaining audio stay exactly the same

## Install

**Windows:** install [Python 3.10+](https://www.python.org/downloads/) (tick *Add python.exe to PATH*),
then download the ZIP (**Code → Download ZIP**), unzip it and double-click **`Launch DubStrip.bat`**.
If something else is missing, the app shows an **Install** button for it. If the app doesn't start,
run **`Debug DubStrip.bat`** to see the error.

**macOS / Linux:** install Python 3.10+ and ffmpeg, then:

```bash
pip install -r requirements.txt
python3 dubstrip.py
```

## How to use

1. Drag your folders (or single episodes) onto the window.
2. Click the flags of the languages you want to keep.
3. Click **Scan library**. Each episode shows the languages it has; untick anything you want to keep.
4. Click **Remove selected tracks** and confirm.

Prefer the command line? `find_foreign_audio.py` and `remove_foreign_audio.py` do the same job
(run them with `--help`). They also have a dry-run mode.

## Safety

DubStrip asks before it changes anything, re-checks every file right before changing it, never
removes a language you chose to keep or the last audio track, and only replaces a file after the
new copy has been verified. Still, keep backups of
anything you can't replace.

## License

[MIT](LICENSE)
