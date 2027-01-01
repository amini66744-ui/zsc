#!/usr/bin/env python3
"""A club page for every club of a competition, keyed by its source club id.

Same rules as the Saudi clubs: the club's identity is its source id and its crest, never its
name, because names are shared between leagues. For each club in the competition this reads the
source's own squad call, and writes a club page with the crest the source prints for that club,
the country line, the squad with faces, the table position and the competition's fixtures.

A club whose crest cannot be matched to exactly one source club keeps the squad it already had,
and is counted in the report rather than given another club's players.

Usage: python3 scripts/build_comp_clubs.py laliga [seriea ...]
"""
import io
import json
import os
import re
import sys
import time
import datetime
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'data')
TEAMS = os.path.join(DATA, 'teams')
PLAYERS = os.path.join(DATA, 'players')
CACHE = '/tmp/zsc-squad-cache'
CAIRO = datetime.timezone(datetime.timedelta(hours=2))
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36'
GROUPS = ['G', 'D', 'M', 'F']
COMPS = {
    'saudi': {'cid': '7167', 'country': 'السعودية'},
    'laliga': {'cid': '1933', 'country': 'إسبانيا'},
    'seriea': {'cid': '3734', 'country': 'إيطاليا'},
    'epl': {'cid': '6811', 'country': 'إنجلترا'},
    # a European competition has no single country: each club keeps the country its own page
    # already carries from its league, and a club with no page yet simply has no country line
    'cl': {'cid': '12048', 'country': ''},
    'uel': {'cid': '89249', 'country': ''},
    'acl_asia': {'cid': '855126', 'country': ''},
    'bundesliga': {'cid': '2606', 'country': 'ألمانيا'},
    'ligue1': {'cid': '1985', 'country': 'فرنسا'},
    'primeira': {'cid': '54416', 'country': 'البرتغال'},
}
SPECIAL = {('saudi', 'الاتحاد'): 'اتحاد جدة', ('saudi', 'النصر'): 'النصر السعودي'}


def load(p, d=None):
    try:
        return json.load(io.open(p, encoding='utf-8'))
    except Exception:
        return d if d is not None else {}


def save(p, o):
    tmp = p + '.tmp'
    json.dump(o, io.open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    os.replace(tmp, p)


def ck(u):
    m = re.search(r'/teams/\d+/(\d+)\.png', str(u or ''))
    return m.group(1) if m else ''


def clean(t):
    return re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', t or '')).strip()


def fetch(url):
    return subprocess.run(['curl', '-s', '-L', '-m', '30', '-A', UA, url],
                          capture_output=True, text=True).stdout or ''


def clubs_of(cid):
    h = fetch('https://www.ysscores.com/ar/championship/%s/x' % cid)
    out = {}
    for a in re.finditer(r'<a [^>]*match_id="\d+"[^>]*>', h):
        tag = a.group(0)
        for side in ('home', 'away'):
            nm = re.search(side + r'_name="([^"]*)"', tag)
            lk = re.search(side + r'_link="[^"]*/team/(\d+)/', tag)
            im = re.search(side + r'_image="([^"]*)"', tag)
            if nm and lk and im:
                out[lk.group(1)] = {'name': clean(nm.group(1)), 'crest': im.group(1)}
    # a club that has only played a qualifying round is not in a match row on this page: it sits
    # in the page's own list of teams, and without this it kept no page at all
    for a in re.finditer(r'<a [^>]*href="[^"]*/team/(\d+)/[^"]*"[^>]*>(.{0,500}?)</a>', h, re.S):
        tid, inner = a.group(1), a.group(2)
        if tid in out:
            continue
        im = re.search(r'src="([^"]*/teams/[^"]+)"', inner)
        nm = re.search(r'<div class="info">([^<]+)</div>', inner)
        if im and nm:
            out[tid] = {'name': clean(nm.group(1)), 'crest': im.group(1)}
    # a club that has not played a round yet sits only in the rank table, whose own team link
    # carries its id and crest; without this it kept no page at all
    r = fetch('https://www.ysscores.com/ar/championship/%s/x-rank' % cid)
    for a in re.finditer(r'<a [^>]*href="[^"]*/team/(\d+)/[^"]*"[^>]*>(.{0,900}?)</a>', r, re.S):
        tid, inner = a.group(1), a.group(2)
        if tid in out:
            continue
        im = re.search(r'src="([^"]*/teams/[^"]+)"', inner)
        # the name cell also carries a status chip inside its own div, so the name is what sits
        # between the cell's opening tag and the next tag, not the whole cell
        nm = re.search(r'<div class="info">\s*([^<]{1,80})', inner)
        if im and nm and nm.group(1).strip():
            out[tid] = {'name': clean(nm.group(1)), 'crest': im.group(1)}
    return out


def squad(tid):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, str(tid) + '.json')
    if os.path.exists(p) and time.time() - os.path.getmtime(p) < 12 * 3600:
        return load(p, {})
    raw = fetch('https://www.ysscores.com/ar/get_players_team?team=%s&cb=%d'
                % (tid, int(time.time() * 1000)))
    try:
        d = json.loads(raw)
    except Exception:
        d = {}
    if d:
        io.open(p, 'w', encoding='utf-8').write(json.dumps(d, ensure_ascii=False))
    return d


def team_pages():
    """name -> (file, crest id, source id) for every club page the app already holds."""
    out = {}
    for p in os.listdir(TEAMS):
        if not p.endswith('.json'):
            continue
        t = load(os.path.join(TEAMS, p), {})
        nm = t.get('name')
        if nm:
            out.setdefault(nm, []).append((p, ck(t.get('crest')), str(t.get('srcId') or '')))
    return out


def build(key):
    cfg = COMPS[key]
    comp = load(os.path.join(DATA, 'comps', key + '.json'), {})
    ids = clubs_of(cfg['cid'])
    pages = team_pages()
    # crests used by clubs of other competitions, so a shared name can be recognised
    other = {}
    for p in os.listdir(os.path.join(DATA, 'comps')):
        if not p.endswith('.json') or p == key + '.json':
            continue
        d = load(os.path.join(DATA, 'comps', p), {})
        for sec in ('upcoming', 'finished'):
            for m in (d.get(sec) or []):
                for nm, cr in ((m.get('home'), m.get('hi')), (m.get('away'), m.get('ai'))):
                    if nm and cr:
                        other.setdefault(nm, set()).add(ck(cr))
    tbl = comp.get('table') or {}
    table = {r['team']: r for r in (tbl.get('rows') or [])}
    for g in (tbl.get('groups') or []):
        for r in (g.get('rows') or []):
            table.setdefault(r['team'], r)
    report = {'resolved': 0, 'unresolved': 0, 'nopage': 0}
    for tid, info in ids.items():
        nm, crest = info['name'], info['crest']
        # the club page this club already has: by source id first, then by crest
        page = None
        for name, rows in pages.items():
            for f, cr, sid in rows:
                if sid == str(tid) or (cr and cr == ck(crest)):
                    page = (name, f)
                    break
            if page:
                break
        # a page built from the other feed carries no source id, so the club above could not be
        # recognised by it; when exactly one such page carries this name it is this club, and it
        # is the page to fill rather than a second page for the same club
        if not page:
            same = pages.get(nm, [])
            if len(same) == 1 and not same[0][2]:
                page = (nm, same[0][0])
        # a name is shared only when the source prints a different crest under it somewhere else:
        # a club that plays in its league and in Europe keeps one crest, so it is the same club
        clash = [r for r in pages.get(nm, []) if r[2] != str(tid) and r[1] != ck(crest)]
        elsewhere = {c for c in other.get(nm, set()) if c and c != ck(crest)}
        shared = bool(elsewhere) or bool(clash)
        display = SPECIAL.get((key, nm)) or ((nm + ' ' + cfg['country']).strip() if (shared and cfg.get('country')) else nm)
        # a club the app already has a page for keeps the name that page carries: the identity is
        # the source id, and the label is whatever the rest of the app already calls him
        if page:
            display = page[0]
        keys = {nm, display}
        up = [m for m in (comp.get('upcoming') or []) if keys & {m.get('home'), m.get('away')}]
        fin = [m for m in (comp.get('finished') or []) if keys & {m.get('home'), m.get('away')}]
        for m in up + fin:
            for side in ('home', 'away'):
                if m.get(side) in keys:
                    m[side] = display
        row = table.get(nm) or table.get(display) or {}
        # the table row carries the label the app uses too, so it opens this club's page instead
        # of a name nothing answers to (the source's own AFC label against the app's Saudi one)
        for r2 in (row and [row] or []):
            r2['team'] = display
        d = squad(tid)
        sq = []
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
        if not sq:
            report['unresolved'] += 1
            continue
        sq.sort(key=lambda r: (GROUPS.index(r['grp']),
                               int(r['num']) if r['num'].isdigit() else 99, r['name']))
        old = load(os.path.join(TEAMS, page[1]), {}) if page else {}
        t = dict(old)
        t.update({'name': display, 'srcId': str(tid), 'crest': crest,
                  'country': cfg.get('country') or old.get('country') or '',
                  'upcoming': up, 'finished': fin, 'squad': sq,
                  'stats': {'p': row.get('p', ''), 'w': row.get('w', ''), 'd': row.get('d', ''),
                            'l': row.get('l', ''), 'gf': '', 'ga': '', 'gd': row.get('gd', ''),
                            'pts': row.get('pts', '')},
                  'tableRank': row.get('rank', '')})
        co = d.get('coach') or {}
        if co.get('title'):
            t['coach'] = {'name': clean(co.get('title')), 'img': co.get('image') or '',
                          'link': co.get('link') or ''}
        fn = page[1] if page else ('%s.json' % tid)
        save(os.path.join(TEAMS, fn), t)
        for r in sq:
            pp = os.path.join(PLAYERS, r['id'] + '.json')
            pl = load(pp, {})
            pl.update({'id': r['id'], 'name': r['name'] or pl.get('name', ''), 'team': display,
                       'num': r['num'] or pl.get('num', ''),
                       'position': r['pos'] or pl.get('position', ''),
                       'img': r['img'] or pl.get('img', ''), 'link': r['link'] or pl.get('link', '')})
            save(pp, pl)
        report['resolved'] += 1
        print('  %-22s id %-8s squad %2d up %2d fin %2d rank %s'
              % (display, tid, len(sq), len(up), len(fin), row.get('rank', '')), flush=True)
    save(os.path.join(DATA, 'comps', key + '.json'), comp)
    # the club indexes: the name the lists print, the file it opens, and the crest it resolves by
    tj = os.path.join(DATA, 'teams.js')
    raw = io.open(tj, encoding='utf-8').read()
    zt = json.loads(raw[raw.index('{'):raw.rindex('}') + 1])
    ti = os.path.join(DATA, 'team_index.js')
    raw2 = io.open(ti, encoding='utf-8').read()
    zi = json.loads(raw2[raw2.index('{'):raw2.rindex('}') + 1])
    zi.setdefault('crests', {})
    for p2 in os.listdir(TEAMS):
        if not p2.endswith('.json'):
            continue
        t = load(os.path.join(TEAMS, p2), {})
        if str(t.get('srcId') or '') not in ids:
            continue
        nm, cr = t.get('name'), t.get('crest')
        if not nm or not cr:
            continue
        zt[nm] = {'c': cr, 'f': p2}
        for size in ('64', '128', '150'):
            zi['crests'][re.sub(r'/teams/\d+/', '/teams/%s/' % size, cr)] = nm
    io.open(tj, 'w', encoding='utf-8').write('window.ZTEAMS=%s;\n'
                                             % json.dumps(zt, ensure_ascii=False, separators=(',', ':')))
    io.open(ti, 'w', encoding='utf-8').write('window.ZTINDEX=%s;\n'
                                             % json.dumps(zi, ensure_ascii=False, separators=(',', ':')))
    print('%s: resolved %d, squad not pulled %d' % (key, report['resolved'], report['unresolved']), flush=True)
    return report


def main():
    keys = sys.argv[1:] or ['laliga', 'seriea']
    for k in keys:
        if k not in COMPS:
            print('unknown competition', k)
            return 2
        print('===', k, flush=True)
        build(k)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
