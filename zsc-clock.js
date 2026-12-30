/* One place decides the clock, the half and what a surface may show, so the card and the
   match page can never disagree.

   The rules, every one of them read off what the source printed for this match:
   - the half comes from the source's phase words. A minute past 45 is stoppage in the first
     half, never halftime: halftime is printed only when the source says the match stopped
     between the halves.
   - the end of a half is printed as stoppage, 45+1 / 45+2 / 90+3, never as 46 or 91.
   - the score and the phase come from data/live.json alone. The match page reads the source
     page too, but only to correct the clock when the file is stale or missing, never the
     score.
   - the live file is read from the repository copy first, because Pages serves whatever its
     last build saw; the Pages copy answers when that is blocked. Both surfaces read the same
     file, so both show the same score at the same second.
*/
(function(){
  var M={}, at=0, cb=null, started=false;
  var RAW='https://raw.githubusercontent.com/amini66744-ui/zsc/main/data/live.json';
  var LOCAL='data/live.json';
  var POLL=20000;

  function fetchLive(){
    /* two copies of the same file: the Pages build and the repository copy. Neither is fast
       - Pages only serves what its last build saw, and the raw copy is cached for five
       minutes - so read both and keep whichever carries the later stamp. */
    var bust='?t='+Math.floor(Date.now()/5000);
    function one(url,ms){
      var opt={cache:'no-store'};
      var ctrl=null,timer=null;
      if(window.AbortController){
        ctrl=new AbortController();opt.signal=ctrl.signal;
        timer=setTimeout(function(){try{ctrl.abort()}catch(e){}},ms);
      }
      return fetch(url+bust,opt).then(function(r){
        if(timer)clearTimeout(timer);
        if(!r.ok)throw 0;
        return r.json();
      }).then(function(d){
        return (d&&d.matches)?d:null;
      }).catch(function(){
        if(timer)clearTimeout(timer);
        return null;
      });
    }
    return Promise.all([one(RAW,5000),one(LOCAL,6000)]).then(function(res){
      var a=res[0],b=res[1];
      if(!a)return b;
      if(!b)return a;
      var ta=Date.parse(a.updated||'')||0, tb=Date.parse(b.updated||'')||0;
      return ta>=tb?a:b;
    });
  }

  function load(){
    fetchLive().then(function(d){
      if(!d||!d.matches)return;
      M=d.matches;at=Date.now();
      if(cb)try{cb()}catch(e){}
    }).catch(function(){});
  }

  function num(v){
    var m=String(v==null?'':v).match(/\d+/);
    return m?parseInt(m[0],10):0;
  }

  /* the source's own phase words -> 1, 2, 'ht', 'ft', or 0 when it said nothing */
  function halfOf(e){
    var ph=String((e&&e.phase)||'');
    if(/بين الشوطين|بين شوط|استراحة/.test(ph))return 'ht';
    if(/انتهت|نهاية المباراة/.test(ph))return 'ft';
    if(/الشوط الثاني|شوط ثان/.test(ph))return 2;
    if(/الشوط الأول|شوط أول/.test(ph))return 1;
    return 0;
  }

  /* the seconds inside the source's current minute are counted from the moment that minute
     first appeared, and kept per match, so a twenty-second file refresh does not restart the
     count and both surfaces read the same anchor */
  function anchor(id, base, written, half){
    var key='zsc_anchor_'+id+'_'+(half||''), now=Date.now(), cur=null;
    try{cur=JSON.parse(localStorage.getItem(key)||'null')}catch(e){}
    if(!cur||String(cur.m)!==String(base)||now-cur.at>900000||cur.at>now+120000){
      cur={m:String(base),at:(written&&written<=now+120000)?written:now};
      try{localStorage.setItem(key,JSON.stringify(cur))}catch(e){}
    }
    return cur;
  }

  /* one reading per match: everything a surface needs, already decided */
  function read(id, e){
    if(e===undefined)e=M[String(id==null?'':id)];
    if(!e)return null;
    if(id===undefined||id===null||id==='')id=String(e.id||'');
    id=String(id);
    var now=Date.now();
    var h=halfOf(e), st=String(e.state||''), base=num(e.minute);
    /* the source stops the match at the break and drops its phase words; its stopped state is
       then the only thing that says so. The phase words still win when both are present. */
    if(st==='ht'&&h!=='ft'&&h!==1&&h!==2)h='ht';
    var fin=(st==='finished')||h==='ft';
    var kick=Date.parse(e.ts||'')||0;
    var started=fin||h===1||h===2||h==='ht'||st==='live'||st==='ht'||(kick&&now>=kick);
    var sc=String(e.score||'').split('-');
    var r={id:id,entry:e,live:!!started&&!fin,finished:fin,half:h,minute:base,stoppage:0,
           text:'',phase:'',hs:(sc[0]||'').trim(),as:(sc[1]||'').trim(),secs:0,marker:''};
    var ev=(e.events||[])[0];
    if(ev){
      var n=String(ev.en||ev.type||ev.kind||ev.name||'');
      if(/هدف|goal/i.test(n))r.marker='⚽';
      else if(/أصفر|yellow/i.test(n))r.marker='🟨';
      else if(/أحمر|red/i.test(n))r.marker='🟥';
    }
    if(fin){r.text='انتهت';r.phase='انتهت المباراة';return r}
    if(h==='ht'){r.text='استراحة';r.phase='استراحة';return r}
    if(!started)return r;
    r.phase=(h===2?'الشوط الثاني':'الشوط الأول');
    if(base){
      var edge=(h===2)?90:(h===1?45:(base>=90?90:(base>=45?45:0)));
      var a=anchor(id, base, Date.parse(e.updated||'')||0, h);
      var secs=Math.max(0,Math.floor((now-a.at)/1000));
      r.secs=secs%60;
      if(edge&&base>=edge){
        /* the source sits on 45 or 90 while the half runs out: that is stoppage, and it is
           printed as 45+1, 45+2, 90+3 - never as 46 or 91 */
        var k=(base>edge?base-edge:0)+Math.floor(secs/60);
        if(k>9)k=9;
        r.minute=edge;r.stoppage=k;
        r.text=k?(edge+'+'+k):String(edge);
      }else{
        var roll=Math.min(Math.floor(secs/60),2);
        r.minute=base+roll;
        r.text=String(r.minute);
      }
    }
    return r;
  }

  /* the card's circle: the minute, or HT while the source says the match is between halves */
  function state(id){
    var r=read(id);
    if(!r)return null;
    return {live:r.live,finished:r.finished,hs:r.hs||'0',as:r.as||'0',
            clock:r.live?(r.half==='ht'?'HT':r.text):'',phase:r.live?r.phase:'',marker:r.marker};
  }

  /* the compact chip the team and competition pages use */
  function text(id){
    var r=read(id);
    if(!r||!r.live)return '';
    if(r.half==='ht')return 'استراحة';
    return 'د '+r.text;
  }

  /* kept for anything that still asks for the raw clock numbers */
  function clockFrom(e){
    var r=read('', e);
    if(!r)return null;
    return {minute:r.minute,secs:r.minute*60+r.secs,stale:false,text:r.text,stoppage:r.stoppage};
  }

  window.ZSC_CLOCK={read:read,state:state,text:text,clockFrom:clockFrom,
    fetchLive:fetchLive,
    entry:function(id){return M[String(id==null?'':id)]||null},
    all:function(){return M},
    updated:function(){return at},
    refresh:load,
    start:function(fn){
      cb=fn;load();
      if(started)return;
      started=true;
      setInterval(load,POLL);
      document.addEventListener('visibilitychange',function(){if(!document.hidden)load()});
    }
  };
})();
