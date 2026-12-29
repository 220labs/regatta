// regatta.idea (idea-entry S10): the act helm reads, what its answer means, and the CLI run between
// them. The helm half, over the same act, is modules/helm/tests/idea_capture_cases.py.
import { test } from 'node:test';
import * as assert from 'node:assert/strict';
import * as fs from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';
import { CliError, run } from '../cli';
import { Entered, IDEA_ARGS, IDEA_MAX, IdeaOutcome, IdeaUi, editorAct, ideaCommand, ideaOutcome, ideaProblem } from '../idea';

const node = process.execPath;
const receipt = (o: Record<string, unknown>) => JSON.stringify({ kind: 'idea', status: o.state, ...o });
const fails = async (p: Promise<unknown>): Promise<CliError> => {
  try {
    await p;
  } catch (e) {
    assert.ok(e instanceof CliError);
    return e;
  }
  throw new Error('it did not fail');
};

test('the act carries the text and what the window knew, its time in seconds', () => {
  const act = editorAct('Add a digest\nwith charts', { uuid: 'x', nowMs: 1_798_000_000_500, focused: true, remote: false });
  assert.deepEqual(act, { version: 1, id: 'editor-x', text: 'Add a digest\nwith charts', at: 1_798_000_000.5, focused: true, remote: false });
  assert.deepEqual([...IDEA_ARGS], ['helm', 'idea', '--editor-act', '--json'], "no --source: the act's own road");
});

test('the box counts characters as helm does, and only a long text is a problem', () => {
  assert.equal(ideaProblem(''), null);
  assert.equal(ideaProblem(`  ${'⛵'.repeat(IDEA_MAX)}  `), null);
  assert.equal(ideaProblem('🚤'.repeat(IDEA_MAX)), null, 'a pair of UTF-16 units is one character');
  assert.match(ideaProblem('x'.repeat(IDEA_MAX + 3)) ?? '', /^3 characters too long/);
});

test('a filed idea says so, with the Backlog page when helm knows a clean one', () => {
  const kept = ideaOutcome(receipt({ state: 'kept', detail: 'filed in Sparks; kept for proposal — nothing started', course: 'https://example.invalid/c' }), null);
  assert.deepEqual([kept.filed, kept.course], ['yes', 'https://example.invalid/c']);
  assert.equal(kept.message, 'Idea filed in Sparks; kept for proposal — nothing started');
  for (const state of ['yours', 'queued']) assert.equal(ideaOutcome(receipt({ state, detail: 'filed in Sparks' }), null).filed, 'yes');
  assert.equal(ideaOutcome(receipt({ state: 'kept', course: 'javascript:alert(1)' }), null).course, null);
  assert.equal(ideaOutcome(`a warning\n${receipt({ state: 'kept' })}\n`, null).filed, 'yes');
});

test('a refusal is read from stdout, whatever the exit code, and may be tried again', () => {
  const r = ideaOutcome(receipt({ state: 'refused', why: 'sparks drop: no inbox configured' }), { message: 'Command failed', ran: true, code: 2 });
  assert.deepEqual([r.filed, r.message], ['no', 'The idea was not filed: sparks drop: no inbox configured']);
  assert.equal(ideaOutcome('', { message: 'regatta not found', ran: false, code: null }).filed, 'no');
  for (const old of ['usage: helm [-h]', "helm: error: unrecognized arguments: --editor-act"]) {
    const o = ideaOutcome('', { message: old, ran: true, code: 2 });
    assert.deepEqual([o.filed, /Update Regatta/.test(o.message)], ['no', true]);
  }
  assert.equal(ideaOutcome('', { message: 'regatta: helm not installed', ran: true, code: 2 }).message, 'The idea was not filed: regatta: helm not installed');
});

test('an answer that does not come is never called not filed', () => {
  const maybe = [
    ideaOutcome(receipt({ state: 'kept', detail: 'may be filed: look in Sparks before saying it again' }), null),
    ideaOutcome('', null),
    ideaOutcome('not json', null),
    ideaOutcome('', { message: 'killed', ran: true, code: null }),
    ideaOutcome('', { message: 'Traceback', ran: true, code: 1 }),
    ideaOutcome(receipt({ state: 'later' }), null),
  ];
  for (const o of maybe) {
    assert.equal(o.filed, 'unknown');
    assert.match(o.message, /look in Sparks/);
  }
});

test('run: stdin reaches the program whole, and a failure keeps its stdout and exit code', async () => {
  const text = JSON.stringify({ text: 'ünï — "quoted" $(x) `y`\n'.repeat(4000) });
  assert.equal(await run(node, ['-e', 'process.stdin.pipe(process.stdout)'], 20_000, undefined, text), text);
  const e = await fails(run(node, ['-e', 'console.log("said"); console.error("\\nwhy"); process.exitCode = 2'], 20_000, undefined, 'x'.repeat(4 << 20)));
  assert.deepEqual([e.message, e.code, e.stdout, e.ran, e.gone, e.timedOut], ['why', 2, 'said\n', true, false, false]);
});

test('run: a program that is not there, or may not run, never ran; one cut at its timeout did', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'regatta-idea-'));
  try {
    const gone = await fails(run(path.join(dir, 'none'), [], 20_000, undefined, 'x'));
    assert.deepEqual([gone.ran, gone.gone, gone.code], [false, true, null]);
    const plain = path.join(dir, 'plain');
    fs.writeFileSync(plain, 'no program', { mode: 0o600 });
    const denied = await fails(run(plain, [], 20_000, undefined, 'x'));
    assert.deepEqual([denied.ran, denied.gone], [false, false]);
    // ENOTDIR: Node throws it at once, where the two above come by the callback
    const through = await fails(run(path.join(plain, 'regatta'), [], 20_000, undefined, 'x'));
    assert.deepEqual([through.ran, through.gone, through.code], [false, false, null]);
    const loud = await fails(run(node, ['-e', 'process.stdout.write("x".repeat(33 * 1024 * 1024))'], 20_000));
    assert.deepEqual([loud.ran, loud.code], [true, null], 'cut at the output limit, it did run');
    const cut = await fails(run(node, ['-e', 'setInterval(() => {}, 1000)'], 500, undefined, 'x'));
    assert.deepEqual([cut.ran, cut.timedOut, cut.code], [true, true, null]);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

/** A window whose boxes and buttons the case answers one by one. */
function stage(outcome: (text: string) => IdeaOutcome) {
  const boxes: Array<{ value: string; type(text: string): void; accept(text: string): void; enter(text: string): void; close(): void }> = [];
  const notes: Array<{ message: string; button: string | null; press(): void; dismiss(): void }> = [];
  const filed: string[] = [];
  const acts: Entered[] = [];
  const done: string[] = [];
  const ui: IdeaUi = {
    box: (value, typed, taken) =>
      new Promise((resolve) => {
        // VS Code shows one box: a new one closes the one before it, however it is still held.
        boxes[boxes.length - 1]?.close();
        // Enter takes the text at once; the box answers only when it has closed.
        let got: Entered | undefined;
        const accept = (t: string) => {
          typed(t);
          got = { text: t, nowMs: 1_798_000_000_000 + boxes.length, focused: boxes.length === 1 };
          taken();
        };
        const close = () => resolve(got);
        boxes.push({ value, type: typed, accept, enter: (t) => (accept(t), close()), close });
      }),
    file: async (e) => (acts.push(e), filed.push(e.text), outcome(e.text)),
    say: (_kind, message, button) => new Promise((resolve) => notes.push({ message, button, press: () => resolve(true), dismiss: () => resolve(false) })),
    openPage: async (url) => void done.push(`page ${url}`),
    copy: async (text) => void done.push(`copy ${text}`),
  };
  const settle = () => new Promise((r) => setImmediate(r));
  return { ui, boxes, notes, filed, acts, done, settle };
}
const no = (): IdeaOutcome => ({ filed: 'no', message: 'refused', course: null, why: null });

test('a refused idea comes back in its own box, whatever was typed in another meanwhile', async () => {
  const w = stage((t) => (t === 'B' ? { ...no(), filed: 'yes' } : no()));
  const idea = ideaCommand(w.ui);
  const first = idea();
  w.boxes[0].enter(' A ');
  await w.settle();
  const second = idea();
  assert.equal(w.boxes[1].value, 'A', 'the next box holds the refused text');
  w.boxes[1].enter('B');
  await w.settle();
  w.notes[1].dismiss();
  await second;
  w.notes[0].press();
  await w.settle();
  assert.equal(w.boxes[2].value, 'A');
  w.boxes[2].type('');
  w.boxes[2].close();
  await first;
  assert.deepEqual(w.filed, ['A', 'B']);
  void idea();
  assert.equal(w.boxes[3].value, '', 'emptied by hand, it is gone');
});

test('two refusals each keep their own text', async () => {
  const w = stage(no);
  const idea = ideaCommand(w.ui);
  const runs = [idea()];
  w.boxes[0].enter('A');
  await w.settle();
  runs.push(idea());
  w.boxes[1].enter('B');
  await w.settle();
  w.notes[0].press();
  await w.settle();
  assert.equal(w.boxes[2].value, 'A');
  w.boxes[2].type('');
  w.boxes[2].close();
  w.notes[1].dismiss();
  await Promise.all(runs);
  void idea();
  assert.equal(w.boxes[3].value, 'B');
});

test('a box that closes keeps its text; one being filed, filed or perhaps filed is not offered again', async () => {
  const w = stage((t) => ({ filed: t === 'maybe' ? 'unknown' : 'yes', message: 'm', course: 'https://example.invalid/c', why: null }));
  const idea = ideaCommand(w.ui);
  const cut = idea();
  w.boxes[0].type('half an id');
  w.boxes[0].close();
  await cut;
  const run = idea();
  assert.equal(w.boxes[1].value, 'half an id');
  w.boxes[1].enter('done');
  await w.settle();
  assert.equal(w.notes[0].button, 'Open the Backlog');
  w.notes[0].press();
  await run;
  const maybe = idea();
  assert.equal(w.boxes[2].value, '');
  w.boxes[2].enter('maybe');
  await w.settle();
  assert.equal(w.notes[1].button, 'Copy the Idea');
  w.notes[1].press();
  await maybe;
  const blank = idea();
  assert.equal(w.boxes[3].value, '');
  w.boxes[3].enter('   ');
  await blank;
  assert.deepEqual([w.done, w.filed], [['page https://example.invalid/c', 'copy maybe'], ['done', 'maybe']]);
});

test('a second box takes over what the open one held', async () => {
  const w = stage(no);
  const idea = ideaCommand(w.ui);
  const first = idea();
  w.boxes[0].type('half an idea');
  const second = idea();
  await first;
  assert.equal(w.boxes[1].value, 'half an idea');
  w.boxes[1].type('');
  w.boxes[1].close();
  await second;
  void idea();
  assert.equal(w.boxes[2].value, '', 'and holds the only copy');
});

test('a refused text sent again from a later box is not offered by its old notice, nor by the next box', async () => {
  for (const end of ['yes', 'unknown'] as const) {
    let turn = 0;
    const w = stage(() => (turn++ ? { ...no(), filed: end } : no()));
    const idea = ideaCommand(w.ui);
    const first = idea();
    w.boxes[0].enter('A');
    await w.settle();
    void idea();
    w.boxes[1].enter('A');
    await w.settle();
    w.notes[0].press();
    await w.settle();
    assert.equal(w.boxes.length, 2, end);
    assert.match(w.notes[2].message, /sent again from another box/);
    w.notes[2].dismiss();
    await first;
    void idea();
    assert.equal(w.boxes[2].value, '', end);
  }
});

test('a refused text filed at the second try is not offered again', async () => {
  let turn = 0;
  const w = stage(() => (turn++ ? { ...no(), filed: 'yes' } : no()));
  const idea = ideaCommand(w.ui);
  const run = idea();
  w.boxes[0].enter('A');
  await w.settle();
  w.notes[0].press();
  await w.settle();
  w.boxes[1].enter('A');
  await w.settle();
  w.notes[1].dismiss();
  await run;
  void idea();
  assert.deepEqual([w.filed, w.boxes[2].value], [['A', 'A'], '']);
});

test('what the window knew at Enter is what gets filed, each try with its own', async () => {
  const w = stage(no);
  const run = ideaCommand(w.ui)();
  w.boxes[0].enter(' A ');
  await w.settle();
  w.notes[0].press();
  await w.settle();
  w.boxes[1].enter('A');
  await w.settle();
  w.notes[1].dismiss();
  await run;
  assert.deepEqual(w.acts, [
    { text: 'A', nowMs: 1_798_000_000_001, focused: true },
    { text: 'A', nowMs: 1_798_000_000_002, focused: false },
  ]);
});

test('an old notice takes over the open box that holds its text, so no second copy is kept', async () => {
  for (const end of ['filed', 'emptied', 'edited', 'cleared'] as const) {
    const w = stage((t) => (t === 'A fixed' ? { ...no(), filed: 'yes' } : no()));
    const idea = ideaCommand(w.ui);
    void idea();
    w.boxes[0].enter('A');
    await w.settle();
    void idea();
    assert.equal(w.boxes[1].value, 'A');
    if (end === 'edited') w.boxes[1].type('A fix');
    if (end === 'cleared') w.boxes[1].type('');
    w.notes[0].press();
    await w.settle();
    assert.equal(w.boxes[2].value, 'A', `${end}: its own text`);
    if (end === 'emptied') {
      w.boxes[2].type('');
      w.boxes[2].close();
    } else w.boxes[2].enter('A fixed');
    await w.settle();
    void idea();
    assert.equal(w.boxes[3].value, end === 'edited' ? 'A fix' : '', `${end}: other words typed meanwhile are kept, A is not`);
  }
});

test('a text Enter took is not offered by a command run before its box has closed', async () => {
  let turn = 0;
  const w = stage(() => (turn++ ? { ...no(), filed: 'yes' } : no()));
  const idea = ideaCommand(w.ui);
  void idea();
  w.boxes[0].enter('A');
  await w.settle();
  void idea();
  assert.equal(w.boxes[1].value, 'A');
  w.boxes[1].accept('A');
  void idea();
  assert.equal(w.boxes[2].value, '', 'the open box was taken already');
  await w.settle();
  w.boxes[2].close();
  await w.settle();
  w.notes[0].press();
  await w.settle();
  assert.match(w.notes[2].message, /sent again from another box/);
  void idea();
  assert.deepEqual([w.filed, w.boxes[3].value], [['A', 'A'], '']);
});
