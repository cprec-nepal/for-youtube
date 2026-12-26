"""All visual assets: the DEC mascot, per-scene cards and thumbnails.

Everything is rendered with Pillow so the pipeline needs no external image
services and the look stays identical across every upload.
"""
from __future__ import annotations

import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import config

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]

WORDMARK = "HEALTHTECH DECODED"


def _font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _shade(rgb: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    return tuple(max(0, min(255, int(c * factor))) for c in rgb)  # type: ignore[return-value]


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont,
          max_width: int) -> list[str]:
    words, lines, line = text.split(), [], ""
    for word in words:
        trial = (line + " " + word).strip()
        if draw.textlength(trial, font=font) <= max_width:
            line = trial
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


# --------------------------------------------------------------------------
# Mascot: DEC the robot — drawn once, reused in every asset (recognition!)
# --------------------------------------------------------------------------
def generate_mascot(path: Path | None = None, size: int = 512) -> Path:
    path = path or (config.ASSETS / "mascot.png")
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size / 512.0

    # antenna
    d.line([(256 * s, 92 * s), (256 * s, 40 * s)], fill=(120, 140, 170, 255), width=int(10 * s))
    d.ellipse([236 * s, 14 * s, 276 * s, 54 * s], fill=(56, 224, 255, 255))

    # ears
    d.rounded_rectangle([96 * s, 220 * s, 128 * s, 292 * s], radius=14 * s, fill=(70, 90, 120, 255))
    d.rounded_rectangle([384 * s, 220 * s, 416 * s, 292 * s], radius=14 * s, fill=(70, 90, 120, 255))

    # head
    d.rounded_rectangle([128 * s, 92 * s, 384 * s, 360 * s], radius=56 * s,
                        fill=(22, 32, 52, 255), outline=(90, 110, 145, 255), width=int(6 * s))
    # screen face
    d.rounded_rectangle([158 * s, 126 * s, 354 * s, 322 * s], radius=34 * s, fill=(8, 14, 26, 255))

    # eyes (cyan, friendly)
    d.ellipse([196 * s, 176 * s, 238 * s, 232 * s], fill=(56, 224, 255, 255))
    d.ellipse([274 * s, 176 * s, 316 * s, 232 * s], fill=(56, 224, 255, 255))
    d.ellipse([208 * s, 190 * s, 224 * s, 212 * s], fill=(255, 255, 255, 255))
    d.ellipse([286 * s, 190 * s, 302 * s, 212 * s], fill=(255, 255, 255, 255))

    # smile
    d.arc([206 * s, 236 * s, 306 * s, 306 * s], start=20, end=160,
          fill=(56, 224, 255, 255), width=int(10 * s))

    # body hint
    d.rounded_rectangle([176 * s, 368 * s, 336 * s, 448 * s], radius=30 * s,
                        fill=(28, 40, 64, 255), outline=(90, 110, 145, 255), width=int(5 * s))
    d.ellipse([236 * s, 392 * s, 276 * s, 432 * s], fill=(56, 224, 255, 255))

    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path


def _paste_mascot(base: Image.Image, mascot: Image.Image, box: tuple[int, int],
                  size: int) -> None:
    m = mascot.resize((size, size), Image.LANCZOS)
    base.paste(m, (box[0], box[1]), m)


def _gradient(size: tuple[int, int], top: tuple[int, int, int],
              bottom: tuple[int, int, int]) -> Image.Image:
    w, h = size
    img = Image.new("RGB", size)
    for y in range(h):
        t = y / max(h - 1, 1)
        row = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        ImageDraw.Draw(img).line([(0, y), (w, y)], fill=row)
    return img


def _chip(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str,
          font: ImageFont.FreeTypeFont, fg: str, bg: str) -> None:
    x, y = xy
    tw = draw.textlength(text, font=font)
    pad = 18
    draw.rounded_rectangle([x, y, x + tw + pad * 2, y + font.size + pad], radius=18, fill=bg)
    draw.text((x + pad, y + pad // 2), text, font=font, fill=fg)


# --------------------------------------------------------------------------
# Scene cards (one per narration chunk — captions are baked in, no FFmpeg
# font issues, always readable)
# --------------------------------------------------------------------------
def render_scene(pillar: dict, caption: str, out_path: Path,
                 size: tuple[int, int], mascot_path: Path,
                 scene_index: int, total: int) -> Path:
    w, h = size
    base_rgb = _hex_to_rgb(pillar["color"])
    img = _gradient(size, _shade(base_rgb, 0.32), _shade(base_rgb, 0.12)).convert("RGBA")
    d = ImageDraw.Draw(img)

    # subtle dot grid for a "tech scan" feel
    rnd = random.Random(scene_index * 7919 + 13)
    for _ in range(60):
        x, y = rnd.randint(0, w), rnd.randint(0, h)
        r = rnd.randint(2, 5)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, 18))

    # header chip
    f_chip = _font(max(24, w // 48))
    _chip(d, (w // 18, h // 18), pillar["name"].upper(), f_chip,
          (10, 14, 26, 255), (255, 255, 255, 235))

    # caption text, centered, big
    f_text = _font(max(40, w // 22))
    max_w = int(w * 0.82)
    lines = _wrap(d, caption, f_text, max_w)
    line_h = int(f_text.size * 1.28)
    block_h = line_h * len(lines)
    y0 = int(h * 0.44) - block_h // 2
    for i, line in enumerate(lines):
        tw = d.textlength(line, font=f_text)
        x = (w - tw) // 2
        y = y0 + i * line_h
        # soft shadow for readability
        d.text((x + 4, y + 5), line, font=f_text, fill=(0, 0, 0, 160))
        d.text((x, y), line, font=f_text, fill=(255, 255, 255, 255))

    # progress dots (which scene of the video)
    dot_r = max(6, w // 200)
    gap = dot_r * 3
    total_w = gap * (total - 1)
    x = (w - total_w) // 2
    for i in range(total):
        fill = (255, 220, 90, 255) if i <= scene_index else (255, 255, 255, 90)
        d.ellipse([x + i * gap - dot_r, h - h // 14 - dot_r,
                   x + i * gap + dot_r, h - h // 14 + dot_r], fill=fill)

    # wordmark
    f_wm = _font(max(18, w // 70))
    d.text((w // 18, h - h // 14 - f_wm.size), WORDMARK, font=f_wm,
           fill=(255, 255, 255, 200))

    _paste_mascot(img, Image.open(mascot_path).convert("RGBA"),
                  (w - int(w * 0.20) - w // 18, h - int(w * 0.20) - h // 9),
                  int(w * 0.20))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out_path, quality=95)
    return out_path


# --------------------------------------------------------------------------
# Thumbnail 1280x720
# --------------------------------------------------------------------------
def render_thumbnail(title: str, pillar: dict, out_path: Path,
                     mascot_path: Path) -> Path:
    w, h = 1280, 720
    base_rgb = _hex_to_rgb(pillar["color"])
    img = _gradient((w, h), _shade(base_rgb, 0.45), _shade(base_rgb, 0.10)).convert("RGBA")
    d = ImageDraw.Draw(img)

    # accent bar
    d.rectangle([0, 0, w, 14], fill=(255, 220, 90, 255))

    f_chip = _font(34)
    _chip(d, (56, 48), pillar["name"].upper(), f_chip, (10, 14, 26, 255), (255, 255, 255, 240))

    f_title = _font(86)
    max_w = int(w * 0.62)
    lines = _wrap(d, title, f_title, max_w)[:3]
    line_h = 104
    y = 200
    for line in lines:
        d.text((60 + 5, y + 6), line, font=f_title, fill=(0, 0, 0, 170))
        d.text((60, y), line, font=f_title, fill=(255, 255, 255, 255))
        y += line_h

    # highlight word strip
    f_sub = _font(40)
    d.text((60, y + 10), "NEW  EPISODE", font=f_sub, fill=(255, 220, 90, 255))

    _paste_mascot(img, Image.open(mascot_path).convert("RGBA"), (w - 380, h - 400), 360)

    f_wm = _font(30)
    d.text((56, h - 62), WORDMARK, font=f_wm, fill=(255, 255, 255, 210))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out_path, quality=95)
    return out_path


if __name__ == "__main__":
    mascot = generate_mascot()
    print("mascot:", mascot)
    render_thumbnail("I Wore a Sleep Tracker for 30 Days",
                     config.pillar_by_id("body"),
                     config.OUT / "_preview_thumb.png", mascot)
    print("sample thumbnail:", config.OUT / "_preview_thumb.png")
