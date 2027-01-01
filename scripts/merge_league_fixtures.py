#!/usr/bin/env python3
"""Serie A, La Liga and the Saudi league fixtures inside the main matches list.

These leagues have their own file under data/comps/. Their fixtures used to live only
inside the competition page, so a Serie A match never appeared under القادمة on the matches
screen. This folds them into data/matches.json and data/results.json, keyed by their own
competition so the screen groups them under their own header, and leaves anything already there
alone. The Champions League is not touched here: the matches screen builds that list from
data/cl_fixtures.json alone and drops any second copy from matches.json.

Usage: python3 scripts/merge_league_fixtures.py [--dry-run]
"""
import io
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
KEYS = ('epl', 'seriea', 'laliga', 'saudi', 'cup')


def load(name, default):
    try:
        return json.load(io.open(os.path.join(DATA, name), encoding='utf-8'))
    except Exception:
        return default


def save(name, obj):
    with io.open(os.path.join(DATA, name), 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, separators=(',', ':'))



def carried():
    """The competitions the app carries, read from the index the pages use."""
    try:
        t = io.open(os.path.join(DATA, 'comps.js'), encoding='utf-8').read()
        return set(json.loads(t[t.index('{'):t.rindex('}') + 1]).keys())
    except Exception:
        return set(KEYS) | {'lge', 'cup', 'lc', 'acl', 'conf', 'super', 'cl', 'epl', 'uel'}


def published(name):
    """The results file as it stands on the remote tip. A refresh may only add to it: a page
    that lists a window of matches drops the older ones, and a result that was published
    yesterday must not disappear today because the source stopped listing it."""
    r = subprocess.run(['git', 'show', 'HEAD:data/' + name], cwd=ROOT,
                       capture_output=True, text=True)
    if r.returncode != 0:
        return []
    try:
        return json.loads(r.stdout).get('matches') or []
    except Exception:
        return []


def up_row(m, key):
    return {'id': str(m.get('id') or ''), 'comp': key, 'round': m.get('round') or '',
            'date': m.get('date') or '', 'time': m.get('time') or '',
            'home': m.get('home') or '', 'away': m.get('away') or '',
            'hi': m.get('hi') or '', 'ai': m.get('ai') or '',
            'venue': m.get('venue') or '', 'channel': m.get('channel') or '',
            'commentator': '', 'referee': '', 'score': '', 'live': False}


def res_row(m, key):
    row = up_row(m, key)
    row.pop('live')
    row['score'] = m.get('score') or ''
    return row


def merge(dry=False):
    up = load('matches.json', {'matches': []})
    res = load('results.json', {'matches': []})
    have_up = set(str(m.get('id')) for m in up.get('matches') or [])
    have_res = set(str(m.get('id')) for m in res.get('matches') or [])
    counts = {}
    for key in KEYS:
        comp = load(os.path.join('comps', key + '.json'), {})
        if not comp:
            counts[key] = (0, 0)
            continue
        a = b = 0
        for m in comp.get('upcoming') or []:
            mid = str(m.get('id') or '')
            if not mid or mid in have_up or mid in have_res:
                continue
            have_up.add(mid)
            up.setdefault('matches', []).append(up_row(m, key))
            a += 1
        for m in comp.get('finished') or []:
            mid = str(m.get('id') or '')
            if not mid or mid in have_res:
                continue
            have_res.add(mid)
            res.setdefault('matches', []).append(res_row(m, key))
            b += 1
        counts[key] = (a, b)
    ok = carried()
    for name, obj in (('matches.json', up), ('results.json', res)):
        rows = obj.setdefault('matches', [])
        have = set(str(m.get('id')) for m in rows)
        kept = 0
        for m in published(name):
            mid = str(m.get('id') or '')
            if not mid or mid in have or str(m.get('comp') or '') not in ok:
                continue
            have.add(mid)
            rows.append(m)
            kept += 1
        print('kept from the published %s: %d' % (name, kept))
    if not dry:
        save('matches.json', up)
        save('results.json', res)
    return counts


def main():
    dry = '--dry-run' in sys.argv
    counts = merge(dry)
    for k, (a, b) in counts.items():
        print('%-7s +%d upcoming  +%d results' % (k, a, b))
    print('matches.json total', len(load('matches.json', {}).get('matches') or []),
          '| results.json total', len(load('results.json', {}).get('matches') or []))
    return 0


if __name__ == '__main__':
    sys.exit(main())
