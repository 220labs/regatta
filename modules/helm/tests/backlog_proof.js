/* Pure rendering and keyboard proof. No browser, network, answer store or model. */
'use strict';
const fs = require('fs'), path = require('path'), vm = require('vm'), assert = require('assert');
global.window = {};
global.fetch = function () { throw new Error('a read-only view must not submit'); };
global.localStorage = { setItem: function () { throw new Error('no answer storage'); } };
vm.runInThisContext(fs.readFileSync(path.join(__dirname, '../bin/backlog.js'), 'utf8'));
const groups = ['sailing', 'ready', 'word', 'blocked', 'at_sea'];
const doc = { items: groups.map(function (g, n) { return { group: g, key: 'demo:docs/route.md#S' + n, rank: n + 1,
  project: 'demo', title: 'Route </summary><script>bad</script>', source: 'route.md', shown: true,
  est: { cost_eff: .36, lines: 635, lines_from: 'prior', runs: 1, run_hours: 3, checks: 3, ci_minutes: 35, money_usd: null, decisions_before: 0, week_points: .84 } }; }),
  budgets: { attention: { allowance_decisions: 10 }, tokens: { ratio: .01657, auto_list_week: 300 },
    infra: { queue_waiting: 6, queue_running: 11, start_floor: { claude: 'high', codex: null } },
    money: { lanes: { demo: { lane: 'hosted', usd_per_minute: null } } } },
  projects: [{ name: 'demo', items: 5, share_list: 300, spent_list: 40 }], fenced: { items: 7 }, sources: { registry: 'ok' },
  course: { url: 'https://example.invalid/course' } };
const esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]; }); };
let notice = '', redraws = 0;
const view = window.BACKLOG_VIEW({ D: function () { return doc; }, esc: esc, toast: function (t) { notice = t; }, render: function () { redraws++; } });
const before = JSON.stringify(doc), html = view.html();
assert(!html.includes('<script>bad'));
assert(html.includes('&lt;script&gt;bad'));
assert.equal((html.match(/<svg /g) || []).length, 4, 'four portholes');
assert.equal((html.match(/<details /g) || []).length, 5, 'one hull per group');
const answerButtons = html.match(/<button[^>]*class="bl-opt"[^>]*>/g) || [];
assert.equal(answerButtons.length, 9);
assert(answerButtons.every(function (b) { return b.includes('disabled'); }));
assert(html.includes('href="https://example.invalid/course"'));
assert(html.includes('normal holds'));
assert(html.includes('price unread'));
assert(!html.includes('NaN'));
let focused = false;
const detail = { open: false }, summary = { parentNode: detail, focus: function () { focused = true; } };
global.document = { activeElement: summary, querySelectorAll: function (s) { return s === '.backlog summary' ? [summary] : []; } };
function press(key) { let prevented = false; const used = view.key({ key: key, preventDefault: function () { prevented = true; } }); assert(used && prevented); }
press('Enter'); assert(detail.open);
press('Escape'); assert(!detail.open);
press('ArrowDown'); assert(focused);
press('r'); assert(notice.includes('Course doc'));
press('ArrowLeft'); press('ArrowRight');
assert.equal(JSON.stringify(doc), before, 'no key takes an answer');
for (const control of ['Course link', 'project filter', 'navigation link']) {
  document.activeElement = { control: control };
  for (const key of ['Enter', ' ']) {
    detail.open = false;
    let prevented = false;
    const used = view.key({ key: key, preventDefault: function () { prevented = true; } });
    assert(!used && !prevented, control + ' keeps native ' + key + ' activation');
    assert(!detail.open, 'a control must never toggle an unfocused backlog item');
  }
}
document.activeElement = summary;
// Run the shell's actual keydown registration, with only its surrounding UI mocked.
const boardSource = fs.readFileSync(path.join(__dirname, '../bin/board.js'), 'utf8');
const start = boardSource.indexOf("  document.addEventListener('keydown',");
const end = boardSource.indexOf('  var lastW', start);
assert(start >= 0 && end > start, 'the real shell keydown listener is present');
let shellKey, sheetOpen = false, closed = 0;
vm.runInNewContext(boardSource.slice(start, end), {
  document: { addEventListener: function (name, callback) { assert.equal(name, 'keydown'); shellKey = callback; } },
  V: { view: 'backlog', g: 0 }, BV: function () { return view; },
  $: function (selector) { assert.equal(selector, '#sheet.on, #csheet.on'); return sheetOpen ? {} : null; },
  closeSheets: function () { sheetOpen = false; closed++; }
});
for (const sheet of ['help', 'contents']) {
  sheetOpen = true; detail.open = true;
  let prevented = false, stopped = false;
  // the shell's listener runs in capture and keeps the keys it takes from keel's controller (helm-ui S11)
  shellKey({ key: 'Escape', target: summary, preventDefault: function () { prevented = true; }, stopImmediatePropagation: function () { stopped = true; } });
  assert(prevented && stopped && !sheetOpen, 'Escape closes the ' + sheet + ' sheet before backlog handling');
  assert(detail.open, 'closing a sheet leaves the focused backlog item alone');
}
assert.equal(closed, 2);
{ // with no sheet, the shell hands the key to the Backlog view and keeps it from keel's controller
  focused = false; let prevented = false, stopped = false;
  shellKey({ key: 'ArrowDown', target: summary, preventDefault: function () { prevented = true; }, stopImmediatePropagation: function () { stopped = true; } });
  assert(focused && prevented && stopped, 'the shell routes a backlog key to the view and stops it there');
}
view.click({ target: { closest: function () { return { getAttribute: function () { return 'demo'; } }; } } });
assert.equal(redraws, 1);
doc.budgets = {}; doc.course = {}; doc.fenced = { items: null };
assert(!view.html().includes('NaN'), 'unread inputs remain unknown');
doc.items = [{ kind: 'bug', group: 'blocked', key: 'bug:route-fix', project: 'demo', title: 'Route',
  issue_ref: 'example/logbook#42', issue_url: 'https://github.com/example/logbook/issues/42',
  desk_verdict: 'rung 1 <script>bad</script>', wait_why: 'second verdict a day apart' }];
const bugHtml = view.html();
assert(bugHtml.includes('href="https://github.com/example/logbook/issues/42"'));
assert(bugHtml.includes('Desk: rung 1 &lt;script&gt;bad&lt;/script&gt;'));
assert(bugHtml.includes('Waiting on: second verdict a day apart'));
doc.items[0].issue_url = 'javascript:alert(1)';
assert(!view.html().includes('href="javascript:'), 'an issue URL is validated before linking');
doc.items[0].at_sea = true;
assert(view.html().includes('Waiting on: existing fix'));
view.click({ target: { closest: function () { return { getAttribute: function () { return ''; } }; } } });
doc.items = [{key: 'note-abcdef123456', kind: 'idea', title: 'Idea · code', project: 'ideas',
  group: 'word', shown: true, guarded_home: true, est: {},
  proposal: {kind: 'code', home: null, pick: 'build', held: ['publish'],
    ways: [{id: 'build', label: 'Build it now'}, {id: 'design', label: 'Design it first'}]},
  start_state: {state: 'waiting', when: 'reset', why: 'over auto-start cap: hold $72, cap $50'}}];
const ideaHtml = view.html();
for (const word of ['home: guarded', 'pick: build', 'publish', 'reset', 'hold $72, cap $50', 'Design it first']) {
  assert(ideaHtml.includes(word), 'idea card includes ' + word);
}
Object.assign(doc.items[0], {group: 'ready', approval: 'way:design',
  start_state: {state: 'go', when: 'next pass', amount: 'hold $9', why: 'way:design stands; waits for the starter', asks: 0}});
assert(view.html().includes('Start: go · next pass · hold $9 · way:design stands'), 'a standing choice shows its amount and time');
assert(view.html().includes('✓ Design it first') && !view.html().includes('✓ Go'), 'the choice that stands is the one ticked');
Object.assign(doc.items[0], {group: 'at_sea', approval: null, start_state: {state: 'started', why: 'its run is queued or at work', asks: 0}});
assert(view.html().includes('<div class="bl-opts"></div>') && !view.html().includes('waiting for Go'), 'a running idea offers nothing to answer');
console.log('backlog view: escaped fields, generated idea fields, four portholes, disabled answers, Course link and keys passed');
