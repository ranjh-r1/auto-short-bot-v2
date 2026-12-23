"""Neural voice + word timings. Output per scene: wav path, duration, [(word_start, word_end)]."""
import asyncio
import base64
import re
import time

from common import BUILD, duration, ffmpeg, gemini, run

NORM = "loudnorm=I=-15:TP=-1.5:LRA=11,aresample=44100"


def cut(src, out, start, end, pause):
    """Trim [start,end], normalise, add pause, round to whole video frames."""
    import math
    total = math.ceil((end - start + pause) * 30) / 30
    ffmpeg("-i", src, "-af", f"atrim={start:.3f}:{end:.3f},asetpts=PTS-STARTPTS,{NORM},"
           f"apad,atrim=0:{total:.4f}", "-ac", "2", "-ar", "44100", out)
    if out.stat().st_size < 2048:
        raise RuntimeError("Audio bahut chhota/khali hai")
    return total


async def _edge(text, cfg, path):
    import edge_tts
    com = edge_tts.Communicate(text, cfg["edge_voice"], rate=cfg["edge_rate"],
                               pitch=cfg["edge_pitch"], boundary="WordBoundary")
    words = []
    with open(path, "wb") as f:
        async for chunk in com.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / 1e7
                words.append((start, start + chunk["duration"] / 1e7))
    return words


def edge_voice(scenes, cfg):
    out = []
    for i, sc in enumerate(scenes):
        raw, wav = BUILD / f"raw{i}.mp3", BUILD / f"voice{i}.wav"
        for attempt in (1, 2, 3):
            try:
                words = asyncio.run(asyncio.wait_for(_edge(sc["voice"], cfg, raw), 90))
                if not words or raw.stat().st_size < 2048:
                    raise RuntimeError("edge-tts se audio/timing nahi mila")
                break
            except Exception:
                if attempt == 3:
                    raise
                time.sleep(5 * attempt)
        start = max(words[0][0] - 0.03, 0)
        end = min(words[-1][1] + 0.12, duration(raw))
        total = cut(raw, wav, start, end, cfg["scene_pause"])
        out.append({"wav": wav, "duration": total,
                    "words": [(a - start, b - start) for a, b in words]})
    return out


def _spread(text, start, end):
    """Approximate word timings by character length."""
    words = text.split()
    total = sum(len(w) + 1 for w in words)
    t, out = start, []
    for w in words:
        span = (end - start) * (len(w) + 1) / total
        out.append((t, t + span))
        t += span
    return out


def split_points(path, texts):
    """Find scene boundaries in one long take using real silences."""
    total = duration(path)
    log = run(["ffmpeg", "-hide_banner", "-i", path, "-af", "silencedetect=noise=-35dB:d=0.18",
               "-f", "null", "-"]).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    silences = list(zip(starts, ends))
    sizes = [len(t) for t in texts]
    cuts, prev = [], 0.0
    for i in range(len(texts) - 1):
        want = total * sum(sizes[:i + 1]) / sum(sizes)
        near = [s for s in silences if s[0] > prev + 1 and abs((s[0] + s[1]) / 2 - want) < 2.5]
        if not near:
            raise RuntimeError("Gemini audio me scene boundary saaf nahi mili")
        a, b = min(near, key=lambda s: abs((s[0] + s[1]) / 2 - want))
        cuts.append((a, b))
        prev = b
    starts_ = [0.0] + [b for _, b in cuts]
    ends_ = [a for a, _ in cuts] + [total]
    return list(zip(starts_, ends_))


def gemini_voice(scenes, cfg):
    """ONE request for the whole script (free TTS quota is very small)."""
    texts = [s["voice"] for s in scenes]
    data = gemini(cfg["gemini_tts_model"], {
        "contents": [{"role": "user", "parts": [{
            "text": "\n\n".join(texts),
            "speechMetadata": {"style": cfg["gemini_style"]}}]}],
        "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
            "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": cfg["gemini_voice"]}}}}})
    part = data["candidates"][0]["content"]["parts"][0]["inlineData"]
    blob = base64.b64decode(part["data"])
    raw = BUILD / "gemini_full.wav"
    if blob[:4] == b"RIFF":
        raw.write_bytes(blob)
    else:   # headerless 16-bit PCM
        pcm = BUILD / "gemini_full.pcm"
        pcm.write_bytes(blob)
        ffmpeg("-f", "s16le", "-ar", "24000", "-ac", "1", "-i", pcm, raw)
    out = []
    for i, (a, b) in enumerate(split_points(raw, texts)):
        wav = BUILD / f"voice{i}.wav"
        total = cut(raw, wav, a, b, cfg["scene_pause"])
        out.append({"wav": wav, "duration": total, "words": _spread(texts[i], 0.02, b - a)})
    return out


def synthesize(scenes, cfg):
    engines = {"edge": edge_voice, "gemini": gemini_voice}
    last = None
    for name in cfg["voice_order"]:
        try:
            print("Voice:", name)
            return engines[name](scenes, cfg)
        except Exception as e:
            last = e
            print(f"  {name} fail:", str(e)[:200])
    raise RuntimeError(f"Koi voice engine nahi chala: {last}")
