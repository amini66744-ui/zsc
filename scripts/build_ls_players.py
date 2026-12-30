#!/usr/bin/env python3
"""Player pages for the livescore players this app links to.

The public livescore API has no player endpoint, but the season-stats page carries the whole
player card inside its __NEXT_DATA__: name, team, position, birth date, height, shirt number,
country flag, the clubs he played for and his league numbers (matches, goals, assists).

This writes data/players/ls-<id>.json in the shape player.html already reads, so a tap on a
scorer or an assist leader opens a real page. Fields livescore does not publish are left out
on purpose: the page hides a missing row instead of printing a zero that means "no data".
"""
import datetime
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'data')
PLAYERS = os.path.join(DATA, 'players')
CAIRO = datetime.timezone(datetime.timedelta(hours=2))
PAGE = 'https://www.livescore.com/ar/season-stats/%s/%s/'
CREST = 'https://storage.lsmedia1.com/images/team/medium/'
FLAG = 'https://storage.lsmedia1.com/images/flag/'

# the leagueStat group livescore publishes, mapped onto the keys player.html draws as tiles
STAT_KEYS = {'مباريات': 'المشاركات', 'الأهداف': 'عدد الأهداف', 'مساعدات': 'تمريرات حاسمة'}

NOTE = ('البيانات من livescore: المركز والطول وتاريخ الميلاد ورقم القميص والدولة وفرق لعب لها، '
        'وأرقام الدوري (مباريات، أهداف، صناعة). المصدر مش ناشر للاعبين: القدم المفضلة، '
        'البطاقات، الدقائق، القيمة السوقية، ولا تفصيل البطولات التانية.')


def jina(url, timeout=45):
    r = subprocess.run(['curl', '-s', '-L', '-m', str(timeout), '-H', 'X-Return-Format: html',
                        'https://r.jina.ai/' + url], capture_output=True, text=True)
    return r.stdout or ''


def num(v):
    try:
        return int(float(v))
    except Exception:
        return None


def card_for(pid, slug, comp_name):
    html = jina(PAGE % (slug, pid))
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(1))
    except Exception:
        return None
    ipd = ((d.get('props') or {}).get('pageProps') or {}).get('initialPlayerData') or {}
    pl = ipd.get('player') or {}
    if not pl.get('fullName') and not pl.get('lastName'):
        return None

    out = {'id': 'ls-' + str(pid), 'name': pl.get('fullName') or pl.get('lastName') or '',
           'team': pl.get('teamName') or ''}
    if pl.get('shirtNumber'):
        out['num'] = str(pl['shirtNumber'])
    if pl.get('position'):
        out['position'] = pl['position']
    if pl.get('height'):
        out['height'] = str(pl['height']) + ' سم'
    bd = pl.get('birthDate')
    if bd:
        try:
            dt = datetime.datetime.fromtimestamp(int(bd), CAIRO)
            out['dob'] = dt.strftime('%Y-%m-%d')
            today = datetime.datetime.now(CAIRO)
            age = today.year - dt.year - (1 if (today.month, today.day) < (dt.month, dt.day) else 0)
            if 10 < age < 60:
                out['age'] = str(age) + ' سنة'
        except Exception:
            pass
    if pl.get('teamBadgeSlug'):
        out['crest'] = CREST + pl['teamBadgeSlug']
    if pl.get('countryFlagSlug'):
        out['flag'] = FLAG + pl['countryFlagSlug']

    clubs = []
    for t in (ipd.get('careerTeams') or []):
        nm = t.get('name') or ''
        if not nm:
            continue
        st, en = t.get('start'), t.get('end')
        if st and en:
            nm += ' (من %s لـ %s)' % (st, en)
        elif st:
            nm += ' (من %s لحد دلوقتي)' % st
        clubs.append(nm)
    if clubs:
        out['clubs'] = clubs

    stats = {}
    for g in (ipd.get('leagueStat') or []):
        for kv in (g.get('stats') or []):
            key = STAT_KEYS.get((kv.get('name') or '').strip())
            if key and kv.get('value') not in (None, ''):
                stats[key] = str(kv.get('value'))
    if stats:
        out['comps'] = [{'name': comp_name, 'stats': stats}]
        out['totals'] = dict(stats)

    out['sub'] = NOTE
    out['link'] = PAGE % (slug, pid)
    out['fetched'] = datetime.datetime.now(CAIRO).strftime('%Y-%m-%dT%H:%M:%S+02:00')
    return out


def main():
    tables = json.load(open(os.path.join(DATA, 'ls_tables.json'), encoding='utf-8'))
    os.makedirs(PLAYERS, exist_ok=True)
    todo, seen = [], set()
    for key, c in (tables.get('comps') or {}).items():
        for row in (c.get('scorers') or []) + (c.get('assists') or []):
            pid = str(row.get('id') or '')
            slug = row.get('slug') or ''
            if not pid.startswith('ls-') or not slug:
                continue
            raw = pid[3:]
            if raw in seen:
                continue
            seen.add(raw)
            todo.append((raw, slug, c.get('name') or key))
    print('players to build:', len(todo))
    made = kept = 0
    for raw, slug, comp in todo:
        path = os.path.join(PLAYERS, 'ls-%s.json' % raw)
        card = card_for(raw, slug, comp)
        if not card:
            kept += 1
            print('  skip', raw, slug, '(no data; old file kept)' if os.path.exists(path) else '(no data)')
            continue
        json.dump(card, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
        made += 1
        print('  ok  ', raw, card['name'], '|', card.get('position', '-'), '|',
              (card.get('totals') or {}))
    print('written', made, 'skipped', kept)
    return 0


if __name__ == '__main__':
    sys.exit(main())
