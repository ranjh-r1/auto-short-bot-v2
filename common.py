"""Shared helpers: config, ffmpeg, Gemini REST."""
import json
import os
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

import requests

# Hindi text print karte waqt crash na ho
for _stream in (sys.stdout, sys.stderr):
    _stream.reconfigure(encoding="utf-8", errors="replace")

# keys se space aur chhupe characters hatao
for _name in ("GEMINI_API_KEY", "PIXABAY_API_KEY", "CF_ACCOUNT_ID", "CF_API_TOKEN",
              "OPENROUTER_API_KEY", "YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"):
    if _name in os.environ:
        _value = "".join(c for c in os.environ[_name]
                         if unicodedata.category(c) != "Cf" and not c.isspace())
        if not _value.isascii():
            sys.exit(f"{_name} me galat character hai. Secret dobara paste karo.")
        os.environ[_name] = _value

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
W, H, FPS = 1080, 1920, 30
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"


def load_json(name, default=None):
    path = ROOT / name
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def run(cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {r.stderr[-1500:]}")
    return r


def ffmpeg(*args):
    return run(["ffmpeg", "-y", "-hide_banner", "-nostdin", *args])


def duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path])
    return float(out.stdout.strip())


def gemini(model, body, tries=2):
    """REST call (no heavy SDK, so Termux install stays easy)."""
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY set nahi hai")
    for attempt in range(1, tries + 1):
        r = requests.post(GEMINI_URL.format(model), json=body,
                          headers={"x-goog-api-key": key}, timeout=180)
        if r.status_code in (500, 502, 503, 504) and attempt < tries:
            time.sleep(10 * attempt)
            continue
        if r.status_code != 200:
            raise RuntimeError(f"{model} HTTP {r.status_code}: {r.text[:200]}")
        return r.json()
