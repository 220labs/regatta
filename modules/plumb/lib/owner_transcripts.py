"""What Claude Code's transcripts say of the owner's time: when they acted in a session, and how long its replies were.

    owner_transcripts.py open SINCE END ALARM            every transcript on this Mac that no confidential scope holds
    owner_transcripts.py scope NAME SINCE END ALARM      that scope's alone, from its own folder (day_attention starts it there)

Each prints one JSON answer of numbers: {"acts": [[at, kind, session]], "replies": [[at, session, words]], …}. A prompt or a
reply is read to be judged and counted, and never leaves this process. The open answer also carries, for the page, a
session's title, folder and branches, and which sessions name an idea note; a scope's carries a digest for each session and nothing else.

An act is one of
  typed      a `user` entry with the owner's text (not a tool's result, a meta or sidechain row, a task's notice), or a
             `queued_command` attachment in prompt mode from a human: what was typed while a turn ran, which gets no `user` entry
  answered   the result of an AskUserQuestion or ExitPlanMode call, unless a hook refused the call
  clicked    the first result of the tool a permission dialog was raised for (the attention log's PermissionRequest): the log
             says when the dialog came up, the result when it was gone. A long command answers after it ran, so late
  other      an interrupt, or a command the app ran itself (/model): somebody pressed it, and it is no message
Claude Code's `forkedFrom` marks a record a fork copied; the copy and its source share one uuid, counted once.

A reply is a turn's last whole response (`end_turn`): one per turn, however often a Stop hook sent it round again. Its
words are crew-report's md_words, a word in a code block or a table counting half.

A launcher's session (a dispatch run record, an `sdk-cli` entrypoint, or a first prompt that is dispatch's, autofinish's,
clock's, evolve's or the council's, by the core's transcript.machine_start) starts as nobody's: its replies are not read and a
prompt in a launcher's words is no act. From the owner's own first act in it on it is a session like any other, the reply they
answered included; until then nothing of it counts. An `sdk-cli` one has nobody at it and stays out. A session a launcher only
opened for the owner (a pickup tab, a skipper) is the owner's, less the launcher's own prompt.
"""
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import re
import signal
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STALE_PEER = 86400   # a mirrored host copied longer ago than this has not been read for the day
LEAD = 3600          # read this much before the first window: a run may reach over its edge
# Blocks the app, a hook or the harness puts in a prompt beside the owner's words.
INJECTED = re.compile(
    r"<(ide_[a-z_]+|system-reminder|browser_instruction|local-command-[a-z]+|bash-stdout|bash-stderr|task-notification"
    r"|user-prompt-submit-hook|teammate-message|agent-message|cross-session-message|scheduled-task)(?:\s[^>]*)?>"
    r"[\s\S]*?</\1>")
ASKS = ("AskUserQuestion", "ExitPlanMode")
SELF_ANSWERED = ("AskUserQuestion", "EnterWorktree", "ExitWorktree")   # a dialog counted as an ask, or that a hook answers
NOTE = re.compile(r"\bideas/([\w.-]+)\.md\b")   # an idea note a prompt names
REFUSED = ("The user doesn't want", "User declined", "User rejected")   # an error result that is the owner's no


def digest(session):
    return hashlib.sha256(session.encode("utf-8", "replace")).hexdigest()[:12]


def load(name):
    """A tool of this module's bin/ as a module."""
    loader = importlib.machinery.SourceFileLoader("owner_" + name.replace("-", "_"), str(HERE.parent / "bin" / name))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(mod)   # cq: path-load a bin/ tool has no .py name
    return mod


def _text(content):
    """(the text blocks of a message's content joined, whether it holds an image), or None for a tool's result."""
    if isinstance(content, str):
        return content, False
    if not isinstance(content, list):
        return None
    texts, image = [], False
    for block in content:
        if not isinstance(block, dict) or block.get("type") == "tool_result":
            return None
        if block.get("type") == "text" and isinstance(block.get("text"), str):
            texts.append(block["text"])
        image = image or block.get("type") == "image"
    return "\n".join(texts), image


def prompt(record, stamp):
    """(when, text, by a human, a message) of a record that carries a prompt, or None. `by a human` is Claude Code's own
    word for it where it gives one; a launcher's prompt reads human too, which machine_start settles. Not a message: an
    interrupt, or the echo of a command the app ran itself (/model), which carries no origin."""
    if record.get("isSidechain") or record.get("isMeta"):
        return None
    if record.get("type") == "user":
        if record.get("isCompactSummary") or record.get("isVisibleInTranscriptOnly"):
            return None
        message = record.get("message")
        origin, when = record.get("origin"), record.get("timestamp")
        got = _text(message.get("content")) if isinstance(message, dict) else None
    else:
        a = record.get("attachment")
        if record.get("type") != "attachment" or not isinstance(a, dict) or a.get("type") != "queued_command" \
                or a.get("commandMode") != "prompt" or a.get("isMeta"):
            return None
        origin, when = a.get("origin"), a.get("timestamp") or record.get("timestamp")
        got = _text(a.get("prompt"))
    if got is None:
        return None
    text = INJECTED.sub("", got[0]).strip()
    if not text and not got[1]:
        return None
    kind = origin.get("kind") if isinstance(origin, dict) else None
    human = kind in (None, "human") and record.get("turnOrigin") in (None, "human") and not record.get("hostSaysNotTyped")
    message = not (text.startswith("[Request interrupted") or text.startswith("<command-") and kind != "human")
    at = stamp(when) if isinstance(when, str) else None
    return None if at is None else (at, text, human, message)


class Reader:
    """The transcripts read so far. SHUT: whether a session's cwd is not this reader's to count. PERMITS: {the first 8
    characters of a session: [[when, tool]]}, the dialogs raised in it."""

    def __init__(self, intr, words, shut, permits=None):
        self.intr, self.words, self.shut, self.permits = intr, words, shut, permits or {}
        self.launched, self.silent = set(), set()   # by a launcher; and with nobody at it (sdk-cli)
        self.acts, self.replies = {}, {}            # {key: (copied, at, kind, session)}, {key: (copied, at, session, words)}
        self.about = {}                             # {session: {"title", "branches": {name: last act}, "cwds": {folder: its acts}, "notes"}}

    def scan(self, path, own=None):
        """Add PATH, whole or (False) not at all: a cwd in it is not this reader's. OWN: asked of its first cwd too."""
        got = _File(self, any(s in os.path.basename(path) for s in self.permits))
        with open(path, encoding="utf-8", errors="replace") as source:
            for line in source:
                if not got.line(line, own):
                    return False
        got.done()
        return True

    def answer(self, since, end):
        """What counts of [SINCE, END): (acts, replies) as [at, kind, session] and [at, session, words]."""
        acts, first = [], {}
        for _copied, at, kind, session in self.acts.values():
            if session in self.silent:
                continue
            first[session] = min(at, first.get(session, at))
            if since <= at < end:
                acts.append([at, kind, session])
        replies, before = [], {}
        for _copied, at, session, words in sorted(self.replies.values(), key=lambda r: r[1]):
            if session not in first:
                continue
            if session in self.launched and at < first[session]:   # the one the owner turned to is the last before the act
                before[session] = [at, session, words]
            elif since <= at < end:
                replies.append([at, session, words])
        return sorted(acts), sorted(replies + [r for r in before.values() if since <= r[0] < end])


class _File:
    """One transcript as it is read: nothing of it reaches the Reader until done()."""

    def __init__(self, reader, dialogs):
        self.r, self.first, self.placed, self.dialogs = reader, True, False, dialogs   # DIALOGS: one was raised in this file's session
        self.launched, self.silent, self.acts, self.replies = set(), set(), {}, {}
        self.asked, self.tools, self.about = {}, {}, {}
        self.last = None      # the turn's last whole response: [message id, key, copied, at, session, its texts]
        self.permits = {}

    def line(self, line, own):
        """False: this file is not the reader's."""
        if not self.placed and '"cwd"' in line:
            record = self._load(line)
            cwd = record.get("cwd") if record else None
            self.placed = isinstance(cwd, str)
            if self.placed and (self.r.shut(cwd) or own is not None and not own(cwd)):
                return False
        # the cheap filter: most of a transcript's bytes are tool results and the calls between them
        if '"assistant"' in line:
            if '"end_turn"' in line or '"stop_sequence"' in line or '"AskUserQuestion"' in line or '"ExitPlanMode"' in line \
                    or self.dialogs and '"tool_use"' in line:
                self._reply(self._load(line))
            return True
        if '-title"' in line and '"sessionId"' in line:
            self._title(self._load(line))
            return True
        if '"user"' not in line and '"queued_command"' not in line:
            return True
        if '"task-notification"' in line:
            if '"isSidechain":true' not in line:
                self._turn()
            return True
        if '"tool_result"' in line:
            if self.asked or self.tools:
                self._result(self._load(line))
            return True
        record = self._load(line)
        if not record or not isinstance(record.get("sessionId"), str):
            return True
        if isinstance(record.get("cwd"), str) and self.r.shut(record["cwd"]):
            return False
        self._prompt(record)
        return True

    @staticmethod
    def _load(line):
        try:
            record = json.loads(line)
        except (ValueError, RecursionError):   # a torn line: a session still writing, or a crash
            return None
        return record if isinstance(record, dict) else None

    def _turn(self):
        """A turn ended: its last response is the one read."""
        if self.last:
            _message, key, copied, at, session, texts = self.last
            self.replies[key] = (copied, at, session, self.r.words("\n".join(texts)))
        self.last = None

    def _act(self, record, at, kind, key=None):
        session, copied = record["sessionId"], "forkedFrom" in record
        key = key or (record["uuid"] if isinstance(record.get("uuid"), str) else (session, at))
        if key not in self.acts or self.acts[key][0] and not copied:
            self.acts[key] = (copied, at, kind, session)
        if isinstance(record.get("cwd"), str):
            self.about.setdefault(session, {}).setdefault("cwds", {}).setdefault(record["cwd"], set()).add(key)
        if isinstance(record.get("gitBranch"), str):
            self.about.setdefault(session, {}).setdefault("branches", {})[record["gitBranch"]] = at

    def _prompt(self, record):
        session = record["sessionId"]
        if record.get("entrypoint") == "sdk-cli":
            self.silent.add(session)
        got = prompt(record, self.r.intr.stamp)
        if got is None:
            return
        at, text, human, message = got
        start = self.r.intr.transcript.machine_start(text)
        # a fork's copied first prompt is its source's: the fork itself is whoever forked it
        if self.first and message and "forkedFrom" not in record:
            self.first = False
            if start in getattr(self.r.intr.transcript, "LAUNCHED", ()):   # an older core has none
                self.launched.add(session)
        if record.get("type") == "user":
            self._turn()
        for note in NOTE.findall(text):   # an idea's recording is this session's time, whoever started it
            self.about.setdefault(session, {}).setdefault("notes", set()).add(note)
        if human and (not start or start == "weekly"):
            self._act(record, at, "typed" if message else "other")

    def _reply(self, record):
        message = record.get("message") if record else None
        if not isinstance(message, dict) or record.get("isSidechain") or not isinstance(record.get("sessionId"), str):
            return
        content = [b for b in message.get("content") or () if isinstance(b, dict)] if isinstance(message.get("content"), list) else []
        for b in content:
            if b.get("type") == "tool_use" and b.get("name") in ASKS:
                self.asked[b.get("id")] = b["name"]
            elif b.get("type") == "tool_use" and record["sessionId"][:8] in self.r.permits:
                self.tools[b.get("id")] = b.get("name")
        at = self.r.intr.stamp(record.get("timestamp")) if isinstance(record.get("timestamp"), str) else None
        texts = [b["text"] for b in content if b.get("type") == "text" and isinstance(b.get("text"), str)]
        if at is None or not texts or message.get("stop_reason") not in ("end_turn", "stop_sequence") or message.get("model") == "<synthetic>":
            return
        if self.last and self.last[0] == message.get("id"):   # one message is written as a row per block
            self.last[3] = at
            self.last[5] += texts
        else:
            key = message.get("id") or record.get("uuid") or (record["sessionId"], at)
            self.last = [message.get("id"), key, "forkedFrom" in record, at, record["sessionId"], texts]

    def _result(self, record):
        message = record.get("message") if record else None
        if not isinstance(message, dict) or record.get("isSidechain") or not isinstance(record.get("sessionId"), str) \
                or not isinstance(record.get("timestamp"), str) or not isinstance(message.get("content"), list):
            return
        at = self.r.intr.stamp(record["timestamp"])
        for b in message["content"] if at is not None else ():
            if not isinstance(b, dict) or b.get("type") != "tool_result":
                continue
            said = _text(b.get("content"))
            theirs = not b.get("is_error") or bool(said and said[0].lstrip().startswith(REFUSED))
            if self.asked.pop(b.get("tool_use_id"), None) and theirs:
                self._act(record, at, "answered", ("result", b.get("tool_use_id")))
            tool = self.tools.pop(b.get("tool_use_id"), None)
            waiting = self.permits.setdefault(record["sessionId"], list(self.r.permits.get(record["sessionId"][:8], ()))) if tool else []
            due = [p for p in waiting if p[1] == tool and p[0] <= at]
            if due and theirs:
                self._act(record, at, "clicked", ("result", b.get("tool_use_id")))
            for p in due:
                waiting.remove(p)

    def _title(self, record):
        for kind, key, rank in (("custom-title", "customTitle", 1), ("ai-title", "aiTitle", 0)):
            if record and record.get("type") == kind and isinstance(record.get(key), str) and isinstance(record.get("sessionId"), str):
                about = self.about.setdefault(record["sessionId"], {})
                if rank >= about.get("rank", 0):
                    about.update(title=record[key], rank=rank)

    def done(self):
        self._turn()
        self.r.launched |= self.launched
        self.r.silent |= self.silent
        for mine, theirs in ((self.acts, self.r.acts), (self.replies, self.r.replies)):
            for key, event in mine.items():
                if key not in theirs or theirs[key][0] and not event[0]:
                    theirs[key] = event
        for session, about in self.about.items():
            kept = self.r.about.setdefault(session, {})
            kept.update({k: v for k, v in about.items() if k in ("title", "rank")})
            for cwd, keys in about.get("cwds", {}).items():
                kept.setdefault("cwds", {}).setdefault(cwd, set()).update(keys)
            kept.setdefault("branches", {}).update(about.get("branches", {}))
            kept.setdefault("notes", set()).update(about.get("notes", ()))


# ----------------------------------------------------------------------------- whose transcript

def shut(common, reg, torn):
    """(folder, cwd): whether a transcript folder's name, and a session's cwd, is a confidential scope's. A folder is judged as a
    live one (a cwd's slug, by the core's text rule for a mirrored host) and as this host's archive of that name (by the local
    fence: the text rule closes every archive once a scope lists a glob that ends in a star). An archive named after a
    worktree tells no scope: its sessions' cwd does. A registry that does not read shuts everything."""
    if torn:
        return lambda name: True, lambda cwd: True
    reg = reg or {}
    live, here = common.mirror_fence(reg=reg), common.gather_fence(reg=reg)
    archive = common.PROJECTS / "transcripts"
    return (lambda name: live(".claude/projects/%s/x.jsonl" % name) == "fenced" or here(str(archive / name)) == "fenced"), common.mirror_cwd_fence(reg)


def inside(common, reg, torn, name, cwd):
    """(folder, first cwd, cwd) judges for scope NAME asked from its own folder CWD, or None: a registry that does not
    read, a scope it does not call confidential, a folder outside the scope or in another confidential one too. The rule
    helm's scope documents are written by (scope_doc.judge)."""
    if torn or name not in common.confidential_scopes(reg=reg or {}):
        return None
    if common.scope_resolver(reg).scopes(str(cwd)) != {name}:
        return None

    def alone(names):
        return common.mirror_cwd_fence(dict(reg, scopes={n: s for n, s in reg["scopes"].items() if n in names}))
    mine, others = alone({name}), alone(set(common.confidential_scopes(reg=reg)) - {name})
    live, here = common.mirror_fence(scope=name, reg=reg), common.gather_fence(scope=name, reg=reg)
    every, archive = shut(common, reg, False)[0], common.PROJECTS / "transcripts"

    def folder(d, live_one):
        if live_one:
            return live(".claude/projects/%s/x.jsonl" % d) == "quote"
        # an archive no scope is told by may be a worktree's: its first cwd says whose
        return here(str(archive / d)) == "quote" or not every(d)
    return folder, mine, others


def _walk(intr, take, since, failed):
    """The transcripts under intr's SOURCES written since SINCE, in the folders TAKE(name, live) lets be opened, and how many it did not."""
    paths, closed = [], 0
    for src in [s for s in intr.SOURCES if s.is_dir()]:
        for root, dirs, names in os.walk(src, onerror=lambda _e: failed.append(1)):
            if Path(root) == src:   # a scope's own folder is not even listed
                kept = [d for d in dirs if take(d, src.name == "projects")]
                closed += len(dirs) - len(kept)
                dirs[:] = kept
            paths += [os.path.join(root, n) for n in names if n.endswith(".jsonl")]
    fresh = []
    for path in sorted(paths):
        try:
            if os.stat(path).st_mtime >= since:   # nothing in an older one can be as new as the first window
                fresh.append(path)
        except FileNotFoundError:   # archived or removed mid-walk
            continue
        except OSError:
            failed.append(1)
    return fresh, closed


def _scan_all(reader, paths, failed, own=None):
    turned = 0
    for path in paths:
        try:
            turned += not reader.scan(path, own)
        except FileNotFoundError:
            continue
        except OSError:
            failed.append(1)
    return turned


def _permits(intr, since):
    """{the first 8 characters of a session: [[when, tool]]}: the attention log's dialogs since SINCE."""
    out = {}
    for f in intr.ATTENTION.glob("*.jsonl"):
        with open(f, encoding="utf-8", errors="replace") as rows:
            for line in rows:
                row = _File._load(line) if '"PermissionRequest"' in line else None
                at = intr.stamp(row["ts"]) if row and isinstance(row.get("ts"), str) else None
                if at is not None and at >= since and row.get("session") and row.get("tool") not in SELF_ANSWERED:
                    out.setdefault(row["session"], []).append([at, row.get("tool")])
    return out


def read_open(since, end):
    """The open transcripts' answer."""
    intr, words = load("interruptions"), load("crew-report").md_words
    registry, failed = intr.common.read_registry(), []
    folder_shut, cwd_shut = shut(intr.common, registry[0], registry[1])
    paths, closed = _walk(intr, lambda d, _live: not folder_shut(d), since, failed)
    mirror = intr.Mirror(since, None, registry)
    try:
        permits = _permits(intr, since)
    except OSError:
        permits = {}
        failed.append(1)
    reader = Reader(intr, words, cwd_shut, permits)
    reader.launched |= intr.dispatched_sessions()
    turned = _scan_all(reader, paths + [str(p) for p in mirror.files], failed)
    acts, replies = reader.answer(since, end)
    seen = {a[2] for a in acts} | {r[1] for r in replies}
    sessions = {}
    for s, about in reader.about.items():
        cwds = about.get("cwds") or {}   # a session moves between folders: its own is where most was done
        sessions[s] = {"title": about.get("title"), "branches": about.get("branches", {}),
                       "cwd": max(sorted(cwds), key=lambda c: len(cwds[c])) if cwds else None}
    noted = [[sorted(about["notes"]), s if s in seen else None, sessions[s]["cwd"]] for s, about in reader.about.items() if about["notes"]]
    return {"sources": sum(s.is_dir() for s in intr.SOURCES), "failed": len(failed), "closed": closed + turned, "torn": bool(registry[1]),
            "launchers": hasattr(intr.transcript, "LAUNCHED"), "acts": acts, "replies": replies,
            "sessions": {s: sessions.get(s, {}) for s in seen}, "noted": noted,
            "peers": [h for h, p in mirror.peers.items() if p.get("stamp_age_s") is not None and p["stamp_age_s"] <= STALE_PEER]}


def read_scope(name, since, end, cwd):
    """Scope NAME's answer: numbers and digests, or {"refused": True}. No mirror, no dialog: its attention rows carry no session of its own."""
    intr = load("interruptions")
    registry, failed = intr.common.read_registry(), []
    judges = inside(intr.common, registry[0], registry[1], name, cwd)
    if judges is None:
        return {"refused": True}
    folder, mine, others = judges
    reader = Reader(intr, load("crew-report").md_words, others)
    reader.launched |= intr.dispatched_sessions()
    paths, _closed = _walk(intr, folder, since, failed)
    _scan_all(reader, paths, failed, mine)
    acts, replies = reader.answer(since, end)
    return {"failed": len(failed), "acts": [[at, kind, digest(s)] for at, kind, s in acts],
            "replies": [[at, digest(s), words] for at, s, words in replies]}


def main(argv):
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.alarm(int(argv[-1]))   # its own backstop, for a parent that was killed
    sys.dont_write_bytecode = True
    since, end = float(argv[-3]), float(argv[-2])
    json.dump(read_open(since, end) if argv[0] == "open" else read_scope(argv[1], since, end, os.getcwd()), sys.stdout)


if __name__ == "__main__":
    main(sys.argv[1:])
