#!/usr/bin/env python3
"""Stalls: work that stopped without saying so, sorted into the stall classes S1–S7
(docs/record/chain-manager-2026-10-11.md section 4 and its launch review; orchestration B1).

    stalls.py [--json] [--no-peer]   every stall on this Mac and each peer that is no yard, one line each

`helm board` draws a card per stall and `helm tick --dry-run` prints what it would do; both call
judge(). Nothing here acts: the live calls are `dispatch-rc live --no-reap` (the run count an S2
needs; it never reaps) and the landed check's GitHub ask (at most GH_LANDED_CAP a pass; the tick's judge alone
writes landed.py's proof file, under landed_cache_writable), and the build box is read over one ssh, never written (ssh runs laptop → build
box only) — while it is no scope's yard: a yard judges its own store on its own tick (skipper-resilience
S8), and the laptop leaves it out (peers()). The actions are B3's, bin/stalls_tick.py, and so are the gates (armed, the week, `account
pick`, the lock, the depth cap, the retry memory in stalls.jsonl): a stall here carries the class's
action and the facts those gates read, nothing decided past that.

What is read:
    run records      ~/Library/Logs/claude-weekly/run-seed-runs/*.json on both Macs, through
                     dispatch-rc's typed() (dispatch wrote every value as a string until B2)
    the registry     through the harness adapter's V4 list and V3 status
                     (bin/harness_adapters/claude_code.py) — nothing of Claude's is read here
    autofinished     <common git dir>/claude/autofinished of each repo in repos.json cloned here,
                     with the stopped worktree's autofinish.json (the laptop's only: the build box
                     is disarmed for launch, and a finish this Mac put that another host ran has its
                     end written here by this Mac's queue sweep — dispatch-queue's tomb_line — so a
                     launch stalls only here)
    the plan store   helmlib.state() of every plan on this Mac (S7)
    ask poll's cache ~/Library/Caches/ask/asks.json: a WAITING line whose branch holds an open D-item
                     is already an ask (`asks N`), never also a stall (launch review, S6)
    Codex            the codex adapter's own run records (harness-runs/codex-*.json): a harness Codex run
                     that ended failed is an S1 card, raised (the Codex section below; vendor-fence)
    Orca             `bin/harness list --harness orca --unsettled`, and the orca adapter's task-list,
                     run-show and `check --peek` (this Mac only; the Orca section below, B8)
    landed proofs    helmlib.run_branch_landed: landed.py's roads and proof file (`.git/claude/after-landed.json`),
                     helm's PR cache and GitHub's pulls list (capped, never for a guarded repo)
    the canary       wharf-runs' `clock canary check --json` (this Mac only; the class `start path dead`,
                     orca-launcher S7): one stall per canary beat that fails, raised

A stall record — the shape B3 acts on and its classifier (D4 = C, `bin/gate classify`) reads:
    class      S1…S7, or None in `unsure` (the rules could not tell; B3's classifier's input)
    action     retry (A1, S1, S3) | start (A1, S2) | relaunch (A2, S4) | relay (an Orca question, S6) |
               raise (A3) | classify (unsure)
    raise_to   owner | skipper, for a raise (`manager` before rename S5, and the owner's name before
               the scrub: stalls.jsonl keeps both, read forever — only the skipper's is matched)
    key        the retry memory's key: (host, repo, topic, brief_blob) for a build step — the tip
               moves with every checkpoint, so it cannot key a step's once — (host, branch, tip)
               for a launch, (host, plan, task) for S7. key_kind says which
    rule       the rule that decided, as bin/session_status.py names its rules
    evidence   short lines for the card: the record, its end, the last reply's last line, the
               autofinished line
    plus host, repo, topic, branch, run (the record's file name), session, since, depth, brief,
    manager, plan, tip, guarded, title, column (the board's); `dispatch`, the record's fields a
    re-dispatch needs (DISPATCH_KEYS); for S4 the worktree, the stopped run's `by` and `af_rule`;
    for an unsure run its last reply (REPLY_CHARS) and its end, the classifier's input

Which records are judged: a build step (topic not `finish-*`; S1, S2, S6 apply to build steps
only, launches are autofinish's, and S5 to a step whose login was signed out and not put back), whose branch still exists where it ran (a launched branch moves to
refs/archive) and that nothing has superseded — no later record of the same repo on the same topic
or branch, on either Mac (a step run again, by hand or by the chain, or a launch started on it). An ended or
gone record whose branch already landed is skipped (`skipped`, a note), and so is an unclosed S3 older than
helm/s3-max-age-h, which reads only the kept proofs.

Stdlib only, Python 3.9. STALLS_PEERS (`buildbox=buildbox-ssh`; empty: none;
unset: the config dir's `wharf-runs/ssh`), STALLS_SSH,
STALLS_REPOS (colon-separated repo paths), STALLS_ORCA (0: no Orca read, and so no canary read unless
STALLS_CANARY names a stand-in), STALLS_CANARY (0: no canary read; a command: stands in for `clock
canary check --json`), STALLS_HARNESS (bin/harness stands in), STALLS_S3_MAX_AGE_H (`helm/s3-max-age-h`, default 48)
and the HOME the tests move are the knobs.
"""
# cq: new-giant the peer probe ships this file's functions by their source text; a split is a change of its own
import argparse
import functools
import glob
import hashlib
import inspect
import json
import os
import re
import shlex
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import helmlib  # noqa: E402
from stalls_builder import builder_facts, builder_private, builder_queue_facts, judge_builder  # noqa: E402

# wharf-runs' Claude Code adapter, found beside its harness (helmlib.harness_adapter); None when
# wharf-runs is not installed, and then there are no runs to judge (judge() says so)
ADAPTER = helmlib.harness_adapter("claude_code.py")
# machine → the ssh alias the laptop reads it with (pickup's PEERS, the config dir's `wharf-runs/ssh`):
# the build box has none for the laptop, which sleeps, so a stall is judged from the laptop
# (chain-manager D2 = digest D5 A) — until the box is a scope's yard, which judges its own
# (skipper-resilience S8, peers())
PEERS = helmlib.ssh_peers()
SSH_TIMEOUT = 10        # ConnectTimeout: a sleeping peer holds a connect ~75 s (R2)
PROBE_TIMEOUT = 90      # the whole read, transcripts included
IDLE_DECIDES = 3600     # a live run idle this long: its last reply decides (section 4, A4)
TOOL_USE_STALL = 35 * 60  # a live run whose newest transcript entry is an unanswered tool_use past 35 min:
                          # above dispatch's BASH_DEFAULT_TIMEOUT_MS (30 min), so a long foreground Bash still
                          # inside its own cap is working, not stuck
S7_QUIET = 30 * 60      # a ready task nobody reported on for this long (S7)
S3_MAX_AGE_H = helmlib.S3_MAX_AGE_H
s3_max_age_h = helmlib.s3_max_age_h
TEXT_LINE = 160         # an evidence line's length
# dispatch's `no launch` reasons the later rules judge as on main: a queued or requeued next step (the queue-first
# rule), a crash or an API error (S1's retry), its own pending work, an ask or a relay (asks N, the live skipper)
# dispatch's no_handover: a default or ask run that had no hand-over to land it (the landing review's pick B)
NO_HANDOVER = "no launch — no hand-over:"
# a clean vendor run's hand-over, which dispatch's shell runs after run-vendor exits, takes seconds; past this a
# record with no `launch` raises though that shell still lives (S5's landing review, round 3)
HANDOVER_GRACE = 30 * 60
# refusals that are the ask itself (the judge read the closing line's question as the owner's): the ask's rules card them
ASK_REFUSALS = ("no launch — open for", "no launch — its last reply stops for", "no launch — its relayed or waiting question",
                "no launch — its last reply contains a ⚠")
LAUNCH_OWN_RULES = re.compile(r"no launch — (?:a next step is |it was requeued \(dispatch --requeue\)|the build run ended with "
                              r"|it ended idle on an API error|the mode is now "
                              r"|its last reply waits on its own work|its last reply stops for |its relayed or waiting question"
                              r"|it ended by |its last turn ended on Claude Code|its last reply could not be read)")
GUARDED = helmlib.GUARDED

# autofinished's stop text that means the network, sleep or a login's usage limit, anchored at its start
# (R4: a WAITING line that quotes an API error must not match); a limit is the login's, and the relaunch
# picks a login afresh (only the named windows the pick judges: autofinish-run's S4_RE comment). "Not logged in"
# is a person's (S5, auth-required). The last alternatives are autofinish-run's CUT_WORDS and QUIT_WORDS:
# a lifetime cut or unexpected busy quit, relaunched once; its curated tip is the stop's own, as a limit's is.
NET_RE = re.compile(r"^(?:API Error\b|Your computer went to sleep|.{0,60}\bECONNREFUSED\b|You(?:'|’)ve hit your (?:5-hour |weekly |session )limit\b|Cut at its lifetime cap while still at work\b|Session quit by itself while still at work\b)")
CUT_RE = re.compile(r"^(?:Cut at its lifetime cap while still at work|Session quit by itself while still at work)\b")
LOGIN_RE = re.compile(r"Not logged in|/login\b|OAuth token|authentication_error", re.I)
# any Claude Code usage-limit end, anchored at its start (R4: a WAITING line quoting a limit is no limit stop): a build
# stop it matches is the owner's S6, live or ended, unless LOGIN_LIMIT_RE names its window: then S1 with `limit: True`, a
# bounded wait on dispatch while live (stalls_tick.decide's live-limit rule), once ended re-dispatched with `--account auto`
# (revision 10). `judge_launches` rules S5 limit stops outside NET_RE's named windows (per-model, bare) `limit` (stuck-ships S2).
LIMIT_RE = re.compile(r"^You(?:'|\u2019)ve hit your (?:[A-Za-z0-9_-]+ )?limit\b", re.I)
# Only these login windows are recovered by dispatch-rc's LIMIT_RE; other limits need the owner.
LOGIN_LIMIT_RE = re.compile(r"^You(?:'|’)ve hit your (?:5-hour |weekly |session )limit\b", re.I)
# a per-model or bare limit, live or ended: raised, never retried with --account auto (account pick judges no such window)
OUTSIDE_RECOVERY = "usage limit, outside dispatch recovery"
# a live login-window stop's S1 card waits on dispatch, never re-dispatches (stalls_tick.decide's live-limit rule)
LIVE_LIMIT_SUGGESTED = "wait: dispatch ends the live process and requeues it, while its watcher lives"
# dispatch's own words (bin/dispatch): the run-cap refusal a `--next` ends on (S2), and deep()'s
# depth line (S6, never retried)
CAP_RE = re.compile(r"the next step waits for a run to end", re.I)
# dispatch's pending line once the queue holds a step (its queue_close): `queued <branch> (<priority>); the next
# step waits for a run to end`, the branch it queued named in it (S3's third landing review, item 6)
PENDING_RE = re.compile(r"\bqueued (\S+) \((?:low|normal|high|force)\); the next step waits for a run to end\b")
DEEP_RE = re.compile(r"the next step waits for [\w' ]{1,40}? to start it", re.I)   # a person's name, or the owner
# a record's end that is a person's decision or dispatch's own retry: never a stall (F11)
NOT_STALLS = re.compile(r"^(?:ended by dispatch --end|never started)")
# S10 (dispatch --requeue): a run its host handed back, ended with this reason; its step waits in the queue
REQUEUED_END = re.compile(r"^requeued from (\S+)")
# dispatch-rc's sign-out road ends a run `requeued from <host> (login)` (dispatch --requeue --why login): the board's
# one card for the sign-out says so, beside where the step went (signout-midrun, S10 of docs/orca-logins-2026-11-19.md)
SIGNED_OUT_END = re.compile(r"\(login\)\s*$")
SIGNED_OUT_NOTE = " — its login was signed out; the next run draws another"
# the same sign-out on a run that was not put back (no mark, a pinned login, a landing, no queue home, or its one re-put
# spent): dispatch-rc ends it `idle N min, its login was signed out, its last turn ended on an API error`. A person
# signs the login in, so it is S5's card, never S1's API-error retry, which would meet the same login
# (signout-midrun-edges d)
SIGNED_OUT_STOP = ", its login was signed out, "
# S10(e): a host that may sleep says so — a `<host>:sleeps` line here, or the core's laptop — and, unreachable with
# no fresh queue word of its own (seen_at, which its sweep writes), reads `asleep`; any other host stays unreachable
POWER_KEY = "wharf-runs/power"
SLEEP_AFTER = 2 * 600   # two of dispatch-queue's sweeps, as its queue-silent card waits
GONE_ENDS = re.compile(r"^(?:tidied: its claude was gone|claude exited by itself)")
LIMIT_END = "its last turn hit a usage limit"

ACTIONS = {"S1": "retry", "S2": "start", "S3": "retry", "S4": "relaunch"}
WONT_START = "skipper won't start"   # skipper-resilience S5's class: a scope's skipper failed three starts (raised)
CANARY_DEAD = "start path dead"      # orca-launcher S7's class: a canary beat is outside its window, or its run reached no first turn (raised)
CANARY_TIMEOUT = 135                 # `clock canary check`: two Orca CLI reads of 60 s each and two 5 s sysctl
CANARY_BRAKE_GRACE = 90 * 60         # an hourly beat's window (60 + clock's CANARY_GRACE 30): what a brake's end owes it
CANARY_AGO_RE = re.compile(r"\d+ min ago")
CANARY_KEY_RE = re.compile(r"^canary ([^:\s]+):\s*(.*)$", re.S)
# a raise to the ship's live skipper: written `skipper` since rename S5, `manager` read forever (stalls.jsonl)
RAISE_TO_SKIPPER = ("skipper", "manager")
DISPATCH_KEYS = ("repo", "wt", "model", "effort", "model_why", "yolo", "pin", "manager", "manager_host",
                 "manager_account", "plan", "plan_space", "manager_typed", "manager_scope",   # typed-send's marks, which a retry keeps
                 "arm", "arm_brief", "brief_class", "prio", "size_why", "launched_by")   # launched_by: the first run's launcher, a retry's too; arm: the builder rotation's draw (dispatch's),
                                  # which a retry carries on, with its class (a Claude record's arm_brief, a vendor's brief_class);
                                  # prio: its rank in the queue, which a retry keeps (stalls_tick.prio_of);
                                  # size_why: a ship's --size-why, which a retry carries so a later plain re-ship reuses it
# what names the session that starts another (the core's SESSION_CALLER_IDS and dispatch's transport): the tick strips it
CALLER_ENV = ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "CODEX_SESSION_ID", "AGY_SESSION_ID",
              "ANTIGRAVITY_CONVERSATION_ID", "GEMINI_SESSION_ID", "SESSIONPIPE_LAUNCHED_BY", "DISPATCH_LAUNCHED_BY")
REPLY_CHARS = 1500      # of an unsure run's last reply, for B3's classifier (never a guarded repo's)
SUGGESTED = {
    "retry": "re-dispatch once, fresh from the brief, with a note (A1)",
    "start": "start the next step once dispatch-rc live --no-reap is under the cap (A1)",
    "relaunch": "autofinish-run <worktree> --by chain, once on this tip (A2)",
    "raise": "raise it (A3)",
    "classify": "ask B3's classifier (bin/gate classify)",
    "relay": "bin/ask relay <doc> <Dn>, once, to the run's skipper (an Orca worker's question, B8), or to the scope's "
             "skipper (an ask a deaf typed skipper left, typed-send)",
    # stuck-ships S3: the tick's lander road (lander_tick.py), where the relaunch gate and the tick are on here
    "road": "the lander's road: autofinish-run, its cap in lander.json (stuck-ships S3)",
    "wait": LIVE_LIMIT_SUGGESTED,   # a live login-window limit stop: dispatch's, never the tick's (live_limit)
}


# a live login-window limit stop waits on dispatch's watcher, which ends and requeues it within a poll or two; a stop
# it has not ended this long after the stop (a watcher dead or looping on a refused requeue) is raised, never held
LIVE_LIMIT_WAIT = 30 * 60


def live_limit(s: dict, t: float) -> dict:
    """stalls_tick.decide's verdict for a live limit card (`live` and `limit`): wait on dispatch, raised once
    LIVE_LIMIT_WAIT has passed since the card's stop. Bounded from the card alone, so it needs no memory: a raise
    withheld forever hides a dead build (decide's QUEUE_WAIT_MAX rule). Counted from `stop_at`, the stop row's own time
    (the adapter's terminal_limit_at), never the card's `since` (the last row of any kind, which a meta row or a tool
    result after the stop moves on); a stop of unknown age is raised. Fixed texts: the log writes a line per changed
    verdict (R6)."""
    stop = s.get("stop_at")
    if not isinstance(stop, (int, float)):
        return {"action": "raise", "why": "a live limit stop of unknown age: raised, never held"}
    if t - stop >= LIVE_LIMIT_WAIT:
        return {"action": "raise", "why": "dispatch did not end the live limit stop within %d min" % (LIVE_LIMIT_WAIT // 60)}
    return {"action": "wait", "why": "usage limit: dispatch owns the live process and its end"}


def live_limit_raised(x: dict, now: float) -> dict:
    """judge()'s card past live_limit's bound: rewritten as the raise it is, so the owner's column shows what is owed
    (decide raises it by its rule, the board prints `→ raise`), never a `wait` card dispatch missed (round 3)."""
    v = live_limit(x, now)
    if x.get("action") == "wait" and x.get("live") and x.get("limit") and v["action"] == "raise":
        x.update(action="raise", raise_to="owner", suggested=SUGGESTED["raise"], rule="live: usage limit, " + v["why"])
    return x


def what_of(s: dict) -> "str | None":
    """The tool action for a stall's recovery action, or None for a raise."""
    return {"retry": "redispatch", "start": "start", "relaunch": "relaunch", "classify": "redispatch",
            "relay": "relay"}.get(s["action"])


def _load_bin(name):
    """A peer's dash-named script as a module (wharf-runs' dispatch-rc: typed(), same(),
    watcher_gone()), through the core's tool(); None when it is not installed."""
    path = helmlib.peer(name)
    if not path:
        return None
    loader = SourceFileLoader(name.replace("-", "_"), str(path))
    mod = module_from_spec(spec_from_loader(loader.name, loader))
    loader.exec_module(mod)
    return mod


def pause_words(cap: int) -> str:
    """At a run cap of 0, the key that paused this host (`dispatch-rc run-pause`), after a `; `; else nothing."""
    if cap != 0:
        return ""
    try:
        r = subprocess.run([str(helmlib.peer("dispatch-rc") or "dispatch-rc"), "run-pause", helmlib.host(), "0"],
                           capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return ""   # the wait stands without its key
    return "; " + r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else ""


def adapter():
    if not ADAPTER:
        return None
    loader = SourceFileLoader("claude_code_adapter", str(ADAPTER))
    mod = module_from_spec(spec_from_loader(loader.name, loader))
    loader.exec_module(mod)
    return mod


def runs_dir():
    return Path(os.environ.get("HOME") or Path.home()) / "Library/Logs/claude-weekly/run-seed-runs"


def launching(topic):
    return str(topic or "").startswith("finish-")


def merge_run(st):
    """A vendor build's merge run (run-vendor's merge_run, through dispatch --start: its record's `merge_for`): its
    launcher waits on it and judges its end, holding with its reason where it did not settle the merge, so it is
    never a build step of its own, nor a later record that hides the build it served (merge-hold-heal)."""
    return isinstance(st, dict) and bool(st.get("merge_for"))


@functools.lru_cache(maxsize=4096)
def _path_name(path):
    return Path(path).name


def repo_name(path):
    return _path_name(str(path or ""))   # judge_runs asks it of every record for every record


# ---------------------------------------------------------------------------- facts, here or there

def waiting_prefix():
    """The core's WAITING line opening (common.WAITING_PREFIX: the owner's address, if configured, then
    the words); the words alone without a core. Read here and sent to the peer: facts() runs there
    without the core."""
    try:
        return helmlib._common().WAITING_PREFIX
    except Exception:
        return "THIS SESSION IS WAITING FOR YOU — "


def facts(records, ad, same, watcher_gone, guarded, waiting=None):
    """What each record's host knows of it, in one shape for both Macs — this function runs here,
    and on a peer inside the ssh probe (its source is sent, as pickup sends PEER_PROBE): {name:
    {"alive", "watcher", "branch", "status", "owner"}} plus "live", the V4 list's session ids and
    states. `branch` is True/False for the branch's refs/heads on this host, None when the repo is
    not here. `status` (V3) is read for a build step only, without its text in a guarded repo.
    `owner` is the run's worktree lock (`<git dir>/claude/owner.json`, hooks/common.py's shape) as
    its host has it: B3's gate 5 reads it, and a peer's can only be read there. `waiting`: the WAITING
    line's opening (waiting_prefix(), the caller's), matched as common.ending reads a reply — link lines
    may follow it, markup around it changes nothing; without an address in it, any `<name>, ` opens it."""
    import re as _re
    import subprocess as sp
    import time as _time   # its own: on the peer this function's source runs beside the adapter's, not this module's
    refs = {}
    words = (waiting or "THIS SESSION IS WAITING FOR YOU — ").strip()
    if "," not in words.split(" THIS SESSION")[0]:
        words = words.split(", ", 1)[-1]
    link = _re.compile(r"^(?:\[[^\]]*\]\([^)]*\)|https?://\S+|<[^>]+>)(?:\s*[|·—-]\s*(?:\[[^\]]*\]\([^)]*\)|https?://\S+))*"
                       r"(?:\s*\(course local to [^()]*\))?$")   # keel line's note of a local course (its lib/chat_picks.py)

    def ends_waiting(text):
        lines = [x.strip() for x in (text or "").splitlines() if x.strip()]
        while lines and link.match(lines[-1]):
            lines.pop()
        last = lines[-1].strip("*`_ ") if lines else ""
        # the core's mark (🛑, its MARKS; spaced or not, as the core's _MARK_RE) and markup inside it; written out, as this runs on a peer without the core
        last = _re.sub("^[\u2190-\u2bff\U0001F000-\U0001FAFF\ufe0f\u200d]+[ \t]*", "", last).strip("*`_ ")
        last = _re.sub(r"^[^,]{1,40}, (?=THIS SESSION)", "", last) if "," not in words.split(" THIS SESSION")[0] else last
        return last.startswith(words)

    def has_branch(repo, branch):
        if not repo or not branch:
            return None
        if repo not in refs:
            try:
                r = sp.run(["git", "-C", repo, "for-each-ref", "--format=%(refname) %(objectname) %(committerdate:unix)", "refs/heads/"],
                           capture_output=True, text=True, timeout=15)
                if r.returncode == 0:
                    rmap = {}
                    for ln in r.stdout.splitlines():
                        ps = ln.split()
                        if ps:
                            rmap[ps[0]] = [ps[1], int(ps[2])] if len(ps) >= 3 and ps[2].lstrip("-").isdigit() else None
                    refs[repo] = rmap
                else:
                    refs[repo] = None
            except (OSError, sp.TimeoutExpired):
                refs[repo] = None
        return None if refs[repo] is None else ("refs/heads/" + branch) in refs[repo]

    def owner(wt):
        if not wt:
            return None
        try:
            r = sp.run(["git", "-C", wt, "rev-parse", "--absolute-git-dir"], capture_output=True, text=True, timeout=15)
            if r.returncode or not r.stdout.strip():
                return None   # a worktree gone: no lock, never ./claude/owner.json of the tick's own cwd
            with open(os.path.join(r.stdout.strip(), "claude", "owner.json")) as fh:
                d = json.load(fh)
        except (OSError, ValueError, sp.TimeoutExpired):
            return None
        return d if isinstance(d, dict) else None

    def review(wt, session):
        # the run's own review loop (wharf-runs' build-review: <git dir>/claude/build-review.json, one loop per
        # session): its rounds, the last round's check and its end, for the run-end digest (overhead S3). A record
        # another session kept is an earlier run's loop on the same worktree: none of this run's
        if not wt:
            return None
        try:
            r = sp.run(["git", "-C", wt, "rev-parse", "--absolute-git-dir"], capture_output=True, text=True, timeout=15)
            if r.returncode or not r.stdout.strip():
                return None
            with open(os.path.join(r.stdout.strip(), "claude", "build-review.json")) as fh:
                d = json.load(fh)
        except (OSError, ValueError, sp.TimeoutExpired):
            return None
        if not isinstance(d, dict) or (session and d.get("session") and d.get("session") != session):
            return None
        # type([]), never the name: on the peer this source runs beside the harness adapter's, whose own `def list()`
        # shadows the builtin, and an isinstance() against it raised and took the whole probe down (the peer "unreachable")
        rounds = [x for x in d.get("rounds") if isinstance(x, dict)] if isinstance(d.get("rounds"), type([])) else []
        check = rounds[-1].get("check") if rounds else None   # the last round's, as build-review reads it: unrecorded is none
        outcome = d.get("outcome") if d.get("ended") and isinstance(d.get("outcome"), str) else None
        # a stopped end the loop went on to land (build-review's `landed` equal to its end: park's land road after a cap,
        # a Redesign? answered land as is) is no stop: digestlib.owed would name it the owner's (park-land-on-green's
        # landing review), where the run handed its landing over
        if outcome and d.get("landed") is not None and d.get("landed") == d.get("ended"):
            outcome = "landed"
        return {"rounds": len(rounds), "check": check if check in ("green", "red") else None, "outcome": outcome}

    def tip(where, branch):
        # [sha, commit time] of the run's branch, so the digest's PR is one this tip belongs to (helmlib.pr_state:
        # a merged or closed PR does not end a branch that moved on after it, the trap of a PR matched by name alone)
        if not (where and branch):
            return None
        try:
            r = sp.run(["git", "-C", where, "log", "-1", "--format=%H %ct", "refs/heads/" + branch, "--"],
                       capture_output=True, text=True, timeout=15)
            sha, ct = r.stdout.split()
            return [sha, int(ct)] if not r.returncode else None
        except (OSError, ValueError, sp.TimeoutExpired):
            return None

    out = {}
    keep = getattr(ad, "keep", None)   # one registry read for the pass, not one a record (a stand-in has none)
    if keep:
        keep(120)
    for name, st in records:
        f = {"alive": False, "watcher": False, "branch": None, "status": None, "owner": None}
        try:
            f["alive"] = bool(same(st))
        except Exception:   # a pid past 2**31, a registry file that is no object: not running
            f["alive"] = False
        try:
            f["watcher"] = isinstance(st.get("watcher"), int) and not watcher_gone(st)
        except Exception:
            f["watcher"] = False
        f["branch"] = has_branch(st.get("repo"), st.get("branch"))
        if f["branch"] and refs.get(st.get("repo")):
            bt = refs[st.get("repo")].get("refs/heads/" + str(st.get("branch") or ""))
            if bt:
                f["branch_tip"] = bt
        reason = str(st.get("end_reason") or "")
        topic = str(st.get("topic") or "")
        if st.get("session") and not topic.startswith("finish-") and f["branch"] \
                and not reason.startswith(("ended by dispatch --end", "never started")):
            # helmlib.guarded's rule, spelled out: this function's source runs on the peer too, without helmlib
            g = any(part.casefold() in {x.casefold() for x in guarded} for part in str(st.get("repo") or "").split("/"))
            try:
                if st.get("mode") == "vendor" or "last_answer" in st:
                    f["status"] = {"state": "working" if f["alive"] and not st.get("ended") else "ended",
                                   "last_message": "" if g else st.get("last_answer") or "",
                                   "last_at": st.get("ended") or st.get("started"), "record": True}
                else:
                    f["status"] = ad.status(st["session"], read_reply=not g)
            except Exception as e:
                f["status"] = {"error": str(e)[:200]}
            f["owner"] = owner(st.get("wt"))
        try:   # only an end the digest may still read (DIGEST_HORIZON, a day, written here: this runs on the peer too)
            fresh = _time.time() - float(st.get("ended") or 0) <= 86400
        except (TypeError, ValueError):
            fresh = False
        if fresh and (st.get("manager") or st.get("plan")) and not topic.startswith("finish-"):
            f["review"] = review(st.get("wt"), st.get("session"))
            f["tip"] = tip(st.get("wt") or st.get("repo"), st.get("branch"))
        out[name] = f
    if keep:
        keep(0)
    # skipper-modes S5: every live session's state, cwd and branch (a peer's permission prompts are
    # carded from these), and the sessions no run owns whose last reply ends on the WAITING line —
    # read for that line only, never kept: the card is the repo, "waiting on <owner>" and a link (K6)
    live, waiting = [], []
    try:
        for r in ad.list():
            live.append({"session_id": r["session_id"], "state": r["state"], "cwd": r.get("cwd"),
                         "branch": r.get("branch"), "updated": r.get("updated_at")})
            if (r.get("native") or {}).get("run") or not r.get("session_id"):
                continue
            # a guarded repo's reply is never read (this function's rule above; landing review 15)
            if any(part.casefold() in {x.casefold() for x in guarded} for part in str(r.get("cwd") or "").split("/")):
                continue
            try:
                text = (ad.last_reply(r["session_id"]) or {}).get("text") or ""
            except Exception:  # cq: broad-silent the adapter's reply read is a peer's: an unread reply is no waiting session
                continue
            if ends_waiting(text):
                waiting.append({"session_id": r["session_id"], "cwd": r.get("cwd"), "branch": r.get("branch"),
                                "since": r.get("updated_at")})
    except Exception:  # cq: broad-silent the adapter's session list is a peer's: one that will not read keeps the rows read so far
        pass
    return {"records": out, "live": live, "waiting": waiting}


PROBE_MAIN = r'''
import types
RUNS = os.path.join(os.environ.get("HOME") or os.path.expanduser("~"), "Library/Logs/claude-weekly/run-seed-runs")
recs = []
for path in sorted(glob.glob(os.path.join(RUNS, "*.json"))):
    try:
        with open(path) as fh:
            st = typed(json.load(fh))
    except (OSError, ValueError):
        continue
    if isinstance(st, dict):
        recs.append((os.path.basename(path), st))
ad = types.SimpleNamespace(status=status, list=list, last_reply=last_reply, keep=keep)
res = facts(recs, ad, same_lite, watcher_gone, tuple(json.loads(sys.argv[1])), json.loads(sys.argv[2]) if len(sys.argv) > 2 else None)
res["raw"] = dict(recs)
builder_helm = None
try:
    builder_rc = _rc()
    builder_path = builder_rc.common.tool("helmlib.py") if builder_rc else None
    if builder_path:
        builder_helm = builder_rc.common.load_source("builder_helm", builder_path)
        builder_helm.guard_unread(fresh=True)
except (Exception, SystemExit):   # noqa: BLE001  # cq: broad-except a peer's torn helmlib hides the builder reasons alone
    builder_helm = None
res["builder"] = builder_facts(os.path.dirname(RUNS), [st for _, st in recs], BUILDER_ARMS,
    private=lambda repo: not builder_helm or not repo or builder_helm.guard_unread() or builder_helm.guarded(repo))
res["home"] = os.environ.get("HOME")
res["main_red"] = main_red_view(tuple(json.loads(sys.argv[1])))
print(json.dumps(res))
'''

SAME_LITE = r'''
def same_lite(st):
    """dispatch-rc's same() for the probe: the pid alive with its recorded start; a record from
    before proc_start was recorded counts as alive while its pid is (no registry to ask here)."""
    pid = st.get("pid")
    if not isinstance(pid, int):
        return False
    if st.get("proc_start"):
        return running(pid, st["proc_start"])
    try:
        os.kill(pid, 0)
        return True
    except (OSError, OverflowError):
        return False
'''


def probe_source(rc):
    """The script a peer runs: the adapter, dispatch-rc's own typed()/proc_start()/running()/
    watcher_gone(), facts() — the same code as here — and a main that prints one JSON object."""
    # the adapter's own source: bin/harness_adapters/ holds source shims since regatta-modules B7, and
    # a shim sent to the peer would load the peer's copy (or fail without a regatta clone there);
    # the loaded module's __file__ is the real file's, as the shim sets it (carried from B7, 325eac3)
    parts = [Path(adapter().__file__).read_text(), "import subprocess, sys", "INTS = %r" % (rc.INTS,)]
    bc = _load_bin("buildercoin.py")
    parts.append("BUILDER_ARMS = %r" % ([a[0] for a in bc.ARMS] if bc else []))
    for fn in (rc.typed, rc.proc_start, rc.running, rc.watcher_gone, facts, main_red_view, builder_queue_facts, builder_facts):
        parts.append(inspect.getsource(fn))
    parts += [SAME_LITE, PROBE_MAIN]
    return "\n\n".join(parts)


def _loopback_target(target):
    t = target.strip().strip("[]").lower().rstrip(".")
    if t == "localhost" or t.endswith(".localhost"):
        return True
    try:
        import ipaddress
        return ipaddress.ip_address(t.partition("%")[0]).is_loopback
    except ValueError:
        return False


def peers():
    """{host: ssh alias} to read, this Mac left out. STALLS_PEERS overrides: `name=alias,…`, empty for none.
    Every peer is read, a yard too: its records and live sessions are the facts both Macs share (the
    superseded test, a skipper live over there). Which of them are judged is self_judging()'s."""
    if "STALLS_PEERS" in os.environ:
        spec = os.environ["STALLS_PEERS"].strip()
        out = dict(x.split("=", 1) for x in spec.split(",") if "=" in x)
    else:
        try:
            c = helmlib._common()
        except Exception:
            out = {h: a for h, a in PEERS.items() if h and a}
        else:
            self_host = helmlib.host().lower()
            out = {h: a for h, a in c.config_entries(c.config_lines("wharf-runs/ssh") or []) if h and a}
            # Builder users live in fleet-ssh as <vendor>@<host>, or <vendor>@localhost for this Mac's own rows.
            fleet_lines = [re.sub(r"^(\s*[^\s:#(]+:)\s+(\S+@\S+)", r"\1\2", l)
                           for l in (c.config_lines("regatta/fleet-ssh") or [])]
            for h, a in c.config_entries(fleet_lines):
                user, sep, target = a.partition("@")
                user, target = user.strip().lower(), target.strip()
                if not (h and sep and target and user in ("antigravity", "codex")):
                    continue
                if _loopback_target(target) and h.lower() not in _owned(self_host):
                    continue
                out.setdefault(h, a)
    out.pop(helmlib.host(), None)
    return out


def self_judging():
    """(hosts, torn): the hosts, other than this one, whose runs are acted on where they are
    (skipper-resilience S8) — each host some scope's `yard` names runs its own tick (bin/ask
    poll_tick) — and whether that could not be told (helmlib.yard_hosts: a torn registry, no core).
    The judge still judges their records (the board shows them); the tick acts on no stall of a host
    in `hosts`, and on none of any peer's while `torn` (fail closed, the fence trap: a yard and the
    laptop must never both act on one run). With no yard set and a registry that reads, nothing changes."""
    yards, torn = helmlib.yard_hosts()
    return yards - {helmlib.host()}, torn


def asleep(host, queued, now):
    """S10(e): why an unreachable HOST reads asleep, or None. Only a host that may sleep, by a positive word: a
    `<host>:sleeps` line in POWER_KEY, or one of the core's laptops (LAPTOPS, else LAPTOP); a build host that goes down stays unreachable (the
    landing review: keyed on a missing line, every down host read asleep). And only while the queue holds no
    fresh word from it — the seen_at its sweep writes on the entries it runs, younger than SLEEP_AFTER, says it is
    awake with its ssh down. The queue is read only for such a host."""
    try:
        c = helmlib._common()
        lines = c.config_lines(POWER_KEY) or []
        laptops = {str(h).lower() for h in (getattr(c, "LAPTOPS", None) or (getattr(c, "LAPTOP", "") or "",)) if h}
    except Exception:   # noqa: BLE001 — no core: nothing can be told, so no new word
        return None
    word = next((l.partition(":")[2].strip().lower() for l in lines if l.partition(":")[0].strip().lower() == host.lower()), None)
    if word != "sleeps" and not (word is None and host.lower() in laptops):
        return None
    ents = queued.entries()
    if ents is None:
        return None   # the queue gave no answer this pass: could not tell, so unreachable as before
    seen = [int(e.get("seen_at") or 0) for e in ents if (e.get("running_on") or "").lower() == host.lower()]
    last = max(seen) if seen else 0
    if last and now - last < SLEEP_AFTER:
        return None
    return "asleep (it may sleep; %s)" % ("its queue entries unseen %d min" % ((now - last) // 60) if last else "no queue word of its own")


def read_peer(host, alias, source):
    """(facts, note): a peer's records and facts over one ssh (SOURCE: probe_source's script), or (None, "<host>:
    unreachable …")."""
    ssh = os.environ.get("STALLS_SSH") or "ssh"
    cmd = [ssh, "-o", "BatchMode=yes", "-o", "ConnectTimeout=%d" % SSH_TIMEOUT, alias,
           "python3 - %s %s" % (shlex.quote(json.dumps(list(GUARDED))), shlex.quote(json.dumps(waiting_prefix())))]
    try:
        r = subprocess.run(cmd, input=source, capture_output=True, text=True, timeout=PROBE_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, "%s: unreachable (%s)" % (host, e.__class__.__name__)
    if r.returncode != 0:
        why = (r.stderr.strip().splitlines() or ["exit %d" % r.returncode])[-1][:160]
        return None, "%s: unreachable (%d s) — %s" % (host, SSH_TIMEOUT, why)
    try:
        d = json.loads(r.stdout)
    except ValueError:
        return None, "%s: the probe printed no JSON" % host
    return d, "%s: %d records read" % (host, len(d.get("raw") or {}))


def main_red_view(guarded):
    """Lightweight incident cards alongside existing peer facts; never send diagnostics."""
    seat = os.path.expanduser("~")
    cfg = os.environ.get("REGATTA_CONFIG") or os.path.join(seat, ".config", "regatta")
    logs = os.path.join(seat, ".local", "state", "regatta")
    try:
        with open(os.path.join(cfg, "regatta/log-dir")) as f:
            logs = os.path.expanduser(f.readline().strip()) or logs
    except FileNotFoundError:
        pass
    except OSError:
        return []
    try:
        with open(os.path.join(logs, "main-red/cards.json")) as f:
            store = json.load(f)
        data, waits = store["cards"], store.get("waits") or {}
        out = []
        for key, row in data.items():
            if row.get("cleared") or any(part.casefold() in {x.casefold() for x in guarded}
                                         for part in row["repo"].split("/")):
                continue
            # the branches waiting on this card: helm hides only their own stall cards behind it
            branches = sorted(k.split("\n", 1)[1] for k, w in waits.items()
                              if "\n" in k and isinstance(w, dict) and key in (w.get("cards") or ()))
            # its opening rides along: the board hashes it, so a reopened red is a new card (build review round 1)
            out.append(dict(key=key, branches=branches, opened=row.get("opened"),
                            **{k: row[k] for k in ("repo", "host", "suite", "brief")}))
        return out
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def local_view(rc, ad):
    recs = []
    for f in sorted(glob.glob(str(runs_dir() / "*.json"))):
        try:
            st = rc.typed(json.loads(Path(f).read_text()))
        except (OSError, ValueError):
            continue
        if isinstance(st, dict):
            recs.append((Path(f).name, st))
    d = facts(recs, ad, rc.same, rc.watcher_gone, GUARDED, waiting_prefix())
    d["raw"] = dict(recs)
    bc = _load_bin("buildercoin.py")
    helmlib.guard_unread(fresh=True)
    d["builder"] = builder_facts(runs_dir().parent, [st for _, st in recs], [a[0] for a in bc.ARMS] if bc else [], private=builder_private)
    d["main_red"] = main_red_view(GUARDED)
    return d


# ---------------------------------------------------------------------------- the classes

def _last_line(text):
    lines = [x.strip() for x in (text or "").splitlines() if x.strip()]
    return lines[-1][:TEXT_LINE] if lines else ""


def pending_branch(text):
    """The branch dispatch's pending line names, when the reply ends on it, or None. The line is the reply's
    closing line as the Stop hook reads it (the core's ending(): the last closing line, only link lines after
    it, never inside a code fence), so a pending line quoted above another closing line, or in a fence, is no
    queued step; and the exact line, never the cap's words alone (S3's third landing review, item 6, and its
    in-round review). Without the core: the last line alone."""
    try:
        line = helmlib._common().ending(text)[1]
    except Exception:   # noqa: BLE001 — no core here, or one without ending(): the last line, the strict side
        line = _last_line(text)
    m = PENDING_RE.search(line or "")
    return m.group(1).strip("*`_") if m else None


def _ago(t, now):
    if not t:
        return "?"
    s = max(0, int(now - float(t)))
    return "%dm" % (s // 60) if s < 5400 else "%dh" % (s // 3600) if s < 172800 else "%dd" % (s // 86400)


def _num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _epoch(x: object) -> object:
    n = _num(x)
    if n is not None:
        return float(n)
    if isinstance(x, str) and x.strip():
        try:
            return float(x.strip())
        except ValueError:
            return helmlib._iso_ts(x)
    return None


def poll_asks():
    """{(repo name, branch)} with an open D-item in ask poll's cache (they are asks already), and each
    branch whose asks the poll resolved by reply or skipped for its merged or closed PR (`ended`): a
    WAITING run there was asked before the poll dropped its rows, and is no new stall now."""
    p = Path(os.environ.get("ASK_CACHE_DIR") or Path(os.environ.get("HOME") or Path.home()) / "Library/Caches/ask") / "asks.json"
    try:
        d = json.loads(p.read_text())
    except (OSError, ValueError):
        return set()
    return {(a.get("repo"), a.get("branch")) for a in (d.get("asks") or []) + (d.get("ended") or []) if isinstance(a, dict)}


# one queue read per pass: a fetch of the queue's home, or its cache when the home is away. list's fetch may
# wait 45 s for the clone's lock and then 30 s for the home, so 45 cut a slow read short and held every
# branch as unreadable (dispatch-queue S3's landing review, item 10): autofinish's and soundings' 90
QUEUE_TIMEOUT = 90


def queue_reader():
    """wharf-runs' queue_holds.Holds over dispatch-queue, or None with no wharf-runs here (nothing held,
    readable): the one "does the queue hold this branch" reader autofinish and sextant's soundings share
    (dispatch-queue S4; S3's third landing review, item 7). STALLS_DISPATCH_QUEUE is the tests' stand-in."""
    lib = helmlib.peer("queue_holds.py")
    q = os.environ.get("STALLS_DISPATCH_QUEUE") or helmlib.peer("dispatch-queue")
    if not q:
        return None
    if not lib:
        raise RuntimeError("a dispatch-queue with no queue_holds.py beside it")   # could not tell: held
    if str(lib.parent) not in sys.path:
        sys.path.insert(0, str(lib.parent))
    import queue_holds  # noqa: PLC0415 — wharf-runs', found through the core's tool()
    return queue_holds.Holds(q, timeout=QUEUE_TIMEOUT)


LAST_QUEUE_READ = None   # judge()'s reader of its last pass (QueueRead reads once per pass); kept off res, which prints as JSON


class QueueRead:
    """The queue-first rule (dispatch-queue S3; the contract's readers): a session that queued its step ends
    on the pending line, `queued <branch> …; the next step waits for a run to end`, and its run then ends —
    which read alone is S1's "nothing woke it", a retry of a step the queue already holds, or, on the cap's
    words, S2's start beside it. So a branch the queue holds is `queued`, never a stall; a queue that cannot
    be read holds every branch, and one store that cannot be read the branches routed to it (the readers'
    rule, queue_holds). Read once per pass, and only when a run's line asks: most passes judge no pending
    run, and a read fetches the home. The other askers are `judge_queue_accounts`, only on a pass where some
    login is cooling down (stuck-ships S2 (d)), and the card judges (`judge_after_cards`, `judge_stuck_cards`), only
    on a pass whose queue.jsonl holds a card of theirs (an after card from the last AFTER_CARD_DAYS). `judge_builder` asks
    on every pass while the builder rotation is on: the queue is where an arm nobody runs is seen to wait."""

    def __init__(self):
        self.reader, self.made, self.bad, self.last_bad, self.last_parked = None, False, None, None, False

    def entries(self):
        """The queue's entries as this pass read them, or None when it gave none (S10(e)'s asleep test)."""
        if not self.made:
            self(None, None)
        return self.reader.read()[0] if self.reader else None

    def retry_why(self, repo, branch):
        """A build retry belongs to the queue for as long as it holds the job, including a built park. `last_bad`: this
        answer holds only because the queue does not read, as __call__'s."""
        if not self.made:
            self(None, None)
        if self.reader is False:
            self.last_bad = "dispatch's queue reader failed: a queued step counts as there"
            return self.last_bad
        why = self.reader.why(repo, branch, put_holds=True) if self.reader else None
        self.last_bad = why if why and why.endswith("counts as there") else None
        self.bad = self.bad or self.last_bad   # tick() notes it: judge()'s own note was written before this read
        return why

    def remedied(self, session: "str | None", repo: "str | None", branch: "str | None") -> "bool | str":
        """True when an entry's own history says the queue put a Claude remedy run on the end of run SESSION
        (dispatch-queue's remedy_op writes `remedies`, each row naming the run it `held`). "unread", no proof of one,
        when the queue, or the store BRANCH of REPO routes to, does not read (an offline home answers with its last
        fetch, which may lack the row): the call after this one then holds the branch, and says why."""
        entries = self.entries()
        if entries is None:
            return "unread" if session else False
        if not session:
            return False
        rows = (e.get("remedies") for e in entries if isinstance(e, dict))
        if any(isinstance(r, dict) and r.get("held") == session for got in rows if isinstance(got, list) for r in got):
            return True
        return "unread" if str(self.reader.why(repo, branch) or "").endswith("counts as there") else False

    def __call__(self, repo, branch, here=None):
        """True when the queue holds BRANCH of REPO (a name). `last_bad`: this answer held only because the
        queue (or the store the branch routes to) does not read; `last_parked`: the entry is parked."""
        self.last_parked = False
        if not self.made:
            self.made = True
            try:
                self.reader = queue_reader()
            except Exception:   # wharf-runs present but its reader broken: could not tell, so held
                self.reader = False
        if self.reader is False:
            self.bad = self.last_bad = "dispatch's queue reader failed"
            return True
        if repo is None:
            return False
        why = self.reader.why(repo, branch, here=here) if self.reader else None
        self.last_bad = why if why and why.endswith("counts as there") else None
        self.last_parked = bool(why and why.startswith("its job is parked in dispatch's queue"))
        self.bad = self.bad or self.last_bad
        return bool(why)


WAITING_ON_OWNER = "waiting on the owner"
WAITING_ON_LANDER = "waiting on the lander"


def reply_kind(text):
    """bin/session_status.py's closing() on the last reply: done | waiting on the owner (WAITING_ON_OWNER,
    whatever wharf's WAITING says) | waiting on skipper (manager) | handed to its launch | waiting on the lander | waiting on its own work | None — the
    Stop hook's own reading of the line, so the same line counts here or none."""
    if not text:
        return None
    try:
        p = helmlib.peer("session_status.py")   # wharf's: the Stop hook's reader
        if not p:
            return None
        if str(p.parent) not in sys.path:
            sys.path.insert(0, str(p.parent))
        import session_status
        kind = session_status.closing(text)
        if kind == getattr(session_status, "LANDER", WAITING_ON_LANDER):
            return WAITING_ON_LANDER
        return WAITING_ON_OWNER if kind == getattr(session_status, "WAITING", None) else kind
    except Exception:
        return None


def _handed_reply(text, kind):
    if kind == "handed to its launch":
        return True
    if kind is not None or not text:
        return False
    try:
        return helmlib._common().ending(text)[0] == "handed"
    except Exception:
        return False


def evidence_line(s, n=2):
    """The card's evidence: the first n lines past the record's own name."""
    return " · ".join([e for e in s["evidence"] if not e.startswith("record ")][:n]) or None


def _stall(cls, host, st, name, rule, evidence, now, since=None, **kw):
    action = kw.pop("action", None) or ACTIONS.get(cls, "raise")
    repo = repo_name(st.get("repo"))
    qstr = str(st.get("queue") or "")
    scoped = bool(st.get("scoped") or st.get("origin") or st.get("origin_mark")
                  or qstr.startswith(("local=", "scope=")))
    rec = {"class": cls, "host": host, "repo": repo, "repo_path": st.get("repo") or None,
           "topic": st.get("topic"), "branch": st.get("branch"),
           "key": [host, repo, st.get("topic"), st.get("brief_blob")], "key_kind": "step",
           "action": action, "raise_to": kw.pop("raise_to", "owner" if action == "raise" else None),
           "suggested": SUGGESTED[action], "rule": rule, "evidence": [e for e in evidence if e],
           "run": name, "session": st.get("session"), "since": since or _num(st.get("started")),
           "depth": _num(st.get("depth")), "brief": st.get("brief"), "manager": st.get("manager"),
           "plan": st.get("plan"), "tip": st.get("tip") or None,
           "job_id": st.get("queue_job_id") or st.get("job_id") or None,
           "scoped": scoped, "guarded": helmlib.guarded(repo)}
    # what B3's re-dispatch needs to start the same step again, as dispatch recorded it (B2): the
    # repo's path on its host, the worktree, the run's mode and its skipper's road
    rec["dispatch"] = {k: st.get(k) for k in DISPATCH_KEYS if st.get(k) not in (None, "")}
    rec.update(kw)
    return rec


# typed-send's deaf rule and ships-default S3's scoped road: the readers live in typedask.py (stalls.py at 3000 lines),
# named here as before (stalls.typed_open_asks, stalls.typed_yard, … are what stalls_tick and the suites call)
from typedask import (SCOPED_RAISE, TYPED_DEAF, TYPED_STILL, scoped_run, typed_all_moved,  # noqa: E402,F401
                      typed_answered, typed_moved_gone, typed_open_asks, typed_yard, yard_wait)


def typed_scope(st, reg=None):
    """(scope, why none, yard, key) of the run's repo: by its registry key (a nested repo's is its path under the
    projects folder, never its basename), from one read, and only when exactly one scope lists it — the first of
    two (an umbrella `*` before a confidential scope) is no fence's answer (AGENTS.md's fence trap). The scope's yard
    comes from the same read (D1-B's road), or from REG, the registry a caller that judged by it already read."""
    try:
        c = helmlib._common()
        reg_d, torn = c.read_registry() if reg is None else (reg, False)
        if torn:
            return None, "the registry does not read", None, None
        repos, scopes = (reg_d.get("repos") or {}, reg_d.get("scopes") or {}) if isinstance(reg_d, dict) else ({}, {})
        repos, scopes = (repos, scopes) if isinstance(repos, dict) and isinstance(scopes, dict) else ({}, {})
        key = c.repo_key(st.get("repo"))
        # the core's own rule, one scope at a time (entry_takes: an absolute entry, a glob over an unlisted key);
        # a scope it cannot judge (TypeError) is a registry that does not read, below
        hits = [n for n, sc in scopes.items() if key and c.scope_of_repo(key, reg={"scopes": {n: sc}})[0]]
    except Exception:   # noqa: BLE001  # cq: broad-except no core, or a registry that will not read: no scope
        return None, "the registry does not read", None, None
    if len(hits) > 1:
        return None, "scopes %s all list its repo, so which skipper hears it cannot be told" % ", ".join(sorted(hits)), None, key
    if not hits:
        return None, "its repo is in no scope", None, key
    sc = scopes.get(hits[0])
    yard = sc.get("yard") if isinstance(sc, dict) and isinstance(sc.get("yard"), str) else None
    return hits[0], None, yard or None, key


def scoped_asks(host, st, name, s, ev, now, since, kind=WAITING_ON_OWNER, live=False):
    """ships-default S3: the stalls of a scope-marked run's open asks (scoped_run), judged on its own host; None when it
    is no such run or none of its asks is open here (the closing line's own rules judge it then). KIND, its closing
    line's, words the card's lead; LIVE, a run still at work (R13: its ask reaches the yard at once, not at its end)."""
    if not scoped_run(st) or host != helmlib.host():
        return None
    rows = typed_open_asks(st.get("wt"), None, st.get("session"), scoped=True)
    # a mode-ask question is the owner's (the poll's ask card, the closing line's own rules), never moved to a skipper
    rows = [x for x in rows if (x.get("mode") or st.get("task_mode")) != "ask"]
    lead = ("%s: WAITING, an ask for its scope's skipper" if kind not in ("waiting on skipper", "waiting on manager")
            else "%s: RELAYED, an ask its scope's skipper holds") % ("live" if live else "closing line")
    return typed_deaf(host, st, name, s, ev, now, since, rows=rows, lead=lead) if rows else None


def _ask_identity(row, ref):
    """The asks row's question as relayed, for the issue's subject: its own branch, which may not be the run's."""
    own = {"ask_branch": row["branch"]} if "branch" in row else {}
    return dict(own, ask_ref=ref, ask_head=row.get("ask_head"), ask_hash=row.get("ask_hash"))


def _yard_stall(host, st, name, row, rev, now, since, key, lead, where, skipper, scoped):
    """typed_deaf's D1-B road when no scope skipper is live here: the yard's tick starts one for the ask (the tick's act
    notes it there and relays once that skipper is live; skipperlib's moved store). The road is filled in by the act.
    WHERE is (scope, yard host, its ssh alias)."""
    scope, yard, alias = where
    ref = "%s#%s" % (row.get("rel") or row.get("doc"), row.get("item"))
    rec = _stall("S6", host, st, name, lead + " — moved to skipper · %s on %s"
                 % (scope, yard), rev, now, since, action="relay", key=key, key_kind="question", raise_to="owner",
                 **_ask_identity(row, ref),
                 relay={"doc": row.get("doc"), "item": row.get("item"), "task": row.get("task") or st.get("topic"),
                        "as_run": True, "needs": st.get("needs") or None, "yard": {"scope": scope, "host": yard, "alias": alias,
                                 "ref": ref,
                                 # what the tick reads again to drop the yard's row once the ask is no longer
                                 # open here (stalls_tick.yard_drops: answered in the typed session, or the run gone)
                                 "open": {"wt": st.get("wt"), "skipper": skipper, "session": st.get("session")}}})
    if scoped:
        # R16: raised once no skipper came up there this long after the first note; its drop reads every open row
        rec["relay"]["yard"]["wait"] = SCOPED_RAISE
        rec["relay"]["yard"]["open"]["scoped"] = True
    for k in ("manager", "manager_host", "manager_account", "plan_space", "manager_typed", "manager_scope", "ship_scope"):
        rec["dispatch"].pop(k, None)
    if st.get("task_mode"):
        rec["task_mode"] = st.get("task_mode")
    return rec


def typed_deaf(host, st, name, s, ev, now, since, rows=None, lead=None):
    """The stalls of a RELAYED run whose typed skipper is deaf (TYPED_DEAF above), one per open ask, or []. With ROWS
    (scoped_asks: a run with no skipper that named its scope), those asks take the same road with no deaf wait."""
    scoped = rows is not None
    if not scoped and (str(st.get("manager_typed") or "") not in ("1", "True", "true") or host != helmlib.host()):
        return []
    skipper = st.get("manager")
    if not scoped:
        rows = typed_open_asks(st.get("wt"), skipper, st.get("session"))   # the cheap read first: most runs have none
    if not rows:
        return []
    try:
        import asklib
    except ImportError:
        return None if scoped else []   # scoped: the closing line's own rules card it (scoped_asks' None)
    # every login's registry, Orca profiles included (AGENTS.md: a session registry is not one folder); a scoped run
    # has no skipper of its own to read
    reg = None if scoped else (asklib._newest_record if hasattr(asklib, "_newest_record") else asklib.registry)(skipper)
    still = bool(reg) and reg.get("status") in TYPED_STILL
    lead = lead or ("closing line: WAITING, an ask for its scope's skipper" if scoped else "closing line: RELAYED, its typed skipper deaf")
    scope, why_none, scope_yard, key = typed_scope(st)
    # read by this host's own name, the one skipperlib writes the record under
    sk = asklib.standing_skipper(host=helmlib.host(), scope=scope) if scope else None
    live_sk = sk.get("manager") if sk and sk.get("manager") != skipper else None
    # D1-B's road when no scope skipper is live here: the scope's yard, read once for every row
    yard, alias, yard_why = typed_yard(scope, scope_yard, host, key) if scope and not live_sk else (None, None, None)
    out = []
    for row in sorted(rows, key=lambda x: x.get("t") or 0):
        at = float(row.get("t") or now)
        # the studio brake's minutes are nobody's (helmlib.braked_within, as skipperlib.deaf counts them)
        quiet = now - at - (helmlib.braked_within(at, now) if hasattr(helmlib, "braked_within") else 0)
        ref = "%s#%s" % (row.get("rel") or row.get("doc"), row.get("item"))
        # the run is in the key: a later run's ask of the same item is its own, never the earlier relay's memory
        key = [host, repo_name(st.get("repo")), st.get("topic"), "deaf " + ref, name]
        gone_from = None
        if row.get("manager") != skipper:
            # moved to the scope's skipper (the tick's relay rewrote the row), whatever the typed session does now:
            # raised once that skipper is gone, its move found no road, or TYPED_DEAF passed unanswered there too —
            # never left to a skipper whose own deaf rule counts leased ships only. A pass that cannot read the scope
            # (a torn registry) waits the same TYPED_DEAF, never calls a live skipper gone at once
            gone = typed_moved_gone(row, live_sk, scope, host)
            # ships-default S3 (R16): a scoped ask its scope's skipper holds waits 30 minutes, never typed-send's 15
            held_for = SCOPED_RAISE if scoped else TYPED_DEAF
            if not gone and row.get("verdict") not in ("none", "unreachable") and quiet <= held_for:
                continue
            if scoped and gone and row.get("verdict") not in ("none", "unreachable"):
                gone_from = row.get("manager")   # rotated or gone: the scope's skipper now takes it, below
                # a key of its own: decide() relays once a key, and the relay to the gone skipper took the plain one
                key = key + ["from", str(gone_from)]
        akw = {"key_kind": "question", **_ask_identity(row, ref)}
        if row.get("manager") != skipper and gone_from is None:
            why = ("its move found no road (%s)" % row.get("verdict") if row.get("verdict") in ("none", "unreachable") else
                   "moved to a skipper since gone" if gone else
                   # a scoped run's ask reached its scope's skipper (its own relay, or the tick's): no typed skipper it left
                   "relayed to skipper · %s, unanswered there" % scope if scoped else "moved to skipper · %s, unanswered there too" % scope)
            out.append(_stall("S6", host, st, name, lead + " — %s" % why,
                              ev + ["asked %s, moved to %s, %dm since" % (ref, str(row.get("manager"))[:8], quiet // 60)],
                              now, since, key=key + ["moved"], **akw))
            continue
        if not scoped and (not still or quiet <= TYPED_DEAF):
            continue   # working a turn, not readable here, or not yet: never deaf
        rev = ev + (["asked %s, %s, %dm since" % (ref, "its skipper %s gone" % str(gone_from)[:8] if gone_from else
                                               "no skipper live here", quiet // 60)] if scoped else
                    ["asked %s, unanswered %dm; its typed skipper %s is %s" % (ref, quiet // 60, str(skipper)[:8], reg.get("status"))])
        mode = row.get("mode") or st.get("task_mode")
        if mode == "ask" and scoped:
            continue   # the owner's question already (the poll's ask card): never moved to a skipper
        if mode == "ask":
            # nothing answers an ask-mode question but the owner (skipper-modes S1): raised, never moved to a skipper
            out.append(_stall("S6", host, st, name, "closing line: RELAYED, its typed skipper deaf — mode ask, the owner's",
                              rev, now, since, key=key, **akw))
            continue
        if not live_sk and (not scope or yard_why):
            out.append(_stall("S6", host, st, name, lead + " — %s" % (yard_why or why_none),
                              rev, now, since, key=key, **akw))
            continue
        if not live_sk:
            out.append(_yard_stall(host, st, name, row, rev, now, since, key, lead, (scope, yard, alias), skipper, scoped))
            continue
        # raise_to owner: a move the tick cannot make (no road, bin/ask refusing) is raised to the owner, never to the
        # deaf session (review round 2)
        rec = _stall("S6", host, st, name, lead + " — moved to skipper · %s" % scope,
                     rev, now, since, action="relay", key=key, raise_to="owner",
                     relay={"doc": row.get("doc"), "item": row.get("item"), "task": row.get("task") or st.get("topic"),
                            "as_run": True, "needs": st.get("needs") or None,
                            # noted in this host's moved store too, as the yard road notes it there: a need the belt,
                            # the rotation and the daily hand-over read, so the skipper is not stopped mid-ask
                            "note": {"scope": scope, "ref": ref}}, **akw)
        # the relay's road is the scope skipper's, every field of it (an empty login dropped, never the typed one's kept);
        # the run's plan stays its own (its events), and its mode rides along (DISPATCH_MODE, bin/ask's hint)
        d = rec["dispatch"]
        for k in ("manager", "manager_host", "manager_account", "plan_space", "manager_typed", "manager_scope", "ship_scope"):
            d.pop(k, None)
        d.update({k: v for k, v in (("manager", sk.get("manager")), ("manager_host", sk.get("manager_host")),
                                    ("manager_account", sk.get("manager_account")), ("plan_space", sk.get("space")),
                                    ("manager_scope", scope)) if v})
        if st.get("task_mode"):
            rec["task_mode"] = st.get("task_mode")
        out.append(rec)
    return out


def _launch_line(launch):
    """A refusal cut to one evidence line, its `; to land:` action kept whole."""
    why, sep, act = launch.rpartition("; to land: ")
    why, act = (why, sep + act) if sep else (launch, "")
    return why[:max(40, TEXT_LINE - len(act))] + act[:TEXT_LINE]


def no_commit_built(st):
    """Whether a run's record is wharf-runs' no-commit hold on a branch that holds its own build (no-commit-lands)."""
    return st.get("outcome") == "held" and st.get("hold_code") == "no-commit" and st.get("no_commit_built") is True


def judge_runs(host, view, all_records, live_ids, asked, now, live_count=None, read=None, queued=None, queued_out=None,
               skipped_out=None, max_s3_age_h=None, gh_state=None, top_cache=None):
    """(stalls, unsure) of one host's run records. `all_records` is every record of both Macs, as
    (host, name, st), for the superseded test; `live_ids` every live session id on both; `read` the
    hosts this one has a road to (itself and its peers, read or not; None: no rule) — a skipper on any
    other host cannot be seen from here, so its RELAYED run is never called orphaned (a yard reads no
    laptop; skipper-resilience S8). A peer that did not answer this pass keeps the rule it had. `queued`
    (a QueueRead) says whether dispatch's queue holds a branch: such a run is put in `queued_out` (a
    `queued` line in the pass's notes), never an S1 or S2 stall (dispatch-queue S3). Ended runs whose
    branch already landed, and S3 runs older than `max_s3_age_h` (`s3_max_age_h()`), go to `skipped_out`."""
    stalls, unsure = [], []
    lived = set()   # the runs judged while their process lived (the cards' `lived`, below)
    raw = view.get("raw") or {}
    s3_cap_h = s3_max_age_h() if max_s3_age_h is None else float(max_s3_age_h)
    extra_tops = tuple(repos()) if os.environ.get("STALLS_REPOS") is not None else ()
    hide_unread = helmlib.guard_unread_safe()
    if gh_state is None:
        gh_state = {"calls": 0, "down": False}
    if top_cache is None:
        top_cache = {}
    landed_state: list = []
    landed_memo: dict = {}
    run_tips: dict = {}
    # a stall B3 may act on carries its worktree's lock as facts() read it on its host (`owner`):
    # the tick's lock gate reads it, and a peer's run's lock can only be read there
    for name, f in sorted((view.get("records") or {}).items()):
        st = raw.get(name)
        if not isinstance(st, dict) or launching(st.get("topic")) or st.get("probe") or merge_run(st):
            continue
        reason = str(st.get("end_reason") or "")
        # `ending` too: a headless run writes its own exit code over the requeue's reason (dispatch's requeued_end)
        rq = REQUEUED_END.match(str(st.get("ending") or "")) or REQUEUED_END.match(reason)
        if NOT_STALLS.match(reason) or f.get("branch") is not True:
            continue
        started = _num(st.get("started")) or 0
        repo = repo_name(st.get("repo"))
        later = [(h, n) for h, n, o in all_records if (h, n) != (host, name) and repo_name(o.get("repo")) == repo
                 and not merge_run(o)
                 and (o.get("topic") == st.get("topic") or (st.get("branch") and o.get("branch") == st.get("branch")))
                 and (_num(o.get("started")) or 0) > started]
        if later:
            continue   # run again, or a launch started on it: the newer record is judged instead
        # held means queued for another host: an entry still running on this one is the requeue's op lost (here=)
        if rq and queued is not None and queued(repo, st.get("branch"), here=host):
            # handed back by its host (S10) and held by the queue: the board reads where it went. One the queue no
            # longer holds (its op lost, or dropped) falls through to the rules below, the requeue in its evidence
            if queued_out is not None:
                queued_out.append({"host": host, "repo": repo, "branch": st.get("branch"), "topic": st.get("topic"),
                                   "run": name, "why": "unreadable queue" if queued.last_bad else "requeued from %s%s" % (
                                       rq.group(1), SIGNED_OUT_NOTE if SIGNED_OUT_END.search(rq.string) else "")})
            continue
        s = f.get("status") or {}
        text = s.get("last_message") or ""
        kind = reply_kind(text)
        last = _last_line(text)
        # a usage-limit stop is judged by the start of its text, the line the adapter's terminal_limit and dispatch-rc's
        # limit_turn read: a stop with a second line (a /extra-usage hint) ends on that line, not the limit's
        head = text.strip()
        guarded = helmlib.guarded(repo)
        hide = guarded or hide_unread
        ev = ["record %s" % name]
        if reason:
            ev.append("ended %s: %s" % (_ago(st.get("ended"), now), reason))
        # a limit stop's card shows the limit line its rule judged, never a second line's /extra-usage hint
        shown = head.splitlines()[0][:TEXT_LINE] if s.get("api_error") and LIMIT_RE.match(head) else last
        if shown and not guarded:
            ev.append("last reply: %s" % shown)
        since = s.get("last_at") or s.get("last_message_at") or started
        ended, alive = bool(st.get("ended")), bool(f.get("alive"))
        skipper = st.get("manager")
        ptip = f.get("branch_tip") or f.get("tip")
        btip = ptip[0] if isinstance(ptip, (list, tuple)) and ptip else ptip
        run_tips[name] = (btip if isinstance(btip, str) and re.fullmatch(r"[0-9a-f]{40}", btip)
                          else st.get("tip") if isinstance(st.get("tip"), str) and re.fullmatch(r"[0-9a-f]{40}", st["tip"])
                          else None)

        def branch_landed(cheap: bool = False) -> str:
            return helmlib.stall_branch_landed(
                landed_memo, landed_state, _load_bin, st.get("repo"), repo, st.get("branch"), host,
                peer_tip=ptip, extra_tops=extra_tops, gh_state=gh_state, top_cache=top_cache, cheap=cheap)

        def emit(dest: list, item: dict) -> None:
            lwhy = branch_landed() if (ended or not alive) else ""
            if lwhy:
                if skipped_out is not None:
                    skipped_out.append(helmlib.stall_skip_item(
                        item.get("class"), host, st, name, repo, hide,
                        "branch landed" if hide else "branch landed: %s" % lwhy, "branch landed: %s" % lwhy, landed=True))
                return
            dest.append(item)

        if st.get("mode") == "vendor":
            # The launcher stays alive during checks/reviews and between CLI
            # turns. No registry row is expected for its private conversation.
            if alive and not ended:
                continue
            if not ended and f.get("watcher"):
                continue
            if st.get("outcome") == "fallback":
                continue
            launch = str(st.get("launch") or "")
            if st.get("outcome") == "clean":
                if launch.startswith("queued") or st.get("next_scheduled"):
                    continue
                if not launch and f.get("watcher") and now - (_num(st.get("ended")) or now) < HANDOVER_GRACE:
                    # run-vendor wrote `ended` and exited; dispatch's shell, the record's watcher, is running
                    # `run-vendor --handover` now, which writes `launch`. A dead watcher with no launch still raises,
                    # and so does a live one past the grace: a hand-over that hangs is a stall, not a wait.
                    continue
                detail = ["guarded — open it"] if guarded else (
                    ["dispatch: %s" % _launch_line(launch)] if launch else ["dispatch: no launch recorded"])
                if launch.startswith(NO_HANDOVER) or not _handed_reply(text, kind):
                    rule = "done, no hand-over: it waits for /finish"
                else:
                    rule = "closing line: hand-over, its launch never started"
                emit(stalls, _stall("S6", host, st, name, rule, detail + ev, now,
                                    _num(st.get("ended")) or since, action="raise", harness=st.get("agent")))
                continue
            if no_commit_built(st) and (launch.startswith("queued") or not launch and f.get("watcher")
                                        and now - (_num(st.get("ended")) or now) < HANDOVER_GRACE):
                # wharf-runs' no-commit-lands: a no-commit hold on a branch that holds its own build goes to its landing,
                # which is queued, or being judged by the live watcher. A declined one (its launch says so) still raises
                continue
            # retry_claude: a record from before pipeline S2, whose Claude retry may still be queued
            retry = st.get("retry_claude") or st.get("retry_vendor")
            # a usage limit (account-drain S5) or requeued CI pending wait (vendor-pending-retry) is queued, not an S1
            limit = st.get("outcome") == "limit"
            pending = st.get("outcome") == "pending" and not any(
                w in str(st.get("vendor_next") or "") for w in ("parked for a person", "CI pending waits spent"))
            # a hold or failed end whose one Claude remedy run is queued, and the remedy run that did its work, its step
            # back on its arm (dispatch-queue's remedy_op, whose words these are, inside the outbox's own where the queue
            # home did not answer): queued ends, till the entry parks. An end the sweep settled, its dispatch gone or its
            # end word met by an unread store, has no words of the queue's in its record, or the outcome's default ones:
            # the entry's own history names the run. An end parked at once took no remedy, nor can one of another code
            # (an ask, a scope word) or a remedy's own hold, so each asks no queue read and cards through an outage
            words = str(st.get("vendor_next") or "")
            remedy = st.get("outcome") == "remedied" or "a Claude remedy run of this " in words
            if (not remedy and st.get("outcome") in ("held", "failed") and not words.startswith("parked ")
                    and st.get("hold_code") in (None, "", "merge", "sandbox") and not st.get("remedy")
                    and hasattr(queued, "remedied")):
                remedy = queued.remedied(st.get("session"), repo, st.get("branch"))
                if remedy == "unread" and words.startswith("queue home did not answer"):
                    remedy = False   # the outbox holds this end already settled, and its words name no remedy: it cards
            if ((st.get("exit") == 4 or retry or limit or pending or remedy) and queued is not None
                    and queued(repo, st.get("branch"))
                    and not ((pending or remedy) and getattr(queued, "last_parked", False))):
                if queued_out is not None:
                    # remedy before retry: a failed end keeps its retry flag whichever run the queue put on it
                    why_q = ("unreadable queue" if getattr(queued, "last_bad", False) else (
                             "remedy: queued again" if remedy else "retry queued" if retry
                             else "limit: queued again" if limit else "pending: queued again" if pending
                             else "in dispatch's queue"))
                    queued_out.append(dict({"host": host, "repo": repo, "branch": st.get("branch"),
                                            "topic": st.get("topic"), "run": name, "why": why_q},
                                           # an unread queue alone proves none: its end keeps its digest row
                                           **({"remedy": True} if remedy is True else {})))
                continue
            if (st.get("outcome") in ("held", "failed") and st.get("hold_code") in ("merge", "sandbox")
                    and not st.get("remedy") and not words and f.get("watcher")
                    and now - (_num(st.get("ended")) or now) < HANDOVER_GRACE):
                # run-vendor wrote its end and dispatch's shell, the record's watcher, is telling the queue, which puts
                # the remedy or parks the entry: no card until that word is in, the shell is gone or the grace is over
                continue
            if st.get("outcome") == "held" and isinstance(st.get("relay"), dict) and st["relay"].get("relayed") is True:
                # a typed `blocked` result whose D-item run-vendor relayed to a skipper (pipeline S2): an ask the skipper
                # holds, never a stall. Unrelayed, or blocked with no item, it is the S1 card below; so are `red` and
                # `no result`, the machine end's own stalls
                continue
            if diverging_ask(st.get("wt")) and ((repo, st.get("branch")) in asked
                                                 or (st.get("redesign") or {}).get("relayed") is True):
                # run-vendor's Redesign? road ends the build held on a question a skipper took, or one the poll holds: an
                # ask, never a stall (S2's review). `ask relay` exits 0 with no skipper too, so its exit is no proof
                # (round 4: no card anywhere)
                continue
            emit(stalls, _stall("S1", host, st, name, "vendor build %s" % (st.get("outcome") or "gone without an end"),
                                ev, now, _num(st.get("ended")) or since, action="raise", harness=st.get("agent")))
            continue

        if st.get("mode") == "agy" or st.get("harness") == "agy":
            # dispatch's agy road (`dispatch --harness agy`, agy-road): no Claude transcript to read, and a retry
            # here would start a Claude build on the branch (dispatch_cmd carries no --harness), in the worktree
            # where agy's edits wait for the owner. Ended, or gone with no end (agy and its watcher both dead: a reboot,
            # a killed job; nothing else writes its end): an S1 card, raised, never retried; live: nothing
            if not alive and (ended or not f.get("watcher")):
                ev.append("its edits, if any, wait uncommitted in %s" % (st.get("wt") or "its worktree"))
                rule = "agy build ended (%s)" % (reason or "no end reason") if ended else "agy build gone without an end"
                emit(stalls, _stall("S1", host, st, name, rule, ev, now, _num(st.get("ended")) or since, action="raise",
                                    harness="agy"))
            continue

        if reason.startswith("max lifetime"):
            said = kind or ("handed" if _handed_reply(text, kind) else None)
            closed = bool(said) or (repo, st.get("branch")) in asked
            s3_at = _epoch(st.get("ended")) or _epoch(since)
            aged = bool(not closed and s3_at and now - s3_at > s3_cap_h * 3600)
            lwhy = branch_landed(cheap=aged)   # an aged record reads only the kept proofs: no git roads, no GitHub
            if aged and not lwhy:
                if skipped_out is not None:
                    age_s = "S3 max lifetime ended %s ago, older than %gh" % (_ago(s3_at, now), s3_cap_h)
                    skipped_out.append(helmlib.stall_skip_item(
                        "S3", host, st, name, repo, hide, "S3 max lifetime older than %gh" % s3_cap_h, age_s,
                        since=s3_at))
                continue
            if lwhy:
                if skipped_out is not None:
                    skipped_out.append(helmlib.stall_skip_item(
                        "S3", host, st, name, repo, hide,
                        "branch landed" if hide else "branch landed: %s" % lwhy, "branch landed: %s" % lwhy, landed=True))
                continue
            # what the cap cut (dispatch-rc's cut_at_cap): a check whose verdict nobody read, a login out of room
            cut = st.get("cut") if isinstance(st.get("cut"), dict) else {}
            for c in cut.get("checks") or []:
                if isinstance(c, dict):
                    ev.append("cut its check pid %s%s" % (c.get("pid"), ", out %s" % c["out"] if c.get("out") else ""))
            for c in cut.get("checks_done") or []:
                if isinstance(c, dict):
                    ev.append("cut before reading its check pid %s%s" % (c.get("pid"), ", out %s" % c["out"] if c.get("out") else ""))
            if cut.get("limit"):
                ev.append("cut at a usage limit: %s" % cut["limit"])
            # the cap fires whatever the session's status, inside a closing line's idle minute (autofinish-run's
            # cut_reason): a run that ended done, handed over, waiting or asking is raised as before S13, never
            # retried from its brief — the closing-line rules below never see an S3
            if closed:
                ev.append("raised, never retried: %s" % (
                    "its last reply ended on a closing line (%s)" % said if said else "its D-items are open asks"))
            stalls.append(_stall("S3", host, st, name, "max lifetime", ev, now, since, owner=f.get("owner"),
                                 **({"action": "raise"} if closed else {}),
                                 **({"limit": True} if cut.get("limit") else {})))
            continue
        if not ended and alive:
            lived.add(name)
            state = s.get("state")
            lim_live = bool(not hide and state in ("idle", "input-required") and s.get("terminal_limit")
                            and s.get("api_error") and LIMIT_RE.match(head))
            recoverable = bool(lim_live and LOGIN_LIMIT_RE.match(head))
            if lim_live and (f.get("watcher") or not recoverable):
                # Recognition is not an end: dispatch owns the live process and its requeue, but only while its
                # watcher lives (dispatch-rc's orphan reaper ends an idle session alone, never a waiting one). With
                # the watcher gone a login-window stop falls through to the rules below ("live: waiting" for a
                # waiting one), and decide() raises a wait dispatch never ended (LIVE_LIMIT_WAIT). The adapter proves
                # a current main-chain stop, unlike last_message alone. A per-model or bare limit is the owner's
                # either way, live or ended (the ended rule below gives it the same card).
                if scoped_run(st):
                    # a scoped run's open ask still reaches its scope's yard while the process waits (R13, R16)
                    stalls.extend(scoped_asks(host, st, name, s, ev, now, since, kind, live=True) or [])
                if recoverable:
                    # action `wait`: the board shows it the machine's (Blocked) until live_limit raises it, the owner's
                    # after (column); bounded from the stop row's own time (stop_at), never the card's `since`
                    stalls.append(_stall("S1", host, st, name, "live: usage limit, awaiting dispatch end", ev, now, since,
                                         owner=f.get("owner"), limit=True, live=True, action="wait",
                                         stop_at=s.get("terminal_limit_at")))
                else:
                    # the ended rule's own text: one stop, one raise (the tick's `new` compares the why); `live` is the title's
                    stalls.append(_stall("S6", host, st, name, OUTSIDE_RECOVERY, ev, now, since,
                                         owner=f.get("owner"), limit=True, live=True))
                continue
            if state == "input-required":
                att = s.get("attention") or {}
                stalls.append(_stall("S6", host, st, name, "live: waiting", ev + ["waits: %s" % (att.get("message") or att.get("kind") or "input")], now, since))
                continue
            pt = s.get("pending_tool") if not guarded and isinstance(s.get("pending_tool"), dict) else None
            pt_at = _num((pt or {}).get("at"))
            if pt and pt_at and now - pt_at > TOOL_USE_STALL:
                tname = str(pt.get("tool") or "?")
                tcall = str(pt.get("call") or "")
                sub = pt.get("subagent")
                where = ", %s" % sub if sub else ""
                what = "%s: %s" % (tname, tcall[:TEXT_LINE]) if tcall else tname
                stalls.append(_stall("S6", host, st, name, "live: tool_use %s" % what[:TEXT_LINE],
                                     ["unanswered tool_use (%s%s): %s" % (_ago(pt_at, now), where, what)] + ev,
                                     now, pt_at, tool=tname, call=tcall or None,
                                     **({"subagent": sub} if sub else {})))
                continue
            idle_for = now - (s.get("updated_at") or now) if state == "idle" else 0
            if state == "idle" and idle_for < IDLE_DECIDES and kind in ("waiting on skipper", "waiting on manager") \
                    and skipper and skipper in live_ids:
                # typed-send's deaf rule counts its own 15 minutes, never the warm hour a live run idles through
                # before A4 lets it go (review round 3)
                stalls.extend(typed_deaf(host, st, name, s, ev, now, since))
            if state != "idle" or idle_for < IDLE_DECIDES:
                if scoped_run(st):
                    # ships-default S3 (R13): a scope-marked run's open ask reaches its scope's yard at once, while the
                    # run builds the rest, never only at its end or past the warm hour (R16's clock starts here)
                    stalls.extend(scoped_asks(host, st, name, s, ev, now, since, kind, live=True) or [])
                continue   # A4: working, or idle inside the warm hour
        if not ended and not alive and f.get("watcher"):
            continue   # its watcher is ending it now: not gone until `ended` is written
        lim_end = LIMIT_END in reason or bool(s.get("api_error") and LIMIT_RE.match(head))
        gone = (not ended and not alive) or GONE_ENDS.match(reason) or re.match(r"^exit [1-9]", reason) \
            or ((s.get("api_error") or lim_end) and not alive)
        launch = str(st.get("launch") or "")
        if (ended or not alive) and launch.startswith("started") and kind != "handed to its launch":
            continue   # its landing started (a queued finish included): a launch that stops is S4/S5's card
        done_kind = kind == "done" or (kind or "").startswith("done")
        if (ended or not alive) and launch.startswith(NO_HANDOVER):
            # a default or ask run with no hand-over (dispatch's no_handover): a done build waits for the owner's
            # /finish, one card; any other ending is judged by the rules below, as before the note existed. A run told
            # to end on the hand-over line (dispatch's fleet hand-over, a prepared build then parked) is done too,
            # and so is one that ended on its `Stamp owed:` line: the note on a handed run means the judge passed its reply
            if done_kind or _handed_reply(text, kind) or (st.get("handed") and kind == "waiting on its own work"):
                detail = ["guarded — open it"] if guarded else ["dispatch: %s" % _launch_line(launch)]
                emit(stalls, _stall("S6", host, st, name, "done, no hand-over: it waits for /finish", detail + ev, now, since))
                continue
        elif (ended or not alive) and launch.startswith("no launch") and kind in (
                WAITING_ON_OWNER, "waiting on skipper", "waiting on manager") and not launch.startswith(ASK_REFUSALS) \
                and not LAUNCH_OWN_RULES.match(launch):
            # the judge passed its landing-only ask and a later gate refused the launch (a review cap, origin, the
            # week): the refusal is the card, never the obsolete landing ask the asks rule would leave alone
            detail = ["guarded — open it"] if guarded else ["dispatch: %s" % _launch_line(launch)]
            emit(stalls, _stall("S6", host, st, name, "closing line: WAITING, its launch refused", detail + ev, now, since))
            continue
        elif (ended or not alive) and launch.startswith("no launch") and kind in (
                WAITING_ON_OWNER, "waiting on skipper", "waiting on manager"):
            # an ask's own rules judge it (asks N, the live skipper, the cap); its card carries the refusal
            if not guarded:
                ev = ["dispatch: %s" % _launch_line(launch)] + ev
        elif (ended or not alive) and launch.startswith("no launch") and not LAUNCH_OWN_RULES.match(launch):
            # Dispatch records every refusal with its next action. One card regardless of the
            # closing line, before done filtering can hide it; never retry the build. A refusal the
            # later rules already judge (a queued next step, a crash, an ask or a relay) is theirs.
            if launch.startswith(("no launch — open for", "no launch — its last reply contains a ⚠")) \
                    and (repo, st.get("branch")) in asked:
                continue   # its D-items are open asks already (asks N), not a second card
            detail = ["guarded — open it"] if guarded else ["dispatch: %s" % _launch_line(launch)]
            emit(stalls, _stall("S6", host, st, name, "closing line: hand-over, its launch never started",
                                detail + ev, now, since))
            continue
        if ended and SIGNED_OUT_STOP in reason:
            # read from the record alone, so a guarded repo gets the same card (K6)
            named = st.get("login") or st.get("config_dir")
            who = named or "its login"   # the title words a missing name itself ("its login was signed out")
            emit(stalls, _stall("S5", host, st, name, "login", ev + [
                "%s was signed out on %s, and the run was not put back: %s" % (who, host, reason[:TEXT_LINE])], now, since,
                owner=f.get("owner"), login=named,
                suggested="sign %s in on %s (claude auth login in its config dir), then dispatch the step again" % (who, host)))
            continue
        if guarded:
            if gone:   # its text is never read (K6): the record alone says gone
                emit(stalls, _stall("S1", host, st, name, "gone, guarded — not read", ev + ["guarded — open it"], now, since,
                                    owner=f.get("owner")))
            continue
        if kind == "done" or (kind or "").startswith("done"):
            continue
        if kind == WAITING_ON_LANDER:
            continue   # the landing record's S4/S5 owns this stop; never retry the build as S1's pending work
        if (repo, st.get("branch")) in asked and diverging_ask(st.get("wt")):
            # rabbit-holes S2: a loop ended diverging asked the owner Redesign? (the poll's ask card, labelled
            # redesign?), with no pick a skipper may take; an ask, never a stall, whatever its closing line. Only where
            # the ask exists: a run that died between its diverging end and its relay is a stall (S2's review)
            continue
        # the queue-first rule on the exact pending line, judged by the branch it names: the run's own, or the
        # one it queued (a run of X that queued Y waits on Y, which the queue holds; read for X, it was S1's
        # retry of finished work) — S3's third landing review, item 6
        pend = pending_branch(text) if kind in (WAITING_ON_OWNER, "waiting on its own work") else None
        if pend and queued is not None and queued(repo, pend):
            if queued_out is not None:
                queued_out.append({"host": host, "repo": repo, "branch": pend, "topic": st.get("topic"),
                                   "run": name, "why": "unreadable queue" if queued.last_bad else "in dispatch's queue"})
            continue
        if kind in (WAITING_ON_OWNER, "waiting on skipper", "waiting on manager") and not (
                kind == WAITING_ON_OWNER and (CAP_RE.search(last) or DEEP_RE.search(last))):
            # ships-default S3: a run with no skipper that named its scope — its open asks go to that scope's skipper on
            # the yard at once (scoped_asks), never "its skipper gone" nor left on the poll's card alone. A run that
            # ended on the cap's words or deep()'s keeps their cards (the S2 start of its next step, the round-2 review)
            sc = scoped_asks(host, st, name, s, ev, now, since, kind)
            if sc is not None:
                for item in sc:
                    emit(stalls, item)   # a landed branch's open row moves nothing (every other card's check)
                continue
        if kind == WAITING_ON_OWNER:
            if CAP_RE.search(last):
                busy = (["runs busy now: %s" % live_count(st)]
                        if live_count and not ((ended or not alive) and branch_landed()) else [])
                emit(stalls, _stall("S2", host, st, name, "closing line: the run cap", ev + busy, now, since, owner=f.get("owner")))
            elif (repo, st.get("branch")) in asked:
                continue   # its D-items are open asks already (asks N), not a second card
            else:
                emit(stalls, _stall("S6", host, st, name, "closing line: deep()" if DEEP_RE.search(last) else "closing line: WAITING", ev, now, since))
            continue
        # session_status.RELAYED, and its word from a peer whose checkout predates rename S5
        if kind in ("waiting on skipper", "waiting on manager"):
            if skipper and skipper in live_ids:
                stalls.extend(typed_deaf(host, st, name, s, ev, now, since))
                continue   # A4: RELAYED, and its skipper is live
            if (str(st.get("manager_typed") or "") in ("1", "True", "true") and host != helmlib.host()
                    and st.get("manager_host") != helmlib.host()):
                # a peer's typed run: its asks, ask.json and typed session are read on its own host, whose tick judges it
                # (typed_deaf's rule); never carded from here by a worktree this disk does not hold (round 3's review).
                # On the typed skipper's own host its end is read here, so the gone card goes through below: the run's
                # host may have no road back to this one (the landing review's pick A, Taken unattended)
                continue
            if scoped_run(st):
                # ships-default S3: a run with no skipper that named its scope — it never had a skipper to lose. Its
                # open asks are judged on its own host (scoped_asks, above); with none open there (answered, or a
                # mode-ask question the poll cards), and from a peer's view, nothing is carded "its skipper gone"
                continue
            if typed_all_moved(st, host):
                # typed-send: every open ask of the run moved to the scope's skipper before its typed session ended —
                # judged there (typed_deaf's moved rows), never carded "its skipper gone" (round 2's review)
                stalls.extend(typed_deaf(host, st, name, s, ev, now, since))
                continue
            far = st.get("manager_host")
            if skipper and read is not None and far and far not in read:
                continue   # its skipper runs on a host with no road from here (a yard to the laptop): unknown, never "gone" (S8)
            emit(stalls, _stall("S6", host, st, name, "closing line: RELAYED, its skipper gone", ev, now, since))
            continue
        # session_status.HANDED: a yolo or dnd run handed its landing to dispatch's launch, and no launch
        # record superseded it (`later`, above) — dispatch declined, and says why in the record's `launch`.
        # Raised, never retried: a re-dispatched build ends on the same line and meets the same gate
        # (yolo-launch review D1-B, 2026-10-25; before it this read as S1's "nothing woke it").
        if kind == "handed to its launch":
            why = str(st.get("launch") or "")
            if (ended or not alive) and not why.startswith("started"):   # a launch that stopped is S4/S5's card
                emit(stalls, _stall("S6", host, st, name, "closing line: hand-over, its launch never started",
                                    ev + ["dispatch: %s" % (why[:TEXT_LINE] if why else "no launch recorded")], now, since))
            continue
        if kind == "waiting on its own work":   # session_status.PENDING: ended, or idle past A4, and nothing woke it
            if ended or not alive:   # S1 retries: never under a live process
                emit(stalls, _stall("S1", host, st, name, "closing line: WAITING FOR SOMETHING, nothing woke it", ev, now, since,
                                    owner=f.get("owner")))
            else:
                emit(stalls, _stall("S6", host, st, name, "closing line: WAITING FOR SOMETHING, idle past the warm hour", ev, now, since))
            continue
        if gone:
            api_or_lim = bool(s.get("api_error") or lim_end)
            why = "api error, its process gone" if api_or_lim else "gone without an end" if not ended \
                else "gone, no closing line"
            if not s.get("transcript"):
                ev.append("no transcript on %s" % host)
            # dispatch writes LIMIT_END only for the login windows its own LIMIT_RE (LOGIN_LIMIT_RE here) names. The
            # text alone outlives a later prompt: the adapter's terminal_limit says the stop was still current (absent
            # from an older peer's adapter, read as before), so a superseded stop is a plain api-error retry
            cur = api_or_lim and s.get("terminal_limit") is not False
            lim = bool(LIMIT_END in reason or (cur and LOGIN_LIMIT_RE.match(head)))
            if lim and queued is not None and queued(repo, st.get("branch")):
                # a usage limit's end that the queue holds again (dispatch's failed settle, cls arm: a claim picks a
                # login with room) is a wait, as the vendor road's limit is above: never an S1 (handover-gaps, 2026-12-15)
                if queued_out is not None:
                    queued_out.append({"host": host, "repo": repo, "branch": st.get("branch"), "topic": st.get("topic"),
                                       "run": name, "why": "unreadable queue" if getattr(queued, "last_bad", False)
                                       else "limit: queued again"})
                continue
            if not lim and cur and LIMIT_RE.match(head):
                # a per-model or bare limit: `account pick` judges no such window, so a retry with --account auto
                # meets the same limit. The owner's, as it was while its process lived (one verdict, live or ended)
                emit(stalls, _stall("S6", host, st, name, OUTSIDE_RECOVERY, ev, now, since, owner=f.get("owner"),
                                    limit=True))
                continue
            emit(stalls, _stall("S1", host, st, name, why, ev, now, since, owner=f.get("owner"),
                                **({"limit": True} if lim else {})))
            continue
        # ended idle (or exit 0) with no closing line, no WAITING, no error: the rules cannot tell
        emit(unsure, _stall(None, host, st, name, "no closing line" if s.get("transcript") or s.get("record") else "no transcript on %s" % host,
                            ev, now, since, action="classify", reply=text[-REPLY_CHARS:] or None,
                            end_reason=reason or None, owner=f.get("owner")))
    peer_home = view.get("home") if isinstance(view.get("home"), str) and view.get("home") else None
    for c in stalls + unsure:
        # judged while its process lived: its tick lines (`live`) share the run's ident with the card its end may bring,
        # and never stand for that card's first sight (stalls_tick's backoff waits BACKOFF[0] from the end)
        if c.get("run") in lived:
            c["lived"] = True
        if run_tips.get(c.get("run")):
            c["tip"] = run_tips[c["run"]]
        if peer_home:
            c["peer_home"] = peer_home
    return stalls, unsure


# ---------------------------------------------------------------------------- run ends (overhead S3)

DIGEST_HORIZON = 24 * 3600   # digestlib's: an end older than this is never digested
NO_DIGEST = re.compile(r"^(?:never started)")


def run_ends(views, stalls, unsure, asked, queued_runs, now, all_records=None, skipped_runs=None):
    """The ended runs a skipper or a ship follows, one light row each, for the tick's run-end digest (digestlib):
    every build record (a launch is autofinish's, a probe nobody's) with `ended` inside DIGEST_HORIZON, a skipper
    (`manager`) or a ship (`plan`), and an end that is a run's (never `never started`, never a requeue: its step
    waits in the queue), never one a later record supersedes (judge_runs' `later`: the step run again — but never its
    own landing's `finish-*` record, which follows every clean hand-over), and never a done or handed end whose `launch` dispatch has not written yet, inside
    HANDOVER_GRACE, nor any end whose launch reads dispatch's "no launch yet", whatever its closing line (the hand-over's verdict, which the judge reads from it, is not in yet). Each row carries the closing line's kind (never read in a guarded repo), dispatch's own end
    and launch words, the review loop facts() read on the run's host, whether the poll holds its D-items (`asked`),
    whether the queue holds what it queued (`queued`), and this pass's stall or unsure verdict on it (`stall`)."""
    by_run = {(s.get("host"), s.get("run")): s for s in list(stalls) + list(unsure) if s.get("run")}
    skipped_by = {(x.get("host"), x.get("run")): x for x in skipped_runs or () if isinstance(x, dict) and x.get("run")}
    held = {(q.get("host"), q.get("run")) for q in queued_runs or []}
    # an end the queue goes on with by itself, a CI wait or a Claude remedy: nothing is owed on it till its entry parks
    remedied = {(q.get("host"), q.get("run")) for q in queued_runs or [] if q.get("remedy")}
    if all_records is None:
        all_records = [(h, n, st) for h, v in views.items() for n, st in (v.get("raw") or {}).items() if isinstance(st, dict)]
    out = []
    for h, v in views.items():
        raw = v.get("raw") or {}
        for name, f in sorted((v.get("records") or {}).items()):
            st = raw.get(name)
            if not isinstance(st, dict) or launching(st.get("topic")) or st.get("probe") or merge_run(st):
                continue
            ended, reason = _num(st.get("ended")), str(st.get("end_reason") or "")
            if not ended or now - ended > DIGEST_HORIZON or not (st.get("manager") or st.get("plan")):
                continue
            if ((st.get("mode") == "vendor" and st.get("outcome") == "pending" and (h, name) in held)
                    or (h, name) in remedied
                    or NO_DIGEST.match(reason) or REQUEUED_END.match(reason)
                    or REQUEUED_END.match(str(st.get("ending") or ""))):
                continue
            repo = repo_name(st.get("repo"))
            started = _num(st.get("started")) or 0
            if any((hh, nn) != (h, name) and not launching(o.get("topic")) and not merge_run(o)
                   and repo_name(o.get("repo")) == repo and (_num(o.get("started")) or 0) > started
                   and (o.get("topic") == st.get("topic") or (st.get("branch") and o.get("branch") == st.get("branch")))
                   for hh, nn, o in all_records):
                continue   # judge_runs' `later`, less a landing: the step run again (a retry, an answer's fresh run)
            guarded = helmlib.guarded(repo)
            text = "" if guarded else ((f.get("status") or {}).get("last_message") or "")
            kind = reply_kind(text)
            launch = str(st.get("launch") or "")
            if now - ended < HANDOVER_GRACE and (launch.startswith("no launch yet") or not launch and (
                    guarded or kind is None or kind == "handed to its launch" or kind.startswith("done"))):
                continue   # dispatch writes `launch` after `ended` (its hand-over, a refusal): the judge's verdict waits for it, so does the digest
            s, sk = by_run.get((h, name)), skipped_by.get((h, name))
            out.append({"host": h, "run": name, "repo": repo, "repo_path": st.get("repo"), "topic": st.get("topic"),
                        "branch": st.get("branch"), "session": st.get("session"), "manager": st.get("manager"),
                        "manager_host": st.get("manager_host"), "manager_account": st.get("manager_account"),
                        "plan": st.get("plan"), "plan_space": st.get("plan_space"), "ended": ended,
                        "end_reason": reason[:TEXT_LINE], "launch": str(st.get("launch") or "")[:TEXT_LINE],
                        "kind": kind, "guarded": guarded, "review": f.get("review"), "tip": f.get("tip"),
                        "asked": (repo, st.get("branch")) in asked, "queued": (h, name) in held,
                        "landed": bool(sk and (sk.get("landed") or str(sk.get("detail") or sk.get("why") or "").startswith("branch landed"))),
                        "skipped": bool(sk), "landing": no_commit_built(st) and launch.startswith("queued"),
                        "stall": {k: s.get(k) for k in ("class", "rule", "action", "raise_to")} if s else None})
    return out


# ---------------------------------------------------------------------------- launches (S4, S5)

def repos():
    if os.environ.get("STALLS_REPOS") is not None:
        return [Path(p) for p in os.environ["STALLS_REPOS"].split(":") if p]
    try:
        return helmlib._common().cloned_repos()
    except Exception:
        return []


def _git(repo, *args):
    try:
        r = subprocess.run(["git", "-C", str(repo)] + list(args),
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


INFO_NOTE = "launches (info): "   # judge_launches' notes that say what was read, never what was not


def _owned(host):
    """The names this host's own records may carry (stalls_tick's _owned_hosts: a vendor seat's suffix)."""
    h = str(host or "").lower()
    return {h, *(h + s for s in helmlib._common().BUILDER_SUFFIXES)} if h else set()


def repo_yards(repo):
    """The lower-cased yards of every scope that holds REPO (pr stuck's stuck_owner reading: one registry snapshot,
    every scope walked, an umbrella never hiding the repo's own), or None when the registry does not read. A yard the
    one yard rule refuses is none: it runs no tick, so a stop left to it would be nobody's."""
    try:
        c = helmlib._common()
        reg, torn = c.read_registry()
    except Exception:   # noqa: BLE001 — what cannot be read decides nothing
        return None
    if torn:
        return None
    out = set()
    for name, sc in ((reg or {}).get("scopes") or {}).items():
        if not isinstance(sc, dict):
            continue
        try:
            match, _ = c.scope_of_repo(str(repo), reg={"scopes": {name: sc}})
        except Exception:   # noqa: BLE001
            return None
        y = sc.get("yard")
        if match and isinstance(y, str) and y.strip() and c.yard_drives(name, y, reg, me=helmlib.host()):
            out.add(y.strip().lower())
    return out


def worktrees(repo):
    """{branch: worktree path} from `git worktree list --porcelain`."""
    out, path = {}, None
    for line in (_git(repo, "worktree", "list", "--porcelain") or "").splitlines():
        if line.startswith("worktree "):
            path = line[9:]
        elif line.startswith("branch refs/heads/") and path:
            out[line[18:]] = path
    return out


def diverging_ask(wt):
    """The worktree's build-review record (the build's, else the landing's) that ended `diverging` and is not answered
    yet, or None: its Redesign? item is the owner's open ask (rabbit-holes S2), which stalls never card a second time."""
    for name in ("build-review.json", "build-review-finish.json"):
        d = _run_record(wt, name) if wt else None
        if d and d.get("ended") and d.get("outcome") == "diverging" and d.get("answered_at") != d.get("ended"):
            return d
    return None


def _stop_waits(repo, branch, rec):
    """True when this Mac's lander store records a wait for the branch's stop REC (lander_tick.stop_wait); False when
    it does not, or does not read: the stop is judged as before."""
    try:
        import lander_tick
        return bool(lander_tick.stop_wait(str(repo), branch, rec))
    except Exception:   # noqa: BLE001  # cq: broad-except a judge never fails on the lander's store
        return False


def _git_dir(wt):
    """WT's own git dir, read from its `.git` (a worktree's is a file naming it): a pass asks once a worktree, hundreds
    of them, and a git process each was a fifth of it. Anything else, a folder below the top included, is git's to say."""
    dot = Path(wt) / ".git"
    try:
        if dot.is_dir():
            return str(dot)
        word, _, where = dot.read_text().strip().partition(": ")
        if word == "gitdir" and os.path.isabs(where):
            return where
    except (OSError, ValueError):
        pass
    return (_git(wt, "rev-parse", "--absolute-git-dir") or "").strip() or None


_HARNESS = {"codex": "codex", "antigravity": "agy"}
_LANDING_WHY = re.compile(r"^vendor landing review round owed:\s*(codex|antigravity)$")


def _round_harness(repo, branch, loop=None):
    """dispatch's --harness word (codex, agy) when the branch's newest committed brief on refs/heads/<branch> is a
    vendor landing review round (handover.landing_review: its last `## Fix round` holds `Review: landing <cli> <tip>`),
    matching autofinish-run's round_harness; when no brief is on the branch, falls back to the finish loop's own
    recorded reviewer wording."""
    topic = re.sub(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}-", "", branch.rsplit("/", 1)[-1])
    pat = re.compile(r"^docs/handoff/[0-9]{4}-[0-9]{2}-[0-9]{2}-%s\.md$" % re.escape(topic))
    listed = _git(repo, "ls-tree", "-r", "--name-only", "refs/heads/" + branch, "--", "docs/handoff") or ""
    names = sorted(n for n in listed.splitlines() if pat.match(n))
    if names:
        text = _git(repo, "show", "refs/heads/%s:%s" % (branch, names[-1]))
        p = helmlib.peer("handover.py")
        if text and p:
            try:
                handover = helmlib._common().load_source("handover", str(p))
                got = handover.landing_review(text)
            except (OSError, ImportError, ValueError, RuntimeError):
                return None
            return _HARNESS.get(got[0]) if got else None
        return None
    m = _LANDING_WHY.match(str((loop or {}).get("why") or "").strip())
    return _HARNESS.get(m.group(1)) if m else None


def _run_record(wt, name="autofinish.json"):
    """The worktree's autofinish.json (autofinish-run's record of its last run), or another record beside it, or None."""
    gd = _git_dir(wt)
    if not gd:
        return None
    try:
        d = json.loads((Path(gd) / "claude" / name).read_text())
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


GIT_BUSY = ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD")   # autofinish-run's


def _git_busy(wt):
    """The git operation left mid-way in worktree WT (a marker autofinish-run's GIT_BUSY names), or None."""
    gd = (_git(wt, "rev-parse", "--absolute-git-dir") or "").strip()
    return next((m for m in GIT_BUSY if gd and (Path(gd) / m).exists()), None)


# how long a cut whose check may still run is held off the board: dispatch-rc's own check grace and its read time
# (DISPATCH_CHECK_GRACE_H, DISPATCH_CHECK_READ_S), so a check that outlived the cap gets as long again; past it, the
# owner's card (a hung check), or for a cut another host ran, whose check this host cannot see, S4 as any cut
CUT_HOLD_S = float(os.environ.get("DISPATCH_CHECK_GRACE_H", "2")) * 3600 + float(os.environ.get("DISPATCH_CHECK_READ_S", "900"))


def is_check_of(pid, wt):
    """True when PID is still wharf-runs' `check` on worktree WT, as dispatch-rc's checks_on reads one (argv names
    `/bin/check` and the worktree): a bare live pid may be any process the system gave that number since. None when
    ps did not answer (refused, stalled): a check may still run, so the reader holds (finish-turn-end's landing review)."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    try:
        r = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0 and not r.stdout.strip() and r.stderr.strip():
        return None   # ps said something other than "no such process" (which is exit 1, silent)
    args = r.stdout.split()
    want = os.path.realpath(str(wt))
    return (any(a.endswith("/bin/check") for a in args[:2])
            and any(os.path.realpath(a) == want for a in args if a.startswith("/")))


def _cut_check_alive(session, wt):
    """The pid of a check dispatch-rc's lifetime cap cut (its run record's `cut.checks`, `*.<sid8>.json`) that still
    runs on WT, or None: the cap ends claude only, and a nohup'd check outlived one cut by 2.5 h (finish-turn-end).
    autofinish-run's cut_checks_alive is the waiter's twin: both hold a relaunch until the check ends."""
    if not session:
        return None
    for f in glob.glob(str(runs_dir() / ("*.%s.json" % str(session)[:8]))):
        try:
            st = json.loads(Path(f).read_text())
        except (OSError, ValueError):
            continue
        if not isinstance(st, dict) or st.get("session") != session:
            continue
        for c in ((st.get("cut") or {}).get("checks") or []):
            if isinstance(c, dict) and is_check_of(c.get("pid"), wt) is not False:
                return c.get("pid")   # still that check, or ps unread: hold as for a live one
    return None


def _hold(held_out, repo, branch):
    """judge_launches' deliberate hold of a stop, recorded for the lander tick (held_out may be None)."""
    if held_out is not None:
        held_out.append((repo, branch))


def _waiter_alive(wt, session):
    """True while the stopped run's own waiter (autofinish-waiter.json, the same session) still runs: its end may be
    inside autofinish-run's limit_reput, putting the relaunch the tick would start (overhead S12's landing review).
    Unread, or no dispatch-rc: False, today's road."""
    w = _run_record(wt, "autofinish-waiter.json") if wt and session else None
    if not w or w.get("session") != session or not isinstance(w.get("pid"), int):
        return False
    try:
        rc = _load_bin("dispatch-rc")
        return bool(rc and rc.running(w["pid"], w.get("start")))
    except Exception:
        return False


def judge_launches(host, live_branches, now, asked=frozenset(), queued=None, queued_out=None, held_out=None):
    """S4 and S5 from each repo's autofinished: a branch whose last line is `stopped`, `died` or
    `never-started` (bar `not-launched`, which the sweep starts again), still open, with no landing
    running on it now. The sweep never retries a tip it ended on, so each of these waits for someone.
    `asked`: the (repo, branch) pairs the ask poll holds an open item for (judge_runs' own); `queued`:
    `QueueRead`, so a landing whose relaunch is already in dispatch's queue is not carded or fired twice. `held_out`,
    a list, gains (repo name, branch) for each stop this pass holds on purpose with no stall (a launch going, its waiter
    alive, a young cut on another host, a young cut whose check still runs): the lander tick raises no DIRTY row of one
    (stuck-ships S3's follow-up landing review: such a row was raised at 60 min and closed once the hold ended)."""
    try:
        common = helmlib._common()
    except Exception as e:
        return [], ["launches: the regatta core did not load (%s)" % e]
    stalls, notes = [], []
    for repo in repos():
        common_dir = repo / ".git"
        entries = common.autofinished(common_dir)
        if not entries:
            continue
        last = {}
        for e in entries:
            last[e["branch"]] = e
        stopped = {b: e for b, e in last.items() if (repo.name, b) not in live_branches and (
            e["outcome"] in ("stopped", "died")
            # the old gate word only (common.NOT_LAUNCHED): no `autofinished` line is written for a
            # `refused` start, so a `refused` prefix could only hide a real never-started line (S1's review)
            or e["outcome"] == "never-started" and not (e["detail"] or "").startswith(common.NOT_LAUNCHED))}
        if not stopped:
            continue
        heads = set((_git(repo, "for-each-ref", "--format=%(refname)", "refs/heads/") or "").split())
        wts = None
        yards = False   # the repo's scope yards, read once and only for a stop that ran elsewhere
        for branch, e in sorted(stopped.items()):
            if "refs/heads/" + branch not in heads:
                continue   # launched (refs/archive) or deleted
            gate, _, text = (e["detail"] or "").partition(" ")
            tip = (_git(repo, "rev-parse", "refs/heads/" + branch) or "").strip() or None
            st = {"repo": str(repo), "topic": re.sub(r"^claude/(?:[^/]+/)?(?:\d{4}-\d{2}-\d{2}-)?", "", branch), "branch": branch}
            ev = ["autofinished %s: %s %s %s" % (e["ts"][:16], e["outcome"], gate, text[:TEXT_LINE])]
            try:
                since = __import__("datetime").datetime.fromisoformat(e["ts"]).timestamp()
            except ValueError:
                since = None
            kw = {"key": [host, branch, tip], "key_kind": "landing", "tip": tip, "gate": gate, "repo_path": str(repo)}
            if helmlib.guarded(repo.name):
                ev = ["guarded — open it"]
            # stuck-ships S3: one Mac roads a stop, the one that ran it. A finish this host put and another claimed
            # ends here as that host's (its record's `host`): where a yard of the repo's scope is that host, its tick
            # owns it and this one says nothing; with no such yard it is raised here, the owner's, and roaded nowhere
            wts = worktrees(repo) if wts is None else wts
            rec = _run_record(wts[branch]) if wts.get(branch) else None
            ran_on = str((rec or {}).get("host") or "").strip()
            if rec and rec.get("ended") and ran_on and ran_on.lower() not in _owned(host):
                yards = repo_yards(repo) if yards is False else yards
                if yards is None:
                    notes.append("launches: %s's stop ran on %s and the registry does not read: left this pass" % (branch, ran_on))
                    _hold(held_out, repo.name, branch)   # left, not ended: its DIRTY row is no row without a road
                    continue
                if ran_on.lower() in yards:
                    notes.append(INFO_NOTE + "%s's stop ran on %s, a yard of its scope: that tick roads it" % (branch, ran_on))
                    # that yard's tick roads it, so its DIRTY row here is held, never a second card (the landing review)
                    _hold(held_out, repo.name, branch)
                    continue
                if not (e["outcome"] == "stopped" and gate == "no-landing" and NET_RE.match(text)
                        and not LOGIN_RE.search(text)):
                    stalls.append(_stall("S5", host, st, None, "its stop ran on %s, which no yard of its scope names: no "
                                         "road here, the owner's" % ran_on, ev, now, since, **kw))
                    continue
                # an API-error end keeps today's S4 wherever it ran (the design's word): its chain relaunch goes to the
                # fleet queue from here, as before S3, since a fleet node that is no yard runs no tick (the S3 fix
                # round's round 2)
            if e["outcome"] != "stopped":
                rule = "the launch never started (no reply on its tip)" if e["outcome"] == "never-started" else \
                    "the launch's runner died before an outcome"
                stalls.append(_stall("S5", host, st, None, rule, ev, now, since, **kw))
            elif gate == "no-landing" and NET_RE.match(text) and not LOGIN_RE.search(text):
                wts = worktrees(repo) if wts is None else wts
                wt = wts.get(branch)
                prev = _run_record(wt) if wt else None
                lim = bool(LIMIT_RE.match(text))
                cut = bool(CUT_RE.match(text))   # re-put at its waiter's end too, its curated end_tip its own
                quit_busy = text.startswith("Session quit by itself while still at work")
                cause = "session quit by itself while still at work" if quit_busy else "cut at the lifetime cap"
                refused_prev = bool(prev and prev.get("ended") and prev.get("gate") in helmlib._common().REFUSED_GATES)
                stop_prev = (prev.get("prev_stop") if isinstance(prev.get("prev_stop"), dict) else None) if refused_prev else prev
                meta_prev = stop_prev or prev
                own_tips = {x for r in (prev, stop_prev) if isinstance(r, dict)
                            for x in (r.get("tip"), r.get("pushed"), r.get("end_tip")) if x}
                plain_tips = {x for r in (prev, stop_prev) if isinstance(r, dict) for x in (r.get("tip"),) if x}
                if not wt:
                    stalls.append(_stall("S5", host, st, None, "S4 stop, but no worktree to relaunch in", ev, now, since, **kw))
                elif prev and not prev.get("ended"):
                    _hold(held_out, repo.name, branch)
                    continue   # a launch is going on it (autofinish.json not ended)
                elif (lim or cut) and prev and _waiter_alive(wt, prev.get("session")):
                    _hold(held_out, repo.name, branch)
                    continue   # its waiter is still ending it: limit_reput may be putting the relaunch now
                elif meta_prev and meta_prev.get("tip") and tip and tip not in (own_tips if lim or cut else plain_tips):
                    stalls.append(_stall("S5", host, st, None, "S4 stop, but the tip moved since (%s → %s)" % (meta_prev["tip"][:7], tip[:7]),
                                         ev, now, since, **kw))
                elif (queued is not None and (queued.made or ((lim or cut) and _has_queue_home()))
                      and queued(repo.name, branch, here=host) and not queued.last_bad):
                    if queued_out is not None:
                        queued_out.append({"host": host, "repo": repo.name, "branch": branch, "topic": st["topic"],
                                           "run": None, "why": "in dispatch's queue"})
                    continue   # its relaunch is already in dispatch's queue (limit_reput or an earlier put)
                else:
                    ran_src = stop_prev if stop_prev is not None else prev
                    ran_here = not (ran_src and ran_src.get("host") and str(ran_src["host"]).lower() != str(host).lower())
                    ot = (_git(repo, "rev-parse", "--verify", "--quiet", "refs/remotes/origin/" + branch) or "").strip() or None
                    young = since is not None and now - since < CUT_HOLD_S
                    if cut and not ran_here and young:
                        _hold(held_out, repo.name, branch)
                        continue   # cut on another host: its check may still run there, where its record is
                    alive = _cut_check_alive((stop_prev or prev or {}).get("session"), wt) if cut and ran_here else None
                    if alive and young:
                        _hold(held_out, repo.name, branch)
                        continue   # the check the cap cut still runs: a relaunch would run a second beside it
                    if alive:
                        stalls.append(_stall("S5", host, st, None, "%s, its check (pid %s) still running %.1f h on: for the owner"
                                             % (cause, alive, (now - since) / 3600.0 if since is not None else float("nan")), ev + ["worktree %s" % wt], now, since, **kw))
                        continue
                    busy = _git_busy(wt) if cut else None
                    if busy:
                        stalls.append(_stall("S5", host, st, None, "%s with a git %s mid-way: for the owner" % (cause, busy),
                                             ev + ["worktree %s" % wt], now, since, **kw))
                        continue
                    if cut and ot != tip:
                        # a cut whose head origin lacks (ahead: its push held back on a ready PR; apart: a rebase not
                        # pushed): `--by chain` would push a half-done head before any hold, or meet "neither holds the
                        # other"; the waiter's re-put leaves it alone too (autofinish-run's limit_reput)
                        stalls.append(_stall("S5", host, st, None, "%s with work origin lacks: for the owner" % cause,
                                             ev + ["worktree %s" % wt], now, since, **kw))
                        continue
                    curated = bool(lim and ran_here and tip and (
                        (stop_prev and stop_prev.get("tip") and tip != stop_prev["tip"] and tip != stop_prev.get("pushed"))
                        or (ot and ot != tip)))
                    extra = dict(worktree=wt, by=(meta_prev or {}).get("by"), af_rule=(meta_prev or {}).get("rule"))
                    if lim:
                        extra["limit"] = True
                        if curated:
                            extra["curated"] = True
                        if (stop_prev or {}).get("account"):
                            extra["af_account"] = stop_prev["account"]
                    rule = cause if quit_busy else "stopped: the network, sleep, a usage limit or the lifetime cap"
                    stalls.append(_stall("S4", host, st, None, rule, ev + ["worktree %s" % wt],
                                         now, since, **extra, **kw))
            else:
                rule = "login" if LOGIN_RE.search(text) else \
                    "limit" if gate == "no-landing" and LIMIT_RE.match(text) else \
                    "WAITING line" if "WAITING FOR YOU" in text else \
                    "gate %s" % gate if re.match(r"^G\d+r?$", gate) else "stopped mid-work (%s)" % gate
                step1 = gate in ("G1", "G1r") and rule == "gate %s" % gate   # either: a ⚠ line may name the check first
                wts = worktrees(repo) if step1 and wts is None else wts
                prev = _run_record(wts[branch]) if step1 and wts.get(branch) else None
                loop = _run_record(wts[branch], "build-review-finish.json") if prev else None
                if (step1 and loop and loop.get("session") == prev.get("session")
                        and loop.get("outcome") in ("diverging", "asked")
                        and loop.get("answered_at") != loop.get("ended") and (repo.name, branch) in asked):
                    # a landing loop that ended diverging asked Redesign? (rabbit-holes S2), or ended asked on a pick it
                    # relayed to its skipper (framework overhead S13): an ask, no fix round; only where the poll holds
                    # the ask, as judge_runs reads it (round 4: a relay that failed left no card)
                    continue
                if (step1 and loop and loop.get("session") == prev.get("session")
                        and loop.get("outcome") in ("held", "cap")):
                    # a review stop whose own loop left findings (autofinish-run's findings_left): its next move is its
                    # fix round, at the landing's own priority or high, never a plain normal build behind the fleet
                    # (landing-fixes-in-run; autofinish-run's fix_round_line)
                    prio = prev.get("priority") if prev.get("priority") in ("high", "force") else "high"
                    # dispatch by its path, as autofinish-run's line names it: no plugin is installed on the Macs, so a
                    # bare `dispatch` is not on PATH where the owner pastes it (the landing review)
                    disp = helmlib.peer("dispatch")
                    harness = _round_harness(repo, branch, loop)
                    line = "%s %s --repo %s --priority %s%s" % (
                        shlex.quote(str(disp)) if disp else "dispatch",
                        shlex.quote(branch), shlex.quote(str(repo)), prio,
                        " --harness %s" % harness if harness else "")
                    ev = ev + ["fix round: %s (a finish's tail, ahead of the builds)" % line]
                    kw["suggested"] = "the fix round: %s — never a plain normal dispatch" % line
                    kw["lander_road"] = "round"   # stuck-ships S3: `autofinish-run lander round`, where the tick roads
                if not kw.get("lander_road") and rule != "login" and gate not in ("G11", "main-red"):
                    # never-block S2: an owner's stop that recorded the doc item it waits on (`autofinish-run lander
                    # wait`) is the unblocked road's, a G4 one included — its item is the owner's, no stand. Main's red
                    # is the main-red road's shared card alone (the port onto main-red, 2026-12-15)
                    wts = worktrees(repo) if wts is None else wts
                    if wts.get(branch) and _stop_waits(repo, branch, _run_record(wts[branch])):
                        kw["lander_road"] = "unblocked"
                if not kw.get("lander_road") and rule == "login" and gate == "no-landing":
                    kw["lander_road"] = "login"   # S3: one `--road login` relaunch (S2 parked the login)
                elif not kw.get("lander_road") and rule == "gate G4":
                    kw["lander_road"] = "stand"   # S3: `lander stand`, then `--road stand` (S6)
                elif gate == "main-red":
                    kw["lander_road"] = "main-red"
                    rule = "waiting on the shared main-red helm card"
                if kw.get("lander_road"):
                    wts = worktrees(repo) if wts is None else wts
                    road_wt = wts.get(branch)
                    rec = _run_record(road_wt) if road_wt else None
                    if (road_wt and kw["lander_road"] != "round" and queued is not None
                            and (queued.made or _has_queue_home()) and queued(repo.name, branch, here=host)
                            and not queued.last_bad):
                        # its road's start waits in dispatch's queue (a lander finish put there writes nothing in the
                        # worktree): S4's rule, never a second put each tick (the finish review); the queue's own
                        # unclaimed card covers a put no host takes
                        if queued_out is not None:
                            queued_out.append({"host": host, "repo": repo.name, "branch": branch, "topic": st["topic"],
                                               "run": None, "why": "in dispatch's queue"})
                        continue
                    if road_wt:
                        # a run going on the worktree (its record not ended) is the road's wait, never a second start
                        kw.update(worktree=road_wt, af_rule=(rec or {}).get("rule"),
                                  run_live=bool(rec and rec.get("session") and not rec.get("ended")))
                    else:
                        kw.pop("lander_road")   # no worktree here: raised as today
                stalls.append(_stall("S5", host, st, None, rule, ev, now, since, **kw))
    return stalls, notes


# ---------------------------------------------------------------------------- plans (S7)

# dispatch-queue S9: the queue's cards for a step that waits on an --after predecessor which will not land by
# itself (after-gone: archived, deleted from origin, or cancelled or closed with nothing left to land it) or past the queue's bound (after-overdue)
AFTER_CARDS = ("after-gone", "after-overdue")
AFTER_REVIVED = "after-revived"   # the queue's line that withdraws an after-gone card: that predecessor can land again
AFTER_CARD_DAYS = 7


def queue_log():
    return Path(os.environ.get("HOME") or Path.home()) / "Library/Logs/claude-weekly/queue.jsonl"


def _after_words(ent):
    """The predecessors a queue entry waits on, each as its card names it: BRANCH, or REPO:BRANCH (dispatch-queue's after_label)."""
    after = ent.get("after") if isinstance(ent.get("after"), list) else []
    return ["%s:%s" % (a["repo"], a.get("branch")) if a.get("repo") else a.get("branch") for a in after if isinstance(a, dict)]


def judge_after_cards(host, now, queued=None):
    """S6, raised: one stall per queued step and predecessor its claim carded on this host (dispatch-queue's
    after_holds writes the card to queue.jsonl), naming both branches; the newest card of each in the last
    AFTER_CARD_DAYS, and only while the queue still holds the step, waiting on that predecessor (QUEUED, the pass's
    one read: a queue that does not read holds it, so the card stays). The entry itself stays queued: a person — or the skipper —
    lands or re-seeds the predecessor, or cancels the step and dispatches it again without --after."""
    last = {}
    try:
        with queue_log().open(errors="replace") as fh:   # the whole log, as judge_stuck_cards: a card is written once, and
            for line in fh:                              # the park pass logs a line a park at every sweep
                if not any('"%s"' % c in line for c in AFTER_CARDS + (AFTER_REVIVED,)):
                    continue
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if isinstance(e, dict) and e.get("event") == "card" and e.get("card") in AFTER_CARDS and e.get("after") and e.get("key"):
                    last[(e["key"], e["after"])] = e
                elif isinstance(e, dict) and e.get("event") == AFTER_REVIVED and e.get("after") and e.get("key"):
                    last.pop((e["key"], e["after"]), None)
    except OSError:
        return []
    by_qid = None
    out = []
    for (k, pred), e in sorted(last.items()):
        at = _num(e.get("at")) or 0
        br = e.get("branch") or ""
        if now - at > AFTER_CARD_DAYS * 86400 or not br:
            continue
        if by_qid is None:
            # Fetch only for a recent after-card; membership below shares this snapshot.
            qents = queued.entries() if hasattr(queued, "entries") else None
            bad = _queue_bad_stores(queued)   # an unread store lists its last fetch, whose job and tip may have moved
            by_qid = {x["qid"]: x for x in (qents or ()) if bad is not None and isinstance(x, dict)
                      and isinstance(x.get("qid"), str) and x["qid"].split(":", 1)[0] not in bad}
        if queued is not None and not queued(e.get("repo") or "", br):
            continue   # claimed since, cancelled or gone: the card's step is no longer waiting
        rule = ("waits on %s, which will not land by itself" % pred if e["card"] == "after-gone"
                else "has waited past the queue's bound on %s" % pred)
        ent = by_qid.get(k) if isinstance(by_qid.get(k), dict) and by_qid[k].get("branch") == br else {}
        if ent and (ent.get("state") != "queued" or _num(ent.get("after_clear_at")) or pred not in _after_words(ent)):
            continue   # it runs, ran, was put again without that predecessor, or every predecessor of it has landed
        st = {"repo": ent.get("repo") or e.get("repo"), "topic": br.rsplit("/", 1)[-1], "branch": br}
        extra = {"repo_path": ent.get("repo") or e.get("repo") or None, "qid": k,
                 "job_id": ent.get("job_id") or None, "tip": ent.get("tip") or None,
                 "scoped": bool(ent.get("scoped") or str(k).startswith(("local=", "scope=")))}
        if str(k).startswith(("local=", "scope=")):
            extra["guarded"] = True
        out.append(_stall("S6", host, st, None, rule, ["step %s" % br, "after %s" % pred, str(e.get("why") or "")[:TEXT_LINE]]
                          + (["its redo %s merged" % e["redo"]] if isinstance(e.get("redo"), str) else []),
                          now, at, key=[host, k, pred], key_kind="after", predecessor=pred, **extra))
    return out


# dispatch-queue's sweep cards for an entry no host takes: `queue-unclaimed` (every host the config names says it may
# not) and `queue-stuck` (refused past three attempts). Until 2026-11-19 they reached queue.jsonl alone, which no pass
# read: a node's builders lost their own features file, and a step pinned to one sat 40 h with both cards written and
# nothing on the board (issue [up-drops-builders]).
STUCK_CARDS = ("queue-unclaimed", "queue-stuck")
# A refusal that is one of dispatch's own waits is no fault: the step starts once a login, the week, a run slot, the
# memory, the battery, the disk or the Fable room frees, by itself. Only those, as dispatch words them; any other refusal — a failed
# pre-flight, a fence, a missing ref, a named login logged out or not set up, a host that cannot fetch, and a "could
# not tell" (the queue unread at fire time, a vendor pre-flight or a login pick that could not say) four times over —
# is raised on purpose: dispatch retries those, but a step refused on them past three attempts wants a look.
# The own run cap (dispatch-rc own_refusal) is the run cap's race per login; its "does not read" form stays raised.
LIMIT_WAITS = ("the run cap (", "the own run cap (", "memory on ", "power on ", "disk on ", "vendor build waits: the run cap",
               "vendor build waits: the own run cap (", "remedy run waits: the run cap", "remedy run waits: the own run cap (",
               "start merge run waits: the run cap", "start merge run waits: the own run cap (", "held: below the start floor")
# a run whose own merge run could not start quotes that start's refusal inside its cause (run-vendor's MergeWait): the cap,
# the own cap and the host's memory are waits there too, wherever they stand
NESTED_HEADS = ("vendor build waits: ", "remedy run waits: ", "start merge run waits: ")
NESTED_WAITS = (": no room: ", " other runs are busy (dispatch --status;", "the own run cap (")
NO_ACCOUNT = "no account may run this now — "
# dispatch's resets(): a login's refusal a reset lifts (its week, its 5 h, a cool-down, a lock, the Fable room), or a
# node's first tenancy handover, which its `up` ends. dispatch
# also words a walk of host-local login faults (not signed in here, another seat) as NO_ACCOUNT, which no reset lifts.
RESETS_RE = re.compile(r"(week \d|5h \d|cooling down until|locked by|Fable.s week \d|Fable room unknown|Drive config read timed out:"
                       r"|node-up tenancy is pending,)")
ACCOUNT_WAIT_TAIL = "— --force runs it there anyway"   # dispatch's `--account X: <why>` when only its limits refuse
TENANCY_WAIT = "node-up tenancy is pending,"   # dispatch's `--account X: <why>` during that handover: no --force tail
FABLE_ROOM_WAIT = "account pick --room fable named no login on "
FLOOR_UNREAD = "— the floor judge did not read"   # dispatch's start-floor hold when `start-floor --check` crashed
# dispatch's lock_back: a start of the queue's that gave up on the start lock, handed back `--start-held` in the cap's
# words; a wait fixes it (claim-start-room). Its hostfail twin, "never started interactively on H, and the start lock
# was held for its retry", is a failed start first, and stays raised.
LOCK_WAIT = (" is held for ", " s (another run starting?); the next step waits for a run to end")
# dispatch's claim_back of a start word that lost the queue ref's lease to other hosts' writes at every ask
# (dispatch-queue's CONTENDED, after its time-bounded retries): contention clears by itself, so no refused start
# (queue-fire-race, 2026-12-15: about 60 S6 stalls whose last refusal was a lost `stale info` or `cannot lock ref`
# swap, on every host). An unread home ("could not tell") keeps its raise; only this head is the wait.
CONTENTION_WAIT = "contended: the queue ref's lease was lost to other hosts' writes"
# A queued finish's own waits, which a claim meets as a build's do (the claim's cached login read stops most first): dispatch's
# --start on the cap or on memory (headroom's bare `<host>: no room:` line), the lander's limit road (autofinish-run's
# account roads, cut at 300 characters by its back(), so matched by their heads), and a host retired under a claim
# that ran no turn (dispatch-queue's retirement: another host takes it, unless the entry is pinned to the retired
# host, which keeps its pin and so can never be claimed again: raised). The lander's road is a wait only where a
# reset frees a login: its pick's row list (LANDER_HEAD, account pick's exit 3) holds a row a reset lifts (RESETS_RE),
# one --skip held back (the stopped login before its reset, or one that took this window's limit relaunch) or the
# stopped login's own reset time (OWN_RESET); a spent login's 5-hour window; the stopped login's own reset. A pick that
# could not tell stays raised (PICK_UNREAD: it failed, or found no registry or no account tool; autofinish-run's
# unanswered(), the only road to "account pick named no login with room", so that head is no wait); a stopped login
# whose reset could not be read (OWN_UNREAD) voids only the evidence that rests on it, its --skip row and its reset
# time, never another login's reset row nor a spent window; rows no reset lifts (logged out, not set up) stay raised.
FINISH_CAP_WAIT = " other runs are busy (dispatch --status; warm or waiting ones not counted)"
HEADROOM_WAIT_RE = re.compile(r"[^\s:]+: no room: ")
LANDER_HEAD = "no login has room now ("
LANDER_ROAD = ": the limit road waits"
LANDER_SPENT = " already took a limit relaunch in this 5-hour window"
OWN_RESET = "'s window resets at "   # autofinish-run's own_reset_state, the stopped login's wait
LANDER_SKIPPED = "skipped (--skip)"   # account pick's row for a login the lander's --skip held back
PICK_UNREAD = ("account pick failed", "no account registry here", "no account tool")
OWN_UNREAD = ("read no rows", "no registry row is labelled", "recorded no registry login", "exhaustion row for",
              "row has no reset")   # own_reset_state's could-not-tell forms
RETIRED_RE = re.compile(r"host (\S+) retired: ")
WIP_HOLD_RE = re.compile(r"^held: [A-Za-z0-9._/-]+ has \d+ open PRs(?:, \d+ of ships as old)? \(limit \d+\)")


def limit_wait(why, pin=None):
    """True when a refusal's text is one of dispatch's own waits (LIMIT_WAITS above): a named login refused on its
    limits alone (its `--force` tail, never logged out or not set up), the run cap, the host's memory (dispatch's
    `memory on`, a vendor build's or its remedy's headroom `no room:`), the start floor's hold (never its judge crashed), a repo's
    open-PR WIP hold (`wharf-runs/wip-limit`), the start
    lock held past its wait (LOCK_WAIT), a start word that lost the queue ref's lease at every ask (CONTENTION_WAIT), a queued finish's cap, memory or limit road, a host retired under a claim, or
    a Fable tier with no login that has room; `no account may run this now` only where one of its logins' rows is a reset's (RESETS_RE).
    PIN is the entry's host pin: a retirement of that very host is no wait."""
    w = str(why or "").strip()
    if w.endswith(FLOOR_UNREAD):   # the floor judge crashed: a "could not tell", raised past three attempts
        return False
    if WIP_HOLD_RE.match(w):
        return True
    if w.startswith(NO_ACCOUNT):   # a wait only where some login's row is one a reset lifts
        return any(RESETS_RE.match(row.partition(": ")[2]) for row in w[len(NO_ACCOUNT):].split("; "))
    if w.startswith("--account "):
        return w.endswith(ACCOUNT_WAIT_TAIL) or w.partition(": ")[2].startswith(TENANCY_WAIT)
    if LOCK_WAIT[0] in w and w.endswith(LOCK_WAIT[1]):
        return True
    if CONTENTION_WAIT in w:
        return True
    retired = RETIRED_RE.match(w)
    if retired:
        return not pin or str(pin).casefold() != retired.group(1).casefold()
    # a paused host's (a run cap of 0) names its key after the count
    if w.endswith(FINISH_CAP_WAIT) or FINISH_CAP_WAIT + "; " in w or HEADROOM_WAIT_RE.match(w):
        return True
    if w.startswith(LANDER_HEAD) or (LANDER_ROAD in w and (LANDER_SPENT in w or OWN_RESET in w)):
        return _lander_wait(w)
    if w.startswith(LIMIT_WAITS) or FABLE_ROOM_WAIT in w:
        return True
    if not w.startswith(NESTED_HEADS):
        return False
    # the start's own refusal, quoted: a login's limit, the floor or the start lock is a wait there as it is bare
    # (dispatch closes its FAILED line with what it did not do, after the words those are known by)
    quoted = w.partition(" could not start (")[2].rpartition("); the next step waits for a run to end")[0]
    quoted = re.sub(r"; not (?:running|starting)$", "", quoted.removeprefix("FAILED: "))
    locked = LOCK_WAIT[0] in quoted and quoted.endswith(LOCK_WAIT[1].partition(";")[0])
    return any(x in w for x in NESTED_WAITS) or locked or bool(quoted) and limit_wait(quoted, pin)


def _lander_wait(w):
    """limit_wait for the lander's limit road (LANDER_HEAD's note above): a spent login's window, or the stopped login's
    own reset; a row list only where one row is a reset's, or, while the stopped login's reset reads, the stopped
    login's reset time or a --skip row; a pick that could not tell never. back() cuts the text at 300 characters and
    limit_pick writes the stopped login's state last, so a cut list may have lost it: a --skip row counts only in a
    whole text (it may be the stopped login held back for good), while a reset row decides wherever it stands."""
    if any(x in w for x in PICK_UNREAD):
        return False
    own_unread = any(x in w for x in OWN_UNREAD)
    if not w.startswith(LANDER_HEAD):
        return LANDER_SPENT in w or not own_unread   # a spent window frees by itself; the own reset needs its reading
    rows = w[len(LANDER_HEAD):]
    cut = rows.rfind(")" + LANDER_ROAD)
    whole = cut >= 0
    rows = rows[:cut] if whole else rows
    for row in rows.split("; "):
        reason = row.partition(": ")[2]
        if RESETS_RE.search(reason):
            return True
        if not own_unread and (OWN_RESET in row or (whole and reason.startswith(LANDER_SKIPPED))):
            return True
    return False


def _card_owner(entry, yards):
    """The one yard that raises an entry's card, or None for every host that carded it: the entry's pin, else the host
    that put it, where that is a yard, or a builder login of one (`<yard>-antigravity`, `<yard>-codex`). Every host that
    sweeps the fleet store writes its own card, so a yard's own entry is raised once, by it (judge_queue_accounts' rule);
    one owned by no yard (a Mac, a host that left) is raised by every host that carded it, as no yard would otherwise."""
    h = str(entry.get("host") or entry.get("from") or "").lower()
    if not h:
        return None
    ys = {y.lower() for y in yards}
    if h in ys:
        return h
    base, vendor = helmlib._common().split_builder_row(h)
    return base if vendor and base in ys else None


def _one_line(text):
    return " ".join(str(text or "").split())[:TEXT_LINE]


def judge_stuck_cards(host, now, queued=None, unread=None):
    """S6, raised: one stall per queue entry the sweep here carded as unclaimed or stuck (any card queue.jsonl
    holds), while the queue still holds it waiting (queued, or claimed and not yet run) and the entry still says so: an
    unclaimed card only while no host has taken it since (_claimed_since), a stuck card only while its attempts are past
    three, its newest hand-back is a refusal (_refused_last: a requeue keeps the attempts) and that refusal is no wait
    (limit_wait), and neither for a card older than the entry's put (a re-put
    of the same topic, a fix round). Its newest card of each kind is the evidence. A queue that does not read judges
    none, and one whose store does not read judges none of that store's entries (the others are their stores' word); either
    sets UNREAD["queue"], so the stall road closes no issue on that absence (unlike judge_after_cards, which
    holds: a card it cannot check against the queue would put a week of ended steps on the board). No queue here
    (QUEUED None) judges none. The entry stays queued: the owner fixes the host, repins the step, or cancels it."""
    if queued is None:
        return []
    if not queued.made and not _has_queue_home():
        if unread is not None and _queue_home_unread():   # a key that will not read is no "no queue here"
            unread["queue"] = True
        return []
    # the whole log, never a tail: the sweep cards an entry unclaimed once per entry id, so a tail cut would drop a
    # step still waiting once other events pushed its one card out, and close its issue as cleared (round 2's review);
    # only the lines naming one of the two kinds are parsed
    last = {}
    try:
        with queue_log().open(errors="replace") as fh:
            for line in fh:
                if '"queue-unclaimed"' not in line and '"queue-stuck"' not in line:
                    continue
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if isinstance(e, dict) and e.get("event") == "card" and e.get("card") in STUCK_CARDS \
                        and isinstance(e.get("key"), str) and e["key"]:
                    # every card of each kind, oldest first, at any age: the entry's own state vouches for a card,
                    # and an entry carded once (unclaimed: once per entry id) and still waiting is still stuck
                    last.setdefault(e["key"], {}).setdefault(e["card"], []).append(e)
    except FileNotFoundError:   # no queue event written here yet: no card, and nothing unread
        return []
    except OSError:
        if unread is not None:
            unread["queue"] = True
        return []
    if not last:
        return []
    entries = queued.entries()
    bad = _queue_bad_stores(queued)
    if entries is None or bad is None:
        if unread is not None:
            unread["queue"] = True
        return []
    if bad:
        # a store that did not read: its entries (a last fetch, or none) vouch for nothing, so none of them is judged
        # and no absence is (the `queue` gap); an entry of a store that read is its store's word, judged as ever
        if unread is not None:
            unread["queue"] = True
        entries = [x for x in entries if isinstance(x, dict) and str(x.get("qid") or "").partition(":")[0] not in bad]
    waiting = {x.get("qid"): x for x in entries
               if isinstance(x, dict) and x.get("state") in ("queued", "claimed") and x.get("qid")}
    yards, torn = helmlib.yard_hosts()
    out = []
    for qid, cards in sorted(last.items()):
        entry = waiting.get(qid)
        if entry is None:
            continue   # running, ended, cancelled or gone
        put = _num(entry.get("put_at")) or _num(entry.get("queued_at")) or 0
        since_put = {k: [c for c in cs if (_num(c.get("at")) or 0) >= put] for k, cs in cards.items()}
        oldest = {k: cs[0] for k, cs in since_put.items() if cs}
        cards = {k: cs[-1] for k, cs in since_put.items() if cs}   # the newest of each kind since the put
        if "queue-unclaimed" in cards and _claimed_since(entry, _num(cards["queue-unclaimed"].get("at")) or 0):
            del cards["queue-unclaimed"]   # some host has taken it since: it may be claimed
        if "queue-stuck" in cards and (int(_num(entry.get("attempts")) or 0) <= 3 or not _refused_last(entry)
                                       or limit_wait(entry.get("last_refusal"), entry.get("host"))):
            del cards["queue-stuck"]
        if not cards:
            continue
        owner = None if torn else _card_owner(entry, yards)
        if owner and owner != host.lower():
            continue
        newest = max(cards.values(), key=lambda c: _num(c.get("at")) or 0)
        br = str(entry.get("branch") or newest.get("branch") or "")
        if not br:
            continue
        repo = entry.get("repo") or (qid.split(":", 1)[-1].split("--", 1)[0] if "--" in qid else None)
        pin = entry.get("host")
        if "queue-stuck" in cards:
            rule = "claimed %s times, last refused at its start" % (entry.get("attempts") or "?")
        else:
            rule = "no host may claim it"
        rule += " (pinned to %s)" % pin if pin else ""
        # a stuck stall quotes the entry's own last refusal, which the rule and the wait filter read: its card is
        # rewritten only at this host's next sweep, so its "(last: …)" may name an older refusal
        evidence = ["step %s" % br]
        if "queue-stuck" in cards:
            evidence.append("last refusal: %s" % _one_line(entry.get("last_refusal")))
        if str(cards.get("queue-unclaimed", {}).get("why") or "").strip():
            evidence.append("queue-unclaimed: %s" % _one_line(cards["queue-unclaimed"]["why"]))
        topic = re.sub(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}-", "", br.rsplit("/", 1)[-1])
        st = {"repo": repo, "topic": topic, "branch": br}
        first = min(_num(oldest[k].get("at")) or now for k in cards)
        extra = {"repo_path": entry.get("repo") or None, "qid": qid, "job_id": entry.get("job_id") or None,
                 "tip": entry.get("tip") or None, "scoped": bool(entry.get("scoped"))}
        if qid.startswith(("local=", "scope=")):
            # a node-local store's id names its scope (a spawn from inside one into an open repo), which never leaves
            # this host: the issue is a guarded one, class and host only (dispatch-queue's logbook_card shuts it so)
            extra["guarded"] = True
        out.append(_stall("S6", host, st, None, rule, evidence, now, first, key=[host, qid, "stuck"], key_kind="queue",
                          pinned=pin, **extra))
    return out


def _refused_last(entry):
    """True when ENTRY's newest hand-back is a refusal (D1-C, stuck-cards' fix round): it holds a last refusal, and a
    refusal hand-back (handed_back_at, which the refuse op stamps per host and keeps requeued_at beside) is newer than
    any requeue and than the entry's put. A claim adds to attempts and a requeue (a lid, a hand) keeps them and the old
    last_refusal, so an entry requeued four times reads past three attempts with no refusal since; a re-put drops
    requeued_at and handed_back_at but carries attempts and last_refusal, so it needs a refusal after it too (the
    next refusal stamps one and the sweep cards it again). An entry refused only before handed_back_at existed
    (2026-11-08) reads as not refused."""
    if not str(entry.get("last_refusal") or "").strip():
        return False
    after = max(_num(entry.get("requeued_at")) or 0, _num(entry.get("put_at")) or _num(entry.get("queued_at")) or 0,
                _num(entry.get("fallback_at")) or 0,   # a vendor fallback's own stamp, which a claim keeps
                _num(entry.get("vendor_retry_at")) or 0,   # and a vendor build's retry's, as fallback_at
                _num(entry.get("remedy_at")) or 0,   # and a Claude remedy's, put on a held end or done (remedy_op)
                _num(entry.get("redrawn_at")) or 0)   # and the draw-override's re-draw (redraw_op), no refusal either
    if entry.get("state") == "queued":
        # a vendor fallback hands a claimed entry back as a Claude run, no refusal; before fallback_at it stamped
        # only event_at (dispatch-queue's vendor_fallback_fields, on a host not yet updated); a claim's event_at is never later than the claim, and the refuse op
        # leaves it, so a refusal after the claim stays the newer. Not while claimed: a claim's event_at is the slot's
        # freeing, which may follow the last refusal, and the stall would drop for the claim's span and come back
        after = max(after, _num(entry.get("event_at")) or 0)
    if RETIRED_RE.match(str(entry.get("last_refusal")).strip()) and (_num(entry.get("retired_back_at")) or 0) > after:
        return True   # a retirement under a claim stamps no handed_back_at, and the claim's event_at may follow the last refusal
    hb = entry.get("handed_back_at")
    return isinstance(hb, dict) and any((_num(v) or 0) > after for v in hb.values())


def _claimed_since(entry, at):
    """True when a host took ENTRY after AT: it is claimed now, or its claim, a hand-back or a requeue is later. A
    vendor build's retry (vendor_retry_at), its Claude remedy (remedy_at: put, then done) and a retired host's no-turn
    hand-back (retired_back_at) pop claimed_at and stamp neither handed_back_at nor requeued_at, so each reads as the
    claim it ended."""
    if entry.get("state") == "claimed":
        return True
    hb = entry.get("handed_back_at")
    times = [_num(entry.get("claimed_at")), _num(entry.get("requeued_at")),
             _num(entry.get("vendor_retry_at")), _num(entry.get("remedy_at")), _num(entry.get("retired_back_at"))]
    times += [_num(v) for v in hb.values()] if isinstance(hb, dict) else []
    return any((t or 0) > at for t in times)


def _queue_unread(queued):
    """True when this pass read the queue and it did not read, whole or a store of it (queue_holds' read: entries
    None, or bad stores): every queue judge's absence is then unvouched (the stall road's `queue` gap)."""
    reader = getattr(queued, "reader", None)
    if queued is None or not getattr(queued, "made", False) or reader is None:
        return False
    if reader is False:
        return True
    try:
        got, bad, _ = reader.read()
    except Exception:   # noqa: BLE001 — a reader that fails could not tell
        return True
    return got is None or bool(bad)


def _queue_bad_stores(queued):
    """The stores this pass's queue read could not read, by name (an entry's qid is `<store>:<key>`), or None when it
    read none: no reader, a reader that failed, no answer, or a gap no store names (`*`: an older dispatch-queue, or a
    list that failed whole). An empty set: every store read, or no read was made."""
    reader = getattr(queued, "reader", None)
    if not getattr(queued, "made", False) or reader is None:
        return set()
    if reader is False:
        return None
    try:
        got, bad, _ = reader.read()
    except Exception:   # noqa: BLE001 — a reader that fails could not tell
        return None
    if got is None:
        return None
    names = {str(b.get("store")) for b in bad or [] if isinstance(b, dict) and b.get("store")}
    if bad and not names or "*" in names:
        return None
    return names


def _has_queue_home():
    """The key dispatch-queue's `home()` reads: `wharf-runs/queue-repo`, its first line, not `off`. Never an
    environment variable: a suite's `STALLS_DISPATCH_QUEUE` names a stand-in tool, not a home (the landing review,
    2026-11-07: the guard read a key nothing writes, so part (d) never ran on a live host)."""
    try:
        lines = helmlib._common().config_lines("wharf-runs/queue-repo") or []
    except Exception:
        return False
    v = lines[0].strip() if lines else ""
    return bool(v) and v.lower() != "off"


def _queue_home_unread():
    """True when `wharf-runs/queue-repo` exists but will not read (config_read's why), or the read raised: whether this
    host has a queue home cannot be told, so a queue judge's absence is unvouched (the stall road's `queue` gap)."""
    try:
        lines, why = helmlib._common().config_read("wharf-runs/queue-repo")
    except Exception:   # noqa: BLE001 — a reader that fails could not tell
        return True
    return lines is None and why is not None


def _queue_claims_here(host=None):
    """True when `_has_queue_home()` holds and `wharf-runs/queue-mode` is not `writes` for this host
    (matching `dispatch-queue`'s `claims_here()`, which `dispatch-queue home` enforces)."""
    if not _has_queue_home():
        return False
    try:
        cm = helmlib._common()
        h = (str(host or os.environ.get("AUTOFINISH_HOST") or cm.host_name() or "")).strip().lower()
        lines = cm.config_lines("wharf-runs/queue-mode") or []
    except Exception:
        return True
    mode = ""
    for line in lines:
        name, sep, v = line.partition(":")
        if sep and name.strip().lower() == h:
            return (v.strip().lower() or "claim") != "writes"
        if not sep and not mode:
            mode = line.strip().lower()
    return (mode or "claim") != "writes"


def _entry_account(args):
    if not isinstance(args, list):
        return ""
    vals = []
    for i, f in enumerate(args):
        if f == "--account" and i + 1 < len(args):
            vals.append(str(args[i + 1]))
        elif isinstance(f, str) and f.startswith("--account="):
            vals.append(f.split("=", 1)[1])
    return vals[-1].strip() if vals else ""


def _entry_preferred(args):
    """account-drain S3: `--login-prefer` marks the login a preference, which walks on at fire time and never waits on
    it; a later `--login-pin` binds. A free-text value (a note, a reason) is no routing word, as in dispatch-queue's
    login_preferred."""
    if not isinstance(args, list):
        return False
    pref, i = False, 0
    while i < len(args):
        f = args[i]
        if f in ("--note", "--model-why", "--account-why", "--size-why"):
            i += 2
            continue
        if f == "--login-prefer":
            pref = True
        elif f == "--login-pin":
            pref = False
        i += 1
    return pref


def judge_queue_accounts(host, queued, now):
    """S6, raised (stuck-ships S2, revision 10): a queued build entry bound by `--account LABEL` to a login that is
    cooling down, listed once per (host, qid, label) as the owner's, suggesting `dispatch <branch> --account auto`."""
    if queued is None or (not queued.made and not _has_queue_home()):
        return []
    acct_exe = os.environ.get("STALLS_ACCOUNT") or os.environ.get("AUTOFINISH_ACCOUNT") or helmlib.peer("account")
    if not acct_exe:
        return []
    try:
        r = subprocess.run([str(acct_exe), "limits", "--all", "--parked", "--json", "--cached"],
                           capture_output=True, text=True, timeout=10)
        rows = json.loads(r.stdout) if r.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        rows = None
    if not isinstance(rows, list):
        return []
    cooling = {}
    for a in rows:
        if not isinstance(a, dict) or not a.get("label"):
            continue
        lim = a.get("limits") if isinstance(a.get("limits"), dict) else {}
        why = str(a.get("why") or "")
        if lim.get("locked") or "cooling down" in why.lower():
            lbl = str(a["label"]).strip()
            cooling[lbl] = cooling[re.sub(r"\s+", "_", lbl)] = why or "cooling down"
    if not cooling:
        return []   # no login cooling: the queue is not fetched this pass (QueueRead reads only when asked)
    cands = []
    for e in queued.entries() or []:
        if not isinstance(e, dict) or e.get("state") != "queued" or e.get("kind") == "finish":
            continue
        if e.get("host") and str(e.get("host")).lower() != host.lower():
            continue
        # an unpinned named entry may run on any host with its login: one card, from the host that put it,
        # never one per host where that login cools (login-pin-independent's finish review, 2026-11-12)
        if not e.get("host") and str(e.get("from") or "").lower() != host.lower():
            continue
        acct = _entry_account(e.get("args"))
        if acct and acct not in ("auto", "bound") and not _entry_preferred(e.get("args")):
            cands.append((e, acct))
    if not cands:
        return []
    bad = _queue_bad_stores(queued)   # an unread store lists its last fetch, whose job and tip may have moved
    out = []
    for e, acct in cands:
        norm = re.sub(r"\s+", "_", acct)
        if acct not in cooling and norm not in cooling:
            continue
        br = str(e.get("branch") or "")
        if not br:
            continue
        repo = str(e.get("repo") or "")
        rname = repo_name(repo)
        qid = str(e.get("qid") or "%s/%s" % (rname, br))
        since = _num(e.get("queued_at") or e.get("at") or e.get("created_at")) or now
        topic = re.sub(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}-", "", br.rsplit("/", 1)[-1])
        move = "dispatch %s --account auto" % shlex.quote(br)
        why_cool = cooling.get(acct) or cooling.get(norm) or "cooling down"
        ev = ["guarded — open it"] if helmlib.guarded(rname) else [
            "queue %s: --account %s (%s)" % (qid, acct, why_cool[:TEXT_LINE]),
            "move: %s" % move,
        ]
        read = e if bad is not None and qid.split(":", 1)[0] not in bad else {}
        st = {"repo": repo, "topic": topic, "branch": br}
        # a node-local store's id names its scope, as judge_stuck_cards says: the issue is class and host only
        shut = {"guarded": True} if qid.startswith(("local=", "scope=")) else {}
        out.append(_stall("S6", host, st, None, "queued on %s, which is cooling down" % acct, ev, now, since,
                          key=[host, "queue-account", qid, acct], key_kind="queue-account", raise_to="owner",
                          suggested=move, account=acct, repo_path=e.get("repo") or None, qid=qid,
                          job_id=read.get("job_id") or None, tip=read.get("tip") or None, scoped=bool(e.get("scoped")),
                          **shut))
    return out


def judge_plans(host, live_ids, all_records, now):
    """S7: a planned task whose dependencies are all done, nothing reported on it or them for
    S7_QUIET, and no live run of it. A task with no dependency is the skipper's own to start: not one."""
    stalls = []
    # an Orca-backed plan (`plan apply`'s one Run); a wharf ship's plan keeps S7 here for its other tasks
    owned = {p["id"] for p in plan_runs().values() if not p.get("wharf")} if orca_on() else set()
    for pid in helmlib.list_plans():
        if pid in owned:
            continue   # an Orca-backed plan: its ready Tasks are judge_orca()'s (task-list --ready)
        try:
            st = helmlib.state(pid)
        except (FileNotFoundError, ValueError, TypeError):
            continue
        tasks = {t["id"]: t for t in st["tasks"]}
        skipper = (st.get("manager") or {}).get("session")
        for t in st["tasks"]:
            if t.get("kind") == "human" or t["status"] != "planned" or not t["deps"] or t["blockers"]:
                continue
            if (t.get("blueprint") or {}).get("name"):
                continue   # a wharf ship's step: wharf starts it on the same tick
            ends = [tasks[d].get("updated") or 0 for d in t["deps"] if d in tasks]
            quiet_since = max(ends + [t.get("updated") or 0])
            if now - quiet_since < S7_QUIET:
                continue
            running = [n for h, n, o in all_records if o.get("plan") == pid and not o.get("ended")
                       and (o.get("topic") == t["id"] or (t.get("branch") and o.get("branch") == t.get("branch")))]
            if running:
                continue
            to = "skipper" if skipper and skipper in live_ids else "owner"
            rec = {"repo": t.get("repo") or st.get("repo"), "topic": t["id"], "branch": t.get("branch"), "plan": pid}
            ev = ["plan %s (%s)" % (st.get("topic") or pid, pid[:8]), "deps done: %s" % ", ".join(t["deps"]),
                  "quiet %s" % _ago(quiet_since, now)]
            s = _stall("S7", host, rec, None, "ready, nobody started it", ev, now, quiet_since, raise_to=to,
                       key=[host, pid, t["id"]], key_kind="task", task=t["id"])
            s["guarded"] = bool(t.get("guarded"))
            s["manager"] = skipper
            stalls.append(s)
    return stalls


# ---------------------------------------------------------------------------- Orca workers (B8)
#
# An Orca step has no run record: its facts are Orca's Dispatches, read through the orca adapter
# behind `bin/harness list --harness orca --unsettled` (docs/record/orchestration-orca-2026-10-15.md
# section 7 item 4). The adapter joins each worker to its agent's own session by worktree path and
# puts a live session's state above Orca's liveness and above a `failed` Orca recorded (the owner's
# D2-B, 2026-10-15: on 10-14 Orca said `unverifiable` while Claude Code's registry said `waiting`),
# so a record's `state` already believes the registry. Orca's word decides only what Orca alone
# knows: completed, stopped, the process exit, the Task's status, a question in the Run's mailbox.
#
#   S1  the Task's newest Dispatch failed with stage `process_exited` and no worker_done → retry,
#       which is `harness retry` (a plain start of the Task Orca reopened as ready, or --retry-of
#       when it is failed; placement repeated); Orca's breaker (circuit_broken), a reported failure
#       or a failure with no process exit → raised, never retried
#   S6  the worker waits on a prompt (`input-required`, from the registry); and a `question` row in
#       the Run's mailbox (`check --peek`) from a Task's newest unfinished attempt: one naming a
#       `<doc> Dn` inside its worktree, in a plan whose skipper is live, is relayed by `bin/ask relay
#       <doc> <Dn>` (action relay, the tick's); any other raised with its message id
#   S7  a Task `task-list --ready` names, quiet S7_QUIET, in a Run a plan owns — such a plan's
#       planned tasks are Orca's to report, so judge_plans() leaves them alone
# Whose Runs: a plan's (`orca_run` in its plan.json, or a wharf ship's `blueprints.<ship>.orca_run`,
# B7 — S1 raises and never retries there, and no S7: wharf starts and counts its own; an exited
# worker still raises its card though wharf may start the Task again later in the same tick) and a Run whose
# Task is titled with its own claude/* branch (`harness run --harness orca`'s mark); Orca's own
# scratch Runs and the app's hand-made ones are neither. A Dispatch whose worktree is gone is
# none (its branch launched or was cleaned), as a run record's branch that left refs/heads.
# Not judged: Orca's own agentWait (worker-show only; a list read has none) for a worker with no
# registry entry — a codex worker waiting on a prompt shows as working.

ORCA_ADAPTER = helmlib.harness_adapter("orca.py")   # wharf-runs'; None: no Orca read
ORCA_TIMEOUT = 120
DOC_ITEM_RE = re.compile(r"(?P<doc>[\w./~-]+\.md)(?:#|:|\s+|\s*,\s*)(?P<item>D\d+)\b")


# S13a: the notes that say Orca did not answer — the dead-man's count (stalls_tick.ORCA_UNREAD_PASSES) counts
# only these, never a warning Orca answered with (a registry the adapter could not read, a harness stderr
# line beside its JSON), which would turn every ping on a yard into a --fail. Each maps to fixed words, the
# only text a --fail carries off the machine (K6: no run id, path or exception message). A Run with no
# coordinator is left out: Orca answered, and a Run may have none. One Run's task-list unread is left out
# too — the adapter cannot tell an Orca that did not answer from one that answered an error for a Run it no
# longer knows, which would --fail every pass — so only "no Run's task-list answered" counts (the landing
# review). The judge's own failure counts: three in a row is a yard that reads no Orca, which the switch
# is for, and its words say it was the judge.
ORCA_DEAD = ((re.compile(r"^orca: harness list did not answer"), "harness list did not answer"),
             (re.compile(r"^orca: harness list printed no JSON"), "harness list printed no JSON"),
             (re.compile(r"^orca: harness not installed"), "harness not installed"),
             (re.compile(r"^orca: no Run's task-list answered"), "no Run's task-list answered"),
             (re.compile(r"^orca: no reader"), "no Orca reader (wharf-runs not installed)"),
             (re.compile(r"^orca: the judge failed \((\w+)"), "the judge failed (%s)"))


def orca_dead(notes):
    """The fixed words of the first note that says Orca did not answer, or None."""
    for n in notes or []:
        for rx, words in ORCA_DEAD:
            m = rx.match(str(n))
            if m:
                return words % m.group(1) if m.groups() else words
    return None


def orca_on():
    """STALLS_ORCA=0 turns the Orca read off (the tests that are not about it: never the real app)."""
    return os.environ.get("STALLS_ORCA", "1") not in ("0", "", "off")


def orca_adapter():
    if not ORCA_ADAPTER:
        raise ImportError("harness_adapters/orca.py not installed (wharf-runs)")
    loader = SourceFileLoader("orca_adapter_for_stalls", str(ORCA_ADAPTER))
    mod = module_from_spec(spec_from_loader(loader.name, loader))
    loader.exec_module(mod)
    return mod


def orca_records():
    """(records, note): `harness list --harness orca --unsettled --json`, or ([], why not)."""
    exe = os.environ.get("STALLS_HARNESS") or helmlib.peer("harness")
    if not exe:
        return [], "orca: harness not installed (wharf-runs)"
    try:
        r = subprocess.run([str(exe), "list", "--harness", "orca", "--unsettled", "--json"], capture_output=True,
                           text=True, timeout=ORCA_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        return [], "orca: harness list did not answer (%s)" % e.__class__.__name__
    try:
        recs = json.loads(r.stdout or "[]")
    except ValueError:
        return [], "orca: harness list printed no JSON (exit %d)" % r.returncode
    warn = [x for x in (r.stderr or "").splitlines() if x.strip()]
    return [x for x in recs if isinstance(x, dict)], ("orca: " + warn[-1][:200]) if warn else None


def plan_runs():
    """{orca run id: the plan's plan.json} of every plan on this Mac whose plan.json names one."""
    out = {}
    for pid in helmlib.list_plans():
        try:
            p = helmlib.load_plan(pid) or {}
        except (OSError, ValueError):
            continue
        if p.get("orca_run"):
            out[p["orca_run"]] = dict(p, id=pid)
        # wharf's ships: one Run each, under blueprints.<ship> (bin/wharf, B7). Its Task titles are
        # step ids, not branches; wharf counts its own starts, and its shell and claude-code Tasks
        # stay `ready` by design — so S6 is read, and S1's retry and S7 are wharf's own (judge_orca)
        for ship, rec in sorted((p.get("blueprints") or {}).items()):
            if isinstance(rec, dict) and rec.get("orca_run") and not rec.get("ended"):
                out[rec["orca_run"]] = dict(p, id=pid, wharf=ship)
    return out


def _topic(title, branch):
    """A step's topic: a plan task's id (its Orca Task title), or a branch's topic for a harness run."""
    t = title if title and not str(title).startswith("claude/") else (branch or title or "")
    return re.sub(r"^claude/(?:[^/]+/)?(?:\d{4}-\d{2}-\d{2}-)?", "", str(t))


def _repo_of(path):
    gd = _git(path, "rev-parse", "--path-format=absolute", "--git-common-dir") if path else None
    return str(Path(gd.strip()).parent) if gd and gd.strip() else None


def _owner_of(wt):
    """The worktree's lock (<git dir>/claude/owner.json), as facts() reads it for a run record."""
    gd = _git(wt, "rev-parse", "--absolute-git-dir") if wt else None
    try:
        d = json.loads((Path(gd.strip()) / "claude" / "owner.json").read_text()) if gd else None
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def judge_orca(host, live_states, live_ids, asked, now, recs=None, read=None):
    """(stalls, unsure, runs, notes) of this Mac's Orca workers (the block above). `live_states` is
    {session id: state} of this Mac's live Claude Code sessions, `live_ids` every live session on
    both Macs (a plan's skipper may be on the build box), `asked` ask poll's open D-items by (repo,
    branch), `read` the adapter whose tasks()/coordinator()/questions()/times() are called (tests
    pass one), `recs` the list (else read)."""
    stalls, unsure, runs, notes = [], [], [], []
    if recs is None:
        recs, note = orca_records()
        if note:
            notes.append(note)
    owned = plan_runs()
    if not recs and not owned:
        return stalls, unsure, runs, notes
    ad = read or orca_adapter()
    ctx = __import__("types").SimpleNamespace(machine=host, warn=lambda m: notes.append(m[:200]))
    by_run = {}
    for r in recs:
        run = (r.get("native") or {}).get("run")
        if run:
            by_run.setdefault(run, []).append(r)
    # Orca keeps every Dispatch it ever ran: a Run no plan owns is read only while one of its
    # Dispatches could still be a stall — its worktree there, not stopped (calls grow with history)
    live_runs = {run for run, rs in by_run.items() if any(r.get("branch") and r.get("state") != "canceled" for r in rs)}
    asked_runs, unread_runs = sorted(live_runs | set(owned)), 0
    for run in asked_runs:
        tasks = ad.tasks(ctx, run)
        if tasks is None:
            notes.append("orca: task-list --run %s unread: its workers are not judged this tick" % run)
            unread_runs += 1
            if unread_runs == len(asked_runs):   # the last asked, and none answered: what the dead-man's count reads (S13a)
                notes.append("orca: no Run's task-list answered (%d asked)" % unread_runs)
            continue
        tmap = {t.get("id"): t for t in tasks}
        plan = owned.get(run) or {}
        pid, sk = plan.get("id"), plan.get("manager") or {}
        to = "skipper" if sk.get("session") and sk["session"] in live_ids else "owner"
        road = {"plan": pid, "manager": sk.get("session"), "manager_host": sk.get("host"),
                "manager_account": sk.get("account"), "plan_space": plan.get("space")}

        def ours(r):
            t = tmap.get((r.get("native") or {}).get("task"))
            return bool(t) and bool(pid or (r.get("branch") and t.get("task_title") == r.get("branch")))

        mine = [r for r in by_run.get(run, []) if ours(r)]
        if not mine and not pid:
            continue   # not ours (the block above): no coordinator, no mailbox read
        latest = {}
        for r in mine:   # Orca lists newest first: the first seen per Task is its newest attempt
            t = tmap[(r.get("native") or {}).get("task")]
            latest.setdefault(t["id"], r)
            runs.append({"host": host, "run": r.get("session_id"), "repo": repo_name(_repo_of(r.get("cwd"))),
                         "topic": _topic(t.get("task_title"), r.get("branch")), "branch": r.get("branch"),
                         "brief_blob": "orca:" + t["id"], "started": _num(r.get("started_at"))})
        for tid, r in sorted(latest.items()):
            t, native = tmap[tid], r.get("native") or {}
            if t.get("status") == "completed" or not r.get("branch") or not r.get("cwd"):
                continue   # done, or its worktree is gone (launched, cleaned)
            repo = _repo_of(r["cwd"])
            topic = _topic(t.get("task_title"), r.get("branch"))
            did = r.get("session_id")
            st = dict(road, repo=repo, topic=topic, branch=r.get("branch"), session=native.get("agent_session") or did,
                      started=r.get("started_at"), depth=0, brief_blob="orca:" + tid, wt=r.get("cwd"),
                      model=r.get("model"), effort=r.get("effort"))
            nxt = native.get("next_action")
            ev = ["orca %s (run %s, task %s)" % (did, run, tid), "Orca's next: %s" % (nxt or "nothing named"),
                  "Orca: dispatch %s, liveness %s, Task %s" % (native.get("dispatch_status") or "?",
                                                               native.get("liveness") or "?", t.get("status") or "?")]
            kw = {"harness": "orca", "orca_dispatch": did, "orca_run": run, "orca_task": tid, "next_action": nxt}
            state = r.get("state")   # the registry's already, where the worker's claude is in it (D2-B)
            if state not in ("input-required", "failed"):
                continue   # working, submitted, idle: A4 (live); canceled: a stop someone asked for
            kw["tip"] = (_git(r["cwd"], "rev-parse", "--verify", "HEAD^{commit}") or "").strip() or None
            when = ad.times(ctx, did)
            since = when.get("ended") or when.get("updated") or r.get("updated_at") or when.get("started") or r.get("started_at")
            if state == "input-required":
                att = r.get("attention") or {}
                stalls.append(_stall("S6", host, st, did, "live: waiting", ev + ["waits: %s" % (
                    att.get("message") or att.get("kind") or "input")], now, since, raise_to=to, lived=True, **kw))
                continue
            said = " ".join(str(x or "") for x in (native.get("end_reason"), native.get("stage"), when.get("reason"))).lower()
            exited = "process_exited" in said
            kw["owner"] = _owner_of(r["cwd"])
            # Orca's own rules (its 1.4.225 source): a worker's exit fails its Dispatch (stage
            # process_exited) and puts the Task back to ready; the third failure in a row is
            # circuit_broken and fails the Task. A plain start takes a ready Task, --retry-of a failed one.
            if native.get("dispatch_status") == "circuit_broken" or "circuit" in said:
                why = "Orca's breaker: three failures in a row (R4) — raised, never retried"
            elif ad.foreign_terminal(native):
                why = "ran in a terminal Orca did not launch (a picked login): a retry would run on Orca's login — raised"
            elif plan.get("wharf"):
                why = "a wharf ship's worker (%s): wharf counts its own starts — raised, never retried here" % plan["wharf"]
            elif exited and t.get("status") in ("ready", "failed", "blocked") and "worker_done" not in said:
                stalls.append(_stall("S1", host, st, did, "exited, no worker_done", ev, now, since, **kw))
                continue
            elif t.get("status") == "failed":
                why = "its Task failed with no process exit: a reported failure, or failed by hand"
            else:
                why = "failed, not proven gone (Task %s, %s)" % (t.get("status") or "?", said.strip()[:60] or "no reason")
            stalls.append(_stall("S1", host, st, did, why, ev, now, since, action="raise", raise_to=to, **kw))
        coord = ad.coordinator(ctx, run)
        qs = ad.questions(ctx, run, coord) if coord else None
        if qs is None:
            if coord is None:
                notes.append("orca: run %s names no coordinator: its questions are unread" % run)
            qs = []
        recs_by_did = {r.get("session_id"): r for r in by_run.get(run, [])}
        for q in qs:
            r = recs_by_did.get(q.get("dispatch"))
            t = tmap.get(((r or {}).get("native") or {}).get("task")) or {}
            # --peek never consumes: a question is live only while its sender is its Task's newest,
            # unfinished attempt; one from a finished or superseded attempt is history
            if not r or not ours(r) or t.get("status") == "completed" or latest.get(t.get("id")) is not r:
                continue
            repo = _repo_of(r.get("cwd"))
            if (repo_name(repo), r.get("branch")) in asked:
                continue   # its D-item is an open ask already (asks N), not a second card
            topic = _topic(t.get("task_title"), r.get("branch"))
            m = DOC_ITEM_RE.search(str(q.get("text") or ""))
            doc = None
            if m and r.get("cwd"):
                base = os.path.realpath(r["cwd"])
                d = os.path.realpath(os.path.join(base, os.path.expanduser(m.group("doc"))))
                doc = d if d.startswith(base + os.sep) and os.path.isfile(d) else None   # the worker's own worktree only
            st = dict(road, repo=repo, topic=topic, branch=r.get("branch"), wt=r.get("cwd"), started=q.get("since"),
                      session=(r.get("native") or {}).get("agent_session") or q.get("dispatch"))
            guarded = repo_name(repo) in GUARDED
            ev = ["orca question %s from %s" % (q["id"], q.get("dispatch") or "?"),
                  "guarded — open it" if guarded else "asks: %s" % _last_line(str(q.get("text") or "")),
                  "answer: orca orchestration reply --id %s --body …" % q["id"]]
            kw = {"key": [host, run, q["id"]], "key_kind": "question", "harness": "orca", "orca_dispatch": q.get("dispatch"),
                  "orca_run": run, "orca_task": t.get("id"), "orca_message": q["id"], "raise_to": to}
            if doc and pid and to == "skipper":   # a relay needs a ship's skipper to hear it
                stalls.append(_stall("S6", host, st, q["id"], "question: %s %s" % (m.group("doc"), m.group("item")), ev, now,
                                     q.get("since"), action="relay", relay={"doc": doc, "item": m.group("item"), "task": topic},
                                     **kw))
            else:
                rule = "question: %s %s, no skipper to relay to" % (m.group("doc"), m.group("item")) if doc else "question in the Run's mailbox"
                stalls.append(_stall("S6", host, st, q["id"], rule, ev, now, q.get("since"), **kw))
        if not pid or plan.get("wharf"):
            continue
        done = {t.get("id"): t.get("completed") for t in tasks if t.get("status") == "completed"}
        for t in ad.tasks(ctx, run, ready=True) or []:
            if t.get("id") in latest:
                continue   # a Task Orca reopened after its worker exited: the S1 above is its card
            deps = [str(d) for d in t.get("deps") or []]
            quiet_since = max([t.get("created") or 0] + [done.get(d) or 0 for d in deps])
            if not deps or now - quiet_since < S7_QUIET:
                continue   # a first step is the skipper's own to start, as in judge_plans()
            title = str(t.get("task_title") or t.get("id"))
            ev = ["orca task %s ready in run %s (plan %s)" % (t.get("id"), run, pid), "deps done: %s" % ", ".join(deps),
                  "quiet %s" % _ago(quiet_since, now)]
            s = _stall("S7", host, dict(road, repo=plan.get("repo"), topic=title), None, "ready, nobody started it",
                       ev, now, quiet_since, raise_to=to, key=[host, pid, title], key_kind="task", task=title,
                       harness="orca", orca_run=run, orca_task=t.get("id"))
            s["guarded"] = helmlib._guarded_repo(plan.get("repo"))
            stalls.append(s)
    return stalls, unsure, runs, notes


# ---------------------------------------------------------------------------- Codex
#
# A harness Codex run (`harness run --harness codex`: codex exec under the codex adapter's wrapper) has no
# run record of dispatch's and no Orca Dispatch: its facts are the wrapper's own record. One that ended
# failed — a timeout, a rate limit, an exit that was not 0, or a wrapper gone with no end — within CODEX_H
# is an S1 card, raised and never retried (a retry is a fresh `harness run`, the brief's to give), unless a
# later run of the same topic in the same directory has started since (vendor-fence, F6 of
# docs/codex-agy-gaps-2026-10-29.md). A stop someone asked for is canceled, never a card.

CODEX_ADAPTER = helmlib.harness_adapter("codex.py")   # wharf-runs'; None: no Codex read
CODEX_H = 24


def codex_adapter():
    if not CODEX_ADAPTER:
        return None
    loader = SourceFileLoader("codex_adapter_for_stalls", str(CODEX_ADAPTER))
    mod = module_from_spec(spec_from_loader(loader.name, loader))
    loader.exec_module(mod)
    return mod


def judge_codex(host, now, read=None):
    """(stalls, notes) of this Mac's harness Codex runs (the block above). READ: the adapter (tests)."""
    try:
        ad = read or codex_adapter()
    except Exception as e:   # noqa: BLE001 — a reader that cannot load costs its cards, never the judge
        return [], ["codex: the adapter did not load (%s)" % e.__class__.__name__]
    if ad is None:
        return [], []
    ctx = __import__("types").SimpleNamespace(machine=host, warn=lambda m: None)
    recs = [(p, r, ad._run_record(ctx, p, r)) for p, r in ad._records()]
    stalls = []
    for path, raw, rec in recs:
        native = rec.get("native") or {}
        if rec.get("state") != "failed":
            continue
        since = _num(raw.get("ended")) or _num(raw.get("updated")) or _num(raw.get("started"))
        if not since or now - since > CODEX_H * 3600:
            continue
        later = [r for _, x, r in recs if x is not raw and (x.get("name") == raw.get("name")) and x.get("cwd") == raw.get("cwd")
                 and (_num(x.get("started")) or 0) > (_num(raw.get("started")) or 0)]
        if later:
            continue   # run again since: the later run is the one to judge
        why = native.get("end_reason") or "failed"
        st = {"repo": raw.get("repo") or raw.get("cwd"), "topic": raw.get("name"), "branch": raw.get("branch"),
              "started": raw.get("started"), "session": rec.get("session_id")}
        ev = ["codex run %s (%s)" % (raw.get("run"), os.path.basename(path)), "end: %s" % why,
              "error: %s" % (raw.get("error") or "none recorded"), "log: %s" % raw.get("log")]
        rule = ("rate limited" if raw.get("rate_limited") else "timed out" if raw.get("timed_out")
                else "gone, no end recorded" if not raw.get("ended") else "exited %s" % raw.get("exit"))
        stalls.append(_stall("S1", host, st, raw.get("run"), "codex run: " + rule, ev, now, since, action="raise",
                             key=[host, "codex", raw.get("run")], key_kind="codex", harness="codex",
                             codex_run=raw.get("run")))
    return stalls, []


# ---------------------------------------------------------------------------- all of it

TITLES = {"S1": "gone %s", "S2": "next step refused by the run cap", "S3": "ended at max lifetime",
          "S4": "launch stopped by the network, sleep, a usage limit or the lifetime cap", "S5": "launch stopped", "S6": "waiting on the owner",
          "S7": "ready, nobody started it", WONT_START: "(%d failed starts in a row)", CANARY_DEAD: "(the canary fails)"}


def judge_skippers(host, now, notes=None):
    """skipper-resilience S5: a scope whose last three skipper starts failed (bin/skipperlib.py's starts
    log) is one stall of the class `skipper won't start`, raised: the tick starts no fourth, and the
    yard keeps holding its ships, driving their steps while nobody answers their questions. A host
    with no starts log has none; a skipperlib that will not load, or a read that fails, costs this class
    only — and says so in NOTES (the judge's notes), never silently."""
    try:
        import skipperlib
        found = skipperlib.wont_start_stalls(host)
    except Exception as e:   # noqa: BLE001 — the class is S5's; the judge's other classes never wait on it
        if notes is not None:
            notes.append("stalls: the `%s` class not judged (%s: %s)" % (WONT_START, e.__class__.__name__, str(e)[:160]))
        return []
    out = []
    for scope, fails, info in found:
        last = fails[0]
        ev = ["%s %s: %s" % (time.strftime("%m-%d %H:%M", time.localtime(float(f.get("t") or 0))), f.get("event"),
                             f.get("why") or "?") for f in fails[:3]]
        # the scope's anchor as the card's repo; a guarded or confidential scope's card is guarded —
        # its failure text names repo keys, login labels and paths (the board's K6 scrub keeps the column)
        s = _stall(WONT_START, host, {"topic": "skipper · %s" % scope, "repo": info.get("anchor")}, None,
                   "%d failed starts in a row, the last: %s — the yard keeps holding; `helm skipper --start %s` from a "
                   "shell on %s tries again once it is fixed" % (len(fails), last.get("why") or "?", scope, host),
                   ev, now, float(last.get("t") or now), key=[host, "skipper", scope], key_kind="skipper",
                   fails=len(fails))
        s["guarded"] = bool(s.get("guarded") or info.get("guarded"))
        out.append(s)
    return out


def canary_argv():
    """argv of `clock canary check --json`, or None when it is not read: STALLS_CANARY=0 (or off), the Orca read
    off with no stand-in named (the tests that are not about it: never the real app), or wharf-runs' clock not
    installed. STALLS_CANARY=<command> stands in for it."""
    v = os.environ.get("STALLS_CANARY")
    if v is not None and v.strip() not in ("1", "on"):   # 1 or on: the default read, never a command named `1`
        return None if v.strip() in ("", "0", "off") else shlex.split(v)
    if not orca_on():
        return None
    clock = helmlib.peer("clock")
    return [str(clock), "canary", "check", "--json"] if clock else None


def canary_guarded(key):
    """True when a canary beat's key names a login (`path@login`) that a confidential scope runs on, or the
    registry cannot say: its card and issue then carry the class and host alone (K6), as a skipper's do."""
    login = key.split("@", 1)[1] if "@" in key else None
    if not login:
        return False
    try:
        c = helmlib._common()
        if c.registry_unreadable():
            return True
        return any(isinstance(s, dict) and s.get("login") == login for s in c.confidential_scopes().values())
    except Exception:   # noqa: BLE001 — cannot tell: guarded
        return True


def brake_ended_within(now, span):
    """The end of the studio brake's last window when it is under `span` seconds before now, else None
    (helmlib.brake_windows: written where the tick records the brake; no record, no grace)."""
    try:
        ends = [float(e) for _, e in helmlib.brake_windows(now)]
    except Exception:   # noqa: BLE001 — an unreadable record is no brake, as everywhere else
        return None
    end = max(ends) if ends else None
    return end if end is not None and 0 <= now - end < span else None


def judge_canary(host, now, notes=None, held=None, dead=None):
    """(stalls, read): the class `start path dead` (orca-launcher S7, docs/orca-launcher-2026-10-24.md G2): one
    raised stall per canary beat `clock canary check` fails — a beat outside its window, an automation that
    never beat, a fired one-shot that beat nothing, a run that reached no first turn — keyed [host, "canary", key].
    This Mac's own check only: the canary reads this Mac's Orca and beat files, so no peer is asked and the
    laptop is no dependency. `read` is False when the check was not read this pass (off, not installed, the
    studio brake, no answer, no JSON, or an Orca it could not read itself): the stall road then closes no
    issue on an absence, and a failure that did read still raises. A read that fails costs this class
    only and says so in NOTES, never silently."""
    argv = canary_argv()
    if not argv:
        return [], False
    if held:
        if notes is not None:
            notes.append("canary: not read — the studio brake holds (%s)" % held)
        return [], False
    if dead:   # Orca did not answer this pass: the check would spend CANARY_TIMEOUT on the same dead app
        if notes is not None:
            notes.append("canary: not read — Orca did not answer this pass (%s)" % dead)
        return [], False
    # the brake froze Orca serve, so no beat fired under it: a beat's window starts again at its end
    braked = brake_ended_within(now, CANARY_BRAKE_GRACE)
    if braked is not None:
        if notes is not None:
            notes.append("canary: not judged — the studio brake ended %d min ago, under a beat's window" % ((now - braked) // 60))
        return [], False

    def failed(why):
        if notes is not None:
            notes.append("canary: the `%s` class not judged (%s)" % (CANARY_DEAD, why))
        return [], False

    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=CANARY_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        return failed("clock canary check did not answer: %s" % e.__class__.__name__)
    try:
        d = json.loads(r.stdout or "")
        found = [f for f in d["findings"] if isinstance(f, dict)]
    except (ValueError, KeyError, TypeError):
        return failed("clock canary check printed no findings (exit %d)" % r.returncode)
    read = r.returncode in (0, 1)
    if not read and notes is not None:
        notes.append("canary: clock canary check exit %d — its failures are raised, an absence is not read" % r.returncode)
    # its own note when it could not read this Mac's Orca: the beats were judged, the automations were not
    if any(str(f.get("level")) == "NOTE" and "Orca not read" in str(f.get("text")) for f in found):
        read = False
    keys = {}
    for f in found:
        if str(f.get("level")) != "FAIL":
            continue
        m = CANARY_KEY_RE.match(str(f.get("text") or ""))
        keys.setdefault(m.group(1) if m else "?", []).append((m.group(2) if m else str(f.get("text")))[:240])
    out = []
    for key, whys in sorted(keys.items()):
        # the rule is fixed words (the minutes in a finding move every pass); the card's evidence carries the finding.
        # `run` is the episode: a hash of the finding less its moving minutes (a stale beat's names its last beat), so a beat
        # that fails again after it cleared is a new instance and waits ESCALATE_AFTER again, as its first did
        s = _stall(CANARY_DEAD, host, {"topic": "canary %s" % key}, "episode " + hashlib.sha1(CANARY_AGO_RE.sub("", whys[0]).encode()).hexdigest()[:10],
                   "its canary check fails, so a start on that path may reach no first turn (`clock canary check` on %s says why)" % host,
                   [w[:TEXT_LINE] for w in whys[:2]], now, None,
                   key=[host, "canary", key], key_kind="canary", beat=key)
        s["guarded"] = bool(s.get("guarded") or canary_guarded(key))
        out.append(s)
    return out, read


def title(s, now):
    what = TITLES[s["class"]]
    if s["class"] == "S1" and s.get("harness") in ("orca", "codex") and s["action"] == "raise":
        what = "failed %s ago" % _ago(s.get("since"), now)
    elif s["class"] == "S1" and s.get("harness") == "agy" and (s.get("rule") or "").startswith("agy build ended"):
        # an agy build that ended hands its edits over; it is not a dead run (round 3's item 3). Gone without an end keeps "gone"
        what = "ended %s ago, its edits wait" % _ago(s.get("since"), now)
    elif s["class"] == "S1":
        what = "usage limit; its process still live" if s.get("live") and s.get("limit") else what % _ago(s.get("since"), now)
    elif s["class"] == "S4" and (s.get("rule") or "").startswith("session quit by itself"):
        what = "launch's session quit by itself while still at work"
    elif s["class"] == "S5" and s.get("key_kind") == "step" and s.get("rule") == "login":
        # a build step's sign-out not put back (signout-midrun-edges d): no launch, no gate; the login named unless guarded
        what = "its login %swas signed out; sign it in" % ("%s " % s["login"] if s.get("login") and not s.get("guarded") else "")
    elif s["class"] == "S5":   # a done-road stall ran no launch (lander-done-builds), so it names no gate
        what = "completed build, its finish never started" if s.get("lander_road") == "done" else what + " at %s" % (s.get("gate") or "?")
    elif s["class"] == "S6" and s.get("limit") and (s.get("rule") or "").endswith(OUTSIDE_RECOVERY):
        # a per-model or bare limit: no login has room for it, so it is the owner's, never "waiting on the owner" bare
        what = "usage limit outside dispatch's recovery (a per-model or bare limit)%s" % (
            "; its process still live" if s.get("live") else "")
    elif s["class"] == "S6" and (s.get("rule") or "").startswith("live: tool_use"):
        # first: this rule carries the hung call's text, which may hold RELAYED or hand-over
        what = "unanswered tool_use: %s" % (
            "%s (%s)" % (s.get("tool") or "?", (s.get("call") or "")[:80])
            if s.get("call") and not s.get("guarded") else (s.get("tool") or "?"))
    elif s["class"] == "S6" and "typed skipper deaf" in (s.get("rule") or "") and any(
            w in s.get("rule") for w in ("its move found no road", "moved to a skipper since gone", "unanswered there too")):
        # first: the ask already moved (D1-B), so the scope's skipper is the one gone or silent, not the typed session
        what = "a moved ask's skipper is gone or silent"
    elif s["class"] == "S6" and "typed skipper deaf" in (s.get("rule") or ""):
        what = "relayed to a typed skipper that sits idle"
    elif s["class"] == "S6" and "RELAYED" in (s.get("rule") or ""):
        what = "relayed to a skipper that is gone"
    elif s["class"] == "S6" and "hand-over" in (s.get("rule") or ""):
        what = "handed over, its launch never started"
    elif s["class"] == "S6" and s.get("key_kind") == "question":
        what = "an Orca worker asks"
    elif s["class"] == "S6" and s.get("key_kind") == "queue":
        what = "queued, %s" % (s.get("rule") or "no host takes it")
    elif s["class"] == "S6" and s.get("key_kind") == "queue-account":
        what = "queued on %s (cooling down)" % ("a login" if s.get("guarded") else (s.get("account") or "a login"))
    elif s["class"] == "S6" and s.get("key_kind") == "builder-starved":
        what = "drawn in 24h, no turn started (%s)" % s["last_why"]
    elif s["class"] == WONT_START:
        what = what % (s.get("fails") or 0)
    return "%s · %s %s" % (s.get("topic") or s.get("branch") or "?", s["class"], what)


def column(s, now=None):
    """The board's column: Blocked for a class the tick acts on (A1/A2) or a raise to a live
    skipper, the owner's column (helmlib.columns()) for every other raise (chain-manager E1). A live limit stop
    (action `wait`) is the machine's while dispatch has it, the owner's once live_limit would raise it."""
    if s["action"] == "wait" and s.get("live") and s.get("limit"):
        return "Blocked" if live_limit(s, time.time() if now is None else now)["action"] == "wait" else helmlib.columns()[0]
    if s["action"] in ("retry", "start", "relaunch", "relay", "road") or s.get("raise_to") in RAISE_TO_SKIPPER:
        return "Blocked"
    if s.get("lander_road") == "unblocked":
        # never-block S2: the stop recorded the owner's one move (answer the item) and waits on it, so the
        # owner's column lists it; the tick restarts it on the pass that reads the move made (the finish review's
        # round 1, the landing's pick A: in Blocked no card ever came for it)
        return helmlib.columns()[0]
    if s.get("lander_road") and roads_here():
        # a stop the tick roads here (stuck-ships S3) is the machine's while it moves: Blocked on the board, which reads
        # this judge, though its action stays `raise` for a Mac that roads nothing (the S3 fix round's round 2)
        return "Blocked"
    return helmlib.columns()[0]


def roads_here():
    """True when helm's tick on this Mac roads lander stops now (lander_tick.live with the tick's own mode); False when
    that does not read, so a stop is the owner's as before."""
    try:
        import lander_tick
        import stalls_tick
        return bool(lander_tick.live(stalls_tick.mode()[0], stalls_tick.LANDER_ROADS)[0])
    except Exception:   # noqa: BLE001 — a board render never fails on it
        return False


def judge(peer=True, live_call=True, orca_held=None):
    """{"stalls", "unsure", "notes", "as_of", "hosts"} over both Macs. `orca_held` is the studio brake's
    reason (helmlib.brake_refusal, skipper-resilience S11): the brake freezes Orca serve's tree, so a
    read of Orca would spend ORCA_TIMEOUT against a frozen serve and read nothing — none is made, and the card says so."""
    now = time.time()
    me = helmlib.host()
    rc = _load_bin("dispatch-rc")
    ad = adapter()
    if not rc or not ad:
        # wharf-runs is the runs' module (dispatch-rc reads them, its adapter reads a transcript):
        # without it there is no run to stall, which is said, never a traceback (G-guard, B12)
        return {"as_of": now, "host": me, "hosts": [], "stalls": [], "unsure": [],
                "notes": ["stalls: wharf-runs not installed (dispatch-rc, its harness adapter) — no runs to judge"], "runs": [], "ends": [],
                # nothing was read: the stall road closes no issue on this pass's absences
                "unread": {"hosts": [], "launches": True, "orca": True, "skippers": True, "canary": True, "queue": True, "builders": True},
                # counted only while the Orca read is on: STALLS_ORCA=0 reads no Orca, so none went unread
                "orca_dead": orca_dead(["orca: no reader"]) if orca_on() else None}
    views, notes = {me: local_view(rc, ad)}, []
    if peer:
        far = sorted(peers().items())
        source = probe_source(rc) if far else ""
        with ThreadPoolExecutor(max_workers=8) as pool:   # one ssh each, side by side: a slow host holds up no other
            answers = list(pool.map(lambda p: read_peer(p[0], p[1], source), far))
        for (h, _), (v, note) in zip(far, answers):
            notes.append(note)
            if v:
                for n, st in list((v.get("raw") or {}).items()):
                    v["raw"][n] = rc.typed(st)
                views[h] = v
    all_records = [(h, n, st) for h, v in views.items() for n, st in (v.get("raw") or {}).items() if isinstance(st, dict)]
    live_ids = {x["session_id"] for v in views.values() for x in v.get("live") or []}
    asked = poll_asks()
    global LAST_QUEUE_READ
    queued, queued_runs = QueueRead(), []
    LAST_QUEUE_READ = queued   # the tick's decide() reuses this pass's reader: one queue fetch per tick, not two
    for i, n in enumerate(notes):
        m = re.match(r"^(\S+): unreachable", n)
        w = asleep(m.group(1), queued, now) if m else None
        if w:
            notes[i] = "%s: %s — %s" % (m.group(1), w, n[len(m.group(1)) + 2:])
    # a launch running now (a finish-* record not ended, alive on its host): autofinish's, not a stall
    live_branches = {(repo_name(st.get("repo")), st.get("branch")) for h, n, st in all_records
                     if launching(st.get("topic")) and not st.get("ended") and (views[h]["records"].get(n) or {}).get("alive")}

    def live_count(st):
        if not live_call or not st.get("repo"):
            return "not read"
        try:
            r = subprocess.run([str(helmlib.peer("dispatch-rc")), "live", "--no-reap", st["repo"], st.get("topic") or ""],
                               capture_output=True, text=True, timeout=60)
            return r.stdout.strip() or "?"
        except (OSError, subprocess.TimeoutExpired):
            return "?"

    stalls, unsure, skipped_runs = [], [], []
    gh_state, top_cache = {"calls": 0, "down": False}, {}
    # every store read is judged, a yard's too: the board shows its stalls; only the tick's acting is
    # left to the yard's own tick (stalls_tick, by `self_judging` below) — S8
    for h, v in views.items():
        s, u = judge_runs(h, v, all_records, live_ids, asked, now, live_count if h == me else None,
                          read=set(views) | set(peers()) if peer else None, queued=queued, queued_out=queued_runs,
                          skipped_out=skipped_runs, gh_state=gh_state, top_cache=top_cache)
        stalls += s
        unsure += u
    # what this pass could not read, by source: the stall road closes no issue on an absence it cannot vouch for
    unread = {"hosts": sorted(set(peers()) - set(views)) if peer else [], "launches": False, "orca": False,
              "skippers": False, "canary": False, "queue": False}
    launch_held = []
    s, n = judge_launches(me, live_branches, now, asked, queued=queued, queued_out=queued_runs, held_out=launch_held)
    stalls += s + (done := __import__("stalls_done").judge(globals(), me, live_branches, now, asked, queued, live_ids))[0]
    notes += (n := n + done[1])
    # an informational note (a stop another host's tick roads) is no gap: only what did not read keeps issues open
    unread["launches"] = any(not str(x).startswith(INFO_NOTE) for x in n)
    orca_runs, dead = [], None
    if orca_on() and orca_held:
        # the studio brake freezes Orca serve's tree: a read would spend ORCA_TIMEOUT and read nothing (S11)
        notes.append("orca: not read — the studio brake holds (%s)" % orca_held)
        unread["orca"] = True   # an absence says nothing: the stall road closes no issue on it
    elif orca_on():   # Orca runs on this Mac only (design F6, F8): the build box's workers wait for B11
        live_states = {x["session_id"]: x.get("state") for x in views[me].get("live") or []}
        try:
            s, u, orca_runs, n = judge_orca(me, live_states, live_ids, asked, now)
        except Exception as e:   # noqa: BLE001 — Orca's shapes are partly unprobed: its failure costs its cards, never the judge
            s, u, orca_runs, n = [], [], [], ["orca: the judge failed (%s: %s)" % (e.__class__.__name__, str(e)[:160])]
        stalls += s
        unsure += u
        notes += n
        unread["orca"] = bool(n)
        dead = orca_dead(n)   # what the dead-man's count counts and names (S13a): a warning Orca answered with is not it
    stalls += judge_plans(me, live_ids, all_records, now)
    stalls += judge_after_cards(me, now, queued)   # S9: a queued step whose --after predecessor will not land
    stalls += judge_queue_accounts(me, queued, now)   # stuck-ships S2: a queued step bound to a cooling-down login
    builder_notes = len(notes)
    stalls += judge_builder(_load_bin, _stall, views, queued, now, notes, gaps=sorted(set(peers()) - set(views)), queue_unread=_queue_unread)
    stalls += judge_stuck_cards(me, now, queued, unread)   # a queued step no host takes, carded by the sweep (2026-11-19)
    unread["queue"] = bool(unread.get("queue")) or _queue_unread(queued)
    unread["builders"] = (len(notes) > builder_notes or bool(unread["hosts"]) or unread["queue"]
                          or any((v.get("builder") or {}).get("unread") for v in views.values()))
    s, n = judge_codex(me, now)
    stalls += s
    notes += n
    k = len(notes)
    stalls += judge_skippers(me, now, notes)
    unread["skippers"] = len(notes) > k
    s, canary_read = judge_canary(me, now, notes, orca_held, dead)
    stalls += s
    unread["canary"] = not canary_read
    for x in stalls:
        live_limit_raised(x, now)
        x["title"] = title(x, now)
        x["column"] = column(x, now)
    for x in unsure:
        x["title"] = "%s · unsure: %s" % (x.get("topic") or "?", x["rule"])
    order = {c: i for i, c in enumerate(("S1", "S2", "S4", "S3", "S5", "S6", "S7", WONT_START, CANARY_DEAD))}
    stalls.sort(key=lambda x: (order[x["class"]], -(x.get("since") or 0)))
    # every record, light: B3 matches a retry to the run it started by (repo, topic, brief blob,
    # started after the retry) — the launch review's "the retry died", which `run:` cannot carry
    runs = [{"host": h, "run": n, "repo": repo_name(st.get("repo")), "topic": st.get("topic"),
             "branch": st.get("branch"), "brief_blob": st.get("brief_blob"), "started": _num(st.get("started"))}
            for h, n, st in all_records] + orca_runs
    # skipper-modes S5: what the board cards beside the stalls — WAITING sessions on every Mac, and a
    # peer's permission prompts (this Mac's are the board's own registry read)
    waiting = [dict(w, host=h) for h, v in views.items() for w in v.get("waiting") or []]
    prompts = [dict(x, host=h) for h, v in views.items() if h != me for x in v.get("live") or []
               if x.get("state") == "input-required"]
    # every live session on either Mac with its branch: the board's WIP PR held by a session is a Running
    # card, an idle one a count (board-cleanup S1)
    live = [dict(x, host=h) for h, v in views.items() for x in v.get("live") or []]
    own, torn = self_judging()
    # the queue's cards: a run that queued its step and ended, waiting on the queue, not a stall (S3)
    for x in queued_runs:
        notes.append("queued: %s on %s — %s (%s); not a stall (dispatch --queue)" % (x.get("topic"), x["host"], x.get("branch"), x["why"]))
    for x in skipped_runs:
        notes.append(helmlib.stall_skip_note(x))
    if queued.bad:
        notes.append("queue: unreadable (%s) — every run on the queue's closing line whose branch the unread store may hold counts as queued" % queued.bad)
    ends = run_ends(views, stalls, unsure, asked, queued_runs, now, all_records, skipped_runs=skipped_runs)
    return {"as_of": now, "host": me, "hosts": sorted(views), "stalls": stalls, "unsure": unsure, "notes": notes,
            "main_red": [r for v in views.values() for r in v.get("main_red") or []],
            "runs": runs, "ends": ends, "waiting": waiting, "prompts": prompts, "live": live, "unread": unread, "orca_dead": dead,
            "self_judging": sorted(own), "registry_torn": torn, "queued": queued_runs, "skipped": skipped_runs,
            # the landings this pass holds with no stall: one live on a host, or one judge_launches holds on purpose
            "launch_held": sorted({tuple(x) for x in launch_held} | set(live_branches), key=lambda x: (str(x[0]), str(x[1])))}


JUDGED_KEPT_S = 600   # how old the tick's judgment may be for the board's pass in the same poll to take it
# the poll (helm's `ask poll`) starts the tick and the board as its own children: the parent's pid names the poll, so
# a board pass never takes the judgment of an earlier poll whose tick ran while this poll's was killed or skipped


def _judged_path():
    # the board's own cache folder (helm_render.cache_root's rule): the board reads it, the tick writes it
    return Path(os.environ.get("PLAN_CACHE_DIR") or Path(os.environ.get("HOME") or Path.home()) / "Library/Caches/plan") \
        / "stalls-judged.json"


def keep_judged(res, peer):
    """The tick's judgment kept for the board's pass a minute later in the same ask poll (issue [board-pass-load]: both
    judged every run of the fleet, 60 to 90 s each, and at load 20 the board's 240 s ran out). Written whole and before
    the tick narrows it (acted_elsewhere), as the board's own judge would return it: a stall the tick acts on keeps its
    card until the next poll's judgment, the price of judging once a poll. A judgment that will not encode is not kept,
    and an earlier one it would have replaced is removed: the board judges itself. Returns RES."""
    p = _judged_path()
    try:
        text = json.dumps({"at": time.time(), "host": helmlib.host(), "peer": bool(peer), "poll": os.getppid(),
                           "res": res}, sort_keys=True)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".%d.tmp" % os.getpid())
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(p)
    except (OSError, TypeError, ValueError):
        try:
            p.unlink()
        except OSError:
            pass
    return res


def kept_judged(peer, max_age=JUDGED_KEPT_S):
    """The tick's judgment on this host, by this process's poll (the same parent), judged with the same `peer` and
    under MAX_AGE seconds old, or None."""
    try:
        rec = json.loads(_judged_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(rec, dict) or not isinstance(rec.get("res"), dict) or rec.get("host") != helmlib.host() \
            or rec.get("peer") is not bool(peer) or rec.get("poll") != os.getppid():
        return None
    at = rec.get("at")
    if isinstance(at, bool) or not isinstance(at, (int, float)) or not 0 <= time.time() - at < max_age:
        return None
    return rec["res"]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="stalls.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-peer", action="store_true", help="this Mac's records only (no ssh)")
    a = ap.parse_args(argv)
    res = judge(peer=not a.no_peer, orca_held=helmlib.brake_refusal())
    if a.json:
        print(json.dumps(res, ensure_ascii=False, sort_keys=True))
        return 0
    for s in res["stalls"]:
        print("%s %s %s %s — %s; %s" % (s["class"], s["host"], s["repo"], s.get("topic") or s.get("branch"), s["rule"], s["action"]))
    for s in res["unsure"]:
        print("?  %s %s %s — %s" % (s["host"], s["repo"], s.get("topic"), s["rule"]))
    for n in res["notes"]:
        print(n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
