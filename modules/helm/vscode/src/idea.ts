// The editor's idea command (idea-entry S10): the act `regatta helm idea --editor-act` reads on
// stdin, and what its answer means. Pure: never imports `vscode`, so `node --test` covers it.
//
// The act says what this window knew as Enter was pressed. helm judges it (`idea_capture.py`): only
// one from a focused local window, handed over at once and by no agent's shell, is attended
// evidence, and only then may a start word in the text count. Any other act files and asks.

import { cleanBoardUrl } from './regatta';

/** `helm idea`'s own cap (IDEA_TEXT_MAX), in characters as Python counts them. */
export const IDEA_MAX = 4000;
export const IDEA_ARGS = ['helm', 'idea', '--editor-act', '--json'] as const;
/** The receipt holds characters a bare locale cannot print. */
export const IDEA_ENV = { PYTHONUTF8: '1' };
/** Past helm's own 30 s for the drop and a drain that holds the lock before it. */
export const IDEA_TIMEOUT_MS = 90_000;

export interface EditorAct {
  version: 1;
  id: string;
  text: string;
  /** Seconds since the epoch. */
  at: number;
  /** The window had the focus. */
  focused: boolean;
  /** The extension runs on a remote host, which cannot say that somebody is at it. */
  remote: boolean;
}

/** `uuid`: a new one for each act, since helm files an act's id once. */
export function editorAct(text: string, o: { uuid: string; nowMs: number; focused: boolean; remote: boolean }): EditorAct {
  return { version: 1, id: `editor-${o.uuid}`, text, at: o.nowMs / 1000, focused: o.focused, remote: o.remote };
}

/** What the text box says under the text, or null. An empty box says nothing: Enter then files nothing. */
export function ideaProblem(text: string): string | null {
  const over = [...text.trim()].length - IDEA_MAX;
  return over > 0 ? `${over} characters too long: an idea holds at most ${IDEA_MAX}` : null;
}

export interface IdeaOutcome {
  /** `unknown`: it may be in Sparks, so it is not offered again as it stands. */
  filed: 'yes' | 'no' | 'unknown';
  message: string;
  /** The Backlog's page, where the idea's card will be. */
  course: string | null;
  /** For the log: helm's own state or failure, never the idea's words. */
  why: string | null;
}

const LOOK = 'look in Sparks before saying it again';

/** `--json` prints one receipt; the last line that is one is read, so a warning before it does no harm. */
function receiptOf(stdout: string): Record<string, unknown> | null {
  for (const line of stdout.split(/\r?\n/).reverse()) {
    try {
      const d = JSON.parse(line) as Record<string, unknown> | null;
      if (d && typeof d === 'object' && d.kind === 'idea' && typeof d.state === 'string') return d;
    } catch {
      // not the receipt
    }
  }
  return null;
}

/** What to tell the owner: from the receipt where there is one, else from how the CLI failed. */
export function ideaOutcome(stdout: string, failure: { message: string; ran: boolean; code: number | null } | null): IdeaOutcome {
  const r = receiptOf(stdout);
  if (r) {
    const state = String(r.state);
    const said = [r.detail, r.why].find((v): v is string => typeof v === 'string' && v !== '') ?? state;
    const course = cleanBoardUrl(r.course);
    if (state === 'refused') return { filed: 'no', message: `The idea was not filed: ${said}`, course: null, why: said };
    if (/^may be filed/.test(said)) return { filed: 'unknown', message: `The idea ${said}.`, course, why: said };
    if (['kept', 'yours', 'queued'].includes(state)) return { filed: 'yes', message: `Idea ${said}`, course, why: state };
    return { filed: 'unknown', message: `helm answered "${state}", which this extension does not know: ${LOOK}.`, course, why: state };
  }
  if (failure && !failure.ran) return { filed: 'no', message: `The idea was not filed: ${failure.message}`, course: null, why: failure.message };
  // Exit 2 with no receipt: refused before anything ran, by the CLI ("helm not installed") or, for a
  // helm from before this command, by its argument parser, whose first line is its usage.
  if (failure?.code === 2) {
    const why = /^usage:|unrecognized arguments|invalid choice/.test(failure.message) ? 'this helm does not know the command. Update Regatta.' : failure.message;
    return { filed: 'no', message: `The idea was not filed: ${why}`, course: null, why: failure.message };
  }
  return { filed: 'unknown', message: `No answer from helm, so the idea may be filed: ${LOOK}.`, course: null, why: failure?.message ?? 'no receipt' };
}

/** What Enter took, with what the window knew at that moment (the act's own `at` and `focused`). */
export interface Entered {
  text: string;
  nowMs: number;
  focused: boolean;
}

/** What the command needs of the window (regattaView.ts gives VS Code's). */
export interface IdeaUi {
  /**
   * The text box: what Enter took, or undefined once it closes any other way. `typed` hears each
   * change, and `taken` the moment Enter takes the text, before the box has closed.
   */
  box(value: string, typed: (text: string) => void, taken: () => void): Promise<Entered | undefined>;
  file(entered: Entered): Promise<IdeaOutcome>;
  /** A message with at most one button; true when it was pressed. */
  say(kind: 'info' | 'warning', message: string, button: string | null): Promise<boolean>;
  openPage(url: string): Promise<void>;
  copy(text: string): Promise<void>;
}

/** A text not filed yet. `settled`: it is being filed, or was, or may have been, so it is offered no more. */
interface Draft {
  text: string;
  settled: boolean;
}

/**
 * The command: a box, then file it. A text that did not get filed is kept, in memory alone, for the
 * next box: one helm refused, and one whose box closed (another picker takes its place as Escape
 * does, and VS Code tells the two apart to nobody). Runs overlap: a second box closes the open one
 * and takes over its text, and a refusal may still show while its text is filed from a later box.
 */
export function ideaCommand(ui: IdeaUi): () => Promise<void> {
  let kept: Draft[] = [];
  let open: { seen: string; draft: Draft | null; taken: boolean } | null = null;
  return async () => {
    let value = '';
    let draft: Draft | null = null;
    if (open) {
      ({ seen: value, draft } = open);
      open.taken = true;
    } else {
      kept = kept.filter((d) => !d.settled);
      draft = kept.pop() ?? null;
      value = draft?.text ?? '';
    }
    for (;;) {
      const box = { seen: value, draft, taken: false };
      open = box;
      const entered = await ui.box(value, (t) => (box.seen = t), () => {
        // Being filed from here on: a command run before the box has closed must not copy it.
        if (open === box) open = null;
        if (box.draft && box.draft.text === box.seen.trim()) box.draft.settled = true;
      });
      const text = entered?.text.trim();
      if (open === box) open = null;
      if (text === undefined && !box.taken && box.seen.trim()) kept.push(draft?.text === box.seen ? draft : { text: box.seen, settled: false });
      if (!entered || !text) return;
      const mine: Draft = draft?.text === text ? draft : { text, settled: false };
      mine.settled = true;
      const got = await ui.file({ ...entered, text });
      if (got.filed === 'yes') {
        if ((await ui.say('info', got.message, got.course && 'Open the Backlog')) && got.course) await ui.openPage(got.course);
        return;
      }
      if (got.filed === 'unknown') {
        // Never offered again as it stands: a second press could file it twice.
        if (await ui.say('warning', got.message, 'Copy the Idea')) await ui.copy(text);
        return;
      }
      mine.settled = false;
      kept.push(mine);
      if (!(await ui.say('warning', got.message, 'Edit and Try Again'))) return;
      if (mine.settled) {
        await ui.say('info', 'That idea was sent again from another box since.', null);
        return;
      }
      kept = kept.filter((d) => d !== mine);
      draft = mine;
      value = text;
      // A later box still holds this same text: take it over, or its close would keep a second copy.
      // One that holds other words by now keeps them for the next box.
      if (open?.draft === mine && (!open.seen.trim() || open.seen.trim() === text)) open.taken = true;
    }
  };
}
