/* A page carries the stamp of the build it was served from. When the repo's build stamp has
 * moved on, the page is a cached copy, so it reloads itself once at a URL that cannot be the
 * cached one. Every internal link also leaves with the stamp on it, so the next page is a new
 * URL for the WebView instead of a copy it already has.
 */
(function () {
  var meta = document.querySelector('meta[name="zsc-build"]');
  var mine = meta ? String(meta.getAttribute('content') || '') : '';

  function stampLink(href) {
    if (!href || /^[a-z]+:/i.test(href) || href.charAt(0) === '#' || href.indexOf('javascript:') === 0) return href;
    if (!/\.html(\?|#|$)/.test(href)) return href;
    if (/[?&]v=/.test(href)) return href;
    return href + (href.indexOf('?') < 0 ? '?' : '&') + 'v=' + encodeURIComponent(mine || '1');
  }

  document.addEventListener('click', function (ev) {
    var a = ev.target && ev.target.closest ? ev.target.closest('a[href]') : null;
    if (!a) return;
    var h = a.getAttribute('href') || '';
    var s = stampLink(h);
    if (s !== h) a.setAttribute('href', s);
  }, true);

  if (!mine) return;
  fetch('data/build.json?t=' + Date.now(), {cache: 'no-store'})
    .then(function (r) { return r.json(); })
    .then(function (d) {
      var b = String((d && d.v) || '');
      if (!b || b === mine) return;
      /* the guard is the URL itself: a page already carrying this build's stamp has been
         reloaded for it, so it stops there. Storage is only a second opinion, because a WebView
         can refuse it and a refusal must never turn into a reload loop. */
      var u = location.pathname + location.search;
      var m = /[?&]v=([^&]*)/.exec(location.search);
      if (m && decodeURIComponent(m[1]) === b) return;
      try {
        if (sessionStorage.getItem('zsc_reload') === b) return;
        sessionStorage.setItem('zsc_reload', b);
      } catch (e) {}
      location.replace(u + (u.indexOf('?') < 0 ? '?' : '&') + 'v=' + encodeURIComponent(b));
    })
    .catch(function () {});
})();
