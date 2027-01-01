#!/usr/bin/env python3
"""attention — the one definition of an interruption, and the log of the ones no transcript keeps.

An interruption is anything that takes the owner's attention away from what the owner chose to look at:
a question, a dialog, a step for the owner's hands (the owner, 2026-10-10: "they're all attention grabbers";
"pasting stuff to terminal, and asking me to log in and do something counts too"; "align this with
the interruption definition … they all have the same class"). CHANNELS below is the class —
bin/interruptions counts it, and bin/asklib.py (the session-asks board) imports it (`import attention`
with hooks/ on sys.path) rather than define their own.

As a hook, wired on PermissionRequest and Notification (bootstrap.sh --hooks), it appends one
line per event to <log dir>/attention/<yyyy-mm>.jsonl, the core's log dir (`regatta/log-dir`;
outside git, like the transcripts). Other writers append there through record(); every line has the same shape:

  {"ts": ISO-8601 with offset, "event": str, "type": str, "tool": str, "detail": str ≤ 300,
   "session": first 8 of the session id, "cwd": str, "login": config dir name}

A confidential scope's session keeps no words here: its `detail` reads CONFIDENTIAL (record()).

What fires (sessionpipe 0.5.0's parser and its outbox, read 2026-10-10): PermissionRequest for
every permission dialog, AskUserQuestion's included; Notification with `notification_type`
permission_prompt (the same dialog again, when it sits), idle_prompt ("waiting for your input"),
elicitation_dialog, and others (an auto-mode setup proposal). The log keeps all of them; the
reader decides what counts: NOTICE_TYPES below, the ones that ask the owner for something. Claude Code
2.1.296 emits 14 types (strings in the binary, review 2026-10-11); agent_completed,
elicitation_complete/_response and auth_success are reports or repeats, not asks. The trust dialog fires nothing — it shows before any hook can run.

On UserPromptSubmit, Stop and PostToolUse of a question (ANSWERS) it is the owner's clock instead (owner_time(); the daily
report's time, docs/owner-time-2026-12-29.md): one line of numbers per event of a confidential scope's session, in
<log dir>/owner-time/prompts-<yyyy-mm>.jsonl, since nothing outside a scope may read its transcripts afterwards. An open session is
read from its transcript and gets no line.

**Never prints** as a hook in an attended session: a PermissionRequest hook's stdout is a decision,
and an empty one leaves the dialog to the owner. In an unattended session (`CLAUDE_UNATTENDED` /
`REGATTA_UNATTENDED`), where `attention.py` is wired on every PermissionRequest (with no matcher),
any non-worktree PermissionRequest is refused with `UNATTENDED_DENY` so neither the run nor any
`Agent`-spawned subagent hangs waiting on an interactive permission dialog. Never exits non-zero:
exit 2 there would deny the tool. Python 3.9, stdlib only.
"""
import datetime as dt
import json
import os
import subprocess
import sys
import time
from pathlib import Path

UNATTENDED_DENY = "refused: unattended run, no one to approve; take another road"


def unattended():
    return bool(os.environ.get("CLAUDE_UNATTENDED") or os.environ.get("REGATTA_UNATTENDED"))


def _worktree_approvable(data):
    """True when wharf's worktree_allow.py approves this PermissionRequest: attention.py runs beside
    it on every PermissionRequest, so an unattended run's valid EnterWorktree/ExitWorktree stays
    allowed while every other prompt is refused."""
    tool = data.get("tool_name")
    if tool not in ("EnterWorktree", "ExitWorktree"):
        return False
    try:
        wa = Path(__file__).resolve().parents[2] / "wharf" / "hooks" / "worktree_allow.py"
        if wa.is_file():
            import importlib.util as u
            sp = u.spec_from_file_location("worktree_allow", str(wa))
            mod = u.module_from_spec(sp)
            sp.loader.exec_module(mod)
            return bool(mod.approvable(tool, data.get("tool_input"), data.get("cwd")))
    except Exception:  # cq: broad-silent wharf's worktree_allow is a peer hook: its failure falls to the local rule below
        pass
    inp = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else {}
    return not (tool == "ExitWorktree" and inp.get("action") == "remove" and inp.get("discard_changes"))



def _core():
    """The core's common module; None where no core is found (find_core exits 2, and exit 2 here would deny
    the tool). One that is found and will not load raises: _log_dir and _confidential each say what that costs."""
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "lib"))
        import find_core
        hooks = find_core.hooks()
    except (Exception, SystemExit):  # cq: broad-except a hook with no core still logs its event
        return None
    sys.path.insert(0, hooks)
    import common
    return common


def _log_dir():
    """$ATTENTION_LOG_DIR, else attention/ in the core's log dir. A core that cannot be found or
    loaded never costs the hook its run: the core's own default stands in, and the event is still logged."""
    if os.environ.get("ATTENTION_LOG_DIR"):
        return Path(os.environ["ATTENTION_LOG_DIR"])
    try:
        return _core().LOG_DIR / "attention"
    except (Exception, SystemExit):
        return Path.home() / ".local" / "state" / "regatta" / "attention"


def __getattr__(name):
    """LOG_DIR, on first use: a prompt's event forks before the core is loaded, so the prompt does not wait for it."""
    if name != "LOG_DIR":
        raise AttributeError(name)
    return globals().setdefault(name, _log_dir())


# The class: channel → (where its records come from, its kinds). `predictable` = the owner took the
# pick offered, the waste the weekly dream turns into a default (DESIGN.md, number 6).
CHANNELS = {
    "ask": ("transcripts: AskUserQuestion tool_use + its answers",
            ("recommended", "other-option", "free-text", "declined", "unranked", "superseded")),
    "memo": ("docs: a `➤ Answer:` D-item that reached the owner (bench/decisions/corpus.py)",
             ("recommended", "overruled", "question", "superseded")),
    "handoff": ("transcripts: a reply asking for the owner's hands",
                ("paste", "login", "window", "handback")),
    "repeat": ("transcripts: a Stop hook's block that sent the reply round again — one more model run, "
               "and with `whole` the same answer on screen twice (bin/paste-paths' block_reason)",
               ("whole", "lines", "other", "unattended", "unknown")),
    "permission": ("this log: event PermissionRequest, tool not AskUserQuestion", ("<tool name>",)),
    "notice": ("this log: event Notification, type in NOTICE_TYPES", ("<notification type>",)),
    "relay": ("this log: event Relay, written by bin/asklib.py through record()",
              ("answered", "escalated")),
    "gate": ("this log: event StopGate, written by keel's paste-paths --stop-hook through record()",
             ("manager", "deliverable:sent", "deliverable:doc", "deliverable:keel line")),
    "trust": ("state, not events: repos untrusted per login (bin/trust-projects --check)", ("<login>",)),
}
# relay: a run's question sent to its skipper. `answered` — the skipper settled it without the owner:
# an interruption avoided, counted apart from the total; `escalated` — it went on to the owner, who then
# sees it through another channel (ask, handoff), so it is not added to the total a second time.
RELAY_KINDS = CHANNELS["relay"][1]
# gate: a shown correction from keel's Stop hook — `manager` for the old role wording in workflow prose,
# or `deliverable:<sent|doc|keel line>` for a turn deliverable missing from the final message. Not in the
# total: the block is already counted in `repeat`.
GATE_KINDS = CHANNELS["gate"][1]
NOTICE_TYPES = {"elicitation_dialog", "elicitation_url_dialog", "agent_needs_input", "worker_permission_prompt"}


CONFIDENTIAL = "(confidential)"
GIT_TIMEOUT = 10   # the shorter of the core's two (its worktree listing's); it reads a git that timed out as "nothing here"


def _git_silent(core, p):
    """True when git says neither which checkout folder P is in nor that it is in none: no git, a stall, an error.
    The core's resolver reads each of those as "in none", so a worktree outside its scope's folders reads open."""
    if not os.path.isdir(p):
        return False   # gone, or another host's: its path is all there is to judge
    try:
        r = subprocess.run(["git", "-C", p, "rev-parse", "--git-common-dir"], capture_output=True, text=True,
                           timeout=GIT_TIMEOUT, env=dict(core._git_clean_env(), LC_ALL="C"))
    except (OSError, subprocess.SubprocessError):
        return True
    # "(or any" is git's word for a folder in no repo; a worktree whose admin folder is gone says the rest of the phrase
    return r.returncode != 0 and "not a git repository (or any " not in r.stderr


def _confidential(*paths, about=""):
    """Whether a row about PATHS (its cwd, the session's project dir) or written from this folder keeps no words:
    one of them is in a confidential scope, or that cannot be told — a torn registry, a core that will not load, a
    raise, a git that gave no answer. No core, no registry or no such scope: written whole. This log sits outside
    every scope. The core keeps its own git's timeout to itself, so a step as long as the shortest one counts as one: a git
    slow enough that listing every confidential repo takes that long blanks an open row too, never the reverse. ABOUT:
    a folder the row is about, which cannot be told either when it is not here."""
    slow = []

    def timed(f, *a):
        began = time.monotonic()
        out = f(*a)
        slow.append(time.monotonic() - began >= GIT_TIMEOUT)
        return out
    try:
        core = _core()
        if core is None:
            return False
        reg, torn = core.read_registry()
        if torn or not core.confidential_scopes(reg=reg or {}):
            return torn
        if about and not os.path.isdir(about):
            return True
        scope_of = timed(core.scope_resolver, reg)
        judged = {os.path.abspath(os.path.expanduser(p)) for p in paths + (about, os.getcwd()) if p}
        return any(timed(scope_of, p) or _git_silent(core, p) for p in judged) or any(slow)
    except (Exception, SystemExit):  # cq: broad-except a scope that cannot be judged keeps no words
        return True


def record(event, type_="", tool="", detail="", session="", cwd="", now=None, about="", agent=False):
    """Append one line to the log. For writers other than the hook (bin/asklib.py: event "Relay",
    type_ one of RELAY_KINDS, detail the question, session the asking run's). ABOUT: another folder the
    detail is about, judged and never written (one not on this host: no words, where a confidential scope exists). Judging runs git and can stall.
    AGENT: a subagent's, in its session's name. Never raises."""
    try:
        now = now or dt.datetime.now().astimezone()
        cwd = cwd or os.getcwd()
        if detail and _confidential(cwd, os.environ.get("CLAUDE_PROJECT_DIR"), about=about):
            detail = CONFIDENTIAL
        row = {"ts": now.isoformat(timespec="seconds"), "event": event, "type": type_ or "", "tool": tool or "",
               "detail": (detail or "")[:300], "session": (session or "")[:8], "cwd": cwd,
               "login": Path(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude").name, **({"agent": True} if agent else {})}
        logs = globals().get("LOG_DIR") or __getattr__("LOG_DIR")
        logs.mkdir(parents=True, exist_ok=True)
        with open(logs / ("%s.jsonl" % now.strftime("%Y-%m")), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
        return True
    except Exception:
        return False


def detail(inp):
    """What was asked about, short: the command, the path or the URL — enough to name the allowlist rule."""
    if not isinstance(inp, dict):
        return ""
    for k in ("command", "file_path", "path", "url", "pattern", "skill"):
        v = inp.get(k)
        if isinstance(v, str) and v:
            return v
    return ""


ANSWERS = ("AskUserQuestion", "ExitPlanMode")


def owner_time(data, now):
    """One line {"at", "event", "session", "scope", "words", "typed"} of a confidential scope's session: when a prompt came,
    how many words the last reply had, when a question was answered. A session's digest, the scope's name and numbers; no word,
    title or folder. Nothing where no scope holds it, or which cannot be told. `typed` false: a launcher's or a notice."""
    event = {"UserPromptSubmit": "prompt", "Stop": "reply", "PostToolUse": "answer"}[data["hook_event_name"]]
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT") == "sdk-cli" or event == "answer" and data.get("tool_name") not in ANSWERS:
        return   # nobody sits at a `claude -p`
    core = _core()
    reg, torn = core.read_registry() if core else (None, True)
    if torn or not core.confidential_scopes(reg=reg or {}):
        return
    scopes = core.scope_resolver(reg).scopes
    held = sorted({s for p in (data.get("cwd"), os.environ.get("CLAUDE_PROJECT_DIR")) if p for s in scopes(p)})
    if not held or not data.get("session_id"):
        return
    import md_words
    import owner_sources
    import owner_transcripts
    import transcript
    text = owner_transcripts.INJECTED.sub("", str(data.get("prompt") or "")).strip()
    row = {"at": now.timestamp(), "event": event, "session": owner_transcripts.digest(data["session_id"]), "scope": held[0],
           "words": md_words.md_words(str(data.get("last_assistant_message") or "")) if event == "reply" else 0,
           "typed": event == "answer" or event == "prompt" and bool(text) and transcript.machine_start(text) in (None, "weekly")}
    folder = owner_sources.folder(core)
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / ("prompts-%s.jsonl" % now.strftime("%Y-%m")), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")


def _detached():
    """True in the process that is to write the row: a child of its own session, off the hook's pipes, so the hook
    ends at once (Claude Code acts on a hook's answer when its process ends). This one, where no child can be made."""
    try:
        if os.fork():
            return False
    except (AttributeError, OSError):
        return True
    os.setsid()
    null = os.open(os.devnull, os.O_RDWR)
    for fd in (0, 1, 2):
        os.dup2(null, fd)
    return True


def main():
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return
    if isinstance(data, dict):
        ev, now = data.get("hook_event_name") or "", dt.datetime.now().astimezone()
        if ev in ("UserPromptSubmit", "Stop", "PostToolUse"):
            if _detached():   # judging the scope may wait on git, and a prompt never does
                owner_time(data, now)
            return
        if ev == "PermissionRequest" and unattended() and not _worktree_approvable(data):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PermissionRequest",
                "decision": {"behavior": "deny", "message": UNATTENDED_DENY},
            }}), flush=True)
            if not _detached():   # judging the row's scope may wait on git: the refusal never does
                return
        record(ev, data.get("notification_type"), data.get("tool_name"),
               detail(data.get("tool_input")) or data.get("message") or "", data.get("session_id") or "",
               data.get("cwd"), now=now, agent=bool(data.get("agent_id")))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # cq: broad-silent the hook's boundary: a log line lost beats a dialog blocked
        pass
    sys.exit(0)
