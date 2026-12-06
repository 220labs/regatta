"""Core library for gmail-rig: PKCE loopback sign-in, token life and custody on comms' book."""
from __future__ import annotations

import base64
import fcntl
import getpass
import hashlib
import hmac
import http.client
import json
import math
import os
import platform
import re
import secrets
import shlex
import stat
import subprocess
import sys
import termios
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import ModuleType
from typing import Any, Iterator, Mapping

import find_core

API = 1
RIG_ID = "gmail"
RIG_NAME = "gmail-rig"
GMAIL_SCOPES = "https://www.googleapis.com/auth/gmail.readonly https://www.googleapis.com/auth/gmail.compose"
DEFAULT_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
DEFAULT_TOKEN_URL = "https://oauth2.googleapis.com/token"
DEFAULT_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
DEFAULT_API_BASE = "https://gmail.googleapis.com"
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_OAUTH_HOSTS = frozenset({"accounts.google.com", "oauth2.googleapis.com"})
_API_HOSTS = frozenset({"gmail.googleapis.com"})


class Refused(Exception):
    """Expected refusal with exit code (`2` operation refused, `1` check failure)."""

    def __init__(self, message: str, *, code: int = 2) -> None:
        super().__init__(message)
        self.code = code


def load_comms() -> tuple[ModuleType | None, ModuleType | None, str | None]:
    """Load `regatta` core and `comms` library, enforcing `commslib.API == 1` (R22)."""
    hooks_dir: str | None = None
    for c in find_core.candidates():
        if (c / "common.py").is_file():
            hooks_dir = str(c)
            break
    if not hooks_dir:
        return None, None, "regatta core unavailable (common.py missing)"
    if hooks_dir not in sys.path:
        sys.path.insert(0, hooks_dir)  # cq: path-load loads the regatta core hooks dir
    try:
        import common  # type: ignore[import-not-found]
    except (ImportError, OSError, SyntaxError, ValueError) as e:
        return None, None, f"regatta core failed to load ({e})"
    try:
        comms_root = common.module_path("comms")
    except (FileNotFoundError, OSError, AttributeError, ValueError) as e:
        return None, common, f"comms module unavailable ({e})"
    if not comms_root:
        return None, common, "comms module missing"
    lib_path = Path(comms_root) / "lib" / "commslib.py"
    if not lib_path.is_file():
        return None, common, f"comms library missing at {lib_path}"
    try:
        commslib = common.load_source("commslib", str(lib_path))
    except (OSError, ImportError, SyntaxError, ValueError, AttributeError) as e:
        return None, common, f"comms module failed to load ({e})"
    api_ver = getattr(commslib, "API", None)
    if isinstance(api_ver, bool) or api_ver != 1:
        return None, common, f"comms API {api_ver!r} does not match expected API 1"
    return commslib, common, None


def _validate_base(raw: str, https_hosts: frozenset[str], label: str) -> tuple[str, bool]:
    """Allow only Google's HTTPS hosts or local loopback (`http` or `https`)."""
    url = raw.strip().rstrip("/")
    safe_raw = scrub_text(raw)
    try:
        parsed = urllib.parse.urlsplit(url)
        host = (parsed.hostname or "").lower()
        _ = parsed.port
    except ValueError:
        raise Refused(f"{label} {safe_raw!r} is not a valid base URL")
    if parsed.username or parsed.password:
        raise Refused(f"{label} must not embed URL userinfo")
    if not url or not parsed.netloc or parsed.query or parsed.fragment:
        raise Refused(f"{label} {safe_raw!r} is not a valid base URL")
    if host in _LOOPBACK_HOSTS and parsed.scheme in ("http", "https"):
        return url, True
    if host in https_hosts and parsed.scheme == "https":
        return url, False
    raise Refused(f"{label} {safe_raw!r} is outside loopback and Google endpoints")


def resolve_endpoints(env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Resolve OAuth and API URLs, validating any seam override before reading credentials."""
    e = os.environ if env is None else env
    raw_oauth = (e.get("GMAIL_RIG_OAUTH") or "").strip()
    raw_api = (e.get("GMAIL_RIG_API") or "").strip()
    if raw_oauth:
        base, oauth_local = _validate_base(raw_oauth, _OAUTH_HOSTS, "GMAIL_RIG_OAUTH")
        auth_url = f"{base}/o/oauth2/v2/auth"
        token_url = f"{base}/token"
        revoke_url = f"{base}/revoke"
    else:
        auth_url, token_url, revoke_url, oauth_local = DEFAULT_AUTH_URL, DEFAULT_TOKEN_URL, DEFAULT_REVOKE_URL, False
    if raw_api:
        api_base, api_local = _validate_base(raw_api, _API_HOSTS, "GMAIL_RIG_API")
    else:
        api_base, api_local = DEFAULT_API_BASE, False
    return {
        "auth_url": auth_url,
        "token_url": token_url,
        "revoke_url": revoke_url,
        "profile_url": f"{api_base}/gmail/v1/users/me/profile",
        "oauth_local": oauth_local,
        "api_local": api_local,
    }


def _host_name(common: ModuleType | None = None) -> str:
    if common is not None and hasattr(common, "host_name"):
        return str(common.host_name()).strip().lower() or "unknown"
    return platform.node().split(".", maxsplit=1)[0].strip().lower() or "unknown"


def _run_git(repo: Path, *args: str) -> subprocess.CompletedProcess[bytes] | None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    parent = os.path.dirname(os.path.realpath(repo))
    if parent:
        env["GIT_CEILING_DIRECTORIES"] = parent
    cmd = ["git", "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false", "-c", "core.excludesFile=", "-c", "core.ignorecase=false", "-C", str(repo), *args]
    try:
        return subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, timeout=10, env=env)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


_EXCLUDE_PROBES = (
    ".regatta/comms-state/comms/salt",
    ".regatta/comms-state/gmail-rig/probe/client.json",
)


def _fold_git_path(path: str) -> str:
    return path.casefold() if sys.platform == "darwin" else path


def _git_cached_entries(repo: Path) -> set[str] | None:
    res = _run_git(repo, "ls-files", "--cached", "-z")
    if res is None or res.returncode != 0:
        return None
    return {x.decode("utf-8", "replace") for x in res.stdout.split(b"\0") if x}


def _has_tracked_path(entries: set[str], rel: str, *, prefix: bool = False) -> bool:
    want = _fold_git_path(rel.rstrip("/"))
    want_pfx = want + "/"
    for raw in entries:
        cur = _fold_git_path(raw.rstrip("/"))
        if cur == want or want.startswith(cur + "/") or (prefix and cur.startswith(want_pfx)):
            return True
    return False


def _check_ignore_all(repo: Path, probes: tuple[str, ...]) -> subprocess.CompletedProcess[bytes] | None:
    last: subprocess.CompletedProcess[bytes] | None = None
    for probe in probes:
        last = _run_git(repo, "check-ignore", "-q", "--", probe)
        if last is None or last.returncode != 0:
            return last
    return last


def _parse_pos_float(raw: object, label: str) -> float:
    if isinstance(raw, bool):
        raise Refused(f"{label} must be a positive finite number")
    try:
        val = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise Refused(f"{label} must be a positive finite number")
    if not math.isfinite(val) or val <= 0:
        raise Refused(f"{label} must be a positive finite number")
    return val


def _timeout_seconds(env: Mapping[str, str] | None = None) -> float:
    e = os.environ if env is None else env
    raw = e.get("GMAIL_RIG_TIMEOUT")
    if raw is None or not str(raw).strip():
        return 20.0
    return _parse_pos_float(str(raw).strip(), "GMAIL_RIG_TIMEOUT")


def _wait_seconds(wait_s: float | None, env: Mapping[str, str] | None = None) -> float:
    if wait_s is not None:
        return _parse_pos_float(wait_s, "--wait")
    e = os.environ if env is None else env
    raw = e.get("GMAIL_RIG_LOGIN_WAIT")
    if raw is None or not str(raw).strip():
        return 300.0
    return _parse_pos_float(str(raw).strip(), "GMAIL_RIG_LOGIN_WAIT")


def _parse_expires_at(raw: object) -> float:
    if raw is None:
        return 0.0
    if isinstance(raw, bool):
        raise Refused("token expires_at is invalid; sign in again")
    try:
        val = float(raw)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise Refused("token expires_at is invalid; sign in again")
    if not math.isfinite(val):
        raise Refused("token expires_at is invalid; sign in again")
    return val


def _expires_in_seconds(raw: object) -> int:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool) and math.isfinite(raw) and raw > 0:
        return int(raw)
    return 3600


def _validate_token_claims(tok: Mapping[str, Any], expected_tag: str, expected_host: str) -> None:
    if not hmac.compare_digest(str(tok.get("mailbox_hash") or ""), expected_tag):
        raise Refused("token does not match the account's address; sign in again")
    tok_host = str(tok.get("host") or "").strip().lower()
    if not tok_host:
        raise Refused("token is missing host binding; sign in again")
    if tok_host != expected_host:
        raise Refused("token was created on another host; sign in again")
    if tok.get("error") == "invalid_grant":
        raise Refused("refresh refused (invalid_grant); sign in again")
    _validate_scopes(tok.get("scope"))


def _validate_scopes(scope: object) -> None:
    if not isinstance(scope, str) or not set(GMAIL_SCOPES.split()).issubset(scope.split()):
        raise Refused("required Gmail scopes were not granted; sign in again")


def _ensure_dir_0700(target: Path, stop_at: Path | None = None) -> None:
    """Ensure `target` (and parents back to `stop_at`) exist as real `0700` directories."""
    chain: list[Path] = []
    cur = target
    stop_res = str(stop_at) if stop_at is not None else ""
    while True:
        chain.append(cur)
        if not stop_res or str(cur) == stop_res or cur.parent == cur:
            break
        cur = cur.parent
    for d in reversed(chain):
        try:
            st = os.lstat(d)
        except FileNotFoundError:
            d.mkdir(mode=0o700, parents=True, exist_ok=True)
            os.chmod(d, 0o700)
            continue
        except OSError as e:
            raise Refused(f"directory {d} unreadable: {e.strerror or e}")
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            raise Refused(f"{d} must be a real directory, not a link or file")
        if (stat.S_IMODE(st.st_mode) & 0o077) != 0:
            raise Refused(f"directory {d} mode {stat.S_IMODE(st.st_mode):04o} is looser than 0700")


def _ensure_anchor_exclude(anchor: Path, rels: tuple[str, ...] = ()) -> None:
    """Verify anchor git checkout and ensure `/.regatta/comms-state/` (and exact `rels`) are git-ignored."""
    top_r = _run_git(anchor, "rev-parse", "--show-toplevel")
    if top_r is None or top_r.returncode != 0:
        raise Refused(f"anchor {anchor} is not a git checkout; refusing to write confidential state")
    top = top_r.stdout.decode("utf-8", "replace").strip()
    if not top or os.path.realpath(top) != os.path.realpath(anchor):
        raise Refused(f"anchor {anchor} does not match its git root; refusing to write confidential state")
    _ensure_dir_0700(anchor / ".regatta", stop_at=anchor / ".regatta")
    entries = _git_cached_entries(anchor)
    if entries is None or _has_tracked_path(entries, ".regatta/comms-state", prefix=True):
        raise Refused("`.regatta/comms-state` is tracked in git; refusing confidential write")
    probes = tuple(dict.fromkeys((*_EXCLUDE_PROBES, *(r for r in rels if r))))
    ig = _check_ignore_all(anchor, probes)
    if ig is not None and ig.returncode == 0:
        return
    gp = _run_git(anchor, "rev-parse", "--git-path", "info/exclude")
    if gp is None or gp.returncode != 0:
        raise Refused(f"cannot resolve `.git/info/exclude` in {anchor}")
    excl_raw = gp.stdout.decode("utf-8", "replace").strip()
    excl = Path(excl_raw) if os.path.isabs(excl_raw) else anchor / excl_raw
    excl.parent.mkdir(parents=True, exist_ok=True)
    cur = excl.read_text(encoding="utf-8") if excl.is_file() else ""
    line = "/.regatta/comms-state/"
    if line not in cur.splitlines():
        prefix = "\n" if cur and not cur.endswith("\n") else ""
        excl.write_text(f"{cur}{prefix}{line}\n", encoding="utf-8")
    ig2 = _check_ignore_all(anchor, probes)
    if ig2 is None or ig2.returncode != 0:
        raise Refused(f"`.regatta/comms-state/` is still not git-ignored in {anchor}; check .gitignore/.ignore")


def _custody_faults_file(
    path: Path,
    *,
    stop_at: Path,
    anchor: Path | None = None,
    rel: str | None = None,
) -> list[str]:
    """Return custody violations for `path` (or `[]` when missing? Caller handles missing)."""
    faults: list[str] = []
    cur = path.parent
    while True:
        try:
            dst = os.lstat(cur)
        except OSError as e:
            faults.append(f"dir {cur} unreadable ({e.strerror or e})")
            break
        if stat.S_ISLNK(dst.st_mode) or not stat.S_ISDIR(dst.st_mode):
            faults.append(f"{cur} is not a real directory")
        elif (stat.S_IMODE(dst.st_mode) & 0o077) != 0:
            faults.append(f"{cur} mode {stat.S_IMODE(dst.st_mode):04o} is looser than 0700")
        if str(cur) == str(stop_at) or cur.parent == cur:
            break
        cur = cur.parent
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return faults
    except OSError as e:
        faults.append(f"unreadable ({e.strerror or e})")
        return faults
    if stat.S_ISLNK(st.st_mode):
        faults.append("is a symbolic link")
    elif not stat.S_ISREG(st.st_mode):
        faults.append("is not a regular file")
    elif st.st_nlink > 1:
        faults.append("has hard links (st_nlink > 1)")
    elif (stat.S_IMODE(st.st_mode) & 0o077) != 0:
        faults.append(f"mode {stat.S_IMODE(st.st_mode):04o} is looser than 0600")
    if anchor is not None and rel:
        top_r = _run_git(anchor, "rev-parse", "--show-toplevel")
        top = top_r.stdout.decode("utf-8", "replace").strip() if top_r and top_r.returncode == 0 else ""
        if not top or os.path.realpath(top) != os.path.realpath(anchor):
            faults.append("anchor is not a git checkout")
            return faults
        entries = _git_cached_entries(anchor)
        if entries is None:
            faults.append("git tracking check failed")
        elif _has_tracked_path(entries, rel):
            faults.append("tracked by git")
        ig = _run_git(anchor, "check-ignore", "-q", "--", rel)
        if ig is None or ig.returncode != 0:
            faults.append("not git-ignored")
    return faults


def comms_salt(commslib: ModuleType, env: Mapping[str, str] | None, create: bool) -> bytes:
    """comms' own `comms/salt` (hex text, the shared state's, for every account): read, or made by comms
    when `create`. gmail-rig never writes it: comms is its one writer (spec/custody.md)."""
    try:
        salt = commslib.ensure_salt(env=env) if create else commslib.read_salt(env=env)
    except commslib.Refused as e:
        raise Refused(str(e))
    if salt is None:
        raise Refused("comms/salt is missing")
    return salt


def account_key(commslib: ModuleType, acct: Mapping[str, Any], env: Mapping[str, str] | None) -> str:
    """comms' key for `acct` (`commslib.account_key`), so both modules name the same folder."""
    try:
        key = commslib.account_key(acct, env=env)
    except commslib.Refused as e:
        raise Refused(str(e))
    if not key:
        raise Refused("comms/salt is missing")
    return str(key)


def mailbox_tag(salt: bytes, acct: Mapping[str, Any], commslib: ModuleType, address: str | None = None) -> str:
    """Domain-separated HMAC binding `token.json` to this account's normalized email address."""
    prefix = acct.get("_file") or "shared"
    addr = commslib._addr_key(address if address is not None else acct["address"])
    msg = f"mailbox:{prefix}/{acct['id']}:{addr}".encode("utf-8")
    return hmac.new(salt, msg, hashlib.sha256).hexdigest()


def custody_paths(
    commslib: ModuleType,
    caller: Any,
    acct: Mapping[str, Any],
    *,
    env: Mapping[str, str] | None = None,
    create_salt: bool = False,
) -> dict[str, Any]:
    """Compute salt, key, client path, token path, lock path and anchor root for `acct`, through comms'
    `account_paths` (its key rule and salt; with `create_salt`, its shared-anchor refusal and git exclude)."""
    scope = acct.get("_file")
    salt = comms_salt(commslib, env, create_salt)
    try:
        cp = commslib.account_paths(acct, reg=caller.reg, env=env, create=create_salt)
    except commslib.Refused as e:
        raise Refused(str(e))
    key = cp.get("key")
    cfg_dir, st_dir = cp.get("rig_config_dir"), cp.get("rig_state_dir")
    if not key or cfg_dir is None or st_dir is None:
        raise Refused("comms/salt is missing")
    anchor = cp.get("anchor")
    if scope is None:
        stop_cfg, stop_st = cfg_dir.parent, st_dir.parent
        rel_client, rel_token, rel_lock = None, None, None
    else:
        if anchor is None:
            raise Refused(f"anchor checkout for scope {scope} is not configured")
        stop_cfg = stop_st = anchor / ".regatta"
        rel_client = f".regatta/comms-state/{RIG_NAME}/{key}/client.json"
        rel_token = f".regatta/comms-state/{RIG_NAME}/{key}/token.json"
        rel_lock = f".regatta/comms-state/{RIG_NAME}/{key}/token.lock"
    return {
        "scope": scope,
        "anchor": anchor,
        "salt_path": commslib.state_root(env=env) / "comms" / "salt",
        "salt": salt,
        "key": key,
        "stop_cfg": stop_cfg,
        "stop_st": stop_st,
        "client_path": cfg_dir / "client.json",
        "token_path": st_dir / "token.json",
        "lock_path": st_dir / "token.lock",
        "rel_client": rel_client,
        "rel_token": rel_token,
        "rel_lock": rel_lock,
    }


def _atomic_write_json(
    path: Path, data: Mapping[str, Any], *, stop_at: Path, anchor: Path | None, rel: str | None = None
) -> None:
    if anchor is not None:
        _ensure_anchor_exclude(anchor, rels=(rel,) if rel else ())
    _ensure_dir_0700(path.parent, stop_at=stop_at)
    if os.path.lexists(path):
        st = os.lstat(path)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode) or st.st_nlink > 1:
            raise Refused(f"refusing to replace non-regular or linked custody file {path.name}")
    tmp = path.parent / f".{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
    payload = (json.dumps(data, indent=2) + "\n").encode("utf-8")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        try:
            os.write(fd, payload)
            os.fsync(fd)
        finally:
            os.close(fd)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        if os.path.lexists(tmp):
            os.unlink(tmp)


def _read_custody_json(
    path: Path, label: str, *, stop_at: Path, anchor: Path | None = None, rel: str | None = None
) -> dict[str, Any]:
    if not os.path.lexists(path):
        raise Refused(f"{label} is missing")
    faults = _custody_faults_file(path, stop_at=stop_at, anchor=anchor, rel=rel)
    if faults:
        raise Refused(f"{label} custody failed: {'; '.join(faults)}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise Refused(f"{label} could not be parsed ({type(e).__name__})")
    if not isinstance(data, dict):
        raise Refused(f"{label} must be a JSON object")
    return data


@contextmanager
def _token_lock(lock_path: Path, *, stop_at: Path, anchor: Path | None, rel: str | None = None) -> Iterator[None]:
    if anchor is not None:
        _ensure_anchor_exclude(anchor, rels=(rel,) if rel else ())
    _ensure_dir_0700(lock_path.parent, stop_at=stop_at)
    if os.path.lexists(lock_path):
        faults = _custody_faults_file(lock_path, stop_at=stop_at)
        if faults:
            raise Refused(f"token.lock custody failed: {'; '.join(faults)}")
    fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def resolve_account(
    commslib: ModuleType, account_id: str, decide_verb: str, env: Mapping[str, str] | None = None
) -> tuple[Any, dict[str, Any], dict[str, Any]]:
    """Resolve account, verify caller/berth/terminal rules via `commslib.decide`."""
    e = os.environ if env is None else env
    caller = commslib.caller_scope(env=e)
    book = commslib.load_book(reg=caller.reg, torn_reg=(caller.kind == "torn"), env=e)
    if not account_id:
        dec0 = commslib.decide(book, caller, decide_verb, "")
        if str(dec0).startswith("refused:"):
            raise Refused(str(dec0))
        vis = commslib.visible_accounts(book, caller, rig=RIG_ID)
        if not vis:
            raise Refused("no visible gmail account in comms book")
        if len(vis) > 1:
            raise Refused(f"{len(vis)} visible gmail accounts; pass --account ID")
        account_id = vis[0]["id"]
    dec = commslib.decide(book, caller, decide_verb, account_id)
    verdict = str(dec)
    if verdict != "runs at the terminal":
        raise Refused(verdict)
    acct = dec.account
    if not acct or acct.get("rig") != RIG_ID:
        rig = acct.get("rig") if acct else "unknown"
        raise Refused(f"account {account_id} is registered for {rig}, not {RIG_ID}")
    return caller, book, acct


def _read_secret_terminal(prompt: str) -> str:
    """Read one non-echoed line from stdin terminal or getpass."""
    if sys.stdin.isatty():
        fd = sys.stdin.fileno()
        try:
            old = termios.tcgetattr(fd)
        except termios.error:
            old = None
        if old is not None:
            new = list(old)
            new[3] &= ~termios.ECHO
            try:
                termios.tcsetattr(fd, termios.TCSADRAIN, new)
                sys.stderr.write(prompt)
                sys.stderr.flush()
                line = sys.stdin.readline()
            finally:
                termios.tcsetattr(fd, termios.TCSADRAIN, old)
                sys.stderr.write("\n")
                sys.stderr.flush()
            return line.rstrip("\r\n")
    return getpass.getpass(prompt)


def _scrub(text: str, commslib: ModuleType, secrets_list: list[str] | None = None) -> str:
    out = commslib.scrub_pii(text)
    for sec in secrets_list or ():
        if sec:
            out = out.replace(sec, "<secret>")
    return out


_FALLBACK_ADDR_RE = re.compile(r"\S*@\S+")
_FALLBACK_PHONE_RE = re.compile(r"(?<!\w)\+?\d[\d\s().-]{6,}\d(?!\w)")


def scrub_text(text: str, commslib: ModuleType | None = None) -> str:
    """Scrub email/phone PII using `commslib.scrub_pii`, falling back without reloading comms."""
    if commslib is None:
        commslib = sys.modules.get("commslib")
    if commslib is not None and hasattr(commslib, "scrub_pii"):
        return str(commslib.scrub_pii(text))
    return _FALLBACK_PHONE_RE.sub("…", _FALLBACK_ADDR_RE.sub("…", text))


class _NoCredentialRedirect(urllib.request.HTTPRedirectHandler):
    """Keep bearer headers and OAuth credentials at their validated endpoint."""

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        return None


def _credential_opener(is_local: bool) -> urllib.request.OpenerDirector:
    handlers: list[Any] = [_NoCredentialRedirect()]
    if is_local:
        handlers.append(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener(*handlers)


def _http_post_form(
    url: str, form: Mapping[str, str], *, is_local: bool, commslib: ModuleType,
    timeout: float, secrets_list: list[str] | None = None,
) -> tuple[int, dict[str, Any]]:
    opener = _credential_opener(is_local)
    body_bytes = urllib.parse.urlencode(form).encode("utf-8")
    req = urllib.request.Request(
        url, data=body_bytes, method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"},
    )
    status = 200
    try:
        with opener.open(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            raw = resp.read()
    except urllib.error.HTTPError as e:
        status = e.code
        try:
            raw = e.read()
        except (OSError, http.client.HTTPException):
            raw = b""
    except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError) as e:
        raise Refused(f"OAuth request failed: {_scrub(str(getattr(e, 'reason', None) or e), commslib, secrets_list)}")
    try:
        doc = json.loads(raw.decode("utf-8")) if raw.strip() else {}
    except (UnicodeDecodeError, ValueError):
        return status, {}
    return status, doc if isinstance(doc, dict) else {}


def _http_get_json(
    url: str, access_token: str, *, is_local: bool, commslib: ModuleType, timeout: float
) -> tuple[int, dict[str, Any]]:
    opener = _credential_opener(is_local)
    req = urllib.request.Request(
        url, method="GET",
        headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
    )
    status = 200
    try:
        with opener.open(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            raw = resp.read()
    except urllib.error.HTTPError as e:
        status = e.code
        try:
            raw = e.read()
        except (OSError, http.client.HTTPException):
            raw = b""
    except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError) as e:
        raise Refused(f"Gmail API request failed: {_scrub(str(getattr(e, 'reason', None) or e), commslib, [access_token])}")
    try:
        doc = json.loads(raw.decode("utf-8")) if raw.strip() else {}
    except (UnicodeDecodeError, ValueError):
        return status, {}
    return status, doc if isinstance(doc, dict) else {}


def _best_effort_revoke(eps: Mapping[str, Any], token: str, commslib: ModuleType, timeout: float) -> None:
    if not token:
        return
    try:
        _http_post_form(eps["revoke_url"], {"token": token}, is_local=eps["oauth_local"],
                        commslib=commslib, timeout=timeout, secrets_list=[token])
    except Refused:
        pass


class _LoopbackServer(HTTPServer):
    allow_reuse_address = True

    def __init__(self, port: int, expected_state: str) -> None:
        self.expected_state = expected_state
        self.result: tuple[str | None, str | None] | None = None
        self.deadline: float | None = None
        srv = self

        class Handler(BaseHTTPRequestHandler):
            def setup(self) -> None:
                rem = srv.deadline - time.monotonic() if srv.deadline is not None else 2.0
                self.timeout = max(0.05, min(2.0, rem))
                super().setup()

            def do_GET(self) -> None:  # noqa: N802
                parsed = urllib.parse.urlsplit(self.path)
                if parsed.path != "/":
                    self._reply(404, "Not found.")
                    return
                qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
                st = (qs.get("state") or [""])[0]
                if not st or not hmac.compare_digest(st, srv.expected_state):
                    self._reply(404, "State mismatch.")
                    return
                code = (qs.get("code") or [None])[0]
                err = (qs.get("error") or [None])[0]
                srv.result = (code, err)
                msg = "Consent declined; you may close this window." if err else "Sign-in received; you may close this window."
                self._reply(200, msg)

            def _reply(self, status: int, text: str) -> None:
                body = f"<html><body><p>{text}</p></body></html>\n".encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, fmt: str, *args: object) -> None:
                return

        super().__init__(("127.0.0.1", port), Handler)
        self.timeout = 0.2

    def handle_error(self, request: object, client_address: object) -> None:
        return


def _launch_browser(auth_url: str, env: Mapping[str, str]) -> subprocess.Popen[bytes] | None:
    custom = (env.get("GMAIL_RIG_BROWSER") or "").strip()
    if custom:
        argv = shlex.split(custom) + [auth_url]
        # its own session: a browser it starts is the user's, never waited on or killed (comms-s5's landing review)
        return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True)
    if sys.platform == "darwin" and not env.get("GMAIL_RIG_NO_BROWSER") and not env.get("REGATTA_UNATTENDED") and not env.get("SSH_TTY") and not env.get("SSH_CONNECTION"):
        if env.get("TERM_PROGRAM") or env.get("Apple_PubSub_Socket_Render"):
            return subprocess.Popen(["open", auth_url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return None


def cmd_client_set(commslib: ModuleType, account_id: str, env: Mapping[str, str] | None = None) -> int:
    """Prompt for OAuth client_id and client_secret on a terminal and save `0600`."""
    caller, _, acct = resolve_account(commslib, account_id, "client-set", env)
    cid = _read_secret_terminal("Google OAuth client_id: ").strip()
    csec = _read_secret_terminal("Google OAuth client_secret: ").strip()
    if not cid or not csec:
        raise Refused("both client_id and client_secret are required")
    paths = custody_paths(commslib, caller, acct, env=env, create_salt=True)
    _atomic_write_json(
        paths["client_path"],
        {"v": 1, "account": acct["id"], "client_id": cid, "client_secret": csec},
        stop_at=paths["stop_cfg"],
        anchor=paths["anchor"],
        rel=paths["rel_client"],
    )
    print(f"gmail-rig: saved client credentials for {acct['id']}")
    return 0


def cmd_login(
    commslib: ModuleType, account_id: str, *, port: int = 0, wait_s: float | None = None, env: Mapping[str, str] | None = None
) -> int:
    """Run loopback PKCE OAuth2 sign-in, verify mailbox via `users.getProfile`, and store `token.json`."""
    e = os.environ if env is None else env
    eps = resolve_endpoints(e)
    if port < 0 or port > 65535:
        raise Refused(f"invalid --port {port}")
    wait = _wait_seconds(wait_s, e)
    timeout = _timeout_seconds(e)
    caller, _, acct = resolve_account(commslib, account_id, "login", e)
    common_mod = getattr(commslib, "common", None)
    paths = custody_paths(commslib, caller, acct, env=e, create_salt=False)
    client = _read_custody_json(
        paths["client_path"], "client.json", stop_at=paths["stop_cfg"], anchor=paths["anchor"], rel=paths["rel_client"]
    )
    cid = str(client.get("client_id") or "").strip()
    csec = str(client.get("client_secret") or "").strip()
    if not cid:
        raise Refused("client.json has no client_id; run `gmail-rig client set`")
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    state = secrets.token_urlsafe(24)
    # the state side's custody before any grant exists, so a refusal there grants nothing to revoke
    with _token_lock(paths["lock_path"], stop_at=paths["stop_st"], anchor=paths["anchor"], rel=paths["rel_token"]):
        pass
    redirect_uri, code = _await_callback(commslib, port, state, wait, e, {
        "client_id": cid, "response_type": "code",
        "scope": GMAIL_SCOPES, "code_challenge": challenge, "code_challenge_method": "S256",
        "state": state, "access_type": "offline", "prompt": "consent",
    }, eps["auth_url"])
    form = {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri,
            "client_id": cid, "code_verifier": verifier}
    if csec:
        form["client_secret"] = csec
    tok_resp = _exchange_and_verify(commslib, eps, form, acct, timeout, [cid, csec, code, verifier])
    granted_scope = tok_resp.get("scope", GMAIL_SCOPES)
    exp_sec = _expires_in_seconds(tok_resp.get("expires_in", 3600))
    tok_obj = {
        "v": 1,
        "account": acct["id"],
        "mailbox_hash": mailbox_tag(paths["salt"], acct, commslib),
        "refresh_token": str(tok_resp["refresh_token"]),
        "access_token": str(tok_resp["access_token"]),
        "expires_at": int(time.time()) + exp_sec,
        "scope": granted_scope,
        "scopes": str(granted_scope).split(),   # comms' send-permission reader takes this list
        "token_type": str(tok_resp.get("token_type") or "Bearer"),
        "host": _host_name(common_mod),
    }
    try:
        with _token_lock(paths["lock_path"], stop_at=paths["stop_st"], anchor=paths["anchor"], rel=paths["rel_lock"]):
            _atomic_write_json(
                paths["token_path"], tok_obj, stop_at=paths["stop_st"], anchor=paths["anchor"], rel=paths["rel_token"]
            )
    except (Refused, OSError):
        # a grant this login could not keep is revoked, as every earlier failure revokes it
        _best_effort_revoke(eps, tok_obj["refresh_token"], commslib, timeout)
        raise
    print(f"gmail-rig: signed in {acct['id']}")
    return 0


def _await_callback(
    commslib: ModuleType, port: int, state: str, wait: float, e: Mapping[str, str], params: dict[str, str], auth_base: str
) -> tuple[str, str]:
    """Serve the loopback redirect until its one callback or the deadline; the redirect URI and the code."""
    proc: subprocess.Popen[bytes] | None = None
    with _LoopbackServer(port, state) as srv:
        actual_port = srv.server_address[1]
        redirect_uri = f"http://127.0.0.1:{actual_port}/"
        query = urllib.parse.urlencode({**params, "redirect_uri": redirect_uri})
        auth_url = f"{auth_base}?{query}"
        print(f"Open this URL in your browser to sign in:\n{auth_url}", flush=True)
        deadline = time.monotonic() + wait
        srv.deadline = deadline
        proc = _launch_browser(auth_url, e)
        while srv.result is None and time.monotonic() < deadline:
            srv.handle_request()
    if proc is not None:
        proc.poll()   # reaps a launcher that already exited; a browser still running stays the user's
    if srv.result is None:
        raise Refused(f"sign-in timed out after {int(wait)}s waiting for browser callback")
    code, err = srv.result
    if err == "access_denied":
        raise Refused("the consent was declined")
    if err:
        raise Refused(f"OAuth callback returned error: {commslib.scrub_pii(err)}")
    if not code:
        raise Refused("OAuth callback omitted authorization code")
    return redirect_uri, code


def _exchange_and_verify(
    commslib: ModuleType, eps: Mapping[str, Any], form: dict[str, str], acct: Mapping[str, Any], timeout: float,
    hidden: list[str],
) -> dict[str, Any]:
    """Trade the code for tokens and prove the grant: both scopes, a profile, this account's mailbox; else
    revoke what was granted and refuse."""
    status, tok_resp = _http_post_form(
        eps["token_url"], form, is_local=eps["oauth_local"], commslib=commslib,
        timeout=timeout, secrets_list=hidden,
    )
    if status != 200 or not tok_resp.get("access_token") or not tok_resp.get("refresh_token"):
        err_code = str(tok_resp.get("error") or f"HTTP {status}")
        raise Refused(f"token exchange failed ({commslib.scrub_pii(err_code)})")
    access = str(tok_resp["access_token"])
    refresh = str(tok_resp["refresh_token"])
    try:
        _validate_scopes(tok_resp.get("scope", GMAIL_SCOPES))
    except Refused:
        _best_effort_revoke(eps, refresh, commslib, timeout)
        raise
    p_status, profile = _http_get_json(eps["profile_url"], access, is_local=eps["api_local"], commslib=commslib, timeout=timeout)
    email = str(profile.get("emailAddress") or "").strip() if p_status == 200 else ""
    if p_status != 200 or not email:
        _best_effort_revoke(eps, refresh, commslib, timeout)
        raise Refused(f"profile lookup failed (HTTP {p_status}); nothing kept")
    if commslib._addr_key(email) != commslib._addr_key(acct["address"]):
        _best_effort_revoke(eps, refresh, commslib, timeout)
        raise Refused("signed in as another mailbox; nothing kept")
    return tok_resp


def ensure_token(
    commslib: ModuleType, caller: Any, acct: Mapping[str, Any], *, force_refresh: bool = False, env: Mapping[str, str] | None = None
) -> dict[str, Any]:
    """Load `token.json`, enforce mailbox match & custody, and refresh under `token.lock` if expired."""
    e = os.environ if env is None else env
    eps = resolve_endpoints(e)
    timeout = _timeout_seconds(e)
    paths = custody_paths(commslib, caller, acct, env=e, create_salt=False)
    client = _read_custody_json(
        paths["client_path"], "client.json", stop_at=paths["stop_cfg"], anchor=paths["anchor"], rel=paths["rel_client"]
    )
    tok = _read_custody_json(
        paths["token_path"], "token.json", stop_at=paths["stop_st"], anchor=paths["anchor"], rel=paths["rel_token"]
    )
    expected_tag = mailbox_tag(paths["salt"], acct, commslib)
    expected_host = _host_name(getattr(commslib, "common", None))
    _validate_token_claims(tok, expected_tag, expected_host)
    exp = _parse_expires_at(tok.get("expires_at"))
    if not force_refresh and tok.get("access_token") and exp > time.time() + 60:
        return tok
    cid, csec = str(client.get("client_id") or "").strip(), str(client.get("client_secret") or "").strip()
    if not cid:
        raise Refused("client.json missing client_id")
    with _token_lock(paths["lock_path"], stop_at=paths["stop_st"], anchor=paths["anchor"], rel=paths["rel_lock"]):
        tok = _read_custody_json(
            paths["token_path"], "token.json", stop_at=paths["stop_st"], anchor=paths["anchor"], rel=paths["rel_token"]
        )
        _validate_token_claims(tok, expected_tag, expected_host)
        if not force_refresh and tok.get("access_token") and _parse_expires_at(tok.get("expires_at")) > time.time() + 60:
            return tok
        refresh = str(tok.get("refresh_token") or "").strip()
        if not refresh:
            raise Refused("token.json missing refresh_token; sign in again")
        form = {"grant_type": "refresh_token", "refresh_token": refresh, "client_id": cid}
        if csec:
            form["client_secret"] = csec
        status, resp = _http_post_form(
            eps["token_url"], form, is_local=eps["oauth_local"], commslib=commslib,
            timeout=timeout, secrets_list=[cid, csec, refresh],
        )
        if status != 200 or not resp.get("access_token"):
            err_code = str(resp.get("error") or f"HTTP {status}")
            if err_code == "invalid_grant":
                dead = dict(tok)
                dead["error"] = "invalid_grant"
                dead["access_token"] = ""
                _atomic_write_json(
                    paths["token_path"], dead, stop_at=paths["stop_st"], anchor=paths["anchor"], rel=paths["rel_token"]
                )
                raise Refused("refresh refused (invalid_grant); sign in again")
            raise Refused(f"token refresh failed ({commslib.scrub_pii(err_code)})")
        exp_in = resp.get("expires_in", 3600)
        exp_sec = _expires_in_seconds(exp_in)
        updated = dict(tok)
        updated.pop("error", None)
        updated["access_token"] = str(resp["access_token"])
        updated["refresh_token"] = str(resp.get("refresh_token") or refresh)
        updated["expires_at"] = int(time.time()) + exp_sec
        updated["scope"] = resp.get("scope", tok["scope"])
        updated["scopes"] = str(updated["scope"]).split()
        _atomic_write_json(
            paths["token_path"], updated, stop_at=paths["stop_st"], anchor=paths["anchor"], rel=paths["rel_token"]
        )
        _validate_scopes(updated["scope"])
        return updated


def cmd_logout(commslib: ModuleType, account_id: str, env: Mapping[str, str] | None = None) -> int:
    """Revoke Gmail token at Google and remove local `token.json`."""
    e = os.environ if env is None else env
    eps = resolve_endpoints(e)
    timeout = _timeout_seconds(e)
    caller, _, acct = resolve_account(commslib, account_id, "logout", e)
    paths = custody_paths(commslib, caller, acct, env=e, create_salt=False)
    tpath = paths["token_path"]
    with _token_lock(paths["lock_path"], stop_at=paths["stop_st"], anchor=paths["anchor"], rel=paths["rel_lock"]):
        if not os.path.lexists(tpath):
            print(f"gmail-rig: already logged out ({acct['id']})")
            return 0
        tok = _read_custody_json(tpath, "token.json", stop_at=paths["stop_st"], anchor=paths["anchor"], rel=paths["rel_token"])
        expected_host = _host_name(getattr(commslib, "common", None))
        tok_host = str(tok.get("host") or "").strip().lower()
        if not tok_host:
            raise Refused("token is missing host binding; refusing logout")
        if tok_host != expected_host:
            raise Refused("token was created on another host; refusing logout")
        if not hmac.compare_digest(str(tok.get("mailbox_hash") or ""), mailbox_tag(paths["salt"], acct, commslib)):
            raise Refused("token does not match the account's address; refusing logout")
        rev_tok = str(tok.get("refresh_token") or tok.get("access_token") or "").strip()
        if rev_tok and tok.get("error") != "invalid_grant":
            status, resp = _http_post_form(
                eps["revoke_url"], {"token": rev_tok}, is_local=eps["oauth_local"], commslib=commslib,
                timeout=timeout, secrets_list=[rev_tok],
            )
            if status not in (200, 400):
                err_code = str(resp.get("error") or f"HTTP {status}")
                raise Refused(f"revoke failed ({commslib.scrub_pii(err_code)}); token kept")
        os.unlink(tpath)
    print(f"gmail-rig: logged out {acct['id']}")
    return 0


def _placement_bad_count(commslib: ModuleType, caller: Any, book: Mapping[str, Any], env: Mapping[str, str] | None) -> int:
    """Count token/client folders off their scope's berths or without a matching active account (never names keys)."""
    bad = 0
    cfg_dir = commslib.config_root(env=env)
    st_dir = commslib.state_root(env=env)
    if not book.get("shared_error"):
        shared_keys: set[str] | None = set()
        if os.path.lexists(st_dir / "comms" / "salt"):
            try:
                shared_keys = {account_key(commslib, a, env) for a in book["accounts"] if a.get("rig") == RIG_ID and a.get("_file") is None}
            except Refused:
                shared_keys = None
        for root in (cfg_dir / RIG_NAME, st_dir / RIG_NAME):
            if os.path.lexists(root) and (os.path.islink(root) or not os.path.isdir(root)):
                bad += 1
            if os.path.isdir(root) and not os.path.islink(root):
                try:
                    ents = list(os.scandir(root))
                except OSError:
                    bad += 1
                    continue
                for ent in ents:
                    if ent.name.startswith("."):
                        continue
                    if shared_keys is None or not ent.is_dir(follow_symlinks=False) or ent.name not in shared_keys:
                        bad += 1
    scopes = (caller.reg or {}).get("scopes") if isinstance(caller.reg, dict) else {}
    scope_errors = book.get("scope_errors") or {}
    if isinstance(scopes, dict):
        for sc, meta in scopes.items():
            if not isinstance(meta, dict) or meta.get("confidential") is not True or sc in scope_errors:
                continue
            anc = commslib.anchor_checkout(sc, caller.reg, config_dir=cfg_dir)
            if anc is None:
                continue
            rig_root = anc / ".regatta" / "comms-state" / RIG_NAME
            if not os.path.lexists(rig_root):
                continue
            if os.path.islink(rig_root) or not os.path.isdir(rig_root):
                bad += 1
                continue
            sc_keys: set[str] | None = set()
            if os.path.lexists(st_dir / "comms" / "salt"):   # comms keys a confidential account from the shared salt too
                try:
                    sc_keys = {
                        account_key(commslib, a, env)
                        for a in book["accounts"]
                        if a.get("rig") == RIG_ID and a.get("_file") == sc and commslib.on_berth(a, caller.reg)
                    }
                except Refused:
                    sc_keys = None
            try:
                rig_ents = list(os.scandir(rig_root))
            except OSError:
                bad += 1
                continue
            for ent in rig_ents:
                if ent.name.startswith("."):
                    continue
                if sc_keys is None or not ent.is_dir(follow_symlinks=False) or ent.name not in sc_keys:
                    bad += 1
    return bad


def _audit_tree_custody(
    root: Path, *, anchor: Path | None = None, rel_prefix: str = "", entries: set[str] | None = None
) -> int:
    """Count custody, link, permission, and git-ignore violations under a `0700` custody root."""
    bad = 0
    try:
        rst = os.lstat(root)
    except OSError:
        return 1
    if stat.S_ISLNK(rst.st_mode) or not stat.S_ISDIR(rst.st_mode):
        return 1
    if (stat.S_IMODE(rst.st_mode) & 0o077) != 0:
        bad += 1
    stack: list[tuple[Path, str]] = [(root, rel_prefix)]
    while stack:
        cur, cur_rel = stack.pop()
        try:
            items = list(os.scandir(cur))
        except OSError:
            bad += 1
            continue
        for ent in items:
            rel = f"{cur_rel}/{ent.name}" if cur_rel else ent.name
            try:
                st = os.lstat(ent.path)
            except OSError:
                bad += 1
                continue
            if stat.S_ISLNK(st.st_mode):
                bad += 1
                continue
            if stat.S_ISDIR(st.st_mode):
                if (stat.S_IMODE(st.st_mode) & 0o077) != 0:
                    bad += 1
                if anchor is not None and rel:
                    ig = _run_git(anchor, "check-ignore", "-q", "--", rel)
                    if ig is None or ig.returncode != 0 or (entries is not None and _has_tracked_path(entries, rel)):
                        bad += 1
                stack.append((Path(ent.path), rel))
            elif stat.S_ISREG(st.st_mode):
                if st.st_nlink > 1 or (stat.S_IMODE(st.st_mode) & 0o077) != 0:
                    bad += 1
                if anchor is not None and rel:
                    ig = _run_git(anchor, "check-ignore", "-q", "--", rel)
                    if ig is None or ig.returncode != 0 or (entries is not None and _has_tracked_path(entries, rel)):
                        bad += 1
                if rel == ".regatta/comms-state/comms/salt":
                    try:
                        if len(Path(ent.path).read_bytes()) < 16:
                            bad += 1
                    except OSError:
                        bad += 1
            else:
                bad += 1
    return bad


def _audit_anchor_custody(anc: Path) -> int:
    """Audit `.regatta/` and all paths under `.regatta/comms-state/` on a confidential scope anchor."""
    reg_dir = anc / ".regatta"
    if not os.path.lexists(reg_dir):
        return 0
    bad = 0
    try:
        st_reg = os.lstat(reg_dir)
    except OSError:
        return 1
    if stat.S_ISLNK(st_reg.st_mode) or not stat.S_ISDIR(st_reg.st_mode):
        return 1
    if (stat.S_IMODE(st_reg.st_mode) & 0o077) != 0:
        bad += 1
    cs_dir = reg_dir / "comms-state"
    if not os.path.lexists(cs_dir):
        return bad
    top_r = _run_git(anc, "rev-parse", "--show-toplevel")
    top = top_r.stdout.decode("utf-8", "replace").strip() if top_r and top_r.returncode == 0 else ""
    if not top or os.path.realpath(top) != os.path.realpath(anc):
        return bad + 1
    entries = _git_cached_entries(anc)
    if entries is None:
        bad += 1
    return bad + _audit_tree_custody(cs_dir, anchor=anc, rel_prefix=".regatta/comms-state", entries=entries)


def _custody_bad_count(commslib: ModuleType, caller: Any, env: Mapping[str, str] | None) -> int:
    """Count custody and git-ignore violations across shared roots and every confidential scope anchor."""
    bad = 0
    cfg_dir = commslib.config_root(env=env)
    st_dir = commslib.state_root(env=env)
    shared_salt_p = st_dir / "comms" / "salt"
    if os.path.lexists(shared_salt_p):
        if _custody_faults_file(shared_salt_p, stop_at=shared_salt_p.parent):
            bad += 1
        else:
            try:
                comms_salt(commslib, env, False)
            except Refused:
                bad += 1
    for root in (cfg_dir / RIG_NAME, st_dir / RIG_NAME):
        if os.path.lexists(root):
            bad += _audit_tree_custody(root)
    scopes = (caller.reg or {}).get("scopes") if isinstance(caller.reg, dict) else {}
    seen: set[str] = set()
    if isinstance(scopes, dict):
        for sc, meta in scopes.items():
            if not isinstance(meta, dict) or meta.get("confidential") is not True:
                continue
            anc = commslib.anchor_checkout(sc, caller.reg, config_dir=cfg_dir)
            if anc is None:
                continue
            key = os.path.realpath(anc)
            if key in seen:
                continue
            seen.add(key)
            bad += _audit_anchor_custody(anc)
    return bad


def _check_one_account(
    commslib: ModuleType, caller: Any, acct: Mapping[str, Any], env: Mapping[str, str] | None
) -> tuple[bool, str]:
    aid = acct["id"]
    if commslib.is_conf(acct) and not commslib.on_berth(acct, caller.reg):
        return True, f"skip  {aid}: host is not a berth of its scope"
    try:
        eps = resolve_endpoints(env)
        paths = custody_paths(commslib, caller, acct, env=env, create_salt=False)
    except Refused as e:
        return False, f"FAIL  {aid}: {scrub_text(str(e), commslib)}"
    client_err: str | None = None
    try:
        client = _read_custody_json(
            paths["client_path"], "client.json", stop_at=paths["stop_cfg"], anchor=paths["anchor"], rel=paths["rel_client"]
        )
        if not str(client.get("client_id") or "").strip():
            client_err = "client.json missing client_id"
    except Refused as e:
        client_err = str(e)
    if client_err:
        tok_err = ""
        if os.path.lexists(paths["token_path"]):
            try:
                _read_custody_json(
                    paths["token_path"], "token.json", stop_at=paths["stop_st"], anchor=paths["anchor"], rel=paths["rel_token"]
                )
            except Refused as e:
                tok_err = f"; {e}"
        return False, f"FAIL  {aid}: {client_err}{tok_err}"
    try:
        tok = ensure_token(commslib, caller, acct, force_refresh=False, env=env)
    except Refused as e:
        return False, f"FAIL  {aid}: {scrub_text(str(e), commslib)}"
    common_mod = getattr(commslib, "common", None)
    tok_host = str(tok.get("host") or "").strip().lower()
    if not tok_host or tok_host != _host_name(common_mod):
        return False, f"FAIL  {aid}: token was created on another host; sign in again"
    try:
        timeout = _timeout_seconds(env)
    except Refused as e:
        return False, f"FAIL  {aid}: {scrub_text(str(e), commslib)}"
    try:
        p_status, profile = _http_get_json(
            eps["profile_url"], str(tok["access_token"]), is_local=eps["api_local"], commslib=commslib, timeout=timeout
        )
        if p_status == 401:
            tok = ensure_token(commslib, caller, acct, force_refresh=True, env=env)
            p_status, profile = _http_get_json(
                eps["profile_url"], str(tok["access_token"]), is_local=eps["api_local"], commslib=commslib, timeout=timeout
            )
    except Refused as exc:
        return False, f"FAIL  {aid}: {exc}"
    email = str(profile.get("emailAddress") or "").strip() if p_status == 200 else ""
    if p_status != 200 or not email:
        return False, f"FAIL  {aid}: profile check failed (HTTP {p_status}); sign in again"
    if commslib._addr_key(email) != commslib._addr_key(acct["address"]):
        return False, f"FAIL  {aid}: provider mailbox does not match book address; sign in again"
    return True, f"OK    {aid}: client and token custody valid"


def cmd_check(commslib: ModuleType | None, comms_err: str | None, account_id: str = "", *, json_out: bool = False,
              env: Mapping[str, str] | None = None) -> int:
    """Check comms compatibility, endpoint overrides, custody permissions, token life, and placement."""
    lines: list[str] = []
    ok = True
    try:
        resolve_endpoints(env)
    except Refused as e:
        ok = False
        lines.append(f"FAIL  endpoints: {scrub_text(str(e), commslib)}")
    if commslib is None:
        lines.append(f"FAIL  comms: {comms_err}")
        _emit_check(False, lines, json_out)
        return 1
    refused_cls = getattr(commslib, "Refused", Refused)
    try:
        caller = commslib.caller_scope(env=env)
        book = commslib.load_book(reg=caller.reg, torn_reg=(caller.kind == "torn"), env=env)
    except (Refused, refused_cls) as e:
        lines.append(f"FAIL  scope: {commslib.scrub_pii(str(e))}")
        _emit_check(False, lines, json_out)
        return 1
    if caller.kind == "torn" or book["torn_registry"]:
        lines.append("FAIL  registry: scope registry could not be read")
        _emit_check(False, lines, json_out)
        return 1
    if book["shared_error"]:
        ok = False
        lines.append(f"FAIL  book (shared): {commslib.scrub_pii(str(book['shared_error']))}")
    outside_unreadable = 0
    for sc, err in sorted(book["scope_errors"].items()):
        ok = False
        if caller.confidential and caller.scope == sc:
            lines.append(f"FAIL  .regatta/comms.json: {commslib.scrub_pii(str(err))}")
        else:
            outside_unreadable += 1
    if outside_unreadable:
        lines.append(f"FAIL  scope books: {outside_unreadable} confidential scope book(s) do not read")
    bad = _placement_bad_count(commslib, caller, book, env)
    if bad:
        ok = False
        lines.append(f"FAIL  placement: {bad} folder(s) off berth or with no matching account")
    elif not book["shared_error"] and not book["scope_errors"]:
        lines.append("OK    placement: every credential folder matches a visible host berth")
    cust_bad = _custody_bad_count(commslib, caller, env)
    if cust_bad:
        ok = False
        lines.append(f"FAIL  custody: {cust_bad} path(s) failed custody or ignore checks")
    elif not book["shared_error"] and not book["scope_errors"]:
        lines.append("OK    custody: anchor and shared state custody valid")
    accts = [a for a in book["accounts"] if a.get("rig") == RIG_ID and commslib.sees(caller, a)]
    if account_id:
        hit = commslib.find(book["accounts"], "id", account_id, caller)
        if hit is None or hit.get("rig") != RIG_ID:
            ok = False
            safe_id = commslib.scrub_pii(" ".join(account_id.split()))
            lines.append(f"FAIL  {safe_id}: unknown gmail account in visible book")
            accts = []
        else:
            accts = [hit]
    elif not accts and not book["shared_error"] and not book["scope_errors"]:
        lines.append("OK    accounts: no visible gmail accounts in book")
    for acct in accts:
        a_ok, msg = _check_one_account(commslib, caller, acct, env)
        ok = ok and a_ok
        lines.append(msg)
    _emit_check(ok, lines, json_out)
    return 0 if ok else 1


def _emit_check(ok: bool, lines: list[str], json_out: bool) -> None:
    if json_out:
        print(json.dumps({"ok": ok, "checks": lines}, indent=2))
    else:
        for ln in lines:
            print(ln)
