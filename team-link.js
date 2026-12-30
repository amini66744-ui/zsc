/* A tap on a club crest anywhere in the app opens that club's page. The crest is marked with
   data-team (the club name) and data-crest (its crest url); the capture listener runs first so
   the row's own link (a match, a table) does not win. */
(function(){
  document.addEventListener('click', function(e){
    var el = e.target && e.target.closest ? e.target.closest('[data-team]') : null;
    if (!el) return;
    var n = el.getAttribute('data-team');
    if (!n) return;
    e.preventDefault();
    e.stopPropagation();
    var c = el.getAttribute('data-crest') || '';
    location.href = 'team.html?t=' + encodeURIComponent(n) + (c ? '&cr=' + encodeURIComponent(c) : '');
  }, true);
})();
