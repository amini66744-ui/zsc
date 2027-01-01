#!/usr/bin/env python3
"""The strength order behind the favorites screen.

Every club and every competition in the app, ordered strongest to weakest, so the favorites
screen can list them without asking the source anything and without a build per view.

How the order is decided, in one sentence: a competition's strength is fixed below (the order a
football fan would put them in), and a club's strength is its competition's strength plus how
high it sits in that competition's own table. A club that appears in more than one competition
keeps its best placing. Clubs with no table anywhere (cup-only sides) come last, ordered by the
record the app already holds for them.

Output: data/fav_rank.js  ->  window.ZFAV = {c:[...comps], t:[...teams]}
"""
import io
import json
import os
import glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')

# strongest first. The number is only ever used to sort; the gap between neighbours is what
# keeps a strong league's clubs above a weaker league's.
WEIGHT = {
    'cl': 100, 'epl': 96, 'laliga': 94, 'seriea': 92, 'bundesliga': 90, 'ligue1': 87,
    'uel': 85, 'primeira': 82, 'saudi': 78, 'lge': 76, 'acl_asia': 72, 'acl': 70,
    'conf': 64, 'cup': 52, 'lc': 48, 'super': 44,
}
RANK_BONUS = 12.0

# The top of the list, in his order. These sit first whatever the ranking says, and the rest of
# the list continues below them exactly as the strength order has it. Names are the app's own
# club names, so a favorite picked here is the same club the matches screen shows.
PIN = ['ريال مدريد', 'برشلونة', 'بايرن ميونخ', 'ليفربول', 'مان سيتي', 'مان يونايتد',
       'الزمالك', 'الأهلي']
     # a competition's leader gets this much on top of the competition's weight


def fold(s):
    """The key two names share when they are the same club.

    Arabic letters are unified the way the app unifies them, and Latin letters and digits are
    kept: «ليفربول» and «ليفربول U21» are two clubs, «باريس» and «باريس 13» are two clubs, and
    folding them together would put a reserve side in the senior club's place.
    """
    s = str(s or '').lower()
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ٱ', 'ا'), ('ى', 'ي'), ('ة', 'ه'), ('ؤ', 'و'),
                 ('ئ', 'ي'), ('ك', 'ك'), ('ق', 'ك')):
        s = s.replace(a, b)
    out = []
    for c in s:
        if '\u0621' <= c <= '\u064a' or 'a' <= c <= 'z' or '0' <= c <= '9':
            out.append(c)
    return ''.join(out)


def load_comps():
    """key -> {n: name, c: crest} from the file the pages already ship."""
    out = {}
    path = os.path.join(DATA, 'comps.js')
    if os.path.exists(path):
        raw = io.open(path, encoding='utf-8').read()
        raw = raw[raw.find('{'):raw.rfind('}') + 1]
        try:
            out = json.loads(raw)
        except ValueError:
            out = {}
    return out


def table_rows(comp):
    """Every row of a competition's table, with the size of the table it came from."""
    t = comp.get('table') or {}
    rows, groups = [], t.get('rows') or []
    if groups:
        rows = [('', groups)]
    for g in (t.get('groups') or []):
        rows.append((g.get('title') or g.get('name') or '', g.get('rows') or []))
    return rows


def app_clubs():
    """name -> crest, from the club index the pages already ship (one entry per club page)."""
    out = {}
    path = os.path.join(DATA, 'teams.js')
    if not os.path.exists(path):
        return out
    raw = io.open(path, encoding='utf-8').read()
    try:
        d = json.loads(raw[raw.find('{'):raw.rfind('}') + 1])
    except ValueError:
        return out
    for name, v in d.items():
        out[name] = (v or {}).get('c') or ''
    return out


def main():
    comps_meta = load_comps()
    clubs = app_clubs()                      # every club page the app has, name -> crest
    teams = {}                               # folded name -> entry
    for name, crest in clubs.items():
        teams[fold(name)] = {'n': name, 'c': crest, 'k': '', 'cn': '', 'r': 0, 's': 0.0}
    comps_out = []

    for key, weight in sorted(WEIGHT.items(), key=lambda kv: -kv[1]):
        path = os.path.join(DATA, 'comps', key + '.json')
        if not os.path.exists(path):
            continue
        comp = json.load(io.open(path, encoding='utf-8'))
        name = (comps_meta.get(key) or {}).get('n') or comp.get('name') or key
        crest = (comps_meta.get(key) or {}).get('c') or comp.get('crest') or ''
        comps_out.append({'k': key, 'n': name, 'c': crest, 's': weight})

        for gtitle, rows in table_rows(comp):
            n = len(rows)
            for i, r in enumerate(rows):
                tname = (r.get('team') or '').strip()
                if not tname:
                    continue
                rank = int(str(r.get('rank') or (i + 1)).strip() or (i + 1))
                bonus = RANK_BONUS * (1.0 - (rank - 1) / float(n - 1)) if n > 1 else RANK_BONUS
                score = round(weight + bonus, 2)
                k = fold(tname)
                cur = teams.get(k)
                if cur is None:
                    cur = teams[k] = {'n': tname, 'c': r.get('img') or '', 'k': '', 'cn': '',
                                      'r': 0, 's': 0.0}
                if not cur.get('c'):
                    cur['c'] = r.get('img') or ''
                if score > cur['s']:
                    cur['k'] = key
                    cur['cn'] = name + ((' \u00b7 ' + gtitle) if gtitle else '')
                    cur['r'] = rank
                    cur['s'] = score

    # a club in no table at all: the record the app holds decides where it sits
    for k, t in teams.items():
        if t['s']:
            continue
        ppg = 0.0
        path = os.path.join(DATA, 'teams')
        for f in glob.glob(os.path.join(path, '*.json')):
            try:
                d = json.load(io.open(f, encoding='utf-8'))
            except Exception:
                continue
            if fold(d.get('name') or '') != k:
                continue
            st = d.get('stats') or {}
            try:
                p = float(str(st.get('p') or 0) or 0)
                pts = float(str(st.get('pts') or 0) or 0)
            except ValueError:
                p = pts = 0.0
            ppg = (pts / p) if p else 0.0
            break
        t['s'] = round(10.0 + 2.0 * ppg, 2)

    pins = {}
    for i, name in enumerate(PIN):
        k = fold(name)
        if k in teams:
            pins[k] = i + 1
        else:
            print('  pinned club not found:', name)
    for k, t in teams.items():
        t['p'] = pins.get(k, 0)

    out_teams = sorted(teams.values(),
                       key=lambda t: (t['p'] if t['p'] else 1000 + (-t['s']), t['n']))
    for t in out_teams:
        if not t['p']:
            break
        print('  pinned %d: %s' % (t['p'], t['n']))
    payload = {'c': comps_out, 't': out_teams}
    js = 'window.ZFAV=' + json.dumps(payload, ensure_ascii=False, separators=(',', ':')) + ';\n'
    dst = os.path.join(DATA, 'fav_rank.js')
    io.open(dst, 'w', encoding='utf-8').write(js)
    print('comps %d  teams %d  bytes %d' % (len(comps_out), len(out_teams), len(js)))
    for t in out_teams[:10]:
        print('  %-22s %-28s %s' % (t['n'], t['cn'], t['s']))


if __name__ == '__main__':
    main()
