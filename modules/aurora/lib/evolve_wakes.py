"""Scope-owned wake sensors for Evolve; stdlib, Python 3.9.

Whose session, whose clone and whose project a thing is, and the bounded child that reads what may lie on a share.
The rows of the shared logs are evolve_pool's.
"""
import json
import os
import re
import select
import signal
import stat
import time
from pathlib import Path

import common


CALLS_BOUND = 120   # seconds for the day files, which may lie on a network share
IDE_BLOCK = re.compile(r"<(ide_\w+)>.*?</\1>", re.S)


def reaches(entry, path):
    """Whether registry ENTRY, a glob or a plain folder, can take PATH, a folder above it or one below it. Judged on the
    words before the first wildcard alone, since the folders are not on this yard: too wide, never too narrow."""
    entry = os.path.expanduser(entry)
    entry = os.path.join(str(common.PROJECTS), entry)   # an absolute one stays itself
    head = re.split(r"[*?\[]", entry, maxsplit=1)[0] if common.is_glob(entry) else entry.rstrip("/") + "/"
    path = str(path).rstrip("/") + "/"
    return path.startswith(head) or head.startswith(path)


def absent(path):
    """Whether no folder stands at PATH. One that cannot be looked up may be there: present, so never off-yard."""
    try:
        return not stat.S_ISDIR(os.stat(path).st_mode)
    except (FileNotFoundError, NotADirectoryError):
        return True
    except OSError:
        return False


def refused_with_words(content):
    """Whether a tool result carries what the owner typed while refusing the call."""
    for b in content if isinstance(content, list) else ():
        if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error"):
            body = b.get("content")
            text = body if isinstance(body, str) else " ".join(
                x["text"] for x in body or [] if isinstance(x, dict) and isinstance(x.get("text"), str))
            if text.lstrip().startswith("The user doesn't want to proceed with this tool use") and "the user said:" in text:
                return True
    return False


def owner_session(path):
    """True for a possible owner prompt, or an input that cannot be judged.
    The shared classifier covers raw slash commands too, including dream retry launches.
    Tool results, IDE context, compaction summaries and launcher prompts alone are no owner session; an answered
    question card and a refused call the owner gave words with are, though both are kept as tool results.
    """
    from transcript import machine_start   # here, not at import: a verb that judges no session runs beside an older core
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                    if not isinstance(row, dict):
                        return True
                except (ValueError, RecursionError):
                    return True
                if row.get("type") == "attachment":
                    att = row.get("attachment")
                    if not isinstance(att, dict) or att.get("type") != "queued_command":
                        continue
                    origin = att.get("origin") or {}
                    if not isinstance(origin, dict) or origin.get("kind") != "human":
                        continue
                    content = att.get("prompt")
                elif row.get("type") == "user" and not any(
                        row.get(flag) for flag in ("isMeta", "isSidechain", "isCompactSummary")):
                    origin = row.get("origin") or {}
                    if not isinstance(origin, dict) or origin.get("kind", "human") != "human":
                        continue
                    card = row.get("toolUseResult")   # an AskUserQuestion answer, as keel's ask_parts reads it
                    if isinstance(card, dict) and card.get("answers"):
                        return True
                    msg = row.get("message")
                    if not isinstance(msg, dict):
                        return True
                    content = msg.get("content")
                    if refused_with_words(content):
                        return True
                else:
                    continue
                if not isinstance(content, (str, list)):
                    return True
                if isinstance(content, list) and any(
                        isinstance(b, dict) and b.get("type") in ("image", "document") for b in content):
                    return True
                text = content if isinstance(content, str) else " ".join(
                    b.get("text", "") for b in content or []
                    if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str))
                text = IDE_BLOCK.sub("", text)  # same context tags week-digest removes from owner text
                if text.strip() and not machine_start(text):
                    return True
    except (OSError, UnicodeError, TypeError):
        return True
    return False


def clone_hosts(member, reg):
    """The registry's machines that clone MEMBER, lower-cased: the ones whose usage must be readable here. A builder's
    row is its machine's, whose hostname names the usage folder."""
    spec = (reg.get("repos") or {}).get(common.repo_key(member))
    hosts = spec.get("hosts") if isinstance(spec, dict) else None
    if not isinstance(hosts, list):   # repo_clones_on's order: the explicit list, else the policy's
        hosts = common.repo_host_policy(member, reg)[0] or []
    return {common.split_builder_row(h.lower())[0] for h in hosts if isinstance(h, str)}


def label_keys(project, keys_of):
    """The repo keys usage-report's PROJECT label may stand for, by its project_path rule and KEYS_OF, its _candidate_keys
    (a path under another login's home names the same repo), or None for a `~user` label with no such user. Looks paths up."""
    try:
        p = Path(project).expanduser()
        return keys_of(str(p if p.is_absolute() else Path(common.PROJECTS) / p))
    except RuntimeError:
        return None


def member_of(keys, members, known):
    """Whether a label of KEYS (label_keys) is a member's: its repo, or a folder in it. KNOWN holds every registry key, so a
    nested repo keeps its own rows. Whose a label of None is cannot be told, so it is everyone's."""
    if keys is None:
        return True
    for key in keys:
        while key and key not in known and "/" in key:
            key = key.rpartition("/")[0]
        if key in members:
            return True
    return False


def bounded(work, seconds):
    """WORK()'s JSON answer from a child, or TimeoutError after SECONDS; None when the child fails.
    A call on a share that stopped answering may never return, and no signal or `subprocess` timeout ends it, so the
    child is killed and left behind unwaited. It holds none of the caller's descriptors: a `$(...)` around this run
    would wait on them.
    """
    r, w = os.pipe()
    pid = os.fork()
    if not pid:
        try:
            null = os.open(os.devnull, os.O_RDWR)
            for fd in (0, 1, 2):
                os.dup2(null, fd)
            os.closerange(3, w)
            os.closerange(w + 1, 65536)
            with os.fdopen(w, "w") as out:
                json.dump(work(), out)
        finally:
            os._exit(0)
    os.close(w)
    answer, end = b"", time.monotonic() + seconds
    try:
        while True:
            if not select.select([r], [], [], max(0, end - time.monotonic()))[0]:
                os.kill(pid, signal.SIGKILL)
                raise TimeoutError("no answer in %d s" % seconds)
            part = os.read(r, 65536)
            if not part:
                break
            answer += part
    finally:
        os.close(r)
        try:
            os.waitpid(pid, os.WNOHANG)
        except ChildProcessError:   # SIGCHLD ignored by whoever started this run: the kernel reaped it
            pass
    try:
        return json.loads(answer)
    except ValueError:
        return None
