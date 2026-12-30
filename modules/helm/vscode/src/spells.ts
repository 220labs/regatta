// The owner's focused time in VS Code, for the daily report (docs/owner-time-2026-12-29.md): times, a digest of the
// checkout and its worktree's name, never a path, a file's name or a word of one: a confidential repo's path stays with
// it, and this log is outside every scope. Unlike presence.ts, which says only "now", it is kept.
import { createHash } from 'node:crypto';
import * as fs from 'node:fs';
import * as path from 'node:path';

type State = { focused: boolean; active: boolean };
type Disposable = { dispose(): void };
export type Place = { top?: string; worktree?: string };

/** A workspace folder as the log may hold it: `top`, the first 16 hex digits of the sha256 of the folder cut where its
 * checkout keeps its worktrees, and `worktree`, the worktree's own folder name. The reader (plumb's owner_sources.py)
 * knows the checkouts, takes the same digest of each and matches. No folder, no place. */
export function placeOf(folder: string): Place {
  if (!folder) return {};
  const parts = folder.split('/');
  const cut = parts.findIndex((p, i) => p === '.claude' && parts[i + 1] === 'worktrees' && !!parts[i + 2]);
  const top = createHash('sha256').update(cut < 0 ? folder : parts.slice(0, cut).join('/')).digest('hex').slice(0, 16);
  return cut < 0 ? { top } : { top, worktree: parts[cut + 2] };
}

const SAMPLE_MS = 15_000;
/** Longer than this between two samples: the Mac slept, and the spell ended before it did. */
const GAP_MS = 60_000;
/** A spell is written this often while it runs, so a window that is killed loses little. */
const CHUNK_MS = 300_000;

/** Append one {"start", "end", "top", "worktree"} line (epoch seconds) to `<dir>/<yyyy-mm>.jsonl` for each spell the window was
 * focused and in use. Nothing is written or created while `root` (the regatta config dir) is missing. */
export function watchSpells(
  dir: string,
  state: () => State,
  folder: () => string,
  changed: (f: () => void) => Disposable,
  warn: (message: string) => void,
  root: string,
): Disposable {
  let spell: { start: number; last: number; folder: string } | null = null;
  let disposed = false;
  let warned = false;
  const write = () => {
    if (!spell || spell.last <= spell.start || !fs.existsSync(root)) return;
    try {
      fs.mkdirSync(dir, { recursive: true });
      const day = new Date(spell.last);
      const file = path.join(dir, `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, '0')}.jsonl`);
      fs.appendFileSync(file, JSON.stringify({ start: spell.start / 1000, end: spell.last / 1000, ...placeOf(spell.folder) }) + '\n', { mode: 0o600 });
    } catch {
      if (!warned) { warn('helm: focused time could not be written'); warned = true; }
    }
  };
  const sample = () => {
    if (disposed) return;
    const now = Date.now();
    const s = state();
    const here = folder();
    if (spell && (now - spell.last > GAP_MS || now < spell.last)) { write(); spell = null; }
    if (spell) spell.last = now;
    if (spell && (!s.focused || !s.active || spell.folder !== here)) { write(); spell = null; }
    if (!s.focused || !s.active) return;
    if (!spell) spell = { start: now, last: now, folder: here };
    if (spell.last - spell.start >= CHUNK_MS) { write(); spell = { start: now, last: now, folder: here }; }
  };
  const listener = changed(sample);
  const timer = setInterval(sample, SAMPLE_MS);
  timer.unref();
  sample();
  return { dispose() {
    sample();
    write();
    spell = null;
    disposed = true;
    clearInterval(timer);
    listener.dispose();
  } };
}
