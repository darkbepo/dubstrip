"""Builds a tiny fake media library with ffmpeg for testing."""
import os, subprocess, sys

def make(path, audio):  # audio: list of (lang or None, title or None)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25:duration=4"]
    for i, _ in enumerate(audio):
        cmd += ["-f", "lavfi", "-i", f"sine=frequency={300 + 100*i}:duration=4"]
    cmd += ["-map", "0:v"]
    for i in range(len(audio)):
        cmd += ["-map", f"{i+1}:a"]
    vcodec = ["-c:v", "mpeg4", "-q:v", "2"]
    acodec = ["-c:a", "mp3" if path.endswith(".avi") else "aac", "-b:a", "32k"]
    cmd += vcodec + acodec
    for i, (lang, title) in enumerate(audio):
        if lang:
            cmd += [f"-metadata:s:a:{i}", f"language={lang}"]
        if title:
            cmd += [f"-metadata:s:a:{i}", f"title={title}"]
    cmd += [path]
    subprocess.run(cmd, check=True)

def build(root):
    S = os.path.join(root, "Shows")
    make(f"{S}/Breaking Bad/Season 1/Breaking.Bad.S01E01.Pilot.mkv", [("eng", None), ("ita", None)])
    make(f"{S}/Breaking Bad/Season 1/Breaking.Bad.S01E02.mkv", [("eng", None), ("eng", "Director's Commentary")])
    make(f"{S}/Breaking Bad/Season 2/Breaking.Bad.S02E01.mkv", [("eng", None)])
    make(f"{S}/Breaking Bad/Season 2/Breaking.Bad.S02E02.mkv", [("eng", None), ("deu", None), ("spa", None)])
    make(f"{S}/The Office/the.office.s03e04.mp4", [("eng", None), ("spa", None)])
    M = os.path.join(root, "Movies")
    make(f"{M}/Amelie (2001).mkv", [("fra", None), ("eng", None)])
    make(f"{M}/Home Video.mkv", [(None, None), (None, None)])
    make(f"{M}/Only Italian.mkv", [("ita", None)])

if __name__ == "__main__":
    build(sys.argv[1])
