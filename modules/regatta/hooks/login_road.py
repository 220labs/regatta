"""Vendor login facts shared by delivery, quota probes and disposable build homes.

A row's home is the CLI's state directory, including .gemini for Antigravity.
No credential is read at import time. Codex ChatGPT credentials stay per host:
refresh rotates their bundle, so a vault seed cannot be distributed concurrently.
"""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys


VENDORS = {
    "claude": {"dir": ".claude", "file": ".oauth-token", "env": "CLAUDE_CONFIG_DIR",
               "format": "token", "deliver": True, "onboard": True, "shadow": None, "life_s": 365 * 86400},
    "codex": {"dir": ".codex", "file": "auth.json", "env": "CODEX_HOME",
              "format": "json", "deliver": False, "onboard": False, "shadow": None},
    "antigravity": {"dir": ".gemini", "file": "antigravity-cli/antigravity-oauth-token",
                    "env": "GEMINI_CLI_HOME", "linux_env": "HOME", "format": "json", "deliver": True,
                    "onboard": False, "shadow": ("gemini", "antigravity"), "identity": "id_token_email",
                    "fields": {"auth_method": str, "id_token_email": str, "token": (str, dict)}},
}


# A builder's fleet row is `<host><suffix>`: new rows take `suffix`, readers take `legacy` too while the fleet moves
# (the owner, 2026-12-15). Vendor keys, features and Unix users keep their own names: only the row suffix changes.
# Here, beside the login facts, as this file imports no config: account-tokens and node-up's bundle read it without
# the core's common, which re-exports it for every other reader.
BUILDER_ROWS = {
    "codex": {"suffix": "-gpt", "legacy": ("-codex",)},
    "antigravity": {"suffix": "-agy", "legacy": ("-antigravity",)},
    "claude": {"suffix": "-cc", "legacy": ()},
}
BUILDER_SUFFIXES = tuple(s for row in BUILDER_ROWS.values() for s in (row["suffix"], *row["legacy"]))


def split_builder_row(row: str) -> tuple:
    """(base, vendor), with vendor None for a plain host. Hyphenated suffixes are reserved:
    `box-codex` is a builder; `codex` and `mycodex` are plain hosts. Strip exactly one suffix.
    Reads both generations; preserves the base's spelling.
    """
    for vendor, spec in BUILDER_ROWS.items():
        for suffix in (spec["suffix"], *spec["legacy"]):
            if row.lower().endswith(suffix) and len(row) > len(suffix):
                return row[:-len(suffix)], vendor
    return row, None


def builder_row(base: str, vendor: str) -> str:
    """A new builder row. Vendor keys, features and Unix users keep their own names."""
    return base + BUILDER_ROWS[vendor]["suffix"]


def facts(provider):
    return VENDORS["antigravity" if provider == "agy" else provider]


def token_skip_hosts(row: dict) -> set:
    """Validate a row's delivery exclusions, without reading any host or credential."""
    raw = row.get("token_skip_hosts", [])
    if not isinstance(raw, list) or any(not isinstance(h, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", h)
                                      for h in raw):
        raise ValueError("token_skip_hosts must be a list of non-empty host names (no globs)")
    return {h.lower() for h in raw}


def token_host_lines(config: Path, key: str) -> list:
    """An optional identity file: absence is empty; unreadable, empty or dangling configuration refuses."""
    path = Path(config) / key
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        for parent in (path, *path.parents):
            if parent == Path(config).parent:
                break
            if os.path.lexists(parent) and not parent.exists():
                raise ValueError(f"{key}: node identity link does not read") from None
        return []
    except (OSError, UnicodeError) as e:
        raise ValueError(f"{key}: node identity does not read ({type(e).__name__})") from e
    names = [line.strip().lower() for line in lines if line.strip()]
    if not names or any(not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", name) for name in names):
        raise ValueError(f"{key}: invalid node identity")
    return names


def token_node_names(config: Path, folder: str) -> set:
    """A node's directory, configured name and guest's canonical host row."""
    names = token_host_lines(config, f"wharf-runs/nodes/{folder}/name")
    base = names[0] if names else folder.lower()
    return {folder.lower(), base, base + "-agent"}


def token_inventory_names(config: Path, host: str):
    """The names of the node folder under `wharf-runs/nodes` that HOST is one of (its folder, configured name or
    guest row), else None; an inventory that does not read refuses."""
    root = Path(config) / "wharf-runs/nodes"
    try:
        with os.scandir(root) as entries:
            folders = sorted(p.name for p in entries if not p.name.startswith(".") and p.is_dir())
    except FileNotFoundError:
        folders = []
    except OSError as e:
        raise ValueError("token_skip_hosts: node inventory does not read") from e
    for folder in folders:
        names = token_node_names(config, folder)
        if host.lower() in names:
            return names
    return None


def token_host_skipped(row: dict, config: Path, host: str, kind: str = "local") -> bool:
    """The same exclusion on parent and guest; an unknown node identity never permits delivery."""
    skip = token_skip_hosts(row)
    if not skip or host.lower() in skip:
        return bool(skip)
    if kind == "node":
        return bool(skip & token_node_names(config, host))
    if kind.startswith("builder-"):
        # a builder user (`<host>-<vendor>`) is on its host: a host's exclusion covers every login on it, and the
        # vendor's sign-in on a node is the builder's, never the node target's (the build review). Its host is a
        # node by any of the node's names, as account-tokens' fence lookup reads it, or a Mac by its own.
        base, vendor = split_builder_row(host.lower())
        base = base if vendor == kind[len("builder-"):] else host.lower()
        names = token_inventory_names(config, base) or {base, base + "-agent"}
        return bool(base) and bool(skip & names)
    node = Path(config) / "wharf-runs/node"
    if kind != "local" or not sys.platform.startswith("linux") or not any(os.path.lexists(node / k) for k in ("logins", "scope")):
        return False
    saved = token_host_lines(config, "wharf-runs/node/token-host-names")
    if saved:
        if host.lower() not in saved:
            raise ValueError("token_skip_hosts: saved node identity names another host; run yard-node up")
        return bool(skip & set(saved))
    if host.lower().endswith("-agent") and host.lower()[:-6] in skip:
        return True   # the configured name is recoverable from a canonical guest even before the next up
    # Older nodes can recover their directory identity from a locally available node inventory.
    names = token_inventory_names(config, host)
    if names is not None:
        return bool(skip & names)
    raise ValueError("token_skip_hosts: local node directory identity is unknown; run yard-node up from its parent")


def email_digest(email):
    if not isinstance(email, str) or "@" not in email or not email.strip():
        return None
    return hashlib.sha256(email.strip().casefold().encode()).hexdigest()


def identity_ref(label, email):
    """An opaque row identity for shared routing publications, without a label or address."""
    digest = email_digest(email)
    if not isinstance(label, str) or not label or not digest:
        return None
    return {"id": hashlib.sha256((label + "\0" + digest).encode()).hexdigest(), "email_sha256": digest}


def valid_identity(ref):
    return isinstance(ref, dict) and all(isinstance(ref.get(k), str) and len(ref[k]) == 64 and
                                        all(c in "0123456789abcdef" for c in ref[k]) for k in ("id", "email_sha256"))


def native_home(provider, home=None, environ=None, platform=None):
    env = os.environ if environ is None else environ
    base = Path(home or env.get("HOME") or Path.home())
    row = facts(provider)
    linux_parent = row.get("linux_env") == "HOME" and (platform or sys.platform).startswith("linux")
    return Path(env.get(row["env"]) or base / row["dir"]).expanduser() if not linux_parent else base / row["dir"]


def signin_first(provider):
    """The hint a missing node walk gives before `yard-node up`: only Claude signs in on the node by hand first."""
    return ("sign in on the node (`CLAUDE_CONFIG_DIR=<dir> claude auth login`) if fresh, then "
            if facts(provider)["onboard"] else "")


def signin_path(provider, home):
    return Path(home) / facts(provider)["file"]


def payload(provider, raw):
    """Canonical bytes for comparison; errors never echo credential contents."""
    if facts(provider)["format"] == "token":
        val = raw.strip()
        if not val or any(c.isspace() or ord(c) < 32 for c in val):
            raise ValueError("empty or invalid token format")
        return val
    try:
        doc = json.loads(raw)
        if not isinstance(doc, dict) or not doc:
            raise ValueError()
        for key, kind in facts(provider).get("fields", {}).items():
            if not isinstance(doc.get(key), kind) or not doc[key]:
                raise ValueError()
        return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    except (ValueError, UnicodeError, RecursionError):
        raise ValueError("invalid vendor sign-in JSON") from None


def checked_path(provider, home, create=False):
    h = Path(home)
    p = signin_path(provider, h)
    if h.is_symlink():
        raise ValueError("login home is a symlink")
    cur = h
    for part in p.relative_to(h).parts[:-1]:
        cur /= part
        if cur.is_symlink():
            raise ValueError("sign-in parent is a symlink")
    if create:
        made = []   # the ancestors this call makes (a node's .regatta-logins/<label>): 0700, never the umask's 0775
        up = h
        while not up.exists() and not up.is_symlink() and up != up.parent:
            made.append(up)
            up = up.parent
        for d in reversed(made):   # outermost first, each 0700 before its child is made
            d.mkdir(mode=0o700, exist_ok=True)
            os.chmod(d, 0o700)
        h.mkdir(mode=0o700, exist_ok=True)
        cur = h
        for part in p.relative_to(h).parts[:-1]:
            cur /= part
            cur.mkdir(mode=0o700, exist_ok=True)
            st = cur.stat()
            if st.st_uid != os.getuid():
                raise ValueError("sign-in directory belongs to another user")
            os.chmod(cur, 0o700)
    return p


def _load(provider, home):
    """(canonical payload, stat) of a row's file, or (None, why) for a file that is not this user's private one."""
    p = checked_path(provider, home)
    fd = os.open(p, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | os.O_NONBLOCK)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1 or st.st_size > 65536:
            return None, "sign-in is not a private regular file of this user"
        raw = os.read(fd, 65537).decode("utf-8")
    finally:
        os.close(fd)
    return payload(provider, raw), st


def inspect(provider, home):
    """Digest, mint and problem only. No caller receives the file's contents."""
    p = signin_path(provider, home)
    try:
        val, st = _load(provider, home)
        if val is None:
            return None, None, st
        p = checked_path(provider, home)
        why = "sign-in mode must be 0600" if stat.S_IMODE(st.st_mode) != 0o600 else None
        if facts(provider)["shadow"]:
            directory = p.parent.stat()
            mode = stat.S_IMODE(directory.st_mode)
            # Linux agy reads this file as its only store, so its folder is 0700 as builder_signin_read always
            # demanded. agy on macOS makes the folder 0755 itself (a Mac's native home, read 2026-12-06), and
            # main's Mac road checked no mode: there the folder need only be this user's and not writable by others.
            linux = sys.platform.startswith("linux")
            if directory.st_uid != os.getuid() or (mode != 0o700 if linux else mode & 0o022):
                why = ("sign-in directory must be this user's own mode 0700 directory" if linux else
                       "sign-in directory must be this user's own and not writable by group or others")
        return hashlib.sha256(val.encode()).hexdigest(), st.st_mtime, why
    except FileNotFoundError:
        return None, None, f"{p} missing"
    except (OSError, ValueError, UnicodeError):
        return None, None, f"{p}: sign-in unsafe, unreadable or invalid"


def refreshed(provider, home, email, mint):
    """True when the host's file is the same login as the vault's, rewritten after the vault copy was minted: agy
    saves each refreshed token back into this file (docs/agy-builder-signin-2026-11-08/README.md), so a digest
    that differs from the vault's is then the newer sign-in, never one a delivery should put the vault's back over.
    A vendor with no identity field (Claude's token) never reads as refreshed. Returns a bool only."""
    key = facts(provider).get("identity")
    if not key or not isinstance(email, str) or not email.strip():
        return False
    try:
        val, st = _load(provider, home)
        if val is None or st.st_mtime <= float(mint):
            return False
        ident = json.loads(val).get(key)
    except (OSError, ValueError, TypeError, UnicodeError, RecursionError):
        return False
    return isinstance(ident, str) and ident.strip().casefold() == email.strip().casefold()


def write(provider, home, raw, mint):
    """Atomic private delivery; preserve corrected mint metadata for unchanged bytes."""
    val = payload(provider, raw)
    digest = hashlib.sha256(val.encode()).hexdigest()
    old, at, why = inspect(provider, home)
    effective = min(at, mint) if old == digest and at else mint
    if not why and old == digest and at <= mint:
        return False, at
    p = checked_path(provider, home, create=True)
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    if tmp.exists() or tmp.is_symlink():  # a killed delivery's leftover under a reused pid
        tmp.unlink()
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        os.fchmod(fd, 0o600)   # the open's mode passes through the umask; inspect wants exactly 0600 (main chmodded too)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(val + "\n")
        os.utime(tmp, (effective, effective))
        os.replace(tmp, p)
    finally:
        if tmp.exists():
            tmp.unlink()
    return True, effective


def home_refusal(provider, home, platform=None):
    if not Path(home).is_absolute():
        return "login home must be absolute"
    if facts(provider).get("linux_env") == "HOME" and Path(home).name != facts(provider)["dir"]:
        if (platform or sys.platform).startswith("linux"):
            return "Linux agy ignores GEMINI_CLI_HOME: use a separate parent with a .gemini directory per login"
        # agy reads HOME/.gemini on macOS too (no GEMINI_CLI_HOME string in its binary: the landing review's probe of
        # 1.5.26, as docs/codex-agy-gaps-2026-10-29.md found): only the native home may carry another name, as
        # environment() can move HOME only to a .gemini home's parent
        try:
            native = os.path.realpath(native_home(provider, platform=platform or sys.platform))
            if os.path.realpath(str(home)) == native:
                return None
        except (OSError, ValueError):
            pass
        return "agy reads HOME/.gemini: use a separate parent with a .gemini directory per login"
    return None


AGY_FORCE_FILE_ENV = "AGY_CLI_FORCE_FILE_TOKEN_STORAGE"
BUILDER_KEYCHAIN = "builder-agy.keychain-db"   # builder-host's own keychain for a Mac agy builder (fence.BUILDER_KC)


def _builder_keychain_home(provider: str, home: object, environ: object = None, platform: object = None) -> bool:
    """True when HOME on macOS is this caller's native agy home on the builder-keychain road (builder-agy keychain
    present and no sign-in file in HOME): the one Mac case where agy must read its sign-in from the keychain rather
    than file storage."""
    plat = platform or sys.platform
    if plat != "darwin" or not facts(provider).get("shadow"):
        return False
    base = (environ or {}).get("HOME") or os.environ.get("HOME") or str(Path.home())
    kc = os.path.join(base, "Library", "Keychains", BUILDER_KEYCHAIN)
    if os.path.islink(kc) or not os.path.isfile(kc) or os.path.lexists(signin_path(provider, home)):
        return False
    try:
        return os.path.realpath(str(home)) == os.path.realpath(os.path.join(base, facts(provider)["dir"]))
    except (OSError, ValueError):
        return False


def environment(provider, home, environ=None, platform=None):
    """A fresh environment that points the vendor at exactly this row's state directory."""
    why = home_refusal(provider, home, platform)
    if why:
        raise ValueError(why)
    plat = platform or sys.platform
    env = dict(os.environ if environ is None else environ)
    env[facts(provider)["env"]] = str(home)
    if facts(provider).get("linux_env") == "HOME":
        if plat.startswith("linux"):
            env["HOME"] = str(Path(home).parent)
            # Secret Service must not shadow a row's file. An unavailable bus takes agy's file fallback.
            env["DBUS_SESSION_BUS_ADDRESS"] = "unix:path=/dev/null"
            env[AGY_FORCE_FILE_ENV] = "1"
        else:
            if Path(home).name == facts(provider)["dir"]:
                # macOS agy ignores GEMINI_CLI_HOME as Linux agy does; main's probe_agy moved HOME for a .gemini home on
                # every platform, and the native home's parent is HOME itself, so only a row's own home moves it
                env["HOME"] = str(Path(home).parent)
            if _builder_keychain_home(provider, home, environ, plat):
                env.pop(AGY_FORCE_FILE_ENV, None)
            else:
                # Keep agy on file-based token storage so a quota probe or token refresh never writes
                # gemini/antigravity back into the user's login keychain and re-shadows the row's file.
                env[AGY_FORCE_FILE_ENV] = "1"
    return env


def shadow_refusal(provider, environ=None, platform=None, home=None):
    """Check metadata only; no password read, unlock or delete. Unknown keychain state refuses.

    home: the home about to be probed. A Mac builder on the keychain road (builder-host's builder-agy keychain, no
    own file) signs its native home in through that keychain's item, so the item is that home's sign-in, never a
    shadow; for any other home (a row's secondary home) the same item would answer in its place, and still refuses
    (the build review's item 4: every such builder's own quota probe refused)."""
    shadow = facts(provider)["shadow"]
    if not shadow or (platform or sys.platform) != "darwin":
        return None
    service, account = shadow
    try:
        r = subprocess.run(["/usr/bin/security", "find-generic-password", "-s", service, "-a", account],
                           env=environ, stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return "agy keychain state cannot be checked; its item may shadow the login file"
    if r.returncode == 44:  # errSecItemNotFound, security's exit status
        return None
    if r.returncode == 0 and home is not None and _builder_keychain_item(r.stdout, environ):
        try:
            # the process's own native home, not the probe environment's (which names the probed home itself)
            native = os.path.realpath(native_home(provider, platform=platform or sys.platform))
            if os.path.realpath(str(home)) == native:
                return None
        except (OSError, ValueError):
            pass
    return ("agy keychain item shadows the login file; the owner must remove it" if r.returncode == 0 else
            "agy keychain state cannot be checked; its item may shadow the login file")


def _builder_keychain_item(stdout, environ=None):
    """True when security's attribute listing (no secret: neither -g nor -w was asked) names the caller's own
    builder keychain as the item's keychain."""
    text = stdout.decode("utf-8", "replace") if isinstance(stdout, bytes) else (stdout or "")
    first = next((ln.strip() for ln in text.splitlines() if ln.strip().startswith("keychain:")), "")
    named = first[len("keychain:"):].strip().strip('"')
    base = (environ or os.environ).get("HOME") or str(Path.home())
    own = os.path.join(base, "Library", "Keychains", BUILDER_KEYCHAIN)
    try:
        return bool(named) and os.path.realpath(named) == os.path.realpath(own)
    except (OSError, ValueError):
        return False


def row_refusal(provider, row, rows, platform=None):
    """Two enabled rows sharing a state directory cannot be probed or started apart."""
    why = home_refusal(provider, row["home"], platform)
    if why:
        return why
    try:
        target = Path(row["home"]).resolve()
        peers = [r.get("label", "?") for r in rows if r.get("provider", "claude") == provider
                 and r.get("enabled", True) and r.get("home") and Path(r["home"]).expanduser().resolve() == target]
    except (OSError, RuntimeError):
        return "login home cannot be resolved"
    return f"{len(peers)} {provider} rows enabled for {target} ({', '.join(peers)}): shared login home" if len(peers) > 1 else None


def node_home(provider, label, home, occupied=()):
    """A native first row, then separate homes. Labels are paths only after a strict component check."""
    if not label or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for c in label) or label in (".", ".."):
        raise ValueError("login label is not a safe directory component")
    native = Path(home) / facts(provider)["dir"]
    if native not in {Path(p).expanduser() for p in occupied}:
        return native
    return Path(home) / ".regatta-logins" / label / facts(provider)["dir"]


def builder_home(provider, label, row_home, home, owner_home=None):
    """The home a vendor builder at HOME takes the owner's row LABEL in (ROW_HOME, the owner's own spelling, relative
    to OWNER_HOME where given, as account-tokens' tilde_home reads it): its native home for the owner's native row, else
    its own `.regatta-logins/<label>/<dir>` (agybuild's own-limits walk, node-up's antigravity_dirs). account-tokens
    delivers there and builder-host reports it, by this one rule. ValueError for a home or label that does not read."""
    try:
        if owner_home and not row_home.startswith("~/"):
            # tilde_home's reading: `~user/…` or an absolute path under the owner's home is the owner's `~/…`
            got = Path(row_home).expanduser()
            if got.is_relative_to(owner_home):
                row_home = "~/" + str(got.relative_to(owner_home))
        asked = Path(home) / row_home[2:] if row_home.startswith("~/") else Path(row_home).expanduser()
    except RuntimeError:   # `~user/…` naming no user
        raise ValueError("login home names no user") from None
    native = Path(home) / facts(provider)["dir"]
    return native if asked == native else node_home(provider, label, home, occupied=[native])


def picked(provider, repo, tool, cached=False, prefer=None, notes=True):
    """Metadata only from the common picker; None: no registry, or no enabled codex/antigravity row (the native home).
    NOTES=False: a pick that may start nothing, so account logs no row for it."""
    args = [str(tool), "pick", "--provider", provider, "--repo", str(repo), "--json"]
    if cached:
        args.append("--cached")
    if prefer:
        args += ["--prefer", prefer]
    if not notes:
        args.append("--no-notes")
    reasons = ""
    try:
        r = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
        if r.returncode == 4:
            return None
        d = json.loads(r.stdout)
        skipped = d.get("skipped") if isinstance(d, dict) else None
        if isinstance(skipped, list):
            reasons = "; ".join(f"{s[0]}: {s[1]}" for s in skipped
                                if isinstance(s, (list, tuple)) and len(s) == 2)[:600]
        # Codex and Antigravity ran on their native homes before rows existed: a registry with no enabled row
        # of the provider keeps that, as no registry does (exit 4). A row that exists but is spent or fenced
        # refuses; a parked-only provider, like none, keeps the native home (account keeps enabled rows alone).
        if (r.returncode == 3 and provider in ("codex", "antigravity") and isinstance(skipped, list) and len(skipped) == 1
                and isinstance(skipped[0], (list, tuple)) and skipped[0][0] == provider
                and str(skipped[0][1]).startswith(f"no enabled {provider} account in ")):
            return None
        if r.returncode or not isinstance(d, dict) or not d.get("account") or d.get("provider", provider) != provider:
            raise ValueError()
        home = d.get("home") or (d.get("env") or {}).get(facts(provider)["env"])
        # Older account versions supplied no agy selector: their sole row was the native home.
        home = home or str(native_home(provider))
        why = home_refusal(provider, home)
        if why:
            raise ValueError(why)
        return dict(d, home=home)
    except (OSError, ValueError, TypeError, subprocess.TimeoutExpired):
        raise ValueError(f"{provider} login pick refused or did not name a usable home"
                         + (f" ({reasons})" if reasons else "")) from None


@contextmanager
def using(provider, home):
    """Set selectors for a launcher that forks its child within the context, then restore them."""
    changes = environment(provider, home, {})
    prior = {key: os.environ.get(key) for key in changes}
    os.environ.update(changes)
    try:
        yield
    finally:
        for key, val in prior.items():
            if val is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = val
