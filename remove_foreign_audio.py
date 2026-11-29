#!/usr/bin/env python3
r"""
remove_foreign_audio.py — Remove specific non-English audio tracks from
video files via a stream-copy remux (no re-encoding, no quality loss, but
the video stream is still copied byte-for-byte into a new file, so this
takes roughly as long as copying the file).

Meant to be fed the list produced by find_foreign_audio.py:
    python remove_foreign_audio.py --from-list foreign_audio_list.txt --apply

Safety model (this is destructive, unlike subtitle tagging):
  - Re-probes each file's CURRENT audio tracks before doing anything.
  - If a listed track is STILL untagged at removal time (metadata alone
    can't confirm it), it re-runs Whisper detection fresh rather than
    trusting whatever the scan's cached guess was — protects against a
    stale list or a file that's changed since scanning.
  - Refuses to remove a track that re-detection now says is a kept
    language, and refuses to leave a file with zero audio tracks.
  - Writes to a temp file; only replaces the original after verifying the
    new file exists, isn't suspiciously small, and has the expected
    remaining audio track count.
  - Nothing is written unless --apply is passed (dry run by default).

BONUS (with --apply): any surviving track whose language was previously
untagged and got freshly identified during re-verification is also
permanently tagged — via mkvpropedit (cheap header edit) if the file
needed no rewrite, or via metadata flags on the rewrite itself if one was
already happening for some other track's removal. Either way, future
scans won't need to re-run Whisper on that track. This only applies to
MKV/MP4 — AVI doesn't reliably support per-stream language tags.

Usage:
  python remove_foreign_audio.py --from-list foreign_audio_list.txt
  python remove_foreign_audio.py --from-list foreign_audio_list.txt --apply
  python remove_foreign_audio.py "movie.mkv" --positions 1,2 --apply
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from audio_lang_id import (
        ffprobe_audio_streams, check_dependencies, detect_track_language,
        normalize_lang, is_commentary_track, tag_mkv_audio_language, UNDEFINED_LANGS, run,
    )
except ImportError:
    sys.exit("Couldn't import audio_lang_id.py — make sure it's saved in the "
              "same folder as remove_foreign_audio.py.")

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def load_list(list_path: str) -> list:
    """Returns [(path, [(position, reason), ...]), ...]. Accepts both the
    current "pos:reason" format and a bare "pos" (treated as reason="lang")
    for backwards compatibility with lists from before commentary support."""
    entries = []
    with open(list_path, "r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.rstrip("\n")
            if not line.strip() or line.strip().startswith("#"):
                continue
            fields = line.split("\t")
            if len(fields) < 2:
                print(f"Warning: skipping malformed line: {line}")
                continue
            path = fields[0]
            parsed = []
            try:
                for item in fields[1].split(","):
                    item = item.strip()
                    if not item:
                        continue
                    if ":" in item:
                        pos_str, reason = item.split(":", 1)
                    else:
                        pos_str, reason = item, "lang"
                    parsed.append((int(pos_str), reason))
            except ValueError:
                print(f"Warning: skipping line with bad track positions: {line}")
                continue
            if not os.path.isfile(path):
                print(f"Warning: file no longer exists, skipping: {path}")
                continue
            entries.append((path, parsed))
    return entries


def resolve_positions(path: str, requested: list, keep_langs: set,
                       whisper_model: str, tmpdir: str) -> list:
    """Re-checks each requested (position, reason) against the file's
    CURRENT state — this is the safety net against stale data.
    - reason == "commentary": bypass language checks entirely, but
      re-confirm the track is STILL flagged as commentary right now.
    - reason == "lang": apply the language-based checks (kept-language
      skip, and a fresh Whisper re-check for still-untagged tracks).
    Also returns tags_to_apply: {position: 2letter_lang} for any SURVIVING
    track whose language was freshly resolved this run (was untagged,
    Whisper identified it) — used to stamp the correct tag onto it if the
    file ends up being rewritten anyway for some other track's removal."""
    current = ffprobe_audio_streams(path)
    normalized_keep = {normalize_lang(l) for l in keep_langs} | keep_langs

    valid = []
    tags_to_apply = {}
    for pos, reason in requested:
        match = next((s for s in current if s["audio_position"] == pos), None)
        if match is None:
            print(f"  !! Track position {pos} no longer exists — skipping it.")
            continue

        if reason == "commentary":
            if not is_commentary_track(match):
                print(f"  !! Track position {pos} is no longer flagged as commentary — skipping it.")
                continue
            print(f"  Track position {pos} reconfirmed as commentary — will remove.")
            valid.append(pos)
            continue

        # reason == "lang"
        lang = match["language"]
        if lang in keep_langs or normalize_lang(lang) in normalized_keep:
            print(f"  !! Track position {pos} is tagged '{lang}' (a kept language) — skipping it.")
            continue

        if lang in UNDEFINED_LANGS:
            print(f"  Track position {pos} is untagged — re-running detection to confirm...", end=" ")
            detected, conf = detect_track_language(path, pos, tmpdir, whisper_model)
            if detected is None:
                print("could not detect — skipping this track for safety (needs manual review).")
                continue
            if normalize_lang(detected) in normalized_keep:
                print(f"detected '{detected}' (conf {conf:.2f}) — a kept language, skipping removal.")
                tags_to_apply[pos] = detected  # surviving — worth fixing its tag if we rewrite anyway
                continue
            print(f"detected '{detected}' (conf {conf:.2f}) — confirmed non-kept, will remove.")

        valid.append(pos)
    return valid, len(current), tags_to_apply


def process_file(path: str, requested: list, keep_langs: set,
                  whisper_model: str, apply: bool, log_lines: list, tmpdir: str):
    print(f"\n=== {path} ===")
    try:
        valid_positions, total_tracks, tags_to_apply = resolve_positions(path, requested, keep_langs, whisper_model, tmpdir)
    except RuntimeError as e:
        print(f"  !! Could not probe file: {e}")
        log_lines.append(f"{path}\tERROR\tprobe failed: {e}")
        return

    if not valid_positions:
        # Nothing being removed — but if re-detection resolved any
        # previously-untagged surviving track, it's still worth fixing that
        # tag now for MKV (a cheap header edit) so future scans skip it.
        if tags_to_apply and apply and path.lower().endswith(".mkv"):
            for pos, lang in tags_to_apply.items():
                ok = tag_mkv_audio_language(path, pos, lang)
                print(f"  Tagged surviving track {pos} as '{lang}': {'ok' if ok else 'FAILED'}")
                if not ok:
                    log_lines.append(f"{path}\tERROR\tmkvpropedit tagging failed for track {pos}")
        elif tags_to_apply and not path.lower().endswith(".mkv"):
            print(f"  Note: track(s) {list(tags_to_apply)} were identified but this isn't an MKV — "
                  f"no cheap way to tag them without a full rewrite, so they'll stay untagged "
                  f"(will be re-detected on future scans).")
        else:
            print("  Nothing to remove (list was stale, already handled, or re-detection said keep).")
        return

    kept_count = total_tracks - len(valid_positions)
    if kept_count <= 0:
        print(f"  !! Removing these track(s) would leave ZERO audio tracks — refusing, skipping this file.")
        log_lines.append(f"{path}\tSKIPPED\twould have removed all {total_tracks} audio track(s)")
        return

    print(f"  Removing audio track position(s): {valid_positions} (keeping {kept_count} of {total_tracks})")
    if tags_to_apply:
        print(f"  Also stamping corrected language tag(s) on surviving track(s): {tags_to_apply}")
    if not apply:
        print("  [DRY RUN] no changes written")
        return

    p = Path(path)
    tmp_path = str(p.with_name(p.stem + ".tmp_audiofix" + p.suffix))
    if os.path.exists(tmp_path):
        os.remove(tmp_path)

    cmd = ["ffmpeg", "-v", "error", "-y", "-i", path, "-map", "0", "-c", "copy", "-map_metadata", "0"]
    for pos in valid_positions:
        cmd += ["-map", f"-0:a:{pos}"]
    # -metadata:s:a:N targets the OUTPUT file's stream index, which shifts
    # once tracks are removed — map each surviving original position to its
    # new position among survivors before stamping tags.
    surviving_original = [p for p in range(total_tracks) if p not in valid_positions]
    new_index_of = {orig: new for new, orig in enumerate(surviving_original)}
    for orig_pos, lang in tags_to_apply.items():
        if orig_pos in new_index_of:
            cmd += [f"-metadata:s:a:{new_index_of[orig_pos]}", f"language={lang}"]
    cmd += [tmp_path]

    result = run(cmd)
    if result.returncode != 0 or not os.path.exists(tmp_path):
        print(f"  !! ffmpeg failed: {result.stderr.strip()}")
        log_lines.append(f"{path}\tERROR\tffmpeg failed: {result.stderr.strip()[:300]}")
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        return

    new_size = os.path.getsize(tmp_path)
    old_size = os.path.getsize(path)
    if new_size < old_size * 0.5:
        print(f"  !! New file suspiciously small ({new_size:,} vs {old_size:,} bytes) — aborting, original untouched.")
        log_lines.append(f"{path}\tERROR\toutput suspiciously small ({new_size} vs {old_size} bytes)")
        os.remove(tmp_path)
        return

    try:
        new_audio = ffprobe_audio_streams(tmp_path)
    except RuntimeError as e:
        print(f"  !! Could not verify output, aborting: {e}")
        log_lines.append(f"{path}\tERROR\tcould not verify output: {e}")
        os.remove(tmp_path)
        return

    if len(new_audio) != kept_count:
        print(f"  !! Output has {len(new_audio)} audio track(s), expected {kept_count} — aborting, original untouched.")
        log_lines.append(f"{path}\tERROR\toutput has {len(new_audio)} audio tracks, expected {kept_count}")
        os.remove(tmp_path)
        return

    os.remove(path)
    os.rename(tmp_path, path)
    saved = old_size - new_size
    print(f"  Done. {old_size:,} -> {new_size:,} bytes (saved {saved / (1024*1024):.1f} MB)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", nargs="?", help="A single video file (use with --positions)")
    ap.add_argument("--positions", help="Comma-separated 0-based audio track positions to remove (single-file mode, treated as language-based removals)")
    ap.add_argument("--from-list", help="A list file produced by find_foreign_audio.py")
    ap.add_argument("--keep-langs", default="eng", help="Comma-separated language codes considered safe to keep")
    ap.add_argument("--whisper-model", default="small", help="Whisper model for re-verifying untagged tracks")
    ap.add_argument("--apply", action="store_true", help="Actually rewrite files (default: dry run)")
    ap.add_argument("--log-file", help="Append a line ONLY on error/skip to this path")
    args = ap.parse_args()

    check_dependencies(need_whisper=False, need_mkvpropedit=args.apply)
    keep_langs = {l.strip().lower() for l in args.keep_langs.split(",") if l.strip()}

    if args.from_list:
        entries = load_list(args.from_list)
    elif args.path and args.positions:
        entries = [(args.path, [(int(p), "lang") for p in args.positions.split(",")])]
    else:
        ap.error("Provide --from-list <file>, or a single path together with --positions")

    if not entries:
        sys.exit("Nothing to process.")

    log_lines = []
    with tempfile.TemporaryDirectory() as tmpdir:
        for path, positions in entries:
            process_file(path, positions, keep_langs, args.whisper_model, args.apply, log_lines, tmpdir)

    if args.log_file and log_lines:
        with open(args.log_file, "a", encoding="utf-8") as f:
            f.write("\n".join(log_lines) + "\n")

    if not args.apply:
        print("\nThis was a dry run — nothing was written. Re-run with --apply once this looks right.")


if __name__ == "__main__":
    main()