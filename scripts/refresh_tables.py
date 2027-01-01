#!/usr/bin/env python3
"""The table and the scorers of every competition, read again from the source.

Only those two blocks of data/comps/<key>.json are rewritten. The fixtures, the club pages and
the player files are the heavy build's job; this script exists to be cheap enough to run on
GitHub's own machines every few minutes, which is what keeps a goal in the scorers list and a
finished match in the table with nobody running anything.

Every competition the app carries is read, the old leagues and the new ones alike. A read that
comes back empty leaves that competition's file exactly as it was, so a bad run can never blank
a table.
"""
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import build_data as bd      # noqa: E402
import build_league as bl    # noqa: E402

DATA = os.path.join(ROOT, 'data')
OUTDIR = os.path.join(DATA, 'comps')

# key, source competition id, source page name, the source prints it in sections
COMPS = [
    ('lge', '58553', 'Egyptian-League', False),
    ('cup', '58881', 'Egypt-Cup', False),
    ('lc', '560100', 'Egyptian-League-Cup', False),
    ('acl', '77783', 'CAF-Champions-League', True),
    ('conf', '76684', 'CAF-Confederation-Cup', True),
    ('epl', '6811', 'Premier-League', False),
    ('laliga', '1933', 'LaLiga', False),
    ('seriea', '3734', 'Serie-A', False),
    ('cl', '12048', 'UEFA-Champions-League', False),
    ('saudi', '7167', 'Saudi-Pro-League', False),
    ('uel', '89249', 'UEFA-Europa-League', False),
    ('bundesliga', '2606', 'Bundesliga', False),
    ('ligue1', '1985', 'Ligue-1', False),
    ('primeira', '54416', 'Liga-Portugal', False),
    ('acl_asia', '855126', 'AFC-Champions-League-Elite', True),
]


def load(p, d=None):
    try:
        return json.load(io.open(p, encoding='utf-8'))
    except Exception:
        return d if d is not None else {}


def team_labels():
    """source club id -> the label the app already calls that club. A club is its source id,
    never its name: the source prints الهلال where the app prints الهلال السعودي."""
    out = {}
    d = os.path.join(DATA, 'teams')
    for f in os.listdir(d):
        if not f.endswith('.json'):
            continue
        t = load(os.path.join(d, f))
        if t.get('srcId') and t.get('name'):
            out[str(t['srcId'])] = t['name']
    return out


def relabel(table, labels):
    """Every row carries the app's own label for the club its source id names."""
    src = {}
    for r in (table or {}).get('rows') or []:
        src[r.get('team')] = r
        if r.get('tid') and labels.get(str(r['tid'])):
            r['team'] = labels[str(r['tid'])]
            r['link'] = r['team']
    for g in (table or {}).get('groups') or []:
        for r in g.get('rows') or []:
            src[r.get('team')] = r
            if r.get('tid') and labels.get(str(r['tid'])):
                r['team'] = labels[str(r['tid'])]
                r['link'] = r['team']
    return src


def carry(old_table, new_table):
    """A refreshed table keeps the extra field the app reads off a row it already had: the
    club label a row links to is not printed on the rank page, and it must not be lost."""
    def rows_of(t):
        out = {}
        for r in (t or {}).get('rows') or []:
            out[r.get('team')] = r
        for g in (t or {}).get('groups') or []:
            for r in g.get('rows') or []:
                out[r.get('team')] = r
        return out
    old = rows_of(old_table)
    for r in (new_table or {}).get('rows') or []:
        o = old.get(r.get('team')) or {}
        if o.get('link') and not r.get('link'):
            r['link'] = o['link']
    for g in (new_table or {}).get('groups') or []:
        for r in g.get('rows') or []:
            o = old.get(r.get('team')) or {}
            if o.get('link') and not r.get('link'):
                r['link'] = o['link']
    return new_table


def carry_rows(old_list, new_list):
    """The same for a scorer row: the club crest the app draws beside the club name is not on
    the goals page, and a row keeps the one it already had."""
    old = {}
    for r in old_list or []:
        if r.get('player'):
            old[r['player']] = r
    for r in new_list or []:
        o = old.get(r.get('player')) or {}
        for k in ('crest', 'id'):
            if o.get(k) and not r.get(k):
                r[k] = o[k]
    return new_list


def same(a, b):
    return json.dumps(a, ensure_ascii=False, sort_keys=True) == \
           json.dumps(b, ensure_ascii=False, sort_keys=True)


def stamp():
    import datetime
    return datetime.datetime.now(
        datetime.timezone(datetime.timedelta(hours=2))).strftime('%Y%m%d%H%M%S')


def main():
    changed, read, kept = [], 0, []
    labels = team_labels()
    for key, cid, slug, zones in COMPS:
        path = os.path.join(OUTDIR, key + '.json')
        comp = load(path)
        if not comp:
            kept.append((key, 'no file'))
            continue
        table = None
        if zones:
            groups = bl.table_zones(cid, slug, {})
            if groups:
                table = {'name': comp.get('name') or '', 'groups': groups, 'highlight': ''}
        else:
            rows = bl.table(cid, slug, {}, comp.get('name') or '', 40)
            if rows:
                table = {'name': comp.get('name') or '', 'rows': rows, 'highlight': ''}
        bd.COMPS[key] = (cid, slug)
        sc = bd.scorers(key)
        if not table and not sc:
            kept.append((key, 'source did not answer'))
            continue
        read += 1
        before = (comp.get('table'), comp.get('scorers'))
        if table:
            relabel(table, labels)
            comp['table'] = carry(comp.get('table'), table)
        if sc:
            comp['scorers'] = carry_rows(comp.get('scorers'), sc)
        if not same(before, (comp.get('table'), comp.get('scorers'))):
            json.dump(comp, io.open(path, 'w', encoding='utf-8'), ensure_ascii=False,
                      separators=(',', ':'))
            changed.append(key)
        n = 0
        if table:
            n = len(table.get('rows') or [])
            for g in table.get('groups') or []:
                n += len(g.get('rows') or [])
        print('%-11s table %-3s scorers %-3s %s' % (
            key, n if table else '-', len(sc or []),
            'changed' if key in changed else ''), flush=True)
    if changed:
        json.dump({'v': stamp()}, io.open(os.path.join(DATA, 'build.json'), 'w',
                                          encoding='utf-8'), ensure_ascii=False)
    print('read %d of %d, changed %d, kept %d %s'
          % (read, len(COMPS), len(changed), len(kept), kept or ''), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
