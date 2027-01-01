#!/usr/bin/env python3
"""Generate hourly Pinterest pins and keep the RSS feed current.

One pin per hour from 07:00 to 22:00 Europe/London. Pages rotate through the
direct-affiliate allowlist. A page does not repeat within 48 hours, and the
same template plus headline does not repeat for a page within 14 days.

A partially filled day only receives its missing hours. An hour that already
has a pin is left alone, retired hours stay empty, and a pin is never created
with a pubDate that is already in the past.

Stdlib plus Pillow. The daily GitHub Action installs Pillow, runs this, rebuilds
the site and pushes. The Worker hides items whose pubDate is still in the future.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from xml.sax.saxutils import escape
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

from layouts import TEMPLATES, render  # noqa: E402
from pages import load_pages  # noqa: E402
from photos import photo_path  # noqa: E402

LONDON = ZoneInfo("Europe/London")
HOURS = list(range(7, 23))  # 07:00 through 22:00 inclusive
FEED = os.path.join(ROOT, "src", "static", "pinterest.xml")
PINS = os.path.join(ROOT, "src", "static", "pins")
SCHEDULE = os.path.join(ROOT, "src", "pin-schedule.json")
CODES = os.path.join(ROOT, "src", "pin-codes.json")
SITE = "https://compare100.com"
CODE_START = 711000
CODE_END = 719999
KEEP_EXISTING_GUIDS = {
    "coverwise-travel-insurance-2027-01-02-v2",
    "admiral-car-insurance-2026-12-26-v2",
    "admiral-car-insurance-review",
    "aldermore-savings-account",
    "airport-parking-2027-01-01-v1",
}

KNOCK = re.compile(
    r"\b(worst|scam|avoid|terrible|awful|rip[- ]?off|don't trust|do not trust)\b",
    re.I,
)


def london_now() -> datetime:
    return datetime.now(LONDON)


def parse_day(value: str | None) -> datetime:
    if not value:
        now = london_now()
        return datetime(now.year, now.month, now.day, tzinfo=LONDON)
    year, month, day = (int(p) for p in value.split("-"))
    return datetime(year, month, day, tzinfo=LONDON)


def load_json(path: str, default):
    if not os.path.isfile(path):
        return default
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def save_json(path: str, data) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def rfc822(dt: datetime) -> str:
    utc = dt.astimezone(timezone.utc)
    return utc.strftime("%a, %d %b %Y %H:%M:%S +0000")


def page_url(slug: str) -> str:
    return f"{SITE}/{slug}/"


def brand_tokens(page: dict) -> list[str]:
    raw = f"{page['slug']} {page['title']} {page['topic']}"
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9+&.']{2,}", raw)
    stop = {
        "the", "and", "for", "with", "from", "your", "uk", "review", "compare",
        "deals", "account", "insurance", "travel", "hotel", "hotels", "hostels",
        "savings", "personal", "loan", "calculator", "providers", "comparison",
        "hub", "cheap", "cover", "tickets", "parts", "vehicle", "airport",
        "parking", "phones", "phone", "broadband", "fashion", "amazon",
    }
    out = []
    for tok in tokens:
        if tok.lower() in stop:
            continue
        if tok[0].isupper() or tok.isupper():
            out.append(tok)
    return out


def mentions_brand_with_price(text: str, page: dict) -> bool:
    has_price = bool(re.search(r"£\s?\d|\d+(?:\.\d+)?\s?%", text))
    if not has_price:
        return False
    lower = text.lower()
    for tok in brand_tokens(page):
        if tok.lower() in lower:
            return True
    return False


def lead_figure(page: dict) -> str:
    slug = page.get("slug") or ""
    if page.get("pct") and (
        slug.endswith("savings-account") or slug.endswith("loan-calculator")
    ):
        return page["pct"][0]
    if page.get("money"):
        return page["money"][0]
    if page.get("pct"):
        return page["pct"][0]
    return ""


def headline_candidates(page: dict) -> list[str]:
    money = page.get("money") or []
    pct = page.get("pct") or []
    checked = page.get("checked") or ""
    topic = page.get("title") or page.get("topic") or page["slug"]
    topic = re.sub(r"\s+", " ", topic).strip()
    topic = re.split(r"[:–—-]", topic, maxsplit=1)[0].strip()
    topic_short = topic
    if len(topic_short) > 42:
        topic_short = topic_short[:42].rsplit(" ", 1)[0]
    lead = lead_figure(page)
    lead_m = money[0] if money else ""
    lead_p = pct[0] if pct else ""
    second_m = money[1] if len(money) > 1 else ""
    candidates = []
    if lead:
        candidates.extend(
            [
                f"See {lead} on one dated page before you decide",
                f"Keep {lead} in view and check the rest of the figures",
                f"What {lead} means for you, with the date it was checked",
                f"Put {lead} next to the other figures on one page",
                f"Read the {lead} figure before you choose",
                f"Check {lead} first, then the rest of the page",
            ]
        )
    if lead_p and lead_p != lead:
        candidates.extend(
            [
                f"See {lead_p} beside the other dated figures",
                f"Check {lead_p} before you lock anything in",
            ]
        )
    if lead_m and second_m:
        candidates.append(f"From {lead_m} to {second_m}: see the full ladder")
    if checked:
        candidates.append(f"Figures checked {checked}: read them before you choose")
    candidates.extend(
        [
            f"See the dated figures for {topic_short}",
            f"Check {topic_short} on one independent page",
            f"Read {topic_short} with the figures side by side",
        ]
    )
    cleaned = []
    seen = set()
    for text in candidates:
        text = re.sub(r"\s+", " ", text).strip()
        if not text or text in seen:
            continue
        if KNOCK.search(text):
            continue
        if mentions_brand_with_price(text, page):
            continue
        if text.endswith((" and", " The", " a", " the", " of")):
            continue
        seen.add(text)
        cleaned.append(text)
    if not cleaned:
        cleaned = [f"See the dated figures on one page"]
    return cleaned


def description_for(page: dict, headline: str) -> str:
    bits = [headline.rstrip(".") + "."]
    if page.get("money"):
        bits.append("Lead figure on the page: " + page["money"][0] + ".")
    if page.get("pct"):
        bits.append("Also listed: " + page["pct"][0] + ".")
    if page.get("checked"):
        bits.append("Checked " + page["checked"] + ".")
    bits.append("Ad. Info only, not advice.")
    text = " ".join(bits)
    if mentions_brand_with_price(text, page):
        # Drop the topic/brand and keep the figures.
        text = " ".join(
            [
                headline.rstrip(".") + ".",
                ("Checked " + page["checked"] + ".") if page.get("checked") else "",
                "Ad. Info only, not advice.",
            ]
        ).replace("  ", " ")
    return text.strip()


def next_code(state: dict) -> int:
    nxt = int(state.get("next") or CODE_START)
    used = {int(v["code"]) for v in state.get("assigned", {}).values()}
    while nxt in used:
        nxt += 1
    if nxt > CODE_END:
        raise SystemExit("ERROR   pin tracking code block 711000-719999 is exhausted")
    state["next"] = nxt + 1
    return nxt


def used_recently(schedule: dict, slug: str, when: datetime) -> bool:
    for pin in schedule.get("pins", []):
        if pin.get("slug") != slug:
            continue
        prev = datetime.fromisoformat(pin["when"])
        if abs((when - prev).total_seconds()) < 48 * 3600:
            return True
    return False


def combo_recent(schedule: dict, slug: str, template: str, headline: str, when: datetime) -> bool:
    for pin in schedule.get("pins", []):
        if pin.get("slug") != slug:
            continue
        if pin.get("template") != template or pin.get("headline") != headline:
            continue
        prev = datetime.fromisoformat(pin["when"])
        if abs((when - prev).total_seconds()) < 14 * 24 * 3600:
            return True
    return False


def category_of(slug: str) -> str:
    if slug.startswith("amazon-") or "television" in slug or "bean-bag" in slug:
        return "shopping"
    if any(k in slug for k in ("travel", "hotel", "hostel", "ferry", "flight", "camp", "boat", "esim", "chalet")):
        return "travel"
    if any(k in slug for k in ("car", "tyre", "parts", "parking", "breakdown")):
        return "car"
    if any(k in slug for k in ("mobile", "phone", "sim", "broadband")):
        return "mobile"
    if any(k in slug for k in ("home", "plumbing", "emergency")):
        return "home"
    if any(k in slug for k in ("saving", "loan", "bank")):
        return "savings"
    return "other"


def pick_page(pages: list[dict], schedule: dict, when: datetime, day_used: set[str]) -> dict:
    last_used = {}
    for pin in schedule.get("pins", []):
        last_used[pin["slug"]] = datetime.fromisoformat(pin["when"])
    used_cats = {category_of(slug) for slug in day_used}
    eligible = []
    for page in pages:
        slug = page["slug"]
        if slug in day_used:
            continue
        if used_recently(schedule, slug, when):
            continue
        eligible.append(page)
    if not eligible:
        # 54 pages and 16 a day leaves room; if history is tight, relax to
        # "not used today" so the hour still gets a pin.
        eligible = [p for p in pages if p["slug"] not in day_used]
    if not eligible:
        raise SystemExit("ERROR   no allowlisted page left for this hour")
    unused_cat = [p for p in eligible if category_of(p["slug"]) not in used_cats]
    pool = unused_cat or eligible
    pool.sort(key=lambda p: (last_used.get(p["slug"], datetime(1970, 1, 1, tzinfo=LONDON)), p["slug"]))
    return pool[0]


def pick_creative(page: dict, schedule: dict, when: datetime, hour_index: int) -> tuple[str, dict]:
    hooks = list(page.get("hooks") or [])
    if len(hooks) < 4:
        raise SystemExit(f"ERROR   {page['slug']} has fewer than 4 pin angles")
    templates = list(TEMPLATES)
    start = hour_index % len(templates)
    ordered_templates = templates[start:] + templates[:start]
    hstart = hour_index % len(hooks)
    ordered_hooks = hooks[hstart:] + hooks[:hstart]
    for template in ordered_templates:
        for hook in ordered_hooks:
            if not combo_recent(schedule, page["slug"], template, hook["headline"], when):
                return template, hook
    return ordered_templates[0], ordered_hooks[0]


def existing_feed_items() -> list[str]:
    if not os.path.isfile(FEED):
        return []
    xml = open(FEED, encoding="utf-8").read()
    return re.findall(r"<item>.*?</item>", xml, re.S)


def item_guid(item_xml: str) -> str:
    match = re.search(r"<guid[^>]*>(.*?)</guid>", item_xml)
    return match.group(1) if match else ""


def item_pubdate(item_xml: str) -> datetime:
    match = re.search(r"<pubDate>(.*?)</pubDate>", item_xml)
    if not match:
        return datetime(1970, 1, 1, tzinfo=timezone.utc)
    return parsedate_to_datetime(match.group(1))


def item_pubdate_text(item_xml: str) -> str:
    match = re.search(r"<pubDate>(.*?)</pubDate>", item_xml)
    return match.group(1) if match else ""


def item_link(item_xml: str) -> str:
    match = re.search(r"<link>(.*?)</link>", item_xml)
    return match.group(1) if match else ""


def item_enclosure_filename(item_xml: str) -> str:
    match = re.search(r'<enclosure url="[^"]+/pins/([^"]+)"', item_xml)
    return match.group(1) if match else ""


def existing_pin_items() -> dict[tuple[str, str], str]:
    """Map (pubDate, link) to the feed item already published for that slot."""
    found = {}
    for item in existing_feed_items():
        if item_guid(item) in KEEP_EXISTING_GUIDS:
            continue
        found[(item_pubdate_text(item), item_link(item))] = item
    return found


def pin_for_feed(pin: dict, prior: str | None) -> dict:
    """Keep a published GUID and image URL so a rewrite does not look like a new pin."""
    if not prior:
        return pin
    updated = dict(pin)
    guid = item_guid(prior)
    filename = item_enclosure_filename(prior)
    if guid:
        updated["guid"] = guid
    if filename and os.path.isfile(os.path.join(PINS, filename)):
        updated["filename"] = filename
    return updated


def render_item(pin: dict) -> str:
    length = os.path.getsize(os.path.join(PINS, pin["filename"]))
    url = f"{SITE}/pins/{pin['filename']}"
    link = f"{page_url(pin['slug'])}?{pin['code']}"
    return (
        "<item>\n"
        f"<title>{escape(pin['headline'])}</title>\n"
        f"<link>{escape(link)}</link>\n"
        f"<description>{escape(pin['description'])}</description>\n"
        f"<guid isPermaLink=\"false\">{escape(pin['guid'])}</guid>\n"
        f"<pubDate>{pin['pubDate']}</pubDate>\n"
        f"<enclosure url=\"{url}\" type=\"image/png\" length=\"{length}\"/>\n"
        f"<media:content url=\"{url}\" medium=\"image\"/>\n"
        "</item>"
    )


def write_feed(schedule: dict) -> None:
    kept = []
    cutoff = london_now() - timedelta(days=14)
    for item in existing_feed_items():
        guid = item_guid(item)
        if guid in KEEP_EXISTING_GUIDS and item_pubdate(item) >= cutoff:
            kept.append(item)
    generated = []
    retired = retired_guid_set(schedule)
    prior_items = existing_pin_items()
    for pin in schedule.get("pins", []):
        if pin.get("guid") in retired:
            continue
        when = datetime.fromisoformat(pin["when"])
        if when < cutoff:
            continue
        link = f"{page_url(pin['slug'])}?{pin['code']}"
        prior = prior_items.get((pin["pubDate"], link))
        generated.append(render_item(pin_for_feed(pin, prior)))
    items = kept + generated
    items.sort(key=item_pubdate, reverse=True)
    body = "\n".join(items)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/">\n'
        "<channel>\n"
        "<title>Compare100.com</title>\n"
        f"<link>{SITE}/</link>\n"
        "<description>Independent UK price checks with dated figures.</description>\n"
        f"{body}\n"
        "</channel>\n"
        "</rss>\n"
    )
    with open(FEED, "w", encoding="utf-8") as fh:
        fh.write(xml)
    ET.parse(FEED)


def pin_when(pin: dict) -> datetime:
    return datetime.fromisoformat(pin["when"]).astimezone(LONDON)


def pins_for_day(schedule: dict, day: datetime) -> list[dict]:
    stamp = day.date().isoformat()
    return [pin for pin in schedule.get("pins", []) if pin_when(pin).date().isoformat() == stamp]


def hours_for_day(schedule: dict, day: datetime) -> set[int]:
    return {pin_when(pin).hour for pin in pins_for_day(schedule, day)}


def retired_records(schedule: dict) -> list[dict]:
    return list(schedule.get("retired") or [])


def retired_hours_for_day(schedule: dict, day: datetime) -> set[int]:
    stamp = day.date().isoformat()
    hours = set()
    for rec in retired_records(schedule):
        when = datetime.fromisoformat(rec["when"]).astimezone(LONDON)
        if when.date().isoformat() == stamp:
            hours.add(when.hour)
    return hours


def retired_guid_set(schedule: dict) -> set[str]:
    return {rec["guid"] for rec in retired_records(schedule) if rec.get("guid")}


def prune_schedule(schedule: dict) -> None:
    cutoff = london_now() - timedelta(days=14)
    kept = []
    for pin in schedule.get("pins", []):
        when = datetime.fromisoformat(pin["when"])
        if when >= cutoff:
            kept.append(pin)
    schedule["pins"] = kept
    retired = []
    for rec in retired_records(schedule):
        when = datetime.fromisoformat(rec["when"])
        if when >= cutoff:
            retired.append(rec)
    if retired or "retired" in schedule:
        schedule["retired"] = retired


def day_already_done(schedule: dict, day: datetime) -> bool:
    hours = hours_for_day(schedule, day)
    retired = retired_hours_for_day(schedule, day)
    needed = set(HOURS) - retired
    return needed.issubset(hours)


def existing_code(codes: dict, guid: str) -> str | None:
    rec = (codes.get("assigned") or {}).get(guid)
    if rec and rec.get("code"):
        return str(rec["code"])
    return None


def drop_day(schedule: dict, day: datetime) -> None:
    stamp = day.date().isoformat()
    kept = []
    for pin in schedule.get("pins", []):
        when = datetime.fromisoformat(pin["when"]).astimezone(LONDON)
        if when.date().isoformat() == stamp:
            path = os.path.join(PINS, pin.get("filename") or "")
            if pin.get("filename") and os.path.isfile(path):
                os.remove(path)
            continue
        kept.append(pin)
    schedule["pins"] = kept


def generate_day(
    day: datetime,
    pages: list[dict],
    schedule: dict,
    codes: dict,
    rewrite: bool = False,
    now: datetime | None = None,
) -> list[dict]:
    now = now or london_now()
    if rewrite:
        drop_day(schedule, day)
    filled = hours_for_day(schedule, day)
    retired_hours = retired_hours_for_day(schedule, day)
    retired_guids = retired_guid_set(schedule)
    missing = []
    for hour in HOURS:
        when = day.replace(hour=hour, minute=0, second=0, microsecond=0)
        if hour in filled or hour in retired_hours:
            continue
        if when < now:
            continue
        missing.append(hour)
    if not missing:
        print(f"pins  {day.date().isoformat()} has no missing future hours")
        return []
    os.makedirs(PINS, exist_ok=True)
    by_slug = {page["slug"]: page for page in pages}
    created = []
    day_used = {pin["slug"] for pin in pins_for_day(schedule, day)}
    for index, hour in enumerate(HOURS):
        when = day.replace(hour=hour, minute=0, second=0, microsecond=0)
        if hour not in missing:
            continue
        # Re-check in case a previous loop somehow filled this hour.
        if hour in hours_for_day(schedule, day):
            continue
        page = pick_page(pages, schedule, when, day_used)
        if page["slug"] not in by_slug:
            raise SystemExit(f"ERROR   {page['slug']} is not on the allowlist")
        template, hook = pick_creative(page, schedule, when, index)
        guid = f"pin-{when.strftime('%Y%m%d-%H')}-{page['slug'].replace('/', '-')}"
        if guid in retired_guids:
            print(f"pins  skip retired {guid}")
            continue
        code = existing_code(codes, guid) or str(next_code(codes))
        filename = f"{guid}.png"
        dest = os.path.join(PINS, filename)
        drawn = dict(page)
        drawn["pin_stat"] = hook.get("stat") or ""
        drawn["pin_stat_label"] = hook.get("stat_label") or ""
        drawn["pin_subline"] = hook.get("subline") or ""
        drawn["pin_description"] = hook.get("description") or ""
        drawn["pin_photo"] = photo_path(page["slug"], index + HOURS.index(hour))
        render(drawn, hook["headline"], template, dest)
        description = hook["description"].rstrip(".") + ". Ad. Info only, not advice."
        pin = {
            "when": when.isoformat(),
            "slug": page["slug"],
            "headline": hook["headline"],
            "subline": hook.get("subline") or "",
            "description": description,
            "template": template,
            "guid": guid,
            "filename": filename,
            "code": str(code),
            "pubDate": rfc822(when),
        }
        schedule.setdefault("pins", []).append(pin)
        codes.setdefault("assigned", {})[guid] = {
            "code": str(code),
            "slug": page["slug"],
            "when": pin["when"],
        }
        day_used.add(page["slug"])
        created.append(pin)
        print(f"pins  {when.strftime('%Y-%m-%d %H:%M %Z')}  {page['slug']}  {hook['headline']}")
    return created


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", help="London date YYYY-MM-DD (default: today)")
    parser.add_argument("--tomorrow", action="store_true", help="Also generate the next London day")
    parser.add_argument("--today", action="store_true", help="Generate today (default if no --date)")
    parser.add_argument("--rewrite", action="store_true", help="Rewrite pins for the chosen days")
    args = parser.parse_args()

    pages = load_pages()
    schedule = load_json(SCHEDULE, {"pins": []})
    codes = load_json(
        CODES,
        {
            "block": {"start": CODE_START, "end": CODE_END},
            "next": CODE_START,
            "assigned": {},
        },
    )
    prune_schedule(schedule)

    days = []
    if args.date:
        days.append(parse_day(args.date))
    else:
        days.append(parse_day(None))
    if args.tomorrow:
        days.append(days[0] + timedelta(days=1))

    created_any = False
    for day in days:
        created = generate_day(day, pages, schedule, codes, rewrite=args.rewrite)
        created_any = created_any or bool(created)

    write_feed(schedule)
    save_json(SCHEDULE, schedule)
    save_json(CODES, codes)
    print("pins  feed written", FEED)
    if not created_any:
        print("pins  nothing new")
    return 0


if __name__ == "__main__":
    sys.exit(main())
