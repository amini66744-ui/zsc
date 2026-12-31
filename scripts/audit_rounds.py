#!/usr/bin/env python3
"""How many matches each competition's stored file holds per round, and whether the same
match sits in both lists or twice in one of them. Prints one line per round so a short round
can be seen without opening the files."""
import json
import os
import sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')


def rows_for(key):
    if key == 'cl':
        p = os.path.join(DATA, 'cl_fixtures.json')
        if not os.path.exists(p):
            return [], []
        d = json.load(open(p, encoding='utf-8'))
        ms = d.get('matches') or []
        today = '2027-01-01'
        up = [m for m in ms if (m.get('date') or '') >= today]
        fin = [m for m in ms if (m.get('date') or '') < today]
        return up, fin
    p = os.path.join(DATA, 'comps', key + '.json')
    if not os.path.exists(p):
        return None, None
    d = json.load(open(p, encoding='utf-8'))
    return d.get('upcoming') or [], d.get('finished') or []


def main():
    keys = sys.argv[1:] or ['lge', 'cup', 'lc', 'acl', 'conf', 'epl', 'cl']
    bad = 0
    for k in keys:
        up, fin = rows_for(k)
        if up is None:
            print(k, 'no file')
            continue
        upi = {str(m.get('id')) for m in up if m.get('id')}
        fni = {str(m.get('id')) for m in fin if m.get('id')}
        both = upi & fni
        per = defaultdict(lambda: [0, 0])
        seen = defaultdict(set)
        for lst, idx in ((up, 0), (fin, 1)):
            for m in lst:
                r = str(m.get('round') or '?')
                per[r][idx] += 1
                seen[r].add(str(m.get('id') or (m.get('home'), m.get('away'), m.get('date'))))
        print('== %s: upcoming %d finished %d | same id in both lists %d' % (k, len(up), len(fin), len(both)))
        for r in sorted(per, key=lambda x: (len(x), x)):
            u, f = per[r]
            print('   %-18s up=%-3d fin=%-3d total=%-3d distinct=%d%s'
                  % (r, u, f, u + f, len(seen[r]), '  <-- id in both' if u and f and len(seen[r]) < u + f else ''))
            if len(seen[r]) < u + f:
                bad += 1
    print('rounds with a repeated match:', bad)
    return 0


if __name__ == '__main__':
    sys.exit(main())
