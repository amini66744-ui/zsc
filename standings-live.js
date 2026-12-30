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

  function parseStandings(doc) {
    var rows = doc.querySelectorAll('#standing_rank0 .rank-row');
    var out = [];
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i];
      if (r.className.indexOf('header') > -1) continue;
      var team = text(r.querySelector('.rank-col.name .info'));
      if (!team) continue;
      var g = goalPair(text(r.querySelector('.rank-col.goals')));
      out.push({
        rank: int(text(r.querySelector('.rank-col.number'))),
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

  function parseScorers(doc) {
    var rows = doc.querySelectorAll('#goals_rank_player_champ .rank-row');
    var out = [];
    for (var i = 0; i < rows.length; i++) {
      var r = rows[i];
      var nameEl = r.querySelector('.rank-col.name .text span');
      if (!nameEl) continue;
      out.push({
        rank: int(text(r.querySelector('.rank-col.number'))),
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

  global.ZSCLeague = { fetchLive: fetchLive, parse: parse, SOURCE: LEAGUE_PAGE };
})(typeof window !== 'undefined' ? window : globalThis);
