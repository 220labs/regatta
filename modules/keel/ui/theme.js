/* theme.js — the theme before first paint, as the helm council's round-6 page heads set it (helm-ui S10): ?theme=, a
   stored choice (`helm-theme`), else the system's, which it follows while nothing chose. A theme the host already set
   on <html> stands. tokens.css's dark set is keyed on data-theme alone, so every page that takes the foundation runs
   this first (keel's foundation_head). Night (2026-11-21) is the dark set with tokens.css's night layer over it: it
   writes data-theme="dark" and data-night, so everything keyed on dark still applies. KTHEME is the one cycle every
   theme button walks (light → dark → night): keel's Course page and helm's board both call KTHEME.next(). */
(function () {
  var r = document.documentElement, q = new URLSearchParams(location.search || window.__q || ''), t = q.get('theme');
  var m = matchMedia('(prefers-color-scheme: dark)'), ok = function (x) { return x === 'light' || x === 'dark' || x === 'night'; };
  var stored = function () { try { return localStorage.getItem('helm-theme'); } catch (e) { return null; } };
  var CYCLE = { light: 'dark', dark: 'night', night: 'light' };
  function now() { return r.hasAttribute('data-night') ? 'night' : r.dataset.theme === 'dark' ? 'dark' : 'light'; }
  function set(x) {
    r.dataset.theme = x === 'night' ? 'dark' : x;
    if (x === 'night') r.setAttribute('data-night', ''); else r.removeAttribute('data-night');
  }
  window.KTHEME = {
    now: now,
    next: function () { var x = CYCLE[now()]; set(x); try { localStorage.setItem('helm-theme', x); } catch (e) { /* private window */ } return x; },
    // what the theme button offers: the theme a press goes to, for its title
    says: function () { return { light: 'Dark theme', dark: 'Night theme', night: 'Light theme' }[now()]; }
  };
  if (r.dataset.theme) return;
  if (!ok(t)) t = stored();
  if (!ok(t)) {
    t = m.matches ? 'dark' : 'light';
    if (m.addEventListener) m.addEventListener('change', function (e) {   // only while the page still wears what this wrote
      if (!ok(stored()) && now() === t) set(t = e.matches ? 'dark' : 'light');
    });
  }
  set(t);
})();
