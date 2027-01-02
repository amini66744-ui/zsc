#!/usr/bin/env python3
"""The static lineup file for every match near today, from the source's own lineup endpoint.

Runs after the merge, so it sees every competition the app carries (the Saudi league reaches
matches.json only there). Three rules:

- a file that names no player is a read that came back too early, not a file: it is read again;
- a match within a day of today whose file predates kickoff minus ninety minutes is read again,
  so a late change to the eleven reaches the app;
- a replacement is written only when the new payload names at least as many players, so a short
  or partial read can never overwrite a good lineup.

Usage: python3 scripts/build_lineups.py [--seconds 70]
"""
import datetime
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import build_data as bd  # noqa: E402

ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'data')
DIR = os.path.join(DATA, 'lineups')
INDEX = os.path.join(DATA, 'lineups.json')
CAIRO = datetime.timezone(datetime.timedelta(hours=2))


def kickoff(row):
    try:
        d = datetime.date.fromisoformat(str(row.get('date')))
    except Exception:
        return None
    t = str(row.get('time') or '')
    hh, mm = 0, 0
    if ':' in t:
        try:
            hh, mm = int(t.split(':')[0]), int(t.split(':')[1][:2])
        except Exception:
            hh, mm = 0, 0
    return datetime.datetime(d.year, d.month, d.day, hh, mm, tzinfo=CAIRO)


def players_of_file(path):
    return bd.lineup_players(path)


def main():
    budget = 70
    if '--seconds' in sys.argv:
        try:
            budget = int(sys.argv[sys.argv.index('--seconds') + 1])
        except Exception:
            pass
    started = time.time()
    os.makedirs(DIR, exist_ok=True)
    rows = (json.load(open(os.path.join(DATA, 'matches.json'), encoding='utf-8')).get('matches') or [])
    now = datetime.datetime.now(CAIRO)
    today = now.date()
    work = []
    for row in rows:
        mid = str(row.get('id') or '')
        if not mid:
            continue
        ko = kickoff(row)
        if not ko:
            continue
        path = os.path.join(DIR, mid + '.json')
        have = players_of_file(path) if os.path.exists(path) else 0
        days = abs((ko.date() - today).days)
        if not have:
            if days <= 2:
                work.append((mid, path, 0, ko))
            continue
        # within a day, and the file was written before kickoff minus ninety minutes: read it
        # again so a late change to the eleven lands
        if days <= 1:
            cutoff = ko - datetime.timedelta(minutes=90)
            mtime = datetime.datetime.fromtimestamp(os.path.getmtime(path), tz=CAIRO)
            if now >= cutoff and mtime < cutoff:
                work.append((mid, path, have, ko))
    work.sort(key=lambda w: w[3])
    print('lineup reads to make', len(work))

    added = replaced = shorter = empty = failed = 0
    lock_rows = []

    def one(item):
        mid, path, have, _ko = item
        if time.time() - started > budget:
            return None
        try:
            lu = bd.lineup(mid)
        except Exception:
            return ('failed', mid, path, have)
        if not lu:
            return ('failed', mid, path, have)
        n = bd.lineup_players_payload(lu)
        if n <= 0:
            return ('empty', mid, path, have)
        if have and n < have:
            return ('shorter', mid, path, have)
        try:
            json.dump(lu, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        except Exception:
            return ('failed', mid, path, have)
        return ('replaced' if have else 'added', mid, path, n)

    with ThreadPoolExecutor(max_workers=5) as ex:
        for res in ex.map(one, work):
            if not res:
                continue
            kind = res[0]
            if kind == 'added':
                added += 1
            elif kind == 'replaced':
                replaced += 1
            elif kind == 'shorter':
                shorter += 1
            elif kind == 'empty':
                empty += 1
            else:
                failed += 1

    ids = []
    for fn in os.listdir(DIR):
        if fn.endswith('.json') and players_of_file(os.path.join(DIR, fn)) > 0:
            ids.append(fn[:-5])
    ids.sort()
    json.dump({'updated': now.strftime('%Y-%m-%dT%H:%M:%S+02:00'), 'ids': ids},
              open(INDEX, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('added %d replaced %d rejected_shorter %d empty_read %d failed %d | files %d'
          % (added, replaced, shorter, empty, failed, len(ids)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
