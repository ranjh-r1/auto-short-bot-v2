"""Shared helpers: config, ffmpeg, Gemini REST."""
import json
import os
import subprocess
import time
from pathlib import Path

import requests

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
