"""Original 1000x1500 pin layouts. Palette only, no third-party images."""
from __future__ import annotations

import os
from PIL import Image, ImageDraw, ImageFont

W, H = 1000, 1500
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
    path = os.path.join(FONT_DIR, name)
    return ImageFont.truetype(path, size)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    words = text.split()
    if not words:
        return [""]
    lines = []
    current = words[0]
    for word in words[1:]:
        trial = current + " " + word
        if draw.textlength(trial, font=font) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _draw_wrapped(draw, text, font, fill, x, y, max_width, line_gap=10, max_lines=6):
    lines = _wrap(draw, text, font, max_width)[:max_lines]
    for line in lines:
        draw.text((x, y), line, font=font, fill=fill)
        y += font.size + line_gap
    return y


def _footer(draw, y_brand=1388):
    brand = _font("Inter-SemiBold.ttf", 28)
    small = _font("Inter-Regular.ttf", 20)
    draw.text((64, y_brand), "Compare100.com", font=brand, fill=BRAND)
    draw.text((64, y_brand + 42), "Ad. Info only, not advice.", font=small, fill=MUTED)


def _stat(page: dict) -> str:
    if page.get("pin_stat"):
        return page["pin_stat"]
    if page.get("pct") and page["slug"].endswith(("savings-account", "loan-calculator")):
        return page["pct"][0]
    if page.get("money"):
        return page["money"][0]
    if page.get("pct"):
        return page["pct"][0]
    return "UK"


def _support(page: dict) -> str:
    if page.get("pin_subline"):
        return page["pin_subline"]
    bits = []
    if page.get("pct"):
        bits.append(page["pct"][0])
    if page.get("money") and len(page["money"]) > 1:
        bits.append(page["money"][1])
    if page.get("checked"):
        bits.append("Checked " + page["checked"])
    return "  ·  ".join(bits[:3]) or "Dated figures on one page"


def render(page: dict, headline: str, template: str, dest: str) -> None:
    if template not in TEMPLATES:
        raise SystemExit(f"ERROR   unknown pin template {template}")
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    fn = {
        "stacked-hero": _stacked_hero,
        "split-band": _split_band,
        "card-stack": _card_stack,
        "circle-stat": _circle_stat,
        "diagonal": _diagonal,
        "footer-panel": _footer_panel,
        "grid-tiles": _grid_tiles,
        "left-rail": _left_rail,
        "inset-frame": _inset_frame,
        "numbered-steps": _numbered_steps,
    }[template]
    fn(draw, img, page, headline)
    img.save(dest, "PNG", optimize=True)


def _stacked_hero(draw, img, page, headline):
    draw.rectangle((0, 0, W, 420), fill=DARK)
    draw.rectangle((0, 420, W, 436), fill=BRAND)
    kicker = _font("Inter-SemiBold.ttf", 26)
    draw.text((64, 72), "COMPARE100.COM", font=kicker, fill=BRAND)
    stat_font = _font("Inter-Bold.ttf", 120)
    draw.text((64, 160), _stat(page), font=stat_font, fill=PAPER)
    head = _font("Inter-Bold.ttf", 54)
    y = _draw_wrapped(draw, headline, head, INK, 64, 500, 872, 14, 6)
    body = _font("Inter-Regular.ttf", 32)
    _draw_wrapped(draw, _support(page), body, MUTED, 64, y + 24, 872, 10, 4)
    _footer(draw)


def _split_band(draw, img, page, headline):
    draw.rectangle((0, 0, 28, H), fill=BRAND)
    draw.rectangle((0, 0, W, 180), fill=BG)
    brand = _font("Inter-Bold.ttf", 32)
    draw.text((72, 70), "Compare100.com", font=brand, fill=BRAND)
    draw.rectangle((72, 200, 928, 520), fill=DARK)
    stat_font = _font("Inter-Bold.ttf", 110)
    draw.text((104, 280), _stat(page), font=stat_font, fill=PAPER)
    head = _font("Inter-Bold.ttf", 50)
    y = _draw_wrapped(draw, headline, head, INK, 72, 580, 856, 12, 6)
    body = _font("Inter-Regular.ttf", 30)
    _draw_wrapped(draw, _support(page), body, MUTED, 72, y + 20, 856, 10, 4)
    _footer(draw)


def _card_stack(draw, img, page, headline):
    draw.rectangle((0, 0, W, H), fill=BG)
    draw.rounded_rectangle((48, 48, 952, 280), 24, fill=BRAND)
    brand = _font("Inter-Bold.ttf", 30)
    draw.text((80, 78), "Compare100.com", font=brand, fill=PAPER)
    head = _font("Inter-Bold.ttf", 44)
    _draw_wrapped(draw, headline, head, PAPER, 80, 130, 840, 10, 3)
    cards = [
        ("Figure", _stat(page)),
        ("Also on the page", (page.get("pct") or page.get("money") or ["Dated figures"])[0]),
        ("Checked", page.get("checked") or "See the page"),
    ]
    y = 320
    label_f = _font("Inter-SemiBold.ttf", 24)
    value_f = _font("Inter-Bold.ttf", 48)
    for label, value in cards:
        draw.rounded_rectangle((48, y, 952, y + 280), 24, fill=PAPER, outline=LINE, width=3)
        draw.text((80, y + 36), label.upper(), font=label_f, fill=MUTED)
        _draw_wrapped(draw, str(value), value_f, INK, 80, y + 100, 840, 10, 3)
        y += 308
    brand_f = _font("Inter-SemiBold.ttf", 28)
    small = _font("Inter-Regular.ttf", 20)
    draw.text((64, 1406), "Compare100.com", font=brand_f, fill=BRAND)
    draw.text((64, 1448), "Ad. Info only, not advice.", font=small, fill=MUTED)


def _circle_stat(draw, img, page, headline):
    draw.rectangle((0, 0, W, H), fill=PAPER)
    draw.ellipse((220, 120, 780, 680), fill=BRAND)
    stat_font = _font("Inter-Bold.ttf", 84)
    stat = _stat(page)
    tw = draw.textlength(stat, font=stat_font)
    draw.text(((W - tw) / 2, 340), stat, font=stat_font, fill=PAPER)
    head = _font("Inter-Bold.ttf", 50)
    y = _draw_wrapped(draw, headline, head, INK, 72, 740, 856, 12, 6)
    body = _font("Inter-Regular.ttf", 30)
    _draw_wrapped(draw, _support(page), body, MUTED, 72, y + 16, 856, 10, 4)
    _footer(draw)


def _diagonal(draw, img, page, headline):
    draw.polygon([(0, 0), (W, 0), (W, 520), (0, 760)], fill=DARK)
    draw.polygon([(0, 760), (W, 520), (W, 560), (0, 800)], fill=BRAND)
    brand = _font("Inter-SemiBold.ttf", 28)
    draw.text((64, 64), "Compare100.com", font=brand, fill=BRAND)
    stat_font = _font("Inter-Bold.ttf", 108)
    draw.text((64, 180), _stat(page), font=stat_font, fill=PAPER)
    head = _font("Inter-Bold.ttf", 50)
    y = _draw_wrapped(draw, headline, head, INK, 64, 860, 872, 12, 6)
    body = _font("Inter-Regular.ttf", 30)
    _draw_wrapped(draw, _support(page), body, MUTED, 64, y + 16, 872, 10, 4)
    _footer(draw)


def _footer_panel(draw, img, page, headline):
    draw.rectangle((0, 0, W, H), fill=BG)
    head = _font("Inter-Bold.ttf", 56)
    y = _draw_wrapped(draw, headline, head, INK, 64, 80, 872, 14, 6)
    stat_font = _font("Inter-Bold.ttf", 120)
    draw.text((64, y + 40), _stat(page), font=stat_font, fill=BRAND)
    body = _font("Inter-Regular.ttf", 32)
    _draw_wrapped(draw, _support(page), body, MUTED, 64, y + 200, 872, 10, 4)
    draw.rectangle((0, 1120, W, H), fill=DARK)
    brand = _font("Inter-Bold.ttf", 40)
    draw.text((64, 1220), "Compare100.com", font=brand, fill=PAPER)
    small = _font("Inter-Regular.ttf", 22)
    draw.text((64, 1290), "Ad. Info only, not advice.", font=small, fill=LINE)
    topic = _font("Inter-Regular.ttf", 26)
    _draw_wrapped(draw, page.get("topic") or page["title"], topic, PAPER, 64, 1350, 872, 8, 2)


def _grid_tiles(draw, img, page, headline):
    draw.rectangle((0, 0, W, 220), fill=BRAND)
    brand = _font("Inter-Bold.ttf", 32)
    draw.text((64, 88), "Compare100.com", font=brand, fill=PAPER)
    tiles = [
        (_stat(page), "Lead figure"),
        ((page.get("pct") or ["UK"])[0], "Rate or share"),
        ((page.get("money")[1] if len(page.get("money") or []) > 1 else "One page"), "Also listed"),
        (page.get("checked") or "Dated", "Checked"),
    ]
    positions = [(48, 260), (516, 260), (48, 620), (516, 620)]
    value_f = _font("Inter-Bold.ttf", 40)
    label_f = _font("Inter-Regular.ttf", 24)
    for (value, label), (x, y) in zip(tiles, positions):
        draw.rounded_rectangle((x, y, x + 436, y + 320), 20, fill=PAPER, outline=LINE, width=3)
        _draw_wrapped(draw, str(value), value_f, INK, x + 28, y + 70, 380, 8, 3)
        draw.text((x + 28, y + 250), label, font=label_f, fill=MUTED)
    head = _font("Inter-Bold.ttf", 40)
    _draw_wrapped(draw, headline, head, INK, 64, 980, 872, 10, 4)
    _footer(draw)


def _left_rail(draw, img, page, headline):
    draw.rectangle((0, 0, 180, H), fill=DARK)
    rail = _font("Inter-Bold.ttf", 28)
    draw.text((36, 80), "C100", font=rail, fill=BRAND)
    stat_font = _font("Inter-Bold.ttf", 36)
    _draw_wrapped(draw, _stat(page), stat_font, PAPER, 28, 240, 140, 8, 4)
    head = _font("Inter-Bold.ttf", 52)
    y = _draw_wrapped(draw, headline, head, INK, 220, 80, 720, 12, 7)
    body = _font("Inter-Regular.ttf", 30)
    _draw_wrapped(draw, _support(page), body, MUTED, 220, y + 24, 720, 10, 5)
    draw.rectangle((220, 1280, 940, 1284), fill=LINE)
    brand = _font("Inter-SemiBold.ttf", 28)
    small = _font("Inter-Regular.ttf", 20)
    draw.text((220, 1310), "Compare100.com", font=brand, fill=BRAND)
    draw.text((220, 1356), "Ad. Info only, not advice.", font=small, fill=MUTED)


def _inset_frame(draw, img, page, headline):
    draw.rectangle((0, 0, W, H), fill=DARK)
    draw.rounded_rectangle((40, 40, 960, 1460), 28, fill=BG)
    draw.rounded_rectangle((64, 64, 936, 200), 16, fill=BRAND)
    brand = _font("Inter-Bold.ttf", 30)
    draw.text((92, 108), "Compare100.com", font=brand, fill=PAPER)
    stat_font = _font("Inter-Bold.ttf", 100)
    draw.text((92, 260), _stat(page), font=stat_font, fill=BRAND)
    head = _font("Inter-Bold.ttf", 48)
    y = _draw_wrapped(draw, headline, head, INK, 92, 420, 816, 12, 6)
    body = _font("Inter-Regular.ttf", 30)
    _draw_wrapped(draw, _support(page), body, MUTED, 92, y + 20, 816, 10, 4)
    small = _font("Inter-Regular.ttf", 20)
    draw.text((92, 1388), "Ad. Info only, not advice.", font=small, fill=MUTED)


def _numbered_steps(draw, img, page, headline):
    draw.rectangle((0, 0, W, H), fill=BG)
    brand = _font("Inter-Bold.ttf", 30)
    draw.text((64, 56), "Compare100.com", font=brand, fill=BRAND)
    head = _font("Inter-Bold.ttf", 48)
    y = _draw_wrapped(draw, headline, head, INK, 64, 130, 872, 12, 5)
    steps = [
        _stat(page),
        (page.get("pct") or page.get("money") or ["See the full page"])[0],
        page.get("checked") or "Figures dated on the page",
    ]
    num_f = _font("Inter-Bold.ttf", 40)
    text_f = _font("Inter-SemiBold.ttf", 36)
    y = max(y + 40, 520)
    for i, text in enumerate(steps, 1):
        draw.ellipse((64, y, 144, y + 80), fill=BRAND)
        label = str(i)
        tw = draw.textlength(label, font=num_f)
        draw.text((104 - tw / 2, y + 16), label, font=num_f, fill=PAPER)
        _draw_wrapped(draw, str(text), text_f, INK, 172, y + 16, 760, 8, 2)
        y += 160
    _footer(draw)
