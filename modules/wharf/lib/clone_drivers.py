"""Open-scope clone merge-driver sweep and checks (ships-default G3).

Shared by hooks/sync.py (daily per-host detached sweep at session start) and bin/repos
(`repos --clone` install and `repos` status check). Evaluates scope membership over one
`common.read_registry()` parse (including symlinked absolute scope entries, worktree folding,
and cross-host confidential tail matching, matching `common.entry_takes` and
`common.confidential_takes`), failing closed on any unreadable or malformed registry so
confidential and unscoped repos are never opened or written. Stdlib only; Python 3.9+.
"""
from __future__ import annotations

import errno
import fcntl
import fnmatch
import os
from pathlib import Path
import random
import re
import signal
import stat
import subprocess
import sys
import time
from typing import Any, Callable

SWEEP_ENV = "REGATTA_CLONE_DRIVERS_SWEEP"  # unset or empty: detached; `inline`: in place; else off
SWEEP_BUDGET_ENV = "REGATTA_CLONE_DRIVERS_BUDGET"
SWEEP_EVERY = 86400.0  # seconds: at most once a day per host
SWEEP_BUDGET = 300.0  # seconds: total wall-clock bound for one sweep pass
CLONE_TIMEOUT = 30.0  # seconds: per-clone bound for `list-merge install`
TERM_GRACE = 3.0  # seconds: after SIGTERM, for git to remove its config.lock, before SIGKILL
STAMP_NAME = "clone-drivers-sweep"
_GLOB_META_RE = re.compile(r"\[[^]]*\]|[*?]")
_OID_RE = re.compile(r"^[0-9a-fA-F]{40}(?:[0-9a-fA-F]{24})?$")


def state_dir() -> Path:
    """Per-host state folder: $REGATTA_STATE, else .local/state/regatta in the home folder."""
    return Path(os.environ.get("REGATTA_STATE") or (Path.home() / ".local" / "state" / "regatta")).expanduser()


def sweep_stamp() -> Path:
    return state_dir() / STAMP_NAME


def list_merge_path() -> Path:
    """This module's own sibling bin/list-merge (never common.tool())."""
    return Path(__file__).resolve().parent.parent / "bin" / "list-merge"


def _repo_ceilings(repo: Path) -> tuple[str, ...]:
    """Unresolved and resolved parent folders of REPO for GIT_CEILING_DIRECTORIES so a
    symlinked clone inside another checkout never lets git walk upward into its parent."""
    out: list[str] = []
    for raw in (str(repo.parent),):
        norm = os.path.normpath(raw)
        if norm not in out:
            out.append(norm)
        try:
            real_p = os.path.realpath(raw)
        except (OSError, RuntimeError):
            real_p = norm
        if real_p not in out:
            out.append(real_p)
    try:
        real_parent: str | None = os.path.normpath(os.path.dirname(os.path.realpath(str(repo))))
    except (OSError, RuntimeError):
        real_parent = None
    if real_parent and real_parent not in out:
        out.append(real_parent)
    return tuple(out)


def clean_git_env(
    env: dict[str, str] | None = None,
    ceiling: Path | str | tuple[Path | str, ...] | list[Path | str] | None = None,
) -> dict[str, str]:
    """Environment without repo-redirecting GIT_* variables (keeps GIT_CONFIG_* for test/user config).
    When CEILING is given, sets GIT_CEILING_DIRECTORIES so git never walks upward past it."""
    src = os.environ if env is None else env
    out = {k: v for k, v in src.items() if not k.startswith("GIT_") or k.startswith("GIT_CONFIG_")}
    if ceiling is not None:
        items = ceiling if isinstance(ceiling, (tuple, list)) else (ceiling,)
        parts: list[str] = []
        for item in items:
            raw = str(item)
            norm = os.path.normpath(raw)
            try:
                real = os.path.realpath(raw)
            except (OSError, RuntimeError):
                real = norm
            for entry in (norm, real):
                if entry not in parts:
                    parts.append(entry)
        if parts:
            out["GIT_CEILING_DIRECTORIES"] = os.pathsep.join(parts)
    return out


def _is_glob(pat: str) -> bool:
    return any(ch in pat for ch in "*?[")


def _valid_repo_key(key: Any) -> bool:
    """True only for canonical relative repo keys (no leading/trailing '/', '.', '..', '//', NUL or '\\')."""
    if not isinstance(key, str) or not key or "\0" in key or "\\" in key:
        return False
    if key.startswith("/") or key.endswith("/") or "//" in key:
        return False
    parts = key.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return False
    p = Path(key)
    return not p.is_absolute() and list(p.parts) == parts


def _projects_bases(projects: Path | str | None, extra: Path | str | None = None) -> tuple[str, ...]:
    out: list[str] = []
    for raw in (projects, extra):
        if raw is None:
            continue
        p = str(raw)
        norm = os.path.normpath(p)
        try:
            real = os.path.realpath(p)
        except (OSError, RuntimeError):
            real = norm
        # past a link, a `..` folded as text names another folder
        for item in ((real,) if ".." in p.split("/") else (norm, real)):
            if item not in out:
                out.append(item)
    return tuple(out)


def _fold_worktree_rel(rel: str) -> str:
    parts = [p for p in rel.split("/") if p]
    for i in range(len(parts) - 1):
        if parts[i] == ".claude" and parts[i + 1] == "worktrees":
            return "/".join(parts[:i])
    return "/".join(parts)


def _fold_worktree_abs(abs_path: str) -> str:
    norm = os.path.normpath(abs_path)
    parts = [p for p in norm.split("/") if p]
    for i in range(len(parts) - 1):
        if parts[i] == ".claude" and parts[i + 1] == "worktrees":
            return "/" + "/".join(parts[:i]) if i > 0 else "/"
    return norm


def _scope_is_confidential(scope: dict[str, Any]) -> bool:
    """Open means the `confidential` flag is absent or literally False; any other value
    (including True, truthy strings, or malformed falsy values like "", 0, [], {}, None)
    is fenced as confidential (fail closed, matching bin/scopes)."""
    return "confidential" in scope and scope["confidential"] is not False


def _resolve_abs_pattern(pat: str, confidential: bool) -> tuple[str, ...]:
    """Return lexical and (when symlinked) realpath forms for an absolute scope pattern.

    Follows symlinks and symlinked parent folders of globs so alias paths match
    common.entry_takes(). A `..` is resolved after the link before it, as the kernel does, never
    folded as text: such a pattern has its realpath form only. An ELOOP symlink loop raises
    ValueError in a confidential scope so callers fail closed; an open scope keeps the lexical
    pattern, or with a `..` (which has none) matches nothing.
    """
    if not pat.startswith("/"):
        return (pat,)
    dotdot = ".." in pat.split("/")
    unresolved = () if dotdot else (pat,)
    probe = pat.rstrip("/")
    while _is_glob(os.path.basename(probe)):
        probe = os.path.dirname(probe).rstrip("/")
    try:
        os.stat(probe or "/")
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            if confidential:
                raise ValueError("confidential scope symlink loop") from exc
            return unresolved
    except ValueError:  # an embedded NUL
        if confidential:
            raise
        return unresolved
    try:
        real = os.path.realpath(pat)
    except (OSError, RuntimeError, ValueError) as exc:
        if confidential:
            raise ValueError("confidential scope path error") from exc
        return unresolved
    if dotdot:
        return (real,)
    return (pat,) if real in (pat, os.path.normpath(pat)) else (pat, real)


def _rel_match(pat: str, key: str, confidential: bool) -> bool:
    if pat == key or (_is_glob(pat) and fnmatch.fnmatchcase(key, pat)):
        return True
    if not confidential:
        return False
    folded_pat = _fold_worktree_rel(os.path.normpath(pat))
    folded_key = _fold_worktree_rel(key)
    for p in dict.fromkeys((pat, folded_pat)):
        if not p:
            continue
        for k in dict.fromkeys((key, folded_key)):
            if not k:
                continue
            if p == k or (_is_glob(p) and fnmatch.fnmatchcase(k, p)):
                return True
    return False


def _abs_tail_matches(abs_pat: str, key: str) -> bool:
    """Match an absolute confidential pattern against KEY by any path tail holding literal text
    (matches common.confidential_takes' cross-host fail-closed rule)."""
    parts = [x for x in abs_pat.split("/") if x]
    return any(
        fnmatch.fnmatchcase(key, "/".join(parts[i:]))
        for i in range(len(parts))
        if any(_GLOB_META_RE.sub("", x) for x in parts[i:])
    )


def _match_abs_key(pat_variants: tuple[str, ...], key: str) -> bool:
    norm_key = os.path.normpath(key)
    folded_key = _fold_worktree_abs(norm_key)
    for p in pat_variants:
        norm_p = os.path.normpath(p)
        folded_p = _fold_worktree_abs(norm_p)
        if folded_p in (norm_key, folded_key) or norm_p in (norm_key, folded_key):
            return True
        if _is_glob(p) and (
            fnmatch.fnmatchcase(norm_key, p)
            or fnmatch.fnmatchcase(norm_key, norm_p)
            or fnmatch.fnmatchcase(folded_key, folded_p)
        ):
            return True
    return False


def _pattern_matches(
    pat: str,
    key: str,
    projects_bases: tuple[str, ...],
    confidential: bool = False,
    resolved_variants: tuple[str, ...] | None = None,
) -> bool:
    """Match scope pattern PAT against KEY (relative key or absolute path)."""
    if not pat or not key:
        return False
    if not pat.startswith("/"):
        return _rel_match(pat, key, confidential)
    pat_variants = resolved_variants if resolved_variants is not None else _resolve_abs_pattern(pat, confidential)
    if key.startswith("/"):
        return _match_abs_key(pat_variants, key)
    key_variants = tuple(k for k in dict.fromkeys((key, _fold_worktree_rel(key))) if k) if confidential else (key,)
    matched_local_base = False
    for p in pat_variants:
        norm_p = os.path.normpath(p)
        folded_p = _fold_worktree_abs(norm_p)
        for base in projects_bases:
            prefix = base.rstrip("/") + "/"
            for candidate in (folded_p, norm_p):
                if candidate.startswith(prefix):
                    matched_local_base = True
                    rel = _fold_worktree_rel(candidate[len(prefix):])
                    if rel and any(rel == kv or (_is_glob(rel) and fnmatch.fnmatchcase(kv, rel)) for kv in key_variants):
                        return True
            if _is_glob(p):
                for kv in key_variants:
                    joined = os.path.join(base, kv)
                    if fnmatch.fnmatchcase(joined, p) or fnmatch.fnmatchcase(joined, norm_p):
                        return True
    if matched_local_base:
        return False
    if confidential:
        for p in pat_variants:
            folded_p = _fold_worktree_abs(os.path.normpath(p))
            if any(_abs_tail_matches(folded_p, kv) for kv in key_variants):
                return True
    return False


def open_repos(
    registry: dict[str, Any],
    takes: Callable[[str, str], bool] | None = None,
    projects: Path | str | None = None,
) -> list[str]:
    """Registered repo keys belonging to at least one open scope and no confidential scope.

    Matches attr_census.py's open_repos rule plus common.entry_takes' symlinked absolute
    scope resolution and common.confidential_takes' cross-host tail/worktree matching.
    An open scope with no `repos` key has no members. Raises ValueError on any other malformed
    registry shape (a confidential scope with no `repos` included: what it means to hide is
    unknown), non-canonical repo key, bad scope entry, or confidential scope symlink loop so
    callers fail closed without opening clones.
    """
    _ = takes  # retained in signature for caller compatibility
    if not isinstance(registry, dict):
        raise ValueError("registry shape")
    repos = registry.get("repos")
    if not isinstance(repos, dict):
        raise ValueError("registry shape")
    if "scopes" not in registry:
        return []
    scopes = registry["scopes"]
    if not isinstance(scopes, dict):
        raise ValueError("registry shape")
    for key in repos:
        if not _valid_repo_key(key):
            raise ValueError("repo key")
    compiled: list[tuple[bool, list[tuple[str, tuple[str, ...]]]]] = []
    for scope in scopes.values():
        if not isinstance(scope, dict):
            raise ValueError("scope shape")
        conf = _scope_is_confidential(scope)
        if "repos" not in scope and not conf:
            continue
        if not isinstance(scope.get("repos"), list):
            raise ValueError("scope shape")
        if not all(isinstance(pat, str) for pat in scope["repos"]):
            raise ValueError("scope patterns")
        pats = [(pat, _resolve_abs_pattern(pat, conf)) for pat in scope["repos"]]
        compiled.append((conf, pats))
    bases = _projects_bases(projects)
    result: list[str] = []
    for key in repos:
        in_open = False
        in_conf = False
        for conf, pats in compiled:
            if any(_pattern_matches(pat, key, bases, confidential=conf, resolved_variants=var) for pat, var in pats):
                if conf:
                    in_conf = True
                    break
                in_open = True
        if in_open and not in_conf:
            result.append(key)
    return result


def _read_open_state(
    projects: Path | str | None = None,
) -> tuple[list[str] | None, bool, dict[str, Any] | None, Path | None, Any]:
    try:
        import common
    except ImportError:
        return None, True, None, None, None
    try:
        reg, torn = common.read_registry()
    except (OSError, RuntimeError, ValueError, TypeError):
        return None, True, None, None, common
    if torn:
        return None, True, None, None, common
    if reg is None:
        return [], False, None, None, common
    root = Path(projects) if projects is not None else common.PROJECTS
    try:
        keys = open_repos(reg, common.entry_takes, root)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError, RecursionError):
        return None, True, None, root, common
    return keys, False, reg, root, common


def read_open_repos(projects: Path | str | None = None) -> tuple[list[str] | None, bool]:
    """Return (open repo keys, unreadable). Fails closed (None, True) on any torn/malformed registry."""
    keys, unreadable, _, _, _ = _read_open_state(projects)
    return keys, unreadable


def open_state(projects: Path | str | None = None) -> tuple[set[str], dict[str, Any] | None, Any]:
    """Return (open repo key set, registry, common) from one parse; empty set on any unreadable registry."""
    keys, unreadable, reg, _, common = _read_open_state(projects)
    if unreadable or not keys:
        return set(), reg, common
    return set(keys), reg, common


def _path_candidates(path_str: str, bases: tuple[str, ...]) -> list[str]:
    norm = os.path.normpath(path_str)
    folded = _fold_worktree_abs(norm)
    out: list[str] = []
    for item in (norm, folded):
        if item not in out:
            out.append(item)
    for base in bases:
        prefix = base.rstrip(os.sep) + os.sep
        for item in (norm, folded):
            if item.startswith(prefix):
                rel = item[len(prefix):]
                for cand in (rel, _fold_worktree_rel(rel)):
                    if cand and cand not in out:
                        out.append(cand)
    return out


def _gitdir_owner(gitdir_real: str) -> str:
    """Return the owning checkout folder for a resolved gitdir/commondir (stripping `.git` and below).
    When `.git` is absent (e.g., a bare repo), returns the gitdir path itself."""
    p = Path(gitdir_real)
    parts = p.parts
    for i in range(len(parts) - 1, 0, -1):
        if parts[i] == ".git":
            return os.path.normpath(str(Path(*parts[:i])))
    return os.path.normpath(str(p))


def _target_is_excluded(
    target: str,
    open_keys: set[str],
    registry: dict[str, Any],
    bases: tuple[str, ...],
) -> bool:
    repos = registry.get("repos") or {}
    scopes = registry.get("scopes") or {}
    candidates = _path_candidates(target, bases)
    if any(cand in repos and cand not in open_keys for cand in candidates):
        return True
    for scope in scopes.values():
        if not isinstance(scope, dict):
            return True
        if not _scope_is_confidential(scope):
            continue
        pats = scope.get("repos")
        if not isinstance(pats, list):
            return True
        for pat in pats:
            if not isinstance(pat, str):
                return True
            try:
                var = _resolve_abs_pattern(pat, True)
            except ValueError:
                return True
            if any(_pattern_matches(pat, cand, bases, confidential=True, resolved_variants=var) for cand in candidates):
                return True
    return False


def _read_bounded_line(path: Path, limit: int = 8192) -> str | None:
    try:
        with open(path, "rb") as fh:
            raw = fh.read(limit + 1)
    except OSError:
        return None
    if len(raw) > limit or b"\0" in raw:
        return None
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return text.splitlines()[0].rstrip("\r") if text.splitlines() else ""


def _resolve_commondir(gitdir_real: Path) -> Path | None:
    """Resolve optional `commondir` inside a gitdir; returns gitdir_real when absent, None on error."""
    cd_file = gitdir_real / "commondir"
    try:
        st = os.lstat(str(cd_file))
    except FileNotFoundError:
        return gitdir_real
    except OSError:
        return None
    if not stat.S_ISREG(st.st_mode):
        return None
    line = _read_bounded_line(cd_file, limit=4096)
    if not line:
        return None
    target = Path(line) if os.path.isabs(line) else (gitdir_real / line)
    try:
        real = os.path.realpath(str(target))
        st = os.stat(real)
    except (OSError, RuntimeError):
        return None
    return Path(real) if stat.S_ISDIR(st.st_mode) else None


def _is_valid_head(head_path: Path) -> bool:
    line = _read_bounded_line(head_path, limit=4096)
    if not line:
        return False
    if line.startswith("ref:"):
        return bool(line[4:].strip())
    return bool(_OID_RE.match(line))


def _is_dir_present(path: Path) -> bool:
    try:
        return stat.S_ISDIR(os.stat(str(path)).st_mode)
    except OSError:
        return False


def _is_valid_gitdir(gitdir: Path, require_objects: bool = True) -> bool:
    try:
        hst = os.lstat(str(gitdir / "HEAD"))
        if not stat.S_ISREG(hst.st_mode):
            return False
    except OSError:
        return False
    if not _is_valid_head(gitdir / "HEAD"):
        return False
    if require_objects:
        if not _is_dir_present(gitdir / "objects"):
            return False
        if not (_is_dir_present(gitdir / "refs") or _is_dir_present(gitdir / "reftable")):
            return False
    return True


def _resolve_git_dirs(clone: Path) -> tuple[str, Path | None, Path | None]:
    """Inspect CLONE/.git without following a .git symlink or invoking git.

    Returns ('ok', gitdir_real, commondir_real), ('absent', None, None), or ('bad', None, None).
    """
    git_entry = clone / ".git"
    try:
        gst = os.lstat(str(git_entry))
    except FileNotFoundError:
        return "absent", None, None
    except OSError:
        return "bad", None, None
    if stat.S_ISLNK(gst.st_mode):
        return "bad", None, None
    if stat.S_ISDIR(gst.st_mode):
        try:
            greal = Path(os.path.realpath(str(git_entry)))
        except (OSError, RuntimeError):
            return "bad", None, None
        common_dir = _resolve_commondir(greal)
        if common_dir is None:
            return "bad", None, None
        if not _is_valid_gitdir(greal, require_objects=(common_dir == greal)):
            return "bad", None, None
        if common_dir != greal and not _is_valid_gitdir(common_dir, require_objects=True):
            return "bad", None, None
        return "ok", greal, common_dir
    if stat.S_ISREG(gst.st_mode):
        line = _read_bounded_line(git_entry, limit=8192)
        if not line or not line.startswith("gitdir:"):
            return "bad", None, None
        raw_dir = line[len("gitdir:"):].strip()
        if not raw_dir:
            return "bad", None, None
        target = Path(raw_dir) if os.path.isabs(raw_dir) else (clone / raw_dir)
        try:
            greal_str = os.path.realpath(str(target))
            st = os.stat(greal_str)
        except (OSError, RuntimeError):
            return "bad", None, None
        if not stat.S_ISDIR(st.st_mode):
            return "bad", None, None
        greal = Path(greal_str)
        common_dir = _resolve_commondir(greal)
        if common_dir is None:
            return "bad", None, None
        if not _is_valid_gitdir(greal, require_objects=(common_dir == greal)):
            return "bad", None, None
        if common_dir != greal and not _is_valid_gitdir(common_dir, require_objects=True):
            return "bad", None, None
        return "ok", greal, common_dir
    return "bad", None, None


def _git_internals_excluded(
    gitdir_real: Path,
    common_real: Path,
    clone_real: str,
    open_keys: set[str],
    registry: dict[str, Any],
    bases: tuple[str, ...],
) -> bool:
    """Inspect `.git/` internal entries with `os.lstat` so `git-new-workdir` checkouts or
    symlinked `config`, `config.worktree`, `info`, `info/attributes`, `objects`, `refs`, or
    `reftable` entries cannot read or write confidential, unscoped, or unregistered repos."""
    dirs = (common_real,) if gitdir_real == common_real else (common_real, gitdir_real)
    file_rels = (("config",), ("config.worktree",), ("info", "attributes"))
    dir_rels = (("info",), ("objects",), ("refs",), ("reftable",))
    for base_dir in dirs:
        for rels, want_dir in ((dir_rels, True), (file_rels, False)):
            for parts in rels:
                entry = base_dir.joinpath(*parts)
                try:
                    st: os.stat_result | None = os.lstat(str(entry))
                except FileNotFoundError:
                    st = None
                except OSError:
                    return True
                if st is None:
                    continue
                if stat.S_ISLNK(st.st_mode):
                    try:
                        real_str = os.path.realpath(str(entry))
                        tst = os.stat(str(entry))
                    except (OSError, RuntimeError, RecursionError):
                        return True
                    if want_dir and not stat.S_ISDIR(tst.st_mode):
                        return True
                    if not want_dir and not stat.S_ISREG(tst.st_mode):
                        return True
                    owner = _gitdir_owner(real_str)
                    if _target_is_excluded(real_str, open_keys, registry, bases):
                        return True
                    if _target_is_excluded(owner, open_keys, registry, bases):
                        return True
                    if owner != clone_real and not any(c in open_keys for c in _path_candidates(owner, bases)):
                        return True
                elif want_dir and not stat.S_ISDIR(st.st_mode):
                    return True
                elif not want_dir and not stat.S_ISREG(st.st_mode):
                    return True
    return False


def clone_resolves_excluded(
    clone: Path,
    key: str,
    open_keys: set[str],
    registry: dict[str, Any] | None,
    projects: Path,
    common_mod: Any,
) -> bool:
    """True when CLONE (or an ancestor, `.git` symlink, `gitdir:`, `commondir`, or internal `.git/`
    symlink) resolves to a confidential scope, an unscoped/non-open repo, or an unreadable/malformed/cyclic git entry."""
    if not registry:
        return True
    try:
        proj_real = os.path.realpath(str(projects))
        expected = os.path.normpath(os.path.join(proj_real, key))
        clone_real = os.path.realpath(str(clone))
    except (OSError, RuntimeError, RecursionError):
        return True
    extra_proj = getattr(common_mod, "PROJECTS", None) if common_mod is not None else None
    bases = _projects_bases(projects, extra_proj)
    try:
        st = os.stat(str(clone))
    except FileNotFoundError:
        return False
    except OSError:
        return True
    if not stat.S_ISDIR(st.st_mode):
        return True
    if clone_real != expected:
        if _target_is_excluded(clone_real, open_keys, registry, bases):
            return True
        if not any(c in open_keys for c in _path_candidates(clone_real, bases)):
            return True
    kind, gitdir_real, common_real = _resolve_git_dirs(clone)
    if kind == "absent":
        return False
    if kind != "ok" or gitdir_real is None or common_real is None:
        return True
    owners = (_gitdir_owner(str(gitdir_real)), _gitdir_owner(str(common_real)))
    for target in (str(gitdir_real), str(common_real), *owners):
        if _target_is_excluded(target, open_keys, registry, bases):
            return True
    for owner in owners:
        if owner != clone_real:
            owner_cands = _path_candidates(owner, bases)
            if not any(c in open_keys for c in owner_cands):
                return True
    if _git_internals_excluded(gitdir_real, common_real, clone_real, open_keys, registry, bases):
        return True
    return False


def clone_is_open_checkout(
    clone: Path,
    key: str,
    open_keys: set[str],
    registry: dict[str, Any] | None,
    projects: Path,
    common_mod: Any,
) -> bool:
    """True when CLONE exists on disk as a real git checkout whose clone path and gitdir/commondir
    belong exclusively to an open scope (never a symlinked .git, empty .git/, confidential or unscoped repo)."""
    if not registry or key not in open_keys:
        return False
    if clone_resolves_excluded(clone, key, open_keys, registry, projects, common_mod):
        return False
    kind, _, _ = _resolve_git_dirs(clone)
    return kind == "ok"


def sweep_budget() -> float:
    try:
        val = float(os.environ.get(SWEEP_BUDGET_ENV) or SWEEP_BUDGET)
        return val if val > 0 else SWEEP_BUDGET
    except ValueError:
        return SWEEP_BUDGET


def stamp_fresh(stamp: Path | str, every: float = SWEEP_EVERY) -> bool:
    """Fast-path freshness check (holds across a backwards clock step)."""
    try:
        return time.time() - Path(stamp).stat().st_mtime < every
    except (OSError, RuntimeError):
        return False


def sweep_due(stamp: Path | str, every: float = SWEEP_EVERY) -> bool:
    """True, and STAMP touched, when no sweep started in the last EVERY seconds.

    A nonblocking flock covers check and touch across simultaneous session starts; the lock
    file's inode stays stable (never unlinked). Holds across a backwards clock step and
    fails closed on any OSError/RuntimeError so a start never forks an unthrottled sweep.
    """
    try:
        p = Path(stamp)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p.with_name(p.name + ".lock"), "a", encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                mtime: float | None = p.stat().st_mtime
            except FileNotFoundError:
                mtime = None
            if mtime is not None and time.time() - mtime < every:
                return False
            p.touch()
            os.utime(p)
    except (OSError, RuntimeError):
        return False
    return True


def install_clone(
    repo: Path | str,
    tool: Path | str | None = None,
    timeout: float = CLONE_TIMEOUT,
) -> tuple[bool, str]:
    """Run `list-merge install <repo>` cleanly. Returns (ok, detail_on_failure)."""
    lm = Path(tool) if tool else list_merge_path()
    if not lm.is_file():
        return False, "list-merge missing"
    repo_path = Path(repo)
    try:
        r = subprocess.run(
            [sys.executable, str(lm), "install", str(repo_path)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=clean_git_env(ceiling=_repo_ceilings(repo_path)),
        )
    except subprocess.TimeoutExpired:
        return False, f"timed out after {timeout:.0f} s"
    except OSError as exc:
        return False, type(exc).__name__
    if r.returncode == 0:
        return True, ""
    lines = [ln.strip() for ln in (r.stderr + "\n" + r.stdout).splitlines() if ln.strip()]
    return False, lines[-1][:160] if lines else f"exit {r.returncode}"


def check_clone(
    repo: Path | str,
    tool: Path | str | None = None,
    timeout: float = CLONE_TIMEOUT,
) -> str:
    """Run `list-merge install <repo> --check`. Returns empty string when ok, else a short status note."""
    lm = Path(tool) if tool else list_merge_path()
    if not lm.is_file():
        return "merge drivers UNREAD (list-merge missing)"
    repo_path = Path(repo)
    try:
        r = subprocess.run(
            [sys.executable, str(lm), "install", str(repo_path), "--check"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=clean_git_env(ceiling=_repo_ceilings(repo_path)),
        )
    except subprocess.TimeoutExpired:
        return f"merge drivers UNREAD (timed out after {timeout:.0f} s)"
    except OSError as exc:
        return f"merge drivers UNREAD ({type(exc).__name__})"
    if r.returncode == 0:
        return ""
    lines = [ln.strip() for ln in (r.stdout + "\n" + r.stderr).splitlines() if ln.strip()]
    if r.returncode == 1:
        if any("is not executable" in ln for ln in lines):
            return "merge drivers UNEXECUTABLE (chmod +x list-merge)"
        # list-merge's own line, said for any git that names no common dir: git's wording never reaches here
        if any("not a git repository" in ln.lower() for ln in lines):
            return "merge drivers UNREAD (not a git repository)"
        if lines and all((" is unset; want " in ln or " info/attributes misses " in ln) for ln in lines):
            return "merge drivers MISSING (list-merge install)"
        if lines and all("; left as it is (" in ln for ln in lines):
            return "merge drivers CUSTOM (kept; list-merge install --force replaces)"
        return "merge drivers DIFFERS (list-merge install)"
    return f"merge drivers UNREAD (exit {r.returncode})"


def _stop_group(proc: subprocess.Popen[bytes], grace: float) -> None:
    """End PROC's process group: SIGTERM, then SIGKILL for whatever outlives GRACE seconds.

    git removes the config.lock it holds on SIGTERM, never on SIGKILL, and a lock left behind
    refuses every later config write in that clone. The whole group is awaited, not its leader
    alone: list-merge can exit while the git it started is still cleaning up. macOS answers EPERM
    for a group whose only member is an unreaped leader, so poll() reaps it before each probe.
    """
    end = time.monotonic() + grace
    sig = signal.SIGTERM
    while True:
        proc.poll()
        try:
            os.killpg(proc.pid, sig)
        except OSError:
            break
        if sig == signal.SIGKILL:
            break
        sig = signal.SIGKILL if time.monotonic() >= end else 0
        time.sleep(0.05)
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass


def _run_bounded_install(lm: Path, clone: Path, timeout: float, env: dict[str, str]) -> int:
    try:
        proc = subprocess.Popen(
            [sys.executable, str(lm), "install", str(clone)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            env=env,
        )
    except OSError:
        return 2
    try:
        return proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        _stop_group(proc, TERM_GRACE)
        return 124


def sweep_run(
    projects: Path | str | None = None,
    tool: Path | str | None = None,
    keys: list[str] | None = None,
    registry: dict[str, Any] | None = None,
    common_mod: Any = None,
    budget: float | None = None,
    per_clone: float = CLONE_TIMEOUT,
) -> tuple[int, int]:
    """Install list-merge drivers on every existing registered open-scope clone under PROJECTS.

    Returns (swept_ok, failed). Confidential and unscoped repos are excluded lexically before any
    checkout is stat'd, opened or written. The order is random, so a host too slow to reach every
    clone inside the budget reaches different ones each day; after the first, a clone is started
    only with its whole per-clone bound left, never to be stopped midway by the budget.
    """
    lm = Path(tool) if tool else list_merge_path()
    if not lm.is_file():
        return 0, 0
    if keys is None or projects is None or registry is None:
        read_keys, unreadable, read_reg, read_root, read_common = _read_open_state(projects)
        if unreadable or not read_keys or read_root is None:
            return 0, 0
        if keys is None:
            keys = read_keys
        if registry is None:
            registry = read_reg
        if common_mod is None:
            common_mod = read_common
        root = read_root
    else:
        root = Path(projects)
    deadline = time.monotonic() + (sweep_budget() if budget is None else float(budget))
    open_set = set(keys)
    ok_count, fail_count = 0, 0
    for key in random.sample(keys, len(keys)):
        rem = deadline - time.monotonic()
        if rem <= 0 or (ok_count + fail_count and rem < per_clone):
            break
        clone = root / key
        if not clone_is_open_checkout(clone, key, open_set, registry, root, common_mod):
            continue
        env = clean_git_env(ceiling=_repo_ceilings(clone))
        rc = _run_bounded_install(lm, clone, min(per_clone, rem), env)
        if rc == 0:
            ok_count += 1
        else:
            fail_count += 1
    return ok_count, fail_count


def spawn_sweep(
    sync_script: Path | str,
    projects: Path | str | None = None,
    tool: Path | str | None = None,
    stamp: Path | str | None = None,
    every: float = SWEEP_EVERY,
) -> bool:
    """Start sweep_run() detached (or inline under REGATTA_CLONE_DRIVERS_SWEEP=inline) at most
    once a day per host. Returns True when a sweep ran or was spawned, False otherwise."""
    mode = os.environ.get(SWEEP_ENV, "")
    if mode not in ("", "inline"):
        return False
    lm = Path(tool) if tool else list_merge_path()
    if not lm.is_file():
        return False
    try:
        st = Path(stamp) if stamp is not None else sweep_stamp()
    except (OSError, RuntimeError):
        return False
    if stamp_fresh(st, every):
        return False
    if mode == "inline":
        keys, unreadable, reg, root, common = _read_open_state(projects)
        if unreadable or not keys:
            return False
        if not sweep_due(st, every):
            return False
        sweep_run(projects=root, tool=lm, keys=keys, registry=reg, common_mod=common)
        return True
    # Detached mode: validate registry presence/parse only; defer open_repos() and checkout checks to child.
    try:
        import common
        reg, torn = common.read_registry()
    except (ImportError, OSError, RuntimeError, ValueError, TypeError):
        return False
    if torn or reg is None:
        return False
    if not sweep_due(st, every):
        return False
    try:
        subprocess.Popen(
            [sys.executable, str(sync_script), "--clone-drivers-run"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        return False
    return True
