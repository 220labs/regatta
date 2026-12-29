import { test } from 'node:test';
import * as assert from 'node:assert/strict';
import * as fs from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';
import { watchPresence } from '../presence';

test('presence follows focus and activity and removes its sample on disposal', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'regatta-presence-'));
  let state = { focused: true, active: true };
  let publish = () => {};
  let disposed = false;
  const warnings: string[] = [];
  const watcher = watchPresence(dir, () => state, (f) => {
    publish = f; return { dispose: () => { disposed = true; } };
  }, (s) => warnings.push(s));
  const file = path.join(dir, `${process.pid}.json`);
  try {
    const first = JSON.parse(fs.readFileSync(file, 'utf8'));
    assert.deepEqual(Object.keys(first).sort(), ['active', 'focused', 't']);
    assert.ok(first.focused && first.active);
    assert.ok(Math.abs(Date.now() / 1000 - first.t) < 2);
    assert.equal(fs.statSync(file).mode & 0o777, 0o600);
    for (state of [{ focused: false, active: true }, { focused: true, active: false }]) {
      publish();
      const next = JSON.parse(fs.readFileSync(file, 'utf8'));
      assert.equal(next.focused, state.focused);
      assert.equal(next.active, state.active);
    }
    // A failed sample immediately removes the old positive sample, and says why once.
    fs.mkdirSync(`${file}.tmp`);
    publish(); publish();
    assert.ok(!fs.existsSync(file));
    assert.equal(warnings.length, 1);
    fs.rmdirSync(`${file}.tmp`);
    publish();
    assert.ok(fs.existsSync(file));
    watcher.dispose();
    assert.ok(disposed);
    publish();
    assert.deepEqual(fs.readdirSync(dir), []);
  } finally {
    watcher.dispose();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('heartbeats stay fresh without a focus event and stop on disposal', (t) => {
  t.mock.timers.enable({ apis: ['setInterval', 'Date'], now: 1_800_000_000_000 });
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'regatta-presence-'));
  const watcher = watchPresence(dir, () => ({ focused: true, active: true }),
    () => ({ dispose() {} }), assert.fail);
  const file = path.join(dir, `${process.pid}.json`);
  try {
    const first = JSON.parse(fs.readFileSync(file, 'utf8')).t;
    for (let i = 0; i < 5; i++) {
      t.mock.timers.tick(15_000);
      assert.equal(JSON.parse(fs.readFileSync(file, 'utf8')).t, Date.now() / 1000);
    }
    assert.ok(Date.now() / 1000 - first > 45, 'initial sample alone would have expired');
    watcher.dispose();
    t.mock.timers.tick(60_000);
    assert.ok(!fs.existsSync(file));
  } finally {
    watcher.dispose();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('an install without the regatta config dir publishes nothing and creates nothing', () => {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), 'regatta-presence-'));
  const root = path.join(base, 'regatta');
  const dir = path.join(root, 'state', 'helm', 'presence');
  let publish = () => {};
  const watcher = watchPresence(dir, () => ({ focused: true, active: true }),
    (f) => { publish = f; return { dispose() {} }; }, assert.fail, root);
  try {
    assert.ok(!fs.existsSync(root));
    fs.mkdirSync(root);
    publish();
    assert.ok(fs.existsSync(path.join(dir, `${process.pid}.json`)));
  } finally {
    watcher.dispose();
    fs.rmSync(base, { recursive: true, force: true });
  }
});
