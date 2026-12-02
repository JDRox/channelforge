"""Image helpers: cover-fit, burned-in captions and thumbnails (Pillow only)."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = [
    os.environ.get("CHANNELFORGE_FONT", ""),
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


@lru_cache(maxsize=32)
def font(size: int) -> ImageFont.ImageFont:
    for candidate in FONT_CANDIDATES:
        if candidate and Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default(size=size)


def fit_cover(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    img = img.convert("RGB")
    tw, th = size
    scale = max(tw / img.width, th / img.height)
    img = img.resize((max(tw, round(img.width * scale)), max(th, round(img.height * scale))), Image.LANCZOS)
    left, top = (img.width - tw) // 2, (img.height - th) // 2
    return img.crop((left, top, left + tw, top + th))


def wrap(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.ImageFont, max_width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if draw.textlength(trial, font=fnt) <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def draw_block(img: Image.Image, text: str, size: int, y_center: float, max_width_ratio: float = 0.86,
               fill=(255, 255, 255), stroke=(0, 0, 0), max_lines: int = 4) -> Image.Image:
    draw = ImageDraw.Draw(img)
    w, h = img.size
    fnt = font(size)
    lines = wrap(draw, text, fnt, int(w * max_width_ratio))
    while len(lines) > max_lines and size > 24:
        size = int(size * 0.88)
        fnt = font(size)
        lines = wrap(draw, text, fnt, int(w * max_width_ratio))
    line_h = int(size * 1.2)
    y = int(h * y_center - line_h * len(lines) / 2)
    for line in lines:
        tw = draw.textlength(line, font=fnt)
        draw.text(((w - tw) / 2, y), line, font=fnt, fill=fill, stroke_width=max(2, size // 12), stroke_fill=stroke)
        y += line_h
    return img


def captioned(image_path: str | Path, caption: str, out: str | Path) -> Path:
    img = Image.open(image_path).convert("RGB")
    size = int(min(img.size) * 0.065)
    y = 0.72 if img.height > img.width else 0.82
    draw_block(img, caption, size, y).save(out, quality=92)
    return Path(out)


def thumbnail(image_path: str | Path, title: str, out: str | Path) -> Path:
    img = fit_cover(Image.open(image_path), (1280, 720))
    shade = Image.new("RGBA", img.size, (0, 0, 0, 90))
    img = Image.alpha_composite(img.convert("RGBA"), shade).convert("RGB")
    draw_block(img, title.upper(), 110, 0.5, max_width_ratio=0.9, fill=(255, 230, 0), max_lines=3)
    img.save(out, quality=92)
    return Path(out)
