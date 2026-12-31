#!/usr/bin/env python3
"""Give every stored scorer row his own face, from the local crop store.

The source's scorer list carries a club badge where a portrait would be, which is a wrong face in
the avatar slot. This replaces it with the player's own crop from data/player_photos.json (looked up
by his full name, then by family name), and leaves the row empty when we hold no face at all so the
page can show the neutral mark instead of a badge.
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')


def load(p, d=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return d if d is not None else {}


def nk(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)).strip()


def main():
    ph = load(os.path.join(DATA, 'player_photos.json'), {})
    exact = {nk(k): v for k, v in ph.items()}
    by_sur = {}
    for k, v in ph.items():
        t = nk(k).split()
        if t:
            by_sur.setdefault(t[-1], []).append(v)

    def face(name):
        n = nk(name)
        if exact.get(n):
            return exact[n]
        t = n.split()
        if t and len(by_sur.get(t[-1]) or []) == 1:
            return by_sur[t[-1]][0]
        return ''

    filled = dropped = 0
    for fname in ('scorers.json', 'ls_tables.json'):
        p = os.path.join(DATA, fname)
        doc = load(p)
        if not doc:
            continue
        lists = []
        if fname == 'scorers.json':
            for v in (doc.get('comps') or {}).values():
                if isinstance(v, dict) and isinstance(v.get('scorers'), list):
                    lists.append(v['scorers'])
        else:
            for c in (doc.get('comps') or {}).values():
                if isinstance(c.get('scorers'), list):
                    lists.append(c['scorers'])
        for lst in lists:
            for r in lst:
                nm = r.get('name') or r.get('player') or ''
                u = face(nm)
                if u:
                    r['img'] = u
                    filled += 1
                else:
                    if r.get('img'):
                        dropped += 1
                    r.pop('img', None)
        json.dump(doc, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('scorer rows given a face:', filled, '| rows left without a picture:', dropped)
    return 0


if __name__ == '__main__':
    sys.exit(main())
