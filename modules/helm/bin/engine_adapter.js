/* engine_adapter.js — the Engine room's adapter (docs/engine-room-2026-11-02.md S3, "The binding"): helm's poll hands
   the page engine.json (helm_render.engine_state(): lighthouse's `hosts --json`, `ops status --json` and
   `ops intake --json`, the config dir's ci-budgets.json and the log dir's ci-budget-alarms.json, each through the
   page's field allowlist, each with its own `at` and read state under `sources`), and this pure function maps those
   five documents onto what the Engine room draws, and the counts the shell shows beside it (the view's badge, the
   watch list, Fleet's pointer line). Pure: (src, now) → engine; no DOM; never throws on a document the real tool can
   print (an unread budget, a null row, a null runs list, a row that does not parse, a source that did not read:
   tests/engine_proof.js). Built from the prototype's adapter.js (docs/engine-room-2026-11-02/prototype/), which was
   proven on the same shapes.
   Every text that reaches the page is a name or a number from the sources, or a fixed word of this file's: a topic, a
   registry key, a login's label, headroom's reason and account's judge line as `hosts` scrubbed them. A `why` the desk
   prints never reaches here: the allowlist drops it and the chip says a fixed word.
   A source that did not read is unread, never zero (reviews.md finding 10): `E.unread.<source>` is true, its counts are
   null, and the view says `unread` where a number would stand. A source with no desk on this host is `off`.
   In the real shapes:
     a row's slots.busy counts the queue's reservations (dispatch --slots), so the live runs are busy − reserved;
     headroom judges memory, battery and disk, never the cap, so a host at its cap reads `room: true`; `room: null` is a memory
     that did not read; `runs: null` with fence.runs_unread is unknown, never none; `features`
     is S4's (absent: unknown; an older row's `checks`, the check slots gone since 2026-12-22, is passed over); an entry's needs is a list,
     refused_by {host: at}; pin_kind, pinned_why, by and pin_login are S4's too (absent: a pin whose kind the
     page cannot tell, so no Unpin); `records.stale` null is unknown, never 0; a budget whose state is not ok has no
     numbers; the week share, reserve and margin live in ci-budgets.json and the alarm level is budget_level()'s
     arithmetic (ops), its issue in ci-budget-alarms.json.
   The pins: Unpin for a known host pin, independently of `pin_login` (2026-11-11); a held pin (pinned_why) lifts when its run
   ends; a Pin is a typed pin, and the run's own --next inherits it. A finish (kind `finish`, a fleet entry since
   finish-as-task) is never pinned from here and every pinned finish is held, so a finish gets no Pin and Unpin only
   where it has no host and a preference (Unpin then drops the preference). */
(function (root) {
  'use strict';
  function ADAPT(src, now) {
    src = src && typeof src === 'object' ? src : {};
    var SRCS = src.sources && typeof src.sources === 'object' ? src.sources : null;
    // a source's read state: the envelope's word where the poll wrote one, else present or not (the prototype's fixtures)
    var state = function (k) { var s = SRCS && SRCS[k]; if (s && typeof s === 'object' && typeof s.state === 'string') return s.state; return src[k] && typeof src[k] === 'object' ? 'ok' : 'unread'; };
    var srcAt = function (k) { var s = SRCS && SRCS[k]; return s && typeof s.at === 'number' && isFinite(s.at) ? s.at : null; };
    var unread = { hosts: state('hosts') !== 'ok', ops: state('ops') === 'unread', budgets: state('budgets') === 'unread', alarms: state('alarms') === 'unread', intake: state('intake') === 'unread' };
    var off = { hosts: state('hosts') === 'off', ops: state('ops') === 'off', intake: state('intake') === 'off' };
    var H = !unread.hosts && src.hosts && typeof src.hosts === 'object' ? src.hosts : { at: null, here: '', hosts: {}, queue: {}, logins: [] };
    var O = src.ops && typeof src.ops === 'object' ? src.ops : { row: null }, B = src.budgets && typeof src.budgets === 'object' ? src.budgets : {};
    var AL = src.alarms && typeof src.alarms === 'object' ? src.alarms : {}, I = src.intake && typeof src.intake === 'object' ? src.intake : { open: [] };
    var num = function (v) { return typeof v === 'number' && isFinite(v) ? v : null; };
    var mins = function (t) { return num(t) == null ? null : Math.max(0, Math.round((now - t) / 60)); };
    var last = function (s) { return String(s || '').split('/').pop(); };   // a repo as owner/repo: its last part only
    var topicStep = function (topic) {   // 'lease-renewal-s6' → ship 'lease-renewal', step 'S6'; 'fleet-queue-s5-fix' → 'S5 fix'
      var m = String(topic).match(/^(.*?)-s(\d+)(?:-(.*))?$/), l = String(topic).match(/^(.*?)-land$/);
      return m ? { ship: m[1], step: 'S' + m[2] + (m[3] ? ' ' + m[3] : '') } : l ? { ship: l[1], step: 'landing' } : { ship: null, step: String(topic) };
    };
    var STALE = 30;   // min: a row older than this, when the poll read it, reads unread
    // min: a row older than this has gone quiet (board-fixes, 2026-11-14: five hosts dead for 104 h led the room). It
    // leaves the Hosts list's lead for a folded group, and Needs a hand counts the quiet ones in one line, with the
    // verb that takes a dead host off the page (`dispatch-queue retire`: a retired host's row never reaches here)
    var QUIET = 48 * 60;
    // a row's staleness is judged at the document's own time, never the viewer's: the deployed page keeps one document
    // up to an hour while the fleet is unchanged (board_sig), and every row would turn unread at 30 min (round-1 review)
    var docAt = srcAt('hosts') != null ? srcAt('hosts') : num(H.at) != null ? H.at : num(src.at) != null ? src.at : now;

    /* the ops row (the desk's), null where no desk has run on this host or its row did not read */
    var row = O && O.row && typeof O.row === 'object' ? O.row : null;
    var opsAge = row ? (num(row.as_of) != null ? mins(row.as_of) : num(O.age_s) != null ? Math.round(O.age_s / 60) : null) : null;   // the viewer's clock: a deployed document stands up to an hour
    var opsHost = row ? row.host : null;

    /* hosts: a card each. Three different things kept apart: unread (no sample for 30 min, or a row that does not
       parse), full (every slot taken, reservations counted), no room (headroom's memory, battery and disk rules), room ? (memory unread) */
    var hosts = Object.keys(H.hosts && typeof H.hosts === 'object' ? H.hosts : {}).sort().map(function (name) {
      var r = H.hosts[name];
      if (!r || typeof r !== 'object' || r.no_sample || num(r.at) == null) {
        return { id: name, os: '', role: '', here: false, source: 'ref', ci: !!(r && r.ci === true), builder: !!(r && r.builder === true), quiet: false, state: 'unread', word: 'unread', runs: [0, 0], live: 0, reserved: 0, features: null, load: null, mem: null, swap: '', rate: 0, age: null,
          note: 'no sample: ' + (r && typeof r.no_sample === 'string' ? r.no_sample : 'its row does not read'), room: null, reason: '', near: [], limits: {}, runsList: [], runsUnread: true, unreadable: false, confined: 0, stale: 0, oldest: 0, history: [] };
      }
      var age = mins(r.at), stale = docAt - r.at > STALE * 60;   // engine_sig's rule exactly: seconds, no rounding
      var obj = function (v) { return v && typeof v === 'object' ? v : {}; };
      var lim = obj(r.limits), hr = obj(r.headroom), mem = obj(r.mem), sl = obj(r.slots), fn = obj(r.fence);
      // a slot count that did not read (hosts writes null when dispatch --slots or the reservations fail) is unknown,
      // never 0: the host's word says so and the capacity row leaves it out, said
      var slotsUnread = num(sl.cap) == null || num(sl.busy) == null || num(sl.reserved) == null;
      var cap = num(sl.cap) || 0, busy = num(sl.busy) || 0, reserved = num(sl.reserved) || 0, live = slotsUnread ? 0 : Math.max(0, busy - reserved);
      // the last slot of a small cap is kept for a high or force entry (dispatch-queue's high_slot_full, on the threshold
      // the host published; a builder's row names no Mac total, so it is never judged by it)
      var kept = !slotsUnread && r.builder !== true && cap >= 2 && cap < (num(lim.high_slot_below) || 0) && busy === cap - 1;
      var full = !slotsUnread && busy >= cap, paused = !slotsUnread && cap === 0, room = hr.room === true ? true : hr.room === false ? false : null;
      var swapGb = num(mem.swap_gb), swapT = num(mem.swap_total_gb);
      var swap = swapGb == null ? '' : swapT ? swapGb + ' of ' + swapT + ' GB' : swapGb + ' GB';
      var runs = Array.isArray(r.runs) ? r.runs : null;
      var rec = r.records && typeof r.records === 'object' ? r.records : null;
      return {
        id: name, os: typeof r.os === 'string' ? r.os : '', role: typeof r.role === 'string' ? r.role : '', here: r.source === 'here', source: r.source || 'ref',
        ci: r.ci === true, builder: r.builder === true, quiet: stale && r.source !== 'here' && (docAt - r.at) > QUIET * 60,
        state: stale ? 'unread' : 'awake',
        word: stale ? 'unread' : paused ? 'paused' : room === false ? 'no room' : full ? 'full' : room == null || slotsUnread ? 'room ?' : 'room',
        runs: [busy, cap], live: live, reserved: slotsUnread ? 0 : reserved, slotsUnread: slotsUnread,
        features: Array.isArray(r.features) ? r.features.filter(function (f) { return typeof f === 'string'; }) : null,
        loginHolds: obj(r.login_holds),   // {entry: why}: no login has room there, though a slot may be free (queue-root-cause S4)
        load: r.load ? num(r.load.per_core_5m) : null, mem: num(mem.avail), swap: swap, rate: num(mem.rate) || 0,
        age: age, note: stale ? 'no sample for ' + (age < 120 ? age + ' min' : Math.round(age / 60) + ' h') + (r.role ? ' · the ' + r.role : '') : '',
        room: room, full: full, paused: paused, kept: kept, reason: typeof hr.reason === 'string' ? hr.reason : '', near: Array.isArray(hr.near) ? hr.near : [], limits: lim,
        runsList: (runs || []).filter(function (x) { return x && typeof x === 'object'; }).map(function (x) { var ts = topicStep(x.topic); return { topic: String(x.topic || '?'), ship: ts.ship, step: ts.step, repo: last(x.repo), login: typeof x.login === 'string' ? x.login : null, state: x.state || 'busy', prio: x.prio || null, since: num(x.started) > 0 ? mins(x.started) : null }; }),
        runsUnread: runs === null || !!fn.unreadable, unreadable: !!fn.unreadable, noRc: !!fn.runs_unread || (runs === null && !fn.unreadable), confined: num(fn.confined) || 0,
        // a record count that did not read is unknown (null), never 0 (S4: `records.stale` null with a note)
        stale: rec ? num(rec.stale) : null, oldest: rec ? num(rec.oldest_days) || 0 : 0,
        history: Array.isArray(r.history) ? r.history : []
      };
    });
    // the machines that build first (this host leading them), then the CI runners, then the quiet ones (board-fixes)
    hosts.forEach(function (x) { x.group = x.quiet ? 'quiet' : x.ci ? 'ci' : 'build'; });
    var GROUP = { build: 0, ci: 1, quiet: 2 };
    hosts.sort(function (a, b) { return GROUP[a.group] - GROUP[b.group] || (b.here ? 1 : 0) - (a.here ? 1 : 0) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0); });
    var byHost = {}; hosts.forEach(function (x) { byHost[x.id] = x; });
    var awake = hosts.filter(function (x) { return x.state === 'awake'; });
    var KEPT = 'last slot kept for a high or force entry';
    var withRoom = awake.filter(function (x) { return x.room !== false && !x.full && !x.slotsUnread; });
    var counted = awake.filter(function (x) { return !x.slotsUnread; });
    var featured = awake.filter(function (x) { return x.features; });

    /* the queue: the fleet store, each entry with why it waits and a tone the eye reads first */
    var Q = H.queue && typeof H.queue === 'object' ? H.queue : {};
    var START_MAX = 180 * 86400;
    var shipBegan = function (e) {
      var own = num(e.queued_at) || 0, at = num(e.ship_at);
      if (at != null && Math.floor(at) === at && at > Math.max(0, now - START_MAX) && at <= now) return Math.min(own || at, at);
      return own;
    };
    var queueOrder = {};
    var queue = (Array.isArray(Q.entries) ? Q.entries : []).filter(function (e) { return e && typeof e === 'object'; }).map(function (e) {
      var ts = topicStep(e.topic), store = String(e.qid || '').split(':')[0], pin = e.host || null, finish = e.kind === 'finish';
            // a finish with a host is held whatever its pin_kind (S4's rule: the ladder or held_here pinned it, never a person)
      // a diverged copy's hold whatever the pin's kind: a scoped --pin here can carry it, and no host claims it (the landing review)
      var div = typeof e.pinned_why === 'string' && e.pinned_why.indexOf('diverged work:') === 0;
      var held = (!!e.pinned_why && !e.pin_kind) || (finish && !!pin) || div;
      var pinWhy = typeof e.pin_why === 'string' && e.pin_why ? e.pin_why : null;
      // queue-no-eat S3: `keep` is built in (dispatch-queue's keep_needs adds it to every ledger put once protocol 3 is on,
      // and no host's features row lists a built-in), so it is no need a person reads: it never reaches the chip or the meets check
      var needs = (Array.isArray(e.needs) ? e.needs : []).filter(function (n) { return n !== 'keep'; });
      var q = { qid: String(e.qid || ''), store: store, finish: finish, prio: e.priority || 'normal', kind: e.kind || 'step',
        step: (ts.ship || last(e.repo)) + ' ' + ts.step, ship: ts.ship, repo: last(e.repo),
        on: e.state === 'relayed' || e.state === 'parked' ? null : (e.prefer || null), released: num(e.prefer_off) != null, pin: pin, held: held ? String(e.pinned_why || 'a finish is held where its landing must run') : null,
        pinKind: pin ? (held ? 'held' : e.pin_kind === 'typed' || e.pin_kind === 'login' ? e.pin_kind : null) : null,
        pinWhy: pin && !held && e.pin_kind === 'typed' ? pinWhy : null, by: typeof e.by === 'string' && e.by ? e.by.slice(0, 8) : null,
        pinLogin: typeof e.pin_login === 'boolean' ? e.pin_login : null,
        modelWhy: typeof e.model_why === 'string' ? e.model_why : null,
        accountWhy: typeof e.account_why === 'string' ? e.account_why : null,
        needs: needs.length ? needs.join(', ') : null, needList: needs,
        after: Array.isArray(e.after) && e.after.length ? e.after.map(function (t) { return topicStep(t).step; }).join(', ') : null,
        age: mins(e.queued_at) || 0, attempts: num(e.attempts) || 0, refusal: typeof e.last_refusal === 'string' && e.last_refusal ? e.last_refusal : null,
        refusedBy: e.refused_by && typeof e.refused_by === 'object' ? Object.keys(e.refused_by).sort() : [], runningOn: e.running_on || null, claimedAt: mins(e.claimed_at),
        queued: e.state === 'queued', relayed: e.state === 'relayed', parked: e.state === 'parked', landing: e.state === 'landing',
        built: e.state === 'parked' && typeof e.park === 'string' && e.park.indexOf('built:') === 0,
        uncertain: !!e.uncertain || ['queued', 'relayed', 'parked', 'landing', 'running', 'claimed', 'reserved', 'waiting'].indexOf(e.state) < 0,
        why: '', state: '', tone: 'wait', acts: [] };
      queueOrder[q.qid] = { began: shipBegan(e), put: num(e.queued_at) || 0 };   // before the confidential return below: such a row has its put's time
      var pinned = q.pin && byHost[q.pin];
      var high = e.priority === 'high' || e.priority === 'force', loginHeld = function (x) { return x.loginHolds && typeof x.loginHolds[q.qid] === 'string'; };
      // a kept last slot is no room for a normal entry, whatever its logins say
      var takes = withRoom.filter(function (x) { return high || !x.kept; });
      var open = takes.filter(function (x) { return !loginHeld(x); }), noLogin = takes.filter(loginHeld);
      // a login hold is a Claude build's or a landing's, which no builder or CI row takes: its free slot is no room for it
      if (noLogin.length) open = open.filter(function (x) { return !x.builder && !x.ci; });
      // a confidential scope's entry carries its names, state and times alone (hosts' confined_entry): no host, no key to act on
      if (e.confidential === true) { q.state = String(e.state || 'state unread') + ' · a confidential scope\'s'; q.tone = e.state === 'running' || e.state === 'claimed' ? 'run' : 'wait'; return q; }
      // ask-resume-road S1: a build whose run ended on its RELAYED line, kept for the skipper's answer. No host claims
      // it, so it is neither queued nor claimed, never aged into bad (it waits on a person by design, up to its 7 days)
      // and never in Needs a hand; Cancel is its one act (dispatch-queue's cancel removes it as a queued entry)
      if (q.relayed) { q.state = 'relayed · waits for an answer'; q.tone = 'wait'; q.why = 'its run' + (typeof e.ran_on === 'string' && e.ran_on ? ' on ' + e.ran_on : '') + ' relayed an ask; the answer starts the branch again'; q.acts = ['cancel']; }
      // queue-no-eat S3: a ledger job parked (waiting for an answer or a person's --person; built work, S5, for its landing
      // or a person's --replace).
      // As a relayed row: no host claims it, never aged into bad, never counted as claimed; Cancel is its one act
      // park-prevention S5: built work (hosts' park word `built: …`) is shown as built, no person's park; D4-C: the
      // lander puts its landing past the bound (dispatch-queue's land_put_step); the page gets hosts' fixed words, never
      // the put's own (dispatch --queue says them)
      else if (q.parked && q.built) { q.state = 'built · its landing takes it'; q.tone = 'ok'; q.why = 'past a bound the lander puts a default build\'s landing where the landing switch is on (every gate still run), else (a vendor\'s clean end among them) a person lands it; a person\'s --replace builds it again' + (typeof e.ran_on === 'string' && e.ran_on ? '; its run was on ' + e.ran_on : ''); q.acts = ['cancel']; }
      else if (q.parked) { q.state = 'parked · ' + (typeof e.park === 'string' && e.park ? e.park : 'for a person'); q.tone = 'wait'; q.why = 'no host claims it' + (typeof e.ran_on === 'string' && e.ran_on ? '; its run was on ' + e.ran_on : ''); q.acts = ['cancel']; }
      else if (q.landing) { q.state = 'landing · awaiting merge proof'; q.tone = 'wait'; q.why = 'the recorded head must be proved merged'; q.acts = ['watch']; }
      else if (q.uncertain) { q.state = 'uncertain · ' + (q.runningOn || String(e.state || 'state unread')); q.why = 'no takeover: read the job on its host before acting' + (num(e.unseen_s) != null ? '; unseen ' + Math.round(e.unseen_s / 60) + ' min' : ''); q.tone = 'wait'; q.acts = ['watch']; }
      else if (e.state === 'running' || e.state === 'claimed' || e.state === 'reserved') { q.state = (e.state === 'running' ? 'running on ' : 'claimed by ') + (q.runningOn || e.claimed_by || '?') + (q.claimedAt != null ? ' · ' + q.claimedAt + ' min ago' : ''); q.tone = 'run'; q.acts = ['watch', 'end']; }
      else if (e.state === 'waiting') { q.state = 'waiting on ' + (q.runningOn || e.claimed_by || '?'); q.tone = 'wait'; q.acts = ['watch', 'end']; }
      else if (q.held && q.held.indexOf('diverged work:') === 0) { q.state = 'needs branch reconciliation'; q.why = q.held; q.tone = 'bad'; q.acts = ['cancel']; }
      else if (e.finish_hold) { q.state = String(e.finish_hold); q.why = 'the landing floor: no host claims a landing below normal; a raise (autofinish-run --priority high) lifts it'; q.acts = ['kick', 'raise', 'cancel']; }
      else if (e.wip_hold) { q.state = String(e.wip_hold); q.tone = 'wait'; q.why = 'wharf-runs/wip-limit: an unattended new design step waits while more pull requests than the limit are open from ships as old as its own; it starts once those drop to the limit, or when dispatched by hand'; q.acts = ['kick', 'cancel']; }
      else if (e.start_hold) { q.state = String(e.start_hold) + (e.start_hold_on ? ' on ' + e.start_hold_on : ''); q.why = q.pin ? 'pinned to ' + q.pin + ': it starts there once that floor drops, or on a raise' : 'the floor on that host holds this start; another eligible host may claim it'; q.acts = ['kick', 'raise', 'cancel']; }
      else if (q.after) { q.state = 'waits for ' + q.after; q.tone = 'wait'; q.why = 'after: its step must land first'; q.acts = ['cancel']; }
      else if (q.pin && !pinned) { q.state = 'cannot start: ' + q.pin + ' has no row'; q.tone = 'bad'; q.why = 'pinned to a host the hosts ref does not list'; q.acts = ['cancel']; }
      else if (q.pin && pinned.state !== 'awake') { q.state = 'cannot start: ' + q.pin + ' ' + pinned.state; q.tone = 'bad'; q.why = 'pinned to ' + q.pin + ' · ' + pinned.note; q.acts = ['cancel']; }
      else if (q.pin && pinned.slotsUnread) { q.state = 'waits: room on ' + q.pin + ' unknown'; q.tone = 'wait'; q.why = q.pin + '\'s run slots did not read'; q.acts = ['kick', 'cancel']; }
      else if (q.pin && (pinned.room === false || pinned.full)) { q.state = 'waits for room on ' + q.pin; q.tone = 'wait'; q.why = pinned.paused ? q.pin + '\'s run cap is 0: starts are paused there' : pinned.room === false ? pinned.reason : pinned.live + ' of ' + pinned.runs[1] + ' runs' + (pinned.reserved ? ', ' + pinned.reserved + ' reserved' : ''); q.acts = ['kick', 'cancel']; }
      else if (q.pin && pinned.kept && !high) { q.state = 'waits for room on ' + q.pin; q.tone = 'wait'; q.why = KEPT; q.acts = ['kick', 'raise', 'cancel']; }
      else if (q.pin && loginHeld(pinned)) { q.state = 'waits for a login on ' + q.pin; q.tone = 'wait'; q.why = pinned.loginHolds[q.qid]; q.acts = ['kick', 'cancel']; }
      else if (q.pin) { q.state = 'claimable: ' + q.pin + ' has room'; q.tone = 'ok'; q.acts = ['kick', 'cancel']; }
      else if (q.attempts >= 3 && q.refusal) { q.state = 'refused ' + q.attempts + ' times'; q.tone = 'bad'; q.why = 'last: ' + q.refusal + (q.refusedBy.length ? ' (' + q.refusedBy.join(', ') + ')' : ''); q.acts = ['kick', 'raise', 'cancel']; }
      else if (open.length) { q.state = 'claimable: ' + open.map(function (x) { return x.id; }).join(', ') + (open.length === 1 ? ' has' : ' have') + ' room'; q.tone = 'ok'; q.why = q.refusal ? 'last: ' + q.refusal : ''; q.acts = ['kick', 'raise', 'cancel']; }
      else if (noLogin.length) { q.state = 'waits for a login on ' + noLogin.map(function (x) { return x.id; }).join(', '); q.tone = 'wait'; q.why = noLogin.map(function (x) { return x.id + ': ' + x.loginHolds[q.qid]; }).join('; '); q.acts = ['kick', 'raise', 'cancel']; }
      else { q.state = 'waits for room'; q.tone = 'wait'; q.why = q.refusal ? 'last: ' + q.refusal : withRoom.length ? KEPT + ' on ' + withRoom.map(function (x) { return x.id; }).join(', ') : ''; q.acts = ['kick', 'raise', 'cancel']; }
      if (q.needs && q.tone !== 'run' && !q.relayed && !q.parked && !q.landing && !q.uncertain) {
        // S4's `features`: which awake host meets every need; before it, the rows carry none and the page says so
        var meets = featured.filter(function (x) { return q.needList.every(function (n) { return x.features.indexOf(n) >= 0; }); }).map(function (x) { return x.id; });
        q.why = (q.why ? q.why + ' · ' : '') + 'needs ' + q.needs + (featured.length ? (meets.length ? ': ' + meets.join(', ') + (meets.length === 1 ? ' meets it' : ' meet it') : ': no awake host lists it') + (featured.length < awake.length ? ' (' + (awake.length - featured.length) + ' unread)' : '') : ': the rows carry no features, so which host meets it is not shown');
      }
      if (q.released && q.on && !q.relayed && !q.parked && !q.landing && !q.uncertain) q.why = (q.why ? q.why + ' · ' : '') + 'preferred ' + q.on + ', released: any host with room claims it';
      if (q.age >= 12 * 60 && q.tone !== 'run' && !q.relayed && !q.parked && !q.landing && !q.uncertain) { q.tone = 'bad'; q.why = (q.why ? q.why + ' · ' : '') + 'waiting ' + Math.round(q.age / 60) + ' h'; }
      // repin moves a queued entry only, never one a run already holds. Login and host pins are independent.
      var movable = e.state === 'queued' && !q.runningOn;
      if (movable && !q.after) {
        if (q.finish) { if (!q.pin && q.on) q.acts.push('unpin'); }   // a finish: no Pin; Unpin drops its preference only
        else if (q.pin && (q.pinKind === 'typed' || q.pinKind === 'login')) q.acts.push('unpin');
        else if (!q.pin) q.acts.push('pin');
      }
      return q;
    });
    var prioN = { force: 0, high: 1, normal: 2, low: 3 };
    queue.sort(function (a, b) {
      var ao = queueOrder[a.qid] || { began: 0, put: 0 }, bo = queueOrder[b.qid] || { began: 0, put: 0 };
      return (prioN[a.prio] == null ? 4 : prioN[a.prio]) - (prioN[b.prio] == null ? 4 : prioN[b.prio])
        || (a.finish ? 0 : 1) - (b.finish ? 0 : 1)
        || ao.began - bo.began
        || ao.put - bo.put
        || (a.qid < b.qid ? -1 : a.qid > b.qid ? 1 : 0);
    });
    // a relayed row is in neither list (ask-resume-road S1): `claimed` was every row not queued, which the headline counts
    var queued = queue.filter(function (q) { return q.queued; }), claimed = queue.filter(function (q) { return q.tone === 'run' || q.state.indexOf('waiting on ') === 0; });

    /* the logins: the five-hour window against account's pace (its rule: the window's elapsed share), the week against
       its ceiling, a standing in one word from the judge's own line */
    var FIVE_H = 5 * 3600;
    var logins = (Array.isArray(H.logins) ? H.logins : []).filter(function (l) { return l && typeof l === 'object'; }).map(function (l) {
      var lim = l.limits && typeof l.limits === 'object' ? l.limits : {}, at = num(l.sampled), end = num(lim.five_hour_resets);
      var pace = at != null && end != null && end - at > 0 && end - at <= FIVE_H ? Math.round(100 * (1 - (end - at) / FIVE_H)) : null;
      var why = typeof l.why === 'string' ? l.why : '';
      var word = l.parked ? 'parked' : l.eligible ? 'eligible' : /^locked/.test(why) ? 'locked' : /^week/.test(why) ? 'week spent' : /^5h/.test(why) ? 'resting' : 'held back';
      var tone = { parked: 'park', eligible: 'ok', locked: 'bad', 'week spent': 'bad', resting: 'wait', 'held back': 'wait' }[word];
      return { id: String(l.label || '?'), primary: !!l.primary, plan: typeof lim.plan === 'string' ? lim.plan : '', week: num(lim.seven_day), five: num(lim.five_hour), fable: num(lim.fable_week), pace: pace, word: word, tone: tone, why: why, parked: !!l.parked, eligible: !!l.eligible, sampled: mins(l.sampled), resets: end != null && end > now ? end : null };
    });

    /* CI: the desk's budget per account joined with ci-budgets.json (the reserve, the week share, the margin) and the
       alarm level (budget_level's terms), its issue from ci-budget-alarms.json; an unread budget has no numbers and
       says why in a fixed word */
    var accounts = B.accounts && typeof B.accounts === 'object' ? B.accounts : {};
    var UNREAD = { absent: 'no token for it on the desk', refused: 'the provider refused the read', unread: 'the read did not answer' };
    var budgets = Object.keys(row && row.budget && typeof row.budget === 'object' ? row.budget : {}).sort().map(function (k) {
      var e = row.budget[k] && typeof row.budget[k] === 'object' ? row.budget[k] : {}, b = accounts[k] && typeof accounts[k] === 'object' ? accounts[k] : {}, al = AL[k] && typeof AL[k] === 'object' ? AL[k] : null;
      var reserve = num(b.reserve) != null ? b.reserve : num(B.reserve) != null ? B.reserve : 0.2;
      var out = { name: k, provider: typeof b.provider === 'string' ? b.provider : null, unit: e.unit || (b.month_credits ? 'credits' : 'minutes'), state: e.state || 'unread', reserve: Math.round(reserve * 100), used: null, cap: null, share: null, week: null, weekUsed: null, weekCap: null, level: null, levelWhy: '', issue: al && num(al.issue) != null ? al.issue : null, since: al ? mins(al.since) : null };
      if (e.state !== 'ok') { out.unread = UNREAD[e.state] || UNREAD.unread; return out; }
      var cap = num(e.cap) != null ? e.cap : out.unit === 'minutes' ? num(b.month_minutes) : num(b.month_credits);   // the unit's own, as ops' read_budget
      if (!(cap > 0)) cap = null;   // read_budget keeps a cap only above 0; budget_level judges none without one
      var margin = num(b.margin) != null ? b.margin : out.unit === 'credits' ? 0.1 : 0, ws = num(b.week_share);
      out.used = num(e.used) || 0; out.weekUsed = num(e.week_used); out.cap = cap; out.share = cap ? Math.round(out.used / cap * 100) : null;
      out.weekCap = cap && ws ? Math.round(cap * ws) : null; out.week = out.weekCap && out.weekUsed != null ? Math.round(out.weekUsed / out.weekCap * 100) : null;
      var usedM = out.used * (1 + margin), weekM = (out.weekUsed || 0) * (1 + margin), net = num(e.net_amount) || 0;
      if (cap == null) { out.level = null; out.levelWhy = 'no cap in ci-budgets.json'; }
      else if (net > 0) { out.level = 'reserve'; out.levelWhy = 'pays beyond its plan this month'; }
      else if (usedM >= cap * (1 - reserve)) { out.level = 'reserve'; out.levelWhy = 'the ' + out.reserve + ' % reserve reached, the margin counted'; }
      else if (ws && weekM >= cap * ws) { out.level = 'week'; out.levelWhy = 'past its week share of ' + out.weekCap; }
      else { out.level = 'ok'; out.levelWhy = 'under its reserve'; }
      return out;
    });
    var ciWeek = budgets.filter(function (b) { return b.week != null; }).reduce(function (a, b) { return Math.max(a == null ? 0 : a, b.week); }, null);

    /* Intake: the desk's cards, a kind and a number each; the mention from the kind (alarms and contacts mention the
       owner, bugs nobody: AGENTS.md "Where an issue goes"); never the card's url, its scope or the desk's why */
    var ALARM = /^(deadman|stall|budget)$/;
    var intake = (Array.isArray(I.open) ? I.open : []).filter(function (c) { return c && typeof c === 'object'; }).map(function (c) {
      var kind = String(c.kind || 'other');
      return { kind: kind, n: num(c.number), repo: last(c.repo), author: String(c.author || '?'), age: num(c.created) != null ? Math.max(0, (now - c.created) / 3600) : null, mentions: ALARM.test(kind) || kind === 'contact', alarm: ALARM.test(kind) };
    });
    var G = I.guarded && typeof I.guarded === 'object' ? I.guarded : {};
    var guarded = Object.keys(G).reduce(function (a, k) { return a + (num(G[k]) || 0); }, 0);
    var alarms = intake.filter(function (x) { return x.alarm; }).length + Object.keys(G).filter(function (k) { return ALARM.test(k); }).reduce(function (a, k) { return a + (num(G[k]) || 0); }, 0);

    /* capacity, summed over the awake hosts */
    var runsUnknown = !unread.hosts && awake.length > 0 && !counted.length;   // every awake host's slots unread: unknown, never 0
    var runs = unread.hosts ? null : counted.reduce(function (a, x) { return [a[0] + x.live, a[1] + x.runs[1]]; }, [0, 0]);
    var reserved = counted.reduce(function (a, x) { return a + x.reserved; }, 0);
    // each host's own free slots: a paused host's runs still going (over its cap of 0) take none of another's
    var free = counted.reduce(function (a, x) { return a + Math.max(0, x.runs[1] - x.runs[0]); }, 0);
    var over = counted.reduce(function (a, x) { return a + Math.max(0, x.live - x.runs[1]); }, 0);   // a cap lowered under them, or force's one
    var queueUnknown = unread.hosts || !!Q.unreadable || !!Q.fence_unreadable || !!Q.guard_unread;

    /* what needs a hand: one line each, the action beside it — the page's first list, and its badge */
    var needs = [];
    if (unread.hosts && !off.hosts) needs.push({ tone: 'bad', text: 'the hosts did not read at the poll: hosts, the queue and the logins are unknown here', act: null });
    var quiet = hosts.filter(function (x) { return x.quiet; });
    if (quiet.length) needs.push({ tone: 'wait', text: quiet.length + (quiet.length === 1 ? ' host has' : ' hosts have') + ' sent no sample for over ' + QUIET / 60 + ' h (' + quiet.map(function (x) { return x.id; }).join(', ') + '): bring ' + (quiet.length === 1 ? 'it' : 'each') + ' back, or retire it with dispatch-queue retire HOST --why TEXT', act: null });
    hosts.forEach(function (x) {
      if (x.quiet) return;   // counted once above
      if (x.stale == null && x.state === 'awake') needs.push({ tone: 'wait', text: x.id + ': its peer records did not read, so the stale ones are unknown', act: null, host: x.id });
      else if (x.stale) needs.push({ tone: 'wait', text: x.stale + ' stale peer records on ' + x.id + ', the oldest ' + x.oldest + ' d', act: 'settle', host: x.id, target: x.id });
      if (x.state === 'unread') needs.push({ tone: 'bad', text: x.id + ': ' + x.note, act: null, host: x.id });
      if (x.state === 'awake' && x.room === false) needs.push({ tone: 'bad', text: x.id + ' refuses runs: ' + x.reason, act: 'limits', host: x.id, target: x.id });
      if (x.state === 'awake' && x.room == null) needs.push({ tone: 'wait', text: x.id + ': ' + (x.reason || 'memory unreadable there') + ' — dispatch goes ahead there without the rule', act: null, host: x.id });
      if (x.state === 'awake' && x.slotsUnread) needs.push({ tone: 'wait', text: x.id + ': its run slots did not read, so its room is unknown and the capacity row leaves it out', act: null, host: x.id });
      if (x.state === 'awake' && x.runsUnread) needs.push({ tone: 'wait', text: x.id + (x.unreadable && x.noRc ? ': its runs are unread (no dispatch-rc there, and the registry did not read)' : x.unreadable ? ': its runs are not judged (the registry did not read there)' : ': its runs are unread (no dispatch-rc there)') + (x.slotsUnread ? '' : '; ' + x.live + ' of ' + x.runs[1] + ' slots busy'), act: null, host: x.id });
    });
    // the line's action on the host its row's button names (engine.js: the run's host first; a Pin on this host)
    queue.forEach(function (q) { if (q.tone === 'bad') { var a = q.acts[0] || null; needs.push({ tone: 'bad', text: q.step + ' ' + q.state + (q.why ? ' · ' + q.why : ''), act: a, host: a === 'pin' || a === 'kick' ? H.here : q.runningOn || q.pin || q.on || H.here, target: q.qid }); } });
    if (!unread.hosts && (Q.unreadable || Q.fence_unreadable || Q.guard_unread)) needs.push({ tone: 'bad', text: Q.unreadable ? 'the queue ref did not read: the queue is unknown here, not empty' : Q.fence_unreadable ? 'the registry did not read, so no entry is judged or shown: the queue is unknown here, not empty' : 'the guarded list did not read, so every run and entry was hidden: the queue is unknown here, not empty', act: null });
    logins.forEach(function (l) { if (!l.parked && !l.eligible) needs.push({ tone: l.tone, text: l.id + ' ' + l.word + ': ' + l.why, act: null }); });
    if (unread.ops) needs.push({ tone: 'wait', text: 'CI unread: the desk\'s row did not read at the poll', act: null });
    else if (row && !(row.budget && typeof row.budget === 'object')) needs.push({ tone: 'wait', text: 'CI unread: the desk\'s budget read did not answer this sample', act: null });
    if (unread.budgets && row) needs.push({ tone: 'wait', text: 'CI: ci-budgets.json did not read, so the reserves and week shares are the defaults', act: null });
    budgets.forEach(function (b) {
      if (b.unread) needs.push({ tone: 'wait', text: 'CI · ' + b.name + ' unread: ' + b.unread, act: null });
      else if (b.level && b.level !== 'ok') needs.push({ tone: 'bad', text: 'CI · ' + b.name + ' ' + (b.level === 'reserve' ? 'into its reserve' : 'past its week share') + ': ' + b.used.toLocaleString('en-US') + ' of ' + b.cap.toLocaleString('en-US') + ' ' + b.unit + (b.issue ? ' · issue #' + b.issue : ''), act: null });
    });
    if (unread.intake) needs.push({ tone: 'wait', text: 'Intake unread: the desk\'s intake did not read at the poll', act: null });
    if (alarms) needs.push({ tone: 'bad', text: alarms + (alarms === 1 ? ' alarm' : ' alarms') + ' in Intake', act: 'intake' });

    /* the logins chart's series (S5): usage-report's plan samples, [at, week %, five-hour %] per login id; a percent a
       sample lacks stays null (a gap), never 0; a document without them (an older poll's) reads unread */
    var U = state('usage') === 'ok' && src.usage && typeof src.usage === 'object' ? src.usage : null;
    var usage = { state: U ? 'ok' : state('usage') === 'off' ? 'off' : 'unread', days: (U && num(U.days)) || 7,
      logins: (U && Array.isArray(U.logins) ? U.logins : []).filter(function (l) { return l && typeof l.id === 'string' && l.id; }).map(function (l) {
        return { id: l.id, plan: typeof l.plan === 'string' ? l.plan : '', points: (Array.isArray(l.points) ? l.points : []).filter(function (p) { return Array.isArray(p) && num(p[0]) != null; }).map(function (p) { return [p[0], num(p[1]), num(p[2])]; }) };
      }) };

    /* a chip per feed: its own `at` where the poll recorded one, its age, and whether it read */
    var OFF = { ci: 'off: no desk sample on this host', intake: 'off: no intake on this host' };
    var peerAge = Math.max.apply(null, hosts.filter(function (x) { return x.state === 'awake' && !x.here; }).map(function (x) { return x.age; }).concat([0]));
    var sources = {
      hosts: { label: 'hosts ref', at: srcAt('hosts') != null ? srcAt('hosts') : num(H.at), age: unread.hosts ? null : peerAge, unread: unread.hosts && !off.hosts, off: off.hosts, live: off.hosts ? 'off: no hosts tool on this host' : unread.hosts ? 'unread: hosts --json did not answer at the poll' : 'this host sampled at the poll; the others every 10 min and at each claim' },
      queue: { label: 'the queue ref', at: num(H.at), age: unread.hosts ? null : mins(H.at), unread: unread.hosts || !!Q.unreadable, live: unread.hosts ? 'unread: hosts --json did not answer at the poll' : Q.unreadable ? 'unread: the queue ref did not read' : 'read at the poll' },
      logins: { label: 'account limits', at: num(H.at), age: unread.hosts || !logins.length || logins.some(function (l) { return !l.parked && l.sampled == null; }) ? null : Math.max.apply(null, logins.filter(function (l) { return !l.parked; }).map(function (l) { return l.sampled; }).concat([0])), unread: (unread.hosts && !off.hosts) || !logins.length, live: unread.hosts ? 'unread: hosts --json did not answer at the poll' : !logins.length ? 'unread: no login in the answer (account limits may have failed)' : 'the cached read; a parked login is not walked, so its reading does not age the chip' },
      ci: { label: 'the desk', at: row ? num(row.as_of) : srcAt('ops'), age: opsAge, unread: unread.ops, off: !row && !unread.ops, live: unread.ops ? 'unread: ops status --json did not answer at the poll' : row ? 'the desk\'s 15-minute job' + (O.stale ? ' · stale' : '') + (row.partial ? ' · partial' : '') + (unread.budgets ? ' · ci-budgets.json unread' : '') + (unread.alarms ? ' · the alarms file unread' : '') : OFF.ci },
      usage: { label: 'the usage log', at: srcAt('usage'), age: usage.state === 'ok' ? mins(srcAt('usage')) : null, unread: usage.state === 'unread', off: usage.state === 'off', live: usage.state === 'off' ? 'off: no usage-report on this host' : usage.state === 'unread' ? 'unread: the usage log did not read at the poll' : 'usage-report\'s plan samples, its age the newest one\'s: a login\'s sample lands when its cache refreshes, so a quiet login reads old' },
      intake: { label: 'the desk', at: srcAt('intake'), age: unread.intake || off.intake || I.why ? null : srcAt('intake') != null ? mins(srcAt('intake')) : opsAge, unread: unread.intake, off: !unread.intake && (off.intake || !!I.why), live: unread.intake ? 'unread: ops intake --json did not answer at the poll' : off.intake || I.why ? OFF.intake : 'the desk\'s 10-minute job' }
    };
    return {
      here: H.here || '', at: num(H.at) != null ? H.at : num(src.at), unread: unread, queueUnknown: queueUnknown, hosts: hosts, queue: queue, queued: queued, claimed: claimed, dropped: num(Q.dropped) || 0, localOnly: num(Q.local_only) || 0, fenceUnreadable: !!Q.fence_unreadable, queueUnreadable: !!Q.unreadable, ref: H.ref && typeof H.ref === 'object' ? H.ref : {},
      queueHealth: src.queue_health || null,
      ops: { runs: runs, runsUnknown: runsUnknown, runsPartial: counted.length < awake.length, reserved: reserved, free: free, over: over, ci: ciWeek, logins: logins, ci_budgets: budgets, partial: !!(row && row.partial), host: opsHost, stale: !!(row && O.stale) },
      records: H.records && typeof H.records === 'object' ? { stale: num(H.records.stale), oldest_days: num(H.records.oldest_days) || 0 } : { stale: unread.hosts ? null : 0, oldest_days: 0 },
      intake: intake, intakeGuarded: guarded, alarms: alarms, needs: needs, sources: sources, guardUnread: !!Q.guard_unread, usage: usage,
      // a null CI week is "no week share set" only when the row's budget read and every budget in it read ok; a budget
      // that did not read (null: the desk's read timed out or crashed; or any unread account) is unread
      ciRead: !!row && !unread.ops && !!row.budget && typeof row.budget === 'object' && budgets.every(function (b) { return !b.unread; }),
      running: hosts.reduce(function (a, x) { return a.concat(x.runsList.map(function (r) { return { ship: r.ship, step: r.step, host: x.id, login: r.login, since: r.since }; })); }, [])
    };
  }
  root.ENGINE_ADAPT = ADAPT;
  if (typeof module === 'object' && module.exports) module.exports = ADAPT;
})(typeof window !== 'undefined' ? window : this);
