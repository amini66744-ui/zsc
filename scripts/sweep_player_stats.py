#!/usr/bin/env python3
"""Every number the source publishes for a player, written into his own file.

The source's player page carries the season's numbers competition by competition: matches,
goals, assists, yellow and red cards, penalties taken, scored and missed, the starts and
substitute split, plus his position, height, weight, preferred foot and market value. The
player_profile parser in build_data already reads all of it; this walks the ids the app holds
(every squad member and every player file), reads each page and merges the result into
data/players/<id>.json. Nothing is written that the source did not print.

Resumable: a player whose file already carries numbers from this sweep inside REFRESH_HOURS
is skipped, so a re-run only asks for what is new or stale.

Usage: python3 scripts/sweep_player_stats.py [--force] [--workers N] [--limit N]
"""
import io
import json
import os
import re
import sys
import time
import datetime
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import build_data as bd  # noqa: E402

DATA = os.path.join(ROOT, 'data')
PLAYERS = os.path.join(DATA, 'players')
CAIRO = datetime.timezone(datetime.timedelta(hours=2))
REFRESH_HOURS = 12


def load(p, d=None):
    try:
        return json.load(io.open(p, encoding='utf-8'))
    except Exception:
        return d if d is not None else {}


def save(p, o):
    tmp = p + '.tmp'
    json.dump(o, io.open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    os.replace(tmp, p)


def ids():
    out = set()
    for f in os.listdir(PLAYERS):
        if not f.endswith('.json'):
            continue
        d = load(os.path.join(PLAYERS, f), {})
        m = re.search(r'/player/(\d+)', d.get('link') or '')
        if m:
            out.add(m.group(1))
        elif str(d.get('id') or '').isdigit():
            out.add(str(d['id']))
    import glob
    for p in glob.glob(os.path.join(DATA, 'teams', '*.json')):
        d = load(p, {})
        for x in (d.get('squad') or []):
            i = str(x.get('id') or '')
            if i.isdigit():
                out.add(i)
    return sorted(out)


def fresh(d):
    at = d.get('statsAt') or ''
    if not at:
        return False
    try:
        t = datetime.datetime.strptime(at[:19], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=CAIRO)
    except Exception:
        return False
    return (datetime.datetime.now(CAIRO) - t).total_seconds() < REFRESH_HOURS * 3600


def one(pid, force=False):
    path = os.path.join(PLAYERS, pid + '.json')
    old = load(path, {})
    if old and not force and fresh(old) and old.get('totals'):
        return 'skip'
    prof = bd.player_profile(pid)
    if not prof:
        return 'miss'
    merged = dict(old)
    for k, v in prof.items():
        if v in (None, '', [], {}):
            continue
        # the club label belongs to the club page, which knows which club this is; the player page
        # writes the plain name, and that name is shared between clubs
        if k == 'team' and old.get('team'):
            continue
        merged[k] = v
    if not merged.get('name'):
        merged['name'] = prof.get('name') or ''
    merged['statsAt'] = datetime.datetime.now(CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00')
    if not merged.get('id'):
        merged['id'] = pid
    save(path, merged)
    return 'ok'


def main():
    args = sys.argv[1:]
    force = '--force' in args
    workers = 6
    limit = 0
    for i, a in enumerate(args):
        if a == '--workers' and i + 1 < len(args):
            workers = int(args[i + 1])
        if a == '--limit' and i + 1 < len(args):
            limit = int(args[i + 1])
    todo = ids()
    if limit:
        todo = todo[:limit]
    print('players to read: %d, workers %d' % (len(todo), workers), flush=True)
    done = {'ok': 0, 'skip': 0, 'miss': 0}
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for n, r in enumerate(ex.map(lambda p: one(p, force), todo), 1):
            done[r] += 1
            if n % 100 == 0:
                print('%d/%d written=%d skipped=%d missing=%d  %.0fs'
                      % (n, len(todo), done['ok'], done['skip'], done['miss'], time.time() - t0),
                      flush=True)
    print('finished written=%d skipped=%d missing=%d in %.0fs'
          % (done['ok'], done['skip'], done['miss'], time.time() - t0), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
