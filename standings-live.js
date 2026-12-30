/* ZSC live league table + top scorers.
   Source: ysscores.com (يلا شووت) league page, server-rendered, read through r.jina.ai.
   One request returns BOTH tables. */
(function (global) {
  'use strict';

  var LEAGUE_PAGE = 'https://www.ysscores.com/ar/championship/58553/Egyptian-League-goals';
  var JINA = 'https://r.jina.ai/';

  function text(el) { return el ? el.textContent.replace(/\s+/g, ' ').trim() : ''; }
  function int(s) { var m = String(s).match(/-?\d+/); return m ? parseInt(m[0], 10) : null; }

  // "8 : 15" on ysscores = against : for  (Zamalek: 15 scored, 8 conceded, gd +7)
  // Beware: the diff column can be negative ("-1"); keep the minus sign.
  function goalPair(s) {
    var parts = String(s).split(':');
    if (parts.length < 2) return [null, null];
    return [int(parts[0]), int(parts[1])];
  }

  function parseRows(scope) {
    var rows = scope.querySelectorAll('.rank-row');
    var out = [];
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i];
      if (r.className.indexOf('header') > -1) continue;
      var team = text(r.querySelector('.rank-col.name .info'));
      if (!team) continue;
      var g = goalPair(text(r.querySelector('.rank-col.goals')));
      var im = r.querySelector('.rank-col.name img');
      out.push({
        rank: int(text(r.querySelector('.rank-col.number'))),
        img: im ? (im.getAttribute('src') || '') : '',
        team: team,
        p: int(text(r.querySelector('.rank-col.played'))),
        w: int(text(r.querySelector('.rank-col.win'))),
        d: int(text(r.querySelector('.rank-col.equal'))),
        l: int(text(r.querySelector('.rank-col.lose'))),
        gf: g[1],
        ga: g[0],
        gd: int(text(r.querySelector('.rank-col.diff'))),
        pts: int(text(r.querySelector('.rank-col.points')))
      });
    }
    return out;
  }

  function parseStandings(doc) {
    var scope = doc.querySelector('#standing_rank0') || doc.querySelector('#main_table');
    return scope ? parseRows(scope) : [];
  }

  /* every group table of a cup competition: .groups-item A ... .groups-item D */
  function parseGroups(doc) {
    /* the page repeats the group blocks (all / home / away variants): keep the first set only */
    var scope = doc.querySelector('#main_table_g') || doc;
    var blocks = scope.querySelectorAll('.groups-item');
    if (!blocks.length) blocks = doc.querySelectorAll('.groups-item');
    var out = [];
    for (var i = 0; i < blocks.length; i++) {
      var b = blocks[i];
      var m = /groups-item\s+([A-Z])/.exec(b.className || '');
      var tbl = b.querySelector('.ranking-table');
      if (!tbl) continue;
      var rows = parseRows(tbl);
      var letter = m ? m[1] : String(i + 1);
      var dup = false;
      for (var j = 0; j < out.length; j++) { if (out[j].group === letter) { dup = true; break; } }
      if (rows.length && !dup) out.push({ group: letter, rows: rows });
    }
    return out;
  }

  function parseScorers(doc) {
    var rows = doc.querySelectorAll('#goals_rank_player_champ .rank-row');
    var out = [];
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i];
      var nameEl = r.querySelector('.rank-col.name .text span');
      if (!nameEl) continue;
      var pim = r.querySelector('.rank-col.name img');
      out.push({
        rank: int(text(r.querySelector('.rank-col.number'))),
        img: pim ? (pim.getAttribute('src') || '') : '',
        player: text(nameEl),
        club: text(r.querySelector('.rank-col.name .text p')),
        goals: int(text(r.querySelector('.rank-col.white')))
      });
    }
    return out;
  }

  function parse(html) {
    var doc = new DOMParser().parseFromString(html, 'text/html');
    var standings = parseStandings(doc);
    var scorers = parseScorers(doc);
    if (!standings.length) throw new Error('standings parse returned 0 rows');
    return { standings: standings, scorers: scorers };
  }

  function fetchLive() {
    return fetch(JINA + LEAGUE_PAGE, {
      headers: { 'X-Return-Format': 'html', 'X-No-Cache': 'true' },
      cache: 'no-store'
    }).then(function (r) {
      if (!r.ok) throw new Error('r.jina.ai HTTP ' + r.status);
      return r.text();
    }).then(parse);
  }

  var COMPS = {
    acl: { id: '77783', slug: 'CAF-Champions-League', name: 'دوري أبطال أفريقيا' },
    conf: { id: '76684', slug: 'CAF-Confederation-Cup', name: 'كأس الكونفدرالية' }
  };
  var HDR = { 'X-Return-Format': 'html', 'X-No-Cache': 'true' };

  /* one cup competition: every group table plus its top scorers */
  function fetchComp(key) {
    var c = COMPS[key];
    if (!c) return Promise.reject(new Error('unknown competition'));
    var base = 'https://www.ysscores.com/ar/championship/' + c.id + '/' + c.slug;
    return Promise.all([
      fetch(JINA + base + '-rank', { headers: HDR, cache: 'no-store' }).then(function (r) {
        if (!r.ok) throw new Error('HTTP ' + r.status);
        return r.text();
      }),
      fetch(JINA + base + '-goals', { headers: HDR, cache: 'no-store' }).then(function (r) {
        return r.ok ? r.text() : '';
      }).catch(function () { return ''; })
    ]).then(function (res) {
      var doc = new DOMParser().parseFromString(res[0], 'text/html');
      var groups = parseGroups(doc);
      var scorers = [];
      if (res[1]) {
        try { scorers = parseScorers(new DOMParser().parseFromString(res[1], 'text/html')); } catch (e) { scorers = []; }
      }
      return { name: c.name, groups: groups, scorers: scorers };
    });
  }

  global.ZSCLeague = { fetchLive: fetchLive, fetchComp: fetchComp, COMPS: COMPS, parse: parse, SOURCE: LEAGUE_PAGE };
})(typeof window !== 'undefined' ? window : globalThis);
