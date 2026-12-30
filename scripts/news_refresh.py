#!/usr/bin/env python3
"""Refresh data/news.json on a short cadence, backing off when the feed refuses.

One light request to the Google News feed; nothing else in the pipeline runs.

Backoff: an empty or short feed keeps the previous news.json and doubles the effective
interval (5 -> 10 -> 20 -> 40 -> 60 minutes, capped at 60). A clean run halves it back, and
two clean runs in a row put it back to 5 minutes. A run inside the backoff window exits
without touching the network.

State lives outside the repo (ZSC_NEWS_STATE, default /tmp/zsc-news-state.json).

Exit codes: 0 ran or skipped; 1 the run itself failed (fetch empty, push failed);
3 the feed has been refused for more than three hours and a human should be told.
"""
import datetime
import fcntl
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.environ.get('ZSC_NEWS_STATE', '/tmp/zsc-news-state.json')
MIN_MIN, MAX_MIN = 5, 60
ALERT_AFTER = 3 * 3600


def load():
    try:
        with open(STATE) as fh:
            s = json.load(fh)
    except Exception:
        s = {}
    s.setdefault('eff', MIN_MIN)
    s.setdefault('fails', 0)
    s.setdefault('cleans', 0)
    s.setdefault('first_fail', None)
    s.setdefault('next', 0)
    return s


def save(s):
    tmp = STATE + '.tmp'
    with open(tmp, 'w') as fh:
        json.dump(s, fh)
    os.replace(tmp, STATE)


def take_lock():
    fd = os.open('/tmp/zsc-pipeline.lock', os.O_CREAT | os.O_RDWR, 0o666)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fd
    except OSError:
        return None


def main():
    lock = take_lock()
    if lock is None:
        print('full refresh running; news retries next cycle')
        return 0
    now = time.time()
    st = load()
    if st['next'] - now > 0:
        print('backoff: next attempt in %d min (effective interval %d min)'
              % (max(1, int((st['next'] - now) // 60) + 1), st['eff']))
        return 0

    r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'build_data.py'), 'news'],
                       cwd=ROOT, capture_output=True, text=True)
    out = (r.stdout or '').strip()
    if out:
        print(out)
    if r.returncode != 0 and (r.stderr or '').strip():
        print((r.stderr or '').strip()[-400:])

    if r.returncode == 0:
        st['fails'] = 0
        st['cleans'] += 1
        st['first_fail'] = None
        if st['cleans'] >= 2:
            st['eff'] = MIN_MIN
        else:
            st['eff'] = max(MIN_MIN, st['eff'] // 2)
        st['next'] = now + st['eff'] * 60 if st['eff'] > MIN_MIN else 0
        save(st)
        if 'unchanged' not in out:
            msg = 'data: news refresh %s' % datetime.datetime.now().strftime('%Y-%m-%dT%H:%MZ')
            p = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'push_data.py'),
                                msg, 'data/news.json'], cwd=ROOT, capture_output=True, text=True)
            print((p.stdout or '').strip())
            if p.returncode != 0:
                return 1
        return 0

    st['fails'] += 1
    st['cleans'] = 0
    if st['first_fail'] is None:
        st['first_fail'] = now
    st['eff'] = min(MAX_MIN, max(10, st['eff'] * 2))
    st['next'] = now + st['eff'] * 60
    save(st)
    print('news refused %d time(s) in a row; next attempt in %d min, previous file kept'
          % (st['fails'], st['eff']))
    if now - st['first_fail'] > ALERT_AFTER:
        print('ALERT: news feed refused for over %d hours' % (ALERT_AFTER // 3600))
        return 3
    return 1


if __name__ == '__main__':
    sys.exit(main())
