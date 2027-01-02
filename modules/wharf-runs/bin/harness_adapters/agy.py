"""The Antigravity adapter: Google's agy CLI behind the harness contract (docs/record/harness-contract-2026-10-11.md
section 3), the start road `dispatch BRANCH --harness agy` takes (agy-road, 2026-11-04; the owner: "let's sign in
agy there, too, let it run agy builds"). Ported from the stranded agy-machines-port branch (its
harness_adapters/antigravity.py, 2026-10-17/21, agy 1.4.2), less what main has since replaced: the overlay's
permission project (agy's own hooks.json now carries the guards, lighthouse's vendor-hooks) and the e-mail
binding (an Antigravity row of bin/account stands for whichever login this host's agy holds, agy-tenant).

agy keeps no live registry we can read, so the contract's wrapper shim, as codex.py has it: V1 runs agy in print
mode under a wrapper process this file forks off, detached (double fork, setsid), which owns the agy pid and
writes the run's record from the stream-json events. V3/V5 answer from that record; V4 is the directory of
records whose agy still runs. A conversation agy ran itself (its TUI, Orca) is not listed.

    HARNESS_RUNS_DIR (default: Library/Logs/claude-weekly/harness-runs/ in the home folder, on Linux too: dispatch-rc reads it)
        agy-<stamp>-<name>-<id>.json      the record: run, thread (agy's conversation id), pid, proc_start, cwd,
                                          branch, repo, model, effort (asked), effort_run (sent), account, seen,
                                          sent, started, ended, exit,
                                          status, end_reason, last_message, turns, denied_actions, usage, mode,
                                          dispatched — the wrapper its only writer once agy runs
        agy-<stamp>-<name>-<id>.jsonl     agy's own events, as printed
        agy-<stamp>-<name>-<id>.log       its stderr
        agy-<stamp>-<name>-<id>.agy.log   agy's own log (--log-file): the identity line
        agy-<stamp>-<name>-<id>.stop      `harness stop`'s reason, read by the wrapper at the end
    <id>: six hex characters, the .json made exclusively, so two starts in one second never collide.

The command, every time: `agy --input-format stream-json --output-format stream-json --mode MODE --sandbox
--log-file <run>.agy.log [--model M] [--effort E] [--conversation <id>] -p=` in the worktree (E the level M's name
fixes, and on Neon or Hydrogen M the id of the asked level: `model_for`, `effort_for`), with CLAUDECODE,
CLAUDE_CONFIG_DIR and CLAUDE_CODE_SESSION_ID unset (an agy worker is no Claude Code session) and PLAN_HARNESS=agy.
`-p` takes a value (1.4.2: "-p took "--input-format" as its prompt"), so `-p=` gives it an empty one and the
prompt arrives as one NDJSON line on stdin, `{"event": "user", "message": {"role": "user", "content": PROMPT}}`:
a prompt is never parsed as a flag, and never cut as `-p TEXT` is (at about 187 KB, without an error: the
brief's trap). A prompt over PROMPT_CAP bytes is refused all the same: a run hands agy its brief by path, as
dispatch's prompt does. Closing stdin ends the run after that turn.

Seen in four model runs on 1.4.2 (2026-10-17, a scratch repo, the owner's own login), the branch's probes:
- events: `init` (conversation_id, model, cwd, tools, permission_mode) first, before any input is read, and by
  then agy's log carries `OAuth: authenticated successfully as <email>`; then `step_update` (step_type
  user_input | agent_response | tool | system_message, state ACTIVE | DONE, text_delta on agent_response), last
  `result` (status SUCCESS | ERROR, response, error, num_turns, usage, denied_actions).
- resume: `--conversation <id>` continues it under the same id; agy has no fork, so --fork is refused.
- SIGTERM mid-turn: agy exits 1 after a `result` with status ERROR, error "interrupted".
- exit codes (agy's changelog): 0 done, 1 error or interrupted, 2 usage error, 3 a model or agent API failure.

What bounds an unattended agy run, each checked before agy starts (exit 2, nothing started):
- bin/harness's guard(): the public-repo rule Codex meets (a plan login stays
  out of scripts in a public repo), the core's vendor_refusal (a confidential or guarded repo only on a login its
  tenant owns, `account pick --provider antigravity`), the spawn gate, the depth cap and the run cap.
- this file: a `.claude/worktrees/` worktree on a claude/* branch, never a primary checkout, never main
  (_worktree; bar a pass, below); `account pick --provider antigravity --repo <checkout>` naming a login (_pick; an e-mail it names
  from logins.json or the row is checked against agy's log before the prompt goes in, nothing sent otherwise); agy's hooks.json carrying the
  guards entry vendor-hooks writes, enabled (_guards_why: checkpoint and the secrets guard on every tool call);
  an agy whose --help lists --sandbox (sandbox_flag).
- MODE: `accept-edits` (edits, every shell command soft-denied: the branch's probe, `ls` included), unless
  `<config>/wharf-runs/agy-mode` says `auto` (agy's edits-and-safe-commands mode; "not available for this
  account" on the owner's login in 1.4.2). This harness road never passes `--dangerously-skip-permissions` (bar a
  pass, below); a
  dispatched build does (agybuild.py's turns call _argv with no mode: headless agy auto-denies every tool otherwise),
  as the core's one agy table says (fence.AGY_USE, its build and harness columns; one-sandbox S7 corrected this line,
  which read "Never" for both). `--sandbox` keeps a command off files outside the workspace while the model does not ask to leave it,
  and on this harness road git does not run inside it in a linked worktree (its git dir lies outside, and no
  `--add-dir` is passed here; agybuild.py passes `git_dirs`): the branch's probes.

Pass mode (`harness run --harness agy --mode pass`, Evolve's scope pass on a vendor, 2026-12-18; the owner: "we
should be using any supported vendor, and make sure we don't create any new sandboxes for that - reuse an existing
road. don't handicap the vendors, they should be free to do whatever they need to do their job well"): the core's
AGY_USE `pass` column, `--dangerously-skip-permissions --print-timeout 0` with no `--mode` and no `--sandbox`, so
agy's one wall is its hooks.json guards entry (_guards_why, required as on every run here) and the unattended marker
its child carries (_pass_mark), which turns on the guards' unattended deny lists. Only in the primary checkout
bin/harness judged (req `pass_checkout`: its primary branch), and only for an owner-side caller (harness's
pass_caller_refusal). The guards deny an Edit or Write there outside the repo's in_place records and git's writing
verbs on main; the shell itself is not fenced (the owner's "don't handicap the vendors"). None of this file's
sandbox checks run for it (sandbox_flag, sandbox_probe, sandbox_log_why, the mode key); builder_wall does, so on
Linux D1-B holds (a node's own user never runs agy). The pass reads the owner's transcripts and memory outside the
vault; the vault itself is secrets_guard's vault_wall's, as for any agy session. `--timeout S` bounds it (the
wrapper's deadline); a pass's agy runs in a process group of its own, which its end or stop ends whole (_pass_reaper).
`--account LABEL` is the pick's `--prefer`; when the pick names another, harness
says so on one line and runs on the pick's; the child keeps CLAUDE_CONFIG_DIR (the scope's Claude seat weekly-run picked), so a
judge the pass runs (scope-pass record's gate) asks the seat a Claude pass would, never the host's default. Where
the login moves HOME, agy keeps it and every shell agy runs gets the owner's back (PASS_SHELL_RESTORE).

The run record's `dispatched` is HARNESS_DISPATCHED (dispatch's run record, which counts the run's slot);
harness_live() leaves such a run out, so dispatch-rc's count holds each run once.

Python 3.9, stdlib only.
"""
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid

HARNESS = "agy"
NAME = HARNESS
VENDOR = "antigravity"   # bin/account's provider word, and the vendor fence's
_FINAL = ("completed", "failed", "canceled")
TEXT_CAP = 4000
PROMPT_CAP = 160 * 1024   # bytes: under the ~187 KB where `agy -p` cut a prompt without a word (the brief's trap)
MODES = ("accept-edits", "auto")
PASS_KEEP = ("CLAUDE_CONFIG_DIR",)   # what a pass's child keeps of the drop list (the module docstring)
WHO = re.compile(r'(?:OAuth: authenticated successfully|Print mode: authenticated|Headless auth: authenticated) as "?([^"\s]+)"?')


def _home():
    return os.environ.get("HOME") or os.path.expanduser("~")


def _runs_dir():
    return os.environ.get("HARNESS_RUNS_DIR") or os.path.join(_home(), "Library", "Logs", "claude-weekly", "harness-runs")


def exe():
    """The agy a run starts and sandbox_flag() asks: HARNESS_AGY (a suite's stand-in), else .local/bin/agy in the home folder, where
    Google's installer puts it on Linux and the Macs alike, when it is an executable file, else PATH's — one binary
    for both, so the one checked is the one run. None when there is none: dispatch-queue's `agy` need asks this."""
    if os.environ.get("HARNESS_AGY"):
        return os.environ["HARNESS_AGY"]
    local = os.path.join(_home(), ".local", "bin", "agy")
    if os.path.isfile(local) and os.access(local, os.X_OK):
        return local
    return shutil.which("agy")


def _account_tool(ctx):
    """bin/account: HARNESS_ACCOUNT (tests), else the core's tool() — lighthouse's, which bin/harness put on the path."""
    if os.environ.get("HARNESS_ACCOUNT"):
        return os.environ["HARNESS_ACCOUNT"]
    try:
        import common
        found = common.tool("account")
        if found:
            return str(found)
    except Exception:   # noqa: BLE001 — no core: no account, which the pick reports
        pass
    return None


def _wait(name, default):
    try:
        return float(os.environ.get(name) or default)
    except ValueError:
        return float(default)


def _config_first(key):
    try:
        import common
        return ((common.config_lines(key) or [""])[0] or "").strip()
    except Exception:   # noqa: BLE001 — a reader that cannot be used is no key
        return ""


def mode():
    """(mode, None) or (None, why): `wharf-runs/agy-mode`'s first line, `accept-edits` when absent."""
    m = _config_first("wharf-runs/agy-mode") or "accept-edits"
    return (m, None) if m in MODES else (None, "wharf-runs/agy-mode says %r, not one of %s" % (m, ", ".join(MODES)))


def sandbox_flag(agy=None):
    """None when this agy's --help lists --sandbox, else why not (the run refuses without it)."""
    if sys.platform != "darwin" and not sys.platform.startswith("linux"):
        return "agy sandbox is supported on macOS and Linux only"
    agy = agy or exe()
    if not agy:
        return "no agy here (.local/bin/agy in the home folder, PATH)"
    try:
        r = subprocess.run([agy, "--help"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return "%s --help did not run (%s)" % (agy, e)
    if "--sandbox" not in (r.stdout or "") + (r.stderr or ""):
        return "%s --help lists no --sandbox" % agy
    return None


def sandbox_log_why(log, stderr=""):
    """Linux agy 1.5.2 can enable print-mode sandboxing after saying it is unavailable.
    Require the startup message and refuse its failure message before sending any task.
    macOS keeps its existing native sandbox road.
    """
    if not sys.platform.startswith("linux"):
        return None
    try:
        with open(log, errors="replace") as f:
            text = f.read() + "\n" + stderr
    except OSError:
        text = stderr
    if "terminal sandbox unavailable" in text.lower():
        return ("agy Linux sandbox unavailable: on Ubuntu, install an AppArmor profile granting userns to "
                "the agy binary (%s), then restart agy and retry; never run a sandbox-less build" % exe())
    if "Print mode: enabling terminal sandbox for this session" not in text:
        return "agy Linux sandbox startup was not confirmed: no task sent; check agy's native sandbox support"
    return None


def sandbox_probe(env, cwd=None):
    """No model call: empty stdin, an init event and the native sandbox's startup diagnostics.
    The flag alone is no Linux pre-flight: Ubuntu's userns restriction makes agy fail open.
    """
    if not sys.platform.startswith("linux"):
        return None
    try:
        with tempfile.TemporaryDirectory(prefix="agy-sandbox.") as tmp:
            log = os.path.join(tmp, "startup.log")
            argv = _argv({}, log, None)
            # the run's own init budget and a margin: a probe shorter than the run refused an agy the run would take
            r = subprocess.run(argv, input="", capture_output=True, text=True, timeout=_init_wait() + 10, env=env,
                               cwd=cwd or tmp)
            why = sandbox_log_why(log, r.stderr)
            if why:
                return why
            if r.returncode:
                return "agy Linux sandbox probe did not exit successfully with empty stdin: no task sent"
            events = []
            for line in r.stdout.splitlines():
                try:
                    events.append(json.loads(line))
                except ValueError:
                    pass
            if not any(isinstance(e, dict) and e.get("event") == "init" for e in events):
                return "agy Linux sandbox probe produced no init with empty stdin: no task sent"
    except (OSError, subprocess.TimeoutExpired):
        return "agy Linux sandbox probe did not finish with empty stdin: no task sent"
    return None


def _gemini():
    import login_road
    return str(login_road.native_home(VENDOR, _home(), platform=sys.platform))


def builder_wall(owner_of=None, linux=None, receipt=None, cli="agy"):
    """Linux: None where this uid is a builder user walled off from its owner, else why (the Argon design's D1, answered
    B for Linux nodes on 2026-11-07). An agy run never runs as a node's own user, which holds the owner's knowledge
    repos, the Claude logins, its .codex and the gh token: the wall is the kernel's, not a guard's word, so a uid that
    can list or search its owner's home is refused before agy starts. The owner is the make receipt's
    (`wharf-runs/builder-source`, builder-host's; dispatch-rc's builder_state reads the same file). The one rule for
    both agy roads: this harness road (`dispatch BRANCH --harness agy`, `harness run --harness agy`) and the vendor
    launcher's (agybuild.builder_wall, which passes its own OWNER_OF). A Mac's builder is judged by its host's own
    make (builder-host check), so a Mac answers None here. RECEIPT: the receipt's path, the config dir's by default
    (the harness road's tests name theirs in HARNESS_AGY_RECEIPT: a file in this user's own config dir is this user's
    to write either way, so naming another grants nothing the wall did not). CLI names the vendor in the reasons alone:
    the vendor road's Codex pre-flight meets this same wall on Linux (vendorlib.preflight, since linux-builder-host)."""
    import pwd
    if not (sys.platform.startswith("linux") if linux is None else linux):
        return None
    try:
        import common
        with open(receipt or os.path.join(str(common.CONFIG), "wharf-runs", "builder-source"), encoding="utf-8") as f:
            owner = json.load(f)["owner"]
        if not isinstance(owner, str) or not owner:
            raise ValueError("no owner")
    except (ImportError, OSError, ValueError, KeyError, TypeError):
        return ("no %s builder user here: on Linux %s %s build runs only as a builder user walled off from the "
                "node's own (D1-B; node-up makes the user, its builder host's receipt names the owner)"
                % (cli, "an" if cli[:1] in "aeiou" else "a", cli))
    try:
        pw = (owner_of or pwd.getpwnam)(owner)
    except KeyError:
        return "%s builder: its owner %s is no user here" % (cli, owner)
    if pw.pw_uid == os.getuid():
        return "%s builder: this is the node's own user %s, never a builder (D1-B)" % (cli, owner)
    if os.access(pw.pw_dir, os.R_OK) or os.access(pw.pw_dir, os.X_OK):
        return ("%s builder: this user can read its owner %s's home %s; close it to others (chmod o-rwx) and take "
                "this user out of the owner's groups, as node-up does" % (cli, owner, pw.pw_dir))
    return None


def _guards_why(login_home=None):
    """None when agy's hooks.json (`<GEMINI_CLI_HOME, else .gemini in the home folder>/config/hooks.json`) holds vendor-hooks' `regatta`
    entry, enabled, with a PreToolUse handler running vendor_hook.py's guards; else why not. Fails closed: a file
    that does not read is no entry. The shape is vendor-hooks' plan_ag()."""
    path = os.path.join(login_home or _gemini(), "config", "hooks.json")
    try:
        with open(path) as f:
            cfg = json.load(f)
    except (OSError, ValueError) as e:
        return "agy's %s does not read (%s): no guards run on its tool calls — lighthouse's `vendor-hooks apply`" % (path, type(e).__name__)
    entry = cfg.get("regatta") if isinstance(cfg, dict) else None
    if not isinstance(entry, dict):
        return "agy's %s holds no regatta guards entry — lighthouse's `vendor-hooks apply`" % path
    if entry.get("enabled") is False:
        return "agy's regatta guards entry in %s is disabled (`enabled: false`): no unattended agy run without it" % path
    # a group whose matcher narrows it guards only those tools: only every tool's ("*", vendor-hooks' plan_ag) counts,
    # or a hooks.json edited to `"matcher": "run_command"` would pass while edits ran unguarded (the finish review)
    cmds = [h.get("command") or "" for g in entry.get("PreToolUse") or [] if isinstance(g, dict)
            and g.get("matcher", "*") in ("*", "", ".*") for h in g.get("hooks") or [] if isinstance(h, dict)]
    cmds = [c for c in cmds if isinstance(c, str) and "vendor_hook.py" in c and "guards" in c]
    if not cmds:
        return "agy's regatta entry in %s runs no vendor_hook.py guards — lighthouse's `vendor-hooks apply`" % path
    # the hook it names must be there: vendor-hooks' launcher answers `{}` when vendor_hook.py is gone (a deny on agy
    # 1.5.2, an allow on an agy that reads it as carry-on), so an entry naming a moved checkout's path runs no guard (the build review, 2026-11-05)
    gone = []
    for c in cmds:
        try:
            words = shlex.split(c)
        except ValueError:
            return "agy's regatta guards command in %s does not read as a command line — lighthouse's `vendor-hooks apply`" % path
        hooks = [w for w in words if w.endswith("/hooks/vendor_hook.py")]
        if not hooks:
            return "agy's regatta guards command in %s names no vendor_hook.py path — lighthouse's `vendor-hooks apply`" % path
        gone += [w for w in hooks if not os.path.isfile(w)]
    if gone:
        return ("agy's regatta guards entry in %s names %s, which is gone: no guard would run on its tool calls — "
                "lighthouse's `vendor-hooks apply`" % (path, gone[0]))
    return None


# ---- the record on disk ----------------------------------------------------------------------

def _load(path):
    try:
        with open(path) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def _save(path, rec):
    tmp = "%s.%d.tmp" % (path, os.getpid())   # the wrapper and `harness stop` both write it
    with open(tmp, "w") as f:
        json.dump(rec, f, indent=1)
    os.replace(tmp, path)


_LOCK = threading.RLock()   # the wrapper's loop and its init watchdog both write the record


def _update(path, **kw):
    with _LOCK:
        rec = _load(path) or {}
        rec.update(kw)
        _save(path, rec)
        return rec


def _pstart(pid):
    """`ps -o lstart=` of PID, read up to three times (dispatch's pstart: a fresh child may not show yet)."""
    for i in range(3):
        try:
            r = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, timeout=5,
                               env=dict(os.environ, TZ="UTC", LC_ALL="C"))
            got = " ".join(r.stdout.split())
        except (OSError, subprocess.TimeoutExpired):
            got = ""
        if got:
            return got
        if i < 2:
            time.sleep(0.5)
    return None


def _running(rec):
    pid = rec.get("pid")
    if not isinstance(pid, int) or isinstance(pid, bool):
        return False
    try:
        os.kill(pid, 0)
    except PermissionError:
        pass
    except OSError:
        return False
    if not rec.get("proc_start"):
        return True
    cur = _pstart(pid)
    # a `ps` that prints nothing (a loaded Mac) reads as the same process, as dispatch-rc's running() reads it:
    # read as gone, a live agy's record would end with nobody watching it (the finish review, 2026-11-05)
    return cur is None or cur == rec["proc_start"]


def _git(cwd, *argv):
    try:
        r = subprocess.run(["git", "-C", cwd] + list(argv), capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _records():
    d = _runs_dir()
    try:
        names = sorted(n for n in os.listdir(d) if n.startswith(HARNESS + "-") and n.endswith(".json"))
    except OSError:
        return []
    out = []
    for n in names:
        rec = _load(os.path.join(d, n))
        if rec:
            out.append((os.path.join(d, n), rec))
    return out


def _end_state(rec):
    if rec.get("ending"):
        return "canceled"
    if rec.get("exit") == 0 and rec.get("status") in (None, "SUCCESS"):
        return "completed"
    if rec.get("exit") in (130, 143, -2, -15):
        return "canceled"
    return "failed"


def _wrapper_running(rec):
    """Whether the run's wrapper (its pid and start, as _stream_run recorded them) is still alive. A pass's reaper
    reaps agy the moment it exits, while the wrapper may still read agy's stdout from a leftover and has written no
    end yet: that run is live, never `failed`, or weekly-run records over it (the landing review, 2026-12-18)."""
    return _running({"pid": rec.get("wrapper"), "proc_start": rec.get("wrapper_start")})


def _run_record(ctx, path, rec):
    # the wrapper's read counts for a pass alone, whose reaper ends its group: an ordinary run whose agy exited reads
    # as it did before (the landing review, 2026-12-19)
    live = not rec.get("ended") and (_running(rec) or (rec.get("mode") == "pass" and _wrapper_running(rec)))
    if live:
        state = "working" if rec.get("thread") else "submitted"
    elif rec.get("ended"):
        state = _end_state(rec)
    elif rec.get("pid") is None and time.time() - (rec.get("started") or 0) < 60:
        state = "submitted"   # the wrapper has not started agy yet
    else:
        state = "failed"   # its wrapper and agy are gone and nobody wrote an end
    native = {"source": "harness run", "run": path, "run_id": rec.get("run"), "events": rec.get("events"),
              "agent": "agy", "turns": rec.get("turns"), "resumed_from": rec.get("resumed_from"),
              "error": rec.get("error"), "topic": rec.get("name"), "repo": rec.get("repo"), "exit": rec.get("exit"),
              "native_login": rec.get("seen"), "denied_actions": rec.get("denied_actions") or None,
              "agy_log": rec.get("agy_log"), "mode": rec.get("mode"), "sandbox": rec.get("sandbox"),
              "requested_effort": rec.get("effort"), "login_home": rec.get("login_home"),
              "dispatched": rec.get("dispatched"), "usage": rec.get("usage"),
              "end_reason": (rec.get("end_reason") or ("gone: no end recorded" if not live else None)) if state in _FINAL else None,
              "ended_at": rec.get("ended")}
    return {"harness": HARNESS, "account": rec.get("account"), "session_id": rec.get("thread") or rec.get("run"),
            "machine": ctx.machine if ctx else None, "cwd": rec.get("cwd"), "branch": rec.get("branch"),
            "pid": rec.get("pid") if live else None, "started_at": rec.get("started"),
            "updated_at": rec.get("updated") or rec.get("ended") or rec.get("started"), "state": state,
            "attention": None, "model": rec.get("model"),
            # the effort agy was sent (its name caps it), as codex.py reports the one observed; the asked one in native
            "effort": rec.get("effort_run") or rec.get("effort"), "title": rec.get("name"),
            "attach": None, "native": {k: v for k, v in native.items() if v is not None}}


# ---- the verbs: reads ----------------------------------------------------------------------

def sessions(ctx):
    """V4: harness runs whose agy still runs."""
    out = []
    for path, rec in _records():
        r = _run_record(ctx, path, rec)
        if r["state"] not in _FINAL:
            out.append(r)
    return out


def harness_live(ctx):
    """[record] of the live runs dispatch-rc's run count holds (vendor-fence, F6): V4 less a run dispatch started,
    whose own run record holds its slot (`dispatched`) — only while that record does: one that is gone, does not read
    or has ended (dispatch gave up on an agy whose stop failed) no longer counts it, so this count does (the finish
    review, 2026-11-05)."""
    return [r for r in sessions(ctx) if not _held_by_dispatch((r.get("native") or {}).get("dispatched"))]


def _held_by_dispatch(path):
    """True while PATH, a dispatch run record, is there, reads and has not ended: that record holds the run's slot."""
    if not path or not isinstance(path, str):
        return False
    try:
        with open(path) as f:
            st = json.load(f)
    except (OSError, ValueError):
        return False
    return isinstance(st, dict) and not st.get("ended")


def _matches(ref, *ids):
    return any(i and (i == ref or (len(ref) >= 6 and str(i).startswith(ref))) for i in ids)


def candidates(ctx, ref):
    """V3: every run REF may mean — a conversation id or a prefix of 6+, a run id, a run's name."""
    if not ref:
        return []
    return [_run_record(ctx, p, rec) for p, rec in _records()
            if _matches(ref, rec.get("thread"), rec.get("run")) or ref == rec.get("name")]


# ---- V1, V2, V5 ----------------------------------------------------------------------------

def _worktree(ctx, cwd):
    """(branch, the worktree's top), or a refusal: a run writes only in a linked `.claude/worktrees/` worktree on a
    claude/* branch — never a primary checkout, never main."""
    branch = _git(cwd, "symbolic-ref", "--short", "-q", "HEAD")
    if not (branch or "").startswith("claude/"):
        ctx.fail("%s is on %s, not a claude/* branch: an agy run writes in a worktree of its own" % (cwd, branch or "no branch"), 2)
    top = _git(cwd, "rev-parse", "--show-toplevel")
    gd, cd = _git(cwd, "rev-parse", "--git-dir"), _git(cwd, "rev-parse", "--git-common-dir")
    if not (top and gd and cd):
        ctx.fail("%s: git could not say which checkout this is" % cwd, 2)

    def real(p):
        return os.path.realpath(os.path.join(cwd, p))
    if real(gd) == real(cd):
        ctx.fail("%s is the repo's primary checkout (on %s): an agy run writes only in a .claude/worktrees/ worktree" % (top, branch), 2)
    if "/.claude/worktrees/" not in real(top) + "/":
        ctx.fail("%s is a worktree outside .claude/worktrees/: an agy run writes only in one of those" % top, 2)
    return branch, real(top)


def git_dirs(cwd):
    """The worktree's git folders (`--git-dir` and `--git-common-dir`, real paths) outside `cwd`, each once and none
    already inside another: `agybuild.py` hands them via `--add-dir` paired with `git_trust` so builder turns can commit
    in a linked worktree without leaving the sandbox."""
    top = os.path.realpath(cwd)
    raw = []
    for flag in ("--git-dir", "--git-common-dir"):
        p = _git(cwd, "rev-parse", "--path-format=absolute", flag)
        if p:
            rp = os.path.realpath(p)
            if os.path.commonpath([rp, top]) != top and rp not in raw:
                raw.append(rp)
    return [p for p in raw if not any(p != q and os.path.commonpath([p, q]) == q for q in raw)]


def _pick(ctx, req, cwd, prefer=None):
    """(label, e-mail or None) of the agy login bin/account picks for this repo; none → refused. The pick's own
    rules decide (a row's allow and deny lists, a tenant's logins, the vendor fence's `owns`)."""
    acct = _account_tool(ctx)
    if not acct:
        ctx.fail("bin/account is not here to name an Antigravity login: nothing started", 2)
    argv = [acct, "pick", "--provider", VENDOR, "--repo", req.get("repo") or cwd, "--json"]   # the checkout the fence judged
    if prefer:
        argv += ["--prefer", prefer]
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=120)
        d = json.loads(r.stdout) if r.stdout.strip() else None
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        ctx.fail("account pick --provider %s did not answer (%s): nothing started" % (VENDOR, type(e).__name__), 2)
    if r.returncode or not isinstance(d, dict) or not d.get("account"):
        skipped = (d or {}).get("skipped") if isinstance(d, dict) else None
        why = "; ".join("%s: %s" % tuple(x[:2]) for x in skipped or [] if isinstance(x, list) and len(x) >= 2) \
            or (r.stderr or "").strip()[:300]
        ctx.fail("no Antigravity login may run it (%s)" % (why or "account pick exit %d" % r.returncode), 2)
    if d.get("provider") not in (None, VENDOR):
        ctx.fail("account pick gave %s, a %s login, not an Antigravity one" % (d["account"], d.get("provider")), 2)
    why = _fenced_why(req.get("repo") or cwd)
    if why and d.get("owns") is not True:
        # the fence judged the cached pick; this live one may name another row (the first out of room), so it is held
        # to the same rule: a fenced repo's text goes only to a login its tenant owns (the finish review, 2026-11-05)
        ctx.fail("%s: its text goes only to a login its tenant owns, and the live pick names %s, not one: nothing started"
                 % (why, d["account"]), 2)
    home = d.get("home") or (d.get("env") or {}).get("GEMINI_CLI_HOME")
    if home:
        import login_road
        why = login_road.home_refusal(VENDOR, home)
        if why:
            ctx.fail(why, 2)
        req["_login_home"] = home
    return d["account"], d.get("email") or None


def _fenced_why(repo):
    """Why REPO is fenced (`<key> is guarded` …), or None for an open one, by the core harness loaded. No core, or a
    registry that does not read or walk: fenced, as vendor_refusal fails closed."""
    import sys
    core = sys.modules.get("common")
    if core is None or not hasattr(core, "fenced_scopes"):
        return "the regatta core is not here to judge %s" % repo
    try:
        reg, torn = core.read_registry()
        if torn:
            return "the scope registry does not read"
        fenced = core.fenced_scopes(repo, reg or {})
    except Exception as e:   # noqa: BLE001 — a registry it cannot walk is never known open
        return "the scope registry does not walk (%s)" % type(e).__name__
    # the core's own words (vendor_refusal's): dispatch's agy road reads "in confidential scope" as refused for good
    return "%s is %s" % (repo, " and ".join("guarded" if n == "guarded" else "in confidential scope " + n
                                           for n in fenced)) if fenced else None


# agy's effort words, lowest first (`agy --help`, 1.5.x: low|medium|high|xhigh|max)
EFFORTS = ("minimal", "low", "medium", "high", "xhigh", "max")
LEVELLED = re.compile(r"-(low|medium|high|xhigh)$")
# Gemini 4 families whose catalog lists an -xhigh id (Neon and Hydrogen take low, medium, high and xhigh: agy 1.5.8's and
# 1.5.12's notes, Antigravity's models page, read 2026-11-19); Argon and Carbon top at high (google-models S3)
PICKS_XHIGH = re.compile(r"^(gemini-4-(?:neon|hydrogen))-(?:low|medium|high)$")


def model_for(model, effort):
    """The model id an agy turn is sent for `model` asked `effort`. On a family whose catalog lists an -xhigh id (Neon,
    Hydrogen), an asked xhigh (or max, the nearest it has) picks that id: gemini-4-neon-high asked xhigh is sent as
    gemini-4-neon-xhigh, as a gate's planned xhigh review asks. Below xhigh the name fixes the level, as on every
    family (effort_for), so a typed -xhigh id is never lowered; any other model is kept as given."""
    m = PICKS_XHIGH.match(model or "")
    if m and effort in ("xhigh", "max"):
        return m.group(1) + "-xhigh"
    return model


def effort_for(model, effort):
    """The effort an agy turn is sent for `model`. A model whose name ends -low, -medium, -high or -xhigh fixes its own
    level (`agy models`, 1.5.5: gemini-4-argon-{low,medium,high}, carbon-…, flash-…; Neon and Hydrogen add -xhigh), and
    agy refuses any other beside it, higher or lower ("--model gemini-4-argon-high conflicts with --effort=xhigh",
    argon-starved's first review, 2026-11-10; "… conflicts with --effort=medium", probed on agy 1.5.5 at this landing,
    2026-11-11), so an asked effort is sent at the level of the id model_for sends (every argon-high build turn sends
    `--effort high`; a neon-high turn asked xhigh runs gemini-4-neon-xhigh at `--effort xhigh`). A word agy's list
    lacks and a model with no level in its name are kept as given."""
    m = LEVELLED.search(model_for(model, effort) or "")
    if m and effort in EFFORTS:
        return m.group(1)
    return effort


def _argv(req, log, run_mode, conversation=None, add_dirs=(), use=None):
    argv = [exe(), "--input-format", "stream-json", "--output-format", "stream-json"]
    # A dispatched build must run shell tools headlessly. The interactive harness
    # retains its configured mode; a builder uses the explicit permission flag: the core's agy table, a column each.
    # USE names the column outright (a pass: no --mode, no sandbox)
    use = use or ("harness" if run_mode else "build")
    argv += (["--mode", run_mode] if run_mode and use == "harness" else []) + list(_fence().AGY_USE[use]["flags"])
    argv += ["--log-file", log]
    for directory in add_dirs:
        argv += ["--add-dir", str(directory)]
    if req.get("model"):
        argv += ["--model", model_for(req["model"], req.get("effort"))]
    effort = effort_for(req.get("model"), req.get("effort"))
    if effort:
        argv += ["--effort", effort]
    if conversation:
        argv += ["--conversation", conversation]
    return argv + ["-p="]


def _who(log, wait):
    """The e-mail agy's log says it authenticated as, polled up to `wait` s (it is there by init)."""
    end = time.time() + wait
    while True:
        try:
            with open(log, errors="replace") as f:
                found = WHO.findall(f.read())
        except OSError:
            found = []
        if found or time.time() >= end:
            return found[-1] if found else None
        time.sleep(0.2)


def _init_wait():
    """How long agy has to print its `init` (HARNESS_AGY_INIT_WAIT, default 60 s); without one the run is killed."""
    return _wait("HARNESS_AGY_INIT_WAIT", 60)


def _fence():
    """The core's fence (its hooks/fence.py), for agy's table of uses (fence.AGY_USE; one-sandbox S7): the one this
    process already loaded, else one load. Never re-run under a live caller: a reload resets fence's module state, the
    platform a test pins on it included (S7's build review: every Linux AntigravityTests case then met the wall)."""
    import sys as real   # this module's `sys` may be a test's platform stand-in
    f = real.modules.get("fence")
    if f is None or not hasattr(f, "AGY_USE"):
        import common
        f = common.load_source("fence", os.path.join(os.path.dirname(os.path.abspath(common.__file__)), "fence.py"))
    if not hasattr(f, "AGY_USE"):   # an older installed core (unpinned): refused by name, never an AttributeError
        raise RuntimeError("the core predates one-sandbox S7 (no agy table in fence.py): update the regatta plugin")
    return f


# A pass's shells see the owner's own HOME (2026-12-18, the first live pass): login_road moves HOME to a
# row home's parent for agy itself (agy ignores GEMINI_CLI_HOME on macOS as on Linux), and every command agy ran
# inherited it, so the projects folder (the core's regatta/projects), the vault, the transcripts and git's own config all
# resolved under the login's folder: scope-pass named an anchor that is not there and the pass stopped at its Step 0.
# agy 1.6.0 runs each command through $SHELL -c with its environment as it is (probed: /bin/zsh, ZDOTDIR and BASH_ENV
# passed through, the ZDOTDIR .zshenv run), so a pass's child carries the owner's HOME in REGATTA_OWNER_HOME and
# points ZDOTDIR (zsh) and BASH_ENV (bash) at these two files: each puts the owner's HOME, ZDOTDIR and BASH_ENV back
# and then reads the owner's own startup file, so a command runs as it would in the owner's shell, while agy itself
# keeps the moved HOME its login needs. The owner: "don't handicap the vendors". A shell that reads neither (sh,
# dash) keeps the moved HOME.
PASS_SHELL_RESTORE = """[ -n "${REGATTA_OWNER_HOME:-}" ] && export HOME="$REGATTA_OWNER_HOME"
if [ -n "${REGATTA_OWNER_ZDOTDIR+x}" ]; then export ZDOTDIR="$REGATTA_OWNER_ZDOTDIR"; else unset ZDOTDIR; fi
if [ -n "${REGATTA_OWNER_BASH_ENV+x}" ]; then export BASH_ENV="$REGATTA_OWNER_BASH_ENV"; else unset BASH_ENV; fi
"""
PASS_SHELL = {
    ".zshenv": "# regatta: harness agy --mode pass (agy.py, PASS_SHELL_RESTORE's comment)\n" + PASS_SHELL_RESTORE
               + 'REGATTA_PASS_Z=${ZDOTDIR:-$HOME}\n[ -r "$REGATTA_PASS_Z/.zshenv" ] && . "$REGATTA_PASS_Z/.zshenv"\n'
               + 'unset REGATTA_PASS_Z\n',
    "bashenv": "# regatta: harness agy --mode pass (agy.py, PASS_SHELL_RESTORE's comment)\n" + PASS_SHELL_RESTORE
               + '[ -n "${BASH_ENV:-}" ] && [ -r "$BASH_ENV" ] && . "$BASH_ENV"\n',
}


def _pass_shell():
    """The folder holding PASS_SHELL's files, written beside the run records (each file replaced whole, so a run
    reading one meanwhile reads the old text or the new)."""
    folder = os.path.join(_runs_dir(), ".pass-shell")
    os.makedirs(folder, mode=0o700, exist_ok=True)
    for name, text in PASS_SHELL.items():
        fd, tmp = tempfile.mkstemp(dir=folder, prefix="." + name.lstrip(".") + ".")
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.chmod(tmp, 0o644)
        os.replace(tmp, os.path.join(folder, name))
    return folder


def _child_env(login_home=None, keep=(), owner_shell=False, child_id=None):
    """KEEP: variables of the drop list this run keeps (a pass keeps CLAUDE_CONFIG_DIR: the module docstring).
    OWNER_SHELL (a pass): where the login moves HOME, agy's shells get the owner's back (PASS_SHELL_RESTORE).
    CHILD_ID: the conversation this run resumes, which is never its own launcher."""
    try:
        import common
    except ImportError:
        common = None
    try:
        import vendorbox
        relay_drop = tuple(vendorbox.RELAY_KEYS)
    except ImportError:
        relay_drop = ("KEEL_CHROME", "CHROME", "REGATTA_RENDER_DIR", "REGATTA_RENDER_WAIT")
    drop = tuple(k for k in ("CLAUDECODE", "CLAUDE_CONFIG_DIR", "CLAUDE_CODE_SESSION_ID", "HARNESS_DISPATCHED",
                             "PLAN_SESSION_NAME", "PLAN_SESSION_LAUNCH", "REGATTA_GH_PASS_READS") + relay_drop   # the caller's own name, never this child's
                 if k not in keep)
    if getattr(common, "session_launch_env", None):
        env = common.session_launch_env(os.environ, launcher=os.environ.get("DISPATCH_LAUNCHED_BY"),
                                        child_harness="antigravity", child_id=child_id)
    else:   # standalone/peer adapter: no core to validate a launcher, so export none
        env = dict(os.environ)
        env.pop("SESSIONPIPE_LAUNCHED_BY", None)
        env.pop("DISPATCH_LAUNCHED_BY", None)
    for k in drop:
        env.pop(k, None)
    env["PLAN_HARNESS"] = "agy"
    # one deeper than its caller, as codex.py's child_env counts: a dispatch from inside agy is the chain's next step
    d = env.get("DISPATCH_DEPTH") or "0"
    env["DISPATCH_DEPTH"] = str((int(d) if d.isdigit() else 0) + 1)
    if login_home:
        import common
        import login_road
        env.setdefault("REGATTA_CONFIG", str(common.CONFIG))
        moved = login_road.environment(VENDOR, login_home, env)
        if moved.get("HOME") != env.get("HOME"):
            # what the turn's tools found through the real HOME (before moving to a row home's parent): the git identity, the
            # Python user site (builder-host's make puts PyYAML there, as agybuild pins it) and gh's login (the
            # build review's round 2)
            real = env.get("HOME") or _home()
            if owner_shell:
                # a pass's shells read the owner's own git config through the owner's HOME, its credential helper too
                moved["REGATTA_OWNER_HOME"] = real
                for k in ("ZDOTDIR", "BASH_ENV"):
                    moved.pop("REGATTA_OWNER_" + k, None)
                    if k in env:
                        moved["REGATTA_OWNER_" + k] = env[k]
                folder = _pass_shell()
                moved["ZDOTDIR"], moved["BASH_ENV"] = folder, os.path.join(folder, "bashenv")
            elif "GIT_CONFIG_GLOBAL" not in env:
                moved["GIT_CONFIG_GLOBAL"] = _git_identity_file(env)
            if "PYTHONUSERBASE" not in env:
                moved["PYTHONUSERBASE"] = _python_user_base(env)
            if "GH_CONFIG_DIR" not in env:
                moved["GH_CONFIG_DIR"] = os.path.join(env.get("XDG_CONFIG_HOME") or os.path.join(real, ".config"), "gh")
        env = moved
    return env


def _python_user_base(env):
    """PATH's python3 user base with the real HOME, as agybuild reads it before moving HOME."""
    try:
        r = subprocess.run(["python3", "-c", "import site; print(site.getuserbase())"], env=env,
                           capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
        got = r.stdout.strip().splitlines()
        if r.returncode == 0 and got:
            return got[-1].strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    import site
    return site.getuserbase()


def _git_identity_file(env):
    """The global git config a moved HOME would lose (Linux's agy HOME is the row home's parent). Git reads two global
    files, the XDG one (builder-host writes the identity there when it exists) and then the home folder's .gitconfig,
    the later winning; GIT_CONFIG_GLOBAL names one, so where both exist this pins a generated file that includes
    each in git's own order (the landing review, 2026-12-08). Where HOME stays put, git reads both and nothing is pinned."""
    home = env.get("HOME") or _home()
    dot = os.path.join(home, ".gitconfig")
    xdg = os.path.join(env.get("XDG_CONFIG_HOME") or os.path.join(home, ".config"), "git", "config")
    if not (os.path.isfile(dot) and os.path.isfile(xdg)):
        return xdg if os.path.isfile(xdg) else dot
    folder = os.path.join(home, ".cache", "regatta")
    both = os.path.join(folder, "agy-gitconfig")
    text = "[include]\n\tpath = \"%s\"\n[include]\n\tpath = \"%s\"\n" % (xdg.replace("\\", "\\\\").replace('"', '\\"'),
                                                              dot.replace("\\", "\\\\").replace('"', '\\"'))
    try:
        os.makedirs(folder, mode=0o700, exist_ok=True)
        tmp = "%s.%d" % (both, os.getpid())
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, both)
    except OSError:
        return dot   # the home folder's file is git's winner where they disagree
    return both


def _wrap(path, argv, prompt, cwd):
    """The wrapper, in the detached grandchild: _wrap_run, and an end written whatever it raised (a byte agy printed
    that is no UTF-8 once ended the loop with no end, and dispatch polled a dead run: agy-road's round 1)."""
    try:
        _wrap_run(path, argv, prompt, cwd)
    except BaseException as e:   # noqa: BLE001 — the grandchild has nobody to tell but its record
        cur = _load(path) or {}
        if not cur.get("ended"):
            pid = cur.get("pid")
            if cur.get("mode") == "pass" and isinstance(pid, int) and not isinstance(pid, bool):
                # a pass's group, whether or not agy still runs: its shells and tools run unsandboxed, and the
                # reaper thread dies with this process (the landing review, 2026-12-19)
                _end_group(pid)
            elif _running(cur):
                try:
                    os.kill(pid, signal.SIGTERM)
                except OSError:
                    pass
            why = "the wrapper failed (%s: %s): agy ended" % (type(e).__name__, str(e)[:200])
            _update(path, ended=time.time(), exit=cur.get("exit") if cur.get("exit") is not None else 1, status="ERROR",
                    error=why, end_reason=why)
        raise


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


def _wrap_run(path, argv, prompt, cwd):
    """The harness keeps its caller's home and the adapter's environment rules, through Box, with the render relay
    on macOS (or where linux-relay says on)."""
    import vendorbox
    rr = _renderrelay()
    binary = rr.broker_chrome(drop=vendorbox.RELAY_KEYS) if rr else None
    with vendorbox.Box(vendorbox.Spec(
        "agy", cwd, temp="agy-tmp." if binary else None,
        broker=(lambda folder, roots: rr.Broker(folder, roots, binary)) if binary else None
    )) as box:
        if binary:
            box.render(roots=rr.turn_roots(cwd, box.temp))
        return _stream_run(path, argv, prompt, cwd, box)


def _deadline_s(req):
    """`--timeout S` as seconds, or None: the wrapper ends agy past it (_stream_run), as codex's wrapper does. Only a
    pass takes one (harness's usage line); every other run here is bounded by its caller, as before. A pass given
    none still has a bound, HARNESS_AGY_TIMEOUT else two hours, as codex's _timeout falls back: its column turns
    agy's own print timeout off and the run has no sandbox (the landing review, 2026-12-18)."""
    if req.get("mode") != "pass":
        return None
    for v in (req.get("timeout"), os.environ.get("HARNESS_AGY_TIMEOUT"), PASS_TIMEOUT_S):
        try:
            v = float(v or 0)
        except (TypeError, ValueError):
            continue
        if v > 0:
            return v
    return None


PASS_TIMEOUT_S = 7200


def _pass_reaper(p, box):
    """A pass's watcher: once agy exits, its leftovers end at once. A pass's agy runs in a process group of its own
    (_stream_run), so box.stop sends that group TERM, then KILL: the shells and tools agy started, which outlive its
    exit or its SIGTERM (harness stop) and would keep the wrapper's read of agy's stdout, and so the run, open with
    no bound — one that ignores TERM included. The Claude pass's `capped` and Codex's pass kill their whole group
    alike (the landing review, 2026-12-19). A leftover that leaves the group itself (setsid) escapes it, as it
    escapes Codex's."""
    def run():
        p.wait()
        box.stop(p, wait=_wait("HARNESS_AGY_KILL_GRACE", 10))
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


def _end_group(pgid):
    """Process group PGID (a pass's agy leads it) TERMed, given HARNESS_AGY_KILL_GRACE seconds while a member is
    left, then KILLed; never raises. A group already empty has nothing to end."""
    grace = time.time() + _wait("HARNESS_AGY_KILL_GRACE", 10)
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pgid, sig)
        except OSError:
            return
        while sig == signal.SIGTERM and time.time() < grace:
            try:
                os.killpg(pgid, 0)
            except ProcessLookupError:
                return
            except OSError:
                pass
            time.sleep(0.2)


def _pass_mark(env=None):
    """The unattended marker a pass's agy carries (both names, vendorbox.turn_env): the caller's own, else `weekly-pass`.
    A pass is unattended whoever starts it — nobody answers its turn — so the guards that key on the marker answer its
    tool calls as they answer any unattended run's: the checkpoint hook's vendor deny list (a push, gh, ssh, pr ready
    and merge, the queue's verbs) and vendor_hook's, and every road standing for a person's yes (autofinish-run
    --merge) refuses it. The Claude pass had these as weekly-run's --disallowedTools; Codex's pass gets its marker
    from codex.caller_unattended (the landing review, 2026-12-18)."""
    env = os.environ if env is None else env
    return next((env[n] for n in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED") if env.get(n)), None) or "weekly-pass"


def _gh_gate():
    """lib/ghgate.py, or None standalone, with no core to hold a run record. bin/harness loads this file under its bare name
    and has that lib on the path: a folder worked out from the bare name would be one near the caller's."""
    lib = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "lib")
    if os.sep in __file__ and lib not in sys.path:
        sys.path.insert(1, lib)   # cq: path-load wharf-runs' own lib helper
    try:
        import ghgate
        return ghgate
    except ImportError:
        return None


def _stream_run(path, argv, prompt, cwd, box):
    """agy as the wrapper's child; the prompt goes in once agy's init came (and, when the pick named an e-mail, once
    agy's log names it); the record kept from the stream. An agy that prints no `init` within _init_wait() is
    killed and the run ended failed with that reason."""
    rec = _load(path) or {}
    events = open(rec["events"], "a")
    err = open(rec["log"], "a")
    env = box.environ(_child_env(rec.get("login_home"), keep=PASS_KEEP if rec.get("mode") == "pass" else (),
                                 owner_shell=rec.get("mode") == "pass", child_id=rec.get("resumed_from")),
                      mark=_pass_mark() if rec.get("mode") == "pass" else None, keep_dispatch=True)
    gated = _gh_gate() if rec.get("mode") != "pass" else None   # a pass has no sandbox to leave
    if rec.get("mode") == "pass":
        env["REGATTA_GH_PASS_READS"] = "1"
    if gated:
        env = gated.enter(env, cwd)
    try:
        p = box.run(argv, group=rec.get("mode") == "pass", stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, text=True,
                    encoding="utf-8", errors="replace", env=env)
    except OSError as e:
        _update(path, ended=time.time(), exit=127, end_reason="could not start %s: %s" % (argv[0], e))
        return
    if gated:
        gated.stamp(p.pid, cwd, rec.get("gh_start"), env)
    if rec.get("mode") == "pass":
        _pass_reaper(p, box)
    # the wrapper's start beside its pid: dispatch's poll judges it as agy's, so a reused pid never keeps it alive
    _update(path, pid=p.pid, proc_start=_pstart(p.pid), wrapper=os.getpid(), wrapper_start=_pstart(os.getpid()))
    if rec.get("mode") == "pass" and _stop_marker(path):
        # a stop that came before this pid was recorded (stop() wrote its marker and signalled nothing): agy ends
        # here, nothing sent (the landing review, 2026-12-19)
        box.stop(p, wait=_wait("HARNESS_AGY_KILL_GRACE", 10))
    late, inited = [], []
    gate = threading.Lock()

    def no_init():
        with gate:   # init seen first: the prompt is the read loop's, and no kill follows (the finish review)
            if inited:
                return
            late.append(True)
            try:
                p.kill()
            except OSError:
                pass
    watchdog = threading.Timer(_init_wait(), no_init)
    watchdog.daemon = True
    watchdog.start()
    deadline = None
    if rec.get("timeout"):
        def past():   # agy's own --print-timeout is 0 in a pass: this is its one bound
            _update(path, ending="past its --timeout of %g s: stopped" % rec["timeout"])
            # TERM, the grace, then KILL: to agy's whole group in a pass (_stream_run), to agy alone otherwise
            box.stop(p, wait=_wait("HARNESS_AGY_KILL_GRACE", 10))
        deadline = threading.Timer(float(rec["timeout"]), past)
        deadline.daemon = True
        deadline.start()
    text, turns = "", 0
    for line in p.stdout:
        events.write(line)
        events.flush()
        try:
            e = json.loads(line)
        except ValueError:
            continue
        ev = e.get("event") if isinstance(e, dict) else None
        if ev == "init":
            with gate:
                watchdog.cancel()
                inited.append(True)
                killed = bool(late)
            if killed:   # killed already: no prompt goes to a process past its deadline
                continue
            why = None
            if rec.get("mode") == "pass" and _stop_marker(path):
                why = _stop_marker(path)   # stopped while it started: no prompt goes in
            elif rec.get("mode") != "pass":   # a pass has no sandbox to confirm (fence.AGY_USE's pass column)
                with open(rec["log"], errors="replace") as log:
                    why = sandbox_log_why(rec["agy_log"], log.read())
            if why:
                _update(path, refused=True, ending=why)
                p.stdin.close()
                p.terminate()
                continue
            want = rec.get("email") or ""
            seen = _who(rec["agy_log"], _wait("HARNESS_AGY_WHO_WAIT", 5) if want else 0)
            _update(path, thread=e.get("conversation_id"), seen=seen, updated=time.time())
            if want and (seen or "").lower() != want.lower():
                # nothing sent: no turn runs, nobody's quota is spent; the run ends here
                _update(path, refused=True, ending="the native agy login is %s, not %s, the login account pick "
                        "named: nothing sent" % (seen or "unknown", want))
                try:
                    p.stdin.close()
                except OSError:
                    pass
                p.terminate()
                continue
            try:
                p.stdin.write(json.dumps({"event": "user", "message": {"role": "user", "content": prompt}}) + "\n")
                p.stdin.close()
            except OSError:
                pass
            _update(path, sent=True, updated=time.time())
        elif ev == "step_update":
            s = e.get("step_update") or {}
            if s.get("step_type") == "agent_response":
                if s.get("text_delta"):
                    text += s["text_delta"]
                if s.get("state") == "DONE" and text.strip():
                    _update(path, last_message=text[-TEXT_CAP:], updated=time.time())
                    text = ""
            else:
                _update(path, updated=time.time())
        elif ev == "result":
            r = e.get("result") or {}
            turns = r.get("num_turns") or turns
            kw = dict(status=r.get("status"), turns=turns, usage=r.get("usage"), updated=time.time(),
                      denied_actions=r.get("denied_actions") or None)
            if (r.get("response") or "").strip():
                kw["last_message"] = r["response"][-TEXT_CAP:]
            if r.get("error"):
                kw["error"] = str(r["error"])[:500]
            _update(path, **kw)
    code = p.wait()
    watchdog.cancel()
    if deadline:
        deadline.cancel()
    cur = _load(path) or {}
    if late and not cur.get("thread"):
        why = "agy printed no init event in %g s: killed, nothing sent" % _init_wait()
        _update(path, ended=time.time(), exit=code, status="ERROR", error=why, end_reason=why)
        return
    if not cur.get("thread"):
        try:
            with open(rec["log"], errors="replace") as f:
                tail = f.read()[-500:].strip()
        except OSError:
            tail = ""
        _update(path, error=cur.get("error") or tail or None)
    ending = cur.get("ending") or _stop_marker(path)
    _update(path, ended=time.time(), exit=code, ending=ending, end_reason=ending or "exit %d" % code)


def _detach(fn):
    pid = os.fork()
    if pid:
        _, status = os.waitpid(pid, 0)
        if not os.WIFEXITED(status) or os.WEXITSTATUS(status):
            raise OSError("the detaching child ended with status %d" % status)
        return
    code = 0
    try:
        os.setsid()
        if os.fork():
            os._exit(0)
        null = os.open(os.devnull, os.O_RDWR)
        for fd in (0, 1, 2):
            os.dup2(null, fd)
        fn()
    except BaseException:   # noqa: BLE001 — the grandchild has nobody to tell but its record
        code = 1
    os._exit(code)


def _claim(stem):
    """(base, run id): run files of their own — a short id in the name, the .json made exclusively."""
    while True:
        rid = uuid.uuid4().hex[:12]
        base = "%s-%s" % (stem, rid[:6])
        try:
            os.close(os.open(base + ".json", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644))
            return base, rid
        except FileExistsError:
            continue


def _stop_marker(path):
    """`harness stop`'s reason, in a file of its own beside the record (the wrapper owns the record's writes)."""
    try:
        with open(path[:-len(".json")] + ".stop", errors="replace") as f:
            return f.read().strip() or None
    except OSError:
        return None


def _preflight(ctx, req):
    """The refusals of this file that need no worktree and no login (exit 2): the prompt's size, the mode key, the
    wall, the sandbox flag. Returns the mode. They run before the pick, which may probe a login live (main's order);
    the guards entry is judged in the picked home after it (_picked_guards). A pass meets the size alone and returns
    no mode: its column has neither a mode nor a sandbox, and it is the owner's own job (the module docstring)."""
    if len((req.get("prompt") or "").encode("utf-8")) > PROMPT_CAP:
        ctx.fail("the prompt is over %d KB: hand agy its brief by path (agy -p cut one at about 187 KB without a word)"
                 % (PROMPT_CAP // 1024), 2)
    if req.get("mode") == "pass":
        # a core from before the pass column refuses by name here, before the pick and the record, never a KeyError
        # from _argv after both (the landing review's fix round, 2026-12-22)
        try:
            old = "pass" not in _fence().AGY_USE
        except RuntimeError as e:
            ctx.fail("%s — nothing started" % e, 2)
        if old:
            ctx.fail("the core predates the fence's pass use (fence.py's AGY_USE has no such column): update the "
                     "regatta plugin — nothing started", 2)
        # Linux: D1-B holds for the pass too (the landing review, 2026-12-18): a node's own user, which holds the
        # owner's knowledge repos, the Claude logins and the gh token, never runs agy, sandbox or none
        why = builder_wall(receipt=os.environ.get("HARNESS_AGY_RECEIPT") or None)
        if why:
            ctx.fail("%s — nothing started" % why, 2)
        return None
    run_mode, why = mode()
    if why:
        ctx.fail("agy: %s — nothing started" % why, 2)
    # Linux: the same wall the vendor launcher's road meets (D1-B); a node's own user never runs agy through here
    why = builder_wall(receipt=os.environ.get("HARNESS_AGY_RECEIPT") or None)
    if why:
        ctx.fail("%s — nothing started" % why, 2)
    why = sandbox_flag()
    if why:
        ctx.fail("agy sandbox: %s — nothing started" % why, 2)
    return run_mode


def _picked_guards(ctx, req):
    """The guards entry in the home the pick named (the native home where no row was picked)."""
    why = _guards_why(req.get("_login_home"))
    if why:
        ctx.fail("%s — nothing started" % why, 2)


def _start(ctx, req, cwd, name, account, email, run_mode, conversation=None):
    env = _child_env(req.get("_login_home"))
    if req.get("_login_home"):
        import login_road
        why = login_road.shadow_refusal(VENDOR, env)
        if why:
            ctx.fail(why, 2)
        why = _guards_why(req["_login_home"])
        if why:
            ctx.fail(why, 2)
    use = "pass" if req.get("mode") == "pass" else None
    why = None if use else sandbox_probe(env, cwd=cwd)
    if why:
        ctx.fail("agy sandbox: %s — nothing started" % why, 2)
    # read before agy first runs here; a resumed conversation keeps its first turn's, and none where that kept none
    gated = _gh_gate() if not use else None
    gh_start = req.get("_gh_start") if conversation else gated.start(cwd) if gated else None
    os.makedirs(_runs_dir(), exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    base, rid = _claim(os.path.join(_runs_dir(), "%s-%s-%s" % (HARNESS, stamp, re.sub(r"[^A-Za-z0-9.-]+", "-", name))))
    path = base + ".json"
    _save(path, {"harness": HARNESS, "run": "agy-run-" + rid, "name": name, "cwd": cwd,
                 "repo": req.get("repo"), "branch": _git(cwd, "symbolic-ref", "--short", "-q", "HEAD"),
                 "model": req.get("model"), "effort": req.get("effort"),
                 "effort_run": effort_for(req.get("model"), req.get("effort")), "started": time.time(),
                 "events": base + ".jsonl", "log": base + ".log", "agy_log": base + ".agy.log",
                 "resumed_from": conversation, "account": account, "email": email, "sandbox": not use,
                 "mode": use or run_mode, "gh_start": gh_start,
                 "login_home": req.get("_login_home"), "timeout": _deadline_s(req),
                 "dispatched": os.environ.get("HARNESS_DISPATCHED") or None})
    getattr(ctx, "registered", lambda: None)()   # this record counts the run now: harness's own-cap reservation goes
    argv = _argv(req, base + ".agy.log", run_mode, conversation, use=use)
    _detach(lambda: _wrap(path, argv, req["prompt"], cwd))
    # the conversation id is agy's (its init event), read back, never made up here; the start counts once the
    # prompt went in, or the run ended without it. The wait covers the wrapper's init deadline and its login check
    wait = max(_wait("HARNESS_START_WAIT", 30), _init_wait() + _wait("HARNESS_AGY_WHO_WAIT", 5) + 5)
    end = time.time() + wait
    while time.time() < end:
        rec = _load(path) or {}
        if rec.get("sent") or rec.get("ended"):
            break
        time.sleep(0.25)
    rec = _load(path) or {}
    if not rec.get("sent") and not rec.get("ended"):
        # the wrapper missed its own deadline (it died, or agy outlived its kill): end it here, failed
        if _running(rec):
            try:
                os.kill(rec["pid"], signal.SIGKILL)
            except OSError:
                pass
        why = "agy neither started nor ended within %g s: killed, nothing sent" % wait
        _update(path, ended=time.time(), exit=rec.get("exit") if rec.get("exit") is not None else -9,
                status="ERROR", error=why, end_reason=why)
        ctx.fail("agy did not start: %s (log %s)" % (why, rec.get("log")), 1)
    if rec.get("refused"):
        while time.time() < end and not (_load(path) or {}).get("ended"):
            time.sleep(0.25)
        ctx.fail(rec.get("ending"), 2)
    if rec.get("ended") and not rec.get("sent"):
        ctx.fail("agy did not start: %s (log %s)" % (rec.get("error") or rec.get("end_reason"), rec.get("log")), 1)
    return _run_record(ctx, path, _load(path) or rec)


def run(ctx, req):
    """V1: agy in print mode under the wrapper, in --cwd (a claude/* worktree, as every run here)."""
    if req.get("branch") or req.get("on"):
        ctx.fail("agy run takes --prompt in --cwd (a worktree); a seeded branch goes `dispatch BRANCH --harness agy`", 2)
    if req.get("runner"):
        ctx.fail("an agy run is agy under this harness's own wrapper; no --runner (Orca's agy agent is orca-vendors S2)", 2)
    if req.get("agent") not in (None, "", "agy"):
        ctx.fail("--harness agy runs agy, not --agent %s" % req["agent"], 2)
    asked = req.get("account") if req.get("account") not in (None, "", "auto") else None
    if asked and req.get("mode") != "pass":
        ctx.fail("agy picks its login itself (bin/account pick --provider antigravity); --account %s is not taken" % req["account"], 2)
    for k in ("ephemeral", "headless"):
        if req.get(k):
            ctx.fail("--%s is not an agy run's: agy runs in print mode, its record kept" % k, 2)
    cwd = req.get("cwd")
    if not cwd or not req.get("prompt"):
        ctx.fail("agy run needs --cwd (a claude/* worktree) and --prompt or --prompt-file", 2)
    run_mode = _preflight(ctx, req)
    if req.get("mode") == "pass" and req.get("pass_checkout"):
        # the primary checkout on its primary branch, as bin/harness's guard judged it (pass_checkout)
        top = req["pass_checkout"]
        branch = _git(top, "symbolic-ref", "--short", "-q", "HEAD") or ""
    else:
        branch, top = _worktree(ctx, cwd)
    account, email = _pick(ctx, req, cwd, prefer=asked)
    if asked and account != asked:
        # preference, never a hard pin: account pick's own rules (room, a tenant's logins, the fence's `owns`) decide
        ctx.warn("--account %s: account pick names %s, not it (no room, or not this repo's): using %s"
                 % (asked, account, account))
    _picked_guards(ctx, req)
    name = req.get("name") or re.sub(r"^\d{4}-\d{2}-\d{2}-", "", branch.rsplit("/", 1)[-1])
    return _start(ctx, req, top, name, account, email, run_mode)


def resume(ctx, rec, req):
    """V2: the conversation's next turn, `--conversation <id>`, on the login it ran on."""
    tid = rec.get("session_id")
    native = rec.get("native") or {}
    if req.get("fork"):
        ctx.fail("agy has no fork of a conversation: resume it, or start a new run", 2)
    if not tid or str(tid).startswith("agy-run-"):
        ctx.fail("this run has no agy conversation id (it never started): nothing to resume", 2)
    if rec.get("state") not in _FINAL:
        ctx.fail("%s is live (%s): stop it first (harness stop %s)" % (tid, rec.get("state"), tid), 2)
    cwd = rec.get("cwd")
    if not cwd or not os.path.isdir(cwd):
        ctx.fail("%s's directory %s is not here: nothing to resume in" % (tid, cwd), 2)
    if not req.get("prompt"):
        ctx.fail("agy resume needs --prompt or --prompt-file", 2)
    run_mode = _preflight(ctx, req)
    _, top = _worktree(ctx, cwd)
    account, email = _pick(ctx, req, cwd, prefer=rec.get("account"))
    _picked_guards(ctx, req)
    if rec.get("account") and account != rec["account"]:
        ctx.fail("%s ran on %s; the pick now gives %s — a conversation stays on its login" % (tid, rec["account"], account), 2)
    if native.get("login_home") and os.path.realpath(req.get("_login_home") or "") != os.path.realpath(native["login_home"]):
        ctx.fail("a conversation stays in its original login home", 2)
    name = req.get("name") or native.get("topic") or rec.get("title") or str(tid)[:8]
    name = re.sub(r"[^A-Za-z0-9-]+", "-", name).strip("-")[:60] or str(tid)[:8]
    req = dict(req, _gh_start=(_load(native.get("run") or "") or {}).get("gh_start"),
               repo=req.get("repo") or native.get("repo"), model=req.get("model") or rec.get("model"),
               # the effort first asked (native's requested_effort): the record's `effort` is the one run, which the
               # old model's name capped, and a resume on another model is capped again by its own name
               effort=req.get("effort") or native.get("requested_effort") or rec.get("effort"))
    return _start(ctx, req, top, name, account, email, run_mode, conversation=tid)


def stop(ctx, rec):
    """V5: SIGTERM to the run's agy — its pid and start time checked first — then the record once the wrapper wrote
    the end (agy answers SIGTERM with a `result` of error "interrupted"). A pass's agy runs in a group of its own, so
    TERM goes to that group; where agy has exited and the wrapper still reads (a leftover holds its stdout), the
    reaper ended the group already: the marker and the wait for the end follow, never a refusal of a run _run_record
    calls live, nor a signal to a freed pgid (the landing review, 2026-12-19)."""
    path = (rec.get("native") or {}).get("run")
    if not path:
        ctx.fail("%s is no harness run: end it where it runs" % rec.get("session_id"), 2)
    cur = _load(path) or {}
    if rec.get("state") not in _FINAL and not cur.get("ended"):
        is_pass = cur.get("mode") == "pass"
        alive = _running(cur)
        # a pass whose wrapper has not recorded agy's pid yet: the marker alone, which the wrapper reads once it has
        # (_stream_run), so a stop while it starts ends it before any prompt (the landing review, 2026-12-19)
        unrecorded = is_pass and not isinstance(cur.get("pid"), int)
        if not alive and not unrecorded and not (is_pass and _wrapper_running(cur)):
            ctx.fail("%s: its agy (pid %s) is not the process the run started; nothing signalled" % (rec.get("session_id"), cur.get("pid")), 1)
        with open(path[:-len(".json")] + ".stop", "w") as f:
            f.write("stopped by harness stop\n")
        try:
            if unrecorded:
                # the pid may have come between the read above and the marker: then its group gets the TERM too
                now = _load(path) or {}
                if isinstance(now.get("pid"), int) and _running(now):
                    os.killpg(now["pid"], signal.SIGTERM)
            elif is_pass and alive:
                # agy's group (its pid names it); a group already empty, or one whose exited leader macOS answers
                # EPERM for (traps-portable), has nothing to end
                os.killpg(cur["pid"], signal.SIGTERM)
            elif is_pass:
                # agy gone, the wrapper still reading: the reaper reaped agy and ended its group already, so its pgid
                # is free and no signal goes to it (a reused pgid would be another's); the marker and the wait alone
                pass
            else:
                os.kill(cur["pid"], signal.SIGTERM)
        except (ProcessLookupError, PermissionError) as e:
            if not is_pass:
                ctx.fail("SIGTERM to %s: %s" % (cur["pid"], e), 1)
        except OSError as e:
            ctx.fail("SIGTERM to %s: %s" % (cur["pid"], e), 1)
        end = time.time() + _wait("HARNESS_START_WAIT", 30)
        while time.time() < end and not (_load(path) or {}).get("ended"):
            time.sleep(0.25)
    final = _load(path) or cur
    out = _run_record(ctx, path, final)
    out["last_message"] = final.get("last_message")
    return out
