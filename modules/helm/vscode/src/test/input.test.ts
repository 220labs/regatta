import { test } from 'node:test';
import * as assert from 'node:assert/strict';
import { QUIET_MS, watchInput } from '../input';

test('the Mac counts as touched until five minutes after its last key, press or scroll', (t) => {
  t.mock.timers.enable({ apis: ['setInterval', 'Date'], now: 1_800_000_000_000 });
  const at = { focused: true, idle: 2_000 as number | null, reads: 0, fire: () => {} };
  const input = watchInput(() => at.focused, (f) => { at.fire = f; return { dispose() {} }; },
    (done) => { at.reads++; done(at.idle === null ? '' : `  "HIDIdleTime" = ${at.idle * 1e6}\n`); });
  assert.equal(input.touched(), true);
  const run = (ms: number) => { for (let i = 0; i < ms; i += 15_000) { at.idle = at.idle === null ? null : at.idle + 15_000; t.mock.timers.tick(15_000); } };
  run(QUIET_MS - 15_000);
  assert.equal(input.touched(), true);
  run(15_000);
  assert.equal(input.touched(), false);
  at.idle = 0;   // a scroll
  at.fire();
  assert.equal(input.touched(), true);
  // a reading that fails takes nothing back, and a window behind another asks nothing
  at.idle = null;
  run(60_000);
  assert.equal(input.touched(), true);
  at.focused = false;
  const reads = at.reads;
  run(60_000);
  assert.equal(at.reads, reads);
  input.dispose();
});

test('where the Mac gives no reading nothing is claimed', () => {
  const input = watchInput(() => true, () => ({ dispose() {} }), (done) => done(''));
  assert.equal(input.touched(), false);
  input.dispose();
});
