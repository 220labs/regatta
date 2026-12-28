"""Scope-owned wake sensors for Evolve; stdlib, Python 3.9.

Digests are kept in the host's manifest, never in the global coverage record. A shared
file's mtime cannot identify which scope changed, so verdicts and usage compare only
their member rows. Unreadable inputs stay changes until a reader can judge them.
"""
import csv
import datetime as dt
import functools
import hashlib
import io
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


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def verdicts(path, members, parse_time):
    """(digest, latest record time, unread). Blank and out-of-scope rows are no wake.
    A line that does not read has unknown ownership: its text is part of the digest and the file's write time its
    record time, so it wakes every scope once and a complete pass consumes it. Unread: the file cannot be opened.
    """
    keys = {key for m in members for key in (str(m), common.repo_key(m))}
    rows, times = [], []
    try:
        with open(path, encoding="utf-8", errors="surrogateescape") as fh:
            written = dt.datetime.fromtimestamp(os.fstat(fh.fileno()).st_mtime).astimezone()
            for line in fh:
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                    if not isinstance(row, dict):
                        raise ValueError("no object")
                    owners = [row.get(key) for key in ("repo", "target")]
                    if any(owner is not None and not isinstance(owner, str) for owner in owners):
                        raise ValueError("an owner that is no name")
                except (ValueError, RecursionError):
                    rows.append(line)
                    times.append(written)
                    continue
                if not any(owner in keys for owner in owners):
                    continue
                rows.append(row)
                for key in ("ts", "time", "at"):
                    t = parse_time(row.get(key))
                    if t:
                        times.append(t)
                        break
    except OSError:
        return digest(rows), None, True
    return digest(rows), max(times) if times else None, False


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


def member_of(project, members, known, keys_of):
    """Whether usage-report's PROJECT label is a member's: its repo, or a folder in it. KNOWN holds every registry
    key, so a nested repo keeps its own rows. Labels follow usage-report's project_path rule, and KEYS_OF is its
    _candidate_keys: a path under another login's home names the same repo."""
    p = Path(project).expanduser()
    for key in keys_of(str(p if p.is_absolute() else Path(common.PROJECTS) / p)):
        while key and key not in known and "/" in key:
            key = key.rpartition("/")[0]
        if key in members:
            return True
    return False


def day_calls(raw, mine):
    """{(session, project): calls} of one day file's bytes, the rows whose project MINE takes; raises where a row
    does not read."""
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""), strict=True)
    if not {"project", "calls"} <= set(reader.fieldnames or []):
        raise ValueError("no usage columns")
    sums = {}
    for row in reader:
        if None in row or any(v is None for v in row.values()):
            raise ValueError("a torn row")
        if mine(row["project"]):
            at = (row.get("session") or "", row["project"])
            sums[at] = sums.get(at, 0) + int(row["calls"] or 0)
    return sums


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


def calls(root, members, fenced_by, reg, keys_of):
    """(digest, None) of off-yard members' work in usage-report's host/day CSVs, or (None, why) when it cannot be seen:
    a member no host clones, a host that clones one and has no day file here, a file that cannot be opened.
    Read all day files, so a late copy of an older day still wakes; compare calls per session, so a retitled or
    repriced row does not. A day file that does not read is compared by its bytes: it wakes once. Never follow
    fenced paths.
    Not seen: a host whose copies stopped reads as idle (usage-report writes no file for an idle day), and an open
    row dropped at its host because its session also touched a confidential project. The files hold Claude's calls:
    a vendor CLI's work in a member is not in them, and a launcher's session there counts as work.
    """
    keys = {common.repo_key(m) for m in members}
    known = keys | set(reg.get("repos") or {})
    hosts = {common.repo_key(m): clone_hosts(m, reg) for m in members}
    homeless = sorted(k for k, on in hosts.items() if not on)
    if homeless:
        return None, "no host clones " + ", ".join(homeless)
    missing, rows = set().union(*hosts.values()), []
    mine = functools.lru_cache(maxsize=None)(lambda project: member_of(project, keys, known, keys_of))
    try:
        for host in sorted(Path(root).iterdir()):
            cd = host / "calls"
            if fenced_by(host) or not host.is_dir() or not cd.exists() or fenced_by(cd):
                continue
            for path in sorted(cd.iterdir()):
                if path.suffix != ".csv" or fenced_by(path):
                    continue
                try:
                    dt.date.fromisoformat(path.stem)
                except ValueError:
                    continue
                raw = path.read_bytes()
                try:
                    rows += [[host.name, path.stem, *at, n] for at, n in sorted(day_calls(raw, mine).items())]
                except (ValueError, RuntimeError, csv.Error):   # RuntimeError: a `~user` label with no such user
                    rows.append([host.name, path.stem, hashlib.sha256(raw).hexdigest()])
                missing.discard(host.name.lower())
    except OSError as e:
        return None, "the data folder does not read (%s)" % (e.strerror or type(e).__name__)
    if missing:
        return None, "no day file here from " + ", ".join(sorted(missing))
    return digest(rows), None


def scope_refs(scope, fenced_by, base, git):
    """Local heads and origin's vendor heads, compared independently for old baselines.
    A new remote set compares against the old local set: already-seen commits and
    records-only commits stay quiet, while an origin-only vendor commit wakes it.
    """
    refs = (base or {}).get("refs")
    refs = refs if isinstance(refs, dict) else None
    scope.refs, scope.git_changed = {}, bool(base) and refs is None
    pass_homes = {os.path.realpath(x) for x in (scope.anchor, scope.records_home) if x is not None}
    for member in scope.members:
        if fenced_by(member):
            continue
        key = hashlib.sha256(str(member).encode()).hexdigest()[:16]
        if member in scope.off_yard:   # it left with heads the baseline watched: what it gained before that is unseen
            if refs and (refs.get(key) or refs.get(key + ":origin/claude")):
                scope.git_changed = True
            continue
        if not member.is_dir():
            continue
        for suffix, prefix in (("", "refs/heads"), (":origin/claude", "refs/remotes/origin/claude")):
            result = git(member, "for-each-ref", "--format=%(objectname)", prefix)
            # None: no repository to read, a value of its own, so a plain folder is a change once and never again
            heads = sorted(set(result.stdout.split())) if result.returncode == 0 else None
            scope.refs[key + suffix] = heads
            if refs is None:
                continue
            at = key if suffix and key + suffix not in refs else key + suffix   # migration, not a missing member
            old, other = refs.get(at), refs.get(key if suffix else key + ":origin/claude")
            if at not in refs or any(v is not None and not (isinstance(v, list) and all(isinstance(h, str) for h in v))
                                     for v in (old, other)):
                scope.git_changed = True
                continue
            if heads is None:
                scope.git_changed = scope.git_changed or bool(old)
                continue
            old, other = old or [], other or []
            seen = sorted(set(old + other))
            new = [h for h in heads if h not in seen]
            if new:   # a baseline head since pruned is skipped: what only it reached reads as new
                outside = (":!dreams/", ":!evolve/") if os.path.realpath(member) in pass_homes else ()
                result = git(member, "rev-list", "--ignore-missing", "--max-count=1", *new, "--not", *seen, "--", ".", *outside)
                if result.returncode or result.stdout.strip():
                    scope.git_changed = True
