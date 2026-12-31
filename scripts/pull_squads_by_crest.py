#!/usr/bin/env python3
"""Every club's squad, matched to the club by its crest and never by its name.

Egyptian and Saudi clubs share names - الأهلي, الاتحاد, الهلال, النصر - so a name key puts one
club's players on another club's page. The crest does not collide. This builds, per competition,
the source's own (crest -> club id) index, reads each club's crest off its own fixtures, and asks
the source for that club's squad only when the crest points at exactly one club. A club whose
crest matches nothing keeps the squad it already had rather than risk another club's players.

Writes data/teams/<file>.json (squad, coach, srcId) and data/players/<id>.json (his club, number,
position, photo and page link).

Usage: python3 scripts/pull_squads_by_crest.py [--force] [--limit N]
"""
import io
import json
import os
import re
import sys
import time
import glob
import subprocess
import datetime
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'data')
TEAMS = os.path.join(DATA, 'teams')
PLAYERS = os.path.join(DATA, 'players')
CACHE = '/tmp/zsc-squad-cache'
CAIRO = datetime.timezone(datetime.timedelta(hours=2))
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36'
CHAMPS = {'lge': '58553', 'cup': '58881', 'lc': '560100', 'acl': '77783', 'conf': '76684',
          'super': '34290', 'epl': '6811', 'seriea': '3734', 'laliga': '1933',
          'cl': '12048', 'saudi': '7167'}
GROUPS = ['G', 'D', 'M', 'F']


def load(p, d=None):
    try:
        return json.load(io.open(p, encoding='utf-8'))
    except Exception:
        return d if d is not None else {}


def save(p, o):
    tmp = p + '.tmp'
    json.dump(o, io.open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    os.replace(tmp, p)


def ckey(u):
    m = re.search(r'/teams/\d+/(\d+)\.png', str(u or ''))
    return m.group(1) if m else ''


def clean(t):
    return re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', t or '')).strip()


def comp_index():
    """competition -> {crest id: club id}, read off that competition's own page."""
    idx = {}
    for key, cid in CHAMPS.items():
        h = subprocess.run(['curl', '-s', '-L', '-m', '30', '-A', UA,
                            'https://www.ysscores.com/ar/championship/%s/x' % cid],
                           capture_output=True, text=True).stdout or ''
        m = {}
        for a in re.finditer(r'<a [^>]*match_id="\d+"[^>]*>', h):
            tag = a.group(0)
            for side in ('home', 'away'):
                lk = re.search(side + r'_link="[^"]*/team/(\d+)/', tag)
                im = re.search(side + r'_image="([^"]*)"', tag)
                if lk and im and ckey(im.group(1)):
                    m[ckey(im.group(1))] = lk.group(1)
        idx[key] = m
        print('%s: %d clubs' % (key, len(m)), flush=True)
    return idx


def squad(tid, force=False):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, str(tid) + '.json')
    if not force and os.path.exists(p) and time.time() - os.path.getmtime(p) < 12 * 3600:
        return load(p, {})
    url = 'https://www.ysscores.com/ar/get_players_team?team=%s&cb=%d' % (tid, int(time.time() * 1000))
    raw = subprocess.run(['curl', '-s', '-L', '-m', '30', '-A', UA,
                          '-H', 'Referer: https://www.ysscores.com/ar/team/%s/x' % tid, url],
                         capture_output=True, text=True).stdout or ''
    try:
        d = json.loads(raw)
    except Exception:
        d = {}
    if d:
        io.open(p, 'w', encoding='utf-8').write(json.dumps(d, ensure_ascii=False))
    return d


def own_crests(t):
    """The crests this club itself wears in its own fixtures - never another club's."""
    c = {}
    for sec in ('upcoming', 'finished'):
        for m in (t.get(sec) or []):
            if m.get('home') and m.get('hi'):
                c[ckey(m['hi'])] = c.get(ckey(m['hi']), 0) + 1
            if m.get('away') and m.get('ai'):
                c[ckey(m['ai'])] = c.get(ckey(m['ai']), 0) + 1
    return [k for k, v in sorted(c.items(), key=lambda x: -x[1]) if k]


def main():
    force = '--force' in sys.argv
    idx = comp_index()
    files = sorted(glob.glob(os.path.join(TEAMS, '*.json')))
    res = {'ok': 0, 'unresolved': 0, 'empty': 0}

    def work(path):
        t = load(path, {})
        crests = own_crests(t)
        if t.get('crest'):
            crests.insert(0, ckey(t['crest']))
        tid = ''
        for cr in crests:
            if not cr:
                continue
            hits = {idx[k][cr] for k in idx if cr in idx[k]}
            if len(hits) == 1:
                tid = hits.pop()
                break
            if len(hits) > 1:
                return ('unresolved', path)
        if not tid:
            return ('unresolved', path)
        d = squad(tid, force)
        rows = []
        for g in GROUPS:
            grp = d.get(g) or {}
            items = grp.values() if isinstance(grp, dict) else (grp or [])
            for pl in items:
                if isinstance(pl, dict) and pl.get('row_id'):
                    rows.append({'id': str(pl['row_id']), 'name': clean(pl.get('title')),
                                 'num': str(pl.get('player_number') or ''),
                                 'pos': clean(pl.get('position')), 'img': pl.get('image') or '',
                                 'nat': clean(((pl.get('countries') or [{}])[0] or {}).get('title')),
                                 'age': str(pl.get('age') or ''),
                                 'grp': g, 'link': pl.get('link') or ''})
        if not rows:
            return ('empty', path)
        rows.sort(key=lambda r: (GROUPS.index(r['grp']),
                                 int(r['num']) if r['num'].isdigit() else 99, r['name']))
        t['squad'] = rows
        t['srcId'] = str(tid)
        t['squadAt'] = datetime.datetime.now(CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00')
        co = d.get('coach') or {}
        if co.get('title'):
            t['coach'] = {'name': clean(co.get('title')), 'img': co.get('image') or '',
                          'link': co.get('link') or ''}
        save(path, t)
        for r in rows:
            pp = os.path.join(PLAYERS, r['id'] + '.json')
            old = load(pp, {})
            old.update({'id': r['id'], 'name': r['name'] or old.get('name', ''),
                        'team': t.get('name') or old.get('team', ''),
                        'num': r['num'] or old.get('num', ''),
                        'position': r['pos'] or old.get('position', ''),
                        'img': r['img'] or old.get('img', ''),
                        'link': r['link'] or old.get('link', '')})
            if r['nat']:
                old['nat'] = r['nat']
            save(pp, old)
        return ('ok', path)

    with ThreadPoolExecutor(max_workers=8) as ex:
        for n, (st, path) in enumerate(ex.map(work, files), 1):
            res[st] += 1
            if n % 60 == 0:
                print('%d/%d squads=%d unresolved=%d empty=%d'
                      % (n, len(files), res['ok'], res['unresolved'], res['empty']), flush=True)
    print('done squads=%d unresolved=%d empty=%d' % (res['ok'], res['unresolved'], res['empty']), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
