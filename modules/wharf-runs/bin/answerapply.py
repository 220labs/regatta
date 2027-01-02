#!/usr/bin/env python3
"""The one scripted road for owner answers before a build or finish starts (answer-road-redo S2).

    answerapply.py --ask ASK --repo R --branch B --worktree WT [--entry ID] [--budget S] [--session SID]
    answerapply.py tail WT      (read only: `applied <item> <rel>` for each answer at the branch's tip)

Applies waiting store rows (`ask stored --write`) and WT's own non-feedback pending rows together in a clean
disposable detached worktree at WT's HEAD (`pre`), running `ask apply --json --repo R --branch B` with
`CLAUDE_UNATTENDED=1` and `ASK_NO_ADOPT=1`. Committed answers are pushed non-force (`<sha>:refs/heads/<branch>`)
before WT is touched (or kept locally when no `origin` remote exists, `forge=none`). If push times out or fails,
`origin_holds` verifies origin with its own fixed 3 s outside `--budget`. Only once confirmed (and WT is still clean
at `pre` on `<branch>` with no live `wt_holder`) does WT fast-forward (`git merge --ff-only <sha>`) and drop its
consumed pending rows; WT's pending rows go once origin holds the commit, whether or not WT could move. Never runs
`git reset --keep`. A store that does not read applies nothing: WT's rows alone could beat a newer answer in it.

Exit taxonomy:
  0  applied             at least one answer committed and confirmed on origin (or locally for forge=none)
  1  will_recur          tree/repo fault on WT (no HEAD, wrong branch, dirty, open op, corrupt, an index.lock
                         older than LOCK_OLD) or row `will_recur`
                         (a pending row whose doc git ignores among them), or a damaged answers-store-drops.json
  2  usage               bad arguments
  3  none_waiting        store read cleanly (or this host has none) and 0 rows applied (none waited, or every row was settled/dropped)
  4  may_pass_next_time  transient failure (store unread, budget short, push/non-ff race, retryable row, pending store drop,
                         or a session that took WT after the run began, before its pending rows were synced);
                         unusable pending rows may already have moved to answers-dropped.jsonl. With no origin, a
                         "were not applied locally" line without "worktree untouched" may have moved HEAD: read it again
  5  busy                WT's `owner.json` lock or `apply.lock` is held, or git still moves WT's tree after an apply
                         (`applied` lines say what origin holds; with no origin there are none and HEAD moves on its own)
  143, 129  cut          ended by SIGTERM or SIGHUP (at the very start or end by the signal itself, -15 or -1 to a Python
                         caller). An item with no `applied` line may be on origin already, so read it and HEAD again; git may
                         still be moving WT's tree, as after a 5 (a SIGHUP ignored at the start, nohup's, stays ignored)

Stdout: `== ...` log lines (including dropped and kept rows, never the answer's words), then on exit 0 (and an origin
5) one `applied <item> <rel>` line per item whose doc commit changed. A `tip <sha>` line names the commit built on the
worktree's HEAD, answers alone, before its push: a branch found at any other tip holds someone else's work. The
`holds <item> <rel>` lines under it name that commit's answers, applied only where the branch is found at it. Stderr
passes `ask`'s and a refused push's own through, which may hold the answer's words; a reader gone from either changes
nothing. With --entry, the store rows that would apply are marked taken by it once read, and one still in the store after
the run stays so.
Stdlib and its sibling stalecopy only, Python 3.9+.
"""
import argparse
from collections import Counter
import contextlib
import errno
import fcntl
import io
import json
import math
import os
from pathlib import Path
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, Iterator, List, Optional, Sequence, Set, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))  # cq: path-load its sibling, however this file was loaded
import stalecopy  # noqa: E402

STORED_TIMEOUT = 120.0
APPLY_TIMEOUT = 120.0
PUSH_TIMEOUT = 90.0
PUSH_MIN = 10.0             # seconds of --budget a push needs left before starting
LOCK_OLD = 3600             # seconds an index.lock stands before a fire no longer waits it out
ORIGIN_HOLDS_TIMEOUT = 3.0  # fixed seconds outside --budget for ls-remote confirmation after push failure
CLEANUP_TIMEOUT = 15.0      # fixed seconds outside --budget for disposable worktree cleanup
TREE_MOVE_WAIT = 60.0       # seconds WT's fast-forward is waited on (autofinish-run's TREE_MOVE_MAX_S); never killed
INTAKE_LOCK_WAIT = 10.0     # seconds to wait for WT's intake.lock, which every writer holds only briefly
APPLY_LOCK_WAIT = 2.0       # seconds the disposable worktree's apply.lock is asked for again (a sibling's adopt pass)
STREAM_WAIT = 10.0          # seconds in all a full non-blocking stdout or stderr is waited on before it is given up
TAIL_MAX = 200              # commits `tail` reads back from HEAD
NOT_STARTED = 127           # run_cmd's code for a program that did not start
OWNER_FILE = "owner.json"
OWNER_TTL = 2 * 3600
PENDING = "pending-answers.jsonl"
BATCH_PREFIX = "pending-answers.batch-"
ANSWERS_DROPPED = "answers-dropped.jsonl"
ANSWERS_TOLD = "answers-told.json"   # helm's ask: the refused rows whose notice went out
STORE_DROPS = "answers-store-drops.json"  # superseded store keys owed once their winner commit lands on the branch
ASK_FILE = "ask.json"                # helm's ask: what this worktree's runs asked, and what was answered

DEADLINE = [None]  # type: List[Optional[float]]

PASSING_GIT_RE = re.compile(
    r"(?m)^(?:fatal|error): .*(?:File exists|cannot lock ref|[Aa]nother git process|Unable to create .*\.lock"
    r"|No space left on device|Dis[ck] quota exceeded)"
)
STORE_DROP_FAIL_RE = re.compile(
    r"(?m)^the answer store(?: keeps \d+ refused row\(s\)|: the drop did not land)"
)
# `ask stored` passes on dispatch-queue's word for a host with no queue home, and for a branch the store refuses for good
# (no claude/* one): there is no store, not one that is down
NO_STORE_RE = re.compile(r"no queue home here \(wharf-runs/queue-repo\)|answers: a claude/\* branch, not ")
# its own drop of a row origin holds: applied past it, a newer answer would later be overwritten by that row
STORED_DROP_FAIL_RE = re.compile(r"(?m)^ask stored: the drop did not land")
STORED_UNREAD_RE = re.compile(r"its history does not read, so whether it is held is unknown")
ANSWERED_RE = re.compile(r"(\S.*)#(D\d+)")   # helm's Ask-Answered trailer: `<rel>#D<n>` (answerspast.py's NAMED_RE)
UNSETTLED_REFS = ("rebase-merge", "rebase-apply", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD")


class _Terminated(BaseException):
    """Raised on SIGTERM/SIGHUP so finally blocks kill detached children and clean up temp worktrees."""

    def __init__(self, sig: int) -> None:
        super().__init__(sig)
        self.sig = sig


def bound(own: float) -> float:
    """OWN seconds, or what is left of --budget where that is less (at least 1.0)."""
    if DEADLINE[0] is None:
        return own
    return max(1.0, min(own, DEADLINE[0] - time.time()))


def budget_left() -> Optional[float]:
    if DEADLINE[0] is None:
        return None
    return DEADLINE[0] - time.time()


def _one_line(text: Any, most: int = 300) -> str:
    """TEXT folded to one line and cut: a reason holds git's or a hook's lines, and the callers parse stdout by line."""
    return " ".join(str(text or "").split())[:most]


def tail(wt: str) -> int:
    """`answerapply.py tail WT`: the answers at the branch's tip that no run has worked past, oldest first: HEAD's
    first-parent commits back to the first that is neither an answer's nor feedback's (`Board-Event:`, the same apply's),
    merges of main passed over. A fire pushes the answers and
    may then hand its entry back (a usage limit, the cap, a vendor arm that fell back to Claude), and the next fire, on
    any host, finds them in the doc with no row waiting: only the branch still says which are new to its run."""
    rc, out, _ = run_git(wt, "log", "--no-show-signature", "--first-parent", "-n", str(TAIL_MAX),
                         "--format=%x01%P%x00%(trailers:key=Ask-Answered,valueonly,unfold)%x00%(trailers:key=Board-Event,valueonly)",
                         "HEAD", timeout=30.0)
    if rc != 0:
        return 4
    found = []  # type: List[Tuple[str, str]]
    for record in out.split("\x01")[1:]:
        parents, said, feedback = (record.split("\x00") + ["", ""])[:3]
        if len(parents.split()) > 1:
            continue
        named = [m.group(2, 1) for m in (ANSWERED_RE.fullmatch(ln.strip()) for ln in said.splitlines()) if m]
        if not named and not feedback.strip():
            break
        found = named + found
    for item, rel in dict.fromkeys(found):
        print("applied %s %s" % (item, rel))
    return 0


def _push_why(err: str, rc: int) -> str:
    """Fixed phrase for a refused push: never echoes hook or remote lines (which may quote the answer) to stdout."""
    if rc == 124:
        return "push timed out"
    for raw in err.splitlines():
        ln = raw.strip()
        if ln.startswith(("! [rejected]", "! [remote rejected]")):
            if "(fetch first)" in ln:
                return "rejected (fetch first)"
            if "(non-fast-forward)" in ln:
                return "rejected (non-fast-forward)"
    return "the push was refused; the reason is on stderr"


def _git_transient(rc: int, err: str) -> bool:
    return rc in (124, NOT_STARTED) or bool(PASSING_GIT_RE.search(err))


def _kill_group(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        return


def run_cmd(
    argv: Sequence[str],
    timeout: float,
    cwd: Optional[str] = None,
    env: Optional[Dict[str, str]] = None,
) -> Tuple[int, str, str]:
    """Run ARGV in its own process group, killing the whole group on timeout; return (rc, stdout, stderr).

    124 is a timeout, NOT_STARTED a program that did not start."""
    if timeout <= 0:
        return 124, "", "timeout"
    proc = None
    done = False
    try:
        proc = subprocess.Popen(
            list(argv),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            cwd=cwd,
            env=env,
            start_new_session=True,
        )
        out_b, err_b = proc.communicate(timeout=timeout)
        done = True
        return proc.returncode, out_b.decode("utf-8", "replace"), err_b.decode("utf-8", "replace")
    except subprocess.TimeoutExpired as exc:
        out_b = exc.stdout or b""
        err_b = exc.stderr or b""
        if proc is not None:
            _kill_group(proc)
            try:
                full_o, full_e = proc.communicate(timeout=5.0)
                out_b = full_o or b""
                err_b = full_e or b""
            except (subprocess.TimeoutExpired, OSError, ValueError):
                pass
        done = True
        return 124, out_b.decode("utf-8", "replace"), err_b.decode("utf-8", "replace")
    except OSError as exc:
        return (NOT_STARTED if proc is None else 124), "", str(exc)
    finally:
        if proc is not None and not done:
            _kill_group(proc)
            try:
                proc.communicate(timeout=5.0)
            except (subprocess.TimeoutExpired, OSError, ValueError):
                pass


def run_git(
    wt: str,
    *args: str,
    timeout: float = 60.0,
    use_budget: bool = True,
    env: Optional[Dict[str, str]] = None,
) -> Tuple[int, str, str]:
    t = bound(timeout) if use_budget else timeout
    return run_cmd(["git", "-C", wt] + list(args), timeout=t, env=env)


def _git_net_env() -> Dict[str, str]:
    return dict(os.environ, GIT_TERMINAL_PROMPT="0")


def wt_holder(claude_dir: str, own_session: str = "") -> Optional[str]:
    """Return a holder label if another live session (or an unreadable lock) holds WT, else None."""
    path = os.path.join(claude_dir, OWNER_FILE)
    if not os.path.lexists(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError, RecursionError):
        return "unreadable lock"
    if not isinstance(data, dict):
        return "unreadable lock"
    if data.get("handover"):
        return None
    seen = data.get("seen")
    if isinstance(seen, bool) or not isinstance(seen, (int, float)) or not math.isfinite(float(seen)):
        return "unreadable lock"
    if time.time() - float(seen) < OWNER_TTL:
        holder = str(data.get("session") or "a session")
        if own_session and holder == own_session:
            return None
        return holder
    return None


def wt_unsettled(wt: str) -> Tuple[Optional[str], bool]:
    """Return (description, is_transient) if WT has an open git operation or unreadable index."""
    for name in UNSETTLED_REFS:
        rc, out, err = run_git(wt, "rev-parse", "--git-path", name, timeout=15.0)
        if rc != 0:
            return "git-path %s unread" % name, _git_transient(rc, err)
        p = out.strip()
        if not p:
            continue
        full = p if os.path.isabs(p) else os.path.join(wt, p)
        if os.path.exists(full):
            return name, False
    rc, out, err = run_git(wt, "ls-files", "-u", timeout=15.0)
    if rc != 0:
        return "unmerged index unread", _git_transient(rc, err)
    if out.strip():
        return "unmerged files", False
    return None, False


def check_wt_gitdir(wt: str, own_session: str) -> Tuple[Optional[int], str]:
    """Read WT's git dir and check its owner.json lock before acquiring apply.lock."""
    rc, gd_out, err = run_git(wt, "rev-parse", "--absolute-git-dir", timeout=15.0)
    gd = gd_out.strip()
    if rc != 0 or not gd:
        print("== %s git dir could not be read: nothing applied" % wt)
        return (4 if _git_transient(rc, err) else 1), ""
    claude_dir = os.path.join(gd, "claude")
    holder = wt_holder(claude_dir, own_session)
    if holder:
        print("== %s is held (%s): skipping apply" % (wt, holder))
        return 5, ""
    return None, claude_dir


def _index_locked(wt: str, use_budget: bool = True) -> Tuple[bool, Optional[int]]:
    """(locked, error_rc_or_None) for WT's index.lock (held by a slow fast-forward or another git write)."""
    rc, out, err = run_git(wt, "rev-parse", "--git-path", "index.lock", timeout=15.0, use_budget=use_budget)
    if rc != 0:
        return False, (4 if _git_transient(rc, err) else 1)
    p = out.strip()
    if not p:
        return False, None
    full = p if os.path.isabs(p) else os.path.join(wt, p)
    return os.path.lexists(full), None


def _say_locked(wt: str) -> int:
    """The exit for WT's index.lock, said: 5, git moves the tree; 1 where the lock has stood past LOCK_OLD: a killed git's,
    or a commit left open in an editor or a hook, the same at every try until a person looks, so its path is named."""
    rc, out, _ = run_git(wt, "rev-parse", "--git-path", "index.lock", timeout=15.0)
    path = os.path.join(wt, out.strip())
    try:
        old = rc == 0 and bool(out.strip()) and time.time() - os.lstat(path).st_mtime > LOCK_OLD
    except OSError:
        old = False
    if old:
        print("== an index.lock over %d min old holds the tree: end the commit left open there or, once no git runs in it, "
              "remove %s" % (LOCK_OLD // 60, path))
        return 1
    print("== %s has git moving the tree (index.lock held): skipping apply" % wt)
    return 5


def check_wt_ready(wt: str, branch: str, claude_dir: str, own_session: str) -> Tuple[Optional[int], str]:
    """Validate WT under apply.lock before touching the store. Returns (exit_code_or_None, pre_sha)."""
    holder = wt_holder(claude_dir, own_session)
    if holder:
        print("== %s is held (%s): skipping apply" % (wt, holder))
        return 5, ""
    rc, pre_out, err = run_git(wt, "rev-parse", "-q", "--verify", "HEAD", timeout=15.0)
    pre = pre_out.strip()
    if rc != 0 or not pre:
        print("== %s has no head to apply answers on: nothing applied" % wt)
        return (4 if _git_transient(rc, err) else 1), ""
    rc, cur_br, err = run_git(wt, "symbolic-ref", "-q", "--short", "HEAD", timeout=15.0)
    if rc != 0 or cur_br.strip() != branch:
        if rc != 0 and _git_transient(rc, err):
            print("== %s branch could not be read: skipping apply" % wt)
            return 4, ""
        print("== %s is not on branch %s (got %r): nothing applied" % (wt, branch, cur_br.strip()))
        return 1, ""
    locked, lrc = _index_locked(wt)
    if lrc is not None:
        print("== %s index.lock could not be checked: nothing applied" % wt)
        return lrc, ""
    if locked:
        return _say_locked(wt), ""
    rc, st_out, err = run_git(wt, "--no-optional-locks", "status", "--porcelain", timeout=30.0)
    if rc != 0:
        print("== %s status could not be read: nothing applied" % wt)
        return (4 if _git_transient(rc, err) else 1), ""
    if st_out.strip():
        locked, lrc = _index_locked(wt)
        if locked:
            return _say_locked(wt), ""
        if lrc is not None:
            print("== %s index.lock could not be checked: nothing applied" % wt)
            return lrc, ""
        print("== %s has uncommitted changes: refusing apply" % wt)
        return 1, ""
    op, transient = wt_unsettled(wt)
    if op:
        print("== %s has an open git operation (%s): refusing apply" % (wt, op))
        return (4 if transient else 1), ""
    return None, pre


def _unusable(line: str, wt_real: str) -> Optional[str]:
    """Why a pending LINE can never be applied here, or None (an answer row, or the board's feedback). Never its words."""
    try:
        row = json.loads(line)
    except (ValueError, RecursionError):
        return "a pending line does not read"
    if isinstance(row, dict) and row.get("kind") == "feedback":
        return None
    if _normalize_candidate(wt_real, line) is not None:
        return None
    item = row.get("item") if isinstance(row, dict) else None
    if isinstance(item, str) and re.fullmatch(r"D[0-9]+", item):
        return "%s names no doc of this worktree" % item
    return "a pending row names no doc, item and answer"


def set_unusable_aside(wt: str, claude_dir: str) -> None:
    """Move WT's pending lines that can never be applied to its answers-dropped.jsonl, a line each on stdout: left in the
    intake they would wait there unsaid for good. Any failure leaves them where they are."""
    wt_real = os.path.realpath(wt)
    batches, lines = _read_intake(claude_dir)
    bad = [(ln, why) for ln, why in ((ln, _unusable(ln, wt_real)) for ln in lines) if why]
    if not bad:
        return
    kept = []  # type: List[str]
    for ln, why in bad:
        try:
            kept.append(ln if isinstance(json.loads(ln), dict) else json.dumps({"unread": ln}))
        except (ValueError, RecursionError):
            kept.append(json.dumps({"unread": ln}))
    if _append_dropped(claude_dir, kept):
        gone = {ln for ln, _ in bad}
        if sync_wt_pending(claude_dir, lines, [ln for ln in lines if ln not in gone], batches, []):
            for _, why in bad:
                print("== dropped %s: its words are kept in %s" % (why, ANSWERS_DROPPED))


@contextlib.contextmanager
def intake_lock(claude_dir: str, use_budget: bool = True) -> Iterator[None]:
    """CLAUDE_DIR's intake.lock, waited for up to INTAKE_LOCK_WAIT (or the budget left). TimeoutError, an OSError, past it."""
    wait = bound(INTAKE_LOCK_WAIT) if use_budget else INTAKE_LOCK_WAIT
    end = time.monotonic() + wait
    with open(os.path.join(claude_dir, "intake.lock"), "a", encoding="utf-8") as ilock:
        while True:
            try:
                fcntl.flock(ilock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= end:
                    raise TimeoutError("intake.lock still held after %d s" % wait) from None
                time.sleep(0.05)
        yield


def list_batches(claude_dir: str) -> List[str]:
    """Rotated pending batch paths in CLAUDE_DIR, oldest first. Propagates non-ENOENT OSErrors."""
    found = []  # type: List[Tuple[Tuple[int, str], str]]
    try:
        names = os.listdir(claude_dir)
    except FileNotFoundError:
        return []
    for name in names:
        if not name.startswith(BATCH_PREFIX):
            continue
        path = os.path.join(claude_dir, name)
        try:
            st = os.stat(path)
        except FileNotFoundError:
            continue
        found.append(((st.st_mtime_ns, name), path))
    return [p for _, p in sorted(found)]


def read_lines(path: str) -> List[str]:
    """Read non-empty JSONL lines split on LF only (never U+2028/U+2029/U+0085). Propagates non-ENOENT OSErrors."""
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except FileNotFoundError:
        return []
    text = raw.decode("utf-8", "replace")
    return [ln.rstrip("\r") for ln in text.split("\n") if ln.rstrip("\r").strip()]


def _canon_rel(wt_real: str, rel: str) -> Optional[str]:
    """Canonicalize an in-tree path REL (absolute or relative) against WT_REAL, returning POSIX relative path or None."""
    try:
        base = Path(wt_real)
        target = Path(rel) if os.path.isabs(rel) else (base / rel)
        return target.resolve().relative_to(base).as_posix()
    except (OSError, ValueError, RuntimeError):
        return None


def _normalize_candidate(wt_real: str, line: str) -> Optional[Dict[str, Any]]:
    """Return candidate answer dict (preserving all fields, including `lost`) if LINE is a non-feedback answer row."""
    try:
        row = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(row, dict):
        return None
    if row.get("kind") == "feedback":
        return None
    rel = row.get("rel")
    item = row.get("item")
    ans = row.get("line")
    if not (isinstance(rel, str) and rel and isinstance(item, str) and item and isinstance(ans, str) and ans):
        return None
    out = dict(row)
    canon = _canon_rel(wt_real, rel)
    if canon is None:   # out of the worktree, however it is spelled
        return None
    out["rel"] = canon
    return out


def _read_intake(claude_dir: str) -> Tuple[List[str], List[str]]:
    """(batch paths, every pending line) of CLAUDE_DIR under intake.lock, the batches' lines first."""
    os.makedirs(claude_dir, exist_ok=True)
    with intake_lock(claude_dir):
        batches = list_batches(claude_dir)
        lines = []  # type: List[str]
        for bp in batches:
            lines.extend(read_lines(bp))
        lines.extend(read_lines(os.path.join(claude_dir, PENDING)))
    return batches, lines


def snapshot_wt_pending(
    wt: str, claude_dir: str, pre: str
) -> Tuple[List[str], List[str], List[Dict[str, Any]], List[str], bool]:
    """Under intake.lock, read WT's pending batches and file.

    Returns (snap_raw, untouched_lines, candidates, snap_batches, uncommitted). UNCOMMITTED says a row stayed in
    UNTOUCHED because its doc stands in WT but not at PRE (git ignores it): the disposable worktree would lack the doc,
    and `ask apply` there would drop the row and its words. Raises OSError if intake files cannot be read.
    """
    wt_real = os.path.realpath(wt)
    batches, snap_raw = _read_intake(claude_dir)
    untouched = []  # type: List[str]
    candidates = []  # type: List[Dict[str, Any]]
    absent = {}  # type: Dict[str, bool]
    uncommitted = False
    for ln in snap_raw:
        cand = _normalize_candidate(wt_real, ln)
        if cand is None:
            untouched.append(ln)
            continue
        rel = cand["rel"]
        if rel not in absent:
            absent[rel] = False
            if os.path.exists(os.path.join(wt_real, rel)):
                rc, _, err = run_git(wt, "cat-file", "-e", "%s:%s" % (pre, rel), timeout=15.0)
                if rc != 0 and _git_transient(rc, err):
                    raise OSError("%s at %s unread" % (rel, pre[:9]))
                absent[rel] = rc != 0
        if absent[rel] and not isinstance(cand.get("k"), str):
            print("== kept %s %s (will_recur): the doc is not committed on this branch" % (cand["item"], rel))
            untouched.append(ln)
            uncommitted = True
        else:
            candidates.append(cand)
    return snap_raw, untouched, candidates, batches, uncommitted


def write_tmp_pending(tmp_claude: str, rows: Sequence[Dict[str, Any]]) -> None:
    """Write ASCII JSONL so U+2028/U+2029/U+0085 stay escaped for ask's splitlines() reader."""
    if not rows:
        return
    os.makedirs(tmp_claude, exist_ok=True)
    path = os.path.join(tmp_claude, PENDING)
    with open(path, "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row) + "\n")


def collect_tmp_left(
    tmp_claude: str,
    applied: Sequence[Tuple[str, str]] = (),
    tmp_wt_real: str = "",
    no_store: bool = False,
) -> List[str]:
    """Unkeyed rows remaining in TMP_CLAUDE's pending file or unconsumed batches after `ask apply`, as ASCII JSONL.

    A keyed row is the store's to keep, so it is left out, unless this host has NO_STORE: WT's copy is then all it has.

    For unconsumed `pending-answers.batch-*` files left by a mid-batch cut, drops every row whose `(rel, item)` is in
    APPLIED (every sibling in that batch lost to the committed winner in `ask`'s pick loop) and retains all other
    unkeyed batch rows so unapplied items replay safely and idempotently on the next run. A file that does not read
    raises OSError: taken as empty, the rows it holds would leave WT too.
    """
    applied_items = {(rel, item) for item, rel in applied}
    left = []  # type: List[str]
    for ln in read_lines(os.path.join(tmp_claude, PENDING)):
        try:
            row = json.loads(ln)
        except (ValueError, RecursionError):
            continue
        if isinstance(row, dict) and (no_store or not isinstance(row.get("k"), str)):
            left.append(json.dumps(row))
    for bp in list_batches(tmp_claude):
        for ln in read_lines(bp):
            try:
                row = json.loads(ln)
            except (ValueError, RecursionError):
                continue
            if not isinstance(row, dict) or (isinstance(row.get("k"), str) and not no_store):
                continue
            r_rel = row.get("rel")
            if isinstance(r_rel, str) and r_rel and tmp_wt_real:
                canon = _canon_rel(tmp_wt_real, r_rel)
                if canon is not None:
                    r_rel = canon
            if (r_rel, row.get("item")) in applied_items:
                continue
            left.append(json.dumps(row))
    return left


def _dropped_dedup_key(line: str) -> Tuple[Any, ...]:
    try:
        obj = json.loads(line)
    except (ValueError, RecursionError):
        return ("raw", line)
    if isinstance(obj, dict):
        if "unread" in obj:
            return ("raw", line)
        return ("row", repr(obj.get("rel")), repr(obj.get("item")), repr(obj.get("line")))
    return ("raw", line)


def copy_answers_dropped(tmp_claude: str, wt_claude: str) -> Set[Tuple[Any, ...]]:
    """Append new entries from TMP_CLAUDE's answers-dropped.jsonl to WT_CLAUDE's, avoiding retry duplicates.

    Returns the keys of the entries WT could not take (empty when all are there): that file is the only place a refused
    row's words are kept, so its row must then stay where it waits. Raises OSError where TMP_CLAUDE's does not read.
    """
    src_lines = read_lines(os.path.join(tmp_claude, ANSWERS_DROPPED))
    if not src_lines:
        return set()
    return set() if _append_dropped(wt_claude, src_lines) else {_dropped_dedup_key(ln) for ln in src_lines}


def _append_dropped(claude_dir: str, lines: Sequence[str]) -> bool:
    """Append LINES that CLAUDE_DIR's answers-dropped.jsonl lacks. False (said) when it could not be written."""
    try:
        os.makedirs(claude_dir, exist_ok=True)
        dst = os.path.join(claude_dir, ANSWERS_DROPPED)
        with intake_lock(claude_dir):
            seen = {_dropped_dedup_key(ln) for ln in read_lines(dst)}
            new_lines = []  # type: List[str]
            for ln in lines:
                key = _dropped_dedup_key(ln)
                if key not in seen:
                    seen.add(key)
                    new_lines.append(ln)
            if new_lines:
                with open(dst, "ab", opener=lambda p, fl: os.open(p, fl, 0o600)) as fh:
                    fh.write("".join(ln + "\n" for ln in new_lines).encode("utf-8"))
    except OSError as exc:
        print("== could not keep the refused answers' words in %s (%s): their rows stay" % (claude_dir, _one_line(exc)))
        return False
    return True


def _replace_file(path: str, data: bytes) -> None:
    tmp = "%s.apply-%d.tmp" % (path, os.getpid())
    try:
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def lend_records(src_claude: str, dst_claude: str, names: Sequence[str]) -> None:
    """Copy helm's own records between the two git dirs. One that does not copy costs a repeated notice or an unmarked
    ask, never an answer, so it is said and passed over."""
    for name in names:
        try:
            with open(os.path.join(src_claude, name), "rb") as fh:
                data = fh.read()
            os.makedirs(dst_claude, exist_ok=True)
            _replace_file(os.path.join(dst_claude, name), data)
        except FileNotFoundError:
            continue
        except OSError as exc:
            print("== %s was not carried (%s)" % (name, _one_line(exc)))


def _asks_of(claude_dir: str) -> Tuple[Any, List[Dict[str, Any]]]:
    with open(os.path.join(claude_dir, ASK_FILE), encoding="utf-8") as fh:
        data = json.load(fh)
    asks = data.get("asks") if isinstance(data, dict) else None
    return data, [x for x in asks if isinstance(x, dict)] if isinstance(asks, list) else []


def mark_asks_answered(tmp_claude: str, wt_claude: str, applied: Sequence[Tuple[str, str]]) -> None:
    """Carry `answered` of each APPLIED (item, rel) from the disposable worktree's ask.json into WT's. `ask apply` judged
    it there (a no-pick leaves its item open and unmarked); unmarked here, the ask would read as waiting for good."""
    try:
        when = {(x.get("item"), x.get("rel")): x["answered"] for x in _asks_of(tmp_claude)[1] if x.get("answered")}
        data, asks = _asks_of(wt_claude)
        moved = False
        for x in asks:
            key = (x.get("item"), x.get("rel"))
            if key in applied and when.get(key) and not x.get("answered"):
                x["answered"] = when[key]
                moved = True
        if moved:
            _replace_file(os.path.join(wt_claude, ASK_FILE), json.dumps(data, indent=1, ensure_ascii=False).encode("utf-8"))
    except FileNotFoundError:
        return
    except (OSError, ValueError, RecursionError) as exc:
        print("== the applied asks were not marked answered in %s (%s)" % (wt_claude, _one_line(exc)))


def sync_wt_pending(
    wt_claude: str,
    snap_raw: Sequence[str],
    untouched: Sequence[str],
    snap_batches: Sequence[str],
    kept_unkeyed: Sequence[str],
    use_budget: bool = True,
) -> bool:
    """Update WT's pending file atomically under intake.lock, preserving untouched and concurrent rows.

    Returns True when WT's pending file and snapshotted batches were cleanly updated, False on OSError.
    """
    try:
        os.makedirs(wt_claude, exist_ok=True)
        pending_path = os.path.join(wt_claude, PENDING)
        with intake_lock(wt_claude, use_budget):
            cur_lines = []  # type: List[str]
            for bp in list_batches(wt_claude):
                cur_lines.extend(read_lines(bp))
            cur_lines.extend(read_lines(pending_path))
            snap_counts = Counter(snap_raw)
            concurrent = []  # type: List[str]
            for ln in cur_lines:
                if snap_counts.get(ln, 0) > 0:
                    snap_counts[ln] -= 1
                else:
                    concurrent.append(ln)
            final_lines = list(untouched) + list(kept_unkeyed) + concurrent
            if final_lines:
                tmp = os.path.join(wt_claude, "pending-answers.apply-%d.tmp" % os.getpid())
                try:
                    with open(tmp, "w", encoding="utf-8") as fh:
                        fh.write("".join(ln + "\n" for ln in final_lines))
                    os.replace(tmp, pending_path)
                except OSError:
                    if os.path.lexists(tmp):
                        try:
                            os.unlink(tmp)
                        except OSError as rm_exc:
                            if rm_exc.errno != errno.ENOENT:
                                print("== could not remove temp pending file %s (%s)" % (tmp, rm_exc))
                    raise
            else:
                try:
                    os.unlink(pending_path)
                except OSError as rm_exc:
                    if rm_exc.errno != errno.ENOENT:
                        raise
            for bp in snap_batches:
                try:
                    os.unlink(bp)
                except OSError as rm_exc:
                    if rm_exc.errno != errno.ENOENT:
                        raise
    except OSError as exc:
        print("== could not sync pending answers in %s (%s): leaving intake untouched" % (wt_claude, exc))
        return False
    return True


def missing_unkeyed(tmp_claude: str, candidates: Sequence[Dict[str, Any]], no_store: bool = False) -> int:
    """How many unkeyed CANDIDATES (keyed ones too, with NO_STORE) no longer stand in TMP_CLAUDE's intake. `ask stored`
    drops none on purpose, so one that is gone was lost to a fault, and WT's copy is then the last."""
    stand = Counter()  # type: Counter
    for path in list_batches(tmp_claude) + [os.path.join(tmp_claude, PENDING)]:
        for ln in read_lines(path):
            try:
                stand[json.dumps(json.loads(ln), sort_keys=True)] += 1
            except (ValueError, RecursionError):
                continue
    want = Counter(json.dumps(row, sort_keys=True) for row in candidates
                   if no_store or not isinstance(row.get("k"), str))
    return sum((want - stand).values())


def sync_from_tmp(
    tmp_claude: str,
    wt_claude: str,
    tmp_wt_real: str,
    applied: Sequence[Tuple[str, str]],
    snap_raw: Sequence[str],
    untouched: Sequence[str],
    snap_batches: Sequence[str],
    candidates: Sequence[Dict[str, Any]],
    unsaved: Set[Tuple[Any, ...]],
    use_budget: bool = True,
    keep_items: Optional[Set[Tuple[str, str]]] = None,
    no_store: bool = False,
    rows: Sequence[Dict[str, Any]] = (),
) -> bool:
    """Bring WT's pending file in step with what `ask apply` left in TMP_CLAUDE. False leaves it as it was.

    An unkeyed row whose words WT's answers-dropped.jsonl did not take (UNSAVED), or whose item is in KEEP_ITEMS
    (e.g. a NotTaken winner whose superseded store row failed to drop), stays pending. With NO_STORE so does a keyed row
    ROWS says is kept: `ask apply` leaves one whose doc is not here yet to the store, and there is none."""
    try:
        left = collect_tmp_left(tmp_claude, applied, tmp_wt_real, no_store)
    except OSError as exc:
        print("== the disposable worktree's pending answers did not read (%s): %s's stay as they were" % (
            _one_line(exc), wt_claude))
        return False
    keep_set = keep_items or set()
    have = set(left)
    waits = set()  # type: Set[Any]
    if no_store:
        waits = {row.get("k") for row in rows if row.get("status") in ("may_pass_next_time", "will_recur")}
        waits -= {json.loads(ln).get("k") for ln in left} | {None}
    for row in candidates:
        line = json.dumps(row)
        if (isinstance(row.get("k"), str) and not no_store) or line in have:
            continue
        if (_dropped_dedup_key(line) in unsaved or (row.get("item"), row.get("rel")) in keep_set
                or row.get("k") in waits):
            left.append(line)
            have.add(line)
    return sync_wt_pending(wt_claude, snap_raw, untouched, snap_batches, left, use_budget)


def call_stored(
    ask_bin: str, repo: str, branch: str, tmp_wt: str, entry: str
) -> Tuple[int, int, List[Tuple[str, str]], bool, bool]:
    """Run `ask stored --write --outranked` on TMP_WT. Returns (rc, count, [(item, rel)], has_unread_history, no_store).

    A host with no queue home, or a branch that is no claude/* one, has no store: rc 0, and WT's own rows are all there is to judge."""
    argv = [ask_bin, "stored", "--repo", repo, "--branch", branch, "--worktree", tmp_wt, "--write", "--outranked"]
    if entry:
        argv += ["--entry", entry]
    rc, out, err = run_cmd(argv, timeout=bound(STORED_TIMEOUT))
    if err.strip():
        sys.stderr.write(err)
        if not err.endswith("\n"):
            sys.stderr.write("\n")
    has_unread = bool(STORED_UNREAD_RE.search(err))
    if has_unread:
        print("== the answer store kept a row whose doc history does not read")
    if rc == NOT_STARTED:
        print("== could not start %s (%s)" % (ask_bin, _one_line(err)))
        return rc, 0, [], has_unread, False
    if rc == 124:
        print("== the answer store did not answer (timeout)")
        return 124, 0, [], has_unread, False
    lines = out.splitlines()
    first = lines[0].strip() if lines else ""
    no_store = rc == 4 and bool(NO_STORE_RE.search(err))
    if no_store:
        print("== no answer store on this host takes this branch: this worktree's own answers alone are judged")
        rc = 0
    elif rc == 0 and STORED_DROP_FAIL_RE.search(err):
        print("== the answer store kept a row origin's branch answers (store drop pending)")
        rc = 4
    if not first.isdigit():
        return (rc or 4), 0, [], has_unread, no_store
    waits = []  # type: List[Tuple[str, str]]
    for ln in lines[1:]:
        m = re.match(r"^wait (D[0-9]+) (.+)$", ln)
        if m:
            waits.append((m.group(1), m.group(2)))
        elif ln.startswith("wrote "):
            print("== the answer store: " + ln)
    return rc, int(first), waits, has_unread, no_store


def call_apply_json(
    ask_bin: str, repo: str, branch: str, tmp_wt: str
) -> Tuple[int, List[Dict[str, Any]], str]:
    """Run `ask apply --json --repo R --branch B --defer-store-drop` in TMP_WT with ASK_NO_ADOPT=1."""
    argv = [ask_bin, "apply", "--json", "--repo", repo, "--branch", branch, "--defer-store-drop"]
    env = dict(os.environ, CLAUDE_UNATTENDED="1", ASK_NO_ADOPT="1")
    rc, out, err = run_cmd(argv, timeout=bound(APPLY_TIMEOUT), cwd=tmp_wt, env=env)
    rows = []  # type: List[Dict[str, Any]]
    for ln in out.split("\n"):
        s = ln.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
        except (ValueError, RecursionError):
            continue
        if isinstance(obj, dict):
            rows.append(obj)
    return rc, rows, err


def _drop_word(row: Dict[str, Any]) -> str:
    """ROW's store key as a drop names it, `K@T`: a key is a hash of the answer's words, so the same words given again
    later stand under it too, and only a row no newer than T, the one judged here, may go."""
    t = row.get("t")
    timed = isinstance(t, (int, float)) and not isinstance(t, bool) and math.isfinite(t) and t > 0
    return "%s@%d" % (row["k"], t) if timed else row["k"]


def _other_refused_drop_keys(rows: Sequence[Dict[str, Any]]) -> List[str]:
    """Non-superseded refused store keys (`Reversible: no`, no-pick hold, keyed NotTaken winner): drop after WT sync."""
    return list(dict.fromkeys(
        _drop_word(row) for row in rows
        if row.get("status") == "dropped" and row.get("store") == "deferred"
        and isinstance(row.get("k"), str) and row["k"]
        and not str(row.get("why") or "").startswith("superseded by ")
    ))


def _nottaken_superseded(
    rows: Sequence[Dict[str, Any]], applied: Sequence[Tuple[str, str]], arc: int
) -> Tuple[List[str], Set[Tuple[str, str]]]:
    """(keys, {(item, rel)}) of store rows superseded by a NotTaken winner (only when `ask apply` finished, arc == 0)."""
    if arc != 0:
        return [], set()
    done = {(item, rel) for item, rel in applied}
    nottaken = {
        (row.get("item"), row.get("rel")) for row in rows
        if row.get("status") == "dropped"
        and str(row.get("why") or "").startswith("the doc does not take the answer")
    }
    keys = []  # type: List[str]
    items = set()  # type: Set[Tuple[str, str]]
    for row in rows:
        pair = (row.get("item"), row.get("rel"))
        if (row.get("status") == "dropped" and row.get("store") == "deferred"
                and isinstance(row.get("k"), str) and row["k"]
                and pair not in done and pair in nottaken
                and str(row.get("why") or "").startswith("superseded by ")):
            if _drop_word(row) not in keys:
                keys.append(_drop_word(row))
            items.add(pair)
    return keys, items


def _superseded_drop_keys(rows: Sequence[Dict[str, Any]], applied: Sequence[Tuple[str, str]]) -> List[str]:
    """Store keys that lost to an answer committed in this run: owed once that commit lands on the branch."""
    done = {(item, rel) for item, rel in applied}
    return list(dict.fromkeys(
        _drop_word(row) for row in rows
        if row.get("status") == "dropped" and row.get("store") == "deferred"
        and isinstance(row.get("k"), str) and row["k"]
        and (row.get("item"), row.get("rel")) in done
        and str(row.get("why") or "").startswith("superseded by ")
    ))


def _applied_drop_keys(rows: Sequence[Dict[str, Any]], applied: Sequence[Tuple[str, str]]) -> List[str]:
    """Store keys of verified applied rows: owed on forge=none once WT holds their commit (no origin to prune them)."""
    done = {(item, rel) for item, rel in applied}
    return list(dict.fromkeys(
        _drop_word(row) for row in rows
        if row.get("status") == "applied"
        and isinstance(row.get("k"), str) and row["k"]
        and (row.get("item"), row.get("rel")) in done
    ))


def _read_owed_drops(wt_claude: str) -> Tuple[Optional[List[Dict[str, Any]]], str, int]:
    """The owed entries, or (None, why, exit code): 4 where the file could not be read now, 1 where its text is damaged,
    which no retry mends. Never set aside: the keys it names would be forgotten, and an older answer could go in."""
    path = os.path.join(wt_claude, STORE_DROPS)
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return [], "", 0
    except OSError as exc:
        return None, _one_line(exc), 4
    except (ValueError, RecursionError) as exc:
        return None, _one_line(exc), 1
    if not isinstance(data, list):
        return None, "unreadable format", 1
    out = []  # type: List[Dict[str, Any]]
    for entry in data:
        if not isinstance(entry, dict):
            return None, "unreadable format", 1
        commit = entry.get("commit")
        keys = entry.get("keys")
        if not (isinstance(commit, str) and re.fullmatch(r"[0-9a-f]{40,64}", commit)
                and isinstance(keys, list) and all(isinstance(k, str) and k for k in keys)):
            return None, "unreadable format", 1
        if keys:
            got = {"commit": commit, "keys": list(dict.fromkeys(keys))}  # type: Dict[str, Any]
            if entry.get("landed") is True:
                got["landed"] = True
            if isinstance(entry.get("branch"), str):
                got["branch"] = entry["branch"]
            out.append(got)
    return out, "", 0


def _write_owed_drops(wt_claude: str, entries: Sequence[Dict[str, Any]]) -> None:
    path = os.path.join(wt_claude, STORE_DROPS)
    if not entries:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path)
        return
    os.makedirs(wt_claude, exist_ok=True)
    _replace_file(path, (json.dumps(list(entries)) + "\n").encode("utf-8"))


def _record_owed_drops(wt_claude: str, branch: str, commit: str, keys: Sequence[str]) -> bool:
    """Persist superseded store KEYS bound to BRANCH's COMMIT before pushing/fast-forwarding, so a lost drop retries next run."""
    if not keys:
        return True
    entries, err, _ = _read_owed_drops(wt_claude)
    if entries is None:
        print("== could not read %s (%s): worktree untouched" % (STORE_DROPS, err))
        return False
    merged = False
    for entry in entries:
        if entry["commit"] == commit:
            entry["keys"] = list(dict.fromkeys(list(entry["keys"]) + list(keys)))
            merged = True
            break
    if not merged:
        entries.append({"branch": branch, "commit": commit, "keys": list(dict.fromkeys(keys))})
    try:
        _write_owed_drops(wt_claude, entries)
    except OSError as exc:
        print("== could not record pending store drops (%s): worktree untouched" % _one_line(exc))
        return False
    return True


def _mark_owed_landed(wt_claude: str, commit: str) -> None:
    """COMMIT is on the branch: its keys are owed from here whatever sha a later rebase or curation gives the answer."""
    entries, _, _ = _read_owed_drops(wt_claude)
    mine = [entry for entry in entries or [] if entry["commit"] == commit]
    if not mine:
        return
    for entry in mine:
        entry["landed"] = True
    try:
        _write_owed_drops(wt_claude, entries or [])
    except OSError as exc:
        print("== could not update %s (%s)" % (STORE_DROPS, _one_line(exc)))


def _clear_owed_drops(wt_claude: str, commit: str) -> None:
    entries, _, _ = _read_owed_drops(wt_claude)
    if entries is None:
        return
    kept = [entry for entry in entries if entry["commit"] != commit]
    if len(kept) != len(entries):
        try:
            _write_owed_drops(wt_claude, kept)
        except OSError as exc:
            print("== could not clear %s (%s)" % (STORE_DROPS, _one_line(exc)))


def _branch_holds(wt: str, branch: str, pre: str, sha: str) -> Tuple[Optional[bool], int, str]:
    """Whether BRANCH (local PRE or origin's tip) holds SHA. (None, rc, why) when origin could not be checked."""
    rc, _, err = run_git(wt, "merge-base", "--is-ancestor", sha, pre, timeout=15.0)
    if rc == 0:
        return True, 0, ""
    if _git_transient(rc, err):
        return None, 4, _one_line(err, 160)
    has_origin, err_rc, err_msg = _has_origin(wt)
    if has_origin is None:
        return None, err_rc, err_msg
    if not has_origin:
        return False, 0, ""
    left = budget_left()
    if left is not None and left <= 0:
        return None, 4, "out of budget"
    ref = "refs/heads/" + branch
    rc, out, err = run_git(wt, "ls-remote", "origin", ref, timeout=30.0, env=_git_net_env())
    if rc != 0:
        return None, 4, _one_line(err, 160) or "ls-remote exit %d" % rc
    tip = next((p[0] for p in (ln.split() for ln in out.splitlines()) if len(p) > 1 and p[1] == ref), "")
    if not tip:
        return False, 0, ""
    if tip == sha:
        return True, 0, ""
    left = budget_left()
    if left is not None and left <= 0:
        return None, 4, "out of budget"
    frc, _, ferr = run_git(wt, "fetch", "-q", "--no-tags", "--refmap=", "origin", ref, timeout=30.0, env=_git_net_env())
    if frc != 0:
        return None, 4, _one_line(ferr, 160) or "fetch exit %d" % frc
    arc, _, aerr = run_git(wt, "merge-base", "--is-ancestor", sha, "FETCH_HEAD", timeout=15.0)
    if arc == 0:
        return True, 0, ""
    if _git_transient(arc, aerr):
        return None, 4, _one_line(aerr, 160)
    return False, 0, ""


def _drain_owed_drops(args: argparse.Namespace, pre: str, wt_claude: str) -> Optional[int]:
    """Drop superseded store keys owed from an earlier landed push before `ask stored` runs. Returns exit code or None.

    Another branch's entries stay as they are, for a run on it: its store is not this one, though the keys may be the same.
    With no store on this host the entries stay, for the day its queue home is back, and the run goes on."""
    entries, err, unread_rc = _read_owed_drops(wt_claude)
    if entries is None:
        print("== could not read pending store drops (%s): skipping%s" % (
            err, "" if unread_rc == 4 else ", and no retry mends %s" % os.path.join(wt_claude, STORE_DROPS)))
        return unread_rc
    others = [entry for entry in entries if entry.get("branch", args.branch) != args.branch]
    entries = [entry for entry in entries if entry.get("branch", args.branch) == args.branch]
    if not entries:
        return None
    held = []  # type: List[Dict[str, Any]]
    unknown = []  # type: List[Dict[str, Any]]
    changed = False
    fail_rc = 4
    for entry in entries:
        is_held, hrc, hwhy = (True, 0, "") if entry.get("landed") else _branch_holds(
            args.worktree, args.branch, pre, entry["commit"])
        if is_held is True:
            held.append(entry)
        elif is_held is None:
            print("== could not confirm pending store drop for %s (%s): skipping" % (entry["commit"][:9], hwhy))
            unknown.append(entry)
            if hrc == 1:
                fail_rc = 1
        else:
            changed = True
    no_store = False
    if held:
        keys = list(dict.fromkeys(k for entry in held for k in entry["keys"]))
        dropped = call_drop_keys(args.ask, args.repo, args.branch, keys, use_budget=True)
        no_store = dropped is None
        if dropped:
            print("== the store holds none of %d older answer(s) any more, owed since a newer one landed" % len(keys))
            changed = True
            held = []
        elif not no_store:
            print("== the answer store kept a refused row (store drop pending)")
    keep = others + held + unknown
    if changed:
        try:
            _write_owed_drops(wt_claude, keep)
        except OSError as exc:
            print("== could not update %s (%s): skipping" % (STORE_DROPS, _one_line(exc)))
            return 4
    if held and not no_store:
        return 4
    if unknown:
        return fail_rc
    return None


def call_drop_keys(
    ask_bin: str, repo: str, branch: str, keys: Sequence[str], use_budget: bool = True
) -> Optional[bool]:
    """Drop deferred refused store KEYS (`_drop_word`'s) after WT's pending intake has been synced. True once they are dropped, None where
    this host has no store to drop them from, False when the drop did not land."""
    if not keys:
        return True
    if use_budget:
        left = budget_left()
        if left is not None and left <= 0:
            print("== out of budget before dropping refused store rows")
            return False
    argv = [ask_bin, "apply", "--repo", repo, "--branch", branch] + ["--drop-key=" + k for k in keys]
    env = dict(os.environ, CLAUDE_UNATTENDED="1", ASK_NO_ADOPT="1")
    rc, _, err = run_cmd(argv, timeout=(bound(STORED_TIMEOUT) if use_budget else STORED_TIMEOUT), env=env)
    if err.strip():
        sys.stderr.write(err)
        if not err.endswith("\n"):
            sys.stderr.write("\n")
    if rc != 0 and NO_STORE_RE.search(err):
        return None
    return rc == 0


def _origin_probe(wt: str, branch: str, head: str) -> Tuple[str, bool]:
    """(tip_holding_head_or_empty, confirmed_absent) within ORIGIN_HOLDS_TIMEOUT outside --budget."""
    end = time.monotonic() + ORIGIN_HOLDS_TIMEOUT
    ref = "refs/heads/" + branch

    def ask(*args: str) -> Tuple[int, str]:
        rc, out, _ = run_git(wt, *args, timeout=end - time.monotonic(), use_budget=False, env=_git_net_env())
        return rc, out
    rc, out = ask("ls-remote", "origin", ref)
    if rc != 0:
        return "", False
    tip = next((p[0] for p in (ln.split() for ln in out.splitlines()) if len(p) > 1 and p[1] == ref), "")
    if not tip:
        return "", True
    if tip == head:
        return tip, False
    if ask("fetch", "-q", "--no-tags", "--refmap=", "origin", ref)[0] != 0:
        return "", False
    arc, _ = ask("merge-base", "--is-ancestor", head, "FETCH_HEAD")
    if arc == 0:
        return tip, False
    return "", arc == 1


def origin_holds(wt: str, branch: str, head: str) -> str:
    """Origin's tip of BRANCH where it is HEAD or holds it (another host may push on top at once), else "". One fixed 3 s
    outside --budget for the whole question."""
    return _origin_probe(wt, branch, head)[0]


def _load_common() -> Any:
    """Return the regatta core's `common` module if discoverable, else None."""
    lib = str(Path(__file__).resolve().parent.parent / "lib")
    if lib not in sys.path:
        sys.path.insert(0, lib)  # cq: path-load standalone tool resolves its module core
    try:
        import core_path
        if not core_path.add():
            return None
        import common
        return common
    except (ImportError, OSError, RuntimeError, ValueError):
        return None


def _repo_main(wt: str) -> str:
    """The repo's main branch from its primary checkout's `.claude/workflow.json` (never WT), else `main`."""
    rc, top, _ = run_git(wt, "rev-parse", "--path-format=absolute", "--git-common-dir", timeout=15.0, use_budget=False)
    common_dir = top.rstrip("\r\n")
    if rc != 0 or not common_dir.endswith("/.git"):
        return "main"
    try:
        data = json.loads((Path(common_dir).parent / ".claude" / "workflow.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RuntimeError):
        return "main"
    v = data.get("main") if isinstance(data, dict) else None
    if isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9._/-]+", v):
        return v
    return "main"


def _has_origin(wt: str) -> Tuple[Optional[bool], int, str]:
    """Judge whether WT pushes to origin or uses `forge=none`, aligned with dispatch/dispatch-queue/autofinish.

    Returns (True, 0, "") when origin push is required, (False, 0, reason) for `forge=none`, or (None, 4|1, err) on
    git timeout/config error.
    """
    rc, rem_out, err = run_git(wt, "remote", timeout=15.0, use_budget=False)
    if rc != 0:
        return None, (4 if _git_transient(rc, err) else 1), (err.strip()[:160] or "exit %d" % rc)
    remotes = rem_out.split()
    if remotes and "origin" not in remotes:
        return True, 0, ""
    url = ""
    if "origin" in remotes:
        rc_u, url_out, err_u = run_git(wt, "config", "--get", "remote.origin.url", timeout=15.0, use_budget=False)
        if rc_u not in (0, 1):
            return None, (4 if _git_transient(rc_u, err_u) else 1), (err_u.strip()[:160] or "exit %d" % rc_u)
        url = url_out.strip()
    if os.environ.get("AUTOFINISH_GITHUB"):
        return True, 0, ""
    common = _load_common()
    forge_fn = getattr(common, "forge", None) if common is not None else None
    if callable(forge_fn):
        try:
            fg = forge_fn(wt, _repo_main(wt))
        except (OSError, RuntimeError, ValueError):
            fg = "github"
        slug_fn = getattr(common, "repo_slug", None)
        if fg != "github" and url and callable(slug_fn) and slug_fn(url):
            fg = "github"
        if fg == "none":
            return False, 0, ("no origin remote" if not remotes else "forge=none")
        return True, 0, ""
    if not remotes:
        return False, 0, "no origin remote"
    return True, 0, ""


def _log_row_outcomes(rows: Sequence[Dict[str, Any]], store_drop_failed: bool = False) -> Tuple[bool, bool]:
    """Print `== ` summaries for dropped and kept rows (never answer text). Returns (has_recur, has_retry)."""
    has_recur = False
    has_retry = store_drop_failed
    for row in rows:
        st = row.get("status")
        item = row.get("item") or "?"
        rel = row.get("rel") or "?"
        why = _one_line(row.get("why"))
        if why.startswith("not applied ("):   # git's or a hook's own output, which may echo the answer
            why = "the write or its commit failed; the reason is on stderr"
        for head in ("the doc does not take the answer", "the doc does not read"):   # keel's words quote the doc's lines
            if why.startswith(head + " ("):
                why = head + "; the reason is on stderr"
        if st == "applied":
            continue
        if st == "will_recur":
            has_recur = True
            print("== kept %s %s (will_recur): %s" % (item, rel, why))
        elif st == "may_pass_next_time":
            has_retry = True
            print("== kept %s %s (may_pass_next_time): %s" % (item, rel, why))
        elif st == "dropped":
            print("== dropped %s %s: %s" % (item, rel, why))
    if store_drop_failed:
        print("== the answer store kept a refused row (store drop pending)")
    return has_recur, has_retry


def _words(pairs: Sequence[Tuple[str, str]]) -> str:
    return "; ".join("%s %s" % (rel, item) for item, rel in pairs)


def _ff_wt(wt: str, branch: str, pre: str, push_sha: str, wt_claude: str, own_session: str) -> Tuple[bool, str, int, str]:
    """Fast-forward WT to PUSH_SHA only when still unlocked, clean, on BRANCH, and at PRE.

    Returns (ok, reason, fail_rc, state). STATE is "absent" only when PUSH_SHA is affirmatively known not to be on WT's
    HEAD (pre-move refusal or proved non-ancestor), "moved" when git moved or is still moving WT to PUSH_SHA, and
    "unknown" when merge --ff-only exited non-zero and ancestry could not be checked.
    """
    holder = wt_holder(wt_claude, own_session)
    if holder:
        return False, "held by %s" % holder, 5, "absent"
    rc, cur, err = run_git(wt, "rev-parse", "-q", "--verify", "HEAD", timeout=15.0, use_budget=False)
    if rc != 0:
        return False, "HEAD unread", (4 if _git_transient(rc, err) else 1), "absent"
    if cur.strip() != pre:
        return False, "HEAD moved from %s" % pre[:9], 1, "absent"
    rc, cur_br, err = run_git(wt, "symbolic-ref", "-q", "--short", "HEAD", timeout=15.0, use_budget=False)
    if rc != 0:
        return False, "branch unread", (4 if _git_transient(rc, err) else 1), "absent"
    if cur_br.strip() != branch:
        return False, "branch changed from %s" % branch, 1, "absent"
    locked, lrc = _index_locked(wt, use_budget=False)
    if lrc is not None:
        return False, "index.lock unread", lrc, "absent"
    if locked:
        return False, "index.lock held", 5, "absent"
    rc, st_out, err = run_git(wt, "--no-optional-locks", "status", "--porcelain", timeout=15.0, use_budget=False)
    if rc != 0:
        return False, "status unread", (4 if _git_transient(rc, err) else 1), "absent"
    if st_out.strip():
        locked, lrc = _index_locked(wt, use_budget=False)
        if locked:
            return False, "index.lock held", 5, "absent"
        if lrc is not None:
            return False, "index.lock unread", lrc, "absent"
        return False, "worktree is dirty", 1, "absent"
    # never through run_git, which kills on its timeout: a killed checkout leaves index.lock and half a tree
    rc, _, err = stalecopy.tree_move(wt, "merge", "-q", "--ff-only", push_sha, wait=TREE_MOVE_WAIT)
    if rc == 124:
        return False, _one_line(err, 160), 5, "moved"
    if rc != 0:
        arc, _, _ = run_git(wt, "merge-base", "--is-ancestor", push_sha, "HEAD", timeout=15.0, use_budget=False)
        state = "moved" if arc == 0 else ("absent" if arc == 1 else "unknown")
        return False, "merge --ff-only: %s" % (_one_line(err, 160) or "exit %d" % rc), 4, state
    rc, after, _ = run_git(wt, "rev-parse", "-q", "--verify", "HEAD", timeout=15.0, use_budget=False)
    if rc == 0 and after.strip() == push_sha:
        return True, "", 0, "moved"
    if rc == 0 and after.strip():
        arc, _, _ = run_git(wt, "merge-base", "--is-ancestor", push_sha, after.strip(), timeout=15.0, use_budget=False)
        if arc == 0:
            return True, "", 0, "moved"
        return False, "HEAD did not reach %s" % push_sha[:9], 4, ("absent" if arc == 1 else "moved")
    return False, "HEAD did not reach %s" % push_sha[:9], 4, "moved"


def _create_tmp_worktree(wt: str, pre: str) -> Tuple[int, str, str, str]:
    """Create a disposable detached worktree at PRE. Returns (rc, tmp_root, tmp_wt, tmp_claude)."""
    tmp_root = ""
    tmp_wt = ""
    keep = False
    try:
        tmp_root = tempfile.mkdtemp(prefix="answerapply.")
        tmp_root = os.path.realpath(tmp_root)
        tmp_wt = os.path.join(tmp_root, "wt")
        rc, _, err = run_git(wt, "worktree", "add", "-q", "--detach", tmp_wt, pre, timeout=60.0)
        if rc != 0:
            print("== could not create disposable worktree at %s (%s)" % (
                pre[:9], _one_line(err, 160) or "exit %d" % rc))
            return (4 if _git_transient(rc, err) else 1), "", "", ""
        rc, gd_out, err = run_git(tmp_wt, "rev-parse", "--absolute-git-dir", timeout=15.0)
        gd = gd_out.strip()
        if rc != 0 or not gd:
            print("== disposable worktree git dir could not be read")
            return (4 if _git_transient(rc, err) else 1), "", "", ""
        keep = True
        return 0, tmp_root, tmp_wt, os.path.join(gd, "claude")
    finally:
        if not keep and tmp_root:
            _remove_tmp_worktree(wt, tmp_root, tmp_wt)


def _remove_tmp_worktree(wt: str, tmp_root: str, tmp_wt: str) -> None:
    """Remove the disposable worktree, SIGTERM and SIGHUP ignored meanwhile: cut here it would leave the checkout behind
    and turn an exit already decided into 143. Every call in it is bounded."""
    was = [(sig, signal.signal(sig, signal.SIG_IGN)) for sig in (signal.SIGTERM, signal.SIGHUP)]
    try:
        if tmp_wt:
            rc, _, _ = run_git(wt, "worktree", "remove", "--force", tmp_wt, timeout=CLEANUP_TIMEOUT, use_budget=False)
            if rc != 0:
                run_git(wt, "worktree", "unlock", tmp_wt, timeout=CLEANUP_TIMEOUT, use_budget=False)
                shutil.rmtree(tmp_root, ignore_errors=True)
                # its own record alone: a `prune` would take every worktree's whose folder is not reachable just now
                run_git(wt, "worktree", "remove", "--force", tmp_wt, timeout=CLEANUP_TIMEOUT, use_budget=False)
        if tmp_root and os.path.exists(tmp_root):
            shutil.rmtree(tmp_root, ignore_errors=True)
    finally:
        for sig, handler in was:
            signal.signal(sig, handler)


def _applied_pairs(
    tmp_wt: str, pre: str, new_head: str, rows: Sequence[Dict[str, Any]]
) -> Tuple[List[Tuple[str, str]], str]:
    """Return (confirmed [(item, rel)], push_sha) for emitted `applied` rows whose doc changed between PRE and PUSH_SHA.

    PUSH_SHA is the last emitted `applied` row's commit SHA (verified as descendant of PRE and ancestor of NEW_HEAD),
    so an unemitted trailing commit made before a timeout/crash is never pushed silently. Fails closed (returns ([], ""))
    if ANY emitted `applied` row lacks a valid commit SHA, fails ancestry verification, or is absent from
    `diff pre..push_sha`.
    """
    if not new_head or new_head == pre:
        return [], ""
    applied_rows = [row for row in rows if row.get("status") == "applied"]
    if not applied_rows:
        return [], ""
    candidates = []  # type: List[Tuple[str, str, str]]
    for row in applied_rows:
        item, rel, commit = row.get("item"), row.get("rel"), row.get("commit")
        if not (isinstance(item, str) and item and isinstance(rel, str) and rel
                and isinstance(commit, str) and commit.strip()):
            return [], ""
        candidates.append((item, rel, commit.strip()))
    push_sha = candidates[-1][2]
    for _, _, commit in candidates:
        if (commit == pre
                or run_git(tmp_wt, "merge-base", "--is-ancestor", pre, commit, timeout=15.0, use_budget=False)[0] != 0
                or run_git(tmp_wt, "merge-base", "--is-ancestor", commit, new_head, timeout=15.0, use_budget=False)[0] != 0
                or (commit != push_sha
                    and run_git(tmp_wt, "merge-base", "--is-ancestor", commit, push_sha,
                                timeout=15.0, use_budget=False)[0] != 0)):
            return [], ""
    rc, diff_out, _ = run_git(
        tmp_wt, "diff", "--name-only", "-z", "--ignore-submodules=none", pre, push_sha,
        timeout=30.0, use_budget=False,
    )
    if rc != 0:
        return [], ""
    touched = {p for p in diff_out.split("\0") if p}
    seen = set()
    out = []  # type: List[Tuple[str, str]]
    for item, rel, _ in candidates:
        if rel not in touched:
            return [], ""
        if (item, rel) not in seen:
            seen.add((item, rel))
            out.append((item, rel))
    return out, push_sha


def _settle_applied(
    args: argparse.Namespace,
    arc: int,
    push_sha: str,
    tmp_wt: str,
    tmp_claude: str,
    wt_claude: str,
    rows: Sequence[Dict[str, Any]],
    applied: Sequence[Tuple[str, str]],
    owed_keys: Sequence[str],
    snap_raw: Sequence[str],
    untouched: Sequence[str],
    snap_batches: Sequence[str],
    candidates: Sequence[Dict[str, Any]],
    unsaved: Set[Tuple[Any, ...]],
) -> bool:
    """The commit is kept (on origin, or here for forge=none): WT's records follow it. Whether the store may too."""
    owed = list(owed_keys)
    nottaken_keys, nottaken_items = _nottaken_superseded(rows, applied, arc)
    other_keys = _other_refused_drop_keys(rows)
    keep_items = set()  # type: Set[Tuple[str, str]]
    nottaken_failed = False
    if nottaken_keys and call_drop_keys(args.ask, args.repo, args.branch, nottaken_keys, use_budget=False) is False:
        nottaken_failed = True
        keep_items = nottaken_items
    mark_asks_answered(tmp_claude, wt_claude, applied)
    synced = sync_from_tmp(
        tmp_claude, wt_claude, os.path.realpath(tmp_wt), applied, snap_raw, untouched, snap_batches,
        candidates, unsaved, use_budget=False, keep_items=keep_items, no_store=args.no_store, rows=rows,
    )
    if not synced:
        print("== pending answers not cleared: %s still holds rows the branch has" % wt_claude)
    if synced and not unsaved and not nottaken_failed:
        post_keys = list(dict.fromkeys(owed + other_keys))
        if not post_keys:
            return True
        dropped = call_drop_keys(args.ask, args.repo, args.branch, post_keys, use_budget=False)
        if dropped and owed:
            _clear_owed_drops(wt_claude, push_sha)
        return dropped is not False
    dropped_owed = True  # type: Optional[bool]
    if owed:
        dropped_owed = call_drop_keys(args.ask, args.repo, args.branch, owed, use_budget=False)
        if dropped_owed:
            _clear_owed_drops(wt_claude, push_sha)
    return dropped_owed is not False and not nottaken_failed and not other_keys


def _finish_applied(
    args: argparse.Namespace,
    arc: int,
    pre: str,
    push_sha: str,
    tmp_wt: str,
    tmp_claude: str,
    wt_claude: str,
    rows: Sequence[Dict[str, Any]],
    applied: Sequence[Tuple[str, str]],
    store_drop_failed: bool,
    snap_raw: Sequence[str],
    untouched: Sequence[str],
    snap_batches: Sequence[str],
    candidates: Sequence[Dict[str, Any]],
    unsaved: Set[Tuple[Any, ...]],
) -> int:
    print("tip " + push_sha)   # whatever comes of the push: a caller tells these commits from anyone else's by it
    for item, rel in applied:   # and by these what it holds, where an exit 4 landed after all
        print("holds %s %s" % (item, rel))
    has_origin, err_rc, err_msg = _has_origin(args.worktree)
    if has_origin is None:
        print("== could not read remote.origin.url (%s): worktree untouched" % err_msg)
        return err_rc
    owed_keys = _superseded_drop_keys(rows, applied)
    if not has_origin:
        owed_keys = list(dict.fromkeys(owed_keys + _applied_drop_keys(rows, applied)))
    moving = False
    if has_origin:
        left = budget_left()
        if left is not None and left < PUSH_MIN:
            print("== the applied answers (%s) were not pushed: under %d s of the budget left" % (
                _words(applied), int(PUSH_MIN)))
            return 4
        if not _record_owed_drops(wt_claude, args.branch, push_sha, owed_keys):
            return 4
        prc, _, perr = run_git(
            tmp_wt, "push", "-q", "origin", push_sha + ":refs/heads/" + args.branch,
            timeout=PUSH_TIMEOUT, use_budget=True, env=_git_net_env(),
        )
        if prc != 0:
            if perr.strip():
                sys.stderr.write(perr)
                if not perr.endswith("\n"):
                    sys.stderr.write("\n")
            held_tip, absent = _origin_probe(tmp_wt, args.branch, push_sha)
            if not held_tip:
                if absent and prc != 124:   # one cut by its timeout may still land: the next run's drain judges it
                    _clear_owed_drops(wt_claude, push_sha)
                print("== the applied answers (%s) did not push (%s): worktree untouched" % (
                    _words(applied), _push_why(perr, prc)))
                return 4
            print("== push exited %d, but origin holds %s: confirmed" % (prc, push_sha[:9]))
            run_git(args.worktree, "update-ref", "refs/remotes/origin/" + args.branch, held_tip,
                    timeout=15.0, use_budget=False)
        _mark_owed_landed(wt_claude, push_sha)
        ok, why, _, _ = _ff_wt(args.worktree, args.branch, pre, push_sha, wt_claude, args.session)
        if not ok:
            print("== answers pushed to origin (%s), but %s was not fast-forwarded (%s)" % (
                push_sha[:9], args.worktree, why))
            moving = why.startswith("git is still moving")
        # whoever holds WT now: origin has the answers, and a row left pending here would be committed a second time by
        # the holder's own `ask apply`. The intake has its own lock, and apply.lock is still this run's
        settled = _settle_applied(
            args, arc, push_sha, tmp_wt, tmp_claude, wt_claude, rows, applied, owed_keys,
            snap_raw, untouched, snap_batches, candidates, unsaved,
        )
        store_drop_failed = not settled or store_drop_failed
        _log_row_outcomes(rows, store_drop_failed=store_drop_failed)
        print("== answers applied for this branch (%s) by the launcher's ask apply, committed and pushed" % _words(applied))
    else:
        if not _record_owed_drops(wt_claude, args.branch, push_sha, owed_keys):
            return 4
        ok, why, fail_rc, state = _ff_wt(args.worktree, args.branch, pre, push_sha, wt_claude, args.session)
        if not ok:
            if state == "absent":
                _clear_owed_drops(wt_claude, push_sha)
            elif state == "moved":
                mark_asks_answered(tmp_claude, wt_claude, applied)
            print("== answers for %s were not applied locally (%s)%s" % (
                _words(applied), why, ": worktree untouched" if (state == "absent" and fail_rc != 5) else ""))
            return fail_rc
        _mark_owed_landed(wt_claude, push_sha)
        settled = _settle_applied(
            args, arc, push_sha, tmp_wt, tmp_claude, wt_claude, rows, applied, owed_keys,
            snap_raw, untouched, snap_batches, candidates, unsaved,
        )
        store_drop_failed = not settled or store_drop_failed
        _log_row_outcomes(rows, store_drop_failed=store_drop_failed)
        print("== answers applied for this branch (%s) by the launcher's ask apply, committed (%s: kept here)"
              % (_words(applied), err_msg or "forge=none"))
    if arc != 0:
        print("== ask apply did not finish cleanly (exit %d): other answers may still wait" % arc)
    for item, rel in applied:
        print("applied %s %s" % (item, rel))
    # the answers are in, but git still writes WT's tree: no caller may start in it yet
    return 5 if moving else 0


def _settle_unapplied(
    args: argparse.Namespace,
    tmp_wt: str,
    tmp_claude: str,
    wt_claude: str,
    rows: Sequence[Dict[str, Any]],
    snap_raw: Sequence[str],
    untouched: Sequence[str],
    snap_batches: Sequence[str],
    candidates: Sequence[Dict[str, Any]],
    unsaved: Set[Tuple[Any, ...]],
) -> Tuple[bool, bool]:
    """Sync WT and drop deferred store rows when `ask apply` finished cleanly (arc == 0) with 0 applied.

    Returns (sync_failed, store_drop_failed). Drops NotTaken-superseded store keys before syncing WT so a failed
    drop or exhausted budget leaves WT's newer NotTaken winner pending instead of exposing the older store row."""
    nottaken_keys, nottaken_items = _nottaken_superseded(rows, (), 0)
    other_keys = _other_refused_drop_keys(rows)
    holder = wt_holder(wt_claude, args.session)
    if holder:
        if candidates:
            print("== %s became held (%s) before syncing pending answers" % (args.worktree, holder))
        return bool(candidates), bool(nottaken_keys or other_keys)
    keep_items = set()  # type: Set[Tuple[str, str]]
    store_drop_failed = False
    if nottaken_keys and call_drop_keys(args.ask, args.repo, args.branch, nottaken_keys) is False:
        store_drop_failed = True
        keep_items = nottaken_items
    synced = True
    if candidates:
        synced = sync_from_tmp(
            tmp_claude, wt_claude, os.path.realpath(tmp_wt), (), snap_raw, untouched, snap_batches,
            candidates, unsaved, keep_items=keep_items, no_store=args.no_store, rows=rows,
        )
    if other_keys and (not synced or unsaved or store_drop_failed
                       or call_drop_keys(args.ask, args.repo, args.branch, other_keys) is False):
        store_drop_failed = True
    return not synced, store_drop_failed


def _apply_rows(args: argparse.Namespace, tmp_wt: str) -> Tuple[int, List[Dict[str, Any]], str]:
    """`ask apply` in TMP_WT, asked again while a sibling's adopt pass holds that worktree's lock; its stderr passed on."""
    lock_end = time.monotonic() + APPLY_LOCK_WAIT
    while True:
        arc, rows, aerr = call_apply_json(args.ask, args.repo, args.branch, tmp_wt)
        if arc != 5 or time.monotonic() >= lock_end:
            break
        time.sleep(0.2)
    if aerr.strip():
        sys.stderr.write(aerr)
        if not aerr.endswith("\n"):
            sys.stderr.write("\n")
    return arc, rows, aerr


def _run_in_tmp(
    args: argparse.Namespace,
    pre: str,
    wt_claude: str,
    snap_raw: Sequence[str],
    untouched: Sequence[str],
    candidates: Sequence[Dict[str, Any]],
    snap_batches: Sequence[str],
) -> int:
    crc, tmp_root, tmp_wt, tmp_claude = _create_tmp_worktree(args.worktree, pre)
    if crc != 0:
        return crc
    try:
        write_tmp_pending(tmp_claude, candidates)
        lend_records(wt_claude, tmp_claude, (ASK_FILE, ANSWERS_TOLD))
        src, sn, _, stored_unread, args.no_store = call_stored(args.ask, args.repo, args.branch, tmp_wt, args.entry)
        if src != 0:
            # WT's own rows wait too: applied alone, an older one would answer the item, and the store's newer answer
            # would then be dropped as answered
            print("== the answer store did not read (exit %d): nothing applied" % src)
            return 4
        lost = missing_unkeyed(tmp_claude, candidates, args.no_store)
        if lost:
            print("== the disposable worktree lost %d pending answer(s) (its disk?): nothing applied" % lost)
            return 4
        tmp_has_rows = bool(read_lines(os.path.join(tmp_claude, PENDING))) or bool(list_batches(tmp_claude))
        if sn == 0 and not tmp_has_rows:
            if stored_unread:
                return 4
            if candidates:
                holder = wt_holder(wt_claude, args.session)
                if holder:
                    print("== %s became held (%s) before syncing pruned pending answers" % (args.worktree, holder))
                    return 4
                # Store pruned dead keyed copies that came from WT; remove them from WT too.
                if not sync_wt_pending(wt_claude, snap_raw, untouched, snap_batches, []):
                    return 4
            return 3
        left = budget_left()
        if left is not None and left <= 0:
            print("== out of budget before ask apply")
            return 4
        arc, rows, aerr = _apply_rows(args, tmp_wt)
        lend_records(tmp_claude, wt_claude, (ANSWERS_TOLD,))
        unsaved = copy_answers_dropped(tmp_claude, wt_claude)
        if arc == 5:
            # the disposable worktree's lock: WT's own is this run's, so nobody holds WT
            print("== ask apply reported the disposable worktree's apply.lock busy")
            return 4
        store_drop_failed = bool(STORE_DROP_FAIL_RE.search(aerr))
        rc_h, head_out, err_h = run_git(tmp_wt, "rev-parse", "-q", "--verify", "HEAD", timeout=15.0, use_budget=False)
        new_head = head_out.strip()
        if rc_h != 0 or not new_head:
            print("== disposable worktree HEAD could not be read after ask apply (%s): worktree untouched" % (
                _one_line(err_h, 160) or "exit %d" % rc_h))
            return 4 if _git_transient(rc_h, err_h) else 1
        applied, push_sha = _applied_pairs(tmp_wt, pre, new_head, rows)
        if applied:
            return _finish_applied(
                args, arc, pre, push_sha, tmp_wt, tmp_claude, wt_claude, rows, applied,
                store_drop_failed, snap_raw, untouched, snap_batches, candidates, unsaved,
            )
        any_applied_row = any(r.get("status") == "applied" for r in rows)
        sync_failed = bool(unsaved)
        if arc == 0 and new_head == pre and not any_applied_row:
            sf, df = _settle_unapplied(
                args, tmp_wt, tmp_claude, wt_claude, rows, snap_raw, untouched, snap_batches, candidates, unsaved,
            )
            sync_failed = sync_failed or sf
            store_drop_failed = store_drop_failed or df
        has_recur, has_retry = _log_row_outcomes(rows, store_drop_failed=store_drop_failed)
        if has_retry or sync_failed or stored_unread or arc != 0 or new_head != pre or any_applied_row:
            if arc != 0:
                print("== ask apply did not finish cleanly (exit %d)" % arc)
            elif any_applied_row:
                print("== ask apply reported applied row(s) that could not be verified: worktree untouched")
            return 4
        if has_recur:
            return 1
        return 3
    finally:
        _remove_tmp_worktree(args.worktree, tmp_root, tmp_wt)


def _main_body(args: argparse.Namespace) -> int:
    left = budget_left()
    if left is not None and left <= 0:
        print("== out of budget before checking worktree")
        return 4
    fail_rc, wt_claude = check_wt_gitdir(args.worktree, args.session)
    if fail_rc is not None:
        return fail_rc
    os.makedirs(wt_claude, exist_ok=True)
    with open(os.path.join(wt_claude, "apply.lock"), "a", encoding="utf-8") as alock:
        try:
            fcntl.flock(alock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("== %s has an apply in progress (apply.lock held): skipping" % args.worktree)
            return 5
        fail_rc, pre = check_wt_ready(args.worktree, args.branch, wt_claude, args.session)
        if fail_rc is not None:
            return fail_rc
        left = budget_left()
        if left is not None and left <= 0:
            print("== out of budget before reading the answer store")
            return 4
        owed_rc = _drain_owed_drops(args, pre, wt_claude)
        if owed_rc is not None:
            return owed_rc
        try:
            set_unusable_aside(args.worktree, wt_claude)
            snap_raw, untouched, candidates, snap_batches, uncommitted = snapshot_wt_pending(
                args.worktree, wt_claude, pre)
        except OSError as exc:
            print("== could not read pending answers in %s (%s): skipping" % (wt_claude, exc))
            return 4
        rc = _run_in_tmp(args, pre, wt_claude, snap_raw, untouched, candidates, snap_batches)
        return 1 if rc == 3 and uncommitted else rc


class _Stream:
    """Stdout or stderr that never fails the run. Each whole line goes straight to the descriptor in one write, so python's
    flush at exit (120 on a gone reader) finds nothing and a signal loses no line. A full non-blocking pipe is waited on,
    up to STREAM_WAIT seconds in all, a blocking one as long as it takes; a reader that is gone, a full disk or a stream
    closed at the start takes no more."""

    def __init__(self, stream: Any) -> None:
        self._stream = stream
        self._left = STREAM_WAIT
        self._held = ""
        self._fd = None  # type: Optional[int]
        self._plain = False
        try:
            stream.flush()
            self._fd = stream.fileno()
        except (AttributeError, OSError, ValueError):   # None, one already lost, or one with no descriptor (a StringIO)
            self._plain = isinstance(stream, io.StringIO)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._stream, name)

    def isatty(self) -> bool:
        return False

    def write(self, text: str) -> int:
        lines, end, rest = (self._held + text).rpartition("\n")
        self._held = rest
        self._send(lines + end)
        return len(text)

    def flush(self) -> None:
        rest, self._held = self._held, ""
        self._send(rest)

    def _send(self, text: str) -> None:
        if self._plain:
            self._stream.write(text)
        data = text.encode("utf-8", "backslashreplace")   # a name no encoding takes never ends a run that has pushed
        while data and self._fd is not None:
            try:
                data = data[os.write(self._fd, data):]
            except BlockingIOError:
                start = time.monotonic()
                ready = select.select([], [self._fd], [], max(0.0, self._left))[1]
                self._left -= time.monotonic() - start
                if not ready:
                    self._fd = None
            except OSError:
                self._fd = None


def main(argv: Optional[Sequence[str]] = None) -> int:
    out, err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = _Stream(out), _Stream(err)   # type: ignore[assignment]
    try:
        return _run(argv)
    except _Terminated as exc:   # a signal as `_run` puts its caller's handlers back
        return 128 + exc.sig
    finally:
        sys.stdout.flush()
        sys.stderr.flush()
        sys.stdout, sys.stderr = out, err


def _run(argv: Optional[Sequence[str]]) -> int:
    words = list(sys.argv[1:] if argv is None else argv)
    if len(words) == 2 and words[0] == "tail":
        return tail(words[1])
    ap = argparse.ArgumentParser(prog="answerapply.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--ask", required=True, help="helm's ask executable")
    ap.add_argument("--repo", required=True, help="the store's repo path")
    ap.add_argument("--branch", required=True, help="branch name")
    ap.add_argument("--worktree", required=True, help="branch worktree path")
    ap.add_argument("--entry", default="", help="claimed queue entry id for `ask stored --write --entry`")
    ap.add_argument("--budget", type=float, default=None, help="seconds until the push has ended; confirming it, moving the "
                    "worktree (up to 60 s, never killed), the store drops (two calls of up to 120 s) and the cleanup have fixed "
                    "bounds of their own after it; a full non-blocking stdout or stderr is waited on up to 10 s each")
    ap.add_argument("--session", default="", help="this caller's own session id (not treated as another wt_holder)")
    ap.set_defaults(no_store=False)   # what `ask stored` finds: this host has no answer store
    args = ap.parse_args(argv)
    args.repo = os.path.abspath(args.repo)
    args.worktree = os.path.abspath(args.worktree)
    if os.sep in args.ask or (os.altsep and os.altsep in args.ask):
        args.ask = os.path.abspath(args.ask)
    DEADLINE[0] = (time.time() + args.budget) if args.budget is not None else None
    prev_term = signal.getsignal(signal.SIGTERM)
    prev_hup = signal.getsignal(signal.SIGHUP)

    def _on_signal(signum: int, _frame: Any) -> None:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        raise _Terminated(signum)

    signal.signal(signal.SIGTERM, _on_signal)
    if prev_hup != signal.SIG_IGN:   # nohup's: a caller that had it ignored outlives its terminal
        signal.signal(signal.SIGHUP, _on_signal)
    try:
        return _main_body(args)
    except _Terminated as exc:
        return 128 + exc.sig
    except Exception as exc:  # noqa: BLE001  # cq: broad-except python's own exit is 1, which reads as will_recur
        # only an OSError's text is said: another's may quote an answer
        print("== apply stopped on this host (%s%s)" % (
            type(exc).__name__, ": " + _one_line(exc) if isinstance(exc, OSError) else ""))
        return 4
    finally:
        signal.signal(signal.SIGTERM, prev_term)
        signal.signal(signal.SIGHUP, prev_hup)


if __name__ == "__main__":
    sys.exit(main())
