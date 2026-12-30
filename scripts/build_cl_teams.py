#!/usr/bin/env python3
"""Team pages for the Champions League clubs.

The source has no team endpoint, so a club page is assembled from what it does publish: the
competition's fixtures (data/cl_fixtures.json) for the club's matches, the published lineups of
those matches for the squad, and the competition table for its position. Only the 36 clubs in the
Champions League are touched; the competitions the app already carries keep their own files.

Written in the shape team.html reads, and registered in data/teams.js under the club's name.
"""
import datetime
import hashlib
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
TEAMS = os.path.join(DATA, 'teams')
CAIRO = datetime.timezone(datetime.timedelta(hours=2))
LINEUPS = 'https://prod-public-api.livescore.com/v1/api/app/lineups/soccer/%s?locale=ar'


def get(url, timeout=25):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Linux; Android 13)'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8', 'ignore'))


def nk(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    return re.sub(r'\s+', ' ', s).strip()


def main():
    fx = json.load(open(os.path.join(DATA, 'cl_fixtures.json'), encoding='utf-8'))['matches']
    try:
        tbl = json.load(open(os.path.join(DATA, 'ls_tables.json'), encoding='utf-8'))
        cl_table = ((tbl.get('comps') or {}).get('cl') or {}).get('table') or []
    except Exception:
        cl_table = []
    reg_path = os.path.join(DATA, 'teams.js')
    src = open(reg_path, encoding='utf-8').read()
    i, j = src.find('{'), src.rfind('}')
    reg = json.loads(src[i:j + 1]) if i >= 0 and j > i else {}

    clubs = {}
    for m in fx:
        for side in ('home', 'away'):
            clubs.setdefault(nk(m[side]), {'name': m[side], 'crest': m['hi' if side == 'home' else 'ai'],
                                           'matches': []})['matches'].append(m)

    done = 0
    for key, club in clubs.items():
        name = club['name']
        ms = sorted(club['matches'], key=lambda x: x['date'])
        upcoming, finished = [], []
        for m in ms:
            row = {'id': m['id'], 'comp': 'cl', 'compName': 'دوري أبطال أوروبا',
                   'round': m.get('round') or '', 'date': m['date'], 'time': m['time'],
                   'home': m['home'], 'away': m['away'], 'hi': m['hi'], 'ai': m['ai']}
            (finished if m.get('eps') == 'FT' else upcoming).append(row)

        # the squad: everyone the source listed for this club in its matches here
        squad, seen = [], set()
        for m in reversed(ms):
            if m.get('eps') != 'FT':
                continue
            try:
                d = get(LINEUPS % m['id'])
            except Exception:
                continue
            side = 1 if nk(m['home']) == key else 2
            blocks = []
            for b in (d.get('Lu') or []):
                if str(b.get('Tnb')) == str(side):
                    blocks.append(b)
            for b in blocks:
                for p in b.get('Ps') or []:
                    nm = (p.get('Ln') or p.get('Snm') or '').strip()
                    if not nm or nk(nm) in seen:
                        continue
                    seen.add(nk(nm))
                    squad.append({'id': '', 'name': nm, 'num': str(p.get('Snu') or ''),
                                  'pos': p.get('Pon') or '', 'img': '', 'nat': '', 'value': ''})
            if len(squad) >= 24:
                break

        row = None
        for r in cl_table:
            if nk(r.get('name')) == key:
                row = r
                break
        stats = {}
        if row:
            stats = {'p': row.get('played'), 'w': row.get('won'), 'd': row.get('drawn'),
                     'l': row.get('lost'), 'gf': row.get('gf'), 'ga': row.get('ga'),
                     'pts': row.get('points')}
        table = {'name': 'دوري أبطال أوروبا', 'rows': [
            {'rank': str(r.get('rank')), 'team': r.get('name'), 'img': r.get('img'),
             'p': r.get('played'), 'w': r.get('won'), 'd': r.get('drawn'), 'l': r.get('lost'),
             'gd': r.get('gd'), 'pts': r.get('points')} for r in cl_table]}

        doc = {'name': name, 'crest': club['crest'], 'country': '', 'upcoming': upcoming[:20],
               'finished': finished[-20:], 'squad': squad, 'stats': stats, 'table': table,
               'news': [], 'src': 'ls',
               'fetched': datetime.datetime.now(CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00')}
        fname = hashlib.md5(('cl:' + name).encode('utf-8')).hexdigest()[:10] + '.json'
        json.dump(doc, open(os.path.join(TEAMS, fname), 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=0)
        reg[name] = {'c': club['crest'], 'f': fname}
        done += 1
        print('ok', name, '| squad', len(squad), '| up', len(upcoming), '| fin', len(finished))

    open(reg_path, 'w', encoding='utf-8').write(
        'window.ZTEAMS=' + json.dumps(reg, ensure_ascii=False) + ';\n')
    print('clubs written', done, '| registry entries', len(reg))
    return 0


if __name__ == '__main__':
    sys.exit(main())
