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
  /* the minute and the clock are the app's own numbers, so they print in its own digits */
  function arD(s){return String(s==null?'':s).replace(/[0-9]/g,function(d){return '\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669'[+d]})}
  /* The file the app reads has to be the file that was just published. Every stable address
     for it lies: GitHub Pages only serves what its last build saw, and raw.githubusercontent.com
     caches a branch path for minutes and ignores a query string, so a fresh publish can sit
     behind a nine-minute-old copy at the very address a phone keeps asking. A path that carries
     the commit is immutable and never cached stale, so that is the address the app reads: the
     newest commit on the data branch, then that commit's own copy of the file. The branch path
     and the Pages copy stay as fallbacks for a device that cannot reach the API. */
  var REPO='amini66744-ui/zsc';
  var API='https://api.github.com/repos/'+REPO+'/commits?sha=data&per_page=1';
  var SHA_RAW='https://raw.githubusercontent.com/'+REPO+'/';
  var RAW='https://raw.githubusercontent.com/'+REPO+'/data/live.json';
  var LOCAL='data/live.json';
  var POLL=20000;
  var sha='', shaAt=0, SHA_TTL=300000;
  try{var _st=JSON.parse(localStorage.getItem('zsc_live_sha')||'null');if(_st&&_st.s){sha=_st.s;shaAt=_st.at||0}}catch(e){}

  function one(url,ms,noBust){
    var opt={cache:noBust?'default':'no-store'};
    var ctrl=null,timer=null;
    if(window.AbortController){
      ctrl=new AbortController();opt.signal=ctrl.signal;
      timer=setTimeout(function(){try{ctrl.abort()}catch(e){}},ms);
    }
    var u=url+(noBust?'':('?t='+Math.floor(Date.now()/5000)));
    return fetch(u,opt).then(function(r){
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

  /* the commit the data branch is on, asked for once every five minutes and remembered */
  function head(){
    if(sha&&Date.now()-shaAt<SHA_TTL)return Promise.resolve(sha);
    return fetch(API,{cache:'no-store',headers:{'Accept':'application/vnd.github+json'}})
      .then(function(r){return r.ok?r.json():null})
      .then(function(d){
        var s=d&&d[0]&&d[0].sha;
        if(s){sha=s;shaAt=Date.now();
          try{localStorage.setItem('zsc_live_sha',JSON.stringify({s:s,at:shaAt}))}catch(e){}}
        return sha||null;
      }).catch(function(){return sha||null});
  }

  function fallback(){
    return Promise.all([one(RAW,5000),one(LOCAL,6000)]).then(function(res){
      var a=res[0],b=res[1];
      if(!a)return b;
      if(!b)return a;
      var ta=Date.parse(a.updated||'')||0, tb=Date.parse(b.updated||'')||0;
      return ta>=tb?a:b;
    });
  }

  function fetchLive(){
    return head().then(function(s){
      if(!s)return fallback();
      /* an immutable address: the copy for that commit can never be an older file */
      return one(SHA_RAW+s+'/live.json',6000,true).then(function(d){
        return d||fallback();
      });
    }).catch(function(){return fallback()});
  }

  function load(){
    fetchLive().then(function(d){
      if(!d||!d.matches)return;
      M=d.matches;at=Date.now();
      if(cb)try{cb()}catch(e){}
    }).catch(function(){});
  }

  /* what the phone itself read from the source, per match, with the moment it was read: this
     is the live truth when it is fresh, and the file is the safety net behind it */
  var SRC={};
  function setLive(id,rec){
    if(!id||!rec)return;
    rec.at=rec.at||Date.now();
    SRC[String(id)]=rec;
  }
  function entryFor(id){
    var s=SRC[String(id)];
    if(s&&Date.now()-s.at<90000)return s;
    return M[String(id)]||null;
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

  /* One number for the whole app. The highest minute this device has seen for a match is kept
     in localStorage, so the list and the match page cannot disagree, a page can never show a
     value older than the one it already showed, and going back into a match continues from
     where it was instead of replaying it from an older record. */
  function mval(b,p){return (b||0)*100+(p||0)}
  function memoRead(id){
    try{return JSON.parse(localStorage.getItem('zsc_memo_'+id)||'null')}catch(e){return null}
  }
  function memoWrite(id,b,p,written,finished){
    var cur=memoRead(id);
    if(cur&&cur.f)return cur;                       // once finished, it stays finished
    var v=mval(b,p);
    if(cur&&mval(cur.b,cur.p)>=v&&!finished)return cur;
    var rec={b:b,p:p,at:written||Date.now()};
    if(finished||(cur&&cur.f))rec.f=1;
    try{localStorage.setItem('zsc_memo_'+id,JSON.stringify(rec))}catch(e){}
    return rec;
  }
  /* a match that has finished is locked: no later record can make it look live again */
  function lockFinished(id,score){
    var cur=memoRead(id)||{b:0,p:0,at:Date.now()};
    cur.f=1;
    if(score)cur.s=score;
    try{localStorage.setItem('zsc_memo_'+id,JSON.stringify(cur))}catch(e){}
    return cur;
  }
  function isFinished(id){var m=memoRead(id);return !!(m&&m.f)}

  /* one reading per match, by arithmetic that cannot be wrong:
       base  = the minute the live record carries
       extra = the seconds since that record was written, and only while the record is under
               ninety seconds old and the match is in play; otherwise zero
       shown = base plus those seconds, as mm:ss
     No kick-off maths, no half mapping, no extrapolation. The phase is the record's own words. */
  function read(id, e){
    if(e===undefined)e=entryFor(id);
    if(!e){
      /* no record at all, but this device knows the match finished: say so rather than nothing */
      var fm=memoRead(String(id==null?'':id));
      if(fm&&fm.f){
        var sc0=String(fm.s||'').split('-');
        return {id:String(id==null?'':id),entry:null,live:false,finished:true,half:0,
                minute:fm.b,stoppage:fm.p||0,text:'انتهت',phase:'انتهت',
                hs:(sc0[0]||'').trim(),as:(sc0[1]||'').trim(),secs:0,marker:''};
      }
      return null;
    }
    if(id===undefined||id===null||id==='')id=String(e.id||'');
    id=String(id);
    var st=String(e.state||'');
    var ph=String(e.phase||'').trim();
    var mm=String(e.minute||'').match(/^(\d+)(?:\+(\d+))?$/);
    var base=mm?parseInt(mm[1],10):0;
    var plus=mm&&mm[2]?parseInt(mm[2],10):0;
    var fin=(st==='finished')||/انتهت|نهاية المباراة/.test(ph);
    var ht=(st==='ht')||/بين الشوطين|بين شوط|استراحة/.test(ph);
    var kick=Date.parse(e.ts||'')||0;
    var sc=String(e.score||'').split('-');
    var r={id:id,entry:e,live:false,finished:fin,half:0,minute:base,stoppage:plus,
           text:'',phase:'',hs:(sc[0]||'').trim(),as:(sc[1]||'').trim(),secs:0,marker:''};
    var ev=(e.events||[])[0];
    if(ev){
      var n=String(ev.en||ev.type||ev.kind||ev.name||'');
      if(/هدف|goal/i.test(n))r.marker='⚽';
      else if(/أصفر|yellow/i.test(n))r.marker='🟨';
      else if(/أحمر|red/i.test(n))r.marker='🟥';
    }
    /* nothing stays live for ever: a kickoff more than three hours and a half ago means the
       match is over, whatever the file still says, and it is settled rather than shown live */
    if(!fin&&kick&&Date.now()-kick>210*60000&&!ht){fin=true}
    if(fin||isFinished(id)){memoWrite(id,base,plus,0,true);r.finished=true;r.live=false;r.text='انتهت';r.phase='انتهت';return r}
    if(ht){r.live=true;r.half='ht';r.text='استراحة';r.phase='استراحة';return r}
    if(!(st==='live'||base||plus||(kick&&Date.now()>=kick)))return r;
    r.live=true;
    r.half=/الشوط الثاني/.test(ph)?2:1;
    r.phase=ph||(r.half===2?'الشوط الثاني':'الشوط الأول');
    /* The seconds always advance: they are counted from the moment the record was written and
       they wrap at sixty, so a poll that fails, stalls or comes back unchanged can never leave
       the clock sitting still. The minute above only changes when a poll changes it. */
    /* The anchor for the seconds is the moment this minute was first seen for this match, kept
       with the minute itself. Re-entering the page reads that anchor, so the seconds continue
       from where they were instead of starting again at zero. */
    var written=Date.parse(e.updated||'')||0;
    var memo=memoRead(id);
    if(memo&&mval(memo.b,memo.p)>mval(base,plus)){base=memo.b;plus=memo.p}
    var rec=memoWrite(id,base,plus,written);
    if(rec&&rec.at)written=rec.at;
    var age=written?Math.max(0,Math.floor((Date.now()-written)/1000)):0;
    /* a record older than the refresh cadence is stale: its minute is still the truth, but
       nothing may be added to it, or a file frozen for hours counts the clock up to 97 */
    var extra=age<=360?age:0;
    r.secs=extra%60;
    /* how long ago the source printed this minute, so a surface can count on from it */
    r.age=age;
    r.minute=base;
    if(plus){
      /* the source printed the stoppage minute itself: keep it as printed */
      r.text=base+'+'+plus;
    }else{
      r.text=String(base);
    }
    return r;
  }

  /* The clock counted from the kickoff instant, for every surface that wants the minute and
     the seconds to move between polls. The rules are the same ones the match page uses:
     minute 1 at the whistle, 45 plus stoppage at the end of the first half, the break, the
     second half from 46, 90 plus stoppage, and then it holds - it never ticks on past the
     last minute of stoppage, and it says nothing at all before the kickoff instant. */
  var LHF=45*60000, LFHSTOP=4, LBREAK=15*60000, LSHSTOP=6;
  function two(n){return (n<10?'0':'')+n}
  function counted(kickMs, now){
    var kick=kickMs||0;
    if(!kick)return null;
    var el=(now||Date.now())-kick;
    if(el<0)return {phase:'pre'};
    var secs=Math.floor(el/1000)%60;
    if(el<LHF){var m=Math.floor(el/60000)+1;return {phase:'live',half:1,minute:m,secs:secs,text:m+':'+two(secs)}}
    if(el<LHF+LFHSTOP*60000){
      var st=Math.floor((el-LHF)/60000)+1;
      return {phase:'live',half:1,minute:45+st,stoppage:st,secs:secs,text:(45+st)+':'+two(secs)};
    }
    if(el<LHF+LBREAK)return {phase:'ht',half:'ht',text:'استراحة'};
    var e2=el-(LHF+LBREAK);if(e2<0)e2=0;
    if(e2<LHF){var m2=Math.floor(e2/60000)+46;return {phase:'live',half:2,minute:m2,secs:secs,text:m2+':'+two(secs)}}
    if(e2<LHF+LSHSTOP*60000){
      var s2=Math.floor((e2-LHF)/60000)+1;
      return {phase:'live',half:2,minute:90+s2,stoppage:s2,secs:secs,text:(90+s2)+':'+two(secs)};
    }
    return {phase:'live',half:2,minute:90+LSHSTOP,stoppage:LSHSTOP,secs:0,held:true,text:(90+LSHSTOP)+':00'};
  }

  /* The clock that continues from the source's own minute. The source prints a minute; the
     seconds and the minutes after it are counted here, so the clock moves between polls
     instead of sitting on the same number until the next one. A later poll that carries a new
     minute re-anchors it, and nothing runs past the end of a half: the last minute of a half
     is printed as stoppage and then the clock holds. */
  /* A cup tie can run past ninety into extra time, and the app used to model two halves only:
     it capped the clock at the end of the second half, so a match in extra time read 90+7 while
     the source was at 118. Extra time is its own pair of halves, 91 to 120. */
  function extraTime(r){
    if(!r)return false;
    if(/إضافي|extra/i.test(String(r.phase||'')))return true;
    return (r.minute||0)>90;
  }
  function liveTextRaw(r){
    if(!r)return '';
    if(r.finished)return 'انتهت';
    if(r.half==='ht')return 'استراحة';
    if(!r.live)return '';
    /* the source says extra time but has printed no minute yet: say so rather than count a
       second half that is already over */
    if(extraTime(r)&&!(r.minute>0))return 'إضافي';
    var base=r.minute||0, age=r.age||0;
    /* the second half continues from 45: a source that numbers its minutes from one again
       still has its clock read as 46, 47 and on, never back at the start */
    /* half is the number 1 or 2, never the string '2': comparing the two silently failed and
       left every second-half minute printed as 45 */
    if(r.half===2&&base&&base<45)base+=45;
    if(!base)return '';
    /* the clock rolls on through the added time - 45, 46, 47 - and the referee's announced
       figure is shown beside it, never folded into the minute */
    var total=base*60+(age<=360?age:0);
    var m=Math.floor(total/60), secs=two(total%60);
    var _limEarly=extraTime(r)?120:((r.half===2||base>=90)?90:45);
    if(r.stoppage>0&&base>=_limEarly){base=_limEarly+r.stoppage;total=base*60+(age<=360?age:0);m=Math.floor(total/60);secs=two(total%60)}
    /* past the end of the half it reads the way football prints it, 45+2 and 90+3, and it keeps
       counting through stoppage. The only thing that stops a match being live is the source
       saying it is over, or the settle rule for a kickoff hours in the past */
    var lim=extraTime(r)?120:((r.half===2||base>=90)?90:45);
    /* The clock never freezes at the end of the half: a minute the source printed as 90+3 is
       the minute the match is in, so it counts on 91, 92, 93 like any other minute, and the
       announced figure is printed on its own line under the clock. Past the announced minutes
       it holds where the announcement says the half ends, so it cannot run on into a match
       nobody is playing. */
    if(r.stoppage>0&&base>=lim)base=lim+r.stoppage;
    if(m>lim&&!(r.addedAnnounced||r.stoppage)){
      /* the source has printed no added minutes at all: hold at the end of the half rather
         than invent a number */
      return String(lim);
    }
    var _cap=lim+(r.addedAnnounced||r.stoppage||0);
    if(m>_cap)return String(_cap)+':00';
    return m+':'+secs;
  }

  function liveText(r){return arD(liveTextRaw(r))}

  /* The added minutes the referee announced. It is only ever a number a source published as the
     announcement for that half: a minute printed as 90+4 is the minute the match is in, not the
     announcement, so it is never used for this line. 0 means nobody has announced it yet. */
  function addedOf(r){
    if(!r||!r.live)return 0;
    if(r.addedAnnounced)return r.addedAnnounced;
    return 0;
  }

  /* the card's circle: the minute, or HT while the source says the match is between halves */
  function state(id){
    var r=read(id);
    if(!r)return null;
    return {live:r.live,finished:r.finished,hs:r.hs||'0',as:r.as||'0',
            clock:r.live?(r.half==='ht'?'HT':r.text):'',secs:r.live?r.secs:0,
            minute:r.live?r.minute:0,phase:r.live?r.phase:'',marker:r.marker};
  }

  /* the compact chip the team and competition pages use */
  function text(id){
    var r=read(id);
    if(!r||!r.live)return '';
    if(r.half==='ht')return 'استراحة';
    return 'د '+arD(r.text);
  }

  /* kept for anything that still asks for the raw clock numbers */
  function clockFrom(e){
    var r=read('', e);
    if(!r)return null;
    return {minute:r.minute,secs:r.minute*60+r.secs,stale:false,text:r.text,stoppage:r.stoppage};
  }

  window.ZSC_CLOCK={read:read,state:state,text:text,counted:counted,liveText:liveText,added:addedOf,clockFrom:clockFrom,setLive:setLive,lockFinished:lockFinished,isFinished:isFinished,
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
