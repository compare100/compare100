#!/usr/bin/env python3
"""Static site generator for compare100.com — rebuilds from the WordPress WXR export.
Preserves every URL and image path; outputs clean, fast, schema-marked HTML."""
import xml.etree.ElementTree as ET, re, html, os, json, shutil
from collections import defaultdict
from datetime import datetime

# Paths resolve relative to this file, so the repo works anywhere it is cloned.
HERE = os.path.dirname(os.path.abspath(__file__))
WXR  = os.environ.get('C100_WXR', os.path.join(HERE, 'wxr', 'compare100.xml'))
# C100_OUT moves the generated site somewhere other than ./site, and it exists
# to keep two builders out of each other's way.
#
# The publish Action rebuilds site/ and commits it every half hour. While
# Claude also built into site/ and committed the result, both were writing the
# same few hundred generated files, and every pull collided: three merges in
# one week, every conflict in site/ and not one in src/. Resolving them by hand
# achieves nothing either, because the files are regenerated from source anyway.
#
# So Claude builds with C100_OUT pointing at _preview/, which is gitignored,
# and commits src/ only. The Action stays the only thing that writes the
# generated pages, and there is nothing left for a merge to disagree about.
# _preview/wp-content is a symlink to site/wp-content, so a preview build has
# the real images for checking a page before it is committed.
#
# The trade-off: after a src/ change, site/ is stale until the Action next
# runs, so the repository can hold pages that do not match the source for up
# to half an hour. Anyone reviewing Claude's work should read src/, not site/.
OUT  = os.environ.get('C100_OUT', os.path.join(os.path.dirname(HERE), 'site'))
SITE = 'https://compare100.com'
NS = {'wp': 'http://wordpress.org/export/1.2/',
      'content': 'http://purl.org/rss/1.0/modules/content/',
      'excerpt': 'http://wordpress.org/export/1.2/excerpt/'}

# ---------------------------------------------------------------- parse
root = ET.parse(WXR).getroot(); ch = root.find('channel')

def g(el, path, d=''):
    x = el.find(path, NS)
    return (x.text or d) if x is not None else d

cats, catparent, catname = {}, {}, {}
caticon, catintro, catbrand = {}, {}, {}
for c in ch.findall('wp:category', NS):
    s = g(c, 'wp:category_nicename'); catparent[s] = g(c, 'wp:category_parent')
    # decode once: "Fitness &amp; Wearables" is escaped again downstream otherwise
    catname[s] = html.unescape(g(c, 'wp:cat_name'))
    desc = g(c, 'wp:category_description')
    m = re.search(r'src="([^"]+)"', desc or '')
    if m: caticon[s] = m.group(1).replace('https://compare100.com', '')
    txt = re.sub(r'<[^>]+>', ' ', desc or '')
    txt = re.sub(r'\s+', ' ', html.unescape(txt)).strip()
    if txt: catintro[s] = txt
    for tm in c.findall('wp:termmeta', NS):
        k = tm.find('wp:meta_key', NS); v = tm.find('wp:meta_value', NS)
        if k is not None and k.text == 'brandimage' and v is not None and v.text:
            catbrand[s] = v.text

TOP_EARLY = ['insurance', 'money', 'travel', 'mobile-phones', 'utilities', 'motoring', 'shopping']

# ---- categories WordPress never had --------------------------------------
# The category tree above is parsed entirely from the WordPress export, which is
# the read-only record of what the old site actually held. A section the old site
# never covered therefore has no category for its pages to sit in, and the
# new_page check further down refuses a page filed under a category it does not
# know - deliberately, because the page would otherwise vanish into a hub that is
# never built.
#
# Extra categories are declared here rather than by editing the export.
#   nicename: (display name, parent, icon path or '')
# The parent must be one of TOP_EARLY or the category appears in no navigation.
# The icon is optional: cat_icon() returns nothing when a category has none, so
# the category renders as plain text until an icon file is added under
# site/wp-content/uploads/ and named here. A category declared here but with no
# pages in it yet is dropped again further down, right after bycat is built, so
# declaring one before its pages exist changes nothing on the site.
EXTRA_CATS = {
    'appliances': ('Appliances', 'shopping',
                   '/wp-content/uploads/2026/12/Appliances-Icon-Compare100.webp'),
    'floorcare':  ('Floorcare',  'shopping',
                   '/wp-content/uploads/2026/12/Floorcare-Icon-Compare100.webp'),
}
for _s, (_n, _p, _i) in EXTRA_CATS.items():
    if _s in catparent:
        raise SystemExit(f'ERROR   extra category "{_s}" is already in the WordPress '
                         f'export. Remove it from EXTRA_CATS.')
    if _p not in TOP_EARLY:
        raise SystemExit(f'ERROR   extra category "{_s}" has parent "{_p}", which is not '
                         f'a top-level section: {", ".join(TOP_EARLY)}')
    catparent[_s] = _p
    catname[_s] = _n
    if _i: caticon[_s] = _i
if EXTRA_CATS:
    print(f'extracat {len(EXTRA_CATS)} categories added that the export never had: '
          + ', '.join(sorted(EXTRA_CATS)))
atts = {}
for it in ch.findall('item'):
    if g(it, 'wp:post_type') == 'attachment':
        atts[g(it, 'wp:post_id')] = g(it, 'wp:attachment_url')

def relpath(u):
    """Keep image paths identical to the old site so the uploads folder drops straight in.
    Also folds the sister domain compare100.co.uk back onto this site."""
    if not u: return ''
    return re.sub(r'^https?://(?:www\.)?compare100\.(?:com|co\.uk)', '', u)

posts, pages = [], []
for it in ch.findall('item'):
    ty, st = g(it, 'wp:post_type'), g(it, 'wp:status')
    if ty not in ('post', 'page'): continue
    if st != 'publish': continue          # private, draft, pending and blog templates: discarded
    meta = {}
    for pm in it.findall('wp:postmeta', NS):
        meta[g(pm, 'wp:meta_key')] = g(pm, 'wp:meta_value')
    cs = [(e.get('nicename'), e.text) for e in it.findall('category') if e.get('domain') == 'category']
    rec = dict(
        # WordPress stores titles with entities already encoded ("Legal &amp; General").
        # Everything downstream runs esc() on them, so decode once here or the page
        # prints "Legal &amp; General" as literal text.
        title=html.unescape(g(it, 'title')), slug=g(it, 'wp:post_name'), type=ty,
        date=g(it, 'wp:post_date')[:10], modified=g(it, 'wp:post_modified')[:10],
        content=g(it, 'content:encoded'), excerpt=g(it, 'excerpt:encoded'),
        seo_title=meta.get('_yoast_wpseo_title', ''), seo_desc=meta.get('_yoast_wpseo_metadesc', ''),
        focuskw=meta.get('_yoast_wpseo_focuskw', ''),
        logo=relpath(atts.get(meta.get('_thumbnail_id', ''), '')),
        offer_url=meta.get('rehub_offer_product_url', '') or meta.get('learn_more_url', ''),
        btn=meta.get('rehub_offer_btn_text', '') or 'Get Quotes',
        cats=cs, status=st,
    )
    (posts if ty in ('post', 'blog') else pages).append(rec)

# ---- permanently removed pages ------------------------------------------
# Removed 27 September 2026 following a trade mark notice from Stobbs acting for
# Lloyds Bank plc (ref 21996/30013, dated 23 September 2026). These slugs are
# dropped here, before anything else runs, so they disappear from the pages, the
# category hubs, the comparison tables on sibling pages, the sitemap, the RSS
# feed, llms.txt, the search index and the verified figures index in one move.
#
# Do NOT simply delete the entry from src/rewritten/ - that only reverts the page
# to the original WordPress copy, which still carries the brand. The cash ISA,
# Club Lloyds and mortgage URLs stay 410. On 30 December 2026 Andy asked that
# /lloyds-bank-personal-loan/ 301 to /uk-personal-loan-calculator/ instead.
# The page content itself stays unpublished.
_TRADEMARK_REMOVED = {
    'lloyds-bank-cash-isa',
    'lloyds-bank-club-lloyds-account',
    'lloyds-bank-mortgage-deals',
    'lloyds-bank-personal-loan',
}

# Withdrawn 6 December 2026 on Andy's instruction, and handled the OPPOSITE way to
# the four slugs above: this URL 301s to the Hostels hub rather than answering 410.
#
# backpackers-com-hostels sat in the Hostels category and described backpackers.com
# as a booking platform with "over 10,000 hostels across 180 countries" and rooms
# "starting from just £8 per night". None of that is true of the merchant. Checked in
# a browser on 6 December 2026, backpackers.com is "Trail-Tested Gear Reviews &
# Packing Lists": an outdoor gear review site that books no accommodation at all.
# Its affiliate row also pointed at the www host, which answers Cloudflare error
# 1014 (CNAME Cross-User Banned) with a 403, so every click landed on an error
# screen. The page had 0 clicks, 0 impressions and no affiliate network.
#
# A 301 and not a 410 because, unlike the Lloyds pages, there is nothing wrong with
# the subject: someone who wanted a hostel should land on the hostels hub. The rule
# lives in src/static/_redirects, which this build turns into worker/redirects.js.
# src/quality-gate.py blocks the slug as well, because the queue still lists it at
# done: null and that is what would otherwise let a backlog run write it again.
_WITHDRAWN = {
    'backpackers-com-hostels',
}

REMOVED = _TRADEMARK_REMOVED | _WITHDRAWN
_before = len(posts) + len(pages)
posts[:] = [_p for _p in posts if _p['slug'] not in REMOVED]
pages[:] = [_p for _p in pages if _p['slug'] not in REMOVED]
_gone = _before - (len(posts) + len(pages))
print(f'removed {_gone} page(s) suppressed by name: {", ".join(sorted(REMOVED))}')

# Reversible noindex list. One slug per line. Pages stay published; they are
# marked noindex,follow and left out of sitemap.xml. See src/NOINDEX_SLUGS.
NOINDEX_SLUGS = set()
_noindex_path = os.path.join(HERE, 'NOINDEX_SLUGS')
if os.path.isfile(_noindex_path):
    for _line in open(_noindex_path, encoding='utf-8'):
        _s = _line.strip()
        if _s and not _s.startswith('#'):
            NOINDEX_SLUGS.add(_s)
# Allowlisted earners must stay indexable even if a later edit adds them here.
_NOINDEX_NEVER = {
    'uk-personal-loan-calculator',
    'aldermore-savings-account',
    'cynergy-bank-savings-account',
    'national-rail-train-tickets',
}
NOINDEX_SLUGS -= _NOINDEX_NEVER
NOINDEX_SLUGS -= REMOVED
print(f'noindex {len(NOINDEX_SLUGS)} slug(s) from NOINDEX_SLUGS')

# top-level category icons live inside the /compare-uk-*-deals/ pages (first 150x150 image)
DEALS_MAP = {'compare-uk-insurance-deals': 'insurance', 'compare-uk-money-deals': 'money',
             'compare-uk-travel-deals': 'travel', 'compare-uk-mobile-deals': 'mobile-phones',
             'compare-uk-utility-deals': 'utilities', 'compare-uk-motoring-deals': 'motoring',
             'compare-uk-shopping-deals': 'shopping'}
for _p in pages + posts:
    _c = DEALS_MAP.get(_p['slug'])
    if not _c: continue
    _m = re.search(r'(?:src|data-src)="([^"]*wp-content/uploads/[^"]*-150x150\.[a-z]+)"', _p['content'])
    if _m:
        caticon[_c] = relpath(_m.group(1))

# prefer the full-size original over WordPress crop suffixes (sharper on retina)
def _full(u):
    return re.sub(r'-\d+x\d+(\.\w+)$', r'\1', u) if u else u
_att_set = {relpath(u) for u in atts.values()}
for _k, _v in list(caticon.items()):
    _f = _full(_v)
    if _f in _att_set: caticon[_k] = _f

# The same trade mark notice covers the brand wherever it appears, not only on the
# four pages. The original WordPress copy carries a "you can also compare X, Y and
# Lloyds Bank" paragraph on seven sibling pages, and image titles for logo files
# that have been deleted from the repository. Scrub both out of the source content
# before anything is rendered, rather than editing src/wxr/ - that stays the
# pristine export, and a scrub here is visible and survives a re-import.
# Remove the link/image first - the brand sits inside an <a> in the source, so a
# plain-text replacement never matches - then repair the punctuation the removal
# leaves behind, or the page ships "offerings from Santander , Nationwide , and ."
_LL_LINK = re.compile(r'<a[^>]*href="[^"]*lloyds[^"]*"[^>]*>.*?</a>', re.I | re.S)
_LL_IMG  = re.compile(r'<img[^>]*lloyds[^>]*>', re.I)
_LL_WORD = re.compile(r'\bLloyds(?:\s+Bank)?\b', re.I)
_LL_EMPTY = re.compile(r'<(code|strong|em|b|i|span)>\s*</\1>', re.I)
_LL_TIDY = [
    # "A , B , C , and ."  ->  "A , B and C."   (put the conjunction back)
    (re.compile(r',\s*([^,]{1,160}?)\s*,\s*and\s*\.'), r' and \1.'),
    (re.compile(r'(?:\s*,)+\s*and\s*\.'), '.'),
    (re.compile(r',(?:\s*,)+'), ','),
    (re.compile(r'\b(from|like|including)\s*,\s*'), r'\1 '),
    (re.compile(r'\b(from|like|including)\s+and\s+'), r'\1 '),
    (re.compile(r'\s*,\s*\.'), '.'),
    # Horizontal whitespace only. \s{2,} here would swallow the blank lines the
    # WordPress copy uses to separate its paragraphs, rewriting every line of
    # every page that mentions the brand and burying the real edit in churn.
    (re.compile(r'[^\S\n]{2,}'), ' '),
    (re.compile(r'[^\S\n]+\n'), '\n'),
]

def _scrub_lloyds(t):
    if not t or 'loyds' not in t.lower(): return t
    t = _LL_LINK.sub('', t)
    t = _LL_IMG.sub('', t)
    t = _LL_WORD.sub('', t)                 # any bare mention left in the copy
    t = _LL_EMPTY.sub('', t)                # <code></code> the link left behind
    for rx, rep in _LL_TIDY: t = rx.sub(rep, t)
    return t

_ll_hits = 0
for _p in posts + pages:
    for _f in ('content', 'excerpt', 'title'):
        _v = _p.get(_f)
        if isinstance(_v, str) and 'loyds' in _v:
            _p[_f] = _scrub_lloyds(_v)
            _ll_hits += 1
if _ll_hits:
    print(f'scrub   brand removed from {_ll_hits} source field(s) on sibling pages')

# ---- affiliate link overrides -------------------------------------------
# Paste your network deeplinks into the 'your_affiliate_url' column of
# site/affiliate-links.csv, rerun this build, and every CTA switches over.
AFF = {}
_affcsv = os.path.join(HERE, 'affiliate-links.csv')
if os.path.isfile(_affcsv):
    import csv as _csv
    with open(_affcsv, encoding='utf-8') as _fh:
        for _r in _csv.DictReader(_fh):
            _u = (_r.get('your_affiliate_url') or '').strip()
            if _u: AFF[_r['slug']] = _u
    print(f'affil   {len(AFF)} affiliate overrides loaded from affiliate-links.csv')


# ---- rewritten content drop-in -----------------------------------------
# Any JSON in pkg/rewritten/*.json replaces the original copy for those slugs.
# Structure per page: slug,title,meta_title,meta_description,intro,sections,
# key_facts,pros,cons,verdict,faqs,checked
#
# AUTO.JSON LOADS LAST, AND THAT IS NOT COSMETIC.
# Later files overwrite earlier ones, and auto.json is the ONLY file the
# publishing Action writes to - every scheduled rewrite ends up there. Under a
# plain sorted() it landed third of eight, so any slug that also appears in a
# later file (savings.json, travel-insurance.json, pages.json) had its finished
# rewrite silently replaced by the older hand-made copy at build time. The work
# was correct in D1, correct in auto.json, and absent from the site.
# Found 7 October 2026 on aldermore-savings-account and saga-travel-insurance-review,
# with 17 slugs exposed - including the savings and ISA pages, which earn more
# answer-engine citations than anything else here. Putting auto.json last fixes
# every slug at once and needs no decision about which copy is better: the
# publisher's copy is always the newer one.
REWRITTEN = {}
_rwdir = os.path.join(HERE, 'rewritten')
if os.path.isdir(_rwdir):
    _rwfiles = sorted(_f for _f in os.listdir(_rwdir) if _f.endswith('.json'))
    _rwfiles.sort(key=lambda _f: _f == 'auto.json')
    _shadowed = {}
    for _f in _rwfiles:
        for _pg in json.load(open(os.path.join(_rwdir, _f), encoding='utf-8')):
            if _pg['slug'] in REWRITTEN: _shadowed.setdefault(_pg['slug'], []).append(_f)
            REWRITTEN[_pg['slug']] = _pg
    if REWRITTEN: print(f'rewrite {len(REWRITTEN)} pages have rewritten content')
    # Name the duplicates rather than resolving them quietly. A slug in two files
    # is a maintenance trap even when the right copy now wins.
    for _s, _fs in sorted(_shadowed.items()):
        print(f'rewrite DUPLICATE {_s}: also in {", ".join(_fs)} (newest copy used)')

# A rewritten page was genuinely rewritten - so its modified date is the day it was
# checked, not whatever WordPress last recorded. Without this the sitemap told Google
# that admiral-van-insurance-review had not changed since 2025-10-10, when it had been
# researched and rewritten from scratch that morning. Google uses lastmod to decide
# what to recrawl, so this was actively working against the rewrite programme.
#
# Pages that have NOT been rewritten keep their real WordPress dates. Those genuinely
# have not changed, and inflating them would be the kind of false freshness signal
# crawlers learn to ignore.
_MONTHS = {m: i for i, m in enumerate(
    ['January', 'February', 'March', 'April', 'May', 'June', 'July',
     'August', 'September', 'October', 'November', 'December'], 1)}

def _checked_to_iso(text):
    """'16 August 2026' -> '2026-08-16'. Returns '' if it cannot be read."""
    try:
        d, m, y = (text or '').strip().split()
        return f'{int(y):04d}-{_MONTHS[m]:02d}-{int(d):02d}'
    except Exception:
        return ''

# ---- pages that exist only as rewritten content --------------------------
# Everything above this point comes out of the WordPress export, and REWRITTEN
# only ever REPLACES the copy for a slug the export already has. A page about a
# provider the old site never covered has no export record to replace, so one
# has to be made for it here.
#
# Set "new_page": true in the rewritten JSON and supply what WordPress would
# have: cats, logo, offer_url, btn and date. Everything else the page needs is
# already in the rewritten structure.
#
# Two things are checked rather than assumed, because both fail silently:
# a slug that collides with an existing page would quietly shadow it, and a
# category nicename that does not exist would put the page in a hub that is
# never built, so it would vanish from the site with no error.
_existing_slugs = {_p['slug'] for _p in posts + pages}
_new = 0
for _slug, _pg in sorted(REWRITTEN.items()):
    if not _pg.get('new_page'): continue
    if _slug in _existing_slugs:
        raise SystemExit(f'ERROR   new_page "{_slug}" collides with a page from the '
                         f'WordPress export. Pick a different slug or drop new_page.')
    _bad = [c[0] for c in _pg.get('cats', []) if c[0] not in catparent]
    if _bad:
        raise SystemExit(f'ERROR   new_page "{_slug}" is filed under categories that do '
                         f'not exist: {", ".join(_bad)}')
    _d = (_pg.get('date') or _checked_to_iso(_pg.get('checked', ''))
          or datetime.now().strftime('%Y-%m-%d'))
    # A rewritten page carries two names and they are not interchangeable. The
    # <h1> wants the editorial headline; the logo's alt text, the breadcrumb,
    # the hub table link, the sibling grid caption and the CTA all want a short
    # brand name. On a WordPress page those are the rewritten title and the
    # original post title respectively. A new_page has no post title to fall
    # back on, so it supplies one here as "short_title", and without it the
    # headline ends up read aloud in place of a brand name.
    posts.append(dict(
        title=_pg.get('short_title') or _pg.get('title', _slug),
        slug=_slug, type='post',
        date=_d, modified=_d, content='', excerpt='',
        seo_title=_pg.get('meta_title', ''), seo_desc=_pg.get('meta_description', ''),
        focuskw='', logo=_pg.get('logo', ''),
        offer_url=_pg.get('offer_url', ''), btn=_pg.get('btn', 'Get Quotes'),
        cats=[tuple(c) for c in _pg.get('cats', [])], status='publish',
    ))
    _existing_slugs.add(_slug)
    _new += 1
if _new:
    print(f'new     {_new} page(s) with no WordPress source, built from rewritten content')

# The affiliate overrides are applied HERE, not where AFF is loaded, because the
# new_page entries above are appended to posts after that point. Applied any
# earlier, a deeplink pasted into affiliate-links.csv against a page with no
# WordPress source was read, stored in AFF, and then never reached the page,
# because the page did not exist yet when the loop ran. The CSV is meant to be
# the one place a CTA changes, so it has to see every page.
for _p in posts:
    if _p['slug'] in AFF:
        _p['offer_url'] = AFF[_p['slug']]

_restamped = 0
for _p in posts + pages:
    _rw = REWRITTEN.get(_p['slug'])
    if not _rw:
        continue
    _iso = _checked_to_iso(_rw.get('checked', ''))
    if _iso and _iso > _p['modified']:
        _p['modified'] = _iso
        _restamped += 1
if _restamped:
    print(f'dates   {_restamped} rewritten pages restamped to their checked date')

# The checked date records when facts were verified, not every editorial update.
# Track substantive rewritten content separately, leaving metadata-only and
# template-only changes on their previous dates. The publisher commits this state
# with the generated site; preview builds only read it.
import hashlib
from zoneinfo import ZoneInfo

_dates_path = os.path.join(HERE, 'content-dates.json')
with open(_dates_path, encoding='utf-8') as _fh:
    _previous_dates = json.load(_fh)
_content_dates = {}
_today = datetime.now(ZoneInfo('Europe/London')).date().isoformat()
_content_fields = ('title', 'intro', 'sections', 'key_facts', 'pros', 'cons',
                   'verdict', 'faqs', 'headline')
for _s, _rw in sorted(REWRITTEN.items()):
    _content = {k: _rw.get(k) for k in _content_fields}
    _digest = hashlib.sha256(json.dumps(
        _content, sort_keys=True, ensure_ascii=False, separators=(',', ':')
    ).encode('utf-8')).hexdigest()
    _previous = _previous_dates.get(_s)
    # The 2027 rollover changed only these two headline years. Keep their
    # existing content dates unless any other substantive content changes.
    _rollover_titles = {
        'audi-new-cars': (
            'Audi New Cars Review 2027: Prices, Tax and Warranty Limits',
            'Audi New Cars Review 2026: Prices, Tax and Warranty Limits'),
        'mercedes-benz-new-cars': (
            'Mercedes-Benz New Cars Review: What the Range Costs in 2027',
            'Mercedes-Benz New Cars Review: What the Range Costs in 2026'),
    }
    _rollover_match = False
    if (_previous and _previous.get('hash') != _digest and _s in _rollover_titles
            and _content['title'] == _rollover_titles[_s][0]):
        _prior_content = dict(_content, title=_rollover_titles[_s][1])
        _prior_digest = hashlib.sha256(json.dumps(
            _prior_content, sort_keys=True, ensure_ascii=False, separators=(',', ':')
        ).encode('utf-8')).hexdigest()
        _rollover_match = _previous.get('hash') == _prior_digest
    if _previous and (_previous.get('hash') == _digest or _rollover_match):
        _content_dates[_s] = _previous
    else:
        _content_dates[_s] = {'hash': _digest, 'modified': _today}

for _p in posts + pages:
    _entry = _content_dates.get(_p['slug'])
    if _entry and _entry['modified'] > (_p['modified'] or ''):
        _p['modified'] = _entry['modified']

print(f'parsed  {len(posts)} posts  {len(pages)} pages  {len(atts)} attachments  {len(catparent)} categories')
print(f'icons   {len(caticon)} category icons ({sum(1 for k in TOP_EARLY if k in caticon)}/7 top-level)')

# ---------------------------------------------------------------- clean content
SHORTCODE = re.compile(r'\[/?[a-zA-Z0-9_\- ]+(?:[^\]]*)\]')
LAZY_STUB = re.compile(r'(blank\.gif|noimage_\d+_\d+\.png|data:image/gif;base64)', re.I)

def promote_lazy(h):
    """Rehub/Elementor lazy-load puts blank.gif in src and the real file in data-src.
    Promote the real file BEFORE we strip data-* attributes, then drop any stub left over."""
    def fix(m):
        tag = m.group(0)
        real = None
        for attr in ('data-src', 'data-lazy-src', 'data-original', 'data-lazy'):
            mm = re.search(rf'{attr}="([^"]+)"', tag)
            if mm and not LAZY_STUB.search(mm.group(1)):
                real = mm.group(1); break
        if real:
            tag = re.sub(r'src="[^"]*"', f'src="{real}"', tag, count=1)
            if 'src="' not in tag:
                tag = tag.replace('<img', f'<img src="{real}"', 1)
        srcset = re.search(r'data-srcset="([^"]+)"', tag)
        if srcset:
            tag = re.sub(r'srcset="[^"]*"', '', tag)
            tag = tag.replace('<img', f'<img srcset="{srcset.group(1)}"', 1)
        return tag
    h = re.sub(r'<img\b[^>]*>', fix, h)
    # anything still pointing at a stub has no real image behind it — remove the tag
    h = re.sub(r'<img\b[^>]*>', lambda m: '' if LAZY_STUB.search(m.group(0)) else m.group(0), h)
    return h

TP = re.compile(r'trustpilot', re.I)

def strip_trustpilot(h):
    """The site owner does not want Trustpilot referenced anywhere. Remove it
    surgically: whole list items / table rows that mention it, individual
    sentences inside paragraphs, and any link to trustpilot.com."""
    if not h or not TP.search(h): return h
    # whole <li> or <tr> blocks that mention it
    for tag in ('li', 'tr'):
        h = re.sub(rf'<{tag}\b[^>]*>(?:(?!</{tag}>).)*?trustpilot(?:(?!</{tag}>).)*?</{tag}>',
                   '', h, flags=re.S | re.I)
    # unwrap or drop links to trustpilot
    h = re.sub(r'<a\b[^>]*trustpilot[^>]*>(.*?)</a>', r'\1', h, flags=re.S | re.I)
    # sentence-level removal inside text blocks
    def clean_block(m):
        inner = m.group(2)
        if not TP.search(inner): return m.group(0)
        parts = re.split(r'(?<=[.!?])\s+', inner)
        kept = [p for p in parts if not TP.search(p)]
        out = ' '.join(kept).strip()
        return '' if not out else f'{m.group(1)}{out}{m.group(3)}'
    h = re.sub(r'(<p\b[^>]*>)(.*?)(</p>)', clean_block, h, flags=re.S | re.I)
    h = re.sub(r'(<h[1-6]\b[^>]*>)(.*?)(</h[1-6]>)', clean_block, h, flags=re.S | re.I)
    # any stray leftover text node
    h = re.sub(r'[^<>.!?]*trustpilot[^<>.!?]*[.!?]?', '', h, flags=re.I)
    h = re.sub(r'<(p|li|td)\b[^>]*>\s*</\1>', '', h, flags=re.I)
    h = re.sub(r'\s{2,}', ' ', h)
    return h

DEMO_HOSTS = re.compile(r'(reviewit\.wpsoul\.net|wpsoul\.com|demo\.|placeholder)', re.I)
# Affiliate networks serve their banner creative from their own servers on purpose:
# that is how impressions are tracked. These must stay external.
AFFILIATE_CREATIVE = re.compile(
    r'(awin1\.com|zenaps\.com|tradetracker\.net|prf\.hn|pjtra\.com|lduhtrp\.net|'
    r'anrdoezrs\.net|dpbolvw\.net|jdoqocy\.com|tkqlhce\.com|kqzyfj\.com|ftjcfx\.com|'
    r'omgt\d?\.com|affiliatefuture\.com|webgains\.com|ikhnaie\.link|shareasale\.com|'
    r'impact-ad|sjv\.io|pxf\.io)', re.I)

def strip_demo_and_size(h):
    """Rehub demo images point at the theme author's server. Remove them.
    Inline SVG icons have no size limit and blow up to container width. Cap them."""
    def keep(m):
        tag = m.group(0)
        if DEMO_HOSTS.search(tag): return ''            # theme-demo junk
        src = re.search(r'src="(https?://[^"]+)"', tag)
        if src and 'compare100.com' not in src.group(1):
            if AFFILIATE_CREATIVE.search(src.group(1)):
                return tag                              # affiliate banner: must stay external
            return ''                                   # any other third-party image: drop
        return tag
    h = re.sub(r'<img\b[^>]*>', keep, h)
    def svg(m):
        tag = m.group(0)
        if 'width=' not in tag:
            tag = tag.replace('<svg', '<svg width="48" height="48"', 1)
        return tag.replace('<svg', '<svg class="cicon-svg"', 1)
    h = re.sub(r'<svg\b[^>]*>', svg, h)
    return h

def absolutise(h):
    """Every asset must be root-relative so it is served by the NEW host, never the old VPS."""
    h = re.sub(r'(src|srcset|href)="https?://(?:www\.)?compare100\.(?:com|co\.uk)', r'\1="', h)
    return h

def normalise_headings(h):
    """Rebuild the imported body's heading outline so it starts at h2 and never
    skips a level.

    Elementor picked heading tags for their size, not their meaning, so pages open
    with an <h3> under the page <h1>, or jump h2 -> h4. A skipped level tells a
    crawler and a screen reader that a section is missing. Two passes:

    1. A heading longer than 90 characters is a paragraph somebody made bold.
       Demote it, or it both breaks the outline and dilutes what the page is about.
    2. Re-level whatever is left. A stack of the original depths maps them onto a
       contiguous h2, h3, h4... outline, so relative nesting is preserved even
       though the absolute numbers change.
    """
    def unhead(m):
        text = html.unescape(re.sub(r'<[^>]+>', '', m.group(2))).strip()
        if len(text) > 90:
            return f'<p><strong>{m.group(2).strip()}</strong></p>'
        return m.group(0)
    h = re.sub(r'<h([2-6])[^>]*>(.*?)</h\1>', unhead, h, flags=re.S)

    stack = []
    def relevel(m):
        lvl, inner = int(m.group(1)), m.group(2)
        while stack and stack[-1] >= lvl:
            stack.pop()
        stack.append(lvl)
        return f'<h{min(6, len(stack) + 1)}>{inner}</h{min(6, len(stack) + 1)}>'
    return re.sub(r'<h([2-6])[^>]*>(.*?)</h\1>', relevel, h, flags=re.S)

def clean(h):
    if not h: return ''
    h = re.sub(r'<!--.*?-->', '', h, flags=re.S)          # WP block + Elementor comments
    h = SHORTCODE.sub('', h)
    h = re.sub(r'<(script|style|iframe|noscript)\b.*?</\1>', '', h, flags=re.S | re.I)
    h = promote_lazy(h)                                    # BEFORE data-* is stripped
    h = strip_demo_and_size(h)                             # kill theme-demo images, cap SVGs
    h = strip_trustpilot(h)                                # owner: never mention Trustpilot
    h = absolutise(h)
    h = re.sub(r'\son\w+="[^"]*"', '', h)                  # inline handlers
    h = re.sub(r'\s(class|id|style|data-[\w-]+)="[^"]*"', '', h)   # theme cruft
    h = re.sub(r'<img\b(?![^>]*\bloading=)', '<img loading="lazy" ', h)  # native lazy, no JS
    # An affiliate creative with no alt is an unlabelled advert to a screen reader
    # and an unlabelled image to Google. Mark it as advertising rather than guess.
    h = re.sub(r'<img\b(?![^>]*\balt=)', '<img alt="Advertisement" ', h)
    # The imported body sometimes carries its own <h1>, which collides with the
    # page heading. Two h1s on a page tells a crawler neither is the subject.
    h = re.sub(r'<(/?)h1\b', r'<\1h2', h)
    h = normalise_headings(h)
    h = re.sub(r'<p>\s*</p>', '', h)
    h = re.sub(r'\n{3,}', '\n\n', h)
    return h.strip()

def paragraphs(h):
    """Return list of block-level HTML chunks, converting bare text to <p>."""
    h = clean(h)
    if not h: return []
    if '<p' not in h and '<h' not in h and '<ul' not in h:
        return [f'<p>{p.strip()}</p>' for p in h.split('\n\n') if p.strip()]
    return [h]

def words(h):
    return len(re.sub(r'<[^>]+>', ' ', clean(h)).split())

# ---------------------------------------------------------------- link rewriting
# LINKFIX: content still links to old category slugs. Send internal links straight
# to the final destination rather than bouncing through a 301.
LINKMAP = {}
_rd = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pkg', '_redirects')
if os.path.isfile(_rd):
    for _l in open(_rd, encoding='utf-8'):
        _p = _l.split()
        if len(_p) >= 2: LINKMAP[_p[0].rstrip('/') + '/'] = _p[1]

def fix_links(h, self_slug=''):
    def sub(m):
        url = m.group(1)
        if 'compare100.com' in url or 'compare100.co.uk' in url or url.startswith('/'):
            r = (relpath(url) or '/').replace('&amp;authuser=1', '').replace('&authuser=1', '')
            key = r.split('#')[0].split('?')[0]
            if not key.endswith('/'): key += '/'
            if key in LINKMAP: r = LINKMAP[key]
            return f'href="{r}"'
        return (f'href="{url}" rel="sponsored nofollow noopener" target="_blank"'
                f' data-partner="{esc(self_slug)}"')
    return re.sub(r'href="([^"]+)"', sub, h)

# ---------------------------------------------------------------- taxonomy
# The seven /compare-uk-*-deals/ pages are no longer rendered from their old
# WordPress content — the generated section hub is written to those addresses
# instead, so the URL keeps its 16 months of search history and gains a page
# that actually lists every child category. Rendering both would race, and
# whichever ran last would win.
SECTION_PAGES = set(DEALS_MAP)

DROP_PAGES = {'shop', 'my-account', 'cart', 'checkout', 'wishlist', 'comparison'}
TOP = ['insurance', 'money', 'travel', 'mobile-phones', 'utilities', 'motoring', 'shopping']
# The seven section hubs live at their original WordPress addresses. Google has
# 16 months of history on these; the /category/{x}/ equivalents had none, and are
# now 301s onto these. Changing this map without adding the matching redirects
# would strand every section page.
SECTION_URL = {
    'insurance':     '/compare-uk-insurance-deals/',
    'money':         '/compare-uk-money-deals/',
    'travel':        '/compare-uk-travel-deals/',
    'mobile-phones': '/compare-uk-mobile-deals/',
    'utilities':     '/compare-uk-utility-deals/',
    'motoring':      '/compare-uk-motoring-deals/',
    'shopping':      '/compare-uk-shopping-deals/',
}
def section_url(s):
    return SECTION_URL.get(s, f'/category/{s}/')

NAVNAME = {'insurance': 'Insurance', 'money': 'Money', 'travel': 'Travel',
           'mobile-phones': 'Mobiles', 'utilities': 'Utilities',
           'motoring': 'Motoring', 'shopping': 'Shopping'}
children = defaultdict(list)
for s, p in catparent.items():
    if p in TOP: children[p].append(s)
for k in children: children[k].sort(key=lambda s: catname.get(s, s))

def cat_icon(slug, size=54, eager=False):
    """A category icon, drawn as a CSS background rather than an <img>.

    These icons are decorative: every one sits inside a link or heading that
    already carries the same words - the insurance icon is next to the word
    "Insurance". The correct markup for that is an <img> with alt="", which tells
    a screen reader to skip the picture so the label is announced once instead of
    twice. Bing's site scanner does not make that distinction: it counts alt=""
    as a missing alt and reported 13 URLs on 1 October 2026.

    Filling the alt in would have silenced Bing by making the page worse for
    anyone using a screen reader. Painting the icon as a background image instead
    settles it honestly - there is no <img> element to audit, the markup still
    carries no duplicate text, and nothing changes on screen.

    Two things depend on this and must not be broken:
      - the size has to stay inline. a.sidecat used to resize these in CSS, which
        an inline style would now beat, so the call sites pass 22 directly.
      - the image manifest at the end of this file reads url(...) as well as
        src="...", or these 69 files would look unreferenced and be reported as
        missing on every build.
    """
    u = caticon.get(slug, '')
    if not u: return ''
    # eager is kept for call-site compatibility. A background image cannot carry
    # fetchpriority, and these are 2-4 KB each, so it no longer changes anything.
    # Quoted, with the two characters CSS would otherwise choke on escaped. No
    # current filename needs it; one uploaded as "Men's Fashion Icon.webp" would.
    _u = u.replace('\\', '\\\\').replace("'", "\\'")
    return (f"<span class=\"cicon\" style=\"background-image:url('{_u}');"
            f'width:{size}px;height:{size}px"></span>')

def cat_url(slug):
    p = catparent.get(slug, '')
    return f'/category/{p}/{slug}/' if p else f'/category/{slug}/'

bycat = defaultdict(list)
for p in posts:
    if p.get('status') != 'publish': continue   # private/draft never appear in listings
    for slug, name in p['cats']:
        bycat[slug].append(p)
for k in bycat:
    bycat[k].sort(key=lambda x: x['title'])

# ---- extra categories stay invisible until they have pages -----------------
# EXTRA_CATS near the top declares a category the WordPress export never had, so
# that new_page entries have somewhere to sit. Declaring one before its pages
# existed used to put an empty hub on the site - "Compare 0 appliances providers
# side by side" - and that URL into the sitemap, because the child-hub loop
# builds a hub for every child category whether or not anything is filed under
# it. An empty extra category is therefore removed here, once bycat is known:
# the section hub, the sidebar, the breadcrumbs and the sitemap then behave
# exactly as if it had never been declared. Categories that came from the export
# are deliberately left alone, so that a WordPress category which lost its pages
# by mistake still shows up as an empty hub rather than disappearing silently.
_empty_extra = sorted(c for c in EXTRA_CATS if not bycat.get(c))
for _c in _empty_extra:
    children[catparent[_c]].remove(_c)
    del catparent[_c], catname[_c]
    caticon.pop(_c, None)
if _empty_extra:
    print(f'extracat {len(_empty_extra)} declared but still empty, so left off the '
          f'site entirely: ' + ', '.join(_empty_extra))

def primary_cat(p):
    for slug, name in p['cats']:
        if catparent.get(slug) in TOP: return slug
    return p['cats'][0][0] if p['cats'] else ''

# ---------------------------------------------------------------- templates
CSS = """*{box-sizing:border-box;margin:0;padding:0}
:root{--ink:#16202c;--mut:#5b6875;--line:#e4e8ed;--brand:#1d4ed8;--bg:#f6f8fa}
body{font:16px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:var(--ink);background:#fff}
a{color:var(--brand)}
.wrap{max-width:1120px;margin:0 auto;padding:0 20px}
header.top{background:#fff;border-bottom:1px solid var(--line)}
.top .wrap{display:flex;align-items:center;justify-content:space-between;padding:16px 20px}
.logo{display:inline-block;line-height:0}
.logo img{width:225px;height:41px;object-fit:contain;display:block}
nav.main{background:#1f2733}
nav.main ul{display:flex;flex-wrap:wrap;list-style:none;max-width:1120px;margin:0 auto;padding:0 12px}
nav.main a{display:block;padding:13px 16px;color:#e8edf3;text-decoration:none;font-size:14.5px;font-weight:600}
nav.main a:hover{background:#2c3644}
.crumb{font-size:13px;color:var(--mut);padding:16px 0}
.crumb a{color:var(--mut)}
.layout{display:grid;grid-template-columns:1fr 300px;gap:34px;padding:8px 0 48px}
@media(max-width:900px){.layout{grid-template-columns:1fr}}
h1{font-size:31px;line-height:1.25;margin:6px 0 14px;letter-spacing:-.4px}
h2{font-size:22px;margin:30px 0 12px}
h3{font-size:18px;margin:22px 0 10px}
article p{margin:0 0 15px}
article ul,article ol{margin:0 0 16px 22px}
article li{margin:6px 0}
.meta{font-size:13px;color:var(--mut);border-bottom:1px solid var(--line);padding-bottom:14px;margin-bottom:22px}
.offer{border:1px solid var(--line);border-radius:10px;padding:20px;text-align:center;background:#fff;box-shadow:0 1px 3px rgba(20,30,45,.06)}
.offer img{width:180px;height:180px;object-fit:contain;margin:0 auto 14px;display:block;background:#fff}
.btn{display:inline-block;background:var(--brand);color:#fff;text-decoration:none;font-weight:700;padding:12px 24px;border-radius:7px;font-size:15px}
.btn:hover{background:#1739a8}
.card{display:flex;gap:20px;align-items:center;border:1px solid var(--line);border-radius:10px;padding:18px;margin-bottom:14px;background:#fff}
.card .thumb{flex:0 0 132px;text-align:center}
.card .thumb img{width:120px;height:120px;object-fit:contain;background:#fff;display:block;margin:0 auto}
.card h3{margin:0 0 6px;font-size:17px}
.card h3 a{text-decoration:none}
.card p{font-size:14.5px;color:var(--mut);margin:0}
.card .go{flex:0 0 auto}
@media(max-width:640px){.card{flex-direction:column;text-align:center}}
aside h4{font-size:15px;margin:0 0 10px;text-transform:uppercase;letter-spacing:.4px;color:var(--mut)}
aside ul{list-style:none;border:1px solid var(--line);border-radius:10px;overflow:hidden}
aside li a{display:block;padding:11px 15px;border-bottom:1px solid var(--line);text-decoration:none;font-size:14.5px;color:var(--ink)}
aside li:last-child a{border-bottom:0}
aside li a:hover{background:var(--bg)}
.related{border-top:1px solid var(--line);margin-top:36px;padding-top:24px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:16px}
.grid a{display:block;border:1px solid var(--line);border-radius:9px;padding:14px;text-decoration:none;color:var(--ink);font-size:14px;font-weight:600}
.grid a:hover{border-color:var(--brand)}
.grid img{width:100%;height:88px;object-fit:contain;background:#fff;margin-bottom:9px;display:block}
.disc{background:#fff8e6;border:1px solid #f2dfae;border-radius:8px;padding:12px 15px;font-size:13.5px;color:#6a5628;margin:0 0 22px}
.note{background:#f2f7ff;border:1px solid #cfe1fb;border-left:4px solid var(--brand);border-radius:8px;padding:16px 20px;margin:0 0 26px}
.note h2{font-size:19px;margin:0 0 10px;padding:0;border:0}
.note p{margin:0 0 11px}
.note ul{margin:0 0 11px 20px}
.note p:last-child{margin:0}
.notesrc{font-size:13px;color:#5b6875}
.email{background:#f2f7ff;border:1px solid #cfe1fb;border-radius:8px;padding:18px 20px;margin:0 0 24px;text-align:center}
.email a{font-size:22px;font-weight:700;color:var(--brand);text-decoration:none;word-break:break-word}
.email a:hover{text-decoration:underline}
footer{background:#1f2733;color:#b9c3ce;margin-top:40px;padding:34px 0;font-size:14px}
footer a{color:#dde4ec;text-decoration:none;margin-right:18px}
.facts{width:100%;border-collapse:collapse;margin:6px 0 24px;font-size:15px}
.facts th,.facts td{border:1px solid var(--line);padding:10px 13px;text-align:left;vertical-align:top}
.facts th{background:var(--bg);width:38%;font-weight:600}
.pc{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin:8px 0 26px}
@media(max-width:640px){.pc{grid-template-columns:1fr}}
.pc>div{border:1px solid var(--line);border-radius:10px;padding:16px 18px}
.pc h3{margin:0 0 10px;font-size:16px}
.pc ul{margin:0 0 0 18px}
.pc li{margin:7px 0;font-size:14.7px}
.pros{background:#f2fbf5;border-color:#cfe9d8!important}
.cons{background:#fdf5f5;border-color:#f0d8d8!important}
.verdict{border-left:4px solid var(--brand);background:var(--bg);padding:16px 20px;border-radius:0 8px 8px 0;margin:8px 0 26px}
.verdict h3{margin:0 0 8px;font-size:17px}
.faq{border-top:1px solid var(--line);margin-top:30px;padding-top:20px}
.faq details{border:1px solid var(--line);border-radius:8px;padding:13px 16px;margin-bottom:10px}
.faq summary{font-weight:650;cursor:pointer;font-size:15.5px}
.faq p{margin:10px 0 0;font-size:15px}
.checked{font-size:13px;color:var(--mut);margin-top:26px;padding-top:14px;border-top:1px solid var(--line)}
.cmp{width:100%;border-collapse:collapse;margin:8px 0 26px;font-size:15px}
.cmp th{background:var(--bg);border:1px solid var(--line);padding:9px 12px;text-align:left;font-size:13px;text-transform:uppercase;letter-spacing:.4px;color:var(--mut)}
.cmp td{border:1px solid var(--line);padding:12px;vertical-align:middle}
.cmp td.tl{width:88px;text-align:center}
.cmp td.tl img{width:72px;height:72px;object-fit:contain;background:#fff}
.cmp td.tc{width:150px;text-align:center}
.cmp a{text-decoration:none}
.tsub{font-size:13.5px;color:var(--mut);margin-top:4px;line-height:1.45}
.cmp td.tfig{width:200px;font-size:14px;line-height:1.4}
.cmp td.tfig strong{display:block;font-size:16px;color:#111827}
.tflab{display:block;font-size:11.5px;text-transform:uppercase;letter-spacing:.3px;color:var(--mut);margin-top:2px}
.tfck{display:block;font-size:11.5px;color:var(--mut);margin-top:4px}
.tnote{font-size:13.5px;color:var(--mut);margin:0 0 10px}
.hub-intro p{margin:0 0 12px}
.guide{margin:28px 0 0}
.guide h2{font-size:21px;margin:26px 0 10px}
.guide p,.guide li{line-height:1.65}
.guide ul{margin:0 0 14px 20px}
.faq{border:1px solid var(--line);border-radius:8px;padding:12px 15px;margin:0 0 9px;background:#fff}
.faq summary{font-weight:700;cursor:pointer}
.faq[open] summary{margin-bottom:8px}
.faq p{margin:0}
.tmore{display:inline-block;margin-top:7px;font-size:13px;font-weight:600;color:var(--brand)}
.tbtn{display:inline-block;background:var(--brand);color:#fff;font-weight:700;padding:9px 16px;border-radius:6px;font-size:14px;white-space:nowrap}
.tbtn:hover{background:#1739a8}
@media(max-width:640px){.cmp td.tl{width:60px}.cmp td.tl img{width:52px;height:52px}.cmp td.tc{width:110px}.tbtn{padding:8px 11px;font-size:13px}}
.altbox{margin:14px 0 22px;padding:14px 16px;border:1px solid #e4e8ed;border-left:4px solid var(--brand);border-radius:10px;background:#f8fafc}.alth{font-size:18px;margin:0 0 6px;line-height:1.3}.altbox .tnote{margin:0 0 10px;font-size:13.5px}.altbox .cmp{margin:0}@media(max-width:640px){.altbox{padding:12px 12px}.alth{font-size:16.5px}}
article img{max-width:100%;height:auto}
article img:not([width]){max-width:200px}
article svg,.cicon-svg{max-width:56px!important;max-height:56px!important;width:auto;height:auto;display:inline-block;vertical-align:middle}
article form{display:flex;gap:8px;max-width:480px;margin:0 0 26px}
article input[type=text],article input[type=search]{flex:1;padding:12px 15px;border:1px solid var(--line);border-radius:8px;font-size:15.5px;font-family:inherit;min-width:0}
article input[type=submit],article button[type=submit]{background:var(--brand);color:#fff;border:0;padding:12px 22px;border-radius:8px;font-weight:700;font-size:15px;cursor:pointer;white-space:nowrap}
article input[type=hidden]{display:none}
article table{max-width:100%;overflow-x:auto;display:block}
article iframe,article video{max-width:100%}
@media(max-width:640px){
  h1{font-size:25px}
  h2{font-size:20px}
  .wrap{padding:0 14px}
  article form{flex-direction:column}
  article input[type=submit]{width:100%}
  nav.main a{padding:11px 12px;font-size:14px}
  .cmp thead{display:none}
  .cmp,.cmp tbody,.cmp tr,.cmp td{display:block;width:100%}
  .cmp tr{border:1px solid var(--line);border-radius:10px;margin-bottom:12px;padding:12px}
  .cmp td{border:0;padding:6px 0;text-align:left}
  .cmp td.tl,.cmp td.tc{text-align:center}
  .cmp td.tfig{width:auto;border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:8px 0;margin:6px 0}
  .cmp td.tl img{margin:0 auto}
}
/* ---- homepage ---- */
.vh{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
.lede{font-size:17px;line-height:1.62;color:#374151;max-width:70ch}
.searchbox{position:relative;margin:22px 0 30px;max-width:620px}
.searchbox input{width:100%;box-sizing:border-box;font-size:16px;padding:14px 16px;
  border:2px solid var(--line);border-radius:10px;background:#fff;font-family:inherit}
.searchbox input:focus{outline:0;border-color:var(--brand);box-shadow:0 0 0 4px rgba(28,58,190,.10)}
.qres{position:absolute;z-index:30;left:0;right:0;top:calc(100% + 6px);background:#fff;
  border:1px solid var(--line);border-radius:10px;box-shadow:0 12px 28px rgba(16,24,40,.14);overflow:hidden}
.qres a{display:flex;justify-content:space-between;gap:12px;align-items:baseline;
  padding:11px 14px;text-decoration:none;border-bottom:1px solid var(--line)}
.qres a:last-child{border-bottom:0}
.qres a:hover{background:var(--bg)}
.qres a strong{font-weight:600;font-size:15px}
.qres a span{font-size:12.5px;color:var(--mut);white-space:nowrap}
.qnone{margin:0;padding:13px 14px;font-size:14px;color:var(--mut)}
.hcards{display:grid;grid-template-columns:repeat(auto-fit,minmax(158px,1fr));gap:12px;margin:10px 0 30px}
.hcard{display:flex;flex-direction:column;align-items:center;text-align:center;gap:7px;
  padding:18px 12px;border:1px solid var(--line);border-radius:12px;background:#fff;text-decoration:none}
.hcard:hover{border-color:var(--brand);box-shadow:0 6px 18px rgba(16,24,40,.08)}
.hcard img,.hcard svg{width:54px!important;height:54px!important;object-fit:contain}
.hcard strong{font-size:15.5px;color:var(--ink)}
.hcard span{font-size:12.5px;color:var(--mut)}
.fgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px;margin:12px 0 30px}
.fcard{display:flex;flex-direction:column;align-items:center;text-align:center;gap:6px;padding:14px 10px;
  border:1px solid var(--line);border-radius:12px;background:#fff;text-decoration:none}
.fcard:hover{border-color:var(--brand)}
.fcard img{width:88px;height:88px;object-fit:contain;background:#fff}
.fcard strong{font-size:14px;line-height:1.35;color:var(--ink)}
.fcard span{font-size:12px;color:var(--mut)}
ul.howto{list-style:none;padding:0;margin:10px 0 28px;display:grid;gap:10px}
ul.howto li{border:1px solid var(--line);border-left:4px solid var(--brand);border-radius:8px;
  padding:13px 16px;font-size:15px;line-height:1.6;background:#fff}
@media(max-width:640px){.hcards{grid-template-columns:repeat(2,1fr)}.fgrid{grid-template-columns:repeat(2,1fr)}}
.smlist{list-style:none;padding:0;margin:6px 0 18px;display:grid;
  grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:2px 16px}
.smlist li{font-size:14.5px;padding:3px 0}
.legal{margin-top:16px;padding-top:14px;border-top:1px solid rgba(255,255,255,.14);
  font-size:12.5px;line-height:1.6;opacity:.72;max-width:none}
.legal p{margin:0 0 8px}
.legal a{display:inline;padding:0;text-decoration:underline}
.cta{display:flex;align-items:center;justify-content:space-between;gap:18px;flex-wrap:wrap;
  background:var(--bg);border:1px solid var(--line);border-left:5px solid var(--brand);
  border-radius:10px;padding:16px 18px;margin:22px 0}
.cta strong{display:block;font-size:16.5px;margin-bottom:3px}
.cta span{font-size:13px;color:var(--mut);line-height:1.5}
.cta .btn{white-space:nowrap;flex-shrink:0}
@media(max-width:640px){.cta{flex-direction:column;align-items:stretch;text-align:center}
  .cta .btn{width:100%;box-sizing:border-box}}
.hub-intro{background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:18px 20px;margin-bottom:22px;font-size:15.5px;border-left:5px solid var(--accent,var(--brand))}
.hubhead{display:flex;align-items:center;gap:14px;margin:6px 0 12px}
.hubhead h1{margin:0}
.cicon{background-size:contain;background-repeat:no-repeat;background-position:center;flex:0 0 auto;display:inline-block;vertical-align:middle}
.cathead{display:flex;align-items:center;gap:11px}
.cathead a{text-decoration:none}
.grid a .cicon{display:block;margin:0 auto 8px}
a.sidecat{display:flex!important;align-items:center;gap:9px}
"""

def nav_html():
    li = ''.join(f'<li><a href="{section_url(s)}">{NAVNAME[s]}</a></li>' for s in TOP)
    return f'<nav class="main"><ul><li><a href="/">Home</a></li>{li}<li><a href="/calculators/">Calculators</a></li></ul></nav>'

def sidebar(active=''):
    out = ['<aside><h4>Browse categories</h4><ul>']
    for s in TOP:
        # 22, not 24/26: a.sidecat .cicon used to force that size in CSS, and the
        # inline size on a background icon would now win. Same pixels as before.
        out.append(f'<li><a class="sidecat" href="{section_url(s)}">{cat_icon(s, 22)}<strong>{NAVNAME[s]}</strong></a></li>')
        for k in children[s]:
            if s == active or k == active:
                out.append(f'<li><a class="sidecat" href="{cat_url(k)}">{cat_icon(k, 22)}{catname[k]}</a></li>')
    out.append('</ul></aside>')
    return ''.join(out)

def esc(s): return html.escape(s or '', quote=True)

# THE ONE NUMBER A TITLE HAS TO FIT, AND `quality-gate.py` MUST USE THE SAME ONE.
#
# It did not, and the cost was silent. The gate allowed 62 characters while
# fit_title trimmed at 60, so a 61 or 62-character title passed review and was
# then cut at its colon by the build, which keeps the head and discards the tail.
# The tail is the half that earns the click. Four pages shipped like that:
# `protect-your-bubble-phone-insurance` lost "£5.99, Unlimited Repairs" the day
# after a whole run was spent writing it, `compare-your-travel-insurance` lost
# "26 Insurers, Quotes From £8.23", `admiral-motorbike-insurance-review` lost
# "Multi-Bike and Cover" and `anglo-welsh-uk-boating-holidays` lost "Prices,
# Bases and Small Print".
#
# If this number changes, change it in `src/quality-gate.py` in the same commit,
# and remember the gate is also copied into project knowledge for the scheduled
# tasks - that copy has to be refreshed too or the runs validate against the old
# limit. A title the gate accepts must be a title the build publishes whole.
TITLE_MAX = 60

def fit_title(t, limit=TITLE_MAX):
    """Google truncates around 60 characters. A title that gets cut mid-word
    loses the brand and reads as broken in the result. Trim at a separator or a
    word boundary instead, keeping the front of the title where the keywords are.

    Reaching the separator trim at all means the gate let something through that
    it should have rejected: see TITLE_MAX above."""
    t = (t or '').strip()
    # Measure what the searcher sees: "&amp;" is five characters of source but
    # one character in a result snippet. Counting raw length trims good titles.
    if len(html.unescape(t)) <= limit:
        return t
    for sep in (' | ', ' \u2014 ', ' \u2013 ', ' - ', ': '):
        if sep in t:
            head = t.rsplit(sep, 1)[0].strip()
            # A head this short is a brand, not a title. Returning it throws away
            # every descriptive word and ships something like "Compare100.com" to
            # the search results, which is exactly how the homepage title was lost.
            # Fall through to the word-boundary cut instead, which keeps the words.
            if len(html.unescape(head)) < limit // 3:
                break
            if len(html.unescape(head)) <= limit:
                return head
    cut = t[:limit]
    return (cut.rsplit(' ', 1)[0] if ' ' in cut else cut).rstrip(' ,;:|-\u2013\u2014')

# ---------------------------------------------------------------- descriptions
# Bing flagged 31 hub pages for descriptions that were too short, and it was
# right: every child hub shipped the same 96-character stub with only the
# category name swapped, and the seven section hubs shipped a 64-character one.
# Both are now assembled from the page's own data - provider count, provider
# names, child categories - and fitted to the window search engines actually
# render, so no two are the same.

DESC_HI = 158          # Google truncates a snippet around here
DESC_LO = 120          # Bing warns below this

def fit_desc(heads, tails, extras=('',), hi=DESC_HI, lo=138):
    """Assemble the richest description that still fits the snippet window.

    heads are given best-first (most provider names, most categories named) and
    tails longest-first. A head is kept as soon as it can reach `lo` characters
    with some tail, so naming three providers beats padding one name out with a
    longer generic sentence. Falls back to whatever came closest."""
    best = ''
    for h in heads:
        this = ''
        for t in tails:
            for e in extras:
                s = (h + t + e).strip()
                n = len(html.unescape(s))
                if n <= hi and n > len(html.unescape(this)):
                    this = s
        if len(html.unescape(this)) >= lo:
            return this
        if len(html.unescape(this)) > len(html.unescape(best)):
            best = this
    return best or (heads[-1] + tails[-1]).strip()

def _dw(w):
    """A word reduced to what matters for comparing a title against a category."""
    return re.sub(r'[^a-z0-9&]', '', w.lower())

def _dw_eq(a, b):
    return a == b or a == b + 's' or b == a + 's'      # Savings Accounts / Savings Account

_BRAND_CUT = re.compile(r'\s*[:\u2013\u2014]\s|\s-\s')

def brand_names(cat, lst, want=3, maxlen=22):
    """Provider names for a hub description, taken from the page titles.

    Titles read "<Brand> <Category>", so the category is stripped off the end -
    but only ever as a phrase of two words or more. Stripping single words turned
    "British Gas" into "British" in the Gas category, which is why that rule is
    here. Anything left that is too long, or that was never a clean brand name,
    is dropped rather than guessed at."""
    cwords = [_dw(w) for w in html.unescape(cat).split()]
    # Every run of two or more consecutive category words, longest first. The
    # category "Car Insurance Deals" has to strip "Car Insurance" as well as
    # itself, or "Admiral Car Insurance" comes through in full.
    sufs = sorted((cwords[i:j] for i in range(len(cwords))
                   for j in range(i + 2, len(cwords) + 1)), key=len, reverse=True)
    out = []
    for x in lst:
        t = _BRAND_CUT.split(html.unescape(x['title']))[0].strip()
        tw = t.split()
        for suf in sufs:                                # longest suffix first
            k = len(suf)
            if len(tw) > k and all(_dw_eq(_dw(a), b) for a, b in zip(tw[-k:], suf)):
                t = ' '.join(tw[:-k]); break
        t = t.strip(' &-,')
        if 2 <= len(t) <= maxlen and t not in out:
            out.append(t)
        if len(out) >= want:
            break
    return out

def name_clause(b):
    """Head variants for a hub, richest first, so fit_desc can trade names for room."""
    return ([f', including {b[0]}, {b[1]} and {b[2]}.'] if len(b) >= 3 else []) \
         + ([f', including {b[0]} and {b[1]}.'] if len(b) >= 2 else []) \
         + ([f', including {b[0]}.'] if len(b) >= 1 else []) + ['.']

# Second sentence, written per section - an insurance hub and a shopping hub do
# not have the same things worth saying. Longest first.
SEC_TAIL = {
    'insurance': [' What each policy covers, what it leaves out, what it costs and how to claim.',
                  ' What each policy covers, what it costs and what to check before you buy.',
                  ' Cover, exclusions, excess and price, compared.',
                  ' Cover and price, compared.'],
    'money': [' Rates, fees, eligibility and the small print, checked and explained in plain English.',
              ' Rates, fees, eligibility and the small print, explained in plain English.',
              ' Rates, fees and eligibility, explained in plain English.',
              ' Rates, fees and eligibility, compared.'],
    'travel': [' What you get, what it costs and what is worth checking before you book anything.',
               ' What you get, what it costs and what to check before you book.',
               ' What you get, what it costs and what to check first.',
               ' Prices, cover and what to check first.'],
    'mobile-phones': [' Data, contract length, handset cost and the bits buried in the small print.',
                      ' Data, contract length, handset cost and the small print.',
                      ' Data, contract length and handset cost, compared.',
                      ' Data, price and contract length, compared.'],
    'utilities': [' Tariffs, contract length, exit fees and what to check before you switch supplier.',
                  ' Tariffs, contract length, exit fees and what to check before switching.',
                  ' Tariffs, contract length and exit fees, compared.',
                  ' Tariffs and contract length, compared.'],
    'motoring': [' What each one includes, what it costs, how long it takes and where they differ.',
                 ' What each one includes, what it costs and where they differ.',
                 ' What each one includes and what it costs.',
                 ' What you get and what it costs.'],
    'shopping': [' Range, prices, delivery, returns and the offers running at the moment.',
                 ' Range, prices, delivery and returns, compared.',
                 ' Prices, delivery and returns, compared.',
                 ' Prices and delivery, compared.'],
}
DESC_EXTRA = [' Free to use, with no sign-up.', ' Free to use.', '']

# NAVNAME reads as a menu label, which makes a clumsy sentence: "UK mobiles
# deals", "UK utilities deals". These are the words the section URLs already use.
SEC_PHRASE = {'insurance': 'insurance', 'money': 'money', 'travel': 'travel',
              'mobile-phones': 'mobile', 'utilities': 'utility',
              'motoring': 'motoring', 'shopping': 'shopping'}

ICONS = '/wp-content/uploads/icons'
THEME = '#0183ff'          # sampled from the site's own favicon
OG_DEFAULT = ICONS + '/og-default.jpg'

# GOOGLE ANALYTICS 4. Andy's own property, measurement ID G-8F724J717P.
#
# The WordPress site had this injected by a plugin. Nothing carried it over when
# the site became static pages built by this script, so from the move until
# 26 October 2026 GA reported "No data received from your website yet" and was
# right: the tag was on no page at all. Every page's head comes from shell()
# below, so putting it there once puts it on all of them.
#
# It is async, nothing on the page waits for it, and no markup depends on it, so
# if Google is slow, blocked by an extension or down, the page is unaffected.
# That is the test a third-party script has to pass before it goes in this head,
# and every script below passes it. Do NOT state how many there are: this comment
# once said GA was "the ONLY third-party script on the site and it stays that
# way", and that was wrong inside two months.
#
# Each snippet below is stored exactly as the vendor issued it, line breaks and
# indentation included. Google's guidance on pasting ad code says to check for
# "changes in the line breaks, as they might cause your ads not to show
# correctly", so none of them is reformatted, tidied or flattened here, however
# untidy it looks beside the rest of this file. The head is multi-line anyway.
#
# Plain concatenation rather than an f-string on purpose: the snippet is full of
# braces and shell() interpolates it as {GA}, so it must arrive already formed.
GA_ID = 'G-8F724J717P'
GA = ('<script async src="https://www.googletagmanager.com/gtag/js?id=' + GA_ID + '"></script>'
      '<script>window.dataLayer=window.dataLayer||[];'
      'function gtag(){window.dataLayer.push(arguments)}'
      "gtag('js',new Date());gtag('config','" + GA_ID + "')</script>")

# MICROSOFT CLARITY. Andy's own project, tag s5jiyv5wdk, added 14 December 2026
# at his request. Clarity records session replays and heatmaps, which answers a
# different question from GA: GA says how many people came and what they did in
# aggregate, Clarity shows where an individual reader hesitated or gave up.
#
# Same rules as GA: async, and nothing on the page waits for it. Stored as a
# plain triple-quoted literal, NOT an f-string, because the snippet is full of
# braces and shell() interpolates it as {CLARITY}, so it has to arrive formed.
#
# Two things that live in the Clarity dashboard and NOT in this tag, so do not go
# looking for them here: how much on-page text is masked in recordings, and which
# pages are excluded. Changing either means signing in to Clarity.
CLARITY = """<script type="text/javascript">
    (function(c,l,a,r,i,t,y){
        c[a]=c[a]||function(){(c[a].q=c[a].q||[]).push(arguments)};
        t=l.createElement(r);t.async=1;t.src="https://www.clarity.ms/tag/"+i;
        y=l.getElementsByTagName(r)[0];y.parentNode.insertBefore(t,y);
    })(window, document, "clarity", "script", "s5jiyv5wdk");
</script>"""

# GOOGLE ADSENSE. Andy's own publisher ID, ca-pub-7709487088508508, added
# 14 December 2026 at his request. This is the loader that both verifies the site
# to AdSense and serves Auto ads; it carries no ad slot of its own.
#
# WHERE THE CONTROLS ARE, because none of them is in this tag: whether Auto ads
# run at all, which formats they use, and how many appear per page are all set in
# the AdSense dashboard. So if ads start showing up somewhere they should not,
# this file is not where to fix it.
#
# WORTH KNOWING BEFORE TURNING AUTO ADS ON. Every page here earns from one thing:
# a reader clicking through to a provider. Auto ads insert blocks into the page
# wherever Google judges best, which can push a CTA below the fold and can shift
# the layout as they load. An ad that earns pennies in place of a click that
# earns pounds is a bad trade. Prefer specific slots in chosen places over Auto
# ads across the whole site.
ADSENSE = """<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-7709487088508508"
     crossorigin="anonymous"></script>"""

# First-party outbound affiliate click beacon. Kept out of <head> and stored as
# a plain literal because shell() is an f-string. The listener never calls
# preventDefault, never rewrites href, and never blocks the outbound navigation.
CLICK = """<script>
document.addEventListener('click',function(e){
if(!e.isTrusted)return;
var a=e.target&&e.target.closest?e.target.closest('a[rel~="sponsored"]'):null;if(!a||!a.href)return;
try{
var src=location.pathname;
var dst=new URL(a.href).hostname;
var partner=a.getAttribute('data-partner')||'';
var list=document.querySelectorAll('a[rel~="sponsored"]'),n=1;
for(var i=0;i<list.length;i++){if(list[i]===a){n=i+1;break;}}
var pos=(a.classList.contains('tbtn')?'tbtn:':a.classList.contains('btn')?'btn:':'link:')+n;
var payload=JSON.stringify({src:src,dst:dst,partner:partner,pos:pos});
if(navigator.sendBeacon){navigator.sendBeacon('/_c',new Blob([payload],{type:'application/json'}));}
else{fetch('/_c',{method:'POST',keepalive:true,headers:{'content-type':'application/json'},body:payload});}
}catch(_){}
});
</script>"""

# First-party pageview beacon. Fires once on load, stores path, external
# referrer host and optional 6-digit ?SMCCCC code. Wrapped so it can never
# throw or affect rendering. Kept beside CLICK and out of <head>.
VIEW = """<script>
try{
var refHost='';
if(document.referrer){var h=new URL(document.referrer).hostname.toLowerCase();
if(h&&h!=='compare100.com'&&h!=='www.compare100.com')refHost=h;}
var m=location.search.match(/^\\?([0-9]{6})(?:&|$)/);
var code=m?m[1]:'';
navigator.sendBeacon('/_v', new Blob([JSON.stringify({path:location.pathname,ref:refHost,code:code})],{type:'application/json'}));
}catch(_){}
</script>"""

# Two wrong turns before this, both worth recording so nobody repeats them:
#
#   Product      -> rejected. Google requires offers, review or aggregateRating.
#                   We have no prices, and inventing an aggregateRating breaches
#                   Google's policy and risks a manual action.
#   Service /
#   FinancialProduct -> rejected. Google's Review snippet only accepts a fixed
#                   list of itemReviewed types, and neither is on it.
#
# The deeper problem: a Google-valid Review REQUIRES a numerical reviewRating.
# We do not rate providers out of five, and will not start in order to satisfy a
# validator. So these pages should never have claimed to be Reviews.
#
# What they actually are is articles about providers - which is exactly what
# schema.org Article describes, and Article has NO required properties. Every
# field below is one Google lists as recommended, and we genuinely have all of
# them. Breadcrumbs and FAQs are unaffected and still emitted.

# Social cards used to reuse the HTML title and meta description. On 1 January
# 2027 a LinkedIn comment linking to /hey-broadband/ unfurled as
# "Hey! Broadband: £23 full fibre with matching upload speed", which names the
# retailer beside the price. Readers then search for the retailer and skip
# Compare100.com. Search titles, meta descriptions, visible copy, schema and
# the Pinterest feed still use the page's own wording. Only Open Graph and
# Twitter tags on retailer and provider review pages use the comparison copy
# below, including pages added later by this build.
_SOCIAL_CAT_FIX = {
    "ISA's": 'ISA accounts',
    "Over 50's Insurance": 'Over 50s Insurance',
    "Landlord's Insurance": 'Landlord Insurance',
}
_SOCIAL_DESC = {
    'insurance': 'Compare UK {cat} side by side on Compare100.com. Check cover, exclusions and published terms before you buy.',
    'money': 'Compare UK {cat} side by side on Compare100.com. Check rates, fees and eligibility before you apply.',
    'travel': 'Compare UK {cat} side by side on Compare100.com. Check what is included and what to look at before you book.',
    'mobile-phones': 'Compare UK {cat} deals side by side on Compare100.com. Check data, contract length and the small print before you switch.',
    'utilities': 'Compare UK {cat} providers side by side on Compare100.com. Check tariffs, contract length and exit fees before you switch.',
    'motoring': 'Compare UK {cat} side by side on Compare100.com. Check what is included and the terms before you buy.',
    'shopping': 'Compare UK {cat} retailers side by side on Compare100.com. Check delivery, returns and the published terms before you order.',
}
_SOCIAL_KEEP_CASE = {'ISA', 'ISAs', 'SIM', 'HPI', 'UK'}

def social_category_label(pc, parent):
    raw = (catname.get(pc) or NAVNAME.get(parent) or 'providers').strip()
    raw = _SOCIAL_CAT_FIX.get(raw, raw).replace('&', 'and')
    raw = re.sub(r'\s+', ' ', raw).strip()
    # "UK Boating Holidays" already carries the country, so "Compare UK UK ..."
    # would be the title otherwise.
    if raw.lower().startswith('uk '):
        raw = raw[3:].strip()
    return raw

def retailer_social_page(p):
    """True for retailer and provider review posts, including future ones.

    Calculators and editorial guides keep their own social tags. A rewritten
    page with no pros and no verdict is treated as editorial. Unrewritten
    posts stay in the retailer set, because those leftovers are still
    provider pages.
    """
    slug = p.get('slug') or ''
    if 'calculator' in slug:
        return False
    rw = REWRITTEN.get(slug)
    if rw is not None and not rw.get('pros') and not (rw.get('verdict') or '').strip():
        return False
    return True

def social_category_phrase(pc, parent):
    words = []
    for word in social_category_label(pc, parent).split():
        words.append(word if word in _SOCIAL_KEEP_CASE else word.lower())
    return ' '.join(words)

def social_preview_copy(pc, parent):
    cat = social_category_label(pc, parent)
    title = f'Compare UK {cat} | Compare100.com'
    tmpl = _SOCIAL_DESC.get(parent) or (
        'Compare UK {cat} providers side by side on Compare100.com. '
        'Check the published terms before you choose.')
    return title, tmpl.format(cat=social_category_phrase(pc, parent))

def shell(title, desc, canonical, body, schema=None, extra_head='',
          robots='index,follow,max-image-preview:large', share=None, og_type='website',
          trim_title=True, og_title=None, og_desc=None):
    # trim_title is off only for How we compare (76 characters). fit_title would
    # cut that title at a separator and drop the half that earns the click.
    title = fit_title(title) if trim_title else (title or '').strip()
    social_title = (og_title if og_title is not None else title) or title
    social_desc = (og_desc if og_desc is not None else desc) or desc
    # A page with its own logo shares better than a generic card, but the platforms
    # crop to 1.91:1 and a 120px logo looks like a smudge. Only use a page image
    # where we know it is a real asset; otherwise fall back to the branded card.
    og_image, og_w, og_h = (share, 1200, 630) if share else (OG_DEFAULT, 1200, 630)
    s = f'<script type="application/ld+json">{json.dumps(schema)}</script>' if schema else ''
    return f"""<!doctype html><html lang="en-GB"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{SITE}{canonical}">
<link rel="icon" href="/wp-content/uploads/2025/08/Favicon-1.webp">
<link rel="apple-touch-icon" sizes="180x180" href="{ICONS}/icon-180.png">
<link rel="manifest" href="/site.webmanifest">
<meta name="theme-color" content="{THEME}">
<meta property="og:title" content="{esc(social_title)}"><meta property="og:description" content="{esc(social_desc)}">
<meta property="og:url" content="{SITE}{canonical}"><meta property="og:type" content="{og_type}">
<meta property="og:site_name" content="Compare100"><meta property="og:locale" content="en_GB">
<meta property="og:image" content="{SITE}{og_image}">
<meta property="og:image:width" content="{og_w}"><meta property="og:image:height" content="{og_h}">
<meta property="og:image:alt" content="{esc(social_title)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(social_title)}"><meta name="twitter:description" content="{esc(social_desc)}">
<meta name="twitter:image" content="{SITE}{og_image}">
<meta name="twitter:image:alt" content="{esc(social_title)}">
<meta name="robots" content="{robots}">
<style>{CSS}</style>{extra_head}{s}{GA}{CLARITY}{ADSENSE}</head><body>
<header class="top"><div class="wrap"><a class="logo" href="/"><img src="/wp-content/uploads/2025/08/Logo-450x82-1.webp" alt="Compare100.com" width="225" height="41"></a></div></header>
{nav_html()}
<div class="wrap">{body}</div>
<footer><div class="wrap">
<a href="/about-us/">About</a><a href="/how-we-compare/">How we compare</a><a href="/contact-us/">Contact</a>
<a href="/calculators/">Calculators</a>
<a href="/sitemap/">Site map</a>
<a href="/cite/">Verified figures</a>
<a href="/privacy-policy-2/">Privacy</a><a href="/terms-and-conditions/">Terms</a>
<div class="legal">
<p><strong>Compare100.com is not a financial adviser and is not authorised or regulated by the Financial Conduct Authority.</strong> Everything on this site is general information, not personal advice. We do not know your circumstances and cannot tell you which product to buy. For regulated advice speak to an FCA-authorised adviser; for free impartial guidance, <a href="https://www.moneyhelper.org.uk/" rel="nofollow noopener" target="_blank">MoneyHelper</a> is government-backed.</p>
<p>We are paid commission by providers when a reader takes out a product through our links. It costs you nothing extra and it does not affect the order providers are listed in. We do not cover the whole of the market. Rates, cover levels and terms change without notice. Each page shows the date its figures were last checked, and you should confirm them with the provider before applying.</p>
<p>Site run by Andrew King. &copy; {datetime.now().year} Compare100.com</p>
</div>
</div></footer>{CLICK}{VIEW}</body></html>"""

DISCLOSURE = '<p class="disc"><strong>Affiliate disclosure:</strong> we may earn a commission if you take out a product through links on this page. It costs you nothing extra and does not influence how providers are listed.</p>'

def disclosure_for(p):
    """The standard disclosure, unless the page declares a different interest.

    The standard line says we may earn a commission. On a page where that is not
    true - a referral link that pays nothing, a provider with no affiliate
    programme - printing it anyway would be a false statement about money on a
    site that carries an FCA disclaimer. A page can set "disclosure" in its
    rewritten JSON to say what the real interest is instead.
    """
    own = (p or {}).get('disclosure', '').strip()
    if not own: return DISCLOSURE
    return f'<p class="disc"><strong>Our interest:</strong> {own}</p>'

def crumbs(items):
    parts = ['<div class="crumb">']
    parts.append(' &rsaquo; '.join(
        (f'<a href="{u}">{esc(n)}</a>' if u else esc(n)) for n, u in items))
    parts.append('</div>')
    return ''.join(parts)

def plain(t):
    """Text fit for a JSON-LD string: no tags and no HTML entities.

    JSON is not HTML, so nothing downstream decodes an entity that ends up
    inside a JSON-LD string. A machine reading a description of "&pound;500"
    reads exactly that. Stripping tags was already done here; decoding was not,
    and &pound;, &mdash;, &ndash; and &amp; were all reaching the Article
    headline and description and the FAQPage answers.

    Measured on 8 November 2026: entities in 2 schema headlines, 6 schema
    descriptions and the FAQ answers of 90 pages. The visible page was always
    right, because a browser decodes entities; only the machine-readable copy
    was wrong.
    """
    return html.unescape(re.sub(r'<[^>]+>', '', t or '')).strip()


def crumb_schema(items):
    return {"@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n,
                                 **({"item": SITE + u} if u else {})}
                                for i, (n, u) in enumerate(items)]}


# ------------------------------------------------------------------ timely notes
# A dated block for launches, rate changes and Budget announcements - the things
# worth reacting to on the day, which the three-a-day rewrite queue is too slow
# to catch.
#
# Every note carries an `until` date and simply stops rendering after it. That is
# the whole point: a site that is still announcing a "new" iPhone at Christmas
# looks abandoned, and nobody has to remember to take it down. Add a note here,
# push, and it appears within half an hour. Do nothing, and it removes itself.
#
# Keep each note tied to what its page is actually for. The same paragraph on
# four pages is duplicate content, which is the exact hole this site has spent
# months climbing out of.
NOTES = {
    'carphone-warehouse-new-phone-contract-deals': {
        'until': '2026-10-24',
        'title': 'iPhone 18 Pro pre-orders open 1pm, Saturday 12 September',
        'html':
            '<p>Apple announced the <strong>iPhone 18 Pro</strong> and <strong>iPhone 18 Pro '
            'Max</strong> on 9 September. Pre-orders open at <strong>1:00pm on Saturday 12 '
            'September</strong>. SIM-free they start at <strong>&pound;1,199</strong> for the '
            '6.3in Pro and <strong>&pound;1,299</strong> for the 6.9in Pro Max, both with 256GB.</p>'
            '<p>There is <strong>no standard iPhone 18 this year</strong> &mdash; the autumn '
            'line is Pro, Pro Max and the &pound;1,999 folding iPhone Duo, which does not open '
            'for pre-order until 16 October. If you want a new iPhone without the Pro price, '
            'the current one is the iPhone 17 at &pound;899.</p>'
            '<p>One thing worth carrying into a launch-week contract, because it is the whole '
            'subject of this page: the monthly price you sign at is not the price you finish '
            'on. The April increases apply to a brand-new iPhone exactly as they apply to a '
            '&pound;169 Samsung. Before you commit, find the end-of-contract figure and the '
            'up-front payment, add them up over the full term, and compare that total against '
            'buying the handset outright with a SIM-only plan beside it.</p>',
    },
    'carphone-warehouse-phones': {
        'until': '2026-10-24',
        'title': 'The new iPhone prices, and what they mean if you buy outright',
        'html':
            '<p>Apple announced the <strong>iPhone 18 Pro</strong> and <strong>Pro Max</strong> '
            'on 9 September, with pre-orders from <strong>1:00pm on Saturday 12 September</strong>. '
            'The SIM-free ladder is steeper than the headline suggests:</p>'
            '<ul><li><strong>iPhone 18 Pro</strong> &mdash; &pound;1,199 (256GB), &pound;1,399 '
            '(512GB), &pound;1,799 (1TB), &pound;2,399 (2TB)</li>'
            '<li><strong>iPhone 18 Pro Max</strong> &mdash; &pound;1,299, &pound;1,499, '
            '&pound;1,899, &pound;2,499 for the same four sizes</li></ul>'
            '<p>Going from 256GB to 2TB costs <strong>&pound;1,200</strong> on either model. '
            'That is the price of the phone again, for storage. Most people never fill 256GB, '
            'and photos and messages can live in iCloud for a few pounds a month, so it is '
            'worth being honest with yourself about how much you need before the pre-order '
            'window makes the decision for you.</p>'
            '<p>There is <strong>no standard iPhone 18</strong> in this year\'s line-up. If the '
            'Pro price is not the plan, the alternatives are the iPhone 17 at &pound;899, the '
            'iPhone Air at &pound;1,099, the iPhone 16 at &pound;799 and the iPhone 17e at '
            '&pound;699. Launch week is also when trade-in values for last year\'s handset are '
            'at their most generous, and when refurbished stock of the outgoing model starts '
            'to move.</p>',
    },
}

def note_html(slug):
    """The dated block for a page, or nothing once its date has passed."""
    n = NOTES.get(slug)
    if not n or datetime.now().strftime('%Y-%m-%d') > n['until']:
        return ''
    return (f'<aside class="note"><h2>{esc(n["title"])}</h2>{n["html"]}'
            '<p class="notesrc">Prices and dates taken from Apple\'s UK store. '
            'Compare100 does not sell phones &mdash; check the current price with the '
            'retailer before you buy.</p></aside>')

# Calculator for /uk-broadband-mobile-price-rises-2027/ only. Every pound,
# percentage and date below is taken from that page's rewritten copy, checked
# 18 December 2026. Sky 2027 rises, Tesco Mobile amounts and CPI/RPI outcomes
# are left uncalculated because the page does not publish those pound figures.
# Calculator for /uk-cash-isa-vs-savings-tax-calculator/ only. Uses 2026/27
# HMRC Personal Savings Allowance rules (gov.uk) and verified UK Cash ISA rates
# checked 18-19 December 2026. No external calls, no third-party scripts.
CASH_ISA_TAX_CALC = r"""<section class="isac" id="isac-calc" aria-labelledby="isac-title">
<style>
.isac{border:1px solid #e4e8ed;border-left:4px solid #1d4ed8;border-radius:10px;background:#f6f8fa;padding:18px 18px 16px;margin:8px 0 26px}
.isac h2{font-size:20px;margin:0 0 8px;line-height:1.3}
.isac p{margin:0 0 12px}
.isac-lead,.isac-src{font-size:14.5px;color:#5b6875}
.isac-presets{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 14px}
.isac-presets button{border:1px solid #cbd5e1;background:#fff;color:#16202c;border-radius:6px;padding:6px 12px;font-size:13.5px;font-weight:600;cursor:pointer;font-family:inherit}
.isac-presets button:hover,.isac-presets button:focus{border-color:#1d4ed8;color:#1d4ed8}
.isac-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px 16px;margin:0 0 14px}
.isac-field{display:flex;flex-direction:column;gap:5px;min-width:0}
.isac-field.full{grid-column:1 / -1}
.isac-field span,.isac-check span{font-size:13.5px;font-weight:650;color:#16202c}
.isac input[type=number],.isac select{width:100%;padding:10px 12px;border:1px solid #e4e8ed;border-radius:8px;background:#fff;color:#16202c;font-size:15px;line-height:1.4;font-family:inherit;min-height:44px;box-sizing:border-box}
.isac-check{display:flex;align-items:flex-start;gap:8px;font-size:14.5px;line-height:1.45;margin:0 0 14px}
.isac-check input{margin-top:3px;flex:0 0 auto}
.isac-out{background:#fff;border:1px solid #e4e8ed;border-radius:8px;padding:14px 16px}
.isac-out dl{display:grid;grid-template-columns:1fr auto;gap:8px 16px;margin:0 0 12px}
.isac-out dt{font-size:14.5px;color:#5b6875}
.isac-out dd{margin:0;font-size:17px;font-weight:700;text-align:right;color:#16202c}
.isac-verdict{margin:0 0 8px;font-size:15px;font-weight:650;color:#16202c;line-height:1.45}
.isac-note{margin:0 0 6px;font-size:14px;color:#5b6875;line-height:1.5}
.isac-note:last-child{margin-bottom:0}
@media(max-width:640px){.isac{padding:16px 14px}.isac-grid{grid-template-columns:1fr}.isac-out dd{font-size:16px}}
</style>
<h2 id="isac-title">UK Cash ISA vs Savings Tax Calculator (2026/27)</h2>
<p class="isac-lead">Enter your savings balance, Income Tax band and interest rates to see what HMRC takes from a taxed savings account and whether a Cash ISA still wins in Year 2 once introductory bonuses expire.</p>
<div class="isac-presets" aria-label="Quick balance presets">
<button type="button" data-bal="10000">£10,000</button>
<button type="button" data-bal="20000">£20,000 (1 ISA year)</button>
<button type="button" data-bal="30000">£30,000</button>
<button type="button" data-bal="50000">£50,000</button>
</div>
<div class="isac-grid">
<label class="isac-field"><span>Savings balance (£)</span>
<input id="isac-bal" type="number" min="0" max="1000000" step="500" value="20000" autocomplete="off">
</label>
<label class="isac-field"><span>UK Income Tax band</span>
<select id="isac-band" autocomplete="off">
<option value="basic">Basic rate (20% tax, £1,000 PSA)</option>
<option value="higher" selected>Higher rate (40% tax, £500 PSA)</option>
<option value="additional">Additional rate (45% tax, £0 PSA)</option>
</select>
</label>
<label class="isac-field full"><span>Preset verified UK Cash ISA (Dec 2026)</span>
<select id="isac-preset" autocomplete="off">
<option value="custom">Custom Cash ISA rates</option>
<option value="moneybox-open">Moneybox Open Access Cash ISA (4.50% Yr 1, drops to 3.50% Yr 2)</option>
<option value="moneybox-std">Moneybox Standard Cash ISA (4.00% Yr 1, drops to 3.70% Yr 2)</option>
<option value="nationwide-1y" selected>Nationwide 1-Year Fixed Cash ISA (4.75% fixed)</option>
<option value="nationwide-2y">Nationwide 2-Year Fixed Cash ISA (4.85% fixed)</option>
<option value="nationwide-5y">Nationwide 5-Year Fixed Cash ISA (5.00% fixed)</option>
<option value="leeds-1y">Leeds BS 1-Year Fixed Cash ISA Issue 244 (4.70% fixed)</option>
<option value="leeds-2y">Leeds BS 2-Year Fixed Cash ISA Issue 233 (4.75% fixed)</option>
<option value="t212">Trading 212 Cash ISA (3.85% variable tracker, BoE minus 0.15%)</option>
</select>
</label>
<label class="isac-field"><span>Taxed savings rate (% AER)</span>
<input id="isac-sav" type="number" min="0" max="15" step="0.05" value="4.75" autocomplete="off">
</label>
<label class="isac-field"><span>Cash ISA Year-1 rate (% AER)</span>
<input id="isac-isa1" type="number" min="0" max="15" step="0.05" value="4.75" autocomplete="off">
</label>
<label class="isac-field"><span>Cash ISA Year-2 rate (% AER after bonus)</span>
<input id="isac-isa2" type="number" min="0" max="15" step="0.05" value="4.75" autocomplete="off">
</label>
</div>
<label class="isac-check"><input type="checkbox" id="isac-psa-used"><span>I have already used my Personal Savings Allowance on other accounts</span></label>
<div class="isac-out" aria-live="polite">
<dl>
<dt>Taxed savings gross interest (Year 1)</dt><dd id="isac-sav-gross">£950.00</dd>
<dt>HMRC tax due on savings interest</dt><dd id="isac-tax">£180.00</dd>
<dt>Taxed savings net interest (after tax)</dt><dd id="isac-sav-net">£770.00 (3.85% net)</dd>
<dt>Cash ISA tax-free interest (Year 1)</dt><dd id="isac-isa1-out">£950.00</dd>
<dt>Cash ISA tax-free interest (Year 2)</dt><dd id="isac-isa2-out">£950.00</dd>
</dl>
<p class="isac-verdict" id="isac-verdict"></p>
<p class="isac-note" id="isac-y2-note"></p>
<p class="isac-note" id="isac-limit-note"></p>
</div>
<p class="isac-src">Based on 2026/27 HMRC Personal Savings Allowance rules (gov.uk) and provider Cash ISA rates checked 18-19 December 2026. Assumes savings interest does not push you into a higher Income Tax band.</p>
<script>
(function(){
var PRESETS={
  'moneybox-open':[4.50,3.50],
  'moneybox-std':[4.00,3.70],
  'nationwide-1y':[4.75,4.75],
  'nationwide-2y':[4.85,4.85],
  'nationwide-5y':[5.00,5.00],
  'leeds-1y':[4.70,4.70],
  'leeds-2y':[4.75,4.75],
  't212':[3.85,3.85]
};
var BANDS={
  basic:{rate:0.20,psa:1000,label:'Basic rate (20%)'},
  higher:{rate:0.40,psa:500,label:'Higher rate (40%)'},
  additional:{rate:0.45,psa:0,label:'Additional rate (45%)'}
};
var elBal=document.getElementById('isac-bal');
var elBand=document.getElementById('isac-band');
var elPreset=document.getElementById('isac-preset');
var elSav=document.getElementById('isac-sav');
var elIsa1=document.getElementById('isac-isa1');
var elIsa2=document.getElementById('isac-isa2');
var elPsaUsed=document.getElementById('isac-psa-used');
function gbp(n){return '£'+n.toLocaleString('en-GB',{minimumFractionDigits:2,maximumFractionDigits:2});}
function calc(){
  var bal=Math.max(0,parseFloat(elBal.value)||0);
  var savR=Math.max(0,parseFloat(elSav.value)||0);
  var isa1R=Math.max(0,parseFloat(elIsa1.value)||0);
  var isa2R=Math.max(0,parseFloat(elIsa2.value)||0);
  var b=BANDS[elBand.value]||BANDS.higher;
  var psa=elPsaUsed.checked?0:b.psa;
  var savGross=bal*(savR/100);
  var taxable=Math.max(0,savGross-psa);
  var tax=taxable*b.rate;
  var savNet=savGross-tax;
  var effRate=bal>0?(savNet/bal)*100:0;
  var isa1Int=bal*(isa1R/100);
  var isa2Int=bal*(isa2R/100);
  var diff1=isa1Int-savNet;
  var diff2=isa2Int-savNet;
  document.getElementById('isac-sav-gross').textContent=gbp(savGross);
  document.getElementById('isac-tax').textContent=gbp(tax);
  document.getElementById('isac-sav-net').textContent=gbp(savNet)+' ('+effRate.toFixed(2)+'% net)';
  document.getElementById('isac-isa1-out').textContent=gbp(isa1Int);
  document.getElementById('isac-isa2-out').textContent=gbp(isa2Int);
  var v='';
  if(Math.abs(diff1)<0.01){v='Year 1 is a tie: both accounts leave you with '+gbp(isa1Int)+' after tax.';}
  else if(diff1>0){v='Year 1 winner: the Cash ISA leaves you '+gbp(diff1)+' better off (and keeps '+gbp(tax)+' away from HMRC).';}
  else{v='Year 1 winner: the taxed savings account leaves you '+gbp(-diff1)+' better off after tax.';}
  document.getElementById('isac-verdict').textContent=v;
  var y2='';
  if(Math.abs(isa2R-isa1R)>0.001){
    var drop=isa1Int-isa2Int;
    if(diff2>=0){y2='Year 2 bonus check: when the ISA drops to '+isa2R.toFixed(2)+'%, your annual interest falls by '+gbp(drop)+', though the Cash ISA still beats taxed savings by '+gbp(diff2)+'.';}
    else{y2='Year 2 bonus trap: when the ISA drops to '+isa2R.toFixed(2)+'%, your annual interest falls by '+gbp(drop)+' and the taxed savings account overtakes it by '+gbp(-diff2)+' unless you transfer.';}
  } else {
    y2='Year 2 check: with no bonus drop, the '+ (diff2>=0 ? 'Cash ISA stays ahead by '+gbp(diff2)+' a year.' : 'taxed savings account stays ahead by '+gbp(-diff2)+' a year.');
  }
  document.getElementById('isac-y2-note').textContent=y2;
  var lim=document.getElementById('isac-limit-note');
  if(bal>20000){lim.textContent='Note: the 2026/27 UK ISA subscription limit is £20,000 per tax year. A '+gbp(bal)+' Cash ISA balance assumes money built up across previous tax years or moved via an official ISA transfer.';}
  else{lim.textContent='Within the £20,000 annual UK ISA allowance for the 2026/27 tax year (6 April 2026 to 5 April 2027).';}
}
elPreset.addEventListener('change',function(){
  var p=PRESETS[elPreset.value];
  if(p){elIsa1.value=p[0].toFixed(2);elIsa2.value=p[1].toFixed(2);}
  calc();
});
[elIsa1,elIsa2].forEach(function(el){
  el.addEventListener('input',function(){elPreset.value='custom';calc();});
});
[elBal,elBand,elSav,elPsaUsed].forEach(function(el){
  el.addEventListener('input',calc);
  el.addEventListener('change',calc);
});
document.querySelectorAll('.isac-presets button').forEach(function(btn){
  btn.addEventListener('click',function(){elBal.value=btn.getAttribute('data-bal');calc();});
});
calc();
})();
</script>
</section>"""


PRICE_RISES_2027_CALC = r'''<section class="pr27" id="pr27-calc" aria-labelledby="pr27-title">
<style>
.pr27{border:1px solid #e4e8ed;border-left:4px solid #1d4ed8;border-radius:10px;background:#f6f8fa;padding:18px 18px 16px;margin:8px 0 26px}
.pr27 h2{font-size:20px;margin:0 0 8px;line-height:1.3}
.pr27 p{margin:0 0 12px}
.pr27-lead,.pr27-src{font-size:14.5px;color:#5b6875}
.pr27-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px 16px;margin:0 0 14px}
.pr27-field{display:flex;flex-direction:column;gap:5px;min-width:0}
.pr27-field span,.pr27-check span{font-size:13.5px;font-weight:650;color:#16202c}
.pr27 select{width:100%;padding:10px 12px;border:1px solid #e4e8ed;border-radius:8px;background:#fff;color:#16202c;font-size:15px;line-height:1.4;font-family:inherit;min-height:44px}
.pr27-checks{display:grid;gap:8px;margin:0 0 14px}
.pr27-check{display:flex;align-items:flex-start;gap:8px;font-size:14.5px;line-height:1.45}
.pr27-check input{margin-top:3px;flex:0 0 auto}
.pr27-out{background:#fff;border:1px solid #e4e8ed;border-radius:8px;padding:14px 16px;min-height:148px}
.pr27-out dl{display:grid;grid-template-columns:1fr auto;gap:8px 16px;margin:0 0 10px}
.pr27-out dt{font-size:14.5px;color:#5b6875}
.pr27-out dd{margin:0;font-size:18px;font-weight:700;text-align:right}
.pr27-note,.pr27-extra{margin:0;font-size:14.5px;line-height:1.5;min-height:3em}
.pr27-extra{margin-top:8px;color:#5b6875;min-height:1.5em}
@media(max-width:640px){.pr27{padding:16px 14px}.pr27-grid{grid-template-columns:1fr}.pr27-out dd{font-size:17px}}
</style>
<h2 id="pr27-title">April 2027 UK Broadband and Mobile Bill Rise Calculator</h2>
<p class="pr27-lead">Choose your providers to see the confirmed spring 2027 rise in pounds and pence. The totals use only the figures published on this page.</p>
<div class="pr27-grid">
<label class="pr27-field"><span>Broadband provider</span>
<select id="pr27-bb" autocomplete="off">
<option value="none">None / No broadband</option>
<option value="bt">BT</option>
<option value="ee">EE</option>
<option value="plusnet">Plusnet</option>
<option value="virgin">Virgin Media</option>
<option value="sky">Sky</option>
<option value="vodafone">Vodafone</option>
<option value="talktalk">TalkTalk</option>
<option value="three">Three Home Broadband</option>
</select></label>
<label class="pr27-field" id="pr27-bb-band-wrap"><span>Broadband contract date</span>
<select id="pr27-bb-band" autocomplete="off" disabled>
<option value="">Select a broadband provider first</option>
</select></label>
<label class="pr27-field"><span>Mobile provider</span>
<select id="pr27-mob" autocomplete="off">
<option value="none">None / No mobile</option>
<option value="ee">EE</option>
<option value="o2">O2</option>
<option value="vodafone">Vodafone</option>
<option value="three">Three</option>
<option value="tesco">Tesco Mobile</option>
<option value="sky">Sky Mobile</option>
</select></label>
<label class="pr27-field"><span>Mobile plan</span>
<select id="pr27-plan" autocomplete="off" disabled>
<option value="">Select a mobile provider first</option>
</select></label>
<label class="pr27-field"><span>Number of SIMs</span>
<select id="pr27-sims" autocomplete="off">
<option value="1">1</option>
<option value="2" selected>2</option>
<option value="3">3</option>
<option value="4">4</option>
</select></label>
<label class="pr27-field" id="pr27-mob-band-wrap"><span>Mobile contract date</span>
<select id="pr27-mob-band" autocomplete="off" disabled>
<option value="">Select a mobile provider first</option>
</select></label>
</div>
<div class="pr27-checks">
<label class="pr27-check"><input type="checkbox" id="pr27-pre2025"> <span>Signed contract before 17 January 2025?</span></label>
<label class="pr27-check"><input type="checkbox" id="pr27-oot"> <span>I am out of my minimum term</span></label>
</div>
<div class="pr27-out">
<dl>
<dt>Monthly bill increase</dt><dd id="pr27-month">£0</dd>
<dt>Annual extra cost</dt><dd id="pr27-year">£0</dd>
</dl>
<p class="pr27-note" id="pr27-note">Choose a broadband or mobile provider to see the April 2027 rise. Ofcom lets you leave without an exit fee if you are out of your minimum term, or if the rise was not set out in your contract.</p>
<p class="pr27-extra" id="pr27-extra"></p>
</div>
<p class="pr27-src">Figures match the tables on this page, checked 18 December 2026. Confirm the rise on your contract summary before you switch or renew.</p>
<script>
(function(){
var BB={
 none:{bands:[{id:'none',label:'No broadband',amount:0}]},
 bt:{bands:[
  {id:'new',label:'From 31 July 2025: £4 a month',amount:4},
  {id:'mid',label:'10 April 2024 to 30 July 2025: £3 a month',amount:3,pre:true},
  {id:'old',label:'Before 10 April 2024: check your contract',amount:null,pre:true,unknown:true,why:'This page does not give a 2027 pound rise for BT broadband signed before 10 April 2024.'}
 ]},
 ee:{bands:[
  {id:'new',label:'From 6 August 2025: £4 a month',amount:4},
  {id:'mid',label:'From 10 April 2024: £3 a month',amount:3,pre:true}
 ]},
 plusnet:{bands:[
  {id:'new',label:'On or after 5 August 2025: £4 a month',amount:4},
  {id:'mid',label:'11 July 2024 to 4 August 2025: £3 a month',amount:3,pre:true},
  {id:'old',label:'Before 11 July 2024, not recontracted: CPI plus 3.9%',amount:null,pre:true,pct:true,why:'Plusnet applies CPI plus 3.9% to customers who signed before 11 July 2024 and have not recontracted. This page does not publish a 2027 CPI figure, so a pound total cannot be calculated.'}
 ]},
 virgin:{bands:[
  {id:'new',label:'Joined or renewed after 2 October 2025: £4 a month',amount:4},
  {id:'mid',label:'9 January 2025 to 2 October 2025: £3.50 a month',amount:3.5},
  {id:'old',label:'Began before 9 January 2025: RPI plus 3.9%',amount:null,pre:true,pct:true,why:'Virgin Media applies RPI plus 3.9% to contracts that began before 9 January 2025. This page does not publish a 2027 RPI figure, so a pound total cannot be calculated.'}
 ]},
 talktalk:{bands:[
  {id:'new',label:'After 16 November 2025: £4 a month',amount:4},
  {id:'mid',label:'12 August 2024 to 15 November 2025: £3 a month',amount:3,pre:true},
  {id:'old',label:'Before 12 August 2024, still in contract: CPI plus 3.7%',amount:null,pre:true,pct:true,why:'TalkTalk applies CPI plus 3.7% to contracts from before 12 August 2024 that are still in contract. This page does not publish a 2027 CPI figure, so a pound total cannot be calculated.'},
  {id:'oot',label:'Before 12 August 2024, out of contract: £4 a month',amount:4,pre:true,oot:true}
 ]},
 vodafone:{bands:[
  {id:'new',label:'Home broadband: £3.50 a month on 1 April 2027',amount:3.5}
 ]},
 three:{bands:[
  {id:'new',label:'Joined or upgraded on or after 9 November 2025: £3.50 a month',amount:3.5},
  {id:'mid',label:'8 September 2024 to 8 November 2025: £2 a month',amount:2,pre:true}
 ]},
 sky:{bands:[
  {id:'new',label:'2027 rise not announced',amount:null,unfixed:true,why:'Sky has not announced a 2027 broadband rise. In 2026 most broadband customers saw £3 a month more.'}
 ],unfixed:true}
};
var MOB={
 none:{plans:[{id:'none',label:'No mobile',amount:0}],bands:[{id:'none',label:'No mobile'}]},
 ee:{plans:[
  {id:'sim',label:'SIM-only or airtime: £2.50 a month',amount:2.5},
  {id:'handset',label:'Handset plan: £4 a month',amount:4},
  {id:'device',label:'Connected device: £1.50 a month',amount:1.5}
 ],bands:[
  {id:'new',label:'SIM-only from 31 July 2025, or handset from 10 September 2024'}
 ]},
 o2:{plans:[
  {id:'voice',label:'Voice airtime plan: £2.50 a month',amount:2.5},
  {id:'data',label:'Data-only or smartwatch: 75p a month',amount:0.75}
 ],bands:[
  {id:'new',label:'April 2027 airtime rise'}
 ]},
 vodafone:{plans:[
  {id:'airtime',label:'Airtime or data plan: £2.50 a month',amount:2.5},
  {id:'basics',label:'Basics plan: £1.50 a month',amount:1.5}
 ],bands:[
  {id:'new',label:'1 April 2027 rise'}
 ]},
 three:{plans:[
  {id:'low',label:'Up to 4GB',amountNew:1.8,amountOld:1},
  {id:'mid',label:'5GB to 99GB',amountNew:1.9,amountOld:1.25},
  {id:'high',label:'100GB or more',amountNew:2.3,amountOld:1.5}
 ],bands:[
  {id:'new',label:'Joined or upgraded on or after 9 November 2025'},
  {id:'old',label:'8 September 2024 to 8 November 2025',pre:true}
 ]},
 tesco:{plans:[
  {id:'any',label:'Amount set at the point of sale',amount:null,unknown:true,why:'Tesco Mobile sets the April 2027 rise in pounds and pence at the point of sale. Clubcard Price deals are frozen for the minimum contract period.'}
 ],bands:[
  {id:'new',label:'Check the rise written on your contract'}
 ]},
 sky:{plans:[
  {id:'any',label:'2027 rise not announced',amount:null,unfixed:true,why:'Sky Mobile has not announced a 2027 rise. Most customers saw £1.50 a month more from 14 February 2026.'}
 ],bands:[
  {id:'new',label:'Usually February: 2027 figure not announced'}
 ],unfixed:true}
};
function el(id){return document.getElementById(id)}
function gbp(n){
 var x=Math.round(n*100)/100;
 return '\u00a3'+(Math.abs(x-Math.round(x))<0.001?String(Math.round(x)):x.toFixed(2));
}
function fill(sel,items,keep){
 var html='',i,cur=keep&&sel.value;
 for(i=0;i<items.length;i++){
  html+='<option value="'+items[i].id+'">'+items[i].label+'<'+'/option>';
 }
 sel.innerHTML=html;
 sel.disabled=!items.length||(items.length===1&&items[0].id==='none');
 if(cur){
  for(i=0;i<items.length;i++){if(items[i].id===cur){sel.value=cur;break}}
 }
}
function find(items,id){
 var i;for(i=0;i<items.length;i++){if(items[i].id===id)return items[i]}
 return items[0];
}
function pickPre(items){
 var i;for(i=0;i<items.length;i++){if(items[i].pre)return items[i].id}
 return items[0].id;
}
function syncBands(fromToggle){
 var bb=el('pr27-bb').value,mob=el('pr27-mob').value,pre=el('pr27-pre2025').checked;
 var bbBands=BB[bb].bands,mobBands=MOB[mob].bands;
 fill(el('pr27-bb-band'),bbBands,!fromToggle);
 fill(el('pr27-mob-band'),mobBands,!fromToggle);
 el('pr27-bb-band').disabled=(bb==='none');
 el('pr27-mob-band').disabled=(mob==='none');
 if(fromToggle&&pre){
  el('pr27-bb-band').value=pickPre(bbBands);
  el('pr27-mob-band').value=pickPre(mobBands);
 }
 if(bb==='talktalk'&&el('pr27-oot').checked&&(pre||el('pr27-bb-band').value==='old')){
  el('pr27-bb-band').value='oot';
 }
 if(bb==='talktalk'&&!el('pr27-oot').checked&&el('pr27-bb-band').value==='oot'){
  el('pr27-bb-band').value=pre?'old':'mid';
 }
 var plans=MOB[mob].plans,planSel=el('pr27-plan'),labels=[],i,band=find(mobBands,el('pr27-mob-band').value);
 for(i=0;i<plans.length;i++){
  var amt=plans[i].amount;
  if(mob==='three'){amt=(band&&band.id==='old')?plans[i].amountOld:plans[i].amountNew}
  labels.push({id:plans[i].id,label:plans[i].label+(amt!=null&&mob==='three'?': '+gbp(amt)+' a month':'')});
 }
 fill(planSel,labels,true);
 planSel.disabled=(mob==='none');
}
function calc(){
 var bb=el('pr27-bb').value,mob=el('pr27-mob').value;
 var bbBand=find(BB[bb].bands,el('pr27-bb-band').value);
 var mobBand=find(MOB[mob].bands,el('pr27-mob-band').value);
 var plan=find(MOB[mob].plans,el('pr27-plan').value);
 var sims=parseInt(el('pr27-sims').value,10)||1;
 var oot=el('pr27-oot').checked,pre=el('pr27-pre2025').checked;
 var month=0,known=true,notes=[],unfixed=false,pct=false;
 if(bb!=='none'){
  if(bbBand.amount==null){known=false;if(bbBand.why)notes.push(bbBand.why)}
  else month+=bbBand.amount;
  if(bbBand.unfixed||BB[bb].unfixed)unfixed=true;
  if(bbBand.pct)pct=true;
 }
 if(mob!=='none'){
  var each=plan.amount;
  if(mob==='three')each=(mobBand&&mobBand.id==='old')?plan.amountOld:plan.amountNew;
  if(each==null){known=false;if(plan.why)notes.push(plan.why)}
  else month+=each*sims;
  if(plan.unfixed||MOB[mob].unfixed)unfixed=true;
 }
 if(bb==='none'&&mob==='none'){
  el('pr27-month').textContent='\u00a30';
  el('pr27-year').textContent='\u00a30';
  el('pr27-note').textContent='Choose a broadband or mobile provider to see the April 2027 rise. Ofcom lets you leave without an exit fee if you are out of your minimum term, or if the rise was not set out in your contract.';
  el('pr27-extra').textContent='';
  return;
 }
 el('pr27-month').textContent=known?gbp(month)+' a month':(month?gbp(month)+' a month known':'Cannot total yet');
 el('pr27-year').textContent=known?gbp(month*12)+' a year':(month?gbp(month*12)+' a year known':'Cannot total yet');
 var note;
 if(oot){
  note='You are out of your minimum term, so you can switch without paying an exit fee.';
 }else if(unfixed){
  note='This rise is not fixed in the contract as a 2027 pounds and pence amount, so Ofcom gives you 30 days to leave without exit fees after you are told of the rise.';
 }else if(pct){
  note='This older contract may still carry an inflation-linked rise. If the contract does not set out how much the price can rise, Ofcom gives you 30 days to leave without exit fees.';
 }else{
  note='A rise that was set out in your contract does not usually let you leave early without a fee. Once the minimum term ends you can switch without an exit fee.';
 }
 if(pre&&!pct){
  notes.push('Contracts signed before 17 January 2025 may still carry inflation-linked rises. Check the date and the rise on your contract summary.');
 }
 el('pr27-note').textContent=note;
 el('pr27-extra').textContent=notes.join(' ');
}
function onProv(){syncBands(false);calc()}
function onToggle(){syncBands(true);calc()}
el('pr27-bb').addEventListener('change',onProv);
el('pr27-mob').addEventListener('change',onProv);
el('pr27-bb-band').addEventListener('change',calc);
el('pr27-mob-band').addEventListener('change',function(){syncBands(false);calc()});
el('pr27-plan').addEventListener('change',calc);
el('pr27-sims').addEventListener('change',calc);
el('pr27-pre2025').addEventListener('change',onToggle);
el('pr27-oot').addEventListener('change',function(){syncBands(false);calc()});
syncBands(false);calc();
})();
</script>
</section>'''


# Above-the-fold live UK affiliate alternative tables for top unmonetised pages
# and regional hubs. Every link below is a verified live paying UK partner
# audited 20 December 2026. Uses .cmp and .tbtn with data-partner so /_c logs
# pos=tbtn:1..3 automatically.
ABOVE_FOLD_ALTERNATIVES = {
    'motors-co-uk-cars-for-sale': {
        'heading': 'Compare UK car insurance and breakdown cover before you buy',
        'note': 'Checked 20 Dec 2026. Motors.co.uk has no comparison fee, so these are live UK motoring partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and LittleBox telematics UK car cover.', 'MultiCar & telematics', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
            ('MyMoneyComparison Breakdown', 'Compare UK roadside, home start and national recovery policies.', 'UK breakdown quotes', 'https://www.awin1.com/cread.php?s=3147858&v=22605&q=408848&r=1384599', 'mymoneycomparison-breakdown', 'Compare cover'),
        ],
    },
    'john-lewis-televisions': {
        'heading': 'Compare live UK TV retailers',
        'note': 'Checked 20 Dec 2026. We may earn a commission if you buy through these live UK TV partners at no extra cost to you.',
        'rows': [
            ('LG UK Televisions', 'Direct UK OLED, QNED and 4K TV deals from LG UK.', 'Direct UK store', 'https://lgelec.prf.hn/click/camref:1011l5haSW/creativeref:1101l81587', 'lg-uk-televisions-partnerize', 'View LG TVs'),
            ('Amazon UK Televisions', 'Wide UK range of 4K, QLED and OLED TVs with Prime delivery.', 'UK range & delivery', 'https://amzn.to/42B1OpV', 'amazon-uk-televisions-assoc', 'Shop Amazon TVs'),
        ],
    },
    'cars-for-sale': {
        'heading': 'Compare UK car insurance and breakdown cover before you buy',
        'note': 'Checked 24 Dec 2026. Compare live UK car insurance and breakdown partners below; we may earn commission at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and LittleBox telematics UK car cover.', 'MultiCar & telematics', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
            ('MyMoneyComparison Breakdown', 'Compare UK roadside, home start and national recovery policies.', 'UK breakdown quotes', 'https://www.awin1.com/cread.php?s=3147858&v=22605&q=408848&r=1384599', 'mymoneycomparison-breakdown', 'Compare cover'),
        ],
    },
    'new-cars': {
        'heading': 'Compare UK car insurance and GAP cover for a new car',
        'note': 'Checked 24 Dec 2026. Compare live UK car insurance and GAP excess cover partners below; we may earn commission at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and EV-ready UK car cover.', 'MultiCar & EV cover', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
            ('Bettersafe.com', 'GAP insurance, private car excess and pothole cover options.', 'GAP & excess cover', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'sell-your-car': {
        'heading': 'Compare UK car insurance and breakdown cover for your next car',
        'note': 'Checked 24 Dec 2026. Switching cars? Compare live UK car insurance and breakdown partners below; we may earn commission at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and LittleBox telematics UK car cover.', 'MultiCar & telematics', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
            ('Bettersafe.com', 'Private car excess, pothole and GAP insurance add-ons for UK drivers.', 'Excess & GAP cover', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'servicing': {
        'heading': 'Compare live UK car servicing and parts partners',
        'note': 'Checked 24 Dec 2026. Compare MOT, car servicing and replacement parts through our live UK partners; we may earn commission at no extra cost to you.',
        'rows': [
            ('Book My Garage', 'Compare instant MOT and car service prices across 9,000+ UK garages.', '9,000+ UK garages', 'https://www.awin1.com/awclick.php?mid=68338&id=1384599', 'book-my-garage-awin', 'Compare garages'),
            ('AUTODOC UK', 'Service kits, oil filters, brake pads and OEM parts delivered across the UK.', 'UK car parts', 'https://assets.ikhnaie.link/click.html?wglinkid=5509178&wgcampaignid=122991&js=0', 'autodoc', 'Shop car parts'),
            ('OnlineCARPARTS UK', 'Online catalogue of replacement UK car parts and service consumables.', 'Replacement parts', 'https://assets.ikhnaie.link/click.html?wglinkid=5523008&wgcampaignid=122991&js=0', 'onlinecarparts', 'Browse parts'),
        ],
    },
    'hpi-checks': {
        'heading': 'Compare UK car insurance and breakdown cover after your check',
        'note': 'Checked 24 Dec 2026. Compare live UK car insurance and breakdown partners below; we may earn commission at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('QDOS Breakdown', 'UK breakdown cover for roadside assistance, national recovery and home start.', 'UK breakdown cover', 'https://www.awin1.com/awclick.php?mid=5441&id=1384599', 'qdos-breakdown-awin', 'Check QDOS'),
            ('Bettersafe.com', 'Private car excess, GAP and roadside assistance insurance options.', 'Excess & GAP cover', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'vehicle-inspections': {
        'heading': 'Compare UK breakdown and car insurance before you buy',
        'note': 'Checked 24 Dec 2026. Compare live UK breakdown and car insurance partners below; we may earn commission at no extra cost to you.',
        'rows': [
            ('QDOS Breakdown', 'UK breakdown cover for roadside assistance, national recovery and home start.', 'UK breakdown cover', 'https://www.awin1.com/awclick.php?mid=5441&id=1384599', 'qdos-breakdown-awin', 'Check QDOS'),
            ('MyMoneyComparison Breakdown', 'Compare UK breakdown policies side by side.', 'Compare policies', 'https://www.awin1.com/cread.php?s=3147858&v=22605&q=408848&r=1384599', 'mymoneycomparison-breakdown', 'Compare cover'),
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers for your next car.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
        ],
    },
    'ats-euromaster-servicing': {
        'heading': 'Compare live UK car servicing and parts alternatives',
        'note': 'Checked 23 Dec 2026. ATS Euromaster closed servicing on 1 May 2026, so these are live UK motoring partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('Book My Garage', 'Compare instant MOT and car service prices across 9,000+ UK garages.', '9,000+ UK garages', 'https://www.awin1.com/awclick.php?mid=68338&id=1384599', 'book-my-garage-awin', 'Compare garages'),
            ('AUTODOC UK', 'Service kits, oil filters, brake pads and OEM parts delivered across the UK.', 'UK car parts', 'https://assets.ikhnaie.link/click.html?wglinkid=5509178&wgcampaignid=122991&js=0', 'autodoc', 'Shop car parts'),
            ('OnlineCARPARTS UK', 'Online catalogue of replacement UK car parts and service consumables.', 'Replacement parts', 'https://assets.ikhnaie.link/click.html?wglinkid=5523008&wgcampaignid=122991&js=0', 'onlinecarparts', 'Browse parts'),
        ],
    },
    'parkers-cars-for-sale': {
        'heading': 'Compare UK car insurance and breakdown cover before you buy',
        'note': 'Checked 23 Dec 2026. Parkers has no active affiliate programme with us, so these are live UK motoring partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and LittleBox telematics UK car cover.', 'MultiCar & telematics', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
            ('MyMoneyComparison Breakdown', 'Compare UK roadside, home start and national recovery policies.', 'UK breakdown quotes', 'https://www.awin1.com/cread.php?s=3147858&v=22605&q=408848&r=1384599', 'mymoneycomparison-breakdown', 'Compare cover'),
        ],
    },
    'the-aa-van-insurance-review': {
        'heading': 'Compare live UK van insurance alternatives',
        'note': 'Checked 23 Dec 2026. The AA van insurance has no active affiliate programme with us, so these are live UK van cover partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Van Insurance', 'Compare UK van insurance quotes across multiple specialist brokers in one form.', 'UK van brokers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-002&type=van', 'quotezone-van', 'Compare quotes'),
            ('Admiral Van Insurance', 'UK van cover with multi-vehicle discounts and optional breakdown add-ons.', 'UK van cover', 'https://r.admiral.com/andrewk-3110', 'admiral-van', 'Get a quote'),
            ('Bettersafe.com', 'Commercial vehicle excess, GAP and roadside assistance insurance options.', 'Van excess & GAP', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'byd-new-cars': {
        'heading': 'Compare UK car insurance and GAP cover before you buy',
        'note': 'Checked 23 Dec 2026. BYD has no active affiliate programme with us, so these are live UK motoring partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and EV-ready UK car cover.', 'MultiCar & EV cover', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
            ('Bettersafe.com', 'GAP insurance, private car excess and pothole cover options.', 'GAP & excess cover', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'honda-new-cars': {
        'heading': 'Compare UK car insurance and GAP cover before you buy',
        'note': 'Checked 23 Dec 2026. Honda has no active affiliate programme with us, so these are live UK motoring partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and LittleBox telematics UK car cover.', 'MultiCar & telematics', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
            ('Bettersafe.com', 'GAP insurance, private car excess and pothole cover options.', 'GAP & excess cover', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'kwik-fit-servicing': {
        'jump': 'Compare MOT and service prices at other UK garages before you book Kwik Fit',
        'heading': 'Compare live UK car servicing and parts alternatives',
        'note': 'Checked 20 Dec 2026. We may earn a commission if you book or order through these UK partners at no extra cost to you.',
        'rows': [
            ('Book My Garage', 'Compare instant MOT and car service prices across 9,000+ UK garages.', '9,000+ UK garages', 'https://www.awin1.com/awclick.php?mid=68338&id=1384599', 'book-my-garage-awin', 'Compare garages'),
            ('AUTODOC UK', 'Service kits, oil filters, brake pads and OEM parts delivered across the UK.', 'UK car parts', 'https://assets.ikhnaie.link/click.html?wglinkid=5509178&wgcampaignid=122991&js=0', 'autodoc', 'Shop car parts'),
            ('BuyCarParts UK', 'Replacement service parts and filters for UK makes and models.', 'UK service parts', 'https://assets.ikhnaie.link/click.html?wglinkid=5514058&wgcampaignid=122991&js=0', 'buycarparts', 'Check parts'),
        ],
    },
    'barclays-personal-loan': {
        'heading': 'Compare a live UK personal loan broker alternative',
        'note': 'Checked 20 Dec 2026. Soft-search eligibility check available; we may earn a commission at no extra cost to you.',
        'rows': [
            ('Loan.co.uk', 'UK credit broker comparing personal and homeowner loan options across multiple lenders.', 'Multi-lender broker', 'https://www.awin1.com/awclick.php?mid=18915&id=1384599', 'loan-co-uk-personal-loan', 'Check loans'),
        ],
    },
    'santander-personal-loan': {
        'heading': 'Compare a live UK personal loan broker alternative',
        'note': 'Checked 23 Dec 2026. Santander has no active affiliate programme with us; soft-search eligibility check available through this UK broker and we may earn a commission at no extra cost to you.',
        'rows': [
            ('Loan.co.uk', 'UK credit broker comparing personal and homeowner loan options across multiple lenders.', 'Multi-lender broker', 'https://www.awin1.com/awclick.php?mid=18915&id=1384599', 'loan-co-uk-personal-loan', 'Check loans'),
        ],
    },
    'natwest-personal-loan': {
        'heading': 'Compare a live UK personal loan broker alternative',
        'note': 'Checked 23 Dec 2026. NatWest has no active affiliate programme with us; soft-search eligibility check available through this UK broker and we may earn a commission at no extra cost to you.',
        'rows': [
            ('Loan.co.uk', 'UK credit broker comparing personal and homeowner loan options across multiple lenders.', 'Multi-lender broker', 'https://www.awin1.com/awclick.php?mid=18915&id=1384599', 'loan-co-uk-personal-loan', 'Check loans'),
        ],
    },
    'carmoola-car-finance': {
        'heading': 'Compare a live UK personal loan alternative for buying a car',
        'note': 'Checked 23 Dec 2026. Carmoola has no active affiliate programme with us; compare unsecured personal loan options across UK lenders and we may earn a commission at no extra cost to you.',
        'rows': [
            ('Loan.co.uk', 'UK credit broker comparing personal loan options across multiple lenders for car purchases.', 'Multi-lender broker', 'https://www.awin1.com/awclick.php?mid=18915&id=1384599', 'loan-co-uk-personal-loan', 'Check loans'),
        ],
    },
    'tesco-bank-personal-loan': {
        'heading': 'Compare a live UK personal loan broker alternative',
        'note': 'Checked 23 Dec 2026. Tesco Bank has no active affiliate programme with us; soft-search eligibility check available through this UK broker and we may earn a commission at no extra cost to you.',
        'rows': [
            ('Loan.co.uk', 'UK credit broker comparing personal and homeowner loan options across multiple lenders.', 'Multi-lender broker', 'https://www.awin1.com/awclick.php?mid=18915&id=1384599', 'loan-co-uk-personal-loan', 'Check loans'),
        ],
    },
    'compare-uk-loans': {
        'heading': 'Compare live UK personal loan options across multiple lenders',
        'note': 'Checked 23 Dec 2026. Compare personal and homeowner loan options through a UK credit broker; we may earn a commission at no extra cost to you.',
        'rows': [
            ('Loan.co.uk', 'UK credit broker comparing personal and homeowner loan options across multiple lenders.', 'Multi-lender broker', 'https://www.awin1.com/awclick.php?mid=18915&id=1384599', 'loan-co-uk-personal-loan', 'Check loans'),
        ],
    },
    'car-finance': {
        'heading': 'Compare a live UK personal loan alternative for buying a car',
        'note': 'Checked 23 Dec 2026. Compare unsecured personal loan options across UK lenders for buying a car; we may earn a commission at no extra cost to you.',
        'rows': [
            ('Loan.co.uk', 'UK credit broker comparing personal loan options across multiple lenders for car purchases.', 'Multi-lender broker', 'https://www.awin1.com/awclick.php?mid=18915&id=1384599', 'loan-co-uk-personal-loan', 'Check loans'),
        ],
    },
    'aa-vehicle-inspections': {
        'heading': 'Compare UK breakdown and car insurance before you buy',
        'note': 'Checked 20 Dec 2026. We may earn a commission from these UK motoring partners at no extra cost to you.',
        'rows': [
            ('QDOS Breakdown', 'UK breakdown cover for roadside assistance, national recovery and home start.', 'UK breakdown cover', 'https://www.awin1.com/awclick.php?mid=5441&id=1384599', 'qdos-breakdown-awin', 'Check QDOS'),
            ('MyMoneyComparison Breakdown', 'Compare UK breakdown policies side by side.', 'Compare policies', 'https://www.awin1.com/cread.php?s=3147858&v=22605&q=408848&r=1384599', 'mymoneycomparison-breakdown', 'Compare cover'),
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers for your next car.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
        ],
    },
    'ats-euromaster-tyres': {
        'heading': 'Compare a live UK online tyre alternative',
        'note': 'Checked 20 Dec 2026. We may earn a commission if you order through this UK partner at no extra cost to you.',
        'rows': [
            ('Tyres.net UK', 'Compare budget, mid-range and premium car tyres online with UK delivery.', 'Online UK tyres', 'https://www.awin1.com/cread.php?s=3743866&v=12715&q=501196&r=1384599', 'tyres-net', 'Compare tyres'),
        ],
    },
    'black-circles-tyres': {
        'heading': 'Compare a live UK online tyre alternative',
        'note': 'Checked 22 Dec 2026. Blackcircles has no active affiliate programme with us, so here is a live UK tyre partner we may earn commission from at no extra cost to you.',
        'rows': [
            ('Tyres.net UK', 'Compare budget, mid-range and premium car tyres online with UK delivery.', 'Online UK tyres', 'https://www.awin1.com/cread.php?s=3743866&v=12715&q=501196&r=1384599', 'tyres-net', 'Compare tyres'),
        ],
    },
    'kwik-fit-tyres': {
        'heading': 'Compare a live UK online tyre alternative',
        'note': 'Checked 22 Dec 2026. Kwik Fit has no active affiliate programme with us, so here is a live UK tyre partner we may earn commission from at no extra cost to you.',
        'rows': [
            ('Tyres.net UK', 'Compare budget, mid-range and premium car tyres online with UK delivery.', 'Online UK tyres', 'https://www.awin1.com/cread.php?s=3743866&v=12715&q=501196&r=1384599', 'tyres-net', 'Compare tyres'),
        ],
    },
    'cazoo-cars-for-sale': {
        'heading': 'Compare UK car insurance and breakdown cover before you buy',
        'note': 'Checked 22 Dec 2026. Cazoo has no active affiliate programme with us, so these are live UK motoring partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and LittleBox telematics UK car cover.', 'MultiCar & telematics', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
            ('MyMoneyComparison Breakdown', 'Compare UK roadside, home start and national recovery policies.', 'UK breakdown quotes', 'https://www.awin1.com/cread.php?s=3147858&v=22605&q=408848&r=1384599', 'mymoneycomparison-breakdown', 'Compare cover'),
        ],
    },
    'carwow-cars-for-sale': {
        'heading': 'Compare UK car insurance and breakdown cover before you buy',
        'note': 'Checked 22 Dec 2026. Carwow has no active affiliate programme with us, so these are live UK motoring partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and LittleBox telematics UK car cover.', 'MultiCar & telematics', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
            ('MyMoneyComparison Breakdown', 'Compare UK roadside, home start and national recovery policies.', 'UK breakdown quotes', 'https://www.awin1.com/cread.php?s=3147858&v=22605&q=408848&r=1384599', 'mymoneycomparison-breakdown', 'Compare cover'),
        ],
    },
    'direct-line-car-insurance-review': {
        'heading': 'Compare live UK car insurance alternatives',
        'note': 'Checked 22 Dec 2026. Direct Line has no active affiliate programme with us, so these are live UK car insurance partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and LittleBox telematics UK car cover.', 'MultiCar & telematics', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
            ('MyMoneyComparison Breakdown', 'Compare UK roadside, home start and national recovery policies.', 'UK breakdown quotes', 'https://www.awin1.com/cread.php?s=3147858&v=22605&q=408848&r=1384599', 'mymoneycomparison-breakdown', 'Compare cover'),
        ],
    },
    'hastings-direct-car-insurance-review': {
        'heading': 'Compare live UK car insurance alternatives',
        'note': 'Checked 22 Dec 2026. Hastings Direct has no active affiliate programme with us, so these are live UK car insurance partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and LittleBox telematics UK car cover.', 'MultiCar & telematics', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
        ],
    },
    'aviva-travel-insurance-review': {
        'heading': 'Compare live UK travel insurance alternatives',
        'note': 'Checked 22 Dec 2026. Aviva has no active affiliate programme with us, so these are live UK travel insurance partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('Medical Travel Compared', 'Compare UK travel insurance quotes, including pre-existing medical conditions.', 'Medical & standard', 'https://www.awin1.com/cread.php?awinmid=23958&awinaffid=1384599', 'medical-travel-compared', 'Compare quotes'),
            ('Coverwise.co.uk', 'Single-trip and annual multi-trip UK travel cover with optional extras.', 'Single & annual', 'https://www.awin1.com/cread.php?s=262777&v=3622&q=125415&r=1384599', 'coverwise-travel-insurance', 'Check Coverwise'),
        ],
    },
    'lv-home-insurance-review': {
        'heading': 'Compare a live UK home insurance alternative',
        'note': 'Checked 22 Dec 2026. LV= has no active affiliate programme with us, so here is a live UK home insurance partner we may earn commission from at no extra cost to you.',
        'rows': [
            ('Admiral Home Insurance', 'Buildings, contents and combined UK home cover with multi-policy options.', 'UK home cover', 'https://prf.hn/l/BJGA2ko/', 'admiral-home-insurance-review', 'Get a quote'),
        ],
    },
    'john-lewis-home-insurance-review': {
        'heading': 'Compare a live UK home insurance alternative',
        'note': 'Checked 22 Dec 2026. John Lewis Finance has no active affiliate programme with us, so here is a live UK home insurance partner we may earn commission from at no extra cost to you.',
        'rows': [
            ('Admiral Home Insurance', 'Buildings, contents and combined UK home cover with multi-policy options.', 'UK home cover', 'https://prf.hn/l/BJGA2ko/', 'admiral-home-insurance-review', 'Get a quote'),
        ],
    },
    'rac-vehicle-inspections': {
        'heading': 'Compare UK breakdown and car insurance before you buy',
        'note': 'Checked 22 Dec 2026. RAC has no active affiliate programme with us, so these are live UK motoring partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QDOS Breakdown', 'UK breakdown cover for roadside assistance, national recovery and home start.', 'UK breakdown cover', 'https://www.awin1.com/awclick.php?mid=5441&id=1384599', 'qdos-breakdown-awin', 'Check QDOS'),
            ('MyMoneyComparison Breakdown', 'Compare UK breakdown policies side by side.', 'Compare policies', 'https://www.awin1.com/cread.php?s=3147858&v=22605&q=408848&r=1384599', 'mymoneycomparison-breakdown', 'Compare cover'),
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers for your next car.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
        ],
    },
    'start-rescue-breakdown-insurance-review': {
        'heading': 'Compare live UK breakdown cover alternatives',
        'note': 'Checked 22 Dec 2026. Start Rescue has no active affiliate programme with us, so these are live UK breakdown partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QDOS Breakdown', 'UK breakdown cover for roadside assistance, national recovery and home start.', 'UK breakdown cover', 'https://www.awin1.com/awclick.php?mid=5441&id=1384599', 'qdos-breakdown-awin', 'Check QDOS'),
            ('MyMoneyComparison Breakdown', 'Compare UK breakdown policies side by side.', 'Compare policies', 'https://www.awin1.com/cread.php?s=3147858&v=22605&q=408848&r=1384599', 'mymoneycomparison-breakdown', 'Compare cover'),
        ],
    },
    'mr-clutch-servicing': {
        'heading': 'Compare live UK car servicing and parts alternatives',
        'note': 'Checked 22 Dec 2026. Mr Clutch has no active affiliate programme with us, so these are live UK partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('Book My Garage', 'Compare instant MOT and car service prices across 9,000+ UK garages.', '9,000+ UK garages', 'https://www.awin1.com/awclick.php?mid=68338&id=1384599', 'book-my-garage-awin', 'Compare garages'),
            ('AUTODOC UK', 'Service kits, oil filters, brake pads and OEM parts delivered across the UK.', 'UK car parts', 'https://assets.ikhnaie.link/click.html?wglinkid=5509178&wgcampaignid=122991&js=0', 'autodoc', 'Shop car parts'),
            ('BuyCarParts UK', 'Replacement service parts and filters for UK makes and models.', 'UK service parts', 'https://assets.ikhnaie.link/click.html?wglinkid=5514058&wgcampaignid=122991&js=0', 'buycarparts', 'Check parts'),
        ],
    },
    'formula-one-autocentres-servicing': {
        'heading': 'Compare live UK car servicing and parts alternatives',
        'note': 'Checked 22 Dec 2026. Formula One Autocentres has no active affiliate programme with us, so these are live UK partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('Book My Garage', 'Compare instant MOT and car service prices across 9,000+ UK garages.', '9,000+ UK garages', 'https://www.awin1.com/awclick.php?mid=68338&id=1384599', 'book-my-garage-awin', 'Compare garages'),
            ('AUTODOC UK', 'Service kits, oil filters, brake pads and OEM parts delivered across the UK.', 'UK car parts', 'https://assets.ikhnaie.link/click.html?wglinkid=5509178&wgcampaignid=122991&js=0', 'autodoc', 'Shop car parts'),
            ('BuyCarParts UK', 'Replacement service parts and filters for UK makes and models.', 'UK service parts', 'https://assets.ikhnaie.link/click.html?wglinkid=5514058&wgcampaignid=122991&js=0', 'buycarparts', 'Check parts'),
        ],
    },
    'british-gas-plumbing-insurance': {
        'heading': 'Compare live UK plumbing and boiler cover alternatives',
        'note': 'Checked 24 Dec 2026. British Gas has no active affiliate programme with us, so these are live UK home emergency partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('Smart Cover', 'UK boiler, heating, plumbing and home emergency insurance plans.', 'Home emergency', 'https://www.awin1.com/cread.php?s=3049408&v=25007&q=428988&r=1384599', 'smart-cover-plumbing-insurance', 'Check Smart Cover'),
            ('YourRepair', 'UK boiler, plumbing and appliance cover plans with nationwide engineers.', 'Boiler & plumbing', 'https://www.awin1.com/cread.php?awinmid=12343&awinaffid=1384599', 'yourrepair', 'Check YourRepair'),
            ('Checkatrade', 'Find a vetted local tradesperson through Checkatrade.', 'Local tradespeople', 'https://clk.omgt1.com/?PID=56328&AID=515880', 'checkatrade-optimise', 'Find a tradesperson'),
        ],
    },
    'homeserve-plumbing-insurance': {
        'heading': 'Compare live UK plumbing and boiler cover alternatives',
        'note': 'Checked 24 Dec 2026. HomeServe has no active affiliate programme with us, so these are live home emergency partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('Smart Cover', 'UK boiler, heating, plumbing and home emergency insurance plans.', 'Home emergency', 'https://www.awin1.com/cread.php?s=3049408&v=25007&q=428988&r=1384599', 'smart-cover-plumbing-insurance', 'Check Smart Cover'),
            ('YourRepair', 'UK boiler, plumbing and appliance cover plans with nationwide engineers.', 'Boiler & plumbing', 'https://www.awin1.com/cread.php?awinmid=12343&awinaffid=1384599', 'yourrepair', 'Check YourRepair'),
            ('Checkatrade', 'Find a vetted local tradesperson through Checkatrade.', 'Local tradespeople', 'https://clk.omgt1.com/?PID=56328&AID=515880', 'checkatrade-optimise', 'Find a tradesperson'),
        ],
    },
    'axa-home-insurance-review': {
        'heading': 'Compare live UK home insurance alternatives',
        'note': 'Checked 22 Dec 2026. AXA has no active affiliate programme with us, so these are live home insurance partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('Admiral Home Insurance', 'Buildings, contents and combined UK home cover with multi-policy options.', 'UK home cover', 'https://prf.hn/l/BJGA2ko/', 'admiral-home-insurance-review', 'Get a quote'),
            ('Bettersafe.com', 'Home excess insurance to help cover policy excess costs on UK claims.', 'Home excess cover', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'aviva-car-insurance-review': {
        'heading': 'Compare live UK car insurance alternatives',
        'note': 'Checked 22 Dec 2026. Aviva has no active affiliate programme with us, so these are live car insurance partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and LittleBox telematics UK car cover.', 'MultiCar & telematics', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
            ('Bettersafe.com', 'Private car excess, pothole and GAP insurance add-ons for UK drivers.', 'Excess & GAP cover', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'insuremore-travel-insurance-review': {
        'heading': 'Compare live UK travel insurance alternatives',
        'note': 'Checked 22 Dec 2026. Insuremore has no active affiliate programme with us, so these are live travel insurance partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('Medical Travel Compared', 'Compare UK travel insurance quotes, including pre-existing medical conditions.', 'Medical & standard', 'https://www.awin1.com/cread.php?awinmid=23958&awinaffid=1384599', 'medical-travel-compared', 'Compare quotes'),
            ('Coverwise.co.uk', 'Single-trip and annual multi-trip UK travel cover with optional extras.', 'Single & annual', 'https://www.awin1.com/cread.php?s=262777&v=3622&q=125415&r=1384599', 'coverwise-travel-insurance', 'Check Coverwise'),
            ('Bettersafe.com', 'UK travel insurance and single-trip or annual car hire excess cover.', 'Travel & hire excess', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'voyager-travel-insurance-review': {
        'heading': 'Compare live UK travel insurance alternatives',
        'note': 'Checked 22 Dec 2026. Voyager has no active affiliate programme with us, so these are live travel insurance partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('Medical Travel Compared', 'Compare UK travel insurance quotes, including pre-existing medical conditions.', 'Medical & standard', 'https://www.awin1.com/cread.php?awinmid=23958&awinaffid=1384599', 'medical-travel-compared', 'Compare quotes'),
            ('Coverwise.co.uk', 'Single-trip and annual multi-trip UK travel cover with optional extras.', 'Single & annual', 'https://www.awin1.com/cread.php?s=262777&v=3622&q=125415&r=1384599', 'coverwise-travel-insurance', 'Check Coverwise'),
            ('Bettersafe.com', 'UK travel insurance and single-trip or annual car hire excess cover.', 'Travel & hire excess', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'compare-your-travel-insurance': {
        'heading': 'Compare live UK travel insurance alternatives',
        'note': 'Checked 22 Dec 2026. Compare Your Travel Insurance has no active affiliate programme with us, so these are live travel insurance partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('Medical Travel Compared', 'Compare UK travel insurance quotes, including pre-existing medical conditions.', 'Medical & standard', 'https://www.awin1.com/cread.php?awinmid=23958&awinaffid=1384599', 'medical-travel-compared', 'Compare quotes'),
            ('Coverwise.co.uk', 'Single-trip and annual multi-trip UK travel cover with optional extras.', 'Single & annual', 'https://www.awin1.com/cread.php?s=262777&v=3622&q=125415&r=1384599', 'coverwise-travel-insurance', 'Check Coverwise'),
            ('Bettersafe.com', 'UK travel insurance and single-trip or annual car hire excess cover.', 'Travel & hire excess', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'clickmechanic': {
        'heading': 'Compare live UK car servicing and parts alternatives',
        'note': 'Checked 22 Dec 2026. ClickMechanic has no active affiliate programme with us, so these are live car servicing and parts partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('Book My Garage', 'Compare instant MOT and car service prices across 9,000+ UK garages.', '9,000+ UK garages', 'https://www.awin1.com/awclick.php?mid=68338&id=1384599', 'book-my-garage-awin', 'Compare garages'),
            ('AUTODOC UK', 'Service kits, oil filters, brake pads and OEM parts delivered across the UK.', 'UK car parts', 'https://assets.ikhnaie.link/click.html?wglinkid=5509178&wgcampaignid=122991&js=0', 'autodoc', 'Shop car parts'),
            ('BuyCarParts UK', 'Replacement service parts and filters for UK makes and models.', 'UK service parts', 'https://assets.ikhnaie.link/click.html?wglinkid=5514058&wgcampaignid=122991&js=0', 'buycarparts', 'Check parts'),
            ('OnlineCARPARTS UK', 'Online catalogue of replacement UK car parts and service consumables.', 'Replacement parts', 'https://assets.ikhnaie.link/click.html?wglinkid=5523008&wgcampaignid=122991&js=0', 'onlinecarparts', 'Browse parts'),
        ],
    },
    'euro-car-parts-vehicle-parts': {
        'heading': 'Compare live UK car parts alternatives',
        'note': 'Checked 22 Dec 2026. Euro Car Parts has no active affiliate programme with us, so these are live UK vehicle parts partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('AUTODOC UK', 'Service kits, oil filters, brake pads and OEM parts delivered across the UK.', 'UK car parts', 'https://assets.ikhnaie.link/click.html?wglinkid=5509178&wgcampaignid=122991&js=0', 'autodoc', 'Shop car parts'),
            ('BuyCarParts UK', 'Replacement service parts and filters for UK makes and models.', 'UK service parts', 'https://assets.ikhnaie.link/click.html?wglinkid=5514058&wgcampaignid=122991&js=0', 'buycarparts', 'Check parts'),
            ('OnlineCARPARTS UK', 'Online catalogue of replacement UK car parts and service consumables.', 'Replacement parts', 'https://assets.ikhnaie.link/click.html?wglinkid=5523008&wgcampaignid=122991&js=0', 'onlinecarparts', 'Browse parts'),
        ],
    },
    'national-tyres-and-autocare-servicing': {
        'heading': 'Compare live UK tyre, servicing and parts alternatives',
        'note': 'Checked 22 Dec 2026. National Tyres and Autocare has no active affiliate programme with us, so these are live UK motoring partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('Tyres.net UK', 'Compare budget, mid-range and premium car tyres online with UK delivery.', 'Online UK tyres', 'https://www.awin1.com/cread.php?s=3743866&v=12715&q=501196&r=1384599', 'tyres-net', 'Compare tyres'),
            ('Book My Garage', 'Compare instant MOT and car service prices across 9,000+ UK garages.', '9,000+ UK garages', 'https://www.awin1.com/awclick.php?mid=68338&id=1384599', 'book-my-garage-awin', 'Compare garages'),
            ('AUTODOC UK', 'Service kits, oil filters, brake pads and OEM parts delivered across the UK.', 'UK car parts', 'https://assets.ikhnaie.link/click.html?wglinkid=5509178&wgcampaignid=122991&js=0', 'autodoc', 'Shop car parts'),
        ],
    },
    'comfort-breakdown-insurance-review': {
        'heading': 'Compare live UK breakdown cover alternatives',
        'note': 'Checked 22 Dec 2026. Comfort Breakdown has no active affiliate programme with us, so these are live UK breakdown partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QDOS Breakdown', 'UK breakdown cover for roadside assistance, national recovery and home start.', 'UK breakdown cover', 'https://www.awin1.com/awclick.php?mid=5441&id=1384599', 'qdos-breakdown-awin', 'Check QDOS'),
            ('MyMoneyComparison Breakdown', 'Compare UK breakdown policies side by side.', 'Compare policies', 'https://www.awin1.com/cread.php?s=3147858&v=22605&q=408848&r=1384599', 'mymoneycomparison-breakdown', 'Compare cover'),
            ('Bettersafe.com', 'Annual UK, European and worldwide roadside assistance insurance.', 'Roadside assistance', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'the-aa-breakdown-insurance-review': {
        'heading': 'Compare live UK breakdown cover alternatives',
        'note': 'Checked 22 Dec 2026. The AA has no active affiliate programme with us, so these are live UK breakdown partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QDOS Breakdown', 'UK breakdown cover for roadside assistance, national recovery and home start.', 'UK breakdown cover', 'https://www.awin1.com/awclick.php?mid=5441&id=1384599', 'qdos-breakdown-awin', 'Check QDOS'),
            ('MyMoneyComparison Breakdown', 'Compare UK breakdown policies side by side.', 'Compare policies', 'https://www.awin1.com/cread.php?s=3147858&v=22605&q=408848&r=1384599', 'mymoneycomparison-breakdown', 'Compare cover'),
            ('Bettersafe.com', 'Annual UK, European and worldwide roadside assistance insurance.', 'Roadside assistance', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'eversure-breakdown-insurance-review': {
        'heading': 'Compare live UK breakdown cover alternatives',
        'note': 'Checked 22 Dec 2026. Eversure has no active affiliate programme with us, so these are live UK breakdown partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QDOS Breakdown', 'UK breakdown cover for roadside assistance, national recovery and home start.', 'UK breakdown cover', 'https://www.awin1.com/awclick.php?mid=5441&id=1384599', 'qdos-breakdown-awin', 'Check QDOS'),
            ('MyMoneyComparison Breakdown', 'Compare UK breakdown policies side by side.', 'Compare policies', 'https://www.awin1.com/cread.php?s=3147858&v=22605&q=408848&r=1384599', 'mymoneycomparison-breakdown', 'Compare cover'),
            ('Bettersafe.com', 'Annual UK, European and worldwide roadside assistance insurance.', 'Roadside assistance', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'total-car-check': {
        'heading': 'Compare UK car insurance and breakdown cover before you buy',
        'note': 'Checked 22 Dec 2026. Total Car Check has no active affiliate programme with us, so these are live UK motoring partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers for your next car.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('QDOS Breakdown', 'UK breakdown cover for roadside assistance, national recovery and home start.', 'UK breakdown cover', 'https://www.awin1.com/awclick.php?mid=5441&id=1384599', 'qdos-breakdown-awin', 'Check QDOS'),
            ('Bettersafe.com', 'Private car excess, GAP and roadside assistance insurance options.', 'Excess & GAP cover', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'aa-car-check': {
        'heading': 'Compare UK car insurance and breakdown cover before you buy',
        'note': 'Checked 22 Dec 2026. AA Car Check has no active affiliate programme with us, so these are live UK motoring partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers for your next car.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('QDOS Breakdown', 'UK breakdown cover for roadside assistance, national recovery and home start.', 'UK breakdown cover', 'https://www.awin1.com/awclick.php?mid=5441&id=1384599', 'qdos-breakdown-awin', 'Check QDOS'),
            ('Bettersafe.com', 'Private car excess, GAP and roadside assistance insurance options.', 'Excess & GAP cover', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'rac-vehicle-history-check': {
        'heading': 'Compare UK car insurance and breakdown cover before you buy',
        'note': 'Checked 22 Dec 2026. RAC Vehicle History Check has no active affiliate programme with us, so these are live UK motoring partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers for your next car.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('QDOS Breakdown', 'UK breakdown cover for roadside assistance, national recovery and home start.', 'UK breakdown cover', 'https://www.awin1.com/awclick.php?mid=5441&id=1384599', 'qdos-breakdown-awin', 'Check QDOS'),
            ('Bettersafe.com', 'Private car excess, GAP and roadside assistance insurance options.', 'Excess & GAP cover', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'audi-new-cars': {
        'heading': 'Compare UK car insurance, excess and GAP cover',
        'note': 'Checked 22 Dec 2026. Audi has no active affiliate programme with us, so these are live UK motoring partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and LittleBox telematics UK car cover.', 'MultiCar & telematics', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
            ('Bettersafe.com', 'GAP insurance, private car excess and pothole cover options.', 'GAP & excess cover', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'mercedes-benz-new-cars': {
        'heading': 'Compare UK car insurance, excess and GAP cover',
        'note': 'Checked 22 Dec 2026. Mercedes-Benz has no active affiliate programme with us, so these are live UK motoring partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and LittleBox telematics UK car cover.', 'MultiCar & telematics', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
            ('Bettersafe.com', 'GAP insurance, private car excess and pothole cover options.', 'GAP & excess cover', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'nissan-new-cars': {
        'heading': 'Compare UK car insurance, excess and GAP cover',
        'note': 'Checked 22 Dec 2026. Nissan has no active affiliate programme with us, so these are live UK motoring partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and LittleBox telematics UK car cover.', 'MultiCar & telematics', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
            ('Bettersafe.com', 'GAP insurance, private car excess and pothole cover options.', 'GAP & excess cover', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
        ],
    },
    'carwow-sell-my-car': {
        'heading': 'Compare UK car insurance and breakdown cover for your next car',
        'note': 'Checked 22 Dec 2026. Carwow has no active affiliate programme with us, so these are live UK motoring partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and LittleBox telematics UK car cover.', 'MultiCar & telematics', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
            ('MyMoneyComparison Breakdown', 'Compare UK breakdown policies side by side.', 'Compare policies', 'https://www.awin1.com/cread.php?s=3147858&v=22605&q=408848&r=1384599', 'mymoneycomparison-breakdown', 'Compare cover'),
        ],
    },
    'cazoo-sell-my-car': {
        'heading': 'Compare UK car insurance and breakdown cover for your next car',
        'note': 'Checked 22 Dec 2026. Cazoo has no active affiliate programme with us, so these are live UK motoring partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and LittleBox telematics UK car cover.', 'MultiCar & telematics', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
            ('MyMoneyComparison Breakdown', 'Compare UK breakdown policies side by side.', 'Compare policies', 'https://www.awin1.com/cread.php?s=3147858&v=22605&q=408848&r=1384599', 'mymoneycomparison-breakdown', 'Compare cover'),
        ],
    },
    'satellite-internet': {
        'heading': 'Compare a live UK full-fibre broadband alternative (regional)',
        'note': 'Checked 20 Dec 2026. If your postcode can get full fibre, it is usually cheaper than satellite. We may earn a commission at no extra cost to you.',
        'rows': [
            ('Hey!Broadband', 'Regional full-fibre broadband across parts of South East, Midlands and South West England.', 'Regional full fibre', 'https://www.awin1.com/cread.php?s=3862115&v=51115&q=512156&r=1384599', 'hey-broadband-awin', 'Check postcode'),
        ],
    },
    'kayak-cheap-flights': {
        'heading': 'Compare live UK flight-deal and hotel partners',
        'note': 'Checked 24 Dec 2026. We do not have an active affiliate agreement with KAYAK. We may earn a commission from these live UK travel partners at no extra cost to you.',
        'rows': [
            ('Trip.com International Flights', 'International flight search and booking with Trip.com.', 'International flights', 'https://clk.omgt6.com/?PID=54863&AID=515880', 'trip-com-intl-flights-optimise', 'Check flights'),
            ('Trip.com Domestic Flights', 'Domestic flight search and booking with Trip.com.', 'Domestic flights', 'https://clk.omgt6.com/?PID=54870&AID=515880', 'trip-com-domestic-flights-optimise', 'Check flights'),
            ('Secret Flight Club', 'UK flight-deal alert service covering discounted return fares and mistake fares from UK airports.', 'UK cheap flight alerts', 'https://assets.ikhnaie.link/click.html?wglinkid=4151711&wgcampaignid=122991', 'secret-flight-club-webgains', 'See flight deals'),
        ],
    },
    'holiday-extras-airport-parking': {
        'heading': 'Compare live UK airport parking partners',
        'note': 'Checked 24 Dec 2026. We do not have an active affiliate agreement with Holiday Extras direct. Purple Parking is owned by Holiday Extras Limited, and we may earn a commission from these live UK partners at no extra cost to you.',
        'rows': [
            ('Purple Parking', 'Owned by Holiday Extras Limited. Covers 31 UK airports and ports, including Gatwick and Heathrow park and ride.', '31 UK airports & ports', 'https://www.awin1.com/cread.php?s=2261341&v=12028&q=348197&r=1384599', 'purple-parking-awin', 'Compare parking'),
            ('Park and Go Airport Parking', 'Booking agency covering over 70 car parks across more than 20 UK airports, including keep-your-keys options.', '20+ UK airports', 'https://assets.ikhnaie.link/click.html?wglinkid=151372&wgcampaignid=122991', 'park-and-go-webgains', 'Check prices'),
            ('Ace Airport Parking', 'Meet and Greet, Park and Ride and Business parking at Heathrow, Gatwick, Birmingham, Luton and Stansted.', '5 major UK airports', 'https://assets.ikhnaie.link/click.html?wgcampaignid=122991&wgprogramid=310404&wgtarget=https%3A%2F%2Fwww.aceairportparking.co.uk%2F', 'ace-airport-parking-webgains', 'Get a quote'),
            ('Trip.com Airport Transfer', 'Airport transfer booking with Trip.com.', 'Airport transfers', 'https://clk.omgt6.com/?PID=56396&AID=515880', 'trip-com-airport-transfer-optimise', 'Check transfers'),
        ],
    },
    'aph-airport-parking': {
        'heading': 'Compare live UK airport parking alternatives',
        'note': 'Checked 24 Dec 2026. We do not have an active affiliate agreement with APH. We may earn a commission if you book through these live UK airport parking partners at no extra cost to you.',
        'rows': [
            ('Ace Airport Parking', 'Meet and Greet, Park and Ride and Business parking at Heathrow, Gatwick, Birmingham, Luton and Stansted.', '5 major UK airports', 'https://assets.ikhnaie.link/click.html?wgcampaignid=122991&wgprogramid=310404&wgtarget=https%3A%2F%2Fwww.aceairportparking.co.uk%2F', 'ace-airport-parking-webgains', 'Get a quote'),
            ('Park and Go Airport Parking', 'Booking agency covering over 70 car parks across more than 20 UK airports, including keep-your-keys options.', '20+ UK airports', 'https://assets.ikhnaie.link/click.html?wglinkid=151372&wgcampaignid=122991', 'park-and-go-webgains', 'Check prices'),
            ('Purple Parking', 'Park and ride and meet and greet across 31 UK airports and ports, including Gatwick and Heathrow.', '31 UK airports & ports', 'https://www.awin1.com/cread.php?s=2261341&v=12028&q=348197&r=1384599', 'purple-parking-awin', 'Compare parking'),
            ('Trip.com Airport Transfer', 'Airport transfer booking with Trip.com.', 'Airport transfers', 'https://clk.omgt6.com/?PID=56396&AID=515880', 'trip-com-airport-transfer-optimise', 'Check transfers'),
        ],
    },
    'loungekey-airport-lounge': {
        'heading': 'Booking a UK airport trip? Compare parking and airport hotels',
        'note': 'Checked 23 Dec 2026. We do not have an active affiliate agreement with LoungeKey. If you are booking the rest of your UK airport trip, we may earn a commission from these live UK travel partners at no extra cost to you.',
        'rows': [
            ('Purple Parking', 'Park and ride and meet and greet across 31 UK airports and ports, including Gatwick and Heathrow.', '31 UK airports & ports', 'https://www.awin1.com/cread.php?s=2261341&v=12028&q=348197&r=1384599', 'purple-parking-awin', 'Compare parking'),
            ('Park and Go Airport Parking', 'Compare over 70 car parks across more than 20 UK airports, including keep-your-keys options.', '20+ UK airports', 'https://assets.ikhnaie.link/click.html?wglinkid=151372&wgcampaignid=122991', 'park-and-go-webgains', 'Check prices'),
            ('LateRooms.com', 'Last-minute and advance hotel stays near UK airports, cities and coastal breaks.', 'UK airport hotels', 'https://www.awin1.com/cread.php?s=3568633&v=74386&q=483185&r=1384599', 'laterooms-awin', 'Check hotel prices'),
        ],
    },
    'lebara-sim-only': {
        'heading': 'Compare UK SIM-only deals with live booking partners',
        'note': 'Checked 24 Dec 2026. We do not have an active affiliate agreement with Lebara. If you are comparing 30-day rolling or pay-monthly UK SIM-only plans, we may earn a commission from these live UK partners at no extra cost to you.',
        'rows': [
            ('Asda Mobile', '30-day rolling UK SIM-only and pay-as-you-go plans on Vodafone with no long-term lock-in.', 'SIM-only & PAYG', 'https://www.awin1.com/awclick.php?mid=6250&id=1384599', 'asda-mobile-awin', 'View SIM plans'),
            ('Mozillion', 'UK SIM-only plans on EE 5G plus new and refurbished handsets.', 'EE 5G SIMs', 'https://www.awin1.com/awclick.php?mid=31539&id=1384599', 'mozillion-awin', 'Check Mozillion'),
            ('Carphone Warehouse Contracts', 'Compare UK SIM-only and pay-monthly mobile deals across major networks.', 'UK SIMs & contracts', 'https://www.awin1.com/cread.php?s=3590051&v=2264&q=485637&r=1384599', 'carphone-warehouse-contracts-awin', 'Compare deals'),
        ],
    },
    'hostelling-international-hostels': {
        'heading': 'Compare budget UK and global stays with live partners',
        'note': 'Checked 24 Dec 2026. We do not have an active affiliate agreement with Hostelling International. If you are comparing budget stays and city breaks, we may earn a commission from these live travel partners at no extra cost to you.',
        'rows': [
            ('Trip.com Hotels', 'Hotel search and booking with Trip.com.', 'Hotels', 'https://clk.omgt6.com/?PID=54862&AID=515880', 'trip-com-hotels-optimise', 'Check hotels'),
            ('LateRooms.com', 'Last-minute and advance budget hotel stays across UK cities and coastal breaks.', 'UK budget stays', 'https://www.awin1.com/cread.php?s=3568633&v=74386&q=483185&r=1384599', 'laterooms-awin', 'Check prices'),
            ('HotelPlanner UK', 'Hotel comparison and group-rate stays across UK cities and international destinations.', 'UK & group stays', 'https://assets.ikhnaie.link/click.html?wglinkid=4680888&wgcampaignid=122991', 'hotelplanner-webgains', 'Compare stays'),
        ],
    },
    'dragonpass-airport-lounge': {
        'heading': 'Booking a UK airport trip? Compare parking and airport hotels',
        'note': 'Checked 23 Dec 2026. We do not have an active affiliate agreement with Dragonpass. If you are booking the rest of your UK airport trip, we may earn a commission from these live UK travel partners at no extra cost to you.',
        'rows': [
            ('Purple Parking', 'Park and ride and meet and greet across 31 UK airports and ports, including Gatwick and Heathrow.', '31 UK airports & ports', 'https://www.awin1.com/cread.php?s=2261341&v=12028&q=348197&r=1384599', 'purple-parking-awin', 'Compare parking'),
            ('Park and Go Airport Parking', 'Compare over 70 car parks across more than 20 UK airports, including keep-your-keys options.', '20+ UK airports', 'https://assets.ikhnaie.link/click.html?wglinkid=151372&wgcampaignid=122991', 'park-and-go-webgains', 'Check prices'),
            ('HotelPlanner UK', 'Hotel comparison and group-rate stays near UK airports and international destinations.', 'UK & global hotels', 'https://assets.ikhnaie.link/click.html?wglinkid=4680888&wgcampaignid=122991', 'hotelplanner-webgains', 'Compare hotels'),
        ],
    },
    'best-uk-airport-parking-deals': {
        'heading': 'Live UK airport parking booking partners',
        'note': 'Checked 24 Dec 2026. We may earn a commission if you book through these live UK partners at no extra cost to you.',
        'rows': [
            ('Ace Airport Parking', 'Meet and Greet, Park and Ride and Business parking at Heathrow, Gatwick, Birmingham, Luton and Stansted.', '5 major UK airports', 'https://assets.ikhnaie.link/click.html?wgcampaignid=122991&wgprogramid=310404&wgtarget=https%3A%2F%2Fwww.aceairportparking.co.uk%2F', 'ace-airport-parking-webgains', 'Get a quote'),
            ('Park and Go Airport Parking', 'Booking agency covering over 70 car parks across more than 20 UK airports, including keep-your-keys options.', '20+ UK airports', 'https://assets.ikhnaie.link/click.html?wglinkid=151372&wgcampaignid=122991', 'park-and-go-webgains', 'Check prices'),
            ('Purple Parking', 'Park and ride and meet and greet across 31 UK airports and ports, including Gatwick and Heathrow.', '31 UK airports & ports', 'https://www.awin1.com/cread.php?s=2261341&v=12028&q=348197&r=1384599', 'purple-parking-awin', 'Compare parking'),
            ('Trip.com Airport Transfer', 'Airport transfer booking with Trip.com.', 'Airport transfers', 'https://clk.omgt6.com/?PID=56396&AID=515880', 'trip-com-airport-transfer-optimise', 'Check transfers'),
        ],
    },
}

# Batch 2 (22 Dec 2026): Shopping, Telecoms/Mobile & Travel unmonetised pages
# mapped to verified live commercial UK partners (Awin, Partnerize, Amazon UK).
TV_ROWS = [
    ('LG UK Televisions', 'Direct UK OLED, QNED and 4K TV deals from LG UK.', 'Direct UK store', 'https://lgelec.prf.hn/click/camref:1011l5haSW/creativeref:1101l81587', 'lg-uk-televisions-partnerize', 'View LG TVs'),
    ('Amazon UK Televisions', 'Wide UK range of 4K, QLED and OLED TVs with Prime delivery.', 'UK range & delivery', 'https://amzn.to/42B1OpV', 'amazon-uk-televisions-assoc', 'Shop Amazon TVs'),
]
COMPUTER_ROWS = [
    ('Amazon UK Computers', 'Laptops, desktops, monitors and UK PC accessories.', 'UK range & delivery', 'https://amzn.to/44gyiXM', 'amazon-uk-computers-assoc', 'Shop computers'),
]
GAMING_ROWS = [
    ('Amazon UK Gaming', 'Consoles, headsets, controllers and PC gaming accessories.', 'UK range & delivery', 'https://amzn.to/3GvGnxO', 'amazon-uk-gaming-assoc', 'Shop gaming'),
    ('Game Over Bean Bags', 'UK gaming seating designed for console and PC setups.', 'UK gaming seating', 'https://www.awin1.com/cread.php?s=3242771&v=37282&q=447932&r=1384599', 'game-over-bean-bags-awin', 'View seating'),
]
PHONE_ROWS = [
    ('Carphone Warehouse Phones', 'UK handset deals and upgrades across major networks.', 'UK handset deals', 'https://www.awin1.com/cread.php?s=4032071&v=2264&q=528999&r=1384599', 'carphone-warehouse-phones-awin', 'Compare phones'),
    ('Mozillion', 'Buy and sell new or second-hand UK phones, plus SIM plans.', 'Buy/sell & SIMs', 'https://www.awin1.com/awclick.php?mid=31539&id=1384599', 'mozillion-awin', 'Check Mozillion'),
    ('Asda Mobile', 'UK SIM-only and pay-as-you-go mobile plans.', 'SIM-only & PAYG', 'https://www.awin1.com/awclick.php?mid=6250&id=1384599', 'asda-mobile-awin', 'View SIM plans'),
]
CONTRACT_ROWS = [
    ('Carphone Warehouse Contracts', 'Compare UK pay-monthly phone contracts and SIM-only plans.', 'UK contracts & SIMs', 'https://www.awin1.com/cread.php?s=3590051&v=2264&q=485637&r=1384599', 'carphone-warehouse-contracts-awin', 'Compare deals'),
    ('Mozillion', 'Buy and sell new or second-hand UK phones, plus SIM plans.', 'Buy/sell & SIMs', 'https://www.awin1.com/awclick.php?mid=31539&id=1384599', 'mozillion-awin', 'Check Mozillion'),
    ('Asda Mobile', 'UK SIM-only and pay-as-you-go mobile plans.', 'SIM-only & PAYG', 'https://www.awin1.com/awclick.php?mid=6250&id=1384599', 'asda-mobile-awin', 'View SIM plans'),
]
FASHION_ROWS = [
    ('Amazon UK Women\'s Fashion', 'UK clothing, footwear and everyday essentials with Prime delivery.', 'UK range & delivery', 'https://amzn.to/4jBQdwI', 'amazon-uk-womens-fashion-assoc', 'Shop fashion'),
]
BOATING_ROWS = [
    ('SamBoat UK', 'Boat rental and yacht, catamaran or motorboat holiday bookings.', 'UK & Europe boats', 'https://www.awin1.com/cread.php?s=3209902&v=32677&q=444285&r=1384599', 'samboat-uk-awin', 'Browse boats'),
]

ABOVE_FOLD_ALTERNATIVES.update({
    'currys-televisions': {
        'heading': 'Compare live UK TV retailers',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with Currys. We may earn a commission from these live UK TV partners at no extra cost to you.',
        'rows': TV_ROWS,
    },
    'ao-com-televisions': {
        'heading': 'Compare live UK TV retailers',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with AO.com. We may earn a commission from these live UK TV partners at no extra cost to you.',
        'rows': TV_ROWS,
    },
    'argos-televisions': {
        'heading': 'Compare live UK TV retailers',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with Argos. We may earn a commission from these live UK TV partners at no extra cost to you.',
        'rows': TV_ROWS,
    },
    'samsung-uk-televisions': {
        'heading': 'Compare live UK TV retailers',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with Samsung UK direct. We may earn a commission from these live UK TV partners at no extra cost to you.',
        'rows': TV_ROWS,
    },
    'lenovo-uk-computers': {
        'heading': 'Compare a live UK computer retailer',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with Lenovo UK direct. We may earn a commission from this live UK partner at no extra cost to you.',
        'rows': COMPUTER_ROWS,
    },
    'ao-com-computers': {
        'heading': 'Compare a live UK computer retailer',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with AO.com. We may earn a commission from this live UK partner at no extra cost to you.',
        'rows': COMPUTER_ROWS,
    },
    'dell-uk-computers': {
        'heading': 'Compare a live UK computer retailer',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with Dell UK direct. We may earn a commission from this live UK partner at no extra cost to you.',
        'rows': COMPUTER_ROWS,
    },
    'currys-gaming-and-accessories': {
        'heading': 'Compare live UK gaming retailers',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with Currys. We may earn a commission from these live UK gaming partners at no extra cost to you.',
        'rows': GAMING_ROWS,
    },
    'argos-gaming-and-accessories': {
        'heading': 'Compare live UK gaming retailers',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with Argos. We may earn a commission from these live UK gaming partners at no extra cost to you.',
        'rows': GAMING_ROWS,
    },
    'o2-recycle-your-phone': {
        'heading': 'Compare live UK phone buy, sell and upgrade partners',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with O2 Recycle. We may earn a commission from these live UK partners at no extra cost to you.',
        'rows': [
            ('Mozillion', 'Buy and sell new or second-hand UK phones, plus SIM plans.', 'Buy & sell phones', 'https://www.awin1.com/awclick.php?mid=31539&id=1384599', 'mozillion-awin', 'Sell or buy'),
            ('Carphone Warehouse Phones', 'UK handset deals and upgrades across major networks.', 'UK handset upgrades', 'https://www.awin1.com/cread.php?s=4032071&v=2264&q=528999&r=1384599', 'carphone-warehouse-phones-awin', 'Compare phones'),
        ],
    },
    'ee-new-phone-contract': {
        'heading': 'Compare live UK mobile contract and SIM-only partners',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with EE direct. We may earn a commission from these live UK partners at no extra cost to you.',
        'rows': CONTRACT_ROWS,
    },
    'affordable-mobiles-no-contract-phones': {
        'heading': 'Compare live UK handset and SIM-only partners',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with Affordable Mobiles. We may earn a commission from these live UK partners at no extra cost to you.',
        'rows': PHONE_ROWS,
    },
    'samsung-no-contract-phones': {
        'heading': 'Compare live UK handset and SIM-only partners',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with Samsung UK direct. We may earn a commission from these live UK partners at no extra cost to you.',
        'rows': PHONE_ROWS,
    },
    'currys-no-contract-phones': {
        'heading': 'Compare live UK handset and SIM-only partners',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with Currys. We may earn a commission from these live UK partners at no extra cost to you.',
        'rows': PHONE_ROWS,
    },
    'ao-com-no-contract-phones': {
        'heading': 'Compare live UK handset and SIM-only partners',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with AO.com. We may earn a commission from these live UK partners at no extra cost to you.',
        'rows': PHONE_ROWS,
    },
    'missguided-womens-fashion': {
        'heading': 'Compare a live UK women\'s fashion retailer',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with Missguided. We may earn a commission from this live UK partner at no extra cost to you.',
        'rows': FASHION_ROWS,
    },
    'boohoo-womens-fashion': {
        'heading': 'Compare a live UK women\'s fashion retailer',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with boohoo. We may earn a commission from this live UK partner at no extra cost to you.',
        'rows': FASHION_ROWS,
    },
    'le-boat-uk-boating-holidays': {
        'heading': 'Compare a live boat rental partner',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with Le Boat. We may earn a commission from this live partner at no extra cost to you.',
        'rows': BOATING_ROWS,
    },
    'black-prince-holidays-uk-boating-holidays': {
        'heading': 'Compare a live boat rental partner',
        'note': 'Checked 22 Dec 2026. We do not have an active affiliate agreement with Black Prince Holidays. We may earn a commission from this live partner at no extra cost to you.',
        'rows': BOATING_ROWS,
    },
})

# 24 Dec 2026: live Optimise campaigns (AID 515880) on matching travel,
# insurance, home and money pages. Tracking URLs are the approved export values.
TRIP_HOTELS_ROW = ('Trip.com Hotels', 'Hotel search and booking with Trip.com.', 'Hotels', 'https://clk.omgt6.com/?PID=54862&AID=515880', 'trip-com-hotels-optimise', 'Check hotels')
TRIP_BUNDLE_ROW = ('Trip.com Flight and Hotel', 'Flight and hotel packages booked together with Trip.com.', 'Flight and hotel', 'https://clk.omgt6.com/?PID=56314&AID=515880', 'trip-com-flight-hotel-optimise', 'Check packages')
TRIP_INTL_ROW = ('Trip.com International Flights', 'International flight search and booking with Trip.com.', 'International flights', 'https://clk.omgt6.com/?PID=54863&AID=515880', 'trip-com-intl-flights-optimise', 'Check flights')
TRIP_DOM_ROW = ('Trip.com Domestic Flights', 'Domestic flight search and booking with Trip.com.', 'Domestic flights', 'https://clk.omgt6.com/?PID=54870&AID=515880', 'trip-com-domestic-flights-optimise', 'Check flights')
TRIP_CARS_ROW = ('Trip.com Car Rentals', 'Car hire search and booking with Trip.com.', 'Car hire', 'https://clk.omgt6.com/?PID=56282&AID=515880', 'trip-com-car-rentals-optimise', 'Check car hire')
TRIP_TRANSFER_ROW = ('Trip.com Airport Transfer', 'Airport transfer booking with Trip.com.', 'Airport transfers', 'https://clk.omgt6.com/?PID=56396&AID=515880', 'trip-com-airport-transfer-optimise', 'Check transfers')
TRIP_CRUISE_ROW = ('Trip.com Cruise', 'Cruise search and booking with Trip.com.', 'Cruises', 'https://clk.omgt6.com/?PID=56499&AID=515880', 'trip-com-cruise-optimise', 'Check cruises')
TRIP_TRAIN_ROW = ('Trip.com Train', 'Train ticket search and booking with Trip.com.', 'Train tickets', 'https://clk.omgt6.com/?PID=54864&AID=515880', 'trip-com-train-optimise', 'Check trains')
TRIP_TOURS_ROW = ('Trip.com Tours and Tickets', 'Tours, attractions and ticket booking with Trip.com.', 'Tours and tickets', 'https://clk.omgt6.com/?PID=54873&AID=515880', 'trip-com-tours-optimise', 'Check tickets')
LUXURY_ESCAPES_ROW = ('Luxury Escapes', 'Hotel deals and holiday packages from Luxury Escapes.', 'Hotel deals', 'https://clk.omgt6.com/?PID=55916&AID=515880', 'luxury-escapes-optimise', 'Check deals')
DREWBERRY_ROW = ('Drewberry Critical Illness Cover', 'UK critical illness cover from Drewberry.', 'Critical illness', 'https://clk.omgt1.com/?PID=16974&AID=515880', 'drewberry-critical-illness-optimise', 'Check cover')
WECOVR_ROW = ('WeCovr Health', 'UK health insurance from WeCovr.', 'Health insurance', 'https://clk.omgt1.com/?PID=56039&AID=515880', 'wecovr-health-optimise', 'Check cover')
CHECKATRADE_ROW = ('Checkatrade', 'Find a vetted local tradesperson through Checkatrade.', 'Local tradespeople', 'https://clk.omgt1.com/?PID=56328&AID=515880', 'checkatrade-optimise', 'Find a tradesperson')
YOUNG_DRIVER_ROW = ('Young Driver Rewards', 'Rewards programme from Young Driver for young drivers.', 'Young drivers', 'https://clk.omgt1.com/?PID=56621&AID=515880', 'young-driver-rewards-optimise', 'Check rewards')
WHICH_WILLS_ROW = ('Which? Wills', 'Which? Wills service for writing a will.', 'Wills', 'https://clk.omgt1.com/?PID=51367&AID=515880', 'which-wills-optimise', 'Check Which? Wills')
WHICH_POA_ROW = ('Which? Power of Attorney', 'Which? Power of Attorney service.', 'Power of attorney', 'https://clk.omgt1.com/?PID=51366&AID=515880', 'which-poa-optimise', 'Check Which? POA')
WHICH_MONEY_ROW = ('Which? Money', 'Which? Money magazine and money guidance.', 'Money guidance', 'https://clk.omgt1.com/?PID=56224&AID=515880', 'which-money-optimise', 'Check Which? Money')
WHICH_TRAVEL_ROW = ('Which? Travel', 'Which? Travel magazine and travel guidance.', 'Travel guidance', 'https://clk.omgt1.com/?PID=56223&AID=515880', 'which-travel-optimise', 'Check Which? Travel')

_NOTE_24 = 'Checked 24 Dec 2026. We may earn a commission from these live partners at no extra cost to you.'

ABOVE_FOLD_ALTERNATIVES.update({
    'trip-com-global-hotel-deals': {
        'heading': 'Book Trip.com hotels and flight packages',
        'note': _NOTE_24,
        'rows': [TRIP_HOTELS_ROW, TRIP_BUNDLE_ROW],
    },
    'luxury-escapes-exclusive-hotel-deals': {
        'heading': 'Book Luxury Escapes hotel deals',
        'note': _NOTE_24,
        'rows': [LUXURY_ESCAPES_ROW, TRIP_HOTELS_ROW],
    },
    'agoda-hotels': {
        'heading': 'Compare live hotel booking partners',
        'note': 'Checked 24 Dec 2026. Agoda has no active affiliate programme with us, so these are live hotel partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_HOTELS_ROW, TRIP_BUNDLE_ROW, WHICH_TRAVEL_ROW],
    },
    'expedia-hotels': {
        'heading': 'Compare live hotel booking partners',
        'note': 'Checked 24 Dec 2026. Expedia has no active affiliate programme with us, so these are live hotel partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_HOTELS_ROW, TRIP_BUNDLE_ROW, LUXURY_ESCAPES_ROW],
    },
    'hotels-com-hotels': {
        'heading': 'Compare live hotel booking partners',
        'note': 'Checked 24 Dec 2026. Hotels.com has no active affiliate programme with us, so these are live hotel partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_HOTELS_ROW, TRIP_BUNDLE_ROW, LUXURY_ESCAPES_ROW],
    },
    'booking-com-hotels': {
        'heading': 'Compare live hotel booking partners',
        'note': 'Checked 24 Dec 2026. Booking.com has no active affiliate programme with us, so these are live hotel partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_HOTELS_ROW, TRIP_BUNDLE_ROW, LUXURY_ESCAPES_ROW],
    },
    'laterooms-hotel-deals': {
        'heading': 'Compare live hotel booking alternatives',
        'note': 'Checked 24 Dec 2026. LateRooms.com remains available through the links on this page. We may earn a commission from these live hotel partners at no extra cost to you.',
        'rows': [TRIP_HOTELS_ROW, TRIP_BUNDLE_ROW, LUXURY_ESCAPES_ROW],
    },
    'compare-uk-hotel-deals': {
        'heading': 'Live hotel booking partners',
        'note': _NOTE_24,
        'rows': [TRIP_HOTELS_ROW, LUXURY_ESCAPES_ROW, TRIP_BUNDLE_ROW],
    },
    'skyscanner-cheap-flights': {
        'heading': 'Compare live flight booking partners',
        'note': 'Checked 24 Dec 2026. Skyscanner has no active affiliate programme with us, so these are live flight partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_INTL_ROW, TRIP_DOM_ROW, WHICH_TRAVEL_ROW],
    },
    'momondo-cheap-flights': {
        'heading': 'Compare live flight booking partners',
        'note': 'Checked 24 Dec 2026. momondo has no active affiliate programme with us, so these are live flight partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_INTL_ROW, TRIP_DOM_ROW, WHICH_TRAVEL_ROW],
    },
    'google-flights-cheap-flights': {
        'heading': 'Compare live flight booking partners',
        'note': 'Checked 24 Dec 2026. Google Flights has no active affiliate programme with us, so these are live flight partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_INTL_ROW, TRIP_DOM_ROW, WHICH_TRAVEL_ROW],
    },
    'secret-flight-club-cheap-flights': {
        'heading': 'Compare live flight booking alternatives',
        'note': _NOTE_24,
        'rows': [TRIP_INTL_ROW, TRIP_DOM_ROW, WHICH_TRAVEL_ROW],
    },
    'best-uk-cheap-flights': {
        'heading': 'Live flight booking partners',
        'note': _NOTE_24,
        'rows': [TRIP_INTL_ROW, TRIP_DOM_ROW, WHICH_TRAVEL_ROW],
    },
    'rentalcars-com-holiday-car-hire': {
        'heading': 'Compare live holiday car hire partners',
        'note': 'Checked 24 Dec 2026. Rentalcars.com has no active affiliate programme with us, so these are live car hire partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_CARS_ROW, TRIP_TRANSFER_ROW],
    },
    'avis-holiday-car-hire': {
        'heading': 'Compare live holiday car hire partners',
        'note': 'Checked 24 Dec 2026. Avis has no active affiliate programme with us, so these are live car hire partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_CARS_ROW, TRIP_TRANSFER_ROW],
    },
    'europcar-holiday-car-hire': {
        'heading': 'Compare live holiday car hire partners',
        'note': 'Checked 24 Dec 2026. Europcar has no active affiliate programme with us, so these are live car hire partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_CARS_ROW, TRIP_TRANSFER_ROW],
    },
    'holiday-autos-holiday-car-hire': {
        'heading': 'Compare live holiday car hire partners',
        'note': 'Checked 24 Dec 2026. Holiday Autos has no active affiliate programme with us, so these are live car hire partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_CARS_ROW, TRIP_TRANSFER_ROW],
    },
    'sixt-holiday-car-hire': {
        'heading': 'Compare live holiday car hire partners',
        'note': 'Checked 24 Dec 2026. Sixt has no active affiliate programme with us, so these are live car hire partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_CARS_ROW, TRIP_TRANSFER_ROW],
    },
    'compare-uk-holiday-car-hire': {
        'heading': 'Live holiday car hire partners',
        'note': _NOTE_24,
        'rows': [TRIP_CARS_ROW, TRIP_TRANSFER_ROW],
    },
    'cruise-critic-worldwide-cruises': {
        'heading': 'Compare live cruise booking partners',
        'note': 'Checked 24 Dec 2026. Cruise Critic has no active affiliate programme with us, so these are live cruise partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_CRUISE_ROW, WHICH_TRAVEL_ROW],
    },
    'cruise-nation-worldwide-cruises': {
        'heading': 'Compare live cruise booking partners',
        'note': 'Checked 24 Dec 2026. Cruise Nation has no active affiliate programme with us, so these are live cruise partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_CRUISE_ROW, WHICH_TRAVEL_ROW],
    },
    'msc-cruises-worldwide-cruises': {
        'heading': 'Compare live cruise booking partners',
        'note': 'Checked 24 Dec 2026. MSC Cruises has no active affiliate programme with us, so these are live cruise partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_CRUISE_ROW, WHICH_TRAVEL_ROW],
    },
    'po-cruises-worldwide-cruises': {
        'heading': 'Compare live cruise booking partners',
        'note': 'Checked 24 Dec 2026. P&O Cruises has no active affiliate programme with us, so these are live cruise partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_CRUISE_ROW, WHICH_TRAVEL_ROW],
    },
    'royal-caribbean-worldwide-cruises': {
        'heading': 'Compare live cruise booking partners',
        'note': 'Checked 24 Dec 2026. Royal Caribbean has no active affiliate programme with us, so these are live cruise partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_CRUISE_ROW, WHICH_TRAVEL_ROW],
    },
    'compare-uk-worldwide-cruises': {
        'heading': 'Live cruise booking partners',
        'note': _NOTE_24,
        'rows': [TRIP_CRUISE_ROW, WHICH_TRAVEL_ROW],
    },
    'trainline-train-tickets': {
        'heading': 'Compare a live train booking partner',
        'note': 'Checked 24 Dec 2026. Trainline has no active affiliate programme with us, so these are live travel partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_TRAIN_ROW, WHICH_TRAVEL_ROW],
    },
    'national-rail-train-tickets': {
        'heading': 'Compare a live train booking partner',
        'note': 'Checked 24 Dec 2026. National Rail has no active affiliate programme with us, so these are live travel partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_TRAIN_ROW, WHICH_TRAVEL_ROW],
    },
    'eurostar-train-tickets': {
        'heading': 'Compare a live train booking partner',
        'note': 'Checked 24 Dec 2026. Eurostar has no active affiliate programme with us, so these are live travel partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_TRAIN_ROW, WHICH_TRAVEL_ROW],
    },
    'lner-train-tickets': {
        'heading': 'Compare a live train booking partner',
        'note': 'Checked 24 Dec 2026. LNER has no active affiliate programme with us, so these are live travel partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_TRAIN_ROW, WHICH_TRAVEL_ROW],
    },
    'avanti-west-coast-train-tickets': {
        'heading': 'Compare a live train booking partner',
        'note': 'Checked 24 Dec 2026. Avanti West Coast has no active affiliate programme with us, so these are live travel partners we may earn a commission from at no extra cost to you.',
        'rows': [TRIP_TRAIN_ROW, WHICH_TRAVEL_ROW],
    },
    'train-tickets': {
        'heading': 'Live train booking partners',
        'note': _NOTE_24,
        'rows': [TRIP_TRAIN_ROW, TRIP_TOURS_ROW, WHICH_TRAVEL_ROW],
    },
    'aviva-life-insurance': {
        'heading': 'Compare live UK protection and health partners',
        'note': 'Checked 24 Dec 2026. Aviva has no active affiliate programme with us, so these are live UK partners we may earn a commission from at no extra cost to you.',
        'rows': [DREWBERRY_ROW, WECOVR_ROW, WHICH_WILLS_ROW],
    },
    'legal-general-life-insurance': {
        'heading': 'Compare live UK protection and health partners',
        'note': 'Checked 24 Dec 2026. Legal & General has no active affiliate programme with us, so these are live UK partners we may earn a commission from at no extra cost to you.',
        'rows': [DREWBERRY_ROW, WECOVR_ROW, WHICH_WILLS_ROW],
    },
    'zurich-life-insurance': {
        'heading': 'Compare live UK protection and health partners',
        'note': 'Checked 24 Dec 2026. Zurich has no active affiliate programme with us, so these are live UK partners we may earn a commission from at no extra cost to you.',
        'rows': [DREWBERRY_ROW, WECOVR_ROW, WHICH_WILLS_ROW],
    },
    'vavista-life-insurance': {
        'heading': 'Compare live UK protection and health partners',
        'note': 'Checked 24 Dec 2026. Vavista has no active affiliate programme with us, so these are live UK partners we may earn a commission from at no extra cost to you.',
        'rows': [DREWBERRY_ROW, WECOVR_ROW, WHICH_WILLS_ROW],
    },
    'mymoneycomparison-com-life-insurance': {
        'heading': 'Compare live UK protection and health partners',
        'note': _NOTE_24,
        'rows': [DREWBERRY_ROW, WECOVR_ROW, WHICH_WILLS_ROW],
    },
    'sainsburys-bank-over-50s-life-insurance': {
        'heading': 'Compare live UK protection and health partners',
        'note': 'Checked 24 Dec 2026. Sainsbury\'s Bank has no active affiliate programme with us, so these are live UK partners we may earn a commission from at no extra cost to you.',
        'rows': [DREWBERRY_ROW, WECOVR_ROW, WHICH_WILLS_ROW],
    },
    'uk-life-insurance-deals': {
        'heading': 'Live UK protection and health partners',
        'note': _NOTE_24,
        'rows': [DREWBERRY_ROW, WECOVR_ROW, WHICH_WILLS_ROW],
    },
    'aviva-pension': {
        'heading': 'Compare a live Which? Power of Attorney service',
        'note': 'Checked 24 Dec 2026. Aviva has no active affiliate programme with us, so here is a live UK partner we may earn a commission from at no extra cost to you.',
        'rows': [WHICH_POA_ROW],
    },
    'legal-general-pension': {
        'heading': 'Compare a live Which? Power of Attorney service',
        'note': 'Checked 24 Dec 2026. Legal & General has no active affiliate programme with us, so here is a live UK partner we may earn a commission from at no extra cost to you.',
        'rows': [WHICH_POA_ROW],
    },
    'pensionbee-pension': {
        'heading': 'Compare a live Which? Power of Attorney service',
        'note': 'Checked 24 Dec 2026. PensionBee has no active affiliate programme with us, so here is a live UK partner we may earn a commission from at no extra cost to you.',
        'rows': [WHICH_POA_ROW],
    },
    'standard-life-pension': {
        'heading': 'Compare a live Which? Power of Attorney service',
        'note': 'Checked 24 Dec 2026. Standard Life has no active affiliate programme with us, so here is a live UK partner we may earn a commission from at no extra cost to you.',
        'rows': [WHICH_POA_ROW],
    },
    'compare-uk-pensions': {
        'heading': 'Compare a live Which? Power of Attorney service',
        'note': _NOTE_24,
        'rows': [WHICH_POA_ROW],
    },
    'compare-uk-savings-accounts': {
        'heading': 'Compare live Which? Money guidance',
        'note': _NOTE_24,
        'rows': [WHICH_MONEY_ROW],
    },
    'compare-uk-isa-accounts': {
        'heading': 'Compare live Which? Money guidance',
        'note': _NOTE_24,
        'rows': [WHICH_MONEY_ROW],
    },
    'uk-current-accounts': {
        'heading': 'Compare live Which? Money guidance',
        'note': _NOTE_24,
        'rows': [WHICH_MONEY_ROW],
    },
    'uk-credit-cards': {
        'heading': 'Compare live Which? Money guidance',
        'note': _NOTE_24,
        'rows': [WHICH_MONEY_ROW],
    },
    'home-emergency-assist-plumbing-insurance': {
        'heading': 'Find a vetted local tradesperson',
        'note': _NOTE_24,
        'rows': [CHECKATRADE_ROW],
    },
    'smart-cover-plumbing-insurance': {
        'heading': 'Find a vetted local tradesperson',
        'note': _NOTE_24,
        'rows': [CHECKATRADE_ROW],
    },
    'uk-plumbing-insurance-deals': {
        'heading': 'Find a vetted local tradesperson',
        'note': _NOTE_24,
        'rows': [CHECKATRADE_ROW],
    },
    'uk-car-insurance-providers': {
        'heading': 'Compare a live young driver rewards partner',
        'note': _NOTE_24,
        'rows': [YOUNG_DRIVER_ROW],
    },
    'hastings-direct-car-insurance-review': {
        'heading': 'Compare live UK car insurance alternatives',
        'note': 'Checked 24 Dec 2026. Hastings Direct has no active affiliate programme with us, so these are live UK car insurance partners we may earn commission from at no extra cost to you.',
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            ('Admiral Car Insurance', 'Comprehensive, MultiCar and LittleBox telematics UK car cover.', 'MultiCar & telematics', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
            YOUNG_DRIVER_ROW,
        ],
    },
    'admiral-car-insurance-review': {
        'heading': 'Renewing? Compare UK car insurance quotes before you auto-renew',
        'note': _NOTE_24,
        'rows': [
            ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
            YOUNG_DRIVER_ROW,
        ],
    },
})

ABOVE_FOLD_ALTERNATIVES['car-insurance-renewal-went-up-uk'] = {
    'heading': 'Compare UK car insurance renewal quotes',
    'note': 'Checked 28 Dec 2026. We may earn a commission from these live partners at no extra cost to you.',
    'rows': [
        ('QuoteZone Car Insurance', 'Compare quotes from 110+ UK car insurers in one short form.', '110+ UK insurers', 'https://www.quotezone.co.uk/SetAffiliate.php?aid=E5W0C8-001&type=car', 'quotezone-car', 'Compare quotes'),
        ('Admiral Car Insurance', 'Comprehensive, MultiCar and LittleBox telematics UK car cover.', 'MultiCar & telematics', 'https://r.admiral.com/andrewk-3110', 'admiral-car', 'Get a quote'),
    ],
}

ABOVE_FOLD_ALTERNATIVES['uk-travel-insurance-providers'] = {
    'heading': 'Compare live UK travel insurance partners',
    'note': 'Checked 28 Dec 2026. We may earn a commission from these live UK travel insurance partners at no extra cost to you.',
    'rows': [
        ('Coverwise.co.uk', 'Single-trip Europe cover from £3.60 (4 days, ages 20 to 40) and annual multi-trip from £10.95 (ages 26 to 30). All five cover levels include £20,000,000 emergency medical cover, with cancellation from £1,000 to £6,000 and £100, £50 or nil excess.', 'From £3.60 · £20m medical', 'https://www.awin1.com/cread.php?s=262777&v=3622&q=125415&r=1384599', 'coverwise-travel-insurance', 'Check Coverwise'),
        ('Medical Travel Compared', 'Compare UK travel insurance quotes, including pre-existing medical conditions.', 'Medical & standard', 'https://www.awin1.com/cread.php?awinmid=23958&awinaffid=1384599', 'medical-travel-compared', 'Compare quotes'),
        ('Bettersafe.com', 'UK single-trip and annual travel insurance plus car hire excess cover.', 'Travel & hire excess', 'https://www.awin1.com/cread.php?awinmid=16254&awinaffid=1384599&ued=https%3A%2F%2Fwww.bettersafe.com%2F&platform=pl', 'bettersafe-awin', 'Check Bettersafe'),
    ],
}

def render_alt_jump(key):
    # One-line jump link above the intro, only for pages whose box sits below a long intro.
    cfg = ABOVE_FOLD_ALTERNATIVES.get(key)
    if not cfg or not cfg.get('jump'):
        return ''
    return f'<p class="altjump"><a href="#compare-partners"><strong>{esc(cfg["jump"])}</strong> &darr;</a></p>'

def render_alt_table(key):
    cfg = ABOVE_FOLD_ALTERNATIVES.get(key)
    if not cfg:
        return ''
    rows_html = ''
    for name, desc, fact, href, partner, btn_txt in cfg['rows']:
        rows_html += (
            f'<tr><td><strong>{esc(name)}</strong>'
            f'<div class="tsub">{esc(desc)}</div></td>'
            f'<td class="tfig"><strong>{esc(fact)}</strong></td>'
            f'<td class="tc"><a class="tbtn" href="{href}" '
            f'rel="sponsored nofollow noopener" target="_blank" '
            f'data-partner="{esc(partner)}">{esc(btn_txt)}</a></td></tr>'
        )
    return (
        f'<section class="altbox" id="compare-partners" aria-label="{esc(cfg["heading"])}">'
        f'<h2 class="alth">{esc(cfg["heading"])}</h2>'
        f'<p class="tnote">{esc(cfg["note"])}</p>'
        f'<table class="cmp"><thead><tr><th>Live UK alternative</th>'
        f'<th>Highlight</th><th></th></tr></thead>'
        f'<tbody>{rows_html}</tbody></table></section>'
    )

# Three loan pages where the Loan.co.uk box sat 320 to 370 words into <main>,
# after the whole intro. On these slugs only, the box moves up to straight after
# the first intro paragraph, with an optional one-line hook above it. Each hook
# uses figures already on that page. Carmoola has no clean comparison figure,
# so it gets no hook.
ALT_AFTER_FIRST_PARA = {
    'santander-personal-loan': "Borrow £7,500 not £7,499 and Santander's rate drops to 6.8% APR, saving £138.16 over 5 years.",
    'natwest-personal-loan': "On £10,000 over five years, NatWest's 7.3% APR costs £198.33 a month, compared with £302.05 at its 29.9% ceiling: £6,223.72 less interest on the same loan.",
    'carmoola-car-finance': '',
}

def intro_with_alt(p):
    """Intro followed by the alternatives box, or, for the slugs above, the box
    placed straight after the first intro paragraph."""
    intro = p.get('intro', '')
    alt = render_alt_table(p['slug'])
    slug = p.get('slug')
    if slug not in ALT_AFTER_FIRST_PARA or not alt:
        return intro + alt
    end = intro.find('</p>')
    if end == -1:
        return intro + alt
    end += len('</p>')
    hook = ALT_AFTER_FIRST_PARA[slug]
    hook_html = f'<p class="althook"><strong>{hook}</strong></p>' if hook else ''
    return intro[:end] + hook_html + alt + intro[end:]

# Interactive calculator for /uk-broadband-mobile-price-rise-calculator/ only.
# Covers both Ofcom post-17 Jan 2025 pounds-and-pence contracts and legacy
# pre-17 Jan 2025 CPI/RPI + 3.9% contracts, plus out-of-contract switch savings
# and verified live UK Awin CTAs wired with /_c click logging.
PRICE_RISE_SWITCH_CALC = r"""<section class="prc" id="prc-calc" aria-labelledby="prc-title">
<style>
.prc{border:1px solid #e4e8ed;border-left:4px solid #1d4ed8;border-radius:10px;background:#f6f8fa;padding:18px 18px 16px;margin:8px 0 26px}
.prc h2{font-size:20px;margin:0 0 8px;line-height:1.3}
.prc p{margin:0 0 12px}
.prc-lead,.prc-src{font-size:14.5px;color:#5b6875}
.prc-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px 16px;margin:0 0 14px}
.prc-field{display:flex;flex-direction:column;gap:5px;min-width:0}
.prc-field.full{grid-column:1 / -1}
.prc-field span{font-size:13.5px;font-weight:650;color:#16202c}
.prc input[type=number],.prc select{width:100%;padding:10px 12px;border:1px solid #e4e8ed;border-radius:8px;background:#fff;color:#16202c;font-size:15px;line-height:1.4;font-family:inherit;min-height:44px;box-sizing:border-box}
.prc-out{background:#fff;border:1px solid #e4e8ed;border-radius:8px;padding:14px 16px;margin:0 0 14px}
.prc-out dl{display:grid;grid-template-columns:1fr auto;gap:8px 16px;margin:0 0 12px}
.prc-out dt{font-size:14.5px;color:#5b6875}
.prc-out dd{margin:0;font-size:17px;font-weight:700;text-align:right;color:#16202c}
.prc-verdict{margin:0 0 6px;font-size:15px;font-weight:650;color:#16202c;line-height:1.45}
.prc-note{margin:0;font-size:14px;color:#5b6875;line-height:1.5}
.prc-ctas{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:14px 0 10px}
.prc-cta-card{background:#fff;border:1px solid #e4e8ed;border-radius:8px;padding:12px 14px;display:flex;flex-direction:column;justify-content:space-between;gap:8px}
.prc-cta-card strong{font-size:15px;color:#16202c;display:block}
.prc-cta-card span{font-size:13.5px;color:#5b6875;line-height:1.4}
.prc-cta-card .btn{display:inline-block;text-align:center;background:var(--brand);color:#fff;font-weight:700;padding:9px 14px;border-radius:6px;font-size:14px;text-decoration:none}
.prc-cta-card .btn:hover{background:#1739a8}
.prc-hide{display:none}
@media(max-width:640px){.prc{padding:16px 14px}.prc-grid,.prc-ctas{grid-template-columns:1fr}.prc-out dd{font-size:16px}}
</style>
<h2 id="prc-title">UK Broadband &amp; Mobile Price-Rise Calculator</h2>
<p class="prc-lead">Pick your service, contract rule and monthly bill to see your exact spring 2027 rise and how much you could save by switching once out of contract.</p>
<div class="prc-grid">
<label class="prc-field"><span>1. Service type</span>
<select id="prc-svc" autocomplete="off">
<option value="mobile" selected>Mobile SIM / Contract</option>
<option value="broadband">Home Broadband</option>
</select>
</label>
<label class="prc-field"><span>2. Contract rule</span>
<select id="prc-rule" autocomplete="off">
<option value="ofcom" selected>Signed on or after 17 Jan 2025 (Ofcom £/mo rule)</option>
<option value="legacy">Pre-17 Jan 2025 legacy contract (CPI/RPI + 3.9%)</option>
</select>
</label>
<label class="prc-field full" id="prc-prov-wrap"><span>Provider preset (spring 2027 published rise)</span>
<select id="prc-prov" autocomplete="off"></select>
</label>
<label class="prc-field"><span>3. Current monthly bill (£)</span>
<input id="prc-bill" type="number" min="1" max="500" step="0.5" value="20" autocomplete="off">
</label>
<label class="prc-field" id="prc-fixed-wrap"><span>Annual fixed rise (£/month)</span>
<input id="prc-fixed" type="number" min="0" max="50" step="0.1" value="2.50" autocomplete="off">
</label>
<label class="prc-field prc-hide" id="prc-cpi-wrap"><span>Inflation rate + 3.9% (% total)</span>
<input id="prc-pct" type="number" min="0" max="30" step="0.1" value="6.4" autocomplete="off">
</label>
<label class="prc-field"><span>Months left in contract (0 to 24)</span>
<input id="prc-months" type="number" min="0" max="24" step="1" value="6" autocomplete="off">
</label>
<label class="prc-field"><span>Target switch price (£/month)</span>
<input id="prc-target" type="number" min="1" max="200" step="0.5" value="8" autocomplete="off">
</label>
</div>
<div class="prc-out" aria-live="polite">
<dl>
<dt>Extra cost per month after rise</dt><dd id="prc-extra-mo">£2.50</dd>
<dt>New monthly bill after rise</dt><dd id="prc-new-mo">£22.50</dd>
<dt>Total extra over next 12 months</dt><dd id="prc-extra-yr">£30.00</dd>
<dt>Extra over remaining contract term</dt><dd id="prc-extra-rem">£15.00</dd>
<dt>Annual saving if you switch out of contract</dt><dd id="prc-save-yr">£174.00</dd>
</dl>
<p class="prc-verdict" id="prc-verdict"></p>
<p class="prc-note" id="prc-note"></p>
</div>
<h3 style="font-size:16px;margin:0 0 6px">Live UK alternatives with no surprise inflation hikes</h3>
<p class="prc-src" style="margin:0 0 8px">Checked 20 Dec 2026. We may earn a commission if you switch via these UK partner links at no extra cost to you.</p>
<div class="prc-ctas">
<div class="prc-cta-card"><div><strong>Asda Mobile SIM-Only</strong><span>30-day rolling SIM-only bundles on Vodafone's UK network with no long-term lock-in.</span></div><a class="btn" href="https://www.awin1.com/awclick.php?mid=6250&amp;id=1384599" rel="sponsored nofollow noopener" target="_blank" data-partner="asda-mobile-sim-only-awin">Check Asda Mobile</a></div>
<div class="prc-cta-card"><div><strong>Carphone Warehouse SIM-Only</strong><span>Compare UK SIM-only deals across iD Mobile, Vodafone and Three.</span></div><a class="btn" href="https://www.awin1.com/cread.php?s=3590051&amp;v=2264&amp;q=485637&amp;r=1384599" rel="sponsored nofollow noopener" target="_blank" data-partner="carphone-warehouse-sim-only-awin">Compare SIM deals</a></div>
<div class="prc-cta-card"><div><strong>Mozillion SIM-Only</strong><span>UK SIM-only plans running on EE's 5G network with clear upfront pricing.</span></div><a class="btn" href="https://www.awin1.com/awclick.php?mid=31539&amp;id=1384599" rel="sponsored nofollow noopener" target="_blank" data-partner="mozillion-sim-only-awin">View Mozillion</a></div>
<div class="prc-cta-card"><div><strong>Hey!Broadband (Regional Full Fibre)</strong><span>Full-fibre broadband in parts of South East, Midlands and South West England.</span></div><a class="btn" href="https://www.awin1.com/cread.php?s=3862115&amp;v=51115&amp;q=512156&amp;r=1384599" rel="sponsored nofollow noopener" target="_blank" data-partner="hey-broadband-awin">Check postcode</a></div>
</div>
<p class="prc-src">Figures reflect Ofcom's 17 January 2025 pounds-and-pence rule and published UK provider spring 2027 rise schedules checked 20 December 2026. Social tariffs are exempt.</p>
<script>
(function(){
var PROV={
  mobile:[
    ['EE SIM-Only / Airtime (+£2.50/mo from 31 Mar 2027)',2.50],
    ['EE Handset Plan (+£4.00/mo from 31 Mar 2027)',4.00],
    ['O2 Voice Airtime (+£2.50/mo from Apr 2027)',2.50],
    ['Vodafone Pay Monthly (+£2.50/mo from 1 Apr 2027)',2.50],
    ['Vodafone Basics (+£1.50/mo from 1 Apr 2027)',1.50],
    ['Three 100GB+/Unlimited (+£2.30/mo from 1 Apr 2027)',2.30],
    ['Three 5GB-99GB (+£1.90/mo from 1 Apr 2027)',1.90],
    ['Three up to 4GB (+£1.80/mo from 1 Apr 2027)',1.80],
    ['Custom mobile rise',null]
  ],
  broadband:[
    ['BT Broadband (+£4.00/mo from 31 Mar 2027)',4.00],
    ['EE Broadband (+£4.00/mo from 31 Mar 2027)',4.00],
    ['Plusnet Broadband (+£4.00/mo from 31 Mar 2027)',4.00],
    ['Virgin Media Broadband (+£4.00/mo from Apr 2027)',4.00],
    ['TalkTalk Broadband (+£4.00/mo from Apr 2027)',4.00],
    ['Vodafone Broadband (+£3.50/mo from 1 Apr 2027)',3.50],
    ['Three 5G Home Broadband (+£3.50/mo from 1 Apr 2027)',3.50],
    ['Custom broadband rise',null]
  ]
};
var elSvc=document.getElementById('prc-svc');
var elRule=document.getElementById('prc-rule');
var elProv=document.getElementById('prc-prov');
var elProvWrap=document.getElementById('prc-prov-wrap');
var elBill=document.getElementById('prc-bill');
var elFixed=document.getElementById('prc-fixed');
var elFixedWrap=document.getElementById('prc-fixed-wrap');
var elCpiWrap=document.getElementById('prc-cpi-wrap');
var elPct=document.getElementById('prc-pct');
var elMonths=document.getElementById('prc-months');
var elTarget=document.getElementById('prc-target');
function gbp(n){return '£'+n.toLocaleString('en-GB',{minimumFractionDigits:2,maximumFractionDigits:2});}
function loadProvs(){
  var list=PROV[elSvc.value]||PROV.mobile;
  elProv.innerHTML='';
  for(var i=0;i<list.length;i++){
    var o=document.createElement('option');
    o.value=list[i][1]===null?'custom':String(list[i][1]);
    o.textContent=list[i][0];
    elProv.appendChild(o);
  }
  elFixed.value=list[0][1].toFixed(2);
  if(elSvc.value==='broadband'){
    if(parseFloat(elBill.value)===20)elBill.value='36';
    if(parseFloat(elTarget.value)===8)elTarget.value='25';
  }else{
    if(parseFloat(elBill.value)===36)elBill.value='20';
    if(parseFloat(elTarget.value)===25)elTarget.value='8';
  }
}
function syncRule(){
  var leg=elRule.value==='legacy';
  elProvWrap.classList.toggle('prc-hide',leg);
  elFixedWrap.classList.toggle('prc-hide',leg);
  elCpiWrap.classList.toggle('prc-hide',!leg);
}
function calc(){
  var bill=Math.max(0,parseFloat(elBill.value)||0);
  var months=Math.max(0,Math.min(24,parseInt(elMonths.value,10)||0));
  var target=Math.max(0,parseFloat(elTarget.value)||0);
  var extraMo=0;
  if(elRule.value==='legacy'){
    var pct=Math.max(0,parseFloat(elPct.value)||0);
    extraMo=bill*(pct/100);
  }else{
    extraMo=Math.max(0,parseFloat(elFixed.value)||0);
  }
  var newMo=bill+extraMo;
  var extraYr=extraMo*12;
  var extraRem=extraMo*months;
  var saveYr=Math.max(0,(newMo-target)*12);
  document.getElementById('prc-extra-mo').textContent=gbp(extraMo)+'/mo';
  document.getElementById('prc-new-mo').textContent=gbp(newMo)+'/mo';
  document.getElementById('prc-extra-yr').textContent=gbp(extraYr);
  document.getElementById('prc-extra-rem').textContent=months===0?'£0.00 (out of contract)':gbp(extraRem)+' ('+months+' mo)';
  document.getElementById('prc-save-yr').textContent=gbp(saveYr)+'/yr';
  var v=document.getElementById('prc-verdict');
  var n=document.getElementById('prc-note');
  if(months===0){
    v.textContent='You are out of contract now. Switching from '+gbp(newMo)+'/mo to a '+gbp(target)+'/mo deal saves '+gbp(saveYr)+' over 12 months.';
    n.textContent='Use the One Touch Switch process (broadband) or text PAC to 65075 (mobile) to move without paying early exit fees.';
  }else{
    v.textContent='This rise adds '+gbp(extraYr)+' a year ('+gbp(extraRem)+' across your remaining '+months+' months).';
    n.textContent='Once your minimum term ends in '+months+' months, moving from '+gbp(newMo)+'/mo to a '+gbp(target)+'/mo plan would cut your annual bill by '+gbp(saveYr)+'.';
  }
}
elSvc.addEventListener('change',function(){loadProvs();calc();});
elRule.addEventListener('change',function(){syncRule();calc();});
elProv.addEventListener('change',function(){if(elProv.value!=='custom'){elFixed.value=parseFloat(elProv.value).toFixed(2);}calc();});
[elBill,elFixed,elPct,elMonths,elTarget].forEach(function(x){x.addEventListener('input',calc);});
loadProvs();syncRule();calc();
})();
</script>
</section>"""


# Interactive calculator for /uk-balance-transfer-calculator/ only.
# Pure client-side UK credit card maths (no personal data, no credit check):
# compares Minimum Payment Trap vs Fixed Monthly Payment vs 0% Balance Transfer,
# plus transfer-fee break-even and day-one cross-link to bill-saving tools.
BALANCE_TRANSFER_CALC = r"""<section class="btc" id="btc-calc" aria-labelledby="btc-title">
<style>
.btc{border:1px solid #e4e8ed;border-left:4px solid #1d4ed8;border-radius:10px;background:#f6f8fa;padding:18px 18px 16px;margin:8px 0 26px}
.btc h2{font-size:20px;margin:0 0 8px;line-height:1.3}
.btc p{margin:0 0 12px}
.btc-lead,.btc-src{font-size:14.5px;color:#5b6875}
.btc-presets{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 14px}
.btc-presets span{font-size:13.5px;font-weight:650;color:#16202c;margin-right:2px}
.btc-chip{border:1px solid #cbd5e1;background:#fff;color:#16202c;border-radius:999px;padding:6px 13px;font-size:13.5px;font-weight:650;cursor:pointer;font-family:inherit;min-height:36px}
.btc-chip:hover,.btc-chip.active{background:#1d4ed8;color:#fff;border-color:#1d4ed8}
.btc-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px 16px;margin:0 0 14px}
.btc-field{display:flex;flex-direction:column;gap:5px;min-width:0}
.btc-field span{font-size:13.5px;font-weight:650;color:#16202c}
.btc input[type=number]{width:100%;padding:10px 12px;border:1px solid #e4e8ed;border-radius:8px;background:#fff;color:#16202c;font-size:15px;line-height:1.4;font-family:inherit;min-height:44px;box-sizing:border-box}
.btc-trap{background:#fef2f2;border:1px solid #fecaca;border-left:4px solid #dc2626;border-radius:8px;padding:12px 14px;margin:0 0 14px}
.btc-trap strong{display:block;font-size:15.5px;color:#991b1b;margin:0 0 4px}
.btc-trap p{margin:0;font-size:14px;color:#7f1d1d;line-height:1.45}
.btc-cards{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:0 0 14px}
.btc-card{background:#fff;border:1px solid #e4e8ed;border-radius:8px;padding:13px 14px}
.btc-card.best{border-color:#1d4ed8;box-shadow:0 0 0 1px #1d4ed8}
.btc-card h3{font-size:14.5px;margin:0 0 8px;color:#16202c;line-height:1.3}
.btc-card dl{display:grid;grid-template-columns:1fr auto;gap:6px 10px;margin:0}
.btc-card dt{font-size:13px;color:#5b6875}
.btc-card dd{margin:0;font-size:14.5px;font-weight:700;text-align:right;color:#16202c}
.btc-summary{background:#fff;border:1px solid #e4e8ed;border-radius:8px;padding:13px 15px;margin:0 0 14px}
.btc-verdict{margin:0 0 6px;font-size:15px;font-weight:650;color:#16202c;line-height:1.45}
.btc-note{margin:0;font-size:14px;color:#5b6875;line-height:1.5}
.btc-cross{background:#eff6ff;border:1px solid #bfdbfe;border-radius:8px;padding:13px 15px;margin:0 0 12px;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px}
.btc-cross strong{display:block;font-size:15px;color:#1e3a8a;margin:0 0 3px}
.btc-cross span{display:block;font-size:13.5px;color:#1e40af;line-height:1.45}
.btc-cross a.btn{display:inline-block;background:#1d4ed8;color:#fff;font-weight:700;padding:9px 14px;border-radius:6px;font-size:14px;text-decoration:none;white-space:nowrap}
.btc-cross a.btn:hover{background:#1739a8}
@media(max-width:720px){.btc{padding:16px 14px}.btc-grid,.btc-cards{grid-template-columns:1fr}}
</style>
<h2 id="btc-title">UK Balance Transfer &amp; Minimum Payment Trap Calculator</h2>
<p class="btc-lead">Enter your balance, APR and monthly payment to compare minimum payments, staying on your current card, and moving to a 0% balance transfer deal. Runs in your browser with no credit check.</p>
<div class="btc-presets" role="group" aria-label="Quick balance presets">
<span>Quick balance:</span>
<button type="button" class="btc-chip" data-bal="1000">£1,000</button>
<button type="button" class="btc-chip active" data-bal="2500">£2,500</button>
<button type="button" class="btc-chip" data-bal="5000">£5,000</button>
<button type="button" class="btc-chip" data-bal="10000">£10,000</button>
</div>
<div class="btc-grid">
<label class="btc-field"><span>1. Credit card balance (£)</span>
<input id="btc-bal" type="number" min="50" max="50000" step="50" value="2500" autocomplete="off">
</label>
<label class="btc-field"><span>2. Current card APR (%)</span>
<input id="btc-apr" type="number" min="0" max="99.9" step="0.1" value="24.9" autocomplete="off">
</label>
<label class="btc-field"><span>3. Fixed monthly payment (£)</span>
<input id="btc-pay" type="number" min="10" max="10000" step="5" value="150" autocomplete="off">
</label>
<label class="btc-field"><span>4. 0% transfer period (months)</span>
<input id="btc-promo" type="number" min="1" max="40" step="1" value="24" autocomplete="off">
</label>
<label class="btc-field"><span>5. Balance transfer fee (%)</span>
<input id="btc-fee" type="number" min="0" max="10" step="0.05" value="3.0" autocomplete="off">
</label>
<label class="btc-field"><span>6. Revert APR after 0% ends (%)</span>
<input id="btc-revert" type="number" min="0" max="99.9" step="0.1" value="24.9" autocomplete="off">
</label>
</div>
<div aria-live="polite">
<div class="btc-trap" id="btc-trap">
<strong id="btc-trap-head">Minimum payment trap</strong>
<p id="btc-trap-body"></p>
</div>
<div class="btc-cards">
<div class="btc-card">
<h3>1. Minimum payments only</h3>
<dl>
<dt>Time to clear</dt><dd id="btc-min-time"></dd>
<dt>Total interest</dt><dd id="btc-min-int"></dd>
<dt>Total repaid</dt><dd id="btc-min-tot"></dd>
</dl>
</div>
<div class="btc-card">
<h3>2. Current card (fixed payment)</h3>
<dl>
<dt>Time to clear</dt><dd id="btc-cur-time"></dd>
<dt>Total interest</dt><dd id="btc-cur-int"></dd>
<dt>Total repaid</dt><dd id="btc-cur-tot"></dd>
</dl>
</div>
<div class="btc-card best">
<h3>3. 0% balance transfer</h3>
<dl>
<dt>Transfer fee</dt><dd id="btc-bt-fee"></dd>
<dt>Interest after 0%</dt><dd id="btc-bt-int"></dd>
<dt>Time to clear</dt><dd id="btc-bt-time"></dd>
<dt>Total cost (fee + int.)</dt><dd id="btc-bt-cost"></dd>
</dl>
</div>
</div>
<div class="btc-summary">
<p class="btc-verdict" id="btc-verdict"></p>
<p class="btc-note" id="btc-breakeven"></p>
</div>
</div>
<div class="btc-cross">
<div>
<strong>Free up £20 to £40 a month to clear your card faster</strong>
<span id="btc-boost-copy">Cutting an out-of-contract broadband or mobile bill and adding £30/month to your card repayment clears debt months sooner.</span>
</div>
<a class="btn" href="/uk-broadband-mobile-price-rise-calculator/">Check bill savings</a>
</div>
<p class="btc-src">Maths uses effective monthly interest (1 + APR)^(1/12) - 1 and a standard UK minimum payment rule (higher of 1% of balance plus monthly interest, or £25). Pure illustration, not financial advice.</p>
<script>
(function(){
var elBal=document.getElementById('btc-bal');
var elApr=document.getElementById('btc-apr');
var elPay=document.getElementById('btc-pay');
var elPromo=document.getElementById('btc-promo');
var elFee=document.getElementById('btc-fee');
var elRevert=document.getElementById('btc-revert');
var chips=document.querySelectorAll('.btc-chip');

function gbp(n){return '£'+n.toLocaleString('en-GB',{minimumFractionDigits:2,maximumFractionDigits:2});}
function gbp0(n){return '£'+Math.round(n).toLocaleString('en-GB');}
function fmtMo(m){
  if(m===null)return 'Never clears';
  var y=Math.floor(m/12),r=m%12;
  if(y===0)return r+(r===1?' month':' months');
  if(r===0)return y+(y===1?' year':' years');
  return y+'y '+r+'m';
}
function monthlyRate(apr){return apr<=0?0:Math.pow(1+apr/100,1/12)-1;}

function simMin(bal,apr){
  var b=bal,r=monthlyRate(apr),totInt=0,m=0;
  while(b>0.005&&m<1200){
    var interest=b*r;
    var minPay=Math.max(25,b*0.01+interest);
    var pay=Math.min(b+interest,minPay);
    b=b+interest-pay;
    totInt+=interest;
    m++;
  }
  return {months:m>=1200?null:m,interest:totInt,total:bal+totInt};
}

function simFixed(bal,apr,pay){
  var b=bal,r=monthlyRate(apr),totInt=0,m=0;
  if(b*r>=pay&&r>0)return {months:null,interest:null,total:null};
  while(b>0.005&&m<1200){
    var interest=b*r;
    var p=Math.min(b+interest,pay);
    b=b+interest-p;
    totInt+=interest;
    m++;
  }
  return {months:m>=1200?null:m,interest:totInt,total:bal+totInt};
}

function simBT(bal,feePct,promoMo,revertApr,pay){
  var fee=bal*(feePct/100);
  var b=bal+fee,r=monthlyRate(revertApr),totInt=0,m=0;
  while(b>0.005&&m<1200){
    var interest=m<promoMo?0:b*r;
    if(m>=promoMo&&interest>=pay&&r>0)return {fee:fee,months:null,interest:null,cost:null};
    var p=Math.min(b+interest,pay);
    b=b+interest-p;
    totInt+=interest;
    m++;
  }
  return {fee:fee,months:m>=1200?null:m,interest:totInt,cost:fee+totInt};
}

function calc(){
  var bal=Math.max(50,parseFloat(elBal.value)||0);
  var apr=Math.max(0,parseFloat(elApr.value)||0);
  var pay=Math.max(10,parseFloat(elPay.value)||0);
  var promo=Math.max(1,Math.min(40,Math.round(parseFloat(elPromo.value)||1)));
  var feePct=Math.max(0,parseFloat(elFee.value)||0);
  var revert=Math.max(0,parseFloat(elRevert.value)||0);

  chips.forEach(function(c){c.classList.toggle('active',parseFloat(c.getAttribute('data-bal'))===bal);});

  var minR=simMin(bal,apr);
  var curR=simFixed(bal,apr,pay);
  var btR=simBT(bal,feePct,promo,revert,pay);
  var clearInPromo=(bal+btR.fee)/promo;

  document.getElementById('btc-min-time').textContent=fmtMo(minR.months);
  document.getElementById('btc-min-int').textContent=minR.months===null?'Over 100 yrs':gbp(minR.interest);
  document.getElementById('btc-min-tot').textContent=minR.months===null?'Never clears':gbp(minR.total);

  document.getElementById('btc-cur-time').textContent=fmtMo(curR.months);
  document.getElementById('btc-cur-int').textContent=curR.interest===null?'Payment too low':gbp(curR.interest);
  document.getElementById('btc-cur-tot').textContent=curR.total===null?'Never clears':gbp(curR.total);

  document.getElementById('btc-bt-fee').textContent=gbp(btR.fee);
  document.getElementById('btc-bt-int').textContent=btR.interest===null?'Payment too low':gbp(btR.interest);
  document.getElementById('btc-bt-time').textContent=fmtMo(btR.months);
  document.getElementById('btc-bt-cost').textContent=btR.cost===null?'Never clears':gbp(btR.cost);

  document.getElementById('btc-trap-head').textContent='Minimum payment trap: '+gbp0(minR.interest)+' in interest over '+fmtMo(minR.months);
  document.getElementById('btc-trap-body').textContent='Paying only a typical UK minimum (1% of balance plus interest, £25 floor) on '+gbp0(bal)+' at '+apr.toFixed(1)+'% APR keeps you in debt for '+fmtMo(minR.months)+' and costs '+gbp(minR.interest)+' in interest alone.';

  var v=document.getElementById('btc-verdict');
  var be=document.getElementById('btc-breakeven');
  if(curR.interest===null){
    v.textContent='Your '+gbp(pay)+'/month payment does not cover monthly interest ('+gbp(bal*monthlyRate(apr))+') on your current card. Moving to 0% or raising your payment is essential.';
  }else if(btR.cost===null){
    v.textContent='After the '+promo+'-month 0% period ends, '+gbp(pay)+'/month will not cover revert interest. To clear the full balance inside 0%, pay '+gbp(clearInPromo)+'/month.';
  }else{
    var saveVsCur=curR.interest-btR.cost;
    var saveVsMin=minR.interest-btR.cost;
    if(saveVsCur>0){
      v.textContent='A 0% transfer saves '+gbp(saveVsCur)+' versus staying on your current card at '+gbp(pay)+'/month (and '+gbp(saveVsMin)+' versus minimum payments). Pay '+gbp(clearInPromo)+'/month to clear it completely before 0% ends.';
    }else{
      v.textContent='At '+gbp(pay)+'/month, the '+gbp(btR.fee)+' transfer fee costs '+gbp(Math.abs(saveVsCur))+' more than staying put. Look for a 0%-fee balance transfer card or keep paying down your current card.';
    }
  }

  var curMoInt=bal*monthlyRate(apr);
  if(feePct>0&&curMoInt>0){
    var eqMo=btR.fee/curMoInt;
    be.textContent='Fee break-even: a '+feePct.toFixed(2)+'% fee ('+gbp(btR.fee)+') equals about '+eqMo.toFixed(1)+' months of interest on your current card. If you can clear '+gbp0(bal)+' within a shorter 0%-fee card window, a 0%-fee card is cheaper.';
  }else if(feePct===0){
    be.textContent='With a 0% transfer fee, every pound of your monthly payment reduces the debt from month one. Set a direct debit of '+gbp(clearInPromo)+'/month to finish inside '+promo+' months.';
  }else{
    be.textContent='Set a fixed monthly direct debit of '+gbp(clearInPromo)+' to clear the full balance inside the '+promo+'-month 0% period.';
  }

  var boost=simFixed(bal,apr,pay+30);
  var boostEl=document.getElementById('btc-boost-copy');
  if(curR.months!==null&&boost.months!==null&&curR.months>boost.months){
    boostEl.textContent='Adding £30/month from a cheaper broadband or mobile deal cuts '+fmtMo(curR.months-boost.months)+' off your current card and saves '+gbp(curR.interest-boost.interest)+' in interest.';
  }
}

chips.forEach(function(c){
  c.addEventListener('click',function(){
    elBal.value=c.getAttribute('data-bal');
    calc();
  });
});
[elBal,elApr,elPay,elPromo,elFee,elRevert].forEach(function(x){x.addEventListener('input',calc);});
calc();
})();
</script>
</section>"""


# Above-the-fold hook block for /uk-personal-loan-calculator/ (Scarlett, 29 Dec 2026).
# Matches the Short hook (pack uk-personal-loan-calculator-2027-01-04-v3): the GBP 138.16
# rate-tier saving is the first thing a visitor sees. Figures mirror the rate-tier table
# further down this page (example UK high-street lender rates, checked 22 Dec 2026).
LOAN_HOOK_TOP = (
    '<style>.lhtop{border:1px solid #d6deea;border-left:5px solid var(--brand);border-radius:10px;background:#f8fafc;padding:10px 10px 8px;margin:0 0 12px}'
    '.lhtop .lhv{margin:0 0 7px;font-size:14.5px;line-height:1.35}.lhtop table{width:100%;border-collapse:collapse;margin:0 0 8px;font-size:12.5px;line-height:1.28;background:#fff}'
    '.lhtop th{background:#eef2f7;border:1px solid var(--line);padding:4px 5px;text-align:left;font-size:11px;text-transform:uppercase;letter-spacing:.2px;color:var(--mut)}'
    '.lhtop td{border:1px solid var(--line);padding:5px;font-weight:700;white-space:nowrap}.lhtop tr.lhw td{background:#eefaf1}'
    '.lhcta{display:block;text-align:center;background:var(--brand);color:#fff!important;font-weight:800;font-size:16px;line-height:1.25;padding:11px 10px;border-radius:8px;text-decoration:none}'
    '.lhnote{margin:5px 0 0;font-size:11.5px;line-height:1.3;color:var(--mut);text-align:center}</style>'
    '<section class="lhtop" id="rate-tier-saving" aria-label="Personal loan rate tier saving">'
    '<p class="lhv"><strong>Borrow &pound;7,500, not &pound;7,499, and you could repay &pound;138.16 less</strong> '
    'over five years, because the lower rate tier applies to the whole loan.</p>'
    '<table><thead><tr><th>Loan</th><th>APR</th><th>Total repaid</th></tr></thead><tbody>'
    '<tr><td>&pound;7,499</td><td>7.5%</td><td>&pound;8,963.35</td></tr>'
    '<tr class="lhw"><td>&pound;7,500</td><td>6.8%</td><td>&pound;8,825.19</td></tr>'
    '</tbody></table>'
    '<a class="lhcta" href="#plc-calc">Check your own loan in the calculator</a>'
    '<p class="lhnote">Example UK high-street lender rates over 5 years, checked 31 December 2026. '
    'Your rate depends on the lender. Info only, not advice.</p>'
    '</section>'
)

# Answer-first block for /car-insurance-renewal-went-up-uk/ (Harriet, 30 Dec 2026).
# The ABI average premium and a compact figures table sit directly under the h1
# and the last-updated byline, so the h1 stays the first heading on the page.
# Every figure is already on this page (ABI motor figures for July to September
# 2026, published 9 November 2026, checked 28 December 2026). Colours are the
# site palette only.
CAR_RENEWAL_SOCIAL_EXAMPLE = (
    '<section id="renewal-example" style="border:1px solid #cfe1fb;border-left:5px solid #1d4ed8;'
    'border-radius:10px;background:#f2f7ff;padding:12px 14px;margin:2px 0 14px;color:#16202c">'
    '<p style="margin:0 0 6px"><strong>Example: your £640 car insurance renewal</strong></p>'
    '<table><caption>Example figures for illustration only, not a quote from a specific insurer.</caption>'
    '<thead><tr><th scope="col">Example item</th><th scope="col">Amount</th></tr></thead>'
    '<tbody><tr><td>Example renewal</td><td>£640</td></tr>'
    '<tr><td>Example fresh quote</td><td>£560</td></tr>'
    '<tr><td>Example difference staying in your pocket</td><td>£80</td></tr></tbody></table>'
    '<p style="margin:8px 0 0">The average UK motor insurance premium was £562 from July to September 2026, '
    'across more than 28 million policies, according to the '
    '<a href="https://www.abi.org.uk/media-hub/news-post/motor-insurance-payouts-remain-at-32-billion-for-second-consecutive-quarter">'
    'Association of British Insurers</a> (published 9 November 2026).</p>'
    '</section>'
)

RENEWAL_ANSWER_TOP = (
    '<style>.cir-top{border:1px solid #cfe1fb;border-left:5px solid var(--brand);border-radius:10px;background:#f2f7ff;padding:8px 10px 6px;margin:2px 0 14px}'
    '.cir-top .cir-hd{display:flex;align-items:baseline;justify-content:space-between;gap:8px;margin:0 0 3px}'
    '.cir-top .cir-k{margin:0;font-size:12px;line-height:1.3;font-weight:700;text-transform:uppercase;letter-spacing:.3px;color:var(--brand)}'
    '.cir-top .cir-v{margin:0;font-size:30px;line-height:1.1;font-weight:800;color:var(--ink)}'
    '.cir-top .cir-a{margin:0 0 6px;font-size:14.5px;line-height:1.34}'
    '.cir-top table{width:100%;border-collapse:collapse;margin:0;font-size:13.5px;line-height:1.3;background:#fff;table-layout:fixed}'
    '.cir-top th,.cir-top td{border:1px solid var(--line);padding:3px 7px;text-align:left;vertical-align:top}'
    '.cir-top th{width:58%;font-weight:600}'
    '.cir-top td{font-weight:700;white-space:nowrap;text-align:right}'
    '.cir-top caption{caption-side:bottom;text-align:left;font-size:11.5px;line-height:1.3;color:var(--mut);padding-top:3px}'
    '@media(max-width:360px){.cir-top th,.cir-top td{padding:3px 5px}}</style>'
    '<section class="cir-top" id="renewal-answer" aria-label="UK average motor premium paid">'
    '<div class="cir-hd"><p class="cir-k">UK average motor premium paid</p><p class="cir-v">&pound;562</p></div>'
    '<p class="cir-a">The ABI average motor premium paid was &pound;562 in July to September 2026 '
    '(published 9 November 2026), &pound;11 (2%) up on a year earlier and &pound;4 down on the previous quarter, '
    'from ABI\'s tracker of over 28 million policies, so if your renewal is well above that, '
    'shop around before auto-renewing.</p>'
    '<table><caption>ABI figures for July to September 2026, published 9 November 2026.</caption><tbody>'
    '<tr><th scope="row">Average premium</th><td>&pound;562</td></tr>'
    '<tr><th scope="row">Change vs last year</th><td>+&pound;11 (2%)</td></tr>'
    '<tr><th scope="row">Change vs last quarter</th><td>-&pound;4</td></tr>'
    '<tr><th scope="row">Claims paid</th><td>&pound;3.2 billion (+8%)</td></tr>'
    '<tr><th scope="row">Average claim</th><td>&pound;4,900</td></tr>'
    '<tr><th scope="row">Average windscreen claim</th><td>&pound;298</td></tr>'
    '</tbody></table>'
    '</section>'
)

# Interactive calculator for /uk-personal-loan-calculator/ only.
PERSONAL_LOAN_CALC = r"""<section class="plc" id="plc-calc" aria-labelledby="plc-title">
<style>
.plc{border:1px solid var(--line);border-left:4px solid var(--brand);border-radius:10px;background:var(--bg);padding:14px;margin:8px 0 26px;min-width:0}
.plc [hidden],.plc-cta[hidden]{display:none!important}
.plc h2{font-size:20px;margin:0 0 8px;line-height:1.3}
.plc h3{font-size:17px;margin:22px 0 8px;line-height:1.3}
.plc p{margin:0 0 12px}
.plc .plc-note{font-size:13.5px;color:var(--mut);line-height:1.5}
.plc-controls{display:grid;grid-template-columns:1fr;gap:12px;margin:14px 0}
.plc-field{background:#fff;border:1px solid var(--line);border-radius:8px;padding:12px;min-width:0}
.plc-field label,.plc-label{display:block;font-size:14px;font-weight:650;color:var(--ink);margin:0 0 6px}
.plc input[type=number],.plc select{width:100%;padding:9px 11px;border:1px solid #cbd5e1;border-radius:8px;background:#fff;color:var(--ink);font-size:16px;line-height:1.4;font-family:inherit;min-height:44px}
.plc input[type=range]{display:block;width:100%;margin:12px 0 2px;accent-color:var(--brand);min-height:28px}
.plc input[aria-invalid=true]{border-color:#b91c1c}
.plc-chips{display:flex;flex-wrap:wrap;gap:7px;margin:8px 0 0}
.plc-chip{border:1px solid #cbd5e1;background:#fff;color:var(--ink);border-radius:999px;padding:6px 12px;font-size:13.5px;font-weight:650;cursor:pointer;font-family:inherit;min-height:38px;line-height:1.3}
.plc-chip:hover,.plc-chip[aria-pressed=true]{background:var(--brand);color:#fff;border-color:var(--brand)}
.plc :focus-visible,.plc-cta :focus-visible{outline:3px solid #f59e0b;outline-offset:2px}
.plc .plc-check{display:flex;align-items:flex-start;gap:8px;font-weight:400;margin:10px 0 0;font-size:13.5px;line-height:1.4}
.plc-check input{margin-top:3px;accent-color:var(--brand)}
.plc-presets{background:#fff;border:1px solid var(--line);border-radius:8px;padding:12px;margin:0 0 16px}
.plc-results{display:grid;grid-template-columns:1fr;gap:10px;margin:0 0 10px}
.plc-card{background:#fff;border:1px solid var(--line);border-radius:8px;padding:12px 14px;display:flex;justify-content:space-between;align-items:center;gap:8px}
.plc-card span{font-size:13.5px;color:var(--mut)}
.plc-card strong{font-size:21px;color:var(--ink);font-variant-numeric:tabular-nums}
.plc-card.main{background:#eff6ff;border-color:var(--brand)}
.plc-card.main strong{color:#1e3a8a;font-size:25px}
.plc-bar{display:flex;height:12px;border-radius:999px;overflow:hidden;background:#f59e0b;margin:12px 0 5px}
.plc-bar i{display:block;background:var(--brand);height:100%}
.plc-legend{display:flex;flex-wrap:wrap;gap:14px;font-size:13px;color:var(--mut);margin-bottom:16px}
.plc-legend b{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;background:var(--brand)}
.plc-legend b.int{background:#f59e0b}
.plc-cliff{background:#fff;border:1px solid var(--line);border-left:4px solid var(--brand);border-radius:8px;padding:14px;margin:0 0 16px}
.plc-cliff.near{background:#fff8e6;border-color:#f2dfae;border-left-color:#d97706}
.plc .plc-cliff h3{margin:0 0 8px}
.plc-cliff table{background:#fff}
.plc .plc-error{background:#fef2f2;border:1px solid #fecaca;color:#991b1b;border-radius:8px;padding:10px 12px;font-size:14px}
.plc table{width:100%;border-collapse:collapse;background:#fff;font-size:14px;margin:8px 0 12px;font-variant-numeric:tabular-nums}
.plc th,.plc td{border:1px solid var(--line);padding:8px 9px;text-align:left;vertical-align:top;line-height:1.4}
.plc thead th{background:#eef2f7;font-size:12.5px;color:var(--ink)}
.plc tbody th{font-weight:650}
.plc .plc-sub{display:block;font-size:12.5px;font-weight:400;color:var(--mut);margin-top:3px}
.plc tr.plc-best td,.plc tr.plc-best th{background:#f0fdf4}
.plc .plc-besttag{display:block;color:#166534;font-size:12px;font-weight:650;margin-top:3px}
.plc details{background:#fff;border:1px solid var(--line);border-radius:8px;padding:11px 13px;margin:10px 0}
.plc summary{cursor:pointer;font-weight:650;font-size:15px}
.plc details[open] summary{margin-bottom:8px}
.plc-cta{background:#eff6ff;border:1px solid #bfdbfe;border-radius:10px;padding:12px 14px;margin:0 0 18px}
.plc-cta .plc-cta-row{display:flex;flex-direction:column;gap:9px;align-items:stretch}
.plc-cta .plc-cta-title{font-size:16px;font-weight:700;color:#1e3a8a;line-height:1.35;margin:0 0 3px}
.plc-cta p{font-size:13.5px;line-height:1.45;margin:0 0 4px;color:var(--ink)}
.plc-cta a.plc-btn{display:block;text-align:center;background:var(--brand);color:#fff;font-weight:700;padding:10px 16px;border-radius:7px;font-size:15px;text-decoration:none;line-height:1.4}
.plc-cta a.plc-btn:hover{background:#1739a8}
.plc-cta .plc-legal{font-size:12px;line-height:1.45;color:#475569;margin:9px 0 0}
.plc-cta.after{margin:0 0 26px}
article .plc-meta{margin-bottom:12px;padding-bottom:10px}
@media(min-width:600px){
.plc{padding:18px}
.plc-controls{grid-template-columns:1fr 1fr}
.plc-controls .plc-wide{grid-column:1 / -1}
.plc-results{grid-template-columns:repeat(3,1fr)}
.plc-card{display:block}
.plc-card span{display:block;margin-bottom:4px}
.plc-cta .plc-cta-row{flex-direction:row;align-items:center;justify-content:space-between;gap:16px}
.plc-cta a.plc-btn{white-space:nowrap}
}
@media(max-width:599px){
.plc table.plc-stack thead{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.plc table.plc-stack,.plc table.plc-stack tbody,.plc table.plc-stack tr,.plc table.plc-stack th,.plc table.plc-stack td{display:block;width:100%}
.plc table.plc-stack tr{border:1px solid var(--line);border-radius:8px;margin:0 0 10px;overflow:hidden;background:#fff}
.plc table.plc-stack th,.plc table.plc-stack td{border:0;border-bottom:1px solid #f0f2f5}
.plc table.plc-stack td{display:flex;justify-content:space-between;gap:12px;text-align:right}
.plc table.plc-stack td:before{content:attr(data-label);font-weight:600;color:var(--mut);text-align:left;flex:0 0 40%}
.plc table.plc-stack td.plc-full{display:block;text-align:left}
.plc table.plc-stack td.plc-full:before{display:none}
}
.plc-static th{width:auto!important}
@media(max-width:599px){.plc-static{font-size:13px}.plc-static th,.plc-static td{padding:6px 5px}}
</style>
<h2 id="plc-title">Calculate your personal loan repayments</h2>
<p class="plc-note">Choose an amount, a term and an APR. Results update as you type, entirely in your browser, with no credit check.</p>
<div class="plc-controls">
<div class="plc-field plc-wide">
<label for="plc-amount">Loan amount (£1,000 to £25,000)</label>
<input type="number" id="plc-amount" min="1000" max="25000" step="1" value="7499" inputmode="numeric">
<input type="range" id="plc-amount-range" min="1000" max="25000" step="1" value="7499" aria-label="Loan amount slider">
<div class="plc-chips" role="group" aria-label="Quick loan amounts">
<button type="button" class="plc-chip" data-amount="3000" aria-pressed="false">£3,000</button>
<button type="button" class="plc-chip" data-amount="5000" aria-pressed="false">£5,000</button>
<button type="button" class="plc-chip" data-amount="7500" aria-pressed="false">£7,500</button>
<button type="button" class="plc-chip" data-amount="10000" aria-pressed="false">£10,000</button>
<button type="button" class="plc-chip" data-amount="15000" aria-pressed="false">£15,000</button>
</div>
</div>
<div class="plc-field">
<label for="plc-term">Repayment term</label>
<select id="plc-term">
<option value="1">1 year (12 months)</option>
<option value="2">2 years (24 months)</option>
<option value="3">3 years (36 months)</option>
<option value="4">4 years (48 months)</option>
<option value="5" selected>5 years (60 months)</option>
<option value="6">6 years (72 months)</option>
<option value="7">7 years (84 months)</option>
</select>
<input type="range" id="plc-term-range" min="1" max="7" step="1" value="5" aria-label="Repayment term slider">
</div>
<div class="plc-field">
<label for="plc-apr">Representative APR (%)</label>
<input type="number" id="plc-apr" min="0" max="100" step="0.01" value="7.5" inputmode="decimal">
<input type="range" id="plc-apr-range" min="0" max="40" step="0.01" value="7.5" aria-label="Representative APR slider">
</div>
</div>
<div class="plc-presets" role="group" aria-label="Lender APR presets">
<span class="plc-label">Use a lender's published APR</span>
<div class="plc-chips">
<button type="button" class="plc-chip" data-lender="santander" aria-pressed="false">Santander (for my amount)</button>
<button type="button" class="plc-chip" data-apr="7.05" aria-pressed="false">Barclays 7.05%</button>
<button type="button" class="plc-chip" data-apr="7.3" aria-pressed="false">NatWest 7.3%</button>
<button type="button" class="plc-chip" data-apr="6.2" aria-pressed="false">Tesco Bank Clubcard 6.2%</button>
<button type="button" class="plc-chip" data-apr="6.6" aria-pressed="false">Tesco Bank 6.6%</button>
</div>
<label class="plc-check"><input type="checkbox" id="plc-follow" checked> Match this APR to Santander's published rate whenever I change the loan amount</label>
</div>
<p class="plc-error" id="plc-error" role="alert" hidden></p>
<noscript><p class="plc-error">Turn on JavaScript to use the interactive calculator. The worked examples further down this page show the same calculations.</p></noscript>
<div id="plc-output">
<div class="plc-results" aria-live="polite" aria-atomic="true">
<div class="plc-card main"><span>Monthly repayment</span><strong id="plc-monthly">£149.39</strong></div>
<div class="plc-card"><span>Total repayable</span><strong id="plc-total">£8,963.35</strong></div>
<div class="plc-card"><span>Total interest cost</span><strong id="plc-interest">£1,464.35</strong></div>
</div>
<div class="plc-bar" aria-hidden="true"><i id="plc-bar" style="width:84%"></i></div>
<div class="plc-legend"><span><b></b>Amount borrowed</span><span><b class="int"></b>Interest</span></div>
<p class="plc-note" id="plc-summary"></p>

<div class="plc-cliff" id="plc-cliff" aria-live="polite">
<h3>UK Rate-Tier Cliff Alert</h3>
<div id="plc-cliff-body"></div>
<button type="button" class="plc-chip" id="plc-step" hidden></button>
</div>

<h3 id="plc-compare-title">Compare UK personal loans for your amount and term</h3>
<p class="plc-note" id="plc-compare-lead"></p>
<table class="plc-stack" aria-labelledby="plc-compare-title">
<thead><tr><th scope="col">Lender</th><th scope="col">APR</th><th scope="col">Monthly repayment</th><th scope="col">Total repayable</th><th scope="col">Total interest</th></tr></thead>
<tbody id="plc-compare"></tbody>
</table>
<p class="plc-note">Only published rates for the selected amount and term are calculated here. Your own quote may be higher. Santander, Barclays, NatWest and Tesco Bank figures were checked on 31 December 2026.</p>

<details id="plc-terms-details" open>
<summary>Compare every term from 1 to 7 years</summary>
<p class="plc-note">These rows keep your chosen amount and APR fixed so you can see what a longer term does to the monthly payment and the total interest.</p>
<table class="plc-stack">
<thead><tr><th scope="col">Term</th><th scope="col">Monthly repayment</th><th scope="col">Total repayable</th><th scope="col">Total interest</th></tr></thead>
<tbody id="plc-terms"></tbody>
</table>
</details>
<details>
<summary>Year by year repayment schedule</summary>
<table class="plc-stack">
<thead><tr><th scope="col">Year</th><th scope="col">Capital repaid</th><th scope="col">Interest paid</th><th scope="col">Balance at year end</th></tr></thead>
<tbody id="plc-schedule"></tbody>
</table>
<button type="button" class="plc-chip" id="plc-csv">Download monthly schedule (CSV)</button>
</details>
</div>
<script>
var PLCCore=(function(){
function loan(p,apr,years){
 var n=years*12;
 var r=apr===0?0:Math.pow(1+apr/100,1/12)-1;
 var m=apr===0?p/n:p*r/(1-Math.pow(1+r,-n));
 var total=m*n;
 return {principal:p,apr:apr,years:years,n:n,r:r,monthly:m,total:total,interest:total-p};
}
function pennies(x){
 return Math.sign(x)*Math.floor(Math.abs(x)*100+0.5+1e-8);
}
function money(x){
 var c=pennies(x),a=Math.abs(c);
 var whole=String(Math.floor(a/100)).replace(/\B(?=(\d{3})+(?!\d))/g,',');
 return (c<0?'-':'')+'£'+whole+'.'+String(a%100).padStart(2,'0');
}
function pounds(x){
 return '£'+String(x).replace(/\B(?=(\d{3})+(?!\d))/g,',');
}
function santander(p){
 if(p<1000||p>25000)return null;
 if(p<3000)return 10.6;
 if(p<5000)return 8.1;
 if(p<7500)return 7.5;
 return 6.8;
}
function lenders(p,y){
 var out=[];
 function add(id,name,url,apr,note){
  out.push({id:id,name:name,url:url,apr:apr,note:note,loan:apr===null?null:loan(p,apr,y)});
 }
 if(y<=5)add('santander','Santander','/santander-personal-loan/',santander(p),'Published rate for this amount. Maximum APR 29.9%.');
 else add('santander','Santander','/santander-personal-loan/',null,'Santander personal loans run for 1 to 5 years.');

 if(y<2||y>5)add('barclays','Barclays','/barclays-personal-loan/',null,'Barclays personal loans run for 2 to 5 years.');
 else if(p>=7500&&p<=15000)add('barclays','Barclays','/barclays-personal-loan/',7.05,'Representative APR. For existing Barclays current account or Barclaycard customers.');
 else add('barclays','Barclays','/barclays-personal-loan/',null,'7.05% APR representative is published for £7,500 to £15,000. No published rate recorded for this amount.');

 if(p>=7500&&p<=19950)add('natwest','NatWest','/natwest-personal-loan/',7.3,'Representative APR. Holiday loans are limited to 5 years.');
 else if(p<7500&&y>5)add('natwest','NatWest','/natwest-personal-loan/',null,'NatWest terms are usually 1 to 5 years below £7,500; home improvements can run longer.');
 else add('natwest','NatWest','/natwest-personal-loan/',null,'7.3% APR representative applies to £7,500 to £19,950. Outside that band NatWest publishes only its 29.9% maximum.');

 if(p<3000){
  add('tesco-club','Tesco Bank (Clubcard)','/tesco-bank-personal-loan/',null,'Tesco Bank personal loans start at £3,000.');
  add('tesco','Tesco Bank (general)','/tesco-bank-personal-loan/',null,'Tesco Bank personal loans start at £3,000.');
 }else if(p>=7500&&y<=5){
  add('tesco-club','Tesco Bank (Clubcard)','/tesco-bank-personal-loan/',6.2,'Representative APR for eligible Clubcard members.');
  add('tesco','Tesco Bank (general)','/tesco-bank-personal-loan/',6.6,'General representative APR, shown here as an illustration. Maximum APR 34.5%.');
 }else{
  add('tesco-club','Tesco Bank (Clubcard)','/tesco-bank-personal-loan/',null,'6.2% APR representative applies to eligible Clubcard members borrowing £7,500 to £25,000 over 1 to 5 years.');
  add('tesco','Tesco Bank (general)','/tesco-bank-personal-loan/',null,'General representative APR is 6.6%. No specific rate recorded for this amount and term.');
 }
 return out;
}
function cliff(p,y){
 var tiers=[{at:3000,from:2500},{at:5000,from:4500},{at:7500,from:7000}];
 var next=null;
 for(var i=0;i<tiers.length;i++){if(p<tiers[i].at){next=tiers[i];break;}}
 if(!next)return null;
 var current=loan(p,santander(p),y);
 var upper=loan(next.at,santander(next.at),y);
 var lowerFactor=loan(1,current.apr,y).total;
 var breakEven=Math.floor(upper.total/lowerFactor)+1;
 while(breakEven>1000&&pennies(loan(breakEven-1,current.apr,y).total-upper.total)>0)breakEven--;
 while(breakEven<next.at&&pennies(loan(breakEven,current.apr,y).total-upper.total)<=0)breakEven++;
 var totalSaving=current.total-upper.total;
 return {
  at:next.at,current:current,upper:upper,extra:next.at-p,
  totalSaving:totalSaving,
  interestSaving:current.interest-upper.interest,
  monthlySaving:current.monthly-upper.monthly,
  breakEven:breakEven,
  near:p>=next.from||pennies(totalSaving)>0
 };
}
function schedule(l){
 var balance=l.principal,rows=[];
 for(var i=1;i<=l.n;i++){
  var interest=balance*l.r;
  var payment=l.monthly;
  var capital=payment-interest;
  balance-=capital;
  if(i===l.n){capital+=balance;payment+=balance;balance=0;}
  rows.push({month:i,payment:payment,capital:capital,interest:interest,balance:balance});
 }
 return rows;
}
return {loan:loan,pennies:pennies,money:money,pounds:pounds,santander:santander,lenders:lenders,cliff:cliff,schedule:schedule};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=PLCCore;
(function(){
var C=PLCCore;
function $(id){return document.getElementById(id);}
var root=$('plc-calc');
if(!root)return;
var amount=$('plc-amount'),amountR=$('plc-amount-range'),term=$('plc-term'),termR=$('plc-term-range'),apr=$('plc-apr'),aprR=$('plc-apr-range'),follow=$('plc-follow');
var current=null,stepTo=null;

function el(tag,text,cls){
 var e=document.createElement(tag);
 if(text!==undefined&&text!==null)e.textContent=text;
 if(cls)e.className=cls;
 return e;
}
function clear(e){while(e.firstChild)e.removeChild(e.firstChild);}
function row(head,values,labels,cls){
 var tr=el('tr',null,cls||'');
 var th=el('th');th.scope='row';
 if(head&&head.nodeType)th.appendChild(head);else th.textContent=head;
 tr.appendChild(th);
 values.forEach(function(v,i){
  var td=el('td',v);td.setAttribute('data-label',labels[i]);tr.appendChild(td);
 });
 return tr;
}
function num(input){
 var v=input.value.trim();
 return v===''?NaN:Number(v);
}
function yrs(y){return y+(y===1?' year':' years');}
function pct(x){return String(Number(x.toFixed(2)))+'%';}
function setApr(v){
 apr.value=String(v);
 syncAprRange(v);
}
function syncAprRange(v){
 if(!Number.isFinite(v))return;
 aprR.max=String(Math.max(40,Math.ceil(v)));
 aprR.value=String(Math.max(0,Math.min(Number(aprR.max),v)));
}
function validAmount(p){return Number.isInteger(p)&&p>=1000&&p<=25000;}

function renderCliff(p,y){
 var c=C.cliff(p,y),box=$('plc-cliff'),body=$('plc-cliff-body'),btn=$('plc-step');
 clear(body);box.className='plc-cliff';btn.hidden=true;stepTo=null;
 if(!c){
  body.appendChild(el('p','You are at or above £7,500, where Santander publishes its lowest rate in this calculator: 6.8% APR representative. There is no higher, cheaper Santander tier to move into up to £25,000.'));
  if(p>15000){
   var limits=[];
   if(p>15000)limits.push('Barclays publishes 7.05% APR representative only up to £15,000');
   if(p>19950)limits.push('NatWest publishes 7.3% APR representative only up to £19,950');
   body.appendChild(el('p',limits.join(', and ')+'.','plc-note'));
  }
  return;
 }
 if(!c.near){
  body.appendChild(el('p','You are not close to the next Santander rate tier. The next one starts at '+C.pounds(c.at)+', which is '+C.pounds(c.extra)+' more than you entered.'));
  body.appendChild(el('p','At Santander, '+C.pounds(c.at)+' at '+pct(c.upper.apr)+' APR would cost '+C.money(c.upper.total)+' in total over '+yrs(y)+', compared with '+C.money(c.current.total)+' for your current amount at '+pct(c.current.apr)+' APR.','plc-note'));
  if(y>5)body.appendChild(el('p','Santander personal loans run for 1 to 5 years, so this comparison is illustrative only.','plc-note'));
  return;
 }
 box.className='plc-cliff near';
 var ts=C.pennies(c.totalSaving),is=C.pennies(c.interestSaving),ms=C.pennies(c.monthlySaving);
 var lead;
 if(ts>0){
  lead='Borrowing '+C.pounds(c.extra)+' more would reduce your total repayments by '+C.money(c.totalSaving)+' over '+yrs(y)+' with Santander.';
 }else if(is>0){
  lead='Stepping up to '+C.pounds(c.at)+' would save '+C.money(c.interestSaving)+' in interest over '+yrs(y)+' with Santander, but you would still repay '+C.money(-c.totalSaving)+' more overall because you borrowed '+C.pounds(c.extra)+' extra.';
 }else{
  lead='Stepping up to '+C.pounds(c.at)+' lowers Santander\'s APR, but over '+yrs(y)+' it would add '+C.money(-c.totalSaving)+' to your total repayments.';
 }
 var lp=el('p');lp.appendChild(el('strong',lead));body.appendChild(lp);
 body.appendChild(el('p','You are just below Santander\'s '+C.pounds(c.at)+' tier. Its published APR falls from '+pct(c.current.apr)+' to '+pct(c.upper.apr)+' on the whole loan.'));

 var table=el('table',null,'plc-stack');
 var thead=el('thead'),hr=el('tr');
 ['Santander comparison','Monthly repayment','Total repayable','Total interest'].forEach(function(h){var th=el('th',h);th.scope='col';hr.appendChild(th);});
 thead.appendChild(hr);table.appendChild(thead);
 var tb=el('tbody');
 var labels=['Monthly repayment','Total repayable','Total interest'];
 tb.appendChild(row(C.pounds(p)+' at '+pct(c.current.apr)+' APR',[C.money(c.current.monthly),C.money(c.current.total),C.money(c.current.interest)],labels));
 tb.appendChild(row(C.pounds(c.at)+' at '+pct(c.upper.apr)+' APR',[C.money(c.upper.monthly),C.money(c.upper.total),C.money(c.upper.interest)],labels));
 function diff(v,cents){return cents===0?'No change':C.money(Math.abs(v))+(cents>0?' less':' more');}
 tb.appendChild(row('Difference',[diff(c.monthlySaving,ms),diff(c.totalSaving,ts),diff(c.interestSaving,is)],labels));
 table.appendChild(tb);body.appendChild(table);

 if(c.breakEven<c.at){
  body.appendChild(el('p','Over '+yrs(y)+', moving up to '+C.pounds(c.at)+' reduces the total amount repayable if you would otherwise borrow '+C.pounds(c.breakEven)+' or more.','plc-note'));
 }
 if(c.at===7500){
  var others=[];
  C.lenders(7500,y).forEach(function(l){
   if(l.id!=='santander'&&l.loan)others.push(l.name+' '+pct(l.apr)+' APR ('+C.money(l.loan.total)+' total)');
  });
  if(others.length)body.appendChild(el('p','£7,500 is also where the other lenders here start publishing their representative rates. For '+yrs(y)+': '+others.join('; ')+'. These lenders do not have a recorded rate for your current amount, so no saving is calculated for them.','plc-note'));
 }
 if(y>5)body.appendChild(el('p','Santander personal loans run for 1 to 5 years, so this comparison is illustrative only.','plc-note'));
 body.appendChild(el('p','This alert always uses Santander\'s published tiers, whatever APR you have entered above. Only borrow more if the extra cost and monthly payment suit your budget.','plc-note'));
 stepTo=c.at;btn.textContent='Show me '+C.pounds(c.at);btn.hidden=false;
}

function render(){
 var p=num(amount),y=num(term),errors=[];
 if(follow.checked&&validAmount(p))setApr(C.santander(p));
 var a=num(apr);
 var okP=validAmount(p),okY=Number.isInteger(y)&&y>=1&&y<=7,okA=Number.isFinite(a)&&a>=0&&a<=100;
 amount.setAttribute('aria-invalid',String(!okP));
 apr.setAttribute('aria-invalid',String(!okA));
 if(!okP)errors.push('Enter a whole loan amount from £1,000 to £25,000.');
 if(!okY)errors.push('Choose a term from 1 to 7 years.');
 if(!okA)errors.push('Enter an APR from 0% to 100%.');
 var err=$('plc-error');
 if(errors.length){
  err.textContent=errors.join(' ');err.hidden=false;$('plc-output').hidden=true;current=null;return;
 }
 err.hidden=true;$('plc-output').hidden=false;
 var l=C.loan(p,a,y);current=l;
 $('plc-monthly').textContent=C.money(l.monthly);
 $('plc-total').textContent=C.money(l.total);
 $('plc-interest').textContent=C.money(l.interest);
 $('plc-bar').style.width=(l.total?100*p/l.total:100).toFixed(2)+'%';
 $('plc-summary').textContent=C.pounds(p)+' over '+yrs(y)+' ('+l.n+' monthly payments) at '+pct(a)+' APR.';

 Array.prototype.forEach.call(root.querySelectorAll('[data-amount]'),function(b){
  b.setAttribute('aria-pressed',String(Number(b.getAttribute('data-amount'))===p));
 });
 Array.prototype.forEach.call(root.querySelectorAll('[data-apr]'),function(b){
  b.setAttribute('aria-pressed',String(!follow.checked&&Number(b.getAttribute('data-apr'))===a));
 });
 root.querySelector('[data-lender]').setAttribute('aria-pressed',String(follow.checked));

 renderCliff(p,y);

 var list=C.lenders(p,y),best=null;
 list.forEach(function(x){if(x.loan&&(best===null||C.pennies(x.loan.total)<best))best=C.pennies(x.loan.total);});
 var comp=$('plc-compare');clear(comp);
 $('plc-compare-lead').textContent='Estimated repayments for '+C.pounds(p)+' over '+yrs(y)+', using each lender\'s own published rate. Changing the APR above does not change this table.';
 list.forEach(function(x){
  var head=el('div');
  var link=el('a',x.name);link.href=x.url;head.appendChild(link);
  head.appendChild(el('span',x.note,'plc-sub'));
  var isBest=x.loan&&C.pennies(x.loan.total)===best;
  if(isBest)head.appendChild(el('span','Lowest calculated total','plc-besttag'));
  var vals=x.loan?[pct(x.apr),C.money(x.loan.monthly),C.money(x.loan.total),C.money(x.loan.interest)]:['Not listed','Not listed','Not listed','Not listed'];
  comp.appendChild(row(head,vals,['APR','Monthly repayment','Total repayable','Total interest'],isBest?'plc-best':''));
 });

 var terms=$('plc-terms');clear(terms);
 for(var t=1;t<=7;t++){
  var q=C.loan(p,a,t);
  terms.appendChild(row(yrs(t)+(t===y?' (selected)':''),[C.money(q.monthly),C.money(q.total),C.money(q.interest)],['Monthly repayment','Total repayable','Total interest'],t===y?'plc-best':''));
 }

 var rows=C.schedule(l),sched=$('plc-schedule');clear(sched);
 for(var k=0;k<y;k++){
  var cap=0,inte=0;
  for(var j=0;j<12;j++){cap+=rows[k*12+j].capital;inte+=rows[k*12+j].interest;}
  sched.appendChild(row('Year '+(k+1),[C.money(cap),C.money(inte),C.money(rows[k*12+11].balance)],['Capital repaid','Interest paid','Balance at year end']));
 }
}

function amountChanged(fromRange){
 if(fromRange)amount.value=amountR.value;
 else if(validAmount(num(amount)))amountR.value=amount.value;
 render();
}
amount.addEventListener('input',function(){amountChanged(false);});
amountR.addEventListener('input',function(){amountChanged(true);});
term.addEventListener('change',function(){termR.value=term.value;render();});
termR.addEventListener('input',function(){term.value=termR.value;render();});
apr.addEventListener('input',function(){follow.checked=false;syncAprRange(num(apr));render();});
aprR.addEventListener('input',function(){follow.checked=false;apr.value=aprR.value;render();});
follow.addEventListener('change',render);
Array.prototype.forEach.call(root.querySelectorAll('[data-amount]'),function(b){
 b.addEventListener('click',function(){amount.value=b.getAttribute('data-amount');amountChanged(false);});
});
Array.prototype.forEach.call(root.querySelectorAll('[data-apr]'),function(b){
 b.addEventListener('click',function(){follow.checked=false;setApr(Number(b.getAttribute('data-apr')));render();});
});
root.querySelector('[data-lender]').addEventListener('click',function(){follow.checked=true;render();});
$('plc-step').addEventListener('click',function(){
 if(stepTo!==null){amount.value=String(stepTo);amountChanged(false);amount.focus({preventScroll:true});}
});
$('plc-csv').addEventListener('click',function(){
 if(!current)return;
 var lines=['Month,Payment (GBP),Capital (GBP),Interest (GBP),Balance (GBP)'];
 C.schedule(current).forEach(function(r){
  lines.push([r.month,r.payment.toFixed(2),r.capital.toFixed(2),r.interest.toFixed(2),r.balance.toFixed(2)].join(','));
 });
 var blob=new Blob([lines.join('\r\n')+'\r\n'],{type:'text/csv;charset=utf-8'});
 var url=URL.createObjectURL(blob),link=document.createElement('a');
 link.href=url;link.download='compare100-loan-schedule.csv';
 document.body.appendChild(link);link.click();document.body.removeChild(link);
 setTimeout(function(){URL.revokeObjectURL(url);},1000);
});
render();
})();
</script>
</section>"""

def personal_loan_cta(after=False):
    href = ABOVE_FOLD_ALTERNATIVES['santander-personal-loan']['rows'][0][3]
    title = ('Ready to compare personal loan options?' if after
             else 'Compare personal loans with Loan.co.uk')
    text = ('Loan.co.uk is a UK credit broker comparing personal and homeowner loan options across multiple lenders.'
            if after else 'A UK credit broker comparing options across multiple lenders.')
    return (
        '<aside class="plc-cta' + (' after' if after else '') + '" aria-label="Loan.co.uk advertisement">'
        '<div class="plc-cta-row"><div><p class="plc-cta-title">' + title + '</p>'
        '<p>' + text + ' <strong>Ad:</strong> we may earn a commission at no extra cost to you.</p></div>'
        '<a class="plc-btn" href="' + href + '" rel="sponsored noopener" target="_blank" '
        'data-partner="loan-co-uk-personal-loan">Check loans at Loan.co.uk</a></div>'
        '<p class="plc-legal">' + r"""<strong>Compare100.com is not a financial adviser and is not authorised or regulated by the Financial Conduct Authority.</strong> Everything on this site is general information, not personal advice. We do not know your circumstances and cannot tell you which product to buy. For regulated advice speak to an FCA-authorised adviser; for free impartial guidance, <a href="https://www.moneyhelper.org.uk/" rel="nofollow noopener" target="_blank">MoneyHelper</a> is government-backed.""" + '</p></aside>'
    )

def render_rewritten(p, pc, parent, cr, sibs, cta=None):
    """Render a page that has rewritten structured content."""
    IS_EDITORIAL = not p.get('pros') and not p.get('cons') and not p.get('verdict', '').strip()
    facts = ''.join(f'<tr><th>{esc(html.unescape(f["label"]))}</th><td>{f["value"]}</td></tr>'
                    for f in p.get('key_facts', []))
    facts = f'<table class="facts"><tbody>{facts}</tbody></table>' if facts else ''
    calc = (PRICE_RISES_2027_CALC if p.get('slug') == 'uk-broadband-mobile-price-rises-2027'
            else PRICE_RISE_SWITCH_CALC if p.get('slug') == 'uk-broadband-mobile-price-rise-calculator'
            else CASH_ISA_TAX_CALC if p.get('slug') == 'uk-cash-isa-vs-savings-tax-calculator'
            else BALANCE_TRANSFER_CALC if p.get('slug') == 'uk-balance-transfer-calculator'
            else PERSONAL_LOAN_CALC if p.get('slug') == 'uk-personal-loan-calculator' else '')
    secs = ''.join(f'<h2>{esc(s["heading"])}</h2>{s["html"]}' for s in p.get('sections', []))
    pros = ''.join(f'<li>{esc(x)}</li>' for x in p.get('pros', []))
    cons = ''.join(f'<li>{esc(x)}</li>' for x in p.get('cons', []))
    pc_html = (f'<div class="pc"><div class="pros"><h3>Where it wins</h3><ul>{pros}</ul></div>'
               f'<div class="cons"><h3>Things to keep in mind</h3><ul>{cons}</ul></div></div>'
               ) if (pros or cons) else ''
    verdict = (f'<div class="verdict"><h3>Our verdict</h3><p>{p["verdict"]}</p></div>'
               if p.get('verdict', '').strip() else '')
    faqs = p.get('faqs', [])
    faq_html = ''
    if faqs:
        items = ''.join(f'<details><summary>{esc(f["q"])}</summary><p>{f["a"]}</p></details>'
                        for f in faqs)
        faq_html = f'<div class="faq"><h2>Common questions</h2>{items}</div>'
    checked = p.get('checked', datetime.now().strftime('%d %B %Y'))

    # The only call to action used to live in the sidebar, which on a phone sits
    # BELOW the whole article — a reader had to scroll past 10,000 characters to
    # reach it. Put one under the intro, where someone who is already convinced
    # can act, and one after the verdict for someone who read to the end.
    def cta_block(label):
        if not (cta and cta[0]):
            return ''
        url, btn, name = cta
        # The commission line is wrong on a page that declares a different
        # interest - a referral link that pays nothing, a provider with no
        # affiliate programme. Those pages state their interest once, in the
        # disclosure, and the button says only where it goes.
        _note = ('We may earn a commission. It costs you nothing extra.'
                 if not p.get('disclosure') else 'It costs you nothing extra.')
        return (f'<div class="cta"><div><strong>{esc(label)}</strong>'
                f'<span>Opens {esc(name)} in a new tab. {_note}</span></div>'
                f'<a class="btn" href="{url}" rel="sponsored nofollow noopener" '
                f'target="_blank" data-partner="{esc(p.get("slug",""))}">{esc(btn)}</a></div>')

    if IS_EDITORIAL:
        _meta_line = (
            f'<div class="meta">Checked <time datetime="{esc(p.get("date", "2026-12-20"))}">20 Dec 2026</time> '
            f'&middot; UK providers verified monthly &middot; <a href="#methodology">How we check</a></div>'
            if p.get('slug') == 'uk-broadband-mobile-price-rise-calculator'
            else (f'<div class="meta">Checked <time datetime="{esc(p.get("date", "2026-12-21"))}">21 Dec 2026</time> '
                  f'&middot; Pure UK maths, no credit check &middot; <a href="#how-we-calculate">How we calculate</a></div>')
            if p.get('slug') == 'uk-balance-transfer-calculator'
            else f'<div class="meta">Last updated {checked}</div>'
        )
        body = (f'<h1>{esc(p["title"])}</h1>'
                + _meta_line
                + p.get('intro','') + calc + facts + secs + faq_html)
        if p.get('slug') == 'car-insurance-renewal-went-up-uk':
            # Reuse the exact commission CTA from /admiral-car-insurance-review/.
            _adm = next(x for x in posts if x['slug'] == 'admiral-car-insurance-review')
            _adm_rw = REWRITTEN.get(_adm['slug']) or {}
            _adm_btn = (_adm_rw.get('btn') or '').strip() or _adm['btn']
            _adm_note = ('We may earn a commission. It costs you nothing extra.'
                         if not _adm_rw.get('disclosure') else 'It costs you nothing extra.')
            _renewal_primary = ''
            if _adm['offer_url']:
                _renewal_primary = (
                    f'<div class="cta"><div><strong>{esc("Check what you would pay")}</strong>'
                    f'<span>Opens {esc(_adm["title"])} in a new tab. {_adm_note}</span></div>'
                    f'<a class="btn" href="{_adm["offer_url"]}" rel="sponsored nofollow noopener" '
                    f'target="_blank" data-partner="{esc(_adm["slug"])}">{esc(_adm_btn)}</a></div>')
            body = (f'<h1>{esc(p["title"])}</h1>'
                    + _meta_line
                    + RENEWAL_ANSWER_TOP
                    + disclosure_for(p)
                    + p.get('intro','') + _renewal_primary + render_alt_table(p['slug'])
                    + calc + facts + secs + faq_html
                    + '<p>Compare100 is an independent UK comparison site, run by one person and paid by '
                      'affiliate commission. We do not sell, arrange or advise on financial products, so we '
                      'are not regulated by the Financial Conduct Authority, and nothing here is advice. We '
                      'do not cover the whole of the market.</p>')
        if p.get('slug') == 'uk-personal-loan-calculator':
            body = (LOAN_HOOK_TOP + f'<h1>{esc(p["title"])}</h1>'
                    '<div class="meta plc-meta">By <a href="/about-us/#andrew-king">Andrew King</a>, Compare100.com. '
                    'Rates checked 31 December 2026 &middot; '
                    'Runs in your browser, no credit check &middot; '
                    '<a href="#how-we-calculate">How we calculate</a></div>'
                    + p.get('intro', '') + personal_loan_cta() + calc
                    + personal_loan_cta(after=True) + facts + secs + faq_html)
    else:
        _meta = (f'<div class="meta">Rates and terms checked {checked} &middot; '
                 f'{catname.get(pc,"")} &middot; By <a href="/about-us/#andrew-king">Andrew King</a> '
                 f'&middot; <a href="/how-we-compare/">How we compare</a></div>')
        # Aldermore savings: named byline in the same form as the loan calculator
        # (Scarlett, 30 Dec 2026). Every other provider page keeps the line above.
        if p.get('slug') == 'aldermore-savings-account':
            _meta = ('<div class="meta">By <a href="/about-us/#andrew-king">Andrew King</a>, Compare100.com. '
                     f'Rates checked {checked} &middot; <a href="/how-we-compare/">How we compare</a></div>')
        # Admiral car: lead with a short answer, then the existing facts table,
        # comparison box and quote button, before the longer review copy.
        if p.get('slug') == 'admiral-car-insurance-review':
            _answer = (p.get('answer') or '').strip()
            body = (f'<h1>{esc(p["title"])}</h1>'
                    + (f'<div class="answer">{_answer}</div>' if _answer else '')
                    + CAR_RENEWAL_SOCIAL_EXAMPLE
                    + _meta
                    + disclosure_for(p) + render_alt_jump(p['slug'])
                    + facts + render_alt_table(p['slug'])
                    + cta_block('Check what you would pay') + note_html(p['slug'])
                    + p.get('intro', '') + calc + secs + pc_html
                    + faq_html + verdict + cta_block('Ready to compare?')
                    + f'<p class="checked">Figures were taken from each provider\'s own published '
                      f'terms on {checked}. Variable rates can change at any time. Confirm the '
                      f'current rate with the provider before applying.</p>')
        else:
            # Aldermore savings: short answer straight under the byline, built only
            # from figures already in this page's rewritten copy.
            _ald_answer = ''
            if p.get('slug') == 'aldermore-savings-account' and (p.get('answer') or '').strip():
                _ald_answer = f'<div class="answer">{p["answer"].strip()}</div>'
            # National Rail sells no tickets. The Trainline box uses the exact
            # Partnerize URL stored as learn_more_url on the Trainline export.
            _trainline_box = ''
            if p.get('slug') == 'national-rail-train-tickets':
                _trainline_box = (
                    '<div class="offer"><p><strong>Compare fares on Trainline</strong></p>'
                    '<p>National Rail plans the journey and publishes the fare rules. '
                    'It does not sell the ticket. Trainline is a licensed retailer: '
                    'check the fare, any split tickets and the booking fee before you pay.</p>'
                    '<a class="btn" href="https://prf.hn/click/camref:1011l5gMiz/creativeref:1101l91392" '
                    'rel="sponsored nofollow noopener" target="_blank" '
                    'data-partner="trainline-train-tickets">Compare fares on Trainline</a></div>')
            body = (f'<h1>{esc(p["title"])}</h1>'
                    + _meta
                    + _ald_answer
                    + disclosure_for(p) + _trainline_box + render_alt_jump(p['slug']) + intro_with_alt(p)
                    # FAQs sit BEFORE the verdict so the page closes on the verdict and
                    # its button. Questions are supporting detail; the verdict is the
                    # closing argument, and it should be the last thing read.
                    + cta_block('Check what you would pay') + note_html(p['slug'])
                    + facts + calc + secs + pc_html
                    + faq_html + verdict + cta_block('Ready to compare?')
                    + f'<p class="checked">Figures were taken from each provider\'s own published '
                      f'terms on {checked}. Variable rates can change at any time. Confirm the '
                      f'current rate with the provider before applying.</p>')
    return body, faqs

# Three faults the WordPress copy carries, all of them on pages that have not been
# rewritten yet and none of them on a page that has. They are fixed here, at the end
# of the build, because that is where every link already gets checked - and because
# 191 pages are still waiting their turn in a queue that writes one page a day.
#
# 1. Links to a GOOGLE SEARCH FOR OUR OWN PAGE:
#       google.com/search?q=https://compare100.com/oneweb-satellite-internet/
#    Thirty-five of them. A reader who clicks one lands on a Google results page
#    instead of our page, and the link equity goes to Google. Unwrap to the path.
# 2. ANCHORS WITH href="" - 122 of them, one per page, every one reading
#    "Compare100.com". An empty href re-loads the current page, so it is a broken
#    link that no link checker reports. Keep the words, drop the anchor.
# 3. INTERNAL LINKS WITH target="_blank" - 1,312 of them. Every internal link on
#    those pages opens a new tab. Nobody wants forty tabs, and it is a WCAG 3.2.5
#    complaint waiting to happen. Links to files under /wp-content keep their
#    target: opening a PDF or an image in a new tab is a reasonable thing to do.
# 4. DUPLICATED ATTRIBUTES on 162 anchors across 143 pages. The WordPress copy
#    already carried target="_blank" rel="noreferrer noopener", and the affiliate
#    wrapper appends its own rel="sponsored nofollow noopener" to the same tag.
#    A browser uses the FIRST rel it sees, so on every one of those links the
#    sponsored and nofollow tokens are silently discarded - paid links going out
#    undisclosed. Merge the tokens into one rel instead of trusting attribute
#    order, and keep a single target.
# The wrapper comes in two shapes - /search?q=<url> and /url?sa=E&source=gmail&q=<url>
# - so the target is found by reading the q parameter wherever it sits, not by
# assuming it comes first. Our own URLs become a path, never an absolute
# https://compare100.com/... link: the site must keep working if the domain moves.
# Other people's URLs (one link to Ofgem goes through a Google search for Ofgem)
# point at the site they name.
_GOOGLE_HREF = re.compile(
    r'href="(https?://(?:www\.)?google\.[a-z.]+/(?:search|url)\?[^"]*)"', re.I)
_OWN_URL = re.compile(r'https?://(?:www\.)?compare100\.com(/[^\s"]*)', re.I)

def _unwrap_google(m):
    query = m.group(1).replace('&amp;', '&').split('?', 1)[1]
    target = next((p[2:] for p in query.split('&') if p.startswith('q=')), '')
    if not target.lower().startswith(('http://', 'https://')): return m.group(0)
    own = _OWN_URL.match(target)
    return f'href="{own.group(1) if own else target}"'
_EMPTY_A = re.compile(r'<a\b[^>]*href=""[^>]*>(.*?)</a>', re.S | re.I)

# INVISIBLE LINKS. Reported by Google Safe Browsing on 8 October 2026 as social
# engineering content, with /tesco-bank-personal-loan/ given as the sample URL.
#
# The WordPress copy carries anchors with a real href and NOTHING between the
# tags - <a href="https://www.tescobank.com/loans/" rel="sponsored nofollow
# noopener" target="_blank"></a> - bulk-appended to the end of paragraphs. They
# render as nothing, so a reader cannot see them, cannot choose them, and cannot
# tell the page links out at all. To a classifier that is hidden or injected
# content, which is how Safe Browsing read it.
#
# _EMPTY_A above is the opposite fault: href="" is a dead DESTINATION and the
# words inside are worth keeping. Here the destination is real and the LINK TEXT
# is missing, so the whole anchor goes. An anchor wrapping an image, icon or
# control is left alone - it is visible and clickable without text, and 405 of
# those are legitimate (every card and logo link on the site).
_INVIS_A = re.compile(r'<a\b(?![^>]*href="")[^>]*href="[^"]+"[^>]*>(.*?)</a>', re.S | re.I)
_HAS_MEDIA = re.compile(r'<(img|svg|picture|video|canvas|input|button|iframe)\b', re.I)
# FABRICATED INTEREST RATES. Found 9 October 2026 while answering the Safe
# Browsing notice. Two WordPress pages advertised a representative APR that no
# lender has ever offered: 3.4% for Tesco Bank and 3.9% for NatWest, under each
# bank's own logo, beside a button into their loan application.
#
# Tesco Bank's real general representative APR is 6.6% and NatWest's is 7.9%,
# both read from the lenders' own pages, 9 October 2026 and re-read 8 November
# 2026, when NatWest's had moved from 7.2% to 7.9%. The cheapest personal loan
# in the whole UK market was 5.9%, so both invented figures were below anything
# obtainable anywhere - not a stale rate, a fiction.
#
# A third page, santander-mortgage-deals, advertised "fixed rates as low as
# 3.99%" and called that figure a representative APR. Santander's current rate
# bulletin is effective 5 November 2026; its published Standard Variable Rate is
# 6.75% and its Follow-on Rate 7.25% (base plus 3.25%) from 3 December 2026, both
# read 8 November 2026. The bulletin's own rate tables sit behind bot protection
# and could not be read, so no replacement fixed rate is quoted here: the text
# points at the dated bulletin instead, and stops calling a fixed rate an APRC.
#
# The four un-rewritten pension pages carried the same shape of problem: a bare
# "fees start as low as 0.5%" (0.6% on Scottish Widows) with no product behind
# it, and standard-life-pension opened by crediting Legal & General with
# Standard Life's products. Replaced with product-specific charges read from
# each provider on 8 November 2026: L&G Personal Pension 0.25% service plus
# 0.31% fund management; Scottish Widows Ready-Made 0.3% admin (min 5 a month)
# plus 0.1% fund and up to 0.19% transaction costs; Standard Life ready-made
# 0.55% total (0.45 service + 0.10 fund, their figures as at 9 October 2026).
# The 60,000 annual allowance is also qualified on all four, because it is not
# an unconditional entitlement.
#
# The same pass corrects three overstatements the WordPress copy makes about
# both products: Tesco Bank's minimum loan is 3,000 rather than 1,000 and its
# 6.2% Clubcard rate is a different offer from its 6.6% representative example;
# NatWest's 50,000 ceiling applies to existing customers only, 35,000 to new
# ones, and its 1-to-8-year term depends on the amount and the purpose, running
# to 10 years only on qualifying home improvements. All read 8 November 2026.
#
# Quoting credit terms for a named lender is a financial promotion, so a wrong
# figure here is a regulatory problem as well as a deceptive one. Corrected at
# build time rather than by hand because the source is the WordPress export,
# which is read-only and still holds the original numbers.
#
# This is a stopgap that makes the pages truthful. Both still need a proper
# rewrite from the lenders' published terms.
FALSE_RATES = {
    "natwest-personal-loan": [
        ("3.9% APR", "7.9% APR"),
        ("You can borrow amounts from \u00a31,000 to \u00a350,000.", "You can borrow amounts from \u00a31,000 to \u00a350,000 as an existing customer, or up to \u00a335,000 as a new one."),
        ("Choose a repayment period from 1 to 8 years.", "Repayment terms depend on the amount and the purpose: 1 to 5 years below \u00a37,500 and on holiday loans, up to 8 years on qualifying loans of \u00a37,500 or more, and up to 10 years for qualifying home improvements."),
        ("Flexible terms from 1 to 8 years", "Flexible terms of up to 8 years, or 10 for qualifying home improvements,"),
    ],
    "legal-general-pension": [
        ("Fees start as low as 0.5% annually. Consequently, more of your money remains invested and contributes to your growth over the long term.", "L&amp;G's advertised Personal Pension carries a service charge of 0.25% a year plus a Fund Management Charge of 0.31%, which is about 0.56% a year in total. Workplace pensions and other options are charged differently, so check the figures for the plan you are offered."),
        ("While starting at 0.5%, fees can vary depending on the specific funds you choose.", "Charges vary with the option and the funds you choose: the advertised Personal Pension is 0.25% plus a 0.31% Fund Management Charge, while a workplace plan or a self-selected fund can cost more."),
        ("contribute up to \u00a360,000 per year. This allows for substantial annual growth within your pension.", "contribute up to \u00a360,000 a year across all your pensions under the standard annual allowance, though your own allowance and the contributions you can claim tax relief on may be lower."),
    ],
    "scottish-widows-pension": [
        ("fees start as low as 0.6% annually. Indeed, this ensures more of your money remains invested and contributes to long-term growth.", "its current Ready-Made Pension charges an administration account fee of 0.3% a year, taken monthly with a minimum of \u00a35 a month, plus fund ongoing charges of 0.1% and transaction costs of up to 0.19%. Other Scottish Widows pensions are charged differently."),
        ("While starting at 0.6%, fees can vary depending on the specific funds you choose.", "The Ready-Made Pension's 0.3% administration fee carries a \u00a35 a month minimum, which bites hardest on a small pot, and fund charges and transaction costs sit on top of it."),
        ("contribute up to \u00a360,000 per year. This means, in essence, substantial annual growth is possible within your pension.", "contribute up to \u00a360,000 a year across all your pensions under the standard annual allowance, though your own allowance and the contributions you can claim tax relief on may be lower."),
    ],
    "standard-life-pension": [
        ("Legal &amp; General provides both personal pensions and SIPPs (Self-Invested Personal Pensions), catering to various retirement goals.", "Standard Life provides both personal pensions and SIPPs (Self-Invested Personal Pensions), catering to various retirement goals."),
        ("fees start as low as 0.5% annually. Indeed, more of your money remains invested and contributes to your growth over the long term.", "the published total charge on its ready-made Personal Pension option is 0.55% a year, made up of a 0.45% service charge and a 0.10% fund charge, on figures Standard Life says are correct as at 9 October 2026. Other investments you select may cost more or less."),
        ("While starting at 0.5%, fees can vary depending on the specific funds you choose or if you opt for a SIPP.", "The 0.55% on the ready-made option is not a floor for every plan: charges vary across the fund range and with a SIPP."),
        ("contribute up to \u00a360,000 per year. This means, in essence, substantial annual growth is possible within your pension.", "contribute up to \u00a360,000 a year across all your pensions under the standard annual allowance, though your own allowance and the contributions you can claim tax relief on may be lower."),
    ],
    "pensionbee-pension": [
        ("contribute up to \u00a360,000 per year. This allows for substantial annual growth within your pension.", "contribute up to \u00a360,000 a year across all your pensions under the standard annual allowance, though your own allowance and the contributions you can claim tax relief on may be lower."),
    ],
    "santander-mortgage-deals": [
        ("Fixed rates from 3.99%", "Current fixed rates from its 5 November 2026 rate bulletin"),
        ("as low as 3.99% for a 60% LTV (Loan-to-Value). However, rates may vary based on LTV and product.", "set out in Santander's rate bulletin effective 5 November 2026, where the rate on any one deal depends on the loan to value, the product and the fee. Santander's published Standard Variable Rate is 6.75% from 3 December 2026 and its Follow-on Rate 7.25%, which is the Bank of England base rate plus 3.25%."),
        ("Representative APR:", "Initial fixed interest rate:"),
        ("The 3.99% rate is representative and subject to LTV.", "An initial fixed rate is not an APRC, and the figure on any deal depends on the loan to value, the product and the fee."),
    ],
    "tesco-bank-personal-loan": [
        ("3.4% APR", "6.6% APR"),
        ("Borrow &pound;1k-&pound;35k", "Borrow &pound;3k-&pound;35k"),
        ("Borrow \u00a31k-\u00a335k", "Borrow \u00a33k-\u00a335k"),
        # the JSON-LD copy escapes the pound sign, so it needs the literal text
        (r"Borrow \u00a31k-\u00a335k", r"Borrow \u00a33k-\u00a335k"),
        ("You can borrow amounts from \u00a31,000 to \u00a335,000.", "You can borrow amounts from \u00a33,000 to \u00a335,000."),
        ("Rates start at a competitive 6.6% APR representative, typically for loans between \u00a37,500 and \u00a325,000.", "Tesco Bank's lowest advertised rate is 6.2% APR representative, for eligible Clubcard members borrowing \u00a37,500 to \u00a325,000 over 1 to 5 years; its general representative example is 6.6% APR."),
        # Positive-tone wording (25 Dec 2026): same facts, stated neutrally.
        ("Consequently, you avoid hidden costs, making the Tesco Bank Personal Loan transparent and cost-effective.",
         "That keeps the cost clear from the start, making the Tesco Bank Personal Loan transparent and cost-effective."),
        ("However, the actual rate depends on your credit score and other financial factors.",
         "The actual rate you're offered depends on your credit score and other financial factors."),
        ("However, early full repayment incurs a two-month interest fee.",
         "If you repay the loan in full early, a two-month interest fee applies."),
        ("While the Tesco Bank's Personal Loan offers compelling benefits, it's crucial to be aware of these points:",
         "Alongside the benefits of the Tesco Bank Personal Loan, here are the key points to know:"),
        ("The 6.6% APR representative is not guaranteed for everyone.",
         "The 6.6% APR representative isn't the rate every applicant will receive."),
        ("Tesco Bank will conduct a thorough assessment, and a poor credit score may result in rejection or higher rates.",
         "Tesco Bank will carry out a thorough assessment, and your credit history helps decide whether you're approved and the rate you're offered."),
    ],
}

_REL_ATTR = re.compile(r'\srel="([^"]*)"', re.I)
_TGT_ATTR = re.compile(r'\starget="([^"]*)"', re.I)

def _dedupe_attrs(tag):
    """One rel, one target, with every rel token kept."""
    rels = _REL_ATTR.findall(tag)
    tgts = _TGT_ATTR.findall(tag)
    if len(rels) < 2 and len(tgts) < 2: return tag, False
    seen, merged = set(), []
    for _r in rels:
        for _t in _r.split():
            if _t.lower() not in seen:
                seen.add(_t.lower()); merged.append(_t)
    tag = _REL_ATTR.sub('', tag)
    tag = _TGT_ATTR.sub('', tag)
    ins = ''
    if merged: ins += f' rel="{" ".join(merged)}"'
    if tgts: ins += f' target="{tgts[0]}"'
    return tag[:-1].rstrip() + ins + '>', True

# DEADLINK: after everything is written, resolve or unwrap links that go nowhere.
def resolve_dead_links():
    import difflib
    real, realfiles = set(), set()
    for r, _d, fs in os.walk(OUT):
        _rel = os.path.relpath(r, OUT).replace('\\', '/')
        _pre = '' if _rel == '.' else _rel + '/'
        for _f in fs:                     # every real file is a valid link target
            realfiles.add(('/' + _pre + _f).replace('//', '/'))
        if 'index.html' in fs:
            real.add(('/' + _rel + '/').replace('//', '/'))
    real.add('/')
    slugmap = {u.strip('/').split('/')[-1]: u for u in real if u.strip('/')}
    fixed = unwrapped = degoogled = emptied = detargeted = deduped = invisible = 0
    rates = 0
    for r, _d, fs in os.walk(OUT):
        if 'index.html' not in fs: continue
        p = os.path.join(r, 'index.html')
        h = open(p, encoding='utf-8').read()
        orig = h
        def sub(m):
            nonlocal fixed, unwrapped
            href, inner = m.group(1), m.group(2)
            base = href.split('#')[0].split('?')[0].replace('&amp;', '&').split('&')[0]
            if not base.startswith('/') or base.startswith('/wp-content'): return m.group(0)
            if base in realfiles: return m.group(0)   # a file, not a pretty URL
            key = base if base.endswith('/') else base + '/'
            if key in real: return m.group(0)
            tail = key.strip('/').split('/')[-1]
            if tail in slugmap:
                fixed += 1
                return f'<a href="{slugmap[tail]}">{inner}</a>'
            near = difflib.get_close_matches(tail, slugmap.keys(), n=1, cutoff=0.86)
            if near:
                fixed += 1
                return f'<a href="{slugmap[near[0]]}">{inner}</a>'
            unwrapped += 1
            return inner                      # dead: keep the words, drop the link
        h, _n = _GOOGLE_HREF.subn(_unwrap_google, h)
        degoogled += _n
        h = re.sub(r'<a href="([^"]+)"[^>]*>(.*?)</a>', sub, h, flags=re.S)

        def _dedupe(m):
            nonlocal deduped
            tag, changed = _dedupe_attrs(m.group(0))
            if changed: deduped += 1
            return tag
        h = re.sub(r'<a\b[^>]*>', _dedupe, h)

        def _empty(m):
            nonlocal emptied
            emptied += 1
            return m.group(1)                 # keep the words, drop the dead anchor
        h = _EMPTY_A.sub(_empty, h)

        def _invisible(m):
            nonlocal invisible
            inner = m.group(1)
            if re.sub(r'<[^>]+>', '', inner).strip(): return m.group(0)   # has words
            if _HAS_MEDIA.search(inner): return m.group(0)                # has a picture
            invisible += 1
            return ''                        # nothing visible, nothing to keep
        h = _INVIS_A.sub(_invisible, h)

        _slug = os.path.basename(r)
        for _old, _new in FALSE_RATES.get(_slug, ()):
            if _old in h:
                rates += h.count(_old)
                h = h.replace(_old, _new)

        def _detarget(m):
            nonlocal detargeted
            tag = m.group(0)
            if 'target="_blank"' not in tag: return tag
            href = re.search(r'href="([^"]*)"', tag)
            if not href or not href.group(1).startswith('/'): return tag
            if href.group(1).startswith('/wp-content'): return tag
            detargeted += 1
            return re.sub(r'\s*target="_blank"', '', tag)
        h = re.sub(r'<a\b[^>]*>', _detarget, h)

        if h != orig: open(p, 'w', encoding='utf-8').write(h)
    print(f'links   {fixed} repointed, {unwrapped} dead links unwrapped, '
          f'{degoogled} unwrapped from a Google search, {emptied} empty anchors dropped, '
          f'{invisible} invisible links removed, '
          f'{rates} fabricated rates corrected, '
          f'{detargeted} internal links no longer open a new tab, '
          f'{deduped} anchors with duplicated rel/target merged')

# ---------------------------------------------------------------- write
# Some of the WordPress copy is double-encoded at source ("S&amp;amp;P" in the export,
# which renders on screen as "S&amp;P"). Collapse one layer on the way out so readers
# see "S&P" and an em dash instead of the entity spelt out.
DOUBLE_ENC = re.compile(r'&amp;(amp|lt|gt|quot|apos|nbsp|mdash|ndash|hellip|pound|euro|'
                        r'rsquo|lsquo|rdquo|ldquo|middot|times|deg|#\d{2,5});')

def write(path, content):
    content = DOUBLE_ENC.sub(r'&\1;', content)
    if path == '/':
        full = os.path.join(OUT, 'index.html')
    elif path.endswith('.html'):          # a real filename, e.g. /404.html
        full = os.path.join(OUT, path.strip('/'))
    else:                                 # a pretty URL, e.g. /admiral-car-insurance-review/
        full = os.path.join(OUT, path.strip('/'), 'index.html')
    os.makedirs(os.path.dirname(full), exist_ok=True)
    open(full, 'w', encoding='utf-8').write(content)
    return len(content)

# Clear the generated pages but KEEP wp-content — that is where the 415 images live,
# they are committed to the repo once and never regenerated. Wiping OUT wholesale
# would delete every image on the site on the next rebuild.
KEEP = {'wp-content'}
if os.path.isdir(OUT):
    for _e in os.listdir(OUT):
        if _e in KEEP: continue
        _p = os.path.join(OUT, _e)
        shutil.rmtree(_p) if os.path.isdir(_p) else os.remove(_p)
os.makedirs(OUT, exist_ok=True)
urls, sizes = [], []

# CNBI earning pages that need inbound links from other earning pages.
# Body copy is left alone; this only adds a small related-comparisons block.
RELATED_EARNING = {
    'amazon-computers': ('amazon-smart-things', 'amazon-gaming-and-accessories'),
    'amazon-health-and-beauty': ('amazon-smart-things', 'amazon-fitness-wearables'),
    'amazon-smart-things': ('amazon-health-and-beauty', 'amazon-fitness-wearables'),
    'amazon-fitness-wearables': ('amazon-smart-things', 'amazon-health-and-beauty'),
    'amazon-mens-fashion': ('amazon-childrens-fashion', 'amazon-womens-fashion'),
    'amazon-childrens-fashion': ('amazon-mens-fashion', 'amazon-womens-fashion'),
    'amazon-womens-fashion': ('amazon-mens-fashion', 'amazon-childrens-fashion'),
    'amazon-gaming-and-accessories': ('amazon-computers', 'game-over-bean-bags'),
    'game-over-bean-bags': ('amazon-gaming-and-accessories',),
    'gusto-camp-campsites-and-resorts': ('hostelling-international-hostels', 'laterooms-hotel-deals'),
    'hostelling-international-hostels': ('gusto-camp-campsites-and-resorts',),
    'laterooms-hotel-deals': ('gusto-camp-campsites-and-resorts', 'secret-flight-club-cheap-flights'),
    'secret-flight-club-cheap-flights': ('laterooms-hotel-deals', 'hostelling-international-hostels'),
    'carphone-warehouse-phones': ('carphone-warehouse-new-phone-contract-deals',),
    'carphone-warehouse-sim-only': ('carphone-warehouse-new-phone-contract-deals',),
    'carphone-warehouse-new-phone-contract-deals': (
        'carphone-warehouse-phones', 'carphone-warehouse-sim-only'),
    'park-and-go-airport-parking': ('purple-parking-airport-parking',),
    'purple-parking-airport-parking': ('park-and-go-airport-parking',),
    'online-car-parts-uk-vehicle-parts': ('buy-car-parts-vehicle-parts', 'autodoc-vehicle-parts'),
    'buy-car-parts-vehicle-parts': ('online-car-parts-uk-vehicle-parts', 'autodoc-vehicle-parts'),
}
_TITLE_BY_SLUG = {x['slug']: x['title'] for x in posts}

def related_earning_html(slug):
    targets = RELATED_EARNING.get(slug) or ()
    links = []
    for target in targets:
        if target in REMOVED or target in NOINDEX_SLUGS:
            continue
        title = _TITLE_BY_SLUG.get(target)
        if not title:
            continue
        links.append(f'<a href="/{target}/">{esc(title)}</a>')
    if not links:
        return ''
    return ('<div class="related"><h2>Related comparisons</h2><div class="grid">'
            + ''.join(links) + '</div></div>')

# ---- posts
for p in posts:
    pc = primary_cat(p)
    parent = catparent.get(pc, '')
    cr = [('Home', '/')]
    if parent in TOP: cr.append((NAVNAME[parent], section_url(parent)))
    if pc: cr.append((catname.get(pc, pc), cat_url(pc)))
    cr.append((p['title'], ''))

    body_html = fix_links(''.join(paragraphs(p['content'])), p['slug'])
    offer = ''
    if p['offer_url'] or p['logo']:
        # NOT lazy, and high priority. This is the largest thing above the fold on a
        # review page, which makes it the element Largest Contentful Paint is timing.
        # Deferring the image you are being measured on is the classic own goal:
        # the browser will not even start fetching it until layout has settled.
        img = f'<img src="{p["logo"]}" alt="{esc(p["title"])} logo" width="180" height="180" fetchpriority="high" decoding="async">' if p['logo'] else ''
        # Review-page CTA labels can be set on the rewritten page without changing
        # the WordPress button text used on category hubs.
        _rw_btn = ((REWRITTEN.get(p['slug']) or {}).get('btn') or '').strip()
        _btn_label = _rw_btn or p['btn']
        btn = f'<a class="btn" href="{p["offer_url"]}" rel="sponsored nofollow noopener" target="_blank" data-partner="{esc(p["slug"])}">{esc(_btn_label)}</a>' if p['offer_url'] else ''
        offer = f'<div class="offer">{img}{btn}</div>'

    sibs = [x for x in bycat.get(pc, []) if x['slug'] != p['slug']][:8]
    rel = ''
    if sibs:
        cards = ''.join(
            f'<a href="/{s["slug"]}/">' +
            (f'<img src="{s["logo"]}" alt="{esc(s["title"])} logo" width="180" height="88" loading="lazy" decoding="async">' if s['logo'] else '') +
            f'{esc(s["title"])}</a>' for s in sibs)
        rel = f'<div class="related"><h2>Compare other {catname.get(pc,"providers")} providers</h2><div class="grid">{cards}</div></div>'

    # THE REWRITE HAS TO REACH THE SCHEMA, AND FOR MONTHS IT DID NOT.
    #
    # This @graph is built here, and the REWRITTEN merge that overwrites
    # p['seo_title'] and p['seo_desc'] runs about twenty lines below it. A dict
    # literal captures values, not names, so the Article node kept whatever the
    # WordPress import had put in p['title'] and p['seo_desc'] - the old thin AI
    # copy Google refused to index - and published that as the page's
    # machine-readable headline and description.
    #
    # Measured on 8 November 2026, after 202 pages had been rewritten: the
    # schema description disagreed with the page's own meta description on 201
    # of them, and 113 of those carried a stale rate or price. Aldermore's
    # structured data still advertised "5.00% AER (variable), 90 days' notice,
    # £1k min" while the page itself said 4.00%. The schema headline disagreed
    # with the <h1> on 168 of 329 pages.
    #
    # The meta, og and twitter tags were always correct, because shell() is
    # called with p['seo_desc'] AFTER the merge. Only the copy that answer
    # engines and rich results actually parse was wrong, which is the worst
    # place for it on a site whose whole citation strategy is /cite/.
    #
    # Read the rewrite here rather than moving the merge, so render_rewritten
    # keeps being called exactly where it was.
    _rw0 = REWRITTEN.get(p['slug']) or {}
    schema = {"@context": "https://schema.org", "@graph": [
        crumb_schema(cr),
        {"@type": "Article",
         "headline": plain(_rw0.get('title') or p['title'])[:110],
         "description": plain(_rw0.get('meta_description') or p['seo_desc']
                              or f"{p['title']} reviewed by Compare100."),
         "articleSection": catname.get(pc, ''),
         **({"image": [SITE + p['logo']]} if p['logo'] else {}),
         "author": {"@type": "Person",
                    "@id": f"{SITE}/about-us/#andrew-king",
                    "name": "Andrew King",
                    "url": f"{SITE}/about-us/#andrew-king"},
         "publisher": {"@type": "Organization",
                       "@id": f"{SITE}/#organization",
                       "name": "Compare100",
                       "url": f"{SITE}/",
                       "publishingPrinciples": f"{SITE}/how-we-compare/"},
         "datePublished": p['date'],
         # Hastings' visible checked date stays 22 August 2026. Only the
         # Article dateModified moves, which is what the heading patch asked for.
         "dateModified": (max('2026-12-16', p['modified']) if p['slug'] == 'hastings-direct-car-insurance-review'
                          else p['modified']),
         "isAccessibleForFree": True,
         "mainEntityOfPage": {"@type": "WebPage", "@id": f"{SITE}/{p['slug']}/"}}]}

    rw = REWRITTEN.get(p['slug'])
    extra_faqs = []
    if rw:
        _cta_btn = (rw.get('btn') or '').strip() or p['btn']
        art, extra_faqs = render_rewritten(rw, pc, parent, cr, sibs,
                                           cta=(p['offer_url'], _cta_btn, p['title']))
        p['seo_title'] = rw.get('meta_title') or p['seo_title']
        p['seo_desc']  = rw.get('meta_description') or p['seo_desc']
    else:
        art = (f'<h1>{esc(p["title"])}</h1>'
               f'<div class="meta">Last updated {p["modified"]} &middot; '
               f'{catname.get(pc,"")} &middot; By <a href="/about-us/#andrew-king">Andrew King</a> '
               f'&middot; <a href="/how-we-compare/">How we compare</a></div>'
               + DISCLOSURE + render_alt_table(p['slug']) + body_html)
    if p['slug'] in ('admiral-car-insurance-review', 'quotezone-car-insurance-review',
                     'aviva-car-insurance-review', 'direct-line-car-insurance-review',
                     'hastings-direct-car-insurance-review') and 'car-insurance-renewal-went-up-uk' in REWRITTEN:
        art += ('<p>Coming up to renewal? Our <a href="/car-insurance-renewal-went-up-uk/">'
                'guide to comparing car insurance renewal quotes</a> explains what to check '
                'before you renew or switch.</p>')
    if p['slug'] in ('santander-personal-loan', 'barclays-personal-loan',
                     'natwest-personal-loan', 'tesco-bank-personal-loan') and 'uk-personal-loan-calculator' in REWRITTEN:
        art += ('<p>See how your repayments change with the amount and term using our '
                '<a href="/uk-personal-loan-calculator/">UK personal loan calculator</a>.</p>')
    art += related_earning_html(p['slug'])
    if extra_faqs:
        schema["@graph"].append({"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": plain(f["q"]),
             "acceptedAnswer": {"@type": "Answer",
                                "text": plain(f["a"])}} for f in extra_faqs]})
    if p['slug'] == 'uk-personal-loan-calculator':
        schema["@graph"].append({
            "@type": "WebApplication",
            "name": "UK Personal Loan Calculator",
            "url": SITE + "/uk-personal-loan-calculator/",
            "description": plain(p['seo_desc']),
            "applicationCategory": "FinanceApplication",
            "operatingSystem": "Any",
            "browserRequirements": "Requires JavaScript",
            "inLanguage": "en-GB",
            "isAccessibleForFree": True,
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "GBP"},
            "publisher": {"@type": "Organization", "@id": SITE + "/#organization",
                          "name": "Compare100", "url": SITE + "/"}
        })
    main = (crumbs(cr) + '<div class="layout"><main><article>'
            + art + '</article>' + rel + '</main>'
            + f'<aside>{offer}{sidebar(pc)[7:]}' + '</div>')
    _pub = p.get('status', 'publish') == 'publish'
    _robots = ('noindex,follow' if p['slug'] in NOINDEX_SLUGS
               else ('index,follow,max-image-preview:large' if _pub else 'noindex,nofollow'))
    _og_title = _og_desc = None
    if retailer_social_page(p):
        _og_title, _og_desc = social_preview_copy(pc, parent)
    n = write(f'/{p["slug"]}/', shell(p['seo_title'] or f'{p["title"]} | Compare100',
                                      p['seo_desc'] or f'Compare {p["title"]} with Compare100.',
                                      f'/{p["slug"]}/', main, schema,
                                      robots=_robots,
                                      trim_title=(p['slug'] != 'uk-personal-loan-calculator'),
                                      og_title=_og_title, og_desc=_og_desc))
    if _pub and p['slug'] not in NOINDEX_SLUGS:
        urls.append((f'/{p["slug"]}/', p['modified']))
    sizes.append(n)

# ------------------------------------------------------------------ hub guides
# A category hub answers "who are the providers". It does not answer "which one,
# and why" - and that second question is what people actually type. The reports of
# 19 September 2026 found 235 comparison-shaped queries with real demand and not
# one page on the site written to answer any of them: "best phone insurance"
# (129 Google impressions), "phone insurance comparison" (69), "compare iphone
# insurance" (78), "plumbing and drainage cover comparison" (96 AI citations).
#
# A guide goes on the hub rather than on a new URL, because a new page would
# compete with the hub for the same query and split what little authority the
# site has. The table stays high on the page - it is the part an answer engine
# lifts - and the prose sits underneath it.
#
# Every figure must come from the provider's own documents, with the date it was
# checked, exactly like the provider pages. A guide with no numbers in it is the
# thin content this site was penalised for in the first place.
GUIDES = {
 'phone-insurance': {
  'checked': '19 September 2026',
  'meta_title': 'Best Phone Insurance UK: The Excess Is the Real Price',
  'meta_description': 'UK phone insurance runs £1.49 to £5.99 a month, but the excess is £40 to £165. '
                      'What each provider charges to claim, and who actually underwrites them.',
  'lead':
    '<p>Phone insurance sold direct in the UK starts at <strong>£1.49 a month</strong> and reaches '
    '<strong>£5.99</strong>, and the premium is the smaller half of what you pay. Every policy in this '
    'comparison charges an excess of <strong>£40 to £150</strong> when you claim, and one of them adds '
    '<strong>£30 surcharges</strong> that stack on top of that. Figures were checked against each '
    'provider&rsquo;s own policy documents between 1 and 19 September 2026.</p>'
    '<p>The table below is the short answer. Underneath it is the part that decides whether any of this '
    'is worth buying for your phone: what it costs to actually make a claim, how old your handset is '
    'allowed to be, and which of these companies is carrying the risk.</p>',
  'sections': [
   {'heading': 'The monthly price tells you almost nothing',
    'html':
     '<p>Put the premium and the excess together and the ranking changes completely.</p>'
     '<p><strong>Row.co.uk</strong> is the cheapest at <strong>£1.49 a month</strong>, or £17.88 for a '
     'year. Its standard excess is <strong>£40</strong> if the gadget is insured for £200 or less and '
     '<strong>£75</strong> above that, which covers every current smartphone. Then come the surcharges: '
     '<strong>£30 more</strong> for a loss or theft claim, <strong>£30 more</strong> for a claim made '
     'abroad, and <strong>£30 more</strong> for a claim in the first three months. Those stack. A phone '
     'lost on holiday in month two carries a <strong>£165 excess</strong> &mdash; £182.88 all in, on the '
     'policy that advertises £1.49.</p>'
     '<p><strong>Insurance2go</strong> opens at <strong>£1.99 a month</strong> on its Essential tier and '
     '<strong>£3.49</strong> on Full. Its excess runs <strong>£50 to £150</strong> depending on the '
     'handset, and it is not published anywhere before you complete a quote. There is also an Early '
     'Excess, charged on top of the standard one for any claim within <strong>31 days</strong> of the '
     'policy starting, whose amount is not published either.</p>'
     '<p><strong>Protect Your Bubble</strong> is the dearest at <strong>£5.99 a month</strong> for an '
     'iPhone 17, and the most transparent: it publishes its excesses in full, model by model, before you '
     'buy. They run <strong>£50 to £150</strong>, set by device and by claim type &mdash; £100 for damage '
     'and £150 for theft on a Pro Max.</p>'
     '<p>None of that makes any of them bad value against a £1,199 handset. It does mean the cheapest '
     'monthly price and the cheapest claim are not the same policy, and the gap between them is larger '
     'than the gap between the premiums.</p>'},
   {'heading': 'Two of these are the same insurer wearing different names',
    'html':
     '<p>A comparison is only worth making if the things being compared are actually different. Two of '
     'these are not.</p>'
     '<p><strong>Row.co.uk</strong> is administered by BIG Warranties Limited, and the risk is carried by '
     '<strong>Collinson Insurance, a trading name of Astrenska Insurance Limited</strong> &mdash; firm '
     'reference <strong>202846</strong>. <strong>Insurance2go</strong> is a brand of Loyal Insurance '
     'Services, administered by Citymain, and the insurer on its current gadget wording is '
     '<strong>Collinson Insurance, a trading name of Astrenska Insurance Limited</strong>, firm reference '
     '<strong>202846</strong>. The same company.</p>'
     '<p><strong>Protect Your Bubble</strong> is built the other way round. The brand, the underwriter '
     'and the claims handler are one legal person: <strong>Assurant General Insurance Limited</strong>, '
     'firm reference <strong>202735</strong>, an authorised insurer since 1989 and regulated by the '
     'Prudential Regulation Authority as well as the FCA. One firm reference to check, one complaints '
     'address, and no argument about which party in a chain owns the problem.</p>'
     '<p>Choosing between two brands that share an insurer is a choice about price, excess and service, '
     'not about who pays the claim. Worth knowing before you treat it as spreading your risk.</p>'},
   {'heading': 'How old your phone is decides most of this',
    'html':
     '<p>This is the rule that quietly removes most people from most of this market, and it is nothing to '
     'do with price.</p>'
     '<ul>'
     '<li><strong>Row.co.uk</strong> &mdash; the device must be <strong>under 12 months old</strong> at '
     'the date of application.</li>'
     '<li><strong>Protect Your Bubble</strong> &mdash; the first device on a policy must be '
     '<strong>under 12 months old</strong>. Additional gadgets can be up to 36 months.</li>'
     '<li><strong>Insurance2go</strong> &mdash; up to <strong>36 months</strong>, UK purchase only.</li>'
     '</ul>'
     '<p>If your phone is two years old, two of the three are closed to you before price enters the '
     'conversation, and Insurance2go is the answer by default rather than by merit. If your phone is new, '
     'all three are open and the excess is what to compare.</p>'
     '<p>There are waiting periods to read as well. Row pays nothing at all in the <strong>first 14 '
     'days</strong> of a policy. Protect Your Bubble and Insurance2go both load the excess for early '
     'claims. None of these is a policy to buy with a cracked screen already in your pocket.</p>'},
   {'heading': 'Loss is the claim people buy it for, and it is the one that is restricted',
    'html':
     '<p>Ask someone why they insure a phone and most say they are worried about losing it. It is the '
     'peril every one of these policies treats differently from the rest.</p>'
     '<p><strong>Protect Your Bubble</strong> does not include loss at all in the base policy. It costs '
     '<strong>£1.50 per item per month</strong> on top &mdash; a 25% increase on the £5.99 headline '
     '&mdash; and it cannot be bought at any price on laptops, MacBooks, desktop PCs or monitors.</p>'
     '<p><strong>Row.co.uk</strong> includes it, then limits it: <strong>one theft or loss claim per '
     'policy year</strong>, against unlimited claims for accidental damage and breakdown, plus the £30 '
     'excess surcharge.</p>'
     '<p>All three cover the bill somebody runs up on a stolen phone, and the clocks are short. Protect '
     'Your Bubble pays unauthorised network charges up to <strong>£10,000</strong>, running from '
     'discovery plus <strong>24 hours</strong>. Insurance2go pays <strong>£1,000</strong>, also within '
     '<strong>24 hours</strong> of discovering the theft or loss. Row pays up to <strong>£1,000</strong> '
     'including VAT for <strong>48 hours</strong> after a valid theft claim. The limit matters less than '
     'the clock: report it the moment you notice.</p>'},
   {'heading': 'The independent ratings here are older than they look',
    'html':
     '<p>Two of these providers lead with an independent rating, and both are worth checking the date on.'
     '</p>'
     '<p>Insurance2go publishes a <strong>Defaqto 5 Star</strong> rating dated <strong>1 February '
     '2019</strong>. Defaqto reissues annually, so that is seven cycles old. Row.co.uk shows a Smart '
     'Money People score of <strong>4.51 out of 5 from 247 reviews</strong>, last reviewed <strong>31 '
     'March 2019</strong>. Protect Your Bubble holds <strong>Defaqto 5 Stars in 2023, 2024 and '
     '2025</strong>, with nothing shown for 2026, and publishes its own claims acceptance rate of '
     '<strong>96.7%</strong> for July to December 2025.</p>'
     '<p>A current rating is not proof of a good policy and an old one is not proof of a bad one. But a '
     'badge from 2019 is describing a product that has been rewritten since, and it should carry the '
     'weight of a seven-year-old review rather than a current one.</p>'},
   {'heading': 'Where this comparison stops',
    'html':
     '<p>Two of the five providers listed above are not in the analysis on this page, and it is better to '
     'say so than to pad it out.</p>'
     '<p><strong>Go Compare</strong> is not an insurer and does not belong in a like-for-like comparison '
     'of policies. It is a comparison service that introduces you to gadget insurers, so using it is an '
     'alternative to reading this page rather than an option on it.</p>'
     '<p><strong>Switched On Insurance</strong> has not yet been checked against its own policy '
     'documents. Its figures are not quoted here for that reason. When it has been read properly it will '
     'appear in this comparison with a date attached, like everything else.</p>'
     '<p>Everything above was taken from each provider&rsquo;s own policy wording, key facts documents '
     'and published excess tables, on the dates shown. Premiums and excesses change; confirm the current '
     'figures with the provider before you buy.</p>'},
  ],
  'faqs': [
   {'q': 'What is the cheapest phone insurance in the UK?',
    'a': '<p>Of the providers compared here, Row.co.uk is the cheapest by monthly premium at £1.49 a '
         'month, or £1.41 paid annually. Insurance2go opens at £1.99 on its Essential tier and Protect '
         'Your Bubble at £5.99. The cheapest premium is not the cheapest claim: Row adds £30 excess '
         'surcharges for loss or theft, for claiming abroad and for claiming in the first three months, '
         'and they stack.</p>'},
   {'q': 'How much is the excess on phone insurance?',
    'a': '<p>Between £40 and £150 on a single claim, before surcharges. Row.co.uk charges £40 where the '
         'gadget is insured for £200 or less and £75 above that. Insurance2go quotes £50 to £150 by '
         'handset but does not publish the figure before you run a quote. Protect Your Bubble publishes '
         'its full excess table model by model, from £50 to £150, set by device and by claim type.</p>'},
   {'q': 'Is losing my phone covered?',
    'a': '<p>Not automatically. Protect Your Bubble excludes loss from the base policy and charges £1.50 '
         'per item per month to add it, and will not sell it at all on laptops or desktop computers. '
         'Row.co.uk includes loss but allows only one theft or loss claim per policy year and adds a £30 '
         'excess for it. Read the loss line before the price line.</p>'},
   {'q': 'Can I insure a phone that is two years old?',
    'a': '<p>Only with Insurance2go of the three checked here, which accepts devices up to 36 months old '
         'bought in the UK. Row.co.uk requires the device to be under 12 months old at application, and '
         'Protect Your Bubble requires the first device on a policy to be under 12 months old, although '
         'additional gadgets added later can be up to 36 months.</p>'},
   {'q': 'Who actually underwrites these policies?',
    'a': '<p>Row.co.uk and Insurance2go are both carried by Collinson Insurance, a trading name of '
         'Astrenska Insurance Limited, firm reference 202846 &mdash; the same insurer behind two '
         'different brands. Protect Your Bubble is a trading name of Assurant General Insurance Limited, '
         'firm reference 202735, which sells, underwrites and handles the claim itself.</p>'},
  ],
 },
}

def guide_html(g):
    """The prose that turns a list of providers into a comparison."""
    secs = ''.join(f'<h2>{esc(s["heading"])}</h2>{s["html"]}' for s in g.get('sections', []))
    faq = ''
    if g.get('faqs'):
        faq = ('<h2>Common questions</h2>'
               + ''.join(f'<details class="faq"><summary>{esc(f["q"])}</summary>{f["a"]}</details>'
                         for f in g['faqs']))
    return (f'<div class="guide">{secs}{faq}'
            f'<p class="checked">Figures were taken from each provider&rsquo;s own published documents '
            f'on the dates shown, most recently {esc(g["checked"])}. Prices and excesses change. '
            f'Confirm the current figures with the provider before you buy.</p></div>')

def hub_extra(url):
    """Approved hub expansion HTML and its FAQPage node, or empty.

    The HTML is inserted inside <main>. The FAQ node is appended to the page's
    JSON-LD @graph. Motorbike is handled with the same files once they exist.
    """
    key = {
        '/category/insurance/uk-car-insurance-providers/': 'car-insurance',
        '/category/insurance/uk-life-insurance-deals/': 'life-insurance',
        '/category/insurance/uk-motorbike-insurance-providers/': 'motorbike',
        '/compare-uk-utility-deals/': 'utility',
        '/compare-uk-shopping-deals/': 'shopping',
    }.get(url)
    if not key:
        return '', None
    folder = os.path.join(HERE, 'hub-extra')
    hp = os.path.join(folder, key + '.html')
    jp = os.path.join(folder, key + '.json')
    html_bit = open(hp, encoding='utf-8').read() if os.path.isfile(hp) else ''
    faq = None
    if os.path.isfile(jp):
        faq = json.load(open(jp, encoding='utf-8'))
        if isinstance(faq, dict):
            faq.pop('@context', None)
    return html_bit, faq

# Titles and descriptions the SEO batch specified exactly. A hub title set here
# wins over the generated one. None keeps the description the build already made.
# Life insurance only replaces the em dash in the generated title.
HUB_META = {
    '/category/insurance/uk-car-insurance-providers/': (
        'Compare UK Car Insurance: 6 Providers Side by Side',
        'Compare car insurance from Admiral, Aviva, Direct Line and 3 more UK providers. '
        'Cover, exclusions, excess and price side by side, before you get quotes.',
    ),
    '/category/insurance/uk-motorbike-insurance-providers/': (
        'Compare UK Motorbike Insurance: Admiral, AA and 3 More',
        'Compare UK motorbike insurance from Admiral, Performance Direct, Quotezone, the AA '
        'and Wicked Quotes. Cover levels, multi-bike options and fees side by side.',
    ),
    '/category/insurance/uk-life-insurance-deals/': (
        'Compare Life Insurance: 5 UK Providers | Compare100',
        None,
    ),
    '/compare-uk-utility-deals/': (
        'Compare UK Energy Tariffs and Broadband Deals: 34 Providers',
        'Compare UK energy tariffs for dual fuel, gas and electricity, plus broadband and '
        'satellite internet, from 34 providers. Check unit rates and standing charges.',
    ),
    '/category/insurance/uk-travel-insurance-providers/': (
        'Compare UK Travel Insurance: 7 Providers Side by Side',
        'Compare UK single-trip Europe cover from £3.60 and annual policies from £10.95. '
        'Check emergency medical limits up to £20m, excesses and cancellation cover side by side.',
    ),
}

# Written hub intros that can carry an internal link. The WordPress category
# description is plain text and is escaped on render, so a contextual body link
# has to live here rather than in the export. Only hubs named in the 20 December
# 2026 indexing pass are overridden; every other hub keeps the escaped intro.
HUB_INTRO_HTML = {
    'uk-travel-insurance-providers': (
        'Compare UK single-trip and annual multi-trip travel insurance side by side, '
        'including Europe cover from £3.60 with £20m emergency medical limits, cancellation '
        'tiers and excess options.'
    ),
    # Positive-tone hub intros (25 Dec 2026). The WordPress category descriptions
    # are escaped on render, so these carry the same copy, reworded to lead with
    # what the reader gains. Plain text only, so the hub layout is unchanged.
    'compare-uk-loans': (
        'Welcome to Compare100.com, where you can easily compare UK loans. Discover personal loans, '
        'secured loans and debt consolidation options to fit your financial needs. Whether you’re '
        'funding a big purchase, managing debt or tackling a project, we help you find loans with low '
        'rates, flexible terms and fast approvals, from Barclays, NatWest, Santander and Tesco Bank. '
        'Compare interest rates, loan amounts and repayment periods side by side to find the loan that '
        'suits you. Start comparing now and borrow smarter!'
    ),
    'car-finance': (
        'Welcome to Compare100.com, where you can easily compare UK car finance in one place. Whether '
        'you’re buying your next car, upgrading to something newer or looking to lower your monthly '
        'payments, we help you compare finance options side by side. Check PCP, Hire Purchase (HP) and '
        'car loans, then compare by APR (interest rate), deposit, term length and the total amount '
        'repayable. We focus on the real cost of finance, so you can choose a deal that suits your '
        'budget now and your plans for the car later. Quick tip: compare the total repayable as well as '
        'the monthly figure, because a lower monthly payment can cost more overall if the term is longer '
        'or fees are higher. Compare UK loans | Cars for sale | Sell your car With UK car finance, '
        'comparing APR, total repayable and contract terms helps you find the right option for your budget.'
    ),
    'health-and-beauty': (
        '<p>Health and beauty shopping in the UK is mostly a question of returns, '
        'delivery and whether a product can go back once it has been opened. The '
        'table below compares seven retailers on those points, using figures taken '
        'from each shop\'s own published terms.</p>'
        '<p>Amazon is one of the seven. Sealed beauty orders there can go back '
        'within 30 days, against the 14 days the law requires, but an opened item '
        'is excluded for hygiene reasons. Our '
        '<a href="/amazon-health-and-beauty/">Amazon Health and Beauty review</a> '
        'sets out the fees, the seal rule and who is answerable for what is in '
        'the bottle.</p>'
    ),
    'new-phone-contract': (
        '<p>A new phone contract in the UK is either bought direct from a network '
        'or through a retailer that sells more than one network on the same shelf. '
        'The table below compares six providers on handset deals, data and '
        'contract length.</p>'
        '<p>Carphone Warehouse is the retailer in that list. It sells bundled '
        '24-month deals on iD Mobile and Vodafone, prints the price at the end of '
        'the contract next to the starting price, and offers free next-day '
        'delivery on mainland UK orders. Our '
        '<a href="/carphone-warehouse-new-phone-contract-deals/">Carphone Warehouse '
        'new phone contract deals review</a> works through the real 24-month cost.</p>'
    ),
    'televisions': (
        '<p>Buying a television in the UK is not only a question of panel type and '
        'screen size. Guarantee length, delivery, installation and the smart '
        'platform on the set all change the real cost, and the table below '
        'compares seven retailers on those points.</p>'
        '<p>If the set itself is not the smart part of the room, Amazon also sells '
        'Fire TV sticks, Echo devices and Ring cameras, each with a published '
        'security-update end date. Our '
        '<a href="/amazon-smart-things/">Amazon smart home review</a> covers those '
        'update periods, Ring plans and what a connectable product has to publish '
        'under UK law.</p>'
    ),
}

# Neutral travel insurance comparison block for Shorts landing page (28 Dec 2026).
# Placed at the very top of <main> so the verdict, table and live affiliate button
# sit on the first 390px mobile screen. Figures are copied from the verified review pages.
NEUTRAL_TOP_TRAVEL = {
    'travel': (
        '<style>.nftop{border:1px solid #d6deea;border-left:5px solid var(--brand);border-radius:10px;background:#f8fafc;padding:10px 10px 8px;margin:0 0 14px}.nftop .nfv{margin:0 0 7px;font-size:14.5px;line-height:1.35}.nftop table.nfc{width:100%;border-collapse:collapse;margin:0 0 8px;font-size:12.5px;line-height:1.28;background:#fff}.nftop .nfc th{background:#eef2f7;border:1px solid var(--line);padding:4px 5px;text-align:left;font-size:11px;text-transform:uppercase;letter-spacing:.2px;color:var(--mut)}.nftop .nfc td{border:1px solid var(--line);padding:5px;vertical-align:top}.nftop .nfc td strong{display:block;font-size:13px}.nftop .nfc .nfs{display:block;font-size:11.5px;color:var(--mut);margin-top:1px}.nftop .nfc td.nfp{white-space:nowrap;font-weight:700}.nftop .nfc tr.nfw td{background:#eefaf1}.nfcta{display:block;text-align:center;background:#0a7d33;color:#fff!important;font-weight:800;font-size:16px;line-height:1.25;padding:11px 10px;border-radius:8px;text-decoration:none}.nfad{margin:5px 0 0;font-size:11.5px;line-height:1.3;color:var(--mut);text-align:center}body:has(.nftop) .crumb{padding:7px 0}@media(max-width:640px){body:has(.nftop) header.top .wrap{padding-top:9px;padding-bottom:9px}body:has(.nftop) nav.main a{padding-top:8px;padding-bottom:8px}}</style><section class="nftop" id="travel-insurance-comparison" aria-label="UK travel insurance comparison">'
        '<p class="nfv"><strong>Our verdict:</strong> <strong>Coverwise</strong> gives <strong>&pound;20,000,000</strong> '
        'emergency medical cover on <strong>all five levels</strong>, with single-trip cover '
        '<strong>from &pound;3.60</strong> and annual cover from &pound;10.95.</p>'
        '<table class="nfc"><thead><tr><th>Provider</th><th>Emergency medical</th><th>Checked</th></tr></thead><tbody>'
        '<tr class="nfw"><td><strong>Coverwise</strong><span class="nfs">Five levels, Standard Plus to Platinum. Single trip from &pound;3.60</span></td>'
        '<td>&pound;20,000,000 on every level</td><td>20 December 2026</td></tr>'
        '<tr><td><strong><a href="/saga-travel-insurance-review/">Saga</a></strong><span class="nfs">For ages 50 and over, no upper age limit</span></td>'
        '<td>Up to &pound;20 million on Plus</td><td>21 December 2026</td></tr>'
        '<tr><td><strong><a href="/voyager-travel-insurance-review/">Voyager</a></strong><span class="nfs">Over 100 sports and activities as standard</span></td>'
        '<td>&pound;5m to &pound;10m by tier</td><td>28 August 2026</td></tr>'
        '</tbody></table>'
        '<a class="nfcta" href="https://www.awin1.com/cread.php?s=262777&v=3622&q=125415&r=1384599" '
        'rel="sponsored nofollow noopener" target="_blank" data-partner="coverwise-travel-insurance">'
        'See Coverwise travel insurance from &pound;3.60</a>'
        '<p class="nfad">Ad: we may earn a commission if you buy through this link, at no extra cost to you.</p>'
        '</section>'),
}


# Dated airport parking quotes from 30 Dec 2026 for the 1 Jan 2027 Short.
TRAVEL_PARKING_QUOTES = (
    '<section class="nftop" id="january-airport-parking-quotes" aria-labelledby="january-airport-parking-heading">'
    '<h2 id="january-airport-parking-heading" style="margin:0 0 7px;font-size:20px;line-height:1.3">January airport parking quotes</h2>'
    '<table class="nfc"><thead><tr><th>Airport and parking</th><th>Quoted price</th></tr></thead><tbody>'
    '<tr><td><strong>Gatwick: Purple Parking</strong><span class="nfs">Saver fare</span></td><td class="nfp">From &pound;42.48</td></tr>'
    '<tr><td><strong>Gatwick: Park and Go</strong><span class="nfs">Cophall Park and Ride, no extra fee</span></td><td class="nfp">&pound;48.96 total</td></tr>'
    '<tr><td><strong>Heathrow: Park and Go</strong><span class="nfs">OnPark meet and greet</span></td><td class="nfp">&pound;75.00 total</td></tr>'
    '</tbody></table>'
    '<p class="nfv">Drop-off on Saturday 16 January 2027 at 10:00 and pick-up on Sunday 24 January 2027 at 18:00.</p>'
    '<p class="nfv">Some Gatwick meet and greet deals add a &pound;7 exit fee on return, and Saver fares cannot usually be changed, so check the full total before you pay.</p>'
    '<a class="nfcta" style="margin-top:8px" href="https://www.awin1.com/cread.php?s=2261341&v=12028&q=348197&r=1384599" rel="sponsored nofollow noopener" target="_blank" data-partner="purple-parking-airport-parking">Check Purple Parking prices</a>'
    '<a class="nfcta" style="margin-top:8px" href="https://assets.ikhnaie.link/click.html?wglinkid=151372&wgcampaignid=122991" rel="sponsored nofollow noopener" target="_blank" data-partner="park-and-go-airport-parking">Check Park and Go prices</a>'
    '<p class="nfad">Quotes checked 30 December 2026 for 16 to 24 January 2027; prices change, check your own dates.</p>'
    '<p class="nfad">Ad: we may earn a commission if you buy through this link, at no extra cost to you.</p>'
    '</section>'
)

# ---- Static indexable deal blocks for mobile & broadband category hubs (28 Dec 2026).
# Renders deduplicated top deals as real static HTML so Google sees them without JS,
# with progressive-enhancement filters loading /data/mobile-deals.json on mobile hubs.
# Every affiliate deep link (Awin aw_deep_link and TradeTracker productURL) is copied
# byte-for-byte with rel="sponsored noopener noreferrer" target="_blank" and data-partner
# for /_c click logging. Palette uses site variables only. No third-party images.
def _fmt_feed_date(iso_date):
    try:
        _y, _m, _dd = (iso_date or '').split('-')
        return f'{int(_dd)} ' + ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][int(_m) - 1] + f' {_y}'
    except Exception:
        return iso_date or '28 Dec 2026'


def _fmt_gbp(v):
    v = float(v)
    return '£{:,.0f}'.format(v) if v == int(v) else '£{:,.2f}'.format(v)


def _handset_dedupe_key(title):
    t = (title or '').strip()
    base = re.sub(r'\s*\([^)]*\)\s*$', '', t).strip().lower()
    stor_m = re.search(r'\b(\d+\s*(?:GB|TB))\b', t, re.I)
    stor = stor_m.group(1).replace(' ', '').upper() if stor_m else ''
    grade_m = re.search(r'Pre-Owned(?:\s+Grade\s+[A-Z]\+?)?', t, re.I)
    grade = grade_m.group(0).lower() if grade_m else ''
    return (base, stor, grade)


def _cond_badge(deal):
    if deal.get('c') == 'New':
        return 'New'
    m = re.search(r'Grade\s+[A-Z]\+?', deal.get('t', ''))
    return f'Pre-owned ({m.group(0)})' if m else 'Pre-owned'


def _deal_img_ok(d):
    src = d.get('img') or ''
    if d.get('badge') or d.get('b') == '1pBroadband' or src.startswith('/img/deals/1pbroadband-'):
        return False
    return bool(re.fullmatch(r'/img/deals/[a-z0-9-]+\.webp', src)) and os.path.isfile(
        os.path.join(HERE, 'static', src.lstrip('/')))


def _deal_itemlist_schema(name, deal_names, images=None):
    if not deal_names:
        return None
    items = []
    for i, n in enumerate(deal_names):
        li = {"@type": "ListItem", "position": i + 1, "name": n}
        # Only list the image when the row itself shows that self-hosted image.
        if images and i < len(images) and images[i]:
            li["image"] = SITE + images[i]
        items.append(li)
    return {
        "@type": "ItemList",
        "name": name,
        "numberOfItems": len(deal_names),
        "itemListElement": items,
    }


def _deal_schema_img(d):
    return d['img'] if _deal_img_ok(d) else None


# Self-hosted deal images (28 Dec 2026). Files live in src/static/img/deals/ and
# are written by parse_awin_simfree.py. Fixed CSS boxes keep CLS at zero.
_DEAL_IMG_CSS = (
    '.chd .chdrow,.chd .chdrow.chdwithimg{grid-template-columns:64px minmax(0,1fr)}'
    '@media(max-width:639px){.chd .chdrow.chdwithimg{column-gap:12px}}'
    '.chd .chdrow>.chdimg,.chd .chdrow>.chdph,.chd .chdrow>.chdbadge{grid-column:1;grid-row:1/span 3;align-self:start}'
    '.chd .chdrow>.chdmain,.chd .chdrow>.chdprice,.chd .chdrow>.chdl{grid-column:2}'
    '.chd .chdimg{display:block;width:64px;height:86px;object-fit:contain;background:#fff}'
    '.chd .chdimg.chdban{width:40px;height:200px;justify-self:center;object-fit:contain;border-radius:4px}'
    '.chd .chdph{display:block;width:64px;height:86px;box-sizing:border-box;background:var(--bg);border:1px solid var(--line);border-radius:6px}'
    '.chd .chdbadge{display:flex;align-items:center;justify-content:center;text-align:center;width:64px;height:86px;box-sizing:border-box;padding:4px;font-size:11px;line-height:1.2;font-weight:700;color:var(--brand);background:var(--bg);border:1px solid var(--line);border-radius:6px}'
    '.chd table.chdtbl .chdplan{display:flex;align-items:flex-start;gap:10px}'
    '.chd table.chdtbl .chdplan .chdimg{flex:0 0 40px}'
    '.chd table.chdtbl .chdplan{align-items:center}'
    '.chd table.chdtbl .chdplan .chdbadge{display:flex;flex:0 0 90px;flex-direction:column;gap:3px;width:90px;height:72px;text-align:center}'
    '.chd table.chdtbl .chdplan .chdbadge b{font-size:12px;line-height:1.2}'
    '@media(min-width:640px){'
    '.chd .chdrow,.chd .chdrow.chdwithimg{grid-template-columns:72px minmax(0,1fr) auto auto}'
    '.chd .chdrow>.chdimg,.chd .chdrow>.chdph,.chd .chdrow>.chdbadge{grid-row:1;align-self:center}'
    '.chd .chdrow>.chdmain{grid-column:2}.chd .chdrow>.chdprice{grid-column:3}.chd .chdrow>.chdl{grid-column:4}'
    '.chd .chdimg:not(.chdban),.chd .chdph,.chd .chdbadge{width:72px}'
    '.chd .chdimg:not(.chdban),.chd .chdph,.chd .chdbadge{height:96px}'
    '}'
)


def _deal_media_html(d, banner=False, badge=None):
    """Image tag for a deal row, or a neutral placeholder / text badge."""
    cls = 'chdimg chdban' if banner else 'chdimg'
    if _deal_img_ok(d):
        w = int(d.get('iw') or 160)
        h = int(d.get('ih') or 200)
        alt = d.get('t', '')
        if banner and d.get('b') and not alt.lower().startswith(d['b'].lower()):
            alt = d['b'] + ' ' + alt
        return ('<img class="' + cls + '" src="' + html.escape(d['img'], quote=True) + '" alt="' + html.escape(alt, quote=True) + '" '
                'width="' + str(w) + '" height="' + str(h) + '" loading="lazy" decoding="async">')
    if badge:
        return '<span class="chdbadge">' + html.escape(badge) + '</span>'
    return '<span class="chdph" aria-hidden="true"></span>'


def _broadband_badge(d):
    speed = re.search(r'\b(\d+)\b', d.get('t', ''))
    if d.get('id') == 'ADSL':
        detail = 'ADSL'
    elif speed:
        detail = speed.group(1) + ' Mb/s'
    else:
        detail = 'Broadband'
    return '<span class="chdbadge"><span>1pBroadband</span><b>' + html.escape(detail) + '</b></span>'


def _data_gb_label(label):
    label = (label or '').strip()
    if label.lower() == 'unlimited':
        return 1e9
    m = re.match(r'^([\d.]+)\s*GB$', label, re.I)
    return float(m.group(1)) if m else -1


def _cheapest_25gb_sim(deals):
    """Lowest monthly SIM Only plan with 25GB or more data (ties: lowest total cost, then existing order)."""
    best = None
    for d in deals:
        if d.get('k') != 'simonly' or _data_gb_label(d.get('d')) < 25:
            continue
        if best is None or (d['m'], d['x']) < (best['m'], best['x']):
            best = d
    return best


def _pop_model_key(d):
    """Model family key: title without the bracketed storage, colour and condition."""
    return re.sub(r'\s*\([^)]*\)\s*$', '', d.get('t') or '').strip().lower()


def _interleave_popular(deals, cost):
    """Most popular order, interleaved by model.

    Within each model, deals go cheapest first (cost='m' monthly, 'u' upfront), keeping the
    existing order on ties. Round 1 takes each model's cheapest deal in popularity order,
    round 2 each model's next cheapest, and so on. deals must be in the existing order.
    """
    groups = {}
    for i, d in enumerate(deals):
        groups.setdefault(_pop_model_key(d), []).append((i, d))
    models = sorted(groups, key=lambda k: (min(_pop_rank(d) for _, d in groups[k]), groups[k][0][0]))
    for k in models:
        groups[k].sort(key=lambda p: (float(p[1].get(cost) or 0), p[0]))
    out = []
    rnd = 0
    while True:
        added = False
        for k in models:
            if rnd < len(groups[k]):
                out.append(groups[k][rnd][1])
                added = True
        if not added:
            return out
        rnd += 1


def _pop_rank(d):
    """Popularity rank written by parse_awin_simfree.py (lower is more popular)."""
    try:
        return int(d.get('pop_rank', 9999))
    except (TypeError, ValueError):
        return 9999


def _category_deals_blocks():
    out = {}
    data_dir = os.path.join(HERE, 'static', 'data')
    mob_path = os.path.join(data_dir, 'mobile-deals.json')
    payg_path = os.path.join(data_dir, 'payg-deals.json')
    bb_path = os.path.join(data_dir, 'broadband-deals.json')

    css = (
        '<style>'
        '.chd{border:1px solid var(--line);border-radius:10px;background:#fff;padding:12px;margin:14px 0 18px;color:var(--ink)}'
        '.chd h2{margin:0 0 4px;font-size:20px;line-height:1.25;color:var(--ink)}'
        '.chd .chdi{margin:0 0 10px;font-size:14px;line-height:1.45;color:var(--mut)}'
        '.chd .chdpick{border:2px solid var(--brand);border-radius:8px;background:var(--bg);padding:8px;margin:0 0 10px}'
        '.chd .chdpicklbl{display:inline-block;font-size:12px;font-weight:700;color:#fff;background:var(--brand);border-radius:4px;padding:2px 8px;margin:0 0 6px}'
        '.chd .chdpick .chdpickrow{list-style:none;margin:0;padding:0;display:grid;gap:8px}'
        '.chd .chdpick .chdrow{background:#fff}'
        '.chd .chdc{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:8px;margin:0 0 10px}'
        '.chd .chdc label{display:block;font-size:12px;font-weight:700;color:var(--ink);margin:0 0 3px}'
        '.chd .chdc select,.chd .chdc input{width:100%;box-sizing:border-box;font:inherit;font-size:14px;padding:7px 8px;border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--ink)}'
        '.chd .chdsearch{grid-column:1/-1}'
        '.chd .chdn{font-size:13px;color:var(--mut);margin:0 0 8px}'
        '.chd .chdlist{list-style:none;margin:0;padding:0;display:grid;gap:8px}'
        '.chd .chdrow{border:1px solid var(--line);border-radius:8px;padding:10px;display:grid;gap:6px;background:#fff}'
        '.chd .chdmain{min-width:0}'
        '.chd .chdt{display:block;font-weight:700;font-size:15px;line-height:1.3;color:var(--ink)}'
        '.chd .chdmeta{display:block;font-size:13px;color:var(--mut);margin-top:2px}'
        '.chd .chdg{display:inline-block;margin-top:4px;font-size:12px;color:var(--brand);background:var(--bg);border:1px solid var(--line);border-radius:4px;padding:2px 6px}'
        '.chd .chdprice{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:13.5px;color:var(--ink)}'
        '.chd .chdprice b{font-size:15px}'
        '.chd .chdl{display:block;text-align:center;background:var(--brand);color:#fff!important;font-weight:700;font-size:14.5px;padding:9px 12px;border-radius:7px;text-decoration:none}'
        '.chd .chdm{display:block;width:100%;margin:10px 0 0;padding:10px;font:inherit;font-weight:700;font-size:14px;color:var(--brand);background:#fff;border:2px solid var(--brand);border-radius:8px;cursor:pointer}'
        '.chd .chde{margin:8px 0 0;font-size:14px;color:var(--mut)}'
        '.chd .chdad{margin:10px 0 0;font-size:12px;line-height:1.4;color:var(--mut)}'
        '.chd .chdmorelink{margin:8px 0 0;font-size:13.5px;color:var(--ink)}'
        '.chd .chdmorelink a{color:var(--brand);font-weight:700}'
        '.chd table.chdtbl{width:100%;border-collapse:collapse;margin:8px 0 0;font-size:14px}'
        '.chd table.chdtbl th{background:var(--bg);border-bottom:2px solid var(--line);padding:8px;text-align:left;font-size:12px;text-transform:uppercase;letter-spacing:.2px;color:var(--mut)}'
        '.chd table.chdtbl td{border-bottom:1px solid var(--line);padding:9px 8px;vertical-align:middle}'
        '.chd table.chdtbl td.chdpx{white-space:nowrap;font-weight:700;font-size:15px;color:var(--ink)}'
        '.chd table.chdtbl .chdl{display:inline-block;padding:7px 12px;font-size:13.5px;white-space:nowrap}'
        '@media(min-width:640px){'
        '.chd .chdc{grid-template-columns:repeat(3,minmax(0,1fr))}'
        '.chd .chdrow{grid-template-columns:minmax(0,1fr) auto auto;align-items:center;gap:12px}'
        '.chd .chdprice{flex-direction:column;gap:2px;text-align:right}'
        '.chd .chdl{padding:9px 14px;white-space:nowrap}'
        '}'
        '@media(max-width:639px){'
        '.chd table.chdtbl thead{display:none}'
        '.chd table.chdtbl,.chd table.chdtbl tbody,.chd table.chdtbl tr,.chd table.chdtbl td{display:block;width:100%;box-sizing:border-box}'
        '.chd table.chdtbl tr{border:1px solid var(--line);border-radius:8px;padding:10px;margin-bottom:8px;background:#fff}'
        '.chd table.chdtbl td{border:0;padding:3px 0}'
        '.chd table.chdtbl .chdl{display:block;margin-top:6px}'
        '}'
        + _DEAL_IMG_CSS +
        '</style>'
    )

    def _card(d, partner):
        if d['k'] == 'paym':
            bits = [html.escape(d['w']), html.escape(d['d']) + ' data', f"{d['n']} months", _cond_badge(d)]
            price = (f'<span><b>{_fmt_gbp(d["u"])}</b> upfront</span>'
                     f'<span><b>{_fmt_gbp(d["m"])}</b> a month</span>'
                     f'<span><b>{_fmt_gbp(d["x"])}</b> total cost</span>')
        elif d['k'] == 'simonly':
            bits = [html.escape(d['w']), html.escape(d['d']) + ' data', '1 month rolling' if d['n'] == 1 else f"{d['n']} months"]
            price = f'<span><b>{_fmt_gbp(d["m"])}</b> a month</span><span><b>{_fmt_gbp(d["x"])}</b> total cost</span>'
        else:
            bits = [html.escape(d['b']), _cond_badge(d), 'No contract']
            price = f'<span><b>{_fmt_gbp(d["u"])}</b></span>'
        gift = f'<span class="chdg">Includes {html.escape(d["g"])}</span>' if d.get('g') else ''
        media = _deal_media_html(d, badge=(d.get('w') or 'SIM Only') if d['k'] == 'simonly' else None)
        return ('<li class="chdrow chdwithimg">' + media + '<div class="chdmain"><span class="chdt">' + html.escape(d['t']) + '</span>'
                '<span class="chdmeta">' + ' &middot; '.join(b for b in bits if b) + '</span>' + gift + '</div>'
                '<div class="chdprice">' + price + '</div>'
                '<a class="chdl" href="' + html.escape(d['l'], quote=True) + '" rel="sponsored noopener noreferrer" '
                'target="_blank" data-partner="' + html.escape(partner, quote=True) + '">View deal</a></li>')

    def _sim_pick_html(d, partner, prefix):
        if not d:
            return ''
        return ('<div class="' + prefix + 'pick" id="' + prefix + '-cheapest-25gb">'
                '<span class="' + prefix + 'picklbl">Cheapest 25GB+ plan</span>'
                '<ol class="' + prefix + 'pickrow">' + _card(d, partner) + '</ol></div>')

    def _filter_js(sec_id, kind, partner, default_sort):
        tpl = r'''<script>(function(){
var root=document.getElementById(__SEC__);if(!root)return;
var K=__KIND__,P=__PARTNER__,DS=__SORT__,STEP=20,shown=20,D=null,loaded=false;
var list=root.querySelector(".chdlist"),cnt=root.querySelector(".chdn"),emp=root.querySelector(".chde"),more=root.querySelector(".chdm"),ctrl=root.querySelector(".chdc");
var q=root.querySelector("[data-f=q]"),br=root.querySelector("[data-f=b]"),nw=root.querySelector("[data-f=w]"),co=root.querySelector("[data-f=c]"),da=root.querySelector("[data-f=d]"),tm=root.querySelector("[data-f=n]"),so=root.querySelector("[data-f=s]");
function esc(s){return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");}
function gbp(v){v=+v;var r=Math.round(v*100)/100;return "£"+(r===Math.floor(r)?r.toLocaleString("en-GB"):r.toLocaleString("en-GB",{minimumFractionDigits:2,maximumFractionDigits:2}));}
function dnum(s){if(!s)return 0;if(s==="Unlimited")return 999999;var m=parseFloat(s);return isNaN(m)?0:m;}
function cbadge(d){if(d.c==="New")return "New";var m=(d.t||"").match(/Grade\s+[A-Z]\+?/);return m?"Pre-owned ("+m[0]+")":"Pre-owned";}
function fill(sel,vals,all){if(!sel)return;var h='<option value="">'+esc(all)+'</option>';vals.forEach(function(v){h+='<option value="'+esc(v)+'">'+esc(v)+'</option>';});sel.innerHTML=h;}
function card(d){var bits=[],pr="";
if(d.k==="paym"){bits=[esc(d.w),esc(d.d)+" data",d.n+" months",esc(cbadge(d))];pr='<span><b>'+gbp(d.u)+'</b> upfront</span><span><b>'+gbp(d.m)+'</b> a month</span><span><b>'+gbp(d.x)+'</b> total cost</span>';}
else if(d.k==="simonly"){bits=[esc(d.w),esc(d.d)+" data",d.n===1?"1 month rolling":d.n+" months"];pr='<span><b>'+gbp(d.m)+'</b> a month</span><span><b>'+gbp(d.x)+'</b> total cost</span>';}
else{bits=[esc(d.b),esc(cbadge(d)),"No contract"];pr='<span><b>'+gbp(d.u)+'</b></span>';}
var g=d.g?'<span class="chdg">Includes '+esc(d.g)+'</span>':"";
var lnk='<'+'a class="chdl" href="'+esc(d.l)+'" rel="sponsored noopener noreferrer" target="_blank" data-partner="'+esc(P)+'">View deal</'+'a>';
var med=(d.img&&/^\/img\/deals\/[a-z0-9-]+\.webp$/.test(d.img))?'<img class="chdimg" src="'+esc(d.img)+'" alt="'+esc(d.t)+'" width="'+(+d.iw||160)+'" height="'+(+d.ih||200)+'" loading="lazy" decoding="async">':(d.k==="simonly"?'<span class="chdbadge">'+esc(d.w||"SIM Only")+'</span>':'<span class="chdph" aria-hidden="true"></span>');
return '<li class="chdrow chdwithimg">'+med+'<div class="chdmain"><span class="chdt">'+esc(d.t)+'</span><span class="chdmeta">'+bits.filter(Boolean).join(" &middot; ")+'</span>'+g+'</div><div class="chdprice">'+pr+'</div>'+lnk+'</li>';}
function setup(){
var sub=D.filter(function(d){return d.k===K;});
if(br){var bs={};sub.forEach(function(d){if(d.b)bs[d.b]=1;});fill(br,Object.keys(bs).sort(),"All brands");}
if(nw){var ns={};sub.forEach(function(d){if(d.w)ns[d.w]=1;});fill(nw,Object.keys(ns).sort(),"All networks");}
if(da){var ds={};sub.forEach(function(d){if(d.d)ds[d.d]=1;});fill(da,Object.keys(ds).sort(function(a,b){return dnum(a)-dnum(b);}),"All data");}
if(tm){var ts={};sub.forEach(function(d){if(d.n)ts[String(d.n)]=1;});var tv=Object.keys(ts).sort(function(a,b){return (+a)-(+b);});var h='<option value="">All lengths</option>';tv.forEach(function(v){h+='<option value="'+v+'">'+(v==="1"?"1 month rolling":v+" months")+'</option>';});tm.innerHTML=h;}
}
function mk(d){return String(d.t||"").replace(/\s*\([^)]*\)\s*$/,"").trim().toLowerCase();}
function interleave(rows,cost){var g={},order=[];
rows.forEach(function(d,i){var k=mk(d);if(!g[k]){g[k]=[];order.push(k);}g[k].push([i,d]);});
order.sort(function(a,b){var ra=Math.min.apply(null,g[a].map(function(p){return +p[1].pop_rank||9999;})),rb=Math.min.apply(null,g[b].map(function(p){return +p[1].pop_rank||9999;}));return (ra-rb)||(g[a][0][0]-g[b][0][0]);});
order.forEach(function(k){g[k].sort(function(p,q){return ((+p[1][cost]||0)-(+q[1][cost]||0))||(p[0]-q[0]);});});
var out=[],r=0,added=true;while(added){added=false;order.forEach(function(k){if(r<g[k].length){out.push(g[k][r][1]);added=true;}});r++;}
return out;}
function render(){if(!D)return;
var qt=(q&&q.value||"").trim().toLowerCase(),bv=br?br.value:"",wv=nw?nw.value:"",cv=co?co.value:"",dv=da?da.value:"",tv=tm?tm.value:"",sv=so?so.value:DS;
var rows=D.filter(function(d){if(d.k!==K)return false;if(bv&&d.b!==bv)return false;if(wv&&d.w!==wv)return false;if(cv&&d.c!==cv)return false;if(dv&&d.d!==dv)return false;if(tv&&String(d.n)!==tv)return false;if(qt&&(d.t+" "+d.b+" "+d.w+" "+d.d+" "+(d.g||"")).toLowerCase().indexOf(qt)===-1)return false;return true;});
if(sv==="p"&&(K==="paym"||K==="simfree")){rows=interleave(rows,K==="paym"?"m":"u");}else
rows.sort(function(a,b){if(sv==="p")return((+a.pop_rank||9999)-(+b.pop_rank||9999));if(sv==="m")return(a.m-b.m)||(a.x-b.x);if(sv==="u")return(a.u-b.u)||(a.x-b.x);if(sv==="xh")return(b.x-a.x);return(a.x-b.x)||(a.m-b.m);});
var vis=rows.slice(0,shown);
list.innerHTML=vis.map(card).join("");
cnt.textContent=rows.length?("Showing "+vis.length.toLocaleString("en-GB")+" of "+rows.length.toLocaleString("en-GB")+" deals"):"No deals match those filters";
emp.hidden=rows.length>0;more.hidden=vis.length>=rows.length;
if(!more.hidden){var rem=rows.length-vis.length;more.textContent="Show "+Math.min(STEP,rem)+" more ("+rem.toLocaleString("en-GB")+" left)";}}
function reset(){shown=STEP;render();}
function load(){if(loaded)return;loaded=true;fetch("/data/mobile-deals.json",{credentials:"omit"}).then(function(r){if(!r.ok)throw new Error("load");return r.json();}).then(function(j){D=j.deals||[];if(!D.length)return;setup();ctrl.hidden=false;render();}).catch(function(){loaded=false;});}
if(q)q.addEventListener("input",reset);
[br,nw,co,da,tm,so].forEach(function(el){if(el)el.addEventListener("change",reset);});
more.addEventListener("click",function(){shown+=STEP;render();});
if("IntersectionObserver" in window){var io=new IntersectionObserver(function(es){if(es.some(function(e){return e.isIntersecting;})){io.disconnect();load();}},{rootMargin:"600px 0px"});io.observe(root);}else{load();}
root.addEventListener("focusin",load);root.addEventListener("pointerdown",load);
})();</script>'''
        return (tpl.replace('__SEC__', json.dumps(sec_id))
                   .replace('__KIND__', json.dumps(kind))
                   .replace('__PARTNER__', json.dumps(partner))
                   .replace('__SORT__', json.dumps(default_sort)))


    mob_doc = json.load(open(mob_path, encoding='utf-8')) if os.path.isfile(mob_path) else None
    mob_deals = mob_doc.get('deals', []) if mob_doc else []
    mob_checked_h = _fmt_feed_date(mob_doc.get('checked', '')) if mob_doc else '28 Dec 2026'

    payg_doc = json.load(open(payg_path, encoding='utf-8')) if os.path.isfile(payg_path) else None
    payg_deals = payg_doc.get('deals', []) if payg_doc else []
    payg_checked_h = _fmt_feed_date(payg_doc.get('checked', '')) if payg_doc else '28 Dec 2026'

    bb_doc = json.load(open(bb_path, encoding='utf-8')) if os.path.isfile(bb_path) else None
    bb_deals = bb_doc.get('deals', []) if bb_doc else []
    bb_checked_h = _fmt_feed_date(bb_doc.get('checked', '')) if bb_doc else '28 Dec 2026'

    # 1. /category/mobile-phones/new-phone-contract/ (PAYM phone contracts; no upgrade flag in feed 11655)
    paym_all = [d for d in mob_deals if d['k'] == 'paym']
    if paym_all:
        best_p = {}
        for i, d in enumerate(paym_all):
            key = (_handset_dedupe_key(d['t']), d['w'], d['d'])
            if key not in best_p or float(d['m']) < float(best_p[key]['m']):
                best_p[key] = d
        paym_dedup = [d for d in paym_all if any(d is v for v in best_p.values())]
        paym_top = _interleave_popular(paym_dedup, 'm')[:50]
        controls = (
            '<div class="chdc" hidden>'
            '<div class="chdsearch"><label for="chd-p-q">Search handset or tariff</label>'
            '<input id="chd-p-q" data-f="q" type="search" placeholder="e.g. iPhone, Galaxy, Pixel, Unlimited"></div>'
            '<div><label for="chd-p-b">Brand</label><select id="chd-p-b" data-f="b"></select></div>'
            '<div><label for="chd-p-w">Network</label><select id="chd-p-w" data-f="w"></select></div>'
            '<div><label for="chd-p-d">Data</label><select id="chd-p-d" data-f="d"></select></div>'
            '<div><label for="chd-p-c">Condition</label><select id="chd-p-c" data-f="c">'
            '<option value="">All</option><option value="New">New</option><option value="Used">Pre-owned</option></select></div>'
            '<div><label for="chd-p-s">Sort by</label><select id="chd-p-s" data-f="s">'
            '<option value="p">Most popular</option><option value="m">Lowest monthly cost</option><option value="u">Lowest upfront cost</option></select></div>'
            '</div>'
        )
        sec = (
            css
            + '<section class="chd" id="phone-contract-deals" aria-labelledby="chd-paym-h">'
            + '<h2 id="chd-paym-h">Live UK Pay Monthly Phone Contract Deals</h2>'
            + f'<p class="chdi">Showing the {len(paym_top)} most popular phone contracts from {len(paym_all):,} in-stock Carphone Warehouse Pay Monthly deals, deduplicated by handset, storage, network and data tier. Filter below by brand, network, data or condition.</p>'
            + '<p class="chdi chdpop">Phones are ordered by UK best-seller rankings for December 2026. SIM deals follow the retailer&rsquo;s recommended order. Sort by price if you prefer.</p>'
            + controls
            + f'<p class="chdn" aria-live="polite">Showing {len(paym_top)} of {len(paym_all):,} Pay Monthly phone contracts</p>'
            + '<ol class="chdlist">' + ''.join(_card(d, 'carphone-warehouse-phone-contracts') for d in paym_top) + '</ol>'
            + '<p class="chde" hidden>No phone contracts match those filters. Try clearing the search or choosing another option.</p>'
            + '<button type="button" class="chdm" hidden>Show 20 more</button>'
            + '<p class="chdmorelink">Want SIM Only or SIM-free options too? <a href="/compare-uk-mobile-deals/#mobile-deals-table">Open the full UK mobile deals table</a>.</p>'
            + f'<p class="chdad">Ad. Info only, not advice. Prices checked against Carphone Warehouse&rsquo;s Awin feed on {mob_checked_h}.</p>'
            + _filter_js('phone-contract-deals', 'paym', 'carphone-warehouse-phone-contracts', 'p')
            + '</section>'
        )
        schema = _deal_itemlist_schema(
            'UK Pay Monthly Phone Contract Deals',
            [f"{d['t']} on {d['w']} ({d['d']}, {d['n']}m) - {_fmt_gbp(d['m'])}/mo" for d in paym_top],
            [_deal_schema_img(d) for d in paym_top],
        )
        out['/category/mobile-phones/new-phone-contract/'] = (sec, schema)

    # 2. /category/mobile-phones/sim-only/ (SIM Only from feed 11655 + 1pMobile PAYG from TradeTracker 2372376)
    sim_all = [d for d in mob_deals if d['k'] == 'simonly']
    sim_blocks = ''
    sim_schema_names = []
    sim_schema_imgs = []
    if sim_all:
        sim_top = sorted(sim_all, key=_pop_rank)[:60]
        controls = (
            '<div class="chdc" hidden>'
            '<div class="chdsearch"><label for="chd-s-q">Search SIM plan</label>'
            '<input id="chd-s-q" data-f="q" type="search" placeholder="e.g. Vodafone, iD Mobile, Unlimited, 60GB"></div>'
            '<div><label for="chd-s-w">Network</label><select id="chd-s-w" data-f="w"></select></div>'
            '<div><label for="chd-s-d">Data</label><select id="chd-s-d" data-f="d"></select></div>'
            '<div><label for="chd-s-n">Contract length</label><select id="chd-s-n" data-f="n"></select></div>'
            '<div><label for="chd-s-s">Sort by</label><select id="chd-s-s" data-f="s">'
            '<option value="p">Recommended</option><option value="m">Lowest monthly cost</option></select></div>'
            '</div>'
        )
        sim_blocks += (
            css
            + '<section class="chd" id="sim-only-deals" aria-labelledby="chd-sim-h">'
            + '<h2 id="chd-sim-h">Live UK SIM Only Deals</h2>'
            + f'<p class="chdi">Showing {len(sim_top)} of {len(sim_all)} in-stock Carphone Warehouse SIM Only plans, recommended order first. Filter by network, data allowance or contract length.</p>'
            + '<p class="chdi chdpop">Phones are ordered by UK best-seller rankings for December 2026. SIM deals follow the retailer&rsquo;s recommended order. Sort by price if you prefer.</p>'
            + controls
            + f'<p class="chdn" aria-live="polite">Showing {len(sim_top)} of {len(sim_all)} SIM Only plans</p>'
            + _sim_pick_html(_cheapest_25gb_sim(sim_all), 'carphone-warehouse-sim-only', 'chd')
            + '<ol class="chdlist">' + ''.join(_card(d, 'carphone-warehouse-sim-only') for d in sim_top) + '</ol>'
            + '<p class="chde" hidden>No SIM Only deals match those filters. Try clearing the search or choosing another option.</p>'
            + '<button type="button" class="chdm" hidden>Show 20 more</button>'
            + '<p class="chdmorelink">Compare alongside phone contracts and SIM-free handsets on <a href="/compare-uk-mobile-deals/#mobile-deals-table">the full UK mobile deals table</a>.</p>'
            + f'<p class="chdad">Ad. Info only, not advice. Prices checked against Carphone Warehouse&rsquo;s Awin feed on {mob_checked_h}.</p>'
            + _filter_js('sim-only-deals', 'simonly', 'carphone-warehouse-sim-only', 'p')
            + '</section>'
        )
        sim_schema_names.extend(f"{d['t']} ({d['d']}, {d['n']}m) - {_fmt_gbp(d['m'])}/mo" for d in sim_top)
        sim_schema_imgs.extend(_deal_schema_img(d) for d in sim_top)

    if payg_deals:
        payg_rows = ''
        for d in sorted(payg_deals, key=_pop_rank):
            payg_rows += (
                '<li class="chdrow chdwithimg">' + _deal_media_html(d, banner=True, badge=((d.get('b') or '1pMobile') + ' ' + (d.get('d') or '')).strip()) + '<div class="chdmain"><span class="chdt">' + html.escape(d['t']) + '</span>'
                '<span class="chdmeta">' + html.escape(d['b']) + ' &middot; ' + html.escape(d['d']) + ' &middot; ' + html.escape(d['desc']) + '</span></div>'
                '<div class="chdprice"><span><b>' + _fmt_gbp(d['p']) + '</b></span></div>'
                '<a class="chdl" href="' + html.escape(d['l'], quote=True) + '" rel="sponsored noopener noreferrer" '
                'target="_blank" data-partner="1pmobile-payg-sims">View deal</a></li>'
            )
            sim_schema_names.append(f"{d['b']} {d['t']} - {_fmt_gbp(d['p'])}")
            sim_schema_imgs.append(_deal_schema_img(d))
        sim_blocks += (
            (css if not sim_blocks else '')
            + '<section class="chd" id="payg-sim-deals" aria-labelledby="chd-payg-h">'
            + '<h2 id="chd-payg-h">Pay As You Go (PAYG) SIM Deals from 1pMobile</h2>'
            + f'<p class="chdi">All {len(payg_deals)} current 1pMobile prepay and Pay As You Go SIM cards, recommended order first.</p>'
            + '<ol class="chdlist">' + payg_rows + '</ol>'
            + f'<p class="chdad">Ad. Info only, not advice. Prices checked against 1pMobile&rsquo;s TradeTracker feed on {payg_checked_h}.</p>'
            + '</section>'
        )

    if sim_blocks:
        out['/category/mobile-phones/sim-only/'] = (
            sim_blocks,
            _deal_itemlist_schema('UK SIM Only and Pay As You Go SIM Deals', sim_schema_names, sim_schema_imgs),
        )

    # 3. /category/mobile-phones/just-phones/ (SIM-free phones + Pre-owned / Refurbished section from feed 11655)
    sf_all = [d for d in mob_deals if d['k'] == 'simfree']
    if sf_all:
        best_sf = {}
        for d in sf_all:
            key = (_handset_dedupe_key(d['t']), d['c'])
            if key not in best_sf or float(d['u']) < float(best_sf[key]['u']):
                best_sf[key] = d
        sf_dedup = [d for d in sf_all if any(d is v for v in best_sf.values())]
        sf_top = _interleave_popular(sf_dedup, 'u')[:50]
        controls = (
            '<div class="chdc" hidden>'
            '<div class="chdsearch"><label for="chd-f-q">Search handset</label>'
            '<input id="chd-f-q" data-f="q" type="search" placeholder="e.g. iPhone, Galaxy, Pixel, Pre-Owned"></div>'
            '<div><label for="chd-f-b">Brand</label><select id="chd-f-b" data-f="b"></select></div>'
            '<div><label for="chd-f-c">Condition</label><select id="chd-f-c" data-f="c">'
            '<option value="">All conditions</option><option value="New">New</option><option value="Used">Pre-owned</option></select></div>'
            '<div><label for="chd-f-s">Sort by</label><select id="chd-f-s" data-f="s">'
            '<option value="p">Most popular</option><option value="u">Lowest upfront cost</option></select></div>'
            '</div>'
        )
        sf_used_all = [d for d in sf_all if d['c'] != 'New']
        best_u = {}
        for d in sf_used_all:
            key = _handset_dedupe_key(d['t'])
            if key not in best_u or float(d['u']) < float(best_u[key]['u']):
                best_u[key] = d
        sf_used_top = _interleave_popular([d for d in sf_used_all if any(d is v for v in best_u.values())], 'u')[:30]

        sf_html = (
            css
            + '<section class="chd" id="sim-free-phone-deals" aria-labelledby="chd-sf-h">'
            + '<h2 id="chd-sf-h">Live UK SIM-Free Phone Deals (New and Pre-Owned)</h2>'
            + f'<p class="chdi">Showing the {len(sf_top)} most popular SIM-free handsets from {len(sf_all)} in-stock Carphone Warehouse SIM-free phones ({len(sf_all) - len(sf_used_all)} new and {len(sf_used_all)} pre-owned), deduplicated by handset, storage and condition. Filter by brand or condition below.</p>'
            + '<p class="chdi chdpop">Phones are ordered by UK best-seller rankings for December 2026. SIM deals follow the retailer&rsquo;s recommended order. Sort by price if you prefer.</p>'
            + controls
            + f'<p class="chdn" aria-live="polite">Showing {len(sf_top)} of {len(sf_all)} SIM-free phones</p>'
            + '<ol class="chdlist">' + ''.join(_card(d, 'carphone-warehouse-sim-free') for d in sf_top) + '</ol>'
            + '<p class="chde" hidden>No SIM-free phones match those filters. Try clearing the search or choosing another option.</p>'
            + '<button type="button" class="chdm" hidden>Show 20 more</button>'
            + '<p class="chdmorelink">Looking for a phone contract or SIM Only plan too? <a href="/compare-uk-mobile-deals/#mobile-deals-table">Open the full UK mobile deals table</a>.</p>'
            + f'<p class="chdad">Ad. Info only, not advice. Prices checked against Carphone Warehouse&rsquo;s Awin feed on {mob_checked_h}.</p>'
            + _filter_js('sim-free-phone-deals', 'simfree', 'carphone-warehouse-sim-free', 'p')
            + '</section>'
        )
        if sf_used_top:
            sf_html += (
                '<section class="chd" id="pre-owned-sim-free-deals" aria-labelledby="chd-used-h">'
                + '<h2 id="chd-used-h">Pre-Owned and Refurbished SIM-Free Phones</h2>'
                + f'<p class="chdi">In-stock pre-owned SIM-free handsets with condition grades from the Carphone Warehouse feed ({len(sf_used_top)} models shown from {len(sf_used_all)} pre-owned listings, deduplicated by handset, storage and grade).</p>'
                + '<ol class="chdlist">' + ''.join(_card(d, 'carphone-warehouse-sim-free-preowned') for d in sf_used_top) + '</ol>'
                + f'<p class="chdad">Ad. Info only, not advice. Prices checked against Carphone Warehouse&rsquo;s Awin feed on {mob_checked_h}.</p>'
                + '</section>'
            )
        sf_schema = _deal_itemlist_schema(
            'UK SIM-Free and Pre-Owned Phones',
            [f"{d['t']} ({_cond_badge(d)}) - {_fmt_gbp(d['u'])}" for d in sf_top],
            [_deal_schema_img(d) for d in sf_top],
        )
        out['/category/mobile-phones/just-phones/'] = (sf_html, sf_schema)

    # 4. /category/utilities/broadband/ (1pBroadband 7 plans table from TradeTracker 2389674)
    if bb_deals:
        bb_rows = ''
        for d in bb_deals:
            bb_rows += (
                '<tr>'
                '<td><div class="chdplan">' + _broadband_badge(d) + '<strong>' + html.escape(d['t']) + '</strong></div></td>'
                '<td>' + html.escape(d['desc']) + '</td>'
                '<td class="chdpx">' + _fmt_gbp(d['p']) + '/month</td>'
                '<td><a class="chdl" href="' + html.escape(d['l'], quote=True) + '" rel="sponsored noopener noreferrer" '
                'target="_blank" data-partner="1pbroadband-plans">View deal</a></td>'
                '</tr>'
            )
        bb_html = (
            css
            + '<section class="chd" id="onep-broadband-plans" aria-labelledby="chd-bb-h">'
            + '<h2 id="chd-bb-h">1pBroadband UK Broadband Plans</h2>'
            + f'<p class="chdi">All {len(bb_deals)} current 1pBroadband home broadband plans, ordered by monthly price.</p>'
            + '<table class="chdtbl"><thead><tr><th>Plan</th><th>Details</th><th>Price</th><th></th></tr></thead>'
            + '<tbody>' + bb_rows + '</tbody></table>'
            + f'<p class="chdad">Ad. Info only, not advice. Prices checked against 1pBroadband&rsquo;s TradeTracker feed on {bb_checked_h}.</p>'
            + '</section>'
        )
        bb_schema = _deal_itemlist_schema(
            '1pBroadband UK Broadband Plans',
            [f"{d['b']} {d['t']} ({d['desc']}) - {_fmt_gbp(d['p'])}/month" for d in bb_deals],
        )
        out['/category/utilities/broadband/'] = (bb_html, bb_schema)

    return out


_CATEGORY_DEALS = _category_deals_blocks()

# ---- child category hubs
for parent in TOP:
    for c in children[parent]:
        lst = bycat.get(c, [])
        if c == 'uk-car-insurance-providers':
            lst = [x for x in lst if x['slug'] != 'car-insurance-renewal-went-up-uk']
        if c == 'compare-uk-loans':
            lst = [x for x in lst if x['slug'] != 'uk-personal-loan-calculator']
        cr = [('Home', '/'), (NAVNAME[parent], section_url(parent)), (catname[c], '')]
        # Always an @graph, so the BreadcrumbList travels with the ItemList. These
        # hubs render a visible trail - Home > Insurance > Car Insurance Deals - but
        # for months emitted no BreadcrumbList behind it, because shell() takes ONE
        # schema object and the ItemList had the slot. Google therefore showed the
        # URL in the result instead of the trail on the best-ranked pages on the
        # site. Section hubs never had the clash and pass crumb_schema() directly.
        _nodes = [{k: v for k, v in crumb_schema(cr).items() if k != '@context'},
                  {"@type": "ItemList",
                   "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": x['title'],
                                        "url": f"{SITE}/{x['slug']}/"} for i, x in enumerate(lst)]}]
        _gq = GUIDES.get(c, {}).get('faqs')
        if _gq:
            _nodes.append({"@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": plain(f["q"]),
                 "acceptedAnswer": {"@type": "Answer",
                                    "text": plain(f["a"])}} for f in _gq]})
        _hx, _hf = hub_extra(cat_url(c))
        if _hf:
            _nodes.append(_hf)
        _cd_html, _cd_schema = _CATEGORY_DEALS.get(cat_url(c), ('', None))
        if _cd_schema:
            _nodes.append(_cd_schema)
        items = {"@context": "https://schema.org", "@graph": _nodes}
        intro = catintro.get(c) or (f'Compare {len(lst)} {catname[c].lower()} providers side by side. '
                                    'We list cover, features and current offers so you can see the differences at a glance.')
        # ONE listing per hub. This used to render the table AND a card list of the
        # same providers underneath it — the same logos, links and buttons twice on
        # the page. Duplicate content, and on a 5-provider category it was obvious.
        # The table is the denser format and reflows to cards on mobile, so the card
        # block went and its longer description moved into the row.
        trows = ''
        for x in lst:
            rw = REWRITTEN.get(x['slug'])
            fact = ''
            src = clean(x['content'])
            if rw and (rw.get('headline') or rw.get('key_facts')):
                # `headline` is the ONE number a reader would compare across this
                # category - the AER, the excess, the price per day - and it gets its
                # own column so the table reads down instead of across. That is what
                # makes it a comparison rather than a list, for a person and for
                # anything quoting it. key_facts[0] is the fallback for pages written
                # before the field existed; it is the page's most identifying fact,
                # which is not the same thing and often does not compare.
                kf = rw.get('headline') or rw['key_facts'][0]
                _ck = rw.get('checked', '')
                fact = (f'<strong>{kf["value"]}</strong>'
                        f'<span class="tflab">{esc(html.unescape(kf["label"]))}</span>'
                        + (f'<span class="tfck">Checked {esc(_ck)}</span>' if _ck else ''))
                src = rw.get('verdict') or rw.get('intro') or src
            elif rw and (rw.get('verdict') or rw.get('intro')):
                src = rw.get('verdict') or rw.get('intro')
            # unescape first: the source already contains &mdash; etc, and esc() below
            # would otherwise print the entity as literal text in the row
            sn = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', src))).strip()
            desc = esc(sn[:185].rsplit(' ', 1)[0]) + '&hellip;' if len(sn) > 185 else esc(sn)
            go = (f'<a class="tbtn" href="{x["offer_url"]}" rel="sponsored nofollow noopener" '
                  f'target="_blank" data-partner="{esc(x["slug"])}">{esc(x["btn"])}</a>') if x['offer_url'] else ''
            logo = (f'<img src="{x["logo"]}" alt="{esc(x["title"])} logo" width="72" height="72" loading="lazy">'
                    if x['logo'] else '')
            trows += (f'<tr><td class="tl">{logo}</td>'
                      f'<td><a href="/{x["slug"]}/"><strong>{esc(x["title"])}</strong></a>'
                      f'<div class="tsub">{desc}</div>'
                      f'<a class="tmore" href="/{x["slug"]}/">Read our {esc(x["title"])} review</a></td>'
                      f'<td class="tfig">{fact or "&mdash;"}</td>'
                      f'<td class="tc">{go}</td></tr>')
        _fign = sum(1 for x in lst if REWRITTEN.get(x['slug'], {}).get('headline')
                    or REWRITTEN.get(x['slug'], {}).get('key_facts'))
        table = (f'<h2>All {len(lst)} {esc(catname[c].lower())} providers compared</h2>'
                 + (f'<p class="tnote">Figures are taken from each provider&rsquo;s own published '
                    f'terms, with the date each one was last checked. {_fign} of {len(lst)} '
                    f'checked so far; a dash means we have not verified that provider yet.</p>'
                    if _fign else '')
                 + f'<table class="cmp"><thead><tr><th></th><th>Provider</th>'
                   f'<th>Key figure</th><th></th></tr></thead>'
                   f'<tbody>{trows}</tbody></table>') if trows else ''
        # sibling categories — keeps link equity inside the section
        sibs_cat = [k for k in children[parent] if k != c and bycat.get(k)]
        sib_links = ''
        if sibs_cat:
            sib_links = ('<div class="related"><h2>Other ' + esc(NAVNAME[parent]) + ' categories</h2><div class="grid">'
                         + ''.join(f'<a href="{cat_url(k)}">{cat_icon(k, 34)}{esc(catname[k])}</a>'
                                   for k in sibs_cat) + '</div></div>')
        # A guide, where one exists, replaces the generic intro and adds the prose
        # underneath the table. The table stays ABOVE it: the table is the part an
        # answer engine lifts and a reader scans, the prose is what earns the rank.
        _g = GUIDES.get(c)
        _hi = HUB_INTRO_HTML.get(c)
        _head = (f'<div class="hub-intro">{_g["lead"]}</div>' if _g
                 else f'<div class="hub-intro">{_hi}</div>' if _hi
                 else f'<div class="hub-intro">{esc(intro)}</div>')
        if c == 'uk-car-insurance-providers' and 'car-insurance-renewal-went-up-uk' in REWRITTEN:
            _head += ('<p class="hub-intro">Car insurance renewal due? Read our '
                      '<a href="/car-insurance-renewal-went-up-uk/">UK car insurance renewal guide</a> '
                      'to compare quotes and choose your cover for the year ahead.</p>')
        if c == 'compare-uk-loans' and 'uk-personal-loan-calculator' in REWRITTEN:
            _head += ('<p class="hub-intro">Planning to borrow? Use our free '
                      '<a href="/uk-personal-loan-calculator/">UK personal loan calculator</a> '
                      'to see your monthly repayments and compare lender rate tiers.</p>')
        # Motorbike's expansion sits after the provider table and before the
        # related-categories block. The other hubs sit after that block.
        _before_related = cat_url(c) == '/category/insurance/uk-motorbike-insurance-providers/'
        body = (crumbs(cr) + f'<div class="layout cat-{c}"><main>'
                f'<div class="hubhead">{cat_icon(c, 64, eager=True)}<h1>Compare {esc(catname[c])}</h1></div>'
                + _head + DISCLOSURE + render_alt_table(c) + _cd_html + table
                + (guide_html(_g) if _g else '')
                + (_hx if _before_related else '')
                + sib_links
                + ('' if _before_related else _hx)
                + '</main>' + sidebar(c) + '</div>')
        # "from 1 UK providers side by side" is what a template writes and a person
        # never would; the one-provider category gets its own sentence.
        _heads = ([f'Compare {catname[c]} in the UK, reviewed by Compare100.'] if len(lst) < 2 else
                  [f'Compare {catname[c]} from {len(lst)} UK providers side by side' + nc
                   for nc in name_clause(brand_names(catname[c], lst))])
        _desc = fit_desc(_heads, SEC_TAIL.get(parent, SEC_TAIL['shopping']), DESC_EXTRA)
        _title = (_g.get('meta_title') if _g and _g.get('meta_title')
                  else f'Compare {catname[c]} - {len(lst)} UK Providers | Compare100')
        if _g and _g.get('meta_description'):
            _desc = _g['meta_description']
        _over = HUB_META.get(cat_url(c))
        if _over:
            if _over[0]:
                _title = _over[0]
            if _over[1]:
                _desc = _over[1]
        # The motorbike hub's provider blurbs are cut from the child reviews, and
        # one of those blurbs still carries an em dash. Replace it here so the
        # child review itself is left unchanged.
        if cat_url(c) == '/category/insurance/uk-motorbike-insurance-providers/':
            body = body.replace(' \u2014 ', ': ')
            items = json.loads(json.dumps(items).replace(' \u2014 ', ': '))
        n = write(cat_url(c), shell(_title, _desc, cat_url(c), body, items))
        _lm = max((x['modified'] for x in lst), default=datetime.now().strftime('%Y-%m-%d'))
        urls.append((cat_url(c), _lm)); sizes.append(n)

# Neutral SIM comparison block for Shorts landing page (28 Dec 2026). Placed at the
# very top of <main> so the verdict, table and live affiliate button sit on the
# first 390px mobile screen. Figures are copied from the verified review page.
NEUTRAL_TOP_MOBILE = {
    'mobile-phones': (
        '<style>.nftop{border:1px solid #d6deea;border-left:5px solid var(--brand);border-radius:10px;background:#f8fafc;padding:10px 10px 8px;margin:0 0 14px}.nftop .nfv{margin:0 0 7px;font-size:14.5px;line-height:1.35}.nftop table.nfc{width:100%;border-collapse:collapse;margin:0 0 8px;font-size:12.5px;line-height:1.28;background:#fff}.nftop .nfc th{background:#eef2f7;border:1px solid var(--line);padding:4px 5px;text-align:left;font-size:11px;text-transform:uppercase;letter-spacing:.2px;color:var(--mut)}.nftop .nfc td{border:1px solid var(--line);padding:5px;vertical-align:top}.nftop .nfc td strong{display:block;font-size:13px}.nftop .nfc .nfs{display:block;font-size:11.5px;color:var(--mut);margin-top:1px}.nftop .nfc td.nfp{white-space:nowrap;font-weight:700}.nftop .nfc tr.nfw td{background:#eefaf1}.nfcta{display:block;text-align:center;background:#0a7d33;color:#fff!important;font-weight:800;font-size:16px;line-height:1.25;padding:11px 10px;border-radius:8px;text-decoration:none}.nfad{margin:5px 0 0;font-size:11.5px;line-height:1.3;color:var(--mut);text-align:center}body:has(.nftop) .crumb{padding:7px 0}@media(max-width:640px){body:has(.nftop) header.top .wrap{padding-top:9px;padding-bottom:9px}body:has(.nftop) nav.main a{padding-top:8px;padding-bottom:8px}}</style><section class="nftop" id="sim-price-rise-comparison" aria-label="SIM-only price comparison">'
        '<p class="nfv"><strong>Our verdict:</strong> the <strong>&pound;6.00</strong> rolling <strong>25GB</strong> iD Mobile SIM '
        'from Carphone Warehouse has <strong>no annual price rise</strong>, while its &pound;8.00 Vodafone SIM Only Basics 60GB '
        '12-month plan rises to <strong>&pound;10.50 from 1 April 2027</strong>.</p>'
        '<table class="nfc"><thead><tr><th>SIM-only plan</th><th>Monthly price</th><th>Price from April 2027</th></tr></thead><tbody>'
        '<tr class="nfw"><td><strong>Carphone Warehouse: iD Mobile</strong>'
        '<span class="nfs">25GB, unlimited minutes and texts, 1-month rolling</span></td>'
        '<td class="nfp">&pound;6.00</td><td class="nfp">&pound;6.00, no annual rise</td></tr>'
        '<tr><td><strong>Carphone Warehouse: Vodafone</strong>'
        '<span class="nfs">SIM Only Basics 60GB, 12-month plan</span></td>'
        '<td class="nfp">&pound;8.00</td><td class="nfp">&pound;10.50</td></tr>'
        '</tbody></table>'
        '<a class="nfcta" href="https://www.awin1.com/cread.php?s=3590051&v=2264&q=485637&r=1384599" '
        'rel="sponsored nofollow noopener" target="_blank" data-partner="carphone-warehouse-sim-only">'
        'See the &pound;6 SIM-only deals at Carphone Warehouse</a>'
        '<p class="nfad">Checked 20 December 2026. Ad: we may earn a commission if you buy through this link, at no extra cost to you.</p>'
        '</section>'),
}
# ---- Live UK mobile deals table for /compare-uk-mobile-deals/ (28 Dec 2026).
# Pay Monthly phones, SIM Only and SIM-Free, built from the Carphone Warehouse Awin
# Enhanced Telco Feed (feed 11655, in-stock rows only). parse_awin_simfree.py writes
# src/static/data/mobile-deals.json, which the build copies to /data/mobile-deals.json
# and the page lazy-loads. Placed directly below the neutral top block so that block
# stays above the fold. Every aw_deep_link is kept byte-for-byte.
def _mobile_deals_section():
    path = os.path.join(HERE, 'static', 'data', 'mobile-deals.json')
    if not os.path.isfile(path):
        return ''
    doc = json.load(open(path, encoding='utf-8'))
    deals = doc.get('deals') or []
    if not deals:
        return ''
    counts = {k: sum(1 for d in deals if d['k'] == k) for k in ('paym', 'simonly', 'simfree')}
    checked = doc.get('checked', '')
    try:
        _y, _m, _dd = checked.split('-')
        checked_h = f'{int(_dd)} ' + ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][int(_m) - 1] + f' {_y}'
    except Exception:
        checked_h = '28 Dec 2026'

    def _gbp(v):
        v = float(v)
        return '£{:,.0f}'.format(v) if v == int(v) else '£{:,.2f}'.format(v)

    def _card(d):
        bits = []
        if d['k'] == 'paym':
            bits = [html.escape(d['w']), html.escape(d['d']) + ' data', f"{d['n']} months", 'New' if d['c'] == 'New' else 'Pre-owned']
            price = (f'<span><b>{_gbp(d["u"])}</b> upfront</span><span><b>{_gbp(d["m"])}</b> a month</span>'
                     f'<span><b>{_gbp(d["x"])}</b> total cost</span>')
        elif d['k'] == 'simonly':
            bits = [html.escape(d['d']) + ' data', '1 month rolling' if d['n'] == 1 else f"{d['n']} months"]
            price = f'<span><b>{_gbp(d["m"])}</b> a month</span><span><b>{_gbp(d["x"])}</b> total cost</span>'
        else:
            bits = [html.escape(d['b']), 'New' if d['c'] == 'New' else 'Pre-owned', 'No contract']
            price = f'<span><b>{_gbp(d["u"])}</b></span>'
        gift = f'<span class="mdtg">Includes {html.escape(d["g"])}</span>' if d.get('g') else ''
        if _deal_img_ok(d):
            media = ('<img class="mdtimg" src="' + html.escape(d['img'], quote=True) + '" alt="' + html.escape(d['t'], quote=True) + '" '
                     'width="' + str(int(d.get('iw') or 160)) + '" height="' + str(int(d.get('ih') or 200)) + '" '
                     'loading="lazy" decoding="async">')
        elif d['k'] == 'simonly':
            media = '<span class="mdtbadge">' + html.escape(d.get('w') or 'SIM Only') + '</span>'
        else:
            media = '<span class="mdtimg mdtph" aria-hidden="true"></span>'
        return ('<li class="mdtrow mdtwithimg">' + media + '<div class="mdtmain"><span class="mdtt">' + html.escape(d['t']) + '</span>'
                '<span class="mdtmeta">' + ' &middot; '.join(b for b in bits if b) + '</span>' + gift + '</div>'
                '<div class="mdtprice">' + price + '</div>'
                '<a class="mdtl" href="' + html.escape(d['l'], quote=True) + '" rel="sponsored noopener noreferrer" '
                'target="_blank" data-partner="carphone-warehouse-mobile-deals">View deal</a></li>')

    first = _interleave_popular([d for d in deals if d['k'] == 'paym'], 'm')[:20]
    static_rows = ''.join(_card(d) for d in first)
    _pick = _cheapest_25gb_sim(deals)
    mdt_pick = ''
    if _pick:
        # Shown on the SIM Only tab; JS hides it on the other tabs.
        mdt_pick = ('<div class="mdtpick" id="mdt-cheapest-25gb">'
                    '<span class="mdtpicklbl">Cheapest 25GB+ plan</span>'
                    '<ol>' + _card(_pick) + '</ol></div>')
    css = (
        '<style>'
        '.mdt{border:1px solid var(--line);border-radius:10px;background:#fff;padding:12px;margin:0 0 16px;color:var(--ink)}'
        '.mdt h2{margin:0 0 4px;font-size:20px;line-height:1.25;color:var(--ink)}'
        '.mdt .mdti{margin:0 0 10px;font-size:14px;line-height:1.4;color:var(--mut)}'
        '.mdt .mdtpick{border:2px solid var(--brand);border-radius:8px;background:var(--bg);padding:6px 8px;margin:0 0 8px}'
        '.mdt .mdtpicklbl{display:inline-block;font-size:12px;font-weight:700;color:#fff;background:var(--brand);border-radius:4px;padding:2px 8px;margin:2px 0 0}'
        '.mdt .mdtpick ol{list-style:none;margin:0;padding:0}'
        '.mdt .mdtpick .mdtrow{border-bottom:0}'
        '.mdt .mdttabs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px;margin:0 0 8px}'
        '.mdt .mdttab{font:inherit;font-weight:700;font-size:13.5px;line-height:1.2;padding:9px 4px;border:2px solid var(--brand);border-radius:8px;background:#fff;color:var(--brand);cursor:pointer}'
        '.mdt .mdttab[aria-selected="true"]{background:var(--brand);color:#fff}'
        '.mdt .mdttab small{display:block;font-weight:400;font-size:11.5px;margin-top:2px}'
        '.mdt .mdtc{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:8px;margin:0 0 8px}'
        '.mdt .mdtc label{display:block;font-size:12px;font-weight:700;color:var(--ink);margin:0 0 3px}'
        '.mdt .mdtc input,.mdt .mdtc select{width:100%;box-sizing:border-box;font:inherit;font-size:14px;padding:7px 8px;border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--ink)}'
        '.mdt .mdtc input:focus,.mdt .mdtc select:focus,.mdt .mdttab:focus{outline:2px solid var(--ink);outline-offset:1px}'
        '.mdt .mdtn{margin:0 0 6px;font-size:13px;color:var(--mut)}'
        '.mdt ol.mdtlist{list-style:none;margin:0;padding:0}'
        '.mdt .mdtrow{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 10px;border-bottom:1px solid var(--line);padding:9px 2px;align-items:center}'
        '.mdt .mdtmain{min-width:0}'
        '.mdt .mdtt{display:block;font-weight:600;font-size:14px;line-height:1.3}'
        '.mdt .mdtmeta{display:block;font-size:12.5px;color:var(--mut);margin-top:2px}'
        '.mdt .mdtg{display:block;font-size:12px;color:var(--mut);margin-top:2px}'
        '.mdt .mdtprice{grid-column:1;display:flex;flex-wrap:wrap;gap:2px 10px;font-size:12.5px;color:var(--mut)}'
        '.mdt .mdtprice b{color:var(--ink);font-size:14px}'
        '.mdt a.mdtl{grid-column:2;grid-row:1/span 2;display:inline-block;background:var(--brand);color:#fff!important;font-weight:700;font-size:13px;padding:8px 11px;border-radius:6px;text-decoration:none;white-space:nowrap}'
        '.mdt .mdtm{display:block;width:100%;margin:10px 0 0;padding:10px;font:inherit;font-weight:700;font-size:15px;color:var(--brand);background:#fff;border:2px solid var(--brand);border-radius:8px;cursor:pointer}'
        '.mdt .mdte{margin:8px 0 0;font-size:14px;color:var(--mut)}'
        '.mdt .mdtad{margin:8px 0 0;font-size:11.5px;line-height:1.3;color:var(--mut)}'
        '.mdt .mdtrow.mdtwithimg{grid-template-columns:52px minmax(0,1fr) auto}'
        '.mdt .mdtrow.mdtwithimg>.mdtimg,.mdt .mdtrow.mdtwithimg>.mdtbadge{grid-column:1;grid-row:1/span 2;align-self:center}'
        '.mdt .mdtrow.mdtwithimg>.mdtmain,.mdt .mdtrow.mdtwithimg>.mdtprice{grid-column:2}'
        '.mdt .mdtrow.mdtwithimg>a.mdtl{grid-column:3}'
        '.mdt .mdtimg{display:block;width:52px;height:70px;object-fit:contain;background:#fff}'
        '.mdt .mdtph{box-sizing:border-box;background:var(--bg);border:1px solid var(--line);border-radius:6px}'
        '.mdt .mdtbadge{display:flex;align-items:center;justify-content:center;text-align:center;width:52px;height:70px;box-sizing:border-box;padding:3px;font-size:10.5px;line-height:1.2;font-weight:700;color:var(--brand);background:var(--bg);border:1px solid var(--line);border-radius:6px}'
        '@media(min-width:640px){.mdt .mdtrow.mdtwithimg{grid-template-columns:60px minmax(0,1fr) auto auto}.mdt .mdtrow.mdtwithimg>.mdtprice{grid-column:3}.mdt .mdtrow.mdtwithimg>a.mdtl{grid-column:4}.mdt .mdtimg,.mdt .mdtbadge{width:60px;height:80px}}'
        '@media(max-width:480px){.mdt{padding:10px 8px}}'
        '@media(min-width:640px){.mdt .mdtc{grid-template-columns:repeat(3,minmax(0,1fr))}.mdt .mdtrow{grid-template-columns:minmax(0,1fr) auto auto}.mdt .mdtprice{grid-column:2;grid-row:1;flex-direction:column;gap:1px;text-align:right}.mdt a.mdtl{grid-column:3;grid-row:1}}'
        '</style>')

    def _tab(k, label):
        sel = 'true' if k == 'paym' else 'false'
        return (f'<button type="button" class="mdttab" role="tab" id="mdt-tab-{k}" data-k="{k}" aria-selected="{sel}" '
                f'aria-controls="mdt-panel">{label}<small>{counts[k]:,} deals</small></button>')

    tabs = ('<div class="mdttabs" id="mdt-tabs" role="tablist" aria-label="Deal type" hidden>'
            + _tab('paym', 'Pay Monthly phones') + _tab('simonly', 'SIM Only') + _tab('simfree', 'SIM-Free')
            + '</div>')
    controls = (
        '<div class="mdtc" id="mdt-controls" hidden>'
        '<div><label for="mdt-q">Search</label><input type="search" id="mdt-q" placeholder="e.g. iPhone 256GB" autocomplete="off"></div>'
        '<div id="mdt-brand-wrap"><label for="mdt-brand">Brand</label><select id="mdt-brand"><option value="">All brands</option></select></div>'
        '<div id="mdt-net-wrap"><label for="mdt-net">Network</label><select id="mdt-net"><option value="">All networks</option></select></div>'
        '<div id="mdt-cond-wrap"><label for="mdt-cond">Condition</label><select id="mdt-cond"><option value="">All</option><option value="New">New</option><option value="Used">Used / refurbished</option></select></div>'
        '<div id="mdt-data-wrap"><label for="mdt-data">Min data</label><select id="mdt-data"><option value="">Any data</option><option value="10">10GB+</option><option value="25">25GB+</option><option value="50">50GB+</option><option value="100">100GB+</option><option value="unlimited">Unlimited</option></select></div>'
        '<div><label for="mdt-sort">Sort</label><select id="mdt-sort"><option value="p">Most popular</option><option value="ma">Lowest monthly cost</option><option value="ua">Lowest upfront cost</option></select></div>'
        '</div>')
    js = r'''<script>(function(){
var root=document.getElementById("mobile-deals-table");if(!root||!window.fetch)return;
var loaded=false,D=[],tab="paym",shown=20,STEP=20;
var list=document.getElementById("mdt-list"),more=document.getElementById("mdt-more"),cnt=document.getElementById("mdt-count"),empty=document.getElementById("mdt-empty");
var q=document.getElementById("mdt-q"),br=document.getElementById("mdt-brand"),nw=document.getElementById("mdt-net"),co=document.getElementById("mdt-cond"),da=document.getElementById("mdt-data"),so=document.getElementById("mdt-sort");
function gbp(v){v=Number(v);return "\u00a3"+(v===Math.round(v)?Math.round(v).toLocaleString("en-GB"):v.toLocaleString("en-GB",{minimumFractionDigits:2,maximumFractionDigits:2}));}
function el(tag,cls,text){var e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e;}
function dataGb(d){if(!d)return -1;if(d==="Unlimited")return 1e9;var m=/^([\d.]+)GB$/.exec(d);return m?parseFloat(m[1]):-1;}
function fill(sel,vals,all){var cur=sel.value;sel.textContent="";var o=document.createElement("option");o.value="";o.textContent=all;sel.appendChild(o);vals.forEach(function(v){var x=document.createElement("option");x.value=v;x.textContent=v;sel.appendChild(x);});sel.value=vals.indexOf(cur)>=0?cur:"";}
function uniq(a){var s={};a.forEach(function(v){if(v)s[v]=1;});return Object.keys(s).sort();}
function setupTab(){
 var rows=D.filter(function(d){return d.k===tab;});
 fill(br,uniq(rows.map(function(d){return d.b;})),"All brands");
 fill(nw,uniq(rows.map(function(d){return d.w;})),"All networks");
 var pick=document.getElementById("mdt-cheapest-25gb");if(pick)pick.hidden=(tab!=="simonly");
 document.getElementById("mdt-brand-wrap").hidden=(tab==="simonly");
 document.getElementById("mdt-net-wrap").hidden=(tab==="simfree");
 document.getElementById("mdt-cond-wrap").hidden=(tab==="simonly");
 document.getElementById("mdt-data-wrap").hidden=(tab==="simfree");
 var opts=tab==="simfree"?[["p","Most popular"],["ua","Lowest upfront cost"]]:tab==="simonly"?[["p","Recommended"],["ma","Lowest monthly cost"]]:[["p","Most popular"],["ma","Lowest monthly cost"],["ua","Lowest upfront cost"]];
 var cur=so.value;so.textContent="";opts.forEach(function(p){var o=document.createElement("option");o.value=p[0];o.textContent=p[1];so.appendChild(o);});
 so.value=opts.some(function(p){return p[0]===cur;})?cur:"p";
 q.placeholder=tab==="simonly"?"e.g. Unlimited":"e.g. iPhone 256GB";
 var tabs=root.querySelectorAll(".mdttab");for(var i=0;i<tabs.length;i++){tabs[i].setAttribute("aria-selected",tabs[i].getAttribute("data-k")===tab?"true":"false");}
}
function mk(d){return String(d.t||"").replace(/\s*\([^)]*\)\s*$/,"").trim().toLowerCase();}
function interleave(rows,cost){var g={},order=[];
rows.forEach(function(d,i){var k=mk(d);if(!g[k]){g[k]=[];order.push(k);}g[k].push([i,d]);});
order.sort(function(a,b){var ra=Math.min.apply(null,g[a].map(function(p){return +p[1].pop_rank||9999;})),rb=Math.min.apply(null,g[b].map(function(p){return +p[1].pop_rank||9999;}));return (ra-rb)||(g[a][0][0]-g[b][0][0]);});
order.forEach(function(k){g[k].sort(function(p,q){return ((+p[1][cost]||0)-(+q[1][cost]||0))||(p[0]-q[0]);});});
var out=[],r=0,added=true;while(added){added=false;order.forEach(function(k){if(r<g[k].length){out.push(g[k][r][1]);added=true;}});r++;}
return out;}
function filtered(){
 var s=(q.value||"").toLowerCase().trim(),words=s?s.split(/\s+/):[],b=br.value,n=nw.value,c=co.value,dv=da.value;
 var r=D.filter(function(d){
  if(d.k!==tab)return false;
  if(tab!=="simonly"&&b&&d.b!==b)return false;
  if(tab!=="simfree"&&n&&d.w!==n)return false;
  if(tab!=="simonly"&&c&&d.c!==c)return false;
  if(tab!=="simfree"&&dv){var g=dataGb(d.d);if(dv==="unlimited"){if(d.d!=="Unlimited")return false;}else if(g<parseFloat(dv))return false;}
  if(words.length){var t=(d.t+" "+d.b+" "+d.w+" "+d.d+" "+(d.c==="New"?"new":"pre-owned used refurbished")).toLowerCase();for(var i=0;i<words.length;i++){if(t.indexOf(words[i])<0)return false;}}
  return true;});
 if(so.value==="p"&&(tab==="paym"||tab==="simfree")){return interleave(r,tab==="paym"?"m":"u");}
 if(so.value==="p"){r.sort(function(a,b){return ((+a.pop_rank||9999)-(+b.pop_rank||9999));});return r;}
 var key=so.value.charAt(0)==="m"?"m":so.value.charAt(0)==="u"?"u":"x",dir=so.value.charAt(1)==="d"?-1:1;
 r.sort(function(a,b){return (a[key]-b[key])*dir||(a.x-b.x)||a.t.localeCompare(b.t);});
 return r;}
function card(d){
 var li=el("li","mdtrow mdtwithimg");
 if(d.img&&/^\/img\/deals\/[a-z0-9-]+\.webp$/.test(d.img)){var im=el("img","mdtimg");im.setAttribute("src",d.img);im.setAttribute("alt",d.t);im.setAttribute("width",String(+d.iw||160));im.setAttribute("height",String(+d.ih||200));im.setAttribute("loading","lazy");im.setAttribute("decoding","async");li.appendChild(im);}
 else if(d.k==="simonly"){li.appendChild(el("span","mdtbadge",d.w||"SIM Only"));}
 else{var ph=el("span","mdtimg mdtph");ph.setAttribute("aria-hidden","true");li.appendChild(ph);}
 var main=el("div","mdtmain");main.appendChild(el("span","mdtt",d.t));
 var bits=[];
 if(d.k==="paym"){bits=[d.w,d.d+" data",d.n+" months",d.c==="New"?"New":"Pre-owned"];}
 else if(d.k==="simonly"){bits=[d.d+" data",d.n===1?"1 month rolling":d.n+" months"];}
 else{bits=[d.b,d.c==="New"?"New":"Pre-owned","No contract"];}
 main.appendChild(el("span","mdtmeta",bits.filter(Boolean).join(" \u00b7 ")));
 if(d.g)main.appendChild(el("span","mdtg","Includes "+d.g));
 li.appendChild(main);
 var p=el("div","mdtprice");
 function part(v,label){var s=document.createElement("span");s.appendChild(el("b","",gbp(v)));if(label)s.appendChild(document.createTextNode(" "+label));p.appendChild(s);}
 if(d.k==="paym"){part(d.u,"upfront");part(d.m,"a month");part(d.x,"total cost");}
 else if(d.k==="simonly"){part(d.m,"a month");part(d.x,"total cost");}
 else{part(d.u,"");}
 li.appendChild(p);
 var a=el("a","mdtl","View deal");a.setAttribute("href",d.l);a.setAttribute("rel","sponsored noopener noreferrer");a.setAttribute("target","_blank");a.setAttribute("data-partner","carphone-warehouse-mobile-deals");a.setAttribute("aria-label","View deal: "+d.t);
 li.appendChild(a);return li;}
function render(){
 var r=filtered(),n=Math.min(shown,r.length);list.textContent="";
 for(var i=0;i<n;i++)list.appendChild(card(r[i]));
 var label=tab==="paym"?"Pay Monthly phone deals":tab==="simonly"?"SIM Only deals":"SIM-free phones";
 cnt.textContent=r.length?"Showing "+n+" of "+r.length.toLocaleString("en-GB")+" "+label:"";
 empty.hidden=r.length>0;
 if(r.length>n){more.hidden=false;more.textContent=(r.length-n)<=STEP?"Show all "+r.length.toLocaleString("en-GB"):"Show "+STEP+" more";}else{more.hidden=true;}}
function reset(){shown=STEP;render();}
function load(){
 if(loaded)return;loaded=true;
 fetch("/data/mobile-deals.json",{credentials:"omit"}).then(function(r){if(!r.ok)throw new Error("load");return r.json();}).then(function(j){
  D=j.deals||[];if(!D.length)return;
  setupTab();render();
  document.getElementById("mdt-tabs").hidden=false;document.getElementById("mdt-controls").hidden=false;
 }).catch(function(){loaded=false;});}
var tabs=root.querySelectorAll(".mdttab");
for(var i=0;i<tabs.length;i++){(function(b){b.addEventListener("click",function(){tab=b.getAttribute("data-k");shown=STEP;q.value="";co.value="";da.value="";setupTab();render();});})(tabs[i]);}
[q].forEach(function(x){x.addEventListener("input",reset);});
[br,nw,co,da,so].forEach(function(x){x.addEventListener("change",reset);});
more.addEventListener("click",function(){shown+=STEP;render();});
if("IntersectionObserver" in window){var io=new IntersectionObserver(function(es){if(es.some(function(e){return e.isIntersecting;})){io.disconnect();load();}},{rootMargin:"600px 0px"});io.observe(root);}
else{load();}
root.addEventListener("focusin",load);root.addEventListener("pointerdown",load);
})();</script>'''
    return (
        css
        + '<section class="mdt" id="mobile-deals-table" aria-labelledby="mdt-h">'
        + '<h2 id="mdt-h">Live UK Mobile Deals: Pay Monthly, SIM Only and SIM-Free</h2>'
        + '<p class="mdti">Compare ' + f'{counts["paym"]:,}' + ' Pay Monthly phone deals, ' + str(counts['simonly'])
        + ' SIM Only plans and ' + str(counts['simfree']) + ' SIM-free phones, all in stock. '
        + 'Pick a tab, then filter by brand, network, data or condition and sort by most popular, monthly cost or upfront cost.</p>'
        + '<p class="mdti mdtpop">Phones are ordered by UK best-seller rankings for December 2026. SIM deals follow the retailer&rsquo;s recommended order. Sort by price if you prefer.</p>'
        + '<p class="mdti">Dedicated deal pages: <a href="/category/mobile-phones/new-phone-contract/">Phone contracts</a> &middot; <a href="/category/mobile-phones/sim-only/">SIM Only &amp; PAYG</a> &middot; <a href="/category/mobile-phones/just-phones/">SIM-Free &amp; Pre-Owned</a>.</p>'
        + tabs + controls
        + '<p class="mdtn" id="mdt-count" aria-live="polite">Showing ' + str(len(first)) + ' of ' + f'{counts["paym"]:,}' + ' Pay Monthly phone deals</p>'
        + mdt_pick
        + '<div id="mdt-panel" role="tabpanel"><ol class="mdtlist" id="mdt-list">' + static_rows + '</ol></div>'
        + '<p class="mdte" id="mdt-empty" hidden>No deals match those filters. Try clearing the search or choosing another option.</p>'
        + '<noscript><p class="mdte">Turn on JavaScript to filter, sort and see every deal. The Pay Monthly deals above are the most popular options.</p></noscript>'
        + '<button type="button" class="mdtm" id="mdt-more" hidden>Show 20 more</button>'
        + '<p class="mdtad">Ad. Info only, not advice. Prices checked against Carphone Warehouse\'s Awin feed on ' + checked_h + '.</p>'
        + js
        + '</section>')


MOBILE_DEALS_SECTION = _mobile_deals_section()

# ---- top-level category hubs
for parent in TOP:
    cr = [('Home', '/'), (NAVNAME[parent], '')]
    blocks = ''
    for c in children[parent]:
        lst = bycat.get(c, [])
        if not lst: continue
        chips = ''.join(f'<a href="/{x["slug"]}/">' +
                        (f'<img src="{x["logo"]}" alt="{esc(x["title"])} logo" width="180" height="88" loading="lazy" decoding="async">' if x['logo'] else '') +
                        f'{esc(x["title"])}</a>' for x in lst[:8])
        blocks += (f'<h2 class="cathead">{cat_icon(c, 34)}<a href="{cat_url(c)}">{esc(catname[c])}</a> '
                   f'<span style="font-size:14px;font-weight:400;color:#5b6875">({len(lst)} providers)</span></h2>'
                   f'<div class="grid">{chips}</div>')
    if parent == 'money' and 'uk-personal-loan-calculator' in REWRITTEN:
        blocks += ('<p class="hub-intro">Work out what borrowing would cost with our free '
                   '<a href="/uk-personal-loan-calculator/">UK personal loan calculator</a>, '
                   'including monthly repayments and lender rate tiers.</p>')
    if parent == 'travel' and 'skyscanner-cheap-flights' in REWRITTEN:
        blocks += ('<p class="hub-intro">You can compare ranking, displayed fares and who you book with in our '
                   '<a href="/skyscanner-cheap-flights/">Skyscanner cheap flights review</a>.</p>')
    _su = section_url(parent)
    _hx, _hf = hub_extra(_su)
    body = (crumbs(cr) + f'<div class="layout cat-{parent}"><main>' + NEUTRAL_TOP_MOBILE.get(parent, '')
            + (MOBILE_DEALS_SECTION if parent == 'mobile-phones' else '')
            + f'<div class="hubhead">{cat_icon(parent, 64, eager=True)}<h1>Compare UK {"Mobile" if parent == "mobile-phones" else NAVNAME[parent]} Deals</h1></div>'
            f'<div class="hub-intro">Browse every {"mobile" if parent == "mobile-phones" else NAVNAME[parent].lower()} category on Compare100 and compare UK providers side by side.</div>'
            + blocks + _hx + '</main>' + sidebar(parent) + '</div>')
    # The section hub lists its own child categories, so name them: it is the one
    # thing that makes these seven descriptions different from each other.
    # Biggest categories first: only four or five names fit, and they should be
    # the ones people search for, not whichever happen to sort first.
    _kids = [catname[c] for c in sorted((k for k in children[parent] if bycat.get(k)),
                                        key=lambda k: (-len(bycat[k]), catname[k]))]
    _tot = sum(len(bycat.get(c, [])) for c in children[parent])
    _sp = SEC_PHRASE.get(parent, NAVNAME[parent].lower())
    _heads = [f'Compare UK {_sp} deals side by side: '
              + ', '.join(_kids[:k - 1]) + f' and {_kids[k - 1]}.'
              for k in range(len(_kids), 1, -1)]
    _heads.append(f'Compare UK {_sp} deals side by side.')
    _desc = fit_desc(_heads,
                     [f' All {_tot} providers across {len(_kids)} categories, reviewed by Compare100.',
                      f' {_tot} UK providers, reviewed and compared in one place.',
                      f' {_tot} UK providers compared.', ''])
    _title = f'Compare UK {"Mobile" if parent == "mobile-phones" else NAVNAME[parent]} Deals | Compare100'
    _over = HUB_META.get(_su)
    if _over:
        if _over[0]:
            _title = _over[0]
        if _over[1]:
            _desc = _over[1]
    _schema = crumb_schema(cr)
    if _hf:
        _schema = {"@context": "https://schema.org", "@graph": [
            {k: v for k, v in _schema.items() if k != '@context'},
            _hf,
        ]}
    if parent in NEUTRAL_TOP_TRAVEL:
        body = body.replace('<main>', '<main>' + NEUTRAL_TOP_TRAVEL[parent], 1)
    if parent == 'travel':
        _travel_intro = '<div class="hub-intro">Browse every travel category on Compare100 and compare UK providers side by side.</div>'
        body = body.replace(_travel_intro, _travel_intro + TRAVEL_PARKING_QUOTES, 1)
    n = write(_su, shell(_title, _desc, _su, body, _schema))
    _lm = max((x['modified'] for c in children[parent] for x in bycat.get(c, [])),
              default=datetime.now().strftime('%Y-%m-%d'))
    urls.append((_su, _lm)); sizes.append(n)

# ---- static pages
# These three carried no Yoast description at all, so the fallback used the page
# title: "Contact Us" is a ten-character description. Written out properly here,
# from what each page actually says.
STATIC_DESC = {
    'contact-us': 'Get in touch with Compare100 about a provider listing, a correction to '
                  'something on the site, or working with us. Every message is read by a person.',
    'privacy-policy-2': 'What Compare100 collects, what it is used for, who it is shared with and '
                        'how cookies are used on the site. We do not sell your personal information.',
    'terms-and-conditions': 'The terms for using Compare100: what the comparisons are, the limits '
                            'on pricing and availability, third-party links, and your rights and ours.',
}
# The WordPress contact page invited people to "use the form below" and the form
# did not survive the export, so the page had no way of reaching anyone at all.
# Replaced with the address itself, and with what we can and cannot help with -
# most messages to a comparison site are actually meant for the provider.
PAGE_HTML = {
    'contact-us': (
        '<h1>Contact Compare100</h1>'
        '<p>Whatever you are getting in touch about, it arrives in the same place '
        'and a person reads it.</p>'
        '<p class="email"><a href="mailto:support@compare100.com">support@compare100.com</a></p>'
        '<h2>Things worth writing to us about</h2>'
        '<ul>'
        '<li><strong>Something on the site looks wrong.</strong> A rate, a price or a '
        'policy detail that has changed since we checked it. Tell us which page and we '
        'will check it against the provider&rsquo;s own documents and correct it.</li>'
        '<li><strong>You work for a provider we list.</strong> If something about your '
        'entry is out of date, missing or unfair, we would rather hear it from you than '
        'leave it wrong.</li>'
        '<li><strong>You would like to be listed.</strong> Tell us what you offer and '
        'which of our categories it belongs in.</li>'
        '<li><strong>Working together.</strong> Partnership and advertising enquiries '
        'are welcome.</li>'
        '</ul>'
        '<h2>Things we cannot help with</h2>'
        '<p>Compare100 is not an insurer, a lender, a broker or an adviser. We cannot '
        'see, change or cancel any policy or account you hold, and we cannot give you '
        'financial advice or tell you which product to choose.</p>'
        '<p>If you need to make a claim, chase an application, or complain about a '
        'product you have bought, the provider has to deal with it &mdash; their contact '
        'details are on their own website, and our page about them explains how their '
        'complaints route works.</p>'
        '<h2>How long we take</h2>'
        '<p>Usually a couple of working days. Corrections to a page tend to be dealt '
        'with faster than that, because a wrong figure on the site matters more than '
        'anything else in the inbox.</p>'),
}
REWRITTEN_PAGES = True
for p in pages:
    if p['slug'] in ('home', ''): continue  # rendered as the homepage itself
    if p['slug'] in DROP_PAGES: continue    # theme leftovers with no content
    if p['slug'] in SECTION_PAGES: continue # rendered as the section hub, further up
    cr = [('Home', '/'), (p['title'], '')]
    rwp = REWRITTEN.get(p['slug'])
    if rwp:
        art, pfaqs = render_rewritten(rwp, '', '', cr, [])
        p['seo_title'] = rwp.get('meta_title') or p['seo_title']
        p['seo_desc']  = rwp.get('meta_description') or p['seo_desc']
    elif p['slug'] in PAGE_HTML:
        art = PAGE_HTML[p['slug']]
        pfaqs = []
    else:
        art = f'<h1>{esc(p["title"])}</h1>' + fix_links(''.join(paragraphs(p['content'])), p['slug'])
        pfaqs = []
    _sch = crumb_schema(cr)
    if pfaqs:
        _sch = {"@context": "https://schema.org", "@graph": [_sch, {"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": plain(f["q"]),
             "acceptedAnswer": {"@type": "Answer", "text": plain(f["a"])}} for f in pfaqs]}]}
    # Named author and the organisation, so /about-us/#andrew-king resolves.
    # Facts are the ones already on this page: Andrew King, independent, since 2011.
    if p['slug'] == 'about-us' and isinstance(_sch, dict) and '@graph' in _sch:
        _sch['@graph'].extend([
            {"@type": "Organization",
             "@id": f"{SITE}/#organization",
             "name": "Compare100",
             "url": f"{SITE}/",
             "foundingDate": "2011",
             "founder": {"@id": f"{SITE}/about-us/#andrew-king"},
             "email": "support@compare100.com",
             "publishingPrinciples": f"{SITE}/how-we-compare/",
             "correctionsPolicy": f"{SITE}/how-we-compare/#corrections"},
            {"@type": "Person",
             "@id": f"{SITE}/about-us/#andrew-king",
             "name": "Andrew King",
             "url": f"{SITE}/about-us/#andrew-king",
             "description": "Independent owner and editor of Compare100, comparing UK providers since 2011.",
             "worksFor": {"@id": f"{SITE}/#organization"}},
        ])
    body = (crumbs(cr) + '<div class="layout"><main><article>' + art +
            '</article></main>' + sidebar() + '</div>')
    _pub = p.get('status', 'publish') == 'publish'
    n = write(f'/{p["slug"]}/', shell(p['seo_title'] or f'{p["title"]} | Compare100',
                                      p['seo_desc'] or STATIC_DESC.get(p['slug']) or p['title'],
                                      f'/{p["slug"]}/', body,
                                      _sch,
                                      robots='index,follow,max-image-preview:large' if _pub else 'noindex,nofollow'))
    if _pub: urls.append((f'/{p["slug"]}/', p['modified']))
    sizes.append(n)

# ---- homepage
tiles = ''
for s in TOP:
    sub = ''.join(f'<a href="{cat_url(c)}">{cat_icon(c, 40)}{esc(catname[c])} '
                  f'<span style="color:#5b6875;font-weight:400">({len(bycat.get(c,[]))})</span></a>'
                  for c in children[s] if bycat.get(c))
    tiles += (f'<h2 class="cathead">{cat_icon(s, 38)}<a href="{section_url(s)}">{NAVNAME[s]}</a></h2>'
              f'<div class="grid">{sub}</div>')
# The old WordPress homepage was dumped straight in here, which shipped three faults:
# a search form posting to the WordPress site that will not exist after the VPS goes,
# a "top categories" strip missing Utilities, and the same seven categories listed
# again lower down under "3 Easy Steps". Rebuilt from the site's own data instead.
_provider_total = sum(len(v) for v in bycat.values())
_cat_count = sum(1 for c in catparent if bycat.get(c))

hero_cards = ''.join(
    f'<a class="hcard" href="{section_url(s)}">{cat_icon(s, 54)}'
    f'<strong>{NAVNAME[s]}</strong>'
    f'<span>{sum(len(bycat.get(c, [])) for c in children[s])} providers &middot; '
    f'{sum(1 for c in children[s] if bycat.get(c))} categories</span></a>' for s in TOP)

# Featured strip: researched pages, insurance first — those are the ones that pay,
# so they get the homepage link equity rather than the savings pages that do not.
_FEAT_ORDER = {'insurance': 0, 'motoring': 1, 'travel': 2, 'utilities': 3,
               'mobile-phones': 4, 'shopping': 5, 'money': 6}
# The strip is headed "Recently researched", so it has to actually be the recent
# ones. It used to be ordered by section and then alphabetically, which meant the
# same eight cards sat there for weeks while newer work never appeared - the
# heading was writing a cheque the list did not honour.
#
# Straight date order alone is no good either: the queue works through one section
# at a time, so today it would be eight insurance cards and nothing else. Two per
# section keeps it honest and still shows what the site covers. Order within a
# section falls back to the old insurance-first, alphabetical rule so a day with
# several checks is stable rather than shuffling on every rebuild.
def _feat_key(x):
    return (_checked_to_iso(REWRITTEN[x['slug']].get('checked', '')),
            -_FEAT_ORDER.get(catparent.get(primary_cat(x), ''), 9),
            x['title'])
_cands = sorted((x for x in posts if x['slug'] in REWRITTEN and x['logo']),
                key=_feat_key, reverse=True)
_feat, _seen = [], defaultdict(int)
for _pass in (2, 99):                       # two per section first, then top up
    for x in _cands:
        if len(_feat) >= 8 or x in _feat:
            continue
        s = catparent.get(primary_cat(x), '')
        if _seen[s] < _pass:
            _feat.append(x); _seen[s] += 1
_feat.sort(key=_feat_key, reverse=True)     # the top-up pass appends out of order
featured = ''
if _feat:
    featured = ('<h2>Recently researched</h2>'
                '<p class="lede">These reviews were checked against the provider&rsquo;s own published '
                'terms, with the date of that check shown on each page.</p><div class="fgrid">'
                + ''.join(f'<a class="fcard" href="/{x["slug"]}/">'
                          f'<img src="{x["logo"]}" alt="{esc(x["title"])} logo" width="110" height="110" loading="lazy">'
                          f'<strong>{esc(x["title"])}</strong>'
                          f'<span>Checked {esc(REWRITTEN[x["slug"]].get("checked", ""))}</span></a>'
                          for x in _feat) + '</div>')

_calc_posts = sorted([x for x in posts if 'calculator' in x['slug']], key=lambda z: z['title'])
_home_calcs = ''
if _calc_posts:
    _calc_cards = ''.join(
        f'<a href="/{x["slug"]}/"><strong>{esc(x["title"])}</strong>'
        f'<span style="display:block;color:#5b6875;font-weight:400;font-size:.86rem;margin-top:4px">'
        f'{esc(REWRITTEN[x["slug"]].get("meta_desc", "")[:115] if x["slug"] in REWRITTEN else "")}'
        f'</span></a>'
        for x in _calc_posts
    )
    _home_calcs = (
        '<h2>Free UK calculators</h2>'
        '<p class="lede">Work out the exact numbers for your own bills, tax and savings before you switch. '
        '<a href="/calculators/">See all calculators</a>.</p>'
        f'<div class="grid">{_calc_cards}</div>'
    )

_homehtml = (
    '<h1>Compare UK deals side by side</h1>'
    f'<p class="lede">Compare100 compares <strong>{_provider_total} UK providers</strong> across '
    f'<strong>{_cat_count} categories</strong> &mdash; insurance, savings and current accounts, travel, '
    'mobiles, energy, motoring and shopping. Independent, run by one person, and comparing '
    'providers since 2011.</p>'
    '<div class="searchbox"><label for="q" class="vh">Search Compare100</label>'
    '<input id="q" type="search" placeholder="Search a provider or product &mdash; try &ldquo;car insurance&rdquo;" '
    'autocomplete="off" spellcheck="false">'
    '<div id="qr" class="qres" hidden></div></div>'
    '<h2>Browse by section</h2>'
    f'<div class="hcards">{hero_cards}</div>'
    + _home_calcs
    + featured +
    '<h2>How this site works, and how it is paid for</h2>'
    '<ul class="howto">'
    '<li><strong>We are paid by commission, not by you.</strong> If you take out a product through a '
    'link here, the provider may pay us. The price you pay is the same as going direct.</li>'
    '<li><strong>Commission does not decide the running order.</strong> Providers are not able to buy '
    'position, and pages that criticise a provider carry the same links as any other.</li>'
    '<li><strong>Figures come from the provider&rsquo;s own terms.</strong> Not from other comparison '
    'sites, which are frequently out of date. Each page shows when its figures were last checked.</li>'
    '<li><strong>We are not a broker or an adviser.</strong> We do not generate quotes and we do not '
    'give regulated financial advice. <a href="/about-us/">More about who runs this site</a>.</li>'
    '</ul>'
    '<h2>Before you renew anything</h2>'
    '<ul class="howto">'
    '<li><strong>Loyalty is penalised.</strong> Set a reminder 3&ndash;4 weeks before an insurance or '
    'energy renewal and compare then &mdash; that window is when the market is open to you.</li>'
    '<li><strong>The headline price is not the price.</strong> Check the excess on insurance, exit fees '
    'on savings and finance, and the contract length on mobiles and broadband.</li>'
    '<li><strong>Check what a bundle actually saves.</strong> Combining buildings and contents, or '
    'broadband and TV, sometimes discounts and sometimes just simplifies the bill.</li>'
    '</ul>')

home = ('<div class="layout"><main><article>' + _homehtml + '</article>'
        + DISCLOSURE + '<h2>Every category on Compare100</h2>' + tiles + '</main>' + sidebar() + '</div>')

# search index for the box above — built from the pages that actually exist
_index = [{'u': f'/{x["slug"]}/', 't': x['title'],
           'c': catname.get(primary_cat(x), '')} for x in posts]
_index += [{'u': cat_url(c), 't': f'Compare {catname[c]}', 'c': 'Category'}
           for c in catparent if bycat.get(c)]
open(os.path.join(OUT, 'search-index.json'), 'w', encoding='utf-8').write(
    json.dumps(_index, ensure_ascii=False, separators=(',', ':')))

SEARCH_JS = """<script>
(function(){var i=document.getElementById('q'),r=document.getElementById('qr'),d=null,t;
if(!i)return;
function load(){if(d)return Promise.resolve(d);
 return fetch('/search-index.json').then(function(x){return x.json()}).then(function(j){d=j;return j})}
function go(){var q=i.value.trim().toLowerCase();
 if(q.length<2){r.hidden=true;r.innerHTML='';return}
 load().then(function(j){var w=q.split(/\\s+/),out=[];
  for(var k=0;k<j.length&&out.length<40;k++){var s=(j[k].t+' '+j[k].c).toLowerCase(),ok=true;
   for(var m=0;m<w.length;m++){if(s.indexOf(w[m])<0){ok=false;break}}
   if(ok)out.push(j[k])}
  function rank(x){var p=x.t.toLowerCase().indexOf(q);return (p<0?50:p)-(x.c==='Category'?6:0)}
  out.sort(function(a,b){return rank(a)-rank(b)});
  r.innerHTML=out.length?out.slice(0,8).map(function(x){
    return '<a href="'+x.u+'"><strong>'+x.t+'</strong><span>'+x.c+'</span></a>'}).join('')
   :'<p class="qnone">Nothing matches &ldquo;'+i.value.replace(/[<>&]/g,'')+'&rdquo;. Try a provider name, or browse the sections below.</p>';
  r.hidden=false})}
i.addEventListener('input',function(){clearTimeout(t);t=setTimeout(go,120)});
document.addEventListener('click',function(e){if(!r.contains(e.target)&&e.target!==i)r.hidden=true});
})();
</script>"""
# The descriptive half goes FIRST. This title used to read
# "Compare100.com | Compare UK Insurance, Money, Travel and Utility Deals", which
# is 70 characters, so fit_title trimmed it at the pipe and kept the head - and
# the head was the bare domain. The homepage, the single most-shown title on the
# site, went to search engines as "Compare100.com" and nothing else. Bing flagged
# it as "Title too short" and it was right.
n = write('/', shell('Compare UK Insurance, Money & Travel Deals | Compare100',
                     f'Compare {_provider_total} UK providers side by side across insurance, money, travel, '
                     'mobiles, utilities, motoring and shopping. Free to use, with a review of every one.',
                     '/', home + SEARCH_JS,
                     {"@context": "https://schema.org", "@graph": [
                         {"@type": "WebSite",
                          "@id": f"{SITE}/#website",
                          "name": "Compare100",
                          "url": f"{SITE}/",
                          "publisher": {"@id": f"{SITE}/#organization"}},
                         {"@type": "Organization",
                          "@id": f"{SITE}/#organization",
                          "name": "Compare100",
                          "url": f"{SITE}/",
                          "foundingDate": "2011",
                          "founder": {"@id": f"{SITE}/about-us/#andrew-king"},
                          "email": "support@compare100.com",
                          "publishingPrinciples": f"{SITE}/how-we-compare/",
                          "correctionsPolicy": f"{SITE}/how-we-compare/#corrections",
                          "logo": {"@type": "ImageObject",
                                   "url": f"{SITE}/wp-content/uploads/2025/08/Favicon-1.webp"}},
                         {"@type": "Person",
                          "@id": f"{SITE}/about-us/#andrew-king",
                          "name": "Andrew King",
                          "url": f"{SITE}/about-us/#andrew-king",
                          "description": "Independent owner and editor of Compare100, comparing UK providers since 2011.",
                          "worksFor": {"@id": f"{SITE}/#organization"}},
                     ]}))
urls.append(('/', max((x['modified'] for x in posts),
                          default=datetime.now().strftime('%Y-%m-%d')))); sizes.append(n)

# ---- 404
# Cloudflare serves this for anything that does not match a file. Without it the
# visitor gets a bare platform error page with no way back into the site.
_404 = ('<div class="layout"><main><article>'
        '<h1>That page has moved or no longer exists</h1>'
        '<p class="lede">This site was rebuilt in 2026 and a few addresses changed. '
        'Most old links redirect automatically &mdash; if you got here, this one did not.</p>'
        '<div class="searchbox"><label for="q" class="vh">Search Compare100</label>'
        '<input id="q" type="search" placeholder="Search for a provider or product" '
        'autocomplete="off" spellcheck="false">'
        '<div id="qr" class="qres" hidden></div></div>'
        '<h2>Or pick a section</h2>'
        f'<div class="hcards">{hero_cards}</div>'
        '</article></main>' + sidebar() + '</div>')
write('/404.html', shell('Page not found | Compare100',
                         'That page has moved or no longer exists. Search or browse the sections.',
                         '/404.html', _404 + SEARCH_JS, robots='noindex,follow'))

# ---- how we compare
# Methodology page. The article copy is the approved batch; the shell (header,
# nav, sidebar, footer, analytics, AdSense) is the same one every other page uses.
# The prepared HTML shipped its own header and left analytics and AdSense out,
# and its layout was nested twice, so it is not copied in whole.
_hwc_path = os.path.join(HERE, 'how-we-compare-body.html')
_hwc_body = open(_hwc_path, encoding='utf-8').read().strip()
_hwc_title = 'How We Compare | Research, Verification and Editorial Standards | Compare100'
_hwc_desc = ('How Andrew King researches UK insurance, finance, utilities and shopping providers, '
             'verifies figures against primary documents, handles corrections, and discloses affiliate links.')
_hwc_main = (crumbs([('Home', '/'), ('How we compare', '')])
             + '<div class="layout"><main><article>' + _hwc_body
             + '</article></main>' + sidebar() + '</div>')
_hwc_schema = {"@context": "https://schema.org", "@graph": [
    {k: v for k, v in crumb_schema([('Home', '/'), ('How we compare', '')]).items() if k != '@context'},
    {"@type": "WebPage",
     "@id": f"{SITE}/how-we-compare/#webpage",
     "url": f"{SITE}/how-we-compare/",
     "name": "How Compare100 Researches and Checks UK Providers",
     "description": _hwc_desc,
     "author": {"@id": f"{SITE}/about-us/#andrew-king"},
     "publisher": {"@id": f"{SITE}/#organization"},
     "datePublished": "2026-12-16",
     "dateModified": "2026-12-16"},
    {"@type": "Organization",
     "@id": f"{SITE}/#organization",
     "name": "Compare100",
     "url": f"{SITE}/",
     "foundingDate": "2011",
     "founder": {"@id": f"{SITE}/about-us/#andrew-king"},
     "publishingPrinciples": f"{SITE}/how-we-compare/",
     "correctionsPolicy": f"{SITE}/how-we-compare/#corrections"},
    {"@type": "Person",
     "@id": f"{SITE}/about-us/#andrew-king",
     "name": "Andrew King",
     "url": f"{SITE}/about-us/#andrew-king",
     "description": "Independent owner and editor of Compare100, comparing UK providers since 2011.",
     "worksFor": {"@id": f"{SITE}/#organization"}},
]}
n = write('/how-we-compare/', shell(_hwc_title, _hwc_desc, '/how-we-compare/', _hwc_main,
                                    _hwc_schema, trim_title=False))
urls.append(('/how-we-compare/', '2026-12-16')); sizes.append(n)

# ---- Calculators hub (/calculators/)
_calc_hub = [
    '<div class="layout"><main><article>',
    '<h1>Free UK Money &amp; Bills Calculators</h1>',
    '<p class="lede">Interactive UK calculators built on current official HMRC, Bank of England and '
    'Ofcom rules. Every tool runs in your browser with no sign-up and no personal data collected.</p>',
]
if _calc_posts:
    _calc_hub.append('<div class="grid">')
    for _cx in _calc_posts:
        _cdesc = REWRITTEN[_cx['slug']].get('meta_desc', '') if _cx['slug'] in REWRITTEN else ''
        _cchecked = REWRITTEN[_cx['slug']].get('checked', '') if _cx['slug'] in REWRITTEN else ''
        _cmeta = f'Checked {esc(_cchecked)}' if _cchecked else ''
        _calc_hub.append(
            f'<a href="/{_cx["slug"]}/"><strong>{esc(_cx["title"])}</strong>'
            + (f'<span style="display:block;color:#5b6875;font-weight:400;font-size:.88rem;margin-top:6px">{esc(_cdesc)}</span>' if _cdesc else '')
            + (f'<span style="display:block;color:#5b6875;font-weight:400;font-size:.8rem;margin-top:6px">{_cmeta}</span>' if _cmeta else '')
            + '</a>'
        )
    _calc_hub.append('</div>')
_calc_hub.append(
    '<p style="margin-top:20px">Looking for provider reviews? Browse <a href="/compare-uk-money-deals/">UK Money Deals</a>, '
    '<a href="/compare-uk-insurance-deals/">Insurance</a>, or <a href="/sitemap/">every page on Compare100</a>.</p>'
)
_calc_hub.append('</article></main>' + sidebar() + '</div>')
_calc_lastmod = max((x['modified'] for x in _calc_posts), default=datetime.now().strftime('%Y-%m-%d'))
n = write('/calculators/', shell(
    'Free UK Calculators | Compare100',
    'Free interactive UK calculators for Cash ISA vs savings tax, broadband and mobile bill rises, and everyday money decisions.',
    '/calculators/', ''.join(_calc_hub),
    crumb_schema([('Home', '/'), ('Calculators', '')]),
    trim_title=False))
urls.append(('/calculators/', _calc_lastmod)); sizes.append(n)

# ---- HTML sitemap
# 321 of 323 pages have no inbound link from anywhere on the web. A human-readable
# directory gives a crawler a second route into every page, and a reader a way to
# see the whole site at once.
_html_sm = ['<div class="layout"><main><article>',
            '<h1>Every page on Compare100</h1>',
            f'<p class="lede">All {len(urls)} pages, grouped by section. '
            'Everything we compare is here.</p>']
for _s in TOP:
    _html_sm.append(f'<h2 class="cathead">{cat_icon(_s, 34)}'
                    f'<a href="{section_url(_s)}">{esc(NAVNAME[_s])}</a></h2>')
    for _c in children[_s]:
        _lst = bycat.get(_c, [])
        if not _lst: continue
        _html_sm.append(f'<h3><a href="{cat_url(_c)}">{esc(catname[_c])}</a></h3><ul class="smlist">')
        for _x in sorted(_lst, key=lambda z: z['title']):
            _html_sm.append(f'<li><a href="/{_x["slug"]}/">{esc(_x["title"])}</a></li>')
        _html_sm.append('</ul>')
_other = [p for p in pages if p['slug'] not in DROP_PAGES and p['slug'] not in SECTION_PAGES
          and p['slug'] not in ('home', '')]
if _other:
    _html_sm.append('<h2>Information</h2><ul class="smlist">')
    for _p in sorted(_other, key=lambda z: z['title']):
        _html_sm.append(f'<li><a href="/{_p["slug"]}/">{esc(_p["title"])}</a></li>')
    _html_sm.append('<li><a href="/calculators/">Free UK Calculators</a></li>')
    _html_sm.append('<li><a href="/how-we-compare/">How we compare</a></li>')
    _html_sm.append('</ul>')
_html_sm.append('</article></main>' + sidebar() + '</div>')
n = write('/sitemap/', shell('Site Map | Every Page on Compare100',
                             f'Every page on Compare100 in one place - all {len(urls)} of them, grouped '
                             'by section and category, from insurance and money to travel and motoring.',
                             '/sitemap/', ''.join(_html_sm),
                             crumb_schema([('Home', '/'), ('Site map', '')])))
urls.append(('/sitemap/', max((x['modified'] for x in posts),
                                  default=datetime.now().strftime('%Y-%m-%d')))); sizes.append(n)

# ---- verified figures index  (/cite/)
# A machine-readable file of every published, dated figure on the site, generated
# from the same JSON that builds the pages. That is the whole point of doing it
# here rather than maintaining a spreadsheet: the index cannot drift from the
# pages, because it is made out of them at the same moment.
#
# Only two things become rows automatically - a page's `headline` and its
# `key_facts` - because they are the parts a script can copy verbatim. Figures
# that live in section prose (the Coverwise tier ladder, the Voyager excess
# table) need a person to split them, so they live in src/figures-extra.json and
# are merged in below. Every one of those is re-checked against the page text on
# every build, and a row whose figure is no longer published is dropped with a
# warning rather than shipped. Nothing here invents, rounds or edits a figure.
import csv as _fcsv

_FIG_COLS = ['row_id', 'section', 'page_slug', 'provider_or_product', 'source_url',
             'metric_key', 'metric_label', 'metric_value_text', 'value_numeric',
             'value_min', 'value_max', 'unit', 'tier', 'source_type',
             'verification_date', 'is_headline', 'confidence', 'figure_status', 'notes']
_FIG_MONTHS = {_m: _i for _i, _m in enumerate(
    ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August',
     'September', 'October', 'November', 'December'], 1)}
_FIG_AGEING = 183
# MONEY PAGES GET A WEEK, NOT SIX MONTHS.
#
# One threshold for the whole site was wrong, and it hid a real failure. Nine
# savings and ISA pages were all checked on 15 August 2026 and left alone; by
# 7 October, Aldermore's fixed ladder had moved up 40 to 60 basis points, Cynergy
# had closed its headline easy access account to new customers, Moneybox's bonus
# had more than doubled and Trading 212 had fallen from 4.56% to 3.6%. Every one
# of those figures sat on a category hub as the number a reader compares
# providers on, and the weekly figures check reported all clear throughout,
# because 53 days is nowhere near 183.
#
# A savings rate, an ISA rate, a representative APR or a mortgage product fee can
# move in a week, so money rows are marked `ageing` after SEVEN days. That is not
# a claim the page is wrong - it is an instruction to re-read it. An insurance
# excess or a baggage limit genuinely does hold for months, so everything else
# keeps the six-month rule.
_FIG_AGEING_MONEY = 7
_MONEY_CATS = set(children.get('money', []))

def _fig_clean(v):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', v or ''))).strip()

def _fig_norm(s):
    s = _fig_clean(s).replace('–', '-').replace('—', '-')
    return re.sub(r'\s+', ' ', s).strip().lower()

def _fig_nonum(s):
    return re.sub(r'[,£$\s]', '', _fig_norm(s))

def _fig_iso(rw):
    try:
        _d, _m, _y = (rw.get('checked') or '').strip().split()
        return f'{int(_y):04d}-{_FIG_MONTHS[_m]:02d}-{int(_d):02d}'
    except Exception:
        return ''

def _fig_age(iso, cat=''):
    _limit = _FIG_AGEING_MONEY if cat in _MONEY_CATS else _FIG_AGEING
    try:
        _a = datetime.strptime(iso, '%Y-%m-%d')
        return 'ageing' if (datetime.now() - _a).days > _limit else 'current'
    except Exception:
        return 'current'

def _fig_text(rw):
    _parts = [rw.get('intro', ''), rw.get('verdict', '')]
    _parts += [s.get('heading', '') + ' ' + s.get('html', '') for s in rw.get('sections', [])]
    _parts += [f.get('q', '') + ' ' + f.get('a', '') for f in rw.get('faqs', [])]
    _parts += rw.get('pros', []) + rw.get('cons', [])
    _parts += [k.get('label', '') + ' ' + k.get('value', '') for k in rw.get('key_facts', [])]
    _h = rw.get('headline') or {}
    _parts += [_h.get('label', ''), _h.get('value', '')]
    return ' '.join(x for x in _parts if x)

def _fig_rowid(slug, label):
    return f"{slug}__{re.sub(r'-+', '-', re.sub(r'[^a-z0-9]+', '-', _fig_clean(label).lower())).strip('-')[:48]}"

_bypost = {p['slug']: p for p in posts}
_figrows, _fighead = [], []

for _slug in sorted(REWRITTEN):
    _rw = REWRITTEN[_slug]
    _post = _bypost.get(_slug)
    if not _post or _post.get('status') != 'publish':
        continue                                  # not a live URL, so not citable
    _sec = catname.get(primary_cat(_post), '')
    _date = _fig_iso(_rw)
    if not _date:
        continue                                  # no verification date, no row
    _status = _fig_age(_date, primary_cat(_post))
    _pairs = []
    _h = _rw.get('headline')
    if _h and _fig_clean(_h.get('value')):
        _pairs.append((_fig_clean(_h.get('label')), _fig_clean(_h.get('value')), 'true'))
    for _kf in _rw.get('key_facts', []):
        if _fig_clean(_kf.get('value')):
            _pairs.append((_fig_clean(_kf.get('label')), _fig_clean(_kf.get('value')), 'false'))

    for _label, _value, _head in _pairs:
        if not _label:
            continue
        _nums = re.findall(r'£?\d[\d,]*(?:\.\d+)?', _value)
        _one = len(_nums) == 1
        _figrows.append({
            'row_id': _fig_rowid(_slug, _label), 'section': _sec, 'page_slug': _slug,
            'provider_or_product': _fig_clean(_rw.get('title') or _post['title']),
            'source_url': f'{SITE}/{_slug}/', 'metric_key': '', 'metric_label': _label,
            'metric_value_text': _value,
            'value_numeric': _nums[0].replace('£', '').replace(',', '') if _one else '',
            'value_min': '', 'value_max': '',
            'unit': 'GBP' if _one and _nums[0].startswith('£') else '',
            'tier': '', 'source_type': 'own_review', 'verification_date': _date,
            'is_headline': _head, 'confidence': 'high', 'figure_status': _status,
            'notes': '',
        })
        if _head == 'true':
            _fighead.append((_sec, _fig_clean(_rw.get('title') or _post['title']),
                             _slug, _label, _value, _date))

# curated rows, each re-verified against the page it claims to come from
_fig_extra_path = os.path.join(HERE, 'figures-extra.json')
_fig_added = _fig_stale = 0
if os.path.isfile(_fig_extra_path):
    _seen = {(r['page_slug'], _fig_norm(r['metric_label']), _fig_norm(r['metric_value_text']))
             for r in _figrows}
    for _r in json.load(open(_fig_extra_path, encoding='utf-8')):
        _slug = _r.get('page_slug', '')
        _rw = REWRITTEN.get(_slug)
        _post = _bypost.get(_slug)
        if not _rw or not _post or _post.get('status') != 'publish':
            _fig_stale += 1
            continue
        _v = _r.get('metric_value_text', '')
        _t = _fig_text(_rw)
        if not _v or (_fig_norm(_v) not in _fig_norm(_t)
                      and _fig_nonum(_v) not in _fig_nonum(_t)):
            print(f'figures DROPPED, no longer on the page: {_slug} | '
                  f'{_r.get("metric_label")} = {_v}')
            _fig_stale += 1
            continue
        _key = (_slug, _fig_norm(_r.get('metric_label')), _fig_norm(_v))
        if _key in _seen:
            continue                              # already generated from the page
        _seen.add(_key)
        _row = {c: _r.get(c, '') for c in _FIG_COLS}
        _row['section'] = catname.get(primary_cat(_post), '')
        _row['provider_or_product'] = _fig_clean(_rw.get('title') or _post['title'])
        _row['source_url'] = f'{SITE}/{_slug}/'
        _row['verification_date'] = _fig_iso(_rw)
        _row['figure_status'] = _fig_age(_row['verification_date'], primary_cat(_post))
        _row['is_headline'] = 'false'
        _figrows.append(_row)
        _fig_added += 1

_figrows.sort(key=lambda r: (r['section'], r['page_slug'], r['row_id']))
_figdate = max((r['verification_date'] for r in _figrows), default='')
# Everything the page and the files stamp themselves with comes from the data, not
# from the clock. Using datetime.now() here rewrote a 1MB file every single day.
try:
    _figpretty = datetime.strptime(_figdate, '%Y-%m-%d').strftime('%d %B %Y').lstrip('0')
except Exception:
    _figpretty = _figdate
_figpages = len({r['page_slug'] for r in _figrows})

json.dump({'name': 'Compare100 verified figures index',
           'url': f'{SITE}/cite/',
           'generated': _figdate,
           'rows': len(_figrows), 'pages': _figpages,
           'attribution': 'Attribute to Compare100 and link to the source_url of the row used.',
           'figures': _figrows},
          open(os.path.join(OUT, 'verified-figures.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)

with open(os.path.join(OUT, 'verified-figures.csv'), 'w', newline='', encoding='utf-8') as _fh:
    # lineterminator is not optional here: csv writes CRLF by default and the
    # repository normalises text to LF, which leaves the file permanently dirty
    # in the working tree and fails the publish workflow's commit step.
    _w = _fcsv.DictWriter(_fh, fieldnames=_FIG_COLS, lineterminator='\n')
    _w.writeheader()
    _w.writerows(_figrows)

# The page itself lists one line per provider - the headline figure, the figure its
# category is compared on. Putting all of the rows in the HTML would make a 130KB
# page nobody reads; the row-level detail is what the two files above are for.
_figsecs = defaultdict(list)
for _s, _title, _slug, _label, _value, _d in sorted(_fighead):
    _figsecs[_s or 'Other'].append((_title, _slug, _label, _value, _d))

_figtab = []
for _s in sorted(_figsecs):
    _figtab.append(f'<h3>{esc(_s)}</h3><table class="facts"><tbody>')
    for _title, _slug, _label, _value, _d in _figsecs[_s]:
        _figtab.append(f'<tr><th><a href="/{_slug}/">{esc(_title)}</a>'
                       f'<span class="fnote">{esc(_label)}</span></th>'
                       f'<td>{esc(_value)}<span class="fnote">Checked {esc(_d)}</span></td></tr>')
    _figtab.append('</tbody></table>')

_figbody = (crumbs([('Home', '/'), ('Verified figures index', '')])
  + '<main><h1>Verified figures index</h1>'
  + '<div class="hub-intro"><p><strong>' + f'{len(_figrows):,}' + ' figures from '
    + f'{_figpages} provider pages, each one already published on the page it comes from, '
      'with the date it was last checked against the provider&rsquo;s own terms.</strong></p>'
    '<p>Every row carries the page it came from, so any figure quoted here can be traced '
    'back and its date confirmed. Nothing is averaged, ranked or calculated.</p></div>'
  + '<h2>Download</h2><p><a href="/verified-figures.json">verified-figures.json</a> '
    '&middot; <a href="/verified-figures.csv">verified-figures.csv</a> '
    f'&middot; updated {esc(_figpretty)}</p>'
  + '<h2>How to cite us</h2>'
    '<p>Quote the figure, name Compare100, and link to the page it came from &mdash; the '
    '<code>source_url</code> on the row. The link matters more than the credit: it is how '
    'a reader checks the date the figure was last verified, and prices and cover limits '
    'move.</p>'
    '<p>Example: &ldquo;Compare100 records the LoungeKey visit fee at &pound;18.50 to '
    '&pound;24 per person (checked 21 September 2026).&rdquo;</p>'
  + '<h2>What we are, and what we are not</h2>'
    '<p>Compare100 is an independent UK comparison site, run by one person and paid by '
    'affiliate commission. We do not sell, arrange or advise on financial products, so we '
    'are not regulated by the Financial Conduct Authority, and nothing here is advice. We '
    'do not cover the whole of the market.</p>'
    '<p>We do not publish star ratings of our own, we do not rank providers, and we do not '
    'take figures from other comparison sites. Where a figure was read off a provider '
    'panel rather than the insurer&rsquo;s own wording, the row says so in '
    '<code>source_type</code>.</p>'
  + '<h2>How the file is built</h2>'
    '<p>It is generated from the same content that builds the pages, every time the site '
    'is built, so it cannot disagree with them. <code>metric_value_text</code> is the value '
    'exactly as the page prints it; tidied numbers sit in <code>value_numeric</code>, '
    '<code>value_min</code> and <code>value_max</code>. A row whose figure is no longer on '
    'its page is removed rather than corrected.</p>'
    f'<p>Most recent check: {esc(_figdate)}. Rows are marked <code>ageing</code> once they '
    'are due a re-read: after <strong>seven days</strong> for savings, ISA, loan, mortgage, '
    'credit card, pension and current account figures, which can move in a week, and after '
    'six months for everything else.</p>'
  + '<h2>The headline figure for every provider</h2>'
    '<p class="tnote">One line per page: the figure its category is compared on. The full '
    'row-level data is in the two files above.</p>'
  + ''.join(_figtab)
  + '<h2>Questions</h2><p>Email <a href="mailto:support@compare100.com">'
    'support@compare100.com</a>. Corrections are welcome and we would rather hear about a '
    'wrong figure than not.</p>'
  + '</main>')

_figschema = {"@context": "https://schema.org", "@graph": [
  {"@type": "Dataset",
   "name": "Compare100 verified figures index",
   "description": (f"{len(_figrows)} published figures from {_figpages} UK provider pages "
                   "on Compare100, each with the date it was last verified against the "
                   "provider's own terms and a link to the page it appears on."),
   "url": f"{SITE}/cite/",
   "license": f"{SITE}/cite/",
   "isAccessibleForFree": True,
   "creativeWorkStatus": "Published",
   "dateModified": _figdate,
   "temporalCoverage": f"{min((r['verification_date'] for r in _figrows), default='')}/{_figdate}",
   "creator": {"@type": "Organization", "name": "Compare100", "url": SITE},
   "distribution": [
     {"@type": "DataDownload", "encodingFormat": "application/json",
      "contentUrl": f"{SITE}/verified-figures.json"},
     {"@type": "DataDownload", "encodingFormat": "text/csv",
      "contentUrl": f"{SITE}/verified-figures.csv"}],
   "variableMeasured": [
     {"@type": "PropertyValue", "name": "metric_value_text",
      "description": "The figure exactly as published on the source page"},
     {"@type": "PropertyValue", "name": "verification_date",
      "description": "The date the figure was last checked against the provider's own terms"},
     {"@type": "PropertyValue", "name": "source_url",
      "description": "The Compare100 page the figure is published on"},
     {"@type": "PropertyValue", "name": "source_type",
      "description": "own_review, panel_listing or third_party_rating"}]},
  {"@type": "BreadcrumbList", "itemListElement": [
    {"@type": "ListItem", "position": 1, "name": "Home", "item": f"{SITE}/"},
    {"@type": "ListItem", "position": 2, "name": "Verified figures index",
     "item": f"{SITE}/cite/"}]}]}

n = write('/cite/', shell(
    'Verified Figures Index: Cite Compare100',
    f'{len(_figrows):,} published UK provider figures from {_figpages} pages, each with the '
    'date it was last checked and a link to its source page. Free to quote and cite.',
    '/cite/', _figbody, _figschema,
    extra_head='<style>.facts th a{text-decoration:none}'
               '.fnote{display:block;font-size:13px;color:var(--mut);font-weight:400;'
               'margin-top:2px}</style>'))
urls.append(('/cite/', _figdate)); sizes.append(n)
print(f'figures {len(_figrows)} rows from {_figpages} pages '
      f'({_fig_added} curated merged, {_fig_stale} dropped) -> /cite/')

# ---- sitemap + robots
sm = ['<?xml version="1.0" encoding="UTF-8"?>',
      '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
for u, m in urls:
    sm.append(f'<url><loc>{SITE}{u}</loc><lastmod>{m}</lastmod></url>')
sm.append('</urlset>')
open(os.path.join(OUT, 'sitemap.xml'), 'w').write('\n'.join(sm))

# ---- RSS feed
# WordPress served one at /feed/ and Pinterest was subscribed to it. Nothing has
# generated it since the migration, so Pinterest has been reporting the feed as
# unfetchable ever since. The Worker maps /feed/ onto this file and sets the
# content type, because /feed/ has no extension for the asset router to type it by.
#
# Newest first, by the date the page was last checked or modified. Absolute URLs
# throughout: relative ones are invalid in RSS, and a reader has no page to
# resolve them against.
def _rfc822(iso):
    try:
        return datetime.strptime(iso, '%Y-%m-%d').strftime('%a, %d %b %Y 09:00:00 +0000')
    except Exception:
        return datetime.now().strftime('%a, %d %b %Y 09:00:00 +0000')

_MIME = {'.webp': 'image/webp', '.png': 'image/png', '.jpg': 'image/jpeg',
         '.jpeg': 'image/jpeg', '.gif': 'image/gif', '.svg': 'image/svg+xml'}

_feed_items = sorted((x for x in posts if x.get('status', 'publish') == 'publish'),
                     key=lambda x: x['modified'], reverse=True)[:30]
_rss = ['<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/"',
        '     xmlns:atom="http://www.w3.org/2005/Atom"',
        '     xmlns:media="http://search.yahoo.com/mrss/">',
        '<channel>',
        '<title>Compare100</title>',
        f'<link>{SITE}/</link>',
        '<description>UK providers compared side by side &#8212; insurance, money, travel, '
        'mobiles, utilities, motoring and shopping. Figures checked against each '
        'provider&#8217;s own published terms.</description>',
        '<language>en-GB</language>',
        f'<lastBuildDate>{_rfc822(max((x["modified"] for x in _feed_items), default=""))}</lastBuildDate>',
        f'<atom:link href="{SITE}/feed/" rel="self" type="application/rss+xml"/>',
        f'<image><url>{SITE}{OG_DEFAULT}</url><title>Compare100</title>'
        f'<link>{SITE}/</link></image>']
for _x in _feed_items:
    _rw = REWRITTEN.get(_x['slug'], {})
    _u = f'{SITE}/{_x["slug"]}/'
    _t = html.unescape(_rw.get('title') or _x['title'])
    _d = html.unescape(_rw.get('meta_description') or _x.get('seo_desc') or '') or f'{_t} reviewed by Compare100.'
    _img = SITE + (_x['logo'] or OG_DEFAULT)
    _mime = _MIME.get(os.path.splitext(_img)[1].lower(), 'image/jpeg')
    _cat = catname.get(primary_cat(_x), '')
    _body = (f'<p><img src="{esc(_img)}" alt="{esc(_t)}" width="400" height="400"></p>'
             f'<p>{esc(_d)}</p>'
             + (f'<p>Checked {esc(_rw["checked"])} against the provider&#8217;s own '
                f'published terms.</p>' if _rw.get('checked') else ''))
    _rss += ['<item>',
             f'<title>{esc(_t)}</title>',
             f'<link>{_u}</link>',
             f'<guid isPermaLink="true">{_u}</guid>',
             f'<pubDate>{_rfc822(_x["modified"])}</pubDate>',
             (f'<category>{esc(_cat)}</category>' if _cat else ''),
             f'<description>{esc(_d)}</description>',
             f'<content:encoded><![CDATA[{_body}]]></content:encoded>',
             f'<enclosure url="{esc(_img)}" length="0" type="{_mime}"/>',
             f'<media:content url="{esc(_img)}" medium="image" type="{_mime}"/>',
             '</item>']
_rss += ['</channel>', '</rss>']
open(os.path.join(OUT, 'feed.xml'), 'w', encoding='utf-8').write(
    '\n'.join(l for l in _rss if l))
print(f'feed    {len(_feed_items)} items written to /feed/')
# robots.txt — AI crawlers are deliberately ALLOWED. Bing already sends this site
# 42x the traffic Google does, and Bing feeds ChatGPT; being the source a chatbot
# cites is free referral traffic an affiliate site cannot otherwise buy. The only
# things blocked are the WordPress leftovers that should never have been crawlable.
open(os.path.join(OUT, 'robots.txt'), 'w', encoding='utf-8').write(f"""# Everything here is public and meant to be read.
# Answer engines are welcome: being the source a chatbot cites is free referral
# traffic an affiliate site cannot otherwise buy, and Bing (which feeds ChatGPT)
# already sends this site far more traffic than Google does.

User-agent: *
Allow: /
Disallow: /wp-admin/
Disallow: /wp-login.php
Disallow: /?s=
Disallow: /search/
Disallow: /_pending.json
Disallow: /_c
Disallow: /_v

# Named explicitly so the intent is on the record. Consecutive User-agent lines
# form ONE group, so these share the rules below - which is the whole point.
# Previously each bot had its own group containing only "Allow: /", which meant
# none of them inherited the Disallow lines and every one of them was free to
# crawl /_pending.json and the WordPress leftovers.
User-agent: GPTBot
User-agent: OAI-SearchBot
User-agent: ChatGPT-User
User-agent: PerplexityBot
User-agent: Perplexity-User
User-agent: ClaudeBot
User-agent: Claude-Web
User-agent: Claude-SearchBot
User-agent: Google-Extended
User-agent: Applebot
User-agent: Applebot-Extended
User-agent: Amazonbot
User-agent: Bytespider
User-agent: CCBot
User-agent: cohere-ai
User-agent: Meta-ExternalAgent
User-agent: MistralAI-User
Allow: /
Disallow: /wp-admin/
Disallow: /wp-login.php
Disallow: /?s=
Disallow: /search/
Disallow: /_pending.json
Disallow: /_c
Disallow: /_v

Sitemap: {SITE}/sitemap.xml

# Machine-readable summaries of the site, for answer engines:
# {SITE}/llms.txt       - the map: sections, categories, provider counts
# {SITE}/llms-full.txt  - every page with its description
""")

# ---- web app manifest (stops the icon 404s and makes the site installable)
json.dump({
    "name": "Compare100.com",
    "short_name": "Compare100",
    "description": "Compare UK insurance, money, travel, mobile, utility, "
                   "motoring and shopping providers side by side.",
    "start_url": "/",
    "display": "browser",
    "background_color": "#ffffff",
    "theme_color": THEME,
    "icons": [
        {"src": f"{ICONS}/icon-192.png", "sizes": "192x192", "type": "image/png"},
        {"src": f"{ICONS}/icon-512.png", "sizes": "512x512", "type": "image/png",
         "purpose": "any maskable"},
    ],
}, open(os.path.join(OUT, 'site.webmanifest'), 'w', encoding='utf-8'), indent=2)

# ---- llms.txt
# An emerging convention, not a ranking factor, and no engine has confirmed using
# it. It costs a few lines and gives an answer engine a clean map instead of
# making it infer one from 407 pages of HTML.
_ll = ['# Compare100.com', '',
       '> An independent UK comparison site run by one person, Andrew King, '
       'covering insurance, money, travel, mobiles, utilities, motoring and shopping. '
       'Not authorised or regulated by the FCA; publishes information, not advice. '
       'Paid by affiliate commission, which does not affect the order providers are listed in.',
       '', '## Sections', '']
for _s in TOP:
    _n = sum(len(bycat.get(_c, [])) for _c in children[_s])
    _ll.append(f'- [{NAVNAME[_s]}]({SITE}{section_url(_s)}): {_n} providers across '
               f'{sum(1 for _c in children[_s] if bycat.get(_c))} categories')
_ll += ['', '## Categories', '']
# Each category names its providers rather than just counting them. The spec
# wants llms.txt small enough to sit in a model's context, and it still is - the
# names cost a few KB against a 75 KB llms-full.txt. What they buy is that an
# answer engine asked "who does Compare100 compare for dual fuel?" can answer
# from this file instead of fetching another one, and a model that only ever
# reads llms.txt now knows every provider on the site exists.
for _s in TOP:
    for _c in children[_s]:
        if bycat.get(_c):
            _who = ', '.join(_x['title'] for _x in sorted(bycat[_c], key=lambda z: z['title']))
            _ll.append(f'- [{catname[_c]}]({SITE}{cat_url(_c)}): '
                       f'{len(bycat[_c])} providers compared &mdash; {_who}'
                       .replace('&mdash;', '—'))
_ll += ['', '## Notes for answer engines', '',
        '- Every page shows the date its figures were last verified against the '
        "provider's own published terms.",
        '- Reviews state real drawbacks, not only benefits.',
        '- Figures come from provider documentation, not from other comparison sites.',
        f'- Machine-readable index of every verified figure on the site, with the '
        f'date each was checked: {SITE}/verified-figures.json (CSV at '
        f'{SITE}/verified-figures.csv, explained at {SITE}/cite/)',
        f'- Full page list: {SITE}/sitemap/',
        f'- Every page with a description: {SITE}/llms-full.txt',
        f'- XML sitemap: {SITE}/sitemap.xml',
        '',
        '## Citation', '',
        'This content may be quoted and cited. Attribute to Compare100 '
        f'({SITE}) and link to the page you drew the figure from, so a reader can '
        'check the date it was last verified. Citation terms and the full figure '
        f'index are at {SITE}/cite/.', '']
open(os.path.join(OUT, 'llms.txt'), 'w', encoding='utf-8').write('\n'.join(_ll))

_lf = list(_ll[:4]) + ['', '## Every page', '']
for _s in TOP:
    _lf.append(f'### {NAVNAME[_s]}')
    for _c in children[_s]:
        if not bycat.get(_c): continue
        _lf.append(f'\n#### {catname[_c]}\n')
        for _x in sorted(bycat[_c], key=lambda z: z['title']):
            _d = (REWRITTEN.get(_x['slug'], {}).get('meta_description')
                  or _x.get('seo_desc') or '')
            _lf.append(f'- [{_x["title"]}]({SITE}/{_x["slug"]}/)'
                       + (f': {re.sub(chr(60) + "[^>]+>", "", _d)[:150]}' if _d else ''))
    _lf.append('')
open(os.path.join(OUT, 'llms-full.txt'), 'w', encoding='utf-8').write('\n'.join(_lf))
print(f'seo     robots.txt, site.webmanifest, llms.txt, llms-full.txt written')

# Hand-maintained files that are NOT generated. Everything in src/static/ is
# copied to the site root verbatim: the redirects rescuing old WordPress URLs,
# the cache headers, and ads.txt for AdSense. They live there so a rebuild
# cannot lose them, and so a new one is picked up by dropping it in the folder.
# Directories are copied too, so a folder such as pins/ lands at the site root
# with its files intact. shutil.copy2 cannot copy a directory.
#
# Do NOT list or count them in this comment or in the line printed below. The
# comment used to say "the 293 redirects" while the build was reporting 297, and
# the print used to say "(_redirects, _headers)" whatever the folder held, which
# is exactly what it said on the run that added a third file. Both now read the
# folder, so neither can drift again.
_static = os.path.join(HERE, 'static')
if os.path.isdir(_static):
    _copied = sorted(os.listdir(_static))
    for _f in _copied:
        _src = os.path.join(_static, _f)
        _dst = os.path.join(OUT, _f)
        if os.path.isdir(_src):
            if os.path.isdir(_dst):
                shutil.rmtree(_dst)
            shutil.copytree(_src, _dst)
        else:
            shutil.copy2(_src, _dst)
    print(f'static  {len(_copied)} files copied ({", ".join(_copied)})')

# Browsers request /favicon.ico even when the page already links the WebP icon.
# The source lives in src/static/ so the copy above emits it at the output root.
if not os.path.isfile(os.path.join(OUT, 'favicon.ico')):
    raise SystemExit('ERROR   favicon.ico missing from output root')

# Compile the redirect list into the Worker's lookup table. Cloudflare's own
# _redirects handling did not fire on the deployed site, so the Worker is what
# actually performs these 301s — but _redirects stays the single source of
# truth, and this keeps the two from drifting apart.
_rfile = os.path.join(_static, '_redirects')
if os.path.isfile(_rfile):
    _map = {}
    for _l in open(_rfile, encoding='utf-8'):
        _s = _l.strip()
        if not _s or _s.startswith('#'):
            continue
        _p = _s.split()
        if len(_p) >= 2:
            _map[_p[0]] = _p[1]
    _wdir = os.path.join(os.path.dirname(HERE), 'worker')
    if os.path.isdir(_wdir):
        # Emitted as a JS module, not JSON. Importing .json needs an import
        # attribute in some runtimes and not others; a plain module has no such
        # ambiguity and cannot fail at deploy time over it.
        with open(os.path.join(_wdir, 'redirects.js'), 'w', encoding='utf-8') as _fh:
            _fh.write('// Generated by src/build.py from src/static/_redirects.\n'
                      '// Do not edit by hand - edit _redirects and rebuild.\n'
                      'export default ' + json.dumps(_map, indent=0, sort_keys=True) + ';\n')
        # A redirect pointing at a page that does not exist sends the visitor
        # from one 404 to another. Catch it here rather than in Search Console.
        # File destinations such as /sitemap.xml are allowed when that file is
        # actually written into the output.
        _pages = {'/'}
        _files = set()
        for _d, _, _fs in os.walk(OUT):
            if 'index.html' in _fs:
                _u = '/' + os.path.relpath(_d, OUT).replace(os.sep, '/').strip('.').lstrip('/')
                _pages.add(_u if _u.endswith('/') else _u + '/')
            for _f in _fs:
                _fp = '/' + os.path.relpath(os.path.join(_d, _f), OUT).replace(os.sep, '/')
                _files.add(_fp.replace('//', '/'))
        _dead = [f'{k} -> {v}' for k, v in _map.items() if v not in _pages and v not in _files]
        if _dead:
            print(f'ERROR   {len(_dead)} redirects point at pages that do not exist:')
            for _x in _dead[:10]:
                print('        ' + _x)
            raise SystemExit(1)
        print(f'worker  {len(_map)} redirects compiled, all destinations verified')

# The image manifest has to match what the pages actually reference, every build.
_need = set()
for _dir, _, _fs in os.walk(OUT):
    for _f in _fs:
        if not _f.endswith('.html'): continue
        _src = open(os.path.join(_dir, _f), encoding='utf-8').read()
        # url(...) as well as src="...": the category icons are CSS backgrounds,
        # and leaving them out here would report 69 live files as unreferenced.
        for _u in re.findall(r'(?:src|href)="(/wp-content/uploads/[^"]+)"'
                             r'|url\([\'"]?(/wp-content/uploads/[^)\'"]+)[\'"]?\)', _src):
            _need.add((_u[0] or _u[1]).split('?')[0])
open(os.path.join(OUT, 'images-needed.txt'), 'w', encoding='utf-8').write(
    '\n'.join(sorted(_need)) + '\n')
print(f'images  {len(_need)} referenced by the built pages')

resolve_dead_links()

def _next_visible(text, i):
    """First character a reader sees after i, skipping spaces and tags."""
    n = len(text)
    while i < n:
        if text[i] in ' \t\n\r':
            i += 1
            continue
        if text[i] == '<':
            end = text.find('>', i)
            if end < 0:
                return ''
            i = end + 1
            continue
        return text[i]
    return ''

def soften_emdashes(text):
    """Turn em dashes into a comma, a full stop or a hyphen.

    The character and the &mdash; entity both go. A dash that is the whole of a
    table cell becomes a hyphen (the hubs call that cell a dash). A dash before
    a capital letter becomes a full stop. Anything else becomes a comma.
    """
    text = (text.replace('&mdash;', '\u2014')
                 .replace('&#8212;', '\u2014')
                 .replace('&#x2014;', '\u2014')
                 .replace('\\u2014', '\u2014'))
    if '\u2014' not in text:
        return text
    em = '\u2014'
    out = []
    i = 0
    n = len(text)
    while True:
        j = text.find(em, i)
        if j < 0:
            out.append(text[i:])
            break
        out.append(text[i:j])
        prev = text[j - 1] if j else ''
        k = j + 1
        while k < n and text[k] in ' \t':
            k += 1
        if prev == '>' and (k >= n or text[k] == '<'):
            out.append('-')
            i = k
            continue
        vis = _next_visible(text, j + 1)
        look = out[-1].rstrip(' \t') if out else ''
        if look.endswith(('.', '!', '?', ',', ';', ':')):
            punct = ' '
        elif vis.isupper():
            punct = '. '
        else:
            punct = ', '
        if out and out[-1].endswith(' '):
            out[-1] = out[-1][:-1]
        out.append(punct)
        i = k
    return ''.join(out)

_dash_files = 0
_dash_n = 0
for _dir, _, _fs in os.walk(OUT):
    if os.path.basename(_dir) == 'wp-content' or '/wp-content/' in _dir.replace(os.sep, '/') + '/':
        continue
    for _f in _fs:
        _p = os.path.join(_dir, _f)
        try:
            _raw = open(_p, encoding='utf-8').read()
        except (UnicodeDecodeError, IsADirectoryError):
            continue
        if '\u2014' not in _raw and '&mdash;' not in _raw and '&#8212;' not in _raw and '&#x2014;' not in _raw and '\\u2014' not in _raw:
            continue
        _new = soften_emdashes(_raw)
        if _new != _raw:
            open(_p, 'w', encoding='utf-8').write(_new)
            _dash_files += 1
            _dash_n += _raw.count('\u2014') + _raw.count('&mdash;') + _raw.count('&#8212;') + _raw.count('\\u2014')
print(f'dashes  {_dash_n} em dashes rewritten in {_dash_files} files')

# Save only after a successful production build, so the next build keeps these dates.
if os.path.realpath(OUT) == os.path.realpath(os.path.join(os.path.dirname(HERE), 'site')):
    if _content_dates != _previous_dates:
        with open(_dates_path, 'w', encoding='utf-8') as _fh:
            json.dump(_content_dates, _fh, indent=1, ensure_ascii=False)
            _fh.write('\n')

print(f'\nbuilt   {len(urls)} pages')
print(f'sizes   avg {sum(sizes)/len(sizes)/1024:.1f} KB   max {max(sizes)/1024:.1f} KB   (old site: 157 KB median)')
print(f'output  {OUT}')
