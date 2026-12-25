"""comms_state — custody, keyed hashes, send log, draft ledger, proposals, contacts and R10 walk.

Loaded by `commslib` so `commslib` and `comms_state` stay focused and under code-size limits.
Stdlib only, Python 3.9+.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import hashlib
import hmac
import json
import os
import re
import secrets
import stat
import subprocess
import tempfile
import unicodedata
from pathlib import Path
from typing import Any, Iterator, Mapping, Sequence

import common

PUBLIC = "public"
MAIL = "mail"
CHANNELS = ("mail", "whatsapp", "imessage", "telegram", "discord")
CHANNEL = {
    "gmail": "mail",
    "outlook": "mail",
    "whatsapp": "whatsapp",
    "imessage": "imessage",
    "telegram": "telegram",
    "discord": "discord",
}
MAIL_RIGS = ("gmail-rig", "outlook-rig")
RIG_DIR = {"gmail": "gmail-rig", "outlook": "outlook-rig"}
BOOK_REL = Path("comms") / "book.json"
SCOPE_BOOK_REL = Path(".regatta") / "comms.json"
COMMS_STATE_REL = Path(".regatta") / "comms-state"
# A scope's book, and what a write of it that was cut short leaves: the exclude line, and a path it takes in.
BOOK_KEPT_OUT = {"/.regatta/comms.json": ".regatta/comms.json", "/.regatta/.tmp-*": ".regatta/.tmp-abcdefgh"}
SALT_REL = Path("comms") / "salt"
PROPOSAL_ID = re.compile(r"p-[0-9a-f]{8}")
MAX_REPORT_DAYS = 36500
ADDRESS = re.compile(r"(?<![^@\s<>])[^@\s<>,;:\"()\[\]\\]+@[^@\s<>,;:\"()\[\]\\]+\.[A-Za-z]{2,}")
_SCRUB_ADDRESS = re.compile(r"(?<![^\s@<>])[^\s@<>]*@[^\s@<>]+\.[A-Za-z]{2,}")
_SCRUB_AT = re.compile(r"(?<![^\s<>])[^\s<>]*@[^\s<>]*")
_ISO_GUARD = r"(?!\d{4}-\d{2}(?:-\d{2})?(?=(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?(?![\w-])))"
_PHONE_SEP = r"(?:(?! {1,3}\d{4}-\d{2}\b)(?: {0,3}(?:[.\-/_]? ?\(|(?:\) ?[.\-/_]?)|[.\-/_]) {0,3}| {1,3}))?"
_GLUED_DIGITS = re.compile(
    rf"(?<!\d)(?<!\d{{4}}-)(?<!\d{{4}}-\d{{2}}-){_ISO_GUARD}"
    rf"(?:\+ ?)?(?:\(\d{{2,4}}\)(?:{_PHONE_SEP}\d){{5,}}|\d(?:{_PHONE_SEP}\d){{6,}})"
)
_BIDI = re.compile("[\u202a-\u202e\u2066-\u2069]")
NUMBERISH = re.compile(r"[\s\d+().\-]{5,}")
ISO_DATE = re.compile(r"\d{4}-\d{2}(?:-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)?)?")
PHONE_IN_TEXT = re.compile(
    r"(?<![\w+-])"
    rf"{_ISO_GUARD}"
    rf"(?:\+ ?)?(?:\(\d{{2,4}}\)(?:{_PHONE_SEP}\d){{5,}}|\d(?:{_PHONE_SEP}\d){{6,}})"
    r"(?![\w-])"
)
GROUP = re.compile(r"group:[0-9a-f]{12}")
PERSON_KEY = re.compile(r"person:v1:[0-9a-f]{64}")  # one iMessage person: commslib.imessage_key
_LONG_DIGITS = re.compile(r"(?<![\w-])(?!\d{4}-\d{2}(?:-\d{2})?(?![\w-]))\d{5,}(?![\w-])")
_REPO_PATH_ESCAPE = re.compile(r"([\\#*?\[\]])")
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


class Refused(Exception):
    """A plain refusal: printed as one line, exit 2."""


def has_ctrl(s: str) -> bool:
    return any(unicodedata.category(c).startswith("C") for c in s)


def fold_with_map(s: str) -> tuple[str, list[int], list[int]]:
    """Fold whitespace, dashes, fullwidth/small `@`, dot-like marks and drop Cf format characters,
    returning `(folded, orig_starts, orig_ends)` so matched spans cut cleanly from `s`."""
    chars: list[str] = []
    starts: list[int] = []
    ends: list[int] = []
    for idx, c in enumerate(s):
        cat = unicodedata.category(c)
        if cat == "Cf":
            continue
        if c in ("\uff20", "\ufe6b"):
            mapped = "@"
        elif c.isspace() or cat == "Zs":
            mapped = " "
        elif c == "\u2212" or cat == "Pd":
            mapped = "-"
        elif c in ("\u00b7", "\u2027", "\uff0e", ","):
            mapped = "."
        else:
            mapped = c
        chars.append(mapped)
        starts.append(idx)
        ends.append(idx + 1)
    return "".join(chars), starts, ends


def fold_text(s: str) -> str:
    return fold_with_map(s)[0]


def sub_folded(rx: re.Pattern[str], repl: str, s: str) -> str:
    folded, starts, ends = fold_with_map(s)
    out: list[str] = []
    last = 0
    for m in rx.finditer(folded):
        if m.end() <= m.start():
            continue
        o_start = starts[m.start()]
        o_end = ends[m.end() - 1]
        if o_start < last:
            continue
        out.extend((s[last:o_start], repl))
        last = o_end
    out.append(s[last:])
    return "".join(out)


def is_numberish(s: str) -> bool:
    t = fold_text(s).strip()
    return bool(t and any(c.isdigit() for c in t) and NUMBERISH.fullmatch(t) and not ISO_DATE.fullmatch(t))


def scrub_address(text: str) -> str:
    return sub_folded(_SCRUB_AT, "…", sub_folded(_SCRUB_ADDRESS, "…", text))


def scrub_pii(text: str) -> str:
    return sub_folded(PHONE_IN_TEXT, "…", sub_folded(_GLUED_DIGITS, "…", scrub_address(text)))


def safe_word(val: object) -> str:
    s = "".join(c for c in str(val) if not unicodedata.category(c).startswith("C"))
    s = scrub_pii(s)
    return "…" if is_numberish(s) else s[:60]


def has_label_ctrl(s: str) -> bool:
    return bool(_BIDI.search(s)) or any(unicodedata.category(c) in ("Cc", "Cs", "Co", "Cn") for c in s)


def numberish_whole(s: str) -> bool:
    t = fold_text(s).strip()
    return bool(t and any(c.isdigit() for c in t) and NUMBERISH.fullmatch(t))


def bad_label_text(s: object) -> bool:
    if not (isinstance(s, str) and s.strip()) or has_label_ctrl(s):
        return True
    folded = fold_text(s)
    return ("@" in folded or bool(ADDRESS.search(folded))
            or bool(PHONE_IN_TEXT.search(folded)) or bool(_GLUED_DIGITS.search(folded))
            or numberish_whole(s))


def name_key(text: object) -> str:
    return unicodedata.normalize("NFC", str(text).strip()).casefold()


def messenger_handle_key(handle: str) -> str:
    cleaned = "".join(c for c in handle if unicodedata.category(c) != "Cf")
    return " ".join(unicodedata.normalize("NFC", cleaned).split()).casefold()


def addr_key(address: str) -> str:
    return address.translate(_ASCII_LOWER)


def home_of(home: Path | str | None = None, env: Mapping[str, str] | None = None) -> Path:
    if home is not None:
        return Path(home).expanduser()
    e = os.environ if env is None else env
    h = e.get("HOME")
    return Path(h).expanduser() if h else Path.home()


def config_root(
    config_dir: Path | str | None = None,
    *,
    env: Mapping[str, str] | None = None,
    home: Path | str | None = None,
) -> Path:
    if config_dir is not None and str(config_dir):
        return Path(config_dir).expanduser()
    e = os.environ if env is None else env
    v = e.get("REGATTA_CONFIG")
    return Path(v).expanduser() if v else home_of(home, e) / ".config" / "regatta"


def state_root(
    state_dir: Path | str | None = None,
    *,
    env: Mapping[str, str] | None = None,
    home: Path | str | None = None,
) -> Path:
    if state_dir is not None and str(state_dir):
        return Path(state_dir).expanduser()
    e = os.environ if env is None else env
    v = e.get("REGATTA_STATE")
    return Path(v).expanduser() if v else home_of(home, e) / ".local" / "state" / "regatta"


def projects_root(
    projects_dir: Path | str | None = None,
    config_dir: Path | str | None = None,
    home: Path | str | None = None,
    *,
    env: Mapping[str, str] | None = None,
) -> Path:
    if projects_dir is not None:
        return Path(projects_dir).expanduser()
    hm = home_of(home, env)
    cfg = config_root(config_dir, env=env, home=hm) / "regatta" / "projects"
    try:
        lines = [ln.strip() for ln in cfg.read_text(encoding="utf-8-sig").splitlines() if ln.strip()]
    except (OSError, UnicodeDecodeError):
        lines = []
    if lines and not has_ctrl(lines[0]) and os.path.isabs(os.path.expanduser(lines[0])):
        return Path(lines[0]).expanduser()
    return hm / "projects"


def safe_realpath(p: str | Path) -> str | None:
    if has_ctrl(str(p)):
        return None
    try:
        return os.path.realpath(p)
    except (OSError, ValueError):
        return None


def safe_isdir(p: str | Path) -> bool:
    if has_ctrl(str(p)):
        return False
    try:
        return stat.S_ISDIR(os.stat(p).st_mode)
    except (OSError, ValueError):
        return False


def run_git(repo: Path, *args: str, feed: bytes | None = None) -> subprocess.CompletedProcess[bytes] | None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    parent = os.path.dirname(os.path.realpath(repo))
    env["GIT_CEILING_DIRECTORIES"] = parent
    try:
        return subprocess.run(["git", "-C", str(repo), *args], input=feed, capture_output=True, timeout=10, env=env)
    except (OSError, subprocess.SubprocessError):
        return None


def anchor_checkout(
    scope_name: str,
    reg: dict[str, Any] | None,
    projects_dir: Path | str | None = None,
    config_dir: Path | str | None = None,
) -> Path | None:
    top = anchor_path(scope_name, reg, projects_dir=projects_dir, config_dir=config_dir)
    return top if top is not None and safe_isdir(top) else None


def anchor_unreadable(top: Path | None) -> bool:
    """A scope's anchor path that is there but is no folder (a link whose target moved, a file, a
    folder it cannot stat), or that sits under a dangling link: unreadable, never "not on this host"."""
    if top is None:
        return False
    if os.path.lexists(top):
        return not safe_isdir(top)
    return any(os.path.islink(p) and not os.path.exists(p) for p in top.parents)


def anchor_path(
    scope_name: str,
    reg: dict[str, Any] | None,
    projects_dir: Path | str | None = None,
    config_dir: Path | str | None = None,
) -> Path | None:
    """Where a scope's anchor checkout stands, whether or not it is a folder here."""
    scopes = (reg or {}).get("scopes") or {}
    repos = (reg or {}).get("repos") or {}
    sc = scopes.get(scope_name)
    members = common.scope_members(sc, repos) if isinstance(sc, dict) else []
    if not (members and isinstance(members[0], str) and members[0]):
        return None
    key = members[0]
    if has_ctrl(key):
        return None
    if key.startswith("/"):
        top = Path(key)
    elif key not in repos:
        return None
    else:
        top = projects_root(projects_dir, config_dir) / key
    return top



def refuse_shared_anchor(
    scope_name: str,
    anchor: Path,
    reg: dict[str, Any] | None,
    projects_dir: Path | str | None = None,
    config_dir: Path | str | None = None,
) -> None:
    """Refuse a write under `anchor` when another confidential scope's anchor is the same checkout: what one
    scope keeps there would sit in the other's."""
    real = os.path.realpath(anchor)
    for other in sorted(common.confidential_scopes(reg=reg or {})):
        if other == scope_name:
            continue
        a = anchor_checkout(other, reg, projects_dir=projects_dir, config_dir=config_dir)
        if a is not None and os.path.realpath(a) == real:
            raise Refused("refused: the scope's anchor checkout is another confidential scope's too")

def scope_berths(scope_name: str, reg: dict[str, Any] | None) -> tuple[str, ...]:
    scopes = (reg or {}).get("scopes") or {}
    sc = scopes.get(scope_name)
    bs = sc.get("berths") if isinstance(sc, dict) else None
    if not isinstance(bs, list):
        return ()
    return tuple(b.strip().lower() for b in bs if isinstance(b, str) and b.strip())


def on_berth(acct: Mapping[str, Any], reg: dict[str, Any] | None, host: str | None = None) -> bool:
    if acct.get("_file") is None:
        return True
    h = (host if host is not None else common.host_name()).strip().lower()
    return bool(h) and h in scope_berths(str(acct["_file"]), reg)


def is_conf(entry: Mapping[str, Any]) -> bool:
    return entry.get("_file") is not None


def sees(caller: Any, entry: Mapping[str, Any]) -> bool:
    if is_conf(entry):
        return bool(caller.confidential and caller.scope == entry["_file"])
    return True


def entry_tier(entry: Mapping[str, Any]) -> str:
    if is_conf(entry):
        return "own"
    if PUBLIC in entry["scopes"]:
        return PUBLIC
    return ",".join(entry["scopes"])


def find_entry(
    items: Sequence[dict[str, Any]],
    key: str,
    value: str,
    caller: Any,
) -> dict[str, Any] | None:
    hits = [i for i in items if name_key(i.get(key)) == name_key(value) and sees(caller, i)]
    hits.sort(key=lambda i: not is_conf(i))
    return hits[0] if hits else None


def resolve_roots(
    *,
    book: Mapping[str, Any] | None = None,
    config_dir: Path | str | None = None,
    state_dir: Path | str | None = None,
    projects_dir: Path | str | None = None,
    home: Path | str | None = None,
    env: Mapping[str, str] | None = None,
) -> tuple[Path, Path, Path, Path]:
    paths = book.get("_paths") if isinstance(book, Mapping) else None
    e = os.environ if env is None else env
    hm = home_of(home if home is not None else (paths.get("home") if isinstance(paths, Mapping) else None), e)
    cfg = config_root(config_dir if config_dir is not None else (paths.get("config") if isinstance(paths, Mapping) else None), env=e, home=hm)
    st = state_root(state_dir if state_dir is not None else (paths.get("state") if isinstance(paths, Mapping) else None), env=e, home=hm)
    pj_hint = projects_dir if projects_dir is not None else (paths.get("projects") if isinstance(paths, Mapping) else None)
    pj = projects_root(pj_hint, cfg, hm, env=e)
    return hm, cfg, st, pj


# ---------------------------------------------------------------- atomic I/O, locks, git exclude, salt


def ensure_dir_0700(path: Path) -> None:
    if os.path.lexists(path):
        st = os.lstat(path)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            raise Refused("refused: custody dir is not a plain directory")
    missing: list[Path] = []
    cur = path
    while not os.path.lexists(cur):
        missing.append(cur)
        if cur.parent == cur:
            break
        cur = cur.parent
    if os.path.lexists(cur) and not os.path.isdir(cur):
        raise Refused("refused: custody dir ancestor is not a directory")
    for d in reversed(missing):
        d.mkdir(exist_ok=True)
        os.chmod(d, 0o700)
    st = os.lstat(path)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise Refused("refused: custody dir is not a plain directory")
    os.chmod(path, 0o700)


def write_atomic_0600(path: Path, text: str, *, own_dir: bool = True) -> None:
    """Replace `path` atomically with a 0600 file; `own_dir` False leaves a folder comms did not make as it is."""
    if own_dir:
        ensure_dir_0700(path.parent)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", dir=str(path.parent))
    replaced = False
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, path)
        replaced = True
        os.chmod(path, 0o600)
    finally:
        if not replaced:
            with contextlib.suppress(OSError):
                os.unlink(tmp_name)


@contextlib.contextmanager
def file_lock(lock_path: Path) -> Iterator[None]:
    ensure_dir_0700(lock_path.parent)
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        os.fchmod(fd, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def book_in_sight(repo_dir: Path, *, written: bool) -> str | None:
    """Why git would see a scope's book, or what a cut write of it leaves, in the scope's own checkout; None where it would
    not. `written`: comms' lines are in `.git/info/exclude`. Before that, only a rule those lines would not outrank counts.
    A tracked file is not told here."""
    if not os.path.lexists(repo_dir / ".git"):
        return None
    for line, rel in BOOK_KEPT_OUT.items():
        said = run_git(repo_dir, "check-ignore", "-v", "-z", "--stdin", "--no-index", feed=os.fsencode(rel) + b"\0")  # -z: no path comes quoted
        if said is None or said.returncode not in (0, 1):
            return "git does not say whether it would see this scope's book file"
        rule = said.stdout.split(b"\0")  # the last rule that takes the path in: its file (the repo's own is relative), line, pattern, path
        if len(rule) > 3 and not rule[2].startswith(b"!"):
            continue
        source = os.fsdecode(rule[0])
        shown = written or (os.path.basename(source) == ".gitignore" and not os.path.isabs(source))
        if not shown and source.endswith("info/exclude"):  # a line of its own after comms', which is not added twice
            try:
                have = (repo_dir / source).read_text(encoding="utf-8", errors="surrogateescape")
            except OSError:
                have = line
            shown = line in (x.strip() for x in have.splitlines())
        if shown:
            return "a line of this scope's repo, in a .gitignore or .git/info/exclude, puts comms' files back in git's sight: take it out first"
    return None


def ensure_git_exclude(repo_dir: Path, rel_pattern: str, *, example: str = "") -> None:
    """Keep a confidential scope's file or folder out of git via `.git/info/exclude`. With `example`, a path it takes in,
    `rel_pattern` is a pattern; else it is a path as it stands."""
    is_checkout = os.path.lexists(repo_dir / ".git")
    top_r = run_git(repo_dir, "rev-parse", "--path-format=absolute", "--show-toplevel")
    if top_r is None or top_r.returncode != 0:
        if is_checkout:
            raise Refused("refused: git cannot read the scope's checkout")
        return
    probe_rel = (example or rel_pattern).strip("/")
    ig = run_git(repo_dir, "check-ignore", "-q", "--", probe_rel)
    if ig is not None and ig.returncode == 0:
        return
    info_r = run_git(repo_dir, "rev-parse", "--path-format=absolute", "--git-path", "info/exclude")
    if info_r is None or info_r.returncode != 0 or not info_r.stdout.strip():
        raise Refused("refused: could not resolve .git/info/exclude")
    info = Path(info_r.stdout.decode("utf-8", "replace").strip())
    escaped = rel_pattern if example else _REPO_PATH_ESCAPE.sub(r"\\\1", rel_pattern)
    if escaped.endswith(" "):
        escaped = escaped[:-1] + "\\ "
    try:
        have = info.read_text(encoding="utf-8", errors="surrogateescape") if info.exists() else ""  # its other lines as they are
        if escaped in (ln.strip() for ln in have.splitlines()):
            return
        info.parent.mkdir(parents=True, exist_ok=True)
        new_text = have + ("" if not have or have.endswith("\n") else "\n") + escaped + "\n"
        fd, tmp_name = tempfile.mkstemp(prefix=".tmp-exc-", dir=str(info.parent))
        replaced = False
        try:
            with os.fdopen(fd, "w", encoding="utf-8", errors="surrogateescape") as fh:
                fh.write(new_text)
                fh.flush()
            os.replace(tmp_name, info)
            replaced = True
        finally:
            if not replaced:
                with contextlib.suppress(OSError):
                    os.unlink(tmp_name)
    except OSError as e:
        raise Refused("refused: could not update .git/info/exclude (%s)" % (e.strerror or type(e).__name__))


def is_plain_0600(path: Path) -> tuple[bool, str | None]:
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False, None
    except OSError as e:
        return False, e.strerror or type(e).__name__
    if stat.S_ISLNK(st.st_mode):
        return False, "is a link, not a plain file"
    if not stat.S_ISREG(st.st_mode):
        return False, "is not a plain file"
    if st.st_nlink > 1:
        return False, "has more than one hard link"
    if (stat.S_IMODE(st.st_mode) & 0o077) != 0:
        return False, "mode %04o is looser than 0600" % stat.S_IMODE(st.st_mode)
    return True, None


def is_dir_0700(path: Path) -> tuple[bool, str | None]:
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return False, None
    except OSError as e:
        return False, e.strerror or type(e).__name__
    if stat.S_ISLNK(st.st_mode):
        return False, "is a link, not a plain directory"
    if not stat.S_ISDIR(st.st_mode):
        return False, "is not a directory"
    if (stat.S_IMODE(st.st_mode) & 0o077) != 0:
        return False, "mode %04o is looser than 0700" % stat.S_IMODE(st.st_mode)
    return True, None


def read_salt(
    state_dir: Path | str | None = None,
    *,
    env: Mapping[str, str] | None = None,
    home: Path | str | None = None,
) -> bytes | None:
    st = state_root(state_dir, env=env, home=home)
    p = st / SALT_REL
    ok, err = is_plain_0600(p)
    if not ok:
        if err is not None:
            raise Refused("refused: comms/salt %s" % err)
        return None
    try:
        data = bytes.fromhex(p.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        raise Refused("refused: comms/salt does not read")
    if len(data) < 16:
        raise Refused("refused: comms/salt is too short")
    return data


def ensure_salt(
    state_dir: Path | str | None = None,
    *,
    env: Mapping[str, str] | None = None,
    home: Path | str | None = None,
) -> bytes:
    st = state_root(state_dir, env=env, home=home)
    p = st / SALT_REL
    with file_lock(st / "comms" / ".salt.lock"):
        existing = read_salt(st, env=env, home=home)
        if existing is not None:
            return existing
        raw_bytes = secrets.token_bytes(32)
        write_atomic_0600(p, raw_bytes.hex() + "\n")
        return raw_bytes


def hmac_hex(salt: bytes, msg: str) -> str:
    return hmac.new(salt, msg.encode("utf-8"), hashlib.sha256).hexdigest()


def account_key(
    acct: Mapping[str, Any],
    *,
    state_dir: Path | str | None = None,
    create: bool = False,
    env: Mapping[str, str] | None = None,
    home: Path | str | None = None,
) -> str | None:
    salt = ensure_salt(state_dir, env=env, home=home) if create else read_salt(state_dir, env=env, home=home)
    if salt is None:
        return None
    prefix = "shared" if acct.get("_file") is None else str(acct["_file"])
    return hmac_hex(salt, "%s/%s" % (prefix, acct["id"]))[:16]


def proposal_bucket_key(scope_name: str | None, *, state_dir: Path, create: bool) -> str | None:
    salt = ensure_salt(state_dir) if create else read_salt(state_dir)
    if salt is None:
        return None
    label = "propose/shared" if scope_name is None else "propose/%s" % scope_name
    return hmac_hex(salt, label)[:16]


def account_paths(
    acct: Mapping[str, Any],
    *,
    book: Mapping[str, Any] | None = None,
    reg: dict[str, Any] | None = None,
    config_dir: Path | str | None = None,
    state_dir: Path | str | None = None,
    projects_dir: Path | str | None = None,
    home: Path | str | None = None,
    env: Mapping[str, str] | None = None,
    create: bool = False,
) -> dict[str, Any]:
    hm, cfg, st, pj = resolve_roots(
        book=book, config_dir=config_dir, state_dir=state_dir, projects_dir=projects_dir, home=home, env=env,
    )
    key = account_key(acct, state_dir=st, create=create, env=env, home=hm)
    rig_dir_name = RIG_DIR.get(str(acct.get("rig")), "%s-rig" % acct.get("rig"))
    file_scope = acct.get("_file")
    if file_scope is None:
        return {
            "key": key,
            "is_conf": False,
            "anchor": None,
            "rig_config_dir": (cfg / rig_dir_name / key) if key else None,
            "rig_state_dir": (st / rig_dir_name / key) if key else None,
            "comms_state_dir": (st / "comms" / key) if key else None,
        }
    eff_reg = reg if reg is not None else (book.get("raw_reg") if isinstance(book, Mapping) else None)
    anchor = anchor_checkout(str(file_scope), eff_reg, projects_dir=pj, config_dir=cfg)
    if anchor is None:
        raise Refused("refused: the scope's anchor checkout is not on this host")
    base = anchor / COMMS_STATE_REL
    if create:
        refuse_shared_anchor(str(file_scope), anchor, eff_reg, projects_dir=pj, config_dir=cfg)
        ensure_git_exclude(anchor, "/.regatta/comms-state/")
        ensure_dir_0700(anchor / ".regatta")
        ensure_dir_0700(base)
        for sub in (base / rig_dir_name, base / "comms"):
            if os.path.lexists(sub):
                ensure_dir_0700(sub)
    return {
        "key": key,
        "is_conf": True,
        "anchor": anchor,
        "rig_config_dir": (base / rig_dir_name / key) if key else None,
        "rig_state_dir": (base / rig_dir_name / key) if key else None,
        "comms_state_dir": (base / "comms" / key) if key else None,
    }


def refuse_unmakeable(acct: Mapping[str, Any], book: Mapping[str, Any]) -> None:
    """Refuse, making nothing, where the folders above the account's ledger could not be made or taken as plain ones."""
    paths = account_paths(acct, book=book)
    folders = [resolve_roots(book=book)[2] / "comms", paths["comms_state_dir"]]
    if paths["is_conf"]:
        base = paths["anchor"] / COMMS_STATE_REL
        folders += [base.parent, base, base / "comms", base / RIG_DIR.get(str(acct.get("rig")), "%s-rig" % acct.get("rig"))]
    for d in filter(None, folders):
        if os.path.islink(d) or (os.path.lexists(d) and not os.path.isdir(d)):
            raise Refused("refused: custody dir is not a plain directory")
        up = d
        while not os.path.lexists(up):
            up = up.parent
        if not os.path.isdir(up):
            raise Refused("refused: custody dir ancestor is not a directory")
        if up not in folders and not os.access(up, os.W_OK | os.X_OK):  # one of ours gets its mode back
            raise Refused("refused: custody dir cannot be made: the folder above it is not writable")


def _token_send_permission(acct: Mapping[str, Any], rig_state_dir: Path | None) -> bool:
    if rig_state_dir is None:
        return False
    tok_path = rig_state_dir / "token.json"
    ok, _ = is_plain_0600(tok_path)
    if not ok:
        return False
    try:
        tok = json.loads(tok_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return False
    if not isinstance(tok, dict):
        return False
    thost = tok.get("host")
    if isinstance(thost, str) and thost.strip():
        if thost.strip().lower() != common.host_name().strip().lower():
            return False
    scopes = tok.get("scopes")
    if not isinstance(scopes, list):
        return False
    rig = acct.get("rig")
    if rig == "gmail":
        return any(s in ("gmail.compose", "https://www.googleapis.com/auth/gmail.compose") for s in scopes)
    if rig == "outlook":
        return any(s in ("Mail.Send", "https://graph.microsoft.com/Mail.Send") for s in scopes)
    return False


def parse_iso_utc(raw: object) -> dt.datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    s = raw.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(s)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def format_iso_utc(when: dt.datetime | None = None) -> str:
    if when is not None and when.tzinfo is None:
        # astimezone would read it as local time, while parse_iso_utc reads a naive string as UTC.
        raise Refused("refused: a time without a time zone")
    t = (when or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    return t.replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_jsonl(path: Path) -> tuple[list[dict[str, Any]], bool]:
    ok, err = is_plain_0600(path)
    if not ok:
        return [], err is None
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return [], False
    rows: list[dict[str, Any]] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            return [], False
        if not isinstance(obj, dict):
            return [], False
        rows.append(obj)
    return rows, True


def read_sends_today_for_dir(cdir: Path | None, now: dt.datetime | None = None) -> tuple[int | None, bool]:
    if cdir is None:
        return 0, True
    rows, ok = read_jsonl(cdir / "sends.jsonl")
    n = count_sends(rows, now) if ok else None
    return n, n is not None


def count_sends(rows: Sequence[Mapping[str, Any]], now: dt.datetime | None = None) -> int | None:
    """The rows today's cap counts, or None where one of them has no time that reads."""
    today = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc).date()
    n = 0
    for r in rows:
        if r.get("road") != "auto" or r.get("attended") is True or r.get("exit") not in (0, 3):
            continue
        ts = parse_iso_utc(r.get("ts"))
        if ts is None:
            return None
        if ts.date() == today:
            n += 1
    return n


def _stamp(ts: dt.datetime | str | None) -> str:
    """A ledger row's time: a given string must read, or one bad row would turn the account's count unreadable."""
    if isinstance(ts, str):
        if parse_iso_utc(ts) is None:
            raise Refused("refused: the time stamp does not read")
        return ts
    return format_iso_utc(ts)


def state_key(acct: Mapping[str, Any]) -> str:
    """The key of an account in the book's disk-state maps: its file's scope and its id.

    Two confidential scopes may each hold an account of the same id; a bare id would make them
    share one send permission and one daily count.
    """
    return "%s/%s" % (acct.get("_file") or "", acct["id"])


def load_disk_state(
    book: Mapping[str, Any],
    *,
    cfg: Path,
    st_dir: Path,
    pj: Path,
    hm: Path,
    reg: dict[str, Any] | None,
) -> dict[str, Any]:
    perm: dict[str, bool] = {}
    sends_today_map: dict[str, int | None] = {}
    sends_errors: set[str] = set()
    try:
        salt = read_salt(st_dir, home=hm)
    except Refused:
        for a in book["accounts"]:
            sends_errors.add(state_key(a))
            if CHANNEL[a["rig"]] == MAIL:
                perm[state_key(a)] = False
        return {"send_permission": perm, "sends_today": sends_today_map, "sends_errors": sends_errors}
    for a in book["accounts"]:
        aid = state_key(a)
        if salt is None:
            if CHANNEL[a["rig"]] == MAIL:
                perm[aid] = False
            sends_today_map[aid] = 0
            continue
        try:
            paths = account_paths(a, book=book, reg=reg, config_dir=cfg, state_dir=st_dir,
                                  projects_dir=pj, home=hm, create=False)
        except Refused:
            if CHANNEL[a["rig"]] == MAIL:
                perm[aid] = False
            sends_errors.add(aid)
            continue
        if CHANNEL[a["rig"]] == MAIL:
            perm[aid] = _token_send_permission(a, paths["rig_state_dir"])
        cnt, ok = read_sends_today_for_dir(paths["comms_state_dir"])
        if not ok:
            sends_errors.add(aid)
        else:
            sends_today_map[aid] = cnt
    return {"send_permission": perm, "sends_today": sends_today_map, "sends_errors": sends_errors}


# ---------------------------------------------------------------- hashes, send log and draft ledger


def hash_recipients(
    to_addrs: Sequence[str],
    cc_addrs: Sequence[str] = (),
    bcc_addrs: Sequence[str] = (),
    *,
    state_dir: Path | str | None = None,
    create: bool = True,
    home: Path | str | None = None,
    env: Mapping[str, str] | None = None,
) -> str:
    salt = ensure_salt(state_dir, env=env, home=home) if create else read_salt(state_dir, env=env, home=home)
    if salt is None:
        raise Refused("refused: comms/salt is missing")
    payload = [
        sorted(addr_key(a.strip()) for a in to_addrs if isinstance(a, str) and a.strip()),
        sorted(addr_key(a.strip()) for a in cc_addrs if isinstance(a, str) and a.strip()),
        sorted(addr_key(a.strip()) for a in bcc_addrs if isinstance(a, str) and a.strip()),
    ]
    return hmac_hex(salt, json.dumps(payload, separators=(",", ":")))


def hash_text(
    text: str,
    subject: str = "",
    *,
    state_dir: Path | str | None = None,
    create: bool = True,
    home: Path | str | None = None,
    env: Mapping[str, str] | None = None,
) -> str:
    salt = ensure_salt(state_dir, env=env, home=home) if create else read_salt(state_dir, env=env, home=home)
    if salt is None:
        raise Refused("refused: comms/salt is missing")
    payload = [subject.replace("\r\n", "\n"), text.replace("\r\n", "\n")]
    return hmac_hex(salt, json.dumps(payload, separators=(",", ":"), ensure_ascii=False))


def _account_comms_dir(
    acct: Mapping[str, Any],
    *,
    book: Mapping[str, Any] | None = None,
    reg: dict[str, Any] | None = None,
    config_dir: Path | str | None = None,
    state_dir: Path | str | None = None,
    projects_dir: Path | str | None = None,
    home: Path | str | None = None,
    env: Mapping[str, str] | None = None,
    create: bool = False,
) -> Path | None:
    return account_paths(
        acct, book=book, reg=reg, config_dir=config_dir, state_dir=state_dir,
        projects_dir=projects_dir, home=home, env=env, create=create,
    )["comms_state_dir"]


@contextlib.contextmanager
def sends_rows(cdir: Path) -> Iterator[list[dict[str, Any]]]:
    """The send ledger's rows under its lock, written back as the block leaves them unless it raises."""
    p = cdir / "sends.jsonl"
    with file_lock(cdir / ".sends.lock"):
        rows, ok = read_jsonl(p)
        if not ok:
            raise Refused("refused: sends.jsonl does not read cleanly")
        yield rows
        write_atomic_0600(p, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def settle_send(ledger: Path | str, row: Mapping[str, Any], *, exit_code: int, seconds: float = 0.0) -> None:
    """Settle the row `commslib.reserve_send` wrote: 0 for a send proved, 2 for one refused, whose place is free again.
    A send with no proof either way is never settled: its row stays at 3 and counts. Two equal rows are two sends of one
    second, alike in all the count reads, so either may be the one settled."""
    if exit_code not in (0, 2):
        raise ValueError("a send settles to 0 or 2")
    with sends_rows(Path(ledger)) as rows:
        if row not in rows:
            raise Refused("refused: the send's row is not in the ledger")
        rows[rows.index(row)] = {**row, "exit": exit_code, "seconds": round(float(seconds), 3)}


def log_send(
    acct: Mapping[str, Any],
    *,
    verb: str,
    road: str,
    exit_code: int,
    seconds: float = 0.0,
    caller: Any = None,
    message_id: str | None = None,
    cost_usd: float | None = None,
    confirm_recipient: bool = False,
    ts: dt.datetime | str | None = None,
    book: Mapping[str, Any] | None = None,
    reg: dict[str, Any] | None = None,
    config_dir: Path | str | None = None,
    state_dir: Path | str | None = None,
    projects_dir: Path | str | None = None,
    home: Path | str | None = None,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    cdir = _account_comms_dir(
        acct, book=book, reg=reg, config_dir=config_dir, state_dir=state_dir,
        projects_dir=projects_dir, home=home, env=env, create=True,
    )
    assert cdir is not None
    row = send_row(verb=verb, road=road, exit_code=exit_code, seconds=seconds, caller=caller, message_id=message_id,
                   cost_usd=cost_usd, confirm_recipient=confirm_recipient, ts=ts)
    with sends_rows(cdir) as rows:
        rows.append(row)
    return row


def send_row(
    *,
    verb: str,
    road: str,
    exit_code: int,
    seconds: float = 0.0,
    caller: Any = None,
    message_id: str | None = None,
    cost_usd: float | None = None,
    confirm_recipient: bool = False,
    ts: dt.datetime | str | None = None,
) -> dict[str, Any]:
    """One row of the send ledger."""
    ts_str = _stamp(ts)
    raw_kind = getattr(caller, "kind", None)
    if isinstance(raw_kind, str) and raw_kind:
        c_kind = raw_kind
    else:
        c_kind = str(caller).partition(":")[0] if caller else "open"
    c_kind = c_kind or "open"
    att = bool(getattr(caller, "attended", False))
    return {
        "v": 1,
        "ts": ts_str,
        "verb": str(verb),
        "road": str(road),
        "exit": int(exit_code),
        "seconds": round(float(seconds), 3),
        "caller": c_kind,
        "attended": att,
        "message_id": str(message_id) if message_id is not None else None,
        "cost_usd": float(cost_usd) if cost_usd is not None else None,
        "confirm_recipient": bool(confirm_recipient),
    }


def sent_message_ids(
    acct: Mapping[str, Any],
    *,
    book: Mapping[str, Any] | None = None,
    reg: dict[str, Any] | None = None,
    config_dir: Path | str | None = None,
    state_dir: Path | str | None = None,
    projects_dir: Path | str | None = None,
    home: Path | str | None = None,
    env: Mapping[str, str] | None = None,
) -> set[str]:
    cdir = _account_comms_dir(
        acct, book=book, reg=reg, config_dir=config_dir, state_dir=state_dir,
        projects_dir=projects_dir, home=home, env=env, create=False,
    )
    if cdir is None:
        return set()
    rows, ok = read_jsonl(cdir / "sends.jsonl")
    if not ok:
        raise Refused("refused: sends.jsonl does not read cleanly")
    return {str(r["message_id"]) for r in rows if isinstance(r.get("message_id"), str) and r["message_id"]}


def sends_today_count(
    acct: Mapping[str, Any],
    *,
    now: dt.datetime | None = None,
    book: Mapping[str, Any] | None = None,
    reg: dict[str, Any] | None = None,
    config_dir: Path | str | None = None,
    state_dir: Path | str | None = None,
    projects_dir: Path | str | None = None,
    home: Path | str | None = None,
    env: Mapping[str, str] | None = None,
) -> int | None:
    cdir = _account_comms_dir(
        acct, book=book, reg=reg, config_dir=config_dir, state_dir=state_dir,
        projects_dir=projects_dir, home=home, env=env, create=False,
    )
    cnt, ok = read_sends_today_for_dir(cdir, now=now)
    return cnt if ok else None


def _write_drafts_rows(cdir: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    write_atomic_0600(cdir / "drafts.jsonl", "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))


def list_drafts(
    acct: Mapping[str, Any],
    *,
    status: str | None = "waiting",
    book: Mapping[str, Any] | None = None,
    reg: dict[str, Any] | None = None,
    config_dir: Path | str | None = None,
    state_dir: Path | str | None = None,
    projects_dir: Path | str | None = None,
    home: Path | str | None = None,
    env: Mapping[str, str] | None = None,
) -> list[dict[str, Any]]:
    cdir = _account_comms_dir(
        acct, book=book, reg=reg, config_dir=config_dir, state_dir=state_dir,
        projects_dir=projects_dir, home=home, env=env, create=False,
    )
    if cdir is None:
        return []
    rows, ok = read_jsonl(cdir / "drafts.jsonl")
    if not ok:
        raise Refused("refused: drafts.jsonl does not read cleanly")
    return rows if status is None else [r for r in rows if r.get("status") == status]


def _proposals_in_dir(pdir: Path) -> tuple[list[dict[str, Any]], bool]:
    p = pdir / "proposals.json"
    ok, err = is_plain_0600(p)
    if not ok:
        return [], err is None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return [], False
    if not isinstance(data, dict) or data.get("v") != 1 or not isinstance(data.get("proposals"), list):
        return [], False
    out = [x for x in data["proposals"] if isinstance(x, dict)]
    return out, len(out) == len(data["proposals"])


def _proposal_waits(row: Mapping[str, Any]) -> bool:
    """Whether a proposal still waits for the owner: one for iMessage, recorded before `accept` refused them, does not."""
    return row.get("status") == "waiting" and row.get("channel") != CHANNEL["imessage"]


def _refresh_card_locked(cdir: Path, acct: Mapping[str, Any], *, cur: dt.datetime) -> dict[str, Any]:
    d_rows, d_ok = read_jsonl(cdir / "drafts.jsonl")
    if not d_ok:
        raise Refused("refused: drafts.jsonl does not read cleanly")
    waiting_drafts = [r for r in d_rows if r.get("status") == "waiting"]
    p_rows, p_ok = _proposals_in_dir(cdir)
    if not p_ok:
        raise Refused("refused: proposals.json does not read cleanly")
    waiting_props = [r for r in p_rows if _proposal_waits(r)]
    valid_times = [t for t in (parse_iso_utc(r.get("created_at")) for r in waiting_drafts) if t is not None]
    oldest = min(valid_times) if valid_times else None
    card = {
        "v": 1,
        "account": str(acct["id"]),
        "waiting_drafts": len(waiting_drafts),
        "oldest_draft_at": format_iso_utc(oldest) if oldest else None,
        "oldest_draft_age_s": max(0, int((cur - oldest).total_seconds())) if oldest else None,
        "waiting_proposals": len(waiting_props),
        "updated_at": format_iso_utc(cur),
    }
    write_atomic_0600(cdir / "card.json", json.dumps(card, indent=2, ensure_ascii=False) + "\n")
    return card


def _read_card_summary(acct: Mapping[str, Any], book: Mapping[str, Any]) -> dict[str, Any] | None:
    _hm, _cfg, state, _pj = resolve_roots(book=book)
    # The salt is under this managed parent too: validate it before account_paths reads it.
    ok_root, root_err = is_dir_0700(state / "comms")
    if not ok_root:
        if root_err is None:
            return None
        raise Refused("refused: draft card directory custody")
    paths = account_paths(acct, book=book, create=False)
    cdir = paths["comms_state_dir"]
    if cdir is None:
        return None
    anchor = paths["anchor"]
    parents = [anchor / ".regatta", anchor / COMMS_STATE_REL, cdir.parent] if anchor is not None else []
    for parent in [*parents, cdir]:
        ok_dir, dir_err = is_dir_0700(parent)
        if not ok_dir:
            if dir_err is None:
                return None
            raise Refused("refused: draft card directory custody")
    path = cdir / "card.json"
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    except OSError:
        raise Refused("refused: draft card does not read")
    try:
        with os.fdopen(fd, "r", encoding="utf-8") as fh:
            st = os.fstat(fh.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_mode & 0o077 or st.st_size > 16384:
                raise Refused("refused: draft card custody")
            data = json.loads(fh.read(16385))
    except (OSError, UnicodeError, ValueError):
        raise Refused("refused: draft card does not read")
    if (not isinstance(data, dict) or type(data.get("v")) is not int or data["v"] != 1
            or data.get("account") != acct["id"] or type(data.get("waiting_drafts")) is not int
            or data["waiting_drafts"] < 0 or type(data.get("waiting_proposals")) is not int
            or data["waiting_proposals"] < 0 or parse_iso_utc(data.get("updated_at")) is None):
        raise Refused("refused: draft card shape")
    # Project only checked fields: a future producer's text, addresses or provider refs never ride along.
    return {"account": str(acct["id"]), "rig": str(acct["rig"]), "scope": acct.get("_file"),
            "anchor": str(paths["anchor"]) if paths["anchor"] is not None else None,
            "waiting": data["waiting_drafts"], "waiting_proposals": data["waiting_proposals"],
            "updated_at": format_iso_utc(parse_iso_utc(data["updated_at"]))}


def card_summaries(book: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Local board input, including confidential identities that Helm must guard before export.

    Reads card.json only, never refreshes it or reads drafts, proposals, refs or tokens. No files are created.
    """
    if book.get("torn_registry") or book.get("shared_error") or book.get("scope_errors"):
        raise Refused("refused: draft card book does not read")
    rows = []
    for acct in book["accounts"]:
        if acct["rig"] not in ("gmail", "outlook") or not on_berth(acct, book.get("raw_reg")):
            continue
        if acct.get("_file") in (book.get("scope_custody") or {}):
            raise Refused("refused: draft card book custody")
        row = _read_card_summary(acct, book)
        if row and (row["waiting"] or row["waiting_proposals"]):
            rows.append(row)
    return rows


def refresh_card(
    acct: Mapping[str, Any],
    *,
    now: dt.datetime | None = None,
    book: Mapping[str, Any] | None = None,
    reg: dict[str, Any] | None = None,
    config_dir: Path | str | None = None,
    state_dir: Path | str | None = None,
    projects_dir: Path | str | None = None,
    home: Path | str | None = None,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    cur = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    cdir = _account_comms_dir(
        acct, book=book, reg=reg, config_dir=config_dir, state_dir=state_dir,
        projects_dir=projects_dir, home=home, env=env, create=True,
    )
    assert cdir is not None
    with file_lock(cdir / ".card.lock"):
        return _refresh_card_locked(cdir, acct, cur=cur)


def record_draft(
    acct: Mapping[str, Any],
    *,
    provider_id: str,
    to_names: Sequence[str],
    recipients_addrs: Sequence[str],
    text: str,
    subject: str = "",
    thread_id: str | None = None,
    unknown_sender: bool = False,
    created_at: dt.datetime | str | None = None,
    book: Mapping[str, Any] | None = None,
    reg: dict[str, Any] | None = None,
    config_dir: Path | str | None = None,
    state_dir: Path | str | None = None,
    projects_dir: Path | str | None = None,
    home: Path | str | None = None,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    _hm, _cfg, st_dir, _pj = resolve_roots(
        book=book, config_dir=config_dir, state_dir=state_dir, projects_dir=projects_dir, home=home, env=env,
    )
    cdir = _account_comms_dir(
        acct, book=book, reg=reg, config_dir=config_dir, state_dir=st_dir,
        projects_dir=projects_dir, home=home, env=env, create=True,
    )
    assert cdir is not None
    r_hash = hash_recipients(recipients_addrs, (), (), state_dir=st_dir, create=True, home=home, env=env)
    t_hash = hash_text(text, subject, state_dir=st_dir, create=True, home=home, env=env)
    ts_str = _stamp(created_at)
    with file_lock(cdir / ".card.lock"), file_lock(cdir / ".drafts.lock"):
        rows, ok = read_jsonl(cdir / "drafts.jsonl")
        if not ok:
            raise Refused("refused: drafts.jsonl does not read cleanly")
        next_n = max((int(r.get("n", 0)) for r in rows if isinstance(r.get("n"), int)), default=0) + 1
        row: dict[str, Any] = {
            "v": 1,
            "n": next_n,
            "account": str(acct["id"]),
            "provider_id": str(provider_id),
            "thread_id": str(thread_id) if thread_id is not None else None,
            "created_at": ts_str,
            "recipients_hash": r_hash,
            "text_hash": t_hash,
            "to": [] if unknown_sender else [str(n) for n in to_names],
            "unknown_sender": bool(unknown_sender),
            "status": "waiting",
        }
        rows.append(row)
        _write_drafts_rows(cdir, rows)
        _refresh_card_locked(cdir, acct, cur=dt.datetime.now(dt.timezone.utc))
    return row


def update_draft_status(
    acct: Mapping[str, Any],
    n: int,
    status: str,
    *,
    book: Mapping[str, Any] | None = None,
    reg: dict[str, Any] | None = None,
    config_dir: Path | str | None = None,
    state_dir: Path | str | None = None,
    projects_dir: Path | str | None = None,
    home: Path | str | None = None,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any] | None:
    cdir = _account_comms_dir(
        acct, book=book, reg=reg, config_dir=config_dir, state_dir=state_dir,
        projects_dir=projects_dir, home=home, env=env, create=False,
    )
    if cdir is None or not (cdir / "drafts.jsonl").exists():
        return None
    updated: dict[str, Any] | None = None
    with file_lock(cdir / ".card.lock"), file_lock(cdir / ".drafts.lock"):
        rows, ok = read_jsonl(cdir / "drafts.jsonl")
        if not ok:
            raise Refused("refused: drafts.jsonl does not read cleanly")
        for r in rows:
            if r.get("n") == n:
                r["status"] = status
                updated = dict(r)
                break
        if updated is not None:
            _write_drafts_rows(cdir, rows)
            _refresh_card_locked(cdir, acct, cur=dt.datetime.now(dt.timezone.utc))
    return updated


def format_age(seconds: int | None) -> str:
    if seconds is None:
        return "-"
    if seconds < 60:
        return "%ds" % seconds
    if seconds < 3600:
        return "%dm" % (seconds // 60)
    if seconds < 86400:
        return "%dh" % (seconds // 3600)
    return "%dd" % (seconds // 86400)


def drafts_summary(
    book: Mapping[str, Any],
    caller: Any,
    *,
    now: dt.datetime | None = None,
) -> list[dict[str, Any]]:
    cur = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    out: list[dict[str, Any]] = []
    for a in book["accounts"]:
        if not sees(caller, a):
            continue
        rows = list_drafts(a, status="waiting", book=book)
        valid = [t for t in (parse_iso_utc(r.get("created_at")) for r in rows) if t is not None]
        oldest = min(valid) if valid else None
        age_s = max(0, int((cur - oldest).total_seconds())) if oldest else None
        out.append({
            "account": str(a["id"]),
            "rig": str(a["rig"]),
            "tier": entry_tier(a),
            "waiting": len(rows),
            "oldest_age_s": age_s,
            "oldest_age": format_age(age_s),
        })
    return out


def sends_report(
    book: Mapping[str, Any],
    caller: Any,
    *,
    days: int = 7,
    now: dt.datetime | None = None,
) -> list[dict[str, Any]]:
    if isinstance(days, bool) or not isinstance(days, int) or days < 1 or days > MAX_REPORT_DAYS:
        raise Refused("refused: --days must be 1 to %d" % MAX_REPORT_DAYS)
    cur = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    cutoff = cur - dt.timedelta(days=days)
    out: list[dict[str, Any]] = []
    for a in book["accounts"]:
        if not sees(caller, a):
            continue
        cdir = _account_comms_dir(a, book=book, create=False)
        rows: list[dict[str, Any]] = []
        if cdir is not None:
            rows, ok = read_jsonl(cdir / "sends.jsonl")
            if not ok:
                raise Refused("refused: sends.jsonl does not read cleanly")
        out.append(_tally_send_rows(a, rows, cutoff))
    return out


def _tally_send_rows(a: Mapping[str, Any], rows: Sequence[Mapping[str, Any]], cutoff: dt.datetime) -> dict[str, Any]:
    tried = sent = drafted = refused = not_proved = attended_draft = reply_calls = confirm_auto = 0
    cost = 0.0
    for r in rows:
        ts = parse_iso_utc(r.get("ts"))
        if ts is None or ts < cutoff:
            continue
        if r.get("verb") == "reply-call" or r.get("road") == "reply-call":
            reply_calls += 1
            cval = r.get("cost_usd")
            if isinstance(cval, (int, float)) and not isinstance(cval, bool):
                cost += float(cval)
            continue
        tried += 1
        road, rc = r.get("road"), r.get("exit")
        if road == "auto" and rc == 0:
            sent += 1
            confirm_auto += int(bool(r.get("confirm_recipient")))
        elif road in ("confirm", "self") and rc == 0:
            sent += 1  # a messenger's send on the owner's word, or to the owner
        elif road == "attended-draft" and rc == 0:
            attended_draft += 1
        elif rc == 2:
            refused += 1
        elif rc == 3:
            not_proved += 1
            if road == "auto" and r.get("confirm_recipient"):
                confirm_auto += 1
        elif road == "draft" or rc == 4:
            drafted += 1
    return {
        "account": str(a["id"]),
        "rig": str(a["rig"]),
        "tier": entry_tier(a),
        "tried": tried,
        "sent": sent,
        "drafted": drafted,
        "refused": refused,
        "not_proved": not_proved,
        "attended_draft": attended_draft,
        "confirm_auto": confirm_auto,
        "reply_calls": reply_calls,
        "cost_usd": round(cost, 6),
    }


# ---------------------------------------------------------------- proposals and contact mutations


def _proposal_dir_for_caller(
    book: Mapping[str, Any],
    caller: Any,
    *,
    account_id: str | None = None,
    channel: str | None = None,
    create: bool = False,
) -> tuple[Path | None, dict[str, Any] | None]:
    if account_id:
        acct = find_entry(book["accounts"], "id", account_id, caller)
        if acct is None:
            raise Refused("no such account")
        if caller.kind == "mixed" or (caller.confidential and not is_conf(acct)):
            raise Refused("read only")
        if channel and CHANNEL[acct["rig"]] != channel:
            raise Refused("refused: account %s is %s, not %s" % (acct["id"], CHANNEL[acct["rig"]], channel))
        return _account_comms_dir(acct, book=book, create=create), acct
    _hm, cfg, st_dir, pj = resolve_roots(book=book)
    if caller.confidential and caller.scope:
        anchor = anchor_checkout(caller.scope, book.get("raw_reg"), projects_dir=pj, config_dir=cfg)
        if anchor is None:
            raise Refused("refused: the scope's anchor checkout is not on this host")
        bkey = proposal_bucket_key(caller.scope, state_dir=st_dir, create=create)
        if bkey is None:
            return None, None
        base = anchor / COMMS_STATE_REL
        if create:
            refuse_shared_anchor(caller.scope, anchor, book.get("raw_reg"), projects_dir=pj, config_dir=cfg)
            ensure_git_exclude(anchor, "/.regatta/comms-state/")
            ensure_dir_0700(anchor / ".regatta")
            ensure_dir_0700(base)
            if os.path.lexists(base / "comms"):
                ensure_dir_0700(base / "comms")
        return base / "comms" / bkey, None
    bkey = proposal_bucket_key(None, state_dir=st_dir, create=create)
    if bkey is None:
        return None, None
    return st_dir / "comms" / bkey, None


def _resolve_target_scopes(
    book: Mapping[str, Any],
    caller: Any,
    scope_arg: str | None,
) -> tuple[list[str], str | None]:
    if caller.kind == "mixed":
        raise Refused("read only")
    if caller.confidential:
        if scope_arg and scope_arg not in ("own", caller.scope):
            raise Refused("read only")
        assert caller.scope is not None
        return [caller.scope], caller.scope
    if scope_arg is None or scope_arg == PUBLIC:
        return [PUBLIC], None
    if scope_arg == "own":
        if len(caller.scopes) == 1:
            return [caller.scopes[0]], None
        if not caller.scopes:
            raise Refused("refused: an open caller outside a repo has no own scope")
        raise Refused("refused: caller spans multiple open scopes; pass --scope NAME")
    if scope_arg in book["reg"]["open"]:
        return [scope_arg], None
    if scope_arg in book["reg"]["confidential"]:
        raise Refused("read only")
    raise Refused("refused: unknown scope `%s`" % safe_word(scope_arg))


def validate_contact_name(name: str) -> str:
    if not isinstance(name, str) or _BIDI.search(name) or bad_label_text(name):
        raise Refused("refused: invalid contact name")
    return name.strip()


def refuse_typed_imessage(channel: str) -> None:
    """An iMessage contact holds a chat's key, which imessage-rig makes from its store: no typed name enters as one."""
    if channel == CHANNEL["imessage"]:
        raise Refused("refused: an iMessage chat is listed with `imessage-rig allow`, never by a typed name")


def _validate_contact_input(name: str, channel: str, handle: str, kind: str = "person") -> tuple[str, str]:
    clean_name = validate_contact_name(name)
    if channel not in CHANNELS:
        raise Refused("refused: unknown channel `%s`" % safe_word(channel))
    if kind not in ("person", "group"):
        raise Refused("refused: unknown kind `%s`" % safe_word(kind))
    if kind == "group":
        if channel == MAIL or not isinstance(handle, str) or not GROUP.fullmatch(handle):
            raise Refused("refused: a group takes a messenger's `group:` handle")
        return clean_name, handle
    if not isinstance(handle, str) or not handle.strip():
        raise Refused("refused: invalid handle")
    clean_handle = handle.strip()
    if channel == MAIL:
        if has_ctrl(handle):
            raise Refused("refused: invalid handle")
        if not ADDRESS.fullmatch(clean_handle):
            raise Refused("refused: invalid mail address")
    elif has_label_ctrl(handle) or bad_label_text(clean_handle) or GROUP.fullmatch(clean_handle):
        raise Refused("refused: invalid messenger handle")
    return clean_name, clean_handle


def record_proposal(
    book: Mapping[str, Any],
    caller: Any,
    *,
    name: str,
    channel: str,
    handle: str,
    display: str = "",
    account_id: str | None = None,
    scope: str | None = None,
    created_at: dt.datetime | str | None = None,
    kind: str = "person",
) -> dict[str, Any]:
    """A contact the owner may accept at a terminal. `kind="group"` is a rig's alone, in process: its handle is
    the group id's digest, which no command line types, and only an attended caller proposes one. Proposing
    the same group again under the same name returns the waiting row."""
    if caller.kind == "mixed":
        raise Refused("read only")
    refuse_typed_imessage(channel)
    if kind == "group" and not caller.attended:
        raise Refused("refused: unattended: a group is proposed on the owner's word")
    clean_name, clean_handle = _validate_contact_input(name, channel, handle, kind)
    scopes, _ = _resolve_target_scopes(book, caller, scope)
    # R10: a confidential scope's state is kept on its berths only, so its proposals are too.
    if account_id:
        a0 = find_entry(book["accounts"], "id", account_id, caller)
        held_by = a0.get("_file") if a0 is not None else None
    else:
        held_by = caller.scope if caller.confidential else None
    if held_by is not None and not on_berth({"_file": held_by}, book.get("raw_reg")):
        raise Refused("refused: this host is no berth of the account's scope")
    pdir, acct = _proposal_dir_for_caller(book, caller, account_id=account_id, channel=channel, create=True)
    assert pdir is not None
    file_scope = acct.get("_file") if acct is not None else (caller.scope if caller.confidential else None)
    disp_raw = safe_word(display or clean_name)[:40] or clean_name[:40]
    dom = clean_handle.rsplit("@", 1)[1].lower() if channel == MAIL else ""
    ts_str = _stamp(created_at)
    pfile = pdir / "proposals.json"
    with file_lock(pdir / ".card.lock"), file_lock(pdir / ".proposals.lock"):
        rows, ok = _proposals_in_dir(pdir)
        if not ok:
            raise Refused("refused: proposals.json does not read cleanly")
        if kind == "group":
            same = {"status": "waiting", "kind": kind, "name": clean_name, "channel": channel,
                    "handle": clean_handle, "scopes": scopes, "file_scope": file_scope}
            waiting = next((r for r in rows if all(r.get(k) == v for k, v in same.items())), None)
            if waiting is not None:
                return dict(waiting)
        existing_ids = {r.get("id") for r in rows}
        pid = "p-" + secrets.token_hex(4)
        # A run of digits reads as a number to the output scrub, which would hide the id the owner types.
        while pid in existing_ids or scrub_pii(pid) != pid:
            pid = "p-" + secrets.token_hex(4)
        row: dict[str, Any] = {
            "v": 1,
            "id": pid,
            "name": clean_name,
            "channel": channel,
            "handle": clean_handle,
            "display": disp_raw,
            "domain": dom,
            "account": str(acct["id"]) if acct is not None else None,
            "scopes": scopes,
            "file_scope": file_scope,
            "created_at": ts_str,
            "status": "waiting",
        }
        if kind != "person":
            row["kind"] = kind
        rows.append(row)
        write_atomic_0600(pfile, json.dumps({"v": 1, "proposals": rows}, indent=2, ensure_ascii=False) + "\n")
        if acct is not None:
            _refresh_card_locked(pdir, acct, cur=dt.datetime.now(dt.timezone.utc))
    return dict(row)


def _all_proposal_dirs(book: Mapping[str, Any], caller: Any) -> list[tuple[Path, dict[str, Any] | None]]:
    hm, cfg, st_dir, pj = resolve_roots(book=book)
    salt = read_salt(st_dir, home=hm)
    if salt is None:
        return []
    dirs: list[tuple[Path, dict[str, Any] | None]] = []
    seen: set[Path] = set()
    for a in book["accounts"]:
        if not sees(caller, a):
            continue
        cdir = _account_comms_dir(a, book=book, create=False)
        if cdir is not None and cdir not in seen:
            seen.add(cdir)
            dirs.append((cdir, a))
    sh_key = proposal_bucket_key(None, state_dir=st_dir, create=False)
    if sh_key:
        sh_dir = st_dir / "comms" / sh_key
        if sh_dir not in seen:
            seen.add(sh_dir)
            dirs.append((sh_dir, None))
    if caller.confidential and caller.scope:
        anchor = anchor_checkout(caller.scope, book.get("raw_reg"), projects_dir=pj, config_dir=cfg)
        sc_key = proposal_bucket_key(caller.scope, state_dir=st_dir, create=False)
        if anchor is not None and sc_key:
            sc_dir = anchor / COMMS_STATE_REL / "comms" / sc_key
            if sc_dir not in seen:
                seen.add(sc_dir)
                dirs.append((sc_dir, None))
    return dirs


def list_proposals(
    book: Mapping[str, Any],
    caller: Any,
    *,
    channel: str | None = None,
    match: str | None = None,
    now: dt.datetime | None = None,
) -> list[dict[str, Any]]:
    cur = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    needle = name_key(match) if match else None
    out: list[dict[str, Any]] = []
    for pdir, acct in _all_proposal_dirs(book, caller):
        rows, ok = _proposals_in_dir(pdir)
        if not ok:
            raise Refused("refused: proposals.json does not read cleanly")
        for r in rows:
            if not _proposal_waits(r):
                continue
            fscope = r.get("file_scope")
            if fscope is not None and not (caller.confidential and caller.scope == fscope):
                continue
            if channel and r.get("channel") != channel:
                continue
            disp = safe_word(r.get("display") or r.get("name") or "")[:40]
            if needle and needle not in name_key(disp):
                continue
            ts = parse_iso_utc(r.get("created_at"))
            age_s = max(0, int((cur - ts).total_seconds())) if ts else None
            scopes = r.get("scopes") or [PUBLIC]
            tier = "own" if fscope is not None else (PUBLIC if PUBLIC in scopes else ",".join(scopes))
            out.append({
                "id": str(r.get("id") or ""),
                "display": disp,
                "domain": safe_word(r.get("domain") or "") if r.get("channel") == MAIL else "-",
                "channel": str(r.get("channel") or ""),
                "account": str(r.get("account") or (acct["id"] if acct else "-")),
                "tier": tier,
                "age_s": age_s,
                "age": format_age(age_s),
            })
    return out


def find_proposal(book: Mapping[str, Any], caller: Any, prop_id: str) -> tuple[dict[str, Any], Path, dict[str, Any] | None]:
    for pdir, acct in _all_proposal_dirs(book, caller):
        rows, ok = _proposals_in_dir(pdir)
        if not ok:
            raise Refused("refused: proposals.json does not read cleanly")
        for r in rows:
            if r.get("id") != prop_id or r.get("status") != "waiting":
                continue
            fscope = r.get("file_scope")
            if fscope is not None and not (caller.confidential and caller.scope == fscope):
                continue
            return dict(r), pdir, acct
    raise Refused("no such proposal")


def _book_target_path(
    book: Mapping[str, Any],
    file_scope: str | None,
) -> tuple[Path, Path | None]:
    _hm, cfg, _st, pj = resolve_roots(book=book)
    if file_scope is None:
        p = cfg / BOOK_REL
        if os.path.lexists(p):
            try:
                st = os.stat(p)
            except OSError as e:
                raise Refused("refused: comms/book.json cannot be accessed (%s)" % (e.strerror or type(e).__name__))
            if not stat.S_ISREG(st.st_mode):
                raise Refused("refused: comms/book.json is not a plain file")
            return Path(os.path.realpath(p)), None
        return p, None
    anchor = anchor_checkout(file_scope, book.get("raw_reg"), projects_dir=pj, config_dir=cfg)
    if anchor is None:
        raise Refused("refused: the scope's anchor checkout is not on this host")
    refuse_shared_anchor(file_scope, anchor, book.get("raw_reg"), projects_dir=pj, config_dir=cfg)
    return anchor / SCOPE_BOOK_REL, anchor


def _load_raw_book_for_edit(path: Path, file_scope: str | None, anchor: Path | None) -> dict[str, Any]:
    if file_scope is not None and anchor is not None:
        ensure_git_exclude(anchor, "/.regatta/comms.json")
        ensure_dir_0700(anchor / ".regatta")
    if not os.path.lexists(path):
        base: dict[str, Any] = {"v": 1, "accounts": [], "contacts": []}
        if file_scope is not None:
            base["scope"] = file_scope
        return base
    if file_scope is not None:
        ok_p, err_p = is_plain_0600(path)
        if not ok_p and err_p is not None and not err_p.startswith("mode "):
            raise Refused("refused: scope book %s" % err_p)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise Refused("refused: book file does not read (%s)" % (e,))
    if not isinstance(data, dict) or data.get("v") != 1:
        raise Refused("refused: book file has an invalid header")
    if file_scope is not None and data.get("scope") != file_scope:
        raise Refused("refused: scope book header does not match its anchor")
    data.setdefault("accounts", [])
    data.setdefault("contacts", [])
    return data


def _save_raw_book(
    path: Path, data: Mapping[str, Any], file_scope: str | None, anchor: Path | None, book: Mapping[str, Any],
) -> None:
    if file_scope is not None and anchor is not None:
        ensure_git_exclude(anchor, "/.regatta/comms.json")
        # What `write_atomic_0600` leaves of a write that was cut short holds the same names and keys.
        ensure_git_exclude(anchor, "/.regatta/.tmp-*", example=BOOK_KEPT_OUT["/.regatta/.tmp-*"])
        why = book_in_sight(anchor, written=True)
        if why:
            raise Refused("refused: " + why)
    # A shared book linked in from elsewhere (the overlay) is written in place; its folder is not comms' to chmod.
    linked = file_scope is None and os.path.islink(resolve_roots(book=book)[1] / BOOK_REL)
    write_atomic_0600(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n", own_dir=not linked)


def _raw_entry_of(raw: Mapping[str, Any], live: Mapping[str, Any]) -> int:
    """The index in the raw file's contacts of the live entry `live`, which the loader kept; refused when the
    file no longer holds it there (edited since the book was read)."""
    idx = live.get("_index")
    contacts = raw.get("contacts")
    if (not isinstance(idx, int) or not isinstance(contacts, list) or not 0 <= idx < len(contacts)
            or not isinstance(contacts[idx], dict) or name_key(contacts[idx].get("name")) != name_key(live.get("name"))):
        raise Refused("refused: the book changed since it was read; run it again")
    return idx


def add_contact(
    book: Mapping[str, Any],
    caller: Any,
    *,
    name: str,
    channel: str,
    handle: str,
    scope: str | None = None,
    kind: str = "person",
) -> dict[str, Any]:
    if caller.kind == "mixed":
        raise Refused("read only")
    refuse_typed_imessage(channel)
    if not caller.attended:
        raise Refused("refused: unattended: propose it")
    if channel == MAIL and not caller.terminal:
        raise Refused("refused: a terminal only: the owner types a mail handle")
    if kind == "group" and not caller.terminal:
        raise Refused("refused: a terminal only: the owner accepts a proposed group")
    clean_name, clean_handle = _validate_contact_input(name, channel, handle, kind)
    scopes, file_scope = _resolve_target_scopes(book, caller, scope)
    target_path, anchor = _book_target_path(book, file_scope)
    _hm, _cfg, st_dir, _pj = resolve_roots(book=book)
    with file_lock(st_dir / "comms" / ".book.lock"):
        raw = _load_raw_book_for_edit(target_path, file_scope, anchor)
        contacts = raw["contacts"]
        live = next((c for c in book["contacts"] if c.get("_file") == file_scope
                     and name_key(c.get("name")) == name_key(clean_name)), None)
        if live is not None:
            existing = contacts[_raw_entry_of(raw, live)]
        else:
            # No live entry: a closed one of that name is the one to repair (a second would close both).
            existing = next((c for c in contacts if isinstance(c, dict)
                             and name_key(c.get("name")) == name_key(clean_name)), None)
        if channel == MAIL:
            for c in contacts:
                if not isinstance(c, dict) or c is existing:
                    continue
                ch_map = c.get("handles")
                mh = ch_map.get(MAIL) if isinstance(ch_map, dict) else None
                if isinstance(mh, str) and addr_key(mh) == addr_key(clean_handle):
                    raise Refused("refused: another contact already holds that mail handle")
        if kind == "group" and any(
                isinstance(c, dict) and c is not existing and isinstance(c.get("handles"), dict)
                and c["handles"].get(channel) == clean_handle for c in contacts):
            raise Refused("refused: another contact already holds that group")  # two would list it for neither
        if existing is not None:
            if (existing.get("kind") == "group") != (kind == "group"):
                raise Refused("refused: %s is %s" % (clean_name, "no group" if kind == "group" else "a group"))
            raw_handles = existing.get("handles")
            if raw_handles is None:
                handles: dict[str, Any] = {}
            elif isinstance(raw_handles, dict):
                handles = raw_handles
            else:
                raise Refused("refused: %s has invalid handles" % clean_name)
            if channel in handles:
                raise Refused("refused: %s already has a %s handle" % (clean_name, channel))
            if existing.get("scopes") != scopes:
                raise Refused("refused: %s already exists with other scopes" % clean_name)
            if raw_handles is None:
                existing["handles"] = handles
            handles[channel] = clean_handle
            existing["send"] = "confirm"
            entry = existing
        else:
            entry = {"name": clean_name, "scopes": scopes, "send": "confirm", "handles": {channel: clean_handle}}
            if kind == "group":
                entry["kind"] = kind
            contacts.append(entry)
        _save_raw_book(target_path, raw, file_scope, anchor, book)
    return dict(entry)


def set_contact_send(book: Mapping[str, Any], caller: Any, *, name: str, send: str) -> dict[str, Any]:
    if caller.kind == "mixed":
        raise Refused("read only")
    if not caller.attended:
        raise Refused("refused: unattended")
    if not caller.terminal:
        raise Refused("refused: a terminal only")
    if send not in ("auto", "confirm"):
        raise Refused("refused: send must be auto or confirm")
    c = find_entry(book["contacts"], "name", name, caller)
    if c is None:
        raise Refused("no such contact")
    if caller.confidential and not is_conf(c):
        raise Refused("read only")
    file_scope = c.get("_file")
    target_path, anchor = _book_target_path(book, file_scope)
    _hm, _cfg, st_dir, _pj = resolve_roots(book=book)
    with file_lock(st_dir / "comms" / ".book.lock"):
        raw = _load_raw_book_for_edit(target_path, file_scope, anchor)
        hit = raw["contacts"][_raw_entry_of(raw, c)]
        hit["send"] = send
        _save_raw_book(target_path, raw, file_scope, anchor, book)
    return dict(hit)


def take_handle(book: Mapping[str, Any], live: Mapping[str, Any], channel: str) -> bool:
    """Take one channel off `live`, a contact as the caller read it, and the whole contact where that was its last,
    which it answers; then read the file back. Refused where the file no longer holds that contact there with that
    very handle. The caller holds the book's lock."""
    target_path, anchor = _book_target_path(book, live["_file"])
    raw = _load_raw_book_for_edit(target_path, live["_file"], anchor)
    idx = _raw_entry_of(raw, live)
    handles = raw["contacts"][idx].get("handles")
    if not isinstance(handles, dict) or handles.get(channel) != live["handles"][channel]:
        raise Refused("refused: the book changed since it was read; run it again")
    del handles[channel]
    if not handles:
        raw["contacts"].pop(idx)
    _save_raw_book(target_path, raw, live["_file"], anchor, book)
    if _load_raw_book_for_edit(target_path, live["_file"], anchor) != raw:
        raise Refused("refused: the book was written, and does not read back as written")
    return not handles


def remove_contact(
    book: Mapping[str, Any],
    caller: Any,
    *,
    name: str,
    channel: str | None = None,
) -> dict[str, Any]:
    if caller.kind == "mixed":
        raise Refused("read only")
    if not caller.attended:
        raise Refused("refused: unattended")
    c = find_entry(book["contacts"], "name", name, caller)
    if c is None:
        raise Refused("no such contact")
    if caller.confidential and not is_conf(c):
        raise Refused("read only")
    if channel and channel not in c["handles"]:
        raise Refused("refused: %s has no %s handle" % (c["name"], channel))
    file_scope = c.get("_file")
    target_path, anchor = _book_target_path(book, file_scope)
    _hm, _cfg, st_dir, _pj = resolve_roots(book=book)
    with file_lock(st_dir / "comms" / ".book.lock"):
        if channel:
            removed_all = take_handle(book, c, channel)
        else:
            raw = _load_raw_book_for_edit(target_path, file_scope, anchor)
            raw["contacts"].pop(_raw_entry_of(raw, c))
            removed_all = True
            _save_raw_book(target_path, raw, file_scope, anchor, book)
    return {"name": c["name"], "removed_all": removed_all, "channel": channel}


def accept_proposal(
    book: Mapping[str, Any],
    caller: Any,
    prop_id: str,
    *,
    prop: Mapping[str, Any] | None = None,
    pdir: Path | None = None,
    acct: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    if caller.kind == "mixed":
        raise Refused("read only")
    if not caller.attended:
        raise Refused("refused: unattended")
    if not caller.terminal:
        raise Refused("refused: a terminal only")
    if prop is None or pdir is None:
        prop, pdir, acct = find_proposal(book, caller, prop_id)
    if caller.confidential and prop.get("file_scope") is None:
        raise Refused("read only")
    scopes = prop.get("scopes") or [PUBLIC]
    scope_arg = None if prop.get("file_scope") is not None else (PUBLIC if PUBLIC in scopes else scopes[0])
    entry = add_contact(
        book, caller, name=str(prop["name"]), channel=str(prop["channel"]),
        handle=str(prop["handle"]), scope=scope_arg, kind=str(prop.get("kind", "person")),
    )
    with file_lock(pdir / ".card.lock"), file_lock(pdir / ".proposals.lock"):
        rows, ok = _proposals_in_dir(pdir)
        if not ok:
            raise Refused("refused: proposals.json does not read cleanly")
        for r in rows:
            if r.get("id") == prop_id:
                r["status"] = "accepted"
                break
        write_atomic_0600(pdir / "proposals.json", json.dumps({"v": 1, "proposals": rows}, indent=2, ensure_ascii=False) + "\n")
        if acct is not None:
            _refresh_card_locked(pdir, acct, cur=dt.datetime.now(dt.timezone.utc))
    return entry


# ---------------------------------------------------------------- R10 custody walk for `comms check`


def _walk_folder_custody(folder: Path) -> list[str]:
    faults: list[str] = []
    ok_d, err_d = is_dir_0700(folder)
    if not ok_d and err_d:
        faults.append(err_d)
        return faults
    try:
        entries = sorted(folder.iterdir())
    except OSError as e:
        faults.append(e.strerror or type(e).__name__)
        return faults
    for child in entries:
        if child.name.startswith("."):
            continue
        ok_f, err_f = is_plain_0600(child)
        if not ok_f and err_f:
            faults.append(err_f)
    return faults


def _check_comms_state_ignore(anchor: Path, base: Path) -> list[str]:
    faults: list[str] = []
    top_r = run_git(anchor, "rev-parse", "--path-format=absolute", "--show-toplevel")
    top = top_r.stdout.decode("utf-8", "replace").strip() if top_r and top_r.returncode == 0 else ""
    if not top or safe_realpath(top) != safe_realpath(anchor):
        faults.append("its anchor is not a git checkout")
        return faults
    paths: list[str] = [str(COMMS_STATE_REL)]
    for root, dirs, files in os.walk(base, followlinks=False):
        rel_root = Path(root).relative_to(anchor)
        for dname in sorted(dirs):
            paths.append(str(rel_root / dname))
        for fname in sorted(files):
            paths.append(str(rel_root / fname))
    for rel in paths:
        tr = run_git(anchor, "ls-files", "--error-unmatch", "--", rel)
        if tr is not None and tr.returncode == 0:
            faults.append("git tracks path under comms-state")
            break
        ig = run_git(anchor, "check-ignore", "-q", "--", rel)
        if ig is None or ig.returncode != 0:
            faults.append("git does not ignore path under comms-state")
            break
    return faults


def _check_rig_root(
    rig_root: Path,
    rig: str,
    expected: Mapping[tuple[str, str], Mapping[str, Any]],
    *,
    conf_keys: Mapping[str, tuple[str, Mapping[str, Any]]] | None = None,
    raw_reg: dict[str, Any] | None = None,
    host: str = "",
    scope_name: str | None = None,
    scope_bad: bool = False,
    counts: dict[str, Any],
) -> None:
    if not os.path.lexists(rig_root):
        return
    ok_d, err_d = is_dir_0700(rig_root)
    if not ok_d:
        counts["custody_faults"] += 1
        if scope_name is not None:
            counts["scope_faults"].setdefault(scope_name, []).append(err_d or "invalid dir")
        if not (err_d or "").startswith("mode "):
            return
    try:
        children = sorted(rig_root.iterdir())
    except OSError:
        counts["custody_faults"] += 1
        return
    for entry in children:
        if entry.name.startswith(".") or (rig == "comms" and entry.name == "salt"):
            continue
        ff = _walk_folder_custody(entry)
        counts["custody_faults"] += len(ff)
        if scope_name is not None and ff:
            counts["scope_faults"].setdefault(scope_name, []).extend(ff)
        if scope_bad:
            counts["no_acct"][rig]["token" if os.path.lexists(entry / "token.json") else "folder"] += 1
            continue
        hit = expected.get((rig, entry.name))
        if hit is not None:
            if scope_name is not None and not on_berth(hit, raw_reg, host=host):
                counts["off_berth"][rig] += 1
            continue
        if scope_name is None and conf_keys and entry.name in conf_keys:
            _sc, conf_acct = conf_keys[entry.name]
            if not on_berth(conf_acct, raw_reg, host=host):
                counts["off_berth"][rig] += 1
                continue
        kind = "token" if os.path.lexists(entry / "token.json") else "folder"
        counts["no_acct"][rig][kind] += 1


def check_r10_custody(
    book: Mapping[str, Any],
    caller: Any,
    checks: list[str],
    findings: list[dict[str, Any]],
) -> bool:
    """Walk state, config and confidential comms-state folders for R10 placement and custody."""
    hm, cfg, st_dir, pj = resolve_roots(book=book)
    raw_reg = book.get("raw_reg")
    host = common.host_name().strip().lower()
    counts: dict[str, Any] = {
        "custody_faults": 0,
        "scope_faults": {},
        "no_acct": {r: {"token": 0, "folder": 0} for r in (*MAIL_RIGS, "comms")},
        "off_berth": dict.fromkeys((*MAIL_RIGS, "comms"), 0),
    }
    salt: bytes | None = None
    salt_path = st_dir / SALT_REL
    if os.path.lexists(salt_path):
        try:
            salt = read_salt(st_dir, home=hm)
        except Refused:
            counts["custody_faults"] += 1
    shared_exp: dict[tuple[str, str], Mapping[str, Any]] = {}
    scope_exp: dict[str, dict[tuple[str, str], Mapping[str, Any]]] = {}
    conf_keys: dict[str, tuple[str, Mapping[str, Any]]] = {}
    if salt is not None:
        sh_b = proposal_bucket_key(None, state_dir=st_dir, create=False)
        if sh_b:
            shared_exp[("comms", sh_b)] = {"_file": None}
        for a in book["accounts"]:
            k = account_key(a, state_dir=st_dir, create=False, home=hm)
            if not k:
                continue
            rname = RIG_DIR.get(str(a["rig"]))
            fs = a.get("_file")
            if fs is None:
                if rname:
                    shared_exp[(rname, k)] = a
                shared_exp[("comms", k)] = a
            else:
                s_map = scope_exp.setdefault(str(fs), {})
                if rname:
                    s_map[(rname, k)] = a
                s_map[("comms", k)] = a
                conf_keys[k] = (str(fs), a)
        for sname in sorted(common.confidential_scopes(reg=raw_reg or {})):
            sb = proposal_bucket_key(sname, state_dir=st_dir, create=False)
            if sb:
                scope_exp.setdefault(sname, {})[("comms", sb)] = {"_file": sname}
    for rig in MAIL_RIGS:
        _check_rig_root(cfg / rig, rig, shared_exp, conf_keys=conf_keys, raw_reg=raw_reg, host=host, counts=counts)
        _check_rig_root(st_dir / rig, rig, shared_exp, conf_keys=conf_keys, raw_reg=raw_reg, host=host, counts=counts)
    _check_rig_root(st_dir / "comms", "comms", shared_exp, conf_keys=conf_keys, raw_reg=raw_reg, host=host, counts=counts)
    for sname in sorted(common.confidential_scopes(reg=raw_reg or {})):
        anchor = anchor_checkout(sname, raw_reg, projects_dir=pj, config_dir=cfg)
        if anchor is None:
            continue
        base = anchor / COMMS_STATE_REL
        if not os.path.lexists(base):
            continue
        ok_r, err_r = is_dir_0700(anchor / ".regatta")
        if not ok_r:
            counts["custody_faults"] += 1
            counts["scope_faults"].setdefault(sname, []).append(err_r or "invalid .regatta dir")
        ok_b, err_b = is_dir_0700(base)
        if not ok_b:
            counts["custody_faults"] += 1
            counts["scope_faults"].setdefault(sname, []).append(err_b or "invalid comms-state dir")
            continue
        ig_faults = _check_comms_state_ignore(anchor, base)
        counts["custody_faults"] += len(ig_faults)
        if ig_faults:
            counts["scope_faults"].setdefault(sname, []).extend(ig_faults)
        sbad = sname in book.get("scope_errors", {})
        sexp = scope_exp.get(sname, {})
        for rig in (*MAIL_RIGS, "comms"):
            _check_rig_root(base / rig, rig, sexp, raw_reg=raw_reg, host=host,
                            scope_name=sname, scope_bad=sbad, counts=counts)
    return _emit_r10_findings(caller, counts, checks, findings)


def _emit_r10_findings(
    caller: Any,
    counts: Mapping[str, Any],
    checks: list[str],
    findings: list[dict[str, Any]],
) -> bool:
    ok = True
    for rig in (*MAIL_RIGS, "comms"):
        tok_n = counts["no_acct"][rig]["token"]
        fld_n = counts["no_acct"][rig]["folder"]
        if tok_n:
            msg = "%d token folder%s with no account here" % (tok_n, "" if tok_n == 1 else "s")
            checks.append("FAIL  %s: %s" % (rig, msg))
            findings.append({"file": rig, "entry": None, "why": msg})
            ok = False
        if fld_n:
            msg = "%d folder%s with no account here" % (fld_n, "" if fld_n == 1 else "s")
            checks.append("FAIL  %s: %s" % (rig, msg))
            findings.append({"file": rig, "entry": None, "why": msg})
            ok = False
        ob = counts["off_berth"][rig]
        if ob:
            msg = "%d confidential folder%s off scope berths" % (ob, "" if ob == 1 else "s")
            checks.append("FAIL  %s: %s" % (rig, msg))
            findings.append({"file": rig, "entry": None, "why": msg})
            ok = False
    cf = counts["custody_faults"]
    if cf:
        if caller.confidential and caller.scope in counts["scope_faults"]:
            for fault in counts["scope_faults"][caller.scope]:
                checks.append("FAIL  .regatta/comms-state: %s" % fault)
                findings.append({"file": ".regatta/comms-state", "entry": None, "why": fault})
        msg = "%d path%s fail custody or git ignore" % (cf, "" if cf == 1 else "s")
        checks.append("FAIL  custody: %s" % msg)
        findings.append({"file": "custody", "entry": None, "why": msg})
        ok = False
    if ok:
        checks.append("ok    custody: state and config folders match host berths and book")
    return ok
