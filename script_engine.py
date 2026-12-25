"""Topic -> Wikipedia facts -> script -> fact review, with model failover."""
import json
import os
import re

import requests

from common import gemini, load_json

UA = {"User-Agent": "auto-short-bot/2.0 (personal educational project)"}
CLICHES = ("follow for more", "like share", "subscribe", "hello dosto", "kya aap jaante",
           "क्या आप जानते", "हेलो दोस्तो", "सब्सक्राइब", "फॉलो")
N_SCENES = 8


def pick_topic(history):
    used = {h.get("topic_id") for h in history}
    for t in load_json("topics.json", []):
        if t["id"] not in used:
            return t
    done = [h.get("title", "") for h in history][-40:]
    return {"id": f"auto{len(history) + 1}", "wiki": "",
            "topic": "a lesser known, well documented Indian history or lost place mystery",
            "angle": "Choose something different from these titles: " + "; ".join(done)}


def wiki_facts(title):
    """Free grounding text. Empty string if unavailable."""
    if not title:
        return ""
    try:
        r = requests.get("https://en.wikipedia.org/w/api.php", headers=UA, timeout=20, params={
            "action": "query", "format": "json", "generator": "search", "gsrsearch": title,
            "gsrlimit": 1, "prop": "extracts", "explaintext": 1})
        r.raise_for_status()
        pages = r.json()["query"]["pages"]
        return next(iter(pages.values())).get("extract", "")[:7000]
    except Exception as e:
        print("Wikipedia facts nahi mile:", str(e)[:100])
        return ""


def build_prompt(topic, facts, style):
    source = (f"SOURCE FACTS (use only facts supported by this text):\n{facts}\n" if facts else
              "No source text: state only widely accepted facts and avoid exact numbers you are unsure of.\n")
    return f"""You are a master Hindi storyteller who narrates Indian history, lost places and folklore like a campfire story. You write YouTube Shorts that people watch twice.
TOPIC: {topic['topic']}
ANGLE: {topic['angle']}
{source}
RULES:
- Exactly 8 scenes. Total spoken narration 75-95 words. Each "voice" is 8-13 words. Alternate short punchy lines with slightly longer ones.
- Every scene has ONE concrete detail from the source (a name, year, number, place or object). No vague filler.
- Scene 1 (hook): a shocking contradiction or impossible-sounding fact in under 10 words. No greeting, no "kya aap jaante hain".
- Scenes 2-4: build mystery. Each scene ends with an unanswered question that the next scene answers. Use "socho" style direct address once.
- Scene 5: the twist or reveal. It must change how the viewer sees the story.
- Scenes 6-7: what is still visible or proven today, and the human cost or emotion.
- Scene 8: a satisfying payoff that echoes the first line (so the video loops), then ONE direct question for comments. Never ask to like, share, follow or subscribe.
- Clearly say when something is a legend or unproven ("kehte hain", "maana jaata hai"). Never present folklore as fact. No politics or religious comparisons.
- "voice": natural spoken Hindi in Devanagari. Write numbers as words. Use "..." or "—" for dramatic pauses. No emojis.
- "caption": the SAME sentence in Roman Hinglish with the SAME number of words in the same order.
- "image_prompt": English, cinematic and concrete, period-accurate, style: {style}. No text in image. EVERY scene must show a DIFFERENT subject and camera angle (wide view, close-up detail, aerial, interior, silhouette, people, objects). Never reuse a composition.
- "stock_keywords": 1-2 concrete English words.
- "title": Hinglish, max 65 chars. Main place or person name in the first 3 words, then a curiosity gap. Example: "Kuldhara: Raaton-raat gaon kyun khaali hua?". No ALL CAPS, no "|".
- "description": line 1 = one keyword-rich sentence (max 110 chars) containing the topic name; line 2 = a question teasing the story; then EXACTLY 3 hashtags (two topic-specific + #IndianHistory). Never #kids.
- "tags": 10-12 tags mixing Hinglish and English phrases people really search (e.g. "kuldhara village history", "haunted places in india").
Reply with only JSON:
{{"title":"","description":"","tags":[],"scenes":[{{"voice":"","caption":"","image_prompt":"","stock_keywords":""}}]}}"""


def parse(text):
    if not text:
        raise ValueError("Model ne khali response diya")
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("JSON nahi mila")
    return validate(json.loads(text[start:end + 1]))


def validate(d):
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
                                               "temperature": 0.9}})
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
                return parse(fn(model, prompt))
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
    print("Topic:", topic["topic"])
    facts = wiki_facts(topic.get("wiki"))
    draft = ask_any(cfg, build_prompt(topic, facts, cfg["art_style"]))
    if cfg.get("fact_review") and facts:
        review = (build_prompt(topic, facts, cfg["art_style"])
                  + "\n\nYou are now the strict editor. Fix every claim the source does not support, "
                    "weaken nothing that is true, make the hook stronger, keep all rules. "
                    "Return the full corrected JSON.\nDRAFT:\n" + json.dumps(draft, ensure_ascii=False))
        try:
            draft = ask_any(cfg, review)
        except Exception as e:
            print("Fact review skip hua:", str(e)[:150])
    draft["topic_id"] = topic["id"]
    return draft
