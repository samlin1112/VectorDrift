/* Keep the 1280x720 game canvas in a correct 16:9 letterbox on any viewport
   or device pixel ratio (pygbag's default template can squash it at odd DPRs). */
(function () {
  var AR = 16 / 9;
  var applying = false;

  function fit() {
    if (applying) return;
    var c = document.getElementById('canvas');
    if (!c) return;
    var w = Math.min(window.innerWidth, window.innerHeight * AR);
    var h = w / AR;
    var left = (window.innerWidth - w) / 2;
    var top = (window.innerHeight - h) / 2;
    var wpx = w + 'px', hpx = h + 'px';
    if (c.style.width === wpx && c.style.height === hpx &&
        c.style.left === left + 'px' && c.style.top === top + 'px') return;
    applying = true;
    c.style.position = 'absolute';
    c.style.left = left + 'px';
    c.style.top = top + 'px';
    c.style.right = 'auto';
    c.style.bottom = 'auto';
    c.style.width = wpx;
    c.style.height = hpx;
    applying = false;
  }

  window.addEventListener('resize', fit);
  var obs = new MutationObserver(fit);
  function watch() {
    var c = document.getElementById('canvas');
    if (c) obs.observe(c, { attributes: true, attributeFilter: ['style'] });
  }
  watch();
  window.addEventListener('load', watch);
  fit();
})();
