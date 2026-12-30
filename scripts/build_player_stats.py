#!/usr/bin/env python3
"""Season numbers for the players the app links to, for every league we carry.

The source publishes one card per player, at a URL whose slug it ignores: any text works, only
the id matters. This script finds the id from the source's own lineups (which is also where our
squads and expected XIs come from), then writes the numbers the card carries into
data/players/<our id>.json - the same file player.html already reads.

Only fields the source returns are written. A player it has no card for keeps his old file.
"""
import json
import os
import re
import subprocess
import sys
import time
import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
PLAYERS = os.path.join(DATA, 'players')
IDS = os.path.join(DATA, 'player_lsids.json')
CAIRO = datetime.timezone(datetime.timedelta(hours=2))
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36'
CARD = 'https://www.livescore.com/ar/season-stats/x/%s/'
CREST = 'https://storage.lsmedia1.com/images/team/high/'
FLAG = 'https://storage.lsmedia1.com/images/flag/'
STAT_KEYS = {'مباريات': 'المشاركات', 'الأهداف': 'عدد الأهداف', 'مساعدات': 'تمريرات حاسمة'}
BATCH = int(os.environ.get('BATCH', '120'))


def nk(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    s = re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def load(p, d):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return d


def save(p, o):
    tmp = p + '.tmp'
    json.dump(o, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    os.replace(tmp, p)


def curl(url, timeout=25):
    return subprocess.run(['curl', '-s', '-L', '-m', str(timeout), '-H', 'User-Agent: ' + UA, url],
                          capture_output=True, text=True).stdout or ''


def eids():
    out = set()
    for v in (load(os.path.join(DATA, 'lsmap.json'), {}).get('pairs') or {}).values():
        if v.get('eid'):
            out.add(str(v['eid']))
    for m in (load(os.path.join(DATA, 'cl_fixtures.json'), {}).get('matches') or []):
        if m.get('eid'):
            out.add(str(m['eid']))
    return sorted(out)


def harvest_ids(store):
    """name -> source player id, from the source's own lineups."""
    done = set(store.get('_eids') or [])
    added = 0
    for eid in eids():
        if eid in done:
            continue
        raw = curl('https://prod-public-api.livescore.com/v1/api/app/lineups/soccer/%s?locale=ar' % eid, 15)
        try:
            d = json.loads(raw)
        except Exception:
            d = {}
        for t in d.get('Lu', []):
            for p in t.get('Ps', []):
                ln, pid = p.get('Ln'), p.get('Pid')
                if ln and pid and str(pid).isdigit():
                    store.setdefault(nk(ln), str(pid))
                    added += 1
        done.add(eid)
        if added and len(done) % 40 == 0:
            store['_eids'] = sorted(done)
            save(IDS, store)
    store['_eids'] = sorted(done)
    save(IDS, store)
    return added


def card(pid):
    html = curl(CARD % pid, 30)
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(1))
    except Exception:
        return None
    ipd = ((d.get('props') or {}).get('pageProps') or {}).get('initialPlayerData') or {}
    pl = ipd.get('player') or {}
    if not pl.get('fullName') and not pl.get('lastName'):
        return None
    out = {}
    stats = {}
    for g in (ipd.get('leagueStat') or []):
        for kv in (g.get('stats') or []):
            key = STAT_KEYS.get((kv.get('name') or '').strip())
            if key and kv.get('value') not in (None, ''):
                stats[key] = str(kv['value'])
    if stats:
        out['stats'] = stats
    if pl.get('shirtNumber'):
        out['num'] = str(pl['shirtNumber'])
    if pl.get('position'):
        out['position'] = pl['position']
    if pl.get('height'):
        out['height'] = str(pl['height']) + ' سم'
    bd = pl.get('birthDate')
    if bd:
        try:
            dt = datetime.datetime.fromtimestamp(int(bd), CAIRO)
            out['dob'] = dt.strftime('%Y-%m-%d')
            today = datetime.datetime.now(CAIRO)
            age = today.year - dt.year - (1 if (today.month, today.day) < (dt.month, dt.day) else 0)
            if 10 < age < 60:
                out['age'] = str(age) + ' سنة'
        except Exception:
            pass
    if pl.get('countryFlagSlug'):
        out['flag'] = FLAG + pl['countryFlagSlug']
    clubs = []
    for t in (ipd.get('careerTeams') or []):
        nm = t.get('name') or ''
        if nm:
            clubs.append(nm)
    if clubs:
        out['clubs'] = clubs[:8]
    out['ls'] = pid
    return out


def main():
    store = load(IDS, {})
    if len(store) < 200:
        print('harvesting ids:', harvest_ids(store))
    index = {k: v for k, v in store.items() if k != '_eids'}
    print('source ids known', len(index))
    files = [f for f in os.listdir(PLAYERS) if f.endswith('.json')]
    todo = []
    for f in files:
        p = load(os.path.join(PLAYERS, f), {})
        if not p or p.get('totals') or p.get('ls'):
            continue
        key = nk(p.get('name'))
        pid = index.get(key)
        if not pid:
            parts = re.split(r'[،,]', p.get('name') or '')
            if len(parts) == 2:
                pid = index.get(nk(parts[1] + ' ' + parts[0]))
            if not pid and len(key.split()) >= 2:
                # the source writes many players surname-first; try the surname alone
                tail = key.split()[-1]
                cands = [v for k, v in index.items() if k.split() and k.split()[-1] == tail]
                if len(cands) == 1:
                    pid = cands[0]
        if pid:
            todo.append((f, p, pid))
    print('players needing numbers', len(todo), 'of', len(files))
    made = 0
    for f, p, pid in todo[:BATCH]:
        c = card(pid)
        time.sleep(0.5)
        if not c or not c.get('stats'):
            continue
        p.update(c)
        p['comps'] = [{'name': p.get('comp') or 'الدوري', 'stats': c['stats']}]
        p['totals'] = dict(c['stats'])
        p['statsSrc'] = CARD % pid
        p['fetched'] = datetime.datetime.now(CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00')
        save(os.path.join(PLAYERS, f), p)
        made += 1
        if made % 20 == 0:
            print('  wrote', made)
    print('written', made)
    return 0


if __name__ == '__main__':
    sys.exit(main())
