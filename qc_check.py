"""Upload se pehle strict gate."""
import json
import re
import sys
from pathlib import Path

from common import run


def check(path):
    path = Path(path).resolve()
    if not path.exists():
        raise RuntimeError(f"QC FAIL: file nahi mili {path}")
    errors = []
    mb = path.stat().st_size / 1024 / 1024
    if not 1 <= mb <= 22:
        errors.append(f"size {mb:.2f} MB (1-22 chahiye)")
    info = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                           "-of", "json", path]).stdout)
    video = [s for s in info["streams"] if s["codec_type"] == "video"]
    if not video or (video[0]["width"], video[0]["height"]) != (1080, 1920):
        errors.append("resolution 1080x1920 nahi hai")
    seconds = float(info["format"]["duration"])
    if not 20 <= seconds <= 58:
        errors.append(f"duration {seconds:.1f}s (20-58 chahiye)")
    if not any(s["codec_type"] == "audio" for s in info["streams"]):
        errors.append("audio stream nahi hai")
    else:
        log = run(["ffmpeg", "-hide_banner", "-i", path, "-vn", "-af", "volumedetect",
                   "-f", "null", "-"]).stderr
        m = re.search(r"mean_volume: (-?[\d.]+) dB", log)
        if not m or float(m.group(1)) <= -40:
            errors.append("audio silent ya bahut dheema")
    if errors:
        raise RuntimeError("QC FAIL: " + "; ".join(errors))
    print(f"QC PASS: {mb:.1f} MB, {seconds:.1f}s")


if __name__ == "__main__":
    check(sys.argv[1] if len(sys.argv) > 1 else "build/final.mp4")
