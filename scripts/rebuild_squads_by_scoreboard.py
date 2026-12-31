#!/usr/bin/env python3
"""Squads assigned by the source's own scoreboard, not by our fixture row.

Our fixture rows are not always in the same home/away order as the source's team numbers, which
is how a Manchester United player ended up in a Manchester City squad. The scoreboard names the
two teams in the same order as the lineup's Tnb, so it decides who is who.
"""
import json, os, re, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
BOARDS = os.path.join(DATA, 'ls_boards')
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36'


def load(p, d=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return d


def save(p, o):
    tmp = p + '.tmp'
    json.dump(o, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    os.replace(tmp, p)


def board(eid):
    p = os.path.join(BOARDS, eid + '.json')
    if os.path.exists(p):
        return load(p, {})
    raw = subprocess.run(['curl', '-s', '-m', '12', '-H', 'User-Agent: ' + UA,
                          'https://prod-public-api.livescore.com/v1/api/app/scoreboard/soccer/%s?locale=ar' % eid],
                         capture_output=True, text=True).stdout
    try:
        d = json.loads(raw)
    except Exception:
        return {}
    if d.get('Eid'):
        os.makedirs(BOARDS, exist_ok=True)
        save(p, d)
    return d


def lineups(eid):
    p = os.path.join(DATA, 'ls_lineups', eid + '.json')
    if os.path.exists(p):
        return load(p, {})
    raw = subprocess.run(['curl', '-s', '-m', '12', '-H', 'User-Agent: ' + UA,
                          'https://prod-public-api.livescore.com/v1/api/app/lineups/soccer/%s?locale=ar' % eid],
                         capture_output=True, text=True).stdout
    try:
        d = json.loads(raw)
    except Exception:
        return {}
    if d.get('Lu'):
        save(p, d)
    return d


def nk(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)).strip()


def find_file(club, idx, alias):
    # the alias wins: a club we already carry under our own name must not get a second page
    if alias.get(club) and alias[club] in idx:
        return idx[alias[club]].get('f')
    if club in idx:
        return idx[club].get('f')
    k = nk(club)
    kt = {t for t in k.split() if len(t) >= 4}
    for name, e in idx.items():
        n = nk(name)
        if n == k or n in k or k in n or (kt & {t for t in n.split() if len(t) >= 4}):
            return e.get('f')
    return ''


def main():
    idx = json.loads(open(os.path.join(DATA, 'teams.js'), encoding='utf-8').read().split('=', 1)[1].rstrip().rstrip(';'))
    alias = json.loads(open(os.path.join(DATA, 'team_alias.js'), encoding='utf-8').read().split('=', 1)[1].rstrip().rstrip(';'))
    eids = set()
    for v in (load(os.path.join(DATA, 'lsmap.json'), {}).get('pairs') or {}).values():
        if v.get('eid'):
            eids.add(str(v['eid']))
    for m in (load(os.path.join(DATA, 'cl_fixtures.json'), {}).get('matches') or []):
        if m.get('id'):
            eids.add(str(m['id']))
    # 1) wipe every squad we built, so a wrong assignment cannot survive
    for f in os.listdir(os.path.join(DATA, 'teams')):
        if not f.endswith('.json'):
            continue
        p = os.path.join(DATA, 'teams', f)
        d = load(p)
        if d and d.get('src') == 'ls' or (d and d.get('squad')):
            d['squad'] = []
            save(p, d)
    # 2) assign from the scoreboard + lineup pair
    owner = {}
    for eid in sorted(eids):
        b = board(eid)
        if not b.get('Eid'):
            continue
        names = {1: ((b.get('T1') or [{}])[0] or {}).get('Nm') or '',
                 2: ((b.get('T2') or [{}])[0] or {}).get('Nm') or ''}
        lu = lineups(eid)
        for t in (lu.get('Lu') or []):
            club = names.get(int(t.get('Tnb') or 0), '')
            f = find_file(club, idx, alias) if club else ''
            if not f:
                continue
            p = os.path.join(DATA, 'teams', f)
            d = load(p, None)
            if d is None:
                continue
            sq = d.get('squad') or []
            have = {str(x.get('id')) for x in sq}
            for pl in (t.get('Ps') or []):
                pid = str(pl.get('Pid') or '')
                if not pid.isdigit() or str(pl.get('PosA')) == '10':
                    continue
                if 'ls-' + pid in have:
                    continue
                sq.append({'id': 'ls-' + pid, 'name': pl.get('Ln') or '',
                           'num': ''.join(ch for ch in str(pl.get('Snu') or '') if ch.isdigit()),
                           'pos': pl.get('Pon') or '', 'img': ''})
                have.add('ls-' + pid)
                owner.setdefault('ls-' + pid, set()).add(club)
            d['squad'] = sorted(sq, key=lambda x: (x.get('num') or '999').zfill(3))
            save(p, d)
    print('players assigned', len(owner))
    shared = {k: v for k, v in owner.items() if len(v) > 1}
    print('players listed by more than one club', len(shared))
    save(os.path.join(DATA, 'player_owner.json'), {k: sorted(v) for k, v in owner.items()})
    return 0


if __name__ == '__main__':
    sys.exit(main())
