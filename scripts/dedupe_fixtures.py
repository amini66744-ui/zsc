#!/usr/bin/env python3
"""One row per match, in every list we publish.

Two sources feed the fixtures: the old one and the one we read live, and they spell clubs
differently («دورتموند» / «بوروسيا دورتموند»), so a name key never holds. The key here is the
match itself: the source's match id when both rows carry one, otherwise the date, the kick-off,
the competition and the two clubs resolved to the same club.

The source's own row wins when both survive: it is the one whose id the live read updates.
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')


def nk(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    s = re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def load(p, d=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return d


def save(p, o):
    tmp = p + '.tmp'
    json.dump(o, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    os.replace(tmp, p)


def build_clubs():
    idx = json.loads(open(os.path.join(DATA, 'teams.js'), encoding='utf-8').read().split('=', 1)[1].rstrip().rstrip(';'))
    clubs = {}
    for name in idx:
        k = nk(name)
        clubs.setdefault(k, name)
        parts = k.split()
        if len(parts) >= 2:
            clubs.setdefault(parts[-1], name)
    return clubs


def canon(name, clubs):
    k = nk(name)
    if k in clubs:
        return nk(clubs[k])
    parts = k.split()
    for cand in ([parts[-1]] if parts else []) + ([parts[0]] if parts else []):
        if cand and cand in clubs:
            return nk(clubs[cand])
    return k


def is_source(row):
    rid = str(row.get('id') or '')
    return bool(re.fullmatch(r'1[89]\d{5}', rid))


def dedupe(rows, comp_key, clubs):
    out, seen, removed = [], {}, 0
    for r in rows:
        h, a = r.get('home') or '', r.get('away') or ''
        k = (comp_key, r.get('date') or '', (r.get('time') or '').strip(),
             tuple(sorted([canon(h, clubs), canon(a, clubs)])))
        if k in seen:
            prev = seen[k]
            if is_source(r) and not is_source(prev):
                out[out.index(prev)] = r
                seen[k] = r
            removed += 1
            continue
        seen[k] = r
        out.append(r)
    return out, removed


def main():
    clubs = build_clubs()
    total = {}
    for fname, key in (('matches.json', 'upcoming'), ('results.json', 'results')):
        doc = load(os.path.join(DATA, fname))
        if not doc:
            continue
        rows = doc.get('matches') or []
        new, removed = dedupe(rows, '', clubs)
        if removed:
            doc['matches'] = new
            save(os.path.join(DATA, fname), doc)
        total[fname] = removed
        print('%-16s rows %d -> %d  removed %d' % (fname, len(rows), len(new), removed))
    cl = load(os.path.join(DATA, 'cl_fixtures.json'))
    if cl:
        rows = cl.get('matches') or []
        new, removed = dedupe(rows, 'cl', clubs)
        if removed:
            cl['matches'] = new
            save(os.path.join(DATA, 'cl_fixtures.json'), cl)
        total['cl_fixtures.json'] = removed
        print('%-16s rows %d -> %d  removed %d' % ('cl_fixtures.json', len(rows), len(new), removed))
    for f in sorted(os.listdir(os.path.join(DATA, 'comps'))):
        if not f.endswith('.json'):
            continue
        p = os.path.join(DATA, 'comps', f)
        doc = load(p)
        if not doc:
            continue
        rem = 0
        for k in ('upcoming', 'finished'):
            if isinstance(doc.get(k), list):
                new, r = dedupe(doc[k], f[:-5], clubs)
                doc[k] = new
                rem += r
        if rem:
            save(p, doc)
        total['comps/' + f] = rem
        print('%-22s removed %d' % ('comps/' + f, rem))
    for f in sorted(os.listdir(os.path.join(DATA, 'teams'))):
        if not f.endswith('.json'):
            continue
        p = os.path.join(DATA, 'teams', f)
        doc = load(p)
        if not doc:
            continue
        rem = 0
        for k in ('upcoming', 'finished'):
            if isinstance(doc.get(k), list):
                new, r = dedupe(doc[k], '', clubs)
                doc[k] = new
                rem += r
        if rem:
            save(p, doc)
        if rem:
            total['teams/' + f] = rem
    print('team files with removals', len([k for k in total if k.startswith('teams/')]),
          'rows', sum(v for k, v in total.items() if k.startswith('teams/')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
