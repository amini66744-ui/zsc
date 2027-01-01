#!/usr/bin/env python3
"""Link a scorer row to one of our players by his goals, when the letters cannot.

The two feeds spell some names in different scripts, so a name can never join them. The numbers
can: a row carries a club and a goal count for that competition, and our player files carry the
same figure per competition. A row is linked only when exactly one man in that club has that
exact goal count in that competition; two men with the same count, or none, leaves the row
neutral and is reported instead of guessed.
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'data')
TEAMS = os.path.join(DATA, 'teams')
PLAYERS = os.path.join(DATA, 'players')

COMPNAME = {
    'seriea': ('إيطالي',),
    'laliga': ('إسباني',),
    'cl': ('أبطال أوروبا',),
    'epl': ('إنجليزي',),
}


def load(p, d=None):
    try:
        return json.load(io.open(p, encoding='utf-8'))
    except Exception:
        return d if d is not None else {}


def goals_of(pl, needles):
    for c in (pl.get('comps') or []):
        nm = c.get('name') or ''
        if any(n in nm for n in needles):
            st = c.get('stats') or {}
            v = st.get('عدد الأهداف')
            if v is not None and str(v).strip().isdigit():
                return int(str(v).strip())
    return None


def main():
    aliases = load(os.path.join(DATA, 'club_aliases.json'), {})
    pages = {}
    for f in os.listdir(TEAMS):
        if f.endswith('.json'):
            t = load(os.path.join(TEAMS, f))
            if t.get('name'):
                pages[t['name']] = t
    tables = load(os.path.join(DATA, 'ls_tables.json')).get('comps') or {}
    out = {}
    report = []
    for key, comp in tables.items():
        needles = COMPNAME.get(key)
        if not needles:
            continue
        for r in (comp.get('scorers') or []):
            img = r.get('img') or ''
            if img.startswith('data/photos/') and os.path.exists(img):
                # the row already carries a face filed under its own id: keep that link, so a
                # live row with the same id finds the same face without any name comparison
                # a crop from the photo store is not trusted on its own: it is filed under a
                # name, and a name cannot prove the face. Only a tie to one of our own players,
                # whose squad photo the club page already shows, is used.
                # the goal count can still tie him to one of our own players, and his own squad
                # photo is the better face: it is the same picture the club page shows for him
                img = ''
            club = (r.get('team') or '').strip()
            club = aliases.get(club, club)
            page = pages.get(club)
            g = (r.get('stats') or {}).get('g')
            try:
                g = int(g)
            except Exception:
                report.append((key, r.get('name'), club, g, 'no goal count'))
                continue
            if not page:
                report.append((key, r.get('name'), club, g, 'no club page'))
                continue
            hits = []
            for s in (page.get('squad') or []):
                pl = load(os.path.join(PLAYERS, str(s.get('id')) + '.json'))
                if not pl:
                    continue
                if goals_of(pl, needles) == g and pl.get('img'):
                    hits.append((s.get('id'), pl.get('name'), pl.get('img')))
            if len(hits) == 1:
                out[str(r.get('id'))] = hits[0][2]
                report.append((key, r.get('name'), club, g, 'LINKED ' + str(hits[0][1])))
            else:
                report.append((key, r.get('name'), club, g, '%d candidates' % len(hits)))
    path = os.path.join(DATA, 'scorer_ids.json')
    json.dump(out, io.open(path, 'w', encoding='utf-8'), ensure_ascii=False,
              separators=(',', ':'), sort_keys=True)
    print('linked', len(out), 'scorer rows by goals ->', path)
    for x in report:
        print('  ', x)
    return 0


if __name__ == '__main__':
    sys.exit(main())
