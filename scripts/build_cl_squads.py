#!/usr/bin/env python3
"""Champions League club squads, built from the source's own match lineups.

There is no squad endpoint, so a squad is the set of players the source has published in that
club's lineups this season: name, shirt number, position and the source's player picture. Each
player also gets a player page keyed ls-<id>, which is what the club page links to.
"""
import json, os, re, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
CACHE = os.path.join(DATA, 'ls_lineups')
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36'
IMG = 'https://storage.lsmedia1.com/images/player/'


def load(p, d):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return d


def save(p, o):
    tmp = p + '.tmp'
    json.dump(o, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    os.replace(tmp, p)


def lineups(eid):
    path = os.path.join(CACHE, eid + '.json')
    if os.path.exists(path):
        return load(path, None)
    raw = subprocess.run(['curl', '-s', '-m', '15', '-H', 'User-Agent: ' + UA,
                          'https://prod-public-api.livescore.com/v1/api/app/lineups/soccer/%s?locale=ar' % eid],
                         capture_output=True, text=True).stdout
    try:
        d = json.loads(raw)
    except Exception:
        d = None
    if d and d.get('Lu'):
        os.makedirs(CACHE, exist_ok=True)
        save(path, d)
    return d


def nk(s):
    import re
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    s = re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def find_file(club, idx):
    """the fixtures use the source's spelling, our team files use ours: match on the name"""
    if club in idx:
        return idx[club].get('f')
    k = nk(club)
    kt = {t for t in k.split() if len(t) >= 4}
    for name, e in idx.items():
        n = nk(name)
        if n == k or n in k or k in n:
            return e.get('f')
        if kt & {t for t in n.split() if len(t) >= 4}:
            return e.get('f')
    return ''


def epl_fixtures():
    """the English league's fixtures, as (eid, home, away) from the pairing file"""
    m = load(os.path.join(DATA, 'lsmap.json'), {})
    ms = load(os.path.join(DATA, 'matches.json'), {'matches': []}).get('matches') or []
    byid = {str(x.get('id')): x for x in ms}
    out = []
    for mid, pair in (m.get('pairs') or {}).items():
        row = byid.get(str(mid)) or {}
        if row.get('comp') != 'epl':
            continue
        out.append({'id': str(pair.get('eid')), 'home': row.get('home'), 'away': row.get('away')})
    return {'matches': out}


def main():
    which = (sys.argv[1] if len(sys.argv) > 1 else 'cl')
    cl = epl_fixtures() if which == 'epl' else load(os.path.join(DATA, 'cl_fixtures.json'), {})
    teams = load(os.path.join(DATA, 'teams.js'), None)
    idx = json.loads(open(os.path.join(DATA, 'teams.js'), encoding='utf-8').read().split('=', 1)[1].rstrip().rstrip(';'))
    squads = {}
    n = 0
    for m in (cl.get('matches') or []):
        eid = str(m.get('eid') or m.get('id') or '')
        if not eid:
            continue
        d = lineups(eid)
        n += 1
        if not d:
            continue
        for t in d.get('Lu') or []:
            club = m.get('home') if str(t.get('Tnb')) == '1' else m.get('away')
            if not club:
                continue
            cur = squads.setdefault(club, {})
            for p in (t.get('Ps') or []):
                pid, name = str(p.get('Pid') or ''), p.get('Ln') or ''
                if not pid.isdigit() or not name:
                    continue
                if str(p.get('PosA')) == '10':      # the coach is not a squad player
                    continue
                cur[pid] = {'id': 'ls-' + pid, 'name': name, 'num': str(p.get('Snu') or ''),
                            'pos': p.get('Pon') or '',
                            'img': (IMG + p['imageUrl']) if p.get('imageUrl') else ''}
    print('fixtures read', n, 'clubs with players', len(squads))
    written = 0
    for club, players in squads.items():
        f = find_file(club, idx)
        if not f:
            print('  no team file for', club)
            continue
        path = os.path.join(DATA, 'teams', f)
        doc = load(path, {})
        old = {p.get('id'): p for p in (doc.get('squad') or []) if p.get('id')}
        # the file may already carry the same man from the old source: same shirt number and the
        # same surname means one player, and the source's own record wins
        def surname(n):
            raw = str(n or '')
            parts = nk(raw).split()
            if not parts:
                return ''
            # the source writes "surname, first" for some players and "first surname" for others
            if re.search(r'[،,]', raw):
                return parts[0]
            return parts[-1]
        newpairs = {(str(p.get('num') or ''), surname(p.get('name') or '')) for p in players.values()}
        for k, p in list(old.items()):
            key = (str(p.get('num') or ''), surname(p.get('name') or ''))
            if key in newpairs and k not in players:
                old.pop(k)
        for pid, p in players.items():
            old[pid] = p
        doc['squad'] = sorted(old.values(), key=lambda x: (x.get('num') or '999').zfill(3))
        save(path, doc)
        written += 1
        print('  %-28s squad %d' % (club, len(doc['squad'])))
    print('team files written', written)
    return 0


if __name__ == '__main__':
    sys.exit(main())
