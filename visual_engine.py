
import base64
import os
import random
import time

import requests
import pixabay
from common import BUILD, H, W, ffmpeg

MODEL = "@cf/black-forest-labs/flux-1-schnell"


def flux(prompt, path, seed):
    account = os.environ.get("CF_ACCOUNT_ID")
    token = os.environ.get("CF_API_TOKEN")

    if not (account and token):
        return False

    url = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/{MODEL}"

    for attempt in (1, 2, 3):
        try:
            r = requests.post(
                url,
                timeout=120,
                headers={"Authorization": f"Bearer {token}"},
                json={"prompt": prompt[:2048], "steps": 6, "seed": seed}
            )

            if r.status_code != 200:
                raise ValueError(f"HTTP {r.status_code}: {r.text[:300]}")

            data = base64.b64decode(r.json()["result"]["image"])

            if len(data) < 5000:
                raise ValueError("image khali")

            path.write_bytes(data)
            return True

        except Exception as e:
            print(f"  flux try {attempt} fail:", str(e)[:320])
            time.sleep(4 * attempt)

    return False


def background(path, index, seconds):
    color = ["0x1b1030", "0x2a1508", "0x071f26", "0x240b12"][index % 4]

    ffmpeg(
        "-f", "lavfi",
        "-i", f"color=c={color}:s=270x480:r=30",
        "-vf", f"noise=alls=28:allf=t,gblur=sigma=2,scale={W}:{H},vignette=PI/4",
        "-t", f"{seconds:.3f}",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-pix_fmt", "yuv420p",
        path
    )


def get_visuals(scenes, cfg, timings):
    used, out = set(), []
    base_seed = random.randint(1, 10**6)

    for i, (sc, t) in enumerate(zip(scenes, timings)):
        image = BUILD / f"img{i}.jpg"
        video = BUILD / f"stock{i}.mp4"

        prompt = f"{sc['image_prompt']}. {cfg['art_style']}"

        if flux(prompt, image, base_seed + i):
            out.append(("image", image))

        elif pixabay.fetch_clip(sc["stock_keywords"], video, used):
            out.append(("video", video))

        else:
            if os.environ.get("DRY_RUN") != "1":
                raise RuntimeError(
                    "Asli visual nahi mila, black video upload nahi hogi"
                )

            video = BUILD / f"bg{i}.mp4"
            background(video, i, t["duration"])
            out.append(("video", video))

        print(f"Visual {i + 1}: {out[-1][1].name}")

    return out
