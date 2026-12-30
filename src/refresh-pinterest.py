#!/usr/bin/env python3
"""Give a changed Pinterest RSS item a fresh GUID and image filename.

Pinterest's auto-publisher treats a GUID it has already seen as a duplicate
and skips the item. Replacing a pin image or rewriting its title or
description is therefore invisible unless the GUID and the image URL both
change. This script watches src/static/pinterest.xml and the canonical
pin files in src/static/pins/{slug}.png (or .mp4 for a reel). When an
item's copy or creative changes, it:

  * copies the canonical file to {slug}-{YYYY-MM-DD}-vN.{ext}
  * points the RSS item at that new file
  * writes a matching GUID and a new pubDate

The original {slug}.png stays in place so Pins already published at that
URL never break. Previous versioned files are kept for the same reason.

src/pinterest-state.json records the last published hash of each item.
The publish Action runs this script before build.py, so a pin update that
lands on main is republished without a separate manual GUID bump.

Stdlib only, like the rest of the publish path.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from urllib.parse import urlparse
from xml.etree import ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, "static")
FEED = os.path.join(STATIC, "pinterest.xml")
PINS = os.path.join(STATIC, "pins")
STATE = os.path.join(HERE, "pinterest-state.json")
SITE = "https://compare100.com"
MEDIA_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov")
MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
}
ITEM_RE = re.compile(r"<item>.*?</item>", re.S)
VERSION_RE = re.compile(r"-(\d{4}-\d{2}-\d{2})-v(\d+)$")


def slug_from_link(link: str) -> str:
    path = urlparse(link).path.strip("/")
    if not path:
        raise SystemExit(f"ERROR   Pinterest item link has no slug: {link}")
    return path.split("/")[0]


def content_hash(title: str, description: str, link: str, payload: bytes) -> str:
    h = hashlib.sha256()
    for part in (title, description, link):
        h.update(part.encode("utf-8"))
        h.update(b"\0")
    h.update(payload)
    return h.hexdigest()


def canonical_file(slug: str, fallback_filename: str) -> str:
    fallback = os.path.join(PINS, os.path.basename(fallback_filename)) if fallback_filename else ""
    # A second RSS item can share a landing URL with an older pin. When that
    # item already points at its own dated file, that file is the creative.
    if fallback_filename and os.path.isfile(fallback):
        stem = os.path.splitext(os.path.basename(fallback_filename))[0]
        if stem != slug:
            return fallback
    for ext in MEDIA_EXTS:
        path = os.path.join(PINS, slug + ext)
        if os.path.isfile(path):
            return path
    if fallback and os.path.isfile(fallback):
        return fallback
    raise SystemExit(
        f"ERROR   no canonical pin file for {slug} in {PINS} "
        f"and enclosure file {fallback_filename!r} is missing"
    )


def enclosure_filename(item_xml: str) -> str:
    m = re.search(r'<enclosure url="([^"]+)"', item_xml)
    if not m:
        raise SystemExit("ERROR   Pinterest item is missing an enclosure")
    return os.path.basename(urlparse(m.group(1)).path)


def item_guid(item_xml: str) -> str:
    m = re.search(r"<guid[^>]*>(.*?)</guid>", item_xml)
    if not m:
        raise SystemExit("ERROR   Pinterest item is missing a guid")
    return m.group(1)


def item_text(item_xml: str, tag: str) -> str:
    m = re.search(rf"<{tag}>(.*?)</{tag}>", item_xml, re.S)
    if not m:
        raise SystemExit(f"ERROR   Pinterest item is missing <{tag}>")
    return m.group(1)


def published_version(slug: str, guid: str, filename: str) -> int:
    versions = [1]
    for value in (guid, os.path.splitext(filename)[0]):
        if value == slug:
            continue
        m = VERSION_RE.search(value)
        if m and value.startswith(slug + "-"):
            versions.append(int(m.group(2)))
    if os.path.isdir(PINS):
        prefix = slug + "-"
        for name in os.listdir(PINS):
            stem, _ext = os.path.splitext(name)
            if stem.startswith(prefix):
                m = VERSION_RE.search(stem)
                if m:
                    versions.append(int(m.group(2)))
    return max(versions)


def next_identity(slug: str, guid: str, filename: str, ext: str, day: str) -> tuple[str, str]:
    version = published_version(slug, guid, filename) + 1
    ident = f"{slug}-{day}-v{version}"
    return ident, ident + ext


def rfc822(now: datetime) -> str:
    return now.strftime("%a, %d %b %Y %H:%M:%S +0000")


def rewrite_item(item_xml: str, guid: str, pub_date: str, url: str, mime: str, length: int) -> str:
    medium = "video" if mime.startswith("video/") else "image"
    item_xml = re.sub(
        r"<guid[^>]*>.*?</guid>",
        f'<guid isPermaLink="false">{guid}</guid>',
        item_xml,
        count=1,
    )
    item_xml = re.sub(r"<pubDate>.*?</pubDate>", f"<pubDate>{pub_date}</pubDate>", item_xml, count=1)
    item_xml = re.sub(
        r"<enclosure url=\"[^\"]+\" type=\"[^\"]+\" length=\"[^\"]+\"/>",
        f'<enclosure url="{url}" type="{mime}" length="{length}"/>',
        item_xml,
        count=1,
    )
    item_xml = re.sub(
        r"<media:content url=\"[^\"]+\" medium=\"[^\"]+\"/>",
        f'<media:content url="{url}" medium="{medium}"/>',
        item_xml,
        count=1,
    )
    return item_xml


def previous_state(pins: dict, slug: str, guid: str) -> dict | None:
    if guid in pins:
        return pins[guid]
    slug_prev = pins.get(slug)
    if not slug_prev:
        return None
    stored_guid = slug_prev.get("guid")
    # Legacy state is keyed by landing slug. Use it only for the item that
    # owns that slug, not for a later item that shares the same URL.
    if guid == slug or stored_guid in (guid, slug):
        return slug_prev
    return None


def remember_state(pins: dict, slug: str, guid: str, record: dict) -> None:
    pins[guid] = record
    current = pins.get(slug)
    # Keep the legacy landing-slug key only for the item that owns it.
    if current is None or guid == slug or current.get("guid") == guid:
        pins[slug] = record


def load_state() -> dict:
    if not os.path.isfile(STATE):
        return {"pins": {}}
    with open(STATE, encoding="utf-8") as fh:
        data = json.load(fh)
    data.setdefault("pins", {})
    return data


def save_state(state: dict) -> None:
    with open(STATE, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2, sort_keys=True)
        fh.write("\n")


def file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if not os.path.isfile(FEED):
        print("pinterest  no feed, nothing to refresh")
        return 0

    ET.parse(FEED)
    xml = open(FEED, encoding="utf-8").read()
    items = ITEM_RE.findall(xml)
    if not items:
        raise SystemExit("ERROR   pinterest.xml has no items")

    state = load_state()
    pins = state["pins"]
    now = datetime.now(timezone.utc)
    day = now.strftime("%Y-%m-%d")
    bumped = []
    recorded = []
    changed_xml = xml

    for item_xml in items:
        link = item_text(item_xml, "link")
        title = item_text(item_xml, "title")
        description = item_text(item_xml, "description")
        slug = slug_from_link(link)
        guid = item_guid(item_xml)
        filename = enclosure_filename(item_xml)
        canon = canonical_file(slug, filename)
        ext = os.path.splitext(canon)[1].lower()
        mime = MIME[ext]
        payload = open(canon, "rb").read()
        digest = content_hash(title, description, link, payload)
        published_path = os.path.join(PINS, filename)
        previous = previous_state(pins, slug, guid)
        record = {
            "guid": guid,
            "filename": filename,
            "sha256": digest,
            "pubDate": item_text(item_xml, "pubDate"),
        }

        if previous is None:
            remember_state(pins, slug, guid, record)
            recorded.append(guid)
            continue

        if previous.get("sha256") == digest:
            remember_state(pins, slug, guid, record)
            continue

        already_bumped = (
            guid != previous.get("guid")
            and filename != previous.get("filename")
            and os.path.isfile(published_path)
            and file_sha256(published_path) == file_sha256(canon)
        )
        if already_bumped:
            remember_state(pins, slug, guid, record)
            recorded.append(guid)
            continue

        new_guid, new_name = next_identity(slug, guid, filename, ext, day)
        dest = os.path.join(PINS, new_name)
        if os.path.abspath(dest) != os.path.abspath(canon):
            shutil.copy2(canon, dest)
        length = os.path.getsize(dest)
        url = f"{SITE}/pins/{new_name}"
        # Hourly pins keep their scheduled pubDate. A fresh timestamp would
        # publish every rewritten pin at once, before its London hour.
        existing_pub = item_text(item_xml, "pubDate")
        pub_date = existing_pub or rfc822(now)
        new_item = rewrite_item(item_xml, new_guid, pub_date, url, mime, length)
        if new_item == item_xml:
            raise SystemExit(f"ERROR   failed to rewrite Pinterest item {slug}")
        changed_xml = changed_xml.replace(item_xml, new_item, 1)
        remember_state(pins, slug, new_guid, {
            "guid": new_guid,
            "filename": new_name,
            "sha256": digest,
            "pubDate": pub_date,
        })
        bumped.append(f"{slug} -> {new_guid}")

    if changed_xml != xml:
        with open(FEED, "w", encoding="utf-8") as fh:
            fh.write(changed_xml)
        ET.parse(FEED)

    save_state(state)
    if bumped:
        print("pinterest  refreshed " + ", ".join(bumped))
    elif recorded:
        print("pinterest  recorded " + ", ".join(recorded))
    else:
        print("pinterest  no pin changes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
