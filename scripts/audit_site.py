#!/usr/bin/env python3
"""One pass over everything we ship, looking for the things that make a page wrong.

Duplicates (the same fixture twice, the same player twice in a squad, two players on one shirt
number, one crest on two clubs), a player row with no page behind it, a scorer row that repeats,
and a club file with an empty tab. Read-only: it prints what it finds and writes data/audit.json
so the next pass can be compared with this one.
"""
import json, os, re, sys
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')


def load(p, d=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return d if d is not None else {}


def js(p):
    try:
        return json.loads(re.search(r'=\s*(\{.*\})', open(p, encoding='utf-8').read(), re.S).group(1))
    except Exception:
        return {}


def nk(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)).strip()


def main():
    out = {}
    idx = js(os.path.join(DATA, 'teams.js'))
    pages = {os.path.basename(p)[:-5] for p in os.listdir(os.path.join(DATA, 'players')) if p.endswith('.json')}
    # basenames are already 'ls-<id>', the same shape a squad row carries

    # 1) duplicate fixtures inside a club page, and one crest on two clubs
    dup_fix = []
    crest_owner = defaultdict(set)
    for club, e in idx.items():
        d = load(os.path.join(DATA, 'teams', e.get('f') or ''), {})
        if e.get('c'):
            crest_owner[e['c']].add(club)
        seen = Counter()
        for m in (d.get('upcoming') or []) + (d.get('finished') or []):
            k = (nk(m.get('home')), nk(m.get('away')), str(m.get('date') or m.get('time') or ''))
            seen[k] += 1
        for k, n in seen.items():
            if n > 1:
                dup_fix.append({'club': club, 'match': list(k), 'times': n})
    out['duplicate_fixtures'] = dup_fix
    out['crest_shared_by_two_clubs'] = [{'crest': c, 'clubs': sorted(v)} for c, v in crest_owner.items() if len(v) > 1]

    # 2) squads: the same player twice, two players on one number, a player with no page
    dup_player, dup_num, no_page = [], [], []
    for club, e in idx.items():
        d = load(os.path.join(DATA, 'teams', e.get('f') or ''), {})
        ids = Counter(), Counter()
        nums = Counter()
        for p in (d.get('squad') or []):
            pid = str(p.get('id') or '')
            if pid:
                ids[0][pid] += 1
            nm = nk(p.get('name'))
            if nm:
                ids[1][nm] += 1
            num = ''.join(ch for ch in str(p.get('num') or '') if ch.isdigit())
            if num:
                nums[num] += 1
            if pid.startswith('ls-') and pid not in pages:
                no_page.append({'club': club, 'player': p.get('name'), 'id': pid})
        for k, n in ids[0].items():
            if n > 1:
                dup_player.append({'club': club, 'id': k, 'times': n})
        for k, n in ids[1].items():
            if n > 1:
                dup_player.append({'club': club, 'name': k, 'times': n})
        for k, n in nums.items():
            if n > 1:
                dup_num.append({'club': club, 'num': k, 'times': n})
    out['duplicate_players'] = dup_player
    out['duplicate_shirt_numbers'] = dup_num
    out['squad_rows_without_a_page'] = no_page

    # 3) scorers: a repeated row, an empty name, a name that is not a player
    sc_dups = []
    for src in ('scorers.json',):
        doc = load(os.path.join(DATA, src), {})
        for k, v in (doc.get('comps') or {}).items():
            names = Counter(nk(s.get('name')) for s in (v.get('scorers') or []))
            for n, c in names.items():
                if c > 1:
                    sc_dups.append({'comp': k, 'name': n, 'times': c})
    out['duplicate_scorer_rows'] = sc_dups

    # 4) empty tabs
    empty = {'squad': [], 'upcoming': [], 'finished': [], 'table': [], 'news': []}
    for club, e in idx.items():
        d = load(os.path.join(DATA, 'teams', e.get('f') or ''), {})
        if not [x for x in (d.get('squad') or []) if x.get('name')]:
            empty['squad'].append(club)
        if not (d.get('upcoming') or []):
            empty['upcoming'].append(club)
        if not (d.get('finished') or []):
            empty['finished'].append(club)
        if not ((d.get('table') or {}).get('rows') or []):
            empty['table'].append(club)
        if not (d.get('news') or []):
            empty['news'].append(club)
    out['empty_tabs'] = {k: {'count': len(v), 'clubs': v[:40]} for k, v in empty.items()}

    json.dump(out, open(os.path.join(DATA, 'audit.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    for k, v in out.items():
        n = len(v) if isinstance(v, list) else sum(x['count'] for x in v.values())
        print('%-32s %d' % (k, n))
    print('\nduplicate fixtures by club:', Counter(x['club'] for x in dup_fix).most_common(5))
    print('crest shared:', out['crest_shared_by_two_clubs'][:3])
    print('duplicate players:', dup_player[:3])
    print('duplicate numbers:', dup_num[:3])
    print('squad rows without a page:', len(no_page), no_page[:3])
    return 0


if __name__ == '__main__':
    sys.exit(main())
