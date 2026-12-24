#!/usr/bin/env python3
"""The tick: what is done about each stall bin/stalls.py finds (orchestration B3;
docs/record/chain-manager-2026-10-11.md section 4 and E3; D4 = C, the owner 2026-10-14, as revised there).

    helm tick [--json]                judge every stall on both Macs, gate it, and act when armed
    helm tick --dry-run [--json]      the same verdicts, printed; nothing called, nothing written
    helm tick --arm [--by WHO] | --disarm | --status

What it may do (A1/A2), everything else raised (A3, a card and a line, nothing called):
    S1   a build step gone without an end: re-dispatched fresh from its brief with a note; a live login-window
         limit stop is waited on, never retried (dispatch ends it): raised LIVE_LIMIT_WAIT after the stop
    S3   a run cut at its max lifetime: retried as S1 is (issue loop S13, docs/issue-loop-2026-11-21/settled.md
         "the tick's retry, as for a run gone"), while younger than helm/s3-max-age-h (48 h) and unlanded; raised
         when its last reply ended on a closing line or its D-items are open asks; skipped and logged otherwise
    S2   a step whose --next the run cap refused: its next step started once the cap has room
    S4   a launch stopped by the network, sleep, a usage limit or the lifetime cap: `autofinish-run <worktree> --by chain`
         (on a usage limit: `--skip-login <stopped login>`, or `--by lander --road limit` when origin lacks HEAD)
    S1   an Orca step whose worker exited with no worker_done: `harness retry <dispatch>`, which is
         Orca's `worker-start --task --retry-of` with the same placement — the Task's spec is its
         brief, so there is no note; the same two retries, keys and gates (B8)
    S6   an Orca worker's `question` naming `<doc> Dn`: `bin/ask relay <doc> <Dn>` once, with the
         plan's skipper road; after it the stall waits on the answer, which goes back to the worker
         by `orca orchestration reply --id <msg>` (not this tick's; B8)
    S6   a run's RELAYED ask its typed skipper left unanswered 15 min while idle (typed-send's deaf rule,
         stalls.typed_deaf): `bin/ask relay <doc> <Dn>` once, with the road of the scope's skipper live here;
         with none here, `helm skipper --moved` on the scope's yard first (D1-B: the yard's tick starts the
         skipper for the ask), each pass until that skipper is live, then the relay with its road — raised
         when none is live YARD_START_WAIT after the first note (a scoped run's, ships-default S3: SCOPED_RAISE, R16)
    ?    a run the rules cannot tell (stalls.py's `unsure`, action `classify`): `bin/gate classify`
         at site plan.stall answers yes (retry it as S1) or no (raise it). S3, S5, S6 and S7 are
         never classified: their class already says what happens (S3 its retry, a gate, a WAITING
         line, a skipper's next move) — D4's "outside S1, S2 and S4" read as the brief does
    S5   a landing stop of a lander road's class (login, G4, a review stop past its loop), and a ready PR `pr stuck`
         lists: the lander's road (stuck-ships S3, bin/lander_tick.py), where the relaunch gate (autofinish's `armed`
         or `landings`) is on here; there `--dry-run` also runs `pr stuck --dry-run`, which reads GitHub
Two retries per step (D4 = C), keyed as stalls.py keys them: (host, repo, topic, brief blob) for a
step — every checkpoint moves the tip — and (host, branch, tip) for a launch. Backoff BACKOFF: the first
retry 10 min after the stall was first seen once its run ended (a card judged while it lived counts for escalation
only; 0 min on the first try of a usage-limit S4), the second 40 min after the first. Why
those: a stall is restarted fresh, never continued in place (the warm cache is the 5-minute kind
and a cold continuation rewrites it for nothing, the subagent-cache record), so waiting costs no cache;
10 min is two of `ask poll`'s 5-minute ticks, so one misread tick never spends a build step, and a
dead run's watcher and the API blip that stopped it have time to clear; 40 min lets the first
retry get going (its record then supersedes the stall) or fail on its own, and keeps the worst
case — two retries per step at the median $1.85 ($0.033 effective) — at most two starts an hour.

The gates, before any call, first refusal wins (section 4's, with the backoff and the
classifier added; the cheap and permanent ones first, the live reads last):
    armed          ~/.local/state/stalls/armed, written only by `--arm` (refused under
                   CLAUDE_UNATTENDED); the first DRY_AFTER_ARM (3 h) after arming are dry
    queue          a build's branch held by the queue, including parked or landing, or an unread store → wait;
                   the queue owns its retries and its cards, independent of this tick's memory or clocks
    memory         stalls.jsonl: RETRIES performed for a step outside the queue → raised; within the backoff → wait
    depth          the record's depth (B2) under DISPATCH_MAX_DEPTH, the retry's as dispatch counts
                   it; no depth (a run before B2) → raised
    the lock       a build step: hooks/checkpoint.py's held_by_other() rule, as `dispatch --next`
                   uses — any lock on its worktree younger than OWNER_TTL and not handed over
                   refuses, idle or dead (read on the run's own Mac by stalls.py's facts());
                   a launch: autofinish armed (or its landings switch) here, and autofinish-run's own lock_refusal()
    the run cap    a step on this Mac: `dispatch-rc live --no-reap` under dispatch's cap, else wait
    the week       bin/autofinish's week_tight() with cached readings: its verdict "tight" refuses
                   a build step (the week) but never a landing relaunch, as autofinish starts a
                   landing on any week (the owner, 2026-11-17); "none" refuses either (`account pick`
                   found no login with room); only a landing relaunch asks for the finish ceiling, and an uncurated usage-limit S4
                   whose tip is on origin and whose host claims from the fleet queue skips this
                   gate (until a local fallback refuses `no_account`) so a peer with room claims it
    the tools      dispatch and autofinish-run keep every guard of their own; a refusal is a
                   line, never a loop: it moves the backoff, and REFUSALS of them raise the stall —
                   bar a relaunch this Mac's own pick refused (`no_account`), which the week
                   check above then holds without calling the tool
A re-dispatch keeps the run's skipper (the five DISPATCH_MANAGER*/DISPATCH_PLAN* values from its
record), its depth (an S1 or classified re-run passes depth - 1: the same step, dispatch adds
one; S2 passes it as recorded), model, effort, yolo, a bound pin and its priority (prio_of: force too); it
runs where it ran — the laptop's worktree may hold commits its gone session never pushed — so `--on here` here and
`--on <peer> --at @<now+120> --fallback here` for a peer's (never a bare ssh). Since dispatch-queue
S12 `--on` is a preference, and the queue pins the step to that host at the put only when its worktree
there holds what origin lacks (dispatch-queue's held_here): a pin for that one step, never inherited by
the steps after it, which a typed `--pin` would be. A skippered run
gets `helm report --status blocked`, then `running` once its retry's record appears; `failed`
never (helmlib.ENDED would close its asks and let S7 fire on its successors).

The run-end digest (framework overhead S3, bin/digestlib.py): after the decisions, every skippered run this tick
judges that ended is written once to its ship and the board — its outcome, the PR and its state, the check, the
review loop's rounds, what is owed and by whom — and its skipper is hailed only where that is a decision no relay
carried; a clean end wakes nobody. digest_pass(), below.

The tick runs on the laptop and, since skipper-resilience S8, on each scope's yard (bin/ask poll_tick),
each judging its own store; on a yard what it raises also goes out by the stall road — escalations.jsonl
and the notify ladder of its kind, `stall` or `question` (charterer S3; escalate(), below the classifier).

stalls.jsonl (~/Library/Logs/claude-weekly/, the host's own, O_APPEND) is the log and the retry
memory in one: one JSON line per verdict that changed, never per tick (R6) — `{t, host, repo,
branch, tip, topic, class, run, key, key_kind, action, why, …}` with action dry | wait | refused |
raise | retry | started (the retry's record appeared), a refused line `no_account` true when only
this Mac's pick refused — and the classifier's answer, so a stall is
classified once. A retry's record does not exist when its line is written (launchd fires it ~90 s
later): the next tick matches it by (repo, topic, brief blob, started after the line), or reads
its dispatch log from the recorded offset for a FAILED line (a refusal at fire time, not counted).

Stdlib, Python 3.9. STALLS_NOW pins the clock, STALLS_LOG and STALLS_STATE_DIR move the files,
STALLS_DISPATCH, STALLS_AUTOFINISH_RUN, STALLS_HARNESS and STALLS_ASK replace the tools (the tests'); the classifier's
provider is the plan.stall row's (GATE_PLAN_STALL_PROVIDER overrides it, bin/gate).
"""
import contextlib
import datetime
import json
import os
import re
import subprocess
import sys
import time
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import helmlib  # noqa: E402
common = helmlib._common()   # the regatta core (lib/find_core.py); none is an ImportError naming it
import asklib  # noqa: E402
import stalls  # noqa: E402
import lander_tick  # noqa: E402
import road_state  # noqa: E402

HELM = HERE.parent / "libexec" / "helm"   # off PATH (C1), beside this module's bin/


def peer_exe(name):
    """A peer's program through the core's tool() (wharf-runs' dispatch, dispatch-rc, harness,
    autofinish-run; the core's gate), else its bare name: on PATH where the plugin is enabled, else
    the OSError each caller already takes as "did not run"."""
    return str(helmlib.peer(name) or name)

RETRIES = 2                      # D4 = C: two per step
BACKOFF = (10 * 60, 40 * 60)     # before retry 1, before retry 2 (header)
DRY_AFTER_ARM = 3 * 3600         # the owner's precedent for autofinish (2026-10-05), D4-B's gate kept
LANDER_ROADS = True              # stuck-ships S3: the tick roads a lander stop (lander_tick.py) where the relaunch
                                 # gate is on; `autofinish-run lander armed` reads it, so a stop may end ⏳ (S7)
REFUSALS = 6                     # tool refusals of one stall before it is raised (a loop is never the answer)
# typed-send D1-B: a yard asked to start its scope's skipper for a moved ask has this long to show a live one: a
# start (TAKE_WITHIN, 5 min) on the yard's next pass, a pass of each tick, and a margin
YARD_START_WAIT = 15 * 60
# autofinish-run's refuse() line when this Mac's own pick finds no login with room (start_here): the wait a
# usage-limit S4 owes, never the tool's verdict on the stall, so it is neither counted nor moves the backoff.
# Only the refusal's own last line, only a relaunch, and never a peer's answer relayed ("… on <peer>"): the
# peer's no-account leaves this Mac's cached pick unchanged, so nothing here would end that wait, and it
# counts as any refusal does (queue-followthrough's landing review). This Mac's live pick rewrites the cache
# week_refusal reads, so the next tick waits there without calling the tool.
NO_ACCOUNT_RE = re.compile(r"^autofinish-run: not starting \S+ — no account may run this now\b")
CLASSIFY_SITE = "plan.stall"
CLASSIFY_AGAIN = 3600            # a classifier that failed is asked again after this, not every tick
ON_PEER_DELAY = 120              # --at for a run sent to a peer (dispatch's --on takes @EPOCH)
TOOL_TIMEOUT = float(os.environ.get("STALLS_TOOL_TIMEOUT") or 150)
ORCA_RETRY_TIMEOUT = 330         # the orca adapter waits up to 300 s for worker-start ("exits 0 only once ready")   # dispatch's --fallback probe (10 s) and ssh; autofinish-run's 120 s
LOG_WARN = 5 * 1024 * 1024       # R6
YARD_NOTE_TIMEOUT = 60   # yard_note's ssh to the scope's yard (D1-B), budgeted beside the relay in the deadline guard
# a run record's road (its keys keep their names) → the environment a retry gets: each value under
# its new name and its old one until rename S8 (helmlib.ENV_NAMES; a peer's older checkout reads the old)
DISPATCH_KEYS = {"manager": helmlib.ENV_NAMES["skipper"], "manager_host": helmlib.ENV_NAMES["skipper_host"],
                 "manager_account": helmlib.ENV_NAMES["skipper_account"], "plan": helmlib.ENV_NAMES["ship"],
                 "plan_space": ("DISPATCH_PLAN_SPACE",), "manager_typed": ("DISPATCH_SKIPPER_TYPED",),
                 "manager_scope": ("DISPATCH_SKIPPER_SCOPE",)}
# a caller's chain, skipper and session id must never become the retry's: launchd's tick has none, a
# session typing `helm tick` has its own (dispatch would name it the retry's skipper or launcher)
# nor DISPATCH_ARM (and its _STEP), DISPATCH_COIN and DISPATCH_COIN_ROADS (trim S6's landing review): a retry sets its own arm below
STRIP_ENV = ("CLAUDECODE",) + stalls.CALLER_ENV + tuple(
    "DISPATCH_" + v for v in ("LABEL", "LOG", "YEAR", "DEPTH", "BRIEF", "MANAGER", "MANAGER_ACCOUNT",
                              "MANAGER_HOST", "PLAN", "SKIPPER", "SKIPPER_ACCOUNT", "SKIPPER_HOST", "SHIP",
                              "PLAN_SPACE", "TASK", "REPO", "PIN", "ARM", "ARM_CLASS", "ARM_STEP", "COIN", "COIN_ROADS", "SKIPPER_TYPED", "SKIPPER_SCOPE", "SCOPE")) + tuple(
    "RUN_SEED_" + v for v in ("LABEL", "LOG", "YEAR", "DEPTH", "BRIEF"))
LOGIN_ENV = ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN")   # autofinish-run picks its own, as start_runner lets it
CLASSIFY_ASK = "Should this stalled run be started again, fresh from its brief, by an unattended agent?"
CLASSIFY_LABELS = {
    "yes": "it stopped mid-task — interrupted, an error, a loop it was still in, a check it was still "
           "fixing — and nothing in it waits on a person: a fresh run from the same brief would likely finish",
    "no": "it finished, reported or handed over its result, asked a person something, or stopped on "
          "purpose: running it again would repeat finished work or go past a person",
}
CLASSIFY_CONTEXT = (
    "Each item is one unattended Claude Code build run that ended without the closing line it is "
    "asked to end with (done, or waiting for the owner). The text is how it ended and the end of its "
    "last reply. A retry costs about $1.85 of plan usage and starts the step from its written brief "
    "with the branch as the earlier run left it. Prefer no when unsure.")


def home():
    return Path(os.environ.get("HOME") or Path.home())


def state_dir():
    return helmlib.tick_state_dir()   # one rule: helmlib's lease clock reads the brake's windows here too (S13a)


def log_path():
    return Path(os.environ.get("STALLS_LOG") or home() / "Library/Logs/claude-weekly/stalls.jsonl")


def clock():
    return float(os.environ.get("STALLS_NOW") or time.time())


def iso(t):
    return datetime.datetime.fromtimestamp(t).astimezone().isoformat(timespec="seconds")


def hm(t):
    return datetime.datetime.fromtimestamp(t).strftime("%m-%d %H:%M")


def _load(name, path):
    if not path:
        raise ImportError("%s: not installed" % name)
    loader = SourceFileLoader(name, str(path))
    mod = module_from_spec(spec_from_loader(loader.name, loader))
    loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------------------- the switch

def armed():
    try:
        d = json.loads((state_dir() / "armed").read_text())
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def unattended_refusal(verb):
    """As `autofinish arm`: a runner or any dispatch session never arms the tick (nothing
    unattended arms itself); the owner's word in an attended session does."""
    if os.environ.get("CLAUDE_UNATTENDED"):
        return ("helm tick --%s: refused in an unattended session (CLAUDE_UNATTENDED=%s) — arming is the owner's"
                % (verb, os.environ["CLAUDE_UNATTENDED"]))
    return None


def arm(by):
    """Write the switch; an armed tick stays armed from its first arming (re-arming never shortens
    the dry hours, nor restarts them)."""
    a = armed()
    if a:
        return a
    t = clock()
    d = {"by": by, "ts": iso(t), "t": t}
    state_dir().mkdir(parents=True, exist_ok=True)
    tmp = state_dir() / (".armed.%d" % os.getpid())
    tmp.write_text(json.dumps(d) + "\n")
    os.replace(tmp, state_dir() / "armed")
    return d


def disarm():
    try:
        (state_dir() / "armed").unlink()
    except FileNotFoundError:
        pass


def mode(t=None):
    """(mode, why): disarmed | dry (armed, inside its first 3 h) | armed."""
    t = clock() if t is None else t
    a = armed()
    if not a:
        return "disarmed", "not armed (helm tick --arm) — verdicts and the log only, nothing called"
    since = a.get("t")
    if not isinstance(since, (int, float)):
        try:
            since = datetime.datetime.fromisoformat(a.get("ts") or "").timestamp()
        except ValueError:
            since = t   # an unreadable time is a fresh arming: dry for the next 3 h
    if t - since < DRY_AFTER_ARM:
        return "dry", "armed by %s at %s; dry until %s (the first 3 h)" % (a.get("by") or "?", hm(since), hm(since + DRY_AFTER_ARM))
    return "armed", "armed by %s at %s" % (a.get("by") or "?", hm(since))


def status_lines():
    m, why = mode()
    out = ["helm tick: %s — %s" % (m, why)]
    lines = read_log()
    p = log_path()
    if lines:
        by = {}
        for ln in lines:
            by[ln.get("action")] = by.get(ln.get("action"), 0) + 1
        out.append("%s: %d lines, last %s (%s)" % (p, len(lines), hm(lines[-1].get("t") or 0),
                                                   ", ".join("%d %s" % (n, a) for a, n in sorted(by.items(), key=str))))
    else:
        out.append("%s: no lines yet" % p)
    return out


# ---------------------------------------------------------------------------- the memory

def read_log(path=None):
    """The log's lines (stalls.jsonl, or PATH: escalations.jsonl), a torn one skipped."""
    try:
        text = Path(path or log_path()).read_text(encoding="utf-8")
    except OSError:
        return []
    out = []
    for raw in text.splitlines():
        try:
            d = json.loads(raw)
        except ValueError:
            continue   # a torn line is skipped, never fatal
        if isinstance(d, dict):
            out.append(d)
    return out


def append(line, path=None):
    """One line, O_APPEND, as helmlib.append_event: two ticks never interleave a line."""
    p = Path(path or log_path())
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        os.write(fd, (json.dumps(line, ensure_ascii=False, sort_keys=True) + "\n").encode())
    finally:
        os.close(fd)


def _k(x):
    return json.dumps(x, sort_keys=True)


def ident(s):
    """One stall instance: its key and the record it was judged on (a launch's key holds its tip)."""
    return _k([s.get("key_kind"), s.get("key"), s.get("run")])


class Memory:
    def __init__(self, lines):
        self.lines = lines
        self.by_ident, self.by_key = {}, {}
        for ln in lines:
            self.by_ident.setdefault(_k([ln.get("key_kind"), ln.get("key"), ln.get("run")]), []).append(ln)
            self.by_key.setdefault(_k(ln.get("key")), []).append(ln)
        # a retry is (its key, its time): one tick's retries share their `t`, so a follow-up names
        # both, or one retry FAILED at fire time would void every other retry of that tick
        self.fire_refused = {(_k(ln.get("key")), ln.get("retry_t")) for ln in lines
                             if ln.get("action") == "refused" and ln.get("retry_t")}
        self.followed = {(_k(ln.get("key")), ln.get("retry_t")) for ln in lines
                         if ln.get("action") in ("started", "refused", "spent") and ln.get("retry_t")}

    def last(self, i):
        ls = self.by_ident.get(i)
        return ls[-1] if ls else None

    def first_t(self, i, settled=False):   # SETTLED: past the lines of cards judged while the run lived (base_line)
        return next((ln.get("t") for ln in self.by_ident.get(i) or () if ln.get("action") != "skip"
                     and not (settled and ln.get("live"))), None)

    def retries(self, key):
        """The retries performed for this key that were not refused when they fired. One per tick
        time: a retry's `firing` line, written before the tool runs, and its outcome share `t`."""
        by_t = {}
        for ln in self.by_key.get(_k(key), []):
            if ln.get("action") == "retry" and (_k(key), ln.get("t")) not in self.fire_refused:
                by_t[ln.get("t")] = ln
        return list(by_t.values())

    def started_at(self, key, retry_t):
        """When the run of the retry at RETRY_T was seen started (its `started` follow-up), or None."""
        for ln in self.by_key.get(_k(key), []):
            if ln.get("action") == "started" and ln.get("retry_t") == retry_t:
                return ln.get("t")
        return None

    def refusals(self, key):
        return [ln for ln in self.by_key.get(_k(key), []) if ln.get("action") == "refused"
                and (ln.get("tool") or ln.get("retry_t")) and not ln.get("no_account") and not ln.get("yard_wait")]

    def yard_waits(self, key):
        """typed-send D1-B: the passes whose relay waited for the yard's skipper to come up (never refusals)."""
        return [ln for ln in self.by_key.get(_k(key), []) if ln.get("yard_wait")]

    def classified(self, i):
        for ln in reversed(self.by_ident.get(i, [])):
            if isinstance(ln.get("classifier"), dict):
                return ln["classifier"]
        return None

    def classify_failed_at(self, i):
        for ln in reversed(self.by_ident.get(i, [])):
            if ln.get("classifier_error"):
                return ln.get("t") or 0
            if isinstance(ln.get("classifier"), dict):
                return None
        return None

    def pending(self):
        """Retries of a step whose run has neither appeared nor been refused at fire time."""
        by = {}
        for ln in self.lines:
            if ln.get("action") == "retry" and ln.get("key_kind") == "step" \
                    and (_k(ln.get("key")), ln.get("t")) not in self.followed:
                by[(_k(ln.get("key")), ln.get("t"))] = ln   # the outcome line wins over its `firing` line
        return list(by.values())


# ---------------------------------------------------------------------------- the gates

def held(owner, t):
    """hooks/checkpoint.py's held_by_other() for a caller that is no session: any lock not handed
    over and seen inside OWNER_TTL holds the worktree."""
    return bool(owner and owner.get("session") and not owner.get("handover")
                and t - float(owner.get("seen") or 0) < common.OWNER_TTL)


def max_depth():
    try:
        return int(os.environ.get("DISPATCH_MAX_DEPTH") or 5)   # dispatch's default
    except ValueError:
        return 5


def local_repo(s):
    """The repo's checkout on this Mac, or None: the record's own path for a run here, else
    projects/<name> in the home folder (dispatch --on resolves the peer's path from it)."""
    d = s.get("dispatch") or {}
    if s.get("host") == helmlib.host() and d.get("repo") and Path(d["repo"]).is_dir():
        return Path(d["repo"])
    p = home() / "projects" / (s.get("repo") or "")
    return p if s.get("repo") and p.is_dir() else None


what_of = stalls.what_of
_AF = None


def autofinish_mod():
    global _AF
    if _AF is None:
        _AF = _load("autofinish_for_tick", helmlib.peer("autofinish"))
    return _AF


def week_refusal(repo, finish=False):
    """Why the week stops this, or None. `finish`: a landing relaunch, which a tight week no longer stops — the
    sweep starts a landing on any week (the owner, 2026-11-17: "remove budget guard from autofinish"); until
    then only a usage-limit S4's relaunch passed it. No login with room stops either."""
    try:
        verdict, detail = autofinish_mod().week_tight(repo, finish=finish)
    except Exception as e:  # an odd answer is no account, never a crashed tick (bin/autofinish's rule)
        verdict, detail = "none", "the pick could not be read (%s)" % type(e).__name__
    if verdict == "tight" and not finish:
        return "the week is tight (%s)" % (detail or "?")
    if verdict == "none":
        return "account pick: no login may run it now (%s)" % (detail or "?")
    return None


def run_cap(s):
    """(busy, cap) on this Mac for a step run here, or None (a peer's run cap is its dispatch's)."""
    if s.get("host") != helmlib.host():
        return None
    d = s.get("dispatch") or {}
    try:
        r = subprocess.run([peer_exe("dispatch-rc"), "live", "--no-reap", str(d.get("repo") or ""), s.get("topic") or ""],
                           capture_output=True, text=True, timeout=60)
        busy = int(r.stdout.strip())
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    # dispatch's own number (`dispatch --cap`: its home; a copy here went stale at every change, and
    # judged the dispatch host by `wharf-runs/ssh` where dispatch reads `wharf-runs/dispatch-host`);
    # DISPATCH_MAX_RUNS is what dispatch would read first, so a stub dispatch need not know --cap
    try:
        cap = int(os.environ.get("DISPATCH_MAX_RUNS") or subprocess.run(
            [os.environ.get("STALLS_DISPATCH") or peer_exe("dispatch"), "--cap"],
            capture_output=True, text=True, timeout=30).stdout.strip())
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    return busy, cap


def decide(s, mem, t, mode_now, label=None, queued=None):
    """The verdict for one stall, through the gates in the header's order: {"action": raise | wait
    | refused | dry | go, "why", ["would", "what", "attempt"]}. `label` is the classifier's answer
    for an unsure run (retry | raise), None before it is asked. `queued`: the tick's stalls.QueueRead, read
    for every redispatch or start of a build's branch (a fresh one when None)."""
    what = what_of(s)
    if what in ("redispatch", "start") and s.get("repo") and s.get("branch"):
        q = queued if queued is not None else stalls.QueueRead()
        why = q.retry_why(s["repo"], s["branch"])
        if why:
            # `queue_unread`: no word of the queue's, so _escalate never reads this wait as the stall's end
            return {"action": "wait", "why": why + "; the queue owns the retry — not counted",
                    "queue_unread": True if q.last_bad else None}
    if s["action"] == "raise":
        return {"action": "raise", "why": s["rule"]}
    if s.get("live") and s.get("limit"):   # dispatch owns the live process: a bounded wait (stalls.live_limit)
        return stalls.live_limit(s, t)
    if s["action"] == "classify" and label == "raise":
        return {"action": "raise", "why": "the classifier says no retry"}
    done = mem.retries(s["key"])
    n = len(done)
    if what == "relay":
        # once, at once: a worker's `ask` blocks it until a reply (R3), and a relay costs nothing;
        # a relay bin/ask found no road for is raised for good, never tried every tick
        nowhere = [ln for ln in mem.by_key.get(_k(s["key"]), []) if ln.get("undelivered")]
        if nowhere:
            return {"action": "raise", "why": "bin/ask relay found no road to the skipper at %s (%s) — raised" % (
                hm(nowhere[-1]["t"]), (nowhere[-1].get("verdict") or "?"))}
        if n:
            if not s.get("orca_message"):   # typed-send's deaf rule: moved to the scope's skipper, whose answer is a commit
                sk = (s.get("dispatch") or {}).get("manager")   # cut the session id only, never the fallback words
                return {"action": "wait", "why": "relayed at %s to %s — its answer reaches the run as any skipper's does" % (
                    hm(done[-1]["t"]), sk[:8] if sk else "the scope's skipper")}
            return {"action": "wait", "why": "relayed at %s — the answer goes back by `orca orchestration reply --id %s`" % (
                hm(done[-1]["t"]), s.get("orca_message"))}
        waits = mem.yard_waits(s["key"])
        # a skipper clock subtracts braked time (modules/helm/AGENTS.md): the brake here holds the relay, the yard's
        # (its last wait line's yard_braked) holds the start; the larger, as a yard that is this host counts both
        # never `held`: that name is this module's lock test, which decide() calls further down
        braked_s = max(helmlib.braked_within(float(waits[0].get("t") or t), t),
                       float(waits[-1].get("yard_braked") or 0)) if waits else 0
        y = (s.get("relay") or {}).get("yard") or {}
        # only while this stall still goes the yard road: one that turned to a direct relay (a skipper came up here)
        # shares the key, and its old wait lines must not raise it before that relay is tried
        wait = stalls.yard_wait(y, YARD_START_WAIT)   # the road's own wait: a scoped run's R16 30 min (ships-default S3)
        if y and waits and t - float(waits[0].get("t") or t) - braked_s >= wait:
            # a fixed text: the log writes a line per changed verdict (R6), never one per pass
            return {"action": "raise", "why": "skipper · %s did not come up on %s within %d min of %s — raised" % (
                y.get("scope") or "?", y.get("host") or "its yard", int(wait) // 60, hm(waits[0]["t"]))}
        refused = mem.refusals(s["key"])
        if len(refused) >= REFUSALS:
            # the yard road's note logs its own tool (helm skipper --moved), never bin/ask (the landing's review)
            tool = "helm skipper --moved" if refused[-1].get("tool") == "helm" else "bin/ask"
            return {"action": "raise", "why": "refused %d times by %s (last: %s) — raised" % (
                len(refused), tool, (refused[-1].get("why") or "")[:120])}
        if mode_now != "armed":
            return {"action": "dry", "would": "relay", "why": "not armed for action"}
        return {"action": "go", "what": "relay", "attempt": 1}
    spent = [ln for ln in mem.by_key.get(_k(s["key"]), []) if ln.get("road_spent")]
    if spent:
        return {"action": "raise", "why": spent[-1].get("road_why") or spent[-1].get("why") or "lander road spent — raised",
                "road_spent": True, "rc": spent[-1].get("rc")}
    if n >= RETRIES:
        d = {"action": "raise", "why": "%d retries spent on this %s (%s) — raised" % (
            n, "launch's tip" if what == "relaunch" else "step", ", ".join(hm(x["t"]) for x in done))}
        if what == "relaunch":
            d["cap"] = "retries"   # stuck-ships S3: tick() sets the lander's key stuck instead, where its roads run
        return d
    refused = mem.refusals(s["key"])
    if len(refused) >= REFUSALS:
        return {"action": "raise", "why": "refused %d times by its tool (last: %s) — raised" % (
            len(refused), (refused[-1].get("why") or "")[:120])}
    if what in ("redispatch", "start"):
        depth = s.get("depth")
        if depth is None:
            return {"action": "raise", "why": "no depth recorded (a run before B2): raised, not retried"}
        run_at = depth if what == "redispatch" else depth + 1
        if run_at > max_depth():
            return {"action": "raise", "why": "it would be run %d of a chain past the cap of %d (dispatch's deep())" % (run_at, max_depth())}
    # the backoff: from the first sight of this stall, the last retry of its key, or the last refusal; a usage-limit
    # landing relaunch acts at once on its first try (overhead S12: another host's or login's room is there now)
    no_acct = [ln for ln in mem.by_key.get(_k(s["key"]), []) if ln.get("action") == "refused" and ln.get("no_account")]
    lim_wait = [ln for ln in no_acct if ln.get("limit_wait")]
    acct_wait = no_acct if s.get("limit") else lim_wait
    # a retry that waited in the queue longer than its backoff backs off from when its run was seen started, not from
    # its put: one started hours later and stalled at once would otherwise skip the settle the header gives the
    # backoff for (the landing review). A run that started promptly keeps the put as its base, as before
    # settled: a card judged while its run lived (a live limit wait, live: waiting) shares this ident, never its end's sight
    base = mem.first_t(ident(s), settled=not s.get("lived")) if n == 0 else done[-1]["t"]   # an end waits out BACKOFF[0]
    seen = mem.started_at(s["key"], done[-1]["t"]) if n else None
    if seen and seen - base > BACKOFF[n]:
        base = seen
    base = max([b for b in [base] + [r.get("t") for r in refused + acct_wait] if b] or [t])
    wait_s = 0 if what == "relaunch" and s.get("limit") and n == 0 and not refused and not no_acct else BACKOFF[n]
    due = base + wait_s
    if t < due:
        # the wait names what it waits to do, so a dry run's count of waits says which actions are due later
        return {"action": "wait", "why": "%s %d of %d due %s (backoff %d min)" % (what, n + 1, RETRIES, hm(due), BACKOFF[n] // 60)}
    if what in ("redispatch", "start"):
        if held(s.get("owner"), t):
            # no `seen` in the text: a live holder refreshes it every turn, and a changed text is a new line (R6)
            return {"action": "refused", "why": "its worktree's lock is held by session %s, inside OWNER_TTL (2 h)" % (
                str(s["owner"].get("session"))[:8])}
        if not local_repo(s):
            return {"action": "refused", "why": "no checkout of %s on this Mac to dispatch from" % s.get("repo")}
    else:
        if not lander_tick.gate_open():
            # stuck-ships S3: the relaunch gate is autofinish's `armed` or the `landings` switch (task-shape S3)
            return {"action": "refused", "why": "autofinish is disarmed on this Mac (no armed or landings file): a relaunch waits for it"}
        if s.get("by") in ("yolo", "dnd") and not common.autofinish_armed():
            # a chain relaunch keeps a yolo or dnd `by`, and dispatch declines such a run on the landings switch alone
            return {"action": "refused", "why": "a %s landing's relaunch waits for autofinish armed here (the landings switch alone is not its yes)" % s["by"]}
        if not s.get("worktree"):
            return {"action": "raise", "why": "no worktree to relaunch in"}
    if mode_now != "armed":
        return {"action": "dry", "would": "%s (retry %d of %d)" % (what, n + 1, RETRIES), "why": "not armed for action"}
    if what in ("redispatch", "start"):
        cap = run_cap(s)
        if cap and cap[0] >= cap[1]:
            return {"action": "wait", "why": "the run cap is full here (%d of %d)" % cap}
    fleet_put = (what == "relaunch" and s.get("limit") and not no_acct
                 and stalls._queue_claims_here(s.get("host")) and origin_holds_tip(s))
    if not fleet_put:
        why = week_refusal(local_repo(s) or Path(s.get("worktree") or "."), finish=what == "relaunch")
        if why:
            return {"action": "refused", "why": why}
    return {"action": "go", "what": what, "attempt": n + 1}


# ---------------------------------------------------------------------------- the actions

def tool_env(drop=()):
    env = {k: v for k, v in os.environ.items() if k not in STRIP_ENV and k not in drop}
    return env


def skipper_road(s):
    d = s.get("dispatch") or {}
    return {k: d[k] for k in DISPATCH_KEYS if d.get(k)}


ARM_WORD = re.compile(r"(opus-high|sonnet-high|argon-high|gpt-big|gpt-mid|carbon-high|neon-high|hydrogen-high|hydrogen-xhigh|opus-xhigh|neon-xhigh):([0-9]|10):[0-9]{4}-[0-9]{2}-[0-9]{2}:[01]")   # buildercoin's WORD_GRAMMAR (wharf-runs' test_builder_coin.sh holds it)


def arm_word(d):
    """The builder rotation's word for a stopped run whose recorded pair is its drawn arm (dispatch's record), else
    None (dispatch-queue's arm_word, for helm's own retry)."""
    a = d.get("arm")
    if d.get("arm_source") == "fallback" or isinstance(a, dict) and a.get("fallback"):
        return None
    if not isinstance(a, dict) or a.get("model") != d.get("model") or a.get("effort") != d.get("effort"):
        return None
    w = "%s:%s:%s:%d" % (a.get("name"), a.get("coin"), a.get("until"), bool(a.get("forced")))
    return w if ARM_WORD.fullmatch(w) else None


def prio_of(d):
    """The --priority a retry carries from the stopped run's record (dispatch's `prio`), or None for normal. Without it
    the retry queued at normal behind the fleet while its run had been high (2026-11-20). `force` transfers too (the
    owner, 2026-12-19: "force priority should transfer"; it had been carried as high). `high` or `force` from an
    unattended caller (a session's `helm tick` under REGATTA_UNATTENDED or CLAUDE_UNATTENDED) passes dispatch only
    when that caller's own run holds it (its caller-prio), which the tick cannot vouch for: none there, so dispatch
    never refuses the whole retry; and a `force` typed from inside a session needs that session's mark, which a tick
    has none of: none there either (the retry's put then inherits its branch's entry's rank, force included:
    dispatch-queue's inherit_rank)."""
    p = d.get("prio")
    if p in ("high", "force") and any(os.environ.get(k) for k in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED")):
        return None
    if p == "force" and any(os.environ.get(k) for k in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID")):
        return None
    return p if p in ("low", "high", "force") else None


def dispatch_cmd(s, what, attempt, t):
    """(argv, env) of the re-dispatch (header): where it ran, its depth, its skipper, its mode."""
    d = s.get("dispatch") or {}
    exe = os.environ.get("STALLS_DISPATCH") or peer_exe("dispatch")
    cls = s.get("class") or "an unsure end the classifier said to retry"
    if what == "redispatch":
        note = ("stalls: re-dispatched (retry %d of %d) after %s — its run (%s) stopped without its closing line, "
                "last seen %s. Start fresh from this brief; the branch holds what the earlier run committed — "
                "read its git log first." % (attempt, RETRIES, cls, s.get("run"), hm(s.get("since") or t)))
    else:
        note = ("stalls: started (retry %d of %d) after S2 — the previous step's --next was refused by the run cap "
                "(%s)." % (attempt, RETRIES, s.get("run")))
    argv = [exe, s["branch"], "--repo", str(local_repo(s)), "--note", note]
    # The same step keeps a reasoned model pin. An unreasoned default and S2's NEXT step let the brief's Tier:
    # line decide again (a principal tier's model and effort, principal tier S5). A run
    # whose pair is its builder-rotation draw carries the draw instead (DISPATCH_ARM, below): typed, its retry
    # would run the arm unrecorded, and trim would read the landing as pinned
    arm = arm_word(d) if what == "redispatch" else None
    pinned = what == "redispatch" and d.get("model_why") and not arm
    if pinned and d.get("model"):
        argv += ["--model", str(d["model"])]
    if pinned and d.get("effort"):
        argv += ["--effort", str(d["effort"])]
    if pinned:
        argv += ["--model-why", str(d["model_why"])]
    if what == "redispatch" and str(d.get("size_why") or "").strip():
        # the same step keeps the ship's size-override reason (wharf-runs size-checks): the stalled run's entry may have
        # been the ship's only carrier, and a later plain `dispatch --ship DOC` reads its reason back from the queue
        argv += ["--size-why", str(d["size_why"])]
    if str(d.get("yolo") or "0") not in ("0", "", "False"):
        argv.append("--yolo")
    prio = prio_of(d)
    if prio:
        argv += ["--priority", prio]
    if s.get("limit"):
        # stuck-ships S2 (revision 10): a build step stopped on a usage limit re-dispatches unpinned with
        # `--account auto`, never on the login (or host pin) that stopped it
        argv += ["--account", "auto"]
    elif what == "redispatch" and d.get("pin") == "bound":
        argv += ["--account", "bound"]
    if not s.get("limit"):
        if s.get("host") == helmlib.host():
            argv += ["--on", "here"]
        else:
            argv += ["--on", s["host"], "--at", "@%d" % (int(t) + ON_PEER_DELAY), "--fallback", "here"]
    cls = what == "redispatch" and not pinned and (d.get("brief_class") or d.get("arm_brief")) or ""   # a fallback's too, which has no word
    env = dict(tool_env(drop=LOGIN_ENV if s.get("limit") else ()), REGATTA_QUEUE_ACTOR="tick",   # here alone: a landing would inherit it
               DISPATCH_ARM_CLASS=str(cls), **({"DISPATCH_ARM": arm} if arm else {}))
    if what == "redispatch" and not arm and not pinned and not isinstance(d.get("arm"), dict):
        # a step that never drew (a default, a legacy unreasoned pair, a failed draw) has no coin row of its own, so
        # a plain draw would keep the branch's earlier step's arm (buildercoin's step_of): open this step's coin
        env["DISPATCH_ARM_STEP"] = "new"
    elif what != "redispatch":
        # S2 starts the NEXT step (its --next was refused by the cap): a new step, its own coin, never the step
        # before's arm, which a plain dispatch of the branch would keep (dispatch's step_new; coin-fixes)
        env["DISPATCH_ARM_STEP"] = "new"
    # S1 and a classified retry are the same step again: dispatch adds one to DISPATCH_DEPTH
    env["DISPATCH_DEPTH"] = str(max(0, s["depth"] - 1) if what == "redispatch" else s["depth"])
    for k, v in skipper_road(s).items():
        env.update((name, str(v)) for name in DISPATCH_KEYS[k])
    env.update({"DISPATCH_LAUNCHED_BY": str(d.get("launched_by") or "")} if what == "redispatch" else {})   # the same step's; "" or dispatch names the skipper
    return argv, env


def orca_retry_cmd(s):
    """(argv, env) of an Orca step's retry: `harness retry <dispatch>` (the orca adapter's retry())."""
    exe = os.environ.get("STALLS_HARNESS") or peer_exe("harness")
    return [exe, "retry", s["orca_dispatch"], "--harness", "orca", "--json"], tool_env()


def relay_cmd(s):
    """(argv, env) of an Orca question's relay: `bin/ask relay <doc> <Dn> --task <step>`, the plan's
    skipper road in the environment as a dispatched run has it."""
    exe = os.environ.get("STALLS_ASK") or str(HERE / "ask")
    r = s.get("relay") or {}
    env = dict(tool_env(), ASK_NO_STAND="1")   # no road: raised to the owner, never stood in another session's worktree
    for k, v in skipper_road(s).items():
        env.update((name, str(v)) for name in DISPATCH_KEYS[k])
    if s.get("session"):
        env["ASK_SESSION"] = str(s["session"])   # the asking worker's claude: the ASK's from: and its reply --to
    if s.get("task_mode") in ("default", "dnd", "yolo", "ask"):
        env["DISPATCH_MODE"] = s["task_mode"]   # typed-send's move: the run's mode is bin/ask's hint, never the tick's default
    if r.get("as_run"):
        # typed-send's move speaks as the run that asked (round 1's review): a dispatched run, ended a minute after its
        # RELAYED line, so the skipper's reply carries --branch and --repo and a fresh run takes the answer
        # (bin/ask's ends_at_its_line reads these two), as the run's own relay to its typed skipper did
        env["DISPATCH_DEPTH"] = str(int(s.get("depth") or 0) or 1)
        env["REGATTA_UNATTENDED"] = "dispatch"   # the run's marker: bin/ask's ends_at_its_line
        if r.get("needs"):
            env["DISPATCH_NEEDS"] = str(r["needs"])   # the run's needs, so the resume keeps them (round 2's review)
    return [exe, "relay", r.get("doc") or "", r.get("item") or "", "--task", r.get("task") or s.get("topic") or "run"], env


_LOGIN_WORD = re.compile(r"[\w.@+][\w.@+-]{0,79}")


def _skip_label(raw):
    acct = str(raw or "").strip()
    if not acct or acct in ("-", "oauth-token"):
        return None
    if _LOGIN_WORD.fullmatch(acct):
        return acct
    if acct.startswith(("/", "~")):
        exe = common.tool("account")
        if exe:
            try:
                r = common.run_group([str(exe), "limits", "--all", "--parked", "--json", "--cached"], 10)
                rows = json.loads(r.stdout)
            except (OSError, subprocess.TimeoutExpired, ValueError):
                rows = None
            real = os.path.realpath(os.path.expanduser(acct))
            for a in rows if isinstance(rows, list) else ():
                if (isinstance(a, dict) and a.get("label") and a.get("home")
                        and os.path.realpath(os.path.expanduser(str(a["home"]))) == real
                        and _LOGIN_WORD.fullmatch(str(a["label"]))):
                    return str(a["label"])
    return None


def origin_holds_tip(s):
    """Whether origin's branch holds the worktree's HEAD (overhead S12): `ls-remote` when it answers, else `not curated`."""
    wt, br = s.get("worktree"), s.get("branch")
    if not wt or not br:
        return not s.get("curated")
    try:
        r = subprocess.run(["git", "-C", str(wt), "ls-remote", "origin", "refs/heads/" + str(br)],
                           capture_output=True, text=True, timeout=15,
                           env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    except (OSError, subprocess.TimeoutExpired):
        return not s.get("curated")
    if r.returncode != 0:
        return not s.get("curated")
    sha = (r.stdout.split() or [""])[0]
    head = (stalls._git(Path(wt), "rev-parse", "HEAD") or "").strip() or s.get("tip")
    return bool(sha and head and sha == head)


def yard_note(s):
    """typed-send D1-B: note S's ask on its scope's yard (`helm skipper --moved`, over the yard's ssh alias, or this
    host's own helm when it is the yard). (the yard's live skipper as stalls' road fields, None, braked) or (None, why,
    braked): why is None while the skipper is still coming up, the failure otherwise; braked is the yard's braked
    seconds since the ask's first note there (0 where it does not read)."""
    y = (s.get("relay") or {}).get("yard") or {}
    args = ["skipper", "--moved", y.get("scope") or "", "--ref", y.get("ref") or "", "--from", s.get("host") or helmlib.host(),
            "--run", s.get("run") or s.get("topic") or "run", "--json"] + (["--session", s["session"]] if s.get("session") else [])
    if y.get("alias"):
        import sendlib
        rc, out, err = sendlib.remote(y["alias"], "helm", args, timeout=YARD_NOTE_TIMEOUT)
    else:
        exe = os.environ.get("STALLS_HELM") or str(HERE.parent / "libexec" / "helm")
        rc, out, err = run_tool([exe] + args, tool_env(), YARD_NOTE_TIMEOUT)
    if rc != 0:
        return None, "helm skipper --moved on %s: %s" % (y.get("host") or "?", last_line(err) or last_line(out) or "exit %s" % rc), 0.0
    try:
        got = json.loads([x for x in (out or "").splitlines() if x.strip()][-1])
        sk = got.get("skipper")
    except (ValueError, AttributeError, IndexError):
        return None, "helm skipper --moved on %s printed no JSON" % (y.get("host") or "?"), 0.0
    try:   # the yard's braked seconds since the note (an older yard prints none: 0, the clock as before)
        braked = max(0.0, float(got.get("braked") or 0))
    except (TypeError, ValueError):
        braked = 0.0
    if not isinstance(sk, dict) or not sk.get("manager"):
        return None, None, braked
    road = {"manager": sk.get("manager"), "manager_host": sk.get("manager_host") or y.get("host"),
            "manager_account": sk.get("manager_account"), "plan_space": sk.get("space"), "manager_scope": y.get("scope")}
    return {k: v for k, v in road.items() if v}, None, braked


def yard_drops(mem, t, write, mode_now):
    """typed-send D1-B: drop a yard's moved row once its ask is no longer open on this host. Nothing else drops it
    when the ask was answered here (the typed session came back) or the run is gone: bin/ask's moved_answered runs
    only in the yard skipper's own session, so the row would keep, or start, a scope skipper there for the rest of
    MOVED_FOR with no question to relay (the build review's round 2, 2026-11-29). Each note this host's relay act
    made (its line's `yard`, within MOVED_FOR) is judged once a pass by the run's own ask.json read
    (stalls.typed_open_asks); a ref no longer open sends one `helm skipper --moved … --drop`, logged as `yard-drop`
    so it is never sent twice. Returns the pass's note lines."""
    try:
        import skipperlib
        moved_for = skipperlib.MOVED_FOR
    except (ImportError, AttributeError):
        moved_for = 45 * 60
    me = helmlib.host()
    dropped = {(_k(ln.get("key")), (ln.get("yard") or {}).get("ref")) for ln in mem.lines if ln.get("action") == "yard-drop"}
    noted = {}
    for ln in mem.lines:
        y = ln.get("yard")
        if ln.get("action") != "yard-drop" and isinstance(y, dict) and y.get("ref") and y.get("scope") \
                and ln.get("host") == me and t - float(ln.get("t") or 0) < moved_for:
            noted[(_k(ln.get("key")), y["ref"])] = ln   # the newest note of a key and ref
    out = []
    for (k, ref), ln in sorted(noted.items(), key=lambda kv: kv[1].get("t") or 0):
        if (k, ref) in dropped:
            continue
        y = ln["yard"]
        o = y.get("open") if isinstance(y.get("open"), dict) else None
        if o is None:
            continue   # a note made before this field: left to MOVED_FOR, as before
        wt = o.get("wt")
        if wt and Path(wt).exists():
            rows = stalls.typed_open_asks(wt, o.get("skipper"), o.get("session"), scoped=bool(o.get("scoped")))
            if any("%s#%s" % (r.get("rel") or r.get("doc"), r.get("item")) == ref for r in rows):
                continue   # still open here: the yard's row is the need that keeps its skipper
        if not write or mode_now != "armed":
            out.append("yard drops: would drop %s on %s's yard (no longer open here)" % (ref, y.get("scope")))
            continue
        # the note's session (yard_note's --session), which the yard's row holds: moved_drop matches on it
        args = ["skipper", "--moved", y["scope"], "--ref", ref, "--drop", "--json"] + (
            ["--session", y["session"]] if y.get("session") else [])
        if y.get("alias"):
            import sendlib
            rc, so, err = sendlib.remote(y["alias"], "helm", args, timeout=YARD_NOTE_TIMEOUT)
        else:
            exe = os.environ.get("STALLS_HELM") or str(HERE.parent / "libexec" / "helm")
            rc, so, err = run_tool([exe] + args, tool_env(), YARD_NOTE_TIMEOUT)
        line = {"t": t, "host": me, "key": ln.get("key"), "key_kind": ln.get("key_kind"), "run": ln.get("run"),
                "topic": ln.get("topic"), "action": "yard-drop", "yard": y, "rc": rc}
        if rc != 0:
            # tried once: the yard prunes the row at MOVED_FOR itself, so a refused drop costs no more than before
            line["why"] = (last_line(err) or last_line(so) or "exit %s" % rc)[:200]
        append(line)
        mem.lines.append(line)
        out.append("yard drops: %s %s on %s's yard%s" % ("dropped" if rc == 0 else "could not drop", ref, y["scope"],
                                                        "" if rc == 0 else " (%s)" % line["why"]))
    return out


def relaunch_cmd(s):
    exe = os.environ.get("STALLS_AUTOFINISH_RUN") or peer_exe("autofinish-run")
    rule = s.get("af_rule") if s.get("af_rule") in tuple("ABCDELM") else "C"
    # overhead S12: where this host's worktree holds curated work origin lacks, take the limit road here at once
    # (another login with room on this host); else `--by chain` into the fleet queue, skipping the stopped login
    if s.get("limit") and not origin_holds_tip(s):
        return [exe, s["worktree"], "--by", "lander", "--road", "limit", "--rule", rule], tool_env(drop=LOGIN_ENV)
    # --by chain: autofinish-run keeps a yolo or handed launch as one itself (its start()), so a retry never forgets it
    argv = [exe, s["worktree"], "--by", "chain", "--rule", rule]
    acct = _skip_label(s.get("af_account")) if s.get("limit") else None
    if acct:
        argv += ["--skip-login", acct]
    return argv, tool_env(drop=LOGIN_ENV)


def tool_timeout(s, what):
    return ORCA_RETRY_TIMEOUT if s.get("harness") == "orca" and what == "redispatch" else TOOL_TIMEOUT


def run_tool(argv, env, timeout=None):
    timeout = timeout or TOOL_TIMEOUT
    try:
        r = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, "", "%s: %s" % (Path(argv[0]).name, e.__class__.__name__)
    return r.returncode, r.stdout, r.stderr


def last_line(text, limit=200):
    lines = [x.strip() for x in (text or "").splitlines() if x.strip()]
    return lines[-1][:limit] if lines else ""


def queued_only(text):
    """True when dispatch's output ends with the queue holding the step and no run started: its queue_close line
    (`queued <branch> (<prio>); the next step waits for a run to end`, stalls.PENDING_RE). A fire-time put-back
    (`queued again: …`) goes to the run's log, not here; decide() asks the queue itself before any retry, so
    this mark records what dispatch said and gates nothing."""
    last = last_line(text, limit=None)
    return bool(last and stalls.PENDING_RE.search(last))


def act(s, dec, t):
    """Run the decided retry; the line to write (a retry, or the tool's refusal)."""
    what, attempt = dec["what"], dec["attempt"]
    if what == "relaunch":
        argv, env = relaunch_cmd(s)
    elif what == "relay":
        if (s.get("relay") or {}).get("yard"):
            # D1-B: the yard's skipper first — noted there each pass until it is live, then this relay with its road
            road, why, braked = yard_note(s)
            y = s["relay"]["yard"]
            if not road:
                if why:
                    return {"action": "refused", "tool": "helm", "rc": 1, "why": why}
                return {"action": "refused", "yard_wait": True, "yard_braked": round(braked),
                        "why": "skipper · %s is not live on %s yet — its start asked there for %s" % (y.get("scope"), y.get("host"), y.get("ref"))}
            s = dict(s, dispatch=dict(s.get("dispatch") or {}, **road))
        elif (s.get("relay") or {}).get("note"):
            # the direct road (a scope skipper live here): the ask noted in this host's moved store first, the need
            # that keeps that skipper through the belt, the rotation and the daily hand-over (skipperlib.holds_moved)
            n = s["relay"]["note"]
            try:
                import skipperlib
                skipperlib.moved_note(n.get("scope"), n.get("ref"), s.get("host") or helmlib.host(),
                                      s.get("run") or s.get("topic") or "run", session=s.get("session"))
            except Exception as e:   # cq: broad-except a note that could not be written never holds the relay back
                print("helm tick: the moved ask %s was not noted for skipper · %s (%s)" % (n.get("ref"), n.get("scope"), e),
                      file=sys.stderr)
        argv, env = relay_cmd(s)
    elif s.get("harness") == "orca":
        argv, env = orca_retry_cmd(s)
    else:
        argv, env = dispatch_cmd(s, what, attempt, t)
    rc, out, err = run_tool(argv, env, tool_timeout(s, what))
    if rc == 2 and "--priority" in argv and "takes no other flag" in (err or ""):
        # a finish of the branch waits in the queue: dispatch reads --priority as raising that finish in place and
        # refuses it beside the retry's --note/--on (the landing review). The step still wants its retry: once more
        # without the priority, at normal, rather than a refusal counted towards a misleading raise
        i = argv.index("--priority")
        argv = argv[:i] + argv[i + 2:]
        rc, out, err = run_tool(argv, env, tool_timeout(s, what))
    shown = [Path(argv[0]).name] + argv[1:]
    if rc is None and "TimeoutExpired" in err:
        # it may have started the run before the timeout: spent, never a refusal that frees the retry
        return {"action": "retry", "what": what, "attempt": attempt, "cmd": shown,
                "why": "%s timed out after %d s — counted as spent" % (shown[0], tool_timeout(s, what))}
    if rc != 0:
        err_last = last_line(err, limit=None)
        why_tail = (err_last or last_line(out) or "no output")[:200]
        if dec.get("what") == "relaunch" and rc in (8, 9):
            return {"action": "raise", "road_spent": True, "rc": rc, "cmd": shown,
                    "why": "%s refused it (exit %s): %s — raised" % (shown[0], rc, why_tail)}
        line = {"action": "refused", "tool": shown[0], "rc": rc,
                "why": "%s refused it (exit %s): %s" % (shown[0], rc, why_tail)}
        if dec.get("what") == "relaunch" and NO_ACCOUNT_RE.match(err_last):
            line["no_account"] = True   # Memory.refusals skips it: the next tick asks the pick again
        elif (dec.get("what") == "relaunch" and err_last.endswith(": the limit road waits")) or (
                rc == 2 and stalls.WIP_HOLD_RE.match(err_last.removeprefix("dispatch: "))):   # a repo's open PRs: a wait
            line["no_account"] = True
            line["limit_wait"] = True
        return line
    line = {"action": "retry", "what": what, "attempt": attempt, "cmd": shown, "why": last_line(out) or "started"}
    if what in ("redispatch", "start") and s.get("harness") != "orca" and queued_only(out):
        line["queued"] = True   # a record of what dispatch said; decide() asks the queue itself
    if what == "relay":
        # bin/ask exits 0 on every verdict: only a road that delivered is a relay (a `none` or
        # `unreachable` verdict, or a SendMessage it leaves to its caller, which the tick cannot make)
        m = re.search(r"verdict: (\S+)", out or "")
        verdict = m.group(1) if m else "?"
        if verdict in ("none", "unreachable", "?") or "call SendMessage" in (out or ""):
            return {"action": "raise", "undelivered": True, "verdict": verdict, "cmd": shown,
                    "why": "bin/ask relay found no road to the skipper (verdict %s) — raised" % verdict}
    if s.get("harness") == "orca" and what == "redispatch":
        try:
            new = json.loads(out or "{}").get("session_id")
        except (ValueError, AttributeError):
            new = None
        # worker-start exits 0 only once the worker is ready (Orca's spec): the retry has started
        line["why"] = "worker-start: dispatch %s ready" % (new or "(no id read back)")
        if new:
            line["orca_new"] = new
    road = skipper_road(s)
    if road:
        line["manager_road"] = dict(road, session=s.get("session"))
    m = re.search(r"; log (\S+)\s*$", out or "", re.M)
    if m and s.get("host") == helmlib.host() and what != "relaunch":
        try:
            line["log"], line["log_offset"] = m.group(1), os.path.getsize(m.group(1))
        except OSError:
            line["log"], line["log_offset"] = m.group(1), 0
    return line


def report(road, topic, status, progress, branch=None):
    """`helm report` for a skippered run, as any child reports (chain-manager section 4); its exit. BRANCH, the run's
    own, picks the task of a ship the yard adopted (helmlib.adopted_task), never the tick's own checkout's."""
    if not road or not road.get("plan") or not topic or not road.get("manager") and helmlib.load_plan(road["plan"]) is None:
        return None   # (S3: a scope-marked run's ship not on this host has no skipper to hear it; helm report would exit 1)
    env = tool_env()
    for k, names in DISPATCH_KEYS.items():
        if road.get(k):
            env.update((name, str(road[k])) for name in names)
    argv = [sys.executable, str(HELM), "report", road["plan"], "--task", topic, "--status", status,
            "--progress", progress]
    if road.get("session"):
        argv += ["--session", road["session"]]
    if branch:
        argv += ["--branch", branch]
    rc, _, _ = run_tool(argv, env)
    return rc


# ---------------------------------------------------------------------------- the classifier

def classify(items, t):
    """{ident: {"label": retry | raise, "p", "provider"} | {"error": …}} for unsure stalls, through
    bin/gate classify (one call per repo: a call has one source, and the source decides the vendor
    rules). Never a model called directly (AGENTS.md); never a guarded repo's text (stalls.py reads
    none, and the gate refuses one without the owner's quote)."""
    out = {}
    if not items:
        return out
    try:
        gate = _load("gate_for_tick", helmlib.peer("gate"))
    except Exception as e:
        return {i: {"error": "bin/gate did not load (%s)" % e} for i, _ in items}
    by_repo = {}
    for i, s in items:
        by_repo.setdefault(s.get("repo") or "?", []).append((i, s))
    for repo, group in sorted(by_repo.items()):
        ids = {"u%d" % n: (i, s) for n, (i, s) in enumerate(group)}
        texts = {k: "Topic %s, repo %s. How it ended: %s. The end of its last reply: %s" % (
            s.get("topic"), repo, s.get("end_reason") or "no end recorded", (s.get("reply") or "(none read)").strip())
            for k, (i, s) in ids.items()}
        try:
            r = gate.classify(CLASSIFY_SITE, texts, CLASSIFY_ASK, CLASSIFY_LABELS, context=CLASSIFY_CONTEXT,
                              source=repo, caller="helm tick", timeout=120)
        except Exception as e:   # GateOff, GateError, a vendor down: fail closed — raised, asked again later
            for k, (i, s) in ids.items():
                out[i] = {"error": "%s: %s" % (e.__class__.__name__, str(e)[:160])}
            continue
        if r is None:
            for k, (i, s) in ids.items():
                out[i] = {"error": "the %s row is off" % CLASSIFY_SITE}
            continue
        for k, (i, s) in ids.items():
            got = (r.get("items") or {}).get(k) or {}
            if got.get("label") not in CLASSIFY_LABELS:
                out[i] = {"error": "no label for this item"}
                continue
            out[i] = {"label": "retry" if got["label"] == "yes" else "raise", "p": got.get("p"),
                      "provider": r.get("provider")}
    return out


# ---------------------------------------------------------------------------- one tick

def base_line(s, t):
    return {"t": t, "host": s.get("host"), "repo": s.get("repo"), "branch": s.get("branch"), "tip": s.get("tip"),
            "topic": s.get("topic"), "class": s.get("class"), "run": s.get("run"), "key": s.get("key"),
            "key_kind": s.get("key_kind"), **({"live": True} if s.get("lived") else {})}   # stalls.judge_runs' `lived`


FOR_GOOD_RE = re.compile(r"\brefused for good\b")   # a fire-time refusal no retry fixes (dispatch's words)


def follow_up(mem, res, t, write, mode_now):
    """The retries of earlier ticks: their record appeared (`started`, the plan told `running`), or
    their dispatch log says FAILED since the retry (a refusal at fire time: not a spent retry)."""
    out = []
    for r in mem.pending():
        key = r.get("key") or [None] * 4
        # the blob matches only a re-dispatch of the same step: an S2 start runs the next step's brief
        seen = [x for x in res.get("runs") or [] if x.get("repo") == r.get("repo") and x.get("topic") == r.get("topic")
                and (key[3] is None or r.get("what") != "redispatch" or x.get("brief_blob") == key[3])
                and (x.get("started") or 0) >= (r.get("t") or 0) - 60]
        line = None
        if r.get("orca_new"):
            seen = [{"run": r["orca_new"]}]   # act() read it back from worker-start, which exits 0 only once ready
        if seen:
            new = sorted(seen, key=lambda x: x.get("started") or 0)[0]
            line = dict({k: r.get(k) for k in ("host", "repo", "branch", "tip", "topic", "class", "run", "key", "key_kind")},
                        t=t, action="started", retry_t=r["t"], new_run=new["run"], why="its retry's run %s started" % new["run"])
            if write and mode_now == "armed":
                line["report"] = report(r.get("manager_road"), r.get("topic"), "running",
                                        "retry %s of %d running (%s)" % (r.get("attempt"), RETRIES, new["run"]), r.get("branch"))
        elif r.get("log"):
            try:
                with open(r["log"], "rb") as fh:
                    fh.seek(int(r.get("log_offset") or 0))
                    text = fh.read().decode("utf-8", "replace")
            except OSError:
                text = ""
            failed = [x for x in text.splitlines() if x.startswith("FAILED")]
            if failed:
                # "refused for good" (dispatch's spawn gate, confidential-reach S6): no start fixes it, so the retry
                # is spent, never voided — a void let every tick start it again for as long as it stalled (the
                # fourth landing review)
                good = FOR_GOOD_RE.search(failed[0])
                line = dict({k: r.get(k) for k in ("host", "repo", "branch", "tip", "topic", "class", "run", "key", "key_kind")},
                            t=t, action="spent" if good else "refused", retry_t=r["t"],
                            why="at fire time%s: %s" % (", for good" if good else "", failed[0][:200]))
        if line:
            out.append(line)
            if write:
                append(line)
    return out


def _owned_hosts(host):
    return stalls._owned(host)


def acted_elsewhere(res):
    """The hosts whose stalls this tick must not act on (stalls.self_judging, carried in the judge's
    result): each yard but this one; every host but this one while the registry does not read, and
    on a yard (its own store and local builder rows only: a yard whose ssh row names the laptop must not act on its runs)."""
    me = helmlib.host()
    mine = _owned_hosts(me)
    others = {s.get("host") for s in res.get("stalls", []) + res.get("unsure", [])
              if s.get("host") and str(s.get("host")).lower() not in mine}
    if res.get("registry_torn") or (me and me.lower() in {y.lower() for y in helmlib.yard_hosts()[0]}):
        return others
    sj = set(res.get("self_judging") or [])
    sj_owned = {b for y in sj for b in _owned_hosts(y)}
    return {y for y in sj if y.lower() not in mine} | {h for h in others if str(h).lower() in sj_owned}


def _skip_owned(host_name: object, res: dict) -> bool:
    if not host_name:
        return False
    me = helmlib.host()
    if str(host_name).lower() in _owned_hosts(me):
        return True
    if res.get("registry_torn") or (me and me.lower() in {y.lower() for y in helmlib.yard_hosts()[0]}):
        return False
    sj_owned = {b for y in (res.get("self_judging") or ()) for b in _owned_hosts(y)}
    return str(host_name).lower() not in sj_owned


def log_skipped(res: dict, mem: Memory, t: float, write: bool) -> Memory:
    """Record each newly skipped run once in stalls.jsonl (R6: never repeated on later ticks, never on --dry-run)."""
    if not write:
        return mem
    added = []
    for x in res.get("skipped") or ():
        if not isinstance(x, dict) or not _skip_owned(x.get("host"), res):
            continue
        last = mem.last(ident(x))
        if last is not None and last.get("action") == "skip":
            continue
        line = dict(base_line(x, t), action="skip", why=x.get("why"))
        append(line)
        added.append(line)
    return Memory(mem.lines + added) if added else mem


def tick(dry_run=False, peer=True, asks_only=False):
    """Judge, gate, act: {"mode", "mode_why", "decisions": [(stall, line)], "followups", "notes", …}.
    dry_run: the verdicts as an armed tick would reach them, nothing called past the judge and
    nothing written. While the studio brake holds (helmlib.brake_refusal, read here and returned as
    "brake") no Orca is read — the brake freezes Orca serve's tree, and a read would spend ORCA_TIMEOUT
    against it and read nothing — no retry starts, and the caller reads it again before its later passes
    (wharf's, the skippers'), taking the result's when set."""
    t = clock()
    brake = helmlib.brake_refusal()
    m, m_why = mode(t)
    try:
        deadline = float(os.environ.get("STALLS_DEADLINE") or 0)   # epoch; ask poll passes its kill time
    except ValueError:
        deadline = 0
    if dry_run:
        m, m_why = "dry-run", "--dry-run: nothing called, nothing written"
    # S13a: the pass's sight of the brake before the stall road, whose unanswered-relay clock subtracts it:
    # recorded only after, the first braked pass would charge a frozen skipper (the landing review). The
    # caller's second call in the same pass is harmless: an unbraked one moves `pass`, a braked one `seen`
    brake_lines = note_brake(brake, m)
    # the stall road's fence, asked before the judge: a guarded mark read off a torn registry is no mark
    # (the gate's list reads no name then), so a registry torn at either moment sends nothing (S8)
    try:
        road_before = road_open()
    except Exception as e:   # noqa: BLE001
        road_before = (False, "the fence did not read (%s)" % e.__class__.__name__)
    if asks_only:
        res = {"hosts": [helmlib.host()], "stalls": [], "unsure": [], "notes": [], "asks_only": True,
               "unread": {k: True for k in ("hosts", "launches", "orca", "skippers", "canary", "queue", "builders")}}
    else:
        with helmlib.landed_cache_writable(not dry_run):
            res = stalls.judge(peer=peer, orca_held=brake); dry_run or stalls.keep_judged(res, peer)   # the board takes it
    # S8: the judge judges every store it read (the board shows a yard's stalls); the tick acts on none
    # of a host that runs its own tick, and on no peer's while the registry cannot tell (fail closed)
    left = acted_elsewhere(res)
    if left:
        res = dict(res, stalls=[s for s in res["stalls"] if s.get("host") not in left],
                   unsure=[s for s in res["unsure"] if s.get("host") not in left],
                   notes=list(res.get("notes") or []) + [
                       "S8: the stalls of %s are left to %s (%d)" % (", ".join(sorted(left)), "their own tick" if not res.get(
                           "registry_torn") else "nobody this pass — the registry does not read", sum(
                           1 for s in res["stalls"] + res["unsure"] if s.get("host") in left))])
    mem = Memory(read_log())
    write = not dry_run
    followups = [] if asks_only else follow_up(mem, res, t, write, m)
    if followups:
        mem = Memory(mem.lines + followups)
    if not asks_only:
        mem = log_skipped(res, mem, t, write)
    decisions = []
    # judge()'s own reader when it ran this pass (one queue fetch per tick); read only if a stall has a retry the
    # queue may hold (decide)
    qread = (None if asks_only else stalls.LAST_QUEUE_READ) or stalls.QueueRead()
    # stuck-ships S3: where the tick roads lander stops here (the relaunch gate on, the tick not disarmed), a stop of a
    # road's class leaves decide() for its road, on the lander's key; elsewhere it is raised on its landing key as today
    lander_live, lander_off = lander_tick.live(m, LANDER_ROADS)
    lander_live = lander_live and not asks_only
    road_stalls = [s for s in res["stalls"] if s.get("lander_road")] if lander_live else []
    if road_stalls:
        res = dict(res, stalls=[s for s in res["stalls"] if not s.get("lander_road")])

    # the unsure: a permanent raise first (no classifier spent on it), then the memo, then one call per repo
    unsure = []
    ask = []
    for s in res["unsure"]:
        i = ident(s)
        pre = decide(s, mem, t, "dry", label="retry", queued=qread)   # "dry": no live read bar the queue judge() read
        c = mem.classified(i)
        if pre["action"] == "raise":
            unsure.append((s, None, pre))
        elif c:
            unsure.append((s, c, None))
        elif m == "armed" and not (mem.classify_failed_at(i) and t - mem.classify_failed_at(i) < CLASSIFY_AGAIN):
            ask.append((i, s))
            unsure.append((s, "ask", None))
        else:
            failed = mem.classify_failed_at(i)
            unsure.append((s, None, {"action": "raise" if failed else "dry", "would": None if failed else "classify",
                                     "why": "the classifier failed at %s; asked again after %d min" % (hm(failed), CLASSIFY_AGAIN // 60)
                                     if failed else "not armed for action: %s" % CLASSIFIER_NOTE}))
    answers = classify(ask, t) if ask else {}

    todo = [(s, None, None) for s in res["stalls"]] + unsure
    for s, c, pre in todo:
        import stucklib
        if s.get("key_kind") == "landing" and stucklib.revision_holds(s):
            continue
        i = ident(s)
        extra = {}
        if c == "ask":
            c = answers.get(i) or {"error": "no answer"}
            if c.get("error"):
                extra["classifier_error"] = c["error"]
                dec = {"action": "raise", "why": "the classifier failed (%s) — raised; asked again after %d min" % (
                    c["error"], CLASSIFY_AGAIN // 60)}
            else:
                extra["classifier"] = c
                dec = decide(s, mem, t, m, label=c["label"], queued=qread)
        elif isinstance(c, dict):
            dec = decide(s, mem, t, m, label=c.get("label"), queued=qread)
        elif pre is not None:
            dec = pre
        else:
            stuck = lander_live and s.get("class") == "S4" and s.get("key_kind") == "landing" and lander_tick.stuck_key(s)
            # a stuck key relaunches nothing: the chain's start would only be refused (S1's STUCK_RC)
            dec = {"action": "wait", "why": "the lander's key is stuck"} if stuck else decide(s, mem, t, m, queued=qread)
        capped = dec.pop("cap", None) == "retries" and lander_live
        if m != "armed" and dec["action"] != "dry":
            dec = {"action": "dry", "would": dec["action"] if dec["action"] != "go" else dec.get("what"), "why": dec["why"],
                   "queue_unread": dec.get("queue_unread")}
        if brake and dec["action"] == "go":
            # S11: no redispatch, start, relaunch or relay while the studio brake holds: dispatch and the
            # harness do not read it, and a relay to a frozen skipper is no delivery; the retry waits, unspent
            dec = {"action": "wait", "why": "held — the studio brake holds (%s)" % brake}
        # a yard-road relay runs the yard's note (YARD_NOTE_TIMEOUT, an ssh) before the relay itself: both are budgeted,
        # or a tick killed between them leaves a `firing` line that reads as a relay made
        if dec["action"] == "go" and deadline and time.time() + tool_timeout(s, dec.get("what")) + (
                YARD_NOTE_TIMEOUT if (s.get("relay") or {}).get("yard") else 0) > deadline:
            dec = {"action": "wait", "why": "no time left in this tick for %s (ask poll's timeout)" % dec["what"]}
        if dec["action"] == "go":
            if write:
                # the retry is on record before the tool runs: a tick killed mid-call (ask poll's
                # timeout) has still spent it, so the cap and the backoff hold
                firing = dict(base_line(s, t), action="retry", what=dec["what"], attempt=dec["attempt"], why="firing")
                append(firing)
                mem = Memory(mem.lines + [firing])
            line = dict(base_line(s, t), **act(s, dec, t))
            if (s.get("relay") or {}).get("yard"):
                # a yard note made (or tried): yard_drops reads it back, with the session the note named (its row's)
                line["yard"] = dict(s["relay"]["yard"], session=s.get("session"))
            if line["action"] == "refused":
                line["retry_t"] = t   # voids its own `firing` line
            new = True
        else:
            line = dict(base_line(s, t), **{k: v for k, v in dec.items() if v is not None})
            last = mem.last(i)
            new = last is None or (last.get("action"), last.get("would"), last.get("why")) != (line.get("action"), line.get("would"), line.get("why"))
        line.update(extra)
        lander_extra = None
        if lander_live and s.get("class") == "S4" and s.get("key_kind") == "landing":
            cs = lander_tick.chain_stuck(s, line, capped, dec.get("why") == "the lander's key is stuck", m, write, mem)
            if cs:
                line, ls, lline = cs
                if dec["action"] != "go":
                    last = mem.last(i)
                    new = last is None or (last.get("action"), last.get("would"), last.get("why")) != (
                        line.get("action"), line.get("would"), line.get("why"))
                lander_extra = (ls, lline)
        if write and new and m == "armed" and s.get("key_kind") == "step":
            road = dict(skipper_road(s), session=s.get("session"))
            if line["action"] == "retry":
                line["report"] = report(road, s.get("topic"), "blocked", "stalled %s — retry %d of %d at %s" % (
                    s.get("class") or "?", line["attempt"], RETRIES, hm(t)), s.get("branch"))
            elif line["action"] == "raise":
                line["report"] = report(road, s.get("topic"), "blocked", "stalled %s — raised: %s" % (
                    s.get("class") or "?", line["why"][:160]), s.get("branch"))
        if write and new:
            append(line)
            mem = Memory(mem.lines + [line])
        decisions.append((s, line, new))
        if lander_extra:
            ld = []
            mem = lander_tick._record(ld, mem, lander_extra[0], lander_extra[1], t, write)
            decisions += ld

    lander_notes = []
    if lander_live:
        ld, mem = lander_tick.road_decisions(road_stalls, mem, t, m, write, deadline, brake)
        decisions += ld
        # S4's rows, read on the repo's one owning host: a refinish request, or a ship the owner must see
        # the tick's own mode: under the brake each road's drive() answers its pause, so a bound raise stands through
        # it (the S3 fix round's round 2), and pr_rows asks `pr stuck --dry-run` there itself
        pr_named = {}
        # the branches this pass's own stalls drive: a DIRTY row of one is theirs (round 3 of the landing review); a
        # queued entry is a queued step or relaunch (key_kind None), either of which moves the branch; and every landing
        # judge_launches holds with no stall or that runs on a host now (res' launch_held: the follow-up's review)
        pr_held = {(x.get("repo"), x.get("branch")) for x in list(road_stalls) + list(res.get("stalls") or [])
                   + list(res.get("queued") or []) if isinstance(x, dict) and x.get("branch")
                   and (x.get("key_kind") in (None, "landing") or x.get("lander_road"))}
        pr_held |= {tuple(x) for x in res.get("launch_held") or () if isinstance(x, (list, tuple)) and len(x) == 2}
        # the keys whose issue is open now: a DIRTY row keeps a raise that still stands at its head (raise_stands)
        last_state = {}
        for row in read_escalations():
            last_state[row["ekey"]] = row.get("state")
        pr_open = {k for k, v in last_state.items() if v in OPEN_STATES}
        pd, mem, lander_notes, pr_unread = lander_tick.pr_decisions(stalls.repos(), mem, t, m, write, deadline, brake,
                                                                    named=pr_named, held=pr_held, open_keys=pr_open)
        decisions += pd
        # a branch held only by a queue that did not read is no proof it is queued: its repo reads as unread for the
        # pass, so lander_gap keeps a raised DIRTY row's issue as it stands (the landing review's pick A)
        pr_unread = set(pr_unread or ()) | {stalls.repo_name(str(x.get("repo"))) for x in res.get("queued") or ()
                                            if isinstance(x, dict) and x.get("why") == "unreadable queue" and x.get("repo")}
        if pr_unread:
            # repos pr stuck did not answer for: their lander keys' issues are not closed on an absence (lander_gap)
            res = dict(res, unread=dict(res.get("unread") or {}, lander_repos=sorted(pr_unread)))
        lander_notes += lander_tick.upkeep(stalls.repos(), m, write, deadline, brake, named=pr_named, unread=pr_unread)
    elif LANDER_ROADS and any(s.get("lander_road") for s in res["stalls"]):
        lander_notes.append("lander: no road here (%s) — its stops are raised as before" % lander_off)
    if LANDER_ROADS and not lander_live:
        # pr stuck not asked this pass (the relaunch gate off, the tick armed): its rows' issues are not closed on an
        # absence, and reopened once the gate is back (the S3 fix round's round 2)
        res = dict(res, unread=dict(res.get("unread") or {},
                                    lander_repos=sorted({stalls.repo_name(str(r)) for r in stalls.repos()})))

    try:
        drops = [] if asks_only else yard_drops(mem, t, write, m)
    except Exception as e:   # cq: broad-except a failed drop costs its line, never the tick's verdicts
        drops = ["yard drops: the pass failed (%s: %s)" % (e.__class__.__name__, str(e)[:160])]
    notes = list(res.get("notes") or []) + brake_lines + lander_notes + drops
    if qread.bad and not any(str(x).startswith("queue: unreadable") for x in notes):
        notes.append("queue: unreadable (%s) — a dead build it may hold is neither retried nor raised this pass" % qread.bad)
    try:
        size = log_path().stat().st_size
        if size > LOG_WARN:
            notes.append("%s is %.1f MB (R6: a line per changed verdict should keep it small — look)" % (log_path(), size / 1e6))
    except OSError:
        pass
    # skipper-resilience S8: the stall road, after the decisions (never in follow_up) — on a yard only
    try:
        esc = escalate(res, decisions, mem, t, dry=dry_run, road_before=road_before, mode_now=m)
    except Exception as e:   # noqa: BLE001 — the road's fault costs its lines, never the tick's verdicts
        esc = ["escalations: the pass failed (%s: %s)" % (e.__class__.__name__, str(e)[:160])]
    try:
        charters = [] if asks_only else charter_pass(dry=dry_run, road_before=road_before, mode_now=m)
    except Exception as e:   # noqa: BLE001 — the pass's fault costs its lines, never the tick's verdicts
        charters = ["charters: the pass failed (%s: %s)" % (e.__class__.__name__, str(e)[:160])]
    try:
        digests = [] if asks_only else digest_pass(res, dry=dry_run, mode_now=m, decisions=decisions)
    except Exception as e:   # noqa: BLE001 — the pass's fault costs its lines, never the tick's verdicts
        digests = ["digests: the pass failed (%s: %s)" % (e.__class__.__name__, str(e)[:160])]
    return {"mode": m, "mode_why": m_why, "as_of": t, "hosts": res["hosts"], "decisions": decisions,
            "followups": followups, "notes": notes, "log": str(log_path()), "wrote": write, "escalations": esc, "charters": charters,
            "digests": digests,
            "brake": brake, "orca_dead": res.get("orca_dead")}


CLASSIFIER_NOTE = "bin/gate classify %s would say retry or raise" % CLASSIFY_SITE


# ---------------------------------------------------------------------------- the stall road (skipper-resilience S8)
#
# On a yard nobody watches the board, so what the tick raises reaches the owner by the ladder of its kind
# (charterer S3: surfaces.json's notify.stall for a stall, notify.question for a step or a question; a kind
# with no ladder in the file reads the host's old `notify.<host>` row as one rung at ESCALATE_AFTER,
# surfaces.HOST_ROW, sent by bin/ask's notice() as before the ladder). A ladder's machine rung — its
# github-issue rung, or that host row — is the issue machine this block describes: an issue in the config's
# helm/logbook-repo, its body led by helm/mention for the owner's classes only (bin/ask
# push(), or notice() for the host row, which may ring a banner instead), opened at that rung's `after`. Every other rung is a push of its own, fired once per
# message and class (escalations-rungs.json), each a row {…, rung_of, state rung, ladder, rung (its place in
# the owner's list), via, road, why, pushed}; a rung with no road yet says so once, with no row. Quiet hours
# and the hourly cap hold phone-reaching rungs (surfaces.PHONE) and the machine's issue comments, a reopen's
# and a close's alike, but never a silent card's (a machine's class, issue loop S22),
# the cap counting each row's `pushed` once; `when: present` holds a rung until presence is read (charterer S8). An answered question (closed, or answered in its doc) is withdrawn on the second
# pass in a row that reads it answered (one misread never closes it): its issue closed then, no CLEAR_AFTER
# waited, its other rungs offered to their channel's withdraw() and forgotten.
# The issue machine's rows, in escalations.jsonl beside stalls.jsonl, O_APPEND:
#     {t, yard, ekey, plan, step, key, key_kind, kind, src, class, rule, title, guarded, road, issue, state, why}
#     (ekey: kind and key in one string; plus was, was_class, was_open, was_tries, retried, transient,
#     also (older followed issues still open), close_tries, close_left (what a first close left open), reopening (its own, back,
#     its reopen not done), close_failed, close_failed_issues, reopened, silent: its issue was filed with no mention, a machine's class)
#     state  open (the first notify of a key) | class-changed (the class moved, or a silent card is the owner's now: a second issue, which
#            names the first; the first is closed once the second is open, a failed close of it tried once
#            more) | unrouted (the config gives no road: nothing called, re-checked each pass without a
#            row, opened once it does) | closed (the key missing CLEAR_AFTER with its source read: a comment
#            naming what cleared it, then the issue closed; a failed close tried once more)
# One issue per key at a time. Three kinds are wanted, on this host's own store only:
# (each `after` below is the default; the ladder's rungs set it, a skipper's question never under
# RELAY_UNANSWERED; a message whose rungs have no road is unrouted once its first rung is due)
#     stall  a decision whose verdict is raise (dry or not), first seen ESCALATE_AFTER ago — S3 cut after a closing line or with open asks, S5, S6, S7,
#            `skipper won't start`, `start path dead` (a canary beat that fails, orca-launcher S7: G2's
#            raise is the hourly beat's window plus the tick plus these 10 minutes), a spent or refused retry, an unsure one the classifier refused — but
#            never one raised to a live skipper (it hears it), nor a class in NEVER
#     block  a step of a ship the yard holds (a lease here) that waits on the owner as a whole — gated on
#            a decision doc (skipperlib.OWNER_PROGRESS) or a person's task whose deps are done — quiet
#            ESCALATE_AFTER: the yard holds such a step by escalating it, and nothing else (the kind keeps
#            its old word: `step` is dispatch's next-step stall)
#     ask    an open question on such a ship, by S5's owner rule (skipperlib.owners_ask): the owner's —
#            escalated by `helm skipper --escalate`, or asked in mode ask or dnd — after ESCALATE_AFTER;
#            the skipper's, once RELAY_UNANSWERED (the deaf rule's 15 minutes) passes from the relay that
#            reached it; one answered in its doc already, never. An escalation moves an unanswered one's
#            class: a second issue, the first closed
# Who acts: only a yard (a host some scope's `yard` names), only while the registry reads and keel's
# gate can name every guarded repo (helmlib.guard_unread) — both asked before the judge and after —,
# and only a tick armed past its dry hours, run by launchd (no session, not CLAUDE_UNATTENDED), one at a
# time (a lock beside the log). Any other tick prints `would …` (with when each not yet due is) and
# calls nothing; a refused one (not --dry-run) writes only the absences' clock, under the same lock. A guarded repo's escalation names its class and host alone: no ship, task,
# key, holder or run, in the issue or its comments. A failed open is tried once more on the next pass;
# one that fails again stays on the board as a card (helm_render.road_cards), never in a loop. At most
# ESCALATE_MAX issues open in one pass, and no call starts within ESCALATE_LEFT of the tick's kill time.

ESCALATE_AFTER = 10 * 60      # a raised stall's first sight, a quiet owner's step: with the 5-minute tick, G2's 15 min
RELAY_UNANSWERED = 15 * 60    # an open question on a yard's ship (skipperlib.DEAF's 15 minutes)
NEVER = ("braked",)           # the brake is the owner's own hold: never escalated (no judge names this class yet; under the brake S11 holds the Orca read and the tick's own retries)
OPEN_STATES = road_state.OPEN_STATES
followed = road_state.followed
ESCALATE_MAX = 5              # issues opened in one pass at most: the rest wait for the next (a yard's first pass may hold dozens)
ESCALATE_LEFT = 90            # no GitHub call with less of the tick's kill time (STALLS_DEADLINE) left: a close by a note makes 16
PR_SRC = "prs"                # a `pr stuck` row's escalation source: read per repo (lander_gap), never by judge_launches
CLEAR_AFTER = road_state.CLEAR_AFTER   # 10 min: a key closes once it has been missing this long: one pass's glitch never closes and reopens it


def lander_gap(row, unread, ek=None):
    """A `pr stuck` row's lander key (stuck-ships S3, src `prs`) of a repo whose `pr stuck` did not read this pass:
    its absence proves nothing. Scoped to that repo's pr rows (round 2: one repo's standing error kept every launches
    issue open; the S3 fix round's round 1: and every road stall's lander key of that repo, which judge_launches reads
    whatever pr stuck says). A rung entry holds no key: it is read from its ekey, ["stall", key_kind, key]."""
    if not isinstance(row, dict) or row.get("src") != PR_SRC:
        return False
    kind, key = row.get("key_kind"), row.get("key")
    if key is None and ek:
        try:
            parts = json.loads(ek)
        except ValueError:
            parts = None
        if isinstance(parts, list) and len(parts) == 3 and parts[0] == "stall":
            kind, key = parts[1], parts[2]
    return (kind == lander_tick.KEY_KIND and isinstance(key, list) and len(key) > 1
            and key[1] in set(unread.get("lander_repos") or ()))


def src_moved(prev, w):
    """True when an open escalation row's source is not the one its key is wanted from now: a road stall and a pr stuck
    row of one branch share the key [lander, repo, branch], so the row is written again with the current source."""
    return bool(w.get("src")) and prev.get("src") != w.get("src")


def escalations_path():
    return Path(os.environ.get("STALLS_ESCALATIONS") or log_path().with_name("escalations.jsonl"))


# A ladder rung's own rows (charterer S3), keyed by `rung_of`, never `ekey`: a reader from before the ladder
# (a rollback, an open branch's tick or board) takes every row with an ekey as that key's newest state, so a
# rung row under the ekey would read there as the key's issue gone, and open a second one.
RUNG_STATES = ("rung", "withdrawn")


def read_escalations(rungs=False):
    """The stall road's rows with a key: its issue machine's (open, class-changed, unrouted, closed), and
    with RUNGS the ladder's rung rows too (state rung or withdrawn, their `rung_of` read back as `ekey`),
    which the machine never reads."""
    out = []
    for d in read_log(escalations_path()):
        if d.get("ekey") and d.get("state") not in RUNG_STATES:
            out.append(d)
        elif rungs and d.get("rung_of") and d.get("state") in RUNG_STATES:
            out.append(dict(d, ekey=d["rung_of"]))
    return out


def append_escalation(row):
    append(row, escalations_path())


def append_rung(row):
    """A rung row, its key written as `rung_of` (above): never an `ekey` an older reader takes as the key's state."""
    r = {k: v for k, v in row.items() if k != "ekey" and v is not None}
    r["rung_of"] = row.get("ekey") or row.get("rung_of")
    append(r, escalations_path())


def hm_due(t):
    """hm() of a due time, or `never` past what a clock prints (an `after` near MAX_AFTER on a far clock)."""
    try:
        return hm(t)
    except (ValueError, OverflowError, OSError):
        return "never"


def yard_here():
    """True when this host is some scope's yard and the registry reads (helmlib.yard_hosts fails closed)."""
    yards, torn = helmlib.yard_hosts()
    return not torn and helmlib.host() in yards


def road_open(fresh=False):
    """The notification road on yards, the laptop and workers with local standing records.
    A torn registry or unread guarded list holds it; ordinary stall decisions remain the yard's."""
    yards, torn = helmlib.yard_hosts()
    if torn:
        return False, "the registry or this host's node config did not read"
    c = helmlib._common()
    laptop = c.config_line("regatta/laptop") if c else None
    if helmlib.host() not in yards and helmlib.host() != laptop:
        if not asklib.standing_records_here():
            return False, "no yard"
    if helmlib.guard_unread(fresh=fresh):
        return False, "the guarded list did not read (keel's gate, its regatta/guarded or the registry's confidential scopes)"
    return True, None


def act_refusal(mode_now):
    """None when this tick may call GitHub; else why it only says `would …` (the tick's own acting rule:
    armed past its dry hours, launchd's — never a session's tick beside the poll's, never an unattended run)."""
    if mode_now != "armed":
        return "the tick is %s" % mode_now
    if os.environ.get("CLAUDE_UNATTENDED"):
        return "an unattended caller (CLAUDE_UNATTENDED=%s)" % os.environ["CLAUDE_UNATTENDED"]
    if os.environ.get("REGATTA_UNATTENDED"):
        return "an unattended caller (REGATTA_UNATTENDED=%s)" % os.environ["REGATTA_UNATTENDED"]
    if os.environ.get("CLAUDE_CODE_SESSION_ID"):
        return "the tick runs inside session %s: the stall road is launchd's tick's" % os.environ["CLAUDE_CODE_SESSION_ID"][:8]
    return None


def _shown_key(key):
    return json.dumps(key, ensure_ascii=False)


def wanted(res, decisions, mem, t, fetch=True):
    """({ekey: what to escalate}, {"ships": bool, "plans": set, "errors": [...], "answered": set}) — the three
    kinds above, each {kind, key, key_kind, src, class, rule, plan, step, since, after, ready, title, body,
    guarded, ladder, floor, frozen}; what of the yard's ships could not be read this pass (no lease reader:
    ships False; a ship unread: its id); and the ekeys read as answered, or no longer the owner's, this pass.
    FETCH False (a dry or refused pass) makes no D1-A fetch: such a pass calls nothing past the judge."""
    me = helmlib.host()
    deadline = kill_time() or None
    yard = yard_here()
    mine = _owned_hosts(me)
    out = {}
    for s, line, _ in decisions:
        verdict = line.get("would") if line.get("action") == "dry" else line.get("action")
        cls = s.get("class") or "unsure"
        if not yard or verdict != "raise" or str(s.get("host") or "").lower() not in mine or cls in NEVER or s.get("raise_to") in stalls.RAISE_TO_SKIPPER:
            continue
        since = mem.first_t(ident(s)) or t
        ds = line.get("dirty_since")   # a DIRTY row's carried start (lander_tick.dirty_since): the wait began then
        if isinstance(ds, (int, float)) and not isinstance(ds, bool) and 0 < ds <= t:
            since = min(since, ds)
        g = bool(s.get("guarded"))
        if g:   # K6: its class and host, nothing else of it
            title = "stall on %s: %s in a guarded repo" % (me, cls)
            body = ["A stall in a guarded repo on %s has waited %d min: open the board there (`helm board`)." % (me, (t - since) // 60),
                    "", "- class: %s" % cls]
        else:
            ev = [e for e in s.get("evidence") or [] if not e.startswith("record ")][:3]
            title = "stall on %s: %s" % (me, s.get("title") or cls)
            body = ["A stall on %s has waited %d min: %s" % (me, (t - since) // 60, s.get("title")), "",
                    "- key: `%s`" % _shown_key(s.get("key")), "- class: %s — rule: %s" % (cls, s.get("rule"))]
            # day-report places the card by it: a landing's, a Codex run's or a skipper's key names no repo (issue loop S22)
            body += ["Repo: %s" % s["repo"]] if s.get("repo") else []
            body += ["- evidence: %s" % " · ".join(ev)] if ev else []
            body += ["- why raised: %s" % line.get("why")] if line.get("why") else []
            body += ["- board: %s — `helm board` on %s" % (s.get("column") or stalls.column(s), me)]
        src = "orca" if s.get("harness") == "orca" else {"landing": "launches", "lander": "launches", "skipper": "skippers",
                                                        "canary": "canary", "queue": "queue",
                                                        "queue-account": "queue", "builder-starved": "builders"}.get(s.get("key_kind"), "runs")
        if s.get("key_kind") == lander_tick.KEY_KIND and str(s.get("run") or "").startswith(lander_tick.PR_RUN):
            src = PR_SRC   # a pr stuck row (its run `pr:<head>`): its absence counts only where pr stuck read its repo
        ek = _k(["stall", s.get("key_kind"), s.get("key")])
        out[ek] = {"kind": "stall", "key": s.get("key"), "key_kind": s.get("key_kind"), "src": src, "class": cls,
                   "rule": s.get("rule"), "run": s.get("run"), "stop_at": s.get("since"),
                   "plan": s.get("plan"), "step": s.get("task") or s.get("topic"), "since": since,
                   "after": ESCALATE_AFTER, "ready": t - since >= ESCALATE_AFTER, "title": title, "body": body, "guarded": g,
                   "ladder": "stall", "floor": 0, "frozen": 0, "stall": s}
    unread = {"ships": True, "plans": set(), "answered": set(), "document_answers": [], "live_reads": []}
    try:
        import leaselib
        import skipperlib
        ships = []
        leased = set()
        for p, r in leaselib.leases(include_ended=True):
            leased.add(p)
            if not yard:
                unread["plans"].add(p)
                continue
            if leaselib.ended(p):
                continue
            if isinstance(r, dict):
                ships.append((p, r))
            else:
                unread["plans"].add(p)   # a torn lease: its keys are neither opened nor closed this pass
    except Exception:   # noqa: BLE001 — no lease reader: no ship of the yard's read, none of their keys closed
        unread["ships"] = False
        return out, unread
    # S5's owner rule, read once per pass as its own tick reads it (skipperlib's _PASS cache: each ship's
    # merged tasks, each doc's answers)
    saved, skipperlib._PASS = skipperlib._PASS, {}
    try:
        # Typed sessions' ships and shipless relays have no lease. Their local store is the
        # standing record; only their fallback questions/steps are judged here. Never take a
        # ship whose lease is torn, nor a leased ship on the laptop instead of its yard.
        for pid in helmlib.list_plans():
            if pid not in leased:
                ships.append((pid, {"standing": True}))
        for pid, lease in ships:
            if not _ship_wanted(out, pid, lease, me, t, skipperlib, unread.setdefault("errors", []), unread["answered"],
                                deadline, unread["document_answers"], unread["live_reads"], fetch):
                unread["plans"].add(pid)
    finally:
        skipperlib._PASS = saved
    return out, unread


def _ship_wanted(out, pid, lease, me, t, sk, errors=None, answered=None, deadline=None, document_answers=None, live_reads=None,
                 fetch=True):
    """The step and ask kinds of one ship the yard holds, into OUT (wanted()'s); False when it did not read.
    A ship's keys are merged only when all of it read: a raise half-way opens none of them. ANSWERED gains
    the ekey of each of its questions answered (closed, or answered in its doc): withdrawn once two passes in a row read it so."""
    mine, done, settled, observed = {}, set(), [], []
    try:
        ok = _ship_wanted1(mine, pid, lease, me, t, sk, done, deadline, settled, observed, fetch)
    except Exception as e:   # noqa: BLE001 — one malformed or unreadable ship costs its own keys, never the pass
        if errors is not None:
            errors.append(type(e).__name__)   # the class only: a guarded ship's text never reaches the log
        return False
    if ok:
        out.update(mine)
        if answered is not None:
            answered.update(done)
        if document_answers is not None:
            document_answers.extend(settled)
        if live_reads is not None:
            live_reads.extend(observed)
    return ok


STANDING_DAYS = 7   # helm_render's STALL_DAYS: HELM_STALL_DAYS overrides both


def _too_old(since, t):
    """A standing record's question or step opened before this many days ago: a board card, never a new
    mention. Typed ships made before S2 have no lease and live on in the store; the first armed pass on
    the laptop would otherwise mention every one of them (overhead S2's landing review)."""
    try:
        days = float(os.environ.get("HELM_STALL_DAYS") or STANDING_DAYS)
    except ValueError:
        days = STANDING_DAYS
    try:
        return t - float(since) > days * 86400
    except (TypeError, ValueError):
        return False


def _ship_wanted1(out, pid, lease, me, t, sk, answered=None, deadline=None, document_answers=None, live_reads=None,
                  fetch=True):
    asklib.read_budget(deadline)
    try:
        st = helmlib.state(pid)
    except (FileNotFoundError, ValueError):
        return False
    tasks = {x["id"]: x for x in st["tasks"]}
    ship = st.get("topic") or pid
    standing = lease.get("standing", False)
    for task in st["tasks"]:
        asklib.read_budget(deadline)
        settled = _k(["block", [me, pid, task["id"]]])
        if task["status"] in helmlib.ENDED:
            if answered is not None:
                # ended: its step and its questions are settled (an escalated question of a done task included)
                answered.add(settled)
                answered.update(_k(["ask", [me, pid, a["ref"]]]) for a in task["asks"] if a.get("ref"))
            continue
        g = bool(task.get("guarded"))
        prog = str(task.get("progress") or "")
        cls = None
        if task.get("kind") == "human":
            deps = [tasks.get(d) for d in task["deps"]]
            if not all(d and d["status"] in helmlib.BUILT for d in deps):
                continue   # not the owner's turn yet
            cls, since = "person's", max([d.get("updated") or 0 for d in deps] + [task.get("updated") or 0]) or st.get("created") or t
        elif task.get("status") == "waiting" and prog.startswith(sk.OWNER_PROGRESS):
            cls, since = "gated", task.get("updated") or t
        elif answered is not None:
            answered.add(settled)   # no longer waiting on the owner (its gate answered, its person's task done)
        observed = []
        if cls and standing and not asklib.ask_fallback(st, deadline=deadline, observed=observed):
            if live_reads is not None and observed:
                live_reads.append((pid, task["id"], None, clock()))
            continue
        if cls:
            if standing:
                since = max(float(since), float(task.get("live_at") or 0))
            wait = RELAY_UNANSWERED if standing else ESCALATE_AFTER
            key = [me, pid, task["id"]]
            if g:   # K6: no ship, task, plan id or progress
                title = "a guarded step on %s: waits on the owner (%s)" % (me, cls)
                body = ["A step in a guarded repo on %s waits on you: open the board there (`helm board`)." % me, "",
                        "- class: waits on the owner (%s)" % cls]
            else:
                asks = [a["ref"] for a in task["asks"] if a.get("open")]
                title = "%s/%s on %s: waits on the owner (%s)" % (ship, task["id"], me, cls)
                body = ["A step of ship %s on %s waits on you: %s." % (ship, me, prog or "a person's task"), "",
                        "- key: `%s`" % _shown_key(key), "- class: waits on the owner (%s)" % cls]
                body += ["- open questions: %s" % ", ".join(asks)] if asks else []
                body += ["- the ship: `helm show %s` on %s" % (pid, me)]
            out[_k(["block", key])] = {
                "kind": "block", "key": key, "key_kind": "block", "src": "ships", "class": cls, "rule": "waits on the owner",
                "plan": pid, "step": task["id"], "since": since, "after": wait,
                "ready": t - float(since) >= wait, "stale": standing and _too_old(since, t),
                "guarded": g, "title": title, "body": body,
                "ladder": "question", "floor": RELAY_UNANSWERED if standing else 0, "frozen": 0}
            continue   # its questions are the doc's D-items this issue already names
        for a in task["asks"]:
            asklib.read_budget(deadline)
            doc_answered = a.get("open") and asklib.ask_answered(task, a)
            if not a.get("open") or doc_answered:
                # answered in its doc already, or closed: nobody's to chase, and what chased it is withdrawn
                if answered is not None and a.get("ref"):
                    answered.add(_k(["ask", [me, pid, a["ref"]]]))
                if doc_answered and standing and document_answers is not None:
                    document_answers.append((pid, task["id"], a["ref"]))
                continue
            observed, gone = [], []
            if standing and not asklib.ask_fallback(st, a, deadline=deadline, observed=observed, gone=gone):
                if live_reads is not None and observed:
                    live_reads.append((pid, task["id"], a["ref"], clock()))
                continue   # a live read inside the hold: this typed skipper still owns the ask
            # S5's rule (skipperlib.owners_ask): escalated by `helm skipper --escalate`, or asked in mode
            # ask or dnd, the question is the owner's — escalated after ESCALATE_AFTER; else the skipper's,
            # escalated once RELAY_UNANSWERED passes unanswered
            amode = sk.ask_mode(pid, task, a)
            mode = ("escalated" if a.get("escalated") else "mode %s" % amode if amode in sk.OWNER_MODES else
                    "held on a no-pick" if sk.doc_held(a) else None)   # rabbit-holes S5: only the owner releases it
            # the skipper's clock starts at the relay that reached it (a re-hail after a hand-over too), as the
            # deaf rule's; the owner's at the question
            opened = float((None if mode or standing else a.get("relayed_at")) or a.get("opened") or t)
            if standing:
                opened = max(opened, float(a.get("live_at") or 0))
            # S13a: the skipper's clock, as the deaf rule's, is never charged the time the studio brake froze it
            frozen = 0 if mode else helmlib.braked_within(opened, t)
            key = [me, pid, a["ref"]]
            cls = "owner's (%s)" % mode if mode else "unanswered"
            wait = ESCALATE_AFTER if mode and not standing else RELAY_UNANSWERED
            ready = t - opened - frozen >= wait
            stale = standing and _too_old(opened, t)
            if fetch and standing and gone and ready and not stale \
                    and asklib.ask_answered(task, a, fetch=True, deadline=deadline):
                if answered is not None and a.get("ref"):
                    answered.add(_k(["ask", [me, pid, a["ref"]]]))
                if document_answers is not None:
                    document_answers.append((pid, task["id"], a["ref"]))
                continue
            if g:   # K6: no ship, task, ref, holder or text
                title = "a guarded question on %s: %s" % (me, "for the owner" if mode else "unanswered")
                body = ["A question in a guarded repo on %s has waited %d min%s: open the board there (`helm board`)." % (
                    me, (t - opened) // 60, " for you" if mode else " with no answer from its skipper"), "", "- class: %s" % cls]
            else:
                title = "%s/%s on %s: %s %s" % (ship, task["id"], me, a["ref"], "for the owner" if mode else "unanswered")
                body = ["A question on ship %s (%s) has waited %d min on %s%s." % (
                    ship, task["id"], (t - opened) // 60, me, " for you (%s)" % mode if mode else " with no answer from its skipper"), "",
                        "- key: `%s`" % _shown_key(key), "- class: %s" % cls + ("" if standing else " (lease gen %s)" % lease.get("gen")),
                        "- %s — Reversible: %s — Recommended: %s" % (a.get("summary") or a["ref"], a.get("reversible") or "unmarked",
                                                                    a.get("recommended") or "none")]
            out[_k(["ask", key])] = {
                "kind": "ask", "key": key, "key_kind": "ask", "src": "ships", "class": cls,
                "rule": "the owner's question" if mode else "a relay unanswered", "plan": pid, "step": task["id"],
                "since": opened, "after": wait, "guarded": g, "title": title, "body": body,
                "ready": ready, "stale": stale,
                # the ladder (charterer S3): every question the owner's to know of is a `question` message; one the
                # skipper still holds is never pushed before its RELAY_UNANSWERED, whatever a rung's `after`
                "ladder": "question", "floor": wait if standing else 0 if mode else RELAY_UNANSWERED, "frozen": frozen,
                "ask_task": task, "ask_row": a}
    return True


_ASK = None


def ask_mod():
    """bin/ask as a module: the notify seam is its (push(), rung_road(), withdraw(), issue_state()), as the poll's bell is."""
    global _ASK
    if _ASK is None:
        _ASK = _load("ask_for_tick", HERE / "ask")
    return _ASK


def seen_path():
    return state_dir() / "escalations-seen.json"


def rungs_path():
    return state_dir() / "escalations-rungs.json"


def read_rungs():
    return road_state.read_rungs(rungs_path())


def write_rungs(d):
    road_state.write_json(rungs_path(), d)


def phone_pushes(rows, t):
    """How many phone-reaching pushes (surfaces.PHONE) the road made in the hour before T: each row a push
    marks (`pushed`, its time, carried by every later copy of the row) counted once per key, rung and time."""
    import surfaces
    def recent(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool) and t - x < 3600
    sent = {(r.get("ekey"), r.get("rung"), r.get("via"), r.get("pushed")) for r in rows
            if recent(r.get("pushed")) and (r.get("via") or r.get("road")) in surfaces.PHONE}
    # an issue's comments (a clear's close, a follow-up close): a row's `commented`, its time, one push each
    said = {(r.get("ekey"), "commented", r.get("commented")) for r in rows if recent(r.get("commented"))}
    return len(sent | said)


def read_seen():
    try:
        d = json.loads(seen_path().read_text())
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def write_seen(d):
    road_state.write_json(seen_path(), d)


def notes_path():
    return state_dir() / "escalations-notes.json"


def escalation_state(number, state, text, held, t, **how):
    """(ok, why, said): the one road that changes an issue's state, for this tick and tidy's C9 (road_state's set_state)."""
    return road_state.Notes(ask_mod(), notes_path()).set_state(number, state, text, held, t, **how)


def road_lock():
    """road_state's lock beside the rows: one stall road at a time on this host. Yields False when another holds it."""
    return road_state.lock(escalations_path().with_name(".escalations.lock"))


def escalate(res, decisions, mem, t, dry=False, road_before=(True, None), mode_now="armed"):
    """The stall road's pass (the block above): lines. Nothing on a host that is no yard. road_before:
    road_open() as asked before the judge (the guarded marks were read then)."""
    ok_after, why_after = road_open(fresh=True)
    if not road_before[0] or not ok_after:
        why = road_before[1] if not road_before[0] else why_after
        if why == "no yard":
            import stucklib
            return ["stuck ships: board cards only — no yard for the escalation road"] if stucklib.cards() else []
        return ["escalations: none this pass — %s" % why]
    refusal = None if dry else act_refusal(mode_now)
    if dry:
        lines = _escalate(res, decisions, mem, t, True)   # --dry-run writes nothing
    elif refusal:
        # a refused pass keeps the absences' clock (local state, no call), so the next acting pass
        # never judges a key gone from a stale memory — under the lock, or a stale read it holds
        # would overwrite what the acting pass just wrote; locked out, it writes nothing
        with road_lock() as got:
            lines = _escalate(res, decisions, mem, t, True, keep=got)
    else:
        with road_lock() as got:
            if not got:
                return ["escalations: another tick holds the stall road — none this pass"]
            lines = _escalate(res, decisions, mem, t, False)
    if refusal and lines:
        lines.append("escalations: nothing called — %s" % refusal)
    return lines


def charter_pass(dry=False, road_before=(True, None), mode_now="armed"):
    """The charter pass (charterer S4, charterlib.report_pass): lines. A yard's, behind the stall road's fence
    and lock and its acting rule (armed past its dry hours, launchd's); any other tick prints `would …` and
    calls nothing. Nothing on a host that is no yard."""
    yards, torn = helmlib.yard_hosts()
    me = (helmlib.host() or "").lower()
    if not torn and me not in {y.lower() for y in yards}:
        return []
    ok_after, why_after = (False, "the registry or this host's node config did not read") if torn else road_open(fresh=True)
    if not road_before[0] or not ok_after:
        why = road_before[1] if not road_before[0] else why_after
        return [] if why == "no yard" else ["charters: none this pass — %s" % why]
    import charterlib
    refusal = None if dry else act_refusal(mode_now)
    if dry or refusal:
        lines = charterlib.report_pass(dry=True)   # as escalate(): the refusal is said only beside a line it holds back
        return lines + (["charters: nothing called — %s" % refusal] if refusal and lines else [])
    with road_lock() as got:
        if not got:
            return ["charters: another tick holds the stall road — none this pass"]
        return charterlib.report_pass()


def digest_pass(res, dry=False, mode_now="armed", decisions=()):
    """The run-end digest (framework overhead S3, digestlib): lines. Every end this tick judges — never one of a
    host whose own tick judges it (acted_elsewhere's rule, over the ends) — is written once to its ship and the
    board, and its skipper hailed only where a decision is owed; a hail or a Talk send waits for a tick that may act
    (act_refusal), the local write does not."""
    import digestlib
    # the tick's own verdict on each end's stall, never the judge's first word: a retry the gates turned into a raise
    # (retries spent, no depth, refusals, the classifier's no) is a decision owed, dry or not
    raised = {(s.get("host"), s.get("run")): s for s, line, _ in decisions or ()
              if line.get("action") == "raise" or (line.get("action") == "dry" and line.get("would") == "raise")}
    ends = []
    for e in res.get("ends") or []:
        s = raised.get((e.get("host"), e.get("run")))
        if s and (e.get("stall") or {}).get("action") != "raise":
            e = dict(e, stall={"class": s.get("class"), "rule": s.get("rule"), "action": "raise",
                               "raise_to": s.get("raise_to") or "owner"})
        ends.append(e)
    left = acted_elsewhere({"stalls": ends, "unsure": [], "registry_torn": res.get("registry_torn"),
                            "self_judging": res.get("self_judging")})
    return digestlib.digest_pass([e for e in ends if e.get("host") not in left], dry=dry,
                                 refusal=None if dry else act_refusal(mode_now))


def _escalate(res, decisions, mem, t, dry, keep=False):
    """seen (escalations-seen.json) holds, per key, [last pass it was present, first pass it was missing
    with its source read, whether the last miss read it answered]: a key closes once missing CLEAR_AFTER and
    on two passes in a row (or on two answered passes in a row, with no wait), so a stale
    memory (a stretch of refused or fenced passes) never closes it on one miss. keep: write it on a dry pass."""
    me = helmlib.host()
    want, ships_unread = wanted(res, decisions, mem, t, fetch=not dry)   # a dry or refused pass fetches nothing
    if not dry:
        # Under the road lock, remember a document-only answer too. A later relay of this
        # item starts a new hold; an unanswered replay still keeps its original opening time.
        for pid, task, ref in ships_unread.get("document_answers") or ():
            helmlib.append_event(pid, {"task": task, "answered": ref, "from": "document", "t": t})
        for pid, task, ref, seen in ships_unread.get("live_reads") or ():
            helmlib.append_event(pid, {"task": task, "ask_live": ref, "t": seen} if ref else {"task": task, "step_live": True, "t": seen})
    if ships_unread.get("errors"):
        lines_pre = ["escalations: %d ship(s) did not read (%s) — their keys kept" % (
            len(ships_unread["errors"]), ", ".join(sorted(set(ships_unread["errors"]))))]
    else:
        lines_pre = []
    last = {}
    rows_all = read_escalations(rungs=True)   # the log read once a pass: the machine's rows, and the rungs' below
    for row in rows_all:
        if row.get("state") not in RUNG_STATES:
            last[row["ekey"]] = row
    import stucklib
    if res.get("asks_only"):
        stuck_reset, stuck_unread = set(), stucklib.ALL
    else:
        want, stuck_reset, stuck_unread = stucklib.reconcile(want, last, t)
    for ek, w in want.items():
        w.update(yard=me, ekey=ek)   # the writer its subject line names (asklib.escalation_subject)
    # the subject each issue was filed under, for its rows whatever they carry since; one filed before S35 has none
    filed = {r["issue"]: r["subject"] for r in rows_all if isinstance(r.get("subject"), dict) and r["subject"].get("writer")
             and isinstance(r.get("issue"), int)}
    seen = read_seen()
    try:
        deadline = float(os.environ.get("STALLS_DEADLINE") or 0)
    except ValueError:
        deadline = 0
    lines, opened, held = lines_pre, 0, set()   # held: the messages a full pass left for the next
    import surfaces
    # the ladder (charterer S3): each kind's rungs, quiet hours and cap, read once a pass from one snapshot.
    # A ladder's machine rung — its github-issue rung, or the host row read as one (surfaces.HOST_ROW, sent by
    # notice() as before the ladder) — is the issue machine below (open, class-changed, reopen, close); every
    # other rung is a push of its own, fired once per message and class (escalations-rungs.json), one row each
    held_all = {"hours": None, "except": set(), "bad": True}   # every phone rung held: what will not read never widens
    snap = surfaces.snapshot()   # one version of the file for every read below
    torn = surfaces.notify_unreadable(text=snap)
    ladders, quiet, cap, typos, row_phone = {}, held_all, 0, {}, True
    if not torn:
        try:
            n_ = surfaces.load(text=snap)["notify"]
            ladders = {lk: surfaces.ladder(lk, me, text=snap, legacy_after=ESCALATE_AFTER) for lk in surfaces.LADDER_KINDS}
            row_phone = "github-issue" in surfaces.host_row(n_, me)   # notice() may open an issue: the row reaches a phone
            quiet, cap = surfaces.quiet(text=snap), surfaces.cap(text=snap)
            # a rung that does not read is dropped by ladder() (it narrows to nothing, never widens): named every
            # pass below, and in the reason of a message it leaves without a road
            typos = {lk: [b for b in surfaces.validate_ladders(n_) if b.startswith("notify.%s" % lk)] for lk in surfaces.LADDER_KINDS}
        except Exception as e:   # noqa: BLE001 — a seam that will not read holds every rung, its closes too, never fails the pass
            ladders, quiet, cap, typos, row_phone = {}, held_all, 0, {}, True
            torn = "the notify seam did not read (%s)" % (str(e) or type(e).__name__)
    if torn:
        # held, not unrouted: no rung this pass, and no message written as having no road (the file is the fault)
        lines.append("escalations: %s — every rung held until it reads, a banner and an issue's comments too (`ask backends` names it)" % torn)
    if quiet.get("bad") and not torn:
        lines.append("escalations: notify.quiet does not read — every phone rung held until it does (`ask backends` names it)")
    if cap == 0 and not torn:
        lines.append("escalations: notify.cap does not read — every phone rung held until it does (`ask backends` names it)")
    for lk in surfaces.LADDER_KINDS:
        for b in typos.get(lk) or ():
            lines.append("escalations: %s — that rung dropped until it reads (`ask backends` names it)" % b)
    rungs = read_rungs()
    pushes = phone_pushes(rows_all, t)
    answered = set(ships_unread.get("answered") or ()) - set(want)

    roadc = {}

    def road(via, w=None):
        """bin/ask's road for a rung, asked once per channel a pass (it reads the config dir): the host row's
        is stall_road(), the backends notice() walks; a channel's is rung_road(). The charterer's is also per
        message W (charterer S4): its ship needs a charterer, and a guarded one has none."""
        if via not in roadc:
            roadc[via] = ask_mod().stall_road(me) if via == surfaces.HOST_ROW else ask_mod().rung_road(via)
        if via == "charterer" and w is not None and roadc[via][0]:
            k = (via, w.get("plan"), bool(w.get("guarded")))   # a ship's charterers, read once a pass per ship
            if k not in roadc:
                import charterlib
                roadc[k] = charterlib.road(w)
            return roadc[k]
        return roadc[via]

    def kind_of(row):
        """The ladder a row's message is on: its own `ladder`, else (a row from before the ladder) by its kind."""
        return row.get("ladder") or ("question" if row.get("kind") in ("ask", "block") else "stall")

    def machine(lad):
        """(index, rung) of a ladder's machine rung — its github-issue rung or the host row — or (None, None)."""
        return next(((i, r) for i, r in enumerate(lad) if r["via"] in ("github-issue", surfaces.HOST_ROW)), (None, None))

    silent_issues = {r.get("issue") for r in rows_all if isinstance(r.get("issue"), int) and r.get("silent")}

    def card_silent(title):
        cm = getattr(ask_mod(), "class_mentions", None)
        return not cm(title, ("stall",)) if callable(cm) else False

    def quiet_note(num, text):
        qf = getattr(ask_mod(), "quiet", None)
        return qf(text) if num in silent_issues and callable(qf) else text

    notes = road_state.Notes(ask_mod(), notes_path())

    def late_note(num, kind):
        nonlocal pushes
        pushes += 1
        append_escalation(road_state.note_row(t, me, num, kind))

    def turn(num, state, text, row, w=None):
        """escalation_state() for ROW's issue NUM: (ok, why, said). A row fenced since names no subject again."""
        shut = any(x.get("guarded") or x.get("scoped") for x in (row, w or {}, (w or {}).get("stall") or {}))
        ok, why, said = escalation_state(int(num), state, quiet_note(num, text), None if shut else filed.get(num), t, w=w,
                                      kind=kind_of(row), silent=num in silent_issues, ekey=row.get("ekey") or "")
        if ok and why:
            lines.append("escalation: #%s %s" % (num, why))
        if said and state == "open" and not ok and num not in silent_issues:
            late_note(int(num), kind_of(row))
        return ok, why, said and num not in silent_issues

    def hold(kind, rung, silent=False):
        """Why RUNG of a KIND message holds this pass, or None: presence unread, quiet hours, the hourly cap."""
        if torn:
            return "the notify seam does not read"
        if rung.get("when") == "present":
            return "until the owner is at the Mac (presence is read from charterer S8)"
        phone = not silent and (rung["via"] in surfaces.PHONE or (rung["via"] == surfaces.HOST_ROW and row_phone))
        if phone:
            if surfaces.in_quiet(t, kind, q=quiet):
                return "quiet hours" if not quiet.get("bad") else "notify.quiet does not read"
            if cap is not None and pushes >= cap:
                return "the cap of %d an hour" % cap if cap else "notify.cap does not read"
        return None

    def issue_hold(kind, silent=False):
        """Why a comment or close on a KIND issue holds (none for a silent card, S22)."""
        return hold(kind, {"via": "github-issue"}, silent=silent)

    def due(w, rung):
        return float(w["since"]) + float(w.get("frozen") or 0) + max(float(w.get("floor") or 0), rung["after"])

    def fire_rungs(ek, w, lad):
        """Every rung of W's ladder LAD but its machine rung: fired once each per class when due, unless held.
        A class seen before keeps what it fired (a stall flipping between two classes never rings twice); a
        push that fails is tried once more on the next pass; pushes share the pass's ESCALATE_MAX."""
        nonlocal pushes, opened
        ent = rungs.get(ek) if isinstance(rungs.get(ek), dict) else {"first": t}
        for k in ("fired", "tries", "noroad", "asked"):
            if not isinstance(ent.get(k), dict):
                ent[k] = {}   # absent, or null in the file (read_rungs lets null by): an empty map
        done = ent["fired"].setdefault(w["class"], [])
        tries = ent["tries"].setdefault(w["class"], {})
        asked = ent["asked"].setdefault(w["class"], [])   # the charterer sessions this class's push reached (charterer S4)
        ent.update(t=t, **{f: w.get(f) if isinstance(w.get(f), str) else None for f in ("src", "plan")})   # what read_rungs reads
        for k in ("missed", "answered"):
            ent.pop(k, None)   # present: neither a miss nor an answer to count
        rungs[ek] = ent
        kind = w.get("ladder") or "stall"
        for r in lad:
            via = r["via"]
            if via in ("github-issue", surfaces.HOST_ROW) or via in done or t < due(w, r):
                continue
            why = hold(kind, r)
            if why:
                if dry:
                    say(w, "would push", " via %s — held: %s" % (via, why))
                continue
            ok, why = road(via, w)
            if not ok and r.get("implicit"):
                continue   # the charterer a file with no ladder implies: no road yet, nothing to say
            if not ok:
                # no road for this channel: nothing called, no row (nothing was pushed). Never marked fired, so a
                # road that appears later is taken on that pass; said once per message and class
                if dry:
                    say(w, "would push", " via %s — %s" % (via, why))
                    continue
                said_ = ent["noroad"].setdefault(w["class"], [])
                if via not in said_:
                    lines.append("escalation: %s — rung %s" % (w.get("title"), why))
                    said_.append(via)
                continue
            if dry:
                say(w, "would push", " via %s" % via)
                continue
            if opened >= ESCALATE_MAX or late():
                held.add(ek)
                continue
            opened += 1
            n = ask_mod().push(via, w["title"], "\n".join(w["body"]), msg=dict(w, asked=list(asked)))
            delivered = n["road"] != "none"
            asked.extend(x for x in n.get("asked") or [] if isinstance(x, str) and x not in asked)
            tries[via] = tries.get(via, 0) + 1
            # a push that reached only some of a ship's charterers stays due: the rest are asked once more next pass
            if (delivered and n.get("complete", True)) or tries[via] >= 2:
                done.append(via)
            if delivered and via in surfaces.PHONE:
                pushes += 1
            append_rung(row_of(ek, w, "rung", n["road"], n["issue"], n["said"], rung=r["at"], via=via,
                               pushed=t if delivered else None, retried=True if tries[via] > 1 else None,
                               asking=ent.get("first")))   # which asking fired it: the board's names start again
            write_rungs(rungs)   # what fired is kept at once: a pass killed after this never pushes it again
            if delivered:
                say(w, "pushed", " via %s: %s" % (via, n["road"] + (" #%s" % n["issue"] if n["issue"] else "")))
            else:
                lines.append("escalation: %s — push via %s failed: %s (%s)" % (
                    w.get("title"), via, n["said"], "tried once more next pass" if tries[via] < 2 else "not tried again"))

    def row_of(ek, w, state, road, issue, why, **kw):
        r = {"t": t, "yard": me, "ekey": ek, "plan": w.get("plan"), "step": helmlib.step_id(w), "key": w.get("key"),
             "key_kind": w.get("key_kind"), "kind": w.get("kind"), "src": w.get("src"), "class": w.get("class"),
             "rule": w.get("rule"), "title": w.get("title"), "guarded": bool(w.get("guarded")),
             "road": road, "issue": issue, "state": state, "why": why, "ladder": w.get("ladder")}
        if w.get("run") is not None:
            r["run"] = w["run"]
        if w.get("silent"):
            r["silent"] = True
        if w.get("stop_at") is not None:
            r["stop_at"] = w["stop_at"]
        if w.get("stuck"):
            r.update({k: w[k] for k in ("stuck", "episode", "label_since", "repo_path", "branch", "since", "findings",
                                       "label_action", "label_event", "action_done", "revision", "revision_sent", "labels_offered", "caps_reset", "source_tip", "action_error", "action_at", "reset_id", "reset_from") if k in w})
            r["state"] = "stuck" if state in OPEN_STATES else state
        r.update({k: v for k, v in kw.items() if v is not None})
        return r

    def say(w, prefix, extra=""):
        lines.append("%s %s%s" % (prefix, w.get("title"), extra))

    def late():
        return bool(deadline) and deadline - time.time() < ESCALATE_LEFT

    # S8 acts only through the existing issue road, inside its lock and fences. Reset is
    # evidence, not an absence: it closes even if an old stop or an unread census remains.
    for ek, prev in list(last.items()):
        if prev.get("state") not in OPEN_STATES or not prev.get("stuck"):
            continue
        if stucklib.unread(stuck_unread, ek):
            want.pop(ek, None)
            if stuck_unread is not stucklib.ALL:
                lines.append("stuck ships: %s — its repo no longer resolves here; its issue waits" % " ".join(map(str, prev.get("key") or [ek])))
            continue
        prev_silent = prev.get("issue") in silent_issues or bool(prev.get("silent"))
        if dry or late() or issue_hold(kind_of(prev), silent=prev_silent) or helmlib.brake_refusal() or res.get("asks_only"):
            continue
        def save_stuck(row):
            last[ek] = dict(row, t=t)
            append_escalation(last[ek])
        w = want.get(ek)
        if w and w.get("episode") != prev.get("episode"):
            # A reset followed by another cap between ticks is a fresh episode.
            ok, why, said = turn(prev["issue"], "closed", "The previous stuck episode was reset.", prev) if prev.get("issue") else (True, None, False)
            if not ok:
                want.pop(ek, None)
                lines.append("stuck ships: the previous episode's issue could not be closed")
                continue
            pushes += 1 if said else 0
            save_stuck(dict(prev, state="closed", commented=t if said else prev.get("commented")))
            rungs.pop(ek, None)
            continue
        if ek not in stuck_reset and stucklib.merged(ask_mod(), prev):
            stuck_reset.add(ek)
            want.pop(ek, None)
        if ek in stuck_reset or not prev.get("issue"):
            continue
        row, done, why = stucklib.take(ask_mod(), prev, save_stuck, late)
        if done:
            stuck_reset.add(ek)
            want.pop(ek, None)
        elif why:
            if row.get("label_action") and row.get("action_error") != why:
                save_stuck(dict(row, action_error=why))
            lines.append("stuck ships: #%s — %s" % (prev["issue"], why))

    # under a cap the newest message goes first (the rest wait for the next hour); else the key order as before
    order = sorted(want.items(), key=(lambda kv: (-float(kv[1]["since"]), kv[0])) if cap is not None else (lambda kv: kv[0]))
    for ek, w in order:
        seen[ek] = [t, None]   # present: no absence to count
        if w.get("stale") and (last.get(ek) or {}).get("state") not in OPEN_STATES:
            continue   # a standing record's question or step past the horizon: a card, never a new rung (an open issue stays)
        kind = w.get("ladder") or "stall"
        lad = ladders.get(kind) or []
        fire_rungs(ek, w, lad)
        _, gr = machine(lad)
        legacy = bool(gr and gr.get("legacy"))
        # a rung that can reach the owner this pass: a road here, and no presence to wait for (unread until S5).
        # A machine rung held for presence, with no other rung that can reach, is unrouted and said, never held mute
        w_silent = card_silent(w.get("title"))
        routable = any(road(r["via"], w)[0] and r.get("when") != "present" for r in lad)
        if gr and (routable or gr.get("when") != "present"):
            w = dict(w, after=max(float(w.get("floor") or 0), gr["after"]), ready=t >= due(w, gr), rung=gr["at"])
            road_ok, road_why = road(gr["via"])
            gh_hold = hold(kind, gr, silent=w_silent)
        elif not torn and not routable:
            whys = [why if not ok else "%s: held until the owner is at the Mac (presence is read from charterer S8)" % r["via"]
                    for r, (ok, why) in ((r, road(r["via"], w)) for r in lad if not r.get("implicit"))
                    if not ok or r.get("when") == "present"]
            whys += typos.get(kind) or []
            road_ok, gh_hold = False, None
            road_why = "no rung with a road in notify.%s%s" % (kind, " (%s)" % "; ".join(whys) if whys else "")
            if lad:
                first = min(lad, key=lambda r: due(w, r))
                w = dict(w, after=max(float(w.get("floor") or 0), first["after"]), ready=t >= due(w, first))
        else:
            road_ok, road_why, gh_hold = None, None, None   # its rungs are pushes only: no issue for it
        prev = last.get(ek) or {}
        prev_silent = prev.get("issue") in silent_issues or bool(prev.get("silent"))
        # a machine's card that is now the owner's (S5's owner is in its gate, not its class) is a move, open or closed:
        # a new issue that mentions follows the silent one. Its own title must still read silent, or a pass whose class
        # table does not read would file every card again; a stuck ship keeps one issue, where the owner's labels are read
        woke = prev_silent and not w_silent and card_silent(prev.get("title")) and not (w.get("stuck") and prev.get("stuck"))
        if w.get("stuck") and prev.get("state") in OPEN_STATES and not prev.get("stuck") and not woke:
            # A generic raise can reach its cap later: retain that issue and offer the label roads there.
            if not dry:
                if issue_hold(kind, silent=prev_silent) or late():
                    continue   # promotion is a notification unless silent; retry once delivery is allowed
                if prev.get("issue"):
                    st, _, why = ask_mod().gh_api("POST", "/repos/%s/issues/%s/comments" % (ask_mod().logbook()[0], prev["issue"]),
                                                  {"body": asklib.with_subject(w, "Stuck past the caps. The configured owner may label `drop` or `architect`.")})
                    if why:
                        continue
                    if not prev_silent:
                        pushes += 1
                        prev = dict(prev, commented=t)
                prev = dict(prev, state="stuck", **{k: w[k] for k in ("stuck", "episode", "label_since", "repo_path", "branch", "source_tip", "findings", "since", "stop_at") if k in w})
                append_escalation(prev)
                last[ek] = prev
        state = prev.get("state")
        is_open = state in OPEN_STATES
        carry = []
        if is_open and gr and not legacy and prev.get("road") == "banner":
            is_open = False
            carry = road_state.unclosed(prev, list(prev.get("close_left") or [])) if prev.get("close_tries") else followed(prev)
        same = (prev.get("class") == w["class"] or bool(w.get("stuck") and prev.get("stuck"))) and not woke
        own = prev.get("issue") if prev.get("road") == "github-issue" else None
        if is_open and not dry and (prev.get("close_tries") or own and (prev.get("reopening") or notes.back(own, filed.get(own), cut=True))):
            # back before its close's retry, or a pass was cut as it closed: its own issue is reopened, held only when it reaches the phone
            left = set(road_state.unclosed(prev, list(prev.get("close_left") or []))) if prev.get("close_tries") else set(followed(prev) + ([] if prev.get("reopening") else [own]))
            own_silent = own in silent_issues or prev_silent
            narrowed = dict(was_open=True if prev.get("was_open") and prev.get("was") in left else None,
                            also=[n for n in (prev.get("also") or []) if n in left] or None)
            owes = own in left and notes.back(own, filed.get(own))   # its `cleared` is out: the row's `open` must follow
            reopen_hold = late() or (None if own_silent else gh_hold) or issue_hold(kind, silent=own_silent)
            if own and (own not in left or owes) and reopen_hold:
                if (prev.get("was_open"), prev.get("also")) != (narrowed["was_open"], narrowed["also"]):
                    prev = dict(prev, t=t, **narrowed)
                    append_escalation({k: v for k, v in prev.items() if v is not None})
            else:
                fix = {}
                if own and (own not in left or owes):
                    ok, why, said = turn(own, "open", "Back on %s: %s" % (me, w["title"]), prev, w)
                    if ok is None:
                        lines.append("escalation: #%s not reopened yet (%s) — tried once more next pass" % (own, why))
                        append_escalation(dict(prev, t=t, reopening=own))   # it may open yet (notes.finish): the clear closes it too
                        continue
                    if ok and said:
                        pushes += 1
                        fix = {"pushed": t, "via": "github-issue"}
                    elif not ok:
                        lines.append("escalation: #%s not reopened (%s) — a new notify instead" % (own, why))
                        fix = {"transient": True, "retried": None}
                prev = dict(prev, t=t, close_tries=None, close_left=None, close_failed=None, close_failed_issues=None, reopening=None, **dict(narrowed, **fix))
                append_escalation({k: v for k, v in prev.items() if v is not None})
        # followed issues still open after their close failed: tried once more, then carded
        follow_silent = all(n in silent_issues for n in followed(prev))
        if is_open and prev.get("issue") and (prev.get("was_open") or prev.get("also")) and not prev.get("was_tries") \
                and not dry and not late() and not issue_hold(kind, silent=follow_silent):
            failed, some = [], False
            for n in followed(prev):
                ok, why, said = turn(n, "closed", "The class moved to %s: followed in #%s." % (prev.get("class"), prev.get("issue")), prev)
                some = some or said
                if not (ok and why):   # left open: said by turn()
                    lines.append("escalation: #%s %s" % (n, "closed" if ok else "not closed again (%s) — carded" % why))
                if not ok:
                    failed.append(n)
            was_left = prev.get("was") if prev.get("was_open") and prev.get("was") in failed else None
            pushes += 1 if some else 0
            prev = dict(prev, t=t, was_open=True if was_left else None, also=[n for n in failed if n != was_left] or None,
                        was_tries=1 if failed else None, commented=t if some else prev.get("commented"),
                        why="#%s not closed; left open" % ", #".join(map(str, failed)) if failed else prev.get("why"))
            append_escalation({k: v for k, v in prev.items() if v is not None})
        # a failed open that was no config absence (the API down, a refused token) is tried once more
        retry = is_open and same and prev.get("transient") and not prev.get("retried")
        if road_ok is None:
            continue   # a ladder with no github-issue rung: the open issue (a config changed since) closes as it clears
        if is_open and same and not retry and not dry and src_moved(prev, w):
            # a road stall and a pr stuck row of one branch share this key: its source is the one holding it now, so
            # lander_gap judges the gap on it, never on the opener's (the S3 fix round's round 2)
            prev = dict(prev, t=t, src=w["src"])
            append_escalation({k: v for k, v in prev.items() if v is not None})
        if (is_open and same and not retry) or (not w["ready"] and not is_open):
            if dry and not w["ready"] and not is_open:
                say(w, "would escalate", " (due %s)" % hm_due(float(w["since"]) + float(w.get("frozen") or 0) + w["after"]))
            continue
        moved = is_open and not same
        # the same key and class back after it cleared: its own issue reopened, never a second
        back = state == "closed" and same and not prev.get("stuck") and prev.get("road") == "github-issue" and prev.get("issue")
        # back after a clear, the issues its close left open (carded) are carried, still carded
        left_open = [n for n in (prev.get("close_failed_issues") or []) if n != prev.get("issue")] if state == "closed" else []
        if not road_ok:
            if is_open or carry:
                # the config lost its road: the open issue stays the stall's (the banner row with what it follows,
                # when an issue rung has no road yet), nothing called
                continue
            # no road by the config: nothing called; one row, re-checked each pass without another
            if not (state == "unrouted" and same and prev.get("why") == road_why):
                if dry:
                    say(w, "would escalate", ": no road — %s" % road_why)
                    continue
                append_escalation(row_of(ek, w, "unrouted", "none", None, road_why))
                say(w, "escalated", ": none — %s" % road_why)
            continue
        if gh_hold:
            # quiet hours, the cap or presence hold its issue: nothing opened (a class move's second issue
            # neither); it opens on the first pass they allow
            if dry:
                say(w, "would escalate", " — held: %s" % gh_hold)
            continue
        back_hold = issue_hold(kind, silent=prev_silent) if back else None
        if back_hold:
            # the reopen's comment reaches the phone unless silent, whatever the rung that would send a new one
            if dry:
                say(w, "would escalate", " — held: %s" % back_hold)
            continue
        if dry:
            say(w, "would escalate", " (the class moved from %s)" % prev.get("class") if moved else
                " (#%s reopened)" % prev["issue"] if back else " (tried once more)" if retry else "")
            continue
        if opened >= ESCALATE_MAX or late():
            held.add(ek)
            continue
        opened += 1
        if back:
            ok, why, said = turn(prev["issue"], "open", "Back on %s: %s" % (me, w["title"]), prev, w)
            if ok is None:
                lines.append("escalation: #%s not reopened yet (%s) — tried once more next pass" % (prev["issue"], why))
                continue
            if ok:
                append_escalation(row_of(ek, w, "open", "github-issue", prev["issue"], "back after it cleared", reopened=True,
                                         also=left_open or None, was_tries=1 if left_open else None, rung=w.get("rung"),
                                         via="github-issue", pushed=t if said else None,
                                         silent=True if prev_silent else None))
                pushes += 1 if said else 0
                say(w, "escalated", ": github-issue #%s, reopened" % prev["issue"])
                continue
            lines.append("escalation: #%s not reopened (%s) — a new notify instead" % (prev["issue"], why))
        was = (prev.get("issue") or prev.get("was")) if moved else prev.get("was") if retry and prev.get("was_open") else None
        also = [n for n in followed(prev) if n != was] if moved else list(prev.get("also") or []) if retry else left_open
        also = also + [n for n in carry if n not in also and n != was]
        from_cls = prev.get("class") if moved else prev.get("was_class")
        body = list(w["body"])
        # (S5 keeps its class when its gate becomes the owner's: "The class moved" opens every such close, S13's table reads it)
        move = "from %s to %s" % (from_cls, w["class"]) if from_cls != w["class"] else "to the owner: it now waits on you"
        if was:
            body += ["", "The class moved %s: this follows #%s." % (move, was)]
        body += ["", "The yard's tick opened this (helm tick, the stall road) and closes it when this clears."]
        subject = asklib.filed_subject(w)
        issue_body = asklib.subject_text(subject, "\n".join(body))
        n = ask_mod().notice(w["title"], issue_body, kind="stall", host=me) if legacy else \
            ask_mod().push("github-issue", w["title"], issue_body)
        new_state = "class-changed" if (moved or (retry and state == "class-changed")) else "open"
        row_silent = bool(w_silent and n["road"] == "github-issue")
        row = row_of(ek, w, new_state, n["road"], n["issue"],
                     n["said"] if n["road"] == "none" else "the class moved from %s" % from_cls if moved else w["rule"],
                     was=was, was_class=from_cls if was else None, retried=True if retry else None,
                     transient=True if n["road"] == "none" else None, also=also or None,
                     was_tries=1 if left_open and not moved and not retry else None, rung=w.get("rung"),
                     via=None if legacy else "github-issue", legacy=True if legacy else None,
                     pushed=t if n["road"] != "none" and not row_silent else None, silent=True if row_silent else None,
                     subject=subject if n["issue"] and subject and subject.get("writer") else None)
        if row.get("subject"):
            filed[n["issue"]] = row["subject"]
        # the issues it follows are closed only once this one is open: a stall is never left with none. The row is
        # written first, its followed issues still open, so a kill before the closes leaves no issue that no row names
        if n["issue"]:
            if row_silent:
                silent_issues.add(n["issue"])
            else:
                pushes += 1
        if was:
            row["was_open"] = True
        append_escalation(row)
        todo = ([was] if was else []) + also
        todo_silent = all(f in silent_issues for f in todo)
        if (was or carry) and n["issue"] and not late() and not issue_hold(kind, silent=todo_silent):
            failed, some = [], False
            for f in todo:
                ok, why, said = turn(f, "closed", "The class moved %s: followed in #%s." % (move, n["issue"]), prev)
                some = some or said
                if not ok:
                    failed.append(f)
                    lines.append("escalation: #%s not closed (%s) — tried once more next pass" % (f, why))
            pushes += 1 if some else 0
            row = dict(row, was_open=True if was in failed else None, also=[f for f in failed if f != was] or None,
                       commented=t if some else None)
            append_escalation({k: v for k, v in row.items() if v is not None})
        say(w, "escalated", ": %s%s" % (n["road"], " #%s" % n["issue"] if n["issue"] else " — %s" % n["said"]))
    if held:
        lines.append("escalations: %d more wait for the next pass (at most %d a pass, and none past the tick's kill time)"
                     % (len(held), ESCALATE_MAX))

    # a key's absence counts only where its source was read this pass
    unread = res.get("unread") or {}
    gaps = {"runs": not res.get("hosts") or bool(unread.get("hosts")), "launches": bool(unread.get("launches")),
            "orca": bool(unread.get("orca")), "skippers": bool(unread.get("skippers")), "canary": bool(unread.get("canary")),
            "queue": bool(unread.get("queue")), "builders": bool(unread.get("builders")),
            "ships": not ships_unread["ships"]}
    unlanded_skips = {_k(["stall", x.get("key_kind"), x.get("key")])
                      for x in res.get("skipped") or () if isinstance(x, dict) and not x.get("landed")}
    # a wait that rests on an unread queue alone is no clear: the stall stands, its retry and raise held
    queue_unread = {_k(["stall", s.get("key_kind"), s.get("key")]) for s, line, _ in decisions if line.get("queue_unread")}

    def unsure(ek, prev):
        """Whether key EK, absent from this pass, may still be there: its source did not read."""
        src = prev.get("src") or ("ships" if prev.get("kind") in ("block", "ask") else "runs")
        return ek in queue_unread or gaps.get(src) or src == "ships" and prev.get("plan") in ships_unread["plans"] or lander_gap(prev, unread, ek)
    closed_now = set()   # the keys this pass closed: their rungs are withdrawn and forgotten now
    for ek, prev in sorted(last.items()):
        if prev.get("state") not in OPEN_STATES + ("unrouted",) or ek in want or prev.get("yard") not in (None, me):
            continue
        if prev.get("state") in OPEN_STATES and ek in unlanded_skips or prev.get("stuck") and stucklib.unread(stuck_unread, ek):
            continue   # age-skipped unlanded S3 run: keep its raised issue open until the branch lands or goes
        if ek not in stuck_reset and unsure(ek, prev):
            continue   # its source unread this pass: a key missing from it may still be there
        v = seen.get(ek)
        last_p, absent, was_answer = (list(v) + [None, None, None])[:3] if isinstance(v, list) else (v, None, None)
        last_p = float(last_p or prev.get("t") or t)
        if absent is None and ek not in stuck_reset:
            # the first miss on a pass that read its source: never a clear by itself (its third field: an answer)
            seen[ek] = [last_p, t, ek in answered]
            continue
        if bool(was_answer) != (ek in answered):
            # a plain miss, then an answer: the next answered pass closes it; an answer, then a plain miss: no
            # longer two in a row
            seen[ek] = [last_p, absent, ek in answered]
        if ek not in stuck_reset and t - last_p < CLEAR_AFTER and not (was_answer and ek in answered):
            continue   # one pass's absence is no clear: a glitch would close and reopen it
        # (an answered question, or a step that no longer waits on the owner, read so on two passes in a row,
        # closes then, with no CLEAR_AFTER waited: an answer is read, not an absence — charterer S3)
        why = "cleared" if prev.get("guarded") else "stuck episode reset or owner label taken" if ek in stuck_reset else cleared(prev, mem)
        note = None
        # the one it followed while that is still open, whatever its road, then its own: a pass cut between two leaves its own open
        mine = prev.get("issue") if prev.get("road") == "github-issue" and prev.get("state") != "unrouted" else None
        live = followed(prev) + ([mine] if mine else [])
        if prev.get("close_tries") and prev.get("close_left"):
            live = sorted({n for n in (prev.get("reopening"),) if n} | set(prev["close_left"]), key=lambda n: (n == mine, n))   # what failed, or was being reopened
        live_silent = all(n in silent_issues for n in live)
        close_hold = issue_hold(kind_of(prev), silent=live_silent) if live else None
        if dry:
            lines.append("would close the escalation of %s: %s%s" % (prev.get("title") or "?", why, " — held: %s" % close_hold if close_hold else ""))
            continue
        if live and (late() or close_hold):
            continue   # no time left in this tick, or held: tried on a later pass, no try spent
        failed, some, stays, rest = [], False, "", []
        for i, n in enumerate(live):
            if i and late():   # each close may take the tick's whole reserve: the rest wait for the next pass
                rest = live[i:]
                break
            ok, err, said = turn(n, "closed", "Cleared on %s: %s." % (me, why), prev)
            some, stays = some or said, ", left open" if ok and err else stays
            if not ok:
                failed.append(n)
                note = "#%s: %s" % (n, err)
        if some:
            pushes += 1   # one clear of a mentioning issue is one push
        if rest:
            append_escalation(road_state.cut_row(prev, rest, failed, note, t=t, commented=t if some else prev.get("commented")))
            lines += ["escalation: %s not closed — %s" % (note, "carded" if prev.get("close_tries") else "tried once more next pass")] if note else []
            continue
        if note and not prev.get("close_tries"):   # retried once: the row stays open, the next pass tries the close again
            append_escalation(dict(prev, t=t, close_tries=1, close_left=failed, commented=t if some else prev.get("commented"),
                                   why="its close failed (%s); tried once more next pass" % note))
            lines.append("escalation: %s not closed — tried once more next pass" % note)
            continue
        seen.pop(ek, None)
        closed_now.add(ek)
        failed = road_state.unclosed(prev, failed)
        append_escalation(row_of(ek, prev, "closed", prev.get("road"), prev.get("issue"), why, close_failed=note or failed and prev.get("close_failed") or None,
                                 close_failed_issues=failed or None, ladder=kind_of(prev), commented=t if some else None))
        lines.append("escalation closed%s: %s — %s%s" % (" (#%s%s)" % (prev["issue"], stays) if prev.get("issue") else "",
                                                          prev.get("title") or _shown_key(prev.get("key")), why,
                                                          " (the issue not closed: %s — carded)" % note if note else ""))
    # the other rungs of an answered question are withdrawn where their channel can take one back; a
    # message gone CLEAR_AFTER forgets which of its rungs fired, so one back later is a new message
    for ek in sorted(answered):
        ent = rungs.get(ek)
        if not isinstance(ent, dict):
            continue
        if not ent.get("answered"):
            ent["answered"] = t   # the first pass that reads it answered: withdrawn on the next that does too
            continue
        if dry:
            continue   # kept for the acting pass, which withdraws
        if (last.get(ek) or {}).get("state") in OPEN_STATES and ek not in closed_now:
            continue   # its issue's close held (quiet hours, the cap) or failed: withdrawn once it has closed
        done = [r for r in rows_all if r.get("ekey") == ek and r.get("state") == "rung" and r.get("pushed")
                and float(r.get("t") or 0) >= float(ent.get("first") or 0)]   # this message's pushes, not an older one's
        for r in list({x.get("via"): x for x in done}.values()):   # once per channel: a class move left two rows of one
            what = ask_mod().withdraw(r.get("via"), r)
            if what:
                append_rung(dict(r, t=t, state="withdrawn", why=what, pushed=None))
                lines.append("escalation withdrawn via %s: %s — %s" % (r.get("via"), r.get("title"), what))
        rungs.pop(ek, None)
    for ek, v in list(rungs.items()):
        if ek in want or ek in answered:
            continue
        if not isinstance(v, dict):
            rungs.pop(ek, None)
            continue
        if ek in queue_unread or gaps.get(v.get("src") or "runs") or (v.get("src") == "ships" and v.get("plan") in ships_unread["plans"]) \
                or lander_gap(v, unread, ek):
            continue   # its source unread this pass: the message may still be there, its rungs fired
        v.pop("answered", None)   # a plain miss between two answers: not two in a row
        if not v.get("missed"):
            v["missed"] = t   # the first miss on a pass that read its source, as seen's: never a clear by itself
        elif not dry and t - float(v.get("t") or 0) >= CLEAR_AFTER and (last.get(ek) or {}).get("state") not in OPEN_STATES:
            # forgotten on an acting pass only, and only once its issue has closed (a held close keeps it): a message
            # back while its issue is open is the same message, its rungs never rung twice
            rungs.pop(ek, None)
    if not dry or keep:
        write_seen({k: v for k, v in seen.items() if k in want or (last.get(k) or {}).get("state") in OPEN_STATES + ("unrouted",)})
        write_rungs(rungs)
    if not dry:   # last: a slow owed note never costs another stall this pass's clock
        newest = {r["ekey"]: r for r in read_escalations()}
        notes.finish(t, lambda kind, silent: issue_hold(kind, silent=silent), late, newest,
                     lambda ek: True if ek in want else "unlanded" if ek in unlanded_skips else None if res.get("asks_only") or unsure(ek, newest.get(ek) or {}) else False,
                     late_note, append_escalation)
    return lines


ROAD_CARD_DAYS = 7   # a close that failed twice is carded this long; the owner may have closed it by hand


def road_faults(rows=None):
    """[row]: the escalations the road could not deliver or settle, newest per key — an open row with no
    issue after its one retry, a followed issue left open, a close that failed twice, a ladder rung whose
    push failed twice while its message is still raised — and, on a yard (a log to read) whose notify seam
    will not read, one row saying every phone rung is held. helm_render cards each (road_cards): the owner
    sees on the board what GitHub never got."""
    rows_ = read_escalations(rungs=True) if rows is None else rows
    last, rung_last = {}, {}
    for row in rows_:
        if row.get("state") in RUNG_STATES:
            if row.get("state") == "rung":
                rung_last[(row["ekey"], row.get("via"))] = row
            continue
        last[row["ekey"]] = row
    out = []
    import surfaces
    if rows is None and (rows_ or seen_path().exists()):   # a yard: its road has run here
        # a seam that will not read holds every phone rung, an issue's close too (charterer S3): with only the
        # tick's log line to say so, a yard would go silent
        why = surfaces.notify_unreadable()
        if not why:
            try:
                q, c = surfaces.quiet(), surfaces.cap()
                why = "notify.quiet does not read" if q.get("bad") else "notify.cap does not read" if c == 0 else None
            except Exception as e:   # noqa: BLE001 — a seam that raises is one that does not read
                why = str(e) or type(e).__name__
        if why:
            out.append({"t": clock(), "yard": helmlib.host(), "ekey": "notify-seam", "state": "held", "issue": None,
                        "title": "every phone rung held", "why": why})
        else:
            # a rung that does not read is dropped (it narrows to nothing): a kind it leaves with no road is as
            # silent as a held seam, so the first such problem is carded too
            try:
                typo = next(iter(surfaces.validate_ladders(surfaces.load()["notify"])), None)
            except Exception:   # noqa: BLE001 — a seam that raises is carded above on the next read
                typo = None
            if typo:
                out.append({"t": clock(), "yard": helmlib.host(), "ekey": "notify-rung", "state": "held", "issue": None,
                            "title": "a notify rung dropped", "why": typo})
    # a ladder rung whose push failed twice (charterer S3), carded while its message lives (its rungs entry),
    # unless a push since this message began reached the owner's phone, or its issue is open: a banner on a
    # yard's screen reaches nobody, so it never hides another rung's failure
    live = read_rungs() if rung_last else {}

    def since_first(r, ek):
        return isinstance(live.get(ek), dict) and float(r.get("t") or 0) >= float(live[ek].get("first") or 0)
    through = {ek for ek, r in last.items() if r.get("state") in OPEN_STATES and r.get("issue") and not r.get("silent")}
    through |= {ek for (ek, _), r in rung_last.items() if r.get("pushed") and r.get("via") in surfaces.PHONE and since_first(r, ek)}
    out += [r for (ek, _), r in sorted(rung_last.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1])))
            if r.get("road") in (None, "none") and r.get("retried")
            and ek not in through and since_first(r, ek)]
    for r in last.values():
        st = r.get("state")
        if (st in OPEN_STATES and r.get("issue") is None and r.get("retried") and r.get("road") in (None, "none")) \
                or (st in OPEN_STATES and followed(r) and r.get("was_tries")) \
                or (st == "closed" and r.get("close_failed") and clock() - float(r.get("t") or 0) < ROAD_CARD_DAYS * 86400):
            out.append(r)
    return out


def cleared(prev, mem=None):
    """What cleared an unguarded escalation, in a phrase for the closing comment."""
    kind, pid, block = prev.get("kind"), prev.get("plan"), helmlib.step_id(prev)
    if kind == "stall":
        ls = (mem.by_key.get(_k(prev.get("key"))) if mem else None) or []
        if ls and ls[-1].get("action") == "started":
            return "its retry's run started (%s)" % ls[-1].get("new_run")
        return "no longer judged a stall here"
    if kind in ("block", "ask") and pid:
        try:
            st = helmlib.state(pid)
        except (FileNotFoundError, ValueError):
            return "its ship is gone from this host"
        t = next((x for x in st["tasks"] if x["id"] == block), None)
        if not t:
            return "its step is gone from the ship"
        if t.get("guarded"):
            return "cleared"   # guarded since its issue opened (K6): nothing of it in the comment
        if kind == "ask":
            a = next((x for x in t["asks"] if x["ref"] == (prev.get("key") or [None] * 3)[2]), None)
            if a and a.get("answered"):
                if a.get("answer_from") == "document":
                    return "answered in its doc"
                return "answered%s" % (" by %s" % a["answer_from"] if a.get("answer_from") else "")
            if t["status"] in helmlib.ENDED:
                return "its step ended (%s)" % t["status"]
            try:
                import skipperlib
                if a and skipperlib.doc_answer(a):
                    return "answered in its doc"
            except Exception:  # cq: broad-silent a doc answer that will not read leaves the plain phrase below
                pass
            return "no longer open"
        if t["status"] in helmlib.ENDED:
            return "the step ended (%s)" % t["status"]
        return "the step is %s%s" % (t["status"], (" — %s" % t["progress"]) if t.get("progress") else "")
    if kind in ("block", "ask"):
        return "its ship ended or left the yard"
    return "no longer judged a stall here"


# ---------------------------------------------------------------------------- the scopes' skippers (skipper-resilience S5)

def ensure_skippers(mode_now, brake=None):
    """The pass over the scopes' skippers (bin/skipperlib.py's ensure, after wharf's pass): lines. It
    acts only when the tick is armed past its dry hours and its caller passes `helm skipper --start`'s
    own refusal (skipperlib.session_refusal: no session, none directly above it, no CLAUDE_UNATTENDED) — a
    session typing `helm tick` must not get round it by calling it in-process — and otherwise prints
    `would …`. A host with no lease and no
    skipper record prints nothing: the tick is what it was before S5. TICK_STARTS is not this
    pass's (one start per scope per pass is its own limit). A failure is one line, never the tick's.
    While the studio brake holds (`brake`, skipper-resilience S11) the pass starts and stops nothing, armed
    or not: the brake freezes a skipper's whole tree, and a job booted out while frozen would leave its
    claude orphaned and frozen with nothing listing it. It says so only where a scope is held here, so a
    host with no lease and no record still prints no line."""
    if os.environ.get("PLAN_NO_SKIPPERS"):
        return []
    if brake:
        try:
            import skipperlib
            held = skipperlib.scopes_here()
        except Exception:   # noqa: BLE001 — a fault in the look is no reason to act under the brake
            held = ["?"]
        return ["skippers: held — the studio brake holds (%s): none started or stopped" % brake] if held else []
    try:
        import skipperlib
        if not skipperlib.scopes_here():
            return []   # no lease, no record: not even the deadline's line (a host as before S5)
        try:
            dl = float(os.environ.get("STALLS_DEADLINE") or 0)
        except ValueError:
            dl = 0
        if dl and dl - time.time() < 40:
            return ["skippers: skipped — %ds before the tick's kill time" % max(0, dl - time.time())]
        # --start's own refusal, asked first: a session (and its direct descendants) and any
        # unattended caller (CLAUDE_UNATTENDED: a dispatched run, the skipper itself) get `would …`
        refused = skipperlib.session_refusal("the tick's pass") if mode_now == "armed" else None
        act = mode_now == "armed" and not refused
        why = None if act else (refused or "the tick is %s" % mode_now)
        return skipperlib.ensure(act, why)
    except Exception as e:   # noqa: BLE001 — a skipper's fault costs its lines, never the stalls' pass
        return ["skippers: the pass failed (%s: %s)" % (e.__class__.__name__, str(e)[:160])]


def note_brake(brake, mode_now):
    """The pass's sight of the brake into helmlib's brake windows (S13a), which the lease and deaf clocks
    subtract: lines, empty unless the record would not write. Only where a skipper can be frozen — a yard
    (yard_here: the registry reads and names this host) with a lease or a skipper record
    (skipperlib.scopes_here), or one whose record is still open — and never from a --dry-run, which writes
    nothing; every other host writes no file, as before S13a."""
    if mode_now == "dry-run":
        return []
    try:
        if not yard_here():
            return []
        # one writer, launchd's tick (ping_refusal's caller rule): a session's or an unattended run's tick
        # beside it would read-modify-write the record with no lock, and the last writer drops a window
        if ping_refusal():
            return []
        import skipperlib
        if not (skipperlib.scopes_here() or helmlib._brake_state()["since"] is not None):
            return []
        helmlib.note_brake_pass(bool(brake))
    except Exception as e:   # noqa: BLE001 — a record not written credits nothing: the clocks run as before S13a
        return ["skippers: the brake's window did not write (%s)" % e.__class__.__name__]
    return []


# ---------------------------------------------------------------------------- the dead-man's switch (skipper-resilience S11)
# A yard's tick ends by telling the switch off the yard that it ran (lighthouse's bin/deadman, a Cloudflare
# Worker that opens an issue when a yard that has pinged goes silent). It is the tick's last act, after the
# Orca read, wharf's pass and the skippers', so a tick killed at its deadline never gets here and the yard
# goes silent — the point. (Each Orca read is time-limited and returns a note, so an Orca that does not answer
# does not stop the ping; its source is marked unread, and the third such pass in a row is a `--fail`: S13a,
# ORCA_UNREAD_PASSES.) Three pings: plain (alive), `--braked` (alive, and the owner's studio brake holds: the
# Worker holds its alarm off until a plain ping), `--fail --why` (the pass raised, or Orca stayed unread).
# Only a host some scope's `yard` names pings (helmlib.yard_hosts: a torn registry reads no yard here, as the
# poll's own gate fails closed), so the laptop pings nothing; deadman itself pings only for the host it is
# on and only when its config lists that host.

PING_TIMEOUT = 40   # deadman's own request is 15 s; a vault read on Drive can be slow
# S13a: the ping's own time. ask poll kills the tick's whole group at STALLS_DEADLINE, and wharf's pass
# alone may run to 15 s before it, so every pass before the ping (the stalls', wharf's, the skippers')
# sees a deadline PING_RESERVE earlier (ping_reserved); the ping then has its full timeout, or what is
# left when a pass overran anyway. Only where the ping goes (ping_refusal is None): a host that is no
# yard keeps every pass's time as before.
PING_RESERVE = PING_TIMEOUT
# S13a: an Orca that does not answer. Each read is time-limited and returns a note, so a dead Orca never
# stops the ping, and a plain ping would cover it for ever. After ORCA_UNREAD_PASSES unread passes in a
# row, with the brake off, on a host where some ship has an Orca Run (stalls.plan_runs: a wharf ship's
# blueprint record, or a plan's own `orca_run`), the ping is a `--fail` naming what went unanswered in
# stalls.ORCA_DEAD's fixed words; one or two such passes (a busy app, a restart) and a host with no such
# ship stay plain, and so does a warning Orca answered with (the board's `unread` flag counts that too).
# A read pass and a braked one (no read is made) reset the count. Kept beside escalations-seen.json,
# only by a tick that pings.
ORCA_UNREAD_PASSES = 3


def ping_refusal():
    """None when this tick pings the switch; else why not, as the line's text, or "" for a host that is
    no yard (which prints nothing). The stall road's caller rule (act_refusal, less its mode): a session's
    or an unattended run's tick beside launchd's would cover a dead poll with a plain ping, or open an
    issue from a run the owner typed."""
    yards, torn = helmlib.yard_hosts()
    if torn or helmlib.host() not in yards:
        return ""
    if os.environ.get("CLAUDE_UNATTENDED"):
        return "an unattended caller (CLAUDE_UNATTENDED=%s)" % os.environ["CLAUDE_UNATTENDED"]
    if os.environ.get("CLAUDE_CODE_SESSION_ID"):
        return "the tick runs inside session %s: the ping is launchd's tick's" % os.environ["CLAUDE_CODE_SESSION_ID"][:8]
    return None


def kill_time():
    """ask poll's kill time for this tick (STALLS_DEADLINE, epoch), or 0 when none was given."""
    try:
        return float(os.environ.get("STALLS_DEADLINE") or 0)
    except ValueError:
        return 0


@contextlib.contextmanager
def ping_reserved():
    """The tick's passes under a deadline PING_RESERVE before the kill (STALLS_DEADLINE moved for the
    block, restored after it), on a host whose tick pings; unchanged anywhere else and with no deadline."""
    kill = kill_time()
    if not kill or ping_refusal() is not None:
        yield
        return
    old = os.environ.get("STALLS_DEADLINE")
    os.environ["STALLS_DEADLINE"] = str(int(kill - PING_RESERVE))
    try:
        yield
    finally:
        if old is None:
            os.environ.pop("STALLS_DEADLINE", None)
        else:
            os.environ["STALLS_DEADLINE"] = old


def orca_unread_path():
    return state_dir() / "orca-unread.json"


def orca_unread_count(unread, note, brake):
    """The passes in a row Orca did not answer, this one counted: 0 after a read pass or under the brake.
    Written by an atomic replace; a record that does not read counts from 0 (a missed --fail, never a false one)."""
    p = orca_unread_path()
    try:
        d = json.loads(p.read_text())
        n = int(d.get("n") or 0) if isinstance(d, dict) else 0
    except (OSError, ValueError, TypeError):
        n = 0
    n = n + 1 if unread and not brake else 0
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(".%s.%d" % (p.name, os.getpid()))
    tmp.write_text(json.dumps({"n": n, "t": clock(), "note": note if n else None}, sort_keys=True))
    tmp.replace(p)
    return n


def deadman_exe():
    """lighthouse's deadman through the core's tool(); HELM_DEADMAN replaces it (the tests': a path that
    is no file stands for an absent peer)."""
    v = os.environ.get("HELM_DEADMAN")
    if v is not None:
        return Path(v) if v and Path(v).is_file() else None
    return helmlib.peer("deadman")


def deadman_ping(brake=None, fail=None, orca=None):
    """The ping, as lines: nothing on a host that is no yard; one quiet line when deadman is absent or
    the ping did not go (its failure is never the tick's, and never a `--fail`: that would be the switch
    reporting its own unreachability to itself). `fail` is the pass's one-line why; `orca` the pass's Orca
    read: stalls.orca_dead's fixed words when Orca did not answer, "" when it did, counted toward
    ORCA_UNREAD_PASSES (None: not counted, the count kept). Those words are the only Orca text that
    leaves the machine (K6)."""
    refused = ping_refusal()
    if refused == "":
        return []
    if refused:
        return ["deadman: not pinged — %s" % refused]
    me = helmlib.host()
    exe = deadman_exe()
    if not exe:   # before the Orca count: it is written only by a tick that pings
        return ["deadman: not pinged — not installed (lighthouse)"]
    pre = []
    if orca is not None and not fail:
        try:
            n = orca_unread_count(bool(orca), orca or None, brake)
        except OSError as e:   # the count's own fault: a plain ping, said
            n, pre = 0, ["deadman: the Orca count did not write (%s)" % e.__class__.__name__]
        if n >= ORCA_UNREAD_PASSES:
            try:
                runs = stalls.plan_runs()
            except Exception as e:   # noqa: BLE001 — the ships did not read: the ping stays plain, said
                runs, pre = {}, pre + ["deadman: the ships did not read (%s)" % e.__class__.__name__]
            if runs:
                fail = "orca unread: %s" % orca
                pre.append("deadman: Orca unread %d passes in a row — the ping is a --fail" % n)
            else:
                pre.append("deadman: Orca unread %d passes in a row, no ship here has an Orca Run — the ping stays plain" % n)
    argv = [sys.executable, str(exe), "ping", me]
    if fail:
        argv += ["--fail", "--why", " ".join(str(fail).split())[:300]]
    elif brake:
        argv.append("--braked")
    # the ping's time is reserved (ping_reserved); a pass that overran still leaves it what is left, never
    # nothing — a ping cut off is the silence the switch reads as a dead yard anyway
    kill = kill_time()
    timeout = max(1.0, min(PING_TIMEOUT, kill - time.time() - 1)) if kill else PING_TIMEOUT
    try:
        # deadman pings only for the name it has for itself: hand it the tick's, so the two cannot differ
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=dict(os.environ, DEADMAN_HOST=me))
    except (OSError, subprocess.TimeoutExpired) as e:
        return pre + ["deadman: ping failed (%s)" % e.__class__.__name__]
    def tail(text):
        said = [x.strip() for x in (text or "").splitlines() if x.strip()]
        return re.sub(r"^deadman: ", "", said[-1])[:200] if said else ""
    out, err = tail(p.stdout), tail(p.stderr)
    if p.returncode:
        last = err or out
        return pre + ["deadman: ping failed (exit %d)%s" % (p.returncode, ": " + last if last else "")]
    # a warning on stderr (a secret file at the wrong mode, an alarm the Worker could not close) is its own
    # line: it never replaces the line that says the ping went
    return pre + ["deadman: " + (out or "pinged")] + (["deadman: " + err] if err else [])


def summary(line):
    a = line.get("action")
    if a == "retry":
        if line.get("what") == "relay":
            return "relayed: %s" % line.get("why")
        return "%s (retry %s of %d): %s" % ({"redispatch": "re-dispatched", "start": "started", "relaunch": "relaunched",
                                               "reland": "relaunched"}.get(   # a stalls.jsonl line from before rename S5
            line.get("what"), line.get("what")), line.get("attempt"), RETRIES, line.get("why"))
    if a == "dry":
        return "would %s — %s" % ({"refused": "be refused"}.get(line.get("would"), line.get("would")), line.get("why"))
    if a == "wait":
        return "waits — %s" % line.get("why")
    return "%s — %s" % ({"raise": "raised", "refused": "refused"}.get(a, a), line.get("why"))


def lines_of(r):
    out = ["helm tick: %s — %s" % (r["mode"], r["mode_why"])]
    if r.get("brake"):
        out.append("helm tick: the studio brake holds (%s) — no Orca read, no wharf pass, no skipper start or stop" % r["brake"])
    for f in r["followups"]:
        out.append("follow-up %s %s %s: %s" % (f.get("host"), f.get("repo"), f.get("topic"), f.get("why")))
    by, would = {}, {}
    for s, line, new in r["decisions"]:
        out.append("%s %s %s %s: %s%s" % (s.get("class") or "?", s.get("host"), s.get("repo"), s.get("topic") or s.get("branch"),
                                          summary(line), "" if new else " (unchanged)"))
        notes = [s.get("rule")]
        if s.get("guarded"):
            notes = [s.get("rule"), "guarded — open it"]
        else:
            notes.append(stalls.evidence_line(s))
        if line.get("classifier"):
            c = line["classifier"]
            notes.append("classifier: %s%s" % (c.get("label"), " p=%.2f" % c["p"] if isinstance(c.get("p"), (int, float)) else ""))
        out.append("    " + " · ".join(n for n in notes if n))
        out.append("    key %s" % json.dumps(s.get("key")))
        by[line["action"]] = by.get(line["action"], 0) + 1
        if line["action"] == "dry":
            w = str(line.get("would") or "?").split(" ")[0]
            would[w] = would.get(w, 0) + 1
    out += r.get("escalations") or []
    out += r.get("charters") or []
    out += r.get("digests") or []
    out += r["notes"]
    n_unsure = sum(1 for s, _, _ in r["decisions"] if s.get("class") is None)
    counts = ", ".join("%d %s" % (n, a) for a, n in sorted(by.items())) or "none"
    if would:
        counts += " (would: %s)" % ", ".join("%d %s" % (n, a) for a, n in sorted(would.items()))
    out.append("%d stalls, %d unsure — %s; hosts %s; log %s%s" % (
        len(r["decisions"]) - n_unsure, n_unsure, counts, ", ".join(r["hosts"]), r["log"],
        "" if r["wrote"] else " (not written)"))
    return out


def as_json(r):
    # stalls, unsure and dry are what ask poll's cache and the statusline read (B4)
    brief = lambda s: {k: s.get(k) for k in ("class", "host", "repo", "topic", "branch")}
    return {"mode": r["mode"], "mode_why": r["mode_why"], "as_of": r["as_of"], "hosts": r["hosts"], "notes": r["notes"],
            "dry": r["mode"] != "armed",
            "stalls": [brief(s) for s, _, _ in r["decisions"] if s.get("class")],
            "unsure": [brief(s) for s, _, _ in r["decisions"] if not s.get("class")],
            "followups": r["followups"], "log": r["log"], "wrote": r["wrote"], "escalations": r.get("escalations") or [],
            "charters": r.get("charters") or [], "digests": r.get("digests") or [], "brake": r.get("brake"),
            "decisions": [dict(line, title=s.get("title"), rule=s.get("rule"), new=new) for s, line, new in r["decisions"]]}
