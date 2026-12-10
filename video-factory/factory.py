"""Usine a videos v2 : voix off TTS + avatar parlant anime + sous-titres dynamiques -> MP4 9:16."""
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
AVATAR_DIR = ROOT / "assets" / "avatar"
AVATAR_STATES = {
    "closed": "avatar_closed.jpg",
    "half": "avatar_half.jpg",
    "open": "avatar_open.jpg",
}

W, H = 720, 1280
FPS = 30
CARD_W = CARD_H = 400
CARD_RADIUS = 30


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


def chunk_captions(words, max_words=3, max_chars=20):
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
    for ch in chunks:
        out.append(
            {
                "words": ch,
                "start": ch[0]["start"],
                "end": ch[-1]["start"] + ch[-1]["dur"],
                "text": " ".join(w["text"] for w in ch),
            }
        )
    for i, ch in enumerate(out):
        nxt = out[i + 1]["start"] if i + 1 < len(out) else None
        if nxt is not None:
            ch["end"] = min(ch["end"] + 0.3, nxt)
    return out


def build_full_audio(beat_wavs, out_path: Path, gap=0.3, lead=0.35, tail=0.5):
    with wave.open(str(beat_wavs[0]), "rb") as w:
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


def load_avatar_cards(card_w, card_h):
    cards = {}
    mask = Image.new("L", (card_w, card_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, card_w - 1, card_h - 1], radius=CARD_RADIUS, fill=255)
    for name, fname in AVATAR_STATES.items():
        im = Image.open(AVATAR_DIR / fname).convert("RGB")
        im = im.resize((1024, 768), Image.LANCZOS)
        crop = im.crop((150, 10, 874, 734))
        card = crop.resize((card_w, card_h), Image.LANCZOS)
        final = Image.new("RGB", (card_w, card_h))
        final.paste(card, (0, 0), mask)
        cards[name] = final
    return cards


def render_video(video, cfg, workdir: Path):
    voice = cfg.get("voice", "fr-FR-HenriNeural")
    fps = cfg.get("fps", FPS)
    width = cfg.get("width", W)
    height = cfg.get("height", H)
    c1 = hex_to_rgb(video["palette"][0])
    c2 = hex_to_rgb(video["palette"][1])
    accent = hex_to_rgb(video.get("accent", "#FFD400"))

    texts = [b["text"] for b in video["beats"]] + [video["cta"]]
    kws = [b["kw"] for b in video["beats"]] + ["BIO"]

    beat_wavs, timings = [], []
    for i, text in enumerate(texts):
        mp3 = workdir / f"beat_{i:02d}.mp3"
        words = asyncio.run(synth_beat(text, voice, mp3))
        wav = workdir / f"beat_{i:02d}.wav"
        mp3_to_wav(mp3, wav)
        timings.append((wav_duration(wav), words, kws[i]))
        beat_wavs.append(wav)

    full_wav = workdir / "full.wav"
    build_full_audio(beat_wavs, full_wav)

    t_cursor = 0.35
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
                "words": offset_words,
                "chunks": chunk_captions(offset_words),
            }
        )
        t_cursor += dur + 0.3
    total = t_cursor + 0.5

    frames_dir = workdir / "frames"
    frames_dir.mkdir(exist_ok=True)
    bases = [
        make_base_gradient(int(width * 1.25), int(height * 1.25), c1, c2, seed=f"{video['id']}-{i}")
        for i in range(len(segments))
    ]
    avatar_cards = load_avatar_cards(CARD_W, CARD_H)
    kw_fonts = {
        s: ImageFont.truetype(str(FONT_BOLD), s) for s in (76, 84, 92, 100)
    }
    cap_font = ImageFont.truetype(str(FONT_BOLD), 56)
    dummy = ImageDraw.Draw(Image.new("RGB", (10, 10)))

    card_x = (width - CARD_W) // 2
    base_card_y = height - CARD_H + 70
    n_frames = int(total * fps)

    for fi in range(n_frames):
        t = fi / fps
        started = [s for s in segments if s["start"] <= t]
        seg_idx = segments.index(started[-1]) if started else 0
        seg = segments[seg_idx]

        progress = min(1.0, (t - seg["start"]) / max(0.1, seg["end"] - seg["start"]))
        zoom = 1.02 + 0.10 * progress

        active_word = None
        recent_word = None
        for wd in seg["words"]:
            if wd["start"] <= t < wd["start"] + max(wd["dur"], 0.09) + 0.02:
                active_word = wd
            if wd["start"] <= t:
                recent_word = wd
        if active_word:
            zoom += 0.035 * math.exp(-(t - active_word["start"]) * 7.0)

        bw, bh = bases[seg_idx].size
        cw, ch = int(width / zoom), int(height / zoom)
        cx, cy = bw // 2, bh // 2
        box = (cx - cw // 2, cy - ch // 2, cx + cw // 2, cy + ch // 2)
        bg = bases[seg_idx].crop(box).resize((width, height), Image.LANCZOS)

        fade_dur = 0.22
        if seg_idx > 0 and (t - seg["start"]) < fade_dur:
            alpha = 1.0 - (t - seg["start"]) / fade_dur
            prev = segments[seg_idx - 1]
            pb = bases[seg_idx - 1]
            pw, ph = pb.size
            pcw, pch = int(width / 1.12), int(height / 1.12)
            pbox = (pw // 2 - pcw // 2, ph // 2 - pch // 2, pw // 2 + pcw // 2, ph // 2 + pch // 2)
            prev_bg = pb.crop(pbox).resize((width, height), Image.LANCZOS)
            bg = Image.blend(bg, prev_bg, alpha)

        frame = bg.copy()
        d = ImageDraw.Draw(frame)

        since_beat = t - seg["start"]
        kw_size = 100 if since_beat < 0.12 else (92 if since_beat < 0.24 else 84)
        kw_font = kw_fonts[kw_size]
        kw_lines = wrap_text(dummy, seg["kw"], kw_font, width - 90)
        line_h = kw_font.size + 14
        ky = int(height * 0.17) - (len(kw_lines) * line_h) // 2
        for line in kw_lines:
            tw = d.textlength(line, font=kw_font)
            d.text(
                ((width - tw) / 2, ky),
                line,
                font=kw_font,
                fill=(255, 255, 255),
                stroke_width=8,
                stroke_fill=(0, 0, 0),
            )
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
            cap_lines = wrap_text(dummy, chunk["text"], cap_font, width - 90)
            cap_line_h = cap_font.size + 14
            y0 = int(height * 0.665) - (len(cap_lines) * cap_line_h) // 2
            for line in cap_lines:
                tw = d.textlength(line, font=cap_font)
                x = (width - tw) / 2
                d.text((x, y0), line, font=cap_font, fill=(255, 255, 255), stroke_width=6, stroke_fill=(0, 0, 0))
                y0 += cap_line_h

            word = None
            for wd in chunk["words"]:
                if wd["start"] <= t < wd["start"] + max(wd["dur"], 0.09) + 0.02:
                    word = wd
                    break
            if word:
                wy0 = int(height * 0.665) - (len(cap_lines) * cap_line_h) // 2
                for line in cap_lines:
                    tokens = line.split()
                    tw = d.textlength(line, font=cap_font)
                    x = (width - tw) / 2
                    for tok in tokens:
                        wtw = d.textlength(tok + " ", font=cap_font)
                        if tok.strip(".,!?") == word["text"].strip(".,!?"):
                            d.text((x, wy0), tok, font=cap_font, fill=accent, stroke_width=6, stroke_fill=(0, 0, 0))
                        x += wtw
                    wy0 += cap_line_h

        dy = int(5 * math.sin(2 * math.pi * t / 2.6))
        breathe = 1.0 + 0.006 * math.sin(2 * math.pi * t / 3.4)
        cw2 = int(CARD_W * breathe)
        card = avatar_cards["closed"]
        if active_word:
            phase = (t * 8.5) % 2.0
            card = avatar_cards["open"] if phase < 1.0 else avatar_cards["half"]
        card = card.resize((cw2, cw2), Image.LANCZOS)
        mx = card_x - (cw2 - CARD_W) // 2
        my = base_card_y + dy - (cw2 - CARD_H) // 2
        frame.paste(card, (mx, my))
        d = ImageDraw.Draw(frame)
        d.rounded_rectangle(
            [mx, my, mx + cw2 - 1, my + cw2 - 1],
            radius=CARD_RADIUS,
            outline=(255, 255, 255),
            width=4,
        )

        bar_h = 12
        prog = t / total
        d.rounded_rectangle([0, 0, width, bar_h], radius=0, fill=(30, 30, 40))
        d.rounded_rectangle([0, 0, int(width * prog), bar_h], radius=0, fill=accent)

        frame.save(frames_dir / f"{fi:05d}.jpg", quality=88)

    out_path = OUT / f"{video['id']}.mp4"
    out_path.parent.mkdir(exist_ok=True)
    subprocess.run(
        [
            ffmpeg(), "-y",
            "-framerate", str(fps),
            "-i", str(frames_dir / "%05d.jpg"),
            "-i", str(full_wav),
            "-c:v", "libx264", "-preset", "medium", "-crf", "22",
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
