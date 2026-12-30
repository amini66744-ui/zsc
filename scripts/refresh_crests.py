#!/usr/bin/env python3
"""Rebuild data/standings.json (tables + crests) without touching the match data."""
import json, os, sys, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_data as B

stamp = datetime.datetime.now(B.CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00')
crests = B.crest_store()
st = {'updated': stamp, 'league': B.league_table(crests),
      'acl': B.group_tables('acl', crests), 'conf': B.group_tables('conf', crests),
      'crests': crests}
B.crest_save(crests)
path = os.path.join(B.DATA, 'standings.json')
old = {}
try:
    old = json.load(open(path, encoding='utf-8'))
except Exception:
    pass
for key in ('league', 'acl', 'conf'):
    if not st[key]:
        st[key] = old.get(key, [])
        print(key, 'fetch empty, kept previous')
if not st['crests']:
    st['crests'] = old.get('crests', {})
json.dump(st, open(path, 'w'), ensure_ascii=False, indent=0)
rows = [r for k in ('league',) for r in st[k]] + [r for k in ('acl', 'conf') for g in st[k] for r in g['rows']]
print('teams', len(rows), 'rows,', sum(1 for r in rows if r.get('img')), 'with crests,',
      len(st['crests']), 'crests remembered')
