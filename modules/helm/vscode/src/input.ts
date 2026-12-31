// When the owner last touched this Mac, for spells.ts. VS Code's own `window.state.active` ends about a minute after the
// last key or press in the window's own document, and hears nothing of a webview (Claude Code's panel is one) nor of a
// scroll, so somebody reading a long reply there looks away. macOS says how long keyboard, mouse and trackpad were
// still, needs no grant for it, and says nothing of what was typed or where.
import { execFile } from 'node:child_process';

type Disposable = { dispose(): void };
export type Read = (done: (stdout: string) => void) => void;

const EVERY_MS = 15_000;
/** This long after the last touch a window in front still counts as in use: a screenful takes a while to read. */
export const QUIET_MS = 300_000;

const ioreg: Read = (done) => {
  if (process.platform !== 'darwin') return done('');
  execFile('/usr/sbin/ioreg', ['-c', 'IOHIDSystem', '-r', '-k', 'HIDIdleTime', '-d', '1'], { timeout: 5_000 },
    (error, stdout) => done(error ? '' : stdout));
};

/** `touched()`: whether the Mac was touched within QUIET_MS, as far as the last reading knows; false where none came.
 * Read only while the window is focused. */
export function watchInput(focused: () => boolean, changed: (f: () => void) => Disposable, read: Read = ioreg): Disposable & { touched(): boolean } {
  let last = -Infinity;
  const sample = () => {
    if (!focused()) return;
    read((stdout) => {
      const idle = /"HIDIdleTime" = (\d+)/.exec(stdout);   // nanoseconds
      if (idle) last = Math.max(last, Date.now() - Number(idle[1]) / 1e6);
    });
  };
  const listener = changed(sample);
  const timer = setInterval(sample, EVERY_MS);
  timer.unref();
  sample();
  return {
    touched: () => Date.now() - last < QUIET_MS,
    dispose() { clearInterval(timer); listener.dispose(); },
  };
}
