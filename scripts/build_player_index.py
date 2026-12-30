#!/usr/bin/env python3
"""Build data/player_index.js: a normalised player name -> his id.

The pages open a player from a name when the link carried no id (a scorer list, an
event in the feed, a lineup from a source that gives no id). Without an id the page
has nothing to fetch, so it can only show the honest empty card. This index closes
that gap: names come from the stored player files, from every stored lineup (those
carry the short names the feeds use) and from the scorers file.

A name that points at two different ids is kept out of the plain map and put in
PIDX_AMB, so the page never shows one player's numbers under another player's name.
"""
import glob
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'data', 'player_index.js')


def nkey(x):
    x = x or ''
    x = re.sub('[\u064b-\u0652\u0640]', '', x)
    x = x.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    x = x.replace('ى', 'ي').replace('ة', 'ه')
    x = re.sub('["\'«»()]', ' ', x)
    return re.sub(r'\s+', ' ', x).strip()


def add(m, name, pid):
    k = nkey(name)
    if not k or not pid:
        return
    pid = str(pid)
    m.setdefault(k, set()).add(pid)


def main():
    strong = {}   # full names from the stored player files
    weak = {}     # short names from lineups and the scorers feed
    players = 0
    for f in glob.glob(os.path.join(ROOT, 'data', 'players', '*.json')):
        try:
            d = json.load(io.open(f, encoding='utf-8'))
        except Exception:
            continue
        players += 1
        add(strong, d.get('name'), d.get('id') or os.path.basename(f)[:-5])
    for f in glob.glob(os.path.join(ROOT, 'data', 'lineups', '*.json')):
        try:
            d = json.load(io.open(f, encoding='utf-8'))
        except Exception:
            continue
        for part in (d.get('lineup') or {}).values():
            for grp in (part or {}).values():
                if not isinstance(grp, dict):
                    continue
                for pl in grp.values():
                    p = (pl or {}).get('player') if isinstance(pl, dict) else None
                    if isinstance(p, dict):
                        add(weak, p.get('title'), p.get('row_id'))
    try:
        sc = json.load(io.open(os.path.join(ROOT, 'data', 'scorers.json'), encoding='utf-8'))
        for key in ('lge', 'acl', 'conf'):
            for row in sc.get(key) or []:
                add(weak, row.get('player'), row.get('id'))
    except Exception:
        pass

    plain, amb = {}, {}
    for k, ids in strong.items():
        if len(ids) == 1:
            plain[k] = next(iter(ids))
        else:
            amb[k] = sorted(ids)
    for k, ids in weak.items():
        if k in plain or k in amb:
            continue
        if len(ids) == 1:
            plain[k] = next(iter(ids))
        else:
            amb[k] = sorted(ids)

    body = 'window.PIDX=%s;\nwindow.PIDX_AMB=%s;\n' % (
        json.dumps(plain, ensure_ascii=False, separators=(',', ':')),
        json.dumps(amb, ensure_ascii=False, separators=(',', ':')),
    )
    old = io.open(OUT, encoding='utf-8').read() if os.path.exists(OUT) else ''
    if old != body:
        io.open(OUT, 'w', encoding='utf-8').write(body)
        print('player_index.js: %d names (%d players, %d ambiguous)' % (len(plain), players, len(amb)))
    else:
        print('player_index.js unchanged: %d names' % len(plain))
    return 0


if __name__ == '__main__':
    sys.exit(main())
