/* engine.js — the Engine room: its own view in helm's board (docs/engine-room-2026-11-02.md S3; the owner, 2026-11-02:
   "leave the ships board here, and move the CI/nodes/budgets stuff into the engine room page"; "[Intake] also goes to
   engine room"). Built from the prototype's engine.js (docs/engine-room-2026-11-02/prototype/) onto the landed shell
   (board.js, helm-board-ux S3): the shell calls ENGINE_VIEW(ctx) once and asks it for the view's head words and its
   body at every render; the body is reconciled by its `data-k` keys like every other region, so a poll never redraws it.
   What it draws, in order, each section earning its place: the capacity row (run slots, checks, CI, the week) with a
   source chip per feed; "Needs a hand" — one line per thing the owner might act on, its action beside it; the hosts,
   a card each with its runs and their logins; the fleet queue with why each entry waits and its actions; the logins'
   standing and the CI budgets; Intake by kind and number. Counted tabs show one section at a time (?sec=needs|hosts|
   queue|logins|intake), as Decide's do. A source that did not read says `unread` where its numbers would stand.
   Actions: every button is an envelope {kind, host, target} (docs/fleet-page-2026-11-01.md, the actions table; D2-A):
   `one` kinds run from any road, `confirm` kinds ask first, `verified` kinds need the token road — drawn disabled and
   dashed on the press road (the road is the page's: the token road where `helm open` served it with its token, else
   the press road; ?road= stands in). Raise is a verified kind: a press runs as an unattended caller, and
   dispatch-queue's raise_refusal refuses a priority above normal there. Pin and Unpin confirm and work by the token
   road only (S4 as built: repin refuses an unattended caller, and a press is one). Unpin removes a known host pin
   independently of its login; held pins and pins whose kind the row does not carry have none; a finish has no Pin.
   S5: a press is sent (the board's sendActions: the token road's POST, else a room event) and `helm act` runs it
   on the host it names, through S4's verbs and `regatta limit set`; its receipt replaces the button (sent, done,
   refused in the verb's own words). The executor runs Kick, Settle, Pin, Unpin, Cancel, Limits and Ceiling; End,
   Raise, Park and Unpark have no verb of S5's and say so, unsent. Limits opens the host's sheet (run cap, check
   slots, the headroom line whole, the load rule), each field as the host's own reader read it at its sample; Save
   sends only the fields changed, each with the value it showed, which the executor reads live first. Ceiling sets a
   login's week ceiling on every host. The Hosts tab alone draws the two charts: each host's load per core from its
   row's `history`, and each login's week from the usage log; a source that did not read says unread, never zero.
   Reads ctx.E() (engine_adapter.js on engine.json) at every call: the poll replaces it. */
(function (root) {
  'use strict';
  root.ENGINE_VIEW = function (ctx) {
    var esc = ctx.esc, plural = ctx.plural, N = ctx.N, V = ctx.V;
    var road = ctx.road === 'token' ? 'token' : 'press';
    var EXEC = { kick: 1, settle: 1, pin: 1, unpin: 1, cancel: 1, limits: 1, ceiling: 1 };   // what `helm act` runs (S5)
    var KIND = { kick: 'one', settle: 'one', watch: 'one', intake: 'one', pin: 'confirm', unpin: 'confirm', raise: 'verified', cancel: 'verified', end: 'verified', limits: 'verified', park: 'verified', unpark: 'verified', ceiling: 'verified' };
    var TOKEN_ONLY = { pin: 1, unpin: 1 };   // confirm kinds S4's verbs refuse to an unattended caller: the token road only
    var PIN_WHY = 'pinned from the board';
    var VERB = { kick: 'dispatch --kick <qid>', settle: 'dispatch-rc settle --stale', pin: 'dispatch-queue repin <qid> <the deploying host> --why "' + PIN_WHY + '"', unpin: 'dispatch-queue repin <qid> any', raise: 'dispatch-queue raise <qid> --priority high (refused to an unattended caller: raise_refusal)', cancel: 'dispatch-queue cancel <qid>', end: 'dispatch --end <topic>', limits: 'regatta limit set <key> <host>:<value>', park: 'account park <label>', unpark: 'account unpark <label>', ceiling: 'regatta limit set week-hard-max <label>:<pct> --all' };
    V.everbs = V.everbs || {}; V.econfirm = V.econfirm || null; V.esheet = V.esheet || null; V.eceil = V.eceil || null;
    var LIMS = [['run-cap', 'run cap', 'runs at once'], ['check-slots', 'check slots', 'checks at once'], ['headroom', 'headroom', 'the whole line: avail=, swap=, rate='], ['load-max', 'load rule', 'load per core this host places by']];
    var SECS = ['all', 'needs', 'hosts', 'queue', 'logins', 'intake'];
    if (SECS.indexOf(V.esec) < 0) V.esec = 'all';
    function E() { return ctx.E(); }
    function word(kind) { return kind === 'pin' ? 'Pin to ' + (E().here || 'this host') : { kick: 'Kick', settle: 'Settle', watch: 'Watch', unpin: 'Unpin', raise: 'Raise', cancel: 'Cancel', end: 'End', limits: 'Limits', park: 'Park', unpark: 'Unpark', ceiling: 'Ceiling', intake: 'Intake →' }[kind] || kind; }
    function on(s) { return V.esec === 'all' || V.esec === s; }
    function ageWord(m) { return m == null ? 'no sample' : m < 1 ? 'just now' : m < 60 ? m + ' min ago' : (m / 60).toFixed(m < 600 ? 1 : 0).replace(/\.0$/, '') + ' h ago'; }
    function ageH(h) { return h == null ? '—' : h < 1 ? Math.max(0, Math.round(h * 60)) + 'm' : h < 48 ? Math.round(h) + 'h' : Math.round(h / 24) + 'd'; }
    function hhmm(t) { return t == null ? '—' : ctx.hhmm(t * 1000); }
    function key(s) { return String(s).replace(/[^A-Za-z0-9_.:=-]/g, '_'); }
    function rowOf(qid) { return E().queue.filter(function (q) { return q.qid === qid; })[0]; }
    function locked(kind) { return (KIND[kind] === 'verified' || TOKEN_ONLY[kind]) && road !== 'token'; }
    function ship(name, repo) { return '<span class="mono b">' + esc(name || repo || '?') + '</span>'; }
    var UNREAD = '<span class="t-wait">unread</span>';

    /* a button is its envelope: kind · host · target; a verified or token-only kind on the press road is drawn locked */
    function act(kind, host, target, extra) {
      var lk = locked(kind), k = kind + '|' + host + '|' + target;
      if (V.everbs[k]) return rcpt(k);
      var title = (VERB[kind] || kind) + ' · on ' + host + (!EXEC[kind] && KIND[kind] ? ' · not sent: no verb of the executor runs it yet' : lk ? ' · needs the token road: a press is an unattended caller, and this verb refuses one before it runs (D2-A)' : KIND[kind] === 'confirm' ? ' · asks first' : road === 'press' ? ' · runs as an unattended caller from a press' : ' · runs on ' + host);
      return '<button type="button" class="btn sm' + (kind === 'intake' ? '' : ' ghost') + (lk ? ' off' : '') + '"' + (lk ? ' disabled' : '') + ' data-k="b-' + key(k) + '" data-verb="e:' + kind + ':' + esc(host) + ':' + esc(target) + '" title="' + esc(title) + '">' + esc(word(kind)) + (extra || '') + '</button>';
    }
    /* a press's receipt where its button stood: the drain's own words (helm act), cleared by a click once it is final */
    var RC = { sent: ['park', 'sent'], drained: ['park', 'taken'], done: ['ok', 'done'], partial: ['wait', 'part done'], pending: ['wait', 'not done yet'], refused: ['bad', 'refused'], failed: ['bad', 'failed'] };
    function rcOf(k) { var x = V.everbs[k]; if (!x) return null; if (typeof x === 'string') return { state: 'note', why: x }; var r = (ctx.receipts ? ctx.receipts() : {})[x.id]; var o = r ? Object.assign({ state: r.state || r.status }, r) : { state: 'sent' };
      // the board's sendActions writes a 'sent' rung under the id before it posts, so a found receipt is the usual case:
      // the not-drained clock runs from this page's own press either way (the landing review, 2026-12-13)
      if (o.state === 'sent') o.sentAt = x.at; return o; }
    // a drain marks its verb failed with an unknown outcome before the verb starts (a kill never runs it twice): while
    // that mark is younger than the verb's bound it is running, never a final failure a click clears and presses again;
    // past it, unknown. A press its host never drained in ten minutes says so: that host may read no board room
    var RUN_S = 2 * 300 + 60, UNDRAINED_S = 600;
    function rcpt(k) {
      var r = rcOf(k), w = RC[r.state] || ['park', r.state === 'note' ? 'not sent' : r.state], now = Math.max(E().at || 0, Date.now() / 1000);
      var said = r.state === 'done' ? (r.detail || '') + (r.ran_on ? ' · on ' + r.ran_on : '') : r.state === 'sent' ? (road === 'token' ? 'the local server runs it' : 'its host runs it at its next drain') : (r.why || '');
      var fin = r.state !== 'sent' && r.state !== 'drained';
      if (r.provisional && r.state === 'failed') {
        // the drain names the receipt's bound (run_s: its verbs' bounds, a Limits press's three); RUN_S for an older one
        if (!r.ended && typeof r.at === 'number' && now - r.at < (typeof r.run_s === 'number' ? r.run_s : RUN_S)) { w = ['wait', 'running']; said = 'its verb has not answered yet; the outcome shows here when it does'; fin = false; } else w = ['wait', 'outcome unknown'];
      } else if (r.state === 'sent' && road === 'press' && typeof r.sentAt === 'number' && Date.now() / 1000 - r.sentAt > UNDRAINED_S) {
        w = ['wait', 'not drained']; said = (k.split('|')[1] || 'its host') + ' took no drain of it in ten minutes: it may read no board room; the page helm open serves runs it by the token road'; fin = true;
      }
      return '<span class="st ' + w[0] + ' rcpt" data-k="rc-' + key(k) + '" title="' + esc(r.verb || '') + '">' + esc(w[1]) + (said ? ': ' + esc(said) : '') + (fin ? ' <button type="button" class="btn sm ghost" data-verb="e:clear:' + esc(k.split('|')[1]) + ':' + esc(k.split('|').slice(2).join('|')) + '" data-clear="' + esc(k) + '" title="clear this receipt">×</button>' : '') + '</span>';
    }
    function src(k) {
      var s = E().sources[k], tone = s.unread ? 'bad' : s.off ? 'park' : s.age == null ? 'bad' : s.age > 30 ? 'bad' : s.age > 15 ? 'wait' : 'park';
      var said = s.unread ? 'unread' : s.off ? s.live : ageWord(s.age) + (s.at != null ? ' · ' + hhmm(s.at) : '');
      return '<span class="src ' + tone + '" data-k="src-' + k + '" title="' + esc(s.live) + '"><i class="sd ' + tone + '"></i>' + esc(s.label) + ' · ' + esc(said) + '</span>';
    }
    function confirmStrip(k) {
      var c = V.econfirm; if (!c || c.key !== k) return '';
      var q = rowOf(c.target) || {}, who = q.by ? ' by session ' + q.by : '';
      var what = c.kind === 'unpin' ? (q.finish ? 'Unpin ' + c.target + '? It is a finish with a preference for ' + (q.on || '?') + '; Unpin drops the preference, and any host that may land it claims it.' :
        'Unpin ' + c.target + '? Remove its host pin' + who + (q.pinWhy ? ' (' + q.pinWhy + ')' : '') + '; any named login constraint stays. Any eligible host with room may claim it at the next sweep.') :
        'Pin ' + c.target + ' to ' + c.host + '? It becomes a typed --pin (' + PIN_WHY + '): only ' + c.host + ' may claim it, room or not, and its run\'s own --next inherits the pin.';
      return '<div class="econfirm" role="group" data-k="cf-' + key(k) + '"><span>' + esc(what) + '</span><button type="button" class="btn sm" data-verb="e:cancelconfirm:' + esc(c.host) + ':' + esc(c.target) + '">Not now <span class="k">esc</span></button><button type="button" class="btn sm primary" data-verb="e:ok:' + esc(c.host) + ':' + esc(c.target) + '">' + esc(word(c.kind)) + '</button></div>';
    }
    var sbar = function (pct, tone, mark, markTitle) { return '<span class="kbar sm"><i class="' + tone + '" style="width:' + Math.max(0, Math.min(100, pct)) + '%"></i>' + (mark != null ? '<em style="left:' + Math.min(100, mark) + '%" title="' + esc(markTitle || ('pace ' + mark + ' %')) + '"></em>' : '') + '</span>'; };
    var bar = function (pct, tone, mark) { return '<span class="kbar"><i class="' + tone + '" style="width:' + Math.max(0, Math.min(100, pct)) + '%"></i>' + (mark != null ? '<em style="left:' + Math.min(100, mark) + '%"></em>' : '') + '</span>'; };
    var ciWord = function () { var e = E(); return e.unread.ops ? '<span class="t-wait">CI unread</span>' : e.ops.ci == null ? (e.ciRead ? 'CI: no week share set' : '<span class="t-wait">CI ' + (e.sources.ci.off ? 'off here' : 'unread') + '</span>') : 'CI at <span class="' + (e.ops.ci >= 80 ? 't-bad' : 't-wait') + '">' + e.ops.ci + ' % of the week</span>'; };

    /* ── the head's words: the shell's head() wraps them with the page's notes ── */
    function head() {
      var e = E(), eyebrow = 'Engine room · as of ' + hhmm(e.at) + (e.here ? ' on ' + esc(e.here) : '');
      if (e.unread.hosts) return { e: eyebrow, h1: e.sources.hosts.off ? 'No hosts tool on this host.' : 'The hosts did not read at the poll.', sub: 'Runs, the queue and the logins are unknown here, not none; ' + ciWord() + (e.alarms ? ', <span class="t-bad">' + plural(e.alarms, 'alarm') + '</span> in Intake' : '') + '. <a href="?view=fleet" data-view="fleet">← Fleet</a>' };
      var cant = e.queued.filter(function (q) { return q.tone === 'bad'; }).length, awake = e.hosts.filter(function (x) { return x.state === 'awake'; }).length;
      var conf = e.hosts.reduce(function (a, x) { return a + x.confined; }, 0), unread = e.hosts.filter(function (x) { return x.state === 'awake' && x.runsUnread; }).length;
      var h1 = (e.ops.runsUnknown ? '<span class="t-wait">runs unread</span>' : (e.ops.runsPartial ? 'at least ' : '') + N('e-runs', e.ops.runs[0]) + ' runs at work') + ' on ' + plural(awake, 'host') + (conf ? ' (' + conf + ' confidential, counted)' : '') + '; ' + (e.queueUnknown ? '<span class="t-wait">the queue unread</span>' : N('e-q', e.queued.length) + ' wait in the queue' + (cant ? ', <span class="t-bad">' + cant + ' cannot start</span>' : '') + (e.claimed.length ? '; ' + e.claimed.length + ' claimed' : '')) + '.';
      var stale = e.records.stale == null ? '<span class="t-wait">stale records unread</span>, ' : e.records.stale ? '<span class="t-wait">' + e.records.stale + ' stale records</span>, ' : '';
      var sub = (e.alarms ? '<span class="t-bad">' + plural(e.alarms, 'alarm') + '</span> in Intake, ' : '') + stale + ciWord() + (e.ops.reserved ? ', ' + plural(e.ops.reserved, 'slot') + ' reserved' : '') + (unread ? ', <span class="t-wait">' + plural(unread, 'host') + ' with runs unread</span>' : '') + (e.guardUnread ? '; <span class="t-wait">the guarded list did not read: every run and entry hidden</span>' : conf ? '; ' + plural(conf, 'run') + ' in confidential scopes or guarded repos, counted only' : '') + '.';
      return { e: eyebrow, h1: h1, sub: sub };
    }

    /* ── the tabs: one section at a time, as Decide's ── */
    function tabs() {
      var e = E(), n = function (v) { return e.unread.hosts ? null : v; };
      var t = [['all', 'All', null], ['needs', 'Needs a hand', e.needs.length], ['hosts', 'Hosts', n(e.hosts.filter(function (x) { return !x.quiet; }).length)], ['queue', 'Queue', e.queueUnknown ? null : e.queue.length], ['logins', 'Logins and CI', n(e.ops.logins.length)], ['intake', 'Intake', e.unread.intake ? null : e.intake.length + e.intakeGuarded]];
      return '<div class="cats ecats" data-k="ecats">' + t.map(function (x) { return '<button type="button" class="cat' + (V.esec === x[0] ? ' on' : '') + '" data-k="ec-' + x[0] + '" data-esec="' + x[0] + '">' + x[1] + (x[2] != null ? '<b>' + x[2] + '</b>' : '') + '</button>'; }).join('') + '</div>';
    }

    /* ── the capacity row, each number with where it came from ── */
    function capacity() {
      var e = E(), o = e.ops, wk = ctx.week();
      var slots;
      if (!o.runs || o.runsUnknown) slots = '<div class="kv"><small>unread</small></div>' + bar(0, 'run') + '<div class="ks"><span class="t-wait">' + (o.runs ? 'no awake host\'s run slots read' : 'the hosts did not read at the poll') + '</span></div>';
      else {
        var free = Math.max(0, o.runs[1] - o.runs[0] - o.reserved), roomHosts = e.hosts.filter(function (x) { return x.state === 'awake' && x.room !== false && !x.full && !x.slotsUnread; }).map(function (x) { return x.id; });
        slots = '<div class="kv">' + o.runs[0] + ' <small>/ ' + o.runs[1] + (o.reserved ? ' · ' + o.reserved + ' reserved' : '') + '</small></div>' + bar((o.runs[0] + o.reserved) / Math.max(1, o.runs[1]) * 100, 'run') + '<div class="ks">' + (free ? free + ' free' + (roomHosts.length ? ' · room on ' + esc(roomHosts.join(', ')) : ' · <span class="t-wait">no host has room</span>') : '<span class="t-wait">none free across the awake hosts</span>') + (o.runsPartial ? ' · <span class="t-wait">a host\'s slots unread, left out</span>' : '') + '</div>';
      }
      var ciB = o.ci_budgets.filter(function (b) { return b.week != null; }).sort(function (a, b) { return b.week - a.week; })[0], unreadB = o.ci_budgets.filter(function (b) { return b.unread; }).length;
      var checks = o.checks ? '<div class="kv">' + o.checks[0] + ' <small>busy' + (o.checks[2] != null ? ' / ' + o.checks[2] : '') + '</small></div>' + bar(o.checks[2] ? o.checks[0] / o.checks[2] * 100 : 0, 'run') + '<div class="ks">' + (o.checks[1] ? '<span class="t-wait">' + o.checks[1] + ' waiting for a slot</span>' : 'none waiting') + (e.hosts.some(function (x) { return x.checks && x.checks[2] != null; }) ? '' : o.host ? ' · the desk\'s host only' : '') + '</div>' :
        '<div class="kv"><small>unread</small></div>' + bar(0, 'run') + '<div class="ks"><span class="t-wait">no row carries check slots yet</span></div>';
      var ci = o.ci == null && e.ciRead ? '<div class="kv"><small>no share</small></div>' + bar(0, 'wait') + '<div class="ks">no budget has a week share in ci-budgets.json; each budget\'s month is below</div>' :
        o.ci == null ? '<div class="kv"><small>' + (e.sources.ci.off ? 'off' : 'unread') + '</small></div>' + bar(0, 'wait') + '<div class="ks"><span class="t-wait">' + esc(e.sources.ci.live) + '</span></div>' :
        '<div class="kv">' + o.ci + ' <small>%</small></div>' + bar(o.ci, o.ci >= 80 ? 'bad' : 'wait', 80) + '<div class="ks">' + (ciB ? (ciB.level !== 'ok' ? '<span class="t-bad">' + esc(ciB.name) + ' ' + (ciB.level === 'reserve' ? 'into its reserve' : 'past its week share') + '</span>' : esc(ciB.name) + ' the nearest') : 'no budgeted account') + (unreadB ? ' · <span class="t-wait">' + unreadB + ' unread</span>' : '') + '</div>';
      var week = wk.pct == null ? '<div class="kv"><small>unread</small></div>' + bar(0, 'ok') + '<div class="ks"><span class="t-wait">the week line did not read</span></div>' : '<div class="kv">' + wk.pct + ' <small>%</small></div>' + bar(wk.pct, 'ok') + '<div class="ks">' + esc(wk.line) + '</div>';
      return '<div class="kpis ekpis" data-k="ekpis">' +
        '<div class="kpi" data-k="kp-slots"><div class="kl">Run slots</div>' + slots + '</div>' +
        '<div class="kpi" data-k="kp-checks"><div class="kl">Checks</div>' + checks + '</div>' +
        '<div class="kpi" data-k="kp-ci"><div class="kl">CI budget · the week</div>' + ci + '</div>' +
        '<div class="kpi" data-k="kp-week"><div class="kl">Week · tokens</div>' + week + '</div></div>' +
        '<div class="srcs" data-k="esrcs">' + src('hosts') + src('queue') + src('logins') + src('ci') + src('intake') + (e.ref.offline ? '<span class="src bad" data-k="src-off"><i class="sd bad"></i>' + esc(e.ref.offline) + '</span>' : '') + (e.ref.unreadable ? '<span class="src bad" data-k="src-unr"><i class="sd bad"></i>' + esc(e.ref.unreadable) + '</span>' : '') + '</div>';
    }

    /* ── needs a hand: one line each, its action beside it ── */
    function needs() {
      var e = E();
      if (!e.needs.length) return '<section class="sec" id="e-needs" data-k="e-needs"><div class="gh"><h2 class="lbl">Needs a hand <b>0</b></h2></div><p class="dim">Nothing: every host samples, every entry can start, every login is eligible.</p></section>';
      return '<section class="sec" id="e-needs" data-k="e-needs"><div class="gh"><h2 class="lbl">Needs a hand <b>' + e.needs.length + '</b></h2><span class="why">what the page would ask you to do; each line\'s action is the same one on its row below</span></div><ul class="needs">' + e.needs.map(function (n, i) {
        var k = n.act && n.act !== 'intake' ? n.act + '|' + n.host + '|' + n.target : null;
        return '<li class="erow" data-k="en-' + key(k || (n.host ? n.host + '|' : '') + n.text.replace(/\d+(?:[.,]\d+)?/g, '#')) + '"><i class="sd ' + n.tone + '"></i><span class="nt">' + esc(n.text) + '</span><span class="na">' + (n.act === 'intake' ? '<button type="button" class="btn sm ghost" data-verb="e:sec:-:intake">Intake →</button>' : n.act ? act(n.act, n.host, n.target) : '') + '</span>' + (k ? confirmStrip(k) : '') + '</li>';
      }).join('') + '</ul></section>';
    }

    /* ── the hosts: a card each; its runs with their logins; the fence's count; the stale pile with its one action ── */
    function hostCard(x) {
      var pips = ''; if (!x.slotsUnread) for (var i = 0; i < x.runs[1]; i++) pips += '<i class="' + (i < x.live ? 'on' : i < x.live + x.reserved ? 'res' : '') + '"></i>';
      var st = x.state !== 'awake' ? 'bad' : x.room === false ? 'wait' : x.full ? 'wait' : x.room == null ? 'park' : 'ok';
      var L = x.limits || {}, near = function (k) { return x.near.indexOf(k) >= 0 ? ' t-wait' : ''; };
      var runs = x.runsList.map(function (r) {
        return '<li data-k="r-' + key(r.topic) + '"><span class="rs ' + (r.state === 'busy' ? 'run' : 'wait') + '"></span>' + ship(r.ship, r.repo) + '<span class="mono">' + esc(r.step) + '</span><span class="rl">' + (r.login ? esc(r.login) : '<span class="t-wait" title="the record carries neither a login nor a config_dir a login row names">login ?</span>') + ' · ' + (r.since == null ? '<span class="t-wait">started ?</span>' : r.since < 60 ? r.since + ' min' : (r.since / 60).toFixed(1) + ' h') + (r.state === 'waiting' ? ' · <span class="t-wait">waiting for room</span>' : r.state === 'warm' ? ' · warm' : '') + '</span><span class="ra">' + act('end', x.id, r.topic) + '</span></li>';
      }).join('') + (x.confined ? '<li class="conf" data-k="r-conf"><span class="rs park"></span><span class="rl">' + plural(x.confined, 'run') + (E().guardUnread ? ' hidden: the guarded list did not read' : ' in a confidential scope or a guarded repo') + ' · a count, never a row</span></li>' : '') + (x.unreadable ? '<li class="conf" data-k="r-torn"><span class="rs bad"></span><span class="rl t-bad">the registry did not read: every run dropped</span></li>' : '');
      var runsBlock = runs ? '<ul class="hruns">' + runs + '</ul>' : x.state !== 'awake' ? '' : x.runsUnread ? '<div class="note t-wait">runs unread here: no dispatch-rc on this host, so its runs are unknown, never none' + (x.slotsUnread ? '' : ' (' + x.live + ' of ' + x.runs[1] + ' slots busy)') + '</div>' : '<div class="note">no runs</div>';
      var checks = x.checks ? x.checks[0] + ' busy' + (x.checks[2] != null ? ' / ' + x.checks[2] : '') + (x.checks[1] ? ', <span class="t-wait">' + x.checks[1] + ' waiting</span>' : '') : '<span class="dim" title="this row carries no check slots (S4 adds them); the desk\'s host shows its own">unread</span>';
      var stale = x.stale == null ? (x.state === 'awake' ? '<div class="stale"><i class="sd wait"></i><span>peer records unread: the stale ones are unknown</span></div>' : '') : x.stale ? '<div class="stale"><i class="sd wait"></i><span>' + x.stale + ' stale peer records, the oldest ' + x.oldest + ' d</span>' + act('settle', x.id, x.id) + '</div>' : '';
      return '<div class="host erow ' + x.state + (x.room === false || x.full ? ' full' : '') + '" id="e-host-' + esc(x.id) + '" data-k="h-' + key(x.id) + '"><div class="hn"><span class="hnm">' + esc(x.id) + '</span><span class="os">' + esc(x.os) + '</span><span class="st ' + st + '">' + esc(x.word) + '</span></div>' + (x.role || x.here ? '<div class="hrole">' + esc(x.role) + (x.here ? (x.role ? ' · ' : '') + 'this host, sampled at the poll' : '') + '</div>' : '') +
        (x.slotsUnread && x.state === 'awake' ? '<div class="note t-wait">run slots unread: its room is unknown, never free</div>' : '<div class="pips" title="' + x.live + ' of ' + x.runs[1] + ' runs' + (x.reserved ? ', ' + x.reserved + ' reserved for a claim' : '') + '">' + pips + '</div>') +
        '<dl class="gl">' + (x.state === 'awake' ? '<dt>load</dt><dd class="' + (L.load_max && x.load != null && x.load > L.load_max * 0.7 ? 't-wait' : '') + near('load') + '">' + (x.load == null ? '—' : x.load.toFixed(2)) + ' <small>/ ' + esc(L.load_max || '—') + '</small></dd>' +
          '<dt>memory free</dt><dd class="' + (L.avail && x.mem != null && x.mem < L.avail * 1.3 ? 't-wait' : '') + near('avail') + '">' + (x.mem == null ? UNREAD : x.mem + ' %') + ' <small>floor ' + esc(L.avail || '—') + '</small></dd>' +
          (x.swap ? '<dt>swap</dt><dd class="' + (L.rate && x.rate > L.rate ? 't-bad' : near('swap') + near('rate')) + '">' + esc(x.swap) + (x.rate ? ' · ' + x.rate + ' <small>MB/s / ' + esc(L.rate || 'no rule') + '</small>' : '') + '</dd>' : '') +
          '<dt>checks</dt><dd>' + checks + '</dd>' : '') +
          '<dt>sampled</dt><dd class="' + (x.age == null || x.age > 30 ? 't-bad' : x.age > 15 ? 't-wait' : '') + '">' + ageWord(x.age) + '</dd></dl>' +
        (x.state === 'awake' && x.room === false ? '<div class="note t-wait">' + esc(x.reason) + '</div>' : x.state === 'awake' && x.room == null ? '<div class="note t-wait">' + esc(x.reason || 'memory unreadable') + ' · dispatch goes ahead here without the rule</div>' : x.state === 'awake' && x.full ? '<div class="note">full: ' + x.live + ' of ' + x.runs[1] + ' runs' + (x.reserved ? ' and ' + x.reserved + ' reserved' : '') + ' · ' + esc(x.reason) + '</div>' : x.note ? '<div class="note">' + esc(x.note) + '</div>' : '') +
        runsBlock + stale +
        '<div class="hf">' + (x.state === 'awake' ? act('limits', x.id, x.id, ' <small>cap ' + esc(L.cap || '—') + ' · floor ' + esc(L.avail || '—') + ' % · load ' + esc(L.load_max || '—') + '</small>') : '') + '</div>' + (V.esheet === x.id ? sheet(x) : '') + '</div>';
    }
    /* ── the Limits sheet (S5): a host's live limits as its own reader read them at its sample, each written through
       `regatta limit set` by the token road; only a changed field is sent, with the value it showed ── */
    function shown(x, lim) {
      var L = x.limits || {}, n = function (v) { return typeof v === 'number' && isFinite(v) ? String(v) : null; };
      if (lim === 'run-cap') return n(L.cap);
      if (lim === 'check-slots') return x.checks && x.checks[2] != null ? n(x.checks[2]) : null;
      if (lim === 'load-max') return n(L.load_max);
      var rules = ['avail', 'swap', 'rate'].filter(function (r) { return n(L[r]) != null; }).map(function (r) { return r + '=' + L[r]; });
      return rules.length ? rules.join(',') : null;
    }
    function sheet(x) {
      var rows = LIMS.map(function (l) {
        var k = 'limits|' + x.id + '|' + x.id + '|' + l[0], w = V.esheetWas || {}, v = l[0] in w ? w[l[0]] : shown(x, l[0]);
        var cell = V.everbs[k] ? rcpt(k) : v == null ? '<span class="t-wait" title="its row carries no reading of it: set it with regatta limit, which reads it first">unread</span>' :
          '<input class="lim mono" data-lim="' + l[0] + '" data-was="' + esc(v) + '" value="' + esc(v) + '" size="' + Math.max(4, v.length + 1) + '" title="' + esc(l[1]) + '">';
        return '<tr data-k="ls-' + key(x.id + '-' + l[0]) + '"><td class="m">' + esc(l[1]) + '<div class="dim">' + esc(l[2]) + '</div></td><td>' + cell + '</td></tr>';
      }).join('');
      return '<div class="esheet" role="group" data-k="sh-' + key(x.id) + '" data-sheet="' + esc(x.id) + '"><div class="gh"><b>Limits on ' + esc(x.id) + '</b><span class="why">as its reader read them at its sample; Save writes each changed one with regatta limit set, which reads the live value first and refuses a change it did not show; live at its next claim, no build</span></div>' +
        '<table class="tbl"><tbody>' + rows + '</tbody></table><div class="eacts"><button type="button" class="btn sm" data-verb="e:sheetclose:' + esc(x.id) + ':' + esc(x.id) + '">Close <span class="k">esc</span></button><button type="button" class="btn sm primary" data-verb="e:sheetsave:' + esc(x.id) + ':' + esc(x.id) + '">Save</button></div></div>';
    }
    function ceilStrip(l) {
      var k = 'ceiling|' + E().here + '|' + l.id;
      if (V.everbs[k]) return '<div class="eceil">' + rcpt(k) + '</div>';
      if (V.eceil !== l.id) return '';
      return '<div class="econfirm eceil" role="group" data-k="ce-' + key(l.id) + '"><span>' + esc(l.id) + '\'s own week ceiling on every host, a line that stands over budgets.json until regatta limit unset: </span><input class="lim mono" data-ceil="' + esc(l.id) + '" value="" placeholder="1–100" size="5" title="week ceiling, %: the executor reads the login\'s line first and names it in the receipt"> % <button type="button" class="btn sm" data-verb="e:ceilclose:-:' + esc(l.id) + '">Not now <span class="k">esc</span></button><button type="button" class="btn sm primary" data-verb="e:ceilsave:' + esc(E().here) + ':' + esc(l.id) + '">Set</button></div>';
    }

    /* ── the two charts (S5), the Hosts tab only: each host's load per core from its row's history, and each login's
       week from the usage log; a host with no history, or a log that did not read, says so, never a line at zero ── */
    var LOAD_S = 8 * 3600;   // the load chart's window: about what a host row's history keeps
    var HUES = ['var(--run)', 'var(--ok)', 'var(--wait)', 'var(--flag)', 'var(--hue-violet)', 'var(--held)', 'var(--bad)'];
    function plot(series, t0, t1, ymax, mark, unit) {
      var W = 560, Hh = 150, L = 34, R = 8, T = 8, B = 20, X = function (t) { return L + (W - L - R) * (t - t0) / Math.max(1, t1 - t0); }, Y = function (v) { return T + (Hh - T - B) * (1 - Math.min(v, ymax) / ymax); };
      var g = '<line x1="' + L + '" y1="' + Y(0) + '" x2="' + (W - R) + '" y2="' + Y(0) + '" stroke="var(--rule)"/>' + [0.5, 1].map(function (f) { return '<text x="' + (L - 4) + '" y="' + (Y(ymax * f) + 3) + '" font-size="10" text-anchor="end" fill="var(--graphite)">' + (Math.round(ymax * f * 10) / 10) + unit + '</text>'; }).join('');
      if (mark != null) g += '<line x1="' + L + '" y1="' + Y(mark) + '" x2="' + (W - R) + '" y2="' + Y(mark) + '" stroke="var(--bad)" stroke-dasharray="3 3"/>';
      // a span past a day says its length (seven whole days apart, two clock times read alike)
      var days = (t1 - t0) / 86400, lab = function (t, i) { return days > 1 ? (i ? 'now' : Math.round(days) + ' d ago') : hhmm(t); };
      g += [t0, t1].map(function (t, i) { return '<text x="' + X(t) + '" y="' + (Hh - 4) + '" font-size="10" text-anchor="' + (i ? 'end' : 'start') + '" fill="var(--graphite)">' + lab(t, i) + '</text>'; }).join('');
      series.forEach(function (s, i) {
        var d = '', pen = false, dots = '', hue = HUES[i % HUES.length];
        s.pts.forEach(function (p, j) {
          if (p[1] == null) { pen = false; return; }
          d += (pen ? 'L' : 'M') + X(p[0]).toFixed(1) + ' ' + Y(p[1]).toFixed(1);
          // a point with no drawn neighbour is a lone M, which strokes nothing: a dot, so a legend's series is seen
          var nb = s.pts[j + 1];
          if (!pen && !(nb && nb[1] != null)) dots += '<circle cx="' + X(p[0]).toFixed(1) + '" cy="' + Y(p[1]).toFixed(1) + '" r="2.5" fill="' + hue + '"/>';
          pen = true;
        });
        if (d) g += '<path d="' + d + '" fill="none" stroke="' + hue + '" stroke-width="1.5"><title>' + esc(s.name) + '</title></path>' + dots;
      });
      return '<svg class="echart" viewBox="0 0 ' + W + ' ' + Hh + '" width="100%" role="img"><title>' + esc(series.map(function (s) { return s.name; }).join(', ')) + '</title>' + g + '</svg>' +
        '<div class="elegend">' + series.map(function (s, i) { return '<span><i style="background:' + HUES[i % HUES.length] + '"></i>' + esc(s.name) + '</span>'; }).join('') + '</div>';
    }
    function charts() {
      var e = E(), now = e.at || Math.round(Date.now() / 1000);
      // the window is the last LOAD_S, never the oldest history's start: a host that stopped sampling a day ago (not yet
      // quiet) would stretch the chart and press every fresh host's hours into its right edge (1069's item 10)
      var withH = [], without = [], old = [], t0 = now - LOAD_S;
      e.hosts.filter(function (x) { return x.group !== 'quiet'; }).forEach(function (x) {
        var all = (x.history || []).filter(function (p) { return Array.isArray(p) && typeof p[0] === 'number'; }).map(function (p) { return [p[0], typeof p[1] === 'number' && isFinite(p[1]) ? p[1] : null]; });
        var pts = all.filter(function (p) { return p[0] >= t0; }), has = function (q) { return q.some(function (p) { return p[1] != null; }); };
        if (has(pts)) withH.push({ name: x.id, pts: pts }); else if (has(all)) old.push(x.id); else without.push(x.id);
      });
      var top = Math.max.apply(null, [1].concat(withH.map(function (s) { return Math.max.apply(null, s.pts.map(function (p) { return p[1] || 0; })); })));
      var load = e.unread.hosts ? '<p class="dim">' + UNREAD + ': the hosts did not read at the poll, so no host\'s history is shown.</p>' : withH.length ? plot(withH, t0, now, Math.ceil(top * 2) / 2, null, '') : '<p class="dim">' + UNREAD + ': no host row carries a history yet.</p>';
      var noH = (!e.unread.hosts && without.length ? '<p class="note t-wait">no history: ' + esc(without.join(', ')) + ' — unread, never idle</p>' : '') +
        (!e.unread.hosts && old.length ? '<p class="note t-wait">no sample in the last ' + Math.round(LOAD_S / 3600) + ' h: ' + esc(old.join(', ')) + '</p>' : '');
      var u = e.usage || { state: 'unread', logins: [], days: 7 }, ut0 = now - u.days * 86400;
      var ser = u.logins.map(function (l) { return { name: (l.plan ? l.plan + ' · ' : '') + l.id, pts: l.points.map(function (p) { return [p[0], p[1]]; }) }; }).filter(function (s) { return s.pts.some(function (p) { return p[1] != null; }); });
      var burn = u.state === 'off' ? '<p class="dim">off: no usage-report on this host, so no login\'s week is drawn.</p>' : u.state !== 'ok' ? '<p class="dim">' + UNREAD + ': the usage log did not read at the poll; the logins\' weeks are unknown here, not zero.</p>' : ser.length ? plot(ser, ut0, now, 100, 90, '%') : '<p class="dim">no plan sample in the last ' + u.days + ' days.</p>';
      return '<section class="sec" id="e-charts" data-k="e-charts"><div class="gh"><h2 class="lbl">Charts</h2><span class="why">each host\'s load per core over its kept samples (about 8 h); each login\'s week over ' + u.days + ' days, the dashed line at 90 % (the finish ceiling budgets.json ships; a login\'s own may differ)</span><span class="sp"></span>' + src('hosts') + src('usage') + '</div>' +
        '<div class="echarts"><div class="ech" data-k="ec-load"><h3 class="lbl">Load per core</h3>' + load + noH + '</div><div class="ech" data-k="ec-burn"><h3 class="lbl">The logins\' week</h3>' + burn + '</div></div></section>';
    }
    function hosts() {
      // the machines that build lead; the CI runners and the quiet hosts follow in their own groups, the quiet folded
      var e = E(), of = function (g) { return e.hosts.filter(function (x) { return x.group === g; }); }, build = of('build'), ci = of('ci'), quiet = of('quiet');
      var body = e.unread.hosts ? '<p class="dim">' + UNREAD + ': <code>hosts --json</code> did not answer at the poll, so no host is shown; none is not the same as unknown.</p>' :
        '<div class="hosts ehosts" data-k="eh-build">' + build.map(hostCard).join('') + '</div>' +
        (ci.length ? '<div class="hgrp" data-k="eh-ci-h"><h3 class="lbl">CI runners <b>' + ci.length + '</b></h3><span class="why">hosts that run CI jobs, apart from the machines that build</span></div><div class="hosts ehosts" data-k="eh-ci">' + ci.map(hostCard).join('') + '</div>' : '') +
        (quiet.length ? '<details class="hgrp quiet" data-k="eh-quiet"' + (V.open && V.open['e-quiet'] ? ' open' : '') + '><summary><h3 class="lbl">Gone quiet <b>' + quiet.length + '</b></h3><span class="why">no sample for over two days; retired with dispatch-queue retire, a host leaves this page</span></summary><div class="hosts ehosts">' + quiet.map(hostCard).join('') + '</div></details>' : '');
      return '<section class="sec" id="e-hosts" data-k="e-hosts"><div class="gh"><h2 class="lbl">Hosts <b>' + (e.unread.hosts ? '?' : build.length + ci.length) + '</b></h2><span class="why">each host\'s room against the rule that refuses it (full is its cap, no room is headroom\'s memory rule); a run with the login it got; End and Limits (dashed) only by the token road</span><span class="sp"></span>' + src('hosts') + '</div>' + body + '</section>';
    }

    /* ── the queue: why each entry waits, and what the owner can do about it ── */
    function queueHealth(e) {
      var h = e.queueHealth;
      if (!h || h.unread) return '<p class="opsline t-wait">Queue health unread; put, done, parked and eaten unknown.</p>';
      var a = h.activity || {}, audit = h.audit, jobs = h.jobs || {}, known = function (v) { return typeof v === 'number' ? v : '?'; };
      var eaten = !audit || audit.uncertain ? 'unknown (audit unread, stale or cached)' : audit.findings === 0 ? '0' : 'unknown (' + known(audit.findings) + ' audit findings)';
      var line = 'Last 24 h: put ' + known(a.put) + ', done ' + known(a.done) + '; parked now ' + known(jobs.parked) + '; eaten ' + eaten;
      var breakers = (h.breakers || []).map(function (b) { return '<li>' + esc(b.host + ' · ' + b.kind + ': ' + b.state) + ' · trips ' + known(b.trips) + (b.until ? ' · cool-down until ' + esc(hhmm(b.until)) : '') + '</li>'; }).join('');
      return '<div data-k="queue-health"><p class="opsline">' + esc(line) + (h.cached ? ' · queue from this host\'s last fetch' : '') + (audit && typeof audit.at === 'number' ? ' · audit sampled ' + ageH(Math.max(0, (e.at - audit.at) / 3600)) + ' ago' : audit ? ' · audit time unread' : '') + '</p>' +
        '<details><summary>Breakers (' + (h.breakers || []).length + ')</summary><ul>' + (breakers || '<li>All closed; none tripped.</li>') + '</ul></details></div>';
    }

    function queue() {
      var e = E(), prio = { force: 'bad', high: 'wait', normal: 'park', low: 'park' };
      var rows = e.queue.map(function (q) {
        var rt = [];
        if (q.finish) rt.push('<span class="rt need" title="a finish: a landing\'s fleet entry; never pinned from here">finish</span>');
        if (q.pin && q.pinKind === 'held') rt.push('<span class="rt hard held" title="held here: ' + esc(q.held || 'the host holds what the step needs') + ' — no Unpin: the pin lifts when the step\'s run ends">held on ' + esc(q.pin) + '</span>');
        else if (q.pin && q.pinKind === 'typed') rt.push('<span class="rt hard" title="--pin: a typed pin' + (q.by ? ', by session ' + esc(q.by) : '') + (q.pinWhy ? ' (' + esc(q.pinWhy) + ')' : '') + (q.pinLogin ? '; removing this host pin keeps its named login constraint' : '') + '; only this host may claim it">--pin ' + esc(q.pin) + (q.pinLogin ? ' · its login' : '') + '</span>');
        else if (q.pin && q.pinKind === 'login') rt.push('<span class="rt hard" title="a legacy host pin for a named login; removing this host pin keeps the login constraint">pinned ' + esc(q.pin) + ' · its login</span>');
        else if (q.pin) rt.push('<span class="rt hard" title="pinned; the row carries no pin_kind (S4 adds it), so typed and held cannot be told apart and no Unpin is offered">pinned ' + esc(q.pin) + ' · kind unread</span>');
        if (q.on) rt.push('<span class="rt soft" title="--on: a preference; any eligible host claims it after one sweep' + (q.released ? ' — released: its host found no room' : '') + '">--on ' + esc(q.on) + (q.released ? ' · released' : ' · soft') + '</span>');
        if (q.needs) rt.push('<span class="rt need" title="--needs: eligibility, not a pin">needs ' + esc(q.needs) + '</span>');
        // a relayed entry (ask-resume-road S1): no host claims it until the skipper's answer starts the branch again
        if (q.relayed) rt.unshift('<span class="rt any" title="its run relayed an ask; no host claims it until the answer">no host: waits for an answer</span>');
        // a parked ledger job (queue-no-eat S3): no host claims it until its landing, an answer or a person's --person
        // (built work, park-prevention S5: its landing, an answer or a person's --replace)
        if (q.built) rt.unshift('<span class="rt any" title="built: no host claims it; its landing takes it, or a person\'s --replace builds it again">no host: built</span>');
        else if (q.parked) rt.unshift('<span class="rt any" title="parked: no host claims it until its landing, an answer or a person\'s --person">no host: parked</span>');
        if (q.landing || q.uncertain) rt.unshift('<span class="rt any">no new claim: ' + (q.landing ? 'landing proof pending' : 'uncertain holder') + '</span>');
        if (!rt.length) rt.push('<span class="rt any">any host</span>');
        // a model or login reason narrows which builder or login runs it, not where: after "any host" is decided
        if (q.modelWhy) rt.push('<span class="rt hard" title="' + esc(q.modelWhy) + '">model pin</span>');
        if (q.accountWhy) rt.push('<span class="rt hard" title="' + esc(q.accountWhy) + '">login pin</span>');
        var host = q.runningOn || q.pin || q.on || e.here, ck = function (k) { return k + '|' + (k === 'pin' || k === 'kick' ? e.here : host) + '|' + q.qid; };
        var acts = q.acts.map(function (k) { return k === 'watch' ? '<button type="button" class="btn sm ghost" data-k="b-watch-' + key(q.qid) + '" data-verb="e:watch:' + esc(host) + ':' + esc(q.qid) + '" title="the run\'s record on its host">Watch</button>' : act(k, k === 'pin' || k === 'kick' ? e.here : host, q.qid); }).join('');
        var conf = q.acts.map(function (k) { return confirmStrip(ck(k)); }).join('');
        var stepTxt = q.step.indexOf((q.ship || q.repo) + ' ') === 0 ? q.step.slice((q.ship || q.repo).length + 1) : q.step;
        return '<tr class="erow" data-k="q-' + key(q.qid) + '"><td><div class="qstep">' + ship(q.ship, q.repo) + '<span class="mono">' + esc(stepTxt) + '</span></div>' + (q.why ? '<div class="qwhy">' + esc(q.why) + '</div>' : '') + '<div class="rts inrow">' + rt.join('') + '</div></td>' +
          '<td><span class="st ' + (prio[q.prio] || 'park') + ' nodot">' + esc(q.prio) + '</span></td><td><div class="rts">' + rt.join('') + '</div></td><td class="m">' + (q.after ? esc(q.after) : '—') + '</td><td class="m r ' + (q.age >= 12 * 60 && !q.relayed && !q.parked ? 't-bad' : '') + '">' + ageH(q.age / 60) + '</td>' +
          '<td><span class="st ' + q.tone + '">' + esc(q.state) + '</span></td><td class="acts-td"><div class="eacts">' + acts + '</div>' + conf + '</td></tr>';
      }).join('');
      var body = e.queueUnknown ? '<p class="dim">' + UNREAD + ': ' + (e.unread.hosts ? 'the hosts did not read at the poll' : e.queueUnreadable ? 'the queue ref did not read' : e.fenceUnreadable ? 'the registry did not read, so every entry was dropped' : 'the guarded list did not read, so every entry was hidden') + '; the queue is unknown here, not empty.</p>' :
        e.queue.length ? '<div class="tblw"><table class="tbl queue equeue"><thead><tr><th>Step</th><th>Priority</th><th>May run on</th><th>After</th><th>Age</th><th>State</th><th>Actions</th></tr></thead><tbody>' + rows + '</tbody></table></div>' : '<p class="dim">The fleet queue is empty.</p>';
      return '<section class="sec" id="e-queue" data-k="e-queue"><div class="gh"><h2 class="lbl">The fleet queue <b>' + (e.queueUnknown ? '?' : e.queue.length) + '</b></h2><span class="why">' + (e.queueUnknown ? '' : e.queued.length + ' wait, ' + e.claimed.length + ' claimed; ') + 'who can claim now, and why not; Kick and Settle from any road; Pin, Unpin, Raise, Cancel and End (dashed) only by the token road</span><span class="sp"></span>' + src('queue') + '</div>' + queueHealth(e) + body +
        '<p class="opsline">' + (e.dropped && !e.fenceUnreadable && !e.guardUnread ? '<b>' + e.dropped + '</b> not shown (ended finishes, done jobs, a scope\'s own store, confidential scopes or guarded repos), counted only · ' : '') + (e.localOnly ? '<span class="t-wait"><b>' + e.localOnly + '</b> queued on one host alone, in a confidential scope\'s local folder (dispatch --queue on that host says why: no shared queue yet, or one the next sweep moves it into, or held there)</span> · ' : '') + 'the fleet store; a scope\'s own queue never leaves its berths' + (e.fenceUnreadable ? ' · <span class="t-bad">the registry did not read: every entry dropped</span>' : '') + '</p></section>';
    }

    /* ── the logins' standing and the CI budgets ── */
    function logins() {
      var e = E();
      var rows = e.ops.logins.map(function (l) {
        var host = e.here, acts = (l.parked ? act('unpark', host, l.id) : act('park', host, l.id)) + (V.everbs['ceiling|' + host + '|' + l.id] ? '' : act('ceiling', host, l.id));
        return '<tr class="erow" data-k="l-' + key(l.id) + '"><td class="m"><b>' + esc(l.id) + '</b>' + (l.primary ? ' <span class="dim">primary</span>' : '') + (l.plan ? '<div class="dim">' + esc(l.plan) + '</div>' : '') + '</td>' +
          '<td>' + (l.week == null ? '<span class="dim">—</span>' : '<div class="mm">' + sbar(l.week, l.word === 'week spent' ? 'bad' : l.tone === 'ok' || l.tone === 'park' ? 'ok' : 'wait', 90, 'the week ceiling, 90 %') + '<span class="mono">' + l.week + ' %</span></div>') + '</td>' +
          '<td>' + (l.five == null ? '<span class="dim">—</span>' : '<div class="mm">' + sbar(l.five, l.five >= 80 ? 'bad' : 'run', l.pace) + '<span class="mono">' + l.five + ' %</span></div>' + (l.pace != null ? '<div class="qwhy nowrap">pace ' + l.pace + ' %' + (l.resets ? ' · resets ' + hhmm(l.resets) : '') + '</div>' : l.resets ? '<div class="qwhy">resets ' + hhmm(l.resets) + '</div>' : '')) + '</td>' +
          '<td><span class="st ' + l.tone + '">' + esc(l.word) + '</span>' + (l.why ? '<div class="qwhy">' + esc(l.why) + '</div>' : '') + '</td><td class="acts-td"><div class="eacts">' + acts + '</div>' + ceilStrip(l) + '</td></tr>';
      }).join('');
      var cib = e.ops.ci_budgets.map(function (b) {
        if (b.unread) return '<div class="kpi" data-k="ci-' + key(b.name) + '"><div class="kl">CI · ' + esc(b.name) + (b.provider ? ' <small>' + esc(b.provider) + '</small>' : '') + '</div><div class="kv"><small>unread</small></div>' + bar(0, 'wait') + '<div class="ks"><span class="t-wait">' + esc(b.state) + ': ' + esc(b.unread) + '</span></div></div>';
        var al = b.level && b.level !== 'ok';
        return '<div class="kpi" data-k="ci-' + key(b.name) + '"><div class="kl">CI · ' + esc(b.name) + (b.provider ? ' <small>' + esc(b.provider) + '</small>' : '') + '</div><div class="kv">' + (b.share == null ? '<small>no cap</small>' : b.share + ' <small>% of the month</small>') + '</div>' + bar(b.share || 0, al ? 'bad' : 'ok', 100 - b.reserve) + '<div class="ks">' + b.used.toLocaleString('en-US') + (b.cap != null ? ' of ' + b.cap.toLocaleString('en-US') : '') + ' ' + esc(b.unit) + ' · ' + (al ? '<span class="t-bad">' + esc(b.levelWhy) + (b.issue ? ' · issue #' + b.issue : '') + '</span>' : '<span class="t-ok">' + esc(b.levelWhy) + '</span>') + (b.week != null ? ' · week ' + b.week + ' % of its ' + b.weekCap.toLocaleString('en-US') : '') + '</div></div>';
      }).join('');
      var table = e.unread.hosts ? '<p class="dim">' + UNREAD + ': the logins came with the hosts, which did not read at the poll.</p>' : '<div class="tblw"><table class="tbl logins elogins"><thead><tr><th>Login</th><th>Week</th><th>Five hours</th><th>Standing</th><th>Actions</th></tr></thead><tbody>' + rows + '</tbody></table></div>';
      return '<section class="sec" id="e-logins" data-k="e-logins"><div class="gh"><h2 class="lbl">Logins and CI <b>' + (e.unread.hosts ? '?' : e.ops.logins.length) + '</b></h2><span class="why">each login\'s five hours against its pace mark and its week against the ceiling, in account\'s own words; each CI budget against its reserve and week share; Park and Ceiling by the token road</span><span class="sp"></span>' + src('logins') + src('ci') + '</div><div class="standing">' +
        table + '<div class="cib">' + (cib || '<p class="dim">' + esc(e.sources.ci.off || e.sources.ci.unread ? e.sources.ci.live : 'no budget in this sample') + '</p>') + '</div></div></section>';
    }

    /* ── Intake: kind and number; a contact is a stranger's text and never shows ── */
    function intake() {
      var e = E();
      var rows = e.intake.map(function (x, i) {
        var tone = x.alarm ? 'bad' : x.kind === 'contact' ? 'flag' : 'park';
        return '<tr data-k="i-' + key(x.repo + '#' + (x.n == null ? 'i' + i : x.n)) + '"><td><span class="st ' + tone + '">' + (x.alarm ? 'alarm · ' : '') + esc(x.kind) + '</span></td><td>' + (x.n == null ? '<span class="dim">' + esc(x.repo) + '</span>' : '<span class="mono">' + esc(x.repo) + ' #' + x.n + '</span>') + '</td><td class="m">' + esc(x.author) + '</td><td class="m">' + (x.mentions ? '<span class="t-bad">you</span>' : 'nobody') + '</td><td class="m r">' + ageH(x.age) + '</td></tr>';
      }).join('');
      var hidden = e.intakeGuarded ? '<p class="opsline"><b>' + e.intakeGuarded + '</b> in confidential scopes or guarded repos, counted only (their alarms among the alarms)</p>' : '';
      var body = e.unread.intake ? '<p class="dim">' + UNREAD + ': ' + esc(e.sources.intake.live) + '.</p>' : e.intake.length ? '<div class="tblw"><table class="tbl intake eintake"><thead><tr><th>Kind</th><th>Issue</th><th>From</th><th>Mentions</th><th>Age</th></tr></thead><tbody>' + rows + '</tbody></table></div>' : '<p class="dim">' + esc(e.sources.intake.off ? e.sources.intake.live : 'no open issue in the fleet\'s intake') + '</p>';
      return '<section class="sec" id="e-intake" data-k="e-intake"><div class="gh"><h2 class="lbl">Intake <b>' + (e.unread.intake ? '?' : e.intake.length + e.intakeGuarded) + '</b></h2><span class="why">kind and number only: a contact is a stranger\'s text, and never shows here; alarms and contacts mention you, bugs nobody</span><span class="sp"></span>' + src('intake') + '</div>' + body + hidden + '</section>';
    }

    /* ── a click on an envelope: one sends, confirm asks first, verified (and token-only) is refused off the token road
       before anything is sent; the rest go to `helm act` by the page's road, the receipt in the button's place ── */
    function verb(kind, host, target, el) {
      var k = kind + '|' + host + '|' + target;
      if (kind === 'sec') { V.esec = target; leave(); ctx.render(); ctx.url(); return; }
      if (kind === 'cancelconfirm') { V.econfirm = null; ctx.render(); return; }
      if (kind === 'ok') { var c = V.econfirm; V.econfirm = null; if (c) send(c.kind, c.host, c.target, c.kind === 'pin' ? { why: PIN_WHY } : {}); return; }
      if (kind === 'clear') {
        var ck = el && el.getAttribute && el.getAttribute('data-clear'), cr = ck && rcOf(ck), cx = ck && V.everbs[ck];
        // a Limits field written (done, or this host's part of a partial) shows the value it wrote, never the one the sheet
        // opened with, which the executor's read-first would refuse at the next Save
        if (cr && /^(done|partial)$/.test(cr.state) && /^limits\|/.test(ck) && V.esheetWas && cx && cx.value != null) V.esheetWas[ck.split('|')[3]] = String(cx.value);
        if (ck) delete V.everbs[ck]; ctx.render(); return;
      }
      if (kind === 'sheetclose') { closeSheet(); ctx.render(); return; }
      if (kind === 'sheetsave') { saveSheet(host); return; }
      if (kind === 'ceilclose') { closeCeil(); ctx.render(); return; }
      if (kind === 'ceilsave') { saveCeil(host, target); return; }
      if (kind === 'watch') { ctx.toast('The run\'s record is on ' + host + ': dispatch-rc status there names it'); return; }
      if (!KIND[kind]) return;
      if (locked(kind)) { ctx.toast(word(kind) + ' needs the token road: a press is an unattended caller, which the verb refuses before it runs'); return; }
      if (!EXEC[kind]) { ctx.toast(word(kind) + ' is not sent: no verb of the executor runs it yet (' + VERB[kind] + ' by hand)'); return; }
      if (kind === 'limits') { openSheet(host); return; }
      // a toggle that closes, or one that moves to another login, resets the open field first: a changed input keeps
      // its node through the shell's reconcile, and its Set would stay live (1069's item 2)
      if (kind === 'ceiling') { var was = V.eceil; if (was) closeCeil(); V.eceil = was === target ? null : target; ctx.render(); return; }
      if (KIND[kind] === 'confirm') { V.econfirm = { key: k, kind: kind, host: host, target: target }; ctx.render(); return; }
      send(kind, host, target, {});
    }
    // one envelope per press, its receipt kept under the button's key; `more` carries a sheet field's limit, value and was
    function send(kind, host, target, more, k) {
      var env = Object.assign({ kind: kind, host: host, target: target, key: 'engine:' + kind + ':' + host + ':' + target + (more.limit ? ':' + more.limit : '') }, more);
      var sent = ctx.send ? ctx.send([env]) : null;
      V.everbs[k || (kind + '|' + host + '|' + target)] = sent && sent[0] ? { id: sent[0].id, at: Date.now() / 1000, value: more.value } : 'this page has no road';
      ctx.render();
      return sent && sent[0];
    }
    function root() { return typeof document !== 'undefined' ? document : null; }
    // an edited field keeps its node through a render (the shell's reconcile holds a changed input), so a field read,
    // a Close and an Escape put each back to what it showed: no edit outlives its sheet, none is sent twice
    function reset(sel) { var d = root(); ((d && d.querySelectorAll) ? d.querySelectorAll(sel) : []).forEach(function (i) { i.value = i.defaultValue; if (d.activeElement === i && i.blur) i.blur(); }); }
    function openSheet(host) {
      if (V.esheet === host) { closeSheet(); ctx.render(); return; }
      closeSheet();   // an old host's focus or draft must not survive reconciliation with a new host's baseline
      var x = E().hosts.filter(function (h) { return h.id === host; })[0];
      V.esheetWas = {}; if (x) LIMS.forEach(function (l) { var v = shown(x, l[0]); if (v != null) V.esheetWas[l[0]] = v; });
      V.esheet = host;
      if (!on('hosts')) { V.esec = 'hosts'; ctx.url(); }
      ctx.render();
      var d = root(), el = d && d.getElementById && d.getElementById('e-host-' + host);
      if (el && el.scrollIntoView) el.scrollIntoView({ block: 'nearest' });
    }
    function closeSheet() { reset('[data-sheet] input[data-lim]'); V.esheet = null; V.esheetWas = null; }
    function closeCeil() { reset('input[data-ceil]'); V.eceil = null; }
    // a section or view left (the shell's tab and view changes call it, ALL for a view): the shell keeps a node holding
    // a changed input even when its section is no longer drawn, so the sheet or Ceiling it belongs to is closed and its
    // field reset, never left drawn under the new tab or view with a live Save or Set (1069's item 2)
    function leave(all) {
      if (V.esheet && (all || !on('hosts'))) closeSheet();
      if (V.eceil && (all || !on('logins'))) closeCeil();
      if (all) V.econfirm = null;
    }
    // every changed field of one Save goes in one send: one POST, one drain for them all, never a drain per field
    // queued on the board's lock behind the others past the POST's own bound
    function saveSheet(host) {
      if (locked('limits')) return;
      var d = root(), box = d && d.querySelector('[data-sheet="' + host + '"]'), envs = [], keys = [];
      (box ? box.querySelectorAll('input[data-lim]') : []).forEach(function (i) {
        var v = String(i.value || '').trim(), was = i.getAttribute('data-was') || '', lim = i.getAttribute('data-lim');
        if (!v || v === was) return;   // an empty field is never an unset, and an unchanged one is never sent
        i.value = i.defaultValue;
        envs.push({ kind: 'limits', host: host, target: host, key: 'engine:limits:' + host + ':' + host + ':' + lim, limit: lim, value: v, was: was });
        keys.push('limits|' + host + '|' + host + '|' + lim);
      });
      if (!envs.length) { ctx.toast('Nothing changed on ' + host + ': no limit sent'); return; }
      var sent = ctx.send ? ctx.send(envs) : null, at = Date.now() / 1000;
      keys.forEach(function (k, n) { V.everbs[k] = sent && sent[n] ? { id: sent[n].id, at: at, value: envs[n].value } : 'this page has no road'; });
      ctx.render();
    }
    function saveCeil(host, login) {
      if (locked('ceiling')) return;
      var d = root(), i = d && d.querySelector('input[data-ceil="' + login + '"]'), v = i ? String(i.value || '').trim() : '';
      if (!/^\d{1,3}$/.test(v) || +v < 1 || +v > 100) { ctx.toast('A ceiling is a whole percent, 1 to 100'); return; }
      closeCeil();
      send('ceiling', host, login, { value: v });
    }
    // the control holding focus closes first: Limits and a Ceiling can be open at once, and an Escape typed in the
    // Ceiling's field must not close the sheet and leave the field's draft and focus behind; with no focused control
    // the order is the confirm, the sheet, the Ceiling
    function escape(el) {
      var at = el && el.closest ? (el.closest('.eceil') ? 'ceil' : el.closest('[data-sheet]') ? 'sheet' : '') : '';
      if (at === 'ceil' && V.eceil) closeCeil();
      else if (at === 'sheet' && V.esheet) closeSheet();
      else if (V.econfirm) V.econfirm = null; else if (V.esheet) closeSheet(); else if (V.eceil) closeCeil(); else return false;
      ctx.render(); return true;
    }

    function html() {
      return '<div class="eroom" data-k="eroom">' + tabs() + (V.esec === 'all' ? capacity() : '') + (on('needs') ? needs() : '') + (on('hosts') ? hosts() : '') + (V.esec === 'hosts' ? charts() : '') + (on('queue') ? queue() : '') + (on('logins') ? logins() : '') + (on('intake') ? intake() : '') + '</div>';
    }
    return { html: html, head: head, verb: verb, escape: escape, leave: leave, road: road };
  };
})(typeof window !== 'undefined' ? window : this);
