"""Usine a videos d'affiliation : texte -> voix off TTS + sous-titres + fond anime -> MP4 vertical."""
import argparse
import asyncio
import json
import math
import random
import shutil
import subprocess
import tempfile
import wave
from pathlib import Path

import edge_tts
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).parent
OUT = ROOT / "output"
FONT_BOLD = ROOT / "assets" / "fonts" / "DejaVuSans-Bold.ttf"
FONT_REG = ROOT / "assets" / "fonts" / "DejaVuSans.ttf"


def load_plan():
    with open(ROOT / "plan.json", encoding="utf-8") as f:
        return json.load(f)


def ffmpeg():
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def mp3_to_wav(mp3_path: Path, wav_path: Path):
    subprocess.run(
        [ffmpeg(), "-y", "-i", str(mp3_path), "-ar", "24000", "-ac", "1", str(wav_path)],
        check=True,
        capture_output=True,
    )


def wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / w.getframerate()


async def synth_beat(text: str, voice: str, mp3_path: Path):
    comm = edge_tts.Communicate(text, voice, boundary="WordBoundary")
    words = []
    with open(mp3_path, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append(
                    {
                        "text": chunk["text"],
                        "start": chunk["offset"] / 1e7,
                        "dur": chunk["duration"] / 1e7,
                    }
                )
    return words


def chunk_captions(words, max_words=3, max_chars=18):
    chunks = []
    current = []
    for wd in words:
        candidate = current + [wd]
        joined = " ".join(w["text"] for w in candidate)
        if len(candidate) > max_words or len(joined) > max_chars:
            chunks.append(current)
            current = [wd]
        else:
            current = candidate
    if current:
        chunks.append(current)
    out = []
    for i, ch in enumerate(chunks):
        start = ch[0]["start"]
        end = ch[-1]["start"] + ch[-1]["dur"]
        out.append(
            {
                "words": ch,
                "start": start,
                "end": end,
                "text": " ".join(w["text"] for w in ch),
            }
        )
    for i, ch in enumerate(out):
        nxt = out[i + 1]["start"] if i + 1 < len(out) else None
        if nxt is not None:
            ch["end"] = min(ch["end"] + 0.25, nxt)
    return out


def build_full_audio(beat_wavs, out_path: Path, gap=0.35, lead=0.4, tail=0.6):
    first = beat_wavs[0]
    with wave.open(str(first), "rb") as w:
        params = w.getparams()
        framerate = w.getframerate()
        sampwidth = w.getsampwidth()
        nchannels = w.getnchannels()
    silence = b"\x00" * int(framerate * gap) * sampwidth * nchannels

    with wave.open(str(out_path), "wb") as out:
        out.setparams(params)
        out.writeframes(b"\x00" * int(framerate * lead) * sampwidth * nchannels)
        for i, p in enumerate(beat_wavs):
            with wave.open(str(p), "rb") as w:
                out.writeframes(w.readframes(w.getnframes()))
            if i < len(beat_wavs) - 1:
                out.writeframes(silence)
        out.writeframes(b"\x00" * int(framerate * tail) * sampwidth * nchannels)


def lerp_color(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))


def make_base_gradient(w, h, c1, c2, seed):
    img = Image.new("RGB", (1, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        d.point((0, y), fill=lerp_color(c1, c2, y / h))
    img = img.resize((w, h))
    overlay = Image.new("RGB", (w, h), (0, 0, 0))
    od = ImageDraw.Draw(overlay)
    rnd = random.Random(seed)
    for _ in range(3):
        r = rnd.randint(h // 5, h // 3)
        x, y = rnd.randint(0, w), rnd.randint(0, h)
        col = (rnd.randint(40, 110), rnd.randint(10, 50), rnd.randint(80, 170))
        od.ellipse([x - r, y - r, x + r, y + r], fill=col)
    overlay = overlay.filter(ImageFilter.GaussianBlur(110))
    return ImageChops.screen(img, overlay)


def wrap_text(draw, text, font, max_w):
    lines, line = [], ""
    for word in text.split():
        test = (line + " " + word).strip()
        if draw.textlength(test, font=font) <= max_w or not line:
            line = test
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def draw_centered(draw, text, font, y, fill, stroke, max_w, highlight_from=None, highlight_word=None):
    lines = wrap_text(draw, text, font, max_w)
    line_h = font.size + int(font.size * 0.35)
    total_h = line_h * len(lines)
    y0 = y - total_h // 2
    for li, line in enumerate(lines):
        tw = draw.textlength(line, font=font)
        draw.text(((W - tw) / 2, y0 + li * line_h), line, font=font, fill=fill, stroke_width=6, stroke_fill=stroke)
    return y0 + total_h


W, H = 720, 1280
FPS = 24


def render_video(video, cfg, workdir: Path):
    voice = cfg.get("voice", "fr-FR-HenriNeural")
    fps = cfg.get("fps", FPS)
    width = cfg.get("width", W)
    height = cfg.get("height", H)
    c1 = hex_to_rgb(video["palette"][0])
    c2 = hex_to_rgb(video["palette"][1])

    beats = []
    texts = [b["text"] for b in video["beats"]] + [video["cta"]]
    kws = [b["kw"] for b in video["beats"]] + ["BIO"]
    beat_mp3s, beat_wavs = [], []
    timings = []
    for i, text in enumerate(texts):
        mp3 = workdir / f"beat_{i:02d}.mp3"
        words = asyncio.run(synth_beat(text, voice, mp3))
        wav = workdir / f"beat_{i:02d}.wav"
        mp3_to_wav(mp3, wav)
        dur = wav_duration(wav)
        timings.append((dur, words, kws[i]))
        beat_mp3s.append(mp3)
        beat_wavs.append(wav)

    full_wav = workdir / "full.wav"
    build_full_audio(beat_wavs, full_wav)

    t_cursor = 0.4
    segments = []
    for dur, words, kw in timings:
        offset_words = [
            {"text": w["text"], "start": w["start"] + t_cursor, "dur": w["dur"]} for w in words
        ]
        segments.append(
            {
                "kw": kw,
                "start": t_cursor,
                "end": t_cursor + dur,
                "chunks": chunk_captions(offset_words),
            }
        )
        t_cursor += dur + 0.35
    total = t_cursor + 0.6

    frames_dir = workdir / "frames"
    frames_dir.mkdir(exist_ok=True)
    bases = [
        make_base_gradient(int(width * 1.2), int(height * 1.2), c1, c2, seed=f"{video['id']}-{i}")
        for i in range(len(segments))
    ]
    kw_font = ImageFont.truetype(str(FONT_BOLD), 92)
    cap_font = ImageFont.truetype(str(FONT_BOLD), 54)
    dummy = ImageDraw.Draw(Image.new("RGB", (10, 10)))

    frame_idx = 0
    n_frames = int(total * fps)
    for fi in range(n_frames):
        t = fi / fps
        started = [s for s in segments if s["start"] <= t]
        seg = started[-1] if started else segments[0]
        seg_idx = segments.index(seg)
        base = bases[seg_idx]
        progress = min(1.0, (t - seg["start"]) / max(0.1, seg["end"] - seg["start"]))
        zoom = 1.0 + 0.12 * progress
        bw, bh = base.size
        cw, ch = int(width / zoom), int(height / zoom)
        cx, cy = bw // 2, bh // 2
        box = (cx - cw // 2, cy - ch // 2, cx + cw // 2, cy + ch // 2)
        frame = base.crop(box).resize((width, height), Image.LANCZOS)
        d = ImageDraw.Draw(frame)

        kw_lines = wrap_text(dummy, seg["kw"], kw_font, width - 80)
        line_h = kw_font.size + 18
        ky = int(height * 0.24) - (len(kw_lines) * line_h) // 2
        for line in kw_lines:
            tw = d.textlength(line, font=kw_font)
            d.text(((width - tw) / 2, ky), line, font=kw_font, fill=(255, 255, 255), stroke_width=8, stroke_fill=(0, 0, 0))
            ky += line_h

        chunk = None
        for ch in seg["chunks"]:
            if ch["start"] <= t < ch["end"]:
                chunk = ch
                break
        if chunk is None:
            past = [ch for ch in seg["chunks"] if ch["end"] <= t]
            if past:
                chunk = past[-1]
        if chunk:
            cy2 = int(height * 0.72)
            lines = wrap_text(dummy, chunk["text"], cap_font, width - 100)
            line_h = cap_font.size + 16
            y0 = cy2 - (len(lines) * line_h) // 2
            for line in lines:
                tw = d.textlength(line, font=cap_font)
                x = (width - tw) / 2
                d.text((x, y0), line, font=cap_font, fill=(255, 255, 255), stroke_width=6, stroke_fill=(0, 0, 0))
                y0 += line_h

            word = next((w for w in chunk["words"] if w["start"] <= t < w["start"] + w["dur"]), None)
            if word:
                wy0 = cy2 - (len(lines) * line_h) // 2
                for line in lines:
                    tokens = line.split()
                    tw = d.textlength(line, font=cap_font)
                    x = (width - tw) / 2
                    for tok in tokens:
                        wtw = d.textlength(tok + " ", font=cap_font)
                        if tok.strip(".,!?") == word["text"].strip(".,!?"):
                            d.text((x, wy0), tok, font=cap_font, fill=(255, 210, 0), stroke_width=6, stroke_fill=(0, 0, 0))
                        x += wtw
                    wy0 += line_h

        frame.save(frames_dir / f"{frame_idx:05d}.jpg", quality=88)
        frame_idx += 1

    out_path = OUT / f"{video['id']}.mp4"
    out_path.parent.mkdir(exist_ok=True)
    subprocess.run(
        [
            ffmpeg(), "-y",
            "-framerate", str(fps),
            "-i", str(frames_dir / "%05d.jpg"),
            "-i", str(full_wav),
            "-c:v", "libx264", "-preset", "medium", "-crf", "23",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "128k",
            "-shortest",
            str(out_path),
        ],
        check=True,
        capture_output=True,
    )
    return out_path, total


def write_caption_files(video, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    tags = " ".join(video.get("hashtags", []))
    hook = video["beats"][0]["kw"]

    (out_dir / "caption_tiktok.txt").write_text(
        f"{hook} \u2014 site sans code \U0001F525\n\nCr\u00e9\u00e9 avec {video['product']}. "
        "Lien essai gratuit en bio (lien partenaire).\n\n" + tags,
        encoding="utf-8",
    )
    (out_dir / "caption_instagram.txt").write_text(
        f"{video['title']}\n\n"
        f"Tuto complet : {video['product']}, sans une ligne de code.\n"
        "Liens partenaires en bio \U0001F448\n\n" + tags,
        encoding="utf-8",
    )
    (out_dir / "caption_youtube.txt").write_text(
        f"{video['title']} #shorts\n\n"
        f"{video['product']} : cr\u00e9er un site sans coder. "
        "Liens partenaires en description.\n\n" + tags,
        encoding="utf-8",
    )
    (out_dir / "checklist.txt").write_text(
        f"[ ] Poster {video['id']} sur TikTok (caption_tiktok.txt)\n"
        f"[ ] Poster sur YouTube Shorts (caption_youtube.txt)\n"
        f"[ ] Poster en Reel Instagram (caption_instagram.txt)\n"
        f"[ ] R\u00e9pondre aux 10 premiers commentaires\n"
        f"[ ] Noter vues + clics dans le tracker",
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--id", help="id d'une seule video (ex: video-01)")
    parser.add_argument("--all", action="store_true", help="generer toutes les videos du plan")
    args = parser.parse_args()

    plan = load_plan()
    cfg = {"voice": plan.get("voice", "fr-FR-HenriNeural"), "fps": plan.get("fps", FPS)}
    videos = plan["videos"]
    if args.id:
        videos = [v for v in videos if v["id"] == args.id]
        if not videos:
            raise SystemExit(f"Video inconnue: {args.id}")
    elif not args.all:
        videos = videos[:1]

    OUT.mkdir(exist_ok=True)
    for video in videos:
        print(f"==> {video['id']} : {video['title']}")
        tmp = Path(tempfile.mkdtemp(prefix=f"{video['id']}_"))
        try:
            out_path, duration = render_video(video, cfg, tmp)
            write_caption_files(video, OUT / video["id"])
            print(f"    OK {out_path} ({duration:.1f}s)")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
