/* The back control walks the app's own trail of screens, and it never leaves the app on its way.
   It used to call the shell's ZSC.close() first, which shut the app down: tapping the arrow on
   the standings page took him out of the app instead of back a screen. Now every page records
   itself on a short in-app stack, and back pops that stack with location.replace, so the arrow
   can only ever land on a page of this site. The shell is asked to close the app in exactly one
   case: the home screen itself, with nothing at all behind it. */
(function(){
  var SKEY='zsc-stack', MAX=30;
  function stack(){
    try{var a=JSON.parse(sessionStorage.getItem(SKEY)||'[]');
      return Object.prototype.toString.call(a)==='[object Array]'?a:[]}catch(e){return []}
  }
  function save(a){try{sessionStorage.setItem(SKEY,JSON.stringify(a.slice(-MAX)))}catch(e){}}
  function here(){return location.pathname+location.search}
  function key(u){return String(u||'').split('#')[0].split('?')[0]}
  function file(){return (location.pathname.split('/').pop()||'')}
  var ROOT={'matches.html':'news.html','live.html':'matches.html','standings.html':'matches.html',
            'news.html':'news.html','index.html':'news.html','competition.html':'matches.html',
            'pitch.html':'matches.html','player.html':'matches.html','team.html':'matches.html',
            'comp.html':'matches.html','match.html':'matches.html','search.html':'matches.html',
            'rights.html':'matches.html'};

  /* record this screen; a page opened twice in a row keeps one entry */
  var cur=here(), k=key(cur), st=stack();
  while(st.length&&key(st[st.length-1])===k) st.pop();
  st.push(cur); save(st);

  /* a gesture or hardware back moves the trail too, so the next tap is not one screen behind */
  window.addEventListener('popstate',function(){
    var kk=key(here()), a=stack();
    while(a.length&&key(a[a.length-1])===kk) a.pop();
    if(key(here())!==kk) a.push(here());
    save(a);
  });

  /* nothing behind, and this is the home screen: the only place the app itself may close */
  function rootFallback(){
    var f=window.ZSC_BACK_FALLBACK||ROOT[file()]||'matches.html';
    if(f===file()){try{if(window.ZSC&&ZSC.close){ZSC.close();return}}catch(e){}}
    location.replace(f);
  }
  window.ZSC_ROOT_BACK=rootFallback;

  window.ZSC_GO_BACK=function(ownFallback){
    var a=stack(), kk=key(here());
    while(a.length&&key(a[a.length-1])===kk) a.pop();
    if(a.length){
      var prev=a.pop(); save(a);
      location.replace(prev);
      return true;
    }
    save(a);
    (ownFallback||rootFallback)();
    return false;
  };
  window.ZSC_BACK=window.ZSC_BACK||window.ZSC_GO_BACK;
})();
