/* ZSC match event feed: parse the events block, render it, and announce new events
   in-page (banner + sound). Shared by live.html and pitch.html. */
/* the minute is the app's own number, so it prints in the app's own digits */
function arD(s){return String(s==null?'':s).replace(/[0-9]/g,function(d){return '\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669'[+d]})}
(function (g) {
  'use strict';
  var SND = 'event-sound.ogg';
  var KEY = 'zsc-snd';
  var st = { seen: {}, seeded: false, muted: false, unlocked: false, q: [], busy: false, audio: null, el: null, btn: null };

  function esc(s){ return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]}) }

  function kind(name){
    var n = String(name||'');
    if(/ملغي/.test(n)) return {c:'n',t:'هـ',label:'هدف ملغي'};
    if(/هدف عكسي/.test(n)) return {c:'n',t:'هـ',label:'هدف عكسي'};
    if(/ضربة جزاء/.test(n) && /ضائع|مهدرة|ضائعة/.test(n)) return {c:'n',t:'ج',label:'ضربة جزاء ضائعة'};
    if(/ضربة جزاء/.test(n)) return {c:'g',t:'ج',label:'ضربة جزاء'};
    if(/هدف/.test(n)) return {c:'g',t:'هـ',label:'هدف'};
    if(/صفراء/.test(n)) return {c:'y',t:'ص',label:'بطاقة صفراء'};
    if(/حمراء/.test(n)) return {c:'r',t:'ح',label:'بطاقة حمراء'};
    if(/تبديل/.test(n)||/استبدال/.test(n)) return {c:'s',t:'ت',label:'تبديل'};
    return {c:'n',t:'•',label:n};
  }
  function isGoal(it){
    if(it.phase) return false;
    var n = it.en || '';
    if(/ملغي/.test(n)||/ضائع|مهدرة|ضائعة/.test(n)) return false;
    return /هدف|ضربة جزاء/.test(n);
  }

  function parse(doc){
    var wraps = doc.querySelectorAll('.match-events-wrap'), best = null, bestN = -1;
    for (var w=0; w<wraps.length; w++){
      var n = wraps[w].querySelectorAll('.match-event-item').length;
      if (n > bestN){ bestN = n; best = wraps[w]; }
    }
    var rows = (best||doc).querySelectorAll('.match-event-item'), items = [], seen = {};
    for (var i=0; i<rows.length; i++){
      var r = rows[i], cls = r.className;
      if (/start-end-match/.test(cls)){
        var tt = r.querySelector('.text .title');
        var title = tt ? tt.textContent.replace(/\s+/g,' ').trim() : '';
        if (title && !seen['p|'+title]){ seen['p|'+title]=1; items.push({key:'p|'+title, phase:title}); }
        continue;
      }
      var a = r.querySelector('a[event_name]');
      if (!a) continue;
      var nm = a.getAttribute('player_a')||'', sub = a.getAttribute('player_s')||'';
      var en = a.getAttribute('event_name')||'', min = a.getAttribute('min')||'';
      var k = min+'|'+nm+'|'+en;
      if (seen[k]) continue; seen[k]=1;
      items.push({key:k, min:min, name:nm, sub:sub, en:en, side:(/for-team-a/.test(cls)?'a':'b'), kk:kind(en)});
    }
    /* score after each event: walk oldest -> newest */
    var sa = 0, sb = 0, running = [];
    for (var j=items.length-1; j>=0; j--){
      var it = items[j];
      if (isGoal(it)){
        var own = /هدف عكسي/.test(it.en);
        var side = own ? (it.side==='a'?'b':'a') : it.side;
        if (side==='a') sa++; else sb++;
      }
      running[j] = sa+'-'+sb;
    }
    for (var q=0; q<items.length; q++) items[q].score = running[q];
    return items;
  }

  function nkp(x){return String(x||'').replace(/[\u064B-\u0652\u0640]/g,'').replace(/[أإآ]/g,'ا').replace(/ى/g,'ي').replace(/ة/g,'ه').replace(/["'«»\(\)]/g,' ').replace(/\s+/g,' ').trim()}
  /* a player named in an event opens his page */
  document.addEventListener('click', function(e){
    var el = e.target && e.target.closest ? e.target.closest('[data-p]') : null;
    if (!el) return;
    var n = el.getAttribute('data-p');
    if (!n) return;
    /* the event names the player but carries no id: the name index gives the page
       something to fetch, so it opens with his crest, card and tabs */
    var pid = (window.PIDX || {})[nkp(n)] || '';
    location.href = 'player.html?' + (pid ? ('id=' + encodeURIComponent(pid) + '&') : '')
      + 'n=' + encodeURIComponent(n);
  });

  /* One row per event, three fixed columns: the names on the reading side, the icon centred in
     its own column, the minute always in the same place. A goal is a ball in a soft circle, a
     substitution is a green arrow over a red one, a card is the card itself. */
  /* The list always reads oldest first, the way the reference does. A phase row ("نهاية الشوط")
     keeps its place: the events on each side of it are sorted between themselves, so a source
     that hands the events newest-first (the Egyptian pages do) still reads top to bottom. */
  function mnum(v){var m=String(v==null?'':v).match(/^(\d+)(?:\+(\d+))?/);return m?((+m[1])*100+(+(m[2]||0))):0}
  function inOrder(items){
    var out=[],seg=[];
    function flush(){seg.sort(function(a,b){return mnum(a.min)-mnum(b.min)});out=out.concat(seg);seg=[]}
    for(var i=0;i<items.length;i++){if(items[i].phase){flush();out.push(items[i])}else seg.push(items[i])}
    flush();
    return out;
  }
  /* One row per event, decided by the event itself: minute, kind, player and the second line
     (the assist, or the player going off). Two feeds can hand the same event twice; the key is
     the event, not the array position or which feed wrote last, so the second copy is dropped
     before anything reaches the DOM. */
  function ekey(it){
    if(it.phase)return 'p|'+it.phase;
    var k=(it.kk&&it.kk.c)||'n';
    var second=String(it.sub||it.en||'').replace(/\s+/g,' ').trim();
    return mnum(it.min)+'|'+k+'|'+String(it.name||'').replace(/\s+/g,' ').trim()+'|'+second;
  }
  function dedupe(items){
    var out=[],seen={};
    for(var i=0;i<items.length;i++){
      var k=ekey(items[i]);
      if(seen[k])continue;
      seen[k]=1;out.push(items[i]);
    }
    return out;
  }
  /* Each event sits on its own team's side of the minute column: the home side (a) on the
     reading start, the away side (b) opposite, with the player name and the icon on that same
     side. The minute stays in the middle so the column of minutes never moves, and the rows are
     kept small and tight so more of the match fits on the phone. */
  function listHTML(items){
    items = inOrder(dedupe(items||[]));
    var h = '<div class="evlist">';
    for (var i=0; i<items.length; i++){
      var it = items[i];
      if (it.phase){ h += '<div class="phase">'+esc(it.phase)+'</div>'; continue; }
      var k = it.kk.c, ic = '', second = '';
      if (k === 'g'){ ic = '<span class="ball">&#9917;</span>'; }
      else if (k === 'y'){ ic = '<span class="card y"></span>'; }
      else if (k === 'r'){ ic = '<span class="card r"></span>'; }
      else if (k === 's'){ ic = '<span class="arrows"><span class="up">&#8594;</span><span class="down">&#8592;</span></span>'; }
      else if (k === 'n'){ ic = '<span class="ball miss">&#10005;</span>'; }
      else { ic = '<span class="ball miss">&#8226;</span>'; }
      if (k === 's') second = esc(it.sub || '');
      else if (it.sub) second = 'صنع: ' + esc(it.sub);
      else if (/ملغي|عكسي|ضائع/.test(it.en)) second = esc(it.en);
      var nm = '<span class="tx" data-p="'+esc(it.name)+'"><b>'+esc(it.name)+'</b>'
        + (second ? '<em>'+second+'</em>' : '')
        + '</span>';
      var a = (it.side !== 'b');
      /* the icon always sits against the minute column, so the icons flank it and the names
         run out to their own team's edge on both sides */
      var cell = a ? (nm + '<span class="ic">'+ic+'</span>') : ('<span class="ic">'+ic+'</span>' + nm);
      h += '<div class="ev '+(a?'sa':'sb')+'">'
        + '<span class="c">'+(a?cell:'')+'</span>'
        + '<span class="m">'+esc(arD(it.min))+"&#39;"+'</span>'
        + '<span class="c">'+(a?'':cell)+'</span>'
        + '</div>';
    }
    return h + '</div>';
  }

  /* ---------- banner + sound ---------- */
  function css(){
    if (document.getElementById('zsc-bn-css')) return;
    var s = document.createElement('style');
    s.id = 'zsc-bn-css';
    s.textContent =
      '.zsc-bn{position:fixed;top:0;left:0;right:0;z-index:99;transform:translateY(-130%);transition:transform .32s cubic-bezier(.2,.8,.2,1);'+
      'background:linear-gradient(90deg,#333333,#111111);color:#fff;padding:10px 14px;font-size:13px;font-weight:700;'+
      'box-shadow:0 8px 22px rgba(0,0,0,.28);display:flex;gap:9px;align-items:center;font-family:inherit;direction:rtl}'+
      '.zsc-bn.on{transform:translateY(0)}'+
      '.zsc-bn .zsc-mn{background:rgba(255,255,255,.22);border-radius:9px;padding:3px 8px;font-size:12px;font-variant-numeric:tabular-nums;flex:none}'+
      '.zsc-bn .zsc-tx{flex:1;min-width:0;line-height:1.35;overflow:hidden}'+
      '.zsc-bn .zsc-tx b{display:block;font-size:13px}'+
      '.zsc-bn .zsc-tx em{display:block;font-style:normal;font-size:11px;opacity:.9;font-weight:400;margin-top:1px}'+
      '.zsc-bn .zsc-sc{font-size:13px;font-weight:800;white-space:nowrap;flex:none;background:rgba(0,0,0,.18);border-radius:9px;padding:3px 8px;font-variant-numeric:tabular-nums}'+
      '.zsc-snd{width:34px;height:34px;border-radius:50%;background:rgba(255,255,255,.18);border:0;color:#fff;font-size:15px;'+
      'display:flex;align-items:center;justify-content:center;flex:none;cursor:pointer;font-family:inherit}'+
      '.zsc-snd.off{opacity:.5}';
    document.head.appendChild(s);
  }
  function audio(){
    if (st.audio) return st.audio;
    var a = document.createElement('audio');
    a.src = SND; a.preload = 'auto'; a.volume = 1;
    document.body.appendChild(a);
    st.audio = a;
    return a;
  }
  function play(){
    if (st.muted) return false;
    var a = audio();
    try { a.currentTime = 0; var p = a.play(); if (p && p.catch) p.catch(function(){}); return true; } catch(e){ return false; }
  }
  function unlock(){
    if (st.unlocked) return;
    st.unlocked = true;
    var a = audio(), v = a.volume;
    try { a.volume = 0; var p = a.play(); if (p && p.then) p.then(function(){ a.pause(); a.currentTime = 0; a.volume = v; }).catch(function(){ a.volume = v; }); else { a.pause(); a.volume = v; } }
    catch(e){ a.volume = v; }
  }
  function paintBtn(){
    if (!st.btn) return;
    st.btn.textContent = st.muted ? '🔇' : '🔊';
    st.btn.className = 'zsc-snd' + (st.muted ? ' off' : '');
    st.btn.title = st.muted ? 'الصوت مقفول' : 'الصوت شغال';
  }
  function toggle(){
    st.muted = !st.muted;
    try { localStorage.setItem(KEY, st.muted ? '0' : '1'); } catch(e){}
    paintBtn();
    if (!st.muted) { unlock(); play(); }
  }
  function init(){
    if (st.ready) return;
    st.ready = true;
    try { st.muted = (localStorage.getItem(KEY) === '0'); } catch(e){}
    css();
    var bn = document.createElement('div');
    bn.className = 'zsc-bn'; bn.id = 'zsc-bn';
    bn.innerHTML = '<span class="zsc-mn" id="zsc-bn-mn"></span><span class="zsc-tx" id="zsc-bn-tx"></span><span class="zsc-sc" id="zsc-bn-sc"></span>';
    document.body.appendChild(bn);
    st.el = bn;
    var top = document.querySelector('.top');
    var btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'zsc-snd';
    btn.onclick = function(e){ e.stopPropagation(); toggle(); };
    st.btn = btn;
    /* the match page replaced this control with its own per-match bell, so it draws no button
       of its own there; the sound itself keeps working as it always has */
    if (!g.ZSC_NO_SOUND_BTN) {
      if (top) top.appendChild(btn); else { btn.style.position='fixed'; btn.style.top='10px'; btn.style.left='10px'; btn.style.zIndex='98'; document.body.appendChild(btn); }
      paintBtn();
    }
    var once = function(){ unlock(); document.removeEventListener('pointerdown', once, true); document.removeEventListener('touchstart', once, true); };
    document.addEventListener('pointerdown', once, true);
    document.addEventListener('touchstart', once, true);
  }
  function teamName(side, ctx){
    if (!ctx) return '';
    return side === 'a' ? (ctx.home||'') : (ctx.away||'');
  }
  function bannerText(it, ctx){
    var team = teamName(it.side, ctx);
    var head = it.phase ? it.phase : it.kk.label;
    var who = it.phase ? '' : (it.name||'');
    var sub = (!it.phase && it.sub) ? ' · خرج ' + it.sub : '';
    var mn = it.phase ? '' : (it.min ? it.min + "'" : '');
    return {mn:mn, head:head, who:who + sub, team:team, score:(it.phase ? '' : (it.score||''))};
  }
  function show(it, ctx){
    var t = bannerText(it, ctx);
    document.getElementById('zsc-bn-mn').textContent = t.mn || '•';
    var tx = document.getElementById('zsc-bn-tx');
    tx.innerHTML = '<b>'+esc(t.head)+(t.who?' · '+esc(t.who):'')+'</b>'+(t.team?'<em>'+esc(t.team)+'</em>':'');
    document.getElementById('zsc-bn-sc').textContent = t.score || '';
    document.getElementById('zsc-bn-sc').style.display = t.score ? '' : 'none';
    st.el.classList.add('on');
    play();
    clearTimeout(st.hide);
    st.hide = setTimeout(function(){ st.el.classList.remove('on'); setTimeout(next, 340); }, 6000);
  }
  function next(){
    st.busy = false;
    if (!st.q.length) return;
    var job = st.q.shift();
    st.busy = true;
    show(job.it, job.ctx);
  }
  function announce(it, ctx){
    /* a match he favorites reports to the phone itself, whether or not the in-page sound is on:
       the favorites screen is the only place this is set up, so nothing else has to be asked */
    try {
      if (g.ZSCFAV) {
        var _t = bannerText(it, ctx);
        if (g.ZSCFAV.bellOn && g.ZSCFAV.bellOn(ctx && ctx.id)) {
          var _h = (ctx && (ctx.home || '')) + ' × ' + (ctx && (ctx.away || ''));
          var _b = [];
          if (_t.head) _b.push(_t.who ? (_t.head + ' · ' + _t.who) : _t.head);
          if (_t.score) _b.push('النتيجة ' + _t.score);
          g.ZSCFAV.notify(_h, _b.join(' · '), 'bell' + (ctx && ctx.id));
        } else {
          g.ZSCFAV.eventNotify(ctx, _t.head, _t.who, _t.score);
        }
      }
    } catch (e) {}
    if (st.muted) return;
    st.q.push({it:it, ctx:ctx});
    if (!st.busy) next();
  }
  /* seed on first sync so nothing is announced for events already on screen */
  function sync(items, ctx){
    if (!st.seeded){ st.seeded = true; for (var i=0;i<items.length;i++) st.seen[items[i].key]=1; return []; }
    var news = [];
    for (var j=0;j<items.length;j++){
      if (st.seen[items[j].key]) continue;
      st.seen[items[j].key]=1;
      news.push(items[j]);
    }
    /* one notification per refresh: if two goals land together he gets one message naming
       both, not a queue of banners */
    if (news.length === 1) announce(news[0], ctx);
    else if (news.length > 1) {
      var newest = news[0];
      var names = [];
      for (var z = 0; z < news.length && z < 3; z++) if (news[z].name) names.push(news[z].name);
      var combo = {key: 'batch|' + newest.key, min: newest.min, name: names.join('، ') || newest.name,
                   sub: newest.sub, en: newest.en, side: newest.side, kk: newest.kk, score: newest.score,
                   batch: news.length};
      announce(combo, ctx);
    }
    return news;
  }
  /* items straight from the app's data file, same shape as parse() produces */
  function fromData(list){
    var items = [];
    for (var i = 0; i < (list || []).length; i++){
      var r = list[i];
      var k0 = r.id ? ('id|' + r.id) : ('e|' + r.name + '|' + r.en + '|' + (r.side || ''));
      items.push({key: k0, min: r.min, name: r.name, sub: r.sub,
                  en: r.en, side: r.side, kk: kind(r.en)});
    }
    var sa = 0, sb = 0, running = [];
    for (var j = items.length - 1; j >= 0; j--){
      var it = items[j];
      if (isGoal(it)){
        var own = /هدف عكسي/.test(it.en);
        var side = own ? (it.side === 'a' ? 'b' : 'a') : it.side;
        if (side === 'a') sa++; else sb++;
      }
      running[j] = sa + '-' + sb;
    }
    for (var q = 0; q < items.length; q++) items[q].score = running[q];
    return items;
  }

  g.ZSCEV = {parse:parse, listHTML:listHTML, fromData:fromData, sync:sync, init:init, toggle:toggle, isMuted:function(){return st.muted}, _st:st};
})(typeof window !== 'undefined' ? window : globalThis);
