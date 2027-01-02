/* board.js — the helm board's shell (helm-board-ux S3, docs/helm-board-ux-2026-10-26.md), built to the helm council's
   round-6 prototype (docs/helm-council-2026-11-01/fable/r6/board.js: strip, sea, placeBoats, head, sideHTML, viewLinks,
   render, refresh, savebar). helm_render.board_page() inlines this file, board_voice.js, board_idea.js, board.css and board.html with keel's
   foundation (tokens.css, art.js, fx.js: helm-ui S10) and the board's first snapshot, so one file serves the local
   server, a spacesheep deploy and an Artifact; the page reads state.json beside it every 30 s.
   The shell: the sky strip (the mark, every ship sailing toward the finish at the share of its steps done, the time,
   the host, the week, today's spend), its horizon, the views down the left with a count each (a tab bar below 1100 px),
   search, the theme, the keys sheet (?), the save strip, a nav slot for the Engine room; each view's head (an eyebrow,
   one sentence, the counts that matter). What each view holds until its own step (Decide S11, Fleet and Ships S12,
   Skippers and Reports S6) is the board's cards as they were, in the new look.
   The poll never redraws the page: every region is reconciled by key (`data-k`), and a node that holds the focus or
   a draft (a field whose value is not its default) is patched in place, never replaced, kept even when its card left.
   Prices are effective only, `$0.07e` (the header's `ratio`, the core's cost_ratio). Stdlib-free: no library. */
(function () {
  'use strict';
  var snap = document.getElementById('snapshot');
  var S = JSON.parse(snap ? snap.textContent : '{}');
  var q = new URLSearchParams(location.search || window.__q || '');
  var B = window.HELM = { S: function () { return S; } };
  /* the Engine room (engine_adapter.js, engine.js; docs/engine-room-2026-11-02.md S3): its own document, engine.json beside
     state.json, adapted at each render (the ages move with the clock), so every count the shell shows of it agrees */
  var esnap = document.getElementById('engine-snapshot');
  var ES = (function () { try { return JSON.parse(esnap ? esnap.textContent : 'null'); } catch (e) { return null; } })();
  var bsnap = document.getElementById('backlog-snapshot');
  var BS = (function () { try { return JSON.parse(bsnap ? bsnap.textContent : 'null'); } catch (e) { return null; } })();
  var bv = null;
  function BV() { return bv || (window.BACKLOG_VIEW ? (bv = window.BACKLOG_VIEW({ D: function () { return BS; }, esc: esc, render: render, toast: toast })) : null); }
  var EC = null;
  function E() {
    if (EC) return EC;
    var A = window.ENGINE_ADAPT;
    try { EC = A ? A(ES || { sources: { hosts: { state: 'unread' }, ops: { state: 'unread' }, intake: { state: 'unread' } } }, Date.now() / 1000) : null; } catch (e) { EC = null; }
    return EC;
  }
  B.E = E;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var unkept = Object.create(null);   // a failed write still belongs to this page, ahead of the store's older value
  function get(k, d) { if (k in unkept) return unkept[k]; try { return localStorage.getItem('helm-' + k) || d; } catch (e) { return d; } }
  function put(k, v) {
    unkept[k] = v;
    try { localStorage.setItem('helm-' + k, v); delete unkept[k]; B.unkept = Object.keys(unkept).length > 0; return true; }
    catch (e) { B.unkept = true; return false; }   // a private window, a full store: Copy still has the current picks
  }
  /* the Idea button's single draft and composer (board_idea.js, idea-entry S18) */
  var none = function () { return ''; };
  var IDEA = window.IDEA_VIEW ? window.IDEA_VIEW(B, { $: $, S: B.S, get: get, put: put, stored: function (k) { return localStorage.getItem('helm-' + k); }, ts: ts, esc: esc, art: art, uuid: uuid, toast: toast, receipts: function () { return receipts(); },
    openSheet: openSheet, render: render, local: function () { return !!localToken(); }, upload: sendRecording }) : { icon: none, rows: none, settle: none, sync: none, input: none, reload: none, act: none, newer: none, close: none };
  var VIEWS = [['decide', 'keel', 'Decide'], ['fleet', 'wharf-runs', 'Fleet'], ['ships', 'regatta-small', 'Ships'],
               ['skippers', 'navigator', 'Skippers'], ['reports', 'plumb', 'Reports'], ['backlog', 'regatta-small', 'Backlog']];
  var ENGINE = ['engine', 'lighthouse', 'Engine room'];
  var NAMES = VIEWS.concat([ENGINE]).map(function (v) { return v[0]; }).concat(['ship']);   // a ship's page sits under Ships
  var V = { view: NAMES.indexOf(q.get('view')) >= 0 ? q.get('view') : NAMES.indexOf(get('view', '')) >= 0 ? get('view', '') : 'decide', find: '', g: 0, snz: 0,
            day: q.get('day') || '', list: q.get('list') || '',
            rseg: q.get('seg') === 'day' ? 'day' : '', rtab: /^(needs|yours|dispatched|logbook)$/.test(q.get('rtab') || '') ? q.get('rtab') : 'dispatched', rf: /^(landed|waiting|stopped)$/.test(q.get('rf') || '') ? q.get('rf') : 'all',
            folds: Object.create(null), ship: q.get('ship') || get('ship', ''), group: /^(ships|repos|whom)$/.test(q.get('group') || '') ? q.get('group') : /^(ships|repos|whom)$/.test(get('group', '')) ? get('group', '') : 'ships', open: Object.create(null), fbopen: Object.create(null), esec: q.get('sec') || 'all' };
  if (q.get('open')) q.get('open').split(',').forEach(function (x) { V.open[x] = 1; });
  var ev = null;
  function EV() {   // the Engine room's view, built once; it reads E() at every call
    if (!E()) return null;   // a document the adapter refused: the fallback below, never a view over nothing
    if (ev || !window.ENGINE_VIEW) return ev;
    // the page's road (engine-room S5): the token road where `helm open` served it with its token, else the press road
    var tokd = !!(B.token || document.getElementById('helm-token'));
    return (ev = window.ENGINE_VIEW({ E: E, V: V, esc: esc, plural: plural, N: N, hhmm: hhmm, road: q.get('road') || (tokd ? 'token' : 'press'), render: function () { render(); }, url: function () { url(); }, toast: function (m) { toast(m); },
      // a press goes out as the board's other actions do (sendActions: the token road's POST, else a room event), each
      // envelope with its own id; its receipt comes back into the board's receipts, which the view reads at each render
      send: function (envs) { var at = Math.round(Date.now() / 1000); envs = envs.map(function (e) { return Object.assign({ v: 1, id: uuid(), at: at }, e); }); sendActions(envs); return envs; },
      receipts: function () { return receipts(); },
      week: function () { var w = String((S.header || {}).week || ''), m = w.match(/(\d+(?:\.\d+)?)\s*%/); return { pct: m ? Math.round(+m[1]) : null, line: w }; } }));
  }
  if (q.get('sky') === '0') document.documentElement.classList.add('nosky');
  var ao = location.ancestorOrigins;
  if (q.get('sheep') === '1' || (ao && ao.length && /spacesheep\./.test(ao[ao.length - 1]))) document.documentElement.classList.add('sheep');

  /* ── the identity's module icons (the council's icons.js, the seven the shell draws) ── */
  var ICONS = {
    'helm': '<path d="M28.68 13.49 A11.5 11.5 0 1 1 25.2 12.56"/><path d="M24.16 19.5 L24.65 5.41"/><path d="M31.99 15.73 L36.09 11.48"/><path d="M28.5 23.92 L42.5 23.68"/><path d="M31.84 32.41 L36 36.87"/><path d="M24.08 28.5 L24.32 42.2"/><path d="M16.01 32.27 L11.64 36.8"/><path d="M19.5 23.84 L5.61 23.36"/><path d="M15.73 16.01 L11.56 11.98"/>',
    'keel': '<path d="M41 5.5 Q38.5 10 26 10 Q13 10 8 6.5"/><path d="M11.5 11.5 L10 17"/><path d="M27 11.5 L24.5 30.5"/><path d="M17 37 Q17 32 24.5 32 Q29.5 32 33 37 Q29.5 42 24.5 42 Q17 42 17 37 Z"/>',
    'wharf-runs': '<path d="M14.5 21 Q18 19.5 18 13.5 Q18 5.5 24 5.5 Q30 5.5 30 13.5 Q30 19.5 33.5 21 Z"/><path d="M24 26 h0.01"/><path d="M12.5 31 H35.5 L31.5 36 H16.5 Z"/><path d="M4.5 41.5 Q8.4 38.5 12.3 41.5 T20.1 41.5 T27.9 41.5 T35.7 41.5 T43.5 41.5"/>',
    'regatta-small': '<path d="M18.9 36.3 L18.9 15.3 Q12.3 23.1 8.1 30.3 L17.1 30.3"/><path d="M21.9 18.3 Q28.5 24.3 31.5 30.3 L22.5 30.3"/><path d="M4.5 36.3 L39.3 36.3 Q35.7 43.5 14.1 43.5 Q8.1 42.9 5.46 39.9"/><path d="M35.3 8.04 L34.7 4.64"/><path d="M39.2 8.69 L41.99 5.8"/><path d="M40.02 12.28 L43.46 12.52"/><path d="M38.74 16.39 L39.35 17.36"/><path d="M34.28 16.27 L33.2 18.93"/><path d="M31.03 10.57 L28.81 9.94"/>',
    'navigator': '<path d="M28.97 9.24 A17 17 0 1 1 19.03 9.24"/><path d="M24 8.5 L27.2 26 L24 39 L20.8 26 Z"/><path d="M8.5 25.5 H12"/><path d="M36 25.5 H39.5"/>',
    'plumb': '<path d="M24 4.5 V26"/><circle cx="24" cy="9" r="1.8"/><circle cx="24" cy="16.5" r="1.8"/><circle cx="24" cy="24" r="1.8"/><path d="M14.5 30.5 Q24 25 33.5 30.5 L24.7 43 Q24 43.8 23.3 43 Z"/>',
    'lighthouse': '<path d="M13.5 43.5 L16.5 19.5"/><path d="M26.5 43.5 L23.5 19.5"/><path d="M10 43.5 H30"/><path d="M15.5 19.5 H24.5"/><path d="M17 19.5 V13.5 H23 V19.5"/><path d="M15.5 13.5 L20 8.5 L24.5 13.5"/><path d="M27.95 12.27 L35.89 8.05"/><path d="M29.5 16.5 L40.5 16.5"/><path d="M27.95 20.73 L35.01 24.48"/>'
  };
  function icon(name, size) {
    var s = size || 20;
    return '<svg class="ic" viewBox="0 0 48 48" width="' + s + '" height="' + s + '" fill="none" stroke="currentColor" stroke-width="3" ' +
      'stroke-linecap="round" stroke-linejoin="round"><title>' + name + '</title>' + (ICONS[name] || '') + '</svg>';
  }
  function art(name) { var A = window.ART, a = [].slice.call(arguments, 1); return A && A[name] ? A[name].apply(A, a) : ''; }

  /* ── words and numbers ── */
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function plural(n, w, ws) { return n + ' ' + (n === 1 ? w : (ws || w + 's')); }
  function N(key, v) { return '<span class="n" data-key="' + key + '">' + v + '</span>'; }   // a count that ticks (fx.js)
  function ts(t) { if (t == null || t === '') return null; if (typeof t === 'number') return t * 1000; var d = Date.parse(t); return isNaN(d) ? null : d; }
  /* every time on the page in one zone (board-fixes, 2026-11-14: a headless or travelling browser read UTC): the state's
     `tz` (helm_render.board_tz: the config's helm/time-zone, else the deploying Mac's own), else the viewer's own */
  var ZF = Object.create(null);
  function zone() { var z = S && typeof S.tz === 'string' ? S.tz : ''; if (!z) return null; if (!(z in ZF)) { try { ZF[z] = new Intl.DateTimeFormat('en-US', { timeZone: z, hourCycle: 'h23', year: 'numeric', month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit', weekday: 'short' }); } catch (e) { ZF[z] = null; } } return ZF[z] ? z : null; }
  function zp(t) {   // {y, mo (0-11), d, h, mi, s, wd (0-6)} of epoch ms t in the page's zone
    var z = zone(), d = new Date(t);
    if (!z || !isFinite(d.getTime())) return { y: d.getFullYear(), mo: d.getMonth(), d: d.getDate(), h: d.getHours(), mi: d.getMinutes(), s: d.getSeconds(), wd: d.getDay() };
    var o = {}; ZF[z].formatToParts(d).forEach(function (x) { o[x.type] = x.value; });
    return { y: +o.year, mo: +o.month - 1, d: +o.day, h: +o.hour % 24, mi: +o.minute, s: +o.second, wd: ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'].indexOf(o.weekday) };
  }
  function zopt(o) { var z = zone(); if (z) o.timeZone = z; return o; }
  function dayStart(t) {   // the zone's first instant of t's day: a clock change that day (an hour, half an hour) is measured, and
    // where midnight does not exist (a change at 00:00) the day starts at the hour the clock jumps to
    var p = zp(t), c = t - ((p.h * 60 + p.mi) * 60 + p.s) * 1000 - ((t % 1000) + 1000) % 1000;
    for (var i = 0; i < 2; i++) {
      var q = zp(c); if (!q.h && !q.mi) break;
      var n = c + (q.h >= 12 ? (24 - q.h) * 60 - q.mi : -(q.h * 60 + q.mi)) * 6e4;
      if (!sameDay(n, t)) break; c = n;
    }
    for (i = 0; i < 4 && sameDay(c - 18e5, t); i++) c -= 18e5;   // a midnight that comes twice (a change back at 01:00): the first
    return c;
  }
  function dayAdd(t, n) { return dayStart(dayStart(t) + n * 864e5 + 432e5); }   // n calendar days on: noon then its midnight
  function sameDay(a, b) { var x = zp(a), y = zp(b); return x.y === y.y && x.mo === y.mo && x.d === y.d; }
  function hhmm(t) { var p = zp(t); return ('0' + p.h).slice(-2) + ':' + ('0' + p.mi).slice(-2); }
  function ago(t) { var m = ts(t); if (m == null) return ''; var s = Math.max(0, (Date.now() - m) / 1000); return s < 5400 ? Math.round(s / 60) + 'm' : s < 172800 ? Math.round(s / 3600) + 'h' : Math.round(s / 86400) + 'd'; }
  function when(t) { var m = ts(t); return m == null ? '—' : new Date(m).toLocaleString([], zopt({ weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })); }
  function money(x) {   // effective only: the list price × the week's ratio; with no ratio, the list price said as such
    if (x == null || isNaN(+x)) return '';
    var r = (S.header || {}).ratio;
    return dollars(r ? +x * r : +x) + (r ? 'e' : ' list');
  }
  function dollars(n) {   // a sign and the board's digits, with no ratio applied and no suffix
    var v = Math.abs(n), sign = n < 0 ? '-' : '', f, d = 1;
    if (Math.round(v) >= 10) f = Math.round(v).toLocaleString('en-US');
    else if (+v.toFixed(2) >= 0.1 || v === 0) f = v.toFixed(2);
    else { while (Math.round(v * Math.pow(10, d) * 10) / 10 < 10 && d < 8) d++; f = v.toFixed(d); }   // the core's usd(): no exponent
    return sign + '$' + f;
  }
  B.money = money;
  function spend(cost, togo) { return money(cost || 0) + (togo ? '/' + money((+cost || 0) + (+togo)) : ''); }   // spent/total, the owner's form

  /* ── the state, read the same way by every view ── */
  function cols() { return S.columns || []; }
  function col(name) { for (var i = 0; i < cols().length; i++) if (cols()[i].name === name) return cols()[i].cards || []; return []; }
  function owner() { return (cols()[0] || {}).cards || []; }
  function skippersList() { return Array.isArray(S.skippers) ? S.skippers : []; }
  function daysList() { return Array.isArray(S.days) ? S.days : []; }
  function byKey() {
    var o = {};
    owner().forEach(function (c) { if (c.key) o[c.key] = c; });
    skippersList().forEach(function (k) { (k.asks || []).forEach(function (a) { if (a && a.key && !o[a.key]) o[a.key] = a; }); });
    return o;
  }
  function queue() { return S.queue || { docs: [], groups: [] }; }
  function groupKeys(name) { var g = (queue().groups || []).filter(function (x) { return x[0] === name; })[0]; return g ? g[1] : []; }
  function ships() { return S.timeline || []; }
  function shipDone(r) { var b = r.bars || [], d = b.filter(function (x) { return /^(built|done|landed|launched)$/.test(x.status); }).length, run = b.filter(function (x) { return x.status === 'running'; }).length; return b.length ? (d + run * 0.5) / b.length : 0; }
  // a task still marked running that has written nothing for a day: a record its session left behind, not a run at work
  var SILENT_S = 86400;
  function silent(c) { var u = ts(c.updated || c.started); return c.kind === 'task' && c.status === 'running' && !!u && nowMs() - u > SILENT_S * 1000; }
  function tally() {
    var h = S.header || {}, unstick = groupKeys('unstick').length, land = groupKeys('land').length, ds = daysList();
    var late = ships().filter(function (r) { return r.ladder ? !!r.ladder.late && !r.ladder.shipped : (r.bars || []).some(function (b) { return b.overrun; }); }).length;
    var dt = dtally(), cc = cardCats(), doneN = col('Done today').length;
    return { owed: dt.owed, taken: dt.taken, picked: dt.picked, need: dt.owed + cc.land.length + cc.stuck.length + cc.waiting.length + cc.people.length,
             cards: cc, docs: docs().filter(function (d) { return docCards(d).length; }).length, land: land, unstick: unstick, people: groupKeys('people').length,
             memo: groupKeys('memo').length, later: (S.later || []).length, blocked: col('Blocked').length, running: col('Running').filter(function (x) { return !silent(x); }).length, silent: col('Running').filter(silent).length,
             parked: col('Parked / Relayed').length, done: doneN, intake: col('Intake').length, late: late, stalled: h.stalled == null ? null : h.stalled,
             trouble: skippersList().filter(function (k) { return k && k.health !== 'live'; }).length,
             landedToday: ds.length ? (ds[ds.length - 1].landed || []).length : doneN,
             needs: E() ? E().needs.length : null };
  }

  /* ── the sky strip: the mark, the fleet sailing toward the finish, the time and the week ── */
  var CROWD = 12;   // past this many sailing ships, a boat stands for every ship within a tenth of the course (a night of 40 was one blur)
  var seaW = 0;   // the sea's width at the last placing: sea() draws each boat where placeBoats() would put it
  function sea() {
    var all = ships().map(function (r) { return { r: r, p: shipDone(r) }; }), sail = all.filter(function (b) { return b.p < 1; }), home = all.filter(function (b) { return b.p >= 1; });
    var boats = sail.length > CROWD ? buckets(sail) : sail.map(function (b) { return { p: b.p, n: 1, id: b.r.id, names: [b.r.plan || b.r.id] }; });
    if (home.length) boats.push({ p: 1, n: home.length, id: home.length === 1 ? home[0].r.id : null, names: home.map(function (b) { return b.r.plan || b.r.id; }) });
    boats.sort(function (a, b) { return a.p - b.p; });
    var at = layout(seaW, boats.filter(function (b) { return b.p < 1; }).map(function (b) { return b.p; })), j = 0;
    return art('waves').replace('<svg ', '<svg data-k="waves" ') + '<div class="finish" data-k="finish" style="left:92%"><i></i></div>' + boats.map(function (b, i) {
      var shipped = b.p >= 1, what = b.n > 1 ? plural(b.n, 'ship') + ': ' + b.names.slice(0, 6).join(', ') + (b.n > 6 ? ' and ' + (b.n - 6) + ' more' : '') : b.names[0];
      var pos = shipped ? { left: 'calc(92% + 16px)', top: 13, size: 22 } : at[j++];
      return '<a class="boat' + (shipped ? ' shipped' : '') + '" data-k="boat-' + (shipped ? 'home' : i) + '" ' + (b.n === 1 && b.id ? 'href="?view=ship&amp;ship=' + encodeURIComponent(b.id) + '" data-goship="' + esc(b.id) + '"' : 'href="?view=ships" data-view="ships"') + (b.id ? ' data-hue="' + hueOf(b.id) + '"' : '') + ' data-p="' + b.p.toFixed(3) + '" style="' + boatStyle(i, pos) + '" title="' + esc(what) + (shipped ? ' · every step done' : ' · ' + Math.round(b.p * 100) + ' % of the steps done') + '">' + art('sloop', pos.size) +
        (b.n > 1 ? '<b class="bn">' + b.n + '</b>' : '') + '</a>';
    }).join('');
  }
  function boatStyle(i, pos) { return '--bobt:' + (3.2 + (i * 7) % 5 * 0.35).toFixed(2) + 's;--bobd:-' + ((i * 1.3) % 3).toFixed(2) + 's;left:' + pos.left + ';top:' + pos.top + 'px'; }
  function layout(W, ps) {   // each sailing boat at its share, spaced so none hides another, never past the finish
    var size = !W || W >= 260 ? 22 : W < 200 ? 13 : 16, top = size < 20 ? 15 : 13;
    if (!W) return ps.map(function (p) { return { left: (3 + p * 80).toFixed(2) + '%', top: top, size: size }; });
    var gap = Math.min(size + 12, W * 0.86 / Math.max(1, ps.length)), last = -999, xs = [], x0 = size / 2 + 2;
    ps.forEach(function (p) { var px = Math.max(x0, W * (0.03 + p * 0.8)); if (px - last < gap) px = last + gap; last = px; xs.push(px); });
    var lim = W * 0.88, mx = Math.max.apply(null, xs.concat([0]));
    if (mx > lim) xs = xs.map(function (x) { return x0 + (x - x0) * (lim - x0) / (mx - x0); });
    return xs.map(function (x) { return { left: (x / W * 100).toFixed(2) + '%', top: top, size: size }; });
  }
  function buckets(list) {   // one boat per tenth of the course, at its ships' mean share
    var o = {};
    list.forEach(function (b) { var k = Math.min(9, Math.floor(b.p * 10)); (o[k] = o[k] || []).push(b); });
    return Object.keys(o).map(function (k) { var g = o[k]; return { p: g.reduce(function (a, b) { return a + b.p; }, 0) / g.length, n: g.length, id: g.length === 1 ? g[0].r.id : null, names: g.map(function (b) { return b.r.plan || b.r.id; }) }; });
  }
  function placeBoats() {   // the sea's width read: when it moved, the strip is drawn again at it (the first draw, a resize)
    var el = $('#strip .sea'); if (!el) return;
    var W = el.clientWidth; if (!W || W === seaW) return;
    seaW = W; reconcile($('#strip'), strip());
  }
  function weekPct() { var m = String((S.header || {}).week || '').match(/(\d+(?:\.\d+)?)\s*%/); return m ? m[1] + ' %' : ''; }
  function strip() {
    var h = S.header || {}, at = ts(S.as_of), wk = weekPct(), today = h.today_cost ? money(h.today_cost) : '';
    var long = 'as of <b>' + (at ? hhmm(at) : '—') + '</b>' + (S.host ? ' · ' + esc(S.host) : '') + (wk ? ' · week <b>' + wk + '</b>' : '') + (today ? ' · today <b>' + today + '</b>' : '');
    return '<div class="strip-in" data-k="strip-in"><button type="button" class="sbtn contents-btn" data-act="contents" title="Views and what each needs">' + listIcon() + '</button>' +
      '<a class="mark" href="?view=decide" data-view="decide">' + icon('helm', 22) + 'helm</a><div class="sea' + (seaW && seaW < 260 ? ' narrow' : '') + '" data-k="sea">' + sea() + '</div>' +
      '<span class="stat" data-k="stat" title="' + esc(h.week || '') + '"><span class="long">' + long + '</span><span class="short"><b>' + (at ? hhmm(at) : '—') + '</b>' + (wk ? ' · week <b>' + wk + '</b>' : '') + '</span></span>' +
      '<button type="button" class="idea-btn" data-act="idea" title="Type an idea  I">' + IDEA.icon() + '<span>Idea</span><span class="kc">I</span></button>' +
      '<button type="button" class="sbtn" data-act="theme" title="Theme: light, dark or night  T">' + themeIcon() + '</button><button type="button" class="sbtn" data-act="help" title="Keys  ?"><span class="kc">?</span></button></div>';
  }
  function listIcon() { return '<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M3 4.5h12M3 9h12M3 13.5h8"/></svg>'; }
  function searchIcon() { return '<svg width="15" height="15" viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><circle cx="6" cy="6" r="4.2"/><path d="M9.2 9.2L12.5 12.5"/></svg>'; }
  function themeIcon() {   // what a press goes to: dark (the moon), night (the stars), light (the sun)
    if (document.documentElement.dataset.theme === 'dark' && !document.documentElement.hasAttribute('data-night'))
      return '<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"><path d="M8 2.5l1.3 3.7L13 7.5 9.3 8.8 8 12.5 6.7 8.8 3 7.5l3.7-1.3z"/><path d="M13.5 11l.6 1.4 1.4.6-1.4.6-.6 1.4-.6-1.4-1.4-.6 1.4-.6z"/></svg>';
    return document.documentElement.dataset.theme === 'dark' ? '<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"><circle cx="9" cy="9" r="3.4"/><path d="M9 1.8v1.6M9 14.6v1.6M1.8 9h1.6M14.6 9h1.6M3.9 3.9l1.1 1.1M13 13l1.1 1.1M3.9 14.1L5 13M13 5l1.1-1.1"/></svg>' :
      '<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"><path d="M14.5 11.2A6 6 0 0 1 6.8 3.5a6 6 0 1 0 7.7 7.7z"/></svg>';
  }

  /* ── the views, with what each needs: the side column at ≥ 1100 px, the tab bar below ── */
  function badge(v, c) {   // a count is graphite unless it is an alarm or a late ship; Decide's keeps the flag
    return v === 'decide' ? ['flag', c.need, c.need + ' need you'] : v === 'fleet' ? ['bad', c.blocked, c.blocked + ' blocked'] :
      v === 'ships' ? ['bad', c.late, c.late + ' will miss their due date'] : v === 'skippers' ? ['', c.trouble, c.trouble + ' skippers need a look'] :
      v === 'reports' ? ['', c.landedToday, c.landedToday + ' landed today'] :
      v === 'engine' ? (c.needs == null ? ['bad', c.intake, c.intake + ' in Intake'] : ['bad', c.needs, c.needs + ' need a hand in the Engine room']) : ['', 0, ''];
  }
  function viewLink(v, cls, c) {
    var b = badge(v[0], c);
    return '<a class="' + cls + (V.view === v[0] || (V.view === 'ship' && v[0] === 'ships') ? ' on' : '') + '" data-view="' + v[0] + '" href="?view=' + v[0] + '" title="' + esc(v[2] + (b[2] ? ' · ' + b[2] : '')) + '">' + icon(v[1], 20) +
      '<span class="vl">' + v[2] + '</span>' + (b[1] ? '<b class="vb ' + b[0] + '">' + N('vb-' + cls + '-' + v[0], b[1]) + '</b>' : '') + '</a>';
  }
  function viewLinks(cls) { var c = tally(); return VIEWS.map(function (v) { return viewLink(v, cls, c); }).join(''); }
  function tabbar() { return '<div class="in">' + viewLinks('tab') + '</div>'; }
  function sideHTML() {
    return '<div class="side-in"><label class="find">' + searchIcon() + '<input class="findin" data-k="find" placeholder="Find a doc, ship or run" autocomplete="off"><span class="kc">/</span></label>' +
      '<nav class="views" data-k="views">' + viewLinks('vw') + '<span class="vsep"></span>' + viewLink(ENGINE, 'vw engine', tally()) + '</nav><div class="ctx" data-k="ctx">' + ctxHTML() + '</div></div>';
  }
  function ctxHTML() { return V.view === 'decide' ? docsList() : watchList(); }
  function docsList() {
    var c = tally(), h = '<div class="ctx-h"><span class="lbl">Tonight</span><span class="ctx-s"><b>' + N('side-owed', c.owed) + '</b> for you · <b>' + N('side-taken', c.taken) + '</b> the skippers take</span></div>';
    docGroups().forEach(function (g) {
      if (!g[3].length) return;
      h += '<div class="ctx-g">' + g[1] + '</div><ul class="docs">' + g[3].map(function (d) {
        var cs = docCards(d), owed = cs.filter(function (x) { return stateOf(d, x) === 'owed'; }), t = { held: 0, irreversible: 0, yours: 0 };
        owed.forEach(function (x) { var y = tierOf(x).tier; if (t[y] != null) t[y]++; });
        var bits = owed.length ? ['<b>' + owed.length + '</b> for you'] : ['<span class="t-ok">✓ nothing owed</span>'];
        if (t.held) bits.push('<span class="t-held">' + t.held + ' held</span>');
        if (t.irreversible) bits.push('<span class="t-irr">' + t.irreversible + ' irreversible</span>');
        if (t.yours) bits.push(t.yours + ' yours');
        return '<li data-k="sd-' + esc(d.key) + '"><a href="#doc-' + hid(d.key) + '" data-jump="doc-' + hid(d.key) + '"><span class="no">' + d._no + '</span><span class="nm">' + art('pennant', 11) + esc(d.title) +
          '</span><span class="dm">' + bits.join(' · ') + '</span></a></li>';
      }).join('') + '</ul>';
    });
    h += '<div class="ctx-g">Also for you</div><ul class="also">' + [['land', 'ok', 'To land'], ['stuck', 'bad', 'Stuck and alarms'], ['waiting', 'wait', 'Waiting on you'], ['people', 'park', 'People']].map(function (x) {
      var n = c.cards[x[0]].length;
      return n ? '<li data-k="also-' + x[0] + '"><a href="?cat=' + x[0] + '" data-cat="' + x[0] + '"><i class="sd ' + x[1] + '"></i><span class="nm">' + x[2] + '</span><b class="cnt">' + n + '</b></a></li>' : '';
    }).join('') + (c.later ? '<li data-k="also-later"><a href="?cat=later" data-cat="later"><i class="sd park"></i><span class="nm">Later</span><b class="cnt">' + c.later + '</b></a></li>' : '') + '</ul>';
    return h;
  }
  function watchList() {
    var c = tally(), at = ts(S.as_of), h = S.header || {};
    var rows = [['flag', plural(c.need, 'card') + ' need you', 'decide'], ['run', c.running + ' running', 'fleet'], ['bad', c.blocked + ' blocked', 'fleet'],
      ['bad', c.stalled == null ? 'stalls unknown: the judge did not read' : plural(c.stalled, 'stall'), 'decide'], [c.late ? 'bad' : 'ok', plural(c.late, 'ship') + (c.late === 1 ? ' will miss its due date' : ' will miss their due date'), 'ships'],
      ['wait', plural(c.trouble, 'skipper') + (c.trouble === 1 ? ' needs a look' : ' need a look'), 'skippers'],
      ['ok', c.landedToday + ' landed today' + (h.today_cost ? ' · ' + money(h.today_cost) : ''), 'reports']].concat(engineWatch(c));
    return '<div class="ctx-h"><span class="lbl">On watch</span><span class="ctx-s">as of ' + (at ? hhmm(at) : '—') + (S.host ? ' on ' + esc(S.host) : '') + '</span></div><ul class="watch">' + rows.map(function (r) {
      return '<li data-k="w-' + r[2] + '-' + (r[3] || r[0]) + '"><a href="?view=' + r[2] + '" data-view="' + r[2] + '"><i class="sd ' + r[0] + '"></i><span>' + r[1] + '</span></a></li>';
    }).join('') + '</ul>';
  }

  function engineWatch(c) {
    var e = E();
    if (!e) return [['wait', c.intake + ' in Intake', 'engine']];
    var intake = [e.alarms ? 'bad' : 'wait', e.unread.intake ? 'Intake unread' : (e.intake.length + (e.intakeGuarded || 0)) + ' in Intake' + (e.alarms ? ', ' + plural(e.alarms, 'alarm') : ''), 'engine', 'intake'];
    if (e.unread.hosts) return [['wait', 'the hosts unread', 'engine', 'queue'], intake];
    var cant = e.queued.filter(function (x) { return x.tone === 'bad'; }).length;
    return [['wait', e.queueUnknown ? 'the queue unread' : e.queued.length + ' queued · ' + cant + ' cannot start', 'engine', 'queue'], intake];
  }

  /* ── each view's head: an eyebrow, one sentence, the counts that matter in their colours; the page's notes ── */
  function notes() {
    var h = S.header || {}, n = [];
    if (h.sheep) n.push(['wait', h.sheep]);
    if (h.talk) n.push(['wait', h.talk]);
    if (h.main_check_note) n.push(['wait', h.main_check_note]);
    // what the stall check could not read, in one short line, the reads themselves on hover: never a debug line's text
    // across the head (board-fixes, 2026-11-14; helm_render.stalls_note already drops the read counts)
    var sn = Array.isArray(h.stalls_notes) ? h.stalls_notes.filter(Boolean).map(String) : null;
    if (h.stalls_error) n.push(['bad', 'the stall check did not run: ' + h.stalls_error]);
    else if (sn) { if (sn.length) n.push(['wait', (sn.length === 1 ? 'the stall check could not read: ' : 'the stall check could not read ' + sn.length + ' things, first: ') + sn[0], sn.join('\n')]); }
    else if (h.stalls_note) n.push(['wait', h.stalls_note]);   // a state from before board-fixes: its one line
    if (h.stalls_old) n.push(['park', h.stalls_old + ' stalls over ' + (h.stall_days || 7) + 'd (oldest ' + ago(h.stalls_oldest) + ')']);
    if (h.runs_old) n.push(['park', plural(h.runs_old, 'run') + ' silent over ' + (h.stall_days || 7) + 'd, not shown (oldest ' + ago(h.runs_oldest) + ')']);
    if (h.stalls_aged) n.push(['park', h.stalls_aged + ' S3 past ' + (h.s3_max_age_h || 48) + 'h, not retried']);
    if (h.wip_idle) n.push(['park', plural(h.wip_idle, 'WIP PR') + ' idle']);
    return n.length ? '<ul class="hnotes" data-k="notes">' + n.map(function (x, i) { return '<li data-k="note-' + i + '"><span class="st ' + x[0] + '"' + (x[2] ? ' title="' + esc(x[2]) + '"' : '') + '>' + esc(x[1]) + '</span></li>'; }).join('') + '</ul>' : '';
  }
  function head() {
    var c = tally(), h = S.header || {}, at = ts(S.as_of), e = '', h1 = '', sub = '', d = at ? new Date(at) : new Date();
    var day = d.toLocaleDateString([], zopt({ weekday: 'long', day: 'numeric', month: 'long' }));
    if (V.view === 'decide') {
      e = 'Decide · ' + day;
      h1 = c.owed ? N('h1-owed', c.owed) + (c.owed === 1 ? ' decision needs you.' : ' decisions need you.') : 'No decision needs you.';
      sub = (c.owed + c.taken + c.picked) + ' in ' + plural(c.docs, 'doc') + '; the skippers take ' + N('sub-taken', c.taken) + (c.picked ? ', you have picked ' + N('sub-picked', c.picked) : '') +
        '. Also <b>' + c.cards.land.length + ' to land</b>, <span class="t-bad">' + c.cards.stuck.length + ' stuck</span>, <b>' + c.cards.waiting.length + ' waiting on you</b> and ' + c.cards.people.length + ' for people' + (c.later ? '; ' + c.later + ' put off' : '') + '.';
    } else if (V.view === 'fleet') {
      var tasks = 0, blocked = 0, parked = 0; ships().forEach(function (r) { (r.bars || []).forEach(function (x) { tasks++; if (/^(blocked|failed)$/.test(x.status)) blocked++; if (/^(parked|relayed)$/.test(x.status)) parked++; }); });
      e = 'Fleet · as of ' + (at ? hhmm(at) : '—');
      h1 = plural(c.running, 'run') + ' at work across ' + plural(ships().length, 'ship') + '; ' + c.done + ' done today.';
      sub = '<b>' + c.need + ' need you</b>, <span class="t-bad">' + plural(c.blocked, 'card') + ' blocked</span>' + (blocked ? ' (' + plural(blocked, 'step') + ')' : '') + ', ' + c.parked + ' parked or relayed' + (c.silent ? ', <span class="t-wait">' + c.silent + ' marked running but silent for over a day</span>' : '') + '. Hosts, the queue, logins, CI and budgets live in the Engine room.';
    } else if (V.view === 'ships') {
      var spent = 0, est = 0, past = 0, home = 0, now = ts(S.as_of) || Date.now();
      ships().forEach(function (r) { var L = r.ladder || {}; spent += +L.spent || 0; est += +L.est || 0; if (L.shipped) home++; else if (L.due && L.due * 1000 < now) past++; });
      e = 'Ships · the ladder of ETAs';
      h1 = plural(ships().length, 'ship') + ' · ' + (c.late ? c.late + ' will miss ' + (c.late === 1 ? 'its' : 'their') + ' due date.' : 'none will miss its due date.');
      sub = (past ? '<span class="t-bad">' + past + ' already past it</span>; ' : '') + money(spent) + ' spent of ' + money(est) + ' estimated' + (home ? '; <b>' + plural(home, 'ship') + ' shipped</b>' : '') + '. An ETA is a projection along the steps\' order; the ring turns amber past due, red a day past.';
    } else if (V.view === 'ship') {
      var r = shipOf(V.ship), L2 = lad(r), sh = shipped(r), du = ts(L2.due), sl = L2.slip_days;
      e = 'Ship' + (r && r.repo ? ' · ' + esc(r.repo) : '');
      h1 = r ? '<span class="ship big" data-hue="' + hueOf(r.id) + '">' + esc(shipName(r)) + '</span>' : 'A ship no longer on the board.';
      sub = !r ? '<a href="?view=ships" data-view="ships">← Ships</a>' : sh ? '<span class="shipped-line">' + art('burstMark', 22) + '<b>Shipped ' + dt(sh, 1) + '</b></span>' + (du ? ' · due ' + dt(du) + (sl != null ? ' <span class="' + slipTone(sl, L2.late) + '">(' + slipT(sl, 1) + ')</span>' : '') : '') + ' · ' + spendEst(L2.spent, L2.est) + ' · mode ' + modeTag(r) :
        (du ? 'Due ' + dt(du) : 'No due date') + ' · ETA ' + (ts(L2.eta) ? dt(ts(L2.eta), 1) : 'unknown') + (sl != null ? ' <span class="' + slipTone(sl, L2.late) + '">(' + slipT(sl, 1) + ')</span>' : '') + ' · ' + spendEst(L2.spent, L2.est) + ' · mode ' + modeTag(r);
    } else if (V.view === 'skippers') {
      var sks = skippersList(), asksN = sks.reduce(function (a, k) { return a + (k.asks || []).length; }, 0), hn = function (w) { return sks.filter(function (k) { return k.health === w; }).length; };
      e = 'Skippers · read, hail, answer';
      h1 = sks.length ? plural(sks.length, 'skipper') + ' · ' + (sks.length - c.trouble) + ' live, ' + c.trouble + ' need a look.' : 'No skippers on watch.';
      sub = '<span class="t-wait">' + hn('quiet') + ' quiet</span>, <span class="t-bad">' + hn('deaf') + ' deaf</span>, <span class="t-bad">' + hn('context') + ' over its context</span>, <span class="t-bad">' + hn('wontstart') + ' won\'t start</span>; <span class="t-flag">' + plural(asksN, 'open ask') + '</span> for you.';
    } else if (V.view === 'reports' && daySeg()) {
      var dh = dayHead(); e = 'Reports · Day report'; h1 = dh.h1; sub = dh.sub;
    } else if (V.view === 'reports') {
      e = 'Reports · Completed';
      if (daysList().length) { var R = dayData(V.day); h1 = R.said ? esc(R.said) : R.headline; sub = (R.said ? R.headline + ' ' : '') + R.took3 + '<span class="vrange">' + esc(R.range) + (R.today ? ' · so far' + (at ? ', as of ' + hhmm(at) : '') : '') + '</span>'; }
      else { h1 = plural(c.done, 'card') + ' done today.'; sub = 'Today\'s spend ' + money(h.today_cost || 0) + '.'; }
    } else if (V.view === 'backlog') {
      e = 'Backlog · read-only'; h1 = 'Every candidate, estimated and ranked.';
      sub = 'Attention-free first. Estimate previews only; nothing started and no words taken.';
    } else if (EV()) {
      var eh = EV().head(); e = eh.e; h1 = eh.h1; sub = eh.sub;
    } else {
      e = 'Engine room'; h1 = 'Hosts, the queue, logins, CI, budgets and Intake.';
      sub = 'Its document did not load on this page. <a href="?view=fleet" data-view="fleet">← Fleet</a>';
    }
    return '<header class="vh" data-k="vh">' + notes() + '<div class="eyebrow"><span class="lbl">' + e + '</span></div><h1>' + h1 + '</h1><p class="vsub">' + sub + '</p></header>';
  }

  /* ── cards: one row each, the title on its own line and its facts under it ── */
  var KIND = { ask: ['flag', 'ask'], memo: ['run', 'memo'], lookout: ['run', 'comment'], pr: ['ok', 'PR'], held: ['held', 'held'], stall: ['bad', 'stall'], road: ['bad', 'refused'],
    waiting: ['wait', 'waiting'], permission: ['wait', 'permission'], task: ['run', 'task'], human: ['park', 'a person'], done: ['ok', 'done'], intake: ['bad', 'intake'],
    'main-red': ['bad', 'main red'], trim: ['park', 'trim'], drafts: ['wait', 'drafts'] };
  // S4: each owner card's safe verbs, the prototype's VERBS less S6's new window; Later is a snooze until 07:00 tomorrow
  // or until the card changes, Done holds it until it changes, Hail sends its run a pointer (a card that names one).
  // S5: Land, on a ready PR's card served by the local board only, signs the PR's head with the owner's passkey (landSheet);
  // Hold labels the PR `hold`, the safe direction, from either road
  var VERBS = { pr: ['Land', 'Hold', 'Later'], held: ['Land', 'Later'], stall: ['Hail', 'Done'], road: ['Hail', 'Done'], 'main-red': ['Done'], intake: ['Done'],
    waiting: ['Hail', 'Later'], permission: ['Hail', 'Later'], lookout: ['Done'], human: ['Done', 'Later'], memo: ['Done', 'Later'], trim: ['Done', 'Later'], task: ['Hail', 'Done', 'Later'] };
  var VERB_ACT = { Later: 'snooze', Done: 'done', Hail: 'hail', Land: 'land', Hold: 'hold' };
  function landable(c) { return !!(c && c.slug && +c.pr > 0 && /^[0-9a-f]{40}$/.test(String(c.head || '')) && /^claude\//.test(String(c.branch || ''))); }
  function itemHash(c) { var h = c && c.hash ? String(c.hash) : ''; return /^k[0-9a-f]{15}$/.test(h) ? '' : h; }
  var ACT_KEY_RE = /^[A-Za-z0-9._-]+@claude\/[A-Za-z0-9._/-]+:[^#\n\0]+#D\d+$/;
  function canAnswerAsk(a) { return !!(a && a.answerable !== false && ACT_KEY_RE.test(String(a.key || ''))); }
  function verbsHTML(c) {
    if (!c.key || !c.hash || c.guarded) return '';
    return (VERBS[c.kind] || ['Later']).filter(function (w) {
      return w === 'Hail' ? !!(c.session || c.run) : w === 'Land' ? landable(c) && localServer() : w === 'Hold' ? !!(c.slug && +c.pr > 0) : true;
    }).map(function (w, j) {
      return '<button type="button" class="btn sm' + (j ? ' ghost' : '') + '" data-act="' + VERB_ACT[w] + '" data-card="' + esc(c.key) + '">' + w + '</button>';
    }).join('') + actReceiptHTML(c);
  }
  function actReceiptHTML(c) {   // the newest land or hold answer on its card: a refusal's why, or that it landed or held
    var r = (c.kind === 'pr' || c.kind === 'held') ? cardReceipt(c.key) : null, t = r ? actReceiptText(r) : '';
    return t ? '<span class="st ' + (/^(refused|unclear)$/.test(String(r.state || r.status)) ? 'bad' : 'ok') + ' rcpt" data-k="rcpt-' + esc(c.key) + '">' + esc(t) + '</span>' : '';
  }
  function vscodeHref(root, wt, rel, line) {
    var r = String(root || '').trim().replace(/\/+$/, '');
    if (!r || !wt || !rel || String(wt).split('/').indexOf('..') >= 0 || String(rel).split('/').indexOf('..') >= 0) return '';
    // each segment encoded whole, so a `#` or `?` in a name stays in the path (S6's landing review)
    return 'vscode://file/' + (r.replace(/^\/+/, '') + '/' + String(wt).replace(/^\/+/, '') + '/' + String(rel).replace(/^\/+/, '')).split('/').map(encodeURIComponent).join('/') + (+line > 0 ? ':' + Math.floor(+line) : '');
  }
  function vscodeBtn(d, c) {
    if (!d || !d.repo || !d.rel || !d.worktree || String(d.rel).split('/').indexOf('..') >= 0 || String(d.worktree).split('/').indexOf('..') >= 0) return '';
    var key = c && c.key ? c.key : d.key;
    if (localServer()) return '<button type="button" class="btn sm ghost" data-act="open" data-key="' + esc(key) + '" title="Open in a new VS Code window">VS Code</button>';
    var href = vscodeHref(get('vscode-root', ''), d.worktree, d.rel, c && c.line);
    return href ? '<a class="btn sm ghost" href="' + esc(href) + '">VS Code</a>' : '<button type="button" class="btn sm ghost" data-act="vscode-root" data-key="' + esc(key) + '" title="Set your local folder once to open in VS Code">VS Code</button>';
  }
  function card(c, verbs) {
    var k = KIND[c.kind] || ['park', c.label || c.kind || 'card'], t2 = [];
    if (c.plan) t2.push('<span>' + esc(c.plan) + '</span>');
    if (c.repo) t2.push('<span class="mono">' + esc(c.repo) + '</span>');
    if (c.by || c.owner) t2.push('<span>' + esc(c.by || c.owner) + '</span>');
    if (c.reversible) t2.push('<span class="' + (c.reversible === 'no' ? 't-irr' : '') + '">Reversible: ' + esc(c.reversible) + '</span>');
    if (c.recommended) t2.push('<span>Recommended: ' + esc(c.recommended) + '</span>');
    if (c.eta) t2.push('<span class="' + (c.overrun ? 't-wait' : '') + '">ETA ' + when(c.eta) + '</span>');
    if (c.cost != null) t2.push('<span class="mono">' + spend(c.cost, c.est) + '</span>');
    if (c.blockers && c.blockers.length) t2.push('<span class="t-bad">blocked: ' + esc(c.blockers.join('; ')) + '</span>');
    if (c.parked && c.parked.length) t2.push('<span>parked: ' + esc(c.parked.join(', ')) + '</span>');
    if (c.open) t2.push('<span>' + esc(c.open) + ' open</span>');
    ['ref', 'keel', 'review', 'evidence', 'digest', 'held', 'rule'].forEach(function (f) { if (c[f]) t2.push('<span class="dim">' + esc(c[f]) + (f === 'rule' && c.action ? ' → ' + esc(c.action) : '') + '</span>'); });
    if (c.updated) t2.push('<span>' + ago(c.updated) + ' ago</span>');
    var lks = links(c);
    var acts = c.kind === 'later' && c.raw_key ? '<button type="button" class="btn sm" data-act="bringback" data-card="' + esc(c.raw_key) + '">Bring back</button>' : verbs ? verbsHTML(c) : '';
    return '<div class="card" data-k="' + esc(c.key || card_id(c)) + '" data-find><span class="st ' + k[0] + '">' + esc(k[1]) + '</span><div class="tt"><div class="t1">' + esc(c.title) + '</div><div class="t2">' + t2.join('') + '</div></div><div class="verbs">' + acts + lks + '</div></div>';
  }
  function card_id(c) { return [c.kind, c.repo, c.ref || c.url || c.session || c.title].join('|'); }
  function cards(list, empty, verbs) { return '<div class="cards">' + (list.length ? list.map(function (c) { return card(c, verbs); }).join('') : '<div class="card empty">' + art('quietNight', 34) + '<span>' + (empty || 'Nothing here.') + '</span></div>') + '</div>'; }
  function grp(id, title, why, list, tone, empty, verbs) {
    return '<section class="grp" id="g-' + id + '" data-k="g-' + id + '"><div class="gh"><h2 class="lbl' + (tone ? ' ' + tone : '') + '">' + title + ' <b>' + N('g-' + id, list.length) + '</b></h2>' + (why ? '<span class="why">' + why + '</span>' : '') + '</div>' + cards(list, empty, verbs) + '</section>';
  }

  /* ── Decide (helm-board-ux S11, the council's board.js: docGroups, docBlock, batchBlock, cardRow, catTabs, spectrum,
     openWhole, step, setMode, takeDoc, yoloSheet). Every question is keel's decision component (S8's seams): drawn here
     from the poll's fields with decision.css's markup, keyed by keel's controller (window.KDC: ↑ ↓ rows, ← →, Return,
     Return again for a one-way pick, R, A–F, J K, the words exclusive with a letter), one id per question across docs
     (`card-q<encoded key>`, its number in `data-n`). The picks are this browser's (`helm-drafts`), saved locally until S4's
     writer takes them; the mode switch is too (`helm-modes`, per ship in S12's shape, else per doc), the doc's own mode
     (its branch's or task's, what the skipper answers by) its start. ── */
  // the skipper modes as keel's decision component names them, one list for Decide's doc switch (S11) and a ship's (S12)
  var MODES = ['ask', 'auto', 'dnd', 'yolo'];
  var MODE_SAYS = (window.KDC && window.KDC.MODE_SAYS) || { ask: 'nothing answers but you', auto: 'takes the safe picks (helm\'s default mode)',
    dnd: 'takes safe and irreversible picks; holds money, deletion, publish, a third party', yolo: 'takes every plain pick, unmarked ones too; while one is reopened, conditional or has no pick, takes nothing' };
  var TAKES = { ask: [], auto: ['safe'], dnd: ['safe', 'irreversible'], yolo: ['safe', 'irreversible', 'held'] };
  var YOLO_STOPS = ['reopened', 'conditional', 'no pick', 'no set', 'no tier'];   // keel's stops, and a row the board could not tier
  var TIER_SAYS = { safe: 'Reversible: yes — auto, dnd and yolo would take it', irreversible: 'Reversible: no — dnd and yolo would take it; your pick asks for its confirm',
                    held: 'held — only yolo would take it; your pick asks for its confirm', yours: 'yours — no mode takes it', unmarked: 'yours — dnd holds it; plain yolo takes it' };   // keel's DECISION_TIER_SAYS
  var REC_RE = /^[*_]*([A-Z])[*_]*(?:$|\s*[—–:,.;-])/;   // keel's REC_LETTER_RE, for a row the poll read before S11
  V.irr = {}; V.cat = /^(all|decisions|land|stuck|waiting|people|later)$/.test(q.get('cat') || '') ? q.get('cat') : 'all'; V.step = {};
  function hid(s) { var h = 5381; for (var i = 0; i < s.length; i++) h = ((h << 5) + h + s.charCodeAt(i)) | 0; return (h >>> 0).toString(36); }
  function itemOf(c) { return String(c.item || String(c.key || '').split('#').pop()); }
  function qidOf(c) {   // fixed-width UTF-16 units keep every distinct key distinct, and are safe in CSS selectors
    var s = String(c.key), id = 'q';
    for (var i = 0; i < s.length; i++) id += ('0000' + s.charCodeAt(i).toString(16)).slice(-4);
    return id;
  }
  // course-priority: a conditional's one-way class (`held:<class>`, `irreversible`), keel's third tier field where one is;
  // the shared component's R then confirms first, as for a one-way letter; `unmarked` (no Reversible line) makes R refuse it
  // a conditional row always carries the third field (`reversible` where keel names none), so one lacking it comes from a
  // helmlib older than the field: it reads `unmarked` and R refuses until the next poll (fail-closed, as tierOf)
  // only the word `reversible` reads as reversible: a row that names tier and class apart, or a word this board does not
  // know, is `unmarked` too
  function onewayOf(c) { var kt = Array.isArray(c.tier) ? c.tier : [c.tier, c.cls];
    if (kt[1] !== 'conditional') return '';
    var ow = String(kt[2]);
    return ow === 'reversible' ? '' : /^(held:.*|irreversible)$/.test(ow) ? ow : 'unmarked'; }
  // the whole `➤ Recommended:` of a conditional, which the owner takes as written: the poll cuts `recommended` at 80
  // characters, so a longer one is read from the item's own text (keel's REC_LINE_RE, its lines joined to where keel ends
  // them: a plain list line is still the recommendation's); where the row carries no such text, or the item's own cap cut
  // it, a cut one says so
  var REC_STOP = /^\s*(?:(?:(?:[-*]|\d+\.)\s+)?➤|>|#{1,6}\s|---\s*$|```|~~~|[*_]*open feedback|(?:[-*]\s+)?[*_]*Pick[*_]*\s*:[*_]*\s*[*_]*(?:any|one)[*_]*\s*$|(?:(?:[-*]|\d+\.)\s+\*{0,2}|\*\*)D\d+\*{0,2}\s*[—–.:-])/i;
  function optLine(l, x) { return new RegExp('^\\s*(?:[-*]\\s+)?\\*{0,2}' + x + '\\*{0,2}\\s*[—–-]\\s+\\S').test(l); }
  function recWhole(c) {
    var raw = String(c.recommended || ''), one = function (x) { return x.replace(/\s+/g, ' ').trim(); }, rec = one(raw);
    if (raw.length < 80) return rec;
    var item = String((c.section || {}).item || ''), ls = item.split('\n');
    function opts(j) { return optLine(ls[j], 'A') && ls.slice(j + 1).some(function (l) { return optLine(l, 'B'); }); }
    for (var i = 0; rec && i < ls.length; i++) {
      var m = /^\s*(?:(?:[-*]|\d+\.)\s+)?➤ Recommended:(.*)$/.exec(ls[i]); if (!m) continue;
      var w = m[1];
      for (var j = i + 1; j < ls.length && ls[j].trim() && !REC_STOP.test(ls[j]) && !opts(j); j++) w += ' ' + ls[j];
      w = one(w); if (w.indexOf(rec) === 0) return j >= ls.length && / …$/.test(item) ? w + ' (cut here: the doc has the whole)' : w;
    }
    return rec + '… (cut here: More shows the whole)';
  }
  function condUnmarked(c) { return onewayOf(c) === 'unmarked'; }
  function tierOf(c) {   // keel's tier as the poll read it; a row without one (a row carried from before S11, a doc keel could not
    // tier) is yours: its Reversible line alone would skip keel's held classes, so no mode takes it (fail-closed)
    // the poll's `tier` is keel's [tier, class] (S12's shape); a row that names them apart (`tier`, `cls`) reads the same
    var kt = Array.isArray(c.tier) ? c.tier : [c.tier, c.cls];
    var opts = (c.options || []).map(function (o) { return o[0]; }), keel = /^(safe|irreversible|held|yours)$/.test(kt[0] || '');
    // a row with a tier and no rec field (a poll from before S11, a row carried forward) reads the letter as a row before
    // S11 did (the landing review)
    // the poll drops an empty value, so keel's '' never arrives: a question keel made yours (conditional, no pick) reads no
    // letter from its prose (round 2's review)
    var rec = c.pick_mode === 'any' || keel && ('rec' in c || kt[0] === 'yours') ? String(c.rec || '') : ((REC_RE.exec(String(c.recommended || '').trim()) || [])[1] || '');
    if (c.pick_mode === 'any') {
      var rs = rec.split(' + ');
      if (!(opts.length && (rec === 'none' || rs.every(function (l, i) { return opts.indexOf(l) >= 0 && rs.indexOf(l) === i; })))) rec = '';
    } else if (opts.indexOf(rec) < 0) rec = '';
    if (keel) return { tier: kt[0], cls: String(kt[1] || ''), rec: rec };
    return !String(c.recommended || '').trim() ? { tier: 'yours', cls: 'no pick', rec: '' } : { tier: 'yours', cls: 'no tier', rec: rec };
  }
  function docs() { return queue().docs || []; }
  function allDocCards(d) { var K = byKey(); return (d.items || []).map(function (k) { return K[k]; }).filter(Boolean); }
  function docCards(d) { var lk = laterKeys(); return allDocCards(d).filter(function (c) { return !lk[c.key]; }); }
  function modeKey(d) { return d.ship_id ? 'ship:' + d.ship_id : 'doc:' + d.key; }
  function docShip(d) { return d.ship_id ? shipOf(d.ship_id) : null; }   // its row on the timeline (S12), when the poll lists one
  // A doc of a ship keeps a pick made here under the ship's id in S12's shape ({mode, at, from}), listed on the timeline or
  // not, so Decide and the ship's page share it and a row coming or going keeps it; while listed it stands only under
  // S12's `from` rule (localPick). Without a pick the doc reads its own mode, d.mode: its branch's or task's, which is
  // what the skipper answers by and may sit below the ship's (the landing review); the ship's mode only when d.mode is unread
  function shipPick(d) {
    var r = docShip(d), o = localModes(), x = o[d.ship_id];
    var ok = x && typeof x === 'object' && MODES.indexOf(x.mode) >= 0;
    // a pick made while the ship was not listed was made over the doc's own mode (`over: 'doc'`): once listed it stands
    // while that mode stands, where S12's rule would judge it against the ship's and drop it unsaid (round 2's review)
    if (r) return ok && x.over === 'doc' ? (x.from === (d.mode || null) ? x.mode : null) : localPick(r);
    if (ok) return x.over !== 'doc' || x.from === (d.mode || null) ? x.mode : null;   // unlisted: the same newer-word rule
    return typeof o['ship:' + d.ship_id] === 'string' ? o['ship:' + d.ship_id] : null;   // a pick kept before the S12 merge
  }
  // a doc with no ship keeps its pick as {mode, at, from}: it stands while the doc's own mode is the one it was made over, so
  // a mode set since (the command line, a skipper) is the newer word, as S12's rule says for a ship (the landing's review,
  // round 1); a bare string kept before that is read as made over an unknown mode, and ignored
  function docPick(d) {
    var x = localModes()[modeKey(d)];
    return x && typeof x === 'object' && MODES.indexOf(x.mode) >= 0 && x.from === (d.mode || null) ? x.mode : null;
  }
  function docMode(d) {
    var r = docShip(d), m = d.ship_id ? shipPick(d) || d.mode || (r && shipMode(r)) : docPick(d) || d.mode;
    return MODES.indexOf(m) >= 0 ? m : 'ask';   // no run, no mode: nothing answers it
  }
  // An open item whose Answer box is filled takes the owner's signed answer alone (helmlib.signed_only). A page with no
  // local token sends by the room, which signs nothing: it offers no pick there, counts none and sends none
  function locked(c) { return !!(c && c.signed_only) && !localToken(); }
  // its words box stays while the owner is in it, beside why and the roads (dqHTML's `held`), and the card turns once it lets
  // go: a box taken from under the typing lost the rest of the answer, and the letters typed on were the board's keys
  function signedOnly(c) {
    var a = document.activeElement, s = locked(c) && a && a.id && a.id.indexOf('free-') === 0 && a.closest('.dq[data-item]');
    return locked(c) && !(s && s.dataset.k === c.key);
  }
  function sendable(K, doc, items) {   // a doc's drafts less those this page cannot send; K: byKey(), read once by the caller
    var o = {};
    Object.keys(items || {}).forEach(function (it) { if (!locked(K[doc + '#' + it])) o[it] = items[it]; });
    return o;
  }
  function unsent(K, d, only) {   // how many drafts this page cannot send (Copy still can), in every doc or in ONLY
    return Object.keys(d).reduce(function (a, k) { return a + (only && k !== only ? 0 : Object.keys(d[k]).length - Object.keys(sendable(K, k, d[k])).length); }, 0);
  }
  function draftOf(d, c) { var x = signedOnly(c) ? null : (drafts()[d.key] || {})[itemOf(c)]; return x ? x.text : ''; }
  // a stop answered elsewhere (doneRung: its page's Save, or a Save here the writer took) stops nothing, as decision.js's
  // open_ reads it (the landing review, item 11)
  function yoloStops(d) { return allDocCards(d).some(function (c) { return !draftOf(d, c) && !doneRung(c) && YOLO_STOPS.indexOf(tierOf(c).cls) >= 0; }); }
  function takes(d, c, m) {
    var t = tierOf(c); m = m || docMode(d);
    if (t.cls === 'pre-filled') return false;
    return m === 'yolo' ? !yoloStops(d) && (TAKES.yolo.indexOf(t.tier) >= 0 || t.cls === 'unmarked') : TAKES[m].indexOf(t.tier) >= 0;
  }
  function stateOf(d, c) { return draftOf(d, c) ? 'picked' : doneRung(c) ? 'done' : takes(d, c) ? 'taken' : 'owed'; }
  // An item answered where the poll has not read it yet: a Save on its Course page that keel's watch saw (a `page` rung,
  // pushed by helm's listener within seconds), or a Save here the board's writer took (drained, committed, pushed). Until
  // the poll drops its card it reads answered, never owed again (the owner, 2026-12-13: "if I answer questions in a course
  // doc, they don't reflect on the board"; and a drained draft used to leave the card owed until the next render). A
  // rung older than DONE_HOURS, or a card keel reopened, reads owed again: the answer did not reach the doc in that time.
  // A page Save counts only while the lookout's pass has not refused or held it (helm_render.page_rungs: `taken`, or
  // `page` before the pass) and only when keel judged its viewer the owner's: a collaborator's Save is no owner's answer
  // (issue [page-rung-outcome]). Either rung counts only for the question it answered: its item hash (the envelope's,
  // the page's at the commit it showed) must equal the card's, so a question revised by a design pass, or cleared and
  // asked again, under the same Dn stays owed (issue [donemap-hash]). A rung with no hash (a receipt drained, or a note
  // a watch wrote, before the hash rode on it) or no `owner` matches no card: the card reads owed, one more look for the
  // owner, where the old key-only match would drop a question owed from the count unseen; such rungs age out in
  // DONE_HOURS, so the cost ends with them
  var DONE_HOURS = 6, DM = null;
  function doneMap() {
    if (DM) return DM;
    var rs = receipts(), now = Date.now() / 1000, m = Object.create(null);
    Object.keys(rs).forEach(function (k) {
      var x = rs[k]; if (!x || typeof x !== 'object' || !x.key || !x.hash) return;
      var st = x.state || x.status, at = +x.at || 0, mk = x.key + '|' + x.hash;
      if (now - at > DONE_HOURS * 3600) return;
      if (!(x.kind === 'page' ? (st === 'page' || st === 'taken') && x.owner === true : (x.kind === 'answer' || x.kind === 'take') && k === x.id && DRAINED_STATES[st])) return;
      if (!m[mk] || at > (+m[mk].at || 0)) m[mk] = x;
    });
    return (DM = m);
  }
  function doneRung(c) { var h = itemHash(c); return c && !c.reopened && h ? doneMap()[c.key + '|' + h] || null : null; }
  function doneLabel(r) {
    if (!r) return '';
    var st = r.state || r.status, when = hhmm(ts(r.at));
    if (r.kind === 'page') return 'answered on its page' + (r.pick && r.pick !== 'words' ? ' · ' + r.pick : '') + ' · ' + when + ' · ' + (st === 'taken' ? 'in git' : 'reaching git');
    return 'saved here · ' + ({ drained: 'the writer has it', committed: 'committed', pushed: 'in git', pending: 'waits for its worktree', 'not pushed': 'committed, not pushed', delivered: 'delivered' }[st] || st) + ' · ' + when;
  }
  // The words the owner last gave for an item, wherever they wait: a Save here in any state (sent, refused, waiting to be
  // taken again) or a Save on its Course page. Shown on its card until the doc's own Answer replaces the card, in every
  // browser, since the receipt carries the words (the owner, 2026-12-13: "I want to see reasonably recent version of
  // answers I have already provided"; four answers refused "diverged" showed nowhere once their drafts were gone)
  var GIVEN_HOURS = 72, GM = null;
  function givenMap() {
    if (GM) return GM;
    var rs = receipts(), now = Date.now() / 1000, m = Object.create(null);
    Object.keys(rs).forEach(function (k) {
      var x = rs[k]; if (!x || typeof x !== 'object' || !x.key || k !== x.id && x.kind !== 'page') return;
      if (!(x.kind === 'answer' || x.kind === 'take' || x.kind === 'page')) return;
      if (x.kind === 'page' && x.owner !== true) return;   // "You answered": never a collaborator's Save (issue [page-rung-outcome])
      var at = +x.env_at || +x.at || 0, words = x.kind === 'page' ? x.pick : x.text;
      if (!words || words === 'words' || now - at > GIVEN_HOURS * 3600) return;
      if (!m[x.key] || at > (+m[x.key].at2 || 0)) m[x.key] = { at2: at, words: String(words), r: x };
    });
    return (GM = m);
  }
  function givenHTML(c) {
    var g = c && givenMap()[c.key]; if (!g) return '';
    var st = g.r.state || g.r.status, how = g.r.kind === 'page' ? 'on its page' : 'here';
    // a page Save the lookout's pass refused or held says so, with its why: the card is owed again (issue [page-rung-outcome])
    var state = g.r.kind === 'page' ? (st === 'refused' || st === 'held' ? st + (g.r.why ? ' — ' + g.r.why : '') : st === 'taken' ? 'in the doc' : 'reaching the doc')
      : (formatReceipt(g.r) || {}).label || st;
    return '<p class="dq-given' + (st === 'refused' ? ' bad' : '') + '" data-k="given" title="The answer you last gave for this item, until the doc shows it">You answered ' + how + ' at ' + esc(hhmm(ts(g.at2))) +
      ': <b>' + esc(g.words.length > 160 ? g.words.slice(0, 159) + '…' : g.words) + '</b> · ' + esc(state) + '</p>';
  }
  function dtally() {
    var t = { owed: 0, taken: 0, picked: 0, done: 0, tiers: { safe: 0, irreversible: 0, held: 0, yours: 0 } };
    docs().forEach(function (d) { docCards(d).forEach(function (c) { var s = stateOf(d, c); t[s]++; if (s === 'owed') t.tiers[tierOf(c).tier]++; }); });
    return t;
  }
  function docGroups() {   // the council's three: a step waits, one way or held, the rest oldest first
    var g = { waits: [], oneway: [], rest: [] }, a = document.activeElement, typing = a && a.closest && isField(a) ? a.closest('[data-docid]') : null;
    // a doc whose whole doc is framed inline keeps its group too: a move re-inserts its node, which reloads the frame and
    // scrolls the page back to it (the landing's review)
    var framed = frameDoc && localServer() && !wideFrame() ? $$('#main [data-docid]').filter(function (x) { return x.dataset.docid === frameDoc; })[0] : null;
    docs().forEach(function (d) {
      var cs = docCards(d); if (!cs.length) return;
      // grouped by every item the owner has a word on (owed, picked or answered), never by owed alone: a doc whose last
      // item was picked moved from its group to the end of the rest, some twenty thousand pixels down a night's board,
      // which read as gone before its Save (the owner, 2026-12-13: "the doc should stay ... so I can change the answers")
      var owed = cs.filter(function (c) { return stateOf(d, c) !== 'taken'; }),
        at = (typing && typing.dataset.docid === d.key && typing.closest('.grp')) || (framed && frameDoc === d.key && framed.closest('.grp'));
      // a doc whose field has the focus keeps the group it is drawn in: words typed there must not move it mid-sentence
      if (at && g[at.id.replace(/^g-/, '')]) g[at.id.replace(/^g-/, '')].push(d);
      else if (owed.some(function (c) { return (c.step_waits || []).length; })) g.waits.push(d);
      else if (owed.some(function (c) { var t = tierOf(c).tier; return t === 'irreversible' || t === 'held'; })) g.oneway.push(d);
      else g.rest.push(d);
    });
    // The poll sorts by its original group first. A pick or mode can move a doc to another group here, so its
    // old position cannot decide its age among that group's docs (a newly folded one-way doc used to jump ahead).
    var n = 0; [g.waits, g.oneway, g.rest].forEach(function (l) {
      l.sort(function (a, b) { var x = ts(a.oldest), y = ts(b.oldest); return (x == null ? Infinity : x) - (y == null ? Infinity : y) || a.key.localeCompare(b.key); });
      l.forEach(function (d) { d._no = ('0' + (++n)).slice(-2); });
    });
    return [['waits', 'A step waits', 'answers that unblock a step of a plan', g.waits], ['oneway', 'One way or held', 'irreversible picks and held classes: dnd or yolo would take them, auto never', g.oneway],
            ['rest', 'The rest, oldest first', 'one-question docs batched; each keeps its own Save and its ship\'s mode', g.rest]];
  }
  // the owner's other cards by what they need: the poll's groups, Stuck split from Waiting by the card's kind
  function cardCats() {
    var K = byKey(), o = { memo: [], land: [], stuck: [], waiting: [], people: [] }, off = {};
    (S.later || []).forEach(function (r) { if (r && r.key) off[r.key] = 1; });
    (queue().groups || []).forEach(function (g) {
      g[1].forEach(function (k) {
        var c = K[k]; if (!c || off[k]) return;
        var cat = c.label === 'Embark' ? 'memo' : g[0] === 'land' ? 'land' : g[0] === 'people' || g[0] === 'tasks' ? 'people' :
          /^(stall|road|intake|main-red)$/.test(c.kind) ? 'stuck' : 'waiting';
        o[cat].push(c);
      });
    });
    return o;
  }
  function docShipLink(d) { var r = docShip(d); if (r) return shipLink(r); return d.ship ? '<a class="ship" href="?view=ships" data-view="ships" title="The ship ' + esc(d.ship) + '">' + art('pennant', 13) + esc(d.ship) + '</a>' : ''; }
  function docModesHTML(d) {
    var m = docMode(d);
    return '<span class="modes sm" data-modes="' + esc(d.key) + '" title="Skipper mode for ' + esc(d.ship || 'this doc') + ': ' + esc(MODE_SAYS[m]) + '">' + MODES.map(function (x) {
      return '<button type="button" data-mode="' + x + '" class="' + (x === m ? 'on' : '') + '" title="' + x + ': ' + esc(MODE_SAYS[x]) + '">' + x + '</button>';
    }).join('') + '</span>';
  }
  function buoy(t, w) { return art('buoy', t, t, w || 18); }
  function tierHTML(t) { return '<span class="tier ' + t.tier + '" title="' + esc(TIER_SAYS[t.cls === 'unmarked' ? 'unmarked' : t.tier] + (t.cls ? ' (' + t.cls + ')' : '')) + '"><span class="tb">' + buoy(t.tier) + '</span>' + esc(t.tier + (t.cls ? ' · ' + t.cls : '')) + '</span>'; }
  function tick(s) { return esc(s).replace(/`([^`]+)`/g, '<code>$1</code>'); }   // a one-line text's `code`
  function prose(s) {   // a section's lines as the page shows them: paragraphs, `code`, **bold**; never markup from the doc
    return String(s || '').split(/\n{2,}/).map(function (p) {
      return '<p>' + esc(p).replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>').replace(/\n/g, '<br>') + '</p>';
    }).join('');
  }
  function sectionHTML(c) {   // step 1: the question's own section — its heading, the prose and table above it, its full text
    var s = c.section || {}, t = s.table;
    return '<div class="dq-ctx sect">' + (s.crumb ? '<div class="crumb">§ ' + esc(s.crumb) + '</div>' : '') + prose(s.above) +
      (t && t.head ? '<div class="tblw"><table><thead><tr>' + t.head.map(function (h) { return '<th>' + esc(h) + '</th>'; }).join('') + '</tr></thead><tbody>' +
        (t.rows || []).map(function (r) { return '<tr>' + r.map(function (x) { return '<td>' + esc(x) + '</td>'; }).join('') + '</tr>'; }).join('') + '</tbody></table>' +
        (t.more ? '<div class="dim">and ' + plural(t.more, 'row') + ' more in the doc</div>' : '') + '</div>' : '') +
      (s.item ? '<div class="itm">' + prose(s.item) + '</div>' : '') + (!s.crumb && !s.above && !s.item ? '<p class="dim">The poll carried no section for this question; the whole doc has it.</p>' : '') + '</div>';
  }
  function ctxLine(c) {   // the question's own prose under its title: the item's lines less its options, Reversible and the arrows
    var ls = String((c.section || {}).item || '').split('\n').slice(1).map(function (l) { return l.trim(); });
    // a folded table's lines too (helm-tradeoffs, 2026-11-24: the trade-offs table read as one line of raw pipes): its rows sit in the
    // options; a table that did not fold (no outcome column, options written only as a table, a poll before the field) stays, as on main
    var tr = c.tradeoffs || {}, folded = (c.options || []).some(function (o) { return (tr[o[0]] || []).length; });
    var p = ls.filter(function (l) { return l && !/^[-*]\s+\**[A-Z]\**\s*[—–:.-]/.test(l) && !/^(Pick:|Reversible:|➤)/.test(l) && !(folded && /^\|/.test(l)); }).join(' ');
    return p.length > 240 ? p.slice(0, 240).replace(/\s+\S*$/, '') + ' …' : p;
  }
  function troHTML(cells) {   // a trade-offs row inside its option, as keel's Course page draws it (decision.css's .tro): label over value
    if (!cells || !cells.length) return '';
    return '<span class="tro">' + cells.map(function (x) {
      return '<span class="trc' + (x[2] ? ' when' : '') + '"><span class="trl">' + esc(x[0]) + '</span><span class="trv">' + prose(x[1]).replace(/^<p>|<\/p>$/g, '') + '</span></span>';
    }).join('') + '</span>';
  }
  function waitsHTML(c) { return (c.step_waits || []).length ? '<span class="waits">' + esc(c.step_waits.join(', ')) + ' wait' + (c.step_waits.length === 1 ? 's' : '') + '</span>' : ''; }
  function roadsHTML(d, c) {   // why this page cannot answer a question, and the roads that can
    var file = d.key.split('/').pop(), page = d.course && !d.course_from ? d.course : '';   // a sibling branch's page answers that branch's doc
    return '<div class="dq-cond" data-k="why"><span>This board cannot answer it. The doc holds an answer that settled nothing, and only an answer signed as yours replaces that.</span></div>' +
      '<ul class="dq-roads" data-k="roads" title="Where your answer counts">' +
      (page ? '<li><a href="' + esc(page) + '" target="_blank" rel="noopener">Answer on its Course page ↗</a></li>' : '') +
      '<li>On a Mac: <code>helm board --open</code>, then answer it there</li><li>In chat: tell a session “' + esc(file + ' ' + itemOf(c)) + '” and your letter</li></ul>';
  }
  function signedHTML(d, c) {   // a question this page cannot answer: never a control
    var kept = ((drafts()[d.key] || {})[itemOf(c)] || {}).text || '', id = qidOf(c), n = itemOf(c), t = tierOf(c);
    return '<section class="dq t-' + t.tier + ' signed" id="card-' + id + '" data-id="' + id + '" data-n="' + esc(n) + '" data-k="' + esc(c.key) + '" data-doc="' + esc(d.key) + '" data-signed="1">' +
      '<header class="dq-h" data-k="h"><span class="dq-n">' + esc(n) + '</span><h3 class="dq-t" data-find>' + tick(c.title) + '</h3><span class="dq-m">' + waitsHTML(c) + rungsHTML(c) + tierHTML(t) + (c.updated ? '<span class="age">' + ago(c.updated) + '</span>' : '') + '</span></header>' +
      (ctxLine(c) ? '<div class="dq-ctx">' + prose(ctxLine(c)).replace(/^<p>|<\/p>$/g, '') + '</div>' : '') +
      roadsHTML(d, c) +
      (kept ? '<p class="dq-given" data-k="kept">You wrote here, not sent: <b>' + esc(kept) + '</b></p>' : '') + givenHTML(c) + '</section>';
  }
  function dqHTML(d, c, inSk) {
    if (signedOnly(c)) return signedHTML(d, c);
    var t = tierOf(c), id = qidOf(c), n = itemOf(c), ans = draftOf(d, c), st = stateOf(d, c), m = docMode(d), stp = V.step[c.key] || 0, dr = st === 'done' ? doneRung(c) : null;
    var held = locked(c), opts = held ? [] : c.options || [], multi = c.pick_mode === 'any' && opts.length > 0, rs = multi && t.rec && t.rec !== 'none' ? t.rec.split(' + ') : [];
    var optLetters = opts.map(function (o) { return o[0]; }), picked = '', pickedSet = null, mine = '';
    if (multi) {
      var trimmed = ans.trim();
      if (/^=\s*recommended(?:\s*\(accept all\))?$/i.test(trimmed)) pickedSet = t.rec === 'none' ? [] : t.rec ? rs : null;
      else if (trimmed === 'none') pickedSet = [];
      else if (trimmed) {
        var parts = trimmed.split(' + ');
        if (parts.every(function (l, i) { return optLetters.indexOf(l) >= 0 && parts.indexOf(l) === i; })) pickedSet = parts;
      }
      mine = pickedSet !== null || /^=\s*recommended/i.test(trimmed) ? '' : ans;
    } else {
      picked = ans === '= recommended' ? t.rec : /^[A-Z]$/.test(ans.trim()) ? ans.trim() : '';
      mine = picked || /^=\s*recommended/i.test(ans) ? '' : ans;
    }
    // Keel owns the set grammar and ticks (sync runs after reconciliation). Retain its one-way confirmation
    // only while this same item version remains on screen.
    var prior = multi && document.getElementById('card-' + id), h = String(c.hash || '');
    var confirmed = prior && prior.dataset.confirmed && !!h && prior.dataset.hash === h &&
      prior.dataset.tier === t.tier && prior.dataset.cls === t.cls && (prior.dataset.oneway || '') === onewayOf(c);
    function marked(l) { return multi ? rs.indexOf(l) >= 0 : l === t.rec; }
    function markBox(on) { var lbl = on ? 'Ticked' : 'Not ticked'; return '<span class="box" role="img" title="' + lbl + '"><span class="sr">' + lbl + '</span></span>'; }
    var tr = c.tradeoffs || {}, hasTr = opts.some(function (o) { return (tr[o[0]] || []).length; });
    var plain = opts.map(function (o) { return String(o[1] || ''); }), grid = !inSk && !hasTr && opts.length >= 3 && Math.max.apply(null, plain.map(function (x) { return x.length; })) <= 44;
    var noneOn = !!pickedSet && !pickedSet.length;
    var rows = opts.map(function (o) {
      var on = multi ? (!!pickedSet && pickedSet.indexOf(o[0]) >= 0) : o[0] === picked;
      return '<button type="button" class="opt' + (multi ? ' chk' : '') + (marked(o[0]) ? ' rec' : '') + (on ? ' pick' : '') + '" data-letter="' + esc(o[0]) + '" data-k="o-' + esc(o[0]) + '"><span class="kcw"><span class="kc">' + esc(o[0]) + '</span>' +
        (marked(o[0]) ? '<span class="recflag" title="recommended">' + art('flag', 13) + '</span>' : '') + '</span><span class="ot">' + tick(o[1]) + '</span>' + (multi ? markBox(on) : '<span class="tick"></span>') + troHTML(tr[o[0]]) + '</button>';
    }).join('') + (multi ? '<button type="button" class="opt chk none' + (t.rec === 'none' ? ' rec' : '') + (noneOn ? ' pick' : '') + '" data-none="1" data-k="none" title="Take none of them"><span class="kcw"><span class="kc">∅</span>' +
      (t.rec === 'none' ? '<span class="recflag" title="recommended">' + art('flag', 13) + '</span>' : '') + '</span><span class="ot">None of these</span>' + markBox(noneOn) + '</button>' : '') +
      '<div class="opt free' + (mine.trim() ? ' pick' : '') + (opts.length ? '' : ' open') + '" data-k="free" role="button" tabindex="0" title="Your own words, instead of a letter"><span class="kcw"><span class="kc">✎</span></span>' +
      '<span class="ot" data-k="ot"><textarea id="free-' + id + '" data-k="w" rows="2" placeholder="' + (opts.length ? 'In your words — instead of a letter' : 'Your answer') + '" title="Your answer to ' + esc(n) + ', in your words">' + esc(mine) + '</textarea></span><span class="tick"></span></div>';
    var rec = t.cls === 'conditional' ? recWhole(c) : String(c.recommended || '').trim(), cond = '';
    if (t.cls === 'conditional' && condUnmarked(c)) cond = 'Recommended: ' + esc(rec) + ' <em>— conditional, and its Reversible line is missing: choose it yourself</em>';
    else if (t.cls === 'conditional') cond = 'Recommended: ' + esc(rec) + ' <em>— conditional, so no mode takes it</em><em class="ctk"> — taken as written: the build settles the condition</em>';
    else if (!rec || t.cls === 'no pick') cond = 'No recommended pick <em>— the author left it to you</em>';
    else if (rec !== t.rec) cond = 'Recommended: ' + esc(rec);
    if (held) cond = '';
    else if (c.table_only && !opts.length) cond += (cond ? '<br>' : '') + '<em>No buttons yet: its options are written as a table\'s rows. The author\'s hand-over is refused until they are bullets. Wait for the buttons, or answer in words.</em>';
    var what = t.rec ? (opts.filter(function (o) { return o[0] === t.rec; })[0] || ['', rec])[1] : rec;
    return '<section class="dq t-' + t.tier + (ans || dr ? ' answered' : '') + (dr ? ' elsewhere' : '') + (!inSk && st === 'taken' && !(kdc && kdc.isUnfolded(id)) ? ' folded' : '') + '" id="card-' + id + '" data-id="' + id + '" data-n="' + esc(n) + '" data-k="' + esc(c.key) + '" data-doc="' + esc(d.key) + '" data-item' + (dr ? ' data-elsewhere="1"' : '') +
      ' data-shape="' + (t.cls === 'pre-filled' ? 'old' : 'new') + '" data-tier="' + t.tier + '" data-cls="' + esc(t.cls) + '" data-rec="' + esc(t.rec) + '"' + (onewayOf(c) ? ' data-oneway="' + esc(onewayOf(c)) + '"' : '') + ' data-step="' + stp + '"' +
      (multi ? ' data-pick="any" data-hash="' + esc(c.hash || '') + '"' + (confirmed ? ' data-confirmed="1"' : '') : '') + '>' +
      '<header class="dq-h" data-k="h"><span class="dq-n">' + esc(n) + '</span><h3 class="dq-t" data-find>' + tick(c.title) + '</h3><span class="dq-m">' + waitsHTML(c) + rungsHTML(c) + (multi ? '<span class="pickany" title="Tick any of the options, or none">pick any</span>' : '') + tierHTML(t) + (c.updated ? '<span class="age">' + ago(c.updated) + '</span>' : '') + '</span></header>' +
      (ctxLine(c) ? '<div class="dq-ctx">' + prose(ctxLine(c)).replace(/^<p>|<\/p>$/g, '') + '</div>' : '') + (stp >= 1 ? sectionHTML(c) : '') + (cond ? '<div class="dq-cond"><span class="flagmark">' + art('flag', 13) + '</span><span>' + cond + '</span></div>' : '') + (held ? roadsHTML(d, c) : '') +
      '<div class="opts' + (grid ? ' grid' : '') + '" data-k="opts" role="group" title="Options for ' + esc(n) + (multi ? ': tick any' : '') + '"' + (grid ? ' style="--cols:' + (opts.length === 4 ? 2 : Math.min(3, opts.length)) + '"' : '') + '>' + rows + '</div>' +
      givenHTML(c) + '<div class="confirm ' + ((condUnmarked(c) ? '' : onewayOf(c).split(':')[0]) || t.tier) + '" data-k="confirm"></div><footer class="dq-f" data-k="f"><span class="chip">' + (held ? 'this board cannot send it' : ans ? (dirty(d) ? 'picked · not saved' : 'picked · saved') : dr ? esc(doneLabel(dr)) : 'open') + '</span>' +
      (held ? '' : t.cls === 'conditional' && !condUnmarked(c) ? '<button type="button" class="btn ghost sm" data-act="rec" title="Take the conditional recommendation as written (R): the build settles the condition">Take it as written <span class="k">R</span></button>' :
       t.tier === 'yours' || !t.rec ? '' : '<button type="button" class="btn ghost sm" data-act="rec" title="Take the recommendation (R)">Take the recommendation <span class="k">R</span></button>') +
      '<button type="button" class="btn ghost sm" data-act="more" title="More: its section, then the whole doc (space; less: shift-space)">' + (stp >= 1 ? 'The whole doc' : 'More') + ' <span class="k">␣</span></button>' +
      vscodeBtn(d, c) +
      '<span class="hint"><span class="kc">↑</span><span class="kc">↓</span><span class="kc">←</span><span class="kc">→</span> move · <span class="kc">⏎</span> ' + (multi ? 'tick' : 'choose') + ' · <span class="kc">R</span> recommended</span></footer>' +
      inlineFrame(d, c.key) + '<textarea id="ans-' + id + '" data-k="ans" rows="2" hidden>' + esc(ans) + '</textarea>' +
      '<button type="button" class="fold" data-act="unfold" title="Open it to answer it yourself"><span class="dq-n">' + esc(n) + '</span><span class="ft">' + tick(c.title) + '</span>' +
      '<span class="takes"><span class="who ' + m + '">' + m + ' takes ' + esc(t.rec || 'the pick') + '</span><span class="what">' + tick(what) + '</span></span></button></section>';
  }
  function docMeta(d) {
    var cs = docCards(d), owed = cs.filter(function (c) { return stateOf(d, c) === 'owed'; }), tk = cs.filter(function (c) { return stateOf(d, c) === 'taken'; }).length, waits = [];
    owed.forEach(function (c) { (c.step_waits || []).forEach(function (s) { waits.push(s + ' waits on ' + itemOf(c)); }); });
    // the repo and the age share the first span, as the prototype's repo · kind · date: the phone width hides that span whole
    // (S11's render pass: an age of its own wrapped onto a line alone at 390)
    return docShipLink(d) + '<span>' + esc(d.repo || '') + (d.oldest ? ' · ' + ago(d.oldest) + ' old' : '') + '</span>' +
      '<span><b>' + owed.length + '</b> for you' + (tk ? ' · ' + modeWord(docMode(d)) + ' takes <b>' + tk + '</b>' : '') + '</span>' +
      (waits.length ? '<span class="waits">' + esc(waits.join(', ')) + '</span>' : '') + receiptHTML(d.key);
  }
  function dirty(d) { return !!unsaved(drafts(), saved())[d.key]; }
  // the page opens another branch's copy of the doc: every link to it says so, since a Save there answers that branch's doc
  function fromNote(d) { return d.course && d.course_from ? 'The page deployed from ' + d.course_from + ': read it there, answer here' : ''; }
  function fromTitle(d) { var t = fromNote(d); return t ? ' title="' + esc(t) + '"' : ''; }
  function wholeLink(d, label, cls) {   // no address to open: no href at all, so no click road (a modified or middle one) opens the board itself
    var href = d.course || d.github;
    return '<a class="' + cls + '"' + (href ? ' href="' + esc(href) + '" target="_blank" rel="noopener"' + (localServer() ? '' : fromTitle(d)) : ' role="button" tabindex="0"') + ' data-whole="' + esc(d.key) + '">' + label + '</a>';
  }
  function docActs(d) {
    var safe = docCards(d).filter(function (c) { var t = tierOf(c); return stateOf(d, c) === 'owed' && t.tier === 'safe' && t.rec; }).length;
    return (dirty(d) ? '<button type="button" class="btn sm primary" data-act="savedoc" data-doc="' + esc(d.key) + '">Save this doc</button>' : '') +
      (safe ? '<button type="button" class="btn sm" data-take="' + esc(d.key) + '" title="Take the recommended pick on every safe decision in this doc, once">Take ' + safe + ' safe</button>' : '') +
      vscodeBtn(d, null) + docLink(d) + (d.stop_doc && !d.course ? '<span class="dim">stop doc: no course — page unavailable</span>' : '');
  }
  function docBlock(d) {
    var sub = (String(d.summary || '').replace(/\s+/g, ' ').match(/^.*?[.!?](?=\s|$)/) || [String(d.summary || '')])[0];
    return '<article class="doc" id="doc-' + hid(d.key) + '" data-k="doc-' + esc(d.key) + '" data-docid="' + esc(d.key) + '"><header class="doc-h" data-k="dh"><span class="doc-no">' + d._no + '</span>' +
      '<div class="doc-hl"><h3 class="doc-t" data-find>' + wholeLink(d, esc(d.title), '') + (sub ? ' <span class="sub">— ' + esc(sub.slice(0, 140)) + '</span>' : '') + '</h3>' +
      '<div class="doc-meta">' + docMeta(d) + '</div></div><div class="doc-r" data-k="dr">' + docModesHTML(d) + '<div class="acts">' + docActs(d) + '</div></div></header>' +
      inlineFrame(d, null) + takeallHTML(d) + '<div class="qs" data-k="qs">' + docCards(d).map(function (c) { return dqHTML(d, c); }).join('') + '</div>' + feedbackHTML(d) + '</article>';
  }
  function feedbackHTML(d) {
    var x = (drafts()[d.key] || {}).feedback, id = 'feedback-' + qidOf({ key: d.key });
    // folded at rest, one ghost button per doc: an open box on each of a night's docs grew the feed past G8's ceiling
    // (the finish review, 2026-11-29); a draft or the owner's click draws it open
    if (!(x && x.text) && !V.fbopen[d.key])
      return '<section class="doc-feedback folded" data-k="feedback-' + esc(d.key) + '"><button type="button" class="btn sm ghost" data-act="feedback" data-doc="' + esc(d.key) + '">Open feedback…</button></section>';
    return '<section class="doc-feedback" data-k="feedback-' + esc(d.key) + '"><label for="' + id + '">Open feedback</label>' +
      '<textarea id="' + id + '" data-k="feedback" data-feedback="' + esc(d.key) + '" rows="3" placeholder="Anything these decisions miss?">' + esc(x ? x.text : '') + '</textarea></section>';
  }
  function batchBlock(list, gid) {
    return '<section class="doc batch" data-k="batch-' + gid + '"><div class="qs" data-k="qs">' + list.map(function (d) {
      var c = docCards(d)[0];
      return '<div class="one" id="doc-' + hid(d.key) + '" data-k="one-' + esc(d.key) + '" data-docid="' + esc(d.key) + '"><div class="docline"><span class="doc-no">' + d._no + '</span>' + wholeLink(d, esc(d.title), 'dt') +
        docShipLink(d) + '<span class="dm">' + esc(d.repo || '') + ' · mode ' + modeWord(docMode(d)) + '</span>' + receiptHTML(d.key) + docModesHTML(d) +
        (dirty(d) ? '<button type="button" class="btn sm primary" data-act="savedoc" data-doc="' + esc(d.key) + '">Save</button>' : '') + '</div>' + inlineFrame(d, null) + (c ? dqHTML(d, c) : '') + feedbackHTML(d) + '</div>';
    }).join('') + '</div></section>';
  }
  function spectrum() {
    var t = dtally(), seg = function (n, cls) { return n ? '<i class="' + cls + '" style="flex:' + n + '"></i>' : ''; };
    return '<div class="spec" data-k="spec"><div class="spectrum" title="Tonight by tier">' + seg(t.tiers.yours, 'yours') + seg(t.tiers.held, 'held') + seg(t.tiers.irreversible, 'irreversible') + seg(t.tiers.safe, 'safe') + seg(t.taken, 'taken') + '</div>' +
      '<div class="legend">' + [['yours', 'no mode takes it'], ['held', 'only yolo takes it'], ['irreversible', 'dnd and yolo take it'], ['safe', 'auto, dnd and yolo take it']].map(function (x) {
        return '<span class="tier ' + x[0] + ' bare" title="' + x[1] + '">' + buoy(x[0], 20) + N('lg-' + x[0], t.tiers[x[0]]) + ' ' + x[0] + '</span>';
      }).join('') + '<span class="taken"><b>✓</b> ' + N('lg-taken', t.taken) + ' the skippers take</span></div></div>';
  }
  function catTabs() {
    var t = dtally(), k = cardCats(), cats = [['all', 'All', t.owed + k.land.length + k.stuck.length + k.waiting.length + k.people.length], ['decisions', 'Decisions', t.owed],
      ['land', 'To land', k.land.length], ['stuck', 'Stuck', k.stuck.length], ['waiting', 'Waiting', k.waiting.length], ['people', 'People', k.people.length], ['later', 'Later', (S.later || []).length]];
    return '<div class="cats" role="tablist" data-k="cats">' + cats.map(function (x) {
      return '<button type="button" role="tab" class="cat' + (V.cat === x[0] ? ' on' : '') + '" data-cat="' + x[0] + '">' + x[1] + ' <b>' + N('cat-' + x[0], x[2]) + '</b></button>';
    }).join('') + '</div>';
  }
  function memoRow() {
    var m = cardCats().memo[0]; if (!m) return '';
    var seen = get('memo-read', ''), sig = String(m.key) + '|' + (m.hash || '');
    if (seen === sig) return '';
    var href = m.course || m.github || m.url || '';
    return '<section class="memo-row" id="g-memo" data-k="memo">' + art('memo', 30) + '<div class="mt"><b>' + esc(m.title) + '</b><span>' + esc([m.repo, m.open ? m.open + ' open' : '', m.keel || m.review || ''].filter(Boolean).join(' · ')) + '</span></div>' +
      '<span class="acts">' + (href ? '<a class="btn sm" href="' + esc(href) + '" target="_blank" rel="noopener" data-act="memo-read" data-sig="' + esc(sig) + '" title="' + esc((fromNote(m) ? fromNote(m) + '. ' : '') + 'Opens the memo; read once, it leaves Decide') + '">Read it ↗</a>' :
        '<button type="button" class="btn sm" data-act="memo-read" data-sig="' + esc(sig) + '">Mark it read</button>') + '</span></section>';
  }
  /* ── Your saves: what happened to each answer saved here, from the Save to its card leaving the board (the owner,
     2026-12-13: "were the answers actually written and picked up?"). One line an answer, by doc, read from the receipts:
     sent (waiting for the board's writer), the writer has it, committed, pushed to the doc's branch, then off the board
     once the poll reads the doc answered; a refusal says why. It stays while anything is on its way, and for SAVES_HOURS
     after the newest Save once all are through; folded at rest, open for a few minutes after a Save. ── */
  var SAVES_HOURS = 24, SAVES_OPEN_S = 600;
  var SAVE_STEPS = { sent: 1, drained: 2, pending: 2, retry: 2, 'not drained': 1, committed: 3, 'not pushed': 3, pushed: 4, delivered: 4 };
  function saveRows() {
    var rs = receipts(), now = Date.now() / 1000, K = byKey(), out = [];
    Object.keys(rs).forEach(function (k) {
      var x = rs[k]; if (!x || typeof x !== 'object' || k !== x.id) return;   // each answer once: a doc's copy shares its id
      if (x.kind !== 'answer' && x.kind !== 'take' && x.kind !== 'feedback') return;
      var f = formatReceipt(x); if (!f) return;
      var st = f.state, at = +x.at || 0, step = SAVE_STEPS[st] || 0, gone = !K[x.key] && x.kind !== 'feedback';
      var through = st === 'refused' || (step >= 3 && (gone || x.kind === 'feedback'));
      if (through && now - at > SAVES_HOURS * 3600) return;
      var label = f.label, tone = f.tone;
      if (step >= 3 && gone) { label = f.label + ' · off the board: the doc reads it answered'; tone = 'ok'; }
      else if (step >= 3 && x.kind !== 'feedback' && x.hash) label = f.label + ' · the board drops it at its next pass';
      else if (st === 'sent') label = (now - at < 60 ? 'sent just now' : 'sent ' + ago(at) + ' ago') + ' · waiting for the board\'s writer';
      out.push({ doc: x.doc || String(x.key || '').split('#')[0], item: x.kind === 'feedback' ? 'feedback' : String(x.key || '').split('#')[1] || '', label: label, tone: tone, at: at, done: through });
    });
    return out.sort(function (a, b) { return b.at - a.at || a.doc.localeCompare(b.doc) || a.item.localeCompare(b.item, undefined, { numeric: true }); });
  }
  function savesRow() {
    var rows = saveRows(); if (!rows.length) return '';
    var n = { wait: 0, bad: 0, ok: 0 }, newest = rows[0].at, now = Date.now() / 1000;
    rows.forEach(function (r) { n[r.tone === 'bad' ? 'bad' : r.done ? 'ok' : 'wait']++; });
    var open = V.savesOpen != null ? V.savesOpen : (n.bad > 0 || now - newest < SAVES_OPEN_S);
    var sum = [n.ok ? n.ok + ' through' : '', n.wait ? n.wait + ' on the way' : '', n.bad ? n.bad + ' refused' : ''].filter(Boolean).join(' · ');
    var titles = Object.create(null); docs().concat(skipperDocs()).forEach(function (d) { titles[d.key] = d.title; });
    var by = [], seen = Object.create(null);
    rows.forEach(function (r) { if (!seen[r.doc]) { seen[r.doc] = []; by.push(r.doc); } seen[r.doc].push(r); });
    var body = open ? '<div class="saves-l">' + by.map(function (dk) {
      return '<div class="saves-d"><div class="saves-t">' + esc(titles[dk] || dk.split(':').pop()) + '</div>' + seen[dk].map(function (r) {
        return '<div class="saves-i"><span class="dq-n">' + esc(r.item) + '</span><span class="st ' + r.tone + '">' + esc(r.label) + '</span><span class="age">' + esc(hhmm(ts(r.at))) + '</span></div>';
      }).join('') + '</div>';
    }).join('') + '</div>' : '';
    return '<section class="saves-row' + (n.bad ? ' bad' : n.wait ? ' wait' : ' ok') + '" id="g-saves" data-k="saves"><button type="button" class="saves-h" data-act="saves" data-open="' + (open ? '1' : '0') + '">' +
      '<b>Your saves</b><span>' + plural(rows.length, 'answer') + ' since ' + esc(hhmm(ts(rows[rows.length - 1].at))) + ' · ' + esc(sum) + '</span><span class="sp"></span><span class="k">' + (open ? 'hide' : 'show') + '</span></button>' + body + '</section>';
  }
  function decideHTML() {
    var t = dtally(), k = cardCats(), c = V.cat, vdocs = docs().filter(function (d) { return docCards(d).length; }), h = spectrum() + catTabs() + IDEA.rows() + savesRow() + (c === 'all' ? memoRow() : '') + '<div class="feed" id="feed" data-k="feed">';
    if ((c === 'all' || c === 'decisions') && !t.owed && (vdocs.length || c === 'decisions')) h += '<div class="empty-state" id="g-allanswered" data-k="allanswered">' + art('finishLine', 52) + '<div><b>Every decision is answered or taken.</b> ' + (t.picked ? 'Save what you picked and the skippers sail on.' : 'The skippers sail on.') + '</div></div>';
    if (c === 'all' || c === 'decisions') docGroups().forEach(function (g) {
      if (!g[3].length) return;
      var n = 0; g[3].forEach(function (d) { docCards(d).forEach(function (x) { if (stateOf(d, x) === 'owed') n++; }); });
      // a doc whose field has the focus keeps the shape it is drawn in, as docGroups keeps its group: a poll that takes it
      // from two questions to one would change its key (doc- to one-) and draw it twice (round 1's review)
      var a = document.activeElement, typing = a && a.closest && isField(a) ? a.closest('[data-docid]') : null;
      var many = function (d) { return typing && typing.dataset.docid === d.key ? typing.classList.contains('doc') : docCards(d).length > 1; };
      var multi = g[3].filter(many), single = g[3].filter(function (d) { return !many(d); });
      h += '<section class="grp" id="g-' + g[0] + '" data-k="g-' + g[0] + '"><div class="gh"><h2 class="lbl">' + g[1] + ' <b>' + N('g-' + g[0], n) + '</b></h2><span class="why">' + g[2] + '</span></div>' +
        multi.map(docBlock).join('') + (single.length ? batchBlock(single, g[0]) : '') + '</section>';
    });
    [['land', 'To land', 'ready pull requests and held ones; a held PR names its class', 'ok'], ['stuck', 'Stuck and alarms', 'runs that stopped: the stall\'s class, its rule and evidence', 'bad'],
     ['waiting', 'Waiting on you', 'sessions at a prompt, comments, refused roads, memos — answered where they wait', 'wait'], ['people', 'People', 'your own tasks, and a person\'s', 'park']].forEach(function (x) {
      if (c === 'all' || c === x[0]) h += grp(x[0], x[1], x[2], k[x[0]], x[3] === 'bad' ? 'bad' : '', 'Nothing here tonight.', true);
    });
    if (c === 'later') h += laterGroup();
    if (!vdocs.length && !(queue().groups || []).length && c === 'all') h += '<div class="empty-big" data-k="nothing">' + art('finishLine', 120) + '<p>Nothing is owed. Every decision is taken.</p></div>';
    return h + '</div>';
  }
  function nextMorningMs(addDays) {
    // the clock, never S.as_of: a page whose snapshot is from last night would set a 07:00 already past (S6's landing review)
    var now = Date.now(), p = zp(now), base = dayAdd(now, (p.h >= 7 ? 1 : 0) + (addDays || 0)), t = base + 7 * 3600e3;
    return t + (7 - zp(t).h) * 3600e3;   // a clock change that night moved midnight + 7 h to 06:00 or 08:00 (S6's landing review)
  }
  function nextMorningIso(addDays) { return new Date(nextMorningMs(addDays)).toISOString().replace(/\.\d+Z$/, 'Z'); }
  function wakeLabel(r) {
    if (r.kind === 'done') return 'until it changes';
    var u = ts(r.until);
    if (!u) return 'until it changes';
    var tom = nextMorningMs(0);
    return Math.abs(u - tom) < 5400e3 ? 'wakes 07:00 tomorrow' : 'wakes ' + dt(u, 1);
  }
  function laterGroup() {
    var list = S.later || [];
    return '<section class="grp" id="g-later" data-k="g-later"><div class="gh"><h2 class="lbl">Later <b>' + N('g-later', list.length) + '</b></h2><span class="why">back on the board at 07:00 tomorrow, or now</span></div><div class="cards">' +
      (list.length ? list.map(function (r) {
        var t2 = (r.repo ? '<span class="mono">' + esc(r.repo) + '</span>' : '') + '<span>' + esc(wakeLabel(r)) + '</span>' + (r.at ? '<span>' + ago(r.at) + ' ago</span>' : '');
        return '<div class="card" data-k="later-' + esc(r.key) + '" data-find><span class="st park">' + (r.kind === 'done' ? 'done' : 'later') + '</span><div class="tt"><div class="t1">' + esc(r.title || r.key) + '</div><div class="t2">' + t2 + '</div></div><div class="verbs"><button type="button" class="btn sm" data-act="bringback" data-card="' + esc(r.key) + '">Bring back</button></div></div>';
      }).join('') : '<div class="card empty">' + art('nothingLater', 34) + '<span>Nothing put off: every card is on the board.</span></div>') + '</div></section>';
  }

  /* the controller: keel's KDC on the board's questions, each with its doc's mode and its doc's peers for yolo's stop */
  var kdc = window.KDC && window.KDC.init ? window.KDC : null;
  function skipperDocs() {
    var map = Object.create(null), out = [];
    skippersList().forEach(function (k) {
      (k.asks || []).forEach(function (a) {
        if (!canAnswerAsk(a)) return;
        var dk = a.doc || String(a.key).split('#')[0];
        if (!map[dk]) {
          map[dk] = { key: dk, repo: a.repo || k.scope, branch: a.branch || '', rel: a.rel || '', title: a.doc_title || a.title || dk,
                      ship: a.ship || null, ship_id: a.ship_id || null, mode: 'ask', course: a.course, course_from: a.course_from, github: a.github, worktree: a.worktree, stop_doc: a.stop_doc, items: [] };
          out.push(map[dk]);
        }
        if (map[dk].items.indexOf(a.key) < 0) map[dk].items.push(a.key);
      });
    });
    return out;
  }
  function findDoc(k) { return docs().filter(function (d) { return d.key === k; })[0] || skipperDocs().filter(function (d) { return d.key === k; })[0] || null; }
  function docOf(el) { return findDoc(el && el.dataset.doc); }
  function cardOf(el) { return byKey()[el && el.dataset.k] || null; }
  function writeDrafts() {   // every question's box into the draft store, at once: keel's changed() names none
    $$('#main .dq[data-item]').forEach(function (s) {
      var d = docOf(s), c = cardOf(s), b = document.getElementById('ans-' + s.dataset.id); if (!d || !c || !b) return;
      // only a box the controller changed since the last draw: an untouched one holds that draw's value, and wrote it over
      // a pick another tab of this board saved meanwhile (round 2 of S11's render pass)
      if (b.value !== b.defaultValue && (draftOf(d, c) || '') !== b.value) B.draft(d.key, itemOf(c), b.value.trim() ? b.value : '');
      b.defaultValue = b.value;
    });
  }
  if (kdc) {   // a doc kept in one-question shape while typed in draws fewer questions than it has: keel's DOM-peer count would differ
    var keelStopped = kdc.yoloStopped;
    kdc.yoloStopped = function (q) { var d = q ? docOf(q) : null; return d ? yoloStops(d) : keelStopped(q); };
  }
  if (kdc) kdc.YOLO_STOPS = YOLO_STOPS;
  if (kdc) {   // a one-way R keeps the item's hash it was asked on: a poll that moves it ends the confirm, as voidRec drops
    // a kept R, since a prose recommendation names no letter to compare (round 2's verifier, item 7)
    var keelPick = kdc.pick;
    kdc.pick = function (s, l, how) {
      var r = keelPick.apply(kdc, arguments);
      if (r === 'confirm' && kdc.pending && kdc.pending.h === undefined) {
        var c = cardOf(s);
        kdc.pending.h = c && c.hash != null ? String(c.hash) : null;
        kdc.pending.t = s.dataset.tier;
        kdc.pending.cls = s.dataset.cls;
        kdc.pending.pick = s.dataset.pick || '';
      }
      return r;
    };
    // a words edit keeps the hash its R was taken on: the words deleted, an R whose item a poll edited meanwhile does not
    // come back (the draft would carry the new hash, so voidRec could not tell), nor one on a question R now refuses: it is
    // owed again, and says so. Only a pick saved before the R comes back: saved words may be the very ones just deleted
    var keelFree = kdc.free, freedOn = {};
    kdc.free = function (s) {
      if (kdc.kept(s) === undefined) freedOn[s.dataset.id] = itemHash(cardOf(s));
      return keelFree.apply(kdc, arguments);
    };
    kdc.restore = function (s, was) {
      var c = cardOf(s), d = docOf(s), h0 = freedOn[s.dataset.id], h = itemHash(c);
      var yours = c && recYours(c, tierOf(c));
      if (was !== '= recommended' || !d || !(yours || (h0 && h && h0 !== h))) return was;
      var back = unsave(d.key, itemOf(c));
      if (!(s.dataset.pick === 'any' ? kdc.chosenSet(s, back) : kdc.chosen(s, back))) back = '';
      toast(itemOf(c) + (yours ? ' is yours now (' + yours + ')' : '\'s text changed') + ': your R on it was dropped' + (back ? '; your saved ' + back + ' on it is back' : ''));
      return back;
    };
  }   // keel reads KDC.YOLO_STOPS at every call: the board's list is the one both use
  if (kdc) kdc.init({
    slug: 'helm-board', mode: 'ask',
    modeOf: function (s) { var d = docOf(s); return d ? docMode(d) : 'ask'; },
    peers: function (s) { return $$('#main .dq[data-item]').filter(function (x) { return x.dataset.doc === s.dataset.doc; }); },
    changed: function () { writeDrafts(); soon(); },
    restore: function (s, was) { return kdc.restore(s, was); },
    save: function () { doSave(); },
    flash: function (m) { toast(m); }
  });
  if (window.addEventListener) window.addEventListener('storage', function (e) {
    if (e.key === 'helm-idea-draft') { IDEA.reload(); refresh(); }
    else if (/^helm-(drafts|saved|modes)$/.test(e.key || '')) refresh();
  });   // another tab's picks or idea
  var rt = null;
  function refresh() { clearTimeout(rt); rt = null; render(); }
  function soon() { clearTimeout(rt); rt = setTimeout(refresh, 180); }   // typed words: the counts follow, not every key
  function kstate() { if (!kdc) return null; var c = kdc.K.cur(); return { id: c && c.id, ko: kdc.K.kopt, p: kdc.pending }; }
  function afterRender(ks) {   // keel's classes back on what the reconcile patched: the pick, answered, the folds, the ring, a confirm
    $$('#main textarea[data-feedback]').forEach(function (b) {
      var x = (drafts()[b.dataset.feedback] || {}).feedback, v = x ? x.text : '';
      if (b.value !== v) {
        // a receipt trimmed the sent prefix under the owner's typing: keep the caret where it was in the words left
        var old = b.value, cut = old.length - v.length, s0 = b.selectionStart, s1 = b.selectionEnd;
        b.value = v;
        if (b === document.activeElement && cut > 0 && old.slice(cut) === v)
          b.setSelectionRange(Math.max(0, s0 - cut), Math.max(0, s1 - cut));
      }
      b.defaultValue = v;
    });
    if (!kdc) return;
    $$('#main .dq[data-item]').forEach(function (s) {
      var d = docOf(s), c = cardOf(s), b = document.getElementById('ans-' + s.dataset.id);
      if (d && c && b && (!kdc.pending || kdc.pending.id !== s.dataset.id)) { var v = draftOf(d, c); if (b.value !== v) b.value = v; b.defaultValue = v; }   // the effective store includes picks held in page memory
      kdc.sync(s);
      var w = document.getElementById('free-' + s.dataset.id);
      if (w && w !== document.activeElement) w.defaultValue = w.value;
    });
    kdc.applyMode();
    if (!ks) return;
    // a question a poll turned into one this page cannot answer is none of keel's: no ring, and its confirm ends unasked
    var asked = function (id) { var x = document.getElementById(id); return x && x.dataset.signed ? null : x; };
    var el = ks.id && asked(ks.id);
    if (el) {
      el.classList.add('focus'); kdc.K.i = kdc.items().filter(function (x) { return x.getClientRects().length > 0; }).indexOf(el); kdc.K.kopt = ks.ko;
      var b = kdc.K.btn(el, ks.ko); if (b) b.classList.add('kfocus');
    } else { kdc.K.i = -1; kdc.K.kopt = null; }   // its question left (or none was ringed): the index would name another doc's question
    // the reconcile empties the confirm's box (its drawn markup is empty) while keel's sync keeps `confirming`: draw it again
    var ps = ks.p && asked('card-' + ks.p.id);
    if (ps && !ps.querySelector('.confirm .btns')) {
      // a poll that made it reversible, conditional or reopened, moved the recommendation it named (R) or dropped the
      // letter it named ends the pending pick: nothing is written unasked, and the question is synced (round 3's review)
      // R on a prose recommendation names no letter: its pending null and the question's data-rec '' are the same pick
      // (the Mac render round's review: '' === null cancelled the confirm at the next poll)
      var pc = cardOf(ps), curH = pc && pc.hash != null ? String(pc.hash) : '';
      var moved = (ks.p.pick || '') !== (ps.dataset.pick || '') ||
        (ks.p.h != null ? curH !== ks.p.h : !!curH) ||
        (ks.p.t !== undefined && (ps.dataset.tier !== ks.p.t || ps.dataset.cls !== ks.p.cls));
      var again = !moved && kdc.oneWay && kdc.oneWay(ps) && (ks.p.rec ? (ps.dataset.rec || null) === (ks.p.letter || null) : !!ps.querySelector(ks.p.letter === 'none' ? 'button.opt[data-none]' : 'button.opt[data-letter="' + ks.p.letter + '"]'));
      if (again) { kdc.pending = null; kdc.pick(ps, ks.p.letter, { rec: ks.p.rec }); if (kdc.pending) { kdc.pending.h = ks.p.h; kdc.pending.t = ks.p.t; kdc.pending.cls = ks.p.cls; kdc.pending.pick = ks.p.pick; } } else kdc.cancel();
    }
    else if (ks.p && !ps) kdc.pending = null;
  }
  function step(s, dl) {   // More: 0 the question, 1 its section, 2 the whole doc (framed here locally, the Course page's own tab on spacesheep)
    if (!s) return;
    var fb = s.classList.contains('folded') && s.querySelector('button.fold');
    if (fb && dl > 0) { fb.click(); return; }   // round 2: Space stepped a folded question to a section nobody could see
    var k = s.dataset.k, cur = V.step[k] || 0, nx = Math.max(0, Math.min(2, cur + dl));
    if (nx === cur) return;
    if (nx === 2) { openWhole(docOf(s), s); return; }
    if (cur === 2) closeWhole();
    V.step[k] = nx; refresh();
  }
  // the local page (helm open's server, which has the /doc route) frames the whole doc; anything else is a deploy
  function localServer() { return B.onServer != null ? !!B.onServer : location.protocol === 'http:' && /^(127\.0\.0\.1|localhost)$/.test(location.hostname); }
  B.kdc = kdc;
  // the open whole doc: {doc, k (the question stepped to it, or null for the doc's title)}. Beside the feed it is #pane,
  // outside the reconcile; below 1300 px it is drawn in the page under its question (frameHTML), keyed, so a poll keeps
  // the iframe and never reloads it
  var frameDoc = null, frameAt = null, frameH = 0, frameTh = '';   // frameTh: the theme the doc opened with, in its src for good (a redraw must not reload it)
  document.addEventListener('load', function (e) {   // an inline frame grows to its doc: /doc is this page's origin
    var f = e.target; if (!f || !f.classList || !f.classList.contains('cframe') || !f.closest('.inline-doc')) return;
    try {
      var h = f.contentDocument.documentElement.scrollHeight; if (h > 0) { frameH = Math.max(400, h + 24); f.style.height = frameH + 'px'; }
      // full height leaves the frame no scroll to its #card-Dn: the page scrolls to the question instead (round 1's review)
      var el = frameAt && f.contentDocument.getElementById('card-' + frameAt.split('#').pop());
      var ph = f.previousElementSibling, off = ph && ph.offsetHeight ? (parseFloat(getComputedStyle(ph).top) || 0) + ph.offsetHeight + 12 : 72;   // under the frame's sticky title bar
      if (el) window.scrollTo(0, Math.max(0, f.getBoundingClientRect().top + window.pageYOffset + el.getBoundingClientRect().top - off));
    } catch (x) { /* another origin: it scrolls */ }
  }, true);
  // the frame's page runs no script, so it never follows the board's theme: the board writes it (same origin)
  function frameTheme() {
    var r = document.documentElement, t = r.dataset.theme, night = r.hasAttribute('data-night'); if (t !== 'dark' && t !== 'light') return;
    $$('.cframe').forEach(function (f) {
      try { var d = f.contentDocument.documentElement; d.dataset.theme = t; d.toggleAttribute('data-night', night); }
      catch (x) { /* another origin */ }
    });
  }
  document.addEventListener('load', function (e) { if (e.target && e.target.classList && e.target.classList.contains('cframe')) frameTheme(); }, true);
  document.addEventListener('load', function (e) {   // a helm server started before /doc existed answers its stock 404
    var f = e.target; if (!f || !f.classList || !f.classList.contains('cframe')) return;
    var t = '', ti = ''; try { t = f.contentDocument.body ? f.contentDocument.body.textContent : ''; ti = f.contentDocument.title; } catch (x) { return; }
    if (ti !== 'Error response' || !/Error code: 404/.test(t)) return;
    var d = findDoc(frameDoc);
    f.contentDocument.body.innerHTML = '<p style="font:15px/22px sans-serif;padding:16px">This page\'s server predates the whole-doc view: run <code>helm board --open</code> again for a new one.' +
      (d && (d.course || d.github) ? ' Meanwhile, <a target="_blank" rel="noopener" href="' + esc(d.course || d.github) + '"' + fromTitle(d) + '>' + (d.course_from ? 'the page of ' + esc(d.course_from) : 'the doc\'s own page') + '</a>.' : '') + '</p>';
  }, true);
  function wideFrame() { return innerWidth >= 1300; }
  function frameHTML(d, inline) {
    var th = frameTh, atKey = frameAt ? (byKey()[frameAt] || null) : null;
    var url = '/doc?k=' + encodeURIComponent(d.key) + (th === 'dark' || th === 'light' || th === 'night' ? '&theme=' + th : '') + (frameAt ? '#card-' + frameAt.split('#').pop() : '');
    var hd = '<div class="pane-h"><span class="pt">' + esc(d.title) + ' <span>· the whole doc</span></span>' + (d.course ? '<a class="btn sm ghost" href="' + esc(d.course) + '" target="_blank" rel="noopener"' + fromTitle(d) + '>' + (d.course_from ? 'Page ↗' : 'Open alone ↗') + '</a>' : '') +
      vscodeBtn(d, atKey) + '<button type="button" class="iconbtn" data-act="closewhole" title="Close  esc">✕</button></div><iframe class="cframe" data-k="cframe" title="The whole doc" sandbox="allow-same-origin allow-popups allow-popups-to-escape-sandbox" src="' + esc(url) + '"' + (inline && frameH ? ' style="height:' + frameH + 'px"' : '') + '></iframe>';
    return inline ? '<div class="inline-doc" data-k="frame-' + esc(d.key) + '">' + hd + '</div>' : hd;
  }
  function inlineFrame(d, k) { return frameDoc === d.key && frameAt === k && localServer() && !wideFrame() ? frameHTML(d, true) : ''; }
  function openWhole(d, s) {
    if (!d) return;
    if (!localServer()) {   // D4 C: the deployed board opens the Course page in its own tab, signed in there
      var href = d.course || d.github; if (href) { window.open(href, '_blank', 'noopener'); if (fromNote(d)) toast(fromNote(d)); } else toast('No page for this doc on any host');
      return;
    }
    closeWhole(true);
    frameDoc = d.key; frameAt = s ? s.dataset.k : null; frameTh = document.documentElement.hasAttribute('data-night') ? 'night' : document.documentElement.dataset.theme || ''; if (s) V.step[s.dataset.k] = 2;   // frameTh: night is dark plus data-night, so the frame's first paint carries it
    if (wideFrame()) { document.body.classList.add('paned'); $('#pane').innerHTML = frameHTML(d, false); }
    refresh();
  }
  function closeWhole(quiet) {
    frameDoc = frameAt = null; frameH = 0; frameTh = ''; document.body.classList.remove('paned'); $('#pane').innerHTML = '';
    Object.keys(V.step).forEach(function (k) { if (V.step[k] === 2) V.step[k] = 1; });
    if (!quiet) refresh();
  }
  B.openWhole = function (key) { openWhole(findDoc(key), null); };
  function reframe() {   // across 1300 px the whole doc moves between the pane and the page
    if (!frameDoc) return;
    var d = findDoc(frameDoc), el = frameAt && $$('#main .dq[data-item]').filter(function (x) { return x.dataset.k === frameAt; })[0];
    if (d) openWhole(d, el || null);
  }
  function takeDoc(key) {   // Take N safe: the recommended pick on every safe question still owed, then the irreversible ones behind one confirm
    var d = docs().filter(function (x) { return x.key === key; })[0]; if (!d) return;
    var n = 0, irr = [];
    docCards(d).forEach(function (c) { var t = tierOf(c); if (stateOf(d, c) !== 'owed' || !t.rec) return; if (t.tier === 'safe') { B.draft(d.key, itemOf(c), '= recommended'); n++; } else if (t.tier === 'irreversible') irr.push(c); });
    if (irr.length) V.irr[key] = { n: n, keys: irr.map(function (c) { return c.key; }) };
    else toast('Took ' + plural(n, 'safe pick') + ' · saved in this browser when you Save');
    refresh();
  }
  function takeallHTML(d) {
    var q = V.irr[d.key], K = byKey(), irr = q ? q.keys.map(function (k) { return K[k]; }).filter(function (c) { return c && stateOf(d, c) === 'owed'; }) : [];
    if (!irr.length) return '<div class="takeall" id="ta-' + hid(d.key) + '" data-k="ta" hidden></div>';
    return '<div class="takeall" id="ta-' + hid(d.key) + '" data-k="ta"><span class="tw">Took ' + plural(q.n, 'safe pick') + '. <b>Also the ' + irr.length + ' irreversible?</b> ' + irr.map(function (c) { var t = tierOf(c), o = (c.options || []).filter(function (x) { return x[0] === t.rec; })[0]; return esc(itemOf(c)) + ' → ' + esc(t.rec) + (o ? ': ' + esc(String(o[1]).slice(0, 60)) : ''); }).join(' · ') +
      '</span><button type="button" class="btn sm" data-act="notnow" data-doc="' + esc(d.key) + '">Not now</button><button type="button" class="btn sm go" data-takeirr="' + esc(d.key) + '">Take ' + irr.length + ' irreversible</button></div>';
  }
  function takeIrr(key) {
    var d = docs().filter(function (x) { return x.key === key; })[0]; if (!d) return;
    var q = V.irr[key], keys = q ? q.keys : []; delete V.irr[key];
    // keel's confirmed pick drops any pending one-way confirm: one on a question this bulk take leaves alone is kept,
    // so render's restore draws it again (round 1's verified finding; main's B.draft never touched it)
    var held = kdc && kdc.pending, taken = [];
    docCards(d).forEach(function (c) {
      var t = tierOf(c);
      if (keys.indexOf(c.key) < 0 || stateOf(d, c) !== 'owed' || t.tier !== 'irreversible' || !t.rec) return;
      var s = document.getElementById('card-' + qidOf(c));
      if (kdc && s) { taken.push(s.dataset.id); kdc.pick(s, t.rec, { rec: true, confirmed: true }); }
      else B.draft(d.key, itemOf(c), '= recommended');
    });
    if (held && taken.indexOf(held.id) < 0) kdc.pending = held;
    refresh();
  }
  function setDocMode(key, m) {
    var d = docs().filter(function (x) { return x.key === key; })[0]; if (!d || MODES.indexOf(m) < 0) return;
    // a listed ship's yolo asks with the ship's own confirm, which lists its relayed and guarded asks too (the landing review)
    if (m === 'yolo' && docMode(d) !== 'yolo') {
      if (!docShip(d)) { docYoloSheet(d); return; }
      // its confirm writes as this switch does (putMode): the ship's page's drops a pick equal to the ship's own mode, which
      // would leave a doc whose own mode is lower where it was
      yoloSheet(docShip(d)); var ok = $('#sheet [data-act="yolo-ok"]'); if (ok && ok.setAttribute) ok.setAttribute('data-doc', d.key);
      return;
    }
    putMode(d, m); toast(m + ' on ' + (d.ship || d.title) + ' · ' + MODE_SAYS[m] + ' · saved in this browser');
  }
  function putMode(d, m) {   // a mode change refolds what it takes on every doc it rules, as keel's page-wide switch does: a
    // question opened, or typed into and cleared, under the old mode stayed open under the new one (S11's render pass)
    var o = localModes(), r = docShip(d);
    if (!d.ship_id) o[modeKey(d)] = { mode: m, at: Date.now(), from: d.mode || null };
    else { o[d.ship_id] = r ? { mode: m, at: Date.now(), from: shipMode(r) } : { mode: m, at: Date.now(), from: d.mode || null, over: 'doc' }; delete o['ship:' + d.ship_id]; }
    put('modes', JSON.stringify(o));
    if (kdc && kdc.refold) docs().forEach(function (x) { if (modeKey(x) === modeKey(d)) kdc.refold(allDocCards(x).map(qidOf)); });
    refresh();
  }
  function docYoloSheet(d) {   // yolo's confirm: every held and irreversible pick it would take now, each as written; what still stops it
    // an unlisted ship's pick is made over this doc's own mode (putMode's `over: 'doc'`), and shipPick lets it stand only on
    // the ship's docs in that mode: the confirm lists those alone, or it promises picks the switch never takes (fix round)
    var unlisted = d.ship_id && !docShip(d);
    var mates = docs().filter(function (x) { return modeKey(x) === modeKey(d) && (!unlisted || (x.mode || null) === (d.mode || null)); }), held = [], stops = [];
    mates.forEach(function (x) { var stopped = yoloStops(x); allDocCards(x).forEach(function (c) { if (draftOf(x, c) || doneRung(c)) return; var t = tierOf(c); if (!stopped && (t.tier === 'held' || t.tier === 'irreversible' || t.cls === 'unmarked')) held.push([x, c, t]); if (t.tier === 'yours' && t.cls !== 'unmarked') stops.push([x, c, t]); }); });
    $('#sheet').innerHTML = '<button type="button" class="iconbtn x" data-act="close" title="Close  esc">✕</button><h2>Switch ' + esc(d.ship || d.title) + ' to yolo?</h2><p class="dim">yolo takes every plain pick, held ones included, on ' + (d.ship_id ? (unlisted && mates.length < docs().filter(function (x) { return modeKey(x) === modeKey(d); }).length ? 'every doc of this ship now in ' + esc(d.mode || 'no mode') : 'every doc of this ship') : 'this doc') + '. It would take ' + (held.length ? 'these ' + held.length + ' now, each as written:' : 'no held, irreversible or unmarked pick now.') + '</p>' +
      (held.length ? '<ul class="yolo-list">' + held.map(function (x) { var o = (x[1].options || []).filter(function (y) { return y[0] === x[2].rec; })[0]; return '<li>' + tierHTML(x[2]) + '<div><b>' + esc(x[0].title) + ' · ' + esc(itemOf(x[1])) + '</b> → ' + esc(x[2].rec || x[1].recommended || '?') + (o ? ': “' + esc(o[1]) + '”' : '') + '</div></li>'; }).join('') + '</ul>' : '') +
      // only YOLO_STOPS' classes stop it whole, and only the doc they are in (a doc yolo stops at lists no pick as taken,
      // and a stop names its doc on a ship of several); the rest (pre-filled) it leaves to you
      (stops.length ? '<p class="dim">' + [stops.filter(function (x) { return YOLO_STOPS.indexOf(x[2].cls) >= 0; }), stops.filter(function (x) { return YOLO_STOPS.indexOf(x[2].cls) < 0; })].map(function (l, i) {
        return l.length ? (i ? 'It still stops at ' : 'It takes nothing while ') + l.map(function (x) { return (mates.length > 1 ? esc(x[0].title) + ' · ' : '') + esc(itemOf(x[1])) + ' (' + esc(x[2].cls) + ')'; }).join(', ') + (i ? ': no mode takes yours.' : '.') : '';
      }).filter(Boolean).join(' ') + '</p>' : '') +
      '<p class="dim">The switch is this browser\'s until the board\'s writer is built; the run keeps the mode helm gave it.</p>' +
      '<div class="acts"><button type="button" class="btn" data-act="close">Cancel <span class="k">esc</span></button><button type="button" class="btn primary" data-act="yolo-ok" data-doc="' + esc(d.key) + '">Switch to yolo <span class="k">⏎</span></button></div>';
    openSheet();
  }

  /* ── Fleet, Ships and a ship's page (helm-board-ux S12), from the prototype's fleetHTML, shipsHTML, shipRows, shipCard
     and shipHTML, on S2's data: a timeline row per ship (its bars; its `ladder`: start, due, the projected ETA and its
     slip, shipped, the hill, the money; its repo and mode) and the board's columns, where a card's `plan_id` names its
     ship. A mode picked here is kept in this browser (`helm-modes`) until the board's writer (S4) takes it to the ship. ── */
  var DAY = 864e5, WD = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'], MO = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  function dt(t, withTime) { var p = zp(t); return WD[p.wd] + ' ' + p.d + ' ' + MO[p.mo] + (withTime ? ' ' + hhmm(t) : ''); }
  function md(t) { var p = zp(t); return MO[p.mo] + ' ' + p.d + ' ' + hhmm(t); }   // the ladder's labels: Nov 4 10:00
  function nowMs() { return ts(S.as_of) || Date.now(); }
  var HUES = ['teal', 'violet', 'rose', 'orange', 'green', 'blue', 'gold', 'magenta'];
  function hueOf(id) {   // a ship's own hue, the same on every page and every poll: a hash of its id over the tokens' eight
    if (!id) return 'slate';
    var h = 0; String(id).split('').forEach(function (c) { h = (h * 31 + c.charCodeAt(0)) >>> 0; }); return HUES[h % HUES.length];
  }
  function shipOf(id) { return ships().filter(function (r) { return r.id === id; })[0] || null; }
  function lad(r) { return (r && r.ladder) || {}; }
  function shipName(r) { return r ? r.plan || r.id : ''; }
  function shipLink(r, size) {
    return r ? '<a class="ship" data-hue="' + hueOf(r.id) + '" data-goship="' + esc(r.id) + '" title="' + esc(shipName(r)) + '" href="?view=ship&amp;ship=' + encodeURIComponent(r.id) + '">' + art('pennant', size || 13) + esc(shipName(r)) + '</a>' : '';
  }
  function laterKeys() { var o = Object.create(null); (S.later || []).forEach(function (r) { o[r.key] = 1; }); return o; }
  function inShip(c, id) { return c.plan_id === id || (c.plan_ids || []).indexOf(id) >= 0; }
  function owedOf(id) { var lk = laterKeys(); return owner().filter(function (c) { return inShip(c, id) && !lk[c.key]; }); }
  function steps(r) { var h = (lad(r).hill || {}).steps; if (h) return h; var b = r.bars || []; return [b.filter(function (x) { return /^(built|done|landed|launched)$/.test(x.status); }).length, b.length]; }
  function shipped(r) { return ts(lad(r).shipped); }
  function late(r) { return !!lad(r).late && !shipped(r); }
  // the ladder's slip is rounded to 0.1 d and its `late` is not: an hour past due reads 0.0 d, and amber (round 2)
  function slipC(s, late) { return s == null ? '' : s > 1 ? 'late' : s > 0 || late ? 'warn' : 'ahead'; }
  function slipTone(s, late) { return s > 1 ? 't-bad' : s > 0 || late ? 't-wait' : 't-ok'; }
  function slipT(s, sp) { return (Math.abs(s) < 0.05 ? '' : s > 0 ? '+' : '−') + Math.abs(s).toFixed(1) + (sp ? ' d' : 'd'); }   // on due: 0.0d, no sign
  function spendEst(spent, est) {   // spent / the estimate, the prototype's DC.spend; over the estimate in red
    var e = +est || 0;
    return '<span class="spend mono' + (e && +spent > e ? ' over' : '') + '">' + money(spent || 0) + (e ? '/' + money(e) : '') + '</span>';
  }

  // a doc's plan records no cost: a dash, never a measured-looking zero
  function shipSpend(r) { var L = lad(r); return r.doc && !+L.spent && !+L.est ? '<span class="spend mono" title="A doc\'s plan records no cost">—</span>' : spendEst(L.spent, L.est); }

  /* the skipper modes, as keel's decision component names them: helm's `default` is auto on the page */
  function localModes() { try { return JSON.parse(get('modes', '{}')) || {}; } catch (e) { return {}; } }
  function shipMode(r) { return r.mode === 'default' ? 'auto' : MODES.indexOf(r.mode) >= 0 ? r.mode : null; }
  // a pick made here stands only while the ship is still in the mode it was picked over (`from`): a mode set since,
  // from the command line or by a skipper, is the newer word, and the stale pick is ignored (build review, round 1)
  function localPick(r) { var m = localModes()[r.id]; return m && MODES.indexOf(m.mode) >= 0 && 'from' in m && m.from === shipMode(r) ? m.mode : null; }
  function modeOf(r) { return localPick(r) || shipMode(r); }
  function modeTag(r) {   // the mode where a lane, a row or a header names it: a pick made here says so
    if (r && r.doc) return '<span class="dim">none, a doc\'s plan</span>';   // doc-ships: no plan.json, so no mode to read
    var p = localPick(r);
    return modeWord(modeOf(r)) + (p ? ' <span class="dim mode-here" title="picked in this browser; the ship itself is in ' + esc(shipMode(r) || 'a mode the board cannot read') + '">· here</span>' : '');
  }
  function modeWord(m) { m = MODES.indexOf(m) >= 0 ? m : null; return m ? '<span class="mode-word ' + m + '">' + m + '</span>' : '<span class="dim">mode unread</span>'; }
  function modesHTML(r) {
    var m = modeOf(r);
    return '<span class="modes" data-modes="' + esc(r.id) + '" title="Skipper mode for ' + esc(shipName(r)) + (m ? ': ' + esc(MODE_SAYS[m]) : '') + '">' + MODES.map(function (x) {
      return '<button type="button" data-mode="' + x + '" class="' + (x === m ? 'on' : '') + '" title="' + x + ': ' + esc(MODE_SAYS[x]) + '">' + x + '</button>';
    }).join('') + '</span>';
  }
  function setMode(id, m) {   // the ship's own mode back again drops the local one: nothing is left to take
    var o = localModes(), r = shipOf(id);
    if (r && shipMode(r) === m) delete o[id]; else o[id] = { mode: m, at: Date.now(), from: r ? shipMode(r) : null };
    put('modes', JSON.stringify(o));
    // Decide's docs of this ship refold as its own switch refolds them (putMode): what the new mode takes folds
    if (kdc && kdc.refold) docs().forEach(function (x) { if (x.ship_id === id) kdc.refold(allDocCards(x).map(qidOf)); });
    render();
    toast(m + ' on ' + shipName(r) + ' · ' + MODE_SAYS[m] + ' · saved in this browser');
  }
  function yoloSheet(r) {   // yolo takes held picks too: say which of this ship's open asks it would take, then confirm
    // Later changes attention only: a snoozed ask still counts toward what yolo takes or stops on.
    // One card per item, within this ship: by doc and item, and by repo where both cards name one (a relayed task card
    // may lack the poll card's repo or branch); of two, the one carrying keel's tier stays, wherever it came in the list.
    // A guarded ask reaches a board that strips (strip_guarded, under helm/board-guarded `strip`) with no pick, no tier
    // and no doc, so it is judged neither way and counted apart, as yolo may still take its pick (build review, round 1);
    // on the owner's own board it arrives whole and is judged as any other
    var asks = [], guarded = [];
    // and the questions of the ship's Decide docs: a doc's ship may come from its branch (doc_ship) while its poll cards
    // carry no plan_id, and this confirm is the only warning before yolo takes their held picks (round 2's review)
    var ofDocs = Object.create(null);
    docs().forEach(function (x) { if (x.ship_id === r.id) allDocCards(x).forEach(function (c) { ofDocs[c.key] = 1; }); });
    owner().concat(col('Parked / Relayed')).forEach(function (c) {
      if (c.kind !== 'ask' || !(inShip(c, r.id) || ofDocs[c.key])) return;
      if (c.guarded) { if (guarded.indexOf(c) < 0) guarded.push(c); return; }
      var ref = (c.ref || '').split('#'), rel = c.rel || ref[0], item = c.item || ref[1];
      var same = function (o) {
        if (!(rel && item)) return (o.key || o.ref || card_id(o)) === (c.key || c.ref || card_id(c));
        var oref = (o.ref || '').split('#');
        return (o.rel || oref[0]) === rel && (o.item || oref[1]) === item && (!o.repo || !c.repo || o.repo === c.repo);
      };
      var i = asks.findIndex(same);
      if (i < 0) asks.push(c); else if (!tier(asks[i]) && tier(c)) asks[i] = c;
    });
    // Keel's CONDITIONAL_RE: `none until ...` or `A if ... else B` (else may say **option B**).
    // `ask relay` writes `none` for an item with no pick (and `unmarked` for no Reversible line) onto a task's ask
    function rec(c) { var s = String(c.recommended || '').replace(/\s+/g, ' ').trim(); return c.task && /^none$/i.test(s) ? '' : s; }
    function unmarked(c) { return c.reversible == null || c.reversible === 'unmarked'; }
    function conditional(s) {
      var words = s.replace(/\b(if|else|option)\b/gi, function (w) { return w.toLowerCase(); });
      return /^none\s+until\b/i.test(s) || /^[A-Z]\b.*\bif\b.*\belse\s+[*_]*(?:option\s+)?[A-Z]\b/.test(words);
    }
    function doc(c) {   // a task can ask several docs: its ask:<ship>/<task>#Dn key names no document
      var rel = c.rel || (c.ref || '').split('#')[0];
      return rel ? (c.repo ? c.repo + ':' : '') + rel : c.key && c.key.indexOf('#') >= 0 ? c.key.split('#')[0] : c.key || card_id(c);
    }
    // Keel's own tier, judged on the whole item by the poll (`tier`: [tier, class]), wins over this card's cut fields:
    // the poll keeps 80 characters of a pick, and only keel's text reads the held classes (money, deletion, ...)
    // keel's plain yolo stops on these; `pre-filled` is its tier for an item with no `➤ Recommended:` line (an open one)
    var STOPS = /^(reopened|no pick|no set|conditional|pre-filled)$/;
    function tier(c) { return Array.isArray(c.tier) ? c.tier : /^(safe|irreversible|held|yours)$/.test(c.tier || '') ? [c.tier, String(c.cls || '')] : null; }
    // a Decide doc's question with no keel tier stops yolo there as Decide's own YOLO_STOPS does (round 2's verifier, item 8)
    function stopWhy(c) { var t = tier(c); if (!t && ofDocs[c.key]) { var dt = tierOf(c); if (dt.tier === 'yours' && YOLO_STOPS.indexOf(dt.cls) >= 0) return dt.cls; } return t ? (t[0] === 'yours' && STOPS.test(t[1]) ? t[1] : '') : c.reopened ? 'reopened' : !rec(c) ? 'no pick' : conditional(rec(c)) ? 'conditional' : ''; }
    var stopped = Object.create(null), stops = asks.filter(function (c) { return !!stopWhy(c); });
    stops.forEach(function (c) { stopped[doc(c)] = 1; });   // plain yolo stops the whole doc, writing no picks
    // keel's tier decides alone where the poll gave one; a dnd relay's `held` is the fallback's word
    var takes = function (c) { var t = tier(c); return t ? t[0] === 'held' || t[0] === 'irreversible' || t[1] === 'unmarked' : !!c.held || unmarked(c) || c.reversible === 'no'; };
    var held = asks.filter(function (c) { return takes(c) && !stopped[doc(c)]; });
    var why = function (c) { var t = tier(c); return (t ? t[0] === 'held' : c.held) ? ['held', 'held'] : (t ? t[0] === 'irreversible' : c.reversible === 'no') ? ['irr', 'one way'] : ['park', 'unmarked']; };
    $('#sheet').innerHTML = '<button type="button" class="iconbtn x" data-act="close" title="Close  esc">✕</button><h2>Switch ' + esc(shipName(r)) + ' to yolo?</h2>' +
      '<p class="dim">yolo ' + esc(MODE_SAYS.yolo) + ', on every doc of this ship.' + (held.length ? ' Beyond the safe picks, it would take ' + (held.length === 1 ? 'this one' : 'these ' + held.length) + ' as written:' : ' No held, one-way or unmarked pick is open on this ship' + (guarded.length ? ' that the board can read.' : '.')) + '</p>' +
      (held.length ? '<ul class="yolo-list">' + held.map(function (c) { return '<li><span class="st ' + why(c)[0] + '">' + why(c)[1] + '</span><div><b>' + esc(c.title) + '</b>' + (c.recommended ? ' → ' + esc(c.recommended) : '') + '</div></li>'; }).join('') + '</ul>' : '') +
      (stops.length ? '<p class="dim yolo-stops">It takes nothing on the docs containing these asks: ' + stops.map(function (c) { var w = stopWhy(c); return esc(c.title) + (w === 'reopened' ? ' (reopened)' : w === 'conditional' ? ' (conditional pick)' : w === 'no tier' ? ' (its tier did not read)' : w === 'no set' ? ' (no recommended set)' : ' (no recommended pick)'); }).join('; ') + '.</p>' : '') +
      (guarded.length ? '<p class="dim yolo-guarded">' + (guarded.length === 1 ? 'One guarded ask is' : guarded.length + ' guarded asks are') + ' not judged here: yolo may take ' + (guarded.length === 1 ? 'its pick' : 'their picks') + '; open ' + (guarded.length === 1 ? 'it' : 'them') + ' on this Mac to see.</p>' : '') +
      '<p class="dim">Kept in this browser; the board\'s writer takes it to the ship once it is built.</p>' +
      '<div class="acts"><button type="button" class="btn" data-act="close">Cancel <span class="k">esc</span></button><button type="button" class="btn primary" data-act="yolo-ok" data-ship="' + esc(r.id) + '">Switch to yolo <span class="k">⏎</span></button></div>';
    openSheet();
  }
  // a doc's page: its spacesheep page wherever one is, GitHub's only where no host deployed one (helm-course-links). A
  // page deployed from another branch of the doc says so: a Save there answers that branch's doc, not this card
  function docLink(d) {
    var href = d.course || d.github;
    return href ? '<a class="btn sm ghost page" href="' + esc(href) + '" target="_blank" rel="noopener"' +
      (fromNote(d) ? fromTitle(d) + '>Page ↗' : d.course ? '>Course ↗' : '>GitHub ↗') + '</a>' : '';
  }
  function links(c) {
    var isVs = /^vscode:/.test(c.url || '');
    return docLink(c) + (c.url ? '<a class="btn sm ghost" href="' + esc(c.url) + '"' + (isVs ? '>Open in VS Code' : ' target="_blank" rel="noopener">Open ↗') + '</a>' : '');
  }

  /* ── Fleet: the ships board — a lane per ship (or repo, or whom), a column per status, every other row striped;
     what needs the owner counts and links back to Decide; one line to the Engine room ── */
  var LANES = [['Needs you', 'flag'], ['Blocked', 'bad'], ['Running', 'run'], ['Parked or relayed', 'park'], ['Done today', 'ok']];
  var NEED = { memo: 'memos', pr: 'to land', held: 'to land', stall: 'stuck', road: 'stuck', run: 'stuck', intake: 'stuck',
    'main-red': 'stuck', waiting: 'waiting', permission: 'waiting', lookout: 'waiting', task: 'waiting', human: 'people', todo: 'people', trim: 'memos' };
  function lanesOf(c) {   // a shared document belongs to every ship; the other groupings count its card once
    if (V.group === 'repos') return [c.repo || ''];
    if (V.group === 'whom') return [c.by || c.owner || ''];
    var ids = (c.plan_id ? [c.plan_id] : []).concat(c.plan_ids || []);
    ids = ids.filter(function (id, i) { return id && ids.indexOf(id) === i; });
    return ids.length ? ids : [''];
  }
  function barOf(c) { var r = c.plan_id && shipOf(c.plan_id); return r && c.task ? (r.bars || []).filter(function (b) { return b.id === c.task; })[0] || null : null; }
  // S6 (the charterer design's "On the board"): the rungs that fired for a question, and who charters a ship
  function rungsHTML(c) { return (c.rungs || []).length ? '<span class="rungs" title="the ladder\'s rungs that fired for it">pinged: ' + esc(c.rungs.join(', ')) + '</span>' : ''; }
  function chartersT(r) { var n = +r.charterers || 0, names = r.charter_names || []; return n ? (names.length ? names.join(', ') : plural(n, 'session')) : ''; }
  function fc(cls, c, inner) { return '<div class="fc ' + cls + '" data-k="fc-' + esc(c.key || card_id(c)) + '"' + (c.plan_id ? ' data-hue="' + hueOf(c.plan_id) + '"' : '') + ' data-find>' + inner + '</div>'; }
  function fv(html) { return html ? '<div class="fv">' + html + '</div>' : ''; }
  function needCell(k, n) {
    return '<div class="fc need" data-k="need-' + esc(k) + '"><div class="ft">' + (n.dec ? plural(n.dec, 'decision') : 'No decisions') + '</div><div class="cnts">' +
      Object.keys(n.kinds).sort().map(function (w) { return '<span><b>' + n.kinds[w] + '</b> ' + w + '</span>'; }).join('') + '</div>' +
      fv('<a class="btn sm" href="?view=decide" data-view="decide">Decide →</a>') + '</div>';
  }
  function runCell(c) {
    var b = barOf(c), t0 = b && b.started ? ts(b.started) : ts(c.started) || 0, said = b ? b.progress : c.progress;   // a clock time for today's start alone: yesterday's 15:00 is a day
    var since = t0 ? 'since ' + (sameDay(t0, nowMs()) ? hhmm(t0) : dt(t0)) : c.updated ? ago(c.updated) + ' ago' : '';
    return fc('run', c, '<div class="ft">' + esc(c.title) + '</div><div class="fm">' + [c.by ? esc(c.by) : '', since, silent(c) ? '<span class="t-wait">no word for ' + ago(c.updated || c.started) + '</span>' : c.eta ? '<span class="' + (c.overrun ? 't-wait' : '') + '">ETA ' + when(c.eta) + '</span>' : ''].filter(Boolean).join(' · ') + '</div>' +
      (c.cost != null ? '<div class="fm">' + spendEst(c.cost, c.est != null ? (+c.cost || 0) + (+c.est) : null) + '</div>' : '') +
      (said ? '<div class="fq">“' + esc(said) + '”</div>' : '') + fv(links(c)));
  }
  function blockCell(c) {
    var waits = (c.blockers || []).some(function (x) { return /\bD\d+\b/.test(x); });
    var ev = [c.evidence ? '<span class="dim">' + esc(c.evidence) + '</span>' : '', c.rule ? '<span class="dim">' + esc(c.rule) + (c.action ? ' → ' + esc(c.action) : '') + '</span>' : '',
      c.by ? esc(c.by) : '', c.updated ? ago(c.updated) + ' ago' : ''].filter(Boolean);
    return fc('block', c, (c.kind === 'stall' ? '<span class="st bad">stall</span> ' : '') + '<div class="ft">' + esc(c.title) + '</div>' + (ev.length ? '<div class="fm">' + ev.join(' · ') + '</div>' : '') + (c.blockers && c.blockers.length ? '<div class="fm"><span class="t-bad">' + esc(c.blockers.join('; ')) + '</span></div>' : (ev.length ? '' : '<div class="fm"><span class="t-bad">' + esc(c.status || 'blocked') + '</span></div>')) +
      fv((waits ? '<a class="btn sm" href="?view=decide" data-view="decide">Answer</a>' : '') + links(c)));
  }
  function peopleCell(c) {
    return fc('people', c, '<div class="ft">' + esc(c.title) + '</div><div class="fm">' + esc(c.column || '') + (c.updated ? ' · ' + ago(c.updated) + ' ago' : '') + '</div>' + fv(links(c)));
  }
  function parkCell(c) {
    if (c.kind === 'ask') return fc('relay', c, '<div class="ft">' + esc(c.title) + '</div><div class="fm">an ask relayed to its skipper' + (c.mode ? ' · mode ' + modeWord(c.mode === 'default' ? 'auto' : c.mode) : '') + '</div>' + ((c.rungs || []).length ? '<div class="fm">' + rungsHTML(c) + '</div>' : '') + fv(links(c)));
    var m = [];
    if (c.parked && c.parked.length) m.push('<span class="t-park">parked: ' + esc(c.parked.join(', ')) + '</span>');
    if (c.open) m.push(esc(c.open) + ' open');
    if (c.cost != null) m.push(spendEst(c.cost, c.est != null ? (+c.cost || 0) + (+c.est) : null));
    return fc('park', c, '<div class="ft">' + esc(c.title) + '</div>' + (m.length ? '<div class="fm">' + m.join(' · ') + '</div>' : '') + fv(links(c)));
  }
  function doneCell(c) {
    return fc('done', c, '<div class="ft"><span class="t-ok">✓</span> ' + esc(c.title) + '</div><div class="fm">' + (ts(c.updated) ? hhmm(ts(c.updated)) : 'today') + (c.cost ? ' · ' + spendEst(c.cost) : '') + '</div>');
  }
  function fleetHTML() {
    var lanes = Object.create(null), need = Object.create(null), lk = laterKeys(), own = cols()[0] ? cols()[0].name : '';
    function add(k, j, html) { (lanes[k] = lanes[k] || [[], [], [], [], []])[j].push(html); }
    function addCard(c, j, html) { lanesOf(c).forEach(function (k) { add(k, j, html); }); }
    owner().concat(cols()[1] ? cols()[1].cards || [] : []).forEach(function (c) {
      if (lk[c.key]) return;
      lanesOf(c).forEach(function (k) {
        var n = need[k] = need[k] || { dec: 0, kinds: {} };
        if (c.column === own && c.kind === 'ask') n.dec++;
        else if (c.column === own) { var w = NEED[c.kind] || 'waiting'; n.kinds[w] = (n.kinds[w] || 0) + 1; }
      });
    });
    Object.keys(need).forEach(function (k) { if (need[k].dec || Object.keys(need[k].kinds).length) add(k, 0, needCell(k, need[k])); });
    // another person's cards are listed, not counted: Decide reads the owner's column only (main's people group, round 2)
    (cols()[1] ? cols()[1].cards || [] : []).forEach(function (c) { if (!lk[c.key]) addCard(c, 0, peopleCell(c)); });
    col('Blocked').forEach(function (c) { addCard(c, 1, blockCell(c)); });
    col('Running').filter(function (c) { return !silent(c); }).concat(col('Running').filter(silent)).forEach(function (c) { addCard(c, 2, runCell(c)); });
    col('Parked / Relayed').forEach(function (c) { addCard(c, 3, parkCell(c)); });
    col('Done today').forEach(function (c) { addCard(c, 4, doneCell(c)); });
    // a doc ship (doc-ships) carries no card's plan_id, so it takes a lane only when one rides it, never an empty row
    var order = V.group === 'ships' ? ships().filter(function (r) { return !r.doc || lanes[r.id]; }).map(function (r) { return r.id; }) : [];
    Object.keys(lanes).sort().forEach(function (k) { if (k && order.indexOf(k) < 0) order.push(k); });
    if (lanes['']) order.push('');
    var counts = [0, 0, 0, 0, 0];
    var rows = order.map(function (k) {
      var cells = lanes[k] || [[], [], [], [], []], r = V.group === 'ships' ? shipOf(k) : null;
      cells.forEach(function (x, j) { counts[j] += x.length; });
      var L = lad(r), ln = r ? shipLink(r) + '<div class="lm">' + (r.repo ? esc(r.repo) + ' · ' : '') + modeTag(r) + '</div><div class="lm">' + shipSpend(r) + '</div>' :
        k ? '<span class="' + (V.group === 'repos' ? 'mono lnm' : 'lnm') + '">' + esc(k) + '</span>' :
        '<span class="ship loose">loose</span><div class="lm">' + (V.group === 'ships' ? 'runs and cards with no ship' : V.group === 'repos' ? 'cards with no repo' : 'cards that name no one') + '</div>';
      return '<div class="row" data-k="lane-' + esc(V.group + ':' + k) + '"><div class="ln">' + ln + '</div>' + cells.map(function (x, j) {
        return '<div class="cell' + (x.length ? '' : ' empty') + '" data-k="cell-' + j + '">' + (x.length ? x.join('') : '—') + '</div>';
      }).join('') + '</div>';
    }).join('');
    var h = S.header || {}, relayed = col('Parked / Relayed').filter(function (c) { return c.kind === 'ask'; }).length, foot = [];
    if (h.wip_idle) foot.push('idle WIP PRs <b>' + h.wip_idle + '</b>');
    if (h.stalls_old) foot.push('old stalls <b>' + h.stalls_old + '</b>' + (h.stalls_oldest ? ' (oldest ' + ago(h.stalls_oldest) + ')' : ''));
    if (h.runs_old) foot.push('runs silent over ' + (h.stall_days || 7) + 'd <b>' + h.runs_old + '</b>' + (h.runs_oldest ? ' (oldest ' + ago(h.runs_oldest) + ')' : ''));
    if (h.stalls_landed) foot.push('landed stalls <b>' + h.stalls_landed + '</b>');
    if (relayed) foot.push('relayed asks <b>' + relayed + '</b>');
    foot.push('today <b>' + money(h.today_cost || 0) + '</b>');
    if (weekPct()) foot.push('week <b>' + weekPct() + '</b>');
    return engineLine() +
      '<section class="sec first" data-k="fleet-board"><div class="gh"><h2 class="lbl">The board</h2><span class="why">every run, task and card by ' + V.group + ' and by status; what needs you links back to Decide</span><span class="sp"></span>' +
      '<span class="seg" data-k="groups">' + ['ships', 'repos', 'whom'].map(function (g) { return '<button type="button" data-group="' + g + '" class="' + (V.group === g ? 'on' : '') + '">' + g + '</button>'; }).join('') + '</span></div>' +
      (rows ? '<div class="lanes" data-k="lanes"><div class="row hd" data-k="lanes-hd"><div>Lane</div>' + LANES.map(function (x, j) { return '<div><i class="sd ' + x[1] + '"></i>' + x[0] + '<b>' + N('lane-' + j, counts[j]) + '</b></div>'; }).join('') + '</div>' + rows + '</div>' :
        '<div class="empty-big" data-k="nofleet">' + art('quietNight', 120) + '<p>No runs, tasks or cards on the board.</p></div>') +
      '<div class="lanes-foot" data-k="lanes-foot">' + foot.map(function (x) { return '<span>' + x + '</span>'; }).join('') + '</div></section>';
  }

  /* ── Ships: the ladder of ETAs — one axis of calendar days for every ship, its bar from start to its ETA (elapsed
     in its hue), the due flag, the projected ETA's ring with its slip, a shipped ship's burst; a click unfolds its
     steps with their dependencies as elbows, a broken one red. Below 520 px each ship is a card with a mini axis. ── */
  var AX = [0, 1];
  function X(t) { return (Math.max(-0.01, Math.min(1.01, (t - AX[0]) / (AX[1] - AX[0]))) * 100).toFixed(3) + '%'; }   // past the axis: at its edge
  function frac(t) { return (t - AX[0]) / (AX[1] - AX[0]); }
  function shipEnd(r) { var L = lad(r); return shipped(r) || ts(L.eta) || Math.max(nowMs(), ts(L.due) || 0); }
  function shipStart(r) { var L = lad(r), s = ts(L.start); (r.bars || []).forEach(function (b) { var x = ts(b.started); if (x && (!s || x < s)) s = x; }); return s || nowMs(); }
  function barEnds(r) { var o = {}; (r.bars || []).forEach(function (b) { o[b.id] = ts(b.end) || nowMs(); }); return o; }   // a bar's end never rests on another's span
  function barSpan(r, b, ends) {   // a step's bar: its start (begun) or its projected end less one step, never before what it waits on
    var e = ts(b.end) || nowMs(), s = ts(b.started);
    if (!s) {
      var step = (lad(r).step_len || 3600) * 1000, dep = 0;
      (b.deps || []).forEach(function (d) { dep = Math.max(dep, ends[d] || 0); });
      s = Math.max(dep, e - step);
    }
    return [Math.min(s, e), e];
  }
  function setAxis(list) {
    var now = nowMs(), lo = now, hi = now;
    list.forEach(function (r) { var L = lad(r); lo = Math.min(lo, shipStart(r)); hi = Math.max(hi, shipEnd(r), ts(L.due) || 0); (r.bars || []).forEach(function (b) { hi = Math.max(hi, ts(b.end) || 0); });
      (r.milestones || []).forEach(function (m) { var t = ts(m.on); if (t != null) { lo = Math.min(lo, t); hi = Math.max(hi, t); } }); });
    lo = Math.max(lo, now - 60 * DAY); hi = Math.min(hi, now + 120 * DAY);   // a year-9999 ETA would loop millions of days per row (round 2)
    var a = dayAdd(lo, -1), z = dayAdd(hi, 2);
    if (z - a < 7 * DAY) z = dayAdd(a, 7);   // calendar days in the page's zone: the clocks change
    AX = [a, z];
  }
  function days() { var out = [], d = AX[0]; while (d < AX[1]) { out.push(d); d = dayAdd(d, 1); } return out; }   // calendar days: the clocks change
  function axisRow() {
    var ds = days(), every = ds.length > 45 ? 7 : ds.length > 24 ? 2 : 1, now = nowMs(), h = '<div class="lr axis" data-k="axis"><div class="lc"><span class="axl">Ship · task</span></div><div class="tr">';
    ds.forEach(function (t, i) {
      var d = zp(t), first = i === 0, mo = d.d === 1;
      if (i % every === 0 || mo) h += '<div class="tick" style="left:' + X(t) + '"></div><span class="tl' + (mo ? ' mo' : '') + '" style="left:' + X(t) + '">' + d.d + '</span>';
      if ((first && !ds.slice(1, 4).some(function (x) { return zp(x).d === 1; })) || (mo && !first)) h += '<span class="mo2' + (first ? '' : ' flip') + '" style="left:' + X(t) + '">' + MO[d.mo] + '</span>';   // a month that starts mid-axis sits left of its tick, clear of the now pill
    });
    return h + '<span class="nowp" style="left:' + X(now) + '">now ' + hhmm(now) + '</span><div class="now" style="left:' + X(now) + '"></div></div><div class="sp axl">Spent / est.</div></div>';
  }
  function fitAxis() {   // a day or month label that would overlap another, or the now pill, is hidden: its tick stays
    $$('.lr.axis').forEach(function (row) {
      var labels = $$('.tl, .mo2', row), now = $('.nowp', row), kept = now ? [[now.getBoundingClientRect(), 'now']] : [];
      labels.forEach(function (l) { l.classList.toggle('ax-hid', false); });
      // the first of each month and the month names before the plain days; a month name has its own line (its top),
      // so it meets only the now pill and the other month names
      var first = function (l) { return l.classList.contains('mo') || l.classList.contains('mo2') ? 0 : 1; };
      labels.sort(function (a, b) { return first(a) - first(b); });
      labels.forEach(function (l) {
        var r = l.getBoundingClientRect(), line = l.classList.contains('mo2') ? 'mo2' : 'tl';
        if (!r.width) return;
        var hit = kept.some(function (k) { var o = k[0]; return (k[1] === 'now' || k[1] === line) && r.left < o.right + 4 && r.right > o.left - 4 && r.top < o.bottom && r.bottom > o.top; });
        if (hit) l.classList.toggle('ax-hid', true); else kept.push([r, line]);
      });
    });
  }
  var WK = { k: null, h: '' };
  function weekends() { var k = AX.join(',') + '|' + (zone() || ''); if (WK.k === k) return WK.h; var h = ''; days().forEach(function (t) { var d = zp(t).wd; if (d === 0 || d === 6) { var n = dayAdd(t, 1); h += '<div class="tw" style="left:' + X(t) + ';width:calc(' + X(n) + ' - ' + X(t) + ')"></div>'; } }); WK = { k: k, h: h }; return h; }
  function tcls(b) {
    var s = b.status;
    return /^(done|landed|launched)$/.test(s) ? 'done' : s === 'built' ? 'built' : s === 'running' ? 'running' : s === 'failed' ? 'failed' : s === 'blocked' || (s === 'planned' && b.blockers && b.blockers.length) ? 'blocked' :
      s === 'parked' || s === 'relayed' ? 'parked' : s === 'waiting' || b.kind === 'human' ? 'human' : 'planned';
  }
  var CHIP = { done: 'ok', built: 'run', running: 'run', planned: 'park', blocked: 'bad', failed: 'bad', parked: 'park', human: 'flag' };
  function tlabel(b, e) {
    var c = tcls(b), fl = (b.flags || []).map(function (f) { return ' <span class="t-flag">⚑' + esc(f) + '</span>'; }).join('');
    return (c === 'done' ? '<span class="t-ok">done ' + dt(e).slice(4) + '</span>' : c === 'built' ? '<span class="t-run">built ' + dt(e).slice(4) + '</span>' : c === 'running' ? '<span class="t-run">running · ' + dt(e, 1).slice(4) + '</span>' :
      c === 'blocked' ? '<span class="t-bad">' + esc((b.blockers || []).join('; ') || 'blocked') + '</span>' : c === 'failed' ? '<span class="t-bad">failed · fix round</span>' :
      c === 'parked' ? '<span class="t-park">' + esc(b.status) + '</span>' : c === 'human' ? '<span class="t-flag">' + (b.status === 'waiting' ? 'waits on you' : 'a person\'s') + '</span>' :
      (b.projected ? '<span class="t-wait">' + esc(b.projected) + '</span> · ' : '') + dt(e).slice(4)) + (b.overrun && c !== 'failed' && c !== 'done' && c !== 'built' ? ' · <span class="t-wait">past its ETA</span>' : '') + fl;
  }
  function milestoneRows(r) {
    return (r.milestones || []).map(function (m, i) {
      var t = ts(m.on);
      return '<div class="lr milestone" data-k="ms-' + esc(r.id) + '-' + i + '"><div class="lc"><b class="ms-name">' + esc(m.name) + '</b></div><div class="tr">' + weekends() + '<div class="now" style="left:' + X(nowMs()) + '"></div>' +
        (t == null ? '<span class="dim">no date</span>' : '<i class="ms-mark" style="left:' + X(t) + '"></i><span class="tlab' + (frac(t) > 0.8 ? ' flip' : '') + '" style="left:' + X(t) + '">' + dt(t, 1) + '</span>') + '</div><div class="sp">' + esc(m.open || 0) + ' open</div></div>';
    }).join('');
  }
  function milestoneList(r) {
    return (r.milestones || []).length ? '<ul class="milestones">' + r.milestones.map(function (m) {
      var t = ts(m.on);
      return '<li><b>' + esc(m.name) + '</b><span>' + (t == null ? 'no date' : dt(t, 1)) + ' · ' + esc(m.open || 0) + ' open</span></li>';
    }).join('') + '</ul>' : '';
  }
  function shipRow(r, open) {
    var L = lad(r), now = nowMs(), st = shipStart(r), due = ts(L.due), eta = ts(L.eta), shp = shipped(r), end = shipEnd(r), owed = owedOf(r.id).length, sc = slipC(L.slip_days, L.late), n = steps(r);
    var flip = shp ? true : frac(end) > (innerWidth < 900 ? 0.6 : 0.78), id = esc(r.id);
    var h = '<div class="lr ship-row' + (open ? ' open' : '') + (shp ? ' shipped' : '') + '" data-toggle="' + id + '" data-hue="' + hueOf(r.id) + '" data-k="sr-' + id + '"><div class="lc"><div class="l1"><span class="chev"></span>' + shipLink(r) +
      (owed ? '<span class="owed" title="' + plural(owed, 'card') + ' for you">' + owed + '<span class="ow-w"> for you</span></span>' : '') + '</div><div class="lm">' + (r.repo ? esc(r.repo) + ' · ' : '') + modeTag(r) + ' · ' + n[0] + '/' + n[1] + ' built</div></div>' +
      '<div class="tr">' + weekends() + '<div class="now" style="left:' + X(now) + '"></div><div class="sbar" style="left:' + X(st) + ';width:calc(' + X(end) + ' - ' + X(st) + ')"><div class="el" style="width:' + Math.min(100, Math.max(0, (now - st) / Math.max(1, end - st) * 100)).toFixed(1) + '%"></div></div>' +
      (due ? '<div class="duef" style="left:' + X(due) + '" title="due ' + dt(due, 1) + '">' + art('dueFlag', 14) + '</div>' : '') +
      (shp ? '<div class="etar fin" style="left:' + X(shp) + '" title="shipped">' + art('burstMark', 22) + '</div><span class="etal fin flip" style="left:' + X(shp) + '">shipped ' + md(shp) + '</span>' :
        eta ? '<div class="etar ' + sc + '" style="left:' + X(eta) + '" title="projected ETA"></div><span class="etal' + (flip ? ' flip' : '') + '" style="left:' + X(eta) + '">' + md(eta) + (L.slip_days != null ? '<span class="slip ' + sc + '">' + slipT(L.slip_days) + '</span>' : '') + '</span>' :
        '<span class="etal flip" style="left:' + X(end) + '">no ETA yet</span>') +
      '</div><div class="sp">' + shipSpend(r) + '</div></div>';
    h += milestoneRows(r);
    if (!open) return h;
    var rows = '', ys = {}, ends = barEnds(r), spans = {}, paths = '';   // plan.json's order is its keys', not the dependencies'
    (r.bars || []).forEach(function (b) { spans[b.id] = barSpan(r, b, ends); });
    (r.bars || []).forEach(function (b, i) {
      var sp = spans[b.id]; ys[b.id] = i;
      rows += '<div class="lr task" data-hue="' + hueOf(r.id) + '" data-k="tk-' + id + '-' + esc(b.id) + '"><div class="lc"><span class="sn">' + esc(String(b.id).slice(0, 4)) + '</span><span class="tn">' + esc(b.title) + '</span></div><div class="tr">' + weekends() + '<div class="now" style="left:' + X(now) + '"></div>' +
        '<div class="tbar ' + tcls(b) + '" style="left:' + X(sp[0]) + ';width:calc(' + X(sp[1]) + ' - ' + X(sp[0]) + ')" title="' + esc(b.title + ' — ' + b.status) + '"></div><span class="tlab' + (frac(sp[1]) > 0.8 ? ' flip' : '') + '" style="left:' + X(sp[1]) + '">' + tlabel(b, sp[1]) + '</span></div>' +
        '<div class="sp">' + (b.cost != null || b.est != null ? spendEst(b.cost || 0, b.est != null ? (+b.cost || 0) + (+b.est) : null) : '') + '</div></div>';
    });
    (r.bars || []).forEach(function (b) {
      (b.deps || []).forEach(function (d) {
        if (ys[d] == null) return;
        var x1 = frac(spans[d][1]) * 100, x2 = frac(spans[b.id][0]) * 100, y1 = ys[d] * 38 + 19, y2 = ys[b.id] * 38 + 19;
        paths += '<path class="' + (spans[b.id][0] < spans[d][1] - 3600e3 ? 'broken' : '') + '" d="M' + x1.toFixed(3) + ' ' + (y1 + 5) + ' V' + y2 + ' H' + x2.toFixed(3) + '" vector-effect="non-scaling-stroke"/>';
      });
    });
    return h + '<div class="taskwrap" data-k="tw-' + id + '">' + rows + '<div class="depl"><svg class="deps" viewBox="0 0 100 ' + Math.max(1, (r.bars || []).length * 38) + '" preserveAspectRatio="none" width="100%" height="100%">' + paths + '</svg></div></div>';
  }
  function legend() {
    return '<div class="lg" data-k="legend"><span><i class="b-done"></i>done</span><span><i class="b-run"></i>running, in its ship\'s hue</span><span><i class="b-plan"></i>planned</span><span><i class="b-block"></i>blocked</span><span><i class="b-park"></i>parked</span><span><i class="b-human"></i>yours or a person\'s</span><span><i class="b-over"></i>failed or overrun</span>' +
      '<span>' + art('dueFlag', 10) + ' due</span><span><i class="ring"></i>projected ETA</span><span>◆ milestone</span><span>' + art('burstMark', 16) + ' shipped</span><span><span class="t-bad">+1.6d</span> late · <span class="t-ok">−1.5d</span> early</span></div>';
  }
  function ladderOrder() {   // the ladder: the soonest ETA first, a ship with none after, a shipped one last
    return ships().slice().sort(function (a, b) { var sa = shipped(a), sb = shipped(b); if (!!sa !== !!sb) return sa ? 1 : -1; var ea = ts(lad(a).eta) || Infinity, eb = ts(lad(b).eta) || Infinity; return ea - eb || (shipName(a) < shipName(b) ? -1 : 1); });
  }
  function shipCard(r) {
    var L = lad(r), st = shipStart(r), end = shipEnd(r), due = ts(L.due), now = nowMs(), shp = shipped(r), s = L.slip_days;
    return '<a class="sl-card" href="?view=ship&amp;ship=' + encodeURIComponent(r.id) + '" data-goship="' + esc(r.id) + '" data-hue="' + hueOf(r.id) + '" data-k="sc-' + esc(r.id) + '" data-find><div class="r1"><span class="ship">' + art('pennant', 13) + esc(shipName(r)) + '</span>' + shipSpend(r) + '</div>' +
      '<div class="mini"><div class="line" style="left:' + X(st) + ';right:calc(100% - ' + X(end) + ')"></div><div class="el" style="left:' + X(st) + ';width:calc(' + X(Math.min(now, end)) + ' - ' + X(st) + ')"></div>' + (due ? '<div class="duem" style="left:' + X(due) + '"></div>' : '') + (ts(L.eta) ? '<div class="etam" style="left:' + X(end) + '"></div>' : '') + '<div class="nowm" style="left:' + X(now) + '"></div></div>' +
      '<div class="r2"><span>' + (due ? 'due <b>' + dt(due).slice(4) + '</b>' : 'no due date') + '</span><span>' + (shp ? '<span class="shipped-line">' + art('burstMark', 14) + 'shipped <b>' + dt(shp, 1).slice(4) + '</b></span>' :
        'ETA <b>' + (ts(L.eta) ? dt(ts(L.eta), 1).slice(4) : 'unknown') + '</b>' + (s != null ? ' <span class="' + slipTone(s, L.late) + '">' + slipT(s, 1) + '</span>' : '')) + '</span></div>' +
      (+r.charterers ? '<div class="r2 charters" data-k="sc-ch"><span>chartered by ' + esc(chartersT(r)) + '</span></div>' : '') + milestoneList(r) + '</a>';
  }
  function shipsHTML() {
    var rows = ladderOrder(); if (!rows.length) return '<div class="empty-big" data-k="noships">' + art('quietNight', 120) + '<p>No ships with tasks.</p></div>';
    setAxis(rows);
    var sp = 0, es = 0, none = 0; rows.forEach(function (r) { var L = lad(r); sp += +L.spent || 0; es += +L.est || 0; if ((L.to_go_from || {}).none) none++; });
    return '<section class="sec first" data-k="ships-sec">' + legend() + '<div class="ladder" data-k="ladder">' + axisRow() + rows.map(function (r) { return shipRow(r, V.open[r.id]); }).join('') +
      '<div class="ladder-foot" data-k="ladder-foot"><span>a click unfolds a ship\'s tasks · <a href="#" data-act="expandall">' + (rows.every(function (r) { return V.open[r.id]; }) ? 'fold all' : 'unfold all') + '</a></span><span class="sp2">fleet <b>' + spendEst(sp, es) + '</b>' + (none ? ' · ' + plural(none, 'ship') + ' with unestimated steps' : '') +
      ' · <span class="mono">$0.07e</span> = 7 cents effective' + ((S.header || {}).ratio ? ' (list × ' + S.header.ratio + ')' : '') + '</span></div></div>' +
      '<div class="shiplist" data-k="shiplist">' + rows.map(shipCard).join('') + '</div></section>';
  }

  /* ── a ship's page: its facts, its mode switch, its ladder on its own axis, its cards for the owner, its tasks; the
     first open of a shipped ship on this device sets off the fireworks (fx.js keeps which ships it has shown) ── */
  function shipHTML() {
    var r = shipOf(V.ship);
    if (!r) return '<div class="empty-big" data-k="noship">' + art('quietNight', 120) + '<p>This ship is not on the board: it rolls off the day after its last step, or it never sailed here. <a href="?view=ships" data-view="ships">← Ships</a></p></div>';
    var L = lad(r), now = nowMs(), due = ts(L.due), shp = shipped(r), eta = ts(L.eta), s = L.slip_days, n = steps(r), owed = owedOf(r.id), m = modeOf(r), lm = localPick(r);
    setAxis([r]);
    var facts = '<div class="fact"><div class="fl">Started</div><div class="fv">' + (ts(L.start) ? dt(ts(L.start)).slice(4) : 'not yet') + '</div><div class="fs">' + plural(n[1], 'step') + ', ' + n[0] + ' built</div></div>' +
      '<div class="fact"><div class="fl">Due</div><div class="fv">' + (due ? dt(due) : '—') + '</div><div class="fs">' + (!due ? 'no due date' : shp ? (shp <= due ? 'met' : '<span class="t-bad">missed</span>') : due < now ? '<span class="t-bad">past due</span>' : Math.round((due - now) / DAY * 10) / 10 + ' d left') + '</div></div>' +
      (shp ? '<div class="fact shipped"><div class="fl">Shipped</div><div class="fv"><span class="shipped-line">' + art('burstMark', 20) + dt(shp, 1).slice(4) + '</span></div><div class="fs">' + (s != null ? '<span class="' + slipTone(s, L.late) + '">' + (shp === due ? 'on time' : Math.abs(s).toFixed(1) + ' d ' + (shp > due ? 'after' : 'before') + ' due') + '</span> · ' : '') + '<button type="button" class="lnk" data-act="fireworks">fireworks again</button></div></div>' :
        '<div class="fact"><div class="fl">Projected ETA</div><div class="fv">' + (eta ? dt(eta, 1).slice(4) : 'unknown') + '</div><div class="fs">' + (s != null ? '<span class="' + slipTone(s, L.late) + '">' + slipT(s, 1) + ' against due</span>' : eta ? 'no due date' : 'no estimate yet') + '</div></div>') +
      '<div class="fact"><div class="fl">Spend</div><div class="fv mono">' + shipSpend(r) + '</div><div class="fs">spent / estimate</div></div>' +
      '<div class="fact"><div class="fl">For you</div><div class="fv">' + plural(owed.length, 'card') + '</div><div class="fs">' + plural(owed.filter(function (c) { return c.kind === 'ask'; }).length, 'decision') + '</div></div>' +
      // the charterers ride the skipper's fact: the grid holds six facts a row (charterer S6)
      '<div class="fact"><div class="fl">Skipper</div><div class="fv">' + (r.skipper ? 'on watch' : 'none') + '</div><div class="fs">mode ' + modeTag(r) +
        '<br><span data-k="charterers">Chartered by ' + (!+r.charterers ? 'nobody' : (r.charter_names || []).length ? esc(chartersT(r)) : plural(+r.charterers, 'session') + ', counted, not named') + '</span></div></div>';
    // a doc ship (doc-ships, 2026-11-24) is a Course doc's plan with no plan.json: no mode to switch, its doc instead
    var h = '<section class="sec first" data-k="ship-facts"><div class="facts">' + facts + '</div>' + (r.doc ? '<div class="shipbar" data-k="shipbar"><span class="dim">A Course doc\'s plan: ' + esc(r.repo || '') + ' · </span>' +
      (r.course || r.github ? '<a href="' + esc(r.course || r.github) + '" target="_blank" rel="noopener"' + (r.course && r.course_from ? ' title="The page deployed from ' + esc(r.course_from) + '"' : '') + '>' + esc(r.doc) + '</a>' : '<span class="mono">' + esc(r.doc) + '</span>') + '<span class="dim2">its steps as the doc marks them; no skipper mode to set here</span></div></section>' :
      '<div class="shipbar" data-k="shipbar"><span class="dim">Skipper mode for this ship and every doc of it</span>' + modesHTML(r) +
      '<span class="dim2">' + (m ? esc(MODE_SAYS[m]) : '') + (lm ? ' · picked here, kept in this browser until the board\'s writer takes it' : '') + '</span></div></section>');
    var ends = barEnds(r);
    h += '<section class="sec" data-k="ship-ladder"><div class="gh"><h2 class="lbl">Its ladder</h2><span class="why">elapsed in its hue, the rest planned; dependencies as elbows, a broken one red</span></div><div class="ladder">' + axisRow() + shipRow(r, true) + '</div>' +
      '<div class="shiplist tasklist">' + milestoneList(r) + (r.bars || []).map(function (b) {
        var c = tcls(b), a0 = shipStart(r), a1 = Math.max(shipEnd(r), due || 0, a0 + 3600e3), P = function (x) { return (Math.max(0, Math.min(1, (x - a0) / (a1 - a0))) * 100).toFixed(2) + '%'; }, sp = barSpan(r, b, ends);
        return '<div class="sl-card" data-hue="' + hueOf(r.id) + '" data-k="tc-' + esc(b.id) + '"><div class="r1"><span>' + esc(b.title) + '</span><span class="st ' + CHIP[c] + '">' + esc(b.status) + '</span></div>' +
          '<div class="mini"><div class="line" style="left:0;right:0"></div><div class="tb2 ' + c + '" style="left:' + P(sp[0]) + ';width:calc(' + P(sp[1]) + ' - ' + P(sp[0]) + ')"></div><div class="nowm" style="left:' + P(now) + '"></div></div>' +
          '<div class="r2"><span>' + tlabel(b, sp[1]) + '</span><span>' + (b.cost != null ? spendEst(b.cost, b.est != null ? (+b.cost || 0) + (+b.est) : null) : '') + '</span></div></div>';
      }).join('') + '</div></section>';
    h += '<section class="sec" data-k="ship-owed"><div class="gh"><h2 class="lbl">For you <b>' + N('ship-owed', owed.length) + '</b></h2><span class="why">this ship\'s cards on Decide; answer them there, with the same picks and the same Save</span></div>' + cards(owed, 'Nothing for you on this ship.') + '</section>';
    h += '<section class="sec" data-k="ship-tasks"><div class="gh"><h2 class="lbl">Tasks <b>' + (r.bars || []).length + '</b></h2></div><div class="tblw"><table class="tbl tasktbl"><thead><tr><th>Task</th><th>Status</th><th>By</th><th>Updated</th><th>ETA</th><th>Cost</th><th>Blockers and asks</th></tr></thead><tbody>' + (r.bars || []).map(function (b) {
      var c = tcls(b), notes = (b.blockers || []).map(function (x) { return '<span class="t-bad">' + esc(x) + '</span>'; }).concat((b.flags || []).map(function (f) { return '<span class="t-flag">⚑' + esc(f) + ' open</span>'; }));
      return '<tr data-k="tr-' + esc(b.id) + '"><td><b class="mono">' + esc(b.id) + '</b> ' + esc(b.title) + '</td><td><span class="st ' + CHIP[c] + '">' + esc(b.status) + '</span></td><td class="m">' + esc(b.by || '—') + '</td><td class="m">' + (ts(b.updated) ? ago(b.updated) + ' ago' : '—') + '</td>' +
        '<td class="m">' + (ts(b.end) ? dt(ts(b.end), c !== 'done').slice(4) : '—') + (b.projected ? ' <span class="t-wait">' + esc(b.projected) + '</span>' : '') + '</td><td class="m">' + (b.cost != null || b.est != null ? spendEst(b.cost || 0, b.est != null ? (+b.cost || 0) + (+b.est) : null) : '—') + '</td>' +
        '<td>' + (notes.length ? notes.join(' · ') : '<span class="dim">—</span>') + (b.progress ? '<div class="dim small">“' + esc(b.progress) + '”</div>' : '') + '</td></tr>';
    }).join('') + '</tbody></table></div></section>';
    return h;
  }
  function fireworks(force) { var r = shipOf(V.ship); if (V.view === 'ship' && r && shipped(r) && window.FX && FX.fireworks) FX.fireworks({ id: r.id, hue: hueOf(r.id) }, force ? { force: true } : {}); }
  function engineLine() {   // Fleet's one line pointing at the Engine room, with its counts and its freshness (the owner, 2026-11-02)
    var e = E();
    if (!e) return '<p class="engine-line" data-k="eline">Hosts, the queue, logins, CI, budgets and Intake → <a href="?view=engine" data-view="engine">Engine room</a></p>';
    var span = function (k, t) { return '<span data-k="el-' + k + '">' + t + '</span>'; }, x = [];
    if (e.unread.hosts) x.push(span('runs', '<span class="t-wait">hosts ' + (e.sources.hosts.off ? 'off here' : 'unread') + '</span>'));
    else {
      var cant = e.queued.filter(function (q) { return q.tone === 'bad'; }).length, awake = e.hosts.filter(function (h) { return h.state === 'awake'; }).length;
      x.push(span('runs', (e.ops.runsUnknown ? '<span class="t-wait">runs unread</span>' : (e.ops.runsPartial ? 'at least ' : '') + e.ops.runs[0] + ' runs') + ' on ' + plural(awake, 'host')), span('q', e.queueUnknown ? '<span class="t-wait">the queue unread</span>' : e.queued.length + ' queued' + (cant ? ', <span class="t-bad">' + cant + ' cannot start</span>' : '')));
    }
    x.push(span('al', e.unread.intake ? '<span class="t-wait">Intake unread</span>' : e.alarms ? '<span class="t-bad">' + plural(e.alarms, 'alarm') + '</span> in Intake' : 'no alarms'));
    x.push(span('ci', 'CI ' + (e.ops.ci == null ? (e.ciRead ? 'no week share' : '<span class="t-wait">' + (e.sources.ci.off ? 'off here' : 'unread') + '</span>') : '<span class="' + (e.ops.ci >= 80 ? 't-bad' : '') + '">' + e.ops.ci + ' %</span>')));
    x.push(span('at', '<span class="dim">as of ' + (e.at ? hhmm(e.at * 1000) : '—') + '</span>'));
    return '<p class="engine-line pointer" data-k="eline"><span class="lbl2" data-k="el-l">Engine room</span>' + x.join('') + '<a class="go" data-k="el-go" href="?view=engine" data-view="engine">Open the Engine room →</a></p>';
  }
  var HEALTH = { live: ['live', 'ok'], quiet: ['quiet', 'wait'], deaf: ['deaf', 'bad'], context: ['over its context', 'bad'], wontstart: ['won\'t start', 'bad'] };
  var WDL = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
  function rshipLink(id, name) {
    var r = id && shipOf(id);
    if (r) return shipLink(r);
    return id ? '<span class="ship" data-hue="' + hueOf(id) + '">' + art('pennant', 13) + esc(name || id) + '</span>' : '';
  }
  function ageHours(k) {
    if (typeof k.age_h === 'number') return k.age_h;
    if (!k.age || k.age === '—') return 0;
    var hm = /(\d+)\s*h/.exec(k.age), mm = /(\d+)\s*m/.exec(k.age);
    return (hm ? +hm[1] : 0) + (mm ? +mm[1] / 60 : 0);
  }
  function skippersHTML() {
    var sks = skippersList();
    if (!sks.length) return '<div class="empty-big" data-k="nosk">' + art('noSkippers', 120) + '<p>No skippers on watch right now.</p></div>';
    var order = { wontstart: 0, deaf: 1, context: 2, quiet: 3, live: 4 };
    var list = sks.map(function (k, i) { return [k, i]; }).sort(function (a, b) {
      var oa = order[a[0].health], ob = order[b[0].health];
      return (oa != null ? oa : 9) - (ob != null ? ob : 9) || a[1] - b[1];
    });
    var sdocs = skipperDocs(), docMap = {}; sdocs.forEach(function (d) { docMap[d.key] = d; });
    var h = '<p class="note-line" data-k="sk-note">Start, stop and hand over stay in the terminal (<span class="mono">helm skipper</span>); this view reads, hails and answers.</p><div class="skgrid" data-k="skgrid">';
    var parts = list.map(function (pair, ord) {
      var k = pair[0], hk = HEALTH[k.health] ? k.health : 'live', hw = HEALTH[hk], skKey = k.id || k.scope || ('sk-' + pair[1]);
      var l0 = k.lease ? (+k.lease[0] || 0) : 0, l1 = k.lease ? Math.max(1, +k.lease[1] || 15) : 15, gen = +k.gen || 0;
      var lease = k.lease ? '<div class="lease" title="lease ' + l0 + ' of ' + l1 + ' min left; renewed every 5"><svg viewBox="0 0 56 56"><circle cx="28" cy="28" r="24" fill="none" stroke="var(--wash-2)" stroke-width="5"/><circle cx="28" cy="28" r="24" fill="none" stroke="' + (l0 < 6 ? 'var(--wait)' : 'var(--ok)') + '" stroke-width="5" stroke-linecap="round" stroke-dasharray="' + (2 * Math.PI * 24 * l0 / l1).toFixed(1) + ' 999"/></svg><div class="lt"><div>' + l0 + 'm<small>gen ' + gen + '</small></div></div></div>' :
        '<div class="lease" title="' + (k.typed ? 'a typed session holds no lease' : 'no lease: not running') + '"><svg viewBox="0 0 56 56"><circle cx="28" cy="28" r="24" fill="none" stroke="var(--rule-strong)" stroke-width="2" stroke-dasharray="3 4"/></svg><div class="lt"><div>' + (k.typed ? 'typed' : '—') + '</div></div></div>';
      var ah = ageHours(k), c0 = k.ctx ? (+k.ctx[0] || 0) : 0, c1 = k.ctx ? Math.max(1, +k.ctx[1] || 180) : 180;
      var meters = k.ctx ? '<div class="meters"><div class="meter' + (c0 > c1 ? ' over' : c0 > 150 ? ' warn' : '') + '"><div class="ml"><span>context</span><b>' + c0 + 'k / ' + c1 + 'k</b></div><div class="mb"><i style="width:' + Math.min(100, c0 / c1 * 100) + '%"></i></div></div>' +
        '<div class="meter' + (ah >= 7 ? ' over' : ah >= 5 ? ' warn' : '') + '"><div class="ml"><span>age</span><b>' + esc(k.age || '—') + ' / 8 h</b></div><div class="mb"><i style="width:' + Math.min(100, ah / 8 * 100) + '%"></i></div></div></div>' : '';
      var holds = '<div class="blk"><div class="sub-l">Coordinates</div>' + ((k.ships || []).length ? k.ships.map(function (s) {
        var sid = s[0], snm = s.length > 2 ? s[1] : s[0], sum = s.length > 2 ? s[2] : s[1];
        return '<div class="hold">' + rshipLink(sid, snm) + '<span>' + esc(sum || '') + '</span>' + (shipOf(sid) ? '<a href="?view=ship&amp;ship=' + encodeURIComponent(sid) + '" data-goship="' + esc(sid) + '" class="lk">ladder →</a>' : '') + '</div>';
      }).join('') : '<div class="hold"><span class="dim">no active ships</span></div>') + '</div>';
      var asks = (k.asks || []).length ? '<div class="blk"><div class="sub-l">Open asks <b>' + k.asks.length + '</b></div>' + k.asks.map(function (a) {
        var dk = a.doc || String(a.key || '').split('#')[0], d = docMap[dk] || { key: dk, mode: 'ask', items: [a.key] };
        var stLbl = a.opened && a.status === 'relayed' ? 'relayed · ' + ago(a.opened) : (a.status || 'open');
        if (!canAnswerAsk(a)) {
          var meta = [a.recommended ? 'Recommended: ' + esc(a.recommended) : '', a.reversible ? 'Reversible: ' + esc(a.reversible) : ''].filter(Boolean).join(' · ');
          var lks = docLink(a);
          return '<div class="ask" data-k="skask-' + esc(a.key) + '"><div class="ask-h">' + rshipLink(a.ship_id || a.ship, a.ship) + (a.task ? '<span class="mono">' + esc(a.task) + '</span>' : '') + '<span class="st ' + (/escalated/.test(stLbl) ? 'bad' : 'run') + '">' + esc(stLbl) + '</span>' + lks + '</div><div class="tt"><div class="t1">' + esc((a.item ? a.item + ' · ' : '') + (a.title || a.key)) + '</div>' + (meta ? '<div class="t2"><span>' + meta + '</span></div>' : '') + '</div></div>';
        }
        return '<div class="ask" data-k="skask-' + esc(a.key) + '"><div class="ask-h">' + rshipLink(a.ship_id || a.ship, a.ship) + (a.task ? '<span class="mono">' + esc(a.task) + '</span>' : '') + '<span class="st ' + (/escalated/.test(stLbl) ? 'bad' : 'run') + '">' + esc(stLbl) + '</span>' + receiptHTML(dk) + (dirty(d) ? '<button type="button" class="btn sm primary" data-act="savedoc" data-doc="' + esc(dk) + '">Save</button>' : '') + '</div>' + dqHTML(d, a, true) + '</div>';
      }).join('') + '</div>' : '';
      var upd = '<div class="blk"><div class="sub-l">Updates, newest first</div>' + ((k.updates || []).length ? '<ul class="upd">' + k.updates.slice(0, 4).map(function (u) { return '<li><span class="tm">' + esc(u[0]) + '</span><span>' + esc(u[1]) + '</span></li>'; }).join('') + '</ul>' : '<div class="dim small">No updates recorded yet.</div>') + '</div>';
      var km = MODES.indexOf(k.mode) >= 0 ? k.mode : 'auto';
      return ['sk-' + skKey, '<article class="sk h-' + hk + '" id="sk-' + hid(skKey) + '" data-k="sk-' + esc(skKey) + '" data-ord="' + ord + '" data-find><div class="sk-h">' + lease + '<div class="sk-id"><div class="scope">' + esc(k.scope) + '</div><div class="who">' + esc(k.host || S.host || '—') + ' · ' + esc(k.login || '—') + ' · ' + esc(k.model || 'Opus') + '</div><div class="who">mode ' + modeWord(km) + '</div></div><span class="st ' + hw[1] + '">' + hw[0] + '</span></div>' +
        (k.why ? '<div class="why2 t-' + hw[1] + '">' + esc(k.why) + '</div>' : '') + meters + holds + asks + upd +
        '<div class="sk-f"><button type="button" class="btn sm ' + (k.session ? 'primary' : 'off') + '" data-hail="' + esc(skKey) + '"' + (k.session ? '' : ' disabled') + '>Hail</button><button type="button" class="btn sm ghost" data-act="stream" data-run="sk:' + esc(skKey) + '">Read its stream</button><span class="sp"></span>' +
        '<span class="future" title="Stop and Hand over write a live lease: they wait for a verified author. Today: helm skipper --stop / --handover in the terminal."><button type="button" class="btn sm off" disabled>Stop</button><button type="button" class="btn sm off" disabled>Hand over</button><span class="lock">needs a verified author</span></span></div></article>'];
    });
    // each card drawn inside the column balanceSkippers last put it in, so a redraw finds it in place and never moves
    // it out and back, which would reload a doc framed inside it (S6's landing review)
    var colH = ['', ''];
    parts.forEach(function (pt) { colH[(V.skCol && V.skCol[pt[0]]) === 1 ? 1 : 0] += pt[1]; });
    return h + '<div class="skcol" data-k="skcol-0">' + colH[0] + '</div><div class="skcol" data-k="skcol-1">' + colH[1] + '</div></div>';
  }
  function balanceSkippers() {
    var g = $('#main .skgrid'); if (!g) return;
    var cols2 = $$('.skcol', g), cards2 = $$('.sk', g).sort(function (a, b) { return (+a.dataset.ord || 0) - (+b.dataset.ord || 0); });
    if (cols2.length < 2 || !cards2.length) return;
    var a = document.activeElement, sel = null;
    try { sel = a && a.setSelectionRange ? [a.selectionStart, a.selectionEnd] : null; } catch (e) { sel = null; }
    var two = getComputedStyle(g).gridTemplateColumns.split(' ').length > 1, want = [[], []], hs = [0, 0];
    cards2.forEach(function (c) { var i = two && hs[1] + 1 < hs[0] ? 1 : 0; want[i].push(c); hs[i] += (c.offsetHeight || 200) + 22; });
    [0, 1].forEach(function (i) { want[i].forEach(function (c, j) { if (cols2[i].children[j] !== c) cols2[i].insertBefore(c, cols2[i].children[j] || null); }); });
    V.skCol = {}; [0, 1].forEach(function (i) { want[i].forEach(function (c) { V.skCol[c.dataset.k] = i; }); });
    if (a && a !== document.body && a !== document.activeElement && a.isConnected && a.focus) {
      a.focus({ preventScroll: true });
      if (sel) try { a.setSelectionRange(sel[0], sel[1]); } catch (e) { /* non-text */ }
    }
  }
  /* a day's whole spend as a list price (money() turns it back): every machine's and vendor's tokens where the day job has
     read them, else what this Mac's usage rows hold. PENDING: neither has the day yet */
  function daySpend(d) {
    var own = 0, r = (S.header || {}).ratio, t = obj(d.resources) && obj(d.resources.tokens) ? d.resources.tokens : {}, all = 0, claude = false;
    Object.keys(d.spend || {}).forEach(function (k) { own += +d.spend[k] || 0; });
    objs(t.vendors).forEach(function (v) { if (num(v.eff) !== null) { all += v.eff; claude = claude || v.vendor === 'claude'; } });
    var read = !!r && claude && all / r >= own;
    return { own: own, n: read ? all / r : own, read: read, pending: !read && !!d.spend_pending };
  }
  function dayData(date) {
    var ds = daysList(), D = ds.filter(function (d) { return d.date === date; })[0] || ds[ds.length - 1] || { date: '', label: '', today: true, landed: [], finished: [], ships_done: 0, events: [], spend: {} };
    var sp = daySpend(D), spendSum = sp.n;
    var shipsHit = {}; (D.landed || []).forEach(function (l) { if (l.ship) shipsHit[l.ship] = 1; });
    var groups = Array.isArray(D.groups) ? D.groups.filter(obj) : null;
    var by = { you: [], auto: [], dnd: [], yolo: [] };
    (D.events || []).forEach(function (e) { var w = by[e.who] ? e.who : 'auto'; by[w].push(e); });
    var took = by.auto.length + by.dnd.length + by.yolo.length, n = (D.landed || []).length;
    var m = String(D.date).match(/(\d+)-(\d+)-(\d+)/), t0 = m ? new Date(+m[1], +m[2] - 1, +m[3], 7).getTime() : nowMs();
    var wd = esc(D.wd || WDL[zp(t0).wd] || 'day'), shipN = groups ? groups.length : Object.keys(shipsHit).length;
    // report-truth: a day no usage CSV holds yet says so, never $0 (usage-report collects a day once it ends)
    var spentL = sp.pending ? 'Spend is counted once collected.' : money(spendSum) + ' spent.';
    var res = obj(D.resources) ? D.resources : {}, usd = obj(res.infra) ? num(res.infra.usd) : null, spentM = obj(res.attention) ? num(res.attention.active_min) : null;
    var part = [res.tokens, res.infra, res.attention].some(function (p) { return obj(p) && p.state === 'partial'; });
    if (usd === 0 && res.infra.state !== 'ok') usd = null;   // nothing but unread rows and a zero is no bill
    if (sp.read) spentL = (part ? 'at least ' : '') + money(spendSum) + ' of tokens' + (usd === null ? '' : ', ' + dollars(usd) + ' of infra') + (spentM === null ? '' : ', ' + mins(spentM) + ' of your time' + (res.attention.before ? ' as counted before the list changed' : ''));
    if (sp.read) spentL = spentL.charAt(0).toUpperCase() + spentL.slice(1) + '.';
    var headline = D.prs_unread && !n ? 'The landings did not read.' : n <= 2 && !D.prs_unread ? 'A quiet ' + wd + ': ' + (n === 1 ? 'one landing' : n + ' landings') + '.' : (D.prs_unread ? 'At least ' : '') + plural(n, 'change') + ' landed' + ((groups && !shipN) || D.docs_unread ? '' : ' across ' + plural(shipN || 1, 'ship')) + '.';
    var range = D.range || (dt(t0) + ', 07:00 → ' + dt(t0 + DAY) + ' 07:00');
    return { D: D, by: by, took: took, spend: spendSum, sp: sp, headline: headline, said: str((briefOf(D) || {}).headline), took3: spentL, today: !!D.today, range: range };
  }
  function stepDay(dl) {
    var ds = daySeg() ? reportDays().map(function (d) { return d.day; }) : daysList().map(function (d) { return d.date; }); if (!ds.length) return;
    var i = ds.indexOf(V.day || ds[ds.length - 1]);
    var nx = (i < 0 ? ds.length - 1 : i) + dl;
    if (nx >= 0 && nx < ds.length) { V.day = ds[nx]; V.list = ''; render(); url(); }
  }
  /* ── the day report (the issue loop's S16): day-report's report.json as the poll read it (S.day_report, through
     helm_render's DAY_ALLOW), the prototype's layout inside the Reports view. Its days are calendar days in day-report's
     zone (its `tz`), and every time and cost is the report's own string: nothing here converts one (R14). A day that did not read
     says why (R15); confidential and guarded sessions are counted, never listed. ── */
  function dayReport() { var d = S.day_report; return d && typeof d === 'object' ? d : { state: 'off', days: [] }; }
  function reportDays() { var d = dayReport().days; return Array.isArray(d) ? d : []; }
  function daySeg() { return V.rseg === 'day' && dayReport().state !== 'off'; }
  function dayZone() { var tz = (reportDay() || {}).tz || dayReport().tz; return tz ? 'a ' + esc(tz) : 'a'; }   // no zone it was not told
  function reportDay() { var ds = reportDays(); return ds.filter(function (d) { return d.day === V.day; })[0] || ds[ds.length - 1] || null; }
  var DAY_WORD = { landed: ['landed', 't-ok'], done: ['done', 't-ok'], run: ['running', 't-run'], wait: ['waiting', 't-wait'], bad: ['stopped', 't-bad'], park: ['quiet', ''] };
  var DAY_KIND = { unread: 'Unread: their host’s run records did not read', fix: 'Fixes of filed issues', round: 'Fix rounds', step: 'Steps of a plan', handoff: 'Hand-offs from a session', task: 'Tasks from a brief', landing: 'Landings', upkeep: 'Upkeep', unstated: 'Unstated: nothing places these' };
  var DAY_ORDER = ['unread', 'fix', 'round', 'step', 'handoff', 'task', 'landing', 'upkeep', 'unstated'];
  function prUrl(u) { return /^https:\/\/github\.com\/[^\s"'<>`]+$/.test(u || '') ? u : ''; }
  function dayState(s) { var w = DAY_WORD[s] || [s, '']; return '<span class="rr ' + w[1] + '">' + esc(w[0]) + '</span>'; }
  function dayHref(tab, filter) { return '?view=reports&amp;seg=day' + (V.day ? '&amp;day=' + esc(encodeURIComponent(V.day)) : '') + '&amp;rtab=' + tab + '&amp;rf=' + filter; }
  function reportsBar() {
    var D = dayReport(), on = daySeg(), link = /^https:\/\/[^\s"'<>`]+$/.test(D.url || '') ? D.url : '';
    return '<div class="rbar" data-k="rbar"><span class="seg"><a' + (on ? '' : ' class="on"') + ' href="?view=reports" data-seg="completed">Completed</a>' +
      (D.state === 'off' ? '' : '<a' + (on ? ' class="on"' : '') + ' href="?view=reports&amp;seg=day" data-seg="day">Day report</a>') +
      '<a class="later">Week<small>not yet</small></a><a class="later">A ship\'s story<small>not yet</small></a><a class="later">Cost<small>not yet</small></a></span><span class="sp"></span>' +
      (on || !daysList().length ? '' : '<button type="button" class="btn sm rpdf" data-act="daypdf" title="The day as a PDF: print it, or save it">Export PDF</button>') +
      (link ? '<a class="rpage" href="' + esc(link) + '" target="_blank" rel="noopener">the day report’s page ↗</a>' : '') +
      '<span class="why"><span class="kc">←</span> <span class="kc">→</span> a day back or on' + (on ? ' · ' + dayZone() + ' day, midnight to midnight' : '') + '</span></div>';
  }
  function dayHead() {
    var R = reportDay();
    if (!R || dayReport().state !== 'ok') return { h1: 'The day report is unread.', sub: esc(dayReport().why || 'No day has been read.') };
    return { h1: esc((R.weekday ? R.weekday + ', ' : '') + R.day), sub: R.unread ? 'This day is unread.' : 'Your sessions, and the ones that ran with nobody at the keyboard, each with the reason it exists. ' + esc(R.tz || '') + ' time.' };
  }
  function dayTiles(R) {
    var C = R.counts || {}, Sp = R.spend || {}, L = Sp.list || {}, lb = R.logbook, nO = C.owner, nD = C.dispatched || 0, un = nO == null;
    var pct = function (a, b) { return b ? Math.round(100 * a / b) || 0 : 0; };
    var pend = (C.cost_pending || 0) + (C.confidential_cost_pending || 0) + (C.guarded_cost_pending || 0) + (C.unread_held_cost_pending || 0);
    var tile = function (k, big, cls, sm) { return '<div class="tile"><div class="fl">' + k + '</div><div class="big' + cls + '">' + big + '</div><div class="sm">' + sm + '</div></div>'; };
    return '<div class="tiles" data-k="drtiles">' +
      tile('With nobody at the keyboard', un ? 'unread' : pct(nD, nO + nD) + '%', '', 'of sessions: yours ' + (un ? 'unread' : esc(nO) + (C.owner_unconfirmed ? ' (' + esc(C.owner_unconfirmed) + ' unconfirmed, perhaps a launcher’s)' : '')) + ' · dispatched ' + esc(nD) + (un || !L.all ? '' : ' · ' + pct(L.dispatched, L.all) + '% of the spend')) +
      tile('Spend', esc(Sp.all || 'unread'), ' cost', 'yours ' + esc(Sp.owner || 'unread') + '<br>dispatched ' + esc(Sp.dispatched || 'unread')) +
      tile('Reasons', esc(C.unstated || 0) + ' <small>unstated of ' + esc(nD) + '</small>', '', (C.reason_unread ? esc(C.reason_unread) + ' reasons unread · ' : '') + esc(pend) + ' whose cost did not read') +
      tile('The logbook', lb && lb.opened && lb.closed ? esc(lb.opened.count) + ' <small>opened</small> · ' + esc(lb.closed.count) + ' <small>closed</small>' : 'unread', ' cost', lb && lb.open ? esc(lb.open.count) + ' open now' : 'it did not read: see what this report read') + '</div>';
  }
  function dayCounted(R) {
    var C = R.counts || {};
    var line = function (name, why, x, always) {
      x = x || {};
      return !always && !x.sessions ? '' : '<div class="rline counted" data-find><span class="tm">' + esc(x.sessions == null ? 'unread' : x.sessions) + '</span><span><b>' + name + '</b><span class="rdoc">' + why + '</span></span><span class="rr">' + esc(x.cost_text || '') + '</span></div>';
    };
    return '<div class="drcounted">' + line('Confidential scopes', 'counted, never named', R.confidential, true) + line('Guarded repos', 'their sessions and runs counted, never named', R.guarded, true) +
      line('Where a source did not read', 'yours, a launcher’s or a scope’s: counted, never named', R.unread_held, !!C.unread_held) + line('The tools’ own model calls', 'counted, not listed', R.tools, true) + '</div>';
  }
  function dayDispatched(R) {
    var keep = function (d) { return V.rf === 'all' || (V.rf === 'landed' && (d.state === 'landed' || d.state === 'done')) || (V.rf === 'waiting' && (d.state === 'wait' || d.state === 'run')) || (V.rf === 'stopped' && (d.state === 'bad' || d.state === 'park')); };
    var rows = (R.dispatched || []).filter(keep), kinds = DAY_ORDER.slice();
    rows.forEach(function (d) { var k = (d.reason || {}).kind; if (kinds.indexOf(k) < 0) kinds.push(k); });
    var chips = '<div class="drchips">' + ['all', 'landed', 'waiting', 'stopped'].map(function (f) { return '<a href="' + dayHref('dispatched', f) + '" data-rf="' + f + '"' + (V.rf === f ? ' class="on"' : '') + '>' + f + '</a>'; }).join('') + '</div>';
    return chips + kinds.map(function (k) {
      var g = rows.filter(function (d) { return (d.reason || {}).kind === k; });
      return !g.length ? '' : '<div class="rsub">' + esc(DAY_KIND[k] || k) + ' · ' + g.length + '</div>' + g.map(function (d) {
        var why = d.reason || {}, u = prUrl(d.pr_url);
        return '<div class="rline drow" data-find><span class="tm">' + esc(d.start) + '</span><span><b class="ref">' + esc(why.ref) + '</b> ' + esc(why.text) +
          '<span class="rdoc"><b>' + esc(d.name) + '</b> · ' + esc(d.repo) + ' · ' + esc(d.host) + (d.login ? ' · ' + esc(d.login) : '') + ' · ' + esc(d.start) + '–' + esc(d.end) + ' · ' + esc(d.cost_text) +
          (d.pr ? ' · ' + (u ? '<a href="' + esc(u) + '" target="_blank" rel="noopener">' + esc(d.pr) + '</a>' : esc(d.pr)) : '') + '</span>' +
          '<span class="rdoc">' + esc(d.outcome) + ' · started by ' + esc(why.by) + '</span></span>' + dayState(d.state) + '</div>';
      }).join('');
    }).join('') + (rows.length ? '' : '<p class="dim small">No dispatched session matches this filter.</p>');
  }
  function dayYours(R) {
    var by = Object.create(null), names = Object.create(null);
    (R.owner || []).forEach(function (s) { var r = s.repo || '(no repo)'; (by[r] = by[r] || []).push(s); });
    (R.dispatched || []).forEach(function (d) { names[d.id] = d.name; });
    if ((R.counts || {}).owner == null) return '<p class="dim small">Your sessions are unread: no usage file read for this day.</p>';
    return Object.keys(by).sort().map(function (r) {
      return '<div class="rsub">' + esc(r) + ' · ' + by[r].length + '</div>' + by[r].map(function (s) {
        var st = (s.started || []).map(function (id) { return names[id] || id; }), u = prUrl(s.pr_url);
        return '<div class="rline drow" data-find><span class="tm">' + esc(s.start) + '</span><span>' + esc(s.name) + '<span class="rdoc"><b>' + esc(s.host) + '</b> · ' + esc(s.start) + '–' + esc(s.end) + ' · ' + esc(s.cost_text) + (st.length ? ' · started ' + esc(st.join(', ')) : '') + '</span>' +
          '<span class="rdoc">' + (u ? '<a href="' + esc(u) + '" target="_blank" rel="noopener">' + esc(s.outcome) + '</a>' : esc(s.outcome)) + '</span></span>' + dayState(s.state) + '</div>';
      }).join('');
    }).join('') || '<p class="dim small">No session of yours that may be named this day.</p>';
  }
  function dayNeeds(R) {
    var N2 = R.needs || [], all = (R.counts || {}).needs != null ? R.counts.needs : N2.length;
    if (!N2.length) return '<p class="dim small">Nothing from this day waits on you.</p>';
    return (all > N2.length ? '<p class="dim small">' + N2.length + ' of ' + esc(all) + '; the rest are under Dispatched, waiting.</p>' : '') + N2.map(function (n) {
      var u = prUrl(n.pr_url);
      return '<div class="rline" data-find><span class="tm">you</span><span><b>' + esc(n.text) + '</b><span class="rdoc">' + esc(n.detail) + '</span></span><span class="rr">' + (u ? '<a href="' + esc(u) + '" target="_blank" rel="noopener">pull request</a>' : '') + '</span></div>';
    }).join('');
  }
  function dayLogbook(R) {
    var lb = R.logbook;
    if (!lb || !lb.opened || !lb.closed) return '<p class="dim small">The logbook did not read for this day: see what this report read.</p>';
    var labels = Object.create(null);
    ['opened', 'closed'].forEach(function (k) { Object.keys(lb[k].labels || {}).forEach(function (n) { labels[n] = labels[n] || { opened: 0, closed: 0 }; labels[n][k] = lb[k].labels[n]; }); });
    return Object.keys(labels).length ? '<table class="spendt"><tr><td>label</td><td class="r">opened</td><td class="r">closed</td></tr>' + Object.keys(labels).sort().map(function (n) { return '<tr><td>' + esc(n) + '</td><td class="r">' + esc(labels[n].opened) + '</td><td class="r">' + esc(labels[n].closed) + '</td></tr>'; }).join('') + '</table>' :
      '<p class="dim small">No label on this day’s issues.</p>';
  }
  function dayBacklog(R) {
    var B = R.backlog;
    if (!B) return '';
    var repos = B.repos || [];
    var hid = B.hidden ? ' ' + esc(B.hidden) + ' repo' + (B.hidden === 1 ? '' : 's') + ' counted, never named.' : '';
    if (B.state === 'unread' && !repos.length) return '<div class="rsub">Backlog</div><p class="dim small">Backlog: unread' + (B.why ? ' — ' + esc(B.why) : '') + '.' + hid + '</p>';
    if (!repos.length) return '<div class="rsub">Backlog</div><p class="dim small">No open repo in the desk’s bound.' + hid + '</p>';
    return '<div class="rsub">Backlog</div>' + repos.map(function (r) {
      var f = r.filer || {};
      return '<div class="drcompletion" data-find>' + esc(r.line) +
        (f.line ? '<span class="rdoc">' + esc(f.line) + '</span>' : '') + '</div>';
    }).join('') + (B.hidden ? '<p class="dim small">' + esc(B.hidden) + ' repo' + (B.hidden === 1 ? '' : 's') + ' counted, never named.</p>' : '');
  }
  function dayCompleted(R) {
    var F = R.fixed;
    if (!F) return '';
    return '<div class="rsub">Completed work</div><p class="dim small">' + esc(F.headline) + '</p>' +
      (F.rows || []).map(function (r) {
        var u = prUrl(r.pr_url);
        return '<div class="drcompletion" data-find><span class="rdoc">' + esc(r.kind) + ' · ' + esc(r.ref) + '</span>' +
          (u ? '<a href="' + esc(u) + '">' + esc(r.title) + '</a>' : esc(r.title)) +
          '<span class="rdoc">started by ' + esc(r.road) + ' · landing ' + esc(r.landing) + '</span></div>';
      }).join('');
  }
  function dayMachineOpen(R) {
    var M = R.machine_open;
    if (!M) return '';
    if (M.state === 'unread') return '<div class="rsub">Open machine issues</div><p class="dim small">Open machine issues did not read: unread, never zero.</p>';
    var held = [];
    if (M.confidential) held.push(M.confidential + ' in confidential scopes');
    if (M.guarded) held.push(M.guarded + ' in guarded repos');
    if (M.unread_held) held.push(M.unread_held + ' whose repo or host did not read');
    var n = M.count || 0, head = (M.state === 'partial' ? 'At least ' : '') + n + ' silent machine-class issue' + (n === 1 ? '' : 's') +
      ' still open' + (held.length ? '; ' + held.join(', ') + ' (counted, never named)' : '') + '.';
    return '<div class="rsub">Open machine issues</div><p class="dim small">' + esc(head) + '</p>' +
      ((M.rows || []).length ? (M.rows || []).map(function (r) {
        return '<div class="drcompletion" data-find><span class="rdoc">' + esc(r.kind || r.class) + ' · ' + esc(r.ref) + (r.opened ? ' · opened ' + esc(r.opened) : '') + '</span>' + esc(r.title) + '</div>';
      }).join('') : '');
  }
  function dayReportHTML() {
    var D = dayReport(), ds = reportDays(), R = reportDay(), h = reportsBar();
    var unread = function (why) { return '<div class="quietday drunread" data-k="drunread">' + art('quietNight', 44) + '<div><b>Unread, not zero.</b> ' + esc(why) + '</div></div>'; };
    if (D.state !== 'ok' || !R) return h + unread(D.why || 'No day has been read.');
    h += '<div class="drdays" data-k="drdays">' + ds.map(function (d) {
      return '<button type="button" class="drday' + (d.day === R.day ? ' on' : '') + '" data-day="' + esc(d.day) + '" data-k="drday-' + esc(d.day) + '">' + esc(d.day.slice(5)) + (d.unread ? '<small>unread</small>' : '') + '</button>';
    }).join('') + '</div>';
    if (R.unread) return h + unread(R.day + ': ' + R.unread + '.');
    var C = R.counts || {}, U = R.usage || {}, warn = U.state === 'unread' ? 'No usage file read for this day: the counts and the spend are unread, not zero.' :
      U.state === 'partial' ? 'Not read in full: ' + [].concat(U.not_read || []).join(', ') + '. The counts and the spend are a floor.' : '';
    if (warn) h += '<p class="drwarn t-bad" data-k="drwarn">' + esc(warn) + '</p>';
    var tabs = [['needs', 'Needs you', C.needs != null ? C.needs : (R.needs || []).length], ['yours', 'Your sessions', C.owner == null ? '–' : C.owner], ['dispatched', 'Dispatched', C.dispatched || 0], ['logbook', 'Logbook', R.logbook && R.logbook.opened ? R.logbook.opened.count : '–']];
    var body = V.rtab === 'needs' ? dayNeeds(R) : V.rtab === 'yours' ? dayYours(R) + dayCounted(R) : V.rtab === 'logbook' ? dayLogbook(R) : dayDispatched(R) + dayCounted(R);
    h += dayTiles(R) + '<div class="drbacklog" data-k="drbacklog">' + dayBacklog(R) + '</div>' + '<div class="drcompleted" data-k="drcompleted">' + dayCompleted(R) + '</div>' + '<div class="drmachine" data-k="drmachine">' + dayMachineOpen(R) + '</div>' + '<div class="drtabs" data-k="drtabs">' + tabs.map(function (t) { return '<a href="' + dayHref(t[0], V.rf) + '" data-rtab="' + t[0] + '"' + (V.rtab === t[0] ? ' class="on"' : '') + '>' + t[1] + ' <b>' + esc(t[2]) + '</b></a>'; }).join('') + '</div>' +
      '<div class="drbody" data-k="drbody">' + body + '</div>';
    return h + '<div class="drsrcs" data-k="drsrcs"><div class="rsub">What this report read</div>' + (R.sources || []).map(function (s) {
      return '<div class="rline" data-find><span class="tm' + (s.state === 'ok' ? '' : ' t-bad') + '">' + esc(s.state) + '</span><span>' + esc(s.name) + '<span class="rdoc">' + esc(s.detail) + '</span></span><span></span></div>';
    }).join('') + '<p class="dim small">A source that did not read says unread, never zero. Written ' + esc(R.made) + ', ' + esc(R.tz) + ' time, with no model call.</p></div>';
  }
  /* ── Reports · Completed (docs/daily-report-v3-2026-12-29.md, part C): the day in one screen — its biggest wins as cards,
     what needs a look beside them, the hours it landed in — then each project's landings as dots, the finished ships with
     their pictures, what the day took, and the long lists as one-line rows that open on a click. Every field may be
     missing: it reads "not collected yet", never 0. V.print draws the same day for paper (dayPrint). ── */
  // # cq: new-giant board_page inlines this one script; splitting a view out changes helm_render, a change of its own
  function obj(v) { return !!v && typeof v === 'object' && !Array.isArray(v); }
  function objs(v) { return (Array.isArray(v) ? v : []).filter(obj); }
  function num(v) { return typeof v === 'number' && isFinite(v) ? v : null; }
  function str(v) { return typeof v === 'string' ? v.trim() : ''; }
  var NOTYET = '<span class="notyet">not collected yet</span>';
  function val(v) { return (typeof v === 'string' && v.trim()) || num(v) !== null ? esc(v) : NOTYET; }
  function httpsUrl(u) { return /^https:\/\/[^\s"'<>`]+$/.test(u || '') ? u : ''; }
  function outLink(u, words, cls) { u = httpsUrl(u); return u ? '<a' + (cls ? ' class="' + cls + '"' : '') + ' href="' + esc(u) + '" target="_blank" rel="noopener">' + words + '</a>' : ''; }
  function dayShip(s) {   // a ship the board knows links to its page here; else to its own https address; else it is a name
    var id = s.id == null ? '' : String(s.id), r = id && shipOf(id);
    if (r && !(V.print && httpsUrl(s.url))) return shipLink(r);   // on paper the board's own page is no address
    var name = String(s.name || id || 'unnamed ship'), inner = art('pennant', 13) + esc(name), hue = ' data-hue="' + hueOf(id || name) + '"';
    return httpsUrl(s.url) ? '<a class="ship"' + hue + ' href="' + esc(s.url) + '" target="_blank" rel="noopener">' + inner + '</a>' : '<span class="ship"' + hue + '>' + inner + '</span>';
  }
  /* one ref of a summary line: a ship this board knows opens its page here, else its https address, else plain words */
  function refLink(r) {
    var id = str(r.id), s = id && shipOf(id), words = str(r.label) || (s ? shipName(s) : ''), far = httpsUrl(r.url);
    if (!words) return '';
    var ship = !!s || r.kind === 'ship' || r.kind === 'doc', inner = (ship ? art('pennant', 11) : '') + '<span>' + esc(words) + '</span>', hue = ship ? ' data-hue="' + hueOf(id || words) + '"' : '';
    if (s && !(V.print && far)) return '<a class="rref"' + hue + ' data-goship="' + esc(id) + '" href="?view=ship&amp;ship=' + encodeURIComponent(id) + '">' + inner + '</a>';
    return far ? '<a class="rref"' + hue + ' href="' + esc(far) + '" target="_blank" rel="noopener">' + inner + '</a>' : '<span class="rref off"' + hue + '>' + inner + '</span>';
  }
  function refsHTML(refs) { var h = refs.map(refLink).join(''); return h ? '<span class="refs">' + h + '</span>' : ''; }
  /* one line the summary says: a plain string (a day written before the refs) or {text, refs, …}; anything else is none */
  function saidOf(x) {
    var o = obj(x) ? x : {}, t = typeof x === 'string' ? x.trim() : str(o.text);
    return t ? { text: t, refs: objs(o.refs), repo: str(o.repo), big: o.big === true, blocker: !!o.blocker } : null;
  }
  function saidList(v) { return (Array.isArray(v) ? v : []).map(saidOf).filter(Boolean); }
  function briefOf(D) { return obj(D.brief) && D.brief.state === 'ok' ? D.brief : null; }
  /* the wins: the ones the summary marked `big`, else its first three; the rest go under their project */
  function winsOf(D) {
    var all = saidList((briefOf(D) || {}).achievements), big = all.filter(function (a) { return a.big; });
    var top = (big.length ? big : all).slice(0, 3);
    return { top: top, rest: all.filter(function (a) { return top.indexOf(a) < 0; }) };
  }
  /* a fold or a "+N more" is V.folds[date|name]: the poll rebuilds the view from V, so it stays open over a redraw. On paper
     it is its words alone */
  function isOpen(key) { return !!V.folds[key] || (V.found && !V.print); }   // a word in the find box opens every list, or a folded row would never be found
  function foldBtn(key, cls, words) {
    if (V.print) return '<div class="' + cls + '" data-k="fold-' + esc(key) + '">' + words + '</div>';
    return '<button type="button" class="' + cls + (isOpen(key) ? ' on' : '') + '" data-k="fold-' + esc(key) + '" data-act="fold" data-fold="' + esc(key) + '" title="' + (isOpen(key) ? 'Close' : 'Open') + '">' + words + '</button>';
  }

  /* ── the top of the day: the week's strip, the wins, what needs a look ── */
  function weekHTML(ds, D) {
    var mx = Math.max.apply(null, ds.map(function (d) { return (d.landed || []).length; }).concat([1]));
    return '<div class="days" data-k="days">' + ds.map(function (d) {
      var n = (d.landed || []).length, sp = daySpend(d), ev = d.events || [], you = ev.filter(function (e) { return e.who === 'you'; }).length;
      var says = d.label + ': ' + (d.prs_unread ? 'at least ' : '') + n + ' landed, ' + (d.answers_unread ? 'decisions unread, ' : ev.length + ' decided (' + you + ' by you), ') + (sp.pending ? 'spend counted once collected' : money(sp.n));
      return '<button type="button" class="day' + (d.date === D.date ? ' on' : '') + '" data-day="' + esc(d.date) + '" data-k="day-' + esc(d.date) + '" title="' + esc(says) + '"><i class="dbar"><em style="height:' + Math.round(n / mx * 100) + '%"></em></i>' +
        '<b>' + (d.prs_unread ? '≥' : '') + n + '</b><span class="dl">' + (d.today ? 'today' : esc(String(d.label || d.date).replace(/ \w+$/, ''))) + '</span></button>';
    }).join('') + '</div>';
  }
  function winsHTML(D, top) {
    if (!top.length) return briefOf(D) ? '' : '<p class="dim small brief-none" data-k="rbrief">No summary yet for this day.</p>';
    return '<section class="wins n' + top.length + '" data-k="rwins">' + top.map(function (a, i) {
      return '<article class="win" data-k="win-' + i + '" data-hue="' + hueOf(a.repo || a.text) + '"><div class="win-h">' + (a.repo ? esc(a.repo) : 'landed') + '</div><p>' + esc(a.text) + '</p>' + refsHTML(a.refs) +
        '<span class="win-sea">' + art('sloop', 46) + art('waves') + '</span></article>';
    }).join('') + '</section>';
  }
  function heldRow(tm, words, why, right) { return '<div class="rline"><span class="tm">' + tm + '</span><span>' + words + (why ? '<span class="rdoc">' + esc(why) + '</span>' : '') + '</span><span class="rr">' + esc(right || '') + '</span></div>'; }
  /* what needs a look: the summary's issues, blockers first, and behind one line the landings that stopped and the steps
     that wait, as the board's own records hold them (a day with no issue written shows the first of them at once) */
  function looksHTML(D, also) {
    var B = briefOf(D) || {}, li = function (cls, tag, x) { return '<li class="' + cls + '">' + tag + '<span>' + esc(x.text) + refsHTML(x.refs) + '</span></li>'; };
    var issues = saidList(B.issues), odd = saidList(B.anomalies), key = D.date + '|held', raw = [];
    issues = issues.filter(function (x) { return x.blocker; }).concat(issues.filter(function (x) { return !x.blocker; }));
    var stopped = objs(D.stopped), blocked = objs(D.blocked);
    stopped.forEach(function (s) { raw.push(heldRow(esc(s.t || ''), outLink(s.url, esc(s.what)) || esc(s.what), 'did not merge: ' + str(s.why), s.repo)); });
    blocked.forEach(function (s) {
      var name = str(s.ship) || str(s.id) || 'a ship';
      raw.push(heldRow(esc(s.step || ''), refLink({ id: s.id, url: s.url, label: name, kind: 'ship' }) + ' ' + esc(s.title), str(s.why), s.repo));
    });
    var words = [stopped.length ? plural(stopped.length, 'landing') + ' did not merge' : '', blocked.length ? plural(blocked.length, 'step') + ' blocked' : '', D.blocked === null ? 'the blocked steps did not read' : ''].filter(Boolean).join(' · ');
    var open = isOpen(key), first = !issues.length && raw.length && raw.length <= 3;
    var held = first ? '<div class="held-rows">' + raw.join('') + '</div>' : raw.length ? foldBtn(key, 'foldbtn mini', words) + (open ? '<div class="held-rows">' + raw.join('') + '</div>' : '') : words ? '<p class="dim small">' + words + '.</p>' : '';
    var none = briefOf(D) && !raw.length && D.blocked !== null && !D.prs_unread ? '<p class="allclear">' + art('sloop', 26) + 'Clear water: no blocker or issue noted.</p>' : '';
    var cols = [];
    if (issues.length || held || none) cols.push('<div class="look iss' + (none ? ' clear' : '') + '"><h3 class="rsub">Blockers and issues</h3>' + (issues.length ? '<ul>' + issues.map(function (x) { return li(x.blocker ? 'stop' : 'warn', x.blocker ? '<span class="st bad">blocker</span>' : '<i class="mk"></i>', x); }).join('') + '</ul>' : none) + held + '</div>');
    if (odd.length) cols.push('<div class="look anom"><h3 class="rsub">Out of the ordinary</h3><ul>' + odd.map(function (x) { return li('odd', '<i class="mk"></i>', x); }).join('') + '</ul></div>');
    if (also.length) cols.push('<div class="look also2"><h3 class="rsub">Also done</h3><ul>' + also.map(function (x) { return li('won', '<i class="mk"></i>', x); }).join('') + '</ul></div>');
    return cols.length ? '<section class="looks n' + cols.length + '" data-k="rlooks">' + cols.join('') + '</section>' : '';
  }
  function briefBy(D) {
    var B = briefOf(D) || {}, by = [str(B.made) ? 'written ' + esc(B.made) : '', str(B.model) ? esc(B.model) : ''].filter(Boolean);
    return by.length ? '<p class="brief-by" data-k="rby">AI summary · ' + by.join(' · ') + '</p>' : '';
  }

  /* a day whose docs, or whose docs' history, did not read (docs_unread, answers_unread: a scope's own report sets them, the
     shared board never does): its ships and its decisions are unread, never none; a ship with no doc still counts, at least */
  var UNREAD = '<span class="notyet">unread</span>';

  /* ── the day at sea: its three counts over the hours it landed in, 07:00 to 07:00, a sloop where a ship came in ── */
  function hourOf(t) { var m = /^(\d{1,2}):(\d\d)$/.exec(t || ''); return m && +m[1] < 24 && +m[2] < 60 ? (+m[1] + 17) % 24 + m[2] / 60 : null; }   // hours since 07:00
  function seaHTML(D, R) {
    var landed = objs(D.landed), all = R.took + R.by.you.length, bins = [], i, h = '';
    for (i = 0; i < 24; i++) bins.push(0);
    landed.forEach(function (l) { var at = hourOf(l.t); if (at !== null) bins[Math.floor(at)]++; });
    var mx = Math.max.apply(null, bins), hr = function (n) { return ('0' + (n + 7) % 24).slice(-2) + ':00'; }, top = bins.indexOf(mx);
    var fig = function (n, label, sm) { return '<div class="fig"><b>' + n + '</b> <span class="fl">' + label + '</span><div class="sm">' + sm + '</div></div>'; };
    var kind = function (k) { return landed.filter(function (l) { return l.kind === k; }).length; };
    h += '<div class="figs">' + fig((D.prs_unread ? '<small>at least</small> ' : '') + landed.length, 'landed', plural(kind('pr'), 'PR') + (kind('branch') ? ' · ' + plural(kind('branch'), 'branch', 'branches') + ' launched' : '')) +
      fig(D.docs_unread ? (D.ships_done ? '<small>at least</small> ' + D.ships_done : UNREAD) : D.ships_done || 0, (D.ships_done === 1 ? 'ship' : 'ships') + ' finished', D.docs_unread ? 'the docs did not read' : plural((D.finished || []).length, 'step') + ' done') +
      (D.answers_unread ? fig(UNREAD, 'decided', 'the docs’ history did not read') : fig(all, 'decided', 'you ' + R.by.you.length + ' · the skippers ' + R.took)) + '</div>';
    if (mx) {
      var now = D.today && num(D.starts) !== null ? Math.max(0, Math.min(100, (nowMs() - D.starts * 1000) / 864e3)) : null;
      var crew = objs(D.ships).map(function (s) {
        var g = objs(D.groups).filter(function (x) { return x.id === s.id; })[0], ats = g ? objs(g.steps).map(function (x) { return hourOf(x.t); }).filter(function (x) { return x !== null; }) : [];
        return ats.length ? { s: s, at: Math.max.apply(null, ats) } : null;
      }).filter(Boolean);
      var seen = {}, boats = crew.map(function (c) {
        var b = Math.floor(c.at), up = seen[b] = (seen[b] || 0) + 1;
        return '<a class="sboat" data-hue="' + hueOf(c.s.id) + '" href="#' + rshipId(c.s) + '" data-jump="' + rshipId(c.s) + '" style="left:' + ((b + 0.5) / 24 * 100).toFixed(2) + '%;bottom:calc(' + Math.round(bins[b] / mx * 58) + 'px + ' + (up - 1) * 20 + 'px)" title="' + esc(str(c.s.name) || 'a ship') + ' finished">' + art('sloop', 26) + '</a>';
      }).join('');
      h += '<div class="hours">' + bins.map(function (n, j) { return '<i title="' + hr(j) + ' to ' + hr(j + 1) + ': ' + n + ' landed"><em style="height:' + (n ? Math.max(3, Math.round(n / mx * 58)) : 0) + 'px"></em>' + (j === top ? '<b>' + n + '</b>' : '') + '</i>'; }).join('') + boats +
        (now !== null && now < 100 ? '<span class="nowl" style="left:' + now.toFixed(2) + '%"></span>' : '') + '</div><div class="hax"><span>07:00</span><span>13:00</span><span>19:00</span><span>01:00</span><span>07:00</span></div>';
    }
    return '<section class="dsea" data-k="rsea"><div class="lbl2">' + (mx ? 'Landings by the hour' : 'The day') + '</div>' + h + art('waves') + '</section>';
  }

  /* ── what each project got: every landing one dot that opens its pull request, the project's wins beside them ── */
  var PIP = [['s', 'ship step', 'ship steps'], ['o', 'other change', 'other changes'], ['f', 'bug fix', 'bug fixes'], ['u', 'upkeep', 'upkeep']];
  function projectsHTML(D, rest) {
    var landed = objs(D.landed), by = Object.create(null), kind = Object.create(null), k = function (l) { return str(l.url) || str(l.what); };
    objs(D.fixes).forEach(function (l) { kind[k(l)] = 'f'; }); objs(D.upkeep).forEach(function (l) { kind[k(l)] = 'u'; });
    landed.forEach(function (l) { var r = str(l.repo) || 'no repo named'; (by[r] = by[r] || []).push({ l: l, k: kind[k(l)] || (l.ship ? 's' : 'o') }); });
    var repos = Object.keys(by).sort(function (a, b) { return by[b].length - by[a].length || (a < b ? -1 : 1); });
    if (!repos.length) return '';
    var dots = function (rows) {
      return PIP.map(function (p) { return rows.filter(function (x) { return x.k === p[0]; }).map(function (x) {
        var l = x.l, u = httpsUrl(l.url), t = ' class="pip ' + p[0] + '" title="' + esc([str(l.what), str(l.title) || str(l.step), str(l.t)].filter(Boolean).join(' · ')) + '"';
        return u ? '<a' + t + ' href="' + esc(u) + '" target="_blank" rel="noopener" tabindex="-1"></a>' : '<i' + t + '></i>';   // the folded lists hold the same links for the keyboard
      }).join(''); }).join('');
    };
    var mine = function (r) { return rest.filter(function (a) { return a.repo === r; }); };
    var small = repos.filter(function (r) { return by[r].length <= 3 && !mine(r).length; }), one = small.length > 1 ? small : [], used = {};
    landed.forEach(function (l, i) { used[kind[k(l)] || (l.ship ? 's' : 'o')] = 1; });
    return '<section class="projs" data-k="rprojs"><div class="gh"><h2 class="lbl">What each project got <b>' + repos.length + '</b></h2><span class="why pkey">' + PIP.filter(function (p) { return used[p[0]]; }).map(function (p) { return '<span><i class="pip ' + p[0] + '"></i>' + p[2] + '</span>'; }).join('') + '</span></div>' +
      repos.filter(function (r) { return one.indexOf(r) < 0; }).map(function (r) {
        var rows = by[r], wins = mine(r);
        return '<div class="proj" data-k="proj-' + esc(r) + '" data-hue="' + hueOf(r) + '" data-find><div class="pj-n"><b>' + rows.length + '</b><span>' + esc(r) + '</span></div><div class="pj-b"><div class="pips">' + dots(rows) + '</div>' +
          (wins.length ? '<ul>' + wins.map(function (a) { return '<li>' + esc(a.text) + refsHTML(a.refs) + '</li>'; }).join('') + '</ul>' : '') + '</div></div>';
      }).join('') + (one.length ? '<div class="proj few" data-k="proj-few"><div class="pj-n"><span>a few each</span></div><div class="pj-b">' + one.map(function (r) { return '<span class="pfew" data-hue="' + hueOf(r) + '">' + esc(r) + '<span class="pips">' + dots(by[r]) + '</span></span>'; }).join('') + '</div></div>' : '') + '</section>';
  }

  /* ── the finished ships: the picture first, then what it brings, its numbers, its goals and its course ── */
  var IMG_RE = /^data:image\/(svg\+xml|png|jpeg|webp);base64,[A-Za-z0-9+/=]+$/;   // an <img> runs no script, and nothing but these bytes gets into one
  function rshipId(s) { return 'rs-' + hid(String(s.id == null ? s.name : s.id)); }
  /* The pictures themselves stay out of the polled state: a figure names one by its key. The map {key: data URI} is the
     figures-snapshot slot on a one-file page, else figures.json beside the page, read when the day on screen names a key the
     map lacks and never by the poll. A key an answered read did not bring is gone: only a new key reads again. A read that
     failed settles nothing (FIG.off, its time): the cards show their course, and a render a minute on asks again. One read
     at a time, so a failure's minute holds for every key */
  var FIG = { map: null, gone: Object.create(null), off: 0, busy: null, left: 0 };
  function figTake(m) { if (obj(m)) Object.keys(m).forEach(function (k) { if (typeof m[k] === 'string' && IMG_RE.test(m[k])) FIG.map[k] = m[k]; }); }
  function figSrc(f) {   // the picture's bytes; '' while a read may still bring them, null when there is none to show
    if (typeof f.src === 'string' && IMG_RE.test(f.src)) return f.src;
    if (!FIG.map) {
      FIG.map = Object.create(null);
      try { figTake(JSON.parse(document.getElementById('figures-snapshot').textContent)); } catch (e) { /* no slot, or null in it: the file */ }
    }
    var k = str(f.key);
    return !k ? null : FIG.map[k] || (FIG.gone[k] || FIG.off ? null : '');
  }
  function figsOf(s) { return objs(s.figures).filter(function (f) { var x = figSrc(f); return x || (x === '' && !V.print); }).slice(0, 2); }   // paper waits for nothing: a picture is there or left out
  function figAsk(D) {
    if (FIG.left || (FIG.off && Date.now() - FIG.off < 60000)) return;
    var want = [];
    objs(D.ships).forEach(function (s) { objs(s.figures).forEach(function (f) { var k = str(f.key); if (k && !figSrc(f) && !FIG.gone[k]) want.push(k); }); });
    if (!want.length) return;
    var stop = window.AbortController ? new AbortController() : null, t = setTimeout(function () { if (stop) stop.abort(); }, 20000);
    FIG.left = 1;
    FIG.busy = fetch('figures.json', { cache: 'no-cache', signal: stop ? stop.signal : undefined }).then(function (r) {
      if (r.status === 404) return null;   // no such file: an answer, as a map without the key is
      if (!r.ok) throw new Error('figures.json: ' + r.status);
      return r.json();
    }).then(function (m) {
      figTake(m); FIG.off = 0;
      want.forEach(function (k) { FIG.gone[k] = 1; });
    }).catch(function () { FIG.off = Date.now(); }).then(function () {
      clearTimeout(t); FIG.left = 0;
      if (V.view === 'reports' && !V.print) render();
    });
  }
  /* what a print waits for: the read under way, at most MS; null when every picture is here or known not to come */
  function figWait(ms) { return FIG.left ? Promise.race([FIG.busy, new Promise(function (ok) { setTimeout(ok, ms); })]) : null; }
  function figWide(f) { return !(num(f.w) > 0 && num(f.h) > 0) || f.w / f.h >= 1.9; }   // a diagram this wide takes the card's whole width, and scrolls at its own size when opened
  /* its box comes from w and h alone (--w, --r: board.css), so the empty place a picture still on its way holds is the very
     box the picture then fills, and nothing below it moves */
  function figImg(f, name) {
    var w = num(f.w), h = num(f.h), src = figSrc(f), sized = w > 0 && h > 0, box = ' class="pic-b' + (sized || !src ? ' sized' : '') + '"' + (sized || !src ? ' style="--w:' + (sized ? Math.round(w) : 900) + 'px;--r:' + (sized ? w / h : 3).toFixed(4) + '"' : '');
    return src ? '<img' + box + ' src="' + src + '" alt="' + esc(str(f.caption) || 'A picture of ' + name) + '">' : '<span' + box + ' title="' + esc(str(f.caption)) + '"></span>';
  }
  function shipFigs(D, s) {
    var fs = figsOf(s), name = str(s.name) || 'the ship';
    return !fs.length ? '' : '<div class="rs-figs' + (fs.length > 1 && !fs.some(figWide) ? ' two' : '') + '">' + fs.map(function (f, i) {
      var cap = [esc(str(f.caption)), outLink(f.url, 'source ↗')].filter(Boolean).join(' · '), img = figImg(f, name), here = !!figSrc(f);
      return '<figure class="fg">' + (V.print || !here ? '<div class="fg-b' + (here ? '' : ' wait') + '">' + img + '</div>' : '<button type="button" class="fg-b" data-act="figure" data-fig="' + esc(D.date + '|' + i + '|' + s.id) + '" title="Open it larger">' + img + '<span class="zoom">⤢</span></button>') + (cap ? '<figcaption>' + cap + '</figcaption>' : '') + '</figure>';
    }).join('') + '</div>';
  }
  function figureSheet(key) {   // a picture larger, in the board's own sheet; the key names its day, its place and its ship
    var p = String(key).split('|'), D = daysList().filter(function (d) { return d.date === p[0]; })[0] || {}, id = p.slice(2).join('|');
    var s = objs(D.ships).filter(function (x) { return String(x.id) === id; })[0], f = s && figsOf(s)[+p[1]];
    if (!f || !figSrc(f)) return;
    $('#sheet').innerHTML = '<button type="button" class="iconbtn x" data-act="close" title="Close  esc">✕</button><h2>' + esc(str(s.name) || 'A finished ship') + '</h2><figure class="fg big' + (figWide(f) ? ' wide' : '') + '"><div class="fg-b" tabindex="0">' + figImg(f, str(s.name) || 'the ship') + '</div>' + (str(f.caption) ? '<figcaption>' + esc(f.caption) + '</figcaption>' : '') + '</figure>';
    openSheet();
  }
  function chartOf(m) {   // before, expected, landed on one scale: only where both ends of the goal are numbers
    var c = obj(m.chart) ? m.chart : null;
    return c && num(c.was) !== null && num(c.target) !== null && c.was >= 0 && c.target >= 0 && !(num(c.landed) < 0) ? { was: c.was, target: c.target, landed: num(c.landed), unit: str(c.unit) } : null;
  }
  function goalHTML(m, said) {
    var c = chartOf(m), got = m.measured == null || m.measured === '' ? '' : val(m.measured), h = '<div class="imp' + (c ? ' ch' : '') + '"><div class="im">' + val(m.metric) + '</div>';
    if (!c) return h + '<div class="iw"><i>was</i><span>' + val(m.today) + '</span></div><div class="iw"><i>expected</i><span>' + val(m.target) + '</span></div>' + (got || said ? '<div class="iw landed"><i>landed</i><span>' + (got || '<span class="notyet">not measured yet</span>') + '</span></div>' : '') + '</div>';
    var mx = Math.max(c.was, c.target, c.landed || 0) || 1, unit = c.unit === '%' ? '%' : '';
    var bar = function (cls, label, v, full) { return '<div class="ib ' + cls + '" title="' + esc(label + ': ' + (str(full) || v)) + '"><i>' + label + '</i><span class="it"><em style="width:' + (v / mx * 100).toFixed(1) + '%"></em></span><b>' + v.toLocaleString('en-US') + unit + '</b></div>'; };
    return h + bar('was', 'was', c.was, m.today) + bar('exp', 'expected', c.target, m.target) + (c.landed !== null ? bar('got', 'landed', c.landed, m.measured) : got ? '<div class="iw landed"><i>landed</i><span>' + got + '</span></div>' : said ? '<div class="ib none"><i>landed</i><span class="it"></span><b class="notyet">not measured yet</b></div>' : '') +
      (c.unit && !unit ? '<div class="iu">in ' + esc(c.unit) + '</div>' : '') + '</div>';
  }
  function impactHTML(D, s) {
    if (!Array.isArray(s.impact)) return '<p class="dim small rimp-none">Impact ' + NOTYET + '.</p>';
    var all = objs(s.impact), key = D.date + '|impact|' + s.id;
    if (!all.length) return '<p class="dim small rimp-none">No impact measure stated.</p>';
    var got = all.some(function (m) { return (m.measured != null && m.measured !== '') || (chartOf(m) || {}).landed != null; });   // none measured: said once under the goals, not on each
    all = all.filter(chartOf).concat(all.filter(function (m) { return !chartOf(m); }));
    return '<div class="rimp"><h4 class="rsub">What it should change</h4><div class="imps">' + (isOpen(key) ? all : all.slice(0, GOALS)).map(function (m) { return goalHTML(m, got); }).join('') + '</div>' +
      (got ? '' : '<p class="dim small rimp-none">Landed impact: not measured yet.</p>') + (all.length > GOALS ? foldBtn(key, 'lnk more', isOpen(key) ? 'Show fewer' : '+' + (all.length - GOALS) + ' more') : '') + '</div>';
  }
  /* a ship's course, start to finish: each step a mark at the day it landed, marks of one stretch stacked. With no
     picture it is the ship's picture, so it takes the board's own sky and sea */
  var LEGS = 18, GOALS = 2;
  function voyageHTML(s, solo) {
    var tl = objs(s.timeline).filter(function (x) { return num(x.at) !== null; }).sort(function (a, b) { return a.at - b.at; }), had = Array.isArray(s.timeline);
    var t0 = num(s.started), t1 = tl.length ? tl[tl.length - 1].at : null;
    if (tl.length && (t0 === null || t0 > tl[0].at)) t0 = tl[0].at;
    if (t1 === null && t0 !== null && num(s.days) !== null) t1 = t0 + s.days * 86400;
    if (!tl.length && !solo) return '';
    var legs = {}, high = 0, marks = tl.map(function (x) {
      var i = t1 > t0 ? Math.min(LEGS - 1, Math.floor((x.at - t0) / (t1 - t0) * LEGS)) : LEGS - 1, up = legs[i] = (legs[i] || 0) + 1; high = Math.max(high, Math.min(up, 6));
      return { x: x, i: i, up: up };
    }).filter(function (m) { return m.up <= 6; }).map(function (m) {
      var more = m.up === 6 ? legs[m.i] - 6 : 0, step = str(m.x.step);
      return '<i class="vm" style="left:' + ((m.i + 0.5) / LEGS * 100).toFixed(2) + '%;bottom:' + (m.up - 1) * 24 + 'px" title="' + esc([step, str(m.x.title), dt(m.x.at * 1000, 1)].filter(Boolean).join(' · ')) + '">' + (more > 0 ? '+' + (more + 1) : esc(step.replace(/^S(?=\d)/, '').slice(0, 3))) + '</i>';
    }).join('');
    var bare = tl.length ? '' : had ? 'no step carries a date' : 'step dates ' + NOTYET, days = num(s.days) === null ? '' : plural(s.days, 'day') + (bare ? '' : '<span class="wide"> from start to finish</span>');
    var ends = t0 === null ? '<span>' + bare + '</span>' : '<span>' + dt(t0 * 1000).slice(4) + '</span><span>' + [days, bare].filter(Boolean).join(' · ') + '</span><span>' + (t1 === null ? '' : dt(t1 * 1000).slice(4)) + '</span>';
    return '<div class="voy' + (solo ? ' solo' : '') + '"><div class="voy-in" style="height:' + (Math.max(1, high) * 24 + 12) + 'px">' + marks + '<span class="voy-end">' + art('finishLine', solo ? 44 : 32) + '</span></div>' + (solo ? art('waves') : '') + '<div class="voy-ax">' + ends + '</div></div>';
  }
  function finishedShipsHTML(D) {
    var done = objs(D.ships);
    if (!done.length) return '';
    var stat = function (label, v, one) { return '<div class="rs-stat"><b>' + (v === null ? NOTYET : v) + '</b><span class="fl">' + (v === '1' && one ? one : label) + '</span></div>'; };
    var count = function (v) { return num(v) === null ? null : esc(v); };
    return '<section class="rships" data-k="rships"><div class="gh"><h2 class="lbl ok">Finished ships <b>' + done.length + '</b></h2></div>' + done.map(function (s) {
      var st = Array.isArray(s.steps) && num(s.steps[0]) !== null && num(s.steps[1]) !== null ? esc(s.steps[0]) + ' of ' + esc(s.steps[1]) : null, figs = shipFigs(D, s);
      return '<article class="rship' + (figs && !figsOf(s).some(figWide) ? ' pic' : '') + '" id="' + rshipId(s) + '" data-k="rship-' + esc(s.id) + '" data-hue="' + hueOf(s.id == null ? s.name : s.id) + '" data-find>' + (figs || voyageHTML(s, true)) + '<div class="rs-b"><div class="rs-h">' + dayShip(s) + (s.repo ? '<span class="rs-repo">' + esc(s.repo) + '</span>' : '') + '</div>' +
        '<p class="rs-brings">' + (str(s.brings) ? esc(s.brings) : 'What it brings: ' + NOTYET + '.') + '</p>' +
        '<div class="rs-stats">' + stat('steps', st) + stat('days', count(s.days), 'day') + stat('PRs', count(s.prs), 'PR') + stat('spend', num(s.eff) !== null ? dollars(s.eff) + 'e' : num(s.cost) === null ? null : money(s.cost)) + stat('decisions', count(s.decisions), 'decision') + '</div>' +
        impactHTML(D, s) + (figs ? voyageHTML(s, false) : '') + '</div></article>';
    }).join('') + '</section>';
  }

  /* ── what the day took: three figures, each with one split bar ── */
  function mins(m) { m = Math.round(m); return m < 60 ? m + ' m' : Math.floor(m / 60) + ' h' + (m % 60 ? ' ' + (m % 60) + ' m' : ''); }
  function compactN(n) {
    var u = n >= 1e9 ? [1e9, 'B'] : n >= 1e6 ? [1e6, 'M'] : n >= 1e3 ? [1e3, 'k'] : [1, ''];
    return (n / u[0]).toFixed(u[0] > 1 && n / u[0] < 10 ? 1 : 0) + u[1];
  }
  /* a split bar and its key: PARTS [{name, n, words, note}] in the collector's own order, so a part keeps its shade from day
     to day (a list that leaves parts out gives each its own, SH); a part with no number is in the key alone */
  function splitHTML(parts) {
    var tot = parts.reduce(function (a, p) { return a + (p.n > 0 ? p.n : 0); }, 0), sh = function (i) { var own = parts[i].sh; return own === '' ? ' none' : ' sh' + Math.min(own === undefined ? i : own, 4); };
    return (tot ? '<div class="split">' + parts.map(function (p, i) { return p.n > 0 ? '<i class="' + sh(i).trim() + '" style="flex:' + (p.n / tot).toFixed(4) + '" title="' + p.name + '"></i>' : ''; }).join('') + '</div>' : '') +
      '<div class="skey">' + parts.map(function (p, i) { return '<div class="sk1"' + (p.tip ? ' title="' + esc(p.tip) + '"' : '') + '><i class="sw' + sh(i) + '"></i><span>' + p.name + (p.note ? ' <span class="dim">' + p.note + '</span>' : '') + '</span><b>' + p.words + '</b></div>'; }).join('') + '</div>';
  }
  /* one resource tile: a part that is missing is "not collected yet", an unread one says so with its why, a partial one
     is a floor ("at least", the why on hover). BODY gives {big, lead, more} from a part that read, or null for no figure */
  function resTile(key, title, hue, part, body) {
    var p = obj(part) ? part : null, why = p && typeof p.why === 'string' ? p.why : '';
    var b = p && p.state !== 'unread' ? body(p) : null;
    var floor = !!b && (p.state === 'partial' || b.floor), lead = b && (b.said || (floor ? 'at least' : b.lead));
    var big = b ? (lead ? '<small>' + lead + '</small> ' : '') + b.big : p && p.state === 'unread' ? '<span class="notyet">unread</span>' : NOTYET;
    return '<div class="tile part" data-hue="' + hue + '" data-k="res-' + key + '"><div class="fl">' + title + '</div><div class="big"' + (floor && why ? ' title="' + esc(why) + '"' : '') + '>' + big + '</div>' +
      (b ? b.more : p && why ? '<div class="sm">' + esc(why) + '</div>' : '') + '</div>';
  }
  var DISTRACT = { paste: 'paste', handback: 'hand-back', permission: 'permission prompt', ask: 'ask', login: 'login', repeat: 'repeat' };
  var TIME = [['typing', 'typing'], ['pages', 'pages'], ['recordings', 'recordings'], ['vscode', 'VS Code']];
  /* where the owner's minutes came from: one bar whose parts sum to the day, then the overhead, which is no part of its own
     but some of the same minutes. A day counted before 2026-12-29 has no parts and shows none */
  function timeParts(a) {
    var P = obj(a.parts) ? a.parts : null, O = P && obj(P.overhead) ? num(P.overhead.min) : null;
    if (!P) return '';
    var rows = TIME.map(function (t, i) {
      var p = obj(P[t[0]]) ? P[t[0]] : null, n = p ? num(p.min) : null, read = p && p.state !== 'unread' && n !== null;
      if (read && !n && p.state === 'ok') return null;
      return { name: t[1], sh: i, n: read ? n : null, tip: p ? str(p.why) : '', words: read ? (p.state === 'partial' ? '≥ ' : '') + mins(n) : '<span class="notyet">unread</span>' };
    }).filter(Boolean);
    if (O) rows.push({ name: 'of which overhead', sh: '', n: null, note: 'shared', tip: 'what no one session took, spread evenly over them', words: mins(O) });
    return '<div class="tparts" data-k="tparts">' + splitHTML(rows) +
      (str(a.misses) ? '<div class="sm" data-k="tmiss">Not seen: ' + esc(a.misses) + '.</div>' : '') + '</div>';
  }
  /* the day's longest sessions. The link opens one in VS Code on the Mac that ran it, so on paper it is a plain name */
  function sessionsHTML(a) {
    var top = objs(a.top).filter(function (s) { return str(s.title) && num(s.min) !== null; });
    var row = function (what, m, cls) { return '<div class="ts' + (cls || '') + '"><span>' + what + '</span><b>' + mins(m) + '</b></div>'; };
    var rest = [['other sessions', a.other_min], ['confidential scopes', a.confidential_min]].filter(function (x) { return num(x[1]) > 0; });
    if (!top.length) return '';   // the rest of nothing named is the whole day, which the tile says
    return '<div class="tsess" data-hue="gold" data-k="tsess"><div class="fl">The longest sessions</div>' + top.map(function (s) {
      var t = esc(s.title), at = /^vscode:\/\/anthropic\.claude-code\/open\?session=[\w-]{1,80}$/.test(str(s.url)) && !V.print ? s.url : '';
      return row(at ? '<a href="' + esc(at) + '" title="opens in VS Code, on the Mac that ran it">' + t + '</a>' : t, s.min);
    }).join('') + rest.map(function (x) { return row(x[0], x[1], ' dim'); }).join('') + '</div>';
  }
  function timeBody(a) {
    var m = num(a.active_min);
    if (m === null) return null;
    if (a.overhead_min !== undefined) {   // a confidential scope's own page: its share of the day is all that is known of it
      return { lead: 'about', said: a.before ? 'about' : '', big: mins(m), more: (num(a.overhead_min) ? '<div class="sm">' + mins(a.overhead_min) + ' of it in no one session</div>' : '') +
        (a.before ? '<div class="sm">As counted before the list of repos and scopes changed.</div>' : '') };
    }
    var line = [['messages', 'message'], ['sessions', 'session'], ['switches', 'switch', 'switches']].map(function (w) {
      var n = num(a[w[0]]); return n === null ? w[0] + ' ' + NOTYET : plural(n, w[1], w[2]);
    }).join(' · ');
    var I = obj(a.interruptions) ? a.interruptions : {}, total = num(I.total), known = ['paste', 'handback', 'permission', 'ask'], left = 0;
    var parts = known.filter(function (k) { return num(I[k]) > 0; }).map(function (k) { return { name: DISTRACT[k] + (I[k] === 1 ? '' : 's'), n: I[k], words: I[k] }; });
    Object.keys(I).forEach(function (k) { if (k !== 'total' && known.indexOf(k) < 0 && num(I[k]) > 0) left += I[k]; });
    if (left) parts.push({ name: 'other', n: left, words: left });
    return { lead: 'about', big: mins(m), more: '<div class="sm">' + line + '</div>' + timeParts(a) + '<div class="sm distract">' + (total === null ? 'distractions ' + NOTYET : '<b>' + total + '</b> ' + (total === 1 ? 'distraction' : 'distractions')) + '</div>' + (total !== null && parts.length ? splitHTML(parts) : '') };
  }
  function tokenBody(t) {
    var vs = objs(t.vendors), eff = vs.filter(function (v) { return num(v.eff) !== null; });
    if (!eff.length) return null;
    return { floor: vs.some(function (v) { return v.state !== 'ok' || num(v.eff) === null; }), big: dollars(eff.reduce(function (a, v) { return a + v.eff; }, 0)) + 'e',
      more: splitHTML(vs.map(function (v) {
        var n = num(v.tokens), e = num(v.eff);
        return { name: esc(v.name || v.vendor || 'vendor'), n: e, note: n === null ? '' : compactN(n) + ' tokens', tip: v.state === 'partial' ? 'read in part' : '',
          words: e === null ? (v.state === 'unread' ? '<span class="notyet">unread</span>' : NOTYET) : (v.state === 'partial' ? '≥ ' : '') + dollars(e) + 'e' };
      })) };
  }
  function infraBody(i) {
    if (num(i.usd) === null) return null;
    return { big: dollars(i.usd), more: splitHTML(objs(i.rows).map(function (r) { return { name: esc(r.name), n: num(r.usd), note: '', tip: str(r.detail), words: num(r.usd) === null ? NOTYET : dollars(r.usd) }; })) };
  }
  function resourcesHTML(D) {
    var R = obj(D.resources) ? D.resources : {}, ran = obj(R.attention) && R.attention.state !== 'unread' ? sessionsHTML(R.attention) : '';
    return '<section class="took" data-k="rres"><div class="gh"><h2 class="lbl">What it took</h2></div><div class="tiles res' + (ran ? ' ran' : '') + '" data-k="rtiles">' + resTile('time', 'Your time', 'gold', R.attention, timeBody) + resTile('tokens', 'Tokens', 'violet', R.tokens, tokenBody) + resTile('infra', 'Infra', 'teal', R.infra, infraBody) + ran + '</div></section>';
  }

  /* ── the long lists, one line each: its count, its share as a bar, and its rows behind a click ── */
  /* one landing: its time, what it was (linked through the https check), and the repo; WHO prefixes a ship's step */
  function landRow(l, who, find) {
    var what = str(l.what) ? esc(l.what) : NOTYET, says = str(l.title) || (l.step ? (who || '') + l.step : '');
    var whatH = outLink(l.url, what) || '<span class="' + (l.kind === 'pr' ? 'mono' : 't-run') + '">' + what + '</span>';
    return '<div class="rline"' + (find ? ' data-find' : '') + '><span class="tm">' + esc(l.t) + '</span><span>' + whatH + (says ? ' · ' + esc(says) : '') +
      (l.why ? '<span class="rdoc">' + esc(l.why) + '</span>' : '') + '</span><span class="rr">' + esc(l.repo || '') + '</span></div>';
  }
  function listRow(D, name, title, count, bar, note, body) {
    var key = D.date + '|' + name;
    return '<div class="rfold" data-k="rfold-' + name + '">' + foldBtn(key, 'foldbtn', '<span class="ft">' + title + ' <b>' + count + '</b></span><span class="fbar">' + bar + '</span><span class="fnote">' + note + '</span>') + (isOpen(key) ? '<div class="fbody">' + body() + '</div>' : '') + '</div>';
  }
  function share(n, of) { return '<i style="width:' + (of ? Math.max(1, Math.round(n / of * 100)) : 0) + '%"></i>'; }
  var UNDERWAY = 6;
  /* the ships under way: each one line, its course to the finish with the day's own stretch lit, its steps behind a click */
  function shipRowsHTML(D) {
    var groups = objs(D.groups).slice().sort(function (a, b) { return objs(b.steps).length - objs(a.steps).length; }), key = D.date + '|ships', left = groups.length - UNDERWAY;
    if (!groups.length) return '';
    return '<section class="sway" data-k="rsway"><div class="gh"><h2 class="lbl">Ships that moved <b>' + groups.length + '</b></h2><span class="why">the bright stretch is this day’s</span></div>' + (isOpen(key) ? groups : groups.slice(0, UNDERWAY)).map(function (g) {
      var st = objs(g.steps), done = num(g.done), of = num(g.of), ok = done !== null && of > 0, k = D.date + '|ship|' + g.id;
      var day = ok ? Math.min(done, st.filter(function (x) { return x.step; }).length) : 0, words = '<b>+' + st.length + '</b> · ' + (g.finished ? '<span class="t-ok">finished</span>' : ok ? done + ' of ' + of : 'progress ' + NOTYET);
      return '<div class="rgroup swrow" data-k="rg-' + esc(g.id) + '" data-hue="' + hueOf(g.id) + '" data-find><div class="rh">' + dayShip(g) +
        foldBtn(k, 'swb', '<span class="swt">' + (ok ? '<i class="was" style="width:' + ((done - day) / of * 100).toFixed(1) + '%"></i><i class="dn" style="width:' + (day / of * 100).toFixed(1) + '%"></i>' : '') + '</span><span class="cnt">' + words + '</span>') + '</div>' +
        (isOpen(k) ? st.map(function (x) {
          var prs = objs(x.prs).map(function (p) { return outLink(p.url, esc(p.what)) || '<span>' + esc(p.what) + '</span>'; }).join(' ');
          return '<div class="rline step"><span class="tm">' + esc(x.t) + '</span><span>' + (x.step ? '<b class="ref">' + esc(x.step) + '</b> ' : '') + val(x.title) + '</span><span class="rr">' + prs + '</span></div>';
        }).join('') : '') + '</div>';
    }).join('') + (left > 0 ? foldBtn(key, 'lnk more', isOpen(key) ? 'Show fewer' : '+' + plural(left, 'more ship')) : '') + '</section>';
  }
  function looseLandedHTML(D, snames) {   // a kept copy from before the ship join (no `groups`): the landings by ship and loose
    var byShip = Object.create(null), shipOrd = [];
    (D.landed || []).forEach(function (l) { var k = l.ship || 'loose'; if (!byShip[k]) { byShip[k] = []; if (k !== 'loose') shipOrd.push(k); } byShip[k].push(l); });
    if (byShip.loose) shipOrd.push('loose');
    return shipOrd.map(function (s) {
      return '<div class="rgroup" data-find><div class="rh">' + (s === 'loose' ? '<span class="ship loose">loose</span>' : rshipLink(s, snames[s] || byShip[s][0].ship_name)) + '<span class="cnt">' + byShip[s].length + '</span></div>' + byShip[s].map(function (l) {
        return landRow(l, s === 'loose' ? '' : (snames[s] || s) + ' ');
      }).join('') + '</div>';
    }).join('');
  }
  function finishedRow(f) { return '<div class="rline" data-find><span class="tm">' + esc(f.step) + '</span><span>' + rshipLink(f.ship_id || f.ship, f.ship) + (f.title ? ' · ' + esc(f.title) : '') + '</span><span class="rr">' + esc(f.t || 'step') + '</span></div>'; }
  function decidedHTML(R) {
    if (R.D.answers_unread) return '<p class="dim small">The decisions did not read: no count, never zero.</p>';
    var evRow = function (e) { return '<div class="rline ev"><span class="tm">' + esc(e.t) + '</span><span><b>D' + esc(String(e.d).replace(/^D/i, '')) + '</b> ' + (outLink(e.url, esc(e.q)) || esc(e.q)) + ' <span class="pk">→ ' + esc(e.pick) + (e.text && e.text !== e.pick ? ': ' + esc(e.text) : '') + '</span><span class="rdoc">' + esc(e.doc) + '</span></span><span class="rr">' + (e.who === 'you' ? '' : modeWord(e.who)) + '</span></div>'; };
    return '<div class="rsub">By you · ' + R.by.you.length + '</div>' + (R.by.you.length ? R.by.you.map(evRow).join('') : '<p class="dim small">You answered nothing this day.</p>') +
      '<div class="rsub">By the modes · ' + R.took + '</div>' + (R.took ? ['auto', 'dnd', 'yolo'].map(function (m) {
        var ev = R.by[m]; if (!ev.length) return '';
        return '<div class="rline mode"><span class="tm">' + modeWord(m) + '</span><span>' + plural(ev.length, 'pick') + ' taken by ' + m + ' <button type="button" class="lnk" data-act="listmode" data-mode2="' + m + '">' + (V.list === m ? 'hide' : 'list them') + '</button></span><span class="rr">' + TAKES[m].join(', ') + '</span></div>' + (V.list === m ? ev.map(evRow).join('') : '');
      }).join('') : '<p class="dim small">No mode picks recorded this day.</p>');
  }
  function spendHTML(D, R, snames) {
    var map = D.spend || {};
    return '<p class="dim small">' + (R.sp.pending ? 'Counted once every Mac has collected the day.' : R.sp.read ? 'This Mac’s sessions by ship, else repo; the rest in one line.' : D.spend_source === 'usage' ? 'By ship, else repo; every session, this Mac’s and the hosts that push here.' : 'By ship; adds up to the day.') + '</p><table class="spendt">' +
      Object.keys(map).sort(function (a, b) { return (+map[b] || 0) - (+map[a] || 0); }).map(function (k) {
        return '<tr><td>' + (k === 'loose' ? '<span class="ship loose">loose runs</span>' : k === 'confidential' ? '<span class="ship loose">confidential scopes</span>' : rshipLink(k, snames[k])) + '</td><td class="r"><span class="bar" data-hue="' + hueOf(k === 'loose' ? '' : k) + '" style="width:' + (R.spend > 0 ? Math.round((+map[k] || 0) / R.spend * 140) : 0) + 'px"></span>' + money(map[k]) + '</td></tr>';
      }).join('') + (R.sp.read && R.sp.n > R.sp.own ? '<tr><td><span class="ship loose">other machines and vendors</span></td><td class="r">' + money(R.sp.n - R.sp.own) + '</td></tr>' : '') + '<tr class="tot"><td>the day</td><td class="r">' + (R.sp.pending ? '—' : money(R.spend)) + '</td></tr></table>';
  }
  function listsHTML(D, R, snames) {
    var landed = D.landed || [], finished = D.finished || [], all = R.took + R.by.you.length, joined = Array.isArray(D.groups);
    var stk = function (n, c) { return n ? '<i class="' + c + '" style="flex:' + n + '"></i>' : ''; }, rows = function (list) { return function () { return list.map(function (l) { return landRow(l, '', true); }).join(''); }; };
    var h = joined ? shipRowsHTML(D) : '';
    h += '<section class="lists" data-k="rlists"><div class="gh"><h2 class="lbl">All the rest</h2>' + (V.print ? '' : '<span class="why">a line opens its list</span>') + '</div>';
    if (joined) [['orphans', 'Other landings'], ['fixes', 'Bug fixes'], ['upkeep', 'Upkeep']].forEach(function (f) {
      var list = objs(D[f[0]]);
      if (list.length) h += listRow(D, f[0], f[1], list.length, share(list.length, landed.length), Math.round(list.length / Math.max(1, landed.length) * 100) + '% of landings', rows(list));
    });
    else if (landed.length) h += listRow(D, 'landed', 'Landed', landed.length, share(1, 1), 'by ship', function () { return looseLandedHTML(D, snames); });
    var sent = objs(D.sent), others = num(D.others);
    if (sent.length) h += listRow(D, 'sent', 'Sent, not merged yet', sent.length, '', 'opened this day, still waiting', function () { return sent.map(function (l) { return landRow(l, '', true); }).join(''); });
    else if (D.sent_unread) h += '<p class="dim small" data-k="rsent">What was sent and still waits did not read.</p>';
    if (!landed.length) h += '<p class="dim small rnone" data-k="rnone">' + (D.prs_unread ? 'The landings did not read: no count, never zero.' : 'Nothing landed in this window.') + '</p>';
    if (others > 0) h += '<p class="dim small" data-k="rothers">' + plural(others, 'merge') + ' by other people in the same repos ' + (others === 1 ? 'is' : 'are') + ' left out.</p>';
    if (finished.length) h += listRow(D, 'finished', 'Steps done', (D.docs_unread ? '≥' : '') + finished.length, '', D.docs_unread ? 'the docs did not read' : plural(D.ships_done || 0, 'ship') + ' finished', function () { return finished.map(finishedRow).join(''); });
    h += listRow(D, 'decided', 'Decided', D.answers_unread ? '—' : all, '<span class="stack">' + stk(R.by.you.length, 'who-you') + stk(R.by.auto.length, 'who-auto') + stk(R.by.dnd.length, 'who-dnd') + stk(R.by.yolo.length, 'who-yolo') + '</span>',
      D.answers_unread ? 'unread' : ['you ' + R.by.you.length].concat(['auto', 'dnd', 'yolo'].filter(function (m) { return R.by[m].length; }).map(function (m) { return modeWord(m) + ' ' + R.by[m].length; })).join(' · '), function () { return decidedHTML(R); });
    return h + listRow(D, 'spend', 'Spend', R.sp.pending ? '—' : money(R.spend), '', R.sp.pending ? 'counted once collected' : 'by ship, else repo', function () { return spendHTML(D, R, snames); }) + '</section>';
  }
  /* a scope's report alone (scope_reports' left_out): how many of its checkouts no reader takes, by number, never whose the other is */
  function leftOutHTML() {
    var n = num((obj(S.reports) ? S.reports : {}).left_out);
    return n > 0 ? '<p class="dim small" data-k="rleft">' + plural(n, 'checkout') + ' of this scope ' + (n === 1 ? 'is' : 'are') + ' not in this report: another scope uses the same folder name.</p>' : '';
  }
  function reportsHTML() {
    V.found = !!V.find.trim();
    if (daySeg()) return dayReportHTML();
    var ds = daysList();
    if (!ds.length) return (dayReport().state === 'off' ? '' : reportsBar()) + grp('done', 'Done today', 'every card that ended since the morning', col('Done today'), '', 'Nothing ended yet today.');
    var R = dayData(V.day), D = R.D, wins = winsOf(D), repos = {}, n = (D.landed || []).length;
    if (!V.print) figAsk(D);
    objs(D.landed).forEach(function (l) { repos[str(l.repo)] = 1; });
    var rest = wins.rest.filter(function (a) { return a.repo && repos[a.repo]; }), also = wins.rest.filter(function (a) { return rest.indexOf(a) < 0; });
    return (V.print ? '' : reportsBar() + weekHTML(ds, D)) + winsHTML(D, wins.top) + looksHTML(D, also) + briefBy(D) +
      (n <= 2 && !D.prs_unread ? '<div class="quietday" data-k="quietday">' + art('quietNight', 64) + '<div><b>A quiet day, on purpose or not.</b> ' + (n ? (n === 1 ? 'One change' : 'Two changes') + ' landed.' : D.today ? 'Nothing has landed so far.' : 'Nothing landed.') + '</div></div>' : '') +
      seaHTML(D, R) + leftOutHTML() + projectsHTML(D, rest) + finishedShipsHTML(D) + resourcesHTML(D) + listsHTML(D, R, D.ship_names || {});
  }

  /* ── the day on paper. Beside this board `window.print()` prints it: beforeprint draws the day for paper (V.print: no
     strip, no week, folds as their one line, light) and afterprint puts the page back. Inside another page's frame that
     call prints nothing of use: a sandboxed frame may not print, and spacesheep answers it with a PDF its server makes from
     the space's bare address, which opens on Decide and never on this day. So a framed board writes the day into a tab of
     its own, whole in itself, and that tab prints; where no tab may open, the same page is saved as a file. ── */
  function onDay() { return V.view === 'reports' && !daySeg() && daysList().length > 0; }
  function paperLinks(root) { [].forEach.call(root.querySelectorAll('a[href^="?"], a[href^="#"]'), function (a) { a.removeAttribute('href'); }); }   // the board's own pages have no address off this board
  function paperTitle() { var D = dayData(V.day).D; return 'Daily report ' + (D.date || ''); }
  function dayPage() {   // the whole document, as text: this page's own styles, the day's body, and one line that prints it
    var t = document.createElement('template'), old = V.print;
    V.print = true; try { t.innerHTML = head() + reportsHTML(); } finally { V.print = old; }
    paperLinks(t.content);
    var box = document.createElement('div'); box.appendChild(t.content);
    var css = $$('style').map(function (s) { return s.textContent; }).join('\n');
    return '<!doctype html><html lang="en" class="dayprint" data-theme="light"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>' + esc(paperTitle()) + '</title><style>' + css + '</style></head><body data-view="reports">' +
      '<p class="paperbar no-print"><button type="button" class="btn primary" onclick="print()">Print or save as PDF</button></p><main class="main" id="main" data-view="reports">' + box.innerHTML + '</main>' +
      '<scr' + 'ipt>addEventListener("load",function(){Promise.race([Promise.all([].map.call(document.images,function(i){return i.decode?i.decode().catch(function(){}):0})),new Promise(function(k){setTimeout(k,4000)})]).then(function(){setTimeout(function(){print()},80)})})</scr' + 'ipt></bo' + 'dy></html>';
  }
  function dayPdf() {
    if (!onDay()) return;
    var w = null, late = figWait(4000);
    if (window.parent === window) { if (late) late.then(function () { window.print(); }); else window.print(); return; }
    try { w = window.open('', '_blank'); } catch (e) { w = null; }   // at once, on the press itself: after a wait a browser would block it
    if (late) late.then(function () { dayWrite(w); }); else dayWrite(w);
  }
  function dayWrite(w) {
    var page = dayPage();
    if (w) try { w.document.open(); w.document.write(page); w.document.close(); return; } catch (e) { try { w.close(); } catch (e2) { /* its own page now */ } }
    var a = document.createElement('a'), u = URL.createObjectURL(new Blob([page], { type: 'text/html' }));
    a.href = u; a.download = paperTitle().toLowerCase().replace(/[^a-z0-9]+/g, '-') + '.html'; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(u); }, 60000);
    toast('No tab could open here: the page to print was saved as a file');
  }
  function paperOn() {
    if (!onDay() || V.print) return;
    var r = document.documentElement;
    V.print = { theme: r.getAttribute('data-theme'), night: r.hasAttribute('data-night'), title: document.title };
    r.setAttribute('data-theme', 'light'); r.removeAttribute('data-night'); r.classList.add('dayprint'); document.title = paperTitle();
    render(); paperLinks($('#main'));
  }
  function paperOff() {
    var was = V.print, r = document.documentElement;
    if (!was) return;
    V.print = null; r.classList.remove('dayprint'); document.title = was.title;
    if (was.theme === null) r.removeAttribute('data-theme'); else r.setAttribute('data-theme', was.theme);
    if (was.night) r.setAttribute('data-night', '');
    render();
  }
  function engineHTML() {   // the Engine room's body (engine.js); without its files, the board's ops line and Intake cards as before
    if (EV()) return EV().html();
    var h = S.header || {};
    return (h.ops ? '<p class="ops' + (h.ops_stale ? ' t-wait' : '') + '" data-k="ops">' + esc(h.ops) + '</p>' : '') + grp('intake', 'Intake', 'the desk\'s open issues, by kind', col('Intake'), 'bad', 'Intake is empty.');
  }
  function mainHTML() {   // one body per view, the others drawn empty and hidden: a draft left in another view stays there,
    var v = V.view;       // hidden, and never under this one (a switch once kept the Decide feed under Fleet: S3's round-1 review)
    return head() + NAMES.map(function (n) {
      return n !== v ? '<div class="vbody" data-k="body-' + n + '" hidden></div>' : '<div class="vbody" data-k="body-' + n + '">' +
        (v === 'decide' ? decideHTML() : v === 'fleet' ? fleetHTML() : v === 'ships' ? shipsHTML() : v === 'ship' ? shipHTML() : v === 'skippers' ? skippersHTML() : v === 'reports' ? reportsHTML() : v === 'backlog' ? (BV() ? BV().html() : '<p>Backlog view unread.</p>') : engineHTML()) + '</div>';
    }).join('');
  }

  /* ── the reconcile: a region's new HTML patched into the old by key, never over a focus or a draft. A keyed node, or one
     holding the focus, is patched in place (its animations, its focus and its scroll go on); a node that left stays only
     while it holds a draft (round 2: the strip's waves restarted every poll, and a focused button lost its focus) ── */
  function frag(html) { var t = document.createElement('template'); t.innerHTML = html; return t.content; }
  function keyOf(n) { return n.nodeType === 1 ? n.getAttribute('data-k') : null; }
  // a field the owner types into or picks in; a focused link or button holds nothing (round 1: a focused "GitHub ↗"
  // kept a whole view, and a card twice when its key changed)
  var FIELDS = 'textarea, input, select, [contenteditable]';
  function isField(x) { return !!x && x.nodeType === 1 && x.matches(FIELDS) && !/^(button|submit|reset|image|hidden)$/.test(x.type || ''); }
  function changed(x) {   // a draft by the field's kind: the value, the tick, the choice, or what the page marked
    if (x.hasAttribute('data-draft')) return true;
    if (x.isContentEditable) return x.hasAttribute('data-orig') && x.textContent !== x.getAttribute('data-orig');
    if (x.tagName === 'SELECT') {   // an untouched select shows its first option, which no `selected` marks
      if (x.multiple) return [].some.call(x.options, function (o) { return o.selected !== o.defaultSelected; });
      var dflt = 0; [].some.call(x.options, function (o, i) { if (o.defaultSelected) { dflt = i; return true; } return false; });
      return x.options.length > 0 && x.selectedIndex !== dflt;
    }
    if (x.type === 'checkbox' || x.type === 'radio') return x.checked !== x.defaultChecked;
    if (x.type === 'range' || x.type === 'color') {   // their default value is a computed one: a fresh field of the same attributes says it
      var f = document.createElement('input'); ['type', 'min', 'max', 'step', 'value'].forEach(function (a) { if (x.hasAttribute(a)) f.setAttribute(a, x.getAttribute(a)); });
      return x.value !== f.value;
    }
    return x.value != null && x.defaultValue != null && x.value !== x.defaultValue;
  }
  function holds(n) {
    if (n.nodeType !== 1) return false;
    var a = document.activeElement;
    if (isField(a) && n.contains(a)) return true;
    var f = [].slice.call(n.querySelectorAll(FIELDS));
    if (n.matches(FIELDS)) f.push(n);
    // the hidden answer box (data-k="ans") mirrors helm-drafts, which already holds its answer: never a draft that keeps
    // a question in place (round 2: a pick that moved its doc to another group drew the doc twice, ids and all)
    return f.some(function (x) { return isField(x) && !/^(ans|w)$/.test(x.getAttribute('data-k') || '') && changed(x); });
  }
  function attrs(m, n) {
    [].slice.call(m.attributes).forEach(function (a) { if (!n.hasAttribute(a.name) && a.name !== 'value') m.removeAttribute(a.name); });
    [].slice.call(n.attributes).forEach(function (a) { if (a.name !== 'value' && m.getAttribute(a.name) !== a.value) m.setAttribute(a.name, a.value); });
  }
  // A keyed node drawn once in the old tree and once in the new one, under another parent, moves there (S11: a pick, a
  // mode or a poll moves a doc between Decide's groups; matched among its old siblings only, a doc holding a field's
  // draft stayed whole in its old group beside its new copy, every id twice)
  var MOVES = null;
  function uniqueKeys(root) {
    var n = {}; [].forEach.call(root.querySelectorAll('[data-k]'), function (x) { var k = x.getAttribute('data-k'); n[k] = n[k] ? 2 : 1; });
    return n;
  }
  function moves(el, f) {
    var a = uniqueKeys(el), b = uniqueKeys(f), m = {};
    [].forEach.call(el.querySelectorAll('[data-k]'), function (x) { var k = x.getAttribute('data-k'); if (a[k] === 1 && b[k] === 1) m[k] = x; });
    return m;
  }
  function adopt(k, cur) {   // never an ancestor of where it would go, and never the same node twice
    var m = MOVES && MOVES[k]; if (!m || m.contains(cur)) return null;
    delete MOVES[k]; return m;
  }
  function sync(cur, nxt) {
    var old = [].slice.call(cur.childNodes), keyed = {}, free = [], out = [];
    old.forEach(function (n) { var k = keyOf(n); if (k && !keyed[k]) keyed[k] = n; else free.push(n); });
    [].slice.call(nxt.childNodes).forEach(function (n) {
      var k = keyOf(n), m = null;
      if (k) {
        m = keyed[k] || null; delete keyed[k]; if (m && MOVES) delete MOVES[k]; else if (!m) m = adopt(k, cur);
        if (!m && MOVES && n.nodeType === 1 && [].some.call(n.querySelectorAll('[data-k]'), function (x) { return MOVES[x.getAttribute('data-k')]; })) m = n.cloneNode(false);   // a new parent for moved children
      }
      else for (var i = 0; i < free.length; i++) if (free[i] && free[i].nodeName === n.nodeName && !keyOf(free[i])) { m = free[i]; free[i] = null; break; }
      if (m && m.isEqualNode(n)) out.push(m);
      else if (m && m.nodeType === 1 && m.nodeName === n.nodeName && (k || m.contains(document.activeElement) || holds(m))) { attrs(m, n); sync(m, n); out.push(m); }
      else { if (m && k && holds(m)) out.push(m); out.push(n); }   // a keyed node that changed its tag keeps its draft beside the new one
    });
    // a node that holds the focus or a draft stays even when its card left the board
    // a node a deeper sync adopted is no longer cur's: never pulled back, never removed (round 1 of the S11 render pass's
    // review: the whole doc framed under its article, then stepped into a question, threw NotFoundError mid-render)
    var mine = function (n) { return n && n.parentNode === cur; };
    Object.keys(keyed).forEach(function (k) { if (mine(keyed[k]) && holds(keyed[k])) out.push(keyed[k]); });
    free.forEach(function (n) { if (mine(n) && holds(n)) out.push(n); });
    old.forEach(function (n) { if (out.indexOf(n) < 0 && mine(n)) cur.removeChild(n); });
    out.forEach(function (n, i) { var at = cur.childNodes[i]; if (at !== n) cur.insertBefore(n, at || null); });
  }
  function reconcile(el, html) {
    if (!el) return;
    var a = document.activeElement, sel = null;
    try { sel = a && a.setSelectionRange ? [a.selectionStart, a.selectionEnd] : null; } catch (e) { sel = null; }
    var f = frag(html); MOVES = moves(el, f);
    try { sync(el, f); } finally { MOVES = null; }
    if (a && a !== document.body && a !== document.activeElement && a.isConnected) {   // a move blurs: give it back
      a.focus({ preventScroll: true });
      if (sel) try { a.setSelectionRange(sel[0], sel[1]); } catch (e) { /* not a text field */ }
    }
  }
  B.reconcile = reconcile;

  /* ── the save strip: in the flow at the end of the column; sticky at the bottom only while something is unsaved.
     The draft store is this browser's (`helm-drafts`); Decide's picks fill it (S11), the board's writer drains it (S4). ── */
  // A Save keeps every answer's text: it records each doc's answers as saved ({at, sig, items}), as the prototype's
  // DC.save keeps what it saved and its sig, and the answers stay in `helm-drafts` until S4's writer confirms them in
  // their docs. A doc is unsaved while its answers' sig differs from the saved one: an edit, an added answer or a cleared
  // one after a Save (round 1: Save kept a time alone; round 2: a clear after a Save read as saved)
  // a refusal no Save can ever pass (helm_render's drainer words): its draft leaves, as a drained one's does. Never a
  // viewer's refusal: a config line (keel/owner-viewers) or the local road passes that, and the draft holds the owner's
  // only copy of the text (round 2's review, item 1). A malformed key is final: every road reads the key from the draft
  // itself, so a kept draft was resent and refused on every Save (D6's item 2)
  var FINAL_RE = /^(?:superseded|answered already|guarded: |unsupported action|invalid key|the branch is gone from origin|D\d+ is not in )/;   // the item form only: "<rel> is not in <worktree>" (a held worktree that lacks the doc yet) is no final refusal
  var DRAINED_STATES = { drained: 1, committed: 1, pushed: 1, pending: 1, 'not pushed': 1, delivered: 1 };
  var memReceipts = Object.create(null);
  function uuid() {
    return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function (c) {
      var r = Math.random() * 16 | 0, v = c === 'x' ? r : (r & 3 | 8);
      return v.toString(16);
    });
  }
  V.metrics = Object.create(null);
  function metricOf(doc, item) {
    if (!V.metrics) V.metrics = Object.create(null);
    var k = doc + '#' + item;
    return V.metrics[k] || (V.metrics[k] = { keys: 0, took_ms: 0, corrections: 0, t0: 0 });
  }
  function touchMetric(doc, item, isKey) {
    var m = metricOf(doc, item), now = Date.now();
    if (m.t0 && now - m.t0 < 30000) m.took_ms += Math.max(0, now - m.t0);
    m.t0 = now;
    if (isKey) m.keys++;
    return m;
  }
  // one id's pushed rung is never taken back by another host's committed, not pushed or retry for that same id: each host
  // pushes its whole set to one anchor, and the last writer would win; so every layer merges through this, the anchor
  // and the poll's included (the D6 round's review, round 2: a guard in takeReceipts alone met the anchor's own copy)
  function keepRung(o, k, v) {
    var x = o[k], xs = x && (x.state || x.status), vs = v && (v.state || v.status);
    // Server outcomes outrank client clocks; final results outrank preliminary failures, even on a timestamp tie.
    // Within the same stage keep the newest through storage, memory, the live anchor and the poll alike.
    if (x && v && x.id && x.id === v.id && /^(kick|settle|pin|unpin|cancel|limits|ceiling)$/.test(x.kind)) {
      var rank = function (r) {
        if (r.transport || /^(sent|not drained)$/.test(r.state || r.status)) return 0;
        // The fixed words also identify provisional receipts saved before the explicit marker was added.
        if (r.provisional || ((r.state || r.status) === 'failed' && /^its drain ended before the verb answered:/.test(r.why || ''))) return 1;
        return 2;
      }, xr = rank(x), vr = rank(v);
      if (vr > xr || (vr === xr && (ts(v.at) || 0) >= (ts(x.at) || 0))) o[k] = v;
      return;
    }
    // an idea's id settles once: filed outranks refused, and both any receipt of a send still on its way (idea-entry S18)
    if (x && v && x.kind === 'idea' && v.kind === 'idea') { if (IDEA.newer(v, x)) o[k] = v; return; }
    if (xs === 'pushed' && (vs === 'not pushed' || vs === 'committed' || vs === 'retry') && x.id && v && x.id === v.id) return;
    // nor a refusal of that same id another host made (its own clone diverged, or its drain failed) once one host took
    // it: the answer is in, and a re-minted Save would only be refused "answered already" (the landing review's round 2)
    if ((xs === 'pushed' || xs === 'committed' || xs === 'pending') && vs === 'refused' && x.id && v && x.id === v.id) return;
    // a page rung the lookout's pass already judged never goes back to `page` for the same Save (an older snapshot's
    // copy, read last), and the run host's `taken` beats another host's `held` of it; a newer Save's rung still wins
    // (issue [page-rung-outcome]; the review loop: the snapshot overrode the listener's refusal)
    if (x && v && x.kind === 'page' && v.kind === 'page' && x.id === v.id && (+v.at || 0) <= (+x.at || 0)
        && ((vs === 'page' && (xs === 'taken' || xs === 'refused' || xs === 'held')) || (xs === 'taken' && vs === 'held'))) return;
    o[k] = v;
  }
  function receipts() {
    var o = {};
    try { o = JSON.parse(localStorage.getItem('helm-receipts') || '{}') || {}; } catch (e) { o = {}; }
    if (memReceipts) Object.keys(memReceipts).forEach(function (k) { keepRung(o, k, memReceipts[k]); });
    var el = document.getElementById('helm-receipt'), attr = el && typeof el.getAttribute === 'function' ? el.getAttribute('data-receipt') : '';
    if (attr && attr.charAt(0) === '{') { try { var a = JSON.parse(attr); if (a && typeof a === 'object') Object.keys(a).forEach(function (k) { keepRung(o, k, a[k]); }); } catch (e) {} }
    if (S && S.receipts && typeof S.receipts === 'object') Object.keys(S.receipts).forEach(function (k) { keepRung(o, k, S.receipts[k]); });
    return o;
  }
  var RECEIPT_DAYS = 7;   // the drainer's (helm_render.RECEIPT_DAYS): older rungs go, bar one a held draft's id names
  function putReceipts(o) {
    // nothing else ever deletes a rung, and helm-receipts shares the quota helm-drafts needs (the fix round's review, item 4)
    var cut = Date.now() / 1000 - RECEIPT_DAYS * 86400, held = {}, d = drafts();
    Object.keys(d).forEach(function (k) { Object.keys(d[k] || {}).forEach(function (it) { var x = d[k][it]; if (x && x.id) held[x.id] = 1; (x && x.outbox || []).forEach(function (row) { held[row.id] = 1; }); }); });
    Object.keys(o || {}).forEach(function (k) {
      var x = o[k], at = x && (ts(x.at) ? ts(x.at) / 1000 : +x.at || 0);
      if (!held[k] && !(x && x.id && held[x.id]) && (!x || typeof x !== 'object' || (at && at < cut))) delete o[k];
    });
    DM = GM = null;
    if (!memReceipts) memReceipts = Object.create(null);
    Object.keys(memReceipts).forEach(function (k) { delete memReceipts[k]; });
    Object.keys(o || {}).forEach(function (k) { memReceipts[k] = o[k]; });
    try { localStorage.setItem('helm-receipts', JSON.stringify(o || {})); } catch (e) { /* private window */ }
  }
  function formatReceipt(r) {   // the ladder: sent · drained · committed · pushed, or not pushed / pending / refused, with why
    if (!r || !(r.state || r.status)) return null;
    var st = String(r.state || r.status), why = r.why || r.detail || '', now = Date.now() / 1000, at = ts(r.at) ? ts(r.at) / 1000 : (+r.at || 0);
    var sha = r.sha ? ' · ' + String(r.sha).slice(0, 7) : '', tail = why ? ' — ' + why : '';
    if (st === 'not drained' || (st === 'sent' && at && now - at >= 600))   // the room's poll is 5 min; past 10, name the local road
      return { state: 'not drained', tone: 'wait', label: 'not drained — ' + (st === 'not drained' && why ? why : 'open the board locally (helm board --open) or run helm act --drain') };
    var w = { sent: ['run', 'sent to the drainer'], drained: ['run', 'drained'], committed: ['run', 'committed' + sha], pushed: ['ok', 'pushed to the doc\'s branch' + sha + tail],
      pending: ['wait', 'pending — ' + (why || 'a session holds the worktree and takes it at its next start')], delivered: ['ok', 'delivered (a pointer, not proof it was taken)'],
      opened: ['ok', 'opened in a new VS Code window'], page: ['ok', 'answered on its page'],
      'not pushed': ['wait', 'committed' + sha + ', not pushed' + tail], refused: ['bad', 'refused' + tail],
      retry: ['wait', 'not pushed yet' + tail + ' — tried again next pass'] }[st];
    return w ? { state: st, tone: w[0], label: w[1] } : { state: st, tone: 'park', label: st };
  }
  var TOOK_STATES = { pushed: 1, committed: 1, 'not pushed': 1, pending: 1 };
  var RANK = { refused: 6, 'not pushed': 5, retry: 5, pending: 4, delivered: 3, pushed: 2, committed: 2, drained: 1, sent: 0 };
  function docReceipt(docKey) {   // the doc line's rung: its newest receipt, and of one drain's the worst (a refusal shows)
    // a superseded answer's refusal is no failure of the drain that took the newer one: it never wins the tie (S4's narrow
    // round); nor does "answered already" for an item a rung beside it took, which a second host writes for that same
    // superseded id (round 2's review, item 6). One for another item is that drain's real refusal and still wins (D6's
    // item 3), as does one whose answer is newer than the one taken (`env_at`, the envelope's own time: the owner's
    // latest word lost; the D6 round's review), and one alone at its time shows
    var rs = receipts(), best = null, took = Object.create(null);
    Object.keys(rs).forEach(function (k) {
      var x = rs[k]; if (!x || typeof x !== 'object' || !x.key || !TOOK_STATES[x.state || x.status]) return;
      var tk = x.key + '@' + (+x.at || 0), ea = +x.env_at || 0;
      took[tk] = Math.max(took[tk] || 0, ea);   // the newest answer a rung at that time took; '?' when one has no env_at
      if (!ea) took[tk + '?'] = 1;
    });
    var rank = function (x) {
      var why = String(x.why || ''), tk = x.key + '@' + (+x.at || 0), ea = +x.env_at || 0;
      if (/^superseded/.test(why)) return -1;
      if (/^answered already/.test(why) && tk in took && !(ea && !took[tk + '?'] && ea > took[tk])) return -1;
      return RANK[x.state || x.status] || 0;
    };
    Object.keys(rs).forEach(function (k) {
      var x = rs[k]; if (!x || typeof x !== 'object' || x.kind === 'open' || x.kind === 'page') return;   // a VS Code open is no answer's rung (S6's landing review), nor a page's Save
      if (k === docKey || x.doc === docKey || String(x.key || '').split('#')[0] === docKey) {
        if (!best || (+x.at || 0) > (+best.at || 0) || ((+x.at || 0) === (+best.at || 0) && rank(x) > rank(best))) best = x;
      }
    });
    return formatReceipt(best);
  }
  function receiptHTML(docKey) {
    var r = docReceipt(docKey);
    return r ? '<span class="st ' + r.tone + ' rcpt" data-k="rcpt-' + esc(docKey) + '">' + esc(r.label) + '</span>' : '';
  }
  function quoteWords(t) {   // a dropped row's words, on one line, for the toast that is their last copy
    var s = String(t || '').replace(/\s+/g, ' ').trim();
    return '"' + (s.length > 200 ? s.slice(0, 199) + '…' : s) + '"';
  }
  function feedbackReceipts(x, rs) {
    // a row no Save can ever pass (FINAL_RE, an answer's rule: a branch gone, guarded, a bad key; never a viewer's) leaves
    // the outbox as a taken one does, and its words leave the box with the submitted text once the outbox is empty, named
    // in the toast (D1-A, the landing's fix round: kept, it was resent by every Save and the box never cleared)
    var took = false, back = false, gone = [];
    x.outbox = x.outbox.filter(function (row) {
      var r = rs[row.id], st = r && (r.state || r.status), why = String((r && r.why) || '');
      if (DRAINED_STATES[st]) { took = true; return false; }
      if (st === 'refused' && !r.transport && FINAL_RE.test(why)) {
        took = true;
        if (!/^superseded/.test(why)) gone.push(quoteWords(row.text) + ': ' + why);
        return false;
      }
      if (st === 'refused') { if (!r.transport) { var old = row.id; row.id = uuid(); if (x.id === old) x.id = row.id; } back = true; }
      return true;
    });
    if (took && !x.outbox.length) {
      if (x.submitted && x.text.indexOf(x.submitted) === 0) x.text = x.text.slice(x.submitted.length);
      x.submitted = ''; x.id = uuid();
      if (x.text.trim()) back = true;
    }
    return { took: took, back: back, gone: gone, empty: !x.outbox.length && !x.text.trim() };
  }
  function clearDrained(rmap) {   // by each answer's own envelope id (round 1's review): a drained answer leaves helm-drafts
    // and the saved mark (S3's landing review: both, so the save strip never reads it as cleared); a refused one stays, with a
    // new id and its Save back; one not drained yet, or edited since (a new id), is untouched
    var rs = rmap || receipts(), d = drafts(), sv = saved(), moved = false, gone = [];
    Object.keys(d).forEach(function (dk) {
      var items = d[dk] || {}, took = false, back = false;
      Object.keys(items).forEach(function (it) {
        var x = items[it], r = x && x.id ? rs[x.id] : null, st = r && (r.state || r.status);
        if (it === 'feedback' && x.outbox) {
          var fb = feedbackReceipts(x, rs);
          took = took || fb.took; back = back || fb.back;
          fb.gone.forEach(function (g) { gone.push({ fb: true, line: g }); });
          if (fb.empty) delete items[it];
          return;
        }
        // a superseded one leaves too: a newer answer to its item was taken, and its Save back would override that answer;
        // so does one no Save can ever pass (answered already, gone from the doc, guarded, a branch gone from origin, a bad key):
        // its card has left the queue, so nothing else would clear it and every Save would resend it (the fix round's
        // review, item 6); the refusal stays on the doc line and the toast names it
        var why = String((r && r.why) || '');
        if (st && (DRAINED_STATES[st] || (st === 'refused' && FINAL_RE.test(why)))) {
          delete items[it]; took = true;
          if (st === 'refused' && !/^superseded/.test(why)) gone.push({ line: it + ': ' + why });
        }
        else if (st === 'refused') {
          // A lost reply can follow a committed append. Reuse feedback's id on transport failures so
          // its retry finds Board-Event rather than appending the same words twice.
          if (it !== 'feedback' || !r.transport) x.id = uuid();
          back = true;
          // a letter takes the item's new hash (round 2's review: else refused for ever); an R never does: it names whatever
          // the poll recommends, so it keeps the hash it was taken on and voidRec drops it once the moved card shows, in this
          // same apply too (the S4 narrow round's item 1: re-stamped here, a later Save committed a recommendation unread)
          var cc = /^(?:changed|no item hash)/.test(String(r.why || '')) && x.text !== '= recommended' ? cardFor(dk, it) : null;
          if (cc && itemHash(cc)) x.hash = itemHash(cc);
        }
      });
      if (!took && !back) return;
      moved = true;
      if (!Object.keys(items).length) { delete d[dk]; delete sv[dk]; return; }
      if (back) delete sv[dk];   // unsaved again: the refused answers wait for the owner's next Save
      else if (sv[dk] && sv[dk].sig != null) {   // the rest stay saved as they were saved: an answer drafted or edited since
        // the Save keeps differing from the mark, so it stays unsaved and is sent by the next Save (round 2's review)
        var left = {}, li = {};
        Object.keys(items).forEach(function (it) { var t = (sv[dk].items || {})[it]; if (t != null) { left[it] = t; li[it] = { text: t }; } });
        if (Object.keys(left).length) sv[dk] = { at: sv[dk].at, sig: sig(li), items: left }; else delete sv[dk];
      }
    });
    if (moved) { put('drafts', JSON.stringify(d)); put('saved', JSON.stringify(sv)); }
    // every dropped feedback line is named, as the toast is its words' last copy (D1-A); answers keep their summary
    var fbs = gone.filter(function (g) { return g.fb; }), ans = gone.filter(function (g) { return !g.fb; }), msg = '';
    if (gone.length === 1) msg = 'Your ' + (fbs.length ? 'feedback' : 'answer') + ' was not taken — ' + gone[0].line;
    else if (gone.length && !fbs.length) msg = plural(ans.length, 'answer') + ' not taken — ' + ans[0].line + ' and more';
    else if (gone.length) msg = 'Feedback not taken — ' + fbs.map(function (g) { return g.line; }).join('; ') +
      (ans.length ? '; and ' + plural(ans.length, 'answer') + ' — ' + ans[0].line + (ans.length > 1 ? ' and more' : '') : '');
    if (msg) toast(msg + ': cleared');
    return moved;
  }
  function actReceiptText(v) {   // S5: a land's or a hold's answer, which no doc line draws (the landing's review)
    var st = String(v.state || v.status || ''), why = String(v.why || v.detail || '');
    if (st === 'landed') return 'Landed' + (why ? ': ' + why : '');
    if (st === 'held') return 'Held' + (why ? ': ' + why : '');
    if (st === 'refused') return ({ land: 'Land', hail: 'Hail' }[v.kind] || 'Hold') + ' refused' + (why ? ' — ' + why : '');
    if (st === 'unclear') return (v.kind === 'hold' ? 'Hold' : v.kind === 'hail' ? 'Hail' : 'Land') + ' not confirmed' + (why ? ' — ' + why : '');
    if (st === 'not drained' && why) return ({ land: 'Land not run', hold: 'Hold not run', hail: 'Hail not sent' }[v.kind] || 'Not taken') + ' yet — ' + why;   // a torn board file stopped it (idea-start S3)
    return '';
  }
  B.actReceiptText = actReceiptText;
  function cardReceipt(key) {   // the newest answer to a land or a hold of this card, for its verbs row
    var rs = receipts(), best = null;
    Object.keys(rs).forEach(function (k) {
      var v = rs[k];
      if (v && (v.kind === 'land' || v.kind === 'hold') && v.key === key && actReceiptText(v) && (!best || (+v.at || 0) >= (+best.at || 0))) best = v;
    });
    return best;
  }
  B.cardReceipt = cardReceipt;
  function takeReceipts(map) {
    if (!map || typeof map !== 'object') return;
    var rs = receipts(), said = []; told = 0;
    Object.keys(map).forEach(function (k) {
      var v = map[k]; if (!v || typeof v !== 'object') return;
      var was = rs[k], st = String(v.state || v.status || '');
      // the last kinds have no row that shows a receipt: a stop is said here or nowhere
      if ((v.kind === 'land' || v.kind === 'hold' || (v.kind === 'hail' && /^(unclear|refused)$/.test(st)) || (st === 'not drained' && /^(hail|snooze|done|bringback|unsnooze|open)$/.test(v.kind))) && actReceiptText(v) && !(was && String(was.state || was.status || '') === st)) said.push(actReceiptText(v));
      keepRung(rs, k, v);   // each receipt under its own id: a doc's never stands for its items' (round 1's review)
    });
    if (said.length) toast(said[0] + (said.length > 1 ? ' (and ' + (said.length - 1) + ' more)' : ''));
    putReceipts(rs);
    clearDrained(rs);
    render();
  }
  if (document.addEventListener) document.addEventListener('ss:live', function () {
    var el = document.getElementById('helm-receipt'), attr = el && typeof el.getAttribute === 'function' ? el.getAttribute('data-receipt') : '';
    if (attr && attr.charAt(0) === '{') { try { takeReceipts(JSON.parse(attr)); } catch (e) {} }
  });
  B.receipts = receipts;
  B.docReceipt = docReceipt;
  B.takeReceipts = takeReceipts;
  B.drainDoc = function (doc, extra) {   // the suites' hand: every answer of the doc drained as one pushed commit
    var at = Math.round(Date.now() / 1000), m = {}, its = drafts()[doc] || {};
    // with the draft's item hash, as the drainer's receipt carries the envelope's (issue [donemap-hash])
    Object.keys(its).forEach(function (it) { if (its[it].id) m[its[it].id] = Object.assign({ id: its[it].id, kind: its[it].kind || 'answer', doc: doc, key: doc + '#' + it, hash: its[it].hash || itemHash(cardFor(doc, it)) || '', state: 'pushed', at: at }, extra || {}); });
    m[doc] = Object.assign({ doc: doc, state: 'pushed', at: at }, extra || {});
    takeReceipts(m);
  };
  function tokenOf(html) { var m = /<meta name="helm-token" id="helm-token" content="([^"]+)"/.exec(html || ''); return m ? m[1] : ''; }
  function localToken() {
    var m = document.getElementById('helm-token') || (document.querySelector && document.querySelector('meta[name="helm-token"]'));
    return B.token || (m && typeof m.getAttribute === 'function' ? m.getAttribute('content') : '') || '';
  }
  function tokened(tok, post) {   // a server `helm open` replaced since this page loaded holds a new token: read it from this page's own address once
    return post(tok).then(function (res) {
      if (res && res.status === 403) return window.fetch(location.pathname || '/', { cache: 'no-store' }).then(function (r) { return r.text(); })
        .then(function (h) { var t = tokenOf(h); if (!t) return null; B.token = t; return post(t); });
      return res;
    });
  }
  function sendRecording(id, wav, at) {   // `at`: when it was said, which a start word in it counts from. The composer's sound, to this machine's own server alone (idea-entry S9): never the room
    var tell = function (r) { var o = {}; o[id] = Object.assign({ id: id, kind: 'idea', key: 'idea:' + id, at: Date.now() / 1000 }, r); takeReceipts(o); };
    var lost = function (why) { tell({ state: 'refused', transport: true, why: why }); };
    tell({ state: 'sent' });
    tokened(localToken(), function (t) {
      return window.fetch('/idea-audio', { method: 'POST', headers: { 'Content-Type': 'audio/wav', 'X-Helm-Token': t, 'X-Idea-Id': id, 'X-Idea-At': String(at) }, body: wav });
    }).then(function (res) {
      if (res && res.status === 404) { lost('this board\'s server is older than its page — run helm open again, then send it again from here'); return null; }
      if (!res || res.status === 403 || res.status >= 500) { lost('the local server refused it — send it again before you reload: this page holds the recording'); return null; }
      return res.json().then(function (j) {
        if (j && j.receipts) takeReceipts(j.receipts); else tell({ state: 'refused', why: j && j.error || 'the local server did not take the recording' });
      });
    }).catch(function () { lost('the local server did not answer — is helm open still serving?'); });
  }
  function sendActions(envs) {   // one Save is one POST (one drain: one commit per doc); the room takes them one event each
    if (!envs.length) return;
    var rs = receipts();
    envs.forEach(function (env) {
      var r = { id: env.id, kind: env.kind, key: env.key, doc: env.doc || String(env.key || '').split('#')[0], state: 'sent', at: env.at };
      // a resent idea keeps its first time in the envelope; its rung takes this press's, so it outranks the failure it retries
      // and to the fraction: rounded up, it would outrank an answer of the same second
      if (env.kind === 'idea') { r.at = Date.now() / 1000; keepRung(rs, env.id, r); } else rs[env.id] = r;
      if (env.doc) rs[env.doc] = r;
    });
    putReceipts(rs);
    var tok = localToken(), fn = (typeof fetch === 'function' && fetch) || (window && window.fetch);
    if (tok && fn) {
      var body = JSON.stringify({ actions: envs.map(function (e) { var o = Object.assign({}, e); delete o.doc; return o; }) });
      var post = function (t) { return fn('/action', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Helm-Token': t }, body: body }); };
      var refused = function (why) { var o = {}; envs.forEach(function (e) { o[e.id] = { id: e.id, kind: e.kind, key: e.key, doc: e.doc, state: 'refused', transport: true, why: why, at: Math.max(Date.now() / 1000, (+e.at || 0) + .01) }; }); takeReceipts(o); if (envs[0].kind !== 'idea') showText('Not sent: ' + why + '.'); };
      tokened(tok, post).then(function (res) {
        if (!res || !res.ok) { refused('the local server refused it — reload the page and ' + (envs[0].kind === 'idea' ? 'send it again' : 'save again')); return null; }
        return res.json();
      }).then(function (j) { if (j && j.receipts) takeReceipts(j.receipts); })
        .catch(function () { refused('the local server did not answer — is helm open still serving?'); });
      return;
    }
    // the room road (Records lists no tool yet: helm_render's probe note); its receipt comes back by live_push.
    // spacesheep's bridge loads after the page, once the frame's sign-in is done, so wait for it as keel's page does
    // (bridge(5000)); a Save it never carries gets a refused rung, which FINAL_RE does not count as final, so
    // clearDrained gives the answer a new id and its Save comes back (finish review, round 1)
    var lost = function (es, why) { var o = {}; es.forEach(function (e) { o[e.id] = { id: e.id, kind: e.kind, key: e.key, doc: e.doc, state: 'refused', transport: true, why: why, at: Math.max(Date.now() / 1000, (+e.at || 0) + .01) }; }); takeReceipts(o); if (es[0].kind !== 'idea') showText('Not sent: ' + why + '.'); };
    var again = envs[0].kind === 'idea' ? 'send it again' : 'save again', waited = 0;
    (function emit() {
      var ss = window && window.ss;
      if (!(ss && typeof ss.emit === 'function')) {
        if (waited >= B.bridgeWaitMs) { lost(envs, "spacesheep's page bridge did not load — " + again); return; }
        waited += 100; setTimeout(emit, 100); return;
      }
      envs.forEach(function (env) {
        var o = Object.assign({}, env); delete o.doc;
        try {
          var p = ss.emit('helm-action', o);
          if (p && typeof p.then === 'function') p.then(null, function () { lost([env], 'the board did not take it — ' + again); });
        } catch (e) { lost([env], 'the board did not take it — ' + again); }
      });
    })();
  }
  B.bridgeWaitMs = 5000;
  B.act = function (kind, key, extra) {
    extra = extra || {};
    var c = byKey()[key] || null, latRow = (S.later || []).filter(function (x) { return x && x.key === key; })[0], now = Math.round(Date.now() / 1000);
    var h0 = kind === 'snooze' || kind === 'done' || kind === 'bringback' ? ((c && c.hash) || (latRow && latRow.hash)) : itemHash(c);
    var env = { v: 1, id: extra.id || uuid(), kind: kind, key: key, hash: extra.hash || h0 || '', text: extra.text || '',
      keys: extra.keys || 0, took_ms: extra.took_ms || 0, corrections: extra.corrections || 0, at: extra.at || now };
    if (extra.until !== undefined) env.until = extra.until;
    if (extra.start) env.start = extra.start;
    if (extra.run || (c && (c.run || c.session))) env.run = extra.run || c.run || c.session;
    // the session id too, beside the run: hail takes either, and a stall's run name alone may not reach a session (the fix round's review, item 8)
    if (extra.session || (c && c.session)) env.session = extra.session || c.session;
    if (extra.title || (c && c.title)) env.title = extra.title || c.title;
    // S5: what the drain hands on; the signature covers only GitHub's own facts. A land takes the card as its sheet showed
    // it (extra.card): a poll during the touch may renumber or drop the key, which must not change or empty the envelope
    var lc = extra.card || c;
    if ((kind === 'land' || kind === 'hold') && lc) {
      env.repo = lc.repo; env.slug = lc.slug; env.branch = lc.branch; env.pr = +lc.pr; env.head = lc.head;
      if (extra.assertion) env.assertion = extra.assertion;
    }
    if (kind === 'snooze' || kind === 'done') {
      S.later = (S.later || []).filter(function (x) { return x.key !== key; }).concat([{ key: key, hash: env.hash, kind: kind, until: env.until || null, title: env.title || key, repo: (c && c.repo) || undefined, at: now }]);
    } else if (kind === 'bringback') {
      S.later = (S.later || []).filter(function (x) { return x.key !== key; });
    }
    sendActions([Object.assign({}, env, extra.doc ? { doc: extra.doc } : {})]);
    render();
    return env;
  };
  function drafts() { try { return JSON.parse(get('drafts', '{}')) || {}; } catch (e) { return {}; } }
  function saved() { try { return JSON.parse(get('saved', '{}')) || {}; } catch (e) { return {}; } }
  function savedAt(sv, k) { var x = sv[k]; return x == null ? 0 : typeof x === 'number' ? x : +x.at || 0; }
  function sig(items) { return JSON.stringify(Object.keys(items || {}).sort().map(function (it) { return [it, items[it].text]; })); }
  function unsaved(d, sv) {   // {doc: [items]}: a doc whose answers are not the ones saved; an older mark without a sig judged by time
    var o = {}, K = byKey();
    Object.keys(d).concat(Object.keys(sv).filter(function (k) { return !d[k] && sv[k] && sv[k].sig; })).forEach(function (k) {
      var x = sv[k], mine = sendable(K, k, d[k]), its = Object.keys(mine), was = {};
      Object.keys((x && x.items) || {}).forEach(function (it) { was[it] = { text: x.items[it] }; });
      var left = sendable(K, k, was), same = Object.keys(left).length < Object.keys(was).length && sig(left) === sig(mine);   // saved before its item locked
      // an answer with no envelope id was saved before S4 (S11's Save kept it in this browser alone): it was never sent, so it
      // reads unsaved until a Save mints its id and sends it (the S4 narrow round's item 3)
      var unsent = its.filter(function (it) { return d[k][it] && !d[k][it].id; });
      if (x && x.sig != null) { if (x.sig !== sig(mine) && !same) o[k] = its.length ? its : Object.keys(left); else if (unsent.length) o[k] = unsent; }
      else { var at = savedAt(sv, k); its = its.filter(function (it) { return (+d[k][it].at || 0) > at || !d[k][it].id; }); if (its.length) o[k] = its; }
    });
    return o;
  }
  function cardFor(doc, item) {
    // the item's own card first: a relayed ask Skippers draws may sit on a doc Decide holds without it (S6's landing review)
    var own = byKey()[doc + '#' + item]; if (own) return own;
    var g = findDoc(doc);
    return g ? allDocCards(g).filter(function (c) { return itemOf(c) === item; })[0] : null;
  }
  B.draft = function (doc, item, text) {
    var d = drafts(), sv = saved(); d[doc] = d[doc] || {};
    var prev = d[doc][item], m = touchMetric(doc, item, false);
    var pickRe = /^(?:[A-Z]|= recommended)$/;
    // G6: a pick changed or cleared; words typed from a capital ('T', then 'Th') extend the first key, never correct it
    var nt = String(text == null ? '' : text);
    if (item !== 'feedback' && prev && pickRe.test(String(prev.text || '')) && prev.text !== nt && !(nt.length > prev.text.length && nt.indexOf(prev.text) === 0)) m.corrections = (prev.corrections || m.corrections || 0) + 1;
    if ((text == null || text === '') && !(item === 'feedback' && prev && prev.outbox && prev.outbox.length)) delete d[doc][item];
    else {
      var same = prev && prev.text === nt;
      d[doc][item] = { text: nt, at: Date.now(), id: (same && prev.id) || uuid(), keys: Math.max((prev && prev.keys) || 0, m.keys),
        took_ms: Math.max((prev && prev.took_ms) || 0, m.took_ms), corrections: Math.max((prev && prev.corrections) || 0, m.corrections) };
      if (item === 'feedback' && prev) { d[doc][item].submitted = prev.submitted || ''; d[doc][item].outbox = prev.outbox || []; }
      // '= recommended' names whatever the poll recommends: it keeps the item's hash it was taken on, and voidRec drops it
      // once the hash moves, so an edited recommendation is never drawn as picked unasked (the landing's review)
      // every answer keeps the hash of the item the owner read, which the drainer compares (round 1's review: "changed —
      // look again" for a letter too); voidRec reads it only for an R
      var c = cardFor(doc, item);
      if (itemHash(c)) d[doc][item].hash = itemHash(c);
      if (c && text === '= recommended' && S.as_of != null) d[doc][item].asof = S.as_of;   // the snapshot it was taken on: an older tab never voids it
    }
    if (!Object.keys(d[doc]).length) { delete d[doc]; if (sv[doc] != null && !(sv[doc].sig && sv[doc].sig !== sig({}))) { delete sv[doc]; put('saved', JSON.stringify(sv)); } }
    if (!put('drafts', JSON.stringify(d)) && !B.saidUnkept) { B.saidUnkept = true; toast('This browser refuses to keep picks: Copy answers before you leave the page'); showText('This browser refuses to keep picks.'); }
    savebar();
  };
  B.drafts = drafts;
  B.saved = saved;
  function stamp(t) { return (sameDay(t, Date.now()) ? '' : new Date(t).toLocaleDateString([], zopt({ day: 'numeric', month: 'short' })) + ' ') + hhmm(t); }
  function savebar() {
    var el = $('#savebar'), d = drafts(), sv = saved(), u = unsaved(d, sv), ids = Object.keys(u), n = ids.reduce(function (a, k) { return a + u[k].length; }, 0);
    var K = byKey(), mine = function (k) { return Object.keys(sendable(K, k, d[k])).length; };
    var stuck = unsent(K, d);
    var kept = Object.keys(d).filter(function (k) { return savedAt(sv, k) && mine(k); }), last = Math.max.apply(null, [0].concat(kept.map(function (k) { return savedAt(sv, k); })));
    if (!el) return;
    var canSave = V.view === 'decide' || V.view === 'skippers' || V.view === 'ship';
    if (!canSave || (!n && !kept.length && !stuck)) { el.className = 'savebar'; el.innerHTML = ''; return; }
    var allDocs = (queue().docs || []).concat(skipperDocs());
    var title = function (k) { var g = allDocs.filter(function (x) { return x.key === k; })[0]; return g ? g.title : k.split(':').pop(); };
    var held = kept.reduce(function (a, k) { return a + mine(k); }, 0);
    var rc = kept.map(receiptHTML).filter(Boolean)[0] || '';
    el.className = 'savebar on' + (n ? ' dirty' : '');
    var word = Object.keys(d).some(function (k) { return !!d[k].feedback; }) ? 'entry' : 'answer';
    var copyLabel = word === 'entry' ? 'Copy entries' : 'Copy answers';
    reconcile(el, n ? '<span class="sb-n">' + plural(n, word, word === 'entry' ? 'entries' : null) + '<span class="lg"> in ' + plural(ids.length, 'doc') + '</span> · not saved</span><span class="sb-r">' + esc(ids.slice(0, 2).map(title).join(' · ')) + (ids.length > 2 ? ' and ' + (ids.length - 2) + ' more' : '') + '</span>' +
      '<span class="sp"></span><span class="sb-acts"><button type="button" class="btn" data-act="copy">' + copyLabel + '</button><button type="button" class="btn primary" data-act="save">Save <span class="k">⌘↩</span></button></span>' :
      !kept.length ? '<span class="sb-n">' + plural(stuck, word, word === 'entry' ? 'entries' : null) + ' this board cannot send</span><span class="sb-r">Copy, then answer where the question says</span>' +
      '<span class="sp"></span><span class="sb-acts"><button type="button" class="btn" data-act="copy">' + copyLabel + '</button></span>' :
      '<span class="sb-n">' + (stuck ? plural(stuck, 'answer') + ' this board cannot send' : 'Nothing unsaved') + '</span><span class="sb-r">' + plural(held, word, word === 'entry' ? 'entries' : null) + ' saved at ' + stamp(last) + (rc ? ' · ' + rc : ' · on their way to their docs') + ' · Your saves, at the top of Decide, follows each</span>' +
      '<span class="sp"></span><span class="sb-acts"><button type="button" class="btn" data-act="copy">' + copyLabel + '</button></span>');
    lift();
  }
  function doSave(only) {
    var d = drafts(), sv = saved(), K = byKey(), ids = Object.keys(unsaved(d, sv)).filter(function (k) { return !only || k === only; }), at = Date.now();
    var stuck = unsent(K, d, only), cannot = stuck ? plural(stuck, 'answer') + ' this board cannot send: the question says where to answer' : '';
    if (!ids.length) { toast(cannot || 'Nothing unsaved'); return; }
    // what this page held of `saved` before the Save: an earlier failed write (unsave's void of an R) is this page's word,
    // which a failed Save must keep, never drop back to the store's older record (the fix round's review)
    var had = 'saved' in unkept, prev = unkept.saved;
    ids.forEach(function (k) {   // a doc whose every answer was cleared after its Save: saved as none
      var fb = (d[k] || {}).feedback;
      if (fb) {
        if (!fb.id) fb.id = uuid();
        fb.outbox = fb.outbox || [];
        var delta = fb.submitted && fb.text.indexOf(fb.submitted) === 0 ? fb.text.slice(fb.submitted.length) : fb.text;
        if (delta.trim()) fb.outbox.push({ id: fb.id, text: delta, at: Math.round(at / 1000) });
        fb.submitted = fb.text;
      }
      var items = {}, mine = sendable(K, k, d[k]); Object.keys(mine).forEach(function (it) { items[it] = mine[it].text; });
      if (Object.keys(items).length) sv[k] = { at: at, sig: sig(mine), items: items }; else delete sv[k];
    });
    // Retry any picks kept only in memory before marking them saved. A failed saved mark keeps its old value too:
    // neither a later poll nor the save strip may claim that answers held only by this page were saved.
    if (!put('drafts', JSON.stringify(d)) || !put('saved', JSON.stringify(sv))) {
      if (had) unkept.saved = prev; else delete unkept.saved;
      B.unkept = Object.keys(unkept).length > 0;
      toast('Save failed: Copy answers before you leave the page'); showText('Save failed: this browser would not keep them.'); return;
    }
    var rs = receipts(), envs = [], minted = false;
    ids.forEach(function (k) {
      var entries = sendable(K, k, d[k]);
      if (!Object.keys(entries).length) { if (rs[k] && rs[k].state === 'sent') delete rs[k]; return; }   // cleared: no rung
      Object.keys(entries).forEach(function (it) {
        var x = entries[it], c = cardFor(k, it);
        if (it === 'feedback') {
          x.outbox.forEach(function (row) { envs.push({ v: 1, id: row.id, kind: 'feedback', key: k, doc: k, hash: '', text: row.text, at: row.at }); });
          return;
        }
        // a draft from before S4: its id is kept, so its receipt clears it; one with no hash either (S11 stamped an R's
        // alone) goes with none, so the drainer refuses it "no item hash" rather than commit a letter picked on an item
        // edited since; that refusal re-stamps it from the card, and the owner's next Save sends it (the fix round, item 9)
        var legacy = !x.id && !x.hash;
        if (!x.id) { x.id = uuid(); minted = true; }
        var env = { v: 1, id: x.id, kind: x.text === '= recommended' ? 'take' : 'answer', key: k + '#' + it, doc: k,
          hash: legacy ? '' : x.hash || itemHash(c) || '', text: x.text, keys: x.keys || 0, took_ms: x.took_ms || 0,
          corrections: x.corrections || 0, at: Math.round(at / 1000) };
        if (c && ts(c.updated)) env.asked = Math.round(ts(c.updated) / 1000);   // G3: asked to answered (S7's digest)
        envs.push(env);
      });
    });
    if (minted) put('drafts', JSON.stringify(d));
    putReceipts(rs);
    sendActions(envs);
    var na = envs.filter(function (e) { return e.kind !== 'feedback'; }).length;
    toast(envs.length ? 'Sent ' + (na ? plural(na, 'answer') : 'your feedback') + ' in ' + plural(ids.length, 'doc') + ' to the board\'s writer · Your saves follows them' + (cannot ? ' · ' + cannot : '') : cannot || 'Saved: nothing left to send'); V.savesOpen = null; render();
    if (window.FX && FX.on) FX.on('save');
  }
  function copyLines() {
    var d = drafts(), lines = [];
    Object.keys(d).forEach(function (k) { Object.keys(d[k]).forEach(function (it) { lines.push(k + ' ' + it + ': ' + d[k][it].text); }); });
    return { lines: lines, word: Object.keys(d).some(function (k) { return !!d[k].feedback; }) ? 'entry' : 'answer' };
  }
  // The words on screen, whatever the frame allows (the owner, 2026-12-13: "I copied the answers to clipboard, and nothing
  // copied. Answers lost."): VS Code's browser frame refuses navigator.clipboard, and a toast is gone in 2.6 s, so a refused
  // copy, a failed Save or a browser that keeps no picks opens this panel. Only a copy (`grab`) takes the focus, to select the
  // text for the keyboard's copy: the others leave it where it was, or the board's keys would go to the panel's text
  function showText(why, grab) {
    try { panelText(why, grab); } catch (e) { /* the panel is a help on top of a Save's receipts: never its failure */ }
  }
  function panelText(why, grab) {
    var t = copyLines().lines.join('\n');
    if (!t || typeof document.createElement !== 'function' || !document.body) return;
    var p = document.getElementById('copy-panel');
    if (!p) {
      p = document.createElement('div'); p.id = 'copy-panel'; p.className = 'copy-panel'; p.setAttribute('role', 'dialog');
      p.innerHTML = '<div class="cp-why"></div><textarea readonly class="cp-t" title="Your answers as text"></textarea>' +
        '<div class="cp-acts"><button type="button" class="btn cp-x">Close</button></div>';
      document.body.appendChild(p);
      p.querySelector('.cp-x').addEventListener('click', function (e) { e.stopPropagation(); p.hidden = true; });
    }
    p.querySelector('.cp-why').textContent = (why ? why + ' ' : '') + 'Your answers — select all and copy (⌘C); ' +
      ('drafts' in unkept || 'saved' in unkept ? 'this browser does not keep them, so copy them before you leave the page.' : 'they are also kept in this browser\'s draft.');
    var ta = p.querySelector('.cp-t'); ta.value = t; p.hidden = false;
    if (grab) { try { ta.focus(); ta.select(); } catch (e) { /* a frame that refuses focus still shows the text */ } }
  }
  function doCopy() {
    var c = copyLines(), lines = c.lines, word = c.word;
    var text = lines.join('\n'), ok = function () { toast('Copied ' + plural(lines.length, word, word === 'entry' ? 'entries' : null)); }, bad = function () { toast('Copy failed: the browser refused the clipboard — the answers are in the panel below'); showText('The browser refused the clipboard.', true); };
    if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(ok, bad); else bad();
  }
  var tt = null, told = null;   // told: 0 while a pass of receipts is read, 1 once that pass has said something; else null
  function toast(m, course) {
    var t = $('#toast'); if (!t) return; if (told === 0) told = 1; t.textContent = m;
    if (course && /^https?:\/\//.test(course)) t.innerHTML += ' <a href="' + esc(course) + '" target="_blank" rel="noopener">Course ↗</a>';
    t.classList.add('on'); clearTimeout(tt); tt = setTimeout(function () { t.classList.remove('on'); t.textContent = m; }, 2600);
  }

  /* ── the keys sheet ── */
  function help() {
    var kk = function (a, b) { return '<div><span>' + a + '</span><span>' + b + '</span></div>'; }, k = function (x) { return '<span class="kc">' + x + '</span>'; };
    $('#sheet').innerHTML = '<button type="button" class="iconbtn x" data-act="close" title="Close  esc">✕</button><h2>Keys</h2><p class="dim">The same on the board and on the Course page. None fire while you type.</p><div class="keys">' +
      kk('The next row of options, then the next question', k('↓') + k('↑')) + kk('Across a row, your words last', k('←') + k('→')) + kk('Jump question to question', k('J') + k('K')) +
      kk('Choose the ringed option', k('⏎')) + kk('Confirm a one-way pick', k('⏎') + ' again') + kk('Take the recommended', k('R')) + kk('Pick directly', k('A') + '–' + k('F')) +
      kk('More: its section, then the whole doc', k('␣')) + kk('Less', k('⇧␣') + ' or ' + k('esc')) + kk('Save every picked doc', k('⌘') + k('⏎')) +
      kk('Find', k('/')) + kk('Go to a view', k('G') + ' then ' + k('D') + ' ' + k('F') + ' ' + k('S') + ' ' + k('K') + ' ' + k('R') + ' ' + k('L') + ' ' + k('E') + ' ' + k('B')) +
      kk('Reports: a day back or on', k('←') + k('→') + ' or ' + k('[') + k(']')) + kk('Snooze wake: tomorrow, week, change', k('S') + ' then ' + k('1') + ' ' + k('2') + ' ' + k('3')) +
      kk('Light, dark or night', k('T')) + kk('A new idea', k('I')) + kk('This sheet', k('?')) + kk('Close', k('esc')) + '</div>' +
      '<h3 class="sh3">What the colours say</h3><div class="legend2">' +
      '<span class="tier safe">' + buoy('safe') + 'safe</span><span>Reversible: yes — auto, dnd and yolo take it</span><span class="tier irreversible">' + buoy('irreversible') + 'irreversible</span><span>Reversible: no — dnd and yolo take it; your pick asks for its confirm</span>' +
      '<span class="tier held">' + buoy('held') + 'held · class</span><span>money, deletion, publish, a third party — only yolo takes it</span><span class="tier yours">' + buoy('yours') + 'yours · why</span><span>no pick, conditional or reopened — no mode takes it; unmarked (no Reversible line) — only yolo takes it</span>' +
      '<span class="st ok">landed</span><span>done, passing, live</span><span class="st run">running</span><span>running, claimed, in review</span>' +
      '<span class="st wait">waiting</span><span>queued, quiet, picked and not saved</span><span class="st bad">stuck</span><span>failed, blocked, late, an alarm</span><span class="st park">parked</span><span>parked, relayed, planned</span>' +
      '<span class="mono b">$0.07e</span><span>7 cents effective: the list price × the week\'s ratio' + ((S.header || {}).ratio ? ' (' + S.header.ratio + ')' : '') + '.</span>' +
      '<span class="t-flag fl">' + art('flag', 13) + 'flag</span><span>the recommended pick; your pick fills with the same blue</span></div>';
    openSheet();
  }
  // an open sheet takes the focus, so Return or Space never activates the option ringed behind it (the landing's review: the
  // ringed button kept the focus and took the key's default click); the sheet element itself, so Return still confirms yolo
  var preSheet = null;
  function focusSheet(el) {
    if (!el || !el.focus) return;
    if (!(el.contains && el.contains(document.activeElement))) preSheet = preSheet || document.activeElement;
    if (el.hasAttribute && !el.hasAttribute('tabindex')) el.setAttribute('tabindex', '-1');
    el.focus({ preventScroll: true });
  }
  function openSheet() { $('#sheet').classList.add('on'); $('#scrim').classList.add('on'); $('#sheet').scrollTop = 0; focusSheet($('#sheet')); }
  function openContents() { $('#csheet').classList.add('on'); $('#scrim').classList.add('on'); focusSheet($('#csheet')); }
  function closeSheets() {
    IDEA.close();
    var a = document.activeElement;
    if (a && a.blur && (($('#sheet') && $('#sheet').contains(a)) || ($('#csheet') && $('#csheet').contains(a)))) a.blur();
    $('#sheet').classList.remove('on'); $('#csheet').classList.remove('on'); $('#scrim').classList.remove('on');
    var p = preSheet; preSheet = null;
    if (p && p !== document.body && p.isConnected && p.focus) p.focus({ preventScroll: true });
  }

  function skipperOf(k) {
    return skippersList().filter(function (x) { return (x.id || x.scope || '') === k; })[0] ||
      skippersList().filter(function (x) { return (x.scope || '') === k; })[0] || null;
  }
  function hailSheet(scopeKey) {
    var sk = skipperOf(scopeKey);
    var c = !sk && byKey()[scopeKey] ? byKey()[scopeKey] : null;
    var who = sk ? sk.scope + '\'s skipper' : c ? (c.title || scopeKey) : scopeKey + '\'s skipper';
    $('#sheet').innerHTML = '<button type="button" class="iconbtn x" data-act="close" title="Close  esc">✕</button><h2>Hail ' + esc(who) + '</h2>' +
      '<p class="dim">A hail is a pointer of at most 400 characters; link a committed doc for anything longer. Delivered is not acted on: its update shows on Skippers when it is.</p>' +
      '<textarea id="hailtext" maxlength="400" class="hailta" placeholder="A short pointer (at most 400 characters)"></textarea>' +
      '<div class="acts"><button type="button" class="btn" data-act="close">Cancel</button><button type="button" class="btn primary" data-act="hail-send" data-scope="' + esc(scopeKey) + '">Send hail</button></div>';
    openSheet();
    var ta = $('#hailtext'); if (ta) ta.focus();
  }
  /* S5 (D3-A): a land is the owner's passkey over the PR's repo slug, branch, number and head as the card shows them,
     and the time; autofinish-run and `pr merge` each verify it against the pinned key and the PR as GitHub has it. The
     challenge is made as the sheet opens, so the touch's WebAuthn call runs inside the press itself. A page that cannot
     sign (VS Code's Simple Browser frames it, with no WebAuthn there) opens this board in the default browser instead */
  function b64u(buf) { var a = new Uint8Array(buf), s = ''; for (var i = 0; i < a.length; i++) s += String.fromCharCode(a[i]); return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); }
  function unb64u(t) { var s = atob(String(t).replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((String(t).length + 3) % 4)), a = new Uint8Array(s.length); for (var i = 0; i < s.length; i++) a[i] = s.charCodeAt(i); return a; }
  function canSign() { return !!(window.PublicKeyCredential && navigator.credentials && window.crypto && crypto.subtle && window.self === window.top && location.hostname === 'localhost'); }
  function boardKeys() { var m = document.getElementById('helm-board-keys'); return String((m && m.getAttribute && m.getAttribute('content')) || '').split(',').filter(function (x) { return /^[A-Za-z0-9_-]{8,}$/.test(x); }); }
  B.landYes = function (c, at, id) {   // its keys in sorted order: JSON.stringify then gives boardsign's canonical bytes
    return { at: at, branch: String(c.branch), head: String(c.head), id: id, kind: 'land', pr: +c.pr, repo: String(c.slug), v: 1 };
  };
  var landing = null;
  function landSheet(key) {
    var c = byKey()[key];
    if (!landable(c)) { toast('This card names no PR head to sign'); return; }
    var head = '<button type="button" class="iconbtn x" data-act="close" title="Close  esc">✕</button><h2>Land ' + esc(c.slug + '#' + c.pr) + '?</h2>';
    if (!canSign()) {
      $('#sheet').innerHTML = head + '<p class="dim">This page cannot ask for your passkey here (' + (window.self !== window.top ? 'it is framed, as VS Code\'s Simple Browser frames it' : location.hostname !== 'localhost' ? 'it is not opened as localhost' : 'no WebAuthn in this browser') +
        '). Open the board in your default browser, and press Land on this card there.</p><div class="acts"><button type="button" class="btn" data-act="close">Cancel</button><button type="button" class="btn primary" data-act="land-browser" data-card="' + esc(key) + '">Open in the default browser</button></div>';
      openSheet(); return;
    }
    if (!boardKeys().length) {
      var whyM = document.getElementById('helm-board-keys-why'), why = String((whyM && whyM.getAttribute && whyM.getAttribute('content')) || '');
      // boardsign's own reason: a key committed but this Mac's config not re-bootstrapped reads "differs", never "enrol again"
      var says = why && !/^no passkey is pinned/.test(why) ? 'No land verifies here: ' + esc(why) + '.' :
        'No passkey is pinned for this board. Enrol this browser at <a href="/enrol" target="_blank" rel="noopener">/enrol</a>, commit the line it shows in the overlay, and land again.';
      $('#sheet').innerHTML = head + '<p class="dim">' + says + '</p><div class="acts"><button type="button" class="btn" data-act="close">Close</button></div>';
      openSheet(); return;
    }
    var at = Math.round(Date.now() / 1000), id = uuid(), yes = B.landYes(c, at, id);
    landing = { key: key, at: at, id: id, chal: null, card: { repo: c.repo, slug: c.slug, branch: c.branch, pr: +c.pr, head: c.head } };
    crypto.subtle.digest('SHA-256', new TextEncoder().encode(JSON.stringify(yes))).then(function (h) { if (landing && landing.id === id) landing.chal = h; });
    $('#sheet').innerHTML = head + '<p>Your touch signs this pull request at exactly this head, for the next five minutes:</p>' +
      '<p class="mono">' + esc(c.slug) + '#' + esc(String(c.pr)) + ' @ ' + esc(String(c.head).slice(0, 12)) + '<br>' + esc(c.branch) + '</p>' +
      '<p class="dim">It merges exactly that head as it is; a held PR stays held. A head that moves, or a PR that must be rebased first, is refused: its card asks a new touch.</p>' +
      '<div class="acts"><button type="button" class="btn" data-act="close">Cancel</button><button type="button" class="btn primary" data-act="land-ok" data-card="' + esc(key) + '">Land with your passkey</button></div>';
    openSheet();
  }
  function landSign(key) {
    var l = landing;
    if (!l || l.key !== key || !l.chal) { toast('One moment: the land is still being prepared — press again'); return; }
    landing = null;
    navigator.credentials.get({ publicKey: { rpId: 'localhost', challenge: l.chal, userVerification: 'required', timeout: 120000,
      allowCredentials: boardKeys().map(function (x) { return { type: 'public-key', id: unb64u(x) }; }) } }).then(function (a) {
      closeSheets();
      B.act('land', key, { id: l.id, at: l.at, card: l.card, assertion: { id: a.id, authenticatorData: b64u(a.response.authenticatorData),
        clientDataJSON: b64u(a.response.clientDataJSON), signature: b64u(a.response.signature) } });
      toast('Land sent: it merges only once it verifies — its answer shows here');
    }, function (e) {
      closeSheets();
      toast('Not signed: ' + (e && e.name === 'NotAllowedError' ? 'the passkey was not given' : String((e && e.message) || e)));
    });
  }
  function openInBrowser(key) {
    closeSheets();
    var m = document.getElementById('helm-token'), tok = B.token || (m && m.getAttribute ? m.getAttribute('content') : '') || '';
    var fn = (typeof fetch === 'function' && fetch) || (window && window.fetch);
    if (!tok || !fn) { toast('The local board server is not serving this page'); return; }
    fn('/browser', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Helm-Token': tok },
      body: JSON.stringify({ path: String(location.pathname || '/overview/index.html').replace(/\/$/, '/index.html') + '?land=' + encodeURIComponent(key) }) })
      .then(function (r) { toast(r && r.ok ? 'Opened in your default browser: press Land there' : 'The default browser could not be opened'); },
            function () { toast('The local server did not answer'); });
  }
  function streamSheet(run) {
    var r = String(run || ''), sk = r.slice(0, 3) === 'sk:' ? skipperOf(r.slice(3)) : null;
    var at = ts(S.as_of), rows = sk ? (sk.updates || []) : [];
    $('#sheet').innerHTML = '<button type="button" class="iconbtn x" data-act="close" title="Close  esc">✕</button><h2>' + (sk ? esc(sk.scope) + '\'s skipper — its stream' : 'The stream') + '</h2>' +
      '<p class="dim">What the board sampled' + (at ? ' as of ' + hhmm(at) : '') + '. The live stream opens in the session\'s own terminal.</p>' +
      (rows.length ? '<ul class="upd big">' + rows.map(function (u) { return '<li><span class="tm">' + esc(u[0]) + '</span><span>' + esc(u[1]) + '</span></li>'; }).join('') + '</ul>' : '<p class="dim">No updates recorded yet.</p>') +
      '<div class="acts"><button type="button" class="btn" data-act="close">Close</button></div>';
    openSheet();
  }
  function vscodeRootSheet(key) {
    var cur = get('vscode-root', '');
    $('#sheet').innerHTML = '<button type="button" class="iconbtn x" data-act="close" title="Close  esc">✕</button><h2>Your local folder for VS Code</h2>' +
      '<p class="dim">Kept in this browser alone so no login path rides the board. Type your home folder on this Mac (for example <code>/Users/&lt;login&gt;</code>).</p>' +
      '<input id="vsroot" class="hailta" style="min-height:0;height:42px" value="' + esc(cur) + '" placeholder="/Users/<login>">' +
      '<div class="acts"><button type="button" class="btn" data-act="close">Cancel</button><button type="button" class="btn primary" data-act="vsroot-save" data-key="' + esc(key) + '">Save and open</button></div>';
    openSheet();
    var inp = $('#vsroot'); if (inp) inp.focus();
  }

  /* ── render: the first draw and every poll, region by region ── */
  function filter() {   // a doc shows while its title or any of its questions matches (the council's filter)
    var w = V.find.trim().toLowerCase();
    if (V.view === 'reports' && !!w !== !!V.found) { render(); return; }   // the first letter opens the day's folded lists, the last one gone folds them (reportsHTML sets V.found, render filters)
    // Fleet's run cards, Ships' cards, Skippers' cards, Reports' groups and a ship page's For you too
    $$('#main .doc:not(.batch), #main .one, #main .vbody .grp .card, #main .memo-row, #main .fc[data-find], #main .sl-card[data-find], #main .sec .card[data-find], #main .sk[data-find], #main .rgroup[data-find], #main .rline[data-find], #main .rship[data-find], #main .proj[data-find], #side .docs li, #csheet .docs li').forEach(function (el) {
      el.classList.toggle('hid', !!w && el.textContent.toLowerCase().indexOf(w) < 0);
    });
    if (!kdc) return;
    var r = $('#main .dq.focus'), i = r ? kdc.items().filter(function (x) { return x.getClientRects().length > 0; }).indexOf(r) : -1;
    if (r && i < 0) { r.classList.remove('focus'); $$('.kfocus', r).forEach(function (x) { x.classList.remove('kfocus'); }); kdc.K.kopt = null; kdc.cancel(); }
    kdc.K.i = i;
  }
  // why R no longer stands on a question keel made the owner's ('' where it does). A row whose tier did not read ('no tier')
  // is not keel's yours: the board could not tell, so the R waits for the next poll rather than going for good (the landing's
  // review, round 1). A conditional is the owner's to take as written (keel's R takes it): its '= recommended' stays while the
  // item is unchanged. An unmarked one (no Reversible line) is not: R refuses it, as keel's does; a row with no third field
  // (an older helmlib's) could not say, so the R waits, as on 'no tier'
  function recYours(c, t) {
    if (t.tier !== 'yours' || t.cls === 'no tier') return '';
    if (t.cls !== 'conditional') return t.cls || 'yours';
    return condUnmarked(c) && Array.isArray(c.tier) && c.tier[2] != null ? 'unmarked' : '';
  }
  function voidRec() {   // a '= recommended' kept from before a poll that made its question yours (reopened, unmarked,
    // no pick: keel's R refuses each) names a pick no mode may take: it goes, as keel's pending pick does, so it is
    // neither counted as picked nor saved nor copied (the Mac render round's review)
    var dr = drafts(), gone = [], seenD = Object.create(null);
    docs().concat(skipperDocs()).forEach(function (d) { allDocCards(d).forEach(function (c) {
      var sk = d.key + '#' + itemOf(c); if (seenD[sk]) return; seenD[sk] = 1;   // per item: a skipper doc's extra items too
      var x = (dr[d.key] || {})[itemOf(c)];
      // and one taken on another version of the item (its hash moved: the recommendation or its options were edited)
      // only from a snapshot newer than the one the pick was taken on: another tab's storage write redraws this one, whose
      // older snapshot would read the newer tab's pick as stale and delete it from the shared store (round 2's review)
      var newer = x && (x.asof == null || S.as_of == null || (ts(S.as_of) || 0) > (ts(x.asof) || 0));
      var t = newer && x.text === '= recommended' ? tierOf(c) : null;
      var yours = t ? recYours(c, t) : '';
      if (t && (yours || (x.hash && itemHash(c) && x.hash !== itemHash(c)))) {
        // a letter Saved before the R was taken comes back as the pick: the R was the change, not the saved answer
        var back = unsave(d.key, itemOf(c)); B.draft(d.key, itemOf(c), back);
        gone.push({ it: itemOf(c), yours: yours, back: back });
      }
    }); });
    if (!gone.length) return;   // the toast names the cause: a question that became yours kept its text (the landing review)
    var g = gone[0], backs = gone.filter(function (x) { return x.back; });
    toast((gone.length === 1 ? g.it + (g.yours ? ' is yours now (' + g.yours + ')' : '\'s text changed') + ': your R on it was dropped' :
      plural(gone.length, 'question') + ' changed: your R on each was dropped') +
      (backs.length === 1 ? '; your saved ' + backs[0].back + ' on ' + backs[0].it + ' is back' : backs.length ? '; your saved picks on ' + backs.map(function (x) { return x.it; }).join(', ') + ' are back' : ''));
  }
  function unsave(doc, item) {   // a voided pick that was Saved leaves helm-saved too (the S11 fix round's D1-A): otherwise the
    // doc reads "not saved" with nothing to save, Copy copies nothing, and S4's writer could take a pick made on an older question.
    // Only a saved '= recommended' goes: a real letter saved before the R was taken is the owner's own pick, returned for the
    // caller to draw again ('' when there is none)
    var sv = saved(), r = sv[doc];
    if (!r || typeof r !== 'object' || !r.items || r.items[item] == null) return '';
    if (r.items[item] !== '= recommended') return String(r.items[item]);
    delete r.items[item];
    var left = {}; Object.keys(r.items).forEach(function (it) { left[it] = { text: r.items[it] }; });
    if (Object.keys(left).length) r.sig = sig(left); else delete sv[doc];
    put('saved', JSON.stringify(sv));
    return '';
  }
  // the phone's Idea button floats over the save strip, whose rows change with the width and the words
  function lift() { var h = $('#savebar') && $('#savebar').offsetHeight; if (h) document.documentElement.style.setProperty('--sb-h', h + 'px'); }
  if (window.ResizeObserver && $('#savebar')) new ResizeObserver(lift).observe($('#savebar'));
  function render() {
    DM = GM = null;   // the receipts may have come with a poll or a live push: the done map is read again
    if (bv) bv.remember();
    voidRec();
    IDEA.settle(told === 1); told = null;   // after voidRec: its toast is this pass's too
    EC = null;   // the adapter again: the ages move with the clock
    var snapN = window.FX && FX.snap ? FX.snap() : null, ks = kstate();
    reconcile($('#strip'), strip()); placeBoats();
    reconcile($('#side'), sideHTML());
    reconcile($('#tabbar'), tabbar());
    reconcile($('#main'), mainHTML());
    if (V.view === 'skippers') balanceSkippers();
    filter();   // before keel's index is read: the reconcile dropped each hidden doc's `hid`
    afterRender(ks);
    reconcile($('#csheet'), sideHTML());
    $('#main').dataset.view = V.view; document.body.dataset.view = V.view;
    savebar(); filter(); fitAxis(); IDEA.sync();
    if (snapN && FX.tick) FX.tick(snapN);
  }
  var landAsked = q.get('land') || '';   // S5: the Simple Browser's fallback opened this page at a card to land
  function apply(next) {
    if (!next || typeof next !== 'object') return; S = next; told = 0; if (S.receipts) clearDrained(S.receipts); render();
    if (landAsked && byKey()[landAsked]) { var lk = landAsked; landAsked = ''; landSheet(lk); }
  }
  B.apply = apply;
  function go(v) {
    if (NAMES.indexOf(v) < 0) return;
    if (V.view !== v) { if (V.view === 'engine' && EV()) EV().leave(true); V.econfirm = null; if (kdc) kdc.K.release(); }
    V.view = v; put('view', v === 'ship' ? 'ships' : v); if (v === 'ship') put('ship', V.ship); closeSheets(); if (frameDoc) closeWhole(true); render(); url(); scrollTo(0, 0);
    if (v === 'ship') fireworks();   // fx.js keeps which ships it has shown on this device; a poll never calls go()
  }
  B.go = go;
  B.ship = function (id) { V.ship = String(id || ''); go('ship'); };
  function url() {
    try {
      var p = new URLSearchParams(location.search); p.set('view', V.view);
      if (V.view === 'ship') p.set('ship', V.ship); else p.delete('ship');
      var op = Object.keys(V.open).filter(function (k) { return V.open[k]; }); if (op.length) p.set('open', op.join(',')); else p.delete('open');
      if (V.group !== 'ships') p.set('group', V.group); else p.delete('group');
      if (V.view === 'engine' && V.esec && V.esec !== 'all') p.set('sec', V.esec); else p.delete('sec');
      if (V.view === 'decide' && V.cat !== 'all') p.set('cat', V.cat); else p.delete('cat');
      if (V.view === 'reports' && V.day) p.set('day', V.day); else p.delete('day');
      if (V.view === 'reports' && V.rseg === 'day') p.set('seg', 'day'); else p.delete('seg');
      if (V.view === 'reports' && V.rseg === 'day' && V.rtab !== 'dispatched') p.set('rtab', V.rtab); else p.delete('rtab');
      if (V.view === 'reports' && V.rseg === 'day' && V.rf !== 'all') p.set('rf', V.rf); else p.delete('rf');
      history.replaceState(null, '', '?' + p.toString());
    } catch (e) { /* a file: or srcdoc page */ }
  }
  function theme() {
    var r = document.documentElement;   // light → dark → night, the foundation's one cycle (keel's theme.js)
    if (window.KTHEME) KTHEME.next();
    else { var t = r.dataset.theme === 'dark' ? 'light' : 'dark'; r.dataset.theme = t; try { localStorage.setItem('helm-theme', t); } catch (e) { /* private window */ } }
    render();
  }
  if (window.MutationObserver) new MutationObserver(function () { reconcile($('#strip'), strip()); frameTheme(); })
    .observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'data-night'] });   // theme.js follows the system with no render
  B.theme = theme;
  B.find = function (w) { V.find = String(w || ''); $$('.findin').forEach(function (x) { x.value = V.find; }); filter(); };

  document.addEventListener('click', function (e) {
    if (V.view === 'backlog' && BV() && BV().click(e)) return;
    // only the triggers: #main and <body> carry data-view as state, so a bare [data-view] matched every click
    // (a card's links never opened, a click in a sheet closed it); a modified click opens its new tab as a link does
    var a = e.target.closest('a[data-view], [data-act], [data-jump], [data-goship], [data-toggle], [data-group], [data-esec], [data-verb], [data-cat], [data-mode], [data-take], [data-takeirr], [data-whole], [data-day], [data-seg], [data-rtab], [data-rf], [data-hail], .dq button.opt[data-letter], .dq button.opt[data-none]'); if (!a) return;
    var mod = e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button, s = a.closest('.dq[data-item]');
    if (a.dataset.esec) { V.esec = a.dataset.esec; V.econfirm = null; if (EV()) EV().leave(); render(); url(); return; }
    if (a.dataset.verb && a.dataset.verb.slice(0, 2) === 'e:' && EV()) { var ep = a.dataset.verb.split(':'); EV().verb(ep[1], ep[2], ep.slice(3).join(':'), a); return; }
    if (a.dataset.view) { if (mod) return; e.preventDefault(); go(a.dataset.view); return; }
    if (a.dataset.goship) { if (mod) return; e.preventDefault(); V.ship = a.dataset.goship; go('ship'); return; }
    if (a.dataset.day) { V.day = a.dataset.day; V.list = ''; render(); url(); return; }
    if (a.dataset.seg || a.dataset.rtab || a.dataset.rf) {   // the Reports' segment and the day report's tab and filter (S16)
      if (mod) return; e.preventDefault();
      if (a.dataset.seg) V.rseg = a.dataset.seg === 'day' ? 'day' : '';
      if (a.dataset.rtab) V.rtab = a.dataset.rtab;
      if (a.dataset.rf) V.rf = a.dataset.rf;
      render(); url(); return;
    }
    if (a.dataset.hail) { if (!a.disabled) hailSheet(a.dataset.hail); return; }
    if (a.dataset.toggle) { if (V.view === 'ship') return; V.open[a.dataset.toggle] = !V.open[a.dataset.toggle]; render(); url(); return; }
    if (a.dataset.group) { V.group = a.dataset.group; put('group', V.group); render(); url(); return; }
    if (a.dataset.jump) {
      var t = document.getElementById(a.dataset.jump); e.preventDefault(); closeSheets();
      if (!t && V.cat !== 'all' && V.cat !== 'decisions') { V.cat = 'all'; render(); url(); t = document.getElementById(a.dataset.jump); }
      if (t) scrollTo(0, t.getBoundingClientRect().top + scrollY - 90);
      return;
    }
    if (a.dataset.cat) { if (mod) return; e.preventDefault(); V.cat = a.dataset.cat; closeSheets(); if (V.view !== 'decide') { go('decide'); return; } render(); url(); return; }
    if (a.dataset.mode) {   // a switch names a doc (Decide's) or a ship (a ship's page and Ships, S12): one store behind both
      var ms = a.closest('[data-modes]'); if (!ms) return;
      if (docs().some(function (x) { return x.key === ms.dataset.modes; })) { setDocMode(ms.dataset.modes, a.dataset.mode); return; }
      var r = shipOf(ms.dataset.modes); if (!r) return;
      if (a.dataset.mode === 'yolo' && modeOf(r) !== 'yolo') yoloSheet(r); else setMode(r.id, a.dataset.mode);
      return;
    }
    if (a.dataset.take) { takeDoc(a.dataset.take); return; }
    if (a.dataset.takeirr) { takeIrr(a.dataset.takeirr); return; }
    // a doc with no Course page and no GitHub address has no href: here always, so a deployed board toasts rather than open itself
    if (a.dataset.whole) { if (a.hasAttribute('href') && (mod || !localServer())) return; e.preventDefault(); openWhole(docs().filter(function (d) { return d.key === a.dataset.whole; })[0], null); return; }   // on spacesheep the link opens the Course page's own tab
    if (a.dataset.letter || a.dataset.none) { if (kdc) kdc.click(a); return; }
    var act = a.dataset.act;
    if (act !== 'memo-read' && a.tagName === 'A' && a.target === '_blank') return;
    if (act === 'theme') theme(); else if (act === 'help') help(); else if (act === 'close') closeSheets();
    else if (act === 'contents') openContents();
    else if (/^idea/.test(act)) IDEA.act(act, a.dataset.id);
    else if (act === 'save') doSave(); else if (act === 'copy') doCopy();
    else if (act === 'savedoc') doSave(a.dataset.doc);
    else if (act === 'rec' && s && kdc) { var r = s.dataset.rec || null; kdc.K.focus(s, s.dataset.pick === 'any' && r && r !== 'none' ? r.split(' + ')[0] : r, false);
      // no letter to ring (a conditional taken as written): the pressed Take lets go, or Return would press it again
      if (!r && document.activeElement === a && a.blur) a.blur();
      if (kdc.takeRec(s) === 'picked') kdc.K.advance(s); }
    else if (act === 'more' && s) { if (kdc) kdc.K.focus(s, null, false); step(s, 1); }
    else if (act === 'closewhole') closeWhole();
    else if (act === 'notnow') { delete V.irr[a.dataset.doc]; render(); }
    else if (act === 'saves') { var on = a.getAttribute('data-open') === '1'; V.savesOpen = !on; render(); }
    else if (act === 'memo-read') { put('memo-read', a.dataset.sig || ''); setTimeout(render, 0); }   // a Read it ↗ link still opens
    else if (act === 'expandall') { e.preventDefault(); var all = ships().every(function (r) { return V.open[r.id]; }); ships().forEach(function (r) { V.open[r.id] = !all; }); render(); url(); }
    else if (act === 'fireworks') fireworks(true);
    else if (act === 'snooze' && a.dataset.card) B.act('snooze', a.dataset.card, { until: a.dataset.until !== undefined ? (a.dataset.until || null) : nextMorningIso(0) });
    else if (act === 'done' && a.dataset.card) B.act('done', a.dataset.card);
    else if (act === 'bringback' && a.dataset.card) B.act('bringback', a.dataset.card);
    else if (act === 'hail' && a.dataset.card) hailSheet(a.dataset.card);
    else if (act === 'hail-send' && a.dataset.scope) {
      var sk2 = skipperOf(a.dataset.scope), txt2 = ($('#hailtext') || {}).value || '';
      closeSheets();
      if (sk2) B.act('hail', 'skipper:' + (sk2.id || sk2.scope), { session: sk2.session || '', text: txt2 });
      else B.act('hail', a.dataset.scope, { text: txt2 });
      toast('Hail sent (' + txt2.length + '/400)');
    }
    else if (act === 'stream') streamSheet(a.dataset.run || '');
    else if (act === 'feedback' && a.dataset.doc) {
      V.fbopen[a.dataset.doc] = 1; render();
      var fbx = $('#main textarea[data-feedback="' + a.dataset.doc.replace(/["\\]/g, '\\$&') + '"]'); if (fbx) fbx.focus();
    }
    else if (act === 'fold' && a.dataset.fold) { V.folds[a.dataset.fold] = !V.folds[a.dataset.fold]; render(); }
    else if (act === 'daypdf') dayPdf();
    else if (act === 'figure' && a.dataset.fig) figureSheet(a.dataset.fig);
    else if (act === 'listmode') { V.list = V.list === a.dataset.mode2 ? '' : a.dataset.mode2; render(); }
    else if (act === 'open' && a.dataset.key) { B.act('open', a.dataset.key); toast('Opening in a new VS Code window'); }
    else if (act === 'land' && a.dataset.card) landSheet(a.dataset.card);
    else if (act === 'land-ok' && a.dataset.card) landSign(a.dataset.card);
    else if (act === 'land-browser' && a.dataset.card) openInBrowser(a.dataset.card);
    else if (act === 'hold' && a.dataset.card) { B.act('hold', a.dataset.card); toast('Hold sent — its answer shows here'); }
    else if (act === 'vscode-root' && a.dataset.key) vscodeRootSheet(a.dataset.key);
    else if (act === 'vsroot-save' && a.dataset.key) {
      var rv = (($('#vsroot') || {}).value || '').trim(), vk = a.dataset.key, vc = byKey()[vk] || null;
      var vd = findDoc(vk.indexOf('#') >= 0 ? ((vc && vc.doc) || vk.split('#')[0]) : vk) || vc;
      if (rv) put('vscode-root', rv);
      closeSheets();
      if (frameDoc && wideFrame()) { var fd = findDoc(frameDoc); if (fd) $('#pane').innerHTML = frameHTML(fd, false); }
      render();
      var vhref = rv && vd ? vscodeHref(rv, vd.worktree, vd.rel, vc && vc.line) : '';
      if (vhref) { var va = document.createElement('a'); va.href = vhref; document.body.appendChild(va); va.click(); va.remove(); }
    }
    // Decide's confirm names its doc, a ship's page's its ship (the S12 merge)
    else if (act === 'yolo-ok' && a.dataset.doc) { var d = docs().filter(function (x) { return x.key === a.dataset.doc; })[0]; closeSheets(); if (d) { putMode(d, 'yolo'); toast('yolo on ' + (d.ship || d.title) + ' · saved in this browser; the run keeps the mode helm gave it'); } }
    else if (act === 'yolo-ok') { closeSheets(); setMode(a.dataset.ship, 'yolo'); }
  });
  $('#scrim').addEventListener('click', closeSheets);
  // a folded group the owner opened stays open through the polls' renders (the Engine room's quiet hosts)
  document.addEventListener('toggle', function (e) { var d = e.target; if (d && d.matches && d.matches('details[data-k="eh-quiet"]')) V.open['e-quiet'] = d.open ? 1 : 0; }, true);
  document.addEventListener('input', function (e) {
    var t = e.target;
    if (t.id === 'idea-text') { IDEA.input(); return; }
    if (t.dataset && t.dataset.feedback) { B.draft(t.dataset.feedback, 'feedback', t.value.trim() ? t.value : ''); soon(); return; }
    if (t.id && t.id.indexOf('free-') === 0 && kdc) { var s = t.closest('.dq[data-item]'); if (s) kdc.free(s); return; }   // the words row: keel's free() for a question drawn after init
    if (!t.classList || !t.classList.contains('findin')) return;
    V.find = t.value; $$('.findin').forEach(function (x) { if (x !== t) x.value = V.find; }); filter();
  });
  document.addEventListener('focusout', function (e) {   // the words box of a question a poll locked meanwhile lets go: its card turns
    var s = e.target && e.target.id && e.target.id.indexOf('free-') === 0 && e.target.closest('.dq[data-item]');
    if (s && locked(cardOf(s))) soon();
  });
  var iDown = false;   // the I press that opened the composer is still held: its repeats are not words
  // the board's keys run first (capture) and keep what they take from keel's controller: a view's g-key is never a pick
  // (G then D, F or E would pick an option), a sheet holds every key, ⌘⏎ saves once, space steps a question
  document.addEventListener('keydown', function (e) {
    var typing = e.target.closest && e.target.closest('input, textarea, select, [contenteditable]'), mine = function () { e.preventDefault(); e.stopImmediatePropagation(); };
    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter' && e.repeat) { mine(); return; }   // a held composer send must never save a board pick after it closes
    if (!e.repeat) iDown = false; else if (iDown && /^i$/i.test(e.key)) { mine(); return; }
    if ($('#sheet.on, #csheet.on')) {
      if (e.key === 'Escape') { mine(); closeSheets(); return; }
      if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') { mine(); if (!e.repeat && $('#sheet.on #idea-text')) IDEA.act('idea-file'); return; }
      // a held Enter's repeat never confirms: the press that opened the sheet is still down (S12's build review, round 2)
      if (e.key === 'Enter' && !e.repeat && !typing && !e.metaKey && !e.ctrlKey && !(e.target.closest && e.target.closest('#sheet button:not([data-act="yolo-ok"]), #sheet a')) && $('#sheet.on [data-act="yolo-ok"]')) { mine(); $('#sheet [data-act="yolo-ok"]').click(); return; }
      if (e.key === 'Enter' && e.repeat && e.target.closest && e.target.closest('.idea-c button')) { mine(); return; }   // a held Return is one press: never the warning and its yes
      if (!typing) e.stopImmediatePropagation();
      return;
    }
    // the Backlog view's own keys (backlog S1), kept from keel's controller as the board's are
    if (V.view === 'backlog' && !typing && !e.metaKey && !e.ctrlKey && !e.altKey && !(V.g && Date.now() - V.g < 1500) && BV() && BV().key(e)) { e.stopImmediatePropagation(); return; }
    if (e.key === 'Escape' && V.view === 'engine' && (!typing || e.target.closest('[data-sheet], .eceil')) && EV() && EV().escape(e.target)) { mine(); return; }   // close the focused Engine sheet before generic input blur
    if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') { mine(); if (V.view === 'decide' || V.view === 'skippers' || V.view === 'ship') doSave(); return; }
    if (e.key === 'Escape' && !typing && kdc && !kdc.pending) { var cur = kdc.K.cur(); if (cur && (V.step[cur.dataset.k] || 0) > 0) { mine(); step(cur, -1); return; } }
    if (e.key === 'Escape' && !typing && frameDoc && !(kdc && (kdc.pending || kdc.K.cur()))) { mine(); closeWhole(); return; }
    if (e.key === 'Escape') { if (typing) e.target.blur(); return; }
    // a doc's title with no address is an href-less link, which has no activation of its own: Return or Space opens the doc
    if ((e.key === 'Enter' || e.key === ' ') && !typing && e.target.matches && e.target.matches('a[data-whole]:not([href])')) {
      mine(); openWhole(findDoc(e.target.dataset.whole), null); return;
    }
    if (typing || e.metaKey || e.ctrlKey || e.altKey) { V.g = 0; V.snz = 0; return; }
    if (V.view === 'reports' && (e.key === 'ArrowLeft' || e.key === 'ArrowRight' || e.key === '[' || e.key === ']')) { mine(); stepDay((e.key === 'ArrowRight' || e.key === ']') ? 1 : -1); return; }
    var gAt = V.g, sAt = V.snz; V.g = 0; V.snz = 0;
    if (gAt && Date.now() - gAt < 1500) {
      var lk = e.key.toLowerCase(); mine();
      if (lk === 'l') { V.cat = 'later'; if (V.view !== 'decide') go('decide'); else { render(); url(); scrollTo(0, 0); } return; }
      var to = { d: 'decide', f: 'fleet', s: 'ships', k: 'skippers', r: 'reports', e: 'engine', b: 'backlog' }[lk];
      if (to) go(to);
      return;
    }
    if (sAt && V.view === 'decide' && Date.now() - sAt < 1500) {
      mine();
      if (/^[123]$/.test(e.key)) {
        var sq = kdc && kdc.K.cur && kdc.K.cur();
        if (sq && sq.dataset.k) { B.act('snooze', sq.dataset.k, { until: e.key === '1' ? nextMorningIso(0) : e.key === '2' ? nextMorningIso(7) : null }); toast(e.key === '3' ? 'In Later until it changes' : 'In Later'); }
      }
      return;
    }
    if (e.key === ' ' && kdc && kdc.K.cur() && !(e.target.closest && e.target.closest('a, button:not(.opt)'))) { mine(); step(kdc.K.cur(), e.shiftKey ? -1 : 1); return; }
    if (e.key === '/') { var f = $$('.findin').filter(function (x) { return x.offsetParent; })[0]; if (!f) { openContents(); f = $('#csheet .findin'); } if (f) { mine(); f.focus(); } }
    else if (e.key === '?') { mine(); help(); }
    else if (e.key === 'i' || e.key === 'I') { mine(); iDown = true; IDEA.act('idea'); }
    else if (e.key === 't' || e.key === 'T') { mine(); theme(); }
    else if (e.key === 'g' || e.key === 'G') { mine(); V.g = Date.now(); }
    else if ((e.key === 's' || e.key === 'S') && V.view === 'decide' && kdc && kdc.K.cur && kdc.K.cur()) { mine(); V.snz = Date.now(); }
  }, true);
  var lastW = innerWidth;
  // S4's G2 and G4: a key while a Decide or Skippers question holds the focus counts toward that question's envelope
  document.addEventListener('keydown', function (e) {
    if (e.target && e.target.closest && e.target.closest('textarea[data-feedback]')) return;
    var q = (V.view === 'decide' || V.view === 'skippers') && kdc && kdc.K && kdc.K.cur && kdc.K.cur();
    if (q && q.dataset && q.dataset.doc && q.dataset.n) touchMetric(q.dataset.doc, q.dataset.n, true);
  }, true);
  addEventListener('resize', function () {
    if (Math.abs(innerWidth - lastW) > 40) { lastW = innerWidth; render(); }
    placeBoats();
    if (frameDoc && wideFrame() !== document.body.classList.contains('paned')) reframe();   // the pane or the inline frame, by width
  });
  addEventListener('beforeprint', paperOn);
  addEventListener('afterprint', paperOff);

  /* ── the poll: one fetch of state.json beside the page, every 30 s; a new snapshot is reconciled, never redrawn ── */
  function poll() {
    fetch('state.json', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) { if (j && j.as_of !== S.as_of) apply(j); }).catch(function () { /* offline, file: */ });
    // the Engine room's document beside it: a new `at` is reconciled like the board (a page with none keeps its snapshot)
    fetch('engine.json', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) { if (j && typeof j === 'object' && (!ES || j.at !== ES.at)) applyEngine(j); }).catch(function () { /* offline, file: */ });
    fetch('backlog.json', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (j) { if (j && typeof j === 'object' && (!BS || JSON.stringify(j) !== JSON.stringify(BS))) { BS = j; render(); } }).catch(function () { /* offline, file: */ });
  }
  function applyEngine(next) { if (!next || typeof next !== 'object') return; ES = next; EC = null; render(); }
  B.applyEngine = applyEngine;
  B.poll = poll;
  render();
  fireworks();
  if (q.get('help')) help();
  if (q.get('hail')) hailSheet(q.get('hail'));
  if (landAsked && byKey()[landAsked]) { var lk0 = landAsked; landAsked = ''; landSheet(lk0); }
  (function () {
    var at = function (v) { var p = String(v || '').split(':'), n = p.length > 1 ? p.splice(-1, 1)[0] : null, k = p.join(':'); return { d: docs().filter(function (x) { return x.key === k || hid(x.key) === k; })[0], n: n }; };
    if (q.get('yolo')) { var y = at(q.get('yolo') + ':x').d; if (y) docYoloSheet(y); }
    if (q.get('step') && kdc) { var sp = String(q.get('step')).split(':'), lv = +sp.pop(), x = at(sp.join(':')), c = x.d && docCards(x.d).filter(function (cc) { return itemOf(cc) === x.n; })[0], el = c && document.getElementById('card-' + qidOf(c));
      if (el) { kdc.K.focus(el, null, false); step(el, lv); } }
  })();
  if (window.FX && FX.runFrozen) FX.runFrozen({});
  // one read at load too: a page deployed whole up to a day ago inlines that day's snapshot, and the data deployed
  // since (helm_render's BOARD_DATA) sits beside it
  if (!/^(file|about):/.test(location.protocol)) { poll(); setInterval(poll, 30000); }
})();
