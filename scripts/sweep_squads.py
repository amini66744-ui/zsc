#!/usr/bin/env python3
"""Every club's squad, as the source publishes it.

The source renders a club's squad in the browser from one call of its own:
get_players_team?team=<id>, which answers with the goalkeeper, defence, midfield and attack
groups plus the coach. Each player arrives with his shirt number, position, age, nationality,
photo, injury state and his own page link.

This finds each club's source id on the competition pages the app already reads, asks for that
club's squad, writes it into data/teams/<file>.json and writes or updates the player's own file
in data/players/<id>.json so the stats sweep and the player page have him. A club the source has
no squad for keeps the squad it already had.

Usage: python3 scripts/sweep_squads.py [--force] [--limit N]
"""
import io
import json
import os
import re
import sys
import time
import datetime
import glob
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import build_data as bd  # noqa: E402

DATA = os.path.join(ROOT, 'data')
TEAMS = os.path.join(DATA, 'teams')
PLAYERS = os.path.join(DATA, 'players')
CACHE = '/tmp/zsc-squad-cache'
CAIRO = datetime.timezone(datetime.timedelta(hours=2))
FRESH_HOURS = 12

CHAMPS = {'lge': '58553', 'cup': '58881', 'lc': '560100', 'acl': '77783', 'conf': '76684',
          'super': '34290', 'epl': '6811', 'seriea': '3734', 'laliga': '1933',
          'cl': '12048', 'saudi': '7167'}
GROUPS = ['G', 'D', 'M', 'F']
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


def nk(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)).strip()


def club_ids():
    """club name -> source team id, read off the competition pages the app already carries."""
    out = {}
    for key, cid in CHAMPS.items():
        h = bd.get('championship/%s/x' % cid)
        for m in re.finditer(r'home_name="([^"]*)"[^>]*away_name="([^"]*)"[^>]*match_id="\d+"[^>]*'
                             r'home_link="[^"]*/team/(\d+)/[^"]*"[^>]*away_link="[^"]*/team/(\d+)/', h):
            hn, an, hi, ai = m.group(1), m.group(2), m.group(3), m.group(4)
            for nm, i in ((hn, hi), (an, ai)):
                nm = bd.clean(nm)
                if nm and nm not in out:
                    out[nm] = i
    return out


def squad(tid, force=False):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, str(tid) + '.json')
    if not force and os.path.exists(p) and time.time() - os.path.getmtime(p) < FRESH_HOURS * 3600:
        return load(p, {})
    url = 'https://www.ysscores.com/ar/get_players_team?team=%s&cb=%d' % (tid, int(time.time() * 1000))
    raw = bd.subprocess.run(['curl', '-s', '-L', '-m', '30', '-H', 'User-Agent: ' + UA,
                             '-H', 'Referer: https://www.ysscores.com/ar/team/%s/x' % tid, url],
                            capture_output=True, text=True).stdout or ''
    try:
        d = json.loads(raw)
    except Exception:
        d = {}
    if d:
        io.open(p, 'w', encoding='utf-8').write(json.dumps(d, ensure_ascii=False))
    return d


def player_row(pl, group):
    return {'id': str(pl.get('row_id') or ''),
            'name': bd.clean(pl.get('title') or ''),
            'num': str(pl.get('player_number') or ''),
            'pos': bd.clean(pl.get('position') or ''),
            'img': pl.get('image') or '',
            'nat': bd.clean(((pl.get('countries') or [{}])[0] or {}).get('title') or ''),
            'age': str(pl.get('age') or ''),
            'inj': (pl.get('injury') or {}).get('title') or '',
            'grp': group,
            'link': pl.get('link') or ''}


def main():
    args = sys.argv[1:]
    force = '--force' in args
    limit = 0
    for i, a in enumerate(args):
        if a == '--limit' and i + 1 < len(args):
            limit = int(args[i + 1])
    ids = club_ids()
    print('clubs named on the competition pages:', len(ids), flush=True)
    A = load(os.path.join(DATA, 'team_alias.js'), {})
    raw = io.open(os.path.join(DATA, 'team_alias.js'), encoding='utf-8').read()
    try:
        A = json.loads(raw.split('=', 1)[1].rstrip().rstrip(';'))
    except Exception:
        A = {}
    norm = {nk(k): v for k, v in ids.items()}
    files = sorted(glob.glob(os.path.join(TEAMS, '*.json')))
    if limit:
        files = files[:limit]
    done = {'ok': 0, 'none': 0, 'noid': 0}
    missing = []

    def work(path):
        t = load(path, {})
        name = t.get('name') or ''
        tid = ids.get(name) or ids.get(A.get(name, '')) or norm.get(nk(name)) or norm.get(nk(A.get(name, '')))
        if not tid:
            return ('noid', name, 0)
        d = squad(tid, force)
        rows = []
        for g in GROUPS:
            grp = d.get(g) or {}
            items = grp.values() if isinstance(grp, dict) else (grp or [])
            for pl in items:
                if isinstance(pl, dict) and pl.get('row_id'):
                    rows.append(player_row(pl, g))
        if not rows:
            return ('none', name, 0)
        rows.sort(key=lambda r: (GROUPS.index(r['grp']),
                                 int(r['num']) if r['num'].isdigit() else 99, r['name']))
        t['squad'] = rows
        t['squadAt'] = datetime.datetime.now(CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00')
        t['srcId'] = str(tid)
        co = d.get('coach') or {}
        if co.get('title'):
            t['coach'] = {'name': bd.clean(co.get('title')), 'img': co.get('image') or '',
                          'link': co.get('link') or ''}
        if not t.get('crest'):
            for r in rows:
                pass
        save(path, t)
        # the player's own file, so his page and his numbers exist
        for r in rows:
            if not r['id']:
                continue
            pp = os.path.join(PLAYERS, r['id'] + '.json')
            old = load(pp, {})
            old.update({'id': r['id'], 'name': r['name'] or old.get('name', ''),
                        'team': name, 'num': r['num'] or old.get('num', ''),
                        'position': r['pos'] or old.get('position', ''),
                        'img': r['img'] or old.get('img', ''),
                        'link': r['link'] or old.get('link', '')})
            if r['nat']:
                old['nat'] = r['nat']
            if r['age']:
                old['age'] = r['age']
            save(pp, old)
        return ('ok', name, len(rows))

    with ThreadPoolExecutor(max_workers=6) as ex:
        for n, (st, name, cnt) in enumerate(ex.map(work, files), 1):
            done[st] += 1
            if st == 'noid':
                missing.append(name)
            if n % 50 == 0:
                print('%d/%d squads=%d empty=%d noid=%d' % (n, len(files), done['ok'], done['none'], done['noid']),
                      flush=True)
    print('finished squads=%d empty=%d noid=%d' % (done['ok'], done['none'], done['noid']), flush=True)
    if missing:
        print('no source id for %d clubs: %s' % (len(missing), ', '.join(missing[:40])), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
