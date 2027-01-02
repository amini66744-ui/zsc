#!/usr/bin/env python3
"""Head-to-head: the last meetings between the two teams of a match, from the source.

The source's own match page carries a block headed «آخر لقاءات جمعت الفريقين»: the last
meetings between the two sides, newest first, each with its date, its competition and its
score. This reads that block off the page and files it per match id, so the app reads a
file of its own instead of asking a third party while someone is looking at a screen.

Rules it keeps:
- only rows the source printed, only rows whose two teams are the two teams of this match;
- the match's own row is dropped (it is the page the reader is already on);
- a pair the source has no history for is filed as an empty list, and the app hides the
  block rather than drawing an empty box;
- a page is read once: an id already in the file is skipped, and an empty answer is
  re-checked only after EMPTY_RECHECK_DAYS, so a run cannot spend itself on the same ids.

Usage:
  python3 scripts/build_h2h.py                # fill what is missing, soonest match first
  python3 scripts/build_h2h.py --limit 200    # bound one run (the sandbox caps a call)
  python3 scripts/build_h2h.py --refresh      # re-read every id in the file
"""
import datetime, json, os, re, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
OUT = os.path.join(DATA, 'h2h.json')
PAGE = 'https://www.ysscores.com/ar/match/%s/x'
EMPTY_RECHECK_DAYS = 7
KEEP = 5

ROW = re.compile(
    r'<div class="full-m-item ([a-z0-9]+)">\s*'
    r'<div class="teams">\s*'
    r'<span class="team-a">([^<]*)</span>\s*'
    r'<span class="result">([^<]*)</span>\s*'
    r'<span class="team-b">([^<]*)</span>\s*'
    r'</div>\s*<div class="date">([^<]*)</div>\s*'
    r'<div class="champ">([^<]*)</div>', re.S)
HEAD = 'آخر لقاءات جمعت الفريقين'


def now():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2)))


def read_json(name, key='matches'):
    try:
        d = json.load(open(os.path.join(DATA, name), encoding='utf-8'))
    except Exception:
        return []
    v = d.get(key) if isinstance(d, dict) else d
    if isinstance(v, dict):
        return list(v.values())
    return v or []


def norm(s):
    s = re.sub(r'[\u064B-\u0652]', '', str(s or ''))
    s = re.sub(r'\s+', '', s)
    return re.sub(r'^(نادي|نادى)', '', s)


def same(a, b):
    """the source spells a club its own way; an exact match or one containing the other counts"""
    x, y = norm(a), norm(b)
    if not x or not y:
        return False
    return x == y or (len(y) >= 4 and y in x) or (len(x) >= 4 and x in y)


def pair_ok(h, a, home, away):
    return ((same(h, home) and same(a, away)) or (same(h, away) and same(a, home)))


def winner(score):
    m = re.match(r'\s*(\d+)\s*-\s*(\d+)\s*$', score or '')
    if not m:
        return ''
    x, y = int(m.group(1)), int(m.group(2))
    return 'h' if x > y else ('a' if y > x else '')


def parse(html, mid, home, away, date):
    i = html.find(HEAD)
    if i < 0:
        return []
    seg = html[i:i + 60000]
    j = seg.find('full-matches')
    if j < 0:
        return []
    k = seg.find('match-block-item', j)
    block = seg[j:k if k > 0 else len(seg)]
    rows, seen = [], set()
    for cls, ta, sc, tb, d, champ in ROW.findall(block):
        ta, tb, sc, d, champ = ta.strip(), tb.strip(), sc.strip(), d.strip(), champ.strip()
        if not (ta and tb and sc and d):
            continue
        if not pair_ok(ta, tb, home, away):
            continue
        # the match's own row: same day, same two teams, and it is already the page itself
        if d == date and pair_ok(ta, tb, home, away):
            continue
        if d in seen:
            continue
        seen.add(d)
        rows.append({'d': d, 'c': champ, 'h': ta, 'a': tb, 's': sc, 'w': winner(sc)})
    rows.sort(key=lambda r: r['d'], reverse=True)
    return rows[:KEEP]


def fetch(mid, timeout=25):
    r = subprocess.run(['curl', '-s', '-L', '-m', str(timeout),
                        '-A', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                              '(KHTML, like Gecko) Chrome/124.0 Safari/537.36', PAGE % mid],
                       capture_output=True, text=True)
    return r.stdout or ''


# the site answers a burst of reads with a bot challenge, so requests are spaced out: one gate
# that every thread passes through, and a challenge page is waited out rather than counted
GATE = threading.Lock()
LAST = [0.0]
GAP = [1.5]


def gate():
    while True:
        with GATE:
            wait = LAST[0] + GAP[0] - time.time()
            if wait <= 0:
                LAST[0] = time.time()
                return
        time.sleep(min(wait, 0.4))


def one(item):
    mid, home, away, date = item
    for attempt in range(3):
        gate()
        html = fetch(mid)
        if len(html) >= 20000:
            return mid, parse(html, mid, home, away, date), len(html)
        # a challenge page is the site asking for room: wait longer, then ask once more
        time.sleep(8 * (attempt + 1))
    return mid, None, 0          # still refused: not filed, tried again next run


def main():
    argv = sys.argv[1:]
    limit = None
    if '--limit' in argv:
        limit = int(argv[argv.index('--limit') + 1])
    refresh = '--refresh' in argv
    threads = 1
    if '--threads' in argv:
        threads = int(argv[argv.index('--threads') + 1])
    if '--gap' in argv:
        GAP[0] = float(argv[argv.index('--gap') + 1])
    budget = 90.0
    if '--seconds' in argv:
        budget = float(argv[argv.index('--seconds') + 1])
    started = time.time()

    try:
        cur = json.load(open(OUT, encoding='utf-8'))
    except Exception:
        cur = {}
    store = cur.get('matches') if isinstance(cur, dict) else {}
    store = store if isinstance(store, dict) else {}

    live = {}
    try:
        lv = json.load(open(os.path.join(DATA, 'live.json'), encoding='utf-8')).get('matches') or {}
    except Exception:
        lv = {}
    for mid, r in lv.items():
        if isinstance(r, dict):
            live[str(mid)] = r
    targets, seen = [], set()
    # soonest first, then the most recent results: the matches a reader is most likely to open
    up = [r for r in read_json('matches.json') if r.get('id') and r.get('home') and r.get('away')]
    fin = [r for r in read_json('results.json') if r.get('id') and r.get('home') and r.get('away')]
    # nearest to today first, in both directions: the list a reader is looking at today is
    # today's fixtures and today's results, and a pair three months away can wait its turn
    today = now().date()

    def near(r):
        try:
            d = datetime.date.fromisoformat(str(r.get('date') or '')[:10])
        except Exception:
            return 9999
        return abs((d - today).days)
    up.sort(key=near)
    fin.sort(key=near)
    for mid, r in live.items():
        if mid in seen:
            continue
        seen.add(mid)
        targets.append((mid, r.get('home') or '', r.get('away') or '',
                        str(r.get('date') or r.get('ts') or '')[:10]))
    for r in up + fin:
        mid = str(r['id'])
        if mid in seen:
            continue
        seen.add(mid)
        targets.append((mid, r.get('home') or '', r.get('away') or '', str(r.get('date') or '')))

    todo = []
    stamp = now()
    for t in targets:
        mid = t[0]
        hit = store.get(mid)
        if refresh or not hit:
            todo.append(t)
            continue
        if not hit.get('rows'):
            try:
                at = datetime.datetime.fromisoformat(hit.get('at'))
            except Exception:
                at = None
            if not at or (stamp - at).days >= EMPTY_RECHECK_DAYS:
                todo.append(t)
    if limit:
        todo = todo[:limit]

    done = empty = failed = rows_total = kept = 0

    def save():
        # a run that read nothing new must not replace a good file with an empty one
        if not store:
            print('nothing filed and nothing held: file left as it was')
            return
        out = {'updated': stamp.isoformat(timespec='seconds'), 'matches': store}
        tmp = OUT + '.tmp'
        json.dump(out, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        os.replace(tmp, OUT)

    def work(item):
        if time.time() - started > budget:
            return item[0], 'skip', 0
        return one(item)

    with ThreadPoolExecutor(max_workers=threads) as ex:
        for mid, rows, size in ex.map(work, todo):
            if rows == 'skip':
                continue
            if rows is None:
                failed += 1
                continue
            prev = (store.get(mid) or {}).get('rows') or []
            # a refresh may only add: rows already filed for this pair stay, so a page that
            # answers with less than it did before can never shrink what the card shows
            merged = {r['d']: r for r in prev if r.get('d')}
            for r in rows:
                merged[r['d']] = r
            rows = sorted(merged.values(), key=lambda r: r['d'], reverse=True)[:KEEP]
            if prev and not rows:
                kept += 1
                continue
            store[mid] = {'at': stamp.isoformat(timespec='seconds'), 'rows': rows}
            done += 1
            rows_total += len(rows)
            if not rows:
                empty += 1
            if done % 10 == 0:
                save()

    save()
    print('read %d pages: %d filed, %d with no history, %d failed, %d kept as they were; '
          '%d rows; file holds %d matches'
          % (done + failed + kept, done, empty, failed, kept, rows_total, len(store)))
    print('left to read: %d' % max(0, len(targets) - len([m for m in store if m in seen])))


if __name__ == '__main__':
    main()
