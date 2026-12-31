#!/usr/bin/env node
/* engine_proof.js — the Engine room's adapter proof as a helm case (docs/engine-room-2026-11-02.md S3; carried from the
   design's tools/prove_adapter.js): feed bin/engine_adapter.js the real-shaped documents (engine_fixture.js, and the
   cases below built from the same shapes) and assert what comes out: no throw, no NaN, no path, the right counts and
   states; S4's fields absent and present; a source that did not read is unread, never zero. The design review's
   central finding (2026-11-02): the first fixture invented fields, so the adapter was proven on nothing real.
   Usage: node tests/engine_proof.js  →  PASS/FAIL lines, exit 1 on a FAIL (tests/test_engine.sh runs it). */
'use strict';
const fs = require('fs'), path = require('path'), vm = require('vm');
const ctx = {}; ctx.window = ctx;   // the files set window.X; a browser-less window
vm.createContext(ctx);
for (const f of [path.join(__dirname, 'engine_fixture.js'), path.join(__dirname, '..', 'bin', 'engine_adapter.js')]) vm.runInContext(fs.readFileSync(f, 'utf8'), ctx, { filename: path.basename(f) });
const SRC = ctx.ENGINE_SRC, OFF = ctx.ENGINE_SRC_OFF, ADAPT = ctx.ENGINE_ADAPT;
const NOW = SRC.hosts.at;
let pass = 0, fail = 0;
const ok = (name, cond, detail) => { if (cond) pass++; else fail++; console.log((cond ? 'PASS ' : 'FAIL ') + name + (cond || detail == null ? '' : ' — ' + detail)); };
const clone = (o) => JSON.parse(JSON.stringify(o));
const run = (name, src) => { try { return ADAPT(src, NOW); } catch (e) { ok(name + ': the adapter did not throw', false, e.message); return null; } };
const walk = (o, f, p = '') => { if (o && typeof o === 'object') Object.keys(o).forEach((k) => walk(o[k], f, p + '.' + k)); else f(o, p); };
const noNaN = (E) => { const bad = []; walk(E, (v, p) => { if (typeof v === 'number' && !isFinite(v)) bad.push(p); }); return bad; };
const noPath = (E) => { const bad = []; walk(E, (v, p) => { if (typeof v === 'string' && /\/Users\/|\/home\/|~\/|https?:\/\/|<home>/.test(v)) bad.push(p + '=' + v.slice(0, 60)); }); return bad; };
const texts = (E) => { const out = []; walk(E, (v) => { if (typeof v === 'string') out.push(v); }); return out.join('\n'); };

const floorSrc = clone(SRC);
floorSrc.hosts.queue.entries = [{ qid: 'fleet:floor', topic: 'floor', repo: 'tide', state: 'queued', priority: 'normal',
  start_hold: 'held: below the start floor (high)', start_hold_on: 'node-1' }];
const floorView = run('a floor hold', floorSrc);
ok('the board shows a floor hold even when hosts have room', floorView && texts(floorView).includes('held: below the start floor (high) on node-1'));
const pinSrc = clone(SRC);
pinSrc.hosts.queue.entries = [{ qid: 'fleet:pin', topic: 'pin', repo: 'tide', state: 'queued', priority: 'normal', host: 'node-1',
  pin_kind: 'typed', start_hold: 'held: below the start floor (high)', start_hold_on: 'node-1' }];
const pinView = run('a pinned floor hold', pinSrc);
ok('a pinned entry held by its own host\'s floor never says another host may claim it', pinView
  && texts(pinView).includes('pinned to node-1') && !texts(pinView).includes('another eligible host may claim it'));
const landSrc = clone(SRC);
landSrc.hosts.queue.entries = [{ qid: 'fleet:land', topic: 'land', repo: 'tide', state: 'queued', priority: 'low', kind: 'finish',
  finish_hold: 'a finish below normal is held (priority low)' }];
const landView = run('a landing floor hold', landSrc);
ok('the board names the landing floor apart from the start floor', landView && texts(landView).includes('a finish below normal is held (priority low)')
  && !texts(landView).includes('below the start floor'));

// a small cap's last slot, kept for high work (dispatch-queue's high_slot_full, on the row's own high_slot_below)
{
  const at = (row, priority, pin) => {
    const s = clone(SRC), h = s.hosts.hosts['node-1'];
    Object.assign(h, { runs: [], slots: { busy: 1, cap: 2, reserved: 0 }, headroom: { room: true } }, row);
    h.limits = Object.assign({ cap: 2, high_slot_below: 3 }, row.limits);
    s.hosts.hosts = { 'node-1': h };
    s.hosts.queue.entries = [{ qid: 'fleet:k', topic: 'k', repo: 'tide', state: 'queued', priority, host: pin || '' }];
    const E = ADAPT(s, NOW);
    return E.queue[0].state + ' | ' + E.queue[0].why;
  };
  ok('a kept last slot: a normal entry waits, and the page says why', at({}, 'normal') === 'waits for room | last slot kept for a high or force entry on node-1', at({}, 'normal'));
  ok('  pinned there alike', at({}, 'normal', 'node-1') === 'waits for room on node-1 | last slot kept for a high or force entry', at({}, 'normal', 'node-1'));
  ok('  a high and a force entry are claimable', ['high', 'force'].every((p) => /^claimable: node-1 has room/.test(at({}, p)) && /^claimable: node-1 has room/.test(at({}, p, 'node-1'))));
  const lg = { login_holds: { 'fleet:k': 'no login has room' } };
  ok('  beside a login hold there: a normal entry waits for the slot first, a high one for the login', at(lg, 'normal') === at({}, 'normal') && at(lg, 'normal', 'node-1') === at({}, 'normal', 'node-1')
    && [at(lg, 'high'), at(lg, 'high', 'node-1')].every((v) => /^waits for a login on node-1 [|] .*no login has room$/.test(v)), JSON.stringify([at(lg, 'normal'), at(lg, 'high'), at(lg, 'high', 'node-1')]));
  ok('  none kept: no published threshold, 0, a cap at the threshold, a builder, two slots free', [{ limits: { high_slot_below: undefined } }, { limits: { high_slot_below: 0 } },
    { slots: { busy: 2, cap: 3, reserved: 0 } }, { builder: true }, { slots: { busy: 0, cap: 2, reserved: 0 } }].every((r) => /^claimable: node-1 has room/.test(at(r, 'normal'))));
}

// a run cap of 0: the owner's pause, known and never unread, its runs still going (zero-limits-split S1)
{
  const at = (slots, pin) => {
    const s = clone(SRC), h = s.hosts.hosts['node-1'], b = clone(h);
    Object.assign(h, { slots, headroom: { room: true } }); h.limits = Object.assign({}, h.limits, { cap: slots.cap });
    Object.assign(b, { host: 'node-2', runs: [], slots: { busy: 1, cap: 3, reserved: 0 }, headroom: { room: true }, login_holds: {}, limits: { cap: 3 } });
    s.hosts.hosts = { 'node-1': h, 'node-2': b };
    s.hosts.queue.entries = [{ qid: 'fleet:k', topic: 'k', repo: 'tide', state: 'queued', priority: 'force', host: pin || '' }];
    return run('a cap of ' + slots.cap, s);
  };
  const idle = at({ busy: 0, cap: 0, reserved: 0 }), busy = at({ busy: 2, cap: 0, reserved: 0 }, 'node-1'), none = at({ busy: 0, cap: null, reserved: 0 });
  const row = (E) => E.hosts.find((h) => h.id === 'node-1');
  ok('a cap of 0: the host reads paused and full, an unpinned force entry goes to the other host alone', row(idle).word === 'paused' && row(idle).full && idle.queue[0].state === 'claimable: node-2 has room', JSON.stringify([row(idle).word, idle.queue[0].state]));
  ok('  its two runs still counted, and none of them taken from the other host\'s free slots', row(busy).live === 2 && busy.ops.free === 2 && noNaN(busy).length === 0, JSON.stringify([row(busy).live, busy.ops.free]));
  ok('  an entry pinned there waits, and says why', busy.queue[0].state === 'waits for room on node-1' && busy.queue[0].why === 'node-1\'s run cap is 0: starts are paused there', busy.queue[0].why);
  ok('  a cap that did not read is unread, never paused', row(none).slotsUnread && !row(none).paused && row(none).word === 'room ?', row(none).word);
}

// 1. the fixture whole: the night as the real tools would print it
let E = run('the fixture', SRC);
if (E) {
  ok('no NaN anywhere in the output', noNaN(E).length === 0, noNaN(E).join(', '));
  ok('no path, home folder or URL anywhere in the output (the desk\'s why and the cards\' url never pass)', noPath(E).length === 0, noPath(E).join(', '));
  ok('6 rows → 6 cards; host-e (no_sample) and host-c (3.2 h) read unread, four awake', E.hosts.length === 6 && E.hosts.filter((h) => h.state === 'unread').map((h) => h.id).join() === 'host-c,host-e' && E.hosts.filter((h) => h.state === 'awake').length === 4, E.hosts.map((h) => h.id + ':' + h.state).join());
  const A = Object.fromEntries(E.hosts.map((h) => [h.id, h]));
  ok('host-a is full by its cap while headroom says room (memory only): word "full", room true, 3 live runs', A['host-a'].word === 'full' && A['host-a'].room === true && A['host-a'].live === 3, A['host-a'].word + ' ' + A['host-a'].room);
  ok('host-b refuses by headroom\'s rate rule (the real reading): word "no room", its reason headroom\'s own line, and a Needs line with Limits', A['host-b'].word === 'no room' && /110\.3 MB\/s swapping, over 10 MB\/s/.test(A['host-b'].reason) && E.needs.some((n) => /host-b refuses runs: no room: 110\.3/.test(n.text) && n.act === 'limits'));
  ok('node-1: busy 3 counts the reservation, so 2 live runs and 1 reserved; word "room"', A['node-1'].live === 2 && A['node-1'].reserved === 1 && A['node-1'].word === 'room');
  ok('node-2: room null reads "room ?", runs null reads unread (never no runs), memory unread; both in Needs with no action', A['node-2'].word === 'room ?' && A['node-2'].runsUnread === true && A['node-2'].mem === null && E.needs.filter((n) => /^node-2:/.test(n.text) && !n.act).length === 2);
  ok('host-e: a row that does not parse is unread with a fixed note', A['host-e'].state === 'unread' && A['host-e'].note === 'no sample: its row does not parse');
  ok('capacity sums live runs over the awake hosts, reservations apart: 6 of 11, 1 reserved', E.ops.runs.join('/') === '6/11' && E.ops.reserved === 1, E.ops.runs.join('/') + ' r' + E.ops.reserved);
  ok('a run\'s login is the record\'s label; a record with none reads null, never a path', E.running.filter((r) => r.login).length === 5 && E.running.filter((r) => r.login === null).length === 1);
  ok('10 entries → 10 rows: 9 queued, 1 claimed (running on node-1, tone run, Watch and End)', E.queue.length === 10 && E.queued.length === 9 && E.claimed.length === 1 && E.claimed[0].tone === 'run' && E.claimed[0].acts.join() === 'watch,end', E.queued.length + '/' + E.claimed.length);
  const Q = Object.fromEntries(E.queue.map((q) => [q.qid, q]));
  ok('the 20-hour wait behind a held pin on an unread host: bad, says why, kind "held", no Unpin, Cancel first', Q['fleet:fleet-queue-s5-fix'].tone === 'bad' && /pinned to host-c/.test(Q['fleet:fleet-queue-s5-fix'].why) && /waiting 20 h/.test(Q['fleet:fleet-queue-s5-fix'].why) && Q['fleet:fleet-queue-s5-fix'].pinKind === 'held' && Q['fleet:fleet-queue-s5-fix'].acts.indexOf('unpin') < 0 && Q['fleet:fleet-queue-s5-fix'].acts[0] === 'cancel', JSON.stringify(Q['fleet:fleet-queue-s5-fix'].acts));
  ok('a typed --pin no login holds (pin_login false) to a full host: waits for room on host-a with the cap as its why; Unpin offered, by-session kept', Q['fleet:lease-renewal-s6'].pinKind === 'typed' && Q['fleet:lease-renewal-s6'].pinLogin === false && /waits for room on host-a/.test(Q['fleet:lease-renewal-s6'].state) && /3 of 3 runs/.test(Q['fleet:lease-renewal-s6'].why) && Q['fleet:lease-renewal-s6'].acts.indexOf('unpin') >= 0 && Q['fleet:lease-renewal-s6'].by === 'b1c2d3e4', Q['fleet:lease-renewal-s6'].state + ' | ' + Q['fleet:lease-renewal-s6'].why);
  ok('a pinned row as S2 prints it today (no pin_kind, no pinned_why): kind null, no Unpin', Q['fleet:lantern-s2'].pin === 'host-b' && Q['fleet:lantern-s2'].pinKind === null && Q['fleet:lantern-s2'].acts.indexOf('unpin') < 0);
  ok('the entry refused three times: bad, its last refusal with the refusing hosts, Kick first', Q['fleet:night-digest-s5'].tone === 'bad' && /last: the run cap \(2 of 2 busy at its start\) \(host-a, host-b\)/.test(Q['fleet:night-digest-s5'].why) && Q['fleet:night-digest-s5'].acts[0] === 'kick', Q['fleet:night-digest-s5'].why);
  ok('needs (a list) reads as a chip and a why, never a host match the rows cannot make', Q['fleet:night-digest-s5'].needs === 'macos' && /needs macos: the rows carry no features/.test(Q['fleet:night-digest-s5'].why));
  ok('a released preference (prefer_off): soft chip "released", said in the why', Q['fleet:mirror-retention-s2'].released === true && /preferred host-a, released/.test(Q['fleet:mirror-retention-s2'].why));
  ok('a finish pinned to host-a with pin_kind typed: held (every pinned finish is, S4), no Pin, no Unpin; Kick and Cancel', Q['fleet:harbor-lights-land'].finish === true && Q['fleet:harbor-lights-land'].pinKind === 'held' && Q['fleet:harbor-lights-land'].acts.join() === 'kick,cancel', JSON.stringify([Q['fleet:harbor-lights-land'].pinKind, Q['fleet:harbor-lights-land'].acts]));
  ok('an entry with after: waits for its step, Cancel only, no Pin', Q['fleet:slot-scheduler-s6'].state === 'waits for S5' && Q['fleet:slot-scheduler-s6'].acts.join() === 'cancel');
  ok('a plain entry is claimable where a host has room (node-1 and node-2, whose memory did not read, so dispatch goes ahead there; host-c is unread), Kick first', /claimable: node-1, node-2 have room/.test(Q['fleet:intake-lanes-s3'].state) && Q['fleet:intake-lanes-s3'].acts[0] === 'kick' && Q['fleet:intake-lanes-s3'].acts.indexOf('pin') >= 0, Q['fleet:intake-lanes-s3'].state);
  ok('the logins: pace is account\'s five-hour window share (acct-c 61 %), the words from the judge line', E.ops.logins.map((l) => l.word).join() === 'eligible,eligible,resting,week spent,parked' && E.ops.logins[2].pace === 61, E.ops.logins.map((l) => l.word + '@' + l.pace).join());
  ok('acct-e parked 30 h ago: its row shows its own age (1800 min); the logins chip ages by the walked logins only (4 min)', E.ops.logins[4].sampled === 1800 && E.sources.logins.age === 4, E.ops.logins[4].sampled + ' ' + E.sources.logins.age);
  const Bd = Object.fromEntries(E.ops.ci_budgets.map((b) => [b.name, b]));
  ok('3 budgets: hosted-vms into its reserve (24,600 × 1.1 ≥ 24,000) with issue #91, runner-minutes ok, org-minutes unread (absent) with no numbers', Bd['hosted-vms'].level === 'reserve' && Bd['hosted-vms'].issue === 91 && Bd['runner-minutes'].level === 'ok' && Bd['org-minutes'].unread === 'no token for it on the desk' && Bd['org-minutes'].used === null && Bd['org-minutes'].cap === null, JSON.stringify(Bd['org-minutes']));
  ok('the week share from ci-budgets.json: hosted-vms 5,740 of 9,000 = 64 %, runner-minutes 980 of 1,050 = 93 %; CI of the week is the max, 93', Bd['hosted-vms'].week === 64 && Bd['runner-minutes'].week === 93 && E.ops.ci === 93, Bd['hosted-vms'].week + ' ' + Bd['runner-minutes'].week + ' ' + E.ops.ci);
  ok('Intake: 7 cards, ages from created (a null one stays null), the repo its last part, mentions from the kind (5 mention, 2 do not)', E.intake.length === 7 && E.intake.filter((c) => c.age === null).length === 1 && E.intake.every((c) => c.repo.indexOf('/') < 0) && E.intake.filter((c) => c.mentions).length === 5 && E.alarms === 3, JSON.stringify(E.intake.map((c) => [c.repo, c.mentions, c.age == null ? null : +c.age.toFixed(1)])));
  ok('Needs a hand: 13 lines — the stale pile, host-b\'s rate, node-2 twice, host-c and host-e unread, 2 bad entries, acct-c and acct-d, a budget into its reserve and one unread, the alarms', E.needs.length === 13, E.needs.length + ': ' + E.needs.map((n) => n.text.slice(0, 28)).join(' | '));
  ok('the source chips: hosts 9 min (the oldest awake peer), queue 0, ci 6, intake 6, none off', E.sources.hosts.age === 9 && E.sources.queue.age === 0 && E.sources.ci.age === 6 && E.sources.intake.age === 6 && !E.sources.ci.off && !E.sources.intake.off, JSON.stringify([E.sources.hosts.age, E.sources.queue.age, E.sources.ci.age, E.sources.intake.age]));
  ok('no confined topic anywhere: the fence is a count (1 run on host-a, 2 entries dropped)', A['host-a'].confined === 1 && E.dropped === 2 && !/confined-|secret-/.test(texts(E)));
}

// 2. the desk off (this laptop's real `ops status --json` and `ops intake --json`, 2026-11-02): no row, no cards, fixed words
E = run('the desk off', Object.assign(clone(SRC), { ops: OFF.ops, intake: OFF.intake }));
if (E) {
  ok('desk off: no NaN, no path (the why names <home>/ops.jsonl and never passes)', noNaN(E).length === 0 && noPath(E).length === 0, noPath(E).join(', '));
  ok('desk off: CI null, no budgets, the chips say off in fixed words', E.ops.ci === null && E.ops.ci_budgets.length === 0 && E.sources.ci.off && E.sources.ci.live === 'off: no desk sample on this host' && E.sources.intake.off && E.sources.intake.live === 'off: no intake on this host', E.sources.ci.live + ' | ' + E.sources.intake.live);
  ok('desk off: Intake empty, no alarms line in Needs', E.intake.length === 0 && E.alarms === 0 && !E.needs.some((n) => /alarms/.test(n.text)));
}

// 3. a budget in every state the desk prints (read_budget :701-710), and one with no cap in ci-budgets.json
{
  const s = clone(SRC);
  s.ops.row.budget = { a: { state: 'refused', why: 'GitHub\'s billing answered 403' }, b: { state: 'unread', why: 'the budget names no `user` or `org`' }, c: { state: 'absent', why: 'no CIRCLECI_TOKEN in <path>' }, d: { state: 'ok', used: 10, week_used: 5, unit: 'minutes', net_amount: 0 }, e: { state: 'ok', used: 100, week_used: 50, unit: 'minutes', net_amount: 12.5, cap: 3000, share: 0.033 } };
  s.budgets.accounts = { d: { provider: 'github', user: 'acct-x' }, e: { provider: 'github', org: 'acct-y', month_minutes: 3000, week_share: 0.35 } };
  s.alarms = {};
  E = run('every budget state', s);
  if (E) {
    const Bd = Object.fromEntries(E.ops.ci_budgets.map((b) => [b.name, b]));
    ok('refused, unread, absent: each unread with its fixed word and no numbers; nothing thrown', Bd.a.unread === 'the provider refused the read' && Bd.b.unread === 'the read did not answer' && Bd.c.unread === 'no token for it on the desk' && [Bd.a, Bd.b, Bd.c].every((b) => b.used === null && b.cap === null && b.week === null));
    ok('ok with no cap anywhere: numbers kept, level null with its why, no NaN', Bd.d.used === 10 && Bd.d.cap === null && Bd.d.level === null && Bd.d.share === null && noNaN(E).length === 0, JSON.stringify(Bd.d));
    ok('netAmount above zero reads reserve whatever the share (ops :738)', Bd.e.level === 'reserve' && /beyond its plan/.test(Bd.e.levelWhy));
    ok('CI of the week: the one budget with a week cap, 50 of 1,050 = 5 %', E.ops.ci === 5, E.ops.ci);
    ok('Needs: three unread lines (wait) and one reserve line (bad) with its numbers', E.needs.filter((n) => /^CI · [abc] unread/.test(n.text) && n.tone === 'wait').length === 3 && E.needs.some((n) => /^CI · e into its reserve: 100 of 3,000 minutes$/.test(n.text)), E.needs.filter((n) => /^CI/.test(n.text)).map((n) => n.text).join(' | '));
  }
}

// 4. a host row with every optional field missing, a row with torn fence, headroom's refusals in its own words
{
  const s = clone(SRC);
  s.hosts.hosts['node-3'] = { host: 'node-3', at: NOW - 60, load: {}, mem: {}, limits: {}, headroom: { room: false, reason: 'no room: 8 % free, under 10 %; 9.2 GB swap, over 8 GB', near: ['avail', 'swap'] }, slots: {}, fence: { confined: 0, unreadable: true }, runs: null };
  s.hosts.hosts['host-a'].fence = { confined: 3, unreadable: true }; s.hosts.hosts['host-a'].runs = null;
  s.hosts.queue.fence_unreadable = true; s.hosts.queue.entries = [];
  E = run('bare rows and a torn registry', s);
  if (E) {
    const A = Object.fromEntries(E.hosts.map((h) => [h.id, h]));
    ok('a bare row: cap 0, load null, memory null, swap "", no NaN; headroom\'s "no room" in its words', A['node-3'].runs.join('/') === '0/0' && A['node-3'].load === null && A['node-3'].mem === null && A['node-3'].swap === '' && A['node-3'].word === 'no room' && noNaN(E).length === 0, JSON.stringify(A['node-3']).slice(0, 200));
    ok('a torn registry on host-a: runs null, unreadable true, confined 3 counted; the queue says fence_unreadable', A['host-a'].unreadable === true && A['host-a'].runsUnread === true && A['host-a'].confined === 3 && E.fenceUnreadable === true && E.queue.length === 0);
    const t = clone(s);   // hosts' row since names-open S19: the runs in hand are rows, unjudged, and engine_guard drops each
    t.hosts.hosts['host-a'].runs = [];
    const F = run('a torn registry with rows', t), fa = F.hosts.find((h) => h.id === 'host-a');
    ok('a torn registry whose row still lists runs: unread all the same, and Needs says the registry did not read', fa.runsUnread === true && F.needs.some((n) => /^host-a: its runs are not judged \(the registry did not read there\)/.test(n.text)));
    ok('host-a full by cap still (busy 3 of 3 from slots) with its runs unknown', A['host-a'].full === true && A['host-a'].word === 'full');
  }
}

// 5. the hosts document itself unreadable: the ref did not read, one host, an entry pinned to a host with no row
{
  const s = clone(SRC);
  s.hosts.hosts = { 'host-a': s.hosts.hosts['host-a'] }; s.hosts.ref = { unreadable: 'the hosts ref does not read', offline: 'the queue home did not answer; its last fetch shown' };
  E = run('the ref unreadable', s);
  if (E) {
    const Q = Object.fromEntries(E.queue.map((q) => [q.qid, q]));
    ok('an entry pinned to a host with no row: cannot start, said; Cancel only', /cannot start: host-c has no row/.test(Q['fleet:fleet-queue-s5-fix'].state) && Q['fleet:fleet-queue-s5-fix'].acts.join() === 'cancel', Q['fleet:fleet-queue-s5-fix'].state);
    ok('the ref\'s two words pass as hosts printed them (fixed words, no address)', E.ref.unreadable === 'the hosts ref does not read' && /did not answer/.test(E.ref.offline));
    ok('no host has room: every plain entry waits for room', E.queued.filter((q) => !q.pin && !q.after && q.attempts < 3).every((q) => q.state === 'waits for room'));
  }
}

// 6. nothing at all: empty documents, as a poll on a host with no queue home might hand over
E = run('empty documents', { hosts: { at: NOW, here: 'host-z', hosts: {}, queue: { entries: [], dropped: 0, fence_unreadable: false, unreadable: true }, logins: [], records: { stale: 0, oldest_days: 0 }, ref: { unreadable: 'no queue home here (wharf-runs/queue-repo)', offline: null } }, ops: { row: null, why: 'x' }, budgets: {}, alarms: {}, intake: { open: [], why: 'y', sig: '' } });
if (E) ok('empty: 0 hosts, 0 rows, 0 logins, CI null, no NaN, the queue marked unreadable', E.hosts.length === 0 && E.queue.length === 0 && E.ops.logins.length === 0 && E.ops.ci === null && E.queueUnreadable === true && noNaN(E).length === 0);
E = run('no documents', {});
if (E) ok('no documents at all: the adapter still answers, and says each source unread, never zero', E.hosts.length === 0 && E.unread.hosts && E.unread.ops && E.unread.intake && E.ops.runs === null && E.records.stale === null && E.needs.length === 3, JSON.stringify(E.needs.map((n) => n.text)));

// 7. S4's fields absent (as main's `hosts` prints today) and present (#426)
{
  const s = clone(SRC);
  delete s.hosts.queue.entries[0].pin_login;   // a typed pin whose login the row does not say
  E = run('S4 absent', s);
  if (E) {
    const Q = Object.fromEntries(E.queue.map((q) => [q.qid, q]));
    ok('a typed host pin can be unpinned even when pin_login is unknown; features stay unknown', Q['fleet:lease-renewal-s6'].pinLogin === null && Q['fleet:lease-renewal-s6'].acts.indexOf('unpin') >= 0 && E.hosts.every((h) => h.features === null), JSON.stringify(Q['fleet:lease-renewal-s6'].acts));
  }
  const t = clone(SRC);
  t.hosts.hosts['host-a'].checks = { busy: 2, cap: 3, waiting: 1 }; t.hosts.hosts['node-1'].checks = { busy: 0, cap: 2, waiting: 0 };
  t.hosts.hosts['host-a'].features = ['macos', 'finish-queue']; t.hosts.hosts['node-1'].features = ['linux']; t.hosts.hosts['host-b'].features = ['macos']; t.hosts.hosts['node-2'].features = [];
  t.hosts.hosts['host-b'].records = { stale: null, oldest_days: 0, note: 'the records did not read' };
  t.hosts.queue.entries[0].pin_login = true;
  t.hosts.queue.entries.push(Object.assign({}, t.hosts.queue.entries[0], { qid: 'fleet:legacy-login', pin_kind: 'login' }));
  E = run('S4 present', t);
  if (E) {
    const A = Object.fromEntries(E.hosts.map((h) => [h.id, h])), Q = Object.fromEntries(E.queue.map((q) => [q.qid, q]));
    ok('an older row\'s check-slot counts (the slots gone, 2026-12-22) reach neither its host nor the capacity row', !('checks' in A['host-a']) && !('checks' in E.ops), JSON.stringify(E.ops));
    ok('S4 features: the needs why names the awake hosts that meet it (host-a and host-b list macos)', /needs macos: host-a, host-b meet it/.test(Q['fleet:night-digest-s5'].why), Q['fleet:night-digest-s5'].why);
    ok('records.stale null: unknown, never 0 — a Needs line with no Settle', A['host-b'].stale === null && E.needs.some((n) => /host-b: its peer records did not read/.test(n.text) && !n.act));
    ok('pin_login true: typed and legacy login host pins can be unpinned independently of the login', Q['fleet:lease-renewal-s6'].pinLogin === true && Q['fleet:lease-renewal-s6'].acts.indexOf('unpin') >= 0 && Q['fleet:legacy-login'].acts.indexOf('unpin') >= 0);
  }
  const u = clone(SRC);
  u.hosts.queue.entries.push({ qid: 'fleet:dock-finish', topic: 'dock-finish-s2', repo: 'dock', state: 'queued', priority: 'normal', kind: 'finish', host: '', prefer: 'host-b', prefer_off: null, queued_at: NOW - 600, attempts: 0, needs: [], after: [], refused_by: {} });
  E = run('an unpinned finish', u);
  if (E) {
    const Q = Object.fromEntries(E.queue.map((q) => [q.qid, q]));
    ok('a finish with no host and a preference: Unpin (it drops the preference), never Pin', Q['fleet:dock-finish'].acts.indexOf('unpin') >= 0 && Q['fleet:dock-finish'].acts.indexOf('pin') < 0, JSON.stringify(Q['fleet:dock-finish'].acts));
  }
}

// 8. the poll's envelope: each source's state and at (helm_render.engine_state); one that did not read is unread
{
  const s = clone(SRC);
  s.at = NOW;
  s.sources = { hosts: { state: 'ok', at: NOW }, ops: { state: 'unread', at: null }, budgets: { state: 'ok', at: NOW - 3600 }, alarms: { state: 'off', at: null }, intake: { state: 'unread', at: null } };
  s.ops = null; s.intake = null;
  E = run('the envelope, two unread', s);
  if (E) {
    ok('ops unread: CI null, the chip unread (not off), a Needs line; never 0 %', E.ops.ci === null && E.sources.ci.unread === true && !E.sources.ci.off && E.needs.some((n) => /^CI unread/.test(n.text)));
    ok('intake unread: the chip unread, a Needs line, no cards, no alarms counted', E.sources.intake.unread === true && E.intake.length === 0 && E.needs.some((n) => /^Intake unread/.test(n.text)));
    ok('the hosts chip carries the source\'s own at', E.sources.hosts.at === NOW);
  }
  const t = clone(SRC);
  t.sources = { hosts: { state: 'unread', at: null } };
  E = run('the hosts unread', t);
  if (E) ok('hosts unread: no host, no entry, no login shown, runs null (never 0 of 0), its Needs line first', E.hosts.length === 0 && E.queue.length === 0 && E.ops.logins.length === 0 && E.ops.runs === null && /^the hosts did not read/.test(E.needs[0].text) && E.sources.hosts.unread && E.sources.queue.unread);
}

// 8b. the round-1 review's cases: a document judged late, slots that did not read, a queue that did not read, the pins
//     S4's repin refuses, a Needs line's host, a row with no records
{
  const late = ADAPT(SRC, NOW + 35 * 60);
  ok('a document judged 35 min after its poll: its rows are judged at the document\'s own time (still 4 awake), its ages at the viewer\'s', late.hosts.filter((h) => h.state === 'awake').length === 4 && late.hosts.find((h) => h.id === 'node-1').age === 36, late.hosts.map((h) => h.id + ':' + h.state).join());
  const s = clone(SRC); s.hosts.hosts['node-1'].slots = { busy: null, cap: 4, reserved: 1 };
  const E1 = ADAPT(s, NOW), n1 = E1.hosts.find((h) => h.id === 'node-1');
  ok('slots that did not read: unknown, never free — word "room ?", left out of the capacity sum (said partial), a Needs line', n1.slotsUnread && n1.word === 'room ?' && n1.live === 0 && E1.ops.runsPartial && E1.ops.runs.join('/') === '4/7' && E1.needs.some((n) => /node-1: its run slots did not read/.test(n.text)), n1.word + ' ' + E1.ops.runs.join('/'));
  const t = clone(SRC); t.hosts.queue.unreadable = true; t.hosts.queue.entries = [];
  const E2 = ADAPT(t, NOW);
  ok('a queue ref that did not read: the queue unknown, not empty, and a Needs line', E2.queueUnknown === true && E2.needs.some((n) => /queue ref did not read/.test(n.text)));
  const u = clone(SRC);
  u.hosts.queue.entries.push({ qid: 'fleet:w-s1', topic: 'w-s1', repo: 'w', state: 'waiting', kind: 'step', host: '', running_on: 'node-1', queued_at: NOW - 13 * 3600, needs: [], after: [], refused_by: {} });
  u.hosts.queue.entries.push({ qid: 'fleet:r-s1', topic: 'r-s1', repo: 'r', state: 'queued', kind: 'step', host: '', running_on: 'node-1', queued_at: NOW - 60, needs: [], after: [], refused_by: {} });
  u.hosts.queue.entries.push({ qid: 'fleet:l-s1', topic: 'l-s1', repo: 'l', state: 'queued', kind: 'step', host: '', pin_login: true, queued_at: NOW - 60, needs: [], after: [], refused_by: {} });
  u.hosts.queue.entries.push({ qid: 'fleet:wip-s2', topic: 'wip-s2', repo: 'open', state: 'queued', kind: 'step', host: '', wip_hold: 'held: open has 16 open PRs (limit 15)', queued_at: NOW - 60, needs: [], after: [], refused_by: {} });
  // queue-root-cause S4: a host's row names the entries it leaves for login room, though it has a free slot
  const held = 'no login has room (build: acct-a week), lifts by Mon 11:00 UTC', lg = (n) => 'fleet:lg-s' + n;
  const lgq = (n, x) => Object.assign({ qid: lg(n), topic: 'lg-s' + n, repo: 'open', state: 'queued', kind: 'step', host: '', queued_at: NOW - 60, needs: [], after: [], refused_by: {} }, x);
  u.hosts.queue.entries.push(lgq(1), lgq(2), lgq(3, { host: 'node-1', pin_kind: 'typed' }));
  u.hosts.hosts['node-1'].login_holds = { [lg(1)]: held, [lg(2)]: held, [lg(3)]: held };
  u.hosts.hosts['node-2'].login_holds = { [lg(2)]: held };
  const E3 = ADAPT(u, NOW), Q3 = Object.fromEntries(E3.queue.map((q) => [q.qid, q]));
  ok('Pin stays unavailable for waiting or running_on entries, and is offered for an independent login pin', ['fleet:w-s1', 'fleet:r-s1'].every((k) => Q3[k].acts.indexOf('pin') < 0) && Q3['fleet:l-s1'].acts.indexOf('pin') >= 0 && Q3['fleet:intake-lanes-s3'].acts.indexOf('pin') >= 0, JSON.stringify(['fleet:w-s1', 'fleet:r-s1', 'fleet:l-s1'].map((k) => Q3[k].acts)));
  ok('a login hold takes its host off the claimable list; held on every host with room, or on the pinned one, it waits for a login and says why',
    Q3[lg(1)].state === 'claimable: node-2 has room' && Q3[lg(2)].state === 'waits for a login on node-1, node-2' && Q3[lg(2)].tone === 'wait' && Q3[lg(2)].why.indexOf('node-1: ' + held) === 0
      && Q3[lg(3)].state === 'waits for a login on node-1' && Q3[lg(3)].why === held, JSON.stringify([1, 2, 3].map((n) => Q3[lg(n)])));
  const u4 = JSON.parse(JSON.stringify(u));
  u4.hosts.hosts['node-1-codex'] = Object.assign(JSON.parse(JSON.stringify(u4.hosts.hosts['node-1'])), { builder: true });
  delete u4.hosts.hosts['node-1-codex'].login_holds;
  const E4 = ADAPT(u4, NOW), Q4 = E4.queue.find((q) => q.qid === lg(2));
  ok('an idle builder row is no room for an entry held for a login', E4.hosts.some((x) => x.id === 'node-1-codex' && x.builder) && Q4.state === 'waits for a login on node-1, node-2', JSON.stringify(Q4));
  ok('wip_hold renders as held: <repo> has N open PRs (limit 15) in wait tone', Q3['fleet:wip-s2'].state === 'held: open has 16 open PRs (limit 15)' && Q3['fleet:wip-s2'].tone === 'wait' && Q3['fleet:wip-s2'].acts.indexOf('kick') >= 0 && Q3['fleet:wip-s2'].acts.indexOf('cancel') >= 0, JSON.stringify(Q3['fleet:wip-s2']));
  const nw = E3.needs.find((n) => /^w S1 waiting on node-1/.test(n.text));
  ok('a Needs line acts on the host its row names: the waiting entry\'s Watch on node-1, never this host', nw && nw.act === 'watch' && nw.host === 'node-1', JSON.stringify(nw));
  const v = clone(SRC); delete v.hosts.hosts['node-1'].records;
  ok('a row with no records object: its stale count unknown (null), never 0', ADAPT(v, NOW).hosts.find((h) => h.id === 'node-1').stale === null);
}

// 9. the view (bin/engine.js) on the same documents, in node: its html in each state, no DOM. The page's own render cases
//    (tests/engine_selftest.js) run it in headless Chrome at three widths and both themes.
vm.runInContext(fs.readFileSync(path.join(__dirname, '..', 'bin', 'engine.js'), 'utf8'), ctx, { filename: 'engine.js' });
const esc = (x) => String(x == null ? '' : x).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const view = (src, road, sec, render = () => {}) => {
  const Ex = ADAPT(src, NOW), V = { esec: sec || 'all' }, said = [], sent = [], rc = {};
  let n = 0;
  // S5: the board's sendActions as the view meets it: each envelope given an id, kept here; receipts() is the board's store
  const v = ctx.ENGINE_VIEW({ E: () => Ex, V: V, esc: esc, plural: (n, w, ws) => n + ' ' + (n === 1 ? w : (ws || w + 's')), N: (k, x) => '<span class="n">' + x + '</span>',
    hhmm: (t) => new Date(t).toISOString().slice(11, 16), road: road, render, url: () => {}, toast: (m) => said.push(m), week: () => ({ pct: 37, line: 'week 37% used' }),
    // as sendActions does, a 'sent' rung lands in the store under each id before the post (a press never drained must
    // still turn to not drained against that rung, not only against an empty store)
    send: (envs) => envs.map((e) => { const o = Object.assign({ v: 1, id: 'id-' + (++n) }, e); sent.push(o); rc[o.id] = { id: o.id, kind: o.kind, state: 'sent', at: o.at }; return o; }), receipts: () => rc });
  return { v: v, V: V, E: Ex, said: said, sent: sent, rc: rc, html: v.html(), head: v.head() };
};
// a stand-in document for the sheet's and the ceiling's inputs (the view reads them at Save)
const fakeDoc = (inputs) => ({ querySelector: (sel) => { const m = /data-(sheet|ceil)="([^"]+)"/.exec(sel); if (!m) return null; if (m[1] === 'ceil') return inputs.ceil || null;
  return { querySelectorAll: () => (inputs.lims || []).map((i) => ({ value: i.value, getAttribute: (a) => (a === 'data-lim' ? i.lim : a === 'data-was' ? i.was : null) })) }; } });
const text = (h) => h.replace(/<[^>]+>/g, ' ').replace(/&#39;/g, "'").replace(/\s+/g, ' ');
const buttons = (h) => [...h.matchAll(/<button[^>]*data-verb="e:([a-z]+):([^:"]*):([^"]*)"[^>]*>/g)].map((m) => ({ kind: m[1], host: m[2], target: m[3], off: / disabled/.test(m[0]) }));
{
  const source = clone(SRC);
  const entry = source.hosts.queue.entries.find((q) => q.qid === 'fleet:lease-renewal-s6');
  entry.model_why = 'reproduce <model> & compare';
  entry.account_why = 'login owns the fixture';
  const pinned = view(source, 'press');
  const free = clone(source);
  Object.assign(free.hosts.queue.entries.find((q) => q.qid === entry.qid), { host: '', pin_kind: '', pin_why: '' });
  ok('view: model and login reasons survive the adapter and are escaped on the pin tooltips; an entry with no host constraint keeps its any host',
    pinned.E.queue.find((q) => q.qid === entry.qid).modelWhy === entry.model_why &&
    /title="reproduce &lt;model&gt; &amp; compare">model pin/.test(pinned.html) &&
    /title="login owns the fixture">login pin/.test(pinned.html) &&
    /<span class="rt any">any host<\/span><span class="rt hard" title="reproduce &lt;model&gt; &amp; compare">model pin/.test(view(free, 'press').html));
  entry.pin_kind = '';
  entry.pinned_why = 'diverged work: keep local-only commits';
  const held = view(source, 'press').E.queue.find((q) => q.qid === entry.qid);
  entry.pin_kind = 'typed';   // a scoped --pin here carries the same hold (the landing review)
  const heldTyped = view(source, 'press').E.queue.find((q) => q.qid === entry.qid);
  ok('view: a diverged copy asks for reconciliation and offers no kick or raise, a typed pin\'s as well',
    held.state === 'needs branch reconciliation' && held.acts.join() === 'cancel' &&
    heldTyped.state === 'needs branch reconciliation' && heldTyped.acts.join() === 'cancel', heldTyped.state + ' ' + heldTyped.acts.join());
}
{
  const r = view(SRC, 'press');
  const T = text(r.html + r.head.h1 + r.head.sub);
  ok('view: the fixture renders every section, the tabs counted, no NaN, undefined or null in its text', ['e-needs', 'e-hosts', 'e-queue', 'e-logins', 'e-intake'].every((id) => r.html.indexOf('id="' + id + '"') >= 0) && (r.html.match(/data-esec=/g) || []).length === 6 && !/\bNaN\b|\bundefined\b|\bnull\b/.test(T), (T.match(/.{30}\b(NaN|undefined|null)\b.{30}/) || [''])[0]);
  ok('view: the head counts live runs and queued entries only (6 runs on 4 hosts; 9 wait; 1 claimed)', /6 runs at work on 4 hosts/.test(text(r.head.h1)) && /9 .*wait in the queue/.test(text(r.head.h1)) && /1 claimed/.test(r.head.h1), text(r.head.h1));
  const B = buttons(r.html);
  ok('view, the press road: every verified kind and Pin/Unpin drawn disabled; Kick and Settle live', B.filter((b) => /^(raise|cancel|end|limits|park|unpark|ceiling|pin|unpin)$/.test(b.kind)).every((b) => b.off) && B.some((b) => b.kind === 'kick' && !b.off) && B.some((b) => b.kind === 'settle' && !b.off), JSON.stringify(B.filter((b) => !b.off).map((b) => b.kind)));
  ok('view: Unpin only on the typed pin no login holds; none on the held pin, the kind-unread pin or the pinned finish', B.filter((b) => b.kind === 'unpin').map((b) => b.target).join() === 'fleet:lease-renewal-s6' && /kind unread/.test(r.html) && /held on host-c/.test(r.html), B.filter((b) => b.kind === 'unpin').map((b) => b.target).join());
  ok('view: a typed pin shows its pin_why on the --pin tooltip; a pinned finish keeps the fixed held words, never its pin_why (the ladder\'s hold text)', r.E.queue.find((q) => q.qid === 'fleet:lease-renewal-s6').pinWhy === 'live key on host-a' && /title="--pin: a typed pin, by session b1c2d3e4 \(live key on host-a\); only this host may claim it"/.test(r.html) && /held here: a finish is held where its landing must run/.test(r.html) && !/judged by this host/.test(r.html));
  ok('view: no Pin on a finish; the finish chip shown', !B.some((b) => b.kind === 'pin' && b.target === 'fleet:harbor-lights-land') && /class="rt need"[^>]*>finish</.test(r.html));
  ok('view: every source chip shows its age, the CI chip its desk; no path, no URL in the html', (r.html.match(/class="src /g) || []).length >= 5 && !/\/Users\/|\/home\/|https?:\/\//.test(r.html));
  r.v.verb('kick', 'host-a', 'fleet:lease-renewal-s6');
  const kx = r.sent[0] || {};
  ok('view: a press sends its envelope {kind, host, target} to helm act and shows it sent where the button stood (S5)', r.sent.length === 1 && kx.kind === 'kick' && kx.host === 'host-a' && kx.target === 'fleet:lease-renewal-s6' && kx.key === 'engine:kick:host-a:fleet:lease-renewal-s6'
    && /class="st park rcpt"[^>]*>sent: its host runs it at its next drain/.test(r.v.html()) && !/data-verb="e:kick:host-a:fleet:lease-renewal-s6"/.test(r.v.html()), JSON.stringify(r.sent));
  r.rc[kx.id] = { id: kx.id, state: 'done', detail: 'kick: 2 hosts kicked', ran_on: 'host-a', verb: 'dispatch --kick fleet:lease-renewal-s6' };
  ok('view: the receipt replaces it once the drain answers: done, the verb\'s last line and the host it ran on, with a clear', /class="st ok rcpt"[^>]*>done: kick: 2 hosts kicked · on host-a <button[^>]*data-clear="kick\|host-a\|fleet:lease-renewal-s6"/.test(r.v.html()), (r.v.html().match(/rcpt[^<]*/) || [''])[0]);
  r.rc[kx.id] = { id: kx.id, state: 'refused', why: 'dispatch --kick: refused from a confidential scope\'s checkout' };
  ok('  a refusal in the verb\'s own words', /class="st bad rcpt"[^>]*>refused: dispatch --kick: refused from a confidential scope&#39;s checkout/.test(r.v.html()));
  r.v.verb('clear', 'host-a', 'fleet:lease-renewal-s6', { getAttribute: () => 'kick|host-a|fleet:lease-renewal-s6' });
  ok('  cleared, the Kick button is back', /data-verb="e:kick:host-a:fleet:lease-renewal-s6"/.test(r.v.html()) && !r.V.everbs['kick|host-a|fleet:lease-renewal-s6']);
  r.v.verb('cancel', 'host-a', 'fleet:lease-renewal-s6');
  ok('view: a verified kind pressed off the token road is refused before anything is sent', /needs the token road/.test(r.said[r.said.length - 1] || '') && !r.V.everbs['cancel|host-a|fleet:lease-renewal-s6'] && r.sent.length === 1);
  ['limits', 'ceiling', 'pin', 'unpin'].forEach((k) => r.v.verb(k, 'host-a', k === 'limits' ? 'host-a' : 'fleet:intake-lanes-s3'));
  ok('  as are Limits, Ceiling, Pin and Unpin: nothing sent, no sheet opened', r.sent.length === 1 && !r.V.esheet && !r.V.eceil && !/class="esheet"/.test(r.v.html()));
}
for (const [limits, was, value] of [
  [{ avail: 10, rate: 50, segments: 75 }, 'avail=10,rate=50,segments=75', 'avail=10,rate=45,segments=75'],
  [{ segments: 75 }, 'segments=75', 'segments=72']
]) {
  const src = clone(SRC);
  src.hosts.hosts['host-a'].limits = limits;
  const r = view(src, 'token');
  r.v.verb('limits', 'host-a', 'host-a');
  const field = /data-lim="headroom" data-was="([^"]*)" value="([^"]*)"/.exec(r.v.html());
  ctx.document = fakeDoc({ lims: [{ lim: 'headroom', was: field && field[1], value }] });
  r.v.verb('sheetsave', 'host-a', 'host-a');
  delete ctx.document;
  ok('Limits shows and saves the whole headroom line ' + was, field && field[2] === was && r.sent.length === 1
    && r.sent[0].limit === 'headroom' && r.sent[0].was === was && r.sent[0].value === value, JSON.stringify(r.sent));
}
{
  const r = view(SRC, 'token');
  r.v.verb('end', 'host-a', 'lease-renewal-s6');
  ok('view: End, which no verb of the executor runs, is said unsent and sends nothing', r.sent.length === 0 && /End is not sent: no verb of the executor runs it yet/.test(r.said[0] || ''), r.said.join(' | '));
  r.v.verb('limits', 'host-a', 'host-a');
  const h = r.v.html();
  ok('view, the token road: Limits opens the host\'s sheet, each field as its row read it (cap 3, the headroom line whole, load 1.2); an unread one says so', r.V.esheet === 'host-a' && /class="esheet"/.test(h)
    && /data-lim="run-cap" data-was="3"/.test(h) && /data-lim="headroom" data-was="avail=15,swap=8,rate=8"/.test(h) && /data-lim="load-max" data-was="1.2"/.test(h) && !/check.slots/.test(h),
    (h.match(/data-lim="[^"]+" data-was="[^"]*"/g) || []).join(' '));
  ctx.document = fakeDoc({ lims: [{ lim: 'run-cap', was: '3', value: '4' }, { lim: 'headroom', was: 'avail=15,swap=8,rate=8', value: 'avail=15,swap=8,rate=8' }, { lim: 'load-max', was: '1.2', value: '' }] });
  r.v.verb('sheetsave', 'host-a', 'host-a');
  delete ctx.document;
  const lx = r.sent[0] || {};
  ok('  Save sends only the changed field, with the value it showed; an empty field is never an unset, an unchanged one never sent', r.sent.length === 1 && lx.kind === 'limits' && lx.host === 'host-a' && lx.limit === 'run-cap' && lx.value === '4' && lx.was === '3'
    && /data-k="ls-host-a-run-cap"><td[^]*?class="st park rcpt"/.test(r.v.html()), JSON.stringify(r.sent));
  r.v.escape();
  ok('  Escape closes the sheet', !r.V.esheet && !/class="esheet"/.test(r.v.html()));
  r.v.verb('ceiling', 'host-a', 'acct-a');
  ctx.document = fakeDoc({ ceil: { value: '85' } });
  r.v.verb('ceilsave', 'host-a', 'acct-a');
  ctx.document = fakeDoc({ ceil: { value: '120' } });
  r.v.verb('ceiling', 'host-a', 'acct-b'); r.v.verb('ceilsave', 'host-a', 'acct-b');
  delete ctx.document;
  const cx = r.sent[1] || {};
  ok('view, the token road: Ceiling asks a percent and sends {kind: ceiling, the login, the value}; 120 is refused on the page', cx.kind === 'ceiling' && cx.target === 'acct-a' && cx.value === '85' && r.sent.length === 2 && /1 to 100/.test(r.said[r.said.length - 1] || ''), JSON.stringify(r.sent) + ' ' + r.said.join(' | '));
}
{
  // the build review's fix round: the Ceiling shows no made-up value; a provisional receipt reads running while its verb
  // may still answer; a press its host never drained says so; one Save is one send; a written field's value stands
  const r = view(SRC, 'token');
  r.v.verb('ceiling', 'host-a', 'acct-a');
  const strip = r.v.html();
  ctx.document = fakeDoc({ ceil: { value: '' } });
  r.v.verb('ceilsave', 'host-a', 'acct-a');
  delete ctx.document;
  ok('view: the Ceiling opens empty, never a made-up 90, says its line stands over budgets.json, and an empty Set sends nothing',
    /data-ceil="acct-a" value="" placeholder/.test(strip) && !/data-ceil="acct-a" value="90"/.test(strip) && /stands over budgets\.json until regatta limit unset/.test(strip)
    && r.sent.length === 0 && /1 to 100/.test(r.said[r.said.length - 1] || ''), r.sent.length + ' ' + r.said.join(' | '));
  r.v.verb('ceilclose', '-', 'acct-a');
  r.v.verb('kick', 'host-a', 'fleet:lease-renewal-s6');
  const kid = r.sent[r.sent.length - 1].id, kk = 'kick|host-a|fleet:lease-renewal-s6';
  r.rc[kid] = { id: kid, state: 'failed', status: 'failed', provisional: true, at: Date.now() / 1000 - 30, why: 'its drain ended before the verb answered: the outcome is unknown' };
  const run = r.v.html().match(new RegExp('data-k="rc-' + kk.replace(/[^a-z0-9]/gi, '.') + '"[^]*?</span>'));
  ok('  a provisional receipt younger than its verb\'s bound reads running, with no clear button', !!run && /running/.test(run[0]) && !/data-clear/.test(run[0]) && !/>failed/.test(run[0]), run && run[0]);
  r.rc[kid].at = r.E.at - 3600;
  const old = r.v.html().match(new RegExp('data-k="rc-' + kk.replace(/[^a-z0-9]/gi, '.') + '"[^]*?</span>'));
  ok('  past its bound it reads outcome unknown, cleared by a click, never failed', !!old && /outcome unknown/.test(old[0]) && /data-clear/.test(old[0]), old && old[0]);
  const wallAt = r.E.at; r.E.at = Date.now() / 1000 - 3600; r.rc[kid].at = Date.now() / 1000 - 3000;
  const wall = r.v.html().match(new RegExp('data-k="rc-' + kk.replace(/[^a-z0-9]/gi, '.') + '"[^]*?</span>'));
  ok('  its age is read on the wall clock, never only the document\'s: an old document never holds a dead verb at running', !!wall && /outcome unknown/.test(wall[0]), wall && wall[0]);
  r.E.at = wallAt; r.rc[kid].at = r.E.at - 30; r.rc[kid].ended = true;
  const ended = r.v.html().match(new RegExp('data-k="rc-' + kk.replace(/[^a-z0-9]/gi, '.') + '"[^]*?</span>'));
  ok('  a verb killed past its bound (ended) reads outcome unknown at once, never running', !!ended && /outcome unknown/.test(ended[0]) && /data-clear/.test(ended[0]), ended && ended[0]);
  const p = view(SRC, 'press');
  p.v.verb('kick', 'host-a', 'fleet:lease-renewal-s6');
  ok('  a press just sent reads sent', /sent: its host runs it at its next drain/.test(text(p.v.html())));
  p.V.everbs[kk].at -= 700;
  ok('  a press its host took no drain of in ten minutes says not drained, and how to run it', /not drained: host-a took no drain of it in ten minutes/.test(text(p.v.html())) && /data-clear="kick/.test(p.v.html()));
  let calls = 0;
  const one = ctx.ENGINE_VIEW({ E: () => r.E, V: { esec: 'hosts' }, esc: esc, plural: (n, w) => n + ' ' + w, N: (k, x) => x, hhmm: () => '00:00', road: 'token', render: () => {}, url: () => {}, toast: () => {}, week: () => ({ pct: 1, line: '' }),
    send: (envs) => { calls++; return envs.map((e, i) => Object.assign({ id: 'one-' + calls + '-' + i }, e)); }, receipts: () => r.rc });
  one.verb('limits', 'host-a', 'host-a');
  ctx.document = fakeDoc({ lims: [{ lim: 'run-cap', was: '3', value: '4' }, { lim: 'load-max', was: '1.2', value: '1.5' }, { lim: 'headroom', was: 'avail=15', value: 'avail=15' }] });
  one.verb('sheetsave', 'host-a', 'host-a');
  delete ctx.document;
  ok('  one Save of two changed fields is one send (one POST, one drain), never a send per field', calls === 1);
  const cap = new RegExp('data-k="ls-host-a-run-cap"');
  r.rc['one-1-0'] = { id: 'one-1-0', state: 'done', status: 'done', detail: 'regatta limit: wharf-runs/run-cap set on host-a', at: r.E.at };
  const btn = { getAttribute: (a) => (a === 'data-clear' ? 'limits|host-a|host-a|run-cap' : null) };
  one.verb('clear', 'host-a', 'host-a|run-cap', btn);
  ok('  a written field cleared shows the value it wrote as its baseline, so the next Save\'s read-first meets it', cap.test(one.html()) && /data-lim="run-cap" data-was="4" value="4"/.test(one.html()), (one.html().match(/data-lim="run-cap"[^>]*>/) || [''])[0]);
}
{
  // the build review's round 1: Kick names the deploying host; Limits from Needs a hand opens where the sheet is drawn;
  // the sheet keeps what it read when it opened; no accessibility attribute the publish gate's word list reads; one
  // label on a press with no road
  const r = view(SRC, 'token'), K = buttons(r.html + view(SRC, 'token', 'needs').html).filter((b) => b.kind === 'kick');
  ok('view: every Kick names the deploying host (the one that reads the room), a pinned row\'s too', K.length > 2 && K.every((b) => b.host === 'host-a'), JSON.stringify(K.map((b) => b.host)));
  const nv = view(SRC, 'token', 'needs');
  nv.v.verb('limits', 'node-1', 'node-1');
  ok('view: Limits pressed on the Needs tab moves to the Hosts tab, where the sheet is drawn', nv.V.esec === 'hosts' && nv.V.esheet === 'node-1' && /data-sheet="node-1"/.test(nv.v.html()));
  const was = nv.V.esheetWas['run-cap'];
  nv.E.hosts.find((x) => x.id === 'node-1').limits.cap = 9;
  ok('  a poll that moves the row under the open sheet never moves what it shows or sends as was', /data-lim="run-cap" data-was="/.test(nv.v.html()) && new RegExp('data-lim="run-cap" data-was="' + was + '"').test(nv.v.html()) && was !== '9', was);
  nv.v.escape();
  ok('  Escape closes it and forgets what it read', !nv.V.esheet && !nv.V.esheetWas);
  const acc = new RegExp('ar' + 'ia-');   // in parts: the literal is a hit of the publish gate's word list (AGENTS.md)
  ok('view: no accessibility attribute the publish gate reads, in any tab\'s html', !acc.test(r.html + nv.v.html() + view(SRC, 'token', 'hosts').html));
  const bare = ctx.ENGINE_VIEW({ E: () => ADAPT(SRC, NOW), V: { esec: 'all' }, esc: esc, plural: (n, w) => n + ' ' + w, N: (k, x) => x, hhmm: () => '00:00', road: 'press', render: () => {}, url: () => {}, toast: () => {}, week: () => ({ pct: 1, line: '' }) });
  bare.verb('kick', 'host-a', 'fleet:lease-renewal-s6');
  ok('view: a press with no road says so once', /not sent: this page has no road/.test(bare.html()) && !/not sent: not sent/.test(bare.html()));
}
{
  const r = view(SRC, 'token');
  const B = buttons(r.html);
  ok('view, the token road: Pin and Unpin enabled and confirm first; the Pin confirm says a typed pin its --next inherits, and its yes sends the pin with pinned from the board', B.some((b) => b.kind === 'unpin' && !b.off) && B.some((b) => b.kind === 'pin' && !b.off) && (r.v.verb('pin', 'host-a', 'fleet:intake-lanes-s3'), /typed --pin \(pinned from the board\)/.test(r.v.html()) && /--next inherits the pin/.test(r.v.html())) && (r.v.escape(), !/class="econfirm"/.test(r.v.html())) && (r.v.verb('pin', 'host-a', 'fleet:intake-lanes-s3'), r.v.verb('ok', 'host-a', 'fleet:intake-lanes-s3'), r.sent.length === 1 && r.sent[0].kind === 'pin' && r.sent[0].host === 'host-a' && r.sent[0].target === 'fleet:intake-lanes-s3' && r.sent[0].why === 'pinned from the board' && !!r.V.everbs['pin|host-a|fleet:intake-lanes-s3']));
}
{
  const s = clone(SRC); s.hosts.queue.entries[0].pin_login = true;
  const r = view(s, 'token');
  r.v.verb('unpin', 'host-a', 'fleet:lease-renewal-s6');
  ok('view: a named login keeps Unpin, and its confirm preserves the independent login constraint', buttons(r.html).some((b) => b.kind === 'unpin' && !b.off) && /named login constraint stays/.test(r.v.html()) && !/no login holds it|repin never moves/.test(r.v.html()));
}
{
  const s = clone(SRC); s.sources = { hosts: { state: 'unread', at: null }, ops: { state: 'unread' }, intake: { state: 'unread' } }; s.ops = null; s.intake = null;
  const r = view(s, 'press'), T = text(r.html + r.head.h1 + r.head.sub);
  ok('view, every source unread: the head says the hosts did not read, the sections say unread, no "0 runs" and no count of 0 hosts', /did not read/.test(r.head.h1) && !/\b0 runs\b/.test(T) && /Hosts <b>\?<\/b>/.test(r.html) && /The fleet queue <b>\?<\/b>/.test(r.html) && /Intake <b>\?<\/b>/.test(r.html) && (T.match(/unread/g) || []).length >= 6, T.slice(0, 200));
}
{
  const r = view(Object.assign(clone(SRC), { ops: OFF.ops, intake: OFF.intake }), 'press'), T = text(r.html);
  ok('view, the desk off: CI and Intake say off in fixed words, never a path or 0 %', /off: no desk sample on this host/.test(T) && /off: no intake on this host/.test(T) && !/<home>|ops\.jsonl/.test(r.html) && !/CI at 0 %|>0 <small>%/.test(r.html), (T.match(/.{40}(0 %|ops\.jsonl).{20}/) || [T.slice(0, 120)])[0]);
}
{
  const r = view(SRC, 'press', 'queue');
  ok('view: ?sec=queue shows the queue alone, no capacity row', /id="e-queue"/.test(r.html) && !/id="e-hosts"/.test(r.html) && !/class="kpis/.test(r.html));
}

// 10. the round-2 review's cases
{
  const s = clone(SRC); s.hosts.hosts['node-1'].at = NOW - 1815;
  ok('staleness by engine_sig\'s rule exactly: a row 1815 s old at the document\'s time reads unread (seconds, no rounding)', ADAPT(s, NOW).hosts.find((h) => h.id === 'node-1').state === 'unread');
  const t = clone(SRC); t.hosts.queue.fence_unreadable = true; t.hosts.queue.entries = []; t.hosts.queue.dropped = 10;
  const r = view(t, 'press', 'queue'), T = text(r.html);
  ok('a torn registry: the queue section says unknown, not empty, with no counts and no "in confidential scopes"', /the registry did not read, so no entry is judged or shown/.test(T) && !/every entry dropped/.test(T) && !/is empty/.test(T) && !/\b0 wait\b/.test(T) && !/confidential scopes/.test(T), T.slice(0, 220));
  const u = clone(SRC); ['host-a', 'host-b', 'node-2'].forEach((k) => { u.hosts.hosts[k].headroom.room = false; }); u.hosts.hosts['node-1'].slots = { busy: null, cap: 4, reserved: 0 }; u.hosts.hosts['node-1'].runs = null;
  const E1 = ADAPT(u, NOW), Q1 = Object.fromEntries(E1.queue.map((q) => [q.qid, q]));
  ok('slots unread: the host never has room (no "claimable" on it), and its runs line says no slot count', !/claimable: node-1/.test(Q1['fleet:intake-lanes-s3'].state) && E1.needs.some((n) => /node-1: its runs are unread \(no dispatch-rc there\)$/.test(n.text)), Q1['fleet:intake-lanes-s3'].state);
  const v = clone(SRC); Object.values(v.budgets.accounts).forEach((a) => { delete a.week_share; }); delete v.ops.row.budget['org-minutes'];
  const r2 = view(v, 'press');
  ok('no budget with a week share, the desk read fine: "no week share set", never "CI unread"', r2.E.ops.ci === null && r2.E.ciRead && /no week share set/.test(text(r2.head.sub)) && !/CI unread/.test(text(r2.head.sub + r2.html)), text(r2.head.sub));
  const un = clone(SRC), before = view(un, 'press'); un.hosts.hosts['host-a'].fence = { confined: 8, unreadable: true }; un.hosts.hosts['host-a'].runs = [];
  const ru = view(un, 'press'), Tu = text(ru.head.h1 + ' ' + ru.head.sub), Cu = text(ru.html);
  ok('a host whose registry did not read: its card says 8 runs not judged, and neither card nor head calls them confidential (names-open S19)',
    /the registry did not read: 8 runs not judged \(\d+ of \d+ slots busy\)/.test(Cu) && !/8 runs? in a confidential/.test(Cu) && !/8 confidential|8 runs in confidential/.test(Tu) && !/every run dropped/.test(Cu) && /1 confidential, counted/.test(text(before.head.h1)), Tu);
  const two = clone(SRC); two.hosts.hosts['host-a'].fence = { confined: 0, unreadable: true, runs_unread: true }; two.hosts.hosts['host-a'].runs = null;
  const rt = view(two, 'press'), Ct = text(rt.html), line = (e) => (e.needs.find((n) => /^host-a: its runs/.test(n.text)) || {}).text || '';
  ok('a host with no dispatch-rc whose registry did not read either: Needs and its card name both causes, and a torn registry alone names no dispatch-rc',
    /^host-a: its runs are unread \(no dispatch-rc there, and the registry did not read\); \d+ of \d+ slots busy$/.test(line(rt.E)) && /the registry did not read: its runs are not judged \(\d+ of \d+ slots busy\) · no dispatch-rc on this host/.test(Ct) && !/dispatch-rc/.test(line(ru.E)) && !/slots busy\) · no dispatch-rc/.test(Cu), line(rt.E));
  const w = clone(SRC); w.hosts.hosts['node-1'].runs[0].started = 0;
  const r3 = view(w, 'press');
  ok('a run whose record has no start (hosts writes 0): since unknown, "started ?", never decades', r3.E.hosts.find((h) => h.id === 'node-1').runsList[0].since === null && /started \?/.test(r3.html) && !/\d{5,}(\.\d)? h/.test(text(r3.html)));
  const x = clone(SRC); x.ops.row.budget['runner-minutes'] = { state: 'ok', used: 2900, week_used: 100, unit: 'minutes', net_amount: 0 }; delete x.budgets.accounts['runner-minutes'].month_minutes; x.budgets.accounts['runner-minutes'].month_credits = 3000;
  const bx = ADAPT(x, NOW).ops.ci_budgets.find((b) => b.name === 'runner-minutes');
  ok('a minutes budget takes the minutes cap alone, as ops does: no month_minutes, no cap, no level', bx.cap === null && bx.level === null, JSON.stringify([bx.cap, bx.level]));
  const y = clone(SRC); y.intake.guarded = { deadman: 1, bug: 2 };
  const Ey = ADAPT(y, NOW);
  ok('guarded Intake cards: counted (3), a guarded deadman among the alarms (4), never listed', Ey.intakeGuarded === 3 && Ey.alarms === 4 && Ey.intake.length === 7, Ey.intakeGuarded + ' ' + Ey.alarms);
  const z = clone(SRC); z.hosts.queue.entries[8].pin_kind = ''; const z2 = clone(SRC); z2.hosts.queue.entries[8].pin_kind = null;
  ok('a pin of no known kind (pin_kind "" or null, no pinned_why) reads unknown, never held', ADAPT(z, NOW).queue.find((q) => q.qid === 'fleet:lantern-s2').pinKind === null && ADAPT(z2, NOW).queue.find((q) => q.qid === 'fleet:lantern-s2').pinKind === null);
}

// 11. the round-3 review's cases
{
  const a = clone(SRC); a.ops.row.budget = null;
  const r = view(a, 'press');
  ok('a budget read that did not answer (row.budget null): CI unread with a Needs line, never "no week share"', !r.E.ciRead && /CI unread/.test(text(r.head.sub)) && !/no week share/.test(text(r.html + r.head.sub)) && r.E.needs.some((n) => /budget read did not answer/.test(n.text)));
  const b = clone(SRC); b.hosts.queue.guard_unread = true; b.hosts.queue.entries = []; b.hosts.queue.dropped = 9;
  const r2 = view(b, 'press', 'queue'), T2 = text(r2.html);
  ok('a guarded list that did not read: the queue unknown, not empty, in its own words; never "in confidential scopes"', r2.E.queueUnknown && /the guarded list did not read/.test(T2) && !/is empty/.test(T2) && !/confidential/.test(T2), T2.slice(0, 200));
  const c = clone(SRC); c.ops.age_s = 300; c.ops.row.as_of = NOW - 300;
  const late = ADAPT(c, NOW + 3600);
  ok('the CI chip ages on the viewer\'s clock from the row\'s as_of: 65 min an hour after the poll, never a frozen 5', late.sources.ci.age === 65, late.sources.ci.age);
}

// 8e. the finish review's cases: every awake host's slots unread, a cap of 0, no login in the answer, no hosts tool
{
  const z = clone(SRC), h1 = z.hosts.hosts['node-1'], h2 = clone(h1);
  Object.assign(h1, { slots: { busy: 3, cap: 0, reserved: 0 } }); Object.assign(h2, { host: 'node-2', runs: [], slots: { busy: 1, cap: 3, reserved: 0 } });
  z.hosts.hosts = { 'node-1': h1, 'node-2': h2 };
  const tile = view(z, 'press').v.html().split('data-k="kp-ci"')[0].split('data-k="kp-slots"')[1];
  ok('a paused host still finishing 3 runs: the tile counts the rest against the caps, and says the 3 apart', /1 \/ 3/.test(text(tile)) && /2 free/.test(text(tile)) && /3 over a host's cap/.test(text(tile)) && /width:33/.test(tile), tile.slice(0, 400));
  const s = clone(SRC); Object.values(s.hosts.hosts).forEach((r) => { if (r && typeof r === 'object') r.slots = { busy: null, cap: null, reserved: null }; });
  const r1 = view(s, 'press');
  ok('every awake host\'s slots unread: runs unknown, never "0 runs at work"; the capacity tile unread', r1.E.ops.runsUnknown && /runs unread/.test(text(r1.head.h1)) && !/\b0 runs at work/.test(text(r1.head.h1)), text(r1.head.h1));
  const p = clone(SRC); p.hosts.hosts['node-1'].slots = { busy: null, cap: 4, reserved: 1 };
  ok('some hosts\' slots unread: the head says at least', /at least \d+ runs at work/.test(text(view(p, 'press').head.h1)), text(view(p, 'press').head.h1));
  const x = clone(SRC); x.ops.row.budget['runner-minutes'] = { state: 'ok', used: 10, week_used: 1, unit: 'minutes', net_amount: 0 }; x.budgets.accounts['runner-minutes'].month_minutes = 0;
  const bx = ADAPT(x, NOW).ops.ci_budgets.find((b) => b.name === 'runner-minutes');
  ok('a cap of 0 is no cap, as ops\' read_budget: no level, never "into its reserve"', bx.cap === null && bx.level === null, JSON.stringify([bx.cap, bx.level]));
  const l = clone(SRC); l.hosts.logins = [];
  const El = ADAPT(l, NOW);
  ok('no login in the answer (account limits may have failed): the chip unread, never "just now"', El.sources.logins.unread && El.sources.logins.age === null);
  const o = clone(SRC); o.sources = Object.assign({}, o.sources || {}, { hosts: { state: 'off', at: null } }); o.hosts = null;
  const Eo = ADAPT(o, NOW);
  ok('no hosts tool on this host: the hosts source off, no red Needs line', Eo.sources.hosts.off && !Eo.sources.hosts.unread && !Eo.needs.some((n) => /hosts did not read/.test(n.text)));
}

// names-open S10: a confidential scope's entry and run come by their names and times alone (hosts' confined_entry), so the
// page offers no act on them (no key, no host to act on) and claims no host for the entry
{
  const r = clone(SRC);
  r.hosts.queue.entries.push({ qid: 'fleet:harbor--survey', topic: 'survey', repo: 'harbor', state: 'queued', priority: null, kind: null, attempts: 0, queued_at: NOW - 26 * 3600, confidential: true });
  r.hosts.hosts['host-a'].runs.push({ topic: null, repo: 'harbor', login: null, started: NOW - 600, state: 'busy', session: null, confidential: true });
  const Ec = ADAPT(r, NOW), q = Ec.queue.find((x) => x.qid === 'fleet:harbor--survey');
  ok('a confidential scope\'s entry: its names and state, no act, never bad for its age', q && q.repo === 'harbor' && q.state === 'queued · a confidential scope\'s' && q.tone === 'wait' && q.acts.length === 0, q && [q.repo, q.state, q.tone, q.acts].join(' | '));
  const run = Ec.hosts.find((x) => x.id === 'host-a').runsList.find((x) => x.repo === 'harbor');
  ok('a confidential run with no topic: a row by its repo, no login, never an error', run && run.login === null && run.topic === '?', JSON.stringify(run));
}
// ask-resume-road S1: a build kept `relayed` for its skipper's answer, a day old — waiting, never bad, Cancel only,
// neither queued nor claimed, never in Needs a hand
{
  const r = clone(SRC);
  r.hosts.queue.entries.push({ qid: 'fleet:resume-s1', key: 'quay:resume-s1', topic: 'resume-s1', repo: 'quay', state: 'relayed', priority: 'high', kind: 'step', host: '', pin_kind: '', by: 'd4e5f6a7', prefer: 'host-a', prefer_off: NOW - 25 * 3600, running_on: null, queued_at: NOW - 26 * 3600, put_at: NOW - 26 * 3600, claimed_at: null, claimed_by: null, attempts: 1, needs: ['macos'], after: [], last_refusal: null, refused_by: {}, ran_on: 'host-a', relayed_at: NOW - 24 * 3600 });
  const Er = ADAPT(r, NOW), q = Er.queue.find((x) => x.qid === 'fleet:resume-s1'), E0 = ADAPT(SRC, NOW);
  ok('a day-old relayed entry: "relayed · waits for an answer", tone wait (never bad: no 12 h age rule), Cancel only', q && q.state === 'relayed · waits for an answer' && q.tone === 'wait' && q.acts.join() === 'cancel' && !/waiting \d+ h/.test(q.why) && !/released/.test(q.why) && /on host-a relayed an ask/.test(q.why), q && JSON.stringify([q.state, q.tone, q.acts, q.why]));
  const rv = view(r, 'press', 'queue'), row = (rv.html.match(/<tr class="erow" data-k="q-[^"]*resume-s1[^"]*">[\s\S]*?<\/tr>/) || [''])[0];
  ok('view: the relayed row says no host claims it — no --on chip from its kept prefer, no "any host", no red age cell', /no host: waits for an answer/.test(row) && !/--on /.test(row) && !/any host</.test(row) && !/t-bad/.test(row) && q.on === null, row.slice(0, 300));
  ok('  neither queued nor claimed (the headline counts both), and in no Needs line', Er.queued.length === E0.queued.length && Er.claimed.length === E0.claimed.length && Er.queue.length === E0.queue.length + 1 && !Er.needs.some((n) => /resume-s1/.test(n.text)), Er.queued.length + '/' + Er.claimed.length);
}

// queue-no-eat S3: a ledger job parked built (waiting for its landing), two days old — waiting, never bad, Cancel only,
// neither queued nor claimed, never in Needs a hand, its park in hosts' fixed words
{
  const r = clone(SRC);
  r.hosts.queue.entries.push({ qid: 'fleet:parked-s3', key: 'quay:parked-s3', topic: 'parked-s3', repo: 'quay', state: 'parked', priority: 'normal', kind: 'step', host: '', pin_kind: '', by: 'd4e5f6a7', prefer: 'host-a', prefer_off: null, running_on: null, queued_at: NOW - 48 * 3600, put_at: NOW - 48 * 3600, claimed_at: null, claimed_by: null, attempts: 1, needs: [], after: [], last_refusal: null, refused_by: {}, ran_on: 'host-a', park: 'built: its landing takes it' });
  const Ep = ADAPT(r, NOW), q = Ep.queue.find((x) => x.qid === 'fleet:parked-s3'), E0 = ADAPT(SRC, NOW);
  // park-prevention S5: built work is shown as built, no person's park
  ok('a two-day-old built entry: "built · its landing takes it", tone ok (no 12 h age rule), Cancel only', q && q.state === 'built · its landing takes it' && q.tone === 'ok' && q.built && q.acts.join() === 'cancel' && !/waiting \d+ h/.test(q.why) && q.on === null, q && JSON.stringify([q.state, q.tone, q.acts, q.why]));
  const pv = view(r, 'press', 'queue'), row = (pv.html.match(/<tr class="erow" data-k="q-[^"]*parked-s3[^"]*">[\s\S]*?<\/tr>/) || [''])[0];
  ok('view: the built row says no host claims it, built, no "any host", no red cell', /no host: built/.test(row) && !/no host: parked/.test(row) && !/any host</.test(row) && !/t-bad/.test(row), row.slice(0, 300));
  const r2 = clone(SRC);
  r2.hosts.queue.entries.push(Object.assign({}, r.hosts.queue.entries[r.hosts.queue.entries.length - 1], { park: 'its budget is spent' }));
  const q2 = ADAPT(r2, NOW).queue.find((x) => x.qid === 'fleet:parked-s3');
  ok('  a park that is no built work stays "parked · …", tone wait', q2 && q2.state === 'parked · its budget is spent' && q2.tone === 'wait' && !q2.built, q2 && JSON.stringify([q2.state, q2.tone]));
  ok('  neither queued nor claimed, and in no Needs line', Ep.queued.length === E0.queued.length && Ep.claimed.length === E0.claimed.length && Ep.queue.length === E0.queue.length + 1 && !Ep.needs.some((n) => /parked-s3/.test(n.text)));
}

// queue-no-eat S3's landing review, round 2: `keep` is built in (every ledger put carries it once protocol 3 is on) and no
// features row lists it, so it is no need: the row says "any host", never "needs keep: no awake host lists it"
{
  const r = clone(SRC);
  Object.keys(r.hosts.hosts).forEach((h) => { r.hosts.hosts[h].features = []; });
  r.hosts.queue.entries.push({ qid: 'fleet:keep-s3', key: 'quay:keep-s3', topic: 'keep-s3', repo: 'quay', state: 'queued', priority: 'normal', kind: 'step', host: '', queued_at: NOW - 60, attempts: 0, needs: ['keep'], after: [], refused_by: {} });
  r.hosts.queue.entries.push({ qid: 'fleet:keepmac-s3', key: 'quay:keepmac-s3', topic: 'keepmac-s3', repo: 'quay', state: 'queued', priority: 'normal', kind: 'step', host: '', queued_at: NOW - 60, attempts: 0, needs: ['keep', 'macos'], after: [], refused_by: {} });
  const Ek = ADAPT(r, NOW), q = Ek.queue.find((x) => x.qid === 'fleet:keep-s3'), qm = Ek.queue.find((x) => x.qid === 'fleet:keepmac-s3');
  ok('a ledger put\'s built-in keep need: no chip, no "needs keep", a real need beside it kept alone', q && q.needs === null && q.needList.length === 0 && !/needs keep/.test(q.why) && qm && qm.needs === 'macos' && qm.needList.join() === 'macos', q && JSON.stringify([q.needs, q.why, qm && qm.needs]));
  const kv = view(r, 'press', 'queue'), row = (kv.html.match(/<tr class="erow" data-k="q-[^"]*keep-s3[^"]*">[\s\S]*?<\/tr>/) || [''])[0];
  ok('view: the keep row reads "any host", no "needs keep" chip', /any host</.test(row) && !/needs keep/.test(row), row.slice(0, 300));
}

// board-fixes (2026-11-14): the machines that build lead the Hosts list; CI runners sit in their own group; a host quiet
// for days leaves the lead for a folded group and one Needs line names them all with the verb that retires a host
{
  const r = clone(SRC);
  r.hosts.hosts['ci-runner-1'] = Object.assign(clone(r.hosts.hosts['node-1']), { host: 'ci-runner-1', ci: true, source: 'ref', at: NOW - 600 });
  r.hosts.hosts['old-box'] = Object.assign(clone(r.hosts.hosts['node-1']), { host: 'old-box', source: 'ref', at: NOW - 104 * 3600 });
  r.hosts.hosts['old-runner'] = Object.assign(clone(r.hosts.hosts['node-1']), { host: 'old-runner', ci: true, source: 'ref', at: NOW - 60 * 3600 });
  const E = ADAPT(r, NOW), ids = E.hosts.map((x) => x.id + ':' + x.group);
  ok('the hosts in groups: this host first, the machines that build, then the CI runners, then the quiet ones', ids[0] === 'host-a:build'
    && ids.indexOf('ci-runner-1:ci') > ids.indexOf('node-2:build') && ids.indexOf('old-box:quiet') > ids.indexOf('ci-runner-1:ci')
    && E.hosts.filter((x) => x.group === 'quiet').map((x) => x.id).join() === 'old-box,old-runner', ids.join(' '));
  const q = E.needs.filter((n) => /old-box|old-runner/.test(n.text));
  ok('  the quiet hosts are one Needs line, naming each and dispatch-queue retire; no line of their own', q.length === 1
    && /2 hosts have sent no sample for over 48 h \(old-box, old-runner\)/.test(q[0].text) && /dispatch-queue retire HOST/.test(q[0].text), q.map((n) => n.text).join(' | '));
  ok('  a CI runner that samples is no Needs line', !E.needs.some((n) => /ci-runner-1/.test(n.text)));
  ok('  host-c, unread 3.2 h, is not quiet: its own line stays', E.needs.some((n) => /^host-c: no sample for/.test(n.text)) && !E.hosts.find((x) => x.id === 'host-c').quiet);
  const v = view(r, 'press', 'hosts').html;
  const at = (k) => v.indexOf('data-k="' + k + '"');
  ok('view: Hosts counts the build and CI hosts, the CI runners under their own head, the quiet ones folded last', /Hosts <b>7<\/b>/.test(v) && at('eh-build') >= 0 && at('eh-ci-h') > at('eh-build') && at('eh-quiet') > at('eh-ci')
    && /<details class="hgrp quiet"/.test(v) && v.indexOf('h-old-box') > at('eh-quiet') && v.indexOf('h-ci-runner-1') > at('eh-ci') && v.indexOf('h-ci-runner-1') < at('eh-quiet'), (v.match(/Hosts <b>\d+<\/b>/) || [''])[0]);
  const E0 = ADAPT(SRC, NOW);
  ok('  with no CI and no quiet host, no group heads at all', !/eh-ci-h|eh-quiet/.test(view(SRC, 'press', 'hosts').html) && E0.hosts.every((x) => x.group === 'build'));
}

// 10. S5's two charts, the Hosts tab only: each host's load per core from its row's history, each login's week from the
//     usage log; a source that did not read says unread, never a line at zero
{
  const paths = (h, k) => { const m = h.split('data-k="' + k + '"')[1] || ''; return (m.split('</svg>')[0].match(/<path d="[^"]*"/g) || []); };
  const all = view(SRC, 'press').html, hv = view(SRC, 'press', 'hosts').html;
  ok('charts: drawn on the Hosts tab, never on All or another tab', !/id="e-charts"/.test(all) && /id="e-charts"/.test(hv) && !/id="e-charts"/.test(view(SRC, 'press', 'queue').html));
  const withH = ADAPT(SRC, NOW).hosts.filter((x) => x.group !== 'quiet' && x.history.length).length;
  ok('  the load chart: a line per host with a history, no NaN in its drawing', paths(hv, 'ec-load').length === withH && withH > 0 && !/NaN/.test(hv.split('data-k="ec-load"')[1].split('</svg>')[0]), paths(hv, 'ec-load').length + ' of ' + withH);
  const g = clone(SRC); g.hosts.hosts['host-a'].history = []; const k1 = Object.keys(g.hosts.hosts).find((n) => n !== 'host-a' && (g.hosts.hosts[n].history || []).length > 3);
  g.hosts.hosts[k1].history[2][1] = null;
  const gv = view(g, 'press', 'hosts').html, kp = paths(gv, 'ec-load').find((d) => true) || '';
  ok('  a host with no history is named unread, never drawn at zero; a sample with no load breaks its line', /no history: [^<]*host-a[^<]* — unread, never idle/.test(gv) && paths(gv, 'ec-load').length === withH - 1
    && paths(gv, 'ec-load').some((d) => (d.match(/M/g) || []).length === 2), (gv.match(/no history[^<]*/) || [''])[0]);
  ok('  the usage log absent from the document (an older poll): unread, never zero', /unread<\/span>: the usage log did not read at the poll/.test(hv) && paths(hv, 'ec-burn').length === 0 && ADAPT(SRC, NOW).usage.state === 'unread');
  const o = clone(SRC); o.sources = Object.assign({}, o.sources || {}, { usage: { state: 'off', at: null } });
  ok('  no usage-report on this host: off, said apart from unread', /off: no usage-report on this host/.test(view(o, 'press', 'hosts').html) && ADAPT(o, NOW).usage.state === 'off');
  const u = clone(SRC); u.sources = Object.assign({}, u.sources || {}, { usage: { state: 'ok', at: NOW - 300 } });
  u.usage = { days: 7, logins: [{ id: '1a2b3c4d', plan: 'Max 20x', points: [[NOW - 3 * 86400, 20, 5], [NOW - 2 * 86400, null, 9], [NOW - 86400, 41, 30], [NOW - 3600, 54, 31]] },
                                 { id: '5e6f7a8b', plan: 'Pro', points: [[NOW - 86400, null, 3]] }, { id: 'bad', points: [['x', 1, 2]] }] };
  const U = ADAPT(u, NOW).usage, uv = view(u, 'press', 'hosts').html;
  ok('  the adapter keeps each login\'s points, a missing percent null, a point with no time dropped', U.state === 'ok' && U.logins.length === 3 && U.logins[0].points[1][1] === null && U.logins[2].points.length === 0, JSON.stringify(U.logins.map((l) => l.points.length)));
  ok('  the logins chart: a line per login with a week reading, broken where a sample lacks one, against the 90 % mark; a login with none is not drawn', paths(uv, 'ec-burn').length === 1 && (paths(uv, 'ec-burn')[0].match(/M/g) || []).length === 2
    && /Max 20x · 1a2b3c4d/.test(uv) && !/Pro · 5e6f7a8b/.test(uv.split('data-k="ec-burn"')[1]) && /stroke-dasharray="3 3"/.test(uv.split('data-k="ec-burn"')[1].split('</svg>')[0]) && /class="src park" data-k="src-usage"/.test(uv), paths(uv, 'ec-burn').join(' '));
  const z = clone(u); z.usage.logins = [];
  ok('  a usage log that read with no sample in its days says so', /no plan sample in the last 7 days/.test(view(z, 'press', 'hosts').html));
  const hu = clone(SRC); hu.sources = Object.assign({}, hu.sources || {}, { hosts: { state: 'unread', at: null } });
  ok('  the hosts unread: the load chart says so, never an empty chart', /unread<\/span>: the hosts did not read at the poll, so no host.s history is shown/.test(view(hu, 'press', 'hosts').html));
}

// The shell's actual receipt merges, with only storage, the live anchor and unrelated UI mocked.
{
  const board = fs.readFileSync(path.join(__dirname, '..', 'bin', 'board.js'), 'utf8');
  const mergeStart = board.indexOf('  function keepRung('), mergeEnd = board.indexOf('  function formatReceipt(', mergeStart);
  const takeStart = board.indexOf('  function takeReceipts('), takeEnd = board.indexOf("  if (document.addEventListener) document.addEventListener('ss:live'", takeStart);
  if (mergeStart < 0 || mergeEnd < 0 || takeStart < 0 || takeEnd < 0) throw new Error('the shell receipt merge functions moved');
  const make = () => {
    let stored = '{}', anchor = '{}';
    const c = { S: {}, memReceipts: {}, ts: (t) => typeof t === 'number' ? t * 1000 : Date.parse(t),
      Date: { now: () => NOW * 1000 }, drafts: () => ({}), clearDrained: () => {}, render: () => {}, toast: () => {}, actReceiptText: () => '',
      localStorage: { getItem: () => stored, setItem: (k, v) => { stored = v; } },
      document: { getElementById: () => ({ getAttribute: () => anchor }) } };
    vm.createContext(c);
    vm.runInContext(board.slice(mergeStart, mergeEnd) + board.slice(takeStart, takeEnd), c);
    return { c, store: (v) => { stored = JSON.stringify(v); }, anchor: (v) => { anchor = JSON.stringify(v); } };
  };
  const kinds = ['kick', 'settle', 'pin', 'unpin', 'cancel', 'limits', 'ceiling'];
  const mergeLayer = (layer, base, incoming) => {
    const { c, store, anchor } = make(), map = { op: incoming };
    c.putReceipts({ op: base });
    if (layer === 'storage') store(map);
    if (layer === 'memory') { c.memReceipts = map; store({ op: base }); }
    if (layer === 'anchor') anchor(map);
    if (layer === 'poll') c.S.receipts = map;
    if (layer === 'takeReceipts') c.takeReceipts(map);
    return c.receipts().op;
  };
  for (const layer of ['storage', 'memory', 'anchor', 'poll', 'takeReceipts']) {
    const kept = kinds.every((kind) => {
      const { c, store, anchor } = make();
      const done = { id: 'engine-op', kind, state: 'done', at: NOW - 100 };
      const old = Object.assign({}, done, { state: 'failed', at: NOW - 200, why: 'the outcome is unknown' });
      c.putReceipts({ 'engine-op': done });
      const map = { 'engine-op': old };
      if (layer === 'storage') store(map);
      if (layer === 'memory') { c.memReceipts = map; store({ 'engine-op': done }); }
      if (layer === 'anchor') anchor(map);
      if (layer === 'poll') c.S.receipts = map;
      if (layer === 'takeReceipts') c.takeReceipts(map);
      const r = c.receipts()['engine-op'];
      return r.state === 'done' && r.at === done.at;
    });
    ok('shell receipts: older preliminary failures from ' + layer + ' never replace newer Engine POST results (every kind)', kept);
    const ranked = ['done', 'refused', 'failed', 'pending'].every((state) => {
      const final = { id: 'op', kind: 'limits', state, at: NOW - 100.2 };
      return [
        { state: 'sent', at: NOW - 100 }, // the browser rounded up, past the server's final timestamp
        { state: 'refused', transport: true, at: NOW - 90 },
        { state: 'failed', provisional: true, at: final.at },
        { state: 'failed', why: 'its drain ended before the verb answered: the outcome is unknown', at: final.at }
      ].every((rung) => {
        const lower = Object.assign({ id: 'op', kind: 'limits' }, rung);
        return [mergeLayer(layer, final, lower), mergeLayer(layer, lower, final)]
          .every((r) => r.state === state && r.at === final.at && !r.provisional && !r.transport);
      });
    });
    ok('shell receipts: server outcomes outrank rounded client clocks and tied provisional failures through ' + layer, ranked);
  }
  const { c } = make();
  c.putReceipts({ op: { id: 'op', kind: 'kick', state: 'failed', at: NOW - 200 } });
  c.takeReceipts({ op: { id: 'op', kind: 'kick', state: 'done', at: NOW - 100 } });
  ok('shell receipts: a newer Engine result replaces the preliminary failure', c.receipts().op.state === 'done');
  c.putReceipts({ op: { id: 'op', kind: 'cancel', state: 'pending', at: NOW - 200 } });
  c.takeReceipts({ op: { id: 'op', kind: 'cancel', state: 'refused', at: NOW - 100 } });
  ok('shell receipts: a newer Engine refusal replaces pending, independently of document rungs', c.receipts().op.state === 'refused');
  c.putReceipts({ doc: { id: 'doc', kind: 'answer', state: 'pushed', at: NOW - 200 } });
  c.takeReceipts({ doc: { id: 'doc', kind: 'answer', state: 'committed', at: NOW - 100 } });
  ok('shell receipts: a document keeps its pushed rung against another host\'s committed rung', c.receipts().doc.state === 'pushed');

  // Route real keyboard events through the shell's actual capture handler, then through the Engine cleanup.
  const keyStart = board.indexOf("  document.addEventListener('keydown',"), keyEnd = board.indexOf('  var lastW', keyStart);
  if (keyStart < 0 || keyEnd < 0) throw new Error('the shell keyboard handler moved');
  for (const control of ['limits', 'ceiling']) {
    const r = view(SRC, 'token');
    r.v.verb(control, 'host-a', control === 'limits' ? 'host-a' : 'acct-a');
    let listener, calls = 0;
    const dom = { activeElement: null, querySelectorAll: () => [input] };
    const input = { value: '8', defaultValue: control === 'limits' ? '3' : '90',
      closest: (s) => /input, textarea|\[data-sheet\], \.eceil/.test(s) || s === (control === 'limits' ? '[data-sheet]' : '.eceil') ? input : null, blur: () => { dom.activeElement = null; } };
    dom.activeElement = input;
    ctx.document = dom;
    vm.runInNewContext(board.slice(keyStart, keyEnd), { document: { addEventListener: (name, fn) => { listener = fn; } },
      V: Object.assign(r.V, { view: 'engine' }), $: () => null, EV: () => ({ escape: () => { calls++; return r.v.escape(); } }) });
    let prevented = false, stopped = false;
    listener({ key: 'Escape', target: input, preventDefault: () => { prevented = true; }, stopImmediatePropagation: () => { stopped = true; } });
    ok('shell Escape closes and resets focused ' + control + ' controls through the Engine handler', calls === 1 && prevented && stopped
      && !r.V.esheet && !r.V.eceil && input.value === input.defaultValue && dom.activeElement === null);
    delete ctx.document;
  }
  {
    // the build review's fix round: Limits and a Ceiling open together, Escape typed in the Ceiling's field closes the
    // Ceiling (its draft and focus with it) and leaves the sheet; a second Escape, nothing focused, closes the sheet
    const r = view(SRC, 'token');
    r.v.verb('limits', 'host-a', 'host-a'); r.v.verb('ceiling', 'host-a', 'acct-a');
    let listener, calls = 0;
    const dom = { activeElement: null, querySelectorAll: (s) => /data-ceil/.test(s) ? [input] : [] };
    const input = { value: '85', defaultValue: '90', blur: () => { dom.activeElement = null; },
      closest: (s) => /input, textarea|\[data-sheet\], \.eceil/.test(s) || s === '.eceil' ? input : null };
    dom.activeElement = input;
    ctx.document = dom;
    vm.runInNewContext(board.slice(keyStart, keyEnd), { document: { addEventListener: (name, fn) => { listener = fn; } },
      V: Object.assign(r.V, { view: 'engine' }), $: () => null, EV: () => ({ escape: (el) => { calls++; return r.v.escape(el); } }) });
    let prevented = false;
    listener({ key: 'Escape', target: input, preventDefault: () => { prevented = true; }, stopImmediatePropagation: () => {} });
    ok('shell Escape in a focused Ceiling closes the Ceiling first while Limits is open too, its draft and focus with it', calls === 1 && prevented
      && !r.V.eceil && r.V.esheet === 'host-a' && input.value === '90' && dom.activeElement === null, JSON.stringify({ eceil: r.V.eceil, esheet: r.V.esheet, value: input.value }));
    r.v.escape(null);
    ok('  a second Escape with nothing focused closes the sheet', !r.V.esheet);
    delete ctx.document;
  }

  // Use the shell's actual focus/draft predicate when reconciling a minimal pair of sheet controls.
  const holdStart = board.indexOf('  var FIELDS = '), holdEnd = board.indexOf('  function attrs(', holdStart);
  if (holdStart < 0 || holdEnd < 0) throw new Error('the shell reconciliation predicate moved');
  let r;
  const boxes = {}, dom = { activeElement: null,
    querySelectorAll: () => Object.values(boxes).map((b) => b.input),
    querySelector: (s) => { const m = /data-sheet="([^"]+)"/.exec(s); return m ? boxes[m[1]] : null; } };
  const hold = { document: dom }; vm.createContext(hold); vm.runInContext(board.slice(holdStart, holdEnd), hold);
  const render = () => {
    Object.keys(boxes).forEach((id) => { if (id !== r.V.esheet && !hold.holds(boxes[id])) delete boxes[id]; });
    if (!r.V.esheet) return;
    const id = r.V.esheet, was = r.V.esheetWas['run-cap'];
    if (!boxes[id]) {
      const input = { nodeType: 1, tagName: 'INPUT', type: 'text', value: was, defaultValue: was, was,
        matches: () => true, hasAttribute: () => false,
        getAttribute: (a) => a === 'data-lim' ? 'run-cap' : a === 'data-was' ? input.was : null,
        blur: () => { dom.activeElement = null; } };
      boxes[id] = { input, nodeType: 1, matches: () => false, contains: (n) => n === input, querySelectorAll: () => [input] };
    }
    boxes[id].input.was = was; // attrs() updates data-was even when reconciliation preserves an edited value
  };
  r = view(SRC, 'token', 'hosts', render); ctx.document = dom;
  r.v.verb('limits', 'host-a', 'host-a');
  const oldInput = boxes['host-a'].input; oldInput.value = '8'; dom.activeElement = oldInput;
  r.v.verb('limits', 'node-1', 'node-1');
  ok('switching Limits hosts releases the old sheet\'s focus and draft before reconciliation', Object.keys(boxes).join() === 'node-1'
    && oldInput.value === '3' && dom.activeElement === null);
  r.E.hosts.find((h) => h.id === 'host-a').limits.cap = 4;
  r.v.verb('limits', 'host-a', 'host-a');
  r.v.verb('sheetsave', 'host-a', 'host-a');
  ok('reopening Limits after a changed cap never sends the old draft with a new baseline', r.sent.length === 0
    && boxes['host-a'].input.value === '4' && boxes['host-a'].input.was === '4');
  delete ctx.document;
}

// the build review of 1069 (code-review, round 1): the charts' window and lone points, a receipt's own bound, and a
// section or view left closing the sheet and the Ceiling it hid
{
  const paths = (h, k) => { const m = h.split('data-k="' + k + '"')[1] || ''; return (m.split('</svg>')[0].match(/<path d="[^"]*"/g) || []); };
  const withH = ADAPT(SRC, NOW).hosts.filter((x) => x.group !== 'quiet' && x.history.length).length;
  const g = clone(SRC), k1 = Object.keys(g.hosts.hosts).find((n) => (g.hosts.hosts[n].history || []).length > 3);
  g.hosts.hosts[k1].history = [[NOW - 48 * 3600, 0.3, 50, 0], [NOW - 40 * 3600, 0.4, 50, 0]];
  const gv = view(g, 'press', 'hosts').html, load = gv.split('data-k="ec-load"')[1].split('</svg>')[0];
  ok('charts: a host whose samples are all older than the load chart\'s 8 h is not drawn and named, and never stretches the window', paths(gv, 'ec-load').length === withH - 1
    && new RegExp('no sample in the last 8 h: [^<]*' + k1).test(gv) && !/ d ago</.test(load), paths(gv, 'ec-load').length + ' of ' + withH + ' ' + (gv.match(/no sample in the last[^<]*/) || [''])[0]);
  const u = clone(SRC); u.sources = Object.assign({}, u.sources || {}, { usage: { state: 'ok', at: NOW - 300 } });
  u.usage = { days: 7, logins: [{ id: '5e6f7a8b', plan: 'Pro', points: [[NOW - 86400, 40, 3]] }, { id: '1a2b3c4d', points: [[NOW - 3 * 86400, 20, 5], [NOW - 86400, 41, 30], [NOW - 3600, 54, 31]] }] };
  const burn = view(u, 'press', 'hosts').html.split('data-k="ec-burn"')[1].split('</svg>')[0];
  ok('  a series with one sample draws a dot, never a lone move that strokes nothing; a joined line draws none', (burn.match(/<circle /g) || []).length === 1, (burn.match(/<circle [^>]*>/g) || []).join(' '));
  const r = view(SRC, 'token');
  r.v.verb('kick', 'host-a', 'fleet:lease-renewal-s6');
  const kid = r.sent[r.sent.length - 1].id, kk = 'kick|host-a|fleet:lease-renewal-s6', rc = () => (r.v.html().match(new RegExp('data-k="rc-' + kk.replace(/[^a-z0-9]/gi, '.') + '"[^]*?</span>')) || [''])[0];
  r.rc[kid] = { id: kid, state: 'failed', status: 'failed', provisional: true, at: Date.now() / 1000 - 700, run_s: 960, why: 'its drain ended before the verb answered: the outcome is unknown' };
  const lim = rc();
  delete r.rc[kid].run_s;
  ok('  a provisional receipt reads running for the bound its drain named (a Limits press\'s three verbs), past the old fixed one', /running/.test(lim) && !/data-clear/.test(lim) && /outcome unknown/.test(rc()), lim);
}
{
  // a changed field keeps its node through the shell's reconcile: leaving its section or the view closes it, reset
  const r = view(SRC, 'token', 'all');
  const ceil = { value: '', defaultValue: '' }, lims = [{ value: '3', defaultValue: '3' }];
  ctx.document = { activeElement: null, querySelectorAll: (s) => /data-ceil/.test(s) ? [ceil] : /data-lim/.test(s) ? lims : [] };
  r.v.verb('limits', 'host-a', 'host-a'); r.v.verb('ceiling', 'host-a', 'acct-a');
  lims[0].value = '4'; ceil.value = '80';
  r.V.esec = 'queue'; r.v.leave();
  ok('view: a tab that hides Hosts and Logins closes the Limits sheet and the Ceiling, their drafts reset', !r.V.esheet && !r.V.eceil && lims[0].value === '3' && ceil.value === '', JSON.stringify([r.V.esheet, r.V.eceil, lims[0].value, ceil.value]));
  r.V.esec = 'hosts'; r.v.verb('limits', 'host-a', 'host-a'); lims[0].value = '4'; r.V.esec = 'all'; r.v.leave();
  ok('  a tab that still shows the sheet keeps it, its draft too', r.V.esheet === 'host-a' && lims[0].value === '4');
  r.v.leave(true);
  ok('  leaving the Engine room for another view closes it', !r.V.esheet && lims[0].value === '3');
  r.v.verb('ceiling', 'host-a', 'acct-a'); ceil.value = '80'; r.v.verb('ceiling', 'host-a', 'acct-a');
  ok('  pressing Ceiling again closes it with its draft reset, never a live Set left behind', !r.V.eceil && ceil.value === '');
  r.v.verb('ceiling', 'host-a', 'acct-a'); ceil.value = '80'; r.v.verb('ceiling', 'host-a', 'acct-b');
  ok('  Ceiling on another login resets the first one\'s draft', r.V.eceil === 'acct-b' && ceil.value === '');
  delete ctx.document;
  const board = fs.readFileSync(path.join(__dirname, '..', 'bin', 'board.js'), 'utf8');
  ok('  the shell calls it at a tab click and as its view leaves the Engine room', /a\.dataset\.esec\) \{[^}]*EV\(\)\.leave\(\)/.test(board) && /if \(V\.view !== v\) \{ if \(V\.view === 'engine' && EV\(\)\) EV\(\)\.leave\(true\)/.test(board));
}

{
  const r = clone(SRC);
  r.hosts.queue.entries = ['landing', 'running', 'future'].map((state) => ({ qid: 'fleet:' + state, topic: state, repo: 'quay', state,
    uncertain: state === 'running', unseen_s: 1800, running_on: 'node-1', queued_at: NOW - 999999 }));
  r.queue_health = { cached: true, jobs: { built: 5, landing: 1, parked: 2 }, activity: { put: 4, done: 3 }, audit: { at: NOW, findings: 0, uncertain: false },
    breakers: ['open', 'canary', 'half', 'closed'].map((state) => ({ host: 'node-1', kind: 'build', state, trips: 2, until: state === 'open' ? 1765663200 : 0 })) };
  const e = ADAPT(r, NOW), html = view(r, 'press', 'queue').html;
  ok('a breaker\'s cool-down reads in the page\'s zone through hhmm, never a UTC ISO stamp', /cool-down until 22:00/.test(html) && !/\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d/.test(html));
  ok('landing and uncertain are never claimable, kicked, or counted as claimed', e.claimed.length === 0 && e.queued.length === 0 && e.queue.every((q) => !q.acts.includes('kick') && !/claimable/.test(q.state)) && /unseen 30 min/.test(html) && /no new claim: landing proof pending/.test(html) && !/any host<\//.test(html));
  ok('the queue digest and every breaker state render', /put 4, done 3; built now 5, landing now 1; parked now 2; eaten 0/.test(html) && ['open', 'canary', 'half', 'closed'].every((s) => html.includes('build: ' + s)));
  r.queue_health.audit.uncertain = true;
  ok('a cached, stale or unread audit never says eaten zero', /eaten unknown/.test(view(r, 'press', 'queue').html));
  r.queue_health.audit.at = 'torn';
  const torn = view(r, 'press', 'queue').html;
  ok('  an audit with no time that reads says so, never NaN', /audit time unread/.test(torn) && !/NaN/.test(torn));
}
{
  // ship-order S5: queue entries sort by priority band, finish before build, ship_at (falling back to queued_at), queued_at
  const o = clone(SRC), day = 86400;
  o.hosts.queue.entries = [
    { qid: 'fleet:younger-put-old-ship', topic: 'a', repo: 'quay', state: 'queued', priority: 'normal', kind: 'step', queued_at: NOW - 60, ship_at: NOW - 5 * day },
    { qid: 'fleet:older-put-new-ship', topic: 'b', repo: 'quay', state: 'queued', priority: 'normal', kind: 'step', queued_at: NOW - 3 * day, ship_at: NOW - 2 * day },
    { qid: 'fleet:future-ship', topic: 'c', repo: 'quay', state: 'queued', priority: 'normal', kind: 'step', queued_at: NOW - 1 * day, ship_at: NOW + 3600 },
    { qid: 'fleet:ancient-ship', topic: 'd', repo: 'quay', state: 'queued', priority: 'normal', kind: 'step', queued_at: NOW - 30, ship_at: NOW - 200 * day },
    { qid: 'fleet:fin-new', topic: 'e', repo: 'quay', state: 'queued', priority: 'normal', kind: 'finish', queued_at: NOW - 30, ship_at: NOW - 30 },
    { qid: 'fleet:high-new', topic: 'f', repo: 'quay', state: 'queued', priority: 'high', kind: 'step', queued_at: NOW - 10, ship_at: NOW - 10 },
    { qid: 'vault:secret', repo: 'vault', state: 'queued', priority: 'normal', kind: 'step', queued_at: NOW - 2 * day, confidential: true }
  ];
  const E = ADAPT(o, NOW);
  const got = E.queue.map((q) => q.qid.replace('fleet:', ''));
  ok('ship-order S5: high band first, finish ahead of build, ship_at ahead of queued_at, bad ship_at falls back, a confidential row by its put',
    got.join() === 'high-new,fin-new,younger-put-old-ship,older-put-new-ship,vault:secret,future-ship,ancient-ship', got.join());
}
console.log('PROVE the Engine room\'s adapter and view: ' + pass + ' passed, ' + fail + ' failed');
process.exit(fail ? 1 : 0);
