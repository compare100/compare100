#!/usr/bin/env python3
"""Zero-credit UK Money rate and product-pull watcher for Compare100.

Standard library only. Fetches verified official UK provider URLs, checks HTTP
status and expected rate/issue strings, and writes STALE_ALERTS.md only when a
rate changes or a product disappears.

Exit codes:
  0 = all checks matched (or only transient network/bot-block warnings)
  2 = verified rate drift or pulled product detected (agent action needed)
"""

from __future__ import annotations

import html
import json
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
SOURCES_FILE = BASE_DIR / "money_rate_sources.json"
ALERTS_FILE = BASE_DIR / "STALE_ALERTS.md"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.9",
}


def strip_html(raw: str) -> str:
    text = re.sub(r"<script[^>]*>.*?</script>", " ", raw, flags=re.S | re.I)
    text = re.sub(r"<style[^>]*>.*?</style>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def fetch_url(url: str, timeout: int = 20) -> tuple[int, str, str | None]:
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            body = resp.read().decode("utf-8", errors="replace")
            return status, body, None
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        return exc.code, body, f"HTTP {exc.code}"
    except Exception as exc:  # noqa: BLE001
        return 0, "", str(exc)


def extract_live_percentages(text: str, limit: int = 8) -> list[str]:
    seen: list[str] = []
    for match in re.findall(r"\b\d{1,2}\.\d{2}%\b", text):
        if match not in seen:
            seen.append(match)
        if len(seen) >= limit:
            break
    return seen


def main() -> int:
    config = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    drifts: list[dict] = []
    warnings: list[dict] = []
    ok_count = 0

    for item in config["sources"]:
        status, raw_html, err = fetch_url(item["url"])
        text = strip_html(raw_html)

        if status == 404 or status == 410:
            drifts.append({
                "id": item["id"],
                "provider": item["provider"],
                "slugs": item["slugs"],
                "url": item["url"],
                "reason": f"Page returned HTTP {status} (possible pulled product)",
                "seen_rates": [],
            })
            continue

        if status in (0, 403, 429, 500, 502, 503, 504) or len(text) < 200:
            warnings.append({
                "id": item["id"],
                "provider": item["provider"],
                "url": item["url"],
                "reason": err or f"HTTP {status} / short body ({len(text)} chars, possible bot block)",
            })
            continue

        forbidden_hits = [
            pat for pat in item.get("forbidden_patterns", [])
            if pat.lower() in text.lower()
        ]
        missing = [
            pat for pat in item.get("expected_patterns", [])
            if pat.lower() not in text.lower()
        ]

        if forbidden_hits or missing:
            reasons = []
            if forbidden_hits:
                reasons.append(f"Matched pulled/error text: {', '.join(forbidden_hits)}")
            if missing:
                reasons.append(f"Missing expected values: {', '.join(missing)}")
            drifts.append({
                "id": item["id"],
                "provider": item["provider"],
                "slugs": item["slugs"],
                "url": item["url"],
                "reason": "; ".join(reasons),
                "seen_rates": extract_live_percentages(text),
            })
        else:
            ok_count += 1

    print(
        f"Money rate watcher ({now_str}): "
        f"{ok_count} OK, {len(drifts)} drift(s), {len(warnings)} warning(s)."
    )
    for w in warnings:
        print(f"  WARN  {w['id']}: {w['reason']}")
    for d in drifts:
        rates = f" | live % seen: {', '.join(d['seen_rates'])}" if d["seen_rates"] else ""
        print(f"  DRIFT {d['id']} ({', '.join(d['slugs'])}): {d['reason']}{rates}")

    if drifts:
        lines = [
            f"# Compare100 Money Rate Alerts ({now_str})",
            "",
            f"{len(drifts)} source(s) drifted from verified Compare100 figures:",
            "",
        ]
        for d in drifts:
            lines.append(f"- **{d['provider']}** (`{', '.join(d['slugs'])}`): {d['reason']}")
            if d["seen_rates"]:
                lines.append(f"  - Live % on page: {', '.join(d['seen_rates'])}")
            lines.append(f"  - Source: {d['url']}")
        ALERTS_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return 2

    if ALERTS_FILE.exists():
        ALERTS_FILE.unlink()
    return 0


if __name__ == "__main__":
    sys.exit(main())
