#!/usr/bin/env python3
"""sheep_gate — the privacy gate in front of every sessionpipe hook entry. Stdlib, Python 3.9.

    python3 <overlay>/hooks/sheep_gate.py "<sessionpipe-hook>" <harness> <Event>

`bin/sheep gate` rewrites each sessionpipe entry to this form — Claude Code's settings.json,
Codex's hooks.json, Antigravity's hooks.json (the harness is the argv's second-last word);
sessionpipe's own command is the argv after this script. The gate reads the hook's stdin JSON
and, when the event is private, exits 0 having sent nothing of it: sessionpipe never runs on it, so
no outbox line, no sink (the one thing a newly fenced session sends is its text-free end, "Close"
below; what a Claude Code session still sends when only an event's text is private: "Own" and "Cut"). Otherwise it runs sessionpipe's command with the same stdin bytes; its
stdout (a PermissionRequest answer) passes through, its exit code does not — a script under
hooks/ never exits non-zero (AGENTS.md), and a crashing sessionpipe must not block a tool or
erase a prompt. Antigravity 1.5.2 reads `{}` as a deny. For it the gate prints nothing
on every path and discards sessionpipe's stdout (0.5.0 only ever answers `{}` there).
Dropping a private reporting event does not deny the tool: Regatta's separate guard
handler owns tool decisions, including its decision/reason JSON on a denial.

Where a session runs, per harness: Claude Code and Codex put `cwd` in the event (Codex's
`transcript_path` is a rollout under $CODEX_HOME/sessions, which says nothing of the folder, so only
Claude Code's is read as a slug); Antigravity has no `cwd` but `workspacePaths` (file:// URIs or
paths), each judged, and this process's cwd only when it names none.

Why it exists: sessionpipe has no folder rule — its config holds sinks and per-harness switches,
its filter is per tier and event type — so the vault has to be dropped before sessionpipe ever
sees the event (docs/record/orchestration-proposal-2026-10-02.md, section 4, section 5h, E1; D1).

Private (the one definition; bin/sheep imports `private_reason` for forget-private and audit,
bin/helmlib.py's GUARDED (planlib.py before rename S5) and bin/memo's `never_mirrored` read PRIVATE_REPOS, talk_nudge.py
`private_reason`):
- a path at or under ~/projects/<repo> for each of PRIVATE_REPOS (the vault, `transcripts`,
  each `regatta/guarded` name; their worktrees included), or one with any of those names as a path part
  (helmlib's rule: a worktree's toplevel is named for its topic, not its repo), or anything
  whose real path runs through a vault's `_secrets` folder (the `lighthouse/vaults` key). Two guarded repos joined
  2026-10-16: planlib and bin/jev guarded them, this did not, and 22 of their sessions sat in the
  outbox;
- a path at or under the checkout of a repo in a closed confidential scope (`"confidential": true` in
  repos.json's scopes, read through the core's `confidential_roots()`; knowledge-layers D3,
  2026-10-20). Session readers pass `sessions=True`: a valid `sheep` block with
  `publish: all` opens that scope's sessions, without Team routing; any other closed confidential
  scope taking the repo keeps it closed. A closed scope whose block reads (none, `pages`, `status`)
  sends status (below); only an invalid block is dark, which `sessions=DARK` reads. Pages and the
  board keep the default fence. Worktrees inside the checkout are included. A worktree made
  outside the checkout is caught only through its transcript slug (it starts with the checkout's). No
  registry file: PRIVATE_REPOS alone, as before the flag. A registry file that does not read, or
  a core that does not import beside one: every event is dropped (the fence cannot be read);
- a path that reaches those: ~/projects, ~, and every ancestor of ~ up to `/` (sessionpipe's
  own `isBroad` treats the home folder and its ancestors the same way), and any folder that holds
  one of the roots above (a scope key nests, `films/<repo>`).
Paths compare case-folded: APFS here is case-insensitive, so `~/Projects/Archive` is the same
folder. A session is private when its `cwd` (else this process's, which is what sessionpipe
falls back to), $CLAUDE_PROJECT_DIR, or the folder its transcript is filed under (Claude Code's
slug of the start directory: every non-alphanumeric character is `-`) says so. The slug is
lossy (the vault and `.personal` slug alike), which only ever drops more.

An event is also dropped when its raw text names a private path (a confidential root also in its
slug form, the folder its transcripts and memory sit under in any login dir, an Orca profile's
included) or an auto-memory file (`~/.claude/projects/<slug>/memory/…` links into
the vault/memory). What it costs the session after that: a Claude Code session whose folders are all open
goes on as "Own" and "Cut" below say; every other session stops reporting from its first dropped event. A session that `cd`s into the vault
stays blocked even after it leaves; what it sent before stays sent — `sheep forget-private` is the
deletion path.

The turn's own text (cr-s2-redo S7, 2026-12-23): at tier 2 sessionpipe's worker reads the person's and
the assistant's words from the transcript file, which the event's raw text never holds. So at each
Claude Code event where it can (all but NO_TURN_EVENT) the last TURN_BYTES of that file meet the same
rule, and a hit counts as one in the event does. Only what sessionpipe sends is judged (`_spoken`), never
a tool's input or result (a row nested past Python's JSON reader is judged whole), and by `_text_reason`
alone, with a sentence's full stop no part of a name: `_text_prefix`'s substring denial stays the event's
own. A UserPromptSubmit's own `prompt` and a Stop's `last_assistant_message` meet that rule too (`_own_words`):
the worker sends the first from the event, and the second from its transcript row, which may be written only
after this read. No cursor is kept: older text was judged at an earlier event, if one read it in time. Past
TURN_SECONDS this event is held back ("Own" below: a turn's end in its bare form), as each one is until the slow
text lies further back than TURN_BYTES, and the session is not marked, unless it sends status alone anyway; a transcript that is missing or does not read
is judged by the event alone, since sessionpipe reads none either. Residual: words *about* private content
that name no private path leave, redacted for secrets only; a repo that only a glob entry covers, where its
folder's name holds a space or a quote; the session's title, which is sent as it is; a Codex or Antigravity
session's transcript, which is not read here; text further back than TURN_BYTES, in one turn, after a read
that was too slow, or in a fork, whose new id sends from the start; a compaction summary, and
a prompt wrapped in a tag with attributes, which sessionpipe 0.5.0 sends and 0.22.1, whose rules these are,
does not; and a row written between this read and the worker's (a Stop's own last message is in the event).

Verified privacy drops are remembered under $XDG_STATE_HOME/regatta/sheep-gate (default: the
home folder's .local/state/regatta/sheep-gate), keyed by harness and sessionpipe's safe
session id in lower case. Case aliases share a denial on every platform, because
sessionpipe's facts filenames alias on case-insensitive filesystems.
Every later event of that session is dropped, its own Stop, Interrupt and SessionEnd included:
all three can read transcript text from an older `transcript_line`, and heavy events read
transcript facts. This chooses the later-Stop drop of
docs/sheep-teams-2026-11-03.md, S2,
over editing every instance's facts: a worker can overwrite an edited cursor or read it
before the gate advances it, and a new instance starts at zero. The gate's markers are
shared across SESSIONPIPE_STATE/CONFIG/SOCKET choices on Macs and Linux; no facts store
is opened and no platform-specific sessionpipe path is assumed. Empty directories are
atomic, contain no transcript text, and are never expired or reset at SessionStart (a
resumed session can still replay its history). A fresh session follows the current
scope policy, including a valid `sheep.publish=all` grant. Keep the gate state when moving sessionpipe state.
Relative XDG_STATE_HOME values are ignored, so a cwd change cannot move the marker store.
The gate repairs its own store's owner permissions (a chmod, never a creation); a read of a
store that does not exist yet, or that a file in its path makes impossible, finds no marker and
creates nothing. An unreadable
or symlinked store, or a write that still fails, drops the current event but cannot promise a lasting
fence; neither can a hook killed before recording its decision. Events without a session
id cannot be remembered; sessionpipe's supported adapters produce no session for them.
Not closed here (residual): a fork or a transcript copied to another host gets a new id
with no marker and a cursor of 0; a Stop job sessionpipe queued before the drop reads to
the transcript's end when it runs; Codex's ungated `notify` entry never meets the gate.
Policy-unreadable drops (including a core import failure or another policy exception) leave
no marker: the next event is judged afresh (B, the owner, 2026-11-04). During that unreadable
moment sessionpipe's cursor replay is not blocked. A verified private path or text match (for an
open Claude Code session the path alone: "Cut") still fences the session for good on the roads that pass a hook: its Stop-block Session-tab
delivery and its permission requests (phone approvals). sessionpipe's daemon also reaches a
session with no hook between: its resume road (`claude -p --resume <id>` in the session's start
folder) and its waiter road (`sessionpipe wait`, which reads the answer from the transcript) post
the answer back unjudged, and its fork road is the fork residual above. Closing those needs
sessionpipe to refuse a session by id (an upstream ask). A root named only as the start of a
longer name (`know.`, `know-wt/…`, a Codex cwd `know-topic`) drops that event, as before this
branch, with no lasting marker (beside an open session's own memory it cuts: "Own"): a later open Stop sends its turns, as main did, unless the turn's own
text names the root itself (`know.` at a sentence's end is one).
Changing HOME or an absolute XDG_STATE_HOME moves the store: carry the markers with it.
Builders pin SHEEP_POLICY_HOME to the original absolute home before installing a scratch
HOME. Guarded roots, confidential roots and ~ expansion keep that policy home; delivery
and marker stores remain pinned separately. A malformed policy home drops every event.

Own (sheep-own-files, 2026-12-23; the owner: "sessions shouldn't be tripping on their own files"): two texts of a
Claude Code session whose folders are all open hold back the event that carries them and nothing else; no marker, and
the next open event goes whole:
- the auto-memory folder of the session's own project, under any login dir: the slug its transcript is filed under or
  its main checkout's (of a linked worktree git's own files must agree on both sides, and that checkout be open).
  Anything else private beside it, or a `..` path part that may climb out of it (the folder is a link into the vault:
  a `/..` after its path on the same line, whatever stands between, since a name may hold a space; or any in a
  tool's input that names it, a file's own text there aside), and the event cuts the session, as below. A `..` elsewhere in a listing, a matched line or
  an answer climbs nowhere;
- the brief of a subagent (`Agent`, once `Task`) in its PreToolUse, which often repeats the run's list of closed
  folders. Its result is judged as any event, and Claude Code repeats the brief in it, so that event cuts the session.
No shell command is read to guess what it does: the text alone decides, and an unclear one cuts.
A turn's or the session's end held back (TURN_ENDS; also one that names a root only as the start of a longer name, or
whose turn was not judged in time) still sends its bare form, or the row would stand at working: STATUS_KEYS that name
nothing private, the session's start folder and no `transcript_path`, so the worker reads no text and keeps its cursor
and its title. Its git finds no repository (GIT_DIR, as for "Close"), so the row keeps the repo and branch the worker
learnt from an open event, never a branch made since; only for the first event of a session that had sent nothing is
git asked, or its row would name no repo. The next open Stop then sends the turn's words
from the transcript, and never a tool's input or output, which sessionpipe takes from events alone: proved against the
real 0.5.0, 0.22.0 and 0.22.1 workers (docs/sheep-own-2026-12-23/). The session's own memory folder is no hit in the
turn's words (turn_reasons, OWN), where all else private cuts: they are read again at every event, so one mention would
hold back all that follow, and holding a Stop back only puts the same words off to the next. So the path of an own
memory file, said in a prompt or an answer, does leave, as words about its content do, and so does its text once a later
tool event shows it without naming the folder: a copy read under another path, a background call's output, a `cd` to the
project's folder and then `memory/x` (residuals).
A bare event, here or under "Cut", meets the session's lock too: where another worker holds it past 0.5.0's wait (about
6 s: a slow sink, or a worker cut off, whose lock stands 5 min), its own worker puts it on a queue no other one reads. So
a detached child follows each bare event and hands it over again after each wait of AGAIN, git hidden, unless the session's
own turn has moved on since; a notification, a compaction or a subagent's event does not say so (_moves, _send_again).
Residuals: a prompt or a notification held back shows nothing until the next open event, and stops no older end; a phone message to a session
whose Stop was held back waits for its next open Stop, or 30 min on 0.5.0, since the daemon hears of no bare event ("Cut"
says why); a bare event still put back after the last go leaves the row to the session's next event or, for its end, to
the board's own timeout; one handed over again carries the time of that go; and a prompt sent at the very moment of a
go, or of a dropped end's bare form ("Cut"), may reach the board first.

Cut (the same step; the owner: "keep bare rows"): any other private path in the text of such a session's event, or in
its turn's words, guarded names and `_secrets` included, cuts the session to status for good, where it went dark
before (at a status scope's path it went to "Status" below, whose title stays live). The row stays, and what leaves from then on is what "Status" below lets go, in the bare form above:
- its title is the last one the worker learnt from an open event, so one written from the private text never shows; a
  session cut before it had one has none, and one sent before the cut stays as it is. Its model is the event's own or the last one learnt;
- its repo and branch are likewise the last ones learnt before the cut, and git is asked at the cutting event alone,
  where the session had sent nothing. Residual: one that had sent nothing, or tool events alone (they teach the worker
  neither), and is cut by a tool event shows no repo and no branch;
- no status event reaches sessionpipe's control daemon, as for "Close": the session had been open, and the daemon would
  answer a waiting phone message from a fork of it. Nor one a worker puts back on the queue: each bare form runs on a
  state folder of its own (_private_view). Residual: a message sent to the listed row later may still be
  answered from a fork, as for a dark session;
- the session's queued jobs are dropped, as at a fence, since one would read the real transcript: at the cut, again
  from a detached child once no worker of an open event is left (_settle_queue), and at each later event. One that a
  worker runs before that is the residual "Close" names, the title it learns included. Where a dropped job was the end
  of the session's last turn and what cut it came from beside that turn (a background subagent's event), that end goes
  in the bare form instead, or the row would stand at working (_end_dropped). Residual: a dropped prompt is not sent
  again, so the row shows that turn only at its end;
- a key that names something private is left out, and a folder that does (one named like a guarded one) gives way to
  the last one sent; with none to name, nothing goes (row_folder).
Two stores remember it, sheep-status and `sheep-cut`. While the second does not read, an open session's STATUS_EVENTS go
in the bare form, the rest stay back and nothing is marked, and one that would cut darkens the session, as before. A private folder later still darkens
the session whole, and a session in a closed scope's folder, one that enters it later included, goes dark at a guarded
path in its text or its turn's words (its own memory and a subagent's brief included), as before;
so does one in an open repo whose name goes on from a closed one's (`knowledge` beside `know`): its transcript's own
folder makes it a status session from its first event.

Status (sheep-status-only, 2026-11-24; the owner, 2026-11-23: "spacesheep is secure enough that we can
actually share the real value for these fields. Names of features are fine to share"). Two verdicts:
dark (sessions=DARK: guarded names, `transcripts`, `_secrets`, the broad paths, a council arm, an invalid
sheep block, an unread policy) sends nothing of the event and leaves the sheep-gate marker, as above; closed
(sessions=True, and not dark: a confidential scope whose sessions are not `all`) sends a Claude Code
session's status. A status session's events are rewritten before sessionpipe reads them:
- only SessionStart, UserPromptSubmit, Stop, StopFailure, Notification and SessionEnd go (STATUS_EVENTS):
  no tool, permission, subagent or compaction event;
- only STATUS_KEYS go: session id, cwd, model, prompt id, event name, source, reason, a notification's
  type. No prompt, no last assistant message, no notification text, no error, no tool input or output;
- `transcript_path` names a shadow under keel's state folder (status_transcript): the real file's newest
  custom and AI titles, its start cwd, branch and version, and its newest model on a sidechain assistant
  row with no content. No user or assistant text, so the worker's tier-2 read finds no turn, and the
  title still shows. Its login dir three folders up holds no registry and no account, so no live name, no
  claude.ai link and no account id is learnt, nor the desktop link (CLAUDE_CODE_HOST_SESSION_ID is cut);
- sessionpipe's stdout is discarded: SessionStart's line offers the Session tab, whose waiter reads the
  answer from the transcript, and a status session has no road in (control folders and Talk keep
  sessions=True, so they still leave it out).
What reaches spacesheep is then the session's folder, repo, branch, title, model, machine and state.
A status session is status for good: the sheep-status store (beside sheep-gate's) keeps it so, so a
session that leaves the scope never sends the turns it spent there; a dark verdict still fences it
whole, and a dark marker is read first. A store that exists and does not read counts as status; one
that cannot be made keeps no lasting status, as sheep-gate's own residual above (a session that started
in the scope is still judged closed by its transcript slug). Codex and
Antigravity have no status road: their sessions in such a scope send nothing, as before (their
transcripts are rollouts and chats, not shadowed here). `sheep forget-private` keeps a closed
session whose outbox holds status alone (status_only) and forgets one holding more; `sheep audit`
counts a status scope's board session apart from its hits. Probed against sessionpipe 0.5.0; the
newer adapter the brief read (0.17.0) takes the title from the same rows and text only from the
keys cut here. Residuals: sessionpipe's own backfill verb reads real transcripts unjudged (never run
here); the cleaner fix is a per-folder tier cap in sessionpipe (an upstream ask).

Close (sheep-row-name-and-close, 2026-12-23): a fenced session's row stood as running until the board gave
it up. The event that makes the lasting marker now also ends the row, once: the call that made the marker
sends one event, and no later or concurrent one does. What leaves a fenced session is that end alone:
- SessionEnd for Claude Code and Codex, Stop for Antigravity (it has no session end; the board reads the
  turn as over), holding the session id, the event name and one folder. That is the folder of the
  session's last SENT event (one beside its own turn changes nothing: _moves), never the fencing event's. It
  is judged again at the fence and, by a policy read afresh, after the wait below; so are the fencing event's
  transcript folder and $CLAUDE_PROJECT_DIR, since the worker fills in what it learnt of the start folder. One
  closed since names nothing: no end goes. The hook
  also runs in that folder (`/` where it is gone), since sessionpipe notes the one it stands in. No prompt,
  message, tool input or output, and no desktop link of the end's own;
- no `transcript_path`: sessionpipe reads turn text only from the path an event names, so an end without
  one replays nothing, whatever `transcript_line` its facts hold. Proved against the real 0.5.0 and 0.22.0
  workers, with the control that the same end WITH its path does replay (docs/sheep-row-2026-12-23/).
  The worker adds what it already learnt from open events: title, model, the session's link and account id, and
  the repo and branch its transcript named. It would also ask git for the folder's repo and branch at that
  moment, and a branch made since the fence may be named for the private turn, so the end's git finds no
  repository (GIT_DIR);
- the end never reaches sessionpipe's control daemon (SESSIONPIPE_SOCKET names no file): to it a SessionEnd
  is a turn that is over, and it would at once fork the fenced session to answer a waiting phone message.
An end is a hook event, so it starts a sessionpipe worker, and a worker also runs what others left in the
queue: a Stop a slow sink kept waiting would be read to the transcript's end, private turn included. 0.5.0
takes such a job off the queue while it runs and may put it back, so no look at the queue proves it empty.
So the end's worker gets a state folder of its own (_private_view): links to all of sessionpipe's but the
queue. It runs no job but the end, and an end it queues again, on a lock held past its wait, lies where no
other worker reads it, so the daemon does not hear of that one either.
An event of the session's own that lands after the end would open the row again. So the end waits, in a
detached child, until SETTLE_S after the session last sent something (a worker of 0.5.0 or 0.22.0 lives
15 s). Then the session's own jobs still in the queue are dropped, at the cost of an open turn's undelivered
text, and one a worker is seen to hold (0.22.0 shows it) is waited for, QUIET_S at most.
A session that had sent nothing sends no end: note_sent keeps, beside the markers (`sheep-sent`), the id
and the folder of each session that sent an event; a sent SessionEnd or the end removes it. A drop with no
lasting marker (an unread policy; a prefix match, bar an open Claude Code session's: "Own") ends nothing. Residuals, each leaving the row to the
board's own timeout: a hook or its child killed between marker and end; an unwritable store; a session last
heard before this change; a session lock 0.5.0 leaves for 5 min when it cuts a worker off; a job 0.5.0 has
off the queue at that moment, run after the end; a Codex session with a null transcript, which 0.22.0 gives
no row (so none is ended) and 0.5.0 does. Two hooks at once on a session's first event may send an end for a
row that never opened. A Stop queued before the fence can still be run by another session's worker, before
the end or after it, as above: the end neither opens that road nor closes it.

Name (the same step): a board row's title is the first ask in the transcript, which a vendor CLI has not
written at its first event, so a launched session was named only at its turn's end. A fresh turn of wharf-runs'
run-vendor or vendorreview sets, beside PLAN_HARNESS (`codex`, `agy`), PLAN_SESSION_NAME, the `<verb>-<topic>`
its prompt leads with, and PLAN_SESSION_LAUNCH, an id of that one start (`harness run` sets neither: its rows
are named as before). The first sent event that reads a title then names a shadow transcript in keel's state
folder (`sheep-named/<launch>.jsonl`) instead of the real one: the name as the first ask and, for Codex, the
session's own folder and model rows; the branch sessionpipe reads from that folder. Codex's first prompt goes
with the shadow too: its transcript then holds an AGENTS.md row and not yet the ask, and 0.5.0 takes that row for
the title. Every later event goes byte for byte as it came, so what an open session sends is unchanged; on 0.5.0
a Codex row therefore turns to that AGENTS.md line at its turn's end (0.22.0 skips the row). A launch
names one session: a child conversation or a CLI typed in the session's shell inherits both variables, finds
the shadow made (empty where the launched session was fenced at its first event), and goes as it came. A
session started by hand has neither; a name that is not one `<verb>-<topic>` word, or another harness's
marker, is ignored. sessionpipe 0.22.0 may show the name line as those events' progress text.

A council arm sends nothing either (wharf's bin/council): an event whose hook runs with
REGATTA_COUNCIL_ARM set, or whose folder lies under a council run dir (its `.council-run` marker): the
arm's copy may hold a guarded home's text under /private/tmp, where no path rule here sees it (the
council's landing review, 2026-10-28; latent while sessionpipe enables claude-code alone, whose council
arm runs with every hook off).

Fails closed: stdin that is not a JSON object sends nothing, nor does any event while the
confidential scopes cannot be read, or the overlay's `regatta/guarded` cannot. Exit code always 0.
Codex activity (sessionpipe 0.5.0): a `codex exec` build is one turn, so a receiver that
counts a session's activity from its last turn.started reads it as idle while its tools run
(the brief's 38-minute case; spacesheep is a tier-2 sink, bin/sheep's SINK, so its tool events
were delivered: what the receiver makes of them is not read). Before a tool runs, send a
prompt-free UserPromptSubmit too: the adapter accepts it and emits tier-0 turn.started under the
event's own session and turn_id. At most one a minute per session (a stamp in keel's state
folder, like hook.js's beats), only with a turn_id (none would read as a new prompt), and never
on PostToolUse (its job can lose the session lock to Stop's and land a turn.started after
turn.ended). A workaround whose effect on the receiver is unverified; upstream needs a native
session.heartbeat (docs/sheep-codex-activity-upstream-2026-11-04.md). The original tool event
stays intact. No extra event is made until every privacy check has passed.
PermissionRequest is dropped for PLAN_HARNESS=codex: wharf-runs sets that marker on the Codex
runs it starts, its exec runs (codex.child_env; _argv always uses --approve-for-me, resume and
fork too) and the Orca terminal worker (orca.py's _codex_terminal, `codex --approve-for-me`).
This is telemetry only, never an approval answer (sessionpipe answers no Codex permission).
Unattended alone says nothing about who approves; every other harness and a hand-started
Codex keep theirs.
Tests: modules/keel/tests/sheep_gate.sh; the overlay's hooks/test_hooks.sh, "sheep".
"""
import functools
import fnmatch
import hashlib
import inspect
import json
import os
import stat
import re
import signal
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path


def policy_home_valid():
    return "SHEEP_POLICY_HOME" not in os.environ or os.path.isabs(os.environ["SHEEP_POLICY_HOME"])


def policy_home():
    """The builder's original policy home, independent of its disposable login HOME."""
    value = os.environ.get("SHEEP_POLICY_HOME")
    return Path(value) if value and os.path.isabs(value) else Path.home()


def _expanduser(path):
    value = str(path)
    if value == "~" or value.startswith("~/"):
        return str(policy_home()) + value[1:]
    return os.path.expanduser(value)



def _config_lines(name):
    """`<config>/<name>`'s non-blank lines as the core's config_read reads them, without the core;
    None when the file is absent or does not read."""
    cfg = Path(_expanduser(os.environ.get("REGATTA_CONFIG") or policy_home() / ".config" / "regatta"))
    try:
        text = (cfg / name).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return None
    return [l.strip() for l in text.splitlines() if l.strip()]


def _overlay():
    cfg = Path(_expanduser(os.environ.get("REGATTA_CONFIG") or policy_home() / ".config" / "regatta"))
    return (cfg / "regatta" / "overlay").exists()   # the overlay's marker (B14a; the only one since B14b)


# The repos whose sessions, rows and pages never leave the Mac — the one list (module docstring):
# the core's `regatta/guarded` (bin/jev's list) and the transcript archive. Compared case-folded, as
# a path part (private_part): APFS is case-insensitive. Where the overlay is installed and that key
# does not read, PRIVATE_UNREAD, and main() drops every event, as for an unreadable registry.
_GUARDED = _config_lines("regatta/guarded")
PRIVATE_REPOS = tuple(_GUARDED or ()) + ("transcripts",)
_GUARDED_FILE = (Path(_expanduser(os.environ.get("REGATTA_CONFIG") or policy_home() / ".config" / "regatta"))
                 / "regatta" / "guarded")
PRIVATE_UNREAD = _GUARDED is None and (_overlay() or os.path.lexists(_GUARDED_FILE))
# The vaults whose `_secrets` never leaves: `lighthouse/vaults` (the vault folders, by name); without
# that key, a `_secrets` folder in any path — a wider net, never a narrower.
_VAULTS = _config_lines("lighthouse/vaults")
SECRETS_SEGMENTS = tuple("/%s/_secrets" % v for v in _VAULTS) if _VAULTS else ("/_secrets",)
# An auto-memory path: every project's memory folder links into the vault/memory/<project>.
# Ended by anything but a longer name (`memory-old`, `memory.md`): a `cd` there, a quote, a sentence's end too.
MEMORY_END = r"(?![\w-]|\.\w)"
MEMORY = re.compile(r"/\.claude[^/\"]*/projects/[^/\"]+/memory" + MEMORY_END, re.I)
# The same where a hit darkens the session for good (every road but an open Claude Code session's): no wider than it was.
MEMORY_DARK = re.compile(r"/\.claude[^/\"]*/projects/[^/\"]+/memory(?:/|\")", re.I)


def _fold(p):
    return str(p).casefold()


def _registry_file():
    """Whether a registry file is there, without the core: the core's repos_json() order."""
    v = os.environ.get("CLAUDE_REPOS_JSON")
    cfg = Path(_expanduser(os.environ.get("REGATTA_CONFIG") or policy_home() / ".config" / "regatta"))
    p = Path(v) if v else cfg / "wharf" / "repos.json"
    return p.exists() or p.is_symlink()   # a dangling link is a registry gone, not none (the core's rule)


@functools.lru_cache(maxsize=None)
def _confidential_policy(sessions=False):
    """(roots, entries, guarded) — closed confidential scopes and the registry's own `guarded` names — from one core snapshot (find_core.py
    order); empty tuples with no registry file; None when one is there and cannot be read — no core, a
    core that does not import, a file that does not parse — so the gate fails closed (the /finish
    review of S1, 2026-10-22: a torn read was the open door). SESSIONS is the core's level: False (pages
    and board readers, every closed scope fenced), True (publish=all scopes open), DARK (status scopes open
    too, the full-drop verdict). Never raises."""
    try:
        lib = str(Path(__file__).resolve().parent.parent / "lib")
        if lib not in sys.path:
            sys.path.insert(0, lib)
        import find_core
        hooks = next((str(c) for c in find_core.candidates() if (c / "common.py").is_file()), None)
        if not hooks:
            return None if _registry_file() else ((), (), ())
        if hooks not in sys.path:
            sys.path.insert(0, hooks)
        import common
        if not hasattr(common, "confidential_roots"):   # a core from before the flag: as before it
            return (), (), ()
        if not hasattr(common, "read_registry"):
            # A core from before read_registry (2026-10-22 to -24) keeps main's road: every closed scope
            # fenced, an unreadable registry unread (the build review of the fix round, 2026-11-17).
            if getattr(common, "registry_unreadable", lambda: False)():
                return None
        read = getattr(common, "read_registry", None) or (lambda: (None, False))
        reg, torn = read()
        if torn:
            return None
        g = (reg or {}).get("guarded")
        if g is not None and not (isinstance(g, list) and all(isinstance(x, str) for x in g)):
            if sessions:
                return None   # scope_sheep refuses such a list: an unread guarded list, the sessions road fails closed
            g = None   # the default road keeps main's fence: its closed scopes stay named (round 2 of the landing review)
        guarded = tuple(x.strip() for x in g or () if x.strip())
        reader = common.confidential_roots
        try:
            inspect.signature(reader).bind(reg=reg or {}, sessions=sessions)
        except TypeError:
            # Independently installed older cores keep every confidential scope fenced.
            roots = tuple(reader())
            after, torn = read()
            if torn or after != reg:
                return None   # the legacy reader cannot consume our snapshot: a moved policy is unknown
            entries = ()
        else:
            entries_reader = getattr(common, "confidential_entries", None)
            # A core without entry matching cannot vouch for unregistered children of an all repo.
            roots = tuple(reader(reg=reg or {}, sessions=sessions if entries_reader is not None else False))
            entries = tuple(common.PROJECTS / e for e in entries_reader(reg=reg or {}, sessions=sessions)) \
                if entries_reader else ()
        if policy_home() != Path.home():
            # The core's default PROJECTS was loaded under the scratch HOME too.
            configured = common.config_line("regatta/projects")
            value = _expanduser(configured) if configured else ""
            projects = Path(value) if os.path.isabs(value) else policy_home() / "projects"
            def rebase(root):
                try:
                    root = projects / root.relative_to(common.PROJECTS)
                except ValueError:   # an absolute registry key outside PROJECTS stays absolute
                    pass
                return root
            roots, entries = tuple(map(rebase, roots)), tuple(map(rebase, entries))
        return roots, entries, guarded
    except Exception:
        return None if _registry_file() else ((), (), ())


def confidential_roots(sessions=False):
    """The roots from the same cached policy snapshot used to match unregistered entries."""
    policy = _confidential_policy(sessions)
    return None if policy is None else policy[0]


confidential_roots.cache_clear = _confidential_policy.cache_clear


def _prose_glob(shape):
    """fnmatch.translate for a glob looked for in prose: a wildcard ends with the word it is in, or `*ink` would
    run from any path to the next "think", and within 1024 characters: a list with no space in it is one word."""
    word, out, run = r"[^\s\"'`\\]", "", ""
    # From the end, RUN holding what stands between this place and the next star. A star before another goes to
    # the first place that RUN fits, if any: every other place only costs time.
    for i, part in reversed(list(enumerate(re.split(r"(\*+|\?|\[!?\]?[^\]]*\])", shape)))):
        if i % 2 and part[:1] == "*":
            star = "(?=%s{0,1024}%s)(?:(?!%s)%s){0,1024}" % (word, run, run, word) if "{0,1024}" in out else word + "{0,1024}"
            out, run = star + run + out, ""
        elif i % 2:
            run = (word if part == "?" else "(?=%s)" % word + re.sub(r"\\[Zz]$", "", fnmatch.translate(part))) + run
        else:
            run = re.escape(part) + run
    return run + out


def _entry_rules(sessions, slugged, end=None, prose=False):
    """(entry, regex, whether it reads case-folded text, the pattern as written) for each spelling of each closed
    entry, without expanding globs over registered keys or the filesystem. END: what may not follow a name found
    in a text; none for a whole path. PROSE: `_prose_glob`."""
    policy = _confidential_policy(sessions)
    if policy is None:
        return   # main and other sending readers hold on unread policy before matching
    home = policy_home()
    for entry in policy[1]:
        patterns = {str(entry), str(_real(entry))}
        if home in entry.parents:
            patterns.add("~/" + str(entry.relative_to(home)))
        for raw in patterns:
            literal = slug(raw) if slugged else raw
            pattern = _slug_glob(raw) if slugged else raw
            # Match original semantics first: folding a class such as [ß] changes its width.
            variants = [(pattern, literal, False, raw), (_fold(pattern), _fold(literal), True, _fold(raw))]
            for shape, exact, folded, written in variants:
                # fnmatch anchors at the end; these readers also fence a matching repo's descendants.
                rx = _prose_glob(shape) if prose else re.sub(r"\\[Zz]$", "", fnmatch.translate(shape))
                rx = "(?:" + rx + "|" + re.escape(exact) + ")"   # entry_takes also accepts exact spelling
                yield entry, re.compile(rx + (end or (r"(?:-|$)" if slugged else r"(?:/|$)"))), folded, written


def _scope_reason(value, sessions=False, *, slugged=False):
    """Why a path, or a transcript folder's slug, is a closed entry's, is under one, or holds one."""
    original = str(value)
    for entry, rx, folded, raw in _entry_rules(sessions, slugged):
        candidate = _fold(original) if folded else original
        if rx.match(candidate):
            return f"the event matches a closed scope entry {entry}"
        # The entry's holders, walked at its real '/' boundaries and slugged after: a slug
        # turns a name's own hyphens into '-' too, and `acme` holds no `acme-billing`.
        held = candidate.rstrip("-" if slugged else "/")
        prefix = raw.rsplit("/", 1)[0]
        while prefix:
            p = _slug_glob(prefix) if slugged else prefix
            if held == p or fnmatch.fnmatchcase(held, p):
                return f"{value} holds a closed scope entry {entry}"
            if "/" not in prefix:
                break
            prefix = prefix.rsplit("/", 1)[0]
    return None


def _slug_glob(pattern):
    """A path glob in slug form. Slugs lose punctuation; a character class widens to one character."""
    pattern = re.sub(r"\[[!]?\]?[^]]*\]", "?", pattern)
    return "".join(c if c in "*?" else slug(c) for c in pattern)


def _roots(sessions=False):
    home = policy_home()
    projects = home / "projects"
    policy = _confidential_policy(sessions)
    named = PRIVATE_REPOS + (policy[2] if policy else ())
    return home, [projects / r for r in named] + list(policy[0] if policy else ()), projects



def entry_takes_path(entries, where):
    """Whether WHERE lies inside one of ENTRIES (closed confidential entries, absolute, globs kept), judged
    part by part over WHERE's leading parts: a glob's `*` stays inside one path part. The core's entry_takes
    and the gate's matcher let `*` cross `/` (the safe side for a key or a session's path), but over a doc's
    path an entry `*ink` took an open repo's `docs/ink/` and a worktree named `fix-ink` (build review round 1).
    So an unlisted folder nested under another (`films/blink` for `*ink`) is not matched here, as on main; nor
    is a glob-matched folder reached through a link, as callers pass a resolved path: S2's (round 2). Both
    spellings of WHERE and of each entry, case-folded, as the gate compares.
    Here, so keel's deploy and `sheep audit --pages` share the one rule."""
    spelt = {Path(os.path.abspath(str(where))).parts, Path(os.path.realpath(str(where))).parts}
    for entry in entries:
        for want in {Path(str(entry)).parts, Path(os.path.realpath(str(entry))).parts}:
            for got in spelt:
                if len(got) >= len(want) and all(g.casefold() == w.casefold() or fnmatch.fnmatchcase(g.casefold(), w.casefold())
                                                 for g, w in zip(got, want)):
                    return True
    return False


def private_part(path, sessions=False):
    """The PRIVATE_REPOS name `path` runs through as a path part, case-folded, else None. A bare
    repo name is a one-part path, so `private_part("archive")` is "archive" too (with archive guarded). A confidential
    scope's repo counts by its folder name as well, so keel's never_mirrored and helm's guarded(),
    which ask here, keep it in too (the /finish review of S1, 2026-10-22). An unreadable registry
    adds no name here — this also feeds forget-private; the gate's main() drops every event then."""
    if not path or not isinstance(path, (str, Path)):
        return None
    names = {r.name.casefold(): r.name for r in confidential_roots(sessions) or ()}
    policy = _confidential_policy(sessions)
    # the registry's `guarded` list too (guarded_raw's union): under `all` it is the only fence left
    names.update({r.casefold(): r for r in PRIVATE_REPOS + (policy[2] if policy else ())})
    for part in Path(_expanduser(path)).parts:
        if part.casefold() in names:
            return names[part.casefold()]
    return None


def slug(path):
    """Claude Code's folder name under ~/.claude/projects for a start directory."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def _real(p):
    try:
        return Path(os.path.realpath(_expanduser(p)))
    except Exception:
        return Path(str(p))


def _path_reason(p, sessions=False):
    if not p or not isinstance(p, str):
        return None
    home, subtree, projects = _roots(sessions)
    for cand in {Path(os.path.abspath(_expanduser(p))), _real(p)}:
        c = _fold(cand)
        why = _scope_reason(str(cand), sessions)
        if why:
            return why
        if any(_fold(seg) + "/" in c + "/" for seg in SECRETS_SEGMENTS):
            return f"{cand} is in Drive's _secrets"
        for r in subtree:
            for root in {r, _real(r)}:
                ro = _fold(root)
                if c == ro or c.startswith(ro.rstrip("/") + "/"):
                    return f"{cand} is under {root}"
                if ro.startswith(c.rstrip("/") + "/"):   # ~/projects/films holds films/<a confidential repo>
                    return f"{cand} holds {root}"
        for broad in {home, _real(home), projects, _real(projects)}:
            b = _fold(broad)
            if c == b or b.startswith(c.rstrip("/") + "/"):
                return f"{cand} reaches {broad}, and with it every repo"
        name = private_part(cand, sessions)
        if name:
            return f"{cand} runs through a folder named {name}"
    return None


def _slug_reason(folder, sessions=False):
    if not folder:
        return None
    f = folder.casefold()
    why = _scope_reason(folder, sessions, slugged=True)
    if why:
        return why
    home, subtree, projects = _roots(sessions)
    if any(_fold(slug(seg)) in f for seg in SECRETS_SEGMENTS):
        return f"transcript folder {folder} is Drive's _secrets"
    for root in subtree:
        s = _fold(slug(root))
        if f == s or f.startswith(s + "-"):
            return f"transcript folder {folder} is {root}"
    h = _fold(slug(projects))
    if f == h or h.startswith(f + "-") or f in ("-", ""):
        return f"transcript folder {folder} reaches {projects}"
    return None


def _strings(value):
    """Every string in a decoded JSON value, its keys included."""
    pending, strings = [value], []
    while pending:
        part = pending.pop()
        if isinstance(part, str):
            strings.append(part)
        elif isinstance(part, dict):
            pending.extend(part.keys())
            pending.extend(part.values())
        elif isinstance(part, list):
            pending.extend(part)
    return strings


def _text_rules(sessions, prose=False):
    """What `_text_reason` looks for, compiled once for a caller with many texts: (regex, whether it reads
    case-folded text, why) for the closed entries, and (regex, why) for the rest, which reads folded text.
    PROSE, a turn's own words: a full stop after a name ends the sentence, and is part of a longer name only
    where a word character or a brace list (`know.{md,txt}`) follows it. So does an underscore: Markdown's
    emphasis closes with one."""
    end, slug_end = (r"(?!_*(?:[^\W_]|-|\._*[^\W_]|\.\{))", r"(?!_*(?:[^\W_]|\._*[^\W_]|\.\{))") if prose else (r"(?![\w.-])", r"(?![\w.])")
    entries = [(rx, folded, f"the event matches a closed scope entry {entry}") for slugged in (False, True)
               for entry, rx, folded, _ in _entry_rules(sessions, slugged, slug_end if slugged else end, prose)]
    home, subtree, _ = _roots(sessions)
    names = []
    for r in subtree:
        names += [(re.escape(_fold(root)) + end, f"the event names {root}") for root in {r, _real(r)}]
        if home in r.parents:
            names.append((re.escape("~/" + _fold(r.relative_to(home))) + end, f"the event names {r}"))
    for r in confidential_roots(sessions) or ():   # its transcripts and memory, under any login dir's projects/
        # In prose a letter or digit after the slug makes it a sibling's (`knowledge-base`); a slug holds no others.
        names.append((re.escape(_fold(slug(r))) + ("(?![a-z0-9])" if prose else ""),
                      f"the event names {r}'s transcript folder"))
    names += [(re.escape(_fold(seg)), "the event names Drive's _secrets") for seg in SECRETS_SEGMENTS]
    return entries, [(re.compile(rx), why) for rx, why in names]


def _text_reason(raw, sessions=False, rules=None, memory=MEMORY):
    """A private path or an auto-memory file (MEMORY's pattern) named anywhere in the event's raw text. RULES:
    _text_rules(SESSIONS), from a caller that judges many texts."""
    text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
    # Match actual JSON strings, including paths whose characters the harness escaped.
    scope_text = text
    try:
        scope_text = "\n".join(_strings(json.loads(text)))
    except (ValueError, RecursionError):
        pass
    entries, names = rules or _text_rules(sessions)
    low = _fold(scope_text)
    for rx, folded, why in entries:
        if rx.search(low if folded else scope_text):
            return why
    low = _fold(text)
    for rx, why in names:
        if rx.search(low):
            return why
    if memory.search(text):
        return "the event names an auto-memory file (it lives in the vault)"
    return None


def _text_prefix(raw, sessions=False):
    """A private root named only as the start of a longer name (`know.`, `know-wt/…`, a Codex cwd
    `know-topic`): main's plain substring rule, kept so no denial main had is lost. Such an event is
    dropped, as on main, but leaves no lasting marker: `knowledge-base` matches it too, and a session
    that only names a sibling must not go dark for good. A Claude Code session started in the
    sibling is still fenced by its transcript slug's substring (`_text_reason`), as main dropped it."""
    low = (raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)).casefold()
    home, subtree, _ = _roots(sessions)
    for r in subtree:
        for root in {r, _real(r)}:
            if _fold(root) in low:
                return f"the event names a path starting {root}"
        if home in r.parents and ("~/" + _fold(r.relative_to(home))) in low:
            return f"the event names a path starting {r}"
    return None


# sessionpipe's worker (0.22.1's worker.js) can read and send the transcript's text at every Claude Code event but this
# one: a turn's end; a prompt, a compaction or a session start, for a turn no Stop sent; a prompt or a finished tool,
# for the open turn so far (turn.progress); and any other, for a minute after a Stop whose last words were not yet there.
NO_TURN_EVENT = "PreToolUse"
TURN_BYTES = 32 << 20
TURN_SECONDS = 2
# worker.js's isInjected: an opening tag first and a closing one last (one `>` may end both), a comment, a slash
# command's own row. In JavaScript's reading, as its trim(): Python's \s takes a few control characters more, and
# its [a-z] the long s.
JS_SPACE = "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
INJECTED = re.compile(r"(?is:(?=<[a-z_-]+(?:[%s][^>]*)?>).*</[a-z_-]+>[%s]*\Z)|<!--[%s]|<command-" % ((JS_SPACE,) * 3), re.A)
# Words sessionpipe itself delivered by answering a Stop (its control frames), the one hook feedback it sends on.
DELIVERED = re.compile(r"(?s:[A-Za-z]+ hook feedback:\n.*?)(?m:^[%s]*(?:Message via \S+ \(sessionpipe control|\(Sent via \S+ with "
                       r"sessionpipe control|\(Asked by .+ with sessionpipe ask|Answer from \S+ \(sessionpipe handoff))" % JS_SPACE.replace("\n", ""))
# What hides a name from a search of the raw line, lowered as ASCII: a character JSON wrote as an escape, and one
# that case-folds to plain letters (the Kelvin sign, the long s, sharp s, the ligatures; the last two by their block).
# One that folds to a letter and a combining mark (U+0130) names no folder of theirs, and is not looked for.
ESCAPED = re.compile(rb"\\(?:/|u(?:00[2-7]|212a|017f|00df|fb0|1e9))")
FOLDS = [b"\xe2\x84\xaa", b"\xc5\xbf", b"\xc3\x9f", b"\xef\xac", b"\xe1\xba"]


class TurnSlow(BaseException):
    """The turn was not judged within TURN_SECONDS. No Exception: _real and the policy readers catch those."""


def _names(levels):
    """What a text `_text_reason` hits at one of LEVELS must hold, lower case, as bytes: the plain ASCII start of
    each root, slug and glob entry, and of the `_secrets` and memory patterns. None when one has no such start."""
    starts = [*SECRETS_SEGMENTS, "/memory"]
    for level in levels:
        home, subtree, _ = _roots(level)
        entries = _confidential_policy(level)[1]
        for path, meta in [(p, r"[*?\[].*") for p in entries] + [(p, r"\Z") for p in subtree]:
            forms = [str(path), str(_real(path))]
            if home in path.parents:
                forms.append("/" + str(path.relative_to(home)))   # in the ~ form and in the whole path
            forms = [re.sub(meta, "", form, flags=re.S) for form in forms]
            starts += forms + [slug(form) for form in forms]
    plain = {re.match(r"[ !#-\[\]-~]*", start)[0].lower() for start in starts}
    if "" in plain:
        return None
    return [n.encode() for n in plain if not any(o != n and o in n for o in plain)]


def _rows(raw, names):
    """The lines of RAW that may hold one of NAMES, or hold what could hide one (ESCAPED, FOLDS); all for None."""
    if names is None:
        return raw.split(b"\n")
    low, starts = raw.lower(), set()

    def next_escape(at):
        m = ESCAPED.search(low, at)
        return m.start() if m else -1

    def next_of(rx, at):
        m = rx.search(low, at)
        return m.start() if m else -1

    # The names that share a first folder (every repo's, `/projects/` or its slug) are one search: on a long
    # transcript a search each costs more than TURN_SECONDS past about 100 repos.
    shared = {}
    for n in names:
        start = re.match(rb"[/-][^/-]+[/-]", n)
        shared.setdefault(start[0] if start else n, []).append(n)
    finds = [functools.partial(low.find, group[0]) if len(group) == 1 else
             functools.partial(next_of, re.compile(b"|".join(map(re.escape, sorted(group))))) for group in shared.values()]
    for find in [*finds, *[functools.partial(low.find, n) for n in FOLDS], next_escape]:
        at = find(0)
        while at >= 0:
            starts.add(low.rfind(b"\n", 0, at) + 1)
            end = low.find(b"\n", at)
            at = find(end) if end >= 0 else -1
    return [raw[s:end if end >= 0 else None] for s in sorted(starts) for end in (raw.find(b"\n", s),)]


def _words(content):
    """A message's text, its blocks joined as worker.js's textParts joins them."""
    if isinstance(content, str):
        return content
    return "\n".join(b["text"] for b in content if isinstance(b, dict) and b.get("type") == "text"
                     and isinstance(b.get("text"), str)) if isinstance(content, list) else ""


def _spoken(row):
    """The words sessionpipe sends of one transcript row, or "": as worker.js's readClaude picks them. A message
    from a channel or another session is judged whole, its envelope included, where readClaude strips that."""
    if not isinstance(row, dict) or row.get("isSidechain"):
        return ""
    message, kind = row.get("message"), row.get("type")
    if kind == "user" and (row.get("isCompactSummary") or row.get("repeatsCompactSummary")):
        return ""
    content = message.get("content") if isinstance(message, dict) else None
    if kind == "assistant":
        return _words(content) if isinstance(content, list) else ""
    if kind == "attachment":
        row = row.get("attachment")
        if not isinstance(row, dict) or row.get("type") != "queued_command" or row.get("commandMode") not in (None, "prompt"):
            return ""
        content = row.get("prompt")
    elif kind != "user":
        return ""
    origin = row.get("origin") if isinstance(row.get("origin"), dict) else {}
    source, words = origin.get("kind"), _words(content).strip(JS_SPACE)
    if source == "peer":
        if origin.get("handback") is True or isinstance(origin.get("senderTaskId"), str):
            return ""   # a subagent's own report
        return words + "\n" + _words(origin.get("body"))
    if kind == "user" and source == "channel":
        return words
    if source not in (None, "", "human"):
        return ""
    if kind == "user" and row.get("isMeta"):
        return words if not source and DELIVERED.match(words) else ""
    return "" if INJECTED.match(words) else words


def _own_words(hook, event):
    """The words of EVENT itself that the worker sends, as a list: it takes no other key, and neither key elsewhere."""
    if hook == "UserPromptSubmit":
        return [_spoken(dict(type="user", message=dict(content=event.get("prompt"))))]
    said = event.get("last_assistant_message") if hook == "Stop" else None
    return [said] if isinstance(said, str) else []


def turn_reasons(path, said=(), own=None, memory=MEMORY):
    """[why the turn's own text is dark, why it is closed], each None when it is not (module docstring). SAID: the
    words the event itself holds, judged also where the transcript does not read. OWN: _own_memory's, for a session
    whose own memory folder is no hit in its words. MEMORY: _text_reason's. Raises TurnSlow past TURN_SECONDS."""
    def slow(*_):
        raise TurnSlow

    def judge(text):
        text = _less_own(text, own)
        for i, level in enumerate(levels):
            why[i] = why[i] or _text_reason(text, level, rules[i], memory)
        return why[0]

    levels, why = (DARK, True), [None, None]
    before = signal.signal(signal.SIGALRM, slow)
    try:
        signal.setitimer(signal.ITIMER_REAL, TURN_SECONDS)
        names, rules = _names(levels), [_text_rules(level, prose=True) for level in levels]
        if any(judge(json.dumps([words], ensure_ascii=False)) for words in said):
            return why
        try:
            with open(path, "rb") as fh:
                size = os.fstat(fh.fileno()).st_size
                fh.seek(max(0, size - TURN_BYTES))
                if fh.tell():
                    fh.readline()   # the line the limit cut
                raw = fh.read()
        except (OSError, ValueError):
            return why
        for line in _rows(raw, names):
            text, whole = line.decode("utf-8", "replace"), False
            try:
                words = _spoken(json.loads(text, parse_int=float))   # int() refuses a number past 4300 digits
            except ValueError:
                continue
            except RecursionError:
                # Nested past Python's reader, not past sessionpipe's: judged whole, a tool's part included.
                whole, words = True, re.sub(r"\\(?:u([0-9a-fA-F]{4})|/)", lambda m: chr(int(m[1], 16)) if m[1] else "/", text)
            low = words.casefold().encode("utf-8", "replace")
            if not words or names is not None and not any(n in low for n in names):
                continue   # the name was elsewhere in the row (its cwd, a tool's result)
            # As an event holds it: quoted, its line ends escaped. A row judged whole is so already.
            if judge(words if whole else json.dumps([words], ensure_ascii=False)):
                break
        return why
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


def _filed_under(transcript):
    """The project folder a transcript is filed under: the path part after its nearest `projects`, since a Remote Control
    session's lies deeper (`<slug>/<id>/remote-control/<id>.jsonl`); the file's own folder where there is none."""
    folders = Path(str(transcript)).parts[:-1]
    return next((slug for above, slug in reversed(list(zip(folders, folders[1:]))) if above == "projects"),
                Path(str(transcript)).parent.name)


def private_reason(cwd=None, transcript_path=None, project_dir=None, *, sessions=False):
    """Why these paths must not leave the machine, or None. SESSIONS honors publish=all."""
    for p in (cwd, project_dir):
        why = _path_reason(p, sessions)
        if why:
            return why
    if transcript_path:
        return _slug_reason(_filed_under(transcript_path), sessions) \
            or _slug_reason(Path(str(transcript_path)).parent.name, sessions)
    return None


SUBAGENT_TOOLS = ("Agent", "Task")   # Claude Code's subagent tool, by its name and its older one
# A `..` that is a whole path part. The memory folder is a link into the vault, so one after it may lead anywhere.
CLIMB = re.compile(r"(?:^|[\s/'\"`=:;|&(){},<>\\])\.\.(?:$|[\s/'\"`;|&(){},<>\\])")
CLIMB_ON = r"[^\n]{0,4096}?/\.\.(?![\w.-])"   # one that may go on from the path before it: a path's length at most


def _clear(raw):
    """True when RAW names nothing private at either level, not even as the start of a longer name."""
    return not any(rule(raw, level) for level in (DARK, True) for rule in (_text_reason, _text_prefix))


def _main_checkout(start):
    """The main checkout START is in, itself or by a linked worktree, read from git's own files, or None. It must
    know the worktree too (`<gitdir>/gitdir` names its .git file back), so a `.git` file alone claims no repo."""
    for folder in (start, *start.parents):
        dot = folder / ".git"
        if not os.path.lexists(dot):
            continue
        if os.path.isdir(dot):   # never raises, as a link into a closed folder would; a session started below its top, or in a worktree that is gone
            return folder
        try:
            kind, _, named = dot.read_text(encoding="utf-8").partition(":")
            if kind != "gitdir":
                return None
            git = folder / named.strip()
            common = Path(os.path.realpath(git / (git / "commondir").read_text(encoding="utf-8").strip()))
            back = os.path.realpath(git / (git / "gitdir").read_text(encoding="utf-8").strip())
        except (OSError, ValueError):   # a submodule, a torn file
            return None
        return common.parent if common.name == ".git" and back == os.path.realpath(dot) else None
    return None


def _own_slugs(event):
    """The folder names Claude Code may file the session's own auto-memory under: its transcript folder's and its main
    checkout's, where that checkout is open too."""
    here = _filed_under(event.get("transcript_path") or "")
    if not here:
        return []
    cwd = event.get("cwd") if isinstance(event.get("cwd"), str) else os.getcwd()
    starts = [Path(p) for p in (os.environ.get("CLAUDE_PROJECT_DIR"), cwd) if p]
    start = next((f for p in starts for f in (p, *p.parents) if slug(f) == here), None)
    main = _main_checkout(start) if start else None
    if main and not any(_path_reason(str(main), level) for level in (DARK, True)):
        return [here, slug(main)]
    return [here]


def _own_memory(event):
    """What matches the session's own auto-memory folder in a text, or None where its transcript names no folder."""
    slugs = _own_slugs(event)
    return re.compile(r"(/\.claude[^/\"]*/projects/(?:%s)/)memory%s" % ("|".join(map(re.escape, slugs)), MEMORY_END)) if slugs else None


# The keys of a tool's input that hold prose or a file's text, where a `..` leads nowhere; any other may hold a path.
NO_PATHS = ("content", "old_string", "new_string", "edits", "new_source", "description")


def _less_own(text, own):
    """TEXT, an event or a list of words, without the session's OWN memory folder: only the word `memory` goes, so
    whatever else the match holds is still judged. TEXT as it is where a `..` may climb out of that folder: a `/..` after
    its path on the line; any in the same string of a tool's input, where a `cd` may come before it; and one in another
    key of that input (NO_PATHS aside) where a key, or the event's cwd, names the folder."""
    if own is None or not own.search(text):
        return text
    try:
        value = json.loads(text)
        call = value.get("tool_input") if isinstance(value, dict) else None
        said, given = _strings(value), _strings(call)
        paths = _strings([v for k, v in call.items() if k not in NO_PATHS]) if isinstance(call, dict) else []
        named = [*paths, *_strings(value.get("cwd"))] if paths else []
    except (ValueError, RecursionError):
        said, given, paths, named = [], [text], [], []
    climbs = any(own.search(s) and CLIMB.search(s) for s in given) \
        or any(CLIMB.search(s) for s in paths) and any(own.search(s) for s in named) \
        or any(re.search(own.pattern + CLIMB_ON, s) for s in said)
    return text if climbs else own.sub(r"\1_", text)


def own_text(hook, event, raw):
    """True when all that is private in a Claude Code event's text is the session's own (module docstring, "Own"): its
    auto-memory folder, or the brief it hands a subagent. The caller found something private in it."""
    if hook == "PreToolUse" and event.get("tool_name") in SUBAGENT_TOOLS:
        if _clear(json.dumps({k: v for k, v in event.items() if k != "tool_input"}, ensure_ascii=False)):
            return True
    return _clear(_less_own(raw.decode("utf-8", "replace"), _own_memory(event)))


def harness(argv):
    """The harness sessionpipe's command names: its second-last word (`<hook> <harness> <Event>`,
    or `node <hook.js> <harness> <Event>`); claude-code for a command too short to say."""
    return argv[-2] if len(argv) >= 3 else "claude-code"


def workspace_paths(value):
    """Antigravity's workspacePaths as absolute local paths, as sessionpipe's agWorkspaces reads
    them: a file:// URI decoded, a plain absolute path kept, a remote URI or a relative path left
    out (the raw-text scan still sees its words)."""
    out = []
    for p in value if isinstance(value, list) else []:
        if not isinstance(p, str) or not p:
            continue
        if p[:5].lower() == "file:":
            p = urllib.parse.unquote(urllib.parse.urlparse(p).path)
        elif re.match(r"^[a-z][a-z0-9+.-]*://", p, re.I):
            continue
        if os.path.isabs(p) and p not in out:
            out.append(p)
    return out


def places(name, event):
    """The folders the session runs in, per harness (module docstring)."""
    if name == "antigravity":
        return workspace_paths(event.get("workspacePaths")) or [os.getcwd()]
    return [event["cwd"] if isinstance(event.get("cwd"), str) else os.getcwd()]


COUNCIL_MARKER = ".council-run"   # only where no core is found: the core's common.COUNCIL_MARKER is the name


@functools.lru_cache(maxsize=None)
def council_marker():
    """The council's run-dir marker: the core's common.COUNCIL_MARKER (one home, the council's third landing
    review's finding 24), else COUNCIL_MARKER when this keel has no core beside it. keel.sh checks the two agree."""
    try:
        lib = str(Path(__file__).resolve().parent.parent / "lib")
        if lib not in sys.path:
            sys.path.insert(0, lib)
        import find_core
        hooks = next((str(c) for c in find_core.candidates() if (c / "common.py").is_file()), None)
        if hooks:
            if hooks not in sys.path:
                sys.path.insert(0, hooks)
            import common
            return getattr(common, "COUNCIL_MARKER", COUNCIL_MARKER)
    except Exception:  # cq: broad-silent a core that does not import: the name it has always had
        pass
    return COUNCIL_MARKER


def council_arm(folders):
    """True for an event of a council arm: the variable bin/council's arm_env sets, or a folder at or under
    a dir holding its marker (council_marker(); the module docstring) that is a run dir as council makes one:
    this account's, closed to others (0700), the marker its own too — as the core's fence.box_why judges it. A
    stray marker elsewhere (another account's, a world-writable scratch root) silences nothing (round 6)."""
    if os.environ.get("REGATTA_COUNCIL_ARM"):
        return True
    marker = council_marker()
    uid = os.getuid()
    for f in folders:
        d = os.path.realpath(f) if isinstance(f, str) and f else None
        while d:
            m = os.path.join(d, marker)
            try:
                st, sm = os.stat(d), os.lstat(m)
            except OSError:
                st = sm = None
            if st is not None and stat.S_ISREG(sm.st_mode) and st.st_uid == uid and sm.st_uid == uid \
                    and not st.st_mode & 0o077:
                return True
            up = os.path.dirname(d)
            d = None if up == d else up
    return False


def _state_root():
    xdg = os.environ.get("XDG_STATE_HOME", "")
    return Path(xdg) if os.path.isabs(xdg) else Path.home() / ".local" / "state"


def session_dropped(name, event, dropped):
    """Read a lasting denial, or record a verified privacy drop (the sheep-gate store)."""
    return _session_marker(name, event, dropped, "sheep-gate")


def session_status(name, event, status):
    """Read a lasting status verdict, or record one (the sheep-status store, beside sheep-gate's): a
    session that once ran in a status scope sends status only for good, as a dropped one sends
    nothing for good, so a later open Stop never reads the turns it spent there. True on a store
    that does not read: status is the safe side of full."""
    return _session_marker(name, event, status, "sheep-status")


def _session_id(name, event):
    """(key, id) of the event's session by the supported adapters' id precedence (sessionpipe 0.5.0
    fromHook), or (None, None)."""
    keys = {"antigravity": ("conversationId", "session_id", "sessionId"),
            "claude-code": ("session_id", "sessionId")}.get(name, ("session_id",))
    return next(((k, event[k]) for k in keys if event.get(k) is not None), (None, None))


def _session_key(name, sid):
    """The session's name in keel's stores: facts' safeId spelling, case folded, hashed."""
    # JS's non-Unicode regexp replaces each UTF-16 unit, then slice truncates to 160.
    safe = lambda s: re.sub(r"[^A-Za-z0-9_.-]", lambda m: "__" if ord(m[0]) > 0xffff else "_", s)[:160]
    # safeId is ASCII; fold its case before hashing, even on case-sensitive hosts,
    # so moving the store between platforms cannot separate these aliases.
    return hashlib.sha256((safe(name) + "/" + safe(sid).lower()).encode()).hexdigest()


MADE = "made"   # _session_marker's answer to the one call that made the marker: true, and told from a found one
UNREAD = "unread"   # its answer where the store does not read or cannot be made: true too, but no marker was found


def _session_marker(name, event, dropped, store):
    """Read a lasting marker, or record one (MADE for the call that made it; UNREAD), across sender instances.

    Match the supported adapters' id precedence and facts' safeId spelling, including case
    aliases on case-insensitive filesystems (_session_id, _session_key), so two ids sharing
    facts cannot bypass a marker. Do not use the cwd or transcript path: both can change
    during a session.
    """
    sid = _session_id(name, event)[1]
    if sid is None:
        return dropped   # no session for the adapter to send
    if not isinstance(sid, str):
        return True      # no supported hook needs a non-string id (and {} is truthy in JS)
    if not sid:
        return dropped   # empty string is falsy in JS too
    key = _session_key(name, sid)
    root = _state_root() / "regatta" / store
    try:
        if not dropped:
            # A read: a store that does not exist holds no marker, so this session is not fenced;
            # creating it here would let a store that cannot be made silence every session.
            try:
                st = root.lstat()
            except (FileNotFoundError, NotADirectoryError):
                return False   # no store, or one that a file in its path makes impossible
            if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
                return UNREAD   # something else sits where the store goes: fail closed
            if not os.access(root, os.X_OK):
                root.chmod(stat.S_IMODE(st.st_mode) | 0o700)   # the owner's own store: repair, create nothing
            if not os.access(root, os.X_OK):
                return UNREAD   # it exists and cannot be searched: it may hold this session's denial
            try:
                (root / key).lstat()   # any entry, even a broken link, is a denial
                return True
            except FileNotFoundError:
                return False
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        st = root.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
            return UNREAD
        if not os.access(root, os.W_OK | os.X_OK):
            root.chmod(stat.S_IMODE(st.st_mode) | 0o700)
            if not os.access(root, os.W_OK | os.X_OK):
                return UNREAD
        marker = root / key
        try:
            marker.lstat()   # any entry, even a broken link, is a denial
            return True
        except FileNotFoundError:
            pass
        try:
            marker.mkdir(mode=0o700)
        except FileExistsError:
            return True        # another event already marked this session
        return MADE
    except OSError:
        return UNREAD


def _write_whole(path, text):
    """TEXT at PATH, atomically, in a folder of this account's own; raises OSError."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".%d.tmp" % os.getpid())
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _sent_file(name, event):
    sid = _session_id(name, event)[1]
    if not isinstance(sid, str) or not sid:
        return None
    return _state_root() / "regatta" / "sheep-sent" / (_session_key(name, sid) + ".json")


def sent_record(name, event):
    """What the gate last sent for the event's session: {"key", "id": the id as that event spelt it, "cwd": its
    folder, "moved", "by", "prompt": when its own turn last moved on (_moves), the event that said so and its prompt's id}, or {} for a session that sent nothing (or whose
    record does not read: it then gets no end, never a wrong one). The file's mtime is when it last sent."""
    path = _sent_file(name, event)
    try:
        rec = json.loads(path.read_text(encoding="utf-8")) if path else {}
    except (OSError, ValueError, RecursionError):
        return {}
    return rec if isinstance(rec, dict) and all(isinstance(rec.get(k), str) for k in ("key", "id", "cwd")) else {}


# Claude Code's events beside the main thread's turn: none begins it, carries it on or ends it.
BESIDE = ("Notification", "SubagentStart", "SubagentStop", "PreCompact", "PostCompact")


def _moves(name, event):
    """Whether the event says the session's own turn moved on: not one BESIDE it, a compaction's SessionStart, nor any a
    subagent's call sent (it alone carries an `agent_id`)."""
    return name != "claude-code" or not (event.get("hook_event_name") in BESIDE or event.get("source") == "compact"
                                         or isinstance(event.get("agent_id"), str))


def note_sent(name, event):
    """Record that the event is about to go, before it goes: a fence recorded meanwhile then finds a session to end.
    The record's "moved" as this event leaves it, or None where none is kept: a write that fails costs the session its
    end and a put-back event its second go, nothing else."""
    path = _sent_file(name, event)
    if path is None or (name == "codex" and event.get("transcript_path", "") is None):
        return None   # Codex's null transcript is an unsaved session: 0.22.0 gives it no row to end (0.5.0 does)
    key, sid = _session_id(name, event)
    rec, moves = sent_record(name, event), _moves(name, event)
    now = {"key": key, "id": sid, "cwd": places(name, event)[0], "moved": time.time_ns() if moves else 0,
           "by": event.get("hook_event_name") if moves else None, "prompt": event.get("prompt_id") if moves else None}
    try:
        if rec and not moves:   # its time alone: a record written back could undo another hook's newer one
            os.utime(path)
            return rec.get("moved", 0)
        _write_whole(path, json.dumps(now))
    except (OSError, ValueError):
        return None
    return now["moved"]


def forget_sent(name, event):
    """Drop the session's record: its end went, so a fence after it has no row to close."""
    path = _sent_file(name, event)
    try:
        if path:
            path.unlink()
    except OSError:
        pass


# The event that ends a session's row: Antigravity's adapter knows no session end, so its turn's end stands for it.
END_EVENTS = {"claude-code": "SessionEnd", "codex": "SessionEnd", "antigravity": "Stop"}


def end_event(name, event, rec):
    """(hook event, payload) of a fenced session's one end, or None. Built from REC, its sent record, never from EVENT,
    which is private: the id as the row knows it (a case alias shares the record), and the last folder an open event
    ran in, judged again, with the folders EVENT says the session started in. No transcript_path: the worker then has
    no file to read, whatever cursor it holds (module docstring, "Close")."""
    hook = END_EVENTS.get(name)
    if not hook or not rec or confidential_roots(True) is None or confidential_roots(DARK) is None or PRIVATE_UNREAD:
        return None
    cwd = rec["cwd"]
    out = {rec["key"]: rec["id"], "workspacePaths": [cwd]} if name == "antigravity" else \
        {rec["key"]: rec["id"], "cwd": cwd, "hook_event_name": hook}
    data = json.dumps(out).encode("utf-8")
    level = DARK if name == "claude-code" else True   # as main() judges: Claude Code alone may name a status scope
    started = event.get("transcript_path") if name == "claude-code" else None
    if private_reason(cwd, started, os.environ.get("CLAUDE_PROJECT_DIR"), sessions=level) \
            or _text_reason(data, level) or _text_prefix(data, level):
        return None   # a folder closed since: nothing may name it
    return hook, data


SETTLE_S = 20.0   # past the 15 s a sessionpipe worker lives (0.5.0 and 0.22.0), its start on a loaded host included
AGAIN = (SETTLE_S, 60.0, 240.0)   # the waits before each look at a bare event put back: past a cut-off worker's 5 min lock
QUIET_S = 60.0    # how long after that a child waits for a worker to finish a job of the session's own
VIEW_KEEP_S = 3600   # a private view outlives any worker on it: 0.22.0's may start another, 15 s each


def _unsettled(name, event):
    """Seconds until no worker of the session's last sent event can be left; 0 when none can."""
    try:
        since = time.time() - _sent_file(name, event).stat().st_mtime
    except (OSError, AttributeError):
        return 0.0
    return max(0.0, min(SETTLE_S, SETTLE_S - since))


def _sessionpipe_state():
    """The state folder sessionpipe's hook takes from this environment (hook.js, stateDir)."""
    base = os.environ.get("SESSIONPIPE_STATE")
    return os.path.abspath(base or os.path.join(
        os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state"), "sessionpipe"))


def _drop_queued(name, event, state, ends=None):
    """Remove the session's own jobs from sessionpipe's queue; True while a worker holds one (a `.running` file:
    0.22.0's; 0.5.0's worker takes a job off the queue, unseen) or may have just taken it. A job that does not read is
    left alone. ENDS, a list: the event of each turn's or session's end removed is added to it."""
    mine, held = _session_key(name, _session_id(name, event)[1]), False
    try:
        files = os.listdir(os.path.join(state, "jobs"))
    except OSError:
        return False
    for file in files:
        try:
            with open(os.path.join(state, "jobs", file), encoding="utf-8") as f:
                head, _, rest = f.read().partition("\n")
            job = json.loads(head)   # 0.22.0 may keep the event under the job's own line
            queued = json.loads(rest or job["stdin"]) if job.get("harness") == name else {}
            sid = _session_id(name, queued)[1]
            if isinstance(sid, str) and _session_key(name, sid) == mine:
                if file.endswith(".json"):
                    os.unlink(os.path.join(state, "jobs", file))
                    if ends is not None and queued.get("hook_event_name") in TURN_ENDS:
                        ends.append(queued)
                else:
                    held = True
        except FileNotFoundError:
            held = True   # run or claimed since the listing: look again
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            continue
    return held


def _private_view(state, key):
    """A new state folder for one event the daemon must not hear of (a fenced session's end, a bare status event): a link
    to each entry of sessionpipe's STATE but its queue and its daemon's socket, so the event's worker shares the session's
    lock, facts and outbox and finds no other job, nor another worker its own. Raises OSError.
    Views of events long over go here, not after their own: a worker may still hold a lock through one."""
    import shutil   # here, not above: every hook event pays this module's imports, an end is once a session
    root = _state_root() / "regatta" / "sheep-end"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    for old in root.iterdir():
        try:
            if time.time() - old.lstat().st_mtime > VIEW_KEEP_S:
                shutil.rmtree(old)   # takes the links, never what they name
        except OSError:
            continue
    for shared in ("cursors", "facts", "locks", "outbox"):   # one made in the view would be lost with it
        os.makedirs(os.path.join(state, shared), mode=0o700, exist_ok=True)
    view = root / ("%s.%d.%d" % (key, os.getpid(), time.time_ns()))   # one per event: none in use is ever old
    view.mkdir(mode=0o700)
    for entry in os.listdir(state):
        if entry not in ("jobs", "control.sock"):
            (view / entry).symlink_to(os.path.join(state, entry))
    return view


def _reread():
    """This module loaded again: the guarded list and the scopes as they stand now, not as this process read them."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("sheep_gate_reread", __file__)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # cq: path-load this file itself: the guarded list is read as it loads
    return module


def _detach():
    """Fork: True in the child, which has a session of its own and none of the hook's pipes (a CLI reads a hook's
    stdout to its end), False in the hook."""
    if os.fork():
        return False
    try:
        os.setsid()
        os.chdir("/")
        null = os.open(os.devnull, os.O_RDWR)
        for fd in (0, 1, 2):
            os.dup2(null, fd)
    except OSError:
        os._exit(0)   # never on as a second hook
    return True


def close_session(argv, name, event):
    """Send the end of a session this event fenced. The caller made the marker, so it runs once per session."""
    rec = sent_record(name, event)
    end = end_event(name, event, rec)
    if end is None:
        return
    wait, state = _unsettled(name, event), _sessionpipe_state()
    forget_sent(name, event)
    if wait or _drop_queued(name, event, state):
        try:
            if not _detach():
                return
        except OSError:
            return   # no process to spare: no end
        time.sleep(wait)
        until = time.monotonic() + QUIET_S
        while _drop_queued(name, event, state) and time.monotonic() < until:
            time.sleep(0.25)
        end = _reread().end_event(name, event, rec)
        if end is None:
            return
    view = _private_view(state, _session_key(name, _session_id(name, event)[1]))
    # stdout discarded: the event that fenced the session gets no answer. Neither the desktop link nor the fencing
    # event's folder reaches the job, and no daemon hears of it (module docstring, "Close").
    env = {k: v for k, v in os.environ.items()
           if k not in ("CLAUDE_CODE_HOST_SESSION_ID", "CLAUDE_PROJECT_DIR", "PWD", "OLDPWD")}
    env.update(SESSIONPIPE_SOCKET=os.path.join(os.devnull, "none"), SESSIONPIPE_STATE=str(view),
               GIT_DIR=os.path.join(os.devnull, "none"))
    subprocess.Popen([*argv[:-1], end[0]], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, env=env,
                     cwd=rec["cwd"] if os.path.isdir(rec["cwd"]) else "/").communicate(end[1])


# A launcher's name for the session it starts (module docstring, "Name"): PLAN_SESSION_* beside PLAN_HARNESS, per
# harness the marker's word and the events sessionpipe learns a title from before the turn's text is on disk.
NAMED = {"codex": ("codex", ("SessionStart", "UserPromptSubmit"), "transcript_path"),
         "antigravity": ("agy", ("PreInvocation",), "transcriptPath")}


def launcher_name(name):
    """(the `<verb>-<topic>` this process's launcher gave its session, the start's id), or None. The name is one
    word, so never a prompt's prose."""
    given, launch = os.environ.get("PLAN_SESSION_NAME", ""), os.environ.get("PLAN_SESSION_LAUNCH", "")
    if name not in NAMED or os.environ.get("PLAN_HARNESS") != NAMED[name][0]:
        return None
    ok = re.fullmatch(r"[a-z]+-\S{1,70}", given) and re.fullmatch(r"[0-9a-f]{32}", launch)
    return (given, launch) if ok else None


def _claim(launch, text=""):
    """The launch's shadow, holding TEXT, for the one session that makes it; None for every other."""
    shadow = _state_root() / "keel" / "sheep-named" / (launch + ".jsonl")
    try:
        shadow.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(shadow, "x", encoding="utf-8") as f:
            f.write(text)
    except (OSError, ValueError):
        return None
    return shadow


def named_event(name, hook, event):
    """EVENT, as bytes, with its transcript replaced by a shadow holding the launcher's name as the first ask, or None
    to send it as it came: once per launch, on the first event sessionpipe reads a title from, and on the same
    session's first prompt where that was its start (`<launch>.<session>` marks one owed). The shadow holds the
    name line and the event's own folder and model (the branch sessionpipe reads from the folder), so the real
    transcript is not read for that event; every later one names the real file."""
    named = launcher_name(name)
    if not named or hook not in NAMED[name][1] or not _sent_file(name, event):
        return None
    (title, launch), key = named, NAMED[name][2]
    if event.get(key, "") is None:
        return None
    if name == "codex":
        rows = [{"type": "session_meta", "payload": {"cwd": places(name, event)[0]}}]
        if isinstance(event.get("model"), str):
            rows.append({"type": "turn_context", "payload": {"model": event["model"]}})
        rows.append({"type": "response_item", "payload": {
            "type": "message", "role": "user", "content": [{"type": "input_text", "text": title}]}})
    else:
        rows = [{"type": "USER_INPUT", "content": title}]   # its folder and model are the event's own keys
    shadow = _claim(launch, "".join(json.dumps(r) + "\n" for r in rows))
    made = _state_root() / "keel" / "sheep-named" / (launch + ".jsonl")
    owed = made.with_suffix("." + _session_key(name, _session_id(name, event)[1]))
    try:
        if shadow and hook == "SessionStart":
            owed.touch(mode=0o600)
        elif not shadow and hook == "UserPromptSubmit":
            owed.unlink()   # one call takes it
            shadow = made
    except OSError:
        pass
    return json.dumps(dict(event, **{key: str(shadow)})).encode("utf-8") if shadow else None


ACTIVITY_EVERY = 60   # seconds; hook.js throttles a tier-0 tool beat the same


def codex_activity(event):
    """The minimal payload for the UserPromptSubmit activity signal, or None when none is due.

    No prompt, tool input/output or transcript: the synthetic event must neither disclose tool
    text at another tier nor trigger a transcript read. Only an event with a session and a turn id;
    at most one per session per ACTIVITY_EVERY, by a stamp's mtime (a stamp that will not write
    sends nothing: an unthrottled signal is the cost the stamp exists to stop).
    """
    sid, turn = event.get("session_id"), event.get("turn_id")
    if not isinstance(sid, str) or not sid or not isinstance(turn, str) or not turn:
        return None
    stamp = _state_root() / "keel" / "sheep-beats" / hashlib.sha256(sid.encode("utf-8")).hexdigest()[:32]
    try:
        if time.time() - stamp.stat().st_mtime < ACTIVITY_EVERY:
            return None
    except FileNotFoundError:
        pass
    except OSError:
        return None
    try:
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.touch()
    except OSError:
        return None
    return json.dumps({k: event[k] for k in ("session_id", "cwd", "turn_id", "model")
                       if isinstance(event.get(k), str)}).encode("utf-8")


DARK = "dark"   # the full-drop level: the core's sessions="dark" passes status scopes (an older core: none)

# A status session (module docstring, "Status"): the Claude Code events it sends, and the keys of each
# that reach sessionpipe. Every other event (tool and permission events, subagents, compaction) is dropped;
# every other key (a prompt, the last assistant message, a notification's message, an error's text) is cut.
STATUS_EVENTS = ("SessionStart", "UserPromptSubmit", "Stop", "StopFailure", "Notification", "SessionEnd")
STATUS_KEYS = ("session_id", "sessionId", "cwd", "model", "prompt_id", "hook_event_name", "source",
               "reason", "notification_type")
# What a status session's outbox may hold (sessionpipe's tier-0 DATA_ALLOW): `sheep forget-private`
# forgets a closed session whose outbox holds anything else (status_only).
STATUS_DATA = {"session.started": {"source"}, "session.heartbeat": set(), "session.ended": {"reason"},
               "turn.started": {"turn_id", "submitted_by"}, "turn.ended": {"turn_id", "reason", "ms"},
               "attention.needed": {"attention_id", "kind"}, "attention.cleared": {"attention_id", "how"}}
TITLE_MAX = 1000   # sessionpipe keeps 120; a bound on what the shadow holds


def status_only(line):
    """True when one sessionpipe outbox event carries status alone: a STATUS_DATA type and its keys."""
    if not isinstance(line, dict) or line.get("type") not in STATUS_DATA:
        return False
    data = line.get("data")
    return data is None or (isinstance(data, dict) and set(data) <= STATUS_DATA[line["type"]])


def _safe(text):
    return re.sub(r"[^A-Za-z0-9_-]", "_", text)[:160] or "_"


def _scan_transcript(path, cache):
    """CACHE ({path, upto, meta, model, custom, ai}) carried up to PATH's newest whole line: the first
    row's cwd, gitBranch and version, the newest assistant model, the newest custom and AI titles. Reads
    only lines that can hold them; never a user or assistant row's text. A shorter file starts again."""
    if cache.get("path") != path:
        cache = {"path": path}
    try:
        size = os.stat(path).st_size
    except (OSError, ValueError):
        return cache
    upto = cache.get("upto")
    upto = upto if isinstance(upto, int) and not isinstance(upto, bool) and upto >= 0 else 0
    if size < upto:
        cache, upto = {"path": path}, 0
    with open(path, "rb") as fh:
        fh.seek(upto)
        for line in fh:
            if not line.endswith(b"\n"):
                break   # a line still being written: read it whole next time
            upto += len(line)
            if b'-title"' not in line and b'"model"' not in line and ("meta" in cache or b'"cwd"' not in line):
                continue
            try:
                j = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(j, dict):
                continue
            kind = j.get("type")
            if kind == "custom-title" and isinstance(j.get("customTitle"), str) and j["customTitle"]:
                cache["custom"] = j["customTitle"][:TITLE_MAX]
            elif kind == "ai-title" and isinstance(j.get("aiTitle"), str) and j["aiTitle"]:
                cache["ai"] = j["aiTitle"][:TITLE_MAX]
            if "meta" not in cache and isinstance(j.get("cwd"), str):
                cache["meta"] = {k: j[k] for k in ("cwd", "gitBranch", "version") if isinstance(j.get(k), str)}
            m = (j.get("message") or {}).get("model") if isinstance(j.get("message"), dict) else None
            if kind == "assistant" and isinstance(m, str) and m and m != "<synthetic>":
                cache["model"] = m
    cache["upto"] = upto
    return cache


def status_transcript(event):
    """A shadow of the event's transcript for a status session, its path, or None: under keel's state folder,
    `sheep-status/shadow/projects/<slug>/<session>.jsonl` (sessionpipe reads a login dir three folders up,
    which there holds no session registry and no account, so no claude.ai link or desktop link is learnt), holding
    only rows sessionpipe's claudeFacts reads for the session's fields: a row with the start cwd, branch and
    version, the newest model on a sidechain assistant row with no content, and the newest titles. No user or
    assistant text, so the worker's tier-2 read finds no turn. Rewritten whole on each event, atomically; None
    when it cannot be (the event then goes without a transcript: no title, nothing read)."""
    real, sid = event.get("transcript_path"), event.get("session_id") or event.get("sessionId")
    if not isinstance(real, str) or not real or not isinstance(sid, str) or not sid:
        return None
    folder = _state_root() / "keel" / "sheep-status" / "shadow" / "projects" / _safe(Path(real).parent.name)
    shadow = folder / (_safe(sid) + ".jsonl")
    scan = folder / (_safe(sid) + ".scan.json")
    try:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            cache = json.loads(scan.read_text(encoding="utf-8"))
            cache = cache if isinstance(cache, dict) else {}
        except (OSError, ValueError):
            cache = {}
        try:
            cache = _scan_transcript(real, cache)
        except (OSError, ValueError):
            pass   # the shadow keeps what the cache holds
        rows = []
        if isinstance(cache.get("meta"), dict):
            rows.append({"type": "status-shadow", **{k: v for k, v in cache["meta"].items()
                                                     if k in ("cwd", "gitBranch", "version") and isinstance(v, str)}})
        if isinstance(cache.get("model"), str):
            rows.append({"type": "assistant", "isSidechain": True, "message": {"model": cache["model"], "content": []}})
        if isinstance(cache.get("custom"), str):
            rows.append({"type": "custom-title", "customTitle": cache["custom"], "sessionId": sid})
        if isinstance(cache.get("ai"), str):
            rows.append({"type": "ai-title", "aiTitle": cache["ai"], "sessionId": sid})
        for path, text in ((scan, json.dumps(cache)), (shadow, "".join(json.dumps(r) + "\n" for r in rows))):
            tmp = path.with_name(path.name + ".%d.tmp" % os.getpid())
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, path)
    except (OSError, ValueError):
        return None
    return str(shadow)


def _start_folder(event):
    """The folder the session started in, as its transcript's first row with one says, or None."""
    try:
        with open(event["transcript_path"], "rb") as fh:
            lines = fh.readlines(1 << 20)
    except (OSError, KeyError, TypeError, ValueError):
        return None
    for line in lines:
        try:
            cwd = json.loads(line).get("cwd") if b'"cwd"' in line else None
        except (ValueError, AttributeError, RecursionError):
            continue   # a torn row, as sessionpipe skips it
        if isinstance(cwd, str):
            return cwd
    return None


def row_folder(name, event, bare, closed):
    """The folder an open session's status event may name, or None: the event's own, else the last one sent, where that
    one is open (CLOSED: at most a status scope's) and not dark even as the start of a longer name. In the BARE form the
    worker has no transcript to take the row's folder from, so the session's start folder comes first."""
    def may_go(cwd):
        raw = json.dumps([cwd], ensure_ascii=False)
        return isinstance(cwd, str) and cwd and not (_path_reason(cwd, DARK if closed else True) or _text_reason(raw, DARK)
                                                     or _text_prefix(raw, DARK))

    here = [places(name, event)[0], sent_record(name, event).get("cwd")]
    return next((c for c in ([_start_folder(event)] if bare else []) + here if may_go(c)), None)


def status_event(hook, event, *, bare=False):
    """The event a status session sends instead of EVENT, as bytes, or None to send nothing. BARE: it names no
    transcript, so the worker reads none, and keeps its cursor and the title it knows."""
    if hook not in STATUS_EVENTS:
        return None
    out = {k: event[k] for k in STATUS_KEYS if isinstance(event.get(k), str)}
    shadow = None if bare else status_transcript(event)
    if shadow:
        out["transcript_path"] = shadow
    return json.dumps(out).encode("utf-8")


# The events that end a turn or the session: withheld, each still sends its status form, or the row stays at working.
TURN_ENDS = ("Stop", "StopFailure", "SessionEnd")
CUT = "sheep-cut"   # the store of the sessions an event's text cut to status (beside sheep-status's)


def _end_dropped(argv, name, event, ends):
    """Send, in the bare form, the turn's or session's end among ENDS, the jobs dropped at a cut: only where EVENT, the
    one that found them, is beside the session's own turn and that end is the last the turn said of itself."""
    rec = sent_record(name, event)
    by = rec.get("by") or "SessionEnd"   # a sent SessionEnd leaves no record
    end = next((e for e in ends if e["hook_event_name"] == by
                and (by == "SessionEnd" or e.get("prompt_id") == rec.get("prompt"))), None)   # not an older turn's
    if end is None or _moves(name, event):
        return
    now = _reread()   # a detached child may come long after its hook read the policy
    if now.confidential_roots(DARK) is not None and not now.PRIVATE_UNREAD and not now.private_reason(
            places(name, end)[0], end.get("transcript_path"), os.environ.get("CLAUDE_PROJECT_DIR"), sessions=DARK) \
            and _sent_at(name, event) in (rec.get("moved") or 0, 0 if by == "SessionEnd" else None):
        # No prompt went meanwhile. A SessionEnd's own hook drops the record as it returns, and an event beside the turn
        # may write a new one, whose stamp is 0.
        now.status_road([*argv[:-1], by], name, end)


def _settle_queue(argv, name, event):
    """Drop the jobs a cut session left in sessionpipe's queue: one would read the real transcript, the private turn
    included. Again in a detached child once no worker of the last open event can put one back (as close_session)."""
    wait, state, ends = _unsettled(name, event), _sessionpipe_state(), []
    held = _drop_queued(name, event, state, ends)
    try:
        child = bool(held or wait) and _detach()
    except OSError:
        child = False   # no process to spare: the session's next events drop what is there
    if not child:   # the child is on its way first: a send that fails or hangs here leaves no job behind
        _end_dropped(argv, name, event, ends)
        return
    try:
        time.sleep(wait)
        until, ends = time.monotonic() + QUIET_S, []
        while _drop_queued(name, event, state, ends) and time.monotonic() < until:
            time.sleep(0.25)
        _end_dropped(argv, name, event, ends)
    finally:
        os._exit(0)


def _sent_at(name, event):
    """When the session's own turn last moved on (_moves); 0 where nothing says, as for one whose end went."""
    return sent_record(name, event).get("moved") or 0


def _runs(claim):
    """Whether the worker that renamed a job to CLAIM (0.22.0's `<job>.json.<pid>.running`) is still there."""
    try:
        os.kill(int(claim.name.split(".")[-2]), 0)
    except ProcessLookupError:
        return False
    except (OSError, ValueError, IndexError):
        pass
    return True


def _send_again(argv, name, event, payload, how, sent):
    """See a bare event through (module docstring, "Own"): a detached child looks at the event's own queue once its worker
    is over, and hands PAYLOAD to ARGV again, as HOW (its environment and the folder it names), where that worker had put
    it back. SENT: what note_sent said of this event, None for a session's end; another _sent_at since says the turn moved
    on, and this event is stale."""
    jobs = Path(how["env"]["SESSIONPIPE_STATE"]) / "jobs"
    try:
        if not _detach():
            return
    except OSError:
        return   # no process to spare: the session's next event moves the row
    try:
        for wait in AGAIN:
            time.sleep(wait)
            queued = sorted(jobs.glob("*"))   # one listing: a job may be renamed between two
            if any(job.suffix == ".running" and _runs(job) for job in queued):
                continue   # 0.22.0's worker has it, and may yet put it back
            back = [job for job in queued if job.suffix in (".json", ".running")]   # a killed worker's claim too
            if not back or _sent_at(name, event) != (sent or 0) or session_dropped(name, event, False):
                return
            now = _reread()   # a folder closed since: nothing may name it, as at a fence's end
            if now.confidential_roots(DARK) is None or now.PRIVATE_UNREAD \
                    or now.row_folder(name, json.loads(payload), False, True) != how["cwd"] \
                    or now.private_reason(None, event.get("transcript_path"), os.environ.get("CLAUDE_PROJECT_DIR"), sessions=DARK):
                return
            try:
                for job in back:
                    job.unlink()
            except FileNotFoundError:
                continue   # a worker claimed it since the listing: look again
            if sent is not None:   # a worker more: SETTLE_S runs from here, as for any sent event
                os.utime(_sent_file(name, event))
            cwd = how["cwd"] if os.path.isdir(how["cwd"]) else "/"   # a worktree may be gone since
            subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, cwd=cwd,
                             env=dict(how["env"], GIT_DIR=os.path.join(os.devnull, "none"))).communicate(payload)
    finally:
        os._exit(0)


def status_road(argv, name, event, *, cut=None, closed=False, withheld=False):
    """Send what a Claude Code session may that does not send EVENT in full, and return True; False when EVENT goes in
    full. CUT: the cut marker's answer where EVENT's text names something private, which makes the session status for
    good. CLOSED: its folder's scope sends status. WITHHELD: this event alone stays back."""
    cut = cut or _session_marker(name, event, False, CUT)
    # A cut store that does not read makes this event status, and no lasting marker of a session that named nothing.
    status = session_status(name, event, bool(closed or cut in (True, MADE))) or cut
    if not status and not withheld:
        return False
    if cut == MADE and _sent_file(name, event):
        _settle_queue(argv, name, event)
    elif cut is True and _sent_file(name, event):
        ends = []
        _drop_queued(name, event, _sessionpipe_state(), ends)
        _end_dropped(argv, name, event, ends)
    if argv[-1] not in (STATUS_EVENTS if status else TURN_ENDS):
        return True
    # The desktop link is not learnt.
    env, folder = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_HOST_SESSION_ID"}, None
    bare = bool(cut) or not status
    if cut or not closed:
        # An open folder's session: what little goes is judged too, since the text beside it was not clear.
        folder = row_folder(name, event, bare, closed)
        if folder is None:
            return True   # no folder it may name
        event = {**{k: v for k, v in event.items()
                    if k not in STATUS_KEYS or not isinstance(v, str) or _clear(json.dumps([v], ensure_ascii=False))}, "cwd": folder}
        for k in ("PWD", "OLDPWD"):
            env.pop(k, None)
    if bare:   # it was open, so a phone message may wait on it: the daemon would answer from a fork
        env.pop("CLAUDE_CODE_SESSION_ATTENDED", None)   # with no transcript the worker judges by it alone: keep what it knew
        env.update(SESSIONPIPE_SOCKET=os.path.join(os.devnull, "none"),
                   SESSIONPIPE_STATE=str(_private_view(_sessionpipe_state(), _session_key(name, str(_session_id(name, event)[1])))))
        if cut is True or sent_record(name, event):   # the row has its repo and branch: one made since is not learnt
            env["GIT_DIR"] = os.path.join(os.devnull, "none")
    payload = status_event(argv[-1], event, bare=bare)
    sent, ends = note_sent(name, event), argv[-1] == "SessionEnd"
    if session_dropped(name, event, False):
        return True   # fenced since the check above: that hook sends the end
    # stdout discarded: SessionStart's line offers the Session tab, whose waiter reads the transcript;
    # a status session has no road in.
    subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, env=env,
                     cwd=(folder if os.path.isdir(folder) else "/") if folder else None).communicate(payload)
    if ends:
        forget_sent(name, event)
    if bare and sent is not None:   # with no record no later event would show: not sent again
        _send_again(argv, name, event, payload, dict(env=env, cwd=folder), None if ends else sent)
    return True


def main(argv, data):
    try:
        event = json.loads(data or b"null")
    except ValueError:
        return
    if not isinstance(event, dict) or not argv:
        return
    if not policy_home_valid():
        return   # an unreadable policy home never selects the disposable HOME's roots
    name = harness(argv)
    if session_dropped(name, event, False):
        return   # a fenced session needs no policy read (which can be slow or broken)
    transcript = event.get("transcript_path") if name == "claude-code" else None
    project_dir = os.environ.get("CLAUDE_PROJECT_DIR")
    try:
        if confidential_roots(True) is None or confidential_roots(DARK) is None or PRIVATE_UNREAD:
            return   # B: an unreadable policy drops this event only
        folders = places(name, event)
        # Dark: nothing leaves, for good. Closed: a confidential scope whose sessions send status only.
        dropped = council_arm(folders) \
            or any(private_reason(p, sessions=DARK) for p in folders) \
            or private_reason(None, transcript, project_dir, sessions=DARK)
        closed = not dropped and (any(private_reason(p, sessions=True) for p in folders)
                                  or private_reason(None, transcript, project_dir, sessions=True)
                                  # a repo whose name goes on from a closed one's: its own path alone says so, at every event
                                  or transcript and _text_reason(json.dumps([transcript], ensure_ascii=False), True))
        cut, hit, withheld = None, False, False
        scanned = isinstance(transcript, str) and argv[-1] != NO_TURN_EVENT
        if name == "claude-code" and not dropped and not closed:
            # Every folder open: the text alone never darkens the session (module docstring, "Own" and "Cut").
            if _text_reason(data, DARK) or _text_reason(data, True):
                withheld = own_text(argv[-1], event, data)
                hit = not withheld
            else:
                withheld = bool(_text_prefix(data, DARK) or _text_prefix(data, True))
            if scanned and not hit:
                try:
                    hit = any(turn_reasons(transcript, _own_words(argv[-1], event), _own_memory(event)))
                except TurnSlow:
                    withheld = True   # not judged in time: this event only
        elif not dropped:
            dropped = _text_reason(data, DARK, memory=MEMORY_DARK)
            if not dropped:
                closed = closed or _text_reason(data, True, memory=MEMORY_DARK)
                if scanned:
                    try:
                        dropped = turn_reasons(transcript, _own_words(argv[-1], event), memory=MEMORY_DARK)[0]
                    except TurnSlow:
                        pass   # Claude Code alone is scanned, and this one sends status: no turn text, as before
            if not dropped and _text_prefix(data, DARK):
                return   # main's substring denial: this event only, no lasting marker
            if not dropped:
                if not closed and _text_prefix(data, True):
                    return   # the same, for a status scope's root named as the start of a longer name
                if closed and name != "claude-code":
                    dropped = closed   # only Claude Code has a status road: another harness's status session sends nothing
        if hit:
            cut = _session_marker(name, event, True, CUT)
            if cut == UNREAD:
                dropped = "a cut that cannot be kept"   # the next event would go whole: dark, then
    except Exception:
        return   # B also covers a policy evaluation that raises
    # Another hook may have fenced the session while this event read its policy.
    fenced = session_dropped(name, event, bool(dropped))
    if fenced:
        if fenced == MADE:
            named = launcher_name(name)
            if named:
                _claim(named[1])   # a launch fenced at its first event leaves its name to no child
            close_session(argv, name, event)
        return
    if name == "claude-code" and status_road(argv, name, event, cut=cut, closed=closed, withheld=withheld):
        return
    if name == "codex" and argv[-1] == "PermissionRequest" and os.environ.get("PLAN_HARNESS") == "codex":
        return   # the run's own approver answers; no owner attention, no approval decision here
    # communicate() feeds stdin without the 64 KB pipe-buffer deadlock. Claude Code and Codex:
    # stdout and stderr are inherited (a PermissionRequest answer goes straight back).
    # Antigravity: silence allows the tool; sessionpipe 0.5.0's `{}` would deny it.
    out = subprocess.DEVNULL if name == "antigravity" else None
    named = named_event(name, argv[-1], event)
    note_sent(name, event)
    if session_dropped(name, event, False):
        return   # fenced since the check above: that hook sends the end
    if name == "claude-code" and status_road(argv, name, event):
        return   # another hook cut it to status since
    subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=out).communicate(named or data)
    if argv[-1] == "SessionEnd":
        forget_sent(name, event)
    if name == "codex" and argv[-1] == "PreToolUse" and not session_dropped(name, event, False):
        activity = codex_activity(event)
        if activity is not None:
            note_sent(name, event)   # a worker more: SETTLE_S runs from here
            if session_dropped(name, event, False):
                return   # as above
            subprocess.Popen([*argv[:-1], "UserPromptSubmit"], stdin=subprocess.PIPE,
                             stdout=subprocess.DEVNULL).communicate(activity)


if __name__ == "__main__":
    try:
        main(sys.argv[1:], sys.stdin.buffer.read())
    except BaseException:  # cq: broad-silent SystemExit included: this hook's only exit code is 0
        pass
    os._exit(0)
