#!/usr/bin/env python3
"""Pair every fixture we show with the source's own match id.

The club pages carry fixtures from our own feed, and only a few of them had a source id - which is
why a venue photo or a match detail could be missing on a page whose data we already hold. This
walks every date our fixtures sit on, reads the source's list for that date, and pairs by kickoff
and team names, keeping the score it saw so a wrong pairing is visible.
"""
import datetime, difflib, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/122 Safari/537.36'
DATE_API = 'https://prod-public-api.livescore.com/v1/api/app/date/soccer/%s/0?locale=ar&MD=1'
SIDS = {'25545', '26043', '26261', '25695'}


def nk(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)).strip()


def get(url):
    return subprocess.run(['curl', '-s', '-m', '15', '-H', 'User-Agent: ' + UA, url],
                          capture_output=True, text=True).stdout or ''


def main():
    idx = json.loads(open(os.path.join(DATA, 'teams.js'), encoding='utf-8').read().split('=', 1)[1].rstrip().rstrip(';'))
    ours = {}
    for club, e in idx.items():
        d = json.load(open(os.path.join(DATA, 'teams', e.get('f') or ''), encoding='utf-8'))
        for m in (d.get('upcoming') or []) + (d.get('finished') or []):
            i = str(m.get('id') or '')
            if not i:
                continue
            ours.setdefault(i, {'home': m.get('home') or '', 'away': m.get('away') or '',
                                'date': str(m.get('date') or ''), 'time': str(m.get('time') or '')})
    print('our fixtures:', len(ours))
    days = sorted({v['date'].replace('-', '') for v in ours.values() if v['date']})
    print('dates:', len(days))

    theirs = {}
    def one(day):
        out = []
        try:
            doc = json.loads(get(DATE_API % day))
        except Exception:
            return out
        for st in (doc.get('Stages') or []):
            if str(st.get('Sid')) not in SIDS:
                continue
            for ev in (st.get('Events') or []):
                eid = str(ev.get('Eid') or '')
                if not eid:
                    continue
                t1 = (ev.get('T1') or [{}])[0]
                t2 = (ev.get('T2') or [{}])[0]
                out.append({'eid': eid, 'day': day, 'home': t1.get('Nm') or '', 'away': t2.get('Nm') or '',
                            'esd': str(ev.get('Esd') or ''), 'score': '%s - %s' % (ev.get('Tr1'), ev.get('Tr2')),
                            'eps': ev.get('Eps') or ''})
        return out
    with ThreadPoolExecutor(max_workers=6) as ex:
        for rows in ex.map(one, days):
            for r in rows:
                theirs.setdefault(r['eid'], r)
    print('source matches on those days:', len(theirs))

    pairs = json.load(open(os.path.join(DATA, 'lsmap.json'), encoding='utf-8'))
    P = pairs['pairs']
    added = 0
    for i, m in ours.items():
        if i in P and P[i].get('eid'):
            continue
        best, bestscore = None, 0
        for eid, t in theirs.items():
            if t['day'] != m['date'].replace('-', ''):
                continue
            s = (difflib.SequenceMatcher(None, nk(m['home']), nk(t['home'])).ratio()
                 + difflib.SequenceMatcher(None, nk(m['away']), nk(t['away'])).ratio()) / 2
            if s > bestscore:
                best, bestscore = t, s
        if best and bestscore >= 0.62:
            P[i] = {'eid': best['eid'], 'sid': '', 'home': m['home'], 'away': m['away'],
                    'swap': False, 'confidence': round(bestscore, 2),
                    'ls_score': best['score'], 'ls_eps': best['eps']}
            added += 1
    pairs['updated'] = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2))).strftime('%Y-%m-%dT%H:%M:%S+02:00')
    json.dump(pairs, open(os.path.join(DATA, 'lsmap.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('pairs added:', added, '| total pairs:', len(P))
    return 0


if __name__ == '__main__':
    sys.exit(main())
