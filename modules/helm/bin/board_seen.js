/* How long the owner had the board on screen, for the daily report (docs/owner-time-2026-12-29.md; board_seen.py loads
   this and reads what it sends). keel's reading rule: the page is visible and a trusted input came within the last minute,
   and two such moments at most five minutes apart, the page never hidden between, are one spell. Times alone, no card.
   The room is read whole at every pass, a few pages of events at most, so this page sends one event an hour however many
   spells it holds; what is not sent yet waits in the browser's store for the next visit. */
(function () {
  'use strict';
  var KEY = 'helm-seen', LOOK = 15, INPUT = 60, JOIN = 300, SEND = 3600, MOST = 200;
  var input = 0, on = false, mem = null;
  function load() {
    var s = mem;
    try { s = JSON.parse(window.localStorage.getItem(KEY)) || s; } catch (e) {}
    return s && Array.isArray(s.spells) ? s : { spells: [], sent: 0 };
  }
  function save(s) { mem = s; try { window.localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) {} }
  ['wheel', 'keydown', 'pointerdown', 'touchstart'].forEach(function (t) {
    document.addEventListener(t, function (e) { if (e.isTrusted) input = Date.now() / 1000; }, { capture: true, passive: true });
  });
  function send(s, now) {
    var ss = window.ss, spells = s.spells.filter(function (x) { return x[1] > x[0]; });
    if (!spells.length || now - s.sent < SEND || !(ss && typeof ss.emit === 'function')) return;
    var back = function () { var t = load(); t.spells = spells.concat(t.spells).slice(-MOST); save(t); };
    save({ spells: on ? [[now, now]] : [], sent: now });   // the spell that still runs goes on from here
    try {
      var p = ss.emit('helm-seen', { v: 1, spells: spells });
      if (p && typeof p.then === 'function') p.then(null, back);
    } catch (e) { back(); }
  }
  setInterval(function () {
    var now = Date.now() / 1000, s = load(), last = s.spells[s.spells.length - 1];
    if (document.visibilityState !== 'visible') on = false;
    else if (now - input <= INPUT) {
      if (on && last && now - last[1] <= JOIN) last[1] = now;
      else s.spells.push([input, now]);
      on = true;
      s.spells = s.spells.slice(-MOST);
      save(s);
    }
    send(s, now);
  }, LOOK * 1000);
})();
