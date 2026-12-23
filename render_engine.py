"""Ken Burns shots -> concat -> captions + gradient + audio mix in one final encode."""
import glob
import random
import shutil

from common import BUILD, FPS, H, ROOT, W, ffmpeg

YELLOW, WHITE = r"{\c&H00D7FF&}", r"{\c&HFFFFFF&}"
ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", "-r", str(FPS)]


def motion(mode, frames):
    """zoompan expressions: zoom in, zoom out, pan."""
    p = f"(on/{max(frames - 1, 1)})"
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    return [(f"1+0.14*{p}", cx, cy),
            (f"1.16-0.14*{p}", cx, cy),
            ("1.14", f"(iw-iw/zoom)*{p}", cy),
            ("1.14", f"(iw-iw/zoom)*(1-{p})", cy)][mode % 4]


def shot(kind, src, frames, mode, out):
    if kind == "image":
        z, x, y = motion(mode, frames)
        vf = (f"scale=2160:3840:force_original_aspect_ratio=increase:flags=lanczos,crop=2160:3840,"
              f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps={FPS},"
              "unsharp=5:5:0.5,eq=saturation=1.08,setsar=1")
        ffmpeg("-i", src, "-vf", vf, "-frames:v", frames, *ENC, out)
    else:
        punch = 1.0 if mode % 2 == 0 else 1.12
        vf = (f"scale={int(W * punch)}:{int(H * punch)}:force_original_aspect_ratio=increase,"
              f"crop={W}:{H},fps={FPS},setsar=1")
        ffmpeg("-stream_loop", "-1", "-i", src, "-an", "-vf", vf, "-frames:v", frames, *ENC, out)


def scene_shots(visuals, timings):
    files, mode = [], 0
    for i, ((kind, src), t) in enumerate(zip(visuals, timings)):
        frames = round(t["duration"] * FPS)
        # long scenes get two shots, so something changes every 2-4 seconds
        parts = [frames // 2, frames - frames // 2] if frames > 4 * FPS else [frames]
        for j, n in enumerate(parts):
            out = BUILD / f"shot{i}_{j}.mp4"
            shot(kind, src, n, mode, out)
            files.append(out)
            mode += 1
    return files


def ts(sec):
    cs = max(int(round(sec * 100)), 0)
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def chunks(words, size=3):
    groups = [words[i:i + size] for i in range(0, len(words), size)]
    if len(groups) > 1 and len(groups[-1]) == 1:
        groups[-2] = groups[-2] + groups.pop()
    return groups


def caption_times(n, spoken):
    """Map n caption words onto the spoken word timings (1:1 when counts match)."""
    m = len(spoken)
    out = []
    for i in range(n):
        pos = i * m / n
        k = min(int(pos), m - 1)
        a, b = spoken[k]
        out.append(a + (b - a) * (pos - k))
    return out


def write_ass(scenes, timings, path):
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font_name()},112,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,7,3,5,80,170,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events, offset = [], 0.0
    for sc, t in zip(scenes, timings):
        words = sc["caption"].replace("{", "").replace("}", "").replace("\\", "").split()
        starts = caption_times(len(words), t["words"])
        ends = starts[1:] + [t["words"][-1][1] + 0.12]
        index = 0
        for group in chunks(words):
            for k in range(len(group)):
                text = " ".join((YELLOW + w + WHITE) if j == k else w for j, w in enumerate(group))
                a, b = offset + starts[index], offset + min(ends[index], t["duration"])
                events.append(f"Dialogue: 0,{ts(a)},{ts(b)},Cap,,0,0,0,,{{\\pos(495,1330)}}{text}")
                index += 1
        offset += t["duration"]
    path.write_text(head + "\n".join(events) + "\n", encoding="utf-8")


def font_file():
    fonts = sorted(glob.glob(str(ROOT / "assets/fonts/*.ttf")))
    if fonts:
        return fonts[0]
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              "/system/fonts/Roboto-Bold.ttf", "/system/fonts/DroidSans-Bold.ttf"):
        if (ROOT / p).exists():
            print("WARNING: assets/fonts me .ttf nahi hai, system font use ho raha hai")
            return p
    raise RuntimeError("Koi bold font nahi mila. assets/fonts/ me .ttf daalo")


def font_name():
    return {"Poppins-Bold": "Poppins", "Poppins-ExtraBold": "Poppins ExtraBold",
            "Montserrat-ExtraBold": "Montserrat ExtraBold", "DejaVuSans-Bold": "DejaVu Sans",
            "Roboto-Bold": "Roboto", "DroidSans-Bold": "Droid Sans"}.get(
                font_file().rsplit("/", 1)[-1][:-4], "Sans")


def render(scenes, visuals, timings, cfg, out=None):
    out = out or BUILD / "final.mp4"
    shutil.copy(font_file(), BUILD / "captionfont.ttf")
    (BUILD / "shots.txt").write_text(
        "".join(f"file '{p.name}'\n" for p in scene_shots(visuals, timings)))
    (BUILD / "voice.txt").write_text("".join(f"file '{t['wav'].name}'\n" for t in timings))
    ffmpeg("-f", "concat", "-safe", "0", "-i", BUILD / "voice.txt", "-c", "copy", BUILD / "voice.wav")
    write_ass(scenes, timings, BUILD / "captions.ass")
    ffmpeg("-f", "lavfi", "-i", f"color=c=black:s={W}x560,format=rgba,"
           "geq=r=0:g=0:b=0:a='150*sin(PI*Y/H)'", "-frames:v", "1", BUILD / "shade.png")

    total = sum(t["duration"] for t in timings)
    inputs = ["-f", "concat", "-safe", "0", "-i", BUILD / "shots.txt",
              "-i", BUILD / "shade.png", "-i", BUILD / "voice.wav"]
    graph = ("[0:v][1:v]overlay=0:1050[s];"
             "[s]ass=build/captions.ass:fontsdir=build,format=yuv420p[v];")
    tracks = glob.glob(str(ROOT / "assets/music/*.mp3"))
    if tracks:
        inputs += ["-stream_loop", "-1", "-i", random.choice(tracks)]
        graph += (f"[3:a]atrim=0:{total:.3f},volume={cfg['music_volume']},"
                  f"afade=t=out:st={max(total - 1.5, 0):.3f}:d=1.5[m];"
                  "[2:a][m]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
                  "alimiter=limit=0.95:level=false[a]")
    else:
        graph += "[2:a]anull[a]"
    # maxrate keeps a 58 s video under the 22 MB QC limit
    ffmpeg(*inputs, "-filter_complex", graph, "-map", "[v]", "-map", "[a]",
           "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-maxrate", "2800k",
           "-bufsize", "5600k", "-pix_fmt", "yuv420p", "-r", FPS,
           "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
           "-t", f"{total:.3f}", "-movflags", "+faststart", out)
    return out
