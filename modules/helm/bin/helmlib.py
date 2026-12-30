"""Helm's source of truth (docs/session-asks-2026-10-09.md section 3): a directory per ship on the
skipper's Mac — plan.json, written only by the skipper through `bin/helm`, and events.jsonl,
append-only, one JSON line per report (O_APPEND: lines under 4 KB never interleave, K7).

state() merges the two into the one dict every rendering reads (state.json): the last event per
task wins for its status, ETA, progress and cost; asks stay open until answered or the task ends.
Stdlib only, Python 3.9, nothing of Claude's imported (R8).

Named planlib.py until rename S5 (docs/record/helm-vocabulary-2026-10-16.md, H1). On disk nothing
moved: the store is still plans/<id>/plan.json, and its persisted keys keep their names — the
`manager` object, `eta_by: "manager"`, the estimate kind "manager" (printed "skipper"); a task's
doer is written `by` and read as `by` or the older `owner` (D3-A). Blueprint units are written
as `steps` and each task names its `step`; legacy `blocks` and `block` remain readable.
"""
import contextlib
import datetime as dt
import fcntl
import importlib.util
import json
import os
import re
import socket
import subprocess
import time
from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent


def _common():
    """The regatta core's common.py (lib/find_core.py: the checkout this module sits in, else the
    config dir's `home`, else the core plugin's installPath; never a copy). Loaded on first use, not
    at import: wharf's session_status loads this file for GUARDED alone, and a missing core must not
    end that caller (find_core exits). No core is an ImportError the callers' own guards take."""
    import sys
    if "common" in sys.modules:
        return sys.modules["common"]
    lib = str(HERE.parent / "lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)
    import find_core
    try:
        hooks = find_core.hooks()
    except SystemExit:
        raise ImportError("helm: the regatta core is missing")
    if hooks not in sys.path:
        sys.path.insert(0, hooks)
    import common
    return common


def peer(name):
    """A peer module's file through the core's tool() (the design's C2): keel's keel, sheep and
    sheep_gate.py, wharf-runs' dispatch, dispatch-rc, autofinish, harness, wharf and blueprintlib.py,
    plumb's usage-report — wherever each lives: a module here, or a plugin install's.
    None when it is not installed (or there is no core): each caller names what it skips."""
    try:
        return _common().tool(name)
    except ImportError:
        return None


def skipper_wake():
    """The status-wake dial, through the core's live layer. Missing means today's on-change;
    unread or malformed values are refused, never interpreted as permission for periodic wakes."""
    common = _common()
    key = "helm/skipper-wake"
    # config_read deliberately falls back to the base on a live-file error. This dial must
    # refuse instead: falling back from an unreadable 'off' could enable periodic wakes.
    # Read each file once with the core's reader, then apply its normal live merge.
    words, why = common._config_file(common.CONFIG / key)
    layer, layer_why = common._config_file(common.CONFIG / common.LIVE / key)
    if why or layer_why:
        raise ValueError("helm/skipper-wake is unreadable")
    words = common.live_merge(layer, words)
    value = " ".join(words or []).strip() or "on-change"   # an empty file is the default, as `regatta limit` reads it
    if value not in ("on-change", "5min", "off"):
        raise ValueError("helm/skipper-wake must be on-change, 5min or off")
    return value


def yard_hosts():
    """(hosts, torn): the hosts some scope's `yard` names that have access to that scope
    (common.allowed_yard_hosts / common.scope_yard_allowed, the one yard rule), and whether that
    could not be told. torn is True, and hosts empty, when the registry or local node config will
    not read, or there is no core: a gate that lets a host act because it is a yard fails closed
    on it (the fence trap), while one that only stops acting for a yard reads no yard. No registry
    file is no yard, never torn."""
    try:
        return _common().allowed_yard_hosts(me=host())
    except Exception:   # noqa: BLE001 — no core, or one too old to know yards: nothing can be told
        return set(), True


def brake_refusal():
    """Why the studio brake holds this Mac, or None: wharf-runs' own brake_refusal() (S1), so the tick
    and wharf read one rule — the brake file, or the job the brake stops, in state T. wharf is a script
    with a dash-free name and no CLI for this, so it is loaded as a module. None when wharf-runs is
    not installed or does not load: an unreadable brake is no brake, as it is to wharf's own starts."""
    exe = peer("wharf")
    if not exe:
        return None
    import sys
    path = list(sys.path)   # wharf puts its own folders first on import; the tick's later imports must not see them
    try:
        from importlib.machinery import SourceFileLoader
        from importlib.util import module_from_spec, spec_from_loader
        loader = SourceFileLoader("wharf_for_brake", str(exe))
        mod = module_from_spec(spec_from_loader(loader.name, loader))
        loader.exec_module(mod)
        return mod.brake_refusal()
    except (Exception, SystemExit):   # noqa: BLE001 — wharf exits at import when it cannot find its peers
        return None
    finally:
        sys.path[:] = path


# ---------------------------------------------------------------------------- the brake's windows (S13a)
# The studio brake freezes a skipper's whole tree (claude and its lease sidecar), but not the wall clock:
# the lease's `until` stops being renewed and a hailed question's minutes keep counting, so the first pass
# after the brake let go would hand over, as lapsed or deaf, a skipper that was only frozen. The tick
# records when the brake held (brake-windows.json beside its other state, note_brake_pass) and the two
# clocks subtract that time (braked_within): leaselib.lapsed for every lease reader (wharf's, helm send's,
# the tick's), skipperlib.deaf for the deaf rule, and the skipper pass's two start clocks (a take within
# TAKE_WITHIN, a yard-held ship its sidecar should have taken) and the stall road's unanswered-relay
# clock beside them. Chosen over pushing each lease's `until` on at every
# braked pass because one record serves both clocks; the deaf rule's start is a hail time in the plan's
# `relayed` list and the ask's events, which would otherwise need rewriting too.
# The brake carries no time of its own, so a window is bounded by the tick's passes: it opens at the last
# pass before the first that saw the brake (no earlier than BRAKE_LEAD before that one) and closes at the
# first pass that does not see it (no later than BRAKE_LEAD after the last that did). Both ends err
# towards keeping a skipper: at worst a deaf or lapsed one is handed over one pass period later. A window
# still open — the brake holding, or the tick gone quiet under it — credits time only up to BRAKE_LEAD
# past its last braked pass, so a tick that dies under the brake does not keep every lease alive forever.
# No file is no brake ever seen: both clocks run as before S13a (every host with no lease writes none).

BRAKE_LEAD = 10 * 60          # two of ask poll's 5-minute passes
BRAKE_KEEP = 7 * 24 * 3600    # a closed window older than this is dropped (the daily hand-over ends any lease long before)
BRAKE_MAX = 200               # windows kept at most


def tick_state_dir():
    """The tick's state dir (stalls_tick.state_dir's one rule: STALLS_STATE_DIR, else .local/state/stalls under HOME)."""
    return Path(os.environ.get("STALLS_STATE_DIR") or Path(os.environ.get("HOME") or Path.home()) / ".local/state/stalls")


def brake_windows_path():
    return tick_state_dir() / "brake-windows.json"


def _brake_state():
    """{"windows": [[start, end], …], "since": the open window's start or None, "seen": its last braked
    pass or None, "pass": the last pass}; an empty record when the file is absent or does not read."""
    try:
        d = json.loads(brake_windows_path().read_text())
    except (OSError, ValueError):
        d = None
    if not isinstance(d, dict):
        d = {}
    ws = [w for w in d.get("windows") or [] if isinstance(w, list) and len(w) == 2
          and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in w) and w[0] <= w[1]]
    num = lambda x: float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else None
    return {"windows": ws, "since": num(d.get("since")), "seen": num(d.get("seen")), "pass": num(d.get("pass"))}


def brake_windows(t=None):
    """[(start, end)] of every time the brake held here: the closed windows, and an open one ending at
    min(t, its last braked pass + BRAKE_LEAD)."""
    t = now() if t is None else t
    d = _brake_state()
    out = [tuple(w) for w in d["windows"]]
    if d["since"] is not None:
        out.append((d["since"], min(t, (d["seen"] or d["since"]) + BRAKE_LEAD)))
    return out


def braked_within(a, b):
    """Seconds of [a, b] the brake held here (brake_windows); 0 with no record. Never raises: a record that
    does not read credits nothing, and the clocks run as they did before S13a."""
    try:
        a, b = float(a), float(b)
        if b <= a:
            return 0.0
        return float(sum(max(0.0, min(b, e) - max(a, s)) for s, e in brake_windows(b)))
    except Exception:   # noqa: BLE001
        return 0.0


def note_brake_pass(braked, t=None):
    """One tick pass seen, braked or not (the tick's, before its skipper pass): a braked pass opens a
    window or moves its last-seen on; the first unbraked one closes it. Written by an atomic replace;
    returns the record."""
    t = now() if t is None else t
    d = _brake_state()
    if braked:
        if d["since"] is not None and d["seen"] is not None and t - d["seen"] > BRAKE_LEAD:
            # the tick was quiet under the brake: what the header promises — the gap past BRAKE_LEAD is
            # no braked time — closes the window there and opens a new one BRAKE_LEAD back (the landing review)
            d["windows"].append([d["since"], d["seen"] + BRAKE_LEAD])
            d["since"] = t - BRAKE_LEAD
        elif d["since"] is None:   # no pass seen before this one (a first tick, a record lost): BRAKE_LEAD back
            d["since"] = max(d["pass"], t - BRAKE_LEAD) if d["pass"] is not None else t - BRAKE_LEAD
        d["seen"] = t
    elif d["since"] is not None:
        d["windows"].append([d["since"], max(d["since"], min(t, (d["seen"] or d["since"]) + BRAKE_LEAD))])
        d["since"] = d["seen"] = None
    d["pass"] = t
    d["windows"] = [w for w in d["windows"] if w[1] >= t - BRAKE_KEEP][-BRAKE_MAX:]
    p = brake_windows_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(".%s.%d" % (p.name, os.getpid()))
    tmp.write_text(json.dumps(d, sort_keys=True))
    tmp.replace(p)
    return d


def harness_adapter(name):
    """wharf-runs' harness adapter `name` (claude_code.py, orca.py): it sits in harness_adapters/
    beside bin/harness, which loads it so; tool() takes no path, so the adapter is found by its
    harness. None when the harness or the adapter is not here."""
    h = peer("harness")
    p = h.parent / "harness_adapters" / name if h else None
    return p if p and p.is_file() else None
# The run's environment (rename S5, H1): a ship's id and its skipper's road, each written under its
# new name and its old one until S8, and read under either forever — a launchd plist written before
# S5 exports only the old names, and a run started before it carries them.
ENV_NAMES = {"ship": ("DISPATCH_SHIP", "DISPATCH_PLAN"), "skipper": ("DISPATCH_SKIPPER", "DISPATCH_MANAGER"),
             "skipper_account": ("DISPATCH_SKIPPER_ACCOUNT", "DISPATCH_MANAGER_ACCOUNT"),
             "skipper_host": ("DISPATCH_SKIPPER_HOST", "DISPATCH_MANAGER_HOST")}


def env(key, environ=None):
    """The value of ENV_NAMES[key] under its new name, else its old one; None when neither is set."""
    environ = os.environ if environ is None else environ
    for name in ENV_NAMES[key]:
        if environ.get(name):
            return environ[name]
    return None


def env_pairs(key, value):
    """[(NEW, value), (OLD, value)]: what a writer exports, both names until rename S8."""
    return [(name, value) for name in ENV_NAMES[key]]


def people():
    """Who a human task may wait on, lower-case, the owner first: the config dir's `helm/people`
    (one name per line), else the core's owner (`regatta/owner`), else `owner`."""
    try:
        c = _common()
        names = c.config_lines("helm/people") or [c.OWNER_NAME or "owner"]
    except Exception:
        names = ["owner"]
    return tuple(dict.fromkeys(n.strip().lower() for n in names if n.strip()))


def display(name):
    """A person's name as the config dir writes it (`Sam`), for a column or a line."""
    try:
        c = _common()
        for n in (c.config_lines("helm/people") or []) + [c.OWNER_NAME]:
            if n and n.strip().lower() == (name or "").lower():
                return n.strip()
    except Exception:  # cq: broad-silent the core's config is a peer: an unread people list keeps the name given
        pass
    return name


def _tokened(b, tokens):
    """A blocker with a guarded id swapped for its token: `waits on <id>` and S9's `waits on <id> to land`, the id
    matched whole (ids are free strings: one with a space left the Mac verbatim under a first-word match)."""
    for i in sorted(tokens, key=len, reverse=True):
        for tail in ("", " to land"):
            if b == "waits on %s%s" % (i, tail):
                return "waits on %s%s" % (tokens[i], tail)
    return b


def dep_landed(dep, plan, fresh=False):
    """(verdict, why) for build step DEP's branch through wharf-runs' landed.py (S9), read without a fetch: the
    repo's own origin refs, as sync and the checkpoint push keep them, the proof file any judge on this Mac
    wrote, and GitHub's merged PR at most once per landed.GH_RECHECK per branch — a stale read errs on holding.
    No landed.py, no clone here: ("unknown", why), which holds. FRESH judges again past this process's memo (a
    listener that lives for hours: bin/ask's branch_landed)."""
    br = dep.get("branch") or ""
    repo = repo_dir(dep.get("repo") or plan.get("repo"))
    key = (str(repo), br)
    if key in _LANDED_SAID and not fresh:
        return _LANDED_SAID[key]
    lib = peer("landed.py")
    if not lib or not repo:
        res = ("unknown", "no landed.py or no clone of %s here" % (dep.get("repo") or plan.get("repo")))
    else:
        try:
            spec = importlib.util.spec_from_file_location("landed", str(lib))
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            m.SCAN_CACHE_WRITE = _LANDED_CACHE_WRITE
            v, why, _ = m.judge(str(repo), br, (), "", fetch=False, github="cached")
            res = (v, why)
        except Exception as x:   # any: could not tell, which holds
            res = ("unknown", "%s: %s" % (type(x).__name__, x))
    _LANDED_SAID[key] = res
    return res


def repo_dir(name):
    """A task's or plan's repo as a checkout here: an absolute path as it is, a name under the projects folder;
    None when neither is a git checkout."""
    if not name:
        return None
    p = Path(str(name)).expanduser()
    if not p.is_absolute():
        try:
            p = Path(_common().PROJECTS) / p
        except ImportError:
            p = Path.home() / "projects" / p
    return p if (p / ".git").exists() else None


def doer(t):
    """A task's or event's doer: `by` (rename S5, D3-A), else the older `owner`."""
    return (t or {}).get("by") or (t or {}).get("owner")


SKIPPER = "skipper"   # what the page and `helm show` print for the persisted "manager" keys
# `launched` is rename S5's word for `landed` (docs/wharf-rename-2026-10-16.md, M11): an old plan.json
# keeps `landed` forever, so both are listed, both end a task and both satisfy a dependency (DONE)
STATUSES = ("planned", "running", "relayed", "parked", "waiting", "blocked", "built", "done", "failed", "landed", "launched")
DONE = ("done", "landed", "launched")
BUILT = ("built",) + DONE
ENDED = DONE + ("failed",)
OVER = BUILT + ("failed",)   # its build ended, landed or not: no cost to go, no open ask, no skipper kept for it
# dispatch-queue S9 (the owner's "add after-landed", 2026-10-28): a build step's dependency on another build
# step (both sessions, the dependency on a claude/* branch) is met once that branch has landed — `landed` or
# `launched`, or proved on origin/<main> by wharf-runs' landed.py, the reader dispatch's `--after` uses — not
# at `done`, which keel writes when the step is built. A human task's dependency is met at the build's end (BUILT).
LANDED = ("landed", "launched")
_LANDED_SAID = {}   # (repo, branch) -> (verdict, why): one judgement per process (state() runs per render)
# Repos whose rows never leave the Mac with text in them (K6): hooks/sheep_gate.py's PRIVATE_REPOS,
# the one list (two repos were missing from the gate while this file had them, 2026-10-16).
# Loaded by path, not imported: the gate is keel's (hooks/sheep_gate.py), found through the core's
# tool(), and stdlib like this file. A gate that will not load (keel not installed, a syntax error
# mid-edit) must not take helm, ask and stalls down with it, nor guard less: then the core's own
# lists stand in — the registry's `guarded` and the config dir's `regatta/guarded`, together.


def _fallback_repos():
    try:
        c = _common()
    except Exception:  # no core, or its config incomplete: nothing named, nothing to guard by name
        return ()
    return tuple(dict.fromkeys(tuple(c.guarded_repos()) + tuple(c.config_lines("regatta/guarded") or ())))


def _load_gate(path):
    if not path:
        return None
    try:
        spec = importlib.util.spec_from_file_location("sheep_gate", str(path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        tuple(mod.PRIVATE_REPOS), mod.private_part  # noqa: B018 — both must exist
        return mod
    except Exception:
        return None


_sheep_gate = _load_gate(peer("sheep_gate.py"))
GUARDED = tuple(_sheep_gate.PRIVATE_REPOS) if _sheep_gate else _fallback_repos()
# O_APPEND keeps whole lines apart below PIPE_BUF; a longer report has its free text shrunk (append_event)
MAX_LINE = 4000
MIN_BURN = 600  # seconds of a task's history before its burn rate is extrapolated
# A task `helm send` handed to a scope's skipper (skipper-resilience S7, bin/sendlib.py): who sent it and
# when, from the yard's `helm send --mark`, and when its scope's skipper first took the ship (leaselib.take).
# state() derives `send` from them — "sent" until the pickup, then "picked up" — and leaves `status`
# alone: wharf drives the step's status whoever holds the lease, and a `sent` there would read as a
# stage of the step (the page's colours, the S7 stall's `planned`) rather than of the hand-over.
SENT_FIELDS = ("sent_by", "sent_at", "sent_from", "picked_up_at", "picked_up_by")
SEND_ONLY = set(SENT_FIELDS) | {"task", "t", "lease_gen", "plan", "ask_live", "step_live", "block_live"}   # marks, pickups and liveness observations
# The free-text fields append_event may shrink, longest first, to fit a line under MAX_LINE bytes
SHRINK = ("progress", "summary", "recommended", "title", "waiting_for", "by", "owner", "branch", "pr", "check")
# What a line keeps when shrinking the free text was not enough (long lists of owned paths, say)
ESSENTIAL = ("task", "status", "t", "session", "host", "harness", "ask", "ask_live", "step_live", "block_live", "answered", "from", "plan", "repo",
             "eta", "cost", "parked", "via", "wire", "charter", "charterer", "charterer_host", "road",
             "ask_head", "ask_hash") + SENT_FIELDS   # the relayed question's identity (S29), 56 characters
# A ship's charterers (docs/charterer-2026-11-01.md S1): the sessions that sent it to its skipper, or that
# announced themselves as its watchers, which the yard's charter pass (S4) hails every 5 minutes. Three
# ship-level events — no `task` key, so no task's news — written by the yard's `helm charter
# --join/--renew/--leave`: `{"charter": "chartered" | "charter renewed" | "charter left", "charterer":
# <session id>, "charterer_host": <its Mac>, "road": <hail's road to it, when known>, "why": <a leave's>}`.
# state() derives `charterers` (live) and `charterers_gone` (left, or lapsed). A charter lapses unless its road
# is in CHARTER_SEES_END: a road on which the charter pass (S4, charterlib.report_pass) reads from hail that the
# session has ended and writes `charter left`. Today that is the mailbox only: S2's receiving Mac says `ended`
# for a session its registry no longer holds, and hail logs it on the sender (the yard); a mailbox charterer
# hail has not reached for CHARTER_LAPSE is left by the pass too (charterlib.gone_why). The socket road has no
# such read-back (hail's verdicts carry no `ended` there: an ended session on it falls through to Talk,
# `queued`, or the file road; S1's fourth review), so every other charter, any road or none, lapses when not
# renewed for CHARTER_LAPSE seconds (three 5-minute passes), and its charterer renews on each wake to stay.
# The step that gives another road an end read-back names it here.
CHARTER_KINDS = ("chartered", "charter renewed", "charter left")
CHARTER_ROADS = ("socket", "mailbox", "codex", "orca", "talk", "file")   # hail's roads, S2's mailbox among them
CHARTER_LAPSE = 900
CHARTER_SEES_END = ("mailbox",)
CHARTER_WHY = ("left", "lapsed", "ended")   # the whys a public copy carries; any other reads `left` there


def charter_lapses(road):
    return road not in CHARTER_SEES_END


def plans_root():
    return Path(os.environ.get("PLANS_DIR") or Path(os.environ.get("HOME") or Path.home()) / "Library/Logs/claude-weekly/plans")


def plan_dir(pid):
    if not re.match(r"^[A-Za-z0-9._-]+$", pid or ""):
        raise ValueError("a plan id is letters, digits, dot, dash and underscore: %r" % pid)
    return plans_root() / pid


def now():
    return time.time()


def iso(t):
    return dt.datetime.fromtimestamp(t).astimezone().isoformat(timespec="seconds") if t else None


# this machine's own name as host() last probed it, with the very functions that probed it: (subprocess.run,
# socket.gethostname, name, until), UNTIL None for an answer kept for good, else the monotonic second a failed probe's
# answer (scutil's saved name, else the kernel's) stands until; or None
_HOST_SEEN = None
HOST_RETRY_S = 60   # a failed scutil probe is not asked again for this long, per process


# subprocess.run as this module found it: only its scutil answer is saved to HOST_FILE, so a suite's patched run never
# leaves its name on disk for a later process (as _HOST_SEEN keeps none past its patch)
_RUN_AT_IMPORT = subprocess.run
HOST_FILE = "host-name"   # in cache_root(): scutil's last answer, what a failed probe serves (host())


def cache_root():
    """The board's cache folder (helm_render's cache_root): PLAN_CACHE_DIR, else the home folder's Library/Caches/plan."""
    return Path(os.environ.get("PLAN_CACHE_DIR") or Path(os.environ.get("HOME") or Path.home()) / "Library/Caches/plan")


def _host_saved():
    """scutil's last answer as HOST_FILE keeps it, or None (none saved, unreadable, or not one name)."""
    try:
        name = (cache_root() / HOST_FILE).read_text(encoding="utf-8").strip()
    except (OSError, ValueError):
        return None
    return name if re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,62}", name) else None


def _host_save(name):
    """Keep scutil's answer in HOST_FILE where it differs, replaced whole (a reader never sees half a name)."""
    if subprocess.run is not _RUN_AT_IMPORT or _host_saved() == name:
        return
    p = cache_root() / HOST_FILE
    tmp = p.with_name("%s.%d.tmp" % (HOST_FILE, os.getpid()))
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(name + "\n", encoding="utf-8")
        os.replace(tmp, p)
    except OSError:   # cq: silent-handler no name saved: a failed probe serves the kernel's name, as before
        with contextlib.suppress(OSError):
            tmp.unlink()


def _host_probe():
    """(name, keep): KEEP when the answer is this machine's for good, scutil's own (saved to HOST_FILE) or the kernel's
    where there is no scutil (off macOS); a scutil that timed out, failed or named nothing (a loaded Mac) gives its last
    saved answer, else the kernel's name, kept HOST_RETRY_S alone (host())."""
    try:
        r = subprocess.run(["/usr/sbin/scutil", "--get", "LocalHostName"], capture_output=True, text=True, timeout=5)
        if r.stdout.strip():
            name = r.stdout.strip().lower()
            _host_save(name)
            return name, True
        keep = False   # no name in its answer: unset here, or scutil failing under load; asked again after a while
    except FileNotFoundError:
        keep = True
    except (OSError, ValueError, subprocess.SubprocessError):
        keep = False
    # a failed probe serves scutil's last answer where one is saved: the kernel's name is not the one keep_judged's
    # "host", a skipper file's "<host>-<scope>" or a yard record saved, so 60 s of it re-judged every stall (review 23)
    return (None if keep else _host_saved()) or socket.gethostname().split(".")[0].lower(), keep


def host():
    """PLAN_HOST, else DISPATCH_HOST (both read at every call, so a case or a run that sets one mid-process is
    obeyed), else this machine's LocalHostName (its last saved answer when scutil fails), else its kernel name,
    lower-cased. The machine's name is probed once a process: scutil cost about 13 ms a call, and a board pass made 625
    of them (8 s of 258 at a load of 59, 2026-12-18). An answer that is the machine's for good is kept for good
    (_host_probe); a failed probe's answer (scutil's last saved name, else the kernel's) only HOST_RETRY_S, then scutil
    is asked again: kept for good, one slow call left a whole pass on the kernel's name, which matched no local
    session's host (review round 1), and never kept, every call of a loaded pass waited out scutil's 5 s again (up to
    625 of them; review round 2). The probe is kept against the functions that made it, so a suite's patched
    subprocess.run or gethostname probes afresh and never leaves its answer behind for the real ones."""
    global _HOST_SEEN
    h = os.environ.get("PLAN_HOST") or os.environ.get("DISPATCH_HOST")
    if h:
        return h
    seen = _HOST_SEEN
    if (seen is not None and seen[0] is subprocess.run and seen[1] is socket.gethostname
            and (seen[3] is None or time.monotonic() < seen[3])):
        return seen[2]
    name, keep = _host_probe()
    _HOST_SEEN = (subprocess.run, socket.gethostname, name, None if keep else time.monotonic() + HOST_RETRY_S)
    return name


def harness():
    if os.environ.get("PLAN_HARNESS"):
        return os.environ["PLAN_HARNESS"]
    if os.environ.get("CLAUDE_CODE_SESSION_ID") or os.environ.get("CLAUDECODE"):
        return "claude-code"
    if os.environ.get("CODEX_HOME") or os.environ.get("CODEX_SESSION_ID"):
        return "codex"
    return "other"


def current_repo(cwd=None):
    """The repo a report comes from (K6): $DISPATCH_REPO, which dispatch passes its run, else the
    main checkout of the cwd's repo (a worktree's toplevel is named for its topic, so the common
    dir's parent names the repo). None outside a repo."""
    if os.environ.get("DISPATCH_REPO"):
        return os.environ["DISPATCH_REPO"]
    try:
        import subprocess
        r = subprocess.run(["git", "-C", str(cwd or os.getcwd()), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, timeout=5)
    except (OSError, Exception):
        return None
    common = Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None
    if not common:
        return None
    return str(common.parent if common.name == ".git" else common)


def parse_eta(text, base=None):
    """`40m`, `2h`, `1h30m`, `90s`, an ISO time or `@EPOCH` → epoch seconds; None for empty."""
    if text in (None, ""):
        return None
    if isinstance(text, (int, float)):
        return float(text)
    s = str(text).strip()
    base = base or now()
    if s.startswith("@"):
        return float(s[1:])
    m = re.fullmatch(r"(?:(\d+)d)?(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", s)
    if m and any(m.groups()):
        d, h, mi, se = (int(x or 0) for x in m.groups())
        return base + d * 86400 + h * 3600 + mi * 60 + se
    try:
        t = dt.datetime.fromisoformat(s)
        if t.tzinfo is None:
            t = t.astimezone()
        return t.timestamp()
    except ValueError:
        raise ValueError("an ETA is 40m, 2h, 1h30m, an ISO time or @EPOCH: %r" % s)


# ---------------------------------------------------------------------------- the store

def step_id(row):
    """A blueprint step's id; the old field remains readable."""
    return row.get("step", row.get("block"))


class _LoadedPlan(dict):
    """A normal plan dict with a private, non-persisted alias snapshot."""

    def __init__(self, plan):
        super().__init__(plan)
        self._step_baseline = json.loads(json.dumps(plan))


def _step_names(plan, aliases=False, baseline=None):
    """Normalize known blueprint fields in memory, never rewriting a file on read.
    State and load_plan retain aliases for independently installed older peers.
    A loaded plan reconciles edits against its snapshot: a legacy-only edit wins;
    when both spellings changed, the new spelling wins. Writers drop aliases on disk.
    """
    def field(row, new, old, before=None):
        if not isinstance(row, dict):
            return
        if new in row or old in row:
            chosen = new if new in row else old
            if isinstance(before, dict) and (new in before or old in before):
                changed_new = (new in row, row.get(new)) != (new in before, before.get(new))
                changed_old = (old in row, row.get(old)) != (old in before, before.get(old))
                # an edit through the old name wins; the old name dropped while the new one stands is an alias
                # gone, not the field (a writer that pops `block` keeps its `step`)
                chosen = old if changed_old and not changed_new and old in row else new
            if chosen not in row:
                row.pop(new, None)
                row.pop(old, None)
                return
            row[new] = row[chosen]
            if aliases:
                row[old] = row[new]
            else:
                row.pop(old, None)
    if not isinstance(plan, dict):
        return plan
    baseline = baseline if isinstance(baseline, dict) else {}
    old_tasks, old_blueprints = baseline.get("tasks") or {}, baseline.get("blueprints") or {}
    tasks, blueprints = plan.get("tasks"), plan.get("blueprints")
    for name, task in (tasks.items() if isinstance(tasks, dict) else ()):
        field(task, "step", "block", old_tasks.get(name) if isinstance(old_tasks, dict) else None)
    for name, rec in (blueprints.items() if isinstance(blueprints, dict) else ()):
        before = old_blueprints.get(name) if isinstance(old_blueprints, dict) else None
        field(rec, "steps", "blocks", before)
        if not isinstance(rec, dict):
            continue
        old_rows = (before.get("ledger") or []) if isinstance(before, dict) else []
        for i, row in enumerate(rec.get("ledger") or []):
            field(row, "step", "block", old_rows[i] if i < len(old_rows) else None)
    return plan


def adopted_task(plan, task, branch=None):
    """ships-default S3: the task a run's report goes to in a ship the yard's net adopted (plan.json's `adopted`). A
    run names its ship at the put and reports under its topic, while the net keyed its step by the step id: the task
    whose branch is the run's own takes the report, never a second, branchless task that keeps the ship from ending.
    TASK itself where the plan has it, is no adopted ship's, or no task holds the branch. Every writer of a run's
    task into a ship asks it: helm report, bin/ask relay, the tick's report and dispatch's ship_mode."""
    tasks = plan.get("tasks") if isinstance(plan.get("tasks"), dict) else {}
    if not isinstance(plan.get("adopted"), dict) or task in tasks:
        return task
    if branch is None:
        try:
            r = subprocess.run(["git", "symbolic-ref", "-q", "--short", "HEAD"], capture_output=True, text=True, timeout=5,
                               stdin=subprocess.DEVNULL)
            branch = r.stdout.strip() if r.returncode == 0 else ""
        except (OSError, subprocess.TimeoutExpired):
            branch = ""
    hit = [k for k, t in tasks.items() if branch and isinstance(t, dict) and t.get("branch") == branch]
    return hit[0] if len(hit) == 1 else task


def adopted_known(plan, task, branch=None):
    """adopted_task's task, or None where PLAN is a ship the yard adopted and no task of it takes the run: a writer
    that would make one (a digest, an answer, a mode) writes nothing there, since a branchless task the net never
    adopted keeps the ship from ending (adoptlib._settle waits on it). Any other plan keeps TASK's own word."""
    got = adopted_task(plan, task, branch)
    tasks = plan.get("tasks") if isinstance(plan.get("tasks"), dict) else {}
    return None if isinstance(plan.get("adopted"), dict) and got not in tasks else got


def load_plan(pid):
    try:
        plan = _step_names(json.loads((plan_dir(pid) / "plan.json").read_text()), aliases=True)
        return _LoadedPlan(plan) if isinstance(plan, dict) else plan
    except (OSError, ValueError):
        return None


@contextlib.contextmanager
def locked(pid):
    """The plan's write lock: a read-modify-write of plan.json holds it from its read to its save,
    so two writers (bin/plan, wharf's apply, wharf check --accept, the render's space) never lose
    each other's changes. Advisory, flock on plan.lock beside plan.json; no plan dir, no lock (nothing
    to lose, and a typo'd id leaves no empty plan behind). Re-entrant within a process: flock on a
    second open of the file would wait on this process's own lock (plan compile → render → deploy)."""
    d = plan_dir(pid)
    if not d.is_dir() or pid in _held:
        yield
        return
    with open(str(d / "plan.lock"), "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        _held.add(pid)
        try:
            yield
        finally:
            _held.discard(pid)


_held = set()


def save_plan(plan):
    d = plan_dir(plan["id"])
    d.mkdir(parents=True, exist_ok=True)
    plan["updated"] = now()
    plan.setdefault("salt", os.urandom(8).hex())  # public()'s guarded tokens; a plan from before it gets one
    if isinstance(plan, _LoadedPlan):
        _step_names(plan, aliases=True, baseline=plan._step_baseline)
    tmp = d / ("plan.json.%d.tmp" % os.getpid())
    stored = _step_names(json.loads(json.dumps(plan)))
    tmp.write_text(json.dumps(stored, indent=1, ensure_ascii=False, sort_keys=True))
    tmp.replace(d / "plan.json")
    if isinstance(plan, _LoadedPlan):
        plan._step_baseline = json.loads(json.dumps(plan))


# board-fixes (2026-11-14): a typed skipper's first dispatch makes the record its runs report to (`helm page`, no
# topic: "skipper <id8>", keyed by the skipper's session). That record is the skipper's own, never a ship: the board
# lists ships (the named plans a blueprint, a Course doc or `helm ship` made) and leaves a skipper to its own view.
# New records carry `skipper_record`; one made before the flag is known by the topic `helm page` gave it.
def skipper_record(plan):
    """True for a skipper's own record (plan.json or state()'s copy), which the board shows as no ship."""
    if not isinstance(plan, dict):
        return False
    # a record the skipper made a ship of (a blueprint laid into it, a due date or a cost set) is a ship
    if plan.get("blueprints") or plan.get("due") not in (None, "") or plan.get("cost") not in (None, ""):
        return False
    if plan.get("skipper_record"):
        return True
    pid = str(plan.get("id") or "")
    return bool(pid) and plan.get("topic") == "skipper %s" % pid[:8]


def adopted_fenced(plan):
    """True for a ship the yard's net adopted from a confidential scope (ships-default S1, R7; bin/adoptlib.py): the
    shared board, its page and Talk show nothing of it. An adoption whose mark does not read as False is fenced, and so
    is one whose scope the registry flags confidential now, or any while the registry does not read (round 2's item 4:
    a scope flagged after its ships were adopted)."""
    ad = plan.get("adopted") if isinstance(plan, dict) else None
    if ad is None:
        return False
    if not (isinstance(ad, dict) and ad.get("confidential") is False):
        return True
    now = _confidential_now()
    if now is None or ad.get("scope") in now[0]:
        return True
    repo = plan.get("repo")
    if not repo:
        return True
    try:   # a confidential scope that lists its repo now, each judged alone (round 3's item 1: a repo moved or added since)
        common = _common()
        key = common.repo_key(str(repo))
        if any(common.scope_of_repo(key, reg={"scopes": {n: sc}})[0] == n for n, sc in now[1].items()):
            return True
    except Exception:   # noqa: BLE001  # cq: broad-except a repo that cannot be judged stays fenced
        return True
    # a repo guarded since its adoption, or a guarded list that does not read: its topic came from text now guarded,
    # unless the net gave it the fixed one (round 3's item 2)
    return plan.get("topic") != ADOPTED_GUARDED_TOPIC and (guard_unread() or guarded(repo))


ADOPTED_GUARDED_TOPIC = "a guarded repo's build"   # adoptlib.GUARDED_TOPIC: an adopted ship of a guarded repo
_CONF_NOW = {}


def _confidential_now():
    """(names, {name: scope}) of the confidential scopes as the registry reads now, kept 10 s in this process (a board
    judges every adopted ship); None when it does not read, or no core loads."""
    t = time.time()
    key = (os.environ.get("CLAUDE_REPOS_JSON"), os.environ.get("REGATTA_CONFIG"))
    if _CONF_NOW.get("key") == key and 0 <= t - _CONF_NOW.get("at", 0) < 10:
        return _CONF_NOW["now"]
    try:
        common = _common()
        reg, torn = common.read_registry()
        conf = None if torn else common.confidential_scopes(reg=reg) if reg else {}
        now = None if conf is None else (set(conf), conf)
    except Exception:   # noqa: BLE001  # cq: broad-except a core that does not load fences, as a torn registry does
        now = None
    _CONF_NOW.update(key=key, at=t, now=now)
    return now


def new_plan(pid, topic, skipper=None, space=None, repo=None, due=None, cost=None, skipper_record=False):
    # salt: keys the guarded tasks' tokens in public() — kept in plan.json, never in a copy that leaves.
    # `manager` keeps its key on disk (the skipper's session); `due` and `cost` are the ship's (H1),
    # `started` is set by its first `wharf apply` — all three absent on a plan from before rename S5
    plan = {"id": pid, "topic": topic, "created": now(), "manager": skipper or {}, "space": space,
            "repo": repo, "tasks": {}, "milestones": [], "salt": os.urandom(8).hex()}
    if skipper_record:
        plan["skipper_record"] = True
    if due is not None:
        plan["due"] = due
    if cost is not None:
        plan["cost"] = cost
    save_plan(plan)
    (plan_dir(pid) / "events.jsonl").touch()
    return plan


def append_event(pid, ev):
    """One line, O_APPEND — children never edit, never conflict."""
    d = plan_dir(pid)
    if not d.is_dir():
        raise FileNotFoundError("no plan %s here (%s)" % (pid, d))
    ev = dict(ev)
    ev.setdefault("t", now())
    ev, line = fit(ev)
    fd = os.open(str(d / "events.jsonl"), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        os.write(fd, (line + "\n").encode())
    finally:
        os.close(fd)
    return ev


def _dumps(ev):
    return json.dumps(ev, ensure_ascii=False, sort_keys=True)


def _enc(text):
    """The bytes a string takes inside the line: its JSON encoding, escapes included."""
    return len(json.dumps(text, ensure_ascii=False).encode())


def _cut(text, budget):
    """The longest prefix of `text`, marked with an ellipsis, whose JSON encoding fits `budget`
    bytes — bisected on characters, so a code point is never split and a text heavy in escapes
    (a control character is six bytes as \\u0001) keeps all of itself that fits (second review,
    2026-10-11: cutting by raw bytes left such a text as "…" when most of it fit)."""
    if _enc(text) <= budget:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _enc(text[:mid] + "…") <= budget:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo] + "…"


def fit(ev):
    """(event, line): the event as one JSON line under MAX_LINE bytes. The free-text fields shrink
    first, the longest each round, each measured by its own JSON-encoded length; the JSON itself is
    never cut, so every line parses (a cut string was a torn line state() skipped, losing the
    report). If the text alone cannot make room, the line keeps the ESSENTIAL keys and says it was
    truncated."""
    line = _dumps(ev)
    while len(line.encode()) > MAX_LINE:
        longs = [(_enc(ev[k]), k) for k in SHRINK if isinstance(ev.get(k), str) and len(ev[k]) > 1]
        if not longs:
            break
        n, k = max(longs)
        over = len(line.encode()) - MAX_LINE
        ev[k] = _cut(ev[k], n - over)
        line = _dumps(ev)
    if len(line.encode()) > MAX_LINE:
        ev = {k: ev[k] for k in ESSENTIAL if k in ev}
        ev["truncated"] = True
        line = _dumps(ev)
    return ev, line


def events(pid):
    try:
        lines = (plan_dir(pid) / "events.jsonl").read_text().splitlines()
    except OSError:
        return []
    out = []
    for x in lines:
        try:
            e = json.loads(x)
        except ValueError:
            continue  # a torn line from a crash: skipped, never fatal
        if isinstance(e, dict):  # valid JSON that is no object (`[]`, `null`) is skipped too: every reader calls e.get
            out.append(e)
    return out


def list_plans():
    root = plans_root()
    try:
        return sorted(p.name for p in root.iterdir() if (p / "plan.json").is_file())
    except OSError:
        return []


# ---------------------------------------------------------------------------- the mode (skipper-modes S1)

# A sent task's mode, read at the moment of each decision (docs/skipper-modes-2026-10-21.md, "The
# mode"): `default` — a skipper answers `Reversible: yes`, escalates the rest; `ask` — nothing
# answers but the owner; `dnd` — `keel yolo --dnd`, the held classes relayed; `yolo` — `keel yolo`, every
# bare pick. plan.json is the authority: a task's own `mode`, else the ship's (`helm mode`, `wharf
# apply` from the blueprint, `dispatch --mode`); DISPATCH_MODE (or an ask's recorded mode) only a
# hint; then the scope's `mode` in repos.json; then `default`. A session the owner types in has no mode
# (stated, was D2): run_mode says None for it, and nothing suspends or answers for it.
MODES = ("default", "ask", "dnd", "yolo")
# task_mode's `where` for a scope read while repos.json is torn: `ask` for this decision only. A writer
# that would keep the mode (dispatch's DISPATCH_MODE and run record, wharf's `mode_refused`) asks
# torn_read() first and keeps nothing, so the mode heals with the registry (the follow-ups' landing review)
TORN_WHERE = "the registry is unreadable (repos.json): read as ask"


def torn_read(pair):
    """True when a (mode, where) pair is task_mode's torn-registry `ask`, which no writer may keep."""
    return bool(pair) and pair[1] == TORN_WHERE


def task_mode(pid=None, task=None, repo=None, hint=None):
    """(mode, where it was read) for a sent task: the plan's task, the plan, the hint, the scope — `ask`
    where the scope cannot be read because the registry is torn."""
    plan = load_plan(pid) if pid else None
    if plan:
        t = (plan.get("tasks") or {}).get(task) if task else None
        if isinstance(t, dict) and t.get("mode") in MODES:
            return t["mode"], "ship %s, task %s" % (pid, task)
        if plan.get("mode") in MODES:
            return plan["mode"], "ship %s" % pid
    if hint in MODES:
        return hint, "the run's DISPATCH_MODE"
    repo = repo or (plan or {}).get("repo")
    # a torn or conflicted repos.json reads as no scopes (the core's registry_unreadable trap), so a
    # scope's `ask` would read `default` and every refusal keyed on it would fail open: read as ask,
    # the bottom of the ladder, until it reads again (follow-ups item 6). One parse judges the tear and
    # reads the scope (item 9), so the two cannot see two different files
    c, reg, torn = None, None, False
    try:
        c = _common()
        if repo and hasattr(c, "read_registry"):
            reg, torn = c.read_registry()
        elif repo:   # a core from before read_registry: two reads, as before
            torn = c.registry_unreadable()
    except Exception:  # a core without them: the reading below, as before
        torn = False
    if torn:
        return "ask", TORN_WHERE
    try:
        name, sc = (c.scope_of_repo(repo, reg=reg) if reg is not None else c.scope_of_repo(repo)) if repo else (None, {})
    except Exception:  # a core without scope_of_repo, a registry that will not read: the default
        name, sc = None, {}
    if isinstance(sc, dict) and sc.get("mode") in MODES:
        return sc["mode"], "scope %s" % name
    return "default", "the default"


def run_task_mode(pid, task, repo, hint, branch=None):
    """task_mode for a run's own mode (its fire, its environment, its record). In a ship the yard's net adopted (every
    run with no skipper names its net id since ships-default S3), the step's or the ship's mode is a ceiling over the
    rest of the ladder (the hint, the scope), never a word that raises it: branch_mode's adopted rule (S1). The step is
    the one holding BRANCH (adopted_task; None reads the cwd's branch)."""
    plan = load_plan(pid) if pid else None
    if not (plan and isinstance(plan.get("adopted"), dict)):
        return task_mode(pid, task, repo, hint)
    return _lower(task_mode(None, None, repo or plan.get("repo"), hint), adopted_ceiling(plan, pid, task, branch))


def adopted_ceiling(plan, pid, task, branch=None):
    """(mode, where) of an adopted ship's step holding the run, else of the ship, or None: the ceiling run_task_mode,
    fire_mode and branch_mode lower the rest of the ladder under. None for a plan the yard's net did not adopt."""
    if not (plan and isinstance(plan.get("adopted"), dict)):
        return None
    tid = adopted_task(plan, task, branch) if task else None
    t = (plan.get("tasks") or {}).get(tid) if tid else None
    return ((t["mode"], "ship %s, task %s" % (pid, tid)) if isinstance(t, dict) and t.get("mode") in MODES
            else (plan["mode"], "ship %s" % pid) if plan.get("mode") in MODES else None)


def run_mode(environ=None):
    """(mode, where) for the session reading it from its own environment; (None, why) for a session
    the owner types in — no CLAUDE_UNATTENDED, no ship, no DISPATCH_MODE."""
    e = os.environ if environ is None else environ
    if not e.get("CLAUDE_UNATTENDED") and not env("ship", e) and not e.get("DISPATCH_MODE"):
        return None, "a session the owner types in has no mode"
    return run_task_mode(env("ship", e), e.get("DISPATCH_TASK"), e.get("DISPATCH_REPO"), e.get("DISPATCH_MODE"))


# skipper-modes S3b: the ladder's order, and who may climb it. Landing follows the mode (`ask` never
# lands by itself, `dnd` bar the held slice, `yolo` whatever the gates pass), so a raise is a merge yes:
# only the owner gives it. Every writer of a mode — `helm mode`, `dispatch --mode`/`--yolo`, `wharf apply`'s
# blueprint mode — asks raise_refusal first; an unattended caller (CLAUDE_UNATTENDED, every dispatched
# run) may keep or lower a mode, never raise it, or a run could write itself the yes to merge.
MODE_RANK = {"ask": 0, "default": 1, "dnd": 2, "yolo": 3}


def raise_refusal(old, new, environ=None):
    """None when `new` may replace `old` for this caller, else the refusal's words. A raise is any step
    up MODE_RANK (`ask` → `default` included); `old` None reads as `default`."""
    e = os.environ if environ is None else environ
    if new not in MODE_RANK or MODE_RANK[new] <= MODE_RANK.get(old or "default", 1):
        return None
    if not e.get("CLAUDE_UNATTENDED"):
        return None
    return ("mode %s over %s is a raise, and only the owner raises a mode (an unattended caller, CLAUDE_UNATTENDED=%s): "
            "landing follows the mode, so a raise is a yes to merge (skipper-modes S3b)" % (new, old or "default", e.get("CLAUDE_UNATTENDED")))


def runs_dir():
    return Path(os.environ.get("HOME") or Path.home()) / "Library/Logs/claude-weekly/run-seed-runs"   # dispatch-rc RUNS


def branch_modes_file():
    return plans_root() / "branch-modes.json"


@contextlib.contextmanager
def branch_modes_locked():
    """branch-modes.json's write lock (flock on branch-modes.lock beside it): `helm mode --branch`'s
    read-modify-write holds it, as plan.json's writers hold locked() (follow-ups item 5)."""
    f = branch_modes_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(str(f.with_suffix(".lock")), "w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        yield


LEGACY = " (no repo: a lowering only)"   # branch_override's `where` suffix for a key-less entry


def under_ship(over, tm):
    """A `helm mode --branch` entry (OVER) beside a sent task's mode (TM, task_mode's pair): for a task
    of a ship, the lower of the two — a ship's mode is a ceiling no branch entry outlasts, so a ship
    lowered to `ask` stays ask whatever an older `--branch B yolo` says (the follow-ups' landing
    review); for a run with no ship, the entry, the lowering verb it was made for. An entry written
    before entries named their repo (LEGACY) can only lower: it may be another repo's same-named
    branch (item 7). None: TM. The one combiner of the ladder: fire_mode and branch_mode both end here."""
    if not over:
        return tm
    lower = tm and MODE_RANK.get(tm[0], 1) < MODE_RANK.get(over[0], 1)
    if lower and (str(tm[1]).startswith("ship ") or str(over[1]).endswith(LEGACY)):
        return tm
    return over


def fire_mode(pid, task, repo, hint, branch):
    """(mode, where) dispatch's fire-time and launch reads use: the branch entry under the ship's
    mode (under_ship), one reader for both call sites. An adopted ship's mode is a ceiling over the entry too
    (branch_mode's outer _lower): run_task_mode's pair may be the hint's, which a keyed entry outranks."""
    plan = load_plan(pid) if pid else None
    ceiling = adopted_ceiling(plan, pid, task, branch or "")
    return _lower(under_ship(branch_override(branch, repo), run_task_mode(pid, task, repo, hint, branch or "")), ceiling)


def own_mode(pid, task, repo, hint, branch):
    """(mode, where) the run keeps as its own word (dispatch's DISPATCH_MODE, its record's `task_mode`): fire_mode's
    pair without an adopted ship's ceiling, so a ship the owner raises again later reaches the run (each reader
    applies the ceiling anew). Any other plan: fire_mode's pair, as before ships-default S3."""
    plan = load_plan(pid) if pid else None
    if not (plan and isinstance(plan.get("adopted"), dict)):
        return fire_mode(pid, task, repo, hint, branch)
    return under_ship(branch_override(branch, repo), task_mode(None, None, repo or plan.get("repo"), hint))


def branch_key(branch, repo):
    """branch-modes.json's key for BRANCH of REPO: "<repo key>|<branch>" (item 7: every entry names its
    repo, branch names repeat across repos by design), None without a repo."""
    try:
        key = _common().repo_key(repo) if repo else None
    except Exception:
        key = None
    if key and key.startswith("/"):   # outside the projects folder a key is the path: one spelling per checkout
        key = str(Path(key).resolve())
    return "%s|%s" % (key, branch) if key and branch else None


def branch_override(branch, repo=None):
    """(mode, where) a `helm mode --branch` set on BRANCH of REPO, else None. dispatch's fire-time and
    launch reads ask it before task_mode (item 5). A key-less entry — written before entries named
    their repo — still counts, marked LEGACY, so under_ship lets it lower only; a reader with no repo
    reads only that one (the follow-ups' landing review, item 7)."""
    if not branch:
        return None
    bm = load_branch_modes()
    key = branch_key(branch, repo)
    e = bm.get(key) if key else None
    if isinstance(e, dict) and e.get("mode") in MODES:
        return e["mode"], "helm mode --branch %s" % branch
    e = bm.get("|%s" % branch)
    if isinstance(e, dict) and e.get("mode") in MODES:
        return e["mode"], "helm mode --branch %s%s" % (branch, LEGACY)
    return None


def yield_branch_entry(branch, repo, mode):
    """A newer `dispatch --mode MODE` on BRANCH of REPO, once its job is scheduled: an entry the branch
    has (keyed, or a key-less one from before) is replaced by MODE, keyed by REPO, under the file's lock;
    the entry it read ({"mode", "ts"}) or None, and then nothing is written. The last writer wins without
    a reader comparing clocks (item 7). Replaced, not dropped: a dropped entry let the branch's older run
    record read through until the new run fired, a higher mode than either word, and stayed dropped when
    the schedule refused afterwards (the second landing review). A key-less entry stays: it may be
    another repo's same-named branch's lowering, and the keyed one is read before it here."""
    key = branch_key(branch, repo)
    if not key or mode not in MODES:
        return None
    with branch_modes_locked():
        bm = load_branch_modes()
        was = bm.get(key) if isinstance(bm.get(key), dict) else bm.get("|%s" % branch)
        if not isinstance(was, dict):
            return None
        bm[key] = {"mode": mode, "ts": int(time.time()), "by": "dispatch --mode"}
        f = branch_modes_file()
        tmp = f.with_name("%s.%d.tmp" % (f.name, os.getpid()))
        tmp.write_text(json.dumps(bm, indent=1, sort_keys=True) + "\n")
        os.replace(tmp, f)
    return was


def load_branch_modes():
    """{"<repo key>|<branch>" or "|<branch>": {"mode", "ts"}} — `helm mode --branch`'s writes."""
    try:
        d = json.loads(branch_modes_file().read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _same_repo(a, b):
    """Two repos name one registry key — a path or a key each; either missing matches (landing review 14)."""
    if not a or not b:
        return True

    def norm(r):   # a worktree is its checkout, outside the projects folder too (repo_key keeps those as given)
        s = str(r)
        if s.startswith("/"):
            q = Path(s).resolve()
            i = q.parts.index(".claude") if ".claude" in q.parts else None
            s = str(Path(*q.parts[:i])) if i is not None and q.parts[i + 1:i + 2] == ("worktrees",) else str(q)
        try:
            return _common().repo_key(s)
        except Exception:  # a core without repo_key: the name as given
            return s
    return norm(a) == norm(b)


def branch_mode(branch, repo=None):
    """(mode, where) for the newest sent task on BRANCH, for a reader that holds only a worktree (the
    `keel stand` sweep): a `helm mode --branch` set on it (the lowering verb for a run with no ship),
    the plan task naming the branch, else the newest run record of it (its `task_mode`, dispatch's
    hint, and its ship), else (None, why) — no sent task, so no mode. With REPO, a task or record of
    another repo's same-named branch is not this one's."""
    if not branch:
        return None, "no branch"
    over = branch_override(branch, repo)
    ceiling, match = None, None
    for pid in list_plans():
        plan = load_plan(pid) or {}
        if plan.get("standing_asks"):
            continue   # a relay's record never supplies or overrides the branch's execution mode
        if plan.get("adopted"):
            # a ship the yard's net adopted (ships-default S1) sends nothing, so the run's own record keeps saying its
            # mode; a mode the owner set on it (`helm mode`, the board's switch) is a ceiling over that record's, as a
            # ship's is over a branch entry (under_ship), never a word the landing readers skip (round 1's item 7)
            for tid, t in (plan.get("tasks") or {}).items():
                if isinstance(t, dict) and branch in (t.get("branch"), t.get("seeded_branch")) \
                        and _same_repo(repo, t.get("repo") or plan.get("repo")) \
                        and (t.get("mode") in MODES or plan.get("mode") in MODES):
                    tm = task_mode(pid, tid, repo or t.get("repo"))
                    if ceiling is None or MODE_RANK.get(tm[0], 1) < MODE_RANK.get(ceiling[0], 1):
                        ceiling = tm
            continue
        if match is None:
            match = next(((pid, tid, repo or t.get("repo")) for tid, t in (plan.get("tasks") or {}).items()
                          if isinstance(t, dict) and branch in (t.get("branch"), t.get("seeded_branch"))
                          and _same_repo(repo, t.get("repo") or plan.get("repo"))), None)
    if match is not None:
        # the first plan naming it, judged once every adopted ship's ceiling is read: an adopted ship that sorts after
        # it lowers it too (round 2's item 3)
        return _lower(under_ship(over, task_mode(*match)), ceiling)
    best = None
    try:
        for f in runs_dir().glob("*.json"):
            try:
                r = json.loads(f.read_text())
            except (OSError, ValueError):
                continue
            # a record with neither `task_mode` nor `plan` is no sent task: dispatch --start (autofinish's
            # /finish launch) and probes write none, and the launch's own record must not hide the build
            # run's mode from the next judge — a retried dnd launch read `default` (skipper-modes S3b).
            # `mode_unread`: a sent task whose fire-time mode was read while repos.json was torn, kept
            # with no mode so it heals (the follow-ups' landing review)
            if not isinstance(r, dict) or r.get("branch") != branch \
                    or not (r.get("task_mode") or r.get("plan") or r.get("mode_unread")) \
                    or not _same_repo(repo, r.get("repo")):
                continue
            if best is None or (r.get("started") or 0) > (best.get("started") or 0):
                best = r
    except OSError:
        pass
    if best is None:
        # a key-less entry may be another repo's (LEGACY): with no sent task here to lower, it is no mode
        # of this branch's — returned bare, it raised a mode-less branch (the second landing review)
        if over and str(over[1]).endswith(LEGACY):
            return ceiling or (None, "no sent task on %s (a key-less helm mode --branch entry lowers only)" % branch)
        return _lower(over, ceiling) if over else (ceiling or (None, "no sent task on %s" % branch))
    # the ladder's one combiner (item 8): the entry beside the record's mode, as at fire time
    return _lower(under_ship(over, run_task_mode(best.get("plan"), best.get("topic"), repo or best.get("repo"),
                                                 best.get("task_mode"), branch)), ceiling)


def _lower(tm, ceiling):
    """The lower of a (mode, where) pair and an adopted ship's CEILING (branch_mode); either may be None."""
    if not ceiling or not tm or not tm[0]:
        return tm if (tm and tm[0]) else (ceiling or tm)
    return ceiling if MODE_RANK.get(ceiling[0], 1) < MODE_RANK.get(tm[0], 1) else tm


# ---------------------------------------------------------------------------- the merge

def guarded(repo, *, include_scopes=True):
    """A repo path or name in the guarded list — the one test every bin/ caller uses (bin/ask,
    helm_render, stalls, session_status). Any path part counts: a worktree's toplevel
    (…/<repo>/.claude/worktrees/x) is named for its topic, not its repo. Case-folded: APFS is
    case-insensitive, so `Notes` is notes. include_scopes=False checks the guarded names
    alone, for a caller that already fences scopes from its own registry snapshot."""
    if not repo:
        return False
    try:
        if _sheep_gate and include_scopes:
            return bool(_sheep_gate.private_part(str(repo)))
    except Exception:  # cq: broad-silent the sheep gate is a peer hook: its failure falls to the guarded names below
        pass
    names = {g.casefold() for g in GUARDED}
    return any(part.casefold() in names for part in Path(os.path.expanduser(str(repo))).parts)


_guarded_repo = guarded  # the older name, kept for its callers

BOARD_GUARDED_KEY = "helm/board-guarded"


BOARD_WHOLE_WORDS = ("whole",)


def board_strips():
    """True when the shared board strips a guarded repo's cards to placeholders (K6): where its space has readers
    besides the owner, said in `helm/board-guarded` (`strip`). Absent, or `whole`, the board shows them whole: its
    space is the owner's alone, and the owner reads every repo (the owner, 2026-12-15: "helm is mine, and I do have
    access to all repos … for now the shared helm is the destination"). The key only narrows, so anything else that is
    present strips: another word (`Strip`, `strip: yes`, `on`), a key that does not read, and a core that does not load
    (traps-guards: a narrowing key present but unreadable narrows everything). Never raises."""
    try:
        words, why = _common().config_read(BOARD_GUARDED_KEY)
    except Exception:   # noqa: BLE001  # cq: broad-except no core: the key cannot be read, so the board strips
        return True
    if why:
        return True
    if words is None:
        # truly absent widens; a link whose target is gone (a Drive not mounted) is present and unread: it strips
        try:
            return os.path.lexists(str(Path(_common().CONFIG) / BOARD_GUARDED_KEY))
        except Exception:   # noqa: BLE001  # cq: broad-except no config dir: the key cannot be read, so the board strips
            return True
    said = " ".join(words).casefold().split()
    return not (said and all(w in BOARD_WHOLE_WORDS for w in said))


def board_guarded(repo):
    """guarded(REPO) as the board judges it: a guarded repo's card is hidden only while board_strips() says so."""
    return board_strips() and guarded(repo)


# What an ask row may carry when guarded() cannot be trusted (a torn registry, no `regatta/guarded`): a doc's
# own words, which ask poll's scan and the board's poll cards both keep home then (helm-board-ux S2), and the
# worktree's path, whose folders above the repo may name what guarded() missed (finish review)
DOC_TEXT = ("section", "summary", "doc_title", "options", "worktree", "tradeoffs")


def guard_unread(fresh=False, missing_ok=False, *, include_scopes=True):
    """True when guarded() cannot be trusted to name every guarded repo: keel's gate did not load (the
    fallback list knows no confidential scope), its `regatta/guarded` key did not read where the
    overlay is installed (PRIVATE_UNREAD), or its confidential roots did not read (None: a torn
    registry, no core). What leaves the machine on guarded()'s word — the stall road's issues — fails
    closed on it. fresh: the roots read again (they are cached per process). missing_ok: a host with no
    `regatta/guarded` at all (the node, a stranger's install) reads as its list, nothing guarded by name, for a
    road that only refuses on it (ask's resume and git road, runs-exit-when-done round 6); a key that did not
    read, no gate and a torn registry still fail closed. include_scopes=False checks the
    guarded-name policy alone; that caller must judge its registry snapshot. Never raises."""
    g = _sheep_gate
    if g is None:
        return True
    try:
        if getattr(g, "PRIVATE_UNREAD", False):
            return True
        if getattr(g, "_GUARDED", ()) is None and not missing_ok:
            return True   # no `regatta/guarded` at all, overlay or not: an empty file is "nothing guarded", a missing one is unknown

        if not include_scopes:
            return False

        roots = getattr(g, "confidential_roots", None)
        if roots is None:
            return False   # a gate from before confidential scopes: its list is the whole list
        if fresh and hasattr(roots, "cache_clear"):
            roots.cache_clear()
        return roots() is None
    except Exception:   # noqa: BLE001
        return True


def guard_unread_safe() -> bool:
    """guard_unread(missing_ok=True), tolerating a stub or older caller without missing_ok."""
    try:
        return bool(guard_unread(missing_ok=True))
    except TypeError:
        return bool(guard_unread())


def state(pid, at=None):
    """The merged plan: header, tasks (with blockers, asks, parked, cost, estimate), milestones."""
    plan = load_plan(pid)
    if plan is None:
        raise FileNotFoundError("no plan %s" % pid)
    at = at or now()
    raw = events(pid)   # charterers() reads the file's order: a charter line's stamp may be from a clock that stepped back
    evs = sorted(raw, key=lambda e: e.get("t", 0))
    tasks = {}
    for name, t in (plan.get("tasks") or {}).items():
        tasks[name] = {"id": name, "title": t.get("title") or name, "by": doer(t), "step": step_id(t), "block": step_id(t),
                       "kind": t.get("kind") or "session", "branch": t.get("branch"), "repo": t.get("repo") or plan.get("repo"),
                       "pr": t.get("pr"), "deps": list(t.get("deps") or []), "owns": list(t.get("owns") or []),
                       "live": list(t.get("live") or []), "status": "planned", "eta": t.get("eta"),
                       "eta_by": "manager" if t.get("eta") else None, "cost_est": t.get("cost_est"),
                       "cost": None, "progress": None, "started": None, "updated": None, "parked": [],
                       "parked_at": None, "asks": [], "session": t.get("session"), "host": None, "harness": None,
                       "check": t.get("check"), "waiting_for": None, "milestone": t.get("milestone"),
                       "blueprint": _step_fields(t), "after_branches": list(t.get("after_branches") or []),
                       "superseded": bool(t.get("superseded")),   # S9: a step the doc superseded never lands
                       **dict.fromkeys(SENT_FIELDS)}
    asks = {}
    for e in evs:
        name = e.get("task")
        if not name:
            continue   # a ship-level event: a lease's, a charter's (charterers() reads those)
        t = tasks.setdefault(name, {"id": name, "title": name, "by": None, "step": None, "block": None, "kind": "session", "branch": None,
                                    "repo": plan.get("repo"), "pr": None, "deps": [], "owns": [], "live": [],
                                    "status": "planned", "eta": None, "eta_by": None, "cost_est": None, "cost": None,
                                    "progress": None, "started": None, "updated": None, "parked": [], "parked_at": None,
                                    "asks": [], "session": None, "host": None, "harness": None, "check": None,
                                    "waiting_for": None, "milestone": None, "blueprint": None, **dict.fromkeys(SENT_FIELDS)})
        if _guarded_repo(e.get("repo")):
            t["guarded_event"] = True  # K6: one event from a guarded repo guards the whole task
        st = e.get("status")
        if st:
            if st == "running" and not t["started"]:
                t["started"] = e.get("t")
            if st == "running" and t["status"] in ("planned", "blocked", "failed", "built") + DONE:
                # this round's start (the first run, a retry, a fix round): the ladder's under-way step. A run
                # resuming after an ask (relayed, parked, waiting → running) is the same round (finish review)
                t["run_started"] = e.get("t")
            if st in ("built",) + DONE and not t.get("built_at"):
                t["built_at"] = e.get("t")   # the ladder's built end (S2): never its landing, nor a later report
            elif st not in ("built",) + DONE:
                t["built_at"] = None          # reopened (a fix round): built again later
            t["status"] = st
        for k in ("progress", "session", "host", "harness", "branch", "pr", "check", "waiting_for"):
            if e.get(k):
                t[k] = e[k]
        if isinstance(e.get("digest"), dict):   # framework overhead S3: the tick's run-end digest, the newest kept
            t["digest"] = e["digest"]
        elif st == "running":   # a new run (a retry, a fix round): the last end's digest is no longer the card's news
            t["digest"] = None
        if e.get("sent_at") and not e.get("picked_up_at") and t.get("picked_up_at") and e["sent_at"] > t["picked_up_at"]:
            t["picked_up_at"] = t["picked_up_by"] = None   # sent again after a pickup (a hand-back, a rejoin): a new send
        for k in SENT_FIELDS:
            if e.get(k) and not (k.startswith("picked_up") and t.get(k)):   # the first pickup is the send's pickup
                t[k] = e[k]
        if doer(e):
            t["by"] = doer(e)
        if e.get("eta") is not None:
            t["eta"], t["eta_by"] = e["eta"], "child"
        if e.get("cost") is not None:
            t["cost"] = e["cost"]
        for k in ("owns", "live"):
            for x in e.get(k) or []:
                if x not in t[k]:
                    t[k].append(x)
        if "parked" in e:
            t["parked"] = list(e.get("parked") or [])
            t["parked_at"] = e.get("t") if t["parked"] else None
        if e.get("ask"):
            a = asks.setdefault(e["ask"], {"ref": e["ask"], "task": name, "opened": e.get("t"), "answered": None,
                                           "status": st, "summary": e.get("summary"), "reversible": e.get("reversible"),
                                           "recommended": e.get("recommended"), "backend": e.get("backend"),
                                           "mode": e.get("mode")})
            if (plan.get("standing_asks") or a.get("answer_from") == "document") and a.get("answered") and e.get("t", 0) > a["answered"]:
                a["answered"], a["opened"] = None, e["t"]   # the same item re-asked after its answer: a new hold
                a.pop("live_at", None)
            a["status"] = st or a["status"]
            # `ask_hash` is the question as relayed (S29's subject); a card's `hash` is the question as it reads now
            for k in ("summary", "reversible", "recommended", "backend", "mode", "doc", "ask_head", "ask_hash"):
                if e.get(k):
                    a[k] = e[k]
            # the head, hash, repo and branch come from one relay: what the newest could not read is absent, never an
            # older relay's. A relay is told by its keys (`to`, or the `ask_head` a trim keeps), its head may be None.
            # A report about the ask stamps the reporter's own repo and branch, so it only fills a gap no relay left
            relayed = "to" in e or "ask_head" in e
            for k in ("ask_head", "ask_hash", "repo", "branch"):
                v = None if k == "branch" and str(e.get(k) or "").endswith("…") else e.get(k)   # a name fit() cut is no branch
                if relayed and not v:
                    a[k] = None   # kept as a key: a relay spoke and left it out, so no reader falls back to the task's
                elif k in ("repo", "branch") and v and (relayed or k not in a):
                    a[k] = v
            # skipper-resilience S5: who the last relay went to (bin/ask relay's `to`, set or None),
            # when, and whether the skipper escalated it — read by the re-hail and the deaf rule
            if "to" in e:
                a["to"], a["relayed_at"], a["to_host"] = e.get("to"), e.get("t"), e.get("to_host")
            # keel-answer-shapes S11, the reply road's contract: `pick_mode` is taken from every relay event as given,
            # and absent clears it. A relay event carries `to`; one fit() cut to its ESSENTIAL keys has lost `to` and
            # says `truncated` (an escalation's event has neither): it too clears the mark, so a re-hail never offers a
            # set the newest relay no longer records. bin/ask relay writes `one` on an unmarked re-relay
            if "to" in e or e.get("truncated"):
                pm = e.get("pick_mode")
                a["pick_mode"] = pm if pm in ("any", "one") else None
            if e.get("escalated"):   # `helm skipper --escalate`: one ask the skipper handed the owner
                a["escalated"] = True
        if e.get("answered"):
            a = asks.get(e["answered"])
            if a:
                a["answered"] = e.get("t")
                a["answer_from"] = e.get("from")
            t["parked"] = [p for p in t["parked"] if not e["answered"].endswith("#" + p)]
        if e.get("ask_live") and e["ask_live"] in asks:
            asks[e["ask_live"]]["live_at"] = e.get("t")
        if e.get("step_live", e.get("block_live")):
            t["live_at"] = e.get("t")
        # a send's mark or pickup is not the task's own news (the board's ages), nor the tick's run-end digest, written
        # up to HANDOVER_GRACE after the end: S7's quiet on a dependant and "Done today" read the run's own time
        if not set(e) <= SEND_ONLY and not isinstance(e.get("digest"), dict):
            t["updated"] = e.get("t")
    for a in asks.values():
        t = tasks.get(a["task"])
        if t is None:
            continue
        a["open"] = not a["answered"] and t["status"] not in OVER
        t["asks"].append(a)
    # blockers and the estimate
    for t in tasks.values():
        b = []
        for d in t["deps"]:
            dep = tasks.get(d)
            if not dep or dep["status"] not in BUILT:
                b.append("waits on %s" % d)
            elif t.get("kind") != "human" and dep.get("kind") != "human" and dep.get("branch") and not dep.get("superseded") \
                    and dep["status"] not in LANDED and dep_landed(dep, plan)[0] != "landed":
                b.append("waits on %s to land" % d)
        if t.get("waiting_for"):
            b.append(t["waiting_for"])
        b += ["open ask %s" % a["ref"] for a in t["asks"] if a["open"]]
        t["blockers"] = b
        t["est_to_go"], t["est_kind"] = _estimate(t, at)
        t["overrun"] = bool(t["eta"] and t["status"] not in OVER and at > float(t["eta"]))
        t["guarded"] = _guarded_repo(t.get("repo")) or bool(t.pop("guarded_event", False))
        t["owner"] = t["by"]   # the field's old name, for a page whose script predates S5 (until S8)
        t["send"] = ("picked up" if t.get("picked_up_at") else "sent") if t.get("sent_by") else None
    totals = {"cost": sum(t["cost"] or 0 for t in tasks.values()),
              "est_to_go": sum(t["est_to_go"] or 0 for t in tasks.values()),
              "open_asks": sum(1 for t in tasks.values() for a in t["asks"] if a["open"])}
    ms = []
    for m in plan.get("milestones") or []:
        under = [t for t in tasks.values() if t.get("milestone") == m["name"]]
        ms.append(dict(m, open=sum(1 for t in under if t["status"] not in OVER)))
    # the ship's card (H1): started at its first apply, else its first running task; due and cost as
    # `helm ship` set them; none of the three on a plan from before rename S5
    first_run = min([t["started"] for t in tasks.values() if t.get("started")] or [None], key=lambda x: x or 0)
    live, gone = charterers(raw, at)
    return {"standing_asks": bool(plan.get("standing_asks")), "skipper_record": skipper_record(plan),
            "charterers": live, "charterers_gone": gone,"id": plan["id"], "topic": plan.get("topic"), "manager": plan.get("manager") or {},
            "started": plan.get("started") or first_run, "due": plan.get("due"), "cost": plan.get("cost"),
            "space": plan.get("space"), "repo": plan.get("repo"), "created": plan.get("created"),
            "as_of": at, "host": host(), "updated": max([t["updated"] or 0 for t in tasks.values()] + [plan.get("updated") or 0]),
            "tasks": [tasks[k] for k in _order(plan, tasks)], "milestones": ms, "totals": totals,
            # public() keys the guarded tokens with it and drops it; a plan from before the salt
            # falls back to its id until the skipper's next write adds one (save_plan)
            "guard_salt": plan.get("salt") or plan["id"],
            # the docs the ship's steps were compiled from (helm compile), for the hill's decision counts
            # (ladder): absolute paths on this host, so public() drops them
            "docs": sorted({str(t["doc"]) for name, t in (plan.get("tasks") or {}).items() if isinstance(t, dict) and t.get("doc")
                            and not (tasks.get(name) or {}).get("guarded")})}   # a guarded step's doc is counted nowhere (K6)


def _charter_t(e):
    """A charter line's time; one that is no number reads as 0."""
    t = e.get("t", 0)
    return t if isinstance(t, (int, float)) and not isinstance(t, bool) else 0


def charter_lines(evs):
    """The verb's own lines, as charterers() reads them: a task's line, and any line a wire intake wrote
    (`via`, `wire`: a Talk REPORT), is no charter, whatever keys it carries."""
    return [e for e in evs if e.get("charter") in CHARTER_KINDS and not (e.get("task") or e.get("via") or e.get("wire"))]


def charterers(evs, at=None):
    """([live], [gone]) from a ship's events, in the order each charterer first joined: one row per session,
    {session, host, road, since, renewed} — `since` its first join, `renewed` its newest join or renewal —
    and, once gone, `gone` (when) and `why` (`left`, a leave's own why, or `lapsed`). A join after a leave or
    a lapse starts a new charter (a new `since`). A renewal of a session not chartering adds nothing: the
    verb refuses it, and a stray line in the file is no join. A lapsed Talk charterer is gone at its lapse,
    renewed + CHARTER_LAPSE, whatever is read later. The lapse is the road's (charter_lapses): every road but
    CHARTER_SEES_END lapses, no road included. Only the verb's own lines count: a task's line, and any line a
    wire intake wrote (`via`, `wire`: a Talk REPORT), is no charter, whatever keys it carries; a line whose time
    is no number reads as 0, so one torn task line never stops a charter's read. Lines are read in the file's
    order, never sorted by time: the verb writes each one under the plan's lock, so the file's order is the order
    written, while a clock that stepped back would sort a rejoin before the leave it follows (the closing review);
    a caller passes events() as read (state() does). `renewed` is the newest line's own stamp, so a lapse counts
    from the clock that wrote it. A row is gone once it has a `gone` key, whatever its time reads as."""
    at = now() if at is None else at
    rows = {}
    for e in charter_lines(evs):
        kind, sid = e.get("charter"), e.get("charterer")
        if not isinstance(sid, str) or not sid:
            continue
        t = _charter_t(e)
        r = rows.get(sid)
        if r and "gone" not in r and charter_lapses(r["road"]) and t > r["renewed"] + CHARTER_LAPSE:
            r["gone"], r["why"] = r["renewed"] + CHARTER_LAPSE, "lapsed"   # it lapsed before this event came
        if kind == "chartered":
            if r is None or "gone" in r:
                rows.pop(sid, None)   # a new charter goes last, in join order
                r = rows[sid] = {"session": sid, "host": None, "road": None, "since": t, "renewed": t}
            r["renewed"] = t
        elif r is None or "gone" in r:
            continue
        elif kind == "charter renewed":
            r["renewed"] = t
        else:
            r["gone"], r["why"] = t, e.get("why") or "left"
            continue
        if isinstance(e.get("charterer_host"), str) and e["charterer_host"]:
            r["host"] = e["charterer_host"]
        if e.get("road") in CHARTER_ROADS:   # a road hail has; anything else leaves the one it had
            r["road"] = e["road"]
    live, gone = [], []
    for r in rows.values():
        if "gone" not in r and charter_lapses(r["road"]) and at > r["renewed"] + CHARTER_LAPSE:
            r["gone"], r["why"] = r["renewed"] + CHARTER_LAPSE, "lapsed"
        (gone if "gone" in r else live).append(r)
    return live, gone


# A blueprint step's fields in plan.json (bin/plan task; docs/record/orchestration-orca-2026-10-15.md Q1): what
# the plan keeps that Orca has no slot for. Nested under "blueprint" in state(): its `host` is where the
# step runs, not the host a report came from (the task's own `host`).
STEP_FIELDS = ("provider", "agent", "host", "done_when", "orca_task", "orca_dispatches")


def _step_fields(t):
    got = {k: t[k] for k in STEP_FIELDS if t.get(k) not in (None, "", [])}
    if t.get("ship"):
        got["name"] = t["ship"]
    return got or None


def _order(plan, tasks):
    declared = list((plan.get("tasks") or {}).keys())
    return declared + [k for k in tasks if k not in declared]


def _estimate(t, at):
    """(dollars to completion, 'manager' | 'est.' | None): the skipper's estimate when set, else burn
    rate × the time left to the ETA (cost so far ÷ elapsed × remaining), marked est."""
    if t["status"] in OVER:
        return 0.0, None
    if t.get("cost_est") is not None:
        return max(0.0, float(t["cost_est"]) - float(t["cost"] or 0)), "manager"
    # a burn rate needs some history: seconds in, $0.40 extrapolated to an hour read as $720
    if t.get("cost") and t.get("started") and t.get("eta") and at - float(t["started"]) >= MIN_BURN:
        elapsed = at - float(t["started"])
        remain = max(0.0, float(t["eta"]) - at)
        return float(t["cost"]) / elapsed * remain, "est."
    return None, None


def public(st):
    """The copy that may leave the Mac (K6): guarded tasks lose their text, raw tails never ride."""
    out = json.loads(json.dumps(st))
    salt = str(out.pop("guard_salt", None) or out.get("id") or "")
    out.pop("docs", None)   # paths on this host, a login in them: the hill's counts leave, never the paths
    # A guarded task's id is often its topic ("tax-return"): it leaves as guarded-<hex>, a hash of
    # the id keyed by the plan's private salt. A counter (guarded-1, -2…) would renumber: plan.json
    # keeps its tasks in sorted keys, so a new task can sort before an old one. The salt keeps a
    # guessed topic from being checked against the token. Every reference to the id (a sibling's
    # deps and "waits on" blocker, the timeline's bars, which read this copy) takes the token too
    # (second review, 2026-10-11).
    import hashlib
    tokens = {t["id"]: "guarded-" + hashlib.sha256((salt + "\0" + t["id"]).encode()).hexdigest()[:8]
              for t in out["tasks"] if t.get("guarded")}
    # a charterer's session id and its Mac stay here, as a send's sender does; how many watch, by which
    # road and since when may leave (the board's charterer names are S6's, read from the local state). A
    # leave's why is free text (S4's may quote hail): only one of CHARTER_WHY leaves, any other as `left`
    for k in ("charterers", "charterers_gone"):
        out[k] = [{x: r.get(x) for x in ("road", "since", "renewed", "gone", "why") if x in r} for r in out.get(k) or []]
        for r in out[k]:
            if "why" in r and r["why"] not in CHARTER_WHY:
                r["why"] = "left"
    for t in out["tasks"]:
        t["deps"] = [tokens.get(d, d) for d in t.get("deps") or []]
        t["blockers"] = [_tokened(b, tokens) for b in t.get("blockers") or []]
    for t in out["tasks"]:
        t.pop("tail", None)
        t.pop("after_branches", None)   # S9's map names other tasks' branches, a guarded one's among them: never leaves
        # a send's sender (a session id), its host and the lease holder (`skipper · <scope>`, often a
        # confidential repo's name) stay on this Mac, as an ask's `to` does; `send` and its times leave
        for k in ("sent_by", "sent_from", "picked_up_by", "live_at"):
            t.pop(k, None)
        for a in t.get("asks") or []:
            # a path on this Mac, a session id and a host (S5's re-hail and deaf rule read them): no
            # reader of the copy needs them
            for k in ("doc", "to", "to_host", "repo", "branch", "ask_head", "ask_hash", "live_at"):
                a.pop(k, None)
        if t.get("guarded"):
            t["id"] = tokens[t["id"]]
            t["title"] = "a task in a guarded repo"
            t["progress"] = None
            t["owns"], t["live"] = [], []
            t["branch"] = t["pr"] = t["waiting_for"] = t["check"] = None
            t.pop("digest", None)   # its line names an outcome, a PR and a rule: S3's digest stays on this Mac
            t["blueprint"] = t["step"] = t["block"] = None   # a done_when names a path, a ship its topic, a step its id
            t["repo"] = "guarded"
            # a person's name says nothing of the repo; a session's name is made from its cwd
            # (`<repo>-3`), so only a person's name (people()) stays
            if (t.get("by") or "").lower() not in people():
                t["by"] = t["owner"] = None
            # a blocker quotes an ask's ref or a waiting_for text: counted, never quoted
            t["blockers"] = ["guarded"] * len(t.get("blockers") or [])
            for a in t["asks"]:
                a["summary"] = "an ask in a guarded session"
                a["ref"] = "guarded"
                a["recommended"] = a["reversible"] = None
                a.pop("pick_mode", None)   # S11: the item's shape leaves an unguarded copy only
    return out


# ---------------------------------------------------------------------------- cost

def transcript(session_id):
    """The session's transcript under ~/.claude/projects (one directory for all logins)."""
    root = Path(os.environ.get("PLAN_PROJECTS_DIR") or Path(os.environ.get("HOME") or Path.home()) / ".claude/projects")
    try:
        hits = list(root.glob("*/%s.jsonl" % session_id))
    except OSError:
        return None
    return hits[0] if hits else None


def session_cost(session_id):
    """List dollars spent so far by one session, priced with bin/usage-report's PRICES and cost_of —
    one price table. None when the transcript is not on this Mac, or usage-report is not (plumb's,
    G26: no cost, never a crash)."""
    p = transcript(session_id)
    ur_path = peer("usage-report")
    if not p or not ur_path:
        return None
    try:
        ur = _common().load_source("usage_report", str(ur_path))
    except Exception:
        return None
    seen = {}
    with p.open(errors="replace") as fh:
        for line in fh:
            if '"usage"' not in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("type") != "assistant":
                continue
            msg = d.get("message") or {}
            u = msg.get("usage")
            if not u or msg.get("model") == "<synthetic>":
                continue
            key = d.get("requestId") or d.get("uuid")
            out = u.get("output_tokens") or 0
            if key in seen and seen[key][1]["output_tokens"] >= out:
                continue  # a streamed reply's earlier blocks
            cc = u.get("cache_creation") or {}
            w5 = cc.get("ephemeral_5m_input_tokens")
            w1 = cc.get("ephemeral_1h_input_tokens")
            if w5 is None and w1 is None:
                w5, w1 = u.get("cache_creation_input_tokens") or 0, 0
            seen[key] = (msg.get("model"), {"input": u.get("input_tokens") or 0, "output_tokens": out,
                                            "cr": u.get("cache_read_input_tokens") or 0, "w5": w5 or 0, "w1": w1 or 0})
    return sum(ur.cost_of(m, v["input"], v["output_tokens"], v["cr"], v["w5"], v["w1"]) for m, v in seen.values())


def tail_lines(session_id, n=20, cap=2048):
    """The last n assistant text lines of a session (the reader yolo_launch uses), 2 KB at most."""
    p = transcript(session_id)
    if not p:
        return []
    texts = []
    with p.open(errors="replace") as fh:
        for line in fh:
            if '"assistant"' not in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("type") != "assistant":
                continue
            for c in (d.get("message") or {}).get("content") or []:
                if isinstance(c, dict) and c.get("type") == "text" and c.get("text"):
                    texts += [x for x in c["text"].splitlines() if x.strip()]
    out, size = [], 0
    for x in reversed(texts[-n:]):
        size += len(x) + 1
        if size > cap:
            break
        out.append(x)
    return list(reversed(out))


# ---------------------------------------------------------------------------- people and places

def columns():
    """The board's two people columns: the owner's (`Needs <owner>`), then everyone else's — the
    second person's name when `helm/people` names exactly two, else `Needs others`."""
    p = people()
    rest = p[1:]
    return ("Needs %s" % display(p[0]), "Needs %s" % (display(rest[0]) if len(rest) == 1 else "others"))


def column_for(person):
    """A person's board column: the owner's for the first of people(), the second for anyone else."""
    return columns()[0 if (person or "").lower() == people()[0] else 1]


def ssh_peers():
    """{host: ssh alias} of the hosts this Mac reads over ssh: the config dir's `wharf-runs/ssh`
    lines (`<host>:<alias>`, as orca-host and pickup read them); {} without the key or the core."""
    try:
        lines = _common().config_lines("wharf-runs/ssh") or []
    except Exception:
        return {}
    return dict(l.split(":", 1) for l in lines if ":" in l)


# ---------------------------------------------------------------------------- pull requests (board-cleanup S1)

# One read of a repo's pull requests serves every board reader that asks "is this branch's work
# landed?" — the stall cards, the ask poll, the PR cards and Done today (docs/helm-board-noise-2026-10-25.md):
# every open PR (no cap: one repo had 102 open where the board showed 10) and the newest PR_RECENT of any
# state, which is where a branch the board still sees has its merged or closed PR. Cached per repo for
# PR_TTL, so the ask poll and the board's build share one read. 10 minutes, not the poll's 5: two reads a
# repo (more pages for the big ones: 300 of any state is 3) over ~36 repos on both Macs is ~1,000 GraphQL
# points an hour of the 5,000 GitHub allows, which the checkpoint hook and bin/pr share. A card is at most
# 10 minutes late to drop off.
PR_TTL = 600
PR_RECENT = 300
PR_STALE = 86400   # a cache this old is no answer when GitHub cannot be read
PR_FIELDS = "number,state,baseRefName,headRefName,headRefOid,title,url,isDraft,updatedAt,mergedAt,closedAt"


def pr_cache_dir():
    return cache_root() / "prs"


def pr_cache_path(top):
    """One repo's PR cache, keyed on the checkout's path; a guarded repo's, PR titles and all, behind its fence in its
    own .git (fenced_dir), as its poll mirror is."""
    import hashlib
    top = Path(top)
    home = fenced_dir(top)
    if home is not None:
        return home / "helm-prs.json"
    return pr_cache_dir() / ("%s-%s.json" % (top.name, hashlib.sha1(str(top).encode()).hexdigest()[:8]))


def origin_slug(top):
    """`owner/name` of the GitHub repo TOP's origin names, as its config spells it; None for another host or an alias."""
    import subprocess
    try:
        url = subprocess.run(["git", "-C", str(top), "config", "--get", "remote.origin.url"], capture_output=True, text=True, timeout=15).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r"(?:^|[/@.])github\.com[:/]+([\w.-]+/[\w.-]+?)(?:\.git)?/?\s*$", url)
    return m.group(1) if m else None


def _gh_prs(top, state, limit):
    import subprocess
    # the origin by name: in a fork's clone gh reads the parent's pull requests, and the fork's own landings never showed
    slug = origin_slug(top)
    r = subprocess.run([os.environ.get("HELM_GH") or "gh", "pr", "list", *(["--repo", slug] if slug else []), "--state", state, "--limit", str(limit),
                        "--json", PR_FIELDS], cwd=str(top), capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError((r.stderr.strip().splitlines() or ["exit %d" % r.returncode])[-1][:160])
    rows = json.loads(r.stdout or "[]")
    if not isinstance(rows, list):
        raise ValueError("gh pr list: no list")
    return [p for p in rows if isinstance(p, dict) and p.get("number")]


def repo_prs(top, cached_only=False):
    """A repo's pull requests, newest first: every open one and the newest PR_RECENT of any state; None
    when they cannot be told (PLAN_NO_GH, an origin that is not GitHub's, gh failing with no cache younger
    than PR_STALE). HELM_GH names the gh to run (the suites' stand-in), for any origin. CACHED_ONLY reads the
    cache alone, as gh's failure would (younger than PR_STALE, else None): a caller that may not wait on GitHub
    (the tick's run-end digest, inside the poll's kill time) and leaves the cache to the board's prefetch."""
    top = Path(top)
    if os.environ.get("PLAN_NO_GH"):
        return None
    import subprocess
    cache = pr_cache_path(top)
    try:
        ttl = float(os.environ.get("HELM_PR_TTL") or PR_TTL)
    except ValueError:
        ttl = PR_TTL
    try:
        d = json.loads(cache.read_text())
        age = time.time() - float(d["t"])
        if age < ttl:
            return d["prs"]
    except (OSError, ValueError, KeyError, TypeError):
        d, age = None, None
    if cached_only:
        return d["prs"] if d and age is not None and age < PR_STALE else None
    if not os.environ.get("HELM_GH"):
        try:
            url = subprocess.run(["git", "-C", str(top), "config", "--get", "remote.origin.url"],
                                 capture_output=True, text=True, timeout=15).stdout
        except (OSError, subprocess.TimeoutExpired):
            url = ""
        if "github.com" not in url:
            return None
    try:
        rows = {p["number"]: p for p in _gh_prs(top, "all", PR_RECENT)}
        rows.update({p["number"]: p for p in _gh_prs(top, "open", 1000)})
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
        return d["prs"] if d and age is not None and age < PR_STALE else None
    prs = sorted(rows.values(), key=lambda p: -int(p["number"]))
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_name(cache.name + ".%d.tmp" % os.getpid())
        tmp.write_text(json.dumps({"t": time.time(), "prs": prs}))
        tmp.replace(cache)
    except OSError:
        pass
    return prs


def prefetch_prs(tops, workers=8):
    """repo_prs() over many repos at once: one gh call each, in parallel, so a board over 30-odd repos
    costs the slowest repo's read, not their sum. {str(top): prs or None}. A guarded repo is never read:
    nothing of it leaves (K6), its PR titles included, as pr_cards skipped it before gh (S1 review)."""
    from concurrent.futures import ThreadPoolExecutor
    tops = [t for t in dict.fromkeys(str(t) for t in tops) if not guarded(Path(t).name)]
    with ThreadPoolExecutor(max_workers=max(1, min(workers, len(tops) or 1))) as ex:
        return dict(zip(tops, ex.map(lambda t: repo_prs(t), tops)))


def _iso_ts(s):
    try:
        return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def pr_state(prs, branch, tip=None, tip_time=None):
    """(state, pr) of `branch`'s newest pull request in `prs` (one repo's: branch names repeat across
    repos, so the caller picks the repo first): "open", "merged" or "closed", or (None, None) with no PR.
    A merged or closed PR does not end a branch that moved on after it — a tip that is not the PR's head,
    committed after the PR ended (the trap of a PR matched by branch name alone, AGENTS.md): that reads
    (None, pr)."""
    for p in prs or ():
        if p.get("headRefName") != branch:
            continue
        s = str(p.get("state") or "").lower()
        if s in ("merged", "closed") and tip and p.get("headRefOid") and tip != p["headRefOid"] and tip_time:
            ended = _iso_ts(p.get("mergedAt") or p.get("closedAt"))
            if ended is not None and float(tip_time) > ended:
                return None, p
        return (s if s in ("open", "merged", "closed") else None), p
    return None, None


def ask_cache_dir():
    return Path(os.environ.get("ASK_CACHE_DIR") or Path(os.environ.get("HOME") or Path.home()) / "Library/Caches/ask")


FENCED_MIRROR = "helm-ask-mirror.git"


def fenced_dir(repo):
    """Where a guarded repo's poll copies live: the checkout's own .git folder, inside the scope's fence
    (secrets_guard walls the scope's paths, the checkout among them), never the shared caches a session outside the
    scope can read. None for a repo that is not guarded, or whose .git is no folder (a worktree's file)."""
    repo = Path(repo)
    if not guarded(str(repo)):
        return None
    g = repo / ".git"
    return g if g.is_dir() else None


def ask_mirror(repo):
    """The poll's bare mirror, keyed on the checkout's path: two checkouts can have the same folder name. A guarded
    repo's lives in its own .git (fenced_dir), so a copy of a confidential repo never sits in the shared cache."""
    import hashlib
    repo = Path(repo)
    home = fenced_dir(repo)
    if home is not None:
        return home / FENCED_MIRROR
    return ask_cache_dir() / "mirrors" / ("%s-%s.git" % (repo.name, hashlib.sha1(str(repo).encode()).hexdigest()[:8]))


# A guarded repo's open asks (the poll's whole rows, its doc's words with them) live in its own .git; the shared
# asks.json holds only the keys its readers match by (keel's lookout and team asks, stalls' "asked already", the
# statusline's count, the poll's own first-seen time), marked `fenced` (the confidential-cards review, round 2)
FENCED_ASKS = "helm-asks.json"
FENCED_ROW_KEEP = ("repo", "src", "branch", "rel", "item", "key", "t", "sha", "asked", "skipper", "carried", "hash",
                   "line", "stop_doc")


def fence_row(row):
    """ROW as the shared asks.json keeps it when its repo is guarded: FENCED_ROW_KEEP's keys and `fenced`, no words."""
    out = {k: row[k] for k in FENCED_ROW_KEEP if k in row}
    out["fenced"] = True
    return out


def fenced_rows(src):
    """{key: whole row} the poll last wrote into guarded checkout SRC's .git (FENCED_ASKS); {} when it is not guarded
    now or holds none that reads."""
    home = fenced_dir(src) if src else None
    if home is None:
        return {}
    try:
        rows = json.loads((home / FENCED_ASKS).read_text(encoding="utf-8")).get("asks") or []
    except (OSError, ValueError, AttributeError):
        return {}
    return {r["key"]: r for r in rows if isinstance(r, dict) and isinstance(r.get("key"), str)}


def mirror_partial(mirror):
    """True for an ask-poll mirror made with --filter=blob:none (before ask-mirror-repack): a local clone ignores the
    filter but registers origin as a promisor, so every fetch from GitHub after it came without blobs, and each
    `git show` or keel's history walk of a doc fetched its blob on its own, each fetch then firing auto-maintenance
    (~95 lazy fetches at once on one host). A read with GIT_NO_LAZY_FETCH=1 finds such a blob missing."""
    r = subprocess.run(["git", "-C", str(mirror), "--git-dir", ".", "config", "--local", "--get-regexp",
                        r"^(remote\..*\.(promisor|partialclonefilter)|extensions\.partialclone)$"],
                       capture_output=True, text=True)
    if r.stdout.strip():
        return True
    try:
        return any((Path(mirror) / "objects" / "pack").glob("*.promisor"))
    except OSError:
        return False


def repo_tops():
    """{repo name: [checkout]} of the repos this Mac has cloned (the core's cloned_repos, the projects folder
    with no core). A name can name two checkouts (a private repo and its public twin share a folder
    name): every reader asks each of them."""
    try:
        tops = [Path(p) for p in _common().cloned_repos()]
    except Exception:
        root = Path(os.environ.get("HOME") or Path.home()) / "projects"
        tops = [p for p in root.iterdir() if (p / ".git").exists()] if root.is_dir() else []
    out = {}
    for t in tops:
        out.setdefault(t.name, []).append(t)
    return out


def branch_ended(states, repo, branch, tip=None, tip_time=None):
    """"merged" or "closed" when `(repo, branch)`'s newest PR ended it, else None. `states` is
    {str(top): prs} (prefetch_prs) and a repo name's checkouts are looked up in repo_tops(): an open PR
    in any of them keeps the branch live."""
    if not (repo and branch):
        return None
    ended = None
    for top in repo_tops().get(repo, []):
        s, _ = pr_state(states.get(str(top)), branch, tip, tip_time)
        if s == "open":
            return None
        ended = ended or (s if s in ("merged", "closed") else None)
    return ended


_LANDED_CACHE_WRITE = False
GH_LANDED_CAP = 20


@contextlib.contextmanager
def landed_cache_writable(enabled: bool) -> object:
    global _LANDED_CACHE_WRITE
    prev = _LANDED_CACHE_WRITE
    _LANDED_CACHE_WRITE = bool(enabled)
    try:
        yield
    finally:
        _LANDED_CACHE_WRITE = prev


def _git_out(top: Path, *args: str) -> Optional[str]:
    try:
        r = subprocess.run(["git", "-C", str(top)] + list(args),
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _git_rc(top: Path, *args: str) -> int:
    try:
        return subprocess.run(["git", "-C", str(top)] + list(args),
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15).returncode
    except (OSError, subprocess.TimeoutExpired):
        return -1


def _top_refs(top: Path, top_cache: Optional[dict] = None) -> Optional[dict]:
    key = ("refs", str(top))
    if top_cache is not None and key in top_cache:
        return top_cache[key]
    out = _git_out(top, "for-each-ref", "--format=%(refname) %(objectname) %(committerdate:unix)",
                   "refs/heads/", "refs/remotes/origin/", "refs/archive/")
    if out is None:
        return None
    rmap: dict = {}
    for ln in out.splitlines():
        parts = ln.split()
        if len(parts) == 3:
            rmap[parts[0]] = (parts[1], int(parts[2]) if parts[2].lstrip("-").isdigit() else None)
    if top_cache is not None:
        top_cache[key] = rmap
    return rmap


def _ref_tips(top: Path, branch: str, peer_tip: object = None, top_cache: Optional[dict] = None) -> list:
    seen: dict = {}
    refs = ("refs/heads/" + branch, "refs/remotes/origin/" + branch,
            "refs/archive/" + branch, "refs/archive/origin/" + branch)
    rmap = _top_refs(top, top_cache)
    if rmap is not None:
        for ref in refs:
            if ref in rmap:
                sha, ct = rmap[ref]
                seen[sha] = ct
    if isinstance(peer_tip, (list, tuple)) and len(peer_tip) == 2 and peer_tip[0]:
        try:
            seen.setdefault(str(peer_tip[0]), int(peer_tip[1]))
        except (TypeError, ValueError):
            seen.setdefault(str(peer_tip[0]), None)
    return list(seen.items())


def _pr_holds_tips(top: Path, head: str, merged_at: object, tips: list) -> bool:
    """True when TIPS is non-empty and every known tip in TIPS is held by a merged PR at HEAD (merged at MERGED_AT),
    without fetching: either an ancestor of HEAD, or not a descendant of HEAD and committed before MERGED_AT."""
    if not head or not tips:
        return False
    has_head = bool(_git_out(top, "cat-file", "-t", head))
    shallow = (_git_out(top, "rev-parse", "--is-shallow-repository") == "true") if not has_head else False
    merged_ts = _iso_ts(merged_at) if merged_at else None
    for sha, ct in tips:
        if sha == head:
            continue
        has_sha = bool(_git_out(top, "cat-file", "-t", sha))
        if has_head and has_sha:
            if _git_rc(top, "merge-base", "--is-ancestor", sha, head) == 0:
                continue
            desc = _git_rc(top, "merge-base", "--is-ancestor", head, sha)
            if desc == 1 and merged_ts is not None and ct is not None and ct < merged_ts:
                continue
            return False
        elif not has_head and has_sha and not shallow:
            # In a non-shallow object store, sha present while head is absent means head cannot be an ancestor of sha.
            if merged_ts is not None and ct is not None and ct < merged_ts:
                continue
            return False
        else:
            return False
    return True


def _prs_merged(top: Path, prs: list, main: str, tips: list) -> tuple:
    if any(str(p.get("state") or "").lower() == "open" for p in prs):
        return "open", "", None
    ordered = sorted(prs, key=lambda p: str(p.get("merged_at") or p.get("mergedAt") or ""), reverse=True)
    for p in ordered:
        head = str((p.get("head") or {}).get("sha") or p.get("headRefOid") or "")
        merged_at = p.get("merged_at") or p.get("mergedAt")
        base = str((p.get("base") or {}).get("ref") or p.get("baseRefName") or "")
        state = str(p.get("state") or "").lower()
        if (bool(merged_at) or state == "merged") and base == main and head:
            if _pr_holds_tips(top, head, merged_at, tips):
                return ("its PR #%s merged into %s at %s" % (p.get("number"), main, head[:7]),
                        head, merged_at)
    return "", "", None


def _landed_mod(lm: object = None) -> object:
    if lm is not None:
        return lm or None
    lib = peer("landed.py")
    if not lib:
        return None
    try:
        m = _common().load_source("wharf_landed", str(lib))
        m.reset()
        return m
    except (ImportError, OSError, SyntaxError, ValueError, AttributeError):
        return None


def _gh_allowed(gh_state: Optional[dict], has_stub: bool, top: object = None) -> bool:
    """GitHub may be asked: under the pass's call cap, its deadline, and not for a checkout whose ask failed this
    pass (`down` is per checkout: one repo's 404 or 403 never turns GitHub off for the others)."""
    if has_stub:
        return True
    if gh_state is not None and (str(top) in (gh_state.get("down_tops") or ())
                                 or int(gh_state.get("calls") or 0) >= GH_LANDED_CAP):
        return False
    try:
        dl = float(os.environ.get("STALLS_DEADLINE") or 0)
    except ValueError:
        dl = 0.0
    return not (dl and dl - time.time() < 60)


def _git_exists(p: Path) -> bool:
    try:
        return (p / ".git").exists()
    except OSError:
        return False


def _git_is_dir(p: Path) -> bool:
    try:
        return p.is_dir()
    except OSError:
        return False


def _top_main(top: Path, lm: object, top_cache: Optional[dict] = None) -> str:
    key = ("main", str(top), bool(lm))   # a name read without landed.py never stands for one read with it
    if top_cache is not None and key in top_cache:
        return top_cache[key]
    if _git_is_dir(top / ".git") and not (top / ".claude" / "workflow.json").is_file():
        res = "main"
    else:
        res = lm.main_name(str(top)) if lm else "main"
    if top_cache is not None:
        top_cache[key] = res
    return res


def _top_proofs(top: Path, lm: object, top_cache: Optional[dict] = None) -> dict:
    key = ("proofs", str(top))
    if top_cache is not None and key in top_cache:
        return top_cache[key]
    gdir = top / ".git"
    if _git_is_dir(gdir) and not (gdir / "claude" / "after-landed.json").is_file():
        res: dict = {}
    else:
        res = lm.proofs(str(top)) or {}
    if top_cache is not None:
        top_cache[key] = res
    return res


def _merge_tips(base_tips: list, extra: list) -> list:
    seen: dict = {}
    for sha, ct in list(base_tips) + list(extra):
        if not sha:
            continue
        s = str(sha)
        if s not in seen or (seen[s] is None and ct is not None):
            seen[s] = ct
    return list(seen.items())


def _launched_sha(top: Path, branch: str, lm: object, tips: list = (), merged_at: object = None) -> str:
    """The launched record's sha for BRANCH that holds every one of TIPS, read in launched_lines' own order
    (the launched file, then the legacy landed file), as landed.py's road 2 proves it: never a reversed walk,
    which put the legacy file's last line ahead of a newer launched entry."""
    bm = lm.branches_mod() if hasattr(lm, "branches_mod") else None
    if not bm:
        return ""
    for line in bm.launched_lines(str(top)):
        name, sha, _ = bm.parse_launched(line)
        if name == branch and sha and _git_out(top, "cat-file", "-t", str(sha)) \
                and _pr_holds_tips(top, str(sha), merged_at, tips):
            return str(sha)
    return ""


def _road1_holds_tips(top: Path, branch: str, p_head: str, tips: list, lm: object) -> bool:
    if not p_head or not tips or not _git_out(top, "cat-file", "-t", p_head):
        return False
    orig_keep = lm.keep_proof
    lm.keep_proof = lambda *a, **k: None
    try:
        for sha, _ in tips:
            if sha == p_head:
                continue
            if not _git_out(top, "cat-file", "-t", sha):
                return False
            if _git_rc(top, "merge-base", "--is-ancestor", sha, p_head) == 0:
                continue
            if lm.judge(str(top), branch, [sha], "", fetch=False, github=False, required_tip=sha)[0] != "landed":
                return False
    finally:
        lm.keep_proof = orig_keep
    return True


def _repo_prs_cached(top: Path) -> tuple:
    if os.environ.get("PLAN_NO_GH"):
        return None, False
    cache = pr_cache_path(top)
    try:
        ttl = float(os.environ.get("HELM_PR_TTL") or PR_TTL)
    except ValueError:
        ttl = PR_TTL
    try:
        d = json.loads(cache.read_text())
        age = time.time() - float(d["t"])
    except (OSError, ValueError, KeyError, TypeError):
        return None, False
    if age < PR_STALE:
        return d.get("prs"), age < ttl
    return None, False


def _judge_top_landed(top: Path, branch: str, tips: list, is_guarded: bool, no_gh: bool, lm: object,
                      gh_state: Optional[dict] = None, top_cache: Optional[dict] = None,
                      local_only: bool = False) -> str:
    if not tips:
        return ""
    pf = _top_proofs(top, lm, top_cache).get(branch) or {}
    if pf.get("landed") and pf.get("head") and _pr_holds_tips(top, str(pf["head"]), pf.get("merged_at"), tips):
        return str(pf["landed"])
    has_stub = not local_only and not is_guarded and bool(os.environ.get("LANDED_PRS"))
    can_gh = not local_only and (has_stub or not no_gh) and _gh_allowed(gh_state, has_stub, top)
    gh_arg: object = True if has_stub else ("cached" if can_gh else False)
    main = _top_main(top, lm, top_cache)
    rmap = _top_refs(top, top_cache)
    if rmap is not None and ("refs/remotes/origin/" + main) not in rmap and not gh_arg:
        return ""
    kept: dict = {}
    seen_prs: list = []
    asked_prs = False
    gh_called = False
    orig_keep, orig_prs = lm.keep_proof, lm._prs
    orig_scan_write = getattr(lm, "SCAN_CACHE_WRITE", True)

    def write_proof(r: object, b: object, **kw: object) -> None:
        orig_keep(r, b, **kw)
        if top_cache is not None:
            top_cache.pop(("proofs", str(top)), None)

    def tap_keep(r: object, b: object, **kw: object) -> None:
        if "landed" in kw or "head" in kw:
            kept.update(kw)
        elif _LANDED_CACHE_WRITE and kw:
            write_proof(r, b, **kw)

    def tap_prs(r: object, b: object, recheck: Optional[float] = None) -> object:
        nonlocal asked_prs, gh_called
        asked_prs = True
        try:
            res = orig_prs(r, b) if recheck is None else orig_prs(r, b, recheck)
        except lm.Unknown:
            if not has_stub:
                gh_called = True
                if gh_state is not None:
                    gh_state["calls"] = int(gh_state.get("calls") or 0) + 1
                    gh_state.setdefault("down_tops", set()).add(str(top))
            raise
        if isinstance(res, list):
            if not has_stub:
                gh_called = True
                if gh_state is not None:
                    gh_state["calls"] = int(gh_state.get("calls") or 0) + 1
            seen_prs.append(res)
        return res

    sights = [sha for sha, _ in tips if sha]
    lm.keep_proof, lm._prs = tap_keep, tap_prs
    lm.SCAN_CACHE_WRITE = _LANDED_CACHE_WRITE
    try:
        v, why, _ = lm.judge(str(top), branch, sights, "", fetch=False, github=gh_arg)
        holds = False
        p_head = ""
        if v == "landed":
            is_pr_merge = str(why or "").startswith("bin/pr merge recorded it:")
            p_head = str(kept.get("head") or "")
            p_at = kept.get("merged_at")
            if not p_head and pf.get("landed") == why and pf.get("head"):
                p_head, p_at = str(pf["head"]), pf.get("merged_at")
            if is_pr_merge:
                p_head = _launched_sha(top, branch, lm, tips, p_at) or p_head
            holds = bool(p_head) and (_pr_holds_tips(top, p_head, p_at, tips)
                                      or (p_at is None and not is_pr_merge
                                          and _road1_holds_tips(top, branch, p_head, tips, lm)))
        if (v != "landed" or not holds) and not asked_prs and gh_arg and _gh_allowed(gh_state, has_stub, top):
            recheck = getattr(lm, "GH_RECHECK", 3000)
            if gh_arg is True or time.time() - int(pf.get("gh_checked") or 0) >= recheck:
                try:
                    tap_prs(str(top), branch)
                except lm.Unknown:
                    v = "unknown"
                finally:
                    if gh_called and gh_arg == "cached" and _LANDED_CACHE_WRITE:
                        write_proof(str(top), branch, gh_checked=int(time.time()))
    finally:
        lm.keep_proof, lm._prs = orig_keep, orig_prs
        lm.SCAN_CACHE_WRITE = orig_scan_write
    if v == "landed" and holds:
        if _LANDED_CACHE_WRITE and kept.get("landed"):
            write_proof(str(top), branch, **dict(kept, head=p_head))
        return str(why or "landed")
    if seen_prs:
        hit, m_head, m_at = _prs_merged(top, seen_prs[0], main, tips)
        if hit and hit != "open" and _LANDED_CACHE_WRITE:
            write_proof(str(top), branch, landed=hit, head=m_head, merged_at=m_at, gh_checked=int(time.time()))
        return hit
    return ""


def _top_landed(top: Path, repo: str, branch: str, tips: list, lm: object,
                gh_state: Optional[dict] = None, top_cache: Optional[dict] = None,
                repo_path: object = None) -> str:
    is_guarded = guarded(repo) or guarded(str(repo_path or "")) or guarded(str(top)) or guard_unread_safe()
    no_gh = is_guarded or bool(os.environ.get("PLAN_NO_GH") or os.environ.get("CLAUDE_HOOK_NO_GITHUB")
                               or os.environ.get("LANDED_NO_GH"))
    if not is_guarded and not os.environ.get("PLAN_NO_GH"):
        pkey = ("prs_meta", str(top))
        if top_cache is not None and pkey in top_cache:
            prs, prs_fresh = top_cache[pkey]
        else:
            prs, prs_fresh = _repo_prs_cached(top)
            if top_cache is not None:
                top_cache[pkey] = (prs, prs_fresh)
        if prs is not None:
            b_prs = [p for p in prs if isinstance(p, dict) and p.get("headRefName") == branch]
            hit, _, _ = _prs_merged(top, b_prs, _top_main(top, lm, top_cache), tips)
            if hit == "open":
                if prs_fresh:
                    if lm:
                        open_extra = []
                        for p in b_prs:
                            if str(p.get("state") or "").lower() == "open":
                                oid = str((p.get("head") or {}).get("sha") or p.get("headRefOid") or "")
                                uts = _iso_ts(p.get("updatedAt") or p.get("updated_at")
                                              or p.get("createdAt") or p.get("created_at"))
                                if oid:
                                    open_extra.append((oid, int(uts) if uts is not None else None))
                        local_hit = _judge_top_landed(top, branch, _merge_tips(tips, open_extra), is_guarded, True, lm,
                                                      gh_state, top_cache, local_only=True)
                        if local_hit:
                            return local_hit
                    return "open"
            elif hit:
                return hit
    return _judge_top_landed(top, branch, tips, is_guarded, no_gh, lm, gh_state, top_cache) if lm else ""


S3_MAX_AGE_H = 48.0   # an S3 record older than this (STALLS_S3_MAX_AGE_H, helm/s3-max-age-h) is skipped, logged


def s3_max_age_h() -> float:
    """Hours past an S3 run's end beyond which it is skipped: STALLS_S3_MAX_AGE_H, else helm/s3-max-age-h, else 48 h."""
    raw = os.environ.get("STALLS_S3_MAX_AGE_H")
    if not raw:
        try:
            raw = _common().config_line("helm/s3-max-age-h")
        except (ImportError, OSError, ValueError, TypeError):
            raw = ""
    try:
        val = float(str(raw or "").strip())
        return val if val > 0 else S3_MAX_AGE_H
    except ValueError:
        return S3_MAX_AGE_H


def stall_skip_item(cls: object, run_host: str, st: dict, name: str, repo: str, is_guarded: bool,
                    why: str, detail: str, landed: bool = False, since: object = None) -> dict:
    item = {"class": cls, "host": run_host, "repo": repo, "topic": st.get("topic"), "branch": st.get("branch"),
            "session": st.get("session"), "run": name,
            "key": [run_host, repo, st.get("topic"), st.get("brief_blob")], "key_kind": "step",
            "guarded": is_guarded, "landed": bool(landed), "why": why, "detail": detail}
    if since is not None:
        item["since"] = since
    return item


def stall_skip_note(x: dict) -> str:
    if x.get("guarded"):
        return "skipped: guarded repo on %s — %s; not a stall" % (x.get("host"), x.get("why"))
    return "skipped: %s on %s — %s (%s); not a stall" % (
        x.get("topic") or x.get("branch"), x.get("host"), x.get("branch"), x.get("detail") or x.get("why"))


def _projects_root() -> Path:
    try:
        return Path(_common().PROJECTS)
    except (ImportError, OSError, ValueError, TypeError, AttributeError):
        return Path(os.environ.get("HOME") or Path.home()) / "projects"


def _checkout_path(raw: object) -> Optional[Path]:
    s = str(raw or "").strip()
    if not s.startswith(("/", "~")):
        return None
    p = Path(os.path.expanduser(s))
    if ".claude" in p.parts:
        i = p.parts.index(".claude")
        if p.parts[i + 1:i + 2] == ("worktrees",):
            p = Path(*p.parts[:i])
    return p


def _projects_key_parts(p: Path, base: Path) -> Optional[tuple]:
    pairs = [(p, base)]
    try:
        pairs.append((p.resolve(), base.resolve()))
    except (OSError, RuntimeError):   # RuntimeError: a symlink loop (landed.after_canon's pair)
        pairs = pairs[:1]
    for cand_p, cand_b in pairs:
        try:
            rel = cand_p.relative_to(cand_b).parts
        except ValueError:
            rel = ()
        if rel:
            return rel
    for i in range(1, len(p.parts) - 1):
        if p.parts[i] == base.name:
            return p.parts[i + 1:]
    return None


def _dedup_git_tops(paths: list) -> list:
    seen, out = set(), []
    for p in paths:
        if str(p) not in seen and _git_exists(p):
            seen.add(str(p))
            out.append(p)
    return out


def _resolve_run_tops(repo_path: object, repo: str, run_host: str, extra_tops: tuple,
                      top_cache: Optional[dict]) -> list:
    me = str(host() or "").lower()
    same_host = bool(me) and str(run_host or "").lower() == me
    p = _checkout_path(repo_path)
    base = _projects_root()
    extra = [Path(str(x)) for x in extra_tops]
    if p is not None:
        if same_host and _git_exists(p):
            return [p]
        key_parts = _projects_key_parts(p, base)
        if key_parts:
            tail = (base.name,) + key_parts
            matched = [base.joinpath(*key_parts)] + [x for x in extra if x.parts[-len(tail):] == tail]
            return _dedup_git_tops(matched)
        matched_extra = _dedup_git_tops([x for x in extra if x.name == repo])
        if matched_extra:
            return matched_extra
    else:
        matched_extra = _dedup_git_tops([x for x in extra if x.name == repo])
        if matched_extra:
            return matched_extra
    if top_cache is not None:
        if "repo_tops" not in top_cache:
            top_cache["repo_tops"] = repo_tops()
        tops_by_repo = top_cache["repo_tops"]
    else:
        tops_by_repo = repo_tops()
    cands = _dedup_git_tops(list(tops_by_repo.get(repo, [])))
    return cands if len(cands) == 1 else []


def stall_branch_landed(memo: dict, state: list, load: object, *args: object, **kw: object) -> str:
    """run_branch_landed for stalls.judge_runs, memoised per (repo path, repo, branch, peer tip) for the pass, with
    landed.py loaded once into STATE. A fault reads as unlanded (main's retry), never a failed pass (dep_landed's
    rule); within 120 s of STALLS_DEADLINE a pass reads only the kept proofs (the cheap road): the local proofs
    have no bound of their own, and a judge past its kill time acts on nothing."""
    key = (args[0], args[1], args[2], tuple(kw.get("peer_tip") or ()), bool(kw.get("cheap")))
    if key in memo:
        return memo[key]
    try:
        dl = float(os.environ.get("STALLS_DEADLINE") or 0)
    except ValueError:
        dl = 0.0
    # near the deadline, or the board's pass at the poll's end (HELM_BOARD_POLL), right after the tick that proves and
    # keeps: only the kept proofs. The board writes none, so one it made would be made again every poll
    if (os.environ.get("HELM_BOARD_POLL") or dl and dl - time.time() < 120) and not kw.get("cheap"):
        return stall_branch_landed(memo, state, load, *args, **dict(kw, cheap=True))
    try:
        if not state:
            m = load("landed.py")
            if m:
                m.reset()
            state.append(m or False)
        memo[key] = run_branch_landed(*args, lm=state[0], **kw)
    except Exception:  # cq: broad-except a landed fault reads unlanded, main's retry
        memo[key] = ""
    return memo[key]


def run_branch_landed(repo_path: object, repo: str, branch: object, run_host: str,
                      peer_tip: object = None, extra_tops: tuple = (), lm: object = None,
                      gh_state: Optional[dict] = None, top_cache: Optional[dict] = None, cheap: bool = False) -> str:
    """Why `(repo, branch)` has already landed (landed.py's proof or a merged PR), or "" while it has not.
    Never fetches; writes landed.py's proof file only inside landed_cache_writable(True). An open PR unproved
    locally in a resolved checkout keeps the branch live (""). CHEAP reads only what is kept already (landed.py's
    proof file and helm's PR cache), never landed.py's git roads or GitHub: an aged S3's escalation still closes."""
    br = str(branch or "")
    if not (repo and br) or br in ("main", "master", "HEAD"):
        return ""
    tops = _resolve_run_tops(repo_path, repo, run_host, extra_tops, top_cache)
    if not tops:
        return ""
    tips: list = []
    for t in tops:
        tips = _merge_tips(tips, _ref_tips(t, br, None, top_cache))
    if isinstance(peer_tip, (list, tuple)) and len(peer_tip) == 2 and peer_tip[0]:
        try:
            pct: Optional[int] = int(peer_tip[1])
        except (TypeError, ValueError):
            pct = None
        tips = _merge_tips(tips, [(str(peer_tip[0]), pct)])
    if not tips:
        return ""
    mod = _landed_mod(lm)
    proved = ""
    for top in tops:
        if cheap:
            pf = (_top_proofs(top, mod, top_cache).get(br) or {}) if mod else {}
            held = pf.get("landed") and pf.get("head") and _pr_holds_tips(top, str(pf["head"]), pf.get("merged_at"), tips)
            verdict = str(pf["landed"]) if held else _top_landed(top, repo, br, tips, False, gh_state, top_cache,
                                                                  repo_path=repo_path)
        else:
            verdict = _top_landed(top, repo, br, tips, mod, gh_state, top_cache, repo_path=repo_path)
        if verdict == "open":
            return ""
        proved = proved or verdict
    return proved


ASK_SKIP_NAMES = ("TEMPLATE.md",)


def not_an_ask(rel):
    """A doc whose D-items ask nobody: a template, a test's fixture, a docs `demo/` sample, and the backlog Course doc (its own memo card asks; S3)."""
    p = Path(str(rel or ""))
    return (p.name in ASK_SKIP_NAMES or "tests" in p.parts or p.parts[:2] == ("docs", "backlog")
            or "docs" in p.parts and "demo" in p.parts[p.parts.index("docs") + 1:-1])


def newest_per_item(rows):
    """One ask row per (repo, rel, item): the newest branch's (its `t`, the branch's last commit; the
    later row on a tie). The same doc item on two branches is one ask for the owner (7 of 58 on 2026-10-25)."""
    best = {}
    for r in rows:
        k = (r.get("repo"), r.get("rel"), r.get("item"))
        if k not in best or float(r.get("t") or 0) >= float(best[k].get("t") or 0):
            best[k] = r
    keep = {id(r) for r in best.values()}
    return [r for r in rows if id(r) in keep]


# ---------------------------------------------------------------------------- a decision's own section
# helm-board-ux S2 (docs/helm-board-ux-2026-10-26.md): the board expands a question in place, first to
# its own section as keel parses it — the heading it sits under, the prose above it (the hard trade-off),
# its options table, the item itself — so ask poll carries that much per open item, with the doc's
# Summary, the S-steps that wait on it and a content hash. Read with keel's own parse, headings and table
# rule (the board keeps no second parser): `m` is keel's module. The caps bound what a card carries, never
# what the hash reads. Measured 2026-11-02 on the laptop's real night: asks.json 19.8 KB → 113 KB for 40
# rows, the board's state.json 76.5 KB from main's code → about 171 KB on the same inputs (the S2 line's
# reference, 2026-10-26: 65,044 bytes); the item's own text is most of it.
SECTION_ABOVE_CAP = 1600    # characters of prose kept above an item (its last paragraphs)
SECTION_ITEM_CAP = 4000     # characters of the item's own markdown
SUMMARY_CAP = 900           # characters of the doc's Summary
TABLE_ROWS_CAP = 12
TABLE_CELL_CAP = 400
_SUMMARY_RE = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+)?[*_]*summary\b", re.I)
_TABLE_SEP_CELL = re.compile(r"^\s*:?-+:?\s*$")


def _cells(line):
    """A table row's cells as keel's Course page splits them (its `|` rule)."""
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _cap_tail(text, cap):
    """The last `cap` characters of `text`, cut at a paragraph or line start when one is near."""
    if len(text) <= cap:
        return text
    tail = text[-cap:]
    for sep in ("\n\n", "\n"):
        k = tail.find(sep)
        if 0 <= k < cap // 2:
            return "…" + tail[k + len(sep):]
    return "…" + tail


def item_hash(crumb, above, table_lines, item):
    """The item's content hash over its whole section, before any cap: the heading, the prose above, every
    table row, the item up to its answer box — whitespace folded, sha256's first 16 hex. An edit to any of it
    reads "changed — look again"; the owner's answer, and a reply under the item before it, never move it
    (the drainer, S4, compares it as keel's answer_at compares a Save's commit with git's answer)."""
    import hashlib
    parts = [crumb or "", above or "", "\n".join(table_lines or ()), item or ""]
    norm = "\n".join(" ".join(p.split()) for p in parts)
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def doc_item_open(m, top, rel, text, it, ref="HEAD", _cache=None, strict=False):
    """True when `it` has no Answer or closing reply (keel's answered), or when its Answer picks no listed
    option and keel's hold still stands:
    intake reopened it (`> **Reopened.** no listed option picked`), or the no-pick Answer reached git with no
    reopen written (an owner's web edit fast-forwarded in), and no later owner Answer or `Design-pass:` has
    released it (rabbit-holes S5). With git readable, `nopick_holds` at REF decides, as `keel held` does. STRICT
    (relay and answer) asks git for every answered item, a box a builder edited to a letter included, as keel's
    `pick_status` does; the poll keeps the cheap text pre-filter for filled boxes (round 2's review), but
    reply-only closures still ask git whether an earlier no-pick holds."""
    lines = text.split("\n") if isinstance(text, str) else text
    empty = not (it.get("answer") or "").strip()
    if empty and not m.answered(it, lines):
        return True
    nopick_marked = getattr(m, "nopick_marked", None)
    reopened_fn = getattr(m, "reopened", None)
    if not (nopick_marked and reopened_fn):
        return False
    pick_fn = getattr(m, "item_pick", None)
    text_reopen = nopick_marked(it, lines) and reopened_fn(it, lines)
    text_none = bool(pick_fn and pick_fn(it) == "none")
    holds_fn = getattr(m, "nopick_holds", None)
    strict = bool(strict and top and rel and holds_fn)
    # A reply can close an emptied box only after git releases any earlier no-pick hold.
    if not (empty or text_reopen or text_none or strict):
        return False
    if top and rel and holds_fn:
        key = (str(top), ref, rel)
        if _cache is not None and key in _cache:
            entry = _cache[key]
        else:
            r = subprocess.run(["git", "-C", str(top), "show", "%s:%s" % (ref, rel)],
                               capture_output=True, text=True)
            entry = None
            if r.returncode == 0 and r.stdout:
                try:
                    hlines, hitems, _ = m.parse(r.stdout)
                    holds = holds_fn(Path(top), ref, rel)
                    entry = (hlines, {x["id"]: x for x in hitems}, holds)
                except Exception:
                    entry = "err"
            if _cache is not None:
                _cache[key] = entry
        if entry == "err":
            # history that will not read cannot show a no-pick's hold released: it stays open; a letter stands
            return bool(empty or text_reopen or text_none)
        if entry is not None:
            hlines, hmap, holds = entry
            hit = hmap.get(it["id"])
            if hit and (empty or strict or nopick_marked(hit, hlines) or (pick_fn and pick_fn(hit) == "none")):
                return it["id"] in holds
    if not text_reopen:
        return False   # no git to read and no reopen written: the Answer stands, as before S5
    return pick_fn(it) == "none" if pick_fn else True


def _tier(m, it, lines):
    """Keel's [tier, class] for an item (decision_tier), or None when keel has none or cannot judge it: the
    board then falls back to its own reading of the card's fields."""
    judge, oneway = getattr(m, "decision_tier", None), getattr(m, "conditional_oneway", None)
    try:
        t = list(judge(it, lines)) if judge else None
        # course-priority: a conditional's one-way class (`held:<class>`, `irreversible`, `unmarked`) rides third, and a
        # conditional always carries it (`reversible` where keel names none), so the board's R confirms first as for a
        # one-way letter and reads a row from before this field (two entries) as unmarked, never as reversible
        if t and t[1:2] == ["conditional"]:
            # a keel with no conditional_oneway cannot say: unmarked, never reversible
            t = t[:2] + [(oneway(it, lines) or "reversible") if oneway else "unmarked"]
        return t
    except Exception:
        return None


def clip(text, n):
    """`text` in at most `n` characters, cut at a word with an ellipsis: a title ending `(design, 202` reads as a fault."""
    s = str(text or "")
    if len(s) <= n:
        return s
    cut = s[:n - 2]
    return (cut.rsplit(None, 1)[0] if " " in cut[n // 2:] else cut).rstrip(" ,;:(—-") + " …"


def signed_only(it: dict) -> bool:
    return bool((it.get("answer") or "").strip())   # an OPEN item's box is filled: the owner's signed answer alone releases it (the drain; an emptied box keeps `reopened`, not this)


def doc_decisions(m, text, open_ids=()):
    """(doc, {item id: fields}) for the open items of a doc, read with keel's parse (`m`). OPEN_IDS: items the
    caller already judged open (the poll's open_items, which reads git's no-pick holds this text cannot show),
    kept whatever their box says, so every row the poll yields gets its fields (the landing review, 2026-11-08).
    doc: {title, summary}. Each item's fields: `section` {crumb, above, table: {head, rows} | None, item},
    capped for the card, `options` [[letter, text]], `line` (1-based, the item's first line), `step_waits`
    (the S-steps of this doc's Action plan, not done, whose `after:` names the item), `hash` (item_hash over
    the uncapped section), `reopened` (Keel's last bold reply rule), `signed_only` (above), `tier` (Keel's decision_tier on the whole
    item, [tier, class]: safe, irreversible, held with its class, yours with its why — what each mode takes, which
    the board reads rather than the poll's cut `recommended`; None from a keel without it), and `rec` (helm-ui S11:
    keel's pick_letter, the one letter the recommendation names, else ''). An answered item is left out; a doc keel
    cannot parse raises keel's Stop. No repo `physical:` line is read: main retired that field (keel's c9afa738f),
    and decision_tier judges by the held classes alone. A saved note's receipt is left out, as keel's own page leaves it."""
    text = getattr(m, "unreceipted", lambda t: t)(text)
    lines, items, _ = m.parse(text)
    fence = m.fenced(lines)
    title = m.title_of(text, "")
    summary = ""
    try:
        found = m.sections(lines, lambda t: bool(_SUMMARY_RE.match(t)))
    except Exception:
        found = []
    if found:
        s, e = found[0]
        summary = "\n".join(lines[s + 1:e]).strip()
        if len(summary) > SUMMARY_CAP:
            summary = summary[:SUMMARY_CAP].rsplit(" ", 1)[0] + " …"
    waits = {}
    try:
        steps = m.keel_parse(lines)["steps"]
    except Exception:
        steps = []
    for st in steps:
        if st.get("status") in ("done", "superseded"):
            continue
        for t in st.get("after") or ():
            if re.match(r"^D\d+$", t.strip()):
                waits.setdefault(t.strip(), []).append(st["id"])
    out = {}
    prev_end = 0
    # a run of items under one heading shares the prose and table above the first (the architects' D-list):
    # each later item of the run carries that section, and its hash reads it (an edit of the shared table
    # moves every item's hash), answered items of the run included in passing it on
    shared, prev_k = None, None
    for it in items:
        start = it["start"]
        lo = prev_lo = prev_end
        prev_end = it["end"]
        crumb, k = "", start - 1
        while k >= 0:
            h = m.heading_at(lines, fence, k)
            if h:
                crumb = re.sub(r"[*`]", "", h.group(2)).strip()
                break
            k -= 1
        lo = max(lo, k + 1)
        if lo > prev_lo:   # a heading between the two items: nothing under it belongs to the item before
            prev_lo = len(lines)
        # the item before may end at its answer with quotes under it (a `> **Done.** …` reply, an owner's
        # note): they are that item's, never this one's prose (only those right after it: a heading resets lo)
        while lo < start and lo >= prev_lo and (not lines[lo].strip() or (not fence[lo] and lines[lo].lstrip().startswith(">"))):
            lo += 1
        while lo < start and not fence[lo] and (not lines[lo].strip() or re.match(r"^\s*([-*_])(\s*\1){2,}\s*$", lines[lo])):
            lo += 1   # a thematic break (`---`) or blanks before the prose: no one's trade-off
        region = lines[lo:start]
        # the table nearest the item, and the prose above it: a table under the prose is the item's
        # options table (the architects' shape); prose after a table stays prose
        tb_end = len(region)
        while tb_end and not region[tb_end - 1].strip():
            tb_end -= 1
        tb_start = tb_end
        while tb_start and region[tb_start - 1].strip().startswith("|") and not fence[lo + tb_start - 1]:
            tb_start -= 1
        rows = region[tb_start:tb_end]
        table, table_lines = None, []
        if len(rows) >= 2 and all(_TABLE_SEP_CELL.match(c) for c in _cells(rows[1])):
            table_lines = [r.strip() for r in rows]
            body = [[c[:TABLE_CELL_CAP] for c in _cells(r)] for r in rows[2:2 + TABLE_ROWS_CAP]]
            table = {"head": _cells(rows[0]), "rows": body}
            if len(rows) - 2 > TABLE_ROWS_CAP:
                table["more"] = len(rows) - 2 - TABLE_ROWS_CAP
            prose = region[:tb_start]
        else:
            prose = region
        above = "\n".join(prose).strip()
        if k != prev_k:   # a new heading: a new run, whose first item's prose and table are the run's
            shared = (above, table, table_lines) if (above or table is not None) else None
        elif not above and table is None and shared:
            above, table, table_lines = shared   # a later item's own prose stays its own, never the next one's
        prev_k = k
        if it["id"] not in open_ids and signed_only(it) and not (
                getattr(m, "nopick_marked", lambda *_: False)(it, lines)
                and getattr(m, "reopened", lambda *_: False)(it, lines)):
            continue
        own_end = it["answer_line"] if it.get("answer_line") is not None else it["end"]
        if own_end <= start:   # the old shape: `➤ Answer:` on the item's own line — the line up to it
            cut = m.split_answer(lines[start])
            body_lines = [cut[0].rstrip() if cut else lines[start]]
        else:
            body_lines = lines[start:own_end]
        while body_lines and not body_lines[-1].strip():
            body_lines.pop()
        item_md = "\n".join(body_lines)
        section = {"crumb": crumb, "above": _cap_tail(above, SECTION_ABOVE_CAP), "table": table,
                   "item": item_md if len(item_md) <= SECTION_ITEM_CAP else item_md[:SECTION_ITEM_CAP] + " …"}
        out[it["id"]] = {"section": section, "options": [[a, b] for a, b in it.get("options") or []],
                         "line": start + 1, "step_waits": waits.get(it["id"], []), "reopened": m.reopened(it, lines), "signed_only": signed_only(it),
                         "tier": _tier(m, it, lines), "hash": item_hash(crumb, above, table_lines, item_md)}
        if out[it["id"]]["tier"] and it["id"] in open_ids and signed_only(it):
            # git's no-pick hold alone keeps it open: keel's tier reads the text and would call it safe (S11's round 1 review)
            out[it["id"]]["tier"] = ["yours", "reopened"]
        if hasattr(m, "pick_letter"):
            try:
                out[it["id"]]["rec"] = m.pick_letter(it)
            except Exception:  # cq: broad-silent keel's pick_letter is a peer: no letter, the page reads the recommendation's prose
                pass
        if it.get("pick_mode") == "any":
            out[it["id"]]["pick_mode"] = "any"
            if hasattr(m, "rec_set") and hasattr(m, "set_text"):
                named = m.rec_set(it)
                out[it["id"]]["rec"] = m.set_text(named) if named is not None else ""
        trade = _tradeoffs(m, it, lines, fence)
        if trade:
            out[it["id"]]["tradeoffs"] = trade
    return {"title": title, "summary": summary}, out


TRADEOFF_CELL_CAP = 240   # a trade-offs cell on the card: the Course page shows the whole doc a tap away


def _cell(c):
    """A trade-offs cell as the card shows it: cut at a word past TRADEOFF_CELL_CAP, with " …" as the other caps do."""
    v = c.strip()
    return v if len(v) <= TRADEOFF_CELL_CAP else v[:TRADEOFF_CELL_CAP].rsplit(" ", 1)[0] + " …"


def _tradeoffs(m, it, lines, fence):
    """{letter: [[label, value, is_when]]}: the item's trade-offs table folded into its options, on keel's fold rule
    (every row names an option, once, and the table has an outcome column), else {}. keel's Course page folds a
    new-shape item only; the board folds a pre-filled one's too, as it draws its options as buttons. The board draws
    each row inside its option's button (helm-tradeoffs, 2026-11-24: the card showed the table as one line of raw
    pipes). A keel without `tradeoffs`, or one whose table reads otherwise, gives {}."""
    if not it.get("options") or not hasattr(m, "tradeoffs"):
        return {}
    try:
        tbl = m.tradeoffs(it, lines, fence)
        if not tbl or not tbl["rows"] or tbl["when"] is None:
            return {}
        letters = dict(it["options"])
        named = [l for l, _ in tbl["rows"]]
        if not all(l in letters for l in named) or len(set(named)) != len(named):
            return {}
        labels = [m.cell_text(c) for c in tbl["head"]]
        return {l: [[labels[j] if j < len(labels) else "", _cell(c), j == tbl["when"]]
                    for j, c in enumerate(cells) if j and c.strip()] for l, cells in tbl["rows"]}
    except Exception:   # noqa: BLE001  # cq: broad-except no table on the card, the item's own text stands
        return {}


def branch_worktrees(top):
    """{branch: worktree path relative to HOME} of the repo's checkouts on this host — the VS Code link's
    `<worktree>` (queue: `vscode://file/<root>/<worktree>/<rel>:<line>`, `root` set once per browser), so
    no path with a login in it leaves the Mac. A checkout outside HOME is left out."""
    import subprocess
    try:
        r = subprocess.run(["git", "-C", str(top), "worktree", "list", "--porcelain"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return {}
    home = Path(os.environ.get("HOME") or Path.home()).resolve()
    out, path = {}, None
    for line in r.stdout.splitlines():
        if line.startswith("worktree "):
            path = line[len("worktree "):]
        elif line.startswith("branch refs/heads/") and path:
            try:
                out[line[len("branch refs/heads/"):]] = str(Path(path).resolve().relative_to(home))
            except ValueError:
                pass
    return out


# ---------------------------------------------------------------------------- the ship ladder's data
# helm-board-ux S2 (the old S10, R2.6: the live state had no `due`, no ship ETA, four of six ships at cost 0):
# per ship, its due date (`helm ship --due`), a projected ETA with its slip against due, the hill's counts
# (answered of all decisions uphill, built of all steps downhill, R2.13: never hand-placed) and where its cost
# and estimate to go come from. Read from state() or public()'s copy alone, plus the docs' decision counts the
# caller reads (helm_render.doc_decision_counts): a pure function, so the board, the ship's page and
# `helm show` say the same.
STEP_LEN_DEFAULT = 3 * 3600   # a step's length when the ship has no built step to measure: one build's run
# An open step past its ETA, or running past a step's length, still owes work: it ends this share of a step past
# now, never at now. Ending at now pinned every ring on the ladder's now line and told the owner nothing
# (board-fixes, 2026-11-14: every ship's ETA read "now").
OVERRUN_LEFT = 0.5


def _median(xs):
    xs = sorted(xs)
    n = len(xs)
    return None if not n else xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2.0


def task_ends(st, at=None):
    """({task id: (end epoch, how)}, step length, its source) — each step's end along the dependency order.
    A built step (DONE) ends at its first DONE event (`built_at`; an older copy, its last update). Any other step — a failed one owes a fix round — starts
    no earlier than now and than its dependencies' ends: with the skipper's ETA it ends there ("eta"), or
    OVERRUN_LEFT of a step past now when that ETA has passed ("overrun"), or one step length after a dependency
    that ends past its ETA ("pushed"); with no ETA it ends one step length after it may start ("projected"; a
    running step from this round's start, `run_started`, and "overrun", OVERRUN_LEFT of a step past now, once a
    step's length has passed); an overrun step a step under way waits on ends no later than that step. The step length is the median of the ship's built steps (started to done), else
    STEP_LEN_DEFAULT; a built step's time is its first DONE event (`built_at`), never its landing. A
    dependency the ship does not hold adds nothing, a cycle is cut where it closes, a superseded step never
    ends anything."""
    at = now() if at is None else at
    tasks = [t for t in st.get("tasks") or () if not t.get("superseded")]
    by_id = {t["id"]: t for t in tasks}
    def built_at(t):   # when it was built: state()'s first DONE event, else (an older copy) its last update
        return t.get("built_at") or t.get("updated")

    def began(t):      # this round's start: a retry or a fix round counts from itself, never the first run
        return t.get("run_started") or t.get("started")
    built = [float(built_at(t)) - float(began(t)) for t in tasks
             if t.get("status") in BUILT and began(t) and built_at(t) and float(built_at(t)) > float(began(t))]
    step = _median(built)
    src = "the median of %d built step%s" % (len(built), "" if len(built) == 1 else "s") if step else "the default"
    step = step or STEP_LEN_DEFAULT
    ends = {}

    def end_of(tid, stack):
        if tid in ends:
            return ends[tid][0]
        t = by_id.get(tid)
        if t is None or tid in stack:
            return None
        if t.get("status") in BUILT:
            ends[tid] = (float(built_at(t) or at), "built")
            return ends[tid][0]
        deps = [e for e in (end_of(d, stack | {tid}) for d in t.get("deps") or ()) if e is not None]
        dep_end = max(deps) if deps else None
        # what a running step's own start is judged against: a dependency that ends only by overrun is a share of a
        # step past now (OVERRUN_LEFT), never work this step waits on once it has begun
        dep_due = max([at if ends.get(d, (0, ""))[1] == "overrun" else ends[d][0] for d in t.get("deps") or () if d in ends] or [None],
                      key=lambda x: -1 if x is None else x)
        eta = None
        if t.get("eta") not in (None, "") and t.get("status") != "failed":
            try:   # a hand-edited plan.json: an ETA that will not read is no ETA (state() never reads a failed one's)
                eta = float(t["eta"])
            except (TypeError, ValueError):
                eta = None
        # under way: it began, and nothing it waits on is still to end (an overrun dependency counts as ended, dep_due)
        under_way = t.get("status") == "running" and bool(began(t)) and (dep_due is None or dep_due <= at)
        if eta is not None:
            if dep_end is not None and dep_end >= eta and dep_end > at and not under_way:   # a dependency still to end, past the ETA
                ends[tid] = (dep_end + step, "pushed")
            elif eta < at:
                ends[tid] = (at + step * OVERRUN_LEFT, "overrun")
            else:
                ends[tid] = (eta, "eta")
        else:
            begin = max(at, dep_end or at)
            how = "projected"
            if under_way:
                if float(began(t)) + step < at:
                    how = "overrun"   # under way past a step's length: a share of a step still to go, as a passed ETA reads
                    begin = at + step * OVERRUN_LEFT - step
                else:
                    begin = float(began(t))   # under way: one step from this round's start
            ends[tid] = (begin + step, how)
        if under_way:
            begun.append(tid)
        return ends[tid][0]

    begun = []
    for t in tasks:
        end_of(t["id"], frozenset())
    # a step under way began past what it waits on: an overrun dependency of it ends no later than it does, or the
    # ladder draws the dependent ending first (board-fixes review, 2026-11-15). Walked from the last step to end back
    # up the chain (`begun` is in dependency order), so a clamped step's own overrun dependency ends no later than
    # its new end. A planned step's projection, taken from the overrun end, keeps its later start.
    for tid in reversed(begun):
        for d in by_id[tid].get("deps") or ():
            if ends.get(d, (0, ""))[1] == "overrun" and ends[d][0] > ends[tid][0]:
                ends[d] = (ends[tid][0], "overrun")
    return ends, step, src


def ladder(st, at=None, decisions=None):
    """The ship's row of the ladder: start, due, the projected ETA and its slip in days (+ late, − early),
    shipped (every step built: when the last was), the hill and the money, each with where it comes from.
    `decisions` is (answered, all) over the ship's docs, or None when no doc of it reads here."""
    at = now() if at is None else at
    tasks = [t for t in st.get("tasks") or () if not t.get("superseded")]
    ends, step, step_src = task_ends(st, at)
    open_ = [t for t in tasks if t.get("status") not in BUILT]
    due = float(st["due"]) if st.get("due") not in (None, "") else None
    eta = shipped = None
    hows = {}
    if open_:
        eta = max(ends[t["id"]][0] for t in open_)
        for t in open_:
            h = ends[t["id"]][1]
            hows[h] = hows.get(h, 0) + 1
    elif tasks:
        shipped = max(float(t.get("built_at") or t.get("updated") or 0) for t in tasks) or None
    land = eta if eta is not None else shipped
    slip = round((land - due) / 86400.0, 1) if land is not None and due is not None else None
    tot = st.get("totals") or {}
    spent = float(tot.get("cost") or 0)
    to_go = float(tot.get("est_to_go") or 0)
    kinds = {}
    for t in open_:
        k = {"manager": "skipper", "est.": "burn rate"}.get(t.get("est_kind"), "none")
        kinds[k] = kinds.get(k, 0) + 1
    reported = sum(1 for t in tasks if t.get("cost") is not None)
    begun = sum(1 for t in tasks if t.get("started") or t.get("status") in ENDED or t.get("status") in ("running", "built"))
    est = float(st["cost"]) if st.get("cost") not in (None, "") else spent + to_go
    # the open decisions the projection takes as answered now: each open ask's item, never a guarded one's ref
    waits = sorted({a["ref"].rpartition("#")[2] for t in open_ for a in t.get("asks") or ()
                    if a.get("open") and "#" in str(a.get("ref") or "")})
    return {"start": st.get("started") or st.get("created"), "due": due, "eta": eta, "slip_days": slip,
            "shipped": shipped, "late": bool(due is not None and land is not None and land > due),
            "eta_from": dict(sorted(hows.items())), "step_len": int(step), "step_len_from": step_src, "assumes_answered": waits,
            "hill": {"decisions": list(decisions) if decisions else None,
                     "steps": [sum(1 for t in tasks if t.get("status") in BUILT), len(tasks)]},
            "spent": round(spent, 4), "est_to_go": round(to_go, 4), "est": round(est, 4),
            "est_from": "the ship (helm ship --cost)" if st.get("cost") not in (None, "") else "its steps",
            "to_go_from": dict(sorted(kinds.items())), "cost_from": {"reported": reported, "unreported": max(0, begun - reported)}}


# API aliases for peers installed before blueprint steps.
BLOCK_FIELDS = STEP_FIELDS
_block_fields = _step_fields
