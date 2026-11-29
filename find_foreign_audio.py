#!/usr/bin/env python3
r"""
find_foreign_audio.py — Scan a media library (.mkv, .avi, .mp4) for video
files with non-English audio tracks, and write them to a plain-text list
you can hand-edit before removal.

Two phases:
  1. Fast metadata pass (parallel) over every file: tags that are clearly
     non-English (e.g. 'ita') are flagged immediately, no audio decoding
     needed. A single untagged track in an otherwise single-audio file is
     assumed English and skipped (see below).
  2. For tracks that are UNTAGGED but sit in a file with other tracks —
     genuinely ambiguous, since metadata alone can't say whether that
     track is English or something else — a short sample is run through
     Whisper speech-recognition language detection. This phase is
     sequential/CPU-heavy and only runs for files that actually need it.

Requires: pip install faster-whisper --break-system-packages
(only needed if any files actually have ambiguous untagged tracks —
you'll get a clear error naming this if it's missing and needed).

Also flags any COMMENTARY track (director's/cast commentary etc.) for
removal regardless of its language — an English commentary track is still
flagged, since the point there is dropping the commentary, not the
language.

The output list is TAB-separated, one file per line:
    <path>\t<comma-separated "position:reason" pairs>\t<readable info>

reason is "lang" (removed for language) or "commentary" (removed because
it's a commentary track, language irrelevant). Delete a whole line to skip
a file entirely, or edit the position list to keep specific tracks. Then
feed it to remove_foreign_audio.py (same folder).

Usage:
  python find_foreign_audio.py "D:\Shows" "D:\Movies"
  python find_foreign_audio.py "D:\Shows" --keep-langs eng,jpn
  python find_foreign_audio.py "D:\Shows" --whisper-model small
  python find_foreign_audio.py "D:\Shows" --apply   # also permanently tags resolved MKV tracks
"""

import argparse
import concurrent.futures
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from audio_lang_id import (
        ffprobe_audio_streams, check_dependencies, detect_track_language,
        normalize_lang, is_commentary_track, tag_mkv_audio_language, UNDEFINED_LANGS,
    )
except ImportError:
    sys.exit("Couldn't import audio_lang_id.py — make sure it's saved in the "
              "same folder as find_foreign_audio.py.")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

VIDEO_EXTENSIONS = {".mkv", ".avi", ".mp4"}


def collect_videos(roots: list) -> list:
    files = []
    for root in roots:
        p = Path(root)
        if p.is_file() and p.suffix.lower() in VIDEO_EXTENSIONS:
            files.append(str(p))
        elif p.is_dir():
            for ext in VIDEO_EXTENSIONS:
                files.extend(str(f) for f in p.rglob(f"*{ext}"))
        else:
            print(f"Warning: not found, skipping: {root}")
    return sorted(set(files))


def probe_file(path: str):
    try:
        streams = ffprobe_audio_streams(path)
        return (path, streams, None)
    except Exception as e:
        return (path, None, str(e))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("roots", nargs="+", help="Folder(s) or individual video file(s) to scan, recursively")
    ap.add_argument("--keep-langs", default="eng",
                     help="Comma-separated language codes to keep (default: eng)")
    ap.add_argument("--output", default="foreign_audio_list.txt", help="Output list path")
    ap.add_argument("--workers", type=int, default=8, help="Parallel ffprobe workers for phase 1 (default 8)")
    ap.add_argument("--whisper-model", default="small",
                     help="Whisper model size for ambiguous tracks: tiny/base/small/medium/large-v3 (default: small)")
    ap.add_argument("--apply", action="store_true",
                     help="Permanently tag resolved MKV tracks with their detected language via mkvpropedit "
                          "(a cheap header edit, not a rewrite) — so future scans don't need to re-run "
                          "Whisper on them, whether they're kept or later removed. MP4/AVI tracks can't be "
                          "tagged this cheaply; MP4 gets fixed later as a side effect of removal, if any "
                          "happens. Default: scan only, no files touched.")
    args = ap.parse_args()

    keep_langs = {l.strip().lower() for l in args.keep_langs.split(",") if l.strip()}
    files = collect_videos(args.roots)
    if not files:
        sys.exit("No video files found under the given path(s).")

    # --- Phase 1: fast metadata-only pass (parallel) ---------------------
    check_dependencies(need_whisper=False)
    print(f"Phase 1: probing {len(files)} file(s) for audio track metadata...")

    probed, errors = {}, []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futures = {ex.submit(probe_file, f): f for f in files}
        done = 0
        for fut in concurrent.futures.as_completed(futures):
            path, streams, err = fut.result()
            done += 1
            if err:
                errors.append((path, err))
            else:
                probed[path] = streams
            if done % 25 == 0 or done == len(files):
                print(f"  {done}/{len(files)} probed...", end="\r")
    print()

    # Sort each file's tracks into: commentary (always removed, language
    # irrelevant), clearly-foreign (no audio needed), clearly-fine (kept
    # language, or the lone-untagged-track exception), or ambiguous
    # (untagged, but sitting alongside other tracks).
    results = {}       # path -> list of {position, ..., reason, note}
    ambiguous_jobs = []  # (path, stream) needing Whisper
    for path, streams in probed.items():
        only_track = len(streams) == 1
        flagged = []
        for s in streams:
            if is_commentary_track(s):
                why = "disposition flag" if s.get("comment_flag") else f"title: \"{s.get('title', '')}\""
                flagged.append({**s, "detected": s["language"] or "und", "reason": "commentary",
                                 "note": f"commentary ({why})"})
                continue
            if s["language"] in keep_langs:
                continue
            if s["language"] in UNDEFINED_LANGS:
                if only_track:
                    continue  # lone untagged track — assumed fine
                ambiguous_jobs.append((path, s))
                continue
            flagged.append({**s, "detected": s["language"], "reason": "lang", "note": "tagged"})
        results[path] = flagged

    # --- Phase 2: Whisper detection, only for genuinely ambiguous tracks -
    if ambiguous_jobs:
        check_dependencies(need_whisper=True, need_mkvpropedit=args.apply)
        print(f"\nPhase 2: {len(ambiguous_jobs)} untagged track(s) need audio-based language "
              f"detection (Whisper '{args.whisper_model}' model, CPU) — this is the slow part...")
        with tempfile.TemporaryDirectory() as tmpdir:
            for i, (path, s) in enumerate(ambiguous_jobs, 1):
                print(f"  [{i}/{len(ambiguous_jobs)}] {path} (track {s['audio_position']})...", end=" ")
                lang, conf = detect_track_language(path, s["audio_position"], tmpdir, args.whisper_model)
                if lang is None:
                    print("could not detect (silence/short clip?) — flagging for manual review")
                    results[path].append({**s, "detected": "unknown", "reason": "lang",
                                           "note": "undetected, manual review needed"})
                    continue

                is_kept = normalize_lang(lang) in {normalize_lang(l) for l in keep_langs}
                if is_kept:
                    print(f"detected '{lang}' (conf {conf:.2f}) — matches a kept language, not flagging", end="")
                else:
                    print(f"detected '{lang}' (conf {conf:.2f}) — flagging", end="")
                    results[path].append({**s, "detected": lang, "reason": "lang", "note": f"Whisper-detected, conf {conf:.2f}"})

                # Whether kept or flagged for removal, permanently tag it if
                # it's an MKV — this is what makes future scans skip it.
                if args.apply and path.lower().endswith(".mkv"):
                    ok = tag_mkv_audio_language(path, s["audio_position"], lang)
                    print(f" [tagged as '{lang}' in file]" if ok else " [!! tagging FAILED]")
                else:
                    print()

    matches = sorted((p, f) for p, f in results.items() if f)

    with open(args.output, "w", encoding="utf-8") as f:
        for path, flagged in matches:
            positions = ",".join(f"{s['audio_position']}:{s['reason']}" for s in flagged)
            info = ", ".join(f"{s['detected'] or 'und'}({s['channels']}ch {s['codec']}, "
                              f"track {s['audio_position']}, {s['note']})" for s in flagged)
            f.write(f"{path}\t{positions}\t{info}\n")

    print(f"\n{len(matches)} file(s) written to: {args.output}\n")
    for path, flagged in matches:
        info = ", ".join(f"{s['detected'] or 'und'} (track {s['audio_position']}, {s['note']})" for s in flagged)
        print(f"  {path}\n      -> {info}")

    if errors:
        print(f"\n{len(errors)} file(s) could not be probed and were skipped:")
        for path, err in errors:
            print(f"  {path}: {err}")

    print(f"\nOpen {args.output}, review/edit lines (pay extra attention to any marked "
          f"'manual review needed'), then run:")
    print(f'  python remove_foreign_audio.py --from-list "{args.output}" --apply')


if __name__ == "__main__":
    main()