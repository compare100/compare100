#!/usr/bin/env python3
"""Notify IndexNow of pages changed in the latest commit.

Stdlib only, matching apply-rewrites.py. Network and HTTP failures are logged
and the process still exits 0 so a transient IndexNow error never fails publish.
"""
import argparse, json, os, subprocess, sys, urllib.error, urllib.request

HOST = "compare100.com"
KEY = "721a110265de4636acd62c1eb0524581"
KEY_LOCATION = "https://compare100.com/721a110265de4636acd62c1eb0524581.txt"
ENDPOINT = "https://api.indexnow.org/IndexNow"
USER_AGENT = "compare100-publisher"
BATCH_SIZE = 10000
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def changed_site_files():
    r = subprocess.run(
        ["git", "diff-tree", "--no-commit-id", "--name-only",
         "--diff-filter=ACMR", "-r", "HEAD", "--", "site/"],
        capture_output=True, text=True, cwd=HERE)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout or "git diff-tree failed").strip())
    return [line.strip() for line in r.stdout.splitlines() if line.strip()]


def file_to_url(path):
    """Map a repo path to a public URL, or None when it is not a page."""
    path = path.replace("\\", "/")
    if path.startswith("./"):
        path = path[2:]
    if path == "site/index.html":
        return "https://compare100.com/"
    if path.startswith("site/") and path.endswith("/index.html"):
        rel = path[len("site/"):-len("index.html")]
        if rel and "//" not in rel:
            return "https://compare100.com/" + rel
    return None


def collect_urls(paths):
    return sorted({url for path in paths if (url := file_to_url(path))})


def payload_for(urls):
    return {
        "host": HOST,
        "key": KEY,
        "keyLocation": KEY_LOCATION,
        "urlList": urls,
    }


def post_batch(urls):
    body = json.dumps(payload_for(urls), ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        ENDPOINT, data=body, method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": USER_AGENT,
        })
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status


def main():
    parser = argparse.ArgumentParser(description="Ping IndexNow for changed pages")
    parser.add_argument("--dry-run", action="store_true",
                        help="print the JSON payload and URL count without posting")
    args = parser.parse_args()

    try:
        paths = changed_site_files()
    except Exception as e:
        print(f"IndexNow: could not inspect the pushed commit: {e}")
        return 0

    urls = collect_urls(paths)
    if not urls:
        print("IndexNow: no changed index.html pages to submit")
        return 0

    batches = [urls[i:i + BATCH_SIZE] for i in range(0, len(urls), BATCH_SIZE)]

    if args.dry_run:
        for batch in batches:
            print(json.dumps(payload_for(batch), indent=2, ensure_ascii=False))
        print(f"IndexNow dry-run: {len(urls)} URL(s) in {len(batches)} batch(es)")
        return 0

    for i, batch in enumerate(batches, 1):
        label = f"batch {i}/{len(batches)}" if len(batches) > 1 else f"{len(batch)} URL(s)"
        try:
            status = post_batch(batch)
            print(f"IndexNow: HTTP {status}, submitted {len(batch)} URL(s)"
                  + (f" ({label})" if len(batches) > 1 else ""))
        except urllib.error.HTTPError as e:
            detail = e.reason
            try:
                body = e.read().decode("utf-8", "replace").strip()
                if body:
                    detail = f"{detail}: {body}"
            except Exception:
                pass
            print(f"IndexNow: HTTP error {e.code} submitting {len(batch)} URL(s): {detail}")
        except Exception as e:
            print(f"IndexNow: request failed submitting {len(batch)} URL(s): {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
