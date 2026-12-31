#!/usr/bin/env python3
"""One page of data per competition: its fixtures and results, its table, its scorers, its news.

The competition badge is the source's own championship crest, collected from the player files
(it prints the crest of every competition a player has numbers in). A competition the source
publishes no badge for keeps whatever marker the app already draws.
"""
import datetime
import glob
import io
import json
import os
import re
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
OUTDIR = os.path.join(DATA, 'comps')
INDEX = os.path.join(DATA, 'comps.js')

# app key -> (name, names the source uses for the same competition)
COMPS = [
    ('lge', 'الدوري المصري', ['الدوري المصري']),
    ('cup', 'كأس مصر', ['كأس مصر']),
    ('lc', 'كأس الرابطة', ['كأس الرابطة المصرية', 'كأس الرابطة']),
    ('acl', 'دوري أبطال أفريقيا', ['دوري أبطال أفريقيا']),
    ('conf', 'كأس الكونفدرالية', ['كأس الكونفيدرالية', 'كأس الكونفدرالية']),
    ('super', 'السوبر المصري', ['السوبر المصري']),
]


def load(name, default):
    try:
        return json.load(io.open(os.path.join(DATA, name), encoding='utf-8'))
    except Exception:
        return default


# A competition the source publishes no badge for in the player files still has one on its own
# match pages; read off the كأس مصر match page at ysscores (imgs.ysscores.com/championship/...).
KNOWN_BADGES = {
    'cup': 'https://imgs.ysscores.com/championship/128/17965660112550.png',
}


def badges():
    """competition name -> the source's championship crest, most common url wins."""
    counts = {}
    for f in glob.glob(os.path.join(DATA, 'players', '*.json')):
        try:
            p = json.load(io.open(f, encoding='utf-8'))
        except Exception:
            continue
        for c in (p.get('comps') or []):
            n, cr = (c.get('name') or '').strip(), c.get('crest') or ''
            if n and cr:
                counts.setdefault(n, Counter())[cr] += 1
    return {n: c.most_common(1)[0][0] for n, c in counts.items()}


def main():
    fixtures = (load('matches.json', {}) or {}).get('matches') or []
    results = (load('results.json', {}) or {}).get('matches') or []
    standings = load('standings.json', {}) or {}
    scorers = load('scorers.json', {}) or {}
    news = (load('news.json', {}) or {}).get('items') or []
    badge = badges()

    os.makedirs(OUTDIR, exist_ok=True)
    index = {}
    for key, name, aliases in COMPS:
        crest = KNOWN_BADGES.get(key, '')
        for a in aliases:
            if not crest and badge.get(a):
                crest = badge[a]
                break
        up = [m for m in fixtures if m.get('comp') == key]
        fin = [m for m in results if m.get('comp') == key]
        up.sort(key=lambda m: (m.get('date') or '', m.get('time') or ''))
        fin.sort(key=lambda m: (m.get('date') or '', m.get('time') or ''), reverse=True)
        table = None
        if key == 'lge':
            rows = standings.get('league') or []
            if rows:
                table = {'name': name, 'rows': rows, 'highlight': ''}
        elif key in ('acl', 'conf'):
            groups = standings.get(key) or []
            if groups:
                table = {'name': name, 'groups': groups, 'highlight': ''}
        sc = scorers.get(key) or scorers.get('lge' if key == 'lge' else key) or []
        items = []
        for it in news:
            t = it.get('t') or ''
            if name in t or any(a in t for a in aliases):
                items.append({'t': t, 'u': it.get('u') or ''})
            if len(items) >= 15:
                break
        # the global feed rarely names a competition, and when it does it usually offers one
        # headline. Whatever scripts/build_comp_news.py wrote for this competition is kept unless
        # the feed produced at least as much.
        try:
            prev = json.load(io.open(os.path.join(OUTDIR, key + '.json'), encoding='utf-8'))
            prev_news = prev.get('news') or []
        except Exception:
            prev_news = []
        if len(items) < len(prev_news):
            items = prev_news
        # a club's page hands back its whole run, last season included; a round group that
        # carries a 2025 result next to a 2026 fixture is wrong, so the season decides
        now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2)))
        if key in ('acl', 'conf'):
            start = '%d-07-01' % (now.year if now.month >= 7 else now.year - 1)
            before = len(up) + len(fin)
            up = [m for m in up if str(m.get('date') or '') >= start]
            fin = [m for m in fin if str(m.get('date') or '') >= start]
            dropped = before - len(up) - len(fin)
            if dropped:
                print('  %s: %d rows from an earlier season dropped' % (key, dropped))
        payload = {'key': key, 'name': name, 'crest': crest,
                   'upcoming': up, 'finished': fin, 'table': table,
                   'scorers': [{'player': s.get('player') or '', 'club': s.get('club') or '',
                                'goals': s.get('goals') or '', 'img': s.get('img') or '',
                                'id': s.get('id') or ''} for s in sc],
                   'news': items, 'transfers': []}
        json.dump(payload, io.open(os.path.join(OUTDIR, key + '.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False, separators=(',', ':'))
        index[key] = {'n': name, 'c': crest, 'f': key + '.json'}
        print('%-5s %-22s badge=%s upcoming=%d finished=%d table=%s scorers=%d'
              % (key, name, 'yes' if crest else 'NO', len(up), len(fin), 'yes' if table else 'no', len(sc)))

    # leagues built by their own script (the English, Italian and Spanish ones) keep their
    # entry and their file: this builder only owns the Egyptian and African competitions
    for fn in sorted(os.listdir(OUTDIR)):
        if not fn.endswith('.json'):
            continue
        k = fn[:-5]
        if k in index:
            continue
        try:
            e = json.load(io.open(os.path.join(OUTDIR, fn), encoding='utf-8'))
        except Exception as ex:
            print(k, 'index kept out:', ex)
            continue
        if not e.get('name'):
            continue
        index[k] = {'n': e.get('name'), 'c': e.get('crest') or '', 'f': fn}

    body = 'window.ZCOMPS=%s;\n' % json.dumps(index, ensure_ascii=False, separators=(',', ':'))
    old = io.open(INDEX, encoding='utf-8').read() if os.path.exists(INDEX) else ''
    if old != body:
        io.open(INDEX, 'w', encoding='utf-8').write(body)
    return 0


if __name__ == '__main__':
    sys.exit(main())
