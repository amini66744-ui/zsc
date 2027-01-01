/* One bottom bar for every page, and the search button in the header.
   The bar carries exactly four tabs, right to left: المباريات، الأخبار، الترتيب، المساعد.
   Search left the bar and sits at the top-left of the header instead, so every page keeps it
   without each page having to draw it. */
(function(){
  if(window.__ZSCNAV)return; window.__ZSCNAV=1;
  try{sessionStorage.setItem('zsc_session','1')}catch(e){}
  var TABS=[
    ['matches.html','المباريات','M4 5h16M4 12h16M4 19h10'],
    ['news.html','الأخبار','M4 5h13v14H4zm13 4h3v8a2 2 0 0 1-3 2M7 9h7M7 12h7M7 15h4'],
    ['standings.html','الترتيب','M4 20h4V10H4zm6 0h4V4h-4zm6 0h4v-7h-4z'],
    ['chat.html','Castle AI','M12 3a8 8 0 0 0-6.9 12L4 21l6-1.9A8 8 0 1 0 12 3z']
  ];
  var SEARCH='M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zm5 12 4 4';
  var here=(location.pathname.split('/').pop()||'index.html');
  var css=document.createElement('style');
  css.textContent=
    '.zscnav{position:fixed;left:0;right:0;bottom:0;z-index:60;display:flex;background:#fff;'
    +'border-top:1px solid #ececef;padding:6px 4px calc(6px + env(safe-area-inset-bottom,0px));'
    +'box-shadow:0 -2px 10px rgba(0,0,0,.06)}'
    +'html.theme-dark .zscnav{background:#1b1b1d;border-top-color:#2c2c30}'
    +'.zscnav a{flex:1;display:flex;flex-direction:column;align-items:center;gap:3px;text-decoration:none;'
    +'color:#8a8a90;font:700 10.5px ZSC,system-ui,sans-serif;padding:2px 0;min-width:0}'
    +'.zscnav a svg{width:22px;height:22px;display:block;fill:none;stroke:currentColor;stroke-width:1.9;'
    +'stroke-linecap:round;stroke-linejoin:round}'
    +'.zscnav a.on{color:#111111}'
    +'html.theme-dark .zscnav a.on{color:#ffffff}'
    +'body{padding-bottom:calc(66px + env(safe-area-inset-bottom,0px))!important}'
    +'.zscsearch{margin-inline-start:auto;width:38px;height:38px;border-radius:50%;display:flex;'
    +'align-items:center;justify-content:center;color:#8a8a90;text-decoration:none;flex:0 0 auto}'
    +'.zscsearch svg{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.9;'
    +'stroke-linecap:round;stroke-linejoin:round}'
    +'html.theme-dark .zscsearch{color:#a9a9b0}'
    +'.zscsearchbar{position:fixed;top:calc(env(safe-area-inset-top,0px) + 8px);left:10px;z-index:55}'
    +'.zscsearch.on{color:#111111}'
    +'html.theme-dark .zscsearch.on{color:#ffffff}';
  document.head.appendChild(css);

  function bar(){
    var nav=document.createElement('nav');
    nav.className='zscnav';
    nav.innerHTML=TABS.map(function(t){
      var on=(here===t[0])||(here==='index.html'&&t[0]==='matches.html');
      return '<a href="'+t[0]+'"'+(on?' class="on" aria-current="page"':'')+'>'
        +'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+t[2]+'"/></svg>'
        +'<span>'+t[1]+'</span></a>';
    }).join('');
    document.body.appendChild(nav);
  }
  /* the header's search button: last child in a right-to-left flex row, so it lands on the left */
  function searchBtn(){
    if(window.ZSC_NO_SEARCH)return;   /* a page that asks for no magnifier gets none */
    var hosts=['.top','.thero .bar','.chero .bar','.bar'],top=null;
    for(var i=0;i<hosts.length;i++){var el=document.querySelector(hosts[i]);if(el){top=el;break}}
    if(!top){
      /* a page with no header of its own gets no button: it used to float at the top left,
         which is exactly where the chips row sits on the standings and competition pages.
         Those pages carry the app's own search, and a floating icon over the chips reads as
         a stray control on top of them. */
      return;
    }
    if(top.querySelector('.zscsearch'))return;
    var a=document.createElement('a');
    a.className='zscsearch'+(here==='search.html'?' on':'');
    a.href='search.html';
    a.setAttribute('aria-label','بحث');
    a.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+SEARCH+'"/></svg>';
    top.appendChild(a);
  }
  function add(){
    if(!document.body)return;
    bar();searchBtn();
    /* some pages draw their header after the data arrives (the player page builds its own) */
    var n=0,t=setInterval(function(){searchBtn();if(++n>60)clearInterval(t)},500);
    try{new MutationObserver(searchBtn).observe(document.body,{childList:true,subtree:true})}catch(e){}
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',add);else add();
})();
