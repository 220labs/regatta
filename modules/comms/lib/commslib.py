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

import datetime
import email.utils
import fnmatch
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, NamedTuple, Sequence

_LIB_DIR = str(Path(__file__).resolve().parent)
if _LIB_DIR not in sys.path:
    sys.path.insert(0, _LIB_DIR)  # cq: path-load commslib finds find_core and comms_state beside itself
if "common" not in sys.modules:
    import find_core  # noqa: E402
    sys.path.insert(0, find_core.hooks())  # cq: path-load the core's hooks dir holds common
import common  # noqa: E402
import comms_state  # noqa: E402
import comms_reply  # noqa: E402
import comms_switch  # noqa: E402
from comms_reply import NoCall, closed_account, machine_mail, mail_cpu, reply_calls, same_account  # noqa: E402,F401
from comms_state import (  # noqa: E402
    ADDRESS,
    BOOK_REL,
    CHANNEL,
    CHANNELS,
    COMMS_STATE_REL,
    GROUP,
    MAIL,
    MAIL_RIGS,
    NUMBERISH,
    PERSON_KEY,
    PHONE_IN_TEXT,
    PROPOSAL_ID,
    PUBLIC,
    RIG_DIR,
    SALT_REL,
    SCOPE_BOOK_REL,
    Refused,
    accept_proposal,
    account_key,
    account_paths,
    add_contact,
    anchor_checkout,
    card_summaries,
    config_root,
    drafts_summary,
    ensure_salt,
    entry_tier,
    find_proposal,
    hash_recipients,
    hash_text,
    is_conf,
    is_numberish,
    list_drafts,
    list_proposals,
    log_send,
    on_berth,
    projects_root,
    read_salt,
    record_draft,
    record_proposal,
    refresh_card,
    remove_contact,
    scope_berths,
    scrub_address,
    scrub_pii,
    sees,
    sends_report,
    sends_today_count,
    sent_message_ids,
    set_contact_send,
    settle_send,
    state_root,
    update_draft_status,
)

API = 1
IMESSAGE = CHANNEL["imessage"]
DEFAULT_CAP = 10
NEEDS_YES = "refused: confirm on a messenger is the owner's yes in chat"
AUTHSERV = {"gmail": "mx.google.com", "outlook": None}  # Microsoft's own field carries no authserv-id
ACCOUNT_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,30}")
HAND = frozenset({"login", "client-set", "logout", "contact-accept", "migrate-apply"})
HAND_NO_ACCT = frozenset({"contact-accept", "migrate-apply"})
_UNSET = object()

_has_ctrl = comms_state.has_ctrl
_fold = comms_state.fold_text
_sub_folded = comms_state.sub_folded
_safe_word = comms_state.safe_word
_has_label_ctrl = comms_state.has_label_ctrl
_bad_label_text = comms_state.bad_label_text
_numberish_whole = comms_state.numberish_whole
_home_of = comms_state.home_of
_safe_realpath = comms_state.safe_realpath
_safe_isdir = comms_state.safe_isdir
_run_git = comms_state.run_git
_name_key = comms_state.name_key
_messenger_handle_key = comms_state.messenger_handle_key
_addr_key = comms_state.addr_key
find = comms_state.find_entry
_BIDI = comms_state._BIDI
_SCRUB_ADDRESS = comms_state._SCRUB_ADDRESS
_SCRUB_AT = comms_state._SCRUB_AT
_GLUED_DIGITS = comms_state._GLUED_DIGITS
_LONG_DIGITS = comms_state._LONG_DIGITS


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


def _scrub_label_part(raw: str) -> str:
    s = "".join(" " if c in "\r\n\t" else c for c in (raw or "")
                if c in "\r\n\t" or not unicodedata.category(c).startswith("C"))
    s = _sub_folded(_SCRUB_ADDRESS, " … ", s)
    s = _sub_folded(_SCRUB_AT, " … ", s)
    s = _sub_folded(_GLUED_DIGITS, " … ", s)
    s = _sub_folded(PHONE_IN_TEXT, " … ", s)
    s = _sub_folded(_LONG_DIGITS, " … ", s)
    s = " ".join(s.split())
    return "…" if is_numberish(s) else s


def sender_label(display: str, address: str) -> str:
    """Display name and domain for an unknown sender, cut to 40 chars, never an address or number."""
    clean = _scrub_label_part(display or "")
    raw_dom = address.rsplit("@", 1)[1].lower() if "@" in (address or "") else ""
    dom = _scrub_label_part(raw_dom)
    out = ("%s (%s)" % (clean, dom) if clean and dom else clean or dom or "unknown")
    out = "".join(c for c in out if not unicodedata.category(c).startswith("C"))
    return scrub_pii(out[:40]).strip() or "unknown"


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


def _host_fact_differs(facts_map: Mapping[str, Any], real: str) -> bool:
    """A `host` fact only narrows (R10): one that names another host than this one refuses; it never stands in
    for the real host, so a berth or watch host named in facts never widens a check."""
    if "host" not in facts_map or facts_map["host"] is None:
        return False
    raw = facts_map["host"]
    return (raw if isinstance(raw, str) else str(raw)).strip().lower() != real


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


# ---------------------------------------------------------------- the signature: who wrote this message

# The owner's rule (2026-12-08): every message an agent sends through a comms rig carries the robot's signature,
# so a reader never takes it for the owner's own words. Three config keys under `<config>/comms/`, all optional
# (the overlay's `bootstrap.sh` writes one word per line, so `signature` joins its lines with a space and
# `signoffs` splits entries on `|`):
#   signature           non-blank lines joined with a space; a file that exists and is empty turns it off
#   signature-unsigned  scope names (one per line or whitespace-separated) whose messages go out unsigned
#   signoffs            fixed sign-offs of other systems, `|`-separated (or one multi-word line each)
# Never signed, so that ours is never added over a sign-off that already speaks for the sender:
# - Household: it keeps its own sign-off, so ours must never be added there. When `signature-unsigned` is absent,
#   any registry scope named `household` or listing a non-glob `household` repo is exempt by default, so a host
#   whose overlay has not written `signature-unsigned` yet still leaves household unsigned; `signature-unsigned`
#   overrides that default (an empty file leaves no scope exempt). A caller is household when any scope it
#   resolves to (its cwd/session scopes from `caller_scope`, or the scopes of the account the decision resolved)
#   is exempt: one household scope among several still keeps the message unsigned.
# - A text that already ends in a fixed sign-off of another system (`KNOWN_SIGNOFFS`, `comms/signoffs`), such as a
#   bot's loop-guard marker where appending our signature after it would hide the marker.
# A caller that names no scope (open outside every scope, mixed, torn, an unreadable registry) is not household
# and signs: an unknown scope fails toward the robot's tag, never away from it. Comms rigs send mail and
# messages only: nothing that goes to git or GitHub is signed here.
SIGNATURE_KEY = "signature"
SIGNATURE_UNSIGNED_KEY = "signature-unsigned"
SIGNOFFS_KEY = "signoffs"
HOUSEHOLD_REPO = "household"
DEFAULT_SIGNATURE = "🤖 sent by an agent"
DEFAULT_UNSIGNED_SCOPES: tuple[str, ...] = ()
KNOWN_SIGNOFFS: tuple[str, ...] = ()


def _comms_config_read(
    name: str,
    config_dir: Path | str | None = None,
    env: Mapping[str, str] | None = None,
    home: Path | str | None = None,
) -> tuple[list[str] | None, str | None]:
    """`(lines, why)` for `<config>/comms/<name>`: stripped non-blank lines and `None`; `(None, None)` when truly
    absent; `(None, why)` when present (a dangling link on the file or its way, or a non-plain file, included) or
    blocked and unreadable as UTF-8."""
    path = config_root(config_dir, env=env, home=home) / "comms" / name
    try:
        os.lstat(path)
    except FileNotFoundError:
        try:
            dangling = any(os.path.islink(p) and not os.path.exists(p) for p in path.parents)
        except OSError as e:
            return None, e.strerror or type(e).__name__
        return (None, "dangling link") if dangling else (None, None)
    except OSError as e:
        return None, e.strerror or type(e).__name__
    try:
        target_st = os.stat(path)
    except FileNotFoundError:
        return None, "dangling link"
    except OSError as e:
        return None, e.strerror or type(e).__name__
    if not stat.S_ISREG(target_st.st_mode):
        return None, "not a plain file"
    try:
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK), encoding="utf-8-sig") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return None, "not a plain file"
            text = stream.read()
    except UnicodeDecodeError:
        return None, "not UTF-8"
    except OSError as e:
        return None, e.strerror or type(e).__name__
    return [ln.strip() for ln in text.splitlines() if ln.strip()], None


def _scope_names(scope: object) -> list[str]:
    """Scope names from whatever a rig has at hand: a name, a Caller, a Decision (its account's scopes), an
    account or contact entry (its `scopes`), or a sequence of those. Anything else names nothing."""
    if scope is None:
        return []
    if isinstance(scope, Caller):
        return list(scope.scopes)
    if isinstance(scope, Decision):
        return _scope_names(scope.account)
    if isinstance(scope, str):
        return [scope]
    if isinstance(scope, Mapping):
        return _scope_names(scope.get("scopes"))
    if isinstance(scope, (list, tuple, set, frozenset)):
        return [n for item in scope for n in _scope_names(item)]
    return []


def _caller_regs(scope: object) -> list[Mapping[str, Any]]:
    if isinstance(scope, Caller):
        return [scope.reg] if isinstance(scope.reg, Mapping) else []
    if isinstance(scope, (list, tuple, set, frozenset)):
        return [r for item in scope for r in _caller_regs(item)]
    return []


def _has_torn_caller(scope: object) -> bool:
    if isinstance(scope, Caller):
        return scope.kind == "torn"
    if isinstance(scope, (list, tuple, set, frozenset)):
        return any(_has_torn_caller(item) for item in scope)
    return False


def _is_household_repo_entry(entry: object) -> bool:
    if not isinstance(entry, str) or not entry.strip() or _has_ctrl(entry) or common.is_glob(entry):
        return False
    tail = entry.strip().rstrip("/").rsplit("/", 1)[-1]
    return tail.casefold() == HOUSEHOLD_REPO


def _registry_household_scopes(reg: Mapping[str, Any] | None) -> frozenset[str]:
    if not isinstance(reg, Mapping):
        return frozenset()
    scopes = reg.get("scopes")
    if not isinstance(scopes, Mapping):
        return frozenset()
    out: set[str] = set()
    for name, sc in scopes.items():
        if not isinstance(name, str) or not name.strip() or not isinstance(sc, Mapping):
            continue
        folded = name.strip().casefold()
        if folded == HOUSEHOLD_REPO:
            out.add(folded)
            continue
        ms = sc.get("repos")
        if isinstance(ms, list) and any(_is_household_repo_entry(m) for m in ms):
            out.add(folded)
    return frozenset(out)


def _registry_for_unsigned(
    config_dir: Path | str | None = None,
    env: Mapping[str, str] | None = None,
    home: Path | str | None = None,
) -> dict[str, Any] | None:
    if env is not None:
        reg_path: str | Path = (
            env["CLAUDE_REPOS_JSON"] if env.get("CLAUDE_REPOS_JSON")
            else config_root(config_dir, env=env, home=home) / "wharf" / "repos.json"
        )
    elif config_dir is None and home is None and os.environ.get("CLAUDE_REPOS_JSON"):
        reg_path = os.environ["CLAUDE_REPOS_JSON"]
    else:
        reg_path = config_root(config_dir, env=env, home=home) / "wharf" / "repos.json"
    reg, torn = common.read_registry(reg_path)
    return reg if not torn and isinstance(reg, dict) else None


def unsigned_scopes(
    config_dir: Path | str | None = None,
    env: Mapping[str, str] | None = None,
    home: Path | str | None = None,
) -> frozenset[str]:
    """The scope names whose messages go out unsigned (household), case-folded."""
    lines, why = _comms_config_read(SIGNATURE_UNSIGNED_KEY, config_dir, env, home)
    if why is not None:
        return frozenset()
    if lines is not None:
        if any(_has_ctrl(ln) for ln in lines):
            return frozenset()
        return frozenset(w.casefold() for ln in lines for w in ln.split())
    base = frozenset(n.casefold() for n in DEFAULT_UNSIGNED_SCOPES)
    return base | _registry_household_scopes(_registry_for_unsigned(config_dir, env, home))


def is_household(
    scope: object = None,
    *,
    config_dir: Path | str | None = None,
    env: Mapping[str, str] | None = None,
    home: Path | str | None = None,
) -> bool:
    """True when any scope `scope` names is one of the unsigned (household) scopes."""
    names = {n.casefold() for n in _scope_names(scope)}
    if not names:
        return False
    if _has_torn_caller(scope):  # a torn caller signs, whichever branch below would answer
        return False
    lines, why = _comms_config_read(SIGNATURE_UNSIGNED_KEY, config_dir, env, home)
    if why is not None:
        return False
    if lines is not None:
        if any(_has_ctrl(ln) for ln in lines):
            return False
        return bool(names & {w.casefold() for ln in lines for w in ln.split()})
    exempt = {n.casefold() for n in DEFAULT_UNSIGNED_SCOPES}
    regs = _caller_regs(scope)
    if regs:
        for reg in regs:
            exempt |= _registry_household_scopes(reg)
    else:
        exempt |= _registry_household_scopes(_registry_for_unsigned(config_dir, env, home))
    return bool(names & exempt)


def signature(
    scope: object = None,
    *,
    mentions: bool = True,
    config_dir: Path | str | None = None,
    env: Mapping[str, str] | None = None,
    home: Path | str | None = None,
) -> str:
    """The signature to append for a message in `scope`: "" for household or when the owner turned it off
    (`comms/signature` present and empty), else the configured line (joined across lines with spaces), else
    `DEFAULT_SIGNATURE`. `mentions=False` drops `@` before a handle, for a channel that would link
    `@acct-robot` as a mention of `@acct` (Telegram usernames have no hyphen): `🤖 acct-robot`."""
    if is_household(scope, config_dir=config_dir, env=env, home=home):
        return ""
    lines, why = _comms_config_read(SIGNATURE_KEY, config_dir, env, home)
    if why is not None or lines is None:
        line = DEFAULT_SIGNATURE
    elif not lines:
        return ""
    else:
        joined = " ".join(lines)
        line = DEFAULT_SIGNATURE if _has_label_ctrl(joined) else joined
    # only an `@` that opens a handle: one inside a word (an e-mail address) stays
    return re.sub(r"(?<!\w)[@\uff20\ufe6b]+(?=\w)", "", line) if not mentions else line


def signoffs(
    config_dir: Path | str | None = None,
    env: Mapping[str, str] | None = None,
    home: Path | str | None = None,
) -> tuple[str, ...]:
    """Fixed sign-offs of other systems (`KNOWN_SIGNOFFS` plus `<config>/comms/signoffs`).
    `comms/signoffs` splits entries on `|` so multi-word markers survive the overlay's one-word-per-line
    split; a hand-written file with one multi-word marker per line (no `|`) reads line by line too."""
    lines, why = _comms_config_read(SIGNOFFS_KEY, config_dir, env, home)
    extra: list[str] = []
    if why is None and lines:
        if any(" " in ln for ln in lines):
            raw = [part.strip() for ln in lines for part in ln.split("|")]
        else:
            raw = [part.strip() for part in " ".join(lines).split("|")]
        extra = [item for item in raw if item and not _has_label_ctrl(item)]
    return tuple(dict.fromkeys((*KNOWN_SIGNOFFS, *extra)))


def _ends_in_signoff(
    body: str,
    config_dir: Path | str | None = None,
    env: Mapping[str, str] | None = None,
    home: Path | str | None = None,
) -> bool:
    return any(body.endswith(so) for so in signoffs(config_dir, env, home))


def sign(
    text: str,
    scope: object = None,
    *,
    mentions: bool = True,
    config_dir: Path | str | None = None,
    env: Mapping[str, str] | None = None,
    home: Path | str | None = None,
) -> str:
    """`text` with a blank line and the signature appended. Idempotent: a text that already ends in the
    signature comes back unchanged, so a draft or a retry never signs twice; so does one that already ends in
    another system's fixed sign-off (KNOWN_SIGNOFFS, `comms/signoffs`). A rig never calls this for a note to
    self (`send --self`): that is the owner's own channel and stays unsigned."""
    sig = signature(scope, mentions=mentions, config_dir=config_dir, env=env, home=home)
    body = text.rstrip()
    if not sig or not body or body.endswith(sig) or _ends_in_signoff(body, config_dir, env, home):
        return text
    if not mentions:
        raw_sig = signature(scope, mentions=True, config_dir=config_dir, env=env, home=home)
        if raw_sig and raw_sig != sig and body.endswith(raw_sig):
            return body[:-len(raw_sig)] + sig + text[len(body):]
    return body + "\n\n" + sig


# ---------------------------------------------------------------- the book: two file shapes, closed by shape


def own(caller: Caller, entry: Mapping[str, Any]) -> bool:
    return PUBLIC in entry["scopes"] or any(s in entry["scopes"] for s in caller.scopes)


def contact_by_address(book: Mapping[str, Any], caller: Caller, address: str) -> dict[str, Any] | None:
    hits = [c for c in book["contacts"]
            if _addr_key(c["handles"].get(MAIL, "")) == _addr_key(address) and sees(caller, c)]
    hits.sort(key=lambda c: not is_conf(c))
    return hits[0] if hits else None


def _scopes_check(
    entry: dict[str, Any],
    file_scope: str | None,
    reg_info: Mapping[str, set[str]],
) -> tuple[str | None, list[str]]:
    scopes = entry.get("scopes")
    if not (isinstance(scopes, list) and scopes and all(isinstance(s, str) for s in scopes)):
        return "no scopes", []
    if file_scope is not None:
        return (None, []) if scopes == [file_scope] else ("an entry of another scope in a scope's file", [])
    if any(s in reg_info["confidential"] for s in scopes):
        return "a confidential scope's entry in the shared file", []
    known = [s for s in scopes if s == PUBLIC or s in reg_info["open"]]
    if not known:
        return "no scope the registry holds", []
    dropped = [s for s in scopes if s != PUBLIC and s not in reg_info["open"]]
    notes: list[str] = []
    if dropped:
        words = ", ".join(_safe_word(s) for s in dropped)
        notes.append("unknown scope dropped: %s" % words)
    entry["scopes"] = known
    return None, notes


def scopes_problem(entry: dict[str, Any], file_scope: str | None, reg_info: Mapping[str, set[str]]) -> str | None:
    why, _ = _scopes_check(entry, file_scope, reg_info)
    return why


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
    if scrub_pii(a["id"]) != a["id"] or is_numberish(a["id"]):
        return "an id shaped like a number", []
    if not isinstance(a.get("rig"), str) or a["rig"] not in CHANNEL:
        return "an unknown rig", []
    why, notes = _scopes_check(a, file_scope, reg_info)
    if why:
        return why, []
    if CHANNEL[a["rig"]] == MAIL and not (
        isinstance(a.get("address"), str) and not _has_ctrl(a["address"]) and ADDRESS.fullmatch(a["address"])
    ):
        return "a mail account with no address", []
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
        elif file_scope is None and any(_playbook_inside(pb, cs, raw_reg, hm, pj) for cs in reg_info["confidential"]):
            notes.append("playbook inside a confidential scope's paths: no reply call")
            del a["playbook"]
    return None, notes


def _has_label_ctrl(s: str) -> bool:
    """A name's or handle's own rule: control, surrogate, private and unassigned characters, and direction
    controls; format characters such as ZWJ (an emoji sequence) or a soft hyphen are a name's own."""
    return bool(_BIDI.search(s)) or any(unicodedata.category(c) in ("Cc", "Cs", "Co", "Cn") for c in s)


def _bad_label_text(s: object) -> bool:
    if not (isinstance(s, str) and s.strip()) or _has_label_ctrl(s):
        return True
    folded = _fold(s)
    return ("@" in folded or bool(ADDRESS.search(folded))
            or bool(PHONE_IN_TEXT.search(folded)) or bool(_GLUED_DIGITS.search(folded))
            or _numberish_whole(s))


def _numberish_whole(s: str) -> bool:
    """policy.py's whole-text rule: a name or handle made of digits and separators, a date shape included."""
    t = _fold(s).strip()
    return bool(t and any(c.isdigit() for c in t) and NUMBERISH.fullmatch(t))


def _reads_as_date(raw: object) -> bool:
    """`admin_yes`: the day a server's admin said yes, as YYYY-MM-DD. A present value that does not read
    closes the entry: a confidential scope's channel reads only with a yes the owner wrote down."""
    if not isinstance(raw, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", raw):
        return False
    try:
        datetime.date.fromisoformat(raw)
    except ValueError:
        return False
    return True


def contact_problems(
    c: dict[str, Any],
    file_scope: str | None,
    reg_info: Mapping[str, set[str]],
) -> tuple[str | None, list[str]]:
    if isinstance(c.get("name"), str) and _BIDI.search(c["name"]):
        return "a name holding a direction control", []
    if _bad_label_text(c.get("name")):
        return "a name shaped like an address or a number", []
    c["name"] = c["name"].strip()
    why, notes = _scopes_check(c, file_scope, reg_info)
    if why:
        return why, []
    kind = c.get("kind", "person")
    if not isinstance(kind, str) or kind not in ("person", "group"):
        return "an unknown kind", []
    c["kind"] = kind
    if "admin_yes" in c:
        if kind != "group":
            notes.append("admin_yes on a person: dropped")
            del c["admin_yes"]
        elif not _reads_as_date(c["admin_yes"]):
            return "an admin_yes that is no date", []
    raw_handles = c.get("handles")
    if not (isinstance(raw_handles, dict) and raw_handles):
        return "no handle", []
    handles = dict(raw_handles)
    c["handles"] = handles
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
        elif ch == IMESSAGE and PERSON_KEY.fullmatch(h):
            continue  # a digest: its digit runs are no phone number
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


def _contact_handles_map(c: Mapping[str, Any]) -> Mapping[str, Any]:
    h = c.get("handles")
    return h if isinstance(h, Mapping) else {}


def _same_handle(ch: str, h1: str, h2: object) -> bool:
    if not isinstance(h2, str) or not h2.strip():
        return False
    if ch == MAIL:
        return _addr_key(h1) == _addr_key(h2)
    return _messenger_handle_key(h1) == _messenger_handle_key(h2)


def foreign_handles(book: Mapping[str, Any], caller: Caller, channel: str) -> list[str]:
    """The handles on `channel` that a confidential scope the caller is not inside lists, a closed contact's too:
    a rig hides what they name in every mode (spec/book.md, "Hidden outside its scope")."""
    return [h for scope, ch, h in book["scope_handles"]
            if ch == channel and not (caller.confidential and caller.scope == scope)]


def _one_spelling(box: str) -> str:
    """An address as two spellings of it compare: no quotes round the local part, the domain in its ASCII form.

    Each label is put in punycode as it is written: Python's `idna` codec is IDNA 2003, which reads a sharp s as `ss`,
    another domain today. One character is lowercased at a time: a whole Greek word would end in another sigma."""
    local, _, domain = box.replace('"', "").rpartition("@")
    try:
        if len(domain) < 256 and not domain.isascii():
            labels = (unicodedata.normalize("NFC", "".join(ch.lower() for ch in label))
                      for label in re.split("[.\u3002\uff0e\uff61]", domain))
            domain = ".".join(label if label.isascii() else "xn--" + label.encode("punycode").decode("ascii")
                              for label in labels)
    except UnicodeError:
        pass  # no domain name: compared as it stands
    return _addr_key(local + "@" + domain)


def _addresses_in(texts: Iterable[str]) -> set[str]:
    """Every address in some header values, by its spelling and as a parser reads it: a field one of them cannot read
    still names its people. A lone `@`, as in a name, is no address. Marks nobody sees, which a paste brings along, are
    left out, and full-width letters read as plain ones. Each value is parsed alone: a broken one empties the whole answer."""
    values = [unicodedata.normalize("NFKC", "".join(ch for ch in text if unicodedata.category(ch) != "Cf")) for text in texts]
    found = {word.strip("'.") for text in values for form in (text, text.replace('"', ""))
             for word in re.split(r'[\s<>,;:"()\[\]]+', form) if "@" in word}
    for value in values:
        try:
            found.update(box for _name, box in email.utils.getaddresses([value]) if box)
        except (ValueError, TypeError, LookupError, RecursionError):
            continue
    return {_one_spelling(box) for box in found if all(box.rpartition("@")[::2])}


def mail_hidden(book: Mapping[str, Any], caller: Caller, acct: Mapping[str, Any], *,
                wrote: Sequence[str], to: Sequence[str], sent: bool) -> bool:
    """Whether a message is another scope's: one of its contacts wrote it, or the owner wrote it to one of them.

    `wrote` holds the From and Sender values, `to` the To, Cc and Bcc ones, and `sent` says the provider files it as
    sent; mail from any account the book lists, a closed one too, is the owner's as well, a copy one of them got
    included. Another person's message to such a contact is not hidden. No proof of the sender is asked: a forged one
    hides too. The account's own address is never a hidden one, as a chat with yourself is none on a messenger."""
    shut = _addresses_in(foreign_handles(book, caller, MAIL)) - _addresses_in([str(acct["address"])])
    if not shut:
        return False
    writers = _addresses_in(wrote)
    owner = _addresses_in([str(acct["address"]), *book["own_addresses"]])
    return bool(shut & (writers | _addresses_in(to) if sent or owner & writers else writers))


def _mark_twins(book: dict[str, Any]) -> None:
    for kind, key in (("accounts", "id"), ("contacts", "name")):
        live = [e for e in book[kind] if not e["_closed_by"]]
        for e in live:
            if any(o is not e and o["_file"] == e["_file"]
                   and _name_key(o.get(key)) == _name_key(e.get(key)) for o in live):
                e["_twin"] = "a%s %s two %s share" % ("n" if key == "id" else "", key, kind)
    live_contacts = [c for c in book["contacts"] if not c["_closed_by"]]
    conf_contacts = [c for c in book["contacts"] if c["_file"] is not None]
    for c in live_contacts:
        for ch, h in c["handles"].items():
            same_file = [o for o in live_contacts
                         if o is not c and o["_file"] == c["_file"] and _same_handle(ch, h, o["handles"].get(ch))]
            if same_file and ch == MAIL:
                c["_twin"] = "a mail handle two contacts share"
                c.pop("_over", None)
                break
            if c["_file"] is None and "_twin" not in c:
                over = frozenset(o["_file"] for o in conf_contacts
                                 if _same_handle(ch, h, _contact_handles_map(o).get(ch)))
                if over:
                    c["_twin"] = "a %s handle a confidential scope's book also lists: the scope's stands" % ch
                    c["_over"] = over
    live_accts = [a for a in book["accounts"] if not a["_closed_by"]]
    conf_accts = [a for a in book["accounts"] if a["_file"] is not None and isinstance(a.get("id"), str)]
    for a in live_accts:
        if a["_file"] is None and "_twin" not in a:
            over = frozenset(o["_file"] for o in conf_accts if _name_key(o["id"]) == _name_key(a["id"]))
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
        "state": {},
        "configured_rigs": set(),
        "scope_handles": [],
        "own_addresses": [],
        "closed_contacts": [],
    }
    files: list[tuple[str | None, dict[str, Any]]] = [
        (None, shared if shared is not None else {"v": 1, "accounts": [], "contacts": []})
    ] + list(scoped)
    for file_scope, f in files:
        for kind, key in (("accounts", "id"), ("contacts", "name")):
            items = f.get(kind)
            if not isinstance(items, list):
                continue
            for raw_idx, raw_e in enumerate(items):
                if not isinstance(raw_e, dict):
                    label = _safe_word(raw_e)
                    nkey = (kind, _name_key(label))
                    book["labels"].add((file_scope, kind, _name_key(label)))
                    book["problems"].setdefault(nkey, []).append((file_scope, "not an object", frozenset()))
                    book["finding_rows"].append((file_scope, label, "not an object", frozenset()))
                    continue
                e, want = dict(raw_e), raw_e.get("_closed")
                # Raw marks, taken before any closure: a near-miss rig ("WhatsApp ") or a closed
                # scope contact must still switch a rig to the book and still hide its chat,
                # and mail from a closed account is still the owner's (`mail_hidden`).
                if kind == "accounts" and isinstance(e.get("rig"), str):
                    book["configured_rigs"].add(e["rig"].strip().casefold())
                if kind == "accounts" and isinstance(e.get("address"), str):
                    book["own_addresses"].append(e["address"])
                if kind == "contacts" and file_scope is not None and isinstance(e.get("handles"), dict):
                    book["scope_handles"].extend((file_scope, ch, h) for ch, h in e["handles"].items()
                                                 if isinstance(ch, str) and isinstance(h, str))
                for internal_k in ("_twin", "_over", "_file", "_closed_by", "_notes",
                                   "_want", "_label", "_default_read", "_default_send", "_index"):
                    e.pop(internal_k, None)
                e["_file"] = file_scope
                e["_index"] = raw_idx  # its place in its file's list: an edit changes exactly this entry
                raw_val = e.get(key)
                if kind == "accounts":
                    closed, notes = account_problems(e, file_scope, reg_info, raw_reg, home, projects)
                else:
                    closed, notes = contact_problems(e, file_scope, reg_info)
                label = _safe_word(e.get(key) if not closed else raw_val) if raw_val is not None else "(unnamed)"
                raw_label = str(e.get(key) if not closed else raw_val)
                book["labels"].add((file_scope, kind, _name_key(raw_label)))
                e["_closed_by"], e["_notes"], e["_want"], e["_label"] = closed, notes, want, label
                e["_shape_key"] = (kind, _name_key(raw_label))
                book[kind].append(e)
    _mark_twins(book)
    for kind, _key in (("accounts", "id"), ("contacts", "name")):
        for e in book[kind]:
            over = e.pop("_over", frozenset())
            nkey = e.pop("_shape_key")
            e["_closed_by"] = e["_closed_by"] or e.pop("_twin", None)
            reasons = [e["_closed_by"]] if e["_closed_by"] else e["_notes"]
            for why in reasons:
                book["problems"].setdefault(nkey, []).append((e["_file"], why, over))
                book["finding_rows"].append((e["_file"], e["_label"], why, over))
            if "_closed" in e:
                got = e["_closed_by"] or "; ".join(e["_notes"]) or None
                if got != e["_want"]:
                    book["disagree"].append("%s: book says %r, loader found %r" % (e["_label"], e["_want"], got))
        if kind == "contacts":  # `add_contact` meets these in the file, so a rig that proposes must see them
            book["closed_contacts"] = [e for e in book[kind] if e["_closed_by"]]
        book[kind] = [e for e in book[kind] if not e["_closed_by"]]
    return book


def _read_book_json(path: Path, allow_symlink: bool) -> tuple[object, bool, str | None]:
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return None, False, None
    except OSError as e:
        return None, True, e.strerror or type(e).__name__
    if not allow_symlink:
        if stat.S_ISLNK(st.st_mode):
            return None, True, "is a link, not a plain file"
        if not stat.S_ISREG(st.st_mode):
            return None, True, "is not a plain file"
        if st.st_nlink > 1:
            return None, True, "has more than one hard link"
    else:
        try:
            target_st = os.stat(path)
        except FileNotFoundError:
            return None, True, "is a broken link"
        except OSError as e:
            return None, True, e.strerror or type(e).__name__
        if not stat.S_ISREG(target_st.st_mode):
            return None, True, "is not a plain file"
    try:
        # A shared book may be an overlay link, but its opened target must be regular too.
        # NONBLOCK prevents a FIFO (including one swapped in after lstat) waiting for a writer.
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK), encoding="utf-8") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                return None, True, "is not a plain file"
            text = stream.read()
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


def _scope_dir_check(anchor: Path) -> tuple[bool, str | None]:
    """Whether the scope's `.regatta` is a plain folder; `(False, None)` when there is none."""
    try:
        dir_st = os.lstat(anchor / ".regatta")
    except FileNotFoundError:
        return False, None
    except OSError as err_os:
        return False, err_os.strerror or type(err_os).__name__
    if stat.S_ISLNK(dir_st.st_mode):
        return False, ".regatta is a link, not a plain directory"
    if not stat.S_ISDIR(dir_st.st_mode):
        return False, ".regatta is not a directory"
    return True, None


class _ScopeFile(NamedTuple):
    """One scope's book file as it stands: `anchor` None with no `error` is a checkout not on this host."""

    anchor: Path | None
    found: bool = False
    data: dict[str, Any] | None = None
    error: str | None = None


def _read_scope_file(sname: str, reg: dict[str, Any] | None, pj: Path, cfg: Path) -> _ScopeFile:
    sc = ((reg or {}).get("scopes") or {}).get(sname)
    members = common.scope_members(sc, (reg or {}).get("repos") or {}) if isinstance(sc, dict) else []
    if members and isinstance(members[0], str) and _has_ctrl(members[0]):
        return _ScopeFile(None, error="anchor key holds a control or format character")
    anchor = anchor_checkout(sname, reg, projects_dir=pj, config_dir=cfg)
    if anchor is None:
        # A checkout not on this host adds nothing; one that is there but does not read (a link
        # whose target moved) would drop the scope's handles, and hidden chats with them.
        torn = comms_state.anchor_unreadable(comms_state.anchor_path(sname, reg, projects_dir=pj, config_dir=cfg))
        return _ScopeFile(None, error="anchor checkout does not read" if torn else None)
    ok, err = _scope_dir_check(anchor)
    if not ok:
        return _ScopeFile(anchor, error=err)
    data, found, err = _read_book_json(anchor / SCOPE_BOOK_REL, allow_symlink=False)
    if found and err is None:
        err = _validate_book_top(data, expected_scope=sname)
    return _ScopeFile(anchor, found, data if err is None and isinstance(data, dict) else None, err)


def _load_scope_books(
    reg: dict[str, Any] | None,
    pj: Path,
    cfg: Path,
) -> tuple[list[tuple[str, dict[str, Any]]], dict[str, str], dict[str, list[str]], set[str], dict[str, set[str]]]:
    scoped: list[tuple[str, dict[str, Any]]] = []
    scope_errors: dict[str, str] = {}
    scope_custody: dict[str, list[str]] = {}
    scope_present: set[str] = set()
    anchor_owners: dict[str, list[str]] = {}
    for sname in sorted(common.confidential_scopes(reg=reg or {})):
        file = _read_scope_file(sname, reg, pj, cfg)
        real_a = _safe_realpath(file.anchor) if file.anchor is not None else None
        if real_a is not None:
            anchor_owners.setdefault(real_a, []).append(sname)
        if file.found or file.error is not None:
            scope_present.add(sname)
        if file.found and file.anchor is not None:
            custody = _scope_custody_faults(file.anchor)
            if custody:
                scope_custody[sname] = custody
        if file.error is not None:
            scope_errors[sname] = file.error
        elif file.data is not None:
            scoped.append((sname, file.data))
    shared_anchors: dict[str, set[str]] = {}
    for real_a, owners in anchor_owners.items():
        # Two scopes may share a checkout until comms keeps something there: a book or custody state.
        holds = os.path.lexists(Path(real_a) / SCOPE_BOOK_REL) or os.path.lexists(Path(real_a) / COMMS_STATE_REL)
        if len(owners) > 1 and holds:
            shared_anchors[real_a] = set(owners)
            for sname in owners:
                scope_present.add(sname)
                scope_errors.setdefault(sname, "shared anchor checkout with another confidential scope")
    return scoped, scope_errors, scope_custody, scope_present, shared_anchors


def _registry_path(cfg: Path, e: Mapping[str, str]) -> str | Path:
    return e["CLAUDE_REPOS_JSON"] if e.get("CLAUDE_REPOS_JSON") else cfg / "wharf" / "repos.json"


def load_book(
    *,
    reg: dict[str, Any] | None = None,
    torn_reg: bool = False,
    reg_path: str | Path | None = None,
    config_dir: str | Path | None = None,
    state_dir: str | Path | None = None,
    projects_dir: str | Path | None = None,
    home: str | Path | None = None,
    env: Mapping[str, str] | None = None,
    include_state: bool = True,
) -> dict[str, Any]:
    """Read both books against one registry snapshot; count-only readers can omit send/token state."""
    e = os.environ if env is None else env
    hm = _home_of(home, e)
    cfg = config_root(config_dir, env=e, home=hm)
    st_dir = state_root(state_dir, env=e, home=hm)
    if reg is None and not torn_reg:
        reg, torn_reg = common.read_registry(reg_path if reg_path is not None else _registry_path(cfg, e))
    if torn_reg:
        out = compile_book(None, None, ())
        out.update(
            torn_registry=True,
            shared_present=False,
            shared_error=None,
            scope_errors={},
            scope_custody={},
            scope_present=set(),
            shared_anchors={},
            _paths={"home": hm, "config": cfg, "state": st_dir, "projects": None},
        )
        return out
    pj = projects_root(projects_dir, cfg, hm, env=e)
    shared_path = cfg / BOOK_REL
    sdata, spresent, serr = _read_book_json(shared_path, allow_symlink=True)
    if spresent and serr is None:
        serr = _validate_book_top(sdata, expected_scope=None)
    shared_dict = sdata if (spresent and serr is None and isinstance(sdata, dict)) else None
    scoped, scope_errors, scope_custody, scope_present, shared_anchors = _load_scope_books(reg, pj, cfg)
    out = compile_book(reg, shared_dict, scoped, home=hm, projects=pj)
    out.update(
        torn_registry=False,
        shared_present=spresent,
        shared_error=serr,
        scope_errors=scope_errors,
        scope_custody=scope_custody,
        scope_present=scope_present,
        shared_anchors=shared_anchors,
        _raw={**dict(scoped), PUBLIC: shared_dict},  # each file that reads, as parsed: what `imessage_units` asks
        _paths={"home": hm, "config": cfg, "state": st_dir, "projects": pj},
    )
    if include_state:
        out["state"] = comms_state.load_disk_state(out, cfg=cfg, st_dir=st_dir, pj=pj, hm=hm, reg=reg)
    return out


# ---------------------------------------------------------------- the old list or the book, one per unit


def _public_switch_file(cfg: Path) -> tuple[Mapping[str, Any] | None, str | None]:
    path = cfg / BOOK_REL
    if comms_state.anchor_unreadable(path.parent):
        return None, "the book's folder does not read"
    data, found, err = _read_book_json(path, allow_symlink=True)
    if found and err is None:
        err = _validate_book_top(data, expected_scope=None)
    if err is not None:
        return None, "the book file does not read: %s" % err
    return (data if isinstance(data, dict) else None), None


def _scope_switch_file(
    unit: str, reg: dict[str, Any] | None, pj: Path, cfg: Path,
) -> tuple[Mapping[str, Any] | None, str | None]:
    # The record as it stands: whether the rest of the file is in force (a checkout two scopes share) is load_book's.
    file = _read_scope_file(unit, reg, pj, cfg)
    return file.data, None if file.error is None else "the book file does not read: %s" % file.error


def _off_host(top: Path | None) -> bool:
    """Whether a checkout that was not found is not on this host: not one in a folder this caller cannot search,
    nor one that came up since."""
    if top is None:
        return True
    try:
        os.lstat(top)
    except OSError as e:
        return isinstance(e, (FileNotFoundError, NotADirectoryError))
    return False


def rig_source(
    rig: str,
    unit: str,
    *,
    reg: dict[str, Any] | None = None,
    torn_reg: bool = False,
    config_dir: str | Path | None = None,
    projects_dir: str | Path | None = None,
    home: str | Path | None = None,
    env: Mapping[str, str] | None = None,
    peek: bool = False,
) -> comms_switch.Source:
    """Which list `rig` reads for `unit` (`public`, or a confidential scope's name): `old`, `book` or `refuse`.

    The only judge of the switch record, and the only reader of this host's memory, which it writes before it first
    answers `book` and clears on `legacy`; `imessage_units` looks at the record once more, in the file it then reads. The public unit never reads the registry, so neither does Telegram, whose
    one list is public. A scope whose checkout is not on this host answers `old`: the rig's own rule holds.
    `peek` is for a preview: the memory is read and never written, and a list it has lost answers `lost`."""
    source = comms_switch.look if peek else comms_switch.source
    if rig not in comms_switch.RIGS:
        raise ValueError("rig_source: %r has no switch" % rig)
    e = os.environ if env is None else env
    hm = _home_of(home, e)
    cfg = config_root(config_dir, env=e, home=hm)
    if unit == PUBLIC:
        return source(cfg, rig, unit, lambda: _public_switch_file(cfg))
    if rig == "telegram":
        return comms_switch.Source(comms_switch.REFUSE, "telegram has one list, the public one")
    if reg is None and not torn_reg:
        reg, torn_reg = common.read_registry(_registry_path(cfg, e))
    if torn_reg:
        return source(cfg, rig, unit, lambda: (None, "the registry does not read"))
    pj = projects_root(projects_dir, cfg, hm, env=e)
    if unit not in common.confidential_scopes(reg=reg or {}):
        return comms_switch.Source(comms_switch.OLD)
    file = _read_scope_file(unit, reg, pj, cfg)
    if file.anchor is None and file.error is None:
        if _off_host(comms_state.anchor_path(unit, reg, projects_dir=pj, config_dir=cfg)):
            return comms_switch.Source(comms_switch.OLD)
        return source(cfg, rig, unit, lambda: (None, "the scope's checkout cannot be accessed"))
    return source(cfg, rig, unit, lambda: _scope_switch_file(unit, reg, pj, cfg))


# ---------------------------------------------------------------- iMessage on the book: a chat is its key


class ImessageEntry(NamedTuple):
    """One iMessage handle of a book file. Only an equal `key` matches a chat; None is keyless: it grants
    nothing and, where `hides` names a scope, may name any chat. A key is guarded as a handle is: never printed."""

    key: str | None
    position: int  # the contact's place in the file, from 1
    name: str  # to show: a closed contact's is masked
    grants: tuple[str, ...]  # the scopes it lists the chat in; none for a contact its own file closes
    hides: tuple[str, ...]  # the confidential scopes: whoever is outside one of them must not see the chat
    overridden: bool = False  # its own file grants, and `imessage_units` found the contact closed by a scope's book

    @property
    def in_file(self) -> bool:
        """Whether its own file lists a chat by it. An edit goes by this and not by `grants`, which tells what a
        confidential scope's book closes."""
        return bool(self.grants) or self.overridden

    def __repr__(self) -> str:
        return "ImessageEntry(position=%d, keyed=%s)" % (self.position, self.key is not None)


def imessage_key(kind: str, identifier: object) -> str | None:
    """A chat's identity on the book: a group by its `chat_identifier`, a person by the one handle the store
    holds. None where none can be made, a handle that is neither a mail address nor a number among them."""
    if not isinstance(identifier, str) or not identifier.strip():
        return None
    if kind == "group":
        text = identifier  # as stored: imessage-rig's `chat_digest`, which the old lists hold
    elif kind == "person" and "@" in identifier:
        text = identifier.strip().lower()
        if _has_ctrl(text) or any(c.isspace() for c in text):
            return None
    elif kind == "person":
        text = "".join(c for c in identifier if not (
            c.isspace() or c in "()[].\u2212" or unicodedata.category(c) in ("Pd", "Cf")))
        if not re.fullmatch(r"\+?[0-9]+", text):
            return None
    else:
        return None
    try:
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    except UnicodeEncodeError:  # a lone surrogate
        return None
    return "group:" + digest[:12] if kind == "group" else "person:v1:" + digest


def _imessage_handles(row: object, sealed: bool) -> Iterator[tuple[object, str | None]]:
    """(channel as written, key) for each handle of a raw contact that is, or in a `sealed` one may be, an
    iMessage handle: there a channel comms does not know counts, and so do handles that do not read."""
    handles = row.get("handles") if isinstance(row, dict) else None
    if not isinstance(handles, dict) or not handles:
        if sealed:
            yield None, None
        return
    for ch, h in handles.items():
        channel = _messenger_handle_key(ch)
        if channel == IMESSAGE or (sealed and channel not in CHANNELS):
            readable = isinstance(h, str) and (GROUP.fullmatch(h) or PERSON_KEY.fullmatch(h))
            yield ch, h if readable else None


def imessage_entries(raw_book: object, unit: str, reg: dict[str, Any] | None) -> list[ImessageEntry]:
    """The iMessage entries of one book file as it stands on disk: `raw_book` is the parsed shared book for
    `unit` "public", else that confidential scope's. `reg` is the registry as read, None where the host has
    none: it says which scopes are confidential. A file that is no book of that unit's refuses.

    The raw file is read, not `load_book`'s contacts: those have lost a handle comms drops, and with it a
    chat the scope hides. What grants is still only what this one file keeps live, under `imessage` exactly.
    `load_book` closes a shared contact for more: any handle a confidential scope's book lists too, a mail one
    say. A caller that reads the public file drops the grant of each entry whose contact is closed there."""
    file_scope = None if unit == PUBLIC else unit
    why = _validate_book_top(raw_book, file_scope)
    if why is not None or not isinstance(raw_book, dict):
        raise Refused("refused: the comms book %s" % why)
    rows = raw_book.get("contacts", [])
    part = {"contacts": rows}
    compiled = compile_book(reg, part, ()) if file_scope is None else compile_book(reg, None, ((file_scope, part),))
    live = {c["_index"]: c for c in compiled["contacts"]}
    confidential = sorted(common.confidential_scopes(reg=reg or {}))
    out: list[ImessageEntry] = []
    for idx, row in enumerate(rows):
        entry = live.get(idx)
        if file_scope is not None:
            hides: tuple[str, ...] = (file_scope,)
        else:
            raw = row.get("scopes") if isinstance(row, dict) else None
            named = {_messenger_handle_key(s) for s in (raw if isinstance(raw, list) else [raw]) if isinstance(s, str)}
            hides = tuple(n for n in confidential if _messenger_handle_key(n) in named)
        if entry is not None:
            name = entry["name"]
        else:
            raw_name = row.get("name") if isinstance(row, dict) else None
            name = (_safe_word(raw_name) if isinstance(raw_name, str) else "") or "(unnamed)"
        for ch, key in _imessage_handles(row, bool(hides)):
            granted = entry is not None and key is not None and ch == IMESSAGE and (file_scope is not None or not hides)
            out.append(ImessageEntry(key, idx + 1, name, tuple(entry["scopes"]) if entry and granted else (), hides))
    return out


class ImessageUnit(NamedTuple):
    """One iMessage list: `answer` and `why` as `rig_source` gives them, and what the list holds on the book.
    `notes` says what the book sets there that no rig follows."""

    answer: str
    why: str | None
    entries: tuple[ImessageEntry, ...] = ()
    notes: tuple[str, ...] = ()


def _imessage_fault(book: Mapping[str, Any], unit: str) -> str | None:
    """Why a list that is on the book cannot be read there. None of the reasons names a scope or a chat."""
    raw = book["_raw"].get(unit)
    err = book["shared_error"] if unit == PUBLIC else book["scope_errors"].get(unit)
    if err is not None:
        return "the book file does not read: %s" % err
    if not comms_switch.on_book(raw, "imessage"):
        return "the book changed while it was read: try again"
    if unit != PUBLIC:
        return None
    if book["scope_errors"]:  # it may hold what closes a shared contact or the account: `decide` refuses here too
        return "a confidential scope's book does not read"
    accounts = [a for a in book["accounts"] if a["_file"] is None and a["rig"] == "imessage" and PUBLIC in a["scopes"]]
    return None if len(accounts) == 1 else "the book holds %s valid public iMessage account" % (
        "more than one" if accounts else "no")


def _read_all_note(book: Mapping[str, Any]) -> tuple[str, ...]:
    return ("`read: all` on the iMessage account is not in use: only a listed chat is read",) if any(
        a["_file"] is None and a["rig"] == "imessage" and PUBLIC in a["scopes"] and a["read"] == "all" for a in book["accounts"]) else ()


def imessage_units(
    reg: dict[str, Any] | None,
    *,
    config_dir: str | Path | None = None,
    projects_dir: str | Path | None = None,
    home: str | Path | None = None,
    env: Mapping[str, str] | None = None,
    peek: bool = False,
) -> dict[str, ImessageUnit]:
    """Every iMessage list of this host, `public` and each confidential scope's: which file it is read from
    and, for one on the book, its entries. `reg` is the registry as read, None where the host has none; a torn
    one names no scopes, so a caller refuses before it asks.

    The entries, and what closes a contact, come from one read, made after `rig_source`'s: a shared contact that
    a scope's book closes grants nothing. A list on the book that is not in force there answers `refuse`.
    `peek` is `rig_source`'s."""
    reg = reg or {}
    roots: dict[str, Any] = {"config_dir": config_dir, "projects_dir": projects_dir, "home": home, "env": env}
    out = {unit: ImessageUnit(*rig_source("imessage", unit, reg=reg, peek=peek, **roots))
           for unit in (PUBLIC, *sorted(common.confidential_scopes(reg=reg)))}
    if not any(u.answer == comms_switch.BOOK for u in out.values()):
        return out
    book = load_book(reg=reg, include_state=False, **roots)
    live = {c["_index"] for c in book["contacts"] if c["_file"] is None}
    for unit, source in out.items():
        if source.answer != comms_switch.BOOK:
            continue
        fault = _imessage_fault(book, unit)
        if fault is not None:
            out[unit] = ImessageUnit(comms_switch.REFUSE, fault)
            continue
        entries = imessage_entries(book["_raw"][unit], unit, reg)
        out[unit] = ImessageUnit(comms_switch.BOOK, None, tuple(
            e if unit != PUBLIC or e.position - 1 in live else e._replace(grants=(), overridden=bool(e.grants)) for e in entries),
            _read_all_note(book) if unit == PUBLIC else ())
    return out


class ImessageListed(NamedTuple):
    """What `allow_imessage` answers: the name the chat's contact goes by, and whether this call added it."""

    name: str
    added: bool


_RIG_MASKS = re.compile(r"\+?\d(?:[\s().\- ‐‑]*\d){6,}")  # imessage-rig's NUMBER_RUN: it shows no name holding one


def _free_name(title: str, kind: str, rows: Sequence[object]) -> str:
    """The title, or the first free of `<title> (2)`, `(3)`...; `Group (2)` or `Person (2)` on where comms takes
    none of those as a name, or the rig would mask it: `Season 2024-25 (2)` holds seven digits. A closed contact's
    name is taken too: once that one is mended, two of a name would close both."""
    taken = {_name_key(r.get("name")) for r in rows if isinstance(r, dict)}
    for base, first in ((title.strip(), 1), (kind.capitalize(), 2)):
        for n in range(first, first + len(rows) + 1):
            name = base if n == 1 else "%s (%d)" % (base, n)
            if _bad_label_text(name) or _RIG_MASKS.search(name):
                break
            if _name_key(name) not in taken:
                return name
    raise Refused("refused: no free name for the chat's contact")


_LISTS_MOVED = "refused: the chat lists changed since they were read; run it again"


def _list_editor(caller: Caller, unit: str) -> str | None:
    """Who may edit a list on the book: an attended caller, and only its own. Answers the list's file, as a
    contact's `_file` has it."""
    if caller.kind not in ("open", "conf") or unit != (caller.scope if caller.confidential else PUBLIC):
        raise Refused("refused: this caller cannot edit that chat list")
    if not caller.attended:
        raise Refused("refused: unattended: a chat list is edited on the owner's word")
    return None if unit == PUBLIC else unit


def _units_in_force(caller: Caller, unit: str, roots: Mapping[str, Any]) -> dict[str, ImessageUnit]:
    """Every list as it reads now, for an edit of `unit` on the book."""
    units = imessage_units(caller.reg, **roots)
    if unit not in units or units[unit].answer != comms_switch.BOOK or any(
            u.answer == comms_switch.REFUSE for u in units.values()):
        raise Refused("refused: that chat list is not on the book, or a list does not read")
    return units


def allow_imessage(
    caller: Caller,
    unit: str,
    *,
    key: object,
    title: str,
    config_dir: str | Path | None = None,
    state_dir: str | Path | None = None,
    projects_dir: str | Path | None = None,
    home: str | Path | None = None,
    env: Mapping[str, str] | None = None,
) -> ImessageListed:
    """List one chat on the book, by its key: a new `confirm` contact in the file of `unit`, `public` or the
    caller's own scope, named after `title`. A chat that list grants already is left as it is. Never merged into a
    contact of the same name: a name says nothing about whose chat it is. In a scope a live shared contact's name is
    taken as well, or the new one would stand before it for every channel; one with this key closes, so its is free.

    Every list on the book is read again under the book's lock, and the written one read back. The refusals name no
    scope, chat or key, and a chat another scope's book hides by now reads as a changed list. A list still old is not
    read here: the rig judges those before it asks."""
    file_scope = _list_editor(caller, unit)
    if not isinstance(key, str) or not (GROUP.fullmatch(key) or PERSON_KEY.fullmatch(key)):
        raise Refused("refused: the chat has no key to list it by")
    kind = "group" if GROUP.fullmatch(key) else "person"
    roots: dict[str, Any] = {"config_dir": config_dir, "projects_dir": projects_dir, "home": home, "env": env}
    hm, cfg, st_dir, pj = comms_state.resolve_roots(state_dir=state_dir, **roots)
    at = {"raw_reg": caller.reg, "_paths": {"home": hm, "config": cfg, "state": st_dir, "projects": pj}}
    with comms_state.file_lock(st_dir / "comms" / ".book.lock"):
        units = _units_in_force(caller, unit, roots)
        if any(e.key in (None, key) for u in units.values() for e in u.entries if any(s != file_scope for s in e.hides)):
            raise Refused(_LISTS_MOVED)
        listed = next((e.name for e in units[unit].entries if e.grants and e.key == key), None)
        if listed is not None:
            return ImessageListed(listed, False)
        held = load_book(reg=caller.reg, include_state=False, **roots)
        # A scope's book closes a shared contact of its key whatever its switch record says, so the row would list nothing.
        if file_scope is None and any(ch == IMESSAGE and _same_handle(ch, key, h) for _scope, ch, h in held["scope_handles"]):
            raise Refused(_LISTS_MOVED)
        path, anchor = comms_state._book_target_path(at, file_scope)
        raw = comms_state._load_raw_book_for_edit(path, file_scope, anchor)
        if not comms_switch.on_book(raw, IMESSAGE):
            raise Refused(_LISTS_MOVED)
        shared = [] if file_scope is None else [
            c for c in held["contacts"] if c["_file"] is None and c["handles"].get(IMESSAGE) != key]
        name = _free_name(title, kind, [*raw["contacts"], *shared])
        raw["contacts"].append({"name": name, **({"kind": kind} if kind == "group" else {}), "scopes": [unit],
                                "send": "confirm", "handles": {IMESSAGE: key}})
        comms_state._save_raw_book(path, raw, file_scope, anchor, at)
        if not any(e.grants and (e.key, e.name) == (key, name) for e in imessage_units(caller.reg, **roots)[unit].entries):
            raise Refused("refused: the contact was written, and does not list the chat as the book reads back")
    return ImessageListed(name, True)


def disallow_imessage(
    caller: Caller,
    unit: str,
    *,
    name: str,
    key: str,
    config_dir: str | Path | None = None,
    state_dir: str | Path | None = None,
    projects_dir: str | Path | None = None,
    home: str | Path | None = None,
    env: Mapping[str, str] | None = None,
) -> tuple[str, ...]:
    """Take the iMessage key off one contact of a list on the book: the one of `unit`, the caller's own, that lists
    a chat as `name` by `key`, both as the caller read them (`ImessageEntry`). The contact stays where it has another
    channel, and no other contact is touched, one of the same key neither: those that still list the chat are the
    answer, by name. One a scope's book closes goes like any other, and is never in the answer.

    The lists are read again under the book's lock, and once more after the write. An entry that is not there as it
    was read is refused, in words that tell nothing of another scope's."""
    file_scope = _list_editor(caller, unit)
    roots: dict[str, Any] = {"config_dir": config_dir, "projects_dir": projects_dir, "home": home, "env": env}
    hm, cfg, st_dir, pj = comms_state.resolve_roots(state_dir=state_dir, **roots)
    at = {"raw_reg": caller.reg, "_paths": {"home": hm, "config": cfg, "state": st_dir, "projects": pj}}
    with comms_state.file_lock(st_dir / "comms" / ".book.lock"):
        entries = _units_in_force(caller, unit, roots)[unit].entries
        entry = next((e for e in entries if e.in_file and (e.name, e.key) == (name, key)), None)
        if entry is None:
            raise Refused(_LISTS_MOVED)
        comms_state.take_handle(
            at, {"_file": file_scope, "_index": entry.position - 1, "name": name, "handles": {IMESSAGE: key}}, IMESSAGE)
        left = [e for e in _units_in_force(caller, unit, roots)[unit].entries if e.key == key]
        if any(e.in_file and e.name == name for e in left):
            raise Refused("refused: the contact was written, and still lists the chat as the book reads back")
    return tuple(e.name for e in left if e.grants)


# ---------------------------------------------------------------- R13: is the sender who the From line says


def _header_pairs(headers: object) -> list[tuple[str, str]] | None:
    """The (name, value) pairs of a header list, or None when any entry is no pair of strings.

    Dropping a bad entry would move the field below it up to "first", where a forged result reads as the
    provider's own, so a list holding one fails whole."""
    if not isinstance(headers, (list, tuple)):
        return None
    pairs = []
    for e in headers:
        if not (isinstance(e, (list, tuple)) and len(e) == 2 and isinstance(e[0], str) and isinstance(e[1], str)):
            return None
        pairs.append((e[0], e[1]))
    return pairs


def on_message(pairs: Any, address: str) -> bool:
    """Whether `address` stands in a message's From, To or Cc: its holder has seen what the message says."""
    fields = [value for name, value in pairs if name.lower() in ("from", "to", "cc")]
    try:
        return _addr_key(address) in {_addr_key(found) for _name, found in email.utils.getaddresses(fields) if found}
    except (ValueError, TypeError, LookupError, RecursionError):
        return False


def one_from(headers: Sequence[Sequence[str]]) -> str | None:
    """The message's one From address, A-Z lowered, or None: two From fields, two mailboxes, or none."""
    pairs = _header_pairs(headers)
    if pairs is None:
        return None
    fields = [v for n, v in pairs if n.lower() == "from"]
    if len(fields) != 1:
        return None
    boxes = [a for _, a in email.utils.getaddresses(fields) if a]
    if len(boxes) != 1:
        return None
    box = boxes[0]
    if _has_ctrl(box) or not ADDRESS.fullmatch(box):
        return None
    return _addr_key(box)


def authres(value: str) -> tuple[str | None, list[dict[str, Any]]]:
    """(authserv-id or None, [{method, result, props}]) of one Authentication-Results value: unfolded, comments
    cut (nested ones too), split on `;`. A first part with no `=` is the authserv-id (RFC 8601, 2.2)."""
    text = re.sub(r"\r?\n[ \t]+", " ", value)
    if "\n" in text or "\r" in text or _has_ctrl(text.replace("\t", "")):
        return "?", []
    while re.search(r"\([^()]*\)", text):
        text = re.sub(r"\([^()]*\)", " ", text)
    if "(" in text or ")" in text:
        return "?", []   # an unbalanced comment: no result is read from it
    if '"' in text:
        return "?", []   # a quoted string (a sender-chosen local part) may hide a `;`: no result is read from it
    parts = [p.strip() for p in text.split(";")]
    serv = None
    if parts and "=" not in parts[0]:
        serv = (parts.pop(0).split() or [""])[0].lower()
    out: list[dict[str, Any]] = []
    for p in parts:
        words = p.split()
        if not words or "=" not in words[0]:
            continue
        method, result = words[0].split("=", 1)
        props = dict(w.split("=", 1) for w in words[1:] if "=" in w)
        out.append({
            "method": method.lower(),
            "result": result.lower(),
            "props": {k.lower(): v.lower() for k, v in props.items()},
        })
    return serv, out


def sender_ok(
    rig: str,
    acct: Mapping[str, Any] | None,
    headers: Sequence[Sequence[str]],
) -> tuple[bool, str | None]:
    """(passed, the From address or None). Only the provider's own check counts: the FIRST Authentication-Results
    field (the receiving provider prepends its own; one below it came with the message or from an earlier hop),
    and only when its authserv-id is the provider's. The result must be about the From line's own domain."""
    addr = one_from(headers)
    if addr is None:
        return False, None
    domain = addr.rsplit("@", 1)[1].lower()
    pairs = _header_pairs(headers) or []
    fields = [v for n, v in pairs if n.lower() == "authentication-results"]
    serv, results = authres(fields[0]) if fields else (None, [])
    by: dict[str, list[dict[str, Any]]] = {}
    for r in results:
        by.setdefault(r["method"], []).append(r)
    dmarc = [r["result"] for r in by.get("dmarc", []) if r["props"].get("header.from") == domain]
    if rig == "gmail":
        if not fields or serv != AUTHSERV["gmail"]:
            return False, addr
        if any(r["result"] == "fail" for r in by.get("dmarc", [])):
            return False, addr
        if "pass" in dmarc:
            return True, addr
        aligned = any(
            r["result"] == "pass"
            and domain in (r["props"].get("header.i", "").partition("@")[2], r["props"].get("header.d"))
            for r in by.get("dkim", [])
        )
        return aligned, addr
    if rig != "outlook":
        return False, addr
    # outlook: Microsoft's field has no authserv-id and carries its own `compauth` result
    verdict = "none"
    if fields:
        if serv is not None:
            return False, addr
        comp = [r["result"] for r in by.get("compauth", [])]
        if "fail" in comp or any(r["result"] == "fail" for r in by.get("dmarc", [])):
            return False, addr
        if comp == ["pass"] and (set(dmarc) & {"pass", "bestguesspass"}):
            verdict = "pass"
    if verdict == "pass":
        return True, addr
    # same-tenant mail: no DMARC pass is stamped on it. It counts only on an account the owner marked, by the
    # organisation's own internal mark, and only for the account's own domain
    acct_addr = (acct or {}).get("address")
    acct_dom = acct_addr.rsplit("@", 1)[1].lower() if isinstance(acct_addr, str) and "@" in acct_addr else ""
    marks = [v.strip().lower() for n, v in pairs if n.lower() == "x-ms-exchange-organization-authas"]
    shape_ok = not fields or (len(by.get("compauth", [])) == 1 and not any(r["result"] == "fail" for r in results))
    internal = (bool(acct_dom) and (acct or {}).get("same_tenant") == "trusted" and marks == ["internal"]
                and shape_ok and domain == acct_dom)
    return internal, addr


# ---------------------------------------------------------------- the decision


def _shape_decision(
    book: Mapping[str, Any],
    caller: Caller,
    target: str,
    account_id: str = "",
    facts_map: Mapping[str, Any] | None = None,
) -> Decision:
    raw_kind = (facts_map or {}).get("kind")
    if raw_kind in ("account", "accounts"):
        kinds: tuple[str, ...] = ("accounts",)
    elif raw_kind in ("contact", "contacts"):
        kinds = ("contacts",)
    elif account_id and not target:
        kinds = ("accounts",)
    else:
        kinds = ("accounts", "contacts")
    q = _name_key(target or account_id)
    mine: list[str] = []
    hidden = 0
    for kind in kinds:
        for file_scope, why, over in book["problems"].get((kind, q), []):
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
    known = any(
        kind in kinds and lab == q and (f is None or (caller.confidential and caller.scope == f))
        for f, kind, lab in book["labels"]
    )
    return Decision("ok" if known else "no such entry")


def _parse_reply_fields(target: str) -> tuple[dict[str, str] | None, str | None]:
    fields: dict[str, str] = {}
    for raw_part in target.split(","):
        if "=" not in raw_part:
            continue
        k, v = raw_part.split("=", 1)
        kl = k.strip().lower()
        if kl in fields:
            return None, "refused: duplicate key in reply target"
        fields[kl] = v
    return fields, None


def _parse_reply_target(
    target: object,
    facts_map: Mapping[str, Any],
    acct: Mapping[str, Any],
    headers: Mapping[str, Any] | None,
) -> tuple[bool, str | None, str | None]:
    hdr_list: Any = None
    if isinstance(target, Mapping) and "headers" in target:
        hdr_list = target.get("headers")
    elif "headers" in facts_map:
        hdr_list = facts_map.get("headers")
    elif isinstance(target, str) and "=" in target:
        fields, dup_err = _parse_reply_fields(target)
        if dup_err or fields is None:
            return False, None, dup_err or "refused: duplicate key in reply target"
        if "hdr" in fields:
            if not headers or fields["hdr"] not in headers:
                return False, None, "refused: the message has no single From address"
            hdr_list = headers[fields["hdr"]]
        else:
            addr = fields.get("from")
            passed = (fields["authenticated"].strip().lower() in ("true", "pass")
                      if "authenticated" in fields else (fields.get("auth") == "pass"))
            if not isinstance(addr, str) or _has_ctrl(addr) or not ADDRESS.fullmatch(addr.strip()):
                return False, None, None
            return passed, addr.strip(), None
    if hdr_list is not None:
        if not isinstance(hdr_list, Sequence) or isinstance(hdr_list, (str, bytes)):
            return False, None, None
        passed, addr = sender_ok(str(acct["rig"]), acct, hdr_list)
        return passed, addr, None
    if isinstance(target, Mapping):
        addr = target.get("from")
        passed = (target["authenticated"] is True) if "authenticated" in target else (target.get("auth") == "pass")
    else:
        addr = facts_map.get("from")
        passed = (facts_map["authenticated"] is True) if "authenticated" in facts_map else (facts_map.get("auth") == "pass")
    if not isinstance(addr, str) or _has_ctrl(addr) or not ADDRESS.fullmatch(addr.strip()):
        return False, None, None
    return passed, addr.strip(), None


def _resolve_send_recipients(
    book: Mapping[str, Any],
    caller: Caller,
    target: object,
    channel: str,
) -> tuple[str | None, list[dict[str, Any]], tuple[str, ...]]:
    if isinstance(target, str):
        folded = _fold(target)
        if "@" in folded or ADDRESS.search(folded):
            return "refused: a verb takes a name, never an address", [], ()
        names = [n.strip() for n in target.split(";") if n.strip()]
    elif isinstance(target, (list, tuple)):
        if any(not isinstance(n, str) or "@" in _fold(n) or ADDRESS.search(_fold(n)) for n in target):
            return "refused: a verb takes a name, never an address", [], ()
        names = [n.strip() for n in target if n.strip()]
    else:
        return "refused: no recipient", [], ()
    if not names:
        return "refused: no recipient", [], ()
    out: list[dict[str, Any]] = []
    seen_contacts: set[int] = set()
    handles: list[str] = []
    seen_handles: set[str] = set()
    for name in names:
        c = find(book["contacts"], "name", name, caller)
        if c is None or channel not in c["handles"]:
            return "no such contact", [], ()
        if id(c) not in seen_contacts:
            seen_contacts.add(id(c))
            out.append(c)
        h = c["handles"][channel]
        hkey = _addr_key(h) if channel == MAIL else _messenger_handle_key(h)
        if hkey not in seen_handles:
            seen_handles.add(hkey)
            handles.append(h)
    return None, out, tuple(handles)


def _watch_decision(
    acct: dict[str, Any],
    book: Mapping[str, Any],
    caller: Caller,
    flags: set[str],
    facts_map: Mapping[str, Any],
) -> Decision:
    public_job = PUBLIC in acct["scopes"]
    if not own(caller, acct) or (public_job and bool(caller.scopes)):
        return Decision("refused: watch runs in the account's own scope", account=acct)
    host = common.host_name().strip().lower()
    if is_conf(acct) and ("offberth" in flags or _host_fact_differs(facts_map, host)
                          or not on_berth(acct, book.get("raw_reg"), host=host)):
        return Decision("refused: this host is no berth of the account's scope", account=acct)
    if "otherhost" in flags:
        return Decision("refused: another host watches this account", account=acct)
    watch_host = acct.get("watch")
    if not isinstance(watch_host, str) or not watch_host.strip():
        return Decision("refused: the account names no watch host", account=acct)
    if _host_fact_differs(facts_map, host) or not host or watch_host.strip().lower() != host:
        return Decision("refused: another host watches this account", account=acct)
    if "deadcursor" in flags or facts_map.get("dead_cursor"):
        return Decision("refused: the provider no longer honours the cursor", account=acct)
    return Decision("watches", account=acct)


def _contact_decision(
    book: Mapping[str, Any],
    caller: Caller,
    verb: str,
    target: object,
) -> Decision:
    if caller.kind == "mixed":
        return Decision("read only")
    if verb == "contact-propose":
        return Decision("proposes: the owner accepts it at a terminal")
    if verb in ("contact-set", "contact-remove"):
        if not caller.attended:
            return Decision("refused: unattended")
        c = find(book["contacts"], "name", str(target), caller)
        if c is None:
            return Decision("no such contact")
        if caller.confidential and not is_conf(c):
            return Decision("read only")
        if verb == "contact-remove":
            return Decision("removes", recipients=(c,))
        return Decision("runs at the terminal") if caller.terminal else Decision("refused: a terminal only")
    if not caller.attended:
        return Decision("refused: unattended: propose it")
    if str(target).split(":", 1)[0] == MAIL and not caller.terminal:
        return Decision("refused: a terminal only: the owner types a mail handle")
    return Decision("adds confirm")


def _hand_decision(
    book: Mapping[str, Any],
    caller: Caller,
    verb: str,
    acct: dict[str, Any] | None,
    flags: set[str],
    facts_map: Mapping[str, Any],
) -> Decision:
    if verb in HAND_NO_ACCT:
        if caller.kind == "mixed":
            return Decision("read only")
        if not caller.attended:
            return Decision("refused: unattended")
        if not caller.terminal:
            return Decision("refused: a terminal only")
        return Decision("runs at the terminal")
    if acct is None:
        return Decision("no such account")
    if not caller.attended:
        return Decision("refused: unattended", account=acct)
    if not caller.terminal:
        return Decision("refused: a terminal only", account=acct)
    if verb in ("login", "client-set") and is_conf(acct):
        host = common.host_name().strip().lower()
        if ("offberth" in flags or _host_fact_differs(facts_map, host)
                or not on_berth(acct, book.get("raw_reg"), host=host)):
            return Decision("refused: this host is no berth of the account's scope", account=acct)
    return Decision("runs at the terminal", account=acct)


def _account_can_send(
    book: Mapping[str, Any],
    acct: Mapping[str, Any],
    channel: str,
    flags: set[str],
    facts_map: Mapping[str, Any],
) -> bool:
    top_perm = book.get("send_permission")
    if isinstance(top_perm, Mapping):
        perm_map = top_perm
    else:
        state_map = book.get("state")
        st_perm = state_map.get("send_permission") if isinstance(state_map, Mapping) else None
        perm_map = st_perm if isinstance(st_perm, Mapping) else {}
    skey = comms_state.state_key(acct)
    aid = skey if skey in perm_map else str(acct["id"])
    if aid in perm_map:
        state_can = perm_map[aid] is True
    else:
        state_can = channel != MAIL
    fact_can = (facts_map["can_send"] is True) if "can_send" in facts_map else True
    return state_can and fact_can and ("nosend" not in flags)


def _send_draft_decision(
    book: Mapping[str, Any],
    caller: Caller,
    acct: dict[str, Any],
    target: object,
    flags: set[str],
    facts_map: Mapping[str, Any],
) -> Decision:
    if not caller.attended:
        return Decision("refused: unattended: the owner sends a draft, or says send in an attended session", account=acct)
    # The ledger on disk is the only road: a draft list a caller keeps in the book carries no hashes.
    return _verify_disk_draft(book, caller, acct, str(target).strip(), flags, facts_map)


def _finish_draft_checks(
    book: Mapping[str, Any],
    caller: Caller,
    acct: dict[str, Any],
    d: Mapping[str, Any],
    flags: set[str],
    facts_map: Mapping[str, Any],
) -> Decision:
    to_names = d.get("to")
    if d.get("unknown_sender") or not isinstance(to_names, Sequence) or isinstance(to_names, str) or not to_names:
        return Decision("refused: a draft to someone the book does not hold is the mail app's to send", account=acct)
    resolved: list[dict[str, Any]] = []
    for n in to_names:
        c = find(book["contacts"], "name", str(n), caller)
        if c is None or MAIL not in c["handles"]:
            return Decision("refused: a draft to someone the book does not hold is the mail app's to send", account=acct)
        resolved.append(c)
    if caller.confidential and any(not is_conf(c) for c in resolved):
        return Decision("read only", account=acct)
    if "to_addrs" in facts_map:
        if facts_map.get("cc_addrs") or facts_map.get("bcc_addrs"):
            return Decision("refused: the draft's recipients or text changed since the rig made it", account=acct)
        raw_to = facts_map.get("to_addrs")
        got_addrs = {_addr_key(str(x).strip()) for x in raw_to} if isinstance(raw_to, (list, tuple)) else set()
        want_addrs = {_addr_key(c["handles"][MAIL]) for c in resolved}
        if got_addrs != want_addrs:
            return Decision("refused: the draft's recipients or text changed since the rig made it", account=acct)
    if not _account_can_send(book, acct, CHANNEL[acct["rig"]], flags, facts_map):
        return Decision("refused: this account holds no send permission", account=acct)
    handles = tuple(c["handles"][MAIL] for c in resolved)
    return Decision("send", account=acct, recipients=tuple(resolved), handles=handles)


def decide(
    book: Mapping[str, Any],
    caller: Caller,
    verb: str,
    account_id: str = "",
    target: object = "",
    facts: object = None,
    *,
    sends_today: int | None = None,
    headers: Mapping[str, Any] | None = None,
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
        return _shape_decision(book, caller, str(target), account_id=account_id, facts_map=facts_map)
    if verb in ("contact-add", "contact-propose", "contact-set", "contact-remove"):
        return _contact_decision(book, caller, verb, target)
    acct = find(book["accounts"], "id", account_id, caller) if isinstance(account_id, str) and account_id else None
    if account_id and acct is None:
        return Decision("no such account")
    if verb in HAND:
        return _hand_decision(book, caller, verb, acct, flags, facts_map)
    if verb == "read":
        return Decision("no such account") if acct is None else Decision(
            "all mail" if acct.get("read") == "all" else "listed threads", account=acct)
    if verb == "drafts":
        return Decision("no such account") if acct is None else Decision("lists drafts", account=acct)
    if verb not in ("send", "reply", "send-draft", "ideas", "watch"):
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
        return _watch_decision(acct, book, caller, flags, facts_map)
    if verb == "send-draft":
        return _send_draft_decision(book, caller, acct, target, flags, facts_map)
    return _send_or_reply(book, caller, verb, acct, target, flags, facts_map, sends_today, headers)


class Reservation(NamedTuple):
    """One send's place in today's count: the decision behind it, and its row in the ledger of the
    folder `ledger`, as `settle_send` takes both."""

    decision: Decision
    ledger: Path | None  # None: a dry run where nothing was ever sent
    row: dict[str, Any]


def reserve_send(book: Mapping[str, Any], caller: Caller, account_id: str, target: object = "self",
                 *, dry_run: bool = False, now: datetime.datetime | None = None) -> Reservation:
    """Take a messenger send's place in today's count before the rig makes the send, or raise Refused.

    Under the account's ledger lock: count today's sends, ask `decide`, write the row with exit 3. The lock is let go
    before the send, since the row already counts: of two sends racing for the last place one is refused, and a send cut
    short leaves its row at 3. `settle_send` then says how it went. Hand in a book read with `include_state=False`: the
    count is the ledger's own. A dry run judges the same and writes nothing."""
    going = ("send", "send on the owner's word")
    asked = decide(book, caller, "send", account_id, target, sends_today=0)  # the caller first: no ledger for a refusal
    if asked not in going or asked.account is None:
        if asked == NEEDS_YES and asked.account is not None and asked.account["cap"] == 0:
            raise Refused("refused: this account's daily cap is 0: no unattended send goes")
        raise Refused(str(asked))
    cdir = comms_state._account_comms_dir(asked.account, book=book, create=not dry_run)

    def judged(rows: list[dict[str, Any]]) -> Reservation:
        at = now or datetime.datetime.now(datetime.timezone.utc)  # read under the lock: a wait may cross midnight
        count = comms_state.count_sends(rows, at)
        if count is None:
            raise Refused("refused: sends.jsonl does not read cleanly")
        verdict = decide(book, caller, "send", account_id, target, sends_today=count)
        if verdict not in going:
            raise Refused("refused: today's %d unattended sends of this account are used" % count)
        return Reservation(verdict, cdir, comms_state.send_row(
            verb="send", road="auto" if verdict == "send" else "confirm", exit_code=3, caller=caller, ts=at))

    if dry_run:
        comms_state.refuse_unmakeable(asked.account, book)
        rows, ok = comms_state.read_jsonl(cdir / "sends.jsonl") if cdir else ([], True)
        if not ok:
            raise Refused("refused: sends.jsonl does not read cleanly")
        return judged(rows)
    assert cdir is not None
    with comms_state.sends_rows(cdir) as rows:
        held = judged(rows)
        rows.append(held.row)
    return held


def _effective_sends_today(
    book: Mapping[str, Any],
    acct: Mapping[str, Any],
    arg_sends: int | None,
    facts_map: Mapping[str, Any],
) -> int | None:
    state_map = book.get("state") if isinstance(book.get("state"), Mapping) else {}
    sends_errs = state_map.get("sends_errors") if isinstance(state_map, Mapping) else ()
    skey = comms_state.state_key(acct)
    if isinstance(sends_errs, (set, frozenset, list, tuple)) and skey in sends_errs:
        return None
    disk_map = state_map.get("sends_today") if isinstance(state_map, Mapping) else None
    disk_val = disk_map.get(skey) if isinstance(disk_map, Mapping) else None
    cands: list[int] = []
    has_fact = "sends_today" in facts_map
    vals = [arg_sends, facts_map["sends_today"] if has_fact else None, disk_val]
    for v in vals:
        if v is None:
            continue
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            return None
        cands.append(v)
    return max(cands) if cands else None


def _send_or_reply(
    book: Mapping[str, Any],
    caller: Caller,
    verb: str,
    acct: dict[str, Any],
    target: object,
    flags: set[str],
    facts_map: Mapping[str, Any],
    sends_today: int | None,
    headers: Mapping[str, Any] | None = None,
) -> Decision:
    channel = CHANNEL[acct["rig"]]
    can_send = _account_can_send(book, acct, channel, flags, facts_map)
    unknown = False
    handles: tuple[str, ...] = ()
    if verb == "reply":
        if channel != MAIL:
            return Decision("refused: no such verb", account=acct)
        passed, addr, rerr = _parse_reply_target(target, facts_map, acct, headers)
        if rerr:
            return Decision(rerr, account=acct)
        if addr is None:
            return Decision("refused: the message has no single From address", account=acct)
        c = contact_by_address(book, caller, addr) if passed else None
        recipients = [c] if c else []
        unknown = c is None
        handles = (c["handles"][MAIL],) if c and MAIL in c["handles"] else (addr,)
    elif channel != MAIL and target == "self":
        # The rig owns its self destination: no contact or handle. Keep the missing
        # can_send default true here when contact sends acquire a draft default.
        recipients = []
    else:
        err, recipients, handles = _resolve_send_recipients(book, caller, target, channel)
        if err:
            return Decision(err, account=acct)
    if caller.confidential and any(not is_conf(c) for c in recipients):
        return Decision("read only", account=acct)
    eff_sends = _effective_sends_today(book, acct, sends_today, facts_map)
    auto = not unknown and own(caller, acct) and all(c["send"] == "auto" and own(caller, c) for c in recipients)
    under_cap = eff_sends is not None and 0 <= eff_sends < acct["cap"] and "overcap" not in flags
    attached = bool(facts_map.get("attached")) or "attach" in flags
    if auto and can_send and under_cap and not attached:
        return Decision("send", account=acct, recipients=tuple(recipients), handles=handles, unknown_sender=unknown)
    if channel != MAIL:
        verdict = ("send on the owner's word" if caller.attended
                   else NEEDS_YES)
        return Decision(verdict, account=acct,
                        recipients=tuple(recipients) if caller.attended else (),
                        handles=handles if caller.attended else (), unknown_sender=unknown)
    return Decision("draft", account=acct, recipients=tuple(recipients), handles=handles, unknown_sender=unknown)


def _verify_disk_draft(
    book: Mapping[str, Any],
    caller: Caller,
    acct: dict[str, Any],
    tstr: str,
    flags: set[str],
    facts_map: Mapping[str, Any],
) -> Decision:
    try:
        cdir = comms_state._account_comms_dir(acct, book=book, create=False)
    except Refused:
        return Decision("no such draft", account=acct)
    if cdir is None:
        return Decision("no such draft", account=acct)
    rows, ok = comms_state.read_jsonl(cdir / "drafts.jsonl")
    if not ok:
        return Decision("refused: drafts.jsonl does not read cleanly", account=acct)
    d = next((r for r in rows if "#%s" % r.get("n") == tstr and r.get("status") == "waiting"), None)
    if d is None:
        return Decision("no such draft", account=acct)
    to_addrs = facts_map.get("to_addrs")
    text = facts_map.get("text")
    if not (isinstance(to_addrs, (list, tuple)) and isinstance(text, str)):
        return Decision("refused: the draft's recipients or text changed since the rig made it", account=acct)
    hm, _cfg, st_dir, _pj = comms_state.resolve_roots(book=book)
    r_hash = hash_recipients(to_addrs, facts_map.get("cc_addrs") or (), facts_map.get("bcc_addrs") or (),
                             state_dir=st_dir, create=False, home=hm)
    t_hash = hash_text(text, str(facts_map.get("subject") or ""), state_dir=st_dir, create=False, home=hm)
    if r_hash != d.get("recipients_hash") or t_hash != d.get("text_hash"):
        return Decision("refused: the draft's recipients or text changed since the rig made it", account=acct)
    return _finish_draft_checks(book, caller, acct, d, flags, facts_map)


def verify_draft(
    book: Mapping[str, Any],
    caller: Caller,
    account_id: str,
    draft_ref: str,
    *,
    to_addrs: Sequence[str],
    cc_addrs: Sequence[str] = (),
    bcc_addrs: Sequence[str] = (),
    text: str,
    subject: str = "",
    facts: Mapping[str, Any] | None = None,
) -> Decision:
    """Verify all 7 checks of `spec/verbs.md` for `send --draft #N`."""
    merged = dict(facts or {})
    merged.update(to_addrs=list(to_addrs), cc_addrs=list(cc_addrs), bcc_addrs=list(bcc_addrs),
                  text=text, subject=subject)
    return decide(book, caller, "send-draft", account_id, draft_ref, merged)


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
    book["finding_rows"] += _playbook_rows(book)
    ready = _append_shape_checks(book, caller, checks, findings) and ready
    ready = comms_state.check_r10_custody(book, caller, checks, findings) and ready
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


def _playbook_rows(book: Mapping[str, Any]) -> list[tuple[Any, str, str, frozenset[str]]]:
    """Finding rows where the host's job answers no mail: a playbook, or the record of the attempts, does not read."""
    rows = []
    for a in book["accounts"]:
        if a.get("playbook") and str(a.get("watch") or "").strip().lower() == common.host_name().strip().lower():
            try:
                comms_reply.read_playbook(a["playbook"])
                comms_reply.check_ledger(book, a)
            except comms_state.Refused:
                continue  # the account's custody has its own line
            except comms_reply.NoCall as exc:
                rows.append((a["_file"], a["_label"], "%s: no reply call" % exc, frozenset()))
    return rows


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
