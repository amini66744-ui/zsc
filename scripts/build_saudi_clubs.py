#!/usr/bin/env python3
"""A club page for every Saudi club, keyed by its source club id.

The app's club pages were keyed by club name, and Egyptian and Saudi clubs share names, so
النصر opened with «مصر» under it and the Egyptian crest, and a renamed row opened a page with
no data behind it. This builds one page per Saudi club from the Saudi competition the app
already holds, with the club's own id, crest, country, squad, table position, fixtures and
scorers, and registers it under a display name that cannot be another club's: النصر السعودي,
الأهلي السعودي, الهلال السعودي, اتحاد جدة.
"""
import io
import json
import os
import re
import subprocess
import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'data')
TEAMS = os.path.join(DATA, 'teams')
PLAYERS = os.path.join(DATA, 'players')
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36'
CACHE = '/tmp/zsc-squad-cache'
CAIRO = datetime.timezone(datetime.timedelta(hours=2))
GROUPS = ['G', 'D', 'M', 'F']
SPECIAL = {'الاتحاد': 'اتحاد جدة', 'النصر': 'النصر السعودي'}
COUNTRY = 'السعودية'


def load(p, d=None):
    try:
        return json.load(io.open(p, encoding='utf-8'))
    except Exception:
        return d if d is not None else {}


def save(p, o):
    tmp = p + '.tmp'
    json.dump(o, io.open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    os.replace(tmp, p)


def ckey(u):
    m = re.search(r'/teams/\d+/(\d+)\.png', str(u or ''))
    return m.group(1) if m else ''


def clean(t):
    return re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', t or '')).strip()


def fetch(url):
    return subprocess.run(['curl', '-s', '-L', '-m', '30', '-A', UA, url],
                          capture_output=True, text=True).stdout or ''


def clubs():
    h = fetch('https://www.ysscores.com/ar/championship/7167/x')
    out = {}
    for a in re.finditer(r'<a [^>]*match_id="\d+"[^>]*>', h):
        tag = a.group(0)
        for side in ('home', 'away'):
            nm = re.search(side + r'_name="([^"]*)"', tag)
            lk = re.search(side + r'_link="[^"]*/team/(\d+)/', tag)
            im = re.search(side + r'_image="([^"]*)"', tag)
            if nm and lk and im:
                out[lk.group(1)] = {'name': clean(nm.group(1)), 'crest': im.group(1)}
    return out


def squad(tid):
    p = os.path.join(CACHE, str(tid) + '.json')
    if os.path.exists(p):
        return load(p, {})
    raw = fetch('https://www.ysscores.com/ar/get_players_team?team=%s&cb=%d'
                % (tid, int(datetime.datetime.now().timestamp() * 1000)))
    try:
        d = json.loads(raw)
    except Exception:
        d = {}
    if d:
        os.makedirs(CACHE, exist_ok=True)
        io.open(p, 'w', encoding='utf-8').write(json.dumps(d, ensure_ascii=False))
    return d


def main():
    comp = load(os.path.join(DATA, 'comps', 'saudi.json'), {})
    # every crest seen for a name in the other competitions, to know which names are shared
    other = {}
    for p in os.listdir(os.path.join(DATA, 'comps')):
        if not p.endswith('.json') or p == 'saudi.json':
            continue
        d = load(os.path.join(DATA, 'comps', p), {})
        for sec in ('upcoming', 'finished'):
            for m in (d.get(sec) or []):
                for nm, cr in ((m.get('home'), m.get('hi')), (m.get('away'), m.get('ai'))):
                    if nm and cr:
                        other.setdefault(nm, set()).add(ckey(cr))
    # a club page that already exists under the same name and wears a different crest is another
    # club: the Saudi one then carries the country word in its name so the two can never mix
    existing = {}
    for p in os.listdir(TEAMS):
        if not p.endswith('.json'):
            continue
        t = load(os.path.join(TEAMS, p), {})
        nm, cr, sid = t.get('name'), ckey(t.get('crest')), str(t.get('srcId') or '')
        if nm and cr:
            existing.setdefault(nm, []).append((cr, sid))
    ids = clubs()
    print('saudi clubs read:', len(ids), flush=True)
    table = {r['team']: r for r in ((comp.get('table') or {}).get('rows') or [])}
    by_id = {}
    for tid, info in ids.items():
        nm, crest = info['name'], info['crest']
        taken = [e for e in existing.get(nm, []) if e[0] != ckey(crest) and e[1] != str(tid)]
        shared = nm in other or bool(taken)
        display = SPECIAL.get(nm) or ((nm + ' السعودي') if shared else nm)
        # a fixture may still carry the source's plain name from an earlier pass, so both spellings
        # are read and the row is written back under the club's display name
        keys = {nm, display}
        up = [m for m in (comp.get('upcoming') or []) if keys & {m.get('home'), m.get('away')}]
        fin = [m for m in (comp.get('finished') or []) if keys & {m.get('home'), m.get('away')}]
        for m in up + fin:
            for side in ('home', 'away'):
                if m.get(side) in keys:
                    m[side] = display
        row = table.get(nm) or table.get(display) or {}
        sq = []
        d = squad(tid)
        for g in GROUPS:
            grp = d.get(g) or {}
            items = grp.values() if isinstance(grp, dict) else (grp or [])
            for pl in items:
                if isinstance(pl, dict) and pl.get('row_id'):
                    sq.append({'id': str(pl['row_id']), 'name': clean(pl.get('title')),
                               'num': str(pl.get('player_number') or ''),
                               'pos': clean(pl.get('position')), 'img': pl.get('image') or '',
                               'nat': clean(((pl.get('countries') or [{}])[0] or {}).get('title')),
                               'grp': g, 'link': pl.get('link') or ''})
        sq.sort(key=lambda r: (GROUPS.index(r['grp']), int(r['num']) if r['num'].isdigit() else 99, r['name']))
        scorers = [s for s in (comp.get('scorers') or []) if s.get('club') in (nm, display)]
        t = {'name': display, 'srcId': str(tid), 'crest': crest, 'country': COUNTRY,
             'upcoming': up, 'finished': fin, 'squad': sq,
             'stats': {'p': row.get('p', ''), 'w': row.get('w', ''), 'd': row.get('d', ''),
                       'l': row.get('l', ''), 'gf': '', 'ga': '', 'gd': row.get('gd', ''),
                       'pts': row.get('pts', '')},
             'table': None, 'news': [], 'scorers': scorers,
             'tableRank': row.get('rank', '')}
        co = d.get('coach') or {}
        if co.get('title'):
            t['coach'] = {'name': clean(co.get('title')), 'img': co.get('image') or '',
                          'link': co.get('link') or ''}
        # one page per club: if a page for this same source club already exists, that page is the
        # one updated, so the app never holds two pages for one club
        fn = None
        for p2 in os.listdir(TEAMS):
            if not p2.endswith('.json'):
                continue
            t2 = load(os.path.join(TEAMS, p2), {})
            if str(t2.get('srcId') or '') == str(tid):
                fn = p2
                break
        if not fn:
            fn = '%s.json' % tid
        save(os.path.join(TEAMS, fn), t)
        by_id[str(tid)] = {'name': display, 'file': fn, 'crest': crest}
        # the players' own files, so their pages open with the right club
        for r in sq:
            pp = os.path.join(PLAYERS, r['id'] + '.json')
            old = load(pp, {})
            old.update({'id': r['id'], 'name': r['name'] or old.get('name', ''), 'team': display,
                        'num': r['num'] or old.get('num', ''), 'position': r['pos'] or old.get('position', ''),
                        'img': r['img'] or old.get('img', ''), 'link': r['link'] or old.get('link', '')})
            save(pp, old)
        print('  %-16s id %-8s squad %2d  up %2d fin %2d  rank %s'
              % (display, tid, len(sq), len(up), len(fin), row.get('rank', '')), flush=True)

    # the index the club page resolves through: name -> file, and crest -> name
    tj = os.path.join(DATA, 'teams.js')
    raw = io.open(tj, encoding='utf-8').read()
    zt = json.loads(raw[raw.index('{'):raw.rindex('}') + 1])
    for tid, v in by_id.items():
        zt[v['name']] = {'c': v['crest'], 'f': v['file']}
    io.open(tj, 'w', encoding='utf-8').write('window.ZTEAMS=%s;\n'
                                             % json.dumps(zt, ensure_ascii=False, separators=(',', ':')))
    ti = os.path.join(DATA, 'team_index.js')
    raw = io.open(ti, encoding='utf-8').read()
    zi = json.loads(raw[raw.index('{'):raw.rindex('}') + 1])
    zi.setdefault('crests', {})
    for tid, v in by_id.items():
        for size in ('64', '128', '150'):
            zi['crests'][re.sub(r'/teams/\d+/', '/teams/%s/' % size, v['crest'])] = v['name']
    io.open(ti, 'w', encoding='utf-8').write('window.ZTINDEX=%s;\n'
                                             % json.dumps(zi, ensure_ascii=False, separators=(',', ':')))
    # the competition's own rows now open the club page that really is that club
    for r in ((comp.get('table') or {}).get('rows') or []):
        for tid, v in by_id.items():
            if r.get('team') == v['name']:
                r['link'] = v['name']
    save(os.path.join(DATA, 'comps', 'saudi.json'), comp)
    print('registered %d Saudi club pages' % len(by_id), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
