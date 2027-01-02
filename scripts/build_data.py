#!/usr/bin/env python3
"""Build the static data files the app reads.

Everything here is fetched on the build side (this script), never by the phone:
the app only ever reads data/*.json from the repo. Source: ysscores, read through
the Google translate proxy because the site sends no CORS headers.
"""
import hashlib, json, re, subprocess, sys, time, datetime, os
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
COMPS = {
    'lge':  ('58553', 'Egyptian-League'),
    'acl':  ('77783', 'CAF-Champions-League'),
    'conf': ('76684', 'CAF-Confederation-Cup'),
    'cup':  ('58881', 'Egypt-Cup'),
    'lc':   ('560100', 'Egyptian-League-Cup'),
}
CAIRO = datetime.timezone(datetime.timedelta(hours=2))

COMP_NAMES = {'الدوري المصري': 'lge', 'كأس مصر': 'cup', 'كأس الرابطة': 'lc',
              'الدوري الإنجليزي الممتاز': 'epl',
              'دوري أبطال أفريقيا': 'acl', 'كأس الكونفيدرالية': 'conf'}
COMP_BY_ID = {v[0]: k for k, v in COMPS.items()}

CREST_PATH = os.path.join(DATA, 'crests.json')


def crest_store():
    """Team name -> crest URL. Kept across runs so a refresh can never strip a crest."""
    try:
        m = json.load(open(CREST_PATH, encoding='utf-8'))
        return m if isinstance(m, dict) else {}
    except Exception:
        return {}


def crest_save(m):
    try:
        json.dump(m, open(CREST_PATH, 'w'), ensure_ascii=False, indent=0, sort_keys=True)
    except Exception:
        pass


def crest_fill(rows, crests):
    """Use the crest found on the page, else the one we already know for that team."""
    for r in rows:
        url = (r.get('img') or '').strip()
        if url:
            crests[r['team']] = url
        else:
            r['img'] = crests.get(r['team'], '')
    return rows


CACHE_DIR = '/tmp/zsc-cache'
PROXY_DOWN = [False]      # the translate proxy refused a read in this run


def _cache_key(path):
    return os.path.join(CACHE_DIR, hashlib.md5(path.encode()).hexdigest()[:16])


def get(path, tries=3, timeout=40, fresh=False):
    """Source page, cached on disk for the paths that are re-read across a run.

    Team pages carry the full fixture run and change slowly; a match page is only worth
    re-reading when the match is near. The cache is what keeps a refresh inside one go.
    """
    if fresh:
        ttl = 0
    elif path.startswith('team/'):
        ttl = 6 * 3600
    elif path.startswith('match/'):
        ttl = 900
    elif path.startswith('player/'):
        ttl = 24 * 3600
    else:
        ttl = 0
    key = None
    if ttl:
        key = _cache_key(path)
        try:
            if os.path.exists(key + '.html') and time.time() - os.path.getmtime(key + '.html') < ttl:
                return open(key + '.html', encoding='utf-8', errors='ignore').read()
        except Exception:
            pass
    # player pages are plain HTML and read fine straight from the site; going direct keeps them
    # out of the translate proxy's rate limit, which is what left hundreds of players empty.
    # Once the proxy has refused a read in this run it stays out of the way: it refuses in
    # bursts, and asking it again for every page would spend the whole run on 429s.
    direct = path.startswith('player/') or PROXY_DOWN[0]
    url = (('https://www.ysscores.com/ar/' + path) if direct else
           ('https://www-ysscores-com.translate.goog/ar/' + path +
            '?_x_tr_sl=ar&_x_tr_tl=en&_x_tr_hl=en'))
    url += ('?' if '?' not in url else '&') + 'cb=%d' % int(time.time() * 1000)
    for i in range(tries):
        r = subprocess.run(['curl', '-s', '-L', '-m', str(timeout), url], capture_output=True, text=True)
        if r.stdout and len(r.stdout) > 20000:
            if key:
                try:
                    os.makedirs(CACHE_DIR, exist_ok=True)
                    open(key + '.html', 'w', encoding='utf-8').write(r.stdout)
                except Exception:
                    pass
            return r.stdout
        # the proxy answers 429 once it has had enough use, and it is the same page behind it:
        # the site serves that page itself, so a refused proxy read falls back to the site
        if not direct:
            PROXY_DOWN[0] = True
            d = subprocess.run(['curl', '-s', '-L', '-m', str(timeout),
                                'https://www.ysscores.com/ar/' + path +
                                ('?' if '?' not in path else '&') +
                                'cb=%d' % int(time.time() * 1000)],
                               capture_output=True, text=True)
            if d.stdout and len(d.stdout) > 20000:
                if key:
                    try:
                        os.makedirs(CACHE_DIR, exist_ok=True)
                        open(key + '.html', 'w', encoding='utf-8').write(d.stdout)
                    except Exception:
                        pass
                return d.stdout
        time.sleep(1 + i)
    return ''

def clean(s):
    return re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', s or '')).strip()

def iso(d):
    m = re.search(r'(\d{1,2})-(\d{1,2})-(\d{4})', d or '')
    return '%s-%s-%s' % (m.group(3), m.group(2), m.group(1)) if m else ''

def parse_matches(h):
    """Every match row on a championship or team page, with its week date and round."""
    marks = []
    for m in re.finditer(r'<span class="date">([^<]*)</span>', h):
        marks.append((m.start(), 'date', m.group(1).strip()))
    for m in re.finditer(r'class="champ-title"[^>]*>(.{0,400}?)<b>([^<]*)</b>', h, re.S):
        seg = h[max(0, m.start() - 700):m.start()]
        cid = re.search(r'championship/(\d+)/', seg)
        marks.append((m.start(), 'round', {'title': m.group(2).strip(),
                                           'cid': cid.group(1) if cid else ''}))
    for m in re.finditer(r'<a [^>]*match_id="(\d+)"[^>]*>', h):
        tag = m.group(0)
        hm = re.search(r'home_name="([^"]*)"', tag)
        if not hm:
            continue

        def at(name):
            mm = re.search(name + r'="([^"]*)"', tag)
            return mm.group(1) if mm else ''

        body = h[m.start():m.start() + 2500]
        a = re.search(r'class="first-team-result[^"]*"[^>]*>(.*?)</', body, re.S)
        b = re.search(r'class="second-team-result[^"]*"[^>]*>(.*?)</', body, re.S)
        rnd = at('title')
        marks.append((m.start(), 'match', {
            'id': m.group(1), 'home': at('home_name'), 'away': at('away_name'),
            'hi': at('home_image'), 'ai': at('away_image'),
            'status': at('data-status'),
            'hs': clean(a.group(1)) if a else '', 'as': clean(b.group(1)) if b else '',
            'hl': at('home_link'), 'al': at('away_link'), 'row_round': rnd,
        }))
    marks.sort(key=lambda x: x[0])
    date = rnd = cid = ''
    out = []
    for _, kind, val in marks:
        if kind == 'date':
            date = val
        elif kind == 'round':
            rnd, cid = val['title'], val['cid']
        else:
            val['date'] = iso(date)
            val['round'] = val.get('row_round') or rnd
            val['comp_id'] = cid
            if val['date']:
                out.append(val)
    return out


def team_ids(h):
    ids = []
    for m in re.finditer(r'<a [^>]*match_id="\d+"[^>]*>', h):
        for attr in ('home_link', 'away_link'):
            mm = re.search(attr + r'="[^"]*/team/(\d+)/', m.group(0))
            if mm and mm.group(1) not in ids:
                ids.append(mm.group(1))
    return ids


TEAM_CACHE = {}


def team_fixtures(tid):
    """A team page lists that team's whole fixture run, which is how we get past the two
    rounds the competition page shows."""
    if tid in TEAM_CACHE:
        return TEAM_CACHE[tid]
    h = get('team/%s/x' % tid)
    rows = parse_matches(h) if h else []
    TEAM_CACHE[tid] = rows
    return rows


def championship(key):
    _, slug = COMPS[key]
    h = get('championship/%s/%s' % (COMPS[key][0], slug))
    own = parse_matches(h)
    for m in own:
        m['comp_known'] = True
    ids = team_ids(h)
    extra = []
    if ids:
        with ThreadPoolExecutor(max_workers=6) as ex:
            for rows in ex.map(team_fixtures, ids):
                extra += rows
    seen = {}
    for m in own + extra:
        m['comp'] = key
        cur = seen.get(m['id'])
        if cur is None:
            seen[m['id']] = m
            continue
        for k in ('hs', 'as', 'status', 'round'):
            if not cur.get(k) and m.get(k):
                cur[k] = m[k]
    print(key, len(own), 'on the competition page,', len(seen), 'with the team pages')
    return list(seen.values())


def details(mid, fresh=False):
    h = get('match/%s/x' % mid, fresh=fresh)
    if not h:
        return None
    o = {'t': '', 'v': '', 'c': '', 'm': '', 'r': '', 'competition': '', 'round': '', 'score': '', 'state': ''}
    mm = re.search(r'id="match_datetime"[^>]*value="([^"]+)"', h)
    if mm:
        try:
            dt = datetime.datetime.strptime(mm.group(1).strip(), '%a, %d %b %Y %H:%M:%S GMT')
            dt = dt.replace(tzinfo=datetime.timezone.utc).astimezone(CAIRO)
            o['t'] = dt.strftime('%H:%M')
            o['ts'] = dt.strftime('%Y-%m-%dT%H:%M:%S+02:00')
        except Exception:
            pass
    # the server-rendered live state: the score sits in the score elements, the minute in
    # data-minutes and the phase in the status span. Reading them beats waiting for the
    # script-rendered widget, which our fetch never sees.
    mid = ''
    mm = re.search(r'id="match_datetime"[^>]*value="([^"]+)"', h)
    sc = re.search(r'<b id="home-score-(\d+)"[^>]*>([^<]*)</b>', h)
    if sc:
        mid = sc.group(1)
    if mid:
        hs = re.search(r'<b id="home-score-' + mid + r'"[^>]*>([^<]*)</b>', h)
        as_ = re.search(r'<b id="away-score-' + mid + r'"[^>]*>([^<]*)</b>', h)
        if hs and as_:
            a, b = clean(hs.group(1)), clean(as_.group(1))
            if re.match(r'^\d+$', a) and re.match(r'^\d+$', b):
                o['score'] = '%s - %s' % (a, b)
        # the source prints 45 or 90 while the half runs out; when it prints the stoppage
        # minute itself (45+2) keep it as printed instead of dropping the plus
        mn = re.search(r'data-minutes="(\d+(?:\+\d+)?)"', h)
        if mn:
            o['minute'] = mn.group(1)
        st = re.search(r'id="result-detail-status-' + mid + r'"[^>]*>([^<]*)<', h)
        if st:
            o['status_text'] = clean(st.group(1))
        ck = re.search(r'id="match-detail-time-' + mid + r'"[^>]*>([^<]*)<', h)
        if ck:
            o['clock'] = clean(ck.group(1))

    # live statistics: the source prints them as rows of home value / title / away value
    stats = []
    for blk in re.split(r'class="stats-text-item', h)[1:]:
        mm2 = re.search(r'<span>([^<]*)</span>\s*<span class="title">([^<]*)</span>\s*<span>([^<]*)</span>', blk)
        if not mm2:
            continue
        a, t, b = clean(mm2.group(1)), clean(mm2.group(2)), clean(mm2.group(3))
        if t and (a or b):
            stats.append({'t': t, 'a': a, 'b': b})
    if stats:
        o['stats'] = stats

    for blk in re.split(r'<div class="match-info-item">', h)[1:]:
        k = re.search(r'class="title">([^<]*)', blk)
        v = re.search(r'class="content">(.*?)</div>', blk, re.S)
        if not k:
            continue
        key = k.group(1).strip()
        val = clean(v.group(1) if v else '')
        if not val:
            continue
        if 'ملعب' in key:
            o['v'] = o['v'] or val
        elif 'قناة' in key:
            o['c'] = o['c'] or val
        elif 'معلق' in key:
            o['m'] = o['m'] or val
        elif 'حكم' in key:
            o['r'] = o['r'] or val
        elif 'بطولة' in key:
            o['competition'] = o['competition'] or val
        elif 'جولة' in key:
            o['round'] = o['round'] or val
    det = re.search(r'id="detail[^"]*"[^>]*class="([^"]*)"', h) or re.search(r'class="([^"]*)"[^>]*id="detail', h)
    cls = det.group(1) if det else ''
    if 'full-match' in cls:
        o['state'] = 'finished'
    elif 'stopped-match' in cls:
        # the source stops the match at the break and drops its status words; this class is
        # what says the half is over, not the minute
        o['state'] = 'ht'
    elif 'live-match' in cls:
        o['state'] = 'live'
    evs = []
    for m in re.finditer(r'<div class="match-event-item([^"]*)">(.*?)</div>\s*</div>', h, re.S):
        cls, body = m.group(1), m.group(2)
        a = re.search(r'<a[^>]*event_name="([^"]*)"[^>]*>', body)
        if not a:
            continue
        tag = a.group(0)
        def at(name):
            mm = re.search(name + r'="([^"]*)"', tag)
            return mm.group(1) if mm else ''
        evs.append({'min': at('min'), 'name': at('player_a'), 'sub': at('player_s'),
                    'en': at('event_name'), 'side': ('a' if 'for-team-a' in cls else 'b')})
    o['events'] = evs
    stats = {}
    for m in re.finditer(r'class="stats-text-item[^"]*">\s*<span>([^<]*)</span>\s*<span class="title">([^<]*)</span>\s*<span>([^<]*)</span>', h):
        a, title, b = clean(m.group(1)), clean(m.group(2)), clean(m.group(3))
        if title and (a or b):
            stats[title] = [a, b]
    if stats:
        o['stats'] = stats
    mr = re.search(r'class="main-result[^"]*">(.*?)</div>', h, re.S)
    if mr:
        blk = mr.group(1)
        bs = re.findall(r'<b[^>]*>([^<]*)</b>', blk)
        if len(bs) > 1:
            o['score'] = '%s - %s' % (clean(bs[0]), clean(bs[1]))
        st = re.search(r'<span[^>]*>([^<]*)</span>', blk)
        if st:
            o['state_text'] = clean(st.group(1))
    if not o['state'] and o.get('state_text'):
        t = o['state_text']
        if 'انتهت' in t:
            o['state'] = 'finished'
        elif 'الشوط' in t or 'بين' in t:
            o['state'] = 'ht'
        elif 'مباشر' in t or 'جارية' in t:
            o['state'] = 'live'
    return o

def league_table(crests=None):
    h = get('championship/58553/Egyptian-League-rank')
    scope = h[h.find('standing_rank0'):]
    rows = []
    for blk in re.split(r'<div class="rank-row', scope)[1:]:
        def cell(cls):
            mm = re.search(r'class="rank-col ' + cls + r'[^"]*">(.*?)</div>', blk, re.S)
            return clean(mm.group(1)) if mm else ''
        team = cell('name')
        if not team:
            continue
        crest = re.search(r'<img src="([^"]+)"', blk)
        rows.append({'rank': cell('number'), 'team': team, 'img': crest.group(1) if crest else '',
                     'p': cell('played'), 'w': cell('win'),
                     'd': cell('equal'), 'l': cell('lose'), 'gd': cell('diff'), 'pts': cell('points')})
    seen = set(); out = []
    for r in rows:
        if r['team'] in seen:
            continue
        seen.add(r['team']); out.append(r)
    if crests is not None:
        crest_fill(out, crests)
    return out[:20]

def group_tables(key, crests=None):
    _, slug = COMPS[key]
    h = get('championship/%s/%s-rank' % (COMPS[key][0], slug))
    groups = []
    parts = re.split(r'class="collapse-item-wrap groups-item ([A-Z])"', h)
    for i in range(1, len(parts), 2):
        letter, body = parts[i], parts[i + 1]
        rows = []
        for blk in re.split(r'<div class="rank-row', body)[1:]:
            def cell(cls):
                mm = re.search(r'class="rank-col ' + cls + r'[^"]*">(.*?)</div>', blk, re.S)
                return clean(mm.group(1)) if mm else ''
            team = cell('name')
            if not team or not re.match(r'^\d+$', cell('number')):
                continue
            crest = re.search(r'<img src="([^"]+)"', blk)
            rows.append({'rank': cell('number'), 'team': team, 'img': crest.group(1) if crest else '',
                         'p': cell('played'), 'w': cell('win'),
                         'd': cell('equal'), 'l': cell('lose'), 'gd': cell('diff'), 'pts': cell('points')})
        seen = set(); uniq = []
        for r in rows:
            if r['team'] in seen:
                continue
            seen.add(r['team']); uniq.append(r)
        if crests is not None:
            crest_fill(uniq, crests)
        if uniq and letter not in [g['group'] for g in groups]:
            groups.append({'group': letter, 'rows': uniq[:4]})
    return groups

PLAYER_IDS = {}


def player_ids():
    global PLAYER_IDS
    if PLAYER_IDS:
        return PLAYER_IDS
    try:
        for fn in os.listdir(PLAYERS_DIR):
            if not fn.endswith('.json'):
                continue
            try:
                d = json.load(open(os.path.join(PLAYERS_DIR, fn), encoding='utf-8'))
            except Exception:
                continue
            nm = d.get('name')
            if nm and nm not in PLAYER_IDS:
                PLAYER_IDS[nm] = d.get('id') or fn[:-5]
    except Exception:
        pass
    return PLAYER_IDS


def scorers(key):
    _, slug = COMPS[key]
    h = get('championship/%s/%s-goals' % (COMPS[key][0], slug))
    out = []
    scope = h[h.find('goals_rank_player_champ'):] if 'goals_rank_player_champ' in h else h
    for blk in re.split(r'<div class="rank-row', scope)[1:]:
        nm = re.search(r'rank-col name.*?title="([^"]+)"', blk, re.S)
        club = re.search(r'<p>([^<]*)</p>', blk)
        goals = re.search(r'class="rank-col white">(\d+)<', blk)
        pic = re.search(r'<div class="img">\s*<img[^>]+src="([^"]+)"', blk, re.S)
        if not nm:
            continue
        nmv = clean(nm.group(1))
        pid = player_ids().get(nmv) or player_ids().get(nmv.replace('أ', 'ا'))
        out.append({'player': nmv, 'club': clean(club.group(1)) if club else '',
                    'goals': goals.group(1) if goals else '',
                    'img': (pic.group(1) if pic else '').replace('&amp;', '&'),
                    'id': pid or ''})
        if len(out) >= 15:
            break
    return out


FEED = ('https://news.google.com/rss/search?q=%D9%86%D8%A7%D8%AF%D9%8A+'
        '%D8%A7%D9%84%D8%B2%D9%85%D8%A7%D9%84%D9%83&hl=ar&gl=EG&ceid=EG:ar')

AR_MON = {'Jan': 'يناير', 'Feb': 'فبراير', 'Mar': 'مارس', 'Apr': 'أبريل', 'May': 'مايو', 'Jun': 'يونيو',
          'Jul': 'يوليو', 'Aug': 'أغسطس', 'Sep': 'سبتمبر', 'Oct': 'أكتوبر', 'Nov': 'نوفمبر', 'Dec': 'ديسمبر'}

def news():
    r = subprocess.run(['curl', '-s', '-L', '-m', '40', '-A', 'zsc-bot/1.0', FEED],
                       capture_output=True, text=True)
    items = []
    for it in re.findall(r'<item>(.*?)</item>', r.stdout, re.S):
        t = re.search(r'<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>', it, re.S)
        l = re.search(r'<link>(.*?)</link>', it, re.S)
        d = re.search(r'<pubDate>(.*?)</pubDate>', it, re.S)
        if not t or not l:
            continue
        title = clean(t.group(1))
        date = ''
        ts = 0
        if d:
            try:
                dt = datetime.datetime.strptime(d.group(1).strip()[:16], '%a, %d %b %Y')
                date = '%d %s %d' % (dt.day, AR_MON.get(dt.strftime('%b'), dt.strftime('%b')), dt.year)
                ts = int(dt.timestamp())
            except Exception:
                pass
        items.append({'t': title, 'u': l.group(1).strip(), 'd': date, 'ts': ts})
    items.sort(key=lambda x: -(x['ts'] or 0))
    return items[:40]



def news_only():
    """Refresh only data/news.json (short cadence). Exit 0 when the file is current,
    1 when the feed came back empty or short and the previous file was kept."""
    path = os.path.join(DATA, 'news.json')
    prev = []
    if os.path.exists(path):
        try:
            prev = json.load(open(path)).get('items') or []
        except Exception:
            prev = []
    nw = news()
    if not nw or (len(nw) < 5 and len(prev) >= 5):
        print('news fetch empty/short (%d items); keeping previous news.json (%d items)'
              % (len(nw or []), len(prev)))
        return 1
    if nw == prev:
        print('news unchanged (%d items)' % len(nw))
        return 0
    stamp = datetime.datetime.now(CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00')
    json.dump({'updated': stamp, 'items': nw}, open(path, 'w'), ensure_ascii=False, indent=0)
    print('news %d items (was %d)' % (len(nw), len(prev)))
    return 0


LINEUP_PATH = os.path.join(DATA, 'lineups.json')


def lineups_store():
    try:
        d = json.load(open(LINEUP_PATH, encoding='utf-8'))
        return d.get('matches', {}) if isinstance(d, dict) else {}
    except Exception:
        return {}


def lineup(mid):
    """The source's own lineup payload for one match, or None when it has not published one."""
    url = 'https://www.ysscores.com/ar/match_lineup?match_code=%s' % mid
    for i in range(2):
        r = subprocess.run(['curl', '-s', '-L', '-m', '25', url], capture_output=True, text=True)
        txt = (r.stdout or '').strip()
        if txt.startswith('{'):
            try:
                d = json.loads(txt)
            except Exception:
                d = None
            if isinstance(d, dict) and d.get('lineup') and d.get('info'):
                lu = d['lineup'] or {}
                if any(isinstance(v, dict) and any(k in v for k in ('G', 'D', 'M', 'F', 'S')) for v in lu.values()):
                    return d
        time.sleep(1 + i)
    return None



def lineup_players(path):
    """How many players a stored lineup file actually names."""
    try:
        d = json.load(open(path, encoding='utf-8'))
    except Exception:
        return 0
    n = 0
    for _tid, team in (d.get('lineup') or {}).items():
        if not isinstance(team, dict):
            continue
        for g in ('G', 'D', 'M', 'F'):
            grp = team.get(g) or {}
            items = grp.items() if isinstance(grp, dict) else enumerate(grp or [])
            for _k, row in items:
                if ((row or {}).get('player') or {}).get('title'):
                    n += 1
    return n



def lineup_players_payload(lu):
    """The same count, for a payload that has not been written to disk yet."""
    n = 0
    for _tid, team in (lu.get('lineup') or {}).items():
        if not isinstance(team, dict):
            continue
        for g in ('G', 'D', 'M', 'F'):
            grp = team.get(g) or {}
            items = grp.items() if isinstance(grp, dict) else enumerate(grp or [])
            for _k, row in items:
                if ((row or {}).get('player') or {}).get('title'):
                    n += 1
    return n


def build_lineups(fixtures, det):
    """Static lineups so the match page never depends on the phone reaching the source.
    One small file per match plus a tiny index, so a phone never downloads them all."""
    d = os.path.join(DATA, 'lineups')
    os.makedirs(d, exist_ok=True)
    ids = set()
    for fn in os.listdir(d):
        if not fn.endswith('.json'):
            continue
        mid = fn[:-5]
        # a file that carries the two teams but not one player is a read that came back before
        # the source published the eleven: it is worth nothing on screen, so it counts as
        # missing and is read again on a later run
        if lineup_players(os.path.join(d, fn)) > 0:
            ids.add(mid)
    today = datetime.datetime.now(CAIRO).date()
    want = []
    for f in fixtures:
        if f['id'] in ids:
            continue
        try:
            d0 = datetime.date.fromisoformat(f['date'])
        except Exception:
            d0 = today
        if f['status'] == '4' or abs((d0 - today).days) <= 2:
            want.append(f['id'])
    print('lineups to read', len(want))
    got = 0
    if want:
        with ThreadPoolExecutor(max_workers=4) as ex:
            for mid, lu in zip(want, ex.map(lineup, want)):
                # never write a lineup with no player in it: an empty pitch is worse than a
                # page that keeps asking, and a later run fills it the moment the source does
                if lu and lineup_players_payload(lu):
                    json.dump(lu, open(os.path.join(d, '%s.json' % mid), 'w'), ensure_ascii=False, indent=0)
                    ids.add(mid)
                    got += 1
    print('lineups', len(ids), 'new', got)
    try:
        json.dump({'updated': datetime.datetime.now(CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00'),
                   'ids': sorted(ids)}, open(LINEUP_PATH, 'w'), ensure_ascii=False, indent=0)
    except Exception:
        pass
    return ids



LASTXI_PATH = os.path.join(DATA, 'lastxi.json')


def build_lastxi():
    """For every team with an upcoming fixture, the most recent lineup we have stored.

    An upcoming match whose lineup the source has not published yet can then show the
    team's last known XI, labelled with the match it came from, instead of an empty block.
    Real stored data only; a team with nothing stored is simply absent from the file.
    """
    d = os.path.join(DATA, 'lineups')
    if not os.path.isdir(d):
        return
    meta = {}
    want = set()
    try:
        upcoming = json.load(open(os.path.join(DATA, 'matches.json'), encoding='utf-8'))
    except Exception:
        upcoming = {}
    for m in upcoming.get('matches', []):
        meta[str(m.get('id'))] = m
        want.add(m.get('home') or '')
        want.add(m.get('away') or '')
    try:
        results = json.load(open(os.path.join(DATA, 'results.json'), encoding='utf-8'))
    except Exception:
        results = {}
    for m in results.get('matches', []):
        meta.setdefault(str(m.get('id')), m)
    # the European leagues live in their own files: their clubs need a last known XI too, or
    # their match page draws an empty pitch until the source publishes that day's lineup
    for fn in os.listdir(os.path.join(DATA, 'comps')):
        if not fn.endswith('.json'):
            continue
        try:
            c = json.load(open(os.path.join(DATA, 'comps', fn), encoding='utf-8'))
        except Exception:
            continue
        for m in (c.get('upcoming') or []) + (c.get('finished') or []):
            meta.setdefault(str(m.get('id')), m)
        for m in (c.get('upcoming') or []):
            want.add(m.get('home') or '')
            want.add(m.get('away') or '')
        for m in (c.get('finished') or []):
            want.add(m.get('home') or '')
            want.add(m.get('away') or '')
    best = {}
    for fn in os.listdir(d):
        if not fn.endswith('.json'):
            continue
        mid = fn[:-5]
        try:
            lu = json.load(open(os.path.join(d, fn), encoding='utf-8'))
        except Exception:
            continue
        info = lu.get('info') or {}
        m = meta.get(mid) or {}
        date = m.get('date') or ''
        subs = lu.get('substitutions') or {}
        inj = lu.get('lineup_injureds') or {}
        for tid, team in (lu.get('lineup') or {}).items():
            if not isinstance(team, dict):
                continue
            name, lines = '', []
            for g in ('G', 'D', 'M', 'F'):
                grp = team.get(g) or {}
                items = list(grp.items()) if isinstance(grp, dict) else list(enumerate(grp or []))
                arr = []
                for _, pl_row in items:
                    pl = (pl_row or {}).get('player') or {}
                    if not name and (pl.get('team') or {}).get('title'):
                        name = pl['team']['title']
                    if not pl.get('title'):
                        continue
                    arr.append([pl.get('player_number') or '', pl['title'], pl.get('image') or '',
                                pl.get('position') or '', 1 if (pl_row or {}).get('captain') else 0,
                                (pl_row or {}).get('formation_position') or 0])
                arr.sort(key=lambda x: x[5])
                if arr:
                    lines.append([x[:5] for x in arr])
            if not name or not lines or name not in want:
                continue
            prev = best.get(name)
            if prev:
                # a full eleven is what draws a shape: a more recent lineup that arrived with a
                # man missing does not replace one that arrived complete
                n_new = sum(len(x) for x in lines)
                n_old = sum(len(x) for x in (prev.get('l') or []))
                if n_old == 11 and n_new < 11:
                    continue
                if n_new < 11 and n_old < 11 and prev.get('d', '') >= date:
                    continue
                if n_new == n_old and prev.get('d', '') >= date:
                    continue
            bench = []
            for x in ((subs.get(tid) or {}).get('sub') or []):
                pl = (x or {}).get('player') or {}
                if pl.get('title'):
                    bench.append([pl.get('player_number') or '', pl['title'], pl.get('image') or '',
                                  pl.get('position') or ''])
            absent = []
            for x in (inj.get(tid) or []):
                pl = (x or {}).get('player') or {}
                det = ' · '.join([((q.get('label') + ': ') if q.get('label') else '') + (q.get('value') or '')
                                  for q in ((x or {}).get('injury') or []) if isinstance(q, dict)])
                if pl.get('title'):
                    absent.append([pl['title'], pl.get('image') or '', det, (x or {}).get('type_name') or ''])
            fm = (info.get('home_formation') if str(info.get('home_team')) == str(tid)
                  else info.get('away_formation')) or ''
            opp = m.get('away') if m.get('home') == name else m.get('home')
            best[name] = {'m': mid, 'd': date, 'o': opp or '', 'fm': fm, 'l': lines,
                          'b': bench, 'a': absent}
    payload = {'updated': datetime.datetime.now(CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00'),
               'teams': best}
    json.dump(payload, open(LASTXI_PATH, 'w'), ensure_ascii=False, indent=0)
    print('last XI stored for %d teams' % len(best))



PLAYERS_DIR = os.path.join(DATA, 'players')


def player_profile(pid):
    """The source's own player page: photo, number, position, team, height, the clubs he has
    played for, and the season numbers it publishes per competition. Nothing invented."""
    h = get('player/%s/x' % pid, tries=2, timeout=20)
    if not h:
        return None
    o = {'id': str(pid)}
    m = re.search(r'class="player-page-heading">([^<]*)<', h)
    if m:
        o['name'] = clean(m.group(1))
    m = re.search(r'class="player-img">\s*<img src="([^"]+)"', h)
    if m:
        o['img'] = m.group(1)
    m = re.search(r'class="player-number-item">\s*<a[^>]*>\s*<img title="([^"]*)"[^>]*>\s*</a>\s*<span>(\d+)</span>', h, re.S)
    if m:
        o['team'], o['num'] = clean(m.group(1)), m.group(2)
    m = re.search(r'"birthDate"\s*:\s*"([^"]+)"', h)
    if m:
        o['dob'] = m.group(1)
    m = re.search(r'class="player-subline">([^<]*)<', h)
    if m:
        o['sub'] = clean(m.group(1))
    # the club crest and the national flag the page prints beside his shirt number
    for mm in re.finditer(r'class="player-number-item">\s*<a[^>]*>\s*<img title="([^"]*)"[^>]*src="([^"]+)"', h, re.S):
        title, src = clean(mm.group(1)), mm.group(2)
        if '/teams/' in src and not o.get('crest'):
            o['crest'] = src
        elif '/flags/' in src and not o.get('flag'):
            o['flag'] = src
            if title:
                o['nat'] = title
    for mm in re.finditer(r'class="player-info-item[^"]*">\s*<span>(.*?)</span>\s*<p>([^<]*)</p>', h, re.S):
        val, key = clean(mm.group(1)), clean(mm.group(2))
        if 'المركز' in key:
            o['position'] = val
        elif 'العمر' in key:
            o['age'] = val
        elif 'الطول' in key:
            o['height'] = val
        elif 'الوزن' in key:
            o['weight'] = val
        elif 'القدم' in key:
            o['foot'] = val
        elif 'القيمة' in key:
            o['value'] = val

    # season numbers, per competition the source lists: every tile it actually publishes
    tabs = []
    for mm in re.finditer(r'class="tab-filter-item[^"]*"[^>]*data-target="(\d+)"[^>]*>(.*?)</a>', h, re.S):
        crest = re.search(r'<img src="([^"]+)"', mm.group(2))
        nm = re.search(r'<span>([^<]*)</span>', mm.group(2))
        tabs.append({'id': mm.group(1), 'name': clean(nm.group(1)) if nm else '',
                     'crest': crest.group(1) if crest else ''})
    per = {}
    for mm in re.finditer(r'class="general-stats-item[^"]*"[^>]*league="(\d+)"[^>]*>(.*?)<div class="title">([^<]*)</div>', h, re.S):
        lg, blk, title = mm.group(1), mm.group(2), clean(mm.group(3))
        v = re.search(r'<span>(\d+)</span>', blk)
        if v and title:
            per.setdefault(lg, {})[title] = v.group(1)
    # the start and substitute split, and the club's matches in that competition
    split = {}
    for mm in re.finditer(r'data-percentage="(\d+)"(.{0,1200}?)<b>(\d+)</b>\s*<span>(أساسي|بديل)</span>', h, re.S):
        pct, count, label = mm.group(1), mm.group(3), mm.group(4)
        ids = re.findall(r'class="tab-content-item\s*(\d+)', h[:mm.start()])
        lg = ids[-1] if ids else ''
        sp = split.setdefault(lg, {})
        if label == 'أساسي':
            sp['starts'], sp['startsPct'] = count, pct
        else:
            sp['subs'], sp['subsPct'] = count, pct
    for mm in re.finditer(r'إجمالي مباريات الفريق</span>(.{0,400}?)<b>(\d+)</b>', h, re.S):
        ids = re.findall(r'class="tab-content-item\s*(\d+)', h[:mm.start()])
        lg = ids[-1] if ids else ''
        split.setdefault(lg, {})['teamMatches'] = mm.group(2)

    pens = {}
    for mm in re.finditer(r'penalties-info(.*?)(?:</div>\s*</div>\s*</div>|$)', h, re.S):
        blk = mm.group(1)
        sc = re.search(r'<i>(\d+)</i>\s*ضربة جزاء ناجحة', blk)
        ms = re.search(r'<i>(\d+)</i>\s*ضربة جزاء ضائعة', blk)
        if sc or ms:
            lg = re.search(r'league="(\d+)"', h[max(0, mm.start() - 4000):mm.start()][::-1][:4000][::-1])
            ids = re.findall(r'league="(\d+)"', h[max(0, mm.start() - 4000):mm.start()])
            key = ids[-1] if ids else ''
            pens.setdefault(key, {})['scored'] = sc.group(1) if sc else '0'
            pens.setdefault(key, {})['missed'] = ms.group(1) if ms else '0'
    comps = []
    for t in tabs:
        d = per.get(t['id']) or {}
        row = {'name': t['name'], 'crest': t['crest'], 'stats': d}
        if pens.get(t['id']):
            row['pens'] = pens[t['id']]
        if split.get(t['id']):
            row['split'] = split[t['id']]
        if d or row.get('pens'):
            comps.append(row)
    if comps:
        o['comps'] = comps
        tot = {}
        for c in comps:
            for k, v in (c.get('stats') or {}).items():
                if v.isdigit():
                    tot[k] = str(int(tot.get(k, '0')) + int(v))
        o['totals'] = tot

    # clubs he has played for, from the transfer history
    clubs = []
    for mm in re.finditer(r'class="club(?: b)?">(.*?)</a>', h, re.S):
        nm = re.search(r'<span>([^<]*)</span>', mm.group(1))
        if nm:
            c = clean(nm.group(1))
            if c and c not in clubs:
                clubs.append(c)
    if clubs:
        o['clubs'] = clubs[:12]

    o['link'] = 'https://www.ysscores.com/ar/player/%s/x' % pid
    o['fetched'] = datetime.datetime.now(CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00')
    return o if o.get('name') else None


def extra_lineup_players(lu):
    """Players the source names in a lineup file outside the XI/bench groups: the substitutes
    it brought on and the players on its injury list. Both are shown in the app and tapped."""
    out = []
    subs = lu.get('substitutions') or {}
    for team in subs.values():
        rows = (team or {}).get('sub') or []
        items = rows.items() if isinstance(rows, dict) else enumerate(rows or [])
        for _, row in items:
            pl = (row or {}).get('player') or {}
            if pl.get('row_id'):
                out.append(pl)
    inj = lu.get('lineup_injureds') or {}
    for team in inj.values():
        items = team.items() if isinstance(team, dict) else enumerate(team or [])
        for _, row in items:
            pl = (row or {}).get('player') or {}
            if pl.get('row_id'):
                out.append(pl)
    return out


def extra_lineup_ids(lu):
    return [str(pl['row_id']) for pl in extra_lineup_players(lu)]


def build_players(limit=120):
    """One small file per player, from the ids already in the stored lineups."""
    os.makedirs(PLAYERS_DIR, exist_ok=True)
    have = {}
    for fn in os.listdir(PLAYERS_DIR):
        if fn.endswith('.json'):
            have[fn[:-5]] = os.path.getmtime(os.path.join(PLAYERS_DIR, fn))
    want = {}
    d = os.path.join(DATA, 'lineups')
    if os.path.isdir(d):
        for fn in sorted(os.listdir(d)):
            if not fn.endswith('.json'):
                continue
            try:
                lu = json.load(open(os.path.join(d, fn), encoding='utf-8'))
            except Exception:
                continue
            for tid, team in (lu.get('lineup') or {}).items():
                if not isinstance(team, dict):
                    continue
                for g in ('G', 'D', 'M', 'F', 'S'):
                    grp = team.get(g) or {}
                    items = list(grp.items()) if isinstance(grp, dict) else list(enumerate(grp or []))
                    for _, row in items:
                        pl = (row or {}).get('player') or {}
                        pid = pl.get('row_id')
                        if pid:
                            want[str(pid)] = 1
            # a player the source only names as a substitute or on the injury list still needs
            # a page: those names are tappable too
            for pid in extra_lineup_ids(lu):
                want[pid] = 1
    # Baseline for every player the app can reach, built only from data we already hold, so a
    # player page always opens; the source page then fills the season numbers in over time.
    base = {}
    if os.path.isdir(d):
        for fn in sorted(os.listdir(d)):
            if not fn.endswith('.json'):
                continue
            try:
                lu = json.load(open(os.path.join(d, fn), encoding='utf-8'))
            except Exception:
                continue
            for tid, team in (lu.get('lineup') or {}).items():
                if not isinstance(team, dict):
                    continue
                for g in ('G', 'D', 'M', 'F', 'S'):
                    grp = team.get(g) or {}
                    items = list(grp.items()) if isinstance(grp, dict) else list(enumerate(grp or []))
                    for _, row in items:
                        pl = (row or {}).get('player') or {}
                        pid = pl.get('row_id')
                        if not pid or not pl.get('title'):
                            continue
                        base[str(pid)] = {'id': str(pid), 'name': pl.get('title') or '',
                                          'num': str(pl.get('player_number') or ''),
                                          'position': pl.get('position') or '',
                                          'img': pl.get('image') or '',
                                          'team': (pl.get('team') or {}).get('title') or '',
                                          'link': pl.get('link') or ''}
            for pl in extra_lineup_players(lu):
                pid = str(pl.get('row_id') or '')
                if not pid or not pl.get('title'):
                    continue
                base.setdefault(pid, {'id': pid, 'name': pl.get('title') or '',
                                      'num': str(pl.get('player_number') or ''),
                                      'position': pl.get('position') or '',
                                      'img': pl.get('image') or '',
                                      'team': (pl.get('team') or {}).get('title') or '',
                                      'link': pl.get('link') or ''})
    for pid, rec in base.items():
        path = os.path.join(PLAYERS_DIR, '%s.json' % pid)
        if os.path.exists(path):
            try:
                cur = json.load(open(path, encoding='utf-8'))
            except Exception:
                cur = {}
            changed = False
            for k, v in rec.items():
                if v and not cur.get(k):
                    cur[k] = v
                    changed = True
            if changed:
                json.dump(cur, open(path, 'w'), ensure_ascii=False, indent=0)
        else:
            json.dump(rec, open(path, 'w'), ensure_ascii=False, indent=0)
    print('player pages on disk', len([f for f in os.listdir(PLAYERS_DIR) if f.endswith('.json')]))
    todo = []
    for pid in base:
        path = os.path.join(PLAYERS_DIR, '%s.json' % pid)
        try:
            cur = json.load(open(path, encoding='utf-8'))
        except Exception:
            cur = {}
        cs = cur.get('comps') or []
        if cur.get('dob') and cs and isinstance(cs[0], dict) and 'stats' in cs[0]:
            continue
        todo.append(pid)
    todo = todo[:limit]
    got = 0
    if todo:
        with ThreadPoolExecutor(max_workers=10) as ex:
            for pid, prof in zip(todo, ex.map(player_profile, todo)):
                if prof:
                    json.dump(prof, open(os.path.join(PLAYERS_DIR, '%s.json' % pid), 'w'),
                              ensure_ascii=False, indent=0)
                    got += 1
    print('players stored %d (new %d)' % (len(have) + got, got))


def main():
    os.makedirs(DATA, exist_ok=True)
    fixtures = []
    for key in COMPS:
        got = championship(key)
        print(key, len(got))
        fixtures += got
    by_id = {}
    for f in fixtures:
        cur = by_id.get(f['id'])
        if cur is None:
            by_id[f['id']] = f
            continue
        for k in ('hs', 'as', 'status', 'round'):
            if not cur.get(k) and f.get(k):
                cur[k] = f[k]
    fixtures = list(by_id.values())

    # The English Premier League is scraped by scripts/build_epl.py into its own file. Its
    # fixtures join the main list here so they appear on the matches screen as their own
    # group, under their own header and badge, after the Egyptian competitions.
    try:
        epl = json.load(open(os.path.join(DATA, 'comps', 'epl.json'), encoding='utf-8'))
    except Exception as e:
        epl = {}
        print('epl file skipped:', e)
    # The English file also carries English clubs' Champions League nights; those are the
    # Champions League, not the Premier League, so they get their own competition key.
    EN_CLUB_NAMES = ['مانشستر يونايتد', 'مانشستر سيتي', 'ليفربول', 'أرسنال', 'تشيلسي', 'توتنهام',
                     'نيوكاسل يونايتد', 'نوتينغهام فورست', 'نوتينغهام فوريست', 'أستون فيلا', 'برايتون',
                     'بورنموث', 'إيبسويتش', 'ليستر سيتي', 'ليدز يونايتد', 'سندرلاند', 'كوفنتري',
                     'برينتفورد', 'فولهام', 'إيفرتون', 'كريستال بالاس', 'وولفرهامبتون', 'وست هام',
                     'بيرنلي', 'شيفيلد يونايتد', 'هال سيتي', 'ميدلزبره', 'بريستول', 'برادفورد سيتي',
                     'مانسفيلد تاون', 'فليتوود تاون', 'إكستر سيتي', 'بارو', 'بلاكبيرن روفرز',
                     'نوريتش', 'سوانزي', 'كارديف', 'ستوك', 'ساوثهامبتون', 'ويست بروميتش']

    def _nk(x):
        x = (x or '')
        for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
            x = x.replace(a, b)
        return set(t for t in x.split() if len(t) > 1)

    _EN = [_nk(n) for n in EN_CLUB_NAMES]

    def _is_en(nm):
        t = _nk(nm)
        if not t:
            return False
        return any(t & e for e in _EN)

    # a pair that is not two English clubs is a European tie the source lists on the English
    # page; its own match page says which competition it belongs to, and that is the label it
    # carries. An unreadable page falls back to the Champions League as before.
    EU_COMP = {'دوري أبطال أوروبا': 'cl', 'الدوري الأوروبي': 'uel',
               'دوري المؤتمر الأوروبي': 'uecl', 'دوري الكونفرنس': 'uecl'}
    for m in (epl.get('upcoming') or []):
        if _is_en(m.get('home')) and _is_en(m.get('away')):
            _comp = 'epl'
        else:
            _det = details(str(m.get('id') or '')) or {}
            _comp = EU_COMP.get(str(_det.get('competition') or '').strip(), 'cl')
        fixtures.append({'id': m.get('id'), 'comp': _comp, 'round': m.get('round') or '',
                         'date': m.get('date') or '', 'time': m.get('time') or '',
                         'home': m.get('home') or '', 'away': m.get('away') or '',
                         'hi': m.get('hi') or '', 'ai': m.get('ai') or '',
                         'venue': m.get('venue') or '', 'channel': '', 'commentator': '',
                         'referee': '', 'comp_known': True, 'status': '', 'hs': '', 'as': ''})
    # Serie A and La Liga carry their own files, like the English one; their fixtures belong on
    # the matches screen too, not only inside their competition page.
    for _k in ('seriea', 'laliga'):
        try:
            _c = json.load(open(os.path.join(DATA, 'comps', _k + '.json'), encoding='utf-8'))
        except Exception:
            continue
        _n = 0
        for _m in (_c.get('upcoming') or []):
            if any(f['id'] == str(_m.get('id')) for f in fixtures):
                continue
            fixtures.append({'id': str(_m.get('id')), 'comp': _k, 'round': _m.get('round') or '',
                             'date': _m.get('date') or '', 'time': _m.get('time') or '',
                             'home': _m.get('home') or '', 'away': _m.get('away') or '',
                             'hi': _m.get('hi') or '', 'ai': _m.get('ai') or '',
                             'venue': _m.get('venue') or '', 'channel': '', 'commentator': '',
                             'referee': '', 'comp_known': True, 'status': '', 'hs': '', 'as': ''})
            _n += 1
        print('+%d %s fixtures from its own file' % (_n, _k))

    print('fixtures', len(fixtures), 'across', len(COMPS) + (1 if epl else 0), 'competitions')

    # A competition whose page came back empty keeps what we already published for it,
    # so a throttled source can never drop a whole competition from the app.
    have = set(f['comp'] for f in fixtures)
    missing = [k for k in COMPS if k not in have]
    if missing:
        prev = {'up': [], 'res': []}
        for name, bucket in (('matches.json', 'up'), ('results.json', 'res')):
            try:
                prev[bucket] = json.load(open(os.path.join(DATA, name), encoding='utf-8')).get('matches') or []
            except Exception:
                prev[bucket] = []
        for key in missing:
            added = 0
            for m in prev['up']:
                if m.get('comp') != key:
                    continue
                fixtures.append({'id': str(m.get('id')), 'home': m.get('home', ''), 'away': m.get('away', ''),
                                 'hi': m.get('hi', ''), 'ai': m.get('ai', ''), 'hs': '', 'as': '',
                                 'status': '1' if m.get('live') else '0', 'date': m.get('date', ''),
                                 'round': m.get('round', ''), 'comp': key})
                added += 1
            for m in prev['res']:
                if m.get('comp') != key:
                    continue
                sc = (m.get('score') or '').split(' - ')
                fixtures.append({'id': str(m.get('id')), 'home': m.get('home', ''), 'away': m.get('away', ''),
                                 'hi': m.get('hi', ''), 'ai': m.get('ai', ''),
                                 'hs': sc[0] if len(sc) == 2 else '', 'as': sc[1] if len(sc) == 2 else '',
                                 'status': '4', 'date': m.get('date', ''), 'round': m.get('round', ''),
                                 'comp': key})
                added += 1
            print('kept %d previous %s fixtures (the source returned none)' % (added, key))

    det = {}
    prev_path = os.path.join(DATA, 'details.json')
    if os.path.exists(prev_path):
        try:
            det = json.load(open(prev_path)).get('matches', {}) or {}
        except Exception:
            det = {}
    today = datetime.datetime.now(CAIRO).date()
    # Every fixture gets a match page once: that is where the kickoff time, stadium, channel,
    # commentator and referee live. A page already stored is only re-read when the match is
    # near or it is still missing something the source may have published since.
    ranked = []
    for f in fixtures:
        old = det.get(f['id']) or {}
        try:
            d0 = datetime.date.fromisoformat(f['date'])
        except Exception:
            d0 = today
        days = abs((d0 - today).days)
        need = 0
        if not old:
            need = 3
        elif f['status'] == '4' and not old.get('events'):
            need = 3
        elif days <= 3:
            need = 3
        elif not (old.get('t') and old.get('v')) and days <= 45:
            need = 2
        elif not old.get('stats') and days <= 45:
            need = 2
        elif not old.get('t') and days <= 45:
            need = 1
        if need:
            ranked.append((need, 0 if f.get('comp_known') else 1, d0, f['id']))
    ranked.sort(key=lambda x: (-x[0], x[1], x[2]))
    ids = [x[3] for x in ranked[:140]]
    if len(ranked) > len(ids):
        print('match pages deferred to the next run:', len(ranked) - len(ids))
    print('match pages to read', len(ids))
    with ThreadPoolExecutor(max_workers=8) as ex:
        for mid, d in zip(ids, ex.map(details, ids)):
            if d:
                det[mid] = d
    print('details', len(det))
    up, res = [], []
    unconfirmed = 0
    for f in fixtures:
        d = det.get(f['id'], {})
        comp = COMP_NAMES.get(d.get('competition', ''))
        if not comp:
            comp = COMP_BY_ID.get(f.get('comp_id') or '')
        if not comp:
            comp = f['comp'] if f.get('comp_known') else None
        if not comp:
            unconfirmed += 1
            continue
        rec = {'id': f['id'], 'comp': comp,
               'round': f['round'] or d.get('round', ''),
               'date': f['date'], 'time': d.get('t', ''), 'home': f['home'], 'away': f['away'],
               'hi': f['hi'], 'ai': f['ai'], 'venue': d.get('v', ''), 'channel': d.get('c', ''),
               'commentator': d.get('m', ''), 'referee': d.get('r', '')}
        if not rec['time'] and d:
            rec['tba'] = True
        if f.get('status') == '4':
            rec['score'] = ('%s - %s' % (f.get('hs', ''), f.get('as', ''))).strip(' -') or d.get('score', '')
            res.append(rec)
        elif f['status'] == '0':
            up.append(rec)
        else:
            # 1/2/3 are in play: keep it in the fixture list, flagged live, so the app can
            # open it and the live feed can take over
            rec['score'] = ('%s - %s' % (f.get('hs', ''), f.get('as', ''))).strip(' -') or d.get('score', '')
            rec['live'] = True
            up.append(rec)
    def keep(name, payload):
        path = os.path.join(DATA, name)
        if not payload.get('matches') and os.path.exists(path):
            try:
                if json.load(open(path)).get('matches'):
                    print('keeping previous', name)
                    return
            except Exception:
                pass
        json.dump(payload, open(path, 'w'), ensure_ascii=False, indent=0)

    if unconfirmed:
        print('fixtures left out until their competition is confirmed:', unconfirmed)
    up.sort(key=lambda r: (r['date'], r['time'] or '99:99'))
    res.sort(key=lambda r: r['date'], reverse=True)
    stamp = datetime.datetime.now(CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00')
    keep('matches.json', {'updated': stamp, 'matches': up})
    keep('results.json', {'updated': stamp, 'matches': res})
    keep('details.json', {'updated': stamp, 'matches': det})
    crests = crest_store()
    st = {'updated': stamp, 'league': league_table(crests), 'acl': group_tables('acl', crests),
          'conf': group_tables('conf', crests), 'crests': crests}
    crest_save(crests)
    nw = news()
    npath = os.path.join(DATA, 'news.json')
    if nw or not os.path.exists(npath):
        json.dump({'updated': stamp, 'items': nw}, open(npath, 'w'), ensure_ascii=False, indent=0)
    else:
        print('keeping previous news.json')
    sc = {'updated': stamp, 'lge': scorers('lge'), 'acl': scorers('acl'), 'conf': scorers('conf')}
    scp = os.path.join(DATA, 'scorers.json')
    if sc['lge'] or sc['acl'] or not os.path.exists(scp):
        json.dump(sc, open(scp, 'w'), ensure_ascii=False, indent=0)
    else:
        print('keeping previous scorers.json')
    sp = os.path.join(DATA, 'standings.json')
    if st['league'] or st['acl'] or st['conf'] or not os.path.exists(sp):
        json.dump(st, open(sp, 'w'), ensure_ascii=False, indent=0)
    else:
        print('keeping previous standings.json')
    try:
        # the lineup files are filled by scripts/build_lineups.py, after the merge, so every
        # competition the app carries is in the fixture list by the time it runs
        build_lastxi()
        build_players()
    except Exception as e:
        print('lineups skipped:', e)
    print('upcoming', len(up), 'results', len(res), 'league rows', len(st['league']),
          'acl groups', len(st['acl']), 'conf groups', len(st['conf']))

if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'news':
        sys.exit(news_only())
    main()
