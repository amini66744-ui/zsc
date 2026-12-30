#!/usr/bin/env python3
"""Rewrite data/scorers.json only, keeping the player photo the source ships for each row."""
import json, os, sys, datetime
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_data as B

stamp = datetime.datetime.now(B.CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00')
path = os.path.join(B.DATA, 'scorers.json')
old = {}
if os.path.exists(path):
    try:
        old = json.load(open(path, encoding='utf-8'))
    except Exception:
        old = {}

out = {'updated': stamp}
for key in ('lge', 'acl', 'conf'):
    rows = B.scorers(key)
    if rows:
        out[key] = rows
        print(key, len(rows), 'rows,', sum(1 for r in rows if r.get('img')), 'with photos')
    else:
        out[key] = old.get(key, [])
        print(key, 'fetch empty, kept previous', len(out[key]))
json.dump(out, open(path, 'w'), ensure_ascii=False, indent=0)
print('wrote', path)
