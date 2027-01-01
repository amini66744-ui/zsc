#!/usr/bin/env python3
"""Map our fixtures to livescore's Eid.

Our ids come from one source and livescore's from another, so the only thing they share is
the kick-off and the two team names. The map is a data file (data/lsmap.json), never code:
fixtures are paired by kick-off instant first, then by how close the two names are, and every
pairing keeps the score it was given so a wrong one is visible rather than silent.
"""
import datetime
import difflib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
CAIRO = datetime.timezone(datetime.timedelta(hours=2))
SIDS = ('25545', '26043')          # England, Egypt
LIVE_API = 'https://prod-public-api.livescore.com/v1/api/app/live/soccer/0?locale=ar&MD=1'
DATE_API = 'https://prod-public-api.livescore.com/v1/api/app/date/soccer/%s/0?locale=ar&MD=1'


def fetch(url):
    r = subprocess.run(['curl', '-s', '-m', '25', '-H', 'X-Return-Format: text',
                        'https://r.jina.ai/' + url], capture_output=True, text=True)
    try:
        return json.loads(r.stdout)
    except Exception:
        return None


def norm(s):
    s = re.sub(r'[\u064B-\u0652]', '', s or '')      # diacritics
    s = s.replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    s = s.replace('ى', 'ي').replace('ة', 'ه').replace('ؤ', 'و').replace('ئ', 'ي')
    s = re.sub(r'\bال', '', s)
    s = re.sub(r'[^0-9a-z\u0600-\u06FF]+', '', s.lower())
    return s


def similar(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def team_score(ours, theirs):
    """A team name matches when either side of the pairing is close, or one contains the other
    (كوفنتري vs كوفنتري ستي)."""
    a, b = norm(ours), norm(theirs)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if a in b or b in a:
        return 0.92
    return difflib.SequenceMatcher(None, a, b).ratio()


def kick(m):
    try:
        d = datetime.datetime.strptime(m['date'] + ' ' + m.get('time', '00:00'), '%Y-%m-%d %H:%M')
        return d.replace(tzinfo=CAIRO).astimezone(datetime.timezone.utc)
    except Exception:
        return None


def ours_all():
    """Every fixture the app carries: matches.json plus each competition file's own upcoming
    list, so a league carried only by its file (the Saudi one) can be paired as well."""
    out = []
    try:
        out += json.load(open(os.path.join(DATA, 'matches.json'), encoding='utf-8')).get('matches') or []
    except Exception:
        pass
    comps = os.path.join(DATA, 'comps')
    try:
        names = sorted(os.listdir(comps))
    except Exception:
        names = []
    for name in names:
        if not name.endswith('.json'):
            continue
        try:
            d = json.load(open(os.path.join(comps, name), encoding='utf-8'))
        except Exception:
            continue
        for m in (d.get('upcoming') or []):
            if isinstance(m, dict) and m.get('id'):
                out.append(m)
    seen, uniq = set(), []
    for m in out:
        mid = str(m.get('id') or '')
        if mid and mid not in seen:
            seen.add(mid)
            uniq.append(m)
    return uniq


def main():
    ours = ours_all()
    # every date our fixtures sit on, read from the source's own by-date list, plus the live set
    days = sorted({(m.get('date') or '').replace('-', '') for m in ours
                   if re.match(r'^\d{8}$', (m.get('date') or '').replace('-', ''))})
    payloads = [fetch(LIVE_API) or {}]
    for d in days[:5]:
        payloads.append(fetch(DATE_API % d) or {})
    theirs = []
    for live in payloads:
        for st in live.get('Stages', []):
            # no stage filter here: the source moves a competition to a new stage id from one
            # day to the next, and a fixture is paired by its kick-off and its two names, not
            # by the shelf it sits on
            for e in st.get('Events', []):
                t1 = (e.get('T1') or [{}])[0].get('Nm') or ''
                t2 = (e.get('T2') or [{}])[0].get('Nm') or ''
                esd = str(e.get('Esd') or '')
                when = None
                if len(esd) >= 14:
                    try:
                        when = datetime.datetime.strptime(esd[:14], '%Y%m%d%H%M%S').replace(
                            tzinfo=datetime.timezone.utc)
                    except Exception:
                        when = None
                theirs.append({'eid': str(e.get('Eid')), 'home': t1, 'away': t2, 'utc': when,
                               'sid': str(st.get('Sid')), 'score': '%s - %s' % (e.get('Tr1'), e.get('Tr2')),
                               'eps': e.get('Eps'), 'stage': st.get('Snm')})

    path = os.path.join(DATA, 'lsmap.json')
    try:
        old = json.load(open(path, encoding='utf-8'))
    except Exception:
        old = {}
    pairs = dict(old.get('pairs') or {})

    unmatched = []
    for m in ours:
        k = kick(m)
        if not k:
            continue
        best, bestscore, best_swap = None, 0.0, False
        for t in theirs:
            if not t['utc']:
                continue
            if abs((t['utc'] - k).total_seconds()) > 1800:
                continue
            straight = (team_score(m.get('home'), t['home']) + team_score(m.get('away'), t['away'])) / 2.0
            crossed = (team_score(m.get('home'), t['away']) + team_score(m.get('away'), t['home'])) / 2.0
            s = max(straight, crossed)
            if s > bestscore:
                best, bestscore = t, s
                best_swap = crossed > straight
        if best and bestscore >= 0.72:
            pairs[str(m['id'])] = {'eid': best['eid'], 'sid': best['sid'],
                                   'home': best['home'], 'away': best['away'],
                                   'swap': bool(best_swap),
                                   'confidence': round(bestscore, 2),
                                   'ls_score': best['score'], 'ls_eps': best['eps']}
        elif str(m['id']) not in pairs:
            unmatched.append({'id': m['id'], 'home': m.get('home'), 'away': m.get('away'),
                              'time': m.get('time'), 'best': bestscore})

    out = {'updated': datetime.datetime.now(CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00'),
           'source': LIVE_API, 'date_source': DATE_API % 'YYYYMMDD',
           'sids': list(SIDS), 'pairs': pairs, 'unmatched': unmatched}
    json.dump(out, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('mapped', len(pairs), 'of', len(ours), 'fixtures; unmatched this run:', len(unmatched))
    for mid, p in list(pairs.items())[:12]:
        print(' ', mid, '->', p['eid'], p['home'], '×', p['away'], 'conf', p['confidence'])
    for u in unmatched[:10]:
        print('  UNMATCHED', u)
    return 0


if __name__ == '__main__':
    sys.exit(main())
