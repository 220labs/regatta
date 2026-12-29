#!/usr/bin/env python3
"""The composer's recorder in Node (idea-entry S9): the WAV it writes, when the microphone is given back, and the recording
as the composer's one draft. idea_audio_cases.py holds the server's half."""
from pathlib import Path
import subprocess
import sys
import tempfile

SCRIPT = r"""
const assert = require('assert/strict'), fs = require('fs'), vm = require('vm');
const [voiceJs, ideaJs, wavOut, boardJs] = process.argv.slice(1);
const tick = () => new Promise(r => setImmediate(r)), settle = async () => { for (let i = 0; i < 8; i++) await tick(); };
class Blob { constructor(parts, o) { this.parts = parts; this.type = o && o.type; } async arrayBuffer() { return this.parts[0]; } }

async function recorder() {
  let samples = new Float32Array(16000).fill(0.5), live = 0, given = null, timers = [], last = null, gate = null, allowed = true;
  const doc = {}, window = { isSecureContext: true, MediaRecorder: 1, OfflineAudioContext: 1 };
  const navigator = { mediaDevices: { getUserMedia: async () => { if (gate) await gate; if (given) throw given; live++; return { getTracks: () => [{ stop() { live--; } }] }; } } };
  class MediaRecorder { constructor() { this.state = 'inactive'; last = this; } start() { this.state = 'recording'; }
    stop() { this.state = 'inactive'; this.ondataavailable({ data: { size: 1 } }); this.onstop(); } }
  class OfflineAudioContext { constructor(c, n, rate) { this.rate = rate; }
    async decodeAudioData() { if (!samples) throw new Error('torn'); return { numberOfChannels: 1, sampleRate: this.rate, getChannelData: () => samples }; } }
  vm.runInNewContext(fs.readFileSync(voiceJs, 'utf8'), { window, document: doc, navigator, MediaRecorder, OfflineAudioContext, Blob, DataView, ArrayBuffer, Math,
    setTimeout: (f, ms) => timers.push([f, ms]), clearTimeout() {} });
  const V = window.IDEA_VOICE, said = [], cb = { on: () => said.push('on'), done: (b, s) => said.push(['done', b, s]), fail: w => said.push(['fail', w]) };
  const w = V.wav([new Float32Array([0, 1, -1, 2]), new Float32Array([0, 1, -1, 2])], 16000), v = new DataView(w.buffer);
  assert.deepEqual([44, 46, 48, 50].map(i => v.getInt16(i, true)), [0, 32767, -32767, 32767]);
  assert.equal(V.wav([new Float32Array(301 * 16000)], 16000).secs, 300);
  fs.writeFileSync(wavOut, Buffer.from(V.wav([samples], 16000).buffer));
  assert.equal(V.can(), true); doc.permissionsPolicy = { allowsFeature: () => allowed }; allowed = false; assert.equal(V.can(), false);
  allowed = true; window.isSecureContext = false; assert.equal(V.can(), false); window.isSecureContext = true;
  let h = V.start(cb); await settle(); assert.deepEqual(said, ['on']); assert.equal(live, 1);
  h.stop(); h.stop(); await settle(); assert.equal(live, 0); assert.equal(said[1][0], 'done'); assert.equal(said[1][1].type, 'audio/wav'); assert.equal(said[1][2], 1); assert.equal(said.length, 2);
  said.length = 0; V.start(cb); await settle(); const cap = timers[timers.length - 1]; assert.equal(cap[1], 300000); cap[0](); await settle(); assert.equal(said[1][0], 'done'); assert.equal(live, 0);
  let open; gate = new Promise(r => { open = r; }); said.length = 0; h = V.start(cb); h.stop(); open(); await settle(); assert.equal(said.length, 0); assert.equal(live, 0);   // closed before the prompt was answered
  gate = null; samples = new Float32Array(16000); said.length = 0; V.start(cb); await settle(); last.stop(); await settle(); assert.match(said[1][1], /only silence/);
  samples = new Float32Array(16000).fill(2.1e-34); said.length = 0; V.start(cb); await settle(); last.stop(); await settle(); assert.match(said[1][1], /only silence/);   // a muted microphone, as Chrome decodes it
  samples = new Float32Array(16000).fill(0.5); said.length = 0; V.start(cb); await settle(); last.onerror(); last.stop(); await settle(); assert.equal(said[1][0], 'done'); assert.equal(said.length, 2); assert.equal(live, 0);   // a recorder that broke hands over what it had
  said.length = 0; V.start(cb); await settle(); last.onerror(); timers[timers.length - 1][0](); assert.match(said[1][1], /recorder failed/); assert.equal(live, 0); last.stop(); await settle(); assert.equal(said.length, 2);
  samples = new Float32Array(100).fill(1); said.length = 0; V.start(cb); await settle(); last.stop(); await settle(); assert.match(said[1][1], /Nothing was recorded/);
  samples = null; said.length = 0; V.start(cb); await settle(); last.stop(); await settle(); assert.match(said[1][1], /did not read/); assert.equal(live, 0);
  given = { name: 'NotAllowedError' }; said.length = 0; V.start(cb); await settle(); assert.match(said[0][1], /may not use the microphone/);
}

function composer() {
  let store = {}, rs = {}, up = [], sent = [], said = [], waits = [], ats = [], ids = 0, clock = 1000, cb, stops, local = true, elements = {}, ui, every = [], open = true, leaving;
  const $ = s => s === '#sheet.on #idea-text' && !open ? null : elements[s] || (elements[s] = { value: '', textContent: '', focus() {} });
  function build() {
    elements = {}; open = true;
    const window = { IDEA_VOICE: { MAX: 300, can: () => true, start(c) { cb = c; stops = 0; return { stop() { stops++; } }; } }, addEventListener: (n, f) => { leaving = f; } };
    vm.runInNewContext(fs.readFileSync(ideaJs, 'utf8'), { window, Date, JSON, Array, setTimeout: (f, ms) => { waits.push(ms); f(); }, setInterval: f => every.push(f), clearInterval() {} });
    ui = window.IDEA_VIEW({ act(kind, key, e) { sent.push(e); } }, { $, get: (k, d) => k in store ? store[k] : d, stored: k => store[k], put(k, v) { store[k] = v; return true; },
      S: () => ({ idea: { word: 'hoist away {when}' } }), ts: t => t * 1000, esc: String, art: () => '', uuid: () => 'v-' + ++ids, receipts: () => rs, toast: m => said.push(m), openSheet() {},
      render() { ui.settle(); ui.sync(); }, local: () => local, upload(id, blob, at) { up.push([id, blob]); ats.push(at); } });
    ui.act('idea');
  }
  const type = t => { $('#idea-text').value = t; ui.input(); }, receipt = (id, r) => { r = { at: ++clock, ...r }; if (!rs[id] || ui.newer(r, rs[id])) rs[id] = r; ui.settle(); ui.sync(); };
  const line = () => $('#idea-rec').textContent, status = () => $('#idea-receipt').innerHTML, saved = () => JSON.parse(store['idea-draft']);
  const take = b => { ui.act('idea-mic'); cb.on(); ui.act('idea-mic'); cb.done(b, 12.7); };
  local = false; build(); assert.equal($('#idea-mic').hidden, true); ui.act('idea-mic'); assert.equal(cb, undefined);   // the hosted board has no road for sound
  local = true; build(); assert.equal($('#idea-mic').hidden, false); assert.equal($('#idea-mic').textContent, 'Record'); assert.equal($('#idea-drop').hidden, true);
  type('Words'); assert.equal($('#idea-mic').disabled, true); ui.act('idea-mic'); assert.equal(cb, undefined); type('');
  ui.act('idea-mic'); assert.equal($('#idea-mic').textContent, 'Cancel'); assert.match(line(), /Waiting/); ui.act('idea-mic'); assert.equal(stops, 1); assert.equal($('#idea-mic').textContent, 'Record');
  ui.act('idea-mic'); cb.on(); assert.equal($('#idea-mic').textContent, 'Stop'); assert.match(line(), /^Recording 0:00 of 5:00/); assert.equal($('#idea-text').readOnly, true); assert.equal($('#word-line').hidden, true);
  type('Not beside it'); assert.equal($('#idea-text').value, ''); ui.act('idea-file'); assert.equal(up.length + sent.length, 0); assert.match(said.pop(), /Stop the recording/);
  ui.act('idea-mic'); assert.equal(stops, 1); assert.match(line(), /Reading/); assert.equal($('#idea-mic').disabled, true); ui.act('idea-mic'); assert.equal(stops, 1);
  cb.done('one', 12.7); assert.match(line(), /^Recording, 0:12/); assert.equal($('#idea-mic').hidden, true); assert.equal($('#idea-drop').hidden, false); assert.equal($('#idea-word').hidden, true);
  let asks = 0; leaving({ preventDefault() { asks++; } }); assert.equal(asks, 1);
  assert.equal($('#word-line').hidden, true); ui.act('idea-drop'); assert.equal(line(), ''); assert.equal($('#idea-text').readOnly, false); assert.equal($('#word-line').hidden, false); leaving({ preventDefault() { asks++; } }); assert.equal(asks, 1);
  ui.act('idea-mic'); cb.on(); ui.close(); assert.equal(stops, 1); cb.done('closed', 3); ui.act('idea'); assert.match(line(), /^Recording, 0:03/);   // closing stops it and keeps what was said
  ui.act('idea-drop'); ui.act('idea-mic'); cb.on(); open = false; every[every.length - 1](); assert.equal(stops, 1); cb.done('x', 1); open = true; ui.act('idea-drop');   // another sheet took its place
  ui.act('idea-mic'); cb.fail('No microphone was found: type the idea.'); assert.match(line(), /No microphone/); assert.equal($('#idea-text').readOnly, false); type('T'); assert.equal(line(), ''); type('');
  take('two'); ui.act('idea-file'); const id = up[0][0]; assert.equal(up[0][1], 'two'); assert.equal(sent.length, 0); assert.equal(saved().id, id); assert.ok(!JSON.stringify(store).includes('two'));
  assert.equal($('#idea-text').readOnly, true); assert.equal($('#idea-drop').hidden, true); ui.act('idea-drop'); ui.act('idea-mic'); ui.act('idea-file'); assert.equal(up.length, 1);
  receipt(id, { state: 'refused', transport: true, why: 'no answer' }); assert.match(status(), /not confirmed/); assert.equal($('#idea-again').hidden, false); ui.act('idea-again'); assert.deepEqual(up[1], up[0]);
  receipt(id, { state: 'refused', why: 'not a WAV' }); assert.equal($('#idea-drop').hidden, false); ui.act('idea-file'); assert.notEqual(up[2][0], id); assert.equal(up[2][1], 'two');
  receipt(up[2][0], { state: 'kept', detail: 'filed in Sparks as a recording' }); assert.match(status(), /kept/); assert.equal(line(), ''); assert.equal($('#idea-mic').hidden, false); assert.ok(!saved().audio); assert.equal(ui.rows(), '');
  ui.act('idea-mic'); assert.equal(status(), ''); ui.act('idea-mic');   // a new recording, not under the last one's receipt
  take('three'); ui.act('idea-file'); receipt(up[3][0], { state: 'kept', detail: 'may be filed: look in Sparks' }); assert.equal($('#idea-again').hidden, true);
  ui.act('idea-new'); assert.match($('#idea-warning').textContent, /clears its recording/); ui.act('idea-new'); assert.equal(line(), ''); assert.equal($('#idea-mic').hidden, false);
  take('four'); ui.act('idea-file'); build(); assert.match(status(), /not confirmed.*does not hold the recording/); assert.equal($('#idea-again').hidden, true); ui.act('idea-again'); assert.equal(up.length, 5);   // a reload lost the sound
  receipt(up[4][0], { state: 'kept', detail: 'filed' }); assert.match(status(), /kept/); assert.equal($('#idea-text').readOnly, false);
  take('five'); store['idea-draft'] = JSON.stringify({ text: 'Another tab' }); ui.reload(); ui.sync(); assert.match(line(), /waits for these words/); ui.act('idea-file'); assert.equal(sent[0].text, 'Another tab'); assert.equal(up.length, 5);
  receipt(sent[0].id, { state: 'kept', detail: 'filed' }); ui.act('idea-file'); assert.equal(up[5][1], 'five');   // words first, and the sound is still here
  receipt(up[5][0], { state: 'kept', detail: 'filed' });
  const elsewhere = d => { store['idea-draft'] = JSON.stringify(d); ui.reload(); ui.settle(); ui.sync(); };   // what another tab stored
  type('\n'); ui.act('idea-mic'); cb.on(); ui.act('idea-mic'); cb.done('six', 4); assert.equal($('#idea-text').readOnly, true); assert.equal($('#idea-word').hidden, true); assert.match(line(), /File it sends/);   // a blank line is no words
  elsewhere({ text: ' ' }); assert.equal($('#idea-text').readOnly, true); assert.match(line(), /File it sends/); ui.act('idea-drop'); assert.equal(line(), '');
  ui.act('idea-mic'); cb.on(); elsewhere({ text: 'Sent there', id: 'other', at: 9e9 }); assert.equal($('#idea-mic').hidden, false); assert.equal($('#idea-mic').textContent, 'Stop');
  ui.act('idea-mic'); cb.done('seven', 4); receipt('other', { state: 'kept', detail: 'filed' }); assert.match(line(), /^Recording, 0:04/);
  ui.act('idea-file'); assert.equal(up[6][1], 'seven'); elsewhere({ text: '' }); assert.match(line(), /File it sends/); ui.act('idea-file'); assert.deepEqual(up[7], up[6]);   // still out: the same id again
  elsewhere({ text: '' }); said.length = 0; receipt(up[6][0], { state: 'kept', detail: 'filed' }); assert.equal(line(), ''); assert.match(said[0], /^Recording kept/); ui.act('idea-file'); assert.equal(up.length, 8);   // filed: never offered again
  take('eight'); ui.act('idea-file'); elsewhere({ text: '' }); receipt(up[8][0], { state: 'refused', why: 'no' }); ui.act('idea-file'); assert.notEqual(up[9][0], up[8][0]); assert.equal(up[9][1], 'eight');
  elsewhere({ text: '' }); receipt(up[9][0], { state: 'kept', detail: 'may be filed: look in Sparks' }); assert.equal(line(), ''); assert.match(said.pop(), /may be in Sparks/);
  take('nine'); ui.act('idea-file'); elsewhere({ text: '' }); said.length = 0;   // the draft moved on: a refusal and a lost answer are still said, once each, and the sound stays
  receipt(up[10][0], { state: 'refused', transport: true, why: 'no answer' }); assert.deepEqual(said, ['Recording not confirmed: no answer']); ui.settle(); assert.equal(said.length, 1);
  receipt(up[10][0], { state: 'refused', why: 'no sparks here' }); assert.equal(said[1], 'Recording refused: no sparks here'); ui.settle(); assert.equal(said.length, 2); assert.match(line(), /File it sends/);
  said.length = 0; ui.act('idea-drop'); assert.equal(said.length, 0);   // refused: nothing of it is in Sparks
  take('ten'); ui.act('idea-file'); elsewhere({ text: '' }); ui.act('idea-drop'); assert.match(said.pop(), /sent already.*may be in Sparks/); assert.equal(line(), '');
  take('eleven'); ui.act('idea-file'); elsewhere({ text: '' }); rs[up[12][0]] = { at: ++clock, state: 'kept', detail: 'filed' }; waits.length = 0; ui.settle(true); assert.deepEqual(waits, [2700]);   // never over this pass's own toast
  take('twelve'); ui.act('idea-file'); elsewhere({ text: 'Other words', id: 'w', at: 9e9 }); rs[up[13][0]] = rs.w = { at: ++clock, state: 'kept', detail: 'filed' }; waits.length = 0; said.length = 0; ui.settle();
  assert.deepEqual(waits, [2700]); assert.match(said[0], /^Recording kept/); assert.match(said[1], /^Idea kept/);
  ui.sync(); take('thirteen'); ui.act('idea-file'); const when = ats[14]; assert.ok(Math.abs(when - Date.now() / 1000) < 5);
  receipt(up[14][0], { state: 'refused', why: 'no' }); assert.match(ui.rows(), /refused/); ui.act('idea-file'); assert.equal(ats[15], when);   // sent again, it was still said then
  receipt(up[15][0], { state: 'refused', why: 'no' }); build(); assert.equal(ui.rows(), ''); assert.equal($('#idea-mic').hidden, false);   // a reload lost the refused sound: no row is left to stand
}
async function upload() {
  const js = fs.readFileSync(boardJs, 'utf8'), from = js.indexOf('  function tokenOf('), to = js.indexOf('  function sendActions(');
  assert.ok(from > 0 && to > from);
  let calls = [], answers = [], got = [];
  const B = { token: 'old' }, window = { fetch: async (u, o) => { calls.push([u, o && o.headers && o.headers['X-Helm-Token']]); if (o && o.headers) assert.equal(o.headers['X-Idea-At'], '7'); const a = answers.shift(); if (!a) throw new Error('down'); return a; } };
  const send = vm.runInNewContext(js.slice(from, to) + '; sendRecording', { B, window, document: { getElementById: () => null, querySelector: () => null }, location: { pathname: '/overview/index.html' },
    Date, takeReceipts: m => got.push(JSON.parse(JSON.stringify(Object.values(m)[0]))) });
  const reply = (status, body) => ({ status, ok: status < 400, json: async () => body, text: async () => body });
  answers = [reply(403, {}), reply(200, '<meta name="helm-token" id="helm-token" content="new">'), reply(200, { ok: true, receipts: { a: { id: 'a', state: 'kept' } } })];
  send('a', 'wav', 7); await settle(); assert.deepEqual(calls, [['/idea-audio', 'old'], ['/overview/index.html', undefined], ['/idea-audio', 'new']]);
  assert.deepEqual(got.map(r => r.state), ['sent', 'kept']);
  const last = async a => { answers = a; got = []; send('b', 'wav', 7); await settle(); return got[got.length - 1]; };
  let r = await last([reply(415, { ok: false, error: 'not a WAV recording' })]); assert.equal(r.state, 'refused'); assert.ok(!r.transport); assert.equal(r.why, 'not a WAV recording');
  r = await last([reply(404, { ok: false, error: 'not found' })]); assert.ok(r.transport); assert.match(r.why, /run helm open again/);
  r = await last([reply(500, {})]); assert.ok(r.transport); r = await last([]); assert.ok(r.transport); assert.match(r.why, /did not answer/);
  r = await last([reply(403, {}), reply(200, 'no token here')]); assert.ok(r.transport);
}
recorder().then(composer).then(upload).then(() => console.log('PASS the recorder, a recording as the composer\'s one draft, and its upload'), e => { console.error(e); process.exit(1); });
"""


def main():
    here = Path(__file__).resolve().parents[1] / "bin"
    sys.path.insert(0, str(here))
    import idea_capture
    with tempfile.TemporaryDirectory() as t:
        out = Path(t) / "page.wav"
        rc = subprocess.run(["node", "-e", SCRIPT, str(here / "board_voice.js"), str(here / "board_idea.js"), str(out), str(here / "board.js")], check=False).returncode
        if rc:
            return rc
        why = idea_capture.wav_error(out.read_bytes())
    print("PASS the server takes the WAV the page writes" if not why else "FAIL the server refuses the page's WAV: " + why)
    return 1 if why else 0


if __name__ == "__main__":
    raise SystemExit(main())
