#!/usr/bin/env python3
"""One row per player in the Italian and Spanish squads.

A club that played in Europe arrives with a squad from the livescore squad page (coarse position:
«مدافع») and a squad from the source's own lineups (real position: «قلب دفاع», plus his picture).
The same man then sits in the squad twice, under two ids. This keeps the source's row - the one
with the real position - and drops the coarse duplicate, filling anything it had that the kept row
lacks. A merge only happens on a shirt number or a surname that no other row shares, so two men
with one surname are never collapsed into one.

Usage: python3 scripts/merge_league_squads.py
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
LEAGUES = ('seriea', 'laliga')


def load(p, d=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return d


def save(p, o):
    tmp = p + '.tmp'
    json.dump(o, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    os.replace(tmp, p)


def nk(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)).strip()


def tokens(name):
    return {t for t in nk(name).split() if len(t) >= 4}


def main():
    idx = json.loads(open(os.path.join(DATA, 'teams.js'), encoding='utf-8')
                     .read().split('=', 1)[1].rstrip().rstrip(';'))
    clubs = set()
    for k in LEAGUES:
        d = load(os.path.join(DATA, 'comps', k + '.json'), {}) or {}
        for m in (d.get('upcoming') or []) + (d.get('finished') or []):
            clubs.add(m.get('home') or '')
            clubs.add(m.get('away') or '')
    merged = dropped = 0
    for club in sorted(c for c in clubs if c):
        e = idx.get(club)
        if not e:
            continue
        path = os.path.join(DATA, 'teams', e['f'])
        doc = load(path, {}) or {}
        squad = [p for p in (doc.get('squad') or []) if p.get('name')]
        src = [p for p in squad if not str(p.get('id') or '').startswith('ls-')]
        other = [p for p in squad if str(p.get('id') or '').startswith('ls-')]
        if not src or not other:
            continue
        by_num = {}
        for p in src:
            num = ''.join(ch for ch in str(p.get('num') or '') if ch.isdigit())
            if num:
                by_num.setdefault(num, []).append(p)
        by_tok = {}
        for p in src:
            for t in tokens(p.get('name')):
                by_tok.setdefault(t, []).append(p)
        keep = []
        for p in other:
            num = ''.join(ch for ch in str(p.get('num') or '') if ch.isdigit())
            hit = None
            if num and len(by_num.get(num) or []) == 1:
                hit = by_num[num][0]
            else:
                cands = set()
                for t in tokens(p.get('name')):
                    for q in (by_tok.get(t) or []):
                        cands.add(id(q))
                pool = [q for q in src if id(q) in cands]
                # one shared surname is only enough when it names a single man in the squad
                if len(pool) == 1:
                    hit = pool[0]
            if not hit:
                keep.append(p)
                continue
            for f in ('num', 'img', 'nat'):
                if not hit.get(f) and p.get(f):
                    hit[f] = p[f]
            merged += 1
            dropped += 1
        if not dropped:
            continue
        doc['squad'] = sorted(src + keep,
                              key=lambda x: (str(x.get('num') or '').zfill(3) or '999', x.get('name') or ''))
        save(path, doc)
        print('  %-22s %d rows, %d coarse duplicates merged away' % (club, len(doc['squad']), len(other) - len(keep)))
    print('players merged:', merged)
    return 0


if __name__ == '__main__':
    sys.exit(main())
