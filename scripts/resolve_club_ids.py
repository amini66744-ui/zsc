#!/usr/bin/env python3
"""Give every club the source id of the club it actually is.

A club name is not an identity: الأهلي, الاتحاد, الهلال and النصر exist in Egypt, in Saudi
Arabia and in Sudan, and a name key hands one of them the other's squad, crest and players.
The club's own crest does not collide, so this reads one match page the club plays in, keeps
the (id, crest) pairs the source prints there, and writes the id whose crest matches the crest
the team page already carries. A club whose crest matches nothing is left without an id rather
than given a guessed one.

Usage: python3 scripts/resolve_club_ids.py [--limit N]
"""
import io
import json
import os
import re
import sys
import glob
import subprocess
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'data')
TEAMS = os.path.join(DATA, 'teams')
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36'


def load(p, d=None):
    try:
        return json.load(io.open(p, encoding='utf-8'))
    except Exception:
        return d if d is not None else {}


def save(p, o):
    tmp = p + '.tmp'
    json.dump(o, io.open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    os.replace(tmp, p)


def crest_key(u):
    """The crest's own file id, so the 64, 128 and 150 copies of one badge are the same badge."""
    m = re.search(r'/teams/\d+/(\d+)\.png', str(u or ''))
    return m.group(1) if m else ''


def page(mid):
    return subprocess.run(['curl', '-s', '-L', '-m', '30', '-A', UA,
                           'https://www.ysscores.com/ar/match/%s/x' % mid],
                          capture_output=True, text=True).stdout or ''


def pairs(h):
    """(id, crest id) for every club the page names."""
    out = {}
    for m in re.finditer(r'<a[^>]*team/(\d+)/[^"]*"[^>]*>(.{0,600}?)</a>', h, re.S):
        tid, inner = m.group(1), m.group(2)
        cr = crest_key(inner)
        if cr:
            out.setdefault(cr, tid)
    return out


def main():
    limit = 0
    args = sys.argv[1:]
    for i, a in enumerate(args):
        if a == '--limit' and i + 1 < len(args):
            limit = int(args[i + 1])
    # one fixture per club, from the competition files the app already holds
    fixture = {}
    for p in glob.glob(os.path.join(DATA, 'comps', '*.json')):
        d = load(p, {})
        for sec in ('upcoming', 'finished'):
            for m in (d.get(sec) or []):
                if not m.get('id'):
                    continue
                for nm in (m.get('home'), m.get('away')):
                    if nm and nm not in fixture:
                        fixture[nm] = str(m['id'])
    files = sorted(glob.glob(os.path.join(TEAMS, '*.json')))
    if limit:
        files = files[:limit]
    stats = {'ok': 0, 'skip': 0, 'miss': 0, 'nofix': 0}

    def work(path):
        t = load(path, {})
        ck = crest_key(t.get('crest'))
        mid = fixture.get(t.get('name') or '')
        if not mid:
            return ('nofix', path, '')
        h = page(mid)
        pr = pairs(h)
        tid = pr.get(ck) if ck else ''
        if not tid:
            return ('miss', path, '')
        if str(t.get('srcId') or '') == tid:
            return ('skip', path, tid)
        t['srcId'] = tid
        save(path, t)
        return ('ok', path, tid)

    with ThreadPoolExecutor(max_workers=8) as ex:
        for n, (st, path, tid) in enumerate(ex.map(work, files), 1):
            stats[st] += 1
            if n % 60 == 0:
                print('%d/%d ok=%d skip=%d miss=%d nofix=%d' % (n, len(files), stats['ok'], stats['skip'],
                                                                stats['miss'], stats['nofix']), flush=True)
    print('done ok=%d skip=%d miss=%d nofix=%d' % (stats['ok'], stats['skip'], stats['miss'], stats['nofix']),
          flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
