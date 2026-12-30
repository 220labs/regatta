import { test } from 'node:test';
import * as assert from 'node:assert/strict';
import * as fs from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';
import { createHash } from 'node:crypto';
import { placeOf, watchSpells } from '../spells';

const TREES = ['.claude', 'worktrees'].join('/');
const T0 = 1_800_000_000_000;
const sha = (s: string) => createHash('sha256').update(s).digest('hex').slice(0, 16);
const HARBOR = sha('/w/harbor'), QUAY = sha('/w/quay');

function setUp(t: any, made = true) {
  t.mock.timers.enable({ apis: ['setInterval', 'Date'], now: T0 });
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'regatta-spells-'));
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const root = path.join(base, 'regatta');
  if (made) fs.mkdirSync(root);
  const dir = path.join(root, 'state', 'helm', 'vscode-time');
  const at = { state: { focused: true, active: true }, folder: '/w/harbor', fire: () => {} };
  const watcher = watchSpells(dir, () => at.state, () => at.folder,
    (f) => { at.fire = f; return { dispose() {} }; }, assert.fail, root);
  // a sample at a time: a mocked clock stands at the end of a longer tick for every sample in it
  const run = (ms: number) => { for (let i = 0; i < ms; i += 15_000) t.mock.timers.tick(15_000); };
  const rows = () => (fs.existsSync(dir) ? fs.readdirSync(dir) : [])
    .flatMap((f) => fs.readFileSync(path.join(dir, f), 'utf8').trim().split('\n').map((l) => JSON.parse(l)))
    .map((r) => [r.start - T0 / 1000, r.end - T0 / 1000, r.top, ...(r.worktree ? [r.worktree] : [])]);
  return { root, dir, at, watcher, rows, run };
}

test('a spell is the time a window is focused and in use, with its checkout as a digest and no path', (t) => {
  const { dir, at, watcher, rows, run } = setUp(t);
  run(45_000);
  assert.deepEqual(rows(), []);
  at.state = { focused: true, active: false };
  at.fire();
  assert.deepEqual(rows(), [[0, 45, HARBOR]]);
  run(120_000);   // idle: no time
  at.state = { focused: true, active: true };
  at.fire();
  run(30_000);
  at.folder = `/w/quay/${TREES}/roof/modules/gutter`;
  at.fire();
  run(15_000);
  watcher.dispose();
  assert.deepEqual(rows(), [[0, 45, HARBOR], [165, 195, HARBOR], [195, 210, QUAY, 'roof']]);
  const file = path.join(dir, fs.readdirSync(dir)[0]);
  assert.equal(fs.statSync(file).mode & 0o777, 0o600);
  assert.deepEqual(Object.keys(JSON.parse(fs.readFileSync(file, 'utf8').split('\n')[0])).sort(), ['end', 'start', 'top']);
  const log = fs.readFileSync(file, 'utf8');
  for (const word of ['/w', 'harbor', 'quay', 'gutter']) assert.ok(!log.includes(word), word);
  run(60_000);
  assert.equal(rows().length, 3);
});

test('a place is the checkout, cut where it keeps its worktrees', () => {
  assert.deepEqual(placeOf(''), {});
  assert.deepEqual(placeOf('/w/harbor'), { top: HARBOR });
  assert.deepEqual(placeOf(`/w/harbor/${TREES}/roof`), { top: HARBOR, worktree: 'roof' });
  assert.deepEqual(placeOf(`/w/harbor/${TREES}`), { top: sha(`/w/harbor/${TREES}`) });
  assert.match(placeOf('/w/harbor').top ?? '', /^[0-9a-f]{16}$/);
});

test('a long spell is written as it runs, and one the Mac slept through ends before the sleep', (t) => {
  const { at, watcher, rows, run } = setUp(t);
  run(330_000);
  assert.deepEqual(rows(), [[0, 300, HARBOR]]);
  t.mock.timers.setTime(T0 + 4_000_000);   // no sample ran: asleep
  at.fire();
  assert.deepEqual(rows()[1], [300, 330, HARBOR]);
  run(15_000);
  watcher.dispose();
  assert.equal(rows().length, 3);
  assert.equal(rows()[2][0], 4000);
});

test('an install without the regatta config dir writes nothing and creates nothing', (t) => {
  const { root, at, watcher, run } = setUp(t, false);
  run(330_000);
  at.state = { focused: false, active: true };
  at.fire();
  watcher.dispose();
  assert.ok(!fs.existsSync(root));
});
