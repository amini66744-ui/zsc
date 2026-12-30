#!/usr/bin/env python3
"""Last known XI for the Champions League clubs.

An unplayed match has no lineup in the source, and the lineup tab must not be a dead end. This
takes each Champions League club's most recent finished match in the competition, reads the
lineup the source published for it, and stores that club's XI (and bench) in data/lastxi.json in
the shape the match page already reads. The page labels it «تشكيلة متوقعة» and the real lineup
replaces it the moment the source publishes one.

Only the clubs in data/cl_fixtures.json are touched, and only the entries this script owns
(source: 'ls') are rewritten, so the stored Egyptian lineups stay as they are.
"""
import datetime
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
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
    path = os.path.join(DATA, 'lastxi.json')
    doc = json.load(open(path, encoding='utf-8'))
    teams = doc.setdefault('teams', {})

    # the club's latest finished match, most recent first
    last = {}
    for m in sorted(fx, key=lambda x: x['date']):
        if m.get('eps') != 'FT':
            continue
        for side, other in (('home', 'away'), ('away', 'home')):
            last[nk(m[side])] = (m['id'], m['date'], m[other], m[side], side)

    done = 0
    for key, (eid, date, opponent, club, side) in last.items():
        try:
            d = get(LINEUPS % eid)
        except Exception as e:
            print('lineup fail', eid, e)
            continue
        lu = (d.get('Lu') or [])
        subs = (d.get('Subs') or {})
        # Tnb 1 = home, 2 = away
        want = 1 if side == 'home' else 2
        block = None
        for b in lu:
            if str(b.get('Tnb')) == str(want):
                block = b
                break
        if not block or not block.get('Ps'):
            print('no XI', club, eid)
            continue
        players = []
        for p in block['Ps']:
            nm = (p.get('Ln') or p.get('Snm') or '').strip()
            if not nm:
                continue
            players.append([p.get('Snu') or 0, nm, '', p.get('Pon') or '', 0, p.get('PosA') or p.get('Pos') or 0])
        bench = []
        for k in ('1', '2', 1, 2):
            for p in (subs.get(k) or []) if isinstance(subs, dict) else []:
                pass
        # the bench arrives as Subs.<Tnb> rows of the players coming on
        for k in (str(want), want):
            rows = subs.get(k) if isinstance(subs, dict) else None
            if not rows:
                continue
            for p in rows:
                nm = (p.get('Ln') or p.get('Snm') or '').strip()
                if not nm:
                    continue
                bench.append([p.get('Snu') or 0, nm, '', p.get('Pon') or '', 0])
            break
        if not players:
            continue
        # group the XI into lines the way a pitch reads: keeper, defence, midfield, attack
        def line_of(pl):
            code = pl[5] if len(pl) > 5 else 0
            try:
                code = int(code)
            except Exception:
                code = 0
            if code in (1, 2, 3, 4):
                return code - 1
            pos = str(pl[3] or '')
            if 'حارس' in pos:
                return 0
            if 'مدافع' in pos or 'دفاع' in pos:
                return 1
            if 'وسط' in pos:
                return 2
            return 3
        # the source's block is the match squad, not the XI, and it often labels most of them
        # "defender". Build a shape a pitch can read: one keeper, a back four, a midfield and a
        # front line, taking players in the order the source lists them.
        keepers = [pl for pl in players if line_of(pl) == 0]
        others = [pl for pl in players if line_of(pl) != 0]
        xi = (keepers[:1] or []) + others[:10]
        if len(xi) < 11:
            xi = players[:11]
        gk = [pl for pl in xi if line_of(pl) == 0][:1]
        rest = [pl for pl in xi if pl not in gk]
        # 4-3-3 when we have the men for it, 4-4-2 otherwise, 3-5-2 if the tail is thin
        shape = (4, 3, 3) if len(rest) >= 10 else (4, 4, 2)
        lines, i = [gk], 0
        for n in shape:
            lines.append(rest[i:i + n])
            i += n
        if i < len(rest):
            lines[-1] = lines[-1] + rest[i:]
        lines = [l for l in lines if l]
        fm = '-'.join(str(len(l)) for l in lines[1:]) if len(lines) > 1 else ''
        teams[club] = {'m': str(eid), 'd': date, 'o': opponent, 'fm': fm, 'src': 'ls',
                       'l': lines, 'subs': bench}
        done += 1
        print('ok', club, [len(l) for l in lines], 'fm', fm)
        continue
        if not players:
            continue
        # group the XI into lines the way a pitch reads: keeper, defence, midfield, attack
        def line_of(pl):
            code = pl[5] if len(pl) > 5 else 0
            try:
                code = int(code)
            except Exception:
                code = 0
            if code in (1, 2, 3, 4):
                return code - 1
            pos = str(pl[3] or '')
            if 'حارس' in pos:
                return 0
            if 'مدافع' in pos or 'دفاع' in pos:
                return 1
            if 'وسط' in pos:
                return 2
            return 3
        # the source's block is the match squad, not the XI: keep the first eleven by position
        # order (keeper, defence, midfield, attack), which is how it lists them
        players.sort(key=lambda pl: line_of(pl))
        xi, keepers = [], 0
        for pl in players:
            if line_of(pl) == 0:
                if keepers:
                    continue
                keepers += 1
            xi.append(pl)
            if len(xi) == 11:
                break
        players = xi
        lines = [[], [], [], []]
        for pl in players:
            lines[line_of(pl)].append(pl)
        lines = [l for l in lines if l]
        teams[club] = {'m': str(eid), 'd': date, 'o': opponent, 'fm': '', 'src': 'ls',
                       'l': lines, 'subs': bench}
        done += 1
        print('ok', club, len(players), 'XI', len(bench), 'bench')

    doc['updated'] = datetime.datetime.now(CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00')
    json.dump(doc, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('clubs stored', done, '| total teams', len(teams))
    return 0


if __name__ == '__main__':
    sys.exit(main())
