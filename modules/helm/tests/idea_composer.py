#!/usr/bin/env python3
"""Single-draft lifecycle in Node; test_board.sh also exercises the real browser and keyboard controller."""
from pathlib import Path
import re
import subprocess


def unwired(bin_dir):
    """The helpers board_idea.js reads off `on` that board.js does not hand it: the stand-in below would hide one."""
    call = re.search(r"window\.IDEA_VIEW\(B, \{(.*?)\}\) :", (bin_dir / "board.js").read_text(encoding="utf-8"), re.S)
    used = set(re.findall(r"\bon\.([\w$]+)", (bin_dir / "board_idea.js").read_text(encoding="utf-8")))
    return sorted(used - set(re.findall(r"([\w$]+): ", call[1] if call else "")))


def main():
    script = r"""
const assert = require('assert/strict'), fs = require('fs'), vm = require('vm');
const code = fs.readFileSync(process.argv[1], 'utf8');
let store = {}, fail = false, rs = {}, sent = [], said = [], ids = 0, clock = 1000;
let elements = {}, ui, transport, sheet, later = [];
// Use the board's real merge as well as the composer's own settlement, on the same comparator.
const board = fs.readFileSync(process.argv[2], 'utf8'), window = { IDEA_VIEW: () => ({ newer: (v, x) => ui.newer(v, x) }) };
const merged = board.replace('  var kdc =', '  B.keepRung = keepRung; return; var kdc =');
assert.notEqual(merged, board);
vm.runInNewContext(merged, { window, document: { getElementById() { return null; } }, URLSearchParams,
  location: { search: '' }, localStorage: { getItem() { return null; } } });
const keepRung = window.HELM.keepRung;
function $(s) { return elements[s] || (elements[s] = { value: '', textContent: '', focus() {} }); }
function build() {
  elements = {}; sheet = $('#sheet');
  const window = {};
  vm.runInNewContext(code, { window, Date, JSON, Array, setTimeout: f => later.push(f) });
  ui = window.IDEA_VIEW({ act(kind, key, e) {
    sent.push(JSON.parse(JSON.stringify(e)));
    const r = { kind: 'idea', id: e.id, ...(transport ? { state: 'refused', transport: true, why: 'not sent', at: ++clock } : { state: 'sent', at: ++clock }) };
    keepRung(rs, e.id, r);
    ui.settle(); ui.sync();
  } }, { $, get: (k, d) => k in store ? store[k] : d,
    stored: k => store[k], put(k, v) { if (fail) return false; store[k] = v; return true; }, S: () => ({ idea: { word: 'hoist away {when}' } }),
    ts: t => t * 1000, esc: String, art: () => '', uuid: () => 'test-' + ++ids, receipts: () => rs,
    toast: (m, u) => said.push([m, u]), openSheet() {}, render() { ui.settle(); ui.sync(); }
  });
  ui.act('idea');
}
function type(t) { $('#idea-text').value = t; ui.input(); }
function send() { ui.act('idea-file'); return sent[sent.length - 1]; }
function receipt(e, r) { r = { kind: 'idea', id: e.id, at: ++clock, ...r }; keepRung(rs, e.id, r); ui.settle(); ui.sync(); }
function next() { ui.act('idea-new'); ui.act('idea-new'); }
function saved() { return JSON.parse(store['idea-draft']); }
function status() { return $('#idea-receipt').innerHTML; }
build();
for (const [text, tone, phrase] of [
  ['First words. Hoist away tomorrow at 9.', 'heard', /tomorrow at 9/],
  ['First words hoist away now', 'soft', /only asks/],
  ['First words. Hoist away someday.', 'soft', /asks for no start/],
  ["First words. Hoist away on Friday's 5th", 'soft', /on Friday's 5th/],   // the words as typed, never the parser's tokens
  ['First words. Hoist away at 7:30 p.m.', 'heard', /at 7:30 p\.m\./],
  ['First words. Hoist away 2020-01-05 09:00', 'soft', /time has passed.*asks for no start/],
  ['First words hoist away 2020-01-05', 'soft', /time has passed/],
  ['First words. Hoist away 9998-01-05', 'heard', /9998-01-05/],
  ['Watch the hoist away now', '', /End with it/]
]) {
  type(text); assert.equal($('#word-line').className, 'word-line ' + tone); assert.match($('#word-line').innerHTML, phrase);
  assert.equal($('#word-line').hidden, false); assert.equal(sent.length, 0); assert.deepEqual(saved(), { text });
}
type('First words. Hoist away tomorrow at 9.'); const e = send(); assert.equal(e.start, ''); assert.equal($('#word-line').hidden, true);
assert.equal(saved().text, e.text); assert.equal(saved().id, e.id); assert.equal($('#idea-text').readOnly, true);
assert.equal(Object.keys(store).join(), 'idea-draft');
assert.match(ui.rows(), /open composer/); assert.ok(!ui.rows().includes(e.text));
ui.act('idea-again'); assert.deepEqual(sent[1], e);
build(); assert.equal($('#idea-text').value, e.text); assert.equal($('#idea-text').readOnly, true);
receipt(e, { state: 'retry' }); assert.match(status(), /not filed yet/);
receipt(e, { state: 'not drained' }); assert.match(status(), /not filed yet/);
receipt(e, { state: 'refused', transport: true }); assert.match(status(), /not confirmed/);
type('Cannot change'); assert.equal($('#idea-text').value, e.text);
receipt(e, { state: 'refused', why: 'not here' }); assert.equal($('#idea-text').readOnly, false); assert.equal($('#word-line').hidden, false);
build(); assert.equal($('#idea-text').readOnly, false); const e2 = send(); assert.notEqual(e2.id, e.id);
receipt(e2, { state: 'kept', detail: 'may be filed: look in Sparks' });
assert.equal(saved().text, e.text); assert.equal($('#idea-text').readOnly, true); assert.match(status(), /not confirmed/);
receipt(e2, { state: 'refused', why: 'another host refused' }); assert.equal($('#idea-text').readOnly, true);
build(); let held = sent.length; assert.equal($('#idea-again').hidden, true); ui.act('idea-again'); assert.equal(sent.length, held); assert.match(status(), /may be filed/);
ui.act('idea-new'); assert.equal($('#idea-text').value, e.text); assert.match($('#idea-warning').textContent, /may be in Sparks/);
ui.act('idea-new'); assert.equal(saved().text, ''); assert.ok(!saved().id);
type('New words'); receipt(e2, { state: 'queued' }); assert.equal($('#idea-text').value, 'New words');
for (const state of ['queued', 'yours', 'kept']) {
  type('Words ' + state); const cur = send(); receipt(cur, { state, detail: 'filed in Sparks', course: 'https://example.invalid/course' });
  assert.equal(saved().text, ''); assert.equal($('#idea-text').value, ''); assert.equal(ui.rows(), '');
  assert.match(status(), /Course/); assert.equal(said[said.length - 1][1], 'https://example.invalid/course');
  receipt(cur, { state: 'refused', transport: true }); assert.equal(saved().receipt.state, state);
  build(); assert.equal($('#idea-text').value, ''); assert.match(status(), new RegExp(state));
}
fail = true; type('Only in memory'); const em = send();
assert.match($('#idea-store').textContent, /cannot store/); ui.act('idea'); assert.equal($('#idea-text').value, em.text);
ui.act('idea-again'); assert.equal(sent[sent.length - 1].id, em.id);
receipt(em, { state: 'refused' }); assert.equal($('#idea-text').readOnly, false); assert.equal($('#idea-text').value, em.text);
store['idea-draft'] = JSON.stringify({ text: 'Tab A', id: 'a', start: '', at: 1 }); fail = false;   // room again, and another tab sent an idea
ui.act('idea'); type('Tab B'); assert.equal(saved().text, 'Tab A'); assert.equal($('#idea-text').value, 'Tab B'); assert.match($('#idea-store').textContent, /cannot store/);
store['idea-draft'] = JSON.stringify({ text: '', id: 'a', receipt: { state: 'queued' } });
type('Saved again'); const recovered = send(); assert.equal(saved().id, recovered.id); assert.equal($('#idea-store').textContent, '');
next(); type(''); const n = sent.length; send(); type('x'.repeat(4001)); send(); assert.equal(sent.length, n);
type('😀'.repeat(4000)); send(); assert.equal(sent.length, n + 1);
next(); type('Request. Hoist away someday.'); ui.act('idea-start'); const word = sent[sent.length - 1]; assert.equal(word.start, 'now');
assert.equal($('#word-line').hidden, true);   // the button asked for now: the typed words' reading would say otherwise
transport = true; next(); type('Failure'); said = []; send(); assert.match(status(), /not confirmed/); assert.ok(!said.some(([s]) => /Idea sent/.test(s)));
assert.equal($('#idea-text').value, 'Failure'); assert.equal($('#idea-text').readOnly, true);
said = []; ui.act('idea-again'); assert.equal(said.length, 1);   // the same failure twice is said twice
transport = false; ui.act('idea-again'); assert.match(status(), /class="st run">sent/);   // a resend shows, never the old failure
const old = draftNow => { store['idea-draft'] = JSON.stringify(draftNow); build(); };
old({ text: 'Resent', id: 'r', start: '', at: 1, receipt: { state: 'sent', at: Date.now() / 1000 } }); assert.match(status(), /class="st run">sent/);
type('Never typed'); ui.act('idea-new'); assert.match($('#idea-warning').textContent, /may be in Sparks/);
store['idea-draft'] = JSON.stringify({ text: 'Another tab', id: 'other', start: '', at: Date.now() / 1000 }); ui.reload(); ui.sync();
assert.equal($('#idea-warning').textContent, ''); ui.act('idea-new'); assert.equal(saved().text, 'Another tab');   // the warning was for the other idea
receipt({ id: 'other' }, { state: 'refused', why: 'not here' }); assert.equal($('#idea-text').readOnly, false); assert.equal($('#idea-warning').textContent, '');
store['idea-draft'] = JSON.stringify({ text: 'No answer', id: 'old', start: '', at: 1 }); rs = {}; transport = false; build();
assert.match(status(), /not confirmed/); assert.equal($('#idea-text').value, 'No answer'); assert.equal($('#idea-text').readOnly, true);
type('x'); ui.act('idea-new'); ui.act('idea-new'); type('Told late'); const tl = send(); said = [];
rs[tl.id] = { state: 'queued', at: ++clock }; ui.settle(true); assert.equal(said.length, 0); later.pop()(); assert.match(said[0][0], /^Idea queued/);   // another toast of the pass goes first
store['idea-draft'] = 'Legacy text'; rs = {}; build(); assert.equal(saved().text, 'Legacy text'); assert.ok(!saved().id);
type('Takeover retry'); const takeover = send();
const provisional = { state: 'kept', publisher_pending: true, detail: 'may be filed: look in Sparks', at: clock + 1000 };
receipt(takeover, provisional); assert.equal($('#idea-text').readOnly, true); assert.equal($('#idea-again').hidden, true);
receipt(takeover, { state: 'retry', why: 'not filed yet', at: clock - 100 });
assert.equal(saved().receipt.state, 'retry'); assert.equal(rs[takeover.id].state, 'retry');
assert.equal($('#idea-text').readOnly, true); assert.equal($('#idea-again').hidden, false); assert.match(status(), /not filed yet/);
build(); receipt(takeover, provisional); assert.equal(saved().receipt.state, 'retry');
receipt(takeover, { state: 'refused', why: 'drop failed after retry', at: clock - 200 });
assert.equal(saved().receipt.state, 'refused'); assert.equal(rs[takeover.id].state, 'refused');
assert.equal($('#idea-text').readOnly, false); assert.equal($('#idea-again').hidden, true);
build(); receipt(takeover, provisional); assert.equal(saved().receipt.state, 'refused'); assert.equal($('#idea-text').value, takeover.text);
next(); type('A direct refusal after takeover'); const direct = send(); receipt(direct, provisional);
receipt(direct, { state: 'refused', why: 'drop refused', at: clock - 100 });
assert.equal(saved().receipt.state, 'refused'); assert.equal(rs[direct.id].state, 'refused'); assert.equal($('#idea-text').readOnly, false);
next(); type('A truly uncertain drop'); const unknown = send(); receipt(unknown, provisional);
receipt(unknown, { state: 'kept', detail: 'may be filed: look in Sparks', at: clock - 100 });
assert.ok(!saved().receipt.publisher_pending);   // the real uncertainty wins despite the other host's clock
receipt(unknown, { state: 'retry' }); receipt(unknown, { state: 'refused' }); receipt(unknown, provisional);
assert.equal($('#idea-text').readOnly, true); assert.equal($('#idea-again').hidden, true); assert.match(status(), /may be filed/);
console.log('PASS single-draft composer: receipts, retries, reloads, uncertain outcomes, storage failures, limits and both sends');
"""
    source = Path(__file__).resolve().parents[1] / "bin" / "board_idea.js"
    if unwired(source.parent):
        print("FAIL board.js hands the composer no " + ", ".join(unwired(source.parent)))
        return 1
    return subprocess.run(["node", "-e", script, str(source), str(source.parent / "board.js")], check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
