#!/usr/bin/env python3
"""A European league as its own section: fixtures, results, table, scorers, badge.

The source carries Serie A and La Liga the same way it carries the Egyptian leagues and the
Premier League, so this reads the league's competition page for its fixtures and results, its
-rank page for the table and its -goals page for the scorers, and writes data/comps/<key>.json.
It deliberately does not touch matches.json, so the Egyptian feed stays exactly as it is.

Usage: python3 scripts/build_league.py [seriea|laliga|all]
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

LEAGUES = {
    # the two English cups: the source carries them like any competition, so they are built the
    # same way and land in data/comps with their own fixtures, results and badge
    'facup': {'cid': '89492', 'slug': 'FA-Cup', 'name': 'كأس إنجلترا', 'badge': ''},
    'eflcup': {'cid': '47742', 'slug': 'EFL-Cup', 'name': 'كأس رابطة الأندية الإنجليزية المحترفة',
               'badge': ''},
    'seriea': {'cid': '3734', 'slug': 'Serie-A', 'name': 'الدوري الإيطالي',
               'badge': 'https://imgs.ysscores.com/championship/150/6281692568873.png'},
    'laliga': {'cid': '1933', 'slug': 'LaLiga', 'name': 'الدوري الإسباني',
               'badge': 'https://imgs.ysscores.com/championship/150/8641690196626.png'},
    'cl': {'cid': '12048', 'slug': 'UEFA-Champions-League', 'name': 'دوري أبطال أوروبا',
           'badge': ''},
    'saudi': {'cid': '7167', 'slug': 'Saudi-Pro-League', 'name': 'الدوري السعودي للمحترفين',
              'badge': 'https://imgs.ysscores.com/championship/150/3421703719071.png'},
    # the league-stage competitions print more than twenty clubs, so their table is not cut at
    # twenty; the AFC elite league prints its two halves as two tables, not one
    'uel': {'cid': '89249', 'slug': 'UEFA-Europa-League', 'name': 'الدوري الأوروبي',
            'badge': 'https://imgs.ysscores.com/championship/150/8221723403400.png', 'cap': 40},
    'bundesliga': {'cid': '2606', 'slug': 'Bundesliga', 'name': 'الدوري الألماني',
                   'badge': 'https://imgs.ysscores.com/championship/150/6171690288722.png'},
    'ligue1': {'cid': '1985', 'slug': 'Ligue-1', 'name': 'الدوري الفرنسي',
               'badge': 'https://imgs.ysscores.com/championship/150/9551719862665.png'},
    'primeira': {'cid': '54416', 'slug': 'Liga-Portugal', 'name': 'الدوري البرتغالي الممتاز',
                 'badge': 'https://imgs.ysscores.com/championship/150/7301690383928.png'},
    'acl_asia': {'cid': '855126', 'slug': 'AFC-Champions-League-Elite',
                 'name': 'دوري أبطال آسيا للنخبة', 'zones': True,
                 'badge': 'https://imgs.ysscores.com/championship/150/7731723924630.png'},
}

OUTDIR = os.path.join(ROOT, 'data', 'comps')
INDEX = os.path.join(ROOT, 'data', 'comps.js')


def badge_from(page, fallback):
    """The competition's own crest, as the source prints it on the league's page."""
    found = re.findall(r'src="(https://imgs\.ysscores\.com/championship/[^"]+)"', page or '')
    return (found[0] if found else '') or fallback


def table(cid, slug, crests, name, cap=20):
    """The league table. The rank page carries more than one ranked block (scorers, cards),
    so only rows with a numeric rank and a real team name survive, de-duplicated by name."""
    h = bd.get('championship/%s/%s-rank' % (cid, slug))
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
        tid = re.search(r'/team/(\d+)/', blk)
        seen.add(team)
        rows.append({'rank': rank, 'team': team, 'img': crest.group(1) if crest else '',
                     'tid': tid.group(1) if tid else '',
                     'p': cell('played'), 'w': cell('win'), 'd': cell('equal'),
                     'l': cell('lose'), 'gd': cell('diff'), 'pts': cell('points')})
    if crests:
        bd.crest_fill(rows, crests)
    return rows[:cap]


def table_zones(cid, slug, crests):
    """A competition the source splits into sections prints one table per section, each under
    its own heading. Every section is read once, from the overall copy of it; the home and away
    copies the page also carries are skipped by taking each section the first time it appears."""
    h = bd.get('championship/%s/%s-rank' % (cid, slug))
    scope = h[h.find('standing_rank0'):] if 'standing_rank0' in h else h
    marks = []
    for m in re.finditer(r'id="group_([A-Za-z0-9]+)"', scope):
        marks.append((m.start(), m.group(1)))
    out, seen = [], set()
    for i, (pos, gid) in enumerate(marks):
        if gid in seen:
            continue
        seen.add(gid)
        nxt = marks[i + 1][0] if i + 1 < len(marks) else len(scope)
        title = ''
        t = re.search(r'<div class="title">\s*<span>([^<]*)</span>', scope[max(0, pos - 900):pos])
        if t:
            title = bd.clean(t.group(1))
        rows, names = [], set()
        for blk in re.split(r'<div class="rank-row', scope[pos:nxt])[1:]:
            def cell(cls):
                mm = re.search(r'class="rank-col ' + cls + r'[^"]*">(.*?)</div>', blk, re.S)
                return bd.clean(mm.group(1)) if mm else ''
            team, rank = cell('name'), cell('number')
            if not team or not re.match(r'^\d+$', rank) or team in names:
                continue
            names.add(team)
            crest = re.search(r'<img src="([^"]+)"', blk)
            tid = re.search(r'/team/(\d+)/', blk)
            rows.append({'rank': rank, 'team': team, 'img': crest.group(1) if crest else '',
                         'tid': tid.group(1) if tid else '',
                         'p': cell('played'), 'w': cell('win'), 'd': cell('equal'),
                         'l': cell('lose'), 'gd': cell('diff'), 'pts': cell('points')})
        if crests:
            bd.crest_fill(rows, crests)
        if rows:
            out.append({'group': title, 'rows': rows})
    return out


def build(key):
    cfg = LEAGUES[key]
    cid, slug, name = cfg['cid'], cfg['slug'], cfg['name']
    crests = bd.crest_store()
    h = bd.get('championship/%s/%s' % (cid, slug))
    if not h:
        print('%s: the source returned nothing for %s/%s' % (key, cid, slug))
        return 1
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
        if cid_row and cid_row != str(cid):
            continue
        if not cid_row and not re.match(r'^الجولة\s*\d+$', str(m.get('round') or '')):
            continue
        item = {'id': m['id'], 'home': m['home'], 'away': m['away'],
                'hi': m['hi'], 'ai': m['ai'], 'date': m.get('date') or '',
                'round': m.get('round') or '', 'comp': key}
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

    bd.COMPS[key] = (cid, slug)
    sc = bd.scorers(key)
    if cfg.get('zones'):
        groups = table_zones(cid, slug, crests)
        tbl = [r for g in groups for r in g['rows']]
        table_block = {'name': name, 'groups': groups, 'highlight': ''} if groups else None
    else:
        tbl = table(cid, slug, crests, name, cfg.get('cap', 20))
        table_block = {'name': name, 'rows': tbl, 'highlight': ''} if tbl else None
    badge = badge_from(h, cfg['badge'])

    # a knockout competition prints a status chip inside the name cell ("تأهل رسمياً"),
    # which is not part of the club's name
    for r in (tbl or []):
        r['team'] = re.sub(r'\s*(تأهل رسمياً|تأهل|وداع|خرج من البطولة|متأهل)\s*$', '', r.get('team') or '')

    payload = {'key': key, 'name': name, 'crest': badge,
               'upcoming': up, 'finished': fin,
               'table': table_block,
               'scorers': sc, 'news': [], 'transfers': []}
    os.makedirs(OUTDIR, exist_ok=True)
    json.dump(payload, io.open(os.path.join(OUTDIR, key + '.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, separators=(',', ':'))

    old = io.open(INDEX, encoding='utf-8').read() if os.path.exists(INDEX) else ''
    idx = {}
    if old:
        try:
            idx = json.loads(old[old.index('{'):old.rindex('}') + 1])
        except Exception:
            idx = {}
    idx[key] = {'n': name, 'c': badge, 'f': key + '.json'}
    io.open(INDEX, 'w', encoding='utf-8').write(
        'window.ZCOMPS=%s;\n' % json.dumps(idx, ensure_ascii=False, separators=(',', ':')))

    print('%s %s badge=%s upcoming=%d finished=%d table=%d scorers=%d'
          % (key, name, 'yes' if badge else 'no', len(up), len(fin), len(tbl), len(sc)))
    if up:
        print('  first fixture:', up[0]['date'], up[0]['time'], up[0]['home'], 'x', up[0]['away'])
    if fin:
        print('  last result:', fin[0]['date'], fin[0]['home'], fin[0]['score'], fin[0]['away'])
    if tbl:
        print('  table top:', tbl[0]['rank'], tbl[0]['team'], tbl[0]['pts'])
    if sc:
        print('  top scorer:', sc[0].get('player'), sc[0].get('goals'))
    return 0


def main():
    which = (sys.argv[1] if len(sys.argv) > 1 else 'all')
    keys = list(LEAGUES) if which == 'all' else [which]
    for k in keys:
        if k not in LEAGUES:
            print('unknown league', k)
            return 2
        build(k)
    return 0


if __name__ == '__main__':
    sys.exit(main())
