"""Read allowlisted pages and pull figures that are already on the page."""
from __future__ import annotations

import glob
import html
import json
import os
import re
from html.parser import HTMLParser

from hooks import HOOKS, hooks_for

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
ALLOWLIST = os.path.join(ROOT, "src", "pin-allowlist.json")
REWRITTEN = os.path.join(ROOT, "src", "rewritten")
SITE = os.path.join(ROOT, "site")

LLOYDS_MARKERS = (
    "lloyds",
    "halifax",
    "bank of scotland",
    "scottish widows",
    "mbna",
    "birmingham midshires",
)

# Pages that no longer have their own HTML still sit on the allowlist.
FALLBACK_HTML = {
    "backpackers-com-hostels": os.path.join(
        SITE, "category", "travel", "compare-uk-hostels", "index.html"
    ),
}


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.skip = False
        self.h1 = ""
        self._in_h1 = False
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip = True
        if tag == "h1":
            self._in_h1 = True
        if tag == "title":
            self._in_title = True

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = False
        if tag == "h1":
            self._in_h1 = False
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self.skip:
            return
        text = data.strip()
        if not text:
            return
        if self._in_h1:
            self.h1 += text + " "
        if self._in_title:
            self.title += text
        self.parts.append(text)


def _clean(value) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        value = " ".join(str(v) for v in value.values() if v)
    elif isinstance(value, list):
        bits = []
        for item in value:
            if isinstance(item, dict):
                bits.append(" ".join(str(v) for v in item.values() if v))
            else:
                bits.append(str(item))
        value = " ".join(bits)
    text = html.unescape(re.sub(r"<[^>]+>", " ", str(value)))
    return re.sub(r"\s+", " ", text).strip()


def _uniq(items: list[str]) -> list[str]:
    out = []
    seen = set()
    for item in items:
        key = item.replace(" ", "").rstrip(",.")
        if key and key not in seen:
            seen.add(key)
            out.append(item.rstrip(","))
    return out


def load_allowlist() -> dict:
    with open(ALLOWLIST, encoding="utf-8") as fh:
        data = json.load(fh)
    slugs = data.get("slugs") or {}
    if len(slugs) < 1:
        raise SystemExit("ERROR   pin allowlist is empty")
    return slugs


def load_rewritten() -> dict:
    pages = {}
    for path in glob.glob(os.path.join(REWRITTEN, "*.json")):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, list):
            continue
        for page in data:
            if isinstance(page, dict) and page.get("slug"):
                pages[page["slug"]] = page
    return pages


def html_path(slug: str) -> str:
    direct = os.path.join(SITE, slug, "index.html")
    if os.path.isfile(direct):
        return direct
    fallback = FALLBACK_HTML.get(slug)
    if fallback and os.path.isfile(fallback):
        return fallback
    return ""


def is_lloyds(slug: str, title: str) -> bool:
    blob = f"{slug} {title}".lower()
    return any(marker in blob for marker in LLOYDS_MARKERS)


def page_record(slug: str, meta: dict, rewritten: dict) -> dict:
    title = _clean(meta.get("title") or slug)
    rw = rewritten.get(slug) or {}
    path = html_path(slug)
    h1 = ""
    html_text = ""
    if path:
        raw = open(path, encoding="utf-8").read()
        parser = _Text()
        parser.feed(raw)
        h1 = _clean(parser.h1)
        html_text = _clean(" ".join(parser.parts))
        if not title:
            title = _clean(parser.title) or slug

    blob_parts = [
        title,
        h1,
        _clean(rw.get("title")),
        _clean(rw.get("headline")),
        _clean(rw.get("answer")),
        _clean(rw.get("intro")),
        _clean(rw.get("meta_description")),
        _clean(rw.get("verdict")),
        _clean(rw.get("key_facts")),
        html_text[:8000],
    ]
    blob = " ".join(p for p in blob_parts if p)
    headline_value = ""
    if isinstance(rw.get("headline"), dict):
        headline_value = _clean(rw["headline"].get("value"))
    preferred = headline_value + " " + _clean(rw.get("answer")) + " " + _clean(rw.get("title"))
    money = _uniq(
        re.findall(r"£\s?\d[\d,]*(?:\.\d+)?", preferred)
        + re.findall(r"£\s?\d[\d,]*(?:\.\d+)?", blob)
    )
    pct = _uniq(
        re.findall(r"\d+(?:\.\d+)?\s?%", preferred)
        + re.findall(r"\d+(?:\.\d+)?\s?%", blob)
    )
    checked = _clean(rw.get("checked"))
    if not checked:
        match = re.search(
            r"(?:Checked|checked)\s+(\d{1,2}\s+\w+\s+2026)", html_text
        )
        if match:
            checked = match.group(1)
    topic = h1 or _clean(rw.get("title")) or title
    return {
        "slug": slug,
        "title": title,
        "topic": topic,
        "checked": checked,
        "money": money[:8],
        "pct": pct[:6],
        "headline_label": _clean((rw.get("headline") or {}).get("label"))
        if isinstance(rw.get("headline"), dict)
        else "",
        "headline_value": _clean((rw.get("headline") or {}).get("value"))
        if isinstance(rw.get("headline"), dict)
        else "",
        "lloyds": is_lloyds(slug, title + " " + topic),
    }


def load_pages() -> list[dict]:
    rewritten = load_rewritten()
    allow = load_allowlist()
    missing = [slug for slug in allow if slug not in HOOKS]
    extra = [slug for slug in HOOKS if slug not in allow]
    if missing or extra:
        raise SystemExit(
            "ERROR   pin hooks must match the allowlist exactly: "
            f"missing {missing} extra {extra}"
        )
    pages = []
    for slug, meta in allow.items():
        rec = page_record(slug, meta, rewritten)
        if rec["lloyds"]:
            continue
        rec["hooks"] = hooks_for(slug)
        pages.append(rec)
    if not pages:
        raise SystemExit("ERROR   no usable allowlisted pages")
    return pages
