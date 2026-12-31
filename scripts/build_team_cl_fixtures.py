#!/usr/bin/env python3
"""Put each club's Champions League fixtures on its own page.

The club pages were built from the old source, which has no Champions League, so a CL club
opened from the table showed its crest and an empty fixtures tab. This copies the CL fixtures
into every club file, matched by club name.
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')


def nk(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    s = re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def same(a, b):
    x, y = nk(a), nk(b)
    if not x or not y:
        return False
    if x == y or x in y or y in x:
        return True
    ta = {t for t in x.split() if len(t) >= 4}
    tb = {t for t in y.split() if len(t) >= 4}
    return bool(ta & tb)


def main():
    cl = json.load(open(os.path.join(DATA, 'cl_fixtures.json'), encoding='utf-8'))
    idx = json.loads(open(os.path.join(DATA, 'teams.js'), encoding='utf-8').read().split('=', 1)[1].rstrip().rstrip(';'))
    touched = 0
    for name, e in idx.items():
        f = e.get('f')
        if not f:
            continue
        path = os.path.join(DATA, 'teams', f)
        try:
            doc = json.load(open(path, encoding='utf-8'))
        except Exception:
            continue
        up, fin = [], []
        for m in (cl.get('matches') or []):
            if not (same(name, m.get('home')) or same(name, m.get('away'))):
                continue
            row = {'id': m.get('id'), 'comp': 'cl', 'compName': 'دوري أبطال أوروبا',
                   'round': m.get('round') or '', 'date': m.get('date') or '', 'time': m.get('time') or '',
                   'home': m.get('home') or '', 'away': m.get('away') or '',
                   'hi': m.get('hi') or '', 'ai': m.get('ai') or ''}
            eps = (m.get('eps') or '').upper()
            if eps == 'FT':
                row['score'] = '%s - %s' % (m.get('score1', ''), m.get('score2', '')) if m.get('score1') is not None else ''
                fin.append(row)
            else:
                up.append(row)
        if not up and not fin:
            continue
        # keep what the file already had, then add the CL rows without duplicating an id
        have = {str(x.get('id')) for x in (doc.get('upcoming') or [])} | {str(x.get('id')) for x in (doc.get('finished') or [])}
        # the same tie can already sit on the page under the other source's id: the clubs and the
        # day are what make it one match, and a page must not list it twice
        def daykey(x):
            return (str(x.get('home') or ''), str(x.get('away') or ''), str(x.get('date') or ''))
        seen = {daykey(x) for x in (doc.get('upcoming') or [])} | {daykey(x) for x in (doc.get('finished') or [])}
        up = [r for r in up if daykey(r) not in seen]
        fin = [r for r in fin if daykey(r) not in seen]
        doc['upcoming'] = (doc.get('upcoming') or []) + [r for r in up if str(r['id']) not in have]
        doc['finished'] = (doc.get('finished') or []) + [r for r in fin if str(r['id']) not in have]
        doc['upcoming'].sort(key=lambda r: (r.get('date') or '', r.get('time') or ''))
        doc['finished'].sort(key=lambda r: (r.get('date') or ''), reverse=True)
        tmp = path + '.tmp'
        json.dump(doc, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        os.replace(tmp, path)
        touched += 1
    print('club files with CL fixtures', touched)
    return 0


if __name__ == '__main__':
    sys.exit(main())
