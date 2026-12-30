/* A match that has started shows the clock where its kick-off time used to be, so the card
   does not jump and he is not reading a time that has already passed. The live state comes
   from the same file the live screen reads. */
(function(){
  var M={}, at=0, cb=null, started=false;
  function load(){
    fetch('data/live.json?t='+Math.floor(Date.now()/15000),{cache:'no-store'})
      .then(function(r){return r.json()})
      .then(function(d){M=(d&&d.matches)||{};at=Date.now();if(cb)try{cb()}catch(e){}})
      .catch(function(){});
  }
  function text(id){
    var e=M[String(id||'')];
    if(!e)return '';
    if(e.state==='ht')return 'بين الشوطين';
    if(e.state!=='live')return '';
    if(e.phase&&/شوطين|بين/.test(e.phase))return 'بين الشوطين';
    if(e.minute&&String(e.minute)!=='0'){
      /* the file's minute is a baseline taken when the file was written, so the card keeps
         counting from it instead of freezing until the next fetch */
      var base=parseInt(e.minute,10);
      var written=Date.parse(e.updated||'')||at;
      var mins=Math.floor((Date.now()-written)/60000);
      var cur=base+mins;
      if(cur<45)return 'د '+(cur+1);
      if(cur<60)return 'بين الشوطين';
      if(cur<105)return 'د '+(cur-14);
      return '90+'+Math.min(cur-104,12);
    }
    var last=(e.events||[])[0];
    if(last&&last.min)return 'د '+last.min;
    try{
      var k=new Date(e.ts).getTime(), m=Math.floor((Date.now()-k)/60000);
      if(m>=0&&m<=140)return 'د '+m;
    }catch(x){}
    return 'مباشر';
  }
  function mins(id, e){
    /* Two different scales: the source's own minute is the match minute (56 means the second
       half), while the time since kick-off is elapsed and has to be mapped to 45+ / 46..90.
       Mixing them is what printed HT on a second-half match. */
    if(e.minute&&String(e.minute)!=='0'){
      var base=parseInt(e.minute,10);
      var written=Date.parse(e.updated||'')||at;
      return {m:base+Math.floor((Date.now()-written)/60000), src:true};
    }
    var k=Date.parse(e.ts||'');
    if(!k)return {m:-1, src:false};
    return {m:Math.floor((Date.now()-k)/60000), src:false};
  }
  function label(m, src){
    if(m<0)return '';
    if(src)return m+"'";
    if(m<45)return 'د '+(m+1);
    if(m<60)return 'HT';
    if(m<105)return 'د '+(m-14);
    return '90+'+Math.min(m-104,12);
  }

  /* One function decides the minute, for the card and for the detail header alike.
     Rule: the source's minute plus the time since the file was written, never extrapolated
     more than 90 seconds ahead, and if the file itself is older than five minutes we stop
     guessing and show the plain source minute. */
  function clockFrom(e){
    if(!e)return null;
    var min=parseInt(e.minute||'0',10)||0;
    var written=Date.parse(e.updated||'')||0;
    var age=written?Math.floor((Date.now()-written)/1000):9999;
    var extra=0;
    if(written&&age<=300)extra=Math.min(age,90);
    if(!written)extra=0;
    var total=min*60+extra;
    return {minute:min+Math.floor(extra/60), secs:total, stale:age>300};
  }
  function state(id){
    var e=M[String(id||'')];
    if(!e)return null;
    var sc=String(e.score||'').split('-');
    var hs=(sc[0]||'').trim(), as_=(sc[1]||'').trim();
    var kick=Date.parse(e.ts||'');
    var started=(e.state==='live'||e.state==='ht'||(kick&&Date.now()>=kick&&e.state!=='finished'));
    var fin=(e.state==='finished');
    var ph=e.phase||'';
    if(/شوطين/.test(ph))ph='بين الشوطين';
    var mark='';
    var ev=(e.events||[])[0];
    if(ev){
      var n=String(ev.type||ev.kind||ev.name||'');
      if(/هدف|goal/i.test(n))mark='⚽';
      else if(/أصفر|yellow/i.test(n))mark='🟨';
      else if(/أحمر|red/i.test(n))mark='🟥';
    }
    var cf=clockFrom(e);
    var mm=started?{m:(cf?cf.minute:-1),src:true}:{m:-1,src:false};
    var half=(e.state==='ht')||/بين الشوطين|استراحة/.test(ph);
    return {live:!!started&&!fin,finished:fin,hs:hs||'0',as:as_||'0',
            clock:fin?'':(half?'HT':(started?label(mm.m,mm.src):'')),
            phase:(started&&!fin)?(half?'استراحة':(ph||'')):'',marker:mark};
  }
  window.ZSC_CLOCK={state:state,clockFrom:clockFrom,
    text:text,
    refresh:load,
    start:function(fn){
      cb=fn;load();
      if(started)return;
      started=true;
      setInterval(load,25000);
      document.addEventListener('visibilitychange',function(){if(!document.hidden)load()});
    }
  };
})();
