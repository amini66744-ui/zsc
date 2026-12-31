#!/usr/bin/env python3
"""Check every stored Egyptian match detail against the source's own page, a little at a time.

The source throttles rapid reads and answers with a stub, so this is paced and resumable: it keeps
its progress in data/details_sweep.json and each run checks as many matches as fit in the time
given. A field that disagrees is recorded, never silently rewritten.
"""
import html, json, os, random, re, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
OUT = os.path.join(DATA, 'details_sweep.json')
BUDGET = float(os.environ.get('BUDGET', '70'))
PAUSE = float(os.environ.get('PAUSE', '2.0'))


def norm(s):
    s = html.unescape(str(s or ''))
    s = re.sub(r'<[^>]+>', ' ', s)
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    return re.sub(r'\s+', ' ', s)


def main():
    d = json.load(open(os.path.join(DATA, 'details.json'), encoding='utf-8'))['matches']
    keys = [k for k, v in d.items() if v.get('v') or v.get('c') or v.get('round')]
    state = {'checked': {}, 'differ': {}, 'stub': 0, 'updated': ''}
    try:
        state = json.load(open(OUT, encoding='utf-8'))
    except Exception:
        pass
    todo = [k for k in keys if k not in state['checked']]
    # one venue was wrong three times in a row and always the same way: a Cairo International
    # Stadium default where the source names another ground. Those entries are checked first, so
    # a systematic mistake is found in minutes rather than by sampling luck.
    cairo = [k for k in todo if (d[k].get('v') or '') == 'استاد القاهرة الدولي']
    rest = [k for k in todo if k not in set(cairo)]
    random.seed(5)
    random.shuffle(rest)
    todo = cairo + rest
    print('cairo-default entries to check first:', len(cairo))
    print('remaining', len(todo), 'of', len(keys))
    start = time.time()
    done = 0
    for mid in todo:
        if time.time() - start > BUDGET:
            break
        r = subprocess.run(['curl', '-s', '-L', '-m', '20', '-H', 'User-Agent: Mozilla/5.0',
                            '-o', '/tmp/ysx.html', '-w', '%{size_download}',
                            'https://www.ysscores.com/ar/match/%s/x' % mid], capture_output=True, text=True)
        size = int((r.stdout or '0').strip() or 0)
        if size < 20000:
            state['stub'] += 1
            time.sleep(PAUSE)
            continue
        t = norm(open('/tmp/ysx.html', encoding='utf-8', errors='ignore').read())
        v = d[mid]
        miss = [f for f in ('v', 'c', 'round') if v.get(f) and norm(v[f]) not in t]
        state['checked'][mid] = 1 if not miss else 0
        if miss:
            state['differ'][mid] = {'fields': miss, 'v': v.get('v'), 'c': v.get('c'), 'round': v.get('round')}
        done += 1
        time.sleep(PAUSE)
    state['updated'] = time.strftime('%Y-%m-%dT%H:%M:%S')
    json.dump(state, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    ok = sum(1 for x in state['checked'].values() if x)
    print('checked so far', len(state['checked']), '| agree', ok, '| differ', len(state['differ']), '| stubs', state['stub'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
