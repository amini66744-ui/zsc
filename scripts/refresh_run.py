#!/usr/bin/env python3
"""Full data refresh: take the pipeline lock, generate every data file, commit and push.

Called by scripts/refresh.sh. Needs GIT_PASS_FILE (the GitHub token file). The lock keeps a
news-only run from touching the tree while the generator is rewriting it.
"""
import datetime
import fcntl
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = '/tmp/zsc-pipeline.lock'


def take_lock(wait_seconds):
    fd = os.open(LOCK, os.O_CREAT | os.O_RDWR, 0o666)
    deadline = time.time() + wait_seconds
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fd
        except OSError:
            if time.time() > deadline:
                return None
            time.sleep(5)


def main():
    fd = take_lock(300)
    if fd is None:
        print('another refresh is still running; skipped this run')
        return 1

    # start from the remote tip: the generator must run the code the site is built from
    fetched = subprocess.run(['git', 'fetch', 'origin', 'main'], cwd=ROOT,
                             capture_output=True, text=True)
    if fetched.returncode == 0:
        head = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT,
                              capture_output=True, text=True).stdout.strip()
        tip = subprocess.run(['git', 'rev-parse', 'FETCH_HEAD'], cwd=ROOT,
                             capture_output=True, text=True).stdout.strip()
        if tip and tip != head:
            merged = subprocess.run(['git', 'merge', '--ff-only', 'FETCH_HEAD'], cwd=ROOT,
                                    capture_output=True, text=True)
            if merged.returncode == 0:
                print('fast-forwarded to the remote tip before generating')
            else:
                print('could not fast-forward: %s'
                      % (merged.stderr or merged.stdout).strip()[-200:])

    gen = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'build_data.py')],
                         cwd=ROOT)
    if gen.returncode != 0:
        print('generator failed (exit %d); nothing pushed' % gen.returncode)
        return 1

    idx = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'build_player_index.py')],
                         cwd=ROOT)
    if idx.returncode != 0:
        print('player index failed (exit %d); keeping the previous index' % idx.returncode)

    teams = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'build_teams.py')],
                           cwd=ROOT)
    if teams.returncode != 0:
        print('team pages failed (exit %d); keeping the previous ones' % teams.returncode)

    comps = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'build_comps.py')],
                           cwd=ROOT)
    if comps.returncode != 0:
        print('competition pages failed (exit %d); keeping the previous ones' % comps.returncode)

    # the per-competition and per-club news, so a refresh never leaves a tab empty again
    for extra in ('build_comp_news.py', 'build_club_news.py'):
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', extra)], cwd=ROOT)
        if r.returncode != 0:
            print('%s failed (exit %d); previous news kept' % (extra, r.returncode))

    # league tables and top scorers from livescore, so the table is never a day old
    tables = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'build_ls_tables.py')],
                            cwd=ROOT)
    if tables.returncode != 0:
        print('livescore tables failed (exit %d); keeping the previous ones' % tables.returncode)

    # a scorer's avatar is his face, taken from the local crop store, never a club badge
    sp = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'fill_scorer_photos.py')], cwd=ROOT)
    if sp.returncode != 0:
        print('scorer photos failed (exit %d); rows left as they were' % sp.returncode)

    # player cards for the livescore players the scorers list links to
    cards = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'build_ls_players.py')],
                           cwd=ROOT)
    if cards.returncode != 0:
        print('livescore player cards failed (exit %d); keeping the previous ones' % cards.returncode)

    # the last word on club names: a refresh can bring a Latin name back from the source
    nm = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'fix_names.py')], cwd=ROOT)
    if nm.returncode != 0:
        print('club name fix failed (exit %d); names left as the builders wrote them' % nm.returncode)

    changed = subprocess.run(['git', 'status', '--porcelain', '--', 'data'],
                             cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if not changed:
        print('no data change')
        return 0

    msg = 'data: automatic refresh %s' % datetime.datetime.utcnow().strftime('%Y-%m-%dT%H:%MZ')
    push = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'push_data.py'),
                           msg, 'data'], cwd=ROOT)
    return push.returncode


if __name__ == '__main__':
    sys.exit(main())
