// Running a CLI: its answer, or a CliError that says what is known of the failure. Pure: never
// imports `vscode`, so `node --test` covers it. Moved out of regattaView.ts with idea-entry S10.

import { ChildProcess, execFile } from 'node:child_process';
import { firstLine } from './util';

/** A CLI that failed; `timedOut`: it was killed at its timeout, so its answer is unknown, not no. */
export class CliError extends Error {
  /** False when no program ran at all, so it did nothing. */
  readonly ran: boolean;
  /** Its exit code; null when it did not run or a signal ended it. */
  readonly code: number | null;
  /** What it printed before it failed: a `--json` refusal is there, not on stderr. */
  readonly stdout: string;

  constructor(
    message: string,
    readonly timedOut: boolean,
    /** The program itself is gone (a moved clone, a removed worktree): it is looked up again. */
    readonly gone = false,
    end: { ran?: boolean; code?: number | null; stdout?: string } = {},
  ) {
    super(message);
    this.ran = end.ran ?? true;
    this.code = end.code ?? null;
    this.stdout = end.stdout ?? '';
  }
}

export const timedOut = (e: unknown) => e instanceof CliError && e.timedOut;

/**
 * Run a CLI. On Windows a `.cmd` shim runs only through a shell, the program quoted (as Sheepfold
 * runs the spacesheep CLI). `env`: variables added to this process's own. `input`: its whole stdin.
 */
export function run(program: string, args: readonly string[], timeout: number, env?: Record<string, string>, input?: string): Promise<string> {
  const win = process.platform === 'win32';
  const command = win ? [`"${program.replace(/"/g, '')}"`, ...args.map((a) => `"${a.replace(/"/g, '')}"`)].join(' ') : program;
  return new Promise((resolve, reject) => {
    const opts = { timeout, maxBuffer: 32 * 1024 * 1024, windowsHide: true, shell: win, env: env ? { ...process.env, ...env } : undefined };
    let child: ChildProcess;
    try {
      child = execFile(command, win ? [] : [...args], opts, (err, stdout, stderr) => {
        if (!err) return resolve(String(stdout));
        const code = (err as { code?: unknown }).code;
        reject(
          new CliError(firstLine(String(stderr)) || err.message, err.killed === true, code === 'ENOENT', {
            // A system's word (ENOENT, EACCES, EMFILE) is a start that failed; Node's own ERR_… comes of a program that ran.
            ran: !(typeof code === 'string' && !code.startsWith('ERR_')),
            code: typeof code === 'number' ? code : null,
            stdout: String(stdout),
          }),
        );
      });
    } catch (e) {
      // Node throws the rarer ones (ENOTDIR, ENOMEM) at once instead.
      reject(new CliError(e instanceof Error ? e.message : String(e), false, false, { ran: false }));
      return;
    }
    if (input !== undefined) {
      // A program that ends without reading closes the pipe: its exit says why, not the write.
      child.stdin?.on('error', () => undefined);
      child.stdin?.end(input);
    }
  });
}
