#!/usr/bin/env python3
"""Quality gate for rewritten pages.

Nothing gets committed to the site unless it passes every check below.
These exist because the original content failed all of them: one template,
nouns swapped, no figures, 300 words, stuffed with discourse markers.

Usage:  python quality-gate.py pkg/rewritten/whatever.json
Exit 0 = passed. Exit 1 = rejected, with reasons.
"""
import json, re, sys, os, html
from collections import Counter

MIN_WORDS        = 800     # the old pages averaged 420
MAX_SIBLING_OVERLAP = 0.15 # site-wide duplication was 43%
MIN_FIGURES      = 8       # specific numbers: rates, limits, prices, dates
MIN_SECTIONS     = 3
MIN_CONS         = 3       # a review with no real criticism is advertising

# Phrases that made the old content look machine-written.
BANNED = [
    'furthermore', 'moreover', 'consequently', 'in conclusion', 'ultimately,',
    'it is important to note', 'when it comes to', 'in today', 'look no further',
    'nestled', 'delve', 'tapestry', 'testament to', 'landscape of',
    'is the right choice for your', 'your gateway to', 'revolutionis', 'revolutioniz',
    'trustpilot',
]
# Structural tells: the same heading shape reused across a cluster
BANNED_HEADING_PATTERNS = [
    r'^is .* the right choice',
    r'^why choose ',
    r'^final thoughts',
    r'^conclusion',
]

def text_of(page):
    parts = [page.get('intro', '')]
    parts += [s.get('html', '') for s in page.get('sections', [])]
    parts += [f.get('a', '') for f in page.get('faqs', [])]
    parts.append(page.get('verdict', ''))
    raw = ' '.join(parts)
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', raw))).strip()

def shingles(t, n=6):
    w = t.lower().split()
    return set(' '.join(w[i:i + n]) for i in range(len(w) - n + 1))

# The date the headline and answer-first rules came in. A page checked before this
# was written to a different specification and is not in breach of anything.
NEW_RULES_FROM = (2026, 9, 12)
_MONTHS = {m: i for i, m in enumerate(
    ['January', 'February', 'March', 'April', 'May', 'June', 'July',
     'August', 'September', 'October', 'November', 'December'], 1)}

def _written_under_new_rules(page):
    """True if this page was checked on or after the rules came in.

    An unreadable or missing date counts as new: every run sets `checked`, so a
    page without one is being written now and should meet the current standard."""
    try:
        d, mth, y = (page.get('checked') or '').strip().split()
        return (int(y), _MONTHS[mth], int(d)) >= NEW_RULES_FROM
    except Exception:
        return True

# Slugs that must never be published again, whatever the queue says. Removed on
# 27 September 2026 after a trade mark notice from Stobbs acting for Lloyds Bank plc
# (ref 21996/30013). build.py also refuses to render them, but this is the control
# that matters: it runs inside the GitHub Action as well as inside the writing run,
# so a page cannot reach the site even if a future run picks the slug off the queue
# and ignores the playbook. Do not remove without Andy's explicit instruction.
BLOCKED_SLUGS = {
    'lloyds-bank-cash-isa',
    'lloyds-bank-club-lloyds-account',
    'lloyds-bank-mortgage-deals',
    'lloyds-bank-personal-loan',
    'scottish-widows-pension',
}
BLOCKED_TERMS = ('lloyds bank', 'lloydsbank.com')

# Withdrawn 6 December 2026 on Andy's instruction. This is not a trade mark matter,
# so it is kept apart from BLOCKED_SLUGS and carries its own message. The page
# claimed backpackers.com books "over 10,000 hostels across 180 countries"; the
# site is an outdoor gear review publication that books no accommodation at all.
# The URL now 301s to /category/travel/compare-uk-hostels/. rewrite-queue.json
# still carries the slug at done: null, so this is the control that stops a
# backlog run writing it again. Do not remove without Andy's explicit instruction.
WITHDRAWN_SLUGS = {
    'backpackers-com-hostels',
}


def check(page, siblings):
    fails = []
    if page.get('slug') in BLOCKED_SLUGS:
        return 0, 0, 0, ['slug is permanently blocked (trade mark notice, '
                         '27 September 2026) - this page must not be published']
    if page.get('slug') in WITHDRAWN_SLUGS:
        return 0, 0, 0, ['slug was withdrawn 6 December 2026 - the merchant does not '
                         'sell what its category implies, and the URL now redirects '
                         'to the Hostels hub; this page must not be published']
    _blob = json.dumps(page, ensure_ascii=False).lower()
    _hit = [t for t in BLOCKED_TERMS if t in _blob]
    if _hit:
        fails.append(f"blocked trade mark term present: {', '.join(_hit)} "
                     "- removed under a trade mark notice, 27 September 2026")
    t = text_of(page)
    words = len(t.split())

    if words < MIN_WORDS:
        fails.append(f"only {words} words (minimum {MIN_WORDS})")

    if len(page.get('sections', [])) < MIN_SECTIONS:
        fails.append(f"only {len(page.get('sections', []))} sections (minimum {MIN_SECTIONS})")

    if len(page.get('cons', [])) < MIN_CONS and page.get('verdict', '').strip():
        fails.append(f"only {len(page.get('cons', []))} cons listed (minimum {MIN_CONS}) "
                     "- a review with no real criticism reads as advertising")

    # Specific figures: money, percentages, years, durations, and counts.
    # The count patterns were missing at first, which rejected two pages that were
    # full of hard numbers ("6,000+ dealers", "122,000+ sales", "£1.6bn") simply
    # because none of them happened to be a percentage or a date.
    figs = re.findall(
        r'(£[\d,]+(?:\.\d+)?\s?(?:bn|m|k)?'          # £1,299 / £1.6bn / £750k
        r'|\d+(?:\.\d+)?%'                            # 4.75%
        r'|\b(?:19|20)\d{2}\b'                        # 2026
        r'|\b\d+(?:\.\d+)?\s?(?:days?|months?|years?|hours?|weeks?|miles?)\b'
        r'|\b\d{1,3}(?:,\d{3})+\+?\b'                 # 6,000+ / 122,000
        r'|\b\d+(?:\.\d+)?\s?(?:bn|m|k)\b'            # 2.5m / 1.1bn
        r'|\b\d+\s?(?:in|of)\s?\d+\b)', t)            # 1 in 10
    is_editorial = not page.get('pros') and not page.get('verdict', '').strip()
    if not is_editorial and len(figs) < MIN_FIGURES:
        fails.append(f"only {len(figs)} specific figures (minimum {MIN_FIGURES}) "
                     "- generic prose without numbers is what Google rejected before")

    low = t.lower()
    hits = [b for b in BANNED if b in low]
    if hits:
        fails.append(f"banned phrases present: {', '.join(hits[:6])}")

    for s in page.get('sections', []):
        hd = s.get('heading', '').lower().strip()
        for pat in BANNED_HEADING_PATTERNS:
            if re.search(pat, hd):
                fails.append(f"formulaic heading: '{s.get('heading')}'")

    # duplication against every sibling already on the site
    mine = shingles(t)
    worst, worst_slug = 0.0, ''
    for slug, stext in siblings.items():
        if slug == page['slug']:
            continue
        sh = shingles(stext)
        if not sh or not mine:
            continue
        ov = len(mine & sh) / min(len(mine), len(sh))
        if ov > worst:
            worst, worst_slug = ov, slug
    if worst > MAX_SIBLING_OVERLAP:
        fails.append(f"{worst*100:.0f}% phrase overlap with /{worst_slug}/ "
                     f"(maximum {MAX_SIBLING_OVERLAP*100:.0f}%)")

    # required fields
    for f in ('meta_title', 'meta_description', 'intro', 'verdict'):
        if f == 'verdict' and not page.get('pros'):
            continue                      # editorial pages have no verdict
        if not (page.get(f) or '').strip():
            fails.append(f"missing {f}")
    # 60, not 62, and it must match TITLE_MAX in src/build.py. fit_title() there
    # trims at that number by cutting the title at its last separator and keeping
    # the head, so a 61-character title does not ship slightly shortened - it
    # ships with its whole descriptive half removed. This limit was 62 until
    # 7 October 2026 and four pages went out that way.
    mt = page.get('meta_title', '')
    # The loan calculator title is 62 characters and is published whole
    # (trim_title is off for this slug only). Every other page stays at 60.
    title_max = 62 if page.get('slug') == 'uk-personal-loan-calculator' else 60
    if len(mt) > title_max:
        fails.append(f"meta_title {len(mt)} chars (max 60 - build.py trims at 60 "
                     f"by dropping everything after the last separator)")
    # The comparison table on the category hub shows one figure per provider, and
    # it can only be read as a comparison if every row answers the same question.
    # `headline` is that figure: the AER for a savings account, the excess for a
    # policy, the price per day for parking. It has to contain an actual number.
    #
    # BOTH OF THE RULES BELOW APPLY ONLY TO WORK DONE UNDER THEM. On 11 September
    # 2026 they were added without that guard, the publisher re-gated all 65 pages
    # in auto.json, 55 of them had been written before the rules existed, and the
    # publish aborted on every run - so nothing reached the site at all, including
    # pages with nothing wrong with them. Judging finished work by rules written
    # afterwards stops the line every time. Old pages are held to the new standard
    # at the moment they are next rewritten, which is the right moment.
    hl = page.get('headline') or {}
    if not is_editorial and _written_under_new_rules(page):
        if not (hl.get('label') or '').strip() or not (hl.get('value') or '').strip():
            fails.append("missing headline {label, value} - the one figure this "
                         "category is compared on")
        elif not re.search(r'\d', re.sub(r'<[^>]+>', '', hl.get('value', ''))):
            fails.append(f"headline value carries no number: {hl.get('value')!r}")

    # Answer first. A page that opens with a paragraph of scene-setting gives a
    # search engine nothing to lift, and gives a reader nothing to stay for.
    _lead = ' '.join(re.sub(r'\s+', ' ', html.unescape(
        re.sub(r'<[^>]+>', ' ', page.get('intro', '')))).split()[:60])
    if _written_under_new_rules(page) and not re.search(
            r'£[\d,]|\d+(?:\.\d+)?%|\b\d[\d,]*\b', _lead):
        fails.append("no figure in the first 60 words - open with the answer, "
                     "not with the scene")

    md = page.get('meta_description', '')
    if len(md) > 158:
        fails.append(f"meta_description {len(md)} chars (max 158)")
    # Bing flags a description under about 100 characters as an error and the
    # snippet has room for far more, so a short one is wasted space in the one
    # place a searcher decides whether to click. 120 is the floor.
    if md and len(md) < 120:
        fails.append(f"meta_description {len(md)} chars (min 120)")

    return words, len(figs), round(worst * 100), fails

def load_siblings(exclude_file):
    out = {}
    d = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rewritten')
    for f in os.listdir(d):
        if not f.endswith('.json') or f == os.path.basename(exclude_file):
            continue
        for p in json.load(open(os.path.join(d, f), encoding='utf-8')):
            out[p['slug']] = text_of(p)
    return out

def main():
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    path = sys.argv[1]

    # --only=slug,slug  checks just those pages while still comparing them against
    # every sibling. The publisher uses it to gate the pages it is adding, not the
    # whole back catalogue.
    #
    # This exists because of a real outage on 11 September 2026. Two new rules were
    # added to the gate, the publisher re-gated all 65 pages in auto.json, 55 of them
    # pre-dated the rules, and the Action failed on every run - so nothing published
    # at all, including pages that were perfectly fine. A gate that judges finished
    # work by rules written after it was finished will stop the line every time.
    only = None
    for a in sys.argv[2:]:
        if a.startswith('--only='):
            only = {x for x in a[len('--only='):].split(',') if x}

    pages = json.load(open(path, encoding='utf-8'))
    sib = load_siblings(path)
    for p in pages:                       # pages in the same file check against each other too
        sib.setdefault(p['slug'], text_of(p))
    if only is not None:
        skipped = [p for p in pages if p['slug'] not in only]
        pages = [p for p in pages if p['slug'] in only]
        print(f"checking {len(pages)} page(s); {len(skipped)} existing page(s) "
              f"left alone\n")

    failed = 0
    print(f"{'page':<44}{'words':>7}{'figs':>6}{'dup%':>6}  result")
    print('-' * 78)
    for p in pages:
        w, f, d, fails = check(p, sib)
        if fails:
            failed += 1
            print(f"{p['slug'][:42]:<44}{w:>7}{f:>6}{d:>5}%  REJECTED")
            for x in fails:
                print(f"{'':<44}      - {x}")
        else:
            print(f"{p['slug'][:42]:<44}{w:>7}{f:>6}{d:>5}%  passed")
    print('-' * 78)
    print(f"{len(pages) - failed} passed, {failed} rejected")
    sys.exit(1 if failed else 0)

if __name__ == '__main__':
    main()
