#!/usr/bin/env python3
"""data/scorer_photos.json: a face per player, keyed by his club AND his name.

A scorer list from the other feed arrives with no picture at all, and a name alone is not
enough to pick one: two players share a name across leagues, and handing a man another man's
face is worse than showing none. So the key is the club plus the name, both normalised the
same way the page normalises them, and a row that finds no exact pair keeps the neutral mark.

Only the clubs of the competitions that have such a list are indexed, which keeps the file
small enough for a phone to read with the standings page.
"""
import io
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'data')
COMPS = ('laliga', 'seriea', 'cl', 'epl')


def nrm(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0670\u0640]', '', s)
    s = s.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا').replace('ٱ', 'ا')
    s = s.replace('ى', 'ي').replace('ة', 'ه')
    s = re.sub(r'[\s\-_.·()]', '', s)
    s = re.sub(r'^نادي', '', s)
    s = re.sub(r'^ال', '', s)
    return s


def nrmw(s):
    """The same letters as nrm, but the words stay apart and ج and غ are one letter: the other
    feed writes a man's name in the other order, and spells some names with the other letter."""
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0670\u0640]', '', s)
    s = s.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا').replace('ٱ', 'ا')
    s = s.replace('ى', 'ي').replace('ة', 'ه').replace('غ', 'ج')
    s = s.replace('،', ' ').replace(',', ' ')
    s = re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def main():
    clubs = set()
    for k in COMPS:
        p = os.path.join(DATA, 'comps', k + '.json')
        try:
            d = json.load(io.open(p, encoding='utf-8'))
        except Exception:
            continue
        for sec in ('upcoming', 'finished'):
            for m in (d.get(sec) or []):
                for side in ('home', 'away'):
                    if m.get(side):
                        clubs.add(nrm(m[side]))
    out = []
    pdir = os.path.join(DATA, 'players')
    for name in os.listdir(pdir):
        if not name.endswith('.json'):
            continue
        try:
            pl = json.load(io.open(os.path.join(pdir, name), encoding='utf-8'))
        except Exception:
            continue
        img = pl.get('img') or ''
        team = pl.get('team') or ''
        nm = pl.get('name') or ''
        if not img or not team or not nm:
            continue
        # only a face: the squad call hands out player pictures, never a club crest
        if '/teams/' in img or '/crest' in img:
            continue
        if nrm(team) not in clubs:
            continue
        out.append({'c': nrm(team), 'n': nrmw(nm), 'u': img})
    path = os.path.join(DATA, 'scorer_photos.json')
    json.dump(out, io.open(path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('wrote', path, 'with', len(out), 'faces for', len(clubs), 'clubs')


if __name__ == '__main__':
    main()
