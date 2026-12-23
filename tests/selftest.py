"""Bina kisi API key ke render + QC test (nakli awaaz = beep)."""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import qc_check
import render_engine
import script_engine
import upload_youtube
import visual_engine
import voice_engine
from common import BUILD, ffmpeg, load_json

shutil.rmtree(BUILD, ignore_errors=True)
BUILD.mkdir()
cfg = load_json("config.json")
scene = {"voice": "यह सिर्फ़ एक परीक्षण वाक्य है जिससे वीडियो जाँचा जाएगा आज",
         "caption": "Yeh sirf ek parikshan vakya hai jisse video jaancha jayega aaj",
         "image_prompt": "test", "stock_keywords": "test"}
scenes = [dict(scene) for _ in range(6)]
script_engine.validate({"title": "Test", "description": "a\nb", "tags": [], "scenes": scenes})
assert len(upload_youtube.make_title("word " * 40)) <= 100

timings = []
for i in range(6):
    raw, wav = BUILD / f"raw{i}.wav", BUILD / f"voice{i}.wav"
    ffmpeg("-f", "lavfi", "-i", f"sine=frequency={300 + 40 * i}:duration=5", raw)
    total = voice_engine.cut(raw, wav, 0, 5, 0.15)
    timings.append({"wav": wav, "duration": total,
                    "words": voice_engine._spread(scene["voice"], 0.02, 5)})

ffmpeg("-f", "lavfi", "-i", "testsrc2=s=1024x1024", "-frames:v", "1", BUILD / "img.jpg")
visuals = [("image", BUILD / "img.jpg")] * 3
for i in range(3, 6):
    visual_engine.background(BUILD / f"bg{i}.mp4", i, timings[i]["duration"])
    visuals.append(("video", BUILD / f"bg{i}.mp4"))
qc_check.check(render_engine.render(scenes, visuals, timings, cfg))
print("SELFTEST OK")
