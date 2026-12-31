#!/usr/bin/env python3
"""Squads for the clubs whose page had none, from the source's own lineups.

For a club we do not know the source's team id, but we do know its crest - and the crest on the
source's own match list is the same crest on our club file. So: walk the source's match days, keep
every match whose crest belongs to a club that still has no squad, read that match's lineup, and
give each player to the club the scoreboard puts him under. Nothing is borrowed from another club
and nothing is invented: a club the source publishes no lineup for stays empty and is counted.
"""
import json, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
LINEUPS = os.path.join(DATA, 'ls_lineups')
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36'
LS = 'https://storage.lsmedia1.com/images/team/high/'
API = 'https://prod-public-api.livescore.com/v1/api/app/'
DATES = int(os.environ.get('DATES', '170'))
LINEUP_CAP = int(os.environ.get('LINEUP_CAP', '300'))


def load(p, d=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return d


def save(p, o):
    tmp = p + '.tmp'
    json.dump(o, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    os.replace(tmp, p)


def get(url, timeout=15):
    return subprocess.run(['curl', '-s', '-m', str(timeout), '-H', 'User-Agent: ' + UA, url],
                          capture_output=True, text=True).stdout or ''


def js(p):
    try:
        return json.loads(re.search(r'=\s*(\{.*\})', open(p, encoding='utf-8').read(), re.S).group(1))
    except Exception:
        return {}


def main():
    idx = js(os.path.join(DATA, 'teams.js'))
    IX = js(os.path.join(DATA, 'team_index.js'))
    crests = IX.get('crests') or {}
    need = {}
    for k, e in idx.items():
        d = load(os.path.join(DATA, 'teams', e.get('f') or ''), {})
        if not [x for x in (d.get('squad') or []) if x.get('name') and re.search(r'[\u0600-\u06FF]', x['name'])]:
            need[k] = e.get('f')
    print('clubs without a squad:', len(need))

    # 1) the source's match days: any match whose crest belongs to a club that needs a squad
    import datetime
    start = datetime.date(2026, 8, 1)
    eids = {}
    days = 0
    d = start
    while days < DATES:
        key = d.strftime('%Y%m%d')
        raw = get(API + 'date/soccer/%s/0?locale=ar&MD=1' % key)
        days += 1
        try:
            doc = json.loads(raw)
        except Exception:
            doc = {}
        for st in (doc.get('Stages') or []):
            for ev in (st.get('Events') or []):
                eid = str(ev.get('Eid') or '')
                if not eid:
                    continue
                hit = {}
                for side, tnb in (('T1', '1'), ('T2', '2')):
                    for t in (ev.get(side) or []):
                        img = t.get('Img') or ''
                        club = crests.get(LS + img) if img else ''
                        if not club:
                            # the crest is not always known for a club we have never seen on a
                            # scoreboard, so the source's own Arabic and English names are tried too
                            nm, en = t.get('Nm') or '', t.get('NmEn') or ''
                            N = IX.get('names') or {}
                            club = N.get(nm, '') or N.get(en.strip().lower(), '') or ''
                        if club in need:
                            hit[tnb] = club
                if hit:
                    eids[eid] = hit
        d += datetime.timedelta(days=1)
    print('matches found for clubs without a squad:', len(eids), 'over', days, 'days')

    # 2) read the lineups we do not have yet, and place each player under the scoreboard's side
    os.makedirs(LINEUPS, exist_ok=True)
    todo = [e for e in eids if not os.path.exists(os.path.join(LINEUPS, e + '.json'))][:LINEUP_CAP]
    print('lineups to read:', len(todo))

    def one(eid):
        raw = get(API + 'lineups/soccer/%s?locale=ar' % eid)
        try:
            doc = json.loads(raw)
        except Exception:
            return 0
        if not doc.get('Lu'):
            return 0
        save(os.path.join(LINEUPS, eid + '.json'), doc)
        return 1

    got = 0
    with ThreadPoolExecutor(max_workers=5) as ex:
        for r in ex.map(one, todo):
            got += r
    print('lineups read:', got)

    # 3) place players
    added = 0
    clubs_gained = set()
    for eid, clubs in eids.items():
        doc = load(os.path.join(LINEUPS, eid + '.json'))
        if not doc:
            continue
        for t in (doc.get('Lu') or []):
            club = clubs.get(str(t.get('Tnb')))
            if not club:
                continue
            f = need.get(club)
            if not f:
                continue
            if True:
                path = os.path.join(DATA, 'teams', f)
                td = load(path, {})
                if td is None:
                    continue
                sq = td.get('squad') or []
                have = {str(p.get('id')) for p in sq}
                nums = {''.join(c for c in str(p.get('num') or '') if c.isdigit()) for p in sq}
                n0 = len(sq)
                for p in (t.get('Ps') or []):
                    pid = str(p.get('Pid') or '')
                    if not pid.isdigit() or str(p.get('PosA')) == '10':
                        continue
                    num = ''.join(c for c in str(p.get('Snu') or '') if c.isdigit())
                    if 'ls-' + pid in have or (num and num in nums):
                        continue
                    sq.append({'id': 'ls-' + pid, 'name': p.get('Ln') or '', 'num': num,
                               'pos': p.get('Pon') or '', 'img': ''})
                    have.add('ls-' + pid)
                    if num:
                        nums.add(num)
                if len(sq) != n0:
                    td['squad'] = sorted(sq, key=lambda x: (str(x.get('num') or '999').zfill(3)))
                    save(path, td)
                    added += len(sq) - n0
                    clubs_gained.add(club)
    print('players added:', added, 'clubs gained a squad:', len(clubs_gained))
    return 0


if __name__ == '__main__':
    sys.exit(main())
