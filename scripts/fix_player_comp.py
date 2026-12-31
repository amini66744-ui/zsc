#!/usr/bin/env python3
"""Put the right competition in the pill on the pages built from squad rows.

The first pass passed the club's name where it could not tell the competition, so كوفنتري appeared
as a competition. The source's own card carries the tournament the player is registered in; that id
decides the label, and the competition table we already hold is the fallback. A player whose
competition cannot be established keeps no competition claim at all rather than a club name.
"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
PLAYERS = os.path.join(DATA, 'players')
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import build_ls_players as B

EPL, CL = 'الدوري الإنجليزي الممتاز', 'دوري أبطال أوروبا'
TID = {'33-2kwbbcootiqqgmrzs6o5inle5': EPL, '33-6by3h89i2eykc341oz7lv1ddd': CL}
UA = B.UA if hasattr(B, 'UA') else 'Mozilla/5.0'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36'


def fetch(url, timeout=30):
    return subprocess.run(['curl', '-s', '-L', '-m', str(timeout), '-H', 'User-Agent: ' + UA, url],
                          capture_output=True, text=True).stdout or ''


B.jina = fetch


def nk(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    s = re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def club_sets():
    """club -> competition, keyed by every name we show that club under: the table's own name
    and the short alias the app uses, so لانس and راسينج كلوب دي لنس resolve to the same club"""
    t = json.load(open(os.path.join(DATA, 'ls_tables.json'), encoding='utf-8'))['comps']
    try:
        alias = json.loads(re.search(r'=\s*(\{.*\})', open(os.path.join(DATA, 'team_alias.js'),
                           encoding='utf-8').read(), re.S).group(1))
    except Exception:
        alias = {}
    out = {}
    for key, name in (('epl', EPL), ('cl', CL)):
        for r in ((t.get(key) or {}).get('table') or []):
            n = r.get('name')
            if n:
                out[nk(n)] = name
                a = alias.get(n)
                if a:
                    out[nk(a)] = name
    return out


def main():
    idx = json.loads(open(os.path.join(DATA, 'teams.js'), encoding='utf-8').read().split('=', 1)[1].rstrip().rstrip(';'))
    clubs = club_sets()
    club_of = {}
    for club, e in idx.items():
        p = os.path.join(DATA, 'teams', e.get('f') or '')
        if not os.path.exists(p):
            continue
        for pl in (json.load(open(p, encoding='utf-8')).get('squad') or []):
            pid = str(pl.get('id') or '')
            if pid.startswith('ls-'):
                club_of[pid] = club

    bad = []
    for f in os.listdir(PLAYERS):
        if not re.match(r'ls-\d+\.json$', f):
            continue
        d = json.load(open(os.path.join(PLAYERS, f), encoding='utf-8'))
        comps = d.get('comps') or []
        if not comps:
            continue
        if (comps[0].get('name') or '') in (EPL, CL):
            continue
        bad.append(('ls-' + f[3:-5], club_of.get('ls-' + f[3:-5], '')))
    print('pages with a non-competition label:', len(bad))

    def one(item):
        pid, club = item
        raw = pid[3:]
        cname = TID.get('')
        # the source's own tournament id decides first
        html = fetch(B.PAGE % ('x', raw))
        tid = ''
        m = re.search(r'"currentTournamentId":"([^"]+)"', html)
        if m:
            tid = m.group(1)
        comp = TID.get(tid) or clubs.get(nk(club)) or ''
        card = B.card_for(raw, 'x', comp) if comp else None
        if not card:
            return ('miss', pid, comp)
        json.dump(card, open(os.path.join(PLAYERS, pid + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        return ('ok', pid, comp)

    from collections import Counter
    c = Counter()
    with ThreadPoolExecutor(max_workers=6) as ex:
        for res in ex.map(one, bad):
            c[(res[0], res[2])] += 1
    for k, v in c.most_common():
        print(' ', k, v)
    print('fixed', sum(v for (s, _), v in c.items() if s == 'ok'), 'unresolved', sum(v for (s, _), v in c.items() if s == 'miss'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
