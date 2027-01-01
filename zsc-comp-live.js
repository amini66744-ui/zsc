/* A competition's table and its scorers, read from the source in the page itself.

   The stored file paints first, and the page then asks the source for the same two lists: the
   rank page for the table and the goals page for the scorers. A read that lands repaints both,
   so a match that has just ended is already in the table and a round that has just closed is
   already in the scorers, with no build of ours in between. A read that does not land leaves
   the stored list on screen and the page says so once.

   The two lists move at different speeds, so they are read on different clocks: the scorers
   are asked again every minute, so a goal that has just gone in is in them, and the table
   every ninety seconds, so a match that has just ended is in it. Both only while the page is
   open and in front of him. Nothing is computed here: every number is the one the source
   printed. */
window.ZSC_COMP = (function () {
  var T_TABLE = 90 * 1000;          /* the table moves when a match ends */
  var T_GOALS = 60 * 1000;          /* the scorers move with every goal */
  var TICK = 20 * 1000;

  /* every competition the app carries, by the source's own competition id and page name */
  var REG = {
    lge: {cid: '58553', slug: 'Egyptian-League'},
    cup: {cid: '58881', slug: 'Egypt-Cup'},
    lc: {cid: '560100', slug: 'Egyptian-League-Cup'},
    acl: {cid: '77783', slug: 'CAF-Champions-League'},
    conf: {cid: '76684', slug: 'CAF-Confederation-Cup'},
    epl: {cid: '6811', slug: 'Premier-League'},
    laliga: {cid: '1933', slug: 'LaLiga'},
    seriea: {cid: '3734', slug: 'Serie-A'},
    cl: {cid: '12048', slug: 'UEFA-Champions-League'},
    saudi: {cid: '7167', slug: 'Saudi-Pro-League'},
    uel: {cid: '89249', slug: 'UEFA-Europa-League'},
    bundesliga: {cid: '2606', slug: 'Bundesliga'},
    ligue1: {cid: '1985', slug: 'Ligue-1'},
    primeira: {cid: '54416', slug: 'Liga-Portugal'},
    acl_asia: {cid: '855126', slug: 'AFC-Champions-League-Elite'}
  };

  var MEM = {}, BUSY = {}, FAIL = {}, WATCHED = {};

  function clean(s) { return String(s == null ? '' : s).replace(/\s+/g, ' ').trim(); }
  function doc(html) { return new DOMParser().parseFromString(html || '', 'text/html'); }
  function cell(el, cls) {
    var c = el.querySelector('.rank-col.' + cls);
    return c ? clean(c.textContent) : '';
  }
  function teamOf(el) {
    var img = el.querySelector('.rank-col.name img');
    var alt = img ? (img.getAttribute('alt') || '') : '';
    var nm = alt.replace(/^\s*شعار\s+/, '');
    if (!nm) {
      var info = el.querySelector('.rank-col.name .info') || el.querySelector('.rank-col.name');
      nm = clean(info ? info.textContent : '');
    }
    return nm.replace(/\s*(تأهل رسمياً|تأهل|وداع|خرج من البطولة|متأهل)\s*$/, '');
  }
  function rowsIn(root) {
    var out = [], seen = {}, els = root.querySelectorAll('.rank-row');
    for (var i = 0; i < els.length; i++) {
      var el = els[i], nm = teamOf(el), rk = cell(el, 'number');
      if (!nm || !/^\d+$/.test(rk) || seen[nm]) continue;
      seen[nm] = 1;
      var img = el.querySelector('.rank-col.name img');
      out.push({rank: rk, team: nm, img: img ? (img.getAttribute('src') || '') : '',
                p: cell(el, 'played'), w: cell(el, 'win'), d: cell(el, 'equal'),
                l: cell(el, 'lose'), gd: cell(el, 'diff'), pts: cell(el, 'points')});
    }
    return out;
  }
  /* a competition the source prints in two halves: each half is its own table under its own
     heading, and the same half appears again for home and for away, so each is read once */
  function zones(d) {
    var boxes = d.querySelectorAll('[id^="group_"]'), seen = {}, out = [];
    for (var i = 0; i < boxes.length; i++) {
      var b = boxes[i];
      if (seen[b.id]) continue;
      seen[b.id] = 1;
      var rows = rowsIn(b);
      if (!rows.length) continue;
      var head = b.parentNode && b.parentNode.previousElementSibling, title = '';
      var sp = head && head.querySelector ? head.querySelector('.title span') : null;
      if (sp) title = clean(sp.textContent);
      out.push({group: title, rows: rows});
    }
    return out;
  }
  function tableOf(html) {
    var d = doc(html), g = zones(d);
    if (g.length > 1) return {groups: g};
    var rows = rowsIn(d);
    return rows.length ? {rows: rows} : null;
  }
  function scorersOf(html) {
    var d = doc(html), out = [], els = d.querySelectorAll('.rank-row');
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      var a = el.querySelector('.rank-col.name [title]');
      var nm = clean(a ? a.getAttribute('title') : '');
      if (!nm || nm.indexOf('مفتاح') > -1) continue;
      var g = cell(el, 'white');
      if (!/^\d+$/.test(g)) continue;
      var club = el.querySelector('.rank-col.name p');
      var pic = el.querySelector('.img img');
      var u = pic ? (pic.getAttribute('src') || '') : '';
      /* a club crest in a face slot is not a face: the row keeps no picture instead */
      if (/\/teams?\//.test(u) || /\/championship\//.test(u)) u = '';
      out.push({player: nm, club: clean(club ? club.textContent : ''), goals: g, img: u});
    }
    return out;
  }

  function stale(key, part, ttl) {
    var m = MEM[key] && MEM[key][part];
    return !m || (Date.now() - m.at) >= ttl;
  }

  function read(key, part) {
    var c = REG[key];
    if (!c || !window.ZSC_NET) return Promise.resolve(null);
    var tag = part + ':' + key;
    if (BUSY[tag]) return BUSY[tag];
    var url = 'https://www.ysscores.com/ar/championship/' + c.cid + '/' + c.slug +
              (part === 'table' ? '-rank' : '-goals');
    var p = ZSC_NET.get(url, {fmt: 'html', ttl: 0, timeout: 15000, tries: 2}).then(function (html) {
      delete BUSY[tag];
      if (!html) { FAIL[key] = (FAIL[key] || 0) + 1; return null; }
      var v = part === 'table' ? tableOf(html) : scorersOf(html);
      if (!v || (v.length === 0)) { FAIL[key] = (FAIL[key] || 0) + 1; return null; }
      FAIL[key] = 0;
      MEM[key] = MEM[key] || {};
      MEM[key][part] = {v: v, at: Date.now()};
      return v;
    }, function () { delete BUSY[tag]; FAIL[key] = (FAIL[key] || 0) + 1; return null; });
    BUSY[tag] = p;
    return p;
  }

  /* the lists as they stand: whatever landed last, and a read for whatever has gone stale */
  function get(key, force) {
    var jobs = [];
    if (force || stale(key, 'table', T_TABLE)) jobs.push(read(key, 'table'));
    if (force || stale(key, 'scorers', T_GOALS)) jobs.push(read(key, 'scorers'));
    return Promise.all(jobs).then(function () {
      var m = MEM[key] || {};
      return {table: m.table ? m.table.v : null,
              scorers: m.scorers ? m.scorers.v : [],
              failed: !m.table && !m.scorers};
    });
  }

  /* while a page is open and in front of him, the table is asked again as its clock runs out,
     so a match that ends while he is looking moves the table under his eyes */
  function watch(key, cb) {
    if (!REG[key]) return function () {};
    WATCHED[key] = WATCHED[key] || [];
    WATCHED[key].push(cb);
    get(key).then(function (v) { fire(key, v); });
    if (WATCHED[key].length > 1) return function () {};
    var t = setInterval(function () {
      if (document.hidden) return;
      if (!stale(key, 'table', T_TABLE) && !stale(key, 'scorers', T_GOALS)) return;
      get(key).then(function (v) { fire(key, v); });
    }, TICK);
    document.addEventListener('visibilitychange', function () {
      if (document.hidden) return;
      if (!stale(key, 'table', T_TABLE)) return;
      get(key).then(function (v) { fire(key, v); });
    });
    return function () { clearInterval(t); };
  }
  function fire(key, v) {
    var l = WATCHED[key] || [];
    for (var i = 0; i < l.length; i++) { try { l[i](v); } catch (e) {} }
  }

  return {get: get, watch: watch, reg: REG, failed: function (k) { return !!(FAIL[k]); },
          ttl: {table: T_TABLE, scorers: T_GOALS}};
})();
