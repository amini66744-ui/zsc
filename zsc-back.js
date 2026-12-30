/* The back control walks real history.
   The app's arrow used to jump to a fixed page (and the Android WebView sends no referrer,
   so the referrer check never matched): from المباريات it always landed on matches.html
   instead of the page the user came from. Every page now records how deep it sits in this
   tab's history, so back pops the actual previous page however many levels deep, and only
   falls back to a sensible root when there is nothing behind. */
(function(){
  var DEPTH='zsc-depth', PATH='zsc-path';
  function get(k){try{return sessionStorage.getItem(k)}catch(e){return null}}
  function set(k,v){try{sessionStorage.setItem(k,v)}catch(e){}}
  var here=location.pathname+location.search;
  var st=null; try{st=history.state}catch(e){}
  var d;
  if(st&&st.zscDepth){ d=st.zscDepth; }
  else {
    var pd=parseInt(get(DEPTH)||'0',10)||0, pp=get(PATH)||'';
    d=(pp&&pp!==here)?pd+1:(pd||1);
    try{history.replaceState({zscDepth:d},'')}catch(e){}
  }
  set(DEPTH,String(d)); set(PATH,here);
  window.addEventListener('popstate',function(e){
    var s=e.state&&e.state.zscDepth;
    if(s){ set(DEPTH,String(s)); set(PATH,location.pathname+location.search); }
  });
  var ROOT={'matches.html':'news.html','live.html':'matches.html','standings.html':'matches.html',
            'news.html':'news.html','index.html':'news.html','competition.html':'matches.html',
            'pitch.html':'matches.html','player.html':'matches.html','team.html':'matches.html',
            'comp.html':'matches.html','match.html':'matches.html'};
  function rootFallback(){
    var f=window.ZSC_BACK_FALLBACK||ROOT[(location.pathname.split('/').pop()||'')]||'matches.html';
    location.replace(f);
  }
  window.ZSC_GO_BACK=function(ownFallback){
    var depth=parseInt(get(DEPTH)||'0',10)||0;
    if(depth>1){
      var before=location.href;
      try{history.back()}catch(e){}
      setTimeout(function(){
        if(location.href===before){ set(DEPTH,String(depth)); (ownFallback||rootFallback)(); }
      },700);
      return true;
    }
    (ownFallback||rootFallback)();
    return false;
  };
  window.ZSC_BACK=window.ZSC_BACK||window.ZSC_GO_BACK;
})();
