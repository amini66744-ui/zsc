#!/usr/bin/env python3
"""News per competition, from the same feed the club news already uses.

The competition page has a news tab that was always empty because nothing ever filled it. This
asks the feed one question per competition and writes the answers into that competition's file, so
the tab shows real headlines about that competition instead of an empty card.
"""
import datetime, json, os, re, subprocess, sys, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
COMPS = os.path.join(DATA, 'comps')
QUERIES = {
    'lge': 'الدوري المصري الممتاز',
    'cup': 'كأس مصر',
    'lc': 'كأس الرابطة المصرية',
    'acl': 'دوري أبطال أفريقيا',
    'conf': 'كأس الكونفدرالية',
    'epl': 'الدوري الإنجليزي الممتاز',
    'seriea': 'الدوري الإيطالي',
    'laliga': 'الدوري الإسباني',
}
AR_MON = {'Jan': 'يناير', 'Feb': 'فبراير', 'Mar': 'مارس', 'Apr': 'أبريل', 'May': 'مايو', 'Jun': 'يونيو',
          'Jul': 'يوليو', 'Aug': 'أغسطس', 'Sep': 'سبتمبر', 'Oct': 'أكتوبر', 'Nov': 'نوفمبر', 'Dec': 'ديسمبر'}


def clean(s):
    s = re.sub(r'<[^>]+>', '', s or '')
    s = s.replace('&amp;', '&').replace('&quot;', '"').replace('&#39;', "'").replace('&lt;', '<').replace('&gt;', '>')
    return re.sub(r'\s+', ' ', s).strip()


def feed(q, n=12):
    url = 'https://news.google.com/rss/search?q=' + urllib.parse.quote(q) + '&hl=ar&gl=EG&ceid=EG:ar'
    raw = subprocess.run(['curl', '-s', '-L', '-m', '40', '-A', 'zsc-bot/1.0', url],
                         capture_output=True, text=True).stdout or ''
    items = []
    for it in re.findall(r'<item>(.*?)</item>', raw, re.S):
        t = re.search(r'<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>', it, re.S)
        l = re.search(r'<link>(.*?)</link>', it, re.S)
        d = re.search(r'<pubDate>(.*?)</pubDate>', it, re.S)
        if not t or not l:
            continue
        date, ts = '', 0
        if d:
            try:
                dt = datetime.datetime.strptime(d.group(1).strip()[:16], '%a, %d %b %Y')
                date = '%d %s %d' % (dt.day, AR_MON.get(dt.strftime('%b'), dt.strftime('%b')), dt.year)
                ts = int(dt.timestamp())
            except Exception:
                pass
        items.append({'t': clean(t.group(1)), 'u': l.group(1).strip(), 'd': date, 'ts': ts})
    items.sort(key=lambda x: -(x['ts'] or 0))
    return items[:n]


def main():
    total = 0
    for key, q in QUERIES.items():
        p = os.path.join(COMPS, key + '.json')
        try:
            doc = json.load(open(p, encoding='utf-8'))
        except Exception:
            print(key, 'no file'); continue
        items = feed(q)
        if not items:
            print(key, 'feed empty - previous news kept (%d)' % len(doc.get('news') or []))
            continue
        doc['news'] = items
        doc['newsSrc'] = 'news.google.com rss: ' + q
        json.dump(doc, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        total += len(items)
        print(key, len(items), 'items')
    print('total', total)
    return 0


if __name__ == '__main__':
    sys.exit(main())
