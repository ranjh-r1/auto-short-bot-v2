"""Orchestrator. DRY_RUN=1 -> video banao, upload mat karo."""
import json
import os
import shutil
import sys
import traceback
from datetime import datetime, timezone

import qc_check
import render_engine
import script_engine
import upload_youtube
import visual_engine
import voice_engine
from common import BUILD, ROOT, load_json


def make_video(meta, cfg):
    shutil.rmtree(BUILD, ignore_errors=True)
    BUILD.mkdir()
    (BUILD / "script.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    scenes = meta["scenes"]
    timings = voice_engine.synthesize(scenes, cfg)
    visuals = visual_engine.get_visuals(scenes, cfg, timings)
    video = render_engine.render(scenes, visuals, timings, cfg)
    qc_check.check(video)
    return video


def main():
    cfg = load_json("config.json")
    history = load_json("history.json", [])
    dry = os.environ.get("DRY_RUN") == "1"
    if not dry:   # fail before spending quota
        missing = [k for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")
                   if not os.environ.get(k)]
        if missing:
            print("Missing secrets:", ", ".join(missing))
            return 1
        upload_youtube.access_token()

    meta = script_engine.generate(cfg, history)
    for attempt in (1, 2):
        try:
            video = make_video(meta, cfg)
            break
        except Exception:
            traceback.print_exc()
            if attempt == 2:
                return 1
    if dry:
        print("DRY RUN ok:", meta["title"], "->", video)
        return 0

    video_id = upload_youtube.upload(video, meta, cfg)
    history.append({"topic_id": meta["topic_id"], "title": meta["title"], "id": video_id,
                    "date": datetime.now(timezone.utc).isoformat()})
    (ROOT / "history.json").write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Uploaded: https://youtube.com/shorts/{video_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
