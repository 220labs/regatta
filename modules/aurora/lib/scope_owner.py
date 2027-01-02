"""Exclusive per-scope ownership for Aurora's weekly council (council-pass-redo S4).

One canonical scope has one persistent host-local lock file and one durable owner record under
$AURORA_OWNER_STATE (else $REGATTA_STATE/aurora/scope-owners, else .local/state/regatta/aurora/scope-owners in the
home folder), independent of date, model, login and log rotation.

The lock is a nonblocking flock on a stable regular file that is never unlinked and never inherited by children
(FD_CLOEXEC). Every transition (claim, scratch reservation and confirmation, writer/worker/pen intent, registration
and terminal outcome, cleanup debt tracking, and final retirement) runs under the held lock, re-verifies the on-disk
record against the active token, writes a private 0600 temp file, fsyncs it, atomically replaces the owner record,
and fsyncs the state directory. Retirement deletes the owner record last, only when no created scratch, active or
uncertain handle, or cleanup debt remains, and leaves the lock inode intact.

A record whose owner died is taken over by `adopt` (S7, lib/scope_recovery.py): the same lock, the same token, and `reconcile`
for the handles that owner left active, which no live owner's transition may touch once they are uncertain.
"""
import datetime as dt
import errno
import fcntl
import hashlib
import json
import os
import pwd
import re
import secrets
import stat
import subprocess
import time
import unicodedata
import uuid
from pathlib import Path

SCHEMA_VERSION = 1
SCOPE_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]*\Z")
DAY_RE = re.compile(r"\A\d{4}-\d{2}-\d{2}\Z")
TOKEN_RE = re.compile(r"\A[0-9a-f]{32,}\Z")
_MAX_PID = (1 << 31) - 1
PHASES = ("claimed", "opening", "preparing", "arms", "pen", "recording", "backstops", "retiring", "recovering")
SCRATCH_STATES = ("reserved", "created", "removed")
WRITER_STATES = ("intent", "running", "done", "failed", "uncertain")
WORKER_STATES = ("intent", "running", "done", "failed", "stopped", "uncertain")
PEN_STATES = ("intent", "starting", "running", "done", "failed", "stopped", "uncertain")
ACTIVE_STATES = frozenset(("intent", "starting", "running", "uncertain"))
MAX_RECORD_BYTES = 1 << 20
MAX_JSON_DEPTH = 32
_MAX_JSON_CONTAINERS = MAX_RECORD_BYTES // 2
_MAX_SYMLINKS = 40
_O_CLOEXEC = getattr(os, "O_CLOEXEC", 0)
_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_O_NONBLOCK = getattr(os, "O_NONBLOCK", 0)
_O_DIRECTORY = getattr(os, "O_DIRECTORY", 0)


class OwnerError(Exception):
    """Base error for scope ownership operations."""


class ScopeBusy(OwnerError):
    """Another live owner holds the lock or an unsettled owner record stands on disk."""

    def __init__(self, message, record=None):
        super().__init__(message)
        self.record = record


class StaleToken(OwnerError):
    """A transition named a stale or mismatched token, or a closed/replaced owner record."""


class CorruptRecord(OwnerError):
    """The owner record is torn, unreadable, a symlink/non-regular file, or fails validation."""


class PersistError(OwnerError):
    """Atomic write, fsync, rename, unlink, or directory sync failed."""

    def __init__(self, message, *, replaced=False):
        super().__init__(message)
        self.replaced = replaced


def _utc_now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_int(v):
    return type(v) is int


def _is_nonneg_int(v):
    return type(v) is int and v >= 0


def _is_pos_int(v):
    return type(v) is int and 0 < v <= _MAX_PID


def _under(path, base):
    b = base.rstrip(os.sep) or os.sep
    return path == b or path.startswith(b if b == os.sep else b + os.sep)


def canonical_scope(scope):
    if not isinstance(scope, str) or not SCOPE_RE.fullmatch(scope):
        raise OwnerError("invalid scope name %r" % (scope,))
    return scope


def scope_key(scope):
    """Filesystem-safe, case-collision-free key for a canonical scope."""
    s = canonical_scope(scope)
    return "%s-%s" % (s.lower(), hashlib.sha256(s.encode("utf-8")).hexdigest()[:12])


def _validate_path_str(text, label, *, require_abs=False):
    if not isinstance(text, str) or not text or "\x00" in text:
        raise OwnerError("invalid %s %r" % (label, text))
    try:
        text.encode("utf-8")
        os.fsencode(text)
    except UnicodeEncodeError as e:
        raise OwnerError("invalid %s %r" % (label, text)) from e
    if require_abs and not os.path.isabs(text):
        raise OwnerError("%s %r must resolve to an absolute path" % (label, text))
    return text


def _resolve_home_str():
    if "HOME" in os.environ:
        _validate_path_str(os.environ["HOME"], "HOME", require_abs=True)
    try:
        home = str(Path.home())
    except (RuntimeError, ValueError) as e:
        raise OwnerError("cannot resolve home directory for owner state (%s)" % e) from e
    return _validate_path_str(home, "home directory", require_abs=True)


def _expand_state_path(raw, label):
    if not isinstance(raw, (str, os.PathLike)):
        raise OwnerError("%s must be a path" % label)
    try:
        text = os.fspath(raw)
    except TypeError as e:
        raise OwnerError("%s must be a path" % label) from e
    _validate_path_str(text, label)
    if text.startswith("~"):
        if text == "~" or text.startswith("~" + os.sep):
            home = _resolve_home_str()
            tail = text[2:].lstrip(os.sep)
            expanded = home if not tail else os.path.join(home, tail)
        else:
            try:
                expanded = str(Path(text).expanduser())
            except (RuntimeError, ValueError) as e:
                raise OwnerError("cannot expand %s %r (%s)" % (label, text, e)) from e
            if not expanded or expanded.startswith("~"):
                raise OwnerError("cannot expand %s %r" % (label, text))
            _validate_path_str(expanded, label, require_abs=True)
    else:
        expanded = text
    if not os.path.isabs(expanded):
        try:
            expanded = os.path.join(os.getcwd(), expanded)
        except OSError as e:
            raise OwnerError("cannot resolve relative %s %r (%s)" % (label, text, e.strerror or e)) from e
    _validate_path_str(expanded, label, require_abs=True)
    return Path(expanded)


def state_dir(state=None):
    """Host-local persistent Aurora owner state folder, independent of date, model, login and logs."""
    if state is not None:
        return _expand_state_path(state, "state path")
    env = os.environ.get("AURORA_OWNER_STATE")
    if env:
        return _expand_state_path(env, "AURORA_OWNER_STATE")
    base = os.environ.get("REGATTA_STATE")
    if base:
        root = _expand_state_path(base, "REGATTA_STATE")
    else:
        root = Path(_resolve_home_str()) / ".local" / "state" / "regatta"
    return root / "aurora" / "scope-owners"


def paths(scope, state=None):
    root = state_dir(state)
    key = scope_key(scope)
    return root, root / (key + ".lock"), root / (key + ".json")


def _lives(pid):
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, OverflowError):
        return False
    except OSError:
        pass
    return True


def read_birth(pid):
    """Process birth identity for PID, or None when unreadable. Never treats blank ps output as gone."""
    if not _is_pos_int(pid):
        raise OwnerError("invalid pid %r" % (pid,))
    try:
        raw = Path("/proc/%d/stat" % pid).read_bytes()
        idx = raw.rfind(b")")
        if idx != -1:
            fields = raw[idx + 2:].split()
            if len(fields) > 19 and fields[19].isdigit():
                return "proc:" + fields[19].decode("ascii")
    except OSError:
        pass
    env = dict(os.environ, LC_ALL="C", TZ="UTC")
    for attempt in range(3):
        try:
            res = subprocess.run(
                ["ps", "-o", "lstart=", "-p", str(pid)],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=5, env=env,
            )
            out = res.stdout.strip() if res.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            out = ""
        if out and "\n" not in out:
            return out
        if not _lives(pid):
            return None
        if attempt < 2:
            time.sleep(0.1)
    return None


def read_boot():
    """This boot of the host, or None where it cannot be read. No process outlives the boot it was started in."""
    try:
        return "boot:" + Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
    except (OSError, ValueError):
        pass
    try:
        res = subprocess.run(["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"], stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, errors="replace", timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    out = res.stdout.strip() if res.returncode == 0 else ""
    return "boot:" + out if out else None


BOOT_UNREAD = object()


def rebooted(doc, entry=None, *, boot=BOOT_UNREAD):
    """Whether the host was started anew since DOC's owner claimed, or since ENTRY was registered where that one, a later
    recovery's own, names its boot: every process it names has then ended."""
    then, now = (entry or {}).get("boot") or doc.get("boot"), read_boot() if boot is BOOT_UNREAD else boot
    return bool(then and now and then != now)


def _ensure_state_dir(root):
    try:
        try:
            st = os.lstat(str(root))
        except FileNotFoundError:
            os.makedirs(str(root), mode=0o700, exist_ok=True)
            st = os.lstat(str(root))
        if not stat.S_ISDIR(st.st_mode):
            raise OwnerError("owner state path %s is not a real directory" % root)
        if st.st_uid != os.getuid():
            raise OwnerError("owner state dir %s is not owned by this user" % root)
        os.chmod(str(root), 0o700)
    except OwnerError:
        raise
    except OSError as e:
        raise PersistError("cannot prepare owner state dir %s (%s)" % (root, e.strerror or e)) from e


def _fsync_fd(fd):
    os.fsync(fd)


def _sync_dir(root):
    dfd = os.open(str(root), os.O_RDONLY | _O_DIRECTORY | _O_CLOEXEC)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)


def _exceeds_json_depth(obj, max_depth=MAX_JSON_DEPTH):
    stack = [(obj, 0)]
    visits = 0
    while stack:
        cur, depth = stack.pop()
        if depth > max_depth:
            return True
        visits += 1
        if visits > _MAX_JSON_CONTAINERS:
            return True
        if isinstance(cur, dict):
            nxt = depth + 1
            for v in cur.values():
                if isinstance(v, (dict, list, tuple)):
                    stack.append((v, nxt))
        elif isinstance(cur, (list, tuple)):
            nxt = depth + 1
            for v in cur:
                if isinstance(v, (dict, list, tuple)):
                    stack.append((v, nxt))
    return False


def _clone_json(obj):
    if not isinstance(obj, (dict, list)):
        return obj
    root = {} if isinstance(obj, dict) else []
    stack = [(obj, root)]
    while stack:
        src, dst = stack.pop()
        if isinstance(src, dict):
            for k, v in src.items():
                if isinstance(v, dict):
                    child = {}
                    dst[k] = child
                    stack.append((v, child))
                elif isinstance(v, list):
                    child = []
                    dst[k] = child
                    stack.append((v, child))
                else:
                    dst[k] = v
        else:
            for v in src:
                if isinstance(v, dict):
                    child = {}
                    dst.append(child)
                    stack.append((v, child))
                elif isinstance(v, list):
                    child = []
                    dst.append(child)
                    stack.append((v, child))
                else:
                    dst.append(v)
    return root


def _encode_record(record_path, doc):
    if _exceeds_json_depth(doc):
        raise OwnerError("owner record %s exceeds maximum nesting depth %d" % (record_path, MAX_JSON_DEPTH))
    try:
        payload = (json.dumps(doc, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")
    except (TypeError, ValueError, RecursionError) as e:
        raise OwnerError("owner record %s is not valid JSON (%s)" % (record_path, e)) from e
    if len(payload) > MAX_RECORD_BYTES:
        raise OwnerError("owner record %s exceeds %d bytes" % (record_path, MAX_RECORD_BYTES))
    return payload


def _write_record_bytes(root, record_path, payload):
    tmp = str(root / (".owner-%s-%s.tmp" % (record_path.stem, secrets.token_hex(8))))
    fd, replaced = None, False
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _O_NOFOLLOW | _O_CLOEXEC, 0o600)
        os.set_inheritable(fd, False)
        os.fchmod(fd, 0o600)
        view, sent = memoryview(payload), 0
        while sent < len(payload):
            n = os.write(fd, view[sent:])
            if n <= 0:
                raise OSError(errno.EIO, "short write")
            sent += n
        _fsync_fd(fd)
        os.close(fd)
        fd = None
        os.replace(tmp, str(record_path))
        replaced = True
        _sync_dir(root)
    except OSError as e:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        if not replaced:
            try:
                os.unlink(tmp)
            except OSError:
                pass
        raise PersistError("failed to persist owner record %s (%s)" % (record_path, e.strerror or e), replaced=replaced) from e


def _write_record(root, record_path, doc):
    payload = _encode_record(record_path, doc)
    _write_record_bytes(root, record_path, payload)


def _valid_proc(obj):
    return (isinstance(obj, dict) and "birth" in obj and _is_pos_int(obj.get("pid"))
            and (obj["birth"] is None or (isinstance(obj["birth"], str) and bool(obj["birth"]))))


def _valid_day(day):
    if not isinstance(day, str) or not DAY_RE.fullmatch(day):
        return False
    try:
        dt.date.fromisoformat(day)
    except ValueError:
        return False
    return True


def _opt_pos_int(v):
    return v is None or _is_pos_int(v)


def _opt_int(v):
    return v is None or _is_int(v)


def _opt_nonempty_str(v):
    return v is None or (isinstance(v, str) and bool(v))


def _valid_abs_path(v):
    if not isinstance(v, str) or not v or "\x00" in v or not os.path.isabs(v):
        return False
    try:
        v.encode("utf-8")
        os.fsencode(v)
    except UnicodeEncodeError:
        return False
    return True


def _valid_norm_path(v, *, allow_root=False):
    if not _valid_abs_path(v) or v.startswith("//"):
        return False
    if not allow_root and v == os.sep:
        return False
    return os.path.normpath(v) == v and not (v != os.sep and v.endswith(os.sep))


def _reject_json_constant(token):
    raise ValueError("non-standard JSON constant %r" % (token,))


def _valid_births(births, groups):
    """Birth times by group number, as a string: optional, and only of groups the worker's record names."""
    return births is None or (isinstance(births, dict) and all(
        k in {str(g) for g in groups} and isinstance(v, str) and bool(v) for k, v in births.items()))


def _valid_debt(d, tok, anchor_path):
    return (isinstance(d, dict) and isinstance(d.get("id"), str) and bool(d["id"])
            and d.get("token") == tok and isinstance(d.get("kind"), str) and bool(d["kind"])
            and _valid_norm_path(d.get("path"))
            and not _under(d["path"], anchor_path) and not _under(anchor_path, d["path"])
            and _is_nonneg_int(d.get("uid"))
            and _opt_nonempty_str(d.get("user"))
            and _opt_int(d.get("dev")) and _opt_int(d.get("ino"))
            and (d.get("dev") is None) == (d.get("ino") is None)
            and (d.get("parent") is None or (_valid_norm_path(d.get("parent"), allow_root=True)
                                             and d["path"] != d["parent"] and _under(d["path"], d["parent"]))))


def _validate_record(doc, scope):
    def bad(why):
        raise CorruptRecord("invalid owner record for %s: %s" % (scope, why))
    if not isinstance(doc, dict):
        bad("not a JSON object")
    if _exceeds_json_depth(doc):
        bad("record exceeds maximum nesting depth %d" % MAX_JSON_DEPTH)
    if not _is_int(doc.get("version")) or doc["version"] != SCHEMA_VERSION:
        bad("unsupported version %r" % (doc.get("version"),))
    if doc.get("scope") != scope:
        bad("scope mismatch (%r)" % (doc.get("scope"),))
    tok = doc.get("token")
    if not isinstance(tok, str) or not TOKEN_RE.fullmatch(tok):
        bad("missing or malformed token")
    if not isinstance(doc.get("created_at"), str) or not doc["created_at"] or not isinstance(doc.get("updated_at"), str) or not doc["updated_at"]:
        bad("missing timestamps")
    if not _valid_day(doc.get("day")):
        bad("invalid day %r" % (doc.get("day"),))
    if doc.get("phase") not in PHASES:
        bad("invalid phase %r" % (doc.get("phase"),))
    if not _opt_nonempty_str(doc.get("boot")):
        bad("invalid boot identity")
    if not _valid_proc(doc.get("shell")) or not _valid_proc(doc.get("supervisor")):
        bad("invalid shell or supervisor process identity")
    anc, scr = doc.get("anchor"), doc.get("scratch")
    if not (isinstance(anc, dict) and _valid_norm_path(anc.get("path"))
            and _is_int(anc.get("dev")) and _is_int(anc.get("ino"))):
        bad("invalid anchor identity")
    if not (isinstance(scr, dict) and _valid_norm_path(scr.get("root"))
            and not _under(scr["root"], anc["path"]) and not _under(anc["path"], scr["root"])
            and _valid_norm_path(scr.get("parent"), allow_root=True)
            and os.path.dirname(scr["root"]) == scr["parent"]
            and os.path.basename(scr["root"]) not in ("", ".", "..")
            and _is_int(scr.get("parent_dev")) and _is_int(scr.get("parent_ino"))
            and _is_nonneg_int(scr.get("uid")) and scr.get("token") == tok and scr.get("state") in SCRATCH_STATES
            and "dev" in scr and "ino" in scr
            and _opt_int(scr["dev"]) and _opt_int(scr["ino"])
            and (scr["dev"] is None) == (scr["ino"] is None)):
        bad("invalid scratch identity")
    if scr["state"] == "created" and not (_is_int(scr.get("dev")) and _is_int(scr.get("ino"))):
        bad("created scratch missing dev/ino")
    writers, workers, pen, debts = doc.get("writers"), doc.get("workers"), doc.get("pen"), doc.get("debts")
    if not isinstance(writers, dict) or not all(
            isinstance(k, str) and bool(k) and isinstance(v, dict) and v.get("state") in WRITER_STATES
            and all(f in v for f in ("pid", "pgid", "birth"))
            and _opt_pos_int(v["pid"]) and _opt_pos_int(v["pgid"])
            and _opt_nonempty_str(v["birth"])
            and (v["birth"] is None or v["pid"] is not None)
            and (v["state"] != "running" or _is_pos_int(v["pid"])) and _opt_nonempty_str(v.get("boot"))
            for k, v in writers.items()):
        bad("invalid writers map")
    if not isinstance(workers, dict) or not all(
            isinstance(k, str) and bool(k) and isinstance(v, dict) and v.get("state") in WORKER_STATES
            and all(f in v for f in ("pid", "pgid", "birth"))
            and _opt_pos_int(v["pid"]) and _opt_pos_int(v["pgid"])
            and _opt_nonempty_str(v["birth"])
            and (v["birth"] is None or v["pid"] is not None)
            and (v["state"] != "running" or _is_pos_int(v["pid"]))
            and isinstance(v.get("detached_groups"), list) and all(_is_pos_int(g) for g in v["detached_groups"])
            and _valid_births(v.get("detached_births"), v["detached_groups"])
            and _opt_nonempty_str(v.get("user")) and _opt_nonempty_str(v.get("runs"))
            and (v.get("box") is None or (_valid_norm_path(v["box"])
                                          and not _under(v["box"], anc["path"])
                                          and not _under(anc["path"], v["box"])))
            and _opt_int(v.get("box_dev")) and _opt_int(v.get("box_ino"))
            and (v.get("box_dev") is None) == (v.get("box_ino") is None)
            and (v.get("box") is not None or (v.get("box_dev") is None and v.get("box_ino") is None))
            for k, v in workers.items()):
        bad("invalid workers map")
    if pen is not None and not (isinstance(pen, dict) and pen.get("state") in PEN_STATES
                                and isinstance(pen.get("attempt_name"), str) and bool(pen["attempt_name"])
                                and all(f in pen for f in ("starter_pid", "starter_pgid", "starter_birth",
                                                           "session_id", "pid", "pgid", "birth"))
                                and all(_opt_pos_int(pen[k]) for k in ("starter_pid", "starter_pgid", "pid", "pgid"))
                                and _opt_nonempty_str(pen["starter_birth"])
                                and _opt_nonempty_str(pen["birth"])
                                and _opt_nonempty_str(pen["session_id"])
                                and (pen["starter_birth"] is None or pen["starter_pid"] is not None)
                                and (pen["birth"] is None or pen["pid"] is not None)
                                and (pen["state"] != "starting" or _is_pos_int(pen["starter_pid"]))
                                and (pen["state"] != "running" or _is_pos_int(pen["pid"])
                                     or (isinstance(pen["session_id"], str) and bool(pen["session_id"])))):
        bad("invalid pen entry")
    if not isinstance(debts, list) or not all(_valid_debt(d, tok, anc["path"]) for d in debts):
        bad("invalid debts list")
    return doc


def _read_record_file(record_path, scope):
    try:
        fd = os.open(str(record_path), os.O_RDONLY | _O_NOFOLLOW | _O_NONBLOCK | _O_CLOEXEC)
    except FileNotFoundError:
        return None
    except OSError as e:
        raise CorruptRecord("cannot open owner record %s (%s)" % (record_path, e.strerror or e)) from e
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid():
            raise CorruptRecord("owner record %s is not a user-owned regular file" % record_path)
        chunks, total = [], 0
        while True:
            buf = os.read(fd, 65536)
            if not buf:
                break
            total += len(buf)
            if total > MAX_RECORD_BYTES:
                raise CorruptRecord("owner record %s exceeds %d bytes" % (record_path, MAX_RECORD_BYTES))
            chunks.append(buf)
    except CorruptRecord:
        raise
    except OSError as e:
        raise CorruptRecord("cannot read owner record %s (%s)" % (record_path, e.strerror or e)) from e
    finally:
        os.close(fd)
    raw = b"".join(chunks)
    if not raw:
        raise CorruptRecord("owner record %s is empty (torn write)" % record_path)
    try:
        doc = json.loads(raw.decode("utf-8"), parse_constant=_reject_json_constant)
    except (UnicodeDecodeError, ValueError, RecursionError) as e:
        raise CorruptRecord("owner record %s is corrupt (%s)" % (record_path, type(e).__name__)) from e
    return _validate_record(doc, scope)


def read_record(scope, state=None):
    """Read-only peek of SCOPE's owner record without taking flock or creating any file or directory."""
    s = canonical_scope(scope)
    root, _, record_path = paths(s, state=state)
    try:
        st = os.lstat(str(root))
    except FileNotFoundError:
        return None
    except OSError as e:
        raise CorruptRecord("cannot stat owner state dir %s (%s)" % (root, e.strerror or e)) from e
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
        raise CorruptRecord("owner state dir %s is not a user-owned directory" % root)
    return _read_record_file(record_path, s)


class ScopeLock:
    """Held nonblocking flock on a scope's stable lock inode. Never unlinks the lock file."""

    def __init__(self, scope, root, lock_path, record_path, fd, inode_id):
        self.scope, self.state_dir = scope, root
        self.lock_path, self.record_path = lock_path, record_path
        self.fd, self.inode_id = fd, inode_id

    def release(self):
        if self.fd is None:
            return
        fd, self.fd = self.fd, None
        for op in (lambda: fcntl.flock(fd, fcntl.LOCK_UN), lambda: os.close(fd)):
            try:
                op()
            except OSError:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.release()


def open_lock(scope, state=None):
    """Acquire nonblocking flock on SCOPE's stable lock file (FD_CLOEXEC, never unlinked)."""
    s = canonical_scope(scope)
    root, lock_path, record_path = paths(s, state=state)
    _ensure_state_dir(root)
    try:
        fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT | _O_NOFOLLOW | _O_CLOEXEC, 0o600)
    except OSError as e:
        raise PersistError("cannot open lock file %s (%s)" % (lock_path, e.strerror or e)) from e
    done = False
    try:
        try:
            os.set_inheritable(fd, False)
            fst = os.fstat(fd)
        except OSError as e:
            raise PersistError("cannot inspect lock file %s (%s)" % (lock_path, e.strerror or e)) from e
        if not stat.S_ISREG(fst.st_mode) or fst.st_uid != os.getuid():
            raise OwnerError("lock file %s is not a user-owned regular file" % lock_path)
        try:
            os.fchmod(fd, 0o600)
        except OSError as e:
            raise PersistError("cannot set mode on lock file %s (%s)" % (lock_path, e.strerror or e)) from e
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            if e.errno in (errno.EAGAIN, errno.EACCES, errno.EWOULDBLOCK):
                raise ScopeBusy("scope %s is already locked by another owner" % s) from e
            raise PersistError("flock failed on %s (%s)" % (lock_path, e.strerror or e)) from e
        try:
            lst = os.lstat(str(lock_path))
        except FileNotFoundError as e:
            raise OwnerError("lock file %s disappeared while locking" % lock_path) from e
        except OSError as e:
            raise PersistError("cannot verify lock file %s (%s)" % (lock_path, e.strerror or e)) from e
        if (lst.st_dev, lst.st_ino) != (fst.st_dev, fst.st_ino):
            raise OwnerError("lock file %s inode changed while locking" % lock_path)
        lock = ScopeLock(s, root, lock_path, record_path, fd, (fst.st_dev, fst.st_ino))
        done = True
        return lock
    finally:
        if not done:
            for op in (lambda: fcntl.flock(fd, fcntl.LOCK_UN), lambda: os.close(fd)):
                try:
                    op()
                except OSError:
                    pass


def _default_scratch_parent():
    return os.environ.get("COUNCIL_TMP") or ("/private/tmp" if os.path.isdir("/private/tmp") else "/tmp")


def _walk_kernel_path(path):
    """Walk an absolute path in kernel resolution order (symlinks before '..'), bounded against loops.

    Returns (targets, steps):
      - targets: deduplicated resolved destination path(s) for bidirectional overlap checks.
      - steps: deduplicated traversed symlink paths and directories exited via '..' (in their
        realpath parent) for one-way enclosure checks (_under(step, candidate)).
    """
    if not _valid_abs_path(path):
        return [], []
    cur = os.sep
    steps = []
    seen_steps = set()
    seen_counts = {}
    stack = [part for part in reversed(path.split(os.sep)) if part not in ("", ".")]
    expansions = 0
    looped = False
    while stack:
        part = stack.pop()
        if part == "..":
            if cur != os.sep and cur not in seen_steps:
                seen_steps.add(cur)
                steps.append(cur)
            cur = os.path.dirname(cur)
            continue
        nxt = os.path.join(cur, part)
        try:
            target = os.readlink(nxt)
        except OSError as e:
            if e.errno not in (errno.EINVAL, errno.ENOENT):
                raise OwnerError("cannot inspect ownership path %s (%s)" % (nxt, e.strerror or e)) from e
            cur = nxt
            continue
        seen_counts[nxt] = seen_counts.get(nxt, 0) + 1
        if nxt not in seen_steps:
            seen_steps.add(nxt)
            steps.append(nxt)
        expansions += 1
        if expansions > _MAX_SYMLINKS:
            cur = nxt
            looped = True
            break
        if target.startswith(os.sep):
            cur = os.sep
        for tpart in reversed(target.split(os.sep)):
            if tpart not in ("", "."):
                stack.append(tpart)
    targets = [cur]
    if looped:
        for s, count in seen_counts.items():
            if count > 1 and s not in targets:
                targets.append(s)
    else:
        try:
            real = os.path.realpath(path)
        except (OSError, ValueError, RuntimeError):
            real = None
        if real and real not in targets:
            targets.append(real)
    return targets, steps


def _path_inode(path):
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return None
    except OSError as e:
        raise OwnerError("cannot inspect ownership path %s (%s)" % (path, e.strerror or e)) from e
    return st.st_dev, st.st_ino


def _split_missing(path):
    """The deepest existing ancestor's identity, then the names below it that do not exist yet, folded.

    Whether a volume will take two spellings for one name cannot be asked before either exists, so names equal
    but for case or Unicode form count as one here, on every filesystem.
    """
    missing = []
    while True:
        found, parent = _path_inode(path), os.path.dirname(path)
        if found is not None or parent == path:
            return found, missing[::-1]
        name = unicodedata.normalize("NFD", os.path.basename(path)).casefold()
        missing.append(unicodedata.normalize("NFD", name))
        path = parent


def _path_contains(path, base):
    """Compare spelling and ancestor identities: realpath keeps case aliases on some filesystems.

    Missing leaves still have existing ancestors, so a missing base is compared by its deepest one and the names
    still to come. A name that exists beside the missing one is a different entry, and stays distinct. Walked
    targets resolve links already; lstat keeps a traversed link's own identity for the one-way enclosure checks on
    steps.
    """
    if _under(path, base):
        return True
    wanted = _path_inode(base)
    if wanted is None:
        (base_dir, base_names), (path_dir, path_names) = _split_missing(base), _split_missing(path)
        return path_dir == base_dir and path_names[:len(base_names)] == base_names
    while True:
        if _path_inode(path) == wanted:
            return True
        parent = os.path.dirname(path)
        if parent == path:
            return False
        path = parent


def _path_overlaps(candidates, targets, steps):
    for p in candidates:
        if any(_path_contains(p, t) or _path_contains(t, p) for t in targets):
            return True
        if any(_path_contains(s, p) for s in steps):
            return True
    return False


def _home_roots():
    targets, steps = [], []
    candidates = [os.environ.get("HOME")]
    try:
        candidates.append(pwd.getpwuid(os.getuid()).pw_dir)
    except KeyError:
        pass
    except OSError as e:
        raise OwnerError("cannot read login home (%s)" % (e.strerror or e)) from e
    for h in candidates:
        if not _valid_abs_path(h):
            continue
        t_list, s_list = _walk_kernel_path(h)
        for t in t_list:
            if t not in targets:
                targets.append(t)
        for s in s_list:
            if s not in steps:
                steps.append(s)
    return targets, steps


def _check_path_disjoint(path, anchor_path, label, state_root=None):
    home_targets, home_steps = _home_roots()
    anchor_targets, anchor_steps = _walk_kernel_path(anchor_path)
    state_targets, state_steps = ([], [])
    if state_root is not None:
        state_targets, state_steps = _walk_kernel_path(os.fspath(state_root))
    paths_to_check = [path]
    if _valid_abs_path(path):
        c_targets, _ = _walk_kernel_path(path)
        for ct in c_targets:
            if ct not in paths_to_check:
                paths_to_check.append(ct)
    if _path_overlaps(paths_to_check, home_targets, home_steps):
        raise OwnerError("%s %s overlaps a home folder" % (label, path))
    if _path_overlaps(paths_to_check, anchor_targets, anchor_steps):
        raise OwnerError("%s %s overlaps the anchor %s" % (label, path, anchor_path))
    if _path_overlaps(paths_to_check, state_targets, state_steps):
        raise OwnerError("%s %s overlaps owner state dir %s" % (label, path, state_root))


def _normalize_box(box):
    if box is None:
        return None
    if not isinstance(box, (str, os.PathLike)):
        raise OwnerError("worker box must be a path")
    raw = os.fspath(box)
    if not _valid_norm_path(raw):
        raise OwnerError("worker box %r must be a normalized non-root absolute path" % (raw,))
    return raw


def _memory_mount(path, table="/proc/self/mountinfo"):
    """Whether what is mounted at PATH is kept in memory alone, which a restart empties. Linux alone says so."""
    try:
        lines = os.fsdecode(Path(table).read_bytes()).split("\n")
    except OSError:
        return False
    kind = None
    for line in lines:   # the last one mounted there is the one seen
        fields, _, rest = line.partition(" - ")
        fields = fields.split(" ")
        if len(fields) > 4 and re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), fields[4]) == path:
            kind = rest.split(" ")[0]
    return kind in ("tmpfs", "ramfs")


def _verify_scratch_parent(scr, action, renumbered=False):
    """RENUMBERED: the host was started anew since, which may give a volume another device number, never a folder another
    inode. A volume's own root proves nothing by its inode, which every volume of its kind shares."""
    parent = scr["parent"]
    if os.path.realpath(parent) != parent:
        raise OwnerError("cannot %s: scratch parent %s traverses a symlink" % (action, parent))
    try:
        pst = os.lstat(parent)
    except OSError as e:
        raise OwnerError("cannot %s: scratch parent %s cannot be inspected (%s)" % (action, parent, e.strerror or e)) from e
    if (not stat.S_ISDIR(pst.st_mode) or pst.st_ino != scr["parent_ino"]
            or (pst.st_dev != scr["parent_dev"] and not renumbered)):
        raise OwnerError("cannot %s: scratch parent %s changed identity" % (action, parent))
    if pst.st_dev != scr["parent_dev"] and os.path.ismount(parent) and not _memory_mount(parent):
        raise OwnerError("cannot %s: scratch parent %s may be another volume since the restart" % (action, parent))
    return pst


def _require_no_uncertain(doc, action):
    for kind, items in (("writer", doc["writers"].items()), ("worker", doc["workers"].items())):
        for k, v in items:
            if v.get("state") == "uncertain":
                raise OwnerError("cannot %s while %s %s is uncertain" % (action, kind, k))
    pen = doc.get("pen")
    if pen is not None and pen.get("state") == "uncertain":
        raise OwnerError("cannot %s while pen is uncertain" % action)


def _validate_birth_arg(birth, label="birth"):
    if birth is not None and (not isinstance(birth, str) or not birth):
        raise OwnerError("%s must be a nonempty string or None" % label)


def _reserve_scratch(tok, anchor_real, scratch_root=None, scratch_parent=None, state_root=None):
    if scratch_root is not None:
        if not isinstance(scratch_root, (str, os.PathLike)):
            raise OwnerError("scratch_root must be a path")
        raw_root = os.fspath(scratch_root)
        if not _valid_abs_path(raw_root):
            raise OwnerError("scratch_root must be an absolute path")
        stripped = raw_root.rstrip(os.sep)
        if not stripped:
            raise OwnerError("scratch_root cannot be filesystem root")
        raw_parent, leaf = os.path.split(stripped)
        if leaf in ("", ".", ".."):
            raise OwnerError("scratch_root has an invalid leaf name %r" % (leaf,))
    else:
        if scratch_parent is not None and not isinstance(scratch_parent, (str, os.PathLike)):
            raise OwnerError("scratch_parent must be a path")
        raw_parent = os.fspath(scratch_parent) if scratch_parent is not None else _default_scratch_parent()
        if not _valid_abs_path(raw_parent):
            raise OwnerError("scratch_parent must be an absolute path")
        leaf = "aurora-council-%s" % uuid.uuid4().hex
    if not os.path.isdir(raw_parent):
        raise OwnerError("scratch parent %s does not exist or is not a directory" % raw_parent)
    real_parent = os.path.realpath(raw_parent)
    try:
        pst = os.lstat(real_parent)
    except OSError as e:
        raise OwnerError("scratch parent %s cannot be inspected (%s)" % (real_parent, e.strerror or e)) from e
    if not stat.S_ISDIR(pst.st_mode):
        raise OwnerError("scratch parent %s is not a real directory" % real_parent)
    planned = os.path.join(real_parent, leaf)
    try:
        os.lstat(planned)
    except FileNotFoundError:
        pass
    except OSError as e:
        raise OwnerError("cannot inspect reserved scratch path %s (%s)" % (planned, e.strerror or e)) from e
    else:
        raise OwnerError("reserved scratch path %s already exists" % planned)
    _check_path_disjoint(planned, anchor_real, "reserved scratch path", state_root=state_root)
    return {"root": planned, "parent": real_parent, "parent_dev": pst.st_dev, "parent_ino": pst.st_ino,
            "uid": os.getuid(), "token": tok, "state": "reserved", "dev": None, "ino": None}


def _anchor_identity(anchor):
    if not isinstance(anchor, (str, os.PathLike)):
        raise OwnerError("anchor path is required")
    raw = os.fspath(anchor)
    if not _valid_abs_path(raw):
        raise OwnerError("anchor %r must be an absolute path" % (raw,))
    real = os.path.realpath(raw)
    try:
        st = os.stat(real)
    except OSError as e:
        raise OwnerError("anchor %s cannot be read (%s)" % (raw, e.strerror or e)) from e
    if not stat.S_ISDIR(st.st_mode):
        raise OwnerError("anchor %s is not a directory" % raw)
    return {"path": real, "dev": st.st_dev, "ino": st.st_ino}


class OwnerClaim:
    """Exclusive owner handle for one scope attempt. Every mutation is serialized under flock and bound to token."""

    def __init__(self, lock, record, birth_fn=read_birth):
        self._lock, self._record = lock, _clone_json(record)
        self._birth_fn, self._closed, self._retire_unlinked, self._sync_pending = birth_fn, False, False, False

    @property
    def scope(self):
        return self._lock.scope

    @property
    def token(self):
        return self._record["token"]

    @property
    def scratch_root(self):
        return self._record["scratch"]["root"]

    @property
    def lock_path(self):
        return self._lock.lock_path

    @property
    def record_path(self):
        return self._lock.record_path

    @property
    def lock_fd(self):
        return self._lock.fd

    @property
    def record(self):
        return _clone_json(self._record)

    def _verify_live(self, tok):
        if self._closed or self._lock.fd is None:
            raise StaleToken("owner claim for %s is closed or retired" % self.scope)
        if not isinstance(tok, str) or tok != self._record["token"]:
            raise StaleToken("stale or mismatched token for scope %s" % self.scope)
        disk = _read_record_file(self._lock.record_path, self.scope)
        if disk is None or disk["token"] != tok:
            raise StaleToken("on-disk owner record for %s does not match active token" % self.scope)
        return disk

    def _mutate(self, tok, fn):
        disk = self._verify_live(tok)
        updated = _clone_json(disk)
        fn(updated)
        updated["updated_at"] = _utc_now()
        payload = _encode_record(self._lock.record_path, updated)
        try:
            normalized = json.loads(payload.decode("utf-8"), parse_constant=_reject_json_constant)
        except (ValueError, RecursionError) as e:
            raise OwnerError("owner record %s is not valid JSON (%s)" % (self._lock.record_path, e)) from e
        _validate_record(normalized, self.scope)
        ret = _clone_json(normalized)
        try:
            _write_record_bytes(self._lock.state_dir, self._lock.record_path, payload)
        except PersistError as e:
            if e.replaced:
                self._record = normalized
                self._sync_pending = True
            raise
        self._record = normalized
        self._sync_pending = False
        return ret

    def sync(self, tok):
        """Retry directory sync for an already-replaced record so durability can be confirmed."""
        disk = self._verify_live(tok)
        try:
            _sync_dir(self._lock.state_dir)
        except OSError as e:
            raise PersistError("failed to sync owner record %s (%s)" % (self._lock.record_path, e.strerror or e),
                               replaced=True) from e
        self._record = disk
        self._sync_pending = False
        return _clone_json(disk)

    def _resolve_birth(self, pid, birth, prev_pid, prev_birth, label):
        if birth is not None:
            if prev_birth is not None and prev_birth != birth:
                raise OwnerError("%s birth does not match recorded birth" % label)
            return birth
        if prev_pid == pid and prev_birth is not None:
            return prev_birth
        return self._birth_fn(pid)

    def set_phase(self, tok, phase):
        if phase not in PHASES:
            raise OwnerError("unknown phase %r" % (phase,))
        return self._mutate(tok, lambda doc: doc.__setitem__("phase", phase))

    def register_scratch(self, tok, path=None):
        """Confirm creation of the previously reserved scratch root and record its dev/ino."""
        def apply(doc):
            scr = doc["scratch"]
            if scr["state"] != "reserved":
                raise OwnerError("scratch is %s, not reserved" % scr["state"])
            _verify_scratch_parent(scr, "register scratch")
            if path is None:
                target = scr["root"]
            else:
                if not isinstance(path, (str, os.PathLike)):
                    raise OwnerError("scratch path must be a path")
                raw_full = os.fspath(path)
                if not _valid_abs_path(raw_full):
                    raise OwnerError("scratch path %r must be an absolute path" % (raw_full,))
                raw_p = raw_full.rstrip(os.sep)
                if not raw_p:
                    raise OwnerError("scratch path cannot be filesystem root")
                try:
                    raw_st = os.lstat(raw_p)
                except OSError as e:
                    raise OwnerError("scratch path %s cannot be inspected (%s)" % (raw_p, e.strerror or e)) from e
                if stat.S_ISLNK(raw_st.st_mode):
                    raise OwnerError("scratch path %r must not be a symlink" % (path,))
                p_dir, p_leaf = os.path.split(raw_p)
                target = os.path.join(os.path.realpath(p_dir), p_leaf)
            if target != scr["root"]:
                raise OwnerError("scratch path %s does not match reserved %s" % (target, scr["root"]))
            try:
                st = os.lstat(target)
            except OSError as e:
                raise OwnerError("scratch path %s cannot be inspected (%s)" % (target, e.strerror or e)) from e
            if not stat.S_ISDIR(st.st_mode) or st.st_uid != scr["uid"] or stat.S_IMODE(st.st_mode) != 0o700:
                raise OwnerError("scratch path %s must be a 0700 user-owned non-link directory" % target)
            scr.update(state="created", dev=st.st_dev, ino=st.st_ino)
        return self._mutate(tok, apply)

    def mark_scratch_removed(self, tok, *, boot=BOOT_UNREAD):
        """Mark the reserved/created scratch root removed after verifying it no longer exists."""
        def apply(doc):
            scr = doc["scratch"]
            _verify_scratch_parent(scr, "mark scratch removed", rebooted(doc, boot=boot))
            target = scr["root"]
            try:
                os.lstat(target)
            except FileNotFoundError:
                pass
            except OSError as e:
                raise OwnerError("cannot verify scratch removal for %s (%s)" % (target, e.strerror or e)) from e
            else:
                raise OwnerError("scratch path %s still exists" % target)
            scr["state"] = "removed"
        return self._mutate(tok, apply)

    def record_writer_intent(self, tok, name, detail=None):
        if not isinstance(name, str) or not name:
            raise OwnerError("writer name must be nonempty")
        entry = {"state": "intent", "pid": None, "birth": None, "pgid": None, "detail": detail}
        def apply(doc):
            _require_no_uncertain(doc, "record writer intent")
            cur = doc["writers"].get(name)
            if cur is not None and cur.get("state") in ACTIVE_STATES:
                raise OwnerError("writer %r is already %s" % (name, cur.get("state")))
            doc["writers"][name] = entry
        return self._mutate(tok, apply)

    def register_writer(self, tok, name, pid, pgid=None, birth=None, boot=None):
        """BOOT: read_boot()'s, for a writer that may have been started in a later boot than the claim was made in."""
        if not _is_pos_int(pid):
            raise OwnerError("invalid pid %r" % (pid,))
        if pgid is not None and not _is_pos_int(pgid):
            raise OwnerError("invalid pgid %r" % (pgid,))
        _validate_birth_arg(birth)
        def apply(doc):
            w = doc["writers"].get(name)
            if w is None:
                raise OwnerError("writer %r has no recorded intent" % (name,))
            if w["state"] not in ("intent", "running"):
                raise OwnerError("writer %r is %s and cannot be registered without new intent" % (name, w["state"]))
            if w["pid"] is not None and w["pid"] != pid:
                raise OwnerError("writer %r already registered with pid %d" % (name, w["pid"]))
            b = self._resolve_birth(pid, birth, w["pid"], w["birth"], "writer %r" % (name,))
            w.update(state="running", pid=pid, birth=b, **({"boot": boot} if boot else {}))
            if pgid is not None:
                if w["pgid"] is not None and w["pgid"] != pgid:
                    raise OwnerError("writer %r already registered with pgid %d" % (name, w["pgid"]))
                w["pgid"] = pgid
        return self._mutate(tok, apply)

    def finish_writer(self, tok, name, state="done", detail=None):
        if state not in ("done", "failed", "uncertain"):
            raise OwnerError("invalid writer terminal state %r" % (state,))
        def apply(doc):
            w = doc["writers"].get(name)
            if w is None:
                raise OwnerError("writer %r is not registered" % (name,))
            if w["state"] not in ("intent", "running"):
                raise OwnerError("writer %r is already %s" % (name, w["state"]))
            w["state"] = state
            if detail is not None:
                w["detail"] = detail
        return self._mutate(tok, apply)

    def record_worker_intent(self, tok, slot, harness=None, model=None, user=None, box=None, runs=None):
        """RUNS: the HARNESS_RUNS_DIR the worker starts with, where one is set: a recovery reads harness's record there."""
        key = str(slot)
        if not key:
            raise OwnerError("worker slot must be nonempty")
        if user is not None and (not isinstance(user, str) or not user):
            raise OwnerError("worker user must be a nonempty string or None")
        box_path = _normalize_box(box)
        entry = {"slot": key, "state": "intent", "harness": harness, "model": model, "pid": None, "birth": None,
                 "pgid": None, "detached_groups": [], "detached_births": {}, "user": user, "box": box_path, "box_dev": None, "box_ino": None,
                 "outcome": None, "runs": runs}
        def apply(doc):
            _require_no_uncertain(doc, "record worker intent")
            if box_path is not None:
                _check_path_disjoint(box_path, doc["anchor"]["path"], "worker box", state_root=self._lock.state_dir)
            cur = doc["workers"].get(key)
            if cur is not None and cur.get("state") in ACTIVE_STATES:
                raise OwnerError("worker slot %r is already %s" % (key, cur.get("state")))
            doc["workers"][key] = entry
        return self._mutate(tok, apply)

    def _validate_worker_box(self, w, box_path, anchor_path):
        prev_box, prev_dev, prev_ino = w.get("box"), w.get("box_dev"), w.get("box_ino")
        if box_path is not None:
            w["box"] = box_path
        bpath = w.get("box")
        if bpath is None:
            return
        _check_path_disjoint(bpath, anchor_path, "worker box", state_root=self._lock.state_dir)
        same_confirmed = prev_dev is not None and (box_path is None or box_path == prev_box)
        try:
            st = os.lstat(bpath)
        except FileNotFoundError:
            if same_confirmed:
                raise OwnerError("worker box %s disappeared after registration" % bpath)
            if os.path.realpath(bpath) != bpath:
                raise OwnerError("worker box %s traverses a symlink" % bpath)
            w["box_dev"], w["box_ino"] = None, None
            return
        except OSError as e:
            raise OwnerError("worker box %s cannot be inspected (%s)" % (bpath, e.strerror or e)) from e
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid():
            raise OwnerError("worker box %s is not a user-owned real directory" % bpath)
        if os.path.realpath(bpath) != bpath:
            raise OwnerError("worker box %s traverses a symlink" % bpath)
        if same_confirmed and (st.st_dev, st.st_ino) != (prev_dev, prev_ino):
            raise OwnerError("worker box %s changed identity" % bpath)
        w["box_dev"], w["box_ino"] = st.st_dev, st.st_ino

    @staticmethod
    def _validate_detached_groups(detached_groups):
        if isinstance(detached_groups, (str, bytes, bytearray)):
            raise OwnerError("detached_groups must be an iterable of positive ints")
        try:
            raw = list(detached_groups)
        except TypeError as e:
            raise OwnerError("detached_groups must be an iterable of positive ints") from e
        for g in raw:
            if not _is_pos_int(g):
                raise OwnerError("detached_groups must hold positive ints")
        return sorted(set(raw))

    @staticmethod
    def _join_groups(w, groups, births):
        """GROUPS and the BIRTHS known of them ({number: birth or None}) added to W's. A birth on the record stands."""
        w["detached_groups"] = sorted(set(w.get("detached_groups") or ()) | set(groups))
        known = {str(g): b for g, b in (births or {}).items() if b and g in w["detached_groups"]}
        w["detached_births"] = dict(known, **(w.get("detached_births") or {}))

    def register_worker(self, tok, slot, pid, pgid=None, birth=None, detached_groups=(), user=None, box=None,
                        detached_births=None):
        key = str(slot)
        if not _is_pos_int(pid):
            raise OwnerError("invalid pid %r" % (pid,))
        if pgid is not None and not _is_pos_int(pgid):
            raise OwnerError("invalid pgid %r" % (pgid,))
        if user is not None and (not isinstance(user, str) or not user):
            raise OwnerError("worker user must be a nonempty string or None")
        _validate_birth_arg(birth)
        dgroups = self._validate_detached_groups(detached_groups)
        box_path = _normalize_box(box)
        def apply(doc):
            w = doc["workers"].get(key)
            if w is None:
                raise OwnerError("worker slot %r has no recorded intent" % (key,))
            if w["state"] not in ("intent", "running"):
                raise OwnerError("worker slot %r is %s and cannot be registered without new intent" % (key, w["state"]))
            if w["pid"] is not None and w["pid"] != pid:
                raise OwnerError("worker slot %r already registered with pid %d" % (key, w["pid"]))
            b = self._resolve_birth(pid, birth, w["pid"], w["birth"], "worker slot %r" % (key,))
            w.update(state="running", pid=pid, birth=b)
            self._join_groups(w, dgroups, detached_births)
            if pgid is not None:
                if w["pgid"] is not None and w["pgid"] != pgid:
                    raise OwnerError("worker slot %r already registered with pgid %d" % (key, w["pgid"]))
                w["pgid"] = pgid
            if user is not None:
                if w.get("user") is not None and w["user"] != user:
                    raise OwnerError("worker slot %r already registered with user %r" % (key, w["user"]))
                w["user"] = user
            self._validate_worker_box(w, box_path, doc["anchor"]["path"])
        return self._mutate(tok, apply)

    def finish_worker(self, tok, slot, state="done", outcome=None, detached_groups=None, detached_births=None):
        key = str(slot)
        if state not in ("done", "failed", "stopped", "uncertain"):
            raise OwnerError("invalid worker terminal state %r" % (state,))
        dgroups = None if detached_groups is None else self._validate_detached_groups(detached_groups)
        def apply(doc):
            w = doc["workers"].get(key)
            if w is None:
                raise OwnerError("worker slot %r is not registered" % (key,))
            if w["state"] not in ("intent", "running"):
                raise OwnerError("worker slot %r is already %s" % (key, w["state"]))
            w["state"] = state
            if outcome is not None:
                w["outcome"] = outcome
            if dgroups is not None:
                self._join_groups(w, dgroups, detached_births)
        return self._mutate(tok, apply)

    def record_pen_intent(self, tok, attempt_name, harness=None, model=None):
        if not isinstance(attempt_name, str) or not attempt_name:
            raise OwnerError("attempt_name must be nonempty")
        entry = {"state": "intent", "attempt_name": attempt_name, "harness": harness, "model": model,
                 "starter_pid": None, "starter_birth": None, "starter_pgid": None,
                 "session_id": None, "pid": None, "birth": None, "pgid": None, "outcome": None}
        def apply(doc):
            _require_no_uncertain(doc, "record pen intent")
            cur = doc.get("pen")
            if cur is not None and cur.get("state") in ACTIVE_STATES:
                raise OwnerError("pen is already %s" % cur.get("state"))
            doc["pen"] = entry
        return self._mutate(tok, apply)

    def register_pen(self, tok, starter_pid=None, starter_birth=None, starter_pgid=None,
                     session_id=None, pid=None, birth=None, pgid=None, state="running"):
        if state not in ("starting", "running"):
            raise OwnerError("invalid pen active state %r" % (state,))
        if starter_pid is not None and not _is_pos_int(starter_pid):
            raise OwnerError("invalid starter_pid %r" % (starter_pid,))
        if pid is not None and not _is_pos_int(pid):
            raise OwnerError("invalid pid %r" % (pid,))
        if starter_pgid is not None and not _is_pos_int(starter_pgid):
            raise OwnerError("invalid starter_pgid %r" % (starter_pgid,))
        if pgid is not None and not _is_pos_int(pgid):
            raise OwnerError("invalid pgid %r" % (pgid,))
        if session_id is not None and (not isinstance(session_id, str) or not session_id):
            raise OwnerError("session_id must be a nonempty string or None")
        _validate_birth_arg(starter_birth, "starter_birth")
        _validate_birth_arg(birth, "birth")
        if starter_birth is not None and starter_pid is None:
            raise OwnerError("starter_birth requires starter_pid")
        if birth is not None and pid is None:
            raise OwnerError("birth requires pid")
        def apply(doc):
            p = doc.get("pen")
            if p is None:
                raise OwnerError("pen has no recorded intent")
            if p["state"] not in ("intent", "starting", "running"):
                raise OwnerError("pen is %s and cannot be registered without new intent" % p["state"])
            if p["state"] == "running" and state == "starting":
                raise OwnerError("pen is already running and cannot regress to starting")
            if starter_pid is not None:
                if p["starter_pid"] is not None and p["starter_pid"] != starter_pid:
                    raise OwnerError("pen already registered with starter_pid %d" % p["starter_pid"])
                sb = self._resolve_birth(starter_pid, starter_birth, p["starter_pid"], p["starter_birth"], "pen starter")
                p["starter_pid"], p["starter_birth"] = starter_pid, sb
            if starter_pgid is not None:
                if p["starter_pgid"] is not None and p["starter_pgid"] != starter_pgid:
                    raise OwnerError("pen already registered with starter_pgid %d" % p["starter_pgid"])
                p["starter_pgid"] = starter_pgid
            if session_id is not None:
                if p["session_id"] is not None and p["session_id"] != session_id:
                    raise OwnerError("pen already registered with session_id %r" % (p["session_id"],))
                p["session_id"] = session_id
            if pid is not None:
                if p["pid"] is not None and p["pid"] != pid:
                    raise OwnerError("pen already registered with pid %d" % p["pid"])
                pb = self._resolve_birth(pid, birth, p["pid"], p["birth"], "pen")
                p["pid"], p["birth"] = pid, pb
            if pgid is not None:
                if p["pgid"] is not None and p["pgid"] != pgid:
                    raise OwnerError("pen already registered with pgid %d" % p["pgid"])
                p["pgid"] = pgid
            if state == "starting" and not _is_pos_int(p.get("starter_pid")):
                raise OwnerError("pen starting state requires starter_pid")
            if state == "running" and not (_is_pos_int(p.get("pid")) or (isinstance(p.get("session_id"), str) and bool(p["session_id"]))):
                raise OwnerError("pen running state requires session_id or pid")
            p["state"] = state
        return self._mutate(tok, apply)

    def finish_pen(self, tok, state="done", outcome=None):
        if state not in ("done", "failed", "stopped", "uncertain"):
            raise OwnerError("invalid pen terminal state %r" % (state,))
        def apply(doc):
            p = doc.get("pen")
            if p is None:
                raise OwnerError("pen is not registered")
            if p["state"] not in ("intent", "starting", "running"):
                raise OwnerError("pen is already %s" % p["state"])
            p["state"] = state
            if outcome is not None:
                p["outcome"] = outcome
        return self._mutate(tok, apply)

    def reconcile(self, tok, kind, key, state, why, *, detached_groups=None, detached_births=None):
        """What recovery found of a handle its dead owner left active: KIND `writers`, `workers` or `pen` (KEY then None),
        ended ("failed", "stopped") or still "uncertain". WHY is kept apart, so what the owner wrote of it stays."""
        allowed = {"writers": ("failed", "uncertain"), "workers": ("stopped", "uncertain"), "pen": ("stopped", "uncertain")}
        if state not in allowed.get(kind, ()):
            raise OwnerError("invalid reconciled state %r for %s" % (state, kind))
        groups = None if detached_groups is None else self._validate_detached_groups(detached_groups)
        if groups is not None and kind != "workers":
            raise OwnerError("only a worker has detached groups")
        def apply(doc):
            if doc["phase"] != "recovering":
                raise OwnerError("only a recovery reconciles %s, not phase %s" % (kind, doc["phase"]))
            entry = doc["pen"] if kind == "pen" else doc[kind].get(key)
            if entry is None or entry["state"] not in ACTIVE_STATES:
                raise OwnerError("%s %r has nothing to reconcile" % (kind, key))
            if groups is not None:
                self._join_groups(entry, groups, detached_births)
            entry.update(state=state, recovery=why)
        return self._mutate(tok, apply)

    def record_debt(self, tok, debt_id, kind, path, reason=None, dev=None, ino=None, parent=None, uid=None, user=None):
        if not isinstance(debt_id, str) or not debt_id:
            raise OwnerError("debt_id must be nonempty")
        if not isinstance(kind, str) or not kind:
            raise OwnerError("debt kind must be nonempty")
        if not isinstance(path, (str, os.PathLike)):
            raise OwnerError("debt path must be a path")
        raw_path = os.fspath(path)
        if not _valid_norm_path(raw_path):
            raise OwnerError("debt path %r must be a normalized non-root absolute path" % (raw_path,))
        debt_uid = os.getuid() if uid is None else uid
        if not _is_nonneg_int(debt_uid):
            raise OwnerError("debt uid must be a non-negative int")
        if user is not None and (not isinstance(user, str) or not user):
            raise OwnerError("debt user must be a nonempty string or None")
        if not (_opt_int(dev) and _opt_int(ino) and (dev is None) == (ino is None)):
            raise OwnerError("debt dev and ino must both be ints or both None")
        raw_parent = None
        if parent is not None:
            if not isinstance(parent, (str, os.PathLike)):
                raise OwnerError("debt parent must be a path")
            raw_parent = os.fspath(parent)
            if not _valid_norm_path(raw_parent, allow_root=True):
                raise OwnerError("debt parent %r must be a normalized absolute path" % (raw_parent,))
            if raw_path == raw_parent or not _under(raw_path, raw_parent):
                raise OwnerError("debt path %s must sit strictly under parent %s" % (raw_path, raw_parent))
        entry = {"id": debt_id, "kind": kind, "path": raw_path, "token": tok, "reason": reason,
                 "dev": dev, "ino": ino, "parent": raw_parent,
                 "uid": debt_uid, "user": user}
        def apply(doc):
            _check_path_disjoint(raw_path, doc["anchor"]["path"], "debt path", state_root=self._lock.state_dir)
            try:
                st = os.lstat(raw_path)
            except FileNotFoundError:
                pass
            except OSError as e:
                raise OwnerError("debt path %s cannot be inspected (%s)" % (raw_path, e.strerror or e)) from e
            else:
                if stat.S_ISLNK(st.st_mode):
                    raise OwnerError("debt path %s must not be a symlink" % raw_path)
            if os.path.realpath(raw_path) != raw_path:
                raise OwnerError("debt path %s traverses a symlink" % raw_path)
            doc["debts"] = [d for d in doc["debts"] if d.get("id") != debt_id] + [entry]
        return self._mutate(tok, apply)

    def clear_debt(self, tok, debt_id):
        def apply(doc):
            before = len(doc["debts"])
            doc["debts"] = [d for d in doc["debts"] if d.get("id") != debt_id]
            if len(doc["debts"]) == before:
                raise OwnerError("no cleanup debt %r" % (debt_id,))
        return self._mutate(tok, apply)

    def retire(self, tok, *, boot=BOOT_UNREAD):
        """Delete the owner record last and release the flock, leaving the lock inode intact."""
        if self._retire_unlinked:
            if self._closed or self._lock.fd is None or not isinstance(tok, str) or tok != self._record["token"]:
                raise StaleToken("stale or mismatched token for scope %s" % self.scope)
            try:
                _sync_dir(self._lock.state_dir)
            except OSError as e:
                raise PersistError("failed to sync retirement of %s (%s)" % (self._lock.record_path, e.strerror or e)) from e
            self._closed = True
            self._lock.release()
            return
        disk = self._verify_live(tok)
        if disk["debts"]:
            raise OwnerError("cannot retire %s: %d cleanup debt(s) remain" % (self.scope, len(disk["debts"])))
        if disk["scratch"]["state"] == "created":
            raise OwnerError("cannot retire %s: created scratch %s is not marked removed" % (self.scope, disk["scratch"]["root"]))
        _verify_scratch_parent(disk["scratch"], "retire %s" % self.scope, rebooted(disk, boot=boot))
        sroot = disk["scratch"]["root"]
        try:
            os.lstat(sroot)
        except FileNotFoundError:
            pass
        except OSError as e:
            raise OwnerError("cannot retire %s: cannot verify scratch %s is absent (%s)" % (self.scope, sroot, e.strerror or e)) from e
        else:
            raise OwnerError("cannot retire %s: scratch path %s still exists on disk" % (self.scope, sroot))
        for kind, items in (("writer", disk["writers"].items()), ("worker", disk["workers"].items())):
            for k, v in items:
                if v.get("state") in ACTIVE_STATES:
                    raise OwnerError("cannot retire %s: %s %s is still %s" % (self.scope, kind, k, v.get("state")))
        pen = disk.get("pen")
        if pen is not None and pen.get("state") in ACTIVE_STATES:
            raise OwnerError("cannot retire %s: pen is still %s" % (self.scope, pen.get("state")))
        try:
            os.unlink(str(self._lock.record_path))
            self._retire_unlinked = True
            _sync_dir(self._lock.state_dir)
        except OSError as e:
            raise PersistError("failed to retire owner record %s (%s)" % (self._lock.record_path, e.strerror or e)) from e
        self._closed = True
        self._lock.release()

    def close(self):
        """Release the flock without deleting the owner record (leaving debts durable for recovery)."""
        self._closed = True
        self._lock.release()


def adopt(scope, *, state=None, birth_fn=read_birth):
    """The claim a dead owner of SCOPE left on disk, under the same lock and token, or None where no record stands: then
    nothing was made here. It judges nothing: the caller proves that owner ended before it changes a thing."""
    s = canonical_scope(scope)
    if read_record(s, state=state) is None:
        return None
    lock, record = open_lock(s, state=state), None
    try:
        record = _read_record_file(lock.record_path, s)   # again: that owner may have retired meanwhile
    finally:
        if record is None:
            lock.release()
    return None if record is None else OwnerClaim(lock, record, birth_fn=birth_fn)


def claim(scope, anchor, day, *, state=None, shell_pid=None, shell_birth=None, supervisor_pid=None,
          supervisor_birth=None, scratch_root=None, scratch_parent=None, birth_fn=read_birth):
    """Acquire exclusive ownership of SCOPE, reserve its future scratch path, and publish the owner record
    durably before creating scratch or running open."""
    s = canonical_scope(scope)
    if not _valid_day(day):
        raise OwnerError("invalid day %r (expected YYYY-MM-DD)" % (day,))
    anc = _anchor_identity(anchor)
    s_pid = os.getpid() if shell_pid is None else shell_pid
    sup_pid = os.getpid() if supervisor_pid is None else supervisor_pid
    if not _is_pos_int(s_pid) or not _is_pos_int(sup_pid):
        raise OwnerError("shell_pid and supervisor_pid must be positive ints")
    lock = open_lock(s, state=state)
    done = False
    try:
        existing = _read_record_file(lock.record_path, s)
        if existing is not None:
            raise ScopeBusy("scope %s has an unsettled owner record (phase %s)" % (s, existing["phase"]), record=existing)
        tok = secrets.token_hex(16)
        scr = _reserve_scratch(tok, anc["path"], scratch_root=scratch_root, scratch_parent=scratch_parent,
                               state_root=lock.state_dir)
        s_birth = shell_birth if shell_birth is not None else birth_fn(s_pid)
        sup_birth = supervisor_birth if supervisor_birth is not None else birth_fn(sup_pid)
        if s_birth is not None and (not isinstance(s_birth, str) or not s_birth):
            raise OwnerError("shell_birth must be a nonempty string or None")
        if sup_birth is not None and (not isinstance(sup_birth, str) or not sup_birth):
            raise OwnerError("supervisor_birth must be a nonempty string or None")
        now = _utc_now()
        doc = {"version": SCHEMA_VERSION, "scope": s, "token": tok, "created_at": now, "updated_at": now,
               "day": day, "phase": "claimed", "boot": read_boot(), "shell": {"pid": s_pid, "birth": s_birth},
               "supervisor": {"pid": sup_pid, "birth": sup_birth}, "anchor": anc, "scratch": scr,
               "writers": {}, "workers": {}, "pen": None, "debts": []}
        _validate_record(doc, s)
        try:
            _write_record(lock.state_dir, lock.record_path, doc)
        except PersistError:
            try:
                cur = _read_record_file(lock.record_path, s)
                if cur is not None and cur.get("token") == tok:
                    os.unlink(str(lock.record_path))
            except (OSError, OwnerError):
                pass
            raise
        handle = OwnerClaim(lock, doc, birth_fn=birth_fn)
        done = True
        return handle
    finally:
        if not done:
            lock.release()
