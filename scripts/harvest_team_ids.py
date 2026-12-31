#!/usr/bin/env python3
"""A source id for every club the app shows.

The competition pages name the clubs they list with their ids; a club that only appears in a cup
tie or a Champions League night is named on that match page instead. This reads both, writes the
name -> id map to data/team_srcids.json, and reports any club it still cannot find. Nothing is
guessed: a name is only mapped to the id the source printed beside it.
"""
import io
import json
import os
import re
import sys
import glob
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import build_data as bd  # noqa: E402

DATA = os.path.join(ROOT, 'data')
OUT = os.path.join(DATA, 'team_srcids.json')
CHAMPS = {'lge': '58553', 'cup': '58881', 'lc': '560100', 'acl': '77783', 'conf': '76684',
          'super': '34290', 'epl': '6811', 'seriea': '3734', 'laliga': '1933',
          'cl': '12048', 'saudi': '7167'}


def nk(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)).strip()


def main():
    ids = {}
    for key, cid in CHAMPS.items():
        h = bd.get('championship/%s/x' % cid)
        for m in re.finditer(r'<a [^>]*match_id="\d+"[^>]*>', h):
            tag = m.group(0)
            hn = re.search(r'home_name="([^"]*)"', tag)
            an = re.search(r'away_name="([^"]*)"', tag)
            hl = re.search(r'home_link="[^"]*/team/(\d+)/', tag)
            al = re.search(r'away_link="[^"]*/team/(\d+)/', tag)
            for nm, i in ((bd.clean(hn.group(1)) if hn else '', hl.group(1) if hl else ''),
                          (bd.clean(an.group(1)) if an else '', al.group(1) if al else '')):
                if nm and i and nm not in ids:
                    ids[nm] = i
    print('from competition pages:', len(ids), flush=True)

    want = []
    for p in glob.glob(os.path.join(DATA, 'teams', '*.json')):
        try:
            d = json.load(io.open(p, encoding='utf-8'))
        except Exception:
            continue
        nm = d.get('name') or ''
        if nm and nm not in ids:
            want.append(nm)
    want = sorted(set(want))
    print('clubs still unnamed:', len(want), flush=True)

    # every fixture the app holds, so each club's own id is read off a page that names it
    mids = set()
    for p in glob.glob(os.path.join(DATA, 'comps', '*.json')):
        try:
            d = json.load(io.open(p, encoding='utf-8'))
        except Exception:
            continue
        for sec in ('upcoming', 'finished'):
            for m in (d.get(sec) or []):
                if m.get('id'):
                    mids.add(str(m['id']))
    mids = sorted(mids)
    print('match pages to read:', len(mids), flush=True)

    def read(mid):
        h = bd.get('match/%s' % mid)
        found = []
        for m in re.finditer(r'<a[^>]*team/(\d+)/[^"]*"[^>]*>(.*?)</a>', h, re.S):
            t = bd.clean(re.sub(r'<[^>]+>', ' ', m.group(2)))
            if t and len(t) < 40:
                found.append((t, m.group(1)))
        return found

    with ThreadPoolExecutor(max_workers=8) as ex:
        for n, rows in enumerate(ex.map(read, mids), 1):
            for nm, i in rows:
                if nm not in ids:
                    ids[nm] = i
            if n % 100 == 0:
                print('%d/%d match pages read, ids=%d' % (n, len(mids), len(ids)), flush=True)

    json.dump(ids, io.open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    still = [n for n in want if n not in ids]
    print('written %d ids, %d clubs still unnamed' % (len(ids), len(still)), flush=True)
    if still:
        print('unnamed:', ', '.join(still[:40]), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
