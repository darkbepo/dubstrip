<p align="center">
  <img src="docs/icon.png" width="96" alt="DubStrip icon">
</p>

<h1 align="center">DubStrip</h1>

<p align="center">
  Find and remove foreign-language dubs and commentary tracks from your video library.<br>
  No re-encoding, no quality loss, and nothing is touched until you say so.
</p>

<p align="center">
  <img src="docs/screenshot-dark.png" alt="DubStrip showing a scanned library grouped by show, season and episode">
</p>

---

Ripped movies and TV shows often carry several audio tracks: the original language, a handful of
dubs, and a director's commentary or two. They take up space and players sometimes pick the wrong
one by default. DubStrip scans your library, shows you every track it would remove, lets you
untick anything you want to keep, and then strips the rest.

## Features

- **Scan whole libraries** of `.mkv`, `.mp4` and `.avi` files, grouped by **Show → Season → Episode → Track**
  (movies and other files get their own group).
- **Pick exactly what goes**: tick or untick a whole show, a season, a single episode or a single track.
- **Choose the languages to keep** with a flag grid (ENG, DAN, JPN, …). Languages found in your library
  are added automatically.
- **Commentary tracks** are flagged too, whatever their language (optional).
- **Untagged tracks** (no language in the metadata) are identified by listening to a short sample with
  [faster-whisper](https://github.com/SYSTRAN/faster-whisper). If it can't tell, the track is marked
  for manual review and left alone.
- **Lossless**: tracks are removed with an ffmpeg stream copy, so video and the remaining audio are
  untouched bit for bit.
- **Optional MKV tagging**: identified tracks can be given the right language tag (a quick header edit
  with mkvpropedit), so the next scan doesn't need Whisper.
- **Drag and drop** folders or single episodes onto the window.
- **Dark and light theme**, settings remembered between runs.
- **One-click installers** for ffmpeg, MKVToolNix and faster-whisper (Windows, via winget/pip).

<p align="center">
  <img src="docs/screenshot-light.png" width="720" alt="DubStrip in light mode">
</p>

## Safety

Removing tracks rewrites your files, so DubStrip is careful:

- It always starts in **dry-run mode**, which only shows what would happen. You have to switch to
  *Apply* and confirm before anything is written.
- Every file is **re-checked right before removal**. If a track's language is now a kept one, or an
  untagged track turns out to be a kept language, it's skipped.
- It **never removes the last audio track** of a file.
- The new file is written to a temporary copy and only replaces the original after its size and
  audio track count have been verified.

Still: **keep backups of anything you can't replace.**

## Requirements

- **Python 3.10 or newer**: [python.org](https://www.python.org/downloads/) (on Windows, tick
  *Add python.exe to PATH* during setup)
- **ffmpeg / ffprobe**: required. Use the in-app **Install ffmpeg** button on Windows, or get it from
  [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) / your package manager.
- **PySide6**: the GUI library (`pip install PySide6`; the Windows launcher offers to install it).
- Optional: **faster-whisper**, to identify untagged tracks (in-app button, or `pip install faster-whisper`).
  The first time it runs it downloads a speech model (a few hundred MB, once).
- Optional: **MKVToolNix**, for MKV language tagging (in-app button, or
  [mkvtoolnix.download](https://mkvtoolnix.download/downloads.html)).

## Getting started

### Windows

1. Download the code (**Code → Download ZIP** on GitHub) and unzip it anywhere.
2. Double-click **`Launch DubStrip.bat`**. It finds Python, offers to install PySide6 if needed and
   starts the app.
3. If anything is missing (ffmpeg, MKVToolNix, faster-whisper), the app shows a banner with an
   **Install** button.

Want a desktop shortcut? Right-click `Launch DubStrip.bat` → *Send to → Desktop*, then right-click the
shortcut → *Properties → Change Icon* and pick `app.ico` from the DubStrip folder.

### macOS / Linux

```bash
git clone https://github.com/<your-username>/dubstrip.git
cd dubstrip
python3 -m pip install -r requirements.txt
python3 dubstrip.py
```

Install ffmpeg (and optionally MKVToolNix) with your package manager, e.g. `brew install ffmpeg mkvtoolnix`
or `sudo apt install ffmpeg mkvtoolnix`.

## How to use it

1. **Add your library**: drag folders or episodes onto the window, or click *Add folder*.
2. **Pick the languages to keep** by clicking flags in Settings. Hover a flag for its name.
3. **Scan library.** Files with something to remove appear in the Results tree; clean files are hidden.
4. **Review**: untick anything you want to keep. Tracks marked ⚠ couldn't be identified and start unticked.
5. **Preview removal (dry run)** to see what would happen, then switch *Removal mode* to **Apply** and
   click **Remove selected tracks**.

**Export list / Import list** save and load your selection as a plain text file, so you can review it
in an editor or run it later.

## Command-line tools

The original scripts are included and use the same list format:

```bash
# scan, write a list you can hand-edit
python find_foreign_audio.py "D:\Shows" "D:\Movies" --keep-langs eng,jpn

# dry run, then apply
python remove_foreign_audio.py --from-list foreign_audio_list.txt
python remove_foreign_audio.py --from-list foreign_audio_list.txt --apply
```

Run either with `--help` for all options.

## Troubleshooting

- **The app doesn't open:** run **`Debug DubStrip.bat`**. It keeps a console window open and shows
  the error, along with which Python and PySide6 it found. Startup errors are also written to
  `dubstrip_error.log` next to the app.
- **"PySide6 isn't installed for the Python that ran the app":** you have more than one Python. The
  error message shows the exact command to fix it.
- **A track is marked "needs review":** Whisper couldn't identify it (silence, music only, or
  faster-whisper isn't installed). Listen to it yourself and tick it if it should go.
- **Scanning is slow:** reading track metadata is fast; listening to untagged tracks with Whisper is
  what takes time. A smaller Whisper model (`tiny`/`base`) is faster but less accurate. Turning on
  *Tag identified MKV tracks* means each track only has to be identified once.

## Development

```bash
python -m pip install -r requirements.txt pyflakes
python -m unittest discover tests      # needs ffmpeg; builds tiny test videos on the fly
python -m pyflakes *.py tests/*.py
```

| File | What it is |
|---|---|
| `dubstrip.py` | The GUI |
| `audio_core.py` | Scanning, removal, list import/export, installers |
| `audio_lang_id.py` | ffprobe and Whisper helpers (shared with the CLI scripts) |
| `flags.py` | Flag images for the language picker |
| `find_foreign_audio.py`, `remove_foreign_audio.py` | Command-line tools |

Bug reports and pull requests are welcome.

## License

[MIT](LICENSE)
