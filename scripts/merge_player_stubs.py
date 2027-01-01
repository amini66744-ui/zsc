#!/usr/bin/env python3
"""Merge a scorer-list stub into the real player record and delete the stub.

A scorer list made a player file for every name on it, sometimes before the man had a squad
page: those stubs carry no picture and no numbers, and they are a trap, because a lookup by
name can land on the stub instead of the man.

A stub is only merged when there is exactly one real record to merge it into: the same club
(after the club aliases) and the same name as a set of words. The real record keeps its id, so
every link and every club page still points at the man, and takes any field the stub has that
it lacks. Anything less certain is left alone and counted.
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'data')
PLAYERS = os.path.join(DATA, 'players')


def load(p, d=None):
    try:
        return json.load(io.open(p, encoding='utf-8'))
    except Exception:
        return d if d is not None else {}


def save(p, o):
    tmp = p + '.tmp'
    json.dump(o, io.open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    os.replace(tmp, p)


def nrmw(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0670\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ٱ', 'ا'), ('ى', 'ي'), ('ة', 'ه'), ('غ', 'ج')):
        s = s.replace(a, b)
    s = s.replace('،', ' ').replace(',', ' ')
    s = re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def wkey(s):
    w = [x for x in nrmw(s).split(' ') if x]
    w.sort()
    return ' '.join(w)


def main():
    aliases = load(os.path.join(DATA, 'club_aliases.json'), {})
    rows = []
    for name in os.listdir(PLAYERS):
        if name.endswith('.json'):
            rows.append((name, load(os.path.join(PLAYERS, name))))
    def is_stub(p):
        return not p.get('img') and not p.get('comps') and not p.get('totals') and not p.get('dob')
    real = {}
    for name, p in rows:
        if is_stub(p):
            continue
        club = aliases.get(p.get('team') or '', p.get('team') or '')
        real.setdefault((nrmw(club), wkey(p.get('name'))), []).append((name, p))
    merged = 0
    skipped = 0
    for name, p in rows:
        if not is_stub(p):
            continue
        club = aliases.get(p.get('team') or '', p.get('team') or '')
        key = (nrmw(club), wkey(p.get('name')))
        cands = real.get(key) or []
        if len(cands) != 1:
            skipped += 1
            continue
        keep_name, keep = cands[0]
        for k, v in p.items():
            if k in ('id', 'name', 'team'):
                continue
            if v and not keep.get(k):
                keep[k] = v
        save(os.path.join(PLAYERS, keep_name), keep)
        os.remove(os.path.join(PLAYERS, name))
        merged += 1
    print('stubs merged into a real record:', merged)
    print('stubs left alone (no single match):', skipped)
    return 0


if __name__ == '__main__':
    sys.exit(main())
