#!/usr/bin/env python3
"""One index that turns any link the app can carry into the club file we hold.

A club page used to resolve only the exact stored key, so a link carrying the source's own
spelling, an English name, or only a crest opened an empty card even though the club's file was
right there. The crest is the one key that does not change with spelling, so it goes first: our
stored crests, the crests on the fixtures we already hold, and the source's own crests all point
at the same club file. Names are collected on top of that - the source's Arabic and English
spellings, the app's short aliases - and every one of them resolves to the same file.

Output: data/team_index.js -> window.ZTINDEX = {crests:{url:key}, names:{normalized:key}}
"""
import json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
LS = 'https://storage.lsmedia1.com/images/team/high/'


def load(p, d=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return d


def js(p):
    try:
        s = open(p, encoding='utf-8').read()
        return json.loads(re.search(r'=\s*(\{.*\})', s, re.S).group(1))
    except Exception:
        return {}


def nk(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    s = re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)
    s = re.sub(r'\s+', ' ', s).strip()
    return s


def bare(s):
    """same as nk but with the article and the مان/مانشستر shorthand levelled, so the source's
    spelling and our stored key meet in the middle"""
    t = [w for w in nk(s).split(' ') if w]
    t = [w[2:] if w.startswith('ال') and len(w) > 3 else w for w in t]
    t = ['مان' if w == 'مانشستر' else w for w in t]
    return ' '.join(t)


def main():
    idx = js(os.path.join(DATA, 'teams.js'))
    alias = js(os.path.join(DATA, 'team_alias.js'))
    crestname = js(os.path.join(DATA, 'team_crest.js'))
    crests_json = load(os.path.join(DATA, 'crests.json'), {}) or {}

    crests, names = {}, {}

    def add_name(n, key):
        if not n:
            return
        for f in (nk(n), bare(n), str(n).strip().lower()):
            if f:
                names.setdefault(f, key)

    def add_crest(u, key):
        if not u:
            return
        u = str(u).split('?')[0]
        crests.setdefault(u, key)
        crests.setdefault(u.replace('https://', 'http://'), key)

    for key, e in idx.items():
        add_name(key, key)
        add_crest(e.get('c'), key)
    for n, key in alias.items():
        if key in idx:
            add_name(n, key)
    for u, n in crestname.items():
        k = n if n in idx else names.get(nk(n), '')
        if k:
            add_crest(u, k)
            add_name(n, k)
    for n, u in (crests_json or {}).items():
        k = n if n in idx else names.get(nk(n), '')
        if k:
            add_crest(u, k)

    # round 1: the crests carried on our own fixtures
    docs = {}
    for key, e in idx.items():
        f = e.get('f') or ''
        p = os.path.join(DATA, 'teams', f)
        if not f or not os.path.exists(p):
            continue
        d = load(p)
        if not d:
            continue
        docs[key] = d
        add_crest(d.get('crest'), key)
        for m in (d.get('upcoming') or []) + (d.get('finished') or []):
            for cu, cn in ((m.get('hi'), m.get('home')), (m.get('ai'), m.get('away'))):
                k = names.get(nk(cn), '') if cn else ''
                if k:
                    add_crest(cu, k)
                    add_name(cn, k)

    # round 2: the source's own scoreboards carry the crest, the Arabic name and the English one
    boards = os.path.join(DATA, 'ls_boards')
    added = 0
    if os.path.isdir(boards):
        for fn in os.listdir(boards):
            if not fn.endswith('.json'):
                continue
            b = load(os.path.join(boards, fn))
            if not b:
                continue
            for side in ('T1', 'T2'):
                for t in (b.get(side) or []):
                    nm, en, img = t.get('Nm'), t.get('NmEn'), t.get('Img')
                    u = (LS + img) if img else ''
                    k = crests.get(u, '') or names.get(nk(nm), '') or names.get(bare(nm), '') or names.get(bare(en), '')
                    if not k:
                        continue
                    if u and u not in crests:
                        added += 1
                    add_crest(u, k)
                    add_name(nm, k)
                    add_name(en, k)
                    if t.get('Abr'):
                        add_name(t['Abr'], k)

    out = {'crests': crests, 'names': names, 'updated': __import__('datetime').datetime.now(
        __import__('datetime').timezone(__import__('datetime').timedelta(hours=2))).strftime('%Y-%m-%dT%H:%M:%S+02:00')}
    p = os.path.join(DATA, 'team_index.js')
    open(p, 'w', encoding='utf-8').write('window.ZTINDEX=' + json.dumps(out, ensure_ascii=False) + ';\n')
    print('clubs', len(idx), 'crests', len(crests), 'names', len(names), 'new crests from boards', added)
    # a quick self-check on the clubs main named
    for probe in ('مان سيتي', 'مانشستر سيتي', 'Manchester City', 'مان يونايتد', 'مانشستر يونايتد',
                  'Manchester United', 'الزمالك', 'زمالك', 'كوفنتري', 'Coventry City'):
        k = names.get(nk(probe)) or names.get(bare(probe)) or names.get(probe.strip().lower())
        print('  %-20s -> %s' % (probe, k or 'MISS'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
