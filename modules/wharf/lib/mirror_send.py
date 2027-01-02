"""Candidate 3 text fence and single-read session judge for the transcript mirror's push (mirror-push-split S3/S22/S27, D2-C/D3-A).

`text_fence(snap)` gathers confidential places from `snap.closed` (NAS paths by text alone, zero stat/realpath),
`<projects>/transcripts/<base>`, and linked worktrees recorded by each confidential place whose own `.git` is a folder,
together with confidential and open project slugs. `build_fence(snap)` compiles Candidate 3's folded path and
longest-slug matchers (absolute paths, tilde and home-env spellings under the user folder, `projects/<rel>`,
`-projects-<slug>` and `<abs_slug>` outside `projects/`, no regex globs). `judge(path, snap)` reads each file once (`O_NOFOLLOW`, regular
file, skipping trailing lines lacking `\n`), judges every distinct `cwd` via cached `openplace.place()`, cuts
`auto_mode_rules` attachments and `api-request*` rows (`passed_over`) unjudged bar their `cwd`, withdraws as `opened`
where another row's tool call or attached file names a confidential path (`opened`: naming one in any other text is no
reason, S27) unless a `cwd` already closed the session, stages only remaining non-empty-`cwd` and `forked-from` lines
byte for byte (U+2028 intact), withdraws if zero kept `cwd` lines remain after a clean decode, drops all other lines, and
writes `0600` files in `0700` dirs preserving source `mtime` only on `send`. Under D2-C, no word check runs and no `guarded` line is cut.
Rule and stated limits: docs/mirror-push-split-2026-12-25.md, Part 2 & Part 3 (S3, S22, S27, D2-C, D3-A). Python 3.9, stdlib only.
"""
from __future__ import annotations

import contextlib
from dataclasses import dataclass
import errno
from itertools import groupby
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import time
from typing import Any, Iterable, Iterator, Optional
import unicodedata

import common
import nolookup
import openplace

WITHDRAW_REASONS = (
    "fenced",
    "confidential",
    "holds a confidential place",
    "nearer .git",
    "another repository",
    "no git answer",
    "opened",
    "no kept cwd",
)
# Left boundary for paths, tilde/home-env prefixes and <abs_slug>; right boundaries for paths (<conf>-x/.x open) and slugs.
_LEFT_BOUND = r"(?:(?<![\w.-])|(?<=\\[ntr]))"
_PATH_END = r"(?![\w-]|\.(?:[\w-]))"
_SLUG_END = r"(?=-|(?!\w))"
# How an attachment's keys for its own file end: `filename`, `path`, `displayPath`, `filePath`, `files[].path`, `uri`.
_FILE_KEYS = ("filename", "path", "uri")


@dataclass(frozen=True)
class Verdict:
    """Judgment of one transcript file, or of a merged multi-copy session."""
    action: str                            # "send", "hold", or "withdraw"
    reason: str                            # primary reason ("open", "guarded", "gone", "opened", ...)
    withdraw_reasons: frozenset[str] = frozenset()
    gone_cwds: frozenset[str] = frozenset()
    other_hold: bool = False
    guarded: bool = False
    open_seen: bool = False
    lines_kept: int = 0
    lines_dropped: int = 0
    bytes_in: int = 0
    bytes_out: int = 0
    decode_s: float = 0.0
    git_s: float = 0.0
    scan_s: float = 0.0


def _pick_withdraw_reason(reasons: Iterable[str]) -> str:
    rset = set(reasons)
    return next((r for r in WITHDRAW_REASONS if r in rset), sorted(rset)[0])


def merge(verdicts: Iterable[Verdict]) -> Verdict:
    """Merge file verdicts for one session id under `withdraw > hold > send`. Empty input holds."""
    items = list(verdicts)
    if not items:
        return Verdict(action="hold", reason="no cwd", other_hold=True)
    w_reasons = {r for v in items for r in (v.withdraw_reasons or ({v.reason} if v.action == "withdraw" else ()))}
    gone_cwds = frozenset().union(*(v.gone_cwds for v in items))
    other_hold = any(v.other_hold or (v.action == "hold" and not v.gone_cwds) for v in items)
    guarded = any(v.guarded for v in items)
    open_seen = any(v.open_seen for v in items)
    non_gone = next((v.reason for v in items if v.action == "hold" and (v.other_hold or not v.gone_cwds)), "")
    if w_reasons:
        action, reason = "withdraw", _pick_withdraw_reason(w_reasons)
    elif other_hold:
        action, reason = "hold", non_gone or "hold"
    elif gone_cwds:
        action, reason = "hold", "gone"
    elif open_seen or guarded:
        action, reason = "send", "guarded" if guarded else "open"
    else:
        action, reason, other_hold = "hold", "no cwd", True
    lines_kept = sum(v.lines_kept for v in items) if action == "send" else 0
    bytes_out = sum(v.bytes_out for v in items) if action == "send" else 0
    return Verdict(
        action, reason, frozenset(w_reasons), gone_cwds, other_hold, guarded, open_seen,
        lines_kept, sum(v.lines_dropped for v in items),
        sum(v.bytes_in for v in items), bytes_out,
        sum(v.decode_s for v in items), sum(v.git_s for v in items), sum(v.scan_s for v in items),
    )


def _worktrees_of(git_dir: str) -> list[str]:
    """Linked worktrees GIT_DIR's records name, skipping records that lead to NAS and refusing unreadable ones."""
    if openplace._repo_away(git_dir):
        return []
    try:   # _named reads a file it may not open as absent
        with open(os.path.join(git_dir, "commondir"), "rb"):
            pass
    except OSError as exc:
        if exc.errno not in openplace.NOT_THERE:
            raise openplace.Refused(f"a confidential checkout's git folder does not read: {exc.strerror or type(exc).__name__}") from exc
    shared_raw = os.path.join(git_dir, openplace._named(os.path.join(git_dir, "commondir")))
    if openplace._away(shared_raw):
        return []
    shared = os.path.realpath(shared_raw)
    try:
        for n in ("HEAD", "objects", "refs"):
            os.lstat(os.path.join(shared, n))
    except OSError as exc:
        if exc.errno in openplace.NOT_THERE:
            return []
        raise openplace.Refused(f"a confidential checkout's git folder does not read: {exc.strerror or type(exc).__name__}") from exc
    records = os.path.join(shared, "worktrees")
    if openplace._away(records):
        return []
    out: list[str] = []
    try:
        for name in sorted(os.listdir(records)):
            record, named_in = os.path.join(records, name), os.path.join(records, name, "gitdir")
            if openplace._away(record) or openplace._away(named_in):
                continue
            try:
                with open(named_in, "rb") as f:
                    at = os.fsdecode(f.read().split(b"\0")[0].rstrip(b"\r\n"))   # as git: a path may end in a space
            except (FileNotFoundError, NotADirectoryError):   # half made, and git skips it too
                continue
            if at:
                tree = os.path.normpath(os.path.join(record, at))   # may be relative to its record
                out.append(tree[:-len("/.git")] if tree.endswith("/.git") else tree)
    except (FileNotFoundError, NotADirectoryError):
        return []
    except OSError as exc:
        raise openplace.Refused(f"a confidential checkout's worktree records do not read: {exc.strerror or type(exc).__name__}") from exc
    return out


def _slug_forms(path: str) -> set[str]:
    """Lowercase transcript-folder slug spellings across raw, NFC, NFD, and UTF-16 (>U+FFFF surrogate pairs)."""
    out: set[str] = set()
    for form in {path, unicodedata.normalize("NFC", path), unicodedata.normalize("NFD", path)}:
        out.add(common.project_slug(form).lower())
        if any(ord(c) > 0xFFFF for c in form):
            # Node/Claude Code replaces each UTF-16 code unit matching /[^A-Za-z0-9]/g with `-` (two for >U+FFFF).
            out.add("".join("--" if ord(c) > 0xFFFF else ("-" if not (c.isascii() and c.isalnum()) else c) for c in form).lower())
    return out


def _slugs_of(paths: Iterable[str]) -> frozenset[str]:
    return frozenset(s for p in paths if p and p != "/" for s in _slug_forms(p))


def text_fence(snap: openplace.Snapshot) -> tuple[frozenset[str], frozenset[str], tuple[str, ...], frozenset[str]]:
    """(conf_slugs, open_slugs, proj_bases, places) built from SNAP without calling gather_fence or touching NAS."""
    if not snap.whole:
        raise openplace.Refused("a folder a confidential entry leads through does not read")
    projects_norm = openplace._norm(str(common.PROJECTS))
    projects_real = openplace._norm(nolookup.land(str(common.PROJECTS))[0])
    proj_bases = tuple(dict.fromkeys((projects_norm, projects_real)))
    places: set[str] = set()

    def add_place(path: str) -> list[str]:
        np = openplace._norm(path)
        added = [np]
        for a in proj_bases:
            if common._under(np, a):
                rel_parts = np.rstrip("/").split("/")[len(a.rstrip("/").split("/")):]
                for b in proj_bases:
                    cand = openplace._norm(os.path.join(b, *rel_parts)) if rel_parts else b
                    if cand not in added:
                        added.append(cand)
        places.update(added)
        return added

    def add_transcript(path: str) -> None:
        base = os.path.basename(path.rstrip("/"))
        if base:
            places.update(openplace._norm(os.path.join(pb, "transcripts", base)) for pb in proj_bases)

    seen_gits: set[tuple[int, int]] = set()
    for p in snap.closed | snap.roots:
        cands = add_place(p)
        add_transcript(p)
        for cand in cands:
            look, _ = nolookup.walk(cand)
            if look is None:
                continue
            git_dir = os.path.join(look, ".git")
            if openplace._away(git_dir):
                continue
            try:
                gst = os.lstat(git_dir)
            except OSError as exc:
                if exc.errno in openplace.NOT_THERE:
                    continue
                raise openplace.Refused(f"a confidential checkout does not read: {exc.strerror or type(exc).__name__}") from exc
            if not stat.S_ISDIR(gst.st_mode):
                continue
            git_key = (gst.st_dev, gst.st_ino)
            if git_key in seen_gits:
                continue
            seen_gits.add(git_key)
            for wt in _worktrees_of(git_dir):
                wlook, wtext = nolookup.walk(wt)
                for w in (wt, wtext, *([nolookup.land(wt)[0]] if wlook is not None else ())):
                    add_place(w)
                    add_transcript(w)

    open_places: set[str] = set()
    for real_main, keys in snap.mains.items():
        real_closed = openplace._inside(real_main, places, snap.globs)
        for k in keys:
            key_paths = [openplace._norm(os.path.join(pb, k)) for pb in proj_bases]
            if real_closed or any(openplace._inside(kp, places, snap.globs) for kp in key_paths):
                for kp in key_paths:
                    add_place(kp)
                add_transcript(k)
            else:
                open_places.add(real_main)
                open_places.update(key_paths)
    return _slugs_of(places), _slugs_of(open_places), proj_bases, frozenset(places)


def _literal_pattern(words: list[str], depth: int = 0) -> str:
    """Factor shared prefixes, with a terminal last so a slug still matches its longest literal."""
    if depth >= 32:
        # Bound both our stack and the regex parser's nesting; longest tails (including terminals) go first.
        return "(?:" + "|".join(re.escape(s) for s in sorted(words, key=lambda s: (-len(s), s))) + ")"
    branches = []
    for _, group in groupby(words, key=lambda s: s[:1]):
        members = list(group)
        if members == [""]:
            continue
        head = os.path.commonprefix(members)
        tail = _literal_pattern([s[len(head):] for s in members], depth + 1) if len(members) > 1 else ""
        branches.append(re.escape(head) + tail)
    if "" in words:
        branches.append("")
    return "(?:" + "|".join(branches) + ")" if len(branches) > 1 else branches[0]


def _compile_alt(literals: Iterable[str], prefix: str, suffix: str) -> Optional[re.Pattern[str]]:
    uniq = {s for s in literals if s}
    if suffix == _PATH_END:
        # A place already fences every slash-descendant; keep all slugs for longest-open comparisons.
        uniq = {s for s in uniq if not any(s[:i] in uniq for i, c in enumerate(s) if c == "/")}
    return re.compile(prefix + _literal_pattern(sorted(uniq)) + suffix) if uniq else None


def _slug_hit(folded: str, conf_re: Optional[re.Pattern[str]], open_re: Optional[re.Pattern[str]]) -> bool:
    if conf_re is None:
        return False
    pos = 0
    while (m := conf_re.search(folded, pos)) is not None:
        start, conf_len = m.start(), m.end() - m.start()
        om = open_re.match(folded, start) if open_re is not None else None
        open_len = (om.end() - start) if om is not None else 0
        if open_len <= conf_len:
            return True
        pos = start + open_len
    return False


def _iter_strings(obj: Any) -> Iterator[str]:
    stack: list[Any] = [obj]
    while stack:
        cur = stack.pop()
        if isinstance(cur, str):
            yield cur
        elif isinstance(cur, dict):
            for k, v in cur.items():
                if isinstance(k, str):
                    yield k
                stack.append(v)
        elif isinstance(cur, list):
            stack.extend(cur)


@dataclass(frozen=True)
class PathFence:
    """Candidate 3 folded text-path and longest-slug fence."""
    conf_slugs: frozenset[str]
    open_slugs: frozenset[str]
    proj_bases: tuple[str, ...]
    places: frozenset[str]
    _abs_re: Optional[re.Pattern[str]]
    _rel_re: Optional[re.Pattern[str]]
    _conf_proj_re: Optional[re.Pattern[str]]
    _open_proj_re: Optional[re.Pattern[str]]
    _conf_abs_re: Optional[re.Pattern[str]]
    _open_abs_re: Optional[re.Pattern[str]]

    def hit_text(self, text: str) -> bool:
        """True when folded TEXT names any confidential path or unshadowed transcript folder slug."""
        if (self._abs_re is None and self._rel_re is None
                and self._conf_proj_re is None and self._conf_abs_re is None):
            return False
        folded = common._fold(text)
        return bool(
            (self._abs_re is not None and self._abs_re.search(folded))
            or (self._rel_re is not None and self._rel_re.search(folded))
            or _slug_hit(folded, self._conf_proj_re, self._open_proj_re)
            or _slug_hit(folded, self._conf_abs_re, self._open_abs_re)
        )


def _home_alts(path_clean: str, home_bases: tuple[str, ...]) -> list[str]:
    pf = common._fold(path_clean)
    out: list[str] = []
    for hb in home_bases:
        hb_clean = hb.rstrip("/")
        hbf = common._fold(hb_clean)
        if hbf and pf.startswith(hbf + "/"):
            raw_rel = "/".join(path_clean.split("/")[len(hb_clean.split("/")):])
            if raw_rel:
                for other_hb in home_bases:
                    if other_hb != hb:
                        alt = openplace._norm(os.path.join(other_hb, raw_rel)).rstrip("/")
                        if alt:
                            out.append(alt)
    return out


def _open_transcript_dir(
    base: str, proj_bases: tuple[str, ...], places: frozenset[str], globs: tuple[str, ...]
) -> bool:
    """True when `transcripts/<base>` is not taken by any confidential place or glob under any projects spelling."""
    for pb in proj_bases:
        raw = os.path.join(pb, "transcripts", base)
        normed = openplace._norm(raw)
        landed = openplace._norm(nolookup.land(raw)[0])
        if openplace._inside(normed, places, globs) or openplace._inside(landed, places, globs):
            return False
    return True


def build_fence(snap: openplace.Snapshot, home: Optional[Path] = None) -> PathFence:
    """Compile Candidate 3's path fence from SNAP without touching NAS. Refuses if `not snap.whole`."""
    conf_slugs, open_slugs, proj_bases, places = text_fence(snap)
    home_dir = Path.home() if home is None else Path(home)
    home_bases = tuple(dict.fromkeys((openplace._norm(str(home_dir)), openplace._norm(nolookup.land(str(home_dir))[0]))))
    abs_lits: set[str] = set()
    rel_lits: set[str] = set()
    conf_proj: set[str] = set()
    conf_abs: set[str] = set()

    for p in places:
        p_clean = p.rstrip("/")
        if not p_clean:
            continue
        pf = common._fold(p_clean)
        abs_lits.add(pf)
        under_proj_named = False
        for pb in proj_bases:
            pb_clean = pb.rstrip("/")
            pbf = common._fold(pb_clean)
            if pbf and pf.startswith(pbf + "/"):
                rel_folded = pf[len(pbf) + 1:]
                if rel_folded:
                    rel_lits.add(f"projects/{rel_folded}")
                    raw_rel = "/".join(p_clean.split("/")[len(pb_clean.split("/")):]) or rel_folded
                    conf_proj.update(f"-projects-{rs}" for rs in _slug_forms(raw_rel))
                if os.path.basename(pbf) == "projects":
                    under_proj_named = True
        if not under_proj_named:
            conf_abs.update(_slug_forms(p_clean))
        for hb in home_bases:
            hbf = common._fold(hb).rstrip("/")
            if hbf and pf.startswith(hbf + "/"):
                rel = pf[len(hbf) + 1:]
                if rel:
                    rel_lits.add(f"~/{rel}")
                    abs_lits.update((f"$home/{rel}", f"${{home}}/{rel}"))
        for alt in _home_alts(p_clean, home_bases):
            abs_lits.add(common._fold(alt))
            if not under_proj_named:
                conf_abs.update(_slug_forms(alt))

    open_proj: set[str] = set()
    open_abs: set[str] = set()
    for real_main, keys in snap.mains.items():
        if openplace._inside(real_main, places, snap.globs):
            continue
        open_keys = [
            k for k in keys
            if not any(openplace._inside(openplace._norm(os.path.join(pb, k)), places, snap.globs) for pb in proj_bases)
        ]
        if not open_keys:
            continue
        if real_main and real_main != "/":
            rm_clean = real_main.rstrip("/")
            open_abs.update(_slug_forms(rm_clean))
            for alt in _home_alts(rm_clean, home_bases):
                open_abs.update(_slug_forms(alt))
        for k in open_keys:
            k_clean = k.strip("/")
            base = os.path.basename(k_clean)
            if k_clean:
                open_proj.update(f"-projects-{rs}" for rs in _slug_forms(k_clean))
            open_tr = bool(base) and _open_transcript_dir(base, proj_bases, places, snap.globs)
            if open_tr:
                open_proj.update(f"-projects-{rs}" for rs in _slug_forms(f"transcripts/{base}"))
            for pb in proj_bases:
                targets = (os.path.join(pb, k), os.path.join(pb, "transcripts", base)) if open_tr else (os.path.join(pb, k),)
                for target in targets:
                    normed = openplace._norm(target).rstrip("/")
                    if normed:
                        open_abs.update(_slug_forms(normed))
                        for alt in _home_alts(normed, home_bases):
                            open_abs.update(_slug_forms(alt))

    return PathFence(
        conf_slugs, open_slugs, proj_bases, places,
        _compile_alt(abs_lits, "", _PATH_END),
        _compile_alt(rel_lits, _LEFT_BOUND, _PATH_END),
        _compile_alt(conf_proj, "", _SLUG_END), _compile_alt(open_proj, "", _SLUG_END),
        _compile_alt(conf_abs, _LEFT_BOUND, _SLUG_END), _compile_alt(open_abs, "", _SLUG_END),
    )


def _makedirs_0700(folder: Path) -> None:
    missing: list[Path] = []
    cur = folder
    while not cur.exists():
        if cur.is_symlink():
            raise OSError(errno.ELOOP, "stage directory is a symlink", str(cur))
        missing.append(cur)
        if cur.parent == cur:
            break
        cur = cur.parent
    for d in reversed(missing):
        try:
            os.mkdir(d, 0o700)
        except FileExistsError:
            if d.is_symlink() or not d.is_dir():
                raise
        os.chmod(d, 0o700)
    if folder.is_symlink() or not folder.is_dir():
        raise OSError(errno.ENOTDIR, "stage parent is not a directory", str(folder))


def _write_staged(dest: Path, chunks: list[bytes], st: os.stat_result) -> None:
    _makedirs_0700(dest.parent)
    try:
        dst_st = os.lstat(dest)
    except FileNotFoundError:
        dst_st = None
    if dst_st is not None and (stat.S_ISLNK(dst_st.st_mode) or stat.S_ISDIR(dst_st.st_mode)):
        raise OSError(errno.EEXIST, "stage target is a symlink or directory", str(dest))
    fd, tmp = tempfile.mkstemp(prefix=".stage-", suffix=".tmp", dir=str(dest.parent))
    closed = placed = False
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as out:
            closed = True
            for chunk in chunks:
                out.write(chunk)
        os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
        os.replace(tmp, dest)
        placed = True
    finally:
        if not closed:
            with contextlib.suppress(OSError):
                os.close(fd)
        if not placed:
            with contextlib.suppress(OSError):
                os.unlink(tmp)


def passed_over(obj: Any) -> bool:
    """True for a transcript row cut unjudged (D3-A): an `auto_mode_rules` attachment or an `api-request*` row."""
    if not isinstance(obj, dict):
        return False
    row_type = obj.get("type")
    if isinstance(row_type, str) and row_type.startswith("api-request"):
        return True
    if row_type == "attachment":
        att = obj.get("attachment")
        return isinstance(att, dict) and att.get("type") == "auto_mode_rules"
    return False


def opened(row: dict[str, Any]) -> Iterator[str]:
    """Each string that says what ROW opened (S27): all of a tool call's `input`, and an attachment's own file names.

    Whether the call worked is not asked: one that failed may have printed a file first. A person's words, the model's,
    a title, a tool's answer, a deny rule and a listing's entries only name a folder, and are not given."""
    stack: list[tuple[Any, bool]] = [(row, False)]
    while stack:
        cur, attached = stack.pop()
        if isinstance(cur, list):
            stack.extend((v, attached) for v in cur)
            continue
        if not isinstance(cur, dict):
            continue
        kind = cur.get("type")
        call = isinstance(kind, str) and kind.endswith("tool_use")   # server_tool_use and mcp_tool_use too
        for key, value in cur.items():
            if call and key == "input":
                yield from _iter_strings(value)
            elif isinstance(value, str):
                if attached and key.lower().endswith(_FILE_KEYS):
                    yield value
            else:
                stack.append((value, attached or (cur is row and kind == "attachment" and key == "attachment")))


def _read_file(path: str | os.PathLike[str]) -> tuple[
    Optional[os.stat_result], set[str], list[dict[str, Any]], list[bytes], bool, bool, str, int, int, float
]:
    """Open PATH once (`O_NOFOLLOW`, regular file) and parse every complete `\n`-terminated JSONL line."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(os.fspath(path), flags)
    except OSError:
        return None, set(), [], [], False, True, "unreadable", 0, 0, 0.0
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            os.close(fd)
            return None, set(), [], [], False, True, "not a regular file", 0, 0, 0.0
        fh = os.fdopen(fd, "rb")
    except OSError:
        with contextlib.suppress(OSError):
            os.close(fd)
        return None, set(), [], [], False, True, "unreadable", 0, 0, 0.0

    cwds: set[str] = set()
    rows: list[dict[str, Any]] = []
    kept: list[bytes] = []
    kept_cwd = False
    other_hold, hold_reason = False, ""
    lines_dropped = bytes_in = 0
    decode_s = 0.0
    with fh:
        try:
            for raw in fh:
                if not raw.endswith(b"\n"):
                    break   # trailing partial line at EOF: stop reading before any concurrent append
                bytes_in += len(raw)
                if b"\x00" in raw:
                    other_hold, hold_reason = True, hold_reason or "malformed"
                    continue
                t0 = time.monotonic()
                try:
                    obj = json.loads(raw)
                except (ValueError, RecursionError):
                    other_hold, hold_reason = True, hold_reason or "malformed"
                    continue
                finally:
                    decode_s += time.monotonic() - t0
                if not isinstance(obj, dict):
                    other_hold, hold_reason = True, hold_reason or "malformed"
                    continue
                cwd = obj.get("cwd")
                has_cwd = isinstance(cwd, str) and bool(cwd)
                if has_cwd:
                    cwds.add(cwd)
                if passed_over(obj):
                    lines_dropped += 1
                    continue
                rows.append(obj)
                if has_cwd:
                    kept.append(raw)
                    kept_cwd = True
                elif obj.get("type") == "forked-from":
                    kept.append(raw)
                else:
                    lines_dropped += 1
        except OSError:
            other_hold, hold_reason = True, hold_reason or "unreadable"
    return st, cwds, rows, kept, kept_cwd, other_hold, hold_reason, lines_dropped, bytes_in, decode_s


def judge(
    path: str | os.PathLike[str],
    snap: openplace.Snapshot,
    *,
    fence: Optional[PathFence] = None,
    stage: Optional[str | os.PathLike[str]] = None,
    place_cache: Optional[dict[str, tuple[str, Optional[str]]]] = None,
) -> Verdict:
    """Read PATH once (`O_NOFOLLOW`, regular file), judge every `cwd` and what each row opened, and stage only on `send`."""
    if not snap.whole:
        raise openplace.Refused("a folder a confidential entry leads through does not read")
    pf = build_fence(snap) if fence is None else fence
    cache = {} if place_cache is None else place_cache
    t_start = time.monotonic()

    st, cwds, rows, kept, kept_cwd, read_hold, hold_reason, lines_dropped, bytes_in, decode_s = _read_file(path)
    if st is None:
        return Verdict("hold", hold_reason, other_hold=True, scan_s=time.monotonic() - t_start)

    other_hold = read_hold
    git_s = 0.0
    withdraw_reasons: set[str] = set()
    gone_cwds: set[str] = set()
    guarded = open_seen = False
    for cwd in cwds:
        if cwd not in cache:
            t_git = time.monotonic()
            cache[cwd] = openplace.place(cwd, snap)
            git_s += time.monotonic() - t_git
        ans, _ = cache[cwd]
        if ans == "open":
            open_seen = True
        elif ans == "guarded":
            guarded = True
        elif ans == "gone":
            gone_cwds.add(cwd)
        elif ans == "unread":
            other_hold, hold_reason = True, hold_reason or "unread"
        else:
            withdraw_reasons.add(ans)

    if not withdraw_reasons:
        if any(pf.hit_text(text) for row in rows for text in opened(row)):
            withdraw_reasons.add("opened")

    if not cwds:
        other_hold = True
    elif not kept_cwd and not read_hold and not withdraw_reasons:
        withdraw_reasons.add("no kept cwd")

    if withdraw_reasons:
        action, reason, bytes_out, lines_kept = "withdraw", _pick_withdraw_reason(withdraw_reasons), 0, 0
    elif other_hold or gone_cwds:
        action = "hold"
        reason = hold_reason or ("gone" if (gone_cwds and not other_hold) else "no cwd")
        bytes_out = lines_kept = 0
    else:
        action, reason = "send", "guarded" if guarded else "open"
        bytes_out, lines_kept = sum(len(c) for c in kept), len(kept)
        if stage is not None:
            _write_staged(Path(stage), kept, st)

    scan_s = max(0.0, time.monotonic() - t_start - decode_s - git_s)
    return Verdict(
        action, reason, frozenset(withdraw_reasons), frozenset(gone_cwds), other_hold, guarded, open_seen,
        lines_kept, lines_dropped, bytes_in, bytes_out, decode_s, git_s, scan_s,
    )
