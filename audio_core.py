#!/usr/bin/env python3
"""
audio_core.py — Scan / removal logic from find_foreign_audio.py and
remove_foreign_audio.py, reshaped into plain functions the GUI can call
from a background thread. Output goes through a `log` callback instead of
print(), and progress goes through a `progress` callback.

The removal safety model is unchanged from remove_foreign_audio.py:
re-probe before touching anything, re-run Whisper on still-untagged
tracks, refuse to remove a kept language, refuse to leave zero audio
tracks, write to a temp file and verify size + track count before
replacing the original.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

import audio_lang_id
from audio_lang_id import (
    ffprobe_audio_streams, detect_track_language, normalize_lang,
    is_commentary_track, tag_mkv_audio_language, UNDEFINED_LANGS,
)

VIDEO_EXTENSIONS = {".mkv", ".avi", ".mp4"}
WHISPER_MODELS = ["tiny", "base", "small", "medium", "large-v3"]

# On Windows, stop every ffprobe/ffmpeg call from flashing a console window
# when the GUI is launched without one (pythonw / double-click).
if sys.platform == "win32":
    def _run_hidden(cmd):
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", creationflags=subprocess.CREATE_NO_WINDOW)
    audio_lang_id.run = _run_hidden
    run = _run_hidden
else:
    run = audio_lang_id.run

LogFn = Callable[[str], None]
ProgressFn = Callable[[int, int, str], None]


def _noop(*_a, **_k):
    pass


# --------------------------------------------------------------------------
# Data model
# --------------------------------------------------------------------------

@dataclass
class Track:
    position: int
    language: str
    title: str
    codec: str
    channels: object
    comment_flag: bool
    reason: Optional[str] = None      # None = kept, "lang" or "commentary" = flagged
    detected: str = ""                # language shown to the user
    note: str = ""
    selected: bool = False            # ticked for removal

    @property
    def flagged(self) -> bool:
        return self.reason is not None

    @property
    def needs_review(self) -> bool:
        return self.detected == "unknown"


@dataclass
class MediaFile:
    path: str
    tracks: list = field(default_factory=list)
    show: str = ""
    season: Optional[int] = None
    episode: Optional[int] = None
    kind: str = "movie"               # "episode" or "movie"
    status: str = "pending"           # pending / dry / done / skipped / error
    message: str = ""

    @property
    def flagged_tracks(self) -> list:
        return [t for t in self.tracks if t.flagged]

    @property
    def selected_tracks(self) -> list:
        return [t for t in self.tracks if t.flagged and t.selected]


# --------------------------------------------------------------------------
# Dependencies
# --------------------------------------------------------------------------

def check_tools() -> dict:
    """Like audio_lang_id.check_dependencies(), but reports instead of
    calling sys.exit() so the GUI can show a banner."""
    # Only check that it's installed — don't import it. Importing pulls in
    # heavy native libraries, and a broken install on Windows raises
    # DLL/OSError rather than ImportError, which used to crash the app at
    # startup. If it's genuinely broken, Whisper detection fails per-track
    # later and those tracks are left for manual review (safe).
    import importlib
    import importlib.util
    importlib.invalidate_caches()  # so a package installed while the app runs is seen
    try:
        has_whisper = importlib.util.find_spec("faster_whisper") is not None
    except Exception:
        has_whisper = False
    ff = find_ffmpeg_tools()
    return {
        "ffprobe": ff["ffprobe"] is not None,
        "ffmpeg": ff["ffmpeg"] is not None,
        "mkvpropedit": find_mkvpropedit() is not None,
        "faster_whisper": has_whisper,
    }


# --------------------------------------------------------------------------
# Show / season / episode parsing
# --------------------------------------------------------------------------

_SXXEYY = re.compile(r"[Ss](\d{1,2})[ ._-]*[Ee](\d{1,3})")
_NXNN = re.compile(r"(?<!\d)(\d{1,2})x(\d{2,3})(?!\d)")
_SEASON_DIR = re.compile(r"^(?:season|series|staffel|saison|s)[ ._-]*(\d{1,3})$", re.I)
_SPECIALS_DIR = re.compile(r"^specials?$", re.I)


def _clean_name(s: str) -> str:
    s = re.sub(r"[._]+", " ", s).strip(" -_.")
    s = re.sub(r"\s*\(?\b(19|20)\d{2}\b\)?\s*$", lambda m: f" ({m.group(0).strip(' ()')})", s)
    return re.sub(r"\s{2,}", " ", s).strip()


def parse_episode_info(path: str, roots: list = ()) -> dict:
    """Works out show / season / episode from the filename (S01E02, 1x02)
    and the folder layout (Show/Season 1/...). Anything that doesn't look
    like an episode is returned as kind="movie"."""
    p = Path(path)
    stem = p.stem
    parent = p.parent
    root_set = {os.path.normcase(os.path.abspath(r)) for r in roots}

    season = episode = None
    prefix = None
    m = _SXXEYY.search(stem) or _NXNN.search(stem)
    if m:
        season, episode = int(m.group(1)), int(m.group(2))
        prefix = stem[:m.start()]

    folder_season = None
    show_dir = parent
    sm = _SEASON_DIR.match(parent.name)
    if sm:
        folder_season = int(sm.group(1))
        show_dir = parent.parent
    elif _SPECIALS_DIR.match(parent.name):
        folder_season = 0
        show_dir = parent.parent

    if season is None and folder_season is None:
        return {"kind": "movie", "show": _clean_name(stem), "season": None, "episode": None}

    if season is None:
        season = folder_season

    show_dir_is_root = os.path.normcase(os.path.abspath(show_dir)) in root_set
    if not show_dir_is_root and show_dir.name:
        show = show_dir.name
    elif prefix and _clean_name(prefix):
        show = prefix
    else:
        show = show_dir.name or "Unknown show"
    return {"kind": "episode", "show": _clean_name(show), "season": season, "episode": episode}


# --------------------------------------------------------------------------
# Scanning (find_foreign_audio.py)
# --------------------------------------------------------------------------

def collect_videos(roots: list, log: LogFn = _noop) -> list:
    files = []
    for root in roots:
        p = Path(root)
        if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS:
            files.append(str(p))
        elif p.is_dir():
            for f in p.rglob("*"):
                if f.suffix.lower() in VIDEO_EXTENSIONS and f.is_file() and ".tmp_audiofix" not in f.name:
                    files.append(str(f))
        else:
            log(f"Warning: not found, skipping: {root}")
    return sorted(set(files))


def _make_track(s: dict) -> Track:
    return Track(position=s["audio_position"], language=s["language"], title=s.get("title", ""),
                 codec=s.get("codec", "?"), channels=s.get("channels", "?"),
                 comment_flag=bool(s.get("comment_flag")), detected=s["language"] or "und")


# Languages offered in the picker: canonical ISO 639-2 code -> (name, every
# other spelling the same language turns up as in files or from Whisper).
# The aliases matter for safety: Whisper reports 2-letter codes ("hi"), files
# use 3-letter ones ("hin", or bibliographic "ger"/"fre"/"chi"), and a kept
# language must match under every spelling or its tracks would be flagged.
LANGUAGES = {
    "eng": ("English", ["en", "english"]),
    "dan": ("Danish", ["da"]),
    "swe": ("Swedish", ["sv"]),
    "nor": ("Norwegian", ["no", "nb", "nn", "nob", "nno"]),
    "fin": ("Finnish", ["fi"]),
    "deu": ("German", ["ger", "de"]),
    "nld": ("Dutch", ["dut", "nl"]),
    "fra": ("French", ["fre", "fr"]),
    "ita": ("Italian", ["it"]),
    "spa": ("Spanish", ["es"]),
    "por": ("Portuguese", ["pt"]),
    "pol": ("Polish", ["pl"]),
    "ces": ("Czech", ["cze", "cs"]),
    "hun": ("Hungarian", ["hu"]),
    "ell": ("Greek", ["gre", "el"]),
    "rus": ("Russian", ["ru"]),
    "ukr": ("Ukrainian", ["uk"]),
    "tur": ("Turkish", ["tr"]),
    "ara": ("Arabic", ["ar"]),
    "heb": ("Hebrew", ["he", "iw"]),
    "hin": ("Hindi", ["hi"]),
    "tha": ("Thai", ["th"]),
    "vie": ("Vietnamese", ["vi"]),
    "zho": ("Chinese", ["chi", "zh", "cmn", "yue"]),
    "jpn": ("Japanese", ["ja"]),
    "kor": ("Korean", ["ko"]),
}
_ALIAS_TO_CANON = {a: c for c, (_, al) in LANGUAGES.items() for a in [c, *al]}


def canonical_lang(code: str) -> str:
    """'ger' / 'de' / 'deu' -> 'deu'. Unknown codes come back lower-cased."""
    code = (code or "").strip().lower()
    return _ALIAS_TO_CANON.get(code, code)


def lang_name(code: str) -> str:
    c = canonical_lang(code)
    return LANGUAGES[c][0] if c in LANGUAGES else code.upper()


def _keep_set(keep_langs) -> set:
    """Every spelling of every kept language (3-letter, bibliographic,
    2-letter), so 'hin' also keeps tracks Whisper reports as 'hi'."""
    keep = set()
    for l in keep_langs:
        l = (l or "").strip().lower()
        if not l:
            continue
        c = canonical_lang(l)
        keep |= {l, c, normalize_lang(l)}
        if c in LANGUAGES:
            keep |= set(LANGUAGES[c][1])
    return keep


def scan(roots: list, keep_langs, whisper_model: str = "small", workers: int = 8,
         remove_commentary: bool = True, tag_mkv: bool = False,
         log: LogFn = _noop, progress: ProgressFn = _noop, cancel=None):
    """Returns (media_files, errors). media_files contains every probed
    file (flagged or not); errors is [(path, message)]."""
    import concurrent.futures

    cancelled = (lambda: cancel is not None and cancel.is_set())
    keep = _keep_set(keep_langs)
    tools = check_tools()

    progress(0, 0, "Collecting files…")
    files = collect_videos(roots, log)
    log(f"Found {len(files)} video file(s).")
    if not files:
        return [], []

    # Phase 1 — parallel metadata probe
    log(f"Phase 1: probing {len(files)} file(s) for audio track metadata…")
    media, errors = {}, []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        futures = {ex.submit(ffprobe_audio_streams, f): f for f in files}
        for done, fut in enumerate(concurrent.futures.as_completed(futures), 1):
            path = futures[fut]
            try:
                streams = fut.result()
                info = parse_episode_info(path, roots)
                media[path] = MediaFile(path=path, tracks=[_make_track(s) for s in streams], **info)
            except Exception as e:
                errors.append((path, str(e)))
            progress(done, len(files), "Phase 1: reading track metadata")
            if cancelled():
                for f in futures:
                    f.cancel()
                log("Scan cancelled.")
                break

    # Sort tracks: commentary / clearly foreign / fine / ambiguous
    ambiguous = []
    for mf in media.values():
        only_track = len(mf.tracks) == 1
        for t in mf.tracks:
            if remove_commentary and is_commentary_track({"comment_flag": t.comment_flag, "title": t.title}):
                why = "disposition flag" if t.comment_flag else f'title: "{t.title}"'
                t.reason, t.note, t.selected = "commentary", f"commentary ({why})", True
                continue
            if t.language in keep or normalize_lang(t.language) in keep:
                t.note = "kept language"
                continue
            if t.language in UNDEFINED_LANGS:
                if only_track:
                    t.note = "only track, assumed fine"
                    continue
                ambiguous.append((mf, t))
                continue
            t.reason, t.note, t.selected = "lang", "tagged", True

    # Phase 2 — Whisper for genuinely ambiguous tracks
    if ambiguous and not cancelled():
        if not tools["faster_whisper"]:
            log(f"Phase 2 skipped: {len(ambiguous)} untagged track(s) need Whisper, but "
                f"'faster-whisper' isn't installed (pip install faster-whisper). "
                f"They're flagged for manual review and left unticked.")
            for mf, t in ambiguous:
                t.reason, t.detected, t.note, t.selected = "lang", "unknown", "needs faster-whisper / manual review", False
        else:
            do_tag = tag_mkv and tools["mkvpropedit"]
            log(f"Phase 2: {len(ambiguous)} untagged track(s) need Whisper '{whisper_model}' detection (slow)…")
            with tempfile.TemporaryDirectory() as tmpdir:
                for i, (mf, t) in enumerate(ambiguous, 1):
                    if cancelled():
                        log("Scan cancelled during Phase 2 — remaining untagged tracks left for manual review.")
                        for mf2, t2 in ambiguous[i - 1:]:
                            t2.reason, t2.detected, t2.note, t2.selected = "lang", "unknown", "not checked (cancelled)", False
                        break
                    progress(i - 1, len(ambiguous), f"Phase 2: Whisper — {Path(mf.path).name} (track {t.position})")
                    lang, conf = detect_track_language(mf.path, t.position, tmpdir, whisper_model)
                    name = f"{Path(mf.path).name} track {t.position}"
                    if lang is None:
                        log(f"  {name}: could not detect — flagged for manual review")
                        t.reason, t.detected, t.note, t.selected = "lang", "unknown", "undetected, manual review needed", False
                        continue
                    t.detected = lang
                    if normalize_lang(lang) in keep:
                        t.note = f"Whisper: kept language, conf {conf:.2f}"
                        log(f"  {name}: detected '{lang}' ({conf:.2f}) — kept")
                    else:
                        t.reason, t.note, t.selected = "lang", f"Whisper-detected, conf {conf:.2f}", True
                        log(f"  {name}: detected '{lang}' ({conf:.2f}) — flagged")
                    if do_tag and mf.path.lower().endswith(".mkv"):
                        ok = tag_mkv_audio_language(mf.path, t.position, lang)
                        t.language = lang if ok else t.language
                        log(f"    tagged as '{lang}' in file" if ok else "    !! tagging FAILED")
                progress(len(ambiguous), len(ambiguous), "Phase 2 done")

    result = sorted(media.values(), key=lambda m: m.path.lower())
    flagged = sum(1 for m in result if m.flagged_tracks)
    log(f"Scan finished: {flagged} of {len(result)} file(s) have tracks flagged for removal.")
    if errors:
        log(f"{len(errors)} file(s) could not be probed:")
        for p, e in errors:
            log(f"  {p}: {e}")
    return result, errors


# --------------------------------------------------------------------------
# Lists (same format as find_foreign_audio.py's output)
# --------------------------------------------------------------------------

def export_list(media: list, out_path: str, selected_only: bool = True) -> int:
    n = 0
    with open(out_path, "w", encoding="utf-8") as f:
        for mf in media:
            tracks = mf.selected_tracks if selected_only else mf.flagged_tracks
            if not tracks:
                continue
            positions = ",".join(f"{t.position}:{t.reason}" for t in tracks)
            info = ", ".join(f"{t.detected or 'und'}({t.channels}ch {t.codec}, track {t.position}, {t.note})"
                             for t in tracks)
            f.write(f"{mf.path}\t{positions}\t{info}\n")
            n += 1
    return n


def load_list(list_path: str, log: LogFn = _noop) -> list:
    """Returns [(path, [(position, reason), ...]), ...] — identical parsing
    to remove_foreign_audio.load_list()."""
    entries = []
    with open(list_path, "r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.rstrip("\n")
            if not line.strip() or line.strip().startswith("#"):
                continue
            fields = line.split("\t")
            if len(fields) < 2:
                log(f"Warning: skipping malformed line: {line}")
                continue
            path, parsed = fields[0], []
            try:
                for item in fields[1].split(","):
                    item = item.strip()
                    if not item:
                        continue
                    pos_str, reason = item.split(":", 1) if ":" in item else (item, "lang")
                    parsed.append((int(pos_str), reason))
            except ValueError:
                log(f"Warning: skipping line with bad track positions: {line}")
                continue
            if not os.path.isfile(path):
                log(f"Warning: file no longer exists, skipping: {path}")
                continue
            entries.append((path, parsed))
    return entries


def import_list(list_path: str, roots: list = (), log: LogFn = _noop) -> list:
    """Loads a list file into MediaFile objects (probing each file so all
    its tracks show up) with the listed tracks ticked."""
    media = []
    for path, parsed in load_list(list_path, log):
        try:
            streams = ffprobe_audio_streams(path)
        except Exception as e:
            log(f"Could not probe {path}: {e}")
            continue
        mf = MediaFile(path=path, tracks=[_make_track(s) for s in streams], **parse_episode_info(path, roots))
        wanted = dict(parsed)
        for t in mf.tracks:
            if t.position in wanted:
                t.reason, t.selected, t.note = wanted[t.position], True, "from list"
            else:
                t.note = "not in list"
        media.append(mf)
    return media


# --------------------------------------------------------------------------
# Removal (remove_foreign_audio.py)
# --------------------------------------------------------------------------

def resolve_positions(path: str, requested: list, keep_langs: set,
                      whisper_model: str, tmpdir: str, log: LogFn = _noop):
    current = ffprobe_audio_streams(path)
    normalized_keep = {normalize_lang(l) for l in keep_langs} | keep_langs

    valid, tags_to_apply = [], {}
    for pos, reason in requested:
        match = next((s for s in current if s["audio_position"] == pos), None)
        if match is None:
            log(f"  !! Track position {pos} no longer exists — skipping it.")
            continue

        if reason == "commentary":
            if not is_commentary_track(match):
                log(f"  !! Track position {pos} is no longer flagged as commentary — skipping it.")
                continue
            log(f"  Track position {pos} reconfirmed as commentary — will remove.")
            valid.append(pos)
            continue

        lang = match["language"]
        if lang in keep_langs or normalize_lang(lang) in normalized_keep:
            log(f"  !! Track position {pos} is tagged '{lang}' (a kept language) — skipping it.")
            continue

        if lang in UNDEFINED_LANGS:
            detected, conf = detect_track_language(path, pos, tmpdir, whisper_model)
            if detected is None:
                log(f"  Track {pos} is untagged and could not be detected — skipping for safety (manual review).")
                continue
            if normalize_lang(detected) in normalized_keep:
                log(f"  Track {pos} re-detected as '{detected}' (conf {conf:.2f}) — a kept language, not removing.")
                tags_to_apply[pos] = detected
                continue
            log(f"  Track {pos} re-detected as '{detected}' (conf {conf:.2f}) — confirmed non-kept, will remove.")

        valid.append(pos)
    return valid, len(current), tags_to_apply


def process_file(path: str, requested: list, keep_langs: set, whisper_model: str,
                 apply: bool, tmpdir: str, log: LogFn = _noop, can_tag_mkv: bool = True):
    """Returns (status, message). status: dry / done / skipped / error."""
    log(f"=== {path} ===")
    try:
        valid_positions, total_tracks, tags_to_apply = resolve_positions(
            path, requested, keep_langs, whisper_model, tmpdir, log)
    except RuntimeError as e:
        log(f"  !! Could not probe file: {e}")
        return "error", f"probe failed: {e}"

    if not valid_positions:
        if tags_to_apply and apply and path.lower().endswith(".mkv") and can_tag_mkv:
            for pos, lang in tags_to_apply.items():
                ok = tag_mkv_audio_language(path, pos, lang)
                log(f"  Tagged surviving track {pos} as '{lang}': {'ok' if ok else 'FAILED'}")
        log("  Nothing to remove (list was stale, already handled, or re-detection said keep).")
        return "skipped", "nothing to remove after re-checking"

    kept_count = total_tracks - len(valid_positions)
    if kept_count <= 0:
        log("  !! Removing these track(s) would leave ZERO audio tracks — refusing.")
        return "skipped", f"would have removed all {total_tracks} audio track(s)"

    log(f"  Removing audio track position(s): {valid_positions} (keeping {kept_count} of {total_tracks})")
    if tags_to_apply:
        log(f"  Also stamping corrected language tag(s) on surviving track(s): {tags_to_apply}")
    if not apply:
        log("  [DRY RUN] no changes written")
        return "dry", f"would remove track(s) {valid_positions}, keep {kept_count}"

    p = Path(path)
    tmp_path = str(p.with_name(p.stem + ".tmp_audiofix" + p.suffix))
    if os.path.exists(tmp_path):
        os.remove(tmp_path)

    cmd = ["ffmpeg", "-v", "error", "-y", "-i", path, "-map", "0", "-c", "copy", "-map_metadata", "0"]
    for pos in valid_positions:
        cmd += ["-map", f"-0:a:{pos}"]
    surviving_original = [x for x in range(total_tracks) if x not in valid_positions]
    new_index_of = {orig: new for new, orig in enumerate(surviving_original)}
    for orig_pos, lang in tags_to_apply.items():
        if orig_pos in new_index_of:
            cmd += [f"-metadata:s:a:{new_index_of[orig_pos]}", f"language={lang}"]
    cmd += [tmp_path]

    result = run(cmd)
    if result.returncode != 0 or not os.path.exists(tmp_path):
        log(f"  !! ffmpeg failed: {result.stderr.strip()}")
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        return "error", f"ffmpeg failed: {result.stderr.strip()[:300]}"

    new_size, old_size = os.path.getsize(tmp_path), os.path.getsize(path)
    if new_size < old_size * 0.5:
        log(f"  !! New file suspiciously small ({new_size:,} vs {old_size:,} bytes) — aborting, original untouched.")
        os.remove(tmp_path)
        return "error", f"output suspiciously small ({new_size} vs {old_size} bytes)"

    try:
        new_audio = ffprobe_audio_streams(tmp_path)
    except RuntimeError as e:
        log(f"  !! Could not verify output, aborting: {e}")
        os.remove(tmp_path)
        return "error", f"could not verify output: {e}"

    if len(new_audio) != kept_count:
        log(f"  !! Output has {len(new_audio)} audio track(s), expected {kept_count} — aborting, original untouched.")
        os.remove(tmp_path)
        return "error", f"output has {len(new_audio)} audio tracks, expected {kept_count}"

    os.remove(path)
    os.rename(tmp_path, path)
    saved = (old_size - new_size) / (1024 * 1024)
    log(f"  Done. {old_size:,} -> {new_size:,} bytes (saved {saved:.1f} MB)")
    return "done", f"removed track(s) {valid_positions}, saved {saved:.1f} MB"


def remove_selected(media: list, keep_langs, whisper_model: str = "small", apply: bool = False,
                    log: LogFn = _noop, progress: ProgressFn = _noop, cancel=None,
                    on_file_done: Callable = _noop) -> dict:
    """Runs process_file on every MediaFile with ticked tracks. Updates
    mf.status / mf.message and calls on_file_done(mf) after each one.
    Returns a count of statuses."""
    keep = _keep_set(keep_langs)
    jobs = [mf for mf in media if mf.selected_tracks]
    can_tag = check_tools()["mkvpropedit"]
    counts = {"dry": 0, "done": 0, "skipped": 0, "error": 0, "cancelled": 0}
    with tempfile.TemporaryDirectory() as tmpdir:
        for i, mf in enumerate(jobs):
            if cancel is not None and cancel.is_set():
                counts["cancelled"] = len(jobs) - i
                log(f"Cancelled — {len(jobs) - i} file(s) not processed.")
                break
            progress(i, len(jobs), f"{'Removing' if apply else 'Dry run'}: {Path(mf.path).name}")
            requested = [(t.position, t.reason) for t in mf.selected_tracks]
            try:
                status, msg = process_file(mf.path, requested, keep, whisper_model, apply, tmpdir, log, can_tag)
            except Exception as e:  # never let one file kill the batch
                status, msg = "error", f"unexpected error: {e}"
                log(f"  !! {msg}")
            mf.status, mf.message = status, msg
            counts[status] += 1
            if status == "done":
                # Tracks are gone from the file — re-read so the tree is accurate.
                try:
                    mf.tracks = [_make_track(s) for s in ffprobe_audio_streams(mf.path)]
                    for t in mf.tracks:
                        t.note = "kept"
                except Exception:
                    pass
            on_file_done(mf)
        progress(len(jobs), len(jobs), "Finished")
    return counts


# --------------------------------------------------------------------------
# Installing optional packages (e.g. faster-whisper) from inside the app
# --------------------------------------------------------------------------

def python_console_exe() -> str:
    """The python.exe running this app. When launched windowless via
    pythonw.exe, use its python.exe sibling for pip (same install)."""
    exe = sys.executable
    base = os.path.basename(exe).lower()
    if base.startswith("pythonw"):
        candidate = os.path.join(os.path.dirname(exe), base.replace("pythonw", "python", 1))
        if os.path.exists(candidate):
            return candidate
    return exe


def _run_streaming(cmd: list, label: str, log: LogFn, progress: ProgressFn, cancel):
    """Runs an installer command, streaming its output into log().
    Returns the exit code, or None if it couldn't start / was cancelled."""
    log(f"Running: {' '.join(cmd)}")
    progress(0, 0, label)
    kwargs = {}
    if sys.platform == "win32":
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        # Binary mode on purpose: text mode would turn every \r of a progress
        # bar into its own line and flood the log.
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kwargs)
    except OSError as e:
        log(f"!! Could not start {cmd[0]}: {e}")
        return None
    for raw in proc.stdout:
        # keep only the final state of a \r-redrawn progress line
        line = raw.decode("utf-8", errors="replace").split("\r")
        line = next((part.strip() for part in reversed(line) if part.strip()), "")
        if len(line) > 2:  # skip spinner frames like "-", "\\", "|"
            log("  " + line)
        if cancel is not None and cancel.is_set():
            proc.terminate()
            proc.wait()
            log("Install cancelled.")
            return None
    return proc.wait()


def pip_install(package: str, log: LogFn = _noop, progress: ProgressFn = _noop, cancel=None):
    """Runs `python -m pip install <package>` with the SAME Python that runs
    the app, streaming pip's output to log(). Returns (ok, message)."""
    exe = python_console_exe()
    code = _run_streaming([exe, "-m", "pip", "install", "--disable-pip-version-check", package],
                          f"Installing {package}… (this can take a few minutes)", log, progress, cancel)
    if code is None:
        return False, "cancelled or could not start pip"
    if code != 0:
        log(f"!! pip exited with code {code}")
        return False, f"pip failed (exit code {code}) — see the Activity log"
    import importlib
    import importlib.util
    importlib.invalidate_caches()
    if importlib.util.find_spec(package.replace("-", "_")) is None:
        return False, "pip finished but the package still can't be found"
    log(f"{package} installed for {exe}")
    return True, "installed"


# --------------------------------------------------------------------------
# mkvpropedit (part of MKVToolNix — not a pip package)
# --------------------------------------------------------------------------

MKVTOOLNIX_URL = "https://mkvtoolnix.download/downloads.html"


def _winget_dirs(package_prefix: str) -> list:
    """winget puts 'portable' packages (like ffmpeg) under
    %LOCALAPPDATA%\\Microsoft\\WinGet and only adds them to PATH for NEW
    processes, so the running app has to look there itself."""
    local = os.environ.get("LOCALAPPDATA")
    if not local:
        return []
    root = Path(local) / "Microsoft" / "WinGet"
    dirs = [str(root / "Links")]
    pkgs = root / "Packages"
    if pkgs.is_dir():
        for pkg in pkgs.glob(package_prefix + "*"):
            dirs += [str(b) for b in pkg.glob("*/bin")] + [str(pkg)]
    return dirs


def _find_tool(name: str, extra_dirs: list):
    """shutil.which, then known install folders (Windows). A folder hit is
    prepended to this process's PATH so plain-name subprocess calls work."""
    found = shutil.which(name)
    if found:
        return found
    if sys.platform != "win32":
        return None
    for d in extra_dirs:
        exe = os.path.join(d, name + ".exe")
        if os.path.isfile(exe):
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
            return exe
    return None


FFMPEG_URL = "https://www.gyan.dev/ffmpeg/builds/"


def _ffmpeg_dirs() -> list:
    dirs = _winget_dirs("Gyan.FFmpeg")
    for var in ("ProgramFiles", "ProgramW6432"):
        base = os.environ.get(var)
        if base:
            dirs.append(os.path.join(base, "ffmpeg", "bin"))
    drive = os.environ.get("SystemDrive", "C:")
    dirs.append(drive + "\\ffmpeg\\bin")
    return dirs


def find_ffmpeg_tools() -> dict:
    return {n: _find_tool(n, _ffmpeg_dirs()) for n in ("ffmpeg", "ffprobe")}


def _mkvtoolnix_dirs() -> list:
    """Where the MKVToolNix installer puts its tools on Windows. The
    installer does NOT add itself to PATH, so we look here as well."""
    dirs = []
    for var in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
        base = os.environ.get(var)
        if base:
            dirs.append(os.path.join(base, "MKVToolNix"))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        dirs.append(os.path.join(local, "Programs", "MKVToolNix"))
        dirs.append(os.path.join(local, "Microsoft", "WinGet", "Links"))
    return dirs


def find_mkvpropedit():
    """Returns the mkvpropedit path or None. If it's only found in the
    MKVToolNix install folder, that folder is added to this process's PATH
    so audio_lang_id's plain "mkvpropedit" calls work too."""
    return _find_tool("mkvpropedit", _mkvtoolnix_dirs())


def can_use_winget() -> bool:
    return sys.platform == "win32" and shutil.which("winget") is not None


can_auto_install_mkvtoolnix = can_use_winget


def _winget_install(package_id: str, name: str, is_installed: Callable, log, progress, cancel):
    """winget install + verify. winget's exit code isn't reliable
    ("already installed" is non-zero), so success = the tool is now found."""
    if not can_use_winget():
        return False, "winget isn't available on this PC"
    cmd = ["winget", "install", "--id", package_id, "--exact",
           "--accept-source-agreements", "--accept-package-agreements", "--silent"]
    code = _run_streaming(cmd, f"Installing {name} via winget… (approve the Windows prompt if one appears)",
                          log, progress, cancel)
    if code is None:
        return False, "cancelled or could not start winget"
    if is_installed():
        log(f"{name} is installed and found.")
        return True, "installed"
    log(f"!! winget exited with code {code} and {name} still can't be found")
    return False, f"winget finished (code {code}) but {name} still can't be found — see the Activity log"


def install_ffmpeg(log: LogFn = _noop, progress: ProgressFn = _noop, cancel=None):
    """Installs ffmpeg + ffprobe (Gyan's build) via winget."""
    return _winget_install("Gyan.FFmpeg", "ffmpeg", lambda: all(find_ffmpeg_tools().values()),
                           log, progress, cancel)


def install_mkvtoolnix(log: LogFn = _noop, progress: ProgressFn = _noop, cancel=None):
    """Installs MKVToolNix (includes mkvpropedit) via winget. Windows will
    likely show an admin (UAC) prompt."""
    return _winget_install("MoritzBunkus.MKVToolNix", "MKVToolNix", lambda: find_mkvpropedit() is not None,
                           log, progress, cancel)
