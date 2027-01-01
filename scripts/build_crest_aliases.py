#!/usr/bin/env python3
"""Link the other feed's club name to ours by the crest, never by the name.

Both feeds print the club's badge file under the club's own id: their crest for إنتر ميلان is
.../enet/8636.png and our club page carries the same source id 8636. So the badge file is the
identity, and two labels that point at the same badge are one club.

A club whose badge id matches more than one page of ours is left alone: our pages themselves
still carry some duplicated ids, and an ambiguous id must not be resolved to a guess.
"""
import io
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, 'data')
TEAMS = os.path.join(DATA, 'teams')


def load(p, d=None):
    try:
        return json.load(io.open(p, encoding='utf-8'))
    except Exception:
        return d if d is not None else {}


def main():
    pages = {}
    for f in sorted(os.listdir(TEAMS)):
        if not f.endswith('.json'):
            continue
        t = load(os.path.join(TEAMS, f))
        sid = str(t.get('srcId') or '')
        nm = t.get('name') or ''
        if sid and nm:
            pages.setdefault(sid, []).append(nm)
    # the crest FILE is the identity: our pages carry the same badge id in their crest url,
    # and where a club has two pages the badge tells which one it is
    by_crest = {}
    for f in sorted(os.listdir(TEAMS)):
        if not f.endswith('.json'):
            continue
        t = load(os.path.join(TEAMS, f))
        m = re.search(r'/(\d+)\.png', t.get('crest') or '')
        nm = t.get('name') or ''
        if m and nm:
            by_crest.setdefault(m.group(1), []).append(nm)
    # the label our own player files are filed under, so an alias lands where the players are
    filed = {}
    pdir = os.path.join(DATA, 'players')
    for f in os.listdir(pdir):
        if not f.endswith('.json'):
            continue
        pl = load(os.path.join(pdir, f))
        t = pl.get('team')
        if t:
            filed[t] = filed.get(t, 0) + 1
    # pages grouped by squad: two pages holding the same players are one club
    squads = {}
    for f in sorted(os.listdir(TEAMS)):
        if not f.endswith('.json'):
            continue
        t = load(os.path.join(TEAMS, f))
        nm = t.get('name') or ''
        ids = {str(x.get('id')) for x in (t.get('squad') or []) if x.get('id')}
        if not nm or len(ids) < 5:
            continue
        for g in squads:
            other = squads[g]
            ref = load(os.path.join(TEAMS, sorted(os.listdir(TEAMS))[0])) if False else None
        squads.setdefault(nm, [])
    # second pass with the actual id sets
    sigs = {}
    for f in sorted(os.listdir(TEAMS)):
        if not f.endswith('.json'):
            continue
        t = load(os.path.join(TEAMS, f))
        nm = t.get('name') or ''
        ids = frozenset(str(x.get('id')) for x in (t.get('squad') or []) if x.get('id'))
        if not nm or len(ids) < 5:
            continue
        sigs.setdefault(ids, []).append(nm)
    squads = {}
    allp = []
    for f in sorted(os.listdir(TEAMS)):
        if not f.endswith('.json'):
            continue
        t = load(os.path.join(TEAMS, f))
        nm = t.get('name') or ''
        ids = frozenset(str(x.get('id')) for x in (t.get('squad') or []) if x.get('id'))
        if nm and len(ids) >= 5:
            allp.append((nm, ids))
    # two pages are one club when most of the squad is the same men: the same club built from
    # two feeds does not always list exactly the same players
    for nm, ids in allp:
        for other, oids in allp:
            if other == nm:
                continue
            small, big = (ids, oids) if len(ids) <= len(oids) else (oids, ids)
            if not small:
                continue
            if len(small & big) / float(len(small)) >= 0.7:
                squads.setdefault(nm, [])
                if other not in squads[nm]:
                    squads[nm].append(other)

    out = {}
    ambiguous = 0
    tables = load(os.path.join(DATA, 'ls_tables.json')).get('comps') or {}
    for key, comp in tables.items():
        for r in (comp.get('table') or []):
            nm = (r.get('name') or '').strip()
            img = r.get('img') or ''
            m = re.search(r'/(\d+)\.png', img)
            if not nm or not m:
                continue
            # only the badge decides which of our pages is this club; the source id is not
            # used here because our pages still carry duplicated ids across different clubs
            cand = []
            for c in by_crest.get(m.group(1), []):
                if c and c not in cand:
                    cand.append(c)
            if not cand:
                continue
            # several of our pages point at that badge: take the one our players are filed
            # under, and only when that is a single clear answer
            # a club can have two pages, one built from each feed: the same squad is the proof
            # they are one club, so every page sharing most of the squad joins the candidates
            for c in list(cand):
                for sib in squads.get(c, []):
                    if sib not in cand:
                        cand.append(sib)
            scored = sorted(((filed.get(c, 0), c) for c in cand), reverse=True)
            if scored[0][0] > 0 and (len(scored) == 1 or scored[0][0] > scored[1][0]):
                if scored[0][1] != nm:
                    out[nm] = scored[0][1]
            else:
                ambiguous += 1
    # the aliases read off a shared match stay: they are evidence of the same kind
    # the badge's own file name is the club's source id on our side too, so when the feed's
    # badge id equals exactly one of our pages' source ids, the two fields agree and the label
    # is linked. Exactly one: a shared id links nothing.
    srcids = {}
    for f in sorted(os.listdir(TEAMS)):
        if not f.endswith('.json'):
            continue
        t = load(os.path.join(TEAMS, f))
        sid = str(t.get('srcId') or '')
        nm = t.get('name') or ''
        if sid and nm:
            srcids.setdefault(sid, []).append(nm)
    for key, comp in tables.items():
        for r in (comp.get('table') or []):
            nm = (r.get('name') or '').strip()
            m = re.search(r'/(\d+)\.png', r.get('img') or '')
            if not nm or not m or nm in out:
                continue
            ours = srcids.get(m.group(1)) or []
            if len(ours) == 1 and ours[0] != nm:
                out[nm] = ours[0]

    # the scorer row itself is evidence: a man's name is unique enough that when exactly one of
    # our players carries it, his club is the club that row means, whatever each feed calls it
    def words(v):
        v = re.sub(r'[\u064B-\u0652\u0670\u0640]', '', str(v or ''))
        for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ٱ', 'ا'), ('ى', 'ي'), ('ة', 'ه'), ('غ', 'ج')):
            v = v.replace(a, b)
        v = v.replace('،', ' ').replace(',', ' ')
        v = re.sub(r'[^\w\u0600-\u06FF ]', ' ', v)
        w = [x for x in re.sub(r'\s+', ' ', v).strip().split(' ') if x]
        w.sort()
        return ' '.join(w)
    ours = {}
    pdir = os.path.join(DATA, 'players')
    for f in os.listdir(pdir):
        if not f.endswith('.json'):
            continue
        pl = load(os.path.join(pdir, f))
        k = words(pl.get('name'))
        if k:
            ours.setdefault(k, set()).add(pl.get('team') or '')
    for key, comp in tables.items():
        for r in (comp.get('scorers') or []):
            nm = (r.get('name') or '').strip()
            club = (r.get('team') or '').strip()
            if not nm or not club or club in out:
                continue
            teams = {t for t in (ours.get(words(nm)) or set()) if t}
            if len(teams) == 1:
                t = next(iter(teams))
                if t and t != club:
                    out[club] = t

    path = os.path.join(DATA, 'club_aliases.json')
    cur = load(path, {})
    added = 0
    for k, v in out.items():
        if k not in cur:
            cur[k] = v
            added += 1
    json.dump(cur, io.open(path, 'w', encoding='utf-8'), ensure_ascii=False,
              separators=(',', ':'), sort_keys=True)
    print('crest aliases:', len(out), '| added to the file:', added, '| total now:', len(cur))
    print('ambiguous crest ids left alone:', ambiguous)
    for k in list(out)[:10]:
        print('  ', k, '->', out[k])


if __name__ == '__main__':
    main()
