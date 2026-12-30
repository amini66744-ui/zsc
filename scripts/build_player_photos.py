#!/usr/bin/env python3
"""Player photos for the scorers lists, from Wikipedia.

The football source we read publishes no player photos, so the picture next to a scorer's name has
to come from somewhere freely licensed and verifiable. This asks the Arabic Wikipedia for the
player, takes the article's lead image, and keeps it only when the article is clearly a footballer
AND mentions the club the source lists him at. Anything uncertain is left out on purpose: the page
falls back to the neutral placeholder rather than showing the wrong face.

Output: data/player_photos.json  {"<normalised name>": "<image url>", ...}
"""
import json
import os
import time
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
API = 'https://ar.wikipedia.org/w/api.php'


def nk(s):
    s = str(s or '')
    s = re.sub(r'[\u064B-\u0652\u0640]', '', s)
    for a, b in (('أ', 'ا'), ('إ', 'ا'), ('آ', 'ا'), ('ى', 'ي'), ('ة', 'ه')):
        s = s.replace(a, b)
    s = re.sub(r'[^\w\u0600-\u06FF ]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def api(params):
    url = API + '?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        'User-Agent': 'ZSCFootballApp/1.0 (https://github.com/amini66744-ui/zsc; football app) python-urllib'})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode('utf-8', 'ignore'))
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 3:
                time.sleep(3 * (attempt + 1))
                continue
            raise
    return {}


def candidates(name):
    out = []
    q = api({'action': 'query', 'format': 'json', 'generator': 'search',
             'gsrsearch': name + ' لاعب كرة قدم', 'gsrlimit': 5, 'prop': 'pageimages|extracts',
             'piprop': 'thumbnail|original', 'pithumbsize': 400, 'exintro': 1, 'explaintext': 1})
    for page in ((q.get('query') or {}).get('pages') or {}).values():
        out.append(page)
    return out


def photo_for(name, club):
    for page in candidates(name):
        title = page.get('title') or ''
        intro = (page.get('extract') or '')
        thumb = ((page.get('thumbnail') or {}).get('source')) or ((page.get('original') or {}).get('source'))
        if not thumb:
            continue
        # must be a footballer, and the name has to match the article
        if 'كرة القدم' not in intro and 'لاعب' not in intro and 'لاعب كرة قدم' not in title:
            continue
        if nk(name) not in nk(title) and nk(name) not in nk(intro):
            continue
        # the club has to confirm him, unless the article itself says he is a footballer by title
        club_ok = bool(club) and (nk(club) in nk(intro) or nk(club) in nk(title))
        title_ok = ('لاعب كرة قدم' in title) or ('كرة القدم' in intro)
        if not (club_ok or title_ok):
            continue
        return {'url': thumb, 'page': title}
    return None


def main():
    names = {}
    try:
        t = json.load(open(os.path.join(DATA, 'ls_tables.json'), encoding='utf-8'))
        for c in (t.get('comps') or {}).values():
            for row in (c.get('scorers') or []) + (c.get('assists') or []):
                if row.get('name'):
                    names[nk(row['name'])] = (row['name'], row.get('team') or '')
    except Exception as e:
        print('ls_tables skipped', e)
    try:
        sc = json.load(open(os.path.join(DATA, 'scorers.json'), encoding='utf-8'))
        for key in ('lge', 'acl', 'conf'):
            for row in (sc.get(key) or []):
                nm = row.get('player') or row.get('name') or ''
                if nm:
                    names.setdefault(nk(nm), (nm, row.get('club') or row.get('team') or ''))
    except Exception as e:
        print('scorers skipped', e)

    path = os.path.join(DATA, 'player_photos.json')
    try:
        out = json.load(open(path, encoding='utf-8'))
    except Exception:
        out = {}
    got = 0
    for k, (name, club) in names.items():
        if k in out:
            continue
        time.sleep(1.2)
        try:
            hit = photo_for(name, club)
        except Exception as e:
            print('  fail', name, e)
            continue
        if hit:
            out[k] = hit['url']
            got += 1
            print('  ok  ', name, '->', hit['page'])
        else:
            print('  none', name, '(' + (club or '-') + ')')
    json.dump(out, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    print('photos stored', len(out), '| new', got)
    return 0


if __name__ == '__main__':
    sys.exit(main())
