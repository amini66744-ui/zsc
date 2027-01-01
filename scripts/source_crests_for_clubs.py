#!/usr/bin/env python3
"""Give every club page the crest the source prints for that club id.

Some club pages carry a badge taken from another source or from a stored file, so their identity
cannot be checked the way the Saudi pages were. This reads the competition pages, keeps the crest
the source prints beside each club id, and writes that crest into the club's own page, its index
entry and the crest index the club page resolves through. A club whose id the source does not
print keeps the crest it has.
"""
import io
import json
import os
import re
import glob
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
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
    idcrest = {}
    for cid in CHAMPS:
        h = subprocess.run(['curl', '-s', '-L', '-m', '30', '-A', UA,
                            'https://www.ysscores.com/ar/championship/%s/x' % cid],
                           capture_output=True, text=True).stdout or ''
        for a in re.finditer(r'<a [^>]*match_id="\d+"[^>]*>', h):
            tag = a.group(0)
            for side in ('home', 'away'):
                lk = re.search(side + r'_link="[^"]*/team/(\d+)/', tag)
                im = re.search(side + r'_image="([^"]*)"', tag)
                if lk and im:
                    idcrest.setdefault(lk.group(1), im.group(1))
    print('source ids with a crest:', len(idcrest), flush=True)
    fixed = kept = 0
    index = {}
    for p in sorted(glob.glob(os.path.join(TEAMS, '*.json'))):
        t = load(p, {})
        sid = str(t.get('srcId') or '')
        if not sid:
            continue
        want = idcrest.get(sid)
        if not want:
            kept += 1
            continue
        if ck(t.get('crest')) != ck(want):
            t['crest'] = want
            io.open(p + '.tmp', 'w', encoding='utf-8').write(
                json.dumps(t, ensure_ascii=False, indent=0))
            os.replace(p + '.tmp', p)
            fixed += 1
        index[os.path.basename(p)[:-5]] = {'name': t.get('name'), 'crest': want}
    print('crest replaced: %d, left as it was: %d' % (fixed, kept), flush=True)
    # the indexes the club page resolves through
    tj = os.path.join(DATA, 'teams.js')
    raw = io.open(tj, encoding='utf-8').read()
    zt = json.loads(raw[raw.index('{'):raw.rindex('}') + 1])
    for f, v in index.items():
        if v.get('name') in zt and v.get('crest'):
            zt[v['name']]['c'] = v['crest']
    io.open(tj, 'w', encoding='utf-8').write('window.ZTEAMS=%s;\n'
                                             % json.dumps(zt, ensure_ascii=False, separators=(',', ':')))
    ti = os.path.join(DATA, 'team_index.js')
    raw = io.open(ti, encoding='utf-8').read()
    zi = json.loads(raw[raw.index('{'):raw.rindex('}') + 1])
    zi.setdefault('crests', {})
    for f, v in index.items():
        if v.get('name') and v.get('crest'):
            for size in ('64', '128', '150'):
                zi['crests'][re.sub(r'/teams/\d+/', '/teams/%s/' % size, v['crest'])] = v['name']
    io.open(ti, 'w', encoding='utf-8').write('window.ZTINDEX=%s;\n'
                                             % json.dumps(zi, ensure_ascii=False, separators=(',', ':')))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
