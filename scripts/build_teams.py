#!/usr/bin/env python3
"""Build one page of data per club: his matches, his squad, his table, his numbers, his news.

Written as data/teams/<hash>.json with a small index in data/teams.js, so the club page
fetches one small file instead of every match and every player. Everything comes from files
we already store; nothing is invented, and a section with nothing behind it says so.
"""
import glob
import hashlib
import io
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
OUTDIR = os.path.join(DATA, 'teams')
INDEX = os.path.join(DATA, 'teams.js')

COMPS = {'lge': 'الدوري المصري', 'cup': 'كأس مصر', 'lc': 'كأس الرابطة',
         'super': 'السوبر المصري', 'acl': 'دوري أبطال أفريقيا', 'conf': 'كأس الكونفدرالية',
         'epl': 'الدوري الإنجليزي الممتاز', 'seriea': 'الدوري الإيطالي',
         'laliga': 'الدوري الإسباني'}

# the European leagues each live in their own file, so their clubs, fixtures and tables come
# from there and never touch the Egyptian feed
EXTRA_COMPS = ('epl', 'seriea', 'laliga')


ALIAS = {}


def load(name, default):
    path = os.path.join(DATA, name)
    try:
        return json.load(io.open(path, encoding='utf-8'))
    except Exception:
        return default


def up128(url):
    return (url or '').replace('/teams/64/', '/teams/128/')


def key(name):
    return hashlib.md5(name.encode('utf-8')).hexdigest()[:10]


def alias_map():
    try:
        raw = open(os.path.join(DATA, 'team_alias.js'), encoding='utf-8').read()
        return json.loads(re.search(r'=\s*(\{.*\})', raw, re.S).group(1))
    except Exception:
        return {}


def _nk(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)).strip()


def dedupe_squad(rows):
    """One row per player, and one player per shirt number.

    A squad is assembled from more than one source (lineups, the source's squad page, the player
    files), so the same man can arrive twice - once by id and once by name - and two men can end up
    on one number. The row we keep is the one with a page and a photo behind it.
    """
    def score(p):
        return (1 if str(p.get('id') or '').startswith('ls-') else 0,
                1 if str(p.get('img') or '').startswith('data/photos/') else 0,
                1 if p.get('num') else 0,
                1 if re.search(r'[\u0600-\u06FF]', str(p.get('name') or '')) else 0)
    by_id, by_name, out = {}, {}, []
    for p in sorted(rows, key=score, reverse=True):
        pid = str(p.get('id') or '')
        nm = _nk(p.get('name'))
        num = ''.join(ch for ch in str(p.get('num') or '') if ch.isdigit())
        if pid and pid in by_id:
            continue
        if nm and nm in by_name:
            # a name alone is not enough to merge two rows: the source lists the same man under
            # two ids with the same number, but two players can share a short name. Only merge when
            # the numbers agree or one of them has no number at all.
            other = by_name[nm]
            if num and other and num != other:
                pass
            else:
                continue
        if pid:
            by_id[pid] = 1
        if nm:
            by_name[nm] = num or (by_name.get(nm) or '')
        out.append(p)
    # a shirt number belongs to one player: the better row keeps it, the other loses the number
    seen = {}
    for p in out:
        num = ''.join(ch for ch in str(p.get('num') or '') if ch.isdigit())
        if not num:
            continue
        if num in seen:
            p['num'] = ''
        else:
            seen[num] = p.get('name')
    return out


def main():
    global ALIAS
    ALIAS = alias_map()
    fixtures = (load('matches.json', {}) or {}).get('matches') or []
    results = (load('results.json', {}) or {}).get('matches') or []
    crests = load('crests.json', {}) or {}
    standings = load('standings.json', {}) or {}
    news = (load('news.json', {}) or {}).get('items') or []
    club_news = load('club_news.json', {}) or {}

    comp_tables = {}
    for ck in EXTRA_COMPS:
        c = load(os.path.join('comps', ck + '.json'), {}) or {}
        fixtures = fixtures + (c.get('upcoming') or [])
        results = results + (c.get('finished') or [])
        comp_tables[ck] = ((c.get('table') or {}).get('rows') or [])

    teams = {}
    # never lose a club that already has a page: the index we ship is the floor, so a rebuild can
    # add clubs but cannot drop one just because this run's feeds do not mention it
    try:
        prev = json.loads(open(INDEX, encoding='utf-8').read().split('=', 1)[1].rstrip().rstrip(';'))
        for nm, ent in prev.items():
            old = load(os.path.join(OUTDIR, (ent or {}).get('f') or ''), {}) or {}
            # only keep a club that has something behind it; a key with nothing at all is a
            # duplicate spelling and would only add an empty page
            if (old.get('squad') or old.get('upcoming') or old.get('finished')
                    or (old.get('table') or {}).get('rows') or old.get('news')):
                teams[nm] = {'name': nm, 'crest': '', 'upcoming': [], 'finished': [], 'squad': []}
    except Exception:
        pass

    def team(name):
        name = ALIAS.get(name, name)
        if name not in teams:
            teams[name] = {'name': name, 'crest': '', 'upcoming': [], 'finished': [], 'squad': []}
        return teams[name]

    def put_crest(name, url):
        if not url:
            return
        t = team(name)
        if not t['crest'] or '/teams/128/' in url:
            t['crest'] = up128(url)

    for m in fixtures:
        for side, other, crest in (('home', 'away', m.get('hi')), ('away', 'home', m.get('ai'))):
            t = team(m.get(side) or '')
            if not m.get(side):
                continue
            t['upcoming'].append({
                'id': m.get('id') or '', 'comp': m.get('comp') or '',
                'compName': COMPS.get(m.get('comp') or '', m.get('comp') or ''),
                'round': m.get('round') or '', 'date': m.get('date') or '', 'time': m.get('time') or '',
                'home': m.get('home') or '', 'away': m.get('away') or '',
                'hi': m.get('hi') or '', 'ai': m.get('ai') or '',
                'venue': m.get('venue') or '', 'side': side,
            })
            put_crest(m.get(side) or '', crest)

    for m in results:
        score = (m.get('score') or '').replace(' ', '')
        parts = re.findall(r'\d+', score)
        hs = int(parts[0]) if len(parts) > 0 else None
        as_ = int(parts[1]) if len(parts) > 1 else None
        for side, crest in (('home', m.get('hi')), ('away', m.get('ai'))):
            name = m.get(side) or ''
            if not name:
                continue
            t = team(name)
            gf = hs if side == 'home' else as_
            ga = as_ if side == 'home' else hs
            res = ''
            if gf is not None and ga is not None:
                res = 'w' if gf > ga else ('d' if gf == ga else 'l')
            t['finished'].append({
                'id': m.get('id') or '', 'comp': m.get('comp') or '',
                'compName': COMPS.get(m.get('comp') or '', m.get('comp') or ''),
                'round': m.get('round') or '', 'date': m.get('date') or '', 'time': m.get('time') or '',
                'home': m.get('home') or '', 'away': m.get('away') or '',
                'hi': m.get('hi') or '', 'ai': m.get('ai') or '',
                'score': m.get('score') or '', 'side': side, 'result': res,
            })
            put_crest(name, crest)

    for name, url in crests.items():
        if name in teams:
            put_crest(name, url)

    # squads, from the player files we already store
    nats = {}
    for f in glob.glob(os.path.join(DATA, 'players', '*.json')):
        try:
            p = json.load(io.open(f, encoding='utf-8'))
        except Exception:
            continue
        club = p.get('team') or ''
        if not club:
            continue
        # the player file carries the source's long spelling while the club page is keyed on the
        # short one (بوروسيا دورتموند / دورتموند), so a player is placed through the same alias
        # map the club page resolves links with
        club = ALIAS.get(club, club)
        t = team(club)
        t['squad'].append({'id': p.get('id') or '', 'name': p.get('name') or '',
                           'num': p.get('num') or '', 'pos': p.get('position') or '',
                           'img': p.get('img') or '', 'nat': p.get('nat') or '',
                           'value': p.get('value') or ''})
        if p.get('nat'):
            nats.setdefault(club, {})
            nats[club][p['nat']] = nats[club].get(p['nat'], 0) + 1
        if p.get('crest'):
            put_crest(club, p['crest'])

    # the table: the league row, the African group he is in, or the source's own league table
    ls_tables = load(os.path.join(DATA, 'ls_tables.json'), {}) or {}
    def ls_rows(ckey):
        c = ((ls_tables.get('comps') or {}).get(ckey) or {})
        rows = []
        for r in (c.get('table') or []):
            rows.append({'rank': r.get('rank'), 'team': r.get('name'), 'img': r.get('img') or '',
                         'p': r.get('played'), 'w': r.get('won'), 'd': r.get('drawn'),
                         'l': r.get('lost'), 'gf': r.get('gf'), 'ga': r.get('ga'),
                         'gd': r.get('gd'), 'pts': r.get('points')})
        return rows

    def table_for(name):
        for ck in EXTRA_COMPS:
            rows = comp_tables.get(ck) or []
            if any(r.get('team') == name for r in rows):
                return {'name': COMPS[ck], 'rows': rows, 'highlight': name}
        for row in (standings.get('league') or []):
            if row.get('team') == name:
                return {'name': COMPS['lge'], 'rows': standings.get('league') or [], 'highlight': name}
        for comp in ('acl', 'conf'):
            for group in (standings.get(comp) or []):
                rows = group.get('rows') or []
                if any(r.get('team') == name for r in rows):
                    return {'name': COMPS[comp] + ' - مجموعة ' + str(group.get('group') or ''),
                            'rows': rows, 'highlight': name}
        # the English and Champions League tables the source publishes, for every club in them
        for ckey, label in (('epl', COMPS['epl']), ('seriea', COMPS['seriea']),
                            ('laliga', COMPS['laliga']), ('cl', 'دوري أبطال أوروبا')):
            rows = ls_rows(ckey)
            if any(r.get('team') == name for r in rows):
                rows.sort(key=lambda r: (-(r.get('pts') or 0), -(r.get('gd') or 0), -(r.get('gf') or 0)))
                for i, r in enumerate(rows, 1):
                    r['rank'] = i
                return {'name': label, 'rows': rows, 'highlight': name}
        return None

    index = {}
    os.makedirs(OUTDIR, exist_ok=True)
    # placeholders the source emits for an unnamed side: they are not clubs, and a club
    # called '-' or 'غير معروف' is a dead end, so they never reach the index or the pages
    PLACEHOLDERS = {'-', '--', '—', 'غير معروف', 'غير محدد', ''}
    for junk in [n for n in teams if n.strip() in PLACEHOLDERS or len(n.strip()) < 2]:
        teams.pop(junk, None)
        try:
            os.remove(os.path.join(OUTDIR, key(junk) + '.json'))
        except OSError:
            pass
    # a crest belongs to one club: where two clubs ended up with the same badge, the one with
    # fewer fixtures behind it loses the crest rather than showing another club's badge
    by_crest = {}
    for nm, t in teams.items():
        c = t.get('crest') or ''
        if not c:
            continue
        by_crest.setdefault(c, []).append(nm)
    for c, names in by_crest.items():
        if len(names) < 2:
            continue
        names.sort(key=lambda n: len(teams[n].get('upcoming') or []) + len(teams[n].get('finished') or []), reverse=True)
        for n in names[1:]:
            teams[n]['crest'] = ''

    for name, t in teams.items():
        squad = dedupe_squad(t['squad'])
        squad = sorted(squad, key=lambda p: (int(p['num']) if str(p.get('num') or '').isdigit() else 99, p['name']))
        t['squad'] = squad
        counts = nats.get(name) or {}
        country = ''
        if counts and squad:
            top, cnt = max(counts.items(), key=lambda kv: kv[1])
            if cnt >= max(2, int(len(squad) * 0.5)):
                country = top
        t['country'] = country
        t['upcoming'].sort(key=lambda m: (m['date'], m['time']))
        t['finished'].sort(key=lambda m: (m['date'], m['time']), reverse=True)
        # one row per fixture, and a played match cannot also be upcoming: the same match arrives
        # from more than one feed and used to be listed twice on the club page
        for fld in ('upcoming', 'finished'):
            best = {}
            for m in t.get(fld) or []:
                # the same fixture can arrive with a kickoff time from one feed and without it from
                # another, so the fixture is keyed on the clubs and the day, and the fuller row wins
                k = (_nk(m.get('home')), _nk(m.get('away')), str(m.get('date') or ''))
                score = sum(1 for f in ('time', 'score', 'round', 'id') if m.get(f))
                if k not in best or score > best[k][0]:
                    best[k] = (score, m)
            t[fld] = [v[1] for v in best.values()]
        done = {str(m.get('id')) for m in (t.get('finished') or []) if m.get('id')}
        if done:
            t['upcoming'] = [m for m in (t.get('upcoming') or []) if str(m.get('id')) not in done]
        played = [m for m in t['finished'] if m['result']]
        stats = {'p': len(played),
                 'w': sum(1 for m in played if m['result'] == 'w'),
                 'd': sum(1 for m in played if m['result'] == 'd'),
                 'l': sum(1 for m in played if m['result'] == 'l')}
        gf = ga = 0
        for m in played:
            parts = re.findall(r'\d+', (m.get('score') or '').replace(' ', ''))
            if len(parts) < 2:
                continue
            hs, as_ = int(parts[0]), int(parts[1])
            gf += hs if m['side'] == 'home' else as_
            ga += as_ if m['side'] == 'home' else hs
        stats['gf'], stats['ga'] = gf, ga
        stats['pts'] = stats['w'] * 3 + stats['d']
        t['stats'] = stats
        t['table'] = table_for(name)
        short = re.sub(r'^(ال|نادي )', '', name)
        items = []
        for it in news:
            title = it.get('t') or ''
            if name in title or (len(short) > 3 and short in title):
                items.append({'t': title, 'u': it.get('u') or ''})
            if len(items) >= 12:
                break
        if not items:
            # the club's own feed: asked by name, so a club the global feed never mentions still
            # has headlines about itself rather than an empty tab
            items = (club_news.get(name) or [])[:12]
        t['news'] = items
        fname = key(name) + '.json'
        json.dump(t, io.open(os.path.join(OUTDIR, fname), 'w', encoding='utf-8'),
                  ensure_ascii=False, separators=(',', ':'))
        index[name] = {'c': t['crest'], 'f': fname}

    body = 'window.ZTEAMS=%s;\n' % json.dumps(index, ensure_ascii=False, separators=(',', ':'))
    old = io.open(INDEX, encoding='utf-8').read() if os.path.exists(INDEX) else ''
    if old != body:
        io.open(INDEX, 'w', encoding='utf-8').write(body)
    print('team pages: %d clubs (%d with a squad, %d with fixtures)'
          % (len(teams), sum(1 for t in teams.values() if t['squad']),
             sum(1 for t in teams.values() if t['upcoming'] or t['finished'])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
