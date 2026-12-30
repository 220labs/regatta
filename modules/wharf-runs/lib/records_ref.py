"""Fleet records ref writer (evolve-any-node-build S7): `dispatch-queue records put`.

Each host writes only its own ref, `refs/regatta/records/<host>`, on the queue's home (`wharf-runs/queue-repo`),
so the owner's push rule (D6-A: dispatch's queue verbs alone push `refs/regatta/*`) stays intact and no reader
needs ssh (R10). The day's first push (UTC day) is a root commit; later pushes the same day sit on top of it,
bounding uncollected object growth on GitHub (R14).
The ref's host component is `common.own_mark(row_name(host))`, a stable neutral identifier.
"""
from __future__ import annotations

import datetime as dt
import os
import random
import re
import stat
import subprocess
import time
import uuid
import zlib
from pathlib import Path
from typing import Any

RECORDS_REF_PREFIX = "refs/regatta/records/"
MAX_FILES = 500
MAX_RAW_BYTES = 100 * 1024 * 1024
DAY_RE = re.compile(r"^\d{4}-\d\d-\d\d$")
DAY_TRAILER_RE = re.compile(r"^Day:\s*(\d{4}-\d\d-\d\d)\s*$", re.M)
HOST_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


def safe_host_ref(host_word: str) -> str:
    """Validate HOST_WORD as a single git ref component and return its records ref."""
    if (not host_word or not HOST_RE.fullmatch(host_word) or ".." in host_word
            or host_word.endswith(".lock") or host_word.endswith(".")):
        raise ValueError("invalid host name for records ref: %r" % (host_word,))
    return RECORDS_REF_PREFIX + host_word


def _max_bytes() -> int:
    raw = (os.environ.get("DISPATCH_RECORDS_MAX_BYTES") or "").strip()
    if raw.isdigit() and int(raw) > 0:
        return int(raw)
    return MAX_RAW_BYTES


def _read_regular_file(path: Path) -> bytes:
    """Read a regular file without following a symlink at the leaf."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(str(path), flags)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError("not a regular file: %s" % path.name)
        chunks = []
        while True:
            buf = os.read(fd, 65536)
            if not buf:
                break
            chunks.append(buf)
        return b"".join(chunks)
    finally:
        os.close(fd)


def scan_tree(root_dir: Path, max_bytes: int | None = None) -> tuple[dict[str, Any], dict[str, int]]:
    """Read ROOT_DIR into a nested {name: bytes | dict} tree, refusing symlinks, dot-files and over-cap copies."""
    cap = _max_bytes() if max_bytes is None else max_bytes
    try:
        rst = os.lstat(root_dir)
    except OSError as exc:
        raise ValueError("records directory does not read (%s)" % (exc.strerror or type(exc).__name__))
    if stat.S_ISLNK(rst.st_mode) or not stat.S_ISDIR(rst.st_mode):
        raise ValueError("records directory must be a real directory, not a symlink")

    stats = {"files": 0, "raw_bytes": 0, "zlib_bytes": 0}

    def walk(folder: Path) -> dict[str, Any]:
        node: dict[str, Any] = {}
        try:
            entries = sorted(os.scandir(folder), key=lambda e: e.name)
        except OSError as exc:
            raise ValueError("directory does not list (%s)" % (exc.strerror or type(exc).__name__))
        for entry in entries:
            name = entry.name
            if (not name or name.startswith(".") or "/" in name or "\x00" in name
                    or "\n" in name or "\r" in name):
                raise ValueError("disallowed entry name in records tree: %r" % (name,))
            try:
                name.encode("utf-8")
            except UnicodeEncodeError:
                raise ValueError("non-UTF-8 entry name in records tree: %r" % (name,))
            try:
                est = os.lstat(entry.path)
            except OSError as exc:
                raise ValueError("entry does not stat (%s): %s" % (exc.strerror or type(exc).__name__, name))
            if stat.S_ISLNK(est.st_mode):
                raise ValueError("symlinks are not allowed in records tree: %s" % name)
            if stat.S_ISDIR(est.st_mode):
                sub = walk(Path(entry.path))
                if sub:
                    node[name] = sub
                continue
            if not stat.S_ISREG(est.st_mode):
                raise ValueError("only regular files are allowed in records tree: %s" % name)
            stats["files"] += 1
            if stats["files"] > MAX_FILES:
                raise ValueError("records tree exceeds %d files" % MAX_FILES)
            try:
                data = _read_regular_file(Path(entry.path))
            except OSError as exc:
                raise ValueError("file does not read (%s): %s" % (exc.strerror or type(exc).__name__, name))
            stats["raw_bytes"] += len(data)
            if stats["raw_bytes"] > cap:
                raise ValueError("records tree exceeds %d bytes raw (%d)" % (cap, stats["raw_bytes"]))
            stats["zlib_bytes"] += len(zlib.compress(data, 6))
            node[name] = data
        return node

    return walk(root_dir), stats


def _sha_bytes(sha_fn: Any, result: subprocess.CompletedProcess[bytes], what: str) -> str:
    return sha_fn(
        subprocess.CompletedProcess(
            result.args,
            result.returncode,
            result.stdout.decode("ascii", "replace"),
            result.stderr.decode("utf-8", "replace"),
        ),
        what,
    )


def write_tree(store: Any, tree_map: dict[str, Any], sha_fn: Any) -> str:
    """Write TREE_MAP into STORE's git object database and return the root tree SHA."""
    entries: list[bytes] = []
    for name in sorted(tree_map):
        val = tree_map[name]
        encoded = name.encode("utf-8")
        if isinstance(val, dict):
            if not val:
                continue
            sub_sha = write_tree(store, val, sha_fn)
            entries.append(b"040000 tree %s\t%s" % (sub_sha.encode("ascii"), encoded))
        else:
            blob_res = store.gitb("hash-object", "-w", "--no-filters", "--stdin", input=val)
            blob_sha = _sha_bytes(sha_fn, blob_res, "records blob %s" % name)
            entries.append(b"100644 blob %s\t%s" % (blob_sha.encode("ascii"), encoded))
    payload = (b"\0".join(entries) + b"\0") if entries else b""
    res = store.gitb("mktree", "-z", input=payload)
    return _sha_bytes(sha_fn, res, "records tree")


def tip_info(store: Any, base: str) -> tuple[str | None, int, str | None]:
    """(tree_sha, parent_count, utc_day) of commit BASE, or (None, 0, None) when absent."""
    if not base:
        return None, 0, None
    tr = store.git("rev-parse", "-q", "--verify", base + "^{tree}")
    tree_sha = tr.stdout.strip() if tr.returncode == 0 else None
    pr = store.git("rev-list", "--parents", "-n", "1", base)
    parts = pr.stdout.strip().split() if pr.returncode == 0 else []
    parent_count = max(0, len(parts) - 1) if parts else 0
    mr = store.git("show", "-s", "--format=%B", base)
    m = DAY_TRAILER_RE.search(mr.stdout) if mr.returncode == 0 else None
    return tree_sha, parent_count, (m.group(1) if m else None)


def make_store(queue_mod: Any, url: str, ref: str) -> Any:
    """A Fleet store scoped to one host's records ref."""
    class Records(queue_mod.Fleet):
        name = "records"

        def __init__(self, store_url: str, store_ref: str) -> None:
            super().__init__(store_url, store_ref)

        def _queue_only(self, *a: Any, **k: Any) -> None:
            raise NotImplementedError("the records ref is written by records_ref.put() alone")

        do = write = view = entries = read = register_copy = _queue_only

        def down_key(self) -> tuple[str, str]:
            return (self.url, self.ref)

    return Records(url, ref)


def _result(
    host_word: str,
    ref: str,
    result: str,
    stats: dict[str, int],
    *,
    commit: str | None = None,
    tree: str | None = None,
    root: bool = True,
    day: str = "",
    why: str | None = None,
) -> dict[str, Any]:
    return {
        "host": host_word,
        "ref": ref,
        "result": result,
        "commit": commit,
        "tree": tree,
        "root": root,
        "day": day,
        "why": why,
        **stats,
    }


def _push_loop(
    queue_mod: Any,
    store: Any,
    tree_map: dict[str, Any],
    stats: dict[str, int],
    *,
    host_word: str,
    ref: str,
    today: str,
    root: bool | None,
) -> tuple[dict[str, Any], int]:
    """Fetch, build commit (day's first push root, later same-day pushes stacked), and push with retry."""
    last = ""
    new_tree: str | None = None
    use_root = True
    try:
        for i in range(queue_mod.TRIES):
            store.push_out = ""
            base = store.fetch()
            if new_tree is None:
                new_tree = write_tree(store, tree_map, queue_mod._sha)
            tip_tree, parent_count, tip_day = tip_info(store, base)
            if root is True:
                use_root = True
            elif root is False:
                use_root = not base
            else:
                use_root = (not base) or (tip_day != today)
            if base and tip_tree == new_tree and (not use_root or parent_count == 0):
                return _result(host_word, ref, "unchanged", stats, commit=base, tree=new_tree, root=(parent_count == 0), day=today), 0
            msg = "records: %s %s\n\nDay: %s\nwrite %s" % (host_word, today, today, uuid.uuid4().hex)
            args = ["commit-tree", new_tree]
            if not use_root and base:
                args += ["-p", base]
            args += ["-m", msg]
            commit = queue_mod._sha(store.git(*args), "the records commit")
            st, text = store.push(commit, base)
            if st == "ok":
                return _result(host_word, ref, "pushed", stats, commit=commit, tree=new_tree, root=use_root, day=today), 0
            last = text
            if st in ("down", "refused"):
                return _result(host_word, ref, st, stats, tree=new_tree, root=use_root, day=today, why=text[:200] or None), 6
            if i + 1 < queue_mod.TRIES:
                time.sleep(random.uniform(0.2, 0.8) * (i + 1))
    except (queue_mod.Unreachable, queue_mod.Torn) as exc:
        return _result(host_word, ref, "down", stats, tree=new_tree, root=use_root, day=today, why=str(exc)[:200] or None), 6
    return _result(host_word, ref, "contended", stats, tree=new_tree, root=use_root, day=today, why=last[:200] or None), 6


def put(
    queue_mod: Any,
    host: str,
    dir_path: Path,
    *,
    day: str | None = None,
    root: bool | None = None,
    dry_run: bool = False,
) -> tuple[dict[str, Any], int]:
    """Publish DIR_PATH onto HOST's own records ref. Returns (summary_dict, exit_code)."""
    host_word = queue_mod.common.own_mark(queue_mod.row_name(host))
    try:
        safe_host_ref(queue_mod.row_name(host))
        ref = safe_host_ref(host_word)
    except ValueError as exc:
        raise queue_mod.Refused("dispatch-queue records put: %s" % exc)
    today = day or dt.datetime.fromtimestamp(queue_mod.now(), dt.timezone.utc).strftime("%Y-%m-%d")
    if not DAY_RE.fullmatch(today):
        raise queue_mod.Refused("dispatch-queue records put: --day must be YYYY-MM-DD (got %r)" % (today,))
    try:
        tree_map, stats = scan_tree(Path(dir_path))
    except ValueError as exc:
        raise queue_mod.Refused("dispatch-queue records put: %s" % exc)

    url = queue_mod.home()
    if dry_run:
        out = _result(
            host_word, ref, "dry-run", stats,
            root=True if root is None else bool(root),
            day=today,
            why=None if url else "no queue home here (wharf-runs/queue-repo)",
        )
        out["home"] = bool(url)
        return out, 0

    if not url:
        raise queue_mod.Refused(
            "dispatch-queue records put: no queue home here (wharf-runs/queue-repo), so no records ref",
            6,
        )

    store = make_store(queue_mod, url, ref)
    return _push_loop(queue_mod, store, tree_map, stats, host_word=host_word, ref=ref, today=today, root=root)
