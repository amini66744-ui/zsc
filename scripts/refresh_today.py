#!/usr/bin/env python3
"""Today's fixtures, re-read from the source, so nothing that has kicked off still shows a kickoff.

A match that has a score on the source page is moved out of data/matches.json into
data/results.json with its result, which is what puts «انتهت» and the numbers on the card.
Usage: python3 scripts/refresh_today.py [YYYY-MM-DD]
"""
import datetime
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_data as bd  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
COMPS = ('cup', 'lge')


def load(name):
    return json.load(io.open(os.path.join(DATA, name), encoding='utf-8'))


def save(name, obj):
    json.dump(obj, io.open(os.path.join(DATA, name), 'w', encoding='utf-8'),
              ensure_ascii=False, separators=(',', ':'))


def main():
    day = sys.argv[1] if len(sys.argv) > 1 else datetime.datetime.now(
        datetime.timezone(datetime.timedelta(hours=2))).date().isoformat()
    up, res = load('matches.json'), load('results.json')
    fresh = {}
    for key in COMPS:
        try:
            fx = bd.championship(key)
        except Exception as e:
            print('skip', key, e)
            continue
        for m in fx:
            if m.get('date') == day:
                fresh[str(m.get('id'))] = m
    moved, keep = 0, []
    for m in up.get('matches') or []:
        f = fresh.get(str(m.get('id')))
        if m.get('date') == day and f and (f.get('hs') or f.get('as')):
            row = dict(m)
            row['score'] = '%s - %s' % (f.get('hs'), f.get('as'))
            row.pop('live', None)
            res.setdefault('matches', []).append(row)
            moved += 1
            continue
        keep.append(m)
    up['matches'] = keep
    save('matches.json', up)
    save('results.json', res)
    print('%s: %d from the source, %d moved to results' % (day, len(fresh), moved))
    return 0


if __name__ == '__main__':
    sys.exit(main())
