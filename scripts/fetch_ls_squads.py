#!/usr/bin/env python3
"""The source's own club squad page, for the clubs whose lineups never reached us.

livescore publishes a squad page per team: name, shirt number, position group and the player id
that opens his own page. The team id comes from the scoreboards we already hold, matched by crest,
so no club is guessed by name. A club the source has no squad page for is reported, never filled
from another source or another club.
"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36'
LS = 'https://storage.lsmedia1.com/images/team/high/'
POS = {'goalkeeper': 'حارس مرمى', 'defender': 'مدافع', 'midfielder': 'لاعب خط وسط',
       'attacker': 'مهاجم', 'forward': 'مهاجم'}


def load(p, d=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return d


def save(p, o):
    tmp = p + '.tmp'
    json.dump(o, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    os.replace(tmp, p)


def get(url, timeout=25):
    return subprocess.run(['curl', '-s', '-L', '-m', str(timeout), '-H', 'User-Agent: ' + UA, url],
                          capture_output=True, text=True).stdout or ''


def js(p):
    try:
        return json.loads(re.search(r'=\s*(\{.*\})', open(p, encoding='utf-8').read(), re.S).group(1))
    except Exception:
        return {}


def main():
    idx = js(os.path.join(DATA, 'teams.js'))
    crests = js(os.path.join(DATA, 'team_index.js')).get('crests') or {}
    # the source's own team id, from the scoreboards we hold, matched by crest
    tid = {}
    boards = os.path.join(DATA, 'ls_boards')
    for fn in os.listdir(boards):
        b = load(os.path.join(boards, fn), {})
        for side in ('T1', 'T2'):
            for t in (b.get(side) or []):
                img, i = t.get('Img') or '', str(t.get('ID') or '')
                club = crests.get(LS + img) if img else ''
                if club and i and club not in tid:
                    tid[club] = i
    # the map built from the source's match days fills in the clubs no board ever mentioned
    for club, v in (load(os.path.join(DATA, 'ls_team_ids.json'), {}) or {}).items():
        if club in idx and club not in tid and v.get('id'):
            tid[club] = str(v['id'])
    need = []
    for k, e in idx.items():
        d = load(os.path.join(DATA, 'teams', e.get('f') or ''), {})
        if not [x for x in (d.get('squad') or []) if x.get('name')]:
            need.append(k)
    print('clubs without a squad:', len(need), '| known source ids:', len(tid))

    made = {}
    missing = []
    def one(club):
        i = tid.get(club)
        if not i:
            return (club, 0, 'no source id')
        # the Arabic locale is the one that names players in Arabic, which is what the squad list
        # prints; the English page gives Latin names the page has to drop
        h = get('https://www.livescore.com/ar/football/team/x/%s/squad/' % i)
        m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', h, re.S)
        if not m:
            return (club, 0, 'no page')
        try:
            sq = json.loads(m.group(1))['props']['pageProps']['initialData']['squad']
        except Exception:
            return (club, 0, 'no squad data')
        rows = []
        for key, label in POS.items():
            for p in (sq.get(key) or []):
                pid = str(p.get('id') or '')
                if not pid.isdigit():
                    continue
                rows.append({'id': 'ls-' + pid, 'name': p.get('name') or '',
                             'num': str(p.get('shirtNumber') or ''),
                             'pos': label, 'img': '', 'nat': p.get('countryName') or ''})
        if not rows:
            return (club, 0, 'empty squad')
        return (club, rows, 'ok')

    with ThreadPoolExecutor(max_workers=4) as ex:
        for club, rows, why in ex.map(one, need):
            if why != 'ok':
                missing.append((club, why))
                continue
            made[club] = rows

    # write the squad onto the club file and give every player his own file
    for club, rows in made.items():
        e = idx[club]
        p = os.path.join(DATA, 'teams', e['f'])
        d = load(p, {})
        d['squad'] = sorted(rows, key=lambda x: (x['num'].zfill(3) if x['num'] else '999', x['name']))
        d['squadSrc'] = 'livescore club squad page'
        save(p, d)
        for r in rows:
            pf = os.path.join(DATA, 'players', r['id'] + '.json')
            old = load(pf)
            if old and (old.get('team') or '') == club:
                continue
            base = old or {}
            base.update({'id': r['id'], 'name': r['name'] or base.get('name') or '', 'team': club,
                         'num': r['num'] or base.get('num') or '',
                         'position': r['pos'] or base.get('position') or '',
                         'nat': r['nat'] or base.get('nat') or ''})
            base['src'] = base.get('src') or 'livescore squad page'
            save(pf, base)
    print('clubs filled:', len(made), 'players:', sum(len(v) for v in made.values()))
    print('not filled:', len(missing))
    for c, w in missing:
        print('  ', c, '-', w)
    return 0


if __name__ == '__main__':
    sys.exit(main())
