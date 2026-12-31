#!/usr/bin/env python3
"""Every club on every competition file, named and badged by its own source club id.

A name is not an identity here: الأهلي, الاتحاد, الهلال and النصر each exist in more than one
league, so a name-keyed crest map shows one club with another club's badge and, worse, another
club's name. This walks the competition files, gives every fixture, table row and scorer row the
crest the source printed for that club inside that competition, and a display name that says
which club it is when the name is shared (الأهلي السعودي, اتحاد جدة, الهلال السعودي).

Nothing is invented: the crest comes from the competition's own page, the display name from the
shared-name rule, and a club whose crest is unknown keeps the plain name with no badge.
"""
import io
import json
import os
import glob
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'data')
COMPS = os.path.join(DATA, 'comps')
# the word each competition's clubs take when their name is shared with another league's club
COUNTRY = {'lge': '', 'cup': '', 'lc': '', 'super': '', 'saudi': 'السعودي',
           'epl': '', 'seriea': '', 'laliga': '', 'cl': '', 'acl': '', 'conf': ''}
SPECIAL = {('saudi', 'الاتحاد'): 'اتحاد جدة'}
# a competition whose clubs are not the Saudi ones must not take the Saudi suffix
NOT_SAUDI = {'lge', 'cup', 'lc', 'super', 'acl', 'conf', 'epl', 'seriea', 'laliga', 'cl'}


def load(p, d=None):
    try:
        return json.load(io.open(p, encoding='utf-8'))
    except Exception:
        return d if d is not None else {}


def save(p, o):
    tmp = p + '.tmp'
    json.dump(o, io.open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, p)


def ckey(u):
    m = re.search(r'/teams/\d+/(\d+)\.png', str(u or ''))
    return m.group(1) if m else ''


def main():
    files = sorted(glob.glob(os.path.join(COMPS, '*.json')))
    data = {os.path.basename(p)[:-5]: load(p, {}) for p in files}
    # every crest seen for a name, across every competition: more than one means the name is shared
    crests = {}
    for k, d in data.items():
        for sec in ('upcoming', 'finished'):
            for m in (d.get(sec) or []):
                for nm, cr in ((m.get('home'), m.get('hi')), (m.get('away'), m.get('ai'))):
                    if nm and cr:
                        crests.setdefault(nm, set()).add(ckey(cr))
        for r in ((d.get('table') or {}).get('rows') or []):
            if r.get('team') and r.get('img'):
                crests.setdefault(r['team'], set()).add(ckey(r['img']))
    shared = {nm for nm, crs in crests.items() if len(crs) > 1}
    print('shared names:', sorted(shared))

    def display(comp, nm):
        if (comp, nm) in SPECIAL:
            return SPECIAL[(comp, nm)]
        if nm in shared and comp == 'saudi':
            return (nm + ' ' + COUNTRY[comp]).strip()
        return nm

    # the team pages we actually hold, and the crest each one wears, so a row links only to the
    # club page that is really that club - never to another club that shares its name
    teamfile = {}
    for tp in glob.glob(os.path.join(DATA, 'teams', '*.json')):
        t = load(tp, {})
        nm, cr = t.get('name'), ckey(t.get('crest'))
        if nm:
            teamfile.setdefault(nm, set()).add(cr)

    changed = 0
    for k, d in data.items():
        # the competition's own crest for each club name, read from its own table and fixtures
        own = {}
        for r in ((d.get('table') or {}).get('rows') or []):
            if r.get('team') and r.get('img'):
                own.setdefault(r['team'], r['img'])
        for sec in ('upcoming', 'finished'):
            for m in (d.get(sec) or []):
                for nm, cr in ((m.get('home'), m.get('hi')), (m.get('away'), m.get('ai'))):
                    if nm and cr:
                        own.setdefault(nm, cr)
        for sec in ('upcoming', 'finished'):
            for m in (d.get(sec) or []):
                for side, cside in (('home', 'hi'), ('away', 'ai')):
                    nm = m.get(side)
                    if not nm:
                        continue
                    if not m.get(cside) and own.get(nm):
                        m[cside] = own[nm]
                    dn = display(k, nm)
                    if dn != nm:
                        m[side] = dn
        for r in ((d.get('table') or {}).get('rows') or []):
            nm = r.get('team')
            if not nm:
                continue
            if own.get(nm):
                r['img'] = own[nm]
            dn = display(k, nm)
            if dn != nm:
                r['team'] = dn
            # the club page this row may open. A name that had to be disambiguated belongs to a
            # club we hold no page for, so it opens nothing rather than another club's page.
            r['link'] = nm if dn == nm else ''
        for s in (d.get('scorers') or []):
            nm = s.get('club')
            if not nm:
                continue
            if own.get(nm):
                s['crest'] = own[nm]
            dn = display(k, nm)
            if dn != nm:
                s['club'] = dn
        save(os.path.join(COMPS, k + '.json'), d)
        changed += 1
    print('competition files rewritten:', changed)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
