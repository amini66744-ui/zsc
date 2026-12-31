#!/usr/bin/env python3
"""Put every club name the stored data holds into the form the pages show.

Run after a refresh: the Arabic feed can hand back a Latin club name, and a fixture file built
from it keeps the Latin name until this rewrites it. Only club-name fields are touched, and
only through scripts/ar_names.py, so the rule is the same one the builders and the page use.
"""
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from ar_names import ar_name, round_label  # noqa: E402

ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'data')
CLUB_FIELDS = ('home', 'away', 'team', 'club')


def fix_rows(rows, rounds=False):
    n = 0
    for m in rows:
        if not isinstance(m, dict):
            continue
        for f in CLUB_FIELDS:
            v = m.get(f)
            if isinstance(v, str) and v:
                w = ar_name(v)
                if w != v:
                    m[f] = w
                    n += 1
        if rounds and 'round' in m:
            v = m.get('round')
            if isinstance(v, str) and v:
                w = round_label(v)
                if w != v:
                    m['round'] = w
                    n += 1
    return n


def load(p):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return None


def save(p, d):
    json.dump(d, open(p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))


def main():
    total = 0
    p = os.path.join(DATA, 'cl_fixtures.json')
    d = load(p)
    if d:
        n = fix_rows(d.get('matches') or [], rounds=True)
        if n:
            save(p, d)
            total += n
        print('cl_fixtures.json', n)
    p = os.path.join(DATA, 'ls_tables.json')
    d = load(p)
    if d:
        n = 0
        for key, comp in (d.get('comps') or {}).items():
            t = comp.get('table') or []
            n += fix_rows(t)
            n += fix_rows(comp.get('scorers') or [])
            n += fix_rows(comp.get('assists') or [])
        if n:
            save(p, d)
            total += n
        print('ls_tables.json', n)
    p = os.path.join(DATA, 'lsmap.json')
    d = load(p)
    if d:
        n = fix_rows(list((d.get('pairs') or {}).values()))
        if n:
            save(p, d)
            total += n
        print('lsmap.json', n)
    for name in ('matches.json', 'results.json'):
        p = os.path.join(DATA, name)
        d = load(p)
        if d:
            n = fix_rows(d.get('matches') or [])
            if n:
                save(p, d)
                total += n
            print(name, n)
    for p in sorted(glob.glob(os.path.join(DATA, 'comps', '*.json'))):
        d = load(p)
        if not d:
            continue
        n = fix_rows(d.get('upcoming') or [])
        n += fix_rows(d.get('finished') or [])
        tb = d.get('table') or {}
        n += fix_rows(tb.get('rows') or [])
        n += fix_rows(d.get('scorers') or [])
        if n:
            save(p, d)
            total += n
        print(os.path.basename(p), n)
    print('club names rewritten:', total)
    return 0


if __name__ == '__main__':
    sys.exit(main())
