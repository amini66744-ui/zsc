#!/usr/bin/env python3
"""League tables and top scorers from livescore, for the competitions this app carries.

Two calls per competition, both public and keyless:
  - the league table: .../competition/{CompId}/leagueTable?locale=ar
  - the player stats page, which carries the top scorers inside its __NEXT_DATA__

The output is a small file the pages read on open, so the table is never a day old: the pages
fetch it with a short cache key, and this script is re-run by the refresh job.
"""
import datetime
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
CAIRO = datetime.timezone(datetime.timedelta(hours=2))
TABLE_API = 'https://prod-cdn-public-api.lsmedia1.com/v1/api/app/competition/%s/leagueTable?locale=ar'
STATS_PAGE = 'https://www.livescore.com/ar/kurat-alqadam/%s/stats/'
CREST = 'https://storage.lsmedia1.com/images/team/high/'

# the competitions we carry that livescore also carries, by its own ids
COMPS = {
    'epl': {'cid': '65', 'path': 'anjltra/premier-league', 'name': 'الدوري الإنجليزي الممتاز'},
    'cl': {'cid': '60', 'path': 'awrwba/champions-league', 'name': 'دوري أبطال أوروبا'},
    'seriea': {'cid': '77', 'path': 'aytalya/serie-a', 'name': 'الدوري الإيطالي'},
    'laliga': {'cid': '75', 'path': 'asbanya/laliga', 'name': 'الدوري الإسباني'},
}


def curl(url, timeout=30):
    r = subprocess.run(['curl', '-s', '-L', '-m', str(timeout), url], capture_output=True, text=True)
    return r.stdout or ''


def jina(url, timeout=40):
    r = subprocess.run(['curl', '-s', '-L', '-m', str(timeout), '-H', 'X-Return-Format: html',
                        'https://r.jina.ai/' + url], capture_output=True, text=True)
    return r.stdout or ''


def table_for(cid):
    raw = curl(TABLE_API % cid)
    try:
        d = json.loads(raw)
    except Exception:
        return [], ''
    out, name = [], ''
    for st in d.get('Stages') or []:
        name = name or st.get('Snm') or ''
        for L in (st.get('LeagueTable') or {}).get('L') or []:
            for t in L.get('Tables') or []:
                if t.get('LTT') not in (1, '1'):
                    continue          # the overall table, not the home/away splits
                for row in t.get('team') or []:
                    out.append({
                        'rank': row.get('rnk'),
                        'tid': str(row.get('Tid') or ''),
                        'name': row.get('Tnm') or row.get('NmEn') or '',
                        'played': row.get('pld'),
                        'won': row.get('win'),
                        'drawn': row.get('drw'),
                        'lost': row.get('lst'),
                        'gf': row.get('gf'),
                        'ga': row.get('ga'),
                        'gd': row.get('gd'),
                        'points': row.get('pts'),
                        'img': (CREST + row['Img']) if row.get('Img') else '',
                    })
                break
    out.sort(key=lambda r: (r.get('rank') or 99))
    return out, name


def scorers_for(path):
    html = jina(STATS_PAGE % path)
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        return [], {}
    try:
        d = json.loads(m.group(1))
    except Exception:
        return [], {}
    stats = ((d.get('props') or {}).get('pageProps') or {}).get('initialData', {}).get('stats') or []
    groups = {}
    for g in stats:
        rows = []
        for p in (g.get('players') or [])[:15]:
            rows.append({'rank': p.get('rank'), 'name': p.get('name'),
                         'id': ('ls-' + str(p.get('id'))) if p.get('id') else '',
                         'slug': p.get('slug') or '',
                         'team': p.get('teamName') or '',
                         # a scorer's picture is his face, never the club badge: the page looks
                         # his photo up in the local store, and a crest here would draw a wrong face
                         'img': '',
                         'stats': p.get('stats') or {}})
        groups[g.get('id')] = rows
    return groups.get('goals') or [], groups


def main():
    out = {'updated': datetime.datetime.now(CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00'), 'comps': {}}
    path = os.path.join(DATA, 'ls_tables.json')
    try:
        old = json.load(open(path, encoding='utf-8'))
    except Exception:
        old = {}
    for key, c in COMPS.items():
        table, name = table_for(c['cid'])
        goals, groups = scorers_for(c['path'])
        prev = (old.get('comps') or {}).get(key) or {}
        # never replace a good table with an empty read
        if not table:
            table = prev.get('table') or []
        if not goals:
            goals = prev.get('scorers') or []
        out['comps'][key] = {'name': name or c['name'], 'cid': c['cid'],
                             'table': table, 'scorers': goals,
                             'assists': groups.get('assist') or prev.get('assists') or []}
        print(key, 'table rows', len(table), '| scorers', len(goals),
              '| leader', (table[0]['name'] if table else '-'), (goals[0]['name'] if goals else '-'))
    json.dump(out, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('wrote', path)
    return 0


if __name__ == '__main__':
    sys.exit(main())
