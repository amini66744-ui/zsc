"""One-off: put the club crest, the national flag and the nationality on every stored
player file, read from the player's own page. Skips files that already carry both."""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

D = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'players')


def clean(s):
    return re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', s or '')).strip()


def head(pid):
    url = 'https://www.ysscores.com/ar/player/%s/x' % pid
    try:
        r = subprocess.run(['curl', '-s', '-L', '-m', '25', url], capture_output=True, text=True)
        h = r.stdout or ''
    except Exception:
        return None
    if len(h) < 20000:
        return None
    out = {}
    for mm in re.finditer(r'class="player-number-item">\s*<a[^>]*>\s*<img title="([^"]*)"[^>]*src="([^"]+)"', h, re.S):
        title, src = clean(mm.group(1)), mm.group(2)
        if '/teams/' in src and 'crest' not in out:
            out['crest'] = src
        elif '/flags/' in src and 'flag' not in out:
            out['flag'] = src
            if title:
                out['nat'] = title
    return out or None


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 10 ** 6
    todo = []
    for fn in sorted(os.listdir(D)):
        if not fn.endswith('.json'):
            continue
        p = os.path.join(D, fn)
        try:
            cur = json.load(open(p, encoding='utf-8'))
        except Exception:
            continue
        if cur.get('crest') and cur.get('flag'):
            continue
        todo.append(fn[:-5])
    print('missing', len(todo), flush=True)
    todo = todo[:limit]
    got = 0
    with ThreadPoolExecutor(max_workers=12) as ex:
        for pid, res in zip(todo, ex.map(head, todo)):
            if not res:
                continue
            p = os.path.join(D, pid + '.json')
            try:
                cur = json.load(open(p, encoding='utf-8'))
            except Exception:
                continue
            cur.update(res)
            json.dump(cur, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
            got += 1
    print('filled', got, 'of', len(todo), flush=True)


main()
