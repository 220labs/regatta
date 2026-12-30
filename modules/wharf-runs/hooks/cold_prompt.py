#!/usr/bin/env python3
"""cold_prompt: every typed `/finish` in a `claude/*` worktree runs as a fresh unattended run instead.

UserPromptSubmit. The autofinish design's E7 (D14-A, docs/autofinish-design-2026-10-02.md):
44 of 175 typed `/finish` runs in 14 days started on an expired prompt cache or ran on Fable,
$124 above as many fresh runs. A cold `/finish` re-writes the whole context at the 1-hour
write price (2x base) before its first useful token; a fresh session pays only for what it reads.

Since costs S7 (docs/host-power-costs-2026-10-24.md, 2026-10-24) a warm session goes fresh too: its
`/finish` re-reads the whole build context on each of the skill's dozens of turns, where a fresh
run reads the branch and the runner's bundle (the old session's prompts and replies). Two roads:

- cold (the transcript's last call over COLD_S old) or Fable: before any model call the hook starts
  bin/autofinish-run on the worktree (`--by typed`, with this session's id as `--session`) and
  blocks the prompt with the reason. A summary written here would pay the re-write, or Fable's
  rates, that the hand-off exists to save.
- warm, on any other model: the prompt passes with a context line that asks this session for the one
  thing only it knows — the branch's commit summary, written and committed — and then for the same
  runner command, run by the session itself; a runner that refuses leaves the `/finish` to run here.
  The summary goes first because the runner takes the lock, after which this panel writes nothing.

The runner gets `--merge` too, on both roads and on every host: the owner's typed `/finish` is the yes to
merge (the finish skill's step 11.4), wherever the run lands. Until never-block S2 (2026-11-25; the owner's D2-B of
2026-10-25: "let's make all machines merge their PRs") only the laptop's carried it (D3-A of the night-landings
digest, 2026-10-25), and on any other Mac 11.4 asked a question a hand-off cannot ask. The ladder's hold still
holds it (autofinish-run's landing()), and autofinish-run still refuses `--merge` to an unattended caller and to
any `--by` but a person's.

The runner pre-writes the worktree lock in its own session's name, so this panel is locked out from
then on and checkpoint.py says why at its next prompt. `/finish` with any other argument (`--here`,
`--local`, another branch, a PR) passes untouched: the runner always runs `/finish <branch>
--unattended`, and must not drop what the owner asked for.

Passes untouched, too, when: autofinish is disarmed on this Mac (`bin/autofinish arm`; nothing
starts by itself until the owner's 3-hour dry run was read, 2026-10-05); the session is itself
unattended (CLAUDE_UNATTENDED); the runner refuses (that tip already tried, a run going, the
lock another session's) or fails — then the typed `/finish` runs here as it always did. A runner
that does not answer within RUN_TIMEOUT_S blocks instead: it may be starting, and a `/finish`
here beside it would be two at once; the reason names `/finish --here`. So does the runner's origin
gate (ORIGIN_RC, finish-stale-tip): origin's branch holds what this tip lacks, which is no tip to
finish here either. A warm session on such a tip goes to the runner at once: the summary commit it
would be asked for sets a tip behind origin's apart from it, and the fast-forward is lost.

checkpoint.py runs beside this hook — Claude Code starts a prompt's UserPromptSubmit hooks in
parallel — and its claim() rewrites owner.json for this panel; it re-reads the lock just before
its write, so the runner's lock is lost only when the runner's rename happens in the microseconds
between that read and that write, and then the runner's /finish meets `read-only here` and
stops at its first gate with nothing written: a wasted run, never two writers (review,
2026-10-05; the --session refusal reads the same file and adds no window of its own).

Never exits non-zero (exit 2 on UserPromptSubmit erases the prompt), stdlib, Python 3.9.
Tests: modules/wharf-runs/tests/cold_prompt.sh (moved from the overlay's hooks/test_hooks.sh with
S7). Seams: COLD_PROMPT_NOW, CLAUDE_AUTOFINISH_RUN,
COLD_PROMPT_TIMEOUT (seconds, in place of RUN_TIMEOUT_S).
"""
import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

# The core is the regatta module beside this one, found by lib/core_path.py (C2); add() never exits,
# so a missing core is the import's error below — one line and a quiet exit (C4).
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lib"))
import core_path  # noqa: E402
core_path.add()
CORE_MISSING = "regatta core not found — run the overlay's bootstrap.sh --config, or install the regatta core"
try:
    import common  # noqa: E402
    import transcript  # noqa: E402 — the core's one last-call reader
except Exception as exc:  # a broken core as well as a missing one: never exit 1
    # No core (docs/regatta-modules-2026-10-16.md C4): one line, a quiet exit — a nudge is never
    # worth a prompt. An importer (a test) gets the error itself.
    if __name__ != "__main__":
        raise
    print(f"cold_prompt: {CORE_MISSING} ({exc})", file=sys.stderr)
    sys.exit(0)

# Five minutes inside the 1-hour cache, as memo notify's constant: a prompt that waits in a
# queue still arrives warm (design section 2b).
COLD_S = 55 * 60
# Price of re-writing the context, per million tokens, at the 1-hour write (2x base): Opus 5.5
# base $4 → $8 (pricing page, read 2026-10-04; design section 3), Fable 5.2 base $8 → $16 (read
# 2026-11-09: the `fable` alias is 5.2 since Claude Code 2.1.321), Sonnet 5.5 base $2 → $4 (usage-report's
# row). A family's row is its newest model; an older id whose price differs keeps its own row in
# WRITE_PER_ID (each the 1-hour write of its usage-report PRICES row).
WRITE_PER_M = {"opus": 8.0, "fable": 16.0, "sonnet": 4.0}
WRITE_PER_ID = {"claude-fable-5-1": 20.0, "claude-fable-5": 20.0, "claude-opus-5": 10.0}
RUNNER = os.environ.get("CLAUDE_AUTOFINISH_RUN") or str(Path(__file__).resolve().parent.parent / "bin" / "autofinish-run")
RUN_TIMEOUT_S = 45  # autofinish-run returns once dispatch has said whether the run began, within its typed bound (40 + 3 s; not confirmed exits 0), after its origin gate and ending a warm run (30 s cap for --by typed, less what the gate spent); its account pick is --cached
ORIGIN_MOVED_S = 10  # the warm road's origin_moved() bound across ls-remote and merge-base, deducted from RUN_TIMEOUT_S
ORIGIN_RC = getattr(common, "ORIGIN_RC", 6)  # autofinish-run's origin gate refused: origin's branch holds what this tip lacks, and nothing ran


def now():
    v = os.environ.get("COLD_PROMPT_NOW")
    return float(v) if v else time.time()


def finish_args(prompt):
    """The words after `/finish`, or None when the prompt is not /finish."""
    p = (prompt or "").strip()
    if not re.match(r"^/finish(\s|$)", p):
        return None
    return p.split()[1:]


def last_call(path):
    """(epoch, model, context tokens) of the transcript's last main-chain call (the core's reader:
    sidechains, `<synthetic>` stand-ins and zero totals skipped), or None — also when its time does
    not parse, so no age is guessed."""
    c = transcript.last_call(path)
    return c if c and c[0] is not None else None


def family(model):
    m = model.lower()
    return next((k for k in WRITE_PER_M if k in m), "opus")


def write_per_m(model):
    """The 1-hour write price for this model: its own row, else its family's."""
    return WRITE_PER_ID.get((model or "").lower()) or WRITE_PER_M[family(model)]


def model_name(model):
    """The family for a model the price table knows, else the model as written: never a guess."""
    m = model.lower()
    return next((k.capitalize() for k in WRITE_PER_M if k in m), model or "an unknown model")


def age(s):
    return f"{int(s // 3600)} h" if s >= 3600 else f"{int(s // 60)} min"


# autofinish-run's PRIO_UNATTENDED: a caller it refuses `--merge` (exit 2). A skipper's typed /finish carries
# SKIPPER_SCOPE, not CLAUDE_UNATTENDED, so decide() lets it reach the runner; without `--merge` it still hands off,
# where with it the refusal would leave the whole /finish to run in this cold tab (PR 972's landing review).
NO_MERGE_ENV = ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "SKIPPER_SCOPE", "AUTOFINISH_CALLER_UNATTENDED")


def runner_args():
    """What follows the worktree on the runner's line: a typed hand-off, with the owner's yes, on every host;
    no `--merge` for a caller autofinish-run refuses it (NO_MERGE_ENV)."""
    yes = [] if any(os.environ.get(n) for n in NO_MERGE_ENV) else ["--merge"]
    return ["--rule", "C", "--by", "typed"] + yes


def handover_context(ctx, model, top, sid):
    """The context line for a warm session's /finish: summary first, then the runner, run here."""
    session = f" --session {shlex.quote(sid)}" if sid else ""
    top, runner = shlex.quote(top), shlex.quote(RUNNER)
    return (f"cold_prompt (costs S7): this typed /finish goes to a fresh run, not this session — here every "
            f"turn of the finish skill would re-read this {ctx // 1000}k context on {model_name(model)}. "
            f"Do not follow the finish skill's phases in this turn. Do two things only:\n"
            f"1. Write the branch's commit summary to commit-summary.md in your scratchpad — `Area: what changed` "
            f"lines for the whole branch, what is still open and why, and `Deployed: <what> | no` — then commit "
            f"it: `git -C {top} add -A && git -C {top} commit -q --allow-empty -F <that file>`. The fresh run "
            f"reads the branch's log; this summary is the one thing only this session knows.\n"
            f"2. Hand the branch over: `{runner} {top} {' '.join(runner_args())}{session}`, and tell the owner the "
            f"window its output names; its PR carries the report.\n"
            f"If step 2 is denied or exits non-zero (that tip already tried, a run going, a lock another session's), run "
            f"/finish here as the skill says; on exit {ORIGIN_RC} (origin's branch holds what this tip lacks) stop, and show "
            f"the owner its line. The owner's `/finish --here` always runs it in this tab.")


def origin_moved(cwd, branch, budget=ORIGIN_MOVED_S):
    """True when origin's branch holds what this tip lacks: a commit not here, or one the tip does not contain.
    What cannot be read inside `budget` is False, as the runner's own gate passes it, and a warm session goes on as before."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    end = time.monotonic() + budget
    try:
        r = subprocess.run(["git", "-C", cwd, "ls-remote", "origin", "refs/heads/" + branch],
                           capture_output=True, text=True, timeout=max(0.5, end - time.monotonic()), env=env)
        remote = (r.stdout.split() or [""])[0]
        if r.returncode or not remote:
            return False
        left_s = end - time.monotonic()
        if left_s <= 0:
            return False
        return subprocess.run(["git", "-C", cwd, "merge-base", "--is-ancestor", remote, "HEAD"],
                              capture_output=True, timeout=left_s).returncode != 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def head(cwd):
    r = subprocess.run(["git", "-C", cwd, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10)
    return r.stdout.strip() if r.returncode == 0 else None


def last_run_tip(cwd):
    """The tip the branch's last autofinish run started on (its autofinish.json), or None."""
    r = subprocess.run(["git", "-C", cwd, "rev-parse", "--git-dir"], capture_output=True, text=True, timeout=10)
    if r.returncode:
        return None
    try:
        with open(os.path.join(cwd, r.stdout.strip(), "claude", "autofinish.json")) as f:
            return json.load(f).get("tip") or None
    except (OSError, ValueError, AttributeError):
        return None


def decide(data):
    """("block", reason), ("context", text) for a warm session, or None to let the prompt through."""
    if os.environ.get("CLAUDE_UNATTENDED") or os.environ.get("CLAUDE_HOOK_NO_AUTOFINISH"):
        return None
    args = finish_args(data.get("prompt"))
    if args is None:
        return None
    if not common.autofinish_armed():
        return None
    started = time.monotonic()
    cwd = data.get("cwd") or os.getcwd()
    r = subprocess.run(["git", "-C", cwd, "rev-parse", "--abbrev-ref", "HEAD"],
                       capture_output=True, text=True, timeout=10)
    branch = r.stdout.strip()
    if r.returncode or not branch.startswith("claude/"):
        return None
    if args and args != [branch]:
        return None  # --here, --local, another branch: what the runner's `/finish <branch> --unattended` is not
    call = last_call(data.get("transcript_path") or "")
    if not call:
        return None
    ts, model, ctx = call
    idle = now() - ts
    fable = family(model) == "fable"
    top = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"],
                         capture_output=True, text=True, timeout=10).stdout.strip() or cwd
    moved = False
    if idle <= COLD_S and not fable:
        moved = origin_moved(top, branch)
        if not moved:
            if last_run_tip(cwd) == head(cwd):
                # a fresh run already stopped on this tip: step 1's commit would move it, and the runner's
                # "no retry on the same tip" would never refuse the same stop again (the finish review)
                return None
            return "context", handover_context(ctx, model, top, data.get("session_id"))
    # priced before the runner starts: nothing may raise once it has detached
    price = common.cost_text(ctx * write_per_m(model) / 1e6)
    cmd = [RUNNER, top] + runner_args()
    if data.get("session_id"):
        cmd += ["--session", data["session_id"]]  # this panel's own lock is no refusal
    override_s = os.environ.get("COLD_PROMPT_TIMEOUT")
    run_s = float(override_s) if override_s else max(5.0, RUN_TIMEOUT_S - (time.monotonic() - started))
    run_env = None
    if not override_s and not os.environ.get("AUTOFINISH_SEND_BUDGET"):
        # autofinish-run's typed margin is 3 s (SEND_BUDGET_TYPED 40 + 3 < 45): deduct what decide() spent before the
        # runner (origin_moved) so its checks, strict reads and verdict bound finish inside run_s, never past RUN_TIMEOUT_S
        budget_s = min(40, max(1, int(run_s - (4.5 if run_s >= 8 else 3.5))))
        run_env = dict(os.environ, AUTOFINISH_SEND_BUDGET=str(budget_s))
    head_before = head(cwd) if moved else None
    try:
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=run_s, env=run_env)
    except subprocess.TimeoutExpired:
        # it may have written its lock and detached already: never a second /finish beside it
        return "block", ("the launcher did not answer in time — it may be starting /finish in its own window "
                "(`bin/dispatch --status`, the autofinish log); give it a minute, or /finish --here "
                "runs it in this tab")
    if run.returncode == ORIGIN_RC:
        said = (run.stderr.strip().splitlines() or ["origin's branch holds what this tip lacks"])[-1]
        said = re.sub(r"^autofinish-run: not starting \S+ — ", "", said)
        if "finishes on its own (never killed mid-move)" in said:
            # the tree move outlived its wait (stalecopy's tree_move): git is still writing this copy
            return "block", said + " (git is still moving this copy to origin's tip: once it has, /finish again)"
        if "moved again while its warm run ended" in said:
            # origin moved twice in one start: the next start judges which road (fast-forward or reset) it is now
            return "block", said + " (start /finish again: it judges this copy anew)"
        if "origin has no such branch:" in said:
            # origin deleted the branch (finish-gone-branch): a rebase onto nothing, or a reset, would land a stale copy
            return "block", said + (" (origin's branch is gone: if its PR merged there is nothing to land; else push "
                                    "it again, then /finish; never /finish --here onto this copy)")
        if "its build step was not queued" in said:
            # answer-road-redo S10: the applied answers want a build; a /finish in this tab would land without it. First: SAID quotes
            # the queue's last line, which may hold any words below
            return "block", said + (" (/finish again puts that build step first; /finish --here would finish the branch "
                                    "without it)")
        if "could not be judged" in said:
            # no verdict yet (a test out of time, a read that failed): a start judges it anew, and resets with a backup
            return "block", said + " (start /finish again: it judges this copy anew; never a reset by hand)"
        if "neither holds the other" in said or re.search(r"^resetting \S+ to origin's \S+ refused:", said):
            # a rebase would replay the pre-rewrite commits (AGENTS.md's trap); a reset the settle refused is no reset yet
            return "block", said + " (reset to origin's tip once its commits hold this tip's, then /finish again)"
        if re.search(r"holding every change of|not reset to origin's", said):
            # the gate's reset road (finish-stale-tip (a)): origin's curated tip holds this copy; a rebase would replay it
            # the block may be dirt or a busy run (said names which): the hint names neither (the landing's review)
            return "block", said + (" (origin's tip holds every change here: once nothing above blocks it, /finish again "
                                    "resets this copy to it; never /finish --here, whose rebase would replay the "
                                    "pre-rewrite commits)")
        if "not fast-forwarded yet:" in said or "not moved yet:" in said:
            # behind origin, blocked before the tree moved (a busy warm run, or origin unread once it ended; finish-stale-tip (b)):
            # exit 6 blocks so /finish does not start on the stale tip beside a busy run, without inviting /finish --here into it
            how = "fast-forwards" if "not fast-forwarded yet:" in said else "moves"
            return "block", said + (f" (origin's branch moved ahead: once nothing above blocks it, /finish again "
                                    f"{how} this copy to it)")
        return "block", said + " (/finish --here runs it in this tab, taking origin's commits in by a rebase)"
    said_last = (run.stderr.strip().splitlines() or [""])[-1] if run.returncode else ""
    if run.returncode and moved and "out of time" in said_last and head(cwd) == head_before:
        # origin's branch holds what this tip lacks (origin_moved, above), and the runner's budget ran out before its
        # gate read origin (a spent budget's one pass): never /finish in this tab on a tip origin moved past. Any other
        # refusal (no retry on this tip, a lock, a gate that moved the tree first) lets it run here, as before
        said = re.sub(r"^autofinish-run: not starting (\S+ )?— ", "", said_last)
        return "block", (f"origin's branch holds what this tip lacks, and the launcher ran out of time first: {said} "
                         f"(start /finish again: its gate takes origin's tip in)")
    if run.returncode:
        return None  # refused or failed: the typed /finish runs here, as before
    # "window and Remote Control" is the older launcher's wording (until 2026-12-05), which a peer may still print
    m = re.search(r'window (?:and Remote Control )?"([^"]+)"', run.stdout)
    window = m.group(1) if m else "finish · …"
    # the pool may pick the work login (docs/work-account-2026-10-06.md, R4): name the account
    a = re.search(r", account ([^;]+);", run.stdout)
    on = f" on {a.group(1)}" if a and a.group(1) != "None" else ""
    peer = sent_to(run.stdout)
    if peer:
        on = f" on {peer} (sent there)"
    why = (f"cold {ctx // 1000}k ({age(idle)})" if idle > COLD_S else f"on Fable, {ctx // 1000}k" if fable
           else f"origin's branch moved on, {ctx // 1000}k")
    here = "/finish --here runs it in this tab" + ("" if moved else f" at the full re-write (~{price})")   # warm: no re-write
    hm = re.search(r"^held: (.*)$", run.stdout or "", re.M)
    if hm:
        # the queue named a run of the branch that may be going (a build step, another session's finish, a finish
        # whose end is not recorded yet, work held on another host): block, never a second run beside it
        return "block", f"{why} — /finish did not start: {hm.group(1)}"
    lm = re.search(r"^landed: (.*)$", run.stdout or "", re.M)
    if lm:
        # the queue already holds a landed record for this tip: block cleanly without suggesting /finish --here
        return "block", f"{why} — /finish did not start ({lm.group(1)})"
    qm = re.search(r"^queued: (.*)$", run.stdout or "", re.M)
    if qm and qm.group(1).startswith("busy landing ("):
        # its landing's pull request is open and waits to merge: no queued run to cancel, and no second landing here
        return "block", f"{why} — /finish did not start: {qm.group(1).split(', in hand')[0]} waits to merge (dispatch --queue)"
    if qm:
        # a finish in the fleet queue (finish-as-task): the first host with room runs it, maybe not this one
        q = qm.group(1).split(" — ")[0]
        return "block", (f"{why} — /finish is queued ({q}): the first host with room runs it, in the window \"{window}\" "
                         f"there (dispatch --queue); its PR carries the report. To run it in this tab instead, cancel that "
                         f"one first (dispatch <branch> --cancel), then /finish --here — never both")
    return "block", (f"{why} — /finish runs by itself in the window \"{window}\"{on}; "
            f"its PR carries the report; {here}")


def sent_to(out):
    """The peer autofinish-run sent the run to, from its first line (its header, Where), or None: that
    Mac holds the window, so the line must not name it as if it were here (second landing review, 13)."""
    # `queued on <peer>:` too (dispatch-queue S9): a landing queued at the peer's cap waits for a slot there
    m = re.search(r"^(?:started on|sent to|queued on|not confirmed after \d+ s on) ([A-Za-z0-9-]+)[:,]", out or "", re.M)
    return m.group(1) if m else None


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return
    try:
        out = decide(data)
    except Exception:  # noqa: BLE001 — a hook never costs the owner the prompt
        return
    if not out:
        return
    kind, text = out
    if kind == "block":
        print(json.dumps({"decision": "block", "reason": text}))
    else:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": text}}))


if __name__ == "__main__":
    main()
    sys.exit(0)
