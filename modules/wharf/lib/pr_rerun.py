"""pr_rerun — once-per-run Actions and CircleCI reruns with shared atomic claim.

Implements `pr rerun <N> [--dry-run]` and the shared claim protocol used by `pr restack`
and `pr rerun-red`. Exit codes for `pr rerun`:
  0  rerun started, all required checks passing, or eligible dry-run
  2  usage error, missing token, non-GitHub forge, pending checks, mid-run PR change,
     git stall, or any failed API read / pre-marker write (HTTP 0/401/403/404/429/5xx)
  3  standing refusal (RERUN_REFUSED_RC): non-open/fork/draft PR, second rerun (marker
     or run_attempt > 1), cancelled or unrerunnable check, run older than origin/<base>,
     competing-claim loss, or provider refusal after winning the claim marker
  1  uncaught error only (retryable)
"""
from __future__ import annotations

import dataclasses
import datetime
import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable

import common

RERUN_WAIT_RC = 2
RERUN_REFUSED_RC = 3
RESTACK_RERUN = "<!-- pr-restack rerun=%s -->"
RED_CONCLUSIONS = ("failure", "timed_out", "startup_failure")
PENDING_STATES = ("in_progress", "queued", "pending", "waiting", "requested", "expected")
LINUX_CONTEXT = "ci/circleci: check-linux"
TRIGGER_WAIT_S = 60 * 60
API_PAGES = 20
POST_CLAIM_RETRY_S = float(os.environ.get("PR_RERUN_POST_CLAIM_RETRY", "1"))
CCI_TIMEOUT_S = 180  # ci-circleci rerun's whole bound (its listing wait included)
RUN_ID_RE = re.compile(r"/actions/runs/(\d+)")
CIRCLECI_SLUG_RE = re.compile(r"^(?:circleci|gh)/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
CIRCLECI_APP_PIPE_RE = re.compile(
    r"^https?://app\.circleci\.com/pipelines/"
    r"(circleci/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+)"
    r"/\d+/workflows/[^/?#]+/jobs/(\d+)/?(?:[?#]|$)"
)
CIRCLECI_APP_JOB_RE = re.compile(
    r"^https?://app\.circleci\.com/jobs/"
    r"(circleci/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+)"
    r"/(\d+)/?(?:[?#]|$)"
)
CIRCLECI_GH_PIPE_RE = re.compile(
    r"^https?://(?:app\.)?circleci\.com/pipelines/(?:gh|github)/"
    r"([A-Za-z0-9._-]+/[A-Za-z0-9._-]+)/\d+/workflows/[^/?#]+/jobs/(\d+)/?(?:[?#]|$)"
)
CIRCLECI_GH_JOB_RE = re.compile(
    r"^https?://(?:app\.)?circleci\.com/(?:jobs/(?:gh|github)|gh)/"
    r"([A-Za-z0-9._-]+/[A-Za-z0-9._-]+)/(\d+)/?(?:[?#]|$)"
)
LOCAL_PATH_RE = re.compile(r"(?:/(?:Users|home|private|var|tmp|Volumes)/[^\s:;,)\"']+)")
CI_CIRCLECI = Path(__file__).resolve().parent.parent / "bin" / "ci-circleci"


class GitStall(Exception):
    """A bounded git subprocess failed or timed out."""


class ApiWait(Exception):
    """A pre-marker API read/write failed or returned an unreadable payload."""


@dataclasses.dataclass
class RerunTarget:
    kind: str  # "actions" | "circleci"
    key: str
    contexts: list[str]
    run_id: str = ""
    job: str = ""
    cci_slug: str = ""
    made: float | None = None
    run_attempt: int = 1
    first_attempt: int = 1
    head_tested: bool = False


def iso_epoch(text: object) -> float | None:
    """Parse an ISO-8601 timestamp into POSIX seconds, or None."""
    if not text:
        return None
    try:
        return datetime.datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None


def git_run(cwd: str, *args: str, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    """Run git with a hard timeout and closed stdin; raise GitStall on timeout/OS failure."""
    try:
        return subprocess.run(
            ["git", "-C", cwd, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
        )
    except (subprocess.TimeoutExpired, OSError) as e:
        raise GitStall(f"git {' '.join(args[:3])} stalled: {type(e).__name__}: {e}") from e


def _git_run_bytes(cwd: str, *args: str, timeout: int = 30) -> subprocess.CompletedProcess[bytes]:
    """Run git returning raw bytes (never raises UnicodeDecodeError on binary blobs)."""
    try:
        return subprocess.run(
            ["git", "--literal-pathspecs", "-C", cwd, *args],
            capture_output=True,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
        )
    except (subprocess.TimeoutExpired, OSError) as e:
        raise GitStall(f"git {' '.join(args[:3])} stalled: {type(e).__name__}: {e}") from e


def primary_checkout(cwd: str = ".") -> str:
    """Resolve the primary checkout root from any worktree, bounded."""
    r = git_run(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir", timeout=30)
    out = r.stdout.strip()
    if r.returncode != 0 or not out:
        raise GitStall(f"cannot resolve git common dir: {(r.stderr or r.stdout).strip()[:200]}")
    return str(Path(out).parent)


def _fetch_base(primary: str, base: str) -> None:
    """Fetch origin/<base> cleanly with --no-tags --refmap= so unrelated refs never move."""
    f = git_run(
        primary,
        "fetch",
        "-q",
        "--no-tags",
        "--refmap=",
        "origin",
        f"+refs/heads/{base}:refs/remotes/origin/{base}",
        timeout=180,
    )
    if f.returncode != 0:
        raise GitStall(f"fetch origin/{base} failed: {(f.stderr or f.stdout).strip()[:200]}")


def _read_base_blob(primary: str, base: str, rel: str) -> tuple[bool, bytes | None]:
    """Read a regular file from refs/remotes/origin/<base>, rejecting symlinks and non-tree ancestors.
    Returns (False, None) only when the path is genuinely absent; raises GitStall/ApiWait otherwise."""
    ref = f"refs/remotes/origin/{base}"
    chk = _git_run_bytes(primary, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", timeout=30)
    if chk.returncode != 0:
        raise GitStall(f"origin/{base} ref is missing or unreadable")
    parts = [p for p in rel.split("/") if p]
    for i in range(len(parts)):
        prefix = "/".join(parts[: i + 1])
        is_leaf = i == len(parts) - 1
        ls = _git_run_bytes(primary, "ls-tree", "-z", ref, "--", prefix, timeout=30)
        if ls.returncode != 0:
            raise GitStall(f"ls-tree origin/{base}:{prefix} failed")
        entries = [e for e in ls.stdout.split(b"\x00") if e]
        if not entries:
            return False, None
        meta = entries[0].split(b"\t", 1)[0].decode("ascii", errors="replace").split()
        if len(meta) != 3:
            raise ApiWait(f"unreadable git tree entry for origin/{base}:{prefix}")
        mode, obj_type, oid = meta
        if mode == "120000":
            raise ApiWait(f"origin/{base}:{prefix} is a symlink (mode 120000)")
        if not is_leaf:
            if obj_type != "tree":
                raise ApiWait(f"origin/{base}:{prefix} is {obj_type}, not a directory")
            continue
        if obj_type != "blob":
            raise ApiWait(f"origin/{base}:{prefix} is {obj_type}, not a regular file")
        blob = _git_run_bytes(primary, "cat-file", "blob", oid, timeout=30)
        if blob.returncode != 0:
            raise GitStall(f"cannot read blob origin/{base}:{rel}")
        return True, blob.stdout
    return False, None


def parse_circleci_url(url: str) -> tuple[str | None, str | None, str | None]:
    """Return (job_number, explicit_circleci_slug, url_gh_slug) parsed from an anchored CircleCI job URL."""
    for pat in (CIRCLECI_APP_PIPE_RE, CIRCLECI_APP_JOB_RE):
        m = pat.match(url)
        if m:
            return m.group(2), m.group(1), None
    for pat in (CIRCLECI_GH_PIPE_RE, CIRCLECI_GH_JOB_RE):
        m = pat.match(url)
        if m:
            return m.group(2), None, f"gh/{m.group(1)}"
    return None, None, None


def _valid_slug(text: str) -> str | None:
    s = text.strip()
    return s if CIRCLECI_SLUG_RE.fullmatch(s) else None


def _read_project_slug_file(primary: str, base: str) -> str | None:
    """Read `.circleci/project-slug` strictly from origin/<base> (no working-tree fallback)."""
    exists, raw = _read_base_blob(primary, base, ".circleci/project-slug")
    if not exists or raw is None:
        return None
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        raise ApiWait(f"origin/{base}:.circleci/project-slug is not valid UTF-8") from e
    for line in text.splitlines():
        s = line.strip()
        if s and not s.startswith("#"):
            return _valid_slug(s)
    return None


def _has_circleci_token(primary: str) -> bool:
    """Match ci-circleci's token lookup: $CIRCLECI_TOKEN or <primary>/.env."""
    if os.environ.get("CIRCLECI_TOKEN"):
        return True
    env_path = Path(primary) / ".env"
    try:
        raw = env_path.read_bytes()
        lines = raw.decode("utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return False
    for line in lines:
        m = re.match(r"^\s*(?:export\s+)?CIRCLECI_TOKEN\s*=\s*(.*)$", line)
        if m:
            v = m.group(1).strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                v = v[1:-1]
            else:
                v = re.sub(r"\s+#.*$", "", v)
            if v:
                return True
    return False


def _sanitize_error(text: str, primary: str) -> str:
    """Redact local checkout and filesystem paths before posting provider errors to a PR comment."""
    out = text
    for root in (os.path.realpath(primary), primary):
        if root:
            out = out.replace(root, "<repo>")
    out = LOCAL_PATH_RE.sub("<path>", out)
    return " ".join(out.split())[:200]


def resolve_circleci_slug(
    slug: str,
    tok: str,
    primary: str,
    base: str,
    explicit_slug: str | None,
    url_gh_slug: str | None,
) -> str | None:
    """Resolve the CircleCI project slug: the project the status URL names (an explicit circleci/
    slug, or its gh/<org>/<repo>: job numbers are per project), else CI_LINUX_TARGET, else
    .circleci/project-slug."""
    if explicit_slug:
        return _valid_slug(explicit_slug)
    if url_gh_slug:
        return _valid_slug(url_gh_slug)
    st, body = common.api("GET", f"/repos/{slug}/actions/variables/CI_LINUX_TARGET", tok=tok)
    if st == 200 and isinstance(body, dict):
        val = _valid_slug(str(body.get("value") or ""))
        if val:
            return val
    elif st != 404:
        raise ApiWait(f"CI_LINUX_TARGET could not be read (HTTP {st})")
    return _read_project_slug_file(primary, base)


def _api_list(
    slug: str,
    path: str,
    tok: str,
    field: str | None = None,
    max_pages: int = API_PAGES,
    enough: Callable[[list[dict[str, Any]]], bool] | None = None,
) -> list[dict[str, Any]]:
    """Read a GitHub REST list endpoint to its end, or through the first page ENOUGH accepts; raise ApiWait on
    any failure."""
    out: list[dict[str, Any]] = []
    sep = "&" if "?" in path else "?"
    for page in range(1, max_pages + 1):
        st, body = common.api("GET", f"/repos/{slug}/{path}{sep}per_page=100&page={page}", tok=tok)
        rows = body.get(field) if field and isinstance(body, dict) else (body if not field else None)
        if st != 200 or not isinstance(rows, list) or any(not isinstance(x, dict) for x in rows):
            raise ApiWait(f"{path} could not be read (HTTP {st})")
        out.extend(rows)
        if len(rows) < 100 or (enough and enough(rows)):
            return out
    raise ApiWait(f"{path} was truncated past {max_pages} pages")


def _read_comments(slug: str, n: int, tok: str) -> list[dict[str, Any]]:
    return _api_list(slug, f"issues/{n}/comments", tok)


def fetch_main_runs(slug: str, base: str, tok: str) -> list[dict[str, Any]]:
    """Check.yml judgements on base, including scheduled runs, and any judged run now running again; never PR
    runs or first runs still going. GitHub lists newest first, so each listing is read only through the first
    page holding a completed judgement, not main's whole history."""
    def kept(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if any(not isinstance(r.get(k), str) or not r[k] for r in rows
               for k in ("head_branch", "event", "status")):
            raise ApiWait("a main run's branch, event or status does not read")
        return [r for r in rows if r["head_branch"] == base and r["event"] != "pull_request"
                # Only a proved first attempt is ignored: a later one, or an unread one, may hide a judgement.
                and (r.get("run_attempt") != 1 or (r["status"] == "completed"
                                                   and r.get("conclusion") not in ("skipped", "neutral")))]

    def judged(rows: list[dict[str, Any]]) -> bool:
        return any(r["status"] == "completed" for r in kept(rows))

    path = "actions/workflows/check.yml/runs?"
    rows: list[dict[str, Any]] = []
    for query in ("branch=" + urllib.parse.quote(base, safe=""), "event=schedule"):
        rows += kept(_api_list(slug, path + query, tok, "workflow_runs", enough=judged))
    return rows


def main_tip(slug: str, base: str, tok: str) -> str:
    """GitHub's current base tip, independent of a stale local tracking ref."""
    st, body = common.api("GET", f"/repos/{slug}/branches/{urllib.parse.quote(base, safe='')}", tok=tok)
    commit = body.get("commit") if isinstance(body, dict) else None
    sha = commit.get("sha") if isinstance(commit, dict) else None
    if st != 200 or not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{40,64}", sha):
        raise ApiWait(f"{base}'s tip could not be read (HTTP {st})")
    return sha


def tip_landed_by_pr(slug: str, base: str, tip: str, tok: str) -> bool:
    """A merged PR into this repository's base landed exactly TIP, not merely a related commit."""
    for p in _api_list(slug, f"commits/{tip}/pulls", tok):
        target = p.get("base") or {}
        if (p.get("state") == "closed" and iso_epoch(p.get("merged_at")) is not None
                and p.get("merge_commit_sha") == tip and isinstance(target, dict)
                and target.get("ref") == base and isinstance(target.get("repo"), dict)
                and target["repo"].get("full_name") == slug):
            return True
    return False


def is_main_red(slug: str, base: str, tok: str) -> bool | None:
    """Newest judged main run: red, verified green, or unknown. Failed reads never grant green."""
    try:
        runs = fetch_main_runs(slug, base, tok)
        if not runs:
            return None
        for r in runs:
            if (iso_epoch(r.get("created_at")) is None or type(r.get("id")) is not int
                    or r["id"] <= 0):
                raise ApiWait("a main run's order does not read")
        latest = max(runs, key=lambda r: (iso_epoch(r["created_at"]), r["id"]))
        if latest["status"] != "completed":
            return None  # a judged run is running again: its old verdict is not overturned yet
        if latest.get("event") not in ("push", "schedule", "workflow_dispatch"):
            return None
        if latest.get("conclusion") in RED_CONCLUSIONS:
            return True
        if latest.get("conclusion") != "success":
            return None
        tested = latest.get("head_sha")
        if not isinstance(tested, str) or not re.fullmatch(r"[0-9a-f]{40,64}", tested):
            return None
        tip = main_tip(slug, base, tok)
        if tested == tip or tip_landed_by_pr(slug, base, tip, tok):
            return False
    except (ApiWait, OSError):
        pass
    return None


def _read_pull(slug: str, n: int, tok: str) -> dict[str, Any]:
    st, body = common.api("GET", f"/repos/{slug}/pulls/{n}", tok=tok)
    if st != 200 or not isinstance(body, dict):
        raise ApiWait(f"PR #{n} could not be read (HTTP {st})")
    return body


def _read_run(slug: str, run_id: str, tok: str) -> dict[str, Any]:
    st, body = common.api("GET", f"/repos/{slug}/actions/runs/{run_id}", tok=tok)
    if st != 200 or not isinstance(body, dict):
        raise ApiWait(f"Actions run {run_id} could not be read (HTTP {st})")
    return body


def _extract_contexts(prot: dict[str, Any], where: str = "required status checks") -> list[str]:
    """The required names from a required_status_checks object; ApiWait on any shape but GitHub's.

    `contexts` must be a list of non-empty strings and `checks` a list of objects each with a
    non-empty string `context` (either may be absent or null). Anything else fails closed: a
    string would split into characters, and a dropped entry could read a red required check as
    not required.
    """
    names: list[str] = []
    contexts = prot.get("contexts")
    checks = prot.get("checks")
    if contexts is not None and not isinstance(contexts, list):
        raise ApiWait(f"{where}: contexts is not a list")
    if checks is not None and not isinstance(checks, list):
        raise ApiWait(f"{where}: checks is not a list")
    for c in contexts or []:
        if not isinstance(c, str) or not c:
            raise ApiWait(f"{where}: a context is not a non-empty string")
        if c not in names:
            names.append(c)
    for item in checks or []:
        ctx = item.get("context") if isinstance(item, dict) else None
        if not isinstance(ctx, str) or not ctx:
            raise ApiWait(f"{where}: a check has no context name")
        if ctx not in names:
            names.append(ctx)
    return names


def _read_protection_file(primary: str, base: str) -> list[str]:
    """Read `.github/main-protection.json` strictly from origin/<base>; fail closed on corrupt files."""
    exists, raw = _read_base_blob(primary, base, ".github/main-protection.json")
    if not exists or raw is None:
        return []
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError) as e:
        raise ApiWait(f"origin/{base}:.github/main-protection.json is unreadable ({type(e).__name__})") from e
    if not isinstance(data, dict):
        raise ApiWait(f"origin/{base}:.github/main-protection.json must be a JSON object")
    rsc = data.get("required_status_checks")
    if rsc is None:
        return []
    if not isinstance(rsc, dict):
        raise ApiWait(f"origin/{base}:.github/main-protection.json has invalid required_status_checks")
    return _extract_contexts(rsc, f"origin/{base}:.github/main-protection.json")


def _required_contexts(slug: str, base: str, primary: str, tok: str) -> list[str]:
    """Read required status check contexts: branch protection API, branch API,
    origin/<base>:.github/main-protection.json, else ['check']."""
    qbase = urllib.parse.quote(base, safe="")
    st, body = common.api("GET", f"/repos/{slug}/branches/{qbase}/protection/required_status_checks", tok=tok)
    if st == 200 and isinstance(body, dict):
        got = _extract_contexts(body)
        if got:
            return got
    elif st not in (403, 404):
        raise ApiWait(f"required status checks could not be read (HTTP {st})")
    st, body = common.api("GET", f"/repos/{slug}/branches/{qbase}", tok=tok)
    if st == 200 and isinstance(body, dict):
        protection = body.get("protection")
        prot = protection.get("required_status_checks") if isinstance(protection, dict) else None
        if isinstance(prot, dict):
            got = _extract_contexts(prot)
            if got:
                return got
    elif st != 404:
        raise ApiWait(f"branch {base} protection could not be read (HTTP {st})")
    got = _read_protection_file(primary, base)
    return got or ["check"]


def _latest_check_run(runs: list[dict[str, Any]], name: str) -> dict[str, Any] | None:
    """Newest non-skipped check run for NAME, pending first (a queued rerun beats an older red)."""
    best: dict[str, Any] | None = None
    best_key: tuple[bool, float, int] = (False, -1.0, -1)
    for r in runs:
        if r.get("name") != name or str(r.get("conclusion") or "").lower() == "skipped":
            continue
        pending = str(r.get("status") or "").lower() in PENDING_STATES
        ts = iso_epoch(r.get("started_at") or r.get("completed_at") or r.get("created_at")) or 0.0
        rid = r.get("id")
        key = (pending, ts, rid if isinstance(rid, int) else 0)
        if best is None or key > best_key:
            best, best_key = r, key
    return best


def _latest_status(statuses: list[dict[str, Any]], ctx: str) -> dict[str, Any] | None:
    """Newest commit status for CTX (keeping the first on an exact tie)."""
    best: dict[str, Any] | None = None
    best_key: tuple[float, int] = (-1.0, -1)
    for s in statuses:
        if s.get("context") != ctx:
            continue
        ts = iso_epoch(s.get("updated_at") or s.get("created_at")) or 0.0
        sid = s.get("id")
        key = (ts, sid if isinstance(sid, int) else 0)
        if best is None or key > best_key:
            best, best_key = s, key
    return best


def _first_check_attempt(slug: str, run_id: str, tok: str, contexts: list[str], att: int) -> int:
    """First run_attempt whose job was `check` (not `check (round)`): a landing check started by
    ghpoll.start_whole is attempt 2+, so flake reruns count from that attempt, not attempt 1."""
    if att <= 1 or "check" not in contexts:
        return 1
    jobs = _api_list(slug, f"actions/runs/{run_id}/jobs?filter=all", tok, field="jobs")
    attempts = [j.get("run_attempt") for j in jobs if j.get("name") == "check"]
    if not attempts or any(not isinstance(a, int) or isinstance(a, bool) or a < 1 for a in attempts):
        return 1
    return min(attempts)


def _actions_target(
    slug: str, tok: str, ctx: str, run_id: str, head_tested: bool
) -> tuple[str, RerunTarget | str]:
    run = _read_run(slug, run_id, tok)
    status = str(run.get("status") or "").lower()
    concl = str(run.get("conclusion") or "").lower()
    if status != "completed":
        return "pending", ctx
    if concl == "cancelled":
        return "cancelled", f"{ctx} (run {run_id} was cancelled)"
    if concl not in RED_CONCLUSIONS:
        return "unrerunnable", f"{ctx} (run {run_id} ended {concl or 'unknown'})"
    att = run.get("run_attempt")
    if not isinstance(att, int) or isinstance(att, bool) or att < 1:
        raise ApiWait(f"Actions run {run_id} has unreadable run_attempt")
    made = iso_epoch(run.get("created_at"))
    if not head_tested and made is None:
        raise ApiWait(f"Actions run {run_id} has unreadable created_at")
    first = _first_check_attempt(slug, run_id, tok, [ctx], att)
    return "target", RerunTarget(
        kind="actions",
        key=run_id,
        contexts=[ctx],
        run_id=run_id,
        made=made,
        run_attempt=att,
        first_attempt=first,
        head_tested=head_tested,
    )


def _classify_trigger(
    slug: str,
    tok: str,
    ctx: str,
    runs: list[dict[str, Any]],
    now: float,
) -> tuple[str, RerunTarget | str]:
    tr = _latest_check_run(runs, "trigger")
    if tr is None:
        return "pending", ctx
    status = str(tr.get("status") or "").lower()
    concl = str(tr.get("conclusion") or "").lower()
    if status != "completed":
        return "pending", ctx
    if concl == "success":
        end = iso_epoch(tr.get("completed_at") or tr.get("started_at"))
        if end is None:
            raise ApiWait("the trigger check run's completed_at cannot be read")
        if now - end <= TRIGGER_WAIT_S:
            return "pending", ctx
        return "unrerunnable", f"{ctx} (trigger succeeded more than {TRIGGER_WAIT_S} s ago with no status)"
    if concl == "cancelled":
        return "cancelled", f"{ctx} (trigger was cancelled)"
    if concl in RED_CONCLUSIONS:
        m = RUN_ID_RE.search(str(tr.get("details_url") or ""))
        if not m:
            return "unrerunnable", f"{ctx} (failed trigger has no Actions run id)"
        return _actions_target(slug, tok, ctx, m.group(1), head_tested=True)
    return "unrerunnable", f"{ctx} (trigger ended {concl or 'unknown'})"


def _classify_status(
    slug: str,
    tok: str,
    base: str,
    primary: str,
    ctx: str,
    status_row: dict[str, Any],
) -> tuple[str, RerunTarget | str]:
    state = str(status_row.get("state") or "").lower()
    if state in PENDING_STATES:
        return "pending", ctx
    if state == "success":
        return "pass", ctx
    if state not in ("failure", "error"):
        return "unrerunnable", f"{ctx} (status is {state or 'unknown'})"
    url = str(status_row.get("target_url") or "")
    m = RUN_ID_RE.search(url)
    if m:
        return _actions_target(slug, tok, ctx, m.group(1), head_tested=True)
    job, explicit_slug, url_gh_slug = parse_circleci_url(url)
    if job:
        cci_slug = resolve_circleci_slug(slug, tok, primary, base, explicit_slug, url_gh_slug)
        if not cci_slug:
            return "unrerunnable", f"{ctx} (CircleCI job {job} has no resolvable project slug)"
        return "target", RerunTarget(
            kind="circleci",
            key=f"circleci:{cci_slug}:{job}",
            contexts=[ctx],
            job=job,
            cci_slug=cci_slug,
            made=iso_epoch(status_row.get("updated_at") or status_row.get("created_at")),
            head_tested=True,
        )
    return "unrerunnable", f"{ctx} (no Actions run or CircleCI job URL)"


def _classify_one(
    slug: str,
    tok: str,
    base: str,
    primary: str,
    ctx: str,
    runs: list[dict[str, Any]],
    statuses: list[dict[str, Any]],
    now: float,
) -> tuple[str, RerunTarget | str]:
    r = _latest_check_run(runs, ctx)
    if r is not None:
        status = str(r.get("status") or "").lower()
        concl = str(r.get("conclusion") or "").lower()
        if status != "completed":
            return "pending", ctx
        if concl in ("success", "neutral", "skipped"):
            return "pass", ctx
        if concl == "cancelled":
            return "cancelled", f"{ctx} (cancelled)"
        if concl in RED_CONCLUSIONS:
            m = RUN_ID_RE.search(str(r.get("details_url") or ""))
            if not m:
                return "unrerunnable", f"{ctx} (no Actions run id)"
            return _actions_target(slug, tok, ctx, m.group(1), head_tested=False)
        return "unrerunnable", f"{ctx} (ended {concl or 'unknown'})"
    s = _latest_status(statuses, ctx)
    if s is not None:
        return _classify_status(slug, tok, base, primary, ctx, s)
    if ctx == LINUX_CONTEXT:
        return _classify_trigger(slug, tok, ctx, runs, now)
    return "pending", ctx


def _classify_checks(
    slug: str,
    tok: str,
    sha: str,
    base: str,
    primary: str,
    contexts: list[str],
    now: float | None = None,
) -> tuple[list[str], list[str], list[str], list[RerunTarget]]:
    now = time.time() if now is None else now
    runs = _api_list(slug, f"commits/{sha}/check-runs?filter=all", tok, field="check_runs")
    statuses = _api_list(slug, f"commits/{sha}/status", tok, field="statuses")
    pending: list[str] = []
    cancelled: list[str] = []
    unrerunnable: list[str] = []
    by_key: dict[str, RerunTarget] = {}
    for ctx in contexts:
        kind, payload = _classify_one(slug, tok, base, primary, ctx, runs, statuses, now)
        if kind == "pending":
            pending.append(str(payload))
        elif kind == "cancelled":
            cancelled.append(str(payload))
        elif kind == "unrerunnable":
            unrerunnable.append(str(payload))
        elif kind == "target" and isinstance(payload, RerunTarget):
            if payload.key in by_key:
                existing = by_key[payload.key]
                for c in payload.contexts:
                    if c not in existing.contexts:
                        existing.contexts.append(c)
                if not payload.head_tested:
                    existing.head_tested = False
                    if payload.made is not None and (existing.made is None or payload.made < existing.made):
                        existing.made = payload.made
                existing.first_attempt = max(existing.first_attempt, payload.first_attempt)
            else:
                by_key[payload.key] = payload
    return pending, cancelled, unrerunnable, list(by_key.values())


def _check_stale(
    primary: str, ref: str, sha: str, base: str, targets: list[RerunTarget]
) -> tuple[bool, str]:
    """Fetch origin/<base> and the PR head (with --no-tags --refmap= so unrelated tracking
    refs never move) and judge whether any target ran against an older base."""
    f = git_run(
        primary,
        "fetch",
        "-q",
        "--no-tags",
        "--refmap=",
        "origin",
        f"+refs/heads/{base}:refs/remotes/origin/{base}",
        f"refs/heads/{ref}",
        timeout=180,
    )
    if f.returncode != 0:
        raise GitStall(f"fetch failed: {(f.stderr or f.stdout).strip()[:200]}")
    chk = git_run(primary, "cat-file", "-e", f"{sha}^{{commit}}", timeout=30)
    if chk.returncode != 0:
        raise GitStall(f"PR head {sha[:12]} is not present in origin/{ref}")
    ct_r = git_run(primary, "log", "-1", "--format=%ct", f"origin/{base}", timeout=30)
    try:
        landed = int(ct_r.stdout.strip())
    except ValueError as e:
        raise GitStall(f"origin/{base} has no commit time") from e
    tip = git_run(primary, "rev-parse", f"origin/{base}", timeout=30).stdout.strip()
    fork = git_run(primary, "merge-base", f"origin/{base}", sha, timeout=30).stdout.strip()
    if not tip or not fork:
        raise GitStall(f"head {sha[:12]} has no fork with origin/{base}")
    behind = fork != tip
    made = [t.made for t in targets if t.made is not None and not t.head_tested]
    stale = bool((made and landed > min(made)) or (behind and any(t.head_tested for t in targets)))
    since = (
        f"its run was made after {base} last moved"
        if made
        else f"its head is on {base}'s tip"
        if not behind
        else "when its run was made cannot be read"
    )
    return stale, since


def _comment_id(c: dict[str, Any]) -> int:
    cid = c.get("id")
    if not isinstance(cid, int) or isinstance(cid, bool):
        raise ApiWait("issue comment lacks an integer id")
    return cid


def claim_marker(slug: str, tok: str, n: int, key: str, body: str, verb: str = "pr rerun") -> tuple[str, str]:
    """Post the shared rerun claim marker and verify our comment id is first ascending."""
    mark = RESTACK_RERUN % key
    st, posted = common.api("POST", f"/repos/{slug}/issues/{n}/comments", {"body": body}, tok=tok)
    if st != 201:
        raise ApiWait(f"the rerun's mark could not be written (HTTP {st})")
    # The mark stands from here on: a later call reads it as "asked already", so a failure past this
    # point can never be a wait (2). Retry the read-back; unverified, say so on the PR and refuse.
    my_id = posted.get("id") if isinstance(posted, dict) else None
    if not isinstance(my_id, int) or isinstance(my_id, bool):
        return _claim_unverified(slug, tok, n, key, "the claim comment's id cannot be read", verb)
    why = ""
    for attempt in range(3):
        try:
            comments = _read_comments(slug, n, tok)
            matches = [c for c in comments if mark in str(c.get("body") or "")]
            if not matches:
                raise ApiWait("claim comment not visible on read-back")
            first_id = _comment_id(sorted(matches, key=_comment_id)[0])
        except ApiWait as e:
            why = str(e)
            if attempt < 2 and POST_CLAIM_RETRY_S > 0:
                time.sleep(POST_CLAIM_RETRY_S)
            continue
        if first_id != my_id:
            return "lost", f"comment {first_id}"
        return "won", str(my_id)
    return _claim_unverified(slug, tok, n, key, why, verb)


def _claim_unverified(slug: str, tok: str, n: int, key: str, why: str, verb: str) -> tuple[str, str]:
    """The mark posted but the claim could not be read back: say so on the PR, never asked again."""
    common.api(
        "POST",
        f"/repos/{slug}/issues/{n}/comments",
        {
            "body": (
                f"**{verb}:** the rerun claim on {key} could not be verified ({why}); no rerun was "
                f"requested and it is not asked again: rerun it by hand, or push a fix."
            )
        },
        tok=tok,
    )
    return "unverified", why


def _execute_actions_target(
    slug: str, tok: str, n: int, ref: str, target: RerunTarget, verb: str
) -> tuple[int, str]:
    """Re-verify run_attempt == 1 after winning the claim, then call rerun-failed-jobs."""
    run: dict[str, Any] | None = None
    last_err: str = ""
    for attempt in range(3):
        try:
            run = _read_run(slug, target.run_id, tok)
            break
        except ApiWait as e:
            last_err = str(e)
            if attempt < 2 and POST_CLAIM_RETRY_S > 0:
                time.sleep(POST_CLAIM_RETRY_S)
    att = run.get("run_attempt") if run is not None else None
    if run is None or not isinstance(att, int) or isinstance(att, bool) or att < 1:
        why = last_err if run is None else f"Actions run {target.run_id} has unreadable run_attempt"
        common.api(
            "POST",
            f"/repos/{slug}/issues/{n}/comments",
            {
                "body": (
                    f"**{verb}:** could not verify run {target.run_id} after claiming ({why}); "
                    f"no rerun was requested and it is not asked again: rerun it by hand, or push a fix."
                )
            },
            tok=tok,
        )
        return (
            RERUN_REFUSED_RC,
            f"#{n} {ref}: could not verify run {target.run_id} after claiming ({why}); said on the PR, not asked again",
        )
    status = str(run.get("status") or "").lower()
    if status != "completed":
        return RERUN_REFUSED_RC, f"#{n} {ref}: run {target.run_id} is already {status}; not rerun again"
    if att > target.first_attempt:
        return RERUN_REFUSED_RC, f"#{n} {ref}: run {target.run_id} already has run_attempt={att}; not rerun again"
    st, _ = common.api("POST", f"/repos/{slug}/actions/runs/{target.run_id}/rerun-failed-jobs", {}, tok=tok)
    if st not in (200, 201, 204):
        common.api(
            "POST",
            f"/repos/{slug}/issues/{n}/comments",
            {
                "body": (
                    f"**{verb}:** GitHub refused the rerun of run {target.run_id} (HTTP {st}); "
                    f"it is not asked again: rerun it by hand, or push a fix."
                )
            },
            tok=tok,
        )
        return (
            RERUN_REFUSED_RC,
            f"#{n} {ref}: the rerun of run {target.run_id} was refused (HTTP {st}); said on the PR, not asked again",
        )
    return 0, target.run_id


def _execute_circleci_target(
    slug: str, tok: str, n: int, ref: str, primary: str, target: RerunTarget, verb: str
) -> tuple[int, str]:
    """Invoke ci-circleci rerun after winning the claim; post sanitized refusal comment on failure."""
    cmd = [
        sys.executable,
        str(CI_CIRCLECI),
        primary,
        "rerun",
        target.job,
        "--branch",
        ref,
        "--slug",
        target.cci_slug,
    ]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=CCI_TIMEOUT_S, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as e:
        # ci-circleci POSTs the rerun and then waits for its listing: a timeout may come after the
        # rerun started, so it is never reported as refused.
        out = e.stdout or b""
        out = out.decode("utf-8", "replace") if isinstance(out, bytes) else str(out)
        if "rerun from failed:" in out:
            return 0, f"CircleCI job {target.job} ({target.cci_slug})"
        common.api(
            "POST",
            f"/repos/{slug}/issues/{n}/comments",
            {
                "body": (
                    f"**{verb}:** the rerun of CircleCI job {target.job} ({target.cci_slug}) timed out and its "
                    f"result is unknown (it may have started): read `ci-circleci jobs` before any retry; "
                    f"it is not asked again."
                )
            },
            tok=tok,
        )
        return (
            RERUN_REFUSED_RC,
            f"#{n} {ref}: the rerun of CircleCI job {target.job} timed out, result unknown (it may have "
            f"started); said on the PR, not asked again",
        )
    except OSError as e:
        err = _sanitize_error(f"{type(e).__name__}: {e}", primary)
    else:
        if r.returncode == 0:
            return 0, f"CircleCI job {target.job} ({target.cci_slug})"
        err = _sanitize_error((r.stderr or r.stdout).strip() or f"exit {r.returncode}", primary)
    common.api(
        "POST",
        f"/repos/{slug}/issues/{n}/comments",
        {
            "body": (
                f"**{verb}:** CircleCI refused the rerun of job {target.job} ({target.cci_slug}): "
                f"{err}; it is not asked again: rerun it by hand, or push a fix."
            )
        },
        tok=tok,
    )
    return (
        RERUN_REFUSED_RC,
        f"#{n} {ref}: CircleCI refused the rerun of job {target.job} ({err}); said on the PR, not asked again",
    )


def _existing_marks(comments: list[dict[str, Any]], keys: list[str]) -> set[str]:
    bodies = [str(c.get("body") or "") for c in comments]
    return {k for k in keys if any((RESTACK_RERUN % k) in b for b in bodies)}


def _target_label(t: RerunTarget) -> str:
    return f"run {t.run_id}" if t.kind == "actions" else f"CircleCI job {t.job} ({t.cci_slug})"


def _check_pr_eligible(p: dict[str, Any], slug: str, n: int) -> tuple[int, str, str, str, str]:
    """Return (rc, msg, ref, sha, pr_base). rc == 0 when eligible."""
    head = p.get("head") or {}
    ref, sha = str(head.get("ref") or ""), str(head.get("sha") or "")
    pr_base = str((p.get("base") or {}).get("ref") or "")
    if p.get("state") != "open":
        return RERUN_REFUSED_RC, f"#{n}: not open (state={p.get('state')})", ref, sha, pr_base
    if p.get("draft"):
        return RERUN_REFUSED_RC, f"#{n}: draft PR — left alone", ref, sha, pr_base
    if (head.get("repo") or {}).get("full_name") != slug:
        return RERUN_REFUSED_RC, f"#{n}: fork PR — left alone", ref, sha, pr_base
    if not ref or not sha or ref.startswith("-") or pr_base.startswith("-"):
        return RERUN_WAIT_RC, f"#{n}: PR head or base metadata is unreadable", ref, sha, pr_base
    return 0, "", ref, sha, pr_base


def _recheck_pr_unchanged(slug: str, tok: str, n: int, ref: str, sha: str) -> str | None:
    """Re-read PR state/head right before claiming; return a wait reason if anything changed."""
    p = _read_pull(slug, n, tok)
    head = p.get("head") or {}
    if p.get("state") != "open" or p.get("draft"):
        return f"#{n} {ref}: not now — PR changed state before claim"
    if (head.get("repo") or {}).get("full_name") != slug:
        return f"#{n} {ref}: not now — PR head repo changed before claim"
    if head.get("sha") != sha or head.get("ref") != ref:
        return f"#{n} {ref}: not now — PR head moved before claim ({str(head.get('sha') or '')[:12]})"
    return None


def _claim_and_run_targets(
    slug: str,
    tok: str,
    n: int,
    ref: str,
    sha: str,
    primary: str,
    fresh: list[RerunTarget],
    since: str,
    verb: str,
) -> tuple[int, str]:
    done: list[str] = []
    lost: list[str] = []
    all_names = ", ".join(dict.fromkeys(c for t in fresh for c in t.contexts))
    for t in fresh:
        t_names = ", ".join(t.contexts)
        body = (
            f"{RESTACK_RERUN % t.key}\n**{verb}:** the required check ({t_names}) failed on {sha[:12]}, "
            f"and {since}, so a rerun is asked, once ({_target_label(t)}); a red after it is the PR's own."
        )
        verdict, detail = claim_marker(slug, tok, n, t.key, body, verb)
        if verdict == "unverified":
            return (
                RERUN_REFUSED_RC,
                f"#{n} {ref}: could not verify the claim on {_target_label(t)} ({detail}); said on the PR, not asked again",
            )
        if verdict != "won":
            lost.append(f"{_target_label(t)} ({detail})")
            continue
        if t.kind == "actions":
            rc, res = _execute_actions_target(slug, tok, n, ref, t, verb)
        else:
            rc, res = _execute_circleci_target(slug, tok, n, ref, primary, t, verb)
        if rc != 0:
            return rc, res
        done.append(res)
    if done:
        return 0, f"#{n} {ref}: rerun — {', '.join(done)} ({all_names}): {since}"
    return RERUN_REFUSED_RC, f"#{n} {ref}: rerun already claimed ({'; '.join(lost)})"


def _mark_spent(slug: str, tok: str, n: int, sha: str, rids: list[tuple[str, int]], verb: str) -> None:
    """Mark runs rerun by someone else (past their first check attempt) as spent: the shared marker, with no rerun
    asked, so every reader of the marker (autofinish's restack verdict) stops counting them as a move.
    A failed write is left for the next call, which finds the run unmarked and tries again."""
    for rid, first in rids:
        common.api(
            "POST",
            f"/repos/{slug}/issues/{n}/comments",
            {
                "body": (
                    f"{RESTACK_RERUN % rid}\n**{verb}:** run {rid} was rerun already (run_attempt > {first}) and "
                    f"is red again on {sha[:12]}: no rerun is asked; a red after it is the PR's own."
                )
            },
            tok=tok,
        )


def rerun_actions_shared(
    slug: str,
    tok: str,
    n: int,
    ref: str,
    sha: str,
    red: list[tuple[Any, ...]],
    since: str,
    dry: bool,
    verb: str = "pr restack",
    asked: list[str] | None = None,
) -> tuple[int, str]:
    """Shared Actions rerun path for `pr restack` and `pr rerun-red`.
    Returns 0 on rerun/dry-run, RERUN_REFUSED_RC (3) on standing refusal, RERUN_WAIT_RC (2) on API wait."""
    names = ", ".join(c for c, _, _, _ in red)
    ids = sorted({str(r) for _, _, r, _ in red if r})
    if not ids:
        return (
            RERUN_REFUSED_RC,
            f"#{n} {ref}: red ({names}): {since}, and no Actions run to rerun: its own fix comes first",
        )
    try:
        comments = _read_comments(slug, n, tok)
        marked = _existing_marks(comments, ids)
        fresh: list[RerunTarget] = []
        attempted: list[tuple[str, int]] = []
        for rid in ids:
            if rid in marked:
                continue
            run = _read_run(slug, rid, tok)
            att = run.get("run_attempt")
            if not isinstance(att, int) or isinstance(att, bool) or att < 1:
                raise ApiWait(f"Actions run {rid} has unreadable run_attempt")
            ctxs = [c for c, _, r, _ in red if str(r) == rid]
            first = _first_check_attempt(slug, rid, tok, ctxs, att)
            if att > first:
                attempted.append((rid, first))
                continue
            fresh.append(RerunTarget(kind="actions", key=rid, contexts=ctxs, run_id=rid, run_attempt=att, first_attempt=first))
        if attempted and not dry:
            _mark_spent(slug, tok, n, sha, attempted, verb)
        if not fresh:
            if attempted and not marked:
                rids = ", ".join(r for r, _ in attempted)
                lim = "run_attempt > 1" if all(f == 1 for _, f in attempted) else ", ".join(
                    f"run_attempt > {f}" for _, f in attempted
                )
                return (
                    RERUN_REFUSED_RC,
                    f"#{n} {ref}: red ({names}) on run {rids} with {lim}: its own fix comes first",
                )
            return RERUN_REFUSED_RC, f"#{n} {ref}: red ({names}) after its rerun was asked: its own fix comes first"
        if dry:
            return 0, f"#{n} {ref}: would rerun the failed jobs of run {', '.join(t.run_id for t in fresh)} ({names}): {since}"
        done: list[str] = []
        lost: list[str] = []
        for t in fresh:
            body = (
                f"{RESTACK_RERUN % t.run_id}\n**{verb}:** the required check ({names}) failed on {sha[:12]}, "
                f"and {since}, so a rerun of its failed jobs is asked, once (run {t.run_id}); a red after it is the PR's own."
            )
            verdict, detail = claim_marker(slug, tok, n, t.run_id, body, verb)
            if verdict == "unverified":
                return (
                    RERUN_REFUSED_RC,
                    f"#{n} {ref}: could not verify the claim on run {t.run_id} ({detail}); said on the PR, not asked again",
                )
            if verdict != "won":
                lost.append(f"run {t.run_id} ({detail})")
                continue
            rc, res = _execute_actions_target(slug, tok, n, ref, t, verb)
            if rc != 0:
                return rc, res
            done.append(res)
            if asked is not None:
                asked.append(res)
        if not done:
            return RERUN_REFUSED_RC, f"#{n} {ref}: red ({names}) — rerun already claimed ({'; '.join(lost)})"
        return 0, f"#{n} {ref}: rerun — the failed jobs of run {', '.join(done)} ({names}): {since}"
    except ApiWait as e:
        msg = str(e)
        if "issues/" in msg and "/comments" in msg:
            return RERUN_WAIT_RC, f"#{n} {ref}: not now — the PR's comments could not be read"
        return RERUN_WAIT_RC, f"#{n} {ref}: not now — {msg}"


def rerun_one(
    slug: str,
    tok: str,
    n: int,
    base: str,
    primary: str,
    dry: bool = False,
    now: float | None = None,
) -> tuple[int, str]:
    """Judge and (unless dry) rerun failed required CI jobs on PR N once."""
    try:
        p = _read_pull(slug, n, tok)
        rc, msg, ref, sha, pr_base = _check_pr_eligible(p, slug, n)
        if rc != 0:
            return rc, msg
        target_base = pr_base or base
        _fetch_base(primary, target_base)
        contexts = _required_contexts(slug, target_base, primary, tok)
        pending, cancelled, unrerunnable, targets = _classify_checks(
            slug, tok, sha, target_base, primary, contexts, now=now
        )
        if pending:
            return RERUN_WAIT_RC, f"#{n} {ref}: not now — required checks still pending: {', '.join(pending)}"
        if not cancelled and not unrerunnable and not targets:
            return 0, f"#{n} {ref}: all required checks passing on {sha[:12]}"
        if cancelled:
            return RERUN_REFUSED_RC, f"#{n} {ref}: refused — cancelled check(s): {', '.join(cancelled)}"
        if unrerunnable:
            return RERUN_REFUSED_RC, f"#{n} {ref}: refused — unrerunnable check(s): {', '.join(unrerunnable)}"
        stale, since = _check_stale(primary, ref, sha, target_base, targets)
        names = ", ".join(dict.fromkeys(c for t in targets for c in t.contexts))
        if stale:
            return (
                RERUN_REFUSED_RC,
                f"#{n} {ref}: refused — required check ({names}) failed on a base {target_base} has since "
                f"moved past; run `pr restack {n}` instead",
            )
        comments = _read_comments(slug, n, tok)
        marked = _existing_marks(comments, [t.key for t in targets])
        fresh = [t for t in targets if t.key not in marked and not (t.kind == "actions" and t.run_attempt > t.first_attempt)]
        if not fresh:
            past = [t for t in targets if t.kind == "actions" and t.run_attempt > t.first_attempt]
            why = (
                ("run_attempt > 1" if all(t.first_attempt == 1 for t in past)
                 else ", ".join(f"run_attempt > {t.first_attempt}" for t in past))
                if past and not marked
                else "its rerun was asked already"
            )
            return RERUN_REFUSED_RC, f"#{n} {ref}: refused — red ({names}), {why}: one rerun max"
        if dry:
            desc = ", ".join(_target_label(t) for t in fresh)
            return 0, f"#{n} {ref}: would rerun {desc} ({names}): {since}"
        if any(t.kind == "circleci" for t in fresh) and not _has_circleci_token(primary):
            return RERUN_WAIT_RC, f"#{n} {ref}: not now — no CIRCLECI_TOKEN available for CircleCI rerun"
        changed = _recheck_pr_unchanged(slug, tok, n, ref, sha)
        if changed:
            return RERUN_WAIT_RC, changed
        return _claim_and_run_targets(slug, tok, n, ref, sha, primary, fresh, since, verb="pr rerun")
    except (ApiWait, GitStall) as e:
        return RERUN_WAIT_RC, f"#{n}: not now — {e}"


def rerun_cli(args: list[str], slug: str, tok: str, base: str, cwd: str = ".") -> int:
    """CLI entry point for `pr rerun <N> [--dry-run]`."""
    dry = False
    pos: list[str] = []
    for a in args[1:]:
        if a == "--dry-run":
            dry = True
        elif a.startswith("-"):
            print(f"pr rerun: unknown option {a}\nusage: pr rerun <N> [--dry-run]", file=sys.stderr)
            return RERUN_WAIT_RC
        else:
            pos.append(a)
    m = re.fullmatch(r"#?([0-9]+)", pos[0]) if len(pos) == 1 else None
    if not m or int(m.group(1)) <= 0:
        print("usage: pr rerun <N> [--dry-run]", file=sys.stderr)
        return RERUN_WAIT_RC
    n = int(m.group(1))
    try:
        primary = primary_checkout(cwd)
    except GitStall as e:
        print(f"pr rerun: not now — {e}", file=sys.stderr)
        return RERUN_WAIT_RC
    code, line = rerun_one(slug, tok, n, base, primary, dry=dry)
    print(f"pr rerun {line}")
    return code
