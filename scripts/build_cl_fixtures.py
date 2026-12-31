#!/usr/bin/env python3
"""Champions League fixtures, from the source's own date feed.

The app now carries the Champions League, so its fixtures have to sit in the list next to the
rest. This walks the next weeks of the source's date feed, keeps the Champions League stage, and
writes data/cl_fixtures.json with the kickoff in Cairo time and the source's own match id, so a
tap opens that match's page with its events and statistics.

It also adds those matches to data/lsmap.json, which is what tells a match page which source
match it is.
"""
import datetime
import json
import os
import re
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from ar_names import ar_name, round_label  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
CAIRO = datetime.timezone(datetime.timedelta(hours=2))
DATE_API = 'https://prod-public-api.livescore.com/v1/api/app/date/soccer/%s/0?locale=ar'
CREST = 'https://storage.lsmedia1.com/images/team/high/'
CL_SID = '26261'
CL_NAME = 'دوري أبطال أوروبا'
DAYS_AHEAD = 75
DAYS_BACK = 130   # the season so far, so past matches get their source id too


def get(url, timeout=25):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8', 'ignore'))


def fix_rounds(rows):
    """The source labels some league-stage matches 'League Stage' instead of a round number.
    Every other match on that date carries the round, so the date decides: when a day has one
    numeric round, the rows without one belong to it. Nothing is invented for a day that has
    no numeric round at all."""
    byday = {}
    for m in rows:
        byday.setdefault(str(m.get('date') or ''), set())
        r = str(m.get('round') or '')
        if re.match(r'^(?:الجولة\s*)?\d+$', r):
            byday[str(m.get('date') or '')].add(round_label(r))
    fixed = 0
    for m in rows:
        r = str(m.get('round') or '')
        if re.match(r'^(?:الجولة\s*)?\d+$', r):
            continue
        day = str(m.get('date') or '')
        nums = byday.get(day) or set()
        if len(nums) == 1:
            m['round'] = round_label(next(iter(nums)))
            fixed += 1
    return fixed


def main():
    today = datetime.datetime.now(CAIRO).date()
    out, sids = [], set()
    for i in range(-DAYS_BACK, DAYS_AHEAD + 1):
        d = today + datetime.timedelta(days=i)
        try:
            feed = get(DATE_API % d.strftime('%Y%m%d'))
        except Exception as e:
            print('day', d, 'failed', e)
            continue
        for st in feed.get('Stages') or []:
            nm = str(st.get('Snm') or '')
            if 'أبطال أوروبا' not in nm and 'Champions League' not in nm:
                continue
            sid = str(st.get('Sid') or '')
            if sid and sid != CL_SID:
                continue
            sids.add(sid)
            for e in st.get('Events') or []:
                sd = str(e.get('Esd') or '')
                if len(sd) < 12:
                    continue
                # Esd is UTC; the app shows Cairo
                try:
                    utc = datetime.datetime.strptime(sd[:14], '%Y%m%d%H%M%S').replace(tzinfo=datetime.timezone.utc)
                except Exception:
                    continue
                cairo = utc.astimezone(CAIRO)
                t1 = (e.get('T1') or [{}])[0]
                t2 = (e.get('T2') or [{}])[0]
                if not t1.get('Nm') or not t2.get('Nm'):
                    continue
                tr1, tr2 = str(e.get('Tr1') or ''), str(e.get('Tr2') or '')
                eps = str(e.get('Eps') or '')
                score = ''
                if re.match(r'^\d+$', tr1) and re.match(r'^\d+$', tr2) and eps in ('FT', 'AET', 'AP'):
                    score = tr1 + ' - ' + tr2
                out.append({
                    'id': str(e.get('Eid')),
                    'date': cairo.strftime('%Y-%m-%d'),
                    'time': cairo.strftime('%H:%M'),
                    'home': ar_name(t1.get('Nm')),
                    'away': ar_name(t2.get('Nm')),
                    'hi': (CREST + t1['Img']) if t1.get('Img') else '',
                    'ai': (CREST + t2['Img']) if t2.get('Img') else '',
                    'round': round_label(e.get('ErnInf') or ''),
                    'eps': eps,
                    'score': score,
                })
    out.sort(key=lambda m: (m['date'], m['time']))
    print('round labels filled from the date:', fix_rounds(out))
    payload = {'updated': datetime.datetime.now(CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00'),
               'competition': CL_NAME, 'stage': CL_SID, 'matches': out}
    path = os.path.join(DATA, 'cl_fixtures.json')
    old = None
    try:
        old = json.load(open(path, encoding='utf-8'))
    except Exception:
        pass
    # a read that comes back without a score must not wipe a score we already had
    if old and old.get('matches'):
        prev = {str(m.get('id')): m for m in old['matches']}
        for m in out:
            p = prev.get(str(m.get('id')))
            if p and not m.get('score') and p.get('score'):
                m['score'] = p['score']
    # never replace a good list with an empty read
    if not out and old and old.get('matches'):
        print('empty read; keeping the previous file')
        out = old['matches']
        payload['matches'] = out
    json.dump(payload, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('champions league fixtures:', len(out), '| stages', sids)

    # tell the match pages which source match each of these is
    mpath = os.path.join(DATA, 'lsmap.json')
    try:
        mp = json.load(open(mpath, encoding='utf-8'))
    except Exception:
        mp = {'pairs': {}}
    pairs = mp.setdefault('pairs', {})
    added = 0
    for m in out:
        if m['id'] in pairs:
            continue
        pairs[m['id']] = {'eid': m['id'], 'sid': CL_SID, 'home': m['home'], 'away': m['away'],
                          'swap': False, 'confidence': 1.0}
        added += 1
    if added:
        mp['updated'] = datetime.datetime.now(CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00')
        json.dump(mp, open(mpath, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('pairs added:', added, '| total pairs', len(pairs))
    return 0


if __name__ == '__main__':
    sys.exit(main())
