/* A player's season numbers, read from the source when his page is opened.

   The stored snapshot in data/players is what the page paints first, and it is what the page
   keeps if the source does not answer: nothing here can blank a page or leave it spinning.
   A read is cached for five minutes per player, in this browser, so flipping between players
   and coming back does not ask again, and two pages open at once share one request.

   Only the numbers the source publishes are returned. Nothing is computed or filled in. */
window.ZSCLS = (function () {
  var PROXY = 'https://r.jina.ai/';
  var TTL = 5 * 60 * 1000;          /* five minutes */
  var MEM = {}, INFLIGHT = {}, FAILS = 0, COOL = 0;

  function ck(id) { return 'zsc_pstat_' + id; }

  function cacheGet(id) {
    try {
      var o = JSON.parse(localStorage.getItem(ck(id)) || 'null');
      if (o && o.v && Date.now() - (o.at || 0) < TTL) return o.v;
    } catch (e) {}
    return null;
  }

  function cacheSet(id, v) {
    try { localStorage.setItem(ck(id), JSON.stringify({at: Date.now(), v: v})); } catch (e) {}
  }

  function clean(s) {
    return String(s == null ? '' : s).replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
  }

  /* the same blocks the server-side reader takes: the competition tabs, and the tiles the
     source prints under each of them */
  function parse(html) {
    var out = {comps: [], at: new Date().toISOString()};
    var tabs = [], m;
    var reTab = /class="tab-filter-item[^"]*"[^>]*data-target="(\d+)"[^>]*>([\s\S]*?)<\/a>/g;
    while ((m = reTab.exec(html))) {
      var crest = /<img src="([^"]+)"/.exec(m[2]);
      var nm = /<span>([^<]*)<\/span>/.exec(m[2]);
      tabs.push({id: m[1], name: nm ? clean(nm[1]) : '', crest: crest ? crest[1] : ''});
    }
    var per = {};
    var reStat = /class="general-stats-item[^"]*"[^>]*league="(\d+)"[^>]*>([\s\S]*?)<div class="title">([^<]*)<\/div>/g;
    while ((m = reStat.exec(html))) {
      var v = /<span>(\d+)<\/span>/.exec(m[2]);
      var title = clean(m[3]);
      if (v && title) {
        per[m[1]] = per[m[1]] || {};
        per[m[1]][title] = v[1];
      }
    }
    var split = {};
    var reSplit = /data-percentage="(\d+)"([\s\S]{0,1200}?)<b>(\d+)<\/b>\s*<span>(أساسي|بديل)<\/span>/g;
    while ((m = reSplit.exec(html))) {
      var before = html.slice(0, m.index), ids = [], rid = /class="tab-content-item\s*(\d+)/g, rm;
      while ((rm = rid.exec(before))) ids.push(rm[1]);
      var lg = ids.length ? ids[ids.length - 1] : '';
      if (!lg) continue;
      split[lg] = split[lg] || {};
      if (m[4] === 'أساسي') { split[lg].starts = m[3]; split[lg].startsPct = m[1]; }
      else { split[lg].subs = m[3]; split[lg].subsPct = m[1]; }
    }
    var reTeam = /إجمالي مباريات الفريق<\/span>([\s\S]{0,400}?)<b>(\d+)<\/b>/g;
    while ((m = reTeam.exec(html))) {
      var b2 = html.slice(0, m.index), i2 = [], r2 = /class="tab-content-item\s*(\d+)/g, q2;
      while ((q2 = r2.exec(b2))) i2.push(q2[1]);
      var lg2 = i2.length ? i2[i2.length - 1] : '';
      if (lg2) { split[lg2] = split[lg2] || {}; split[lg2].teamMatches = m[2]; }
    }
    var pens = {};
    var rePen = /penalties-info([\s\S]*?)(?:<\/div>\s*<\/div>\s*<\/div>|$)/g;
    while ((m = rePen.exec(html))) {
      var sc = /<i>(\d+)<\/i>\s*ضربة جزاء ناجحة/.exec(m[1]);
      var ms = /<i>(\d+)<\/i>\s*ضربة جزاء ضائعة/.exec(m[1]);
      if (!sc && !ms) continue;
      var b3 = html.slice(Math.max(0, m.index - 4000), m.index), i3 = [], r3 = /league="(\d+)"/g, q3;
      while ((q3 = r3.exec(b3))) i3.push(q3[1]);
      var key = i3.length ? i3[i3.length - 1] : '';
      pens[key] = pens[key] || {};
      pens[key].scored = sc ? sc[1] : '0';
      pens[key].missed = ms ? ms[1] : '0';
    }
    for (var i = 0; i < tabs.length; i++) {
      var t = tabs[i], d = per[t.id] || {};
      var row = {name: t.name, crest: t.crest, stats: d};
      if (pens[t.id]) row.pens = pens[t.id];
      if (split[t.id]) row.split = split[t.id];
      if (d && Object.keys(d).length) out.comps.push(row);
      else if (row.pens) out.comps.push(row);
    }
    return out;
  }

  function get(id) {
    id = String(id || '');
    if (!id) return Promise.resolve(null);
    if (MEM[id] && Date.now() - MEM[id].at < TTL) return Promise.resolve(MEM[id].v);
    var hit = cacheGet(id);
    if (hit) { MEM[id] = {at: Date.now(), v: hit}; return Promise.resolve(hit); }
    if (INFLIGHT[id]) return INFLIGHT[id];
    if (Date.now() < COOL) return Promise.resolve(null);
    var url = PROXY + 'https://www.ysscores.com/ar/player/' + id + '/x';
    var p = new Promise(function (resolve) {
      var opt = {cache: 'no-store', headers: {'X-Return-Format': 'html'}};
      var ctrl = null, timer = null;
      if (window.AbortController) {
        ctrl = new AbortController();
        opt.signal = ctrl.signal;
        timer = setTimeout(function () { try { ctrl.abort(); } catch (e) {} }, 9000);
      }
      fetch(url, opt).then(function (r) {
        if (timer) clearTimeout(timer);
        if (!r.ok) throw new Error('http ' + r.status);
        return r.text();
      }).then(function (t) {
        var v = parse(t);
        if (!v.comps.length) throw new Error('no numbers');
        MEM[id] = {at: Date.now(), v: v};
        cacheSet(id, v);
        FAILS = 0;
        resolve(v);
      }).catch(function () {
        if (timer) clearTimeout(timer);
        FAILS++;
        /* after three misses in a row, stop asking for a minute: the stored snapshot stays */
        if (FAILS >= 3) COOL = Date.now() + 60000;
        resolve(null);
      });
    });
    INFLIGHT[id] = p;
    p.then(function () { delete INFLIGHT[id]; }, function () { delete INFLIGHT[id]; });
    return p;
  }

  return {get: get, parse: parse, ttl: TTL, fails: function () { return FAILS; }};
})();
