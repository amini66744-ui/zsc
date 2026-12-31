#!/usr/bin/env python3
"""A club's source id, resolved by its crest.

Two clubs can share a name: الأهلي, الهلال, النصر and الاتحاد all exist in Egypt and in Saudi
Arabia, and a name-keyed map hands one of them the other's squad. The crest does not collide,
so this reads the competition pages, keeps the crest the source prints beside each club's id,
and writes both a crest-keyed and a name-keyed index. A team whose crest matches takes that id;
a team whose name points at more than one id and whose crest is unknown is left alone rather
than guessed.
"""
import io
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import subprocess  # noqa: E402

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122 Safari/537.36'


def clean(t):
    return re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', t or '')).strip()


def page(cid):
    return subprocess.run(['curl', '-s', '-L', '-m', '30', '-A', UA,
                           'https://www.ysscores.com/ar/championship/%s/x' % cid],
                          capture_output=True, text=True).stdout or ''

DATA = os.path.join(ROOT, 'data')
OUT = os.path.join(DATA, 'team_ids_crest.json')
CHAMPS = {'lge': '58553', 'cup': '58881', 'lc': '560100', 'acl': '77783', 'conf': '76684',
          'super': '34290', 'epl': '6811', 'seriea': '3734', 'laliga': '1933',
          'cl': '12048', 'saudi': '7167'}


def main():
    by_crest, by_name = {}, {}
    for key, cid in CHAMPS.items():
        h = page(cid)
        n = 0
        for m in re.finditer(r'<a [^>]*match_id="\d+"[^>]*>', h):
            tag = m.group(0)
            for side in ('home', 'away'):
                nm = re.search(side + r'_name="([^"]*)"', tag)
                lk = re.search(side + r'_link="[^"]*/team/(\d+)/', tag)
                im = re.search(side + r'_image="([^"]*)"', tag)
                if not (nm and lk):
                    continue
                name, tid, crest = clean(nm.group(1)), lk.group(1), (im.group(1) if im else '')
                if crest:
                    by_crest[crest] = tid
                by_name.setdefault(name, [])
                pair = [tid, crest]
                if pair not in by_name[name]:
                    by_name[name].append(pair)
                n += 1
        print('%s: %d clubs read' % (key, n), flush=True)
    json.dump({'by_crest': by_crest, 'by_name': by_name},
              io.open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('crest index %d, names %d' % (len(by_crest), len(by_name)), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
