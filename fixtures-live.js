/* ZSC: every upcoming Egyptian League fixture, any team.
   Source: ysscores.com league page (server-rendered), read through r.jina.ai. */
(function (global) {
  'use strict';

  var LEAGUE = 'https://www.ysscores.com/ar/championship/58553/Egyptian-League';
  var JINA = 'https://r.jina.ai/';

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
      var md = el.querySelector('.match-date'), mer = el.querySelector('.mb-meridiem');
      var merTxt = txt(mer), time = txt(md);
      if (merTxt) time = time.replace(merTxt, '').trim();
      out.push({
        id: el.getAttribute('match_id'),
        home: el.getAttribute('home_name') || '',
        away: el.getAttribute('away_name') || '',
        hi: el.getAttribute('home_image') || '',
        ai: el.getAttribute('away_image') || '',
        hlink: el.getAttribute('home_link') || '',
        alink: el.getAttribute('away_link') || '',
        time: time, mer: merTxt, date: date, round: round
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

  function fetchLive() {
    return fetch(JINA + LEAGUE, { headers: { 'X-Return-Format': 'html', 'X-No-Cache': 'true' }, cache: 'no-store' })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
      .then(function (t) { return group(rows(parse(t))); });
  }

  global.ZSCFixtures = { fetchLive: fetchLive, parse: parse, rows: rows, group: group };
})(window);
