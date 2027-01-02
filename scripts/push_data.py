#!/usr/bin/env python3
"""Commit generated data files and push them to main.

Usage: python3 scripts/push_data.py "<commit message>" <path> [<path> ...]

Needs GIT_PASS_FILE: a file holding the GitHub token (created from the vault for the run,
deleted afterwards). If the remote moved while we were generating, the push rebases once and
keeps the freshly generated copy of any data/ file that conflicts; a conflict anywhere else
aborts and reports, so nobody else's work is overwritten.
"""
import io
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
    except Exception as e:
        print('build stamp failed: %s' % e)

    # every page carries this build's stamp: the head asks the WebView to revalidate, the page
    # knows which build it came from, and ver.js reloads it once when the repo has moved on
    try:
        import re
        # only a page that is part of this push is stamped: a data-only push must not touch
        # the pages, or two agents pushing data would collide on the stamp line every time
        for f in sorted(os.listdir(ROOT)):
            if not f.endswith('.html') or f not in paths:
                continue
            fp = os.path.join(ROOT, f)
            src = io.open(fp, encoding='utf-8').read()
            t = src
            if 'http-equiv="Cache-Control"' not in t and '<head>' in t:
                t = t.replace('<head>', '<head>\n<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">\n<meta http-equiv="Pragma" content="no-cache">\n<meta http-equiv="Expires" content="0">', 1)
            if 'name="zsc-build"' in t:
                t = re.sub(r'<meta name="zsc-build" content="[^"]*">', '<meta name="zsc-build" content="%s">' % stamp, t, count=1)
            elif '</head>' in t:
                t = t.replace('</head>', '<meta name="zsc-build" content="%s">\n</head>' % stamp, 1)
            if 'src="ver.js' in t:
                t = re.sub(r'<script src="ver\.js\?v=[^"]*"></script>', '<script src="ver.js?v=%s"></script>' % stamp, t)
            elif '</body>' in t:
                t = t.replace('</body>', '<script src="ver.js?v=%s"></script>\n</body>' % stamp, 1)
            if t != src:
                io.open(fp, 'w', encoding='utf-8').write(t)
                if f not in paths:
                    paths.append(f)
        if 'ver.js' not in paths:
            paths.append('ver.js')
    except Exception as e:
        print('page stamp failed: %s' % e)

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
