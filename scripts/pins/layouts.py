"""1000x1500 Pinterest pins: photo on top, labeled hero, CTA bar."""
from __future__ import annotations

import os
from PIL import Image, ImageDraw, ImageEnhance, ImageFont

W, H = 1000, 1500
PHOTO_H = 825  # about 55% of the canvas
BRAND = "#1d4ed8"
INK = "#16202c"
MUTED = "#5b6875"
LINE = "#e4e8ed"
BG = "#f6f8fa"
DARK = "#1f2733"
PAPER = "#f6f8fa"

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_DIR = os.path.join(HERE, "fonts")

TEMPLATES = (
    "stacked-hero",
    "split-band",
    "card-stack",
    "circle-stat",
    "diagonal",
    "footer-panel",
    "grid-tiles",
    "left-rail",
    "inset-frame",
    "numbered-steps",
)


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(os.path.join(FONT_DIR, name), size)


def _wrap(draw, text, font, max_width):
    words = (text or "").split()
    if not words:
        return [""]
    lines, current = [], words[0]
    for word in words[1:]:
        trial = current + " " + word
        if draw.textlength(trial, font=font) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _draw_wrapped(draw, text, font, fill, x, y, max_width, line_gap=8, max_lines=4):
    for line in _wrap(draw, text, font, max_width)[:max_lines]:
        draw.text((x, y), line, font=font, fill=fill)
        y += font.size + line_gap
    return y


def _cover(path: str, focus: float) -> Image.Image:
    src = Image.open(path).convert("RGB")
    scale = max(W / src.width, PHOTO_H / src.height)
    resized = src.resize((max(1, int(src.width * scale)), max(1, int(src.height * scale))), Image.Resampling.LANCZOS)
    left = int((resized.width - W) * focus)
    top = int((resized.height - PHOTO_H) * 0.35)
    left = max(0, min(left, resized.width - W))
    top = max(0, min(top, resized.height - PHOTO_H))
    crop = resized.crop((left, top, left + W, top + PHOTO_H))
    return ImageEnhance.Brightness(crop).enhance(0.78)


def _gradient(img: Image.Image) -> None:
    overlay = Image.new("RGBA", (W, PHOTO_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for i in range(280):
        alpha = int(190 * (i / 279))
        y = PHOTO_H - 280 + i
        draw.line((0, y, W, y), fill=(31, 39, 51, alpha))
    base = img.convert("RGBA")
    base.alpha_composite(overlay, (0, 0))
    img.paste(base.convert("RGB"))


def render(page: dict, headline: str, template: str, dest: str) -> None:
    if template not in TEMPLATES:
        raise SystemExit(f"ERROR   unknown pin template {template}")
    photo = page.get("pin_photo")
    if not photo or not os.path.isfile(photo):
        raise SystemExit("ERROR   pin photo missing")
    focus = {
        "stacked-hero": 0.5,
        "split-band": 0.35,
        "card-stack": 0.65,
        "circle-stat": 0.45,
        "diagonal": 0.55,
        "footer-panel": 0.4,
        "grid-tiles": 0.6,
        "left-rail": 0.3,
        "inset-frame": 0.5,
        "numbered-steps": 0.7,
    }[template]
    img = Image.new("RGB", (W, H), BG)
    img.paste(_cover(photo, focus), (0, 0))
    _gradient(img)
    draw = ImageDraw.Draw(img)
    dark_lower = template in {"footer-panel", "inset-frame", "diagonal"}
    lower = DARK if dark_lower else BG
    ink = PAPER if dark_lower else INK
    muted = LINE if dark_lower else MUTED
    draw.rectangle((0, PHOTO_H, W, H), fill=lower)
    if template in {"split-band", "left-rail"}:
        draw.rectangle((0, PHOTO_H, 18, H), fill=BRAND)
    if template == "card-stack":
        draw.rectangle((0, PHOTO_H, W, PHOTO_H + 8), fill=BRAND)

    brand = _font("Inter-SemiBold.ttf", 26)
    draw.text((48, 36), "Compare100.com", font=brand, fill=PAPER)

    stat = page.get("pin_stat") or ""
    label = page.get("pin_stat_label") or ""
    if not stat or not label:
        raise SystemExit("ERROR   pin hero needs a figure and a label")
    stat_font = _font("Inter-Bold.ttf", 72 if len(stat) < 10 else 52)
    label_font = _font("Inter-SemiBold.ttf", 28)
    draw.text((48, PHOTO_H - 168), stat, font=stat_font, fill=PAPER)
    draw.text((48, PHOTO_H - 78), label, font=label_font, fill=PAPER)

    head = _font("Inter-Bold.ttf", 50)
    text_top = PHOTO_H + (168 if template == "card-stack" else 40)
    y = _draw_wrapped(draw, headline, head, ink, 48, text_top, 904, 12, 4)
    body = _font("Inter-Regular.ttf", 30)
    y = _draw_wrapped(draw, page.get("pin_subline") or "", body, muted, 48, y + 16, 904, 8, 3)
    detail = _font("Inter-Regular.ttf", 26)
    y = _draw_wrapped(draw, page.get("pin_description") or "", detail, muted, 48, y + 18, 904, 8, 4)
    # Fill the lower panel so the pin does not end in a blank band.
    chip = _font("Inter-SemiBold.ttf", 24)
    chip_y = min(max(y + 28, 1188), 1248)
    draw.rounded_rectangle((48, chip_y, 470, chip_y + 64), 12, fill=BRAND if not dark_lower else PAPER)
    draw.rounded_rectangle((530, chip_y, 952, chip_y + 64), 12, outline=BRAND, width=3)
    draw.text((68, chip_y + 16), label[:28], font=chip, fill=PAPER if not dark_lower else INK)
    draw.text((550, chip_y + 16), stat[:18], font=chip, fill=BRAND if not dark_lower else PAPER)

    draw.rectangle((0, 1328, W, 1424), fill=BRAND)
    cta = _font("Inter-Bold.ttf", 36)
    text = "Compare on Compare100.com"
    tw = draw.textlength(text, font=cta)
    draw.text(((W - tw) / 2, 1354), text, font=cta, fill=PAPER)
    small = _font("Inter-Regular.ttf", 20)
    note = "Ad. Info only, not advice."
    nw = draw.textlength(note, font=small)
    draw.text(((W - nw) / 2, 1452), note, font=small, fill=MUTED)
    img.save(dest, "PNG", optimize=True)
