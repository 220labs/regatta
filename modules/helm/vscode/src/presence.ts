// Charterer S7: local window presence, with no session labels, paths, or model calls.
import * as fs from 'node:fs';
import * as path from 'node:path';

type State = { focused: boolean; active: boolean };
type Disposable = { dispose(): void };

/** One file per window process. Readers require an active, focused sample no older than 45 s.
 * Inject the window API so lifecycle and stale-file behavior can be tested without VS Code.
 * With `root`, nothing is published while that directory (the regatta config dir) is missing. */
export function watchPresence(
  dir: string,
  state: () => State,
  changed: (f: () => void) => Disposable,
  warn: (message: string) => void,
  root?: string,
): Disposable {
  const file = path.join(dir, `${process.pid}.json`);
  const tmp = `${file}.tmp`;
  let disposed = false;
  let warned = false;
  const publish = () => {
    if (disposed) return;
    // Only where Regatta is set up: an install without its config dir creates nothing and writes nothing.
    if (root !== undefined && !fs.existsSync(root)) { try { fs.unlinkSync(file); } catch {} return; }
    try {
      const s = state();
      fs.mkdirSync(dir, { recursive: true });
      fs.writeFileSync(tmp, JSON.stringify({ t: Date.now() / 1000, focused: s.focused, active: s.active }), { mode: 0o600 });
      fs.renameSync(tmp, file);
    } catch {
      // A failed refresh must not leave a previous positive sample looking current.
      try { fs.unlinkSync(file); } catch {}
      if (!warned) { warn('charterer: local window presence could not be published'); warned = true; }
    }
  };
  const listener = changed(publish);
  const timer = setInterval(publish, 15_000);
  timer.unref();
  publish();
  return { dispose() {
    disposed = true;
    clearInterval(timer);
    listener.dispose();
    for (const f of [file, tmp]) { try { fs.unlinkSync(f); } catch {} }
  } };
}
