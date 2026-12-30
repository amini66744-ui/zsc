/* One way to read the live source from the phone, and one way to fail.

   Every read through the text proxy goes through here, so the page cannot hammer it: one
   request in flight per URL, a short pause and one retry on a 401/429/5xx, and after a real
   refusal the whole page stops asking for a while and paints from the files the server wrote.

   Nothing here throws into the page: a caller gets null and keeps whatever it already drew. */
window.ZSC_NET = (function () {
  var PROXY = 'https://r.jina.ai/';
  var COOL = 0;             /* no reads at all until this moment */
  var CACHE = {};           /* url -> {t: when, v: text} */
  var INFLIGHT = {};        /* url -> promise */

  function now() { return Date.now(); }

  function raw(url, fmt, timeout) {
    var opt = {cache: 'no-store', headers: {'X-Return-Format': fmt || 'text'}};
    var ctrl = null, timer = null;
    if (window.AbortController) {
      ctrl = new AbortController();
      opt.signal = ctrl.signal;
      timer = setTimeout(function () { try { ctrl.abort(); } catch (e) {} }, timeout || 9000);
    }
    return fetch(url, opt).then(function (r) {
      if (timer) clearTimeout(timer);
      if (!r.ok) {
        var e = new Error('http ' + r.status);
        e.status = r.status;
        throw e;
      }
      return r.text();
    }, function (e) {
      if (timer) clearTimeout(timer);
      e.status = e.status || 0;
      throw e;
    });
  }

  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

  /* get('https://host/path', {fmt, ttl, timeout, tries}) -> Promise<string> or null */
  function get(url, o) {
    o = o || {};
    var key = (o.fmt || 'text') + ' ' + url;
    var hit = CACHE[key];
    if (hit && now() - hit.t < (o.ttl || 0)) return Promise.resolve(hit.v);
    if (INFLIGHT[key]) return INFLIGHT[key];
    if (COOL && now() < COOL) return Promise.resolve(null);
    var tries = 0, max = o.tries || 2;
    var full = (o.proxy === false) ? url : PROXY + url;
    function attempt() {
      tries++;
      return raw(full, o.fmt, o.timeout).catch(function (e) {
        var st = e.status || 0;
        var worth = (st === 401 || st === 429 || st === 403 || st === 0 || st >= 500);
        if (worth && tries < max) return sleep(st === 429 ? 3000 : 1200).then(attempt);
        if (st === 401 || st === 429) COOL = now() + 90000;   /* stop asking for 90s */
        throw e;
      });
    }
    var p = attempt().then(function (txt) {
      delete INFLIGHT[key];
      CACHE[key] = {t: now(), v: txt};
      return txt;
    }, function (e) {
      delete INFLIGHT[key];
      if (window.console && console.log) console.log('zsc-net', e && e.status, url);
      return null;
    });
    INFLIGHT[key] = p;
    return p;
  }

  function json(url, o) {
    return get(url, o).then(function (t) {
      if (!t) return null;
      try { return JSON.parse(t); } catch (e) { return null; }
    });
  }

  return {get: get, json: json, cooling: function () { return COOL > now(); },
          cooldownLeft: function () { return Math.max(0, Math.round((COOL - now()) / 1000)); }};
})();
