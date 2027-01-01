#!/usr/bin/env python3
"""A club page's source id is the id of the club whose crest it wears.

An earlier pass resolved ids by name and gave several pages the same id, so two different clubs
could claim one id and a builder could then write one club's squad onto another club's page. This
rebuilds the crest -> id index from the source's competition pages and sets each page's id from
its own crest. A crest that the source prints under more than one id, or under none, leaves the
page without an id rather than a guessed one.
"""
import io
import json
import os
import re
import glob
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
TEAMS = os.path.join(DATA, 'teams')
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36'
CHAMPS = ['58553', '58881', '560100', '77783', '76684', '34290', '6811', '3734', '1933', '12048', '7167']


def load(p, d=None):
    try:
        return json.load(io.open(p, encoding='utf-8'))
    except Exception:
        return d if d is not None else {}


def ck(u):
    m = re.search(r'/teams/\d+/(\d+)\.png', str(u or ''))
    return m.group(1) if m else ''


def main():
    crest_ids = {}
    for cid in CHAMPS:
        h = subprocess.run(['curl', '-s', '-L', '-m', '30', '-A', UA,
                            'https://www.ysscores.com/ar/championship/%s/x' % cid],
                           capture_output=True, text=True).stdout or ''
        for a in re.finditer(r'<a [^>]*match_id="\d+"[^>]*>', h):
            tag = a.group(0)
            for side in ('home', 'away'):
                lk = re.search(side + r'_link="[^"]*/team/(\d+)/', tag)
                im = re.search(side + r'_image="([^"]*)"', tag)
                if lk and im and ck(im.group(1)):
                    crest_ids.setdefault(ck(im.group(1)), set()).add(lk.group(1))
    uniq = {c: next(iter(v)) for c, v in crest_ids.items() if len(v) == 1}
    print('crests mapping to exactly one club:', len(uniq), 'ambiguous:', len(crest_ids) - len(uniq))
    set_n = cleared = kept = 0
    for p in glob.glob(os.path.join(TEAMS, '*.json')):
        t = load(p, {})
        cr = ck(t.get('crest'))
        want = uniq.get(cr, '')
        have = str(t.get('srcId') or '')
        if want:
            if have != want:
                t['srcId'] = want
                set_n += 1
            else:
                kept += 1
        elif have:
            t.pop('srcId', None)
            cleared += 1
        io.open(p + '.tmp', 'w', encoding='utf-8').write(json.dumps(t, ensure_ascii=False, indent=0))
        os.replace(p + '.tmp', p)
    print('ids set: %d, already right: %d, cleared (no single club for that crest): %d'
          % (set_n, kept, cleared))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
