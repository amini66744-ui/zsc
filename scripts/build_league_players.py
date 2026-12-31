#!/usr/bin/env python3
"""Serie A and La Liga: stored lineups, squads with real positions and photos.

There is no squad endpoint on the source, so a squad is the set of players the source has
published in that club's own lineups: name, shirt number, the position it prints for him
(«قلب دفاع», «ظهير أيمن», not a coarse group), and his picture. The same lineup files are what
the match page draws the formation from, so one pass gives both.

Usage: python3 scripts/build_league_players.py [seriea|laliga|all] [matches-per-club]
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import build_data as bd  # noqa: E402

DATA = bd.DATA
LEAGUES = ('seriea', 'laliga')
GROUPS = ('G', 'D', 'M', 'F')


def load(p, d=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return d


def save(p, o):
    tmp = p + '.tmp'
    json.dump(o, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    os.replace(tmp, p)


def rows_of(team):
    out = []
    for g in GROUPS:
        grp = team.get(g) or {}
        items = list(grp.items()) if isinstance(grp, dict) else list(enumerate(grp or []))
        for _, row in items:
            pl = (row or {}).get('player') or {}
            if not pl.get('title'):
                continue
            out.append({'id': str(pl.get('row_id') or ''),
                        'name': pl.get('title') or '',
                        'num': str(pl.get('player_number') or ''),
                        'pos': pl.get('position') or '',
                        'img': pl.get('image') or ''})
    return out


def main():
    which = (sys.argv[1] if len(sys.argv) > 1 else 'all')
    per_club = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    keys = LEAGUES if which == 'all' else (which,)
    lu_dir = os.path.join(DATA, 'lineups')
    os.makedirs(lu_dir, exist_ok=True)
    stored = {fn[:-5] for fn in os.listdir(lu_dir) if fn.endswith('.json')}

    fixtures = []          # (mid, date, home, away)
    for k in keys:
        d = load(os.path.join(DATA, 'comps', k + '.json'), {}) or {}
        for m in (d.get('finished') or []):
            fixtures.append((str(m.get('id')), m.get('date') or '', m.get('home') or '', m.get('away') or ''))
    fixtures.sort(key=lambda x: x[1], reverse=True)

    # the most recent matches for every club: a club's squad comes from its own lineups
    taken, seen = [], {}
    for mid, date, home, away in fixtures:
        if not mid:
            continue
        h = seen.get(home, 0)
        a = seen.get(away, 0)
        if h >= per_club and a >= per_club:
            continue
        taken.append((mid, date, home, away))
        seen[home] = h + 1
        seen[away] = a + 1
    want = [mid for mid, _, _, _ in taken if mid not in stored]
    print('clubs:', len(seen), '| matches in the window:', len(taken), '| to read:', len(want))

    got = {}

    def fetch(mid):
        return mid, bd.lineup(mid)

    with ThreadPoolExecutor(max_workers=4) as ex:
        for mid, lu in ex.map(fetch, want):
            if lu:
                got[mid] = lu
                save(os.path.join(lu_dir, mid + '.json'), lu)
    print('lineups read', len(got), 'of', len(want))

    # the stored ones count too: a lineup read on an earlier run is the same evidence
    for mid, _, _, _ in taken:
        if mid in stored and mid not in got:
            lu = load(os.path.join(lu_dir, mid + '.json'))
            if lu:
                got[mid] = lu

    squads = {}
    for mid, date, home, away in taken:
        lu = got.get(mid)
        if not lu:
            continue
        info = lu.get('info') or {}
        names = {str(info.get('home_team')): home, str(info.get('away_team')): away}
        subs = lu.get('substitutions') or {}
        for tid, team in (lu.get('lineup') or {}).items():
            club = names.get(str(tid)) or ''
            if not club:
                # the lineup's own player rows carry the club name when the info block is odd
                for g in GROUPS:
                    grp = team.get(g) or {}
                    for _, row in (grp.items() if isinstance(grp, dict) else []):
                        club = ((row or {}).get('player') or {}).get('team', {}).get('title') or ''
                        if club:
                            break
                    if club:
                        break
            if not club:
                continue
            cur = squads.setdefault(club, {})
            for p in rows_of(team):
                if p['id']:
                    cur.setdefault(p['id'], p)
            # the bench the source published for that match is squad evidence too
            for x in ((subs.get(tid) or {}).get('sub') or []):
                pl = (x or {}).get('player') or {}
                pid = str(pl.get('row_id') or '')
                if pid and pl.get('title'):
                    cur.setdefault(pid, {'id': pid, 'name': pl.get('title') or '',
                                         'num': str(pl.get('player_number') or ''),
                                         'pos': pl.get('position') or '',
                                         'img': pl.get('image') or ''})

    teams_idx = json.loads(open(os.path.join(DATA, 'teams.js'), encoding='utf-8')
                           .read().split('=', 1)[1].rstrip().rstrip(';'))
    players_dir = os.path.join(DATA, 'players')
    os.makedirs(players_dir, exist_ok=True)
    written_clubs = 0
    total_players = 0
    with_photo = 0
    with_pos = 0
    for club, players in sorted(squads.items()):
        ent = teams_idx.get(club)
        if not ent:
            print('  no club page for', club, '- skipped')
            continue
        path = os.path.join(DATA, 'teams', ent['f'])
        doc = load(path, {}) or {}
        old = {str(p.get('id')): p for p in (doc.get('squad') or []) if p.get('id')}
        added = 0
        for pid, p in players.items():
            if pid not in old:
                old[pid] = p
                added += 1
            else:
                # the row already there may come from another source with a coarser position
                for f in ('pos', 'num', 'img', 'name'):
                    if not old[pid].get(f) and p.get(f):
                        old[pid][f] = p[f]
            pf = os.path.join(players_dir, pid + '.json')
            cur = load(pf, {}) or {}
            cur.update({'id': pid, 'name': p['name'] or cur.get('name') or '', 'team': club,
                        'num': p['num'] or cur.get('num') or '',
                        'position': p['pos'] or cur.get('position') or '',
                        'img': p['img'] or cur.get('img') or ''})
            cur.setdefault('src', 'source lineup')
            save(pf, cur)
        doc['squad'] = sorted(old.values(),
                              key=lambda x: (str(x.get('num') or '').zfill(3) or '999', x.get('name') or ''))
        save(path, doc)
        written_clubs += 1
        total_players += len(doc['squad'])
        with_photo += sum(1 for p in doc['squad'] if str(p.get('img') or '').startswith('http'))
        with_pos += sum(1 for p in doc['squad'] if p.get('pos'))
        print('  %-24s squad %3d (+%d) positions %3d photos %3d'
              % (club, len(doc['squad']), added,
                 sum(1 for p in doc['squad'] if p.get('pos')),
                 sum(1 for p in doc['squad'] if str(p.get('img') or '').startswith('http'))))
    print('clubs written', written_clubs, '| squad rows', total_players,
          '| with position', with_pos, '| with photo', with_photo)
    return 0


if __name__ == '__main__':
    sys.exit(main())
