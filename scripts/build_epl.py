#!/usr/bin/env python3
"""The English Premier League as its own section.

The source carries the league the same way it carries the Egyptian ones (championship 6811),
so this reads its competition page for the fixtures and results, its -rank page for the table
and its -goals page for the scorers, and writes data/comps/epl.json. It deliberately does not
touch matches.json, so the Egyptian feed stays exactly as it is.
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import build_data as bd  # noqa: E402

KEY = 'epl'
CID = '6811'
SLUG = 'Premier-League'
NAME = 'الدوري الإنجليزي الممتاز'
BADGE = 'https://imgs.ysscores.com/championship/150/3411694791422.png'
OUT = os.path.join(ROOT, 'data', 'comps', KEY + '.json')
INDEX = os.path.join(ROOT, 'data', 'comps.js')


def table(crests):
    """The league table. The rank page carries more than one ranked block (scorers, cards),
    so only rows with a numeric rank and a real team name survive, de-duplicated by name."""
    h = bd.get('championship/%s/%s-rank' % (CID, SLUG))
    scope = h[h.find('standing_rank0'):] if 'standing_rank0' in h else h
    rows, seen = [], set()
    for blk in re.split(r'<div class="rank-row', scope)[1:]:
        def cell(cls):
            mm = re.search(r'class="rank-col ' + cls + r'[^"]*">(.*?)</div>', blk, re.S)
            return bd.clean(mm.group(1)) if mm else ''
        team = cell('name')
        rank = cell('number')
        if not team or not re.match(r'^\d+$', rank) or team in seen:
            continue
        crest = re.search(r'<img src="([^"]+)"', blk)
        seen.add(team)
        rows.append({'rank': rank, 'team': team, 'img': crest.group(1) if crest else '',
                     'p': cell('played'), 'w': cell('win'), 'd': cell('equal'),
                     'l': cell('lose'), 'gd': cell('diff'), 'pts': cell('points')})
    if crests:
        bd.crest_fill(rows, crests)
    return rows[:20]


def main():
    crests = bd.crest_store()
    h = bd.get('championship/%s/%s' % (CID, SLUG))
    rows = bd.parse_matches(h)
    ids = bd.team_ids(h)
    extra = []
    if ids:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=6) as ex:
            for r in ex.map(bd.team_fixtures, ids):
                extra += r
    merged = {}
    for m in rows + extra:
        cur = merged.get(m['id'])
        if cur is None:
            merged[m['id']] = dict(m)
            continue
        for k in ('hs', 'as', 'status', 'round', 'date'):
            if not cur.get(k) and m.get(k):
                cur[k] = m[k]

    up, fin = [], []
    for m in merged.values():
        # a team page lists that club's cup and European ties too, and a European round is also
        # written «الجولة 5», so the competition the row was read under is what decides it
        cid_row = str(m.get('comp_id') or '')
        if cid_row and cid_row != str(CID):
            continue
        if not cid_row and not re.match(r'^الجولة\s*\d+$', str(m.get('round') or '')):
            continue
        item = {'id': m['id'], 'home': m['home'], 'away': m['away'],
                'hi': m['hi'], 'ai': m['ai'], 'date': m.get('date') or '',
                'round': m.get('round') or '', 'comp': KEY}
        hs, as_ = (m.get('hs') or '').strip(), (m.get('as') or '').strip()
        if hs and as_ and re.match(r'^\d+$', hs) and re.match(r'^\d+$', as_):
            item['score'] = '%s - %s' % (hs, as_)
            fin.append(item)
        else:
            up.append(item)

    # kick-off times: the source prints them in the visitor's timezone, so every one goes
    # through the same match_datetime -> Cairo conversion the Egyptian fixtures use.
    from concurrent.futures import ThreadPoolExecutor
    def stamp(m):
        det = bd.details(m['id']) or {}
        m['time'] = det.get('t') or ''
        m['ts'] = det.get('ts') or ''
        if det.get('v'):
            m['venue'] = det['v']
        return m
    with ThreadPoolExecutor(max_workers=8) as ex:
        list(ex.map(stamp, up))

    up.sort(key=lambda m: (m.get('date') or '', m.get('time') or ''))
    fin.sort(key=lambda m: (m.get('date') or '', m.get('time') or ''), reverse=True)

    bd.COMPS[KEY] = (CID, SLUG)
    sc = bd.scorers(KEY)
    tbl = table(crests)

    payload = {'key': KEY, 'name': NAME, 'crest': BADGE,
               'upcoming': up, 'finished': fin,
               'table': ({'name': NAME, 'rows': tbl, 'highlight': ''} if tbl else None),
               'scorers': sc, 'news': [], 'transfers': []}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(payload, io.open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))

    # keep the league in the competitions index the app reads
    old = io.open(INDEX, encoding='utf-8').read() if os.path.exists(INDEX) else ''
    idx = {}
    if old:
        try:
            idx = json.loads(old[old.index('{'):old.rindex('}') + 1])
        except Exception:
            idx = {}
    idx[KEY] = {'n': NAME, 'c': BADGE, 'f': KEY + '.json'}
    io.open(INDEX, 'w', encoding='utf-8').write(
        'window.ZCOMPS=%s;\n' % json.dumps(idx, ensure_ascii=False, separators=(',', ':')))

    print('%s %s badge=%s upcoming=%d finished=%d table=%d scorers=%d'
          % (KEY, NAME, 'yes' if BADGE else 'no', len(up), len(fin), len(tbl), len(sc)))
    if up:
        print('first fixture:', up[0]['date'], up[0]['time'], up[0]['home'], 'x', up[0]['away'])
    if tbl:
        print('table top:', tbl[0]['rank'], tbl[0]['team'], tbl[0]['pts'])


if __name__ == '__main__':
    main()
