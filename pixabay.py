"""Vertical-first Pixabay stock video search."""
import os

import requests

API = "https://pixabay.com/api/videos/"
FALLBACKS = ["ancient ruins", "dark clouds", "candle light"]


def candidates(query, key, used):
    r = requests.get(API, timeout=30, params={"key": key, "q": query[:90],
                                              "per_page": 50, "safesearch": "true"})
    if r.status_code != 200:   # body me key nahi hoti, URL print mat karo
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:150]}")
    found = []
    for hit in r.json().get("hits", []):
        if hit["id"] in used or hit.get("duration", 0) < 4:
            continue
        files = [v for v in hit.get("videos", {}).values()
                 if v.get("url") and 0 < v.get("size", 0) < 40_000_000 and v.get("width", 0) >= 540]
        if not files:
            continue
        best = max(files, key=lambda v: min(v["width"], 1080) * v["height"])
        found.append((best["height"] > best["width"], hit["id"], best["url"]))
    found.sort(key=lambda x: not x[0])   # vertical first, relevance order kept
    return found


def fetch_clip(query, path, used):
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        return False
    for q in [query] + FALLBACKS:
        try:
            for _, vid, url in candidates(q, key, used)[:3]:
                with requests.get(url, stream=True, timeout=120) as r:
                    r.raise_for_status()
                    with open(path, "wb") as f:
                        for chunk in r.iter_content(1 << 20):
                            f.write(chunk)
                used.add(vid)
                return True
        except Exception as e:
            # never print the URL: it contains the API key
            print(f"  pixabay '{q}' fail: {e if isinstance(e, RuntimeError) else type(e).__name__}")
    return False
