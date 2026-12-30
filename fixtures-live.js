/* ZSC: every upcoming Egyptian League fixture, any team.
   Source: ysscores.com league page (server-rendered), read through r.jina.ai. */
(function (global) {
  'use strict';

  var LEAGUE = 'https://www.ysscores.com/ar/championship/58553/Egyptian-League';
  var JINA = 'https://r.jina.ai/';
  /* championship page ids on ysscores: the four competitions the matches screen filters by */
  var CHAMPS = { lge: '58553', acl: '77783', conf: '76684', cup: '58881', lc: '560100' };
  function champUrl(champ) { return 'https://www.ysscores.com/ar/championship/' + (CHAMPS[champ] || CHAMPS.lge) + '/x'; }

  function txt(el) { return el ? el.textContent.replace(/\s+/g, ' ').trim() : ''; }
  function parse(html) { return new DOMParser().parseFromString(html, 'text/html'); }

  function rows(doc) {
    var box = doc.getElementById('coming_match_load') || doc;
    var out = [], date = '', round = '';
    var all = box.querySelectorAll('*');
    for (var i = 0; i < all.length; i++) {
      var el = all[i], cls = el.className || '';
      if (typeof cls === 'string' && /matches-week-title/.test(cls)) {
        date = txt(el.querySelector('.date'));
        round = txt(el.querySelector('.champ-title b') || el.querySelector('b'));
        continue;
      }
      if (el.tagName !== 'A' || !el.getAttribute('match_id')) continue;
      var st = el.hasAttribute('data-status') ? parseInt(el.getAttribute('data-status'), 10) : 0;
      if (st !== 0) continue;
      /* the row's .match-date time does not match the real kickoff (checked against the
         match page's #match_datetime: 10:00 ص listed vs 17:00 Cairo actual), so it is not published. */
      out.push({
        id: el.getAttribute('match_id'),
        home: el.getAttribute('home_name') || '',
        away: el.getAttribute('away_name') || '',
        hi: el.getAttribute('home_image') || '',
        ai: el.getAttribute('away_image') || '',
        hlink: el.getAttribute('home_link') || '',
        alink: el.getAttribute('away_link') || '',
        date: date, round: round
      });
    }
    return out;
  }

  function group(list) {
    var out = [], seen = {};
    for (var i = 0; i < list.length; i++) {
      var x = list[i], key = (x.date || '') + '|' + (x.round || '');
      if (!seen[key]) { seen[key] = { date: x.date, round: x.round, items: [] }; out.push(seen[key]); }
      seen[key].items.push(x);
    }
    return out;
  }

  /* finished matches: same championship page, rows with data-status=4 and a score */
  function results(doc) {
    var out = [], date = '', round = '';
    var all = doc.querySelectorAll('*');
    for (var i = 0; i < all.length; i++) {
      var el = all[i], cls = el.className || '';
      if (typeof cls === 'string' && /matches-week-title/.test(cls)) {
        date = txt(el.querySelector('.date'));
        round = txt(el.querySelector('.champ-title b') || el.querySelector('b'));
        continue;
      }
      if (el.tagName !== 'A' || !el.getAttribute('match_id')) continue;
      var st = el.hasAttribute('data-status') ? parseInt(el.getAttribute('data-status'), 10) : 0;
      if (st !== 4) continue;
      var a = el.querySelector('.first-team-result'), b = el.querySelector('.second-team-result');
      var sc = [a ? txt(a) : '', b ? txt(b) : ''];
      out.push({
        id: el.getAttribute('match_id'),
        home: el.getAttribute('home_name') || '',
        away: el.getAttribute('away_name') || '',
        hi: el.getAttribute('home_image') || '',
        ai: el.getAttribute('away_image') || '',
        hs: sc[0], as: sc[1],
        hw: a ? /winner/.test(a.className) : false,
        aw: b ? /winner/.test(b.className) : false,
        date: date, round: round
      });
    }
    return out;
  }

  /* the reader in front of the source drops a request now and then; one quiet retry
     keeps a whole competition from coming back empty */
  function getHtml(url, tries) {
    tries = tries || 2;
    return fetch(url, { headers: { 'X-Return-Format': 'html', 'X-No-Cache': 'true' }, cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
      .catch(function (e) {
        if (tries <= 1) throw e;
        return new Promise(function (res) { setTimeout(res, 1200); }).then(function () { return getHtml(url, tries - 1); });
      });
  }

  function fetchResults(champ) {
    return getHtml(JINA + champUrl(champ))
      .then(function (t) { return group(results(parse(t))); });
  }

  function fetchLive(champ) {
    return getHtml(JINA + champUrl(champ))
      .then(function (t) { return group(rows(parse(t))); });
  }

  /* Kickoff time: the league row's own time field renders in US Eastern time (+7h off Cairo),
     so each fixture's time comes from its match page (#match_datetime, GMT) converted to Cairo.
     Cached for 6 hours so the tab stays fast; a fixture whose fetch fails keeps no time. */
  var TTL = 6 * 3600 * 1000;

  function cacheSet(id, t) { try { localStorage.setItem('zsc_mt3_' + id, JSON.stringify({ t: t, at: Date.now() })); } catch (e) {} }

  function fetchTime(id) {
    return getHtml(JINA + 'https://www.ysscores.com/ar/match/' + id + '/x')
      .then(function (t) {
        var doc = parse(t), el = doc.querySelector('[id^="match_datetime"]');
        var out = { t: '', v: '', c: '', r: '', m: '' };
        if (el && el.value) {
          var d = new Date(String(el.value).trim());
          if (!isNaN(d.getTime())) {
            /* Western 24h digits: Arabic-Indic digits render badly inside the small time chip */
            var hm = d.toLocaleTimeString('en-GB', { timeZone: 'Africa/Cairo', hour: '2-digit', minute: '2-digit', hour12: false });
            out.t = String(hm).replace(/^24:/, '00:');
          }
        }
        /* the same page carries the venue, the channel and the referee */
        var items = doc.querySelectorAll('.match-info-item');
        for (var i = 0; i < items.length; i++) {
          var k = items[i].querySelector('.title'), v = items[i].querySelector('.content');
          var key = k ? k.textContent.replace(/\s+/g, ' ').trim() : '';
          var val = v ? v.textContent.replace(/\s+/g, ' ').trim() : '';
          if (!key || !val) continue;
          if (/ملعب/.test(key)) out.v = val;
          else if (/قناة|القناة/.test(key)) out.c = val;
          else if (/معلق|المعلق/.test(key)) out.m = val;
          else if (/حكم|الحكم/.test(key)) out.r = val;
        }
        return out;
      });
  }

  function applyInfo(x, o) {
    if (!x || !o) return;
    if (o.t) x.time = o.t;
    if (o.v) x.venue = o.v;
    if (o.c) x.channel = o.c;
    if (o.r) x.ref = o.r;
    if (o.m) x.commentator = o.m;
  }

  /* a cached entry with no channel, referee or commentator goes stale fast:
     those appear on the source only as kickoff gets closer */
  function cacheGet(id) {
    try {
      var s = localStorage.getItem('zsc_mt3_' + id);
      if (!s) return null;
      var o = JSON.parse(s);
      if (!o || !o.at) return null;
      var fresh = Date.now() - o.at <= TTL;
      var full = o.c || o.r || o.m;
      if (!fresh) return null;
      if (typeof o === 'object' && !full && Date.now() - o.at > 10 * 60 * 1000) return null;
      return o;
    } catch (e) { return null; }
  }

  function fillTimes(list, onOne) {
    var todo = [];
    list.forEach(function (g) {
      g.items.forEach(function (x) {
        if (x.time) return;
        var st = (global.ZSC_TIMES || {})[x.id];
        if (st && st.t) { applyInfo(x, st); return; }
        var c = cacheGet(x.id);
        if (c) {
          if (typeof c === 'string') { x.time = c; return; }
          if (c.t) { applyInfo(x, c); }
          return;
        }
        todo.push(x);
      });
    });
    if (onOne) onOne();
    /* three at a time: a day's kickoffs are ready in a couple of seconds */
    var i = 0, active = 0, MAX = 2;
    /* each request keeps its own fixture: a shared var here handed one fixture's
       kickoff and venue to whichever fixture the loop had reached last */
    function pump() {
      while (active < MAX && i < todo.length) {
        (function (x) {
          active++;
          fetchTime(x.id).then(function (t) {
            if (t && t.t) { applyInfo(x, t); cacheSet(x.id, t); x.notime = false; }
            else { x.notime = true; }   /* the source page has no kickoff yet */
          }).catch(function () {
            x.failed = (x.failed || 0) + 1;  /* transient: retried on the next pass */
          }).then(function () {
            active--;
            if (onOne) onOne();
            pump();
          });
        })(todo[i++]);
      }
    }
    pump();
  }

  global.ZSCFixtures = { CHAMPS: CHAMPS, fetchLive: fetchLive, fetchResults: fetchResults, fetchTime: fetchTime, cacheInfo: cacheSet, applyInfo: applyInfo, parse: parse, rows: rows, group: group, fillTimes: fillTimes, fetchTime: fetchTime };
})(window);
