#!/usr/bin/env python3
"""News per club, from the same feed the club page already reads.

The club news tab was empty for 257 of 268 clubs because the global feed only mentions the clubs it
happens to cover. This asks the feed about each club by name and stores what comes back, so a club
page shows headlines about that club or says honestly that it found none.
"""
import datetime, json, os, re, subprocess, sys, urllib.parse
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
OUT = os.path.join(DATA, 'club_news.json')
AR_MON = {'Jan': 'يناير', 'Feb': 'فبراير', 'Mar': 'مارس', 'Apr': 'أبريل', 'May': 'مايو', 'Jun': 'يونيو',
          'Jul': 'يوليو', 'Aug': 'أغسطس', 'Sep': 'سبتمبر', 'Oct': 'أكتوبر', 'Nov': 'نوفمبر', 'Dec': 'ديسمبر'}


def js(p, d=None):
    try:
        return json.loads(re.search(r'=\s*(\{.*\})', open(p, encoding='utf-8').read(), re.S).group(1))
    except Exception:
        return d if d is not None else {}


def clean(s):
    s = re.sub(r'<[^>]+>', '', s or '')
    for a, b in (('&amp;', '&'), ('&quot;', '"'), ('&#39;', "'"), ('&lt;', '<'), ('&gt;', '>')):
        s = s.replace(a, b)
    return re.sub(r'\s+', ' ', s).strip()


def feed(q, n=6):
    url = 'https://news.google.com/rss/search?q=' + urllib.parse.quote(q) + '&hl=ar&gl=EG&ceid=EG:ar'
    raw = subprocess.run(['curl', '-s', '-L', '-m', '30', '-A', 'zsc-bot/1.0', url],
                         capture_output=True, text=True).stdout or ''
    items = []
    for it in re.findall(r'<item>(.*?)</item>', raw, re.S):
        t = re.search(r'<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>', it, re.S)
        l = re.search(r'<link>(.*?)</link>', it, re.S)
        d = re.search(r'<pubDate>(.*?)</pubDate>', it, re.S)
        if not t or not l:
            continue
        date = ''
        if d:
            try:
                dt = datetime.datetime.strptime(d.group(1).strip()[:16], '%a, %d %b %Y')
                date = '%d %s %d' % (dt.day, AR_MON.get(dt.strftime('%b'), dt.strftime('%b')), dt.year)
            except Exception:
                pass
        items.append({'t': clean(t.group(1)), 'u': l.group(1).strip(), 'd': date})
    return items[:n]


def main():
    idx = js(os.path.join(DATA, 'teams.js'))
    prev = {}
    try:
        prev = json.load(open(OUT, encoding='utf-8'))
    except Exception:
        pass
    todo = []
    for club, e in idx.items():
        d = json.load(open(os.path.join(DATA, 'teams', e.get('f') or ''), encoding='utf-8')) if e.get('f') else {}
        if not (d.get('news') or []):
            todo.append(club)
    print('clubs without news:', len(todo))
    made = 0
    def one(club):
        return club, feed('نادي ' + club + ' كرة قدم')
    with ThreadPoolExecutor(max_workers=6) as ex:
        for club, items in ex.map(one, todo):
            if items:
                prev[club] = items
                made += 1
    json.dump(prev, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('clubs with news found:', made, 'of', len(todo), '| stored', len(prev))
    return 0


if __name__ == '__main__':
    sys.exit(main())
