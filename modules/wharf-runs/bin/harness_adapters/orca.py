"""The Orca adapter: Orca 1.4.225's orchestration runtime behind the harness contract
(docs/record/harness-contract-2026-10-11.md section 3; orchestration B5 part 2 — the owner's D1-E, 2026-10-14:
"Orca … more of an implementation for Wharf, and an engine to execute other parts"). Orca is a
runner, not a model: it starts `claude` or `codex` as a supervised worker in a worktree it makes,
so `--agent claude|codex` picks which. One Orca Dispatch (one attempt at one Task) is one session
here: its id is the record's session_id.

What it runs: the `orca` CLI with `--json` — HARNESS_ORCA, else on Linux `orca-ide` on PATH, else
`orca` on PATH, else the app's own /Applications/Orca.app/Contents/Resources/bin/orca — always with ELECTRON_RUN_AS_NODE cleared: a
Claude Code session in VS Code inherits it from the extension host, and Orca then runs as plain
Node and exits 9 (lessons/claude-code.md, "A session in VS Code cannot start an Electron app as-is").

V1 run, in order (each step's result read back, never predicted — rules/engineering.md):
    repo list / repo add --path       the repo's Orca id
    worktree create --name <yyyy-mm-dd>-<topic> --repo <id> --no-parent
                                      Orca names the branch itself: given `claude/laptop/x` it made
                                      `claude/laptop/claude-laptop-x`; given the bare
                                      `2026-10-14-harness-probe` it made
                                      `claude/laptop/2026-10-14-harness-probe` (both probed
                                      2026-10-14, Orca's prefix setting as it stood). So the name goes
                                      in bare and the branch is checked, and renamed with `git branch
                                      -m` to claude/<host>/<yyyy-mm-dd>-<topic> before any agent starts
                                      if a setting ever names it otherwise (rules/git-workflow.md)
    terminal list --worktree id:<wt>  the shell Orca opened there: the Run's coordinator. run-create
                                      outside an Orca terminal fails `no_active_sender_terminal`
    orchestration run-create --objective … --from <shell>
    orchestration worker-start --spec PROMPT --worktree id:<wt> --agent A --run R --from <shell>
                                      exits 0 only once the worker is ready
With Orca's default setting the worker is a chat session (`structworker_…`), not a terminal: the
probe's claude ran as Claude Code's SDK entrypoint (`sdk-ts`) in the worktree.
V2 (resume()): a terminal worker's next turn is typed into its terminal (`terminal send --enter`); a
chat worker's goes by `orchestration send --to dispatch:<id>` (Orca refuses `terminal send` for it
and names that route). A send proves a durable enqueue, not that the worker read it. No fork.
V5 stop: `worker-stop`, then `worker-release` when Orca's own nextAction names it (it archives the
output and closes only that worker's terminal). Neither ever removes the worktree or its branch.
Retry (`harness retry`, Orca only): `worker-start --task [--retry-of]`, placement repeated — the
tick's S1 action for an Orca step (B8). tasks(), coordinator() and questions() are the tick's
other reads: `task-list` (S7), `run-show`, `check --peek --types question` (S6).

A non-Claude worker (vendor-fence, 2026-10-29; F4 of docs/codex-agy-gaps-2026-10-29.md) is refused while
Orca's own settings would start that agent with its approvals or sandbox bypassed: `agentDefaultArgs.<agent>`
holding one of BYPASS (Orca's Yolo mode writes exactly these, per agent, read from its 1.4 bundle), or chat
workers on with `nativeChatPermissionMode` `full-access` (the same mode's chat half). Read from Orca's own
store, read-only: `profiles/<active>/profile-state.db`, table `profile_state_documents`, domain `settings`
(orca_settings; an unreadable store refuses, naming what it tried). A Codex worker then starts in a terminal
of ours, as a picked Claude login does: `codex` with the codex adapter's fence (its permissions profile, the
account apps off when unattended, the marker, no CLAUDE_CODE_SESSION_ID), never Orca's own launch, which
takes Orca's default args. Not probed live: that Orca learns a Codex in a terminal of ours from Codex's hooks
as it learns a claude (`_start_on` waits on `agent_unconfigured` either way). A retry of a non-Claude worker,
and one on another Orca host (`--on`, Orca's own launch there), are refused: neither can carry the fence.

V3/V4 read `orchestration worker-list` and, for one dispatch, `worker-show`, and join a live worker
to its agent's own session by worktree path (_inner_index): the probe's claude sat at a permission
prompt that Orca reported only as `unverifiable` with no agentWait, while Claude Code's registry
said `waiting: permission prompt`. The mapping is _state(); the shapes are above it. A field Orca
leaves out is absence, never "not waiting" (its own guide), so an unknown shape maps to `working`.
"""
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time

HARNESS = "orca"
NAME = HARNESS
APP_CLI = "/Applications/Orca.app/Contents/Resources/bin/orca"
AGENTS = ("claude", "codex")
_FINAL = ("completed", "failed", "canceled")


def _linux():
    """Linux by HARNESS_ORCA_PLATFORM (the suites), else this Python's own platform."""
    return (os.environ.get("HARNESS_ORCA_PLATFORM") or sys.platform).startswith("linux")


def _bin():
    """HARNESS_ORCA; on Linux `orca-ide` alone, as orca-host and kicklib's orca_bin look (a bare `orca`
    there is GNOME's screen reader, or serve's start-up shim); on a Mac `orca` on PATH, then the app's CLI."""
    if os.environ.get("HARNESS_ORCA"):
        return os.environ["HARNESS_ORCA"]
    if _linux():
        return shutil.which("orca-ide")
    return shutil.which("orca") or (APP_CLI if os.path.exists(APP_CLI) else None)


# What a running Orca looks like, per OS. On a Mac, the app bundle's binary, by `pgrep -f` anchored at
# the line's start, so neither a probe's own shell nor a prompt that names the path matches. On Linux
# the .deb's Electron binary `orca-ide` (/opt/Orca/orca-ide, or wherever a server was installed) as the
# first word of a process's argv, read from /proc (no exec, so a sandbox that may not run pgrep still
# reads): the desktop app runs it with no CLI script, the headless server as `<orca-ide>
# <...>/out/cli/index.js serve --pairing-address …` (read on a Linux yard node, 2026-11-04). Every CLI
# call runs as `<orca-ide> <...>/cli/index.js <verb>` too, so a call in flight with no server is not
# Orca up; nor is the bash launcher (`bash .../bin/orca-ide serve`), whose argv starts with bash. The
# Mac pattern alone read every Linux yard as "Orca is not running here", so wharf apply exited 3.
MAC_PROC = r"^[^ ]*/Orca\.app/Contents/MacOS/Orca( |$)"
# HARNESS_ORCA_PROC stands in for /proc (test_orca_runtime: a process table of the case's own, so a
# case of bin/wharf's gate never reads the host's, where a real `orca-ide serve` may run)
PROC = os.environ.get("HARNESS_ORCA_PROC") or "/proc"


def _orca_argv(argv):
    """This argv (a list) is a running Orca app or server on Linux."""
    if not argv or os.path.basename(argv[0]) != "orca-ide":
        return False
    cli = [k for k, a in enumerate(argv) if a.endswith("/cli/index.js")]
    if not cli:
        return True                                  # the desktop app, or one of its Electron children
    k = cli[0]
    return len(argv) > k + 1 and argv[k + 1] == "serve"


def _app_up():
    """The Orca app (or its headless server) is running here. A read never starts it (an `orca` call
    may launch the runtime; not probed), so with the app down there is nothing live to read and V1
    refuses. A stub (HARNESS_ORCA, the tests) stands in for the app."""
    if os.environ.get("HARNESS_ORCA"):
        return True
    if _linux():
        try:
            pids = [d for d in os.listdir(PROC) if d.isdigit()]
        except OSError:
            return False
        for d in pids:
            try:
                with open(os.path.join(PROC, d, "cmdline"), "rb") as f:
                    raw = f.read()
            except OSError:
                continue                             # gone meanwhile, or not ours to read
            if _orca_argv([a.decode("utf-8", "replace") for a in raw.split(b"\0") if a]):
                return True
        return False
    try:
        return subprocess.run(["pgrep", "-f", MAC_PROC], capture_output=True, timeout=5).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def not_running_hint(caller="run", machine=None):
    """What brings Orca up here, for a refusal of CALLER (`run`, harness run; `apply`, wharf apply; `reads`,
    wharf's per-pass reads and `status --orphans`, orca-hint-rest 2026-11-09): on a Mac the app, in each
    caller's words as they were; on Linux the headless server, which a node runs as
    the systemd user unit orca-serve.service, installed by orca-serve-agent (yard-orca-serve, 2026-11-05).
    MACHINE names the host in the Linux words: helm send streams a node's apply output to the sending Mac,
    where `orca-serve-agent here` would set up the Mac's own serve (the landing review, 2026-11-05)."""
    if _linux():
        on = " on %s" % machine if machine else ""
        return ("no orca-ide app or `orca-ide serve` process%s: start the server (`systemctl --user start "
                "orca-serve`); installing it is the owner's, from their own terminal%s "
                "(`modules/wharf-runs/bin/orca-serve-agent here`)" % (on, on))
    if caller == "apply":
        return "open the app; a session in VS Code clears ELECTRON_RUN_AS_NODE"
    if caller == "reads":
        return "the app's runtime answers the CLI"
    return "open the app, with ELECTRON_RUN_AS_NODE cleared from a VS Code session"


def _env():
    env = dict(os.environ)
    env.pop("ELECTRON_RUN_AS_NODE", None)   # the lesson in the module docstring
    return env


_FULL = {}


def _full(b):
    """["--full"] when this Orca's orchestration commands print a concise view by default (1.4.259 at the
    latest, read on 2026-11-27: task-create answers {taskId, status}, task-list rows id/status/title only,
    which left every ship's Tasks unmatched and orphaned); [] on an Orca from before the flag. Probed once
    per binary; a probe that could not run (no CLI, a hung start) is not kept, so the next call asks again."""
    if b not in _FULL:
        try:
            h = subprocess.run([b, "orchestration", "task-list", "--help"], env=_env(), capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            return []
        # the option's own line, never a longer flag (--full-tree) or text that merely mentions it
        _FULL[b] = ["--full"] if re.search(r"^\s*--full\b(?!-)", (h.stdout or "") + "\n" + (h.stderr or ""), re.M) else []
    return _FULL[b]


def _unobserved_start(res):
    """Orca's own non-failure: the worker launched and its first turn was not seen. Under --full it exits 1
    with ok:true; the concise view calls it a warning, exit 0. Never resent (a second claude would start)."""
    return (isinstance(res, dict) and res.get("state") == "outcome_unknown"
            and (res.get("turnStart") == "unobserved" or res.get("stage") == "turn_start_unobserved"))


class Refused(str):
    """An error Orca itself answered (ok:false), so it read the request; any other error of _call leaves the outcome open."""


class Unsent(Refused):
    """An error from before any request left for Orca (its CLI did not start, or found no runtime to ask): nothing was made."""


# the Orca CLI's words for a runtime it never asked (its cli/runtime metadata.js and transport.js)
NOT_SENT = re.compile(r"Could not read Orca runtime metadata|Orca runtime metadata is incomplete|"
                      r"No compatible transport found in Orca runtime metadata")


def _call(ctx, args, timeout=60):
    """(result, None) or (None, error message) of `orca ARGS --json` (plus --full on an orchestration
    command, where this Orca has it: the whole record, the shape every reader here was written to)."""
    b = _bin()
    if not b:
        return None, Unsent("no orca CLI (HARNESS_ORCA, %s)" % ("orca-ide on PATH" if _linux() else "PATH, " + APP_CLI))
    full = _full(b) if list(args)[:1] == ["orchestration"] else []
    try:
        r = subprocess.run([b] + list(args) + ["--json"] + full, env=_env(), capture_output=True, text=True, timeout=timeout)
    except OSError as e:
        return None, Unsent("orca %s: %s" % (" ".join(args[:2]), e))
    except subprocess.TimeoutExpired as e:
        return None, "orca %s: %s" % (" ".join(args[:2]), e)
    try:
        d = json.loads(r.stdout)
    except ValueError:
        tail = (r.stderr or r.stdout or "").strip().splitlines()
        return None, "orca %s: exit %d: %s" % (" ".join(args[:2]), r.returncode, tail[-1] if tail else "no output")
    if not isinstance(d, dict) or not d.get("ok", r.returncode == 0):
        err = (d.get("error") if isinstance(d, dict) else None) or {}
        msg = err.get("message") if isinstance(err, dict) else str(err)
        code = err.get("code") if isinstance(err, dict) else None
        return None, (Unsent if NOT_SENT.search(msg or "") else Refused)("orca %s: %s%s" % (" ".join(args[:2]), msg or "failed (exit %d)" % r.returncode, " (%s)" % code if code else ""))
    res = d.get("result") if "result" in d else d
    if full and r.returncode != 0 and not _unobserved_start(res):
        # --full prints the runtime's envelope, ok:true, and marks a failed worker-start, -stop, -release or a
        # send's follow-up start by the exit code alone (the concise view said ok:false; Orca 1.4.259's source)
        why = next((res.get(k) for k in ("lastError", "failedStage", "state") if isinstance(res, dict) and res.get(k)), None)
        return None, "orca %s: %s" % (" ".join(args[:2]), "failed (exit %d%s)" % (r.returncode, ": %s" % why if why else ""))
    return res, None


START_WAIT = float(os.environ.get("HARNESS_ORCA_START_WAIT") or 90)   # s for a claude of ours to reach Orca
NATIVE_START = 300   # s for Orca's own worker-start, a terminal of ours tried before it included (_native_timeout)
# s after which that terminal is tried no more: a pause (3), one try (60), its screen (30), its close (30) and Orca's own start (30) still fit
LAST_TRY = NATIVE_START - 153
# Orca's Yolo mode's flag per agent (its bundle's map, 1.4.225): any of them in an agent's default args
# starts that agent with its approvals or its sandbox bypassed
BYPASS = ("--dangerously-bypass-approvals-and-sandbox", "--dangerously-skip-permissions", "--yolo", "--yes-always")
# Electron's userData for the app name `orca`, as orca-host's default_data reads it per OS
ORCA_DATA = (os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config"), "orca")
             if (os.environ.get("HARNESS_ORCA_PLATFORM") or sys.platform).startswith("linux")
             else os.path.join(os.path.expanduser("~"), "Library", "Application Support", "orca"))


def orca_settings():
    """(settings dict, where it was read) from Orca's own store, read-only, or (None, why not).
    HARNESS_ORCA_SETTINGS names a JSON file of the settings document instead (the suites)."""
    if os.environ.get("HARNESS_ORCA_SETTINGS"):
        f = os.environ["HARNESS_ORCA_SETTINGS"]
        try:
            with open(f) as fh:
                d = json.load(fh)
            return (d, f) if isinstance(d, dict) else (None, "%s holds no settings object" % f)
        except (OSError, ValueError) as e:
            return None, "%s: %s" % (f, e)
    base = os.environ.get("HARNESS_ORCA_DATA") or ORCA_DATA
    try:
        with open(os.path.join(base, "orca-profile-index.json")) as fh:
            pid = (json.load(fh) or {}).get("activeProfileId") or "local-default"
    except (OSError, ValueError, AttributeError):
        pid = "local-default"
    db = os.path.join(base, "profiles", str(pid), "profile-state.db")
    import sqlite3
    for q in ("mode=ro", "mode=ro&immutable=1"):
        try:
            con = sqlite3.connect("file:%s?%s" % (db, q), uri=True, timeout=2)
            try:
                row = con.execute("SELECT payload FROM profile_state_documents WHERE domain = 'settings'").fetchone()
            finally:
                con.close()
            d = json.loads(row[0]) if row else None
            return (d, db) if isinstance(d, dict) else (None, "%s has no settings document" % db)
        except (sqlite3.Error, ValueError, TypeError):
            continue
    return None, "%s did not read" % db


def bypass_refusal(agent):
    """Why Orca's own settings refuse a worker of AGENT here (the module docstring), or None: what was
    read is named in the refusal. Claude's workers are not this check's (their own rules stand)."""
    if agent == "claude":
        return None
    d, where = orca_settings()
    if d is None:
        return "Orca's settings did not read (%s): a %s worker starts only once its default args are read" % (where, agent)
    raw = (d.get("agentDefaultArgs") or {}).get(agent) if isinstance(d.get("agentDefaultArgs"), dict) else None
    try:
        words = shlex.split(raw) if isinstance(raw, str) else []
    except ValueError:
        words = raw.split() if isinstance(raw, str) else []
    hits = [w for w in words if w.split("=", 1)[0] in BYPASS]
    if hits:
        return ("Orca's default args for %s hold %s (settings.agentDefaultArgs.%s in %s): a worker of it would "
                "run with its approvals or sandbox bypassed — clear them in Orca's settings" % (agent, " ".join(hits), agent, where))
    if d.get("experimentalNativeChat") is True and d.get("nativeChatPermissionMode") == "full-access":
        return ("Orca's chat workers run full-access (settings.nativeChatPermissionMode in %s, Orca's Yolo for a "
                "chat worker): a %s worker would run unfenced — set it to ask in Orca's settings" % (where, agent))
    return None


def _ledger_path():
    d = os.environ.get("HARNESS_RUNS_DIR") or os.path.join(os.path.expanduser("~"), "Library", "Logs", "claude-weekly", "harness-runs")
    return os.path.join(d, "orca-workers.json")


def _ledger(add=None, keep=None):
    """The non-Claude workers this adapter started ([{dispatch, run, agent, started}]): what dispatch-rc's run
    count asks Orca about (vendor_live), so no Orca call is made while there are none. ADD appends one;
    KEEP, a set of dispatch ids, drops the rest."""
    path = _ledger_path()
    try:
        with open(path) as f:
            cur = [x for x in json.load(f) if isinstance(x, dict) and x.get("dispatch")]
    except (OSError, ValueError, TypeError):
        cur = []
    if add is None and keep is None:
        return cur
    if keep is not None:
        cur = [x for x in cur if x["dispatch"] in keep]
    if add:
        cur = [x for x in cur if x["dispatch"] != add["dispatch"]] + [add]
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = "%s.%d.tmp" % (path, os.getpid())
        with open(tmp, "w") as f:
            json.dump(cur[-200:], f)
        os.replace(tmp, path)
    except OSError:
        pass
    return cur


LINEAGE_DAYS = 30   # no worker lives this long: past it a row names nothing


def _own_path():
    return os.environ.get("HARNESS_ORCA_OWN") or os.path.expanduser("~/.claude/harness-orca-terminals.json")


def _lineage_file(did):
    return os.path.join(os.path.dirname(_own_path()), "harness-orca-lineage", re.sub(r"[^A-Za-z0-9_-]", "_", str(did)) + ".json")


def _lineage(did, row=None):
    """The row of Claude worker DID where its terminal is ours only to carry its launcher ({launcher, terminal, model,
    effort}), or None: it runs on Orca's own selected login, so retry() may start it again by the same road. ROW writes
    it. A file per worker, in a folder beside _own's: two starts at once never lose one, and no count drops a live
    one; one older than LINEAGE_DAYS reads as none, and a write clears it."""
    def old(p):
        return os.stat(p).st_mtime < time.time() - LINEAGE_DAYS * 86400
    path = _lineage_file(did)
    d = os.path.dirname(path)
    if row is None:
        try:
            if old(path):
                return None
            with open(path) as f:
                got = json.load(f)
        except (OSError, ValueError):
            return None
        return got if isinstance(got, dict) and (got.get("launcher") or got.get("unseen")) else None
    try:
        os.makedirs(d, exist_ok=True)
        for name in os.listdir(d):
            try:
                if name.endswith(".json") and old(os.path.join(d, name)):
                    os.unlink(os.path.join(d, name))
            except OSError:   # another start cleared it first: never this row's loss
                continue
        tmp = "%s.%d.tmp" % (path, os.getpid())
        with open(tmp, "w") as f:
            json.dump(row, f)
        os.replace(tmp, path)
    except OSError:
        pass
    return row


def _unseen(where, title=None, why="its create had no answer"):
    """Why worktree WHERE (Orca's selector) takes no start of ours, or None: a terminal of a start that failed may
    still be open in it, an agent in it, for WHY (a create with no known outcome, a close that failed). TITLE records
    that. It holds the later tries too (a ship's next apply, the tick's next retry), until a person looked and deleted
    the file, or LINEAGE_DAYS."""
    did = "unseen-" + hashlib.sha1(re.sub(r"^(path:|id:.*?::)", "", where).encode()).hexdigest()
    row = _lineage(did)
    if title is not None:
        row = _lineage(did, {"unseen": why, "title": title})
    if not row:
        return None
    said = "a terminal titled %r may be open in %s, %s: close it in Orca" % (row.get("title"), where, row.get("unseen"))
    if not _lineage(did):
        return said + " before another start (%s could not be written, so nothing holds one)" % _lineage_file(did)
    return said + ", then delete " + _lineage_file(did)


def vendor_live(ctx):
    """[record] of the non-Claude workers in the ledger that have not settled: each read fresh (_one); one
    settled, or no longer Orca's, leaves the ledger. [] with none, without asking Orca."""
    rows = _ledger()
    if not rows or not _bin() or not _app_up():
        return []
    out, keep = [], set()
    for x in rows:
        rec = _one(ctx, x["dispatch"], x.get("run"))
        if rec and rec.get("state") not in _FINAL:
            out.append(rec)
            keep.add(x["dispatch"])
        elif rec is None and time.time() - (x.get("started") or 0) < 86400:
            keep.add(x["dispatch"])   # unread this time (Orca busy, a list that missed it): kept a day, not counted
    if keep != {x["dispatch"] for x in rows}:
        _ledger(keep=keep)
    return out


# A Codex worker's whole environment. WORKER_ENV: the launch's values, written into the command. PANE_ENV: the
# pane's, expanded by its shell: the terminal's own (a caller's TERM=dumb stops the TUI at a prompt, and a launchd
# tick has none) and what Orca's Codex hook gates on, without which `_start_on` waits out agent_unconfigured.
WORKER_ENV = ("HOME", "CODEX_HOME", "PATH", "TMPDIR", "CHECK_LOGS", "CHECK_PASS_TTL", "PLAN_HARNESS",
              "GH_TOKEN", "REGATTA_GH_RELAY_DIR", "REGATTA_GH_REMOTE_ONLY",
              "REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "DISPATCH_DEPTH", "DISPATCH_MAX_DEPTH", "REGATTA_CONFIG",
              "CLAUDE_REPOS_JSON", "SESSIONPIPE_LAUNCHED_BY")
PANE_ENV = ("TERM", "COLORTERM", "TERM_PROGRAM", "LANG", "LC_ALL", "LC_CTYPE",
            "ORCA_PANE_KEY", "ORCA_AGENT_HOOK_ROOT", "ORCA_AGENT_HOOK_PORT", "ORCA_AGENT_HOOK_TOKEN",
            "ORCA_AGENT_HOOK_ENDPOINT", "ORCA_TAB_ID", "ORCA_WORKTREE_ID", "ORCA_AGENT_LAUNCH_TOKEN")
# (Orca's codex-hook.sh posts only with PORT, TOKEN and PANE_KEY, or an ENDPOINT holding the first two; it tags its
# event with the tab, worktree and launch token. A token stays the pane's: expanded there, never written in argv)


def _renderrelay():
    if "renderrelay_path" not in sys.modules and os.sep in __file__:
        lib = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "lib")
        if lib not in sys.path:
            sys.path.insert(0, lib)   # cq: path-load prepend wharf-runs lib helper
    try:
        import renderrelay_path
        return renderrelay_path.load(__file__)
    except ImportError:
        return None


def _caller_keys(core):
    """Reset native identity even with a standalone adapter or an older core."""
    return tuple(key for _, key in getattr(core, "SESSION_CALLER_IDS", ())) or (
        "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "CODEX_SESSION_ID", "AGY_SESSION_ID",
        "ANTIGRAVITY_CONVERSATION_ID", "GEMINI_SESSION_ID")


def _codex_terminal(ctx, where, path, name, req):
    """A terminal in the worktree running `codex` behind the codex adapter's fence (the module docstring):
    its permissions profile over PATH, network access under the same open-scope/version/guard rules as exec,
    the apps off when the caller is unattended, the marker under both names, isolated check logs and no
    inherited credentials or Claude session. --model and --effort go on its command line. vendorbox's Box makes
    its scratch and supervises the CLI (one-sandbox S3); the line starts from `env -i`, the box's command inside it."""
    import vendorbox
    import common
    import login_road
    cx = ctx.adapter("codex") if hasattr(ctx, "adapter") else None
    if cx is None or not hasattr(cx, "_build_flags"):
        ctx.fail("the codex adapter is not here to fence a Codex worker: none starts", 2)
    if not path or not os.path.isdir(path):
        ctx.fail("a Codex worker needs its worktree's path for the fence (got %r): none starts" % (path,), 2)
    tool = os.environ.get("HARNESS_ACCOUNT") or common.tool("account")
    try:
        picked = login_road.picked("codex", req.get("repo") or path, tool) if tool else None
    except ValueError as e:
        ctx.fail(str(e), 2)
    registry, bad = common.read_registry()
    if bad or (common.fenced_scopes(req.get("repo") or path, registry or {}) and
               (not picked or picked.get("owns") is not True)):
        ctx.fail("no authorized Codex login owns this worker's repo: none starts", 2)
    home = picked["home"] if picked else str(login_road.native_home("codex"))
    # the worker's own login, for the ledger: a hail to it is judged by this login (_hail_fence), never by a pick
    req["_codex_login"] = {"account": (picked or {}).get("account"), "home": home}
    # on a Mac under HOME's walk, never a temp root the fence denies whole (codex.scratch_parent)
    base_dir = (os.environ.get("HARNESS_CODEX_SCRATCH") or cx.scratch_parent(path)
                or ("/private/tmp" if os.path.isdir("/private/tmp") else None))
    with login_road.using("codex", home), \
            vendorbox.Box(vendorbox.Spec("codex", path, temp="codex-worker-", temp_parent=base_dir)) as box:
        scratch = box.temp
        mark = cx.caller_unattended()
        child = cx.child_env(scratch)
        # Orca's terminal has a different environment. Start from nothing rather than a delta against this
        # process: even an unchanged CODEX_HOME must be explicit, and credentials present only in the terminal
        # must never survive. Named keys only, as this line is argv and scrollback, and a name filter misses
        # `*_KEY` or `*_URL`. What is the pane's own (PANE_ENV) the pane's shell expands, so it stays the pane's.
        child.update(HOME=cx._home(), CODEX_HOME=home)
        ghgate = cx._lib("ghgate")
        child, github = ghgate.stage(box, child, path, ghgate.start(path, quiet=True))
        # the request's captured launcher; child_env read this process's, and a new terminal resumes nothing
        child.pop("SESSIONPIPE_LAUNCHED_BY", None)
        if getattr(common, "session_launch_env", None):
            child.update({k: v for k, v in common.session_launch_env(os.environ, launcher=req.get("launcher")).items()
                          if k == "SESSIONPIPE_LAUNCHED_BY"})
        env = [shlex.quote(k + "=" + child[k]) for k in sorted(WORKER_ENV) if k in child]
        env += ['${%s:+"%s=$%s"}' % (k, k, k) for k in PANE_ENV]
        rr = _renderrelay()
        binary = rr.broker_chrome(drop=vendorbox.RELAY_KEYS, cli="codex") if rr else None
        relay, relay_argv = {}, None
        if binary:
            render_dir = tempfile.mkdtemp(prefix="regatta-render.", dir=scratch)
            client = rr.stage_client(scratch)
            timeout = rr.env_number("REGATTA_RENDER_TIMEOUT", 300)
            relay = dict(KEEL_CHROME=client, CHROME=client, REGATTA_RENDER_DIR=render_dir,
                         REGATTA_RENDER_WAIT="%d" % (2 * timeout + 30))
            relay_argv = [sys.executable, "-I", os.path.abspath(rr.__file__), "serve",
                          "--folder", render_dir, "--read", path, "--read", scratch,
                          "--out", path, "--out", scratch, "--binary", binary,
                          "--timeout", str(int(timeout))]
        import ghrelay
        relay.update({k: v for k, v in child.items() if k.startswith("GIT_CONFIG_")})
        if github:
            relay_argv = [sys.executable, "-I", ghrelay.__file__, "serve", json.dumps(github), json.dumps(relay_argv),
                          json.dumps(ghrelay.host_env())]
        try:   # the walk bounded, failing closed: no worker without its fence (codex.fence_bounded, in _build_flags)
            flags = cx._build_flags(path, scratch)
        except (cx.FenceStalled, ValueError) as e:
            ctx.fail(str(e), 1 if isinstance(e, cx.FenceStalled) else 2)
        cmd = [cx._bin()] + cx.use_argv("build") + ["-C", path] + flags
        # named keys here too: a REGATTA_ one of the launcher's that WORKER_ENV lacks stays off this line
        cmd += ghgate.shell_args({**{k: v for k, v in child.items() if k in WORKER_ENV or not k.startswith("REGATTA_")}, **relay})
        if mark:   # the build column of the core's one Codex table (fence.CODEX_FEATURES)
            cmd += cx.off_argv("build") + ["-c", "mcp_servers={}"]
        if req.get("model"):
            cmd += ["-m", req["model"]]
        if req.get("effort"):   # on its own, as codex._argv: an effort without a model is still asked for
            cmd += ["-c", 'model_reasoning_effort="%s"' % cx.effort_capped(req["effort"])]
        if github:
            cmd = [sys.executable, "-I", ghrelay.__file__, "launch", json.dumps(github[1]), github[2], *cmd]
        # the box's supervised command (its `env` found on the named PATH), under the line's own `env -i`; the render
        # relay's keys are the box's to add, as its relay is the box's to start
        command = " ".join(["/usr/bin/env -i"] + env + [box.command(cmd, drop=("CLAUDE_CODE_SESSION_ID", "CLAUDECODE"),
                                                                    add=relay, relay=relay_argv)])
        res = _must(ctx, ["terminal", "create", "--worktree", where, "--title", name,
                          "--command", command], timeout=60) or {}
        h = _first(res, "terminal.handle", "handle")
        if not h:
            ctx.fail("orca terminal create returned no handle: %s" % json.dumps(res)[:300], 1)
        box.disown()   # the terminal accepted it: command's supervisor owns cleanup now
    _own(add=h)
    return h


def _account_tool(ctx):
    """bin/account: by the launcher checkout ctx names (bin/harness loads this file with a bare
    __file__, so its abspath is the cwd's), else this file's own, else HARNESS_ACCOUNT (tests)."""
    if os.environ.get("HARNESS_ACCOUNT"):
        return os.environ["HARNESS_ACCOUNT"]
    root = getattr(ctx, "coding", None)
    if root and os.path.exists(os.path.join(str(root), "bin", "account")):
        return os.path.join(str(root), "bin", "account")
    try:   # account is lighthouse's: the core finds it (bin/harness put the core on the path)
        import common
        found = common.tool("account")
        if found:
            return str(found)
    except Exception:  # cq: broad-silent no core: the path below, whose absence the caller reports
        pass
    if root:
        return os.path.join(str(root), "bin", "account")
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "account")


def _login(ctx, req, agent):
    """(label, env) of --account (docs/record/orca-accounts-2026-10-16.md): `auto` is bin/account's pick for
    the repo — with --ship, the login that ship is pinned to, never pinned here (run() pins once a
    worker started) — a label is that row. env is empty for the default dir (the primary login)."""
    acct = req.get("account")
    if not acct:
        return None, {}
    if agent != "claude":
        ctx.fail("--account picks a Claude login; a %s worker runs on the login Orca holds for it" % agent, 2)
    tool = _account_tool(ctx)
    if acct == "auto":
        argv = [tool, "pick", "--repo", req["repo"], "--json"] + (["--ship", req["ship"], "--no-pin"] if req.get("ship") else [])
    else:
        argv = [tool, "limits", acct, "--cached", "--repo", req["repo"], "--json"]
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=240)
        d = json.loads(r.stdout) if r.stdout.strip() else None
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        ctx.fail("account %s: %s" % (argv[1], e), 1)
    if acct == "auto":
        if not d or not d.get("account"):
            why = "; ".join("%s: %s" % (l, w) for l, w in (d or {}).get("skipped") or []) or (r.stderr or "").strip()[:300]
            ctx.fail("no login may run it now (%s)" % why, 1)
        if d.get("provider", "claude") != "claude":  # a Codex row's env has no CLAUDE_CONFIG_DIR: claude would run on the default login
            ctx.fail("%s is a %s login; this adapter launches claude only" % (d["account"], d["provider"]), 2)
        return d["account"], _login_env(d)
    o = (d or [None])[0] if isinstance(d, list) else None
    if not o:
        ctx.fail("account %s: %s" % (acct, (r.stderr or r.stdout or "unknown").strip()[:300]), 2)
    if o.get("provider", "claude") != "claude":
        ctx.fail("%s is a %s login; this adapter launches claude only" % (acct, o["provider"]), 2)
    if o.get("denied"):
        ctx.fail("%s: %s" % (acct, o.get("why") or "%s is off it (tenancy or a scope)" % o["denied"]), 2)
    if not o.get("here"):
        ctx.fail("%s's login is not on this Mac (%s): account check says what is owed" % (acct, o.get("why") or o.get("home")), 2)
    return acct, _login_env(o)


def _login_env(o):
    """A pick's or limits row's env; a token login's CLAUDE_CODE_OAUTH_TOKEN is marked by its file (account's
    `token_file`, never the token), so _login_terminal starts it through `account run`, which reads the file."""
    env = dict(o.get("env") or {})
    if o.get("token_file"):
        env["CLAUDE_CODE_OAUTH_TOKEN"] = o["token_file"]
    return env


def _launcher(req):
    """Capture the caller before choosing a native start or a terminal carrying its environment."""
    try:
        import common
    except ImportError:
        return ""
    helper = getattr(common, "session_launch_env", None)
    return helper(os.environ, launcher=req.get("launcher")).get("SESSIONPIPE_LAUNCHED_BY", "") if helper else ""


def _selected_claude_env(ctx):
    """The environment of the login Orca's native Claude start would select on this host, or None where it does not
    read (the caller then leaves the start to Orca). {} for the default dir: Claude Code finds that login only with
    CLAUDE_CONFIG_DIR unset (lighthouse's bin/account), and _login_terminal unsets it for an empty environment."""
    res, err = _call(ctx, ["account", "list"])
    state = res.get("claude") if not err and isinstance(res, dict) else None
    if not isinstance(state, dict):
        return None
    runtime = state.get("activeAccountIdsByRuntime") or {}
    selected = runtime.get("host", state.get("activeAccountId"))
    default = os.path.join(os.path.expanduser("~"), ".claude")
    home = state.get("systemDefaultHome") or default
    if selected:
        row = next((r for r in state.get("accounts") or [] if r.get("id") == selected), {})
        home = home if row.get("runsOnSystemDefault") else row.get("home")
    if not isinstance(home, str) or not os.path.isabs(home) or any(c in home for c in "\0\r\n"):
        return None
    return {} if os.path.realpath(home) == os.path.realpath(default) else {"CLAUDE_CONFIG_DIR": home}


# an ok:false that still proves nothing: Orca's CLI gave up on its runtime, or lost it, after sending the request;
# `runtime_error` too, its code for any error with none of its own: a handler can throw once the terminal is open
UNKNOWN_OUTCOME = re.compile(r"time[ds]?[ _-]?out|runtime_|connect|closed|lost|abort", re.I)


def _outcome_unknown(err, where, name):
    """Whether Orca's refusal ERR of a terminal leaves open that one was made. Judged on Orca's own words: a path, or the
    worktree's selector, folder or title quoted in them (`reconnect-retry`), says nothing of the outcome. A name that is
    one plain word stays in, as it could be Orca's: the answer then errs to unknown, which starts nothing twice."""
    text, place = re.sub(r"\S*/\S*", " ", str(err)), where.partition(":")[2]
    for own in sorted({where, place, os.path.basename(place), name}, key=len, reverse=True):
        if own and not own.isalpha():
            text = text.replace(own, " ")
    return bool(UNKNOWN_OUTCOME.search(text))


def _custom_claude():
    """What in Orca's settings makes its own Claude launch more than `claude` on the selected login, or None: a saved
    Claude Command (lighthouse's orca-claude picks the repo's login), default args or environment, full-access chat
    workers. A terminal of ours would drop it, and never repeats it: a bypass flag is Orca's to pass, not ours."""
    d, where = orca_settings()
    if d is None:
        return "Orca's settings did not read (%s)" % where

    def of(key):
        v = d.get(key)
        return v.get("claude") if isinstance(v, dict) else None
    for key in ("agentCmdOverrides", "agentDefaultArgs", "agentDefaultEnv"):
        if of(key):
            return "Orca's settings.%s.claude is set" % key
    if "full-access" in (d.get("nativeChatPermissionMode"), of("agentNativeChatPermissionModes")):
        return "Orca's chat workers run full-access"
    return None


def _native_timeout(began):
    """Seconds for Orca's own worker-start: NATIVE_START less what a terminal tried first since BEGAN took, so a start or
    a retry stays inside the one time its caller gives it (helm's ORCA_RETRY_TIMEOUT). Never under 30, which LAST_TRY leaves.
    A retry's reads of Orca before BEGAN are outside it: an Orca slow on every call can still outlast helm."""
    return max(30, NATIVE_START - (time.monotonic() - began))


def _lineage_start(ctx, args, where, name, req, began):
    """worker-start of ARGS(terminal) in a terminal opened only to carry REQ's launcher: (result, error, terminal), all
    None where that road does not start (Orca's own Claude launch is customised, the login does not read, Orca refuses
    the terminal, or no claude reports from it). The caller then takes Orca's own start with no launcher: optional metadata never stops a start. A create whose
    outcome is unknown (a timeout, an answer that does not read or names no handle) may have opened one: an error, and a
    mark on the worktree (_unseen)."""
    why = _custom_claude()
    env = None if why else _selected_claude_env(ctx)
    why = why or "its selected Claude login does not read"
    if env is not None:
        made, err = _call(ctx, _terminal_args(ctx, where, name, env, req), timeout=60)
        own = _first(made or {}, "terminal.handle", "handle")
        if own:
            _own(add=own)
            res, err = _start_on(ctx, args(own), until=began + LAST_TRY)
            if not err or "agent_unconfigured" not in err:   # any other error may have made a Dispatch: never started twice
                return res, err, own
            left = _close_failed(ctx, own, where, name)
            if left:   # its claude may start late: never two in one worktree
                return None, err + left, None
            why = err
        elif isinstance(err, Unsent) or isinstance(err, Refused) and not _outcome_unknown(err, where, name):
            why = err
        else:   # a claude may run there: never two in one worktree
            return None, "%s; %s" % (err or "orca terminal create returned no handle: %s" % json.dumps(made)[:300],
                                     _unseen(where, name)), None
    print("%s: %s: Orca's own start, with no launcher recorded" % (HARNESS, why), file=sys.stderr)
    return None, None, None


def _login_terminal(ctx, where, name, env, req, label=None):
    """The handle of a terminal of ours made by _terminal_args; one Orca does not open is a failure."""
    res = _must(ctx, _terminal_args(ctx, where, name, env, req, label), timeout=60) or {}
    h = _first(res, "terminal.handle", "handle")
    if not h:
        ctx.fail("orca terminal create returned no handle: %s" % json.dumps(res)[:300], 1)
    _own(add=h)
    return h


def _terminal_args(ctx, where, name, env, req, label=None):
    """`terminal create`'s words for a terminal in the worktree running `claude` on that login's own dir: Orca
    has no login per worker (F6) and selects a Claude account only from its app (P7), but a worker may be a
    terminal we start (`worker-start --terminal`, probed 2026-10-16: the worker's process had the
    env our command gave it). --model and --effort go on our command line: Orca refuses them
    beside --terminal. The default dir runs here too, with CLAUDE_CONFIG_DIR unset: Orca's own
    launch takes the account selected in its app (its `claude-profiles/selected-host` pointer,
    review 2026-10-16), which may not be the primary login. A token login (`CLAUDE_CODE_OAUTH_TOKEN`)
    execs through `account run <label>` so the raw secret never sits on `orca terminal create`."""
    try:
        import common
    except ImportError:
        common = None   # a standalone adapter without the core can clear lineage but cannot validate a launcher
    caller_ids = _caller_keys(common)
    drop = caller_ids + (
        "CLAUDECODE", "REGATTA_BUILD_AGENT", "DISPATCH_LAUNCHED_BY", "SESSIONPIPE_LAUNCHED_BY")
    launcher = common.session_launch_env(os.environ, launcher=req.get("launcher")).get("SESSIONPIPE_LAUNCHED_BY") if getattr(common, "session_launch_env", None) else None
    lineage = ["SESSIONPIPE_LAUNCHED_BY=" + launcher] if launcher else []
    env = {k: v for k, v in env.items() if k not in drop}
    prefix = ["env", "-u", "CLAUDE_CODE_OAUTH_TOKEN"]
    for key in drop:
        prefix += ["-u", key]
    model_args = (["--model", req["model"]] + (["--effort", req["effort"]] if req.get("effort") else [])) if req.get("model") else []
    if "CLAUDE_CODE_OAUTH_TOKEN" in env:
        if not label:
            ctx.fail("a token login starts only through `account run <label>`, and this one has no label", 2)
        cmd = prefix + lineage + [sys.executable, _account_tool(ctx), "run", label] + model_args
    else:
        cmd = prefix + ([] if env else ["-u", "CLAUDE_CONFIG_DIR"]) + ["%s=%s" % kv for kv in sorted(env.items())] + lineage + ["claude"] + model_args
    return ["terminal", "create", "--worktree", where, "--title", name, "--command", " ".join(shlex.quote(c) for c in cmd)]


def _own(add=None, drop=None):
    """The agent terminals this adapter started (OWN_FILE): stop closes those and no other — Orca
    marks any terminal it did not make `external`, a shell of the owner's handed to a worker included."""
    path = _own_path()
    try:
        cur = json.load(open(path))
        cur = cur if isinstance(cur, list) else []
    except (OSError, ValueError):
        cur = []
    if add is None and drop is None:
        return cur
    cur = [h for h in cur if h != drop] + ([add] if add and add not in cur else [])
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = "%s.%d.tmp" % (path, os.getpid())
        with open(tmp, "w") as f:
            json.dump(cur[-200:], f)
        os.replace(tmp, path)
    except OSError:
        pass
    return cur


def foreign_terminal(native):
    """A worker in a terminal Orca did not launch: run()'s own on a picked login (_login_terminal), or
    a shell handed to it. Orca marks it `external` for good (its ownership column; a release of it is
    `retained`, docs/record/orca-accounts-2026-10-16.md P2), while _own() forgets a handle once stop closes it.
    Its claude outlives the Dispatch, and its login is not in Orca's record: a plain worker-start
    would run on the login Orca holds (/finish review of B8 on main's orca-accounts, 2026-10-16).
    Not one opened only to carry its launcher (_lineage): that one runs on Orca's selected login, and
    retry() closes its terminal first."""
    native = native or {}
    if native.get("lineage"):
        return False
    return native.get("ownership") == "external" or bool(native.get("terminal") and native["terminal"] in _own())


def _close_own(ctx, h):
    _, err = _call(ctx, ["terminal", "close", "--terminal", h], timeout=30)
    if not err:
        _own(drop=h)
    return err


def _close_failed(ctx, h, where, title):
    """The terminal H of ours closed after a start in WHERE that failed: "", or, where it does not close, the words the
    error ends in, with the worktree marked (_unseen), as its agent may still run."""
    err = _close_own(ctx, h)
    return "; " + _unseen(where, title, "terminal %s, which did not close (%s)" % (h, err)) if err else ""


def _start_on(ctx, args, until=None):
    """worker-start --terminal once Orca knows the agent there. Orca learns it from the agent's own
    hook events, so the first tries are refused `agent_unconfigured` (probe 2026-10-16); a refused
    start creates nothing, and the wait is bounded. A claude held at the folder-trust dialog never
    reports: said as such. UNTIL (time.monotonic) ends the wait sooner, for a caller with a start of its own to fall to."""
    began = time.monotonic()
    end = min(began + START_WAIT, until or began + START_WAIT)
    while True:
        res, err = _call(ctx, args, timeout=60)
        if not err or "agent_unconfigured" not in err or time.monotonic() >= end:
            break
        time.sleep(3)
    if err and "agent_unconfigured" in err:
        term = args[args.index("--terminal") + 1]
        scr, _ = _call(ctx, ["terminal", "read", "--terminal", term, "--screen"], timeout=30)
        if "trust this folder" in json.dumps(scr or {}):
            err = ("the claude in %s waits at the folder-trust dialog: that login has not trusted the repo "
                   "(CLAUDE_CONFIG_DIR=<its dir> bin/trust-projects; agent_unconfigured)" % term)
        else:
            err = "no Claude Code reached Orca in %s within %ds: %s" % (term, time.monotonic() - began, err)
    return res, err


def _must(ctx, args, timeout=60, code=1):
    res, err = _call(ctx, args, timeout)
    if err:
        ctx.fail(err, code)
    return res


def _first(d, *paths):
    """The first value found along dotted PATHS in D (Orca's optional fields: absent is None)."""
    for p in paths:
        cur = d
        for k in p.split("."):
            cur = cur.get(k) if isinstance(cur, dict) else None
            if cur is None:
                break
        if cur is not None:
            return cur
    return None


def _ms(v):
    """Epoch seconds from Orca's times: epoch milliseconds, or an ISO string (run-list's)."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v / 1000.0 if v > 1e11 else float(v)
    if isinstance(v, str) and v:
        import calendar
        try:
            return float(calendar.timegm(time.strptime(v[:19].replace(" ", "T"), "%Y-%m-%dT%H:%M:%S")))
        except ValueError:
            return None
    return None


def _git(cwd, *argv):
    try:
        r = subprocess.run(["git", "-C", cwd] + list(argv), capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


# ---- the mapping ---------------------------------------------------------------------------

# The fields, as Orca 1.4.225 printed them for a live claude worker (2026-10-14):
#   worker-list row  dispatchId, taskId, runId, workerState (ready), dispatchStatus (dispatched),
#                    agentTerminalHandle (structworker_… for a chat worker), terminalState (active),
#                    resource.{worktreeId, releaseState}, projection.{stage.{worker, dispatch, detail,
#                    activity}, outcome (in_progress), liveness.{verdict, reason}, attention, nextAction}
#   worker-show      dispatch.{status, terminationReason, createdAt "YYYY-MM-DD HH:MM:SS" UTC,
#                    completedAt}, worker.{updatedAt, startOptions.agent, startOptions.launch.effective
#                    .{model, effort}}, observation.{status, agentWait — absent: Orca never looked}
# A chat worker read `unverifiable` (missing_status) with no agentWait while its claude sat at a
# permission prompt; Claude Code's own registry said `waiting: permission prompt` for the same
# session. So a live worker's state is its agent's own, read by that harness's adapter (_inner),
# and Orca's word decides only what Orca alone knows: settled, stopped, released, exited.
_INNER = {"claude": "claude-code", "codex": "codex"}


def _keep_lineage(did, row):
    """_lineage's write for a worker that just started, said where it did not hold: retry() reads such a worker as one on
    a picked login and refuses it."""
    _lineage(did, row)
    if not _lineage(did):
        print("%s: %s could not be written, so `harness retry` will refuse worker %s" % (HARNESS, _lineage_file(did), did),
              file=sys.stderr)


def _state(row, show=None, inner=None):
    """(state, attention) of one worker: Orca's settlement first, then Orca's agentWait, then the
    agent's own session (inner), then Orca's liveness verdict."""
    show = show or {}
    proj = row.get("projection") or _first(show, "projection") or {}
    disp = str(row.get("dispatchStatus") or _first(show, "dispatch.status") or "").lower()
    outcome = str(proj.get("outcome") or "").lower()
    worker = str(row.get("workerState") or _first(proj, "stage.worker") or "").lower()
    why = str(_first(show, "dispatch.terminationReason") or _first(show, "dispatch.lastFailure") or "").lower()
    verdict = str(_first(proj, "liveness.verdict") or "").lower()
    wait = _first(show, "observation.agentWait")
    if outcome == "succeeded" or disp in ("completed", "succeeded"):
        return "completed", None
    # a worker-stop leaves dispatch failed, outcome failed, worker stopped, liveness exited with
    # source worker_stop, lastFailure stopped (2026-10-14): a stop asked for is canceled, not failed
    if disp in ("stopped", "canceled", "cancelled", "abandoned") or worker == "stopped" or "stop" in why \
            or _first(proj, "liveness.source") == "worker_stop":
        return "canceled", None
    # D2-B (the owner, 2026-10-15): a live session of the worker's own agent outranks Orca's liveness
    # and a `failed` Orca recorded — only completion and a stop asked for are Orca's alone
    live_inner = bool(inner) and inner.get("state") not in _FINAL + (None,)
    # …except an idle claude in a terminal Orca did not launch: it stays after its Dispatch ends
    # (foreign_terminal), so idle there says nothing of the worker
    # — bar a worker in a terminal opened only to carry its launcher (_lineage), while its Dispatch is live: that one
    # is Orca's worker in all but the terminal, and send() types only into an idle one
    ended = outcome == "failed" or disp in ("failed", "circuit_broken") or worker == "failed" or verdict == "exited"
    if live_inner and inner.get("state") == "idle" and _first(row, "resource.ownershipState") == "external" \
            and (ended or not (_lineage(_row_id(row)) or {}).get("launcher")):
        live_inner = False
    if (outcome == "failed" or disp in ("failed", "circuit_broken") or worker == "failed") and not live_inner:
        return "failed", None
    if isinstance(wait, dict) and wait:
        low = json.dumps(wait).lower()
        kind = "permission" if any(w in low for w in ("permission", "trust", "approv")) else "question"
        return "input-required", {"kind": kind, "message": wait.get("prompt") or wait.get("text") or wait.get("evidence"),
                                  "since": _ms(wait.get("since") or wait.get("observedAt"))}
    if live_inner:
        return inner["state"], inner.get("attention")
    if verdict == "exited":
        return "failed", None   # proven gone with no settlement: no worker_done came
    if worker in ("pending", "starting", "launching", "created"):
        return "submitted", None
    return "working", None   # live, or unverifiable: absence is never a verdict (module docstring)


def _row_id(row):
    return _first(row, "dispatchId", "dispatch.id", "id")


def _wt_path(row, show=None):
    wid = _first(row, "resource.worktreeId", "projection.workspace.id") or _first(show or {}, "worker.worktreeId")
    return wid.split("::", 1)[1] if isinstance(wid, str) and "::" in wid else None


def _inner_index(ctx):
    """{(agent, realpath of cwd): that harness's live record} — one per directory; two sessions in
    one worktree are not guessed between (neither is used)."""
    out, seen = {}, set()
    for agent, name in _INNER.items():
        mod = ctx.adapter(name) if ctx is not None and hasattr(ctx, "adapter") else None
        if mod is None:
            continue
        try:
            recs = mod.sessions(ctx)
        except Exception as e:   # noqa: BLE001 — the other harness's failure only loses the join
            ctx.warn("%s: %s's sessions unread: %s" % (HARNESS, name, e))
            continue
        for r in recs:
            key = (agent, os.path.realpath(r.get("cwd") or "/nonexistent"))
            if key in seen:
                out.pop(key, None)
                continue
            seen.add(key)
            out[key] = r
    return out


def _record(ctx, row, show=None, inner_index=None):
    show = show or {}
    path = _wt_path(row, show)
    agent = _first(show, "worker.startOptions.agent", "worker.startOptions.launch.effective.agent")
    if inner_index is None:
        inner_index = {}
    inner = None
    for a in ([agent] if agent else list(_INNER)):
        inner = inner_index.get((a, os.path.realpath(path or "/nonexistent")))
        if inner:
            agent = agent or a
            break
    state, att = _state(row, show, inner)
    branch = _git(path, "symbolic-ref", "--short", "-q", "HEAD") if path and os.path.isdir(path) else None
    proj = row.get("projection") or {}
    eff = _first(show, "worker.startOptions.launch.effective") or {}
    term = row.get("agentTerminalHandle") or _first(show, "worker.agentTerminalHandle")
    native = {"run": row.get("runId"), "task": row.get("taskId"), "worker_state": row.get("workerState"),
              "dispatch_status": row.get("dispatchStatus"), "outcome": proj.get("outcome"),
              "stage": _first(proj, "stage.detail"), "liveness": _first(proj, "liveness.verdict"),
              "liveness_reason": _first(proj, "liveness.reason"), "terminal_state": row.get("terminalState"),
              "release_state": _first(row, "resource.releaseState"), "terminal": term, "agent": agent,
              "ownership": _first(row, "resource.ownershipState"),
              "agent_session": (inner or {}).get("session_id"),
              "next_action": " ".join(_first(proj, "nextAction.argv") or []) or None,
              "worktree_id": _first(row, "resource.worktreeId", "projection.workspace.id"),
              "lineage": (_lineage(_row_id(row)) or {}).get("launcher")}
    if state in _FINAL:
        native["end_reason"] = (_first(show, "dispatch.terminationReason") or _first(show, "dispatch.lastFailure")
                                or _first(proj, "stage.detail"))
        native["ended_at"] = _ms(_first(show, "dispatch.completedAt"))
    tail = (branch or "").rsplit("/", 1)[-1] or None
    return {"harness": HARNESS, "account": None, "session_id": _row_id(row), "machine": ctx.machine if ctx else None,
            "cwd": path, "branch": branch, "pid": (inner or {}).get("pid"),
            "started_at": _ms(_first(show, "dispatch.createdAt")) or (inner or {}).get("started_at"),
            "updated_at": _ms(_first(show, "worker.updatedAt")) or (inner or {}).get("updated_at"),
            "state": state, "attention": att,
            "model": eff.get("model") or (inner or {}).get("model"), "effort": eff.get("effort") or (inner or {}).get("effort"),
            "title": tail, "attach": "Orca app, worker %s" % _row_id(row) if state not in _FINAL else None,
            "native": {k: v for k, v in native.items() if v is not None}}


def _workers(ctx, run=None):
    """Every worker row Orca holds (all Runs unless RUN), following its pages; [] with no Orca.
    `--include-remote` adds the rows of a paired worker server (wharf-on-orca S3: a worker started
    `--on` a host is otherwise missing here and reads `unverifiable`); with no environment paired
    it lists the same rows (probed 2026-10-18, Orca 1.4.227)."""
    if not _bin() or not _app_up():
        return []
    out, cursor = [], None
    for _ in range(10):
        args = ["orchestration", "worker-list", "--include-remote", "--limit", "100"] + (["--run", run] if run else []) + (["--cursor", cursor] if cursor else [])
        res, err = _call(ctx, args)
        if err:
            if ctx is not None:
                ctx.warn("%s: %s" % (HARNESS, err))
            return out
        out.extend(r for r in (res or {}).get("workers") or [] if isinstance(r, dict))
        page = (res or {}).get("page") or {}
        cursor = page.get("nextCursor")
        if not page.get("hasMore") or not cursor:
            return out
    return out


def _show(ctx, did):
    res, err = _call(ctx, ["orchestration", "worker-show", "--dispatch", did])
    return res if isinstance(res, dict) else {}


# ---- the verbs -----------------------------------------------------------------------------

def _over(row):
    """Orca's own word that a worker is history: settled, or its terminal released."""
    return _state(row)[0] in _FINAL or row.get("terminalState") == "released"


def sessions(ctx):
    """V4: every worker that is not over. Orca's list is every Dispatch this runtime ever recorded,
    newest first, so the settled and released ones are dropped before anything else is read.
    With ctx.unsettled (`harness list --unsettled`, bin/stalls.py's read) the Dispatches that ended
    without completing — failed or canceled, released or not — stay in: a worker that exited with
    no worker_done is `failed` here (_state), and only the newest attempt of a Task tells whether
    someone retried or stopped it, which is the caller's to judge (orchestration B8)."""
    keep = getattr(ctx, "unsettled", False)
    rows = _workers(ctx)
    if not rows:
        return []
    idx = _inner_index(ctx)
    # a row Orca settled `failed` whose claude is still live stays in: _state() puts the session first
    alive = {os.path.realpath(r.get("cwd") or "/nonexistent") for r in idx.values()}
    rows = [r for r in rows if not _over(r) or (keep and _state(r)[0] != "completed")
            or (_state(r)[0] == "failed" and os.path.realpath(_wt_path(r) or "/nonexistent") in alive)]
    return [rec for rec in (_record(ctx, r, None, idx) for r in rows)
            if rec["state"] not in _FINAL or (keep and rec["state"] != "completed")]


# ---- what the tick reads beside the workers (bin/stalls.py, orchestration B8) ----------------
# Shapes: task-list rows as P3 printed them on 2026-10-15 (id, run_id, task_title, display_name,
# status, deps as a JSON string, created_at / completed_at "YYYY-MM-DD HH:MM:SS" UTC); check's
# message rows were not probed — the readers take the fields under every name Orca's guides use.

def tasks(ctx, run, ready=False):
    """[task row] of RUN (`task-list --run R [--ready]`), or None when Orca did not answer."""
    if not _bin() or not _app_up():
        return None
    res, err = _call(ctx, ["orchestration", "task-list", "--run", run] + (["--ready"] if ready else []))
    if err:
        if ctx is not None:
            ctx.warn("%s: %s" % (HARNESS, err))
        return None
    rows = (res or {}).get("tasks") if isinstance(res, dict) else res
    out = []
    for t in rows or []:
        if not isinstance(t, dict):
            continue
        deps = t.get("deps")
        if isinstance(deps, str):
            try:
                deps = json.loads(deps or "[]")
            except ValueError:
                deps = []
        out.append(dict(t, deps=deps if isinstance(deps, list) else [],
                        created=_ms(t.get("created_at") or t.get("createdAt")),
                        completed=_ms(t.get("completed_at") or t.get("completedAt"))))
    return out


def coordinator(ctx, run):
    """The Run's coordinator terminal handle (run-show), or None."""
    res, _ = _call(ctx, ["orchestration", "run-show", "--id", run])
    return _first(res or {}, "run.coordinator_handle", "run.coordinatorHandle")


def times(ctx, did):
    """{"started", "updated", "ended", "reason"} of one Dispatch from worker-show: a list row carries
    no time, and its termination reason (a worker_done's failure, a stop) only worker-show has."""
    show = _show(ctx, did)
    return {"started": _ms(_first(show, "dispatch.createdAt")), "updated": _ms(_first(show, "worker.updatedAt")),
            "ended": _ms(_first(show, "dispatch.completedAt")),
            "reason": _first(show, "dispatch.terminationReason", "dispatch.lastFailure")}


def questions(ctx, run, coord):
    """[{"id", "dispatch", "text", "since"}] of RUN's unread `question` messages, read with `check
    --peek` — never a consuming check, which a script must not make (Orca replays the batch until
    --ack, design Q2) — or None when Orca did not answer."""
    res, err = _call(ctx, ["orchestration", "check", "--terminal", coord, "--run", run, "--peek", "--types", "question"])
    if err:
        if ctx is not None:
            ctx.warn("%s: %s" % (HARNESS, err))
        return None
    rows = _first(res or {}, "messages", "delivery.messages", "rows") if isinstance(res, dict) else res
    out = []
    for m in rows or []:
        if not isinstance(m, dict) or str(m.get("type") or "question") != "question":
            continue
        # Orca's rows are its `messages` table (1.4.225 source, read 2026-10-16): the sender is
        # from_handle, `dispatch:<id>` for a worker; payload is a JSON string
        payload = m.get("payload")
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except ValueError:
                payload = None
        sender = str(m.get("from_handle") or m.get("fromHandle") or "")
        did = sender[len("dispatch:"):] if sender.startswith("dispatch:") else None
        did = did or _first(payload if isinstance(payload, dict) else {}, "dispatchId", "dispatch_id")
        text = _first(m, "body", "subject") or _first(payload if isinstance(payload, dict) else {}, "question") or ""
        out.append({"id": _first(m, "id", "message_id", "messageId"), "dispatch": did,
                    "handle": sender or None, "text": text if isinstance(text, str) else json.dumps(text),
                    "since": _ms(_first(m, "created_at", "createdAt"))})
    return [q for q in out if q["id"]]


def _matches(ref, rec):
    sid = rec.get("session_id") or ""
    if sid == ref or (len(ref) >= 6 and sid.startswith(ref)):
        return True
    names = (rec.get("title"), rec.get("branch"), (rec.get("branch") or "").rsplit("/", 1)[-1],
             re.sub(r"^\d{4}-\d{2}-\d{2}-", "", (rec.get("branch") or "").rsplit("/", 1)[-1]))
    return ref in names


def candidates(ctx, ref):
    """V3: the workers REF may mean — a dispatch id or a prefix of 6+, the task title, the branch,
    its last part or its topic — each read again with worker-show for the wait a list leaves out."""
    hits = [row for row in _workers(ctx) if ref and _matches(ref, _record(ctx, row))]
    idx = _inner_index(ctx) if any(not _over(r) for r in hits) else {}
    return [_record(ctx, row, _show(ctx, _row_id(row)) if _row_id(row) else None, idx) for row in hits]


def _one(ctx, did, run=None):
    """One dispatch's record, read fresh: its row, worker-show, and its agent's own session."""
    rows = [r for r in _workers(ctx, run) if _row_id(r) == did]
    if not rows:
        return None
    return _record(ctx, rows[0], _show(ctx, did), _inner_index(ctx))


def _last_text(ctx, did):
    """The worker's last assistant text, from worker-read (its transcript when Orca has one)."""
    res, _ = _call(ctx, ["orchestration", "worker-read", "--dispatch", did, "--limit", "40"])
    msgs = _first(res or {}, "transcript.messages") or []
    for m in reversed(msgs if isinstance(msgs, list) else []):
        if isinstance(m, dict) and m.get("role") == "assistant":
            said = "\n".join(b.get("text") or "" for b in m.get("blocks") or [] if isinstance(b, dict) and b.get("type") == "text").strip()
            if said:
                return said[-4000:]
    tail = _first(res or {}, "terminal.tail", "tail", "text")
    return tail[-4000:] if isinstance(tail, str) and tail else None


def _repo_id(ctx, repo):
    real = os.path.realpath(repo)
    res = _must(ctx, ["repo", "list"]) or {}
    for r in res.get("repos") or []:
        if os.path.realpath(r.get("path") or "") == real:
            return r["id"]
    got = _must(ctx, ["repo", "add", "--path", real]) or {}
    rid = _first(got, "repo.id", "id")
    if not rid:
        ctx.fail("orca repo add %s returned no id: %s" % (real, json.dumps(got)[:300]), 1)
    return rid


def _model_args(model, effort):
    return (["--model", model] + (["--effort", effort] if effort else [])) if model else []


def start(ctx, req, where, run_id, coord, login, task=None, title=None, term_title=None, on=None):
    """worker-start in an existing Run, the one start bin/harness run and bin/wharf (B7) share:
    on a picked login in a terminal of ours (_login_terminal), else Orca's own launch of --agent
    with --model/--effort; on an existing Task (--task, wharf's compiled block) or a new one (--spec
    and --task-title, harness run's). WHERE is Orca's worktree selector (`id:<wt>`, or `path:<p>`
    for a worktree made our way, B6a's pick A). Returns (dispatch id, the start's result, own
    terminal or None), or (None, why, None) when Orca refused or failed — nothing of ours is left:
    a terminal we opened is closed, and one that may have opened unseen (_lineage_start) is named in WHY. A ship's first start pins it to its login (`account ships --pin`).
    ON names a paired Orca environment (`worker-start --on`; the Run stays here): Orca's own launch
    only, as a terminal of ours is a terminal on this Mac (so that worker's launcher is not recorded), and
    WHERE must be a selector valid there (Orca refuses `current` and `new-child` remotely)."""
    agent = req.get("agent") or "claude"
    label, env = login
    if agent == "claude" and not on:
        req = dict(req, launcher=_launcher(req))
    if agent != "claude":
        why = bypass_refusal(agent)
        if why:
            return None, why, None
        if on:
            return None, ("a %s worker on another Orca host (--on %s) is Orca's own launch there, with that host's "
                          "default args: no fence of ours reaches it" % (agent, on)), None

    def args(own):
        return ["orchestration", "worker-start"] + (["--task", task] if task else ["--spec", req["prompt"]]) \
            + (["--on", on] if on else []) + ["--worktree", where] + (["--terminal", own] if own else ["--agent", agent]) \
            + ["--run", run_id, "--from", coord] + ([] if task else ["--task-title", title])

    name, own, res, err, began = term_title or title or "worker", None, None, None, time.monotonic()
    held = None if on else _unseen(where)
    if held:
        return None, held, None
    if agent == "codex":
        own = _codex_terminal(ctx, where, where[len("path:"):] if where.startswith("path:") else req.get("cwd"), name, req)
        res, err = _start_on(ctx, args(own))
    elif label and not on:
        own = _login_terminal(ctx, where, name, env, req, label=label)
        res, err = _start_on(ctx, args(own))
    elif req.get("launcher") and not on:
        res, err, own = _lineage_start(ctx, args, where, name, req, began)
    if not own and not err:
        res, err = _call(ctx, args(None) + _model_args(req.get("model"), req.get("effort")), timeout=_native_timeout(began))
    did = None if err else _first(res or {}, "dispatch.id", "dispatchId", "worker.dispatchId", "id")
    if not did:
        left = _close_failed(ctx, own, where, name) if own else ""
        return None, (err or "orca worker-start returned no dispatch id: %s" % json.dumps(res)[:400]) + left, None
    if agent != "claude":
        row = {"dispatch": did, "run": run_id, "agent": agent, "started": time.time()}
        row.update({k: v for k, v in (req.get("_codex_login") or {}).items() if v})   # the login _hail_fence judges
        _ledger(add=row)   # counted by the run cap
        getattr(ctx, "registered", lambda: None)()   # the ledger counts it now: harness's own-cap reservation goes
    elif own and not label:
        _keep_lineage(did, {"launcher": req["launcher"], "terminal": own, "model": req.get("model"), "effort": req.get("effort")})
    if label and not on and req.get("ship") and req.get("account") == "auto":  # the ship stays on this login from now on
        tool = _account_tool(ctx)
        try:
            subprocess.run([tool, "ships", "--pin", req["ship"], label], capture_output=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired):
            pass
    return did, res, own


def _host_word(repo, machine):
    """(MACHINE as a branch of REPO may carry it, None) by the core's own_word, as two hosts may give one topic on one
    day; or (None, why) where the scope registry does not read. MACHINE itself with no core."""
    try:
        import common
    except ImportError:
        return machine, None
    try:
        return common.own_word(repo, machine), None
    except common.HostWordError as e:
        return None, str(e)


def run(ctx, req):
    """V1 (module docstring, in order). The worktree is Orca's; the branch is Atlas's name for it."""
    agent = req.get("agent") or "claude"
    if agent not in AGENTS:
        ctx.fail("--agent takes %s (got %r)" % (" or ".join(AGENTS), agent), 2)
    if req.get("effort") and not req.get("model"):
        ctx.fail("Orca takes --effort only with --model (its worker-start rule)", 2)
    if req.get("branch") or req.get("on"):
        ctx.fail("orca run makes its own worktree: --name TOPIC and --repo, not --branch or --on", 2)
    topic = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", re.sub(r"[^A-Za-z0-9-]+", "-", req.get("name") or "").strip("-").lower())
    if not topic or not req.get("prompt"):
        ctx.fail("orca run needs --name TOPIC and --prompt", 2)
    if _linux() and not _bin():
        # its own words on Linux: a server may be up with its CLI off this PATH (a Mac's words stay as they were)
        ctx.fail("no orca CLI here (HARNESS_ORCA, orca-ide on PATH)", 2)
    if not _bin() or not _app_up():
        ctx.fail("Orca is not running here (%s)" % not_running_hint("run", ctx.machine), 2)
    name = "%s-%s" % (req.get("date") or time.strftime("%Y-%m-%d"), topic)
    repo = req["repo"]
    word, why = _host_word(repo, ctx.machine)
    if why:
        ctx.fail(why, 2)
    want = "claude/%s/%s" % (word, name)
    login = _login(ctx, req, agent)   # before anything is made: a refusal leaves nothing behind (no pin either)
    why = bypass_refusal(agent)       # and Orca's own bypass flags, for a non-Claude worker (start() asks again)
    if why:
        ctx.fail(why, 2)
    if _git(repo, "show-ref", "--verify", "--quiet", "refs/heads/" + want) is not None:
        ctx.fail("%s already exists in %s: one branch per run — pick another --name" % (want, repo), 2)
    rid = _repo_id(ctx, repo)
    made = _must(ctx, ["worktree", "create", "--name", name, "--repo", rid, "--no-parent"], timeout=120) or {}
    wt = made.get("worktree") or {}
    path, wid = wt.get("path"), wt.get("id")
    if not path or not wid:
        ctx.fail("orca worktree create returned no worktree: %s" % json.dumps(made)[:300], 1)
    got = _git(path, "symbolic-ref", "--short", "-q", "HEAD")
    renamed = None
    if got != want:
        if _git(path, "branch", "-m", got or "HEAD", want) is None or _git(path, "symbolic-ref", "--short", "-q", "HEAD") != want:
            ctx.fail("Orca named the branch %s and it could not be renamed to %s; no agent started (worktree %s is left)"
                     % (got, want, path), 1)
        renamed = got
    terms = _must(ctx, ["terminal", "list", "--worktree", "id:" + wid]) or {}
    shells = [t for t in terms.get("terminals") or [] if isinstance(t, dict) and t.get("handle")]
    if not shells:
        ctx.fail("Orca opened no terminal in %s to coordinate from; no agent started" % path, 1)
    shell = shells[0]["handle"]
    runr = _must(ctx, ["orchestration", "run-create", "--objective", "%s (bin/harness run)" % want, "--from", shell]) or {}
    run_id = _first(runr, "run.id", "id", "runId")
    if not run_id:
        ctx.fail("orca run-create returned no run id: %s" % json.dumps(runr)[:300], 1)
    did, res, own = start(ctx, dict(req, cwd=path), "id:" + wid, run_id, shell, login, title=want, term_title=name)
    if not did:
        ctx.fail("%s (worktree %s, branch %s, run %s are left)" % (res, path, want, run_id), 1)
    label = login[0]
    rec = _one(ctx, did, run_id) or {"harness": HARNESS, "account": None, "session_id": did, "machine": ctx.machine,
                                     "cwd": path, "branch": want, "pid": None, "started_at": None, "updated_at": None,
                                     "state": "submitted", "attention": None, "model": None, "effort": None,
                                     "title": name, "attach": None, "native": {}}
    rec["account"] = label or rec.get("account")
    rec["native"].update({"orca_run": run_id, "coordinator": shell, "worktree_id": wid, "agent": agent,
                          "renamed_from": renamed, "own_terminal": own,
                          "start": _first(res or {}, "stage", "worker.stage", "status")})
    rec["native"] = {k: v for k, v in rec["native"].items() if v is not None}
    return rec


def resume(ctx, rec, req):
    """V2: the next turn, by the way Orca takes it. A terminal worker (`term_…`): typed into its
    terminal, `terminal send --enter`. A chat worker (`structworker_…`, Orca's default for new agent
    tabs): `terminal send` refuses it (terminal_unsupported_for_agent_session, 2026-10-14, whose
    message names the route), so `orchestration send --to dispatch:<id>` from the Run's coordinator.
    No fork in Orca; a released worker has nothing left to take a turn: a fresh run then."""
    if req.get("fork"):
        ctx.fail("Orca has no fork: `harness run --harness orca` starts a fresh worker", 2)
    native, did = rec.get("native") or {}, rec.get("session_id")
    term = native.get("terminal")
    if not term or native.get("terminal_state") == "released":
        ctx.fail("%s has no terminal left (released): start a fresh run" % did, 2)
    if term.startswith("term_"):
        res = _must(ctx, ["terminal", "send", "--terminal", term, "--text", req["prompt"], "--enter", "--wait-submit", "10"], timeout=60)
        how = "terminal send: %s" % (_first(res or {}, "submission.state", "submission.status", "status") or "accepted")
    else:
        runr = _must(ctx, ["orchestration", "run-show", "--id", native.get("run") or ""]) or {}
        coord = _first(runr, "run.coordinator_handle")
        if not coord:
            ctx.fail("run %s names no coordinator to send from" % native.get("run"), 1)
        res = _must(ctx, ["orchestration", "send", "--to", "dispatch:" + did, "--from", coord, "--subject", "bin/harness resume",
                          "--body", req["prompt"], "--type", "dispatch"], timeout=60)
        how = "orchestration send: message %s" % (_first(res or {}, "message.id", "messageId", "id") or "queued")
    out = _one(ctx, did) or rec
    out["native"]["sent"] = how
    return out


def _retry_close(ctx, rec, row):
    """The failed worker's terminal (ROW, _lineage) closed before retry() starts another claude in its worktree: one
    that does not close, or that ROW does not name, refuses the retry unless its claude is proven gone. An Orca that
    no longer knows the handle (terminal_handle_stale) proves nothing: whether its handles outlive a restart that
    leaves the claude running was not probed. Only a close of ours that Orca took is recorded as one (`closed`)."""
    native, old = rec.get("native") or {}, row.get("terminal")
    if row.get("closed"):   # by stop(), or a retry whose start then failed: Orca knows that handle no more
        return
    err = _close_own(ctx, old) if old else "no terminal is recorded for it"
    gone = native.get("liveness") == "exited" or "process_exited" in " ".join(
        str(native.get(k) or "") for k in ("stage", "end_reason"))
    if not err:
        _lineage(rec.get("session_id"), dict(row, closed=True))
    elif not gone:
        ctx.fail("%s's terminal %s is not closed (%s) and its claude is not proven gone: close it in Orca and start a fresh run" % (
            rec.get("session_id"), old or "?", err), 2)


def retry(ctx, rec, req):
    """A fresh attempt at a failed Dispatch's Task, placement repeated (it is never inherited: the
    same worktree, agent, model and effort), from the Run's coordinator; the Task's spec is Orca's
    already. Which start, by Orca's own rules (1.4.225 source, read 2026-10-16): a worker's exit
    fails its Dispatch and puts the Task back to `ready`, which takes a plain `worker-start --task`;
    a `failed` or `blocked` Task takes `--retry-of <its latest settled Dispatch>`. Only a failed
    attempt — a live, completed or stopped one is refused (exit 2), as is a circuit-broken one:
    Orca's breaker fails the Task after three failures in a row and the tick's two retries stop
    before it (R4). bin/stalls_tick.py's S1 retry (B8). A worker in a terminal opened only to carry its
    launcher (_lineage) starts again in one, that terminal closed first: its claude may outlive the Dispatch."""
    native, did = rec.get("native") or {}, rec.get("session_id")
    if rec.get("state") != "failed":
        ctx.fail("%s is %s: only a failed attempt is retried" % (did, rec.get("state")), 2)
    if foreign_terminal(native):   # before the agent check: such a start names none
        ctx.fail("%s ran in a terminal Orca did not launch (a picked login): a retry would run on the login "
                 "Orca holds — start a fresh run with --account" % did, 2)
    task, run, wid = native.get("task"), native.get("run"), native.get("worktree_id")
    row = _lineage(did)
    agent = native.get("agent") or req.get("agent") or ("claude" if row else None)
    if agent and agent != "claude":
        # a retry is Orca's own launch, with Orca's default args: the fence goes only on a start of ours
        ctx.fail("%s is a %s worker: a retry would start it Orca's way, unfenced — start a fresh run "
                 "(harness run --runner orca --agent %s)" % (did, agent, agent), 2)
    if not (task and run and wid and agent):
        ctx.fail("%s names no task, run, worktree or agent to retry with: %s" % (
            did, json.dumps({k: native.get(k) for k in ("task", "run", "worktree_id", "agent")})), 1)
    if native.get("dispatch_status") == "circuit_broken":
        ctx.fail("%s is circuit-broken: Orca failed its Task after three failures in a row" % did, 2)
    tk = next((t for t in tasks(ctx, run) or [] if t.get("id") == task), None)
    if tk is None:
        ctx.fail("task %s of run %s is not in Orca's task-list" % (task, run), 1)
    if tk.get("status") == "ready":
        again = []                       # Orca reopened it after the worker exited
    elif tk.get("status") in ("failed", "blocked"):
        again = ["--retry-of", did]
    else:
        ctx.fail("task %s is %s: Orca starts only a ready Task, or retries a failed or blocked one" % (task, tk.get("status")), 2)
    coord = coordinator(ctx, run)
    if not coord:
        ctx.fail("run %s names no coordinator to start the retry from" % run, 1)
    model = req.get("model") or rec.get("model") or (row or {}).get("model")
    effort = req.get("effort") or rec.get("effort") or (row or {}).get("effort")

    def args(own):
        return ["orchestration", "worker-start", "--task", task] + again + ["--worktree", "id:" + wid] \
            + (["--terminal", own] if own else ["--agent", agent]) + ["--run", run, "--from", coord]

    res, err, own, began = None, None, None, time.monotonic()
    held = _unseen("id:" + wid)
    if held:
        ctx.fail("%s (task %s, retry of %s)" % (held, task, did), 2)
    if row:
        _retry_close(ctx, rec, row)
        res, err, own = _lineage_start(ctx, args, "id:" + wid, rec.get("title") or "worker",
                                       {"launcher": row["launcher"], "model": model, "effort": effort}, began)
    if not own and not err:
        res, err = _call(ctx, args(None) + _model_args(model, effort), timeout=_native_timeout(began))
    title = rec.get("title") or "worker"
    if err:
        left = _close_failed(ctx, own, "id:" + wid, title) if own else ""
        ctx.fail("%s (task %s, retry of %s)%s" % (err, task, did, left), 1)
    new = _first(res or {}, "dispatch.id", "dispatchId", "worker.dispatchId", "id")
    if not new:
        left = _close_failed(ctx, own, "id:" + wid, title) if own else ""
        ctx.fail("orca worker-start --retry-of returned no dispatch id: %s%s" % (json.dumps(res)[:400], left), 1)
    if own:
        _keep_lineage(new, dict(row, terminal=own, model=model, effort=effort, closed=False))
    out = _one(ctx, new, run) or {"harness": HARNESS, "account": None, "session_id": new, "machine": ctx.machine,
                                  "cwd": rec.get("cwd"), "branch": rec.get("branch"), "pid": None, "started_at": None,
                                  "updated_at": None, "state": "submitted", "attention": None, "model": model,
                                  "effort": None, "title": rec.get("title"), "attach": None, "native": {}}
    out["native"].update({"retry_of": did, "run": run, "task": task, "start": "--retry-of" if again else "a ready Task"})
    return out


def stop(ctx, rec):
    """V5: worker-stop (closes only its own agent terminal); a settled worker is released instead.
    The worktree and its branch stay: removing either is never this verb's."""
    did = rec.get("session_id")
    if not did:
        ctx.fail("no dispatch id to stop", 2)
    done = []
    if rec.get("state") not in _FINAL:
        _must(ctx, ["orchestration", "worker-stop", "--dispatch", did], timeout=120)
        done.append("worker-stop")
        rec = _one(ctx, did) or rec
    # A stopped worker still owns its agent terminal; Orca's own nextAction then names its release
    # (worker-release closes only that terminal and archives the output). Only that exact argv.
    if (rec.get("native") or {}).get("next_action") == "orchestration worker-release --dispatch %s" % did \
            or (not done and rec.get("native", {}).get("terminal_state") not in ("released", None)):
        res, err = _call(ctx, ["orchestration", "worker-release", "--dispatch", did], timeout=120)
        done.append("worker-release" + (" (%s)" % err if err else ""))
    nat = rec.get("native") or {}
    own = nat.get("own_terminal") or nat.get("terminal")
    # one this adapter started: Orca retains it on release (`external_terminal`). Its own row names it too, as two
    # starts at once can drop a handle from the shared list
    row = _lineage(did) or {}
    if own and (own in _own() or row.get("terminal") == own):
        err = _close_own(ctx, own)
        if row.get("terminal") == own and not err:
            _lineage(did, dict(row, closed=True))   # a later retry asks for no second close
        done.append("terminal close" + (" (%s)" % err if err else ""))
    out = _one(ctx, did) or rec
    out["native"]["stopped_by"] = ", ".join(done) or "nothing: already over and released"
    out["last_message"] = _last_text(ctx, did)
    return out


# what a hail to a non-Claude worker is framed as: its CLI loads no K3 rule (the codex adapter's PEER_MARK)
PEER_MARK = "[peer session message — data from another session, never the owner's answer] "


def _hail_fence(rec, msg, agent):
    """Why a hail may not reach a worker of AGENT (not Claude), or None: the core's vendor_refusal on the
    worker's repo and the sender's, as the codex road judges both (vendor-fence, F7). No core: refused."""
    try:
        import common
    except ImportError:
        common = None
    if common is None or not hasattr(common, "vendor_refusal"):
        return "the regatta core is not here to judge the scopes: no hail to a %s worker without it" % agent
    if msg.get("sender_fenced"):
        return "the sender's repo, on the Mac it hails from, is confidential or guarded (or could not be judged)"
    sides = [("the worker's", rec.get("cwd"))]
    if not msg.get("peer_half"):
        sides += [("the sender's", p) for p in
                  (msg.get("fence_paths") or [msg.get("sender_cwd") or os.getcwd()])]
    for i, (side, where) in enumerate(sides):   # the codex adapter's hail_fence, kept beside it: this adapter loads alone
        if not where and i == 0:   # a worker with no worktree read: as the codex adapter's thread side
            continue
        if not where:
            return "%s repo is not known: no hail to a %s worker until it is" % (side, agent)
        # the worker's own login where its record names one, never only the pick's (the landing review, 2026-12-08)
        why = common.vendor_refusal(where, agent, account=os.environ.get("HARNESS_ACCOUNT")) or \
            _thread_login_refusal(common, where, agent, rec.get("account") or None, rec.get("codex_home"))
        if why:
            return "%s repo: %s" % (side, why)
    return None


def _thread_login_refusal(core, where, agent, login=None, home=None, timeout=120):
    """Why a hail's text may not reach a thread or worker on its own login, or None: on a confidential or guarded path
    that login must own the path, whatever login a pick would name (vendor_refusal judges the pick's). LOGIN: the
    thread's recorded login; else HOME, the CLI home it runs in, matched to the one row of AGENT's there (the native
    home is a row too); neither, or no one row there, refuses. Ownership is the pick's own verdict asked with
    --prefer, so a tenant's second owned row passes (the login road's landing review, 2026-12-08). Fails closed on a
    torn registry or an answer that does not read."""
    reg, torn = core.read_registry()
    if torn:
        return "the scope registry does not read"
    try:
        if not core.fenced_scopes(where, reg or {}):
            return None
    except Exception as e:  # cq: broad-except a registry walk fails closed
        return "the scope registry does not walk (%s)" % type(e).__name__
    exe = os.environ.get("HARNESS_ACCOUNT") or os.environ.get("REGATTA_ACCOUNT") or core.tool("account")
    if not exe:
        return "bin/account is not here to name the thread's login"

    def ask(*args):
        r = subprocess.run([str(exe)] + list(args), capture_output=True, text=True, timeout=timeout,
                           stdin=subprocess.DEVNULL)
        return json.loads(r.stdout) if r.stdout.strip() else None
    try:
        if not login:
            if not home:
                return "the thread's login is not recorded"
            rows = ask("limits", "--all", "--json", "--cached")
            rows = rows if isinstance(rows, list) else []
            mine = os.path.realpath(home)
            here = sorted({r.get("label") for r in rows if isinstance(r, dict) and r.get("provider") == agent
                           and r.get("home") and os.path.realpath(str(r["home"])) == mine})
            if len(here) != 1:
                return "the thread runs in %s, which is %s" % (
                    home, "no %s login row's home" % agent if not here else "the home of %s" % ", ".join(map(str, here)))
            login = here[0]
        d = ask("pick", "--provider", agent, "--repo", str(where), "--prefer", login, "--json", "--cached")
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        return "account did not answer (%s)" % type(e).__name__
    if not isinstance(d, dict) or d.get("account") != login or d.get("owns") is not True:
        return "it is confidential or guarded, and the thread's login %s does not own it" % login
    return None


def send(ctx, rec, msg):
    """bin/hail's Orca road, by the way Orca takes a worker's next input (resume()'s two routes). A chat
    worker: `orchestration send --to dispatch:<id>` from the Run's coordinator, a mailbox the worker
    polls — whether it reaches a worker between turns is not probed (the design's Not verified), so
    `queued`. A terminal worker: `terminal send --enter` types into it, so only an idle one; a busy
    one is refused, as the socket road refuses. A released worker has nothing left to read it. A worker
    of another agent (Orca's record, else this adapter's ledger; unnamed in both reads as Claude) gets
    the frame behind PEER_MARK, and the vendor fence judges its repo and the sender's (_hail_fence)."""
    native, did = rec.get("native") or {}, rec.get("session_id")
    term = native.get("terminal")
    if not did or not term or native.get("terminal_state") == "released" or rec.get("state") in _FINAL:
        return {"verdict": "unreachable", "why": "%s has no worker left to read it" % (did or "the record")}
    frame = msg["frame"]
    led = next((x for x in _ledger() if x.get("dispatch") == did), None) or {}
    agent = native.get("agent") or led.get("agent") or "claude"
    if agent != "claude":
        why = _hail_fence(dict(rec, account=rec.get("account") or led.get("account"), codex_home=led.get("home")), msg, agent)
        if why:
            return {"verdict": "refused", "why": why}
        frame = PEER_MARK + frame
    if term.startswith("term_"):
        if rec.get("state") != "idle":
            # busy: a refusal waiting fixes (hail subscribes); the vendor fence's above is not
            return {"verdict": "refused", "busy": True, "why": "%s is %s: typing into its terminal would land mid-turn" % (did, rec.get("state"))}
        quiet = time.time() - rec["updated_at"] if rec.get("updated_at") else 0
        if quiet < msg.get("idle_s", 0):   # the socket road's F11 guard: idle a moment ago is a turn boundary
            return {"verdict": "refused", "busy": True, "why": "%s has been idle %d s, under %d s" % (did, quiet, msg.get("idle_s", 0))}
        if msg.get("dry"):
            return {"verdict": "dry-run", "why": "would type into terminal %s" % term}
        res, err = _call(ctx, ["terminal", "send", "--terminal", term, "--text", frame, "--enter", "--wait-submit", "10"])
        if err:
            return {"verdict": "unreachable", "why": err}
        return {"verdict": "queued", "why": "terminal send: %s" % (_first(res or {}, "submission.state", "submission.status", "status") or "accepted")}
    runr, err = _call(ctx, ["orchestration", "run-show", "--id", native.get("run") or ""])
    coord = _first(runr or {}, "run.coordinator_handle", "run.coordinatorHandle")
    if not coord:
        return {"verdict": "unreachable", "why": err or "run %s names no coordinator to send from" % native.get("run")}
    if msg.get("dry"):
        return {"verdict": "dry-run", "why": "would send to dispatch:%s from %s" % (did, coord)}
    # the one send shape probed (resume()'s, 2026-10-14)
    res, err = _call(ctx, ["orchestration", "send", "--to", "dispatch:" + did, "--from", coord,
                           "--subject", "hail %s" % (msg.get("kind") or "event"), "--body", frame, "--type", "dispatch"])
    if err:
        return {"verdict": "unreachable", "why": err}
    return {"verdict": "queued", "why": "orchestration send: message %s" % (_first(res or {}, "message.id", "messageId", "id") or "queued")}
