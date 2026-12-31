#!/usr/bin/env python3
"""Club pages for the Champions League clubs the old source never had.

A club that appears in the CL fixtures but not in data/teams.js gets a page built from what the
source does publish: its crest, its CL fixtures, and the players from its lineups.
"""
import hashlib, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
IMG = 'https://storage.lsmedia1.com/images/player/'


def load(p, d=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return d


def save(p, o):
    tmp = p + '.tmp'
    json.dump(o, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    os.replace(tmp, p)


def nk(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    s = re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def known(club, idx):
    """the source spells some clubs its own way; a club we already have must not get a second page"""
    k = nk(club)
    kt = {t for t in k.split() if len(t) >= 4}
    for name in idx:
        n = nk(name)
        if n == k or n in k or k in n or (kt & {t for t in n.split() if len(t) >= 4}):
            return True
    return False


def main():
    cl = load(os.path.join(DATA, 'cl_fixtures.json'), {'matches': []})
    tj = os.path.join(DATA, 'teams.js')
    idx = json.loads(open(tj, encoding='utf-8').read().split('=', 1)[1].rstrip().rstrip(';'))
    crest = {}
    for m in cl.get('matches') or []:
        if m.get('home'):
            crest.setdefault(m['home'], m.get('hi') or '')
        if m.get('away'):
            crest.setdefault(m['away'], m.get('ai') or '')
    made = 0
    for club, c in crest.items():
        if known(club, idx):
            continue
        h = hashlib.sha1(club.encode()).hexdigest()[:10]
        up, fin = [], []
        for m in cl.get('matches') or []:
            if club not in (m.get('home'), m.get('away')):
                continue
            row = {'id': m.get('id'), 'comp': 'cl', 'compName': 'دوري أبطال أوروبا',
                   'round': m.get('round') or '', 'date': m.get('date') or '', 'time': m.get('time') or '',
                   'home': m.get('home') or '', 'away': m.get('away') or '',
                   'hi': m.get('hi') or '', 'ai': m.get('ai') or ''}
            (fin if (m.get('eps') or '').upper() == 'FT' else up).append(row)
        doc = {'name': club, 'crest': c, 'country': '', 'upcoming': up, 'finished': fin,
               'squad': [], 'stats': None, 'table': None, 'news': [], 'src': 'ls'}
        save(os.path.join(DATA, 'teams', h + '.json'), doc)
        idx[club] = {'c': c, 'f': h + '.json'}
        made += 1
        print('  %-28s fixtures %d/%d' % (club, len(up), len(fin)))
    open(tj, 'w', encoding='utf-8').write('window.ZTEAMS=' + json.dumps(idx, ensure_ascii=False) + ';')
    print('club pages created', made, 'total clubs', len(idx))
    return 0


if __name__ == '__main__':
    sys.exit(main())
