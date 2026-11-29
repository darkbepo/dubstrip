#!/usr/bin/env python3
r"""
audio_lang_id.py — Shared helpers for find_foreign_audio.py and
remove_foreign_audio.py: probing audio tracks and, when metadata alone
can't tell us the language (an 'und'/untagged track sitting alongside
other tracks), using Whisper speech recognition on a short sample to
actually identify it.

Not meant to be run directly — imported by the other two scripts, which
must live in the same folder as this file.

First-time setup (once):
    pip install faster-whisper --break-system-packages
The first time a Whisper model is actually used, it downloads itself
(a few hundred MB depending on model size) and is cached locally after
that — this requires internet access on that first run only.
"""

import json
import os
import shutil
import subprocess
import sys

UNDEFINED_LANGS = {"", "und", "unk", "undefined", "n/a"}
DEFAULT_KEEP_LANGS = {"eng", "en", "english"}

# Whisper's detect-language step only needs ~30s of clear speech; we grab a
# bit more and skip past likely cold-opens/credits.
DEFAULT_SAMPLE_START = 180   # seconds into the file to start
DEFAULT_SAMPLE_LENGTH = 90   # seconds to sample

_whisper_model_cache = {}


def run(cmd: list) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def check_dependencies(need_whisper: bool = False, need_mkvpropedit: bool = False):
    missing = [exe for exe in ("ffprobe", "ffmpeg") if shutil.which(exe) is None]
    if need_mkvpropedit and shutil.which("mkvpropedit") is None:
        missing.append("mkvpropedit")
    if missing:
        sys.exit(
            "Missing required tool(s) on PATH: " + ", ".join(missing) + "\n"
            "Install ffmpeg (includes ffprobe): https://www.gyan.dev/ffmpeg/builds/\n"
            "Install MKVToolNix (includes mkvpropedit): https://mkvtoolnix.download/downloads.html#windows"
        )
    if need_whisper:
        try:
            import faster_whisper  # noqa: F401
        except ImportError:
            sys.exit(
                "This requires the 'faster-whisper' package for identifying tracks whose "
                "language isn't tagged. Install it with:\n\n"
                "    pip install faster-whisper --break-system-packages\n\n"
                "(The speech-recognition model itself downloads automatically, once, the "
                "first time it's actually used — needs internet access for that first run.)"
            )


def ffprobe_audio_streams(path: str) -> list:
    """Audio streams in file order; audio_position is 0-based and matches
    ffmpeg's 0:a:N stream specifier."""
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "a",
        "-show_entries", "stream=index,codec_name,channels:stream_tags=language,title:stream_disposition=comment",
        "-of", "json", path,
    ]
    result = run(cmd)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    data = json.loads(result.stdout or "{}")
    streams = data.get("streams", [])
    out = []
    for pos, s in enumerate(streams):
        tags = s.get("tags", {}) or {}
        disposition = s.get("disposition", {}) or {}
        out.append({
            "abs_index": s["index"],
            "audio_position": pos,
            "language": (tags.get("language") or "").strip().lower(),
            "title": tags.get("title", ""),
            "codec": s.get("codec_name", "?"),
            "channels": s.get("channels", "?"),
            "comment_flag": bool(disposition.get("comment", 0)),
        })
    return out


_COMMENTARY_WORDS = ("commentary", "director's cut audio", "cast and crew")


def is_commentary_track(stream: dict) -> bool:
    """True if the track is flagged as commentary via the Matroska/MP4
    'comment' disposition, OR its title text says so (the far more common
    case in practice — most rips only set the title, not the flag)."""
    if stream.get("comment_flag"):
        return True
    title = (stream.get("title") or "").lower()
    return any(word in title for word in _COMMENTARY_WORDS)


def get_whisper_model(model_size: str):
    """Loads (once) and caches a Whisper model for reuse across many tracks
    in the same run — reloading per-track would be wasteful."""
    if model_size not in _whisper_model_cache:
        from faster_whisper import WhisperModel
        print(f"  (loading Whisper '{model_size}' model — first use in this run only)")
        _whisper_model_cache[model_size] = WhisperModel(model_size, device="cpu", compute_type="int8")
    return _whisper_model_cache[model_size]


def detect_track_language(path: str, audio_position: int, tmpdir: str,
                           model_size: str = "small",
                           sample_start: int = DEFAULT_SAMPLE_START,
                           sample_length: int = DEFAULT_SAMPLE_LENGTH):
    """Extracts a short sample of one audio track and runs Whisper's
    language detection on it. Returns (lang_code, confidence) — lang_code
    is a 2-letter ISO code like 'en'/'it', or (None, 0.0) if extraction or
    detection failed (e.g. the sample was silence)."""
    wav_path = os.path.join(tmpdir, f"probe_{audio_position}.wav")
    cmd = ["ffmpeg", "-v", "error", "-y"]
    if sample_start > 0:
        cmd += ["-ss", str(sample_start)]
    if sample_length > 0:
        cmd += ["-t", str(sample_length)]
    cmd += ["-i", path, "-map", f"0:a:{audio_position}", "-ac", "1", "-ar", "16000", wav_path]
    result = run(cmd)

    if (result.returncode != 0 or not os.path.exists(wav_path) or os.path.getsize(wav_path) < 1000):
        # Sampled window may have been silence/near the file's end for a
        # short file — retry once from the very start.
        cmd2 = ["ffmpeg", "-v", "error", "-y", "-i", path,
                "-map", f"0:a:{audio_position}", "-t", "90", "-ac", "1", "-ar", "16000", wav_path]
        run(cmd2)
        if not os.path.exists(wav_path) or os.path.getsize(wav_path) < 1000:
            return (None, 0.0)

    try:
        model = get_whisper_model(model_size)
        segments, info = model.transcribe(wav_path, beam_size=1, vad_filter=True,
                                           condition_on_previous_text=False)
        # info.language / info.language_probability are populated before any
        # segment text is generated — we deliberately never iterate
        # `segments`, so this stays a detection step, not a full transcription.
        return (info.language, info.language_probability)
    except Exception:
        return (None, 0.0)
    finally:
        if os.path.exists(wav_path):
            os.remove(wav_path)


def normalize_lang(code: str) -> str:
    """Loose 3-letter -> 2-letter normalization for the handful of languages
    likely to come up, so a keep_langs set written with 3-letter codes still
    matches Whisper's 2-letter output. Falls back to the code unchanged."""
    THREE_TO_TWO = {
        "eng": "en", "ita": "it", "dan": "da", "deu": "de", "ger": "de",
        "fra": "fr", "fre": "fr", "spa": "es", "por": "pt", "jpn": "ja",
        "kor": "ko", "chi": "zh", "zho": "zh", "rus": "ru", "nld": "nl",
        "dut": "nl", "swe": "sv", "nor": "no", "fin": "fi", "pol": "pl",
    }
    code = (code or "").strip().lower()
    return THREE_TO_TWO.get(code, code)


_TWO_TO_THREE = {
    "en": "eng", "it": "ita", "da": "dan", "de": "deu", "fr": "fra",
    "es": "spa", "pt": "por", "ja": "jpn", "ko": "kor", "zh": "chi",
    "ru": "rus", "nl": "dut", "sv": "swe", "no": "nor", "fi": "fin", "pl": "pol",
}


def two_to_three(code: str) -> str:
    """Best-effort 2-letter -> 3-letter (ISO 639-2) for mkvpropedit's
    classic 'language' field, which doesn't accept 2-letter codes. Falls
    back to the code unchanged if unknown (mkvpropedit will just reject it
    and the caller should treat that as a failure)."""
    return _TWO_TO_THREE.get((code or "").strip().lower(), code)


def tag_mkv_audio_language(path: str, audio_position: int, lang_2letter: str) -> bool:
    """Permanently tags an MKV audio track's language — a header-only edit
    (like mkvpropedit does for subtitles), not a rewrite. mkvpropedit's
    track selector is 1-based per track TYPE, so position 0 -> track:a1."""
    lang3 = two_to_three(lang_2letter)
    selector = f"track:a{audio_position + 1}"
    cmd = ["mkvpropedit", path, "--edit", selector,
           "--set", f"language={lang3}", "--set", f"language-ietf={lang_2letter}"]
    result = run(cmd)
    return result.returncode == 0