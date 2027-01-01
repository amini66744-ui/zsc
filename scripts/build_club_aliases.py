#!/usr/bin/env python3
"""data/club_aliases.json: the other feed's name for a club -> the name we print for it.

The two feeds name the same club differently: مان سيتي against مانشستر سيتي, كومو against
كومو 1907. Nothing here guesses by similarity. A pairing is only taken from a match both feeds
agree on: data/lsmap.json already pairs our fixture with the other feed's event, and each side
carries its own two club names, so the pair (their name, our name) is read off that match.

A club that appears with two different partners across matches keeps neither: an ambiguous
name is dropped rather than resolved to the wrong club.
"""
import io
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'data')


def load(p, d=None):
    try:
        return json.load(io.open(p, encoding='utf-8'))
    except Exception:
        return d if d is not None else {}


def main():
    pairs = (load(os.path.join(DATA, 'lsmap.json')).get('pairs') or {})
    ours = {}
    for name in ('matches.json',):
        for m in (load(os.path.join(DATA, name)).get('matches') or []):
            if m.get('id'):
                ours[str(m['id'])] = m
    comps = os.path.join(DATA, 'comps')
    for f in sorted(os.listdir(comps)):
        if not f.endswith('.json'):
            continue
        d = load(os.path.join(comps, f))
        for sec in ('upcoming', 'finished'):
            for m in (d.get(sec) or []):
                if m.get('id') and str(m['id']) not in ours:
                    ours[str(m['id'])] = m
    seen = {}
    for mid, p in pairs.items():
        m = ours.get(str(mid))
        if not m or not p.get('eid'):
            continue
        try:
            conf = float(p.get('confidence') or 0)
        except Exception:
            conf = 0
        if conf < 0.9:
            continue
        swap = bool(p.get('swap'))
        their_home, their_away = p.get('home') or '', p.get('away') or ''
        if swap:
            their_home, their_away = their_away, their_home
        for t_name, o_name in ((their_home, m.get('home')), (their_away, m.get('away'))):
            if not t_name or not o_name or t_name == o_name:
                continue
            seen.setdefault(t_name, set()).add(o_name)
    out = {}
    dropped = 0
    for t_name, names in seen.items():
        if len(names) == 1:
            out[t_name] = next(iter(names))
        else:
            dropped += 1
    path = os.path.join(DATA, 'club_aliases.json')
    json.dump(out, io.open(path, 'w', encoding='utf-8'), ensure_ascii=False,
              separators=(',', ':'), sort_keys=True)
    print('wrote', path, 'with', len(out), 'aliases; ambiguous names dropped:', dropped)
    for k in list(out)[:8]:
        print('  ', k, '->', out[k])


if __name__ == '__main__':
    main()
