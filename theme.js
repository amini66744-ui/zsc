/* The theme is one class on <html>, set before the first paint by the inline head script.
   These helpers let the app switch it on the page that is already open, and follow a change
   made anywhere else (another page, or the shell). */
(function(){
  function apply(m){
    var d=document.documentElement;
    if(m==='dark'){d.classList.add('theme-dark')}else{d.classList.remove('theme-dark')}
    try{d.style.colorScheme=(m==='dark'?'dark':'light')}catch(e){}
  }
  window.ZSC_SET_THEME=function(m){
    m=(String(m||'').toLowerCase()==='dark')?'dark':'light';
    try{localStorage.setItem('zsc-theme',m)}catch(e){}
    apply(m);
    return m;
  };
  window.ZSC_GET_THEME=function(){
    return document.documentElement.classList.contains('theme-dark')?'dark':'light';
  };
  window.addEventListener('storage',function(e){
    if(e.key==='zsc-theme'&&e.newValue)apply(e.newValue);
  });
})();
