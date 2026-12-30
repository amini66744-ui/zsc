#!/usr/bin/env python3
"""Player photos from Wikidata, checked structurally instead of by reading article text.

For a club we ask Wikidata one question: which people are (a) humans, (b) association football
players, (c) members of this club, and (d) have an image (P18). The answer is a name-to-photo map
that does not depend on how any Wikipedia article is written.

The names we key on are the names our own pages print (livescore writes "فيرتز، فلوريان", so the
reversed order is matched too). A name that fits two different clubs is only taken when the club
we show the player under is one of them; otherwise the placeholder stays.

Everything is cached in data/wd_cache.json so a re-run only asks for what is new, and the page
only ever reads the finished data/player_photos.json.
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
CACHE = os.path.join(DATA, 'wd_cache.json')
PHOTOS = os.path.join(DATA, 'player_photos.json')
UA = 'zsc-app/1.0 (https://github.com/amini66744-ui/zsc)'
CLUB_Q = """
SELECT ?c WHERE {
  SERVICE wikibase:mwapi {
    bd:serviceParam wikibase:api "EntitySearch" ;
                    wikibase:endpoint "www.wikidata.org" ;
                    mwapi:search "%s" ; mwapi:language "ar" .
    ?c wikibase:apiOutputItem mwapi:item .
  }
  ?c wdt:P31 wd:Q476028 .
} LIMIT 3
"""
SPARQL = 'https://query.wikidata.org/sparql'
PLAYER_Q = """
SELECT ?p ?ar ?en ?img WHERE {
  ?p wdt:P31 wd:Q5 ; wdt:P106 wd:Q937857 ; wdt:P54 wd:%s ; wdt:P18 ?img .
  OPTIONAL { ?p rdfs:label ?ar FILTER(lang(?ar) = "ar") }
  OPTIONAL { ?p rdfs:label ?en FILTER(lang(?en) = "en") }
}
"""


def nk(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    s = re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def curl(url, data=None, timeout=60):
    cmd = ['curl', '-s', '-L', '-m', str(timeout), '-H', 'User-Agent: ' + UA]
    if data is not None:
        cmd += ['-H', 'Accept: application/sparql-results+json', '--data-urlencode', 'query=' + data]
    cmd.append(url)
    return subprocess.run(cmd, capture_output=True, text=True).stdout or ''


def load(path, default):
    try:
        return json.load(open(path, encoding='utf-8'))
    except Exception:
        return default


def save(path, obj):
    tmp = path + '.tmp'
    json.dump(obj, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    os.replace(tmp, path)


def club_qid(name, cache):
    if name in cache:
        return cache[name]
    qid = ''
    for term in (name, re.sub(r'^(نادي|نادى)\s+', '', name)):
        raw = curl(SPARQL, data=CLUB_Q % term.replace('"', ''), timeout=40)
        try:
            rows = json.loads(raw)['results']['bindings']
        except Exception:
            rows = []
        if rows:
            qid = rows[0]['c']['value'].rsplit('/', 1)[-1]
            break
        time.sleep(0.6)
    if not qid:
        qid = fuzzy_club(name)
    cache[name] = qid
    return qid


def fuzzy_club(name):
    """livescore spells some clubs its own way; take the football club whose label is closest."""
    import difflib
    target = nk(name)
    best, score = '', 0.0
    for term in (name, ' '.join(target.split()[:2]), target.split()[0] if target else ''):
        if not term:
            continue
        q = """
        SELECT ?c ?label WHERE {
          SERVICE wikibase:mwapi {
            bd:serviceParam wikibase:api "EntitySearch" ;
                            wikibase:endpoint "www.wikidata.org" ;
                            mwapi:search "%s" ; mwapi:language "ar" .
            ?c wikibase:apiOutputItem mwapi:item .
          }
          ?c wdt:P31 wd:Q476028 ; rdfs:label ?label FILTER(lang(?label) = "ar") .
        } LIMIT 8
        """ % term.replace('"', '')
        try:
            rows = json.loads(curl(SPARQL, data=q, timeout=40))['results']['bindings']
        except Exception:
            rows = []
        for r in rows:
            lab = nk(r['label']['value'])
            sc = difflib.SequenceMatcher(None, target, lab).ratio()
            if sc > score:
                score, best = sc, r['c']['value'].rsplit('/', 1)[-1]
        time.sleep(0.5)
    return best if score >= 0.72 else ''


def club_players(qid):
    try:
        rows = json.loads(curl(SPARQL, data=PLAYER_Q % qid))['results']['bindings']
    except Exception:
        return []
    out, seen = [], set()
    for r in rows:
        q = r['p']['value'].rsplit('/', 1)[-1]
        if q in seen:
            continue
        seen.add(q)
        m = re.search(r'Special:FilePath/(.+)$', r.get('img', {}).get('value', ''))
        if not m:
            continue
        fname = urllib.parse.unquote(m.group(1)).replace(' ', '_')
        out.append({'qid': q, 'ar': r.get('ar', {}).get('value', ''),
                    'en': r.get('en', {}).get('value', ''),
                    'img': 'https://commons.wikimedia.org/wiki/Special:FilePath/%s?width=420' %
                           urllib.parse.quote(fname)})
    return out


def walk_names(obj, out, team=''):
    if isinstance(obj, dict):
        t = obj.get('team') or obj.get('tn') or obj.get('Tm') or team
        for k, v in obj.items():
            if isinstance(v, str) and k in ('name', 'nm', 'n', 'Ln') and len(v) > 2:
                out.append((v, t if isinstance(t, str) else team))
            else:
                walk_names(v, out, t if isinstance(t, str) else team)
    elif isinstance(obj, list):
        if obj and all(isinstance(x, str) for x in obj) and 2 <= len(obj) <= 6:
            out.append((obj[1] if len(obj) > 1 else obj[0], team))   # lastxi row: [num, name, ...]
            return
        for v in obj:
            walk_names(v, out, team)


def display_names():
    """Every name our pages can print, with the club it is printed under when we know it."""
    out = []
    for f in os.listdir(os.path.join(DATA, 'players')):
        if f.endswith('.json'):
            p = load(os.path.join(DATA, 'players', f), {})
            if p.get('name'):
                out.append((p['name'], p.get('team') or ''))
    for name in ('lastxi.json', 'scorers.json', 'standings.json'):
        walk_names(load(os.path.join(DATA, name), {}), out)
    for d in ('lineups', 'teams'):
        p = os.path.join(DATA, d)
        if not os.path.isdir(p):
            continue
        for f in os.listdir(p):
            if f.endswith('.json'):
                walk_names(load(os.path.join(p, f), {}), out)
    t = load(os.path.join(DATA, 'ls_tables.json'), {})
    for c in (t.get('comps') or {}).values():
        for r in (c.get('scorers') or []) + (c.get('assists') or []):
            if r.get('name'):
                out.append((r['name'], r.get('team') or ''))
    return out


def toks(label):
    return [t for t in nk(label).split() if t]


def clubs_to_scan():
    names = set()
    t = load(os.path.join(DATA, 'ls_tables.json'), {})
    for c in (t.get('comps') or {}).values():
        for r in (c.get('table') or []):
            if r.get('name'):
                names.add(r['name'])
    return sorted(names)


BULK_Q = """
SELECT ?lbl ?p ?img (GROUP_CONCAT(DISTINCT ?cl; separator="|") AS ?clubs) WHERE {
  VALUES ?lbl { %s }
  ?p rdfs:label ?lbl ; wdt:P31 wd:Q5 ; wdt:P106 wd:Q937857 ; wdt:P18 ?img .
  OPTIONAL { ?p wdt:P54 ?c . ?c rdfs:label ?cl FILTER(lang(?cl) = "ar") }
} GROUP BY ?lbl ?p ?img
"""


def bulk_lookup(labels):
    """Ask Wikidata about many names at once: a human football player with an image, by label."""
    out = {}
    labels = [l for l in labels if l]
    for i in range(0, len(labels), 60):
        chunk = labels[i:i + 60]
        vals = ' '.join('"%s"@ar' % l.replace('"', '') for l in chunk)
        try:
            rows = json.loads(curl(SPARQL, data=BULK_Q % vals, timeout=90))['results']['bindings']
        except Exception:
            rows = []
        for r in rows:
            m = re.search(r'Special:FilePath/(.+)$', r.get('img', {}).get('value', ''))
            if not m:
                continue
            fname = urllib.parse.unquote(m.group(1)).replace(' ', '_')
            out.setdefault(r['lbl']['value'], []).append(
                {'qid': r['p']['value'].rsplit('/', 1)[-1],
                 'clubs': [c for c in (r.get('clubs', {}).get('value', '') or '').split('|') if c],
                 'img': 'https://commons.wikimedia.org/wiki/Special:FilePath/%s?width=420' %
                        urllib.parse.quote(fname)})
        time.sleep(0.8)
    return out


BULK_EN = """
SELECT ?lbl ?p ?img (GROUP_CONCAT(DISTINCT ?cl; separator="|") AS ?clubs) WHERE {
  VALUES ?lbl { %s }
  ?p rdfs:label ?lbl ; wdt:P31 wd:Q5 ; wdt:P106 wd:Q937857 ; wdt:P18 ?img .
  OPTIONAL { ?p wdt:P54 ?c . ?c rdfs:label ?cl FILTER(lang(?cl) = "ar") }
} GROUP BY ?lbl ?p ?img
"""


def latin_pass(photos, cache):
    """livescore lineups give every player a latin slug; ask Wikidata by that name, which is
    exact enough to skip the Arabic spelling problem entirely."""
    latin = load(os.path.join(DATA, 'player_latin.json'), {})
    todo = {k: v for k, v in latin.items() if k != '_eids' and k not in photos}
    print('latin names to ask about', len(todo))
    done = cache.setdefault('bulk_en', {})
    want = {k: ' '.join(w.capitalize() for w in v.replace('-', ' ').split())
            for k, v in todo.items() if k not in done}
    added = 0
    items = list(want.items())
    for i in range(0, len(items), 55):
        chunk = items[i:i + 55]
        vals = ' '.join('"%s"@en' % lbl.replace('"', '') for _, lbl in chunk)
        try:
            rows = json.loads(curl(SPARQL, data=BULK_EN % vals, timeout=90))['results']['bindings']
        except Exception:
            rows = []
        if not rows:
            time.sleep(1.5)
            continue
        per = {}
        for r in rows:
            m = re.search(r'Special:FilePath/(.+)$', r.get('img', {}).get('value', ''))
            if not m:
                continue
            fname = urllib.parse.unquote(m.group(1)).replace(' ', '_')
            per.setdefault(r['lbl']['value'], []).append(
                {'img': 'https://commons.wikimedia.org/wiki/Special:FilePath/%s?width=420' %
                        urllib.parse.quote(fname),
                 'clubs': [c for c in (r.get('clubs', {}).get('value', '') or '').split('|') if c]})
        for key, lbl in chunk:
            got = per.get(lbl) or []
            done[key] = bool(got)
            if got:
                photos[key] = got[0]['img']
                added += 1
        save(CACHE, cache)
        time.sleep(0.8)
    save(CACHE, cache)
    print('latin pass added', added, 'total', len(photos))
    return added


def main():
    cache = load(CACHE, {'clubs': {}, 'players': {}})
    photos = load(PHOTOS, {})
    names = display_names()
    entries = []            # (club, image, qid, token list)
    clubs = clubs_to_scan()
    print('clubs', len(clubs), 'display names', len(names))
    for club in clubs:
        qid = club_qid(club, cache['clubs'])
        if not qid:
            print('  unresolved', club)
            continue
        got = cache['players'].get(qid)
        if got is None:
            got = club_players(qid)
            cache['players'][qid] = got
            save(CACHE, cache)
            time.sleep(1.0)
        for p in got:
            for label in (p.get('ar'), p.get('en')):
                t = toks(label)
                if t:
                    entries.append((club, p['img'], p['qid'], t))
        print('  %-26s %s players=%d' % (club, qid, len(got)))
    save(CACHE, cache)

    index = {}
    for i, e in enumerate(entries):
        for t in e[3]:
            index.setdefault(t, set()).add(i)

    added = ambiguous = 0
    for raw, team in names:
        parts = re.split(r'[،,]', raw)
        tries = [toks(raw)]
        if len(parts) == 2:
            tries.append(toks(parts[1] + ' ' + parts[0]))
        pick = None
        for T in tries:
            if not T:
                continue
            sets = [index.get(t) for t in T]
            if any(s0 is None for s0 in sets):
                continue
            cand = set.intersection(*sets)
            if not cand:
                continue
            pick = resolve([entries[i] for i in cand], team)
            if pick:
                break
        if not pick:
            ambiguous += 1
            continue
        key = nk(raw)
        if photos.get(key, '').startswith('https://thumb'):
            continue
        photos[key] = pick[1]
        added += 1
    missing = {}
    for raw, team in names:
        key = nk(raw)
        if key and key not in photos:
            missing.setdefault(key, (raw, team))
    print('names still missing', len(missing), '- asking Wikidata by label')
    done = cache.setdefault('bulk', {})
    todo = [v[0] for k, v in missing.items() if k not in done]
    print('bulk todo', len(todo))
    got = bulk_lookup(todo)
    for lbl, rows in got.items():
        done[nk(lbl)] = rows
    save(CACHE, cache)
    got = {k: done.get(nk(k), []) for k in todo}
    for key, (raw, team) in missing.items():
        cands = got.get(raw) or []
        if not cands:
            continue
        if len(cands) == 1:
            pick = (cands[0]['clubs'][0] if cands[0]['clubs'] else '', cands[0]['img'], cands[0]['qid'], [])
        else:
            pick = resolve([(c['clubs'][0] if c['clubs'] else '', c['img'], c['qid'], [])
                            for c in cands], team)
        if not pick:
            continue
        photos[key] = pick[1]
        added += 1
    added += latin_pass(photos, cache)
    save(PHOTOS, photos)
    print('photos total', len(photos), 'added', added, 'unresolved names', ambiguous)
    return 0


def resolve(cands, team):
    if len(cands) == 1:
        return cands[0]
    tn = nk(team)
    ta = {t for t in tn.split() if len(t) >= 4}
    best = None
    for c in cands:
        cn = nk(c[0])
        if cn == tn or cn in tn or tn in cn or (ta & {t for t in cn.split() if len(t) >= 4}):
            if best:
                return None          # two clubs fit: refuse to guess
            best = c
    return best


if __name__ == '__main__':
    sys.exit(main())
