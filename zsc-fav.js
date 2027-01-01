/* Favorites: the star in the header, the list behind it, and the notifications a favorite earns.
 *
 * What a favorite is: a club name, or a competition key, in one place on the phone
 * (localStorage 'zsc-fav'). Everything else reads that one place - the star's own state, the
 * favorites screen, the order of the upcoming list, and which matches notify him.
 *
 * The contract with the shell (the APK) is fixed here and nowhere else:
 *   storage key  zsc-fav  ->  {"c":["epl"],"t":["الزمالك"]}
 *   window.ZSCFAV.get/set/isTeam/isComp/favMatch/toggleTeam/toggleComp/on/notify/scan
 *   document event 'zsc-fav-change' (detail = the same object)
 *   window.ZSCFavBridge.onChange(json) when the shell defines it
 * A club is identified by its name, folded the way the app folds every name it compares.
 */
(function (g) {
  'use strict';
  var KEY = 'zsc-fav';
  var SCREEN = 'fav.html';
  var st = { d: null, subs: [], seen: {}, seeded: false };

  function fold(s) {
    s = String(s == null ? '' : s);
    s = s.replace(/[\u064B-\u0652\u0670\u0640]/g, '');
    s = s.replace(/[أإآٱ]/g, 'ا').replace(/ى/g, 'ي').replace(/ة/g, 'ه')
         .replace(/ؤ/g, 'و').replace(/ئ/g, 'ي').replace(/[كق]/g, 'ك');
    return s.replace(/[^\u0621-\u064A]/g, '');
  }

  function clean(o) {
    var c = [], t = [], i;
    if (o && o.c && o.c.length) for (i = 0; i < o.c.length; i++) {
      var k = String(o.c[i] || '').trim();
      if (k && c.indexOf(k) < 0) c.push(k);
    }
    if (o && o.t && o.t.length) for (i = 0; i < o.t.length; i++) {
      var n = String(o.t[i] || '').trim();
      if (n && !t.some(function (x) { return fold(x) === fold(n) })) t.push(n);
    }
    return { c: c, t: t };
  }

  /* ---------- the per-match bell ----------
     One key, one shape: {"<match id>": 1}. It is separate from favorites on purpose: a favorite
     is a standing subscription, the bell is about the match in front of him right now. */
  var BKEY = 'zsc-bell';
  function bells() {
    try { return JSON.parse(localStorage.getItem(BKEY) || '{}') || {}; } catch (e) { return {}; }
  }
  function bellOn(id) { return !!(id && bells()[String(id)]); }
  function toggleBell(id) {
    id = String(id || '');
    if (!id) return false;
    var b = bells();
    if (b[id]) delete b[id]; else { b[id] = 1; ask(); }
    /* keep it small: only the matches he has touched lately */
    var ks = Object.keys(b);
    if (ks.length > 60) for (var i = 0; i < ks.length - 60; i++) delete b[ks[i]];
    try { localStorage.setItem(BKEY, JSON.stringify(b)); } catch (e) {}
    return !!b[id];
  }

  function read() {
    if (st.d) return st.d;
    var o = null;
    try { o = JSON.parse(localStorage.getItem(KEY) || '{}'); } catch (e) { o = null; }
    st.d = clean(o);
    return st.d;
  }

  function write(d, silent) {
    st.d = clean(d);
    try { localStorage.setItem(KEY, JSON.stringify(st.d)); } catch (e) {}
    var snap = { c: st.d.c.slice(), t: st.d.t.slice() };
    try { if (g.ZSCFavBridge && g.ZSCFavBridge.onChange) g.ZSCFavBridge.onChange(JSON.stringify(snap)); } catch (e) {}
    try { document.dispatchEvent(new CustomEvent('zsc-fav-change', { detail: snap })); } catch (e) {}
    if (!silent) for (var i = 0; i < st.subs.length; i++) { try { st.subs[i](snap); } catch (e) {} }
    paintStar();
    return st.d;
  }

  function hasTeam(name) {
    var k = fold(name), d = read();
    if (!k) return false;
    for (var i = 0; i < d.t.length; i++) if (fold(d.t[i]) === k) return true;
    return false;
  }
  function hasComp(key) {
    if (!key) return false;
    return read().c.indexOf(String(key)) >= 0;
  }
  function matchFav(home, away, compKey) {
    return hasComp(compKey) || hasTeam(home) || hasTeam(away);
  }

  function toggleTeam(name) {
    name = String(name || '').trim();
    if (!name) return read();
    var d = read(), k = fold(name), out = { c: d.c.slice(), t: d.t.slice() }, at = -1, i;
    for (i = 0; i < out.t.length; i++) if (fold(out.t[i]) === k) { at = i; break; }
    if (at >= 0) out.t.splice(at, 1);
    else { out.t.push(name); ask(); }
    return write(out);
  }
  function toggleComp(key) {
    key = String(key || '').trim();
    if (!key) return read();
    var d = read(), out = { c: d.c.slice(), t: d.t.slice() }, at = out.c.indexOf(key);
    if (at >= 0) out.c.splice(at, 1);
    else { out.c.push(key); ask(); }
    return write(out);
  }

  /* ---------- notifications ---------- */
  function canNotify() { return typeof g.Notification !== 'undefined'; }
  function ask() {
    if (!canNotify()) return;
    try {
      if (Notification.permission === 'default') {
        var p = Notification.requestPermission();
        if (p && p.then) p.then(function () {});
      }
    } catch (e) {}
  }
  function notify(title, body, tag) {
    if (!canNotify() || Notification.permission !== 'granted') return false;
    try {
      var n = new Notification(title, {
        body: body || '', tag: tag || '', icon: 'brand-plate.png', badge: 'brand-plate.png', dir: 'rtl', lang: 'ar'
      });
      n.onclick = function () { try { window.focus(); } catch (e) {} try { n.close(); } catch (e) {} };
      setTimeout(function () { try { n.close(); } catch (e) {} }, 12000);
      return true;
    } catch (e) { return false; }
  }
  /* one line for the phone's tray, from whatever the screen knows about the match */
  function matchText(r) {
    var h = r.h || r.home || '', a = r.a || r.away || '';
    var hs = (r.hs === null || r.hs === undefined) ? '' : String(r.hs);
    var as = (r.as === null || r.as === undefined) ? '' : String(r.as);
    var line = (hs !== '' && as !== '') ? (h + ' ' + hs + ' - ' + as + ' ' + a) : (h + ' × ' + a);
    var extra = r.phase ? ' · ' + r.phase : (r.min ? ' · ' + r.min + "'" : '');
    return { title: h + ' × ' + a, body: line + extra };
  }
  /* the list screen hands its rows in on every draw: a score that moved on a favorited match
     is one notification, and the first draw of a page only seeds */
  function scan(rows) {
    var list = rows || [], changed = [], i, id, sig, prev;
    for (i = 0; i < list.length; i++) {
      var r = list[i] || {};
      id = String(r.id || '');
      if (!id) continue;
      sig = [(r.hs === null || r.hs === undefined) ? '' : r.hs,
             (r.as === null || r.as === undefined) ? '' : r.as,
             r.phase || ''].join('|');
      prev = st.seen[id];
      st.seen[id] = sig;
      if (!st.seeded) continue;
      if (prev !== undefined && prev !== sig) changed.push(r);
    }
    st.seeded = true;
    for (i = 0; i < changed.length; i++) {
      var c = changed[i];
      if (!matchFav(c.h || c.home, c.a || c.away, c.c || c.comp)) continue;
      var t = matchText(c);
      notify(t.title, t.body, 'm' + c.id);
    }
    return changed.length;
  }
  function eventNotify(ctx, head, who, score) {
    ctx = ctx || {};
    var home = ctx.home || '', away = ctx.away || '';
    if (!matchFav(home, away, ctx.comp)) return false;
    var body = [];
    if (who) body.push(head + ' · ' + who); else if (head) body.push(head);
    if (score) body.push('النتيجة ' + score);
    return notify(home + ' × ' + away, body.join(' · '), 'e' + (ctx.id || home + away));
  }

  /* ---------- the star in the header ---------- */
  var STAR = 'M12 3.6l2.7 5.4 6 .9-4.3 4.2 1 6-5.4-2.9-5.4 2.9 1-6L3.3 9.9l6-.9z';
  function css() {
    if (document.getElementById('zsc-fav-css')) return;
    var s = document.createElement('style');
    s.id = 'zsc-fav-css';
    s.textContent =
      '.zscfav{width:38px;height:38px;border-radius:50%;display:flex;'
      + 'align-items:center;justify-content:center;color:#8a8a90;text-decoration:none;flex:0 0 auto;'
      + 'background:none;border:0;padding:0;cursor:pointer}'
      + '.zscfav svg{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.8;'
      + 'stroke-linecap:round;stroke-linejoin:round}'
      + '.zscfav.on{color:#111111}'
      + '.zscfav.on svg{fill:currentColor}'
      + 'html.theme-dark .zscfav{color:#a9a9b0}'
      + 'html.theme-dark .zscfav.on{color:#ffffff}'
      + '.m.fv{box-shadow:inset 0 0 0 2px #111111}'
      + 'html.theme-dark .m.fv{box-shadow:inset 0 0 0 2px #ffffff}';
    document.head.appendChild(s);
  }
  function paintStar() {
    var a = document.getElementById('zscfav');
    if (!a) return;
    var d = read();
    var on = (d.t.length + d.c.length) > 0;
    a.className = 'zscfav' + (on ? ' on' : '');
    a.setAttribute('aria-label', on ? 'المفضلة (' + (d.t.length + d.c.length) + ')' : 'المفضلة');
  }
  function headerHost() {
    /* the header row the app already uses, and nowhere else: the competition and club pages
       carry their own bar, and a second round button in it crowds the back arrow */
    var hosts = ['.top'];
    for (var i = 0; i < hosts.length; i++) {
      var el = document.querySelector(hosts[i]);
      if (el) return el;
    }
    return null;
  }
  /* Inside the app the toolbar already carries the star, so the page draws none and the row it
     would have sat on collapses with it: on the matches screen that row holds nothing but the
     controls the page injects, and leaving it there would leave a band of empty space above the
     competition chips. A plain browser has no toolbar, so there the star stays and nothing moves. */
  function inShell() { return !!(g.ZSCFavBridge && g.ZSCFavBridge.onChange); }
  function collapseShellRow(top) {
    if (!top) return;
    var kids = [].slice.call(top.children), mine = 0;
    for (var i = 0; i < kids.length; i++) {
      var c = kids[i], cl = c.className || '';
      if (typeof cl === 'string' && /(^|\s)(zscsearch|zscfav|zsc-snd)(\s|$)/.test(cl)) mine++;
    }
    if (mine === kids.length && !String(top.textContent || '').trim()) top.style.display = 'none';
  }
  function starBtn() {
    if (/(^|\/)fav\.html$/.test(location.pathname)) return;
    var top = headerHost();
    if (!top) return;
    if (inShell()) {
      var ex = document.getElementById('zscfav');
      if (ex && ex.parentNode) ex.parentNode.removeChild(ex);
      collapseShellRow(top);
      return;
    }
    if (document.getElementById('zscfav')) { paintStar(); return; }
    var a = document.createElement('a');
    a.id = 'zscfav';
    a.className = 'zscfav';
    a.href = SCREEN;
    a.setAttribute('aria-label', 'المفضلة');
    a.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + STAR + '"/></svg>';
    /* the row is right-to-left, so the first child sits at the far right, beside the bell */
    if (top.firstChild) top.insertBefore(a, top.firstChild); else top.appendChild(a);
    paintStar();
  }

  function add() {
    if (!document.body) return;
    css();
    if (inShell()) { collapseShellRow(headerHost()); }
    starBtn();
    var n = 0, t = setInterval(function () {
      starBtn();
      if (++n > 60) clearInterval(t);
    }, 500);
    try { new MutationObserver(starBtn).observe(document.body, { childList: true, subtree: true }); } catch (e) {}
  }

  g.ZSCFAV = {
    key: KEY, screen: SCREEN, fold: fold,
    get: function () { var d = read(); return { c: d.c.slice(), t: d.t.slice() }; },
    set: function (o) { return write(o || {}); },
    isTeam: hasTeam, isComp: hasComp, favMatch: matchFav,
    toggleTeam: toggleTeam, toggleComp: toggleComp,
    on: function (cb) {
      if (typeof cb !== 'function') return function () {};
      st.subs.push(cb);
      try { cb(this.get()); } catch (e) {}
      var self = this;
      return function () { var i = st.subs.indexOf(cb); if (i >= 0) st.subs.splice(i, 1); };
    },
    ask: ask, notify: notify, scan: scan, eventNotify: eventNotify,
    bellOn: bellOn, toggleBell: toggleBell, bells: bells,
    count: function () { var d = read(); return d.t.length + d.c.length; }
  };

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', add); else add();
})(typeof window !== 'undefined' ? window : globalThis);
