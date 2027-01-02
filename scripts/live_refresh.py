#!/usr/bin/env python3
"""Refresh data/live.json: the live state and events of every match in play.

One match page per live match, every competition the app carries. A fetch that comes back
empty keeps the previous entry, so a blocked source can never blank the live screen; a match
that has finished keeps its final entry for a day so the page can show the full event list.

Runs on a short cadence; exits without touching the network when no match is in its window.
"""
import datetime
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_data as B

BEFORE = datetime.timedelta(minutes=15)
AFTER = datetime.timedelta(minutes=210)
KEEP = datetime.timedelta(hours=30)
MAIN_EVERY = 30 * 60


def stamp():
    return datetime.datetime.now(B.CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00')


def fixtures():
    """Every fixture the app carries: the shared matches.json, then each competition file's own
    upcoming list. A league that is carried only by its comp file (the Saudi one) used to be
    invisible here, so its matches never went live at all."""
    out = []
    try:
        out += json.load(open(os.path.join(B.DATA, 'matches.json'), encoding='utf-8')).get('matches') or []
    except Exception:
        pass
    comps = os.path.join(B.DATA, 'comps')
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
                if not m.get('comp') and d.get('key'):
                    m = dict(m)
                    m['comp'] = d.get('key')
                out.append(m)
    return out


def fixture_map():
    """The same fixtures by match id, so the live record can carry the two clubs' names and
    crests with it. The live screen then needs nothing but live.json to draw a match."""
    out = {}
    for m in fixtures():
        mid = str(m.get('id') or '')
        if mid and mid not in out:
            out[mid] = m
    return out


def live_window(now):
    """Matches whose kickoff puts them in play (or about to be), newest first."""
    try:
        det = json.load(open(os.path.join(B.DATA, 'details.json'), encoding='utf-8')).get('matches') or {}
    except Exception:
        det = {}
    out = []
    seen = set()
    for m in fixtures():
        mid = str(m.get('id') or '')
        if not mid or mid in seen:
            continue
        seen.add(mid)
        ts = (det.get(mid) or {}).get('ts') or ''
        if not ts:
            # a competition scraped by its own script has no entry in details.json, so its
            # kick-off comes from the fixture itself, already in Cairo
            d, t = (m.get('date') or ''), (m.get('time') or '')
            if d and len(t) == 5:
                ts = '%sT%s:00+02:00' % (d, t)
        if not ts:
            continue
        try:
            kick = datetime.datetime.fromisoformat(ts)
        except Exception:
            continue
        if kick - BEFORE <= now <= kick + AFTER:
            out.append(mid)
    return out


def write_candidates(now):
    """data/live_today.json: the fixtures of the next few days, small enough for a phone to
    read on every visit. The live screen needs them because the source only answers for a match
    it is already carrying: a fixture the file has never seen can still go live, and without
    this list the screen would not know it exists."""
    path = os.path.join(B.DATA, 'live_today.json')
    days = {(now + datetime.timedelta(days=n)).strftime('%Y-%m-%d') for n in range(0, 3)}
    rows = []
    seen = set()
    for m in fixtures():
        d = str(m.get('date') or '')
        if d not in days:
            continue
        mid = str(m.get('id') or '')
        if not mid:
            continue
        t = str(m.get('time') or '')
        # the same fixture can arrive twice, once from the shared file and once from its own
        # competition file, sometimes under two different ids: the live screen must not draw
        # the same match on two cards
        key = (d, t, m.get('home') or '', m.get('away') or '')
        if mid in seen or key in seen:
            continue
        seen.add(mid)
        seen.add(key)
        rows.append({
            'id': mid, 'home': m.get('home') or '', 'away': m.get('away') or '',
            'hi': m.get('hi') or '', 'ai': m.get('ai') or '',
            'date': d, 'time': t, 'comp': m.get('comp') or '', 'round': m.get('round') or '',
            'ts': ('%sT%s:00+02:00' % (d, t)) if len(t) == 5 else '',
        })
    payload = {'updated': stamp(), 'fixtures': rows}
    try:
        old = json.load(open(path, encoding='utf-8'))
    except Exception:
        old = None
    if old and (old.get('fixtures') == rows):
        return False
    json.dump(payload, open(path, 'w'), ensure_ascii=False, indent=0)
    return True


def main():
    now = datetime.datetime.now(B.CAIRO)
    cand = write_candidates(now)
    path = os.path.join(B.DATA, 'live.json')
    try:
        prev = json.load(open(path, encoding='utf-8'))
    except Exception:
        prev = {}
    old = prev.get('matches') or {}
    out = dict(old)

    for mid, e in list(out.items()):
        try:
            if now - datetime.datetime.fromisoformat(e.get('ts') or '1970-01-01T00:00:00+02:00') > KEEP:
                out.pop(mid)
        except Exception:
            out.pop(mid)

    ids = live_window(now)
    fmap = fixture_map()
    if not ids:
        print('no match in its live window')
    kept = 0
    for mid in ids:
        d = B.details(mid, fresh=True)
        if not d:
            kept += 1
            print(mid, 'fetch empty, keeping previous state')
            continue
        prev = old.get(mid) or {}
        new_score = (d.get('score') or '').strip()
        # a stale or empty read must never wipe a score we already know: the page is read
        # fresh, but the source itself lags for a few seconds after a goal
        if not new_score or (new_score in ('0 - 0', '0-0') and (prev.get('score') or '') not in ('', '0 - 0', '0-0')):
            new_score = prev.get('score') or ''
        # halftime is only ever what the source says it is: the phase words for a match
        # stopped between the halves. A minute that reached 45 is first-half stoppage, not
        # the break - inferring the break from the number is what printed بين الشوطين during
        # 45+2, and what printed it on second-half matches before that.
        st = (d.get('state') or '').strip()
        ph = (d.get('status_text') or '')
        if ph and re.search(r'بين الشوطين|بين شوط|استراحة', ph):
            st = 'ht'
        elif not st:
            st = 'live' if (ph or str(d.get('minute') or '') not in ('', '0')) else st
        # the source prints its finished template the moment the clock passes, even when it has
        # published no result at all - two Saudi matches today came back 'full-match' with no
        # score. A finished row with an empty score is worse than no row: keep a score we
        # already know, keep the state we last saw, and publish nothing for a match we never saw
        # in play.
        if st == 'finished' and not new_score:
            prev_rec = old.get(mid) or {}
            if (prev_rec.get('score') or '').strip():
                new_score = prev_rec['score']
            elif prev_rec.get('state') in ('live', 'ht'):
                st = prev_rec['state']
                print(mid, 'finished with no score; keeping the state', st)
            else:
                out.pop(mid, None)
                print(mid, 'finished with no score and nothing known; left out')
                continue
        rec = {
            'state': st,
            'score': new_score,
            'clock': d.get('clock') or '',
            'minute': d.get('minute') or '',
            'phase': d.get('status_text') or '',
            'events': d.get('events') or [],
            'stats': d.get('stats') or (old.get(mid) or {}).get('stats') or {},
            'ts': d.get('ts') or (old.get(mid) or {}).get('ts') or '',
            'updated': stamp(),
        }
        # the fixture's own identity, so a match carried only by its competition file still
        # has its clubs and crests on the live screen
        fx = fmap.get(mid) or {}
        for k_src, k_dst in (('home', 'home'), ('away', 'away'), ('hi', 'hi'), ('ai', 'ai'),
                             ('comp', 'comp'), ('round', 'round'), ('time', 'time')):
            v = fx.get(k_src)
            if v:
                rec[k_dst] = v
            elif (old.get(mid) or {}).get(k_dst):
                rec[k_dst] = old[mid][k_dst]
        if not rec['events'] and (old.get(mid) or {}).get('events'):
            rec['events'] = old[mid]['events']
            print(mid, 'no events in the fetch, keeping the %d already stored' % len(rec['events']))
        out[mid] = rec
        print(mid, rec['state'], rec['score'], len(rec['events']), 'events')

    payload = {'updated': stamp(), 'matches': out}
    if not out and not cand:
        print('nothing to publish yet')
        return 0
    if out == old and not cand:
        print('live state unchanged')
        return 0
    if out != old:
        json.dump(payload, open(path, 'w'), ensure_ascii=False, indent=0)
        print('wrote', path, 'with', len(out), 'matches')
    # Every commit to main costs a GitHub Pages build, and Pages stops serving new builds
    # after about ten an hour - which a match in play would hit in fifty minutes and then the
    # site would stop updating for everyone. So the live file is only committed to main every
    # half hour, as the fallback copy; the data branch, which Pages does not build, carries
    # every refresh and is what the app reads.
    root = os.path.dirname(B.DATA)
    since = 0
    try:
        lg = subprocess.run(['git', 'log', '-1', '--format=%ct', '--', 'data/live.json'],
                            cwd=root, capture_output=True, text=True)
        since = int((lg.stdout or '0').strip() or 0)
    except Exception:
        since = 0
    if since and time.time() - since < MAIN_EVERY:
        print('main copy %d min old, data branch carries this refresh'
              % ((time.time() - since) // 60))
        return 0
    msg = 'data: live state %s' % stamp()
    push = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'push_data.py')
    r = subprocess.run([sys.executable, push, msg, 'data/live.json', 'data/live_today.json'],
                       cwd=root, capture_output=True, text=True)
    print((r.stdout or '').strip())
    return r.returncode


if __name__ == '__main__':
    sys.exit(main())
