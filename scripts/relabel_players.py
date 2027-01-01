#!/usr/bin/env python3
"""Put every player's club label back to the club page that owns him.

The player page names his club in its own spelling, and that spelling is shared between clubs
(الهلال is the Saudi club and the Sudanese one). The club pages know which club each squad
belongs to, so the label is taken from the squad list, never from the player page.
"""
import io
import json
import os
import glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
TEAMS = os.path.join(DATA, 'teams')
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


def main():
    n = 0
    for tp in glob.glob(os.path.join(TEAMS, '*.json')):
        t = load(tp, {})
        club = t.get('name') or ''
        if not club:
            continue
        for pl in (t.get('squad') or []):
            pid = str(pl.get('id') or '')
            if not pid:
                continue
            pp = os.path.join(PLAYERS, pid + '.json')
            p = load(pp, {})
            if not p:
                continue
            if p.get('team') != club:
                p['team'] = club
                save(pp, p)
                n += 1
    print('players relabelled:', n)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
