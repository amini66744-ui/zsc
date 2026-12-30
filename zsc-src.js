/* The source, read straight from the phone. The repository file is only a safety net: GitHub
   serves a build that can be minutes old, so anything that must be live to the second comes
   from the source page itself, fetched through the reader proxy the match page already uses.

   One queue, one request in flight, a gap between requests: a sweep of the live matches never
   opens seven connections at once and never trips the proxy's rate limit. */
(function(){
  var J='https://r.jina.ai/';
  var GAP=3000, TMO=9000;
  var CACHE={};          // mid -> {at, rec}
  var queue=[], busy=false, last=0;
  var waiters=[];

  function read(html, mid){
    if(!html)return null;
    var hs=html.match(new RegExp('id="home-score-'+mid+'"[^>]*>([^<]*)<'));
    var as_=html.match(new RegExp('id="away-score-'+mid+'"[^>]*>([^<]*)<'));
    if(!hs||!as_)return null;
    var mn=html.match(/data-minutes="([^"]*)"/);
    var st=html.match(new RegExp('id="result-detail-status-'+mid+'"[^>]*>([^<]*)<'));
    var det=html.match(/id="detail[^"]*"[^>]*class="([^"]*)"/)||html.match(/class="([^"]*)"[^>]*id="detail/);
    var cls=det?det[1]:'';
    var state=/full-match/.test(cls)?'finished':(/stopped-match/.test(cls)?'ht':(/live-match/.test(cls)?'live':''));
    var a=String(hs[1]).replace(/<[^>]*>/g,'').trim(), b=String(as_[1]).replace(/<[^>]*>/g,'').trim();
    if(!/^\d+$/.test(a)||!/^\d+$/.test(b))return null;
    return {id:String(mid), score:a+' - '+b,
            minute:mn?mn[1]:'',
            phase:st?String(st[1]).replace(/<[^>]*>/g,'').replace(/\s+/g,' ').trim():'',
            state:state, at:Date.now()};
  }

  function one(mid){
    var url=J+'https://www.ysscores.com/ar/match/'+mid+'/x';
    var opt={cache:'no-store',headers:{'X-Return-Format':'html','X-No-Cache':'true'}};
    var ctrl=null,timer=null;
    if(window.AbortController){
      ctrl=new AbortController();opt.signal=ctrl.signal;
      timer=setTimeout(function(){try{ctrl.abort()}catch(e){}},TMO);
    }
    return fetch(url,opt).then(function(r){
      if(timer)clearTimeout(timer);
      if(!r.ok)throw new Error('http '+r.status);
      return r.text();
    }).then(function(txt){
      var rec=read(txt,mid);
      if(!rec)throw new Error('unparsed');
      CACHE[mid]=rec;
      if(window.ZSC_CLOCK&&ZSC_CLOCK.setLive)ZSC_CLOCK.setLive(mid,rec);
      return rec;
    }).catch(function(e){
      if(timer)clearTimeout(timer);
      if(window.console&&console.log)console.log('zsc-src',mid,e&&e.message);
      return null;
    });
  }

  function drain(){
    if(busy||!queue.length)return;
    var now=Date.now(), wait=Math.max(0,GAP-(now-last));
    busy=true;
    setTimeout(function(){
      var mid=queue.shift();
      last=Date.now();
      one(mid).then(function(rec){
        busy=false;
        for(var i=0;i<waiters.length;i++){try{waiters[i](mid,rec)}catch(e){}}
        drain();
      });
    },wait);
  }

  function sweep(ids){
    for(var i=0;i<ids.length;i++){
      var id=String(ids[i]);
      if(queue.indexOf(id)<0)queue.push(id);
    }
    drain();
  }

  function get(mid){
    var c=CACHE[String(mid)];
    return (c&&Date.now()-c.at<90000)?c:null;
  }

  window.ZSC_SRC={sweep:sweep,get:get,read:read,onUpdate:function(fn){waiters.push(fn)},
    cache:function(){return CACHE},gap:GAP};
})();
