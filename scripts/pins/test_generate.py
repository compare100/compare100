#!/usr/bin/env python3
"""Generator rules: fill only missing future hours, never double-book an hour."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import generate  # noqa: E402

LONDON = ZoneInfo("Europe/London")


def _page(slug: str) -> dict:
    return {
        "slug": slug,
        "title": slug,
        "topic": slug,
        "hooks": [
            {
                "headline": f"{slug} angle {i}",
                "subline": "A short supporting line",
                "stat": "Two words",
                "stat_label": "A useful label",
                "description": f"See {slug} on one page.",
            }
            for i in range(4)
        ],
    }


def _pin(day: datetime, hour: int, slug: str, code: str) -> dict:
    when = day.replace(hour=hour, minute=0, second=0, microsecond=0)
    guid = f"pin-{when.strftime('%Y%m%d-%H')}-{slug}"
    return {
        "when": when.isoformat(),
        "slug": slug,
        "headline": f"{slug} headline",
        "subline": "",
        "description": f"{slug} headline. Ad. Info only, not advice.",
        "template": "hero",
        "guid": guid,
        "filename": f"{guid}.png",
        "code": code,
        "pubDate": generate.rfc822(when),
    }


class GenerateDayFillTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pins_dir = os.path.join(self.tmp.name, "pins")
        os.makedirs(self.pins_dir)
        self.day = datetime(2026, 12, 30, tzinfo=LONDON)
        self.pages = [_page(f"page-{i}") for i in range(20)]
        self.codes = {"next": 711100, "assigned": {}}

    def tearDown(self):
        self.tmp.cleanup()

    def _render(self, page, headline, template, dest):
        with open(dest, "wb") as fh:
            fh.write(b"png")

    def test_partial_day_fills_only_missing_future_hours(self):
        schedule = {
            "pins": [
                _pin(self.day, 8, "page-0", "711001"),
                _pin(self.day, 9, "page-1", "711002"),
                _pin(self.day, 10, "page-2", "711003"),
            ]
        }
        now = self.day.replace(hour=10, minute=30)
        with patch.object(generate, "PINS", self.pins_dir), patch.object(
            generate, "render", self._render
        ), patch.object(generate, "photo_path", lambda slug, variant: "photo.jpg"):
            created = generate.generate_day(
                self.day, self.pages, schedule, self.codes, now=now
            )

        hours = [generate.pin_when(pin).hour for pin in schedule["pins"]]
        self.assertEqual(sorted(hours), list(range(8, 23)))
        self.assertEqual(len(hours), len(set(hours)))
        self.assertNotIn(7, hours)
        created_hours = [generate.pin_when(pin).hour for pin in created]
        self.assertEqual(created_hours, list(range(11, 23)))
        for pin in created:
            self.assertGreaterEqual(generate.pin_when(pin), now)
        kept = {pin["guid"] for pin in schedule["pins"] if pin["code"] in {"711001", "711002", "711003"}}
        self.assertEqual(len(kept), 3)

    def test_never_adds_a_second_item_to_an_hour(self):
        schedule = {
            "pins": [
                _pin(self.day, 8, "page-0", "711001"),
                _pin(self.day, 9, "page-2", "711002"),
            ]
        }
        now = self.day.replace(hour=9, minute=15)
        with patch.object(generate, "PINS", self.pins_dir), patch.object(
            generate, "render", self._render
        ), patch.object(generate, "photo_path", lambda slug, variant: "photo.jpg"):
            generate.generate_day(self.day, self.pages, schedule, self.codes, now=now)

        hour_counts = {}
        for pin in schedule["pins"]:
            hour = generate.pin_when(pin).hour
            hour_counts[hour] = hour_counts.get(hour, 0) + 1
        self.assertEqual(hour_counts[8], 1)
        self.assertEqual(hour_counts[9], 1)
        for hour in range(10, 23):
            self.assertEqual(hour_counts[hour], 1)
        self.assertNotIn(7, hour_counts)

    def test_retired_hour_is_not_recreated(self):
        retired = _pin(self.day, 7, "page-0", "711000")
        schedule = {
            "pins": [_pin(self.day, 8, "page-1", "711001")],
            "retired": [
                {
                    "guid": retired["guid"],
                    "slug": retired["slug"],
                    "when": retired["when"],
                    "code": retired["code"],
                }
            ],
        }
        now = self.day.replace(hour=6, minute=0)
        with patch.object(generate, "PINS", self.pins_dir), patch.object(
            generate, "render", self._render
        ), patch.object(generate, "photo_path", lambda slug, variant: "photo.jpg"):
            created = generate.generate_day(
                self.day, self.pages, schedule, self.codes, now=now
            )

        hours = [generate.pin_when(pin).hour for pin in schedule["pins"]]
        self.assertNotIn(7, hours)
        self.assertEqual(sorted(hours), list(range(8, 23)))
        self.assertTrue(all(generate.pin_when(pin).hour != 7 for pin in created))
        self.assertIn("711000", {rec["code"] for rec in schedule["retired"]})
        self.assertNotIn(retired["guid"], self.codes.get("assigned", {}))


class WriteFeedIdentityTest(unittest.TestCase):
    def test_rewrite_keeps_published_guid_and_image(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        pins_dir = os.path.join(tmp.name, "pins")
        os.makedirs(pins_dir)
        feed = os.path.join(tmp.name, "pinterest.xml")
        published = "amazon-smart-things-2026-12-30-v3"
        with open(os.path.join(pins_dir, f"{published}.png"), "wb") as fh:
            fh.write(b"published-png")
        with open(os.path.join(pins_dir, "pin-20261231-07-amazon-smart-things.png"), "wb") as fh:
            fh.write(b"schedule-png")
        with open(feed, "w", encoding="utf-8") as fh:
            fh.write(
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/">\n'
                "<channel>\n"
                "<item>\n"
                "<title>Smart home kit: four years of security updates</title>\n"
                "<link>https://compare100.com/amazon-smart-things/?711016</link>\n"
                "<description>Old description. Ad. Info only, not advice.</description>\n"
                f'<guid isPermaLink="false">{published}</guid>\n'
                "<pubDate>Thu, 31 Dec 2026 07:00:00 +0000</pubDate>\n"
                f'<enclosure url="https://compare100.com/pins/{published}.png" type="image/png" length="13"/>\n'
                f'<media:content url="https://compare100.com/pins/{published}.png" medium="image"/>\n'
                "</item>\n"
                "</channel>\n"
                "</rss>\n"
            )
        schedule = {
            "pins": [
                {
                    "when": "2026-12-31T07:00:00+00:00",
                    "slug": "amazon-smart-things",
                    "headline": "Smart lighting to set the mood in every room",
                    "description": "Explore smart bulbs and lightstrips. Ad. Info only, not advice.",
                    "guid": "pin-20261231-07-amazon-smart-things",
                    "filename": "pin-20261231-07-amazon-smart-things.png",
                    "code": "711016",
                    "pubDate": "Thu, 31 Dec 2026 07:00:00 +0000",
                }
            ]
        }
        with patch.object(generate, "FEED", feed), patch.object(generate, "PINS", pins_dir):
            generate.write_feed(schedule)
        xml = open(feed, encoding="utf-8").read()
        self.assertIn(f"<guid isPermaLink=\"false\">{published}</guid>", xml)
        self.assertIn(f"https://compare100.com/pins/{published}.png", xml)
        self.assertIn("Smart lighting to set the mood in every room", xml)
        self.assertNotIn("pin-20261231-07-amazon-smart-things", xml)
        self.assertIn('length="13"', xml)


if __name__ == "__main__":
    unittest.main()
