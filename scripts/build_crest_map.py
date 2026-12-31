#!/usr/bin/env python3
"""The crest map, built so a shared club name can never resolve to another club's badge.

Egyptian and Saudi clubs share names (الأهلي, الاتحاد, الهلال, النصر), so a name-keyed map with
one entry per name silently keeps whichever crest was written last. This collects every crest the
source prints for every club across the competitions the app carries, keyed by source club id.
A name is only kept in the name map when every crest seen under it is the same one; a name that
points at two clubs is dropped from the name map entirely, so the pages that still fall back to a
name simply show nothing rather than the wrong badge.

Writes media-map.js: window.ZCLUBID (club id -> crest) and window.ZCREST (name -> crest, safe names
only) plus window.ZCRESTDUP (the names that were dropped and why).
"""
import io
import json
import os
import glob

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'data')
OUT = os.path.join(ROOT, 'media-map.js')


def load(p, d=None):
    try:
        return json.load(io.open(p, encoding='utf-8'))
    except Exception:
        return d if d is not None else {}


def main():
    by_name, by_id = {}, {}
    for p in glob.glob(os.path.join(DATA, 'comps', '*.json')):
        d = load(p, {})
        for sec in ('upcoming', 'finished'):
            for m in (d.get(sec) or []):
                for nm, cr in ((m.get('home'), m.get('hi')), (m.get('away'), m.get('ai'))):
                    if nm and cr:
                        by_name.setdefault(nm, set()).add(cr)
        for r in ((d.get('table') or {}).get('rows') or []):
            if r.get('team') and r.get('img'):
                by_name.setdefault(r['team'], set()).add(r['img'])
        for s in (d.get('scorers') or []):
            if s.get('club') and s.get('crest'):
                by_name.setdefault(s['club'], set()).add(s['crest'])
    for p in glob.glob(os.path.join(DATA, 'teams', '*.json')):
        t = load(p, {})
        nm, cr, tid = t.get('name'), t.get('crest'), t.get('srcId')
        if nm and cr:
            by_name.setdefault(nm, set()).add(cr)
        if tid and cr:
            by_id[str(tid)] = cr
        for sec in ('upcoming', 'finished'):
            for m in (t.get(sec) or []):
                for who, c in ((m.get('home'), m.get('hi')), (m.get('away'), m.get('ai'))):
                    if who and c:
                        by_name.setdefault(who, set()).add(c)

    safe, dup = {}, {}
    for nm, crs in by_name.items():
        if len(crs) == 1:
            safe[nm] = next(iter(crs))
        else:
            dup[nm] = sorted(crs)
    io.open(OUT, 'w', encoding='utf-8').write(
        '/* ZSC club crests. Built from the source per competition, keyed by source club id.\n'
        '   A club name that points at more than one club is left out of ZCREST on purpose, so a\n'
        '   page falling back to a name shows no badge instead of another club\'s badge. */\n'
        'window.ZCLUBID=%s;\nwindow.ZCREST=%s;\nwindow.ZCRESTDUP=%s;\n'
        % (json.dumps(by_id, ensure_ascii=False, separators=(',', ':')),
           json.dumps(safe, ensure_ascii=False, separators=(',', ':')),
           json.dumps(dup, ensure_ascii=False, separators=(',', ':'))))
    print('club ids %d, safe names %d, shared names dropped %d' % (len(by_id), len(safe), len(dup)))
    for nm in ('الأهلي', 'الهلال', 'الاتحاد', 'النصر'):
        print(' ', nm, 'dropped' if nm in dup else safe.get(nm))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
