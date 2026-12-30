/* ZSC date picker: our own calendar instead of the system dialog.
 *
 * The system picker (input[type=date] + showPicker) draws itself in the platform's colours, so it
 * never matches the app. This one is built in the page: our logo on the red header, Arabic month
 * names and weekday initials, the day grid with today and the chosen day marked, ‹ › to step
 * months, and تأكيد / إلغاء. It returns a plain YYYY-MM-DD key, the same value the native input
 * gave, so the list behind it reloads on that day exactly as before.
 *
 * Used by matches.html today; any page with a date control calls ZSC_PICKER.open({value, onPick}).
 */
(function (g) {
  'use strict';

  var MONTHS = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو',
                'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر'];
  /* the week starts on Saturday, the way the Egyptian week reads */
  var WD = ['س', 'ح', 'ن', 'ث', 'ر', 'خ', 'ج'];

  var st = {key: '', sel: '', view: null, onPick: null, el: null};

  /* the club mark, the same castle the app header carries, drawn in white for the red header */
  var LOGO = '<svg class="zpk-logo" viewBox="0 0 24 24" width="38" height="38" aria-hidden="true">'
    + '<g fill="#fff"><path d="M2 11h20v9.5H2z"/>'
    + '<path d="M3.2 4.6h1.7V3h1.7v1.6h1.7V3h1.7v1.6h1.6V3h1.7v1.6h1.7V3h1.7v1.6h1.6V3h1.7v1.6h1.7V3h1.7v7.4H3.2z"/></g>'
    + '<path d="M10 20.5v-3.2a2 2 0 0 1 4 0v3.2z" fill="#a3122a"/></svg>';

  function pad(n) { return (n < 10 ? '0' : '') + n; }
  function keyOf(d) { return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()); }
  function parseKey(k) {
    var p = String(k || '').split('-');
    if (p.length !== 3) return null;
    var d = new Date(+p[0], +p[1] - 1, +p[2]);
    return isNaN(d.getTime()) ? null : d;
  }
  function todayKey() { return keyOf(new Date()); }

  function css() {
    if (document.getElementById('zpk-css')) return;
    var s = document.createElement('style');
    s.id = 'zpk-css';
    s.textContent = [
      '.zpk-ov{position:fixed;inset:0;z-index:9999;background:rgba(10,6,8,.62);display:flex;align-items:center;justify-content:center;padding:18px;direction:rtl}',
      '.zpk{width:100%;max-width:340px;background:#fff;color:#1a1a1a;border-radius:22px;overflow:hidden;box-shadow:0 24px 60px rgba(0,0,0,.45);font-family:inherit;max-height:92vh;display:flex;flex-direction:column}',
      '.zpk-hd{position:relative;background:linear-gradient(135deg,#c8102e,#8c0a20);color:#fff;padding:14px 16px 16px;overflow:hidden}',
      '.zpk-hd:after{content:"";position:absolute;left:-40px;bottom:-60px;width:170px;height:170px;border-radius:50%;background:rgba(255,255,255,.10)}',
      '.zpk-logo{display:block;margin-bottom:4px;position:relative;z-index:2;filter:drop-shadow(0 2px 6px rgba(0,0,0,.25))}',
      '.zpk-t{font-size:11px;opacity:.85;position:relative;z-index:2}',
      '.zpk-v{font-size:19px;font-weight:800;margin-top:2px;position:relative;z-index:2}',
      '.zpk-mo{display:flex;align-items:center;justify-content:space-between;padding:12px 12px 4px}',
      '.zpk-mo b{font-size:14px;font-weight:800}',
      '.zpk-nav{width:34px;height:34px;border-radius:50%;border:1px solid #f4e6e9;background:#fff;color:#c8102e;font-size:17px;line-height:1;display:flex;align-items:center;justify-content:center;cursor:pointer;padding:0}',
      '.zpk-wd,.zpk-gd{display:grid;grid-template-columns:repeat(7,1fr);gap:2px;padding:0 10px}',
      '.zpk-wd div{text-align:center;font-size:11px;color:#9b8b90;font-weight:700;padding:6px 0}',
      '.zpk-gd{padding-bottom:8px;overflow-y:auto}',
      '.zpk-d{aspect-ratio:1/1;display:flex;align-items:center;justify-content:center;font-size:14px;border-radius:50%;cursor:pointer;color:#1a1a1a;border:0;background:transparent;font-family:inherit;padding:0}',
      '.zpk-d.out{color:#cfc6c9;cursor:default}',
      '.zpk-d.today{box-shadow:inset 0 0 0 1.5px #c8102e;color:#c8102e;font-weight:800}',
      '.zpk-d.sel{background:#c8102e;color:#fff;font-weight:800;box-shadow:none}',
      '.zpk-ft{display:flex;gap:10px;padding:10px 14px 14px;border-top:1px solid #f4e6e9}',
      '.zpk-b{flex:1;height:42px;border-radius:14px;border:0;font-family:inherit;font-size:14px;font-weight:800;cursor:pointer}',
      '.zpk-ok{background:#c8102e;color:#fff}',
      '.zpk-no{background:#faf4f5;color:#7d0e1e}',
      'html.theme-dark .zpk{background:#17161a;color:#f2f2f3}',
      'html.theme-dark .zpk-d{color:#f2f2f3}',
      'html.theme-dark .zpk-d.out{color:#5a545a}',
      'html.theme-dark .zpk-nav{background:#232227;border-color:#2c2c30}',
      'html.theme-dark .zpk-ft{border-top-color:#2c2c30}',
      'html.theme-dark .zpk-no{background:#232227;color:#ff8496}',
      'html.theme-dark .zpk-d.today{color:#ff5c72;box-shadow:inset 0 0 0 1.5px #ff5c72}',
      'html.theme-dark .zpk-d.sel{background:#a3122a;color:#fff}'
    ].join('');
    document.head.appendChild(s);
  }

  function monthName(y, m) { return MONTHS[m] + ' ' + y; }

  function draw() {
    var v = st.view, sel = parseKey(st.sel) || new Date(), tk = todayKey();
    var y = v.getFullYear(), m = v.getMonth();
    var first = new Date(y, m, 1);
    /* Saturday-first: getDay() is 0 for Sunday, so shift by one */
    var lead = (first.getDay() + 1) % 7;
    var days = new Date(y, m + 1, 0).getDate();
    var cells = '';
    for (var i = 0; i < lead; i++) cells += '<button class="zpk-d out" disabled></button>';
    for (var d = 1; d <= days; d++) {
      var k = y + '-' + pad(m + 1) + '-' + pad(d);
      var cls = 'zpk-d' + (k === tk ? ' today' : '') + (k === st.sel ? ' sel' : '');
      cells += '<button class="' + cls + '" data-k="' + k + '">' + d + '</button>';
    }
    var lbl = parseKey(st.sel);
    var head = lbl ? (WD[(lbl.getDay() + 1) % 7] === WD[0] ? '' : '') : '';
    st.el.querySelector('.zpk-v').textContent = lbl
      ? (lbl.getDate() + ' ' + MONTHS[lbl.getMonth()] + ' ' + lbl.getFullYear())
      : 'اختر يوم';
    st.el.querySelector('.zpk-mo b').textContent = monthName(y, m);
    st.el.querySelector('.zpk-gd').innerHTML = cells;
    st.el.querySelector('.zpk-t').textContent = 'اختر التاريخ';
  }

  function close() {
    if (st.el && st.el.parentNode) st.el.parentNode.removeChild(st.el);
    st.el = null;
  }

  function open(opts) {
    opts = opts || {};
    css();
    close();
    st.sel = opts.value || todayKey();
    st.view = parseKey(st.sel) || new Date();
    st.onPick = opts.onPick || null;

    var ov = document.createElement('div');
    ov.className = 'zpk-ov';
    ov.innerHTML =
      '<div class="zpk" role="dialog" aria-modal="true">'
      + '<div class="zpk-hd">'+LOGO
      + '<div class="zpk-t">اختر التاريخ</div><div class="zpk-v"></div></div>'
      + '<div class="zpk-mo"><button class="zpk-nav" data-step="-1" aria-label="الشهر السابق">&#8249;</button>'
      + '<b></b>'
      + '<button class="zpk-nav" data-step="1" aria-label="الشهر التالي">&#8250;</button></div>'
      + '<div class="zpk-wd">' + WD.map(function (x) { return '<div>' + x + '</div>'; }).join('') + '</div>'
      + '<div class="zpk-gd"></div>'
      + '<div class="zpk-ft"><button class="zpk-b zpk-no">إلغاء</button><button class="zpk-b zpk-ok">تأكيد</button></div>'
      + '</div>';
    document.body.appendChild(ov);
    st.el = ov;

    ov.addEventListener('click', function (e) {
      var t = e.target;
      if (t === ov) { close(); return; }
      var nav = t.closest && t.closest('.zpk-nav');
      if (nav) {
        var step = +nav.getAttribute('data-step');
        st.view = new Date(st.view.getFullYear(), st.view.getMonth() + step, 1);
        draw();
        return;
      }
      var day = t.closest && t.closest('.zpk-d');
      if (day && day.getAttribute('data-k')) {
        st.sel = day.getAttribute('data-k');
        st.view = parseKey(st.sel) || st.view;
        draw();
        return;
      }
      if (t.closest && t.closest('.zpk-no')) { close(); return; }
      if (t.closest && t.closest('.zpk-ok')) {
        var k = st.sel;
        close();
        if (st.onPick) st.onPick(k);
        return;
      }
    });

    draw();
  }

  g.ZSC_PICKER = {open: open, close: close, todayKey: todayKey};
})(window);
