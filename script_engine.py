"""Gemini khud topic sochta hai -> funny script (Professor Bholu), model failover. No Wikipedia."""
import json
import os
import random
import re

import requests

from common import gemini

CLICHES = ("follow for more", "like share", "subscribe", "hello dosto", "kya aap jaante",
           "aaj hum seekhenge", "क्या आप जानते", "हेलो दोस्तो", "सब्सक्राइब", "फॉलो",
           "आज हम सीखेंगे")
N_SCENES = 8

CATEGORIES = [
    "bizarre animal facts", "money and saving habits", "sleep and health habits",
    "science myths people believe", "how everyday things work", "space and planets",
    "human body surprises", "food facts and kitchen science", "smart study and memory tricks",
    "internet and phone safety", "weather and nature mysteries", "ocean and bird facts",
    "polite behaviour and life skills", "famous inventions with funny stories",
    "tiny moral story with a twist",
]
FORMATS = [
    "myth vs fact", "Bholu makes a silly mistake and learns the truth", "3 quick tips",
    "mini quiz with the answer revealed at the end", "wait-what-really? surprising fact",
    "Bholu explains it like a gossiping neighbour", "tiny story with a twist ending",
]
HUMOR = [
    "dry sarcasm", "dramatic overreaction", "dadi-nani style taunts",
    "Bholu talking to himself", "innocent confusion", "over-confident teacher who is wrong first",
]


def pick_topic(history):
    done = [h.get("title", "") for h in history if h.get("title")][-60:]
    return {
        "id": f"fun{len(history) + 1}-{random.randint(1000, 9999)}",
        "category": random.choice(CATEGORIES),
        "format": random.choice(FORMATS),
        "humor": random.choice(HUMOR),
        "done": done,
    }


def build_prompt(cfg, topic):
    char = cfg.get("character", "a funny animal teacher")
    avoid = "; ".join(topic["done"]) or "none yet"
    return f"""You write YouTube Shorts for EVERYONE (teens and adults enjoy them as much as kids). Narrator: {char}. He is a funny, warm, slightly dramatic teacher. Think a witty friend, NOT a textbook, NOT baby talk, NOT a nursery rhyme.
IDEA SEED: category = {topic['category']}; format = {topic['format']}; humor style = {topic['humor']}.
First invent ONE specific, surprising topic inside that category. Use only well-known, solid facts you are sure about. If unsure about a number or claim, pick a different topic. No medical advice, no politics, no religion, nothing scary.
Do NOT repeat or resemble these earlier titles: {avoid}
RULES:
- Exactly 8 scenes. Total spoken narration 75-95 words. Each "voice" is 8-13 words. Short punchy lines mixed with slightly longer ones.
- Scene 1 (hook): a funny or unbelievable line in under 10 words that makes people stay. No greeting, no "kya aap jaante hain", no "aaj hum seekhenge".
- Scenes 2-6: ONE joke or surprise every scene, real fact hidden inside the joke. Talk like a friend ("arre", "sach me?", "suno"). No lecture tone, no textbook phrases.
- Scene 7: the most useful or most surprising takeaway, in one simple line.
- Scene 8: a punchline that echoes scene 1 (so the video loops), then ONE fun question for comments. Never ask to like, share, follow or subscribe.
- "voice": natural spoken Hindi in Devanagari. Numbers as words. Use "..." or "—" for comic pauses. No emojis.
- "caption": the SAME sentence in Roman Hinglish with the SAME number of words in the same order.
- "image_prompt": English. Describe {char} in the scene. Funny expressions, a DIFFERENT action and camera angle each scene (close-up, wide, reaction shot, from above, side view). Style: {cfg['art_style']}. No text in image.
- "stock_keywords": 1-2 concrete English words.
- "title": Hinglish, max 65 chars, curiosity or funny, topic keyword in first 3 words. Example: "Billi paani se darti kyun hai? Bholu ka jawab". No ALL CAPS, no "|".
- "description": line 1 = one keyword-rich sentence (max 110 chars) with the topic keyword; line 2 = a teasing question; then EXACTLY 3 hashtags related to the topic. Never #kids.
- "tags": 10-12 tags mixing Hinglish and English phrases people really search.
Reply with only JSON:
{{"title":"","description":"","tags":[],"scenes":[{{"voice":"","caption":"","image_prompt":"","stock_keywords":""}}]}}"""


def parse(text, cfg):
    if not text:
        raise ValueError("Model ne khali response diya")
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("JSON nahi mila")
    return validate(json.loads(text[start:end + 1]), cfg)


def validate(d, cfg):
    if not isinstance(d, dict):
        raise ValueError("JSON object chahiye")
    for k in ("title", "description"):
        if not isinstance(d.get(k), str) or not d[k].strip():
            raise ValueError(f"{k} missing")
    scenes = d.get("scenes")
    if not isinstance(scenes, list) or len(scenes) != N_SCENES:
        raise ValueError(f"Exactly {N_SCENES} scenes chahiye")
    for s in scenes:
        for k in ("voice", "caption", "image_prompt", "stock_keywords"):
            if not isinstance(s, dict) or not isinstance(s.get(k), str) or not s[k].strip():
                raise ValueError(f"Scene me {k} missing")
        if not re.search(r"[\u0900-\u097F]", s["voice"]):
            raise ValueError("voice Devanagari me nahi hai")
    words = sum(len(s["voice"].split()) for s in scenes)
    if not 65 <= words <= 100:
        raise ValueError(f"Word count {words}, 75-95 chahiye")
    spoken = " ".join(s["voice"] + " " + s["caption"] for s in scenes).lower()
    bad = [c for c in CLICHES if c in spoken]
    if bad:
        raise ValueError(f"Cliche mila: {bad}")
    if len(d["title"]) > 70:
        d["title"] = d["title"][:66].rsplit(" ", 1)[0]
    if not isinstance(d.get("tags"), list):
        d["tags"] = []
    d["tags"] = [str(t).strip("# ") for t in d["tags"] if str(t).strip("# ")][:12]

    char = cfg.get("character", "")
    key = char.split(",")[0].split()[-1].lower() if char else ""
    if key:   # character har scene me same dikhe
        for s in scenes:
            if key not in s["image_prompt"].lower():
                s["image_prompt"] = f"{char}, " + s["image_prompt"]
    prompts = [s["image_prompt"].lower().strip() for s in scenes]
    if len(set(prompts)) < N_SCENES:
        raise ValueError("image_prompt repeat ho rahe hain")

    found = re.findall(r"#\w+", d["description"])
    body = re.sub(r"#\w+", "", d["description"]).strip()
    found = [t for t in dict.fromkeys(found) if t.lower() not in ("#kids", "#shorts")][:3]
    d["description"] = body + "\n\n" + " ".join(found)
    return d


def ask_gemini(model, prompt):
    data = gemini(model, {"contents": [{"parts": [{"text": prompt}]}],
                          "generationConfig": {"responseMimeType": "application/json",
                                               "temperature": 1.0}})
    parts = (data.get("candidates") or [{}])[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def ask_openrouter(model, prompt):
    r = requests.post("https://openrouter.ai/api/v1/chat/completions", timeout=180,
                      headers={"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}"},
                      json={"model": model, "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    return r.json()["choices"][0]["message"].get("content")


def ask_any(cfg, prompt):
    calls = [(m, ask_gemini) for m in cfg["script_models"]]
    if os.environ.get("OPENROUTER_API_KEY"):
        calls.append((cfg["openrouter_model"], ask_openrouter))
    errors = []
    for model, fn in calls:
        for attempt in (1, 2):
            try:
                print(f"Script: {model} (try {attempt})")
                return parse(fn(model, prompt), cfg)
            except ValueError as e:   # bad output: retry same model once
                errors.append(f"{model}: {e}")
                print("  reject:", e)
            except Exception as e:    # quota/network: next model
                errors.append(f"{model}: {str(e)[:150]}")
                print("  fail:", str(e)[:150])
                break
    raise RuntimeError("Script nahi bani:\n" + "\n".join(errors))


def generate(cfg, history):
    topic = pick_topic(history)
    print("Seed:", topic["category"], "|", topic["format"], "|", topic["humor"])
    draft = ask_any(cfg, build_prompt(cfg, topic))
    draft["topic_id"] = topic["id"]
    return draft
