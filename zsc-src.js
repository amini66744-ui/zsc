/* The source, read straight from the phone: livescore's public JSON, one small request for
   every live football match in the world, filtered to the leagues this app carries.

   One poll answers every card at once (about 20 KB), where the old source needed a 267 KB page
   per match. The repository file is still the first paint and still the fallback when a poll
   fails: nothing here can blank a card.

   The ids are different, so data/lsmap.json holds the one-time pairing from our fixture id to
   livescore's Eid. A match with no pair keeps whatever the file says. */
(function(){
  var API='https://prod-public-api.livescore.com/v1/api/app/';
  var PROXY='https://r.jina.ai/';
  var SIDS={'25545':1,'26043':1};      // England, Egypt
  var MAP={}, LIVE={}, at=0, busy=false, waiters=[], fails=0, lastFail=0;

  function loadMap(){
    return fetch('data/lsmap.json?t='+Math.floor(Date.now()/600000),{cache:'no-store'})
      .then(function(r){return r.json()})
      .then(function(d){MAP=(d&&d.pairs)||{};return MAP})
      .catch(function(){return MAP});
  }

  function getJson(url){
    if(window.ZSC_NET&&ZSC_NET.json){
      return ZSC_NET.json(url,{fmt:'text',timeout:8000,tries:2}).then(function(d){
        if(!d)throw new Error('no read');
        if(!d.Stages)throw new Error('shape');
        return d;
      });
    }
    var opt={cache:'no-store',headers:{'X-Return-Format':'text'}};
    return fetch(PROXY+url,opt).then(function(r){
      if(!r.ok)throw new Error('http '+r.status);
      return r.text();
    }).then(function(t){
      var d=JSON.parse(t);
      if(!d||!d.Stages)throw new Error('shape');
      return d;
    });
  }

  /* Eps is the source's own clock: "86'", "90+3'", "HT", "FT". Nothing is computed from it
     beyond splitting the minute from its stoppage part. */
  function rec(e){
    var eps=String(e.Eps||''), score=(e.Tr1!=null?e.Tr1:'')+' - '+(e.Tr2!=null?e.Tr2:'');
    var r={score:score,at:Date.now(),updated:new Date().toISOString(),phase:'',state:'live',minute:''};
    if(/^HT$/i.test(eps)){r.state='ht';r.phase='استراحة';r.minute='45';return r}
    if(/^FT$/i.test(eps)){r.state='finished';r.phase='انتهت';r.minute='90';return r}
    var m=eps.match(/^(\d+)(?:\+(\d+))?/);
    if(m){
      r.minute=m[2]?(m[1]+'+'+m[2]):m[1];
      r.phase=(Number(m[1])>45?'الشوط الثاني':'الشوط الأول');
    }
    return r;
  }

  var SEEN={};        // what this page last saw for a mapped match
  function apply(d){
    LIVE={};
    /* the source files the same competition under a different stage id from one day to the
       next (the English league was 25545 yesterday and 25708 today), so a stage list cannot
       decide what we care about. A match we have a pair for is ours wherever it sits. */
    var WANT={},mid;
    for(mid in MAP)WANT[String(MAP[mid].eid)]=1;
    var st=d.Stages||[], n=0;
    for(var i=0;i<st.length;i++){
      var ev=st[i].Events||[], byStage=!!SIDS[String(st[i].Sid)];
      for(var j=0;j<ev.length;j++){
        var id=String(ev[j].Eid);
        if(byStage||WANT[id])LIVE[id]=ev[j];
      }
    }
    at=Date.now();
    for(var mid in MAP){
      var e=LIVE[String(MAP[mid].eid)];
      if(e){
        var r=rec(e);
        SEEN[mid]=r;
        if(window.ZSC_CLOCK&&ZSC_CLOCK.setLive){ZSC_CLOCK.setLive(mid,r);n++}
        if(r.state==='finished'&&ZSC_CLOCK.lockFinished)ZSC_CLOCK.lockFinished(mid,r.score);
        continue;
      }
      /* a match that was in play and is no longer in the live list has finished: it must show
         its final state, never the older live minute a stale file still carries */
      var prev=SEEN[mid];
      if(prev&&prev.state!=='finished'){
        var fin={score:prev.score,state:'finished',phase:'انتهت',minute:prev.minute,at:Date.now(),updated:new Date().toISOString()};
        SEEN[mid]=fin;
        if(window.ZSC_CLOCK&&ZSC_CLOCK.setLive)ZSC_CLOCK.setLive(mid,fin);
        if(ZSC_CLOCK.lockFinished)ZSC_CLOCK.lockFinished(mid,fin.score);
        n++;
      }
    }
    return n;
  }

  function poll(){
    if(busy)return Promise.resolve(false);
    /* after three dead polls in a row wait a minute: the files stay on screen meanwhile */
    if(fails>=3&&Date.now()-(lastFail||0)<60000)return Promise.resolve(false);
    busy=true;
    return getJson(API+'live/soccer/0?locale=ar&MD=1').then(function(d){
      busy=false;fails=0;
      apply(d);
      for(var i=0;i<waiters.length;i++){try{waiters[i]()}catch(e){}}
      return true;
    }).catch(function(e){
      busy=false;fails++;lastFail=Date.now();
      if(window.console&&console.log)console.log('zsc-src poll failed',e&&e.message,'fails',fails);
      return false;
    });
  }

  /* the list asks for a sweep; one poll answers every card, so the ids only say whether
     anything is worth fetching at all */
  function sweep(ids){
    if(!ids||!ids.length)return Promise.resolve(false);
    if(at&&Date.now()-at<10000)return Promise.resolve(true);
    return poll();
  }

  window.ZSC_SRC={sweep:sweep,poll:poll,loadMap:loadMap,onUpdate:function(fn){waiters.push(fn)},
    map:function(){return MAP},live:function(){return LIVE},at:function(){return at},
    fails:function(){return fails}};
})();
