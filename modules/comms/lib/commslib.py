"""commslib — the comms book's reader, its closed shapes, the caller and `decide()`.

Every comms rig (`gmail-rig`, `outlook-rig`, and once migrated `whatsapp-rig`, `imessage-rig`
and `telegram-rig`) loads this module in process through the core's `module_path("comms")` and
`load_source`, checks `commslib.API == 1`, and asks who the caller is and whether a verb may
proceed. Handles stay in process on `Decision.handles` and are never printed on stdout or stderr.

Two files make up the book:
- `<config>/comms/book.json`: every non-confidential account and contact, supplied by the overlay.
- `<anchor>/.regatta/comms.json`: one confidential scope's accounts and contacts, mode 0600, kept
  out of git in that scope's first registered repo checkout.

Stdlib only, Python 3.9+.
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import stat
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any, Mapping, Sequence

if "common" not in sys.modules:
    sys.path.insert(0, str(Path(__file__).resolve().parent))  # cq: path-load commslib finds find_core beside itself
    import find_core  # noqa: E402
    sys.path.insert(0, find_core.hooks())  # cq: path-load the core's hooks dir holds common
import common  # noqa: E402

API = 1
PUBLIC = "public"
MAIL = "mail"
CHANNELS = ("mail", "whatsapp", "imessage", "telegram")
CHANNEL = {
    "gmail": "mail",
    "outlook": "mail",
    "whatsapp": "whatsapp",
    "imessage": "imessage",
    "telegram": "telegram",
}
DEFAULT_CAP = 10
# Each address pattern starts only at a token start: unanchored, a long token with no `@` cost quadratic time.
# A handle or From may hold no list separator, quote, bracket or backslash: a mail parser reads a local part
# holding a comma as two recipients. A quoted local part refuses, failing closed.
ADDRESS = re.compile(r"(?<![^@\s<>])[^@\s<>,;:\"()\[\]\\]+@[^@\s<>,;:\"()\[\]\\]+\.[A-Za-z]{2,}")
_SCRUB_ADDRESS = re.compile(r"(?<![^\s@<>])[^\s@<>]*@[^\s@<>]+\.[A-Za-z]{2,}")
# Any token still holding an `@` after the address pass (an IDN domain, a dotless or bracketed host):
# output never prints one, whatever its shape.
_SCRUB_AT = re.compile(r"(?<![^\s<>])[^\s<>]*@[^\s<>]*")
# A phone-length digit run glued to a word (`Sam_15550000003`), which PHONE_IN_TEXT's word boundaries
# skip; never one that starts inside a longer number or at a whole date.
_GLUED_DIGITS = re.compile(r"(?<!\d)(?!\d{4}-\d{2}(?:-\d{2})?(?![\w-]))\+?\d(?:[.\-()/_]?\d){6,}")
# Direction controls a display name may not carry; other format characters (ZWJ, a soft hyphen) may.
_BIDI = re.compile("[\u202a-\u202e\u2066-\u2069]")
NUMBERISH = re.compile(r"[\s\d+().\-]{5,}")
ISO_DATE = re.compile(r"\d{4}-\d{2}(?:-\d{2})?")
_PHONE_SEP = r"(?:(?! \d{4}-\d{2}\b)(?: ?(?:[.\-/_]? ?\(|(?:\) ?[.\-/_]?)|[.\-/_]) ?| ))?"
PHONE_IN_TEXT = re.compile(
    r"(?<![\w+-])"
    r"(?!\d{4}-\d{2}(?:-\d{2})?(?![\w-]))"
    rf"(?:\+ ?)?(?:\(\d{{2,4}}\)(?:{_PHONE_SEP}\d){{5,}}|\d(?:{_PHONE_SEP}\d){{6,}})"
    r"(?![\w-])"
)
GROUP = re.compile(r"group:[0-9a-f]{12}")
ACCOUNT_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,30}")
HAND = frozenset({"login", "client-set", "logout"})
BOOK_REL = Path("comms") / "book.json"
SCOPE_BOOK_REL = Path(".regatta") / "comms.json"
_UNSET = object()


class Refused(Exception):
    """A plain refusal: printed as one line, exit 2."""


class Decision(str):
    """A verdict string from `decide()`, carrying resolved handles in process."""

    account: dict[str, Any] | None
    recipients: tuple[dict[str, Any], ...]
    handles: tuple[str, ...]
    unknown_sender: bool

    def __new__(
        cls,
        verdict: str,
        account: dict[str, Any] | None = None,
        recipients: Sequence[dict[str, Any]] = (),
        handles: Sequence[str] = (),
        unknown_sender: bool = False,
    ) -> Decision:
        obj = super().__new__(cls, verdict)
        obj.account = account
        obj.recipients = tuple(recipients)
        obj.handles = tuple(handles)
        obj.unknown_sender = bool(unknown_sender)
        return obj

    @property
    def verdict(self) -> str:
        return str(self)


def _has_ctrl(s: str) -> bool:
    return any(unicodedata.category(c).startswith("C") for c in s)


def _fold(s: str) -> str:
    """The text the number patterns read: every space (Zs) a plain space, every dash (Pd) a `-`, one
    character for one, so a match's span is the original's."""
    return "".join(" " if unicodedata.category(c) == "Zs" else "-" if unicodedata.category(c) == "Pd" else c
                   for c in s)


def _sub_folded(rx: re.Pattern[str], repl: str, s: str) -> str:
    """`rx.sub(repl, s)`, matched on `_fold(s)` and cut from `s` itself."""
    out, last = [], 0
    for m in rx.finditer(_fold(s)):
        out += [s[last:m.start()], repl]
        last = m.end()
    out.append(s[last:])
    return "".join(out)


def is_numberish(s: str) -> bool:
    t = _fold(s).strip()
    return bool(t and any(c.isdigit() for c in t) and NUMBERISH.fullmatch(t) and not ISO_DATE.fullmatch(t))


def scrub_address(text: str) -> str:
    """Replace anything shaped like an e-mail address, or any other token holding `@`, with `…`."""
    return _SCRUB_AT.sub("…", _SCRUB_ADDRESS.sub("…", text))


def scrub_pii(text: str) -> str:
    """Replace anything shaped like an e-mail address or phone number with `…`."""
    return _sub_folded(_GLUED_DIGITS, "…", _sub_folded(PHONE_IN_TEXT, "…", scrub_address(text)))


def _safe_word(val: object) -> str:
    s = "".join(c for c in str(val) if not unicodedata.category(c).startswith("C"))
    s = scrub_pii(s)
    if is_numberish(s):
        return "…"
    return s[:60]


def _scrub_label_part(raw: str) -> str:
    s = "".join(" " if c in "\r\n\t" else c for c in (raw or "")
                if c in "\r\n\t" or not unicodedata.category(c).startswith("C"))
    s = _SCRUB_ADDRESS.sub(" … ", s)
    s = _SCRUB_AT.sub(" … ", s)
    s = _sub_folded(PHONE_IN_TEXT, " … ", s)
    s = _sub_folded(_GLUED_DIGITS, " … ", s)
    s = _sub_folded(_LONG_DIGITS, " … ", s)
    s = " ".join(s.split())
    return "…" if is_numberish(s) else s


_LONG_DIGITS = re.compile(r"(?<![\w-])(?!\d{4}-\d{2}(?:-\d{2})?(?![\w-]))\d{5,}(?![\w-])")


def sender_label(display: str, address: str) -> str:
    """Display name and domain for an unknown sender, cut to 40 chars, never an address or number."""
    clean = _scrub_label_part(display or "")
    raw_dom = address.rsplit("@", 1)[1].lower() if "@" in (address or "") else ""
    dom = _scrub_label_part(raw_dom)
    out = ("%s (%s)" % (clean, dom) if clean and dom else clean or dom or "unknown")
    out = "".join(c for c in out if not unicodedata.category(c).startswith("C"))
    return scrub_pii(out[:40]).strip() or "unknown"


def _home_of(home: Path | str | None = None, env: Mapping[str, str] | None = None) -> Path:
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
    if v:
        return Path(v).expanduser()
    return _home_of(home, e) / ".config" / "regatta"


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
    if v:
        return Path(v).expanduser()
    return _home_of(home, e) / ".local" / "state" / "regatta"


def projects_root(
    projects_dir: Path | str | None = None,
    config_dir: Path | str | None = None,
    home: Path | str | None = None,
    *,
    env: Mapping[str, str] | None = None,
) -> Path:
    if projects_dir is not None:
        return Path(projects_dir).expanduser()
    hm = _home_of(home, env)
    cfg = config_root(config_dir, env=env, home=hm) / "regatta" / "projects"
    try:
        lines = [ln.strip() for ln in cfg.read_text(encoding="utf-8-sig").splitlines() if ln.strip()]
    except (OSError, UnicodeDecodeError):
        lines = []
    if lines and not _has_ctrl(lines[0]) and os.path.isabs(os.path.expanduser(lines[0])):
        return Path(lines[0]).expanduser()
    return hm / "projects"


def _safe_realpath(p: str | Path) -> str | None:
    if _has_ctrl(str(p)):
        return None
    try:
        return os.path.realpath(p)
    except (OSError, ValueError):
        return None


def _safe_isdir(p: str | Path) -> bool:
    if _has_ctrl(str(p)):
        return False
    try:
        return stat.S_ISDIR(os.stat(p).st_mode)
    except (OSError, ValueError):
        return False


def _repo_key_at(repo: str | Path | None, projects: Path) -> str | None:
    if not repo or _has_ctrl(str(repo)):
        return None
    s = str(repo)
    if not s.startswith("/"):
        return s
    wt_parts = (".claude", "work" + "trees")
    given: Path | None = None
    pairs: list[tuple[Path, Path]] = [(Path(os.path.normpath(s)), projects)]
    rs, rp = _safe_realpath(s), _safe_realpath(projects)
    if rs is not None and rp is not None:
        pairs.append((Path(rs), Path(rp)))
    for p, base in pairs:
        idx = p.parts.index(wt_parts[0]) if wt_parts[0] in p.parts else None
        if idx is not None and p.parts[idx + 1:idx + 2] == (wt_parts[1],):
            p = Path(*p.parts[:idx])
            given = given or p
        if base in p.parents:
            return str(p.relative_to(base))
    return str(given) if given else s


def _entry_takes_at(entry: object, key: str | None, projects: Path) -> bool:
    if not (isinstance(entry, str) and bool(key)) or _has_ctrl(entry):
        return False
    assert key is not None
    if entry == key or (common.is_glob(entry) and fnmatch.fnmatchcase(key, entry)):
        return True
    if not entry.startswith("/"):
        return False
    if key.startswith("/"):
        re_e, re_k = _safe_realpath(entry), _safe_realpath(key)
        return bool(re_e and re_e == re_k)
    if common.is_glob(entry):
        rp = _safe_realpath(projects)
        return (fnmatch.fnmatchcase(str(projects / key), entry)
                or bool(rp and fnmatch.fnmatchcase(str(Path(rp) / key), entry)))
    return _repo_key_at(entry, projects) == key


def _logical_checkout(path: str) -> str | None:
    if _has_ctrl(path):
        return None
    p = os.path.abspath(os.path.expanduser(path))
    while True:
        if os.path.exists(os.path.join(p, ".git")):
            return p
        parent = os.path.dirname(p)
        if parent == p:
            return None
        p = parent


def anchor_checkout(
    scope_name: str,
    reg: dict[str, Any] | None,
    projects_dir: Path | str | None = None,
    config_dir: Path | str | None = None,
) -> Path | None:
    """The confidential scope's first `repos` member on this host; never a later member."""
    scopes = (reg or {}).get("scopes") or {}
    repos = (reg or {}).get("repos") or {}
    sc = scopes.get(scope_name)
    # book.md: the anchor is scope_members(sc, repos)[0], so a first glob with no hits moves on.
    members = common.scope_members(sc, repos) if isinstance(sc, dict) else []
    if not (members and isinstance(members[0], str) and members[0]):
        return None
    key = members[0]
    if _has_ctrl(key):
        return None
    if key.startswith("/"):
        top = Path(key)
    elif key not in repos:
        return None
    else:
        top = projects_root(projects_dir, config_dir) / key
    return top if _safe_isdir(top) else None


def scope_berths(scope_name: str, reg: dict[str, Any] | None) -> tuple[str, ...]:
    scopes = (reg or {}).get("scopes") or {}
    sc = scopes.get(scope_name)
    bs = sc.get("berths") if isinstance(sc, dict) else None
    if not isinstance(bs, list):
        return ()
    return tuple(b.strip().lower() for b in bs if isinstance(b, str) and b.strip())


def _host_fact_differs(facts_map: Mapping[str, Any], real: str) -> bool:
    """A `host` fact only narrows (R10): one that names another host than this one refuses; it never stands in
    for the real host, so a berth or watch host named in facts never widens a check."""
    if "host" not in facts_map or facts_map["host"] is None:
        return False
    raw = facts_map["host"]
    return (raw if isinstance(raw, str) else str(raw)).strip().lower() != real


def on_berth(acct: Mapping[str, Any], reg: dict[str, Any] | None, host: str | None = None) -> bool:
    if acct.get("_file") is None:
        return True
    h = (host if host is not None else common.host_name()).strip().lower()
    return bool(h) and h in scope_berths(str(acct["_file"]), reg)


# ---------------------------------------------------------------- the caller


def _stdin_tty() -> bool:
    try:
        return bool(sys.stdin and sys.stdin.isatty())
    except (OSError, ValueError):
        return False


def is_attended(env: Mapping[str, str] | None = None, isatty: bool | None = None) -> bool:
    e = os.environ if env is None else env
    if common.unattended_caller(e):
        return False
    att = e.get("CLAUDE_CODE_SESSION_ATTENDED")
    if att == "0":
        return False
    if att == "1":
        return True
    return _stdin_tty() if isatty is None else bool(isatty)


def is_terminal(env: Mapping[str, str] | None = None, isatty: bool | None = None) -> bool:
    e = os.environ if env is None else env
    if common.unattended_caller(e) or e.get("CLAUDE_CODE_SESSION_ATTENDED"):
        return False
    return _stdin_tty() if isatty is None else bool(isatty)


class Caller:
    """`open:`, `open:<scope[,scope]>`, `conf:<scope>`, `mixed:`, or `torn:`."""

    def __init__(
        self,
        word: str,
        attended: bool = False,
        terminal: bool = False,
        reg: dict[str, Any] | None = None,
        scopes: Sequence[str] | None = None,
    ) -> None:
        kind, _, rest = word.partition(":")
        self.kind = kind
        # caller_scope hands the names in whole: a scope name may hold a comma, which the word cannot carry.
        self.scopes = (tuple(scopes) if scopes is not None
                       else tuple(s for s in rest.split(",") if s) if rest else ())
        self.attended = bool(attended)
        self.terminal = bool(terminal)
        self.reg = reg

    @property
    def scope(self) -> str | None:
        return self.scopes[0] if self.scopes else None

    @property
    def word(self) -> str:
        return "%s:%s" % (self.kind, ",".join(self.scopes))

    @property
    def confidential(self) -> bool:
        return self.kind == "conf"


def _worktree_paths(top: Path) -> list[Path]:
    trees = [top]
    try:
        r = subprocess.run(
            ["git", "-C", str(top), "worktree", "list", "--porcelain", "-z"],
            capture_output=True, timeout=10, env=common._git_clean_env(),
        )
        if r.returncode == 0:
            raw = os.fsdecode(r.stdout)
            trees += [Path(x[len("worktree "):]) for x in raw.split("\0") if x.startswith("worktree ")]
    except (OSError, ValueError, subprocess.SubprocessError):
        trees = [top]
    out: list[Path] = []
    seen: set[str] = set()
    for t in trees:
        rp = _safe_realpath(t)
        if rp is not None and rp not in seen:
            seen.add(rp)
            out.append(t)
    return out


def _git_enclosing_info(folder: str) -> tuple[bool, str | None, str | None]:
    if _has_ctrl(folder):
        return True, None, None
    env = common._git_clean_env()
    try:
        c_res = subprocess.run(
            ["git", "-C", folder, "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True, timeout=10, env=env,
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        return False, None, None
    if c_res.returncode != 0:
        return False, None, None
    try:
        t_res = subprocess.run(
            ["git", "-C", folder, "rev-parse", "--path-format=absolute", "--show-toplevel"],
            capture_output=True, timeout=10, env=env,
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        return True, None, None
    if t_res.returncode != 0:
        return True, None, None
    cdir = os.fsdecode(c_res.stdout)[:-1] if c_res.stdout.endswith(b"\n") else os.fsdecode(c_res.stdout)
    tdir = os.fsdecode(t_res.stdout)[:-1] if t_res.stdout.endswith(b"\n") else os.fsdecode(t_res.stdout)
    if not cdir.endswith("/.git") or "\n" in cdir or "\n" in tdir:
        return True, None, None
    own = _safe_realpath(cdir[:-len("/.git")])
    top = _safe_realpath(tdir)
    if own is None or top is None:
        return True, None, None
    wt_reals = {_safe_realpath(w) for w in _worktree_paths(Path(own))} - {None}
    if top not in wt_reals:
        return True, None, None
    return True, own, top


def _member_checkout_reals(scope_name: str, reg: dict[str, Any], projects: Path) -> set[str]:
    scopes = reg.get("scopes") or {}
    repos = reg.get("repos") or {}
    sc = scopes.get(scope_name)
    if not isinstance(sc, dict) or not isinstance(repos, dict):
        return set()
    out: set[str] = set()
    for key in common.scope_members(sc, repos):
        if not isinstance(key, str) or not key or _has_ctrl(key):
            continue
        cand = Path(key) if key.startswith("/") else (projects / key if key in repos else None)
        if cand is not None and _safe_isdir(cand):
            rp = _safe_realpath(cand)
            if rp is not None:
                out.add(rp)
    return out


def _scope_own_paths(
    scope_name: str,
    reg: dict[str, Any],
    home: Path,
    projects: Path,
) -> set[str]:
    scopes = reg.get("scopes") or {}
    repos = reg.get("repos") or {}
    sc = scopes.get(scope_name)
    if not isinstance(sc, dict) or not isinstance(repos, dict):
        return set()
    try:
        logins = common.login_dirs(home)
    except (OSError, ValueError, AttributeError, TypeError):
        logins = [home / ".claude"]
    paths: list[Path] = []
    for key in common.scope_members(sc, repos):
        if not isinstance(key, str) or not key or _has_ctrl(key):
            continue
        if key.startswith("/"):
            top = Path(key)
            if not _safe_isdir(top):
                continue
        elif key not in repos:
            continue
        else:
            top = projects / key
        trees = _worktree_paths(top) if _safe_isdir(top) else [top]
        paths.extend(trees)
        paths.append(projects / "transcripts" / key.rsplit("/", 1)[-1])
        for ldir in logins:
            for t in trees:
                forms = {os.path.normpath(str(t))}
                rt = _safe_realpath(t)
                if rt is not None:
                    forms.add(rt)
                for f in forms:
                    paths.append(ldir / "projects" / common.project_slug(f))
    roots: set[str] = set()
    for p in paths:
        roots.add(os.path.normpath(str(p)))
        rp = _safe_realpath(p)
        if rp is not None:
            roots.add(rp)
    return roots


def _truly_inside_scope(
    d: str,
    scope_name: str,
    reg: dict[str, Any],
    home: Path,
    projects: Path,
    roots: set[str] | None = None,
) -> bool:
    if _has_ctrl(str(d)):
        return False
    norm = os.path.normpath(os.path.expanduser(str(d)))
    if not _safe_isdir(norm):
        return False
    own_roots = roots if roots is not None else _scope_own_paths(scope_name, reg, home, projects)
    forms = {norm}
    rn = _safe_realpath(norm)
    if rn is not None:
        forms.add(rn)
    if not any(c == r or c.startswith(r + os.sep) for c in forms for r in own_roots):
        return False
    in_git, git_own, _ = _git_enclosing_info(norm)
    if in_git:
        members = _member_checkout_reals(scope_name, reg, projects)
        return git_own is not None and git_own in members
    # git gave no answer: not a repository, or a failure (dubious ownership, its timeout, no git).
    # A failure must not read as inside, so the nearest `.git` above decides: a checkout that is
    # not one of the scope's members (a nested open repo) is not inside; no `.git` at all stays inside.
    # Both walks, the path as given and its real path (git itself works from the real folder), must agree:
    # a link inside a member checkout to an open repo's folder is not inside.
    members = _member_checkout_reals(scope_name, reg, projects)
    verdicts = set()
    for start in {norm, rn} - {None}:
        logical = _logical_checkout(start)
        if logical is None:
            verdicts.add("none")
        else:
            lr = _safe_realpath(logical)
            verdicts.add("member" if lr is not None and lr in members else "other")
    return verdicts in ({"none"}, {"member"})


def _dir_confidential_hits(
    d: str,
    conf_scopes: Mapping[str, Any],
    own_map: Mapping[str, tuple[set[str], set[str]]],
    at: Any,
    projects: Path,
) -> frozenset[str]:
    hit = set(at.scopes(d))
    norm = os.path.normpath(os.path.expanduser(str(d))) if not _has_ctrl(str(d)) else str(d)
    rn = _safe_realpath(norm)
    cands = {norm} | ({rn} if rn is not None else set())
    parts = Path(norm).parts if not _has_ctrl(norm) else ()
    top_d = common.git_checkout(norm) if not _has_ctrl(norm) else None
    rt_d = _safe_realpath(top_d) if top_d else None
    forms_d = [x for x in (norm, rn, top_d, rt_d) if x]
    keys_d = {_repo_key_at(f, projects) for f in forms_d} - {None}
    for n, sc in conf_scopes.items():
        roots_n, slugs_n = own_map[n]
        if any(c == r or c.startswith(r + os.sep) for c in cands for r in roots_n):
            hit.add(n)
        elif any(part == g or part.startswith(g + "-") for part in parts for g in slugs_n):
            hit.add(n)
        else:
            ms = sc.get("repos") if isinstance(sc.get("repos"), list) else []
            if any(_entry_takes_at(m, k, projects) for m in ms for k in keys_d):
                hit.add(n)
    return frozenset(hit)


def _open_scope_hits(here: str, reg: dict[str, Any], projects: Path) -> list[str]:
    in_git, own_real, _ = _git_enclosing_info(here)
    if not in_git or own_real is None:
        return []
    logical = _logical_checkout(here)
    forms = [own_real]
    if logical and _safe_realpath(logical) == own_real:
        forms.insert(0, logical)
    keys = {_repo_key_at(f, projects) for f in forms} - {None}
    repos = reg.get("repos") or {}
    if isinstance(repos, dict):
        for rkey in repos:
            if not isinstance(rkey, str) or not rkey or _has_ctrl(rkey):
                continue
            cand = Path(rkey) if rkey.startswith("/") else projects / rkey
            if _safe_isdir(cand) and _safe_realpath(cand) == own_real:
                keys.add(rkey)
    open_hits: list[str] = []
    for name, sc in (reg.get("scopes") or {}).items():
        if isinstance(sc, dict) and sc.get("confidential") is True:
            continue
        ms = sc.get("repos") if isinstance(sc, dict) and isinstance(sc.get("repos"), list) else []
        if any(_entry_takes_at(m, k, projects) for m in ms for k in keys):
            open_hits.append(name)
    return open_hits


def caller_scope(
    cwd: str | Path | None = None,
    sid: object = _UNSET,
    *,
    reg_path: str | Path | None = None,
    home: str | Path | None = None,
    projects_dir: str | Path | None = None,
    config_dir: str | Path | None = None,
    env: Mapping[str, str] | None = None,
    isatty: bool | None = None,
) -> Caller:
    """Judge the caller from one `read_registry()` parse and `caller_dirs(cwd, session)`."""
    e = os.environ if env is None else env
    att = is_attended(e, isatty)
    term = is_terminal(e, isatty)
    hm = _home_of(home, e)
    eff_cfg = config_root(config_dir, env=e, home=hm)
    eff_reg: str | Path = (
        reg_path if reg_path is not None
        else (e["CLAUDE_REPOS_JSON"] if e.get("CLAUDE_REPOS_JSON") else eff_cfg / "wharf" / "repos.json")
    )
    reg, torn = common.read_registry(eff_reg)
    if torn:
        return Caller("torn:", attended=att, terminal=term, reg=None)
    if reg is None:
        return Caller("open:", attended=att, terminal=term, reg={})
    try:
        here = str(cwd if cwd is not None else os.getcwd())
    except FileNotFoundError:
        # a shell left in a removed folder (a finished worktree): no book or registry file is at fault
        raise Refused("refused: the working folder is gone") from None
    sess = e.get("CLAUDE_CODE_SESSION_ID") if sid is _UNSET else (str(sid) if sid else None)
    projects = projects_root(projects_dir, eff_cfg, hm, env=e)
    at = common.scope_resolver(reg, home=hm)
    dirs = common.caller_dirs(here, sess, home=hm)
    conf_scopes = common.confidential_scopes(reg=reg)
    own_map: dict[str, tuple[set[str], set[str]]] = {}
    for n in conf_scopes:
        rs = _scope_own_paths(n, reg, hm, projects)
        own_map[n] = (rs, {common.project_slug(r) for r in rs})
    per = [_dir_confidential_hits(d, conf_scopes, own_map, at, projects) for d in dirs]
    touched = frozenset().union(*per) if per else frozenset()
    if touched:
        if len(touched) == 1:
            only = next(iter(touched))
            only_roots = own_map[only][0]
            if dirs and all(p == touched and _truly_inside_scope(d, only, reg, hm, projects, only_roots)
                            for d, p in zip(dirs, per)):
                return Caller("conf:" + only, attended=att, terminal=term, reg=reg, scopes=(only,))
        return Caller("mixed:", attended=att, terminal=term, reg=reg)
    hits = list(_open_scope_hits(here, reg, projects))
    return Caller("open:" + ",".join(hits), attended=att, terminal=term, reg=reg, scopes=tuple(hits))


# ---------------------------------------------------------------- the book: two file shapes, closed by shape


def is_conf(entry: Mapping[str, Any]) -> bool:
    return entry.get("_file") is not None


def sees(caller: Caller, entry: Mapping[str, Any]) -> bool:
    if is_conf(entry):
        return caller.confidential and caller.scope == entry["_file"]
    return True


def own(caller: Caller, entry: Mapping[str, Any]) -> bool:
    return PUBLIC in entry["scopes"] or any(s in entry["scopes"] for s in caller.scopes)


def entry_tier(entry: Mapping[str, Any]) -> str:
    if is_conf(entry):
        return "own"
    if PUBLIC in entry["scopes"]:
        return PUBLIC
    return ",".join(entry["scopes"])


def _name_key(text: object) -> str:
    """A name or id as twins and lookups compare it: NFC first, so a composed and a decomposed spelling match."""
    return unicodedata.normalize("NFC", str(text)).casefold()


_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def _addr_key(address: str) -> str:
    """A mail address as a reply matches it: A-Z lowered, every other character exact (spec/sender.md step 6).
    casefold() would match an eszett to a double s, a different mailbox; a non-ASCII mismatch reads unknown."""
    return address.translate(_ASCII_LOWER)


def find(
    items: Sequence[dict[str, Any]],
    key: str,
    value: str,
    caller: Caller,
) -> dict[str, Any] | None:
    hits = [i for i in items if _name_key(i.get(key)) == _name_key(value) and sees(caller, i)]
    hits.sort(key=lambda i: not is_conf(i))
    return hits[0] if hits else None


def contact_by_address(book: Mapping[str, Any], caller: Caller, address: str) -> dict[str, Any] | None:
    hits = [c for c in book["contacts"]
            if _addr_key(c["handles"].get(MAIL, "")) == _addr_key(address) and sees(caller, c)]
    hits.sort(key=lambda c: not is_conf(c))
    return hits[0] if hits else None


def scopes_problem(entry: dict[str, Any], file_scope: str | None, reg_info: Mapping[str, set[str]]) -> str | None:
    scopes = entry.get("scopes")
    if not (isinstance(scopes, list) and scopes and all(isinstance(s, str) for s in scopes)):
        return "no scopes"
    if file_scope is not None:
        return None if scopes == [file_scope] else "an entry of another scope in a scope's file"
    if any(s in reg_info["confidential"] for s in scopes):
        return "a confidential scope's entry in the shared file"
    known = [s for s in scopes if s == PUBLIC or s in reg_info["open"]]
    if not known:
        return "no scope the registry holds"
    entry["scopes"] = known
    return None


def _playbook_inside(pb: str, scope_name: str, raw_reg: dict[str, Any] | None,
                     home: Path, projects: Path) -> bool:
    if not raw_reg or _has_ctrl(pb):
        return False
    roots = _scope_own_paths(scope_name, raw_reg, home, projects)
    real = _safe_realpath(pb)
    if real is None:
        return False
    return any(real == r or real.startswith(r + os.sep) for r in roots)


def account_problems(
    a: dict[str, Any],
    file_scope: str | None,
    reg_info: Mapping[str, set[str]],
    raw_reg: dict[str, Any] | None = None,
    home: Path | None = None,
    projects: Path | None = None,
) -> tuple[str | None, list[str]]:
    if not (isinstance(a.get("id"), str) and ACCOUNT_ID.fullmatch(a["id"])):
        return "an id off the pattern", []
    if not isinstance(a.get("rig"), str) or a["rig"] not in CHANNEL:
        return "an unknown rig", []
    why = scopes_problem(a, file_scope, reg_info)
    if why:
        return why, []
    if CHANNEL[a["rig"]] == MAIL and not (
        isinstance(a.get("address"), str) and not _has_ctrl(a["address"]) and ADDRESS.fullmatch(a["address"])
    ):
        return "a mail account with no address", []
    notes: list[str] = []
    a["_default_read"] = "read" not in a
    if a.get("read", "listed") not in ("listed", "all"):
        notes.append("read `%s` is neither listed nor all: reads as listed" % _safe_word(a["read"]))
        a["read"] = "listed"
    a.setdefault("read", "listed")
    cap = a.get("cap", DEFAULT_CAP)
    if isinstance(cap, bool) or not isinstance(cap, int) or cap < 0:
        notes.append("cap is no whole number: reads as 0")
        cap = 0
    a["cap"] = cap
    if file_scope is not None and "ideas" in a:
        notes.append("ideas on a confidential account: ideas off")
        del a["ideas"]
    elif "ideas" in a and not isinstance(a["ideas"], dict):
        notes.append("ideas is no object: ideas off")
        del a["ideas"]
    if "same_tenant" in a and a["same_tenant"] != "trusted":
        notes.append("same_tenant `%s` is not trusted: off" % _safe_word(a["same_tenant"]))
        del a["same_tenant"]
    if "playbook" in a:
        pb = a["playbook"]
        hm = home or Path.home()
        pj = projects or projects_root(home=hm)
        if not (isinstance(pb, str) and not _has_ctrl(pb) and os.path.isabs(pb)):
            notes.append("playbook is not an absolute path: no reply call")
            del a["playbook"]
        elif file_scope is not None and not _playbook_inside(pb, file_scope, raw_reg, hm, pj):
            notes.append("playbook outside its scope's paths: no reply call")
            del a["playbook"]
    return None, notes


def _has_label_ctrl(s: str) -> bool:
    """A name's or handle's own rule: control, surrogate, private and unassigned characters, and direction
    controls; format characters such as ZWJ (an emoji sequence) or a soft hyphen are a name's own."""
    return bool(_BIDI.search(s)) or any(unicodedata.category(c) in ("Cc", "Cs", "Co", "Cn") for c in s)


def _bad_label_text(s: object) -> bool:
    return (not (isinstance(s, str) and s.strip())
            or _has_label_ctrl(s) or "@" in s
            or bool(PHONE_IN_TEXT.search(_fold(s))) or bool(_GLUED_DIGITS.search(_fold(s)))
            or _numberish_whole(s))


def _numberish_whole(s: str) -> bool:
    """policy.py's whole-text rule: a name or handle made of digits and separators, a date shape included."""
    t = _fold(s).strip()
    return bool(t and any(c.isdigit() for c in t) and NUMBERISH.fullmatch(t))


def contact_problems(
    c: dict[str, Any],
    file_scope: str | None,
    reg_info: Mapping[str, set[str]],
) -> tuple[str | None, list[str]]:
    if isinstance(c.get("name"), str) and _BIDI.search(c["name"]):
        return "a name holding a direction control", []
    if _bad_label_text(c.get("name")):
        return "a name shaped like an address or a number", []
    why = scopes_problem(c, file_scope, reg_info)
    if why:
        return why, []
    kind = c.get("kind", "person")
    if not isinstance(kind, str) or kind not in ("person", "group"):
        return "an unknown kind", []
    c["kind"] = kind
    raw_handles = c.get("handles")
    if not (isinstance(raw_handles, dict) and raw_handles):
        return "no handle", []
    handles = dict(raw_handles)
    c["handles"] = handles
    notes: list[str] = []
    valid_channels = set(CHANNEL.values())
    for ch, h in list(handles.items()):
        if not isinstance(ch, str) or ch not in valid_channels:
            notes.append("an unknown channel `%s`: the handle is dropped" % _safe_word(ch))
            del handles[ch]
            continue
        if not isinstance(h, str) or not h.strip():
            return "an empty handle", []
        if kind == "group":
            if ch == MAIL:
                return "a group with a mail handle", []
            if _has_ctrl(h) or not GROUP.fullmatch(h):
                return "a group whose handle is no `group:` id", []
        elif ch == MAIL:
            if _has_ctrl(h) or not ADDRESS.fullmatch(h):
                return "a mail handle that is no address", []
        elif _bad_label_text(h) or GROUP.fullmatch(h):
            return "a messenger handle shaped like an address or a number", []
    if not handles:
        return "no handle", []
    c["_default_send"] = "send" not in c
    if c.get("send", "confirm") not in ("auto", "confirm"):
        notes.append("send `%s` is neither auto nor confirm: reads as confirm" % _safe_word(c["send"]))
        c["send"] = "confirm"
    c.setdefault("send", "confirm")
    return None, notes


def _mark_twins(book: dict[str, Any]) -> None:
    for kind, key in (("accounts", "id"), ("contacts", "name")):
        live = [e for e in book[kind] if not e["_closed_by"]]
        for e in live:
            if any(o is not e and o["_file"] == e["_file"]
                   and _name_key(o.get(key)) == _name_key(e.get(key)) for o in live):
                e["_twin"] = "a%s %s two %s share" % ("n" if key == "id" else "", key, kind)
    live_contacts = [c for c in book["contacts"] if not c["_closed_by"]]
    for c in live_contacts:
        for ch, h in c["handles"].items():
            same = [o for o in live_contacts if o is not c and o["handles"].get(ch, "").casefold() == h.casefold()]
            if any(o["_file"] == c["_file"] for o in same) and ch == MAIL:
                c["_twin"] = "a mail handle two contacts share"
                c.pop("_over", None)
                break
            if c["_file"] is None and "_twin" not in c:
                over = frozenset(o["_file"] for o in same if o["_file"] is not None)
                if over:
                    c["_twin"] = "a %s handle a confidential scope's book also lists: the scope's stands" % ch
                    c["_over"] = over
    live_accts = [a for a in book["accounts"] if not a["_closed_by"]]
    for a in live_accts:
        if a["_file"] is None and "_twin" not in a:
            over = frozenset(o["_file"] for o in live_accts
                             if o["_file"] is not None and _name_key(o["id"]) == _name_key(a["id"]))
            if over:
                a["_twin"] = "an account id a confidential scope's book also holds: the scope's stands"
                a["_over"] = over


def compile_book(
    raw_reg: dict[str, Any] | None,
    shared: dict[str, Any] | None,
    scoped: Sequence[tuple[str, dict[str, Any]]],
    *,
    home: Path | None = None,
    projects: Path | None = None,
) -> dict[str, Any]:
    scopes_map = (raw_reg or {}).get("scopes") or {}
    conf = {n for n, s in scopes_map.items() if isinstance(s, dict) and s.get("confidential") is True}
    reg_info = {"confidential": conf, "open": set(scopes_map) - conf}
    book: dict[str, Any] = {
        "accounts": [],
        "contacts": [],
        "reg": reg_info,
        "raw_reg": raw_reg,
        "problems": {},
        "finding_rows": [],
        "disagree": [],
        "labels": set(),
    }
    files: list[tuple[str | None, dict[str, Any]]] = [
        (None, shared if shared is not None else {"v": 1, "accounts": [], "contacts": []})
    ] + list(scoped)
    for file_scope, f in files:
        for kind, key in (("accounts", "id"), ("contacts", "name")):
            items = f.get(kind)
            if not isinstance(items, list):
                continue
            for raw_e in items:
                if not isinstance(raw_e, dict):
                    label = _safe_word(raw_e)
                    book["labels"].add((file_scope, label))
                    book["problems"].setdefault(label, []).append((file_scope, "not an object", frozenset()))
                    book["finding_rows"].append((file_scope, label, "not an object", frozenset()))
                    continue
                e, want = dict(raw_e), raw_e.get("_closed")
                for internal_k in ("_twin", "_over", "_file", "_closed_by", "_notes",
                                   "_want", "_label", "_default_read", "_default_send"):
                    e.pop(internal_k, None)
                e["_file"] = file_scope
                label = _safe_word(e.get(key)) if e.get(key) is not None else "(unnamed)"
                raw_label = str(e.get(key))
                book["labels"].add((file_scope, raw_label))
                if kind == "accounts":
                    closed, notes = account_problems(e, file_scope, reg_info, raw_reg, home, projects)
                else:
                    closed, notes = contact_problems(e, file_scope, reg_info)
                e["_closed_by"], e["_notes"], e["_want"], e["_label"] = closed, notes, want, label
                book[kind].append(e)
    _mark_twins(book)
    for kind, key in (("accounts", "id"), ("contacts", "name")):
        for e in book[kind]:
            over = e.pop("_over", frozenset())
            e["_closed_by"] = e["_closed_by"] or e.pop("_twin", None)
            reasons = [e["_closed_by"]] if e["_closed_by"] else e["_notes"]
            for why in reasons:
                book["problems"].setdefault(str(e.get(key)), []).append((e["_file"], why, over))
                book["finding_rows"].append((e["_file"], e["_label"], why, over))
            if "_closed" in e:
                got = e["_closed_by"] or "; ".join(e["_notes"]) or None
                if got != e["_want"]:
                    book["disagree"].append("%s: book says %r, loader found %r" % (e["_label"], e["_want"], got))
        book[kind] = [e for e in book[kind] if not e["_closed_by"]]
    return book


def _read_book_json(path: Path, allow_symlink: bool) -> tuple[object, bool, str | None]:
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return None, False, None
    except OSError as e:
        return None, True, e.strerror or type(e).__name__
    if not allow_symlink and stat.S_ISLNK(st.st_mode):
        return None, True, "is a link, not a plain file"
    if not allow_symlink and not stat.S_ISREG(st.st_mode):
        return None, True, "is not a plain file"
    if not allow_symlink and st.st_nlink > 1:
        return None, True, "has more than one hard link"
    try:
        text = path.read_text(encoding="utf-8")
        return json.loads(text), True, None
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return None, True, "does not parse as UTF-8 JSON"


def _validate_book_top(data: object, expected_scope: str | None) -> str | None:
    if not isinstance(data, dict):
        return "is not a JSON object"
    v = data.get("v")
    if isinstance(v, bool) or v != 1:
        return "v is not 1"
    if expected_scope is None:
        if "scope" in data:
            return "carries a scope key"
    elif data.get("scope") != expected_scope:
        return "scope does not match its anchor"
    for k in ("accounts", "contacts"):
        if k in data and not isinstance(data[k], list):
            return "%s is not a list" % k
    return None


def _run_git(repo: Path, *args: str) -> subprocess.CompletedProcess[bytes] | None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    parent = os.path.dirname(os.path.realpath(repo))
    env["GIT_CEILING_DIRECTORIES"] = parent
    try:
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=10, env=env)
    except (OSError, subprocess.SubprocessError):
        return None


def _scope_custody_faults(anchor: Path) -> list[str]:
    rel = str(SCOPE_BOOK_REL)
    reg_dir = anchor / ".regatta"
    p = anchor / SCOPE_BOOK_REL
    faults: list[str] = []
    try:
        dir_st = os.lstat(reg_dir)
    except OSError:
        return []
    if stat.S_ISLNK(dir_st.st_mode) or not stat.S_ISDIR(dir_st.st_mode):
        return []
    if (stat.S_IMODE(dir_st.st_mode) & 0o077) != 0:
        faults.append(".regatta mode %04o is looser than 0700" % stat.S_IMODE(dir_st.st_mode))
    try:
        st = os.lstat(p)
    except OSError:
        return faults
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode) or st.st_nlink > 1:
        return faults
    if (stat.S_IMODE(st.st_mode) & 0o077) != 0:
        faults.append("mode %04o is looser than 0600" % stat.S_IMODE(st.st_mode))
    top_r = _run_git(anchor, "rev-parse", "--path-format=absolute", "--show-toplevel")
    top = top_r.stdout.decode("utf-8", "replace").strip() if top_r and top_r.returncode == 0 else ""
    if not top or _safe_realpath(top) != _safe_realpath(anchor):
        faults.append("its anchor is not a git checkout")
        return faults
    tr = _run_git(anchor, "ls-files", "--error-unmatch", "--", rel)
    if tr is not None and tr.returncode == 0:
        faults.append("git tracks the file")
    ig = _run_git(anchor, "check-ignore", "-q", "--", rel)
    if ig is None or ig.returncode != 0:
        faults.append("git does not ignore the file")
    return faults


def load_book(
    *,
    reg: dict[str, Any] | None = None,
    torn_reg: bool = False,
    reg_path: str | Path | None = None,
    config_dir: str | Path | None = None,
    projects_dir: str | Path | None = None,
    home: str | Path | None = None,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Read both book files from disk against one registry snapshot."""
    e = os.environ if env is None else env
    hm = _home_of(home, e)
    cfg = config_root(config_dir, env=e, home=hm)
    if reg is None and not torn_reg:
        eff_reg: str | Path = (
            reg_path if reg_path is not None
            else (e["CLAUDE_REPOS_JSON"] if e.get("CLAUDE_REPOS_JSON") else cfg / "wharf" / "repos.json")
        )
        reg, torn_reg = common.read_registry(eff_reg)
    if torn_reg:
        out = compile_book(None, None, ())
        out.update(
            torn_registry=True,
            shared_present=False,
            shared_error=None,
            scope_errors={},
            scope_custody={},
            scope_present=set(),
        )
        return out
    pj = projects_root(projects_dir, cfg, hm, env=e)
    shared_path = cfg / BOOK_REL
    sdata, spresent, serr = _read_book_json(shared_path, allow_symlink=True)
    if spresent and serr is None:
        serr = _validate_book_top(sdata, expected_scope=None)
    shared_dict = sdata if (spresent and serr is None and isinstance(sdata, dict)) else None
    scoped: list[tuple[str, dict[str, Any]]] = []
    scope_errors: dict[str, str] = {}
    scope_custody: dict[str, list[str]] = {}
    scope_present: set[str] = set()
    for sname in sorted(common.confidential_scopes(reg=reg or {})):
        anchor = anchor_checkout(sname, reg, projects_dir=pj, config_dir=cfg)
        if anchor is None:
            continue
        reg_dir = anchor / ".regatta"
        dir_err: str | None = None
        try:
            dir_st: os.stat_result | None = os.lstat(reg_dir)
        except FileNotFoundError:
            dir_st = None
        except OSError as err_os:
            dir_st = None
            dir_err = err_os.strerror or type(err_os).__name__
        if dir_err is not None:
            scope_present.add(sname)
            scope_errors[sname] = dir_err
            continue
        if dir_st is None:
            continue
        if stat.S_ISLNK(dir_st.st_mode):
            scope_present.add(sname)
            scope_errors[sname] = ".regatta is a link, not a plain directory"
            continue
        if not stat.S_ISDIR(dir_st.st_mode):
            scope_present.add(sname)
            scope_errors[sname] = ".regatta is not a directory"
            continue
        p = anchor / SCOPE_BOOK_REL
        cdata, cpresent, cerr = _read_book_json(p, allow_symlink=False)
        if not cpresent:
            continue
        scope_present.add(sname)
        custody = _scope_custody_faults(anchor)
        if custody:
            scope_custody[sname] = custody
        if cerr is None:
            cerr = _validate_book_top(cdata, expected_scope=sname)
        if cerr is not None or not isinstance(cdata, dict):
            scope_errors[sname] = cerr or "does not read"
        else:
            scoped.append((sname, cdata))
    out = compile_book(reg, shared_dict, scoped, home=hm, projects=pj)
    out.update(
        torn_registry=False,
        shared_present=spresent,
        shared_error=serr,
        scope_errors=scope_errors,
        scope_custody=scope_custody,
        scope_present=scope_present,
    )
    return out


# ---------------------------------------------------------------- the decision


def _shape_decision(book: Mapping[str, Any], caller: Caller, target: str) -> Decision:
    mine: list[str] = []
    hidden = 0
    for file_scope, why, over in book["problems"].get(target, []):
        inside = caller.confidential and caller.scope == file_scope
        if file_scope is not None and not inside:
            continue
        if over and not (caller.confidential and caller.scope in over):
            hidden += 1
            continue
        mine.append(why)
    if mine:
        return Decision("; ".join(mine))
    if hidden:
        word = "entry" if hidden == 1 else "entries"
        return Decision("closed: %d %s a confidential scope overrides (check prints the count)" % (hidden, word))
    known = any(lab == target and (f is None or (caller.confidential and caller.scope == f))
                for f, lab in book["labels"])
    return Decision("ok" if known else "no such entry")


def _parse_reply_target(target: object, facts_map: Mapping[str, Any]) -> tuple[bool, str | None]:
    if isinstance(target, Mapping):
        addr = target.get("from")
        passed = (target["authenticated"] is True) if "authenticated" in target else (target.get("auth") == "pass")
    elif isinstance(target, str) and "=" in target:
        fields = dict(f.split("=", 1) for f in target.split(",") if "=" in f)
        addr = fields.get("from")
        passed = (fields["authenticated"].strip().lower() in ("true", "pass")
                  if "authenticated" in fields else (fields.get("auth") == "pass"))
    else:
        addr = facts_map.get("from")
        passed = (facts_map["authenticated"] is True) if "authenticated" in facts_map else (facts_map.get("auth") == "pass")
    if not isinstance(addr, str) or _has_ctrl(addr) or not ADDRESS.fullmatch(addr.strip()):
        return False, None
    return passed, addr.strip()


def _resolve_send_recipients(
    book: Mapping[str, Any],
    caller: Caller,
    target: object,
    channel: str,
) -> tuple[str | None, list[dict[str, Any]]]:
    if isinstance(target, str):
        if "@" in target or ADDRESS.search(target):
            return "refused: a verb takes a name, never an address", []
        names = [n.strip() for n in target.split(";") if n.strip()]
    elif isinstance(target, (list, tuple)):
        if any(not isinstance(n, str) or "@" in n or ADDRESS.search(n) for n in target):
            return "refused: a verb takes a name, never an address", []
        names = [n.strip() for n in target if n.strip()]
    else:
        return "refused: no recipient", []
    if not names:
        return "refused: no recipient", []
    out: list[dict[str, Any]] = []
    for name in names:
        c = find(book["contacts"], "name", name, caller)
        if c is None or channel not in c["handles"]:
            return "no such contact", []
        out.append(c)
    return None, out


def _watch_decision(
    acct: dict[str, Any],
    caller: Caller,
    flags: set[str],
    facts_map: Mapping[str, Any],
) -> Decision:
    public_job = PUBLIC in acct["scopes"]
    if not own(caller, acct) or (public_job and bool(caller.scopes)):
        return Decision("refused: watch runs in the account's own scope", account=acct)
    if "otherhost" in flags:
        return Decision("refused: another host watches this account", account=acct)
    watch_host = acct.get("watch")
    if not isinstance(watch_host, str) or not watch_host.strip():
        return Decision("refused: the account names no watch host", account=acct)
    host = common.host_name().strip().lower()
    if _host_fact_differs(facts_map, host) or not host or watch_host.strip().lower() != host:
        return Decision("refused: another host watches this account", account=acct)
    if "deadcursor" in flags or facts_map.get("dead_cursor"):
        return Decision("refused: the provider no longer honours the cursor", account=acct)
    return Decision("watches", account=acct)


def decide(
    book: Mapping[str, Any],
    caller: Caller,
    verb: str,
    account_id: str = "",
    target: object = "",
    facts: object = None,
    *,
    sends_today: int | None = None,
) -> Decision:
    """Decide whether `caller` may run `verb` on `account_id` and `target`."""
    if facts is None:
        flags: set[str] = set()
        facts_map: Mapping[str, Any] = {}
    elif isinstance(facts, Mapping):
        facts_map = facts
        raw_fl = facts.get("flags") or ()
        flags = (set(raw_fl.split()) if isinstance(raw_fl, str)
                 else (set(raw_fl) if isinstance(raw_fl, (list, tuple, set, frozenset)) else set()))
    elif isinstance(facts, str):
        facts_map, flags = {}, set(filter(None, facts.split()))
    else:
        facts_map, flags = {}, set(facts)  # type: ignore[arg-type]
    if "sends_today" in facts_map:
        sends_today = facts_map["sends_today"]
    if caller.kind == "torn" or book.get("torn_registry"):
        return Decision("check runs" if verb == "check" else "refused: the registry does not read")
    if verb == "check":
        return Decision("check fails: a confidential account's token off its scope's berths" if "offberth" in flags
                        else "check runs")
    if book.get("shared_error"):
        return Decision("refused: comms/book.json does not read")
    if book.get("scope_errors") or "tornbook" in flags:
        return Decision("refused: a confidential scope's book does not read")
    if verb == "shape":
        return _shape_decision(book, caller, str(target))
    acct = find(book["accounts"], "id", account_id, caller) if isinstance(account_id, str) and account_id else None
    if account_id and acct is None:
        return Decision("no such account")
    if verb in HAND:
        if acct is None:
            return Decision("no such account")
        if not caller.attended:
            return Decision("refused: unattended", account=acct)
        if not (caller.terminal or "tty" in flags):
            return Decision("refused: a terminal only", account=acct)
        if verb in ("login", "client-set") and is_conf(acct):
            if ("offberth" in flags or _host_fact_differs(facts_map, common.host_name().strip().lower())
                    or not on_berth(acct, book.get("raw_reg"))):
                return Decision("refused: this host is no berth of the account's scope", account=acct)
        return Decision("runs at the terminal", account=acct)
    if verb == "read":
        return Decision("no such account") if acct is None else Decision(
            "all mail" if acct.get("read") == "all" else "listed threads", account=acct)
    if verb == "drafts":
        return Decision("no such account") if acct is None else Decision("lists drafts", account=acct)
    if verb not in ("send", "reply", "ideas", "watch"):
        return Decision("refused: no such verb")
    if acct is None:
        return Decision("no such account")
    if "yes" in flags or facts_map.get("yes"):
        return Decision("refused: send takes no yes; send --draft #N attended, or Send in the mail app", account=acct)
    if caller.kind == "mixed" or (caller.confidential and not is_conf(acct)):
        return Decision("read only", account=acct)
    if verb == "ideas":
        if is_conf(acct):
            return Decision("refused: a confidential account files no ideas", account=acct)
        return Decision("files ideas" if acct.get("ideas") else "refused: the account names no ideas inbox", account=acct)
    if verb == "watch":
        return _watch_decision(acct, caller, flags, facts_map)
    return _send_or_reply(book, caller, verb, acct, target, flags, facts_map, sends_today)


def _send_or_reply(
    book: Mapping[str, Any],
    caller: Caller,
    verb: str,
    acct: dict[str, Any],
    target: object,
    flags: set[str],
    facts_map: Mapping[str, Any],
    sends_today: int | None,
) -> Decision:
    channel = CHANNEL[acct["rig"]]
    state_map = book.get("state")
    perm_raw = state_map.get("send_permission") if isinstance(state_map, Mapping) else None
    if not isinstance(perm_raw, Mapping):
        perm_raw = book.get("send_permission")
    perm_map = perm_raw if isinstance(perm_raw, Mapping) else {}
    raw_can_send = facts_map["can_send"] if "can_send" in facts_map else perm_map.get(acct["id"], True)
    can_send = (raw_can_send is True) and ("nosend" not in flags)
    unknown = False
    handles: tuple[str, ...] = ()
    if verb == "reply":
        if channel != MAIL:
            return Decision("refused: no such verb", account=acct)
        passed, addr = _parse_reply_target(target, facts_map)
        if addr is None:
            return Decision("refused: the message has no single From address", account=acct)
        c = contact_by_address(book, caller, addr) if passed else None
        recipients = [c] if c else []
        unknown = c is None
        handles = (c["handles"][MAIL],) if c and MAIL in c["handles"] else (addr,)
    else:
        err, recipients = _resolve_send_recipients(book, caller, target, channel)
        if err:
            return Decision(err, account=acct)
        handles = tuple(c["handles"][channel] for c in recipients)
    if caller.confidential and any(not is_conf(c) for c in recipients):
        return Decision("read only", account=acct)
    auto = not unknown and own(caller, acct) and all(c["send"] == "auto" and own(caller, c) for c in recipients)
    under_cap = (not isinstance(sends_today, bool) and isinstance(sends_today, int)
                 and 0 <= sends_today < acct["cap"] and "overcap" not in flags)
    attached = bool(facts_map.get("attached")) or "attach" in flags
    if auto and bool(can_send) and under_cap and not attached:
        return Decision("send", account=acct, recipients=tuple(recipients), handles=handles, unknown_sender=unknown)
    if channel != MAIL:
        verdict = ("send on the owner's word" if caller.attended
                   else "refused: confirm on a messenger is the owner's yes in chat")
        return Decision(verdict, account=acct, recipients=tuple(recipients),
                        handles=handles if caller.attended else (), unknown_sender=unknown)
    return Decision("draft", account=acct, recipients=tuple(recipients), handles=handles, unknown_sender=unknown)


# ---------------------------------------------------------------- views for the CLI verbs


def visible_accounts(book: Mapping[str, Any], caller: Caller, rig: str | None = None) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for a in book["accounts"]:
        if not sees(caller, a):
            continue
        if rig and a["rig"] != rig:
            continue
        out.append({
            "id": str(a["id"]),
            "rig": str(a["rig"]),
            "tier": entry_tier(a),
            "read": str(a.get("read", "listed")),
        })
    return out


def visible_contacts(
    book: Mapping[str, Any],
    caller: Caller,
    channel: str | None = None,
    match: str | None = None,
) -> list[dict[str, Any]]:
    needle = _name_key(match) if match else None
    out: list[dict[str, Any]] = []
    for c in book["contacts"]:
        if not sees(caller, c):
            continue
        if channel and channel not in c["handles"]:
            continue
        if needle and needle not in _name_key(c["name"]):
            continue
        out.append({
            "name": str(c["name"]),
            "send": str(c["send"]),
            "tier": entry_tier(c),
            "channels": [ch for ch in CHANNELS if ch in c["handles"]],
        })
    return out


def check_report(
    caller: Caller | None = None,
    *,
    reg_path: str | Path | None = None,
    config_dir: str | Path | None = None,
    projects_dir: str | Path | None = None,
    home: str | Path | None = None,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Run `comms check`: registry, both book files, closed shapes, custody and default counts."""
    had_caller = caller is not None
    if caller is None:
        caller = caller_scope(reg_path=reg_path, home=home, projects_dir=projects_dir, config_dir=config_dir, env=env)
    checks: list[str] = []
    findings: list[dict[str, Any]] = []
    ready = True
    if caller.kind == "torn":
        checks.append("FAIL  the registry: does not read")
        findings.append({"file": "registry", "entry": None, "why": "does not read"})
        return {"ready": False, "checks": checks, "findings": findings,
                "defaults": {"read": 0, "send": 0}}
    use_reg = (
        caller.reg
        if (not had_caller or (caller.reg is not None and reg_path is None and config_dir is None and env is None))
        else None
    )
    book = load_book(reg=use_reg, torn_reg=False, reg_path=reg_path,
                     config_dir=config_dir, projects_dir=projects_dir, home=home, env=env)
    if book["torn_registry"]:
        checks.append("FAIL  the registry: does not read")
        findings.append({"file": "registry", "entry": None, "why": "does not read"})
        return {"ready": False, "checks": checks, "findings": findings,
                "defaults": {"read": 0, "send": 0}}
    raw_reg = book["raw_reg"]
    scopes_map = (raw_reg or {}).get("scopes") or {}
    conf_n = len(book["reg"]["confidential"])
    if not raw_reg:
        checks.append("ok    the registry: none (every caller open)")
    else:
        checks.append("ok    the registry: %d scopes (%d confidential)" % (len(scopes_map), conf_n))
    if not book["shared_present"]:
        checks.append("owed  the shared book: no comms/book.json in the config dir")
        ready = False
    elif book["shared_error"]:
        why = scrub_pii(str(book["shared_error"]))
        checks.append("FAIL  comms/book.json: %s" % why)
        findings.append({"file": "comms/book.json", "entry": None, "why": why})
        ready = False
    else:
        sh_a = sum(1 for a in book["accounts"] if not is_conf(a))
        sh_c = sum(1 for c in book["contacts"] if not is_conf(c))
        checks.append("ok    comms/book.json: %d accounts, %d contacts" % (sh_a, sh_c))
    ready = _append_scope_file_checks(book, caller, checks, findings) and ready
    ready = _append_shape_checks(book, caller, checks, findings) and ready
    def_r = sum(1 for a in book["accounts"] if sees(caller, a) and a.get("_default_read"))
    def_s = sum(1 for c in book["contacts"] if sees(caller, c) and c.get("_default_send"))
    checks.append("ok    defaults: %d accounts rely on read=listed, %d contacts rely on send=confirm" % (def_r, def_s))
    return {"ready": ready, "checks": checks, "findings": findings,
            "defaults": {"read": def_r, "send": def_s}}


def _append_scope_file_checks(
    book: Mapping[str, Any],
    caller: Caller,
    checks: list[str],
    findings: list[dict[str, Any]],
) -> bool:
    ok = True
    outside_unreadable = 0
    outside_custody = 0
    for sname in sorted(book["scope_present"]):
        inside = caller.confidential and caller.scope == sname
        err = book["scope_errors"].get(sname)
        custody = book["scope_custody"].get(sname) or []
        if inside:
            if err:
                why = scrub_pii(str(err))
                checks.append("FAIL  .regatta/comms.json: %s" % why)
                findings.append({"file": ".regatta/comms.json", "entry": None, "why": why})
                ok = False
            else:
                sc_a = sum(1 for a in book["accounts"] if a.get("_file") == sname)
                sc_c = sum(1 for c in book["contacts"] if c.get("_file") == sname)
                checks.append("ok    .regatta/comms.json: %d accounts, %d contacts" % (sc_a, sc_c))
            for fault in custody:
                checks.append("FAIL  .regatta/comms.json: %s" % fault)
                findings.append({"file": ".regatta/comms.json", "entry": None, "why": fault})
                ok = False
        else:
            if err:
                outside_unreadable += 1
                ok = False
            if custody:
                outside_custody += 1
                ok = False
    if outside_unreadable:
        msg = "%d confidential scope book(s) do not read" % outside_unreadable
        checks.append("FAIL  scope books: %s" % msg)
        findings.append({"file": "confidential", "entry": None, "why": msg})
    if outside_custody:
        msg = "%d confidential scope book(s) fail custody or git ignore" % outside_custody
        checks.append("FAIL  scope books: %s" % msg)
        findings.append({"file": "confidential", "entry": None, "why": msg})
    return ok


def _append_shape_checks(
    book: Mapping[str, Any],
    caller: Caller,
    checks: list[str],
    findings: list[dict[str, Any]],
) -> bool:
    ok = True
    hidden = 0
    for file_scope, label, why, over in book["finding_rows"]:
        inside = caller.confidential and caller.scope == file_scope
        if file_scope is not None and not inside:
            continue
        if over and not (caller.confidential and caller.scope in over):
            hidden += 1
            ok = False
            continue
        fname = ".regatta/comms.json" if file_scope is not None else "comms/book.json"
        clean_why = scrub_pii(why)
        checks.append("FAIL  %s %s: %s" % (fname, label, clean_why))
        findings.append({"file": fname, "entry": label, "why": clean_why})
        ok = False
    if hidden:
        word = "entry" if hidden == 1 else "entries"
        msg = "%d %s a confidential scope overrides" % (hidden, word)
        checks.append("FAIL  comms/book.json: %s" % msg)
        findings.append({"file": "comms/book.json", "entry": None, "why": msg})
    return ok
