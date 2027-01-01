#!/usr/bin/env python3
"""A club page's crest comes from the club's own fixtures, and its id from that crest.

A pass that set crests from an id could give several pages one crest when they shared a wrong id,
which then made them all claim one club. The fixtures carry each club's crest in its own row, so
that is the source this uses: the crest the page wears is the one printed beside the club in its
own matches. The id then comes from the crest index, and is left empty when the crest maps to no
single club.
"""
import io
import json
import os
import re
import glob
import collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
TEAMS = os.path.join(DATA, 'teams')


def load(p, d=None):
    try:
        return json.load(io.open(p, encoding='utf-8'))
    except Exception:
        return d if d is not None else {}


def ck(u):
    m = re.search(r'/teams/\d+/(\d+)\.png', str(u or ''))
    return m.group(1) if m else ''


def own_crest(t):
    c = collections.Counter()
    for sec in ('upcoming', 'finished'):
        for m in (t.get(sec) or []):
            if m.get('home') == t.get('name') and m.get('hi'):
                c[m['hi']] += 1
            if m.get('away') == t.get('name') and m.get('ai'):
                c[m['ai']] += 1
    return c.most_common(1)[0][0] if c else ''


def main():
    idx = load(os.path.join(DATA, 'team_ids_crest.json'), {})
    by_crest = idx.get('by_crest') or {}
    changed = 0
    for p in glob.glob(os.path.join(TEAMS, '*.json')):
        t = load(p, {})
        cr = own_crest(t)
        if not cr:
            continue
        if ck(cr) != ck(t.get('crest')):
            t['crest'] = cr
            changed += 1
        tid = by_crest.get(ck(cr)) or by_crest.get(cr)
        if tid:
            t['srcId'] = str(tid)
        io.open(p + '.tmp', 'w', encoding='utf-8').write(json.dumps(t, ensure_ascii=False, indent=0))
        os.replace(p + '.tmp', p)
    print('crests taken from the club\'s own fixtures:', changed)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
