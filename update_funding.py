"""Collect current funding calls for NGOs (Tanzania, Africa and worldwide) into funding.json.
Runs daily on GitHub Actions. Source: fundsforNGOs RSS feeds."""
import json, re, html, datetime, urllib.request, xml.etree.ElementTree as ET

# (feed address, region the feed itself guarantees or None)
TVG = 'https://www.terravivagrants.org'
FFN = 'https://www2.fundsforngos.org'
FEEDS = [(TVG + '/tag/tanzania/feed/', 'Tanzania'), (TVG + '/tag/east-africa/feed/', 'Africa'), (TVG + '/tag/africa/feed/', 'Africa')] + \
        [(TVG + '/feed/?paged=%d' % p, None) for p in range(1, 6)] + \
        [(FFN + '/feed/?paged=%d' % p, None) for p in range(1, 11)]
CALL_WORDS = ['call', 'apply', 'application', 'proposal', 'grant', 'fund', 'rfp', 'request for', 'open for', 'submit', 'award', 'competition', 'challenge', 'tender', 'expression of interest']
TZ = ['tanzania', 'tanzanian', 'mwanza', 'dodoma', 'dar es salaam']
AFRICA = ['east africa', 'eastern africa', 'sub-saharan', 'africa', 'african', 'kenya', 'uganda', 'rwanda', 'burundi', 'eac ']
GLOBAL = ['global', 'worldwide', 'international', 'developing countries', 'low- and middle-income', 'low and middle income',
          'lmic', 'all countries', 'any country', 'eligible countries', 'odа-eligible', 'oda-eligible', 'global south']
TOPIC = ['environment', 'climate', 'biodiversity', 'forest', 'tree', 'agricultur', 'farm', 'food', 'women', 'girl', 'gender',
         'child', 'youth', 'conservation', 'nature', 'water', 'land', 'sustainab', 'community', 'livelihood', 'restoration']
# fundsforNGOs now files every post, grants included, under /fellowships/, so that path is not skipped;
# real fellowships are still dropped by the title words below.
SKIP_URL = ['/scholarship', '/events/', '/articles/']
SKIP_TITLE = ['fellowship', 'residency', 'scholarship', 'phd', 'artist', 'music', 'film', 'journalis', 'internship', 'conference',
              'questions to ask', 'how to', 'tips', 'guide to', 'lessons', 'mistakes', 'ways to', 'what is', 'understanding']
# a title naming one of these places (and no African one) is a call for that country only
ELSEWHERE = ['solomon islands', 'papua new guinea', 'vanuatu', 'fiji', 'samoa', 'tonga', 'maldives', 'sri lanka', 'india', 'pakistan',
             'bangladesh', 'nepal', 'bhutan', 'indonesia', 'philippines', 'vietnam', 'cambodia', 'laos', 'myanmar', 'thailand', 'malaysia',
             'mongolia', 'china', 'japan', 'korea', 'australia', 'new zealand', 'pacific', 'caribbean', 'jamaica', 'haiti', 'latin america',
             'mexico', 'guatemala', 'honduras', 'brazil', 'colombia', 'peru', 'bolivia', 'ecuador', 'argentina', 'chile', 'canada',
             'united states', 'u.s.', ' us ', 'united kingdom', ' uk ', 'ireland', 'europe', 'ukraine', 'moldova', 'georgia', 'armenia',
             'balkans', 'serbia', 'kosovo', 'albania', 'turkey', 'lebanon', 'jordan', 'syria', 'iraq', 'yemen', 'afghanistan', 'central asia',
             'kazakhstan', 'kyrgyz', 'uzbekistan', 'tajikistan', 'middle east']
MONTHS = {m: i for i, m in enumerate(['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec'], 1)}

def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (CFT Tanzania funding alerts; +https://cfttanzania.or.tz)'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()

def clean(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s or ''))).strip()

def deadline(text):
    t = text.lower()
    for m in re.finditer(r'deadline', t):
        w = t[m.end():m.end() + 90]
        d = re.search(r'([0-9]{1,2})(?:st|nd|rd|th)?[-\s/]+([a-z]{3,9})[-\s/,]+([0-9]{4}|[0-9]{2}\b)', w)
        if d:
            day, mo, y = d.groups()
        else:
            d = re.search(r'([a-z]{3,9})\s+([0-9]{1,2})(?:st|nd|rd|th)?,?\s+([0-9]{4})', w)
            if not d:
                continue
            mo, day, y = d.groups()
        mo = MONTHS.get(mo[:3])
        if not mo:
            continue
        y = int(y) + (2000 if int(y) < 100 else 0)
        try:
            return datetime.date(y, mo, int(day)).isoformat()
        except ValueError:
            continue
    return None

def has(text, words):
    return any(w in text for w in words)

def judge(title, desc, url, hint=None):
    t, text = title.lower(), (title + ' ' + desc).lower()
    if has(url.lower(), SKIP_URL) or has(t, SKIP_TITLE):
        return None
    if not deadline(desc) and not re.match(r'(call for|request for|rfp|apply|applications? (open|invited)|open call|submit|expressions? of interest|nominations open|grants? (for|to support|available))', t):
        return None  # an article or guide, not a funding call
    if re.match(r'(\d+ |who |where |how |what |why |finding |top )', t):
        return None
    if hint == 'Tanzania':
        return 'Tanzania'
    paren = re.search(r'\(([^)]+)\)\s*$', title)
    if paren and not has(paren.group(1).lower(), TZ + AFRICA + ['global', 'international', 'worldwide']):
        return None  # a call for one named non-African country
    if has(' ' + t + ' ', ELSEWHERE) and not has(t, TZ + AFRICA):
        return None
    if has(text, TZ):
        where = 'Tanzania'
    elif hint == 'Africa' or has(text, AFRICA):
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
    today = datetime.date.today().isoformat()
    # old entries are judged again with today's rules; they keep the day they were first added
    stats = {}
    # the saved summary is cut short and may have lost the deadline line, so give it back before judging again
    def old_text(i):
        d = i.get('deadline')
        return i.get('summary', '') + (' Deadline: ' + datetime.date.fromisoformat(d).strftime('%d %b %Y') if d else '')
    first_added = {i['link']: i.get('added', today) for i in old}
    seen = {i['link']: i for i in old if judge(i['title'], old_text(i), i['link'], i['where'] if i['where'] == 'Tanzania' else None)}
    for feed, hint in FEEDS:
        try:
            root = ET.fromstring(get(feed))
        except Exception as e:
            print('skip', feed, e)
            stats[feed] = 'error: %s' % e
            continue
        n = total = 0
        for it in root.iter('item'):
            title = clean(it.findtext('title'))
            link = (it.findtext('link') or '').strip()
            desc = clean(it.findtext('description'))
            body = clean(it.findtext('{http://purl.org/rss/1.0/modules/content/}encoded'))
            if body:
                desc = (desc + ' ' + body)[:4000]
            if not title or not link:
                continue
            total += 1
            where = judge(title, desc, link, hint)
            if not where:
                continue
            n += 1
            prev = seen.get(link)
            if prev and {'Tanzania': 0, 'Africa': 1, 'Global': 2}[prev['where']] <= {'Tanzania': 0, 'Africa': 1, 'Global': 2}[where]:
                continue
            seen[link] = {'title': title, 'link': link, 'where': where, 'deadline': deadline(desc),
                          'summary': desc[:260], 'added': first_added.get(link, today)}
        print(feed, '->', n, 'relevant of', total)
        stats[feed] = '%d relevant of %d' % (n, total)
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
    json.dump({'updated': datetime.datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC'), 'items': keep[:80], 'sources': stats},
              open('funding.json', 'w'), ensure_ascii=False, indent=1)
    print(len(keep), 'open calls kept')

if __name__ == '__main__':
    main()
