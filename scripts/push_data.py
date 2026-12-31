#!/usr/bin/env python3
"""Commit generated data files and push them to main.

Usage: python3 scripts/push_data.py "<commit message>" <path> [<path> ...]

Needs GIT_PASS_FILE: a file holding the GitHub token (created from the vault for the run,
deleted afterwards). If the remote moved while we were generating, the push rebases once and
keeps the freshly generated copy of any data/ file that conflicts; a conflict anywhere else
aborts and reports, so nobody else's work is overwritten.
"""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def git(*args, env=None):
    return subprocess.run(['git'] + list(args), cwd=ROOT, capture_output=True,
                          text=True, env=env)


def askpass():
    tok = os.environ.get('GIT_PASS_FILE')
    if not tok or not os.path.isfile(tok):
        return None, None
    fd, path = tempfile.mkstemp()
    os.write(fd, ('#!/bin/sh\ncase "$1" in *sername*) printf "%%s\\n" amini66744-ui ;; '
                  '*) cat "%s" ;; esac\n' % tok).encode())
    os.close(fd)
    os.chmod(path, 0o700)
    return dict(os.environ, GIT_ASKPASS=path, GIT_TERMINAL_PROMPT='0'), path


def main():
    if len(sys.argv) < 3:
        print('usage: push_data.py <message> <path>...')
        return 2
    msg, paths = sys.argv[1], sys.argv[2:]

    # every push carries a fresh build stamp: the pages ask the index files for ?v=<stamp>, so a
    # phone's WebView can never run a stale index against fresh data
    try:
        import datetime, json
        stamp = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2))).strftime('%Y%m%d%H%M%S')
        bpath = os.path.join(ROOT, 'data', 'build.json')
        json.dump({'v': stamp}, open(bpath, 'w', encoding='utf-8'), ensure_ascii=False)
        if 'data/build.json' not in paths:
            paths = list(paths) + ['data/build.json']
        # the pages carry the same stamp in their head: when it matches the build stamp the page
        # is the current one and does not reload itself, so a fresh open is a single load
        import re
        for rel in paths:
            if not rel.lower().endswith('.html'):
                continue
            fp = os.path.join(ROOT, rel)
            if not os.path.isfile(fp):
                continue
            src = open(fp, encoding='utf-8').read()
            out = re.sub(r'(<meta name="zsc-build" content=")[^"]*(")',
                         lambda m: m.group(1) + stamp + m.group(2), src, count=1)
            if out != src:
                open(fp, 'w', encoding='utf-8').write(out)
    except Exception as e:
        print('build stamp failed: %s' % e)

    git('add', '--', *paths)
    if git('diff', '--cached', '--quiet').returncode == 0:
        print('nothing staged')
        return 0
    c = git('-c', 'user.name=ZSC Bot', '-c', 'user.email=bot@zsc.local',
            'commit', '-q', '-m', msg)
    if c.returncode != 0:
        print('commit failed: ' + (c.stderr or c.stdout).strip())
        return 1

    env, ap = askpass()
    if env is None:
        print('no token: commit made locally only')
        return 0

    try:
        p = git('push', 'origin', 'HEAD:main', env=env)
        if p.returncode == 0:
            print('pushed')
            return 0

        print('push rejected, rebasing on origin/main')
        git('fetch', 'origin', 'main')
        rb = git('rebase', '--autostash', 'origin/main')
        if rb.returncode != 0:
            conflicted = [f for f in git('diff', '--name-only', '--diff-filter=U')
                          .stdout.split() if f]
            foreign = [f for f in conflicted if not f.startswith('data/')]
            if foreign:
                git('rebase', '--abort')
                print('conflict outside data/: %s - left unpushed' % ', '.join(foreign))
                return 1
            for f in conflicted:
                git('checkout', '--theirs', '--', f)
                git('add', '--', f)
            cont = git('-c', 'core.editor=true', 'rebase', '--continue')
            if cont.returncode != 0:
                git('rebase', '--abort')
                print('rebase could not finish; left unpushed')
                return 1
        p = git('push', 'origin', 'HEAD:main', env=env)
        if p.returncode == 0:
            print('pushed after rebase')
            return 0
        print('push failed again: ' + (p.stderr or p.stdout).strip()[-300:])
        return 1
    finally:
        if ap:
            os.unlink(ap)


if __name__ == '__main__':
    sys.exit(main())
