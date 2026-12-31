#!/usr/bin/env python3
"""Checkpoint commits + a one-writer lock per checkout — see rules/git-workflow.md.

Opt-in per project. Installed once, user-wide, by `bootstrap.sh --hooks`, so it fires in
every directory Claude Code opens; it acts only inside a git repo whose top level holds
`.claude/workflow.json`, and exits silently everywhere else (a plain folder, a repo that
never opted in, a repo that still wires its own copy). A repo that must never opt in carries
`.claude/no-workflow` instead: the hook then ignores any workflow.json beside it and denies
creating one (see NO_WORKFLOW_FILE). The file is small:

  {
    "checkpoint": true,             # false (or no file) = this hook does nothing here
    "main": "main",                 # the branch the primary checkout rests on
    "live_write_regex": "…",        # optional: Bash that writes to a LIVE system, not git —
                                    # denied on main and under another session's lock, like
                                    # a commit. (The home-automation repo: its deploy scripts
                                    # without --check-only.)
    "unattended_deny_regex": "…",   # optional: Bash an UNATTENDED run (its marker set,
                                    # bin/dispatch) may never run here, on top of the live-write
                                    # regex and any --live-ok/--estate-ok: what acts on the live
                                    # system without being a deploy (the home repo: ha.py call, test.py
                                    # tiers 2-3). See UNATTENDED_NAMES.
    "in_place": ["memory/", "log.md"]  # optional: records an Edit/Write may change ON the
  }                                 # primary's main — a folder ("x/") or one file. No lock, no
                                    # checkpoint; the repo's own committer takes them (the vault:
                                    # vault_commit.py at session end). Everything else on main
                                    # is denied as anywhere. Bash is untouched: the baseline
                                    # judges git verbs. (The vault, docs/personal-on-workflow-
                                    # 2026-09-29.md.) bin/knowledge-commit reads it too, and a
                                    # "records" key beside it that only it reads.

Born in the home-automation repo (2026-09-10…16); the dated incidents below happened there.

Events:

  UserPromptSubmit  commit anything left dirty since the last turn (an interrupted
                    turn, or edits made outside Claude), then queue the new prompt.
                    Also, at most once an hour repo-wide, sweep orphaned claude/*-raw
                    backups — see sweep_raw_branches() (2026-09-16).
  PreToolUse        two gates, in order (below), and on the ALLOW path one record: a Bash
                    command that takes content from ANOTHER claude/* branch or worktree
                    (merge/rebase of a whole branch; checkout <ref> -- <paths>, restore
                    --source, cherry-pick, a cp from a sibling worktree, a diff piped into
                    git apply — parts of one) appends `<kind> <commit> <branch>` to this
                    worktree's .git/…/claude/carries, once the gates have passed and the lock
                    is this session's. /finish reports it; bin/pr merge closes a carried
                    branch's PR only after proving its content is on main — the record is a
                    pointer, never proof — see carry_sources() (the owner's D2, 2026-09-24;
                    tightened after the two reviews the same day). A `git merge` on main
                    stays allowed whatever it carries: launching is the one write main takes.
                    The gates: (1) the primary checkout stays on main always
                    — any write there is denied, telling Claude to make a worktree
                    (2026-09-15), EXCEPT launching a finished branch (`git merge`) and,
                    only while that merge is actually in progress (MERGE_HEAD present),
                    resolving its conflicts (add/commit/checkout/reset/restore/rm, and
                    Edit/Write on tracked files) — added 2026-09-15 at the user's
                    request, narrowed to that window so nothing else counts as an
                    "arbitrary file" on main; (2) inside a worktree, the /move marker
                    (common.MOVED_FILE, beside the lock): the branch went on on another
                    machine or in the cloud, so every write here is denied with where it
                    went and the way back, whoever owns the lock (teleport design E4,
                    2026-10-02); (3) the lock — the
                    first session to write there owns it, another session's writes are
                    denied (Edit/Write/NotebookEdit; git-mutating and deploying Bash,
                    best-effort).
                    A marked worktree also takes no checkpoint and no push at any event
                    (a commit here would fork the branch from the one now growing
                    elsewhere); its prompts print the marker's line, and SessionEnd still
                    frees the lock.
  Stop              commit the turn's changes: Claude's summary (commit-summary.md in
                    the session scratchpad) + every prompt this session queued since its
                    last commit. A commit that adds `➤ Answer:` lines to a .md file, or
                    any line to a doc that has them, is pushed at once; one that asks (adds
                    a D-item) blocks the reply once until it carries the doc's hand-over
                    line (`keel line`) — see answer_docs(), answer_link_block(). Each pushed
                    D-list doc is then mirrored as a page (keel's mirror) (`keel sheep`), the
                    line's `space` part — see sheep_pages(). On a claude/* branch it
                    writes claude/last-reply (autofinish's idle clock), and a reply ending
                    in the declared line, or a turn under `/autofinish now`, hands the
                    branch to bin/autofinish — see autofinish_at_stop().
  SessionEnd        release the lock; push; on a claude/* branch, bin/autofinish judges the
                    worktree a minute later, detached (autofinish design E3).
  (mid-turn)        a Bash or write call's PreToolUse, on a claude/* branch origin has and with commits
                    origin lacks, starts a detached `checkpoint.py push … --spaced` once
                    PUSH_EVERY has passed: a long turn (an unattended run is one) is on
                    GitHub as it goes, not only at its end — on the side ref refs/wip/<branch>,
                    never on the branch itself — see midturn_push().
  (autofinish)      while its runner holds the lock, a prompt is told so once and a write is
                    refused with the same words; afterwards the outcome is said once.

Verb: `checkpoint.py push <worktree> [--session S] [--spaced | --end] [--vendor CLI] [--wait S]`
pushes that checkout's claude/* branch through publish() and prints one line; dispatch runs it with
--end before it ends a run (its lifetime, `dispatch --end`), which holds an unheld ready PR back.
Never --force on a branch: a refused push is reported, not retried. The one forced push is the mid-turn
child's, onto its own side ref (WIP_NS). `checkpoint.py limit wharf/publish-redirect` prints that switch as
publish_redirect() reads it.

Checkpoints: prompts queue in .git/claude/prompts.json (per session id), so a discussion
turn that changed nothing still goes into the commit its changes eventually produce. A turn
with changes but no commit-summary.md falls back to Stop's own `last_assistant_message`
(Claude's chat response, handed to the hook for free — see derive_summary()) instead of a
bare `wip(no-summary): <prompt>`; only a turn that changed files AND left no usable response
text is committed as true wip(no-summary), and UserPromptSubmit reminds Claude the next turn when
that happens. Commits only on claude/* branches, never mid-rebase/merge or while /finish is
restructuring (.git/claude/finishing) — a merge made on main is a deliberate act, not a
checkpoint, and is never auto-committed by this hook. The primary checkout stays on main,
always — no branch switch ever happens there, and no write either, apart from merging a
finished branch in and resolving its conflicts (see is_write() / decide() below);
anything else is denied, and the deny reason tells Claude to `git worktree add` +
EnterWorktree first. Every claude/* branch and its checkpoint commits therefore live in a
worktree, not the primary checkout — only a `git merge` commit itself is made directly on
main.

The lock (.git/claude/owner.json: session, branch, last seen) exists because two sessions
in one checkout share one working tree and one branch — on 2026-09-10 each one's
checkpoints swept up the other's edits and prompts. Only the owner commits. The owner is
warned if the branch changed under it between turns. The lock frees on SessionEnd, or
after OWNER_TTL idle, or when the owner marks it `handover` (bin/pickup next): then the next
writer takes it — `pickup open --fresh` in the tab it opened, at once — and the owner's next
prompt withdraws the mark. A second session belongs in its own worktree (the deny reason says
how); state lives in the per-worktree git dir, so each worktree has its own lock and queue.

Stdlib only. Never blocks a turn: any failure is reported and the hook exits 0.
"""
import copy
import datetime
import errno
import hashlib
import itertools
import json
import os
import re
import shlex
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
# The core is the regatta module beside this one, else the one the config dir or Claude Code's
# plugin registry names (lib/core_path.py, the design's C2); none found puts nothing on the path,
# and the `import common` below raises. Without it this hook would die on import with exit 1, which Claude Code reads as "no
# objection": the main-write and bare-push denies would vanish (B1 launch review, 2026-10-17).
# So run as a hook it fails closed instead — core_missing(), below main(). An importer (sync.py,
# a test) gets the ImportError and decides for itself.
CORE_MISSING = ("regatta core not found — clone the regatta repo, then write the config dir "
                "(the core's install.sh, or the overlay's bootstrap.sh --config)")
nolookup = None
try:
    sys.path.insert(1, str(Path(__file__).resolve().parent.parent / "lib"))
    import core_path  # noqa: E402
    import knowledge  # noqa: E402 — the knowledge repos' names, from atlas's keys (stdlib only)
    core_path.add()
    import common  # noqa: E402 — host name and the GitHub client, shared with sync.py and bin/pr
    common.OWNER_TTL, common.landed_pr, common.owner_locked  # fail before a judgement on an out-of-step core
    try:   # the NAS root (no_lookup, below); a core from before it has none, and every path is looked up as before
        import nolookup  # noqa: E402
    except ImportError:
        nolookup = None
    core_error = None
except Exception as exc:  # not ImportError alone: a syntax error, an unreadable file or a missing
    # name in the core killed the hook the same way (exit 1, read as allow; B1 finish review)
    if __name__ != "__main__":
        raise
    common, core_error = None, exc
try:
    import run_gh  # noqa: E402 — the gh read lists beside this file (runs-gh-split S2): vendor_denied's words road
except Exception:  # cq: broad-except a run_gh that will not import leaves every gh call to the reader, denied
    run_gh = None
try:
    import owner_mark  # noqa: E402 — the owner's login for one gh command they are asked about (owner_call, below)
except Exception:  # cq: broad-except without it no mark is left, and `gh-owner` refuses every call
    owner_mark = None
try:
    import shell_reader  # noqa: E402 — the bound and the reader's offers, beside this hook's own reading (reader_offers(), below)
except Exception:  # cq: broad-except without it the hook's own reading judges alone, as before it
    shell_reader = None

SUMMARY_NAME = "commit-summary.md"
MAX_DERIVED_LEN = 1200  # cap on a chat-response-derived summary — see derive_summary()
WORKFLOW_FILE = Path(".claude") / "workflow.json"
# A repo that must NEVER join the workflow says so here, in one line of prose that the deny
# message quotes. It beats any workflow.json beside it, and creating one is denied outright:
# `/new-project . --adopt` takes "." from whichever session happens to be open, and on
# 2026-09-17 that was the knowledge layer itself, where ~/.claude points at
# the main checkout, so a worktree edit is live nowhere until it merges (DESIGN D17, undone).
NO_WORKFLOW_FILE = Path(".claude") / "no-workflow"
MAIN = "main"  # replaced from workflow.json in main() — the session's checkout; a `cd X &&`
# target carries its own (Target.main)
# The VS Code extension prefixes prompts with which file is open — noise, not intent.
# (An <ide_selection> is kept: the user chose that context.)
IDE_NOISE_RE = re.compile(r"<ide_opened_file>.*?</ide_opened_file>\s*", re.S)
MAX_PROMPT_CHARS = 4000  # a pasted log shouldn't bloat every checkpoint
MAX_PROMPTS = 20
QUEUE_TTL = 24 * 3600  # another session's uncommitted prompts are dropped after this
OWNER_TTL = common.OWNER_TTL if common else None  # an owner idle this long has gone; the next writer takes over
# Every claude/* branch is pushed to origin as it grows, so the work is visible off this
# machine — GitHub is the hub between the laptop and the other Mac (docs/record/repo-sync-2026-09-22.md,
# flow A). The first push opens a `WIP:` pull request. Pushes are spaced by PUSH_EVERY per
# branch (a chatty session is not a push storm) — at Stop, mid-turn (midturn_push) — and are
# tried at SessionEnd whatever the spacing (inside its 1.5 s budget; a detached verb when another
# push holds the lock); a failure
# (offline, a branch of the same name pushed from the other machine) is one note, never a
# retry loop and never --force (bar the side ref the mid-turn child writes, WIP_NS). The Bash guard below is for Claude's commands; this push is
# the hook's own subprocess and goes through the repo's pre-push like any other. Without GitHub
# (common.forge, github-optional S3): on `git` the push stands and no PR is looked for; on `none`
# nothing is pushed and nothing said, as with no origin at all.
PUSH_EVERY = 600
PUSH_TIMEOUT = 30
# /finish sets `finishing` to stand the hook down while it rewrites history, and removes it
# at the end. A /finish that is abandoned (interrupted, or the session just ends) leaves it
# behind, and it then disables checkpoints for EVERY later session in that checkout — with
# no warning, because a stale marker also suppresses the off_workflow() nag. That is exactly
# what happened 2026-09-10→11: one session's abandoned /finish cost another a turn's work.
# A /finish is minutes, not hours, so anything older than this is abandoned by definition.
FINISHING_TTL = 2 * 3600
# Orphaned `claude/*-raw` backups (finish.md → "Nothing to finish?") are swept on a prompt
# at most once an hour, repo-wide, and only once the backup is RAW_GRACE old: a merge
# launched minutes ago still needs its -raw as the rollback finish.md step 11 promises.
SWEEP_EVERY = 3600
RAW_GRACE = 2 * 3600
DEDUPE_WINDOW = 5  # seconds — see already_handled()
TRAILER = "Co-Authored-By:"
DEFAULT_TRAILER = "Co-Authored-By: Claude <noreply@anthropic.com>"
BUSY_MARKERS = ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD")
WRITE_TOOLS = {"Edit", "MultiEdit", "Write", "NotebookEdit"}
# Bash that changes a checkout's git state is recognised by verb (MUTATING_VERBS below, per
# simple command). Best-effort: arbitrary shell writes can't be recognised, but these are the
# ones sessions actually run. A project adds its own live-system writers (deploy scripts)
# through workflow.json's live_write_regex (Target.live_re).
# The one exception to "no writes on main": launching a finished branch. `git merge` itself
# is always allowed there (that's the whole point — 2026-09-15, at the user's request).
# The conflict-resolution verbs that go with a REAL (non-fast-forward) merge are allowed
# only while one is actually in progress (MERGE_HEAD present) — `git switch`/`rebase`/
# `stash`/etc. stay blocked even then, since none of them are part of finishing a merge.
# Judged per verb, in decide(): a `git merge` in the command excuses only itself (the owner's D7,
# 2026-09-25 — before, it let the whole line through, `git merge x && git checkout claude/y -- f`
# included).
# CREATING a project's opt-in file, in a repo that carries .claude/no-workflow. Write tools
# hand over the path; in Bash this is best-effort like the verb check in judge_bash() and covers the form
# /new-project runs: `cd <path> && … printf … > .claude/workflow.json && …`. It must match on
# writing, not on mentioning: the first version denied any command containing the path, which
# would have blocked `git log -- .claude/workflow.json` in the two repos most likely to need
# it. A write the patterns miss leaves an inert file — load_workflow() ignores it anyway.
ADOPT_WRITE_RE = re.compile(r">>?\s*[\w./~$-]*\.claude/workflow\.json"
                            r"|\b(?:tee|cp|mv|install|touch|ln|dd)\b[^;&|]*\.claude/workflow\.json")
ADOPT_PATH_RE = re.compile(r"[\w./~$-]*\.claude/workflow\.json")
CD_PREFIX_RE = re.compile(r"^\s*cd\s+(?!-)([^\s;&|]+)")
# `git` as a command word, with any global options before the verb: `-C dir` (once or more),
# `-c k=v`, `--git-dir=…` or `--git-dir …`, `--no-pager`, and `"git"` / `'git'` quoted — shared
# by the push, tracking and write guards. The write guard's first version allowed one `-C` and
# nothing else, so `git -c k=v commit`, `"git" commit`, `git --git-dir=… --work-tree=… commit`
# and `git -C a -C b commit` were never writes (the owner's D6, 2026-09-25). An option's value may be
# quoted. Every token parses exactly one way — an option that takes a value is never also a bare
# flag, a value never starts two ways, `--x` is `-` + `-x` only: the push and tracking guards'
# old prefix let `git --a --a …` split each token twice, so eighteen took 15 s and sixty hung the
# hook (found testing D6, 2026-09-25).
_OPT_VALUE = r"(?:\"[^\"]*\"|'[^']*'|[^\s\"'])\S*"
_OPT_WITH_ARG = r"(?:-C|-c|--git-dir|--work-tree|--namespace|--config-env|--super-prefix|--attr-source|--shallow-file)"
GIT_PREFIX = (r"\bgit[\"']?(?:\s+(?:" + _OPT_WITH_ARG + r"\s+" + _OPT_VALUE
              + r"|(?!" + _OPT_WITH_ARG + r"(?:\s|$))-[^\s=\"']+(?:=" + _OPT_VALUE + r")?))*\s+")
# Moving `main` is the owner's act alone (rule: git-workflow, "Everywhere"). An agent may push its
# own `claude/*` branch and open a PR; everything else is denied, in every repo and folder,
# opted in or not — after the 2026-09-10 force-push the rule had four prose homes and no
# mechanism (dream 2026-09-16, P1), and the namespace was opened up on 2026-09-19 so the
# honest path exists, because a rule the owner has to work around daily is a rule that gets
# deleted. Global options before the verb (`-C dir`, `-c k=v`, `--git-dir=…`) are allowed
# for; `git log --grep push` is not a push. `git` must stand where a command starts (line
# start, after ; & | ( or `$(`, optionally behind VAR=value or env/command/exec) — otherwise
# a grep for the words "git push" is denied too, which is what the first version did on its
# first day.
PUSH_RE = re.compile(
    r"(?:^|[;&|(]|\$\()\s*(?:(?:env|command|exec|nohup|time)\s+|\w+=\S*\s+)*"
    + GIT_PREFIX + r"push\b", re.M)
# The one shape an agent may push, named in full rather than subtracted from: an explicit
# remote and an explicit `claude/…` ref. A bare `git push` is denied even on a claude/*
# branch, because what it pushes depends on push.default and the upstream — this hook reads
# command text, and text that needs repo state to interpret cannot be judged here.
SAFE_PUSH_RE = re.compile(
    r"^\s*(?:(?:env|command|exec|nohup|time)\s+|\w+=\S*\s+)*"
    r"git(?:\s+(?:-C\s+\S+|--git-dir=\S+|--work-tree=\S+))*\s+push"
    r"(?:\s+(?:-u|--set-upstream|--force-with-lease(?:=\S+)?|-q|--quiet|-n|--dry-run))*"
    r"\s+[\w.@-]+"                                  # the remote
    r"(?:\s+(?:HEAD:)?(?:refs/heads/)?claude/[\w./-]+)+\s*$")
# The one shape that may push main, and only where lib/main_push.py's forge_gate admits it: a repo
# whose main commits `"forge": "git"` in .claude/workflow.json, to a remote that is not GitHub
# (github-optional A2, the owner, 2026-10-24). Named in full like SAFE_PUSH_RE: an explicit remote and
# `main` alone (or main:main), no force, no other ref. The text cannot see shas; pre-push, which asks
# the same judge, holds the rest (local main itself, a fast-forward, the whole check passed).
MAIN_PUSH_RE = re.compile(
    r"^\s*git(?:\s+-C\s+(\S+))?\s+push(?:\s+(?:-q|--quiet))*"
    r"\s+([\w.@-]+)"                                # the remote
    r"\s+(?:refs/heads/)?main(?::(?:refs/heads/)?main)?\s*$")
# A branch that tracks a remote ref is a loaded gun: VS Code's Sync pushes a branch onto
# whatever it tracks, and the pre-push guard trusts the button as the owner's click. On 2026-09-24
# `git checkout -b claude/… origin/main` set that upstream and one click fast-forwarded
# household's main to an agent commit. The recipe starts from local `main`, which sets no
# upstream; creating or pointing a branch at origin/… (anything but origin/claude/…) is
# denied unless `--no-track` says so. Text-level, like PUSH_RE; pre-push refuses the push too.
TRACK_RE = re.compile(
    GIT_PREFIX + r"(?:"
    r"(?:checkout|switch)\s+[^;&|]*?(?<![\w-])(?:-[bBcCt]|--track)(?:\s|=)[^;&|]*?"
    r"(?<![\w./-])(?:origin|refs/remotes)/(?!claude/)"
    r"|branch\s+[^;&|]*?(?<![\w-])(?:--set-upstream-to|-u|--track|-t)(?:\s+|=)"
    r"(?:origin|refs/remotes)/(?!claude/)"
    r"|branch\s+(?:-[a-zA-Z]+\s+)*(?!-)[\w./-]+\s+(?:origin|refs/remotes)/(?!claude/)"
    # `worktree add -b <new> <path> origin/main` tracks it too (branch.autoSetupMerge), and it
    # is the shape a session reaches for when local main is stale (review, 2026-09-25).
    r"|worktree\s+add\s+[^;&|]*?(?<![\w-])(?:-[bB]|--track)(?:\s|=)[^;&|]*?"
    r"(?<![\w./-])(?:origin|refs/remotes)/(?!claude/)"
    r")")
NO_TRACK_RE = re.compile(r"--no-track\b")
# `pickup archive … --confirmed` writes "Probably launched, confirmed by the owner" as the archive's
# reason (coding-on-workflow D6, 2026-09-26). The owner types it; an agent running it would put
# the owner's name on a judgement the owner never made. Quoted text is blanked first, so a commit message
# or a doc naming the command is not the command.
CONFIRMED_RE = re.compile(r"\bpickup\b[^;&|\n]*\barchive\b[^;&|\n]*--confirmed\b")
# Denied whatever else matches, because each one defeats the layer that actually decides —
# `pre-push`, which reads the real ref list on stdin. `--no-verify` skips it outright;
# `-c core.hooksPath=…` unhooks the repo for that one command; `--receive-pack`/`--exec`
# run a program of their choosing on the far side. None has an honest use here.
PUSH_BYPASS_RE = re.compile(r"--no-verify|hooksPath|--receive-pack|--exec\b", re.I)
# Quoted text is blanked before matching: `grep 'a|git push'` is a search, not a push.
# (A push hidden inside `bash -c '…'` slips through — this guards habit, not malice.)
QUOTED_RE = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"")

ROOT = "."
# Another CLI's call, through lighthouse's hooks/vendor_hook.py (vendor-hooks, the owner's D2-A,
# docs/codex-agy-gaps-2026-10-29.md): its payload carries `regatta_cli` (`codex`, `antigravity`), and
# main() sets this. Such a call meets every gate here — D1's deletions, the push and tracking denies, a
# write on a primary's main, a moved branch — but takes and honours no lock and records no carry: the
# lock frees at a session's end, which only Claude Code's hooks report to this hook today, so a Codex or
# Antigravity session would hold every worktree it wrote in for OWNER_TTL (the gaps doc's D3 asks
# whether a CLI's session end should free it instead; D3-A: no lock). An unattended one, its marker under
# either name (unattended_mark), is also refused what dispatch's launch-time `denied=(…)` list refuses a
# Claude run (vendor_denied), since a Codex or Antigravity run never reads Claude's permission rules.
VENDOR = ""
# Where a vendor run's session started (vendor_hook's `regatta_start`, from the CLI's own record), set by main(): the
# gh fence judges "inside a confidential scope" by it, never by the call's workdir, which the model names (R10).
START = []
GH_READ_HINT = (" A read of GitHub passes as one plain gh command and nothing else on the line: `gh pr view|list|checks|"
                "diff|status`, `gh run view|list|watch`, `gh issue view|list`, or `gh api repos/<owner>/<name>/…`, "
                "each flag on the read list, with no pipe, redirect, chain, `cd`, variable or glob; gh's own `--jq` "
                "and `--limit` stand in for a pipe to jq, head or tail (runs-gh-split S2).")
# the refusals the hint answers: a text that is no plain gh command, or one off the lists; a fence's, a registry's or a
# crash's refusal names its own cause, and a plain read would meet it too
GH_SHAPE_HITS = ("gh", "gh (no read verb on the list)", "gh (a flag off the read list)",
                 "gh api (the endpoint comes first and starts repos/<owner>/<name>)")
# dispatch's denied list, verb by verb, judged on each simple command's words (a commit message that
# mentions `pr merge` is a word, never a verb): (what the refusal names, a test of the words). The
# Claude rules are prefixes (`Bash(git push:*)`) or substrings (`Bash(*bin/pr merge*)`), and a Claude run's gh rules
# come from hooks/run_gh.py; this reads the verb itself, so `git -C x push` and `env X=1 gh …` are caught too. gh
# (runs-gh-split S2): a text that is one plain gh command is judged by run_gh's read lists alone (gh_read); any other
# gh command is denied whole, as before. wharf's test_checkpoint.sh reads the list
# from wharf-runs' dispatch and fails on an entry no test here covers.
# kick, --kick and dispatch-rc kick-listen: dispatch-queue S8 added them to dispatch's list (landed beside this
# rule, which then failed its own count on main; build-review's landing, 2026-10-31). kicked, the receiver, is on
# no list of dispatch's: Claude's substring rule `*dispatch-queue kick*` denies it, so this denies it too (queue-rank)
# finished: a finish's outcome into the fleet's tombstone, the waiter's word outside any session (finish-as-task's review)
DISPATCH_QUEUE_VERBS = {"enqueue", "claim", "sweep", "poll", "jobs", "unreserve", "requeue", "kick", "kicked", "finished"}
DISPATCH_FLAGS = ("--claim", "--poll", "--requeue", "--kick", "--queue-finish", "--queue-jobs")   # --queue-finish: finish-as-task; --queue-jobs: node-reef
DISPATCH_RC_VERBS = {"kick-listen"}


_GH = {}   # one hook process's fence, remotes and deadline, each read once
# Every git call the gh road makes shares one deadline, well under vendor_hook's 25 s for the guards together: a guard
# still working at that budget reads as no answer, which allows the call (the build review: three 9.5 s git calls let
# a fenced read through). Past it, a call is refused.
GH_BUDGET = 12.0


def _gh_git(args, cwd):
    """`git -C CWD ARGS` within the gh road's deadline, in the C locale (gh_remotes reads git's English), stdin closed;
    raises TimeoutError once the deadline is spent."""
    left = _GH.setdefault("deadline", time.monotonic() + GH_BUDGET) - time.monotonic()
    if left <= 0:
        raise TimeoutError("the gh road's git deadline")
    return subprocess.run(["git", "-C", cwd] + args, capture_output=True, stdin=subprocess.DEVNULL, timeout=left,
                          env=dict(os.environ, LC_ALL="C", LANGUAGE="C"))


def _start_key(start):
    """START's git top level in START's own spelling (git prints the real path: a linked temp folder on a Mac reads as
    its target), as dispatch keys its fence on the repo; START itself where git names none. A git past the deadline
    raises: the caller denies."""
    try:
        top = _gh_git(["rev-parse", "--show-toplevel"], start).stdout.decode("utf-8", "replace").strip()
    except TimeoutError:
        raise   # an OSError too: a spent deadline would otherwise key the raw start, which a glob may read as inside
    except (OSError, ValueError):
        top = ""
    cand = start
    while top:
        if os.path.realpath(cand) == os.path.realpath(top):
            return cand
        if os.path.dirname(cand) == cand:
            break
        cand = os.path.dirname(cand)
    return top or start


def _registry():
    """One hook process's read of the scope registry, shared by the git prefilter and gh_fence (one read judges all)."""
    if "registry" not in _GH:
        _GH["registry"] = common.read_registry()
    return _GH["registry"]


def gh_fence():
    """run_gh's confidential fence for this vendor run, from one read of the registry (None: no read passes). Keyed
    on the run's start (START), never the call's workdir (R10): a run with several starts is fenced by every scope one
    of them is outside, and a run with none counts as inside no scope, as secrets_guard's fence counts it."""
    if "fence" not in _GH:
        starts = [s for s in START if isinstance(s, str) and os.path.isabs(s)]
        read = _registry()   # once, every start judged against it (AGENTS.md's registry trap)
        if not read[1] and not common.confidential_scopes(reg=read[0] if read[0] is not None else {}):
            _GH["fence"] = run_gh.OPEN   # no confidential scope: no fence, whatever the start, and no git call to key it
            return _GH["fence"]
        fences = [run_gh.gh_fence(common, _start_key(s), read) for s in starts] or [run_gh.gh_fence(common, "", read)]
        _GH["fence"] = None if any(f is None for f in fences) else (
            any(f[0] for f in fences), frozenset().union(*(f[1] for f in fences)))
    return _GH["fence"]


def gh_remotes():
    """What names the repository gh reads in ROOT, the call's workdir: `git remote -v` (git's url rewrite applied) and
    every `remote.*.gh-resolved` key, which gh takes its base repository from and `git remote -v` never prints (probe
    17). Raises where git cannot answer (a workdir that does not exist, bytes that are no UTF-8): the caller denies."""
    if "remotes" not in _GH:
        out = []
        for args in (["remote", "-v"], ["config", "--get-regexp", r"^remote\..*\.gh-resolved$"]):
            r = _gh_git(args, os.path.abspath(ROOT))
            # `config --get-regexp` exits 1 with nothing to say when no key matches; outside a checkout gh reads no
            # remote either
            # (a `.git` file naming a folder that is gone is no checkout either; git 2.56 says that one in words of its own)
            if r.returncode and not (args[0] == "config" and r.returncode == 1 and not r.stderr) \
                    and b"not a git repository" not in r.stderr \
                    and not r.stderr.startswith(b"fatal: gitfile does not point to a valid repository: "):
                raise RuntimeError("git %s exited %d" % (args[0], r.returncode))
            out.append(r.stdout.decode("utf-8"))
        _GH["remotes"] = "\n".join(out)
    return _GH["remotes"]


def gh_read(command):
    """None when COMMAND is not one plain gh command (main's reader below judges it); else run_gh's verdict, the whole
    verdict: its refusal, or "" for a read. In probe 17's order: the words by the lists first, before git or the
    registry is read; then the fence; then, where one is drawn, the checkout's remotes. Any exception is a denial
    (R15): a hook that crashed here would let the call through."""
    if run_gh is None or not isinstance(command, str):
        return None
    try:
        words = run_gh.plain(command)
        if words is None:
            return None
        why = run_gh.read_denied(words)
        if why:
            return why
        fence, text = gh_fence(), command + "\nGH_REPO=" + os.environ.get("GH_REPO", "")
        why = run_gh.read_denied(words, fence, text)
        if why or not fence[0] or not fence[1]:   # no slug to find: the remotes could only add a git failure
            return why or ""
        return run_gh.read_denied(words, fence, text, gh_remotes()) or ""
    except Exception as e:  # cq: broad-except a read that cannot be judged is refused, never passed
        return "gh (the read could not be judged: %s)" % type(e).__name__


# gh with the owner's own login (docs/vendor-github-parity-redo-2026-12-21.md S5, R12): `gh-owner`, beside the gh gate,
# runs nothing without a mark, and only a text that is one plain `gh-owner` command gets one, with the owner asked. The
# mark's name goes into the command the owner sees, so it is this call's alone: another that learns the name is refused
# with it, but for the one owner_mark's header leaves outside. A command of the Monitor tool, which no hook can rewrite,
# takes the marks away as any other does, where the hook is wired for that tool.
OWNER_GH = "gh-owner"


def owner_call(command):
    """gh's words where COMMAND is one plain `gh-owner` command, else None and the session's marks are gone. Never
    raises: a crash here would let the call past every gate below."""
    try:
        words = run_gh.plain(command, OWNER_GH) if owner_mark else None
        if words is None:
            owner_mark.clear()
        return words and words[1:]
    except Exception:  # cq: broad-except no mark is left, so gh-owner refuses
        return None


def owner_ask(tool_input, words, permission_mode=None):
    """The hook's answer to the `gh-owner` call of WORDS: `ask`, with its mark written in, or a refusal."""
    if VENDOR:
        return deny(f"⛔ `{OWNER_GH}` runs gh with the owner's own login once they say yes to a prompt, and {VENDOR} "
                    "has none here. Tell the owner the command instead.")
    if permission_mode == "bypassPermissions":
        return deny(f"⛔ `{OWNER_GH}` requires a permission prompt, and this session runs in `bypassPermissions` mode "
                    "(where a prompt may not be shown). Run it from a normal attended session, or tell the owner the command.")
    if words[:1] == [owner_mark.FLAG]:
        return deny(f"⛔ Type the `{OWNER_GH}` command without `{owner_mark.FLAG}`: each call gets its own.")
    name = None if unattended_mark() else owner_mark.leave(words)
    if not name:
        return deny(f"⛔ `{OWNER_GH}` runs gh with the owner's own login once they say yes, so only in an attended "
                    "session, by its run record. Use `gh`, or tell the owner the command.")
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "ask",
        "permissionDecisionReason": f"This runs gh once with this host's own GitHub login, never the machine account's "
                                    f"(`{owner_mark.FLAG}` ties your answer to this one call).",
        "updatedInput": {**tool_input, "command": f"{OWNER_GH} {owner_mark.FLAG} {name}"
                                                  + tool_input["command"][len(OWNER_GH):]}}}


# git verbs that never reach a URL nor set one themselves. A local verb can still carry one (`rebase --exec`, `bisect
# run`, `-c diff.x.textconv=…`), so its text is judged too (R8: a git command that names a fenced slug), but first
# against every confidential slug, from the registry alone: a commit that names none pays no git call, and a fence that
# cannot be judged never refuses a local verb (a commit stays free). Every other verb, an unknown word (an alias, or a
# global option git_verb reads as the verb) included, is judged and refused when it cannot be: `remote`, `config` and
# `clone` set the repository gh reads, and `fetch`, `pull`, `ls-remote` or `archive --remote` read a confidential
# repository through git itself (the narrow round; the fix round)
GIT_LOCAL_VERBS = frozenset((
    "add", "am", "apply", "bisect", "blame", "branch", "cat-file", "check-attr", "check-ignore", "checkout",
    "cherry", "cherry-pick", "clean", "commit", "commit-tree", "count-objects", "describe", "diff", "diff-files",
    "diff-index", "diff-tree", "for-each-ref", "format-patch", "fsck", "gc", "grep", "hash-object", "init", "log",
    "ls-files", "ls-tree", "merge", "merge-base", "mv", "name-rev", "notes", "range-diff", "read-tree", "rebase",
    "reflog", "reset", "restore", "rev-list", "rev-parse", "revert", "rm", "shortlog", "show", "show-ref", "stash",
    "status", "switch", "symbolic-ref", "tag", "update-index", "update-ref", "var", "version", "whatchanged",
    "worktree", "write-tree"))


def git_slug(command, words):
    """The refusal for a git command whose text names a slug of a confidential scope this run is outside, or None (gh
    reads its repository from the remotes a `git remote add` writes, a fetch reads the repository itself, and a local
    verb may run either). A fence that will not read judges nothing here, as on main; a crash refuses, but for a local
    verb (GIT_LOCAL_VERBS), which a crash passes."""
    if run_gh is None:
        return None
    text = command + "\n" + " ".join(words)
    local = git_verb(words)[0] in GIT_LOCAL_VERBS
    try:
        # every confidential slug, whatever the start (no git call): a local verb that names none is done here
        if local and not run_gh.slug_denied(text, run_gh.gh_fence(common, "", _registry())):
            return None
        return run_gh.slug_denied(text, gh_fence())
    except Exception as e:  # cq: broad-except a git line that cannot be judged is refused, never passed
        return None if local else "git (the fence could not be judged: %s)" % type(e).__name__


def gate_text(command: str) -> "list | None":
    """The commands of COMMAND where main's reader reads the whole of it, so a bare `gh` there may go on to the gate, else
    None: vendor_denied then refuses that gh, as main does. Two forms: one plain gh command, its quoted words over
    several lines too; or lines whose quotes close, with no heredoc, substitution, `$'`, comment, eval or shell's name as
    any word, and no operator the reader does not know, a line that ends in one backslash also read joined to the next.
    It adds no reading of a shell (G2; the trap "A guard that follows shell state")."""
    if run_gh is None or not isinstance(command, str):
        return None
    words = run_gh.plain(command.replace("\n", ";"))   # a `;` outside quotes is no plain word
    if words is not None:
        return [(words, False, False)]
    joined = re.sub(r"(?<!\\)\\\n", "", command)
    if any(s in joined for s in ("<<", "$(", "`", "<(", ">(", "$'", '$"')):
        return None
    known = OPERATORS | REDIRECTS | {"|"}
    for line in joined.split("\n"):
        lx = shlex.shlex(line, posix=True, punctuation_chars=True)
        lx.whitespace_split, lx.commenters = True, ""
        try:
            words = list(lx)
        except ValueError:
            return None
        if words != tokenize(line) or any(w == "eval" or os.path.basename(w) in SHELLS or (
                w and w not in known and set(w) <= set("();<>|&")) for w in words):
            return None
    return [*simple_commands(command), *(simple_commands(joined) if joined != command else ())]


def vendor_denied(command):
    """The first verb of dispatch's launch-time deny list that COMMAND runs, as text, or None."""
    gate, whole = bool(getattr(common, "GH_GATE_FIRST", False)), None
    if gate:   # a bare `gh` is the gate's to judge (vendor-github-parity-redo S4), in a text gate_text() reads whole
        whole = gate_text(command)
    else:
        # gh (runs-gh-split S2): a text that is one plain gh command is judged by run_gh's lists, and that is the whole
        # verdict; every other text meets the reader below, where any gh command is `gh`, as before
        gh = gh_read(command)
        if gh is not None:
            return gh or None
    for words, _, _ in simple_commands(command) if whole is None else whole:
        if not words or words[0] in ("(", ")"):
            continue
        base = [os.path.basename(w) for w in words]
        if base[0] == "git" and git_verb(words)[0] == "push":
            return "git push"
        if base[0] == "git":
            slug = git_slug(command, words)
            if slug:
                return slug
        if base[0] == "ssh" or (base[0] == "gh" and not gate):
            return base[0]
        if any(w.endswith("scripts/deploy.py") for w in words[:2]):
            return "scripts/deploy.py"
        for i, b in enumerate(base[:-1]):
            # `pr` as the verb: bin/pr or libexec/pr by path, `regatta pr`, `gh pr` — never `echo pr merge`
            if b == "pr" and words[i + 1] in ("merge", "ready") and (i == 0 or "/" in words[i] or base[i - 1] in ("regatta", "gh")):
                return f"pr {words[i + 1]}"
            if b == "dispatch-rc" and words[i + 1] in DISPATCH_RC_VERBS:
                return f"dispatch-rc {words[i + 1]}"
            if b == "dispatch-queue" and words[i + 1] in DISPATCH_QUEUE_VERBS:
                return f"dispatch-queue {words[i + 1]}"
            if b == "dispatch" and any(w.split("=", 1)[0] in DISPATCH_FLAGS for w in words[i + 1:]):
                return "dispatch " + next(w.split("=", 1)[0] for w in words[i + 1:] if w.split("=", 1)[0] in DISPATCH_FLAGS)
        if base[0] == "gh" and (whole is None or words[0] != "gh"):
            return "gh"   # a path to it, or a text this hook does not read whole: as on main
    return None


# A ready PR put back to draft and readied again reruns `check` on the same stale merge ref GitHub made before
# main's fix: on #434 that cost an hour, and the toggle was an agent's (restack-clean-overlap, 2026-11-04). A red
# PR on a base main has moved past is `pr restack`'s (wharf: restacked onto main, or its failed jobs rerun once),
# and a draft is /finish's to ready. The GraphQL mutation is the same toggle by another road.
def ready_undo(command):
    """The `gh` command that puts a pull request back to draft, as text, or None."""
    for words, _, _ in simple_commands(command):
        if not words or os.path.basename(words[0]) not in ("gh", OWNER_GH):
            continue
        if ("pr" in words and "ready" in words[words.index("pr") + 1:]
                and any(w == "--undo" or w.startswith("--undo=") for w in words)):
            return "gh pr ready --undo"
        if "api" in words and any("convertPullRequestToDraft" in w for w in words):
            return "gh api … convertPullRequestToDraft"
    return None


GH_API_MERGE_RE = re.compile(r"(?:^|/)(?:pulls/[^/\s]+/merge|merges)/?(?:\?|$)", re.I)
GH_TARGET_RE = re.compile(r"(?:^|github\.com/|\brepos/)([\w.-]+/[\w.-]+?)(?:\.git)?(?:/pull/\d+\S*|/pulls/\S*|/merges\S*)?/?$", re.I)
GO_TO_RE = re.compile(r"""(?:\b(?:cd|pushd)(?:\s+-[-\w@]*)*\s|\benv\b[^;&|\n]*?\s(?:-\w*C|--chdir)[=\s]?)\s*("[^"\n]*"|'[^'\n]*'|[^\s;&|()]+)""")
TICKS_RE = re.compile(r"`((?:\\.|[^`\\])*)`", re.S)
TICK_ESCAPE_RE = re.compile(r"\\([$`\\])")   # what a backslash keeps in backticks
SINGLE_QUOTED_RE = re.compile(r"""(\\.|"(?:\\.|[^"\\])*")|'[^']*'""", re.S)   # group 1 is no single-quoted text, which runs nothing
RUN_INSIDE_RE = re.compile(r"\$\(((?:[^()]|\([^()]*\))*)\)|(?<!\\)" + TICKS_RE.pattern, re.S)


def gh_merge(words: list) -> "tuple | None":
    """(the form, the repository WORDS name for it or "") where WORDS merge a pull request or a branch by raw gh, else None."""
    if not words or os.path.basename(words[0]) not in ("gh", OWNER_GH):
        return None
    repo, plain, rest = "", [], iter(words[1:])
    for w in rest:
        if w in ("-R", "--repo"):
            repo = next(rest, "")
        elif w.startswith(("--repo=", "-R")):
            repo = w.partition("=")[2] if "=" in w else w[2:]
        elif not w.startswith("-"):
            plain.append(w)
    if plain[:2] == ["pr", "merge"]:
        named = [repo, *(w for w in plain[2:] if "/pull/" in w)]
        if len(plain) == 2 and {"-h", "--help"} & set(words):
            return None
    elif plain[:1] == ["api"]:
        named = [w for w in plain[1:] if GH_API_MERGE_RE.search(w)]
        if not named:
            return None
    else:
        return None
    hits = [m.group(1) for m in map(GH_TARGET_RE.search, named) if m]
    return "gh " + ("pr merge" if plain[0] == "pr" else "api …/merge"), hits[0] if hits else ""


def run_words(command: str) -> list:
    """The words of each command COMMAND runs, by the quote-aware reader, so that a message naming a form is none; those in a
    double-quoted `$(…)` and in backticks too, also where that reader gives up and simple_commands() reads the text."""
    try:
        return list(outline_commands(command, every=True))
    except (ValueError, RecursionError):   # a quote or a bracket that never closes, too many, or a line too long
        texts = [command, SINGLE_QUOTED_RE.sub(lambda m: m[1] or "", strip_heredocs(command))]
        for text in texts[1:]:
            texts += [run or TICK_ESCAPE_RE.sub(r"\1", ticks) for run, ticks in RUN_INSIDE_RE.findall(text)]
        return [words for text in texts for words, _, _ in simple_commands(text)]


def go_to(base: Path, path: str) -> "Path | None":
    """resolve_dir() for the guest's folders alone: a folder this login may not search is none. Its other callers refuse by that
    error, so it is caught here."""
    try:
        return resolve_dir(base, path)
    except OSError:
        return None


def guest_merge_deny(command: str, root: object) -> "str | None":
    """Why COMMAND's raw gh merge is refused: its target is a repo whose registry entry says `"merge": "theirs"`, or the
    registry does not parse. The target is a guest's slug anywhere in the text (`r=<slug>; gh pr merge 4 --repo $r`), else
    the repository the call names, else GH_REPO's, else the origin of the session's folder and of every folder the text
    goes to, whatever the order: a merge of ours typed beside a `cd` into a guest's checkout names its repo. It stops
    accidents and models no shell, so a spelling it does not read passes; `bin/pr` and the merge itself refuse too."""
    if "merge" not in command or "gh" not in command or not hasattr(common, "merge_theirs_slugs"):
        return None
    calls = [hit for words in run_words(command) if (hit := gh_merge(words))]
    if not calls:
        return None
    guests, why = common.merge_theirs_slugs()
    if not why and guests:
        named = [target.lower() for _, target in calls]
        slug, way = next((s for s in sorted(guests) if s in named or re.search(
            r"(?<![\w.-])%s(?:\.git)?(?![\w.-])" % re.escape(s), command, re.I)), None), ""
        if not slug and not all(named):
            folders = [Path(root)]
            for word in GO_TO_RE.findall(re.sub(r"\$(?:HOME\b|\{HOME\})", str(Path.home()), command)):
                folders += [d for d in (go_to(f, word.strip("\"'")) for f in folders[:8]) if d and d not in folders]
            env = os.environ.get("GH_REPO")
            asked = [common.merge_theirs(env)] if env else [   # no git under the NAS root
                common.merge_theirs(repo=f) for f in folders if go_to(f, ".")]
            slug, why = (next(filter(None, x), None) for x in zip(*asked)) if asked else (None, None)
            way = " (A merge in another repo names it: `--repo <owner>/<name>`.)"
        why = f"{slug} is another team's repo: the PR stays open and merging is theirs.{way}" if slug else why
    return f"⛔ `{calls[0][0]}` refused — {why}" if why else None


REDIRECT_KEY = "wharf/publish-redirect"


def redirect_switch():
    """`on` or `off`, the switch of publish_redirect() on this host (`on` where the key is absent or does not read)."""
    rows, why = common.config_read(REDIRECT_KEY)
    said = " ".join(r.split("#")[0] for r in rows or []).split()
    if said and said[0].lower() in ("on", "off"):
        return said[0].lower()
    if rows or why:
        print("checkpoint: %s %s: the default, on, used" % (
            REDIRECT_KEY, "does not read (%s)" % why if why else "is neither on nor off"), file=sys.stderr)
    return "on"


OUTLINE_DOC_RE = re.compile(r"""<<(-?)[ \t]*((?:'[^'\n]*'|"[^"\n]*"|\\.|[^\s;&|<>()'"\\])+)""")
OUTLINE_VAR_RE = re.compile(r"\$\{[^{}]*\}")
OUTLINE_ANSI_RE = re.compile(r"\$'(?:\\.|[^'\\])*'", re.S)
OUTLINE_FD_RE = re.compile(r"\d+(?=[<>])")
OUTLINE_CASE_RE = re.compile(r"(?:\sin|;;)\s*$")
OUTLINE_HIDE = str.maketrans("\n;&|<>", "\x01\x02\x03\x04\x05\x06")   # quoted or escaped, they end no command and redirect nothing
OUTLINE_SHOW = str.maketrans("\x01\x02\x03\x04\x05\x06\x07\x08", "\n;&|<>$`")
OUTLINE_KEEP = {"\\$": "\x07", "\\`": "\x08"}   # shlex leaves these standing in double quotes; a payload has them bare
# shlex hands a run of operators over as one: `;>` ends a command, then redirects; `&>|` and `>&|` are zsh's
OUTLINE_OP_RE = re.compile(r"&>>?\|?|[<>]+(?:&\|?|\|)?|[;&|]+")
OUTLINE_LINE_MAX = 1 << 18   # shlex takes the square of a word's length: a second here, half a minute at four times this


def shell_outline(text, i=0, close="", every=False):
    """TEXT from I on (to the unquoted CLOSE) as (its outline, the texts of its unquoted `$(…)`, `<(…)` and `(…)`, the index after it).
    In the outline each command stands on one line of plain words: a substitution or `${…}` is the word `$X`, a wrapped line is
    joined, heredoc bodies and comments are out, and a quoted newline or operator is its OUTLINE_HIDE character. A quoted `"$(…)"`
    and backticks go unreported (the plan's shapes let them pass) unless EVERY is asked for, and so do brackets that run nothing:
    an array's, a pattern's.
    ValueError where a quote or a bracket never closes."""
    out, inner, docs, quoted, n = [], [], [], False, len(text)
    while i < n:
        c, two = text[i], text[i:i + 2]
        fresh = not out or out[-1][-1] in " \t\n;&|" and out[-1][0] != "\\"   # a word starts here: an escaped blank ends none
        if c == "\\":
            out += [] if two[1:] == "\n" else [quoted and OUTLINE_KEEP.get(two) or two.translate(OUTLINE_HIDE)]
            i += 2
        elif c == '"':
            quoted = not quoted
            out.append(c)
            i += 1
        elif c == "`":
            if every:
                ticks = TICKS_RE.match(text, i)
                if not ticks:
                    raise ValueError("a backtick never closes")
                sub, subs, _ = shell_outline(TICK_ESCAPE_RE.sub(r"\1", ticks[1]), every=True)
                inner += [sub, *subs]
            i = ticks.end() if every else text.index("`", i + 1) + 1
            out.append("$X")
        elif two == "${" and (var := OUTLINE_VAR_RE.match(text, i)) and not (every and re.search(r"\$\(|`", var[0])):
            i = var.end()   # with EVERY, a command in a default (`${1:-$(…)}`) is read on into
            out.append("$X")
        elif text.startswith(("$((", "((") if not quoted else "$((", i) and (end := _arith_end(text, i)):
            i = end
            out.append("0")
        elif two == "$(" or not quoted and two in ("<(", ">("):
            sub, subs, i = shell_outline(text, i + 2, ")", every)
            inner += [] if quoted and not every else [sub, *subs]
            out.append("$X")
        elif quoted:
            out.append(c.translate(OUTLINE_HIDE))
            i += 1
        elif c == "'":
            end = text.index("'", i + 1) + 1
            out.append(text[i:end].translate(OUTLINE_HIDE))
            i = end
        elif two == "$'" and OUTLINE_ANSI_RE.match(text, i):
            i = OUTLINE_ANSI_RE.match(text, i).end()
            out.append("$X")
        elif c == "(":
            before = "".join(out[-8:])
            case = fresh and OUTLINE_CASE_RE.search(before)
            runs = fresh and not case and not before.rstrip().endswith("=~")
            sub, subs, i = shell_outline(text, i + 1, ")", every)
            inner += [sub, *subs] if runs else subs
            out.append(" ; " if case else " $X " if fresh else "$X")
        elif c == ")":
            i += 1
            if close:
                return "".join(out), inner, i
            out.append(" ; ")   # a `case` pattern's
        elif fresh and "".join(out[-2:]) not in (">&", "<&") and (fd := OUTLINE_FD_RE.match(text, i)):   # in `>&1>f` it is a target
            out.append(" ")   # `&2>f` is no `&>f`
            i = fd.end()
        elif c == "#" and fresh:
            i = text.find("\n", i) % (n + 1)   # -1, no further line, is the text's end
        elif text.startswith("<<<", i):
            out.append(" < ")
            i += 3
        elif two == "<<" and (doc := OUTLINE_DOC_RE.match(text, i)):
            docs.append((doc[1], "".join(shlex.split(doc[2]))))
            i = doc.end()
        elif c == "\n":
            i += 1
            out.append(c)
            for dash, word in docs:
                while i < n:
                    end = text.find("\n", i) % (n + 1)
                    line = text[i:end].lstrip("\t") if dash else text[i:end]
                    if close and line.startswith(word + ")"):   # bash ends the document there too
                        i = end - len(line) + len(word)
                        break
                    i = min(end + 1, n)
                    if line == word:
                        break
            docs = []
        else:
            out.append(c)
            i += 1
    if quoted or close:
        raise ValueError("a quote or a bracket never closes")
    return "".join(out), inner, n


def _arith_end(text, i):
    """The index after the `((…))` or `$((…))` at I, or 0 where the brackets there are a subshell's."""
    depth, start = 0, i
    for i in range(i, len(text)):
        depth += {"(": 1, ")": -1}.get(text[i], 0)
        if not depth and text[i] == ")":
            return i + 1 if text[i - 1] == ")" and i > start + 3 else 0
    raise ValueError("a bracket never closes")


def _shell_payload(words):
    """The text a shell's WORDS run by `-c`, "" where they run a script or their own input: options after a script are its own."""
    rest, runs = iter(words[1:]), False
    for w in rest:
        if w == "--" or w[:1] not in ("-", "+"):
            return (next(rest, "") if w == "--" else w) if runs else ""
        runs = runs or bool(SHELL_C_CLUSTER_RE.match(w))
        for _ in range(w in ("--rcfile", "--init-file") if w.startswith("--") else w.count("o") + w.count("O")):
            next(rest, None)   # `-o pipefail`, `-O extglob`: the option's own argument
    return ""


def outline_commands(text, every=False):
    """The words of each simple command TEXT runs, wrappers and redirects off, the payload of a `bash -c` and an `eval` read as text
    of its own; with EVERY, those in a quoted `"$(…)"` and in backticks too."""
    outline, inner, _ = shell_outline(text, every=every)
    for line in "\n".join([outline, *inner]).split("\n"):
        if len(line) > OUTLINE_LINE_MAX:
            raise ValueError("too long to read in time")
        words, target = [], False
        tokens = [*tokenize(line, commenters=""), ";"]
        for t in [t for w in tokens for t in (OUTLINE_OP_RE.findall(w) if w and not w.strip(";&|<>") else [w])]:
            if target:   # a redirect's file
                target = False
                continue
            if t and not t.strip("<>&|") and t.strip("&|"):
                target = True
                continue
            if not t or t.strip(";&|"):   # an empty word is an argument
                words.append(t)
                continue
            words = strip_wrappers(words)
            shell = bool(words) and os.path.basename(words[0]) in SHELLS
            payload = _shell_payload(words) if shell else " ".join(words[1:]) if words[:1] == ["eval"] else ""
            if payload:
                yield from outline_commands(payload.translate(OUTLINE_SHOW), every)
            elif words:
                yield words
            words = []


# A pull request in someone else's repo has a reader the moment it is ready, so an attended session opens or readies one
# through wharf's `reviewed`, which asks the review loop's record about the commit (attended-review-split S6; its D over E). It
# reads the command's words and one switch: no git call, no peer. A form it cannot see (a script, a variable, `gh api`) passes,
# and so does a call it cannot judge: a wrong refusal here would meet every session. It has a reading of its own, since
# simple_commands() takes a text line by line: a draft flag on the next line, or a commit message naming the form, was refused.
def publish_redirect(command):
    """The raw `gh` form COMMAND hands a pull request over by, as text, or None: none runs, the run is marked unattended (its
    launcher judges it), the switch is off, or something here failed."""
    try:
        if "gh" not in command or not re.search("create|new|ready", command):
            return None
        for words in outline_commands(command):
            if os.path.basename(words[0]) != "gh":
                continue
            import reviewed  # wharf's lib/, beside the verb: gh's flags and what counts as unattended are the verb's own
            verb = reviewed.hands_over(words[1:])
            if verb:
                return None if reviewed.unattended() or redirect_switch() == "off" else "gh pr " + verb
    except (Exception, SystemExit):  # cq: broad-except,broad-silent an accident guard: what it cannot judge runs
        pass
    return None


REVIEWED = shlex.quote(str(Path(__file__).resolve().parent.parent / "bin" / "reviewed"))   # beside this file, wharf's own


def redirect_reason(form, session):
    """What the refusal of FORM says: the verb by its whole path, /finish for our own repos, and what passes as it is."""
    verb = REVIEWED
    loop = common.tool("build-review") if VENDOR else None
    return (f"⛔ `{form}` hands a pull request over, and nothing has asked whether its commit was reviewed. Run the same line "
            f"with `gh` written as `{verb} gh`: `{verb} {form} …`, the flags after the verb and a body from --body-file or "
            "--fill. It runs gh on a commit a review loop ended clean on, and else says what is missing. In a workflow repo of "
            "ours /finish opens the branch's pull request and readies it. A `--draft`, a `--dry-run` and `--help` pass here as "
            "they are; where the branch can go up to a fork alone, open the draft with gh and ready it with the verb."
            + (f" The loop's text for this session: `{shlex.quote(str(loop))} prompt <the checkout> --session "
               f"{shlex.quote(session)}`." if loop else ""))


RUNNER_TOKEN_EP_RE = re.compile(r"actions/runners/(?:registration|remove)-token\b", re.I)
RUNNER_TOKEN_BRACE_RE = re.compile(
    r"actions/runners/\{[^{}\s]*(?:registration|remove)[^{}\s]*\}(?:-token)?\b", re.I
)
VAR_REF_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)")
GH_SAFE_SUBCMDS = frozenset({"pr", "issue", "run", "search", "repo"})
RUNNER_TOKEN_SAFE = frozenset({
    "grep", "egrep", "fgrep", "rg", "ag", "ack", "git", "cat", "head", "tail", "less", "more",
    "echo", "printf", "wc", "diff", "comm", "sort", "uniq", "tr", "cut", "awk", "gawk", "mawk",
    "sed", "ls", "stat", "file", "test", "[", "[[", "ci-provider",
})
RUNNER_TOKEN_SHELLS = frozenset({
    "bash", "sh", "zsh", "dash", "ksh", "ash", "python", "python2", "python3",
    "node", "nodejs", "ruby", "perl", "php", "eval", "xargs",
})
RUNNER_TOKEN_NET = frozenset({"curl", "wget", "gh", "ssh", "scp", "http", "https", "xh", "fetch"})


def _collect_vars(text: str) -> dict:
    """Retain every possible simple binding; later assignments cannot erase earlier requests."""
    out = {}
    for m in re.finditer(r"(?:^|[\s;&|('\"])([A-Za-z_][A-Za-z0-9_]*)=(\"[^\"]*\"|'[^']*'|[^\s;&|\"'()]+)", text):
        val = m.group(2)
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        values = out.setdefault(m.group(1), [])
        if val not in values:
            values.append(val)
    for m in re.finditer(r"\bfor\s+([A-Za-z_][A-Za-z0-9_]*)\s+in\s+([^;\n|&]+)", text):
        vals = [w.strip("\"'") for w in m.group(2).split() if w.strip("\"'")]
        if vals:
            out[m.group(1)] = list(dict.fromkeys(out.get(m.group(1), []) + vals))
    return out


def _merged_vars(text: str, vars_map: dict) -> dict:
    merged = {key: list(values) for key, values in vars_map.items()}
    for key, values in _collect_vars(text).items():
        merged[key] = list(dict.fromkeys(merged.get(key, []) + values))
    return merged


def _expand_vars(text: str, vars_map: dict) -> list:
    """Expand `$VAR` / `${VAR}` across bindings (skipping unbound earlier variables). Past 512
    candidates the expansion is unread: the guard stays closed only where the text or a value it
    could take names `runners` (an ordinary loop is no request; finish review of runner-add)."""
    merged = _merged_vars(text, vars_map)
    results = [text]
    for _ in range(6):
        next_set, changed = [], False
        for cur in results:
            m = next((hit for hit in VAR_REF_RE.finditer(cur)
                      if (hit.group(1) or hit.group(2)) in merged), None)
            if not m:
                next_set.append(cur)
                continue
            changed = True
            key = m.group(1) or m.group(2)
            for v in merged[key]:
                next_set.append(cur[:m.start()] + v + cur[m.end():])
                if len(next_set) > 512:
                    words = (text + " " + " ".join(v for values in merged.values() for v in values)).lower()
                    if "actions/runners" in words or ("runners" in words and re.search(r"registration|remove", words)):
                        # an unread expansion that could form the endpoint keeps the guard closed; `actions-runners`,
                        # the runner folder, alone does not (round 3: a loop listing it over ssh was denied)
                        return ["actions/runners/registration-token"]
                    return [text]
        results = next_set
        if not changed:
            break
    return results


def _token_endpoint_hit(text: str, vars_map: dict) -> str:
    """Return matched runner token endpoint string in text, or '' if none."""
    for cand in _expand_vars(text, vars_map):
        norm = urllib.parse.unquote(urllib.parse.unquote(cand))
        norm = re.sub(r"""['"]\s*(?:\+\s*)?['"]""", "", norm)
        norm = re.sub(r"/{2,}", "/", norm).replace("/./", "/")
        m = RUNNER_TOKEN_EP_RE.search(norm) or RUNNER_TOKEN_BRACE_RE.search(norm)
        if m:
            return m.group(0)
    return ""


def _extract_substitutions(text: str, heredoc: bool = False, spans: object = None) -> list:
    """Return command strings inside `$(...)`, `<(...)`, `>(...)`, and backticks outside single quotes;
    `spans`, a list, also gets each one's (start, end) in `text`."""
    out, i, n, in_sq, in_dq = [], 0, len(text), False, False
    while i < n:
        ch = text[i]
        if ch == "\\" and not in_sq and i + 1 < n:
            i += 2
            continue
        if ch == "'" and not in_dq and not heredoc:
            in_sq = not in_sq
            i += 1
            continue
        if ch == '"' and not in_sq and not heredoc:
            in_dq = not in_dq
            i += 1
            continue
        if not in_sq and text[i:i + 2] in (("$(",) if heredoc else ("$(", "<(", ">(")):
            q_stack, start, j = [[False, False]], i + 2, i + 2
            while j < n and q_stack:
                sq, dq = q_stack[-1]
                ch_j = text[j]
                if ch_j == "\\" and not sq:
                    j += 2
                    continue
                if ch_j == "'" and not dq:
                    q_stack[-1][0] = not sq
                elif ch_j == '"' and not sq:
                    q_stack[-1][1] = not dq
                elif not sq and text[j:j + 2] in ("$(", "<(", ">("):
                    q_stack.append([False, False])
                    j += 2
                    continue
                elif not sq and not dq:
                    if ch_j == "(":
                        q_stack.append([False, False])
                    elif ch_j == ")":
                        q_stack.pop()
                j += 1
            if not q_stack:
                out.append(text[start:j - 1])
                if spans is not None:
                    spans.append((i, j))
                i = j
                continue
        if not in_sq and ch == "`":
            j = text.find("`", i + 1)
            if j != -1:
                out.append(text[i + 1:j])
                if spans is not None:
                    spans.append((i, j + 1))
                i = j + 1
                continue
        i += 1
    return out


def _fold_quoted_newlines(text: str) -> str:
    """Turn each newline inside a substitution or a quoted word into a space, so the line passes read a
    multi-line commit message or PR body (`-m "$(cat <<'EOF' …)"`, `--body '…'`) as the one word it is,
    never its lines as commands (the landing review of 2026-12-06). The text stays: the outer passes still
    match an endpoint it holds, and the recursion has judged each substitution on its own. A `#` comment
    opens no quote."""
    spans: list = []
    _extract_substitutions(text, spans=spans)
    chars = list(text)
    for start, end in spans:
        for k in range(start, end):
            if chars[k] == "\n":
                chars[k] = " "
    i, n, quote = 0, len(chars), None
    while i < n:
        ch = chars[i]
        if quote:
            if ch == "\n":
                chars[i] = " "
            elif ch == "\\" and quote == '"' and i + 1 < n and chars[i + 1] != "\n":
                i += 1
            elif ch == quote:
                quote = None
        elif ch == "\\":
            i += 1
        elif ch == "<" and RUNNER_HEREDOC_RE.match(text, i):
            # a heredoc delimiter's quotes are its own (`<<"a\"`): they open no word across lines
            i = RUNNER_HEREDOC_RE.match(text, i).end()
            continue
        elif ch in ("'", '"'):
            quote = ch
        elif ch == "#" and (i == 0 or chars[i - 1].isspace() or chars[i - 1] in ";&|()"):
            while i < n and chars[i] != "\n":
                i += 1
            continue
        i += 1
    return "".join(chars)


RUNNER_HEREDOC_RE = re.compile(r'''(?<!<)(<<-?)\s*((?:\\[^\n]|'[^']*'|"[^"]*"|[\w-])+)''')


def _runner_heredoc_matches(line: str) -> list:
    """Find redirections outside header quotes, leaving quoted shell payloads for recursion."""
    matches, i, single, double = [], 0, False, False
    while i < len(line):
        char = line[i]
        if char == "\\" and not single:
            i += 2
            continue
        if char == "'" and not double:
            single = not single
        elif char == '"' and not single:
            double = not double
        elif not single and not double:
            if char == "#" and (i == 0 or line[i - 1].isspace() or line[i - 1] in ";&|()"):
                break
            if line.startswith("$((", i) or line.startswith("((", i):
                # arithmetic: its `<<` is a shift, never a heredoc that would hide the lines after it
                depth, j = 0, i
                while j < len(line):
                    if line[j] == "(":
                        depth += 1
                    elif line[j] == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    j += 1
                i = j + 1
                continue
            match = RUNNER_HEREDOC_RE.match(line, i)
            if match:
                matches.append(match)
                i = match.end()
                continue
        i += 1
    return matches


def _runner_heredocs(command: str) -> tuple:
    """Separate bodies from commands and retain whether each delimiter suppresses expansion."""
    lines, pairs, kept, i = command.split("\n"), [], [], 0
    while i < len(lines):
        line = lines[i]
        kept.append(line)
        i += 1
        for match in _runner_heredoc_matches(line):
            raw = match.group(2)
            try:
                term = shlex.split(raw)[0]
            except (ValueError, IndexError):
                # a delimiter shlex cannot split (`"a\"`): bash reads it unquoted, near enough here,
                # and a crash would end the hook with no decision (finish review of runner-add)
                term = raw.replace("\\", "").replace("'", "").replace('"', "")
            body = []
            while i < len(lines) and (lines[i].lstrip("\t") if match.group(1) == "<<-" else lines[i]) != term:
                body.append(lines[i])
                i += 1
            if i < len(lines):
                kept.append(lines[i])
            i += 1
            pairs.append((line, "\n".join(body), any(char in raw for char in "'\"\\")))
    return "\n".join(kept), pairs


def _split_line_units(line: str) -> list:
    """Split `line` on sequential operators into lists of true `|`/`|&` pipeline stage token lists."""
    units, cur = [], []
    for tok in tokenize(line):
        if tok in OPERATORS:
            if cur:
                units.append(cur)
                cur = []
        else:
            cur.append(tok)
    if cur:
        units.append(cur)
    out = []
    for unit in units:
        stages, stage = [], []
        for tok in unit:
            if tok in ("|", "|&"):
                if stage:
                    stages.append(stage)
                    stage = []
            else:
                stage.append(tok)
        if stage:
            stages.append(stage)
        if stages:
            out.append(stages)
    return out


def _is_unsafe_runner_exe(exe: str) -> bool:
    """True when exe is a shell, interpreter, or command runner rather than a plain text reader."""
    return exe in RUNNER_TOKEN_SHELLS or exe.startswith("python3.")


def _is_risky_token_stage(words: list) -> bool:
    """True when a command stage can hit GitHub or run a shell/interpreter (skips safe `gh` subcommands)."""
    cleaned = strip_wrappers(list(words))
    if not cleaned:
        return False
    exe = os.path.basename(cleaned[0])
    if exe in ("gh", OWNER_GH):
        return "api" in cleaned[1:] or not any(v in cleaned[1:] for v in GH_SAFE_SUBCMDS)
    return _is_unsafe_runner_exe(exe) or exe in RUNNER_TOKEN_NET


def _extract_shell_payloads(text: str) -> list:
    """Extract single-level `-c` and `eval` payload strings from parsed commands in `text`."""
    payloads = []
    for line in text.split("\n"):
        for stages in _split_line_units(line):
            for raw in stages:
                words = strip_wrappers(list(raw))
                if not words:
                    continue
                exe = os.path.basename(words[0])
                if exe in SHELLS:
                    idx = next((k for k, w in enumerate(words[1:], 1) if SHELL_C_CLUSTER_RE.match(w)), None)
                    if idx is not None and idx + 1 < len(words):
                        payloads.append(words[idx + 1])
                elif words[0] == "eval" and len(words) > 1:
                    payloads.append(" ".join(words[1:]))
    return payloads


def _strip_arith(text: str) -> str:
    """Replace `$((…))` and `((…))` with `0`: the shared tokenizer reads an arithmetic `<<` as a heredoc
    and drops every word after it, which would hide a token request on a later line (finish review)."""
    out, i, quote = [], 0, None
    while i < len(text):
        ch = text[i]
        # quoted text is data to the shell: `python3 -c 'run(("gh", …))'` keeps its words (round 3)
        if quote:
            if ch == quote:
                quote = None
            elif ch == "\\" and quote == '"' and i + 1 < len(text):
                out.append(ch)
                i += 1
                ch = text[i]
            out.append(ch)
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
            i += 1
            continue
        if text.startswith("$((", i) or text.startswith("((", i):
            depth, j = 0, i
            while j < len(text):
                if text[j] == "(":
                    depth += 1
                elif text[j] == ")":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            if j < len(text):
                out.append("0")
                i = j + 1
                continue
        out.append(text[i])
        i += 1
    return "".join(out)


def runner_token_cmd(command: str, depth: int = 0, parent_vars: object = None) -> object:
    """Describe a Bash call asking GitHub for a runner registration or remove token, or None."""
    if not command or depth > 4:
        return None
    no_hd, heredocs = _runner_heredocs(command)
    no_hd = re.sub(r"(\|&|\|(?!\|))[ \t]*\n\s*", r"\1 ", _strip_arith(no_hd).replace("\\\n", " "))
    vars_map = dict(parent_vars) if isinstance(parent_vars, dict) else {}
    for key, values in _collect_vars(no_hd).items():
        vars_map[key] = list(dict.fromkeys(vars_map.get(key, []) + values))
    for hdr, body, quoted in heredocs:
        if not quoted:
            for sub in _extract_substitutions(body, heredoc=True):
                sub_hit = runner_token_cmd(sub, depth + 1, vars_map)
                if sub_hit:
                    return sub_hit
        hdr_cmds = [w for w, _, _ in simple_commands(hdr) if w and w[0] not in ("(", ")")]
        if any(_is_risky_token_stage(w) for w in hdr_cmds):
            if any(os.path.basename(w[0]) in SHELLS or w[0] == "eval" for w in hdr_cmds):
                sub_hit = runner_token_cmd(body, depth + 1, vars_map)
                if sub_hit:
                    return sub_hit
            else:
                ep = _token_endpoint_hit(body, vars_map)
                if ep:
                    return ep
    for payload in _extract_shell_payloads(no_hd):
        sub_hit = runner_token_cmd(payload, depth + 1, vars_map)
        if sub_hit:
            return sub_hit
    for sub in _extract_substitutions(no_hd):
        sub_hit = runner_token_cmd(sub, depth + 1, vars_map)
        if sub_hit:
            return sub_hit
    folded = _fold_quoted_newlines(no_hd)
    for line in folded.split("\n"):
        for stages in _split_line_units(line):
            if len(stages) > 1 and any(_is_risky_token_stage(st) for st in stages[1:]):
                pipe_text = " ".join(tok for st in stages for tok in st)
                ep = _token_endpoint_hit(pipe_text, vars_map)
                if ep:
                    return ep
    for words, _, _ in simple_commands(folded, heredocs_stripped=True):
        if not words or words[0] in ("(", ")"):
            continue
        exe = os.path.basename(words[0])
        if exe in ("gh", OWNER_GH):
            if _is_risky_token_stage(words):
                ep = _token_endpoint_hit(" ".join(words), vars_map)
                if ep:
                    return f"{exe} …/{ep}"
            continue
        if exe in RUNNER_TOKEN_SAFE:
            if exe in ("awk", "gawk", "mawk", "sed"):
                joined = " ".join(words)
                if "system(" in joined or (
                    exe != "sed" and re.search(r'\|\s*"?(?:/usr)?(?:/bin)?/(?:sh|bash)\b|\|\s*"?(?:sh|bash)\b', joined)
                ):
                    ep = _token_endpoint_hit(joined, vars_map)
                    if ep:
                        return f"{exe} …/{ep}"
            continue
        ep = _token_endpoint_hit(" ".join(words), vars_map)
        if ep:
            return f"{exe} …/{ep}"
    return None


def git(*args, input=None, check=True, env=None):
    return subprocess.run(["git", *args], cwd=ROOT, input=input,
                          capture_output=True, text=True, errors="surrogateescape", check=check, env=env)


def is_forbidden(path):
    """Second guard behind .gitignore: secrets never get auto-committed, even if an
    ignore rule slips. .env.example is the one tracked env file and is fine."""
    parts = Path(path).parts
    name = parts[-1]
    return (name == ".env" or (name.startswith(".env.") and name != ".env.example")
            or name == "secrets.yaml" or ".storage" in parts)


# ---- carries: what a branch takes from another branch ----------------------------------
#
# The home repo's drift rule says: when live HA runs another session's unmerged branch, take that
# branch's whole blob as your base and re-apply only your hunks. The session that does so then
# launches BOTH branches' content through its own PR — and the other branch, its PR and its
# worktree stay behind, because GitHub deletes only the merged head and an agent may never
# delete a branch. On 2026-09-24 two such branches had sat for days, and after /finish's
# rewrite no heuristic could prove one of them launched (hooks/branches.py). The only certain
# record is one made at carry time, and the hook already reads every Bash command a session
# runs, so it writes that record here: `<worktree git dir>/claude/carries`, one line per
# carry — `<kind> <commit> <branch>`, the commit being what the source pointed at when it was
# taken. A record is a POINTER, never proof: a merge refused on a dirty tree or aborted, a
# resolution that dropped a file and `merge -s ours` all leave the same line (second review,
# 2026-09-24). /finish reads it (bin/pr carried / merge) to know which branches to prove
# against origin/main after the launch; branches.py shows it as "carried by <branch>
# (whole|part), not proved" until that proof exists.
#
# Written only on the hook's allow path, into the worktree whose lock this session holds:
# the first version recorded at detection, so a denied command, an aborted cherry-pick, a
# heredoc body and a `git diff … > review.patch` all left records (review of 2026-09-24).
# Now heredoc bodies are stripped, quotes are honoured (`;` inside them splits nothing),
# reads (show/diff/log) count only when piped into `git apply`/`git am`/`patch`, and a carry
# command counts as a write, so it passes the same two gates as a commit. No git call unless
# a token looks like a ref, a sha or a sibling worktree path.
CARRIES_NAME = "carries"
CARRY_PRECHECK_RE = re.compile(
    r"claude/|\.claude/worktrees/|\.\./|\b(?:cherry-pick|checkout|restore|merge|rebase|pull)\b")
CLAUDE_REF_RE = re.compile(r"^(?:refs/heads/|refs/remotes/)?(?:origin/)?(claude/[\w./-]+?)(?:[~^]\S*|:\S*)?$")
SHA_RE = re.compile(r"^([0-9a-f]{7,40})(?:[~^]\S*|:\S*)?$")
HEREDOC_RE = re.compile(r"(?<!<)<<-?\s*(['\"]?)(\w+)\1")  # never a here-string's `<<< word`
PATHISH_RE = re.compile(r"\.claude/worktrees/|^\.\./|^/|^~")
COPY_CMDS = {"cp", "rsync", "install", "mv", "ln", "ditto"}
SHELL_KEYWORDS = {"if", "then", "else", "elif", "fi", "do", "done", "while", "until", "!", "{", "}"}
WRAPPERS = {"env", "command", "exec", "nohup", "time", "sudo", "nice", "timeout", "xargs", "caffeinate", "stdbuf"}
WRAPPER_OPT_WITH_ARG = {  # a wrapper's options that take their own argument, so it is never the command
    "nice": {"-n", "--adjustment"}, "timeout": {"-s", "--signal", "-k", "--kill-after"},
    "xargs": {"-n", "-I", "-P", "-L", "-s", "-E", "-d", "-J", "--max-args", "--max-procs", "--max-lines"},
    "env": {"-u", "-C", "-S", "--unset", "--chdir"}, "caffeinate": {"-t", "-w"}, "sudo": {"-u", "-g", "-C", "-D", "-h"}}
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
# a shell's option cluster holding `c` (or `n`): main's test (one dash, any letters or digits: zsh's `-1c`) minus long
# options, so `--norc`, `--noexec` and `--rcfile` are no cluster (ci-line-every-repo's review, rounds 1 and 3)
SHELL_C_CLUSTER_RE = re.compile(r"-(?!-)\S*c")
# Plus clusters cancel noexec; its effective state is read in option order.
SHELL_N_CLUSTER_RE = re.compile(r"[-+](?![-+])\S*n")
UNRESOLVABLE_RE = re.compile(r"[$`]")
# The same options as _OPT_WITH_ARG, read off words: one missing in either makes its argument the verb, and the write
# behind it nobody's. Not `--super-prefix`, which git takes for no verb judged here. `--exec-path` alone takes no argument
# (git prints the path and stops); skipping a word there hides nothing.
GIT_OPT_WITH_ARG = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--attr-source",
                    "--shallow-file", "--exec-path"}
# Options of the verbs below that take their own argument, so it is never read as a ref.
VERB_OPT_WITH_ARG = {"-m", "--mainline", "-s", "--strategy", "-X", "--strategy-option", "-S",
                     "--gpg-sign", "--onto", "--exec"}
NOT_A_CARRY = {"--continue", "--abort", "--skip", "--quit", "-b", "-B", "--orphan", "--ours", "--theirs"}
OPERATORS = {";", "&&", "||", "&", "(", ")"}  # shlex's punctuation tokens that end a pipeline
REDIRECTS = {">", ">>", ">|", "<", "<<", "<<<", ">&", "<&", "&>", "&>>"}
TO_FILE = {">", ">>", ">|", "&>", "&>>"}
APPLIERS = {"apply", "am"}  # git verbs that turn a piped diff into content
NOT_APPLYING = {"--check", "--dry-run", "--stat", "--numstat", "--summary"}  # …unless they only look


def _claude_ref_name(ref: str) -> str:
    """`claude/...` from a full `refs/heads/claude/...` ref name, or '' for anything else."""
    if not ref or not ref.startswith("refs/heads/claude/"):
        return ""
    name = ref[len("refs/heads/"):]
    if len(name) <= len("claude/") or any(ch.isspace() for ch in name) or ".." in name:
        return ""
    return name


def _has_cherry_pick(gitdir: Path) -> bool:
    """True when `gitdir` holds a cherry-pick in progress: single-commit CHERRY_PICK_HEAD, or a
    paused multi-commit `sequencer/` that is not a revert."""
    try:
        if (gitdir / "CHERRY_PICK_HEAD").is_file():
            return True
        seq = gitdir / "sequencer"
        if not seq.is_dir() or (gitdir / "REVERT_HEAD").exists():
            return False
        todo = seq / "todo"
        if todo.is_file():
            lines = [ln.strip() for ln in todo.read_text().splitlines()
                     if ln.strip() and not ln.strip().startswith("#")]
            if lines and all(ln.startswith("revert ") for ln in lines):
                return False
        return True
    except (OSError, ValueError):
        return False


class CarryContext:
    """One checkout the command acts in: the session's cwd, or the target of a leading `cd`
    or `git -C`. Lazy — most commands never need a git call."""

    away = ()  # the folders the shell may stand in after a `cd` under the NAS root, the session's own first (at)

    def __init__(self, root, branch=None, gitdir=None, main=None):
        self.root = Path(root)
        self._branch, self._gitdir, self._top, self._wts = branch, gitdir, None, None
        self._main = main
        self._linked, self._op_branch = None, None

    @property
    def main(self):
        return self._main or MAIN

    def run(self, *args):
        r = subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True, timeout=10)
        return r.stdout.strip() if r.returncode == 0 else ""

    @property
    def branch(self):
        if self._branch is None:
            self._branch = self.run("symbolic-ref", "--quiet", "--short", "HEAD")
        return self._branch

    @property
    def gitdir(self):
        if self._gitdir is None:
            self._gitdir = Path(self.run("rev-parse", "--absolute-git-dir") or (self.root / ".git"))
        return self._gitdir

    @property
    def is_linked_worktree(self) -> bool:
        """True when this checkout is a linked worktree (its git dir differs from the repo's
        common git dir), never the primary checkout."""
        if self._linked is None:
            try:
                c = self.run("rev-parse", "--path-format=absolute", "--git-common-dir")
                gd = str(self._gitdir) if self._gitdir is not None else self.run("rev-parse", "--absolute-git-dir")
                self._linked = bool(c and gd) and Path(gd).resolve() != Path(c).resolve()
            except (OSError, RuntimeError, subprocess.SubprocessError):
                self._linked = False
        return self._linked

    @property
    def op_branch(self) -> str:
        """The claude/* branch a detached linked worktree is rebasing or cherry-picking, or ''.

        Git detaches HEAD during a rebase and records `refs/heads/<branch>` in
        `rebase-merge/head-name` or `rebase-apply/head-name`; a cherry-pick on a detached worktree
        leaves `CHERRY_PICK_HEAD` or `sequencer/` while `@{-1}` names the branch it detached from.
        The primary checkout and a detached HEAD with no operation in progress always answer ''."""
        if self._op_branch is None:
            self._op_branch = self._read_op_branch()
        return self._op_branch

    def _read_op_branch(self) -> str:
        try:
            if self.branch or not self.is_linked_worktree:
                return ""
            gd = self.gitdir
            # git's own reading (wt_status_check_rebase): once rebase-apply/ exists it is the only
            # directory read, an `applying` there is an am session with no branch, and a
            # rebase-merge/ beside it is stale; a stale head-name never names the branch.
            apply_dir, merge_dir = gd / "rebase-apply", gd / "rebase-merge"
            head_file = None
            if apply_dir.is_dir():
                if (apply_dir / "applying").exists():
                    return ""
                head_file = apply_dir / "head-name"
            elif merge_dir.is_dir():
                head_file = merge_dir / "head-name"
            if head_file is not None:
                try:
                    head = head_file.read_text().strip()
                except FileNotFoundError:
                    return ""
                except (OSError, ValueError):
                    return ""
                name = _claude_ref_name(head)
                # git holds a branch it is rebasing: another checkout holding it means stale metadata
                if name and self._held_elsewhere(name):
                    return ""
                return name
            if _has_cherry_pick(gd):
                ref = self.run("rev-parse", "--verify", "--quiet", "--symbolic-full-name", "@{-1}")
                name = _claude_ref_name(ref)
                # git does not hold a branch a worktree detached from: another worktree may have it now
                if name and self._held_elsewhere(name):
                    return ""
                return name
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            return ""
        return ""

    def _held_elsewhere(self, name: str) -> bool:
        """True when a checkout other than this one holds `name` as git counts it for a second
        checkout (HEAD on it, a rebase of it, a bisect from it), or when the common dir cannot be
        read; any other read error raises, and `_read_op_branch` answers '' for it."""
        c = self.run("rev-parse", "--path-format=absolute", "--git-common-dir")
        if not c:
            return True
        common, mine, ref = Path(c), self.gitdir.resolve(), f"refs/heads/{name}"
        wts = common / "worktrees"
        dirs = [common] + (sorted(d for d in wts.iterdir() if d.is_dir()) if wts.is_dir() else [])
        held = (("HEAD", {f"ref: {ref}"}), ("rebase-merge/head-name", {ref}),
                ("rebase-apply/head-name", {ref}), ("BISECT_START", {name, ref}))
        for d in dirs:
            if d.resolve() == mine:
                continue
            for rel, says in held:
                try:
                    if (d / rel).read_text().strip() in says:
                        return True
                except FileNotFoundError:
                    continue
        return False

    @property
    def effective_branch(self) -> str:
        """Attached HEAD branch, else the claude/* branch of an in-progress rebase/cherry-pick
        in a linked worktree."""
        return self.branch or self.op_branch

    @property
    def toplevel(self):
        if self._top is None:
            top = self.run("rev-parse", "--show-toplevel")
            self._top = Path(top).resolve() if top else self.root.resolve()
        return self._top

    @property
    def own(self):
        b = self.effective_branch
        return {b, f"origin/{b}"}

    def worktrees(self):
        """[(path, branch)] of the repo's worktrees, deepest path first — they live under the
        primary checkout, whose path is a parent of every one of theirs."""
        if self._wts is None:
            wts = []
            for block in self.run("worktree", "list", "--porcelain").split("\n\n"):
                path = branch = None
                for line in block.splitlines():
                    if line.startswith("worktree "):
                        path = line[9:]
                    elif line.startswith("branch refs/heads/"):
                        branch = line[len("branch refs/heads/"):]
                if path and branch:
                    try:
                        wts.append((Path(path).resolve(), branch))
                    except OSError:
                        continue
            self._wts = sorted(wts, key=lambda w: len(w[0].parts), reverse=True)
        return self._wts

    def worktree_hit(self, token):
        """(commit, branch) for the sibling claude/* worktree `token` points into, or None —
        this checkout's own tree and the primary checkout on main never count."""
        tok = token.lstrip("<>")
        if not tok or not PATHISH_RE.search(tok):
            return None
        return next(filter(None, (self._hit_from(d, os.path.expanduser(tok)) for d in dict.fromkeys(self.away or [self.root]))), None)

    def _hit_from(self, folder, tok):
        """worktree_hit for `tok` read from `folder`."""
        p = nas_form(Path(folder) / tok)
        if p is None:   # no worktree of the workflow's lives on the NAS
            return None
        try:
            p = p.resolve()
        except (OSError, RuntimeError):   # up to 3.12 a link loop raises RuntimeError
            return None
        # after a `cd` into the NAS `folder` may lie in another worktree, the deepest around it: its own files are no carry
        around = (Path(folder), *Path(folder).parents)
        own = next((w for w, _ in self.worktrees() if w in around), None) if self.away else None
        for path, branch in self.worktrees():
            if p == path or path in p.parents:
                if path in (self.toplevel, own) or not branch.startswith("claude/"):
                    return None
                r = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True,
                                   text=True, timeout=10)
                sha = r.stdout.strip() if r.returncode == 0 else ""
                return (sha, branch) if sha else None
        return None

    def sha_of(self, token):
        return self.run("rev-parse", "--verify", "-q", f"{token}^{{commit}}")

    def resolve(self, token):
        """[(commit, branch)] a ref token stands for: a claude/* name as written (local or
        origin/, `~1` and `:path` suffixes allowed) pinned to the commit it names now, or the
        claude/* branches containing a sha — minus this checkout's own branch and anything
        already in main or in this branch's own history (shared, not carried)."""
        m = CLAUDE_REF_RE.match(token)
        if m:
            if m.group(1) in self.own:
                return []
            sha = self.sha_of(re.sub(r":\S*$", "", token))
            return [(sha, m.group(1))] if sha else []
        m = SHA_RE.match(token)
        if not m:
            return []
        sha = self.sha_of(m.group(1))
        if not sha:
            return []
        for ancestor_of in (self.main, f"origin/{self.main}", "HEAD"):
            if subprocess.run(["git", "-C", str(self.root), "merge-base", "--is-ancestor", sha, ancestor_of],
                              capture_output=True, timeout=10).returncode == 0:
                return []
        names = set()
        for ref in self.run("for-each-ref", "--format=%(refname:short)", f"--contains={sha}",
                            "refs/heads/claude/", "refs/remotes/origin/claude/").split():
            name = ref[len("origin/"):] if ref.startswith("origin/") else ref
            if name not in self.own and not name.endswith("-raw"):
                names.add(name)
        return [(sha, name) for name in sorted(names)]


def strip_heredocs(command):
    """The command with every heredoc body removed — text fed to a program, not a command.
    `git commit -F - <<EOF … git merge claude/x … EOF` mentions a merge and performs none."""
    lines, kept, i = command.split("\n"), [], 0
    while i < len(lines):
        line = lines[i]
        kept.append(line)
        m = HEREDOC_RE.search(line)
        i += 1
        if m:
            term = m.group(2)
            while i < len(lines) and lines[i].lstrip("\t") != term:
                i += 1
            i += 1  # the terminator line
    return "\n".join(kept)


def tokenize(line, commenters="#"):
    """Shell words with quotes honoured and operators (`;`, `&&`, `|`, `>`, `2>&1`…) as their
    own tokens, so a `;` inside a commit message splits nothing. A `#` cuts the line even in
    mid-word, as bash's does not: a caller that took the comments out itself passes COMMENTERS ""."""
    lx = shlex.shlex(line, posix=True, punctuation_chars=True)
    lx.whitespace_split = True
    lx.commenters = commenters
    try:
        return list(lx)
    except ValueError:
        return line.split()


def is_applier(words):
    """A stage that turns a piped diff into content: `git apply`, `git am`, `patch` — unless
    it only checks (`--check`, `--dry-run`, `--stat`…), which writes nothing; `--apply` beside
    one of those (`git apply --stat --apply`) really applies."""
    if not words or (any(w in NOT_APPLYING for w in words) and "--apply" not in words):
        return False
    if words[0] == "patch":
        return True
    return words[0] == "git" and git_verb(words)[0] in APPLIERS


def strip_wrappers(words):
    """The command proper: shell keywords (`then git …`, `do git …`, `! git …`, `{ git …`),
    assignments, and process wrappers with their own options (`timeout 30 git …`, `xargs -0 git
    …`, `nice -n 5 git …`, `env FOO=y git …`) come off the front. The fourth review (2026-09-25)
    hid a write on main behind every one of these."""
    while words:
        w = words[0]
        if w in SHELL_KEYWORDS or re.match(r"^\w+=", w):
            words.pop(0)
            continue
        if os.path.basename(w) in WRAPPERS:  # `/usr/bin/env python3 -` too
            w = os.path.basename(w)
            words.pop(0)
            with_arg = WRAPPER_OPT_WITH_ARG.get(w, set())
            while words and words[0].startswith("-") and words[0] != "--":
                if words.pop(0) in with_arg and words:
                    words.pop(0)
            if words and words[0] == "--":
                words.pop(0)
            if w == "timeout" and words and re.match(r"^\d+(?:\.\d+)?[smhd]?$", words[0]):
                words.pop(0)
            continue
        break
    return words


def simple_commands(command, heredocs_stripped=False, preserve_shell_parses=False):
    """Every simple command in `command`, in order, as (words, writes a file, a later stage of
    its pipeline applies): words with redirects, keywords and wrappers removed. Knowing the
    pipeline tells `git show <ref>:<p> | git apply` (a carry) from `git show <ref>:<p> | head`
    (a read). A `bash -c '…'` / `sh -c` / `eval` payload is parsed as its own command. A `(` or
    `)` is yielded as a one-word marker, so a caller can scope a `cd` to its subshell.
    With preserve_shell_parses, a parse-only shell keeps its payload inside its own command
    instead of emitting the payload's commands as executions."""
    # heredocs_stripped: the caller removed the bodies by its own, quote-aware reading; a second pass by
    # HEREDOC_RE would take a `<<WORD` in a comment or string, or a `<<END-X` start, as a heredoc never closed
    # and drop every later line (runner_token_cmd; the landing's review round 2)
    for line in (command if heredocs_stripped else strip_heredocs(command)).split("\n"):
        units, current = [], []
        for t in tokenize(line):
            if t in OPERATORS:
                units.append(current)
                current = []
                if t in ("(", ")"):
                    units.append(t)
            else:
                current.append(t)
        units.append(current)
        for unit in units:
            if unit in ("(", ")"):
                yield [unit], False, False
                continue
            stages, stage = [], []
            for t in unit:
                if t == "|":
                    stages.append(stage)
                    stage = []
                else:
                    stage.append(t)
            stages.append(stage)
            parsed = []
            for stage in stages:
                words, sink, i = [], False, 0
                while i < len(stage):
                    t = stage[i]
                    if t in REDIRECTS:
                        target = stage[i + 1] if i + 1 < len(stage) else ""
                        sink |= t in TO_FILE and target not in ("", "/dev/null")
                        i += 2
                        continue
                    words.append(t)
                    i += 1
                parsed.append((strip_wrappers(words), sink))
            for n, (words, sink) in enumerate(parsed):
                if words and os.path.basename(words[0]) in SHELLS:
                    # `bash -c '…'`, `bash -lc`, `sh -xc`: the payload is the first word after
                    # an option cluster holding `c` — SHELL_C_CLUSTER_RE: a long option that holds a `c`
                    # (`--noexec`, `--norc`, `--rcfile`) is no cluster (ci-line-every-repo's review)
                    i = next((k for k, w in enumerate(words[1:], 1) if SHELL_C_CLUSTER_RE.match(w)), None)
                    if i is not None and i + 1 < len(words):
                        parse_only = preserve_shell_parses and shell_parse_only(words[1:i + 1])
                        if not parse_only:
                            yield from simple_commands(words[i + 1], preserve_shell_parses=preserve_shell_parses)
                            continue
                if words and words[0] == "eval":
                    yield from simple_commands(" ".join(words[1:]), preserve_shell_parses=preserve_shell_parses)
                    continue
                yield words, sink, any(is_applier(w) for w, _ in parsed[n + 1:])


def git_verb(tokens):
    """(verb, its args, [-C dirs in order]) for a `git …` token list, global options consumed.
    `-C a -C b` is applied in sequence by git, `b` relative to `a`."""
    i, cdirs = 1, []
    while i < len(tokens) and tokens[i].startswith("-"):
        opt = tokens[i]
        if opt in GIT_OPT_WITH_ARG:
            if opt == "-C" and i + 1 < len(tokens):
                cdirs.append(tokens[i + 1])
            i += 2
        else:
            i += 1
    return (tokens[i] if i < len(tokens) else None), tokens[i + 1:], cdirs


def positionals(args, with_arg=VERB_OPT_WITH_ARG):
    """Non-option arguments, an option's own argument skipped; None if the command is one of
    the shapes that never carry (a branch creation, --continue, --ours/--theirs)."""
    result, i = [], 0
    while i < len(args):
        a = args[i]
        if a in NOT_A_CARRY:
            return None
        if a == "--":
            result.extend(args[i + 1:])
            break
        if a in with_arg:
            i += 2
            continue
        if a.startswith("-"):
            i += 1
            continue
        result.append(a)
        i += 1
    return result


def no_lookup(path: "str | os.PathLike") -> bool:
    """True when `path` lies under the NAS root, the config dir's `lighthouse/nas`: the hook judges it by
    its text and never stats, resolves or runs git there. On 2026-10-11 one wedged share left every lookup into it
    asleep in the kernel and the session waiting on its hooks (the home repo's NAS-hang record, its D1 A). The rule
    is the core's hooks/nolookup.py, which lighthouse's secrets_guard shares. The NAS holds no checkout of the
    workflow's, so such a path is judged as one outside every checkout (on_nas). True too for a path that only passes
    through the root on the way (`<root>/x/../../y`), and for one past a link loop, near the root or not, where the
    walk's text differs from the typed one: nas_form() gives the text the hook may look up instead."""
    return nas_look(path) != os.fspath(path)


def walks() -> bool:
    """Whether the core has the walk (nolookup.land). On an older one the hook runs the lines it had before."""
    return hasattr(nolookup, "land")


def _joined(path: "str | os.PathLike") -> str:
    """`path` for the core's walk: a relative one from the hook's folder, where a lookup would take it from."""
    p = os.fspath(path)
    return p if not p or os.path.isabs(os.path.expanduser(p)) else os.path.join(os.getcwd(), p)


def nas_look(path: "str | os.PathLike") -> "str | None":
    """The text the hook may look up for `path`, None where a lookup would meet the NAS root: the core's walk, or an
    older core's `under` and `fold`."""
    p = os.fspath(path)
    if walks():
        look = nolookup.walk(_joined(p))[0]
        return p if look == _joined(p) else look
    return p if nolookup is None or not nolookup.under(p) else nolookup.fold(p, os.path.realpath)


def on_nas(path: "str | os.PathLike") -> bool:
    """True when `path` ends under the NAS root, so in no checkout. No text to look up is not that yet: past a link loop
    that runs through the root, the text left may lie in a checkout off it."""
    return nolookup.land(_joined(path))[1] if walks() else nas_look(path) is None


def nas_form(path: "str | os.PathLike") -> "str | os.PathLike | None":
    """`path` as the hook may look it up: itself off the NAS root; where it only passes through the root on the way, the
    folder it comes out in and what stood after it, so the lookup never walks the share and a link before or after a
    passage still resolves; None where a lookup would meet the root, and the path is judged by its text alone
    (real_text; on_nas says whether it ends there)."""
    look = nas_look(path)
    if look is None or look == os.fspath(path):
        return None if look is None else path
    return Path(look) if isinstance(path, Path) else look


def real_text(path: "str | os.PathLike", folder: bool = False) -> str:
    """The real path, or under the NAS root the text the path lands in, in the root's one spelling: the same for a path
    and for the folder it is judged against, however either reaches the root. A link under the root is never followed,
    and past a link loop it is the text left. On an older core (walks): the typed text, folded, for a path under the root,
    and for a `folder` the path is judged against its real path."""
    if walks():
        return nolookup.land(_joined(path))[0]
    look = path if folder else nas_form(path)
    return os.path.normpath(path) if look is None else os.path.realpath(look)


# whitelisted()'s answer for a shape whose folder lies under the NAS root: every step is git there, in no checkout of
# the workflow's, so the step is allowed and nothing is claimed or recorded (no_lookup)
NAS_SHAPE = ("nas", [])


def resolve_dir(base_root, path):
    """The directory `path` names from `base_root`, or None when it cannot be known here — a
    `$VAR` or backtick, `cd` with no argument, `cd -`, a path that does not exist, a symlink
    loop, a folder under the NAS root (no_lookup). The caller then judges by the session's own
    checkout, as the hook always did."""
    if not path or UNRESOLVABLE_RE.search(path):
        return None
    p = Path(os.path.expanduser(path))
    if not p.is_absolute():
        p = Path(base_root) / p
    p = nas_form(p)
    if p is None:
        return None
    try:
        p = p.resolve()
    except (OSError, RuntimeError):  # 3.9 raises RuntimeError on a symlink loop
        return None
    return p if p.is_dir() else None


def at(ctx, path, fallback):
    """A context for `path` as written in the command, relative to ctx's checkout; `fallback`
    (the session's) when the path cannot be resolved. A `cd` that ends under the NAS root cannot be known to have worked,
    so it stays the session's too, with the folders the shell may stand in (`away`): a relative word after it (`..`, `-`,
    `-P <dir>`, `<dir>`) may lead back into the checkout, and only an absolute one is read afresh."""
    expanded = os.path.expanduser(path)
    if ctx.away and not os.path.isabs(expanded):
        home, failed, stood, there, text = ctx.away
        real, text = os.path.join(there, expanded), os.path.normpath(os.path.join(text, expanded))
        ctx = copy.copy(ctx)
        ctx.away = [home, str(resolve_dir(failed, path) or home), str(resolve_dir(stood, path) or stood),
                    *(str(resolve_dir(home, d) or (d if on_nas(d) else home)) for d in (real, text))]
        return ctx
    p = resolve_dir(ctx.root, path)
    if p is not None:
        return CarryContext(p)
    there = os.path.join(str(ctx.root), expanded)
    if walks() and path and not UNRESOLVABLE_RE.search(path) and on_nas(there):
        fallback, home = copy.copy(fallback), str(fallback.root)
        # the session's folder; then where each reading of the words after it stands: a `cd` that leads nowhere falls back
        # to the session's folder (the hook's reading before the walk), or leaves the shell where it stood, for a second
        # such `cd` where it stood before the first (not where the first may have led); or this one worked, and a `..` goes by the real folder, or by the text as the shell's own does
        fallback.away = [home, home, ctx.away[2] if ctx.away else str(ctx.root), there, os.path.normpath(there)]
    return fallback


def carry_sources(command, root, default=None):
    """{git dir: [(kind, commit, branch), …]} for what `command` takes from other claude/*
    branches, per checkout it acts in (a leading `cd X &&` or `git -C X` moves the checkout).
    Kinds: `merge`/`rebase` take a whole branch; `checkout`, `restore`, `cherry-pick`, `cp` and
    `apply` take part of one. `default` is (branch, gitdir) for `root` when the caller already
    knows them. Detection only — nothing is written here."""
    if not CARRY_PRECHECK_RE.search(command):
        return {}
    ctx, found = CarryContext(root, *(default or ())), {}

    def note(context, kind, hits):
        # No branch filter here: a carry INTO main is detected too, so the gate can deny it.
        # Whether anything is recorded is the allow path's decision (main()).
        if not hits:
            return
        bucket = found.setdefault(context.gitdir, [])
        for sha, name in hits:
            if name not in context.own and (kind, sha, name) not in bucket:
                bucket.append((kind, sha, name))

    def refs_in(context, kind, args):
        for a in positionals(args) or []:
            for part in re.split(r"\.\.\.?", a):
                if part:
                    note(context, kind, context.resolve(part))

    session_ctx, stack, dirs = ctx, [], []
    for words, sink, applies in simple_commands(command):
        if not words:
            continue
        if words == ["("]:  # a subshell's cd ends at its `)`
            stack.append(ctx)
            continue
        if words == [")"]:
            ctx = stack.pop() if stack else ctx
            continue
        if words[0] in ("cd", "pushd"):
            if words[0] == "pushd":
                dirs.append(ctx)
            ctx = at(ctx, words[1] if len(words) > 1 else "", session_ctx)
            continue
        if words[0] == "popd":
            ctx = dirs.pop() if dirs else session_ctx
            continue
        if words[0] != "git":
            if words[0] in COPY_CMDS or sink:
                for t in words[1:]:
                    hit = ctx.worktree_hit(t)
                    if hit:
                        note(ctx, "cp", [hit])
            continue
        verb, args, cdirs = git_verb(words)
        here = ctx
        for d in cdirs:
            here = at(here, d, session_ctx)
        cdir = str(here.root) if cdirs else None
        if verb == "checkout":
            pos = positionals(args)
            if pos and len(pos) >= 2:  # `checkout <ref> [--] <path…>`; a lone arg is a switch
                note(here, "checkout", here.resolve(pos[0]))
        elif verb == "restore":
            for i, a in enumerate(args):
                if a.startswith("--source="):
                    note(here, "restore", here.resolve(a[len("--source="):]))
                elif a in ("--source", "-s") and i + 1 < len(args):
                    note(here, "restore", here.resolve(args[i + 1]))
        elif verb == "cherry-pick":
            refs_in(here, "cherry-pick", args)
        elif verb in ("merge", "pull"):
            refs_in(here, "rebase" if verb == "pull" and "--rebase" in args else "merge", args)
        elif verb == "rebase":
            refs_in(here, "rebase", args)
            if "--onto" in args and args.index("--onto") + 1 < len(args):
                note(here, "rebase", here.resolve(args[args.index("--onto") + 1]))
        elif verb in ("show", "diff", "format-patch", "log") and applies:
            refs_in(here, "apply", args)  # `git show <ref>:<p> | git apply`: a read that writes
        if cdir and (applies or sink):
            # `git -C ../other diff … | git apply` / `git -C ../other show HEAD:x > x`: the
            # content comes from the sibling worktree -C names, into this checkout
            if ctx.away and here.away:   # each reading of the `-C` from its own reading of the `cd` before it
                hits = list(map(ctx._hit_from, ctx.away, here.away))
            else:
                hits = list(map(ctx.worktree_hit, dict.fromkeys(here.away or [cdir])))
            if ctx.away:   # and the whole `-C` from each folder the shell may stand in, the session's own among them
                chain = os.path.join(*map(os.path.expanduser, cdirs))
                hits += [ctx._hit_from(d, chain) for d in dict.fromkeys(ctx.away)]
            hit = next(filter(None, hits), None)
            if hit:
                note(ctx, "apply", [hit])
    return found


def record_carries(gitdir, records):
    """Append the (kind, commit, branch) records this worktree's file lacks; returns them."""
    if not records or VENDOR:
        return []
    path = Path(gitdir) / "claude" / CARRIES_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    have = [l.strip() for l in path.read_text().splitlines() if l.strip()] if path.exists() else []
    new = [f"{k} {s} {b}" for k, s, b in records if f"{k} {s} {b}" not in have]
    if new:
        path.write_text("".join(f"{l}\n" for l in have + new))
    return [tuple(l.split()) for l in new]


# ---- the lock -------------------------------------------------------------------------

read_owner = common.read_owner if common else None  # the lock's format lives in common.py, shared with bin/pickup


def claim(state, session, branch, withdraw=False):
    """Take or refresh the lock. A hand-over this session declared (`pickup next`, D7 of
    docs/subagent-cache-2026-10-04.md) survives its own writes and Stop commit — that turn's
    end commits after the tab opens, and dropping the mark there would lock the new tab out —
    and is withdrawn only by `withdraw`: a new prompt here means the owner came back to this one."""
    if VENDOR:
        return True  # another CLI's call takes no lock (VENDOR)
    # Re-read, never trust the read at hook start: since a hand-over lets another session in,
    # it may have taken the lock while this hook committed — writing over it would lock that
    # tab out and hand this one back a checkout it gave away (review 2026-10-05).
    with common.owner_locked(state):
        old = read_owner(state)
        if held_by_other(old, session):
            return False
        keep = not withdraw and old and old.get("session") == session and old.get("handover")
        common.write_owner(state, session, branch, handover=old["handover"] if keep else None,
                           handover_by=old.get("handover_by") if keep else None, locked=True)
        return True


def held_by_other(owner, session):
    """A handed-over lock holds nobody out: the next session's first write takes it. Another CLI's
    call is held out by none (VENDOR)."""
    return not VENDOR and bool(owner and owner.get("session") != session and not owner.get("handover")
                and time.time() - owner.get("seen", 0) < OWNER_TTL)


def took_from(owner):
    """Whom a write took the lock from, for its 🔒 note."""
    sid = owner["session"][:8]
    return f"session {sid}, which handed it over" if owner.get("handover") else f"idle session {sid}"


def is_write(tool, tool_input, toplevel, branch, merging):
    """Edit/Write/NotebookEdit into this checkout. `branch`/`merging` only ever narrow the
    main-checkout gate — on every other branch they're inert. Bash is judged per simple
    by judge_bash(): the baseline against the session's checkout, or the one whitelisted shape."""
    if tool not in WRITE_TOOLS:
        return False
    path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    p = os.path.expanduser(path) or "."
    if on_nas(p):
        return False   # under the NAS root: outside every checkout, never resolved
    try:  # the scratchpad, auto-memory etc. live outside the checkout and stay writable
        Path(real_text(p)).relative_to(toplevel)   # past a link loop its text: Path.resolve() raises there up to 3.12
    except ValueError:
        return False
    return not (branch == MAIN and merging)  # conflict-resolution edit mid-merge


# ---- Bash: the baseline judgement, plus ONE whitelisted shape (D4, narrowed 2026-09-25) ------
#
# The baseline — the hook's rule since 2026-09-15 — reads the raw command text: any `git <verb>`
# anywhere (FLOOR_RE), or the repo's live-write regex, is a write against the SESSION's checkout,
# denied on main (bar launching) and under another session's lock. Two rounds of per-target
# walking — judge each simple command by the checkout a `cd`/`-C` names — each left a way to
# hide a write from the walk (a subshell, a keyword, a wrapper, `$(…)`, a heredoc, GIT_DIR), so
# The owner narrowed D4 to ONE whitelisted shape (fifth review, 2026-09-25): the WHOLE command is
# `cd <X> && git <verb> <args>` (one or more such git steps, or one live-script step) or
# `git -C <X> <verb> <args>`, where X is a literal existing path — a claude/* worktree of an
# opted-in repo whose lock is free or ours, or an un-opted / no-workflow repo — and no part
# holds a separator (a newline inside closed quotes is text, not one), an expansion, a heredoc, a git-dir override, `-c`, or a second `git`
# (one inside a plain path, `rules/git-x.md`, is a name: git_count). One hidden behind an `&&` in quotes
# is judged by both checkouts, X and the session's (and_in_quotes), never by the folder a `cd` in the quotes
# names: from a worktree a write into the primary still passes that way, as it does with no `cd` in front.
# Only then is the write judged against X (its lock claimed, carries recorded there).
# Since D8 (same day) X may also be an opted-in checkout on its main, which makes the shape
# DENY what the baseline allowed from a worktree (`cd <primary> && git commit`); launching there
# stays allowed. Everything else is the baseline, exactly — never waived by a verb count or a walk.
MUTATING_VERBS = {"commit", "switch", "checkout", "reset", "merge", "rebase", "stash", "add", "rm",
                  "mv", "restore", "cherry-pick", "revert", "apply", "am", "pull"}
MERGE_RESOLVE_VERBS = {"add", "commit", "checkout", "reset", "restore", "rm"}
# The baseline's regex; `(?![\w-])` so `merge-tree` / `merge-base` are the reads they are while
# `git commit)`, `git add;`, `git add|`, a quote or a backtick after the verb still count (sixth
# review: `(?=\s|$)` had dropped those endings the baseline caught).
FLOOR_RE = re.compile(GIT_PREFIX + r"(commit|switch|checkout|reset|merge|rebase|stash|add|rm|mv"
                      r"|restore|cherry-pick|revert|apply|am|pull)(?![\w-])")
PULL_FF_RE = re.compile(GIT_PREFIX + r"pull\b[^;&|\n]*--ff-only")  # --ff-only on the pull's own args
STEP_END_RE = re.compile(r"[;&|\n]")  # where one git step's own arguments end, for PULL_FF_RE
# Nothing of this may appear in a whitelisted command's parts (split on `&&`): separators, an
# expansion, a heredoc, a git-dir override, `-c`. Anything so shaped is the baseline's. A newline
# inside quotes the whole command closes (a multi-line `-m`) is folded to a space first
# (`_fold_shape_quoted_newlines`); any other newline is still a separator.
FORBIDDEN_IN_SHAPE_RE = re.compile(r"[;|&\n`]|\$\(|<<|GIT_DIR|GIT_WORK_TREE|GIT_COMMON_DIR|--git-dir|--work-tree|--config-env|\s-c\s")
GIT_WORD_RE = re.compile(r"\bgit\b")
# One shell word as typed, its quotes kept: `-x"git add"` is one word. A quote that never closes takes the rest.
RAW_WORD_RE = re.compile(r"""(?:"(?:\\.|[^"\\])*"|'[^']*'|\\.|[^\s"'\\])+|["'\\].*""", re.ASCII | re.DOTALL)
# A word that is only a path: plain characters, bare or in one pair of quotes, no option. Not one that may be a
# program (its last part `git-…` with no extension, or ending in the word: `rebase --exec` runs `/x/git-commit`,
# `foreach` `/x/git` or `x-git commit`), nor one through a bare repo (`x.git`: `-C` there has no checkout to judge,
# while `x/.git` is judged by x, as after a `cd`).
PATH_WORD_RE = re.compile(r"""(["']?)
    (?!(?:[\w~/.-]*/)?git-[\w-]*\1\Z)
    (?![\w~/.-]*(?<!\.)\bgit\1\Z)
    (?![\w~/.-]*[\w~.-]\.git(?:/|\1\Z))
    [\w~/.][\w~/.-]*\1""", re.ASCII | re.VERBOSE)
# An unquoted `<` or `>`: the shell opens that file from the session's folder, whatever `-C` names.
REDIRECT_RE = re.compile(r"""(?:"(?:\\.|[^"\\])*"|'[^']*'|\\.|[^"'\\<>])*[<>]""", re.DOTALL)
# A tree or file named like a git command (`git --attr-source commit status`): the hook took the name for the verb until
# it learnt these options, and denied. Refused outright, as is one that starts like an option, so that learning them
# lifted no denial. (`--config-env branch.x=VAR` is a setting's name.) Only behind a `git`: a grep may name the option.
VERB_AS_ARG_RE = re.compile(
    GIT_PREFIX + r"(--(?:attr-source|shallow-file|config-env(?!\s+[\"']?[\w-]+[.=]))\s+[\"']?(?:-|(?:"
    + "|".join(sorted(MUTATING_VERBS | {"push", "branch", "update-ref", "worktree"})) + r")(?![\w-])))")
VERB_AS_ARG_REASON = ("⛔ `%s` names a tree or a file like a git command or an option, and this hook will not guess which "
                      "it is. Name it another way: a sha, `refs/heads/<name>` or `./<file>`.")
# What and_in_quotes reads: a quoted string (`$'…'` escapes its quotes; `$$'…'` is the pid and a plain string), an
# escaped character, a `#` that starts a comment, a quote that never closes. Everything else is stepped over.
QUOTING_RE = re.compile(r"""(?P<text>\$'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|'[^']*')|\$\$|\\."""
                        r"""|(?P<comment>(?:\A|[ \t\n;&|()<>])\#)|(?P<open>["'])""", re.DOTALL)
QUOTED_AND_HINT = ("\n(An `&&` inside quotes with a git after it may be a second git command, so this checkout has to allow "
                   "the write too. If it is only a commit message, put it in a file: `git commit -F <file>`.)")
# Deleting a claude/* branch, or any worktree, is never an agent's act (the owner's D1, 2026-09-25):
# a branch proved launched is archived by sync.py at session start and pruned a week later
# (coding-on-workflow D4–D6, 2026-09-26), and a merged branch goes by itself — GitHub deletes the
# PR's head, sync.py archives the local copy. Only the push half was denied before; a /finish
# report or bin/pr output put a delete command in the model's context and prose was the only
# thing stopping it.
DELETE_FLAG_RE = re.compile(r"^-[a-zA-Z]*[dD][a-zA-Z]*$")  # -d, -D, -Dr, -fd …; never --long
UNREADABLE_NAME_RE = re.compile(r"[$`{}*?\[]")  # an expansion or a glob: whatever it names, unknown here
CLAUDE_ANY_RE = re.compile(r"^(?:refs/heads/|refs/remotes/)?(?:origin/)?claude/")
# The raw-text floor under deletion_in(), for what the tokenizer cannot read: a shell inside the
# shell (`bash -c`, `eval`, `$(…)`, a backtick, a heredoc). It acts only when such a marker is
# present, per span (never across `;`, `&`, `|` or a newline), after the arguments of `commit -m`
# / `-F` and grep patterns are blanked — so `grep -rn 'branch -D claude/' rules` and a commit
# message quoting the rule stay ordinary work (sixth review). A real delete flag or verb AND
# `claude/`, or a path that ENDS at the worktree machinery — worktree_part()'s shapes as text:
# the worktrees directory, a worktree, a worktree's `.git` — or climbs out of a worktree through
# `..`, which text cannot resolve. A file deeper inside a worktree is ordinary work (2026-09-28;
# the reason is at worktree_part). Unlike deletion_in(), the text cannot tell `mv`'s destination
# from its sources, so moving a file INTO a worktree is refused here: a false deny, never a miss.
SHELL_IN_SHELL_RE = re.compile(r"\b(?:bash|sh|zsh|dash|ksh)\s+-\w*c\b|\beval\b|\$\(|`|<<")
BLANK_ARGS_RE = re.compile(r"(?:\s(?:-m|-F|--grep|-e|--regexp)[=\s]+|\b(?:grep|rg|egrep|ag)\s+(?:-\S+\s+)*)"
                           r"(?:'[^']*'|\"[^\"]*\"|\S+)")
RAW_WORKTREE_END = (r"(?:\.claude/worktrees(?:/[^/\s'\"`;|&)]+(?:/\.git)?)?/?(?=[\s'\"`;|&)]|$)"
                    r"|\.claude/worktrees/[^\s'\"`;|&)]*/\.\.(?=[/\s'\"`;|&)]|$))")
RAW_DELETE_RE = re.compile(
    r"\bbranch\b[^\n;|&]*?\s(?:-[a-zA-Z]*[dD][a-zA-Z]*|--del\w*)\b[^\n;|&]*claude/"
    r"|\bupdate-ref\b[^\n;|&]*?(?:\s-d\b|--stdin)[^\n;|&]*claude/"
    r"|\bworktree\s+remove\b"
    rf"|\b(?:rm|mv)\b[^\n;|&]*{RAW_WORKTREE_END}"
    rf"|\bfind\b[^\n;|&]*{RAW_WORKTREE_END}[^\n;|&]*\s-delete\b")
DELETE_REASON = (
    "⛔ Deleting a claude/* branch or a worktree is never an agent's act (D1, 2026-09-25). A branch "
    "proved launched is archived by the session-start hook and pruned a week later; a probably-launched "
    "one is the owner's to review (`pickup review`); a merged branch goes by itself — GitHub deletes the "
    "PR's head on merge and sync.py archives the local copy at the next session start. The one exception is /finish leaving its worktree "
    "with the ExitWorktree tool, which removes the worktree and its branch. Don't retry or work "
    "around this; if the branch is in the way, say so in the report.")
# the flags of `gh pr close` and `gh pr merge` that take a value, and the `=` values that turn a bool off
GH_VALUE_SHORT = "cRbFtA"
GH_VALUE_LONG = frozenset(("--comment", "--repo", "--body", "--body-file", "--subject", "--author-email",
                           "--match-head-commit"))
GH_OFF = frozenset(("false", "False", "FALSE", "f", "F", "0"))


def gh_branch_delete(words: list) -> "str | None":
    """What `gh pr close|merge` with -d or --delete-branch deletes, for the refusal, or None: the WORDS of one call, as
    gh's flag library reads them (`-cd` is the comment "d"; the last of two wins)."""
    verb, hit, rest = [], False, list(words[1:])
    while rest:
        w = rest.pop(0)
        if w == "--":
            break
        if w.startswith("--"):
            flag, eq, val = w.partition("=")
            if flag == "--delete-branch":
                hit = not (eq and val in GH_OFF)
            elif flag in GH_VALUE_LONG and not eq:
                rest = rest[1:]
        elif w.startswith("-"):
            for i, letter in enumerate(w[1:], 2):
                if letter in GH_VALUE_SHORT:
                    rest = rest if w[i:] else rest[1:]
                    break
                if letter == "d":
                    hit = not (w[i:i + 1] == "=" and w[i + 1:] in GH_OFF)
                if w[i:i + 1] == "=":
                    break
        else:
            verb.append(w)
    if not hit or verb[:2] not in (["pr", "close"], ["pr", "merge"]):
        return None
    return f"gh pr {verb[1]} --delete-branch deletes the pull request's branch; without the flag this hook passes it"


def gh_deletion(command: str) -> "str | None":
    """The first gh_branch_delete() among the calls COMMAND's words show, or None. The words are outline_commands()'s, which
    keeps a quoted text whole; this guard reads no shell text of its own. That is its settled limit
    (docs/pr-rerun-close-2026-12-14.md, D1-C), and the gh gate's to close: not seen is a call inside a quoted `"$(…)"` or
    backticks; in a heredoc, a here-string or a pipe fed to a shell; in a script file; in an `ssh`, `trap` or `find -exec`
    text; behind `f() {`, `coproc`, `timeout "$T"` or an `xargs` or `timeout` option strip_wrappers() does not know; with -d in a variable or as `$'-d'`; in a command outline_commands() cannot
    read; or in any other form the doc's first column does not name."""
    if "gh" not in command or not re.search("close|merge", command):
        return None
    try:
        return next(filter(None, (gh_branch_delete(words) for words in outline_commands(command)
                                  if os.path.basename(words[0]) in ("gh", OWNER_GH))), None)
    except (ValueError, RecursionError):   # a quote that never closes, a line too long to read in time
        return None


def worktree_part(path):
    """What of the worktree machinery a normalized `path` is, or None: `.claude` itself, the
    `.claude/worktrees` directory, a worktree (`.claude/worktrees/<name>`, a glob for the name
    counting), or a worktree's `.git` file — removing it orphans the worktree as surely as
    removing the folder. Anything deeper, a file or a folder inside a worktree, is ordinary work.
    2026-09-28: `rm <…>/.claude/worktrees/tidy/scripts/archive.py`, a file the
    session had made in its own worktree, was denied as "rm of a worktree directory" — the test
    was `".claude/worktrees" in p`, true at any depth."""
    parts = path.split("/")
    if parts[-1] == ".claude":
        return ".claude"
    for i in range(len(parts) - 1):
        if parts[i] == ".claude" and parts[i + 1] == "worktrees":
            tail = parts[i + 2:]
            if not tail:
                return "the worktrees directory"
            if len(tail) == 1:
                return "a worktree"
            if tail[1:] == [".git"]:
                return "a worktree's .git file"
    return None


def deletion_in(command):
    """What the first claude/* branch or worktree deletion in `command` is, or None:
    `git branch -D/-d/--delete <claude/…>` (or a name the hook cannot read — `"$B"`, a brace or
    glob, none at all), `git branch -m claude/x <off claude/>`, `git update-ref -d` of one,
    `update-ref --stdin` fed a delete of one, `git worktree remove <any path>`, `rm`/`mv` of a
    worktree, the worktrees directory, `.claude` itself or a worktree's `.git`, `find … -delete`
    from one — through `cd X &&`, `git -C X`, loops, `xargs`, `timeout`, `bash -c`,
    `/usr/bin/git` alike (fourth and fifth reviews, 2026-09-25). A file inside a worktree is not
    one of them (2026-09-28). `gh pr close|merge -d` is one (gh_deletion)."""
    lowered = command.lower()
    here = "."  # the cwd as the command moves it: `cd .claude && rm -rf worktrees/b`
    for words, _, _ in simple_commands(command):
        if not words:
            continue
        name = os.path.basename(words[0])
        if name in ("cd", "pushd") and len(words) > 1:
            here = os.path.normpath(os.path.join(here, os.path.expanduser(words[1])))
            continue
        if name in ("rm", "mv", "find"):
            # The worktree machinery (worktree_part), never a file inside a worktree; a file
            # elsewhere under .claude — settings, an agent — is ordinary work too. `find` counts
            # only with -delete on such a path (sixth review). `mv`'s last word is where things
            # go, not what goes (2026-09-28): moving a file INTO a worktree is ordinary work,
            # overwriting a worktree's `.git` is not. `-t DIR` names the destination first, so
            # then every word is judged as a source — a false deny, never a miss.
            paths = [os.path.normpath(os.path.join(here, w)) for w in words[1:] if not w.startswith("-")]
            dest = None
            target_first = any(w.startswith("--t") or (w.startswith("-") and not w.startswith("--") and "t" in w)
                               for w in words[1:])
            if name == "mv" and len(paths) > 1 and not target_first:
                dest, paths = paths[-1], paths[:-1]
            what = next((k for k in map(worktree_part, paths) if k), None)
            if what is None and dest is not None and worktree_part(dest) == "a worktree's .git file":
                what = "a worktree's .git file"
            if what and (name != "find" or "-delete" in words):
                return f"{name} of {what}"
            continue
        if name != "git":
            continue
        verb, args, _ = git_verb(words)
        if verb == "branch":
            names = [a for a in args if not a.startswith("-")]
            unreadable = [a for a in names if UNREADABLE_NAME_RE.search(a)]
            if any(DELETE_FLAG_RE.match(a) or (len(a) >= 5 and "--delete".startswith(a)) for a in args):
                hits = [a for a in names if CLAUDE_ANY_RE.match(a)] + unreadable
                if hits or not names:  # no name at all: it comes on stdin (xargs) — unreadable here
                    return f"git branch -D {hits[0] if hits else '<a name this hook cannot read>'}"
            if any(a in ("-m", "-M", "--move") for a in args) and len(names) >= 2 \
                    and CLAUDE_ANY_RE.match(names[0]) and not CLAUDE_ANY_RE.match(names[1]):
                return f"git branch -m {names[0]} off claude/"
        elif verb == "update-ref":
            if "-d" in args:
                names = [a for a in args if not a.startswith("-")]
                hits = [a for a in names if CLAUDE_ANY_RE.match(a) or UNREADABLE_NAME_RE.search(a)]
                if hits or not names:
                    return f"git update-ref -d {hits[0] if hits else '<a ref this hook cannot read>'}"
            if "--stdin" in args and "delete" in lowered and "claude/" in lowered:
                return "git update-ref --stdin deleting a claude/ ref"
        elif verb == "worktree" and args and args[0] == "remove":
            return "git worktree remove"
    if SHELL_IN_SHELL_RE.search(command) and RAW_DELETE_RE.search(BLANK_ARGS_RE.sub(" ", command)):
        return "a deletion inside a shell the hook cannot read (bash -c, eval, $(…), a heredoc)"
    return gh_deletion(command)


class Target(CarryContext):
    """A checkout a command writes to, with what the gates need: its opt-in, its main, its
    lock, whether a merge is in progress. Lazy, like CarryContext."""

    def __init__(self, root, branch=None, gitdir=None, workflow=None):
        super().__init__(root, branch, gitdir)
        self._wf, self._common = workflow, None

    @property
    def common(self):
        """The primary checkout's top level, from inside any of its worktrees, or None."""
        if self._common is None:
            c = self.run("rev-parse", "--path-format=absolute", "--git-common-dir")
            self._common = Path(c).parent.resolve() if c.endswith("/.git") else False
        return self._common or None

    @property
    def workflow(self):
        if self._wf is None:
            self._wf = load_workflow_at(self.toplevel, self.common) or False
        return self._wf or None

    @property
    def main(self):
        return (self.workflow or {}).get("main") or "main"

    @property
    def live_re(self):
        rx = (self.workflow or {}).get("live_write_regex")
        return re.compile(rx) if rx else None

    @property
    def state(self):
        return self.gitdir / "claude"

    @property
    def owner(self):
        return read_owner(self.state)

    def locked_out(self, session):
        return held_by_other(self.owner, session)

    @property
    def moved(self):
        """The /move marker (common.MOVED_FILE): the branch went on elsewhere — no writes here."""
        return common.moved(self.state)

    @property
    def merging(self):
        return (self.gitdir / "MERGE_HEAD").exists()


def push_marker(pdir):
    """The /move marker of pdir's checkout, read three ways for the push guard alone: (marker, None)
    when there, (None, None) when absent, (None, why) when it cannot be read or its place resolved.
    common.moved() reads the third as no marker, right for a write (never a stuck worktree over a bad
    file) and wrong for a push: a --force-with-lease from a moved worktree would rewind the tip the
    branch went on with, so the guard denies on it (docs/code-quality-2026-11-09.md S1). A failure to find
    the git dir (a git call that timed out, a folder that raises) is no marker's fault: it raises, and the
    caller denies it with the retry-once text (the S1-S3 landing review). A git dir git could not find at all
    falls back to `<checkout>/.git`, a worktree's file, so the read meets NotADirectoryError: no marker, as on
    main, and git refuses that push itself (the landing's second review)."""
    f = Path(Target(pdir).state) / common.MOVED_FILE
    try:
        text = f.read_text()
    except (FileNotFoundError, NotADirectoryError):
        return None, None
    except (OSError, ValueError) as e:   # ValueError: UnicodeDecodeError on a binary file
        return None, f"{f} cannot be read ({type(e).__name__}: {e})"
    try:
        m = json.loads(text)
    except (ValueError, RecursionError) as e:   # RecursionError: a marker nested past the decoder's depth
        return None, f"{f} is not JSON ({type(e).__name__}: {e})"
    if not isinstance(m, dict):
        return None, f"{f} holds no JSON object"
    return m, None


def _fold_shape_quoted_newlines(text: str) -> "str | None":
    """Replace literal newlines inside properly closed single- or double-quoted strings with spaces,
    returning None on an unclosed quote, double-quoted backslash-newline line continuation,
    parameter expansion (`${...}`) or arithmetic (`$[...]`) outside single quotes, ANSI-C/locale
    quoting (`$'...'`, `$"..."`), or any unquoted `#` (an escaped blank or a `\\v` before it makes
    bash read a word where a comment looks likely). The output keeps the input's length. Unquoted
    newlines stay as `\\n` so FORBIDDEN_IN_SHAPE_RE still rejects multi-command lines."""
    out = []
    i, n, quote = 0, len(text), None
    while i < n:
        ch = text[i]
        if quote == "'":
            if ch == "'":
                quote = None
                out.append(ch)
            elif ch == "\n":
                out.append(" ")
            else:
                out.append(ch)
        elif quote == '"':
            if ch == "\\" and i + 1 < n:
                if text[i + 1] == "\n":
                    return None  # line continuation can split $( or --work-tree across lines
                out.append(ch)
                out.append(text[i + 1])
                i += 2
                continue
            if ch == "$" and i + 1 < n and text[i + 1] in ("{", "["):
                return None  # ${...} and $[...] nest quotes and desync flat quote tracking
            if ch == '"':
                quote = None
                out.append(ch)
            elif ch == "\n":
                out.append(" ")
            else:
                out.append(ch)
        else:
            if ch == "\\" and i + 1 < n and text[i + 1] != "\n":
                out.append(ch)
                out.append(text[i + 1])
                i += 2
                continue
            if ch == "$" and i + 1 < n and text[i + 1] in ("{", "[", "'", '"'):
                return None  # ${...}, $[...], $'...' or $"..." has its own quoting/escape rules
            if ch in ("'", '"'):
                quote = ch
                out.append(ch)
            elif ch == "#":
                return None  # whether bash starts a comment here depends on word state the fold does not keep
            else:
                out.append(ch)
        i += 1
    if quote is not None:
        return None
    return "".join(out)


def git_count(part: str) -> int:
    """How often `git` stands in `part` where it may be a command. whitelisted() reads one verb, so a second git
    (`rebase --exec "git -C <Y> commit"`, `submodule foreach git …`, `<(git …)`) would be a write nobody judges.
    Only a whole word that is plainly a path is excused: `git add rules/git-x.md` was denied as if it ran git twice.
    In a quoted string of several words every `git` counts, a commit message's too: an `--exec` looks the same.
    Beside a redirect nothing is excused: `git -C <Y> show <ref>:f > rules/git-x.md` writes in the session's checkout."""
    if REDIRECT_RE.match(part):
        return len(GIT_WORD_RE.findall(part))
    return sum(len(GIT_WORD_RE.findall(w)) for w in RAW_WORD_RE.findall(part) if not PATH_WORD_RE.fullmatch(w))


def and_in_quotes(command: str) -> bool:
    """True when whitelisted()'s split on `&&` cuts inside a quoted string, or a quote never closes. Each half then
    shows one git, and `cd <Y> && git rebase --exec "cd <X> && git commit" main` read as two steps in Y. The shape
    is kept, for its denials (D8, Y's lock): judge_bash asks the session's checkout as well. Handing the command to the
    baseline instead would allow `cd <primary> && git commit -m "a && git b"` from a worktree. A comment ends the
    reading: the apostrophe of `# don't` opens nothing."""
    for m in QUOTING_RE.finditer(command):
        if m["comment"]:
            return False
        if m["open"] or "&&" in (m["text"] or ""):
            return True
    return False


def whitelisted(command, cwd):
    """(Target X, [(verb, the step's text)]) when the WHOLE command is one of the two D4
    shapes — `cd <X> && git <verb> <args> [&& git <verb> <args> …]` or `git -C <X> <verb>
    <args>` — with X a literal, existing path that is a claude/* worktree of an opted-in repo
    (attached, or a linked worktree mid-rebase or mid-cherry-pick on one), an un-opted /
    no-workflow repo, or an opted-in checkout on its main. None for anything else: that is the
    baseline's.

    The last kind is the owner's D8 (2026-09-25), the shape's deny side: from a worktree, `cd
    <primary> && git commit` was judged by the session's own checkout and allowed. Judged by X,
    it is a write on X's main — denied, bar launching (a merge, `pull --ff-only`, resolving a
    merge in progress). `pushd`, `(cd …)` and `GIT_DIR=` stay the baseline's, as before."""
    fold = "\n" in command
    if fold:
        # Bash carries quote and comment state across the `&&` split below, so the fold is judged on
        # the whole command first. The fold keeps the text's length, so its `&&` split lines up with
        # the raw parts: a newline it leaves inside a part (unquoted) is a separator, while one
        # beside an `&&` is stripped with the part, as before the fold. A command the fold refuses
        # (a `#`, `${`, an unclosed quote…) is judged as before the fold: its raw parts, where any
        # newline left inside a part is a separator, so D8 and the lock keep every deny they had.
        whole = _fold_shape_quoted_newlines(command.strip())
        if whole is None:
            fold = False
        elif any("\n" in q.strip() for q in whole.split("&&")):
            return None
    parts = [p.strip() for p in command.strip().split("&&")]
    checked_parts = []
    for p in parts:
        if not p:
            return None
        checked = _fold_shape_quoted_newlines(p) if fold and "\n" in p else p
        if checked is None or FORBIDDEN_IN_SHAPE_RE.search(checked):
            return None
        checked_parts.append(checked)
    steps = []
    if parts[0].startswith("cd "):
        if "\n" in parts[0]:
            return None
        try:
            cd_words = shlex.split(parts[0])
        except ValueError:
            return None
        if len(cd_words) != 2 or len(parts) < 2:
            return None
        xpath = cd_words[1]
        for p, cp in zip(parts[1:], checked_parts[1:]):
            words = tokenize(cp)
            if not words:
                return None
            if words[0] != "git" or git_count(p) != 1:
                return None  # D4 is about git writes; a script keeps the baseline (sixth review)
            verb, args, cdirs = git_verb(words)
            if cdirs or verb is None:
                return None
            steps.append((verb, p))
    elif parts[0].startswith("git ") and len(parts) == 1:
        p, cp = parts[0], checked_parts[0]
        if git_count(p) != 1:
            return None
        verb, args, cdirs = git_verb(tokenize(cp))
        if len(cdirs) != 1 or verb is None:
            return None
        if "\n" in p and git_verb(tokenize(p))[2] != cdirs:
            return None  # a newline inside the -C path itself: the folded path is not the folder git runs in
        xpath, steps = cdirs[0], [(verb, p)]
    else:
        return None
    if UNRESOLVABLE_RE.search(xpath):
        return None
    xp = Path(os.path.expanduser(xpath))
    full = xp if xp.is_absolute() else Path(cwd) / xp
    if on_nas(full):
        # `git -C` follows a link before a `..` after it; the shell's `cd` folds that `..` by its text, so
        # `cd <link into the NAS>/../d` lands beside the link, and that folder is judged
        xpath = os.path.normpath(full)
        if parts[0].startswith("git ") or on_nas(xpath):
            return NAS_SHAPE
    xdir = resolve_dir(cwd, xpath)
    if xdir is None:
        return None
    x = Target(xdir)
    if x.workflow is not None and not (x.effective_branch.startswith("claude/") or x.branch == x.main
                                       or (not x.branch and detached_primary(x.toplevel))):
        return None  # an opted-in checkout on some other branch (detached, a person's own): the baseline's
    return x, steps


def decide(target, verb, session, step="", via=None):
    """("allow"|"deny", reason) for one write on `target`; `step` is that write's own text (a
    `git pull`'s arguments, up to the next separator). Not opted in (or marked no-workflow): no
    gate. On its main: only launching — a merge, a `pull --ff-only` (/finish brings the primary
    down after a GitHub merge), or resolving a merge in progress — each verb for itself (D7).
    Under another session's fresh lock: denied. `via` is the session's cwd when the target was
    reached through `cd`/`-C`, so the reason can say so."""
    if target.workflow is None:
        return "allow", None
    if target.branch == target.main:
        if verb == "merge" or (verb == "pull" and PULL_FF_RE.search(step)) \
                or (target.merging and verb in MERGE_RESOLVE_VERBS):
            return "allow", None
        return "deny", worktree_required_reason(target.toplevel, target.main, via)
    if not target.branch and detached_primary(target.toplevel):
        return "deny", pinned_reason(target.toplevel, target.main, via)
    went = target.moved
    if went:
        return "deny", common.moved_reason(went, target.effective_branch)
    if target.locked_out(session):
        return "deny", lock_reason(target.owner, target.toplevel, target.main, target.state)
    return "allow", None


def deny(reason):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


# An interpreter fed inline code — `python3 - <<'EOF'`, `python3 -c`, `node -e`, `perl -pi -e`,
# `cat <<EOF | ruby` — can write any file, and decide() never sees it: strip_heredocs() drops the
# body and the line carries no write verb. On 2026-10-04 one such heredoc rewrote bin/memo-run in
# a worktree another session held, while the Edit after it was refused (lock-script-writes). So
# under another session's lock an inline program is denied without reading it: parsing what a
# script writes is a losing game. Elsewhere it changes nothing, and it never claims a lock — a
# session's `python3 -c 'print(1)'` in a free worktree makes it no writer. A program from a file
# (`python3 scripts/ha.py state x`, `node x.js --help`) or a module (`python3 -m py_compile x.py`,
# `python3 -m json.tool`) stays allowed: a named script is a tool the repo ships, run as a reader
# runs it — tests, `--help`, the read-only probes the lock section of the suite already allows —
# and its writes, if any, are no more the lock's business than a `cp` is (the lock judges git
# verbs and the live regex, not every program). Not covered, like the rest of this hook: code
# reached through a variable or backticks, `sed -i`, `cat > f <<EOF`, a shell fed a heredoc
# (`bash <<EOF`), `find -exec`, a script written first and run by name, bun and deno. Closing
# those means turning the lock into an allowlist of readers — a design question, not this fix.
INTERPRETER_RE = re.compile(r"^(?:python[\d.]*|node|nodejs|ruby[\d.]*|perl[\d.]*)$")
INLINE_STDIN = {"<<", "<<<"}  # a heredoc or here-string feeding the stage
RUNNERS = {"uv", "poetry", "pipx", "pdm", "rye", "hatch"}  # `uv run python -c …` runs python
INLINE_MODULES = {"code", "pdb", "timeit"}  # `python3 -m <it>` runs code it is fed, not a file
STDIN_SCRIPTS = {"-", "/dev/stdin", "/dev/fd/0"}
# long options whose value is the next word when no `=` is attached (review, 2026-10-04:
# `node --input-type module -e …` read `module` as the script)
LONG_WITH_ARG = {"node": {"--require", "--import", "--loader", "--experimental-loader",
                          "--input-type", "--env-file", "--conditions", "--title"},
                 "python": {"--check-hash-based-pycs"}}
# print and exit; so does perl's, ruby's and node's `-v` — python's is verbose and still runs stdin
INFO_OPTS = {"--version", "--help", "-V", "-h"}


def inline_program(words, fed):
    """True when `words` (one simple command, wrappers and redirects off) runs an interpreter
    on inline code: a code option, or its program read from stdin — `-` or /dev/stdin as the
    script, or no script at all while a heredoc, here-string or earlier pipeline stage feeds
    it (`fed`)."""
    if len(words) > 1 and os.path.basename(words[0]) in RUNNERS and words[1] == "run":
        words = words[2:]
        while words and words[0].startswith("-"):
            words = words[1:]
    if not words:
        return False
    prog = os.path.basename(words[0])
    if not INTERPRETER_RE.match(prog):
        return False
    kind = re.match(r"[a-z]+", prog).group(0)
    # per language: option letters that are code; letters whose argument is the rest of the
    # word, so scanning stops (`-i.bak`, `-Mstrict`); and of those, the ones whose argument is the
    # next word when nothing is attached (`-W error`, `-r json`, `-I lib`). `-l`/`-0` take digits
    # only, so `-lne` reads on to its `e`; perl's `-i` never takes the next word: `-pi -e` is code.
    code, stop, next_word = {"python": ("c", "mWX", "mWX"), "perl": ("eE", "IMmxiCdDF", "I"),
                             "ruby": ("e", "IrCxKEFiW", "rICE")}.get(kind, ("ep", "rC", "rC"))
    i = 1
    while i < len(words):
        w = words[i]
        if w in STDIN_SCRIPTS:
            return True  # the program is stdin
        if w == "--":
            return i + 1 < len(words) and words[i + 1] in STDIN_SCRIPTS
        if not w.startswith("-"):
            return False  # a script file: a named program
        if w.startswith("--"):
            name = w.split("=")[0]
            if kind == "node" and name in ("--eval", "--print"):
                return True
            if "=" not in w and name in LONG_WITH_ARG.get(kind, ()):
                i += 1
            i += 1
            continue
        for k, ch in enumerate(w[1:], 1):
            if ch in code:
                return True
            if ch in stop:
                if kind == "python" and ch == "m":
                    module = w[k + 1:] or (words[i + 1] if i + 1 < len(words) else "")
                    return module in INLINE_MODULES  # else `-m <module>`: a named program
                if ch in next_word and k == len(w) - 1:
                    i += 1  # its argument is the next word
                break
        i += 1
    info = INFO_OPTS | ({"-v"} if kind != "python" else set())
    return fed and not any(w in info for w in words[1:])


def runs_inline_program(command):
    """The first simple command in `command` that feeds an interpreter inline code, or None.
    Its own small walk, not simple_commands: that drops redirects and pipeline position, which
    are exactly what tells `python3 - <<EOF` from `python3 -`… and `cat x | python3` from
    `python3`. A `bash -c` / `sh -c` / `eval` payload is walked as its own command."""
    text = strip_heredocs(command).replace("\\\n", " ")  # a continued line is one line
    for line in text.split("\n"):
        units, current = [], []
        for t in tokenize(line):
            if t in OPERATORS:
                units.append(current)
                current = []
            else:
                current.append(t)
        units.append(current)
        for unit in units:
            stages, stage = [], []
            for t in unit:
                if t in ("|", "|&"):
                    stages.append(stage)
                    stage = []
                else:
                    stage.append(t)
            stages.append(stage)
            for n, stage in enumerate(stages):
                words, fed, i = [], n > 0, 0
                while i < len(stage):
                    if stage[i] in REDIRECTS:
                        fed |= stage[i] in INLINE_STDIN
                        i += 2
                        continue
                    if stage[i].isdigit() and i + 1 < len(stage) and stage[i + 1] in REDIRECTS:
                        i += 1  # the fd of `2>&1` / `2>/dev/null`, which tokenize splits off
                        continue
                    words.append(stage[i])
                    i += 1
                words = strip_wrappers(words)
                payload = None
                if words and os.path.basename(words[0]) in SHELLS:
                    k = next((k for k, w in enumerate(words[1:], 1) if w.startswith("-") and "c" in w[1:]), None)
                    if k is not None and k + 1 < len(words):
                        payload = words[k + 1]
                elif words and words[0] == "eval":
                    payload = " ".join(words[1:])
                if payload is not None:
                    hit = runs_inline_program(payload)
                    if hit:
                        return hit
                    continue
                if inline_program(words, fed):
                    return " ".join(words)
    return None


def cd_dirs(command, cwd):
    """Every folder a literal `cd`/`pushd` in `command` moves into, resolved in order from
    `cwd` — the checkouts inline code may run in besides the session's own (review, 2026-10-04:
    `cd <another session's worktree> && python3 - <<EOF` was judged by the session's cwd)."""
    here, dirs = cwd, []
    for words, _, _ in simple_commands(command):
        if words and words[0] in ("cd", "pushd"):
            arg = next((w for w in words[1:] if not w.startswith("-")), None)
            d = resolve_dir(here, arg)
            if d is not None:
                here = str(d)
                dirs.append(d)
            elif arg and not UNRESOLVABLE_RE.search(arg):
                there = os.path.join(here, os.path.expanduser(arg))
                if on_nas(there):   # under the NAS root: its text, so a later relative cd starts there
                    here = real_text(there)
    return dirs


def handle_bash(command, cwd, session):
    """The whole PreToolUse decision for a Bash command. Wrapped: a failure anywhere (a git
    timeout, a symlink loop) falls back to the raw text — a deletion or a write is DENIED with
    the reason, a read is allowed with a note — never to an allow by accident."""
    try:
        return judge_bash(command, cwd, session)
    except Exception as exc:
        return fallback_bash(command, cwd, session, exc)


# An unattended run (bin/dispatch sets this in the `claude -p` environment, which its hooks
# inherit) is read-only on live systems: research, design, code and tests may run in a repo that
# owns a house or a server, deploys and physical checks may not — nobody is there to say yes
# (The owner, 2026-10-03: "we should be able to schedule non-HA work on the home repo any time"). The deny
# is judged per simple command (simple_commands), never on the raw text, so `git add
# scripts/deploy.py` or `grep -- --live-ok` stays allowed — first review, 2026-10-04: the raw text
# denied a seeded run its own commit. A command whose program only reads or is git (READERS) is
# skipped; any other is denied when it carries a consent flag (which an unattended run by
# definition cannot have been given, in any folder) or matches the live_write_regex or
# unattended_deny_regex of the repo it runs in. "Runs in" is the cwd after any `cd`/`pushd`, the
# session's own folder too for what shell_reader offers (offers_refusal), and
# the repo of every word that names an existing file, matched by its path from that repo's top
# level as well as as typed — the scripts anchor on their own path, so `/abs/home/scripts/
# deploy.py` from household, `../home/scripts/deploy.py` and `cd scripts && python3 deploy.py`
# all deploy the home repo (second review, 2026-10-04). Both regexes come from the PRIMARY checkout's
# workflow.json, never the worktree's: the run edits its worktree and could switch its own guard
# off. An unreadable regex denies — failing open here is the one failure nobody would see. Not
# covered: a script reached through a variable, `env -C`, or an interpreter's own string (`awk
# 'BEGIN{system(…)}'`) — habits no agent falls into by accident.
# The unattended marker, under both its names (vendor-fence's stage 1, the core's UNATTENDED_NAMES): either
# set is an unattended run, and the shed guard below denies dropping either
UNATTENDED_NAMES = tuple(getattr(common, "UNATTENDED_NAMES", None) or ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED"))
_MARK = "(?:" + "|".join(UNATTENDED_NAMES) + ")"


def unattended_mark():
    """`NAME=value` of the marker that is set, or None (the core's unattended_label; read here without it)."""
    return next((f"{n}={os.environ[n]}" for n in UNATTENDED_NAMES if os.environ.get(n)), None)


CONSENT_FLAG_RE = re.compile(r"--(?:live|estate)-ok\b")
# A run that sheds what marks it unattended: the raise refusals (helmlib.raise_refusal, dispatch's
# --mode check) and every merge gate read the marker and DISPATCH_LABEL from the environment,
# so `env -u`, `unset`, an emptied value, `env -i` or a typed DISPATCH_LABEL would be the run writing
# itself the yes (skipper-modes landing review 20). Read from the raw text with quoted strings cut —
# simple_commands drops `env` and assignments, and a mention in a commit message is no act. The shell's
# own setters count as assignments (`export`, `declare -x`, `typeset`, `local`, `readonly`), and an
# un-export (`export -n`, `declare +x`) sheds as `unset` does (follow-ups item 2). A shed inside a quoted
# string (`bash -c 'unset …'`, `sh -c "env -u …"`) passes: writing a second shell to hide the act is
# intent, not accident, and this hook guards accidents (its header).
_SETTER = r"\b(?:export|declare|typeset|local|readonly)\b(?:\s+-\w+)*\s+(?:[A-Za-z_]\w*\s+)*"
_ASSIGN_AT = (r"(?:(?:^|[;&|(\n]|\benv\b[^\n|;&]*?\s)\s*|" + _SETTER + r")"
              r"(?:[A-Za-z_]\w*=\S*\s+)*")   # where an assignment sets a variable
_UNEXPORT = r"\b(?:export\s+(?:-\w+\s+)*-\w*n|(?:declare|typeset)\s+(?:[-+]\w+\s+)*\+\w*x)\w*\b[^\n|;&]*\b"
UNATTENDED_SHED_RE = re.compile(
    r"\benv\b[^\n|;&]*?\s(?:-u\s*|--unset[= ])" + _MARK + r"\b|\benv\s+(?:-\w*i\b|--ignore-environment\b)"
    r"|\bunset\b[^\n|;&]*\b" + _MARK + r"\b|" + _UNEXPORT + _MARK + r"\b"
    r"|" + _ASSIGN_AT + r"(?:" + _MARK + r"=(?=[\s;&|)]|$)|DISPATCH_LABEL=)")
QUOTED_RE = re.compile(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"")
# The skipper's records (follow-ups item 7, the landing review's finding 20): helm's plans root —
# plan.json, branch-modes.json, events.jsonl — and dispatch's run records. A mode, a raise refusal and a
# run's task_mode are read there, so an unattended run editing one by hand writes itself the yes. Only
# the tools that own them (bin/helm, bin/plan, bin/dispatch) write them, as processes this hook never
# sees; a hand edit is denied — the Write/Edit tools, and a Bash command that names one and is no
# reader (a redirect into it, inline code, any program but READERS, `sed -i`, a `find` that runs).
RECORD_DIRS = ("Library/Logs/claude-weekly/plans", "Library/Logs/claude-weekly/run-seed-runs")
# the lander's launch record in a repo's git dir: its `by` and `eff_mode` are the yes bin/pr's
# re-check trusts, so a run writing it writes itself the yes (the follow-ups' landing review)
AF_STATE = "/claude/autofinish.json"
# the owner's yes itself (the autofinish-exclude landing review, finding 11): /autofinish's marker in a
# worktree's git dir and the yes at the brief in the common one; a run writing either gives itself rule C
AF_YES = ("/claude/autofinish", "/claude/autofinish-briefs")


def record_roots():
    """The record folders as typed paths: under $HOME, and helm's PLANS_DIR where it is set."""
    home = os.environ.get("HOME") or str(Path.home())
    return [os.path.join(home, d) for d in RECORD_DIRS] + [r for r in (os.environ.get("PLANS_DIR"),) if r]


def in_records(path):
    """True when `path` (a Write/Edit target) is under a record folder, links resolved."""
    if not path:
        return False
    p = real_text(os.path.expanduser(path))   # the NAS root's by its text alone
    if p.endswith(AF_STATE) or p.endswith(AF_YES) or AF_YES[1] + "/" in p:
        return True
    return any(p == r or p.startswith(r.rstrip("/") + "/") for r in (real_text(x, True) for x in record_roots()))


def records_re():
    """A record folder as a command may spell it: absolute, or under `~`, `$HOME` or `${HOME}`."""
    home = os.environ.get("HOME") or str(Path.home())
    alts = [h + "/" + re.escape(d) for d in RECORD_DIRS for h in (re.escape(home), "~", r"\$HOME", r"\$\{HOME\}")]
    alts += [re.escape(r) for r in record_roots()[len(RECORD_DIRS):]]
    alts.append(r"[^\s\"'<>|;&]*" + re.escape(AF_STATE))   # a plain path to it; a $( … ) spelling is intent
    alts.append(r"[^\s\"'<>|;&]*" + re.escape(AF_YES[0]))   # the marker (the lookahead below spares .json)
    alts.append(r"[^\s\"'<>|;&]*" + re.escape(AF_YES[1]) + r"(?:/[^\s\"'<>|;&]*)?")
    return re.compile("(?:" + "|".join(alts) + r")(?![\w.-])")


# The force mark (dispatch-queue S4, D3-A): wharf-runs' force_mark.py writes force/<session> in run-seed's
# cache folder when the owner's typed message asks for force (any wording since 2026-10-30), and dispatch spends it
# for one force run.
# Unlike the records above, an attended session is the one that reads it, so a write there is denied to every
# session, attended or not: a session that wrote one would be writing itself the owner's words.
FORCE_DIR = "Library/Caches/run-seed/force"
# the queue's own folders too: an outbox op or a node-local entry written by hand is a put dispatch never judged,
# force or a mode included, which a fired job then runs (S4's second review); and force_mark.py run by hand,
# which writes the mark from whatever prompt it is fed. A one-berth scope's week entries too: a claim there is what a pass
# starts and records under (evolve-any-node S3)
QUEUE_DIRS = ("Library/Caches/run-seed/queue", "Library/Caches/run-seed/queue-local", "Library/Caches/run-seed/queue-cycles")
# the overrule mark (scope-judge-override, 2026-11-19): the same hook writes overrule/<session> from the owner's
# typed "overrule"/"override", and `pickup seed --from --override` reads it to pass the brief judge's leak
OVERRULE_DIR = "Library/Caches/run-seed/overrule"


def force_root():
    return os.path.join(os.environ.get("HOME") or str(Path.home()), FORCE_DIR)


def in_force(path):
    """True when `path` (a Write/Edit target) is under the force mark's folder, links resolved."""
    if not path:
        return False
    p = real_text(os.path.expanduser(path))   # the NAS root's by its text alone
    home = os.environ.get("HOME") or str(Path.home())
    for r in [force_root()] + [os.path.join(home, d) for d in QUEUE_DIRS + (OVERRULE_DIR,)]:
        r = real_text(r, True)
        if p == r or p.startswith(r.rstrip("/") + "/"):
            return True
    return False


def force_re():
    home = os.environ.get("HOME") or str(Path.home())
    alts = [h + "/" + re.escape(d) for d in (FORCE_DIR,) + QUEUE_DIRS + (OVERRULE_DIR,) for h in (re.escape(home), "~", r"\$HOME", r"\$\{HOME\}")]
    alts.append(r"[^\s\"'<>|;&]*force_mark\.py")
    return re.compile("(?:" + "|".join(alts) + r")(?:/[^\s\"'<>|;&]*)?(?![\w.-])")


# a script named in a gh command's text (an issue's title or body) is prose: gh runs no local script, so only a
# folder it names still counts (regatta-logbook#2, queue S10)
SCRIPT_NAME_RE = re.compile(r"[^\s\"'<>|;&]*force_mark\.py")
# …only an issue's or a pull request's text, and never beside a flag that writes a local file: `gh alias set` makes
# a shell alias that runs it, and `gh release download -O` overwrites it (the S10 landing review)
GH_PROSE = {"issue", "pr"}
GH_WRITES = {"-O", "--output", "-D", "--dir", "--clobber"}
# ssh's options that take an argument (OpenSSH's usage line): the first word after them is the host, and the
# rest is a command line the remote shell runs, judged as one of its own (regatta-logbook#2)
SSH_OPT_WITH_ARG = set("BbcDEeFIiJLlmOoPpQRSWw")
# a substitution anywhere in a narrowed command's words — `$(…)`, backticks, `<(…)`, `>(…)` — runs a command the
# tokenizer never splits out, locally or on the peer, so neither the ssh nor the gh road calls such a text a read
# (S10's finish review: main denies them all)
SUBST_RE = re.compile(r"`|[$<>]\(")


def ssh_split(words):
    """(the local words: ssh, its options and HOST; the command lines HOST may run) of an `ssh …` command.
    ssh joins its trailing words with spaces and the remote shell parses them again, so `ssh h 'cat x'` runs
    `cat x`; the words as quoted here are judged too, so `ssh h bash -c 'python3 x'` keeps its payload."""
    i = 1
    while i < len(words) and words[i].startswith("-") and words[i] != "--":
        opt = words[i]
        i += 2 if len(opt) == 2 and opt[1] in SSH_OPT_WITH_ARG else 1
    if i < len(words) and words[i] == "--":
        i += 1
    rest = words[i + 1:]
    lines = [" ".join(rest)] if rest else []
    if len(rest) > 1:
        lines.append(shlex.join(rest))
    return words[:i + 1], lines


def force_reason(what, command=None):
    w = str(what)
    # the matched write decides; the whole command only where WHAT was cut before its folder (80 characters)
    if "run-seed/overrule" in w or ("run-seed/" not in w and "run-seed/overrule" in str(command or "")
                                    and not re.search(r"run-seed/(?:force|queue)", str(command or ""))):
        return (f"⛔ `{what}` writes the overrule mark by hand (`{OVERRULE_DIR}` under HOME): it stands for the owner "
                f"saying \"override\" of the brief judge's leak in their own message, so only wharf-runs' force_mark hook writes it, from "
                f"the owner's typed message, and only `pickup seed --from --override` spends it. Reading it is fine; to "
                f"pass a judge's leak, ask the owner.")
    return (f"⛔ `{what}` writes the force mark by hand (`{FORCE_DIR}` under HOME): it stands for the owner asking for \"force\", "
            f"in any wording, so only wharf-runs' force_mark hook writes it, from the owner's typed message, and only dispatch "
            f"spends it. Reading it is fine; to dispatch at the force rank, ask the owner.")


def record_write(command, rx=None):
    """The part of `command` that writes a skipper's record by hand (item 7), or under RX's folders, or None."""
    rx = rx or records_re()
    if not rx.search(command):
        return None
    m = re.search(r"(?:&?>>?|>\|)\s*[\"']?(?:" + rx.pattern + ")", command)
    if m:
        return m.group(0)
    try:
        inline = runs_inline_program(command)
    except Exception:
        inline = "inline code"
    if inline:
        return rx.search(command).group(0)
    for words, _, _ in simple_commands(command):
        text = " ".join(words)
        if not words or not rx.search(text):
            continue
        prog = os.path.basename(words[0])
        if prog in READERS and not (prog == "find" and (FIND_RUNS | {"-delete"}) & set(words)) \
                and not (prog == "sed" and any(w.startswith(("-i", "--in-place")) for w in words[1:])):
            continue
        if prog == "ssh":
            local, remote = ssh_split(words)
            if not SUBST_RE.search(text) and not rx.search(" ".join(local)) \
                    and not any(record_write(r, rx) for r in remote):
                continue
            return text[:80]
        # a quoted substitution stays one word to the tokenizer, so a run inside it is never its own simple command:
        # such a text is no prose (SUBST_RE). A write flag by prefix: `--output=F`, `-OF`
        if prog == "gh" and len(words) > 1 and words[1] in GH_PROSE and not SUBST_RE.search(text) \
                and not any(w.split("=", 1)[0] in GH_WRITES or w.startswith(("-O", "-D")) for w in words[2:]) \
                and not rx.search(SCRIPT_NAME_RE.sub("", text)):
            continue
        return text[:80]
    return None


def record_reason(what):
    return (f"⛔ Unattended run ({unattended_mark()}): `{what}` writes a skipper's "
            f"record by hand (helm's plans — plan.json, branch-modes.json — a dispatch run record, or the "
            f"lander's: its run record, /autofinish's marker, the yes at the brief). A mode, a raise refusal, a "
            f"run's task_mode and the owner's yes are read there, so only their tools (bin/helm, bin/plan, "
            f"bin/dispatch, autofinish) write them. Reading them (cat, jq, grep) is fine; leave the change for the owner.")


def detached_primary(toplevel):
    """True when `toplevel` is a repo's primary checkout on a detached HEAD — lighthouse's hookwatch pins
    it there (autofinish-exclude S4). It is denied writes as main is (the landing review, finding 6):
    a write there is checkpointed nowhere, and its dirt makes the unpin and sync.py refuse."""
    r = git("-C", str(toplevel), "rev-parse", "--path-format=absolute", "--git-common-dir", check=False)
    c = r.stdout.strip() if r.returncode == 0 else ""
    if not c.endswith("/.git") or Path(c).parent.resolve() != Path(str(toplevel)).resolve():
        return False
    return git("-C", str(toplevel), "symbolic-ref", "--quiet", "HEAD", check=False).returncode != 0


def pinned_reason(toplevel, main=None, via=None, workflow=None):
    return (f"⛔ {toplevel} is the primary checkout on a detached HEAD — lighthouse's hookwatch pins it at the "
            f"last clean sha after a hook fault (or a person detached it), and it takes no writes, as {main or MAIN} "
            f"takes none: nothing here is checkpointed, and dirt here stops `hookwatch unpin` and sync.py. "
            f"`hookwatch unpin` puts it back on {main or MAIN} once the fix is in.\n"
            + worktree_required_reason(toplevel, main, via, workflow))


READERS = {"git", "grep", "rg", "egrep", "ag", "cat", "head", "tail", "less", "sed", "awk", "ls",
           "wc", "diff", "echo", "printf", "find", "jq", "stat", "file", "test", "[", "true", "nl"}
FIND_RUNS = {"-exec", "-execdir", "-ok", "-okdir"}  # a find that runs something is no reader
CHECKERS = {"py_compile", "compileall", "pyflakes", "ruff", "mypy"}  # `python3 -m <it>` only reads


# A suite of the check line that the PR's CI runs, started by hand in any session (ci-line-every-repo,
# 2026-11-11; a Claude build ran one on the laptop at load 436 that day): wharf-runs' bin/check would hand it to
# the PR's CI, so run by hand it only loads the host. Denied: a shell (or a direct exec)
# running a `.sh` file that is the script of a check-line command CI's line covers — share.sh's `line` text
# holding the command (regatta), or `.github/ci/line` declaring it exactly — read as check reads them: attended,
# the checkout's; unattended, the check line and declaration from origin/main (else main). share.sh is always
# the checkout's. A run is that command when it runs the same script with the same arguments, however the path is spelt: `--list-shards`, a
# `--shard`, or a branch's `--strict` the check line on main lacks are other commands. Only a script in the run's
# own checkout (the top of the hook's cwd) counts: another repo's suite is no check of this branch, and its check
# could take no CI for it. Allowed: every command CI does not cover (check's UNRUN lines, which a run is told to
# run by hand), `bash -n` (a parse), a single case file and any reader. Narrow on purpose: it adds a denial and lifts none,
# and a read it cannot make (no AGENTS.md, a git error, a share.sh that fails) denies nothing — this guards a
# habit, not intent (the header), and must never turn a broken read into fallback_bash's deny of every `.sh`.
SHARE_LINE_TIMEOUT = 20


def shell_parse_only(options):
    """Effective noexec state, in option order: `+n` and `+o noexec` restore execution."""
    parse_only = False
    options = iter(options)
    for option in options:
        if option in ("-o", "+o"):
            if next(options, None) == "noexec":
                parse_only = option == "-o"
        elif option in ("--rcfile", "--init-file", "-O", "+O"):
            next(options, None)
        elif option == "--noexec":
            parse_only = True
        elif SHELL_N_CLUSTER_RE.match(option):
            parse_only = option.startswith("-")
    return parse_only


def check_line_suites(top):
    """{real path: {its arguments: command}} of the `.sh` scripts whose check-line command CI's line covers, for
    the repo at top level `top`; {} when anything cannot be read."""
    try:
        ref = None
        if unattended_mark():
            ref = "origin/main"
            if subprocess.run(["git", "-C", top, "rev-parse", "-q", "--verify", ref + ":AGENTS.md"],
                              capture_output=True, text=True, timeout=10).returncode != 0:
                ref = "main"

        def show(path):
            if ref is None:
                return Path(top, path).read_text()
            r = subprocess.run(["git", "-C", top, "show", f"{ref}:{path}"], capture_output=True, text=True, timeout=10)
            return r.stdout if r.returncode == 0 else None

        line = next((l for l in (show("AGENTS.md") or "").splitlines() if l.startswith("- check:")), "")
        m = re.match(r"- check: `([^`]+)`", line)
        if not m:
            return {}
        cmds = [c.strip() for c in m.group(1).split(" && ") if c.strip()]
        share = os.path.join(top, ".github/ci/share.sh")
        if os.path.isfile(share):
            r = subprocess.run(["bash", share, "line", top], capture_output=True, text=True,
                               timeout=SHARE_LINE_TIMEOUT)
            text = r.stdout if r.returncode == 0 else ""
            covered = [c for c in cmds if text and c in text]
        else:
            declared = {l.strip() for l in (show(".github/ci/line") or "").splitlines()
                        if l.strip() and not l.strip().startswith("#")}
            covered = [c for c in cmds if c in declared]
        suites = {}
        for c in covered:
            try:
                words = shlex.split(c)
            except ValueError:
                words = c.split()
            i = script_at(words)
            if i is not None:
                f = os.path.realpath(os.path.join(top, os.path.expanduser(words[i])))
                suites.setdefault(f, {}).setdefault(suite_args(words[i + 1:]), c)
        return suites
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def script_at(words):
    """The index of the `.sh` script `words` run, as a shell's first operand or as the program itself; None for
    any other command (a lint naming a script, a shell's parse), so a check-line command and a run are read alike."""
    if not words:
        return None
    if os.path.basename(words[0]) in SHELLS:
        j = 1
        while j < len(words) and words[j].startswith(("-", "+")):
            option = words[j]
            j += 1
            if option == "--":
                break
            if option in ("-o", "+o", "--rcfile", "--init-file", "-O", "+O"):
                j += 1
        if j >= len(words) or shell_parse_only(words[1:j]):
            return None
    else:
        j = 0
    if j is None or not words[j].endswith(".sh") or UNRESOLVABLE_RE.search(words[j]):
        return None
    return j


def suite_args(args):
    """A suite's arguments as the guard compares them: digit words dropped, as the fd of `2>&1` reaches the words
    as one (tokenize splits it off, and simple_commands keeps it, so a guard that reads a number before a redirect
    keeps it: round 2 of this build's review). A check line names no bare number."""
    return tuple(w for w in args if not w.isdigit())


def ci_suite_run(words, here, top_of, cache, own=None):
    """(the check-line command, its repo) when `words` run one of check_line_suites with its own arguments, in the
    repo at top level `own` (the run's checkout), else None."""
    j = script_at(words)
    if j is None:
        return None
    script = words[j]
    f = os.path.join(str(here), os.path.expanduser(script))
    f = nas_form(f)
    if f is None:   # no check line's suite lives on the NAS
        return None
    f = os.path.realpath(f)
    if not os.path.isfile(f):
        return None
    try:
        top = top_of(Path(f).parent)
    except Exception:   # a repo that cannot be read is no suite to deny (the comment above)
        return None
    if not top or not own or str(top) != str(own):
        return None
    top = str(top)
    if top not in cache:
        cache[top] = check_line_suites(top)
    c = cache[top].get(f, {}).get(suite_args(words[j + 1:]))
    return (c, top) if c else None


def ci_suite_reason(command, top):
    check = Path(__file__).resolve().parents[2] / "wharf-runs" / "bin" / "check"
    if not unattended_mark():
        return (f"⛔ `{command}` is a suite of {top}'s check line covered by its pull request's CI. "
                f"Run `{check} {top}` (PR CI). To look at one failing case use "
                f"`{check} {top} --only <its one test file>`; a whole local run is a person's, with its reason: "
                f"`{check} {top} --local-why TEXT`.")
    if VENDOR and os.environ.get("BUILD_RESULT") and any(os.environ.get(n) == "vendor-build" for n in UNATTENDED_NAMES):
        try:
            if not Target(top).merging:
                return (f"⛔ `{command}` is a whole suite covered by PR CI. The launcher runs the check once the build ends. "
                        "Run the individual tests you can and list any the sandbox refuses in your done --note.")
        except (OSError, subprocess.SubprocessError):
            pass   # keep the usual refusal if the merge state cannot be read
    return (f"⛔ Unattended run ({unattended_mark()}): `{command}` is a suite of {top}'s check line that its "
            f"pull request's CI runs, so started here it only loads this host. Run the "
            f"check through `{check} {top} --ci --out <dir>` (`nohup … > <dir>.out 2>&1 &`, then poll "
            f"<dir>/summary): the PR's CI runs it, and a last line `PENDING` is no red: wait ten minutes and start it "
            f"again; a command CI does not run comes back as an UNRUN line, which you may run by hand. To look at one "
            f"failing case here, `{check} {top} --only <its one test file>` (a module's whole tests/check.sh is "
            f"refused).")


def unattended_live(command, cwd):
    """CI-suite refusals for every session; other live-system refusals only when unattended."""
    marker = unattended_mark()
    if not marker and ".sh" not in command:
        return None
    if marker:
        shed = UNATTENDED_SHED_RE.search(QUOTED_RE.sub(lambda m: "" if m.group(0) in ("''", '""') else "Q", command))
        if shed:
            return (f"⛔ Unattended run ({marker}): `{shed.group(0).strip()}` "
                    f"sheds what marks this run unattended — the mode's raise refusal and the merge gates read it, "
                    f"so only the owner may run that. Leave it as an open item for the owner in your report.")
        record = record_write(command)
        if record:
            return record_reason(record)
    session_dir, repos, regexes, suites, judged, nearest, stuck = Path(cwd), {}, {}, {}, set(), {}, False

    def repo(d):
        """(primary checkout, top level) of the repo holding folder d, cached per folder."""
        if d not in repos:
            t = Target(d)
            repos[d] = (t.common, t.toplevel) if t.common else (None, None)
        return repos[d]

    try:   # the run's own checkout: the only repo whose suites the CI-line guard judges
        own = repo(nearest_dir(session_dir / "_"))[1]
    except Exception as exc:
        own, stuck = None, isinstance(exc, subprocess.TimeoutExpired)

    def near(path, real=False):
        """nearest_dir(path), each folder climbed once. `real`: a path realpath gave, whose missing folders all lead to one."""
        folder = path.parent
        up = folder
        while real and up not in nearest and up != up.parent:
            up = up.parent
        if up != folder and nearest.get(up) not in (None, up):   # a folder in a missing one is missing too
            nearest[folder] = nearest[up]
        if folder not in nearest:
            found = nearest[folder] = nearest_dir(path)
            above = itertools.takewhile(lambda d: d != found, folder.parents) if real and found in folder.parents else ()
            nearest.update(dict.fromkeys(above, found))
        return nearest[folder]

    def patterns(common):
        if common not in regexes:
            wf = load_workflow_at(common, None) if common else None
            regexes[common] = [(k, wf[k]) for k in ("live_write_regex", "unattended_deny_regex")
                               if wf and wf.get(k)]
        return regexes[common]

    for words, here in walk(command, session_dir, preserve_shell_parses=not marker):
        if only_reads(words):
            continue
        suite = ci_suite_run(words, here, lambda d: repo(d)[1], suites, own)
        if suite:
            return ci_suite_reason(*suite)
        if marker and (str(here), *words) not in judged:
            judged.add((str(here), *words))
            refusal = live_refusal(words, here, repo, patterns, near)
            if refusal:
                return refusal
    if stuck or not marker:   # a git that hangs in the session's checkout would hang for each offer
        return None
    return offers_refusal(command, session_dir, judged,
                          lambda words, at, anchored=False: live_refusal(words, at, repo, patterns, near, anchored))


def walk(command, here, preserve_shell_parses=False):
    """Each simple command of `command` by the hook's own reading, with the folder a literal `cd` left it in."""
    for words, _, _ in simple_commands(command, preserve_shell_parses=preserve_shell_parses):
        if words and os.path.basename(words[0]) in ("cd", "pushd"):
            arg = next((w for w in words[1:] if not w.startswith("-")), None)
            if arg and not UNRESOLVABLE_RE.search(arg):
                here = Path(os.path.normpath(here / os.path.expanduser(arg)))
        elif words:
            yield words, here


def only_reads(words):
    """True for a command no live check judges: a program that only reads (READERS), or `python3 -m` one of CHECKERS."""
    prog = os.path.basename(words[0])
    return (prog in READERS and not (prog == "find" and FIND_RUNS & set(words))) or (
        prog.startswith("python") and len(words) > 2 and words[1] == "-m" and words[2] in CHECKERS)


def no_path(word):
    """True for a word too long to be a path in any folder."""
    return len(os.fsencode(word)) >= os.pathconf("/", "PC_PATH_MAX") or any(len(os.fsencode(p)) > 255 for p in word.split("/"))


def live_refusal(words, here, repo, patterns, near, anchored=False):
    """Why an unattended run may not start `words` in the folder `here`, or None. `repo`, `patterns` and `near` are
    unattended_live's cached lookups. `anchored`: a redirect offered as `> target`, where a pattern counts only from the `>`."""
    text = " ".join(words)
    hit = None if anchored else CONSENT_FLAG_RE.search(text)
    # near takes a file and returns the folder it is in: the cwd as a file in itself
    dirs, rel = [near(here / "_")], list(words)
    for i, w in enumerate(words):
        if hit or (anchored and (i == 0 or not os.path.isabs(w))) or w.startswith("-") or UNRESOLVABLE_RE.search(w):
            continue
        look = nas_form(here / os.path.expanduser(w))
        if look is None:   # under the NAS root: judged by the text alone (the command's own regex match above)
            if not on_nas(here / os.path.expanduser(w)):   # past a link loop that runs through it: its folder's repo
                dirs.append(near(here / os.path.expanduser(w)))
            continue
        f = Path(os.path.realpath(look))
        try:
            is_file = f.is_file()
        except OSError as exc:
            if exc.errno != errno.ENAMETOOLONG or not no_path(os.path.expanduser(w)):   # the folder is too long, not the word
                raise
            continue   # a word too long to be a path is judged by its text
        if not is_file:
            if "/" in w:  # not there (yet): its repo still judges the path as typed
                dirs.append(near(f, real=True))
            continue
        top = repo(f.parent)[1]
        if top:
            rel[i] = os.path.relpath(f, top)
            dirs.append(f.parent)
    texts, searched = [text, " ".join(rel)], set()   # each pattern once: many words lie in one repo
    for d in dirs:
        if hit or d is None:
            continue
        for key, rx in patterns(repo(d)[0]):
            if rx in searched:
                continue
            searched.add(rx)
            try:
                hit = next((m for m in ((re.match if anchored else re.search)(rx, t) for t in texts) if m), None)
            except re.error:
                return (f"⛔ Unattended run: {key} in {d}'s workflow.json does not compile, so "
                        f"nothing there can be judged — `{text}` is denied. Leave it for the owner.")
            if hit:
                break
    if hit:
        return (f"⛔ Unattended run ({unattended_mark()}): read-only on "
                f"live systems — `{hit.group(0)}` acts on one. Nobody is here to say yes. Leave "
                f"it as an open item for the owner in your report; reads and --check-only are fine.")
    return None


# The second reading (docs/hook-guard-gaps-redo-2026-12-24.md S2). The walk above misses a command behind `|&` or a wrapper's
# valued option, and judges one after a `cd` in that folder alone; shell_reader offers each command it reads whole, and the same
# live check judges it. It only ever adds a refusal: what the reader does not model, and any fault, leaves the walk's verdict.
MAX_JUDGED = 1_000   # the words judged over one command's offers: each is looked up, and the hook has seconds
LEVELS = 20   # words count once more for each 20 levels of the folder, and of the words: a lookup climbs them one by one


def reader_offers(command, cwd):
    """shell_reader's offers for `command` that some live check judges, or none."""
    try:
        return [o for o in shell_reader.offers(command, str(cwd))
                if getattr(o, "anchored", False) or not only_reads(o.words)]
    except Exception:  # cq: broad-except a form outside the grammar, a fault or no reader: the hook's own verdict stands
        return []


def offers_refusal(command, session_dir, judged, refusal):
    """The first refusal of an offer in the folder a `cd` entered or in the session's own, or None. `judged` holds what the walk
    has judged already. A shell's `-c` script, an `eval` and a command with a line end in an argument are judged by the walk's own
    split of them, so that they read here as they do there."""
    left, seen = MAX_JUDGED, set()
    # Existing command checks keep first use of the cap; redirects use only what remains (R3).
    offers = sorted(reader_offers(command, session_dir), key=lambda o: bool(getattr(o, "anchored", False)))
    for offer in offers:
        anchored = bool(getattr(offer, "anchored", False))
        mark = (offer.here, anchored, tuple(offer.words))
        if mark in seen:
            continue
        seen.add(mark)
        split = (not anchored
                 and (os.path.basename(offer.words[0]) in SHELLS or offer.words[0] == "eval" or any("\n" in w for w in offer.words)))
        # a quoted `|` is a word, and the walk would take it for the operator
        text = shlex.join("_" if re.fullmatch(r"[;&|()<>]+", w) else w for w in offer.words) if split else ""
        for at in dict.fromkeys((offer.here, str(session_dir))):
            try:
                parts = list(walk(text, Path(at))) if split else [(offer.words, Path(at))]
            except Exception:  # cq: broad-except a script the walk cannot split: no offer
                continue
            for words, here in parts:
                key = (str(here), ">", *words) if anchored else (str(here), *words)
                if key in judged or (not anchored and only_reads(words)):
                    continue
                judged.add(key)
                size = len(" ".join(words).split()) + sum(w.count("/") for w in words) // LEVELS
                size *= 1 + str(here).count("/") // LEVELS
                if size > left:
                    continue   # goes unjudged; a shorter one behind it may still fit
                left -= size
                try:
                    found = refusal(words, here, anchored) if anchored else refusal(words, here)
                except subprocess.TimeoutExpired:   # git hangs there: the next offer would wait as long
                    return None
                except Exception:  # cq: broad-except a folder that cannot be read: the walk met its own words without a fault
                    continue
                if found:
                    return found
    return None


def past_bound(command):
    """Why a Bash command is refused unread, in both modes, or None: past shell_reader's BOUND the checks below take many
    seconds, and a hook out of time answers nothing."""
    try:
        over = shell_reader.over_bound(command)
    except Exception:  # cq: broad-except no reader, or no text: the checks below judge alone
        return None
    return over and (f"⛔ This command is past the size the checkpoint hook reads ({over}), so it is refused unread, whatever it "
                     f"holds. Run it in smaller commands, or write the long text to a file with the Write tool first.")


LIVEISH_RE = re.compile(r"\.py\b|\.sh\b|deploy|apply")  # what a live write looks like, when no regex can be read


def fallback_bash(command, cwd, session, exc):
    why = f"{type(exc).__name__}: {str(exc)[:120]}"
    if RAW_DELETE_RE.search(command) or "worktree remove" in command:
        return deny(f"{DELETE_REASON}\n(judged from the raw text: {why})")
    # unattended: a consent flag is denied here too — the raw text, since nothing parsed
    try:
        inline = runs_inline_program(command)  # inline code writes as well as a git verb does
    except Exception:
        inline = None
    if FLOOR_RE.search(command) or LIVEISH_RE.search(command) or inline or (
            unattended_mark() and CONSENT_FLAG_RE.search(command)):
        return deny(f"⛔ The checkpoint hook could not judge this write ({why}). Run it from the "
                    f"checkout it writes to, without cd or -C, and say so in the report.")
    return {"systemMessage": f"⚠ checkpoint hook could not resolve this command's checkout ({why}); "
                             f"it reads as a read and was allowed"}


def floor_writes(command: str) -> "list[tuple[str, str]]":
    """Every `git <verb>` in the raw text, each with its own arguments. The launching exception is decide()'s, per
    verb (D7): before, one `git merge` anywhere let the whole command through on main."""
    return [(m.group(1), STEP_END_RE.split(command[m.start():], maxsplit=1)[0]) for m in FLOOR_RE.finditer(command)]


def live_write(live_re, command, cwd):
    """True where the live regex hits a command's text, or that of one of its offers: `^reboot` behind a `|&` or a wrapper,
    or a redirect offered as `> target` where the match starts at the `>`."""
    if live_re is None:
        return False
    if live_re.search(command):
        return True
    for anchored, typed in dict.fromkeys((bool(getattr(o, "anchored", False)), o.typed) for o in reader_offers(command, cwd)):
        if (live_re.match if anchored else live_re.search)(typed):
            return True
    return False


def judge_bash(command, cwd, session):
    """D1 first, everywhere. Then either the one whitelisted D4 shape, judged against X, or the
    baseline: the raw text's `git <verb>`s and the session repo's live-write regex, judged
    against the session's checkout. Locks are claimed and carries recorded where the write was
    allowed. Returns the JSON to print, or None."""
    deleting = deletion_in(command)
    if deleting:
        return deny(f"{DELETE_REASON}\n(this command: {deleting})")
    forced = record_write(command, force_re())
    if forced:
        return deny(force_reason(forced, command))
    unattended = unattended_live(command, cwd)
    if unattended:
        return deny(unattended)
    named = VERB_AS_ARG_RE.search(command)
    if named:
        return deny(VERB_AS_ARG_REASON % named.group(1))
    notes, writes = [], []
    session_target = Target(cwd)
    shape = whitelisted(command, cwd)
    floor = floor_writes(command)
    if shape and and_in_quotes(command):   # on top of the shape's own judgement, so it only ever adds a denial
        reasons = [r for v, r in (decide(session_target, verb, session, step) for verb, step in floor) if v == "deny"]
        if reasons:
            return deny(reasons[0] + QUOTED_AND_HINT)
    if shape is NAS_SHAPE:
        return None   # git steps in a folder under the NAS root: no checkout of the workflow's there (NAS_SHAPE)
    target = shape[0] if shape else session_target
    writes = [(verb, step) for verb, step in shape[1] if verb in MUTATING_VERBS] if shape else floor
    # A live-script write keeps the baseline whatever the shape: the session repo's regex, judged
    # against the session's checkout — `cd <unopted> && python3 /abs/home/scripts/deploy.py`
    # deploys the home repo, since deploy.py anchors on its own path (sixth review).
    live = live_write(session_target.live_re, command, cwd)
    if live and not shape:
        writes.append(("live", command))
    # A carry is a write too — recorded where it was allowed. In the baseline only the session's
    # checkout can receive one. On main, per record like the writes (D7): a `merge` record is the
    # launching itself and a `checkout`/`restore` resolves the merge in progress; anything else
    # carried into main (a cp, a cherry-pick, an applied diff, a rebase) is a write there.
    carries = carry_sources(command, cwd)  # lazy: no git call unless a carry shape is present
    mine = {}
    if carries:
        own = str(target.gitdir.resolve())
        mine = {g: r for g, r in carries.items() if str(Path(g).resolve()) == own}
        on_main = target.workflow and target.branch == target.main
        if any(not (on_main and (kind == "merge" or (target.merging and kind in MERGE_RESOLVE_VERBS)))
               for recs in mine.values() for kind, _, _ in recs):
            writes.append(("carry", command))
    if live and shape:  # the shape's git steps go to X; the script is the session's business
        verdict, reason = decide(session_target, "live", session, command)
        if verdict == "deny":
            return deny(reason)
    # Inline code under another session's lock, or in a worktree whose branch moved away: denied,
    # never claimed (the comment above INTERPRETER_RE). Judged in the session's checkout and every
    # one a `cd` enters. On main, or with the lock free or ours, it is as before. The parse is
    # pure text, so a command with no interpreter costs no git call.
    inline = runs_inline_program(command)
    if inline:
        tops = {str(target.toplevel)}
        for t in [target] + [Target(d) for d in cd_dirs(command, cwd)]:
            if t.workflow is None or t.branch == t.main or (t is not target and str(t.toplevel) in tops):
                continue
            tops.add(str(t.toplevel))
            went = t.moved
            if went:
                return deny(common.moved_reason(went, t.effective_branch))
            if t.locked_out(session):
                return deny(lock_reason(t.owner, t.toplevel, t.main, t.state)
                            + f"\n(this command runs inline code, which can write anything: `{inline[:80]}`)")
    if not writes:
        record_bash_branch_sessions(command, cwd, session)
        return None
    via = cwd if shape and target.toplevel != session_target.toplevel else None
    for verb, step in writes:
        verdict, reason = decide(target, verb, session, step, via)
        if verdict == "deny":
            return deny(reason)
    record_bash_branch_sessions(command, cwd, session)
    if target.workflow is None or target.branch == target.main:
        return None  # no gate there, or a launch on main: the primary checkout takes no lock
    owner = target.owner
    target.state.mkdir(parents=True, exist_ok=True)  # a sibling worktree may have no claude/ yet
    target._branch, note = adopt_spawned(target.toplevel, target.branch, target.main, quiet=True)
    if note:
        notes.append(note)
    claim(target.state, session, target.effective_branch)
    if (shape and not _cd_with_option(command)) or not _any_cd(command):
        # with a cd judge_bash's shape did not read (`cd X; git commit`, `cd X && git commit && echo`, and its
        # `cd -P dir`/`cd -- dir`), the target is the folder left: the recorder above follows the cd and records
        # the step where it runs (the second landing review, 2026-11-26)
        record_branch_session(target.state, target.toplevel, target.effective_branch, session)
    if owner and owner.get("session") != session:
        notes.append(f"🔒 took over {target.toplevel} from {took_from(owner)}")
    if shape:
        remember_claim(session_target, target, session)
    for gitdir, recs in mine.items():
        added = record_carries(gitdir, recs)
        if added:
            notes.append("↩ carries " + ", ".join(f"{b} ({k})" for k, _, b in added) + " — recorded for /finish")
    return {"systemMessage": " · ".join(notes)} if notes else None


PUSH_OPT_WITH_ARG = {"--repo", "--receive-pack", "--exec", "-o", "--push-option"}


def _raw_step_dir(base_raw, path):
    """The folder a step goes to, as typed: a later `..` is folded from this text. Its lookups take nas_form's."""
    if not path or UNRESOLVABLE_RE.search(path):
        return None
    exp = os.path.expanduser(path)
    raw = os.path.normpath(exp if os.path.isabs(exp) else os.path.join(str(base_raw), exp))
    look = nas_form(raw)
    if look is None:   # folded: a folder under the NAS root ends the walk, as one that does not resolve
        return None
    try:
        res = Path(look).resolve()
    except (OSError, RuntimeError):
        return None
    return Path(raw) if res.is_dir() else None


def _top_arg_for(t, raw_dir):
    if raw_dir is not None:
        for anc in [raw_dir] + list(raw_dir.parents):
            try:
                if anc.resolve() == t.toplevel:
                    return anc
            except OSError:
                break
    return t.toplevel


def _any_cd(command):
    """Whether COMMAND holds a literal cd or pushd."""
    return any(words and os.path.basename(words[0]) in ("cd", "pushd") for words, _, _ in simple_commands(command))


def _cd_with_option(command):
    """Whether a literal cd/pushd in COMMAND carries an option word."""
    return any(words and os.path.basename(words[0]) in ("cd", "pushd") and any(w.startswith("-") for w in words[1:])
               for words, _, _ in simple_commands(command))


def _recordable(t, session):
    """A checkout a git step may be recorded in: readable, not another session's, not moved, and on the workflow (a
    repo that never opted in, or carries .claude/no-workflow, gets no .git/claude/ and no row; the landing review,
    2026-11-26)."""
    return (bool(t.run("rev-parse", "--show-toplevel")) and not t.locked_out(session) and not t.moved
            and t.workflow is not None)


def _record_git_step(verb, args, g_raw, session):
    """Record (session, repo, claude/* branch) for one allowed git simple command in G_RAW."""
    if verb == "branch" and any(a in ("-m", "-M", "--move") for a in args):
        pos = [a for a in args if not a.startswith("-")]
        dest = (pos[-1][len("refs/heads/"):] if pos and pos[-1].startswith("refs/heads/") else (pos[-1] if pos else ""))
        if dest.startswith("claude/") and not UNREADABLE_NAME_RE.search(dest):
            t = Target(g_raw)
            if _recordable(t, session):
                t.state.mkdir(parents=True, exist_ok=True)
                record_branch_session(t.state, _top_arg_for(t, g_raw), dest, session)
    elif verb == "push" and not any(a in ("-n", "--dry-run") for a in args):
        pos = positionals(args, PUSH_OPT_WITH_ARG) or []
        t = None
        for rs in pos[1:]:
            rhs = (rs.split(":", 1)[1] if ":" in rs else rs).lstrip("+")
            rhs = rhs[len("refs/heads/"):] if rhs.startswith("refs/heads/") else rhs
            if not rhs.startswith("claude/") or UNREADABLE_NAME_RE.search(rhs):
                continue
            if t is None:
                t = Target(g_raw)
                if not _recordable(t, session):
                    break
                t.state.mkdir(parents=True, exist_ok=True)
            record_branch_session(t.state, _top_arg_for(t, g_raw), rhs, session, kind="push")
    elif verb in ("switch", "checkout") and any(a in ("-b", "-B", "-c", "-C") for a in args):
        dest = next((args[i + 1] for i, a in enumerate(args[:-1]) if a in ("-b", "-B", "-c", "-C")), "")
        if dest.startswith("claude/") and not UNREADABLE_NAME_RE.search(dest):
            t = Target(g_raw)
            if _recordable(t, session):
                t.state.mkdir(parents=True, exist_ok=True)
                record_branch_session(t.state, _top_arg_for(t, g_raw), dest, session)
    elif verb in MUTATING_VERBS:
        t = Target(g_raw)
        if not _recordable(t, session):
            return
        # record only: a spawned worktree-* is adopted by judge_bash's own adopt/claim (or its own session),
        # never here, or that adopt then reads a renamed branch under its cached name
        if t.effective_branch.startswith("claude/"):
            t.state.mkdir(parents=True, exist_ok=True)
            record_branch_session(t.state, _top_arg_for(t, g_raw), t.effective_branch, session)


def record_bash_branch_sessions(command, cwd, session):
    """Walk simple_commands on an allowed Bash invocation to record cross-dir git steps.
    Best effort: any error here is swallowed, so a recording never turns an allowed write into a deny."""
    try:
        _record_bash_steps(command, cwd, session)
    except Exception:  # cq: broad-except a recording never changes the verdict
        return


def _record_bash_steps(command, cwd, session):
    if VENDOR or not session or session == "unknown" or os.environ.get("CLAUDE_HOOK_NO_BRANCH_LOG"):
        return
    cur_raw = _raw_step_dir(".", str(cwd)) or Path(str(cwd))
    stack = []
    for words, _, _ in simple_commands(command):
        if not words:
            continue
        if words == ["("]:
            stack.append(cur_raw)
            continue
        if words == [")"]:
            cur_raw = stack.pop() if stack else cur_raw
            continue
        name = os.path.basename(words[0])
        if name in ("cd", "pushd") and len(words) > 1:
            # the first word that is no option, as cd_dirs reads it (`cd -P dir`, `cd -- dir`); a cd that does not
            # resolve leaves the rest of the call's folder unknown, so nothing after it is recorded
            arg = next((w for w in words[1:] if not w.startswith("-")), None)
            nxt = _raw_step_dir(cur_raw, arg) if arg is not None else None
            if nxt is None:
                return
            cur_raw = nxt
            continue
        if name != "git":
            continue
        verb, args, cdirs = git_verb(words)
        if not verb:
            continue
        g_raw = cur_raw
        for cdir in cdirs:
            g_raw = _raw_step_dir(g_raw, cdir)
            if g_raw is None:
                break
        look = None if g_raw is None else nas_form(g_raw)
        if look is not None:   # a step on the share records nothing; the walk goes on
            _record_git_step(verb, args, Path(look), session)


def remember_claim(session_target, target, session):
    """A lock taken in ANOTHER checkout is remembered per session, so SessionEnd frees it with
    the session's own instead of leaving it to OWNER_TTL. Nothing to remember from a plain
    folder (no git dir of its own) or for the session's own checkout."""
    if VENDOR or not session_target.gitdir.exists() or target.gitdir.resolve() == session_target.gitdir.resolve():
        return   # another CLI's call takes no lock, so it has none to remember (VENDOR)
    path = session_target.state / f"claimed-{session}"
    path.parent.mkdir(parents=True, exist_ok=True)
    have = path.read_text().splitlines() if path.exists() else []
    key = str(target.gitdir.resolve())
    if key not in have:
        path.write_text("".join(f"{k}\n" for k in have + [key]))


# ---- Edit / Write / NotebookEdit: judged by the FILE's checkout (D2, coding-on-workflow) ----
#
# Until 2026-09-26 a write tool was judged against the session's own checkout, and any path
# outside it was allowed unconditionally: a home-repo session could edit household's primary on
# main, or the layer's, with no gate and no lock (is_write's relative_to test). Now the file's
# checkout decides — the same rule the Bash shape applies to `cd <X> && git …`: its main takes
# no write (bar resolving a merge in progress), a claude/* worktree takes its lock, a repo that
# never opted in (or is marked no-workflow) has no gate. The session's own checkout keeps the
# old path unchanged: SAME_CHECKOUT hands it back to main().
SAME_CHECKOUT = object()


def nearest_dir(path):
    """The existing directory a file would be written into — Write creates missing folders, so
    walk up to the first one that exists. None for a relative or unreadable path, or one under the NAS root
    (no_lookup)."""
    try:
        p = Path(os.path.expanduser(path))
        if not p.is_absolute():
            return None
        d = p.parent   # the folder's own: the name itself may link into the root
        while nas_form(d) is None:
            if on_nas(d):
                return None
            d = d.parent   # past a link loop that runs through the root: the first folder that can be looked up
        d = nas_form(d)
        while not d.is_dir():
            if d.parent == d:
                return None
            d = d.parent
        return d.resolve()
    except (OSError, RuntimeError):
        return None


def in_place_entries(workflow):
    """The workflow's `in_place` entries, normalized ("memory/" → "memory"); [] when absent."""
    entries = (workflow or {}).get("in_place")
    if not isinstance(entries, list):
        return []
    return [e.strip("/") for e in entries
            if isinstance(e, str) and e.strip("/") and e.strip("/") not in (".", "..")]


def main_route(toplevel, records):
    """"pr" or "vault" for a checkout's in-place `records` (this checkout's workflow.json, the same list the note names,
    sync.py's untracked overlay included), judged at origin's main (else the local one) by wharf's own libexec/pr's
    entries_route, the judge `pr route` prints: "vault" when one is a file git tracks there that its .gitignore does
    not ignore (knowledge-commit's repos), "pr" for git-ignored local state (a scope's knowledge home, a plain PR repo).
    "vault" when it cannot be told, today's note. In-process: no Python started per prompt."""
    try:
        r = next((ref for ref in (f"origin/{MAIN}", MAIN)
                  if subprocess.run(["git", "-C", str(toplevel), "rev-parse", "-q", "--verify", f"{ref}^{{commit}}"],
                                    capture_output=True, timeout=10).returncode == 0), None)
        if r is None or not records or common is None:
            return "vault"
        pr = common.load_source("checkpoint_pr_route", str(Path(__file__).resolve().parent.parent / "libexec" / "pr"))
        return "pr" if pr.entries_route(r, list(records), cwd=str(toplevel))[0] == "pr" else "vault"
    except (Exception, SystemExit):  # noqa: BLE001  # cq: broad-except a judge that fails keeps the vault's note
        return "vault"


def in_place_rel(workflow, rel):
    """Whether a path relative to the repo's top level is one of its in-place records."""
    return any(rel == e or rel.startswith(e + "/") for e in in_place_entries(workflow))


def in_place(workflow, toplevel, path):
    """Whether `path` (absolute, symlinks allowed — auto-memory reaches the vault through a
    link in ~/.claude/projects) is an in-place record of the checkout at `toplevel`."""
    look = nas_form(os.path.expanduser(path)) if path else None
    if not in_place_entries(workflow) or look is None:
        return False
    if walks() and no_lookup(os.path.expanduser(path)):   # a link there, or past a link loop, is not followed, so no record is proven
        return False
    try:
        rel = Path(look).resolve().relative_to(Path(toplevel).resolve())
    except (ValueError, OSError, RuntimeError):
        return False
    return in_place_rel(workflow, rel.as_posix())


def gated_dirt(workflow):
    """Dirty paths of the session's checkout that are not in-place records."""
    out = git("status", "--porcelain", "-z", check=False).stdout
    items, paths, skip = out.split("\0"), [], False
    for item in items:
        if skip:
            skip = False
            continue
        if len(item) < 4:
            continue
        skip = item[0] in "RC" or item[1] in "RC"  # the rename's source follows as its own field
        paths.append(item[3:])
    return [p for p in paths if not in_place_rel(workflow, p.rstrip("/"))]


def in_git_dir(path, cwd="."):
    """True when `path` is `.git` or lies inside a `.git` directory, before or after symlink resolution;
    in any case of its letters, as a Mac's disk opens `.GIT` too."""
    if not isinstance(path, str) or not path:
        return False
    raw = os.path.expanduser(path)
    norm = os.path.abspath(raw if os.path.isabs(raw) else os.path.join(cwd or ".", raw))
    if ".git" in os.path.normpath(norm).casefold().split(os.sep):
        return True
    look = nas_form(norm)
    if look is None:   # under the NAS root the text decides: a link elsewhere that leads to a .git there, by its name
        return ".git" in real_text(norm).casefold().split(os.sep)
    try:
        real = os.path.realpath(look)
    except (OSError, ValueError):   # a NUL or a lone surrogate: fail closed, as an unreadable path does
        return True
    return ".git" in os.path.normpath(real).casefold().split(os.sep)


def git_dir_reason(path):
    return (f"⛔ `{path}` is inside a `.git` directory — git's own config, hooks and refs are never "
            "edited directly by a file tool.")


def handle_file_write(tool_input, cwd, session):
    """None (allow), a deny, or SAME_CHECKOUT when the file is in the session's own checkout."""
    path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    if in_git_dir(path, str(cwd)):
        return deny(git_dir_reason(path))
    typed = str(Path(cwd) / os.path.expanduser(path))   # no `/` or `/.` at the end, `..` kept
    if path and nas_form(typed) is None:   # a lookup would meet the NAS root, and can freeze there (no_lookup)
        if ".git" in real_text(typed).casefold().split(os.sep):   # a link and a `..` may land in one
            return deny(git_dir_reason(path))
        # the name alone may link into the root, or a `..` a tool folds first may leave it: that folder's checkout
        # decides, as for any link; with neither, the file is outside every checkout
        folders = [os.path.dirname(p) for p in (typed, os.path.normpath(typed))]
        folder = next((d for d in folders if nas_form(d) is not None),
                      next((d for d in folders if not on_nas(d)), None))
        if folder is None:
            return None
        path = os.path.join(folder, os.path.basename(typed))
    d = nearest_dir(path)
    if d is None:
        return SAME_CHECKOUT
    target = Target(d)
    if not target.run("rev-parse", "--show-toplevel"):
        if (target.run("rev-parse", "--is-inside-git-dir") == "true"
                and target.run("rev-parse", "--is-bare-repository") != "true"):
            return deny(git_dir_reason(path))
        return None  # not in a repo: the scratchpad, a download, nothing to gate
    session_target = Target(cwd)
    if session_target.run("rev-parse", "--show-toplevel") and target.toplevel == session_target.toplevel:
        return SAME_CHECKOUT
    if target.workflow is None:
        return None
    if target.branch == target.main:
        if target.merging:
            return None  # resolving a merge in progress, as on one's own main
        if in_place(target.workflow, target.toplevel, path):
            return None  # a record written in place (auto-memory, the bulletin): no lock, no checkpoint
        return deny(worktree_required_reason(target.toplevel, target.main, via=cwd, workflow=target.workflow))
    # a pinned (detached) primary, written from another checkout: denied as main is (finding 6's re-review)
    if not target.branch and detached_primary(target.toplevel):
        return deny(pinned_reason(target.toplevel, target.main, via=cwd, workflow=target.workflow))
    went = target.moved
    if went:
        return deny(common.moved_reason(went, target.effective_branch))
    if target.locked_out(session):
        return deny(lock_reason(target.owner, target.toplevel, target.main, target.state))
    if not target.effective_branch.startswith("claude/"):
        return None  # a person's own branch, or another session's spawned worktree-*: not ours to lock
    owner = target.owner
    target.state.mkdir(parents=True, exist_ok=True)
    claim(target.state, session, target.effective_branch)
    try:
        raw_dir = _raw_step_dir(".", os.path.dirname(os.path.expanduser(path)))
        record_branch_session(target.state, _top_arg_for(target, raw_dir and Path(nas_form(raw_dir))), target.effective_branch, session)
    except Exception:  # cq: broad-except broad-silent a recording never changes the verdict
        pass
    remember_claim(session_target, target, session)
    if owner and owner.get("session") != session:
        return {"systemMessage": f"🔒 took over {target.toplevel} from {took_from(owner)}"}
    return None


def release_claimed(state, session):
    """Free the locks THIS session took in other checkouts (judge_bash), at its SessionEnd —
    only where the lock still names this session."""
    path = state / f"claimed-{session}"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        other = Path(line.strip()) / "claude" / "owner.json"
        try:
            if json.loads(other.read_text()).get("session") == session:
                other.unlink()
        except (OSError, ValueError):
            continue
    path.unlink(missing_ok=True)


def off_workflow(branch, busy):
    """A branch outside the workflow's vocabulary: not main (the primary checkout's
    permanent, always-clean resting state — PreToolUse denies writes there) and not
    claude/* (which auto-commits, in a worktree). Checkpoints go silently OFF here —
    this is the only thing that flags it. (2026-09-10: a stray `master` branch, created
    by a `git switch`/`checkout` typo during a /finish merge, sat like this for a full
    session.)"""
    return bool(branch) and branch != MAIN and not branch.startswith("claude/") and not busy


def env_link_line(toplevel):
    """A gitignored .env doesn't follow a worktree; scripts that read it then fail. Only
    worth saying in a project that has one."""
    env = os.path.join(toplevel, ".env")
    look = nas_form(env)
    if os.path.lexists(env) if look is None else os.path.exists(look):   # a link into the NAS by its name alone
        return "   ln -s \"$PWD/.env\" .claude/worktrees/<topic>/.env\n"
    return ""


def host_word(top=None, own=False):
    """This machine's name as TOP's branches and pull requests may carry it (common.host_word: a neutral
    stand-in in an open repo where the name holds a confidential scope's), or None where the scope
    registry does not read. TOP: this session's checkout by default. OWN: common.own_word, no other host's.
    A core from before the rule (modules install apart) gives the host's own name, as it did."""
    if not hasattr(common, "host_word"):
        return common.host_name()
    try:
        return (common.own_word if own else common.host_word)(top or ROOT)
    except common.HostWordError:
        return None


NO_WORD = "<no host word: the scope registry does not read, so no branch can be named; mend it first>"


def branch_recipe(topic="<topic>", top=None):
    """`claude/<host>/<date>-<topic>`, with this machine and today filled in. A branch names
    where it came from, because two machines mint them now and the owner reads the list on GitHub
    (D7, 2026-09-22); the date is filled so nothing is guessed. TOP is the checkout it is for.
    The word is own_word's: two hosts named after scopes may each type a recipe with one topic on
    one day, and the second push would be refused."""
    return f"claude/{host_word(top, own=True) or NO_WORD}/{datetime.date.today().isoformat()}-{topic}"


SPAWNED_PREFIX = "worktree-"


def _git_ok(top, *args):
    return subprocess.run(["git", "-C", str(top), *args], capture_output=True, text=True,
                          timeout=10).returncode == 0


def spawned(toplevel, branch):
    """A branch Claude Code named for a worktree it made itself, under .claude/worktrees/."""
    return branch.startswith(SPAWNED_PREFIX) and ".claude/worktrees" in Path(str(toplevel)).as_posix()


def adoptable(toplevel, branch, main):
    """True when `branch` is spawned() with nothing of its own yet: its tip on main or origin/main
    (a spawn starts from origin/<main>). False otherwise; None when git did not answer in time."""
    if not spawned(toplevel, branch):
        return False
    try:
        return any(_git_ok(toplevel, "merge-base", "--is-ancestor", "HEAD", ref) for ref in (main, f"origin/{main}"))
    except subprocess.TimeoutExpired:
        return None


def adopt_spawned(toplevel, branch, main, quiet=False):
    """(branch, note): a worktree Claude Code made itself, renamed onto the workflow at its first write.

    Claude Code puts every worktree it creates on `worktree-<slug>` (2.1.288 `worktreeBranchName`):
    a Remote Control host's `--spawn worktree` session (orchestration E2), `claude --worktree`,
    EnterWorktree with a name, an isolated subagent — all of them, intended. Only claude/*
    checkpoints, so without this such a session works with checkpoints off. At the first write,
    not at SessionStart (code review, 2026-10-02): a read-only session then leaves no branch and
    pushes nothing empty, and sync.py has brought main down by then. Never onto a name that
    exists. `quiet`: no note for a branch with commits of its own — PreToolUse would repeat it
    on every write; Stop says it, once a turn, beside the off-workflow nag. Never for another CLI's
    call (VENDOR): a rename is a write to the checkout's state, as a claim is."""
    if VENDOR:
        return branch, None
    can = adoptable(toplevel, branch, main)
    if can is None:
        return branch, f"⚠ git was too slow to tell whether {branch} can join the workflow; not renamed this time"
    if not can:
        if quiet or not spawned(toplevel, branch):
            return branch, None
        return branch, (f"⚠ {branch} has commits of its own, so it was not renamed to claude/* — "
                        f"checkpoints stay off here until it is (git branch -m {branch} {branch_recipe(top=toplevel)})")
    topic = re.sub(r"[^a-z0-9-]+", "-", branch[len(SPAWNED_PREFIX):].lower()).strip("-") or "session"
    if not host_word(toplevel):
        return branch, None if quiet else (f"⚠ {branch} was not renamed to claude/*: the scope registry does not read, so no "
                                           f"host word can be told; checkpoints stay off here until it does")
    # its name is the worktree's, which two hosts may both use on one day: own_word keeps them apart, unfetched pushes too
    new = made = branch_recipe(topic, toplevel)
    try:
        if hasattr(common, "is_standin") and common.is_standin(made.split("/")[1]):   # this host may have pushed it from another clone: a taken name
            for n in range(2, 100):
                if not _git_ok(toplevel, "show-ref", "--quiet", "--verify", f"refs/remotes/origin/{new}"):
                    break
                new = f"{made}-{n}"
        renamed = not _git_ok(toplevel, "show-ref", "--quiet", "--verify", f"refs/heads/{new}") \
            and _git_ok(toplevel, "branch", "-m", branch, new)
    except subprocess.TimeoutExpired:
        renamed = False
    if not renamed:
        return branch, f"⚠ could not rename {branch} to {new}; checkpoints stay off here"
    return new, f"🌿 {branch} → {new}: on the workflow now, checkpoints on"


# The knowledge repos, by folder name (lib/knowledge.py: atlas's `atlas/layer` and `atlas/vault`
# keys); none where the keys are absent, and such a checkout is judged like any other repo.
KNOWLEDGE_REPOS = knowledge.names() if common else ()


def in_place_line(workflow):
    entries = in_place_entries(workflow)
    if not entries:
        return ""
    return (f"Only its in-place records are written on {(workflow or {}).get('main') or 'main'} "
            f"directly ({', '.join(entries)} — in_place in .claude/workflow.json); this path is "
            f"not one of them.\n")


def worktree_required_reason(toplevel, main=None, via=None, workflow=None):
    """`via`: the session's cwd, when the write reached this checkout from elsewhere — a
    `cd`/`-C` (D8) or a file path in an Edit/Write (D2) — then the recipe names the checkout by
    its absolute path, since a relative one would resolve in the session's own tree. A
    knowledge repo gets knowledge-commit's recipe instead: a session pinned in its own
    worktree cannot run `git -C <that repo> worktree add` (gap review item 16, 2026-10-02)."""
    main = main or MAIN
    name = Path(str(toplevel)).name
    if via and name in KNOWLEDGE_REPOS:
        kc = shown_tool("knowledge-commit")
        return (f"⛔ This writes to {toplevel}, reached from a session in {via}, and that "
                f"checkout stays on {main} (rule: git-workflow). {in_place_line(workflow)}"
                f"Launch the change reviewed, through a branch:\n"
                f"   {kc} {name} --open <slug>\n"
                f"edit the file under the path it prints, then\n"
                f"   {kc} {name} --in <that path> -m \"…\"\n"
                f"which says what review it needs. Don't retry the same write here — it will be "
                f"denied again.")
    if via:
        return (f"⛔ This writes to {toplevel}, reached from a session in {via} (cd/-C, or a file path), which "
                f"stays on {main} — writes there are blocked like any other write on {main} "
                f"(rule: git-workflow; D8, 2026-09-25). Launching is the exception — `git merge`, "
                f"`git pull --ff-only`, or resolving a merge in progress — and this command "
                f"isn't that. Make the change on a claude/* branch instead: in this session's "
                f"own worktree if it is the same repo, or in a worktree of that repo:\n"
                f"   git -C {toplevel} worktree add {toplevel}/.claude/worktrees/<topic> "
                f"-b {branch_recipe(top=toplevel)} {main}\n"
                f"and run the write there (`cd <that worktree> && git …`). Don't retry the same "
                f"write here — it will be denied again.")
    return (f"⛔ The checkout {toplevel} stays on {main} — writes are blocked there so the user's "
            f"primary working copy never moves off it (rule: git-workflow). {in_place_line(workflow)}The one "
            f"exception is launching a finished branch: `git merge` itself is always allowed "
            f"on {main}, and once a merge is actually in progress (conflicts), so is "
            f"resolving it (add/commit/checkout/reset/restore/rm, and editing tracked "
            f"files) — but this command isn't part of that. Create a worktree and do the "
            f"work there instead:\n"
            f"1. git worktree add .claude/worktrees/<topic> -b {branch_recipe(top=toplevel)} {main}\n"
            f"{env_link_line(toplevel)}"
            f"2. EnterWorktree with path .claude/worktrees/<topic>\n"
            f"Don't retry the same write here — it will be denied again.")


def lock_reason(owner, toplevel, main=None, state=None):
    """Why a write here is refused. `state` (the worktree's claude/ dir) lets it say when the
    lock is autofinish's runner (R2): the panel the owner left is told what holds it, in the words
    its prompt note used, not offered a worktree recipe for work that is being launched."""
    main = main or MAIN
    run = common.autofinish_running(state, owner) if state is not None else None
    if run:
        return (f"⛔ {autofinish_running_line(run, owner.get('branch'))}. That session "
                f"holds this checkout's lock until the run ends, so writes "
                f"here are refused. Don't retry or work around this — tell the user.")
    idle = int((time.time() - owner.get("seen", 0)) / 60)
    return (f"⛔ This checkout ({toplevel}) belongs to another Claude session "
            f"({owner['session'][:8]}, on {owner.get('branch') or '?'}, active {idle} min ago). "
            f"Two sessions writing one folder mix each other's edits and commits, so writes "
            f"here are blocked. Don't retry or work around this — tell the user and offer:\n"
            f"1. Move this session to its own worktree (safe to do; rule: git-workflow):\n"
            f"   git worktree add .claude/worktrees/<topic> -b {branch_recipe(top=toplevel)} {main}\n"
            f"{env_link_line(toplevel)}"
            f"   then EnterWorktree with path .claude/worktrees/<topic>\n"
            f"2. Or close the other session; the lock frees when it exits "
            f"(or after {OWNER_TTL // 3600} h idle).")


# ---- the raw-branch sweep -------------------------------------------------------------

def sweep_raw_branches(common):
    """Delete claude/*-raw branches nothing needs any more (finish.md, "Nothing to finish?").
    A -raw is the pre-curation backup /finish makes right before merging; once the plain
    branch is gone (the merge launched, step 11 deleted it) and no worktree holds it, it is a
    leftover — 23 had piled up unswept by 2026-09-16. Refs are shared by every worktree, so
    this is repo-wide and the once-an-hour marker lives in the common git dir. Returns the
    names removed."""
    marker = common / "claude" / "raw-sweep"
    if marker.exists() and time.time() - marker.stat().st_mtime < SWEEP_EVERY:
        return []
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.touch()
    branches = git("for-each-ref", "--format=%(refname:short)", "refs/heads/").stdout.split()
    held = set(re.findall(r"^branch refs/heads/(\S+)$",
                          git("worktree", "list", "--porcelain").stdout, re.M))
    gone = []
    for name in branches:
        if not (name.startswith("claude/") and name.endswith("-raw")):
            continue
        if name[:-4] in branches or name in held:
            continue
        # When the REF last moved (`git branch -f` at /finish step 8) — not the tip's commit
        # date, which can be hours older than the merge the backup exists to undo.
        log = git("reflog", "show", "--date=unix", "-1", f"refs/heads/{name}", check=False).stdout
        found = re.search(r"@\{(\d+)\}", log)
        moved = int(found.group(1)) if found else int(
            git("log", "-1", "--format=%ct", f"refs/heads/{name}").stdout.strip() or 0)
        if time.time() - moved < RAW_GRACE:
            continue
        git("branch", "-D", name)
        gone.append(name)
    return gone


# ---- the prompt queue -----------------------------------------------------------------

def load_queue(path):
    try:
        entries = json.loads(path.read_text())
    except (OSError, ValueError):
        return []
    # Entries queued before the queue was session-aware are bare strings.
    return [e if isinstance(e, dict) else {"session": None, "prompt": e} for e in entries]


def save_queue(path, entries):
    if entries:
        path.write_text(json.dumps(entries[-MAX_PROMPTS:], ensure_ascii=False, indent=1))
    else:
        path.unlink(missing_ok=True)


def clean(prompt):
    return IDE_NOISE_RE.sub("", prompt).strip()


# ---- checkpoints ----------------------------------------------------------------------


def quote(text):
    text = clean(text)
    if len(text) > MAX_PROMPT_CHARS:
        text = text[:MAX_PROMPT_CHARS] + f"\n[… {len(text) - MAX_PROMPT_CHARS} more chars truncated]"
    return "\n".join(("> " + line).rstrip() for line in text.splitlines())


def build_message(summary, prompts, fallback, claude_made_it, session):
    lines = summary.strip().splitlines() if summary.strip() else [fallback]
    trailers = [l for l in lines if l.startswith(TRAILER)]
    if not trailers and (summary.strip() or claude_made_it):
        trailers = [DEFAULT_TRAILER]
    # Which session's hook made this checkpoint — /finish uses it to tell sessions apart.
    trailers.append(f"Claude-Session: {session[:8]}")
    parts = ["\n".join(l for l in lines if not l.startswith(TRAILER)).strip()]
    prompts = [p for p in prompts if clean(p)]
    if prompts:
        label = "Prompt:" if len(prompts) == 1 else "Prompts (oldest first):"
        parts.append(label + "\n" + "\n\n".join(quote(p) for p in prompts))
    parts.append("\n".join(trailers))
    return "\n\n".join(parts) + "\n"


def derive_summary(response):
    """Fall back to Claude's own chat response as the commit summary when it
    forgot to write commit-summary.md — costs no extra tokens, since the text
    already exists. Not pretty (no repo-style subject, no Deployed: line),
    but checkpoint commits are disposable: /finish reads diffs and rewrites
    all of this into real history anyway, so "useful for a human skimming
    `git log` later" is the only bar, not "well-formatted"."""
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", response)      # **bold**
    text = re.sub(r"^#{1,6}\s*", "", text, flags=re.M)    # # headers
    text = text.strip()
    if len(text) > MAX_DERIVED_LEN:
        text = text[:MAX_DERIVED_LEN].rsplit(" ", 1)[0] + " […]"
    return text


def _branch_repo_key(toplevel):
    """Repository key for TOPLEVEL: main checkout via git_checkout first, preserving symlinked PROJECTS keys."""
    raw = str(toplevel)
    try:
        top_res = Path(raw).resolve()
    except OSError:
        top_res = Path(raw)
    spellings = [raw]
    if ROOT:
        try:
            exp_root = Path(os.path.normpath(os.path.expanduser(str(ROOT))))
            for anc in [exp_root] + list(exp_root.parents):
                if anc.resolve() == top_res:
                    if str(anc) not in spellings:
                        spellings.append(str(anc))
                    break
        except OSError:
            pass
    main_co = common.git_checkout(raw) if common else None
    try:
        is_linked_wt = bool(main_co) and Path(main_co).resolve() != top_res
    except OSError:
        is_linked_wt = bool(main_co) and main_co != str(top_res)
    k_main = common.repo_key(main_co) if (common and main_co) else None
    if k_main and not k_main.startswith("/"):
        return k_main
    if common:
        for sp in spellings:
            if "/.claude/worktrees/" in sp or not is_linked_wt:
                k = common.repo_key(sp)
                if k and not k.startswith("/"):
                    return k
    if k_main:
        return k_main
    if common:
        for sp in spellings + [str(top_res)]:
            k = common.repo_key(sp)
            if k:
                return k
    return str(main_co or top_res).split("/.claude/worktrees/", 1)[0]


def record_branch_session(state, toplevel, branch, session, kind="write"):
    """Append (session, repo, branch, ts, kind) to <usage_data>/<host>/branch-sessions.jsonl once per
    (session, branch, kind class) in this worktree, detached so a stale NAS mount never stalls a hook. A child
    whose own key another child is writing exits at once (its per-key lock), so a blocked data file holds one
    waiting child per key; one with another key waits up to 15 s for the marker's lock, then exits, so a second key
    in one Bash call (a checkout -b then a branch -m) is written after the first, never dropped. KIND is `write` (a commit, a claim, a
    branch made or renamed) or `push`: trim fences a landing on a confidential session's writes, never its push."""
    if VENDOR or not state or not session or session == "unknown" or not branch or not branch.startswith("claude/"):
        return
    if os.environ.get("CLAUDE_HOOK_NO_BRANCH_LOG"):
        return
    try:
        marker = Path(state) / "branch-sessions-recorded"
        kind = "push" if kind == "push" else "write"
        key = f"{session}\t{branch}" + ("\tpush" if kind == "push" else "")
        if marker.is_file() and key in marker.read_text(encoding="utf-8", errors="ignore").splitlines():
            return
        ur = common.tool("usage-report") if common else None
        if not ur:
            return
        repo_val = _branch_repo_key(toplevel)
        ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        script = (
            "import sys\n"
            "sys.path[:] = [p for p in sys.path if p not in ('', '.')]\n"
            "import fcntl, hashlib, json, pathlib, time\n"
            "import importlib.machinery, importlib.util\n"
            "m = pathlib.Path(sys.argv[6])\n"
            "m.parent.mkdir(parents=True, exist_ok=True)\n"
            "k = m.with_name(m.name + '.' + hashlib.sha256(sys.argv[7].encode()).hexdigest()[:12] + '.lock')\n"
            "kfh = k.open('a')\n"
            "try:\n"
            "    fcntl.flock(kfh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
            "except OSError:\n"
            "    sys.exit(0)\n"
            "with m.open('a+', encoding='utf-8') as mfh:\n"
            "    end = time.monotonic() + 15\n"
            "    while True:\n"
            "        try:\n"
            "            fcntl.flock(mfh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
            "            break\n"
            "        except OSError:\n"
            "            if time.monotonic() > end:\n"
            "                sys.exit(0)\n"
            "            time.sleep(0.1)\n"
            "    mfh.seek(0)\n"
            "    if sys.argv[7] in mfh.read().splitlines():\n"
            "        sys.exit(0)\n"
            "    spec = importlib.util.spec_from_loader('usage_report', importlib.machinery.SourceFileLoader('usage_report', sys.argv[1]))\n"
            "    ur = importlib.util.module_from_spec(spec)\n"
            "    spec.loader.exec_module(ur)\n"  # cq: path-load the detached child loads usage-report by its path
            "    f = ur.data_dir() / ur.this_host() / 'branch-sessions.jsonl'\n"
            "    f.parent.mkdir(parents=True, exist_ok=True)\n"
            "    row = {'session': sys.argv[2], 'repo': sys.argv[3], 'branch': sys.argv[4], 'ts': sys.argv[5], 'kind': sys.argv[8]}\n"
            "    with f.open('a', encoding='utf-8') as fh:\n"
            "        fh.write(json.dumps(row) + '\\n')\n"
            "    mfh.write(sys.argv[7] + '\\n')\n"
        )
        p = subprocess.Popen(
            [sys.executable, "-B", "-c", script, str(ur), session, repo_val, branch, ts, str(marker), key, kind],
            cwd="/", stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        if os.environ.get("CHECKPOINT_BRANCH_LOG_WAIT"):
            p.wait(timeout=30)
    except (OSError, subprocess.SubprocessError, ValueError, RuntimeError, TypeError, AttributeError):
        return


KEEP_OUT = ":(top,glob,exclude)"


def kept_out(spec):
    """The path a KEEP_OUT pathspec of staging_args names."""
    return re.sub(r"\\(.)", r"\1", spec[len(KEEP_OUT):], flags=re.S)


def _git_names(top, *args, env=None):
    """The NUL-ended names (or values) a git command in `top` prints, byte for byte: text mode would
    rewrite a name's carriage return. Raises on a failure, and past 30 seconds."""
    r = subprocess.run(["git", "-C", str(top), *args], capture_output=True, check=True, timeout=30, env=env)
    return [n for n in os.fsdecode(r.stdout).split("\0") if n]


def staging_args(top):
    """`git add`'s arguments that stage what plain `git status` shows in `top` and nothing git's config
    hides there (sync.py's D5). `-u` where status.showUntrackedFiles hides untracked files, else `-A`. Both
    flags stage a submodule's new commit that `ignore = all` hides, so each such path is kept out by name:
    one whose worktree column shows only once the setting is overruled. Its first letter is escaped beside
    the wildcards: `git add -A` refuses a plain name under an ignored folder, even to leave it out (git
    2.43). Raises when git cannot say."""
    key = "status.showUntrackedFiles"
    value = (_git_names(top, "config", "--null", "--default=normal", "--get", key)   # a key with no value is true, an
             or _git_names(top, "config", "--null", "--type=bool", "--get", key) or [""])[0]   # empty one false
    if value.lower() in ("no", "false", "off", "0", ""):
        flag = "-u"
    elif value in ("normal", "all") or value.lower() in ("true", "yes", "on", "1"):
        flag = "-A"
    else:
        raise ValueError(f"{key} is {value!r}")
    shown, pointers = ({n[3:] for n in _git_names(top, "--no-optional-locks", "status", "--porcelain", "-z",
                                                  "--no-renames", "-uno", *more) if n[1] != " "}
                       for more in ((), ("--ignore-submodules=dirty",)))
    hidden = [KEEP_OUT + re.sub(r"^.|[*?[\\]", r"\\\g<0>", n, flags=re.S) for n in sorted(pointers - shown)]
    return (flag, "--", *hidden) if hidden else (flag,)


def refusal(staged, gone=()):
    """Why a commit of these names is refused, or None. Printable, whatever bytes a name holds. A name
    under one of `gone`, the forbidden names the commit deletes, is refused with them: a `.env` that
    became a folder still holds the secrets."""
    bad = ", ".join(p for p in staged if is_forbidden(p) or any(str(q) in gone for q in Path(p).parents))
    bad = bad.encode("utf-8", "replace").decode()
    return f"⚠ checkpoint REFUSED — would commit {bad}. Nothing committed; fix .gitignore." if bad else None


def refused_save(top, env=None, push=True):
    """refusal() for D5's save of the index in `top` (`env` may name another). A deletion is no secret
    committed, but the save's push publishes every commit not on origin yet, so a save is refused while
    one of those holds a forbidden name, unless the save stays local (`push` False: kept_local). Beside a deletion a
    file in a folder of a forbidden name counts too, as in refusal(); alone it does not, as in every other
    checkpoint. `-c`: a merge counts for what it added itself, never for what it brought from main."""
    def staged(kind):
        return _git_names(top, "diff", "--cached", "--ignore-submodules=none", "--no-renames",
                          f"--diff-filter={kind}", "--name-only", "-z", env=env)

    def answers(*args):
        return subprocess.run(["git", "-C", str(top), *args], capture_output=True, timeout=30).returncode == 0

    out = {p for p in staged("D") if is_forbidden(p)}
    refused = refusal(staged("d"), out)
    if refused:   # .gitignore does not reach a file already staged
        return f"{refused} If staged: git reset -- <path>"
    # publish()'s own question, so an origin with a push address alone counts; a branch may have no commit yet
    if push and answers("remote", "get-url", "origin") and answers("rev-parse", "-q", "--verify", "HEAD"):
        held = {p for p in _git_names(top, "log", "-c", "--root", "--no-show-signature", "--format=", "--name-only",
                                      "--no-renames", "--diff-filter=d", "-z", "HEAD", "--not", "--remotes=origin",
                                      "--")   # a file named HEAD makes the bare word ambiguous
                if is_forbidden(p) or (out and any(is_forbidden(str(q)) for q in Path(p).parents if q.name))}
        if held:
            names = ", ".join(sorted(held)).encode("utf-8", "replace").decode()
            return (f"⚠ checkpoint REFUSED — would push {names}, which a commit not on origin yet holds. Nothing "
                    "committed; take it out of that commit (git reset --soft to before it, or a rebase).")
    return None


def checkpoint(summary_path, prompts, fallback, claude_made_it, session, response="", add=None, push=True):
    """Commit everything, or what `add` (staging_args) stages (`push`: refused_save's). Returns (note for
    the user, whether a commit was made)."""
    git("add", *(add or ("-A",)))
    if add:   # a staged submodule commit that `ignore = all` hides is committed too, so it is named here
        staged = _git_names(ROOT, "diff", "--cached", "--ignore-submodules=none", "--name-only", "-z")
    else:
        staged = [p for p in git("diff", "--cached", "--name-only", "-z").stdout.split("\0") if p]
    if not staged:
        return None, False
    refused = refused_save(ROOT, push=push) if add else refusal(staged)
    if refused:
        git("reset", "-q")
        return refused, False
    summary = summary_path.read_text() if summary_path and summary_path.is_file() else ""
    derived = False
    if not summary.strip() and response.strip():
        summary = derive_summary(response)
        derived = True
    message = build_message(summary, prompts, fallback, claude_made_it, session)
    # a torn registry never costs the work its commit, nor does a core from before the rule (git's own identity)
    ident = common.commit_names(ROOT, "checkpoint") if hasattr(common, "commit_names") else None
    git("commit", "-q", "-F", "-", input=message, env={**os.environ, **ident} if ident else None)
    gd = git("rev-parse", "--absolute-git-dir", check=False).stdout.strip()
    tl = git("rev-parse", "--show-toplevel", check=False).stdout.strip()
    br = git("symbolic-ref", "--quiet", "--short", "HEAD", check=False).stdout.strip()
    if gd and tl and br:
        record_branch_session(Path(gd) / "claude", Path(tl), br, session)
    if summary_path:
        summary_path.unlink(missing_ok=True)
    sha = git("rev-parse", "--short", "HEAD").stdout.strip()
    subject = message.splitlines()[0]
    if not summary.strip() and claude_made_it:
        return f"⚠ checkpoint {sha} has NO SUMMARY — {subject}", True
    if derived:
        return f"✓ checkpoint {sha} (summary derived from chat) — {subject}", True
    return f"✓ checkpoint {sha} — {subject}", True


# ---- publishing ------------------------------------------------------------------------

def has_upstream(branch):
    return git("rev-parse", "--abbrev-ref", f"{branch}@{{u}}", check=False).returncode == 0


def open_wip_pr(branch, session):
    """A `WIP:` pull request for a branch on its first push, so the work is readable on a
    phone — a branch alone is a name in a list. Returns its URL or None. Quiet on every
    failure: no token, no GitHub remote, offline, or a PR already open."""
    if os.environ.get("CLAUDE_HOOK_NO_GITHUB") or forge_here() != "github":
        return None  # forge `git`: a plain remote holds the branch, and there is no PR to open (S3)
    slug = common.repo_slug(git("remote", "get-url", "origin", check=False).stdout.strip())
    tok = common.token() if slug else None
    if not tok or common.find_pr(slug, branch, tok):
        return None
    topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", branch.rsplit("/", 1)[-1]).replace("-", " ")
    body = (f"Agent work in progress on **{host_word() or 'a host unnamed here'}**, session `{session[:8]}`.\n\n"
            f"Checkpoints are committed here every turn; `/finish` rewrites the history and drops the "
            f"WIP before this is ready to merge.\n\nOpened by wharf's `hooks/checkpoint.py`.")
    pr = common.open_pr(slug, branch, MAIN, f"WIP: {topic}", body, tok)
    return pr.get("html_url") if pr else None


_FORGE = {}


def forge_here():
    """This checkout's forge (common.forge, github-optional): `none` | `git` | `github`, read once per
    checkout and main a run (sync.py tends several checkouts in one process). A fault reads `github`,
    today's path: the push and the PR lookup then behave as before S3."""
    key = (str(ROOT), MAIN)
    if key not in _FORGE:
        try:
            _FORGE[key] = common.forge(ROOT, MAIN)
        except Exception:  # noqa: BLE001  # cq: broad-except a reader's fault never costs the push
            _FORGE[key] = "github"
    return _FORGE[key]


def offered(state):
    """The HEAD the last push attempt was made at ('' before any, or from a marker older than
    2026-10-19, which held nothing)."""
    try:
        return (state / "pushed").read_text().strip()
    except OSError:
        return ""


SPENT_NAME = "spent.json"  # never `landed`: the common git dir's claude/ holds branches.py's record of that name


def landed(state, branch, ask=True):
    """GitHub's word that this branch already launched — {"branch", "number", "url", "origin"} of a
    pull request from it, into MAIN, that merged while none from it is open (common.landed_pr) — or
    None. A yes is kept in the state dir's SPENT_NAME, per branch name, with the origin ref it was
    seen beside, so a spent worktree costs one lookup, not one per turn; once that ref moves
    (someone pushed the branch by hand, as a reopened PR would) the yes is asked again, so an open
    PR wins here too. A no is asked again at the next push, since an open PR may merge meanwhile.
    A PR whose merge commit HEAD already holds is no yes: the branch forked from main after that
    landing, new work under a reused name. `ask=False` reads the kept yes only (the prompt-time
    context, sync after publish). None on every GitHub failure: the push goes ahead, as before."""
    marker = state / SPENT_NAME
    remote = git("rev-parse", "--verify", "-q", f"refs/remotes/origin/{branch}", check=False).stdout.strip()
    try:
        held = json.loads(marker.read_text())
        if held.get("branch") == branch and held.get("number") and held.get("origin", remote) == remote:
            return held
    except (OSError, ValueError, AttributeError):
        pass
    if not ask or os.environ.get("CLAUDE_HOOK_NO_GITHUB"):
        return None
    slug = common.repo_slug(git("remote", "get-url", "origin", check=False).stdout.strip())
    tok = common.token() if slug else None
    pr = common.landed_pr(slug, branch, tok, base=MAIN) if tok else None
    if not pr or not pr.get("number"):
        return None
    merged = pr.get("merge_commit_sha")
    if merged and git("merge-base", "--is-ancestor", merged, "HEAD", check=False).returncode == 0:
        return None
    held = {"branch": branch, "number": pr["number"], "url": pr.get("html_url") or "", "origin": remote}
    try:
        marker.write_text(json.dumps(held) + "\n")
    except OSError:
        pass
    return held


def spent_note(branch, held):
    """What a session in a landed branch's worktree hears instead of a push. The recipe names the
    main checkout absolutely: run from inside the spent worktree, a relative path would nest the
    new worktree in it (as worktree_required_reason's via= form says)."""
    top = main_checkout() or Path(ROOT)
    return (f"⛔ not pushed: {branch} already landed as #{held['number']}"
            + (f" ({held['url']})" if held.get("url") else "")
            + " — this worktree is spent; its new commits stay local. Start new work on a fresh branch:\n"
            f"   git -C {top} worktree add {top}/.claude/worktrees/<topic> -b {branch_recipe(top=top)} {MAIN}")


def spent_context(branch, held):
    """The model's copy of spent_note: a Stop note reaches the owner's screen only."""
    return (spent_note(branch, held).replace("⛔ not pushed: ", "The checkpoint hook no longer pushes this branch: ")
            + ", then EnterWorktree. Tell the user; do not push this branch by hand.")


def publish(state, branch, session, force=False, lock_wait=PUSH_TIMEOUT + 5, hold=None):
    """Push this claude/* branch to origin (see PUSH_EVERY). Returns a note or None.
    Never a branch whose PR already merged (landed()): the push would put its checkpoint history
    back on origin and the first-push path would open a WIP PR of work main has (regatta#171).
    One push of a checkout at a time (PUSH_LOCK): a push that cannot have the lock in `lock_wait`
    steps back, its marker untouched, rather than push the same ref beside another (git's ref lock
    would refuse one, a false failure). `hold`: a callable re-judged under the lock (the plain verb's
    push_held; the Stop's, sync's and /move's end_held); a reason it returns stops it. The mid-turn
    child's side-ref push (publish_wip) shares the lock though it writes another ref: a Stop meeting it
    waits, a delay and no loss."""
    if not branch.startswith("claude/") or os.environ.get("CLAUDE_HOOK_NO_PUSH"):
        return None
    if git("remote", "get-url", "origin", check=False).returncode != 0:
        return None
    if forge_here() == "none":
        return None  # the repo says it has no remote to use (github-optional S3): no push, and no note
    first = not has_upstream(branch)
    marker = state / "pushed"
    if not first:
        if not force and marker.exists() and time.time() - marker.stat().st_mtime < PUSH_EVERY:
            return None
        if git("rev-list", "--count", f"{branch}@{{u}}..HEAD", check=False).stdout.strip() in ("", "0"):
            return None
    lock = push_lock(state, lock_wait)
    if lock is None:
        return f"↷ push of {branch} stepped back: another push from this checkout is under way"
    try:
        # Before the attempt: a failing origin is retried in PUSH_EVERY, not every turn. The marker
        # holds the HEAD it was written at, so a Stop can tell a commit no push has been offered yet
        # (offered(), below) from one a failing origin already refused.
        head = git("rev-parse", "HEAD", check=False).stdout.strip()
        told = offered(state) == head
        spent = landed(state, branch)
        if spent:  # said once per new commit it strands; a forced push (session end, sync) always hears it
            marker.write_text(head + "\n")
            return None if told and not force else spent_note(branch, spent)
        why = hold() if hold else None  # last, so a rewrite begun during landed()'s lookup still stops it
        if why:  # nothing offered: the marker stays, so the spacing and the next Stop's fresh are untouched
            return f"not pushed: {branch} — {why}"
        marker.write_text(head + "\n")
        try:
            r = subprocess.run(["git", "push", "-q", "-u", "origin", branch], cwd=ROOT,
                               capture_output=True, text=True, timeout=PUSH_TIMEOUT)
        except subprocess.TimeoutExpired:
            return f"⚠ push of {branch} timed out — origin unreachable?"
    finally:
        lock.close()
    if r.returncode:
        return f"⚠ push of {branch} failed: {push_error(r.stderr)[:160]}"
    # The WIP PR once per worktree, not only on the first push: a branch that arrives with an
    # upstream — a seed (`pickup seed` pushes it), or one `pickup` checked out with --track on
    # the other machine — never has a "first" push here (review 2026-09-29, the real seed
    # doc-answers-carry had no PR). The marker keeps it to one GitHub lookup per worktree.
    checked = state / "pr-checked"
    if first or not checked.exists():
        checked.touch()
        url = open_wip_pr(branch, session)
        if first:
            return f"↑ {branch} is on origin" + (f" — PR {url}" if url else "")
        return f"↑ {branch}: PR {url}" if url else None
    return None


def push_lock(state, wait=PUSH_TIMEOUT):
    """An exclusive lock on the state dir's PUSH_LOCK, waited for up to `wait` s, or None when it
    could not be had in time (publish then steps back). Closing frees it."""
    import fcntl
    try:
        fh = open(state / PUSH_LOCK, "w")
    except OSError:
        return open(os.devnull, "w")  # an unwritable state dir: no lock to take, the push goes ahead
    deadline = time.time() + wait
    while True:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fh
        except OSError:
            if time.time() >= deadline:
                fh.close()
                return None
            time.sleep(0.2)


def push_error(stderr):
    """The line of a failed push that says why: git ends a refused push with `hint:` lines, so the
    last line alone read "hint: (e.g., 'git pull ...') before pushing again" for a non-fast-forward."""
    lines = [ln.strip() for ln in (stderr or "").strip().splitlines() if ln.strip()]
    why = next((ln for ln in lines if "rejected]" in ln), None) \
        or next((ln for ln in lines if ln.startswith(("error:", "fatal:"))), None)
    if why and ("non-fast-forward" in why or "fetch first" in why):
        why += " — not forced"
    return why or (lines or ["?"])[-1]


# ---- mid-turn: a long turn's commits reach origin before it ends ------------------------------
# Why (2026-11-01): publish() ran at Stop and SessionEnd only, and an unattended run is one turn —
# the principal tier's S6 run built 22 commits over 8 h, pushed none, and dispatch ended it at
# DISPATCH_MAX_H with its branch on GitHub still at the seed; a dead host would have lost the work.
# The overlay wires this hook to UserPromptSubmit, PreToolUse, Stop and SessionEnd, no PostToolUse,
# so a commit made mid-turn goes out at the next Bash or write call's PreToolUse: the cheap checks
# here (the checkout read from `.git` with no fork, then the WIP_PUSHED marker and a
# once-a-MIDTURN_CHECK_EVERY marker, so between full checks a call pays two stats and no git; the
# full check, about eight git calls, runs once a minute), the push itself in a detached
# `checkpoint.py push … --spaced`, so no tool call waits on origin and a slow origin never trips the
# guard's fail-closed timeout.
# WHERE it goes (run-push-midturn, D1-B, the owner 2026-11-06): a side ref, `refs/wip/<branch>`
# (WIP_NS), never the branch. The first design pushed the branch itself, and then (1) a later rewrite
# in the turn (`--amend`, a rebase) left origin non-fast-forward and every push after refused until
# /finish, the session never told; (2) a ready PR's automerge or a `hold` PR's CI started on every
# half-done head, so a build whose `check --ci` had readied its PR got no mid-turn push at all; and
# (3) a rewrite's race with the child had to be fenced by reading command text (REWRITE_RE). A side
# ref is none of a branch: no PR, no automerge, no CI, and not a name branch scanners (autofinish,
# pickup, sync, helm's board) read as work. The child force-pushes it (`+<sha>:refs/wip/<branch>`):
# it holds only this checkout's newest head, which a rewrite is allowed to replace. A vendor launcher's
# snapshot (wharf-runs' vendorcheckpoint.py, through publish_wip's head=) is pushed under an explicit lease
# instead (`--force-with-lease=<ref>:<the remote it last saw>`), never forced, so an old host never replaces a
# successor's work; work that loses the lease, or that a restore cannot apply, goes to an immutable sibling,
# `refs/wip/claude/recovery-<sha>` (an absent-ref lease). The branch itself
# is pushed by the Stop, SessionEnd and `push --end` alone, as before, never forced, and the
# `pushed` marker and `@{u}` stay the real branch's, so the Stop's paging of the answer docs needs no
# memory of the mid-turn push. Every repo's pre-push template allows `refs/wip/claude/**` (a push,
# never a deletion); a repo whose copy predates that refuses the child, which logs it once per HEAD.
# A rebase or merge under way, /finish, /move and another session's lock still stop the child
# (push_held, re-judged under the push lock).
# Recovering from a side ref: a Claude run's is read back by hand (the branch is the Stop's): after a host's death,
# `git fetch origin +refs/wip/<branch>:refs/remotes/wip/<branch>` and branch from it. A vendor build's next run
# reads its snapshot back itself (vendorcheckpoint's restore) and retires it to the branch's head once the work is
# committed; a recovery ref is read by hand. Nothing prunes either, and a Claude side ref keeps the last mid-turn
# head, one a later amend dropped too (issue [run-push-followups] (ab)).
WIP_NS = "refs/wip/"
WIP_PUSHED = "wip-pushed"   # the HEAD the side ref was last offered at (its mtime: the PUSH_EVERY spacing)
MIDTURN_OFF_ENV = "CLAUDE_HOOK_NO_MIDTURN_PUSH"   # the suites: no detached push behind every Bash case
MIDTURN_WAIT_ENV = "CLAUDE_HOOK_MIDTURN_WAIT"     # the suites' own cases: wait for the child
MIDTURN_CHECKED = "midturn-checked"   # touched when the full check ran; another waits MIDTURN_CHECK_EVERY
MIDTURN_CHECK_EVERY = 60
PUSH_LOG = "push.log"
PUSH_LOG_MAX = 64 * 1024
PUSH_LOCK = "push.lock"          # held around the git push itself (publish)
MIDTURN_LOCK = "midturn.lock"    # held by a mid-turn child for its whole run
# The HEAD `push --end` held back for an unheld ready PR (a run ended unfinished). push_held reads it, so
# the SessionEnd that dispatch's own SIGTERM sets off, a push_later child and any later Stop at that same
# HEAD leave origin alone too; a new commit moves HEAD past it (the finish review of run-push-midturn: the
# brake was undone by SessionEnd's forced publish, reproduced in a scratch repo).
END_HELD = "end-held"


def end_held(state):
    """Why HEAD must stay off origin because `push --end` held it back there, or None. Every road that
    pushes reads it: push_held's callers, the Stop's publish, stale_link_block's, sync's push_left and
    pickup's two /move pushes (run-push-midturn's landing reviews: the Stop, sync and /move pushed a held HEAD)."""
    try:
        held = (state / END_HELD).read_text().strip()
    except OSError:
        return None
    if held and held == git("rev-parse", "HEAD", check=False).stdout.strip():
        # the hook's own path, spelt whole: checkpoint.py is on no PATH (the fifth landing review)
        top = git("rev-parse", "--show-toplevel", check=False).stdout.strip() or "<worktree>"
        return (f"its run ended with a ready PR at {held[:8]}, half-done (push --end held it back) — label the PR "
                f"hold or make it a draft and run `python3 {Path(__file__).resolve()} push {top} --end`, or commit on")
    return None


def kept_local(top, main, state, branch):
    """(end_held's reason or None, whether D5's save in `top` stays off origin), read before the save: publish()'s
    lasting refusals, a head `push --end` held back, a forge of `none`, a landing GitHub already told of. Not
    CLAUDE_HOOK_NO_PUSH: that save is pushed at a later start. Points this module at `top` and `main`."""
    global ROOT, MAIN
    ROOT, MAIN = str(top), main
    held = end_held(state)
    return held, bool(held or forge_here() == "none" or landed(state, branch, ask=False))


def landed_kept(state, branch):
    """landed(), asking GitHub, and only where the yes is on disk too: publish() then reads the same answer."""
    state.mkdir(parents=True, exist_ok=True)
    return bool(landed(state, branch) and landed(state, branch, ask=False))


def push_held(state, session, side_ref=False):
    """Why this checkout's branch must not be pushed now, or None: the same holds SessionEnd's
    push keeps (a rebase or merge under way, /finish rewriting it, the branch moved on, another
    session's lock). `session` None skips the lock."""
    gitdir = state.parent
    busy = next((m for m in BUSY_MARKERS if (gitdir / m).exists()), None)
    if busy:
        return f"a {busy} is under way"
    try:  # one older than FINISHING_TTL is an abandoned /finish, as main() reads it (not removed here)
        if time.time() - (state / "finishing").stat().st_mtime <= FINISHING_TTL:
            return "/finish is rewriting it"
    except OSError:
        pass
    if common.moved(state):
        return "it moved on elsewhere (/move)"
    why = None if side_ref else end_held(state)
    if why:
        return why
    owner = read_owner(state)
    if session is not None and held_by_other(owner, session):
        return f"session {str(owner.get('session'))[:8]} holds this checkout"
    return None


def origin_ref(branch):
    """The ref naming origin's copy of `branch`: its upstream, else `refs/remotes/origin/<branch>` (a branch
    made `--no-track` from it, as dispatch makes a run's on the receiving host), else None (never pushed)."""
    if has_upstream(branch):
        return f"{branch}@{{u}}"
    ref = f"refs/remotes/origin/{branch}"
    return ref if git("rev-parse", "--verify", "-q", ref, check=False).returncode == 0 else None


def checkout_of(root):
    """(top, git dir) of the checkout holding `root`, read from the `.git` dir or a worktree's `.git`
    file with no git call (a Bash call's PreToolUse pays for every fork), or None."""
    try:
        here = Path(root).resolve()
    except OSError:
        return None
    for d in (here, *here.parents):
        g = d / ".git"
        try:
            if g.is_dir():
                return d, g
            if g.is_file():
                txt = g.read_text().strip()
                if txt.startswith("gitdir:"):
                    gd = Path(txt[len("gitdir:"):].strip())
                    return d, gd if gd.is_absolute() else (d / gd).resolve()
                return None
        except OSError:
            return None
    return None


PR_UNKNOWN = "unknown"   # ready_pr: GitHub was asked and did not answer


def ready_pr(branch):
    """This branch's open pull request when it is ready (not a draft), None when it has none or a draft, and
    PR_UNKNOWN when GitHub was asked and did not answer: automerge.yml merges an unheld ready PR on any push
    once its check passes, so a push of a run's half-done head would land it, and a `hold` one starts CI on
    every push, CircleCI's Linux share included (round 3's and 4's reviews). A brake against automerge fails
    closed (round 5's review): only no token, no GitHub origin or CLAUDE_HOOK_NO_GITHUB (nothing to ask) read
    as no PR."""
    if os.environ.get("CLAUDE_HOOK_NO_GITHUB"):
        return None
    try:
        slug = common.repo_slug(git("remote", "get-url", "origin", check=False).stdout.strip())
        tok = common.token() if slug else None
        if not tok:
            return None
        from urllib.parse import quote
        st, prs = common.api("GET", f"/repos/{slug}/pulls?state=open&per_page=5&head="
                                    f"{slug.split('/')[0]}:{quote(branch, safe='')}", tok=tok)
    except Exception:
        return PR_UNKNOWN
    if st != 200 or not isinstance(prs, list):
        return PR_UNKNOWN
    pr = prs[0] if prs else None
    return pr if isinstance(pr, dict) and not pr.get("draft") else None


def pr_held(pr):
    """A PR labelled `hold`: automerge never merges it."""
    return any((lb or {}).get("name") == "hold" for lb in (pr.get("labels") or []))


def midturn_push(session, command=""):
    """From a Bash or write call's PreToolUse: start a detached spaced push of this checkout's claude/*
    branch's head to its side ref (WIP_NS) when it holds commits origin lacks. True when one was started.
    `command`: a Bash call's own text; one that pushes starts none."""
    if os.environ.get("CLAUDE_HOOK_NO_PUSH") or os.environ.get(MIDTURN_OFF_ENV):
        return False
    found = checkout_of(ROOT)
    if not found:
        return False
    top, state = found[0], found[1] / "claude"
    try:
        if time.time() - (state / WIP_PUSHED).stat().st_mtime < PUSH_EVERY:
            return False
    except OSError:
        pass  # no side-ref push offered from here yet
    if not state.is_dir():
        return False
    checked = state / MIDTURN_CHECKED
    try:
        if time.time() - checked.stat().st_mtime < MIDTURN_CHECK_EVERY:
            return False
    except OSError:
        pass
    # after the two stats, which turn away almost every call: a big heredoc pays these scans once a minute
    if PUSH_ANY_RE.search(command):
        return False
    checked.touch()
    if load_workflow(top) is None:
        return False
    branch = git("symbolic-ref", "--quiet", "--short", "HEAD", check=False).stdout.strip()
    ref = origin_ref(branch) if branch.startswith("claude/") else None
    if not ref or push_held(state, session) or landed(state, branch, ask=False):
        return False  # a kept "it landed" (no network): its note is the Stop's, once a commit
    if git("rev-list", "--count", f"{ref}..HEAD", check=False).stdout.strip() in ("", "0"):
        return False
    if wip_offered(state) == git("rev-parse", "HEAD", check=False).stdout.strip():
        return False  # offered at this very HEAD (sent or refused): the next commit tries again
    log = state / PUSH_LOG
    try:
        if log.stat().st_size > PUSH_LOG_MAX:
            log.write_text("")
    except OSError:
        pass
    with open(log, "a") as fh:
        child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "push", str(top),
                                  "--session", session or "unknown", "--spaced"] + (["--vendor", VENDOR] if VENDOR else []),
                                 stdin=subprocess.DEVNULL, stdout=fh, stderr=subprocess.STDOUT,
                                 cwd="/", start_new_session=True)
    if os.environ.get(MIDTURN_WAIT_ENV):
        child.wait(PUSH_TIMEOUT + 30)
    return True


def push_verb(argv):
    """`checkpoint.py push <worktree> [--session S] [--spaced] [--vendor CLI] [--wait S]`: push that checkout's claude/* branch
    now, through publish() — never --force, never a branch that landed — and print one line saying
    what happened. --spaced is the mid-turn child: it pushes the head to the side ref (publish_wip),
    never the branch, so no PR is asked about; WIP_PUSHED's PUSH_EVERY holds, and each line is stamped
    for the state dir's push.log. Without it the branch is pushed and the spacing is skipped. --end is dispatch's, before it stops
    a run (its lifetime, `dispatch --end`): an unheld ready PR holds it back too, exit 3, since a run ended
    unfinished has a half-done head; a `hold` one is pushed. Either fails closed when GitHub does not answer
    (PR_UNKNOWN). A repo that never opted in is not pushed (the hook
    pushes only where it was asked to). --vendor: the CLI the spawning call came from (held_by_other's
    VENDOR); --wait: how long to wait for another push of this checkout (PUSH_LOCK) before stepping back. Exit 0 when origin
    holds the branch's HEAD afterwards, or when it stepped back (another push of this checkout under
    way, or for a --spaced child the spacing not up: nothing was tried); 3 when it did not push (held, refused, not a checkout); 2 on usage;
    any other code, Python's 1 included, is a crash: could not tell (AGENTS.md, "a probe's refuse exit")."""
    global ROOT, MAIN, VENDOR
    import fcntl
    args, session, spaced, end = list(argv), None, False, False
    if "--spaced" in args:
        args.remove("--spaced")
        spaced = True
    if "--end" in args:
        args.remove("--end")
        end = True
    wait = PUSH_TIMEOUT + 5
    if "--wait" in args:
        i = args.index("--wait")
        try:
            wait = float((args[i + 1:i + 2] or ["x"])[0])
        except ValueError:
            print("usage: --wait takes seconds", file=sys.stderr)
            return 2
        del args[i:i + 2]
    if "--vendor" in args:
        i = args.index("--vendor")
        VENDOR = (args[i + 1:i + 2] or [""])[0]
        del args[i:i + 2]
    if "--session" in args:
        i = args.index("--session")
        session = (args[i + 1:i + 2] or [""])[0] or None
        del args[i:i + 2]
    if len(args) != 1 or (spaced and end):  # together, --spaced's side-ref road would skip --end's PR judgement and END_HELD
        print("usage: checkpoint.py push <worktree> [--session S] [--spaced | --end] [--vendor CLI] [--wait S]", file=sys.stderr)
        return 2

    def say(line):
        print((time.strftime("%Y-%m-%d %H:%M:%S ") if spaced else "") + line, flush=True)

    ROOT = str(Path(args[0]).expanduser())
    if not Path(ROOT).is_dir():
        say(f"not pushed: {args[0]} is not a git checkout")
        return 3
    r = git("rev-parse", "--show-toplevel", "--absolute-git-dir", check=False)
    out = r.stdout.splitlines()
    if r.returncode or len(out) < 2:
        say(f"not pushed: {args[0]} is not a git checkout")
        return 3
    top, state = Path(out[0]), Path(out[1]) / "claude"
    wf = load_workflow(top)
    if wf is None:
        say(f"not pushed: {top} never opted in to the workflow (or says .claude/no-workflow)")
        return 3
    MAIN = wf.get("main") or "main"
    state.mkdir(parents=True, exist_ok=True)
    branch = git("symbolic-ref", "--quiet", "--short", "HEAD", check=False).stdout.strip()
    if not branch.startswith("claude/"):
        say(f"not pushed: {branch or 'a detached HEAD'} is no claude/* branch")
        return 3
    if spaced:  # one mid-turn child per checkout: a second one started meanwhile has nothing to add
        child = open(state / MIDTURN_LOCK, "w")
        try:
            fcntl.flock(child, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            say(f"not pushed: a mid-turn push of {branch} from here is under way")
            return 0
    earlier = None
    if end:  # --end judges the ready PR afresh (a hold label since, the PR closed); it writes END_HELD again if it holds
        try:
            earlier = (state / END_HELD).read_text()
        except OSError:
            pass
        (state / END_HELD).unlink(missing_ok=True)
    why = push_held(state, session)
    if why:
        if earlier:  # refused before it judged the PR: the earlier hold stands (the fourth landing review)
            (state / END_HELD).write_text(earlier)
        say(f"not pushed: {branch} — {why}")
        return 3
    ref = origin_ref(branch)
    if spaced:  # the side ref: no PR is asked about, since no branch moves (D1-B)
        code, line = publish_wip(state, branch, session, wait)
        say(line)
        return code
    if end and ref:
        pr = ready_pr(branch)
        if pr == PR_UNKNOWN:  # a brake against automerge fails closed; nothing marked, so the next check asks again
            # the run is about to end: SessionEnd's forced push must not undo the brake (the landing review)
            (state / END_HELD).write_text(git("rev-parse", "HEAD", check=False).stdout.strip() + "\n")
            say(f"not pushed: {branch} — GitHub did not say whether its PR is ready")
            return 3
        if pr and not pr_held(pr):  # a run ended unfinished: its head is half-done by definition (round 5's review)
            head = git("rev-parse", "HEAD", check=False).stdout.strip()
            (state / END_HELD).write_text(head + "\n")   # SessionEnd and push_later then hold it too
            say(f"not pushed: {branch}'s PR #{pr.get('number')} is ready — a half-done head would arm its automerge; "
                f"its commits stay in {top} at {head[:8]}")
            return 3
    before = git("rev-parse", "--verify", "-q", ref, check=False).stdout.strip() if ref else ""
    was = offer_stamp(state)
    note = publish(state, branch, session or "unknown", force=True, lock_wait=wait,
                   hold=lambda: push_held(state, session))
    line = note.splitlines()[0] if note else None   # one line: dispatch logs it whole
    head = git("rev-parse", "HEAD", check=False).stdout.strip()
    after = git("rev-parse", "--verify", "-q", f"{branch}@{{u}}", check=False).stdout.strip()
    if note and note.startswith("↷"):   # stepped back: nothing was offered, whatever origin holds
        if end:  # the session is about to stop: a detached verb pushes what the other push did not carry
            push_later(top, state, session or "unknown")
            line += "; a detached push takes the rest"
        say(line)
        return 0
    if note and note.startswith("not pushed:"):   # held under the lock
        say(line)
        return 3
    # the HEAD publish offered under the lock, if this call offered one: a commit made during the push is
    # no refusal, and an older offer (the last push's) proves nothing about this one
    sent = offered(state) if offer_stamp(state) != was else ""   # the marker rewritten: this call offered it
    if after and after in (head, sent):
        say((f"pushed {branch}: {before[:8] or 'new'}..{after[:8]}" if before != after
             else f"nothing to push: origin has {branch} at {after[:8]}")
            + (f"; HEAD moved on to {head[:8]} since" if after != head else "") + (f" ({line})" if line else ""))
        return 0
    say(line or f"not pushed: {branch} at {head[:8]}, origin at {after[:8] or 'nothing'}")
    return 3


def wip_ref(branch):
    """origin's side ref for a branch's mid-turn pushes: `refs/wip/claude/<host>/<date>-<topic>`."""
    return WIP_NS + branch


def wip_offered(state):
    """The HEAD the side ref was last offered at ('' before any), sent or refused alike."""
    try:
        return (state / WIP_PUSHED).read_text().strip()
    except OSError:
        return ""


def publish_wip(state, branch, session, lock_wait, *, head=None, spaced=True, expected=None, recovery=False):  # session None skips the owner check
    """The mid-turn child's push (D1-B): this checkout's HEAD onto origin's `refs/wip/<branch>`, forced (the
    side ref holds the newest head only, which a rewrite may replace), never the branch, its upstream or
    its `pushed` marker. Returns (exit code, one line). 0 when it pushed, had nothing to add or stepped back
    (WIP_PUSHED inside PUSH_EVERY, another push of this checkout under way); 3 when it did not push (held,
    refused, timed out). The HEAD is marked offered before the attempt, so a refusing origin (a repo whose
    pre-push predates the side ref) is tried again at the next commit, not every PUSH_EVERY for a turn.
    A supplied head is a vendor launcher's off-branch snapshot object; spaced=False is its final offer.
    Neither moves the branch or index. Its recovery side ref bypasses only END_HELD, which still holds
    the branch back from a ready PR, and spacing is judged again under the shared push lock.
    expected supplies an explicit remote lease ('' requires absence). recovery writes an immutable,
    content-addressed sibling ref when a vendor's old work conflicts with a successor's side ref."""
    if forge_here() == "none":
        return 0, "not pushed: this repo's forge is none"  # as publish(): no remote to use (github-optional S3)
    snapshot = head is not None   # a caller-made commit-tree object: never move HEAD or the builder's index
    ref = origin_ref(branch)
    head = head or git("rev-parse", "HEAD", check=False).stdout.strip()
    target = WIP_NS + "claude/recovery-" + head if recovery else wip_ref(branch)
    if recovery and (not snapshot or expected != ""):
        return 3, "not pushed: a recovery ref requires a snapshot and an absent-ref lease"
    if (not ref and not snapshot) or not head:
        return 3, f"not pushed: {branch} is not on origin"
    marker = state / WIP_PUSHED
    try:
        if spaced and time.time() - marker.stat().st_mtime < PUSH_EVERY:
            return 0, f"not pushed: {branch} was offered within PUSH_EVERY"
    except OSError:
        pass
    if not snapshot and git("rev-list", "--count", f"{ref}..HEAD", check=False).stdout.strip() in ("", "0"):
        return 0, f"nothing to push: origin has {branch} at {head[:8]}"
    lock = push_lock(state, lock_wait)
    if lock is None:
        return 0, f"↷ push of {branch} stepped back: another push from this checkout is under way"
    try:
        if spaced and marker.exists() and time.time() - marker.stat().st_mtime < PUSH_EVERY:
            return 0, f"not pushed: {branch} was offered within PUSH_EVERY"
        why = push_held(state, session, side_ref=snapshot)  # an END_HELD branch still permits its recovery side ref
        if why:
            return 3, f"not pushed: {branch} — {why}"
        marker.write_text(head + "\n")
        try:
            lease = [f"--force-with-lease={target}:{expected}"] if expected is not None else []
            spec = f"{head}:{target}" if lease else f"+{head}:{target}"
            # no terminal and no stdin: a credential prompt or a helper reading stdin must fail, never wait out the timeout
            r = subprocess.run(["git", "push", "-q", *lease, "origin", spec], cwd=ROOT, stdin=subprocess.DEVNULL,
                               env=dict(os.environ, GIT_TERMINAL_PROMPT="0"),
                               capture_output=True, text=True, timeout=PUSH_TIMEOUT)
        except subprocess.TimeoutExpired:
            return 3, f"⚠ push of {branch} to its side ref timed out — origin unreachable?"
    finally:
        lock.close()
    if r.returncode:
        return 3, f"⚠ push of {branch} to its side ref failed: {push_error(r.stderr)[:160]}"
    return 0, f"pushed {branch} to {target}: {head[:8]}"


def offer_stamp(state):
    """The `pushed` marker as (HEAD offered, mtime in ns): a retry of the HEAD the last attempt offered still
    rewrites the marker, so the stamp tells this call's offer from an older one at the same HEAD."""
    try:
        return offered(state), (state / "pushed").stat().st_mtime_ns
    except OSError:
        return offered(state), None


def push_later(top, state, session):
    """After a push stepped back for another one of this checkout (↷): a detached verb that waits that
    push out and pushes what is left, so neither the Stop nor SessionEnd (which has 1.5 s by default)
    waits, and the turn's last commits are not stranded. Output to push.log."""
    try:
        with open(state / PUSH_LOG, "a") as fh:
            subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "push", str(top), "--session", session]
                             + (["--vendor", VENDOR] if VENDOR else []), stdin=subprocess.DEVNULL, stdout=fh,
                             stderr=subprocess.STDOUT, cwd="/", start_new_session=True)
    except OSError:
        pass


# ---- a doc that asks the owner something ------------------------------------------------------
# Why (2026-09-28): a session on the other Mac rendered for hours on the pre-filled answers of
# a memo in another repo, because the owner's real answers sat uncommitted on the laptop's
# `main`, where the old rule (a doc merged to main before asking) had put the doc. Answers now
# travel as commits on the doc's own branch (`/keel`, D2 of docs/record/feedback-2026-09-29.md):
# a commit that adds answer lines (or any line to a doc that has them) is pushed now, not in
# PUSH_EVERY, and when it asks something the reply must carry the doc's hand-over line (`keel line`;
# since 2026-10-07, the GitHub edit URL before) — blocked once when it does not (`stop_hook_active`
# guard). A reply that itself asks is bin/paste-paths' to judge (answer_link_block stands back); this
# hook keeps the turn that wrote the D-list and handed it over without asking, whose link is only
# true once this hook's commit and push have happened (Stop hooks run in parallel).
# Only a line that STARTS with the marker (after a list bullet) or a D-item line carrying it
# counts, so prose quoting the arrow mid-sentence is not a hit (R4: a false positive costs one
# early push and one link line).
ANSWER_ADDED_RE = re.compile(r"^\+\s*(?:(?:[-*]|\d+\.)\s+)?(?:➤ Answer:|\*{0,2}D\d+\*{0,2}\s*[—–\-.:].*➤ Answer:)")
# An added D-item line: the doc now ASKS something. Answer lines alone are answers arriving
# (`memo merge`, an --on-main copy, the owner's tab edits) — pushed at once, but no link is owed.
ITEM_ADDED_RE = re.compile(r"^\+\s*(?:(?:[-*]|\d+\.)\s+)?\*{0,2}D\d+\*{0,2}\s*[—–\-.:]")
# A doc that HAS answer lines, in any shape the repos used: one pattern, two spellings — POSIX
# classes for `git grep -E` (Apple git's grep has no \s), and the same in Python for the doc read
# with its fences taken out. Inline older shapes count: `1. **D1 Run …** ➤ Answer: yes`,
# `**D2** Keep it? ➤ Answer: yes` (review, 2026-10-04).
ANSWER_DOC_GREP = r"^[[:space:]]*(([-*]|[0-9]+\.)[[:space:]]+)?(\*{0,2}D[0-9]+.*)?➤ Answer:"
ANSWER_DOC_RE = re.compile(r"^\s*(([-*]|[0-9]+\.)\s+)?(\*{0,2}D[0-9]+.*)?➤ Answer:")


def answer_docs(*revs):
    """{doc: asks} for the .md files these commits add answer lines to, or any line to a doc
    that already has them (paths relative to the repo top); `asks` when they add both an
    answer line and a D-item line. `revs`: one commit, or `a..b`. quotePath off and the TAB git
    appends to a path with a space stripped (review 2026-09-29)."""
    args = ("show", "--format=") if len(revs) == 1 and ".." not in revs[0] else ("diff",)
    new = revs[-1].split("..", 1)[1] or "HEAD" if ".." in revs[-1] else revs[-1]  # the diff's new side
    r = git("-c", "core.quotePath=false", *args, "-U0", "--no-color", *revs, "--", "*.md", check=False)
    docs, cur, asks, touched, at, fence = {}, None, set(), set(), 0, None
    for line in r.stdout.splitlines():
        if line.startswith("+++ "):
            cur = line[6:].rstrip("\t") if line.startswith("+++ b/") else None
            fence = None
            continue
        h = HUNK_RE.match(line)
        if h:
            at = int(h.group(1))
            continue
        if not (cur and line.startswith("+")):
            continue
        touched.add(cur)
        at += 1
        answer, item = ANSWER_ADDED_RE.match(line), ITEM_ADDED_RE.match(line)
        if not (answer or item):
            continue
        # An added line inside a fenced block of the new file is an example, neither an answer nor
        # an ask: a commit adding only a fenced D-item to a doc with real answers was blocked for
        # links (memo-lint-fixes, 2026-10-05). Fences come from the whole file, not the hunk, and
        # only for a file with a line that could count (one `git show` each, not per touched doc).
        if fence is None:
            fence = fenced_lines(new, cur)
        if 0 < at - 1 <= len(fence) and fence[at - 2]:
            continue
        if answer:
            docs[cur] = docs.get(cur, False)
        if item:
            asks.add(cur)
    # The owner writes anywhere in a doc, not only on answer lines ("Approved." under D1 in the first
    # live run, 2026-09-29): any added line in a doc that HAS answer lines counts too.
    # POSIX classes, not \s: Apple git's grep -E has no \s and silently matched no indented
    # line. --full-name and :(top,literal): the hook's cwd may be a subfolder (review 2026-09-29).
    answered_here = set(docs)
    rest = sorted(touched - answered_here)
    if rest:
        g = git("-c", "core.quotePath=false", "grep", "-l", "--full-name", "-E",
                ANSWER_DOC_GREP, "HEAD",
                "--", *(":(top,literal)" + p for p in rest), check=False)
        for l in g.stdout.splitlines():
            docs.setdefault(l.split(":", 1)[1] if l.startswith("HEAD:") else l, False)
    # The lines above are read without context, so a fenced example — the D-item shape in
    # agents/architect.md, a doc quoting one — matched too, and its commit was pushed and blocked
    # for edit links to a file that asks nothing (re-review, 2026-10-04). Keep a doc only when the
    # broad answer-doc pattern still matches it at HEAD with its fenced blocks taken out. Not memo's parse:
    # 77 of 251 answer docs use older shapes it does not read (numbered items, no separator,
    # DESIGN.md, the dream skill), and they would lose the immediate push.
    return {d: d in asks and d in answered_here for d in docs if outside_fences(d)}


HUNK_RE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def fenced_lines(rev, rel):
    """common.fenced over the doc at `rev`; [] when git can't show it (then nothing is fenced)."""
    r = git("show", f"{rev}:{rel}", check=False)
    # split("\n"), not splitlines(): the hunk header counts only \n, and splitlines also breaks
    # on \f, \x1c–\x1e, \x85 and U+2028, which would shift every later index (review, 2026-10-05)
    return [] if r.returncode else common.fenced(r.stdout.split("\n"))


def outside_fences(rel):
    """False only when every answer line of the doc at HEAD sits in a fenced block.
    Never raises: on any error the doc stays an answer doc, as before."""
    try:
        r = git("show", f"HEAD:{rel}", check=False)
        if r.returncode:
            return True
        lines = r.stdout.splitlines()
        return any(not f and ANSWER_DOC_RE.match(l) for l, f in zip(lines, common.fenced(lines)))
    except Exception:
        return True


# The page mirror (docs/record/orchestration-proposal-2026-10-02.md, D4 and E3): every D-list doc
# this hook just pushed is redeployed as its page — the form since 2026-10-14, answered with a Save
# or comments, from the phone too — and a reply that asks owes it as the line's course part. bin/keel does the work and decides
# whether it can: no mirror CLI on this Mac is a silent skip, and so is no key for a doc with no page
# (a stale page is reported), so the mirror appears the day step 8's install does. One deploy per changed doc, about a second (a doc the
# page already shows is not redeployed); memo starts no deploy past its budget and the call is
# capped, so a hung CLI never holds a turn long after the push — a failure is a note, never a
# retry. The Stop entry has no `timeout` in settings.json, so the harness default applies.
def shown_tool(name):
    """How a message to a session names a peer tool: the module's through common.tool(), else the
    bare name; under `~` where it can be. The overlay's shim came first until B14b (2026-10-23),
    which deleted it; the account dirs' and unattended runs' allow rules name the module paths since."""
    p = None
    if common:
        try:
            p = common.tool(name)
        except Exception:
            p = None
    if not p:
        return name
    p, home = str(p), os.path.expanduser("~")
    return "~" + p[len(home):] if p.startswith(home + os.sep) else p


# keel is a peer (G4): found through common.tool(); without it no page and no hand-over-line
# block — skipped, silently, like CLAUDE_HOOK_NO_SHEEP.
MEMO = (common.tool("keel") if common else None)
SHEEP_BUDGET = 20
SHEEP_TIMEOUT = 30


def sheep_pages(branch, docs):
    """({rel: page url}, note) for these pushed docs (paths relative to the repo top)."""
    if not docs or os.environ.get("CLAUDE_HOOK_NO_SHEEP") or not MEMO:
        return {}, None
    if git("rev-list", "--count", f"{branch}@{{u}}..HEAD", check=False).stdout.strip() != "0":
        return {}, None  # the push did not go through: the page would show a copy GitHub lacks
    top = git("rev-parse", "--show-toplevel").stdout.strip()
    # memo stops starting deploys once its budget is spent and prints each doc's line as it
    # goes, so a cap hit mid-run still keeps the pages that finished (review, 2026-10-03)
    proc = subprocess.Popen([sys.executable, str(MEMO), "sheep", "--hook", "--budget", str(SHEEP_BUDGET),
                             *(f"{top}/{d}" for d in docs)],
                            cwd=top, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    timed_out = False
    try:
        out, err = proc.communicate(timeout=SHEEP_TIMEOUT)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, err = proc.communicate()
        timed_out = True
    r = subprocess.CompletedProcess(proc.args, -9 if timed_out else proc.returncode, out, err)
    pages, failed, warned = {}, [], []
    if timed_out:
        failed.append(f"timed out after {SHEEP_TIMEOUT}s — `python3 {shown_tool('keel')} sheep <doc>` by hand")
    for line in r.stdout.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        rel = os.path.relpath(row.get("doc", ""), top)
        if row.get("url"):
            pages[rel] = row["url"]
        elif row.get("error"):
            error = str(row["error"])
            failed.append(f"{rel}: {error if _names_recovery(error) else error[:120]}")
        if row.get("note"):   # keel's own word on a page that is up: the publish budget's warning, or a hold on its renewal
            warned.append(str(row["note"]) if _names_recovery(str(row["note"])) else str(row["note"])[:240])
    if r.returncode and not timed_out and not failed:
        failed.append((r.stderr.strip().splitlines() or ["keel sheep failed"])[-1][:160])
    shown = pages
    if pages:
        try:  # the mirror's address while one runs (memo's chat_page); the plain URL on any failure
            memo = _memo_module()
            shown = {d: memo.chat_page(u) for d, u in pages.items()}
        except Exception:  # cq: broad-silent memo's mirror page is a peer's: the plain URL on any failure
            pass
    note = ("🐑 " + ", ".join(f"{d} → {u}" for d, u in shown.items())) if pages else None
    if failed:
        note = (note + " · " if note else "") + "⚠ page mirror: " + "; ".join(failed)
    if warned:
        note = (note + " · " if note else "") + "⚠ " + "; ".join(dict.fromkeys(warned))
    return pages, note


def _names_recovery(words):
    """Whether keel's words hold a full recovery command, which a cut would break."""
    return " sheep pull " in words or "`regatta helm backlog publish`" in words


def _memo_module():
    """bin/keel as a module: its line_findings is the one reader of the hand-over line, shared
    with bin/paste-paths (the same loader). Stdlib, Python 3.9, like this hook."""
    import importlib.util
    from importlib.machinery import SourceFileLoader
    if not MEMO:
        raise ImportError("keel not installed")  # each caller's except: no page note, no block (G4)
    loader = SourceFileLoader("memo_for_checkpoint", str(MEMO))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(mod)
    return mod


def answer_link_block(branch, docs, data):
    """The block reason when this turn's commit asks the owner D-items (a D-item line added), the doc
    is on GitHub, and the reply lacks the doc's hand-over line — or None.

    The line is the one `keel line <doc>` prints, `[course or local](…) | [github](…) | [space](…) —
    [<file>](<absolute path>#L1)` (the owner, 2026-10-04/05; enforced 2026-10-07), read by bin/keel's
    line_findings, the same reader bin/paste-paths' Stop hook uses. A reply that itself asks
    (common.asks_answers) is paste-paths' to judge, so this stands back: one Stop, one block, one
    ask. This hook keeps the turn that wrote a D-list and handed it over without asking. Until
    2026-10-07 it asked for the local file, GitHub's edit URL, the page and — in VS Code only —
    the form; since 2026-10-14 the form is the doc's mirrored page, and memo serve's where no page
    can be made, bar an unattended run or a Remote Control session (memo's line_plan). The page is checked against the pin
    sheep_pages' deploy just wrote."""
    if not docs or data.get("stop_hook_active"):
        return None
    if git("rev-list", "--count", f"{branch}@{{u}}..HEAD", check=False).stdout.strip() != "0":
        return None  # not on GitHub (push failed, or no upstream): a link would show the wrong copy
    reply = data.get("last_assistant_message") or ""
    if common.asks_answers(reply):
        return None  # bin/paste-paths owns a reply that asks: the same line, one block
    top = git("rev-parse", "--show-toplevel").stdout.strip()
    try:
        memo = _memo_module()
    except Exception:  # a broken bin/keel must not cost the Stop: no block rather than a wrong one
        return None
    missing = []
    for rel in docs:
        path = Path(top) / rel
        try:
            probs = memo.line_findings(reply, path)
        except Exception:  # cq: broad-silent memo's line findings are a peer's: a reply it cannot judge gets no block
            continue
        if probs:
            missing.append(f"{rel}: " + "; ".join(probs[:3])
                           + f" (python3 {shown_tool('keel')} line {shlex.quote(str(path))})")
    if not missing:
        return None
    pass_text = ("the lookout's pass (every 15 min from helm's ask poll) hails this session on a Save, a GitHub "
                 "answer or new comments, so no wait is needed")
    try:
        # what `keel line` itself says wakes the session (keel's line_wake_text, lookout-realtime S4: the watch where
        # it reads the page, the pass where only it does), one text for every doc, else sheep wait; an older keel
        # without it: the pass where line_lookout_reads holds for each doc, and before that the sheep-wait text
        said = getattr(memo, "line_wake_text", None)
        if said:
            texts = {said(Path(top) / rel) for rel in docs}
            wake = texts.pop() if len(texts) == 1 else (pass_text if None not in texts else None)
        else:
            reads = getattr(memo, "line_lookout_reads", lambda _doc: False)
            wake = pass_text if all(reads(Path(top) / rel) for rel in docs) else None
    except Exception:
        wake = None
    wake = wake or (f"run `python3 {shown_tool('keel')} sheep wait <doc>` as a background shell when the "
                    "session should go on after the owner's Save or comments there")
    return ("This turn's commit asks the owner D-items, and the doc is on GitHub now. End your reply "
            "with the doc's hand-over line, exactly as `keel line <doc>` prints it — "
            "[course or local](…) | [github](…) | [space](…) — [<file>](<absolute path>#L1); a part it leaves "
            "out comes with its reason on stderr: say that, never build the link (skill /keel). The course link "
            f"is the doc's mirrored page — {wake} — or keel serve's where the doc has "
            f"no page (start `python3 {shown_tool('keel')} serve <doc>` in the background first; `keel line` reuses it): "
            + "; ".join(missing))



# A GitHub link that shows the wrong copy (2026-10-04): three replies that day sent the owner an edit
# page missing the D-items the reply named — two branches never pushed, and one whose push GitHub
# refused because the owner had answered there meanwhile (registrar-access, D7). answer_link_block
# skips an unpushed branch rather than ask for a false link; this catches the reply that carries
# one anyway. Any github.com/<this repo>/(edit|blob)/<this branch>/<path> in the reply is checked
# after this Stop's push, against the remote-tracking ref (moved by that push when there was one;
# PUSH_EVERY may skip it, and then GitHub really lacks the copy) — no fetch: if the owner
# typed answers there and this side has no new commits, GitHub's copy is the newer one and the link
# is fine; if this side has commits too, the push failed and the ref is behind. Blocked once.
def stale_link_block(branch, data, push=None):
    if data.get("stop_hook_active") or not branch.startswith("claude/"):
        return None
    reply = data.get("last_assistant_message") or ""
    slug = common.repo_slug(git("config", "--get", "remote.origin.url", check=False).stdout.strip())
    if not slug or f"github.com/{slug}/" not in reply:
        return None
    from urllib.parse import quote as q, unquote
    ref = q(branch, safe="/")
    found = re.findall(r"https://github\.com/%s/(?:edit|blob)/%s/([^\s)>\]`'\"#?]+)"
                       % (re.escape(slug), re.escape(ref)), reply)
    if not found:
        return None
    if push:
        push()  # the hook owns pushing: a link to this branch makes the PUSH_EVERY spacing moot
    top = git("rev-parse", "--show-toplevel").stdout.strip()
    origin = f"refs/remotes/origin/{branch}"
    base = git("merge-base", "HEAD", origin, check=False).stdout.strip()
    stale = []
    for rel in dict.fromkeys(unquote(f).rstrip(".,;:!*") for f in found):
        path = Path(top) / rel
        if not path.is_file():
            continue
        here = git("hash-object", str(path), check=False).stdout.strip()
        there = git("rev-parse", "-q", "--verify", f"{origin}:{rel}", check=False).stdout.strip()
        if here == there:
            continue
        if base and here == git("rev-parse", "-q", "--verify", f"{base}:{rel}", check=False).stdout.strip():
            continue  # this side never touched it since the two parted: GitHub's is the newer copy
        stale.append(f"{rel} (python3 {shown_tool('keel')} line {shlex.quote(str(path))})")
    if not stale:
        return None
    return ("Your reply links GitHub's copy of a file GitHub does not hold in this checkout's version — "
            "not pushed, or the push was refused because GitHub has commits this branch lacks (answers "
            "the owner typed there?). The owner would open a page without your changes. Run keel line for each: its "
            "stderr names the fix (memo pull, then push), its stdout the checked line; then end the reply again: "
            + "; ".join(stale))

# Session titles by mechanism (A4 of docs/record/orchestration-proposal-2026-10-02.md): 10 of 44
# sessions had no title, and asking the owner to /rename was manual work (D6). At Stop the hook writes
# what /rename writes to disk, `<repo>: <topic>` from the branch, once per session, and only when
# no custom title exists — a /rename or a /move fork's title wins; an ai-title does not, since
# custom-title beats it (lessons/claude-code.md). Two places, both needed: the transcript records
# (bin/pickup and `claude -r` read the whole file) and the sidecar `<session id>/custom-title.json`
# beside it — VS Code's list (extension 2.1.288–2.1.289) reads only the transcript's first and last
# 64 KiB, then that sidecar, and a transcript is past 64 KiB by its first Stop (review,
# 2026-10-04). Disk only: /rename also pushes the name to the Remote Control bridge in-process,
# so the phone, claude.ai and the open tab see this title only once it is picked up again — a name wanted
# there now is still `/rename`. Scope: claude/* branches of workflow repos, not locked out or
# moved. It writes from its own Stop event, never from a tool call: a tool call appending to a
# live transcript is what the auto-mode classifier refuses ("Session Transcript Tampering").
TOPIC_RE = re.compile(r"claude/(?:[^/]+/)?(?:\d{4}-\d{2}-\d{2}-?)?([^/]*)$")
TITLE_RECORD = b'{"type":"custom-title"'  # how the CLI writes it: compact, type first (bin/pickup reads it so)
TITLED_KEEP = 50  # session ids remembered per worktree in titled.json


def branch_topic(branch):
    """`session titles` from `claude/<host>/<date>-session-titles`; None when no word is left."""
    m = TOPIC_RE.match(branch or "")
    words = [w for w in m.group(1).split("-") if w] if m else []
    return " ".join(words) if any(ch.isalpha() for ch in "".join(words)) else None


def title_session(state, branch, data, session, repo_of):
    """Name the session `<repo>: <topic>`; the title written, or None. `repo_of` is called only
    when a title is about to be written: it costs a git call, and most Stops are not that."""
    topic = branch_topic(branch)
    path = data.get("transcript_path")
    if not topic or not path or session == "unknown":
        return None
    titled_path = state / "titled.json"
    try:
        titled = json.loads(titled_path.read_text())
    except (OSError, ValueError):
        titled = []
    titled = titled if isinstance(titled, list) else []
    if session in titled:
        return None
    # Named = a custom-title record in the transcript, which /rename always writes. A sidecar
    # alone is this hook's own write cut short: the retry adds the records and keeps the sidecar.
    sidecar = Path(path).parent / session / "custom-title.json"
    try:
        named, last = False, b"\n"
        with open(path, "rb") as f:  # streamed: a transcript can run to tens of MB
            for line in f:
                if line.startswith(TITLE_RECORD):
                    named = True
                    break
                last = line[-1:] or last
    except FileNotFoundError:
        return None  # not written yet: the next Stop tries again
    repo = None if named else repo_of()
    if repo:
        title = f"{repo}: {topic}"
        dump = lambda rec: json.dumps(rec, ensure_ascii=False, separators=(",", ":"))
        sidecar.parent.mkdir(mode=0o700, exist_ok=True)
        try:  # first: it is what VS Code's list reads
            with os.fdopen(os.open(sidecar, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                           "w", encoding="utf-8") as f:
                f.write(dump({"customTitle": title}))
        except FileExistsError:
            pass
        # Never O_CREAT: a transcript that moved away since the read is not one to start. A torn
        # last line (a write cut short) gets its newline first, or the record glues onto it.
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_APPEND), "w", encoding="utf-8") as f:
            f.write(("" if last == b"\n" else "\n") + "".join(
                dump(rec) + "\n" for rec in (
                    {"type": "custom-title", "customTitle": title, "sessionId": session},
                    {"type": "agent-name", "agentName": title, "sessionId": session})))
    # Recorded only now, so a failed write is tried again at the next Stop.
    titled_path.write_text(json.dumps((titled + [session])[-TITLED_KEEP:]))
    return title if repo else None


# ---- autofinish (docs/autofinish-design-2026-10-02.md, E3 and E6) --------------------------
# bin/autofinish is the launcher; this hook gives it its idle clock and two of its triggers (the
# third is launchd's sweep), and tells the panel the owner left what became of the branch. What it
# reads is bin/autofinish's contract (its header), through common.py's readers; it writes only
# last-reply and its own `.said` record. The launcher always runs as a child process — detached
# for a start, so no turn waits on GitHub or a runner; bounded for the one check a reply waits
# on (the declared line). Disarmed (the default), every child only judges and logs.
# The launcher is wharf-runs' (G1): found through common.tool(), and with none there is no child —
# the same branch as the suites' CLAUDE_HOOK_NO_AUTOFINISH, so the turn still commits, silently.
AUTOFINISH_BIN = (Path(os.environ["CLAUDE_AUTOFINISH_BIN"]) if os.environ.get("CLAUDE_AUTOFINISH_BIN")
                  else (common.tool("autofinish") if common else None) or Path("/nonexistent/autofinish"))
AUTOFINISH_OFF_ENV = "CLAUDE_HOOK_NO_AUTOFINISH"  # the suites: no launcher child, ever
LAST_REPLY = "last-reply"
LAST_REPLY_KEEP = 4000  # the reply's tail: its last lines are all the reply veto reads
AUTOFINISH_AFTER = 60   # SessionEnd's child waits this long, then judges (design E3)
# ls-remote, dispatch's queue (one `dispatch-queue list --all --json`, a fetch of the home) and four GitHub reads,
# under the hook's own 60 s. A slow queue home (its read waits up to 90 s) runs past it: the check then reads
# None, "could not judge", never a start (S3's third landing review, item 7)
AUTOFINISH_CHECK_TIMEOUT = 45
AUTOFINISH_SAID = "autofinish.said"
SAID_KEEP = 50  # sessions remembered per worktree


def autofinish_running_line(run, branch=None):
    # the run's details too: the backstop for a panel its SendMessage did not reach (autofinish-run notify)
    return (f"autofinish is running /finish on this branch since {common.iso_clock(run.get('started'))} "
            f"(window \"{common.autofinish_window(run, branch)}\", session {str(run.get('session') or '?')[:8]}, "
            f"account {run.get('account') or 'unchanged'}, rule {run.get('rule') or '?'}); wait, or /autofinish off")


def reply_tail(text):
    """The reply's last LAST_REPLY_KEEP characters, never cut inside a code block: there the
    block's closing fence would read as an opener, and common.ending — rule C's check and this
    Stop's — would miss a declared line after it (review at rename S2's /finish). A cut that falls
    in a block moves on to the first line outside it."""
    start = len(text) - LAST_REPLY_KEEP
    if start <= 0:
        return text
    lines, pos = text.splitlines(keepends=True), 0
    for line, inside in zip(lines, common.fenced([l.rstrip("\r\n") for l in lines])):
        if pos + len(line) > start and not inside:
            return text[max(pos, start):]
        pos += len(line)
    return text[start:]


def write_last_reply(state, text):
    """The launcher's idle clock is this file's mtime (bin/autofinish, rule `idle`); its text, the
    reply's tail, is what the Stop's own check and a `now` start judge — the transcript may not
    hold the reply yet when this hook runs. Through a rename, so a reader never sees half."""
    tmp = state / f".{LAST_REPLY}.{os.getpid()}"
    tmp.write_text(reply_tail(text), encoding="utf-8")
    os.replace(tmp, state / LAST_REPLY)


def autofinish_due(state, data):
    """(the reply ends in the declared line, `/autofinish now` is set) — either makes this Stop
    push at once and hand the branch to the launcher."""
    _, line, _ = common.ending(data.get("last_assistant_message") or "")
    ov = common.autofinish_override(state)
    return line in common.DECLARED_LINES, bool(ov and ov.get("now") is True)


def spawn_autofinish(*args):
    """bin/autofinish with `args`, detached: its own session, so neither the end of this hook nor
    of Claude Code takes it down (R4). Never waited on. False when the suites switched it off."""
    if os.environ.get(AUTOFINISH_OFF_ENV) or not AUTOFINISH_BIN.exists():
        return False
    subprocess.Popen([str(AUTOFINISH_BIN), *args], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, cwd="/", start_new_session=True)
    return True


def autofinish_verdict(toplevel, session, state):
    """This session's own dry run of its worktree — the verdict part of `<repo> <branch>
    <verdict>` — or None when it could not be read (switched off, too slow, a crash)."""
    if os.environ.get(AUTOFINISH_OFF_ENV) or not AUTOFINISH_BIN.exists():
        return None
    try:
        r = subprocess.run([str(AUTOFINISH_BIN), "--worktree", str(toplevel), "--dry-run", "--session", session,
                            "--reply", str(state / LAST_REPLY)], capture_output=True, text=True,
                           timeout=AUTOFINISH_CHECK_TIMEOUT, cwd="/")
    except (OSError, subprocess.TimeoutExpired):
        return None
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    parts = lines[-1].split(" ", 2) if lines and not r.returncode else []
    return parts[2] if len(parts) == 3 else None


def autofinish_at_stop(state, data, session, toplevel, declared):
    """(block reason, note) at the end of a turn that ends in the declared line, runs under
    `/autofinish now`, or committed a deploy (rule L). The declared line is allowed only when this session's own dry run says
    `start` (E6): otherwise the reply is blocked once (stop_hook_active), as bin/paste-paths
    blocks a wrong closing line. Then the launcher judges the worktree again in a detached child
    and, armed, starts it — a `now` without the line too: rule C starts "at the next turn end
    whose reply asks nothing", and the child's verdict, not this hook, decides that."""
    if declared and not data.get("stop_hook_active"):
        if not os.environ.get(AUTOFINISH_OFF_ENV) and not AUTOFINISH_BIN.exists():
            # G1 absent: no lander is installed, so nothing would ever launch the branch — a
            # promise, not a transient failure to note (B5 review).
            line = common.ending(data.get("last_assistant_message") or "")[1] or common.DECLARED_LINE
            return (f"Your reply ends with `{line}`, but no autofinish is installed here (wharf-runs), "
                    f"so nothing launches this branch by itself. End the reply again without that line: "
                    f"the branch lands by /finish."), None
        v = autofinish_verdict(toplevel, session, state)
        if v is None:
            return None, "⚠ autofinish could not judge this branch, so the declared line went unchecked"
        if not v.startswith("start ("):
            # the line the reply said, old or new (common.DECLARED_LINES): quoted as it was written
            line = common.ending(data.get("last_assistant_message") or "")[1] or common.DECLARED_LINE
            return (f"Your reply ends with `{line}`, but this session's own dry run "
                    f"says `{v}` — the line is only for a branch autofinish would start now "
                    f"(`/autofinish` set, nothing asked, pushed, its PR still WIP:). End the reply "
                    f"again with the line that is true: the WAITING line when the owner must act, "
                    f"`{common.marked('pending', common.PENDING_PREFIX)}<what>` when its own work goes on, or none of these."), None
    if not spawn_autofinish("--worktree", str(toplevel), "--session", session,
                            "--reply", str(state / LAST_REPLY), "--log"):
        return None, None
    return None, ("🤖 autofinish judges this branch now — "
                  + ("armed: it starts /finish when the verdict is start" if common.autofinish_armed()
                     else "disarmed: logged only"))


def autofinish_prompt_note(state, owner, session, branch):
    """(note for the owner, context for the model) about this worktree's run, once per session per
    phase — `running`, then its outcome — or (None, None). The runner's own session is never
    told about itself; a record whose lock is gone without an end (a runner that died) says
    nothing."""
    rec = common.autofinish_run(state)
    if not rec or rec.get("session") == session:
        return None, None
    if common.autofinish_running(state, owner):
        phase, text = "running", autofinish_running_line(rec, branch)
    elif rec.get("ended"):
        phase, text = str(rec.get("outcome")), common.autofinish_outcome(rec)
    else:
        return None, None
    if not text:
        return None, None
    key = f"{rec.get('started')}|{phase}"
    path = state / AUTOFINISH_SAID
    try:
        said = json.loads(path.read_text())
    except (OSError, ValueError):
        said = {}
    said = said if isinstance(said, dict) else {}
    if key in said.get(session, []):
        return None, None
    said[session] = (said.get(session) or []) + [key]
    path.write_text(json.dumps(dict(list(said.items())[-SAID_KEEP:])))
    return f"🤖 {text}", f"{text[0].upper()}{text[1:]}."


def no_workflow_reason(root):
    """Why this repo refuses the workflow, or None. One line of prose, quoted back in the
    deny message so the reason travels with the refusal instead of living in a doc."""
    try:
        text = (Path(root) / NO_WORKFLOW_FILE).read_text().strip()
    except OSError:
        return None
    first = text.splitlines()[0].strip() if text else ""
    return first or "the repo carries .claude/no-workflow"


def adoption_target(tool, tool_input, cwd):
    """The repo root an opt-in file would be created in, or None."""
    if tool in WRITE_TOOLS:
        path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
        hits = [path] if path.replace("\\", "/").endswith(str(WORKFLOW_FILE)) else []
        base = Path(cwd)
    elif tool == "Bash":
        command = tool_input.get("command", "")
        if not ADOPT_WRITE_RE.search(command):
            return None  # mentioning the path is not creating it
        hits = ADOPT_PATH_RE.findall(command)
        cd = CD_PREFIX_RE.match(command)
        base = Path(os.path.expanduser(cd.group(1))) if cd else Path(cwd)
        if not base.is_absolute():
            base = Path(cwd) / base
    else:
        return None
    for hit in hits:
        path = Path(os.path.expanduser(hit))
        if not path.is_absolute():
            path = base / path
        root = Path(os.path.normpath(str(path))).parent.parent
        look = nas_form(root)
        if look is not None and no_workflow_reason(look):   # the NAS holds no checkout (no_lookup)
            return look
    return None


def load_workflow(toplevel):
    """The project's opt-in, or None. Anything unreadable counts as not opted in: a hook
    that fires in every directory must never nag a project that didn't ask for it."""
    return load_workflow_at(toplevel, main_checkout())


def load_workflow_at(toplevel, main_checkout_root):
    """load_workflow() for any checkout, its primary named explicitly (D4: a `cd X &&`
    target is judged by X's own opt-in)."""
    for root in (toplevel, main_checkout_root):
        if root is None:
            continue
        if no_workflow_reason(root):
            return None  # the marker wins over a workflow.json that slipped in beside it
        try:
            cfg = json.loads((root / WORKFLOW_FILE).read_text())
        except (OSError, ValueError):
            continue
        return cfg if isinstance(cfg, dict) and cfg.get("checkpoint") else None
    return None


def main_checkout():
    """The primary checkout's top level, from inside any of its worktrees. A worktree forked
    before the project opted in has no workflow.json of its own; the project's decision is
    the one on its main checkout, and without this fallback such a worktree would silently
    lose checkpoints and the lock the day the project moves onto the shared hook."""
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir", check=False).stdout.strip()
    return Path(common).parent.resolve() if common.endswith("/.git") else None


def main_push_ok(cmd):
    """True when CMD is MAIN_PUSH_RE's shape and lib/main_push.py's forge_gate admits its repo and
    remote (A2), from an attended session, in a repo whose pre-push carries the A2 door. Anything
    unread is False: the deny stands, as it did before A2. An unattended run lands main through
    `pr merge` alone, whose gates (held_launch, the sweep's gate, strays) a hand push would skip; and
    without the door no hook holds the fast-forward and A3 (the 2026-11-24 landing review)."""
    m = MAIN_PUSH_RE.match(cmd)
    if not m or PUSH_BYPASS_RE.search(cmd) or unattended_mark():
        return False
    try:
        repo = resolve_dir(ROOT, m.group(1)) if m.group(1) else Path(ROOT)
        if not repo:
            return False
        import main_push  # wharf's lib/, on the path since core_path's import above
        if main_push.door_ready(repo):
            return False
        url = main_push.remote_url(repo, m.group(2))
        return bool(url) and main_push.forge_gate(repo, url, main_push.tracking_main(repo, m.group(2))) is None
    except Exception:  # noqa: BLE001  # cq: broad-except anything unread keeps the deny
        return False


def already_handled(state, event, raw):
    """True when another copy of this hook already took this exact event. A session can have
    the hook wired twice — user-wide and through a project's own leftover wiring (a shim) —
    and the two copies run in parallel: both would queue the prompt, and both would race to
    commit. Only the events with side effects are deduplicated; a doubled PreToolUse is
    harmless, and must never be skipped, because skipping is what "allow" looks like."""
    if event not in ("UserPromptSubmit", "Stop"):
        return False
    seen = state / "seen"
    seen.mkdir(parents=True, exist_ok=True)
    now = time.time()
    for f in seen.iterdir():
        try:
            if now - f.stat().st_mtime > DEDUPE_WINDOW:
                f.unlink()
        except OSError:
            pass
    try:
        os.close(os.open(seen / hashlib.sha1(raw.encode()).hexdigest()[:20],
                         os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        return True
    return False


def main():
    global ROOT, MAIN, VENDOR
    raw = sys.stdin.read()
    data = json.loads(raw)
    cli = data.get("regatta_cli")
    VENDOR = cli if isinstance(cli, str) and cli not in ("", "claude-code") else ""
    st = data.get("regatta_start")
    START[:] = st if isinstance(st, list) else [st] if isinstance(st, str) else []
    # cwd first: after EnterWorktree the session runs in the worktree, while
    # CLAUDE_PROJECT_DIR may still name the checkout it was started from.
    ROOT = data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or "."
    event = data.get("hook_event_name")
    session = data.get("session_id") or "unknown"

    owner_words = None
    if event == "PreToolUse" and data.get("tool_name") == "Monitor":
        owner_call("")   # its shell could carry a mark's name read from the transcript, after the owner's no
    if event == "PreToolUse" and data.get("tool_name") == "Bash":
        long = past_bound((data.get("tool_input") or {}).get("command", ""))
        if long:   # before any check reads the text; the marks go, as for any command that is no gh-owner
            owner_call("")
            print(json.dumps(deny(long), ensure_ascii=False))
            return
        owner_words = owner_call((data.get("tool_input") or {}).get("command", ""))
        cmd = QUOTED_RE.sub("''", (data.get("tool_input") or {}).get("command", ""))
        if PUSH_RE.search(cmd) and not (
                SAFE_PUSH_RE.match(cmd) and not PUSH_BYPASS_RE.search(cmd)) and not main_push_ok(cmd):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason":
                    "⛔ An agent may push only its own branch, as one explicit command "
                    "(rule: git-workflow):\n    git push -u origin claude/<host>/<yyyy-mm-dd>-<topic>\n"
                    "— in a sibling repo: git -C <its worktree> push -u origin claude/… "
                    "(a `cd … &&` in front is refused: the command must start with git).\n"
                    "(the checkpoint hook already pushes it every turn; this is rarely needed) "
                    "`main` is the owner's: it moves through a pull request, which /finish opens in a "
                    "workflow repo of ours and `" + REVIEWED + " gh pr create` elsewhere; stop there. A bare `git push` is denied even on a claude/* branch — what it "
                    "sends depends on push.default and the upstream, which this hook cannot "
                    "see. Don't retry, and don't reach for --no-verify or -c hooksPath: "
                    "those defeat the pre-push hook and are denied on sight."}},
                             ensure_ascii=False))
            return
        if PUSH_RE.search(cmd):
            # The allowed shape, but never from a worktree whose branch moved: origin holds the
            # target's newer tip, and a --force-with-lease from the old tab would rewind it.
            c = re.search(r"-C\s+(\S+)", cmd)
            crashed = None
            try:
                pdir = resolve_dir(ROOT, c.group(1)) if c else Path(ROOT)
                went, why = push_marker(pdir) if pdir else (None, None)
            except Exception as e:   # a crash refuses the push, never passes it unjudged, and says it was no marker
                went, why, crashed = None, None, f"{type(e).__name__}: {e}"
            if went:
                print(json.dumps(deny(common.moved_reason(went)), ensure_ascii=False))
                return
            if crashed:
                print(json.dumps(deny(
                    f"⛔ The push's checkout could not be judged ({crashed}), so whether its branch went on "
                    "elsewhere is unknown and the push is refused. No marker file is involved: a git call that "
                    "timed out on a loaded Mac is the usual cause. Retry once; if it fails again, tell the owner."),
                    ensure_ascii=False))
                return
            if why:
                print(json.dumps(deny(
                    f"⛔ This checkout's /move marker cannot be read: {why}. Whether its branch went on "
                    "elsewhere is unknown, and a push from a moved worktree rewinds the tip it went on with, "
                    "so the push is refused. Writes here are not. Leave the file as it is and tell the owner: "
                    "`/move` writes it and settles it, as `pickup` does."), ensure_ascii=False))
                return
        if TRACK_RE.search(cmd) and not NO_TRACK_RE.search(cmd):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason":
                    "⛔ A branch started from (or pointed at) origin/… tracks it, and VS Code's "
                    "Sync pushes a branch onto whatever it tracks — one click moved household's "
                    "main that way on 2026-09-24, because the pre-push guard trusts the button "
                    "as the owner's (rule: git-workflow). Start from local main, as the recipe does:\n"
                    "    git worktree add .claude/worktrees/<topic> -b "
                    f"{branch_recipe()} {MAIN}\n"
                    "or add --no-track. Never set a branch's upstream to origin/main; the "
                    "hook's own push -u sets it to the branch's twin."}},
                             ensure_ascii=False))
            return

        # the raw text: QUOTED_RE blanked `bash -c '<script>'`, whose script simple_commands parses as its own
        hit = VENDOR and unattended_mark() and vendor_denied((data.get("tool_input") or {}).get("command", ""))
        if hit and hit.startswith("git ("):
            why = ("The scope registry or this checkout could not be read in time, so a git command that may reach "
                   "a remote is refused; try it again." if "could not be judged" in hit else
                   "gh reads its repository from this checkout's remotes, and git can fetch one itself, so a git "
                   "command of a run outside a confidential scope may not name one of its repositories (runs-gh-split "
                   "S2; a dispatched Claude run's rules from hooks/run_gh.py deny the same). Leave the remotes as they "
                   "are.")
            print(json.dumps(deny(
                f"⛔ Unattended {VENDOR} run ({unattended_mark()}): `{hit}`. {why} Commits and the other local git "
                "commands that name no such repository are unaffected."), ensure_ascii=False))
            return
        if hit:
            gate_first = bool(getattr(common, "GH_GATE_FIRST", False))
            hint = (" Run gh by bare name (never a path), alone in a Bash call of its own, so the gate judges it: no "
                    "heredoc, substitution, `$'`, `|&`, comment or shell's name (`bash`) anywhere in that call. Write a "
                    "body to a file in an earlier call and pass it by `--body-file`." if gate_first and hit == "gh"
                    else GH_READ_HINT if run_gh and hit in GH_SHAPE_HITS else "")
            print(json.dumps(deny(
                f"⛔ Unattended {VENDOR} run ({unattended_mark()}): `{hit}` is on the list a dispatched Claude run "
                "is denied at its launch (dispatch's `denied=(…)`: pushes, GitHub but its reads, ssh, deploys, merging or "
                f"readying a pull request, the queue's verbs), and this hook is the same rule in {VENDOR}'s own "
                "socket (docs/codex-agy-gaps-2026-10-29.md, D2-A). Commit on the claude/* branch and stop there; "
                "the checkpoint pushes and /finish lands it." + hint),
                ensure_ascii=False))
            return
        guest = guest_merge_deny((data.get("tool_input") or {}).get("command", ""), ROOT)
        if guest:
            print(json.dumps(deny(guest), ensure_ascii=False))
            return
        undo = ready_undo((data.get("tool_input") or {}).get("command", ""))
        if undo:
            print(json.dumps(deny(
                f"⛔ `{undo}` puts a ready pull request back to draft, and readying it again reruns `check` on the "
                "same stale merge ref (#434, an hour lost, 2026-11-04). A PR whose required check is red on a base "
                "main has moved past is wharf's `pr restack <N>` (rebases onto main); where main has not moved, "
                "use `pr rerun <N>` (reruns failed required CI jobs once, sharing `pr restack`'s claim); the armed "
                "sweep runs `pr restack` each tick. A draft is /finish's to ready."), ensure_ascii=False))
            return
        form = publish_redirect((data.get("tool_input") or {}).get("command", ""))
        if form:
            print(json.dumps(deny(redirect_reason(form, session)), ensure_ascii=False))
            return
        tok_hit = runner_token_cmd((data.get("tool_input") or {}).get("command", ""))
        if tok_hit:
            print(json.dumps(deny(
                f"⛔ `{tok_hit}` asks GitHub for a runner token directly — the road is `ci-provider --runner "
                f"{'remove' if 'remove' in tok_hit else 'add'}`, the owner's to run (an unattended run is refused "
                "it; its --dry-run shows the plan; a runner is a container in one shared Linux VM or host, never a "
                "VM per runner)."),
                ensure_ascii=False))
            return
        if CONFIRMED_RE.search(cmd):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason":
                    "⛔ `pickup archive … --confirmed` records \"Probably launched, confirmed by the owner\" — it is "
                    "the owner's to type, never an agent's (coding-on-workflow D6). Give the owner the "
                    "`pickup review <branch>` line instead, and stop there."}}, ensure_ascii=False))
            return

    if event == "PreToolUse":
        refused = adoption_target(data.get("tool_name"), data.get("tool_input") or {}, ROOT)
        if refused is not None:
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason":
                    "\u26d4 " + str(refused) + " must never join the worktree workflow: "
                    + no_workflow_reason(refused) + "\nIts .claude/no-workflow says so, and "
                    "this would have created .claude/workflow.json there. Adopting the project "
                    "you meant? Give /new-project its absolute path, never `.` \u2014 `.` is "
                    "whichever session happens to be open, which is how this repo got adopted "
                    "by accident on 2026-09-17. To lift the refusal, delete the marker by hand "
                    "and say why in the commit."}}, ensure_ascii=False))
            return
        if data.get("tool_name") == "Bash":
            # Judged per checkout the command acts in, whatever the session's own cwd is \u2014
            # a session in a plain folder or a no-workflow repo still gets gated when it
            # writes into an opted-in sibling (D4), and D1 holds everywhere.
            out = handle_bash((data.get("tool_input") or {}).get("command", ""), ROOT, session)
            if owner_words is not None and ((out or {}).get("hookSpecificOutput") or {}).get("permissionDecision") != "deny":
                out = {**(out or {}), **owner_ask(data["tool_input"], owner_words, data.get("permission_mode"))}
            if out:
                print(json.dumps(out, ensure_ascii=False))
            if ((out or {}).get("hookSpecificOutput") or {}).get("permissionDecision") != "deny":
                try:  # a commit made earlier in this turn goes out now (the mid-turn section above)
                    midturn_push(session, (data.get("tool_input") or {}).get("command", ""))
                except Exception:  # cq: broad-silent a push is never worth a tool call
                    pass
            return
        if data.get("tool_name") in WRITE_TOOLS:
            try:  # a commit followed by a long stretch of edits goes out too (the mid-turn section)
                midturn_push(session)
            except Exception:  # cq: broad-silent a push is never worth a tool call
                pass
            ti = data.get("tool_input") or {}
            wp = ti.get("file_path") or ti.get("notebook_path")
            if in_git_dir(wp, str(ROOT)):
                print(json.dumps(deny(git_dir_reason(wp)), ensure_ascii=False))
                return
            if in_force(wp):
                print(json.dumps(deny(force_reason(wp)), ensure_ascii=False))
                return
            if unattended_mark() and in_records(wp):
                print(json.dumps(deny(record_reason(wp)), ensure_ascii=False))
                return
            try:
                out = handle_file_write(data.get("tool_input") or {}, ROOT, session)
            except Exception:
                out = SAME_CHECKOUT  # a failure here falls back to the judgement before D2, never looser
            if out is not SAME_CHECKOUT:
                if out:
                    print(json.dumps(out, ensure_ascii=False))
                return

    top = git("rev-parse", "--show-toplevel", check=False)
    if top.returncode != 0 or not top.stdout.strip():
        return  # not a git repo: nothing to checkpoint, nothing to say
    toplevel = Path(top.stdout.strip()).resolve()
    if event == "SessionEnd":  # whatever this repo's opt-in: locks taken elsewhere go with the session
        gd = git("rev-parse", "--absolute-git-dir", check=False).stdout.strip()
        if gd:
            release_claimed(Path(gd) / "claude", session)
    workflow = load_workflow(toplevel)
    if workflow is None:
        return  # this project never opted in
    MAIN = workflow.get("main") or "main"
    state = Path(git("rev-parse", "--absolute-git-dir").stdout.strip()) / "claude"  # per worktree
    state.mkdir(parents=True, exist_ok=True)
    if already_handled(state, event, raw):
        return
    branch = git("symbolic-ref", "--quiet", "--short", "HEAD", check=False).stdout.strip()
    owner = read_owner(state)
    locked_out = held_by_other(owner, session)
    merging = (state.parent / "MERGE_HEAD").exists()  # a real (non-ff) merge in progress
    went = common.moved(state)  # the /move marker: this branch goes on elsewhere

    if event == "PreToolUse":  # Edit/Write/NotebookEdit into this checkout (Bash was handled above)
        if not is_write(data.get("tool_name"), data.get("tool_input") or {}, toplevel, branch, merging):
            return
        ti = data.get("tool_input") or {}
        if branch == MAIN and in_place(workflow, toplevel, ti.get("file_path") or ti.get("notebook_path")):
            return  # a record written in place (the dream's dreams/, the log): no lock, no checkpoint
        if went:
            eff_branch = branch or Target(toplevel, branch=branch, gitdir=state.parent).op_branch
            print(json.dumps(deny(common.moved_reason(went, eff_branch)), ensure_ascii=False))
        elif locked_out:
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": lock_reason(owner, toplevel, state=state)}}, ensure_ascii=False))
        elif branch == MAIN:
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse", "permissionDecision": "deny",
                "permissionDecisionReason": worktree_required_reason(toplevel, workflow=workflow)}},
                             ensure_ascii=False))
        elif not branch and detached_primary(toplevel):
            print(json.dumps(deny(pinned_reason(toplevel, MAIN, workflow=workflow)), ensure_ascii=False))
        else:
            taking_over = owner and owner.get("session") != session
            branch, note = adopt_spawned(toplevel, branch, MAIN, quiet=True)
            eff_branch = branch or Target(toplevel, branch=branch, gitdir=state.parent).op_branch
            claim(state, session, eff_branch)
            record_branch_session(state, toplevel, eff_branch, session)
            notes = ([note] if note else []) + (
                [f"🔒 took over this checkout from {took_from(owner)}"] if taking_over else [])
            if notes:
                print(json.dumps({"systemMessage": " · ".join(notes)}, ensure_ascii=False))
        return

    if event == "SessionEnd":
        # the attached branch on purpose, never eff_branch: a mid-rebase HEAD is no proof of the branch's tip
        if owner and owner.get("session") == session:
            if branch.startswith("claude/") and not locked_out and not went:
                record_branch_session(state, toplevel, branch, session)
            save = getattr(common, "save_owner_head", None)
            if save:
                save(state, session, branch, git("rev-parse", "HEAD", check=False).stdout.strip())
            (state / "owner.json").unlink(missing_ok=True)
        if not push_held(state, session):
            # whatever the last turn left unpushed; a SessionEnd hook has seconds, not the Stop's minute
            note = publish(state, branch, session, force=True, lock_wait=0)  # no wait: SessionEnd has 1.5 s by default
            if (note or "").startswith("↷"):  # another push holds the lock: a detached verb waits it out
                push_later(toplevel, state, session)
            if branch.startswith("claude/"):
                # The launcher's second trigger (D8): a minute on, this worktree is judged once
                # more and, armed, started. SessionEnd cannot wait, hence the detached child.
                try:
                    spawn_autofinish("--worktree", str(toplevel), "--after", str(AUTOFINISH_AFTER), "--log")
                except Exception:  # cq: broad-silent the sweep is the other trigger; a session end never fails over this
                    pass
        return

    gitdir = state.parent
    prompts_path = state / "prompts.json"
    scratch = data.get("scratchpad_dir")
    summary_path = Path(scratch) / SUMMARY_NAME if scratch else None
    finishing = state / "finishing"
    if finishing.exists() and time.time() - finishing.stat().st_mtime > FINISHING_TTL:
        finishing.unlink(missing_ok=True)  # abandoned /finish — must not mute the next session
        finishing_stale = True
    else:
        finishing_stale = False
    busy = any((gitdir / m).exists() for m in BUSY_MARKERS) or finishing.exists()
    dirty = bool(git("status", "--porcelain").stdout.strip())
    adopted = None
    if dirty and not busy and not locked_out and not went and event == "Stop":  # a write no PreToolUse saw (`echo >`)
        branch, adopted = adopt_spawned(toplevel, branch, MAIN)
    eff_branch = branch or Target(toplevel, branch=branch, gitdir=state.parent).op_branch
    can_commit = branch.startswith("claude/") and not busy and dirty and not locked_out and not went
    mine = owner and owner.get("session") == session
    if went and mine:
        # The branch goes on elsewhere: this session can write nothing here, so it holds no
        # lock either — or the session that brings the work back is locked out for 2 h.
        (state / "owner.json").unlink(missing_ok=True)
        mine = False

    queue = load_queue(prompts_path)
    now = time.time()
    ours = lambda e: e["session"] in (session, None)  # None: queued before sessions were tracked
    theirs = [e for e in queue if not ours(e) and now - e.get("ts", now) < QUEUE_TTL]
    prompts = [e["prompt"] for e in queue if ours(e)]
    queue = [e for e in queue if ours(e)] + theirs

    notes, context, summary_reminder, worktree_note = [], None, None, None
    block = None  # Stop: why the reply must carry a doc's GitHub link (answer_link_block)
    if event == "UserPromptSubmit":
        if not locked_out and not busy and not went:
            # The wip(no-summary) fallback's own notice arrives in the Stop
            # response, which Claude never sees — only the user's UI shows it.
            # So the miss is otherwise invisible to Claude until the next
            # /finish. Surface it via `context` (fed to Claude), not `notes`
            # (user-facing only). Keeps reminding on every turn HEAD stays a
            # wip(no-summary)/between-turns commit — which includes a run of
            # discussion-only turns, since those commit nothing and don't move
            # HEAD — and stops the moment any real commit is made, wip or not.
            last_subject = git("log", "-1", "--format=%s", check=False).stdout.strip()
            if last_subject.startswith("wip(no-summary):") or last_subject.startswith("wip: changes between turns"):
                summary_reminder = (f"No {SUMMARY_NAME} last turn. A one-liner is enough "
                                    "(\"Area: what changed\") — skip it entirely for a small "
                                    "or trivial change; wip(no-summary) costs nothing, /finish "
                                    "reads diffs.")
        # autofinish's run on this branch, once per phase: under way (its runner holds the lock,
        # so this panel is locked out and is told why, not offered a worktree), then its outcome
        try:
            af_running = bool(common.autofinish_running(state, owner))
            af_note, af_context = autofinish_prompt_note(state, owner, session, branch)
        except Exception as exc:  # a note is never worth the prompt
            af_running, af_note, af_context = False, f"⚠ autofinish note failed: {exc}", None
        if went:  # every prompt, so a tab still open on the old machine says where the work went (R4)
            why = common.moved_reason(went, eff_branch)
            notes.append(why)
            context = why + " Tell the user, and don't work around it: no edits, commits or deploys in this checkout."
        elif locked_out:
            if af_running:
                notes.append(af_note)  # once; the model's context below says it every prompt
            else:
                notes.append(f"🔒 read-only here — session {owner['session'][:8]} owns this checkout "
                             f"({owner.get('branch')}). Writes will be refused; use a worktree.")
            context = lock_reason(owner, toplevel, state=state)
        elif mine and owner.get("branch") != eff_branch:
            notes.append(f"⚠ branch changed under this session: it was on {owner.get('branch')}, "
                         f"checkout is now on {eff_branch or 'a detached HEAD'}")
            context = (f"The checked-out branch changed between turns: was {owner.get('branch')}, "
                       f"now {eff_branch}. Something outside this session switched it. Confirm with "
                       f"the user which branch this work belongs on before writing anything.")
        if branch.startswith("claude/") and not locked_out and not went:
            spent = landed(state, branch, ask=False)  # the kept yes only: no lookup per prompt
            if spent:
                why = spent_context(branch, spent)
                context = f"{context} {why}" if context else why
        if af_note and not (locked_out and af_running) and not went:  # the outcome, once
            notes.append(af_note)
            if af_context:
                context = f"{context} {af_context}" if context else af_context
        # a fresh spawned worktree joins the workflow at its first write: no false nag before it
        if off_workflow(branch, busy) and not locked_out and not adoptable(toplevel, branch, MAIN):
            notes.append(f"⚠ on branch '{branch}' — not {MAIN} or claude/*, so checkpoints are OFF "
                         f"here. Switch to {MAIN}, or a claude/* branch in a worktree, to go on, "
                         f"or confirm with the user this is deliberate.")
        if not locked_out and branch == MAIN:
            records = in_place_entries(workflow)
            if records and main_route(toplevel, records) == "pr":
                # a scope's knowledge home: in_place git-ignored, a plain PR repo by `pr route`, so
                # knowledge-commit (the layer's and the vault's alone) would refuse it
                worktree_note = (f"This checkout is on {MAIN}. Its in-place records "
                                 f"({', '.join(records)}) are written here directly; git ignores "
                                 f"them, so nothing commits them (`pr route`: pr — a plain PR "
                                 f"repo, never knowledge-commit). Anything else needs a worktree "
                                 f"first (rule: git-workflow): git worktree add "
                                 f".claude/worktrees/<topic> -b {branch_recipe()} {MAIN}, then "
                                 f"EnterWorktree. Other writes here are denied.")
            elif records:  # the dream and the vault's own sessions write these on main, by design
                worktree_note = (f"This checkout is on {MAIN}. Its in-place records "
                                 f"({', '.join(records)}) are written here directly and "
                                 f"committed by the hooks or `knowledge-commit "
                                 f"{toplevel.name} -m …`. Anything else needs a worktree first "
                                 f"(rule: git-workflow): git worktree add "
                                 f".claude/worktrees/<topic> -b {branch_recipe()} {MAIN}, then "
                                 f"EnterWorktree. Other writes here are denied.")
            else:
                worktree_note = (f"This checkout is on {MAIN}, which stays untouched — create a "
                                 f"worktree before editing anything this turn (rule: git-workflow): "
                                 f"git worktree add .claude/worktrees/<topic> -b "
                                 f"{branch_recipe()} {MAIN}, then EnterWorktree. Writes "
                                 f"here are denied.")
        if finishing_stale:
            notes.append("⚠ cleared a stale `finishing` marker left by an abandoned /finish — "
                         "checkpoints were OFF in this checkout and are now back on.")
        elif finishing.exists() and not locked_out:
            notes.append("ℹ `finishing` is set, so checkpoints are OFF — expected mid-/finish. "
                         "If no /finish is running, remove .git/claude/finishing.")
        # Dirty before the turn starts = an interrupted turn or outside edits: commit it under
        # the prompts that preceded it, so it never mixes into the new turn's commit.
        if can_commit:
            note, committed = checkpoint(summary_path, prompts,
                                         "wip: changes between turns (interrupted turn or edits outside Claude)",
                                         claude_made_it=False, session=session)
            notes.append(note)
            if committed:
                queue = theirs
        if mine:
            # Only a prompt the owner typed withdraws a hand-over: a background task finishing arrives
            # here as a <task-notification> "prompt" too, and must not lock the new tab out.
            typed = not (data.get("prompt") or "").lstrip().startswith(("<task-notification", "<agent-message"))
            # a dispatch's hand-over (dispatch's hand_lock, typed-send Do 4) is never taken back by a prompt: the
            # run it handed the worktree to may not have written yet, and taking it back locked that run out
            # (evolve-meta-cadence, 2026-10-31); the run's first write takes it, as any next writer's does. Bounded
            # by OWNER_TTL from the hand-over: a send whose run the fleet started on another host never comes here,
            # and an unbounded tag left this worktree free to any writer for the rest of the session (the landing's
            # review, 2026-11-25); a mark whose time does not read is past the bound, main's untagged behaviour
            handed_at = owner.get("handover")
            by_dispatch = (owner.get("handover_by") == "dispatch" and isinstance(handed_at, (int, float))
                           and not isinstance(handed_at, bool) and now - handed_at < OWNER_TTL)
            if owner.get("handover") and typed and not by_dispatch:
                notes.append("↩ hand-over withdrawn: this session writes here again, so the tab it opened "
                             "would be locked out — close that one")
            claim(state, session, owner.get("branch"), withdraw=typed and not by_dispatch)  # heartbeat; the branch moves only at Stop
        # a locked-out panel woken by another session (autofinish-run notify's SendMessage) did no
        # work here: queued, it would be quoted as a `Prompt:` in the next commit, as if the owner typed it
        if not (locked_out and (data.get("prompt") or "").lstrip().startswith("<agent-message")):
            save_queue(prompts_path, queue + [{"session": session, "ts": now,
                                               "prompt": clean(data.get("prompt", ""))}])
        if not locked_out:
            try:  # housekeeping only — never let it cost the prompt that was just queued
                common_dir = (Path(ROOT) / git("rev-parse", "--git-common-dir").stdout.strip()).resolve()
                swept = sweep_raw_branches(common_dir)
                if swept:
                    notes.append("🧹 swept merged -raw backups nothing held: " + ", ".join(swept))
            except Exception as exc:
                notes.append(f"⚠ -raw sweep failed: {exc}")
    elif event == "Stop":
        committed = False
        notes.append(adopted)
        if not locked_out and held_by_other(read_owner(state), session):
            # a hand-over's tab took the lock since this hook read it: its checkout now, so no
            # commit here would sweep that tab's first edits in (review 2026-10-05)
            owner = read_owner(state)
            locked_out, can_commit, mine = True, False, False
        if branch == MAIN and dirty and not locked_out and gated_dirt(workflow):
            # Should be unreachable now — PreToolUse denies writes on main so
            # every session moves to a worktree before touching a file. If
            # this still fires, something slipped past that block (Bash
            # detection is best-effort). Surface it loudly rather than
            # switching THIS checkout off main to save it, which is exactly
            # the behaviour the user asked this hook to stop doing.
            notes.append("⚠ main has uncommitted changes despite the write "
                         "block — something slipped past PreToolUse (likely "
                         "a Bash command). NOT auto-branched: this checkout "
                         "stays on main. Move the changes to a worktree by "
                         "hand and check what got past the block.")
        if can_commit:
            last = clean(prompts[-1]) if prompts else ""
            first_line = last.splitlines()[0][:60] if last else "turn checkpoint"
            note, committed = checkpoint(summary_path, prompts, f"wip(no-summary): {first_line}",
                                         claude_made_it=True, session=session,
                                         response=data.get("last_assistant_message") or "")
            notes.append(note)
            if committed:
                queue = theirs
                mine = True  # committing is writing: hold the lock
        elif went and dirty:
            notes.append(f"⚠ files changed here are NOT checkpointed — {common.moved_line(went)}; "
                         f"carry them over by hand or drop them")
        elif not branch.startswith("claude/"):
            queue = theirs  # nothing checkpoints off-branch; don't hoard
            if dirty and not locked_out and off_workflow(branch, busy):
                notes.append(f"⚠ changes made but NOT checkpointed — branch '{branch}' is neither "
                             f"main nor claude/*. Switch to main or a claude/* branch to go on.")
        if mine:
            claim(state, session, eff_branch)  # the turn's own branch changes are legitimate
            if eff_branch.startswith("claude/") and not locked_out and not went:
                record_branch_session(state, toplevel, eff_branch, session)
        af_declared = af_now = af_live = False
        if branch.startswith("claude/") and not locked_out and not went:
            try:  # the launcher's idle clock, and the reply it judges (autofinish section above)
                write_last_reply(state, data.get("last_assistant_message") or "")
                af_declared, af_now = autofinish_due(state, data)
                # rule L: this turn's own commit says it deployed — push now and let the launcher judge,
                # rather than wait for the push throttle and the next sweep (review at /finish, 2026-10-14)
                af_live = bool(committed) and bool(common.deployed(
                    git("log", "-1", "--format=%B", check=False).stdout))
            except Exception as exc:
                notes.append(f"⚠ autofinish's last-reply not written: {exc}")
        if not busy and not locked_out and not went:
            # Force: a change to an answered doc in ANY unpushed commit — the owner's tab edits arrive as the
            # `wip: changes between turns` commit at the prompt, which never pushes itself.
            # Block: only when this turn's own commit asks something (a D-item line added).
            # Only on a turn with fresh commits, so a failing origin is not retried every turn.
            # Autofinish forces it too: the launcher starts only a branch origin holds.
            # Fresh is a HEAD no push was offered yet (offered()): this turn's own commit, the tab
            # edits committed at the prompt, or a commit the session made itself (`bin/ask relay`,
            # a plain `git commit`), where the hook commits nothing — light-gate-b1's D5, committed
            # 22 s after the last push, sat unpushed while its run idled and the owner was handed a page
            # without it (2026-10-19, not the first that week). The wip subject no longer counts:
            # it kept a failing origin retried on every Stop while that commit stayed HEAD (review
            # at /finish, 2026-10-19).
            fresh = offered(state) != git("rev-parse", "HEAD", check=False).stdout.strip()
            unpushed = ({} if not branch.startswith("claude/") or not fresh else
                        answer_docs(f"{branch}@{{u}}..HEAD") if has_upstream(branch) else
                        answer_docs("HEAD") if committed else {})
            pnote = publish(state, branch, session, lock_wait=10,
                            force=bool(unpushed) or af_declared or af_now or af_live,
                            hold=lambda: end_held(state))
            notes.append(pnote)
            stepped = (pnote or "").startswith("↷")  # a child holds the lock: a second wait would pass the Stop's minute
            _, sheep_note = sheep_pages(branch, list(unpushed))  # its pin is what the line's page is checked against
            notes.append(sheep_note)
            # once a turn, pushed or refused: a refused push is not retried every Stop for it. A push that stepped
            # back for a child's hands the rest to a detached verb (a one-turn run has no next Stop).
            if stepped:
                push_later(toplevel, state, session)
            asked = answer_docs("HEAD") if committed and unpushed else {}
            block = answer_link_block(branch, [d for d, asks in asked.items() if asks], data)
            try:  # a check, not the checkpoint: never let it cost the Stop's notes and queue
                block = block or stale_link_block(branch, data, lambda: publish(state, branch, session, force=True,
                                                                                    lock_wait=0 if stepped else 10,
                                                                                    hold=lambda: end_held(state)))
            except Exception as exc:
                notes.append(f"⚠ link check failed: {exc}")
            if not block and (af_declared or af_now or af_live):  # one block a Stop; the next comes back here
                try:
                    block, af_note = autofinish_at_stop(state, data, session, toplevel, af_declared)
                    notes.append(af_note)
                except Exception as exc:
                    notes.append(f"⚠ autofinish check failed: {exc}")
        if branch.startswith("claude/") and not locked_out and not went:
            try:  # a name is a nicety: never let it cost the checkpoint
                titled = title_session(state, branch, data, session,  # no main checkout: no sure name
                                       lambda: (main_checkout() or Path()).name or None)
                if titled:
                    notes.append(f"🏷 named this session “{titled}”")
            except Exception as exc:
                notes.append(f"⚠ session title failed: {exc}")
        save_queue(prompts_path, queue)
        if summary_path and (committed or not dirty):
            # A summary written for a turn that changed nothing must not attach to the next
            # commit. But if there WAS something to commit and it's simply blocked (busy,
            # locked out, off-workflow branch), keep the summary for whenever it unblocks —
            # deleting it here throws away work already done and silently downgrades the
            # eventual commit to wip(no-summary).
            summary_path.unlink(missing_ok=True)

    out = {}
    notes = [n for n in notes if n]
    if notes:
        out["systemMessage"] = " · ".join(notes)
    if block:
        out["decision"], out["reason"] = "block", block
    for extra in (summary_reminder, worktree_note):
        if extra:
            context = f"{context} {extra}" if context else extra
    if context:
        out["hookSpecificOutput"] = {"hookEventName": event, "additionalContext": context}
    if out:
        # JSON, not plain text: UserPromptSubmit feeds plain stdout to Claude as context.
        print(json.dumps(out, ensure_ascii=False))


PUSH_ANY_RE = re.compile(GIT_PREFIX + r"push\b")  # a push anywhere in the text, quoted or not


def in_git_tree(path, cwd):
    """True when `path` (relative to `cwd`) lies inside a git work tree: a `.git` in it or above.
    The file need not exist yet. Stdlib only, no git call — core_missing() trusts nothing else."""
    # resolve(): ~/.claude/rules and the like are links into a checkout (non-strict on 3.9)
    p = Path(cwd or ".", os.path.expanduser(path or "")).resolve()
    for d in (p, *p.parents):
        marker = d / ".git"
        try:
            if marker.is_dir():
                # Codex's sandbox places empty .git directories at writable roots, including /tmp. They hold no
                # checkout; any populated directory still counts, even broken metadata with no valid HEAD.
                if next(marker.iterdir(), None) is not None:
                    return True
            elif marker.exists() or marker.is_symlink():
                return True   # worktree files, a broken link included: unknown still refuses a write
        except OSError:
            return True   # metadata we cannot inspect could be a checkout
    return False


def core_missing(exc):
    """Run as the hook with no core: one line to stderr (C4), and on PreToolUse a deny where the
    hook would have judged a write — fails closed, since an allow is what dying looks like. Denied:
    an Edit, Write or NotebookEdit inside any git work tree, and Bash with a D1 deletion, a git verb
    that writes (FLOOR_RE) or a push, inline program code, or an unattended consent flag, read from
    the raw text as fallback_bash() does — no lock, no opt-in, no checkout to read without the
    core, so every repo is treated as opted in. Everything else (reads, `bootstrap.sh --config`, a
    clone, a `pull --ff-only` of a stale core) passes, so the fix can be run from the session
    itself; for that, LIVEISH_RE is left out (it would catch `bootstrap.sh`)."""
    print(f"checkpoint: {CORE_MISSING} ({exc})", file=sys.stderr)
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return
    if not isinstance(data, dict) or data.get("hook_event_name") != "PreToolUse":
        return
    tool, ti = data.get("tool_name"), data.get("tool_input") or {}
    cwd = data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or "."
    if tool == "Bash":
        cmd = str(ti.get("command") or "")
        verbs = [m.group(1) for m in FLOOR_RE.finditer(cmd)]
        try:
            inline = runs_inline_program(cmd)
        except Exception:
            inline = None
        hit = (deletion_in(cmd) or RAW_DELETE_RE.search(cmd) or "worktree remove" in cmd
               or any(v != "pull" for v in verbs) or ("pull" in verbs and not PULL_FF_RE.search(cmd))
               or PUSH_ANY_RE.search(cmd) or inline
               or runner_token_cmd(cmd)
               or (unattended_mark() and CONSENT_FLAG_RE.search(cmd)))
    elif tool in WRITE_TOOLS:
        wp = ti.get("file_path") or ti.get("notebook_path")
        hit = in_git_dir(wp, cwd) or in_git_tree(wp, cwd)
    else:
        hit = False
    if hit:
        print(json.dumps(deny(f"⛔ {CORE_MISSING}. The checkpoint hook cannot judge writes or pushes "
                              f"without it, so it refuses them ({exc})."), ensure_ascii=False))


if __name__ == "__main__":
    if sys.argv[1:2] == ["push"]:  # a verb, not a hook event: dispatch's lifetime end, the mid-turn child
        if core_error is not None:
            print(f"not pushed: {CORE_MISSING} ({core_error})", flush=True)
            sys.exit(3)  # a refusal's code: 1 is a crash's
        sys.exit(push_verb(sys.argv[2:]))
    if sys.argv[1:] == ["limit", REDIRECT_KEY]:  # `regatta limit`'s trial read (wharf's `limits`)
        if core_error is not None:
            print(f"not read: {CORE_MISSING} ({core_error})", file=sys.stderr)
            sys.exit(3)
        print(redirect_switch())
        sys.exit(0)
    # whatever the locale: a path is read by its own bytes, and a refusal that cannot be encoded reads as an allow
    sys.stdin.reconfigure(encoding=sys.getfilesystemencoding(), errors="surrogateescape")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if core_error is not None:
        try:
            core_missing(core_error)
        except Exception as exc:  # a deny path that crashed: still never a non-zero exit
            print(f"checkpoint: {CORE_MISSING} ({exc})", file=sys.stderr)
        sys.exit(0)
    try:
        main()
    except Exception as exc:  # never break a turn over a checkpoint
        print(json.dumps({"systemMessage": f"⚠ checkpoint hook failed: {exc}"}))
    sys.exit(0)
