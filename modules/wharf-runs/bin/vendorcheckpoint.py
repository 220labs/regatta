"""Vendor work saved off-branch, including an interrupted turn's uncommitted files.

The launcher owns these git calls. A temporary index never changes the builder's
index or HEAD; wharf's checkpoint owns the push lock, cadence and forced side ref.

Git a turn can write (the landing review's S1 items, 2026-12-04). An Antigravity turn is handed the git dirs
(agybuild's add_dirs), and a Codex turn writes them through an escalation its auto-review approves (its sandbox keeps
`.git` read-only, harness_adapters/codex.py: a commit is such an escalation), so either may plant a hook or a
code-running config key while it runs. vendorlib and agybuild hold the launcher to no hook-capable git before the
after-turn trust check, so while a turn is alive the watcher's snapshot is local only: its blobs hashed with
`hash-object --no-filters` (no clean filter), every command under `core.hooksPath=/dev/null` (no
reference-transaction or index hook) and `commit-tree --no-gpg-sign` (no gpg.program), and nothing is pushed. The
end, cut and rescue roads publish it, each behind a passed trust check.

Trust is `code_trust`: the hooks dirs and every config row in the clone and worktree except harmless branch tracking
lines and editor notes, so a sibling's `push -u` (branch.<x>), a turn's own tracking write, a list-merge install
between turns or sync's identical driver line never taints, while any command-running or redirecting key — including
one a newer git adds — holds by default. Inside a live turn a change is the turn's (no other writer can be told apart),
but for a pre-push alone changed to bytes builder-host recorded as its own (recorded_hooks); outside one the launcher
re-reads it, since no turn is there to have made it. Rescue and requeue, which run after the launcher is gone, compare
against the digest the run last checked (its last turn's end, or its run end), never a turn start hours old.
"""
from __future__ import annotations

import contextlib
import copy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
import threading
import time
from typing import Callable

import buildend
import vendorlib as v
import siderefs   # in lib/, which vendorlib puts on the path

CONFLICT = v.CONFLICT_RE   # run-vendor's own refusal, one definition
TAG = "Regatta-Vendor-Snapshot: 1"
SAVED_REFS = "refs/vendor-checkpoints/"
FETCHED = "refs/remotes/vendor-wip/"
COMPLETED = "refs/vendor-completions/"
LOCAL_AT = "vendor-snapshot-at"   # the last local mid-turn snapshot (its mtime: the PUSH_EVERY spacing)
STOP = "launcher stopped by signal"   # run-vendor's signal handler raises it as a Refused: never swallowed here
NOT_RESTORED = ("cut continuation",)   # a snapshot's Reason: a discarded continuation's work never comes back
# What only a run from after vendor checkpoints records: a record with none of them predates the feature
FEATURE_KEYS = ("completed_turn", "checkpoint_trust", "snapshot", "snapshot_completion", "restored_snapshot")
# The run's own taint words (agybuild's after-turn holds, this module's), for a record whose end was not recorded
TAINT_WORDS = ("changed the git dir's config or hooks", "the git dir's config or hooks became unreadable",
               "changed git's code-running config or hooks", "changed git's trusted files")
# Deny-by-default config trust (issue [vcp-code-keys]): code_trust hashes every config row except a branch's harmless
# tracking lines and editor notes, rather than keeping an allow-by-default CODE_KEY regex of command-running keys.
# The regex missed documented command runners (alias.*, pager.<cmd>, interactive.diffFilter, mergetool.<tool>.cmd,
# difftool.<tool>.cmd, trailer.<key>.cmd, submodule.<name>.update, gc.recentObjectsHook) and any key a newer git adds.
# Callers (during_turn, rescue, requeue) tolerate deny-by-default once a branch's tracking lines in the shape a
# `push -u` or a `--track` checkout of origin/<same name> writes (branch.<name>.remote=origin,
# branch.<name>.merge=refs/heads/<name>, and the rebase=true that git's autoSetupRebase adds) and editor notes are
# skipped — on the turn's own branch too, since its checkpoint pushes with -u. Any other upstream (another remote, `.`,
# another branch's head: sync and pickup read @{u} as a fact), a URL, pushRemote, another rebase or mergeOptions holds.
HARMLESS_BRANCH = {
    b"remote": lambda sub, value: value == b"origin",
    b"merge": lambda sub, value: value == b"refs/heads/" + sub,
    b"rebase": lambda sub, value: value == b"true",
}
EDITOR_NOTE_VARS = (b"vscode-merge-base", b"github-pr-owner-number", b"github-pr-base-branch", b"gh-merge-base")
# The digest's version: a run recorded before the deny-by-default digest holds a bare hex digest, judged by the old
# CODE_KEY reading (legacy_rows) so its rescue or requeue is not refused for a format change alone.
TRUST_V2 = "v2:"
LEGACY_CODE_KEY = re.compile(r"""^(?:
    core\.(?:hookspath|fsmonitor|sshcommand|gitproxy|askpass|alternaterefscommand|editor|pager|worktree)
  | sequence\.editor | credential\..* | filter\..* | diff\.external | diff\..+\.(?:textconv|command)
  | merge\..+\.driver | gpg\..* | (?:commit|tag|push)\.gpgsign
  | remote\..+\.(?:url|pushurl|receivepack|uploadpack|proxy|vcs) | url\..+ | protocol\..*
  | include\..* | includeif\..* | uploadpack\.packobjectshook
)$""", re.X)


def harmless_config_row(key: bytes, nl: bytes, value: bytes) -> bool:
    if not nl or b"\n" in value:
        return False
    section, _, rest = key.partition(b".")
    sub, dot, var = rest.rpartition(b".")
    if section.lower() != b"branch" or not dot or not sub:
        return False
    var = var.lower()
    return var in EDITOR_NOTE_VARS or (var in HARMLESS_BRANCH and HARMLESS_BRANCH[var](sub, value))


# Where builder-host keeps the SHA-256 of each pre-push it wrote, newest last (its HOOK_RECORD: test_builder_host
# holds the two alike). Never from a config key or the environment, which a turn can write.
HOOK_RECORD = Path("/var/lib" if sys.platform.startswith("linux") else "/Users/Shared") / "regatta-hooks/pre-push.sha256"
HOOK_RECORD_OWNER = 0


class TrustUnreadable(OSError):
    pass


def recorded_hooks() -> set[str]:
    """The digests in HOOK_RECORD, or none where it does not read, or where the file or its folder is a link, is not
    root's, or can be written by this user (the builder's own) or by any other but root."""
    try:
        with open(HOOK_RECORD, encoding="ascii", opener=lambda p, f: os.open(p, f | os.O_NOFOLLOW | os.O_NONBLOCK)) as fh:
            folder, file = os.lstat(HOOK_RECORD.parent), os.fstat(fh.fileno())
            if not (stat.S_ISDIR(folder.st_mode) and stat.S_ISREG(file.st_mode)):
                return set()
            for st, path in ((folder, HOOK_RECORD.parent), (file, HOOK_RECORD)):
                if st.st_uid != HOOK_RECORD_OWNER or st.st_mode & 0o022 or os.access(path, os.W_OK):
                    return set()
            return set(fh.read(4096).split())
    except (OSError, ValueError):
        return set()


class Digest(list):
    """hashlib's update and hexdigest over kept parts, so a second digest can leave some of them out."""
    update = list.append

    def hexdigest(self) -> str:
        return hashlib.sha256(b"".join(self)).hexdigest()

    def entry(self, tag: bytes, path: bytes) -> tuple | None:
        """What stands at PATH; for a regular file, its owner, mode and SHA-256 are the answer too."""
        self.update(tag + b"\0" + path + b"\0")
        try:
            st = os.lstat(path)
        except (FileNotFoundError, NotADirectoryError):
            self.update(b"-\0")
            return None
        if stat.S_ISLNK(st.st_mode):
            self.update(b"L" + os.readlink(path) + b"\0")
        elif stat.S_ISREG(st.st_mode):
            with open(path, "rb") as fh:
                sha = hashlib.sha256(fh.read())
            self.update(b"F%o:" % (st.st_mode & 0o7777) + sha.digest() + b"\0")
            return st.st_uid, st.st_mode & 0o7777, sha.hexdigest()
        else:
            self.update(b"O%o\0" % st.st_mode)
        return None


def stopping(ex: BaseException) -> bool:
    return isinstance(ex, v.Refused) and str(ex).startswith(STOP)


def git_env() -> dict:
    return dict(os.environ, GIT_TERMINAL_PROMPT="0")


def legacy_rows(run: Callable[..., bytes], configs: list, h: Digest, hook_dirs: list, top: bytes) -> None:
    """The config half of the digest before TRUST_V2: LEGACY_CODE_KEY's rows, sorted, of the local and worktree
    config files, kept byte for byte so a run recorded then is judged as it was recorded."""
    for tag, path in configs:
        h.update(b"config:" + tag + b"\0" + path + b"\0")
        if not os.path.lexists(path):
            h.update(b"-\0")
            continue
        rows = []
        for row in run("config", "--file", os.fsdecode(path), "--includes", "--list", "-z").split(b"\0"):
            key, _, value = row.partition(b"\n")
            if key and LEGACY_CODE_KEY.match(key.decode(errors="replace").lower()):
                rows.append(key + b"=" + value)
                if key.lower() == b"core.hookspath" and value:
                    target = os.path.expanduser(value)
                    hook_dirs.append(target if os.path.isabs(target) else os.path.join(top, target))
        for row in sorted(rows):
            h.update(row + b"\0")


def code_trust(wt: Path | str, legacy: bool = False, seen: dict | None = None) -> str:
    """The digest of what in the git dir runs code or redirects git: each hooks dir (the common and own ones, and
    core.hooksPath's target) entry by entry, every config row of the clone's and the worktree's config files (read
    through a link as git does, and the files their include rows name, each one level) except harmless branch
    tracking lines and editor notes (HARMLESS_BRANCH, EDITOR_NOTE_VARS), and the gitfile and commondir links that
    redirect both. Never the refs or the index. LEGACY: the digest before TRUST_V2 (LEGACY_CODE_KEY's rows), for a
    run recorded then. SEEN is given `rest`, the digest of all but the common hooks dir's pre-push, and, where that is a
    regular file, `hook`: its owner, mode and SHA-256, from the same read."""
    def run(*args: str) -> bytes:
        try:
            r = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(wt), *args], capture_output=True,
                               stdin=subprocess.DEVNULL, timeout=60, env=git_env())
        except subprocess.TimeoutExpired as ex:
            raise TrustUnreadable("git %s timed out reading the trust digest" % args[0]) from ex
        if r.returncode:
            raise TrustUnreadable("git %s failed reading the trust digest: %s"
                                  % (args[0], r.stderr.decode(errors="replace")[-300:]))
        return r.stdout

    def chomp(out: bytes) -> bytes:
        return out[:-1] if out.endswith(b"\n") else out

    common_dir = os.path.realpath(chomp(run("rev-parse", "--path-format=absolute", "--git-common-dir")))
    own = os.path.realpath(chomp(run("rev-parse", "--path-format=absolute", "--absolute-git-dir")))
    top = chomp(run("rev-parse", "--show-toplevel"))
    h = Digest()
    entry = h.entry
    entry(b"gitfile", os.path.join(os.fsencode(os.path.abspath(str(wt))), b".git"))
    entry(b"commondir", os.path.join(own, b"commondir"))
    hook_dirs = [os.path.join(common_dir, b"hooks"), os.path.join(own, b"hooks")]
    configs = [(b"local", os.path.join(common_dir, b"config")), (b"worktree", os.path.join(own, b"config.worktree"))]
    if legacy:
        legacy_rows(run, configs, h, hook_dirs, top)
        configs = []
    elif own != common_dir:
        configs.append((b"own", os.path.join(own, b"config")))
    for tag, path in configs:
        h.update(b"config:" + tag + b"\0" + path + b"\0")
        try:
            st = os.lstat(path)
        except (FileNotFoundError, NotADirectoryError):
            h.update(b"-\0")
            continue
        if stat.S_ISLNK(st.st_mode):
            # a link git writes through (git-new-workdir): its text moves the digest, and its target's rows are read
            entry(b"config-link:" + tag, path)
            try:
                st = os.stat(path)
            except (FileNotFoundError, NotADirectoryError):
                h.update(b"dangling\0")
                continue
        if not stat.S_ISREG(st.st_mode):
            entry(b"config-whole:" + tag, path)
            continue
        h.update(b"F%o\0" % (st.st_mode & 0o7777))
        parts = run("config", "--file", os.fsdecode(path), "--show-origin", "--includes", "--list", "-z").split(b"\0")
        if parts[-1] != b"" or (len(parts) - 1) % 2:
            raise TrustUnreadable("git config returned an odd --show-origin record count")
        for origin, row in zip(parts[:-1:2], parts[1::2]):
            key, nl, value = row.partition(b"\n")
            if harmless_config_row(key, nl, value):
                continue
            h.update(b"row:" + row + b"\0")
            if nl and key.lower() == b"core.hookspath" and value:
                target = os.path.expanduser(value)
                hook_dirs.append(target if os.path.isabs(target) else os.path.join(top, target))
            section, _, rest = key.partition(b".")
            sub, dot, var = rest.rpartition(b".")
            if nl and var.lower() == b"path" and value and (
                    section.lower() == b"include" or (section.lower() == b"includeif" and dot and sub)):
                base = origin[5:] if origin.startswith(b"file:") else path
                entry(b"include:" + tag, os.path.join(os.path.dirname(base), os.path.expanduser(value)))
    seen, cut = {} if seen is None else seen, slice(0)
    for root in dict.fromkeys(hook_dirs):
        h.update(b"hooks\0" + root + b"\0")
        if not os.path.isdir(root) or os.path.islink(root):
            entry(b"hooks-root", root)
            continue
        for cur, dirs, files in os.walk(root):
            dirs.sort()
            for name in sorted(files + [d for d in dirs if os.path.islink(os.path.join(cur, d))]):
                path, at = os.path.join(cur, name), len(h)
                found = entry(b"hook", path)
                if path == os.path.join(common_dir, b"hooks", b"pre-push"):
                    seen["hook"], cut = found, slice(at, len(h))
            for name in dirs:
                h.update(b"dir\0" + os.path.join(cur, name) + b"\0")
    rest = Digest(h)
    del rest[cut]
    seen["rest"] = rest.hexdigest()
    return h.hexdigest() if legacy else TRUST_V2 + h.hexdigest()


def cquote(path: bytes) -> bytes:
    """A path as git's C-style quoted line (`hash-object --stdin-paths` reads one per line and unquotes it), so a
    name holding a newline, a quote or a backslash is still one path."""
    out = bytearray(b'"')
    for c in path:
        if c in (0x22, 0x5C):
            out += b"\\" + bytes([c])
        elif 0x20 <= c < 0x7F:
            out.append(c)
        else:
            out += b"\\%03o" % c
    return bytes(out + b'"')


def hook() -> object:
    path = v.HERE.parent.parent / "wharf/hooks/checkpoint.py"
    if not path.is_file():
        path = v.common.tool("checkpoint.py")
    if not path:
        raise v.Refused("wharf's checkpoint.py is absent; vendor work cannot be checkpointed")
    return v.common.load_source("vendor_checkpoint_hook", str(path))


def label(rec: dict) -> str:
    line = "%s at %s (%d files, +%d/-%d lines)%s" % (
        rec["ref"], rec["sha"], rec["files"], rec["added"], rec["deleted"],
        "" if rec.get("pushed") else "; retained locally, push owed")
    if rec.get("recovery_ref"):
        line += "; recovery %s%s" % (rec["recovery_ref"], " published" if rec.get("recovery_pushed") else " retained locally")
    return line


def tainted_record(state: dict) -> bool:
    text = " ".join(str(state.get(k) or "") for k in ("end_reason", "ending"))
    return bool(state.get("checkpoint_unsafe") or state.get("no_push") or any(w in text for w in TAINT_WORDS))


def owed(state: dict) -> bool:
    """A recorded snapshot, completion or failure whose publication origin has not acknowledged."""
    snap = state.get("snapshot") if isinstance(state.get("snapshot"), dict) else {}
    done = state.get("snapshot_completion") if isinstance(state.get("snapshot_completion"), dict) else {}
    return bool(state.get("checkpoint_error") or (snap and not snap.get("consumed") and not snap.get("pushed"))
                or (done and not done.get("consumed") and not done.get("superseded")))


class Checkpoints:
    def __init__(self, wt: Path, cli: str, state: dict, save: Callable[[], None], *,
                 lock: threading.RLock | None = None, recorded: bool = False) -> None:
        """RECORDED: a reader of an ended or dead run (rescue, requeue), judged against the trust digest the run
        recorded, never one it reads itself. LOCK: the launcher's state lock, held around every write of STATE and
        its save, since the mid-turn watcher writes while the turn's callbacks write and dump it."""
        self.wt, self.cli, self.state, self.save = Path(wt), cli, state, save
        self.lock = lock or threading.RLock()
        self.recorded = recorded
        self.cp = hook()
        self.cp.ROOT, self.cp.VENDOR = str(wt), cli
        self.branch = v.git(wt, "branch", "--show-current")
        if not self.branch.startswith("claude/"):
            raise v.Held("vendor checkpoints require a claude/* branch")
        self.gd = Path(v.git(wt, "rev-parse", "--absolute-git-dir")) / "claude"
        self.gd.mkdir(parents=True, exist_ok=True)
        self.trust = state.get("checkpoint_trust")
        self.rest: str | None = None   # the turn's start without the clone's pre-push (code_trust's `rest`)
        self.tainted = False
        self.in_turn = False

    def put(self, **fields: object) -> None:
        with self.lock:
            self.state.update(fields)
            self.save()

    def command(self, *args: str, data: bytes | None = None, env: dict | None = None) -> bytes:
        # No hook (update-ref's reference-transaction, an index hook) and no fsmonitor in any launcher plumbing: a
        # turn that can write the git dir may have planted one since the last trust check
        r = subprocess.run(["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-C", str(self.wt), *args],
                           input=data, stdin=None if data is not None else subprocess.DEVNULL,
                           capture_output=True, env=dict(env or os.environ, GIT_TERMINAL_PROMPT="0"), timeout=60)
        if r.returncode:
            raise v.Refused("checkpoint git %s failed: %s" % (args[0], r.stderr.decode(errors="replace")[-400:]))
        return r.stdout

    def trusted(self) -> None:
        if self.tainted:
            raise v.Tainted("vendor checkpoint: the turn changed git's code-running config or hooks; no git or push")
        if self.recorded and not self.trust:
            raise v.Held("vendor checkpoint: the run recorded no git trust digest; nothing is pushed")
        seen: dict = {}
        try:
            # a run recorded before TRUST_V2 is judged by the reading it recorded
            now = code_trust(self.wt, legacy=bool(self.recorded and not str(self.trust).startswith(TRUST_V2)), seen=seen)
        except (OSError, subprocess.SubprocessError, ValueError) as ex:
            self.tainted = True
            raise v.Tainted("vendor checkpoint: the git dir's config or hooks became unreadable: %s" % ex) from ex
        if self.recorded:
            if now != self.trust:
                self.tainted = True
                raise v.Tainted("vendor checkpoint: git's code-running config or hooks changed since the run's last "
                                "check; no git or push")
            return
        if self.in_turn:
            if now == self.trust:
                return
            # a node's setup may refresh the clone's pre-push while a turn runs: that change alone, to bytes it recorded
            if seen.get("rest") != self.rest or seen.get("hook") not in {(os.geteuid(), 0o755, d) for d in recorded_hooks()}:
                self.tainted = True
                raise v.Tainted("vendor checkpoint: the turn changed git's code-running config or hooks; no git or push")
        # Outside a live turn no turn made a change: another process's (a sibling's push, a driver install) is adopted
        if now != self.trust or self.state.get("checkpoint_trust") != now:
            self.trust = now
            self.put(checkpoint_trust=now)

    def safe_names(self, names: set | list) -> list[str]:
        fence = v.codex._fence()
        blocked = {p for p, _ in fence.leave_paths(str(self.wt))}
        blocked.update(p for p, _ in fence.leave_names(names))
        return [p for p in names if fence.fold(p.split("/", 1)[0]) not in (".codex", ".gemini")
                and not buildend.is_result_name(fence.fold(p))
                and not any(p == b or p.startswith(b + "/") for b in blocked)]

    def present_leaves(self, names: list[str], gitlinks: set[bytes]) -> list[str]:
        """Stage only leaves, never a former file's new directory or paths through a link."""
        directories = {Path("."): True}
        leaves = []
        for name in names:
            path = Path(name)
            for parent in reversed(path.parents):
                if parent not in directories:
                    try:
                        directories[parent] = stat.S_ISDIR((self.wt / parent).lstat().st_mode)
                    except (FileNotFoundError, NotADirectoryError):
                        directories[parent] = False
                if not directories[parent]:
                    break
            else:
                try:
                    mode = (self.wt / path).lstat().st_mode
                except (FileNotFoundError, NotADirectoryError):  # cq: silent-handler a removed leaf stays deleted in the snapshot
                    continue
                if not stat.S_ISDIR(mode) or os.fsencode(name) in gitlinks:
                    leaves.append(name)
        return leaves

    def index_rows(self, names: list[str], gitlinks: set[bytes], filters: bool) -> bytes:
        """`update-index --index-info` rows for each leaf, hashed without `git add`: a file by `hash-object` (its
        clean filter only when FILTERS, which a live turn's snapshot never passes), a link's target as its blob, an
        existing gitlink left as the base tree holds it."""
        files, links = [], []
        for name in names:
            if os.fsencode(name) in gitlinks:
                continue
            st = (self.wt / name).lstat()
            if stat.S_ISLNK(st.st_mode):
                links.append(name)
            elif stat.S_ISREG(st.st_mode):
                files.append((name, "100755" if st.st_mode & stat.S_IXUSR else "100644"))
        rows = []
        if files:
            shas = self.command("hash-object", "-w", *(() if filters else ("--no-filters",)), "--stdin-paths",
                                data=b"".join(cquote(os.fsencode(n)) + b"\n" for n, _ in files)).split()
            if len(shas) != len(files):
                raise v.Refused("vendor checkpoint: hash-object answered %d of %d files" % (len(shas), len(files)))
            rows += [m.encode() + b" " + s + b"\t" + os.fsencode(n) + b"\0" for (n, m), s in zip(files, shas)]
        if links:
            with tempfile.TemporaryDirectory(prefix="vendor-links-") as tmp:
                paths = []
                for i, name in enumerate(links):
                    paths.append(os.path.join(tmp, str(i)))
                    with open(paths[-1], "wb") as fh:
                        fh.write(os.readlink(os.fsencode(self.wt / name)))
                shas = self.command("hash-object", "-w", "--no-filters", "--stdin-paths",
                                    data="".join(p + "\n" for p in paths).encode()).split()
            rows += [b"120000 " + s + b"\t" + os.fsencode(n) + b"\0" for n, s in zip(links, shas)]
        return b"".join(rows)

    def tree(self, base: str, *, filters: bool = True) -> str:
        """Build a complete tree, excluding protected names even when HEAD tracked them."""
        names = set(os.fsdecode(p) for p in self.command("ls-files", "-z", "--cached", "--others", "--exclude-standard").split(b"\0") if p)
        names.update(os.fsdecode(p) for p in self.command("ls-tree", "-r", "--name-only", "-z", base).split(b"\0") if p)
        existing = {row.split(b"\t", 1)[1] for row in self.command("ls-tree", "-r", "-z", base).split(b"\0")
                    if row.startswith(b"160000 ")}
        safe = self.present_leaves(self.safe_names(names), existing)
        with tempfile.TemporaryDirectory(prefix="vendor-index-") as tmp:
            env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index"), GIT_LITERAL_PATHSPECS="1")
            self.command("read-tree", base, env=env)
            excluded = names - set(safe)
            if excluded:
                self.command("update-index", "--force-remove", "-z", "--stdin", env=env,
                             data=b"".join(os.fsencode(p) + b"\0" for p in excluded))
            rows = self.index_rows(safe, existing, filters) if safe else b""
            if rows:
                # a leaf that replaced a tracked directory (or the reverse) lost the old entries with `excluded` above
                self.command("update-index", "-z", "--index-info", env=env, data=rows)
            # Nested repositories are not portable snapshots: never manufacture a gitlink.
            entries = self.command("ls-files", "--stage", "-z", env=env).split(b"\0")
            links = [row.split(b"\t", 1)[1] for row in entries
                     if row.startswith(b"160000 ") and row.split(b"\t", 1)[1] not in existing]
            if links:
                self.command("update-index", "--force-remove", "-z", "--stdin", env=env,
                             data=b"\0".join(links) + b"\0")
            tree = self.command("write-tree", env=env).decode().strip()
            changed = self.command("diff", "--no-ext-diff", "--no-textconv", "--name-only", "-z", base, tree).split(b"\0")
            for p in changed:
                if not p or os.fsdecode(p) not in safe:
                    continue
                entry = self.command("ls-tree", tree, "--", os.fsdecode(p))
                if entry.startswith(b"100"):
                    blob = entry.split()[2].decode()
                    if CONFLICT.search(self.command("cat-file", "blob", blob)):
                        raise v.Refused("vendor checkpoint refused conflict markers in " + os.fsdecode(p))
            return tree

    def snapshot(self, reason: str, *, spaced: bool = False, local: bool = False, fresh: bool = False) -> dict | None:
        """A snapshot of the worktree. LOCAL (a live turn's watcher): the object and the local ref only, no filter,
        no history scan, no network; the end, cut and rescue roads publish it after their trust check. FRESH: a new
        commit even where the last receipt holds the same tree, so its Reason line is this one."""
        self.trusted()
        v.fence(self.wt, self.cli, self.state.get("origin", ""), snapshot=True)
        if spaced:
            try:
                offered_at = (self.gd / (LOCAL_AT if local else self.cp.WIP_PUSHED)).stat().st_mtime
            except OSError:
                offered_at = 0
            if time.time() - offered_at < self.cp.PUSH_EVERY:
                return None
        why = self.cp.push_held(self.gd, self.state.get("session"), side_ref=True)
        if why:
            raise v.Refused("vendor checkpoint held: " + why)
        base = self.command("rev-parse", "HEAD").decode().strip()
        tree = self.tree(base, filters=not local)
        origin = self.cp.origin_ref(self.branch)
        if not local:
            self.check_history(base)
        previous = None if fresh else self.reuse(base, tree, spaced=spaced, local=local)
        if previous:
            return previous
        if tree == self.command("rev-parse", base + "^{tree}").decode().strip() and origin:
            if self.command("rev-list", "--count", origin + ".." + base).strip() == b"0":
                self.put(checkpoint_error=None)   # the verified clean tree needs no new snapshot
                return None if local else self.retry_pending(spaced=spaced)
        self.trusted()
        if self.command("rev-parse", "HEAD").decode().strip() != base:
            raise v.Refused("vendor checkpoint: HEAD moved during snapshot; retry next pass")
        name = {"codex": "Codex", "antigravity": "Antigravity"}.get(self.cli, self.cli)
        address = {"codex": "noreply@openai.com", "antigravity": "noreply@google.com"}.get(self.cli, "noreply@example.invalid")
        # forced, never a default: a caller's own GIT_* may hold its host's address (node-identity-redo S5)
        env = dict(os.environ, GIT_AUTHOR_NAME=name, GIT_COMMITTER_NAME=name,
                   GIT_AUTHOR_EMAIL=address, GIT_COMMITTER_EMAIL=address)
        named = "Branch-Key: " + siderefs.branch_key(self.branch) if siderefs.neutral() else "Branch: " + self.branch
        message = "wip: vendor %s snapshot\n\n%s\n%s\nSnapshot-Time: %d\nReason: %s\n" % (
            self.cli, TAG, named, time.time_ns(), reason)
        # --no-gpg-sign: commit.gpgSign and gpg.program are a turn-writable way to run a program
        sha = self.command("commit-tree", "--no-gpg-sign", tree, "-p", base, data=message.encode(), env=env).decode().strip()
        self.command("update-ref", SAVED_REFS + self.branch, sha)
        diff_base = self.command("rev-parse", origin or base).decode().strip()
        stats = self.command("diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--numstat", "-z",
                             diff_base, sha).split(b"\0")
        counts = [r.split(b"\t", 2)[:2] for r in stats if r]
        rec = dict(ref=self.cp.wip_ref(self.branch), sha=sha, base=base, at=int(time.time()), reason=reason,
                   turn=self.state.get("turns", 0), session=self.state.get("session"),
                   diff_base=diff_base, expected_remote=self.expected_remote(),
                   files=len(counts), added=sum(int(a) for a, _ in counts if a.isdigit()),
                   deleted=sum(int(d) for _, d in counts if d.isdigit()), pushed=False)
        # Keep the local object and receipt before a network call, including a failed push.
        self.remember(rec)
        if local:
            (self.gd / LOCAL_AT).write_text(sha + "\n")
            print("== vendor checkpoint: %s (mid-turn: published after the turn's git check)" % label(rec), flush=True)
            return rec
        return self.offer(rec, spaced=spaced)

    def remember(self, rec: dict) -> None:
        with self.lock:
            self.state["snapshot"] = copy.deepcopy(rec)
            v.save(self.gd / "vendor-snapshot.json", rec)
            self.save()

    def reuse(self, base: str, tree: str, *, spaced: bool, local: bool = False) -> dict | None:
        rec = self.state.get("snapshot") or self.receipt()
        if not rec or rec.get("consumed") or rec.get("base") != base:
            return None
        if self.command("rev-parse", rec["sha"] + "^{tree}").decode().strip() != tree:
            return None
        rec = copy.deepcopy(rec)
        # An unchanged old worktree must not keep overwriting a newer host's side ref.
        if rec.get("pushed"):
            self.put(checkpoint_error=None)
        self.remember(rec)
        return rec if (local or rec.get("pushed")) else self.offer(rec, spaced=spaced)

    def check_history(self, rev: str) -> None:
        origin = self.cp.origin_ref(self.branch)
        if not origin:
            main_ref = "refs/remotes/origin/" + v.main_name(self.wt)
            try:
                self.command("rev-parse", "--verify", main_ref)
                origin = main_ref   # the seed is unpublished; main's old history is already on origin
            except v.Refused:
                origin = None
        history = self.command("rev-list", (origin + ".." + rev) if origin else rev).splitlines()
        names = {os.fsdecode(p) for commit in history for p in self.command(
            "ls-tree", "-r", "--name-only", "-z", commit.decode()).split(b"\0") if p}
        # a typed result a builder committed is no protected path: the launcher commits its removal (build_turn)
        fold = v.codex._fence().fold   # as safe_names reads it, so the two sets differ by no result file's case
        names = {p for p in names if not buildend.is_result_name(fold(p))}
        if set(self.safe_names(names)) != names:
            raise v.Held("vendor checkpoint history holds a protected path; no push")

    def expected_remote(self) -> str:
        if "checkpoint_remote" in self.state:
            return self.state["checkpoint_remote"]
        previous = self.state.get("snapshot") or self.receipt()
        # Older records have no observed remote. They may replace only their own
        # published snapshot, or an absent ref, never an unknown successor's work.
        return previous.get("sha", "") if previous.get("pushed") else previous.get("expected_remote", "")

    def remote_snapshot(self) -> str:
        rows = self.command("ls-remote", "--refs", "origin", self.cp.wip_ref(self.branch)).splitlines()
        return rows[0].split()[0].decode() if rows else ""

    def keep_recovery(self, sha: str) -> tuple[str, bool, str]:
        """An immutable, content-addressed sibling ref for work that must not be lost or restored: local first, then
        published under an absent-ref lease. (ref, published, the push's line)."""
        ref = self.cp.WIP_NS + "claude/recovery-" + sha
        self.command("update-ref", ref, sha)
        self.trusted()
        code, line = self.cp.publish_wip(self.gd, self.branch, self.state.get("session"), 5,
                                         head=sha, spaced=False, expected="", recovery=True)
        if code:
            # the absent-ref lease refuses a ref an earlier pass already published: read it back, never the push's words
            # (a TimeoutExpired is the same no: a builder's git may wait on builder-gh-heal past this call's bound)
            with contextlib.suppress(v.Refused, subprocess.SubprocessError):
                rows = self.command("ls-remote", "--refs", "origin", ref).splitlines()
                if rows and rows[0].split()[0].decode() == sha:
                    return ref, True, "recovery ref already on origin"
        return ref, code == 0 and line.startswith("pushed "), line

    def preserve_conflict(self, rec: dict) -> tuple[int, str]:
        ref, pushed, line = self.keep_recovery(rec["sha"])
        rec.update(recovery_ref=ref, recovery_pushed=pushed, recovery_note=line)
        self.remember(rec)
        return 3, "not pushed: the remote snapshot changed; kept conflicting work at %s (%s)" % (ref, line)

    def publish_snapshot(self, rec: dict, *, spaced: bool) -> tuple[int, str]:
        expected = rec.setdefault("expected_remote", self.expected_remote())
        remote = self.remote_snapshot()
        if remote == rec["sha"]:
            return 0, "pushed snapshot already present on origin: " + remote
        if remote != expected:
            return self.preserve_conflict(rec)
        code, line = self.cp.publish_wip(self.gd, self.branch, self.state.get("session"), 5,
                                         head=rec["sha"], spaced=spaced, expected=expected)
        if code:
            # A successor can publish after our read. The explicit lease prevents
            # that race from replacing it; retain our work under a separate ref.
            remote = self.remote_snapshot()
            if remote == rec["sha"]:
                return 0, "pushed snapshot already present on origin: " + remote
            if remote != expected:
                return self.preserve_conflict(rec)
        return code, line

    def _matches_branch(self, lines: list[str]) -> bool:
        """Whether a snapshot's message, as LINES, names this branch: by its key, or by name as before the key."""
        return "Branch-Key: " + siderefs.branch_key(self.branch) in lines or "Branch: " + self.branch in lines

    def offer(self, rec: dict, *, spaced: bool) -> dict:
        rec = copy.deepcopy(rec)   # never the state's own dict: its writes go through remember, under the lock
        self.trusted()
        v.fence(self.wt, self.cli, self.state.get("origin", ""), snapshot=True)
        sha = rec.get("sha", "")
        if not re.fullmatch(r"[0-9a-f]{40}", sha) or rec.get("ref") != self.cp.wip_ref(self.branch):
            raise v.Held("vendor snapshot receipt does not identify this branch's commit")
        if self.command("rev-parse", SAVED_REFS + self.branch).decode().strip() != sha:
            raise v.Held("vendor snapshot receipt differs from the local recovery ref")
        body = self.command("show", "-s", "--format=%B", sha).decode().splitlines()
        if TAG not in body or not self._matches_branch(body):
            raise v.Held("vendor snapshot receipt names no snapshot of this branch")
        self.check_history(sha)
        code, line = self.publish_snapshot(rec, spaced=spaced)
        if line.startswith("pushed "):
            rec["pushed"] = code == 0
            self.put(checkpoint_remote=sha, checkpoint_error=None)
            completion = self.completion()
            if completion and not completion.get("consumed") and completion.get("snapshot") != sha:
                self.remember_completion(dict(completion, superseded=True, replacement=sha))
        rec["push_note"] = line
        self.remember(rec)
        print("== vendor checkpoint: " + label(rec), flush=True)
        return rec

    def retry_pending(self, *, spaced: bool) -> dict | None:
        completion = self.completion()
        if completion and not completion.get("superseded"):
            if not completion.get("consumed"):
                completion = self.retry_completion(completion, spaced=spaced)
                if not completion.get("consumed") and not completion.get("superseded"):
                    raise v.Refused("vendor snapshot retirement publication is owed: " + str(completion.get("note")))
                return None   # never re-offer the obsolete partial tree while retirement is owed
            self.consume(completion)
        if self.retire_discarded():
            return None
        rec = self.state.get("snapshot") or self.receipt()
        if rec and not rec.get("consumed") and not rec.get("pushed") and rec.get("ref") == self.cp.wip_ref(self.branch):
            return self.offer(rec, spaced=spaced)
        return None

    def discarded(self, rec: dict) -> dict:
        """A cut continuation's snapshot, kept for inspection and never restored: its receipt says so before the reset
        (its commit's Reason says so to another host), and a clean end or rescue retires it from the side ref."""
        rec = dict(rec, restorable=False)
        self.remember(rec)
        return rec

    def retire_discarded(self) -> bool:
        """Retire a discarded continuation's snapshot, its object kept under a recovery ref. True when one was owed."""
        rec = self.state.get("snapshot") or self.receipt()
        if not rec or rec.get("consumed") or rec.get("restorable") is not False:
            return False
        if not rec.get("recovery_ref"):
            ref, pushed, line = self.keep_recovery(rec["sha"])
            rec = dict(rec, recovery_ref=ref, recovery_pushed=pushed, recovery_note=line)
            self.remember(rec)
        completion = self.retire_snapshot(rec["sha"])
        if not completion.get("consumed") and not completion.get("superseded"):
            raise v.Refused("vendor snapshot retirement publication is owed: " + str(completion.get("note")))
        return True

    def completed(self) -> None:
        """Retire this turn's own or adopted snapshot, keeping an owed publication until acknowledged; a discarded
        continuation's snapshot, of a turn after the completed one, is retired too (never restored over a newer tip)."""
        rec = self.state.get("snapshot") or self.receipt()
        if (rec and not rec.get("consumed") and rec.get("restorable") is False
                and rec.get("session") == self.state.get("session")):
            self.retire_discarded()
            return
        turn = self.state.get("completed_turn")
        if not (rec and not rec.get("consumed") and rec.get("turn") == turn
                and rec.get("session") == self.state.get("session")):
            rec = self.state.get("restored_snapshot")
        if (not rec or rec.get("consumed") or rec.get("turn") != turn
                or rec.get("session") != self.state.get("session")):
            return
        self.retire_snapshot(rec["sha"])

    def retire_snapshot(self, sha: str) -> dict:
        """Replace unfinished work with HEAD, durably and under the observed remote lease."""
        self.trusted()
        head = self.command("rev-parse", "HEAD").decode().strip()
        completion = dict(snapshot=sha, head=head, turn=self.state.get("completed_turn"), session=self.state.get("session"),
                          expected_remote=self.expected_remote(), consumed=False)
        self.command("update-ref", COMPLETED + self.branch, head)
        self.remember_completion(completion)   # durable before the first network attempt or curation
        return self.retry_completion(completion, spaced=False)

    def retire_pushed(self) -> None:
        """Retire the snapshot that holds nothing origin's own branch lacks: its base's tree, on a base HEAD holds, and HEAD
        pushed. A run whose launcher merged main and then stopped saves one just before its end's push, and the queue would
        read it as work no run has taken in (redrive._unsaved). HEAD may be past the base, as the end puts the brief back.
        An owed publication is settled here where the side ref left as it was adds nothing to the branch: none, that snapshot
        (`restore_sha` adopts it) or a commit HEAD holds. Any other, or one that does not read (Refused), stays owed: an older
        snapshot there would be restored over the finished build."""
        rec, origin = self.state.get("snapshot") or {}, self.cp.origin_ref(self.branch)
        if not (rec.get("sha") and rec.get("base") and origin) or rec.get("consumed"):
            return
        head, on_origin, tree, saved = self.command("rev-parse", "HEAD", origin, rec["base"] + "^{tree}", rec["sha"] + "^{tree}").decode().split()
        if head != on_origin or tree != saved or self.command("rev-list", "--count", rec["base"], "^" + head).strip() != b"0":
            return
        done = self.retire_snapshot(rec["sha"])
        if done.get("consumed") or done.get("superseded"):
            return
        left = done["expected_remote"]
        if left in ("", rec["sha"]) or self.command("rev-list", "--count", left, "^" + head).strip() == b"0":
            self.remember_completion(dict(done, superseded=True))
            self.consume(done)
            self.put(checkpoint_error=None)

    def completion(self) -> dict:
        if self.state.get("snapshot_completion"):
            return copy.deepcopy(self.state["snapshot_completion"])
        try:
            rec = json.loads((self.gd / "vendor-completion.json").read_text())
            return rec if isinstance(rec, dict) else {}
        except (OSError, ValueError):
            return {}

    def remember_completion(self, rec: dict) -> None:
        with self.lock:
            self.state["snapshot_completion"] = copy.deepcopy(rec)
            v.save(self.gd / "vendor-completion.json", rec)
            self.save()

    def consume(self, completion: dict, **why: object) -> None:
        rec = self.state.get("snapshot") or self.receipt()
        if rec and rec.get("sha") == completion["snapshot"] and not rec.get("consumed"):
            self.remember(dict(rec, consumed=True, completed_head=completion["head"],
                               completion_note=completion.get("note"), **why))
        adopted = self.state.get("restored_snapshot")
        if (adopted and adopted.get("turn") == completion.get("turn")
                and adopted.get("session") == completion.get("session")):
            self.put(restored_snapshot=dict(adopted, consumed=True))

    def retry_completion(self, rec: dict, *, spaced: bool) -> dict:
        rec = copy.deepcopy(rec)
        self.trusted()
        v.fence(self.wt, self.cli, self.state.get("origin", ""), snapshot=True)
        try:
            remote = self.remote_snapshot()
            if remote == rec["head"]:
                code, line = 0, "pushed completed head already present on origin"
            elif remote != rec["expected_remote"]:
                rec.update(superseded=True, note="the completion target was replaced on origin; no overwrite")
                self.remember_completion(rec)
                # its snapshot was finished (or discarded) here: never re-offered over the successor's work
                self.consume(rec, superseded_by=remote)
                return rec
            else:
                self.check_history(rec["head"])
                code, line = self.cp.publish_wip(self.gd, self.branch, self.state.get("session"), 5,
                                                head=rec["head"], spaced=spaced, expected=rec["expected_remote"])
            rec["note"] = line
            if code == 0 and line.startswith("pushed "):
                rec["consumed"] = True
                self.put(checkpoint_remote=rec["head"], checkpoint_error=None)
                self.consume(rec)
        except v.Tainted:
            raise
        except (v.Refused, OSError, subprocess.SubprocessError) as ex:
            if stopping(ex):
                raise
            rec["note"] = "completion publication owed: " + str(ex)[:400]
        self.remember_completion(rec)
        return rec

    def receipt(self) -> dict:
        try:
            rec = json.loads((self.gd / "vendor-snapshot.json").read_text())
            return rec if isinstance(rec, dict) else {}
        except (OSError, ValueError):
            return {}

    def attempt(self, reason: str, *, spaced: bool = False, local: bool = False) -> dict | None:
        try:
            return self.snapshot(reason, spaced=spaced, local=local)
        except v.Tainted:
            self.tainted = True
            raise
        except (v.Refused, OSError, subprocess.SubprocessError) as ex:
            if stopping(ex):
                raise
            self.put(checkpoint_error=str(ex)[:500])
            print("== vendor checkpoint: " + str(ex).replace("\n", " ")[:500], flush=True)
            return None

    @contextlib.contextmanager
    def during_turn(self, watch: bool = True) -> object:
        seen: dict = {}
        try:
            self.trust = code_trust(self.wt, seen=seen)
        except (OSError, subprocess.SubprocessError, ValueError) as ex:
            self.tainted = True
            raise v.Tainted("vendor checkpoint: the git dir's config or hooks became unreadable: %s" % ex) from ex
        self.rest = seen.get("rest")
        self.put(checkpoint_trust=self.trust)
        stop = threading.Event()
        self.in_turn = True

        def watch_turn() -> None:
            # Local only while the turn lives: it may have planted a hook since the trust check (the module's header)
            while not stop.wait(min(30, self.cp.PUSH_EVERY)):
                try:
                    self.attempt("mid-turn", spaced=True, local=True)
                except v.Refused:   # a taint (the turn's end holds it again), or the launcher's own stop
                    return

        worker = threading.Thread(target=watch_turn, name="vendor-checkpoint", daemon=True) if watch else None
        if worker:
            worker.start()
        turn_tainted = False
        try:
            yield
        except v.Tainted:
            turn_tainted = True
            self.tainted = True
            raise
        finally:
            stop.set()
            if worker:
                worker.join()
            try:
                if not turn_tainted:
                    self.trusted()   # still in_turn: a change since the turn started is the turn's
            finally:
                self.in_turn = False
            if not self.tainted:
                self.put(checkpoint_trust=self.trust)   # the last check: what rescue and requeue compare against

    def recovery_note(self) -> str | None:
        # keep_discarded may keep two snapshots (origin's and an owed local one): its list names each while its last
        # entry is still the newest recovery; any other road keeps one, in snapshot_recovery, which then reads alone
        last = self.state.get("snapshot_recovery")
        recs = self.state.get("snapshot_recoveries") or []
        if not recs or recs[-1] != last:
            recs = [last]
        recs = [r for r in recs if isinstance(r, dict) and r.get("ref")]
        if not recs:
            return None
        return " ".join(
            "Unfinished vendor work at %s was not restored (%s); it is kept at %s%s. Start from the branch tip; "
            "`git show %s` reads it if any of it is still wanted." % (
                rec["sha"], rec["why"], rec["ref"], " on origin" if rec.get("pushed") else " in this clone",
                rec["ref"]) for rec in recs)

    def restore(self, discard: bool = False, keep: str | None = None) -> str | None:
        """Restore saved work, merging over an advanced tip; divergent or conflicting work goes to a recovery ref and
        the build starts from the tip (`recovery_note` names it). `discard` retires the saved work instead; with `keep`
        (why, for the note) each snapshot the discard retires goes to its recovery ref first, as `recover` keeps one."""
        self.reconcile_completion()
        ref = self.cp.wip_ref(self.branch)
        # Observation is not permission to replace work. A failed restore must leave
        # rescue with no lease on the very snapshot that this host could not adopt.
        self.put(checkpoint_remote="")
        # --refmap= avoids opportunistically updating any branch tracking ref.
        r = subprocess.run(["git", "-c", "core.fsmonitor=false", "-C", str(self.wt), "fetch", "-q", "--refmap=",
                            "origin", "+%s:%s" % (ref, FETCHED + self.branch)], capture_output=True, timeout=60,
                           stdin=subprocess.DEVNULL, env=dict(git_env(), LC_ALL="C"))
        if r.returncode:
            if b"couldn't find remote ref" in r.stderr:
                observed = ""
            else:
                raise v.Refused("vendor checkpoint could not be read from origin; refusing to restart without it")
        else:
            observed = self.command("rev-parse", FETCHED + self.branch).decode().strip()
        # A previously published local copy must never outrank a later origin copy
        # merely because the hosts' wall clocks differ. Only an owed local offer competes.
        self.put(checkpoint_observed=observed)
        if discard:
            if keep:
                # before the lease below: a kept copy that never reached origin holds the discard (keep_discarded), and
                # a hold must leave no lease over the snapshot whose only other copy is then a local ref
                self.keep_discarded(observed, keep)
            self.put(snapshot_discarded=True, checkpoint_remote=observed)
            self.discard_saved(observed)
            return None
        if not observed:
            return self.restore_local()
        pending = self.receipt()
        refs = [FETCHED + self.branch]
        if pending and not pending.get("consumed") and not pending.get("pushed"):
            refs.append(SAVED_REFS + self.branch)
        sha = self.newest_snapshot(*refs)
        restored = self.restore_sha(sha) if sha else None
        recovered = self.state.get("snapshot_recovery") or {}
        if recovered.get("sha") == sha and not recovered.get("pushed"):
            return restored   # no lease over a snapshot whose only other copy is a local ref
        if not sha or sha == observed or pending.get("expected_remote") == observed:
            self.put(checkpoint_remote=observed)
        return restored

    def reconcile_completion(self) -> None:
        """A restart must acknowledge retirement before considering its obsolete snapshot."""
        rec = self.completion()
        if not rec or rec.get("superseded"):
            return
        if not rec.get("consumed"):
            rec = self.retry_completion(rec, spaced=False)
        if rec.get("consumed"):
            self.consume(rec)
        elif not rec.get("superseded"):
            # Held, never "for now": an exit-4 refusal frees the entry for any host, which would restore the
            # obsolete partial snapshot this host has already retired (its receipt is here alone)
            raise v.Held("vendor snapshot retirement publication is owed: %s; the queue sweep's rescue publishes it, "
                         "then dispatch again" % rec.get("note"))

    def keep_discarded(self, observed: str, why: str) -> None:
        """A discard nobody typed (a landing review round, which builds nothing) loses no one's unfinished turn: each
        vendor snapshot of this branch that `discard_saved` is about to replace with HEAD, origin's and an owed local
        one alike, is kept at its recovery ref first and named by `recovery_note` (each one: `snapshot_recoveries`). A
        completed head on the wip ref (a plain commit, no snapshot tag) is the branch's own work and needs no copy.
        A kept copy that did not reach origin (the push lock stepped back, a held push, the network) holds the discard:
        `discard_saved` would replace origin's snapshot, leaving a ref in this clone its only copy, which `restore`'s
        own road refuses to lease over too."""
        previous = self.state.get("snapshot") or self.receipt()
        seen, kept = [], []
        for sha in (observed, "" if previous.get("consumed") else previous.get("sha", "")):
            if not sha or sha in seen:
                continue
            seen.append(sha)
            try:
                body = self.command("show", "-s", "--format=%B", sha).decode().splitlines()
            except v.Refused:
                body = []   # an object this clone lacks: nothing here to keep, and discard_saved judges it as before
            if TAG in body and self._matches_branch(body):
                self.recover(sha, why)
                kept.append(dict(self.state["snapshot_recovery"]))
        if kept:
            self.put(snapshot_recoveries=kept)
        unpublished = [rec for rec in kept if not rec.get("pushed")]
        if unpublished:
            raise v.Held("a landing review round keeps the vendor snapshot it would discard, and %s did not reach origin "
                         "(%s); origin's snapshot stays until it does: dispatch the round again" % (
                             ", ".join("%s at %s" % (rec["sha"][:12], rec["ref"]) for rec in unpublished),
                             "; ".join(str(rec.get("note") or "not pushed") for rec in unpublished)))

    def discard_saved(self, observed: str) -> None:
        """An explicit discard must survive finalization, rescue and the next host's restore."""
        previous = self.state.get("snapshot") or self.receipt()
        pending = self.completion()
        sha = (previous.get("sha") if not previous.get("consumed") else "") or observed
        if not sha and pending and not pending.get("consumed") and not pending.get("superseded"):
            sha = pending["snapshot"]
        if not sha:
            return
        completion = self.retire_snapshot(sha)
        if completion.get("superseded"):
            raise v.Held("the vendor snapshot changed during discard; inspect it before discarding again")
        if not completion.get("consumed"):
            raise v.Refused("discarded vendor snapshot publication is owed: " + str(completion.get("note")))

    def newest_snapshot(self, *refs: str) -> str | None:
        candidates = []
        for ref in refs:
            try:
                sha = self.command("rev-parse", "--verify", ref).decode().strip()
                body = self.command("show", "-s", "--format=%B", sha).decode().splitlines()
                if TAG in body and self._matches_branch(body):
                    stamp = next(int(l.split(": ", 1)[1]) for l in body if l.startswith("Snapshot-Time: "))
                    candidates.append((stamp, sha))
            except (v.Refused, ValueError, StopIteration):
                candidates.append((0, ""))   # an absent ref or Claude's plain committed mid-turn head
        return max(candidates, default=(0, ""))[1] or None

    def restore_local(self) -> str | None:
        if self.receipt().get("consumed"):
            return None
        sha = self.newest_snapshot(SAVED_REFS + self.branch)
        return self.restore_sha(sha) if sha else None

    def recover(self, sha: str, why: str) -> None:
        """No hold and no drop: a snapshot that cannot be restored over the tip goes to its recovery ref, named in the
        record and the first prompt, and the build starts from the branch tip."""
        ref, pushed, line = self.keep_recovery(sha)
        self.put(snapshot_recovery=dict(ref=ref, sha=sha, why=why, pushed=pushed, note=line))
        print("== vendor checkpoint: %s; kept at %s (%s)" % (why, ref, line), flush=True)

    def restore_sha(self, sha: str) -> str | None:
        ref = self.cp.wip_ref(self.branch)
        body = self.command("show", "-s", "--format=%B", sha).decode()
        if TAG not in body.splitlines() or not self._matches_branch(body.splitlines()):
            return None   # Claude's committed mid-turn head: never treat it as a vendor snapshot
        reason = next((l[len("Reason: "):] for l in body.splitlines() if l.startswith("Reason: ")), "")
        if reason in NOT_RESTORED:
            self.recover(sha, "a cut continuation's half-done work is never restored over the branch")
            return None
        base = self.command("rev-parse", sha + "^").decode().strip()
        head = self.command("rev-parse", "HEAD").decode().strip()
        if self.command("rev-parse", sha + "^{tree}") == self.command("rev-parse", head + "^{tree}"):
            self.adopt(sha)
            return None   # the branch already carries every saved file
        if base != head:
            # A descendant can contain an unrelated commit or dispatch's --after merge.
            # Merge the saved delta; ancestry alone proves no incorporation of unfinished work.
            r = subprocess.run(["git", "-C", str(self.wt), "merge-base", "--is-ancestor", base, head], capture_output=True,
                               stdin=subprocess.DEVNULL, timeout=30)
            if r.returncode == 0:
                version = re.search(rb"git version (\d+)\.(\d+)", self.command("version"))
                if not version or tuple(int(p) for p in version.groups()) < (2, 38):
                    raise v.Held("restoring a vendor snapshot over an advanced branch needs git 2.38 or newer")
                try:
                    tree = self.command("merge-tree", "--write-tree", head, sha).decode().splitlines()[0]  # cq: git-floor git 2.38 checked immediately above
                except v.Refused:
                    self.recover(sha, "unfinished snapshot %s at %s conflicts with the advanced branch" % (ref, sha))
                    return None
                if tree == self.command("rev-parse", head + "^{tree}").decode().strip():
                    self.adopt(sha)
                    return None   # the advanced branch already incorporates the saved changes
                return self.restore_tree(tree, head, ref, sha)
            r = subprocess.run(["git", "-C", str(self.wt), "merge-base", "--is-ancestor", head, base],
                               capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
            if r.returncode:
                # never judged by the hosts' clocks (a curation's committer time against Snapshot-Time): kept, not dropped
                self.recover(sha, "vendor snapshot %s at %s diverges from the branch" % (ref, sha))
                return None
        return self.restore_tree(sha, head, ref, sha)

    def restore_tree(self, tree: str, head: str, ref: str, snapshot: str) -> str:
        tree_names = [os.fsdecode(p) for p in self.command("ls-tree", "-r", "--name-only", "-z", tree).split(b"\0") if p]
        if set(self.safe_names(tree_names)) != set(tree_names):
            raise v.Held("vendor snapshot holds a protected path; nothing restored")
        # Keep existing local edits only if they already equal the snapshot. Never overwrite an ignored file.
        if self.command("status", "--porcelain", "-uall").strip():
            if self.tree(head) != self.command("rev-parse", tree + "^{tree}").decode().strip():
                raise v.Held("local work differs from the vendor snapshot; nothing overwritten")
        else:
            if self.restore_blocked(head, tree):
                raise v.Held("a local file blocks vendor snapshot restore; nothing overwritten")
            self.command("read-tree", "--reset", "-u", tree)
            self.command("reset", "-q", head)   # restore edits, never a snapshot commit on the branch
        self.adopt(snapshot)
        return "Restored unfinished vendor work from %s at %s; continue it before starting new work." % (ref, snapshot)

    def adopt(self, snapshot: str) -> None:
        self.put(restored_snapshot=dict(ref=self.cp.wip_ref(self.branch), sha=snapshot, turn=self.state.get("turns", 0) + 1,
                                        session=self.state.get("session"), consumed=False))

    def restore_blocked(self, head: str, sha: str) -> bool:
        added = self.command("diff", "--name-only", "--diff-filter=A", "-z", head, sha).split(b"\0")
        tracked = {os.fsdecode(p) for p in self.command("ls-tree", "-r", "--name-only", "-z", head).split(b"\0") if p}
        for raw in added:
            if not raw:
                continue
            rel = Path(os.fsdecode(raw))
            if os.path.lexists(self.wt / rel) and not self.tracked_directory(rel, tracked):
                return True
            for parent in rel.parents:
                path = self.wt / parent
                if str(parent) not in tracked and os.path.lexists(path) and (path.is_symlink() or not path.is_dir()):
                    return True
        return False

    def tracked_directory(self, rel: Path, tracked: set[str]) -> bool:
        """A directory may yield to a saved leaf only when every entry belongs to HEAD."""
        owned = set()
        for name in tracked:
            path = Path(name)
            owned.add(path)
            owned.update(path.parents)
        root = self.wt / rel
        if rel not in owned or not stat.S_ISDIR(root.lstat().st_mode):
            return False
        pending = [root]
        while pending:
            for child in pending.pop().iterdir():
                if child.relative_to(self.wt) not in owned:
                    return False
                if stat.S_ISDIR(child.lstat().st_mode):
                    pending.append(child)
        return True

    def fingerprint(self) -> str:
        """What a confirmed rescue saw, without hashing a blob: HEAD, the index's stat and every listed leaf's."""
        h = hashlib.sha256(self.command("rev-parse", "HEAD").strip())
        index = Path(self.command("rev-parse", "--path-format=absolute", "--git-path", "index").decode().strip())
        names = sorted(p for p in self.command("ls-files", "-z", "--cached", "--others", "--exclude-standard").split(b"\0") if p)
        for path, name in [(index, b"\0index")] + [(self.wt / os.fsdecode(n), n) for n in names]:
            try:
                st = path.lstat()
                h.update(name + b"\0%o:%d:%d:%d\0" % (st.st_mode, st.st_size, st.st_mtime_ns, st.st_ino))
            except OSError:
                h.update(name + b"\0-\0")
        return h.hexdigest()


def process_gone(pid: int | None, started: str | None = None) -> bool:
    if pid is None:
        return True
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    current = v.codex._pstart(pid) if started else None
    return bool(current and started and current != started)   # an unknown birth remains live


def salvage_refusal(state: dict) -> str:
    """Why a stopped vendor run's worktree may not meet git that runs code (dispatch-rc's salvage_run pushes there as the
    launcher), or "" where its hooks and config are as the run's last check recorded them. A run that recorded no digest,
    marked its own worktree unsafe or whose turn still runs (it may write the git dir after this read) is refused, as
    rescue refuses it. Reads through code_trust alone: no hook, filter or fsmonitor runs."""
    trust = state.get("checkpoint_trust")
    if not trust or not isinstance(trust, str):
        return "the run recorded no git trust digest"
    if tainted_record(state):
        return "the run marked its worktree unsafe"
    if not process_gone(state.get("turn_pid"), state.get("turn_proc_start")):
        return "its vendor process has not ended yet"
    try:
        now = code_trust(state["wt"], legacy=not trust.startswith(TRUST_V2))
    except (OSError, subprocess.SubprocessError, ValueError) as ex:
        return "the git dir's config or hooks do not read: %s" % ex
    return "" if now == trust else "git's code-running config or hooks changed since the run's last check"


def merged_save(record: Path, state: dict) -> Callable[[], None]:
    """A save for a reader of another process's record (rescue, requeue): only the keys this process changed, written
    over the record as it is on disk now, and nothing written when nothing changed. A whole stale copy would clobber
    what a later writer added (--report-end, --handover, a requeue's REQUEUED end)."""
    seen = copy.deepcopy(state)

    def save() -> None:
        disk = json.loads(Path(record).read_text())   # unreadable: raise, never a write over it
        changed = False
        for key, value in state.items():
            if key in seen and seen[key] == value:
                continue
            seen[key] = copy.deepcopy(value)
            if disk.get(key) != value:
                disk[key] = copy.deepcopy(value)
                changed = True
        if changed:
            v.save(record, disk)
    return save


def note_snapshot(record: Path, state: dict, saved: dict, fallback: str) -> None:
    """Name the saved snapshot in the record's end reason, read from disk just before the write."""
    try:
        base = str(json.loads(Path(record).read_text()).get("end_reason") or "")
    except (OSError, ValueError):
        base = str(state.get("end_reason") or "")
    state["end_reason"] = (base or fallback).split("; snapshot refs/wip/", 1)[0] + "; snapshot " + label(saved)


def requeue(record: Path) -> str:
    """Save an ended vendor run before its requeue, including a deferred outbox replay."""
    state = json.loads(record.read_text())
    if tainted_record(state):
        raise v.Held("the vendor run left an unsafe worktree; its requeue stays held")
    cli = state.get("agent") or {"codex": "codex", "agy": "antigravity"}.get(state.get("cli"))
    if cli not in v.CLIS or not state.get("wt"):
        raise v.Refused("the vendor requeue's CLI or worktree does not read")
    save = merged_save(record, state)
    cp = Checkpoints(state["wt"], cli, state, save, recorded=True)
    if cp.branch != state.get("branch"):
        raise v.Held("the vendor worktree moved to another branch; its requeue stays held")
    with (cp.gd / "vendor.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as ex:
            raise v.Refused("its vendor launcher is still saving the stopped turn") from ex
        if (not process_gone(state.get("pid"), state.get("proc_start"))
                or not process_gone(state.get("turn_pid"), state.get("turn_proc_start"))):
            raise v.Refused("its vendor process has not ended yet")
        owner = v.common.read_owner(cp.gd)
        if (owner and owner.get("session") != state.get("session") and not owner.get("handover")
                and time.time() - owner.get("seen", 0) < v.common.OWNER_TTL):
            raise v.Refused("another session holds the vendor worktree")
        if not state.get("turns"):
            return cp.command("rev-parse", "HEAD").decode().strip()   # no vendor turn wrote here
        saved = cp.snapshot("requeued vendor turn")
        if saved and not saved.get("pushed"):
            raise v.Refused("the vendor snapshot push is owed: " + label(saved))
        completion = cp.completion()
        if completion and not completion.get("consumed") and not completion.get("superseded"):
            raise v.Refused("vendor snapshot retirement publication is owed: " + str(completion.get("note")))
        if saved:
            note_snapshot(record, state, saved, str(state.get("ending") or state.get("end_reason") or "requeued vendor"))
            save()
        return cp.command("rev-parse", "HEAD").decode().strip()


class Rescued(set):
    """The (session, worktree, branch) keys whose work origin acknowledged; `why` holds the last reason for each one
    rescue could not confirm, which the queue's bounded wait names when it gives up."""
    def __init__(self) -> None:
        super().__init__()
        self.why: dict = {}


def rescue(folder: Path) -> Rescued:
    """The queue sweep's dead-worktree road, under the same lock as a new build."""
    confirmed = Rescued()
    latest = {}
    for path in sorted(Path(folder).glob("*.json")):
        try:
            state = json.loads(path.read_text())
            wt = state.get("wt")
            if wt:
                old = latest.get(wt)
                if not old or state.get("started", 0) >= old[1].get("started", 0):
                    latest[wt] = path, state
        except (OSError, ValueError, AttributeError, TypeError):  # cq: silent-handler malformed records identify no worktree
            continue
    for wt, (path, state) in latest.items():
        key = (state.get("session"), str(wt), state.get("branch"))
        try:
            if state.get("mode") != "vendor":
                continue
            if not Path(wt).is_dir():
                confirmed.add(key)   # nothing left on this host to rescue
                continue
            if tainted_record(state):
                confirmed.why[key] = "the run left an unsafe worktree (a taint or an unproven tree): nothing is pushed"
                continue
            if state.get("remedy") and not state.get("turns"):
                # park-prevention S3: a remedy runs no vendor turn, so it never records a receipt or trust digest and
                # nothing of a builder's is owed here: confirmed once its launcher is gone (round 1's review, item 18)
                if process_gone(state.get("pid"), state.get("proc_start")):
                    confirmed.add(key)
                else:
                    confirmed.why[key] = "its vendor process has not ended yet"
                continue
            if not any(k in state for k in FEATURE_KEYS):
                confirmed.why[key] = "a run from before vendor checkpoints: it recorded no receipt or trust digest"
                continue
            if (not process_gone(state.get("pid"), state.get("proc_start"))
                    or not process_gone(state.get("turn_pid"), state.get("turn_proc_start"))):
                confirmed.why[key] = "its vendor process has not ended yet"
                continue
            cli = state.get("agent") or {"codex": "codex", "agy": "antigravity"}.get(state.get("cli"))
            if cli not in v.CLIS:
                confirmed.why[key] = "the run's vendor CLI does not read"
                continue
            if (not state.get("turns") or state.get("ended")) and not owed(state):
                confirmed.add(key)   # no vendor turn wrote here, or its end left nothing owed
                continue
            save = merged_save(path, state)
            cp = Checkpoints(wt, cli, state, save, recorded=True)
            with (cp.gd / "vendor.lock").open("a") as lock:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    confirmed.why[key] = "a vendor launcher holds the worktree's lock"
                    continue
                owner = v.common.read_owner(cp.gd)
                if (owner and owner.get("session") != state.get("session") and not owner.get("handover")
                        and time.time() - owner.get("seen", 0) < v.common.OWNER_TTL):
                    confirmed.why[key] = "another session holds the vendor worktree"
                    continue
                if v.git(wt, "branch", "--show-current") != state.get("branch"):
                    confirmed.why[key] = "the vendor worktree moved to another branch"
                    continue
                seen = cp.fingerprint()
                if seen == state.get("rescue_fingerprint") and not owed(state):
                    confirmed.add(key)   # unchanged since a confirmed rescue: no re-snapshot, no record write
                    continue
                cp.trusted()
                # A dead run takes the final-offer road, including inside PUSH_EVERY.
                # A skipped periodic offer proves nothing about the work left on disk.
                saved = cp.attempt("dead-worktree rescue")
                if saved:
                    note_snapshot(path, state, saved, "vendor run died")
                    save()
                completion = cp.completion()
                if (not state.get("checkpoint_error") and (saved is None or saved.get("pushed"))
                        and (not completion or completion.get("consumed") or completion.get("superseded"))):
                    confirmed.add(key)
                    cp.put(rescue_fingerprint=seen)
                else:
                    confirmed.why[key] = str(state.get("checkpoint_error") or (saved or {}).get("push_note")
                                             or completion.get("note") or "origin has not acknowledged the snapshot")[:300]
        except (v.Refused, OSError, subprocess.SubprocessError) as ex:
            confirmed.why[key] = str(ex).replace("\n", " ")[:300]
            print("== vendor rescue: " + confirmed.why[key], flush=True)
    return confirmed


def spent_dirt(wt: Path | str, remote: str) -> str | None:
    """park-prevention S3 (round 2's review): a builder whose sandbox held keeps its work uncommitted in its worktree
    (a snapshot never changes the builder's index or HEAD), while the remedy run on another host committed that work
    from the pushed snapshot; the arm's next fire there then fails dispatch's fast-forward to origin's branch on that
    dirt, and stalecopy refuses a dirty tree. The dirt is spent when the worktree, read as a snapshot reads it, is a
    snapshot commit of HEAD that origin's branch REMOTE holds, and every dirty path is one that snapshot changed:
    then the tracked files go back to HEAD and the snapshot's untracked files are removed (origin holds every byte),
    and the line saying so is returned. Anything else (more dirt, a rename, another tree, a read that fails) returns
    None with the tree untouched, and the fire's road goes on as before. A typed result a killed launcher left untracked
    is no work: where it is the only dirt it is removed, since stalecopy, which runs next, refuses a copy for it."""
    wt = Path(wt)
    try:
        cp = Checkpoints(wt, "codex", {}, lambda: None, recorded=True)
        def status(left=None):
            """The dirt's rows, less an untracked typed result a killed launcher left (named in LEFT, where given)."""
            rows = [r for r in cp.command("status", "--porcelain=v1", "-z", "--untracked-files=all").split(b"\0") if r]
            mine = [r for r in rows if r[:2] == b"??" and buildend.is_result_name(os.fsdecode(r[3:]))]
            if left is not None:
                left += [os.fsdecode(r[3:]) for r in mine]
            return [r for r in rows if r not in mine]

        left = []
        rows = status(left)
        if not rows:
            for name in left:
                (wt / name).unlink()
        if not rows or any(r[:1] in (b"R", b"C") or r[1:2] in (b"R", b"C") for r in rows):
            return None   # nothing to spend, or a rename's second path would be misread
        dirty = {os.fsdecode(r[3:]) for r in rows}
        if not dirty <= set(cp.safe_names(dirty)):
            return None   # a snapshot omits protected paths; their deletion from its tree proves none of their bytes
        head = cp.command("rev-parse", "HEAD").decode().strip()
        trees = {cp.tree(head, filters=True), cp.tree(head, filters=False)}
        found = None
        for line in cp.command("rev-list", "--format=%T %P", head + ".." + remote).decode().splitlines():
            if line.startswith("commit "):
                sha = line.split()[1]
                continue
            parts = line.split()
            if parts and parts[0] in trees and parts[1:2] == [head] \
                    and TAG in cp.command("cat-file", "commit", sha).decode(errors="replace"):
                found = (sha, parts[0])
                break
        if not found:
            return None
        index = cp.command("write-tree").decode().strip()
        if index not in (cp.command("rev-parse", head + "^{tree}").decode().strip(), found[1]):
            return None   # reset also replaces the index: its independent version must be saved on origin too
        # no rename detection: a move lists both its paths, as the dirt (a deletion and a new file) does
        changed = {os.fsdecode(p) for p in cp.command("diff", "--no-ext-diff", "--no-renames", "--name-only", "-z",
                                                       head, found[1]).split(b"\0") if p}
        if not dirty <= changed:
            return None   # dirt the snapshot does not hold is no one's to drop
        ignored = cp.command("ls-files", "--others", "--ignored", "--exclude-standard", "-z").split(b"\0")
        if any(ignored):
            restored = {row.split(b"\t", 1)[1] for row in cp.command("ls-tree", "-r", "-z", head).split(b"\0")
                        if row.startswith((b"100", b"120"))}
            for name in ignored:
                parts = name.split(b"/")
                if any(b"/".join(parts[:i]) in restored for i in range(1, len(parts))):
                    return None   # reset would remove this ignored descendant with the directory blocking HEAD
        untracked = {os.fsdecode(r[3:]) for r in rows if r[:2] == b"??"}
        cp.command("reset", "-q", "--hard", "HEAD")
        for p in sorted(untracked):
            with contextlib.suppress(FileNotFoundError, NotADirectoryError):
                parents = [parent for parent in reversed(Path(p).parents) if parent != Path(".")]
                if not all(stat.S_ISDIR((wt / parent).lstat().st_mode) for parent in parents):
                    continue
                if not stat.S_ISDIR((wt / p).lstat().st_mode):
                    (wt / p).unlink()
        if status():
            return None
        return "the worktree's uncommitted work is snapshot %s, which origin's %s holds: reset to HEAD" % (
            found[0][:12], remote)
    except (v.Refused, v.Held, OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["spent"] and len(sys.argv) == 4:
        said = spent_dirt(sys.argv[2], sys.argv[3])
        if said:
            print(said)
        sys.exit(0 if said else 1)
    if sys.argv[1:2] == ["salvage"] and len(sys.argv) == 3:   # a run record on stdin: `clear` and 0, or the refusal and 3
        import signal
        signal.signal(signal.SIGALRM, signal.SIG_DFL)   # its own end: dispatch-rc's salvage_run may die while it waits
        signal.setitimer(signal.ITIMER_REAL, float(sys.argv[2]))
        said = salvage_refusal(json.load(sys.stdin))
        print(said or "clear")
        sys.exit(3 if said else 0)
    print("usage: vendorcheckpoint.py spent <worktree> <remote ref> | salvage <seconds> < <run record>", file=sys.stderr)
    sys.exit(2)
