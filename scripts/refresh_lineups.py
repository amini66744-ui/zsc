#!/usr/bin/env python3
"""Rebuild the static lineup files from the source, keeping what we already have."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_data as B

fixtures = []
for name, status in (('results.json', '4'), ('matches.json', '0')):
    try:
        d = json.load(open(os.path.join(B.DATA, name), encoding='utf-8'))
    except Exception:
        continue
    for m in d.get('matches', []):
        if m.get('id'):
            fixtures.append({'id': m['id'], 'date': m.get('date', ''), 'status': status})
ids = B.build_lineups(fixtures, {})
print('lineups stored', len(ids))
B.build_lastxi()
