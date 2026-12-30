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
    if(e.minute&&String(e.minute)!=='0')return 'د '+e.minute;
    var last=(e.events||[])[0];
    if(last&&last.min)return 'د '+last.min;
    try{
      var k=new Date(e.ts).getTime(), m=Math.floor((Date.now()-k)/60000);
      if(m>=0&&m<=140)return 'د '+m;
    }catch(x){}
    return 'مباشر';
  }
  window.ZSC_CLOCK={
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
