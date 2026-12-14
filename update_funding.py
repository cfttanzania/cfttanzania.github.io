"""Collect current funding calls for NGOs (Tanzania, Africa and worldwide) into funding.json.
Runs daily on GitHub Actions. Source: fundsforNGOs RSS feeds."""
import json, re, html, datetime, urllib.request, xml.etree.ElementTree as ET

FEEDS = ['https://www2.fundsforngos.org/feed/?paged=%d' % p for p in range(1, 6)] + [
    'https://www2.fundsforngos.org/tag/tanzania/feed/',
    'https://www2.fundsforngos.org/category/environment-2/feed/',
    'https://www2.fundsforngos.org/category/women-2/feed/',
    'https://www2.fundsforngos.org/category/children/feed/',
    'https://www2.fundsforngos.org/category/agriculture/feed/',
]
TZ = ['tanzania', 'tanzanian', 'mwanza', 'dodoma', 'dar es salaam']
AFRICA = ['east africa', 'eastern africa', 'sub-saharan', 'africa', 'african', 'kenya', 'uganda', 'rwanda', 'burundi', 'eac ']
GLOBAL = ['global', 'worldwide', 'international', 'developing countries', 'low- and middle-income', 'low and middle income',
          'lmic', 'all countries', 'any country', 'eligible countries', 'odа-eligible', 'oda-eligible', 'global south']
TOPIC = ['environment', 'climate', 'biodiversity', 'forest', 'tree', 'agricultur', 'farm', 'food', 'women', 'girl', 'gender',
         'child', 'youth', 'conservation', 'nature', 'water', 'land', 'sustainab', 'community', 'livelihood', 'restoration']
SKIP_URL = ['/fellowships/', '/scholarship', '/events/']
SKIP_TITLE = ['fellowship', 'residency', 'scholarship', 'phd', 'artist', 'music', 'film', 'journalis', 'internship', 'conference']
MONTHS = {m: i for i, m in enumerate(['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], 1)}

def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (CFT Tanzania funding alerts; +https://cfttanzania.or.tz)'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()

def clean(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s or ''))).strip()

def deadline(text):
    t = text.lower()
    m = re.search(r'deadline[:\s]*([0-9]{1,2})[-\s/]([a-z]{3,9})[-\s/,]*([0-9]{2,4})', t)
    if m:
        d, mo, y = m.groups()
    else:
        m = re.search(r'deadline[:\s]*([a-z]{3,9})\s+([0-9]{1,2}),?\s+([0-9]{4})', t)
        if not m:
            return None
        mo, d, y = m.groups()
    mo = MONTHS.get(mo[:3])
    if not mo:
        return None
    y = int(y) + (2000 if int(y) < 100 else 0)
    try:
        return datetime.date(y, mo, int(d)).isoformat()
    except ValueError:
        return None

def has(text, words):
    return any(w in text for w in words)

def judge(title, desc, url):
    t, text = title.lower(), (title + ' ' + desc).lower()
    if has(url.lower(), SKIP_URL) or has(t, SKIP_TITLE):
        return None
    paren = re.search(r'\(([^)]+)\)\s*$', title)
    if paren and not has(paren.group(1).lower(), TZ + AFRICA + ['global', 'international', 'worldwide']):
        return None  # a call for one named non-African country
    if has(text, TZ):
        where = 'Tanzania'
    elif has(text, AFRICA):
        where = 'Africa'
    elif has(text, GLOBAL):
        where = 'Global'
    else:
        return None
    if where != 'Tanzania' and not has(text, TOPIC):
        return None
    return where

def main():
    try:
        old = json.load(open('funding.json'))['items']
    except Exception:
        old = []
    seen = {i['link']: i for i in old}
    today = datetime.date.today().isoformat()
    for feed in FEEDS:
        try:
            root = ET.fromstring(get(feed))
        except Exception as e:
            print('skip', feed, e)
            continue
        for it in root.iter('item'):
            title = clean(it.findtext('title'))
            link = (it.findtext('link') or '').strip()
            desc = clean(it.findtext('description'))
            if not title or not link or link in seen:
                continue
            where = judge(title, desc, link)
            if not where:
                continue
            seen[link] = {'title': title, 'link': link, 'where': where, 'deadline': deadline(desc),
                          'summary': desc[:260], 'added': today}
    keep = []
    for i in seen.values():
        if i.get('deadline') and i['deadline'] < today:
            continue  # closed
        age = (datetime.date.fromisoformat(today) - datetime.date.fromisoformat(i['added'])).days
        if not i.get('deadline') and age > 45:
            continue  # no deadline found: keep for 45 days
        keep.append(i)
    rank = {'Tanzania': 0, 'Africa': 1, 'Global': 2}
    keep.sort(key=lambda i: (i['added'], -rank[i['where']]), reverse=True)
    json.dump({'updated': datetime.datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC'), 'items': keep[:80]},
              open('funding.json', 'w'), ensure_ascii=False, indent=1)
    print(len(keep), 'open calls kept')

if __name__ == '__main__':
    main()
