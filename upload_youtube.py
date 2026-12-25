"""Resumable chunked upload using plain REST, with SEO-friendly metadata."""
import os
import re
import time

import requests

CHUNK = 4 * 1024 * 1024


def _clean(s):
    return str(s).replace("<", "").replace(">", "")


def make_title(title, shorts_tag=False):
    """Title me hashtag nahi (taaki description ke topic hashtags video ke upar dikhein)."""
    title = re.sub(r"#\w+", "", _clean(title))
    title = re.sub(r"\s+", " ", title).strip(" -|:·.")
    tag = " #Shorts" if shorts_tag else ""
    limit = 100 - len(tag)
    if len(title) > limit:
        title = title[:limit + 1].rsplit(" ", 1)[0][:limit]
    return title + tag


def build_description(meta, cfg):
    raw = _clean(meta["description"])
    found = [t for t in dict.fromkeys(re.findall(r"#\w+", raw))
             if t.lower() not in ("#kids", "#shorts")]
    body = re.sub(r"\n{3,}", "\n\n", re.sub(r"#\w+", "", raw)).strip()
    for t in cfg.get("default_hashtags", ["#IndianHistory", "#History", "#Mystery"]):
        if len(found) < 3 and t.lower() not in [x.lower() for x in found]:
            found.append(t)
    hashtags = " ".join(found[:3] + ["#Shorts"])      # pehle 3 video ke upar dikhte hain
    parts = [body]
    footer = _clean(cfg.get("description_footer", "")).strip()
    if footer:
        parts.append(footer)
    parts.append(hashtags)
    return "\n\n".join(parts)[:4900]


def clean_tags(tags, base):
    out, seen, size = [], set(), 0
    for t in list(tags) + list(base):
        t = _clean(t).strip("# ").strip()
        if not t or t.lower() in seen:
            continue
        size += len(t) + 3
        if size > 480:
            break
        seen.add(t.lower())
        out.append(t)
    return out


def access_token():
    r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
        "client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"})
    if r.status_code != 200:
        raise RuntimeError(f"YouTube token fail ({r.status_code}): {r.text[:200]}")
    return r.json()["access_token"]


def upload(path, meta, cfg):
    token, size = access_token(), os.path.getsize(path)
    title = make_title(meta["title"], cfg.get("shorts_tag_in_title", False))
    body = {"snippet": {"title": title,
                        "description": build_description(meta, cfg),
                        "tags": clean_tags(meta["tags"], cfg.get("base_tags", [])),
                        "categoryId": cfg["category_id"],
                        "defaultLanguage": "hi", "defaultAudioLanguage": "hi"},
            "status": {"privacyStatus": cfg["privacy"], "selfDeclaredMadeForKids": False,
                       "containsSyntheticMedia": cfg["contains_synthetic_media"]}}
    r = requests.post("https://www.googleapis.com/upload/youtube/v3/videos", timeout=60,
                      params={"uploadType": "resumable", "part": "snippet,status"}, json=body,
                      headers={"Authorization": f"Bearer {token}", "X-Upload-Content-Type": "video/mp4",
                               "X-Upload-Content-Length": str(size)})
    if r.status_code != 200:
        raise RuntimeError(f"Upload start fail ({r.status_code}): {r.text[:300]}")
    session, offset, failures = r.headers["Location"], 0, 0
    auth = {"Authorization": f"Bearer {token}"}
    with open(path, "rb") as f:
        while True:
            try:
                if failures:   # ask the server how much it already has
                    r = requests.put(session, timeout=60,
                                     headers={**auth, "Content-Range": f"bytes */{size}"})
                else:
                    f.seek(offset)
                    data = f.read(CHUNK)
                    r = requests.put(session, data=data, timeout=300, headers={
                        **auth, "Content-Range": f"bytes {offset}-{offset + len(data) - 1}/{size}"})
                if r.status_code in (200, 201):
                    return r.json()["id"]
                if r.status_code == 308:
                    got = r.headers.get("Range")
                    offset = int(got.rsplit("-", 1)[1]) + 1 if got else 0
                    failures = 0
                    continue
                if r.status_code < 500 and r.status_code != 429:
                    raise RuntimeError(f"Upload fail ({r.status_code}): {r.text[:300]}")
            except requests.RequestException as e:
                print("upload network error:", type(e).__name__)
            failures += 1
            if failures > 5:
                raise RuntimeError("Upload 5 baar fail. YouTube Studio check karo, phir dobara chalao")
            time.sleep(min(2 ** failures, 30))
