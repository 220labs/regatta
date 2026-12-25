"""todo_gate — backlog-flow S1: the filer's gate, labels, Seen again state restore, and the filing record.

Loaded lazily by `bin/todo-md` for `file` and `drain` (`lint`, `list`, `check-id`, `done` and `migrate` stay
stdlib-only). Python 3.9+, standard library only.

Rules (docs/backlog-flow-2026-12-18.md R1, R3, R9, R11, R16, R17):
  - R1: a small class A finding (xs or s, Auto: yes, Reversible: yes) in a file its branch changed is refused
    with exit 5 before any outbox write and recorded in `bug-filings.jsonl`, unless `not_here` names one of
    `host <name>`, `landed`, or `brief` (or `wharf/fix-here` is `off`).
  - R16: where the loop has a `build-review.json` or `build-review-finish.json` record, the verifier's class
    for the finding overrides a downgrade: a class B filing the record calls class A is refused (exit 5 when
    it is an R1 fix-here finding, exit 2 otherwise).
  - R3, R17: labels at create are `("bug", "latent")` for class B, `("bug", "held")` for class A outside the
    small unattended head (size m or l, Auto not yes, or Reversible not yes), and `("bug",)` for takeable
    class A.
  - R9: `Seen again` searches open bugs and `expired` closes of the last 30 days, and restores a `latent` or
    `expired` bug to its own state (takeable class A live, held held, class B latent) with its clock reset.
  - R11: `bug-filings.jsonl` records `not_here` by reason, own-diff class B, overflow-comment findings, and
    every exit-5 refusal with its key, branch and path.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

EXPIRED_DAYS = 30
GIT_TIMEOUT = 30
RECORD_BUILD = "build-review.json"
RECORD_FINISH = "build-review-finish.json"
NOT_HERE_REASONS = ("host", "landed", "brief")
_NOT_HERE_RE = re.compile(
    r"^(?:(host)[ \t]+([A-Za-z0-9][A-Za-z0-9._-]*)|(landed)|(brief))"
    r"(?:[ \t]*(?:—|--|:|-)[ \t]*\S.*)?$"
)
_NOT_FILES = {"and/or", "e.g", "i.e", "README.md", "CHANGELOG.md", "AGENTS.md", "CLAUDE.md", "TODO.md"}
_STOP = set(
    "the a an of and on in to for from its it is s with by once when there at as or be this that "
    "not are was were has have had does do did will can may should would could".split()
)
# Verifier report block grammar (matching wharf-runs' bin/build-review confirmed_blocks).
_VERDICT_RE = re.compile(r"(?i)^\W*verdict\W*:\W*([A-Z][A-Z-]*)")
_EVIDENCE_RE = re.compile(r"(?i)^\W*evidence\W*:\W*(.*)")
_CLASS_RE = re.compile(r"(?i)^\W*class\W*:\W*([A-D])(?![A-Za-z0-9])")
_FIELD_RE = re.compile(r"(?i)^\W*(verdict|evidence|fix|why|severity|claim|recommended|reversible)\W*:")
_HEAD_SEV_RE = re.compile(r"(?:—|--|\s-)\s*\[\s*(S[123?])(?![\w?])[^\]\n]*\]")
_HEAD_LOC_RE = re.compile(r"\s(?:—|--|-|–)\s|\s\[\s*S[123?]\s*\]")
_HEAD_WORD_RE = re.compile(r"^[>#*`(\[-]*(.*?)[`*)\],;.]*$")
# a line that only numbers the item (`Item 1`, `## Finding 2`, `## 7`), above its head: build-review's LABEL_RE, the word
# optional, as recorded reports write it
_LABEL_RE = re.compile(r"(?i)^[\s#*_-]*(?:(?:item|finding)\s+#?)?\d+[\s*_:.]*$")
_TAG_LINE_RE = re.compile(r"^[\s*_]*(?:(?:—|--|-)\s*)?(\[\s*S[123?](?![\w?])[^\]\n]*\])(.*)$")   # a tag opening its own line
_NAMED_SEV_RE = re.compile(r"(?i)(?<![\w-])S([123])(?![\w-])")
_NO_EVIDENCE_RE = re.compile(
    r"(?i)^\W*(none|n/?a|nothing|no evidence|a theory|theory|not (probed|shown|run|reproduced|traced))\b"
)
_BASE_REFS = (
    "refs/remotes/origin/HEAD",
    "refs/remotes/origin/main",
    "refs/heads/main",
    "refs/remotes/origin/master",
    "refs/heads/master",
)


def not_here_reason(value: Any) -> str | None:
    """Return canonical reason ('host', 'landed', 'brief') when VALUE is a valid single-line R1 reason."""
    if not isinstance(value, str) or len((value + "x").splitlines()) > 1:
        return None
    m = _NOT_HERE_RE.fullmatch(value.strip())
    if not m:
        return None
    return m.group(1) or m.group(3) or m.group(4)


def _first_word(val: Any) -> str:
    parts = str(val or "").split()
    return parts[0].rstrip(".,;:—").lower() if parts else ""


def is_takeable_head(cls: str, size: str, auto: str, reversible: str) -> bool:
    """True for a small class A head in the unattended class (xs or s, Auto: yes, Reversible: yes)."""
    return (
        cls.strip().upper() == "A"
        and size.strip().lower() in ("xs", "s")
        and auto.strip().lower() == "yes"
        and reversible.strip().lower() == "yes"
    )


def finding_state(f: dict[str, Any]) -> str:
    """Return 'latent' for class B, 'live' for takeable class A, or 'held' for other class A."""
    if str(f.get("class") or "").strip().upper() == "B":
        return "latent"
    if is_takeable_head(
        str(f.get("class") or ""),
        str(f.get("size") or ""),
        str(f.get("auto") or ""),
        str(f.get("reversible") or ""),
    ):
        return "live"
    return "held"


def issue_labels(f: dict[str, Any]) -> tuple[str, ...]:
    """Labels given to a newly created bug issue (R3, R17)."""
    st = finding_state(f)
    if st == "latent":
        return ("bug", "latent")
    if st == "held":
        return ("bug", "held")
    return ("bug",)


def _head_map(body: Any) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in str(body or "").replace("\r\n", "\n").split("\n"):
        if not line.strip():
            break
        k, sep, v = line.partition(": ")
        if sep and k and k not in out:
            out[k] = v.strip()
    return out


def _labels_of(labels: Any) -> set[str]:
    return {str(x.get("name") if isinstance(x, dict) else x) for x in (labels or [])}


def target_own_state(data: dict[str, Any], fallback_state: str | None = None) -> str:
    """Determine an existing issue's own state ('live', 'held', or 'latent') for R9 restoration."""
    labels = _labels_of(data.get("labels"))
    if "held" in labels:
        return "held"
    h = _head_map(data.get("body"))
    cls = _first_word(h.get("Class"))
    if cls == "b":
        return "latent"
    if cls == "a":
        if (
            "imported" not in labels
            and _first_word(h.get("Size")) in ("xs", "s")
            and _first_word(h.get("Auto")) == "yes"
            and _first_word(h.get("Reversible")) == "yes"
        ):
            return "live"
        return "held"
    if "imported" in labels:
        return "held"
    if fallback_state in ("live", "held", "latent"):
        return fallback_state
    return "latent" if "latent" in labels else "live"


def off_road(labels: set[str], skip: tuple[str, ...]) -> set[str]:
    """The labels of SKIP (todo-md's SAME_SKIP) among a bug's LABELS that keep a sighting off it. Its one attempt failed:
    no run has it, so its own key's return still counts, open or expired (backlog-flow R9, R19)."""
    return labels & (set(skip) - ({"ops:auto", "ops:failed"} if "ops:failed" in labels else set()))


def parse_iso_ts(raw: Any) -> float | None:
    """Parse a GitHub ISO-8601 timestamp into POSIX seconds, or None if missing/malformed."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        return dt.datetime.fromisoformat(raw.strip().replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def expired_since_iso(now_ts: float | None = None) -> str:
    """UTC ISO lower bound for the 30-day expired-bug candidate window."""
    t = dt.datetime.fromtimestamp(now_ts if now_ts is not None else time.time(), tz=dt.timezone.utc)
    return (t - dt.timedelta(days=EXPIRED_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_recent_expired(it: dict[str, Any], now_ts: float | None = None) -> bool:
    """True when issue IT is closed, carries `expired`, and closed within EXPIRED_DAYS (30 days)."""
    if it.get("state") != "closed" or "expired" not in _labels_of(it.get("labels")):
        return False
    if it.get("state_reason") in ("completed", "duplicate"):   # a person's close since: send_seen never reopens it
        return False
    ts = parse_iso_ts(it.get("closed_at"))
    if ts is None:
        ts = parse_iso_ts(it.get("updated_at"))
    if ts is None:
        return False
    now = now_ts if now_ts is not None else time.time()
    return (now - ts) <= EXPIRED_DAYS * 86400


def _gone_status(st: int, why: Any) -> bool:
    return st in (404, 410) or bool(re.search(r"\(HTTP 4(04|10)\)", str(why or "")))


def _refused_for_good(st: Any, why: Any, data: Any = None) -> bool:
    """A 4xx no retry mends (no rights, the issue gone or locked), never a timeout, a rate limit, a token a later drain
    may hold again (401) or a 5xx. GitHub says a rate limit with 403 too: its message is in the reply on the REST road
    and in WHY on the gh road, and a 403 that says nothing is read as one (build review round 2)."""
    text = str(why or "")
    msg = str(data.get("message") or "") if isinstance(data, dict) else ""
    if not (isinstance(st, int) and not isinstance(st, bool) and st):   # the gh road answers 0, its code in the text
        m = re.search(r"\bHTTP (\d{3})\b", text)
        st = int(m.group(1)) if m else 0
    if not 400 <= st < 500 or st in (401, 408, 429) or re.search(r"(?i)rate limit|abuse", text + " " + msg):
        return False
    if st == 403:
        return bool(msg.strip() or re.sub(r"(?i)^gh:\s*|\(?\bHTTP 403\b\)?", "", text).strip())
    return True


def restore_seen_state(
    a: Any,
    dest: str,
    number: int,
    data: dict[str, Any],
    want: str,
) -> tuple[bool, str | None, bool]:
    """Reopen an expired issue and restore its own labels ('live', 'held', 'latent'): (ok, why, refused for good)."""
    labels = _labels_of(data.get("labels"))
    if data.get("state") != "open":
        st, d, why = a.gh_api("PATCH", "/repos/%s/issues/%d" % (dest, number), {"state": "open"})
        if why:
            return False, "reopening #%d did not complete (%s)" % (number, why), _refused_for_good(st, why, d)
    to_add: list[str] = []
    if "bug" not in labels:
        to_add.append("bug")
    if want == "held" and "held" not in labels:
        to_add.append("held")
    if want == "latent" and "latent" not in labels:
        to_add.append("latent")
    # an add that will pass on a retry keeps `expired`, so the retry reads the bug's own state again; one refused for
    # good still drops `expired`, since nothing retries it; the first failure is the answer
    failed: tuple[bool, str | None, bool] | None = None
    if to_add:
        st, d, why = a.gh_api("POST", "/repos/%s/issues/%d/labels" % (dest, number), {"labels": to_add})
        if why:
            failed = (False, "labelling #%d did not complete (%s)" % (number, why), _refused_for_good(st, why, d))
    to_drop = ["expired"] if "expired" in labels else []
    if want in ("live", "held") and "latent" in labels:
        to_drop.append("latent")
    if want == "latent" and "held" in labels:
        to_drop.append("held")
    if failed is not None:
        # a retry may pass: nothing drops; refused for good: only `expired` goes, and `latent` or `held` stays, so a bug
        # whose own state could not be written never reads as takeable
        to_drop = [lbl for lbl in to_drop if lbl == "expired"] if failed[2] else []
    for lbl in to_drop:
        st, d, why = a.gh_api(
            "DELETE",
            "/repos/%s/issues/%d/labels/%s" % (dest, number, quote(lbl, safe="")),
        )
        if why and not _gone_status(st, why) and failed is None:
            failed = (False, "removing label %s on #%d did not complete (%s)" % (lbl, number, why),
                      _refused_for_good(st, why, d))
    return failed or (True, None, False)


def _run_git(cwd: str, *args: str) -> bytes | None:
    try:
        r = subprocess.run(
            ["git", "-C", cwd, *args],
            capture_output=True,
            stdin=subprocess.DEVNULL,
            timeout=GIT_TIMEOUT,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _git_str(cwd: str, *args: str) -> str:
    # one terminator off and the bytes as the filesystem names them: a path git prints may end in a space or a CR
    raw = _run_git(cwd, *args)
    if raw is None:
        return ""
    return os.fsdecode(raw[:-1] if raw.endswith(b"\n") else raw)


def _git_nul_paths(cwd: str, *args: str) -> set[str]:
    raw = _run_git(cwd, *args)
    if raw is None:
        return set()
    return {os.fsdecode(p) for p in raw.split(b"\0") if p}


def _base_ref(wt: str) -> tuple[str | None, str]:
    for ref in _BASE_REFS:
        if _git_str(wt, "rev-parse", "-q", "--verify", ref + "^{commit}"):
            if ref == "refs/remotes/origin/HEAD":
                sym = _git_str(wt, "symbolic-ref", "-q", "--short", ref)
                short = sym.split("/", 1)[1] if "/" in sym else "main"
            elif ref.startswith("refs/remotes/origin/"):
                short = ref[len("refs/remotes/origin/"):]
            else:
                short = ref[len("refs/heads/"):]
            return ref, short
    return None, "main"


def _worktree_for_branch(repo: str, branch: str) -> str | None:
    raw = _run_git(repo, "worktree", "list", "--porcelain", "-z")
    if raw is None:
        return None
    cur_wt: str | None = None
    want = "refs/heads/" + branch
    for field in raw.split(b"\0"):   # NUL-separated: a path keeps its trailing space, CR or non-UTF-8 byte
        line = os.fsdecode(field)
        if line.startswith("worktree "):
            cur_wt = line[len("worktree "):]
        elif line.startswith("branch ") and line[len("branch "):] == want and cur_wt:
            return cur_wt
        elif not line:
            cur_wt = None
    return None


def _same_checkout(c: Any, path: str, home: str) -> bool:
    got = c.git_checkout(path)
    if not got or not home:
        return False
    return os.path.realpath(got) == os.path.realpath(home)


def branch_context(
    c: Any,
    repo: str,
    home: str,
    loop: str | None,
    cwd: str | None = None,
) -> dict[str, Any]:
    """Resolve the active branch, its tip sha, changed files, tracked files, and candidate worktrees."""
    base_ref, base_short = _base_ref(repo)
    wt, branch, tip_ref = repo, "", ""
    wts: list[str] = [repo]
    # the branch the loop names comes before <repo>'s own and the shell's cwd: a session in another worktree of the repo
    # filing for this loop is judged on the loop's branch, never its own
    lb = loop[len("finish:"):] if loop and loop.startswith("finish:") else (loop or "")
    if lb and lb != base_short:
        found_wt = _worktree_for_branch(repo, lb)
        if found_wt and os.path.isdir(found_wt):   # a removed worktree git still lists judges nothing
            wt, branch, tip_ref = found_wt, lb, "HEAD"
            wts = list(dict.fromkeys([found_wt, repo]))
        elif _git_str(repo, "rev-parse", "-q", "--verify", "refs/heads/%s^{commit}" % lb):
            wt, branch, tip_ref = repo, lb, "refs/heads/" + lb
        elif _git_str(repo, "rev-parse", "-q", "--verify", "refs/remotes/origin/%s^{commit}" % lb):
            wt, branch, tip_ref = repo, lb, "refs/remotes/origin/" + lb
        elif lb.startswith("claude/") or (loop or "").startswith("finish:"):
            # the loop's branch is gone (landed, pruned): judged on none, never on the branch <repo> or the shell is on
            return {"wt": repo, "wts": [], "branch": None, "tip": None, "base": None, "changed": set(), "tracked": set()}
    if not branch:
        b_repo = _git_str(repo, "symbolic-ref", "-q", "--short", "HEAD")
        if b_repo and b_repo != base_short:
            wt, branch, tip_ref = repo, b_repo, "HEAD"
    cur = cwd or os.getcwd()
    if cur and os.path.isdir(cur) and _same_checkout(c, cur, home):
        cur_top = _git_str(cur, "rev-parse", "--show-toplevel") or cur
        if cur_top not in wts:
            wts.append(cur_top)
        if not branch:
            b_cwd = _git_str(cur_top, "symbolic-ref", "-q", "--short", "HEAD")
            if b_cwd and b_cwd != base_short:
                wt, branch, tip_ref = cur_top, b_cwd, "HEAD"
    if not branch or not base_ref:
        return {"wt": wt, "wts": wts, "branch": branch or None, "tip": None, "base": None, "changed": set(),
                "tracked": set()}
    tip_sha = _git_str(wt, "rev-parse", "-q", "--verify", tip_ref + "^{commit}")
    mb = _git_str(wt, "merge-base", base_ref, tip_ref)
    # a branch forked from a local main ahead of origin's (`/finish --local`) owns only what it changed since that fork
    local = "refs/heads/" + base_short
    if mb and base_ref != local:
        lmb = _git_str(wt, "merge-base", local, tip_ref)
        if lmb and lmb != mb and _run_git(wt, "merge-base", "--is-ancestor", mb, lmb) is not None:
            mb = lmb
    changed: set[str] = set()
    new: set[str] = set()   # new, not yet added
    if mb and tip_sha:
        changed |= _git_nul_paths(wt, "diff", "--name-only", "--no-renames", "-z", mb, tip_ref)
        if tip_ref == "HEAD":
            changed |= _git_nul_paths(wt, "diff", "--name-only", "--no-renames", "-z", mb)
            new = _git_nul_paths(wt, "ls-files", "--others", "--exclude-standard", "-z")
    tracked = _git_nul_paths(wt, "ls-files", "-z") | changed
    # a stray copy of a tracked file never makes that file's short path name two (the landing review)
    names = {os.path.basename(t) for t in tracked}
    tracked |= {p for p in new if os.path.basename(p) not in names}
    changed |= new
    if wt not in wts:
        wts.insert(0, wt)
    return {"wt": wt, "wts": wts, "branch": branch, "tip": tip_sha or None, "base": mb or None, "changed": changed,
            "tracked": tracked}


def paths_patch(wt: str, base: str | None, head: str | None, paths: list[str]) -> str | None:
    """A digest of what HEAD changed in PATHS since BASE, or None when git does not say: the diff's text with its `index`
    lines and hunk line numbers left out and no context, so a rebase or a curation of the same change keeps it and a
    fix moves it. A refusal's row holds it at the refusal; a report asks it of the landed head (backlog-flow G3)."""
    if not (base and head and paths):
        return None
    raw = _run_git(wt, "--literal-pathspecs", "-c", "diff.noprefix=false", "-c", "diff.mnemonicPrefix=false", "diff",
                   "--no-ext-diff", "--no-textconv", "--no-color", "--no-renames", "--diff-algorithm=myers",
                   "--binary", "-U0", base, head, "--", *sorted(paths))
    if raw is None:
        return None
    kept = [b"@@" if ln.startswith(b"@@ ") else ln for ln in raw.split(b"\n") if not ln.startswith(b"index ")]
    return hashlib.sha256(b"\n".join(kept)).hexdigest()


def _strip_roots(path: str, tops: tuple[str, ...]) -> str:
    p = os.path.expanduser(path) if path.startswith("~/") else path
    for root in tops:
        if not root:
            continue
        for cand in (root.rstrip("/"), os.path.realpath(root).rstrip("/")):
            if cand and p.startswith(cand + "/"):
                p = p[len(cand) + 1:]
                break
    while p.startswith("./"):
        p = p[2:]
    return p.rstrip("/")


_LINES_RE = re.compile(r"(?::|#L)(\d{1,7}(?:[-–,]L?\d{1,7})*)(?!\w)")
_SPAN_MAX = 1000    # a range over this many lines names the file, not a place in it: no line
_SPAN_EXACT = 10    # more lines than this are a span: a block inside it is near it, never at its very line


def line_numbers(text: str) -> set[int]:
    """The lines TEXT's places name: `:12`, `#L12`, a list `:10,150` and every line of a range `:100-180`."""
    out: set[int] = set()
    for spec in _LINES_RE.findall(re.sub(r"[^\s,;()\[\]{}<>`'\"]*://[^\s,;()\[\]{}<>`'\"]*", " ", text)):
        for part in spec.replace("L", "").replace("–", "-").split(","):
            ends = [int(x) for x in part.split("-")]
            lo, hi = min(ends), max(ends)
            if hi - lo <= _SPAN_MAX:
                out.update(range(lo, hi + 1))
    return out


def _path_of(tok: str) -> str:
    """A token's path: its line, its anchor and a symbol after a colon (`a.py:load`, `a.py::load`) cut off."""
    return re.split(r"#|:", tok, maxsplit=1)[0]


def extract_paths_and_lines(text: str, tops: tuple[str, ...] = ()) -> tuple[list[str], set[int]]:
    """Extract normalized candidate file paths and line numbers from a Where: line or verifier head."""
    paths: list[str] = []
    for raw in re.split(r"[\s,;()\[\]{}<>`'\"]+", str(text or "")):
        if not raw or "://" in raw:
            continue
        p = _strip_roots(_path_of(raw).lstrip("*").rstrip(".,;!*`"), tops)
        if p and p not in (".", "..") and p not in paths:
            paths.append(p)
    return paths, line_numbers(str(text or ""))


def resolve_repo_paths(candidates: list[str], tracked: set[str]) -> list[str]:
    """Resolve candidate path tokens against the repo's known files (exact match, else unique suffix)."""
    out: list[str] = []
    for p in candidates:
        hit: str | None = None
        if p in tracked:
            hit = p
        elif p not in _NOT_FILES and ("/" in p or "." in p):
            suffix = "/" + p
            matches = [t for t in tracked if t.endswith(suffix)]
            if len(matches) == 1:
                hit = matches[0]
        if hit and hit not in out:
            out.append(hit)
    return out


def matched_branch_paths(
    where_text: str,
    changed: set[str],
    tracked: set[str],
    tops: tuple[str, ...],
) -> list[str]:
    """Return repo-relative paths in CHANGED that WHERE_TEXT names."""
    if not changed:
        return []
    cands, _lines = extract_paths_and_lines(where_text, tops)
    # the Where's first file is its place; a later word counts only when shaped like a path, and a root file the
    # prose mentions in passing (`writes a TODO.md line`) is never the finding's own
    allk = tracked | changed

    def placed(c: str) -> bool:   # a root file is the place only where the Where gives it a line (`TODO.md:12`)
        return c not in _NOT_FILES or bool(re.search(r"(?<![\w./-])%s(?::|#L)\d" % re.escape(c), where_text))

    first = next((i for i, c in enumerate(cands) if (c not in _NOT_FILES and ("/" in c or "." in c))
                  or (placed(c) and resolve_repo_paths([c], allk))), None)   # a path, tracked or not, or a repo file
    if first is None:   # a root file named in passing is the place only when the Where names nothing else
        first = next((i for i, c in enumerate(cands) if resolve_repo_paths([c], allk)), None)
    if first is None:
        return []
    cands = [c for i, c in enumerate(cands)
             if i == first or (i > first and c not in _NOT_FILES and ("/" in c or "." in c))]
    # a tracked file first: a stray untracked copy never makes a short path name two files
    resolved = [p for c in cands for p in resolve_repo_paths([c], tracked) or resolve_repo_paths([c], allk)]
    return [p for p in dict.fromkeys(resolved) if p in changed]


def _block_head_idx(lines: list[str], verdict_idx: int) -> int:
    j = verdict_idx - 1
    while j >= 0 and (not lines[j].strip() or lines[j].strip().startswith("```")):
        j -= 1
    while (
        j > 0
        and lines[j - 1].strip()
        and not lines[j - 1].strip().startswith("```")
        and not _FIELD_RE.match(lines[j - 1])
        and not _FIELD_RE.match(lines[j])
        and not _CLASS_RE.match(lines[j - 1])
    ):
        j -= 1
    return j


def _is_place(word: str) -> bool:
    m = _HEAD_WORD_RE.match(word)
    p = re.split(r"#L\d|:\d", m.group(1) if m else "", maxsplit=1)[0]
    return "/" in p or bool(re.search(r"\w\.\w|\w:\d", m.group(1) if m else ""))


def _plain_head(lines: list[str], h: int, verdict_idx: int) -> tuple[int, str, bool]:
    """(index, head, joined) of the block whose paragraph starts at H: a line that only numbers the item passed over, and
    a head parted over two lines, its place and its tag, joined (JOINED, on the second), as build-review reads both."""
    k = h + 1 if h + 1 < verdict_idx and lines[h + 1].strip() and _LABEL_RE.match(lines[h]) else h
    a, b = lines[k].strip(), lines[k + 1].strip() if k + 1 < verdict_idx else ""
    on_a, on_b = _TAG_LINE_RE.match(a), _TAG_LINE_RE.match(b)
    places = [w for w in re.split(r"[\s,;]+", re.sub(r"\s*(?:—|--|-)$", "", a)) if w]
    if on_b and places and all(_is_place(w) for w in places):
        return k + 1, "%s — %s%s" % (" ".join(places), on_b.group(1), on_b.group(2)), True
    cut = _HEAD_LOC_RE.search(b)
    if on_a and cut and not on_a.group(2).strip(" *_:.—-") and any(
            _is_place(w) for w in b.lstrip("-* ").split()[:1]):
        return k + 1, "%s — %s %s" % (b[:cut.start()], on_a.group(1), b[cut.end():]), True
    return k, lines[k].strip(), False


def _block_evidence(lines: list[str], start: int, end: int) -> str:
    for k in range(start, end):
        m = _EVIDENCE_RE.match(lines[k])
        if not m:
            continue
        stop = k + 1
        while (
            stop < end
            and lines[stop].strip()
            and not _FIELD_RE.match(lines[stop])
            and not _CLASS_RE.match(lines[stop])
            and not lines[stop].strip().startswith("```")
        ):
            stop += 1
        parts = [m.group(1).strip()] + [lines[x].strip() for x in range(k + 1, stop)]
        return " ".join(x for x in parts if x)
    return ""


def _path_like(raw_paths: list[str]) -> list[str]:
    return [p for p in raw_paths if p not in _NOT_FILES and ("/" in p or "." in p)]


def _block_paths(raw_paths: list[str], tracked: set[str]) -> list[str]:
    """The repo files RAW_PATHS name: a fileless place (a function, `client.fetch()`, `read/write`, `3.13`) names none.

    With the repo's files known, a token no file is or ends with is no path unless it is shaped as a file's, and an
    ambiguous basename still is one; with none known, any path-like token is one (build review fix round 1)."""
    if not tracked:
        return _path_like(raw_paths)
    return resolve_repo_paths(raw_paths, tracked) or [
        p for p in _path_like(raw_paths)
        if any(t == p or t.endswith("/" + p) for t in tracked) or _file_shaped(p)
    ]


def _file_shaped(p: str) -> bool:
    """A real file the repo does not track (another repo's, another checkout's, one since deleted): rooted (`/`, `~`),
    or a folder and a name with an extension; never `client.fetch()`, `read/write` or `3.13` (build review round 2)."""
    return p.startswith(("/", "~")) or bool(re.search(r"/[^/]*[A-Za-z0-9_-]\.[A-Za-z0-9]{1,8}$", p))


def _round_left_nothing(rnd: dict[str, Any], tops: tuple[str, ...], tracked: set[str]) -> bool:
    """True when a round left no confirmed finding unfixed at the bar: none left, and its fixes cover its non-S3 blocks.

    A round whose verifier refuted every item (OK-BUT, UNVERIFIABLE) or lowered it to S3 keeps its report in `findings`
    and still left nothing (the build review's fix round 1)."""
    if int(rnd.get("left") or 0):
        return False
    blocks = parse_verifier_blocks(rnd.get("findings"), tops, tracked)
    return int(rnd.get("fixed") or 0) >= sum(1 for b in blocks if b.get("sev") != "S3")


def parse_verifier_blocks(findings: Any, tops: tuple[str, ...], tracked: set[str]) -> list[dict[str, Any]]:
    """Parse confirmed WRONG blocks from a round's `findings` text (or synthetic list of dicts)."""
    if isinstance(findings, list):
        out_list: list[dict[str, Any]] = []
        for item in findings:
            if not isinstance(item, dict) or item.get("fixed"):
                continue
            cls = str(item.get("class") or item.get("cls") or "").strip().upper()
            sev = str(item.get("sev") or item.get("severity") or "").strip().upper()
            head = str(item.get("head") or item.get("where") or "").strip()
            claim = str(item.get("finding") or item.get("claim") or head).strip()
            ev = str(item.get("evidence") or item.get("body") or "").strip()
            raw_paths, lns = extract_paths_and_lines(head, tops)
            if cls in ("A", "B", "C", "D"):
                out_list.append(
                    {"head": head, "claim": claim, "cls": cls, "sev": sev, "evidence": ev,
                     "paths": _block_paths(raw_paths, tracked), "lines": lns}
                )
        return out_list
    if not isinstance(findings, str) or not findings.strip():
        return []
    lines = findings.splitlines()
    at = [i for i, ln in enumerate(lines) if _VERDICT_RE.match(ln)]
    heads = [_block_head_idx(lines, i) for i in at]
    out: list[dict[str, Any]] = []
    for idx, v_line in enumerate(at):
        h = heads[idx]
        word = (_VERDICT_RE.match(lines[v_line]).group(1) or "").upper()  # type: ignore[union-attr]
        end = heads[idx + 1] if idx + 1 < len(at) and heads[idx + 1] > v_line else (at[idx + 1] if idx + 1 < len(at) else len(lines))
        h, head_text, joined = _plain_head(lines, h, v_line) if h >= 0 else (h, "", False)
        start = h + 1 if h >= 0 else 0
        ev = _block_evidence(lines, start, end)
        if word != "WRONG" or not ev or _NO_EVIDENCE_RE.match(ev):
            continue
        cls = next((m.group(1).upper() for k in range(start, end) for m in [_CLASS_RE.match(lines[k])] if m), "")
        if not cls:
            continue
        loc_part = _HEAD_LOC_RE.split(head_text, maxsplit=1)[0]
        raw_paths: list[str] = []
        lns = line_numbers(loc_part)
        for w in re.split(r"[\s,;]+", loc_part):
            wm = _HEAD_WORD_RE.match(w)
            p = _strip_roots(re.split(r"#L\d|:", wm.group(1) if wm else "", maxsplit=1)[0].rstrip("*`"), tops)
            if p and ("/" in p or "." in p) and p not in raw_paths:
                raw_paths.append(p)
        sev_m = _HEAD_SEV_RE.search(head_text)
        sev = sev_m.group(1).upper() if sev_m else ""
        claim = head_text[sev_m.end():].strip() if sev_m else head_text
        if joined and any("S" + m.group(1) != sev for m in _NAMED_SEV_RE.finditer(claim)):
            sev = ""   # changed in words (`raised to S1`): unread, as build-review leaves it
        out.append(
            {"head": head_text, "claim": claim, "cls": cls, "sev": sev, "evidence": ev,
             "paths": _block_paths(raw_paths, tracked), "lines": lns}
        )
    return out


def _read_record_file(wt: str, name: str) -> dict[str, Any] | None:
    gd = _git_str(wt, "rev-parse", "--absolute-git-dir")
    if not gd:
        return None
    p = Path(gd) / "claude" / name
    if not p.is_file():
        return None
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def load_review_record(wts: list[str], branch: str | None, loop: str | None) -> dict[str, Any] | None:
    """Locate the active `build-review.json` or `build-review-finish.json` for this filing call."""
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID") or ""
    if loop and loop.startswith("finish:"):
        names = [RECORD_FINISH]
    elif loop:
        names = [RECORD_FINISH, RECORD_BUILD] if sid else [RECORD_BUILD, RECORD_FINISH]
    else:
        names = [RECORD_FINISH, RECORD_BUILD]
    for wt in wts:
        for name in names:
            d = _read_record_file(wt, name)
            if not d or not isinstance(d.get("rounds"), list):
                continue
            rec_branch = str(d.get("branch") or "")
            if branch and rec_branch and rec_branch != branch:
                continue
            rec_sid = str(d.get("session") or "")
            if loop and not loop.startswith("finish:") and name == RECORD_FINISH:
                if not (sid and rec_sid == sid):
                    continue
            if not loop:
                if sid:
                    if rec_sid != sid:
                        continue
                elif d.get("ended"):
                    continue
            elif d.get("ended") and not (sid and rec_sid == sid):
                continue
            return d
    return None


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9_]{3,}", text.lower()) if w not in _STOP and not w.isdigit()}


def _paths_share(a_paths: list[str], b_paths: list[str]) -> bool:
    return any(
        x == y or x.endswith("/" + y) or y.endswith("/" + x)
        for x in a_paths
        for y in b_paths
        if x not in _NOT_FILES and y not in _NOT_FILES
    ) or bool(set(a_paths) & set(b_paths))


def _score_block(f_lines: set[int], f_claim: set[str], f_body: set[str], f_title: str, b: dict[str, Any]) -> tuple[int, int, int]:
    b_lines: set[int] = b["lines"]
    line_score = 0
    if f_lines and b_lines:
        dist = 0 if f_lines & b_lines else min(abs(x - y) for x in f_lines for y in b_lines)
        exact = dist == 0 and max(len(f_lines), len(b_lines)) <= _SPAN_EXACT
        line_score = 2 if exact else (1 if dist <= 5 else -1)
    b_claim = _words(b["claim"])
    b_text = b["claim"].strip().lower()   # a head with no claim after its tag quotes nothing
    sub = 2 if (f_title and b_text and (f_title in b["head"].lower() or b_text in f_title)) else 0
    claim_overlap = len(f_claim & b_claim) + sub
    body_overlap = len((f_claim | f_body) & (_words(b["evidence"]) | b_claim))
    return (line_score, claim_overlap, body_overlap)


_LINE_MODES = {2: "same", 1: "near", 0: "lineless", -1: "distant"}


def _quotes(f_title: str, b: dict[str, Any]) -> bool:
    """The finding's claim and the block's are one text, the shorter inside the longer (a claim sent on as it was)."""
    b_text = " ".join(str(b.get("claim") or "").lower().split())
    return bool(f_title and b_text and len(min(f_title, b_text, key=len)) >= 6
                and (f_title in b_text or b_text in f_title))


def _claim_matches(f_title: str, f_claim: set[str], b: dict[str, Any], mode: str) -> int:
    b_claim_text = " ".join(str(b.get("claim") or "").lower().split())
    b_claim = _words(b_claim_text)
    shared = f_claim & b_claim
    min_n = min(len(f_claim), len(b_claim))
    max_n = max(len(f_claim), len(b_claim), 1)
    shortest = min(f_title, b_claim_text, key=len) if (f_title and b_claim_text) else ""
    sub_ok = bool(
        len(shortest) >= 6
        and (f_title in b_claim_text or b_claim_text in f_title)
        and (len(shared) >= 2 or (len(shared) == 1 and min_n == 1))
    )
    if mode == "same":
        ok = sub_ok or (min_n == 1 and len(shared) == 1 and max_n <= 2) or (len(shared) >= 2 and len(shared) * 3 >= min_n)
    elif mode == "near":
        # a line within five of the block's: one shared phrase ("Seen again") is another defect beside it
        ok = sub_ok or (len(shared) >= 3 and len(shared) * 3 >= min_n)
    elif mode == "lineless":
        # a side with no line: between the two, judged on the shorter claim, so dropping the line never lowers the bar
        ok = sub_ok or (len(shared) >= 3 and len(shared) * 5 >= min_n * 3)
    elif mode == "distant":
        # far lines in one file: another defect there shares a few ordinary words, so the bar is the pathless one
        ok = sub_ok or (len(shared) >= 2 and len(shared) * 5 >= max_n * 3)
    else:
        ok = sub_ok or (len(shared) >= 2 and len(shared) * 5 >= max_n * 3)
    return (len(shared) + (2 if sub_ok else 0)) if ok else 0


def _unfixed_round_blocks(
    record: dict[str, Any],
    all_rounds: list[dict[str, Any]],
    r_idx: int,
    cleaned_after: bool,
    tops: tuple[str, ...],
    tracked: set[str],
) -> list[dict[str, Any]]:
    rnd = all_rounds[r_idx]
    blocks = parse_verifier_blocks(rnd.get("findings"), tops, tracked)
    if not blocks:
        return []
    left_n = int(rnd.get("left") or 0)
    fixed_n = int(rnd.get("fixed") or 0)
    wrong_n = int(rnd.get("wrong") or 0)
    non_s3 = [b for b in blocks if b.get("sev") != "S3"]
    superseded = r_idx < len(all_rounds) - 1
    cap_act = record.get("cap_action") if isinstance(record.get("cap_action"), dict) else {}
    # a cap's fix covers the round it was recorded on: `fixed-at-cap`, or /finish's gated `fix-and-review`, whose
    # narrow round records --fixed 0 and whose fix rides on the cap action
    cap_fixed = bool(
        cap_act.get("round") == rnd.get("round")
        and (record.get("outcome") == "fixed-at-cap" or isinstance(cap_act.get("fix"), dict))
    )
    if left_n == 0 and (
        fixed_n >= len(blocks)
        or (superseded and wrong_n <= fixed_n and len(non_s3) == len(blocks))
    ):
        return []
    # a later clean round clears only a round that left nothing: what a round left stands until the loop files it
    if (cleaned_after and left_n == 0) or cap_fixed or (left_n == 0 and fixed_n > 0 and non_s3 and fixed_n >= len(non_s3)):
        return [b for b in blocks if b.get("sev") == "S3" and fixed_n < len(blocks)]
    return blocks


def record_class_of(
    record: dict[str, Any] | None,
    f: dict[str, Any],
    tracked: set[str],
    tops: tuple[str, ...],
) -> str | None:
    """Return the verifier's class ('A'..'D') for finding F from RECORD, or None when unmatched."""
    if not record:
        return None
    all_rounds = [r for r in (record.get("rounds") or []) if isinstance(r, dict)]
    if not all_rounds:
        return None
    raw_paths, f_lines = extract_paths_and_lines(str(f.get("where") or ""), tops)
    f_paths = _block_paths(raw_paths, tracked)   # a fileless Where: (a function, a command) names no path: pathless
    f_title = " ".join(str(f.get("finding") or "").lower().split())
    f_claim = _words(f_title)
    f_body = _words(str(f.get("body") or ""))
    cleaned_after = False
    standing: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []   # each round's standing blocks, the latest first
    for r_idx in range(len(all_rounds) - 1, -1, -1):
        rnd = all_rounds[r_idx]
        blocks = _unfixed_round_blocks(record, all_rounds, r_idx, cleaned_after, tops, tracked)
        if _round_left_nothing(rnd, tops, tracked):
            cleaned_after = True
        if blocks:
            standing.append((rnd, blocks))
    # the block at the finding's very line whose claim it quotes is its own, from whichever round holds it: a later
    # round's block beside it is another defect (build review, fix round 3)
    for _rnd, blocks in standing:
        own = [b for b in blocks
               if f_paths and b["paths"] and _paths_share(f_paths, b["paths"]) and _quotes(f_title, b)
               and _score_block(f_lines, f_claim, f_body, f_title, b)[0] == 2]
        if own:
            return str(max(own, key=lambda b: b["cls"] == "A")["cls"])
    for rnd, blocks in standing:
        fixed_n = int(rnd.get("fixed") or 0)
        same_ranked: list[tuple[tuple[int, int, int, bool], str]] = []
        for b in blocks:
            if not (f_paths and b["paths"] and _paths_share(f_paths, b["paths"])):
                continue
            l_sc, _c_ov, b_ov = _score_block(f_lines, f_claim, f_body, f_title, b)
            cm = _claim_matches(f_title, f_claim, b, _LINE_MODES[l_sc])
            # a claim that matches, or the very line with a word in common in a round that fixed nothing (every block
            # still stands); nearness alone never matches: a fixed block or an S3 beside it is another defect
            if cm > 0 or (l_sc == 2 and _c_ov > 0 and fixed_n == 0 and b.get("sev") != "S3"):
                same_ranked.append(((cm, l_sc, b_ov, b["cls"] == "A"), str(b["cls"])))
        if same_ranked:
            same_ranked.sort(key=lambda item: item[0], reverse=True)
            return same_ranked[0][1]
        pathless_ranked: list[tuple[tuple[int, int, bool], str]] = []
        for b in blocks:
            if f_paths and b["paths"]:
                continue
            cm = _claim_matches(f_title, f_claim, b, "pathless")
            if cm > 0:
                _l_sc, _c_ov, b_ov = _score_block(f_lines, f_claim, f_body, f_title, b)
                pathless_ranked.append(((cm, b_ov, b["cls"] == "A"), str(b["cls"])))
        if pathless_ranked:
            pathless_ranked.sort(key=lambda item: item[0], reverse=True)
            return pathless_ranked[0][1]
    return None


def filings_path(a: Any, fenced: str | None = None) -> Path | None:
    """Path to the host's append-only filing & refusal record (`bug-filings.jsonl`); FENCED, a confidential or guarded
    repo's main checkout, keeps its rows (branch, paths, keys) in its own git dir, behind its scope's fence, or None."""
    if fenced:
        gd = _git_str(fenced, "rev-parse", "--path-format=absolute", "--git-common-dir")
        return Path(gd) / "claude" / "bug-filings.jsonl" if gd else None
    env = os.environ.get("REGATTA_BUG_FILINGS")
    return Path(env) if env else (a.state_dir() / "bug-filings.jsonl")


def _append_jsonl(path: Path | None, rows: list[dict[str, Any]]) -> bool:
    """True when ROWS are written (or there are none)."""
    if not rows:
        return True
    if path is None:
        print("todo-md: the filing record did not write (its repo's git dir does not read)", file=sys.stderr)
        return False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = "".join(json.dumps(r, sort_keys=True) + "\n" for r in rows)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(payload)
    except OSError as exc:
        print("todo-md: filing record %s did not write (%s)" % (path, type(exc).__name__), file=sys.stderr)
        return False
    return True


def record_refusals(a: Any, rows: list[dict[str, Any]], fenced: str | None = None) -> None:
    """Append exit-5 fix-here refusal rows to `bug-filings.jsonl`."""
    _append_jsonl(filings_path(a, fenced), rows)


def record_filing(
    a: Any,
    *,
    repo_key: str,
    dest: str,
    branch: str | None,
    loop_id: str | None,
    not_here: dict[str, int],
    own_diff_b: int,
    comment_left: int,
    keys: list[str],
    fenced: str | None = None,
) -> bool:
    """Append a filing telemetry row when any counted event occurred: False when it did not write."""
    if not any(not_here.values()) and not own_diff_b and not comment_left:
        return True
    row = {
        "at": int(time.time()),
        "branch": branch,
        "comment_left": comment_left,
        "dest": dest,
        "keys": keys,
        "kind": "filing",
        "loop": loop_id,
        "not_here": {k: int(not_here.get(k, 0)) for k in NOT_HERE_REASONS if not_here.get(k)},
        "own_diff_b": own_diff_b,
        "repo": repo_key,
    }
    return _append_jsonl(filings_path(a, fenced), [row])


def counted_keys_for_loop(a: Any, repo_key: str, loop_id: str | None, fenced: str | None = None) -> set[str]:
    """Return finding keys already recorded in `bug-filings.jsonl` for `(repo_key, loop_id)`."""
    if not loop_id:
        return set()
    p = filings_path(a, fenced)
    if p is None or not p.is_file():
        return set()
    try:
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return set()
    seen: set[str] = set()
    for ln in lines:
        if not ln.strip():
            continue
        try:
            row = json.loads(ln)
        except ValueError:
            continue
        if not isinstance(row, dict) or row.get("kind") != "filing":
            continue
        if row.get("repo") == repo_key and row.get("loop") == loop_id:
            for k in row.get("keys") or ():
                if isinstance(k, str) and k:
                    seen.add(k)
    return seen


def filing_summary(a: Any, repo_key: str | None = None, since: float | None = None,
                   fenced: str | None = None) -> dict[str, Any]:
    """Read `bug-filings.jsonl` (FENCED's own, as filings_path) into counts and refusal entries (tests, S6's report)."""
    not_here = {k: 0 for k in NOT_HERE_REASONS}
    own_diff_b = 0
    comment_left = 0
    refusals: list[dict[str, Any]] = []
    p = filings_path(a, fenced)
    if p is None or not p.is_file():
        return {"not_here": not_here, "own_diff_b": 0, "comment_left": 0, "refusals": refusals}
    try:
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return {"not_here": not_here, "own_diff_b": 0, "comment_left": 0, "refusals": refusals}
    for ln in lines:
        if not ln.strip():
            continue
        try:
            row = json.loads(ln)
        except ValueError:
            continue
        if not isinstance(row, dict):
            continue
        if repo_key and row.get("repo") != repo_key:
            continue
        at = row.get("at")
        if since is not None and isinstance(at, (int, float)) and at < since:
            continue
        if row.get("kind") == "refusal":
            refusals.append(row)
        elif row.get("kind") == "filing":
            nh = row.get("not_here")
            if isinstance(nh, dict):
                for k in NOT_HERE_REASONS:
                    not_here[k] += int(nh.get(k) or 0)
            own_diff_b += int(row.get("own_diff_b") or 0)
            comment_left += int(row.get("comment_left") or 0)
    return {"not_here": not_here, "own_diff_b": own_diff_b, "comment_left": comment_left, "refusals": refusals}


def judge_call(
    c: Any,
    a: Any,
    *,
    repo: str,
    home: str,
    repo_key: str,
    dest: str,
    found: list[dict[str, Any]],
    loop: str | None,
    fix_here_on: bool,
    dry: bool,
    fenced: str | None = None,
) -> tuple[int, dict[str, Any]]:
    """Judge FOUND before any outbox write (R1, R16).

    Returns (rc, result):
      rc == 0: pass; result holds {"branch": ..., "tip": ..., "meta": {key: {...}}}
      rc == 2: non-fix-here R16 class downgrade refused (FAIL lines printed)
      rc == 5: fix-here finding refused (FAIL lines printed; refusal rows recorded unless dry)
    """
    ctx = branch_context(c, repo, home, loop)
    branch: str | None = ctx["branch"]
    tip: str | None = ctx["tip"]
    changed: set[str] = ctx["changed"]
    tracked: set[str] = ctx["tracked"]
    tops = tuple(dict.fromkeys([ctx["wt"], home, repo]))
    rec = load_review_record(ctx["wts"], branch, loop)
    now = int(time.time())
    now_iso = dt.datetime.fromtimestamp(now, tz=dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    bad_cls: list[str] = []
    refused_msgs: list[str] = []
    refusal_rows: list[dict[str, Any]] = []
    meta: dict[str, dict[str, Any]] = {}
    for f in found:
        fk = f["key"]
        rec_cls = record_class_of(rec, f, tracked, tops)
        given_cls = f["class"].strip().upper()
        cls_downgraded = given_cls == "B" and rec_cls == "A"
        eff_cls = "A" if cls_downgraded else given_cls
        own_paths = matched_branch_paths(f["where"], changed, tracked, tops)
        nh_reason = not_here_reason(f["not_here"]) if f.get("not_here") else None
        fix_here = (
            fix_here_on
            and bool(branch)
            and bool(own_paths)
            and not nh_reason
            and is_takeable_head(eff_cls, f["size"], f["auto"], f["reversible"])
        )
        if fix_here:
            cls_note = " (class A in the loop's review record, given as B)" if cls_downgraded else ""
            refused_msgs.append(
                "  FAIL [%s]: fix-here finding%s in %s, which branch %s changed: fix it in this branch before landing, "
                "or set `not_here` to `host <name>`, `landed` or `brief`" % (fk, cls_note, own_paths[0], branch)
            )
            refusal_rows.append({
                "at": now,
                "branch": branch,
                "dest": dest,
                "exit": 5,
                "key": fk,
                "kind": "refusal",
                "loop": loop,
                "patch": paths_patch(ctx["wt"], ctx["base"], tip, own_paths),
                "path": own_paths[0],
                "paths": own_paths,
                "repo": repo_key,
                "tip": tip,
            })
            continue
        if cls_downgraded:
            bad_cls.append(
                "  FAIL [%s]: class is 'B', while the loop's review record calls it class A: file it as class A" % fk
            )
            continue
        meta[fk] = {
            "labels": list(issue_labels(f)),
            "not_here": nh_reason,
            "own_diff": bool(own_paths),
            "seen_at": now_iso,
            "state": finding_state(f),
        }
    if refused_msgs:
        for msg in refused_msgs + bad_cls:
            print(msg)
        if not dry:
            record_refusals(a, refusal_rows, fenced)
        print(
            "todo-md: nothing filed: %d fix-here refusal(s); send the others again without them" % len(refused_msgs),
            file=sys.stderr,
        )
        return 5, {}
    if bad_cls:
        for msg in bad_cls:
            print(msg)
        print("todo-md: nothing filed: %d problem(s)" % len(bad_cls), file=sys.stderr)
        return 2, {}
    return 0, {"branch": branch, "tip": tip, "meta": meta}
