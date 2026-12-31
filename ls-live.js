/* English league table + top scorers, read from livescore inside the page.
 *
 * The API host answers a browser CORS request with 403, so the read goes through the same text
 * proxy the scores already use. The stored data/ls_tables.json stays only as a fallback for a
 * failed read: nothing here depends on a file being rewritten by a job.
 *
 * The table is re-sorted on every read: points, then goal difference, then goals scored.
 */
window.ZSC_LS = (function () {
  var JINA = 'https://r.jina.ai/';
  var COMPS = {
    epl: {cid: '65', path: 'anjltra/premier-league', name: 'الدوري الإنجليزي الممتاز'},
    cl: {cid: '60', path: 'awrwba/champions-league', name: 'دوري أبطال أوروبا'},
    eg: {cid: '94', path: 'msr/premier-league', name: 'الدوري المصري الممتاز'}
  };
  var TABLE = 'https://prod-cdn-public-api.lsmedia1.com/v1/api/app/competition/%s/leagueTable?locale=ar';
  var STATS = 'https://www.livescore.com/ar/kurat-alqadam/%s/stats/';
  var CREST = 'https://storage.lsmedia1.com/images/team/high/';

  function get(url, fmt) {
    /* one read per URL per two minutes, and a failed read returns null so the caller keeps
       the table it already painted from data/ls_tables.json */
    if (window.ZSC_NET && ZSC_NET.get) {
      return ZSC_NET.get(url, {fmt: fmt || 'text', ttl: 120000, tries: 2, timeout: 9000})
        .then(function (t) { if (!t) throw new Error('no read'); return t; });
    }
    return fetch(JINA + url, {headers: {'X-Return-Format': fmt || 'text'}, cache: 'no-store'})
      .then(function (r) { if (!r.ok) throw new Error('http ' + r.status); return r.text(); });
  }

  function sortRows(rows) {
    rows.sort(function (a, b) {
      return (num(b.points) - num(a.points)) || (num(b.gd) - num(a.gd)) ||
             (num(b.gf) - num(a.gf)) || String(a.name || '').localeCompare(String(b.name || ''), 'ar');
    });
    for (var i = 0; i < rows.length; i++) rows[i].rank = i + 1;
    return rows;
  }

  /* the Arabic feed still prints two clubs in Latin, so every club name the page shows goes
     through one rule: a known Latin name becomes its Arabic name, and a Latin word hanging off
     an Arabic name is dropped. A name that is Latin and unknown is left alone. */
  var LATN = {'Sabah Masazir': 'صباح', 'Sabah FK': 'صباح', 'Sabah': 'صباح'};
  function arName(n) {
    var s = String(n == null ? '' : n).trim();
    if (LATN[s]) return LATN[s];
    var parts = s.split(/\s+/), keep = [], i;
    for (i = 0; i < parts.length; i++) {
      if (parts[i] && !/[A-Za-z]/.test(parts[i])) keep.push(parts[i]);
    }
    return keep.length ? keep.join(' ') : s;
  }

  function num(v) { var n = parseFloat(v); return isNaN(n) ? 0 : n; }

  function table(txt) {
    var d = JSON.parse(txt), rows = [], name = '';
    var stages = d.Stages || [];
    for (var s = 0; s < stages.length; s++) {
      var st = stages[s];
      name = name || st.Snm || '';
      var Ls = (st.LeagueTable || {}).L || [];
      for (var l = 0; l < Ls.length; l++) {
        var Tbs = (Ls[l].Tables || []);
        for (var t = 0; t < Tbs.length; t++) {
          if (String(Tbs[t].LTT) !== '1') continue;      /* the overall table, not the home/away splits */
          var team = Tbs[t].team || [];
          for (var k = 0; k < team.length; k++) {
            var r = team[k];
            rows.push({
              rank: r.rnk, tid: String(r.Tid || ''), name: arName(r.Tnm || r.NmEn || ''),
              played: r.pld, won: r.win, drawn: r.drw, lost: r.lst,
              gf: r.gf, ga: r.ga, gd: r.gd, points: r.pts,
              img: r.Img ? (CREST + r.Img) : ''
            });
          }
        }
      }
    }
    return {name: name, rows: sortRows(rows)};
  }

  function groups(html) {
    var m = /<script id="__NEXT_DATA__"[^>]*>([\s\S]*?)<\/script>/.exec(html);
    if (!m) return {};
    var d = JSON.parse(m[1]);
    var st = ((((d.props || {}).pageProps || {}).initialData) || {}).stats || [];
    var out = {};
    for (var i = 0; i < st.length; i++) {
      var g = st[i], list = (g.players || []).slice(0, 15).map(function (p) {
        return {
          rank: p.rank, name: p.name, id: p.id ? ('ls-' + p.id) : '', slug: p.slug || '',
          team: arName(p.teamName || ''), img: p.teamBadgeSlug ? (CREST + p.teamBadgeSlug) : '',
          stats: p.stats || {}
        };
      });
      out[g.id] = list;
    }
    return out;
  }

  function one(key) {
    var c = COMPS[key];
    return Promise.all([get(TABLE.replace('%s', c.cid), 'text'),
                        get(STATS.replace('%s', c.path), 'html')]).then(function (res) {
      var tb = table(res[0]), pl = groups(res[1]);
      if (!tb.rows.length) throw new Error('empty table ' + key);
      return {key: key, name: tb.name || c.name, cid: c.cid, table: tb.rows,
              scorers: pl.goals || [], assists: pl.assist || []};
    });
  }

  function load() {
    var keys = Object.keys(COMPS);
    return Promise.all(keys.map(function (k) {
      return one(k).catch(function () { return null; });
    })).then(function (res) {
      var comps = {}, any = false;
      res.forEach(function (r) {
        if (!r) return;
        any = true;
        comps[r.key] = {name: r.name, cid: r.cid, table: r.table,
                        scorers: r.scorers, assists: r.assists};
      });
      if (!any) throw new Error('no table');
      try { document.body.setAttribute('data-ls', 'live'); } catch (e) {}
      return {updated: new Date().toISOString(), live: true, comps: comps};
    });
  }

  return {load: load, sortRows: sortRows};
})();
