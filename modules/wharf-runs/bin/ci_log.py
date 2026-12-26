"""Read a GitHub Actions job's checkout and tools from its own steps (park-wakes-redo S43), by
docs/park-wakes-redo-2026-12-22/ci-comparison.md. Internal, never a command: S44 and S50 build on it.

Evidence is whole or it is `Unknown`. Every line must carry a monotonic Actions timestamp within its job and step
window; echoed script lines (`ESC[36;1m`) are ignored, and checkout and tool facts are read strictly from their own
verified steps so suite output has no effect. Only runner and workflow combinations saved in S40 are accepted: hosted
PR, self-hosted PR and self-hosted nightly. Any other pair (such as a hosted nightly) raises `Unknown`.
"""
from __future__ import annotations

import contextlib
from datetime import datetime
import hashlib
import re
from typing import NamedTuple

PR_PATH, NIGHTLY_PATH = ".github/workflows/check-linux.yml", ".github/workflows/check.yml"
SAVED_PAIRS = frozenset({("pr", "hosted"), ("pr", "self-hosted"), ("nightly", "self-hosted")})
SEED_STEP, CHECKOUT_STEP = "seed the checkout", "Run actions/checkout@v4"
PR_TOOLS, NIGHTLY_TOOLS = "the twin's runner's tools", "the runner's tools"
ECHO = "\x1b[36;1m"

PR_JOB_RE, NIGHTLY_JOB_RE = re.compile(r"^suite \(([^()]+)\)$"), re.compile(r"^nightly-linux \(([^()]+)\)$")
SHA_RE, HEX_PREFIX_RE = re.compile(r"^[0-9a-f]{40}$"), re.compile(r"^[0-9a-f]{7,40}$")
SHORT_HEX_RE = re.compile(r"^(?P<q>'?)[0-9a-f]{4,39}(?P=q)$")
SHA_LINE_RE = re.compile(r"^(?P<q>'?)([0-9a-f]{40})(?P=q)$")
STAMP_RE = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
LINE_RE = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(\.\d{7}Z) ?(.*)$")
SHELL_HDR_RE = re.compile(r"^shell: \S+")
WITH_KV_RE = re.compile(r"^  ([A-Za-z0-9_-]+):(?: (.*))?$")
ENV_KV_RE = re.compile(r"^  ([A-Za-z_][A-Za-z0-9_]*):(?: (.*))?$")
ORPHAN_RE = re.compile(r"^Terminate orphan process: pid \(\d+\) \(.*\)$")
OUTPUT_LINE_RE = re.compile(r"^(?:Evaluate and set job outputs|Set output '[^']+')$")

SEED_OUT_RE = re.compile(r"^checked out (\S+) over the seed\b")
GIT_LOG_H_RE = re.compile(r"^\[command\](?:\S*/)?git\s+log\s+-1\s+--format=(?:%H|'%H'|\"%H\")$")
HEAD_NOW_RE = re.compile(r"^HEAD is now at (\S+)\b")
GIT_CO_LINE_RE = re.compile(r"^\[command\](?:\S*/)?git\s+checkout\b(.*)$")
GIT_CO_BR_RE = re.compile(r".*\s-B\s+(\S+)\s+refs/remotes/origin/(\S+)$")
GIT_CO_FORCE_RE = re.compile(r".*\s--force\s+(\S+)$")
GIT_REVPARSE_RE = re.compile(r"^\[command\](?:\S*/)?git\s+rev-parse\s+--verify\s+--quiet\s+([0-9a-f]{40})\^\{object\}$")
GIT_FETCH_SHA_RE = re.compile(r"^\[command\](?:\S*/)?git\b.*\bfetch\b.*\+([0-9a-f]{40}):refs/remotes/origin/(\S+)$")
BRANCH_SW_RE = re.compile(r"^(?:Switched to a new branch|Reset branch|Already on) '([^']+)'$")

OS_LINE_RE = re.compile(r"^(.+?); /bin/sh is (\S+); (ls .+)$")
PY_LINE_RE = re.compile(r"^python3 is (\S+): (PyYAML [^;]+); (websockets (\S+)|no websockets)$")
WS_WHL_RE = re.compile(r"^websockets-([^-]+)-py3-none-any\.whl: OK$")
NODE_LINE_RE = re.compile(r"^(v\d+\.\d+\.\d+)$")
NODE_TAR_RE = re.compile(r"^node-(v\d+\.\d+\.\d+)-linux-(x64|arm64)\.tar\.xz: OK$")
NODE_CACHE_RE = re.compile(r"^Node: node-(v\d+\.\d+\.\d+)-linux-(x64|arm64)(?:, kept\b| fetched\b)")
CLAUDE_LINE_RE = re.compile(r"^(\d+\.\d+\.\d+(?:[-+.\w]*) \(Claude Code\))$")
CLAUDE_CACHE_RE = re.compile(r"^claude: (\d+\.\d+\.\d+(?:[-+.\w]*))(?:, kept\b| fetched\b)")
QTOOLS_LINE_RE = re.compile(r"^quality's tools: ruff (\S+(?: [^;]+)?); shellcheck (\S+)$")
ARCH_ANY_RE = re.compile(r"\blinux-(x64|arm64)\b")
ARM_LABEL_RE = re.compile(r"(?:^|[-_])(arm64|aarch64|arm)(?:$|[-_])")
X64_LABEL_RE = re.compile(r"(?:^|[-_])(x64|amd64|x86_64)(?:$|[-_])")


class Unknown(Exception):
    """No verified setup. Its text is a fixed, safe reason: never raw log text."""


class Step(NamedTuple):
    name: str
    number: int
    conclusion: str
    header: tuple[str, ...]   # opening ##[group]Run ... lines before ##[endgroup] (empty for Set up/Post/Complete)
    body: tuple[str, ...]     # timestamp-stripped output lines of this step


class Checkout(NamedTuple):
    kind: str                 # "seed", "detached", or "branch"
    head_sha: str             # verified 40-char lowercase hex
    branch: str | None        # branch name for "branch", else None


class Context(NamedTuple):
    runner_class: str         # "hosted" or "self-hosted"
    os: str
    shell: str
    coreutils: str
    arch: str                 # "x64" or "arm64"
    node: str
    claude: str
    python: str
    ruff: str
    shellcheck: str


class Setup(NamedTuple):
    workflow: str             # "pr" or "nightly"
    suite_id: str
    checkout: Checkout
    context: Context
    suite_step: Step
    sha256: str


def _need(ok: object, why: str) -> None:
    if not ok:
        raise Unknown(why)


def _stamp(val: object) -> str:
    if isinstance(val, str) and STAMP_RE.fullmatch(val):
        with contextlib.suppress(ValueError):
            datetime.strptime(val, "%Y-%m-%dT%H:%M:%S%z")
            return val
    raise Unknown("a timestamp that does not read")


def _same(cur: str | None, val: str, what: str) -> str:
    _need(cur is None or cur == val, "conflicting " + what)
    return val


def _parse_lines(text: str, start: str, end: str) -> list[tuple[str, str]]:
    """Return [(ts_sec, body), ...] for TEXT, requiring monotonic valid timestamps in [START, END]."""
    _need(isinstance(text, str) and text.strip(), "the log is empty")
    raw = text[1:] if text.startswith("\ufeff") else text
    out, prev_full, prev_sec = [], "", ""
    for row in (line.removesuffix("\r") for line in raw.removesuffix("\n").split("\n")):
        m = LINE_RE.match(row)
        _need(m, "a log line lacks a valid timestamp")
        ts_sec, ts_full = m.group(1) + "Z", m.group(1) + m.group(2)
        if ts_sec != prev_sec:
            prev_sec = _stamp(ts_sec)
        _need(not prev_full or ts_full >= prev_full, "log timestamps are out of order")
        prev_full = ts_full
        out.append((ts_sec, m.group(3)))
    _need(start <= out[0][0] and out[-1][0] <= end, "log timestamps fall outside the job window")
    return out


def _job_steps(job: dict) -> tuple[str, str, str, list[dict], dict | None, dict, dict]:
    _need(isinstance(job, dict) and job.get("status") == "completed" and job.get("conclusion") in ("success", "failure"),
          "the job is not completed")
    name = job.get("name")
    _need(isinstance(name, str) and name.strip(), "the job has no name")
    jstart, jend, raw = _stamp(job.get("started_at")), _stamp(job.get("completed_at")), job.get("steps")
    _need(jstart <= jend and isinstance(raw, list) and raw, "the job metadata or step list does not read")
    executed, prev_num, prev_end, seen = [], 0, jstart, set()
    for s in raw:
        _need(isinstance(s, dict), "a job step does not read")
        num, sname, concl = s.get("number"), s.get("name"), s.get("conclusion")
        _need(type(num) is int and num > prev_num and isinstance(sname, str) and sname, "invalid step metadata")
        _need(s.get("status") == "completed" and concl in ("success", "failure", "skipped"), "a job step is incomplete or cancelled")
        prev_num = num
        if concl == "skipped":
            continue
        _need(sname not in seen, "duplicate executed step name")
        seen.add(sname)
        ss, se = _stamp(s.get("started_at")), _stamp(s.get("completed_at"))
        _need(prev_end <= ss <= se <= jend, "step timestamps are inconsistent with the job")
        prev_end = se
        executed.append(s)
    _need(len(executed) >= 2 and executed[0]["name"] == "Set up job" and executed[0]["conclusion"] == "success"
          and executed[-1]["name"] == "Complete job" and executed[-1]["conclusion"] == "success",
          "job steps lack Set up job or Complete job")
    post = executed[-2] if len(executed) >= 3 and executed[-2]["name"].startswith("Post ") else None
    _need(post is None or post["conclusion"] == "success", "post-job step did not succeed")
    main = executed[1:-2] if post is not None else executed[1:-1]
    _need(not any(s["name"] in ("Set up job", "Complete job") or s["name"].startswith("Post ") for s in main),
          "unexpected lifecycle step order")
    return name, jstart, jend, main, post, executed[0], executed[-1]


def _lifecycle_bounds(lines: list[tuple[str, str]], job_name: str, setup_m: dict,
                      post: dict | None, comp_m: dict) -> tuple[int, int, int | None, int]:
    """Return (setup_end, main_end, post_start, comp_start) bound to Set up job, Post, and Complete job."""
    depth, setup_end, n = 0, None, len(lines)
    for i, (_ts, body) in enumerate(lines):
        if body.startswith("##[group]"):
            depth += 1
        elif body == "##[endgroup]":
            depth -= 1
            _need(depth >= 0, "unbalanced log groups in setup")
        elif depth == 0 and body.startswith("Complete job name: "):
            _need(body == "Complete job name: " + job_name, "log names another job")
            setup_end = i
            break
    _need(setup_end is not None and depth == 0, "missing job name boundary in setup")
    _need(setup_m["started_at"] <= lines[0][0] and lines[setup_end][0] <= setup_m["completed_at"],
          "setup log falls outside Set up job window")
    clean_idx = next((
        i for i in range(n - 1, setup_end, -1)
        if lines[i][1] == "Cleaning up orphan processes" and comp_m["started_at"] <= lines[i][0] <= comp_m["completed_at"]
        and all((lines[j][1].startswith("##[warning]") or ORPHAN_RE.match(lines[j][1]))
                and comp_m["started_at"] <= lines[j][0] <= comp_m["completed_at"]
                for j in range(i + 1, n))
    ), None)
    _need(clean_idx is not None, "missing Complete job boundary")
    comp_start = clean_idx
    while comp_start - 1 > setup_end and OUTPUT_LINE_RE.match(lines[comp_start - 1][1]) \
            and comp_m["started_at"] <= lines[comp_start - 1][0] <= comp_m["completed_at"]:
        comp_start -= 1
    if post is None:
        return setup_end, comp_start, None, comp_start
    post_start = next((
        i for i in range(comp_start - 1, setup_end, -1)
        if lines[i][1] == "Post job cleanup." and lines[i][0] >= post["started_at"]
        and lines[comp_start - 1][0] <= post["completed_at"]
    ), None)
    _need(post_start is not None, "missing post-job boundary")
    return setup_end, post_start, post_start, comp_start


def _pos_int(val: object) -> bool:
    return type(val) is int and val > 0


def _parse_kv(lines: tuple[str, ...], pattern: re.Pattern[str], what: str) -> tuple[dict[str, str] | None, str]:
    got: dict[str, str] = {}
    for line in lines:
        m = pattern.match(line)
        if not m:
            return None, "malformed " + what
        k, v = m.group(1), m.group(2) or ""
        if k in got and got[k] != v:
            return None, "conflicting " + what
        got[k] = v
    return got, ""


def _kv_block(lines: tuple[str, ...], pattern: re.Pattern[str], what: str) -> dict[str, str]:
    got, why = _parse_kv(lines, pattern, what)
    _need(got is not None, why)
    return got  # type: ignore[return-value]


def _parse_run_env(header: tuple[str, ...]) -> tuple[dict[str, str] | None, str]:
    if not header or not header[0].startswith("##[group]Run "):
        return None, "unexpected run step header"
    shells = [i for i, line in enumerate(header[1:], 1) if not line.startswith(ECHO) and SHELL_HDR_RE.match(line)]
    if len(shells) != 1:
        return None, "missing or ambiguous shell header"
    tail = header[shells[0] + 1:]
    if not tail:
        return {}, ""
    if tail[0] != "env:":
        return None, "unexpected line in run step header"
    return _parse_kv(tail[1:], ENV_KV_RE, "run step env")


def _find_header_end(lines: list[tuple[str, str]], lo: int, limit: int) -> int | None:
    for j in range(lo, limit):
        body = lines[j][1]
        if body == "##[endgroup]":
            return j
        if j > lo and body.startswith("##[group]"):
            return None   # no step header holds a group; stopping here keeps a suite's unclosed groups linear
    return None


def _valid_step_header(header: tuple[str, ...]) -> bool:
    if not header or not header[0].startswith("##[group]Run "):
        return False
    if any(ln.startswith("##[group]") or ln == "##[endgroup]" for ln in header[1:]):
        return False
    if len(header) >= 2 and header[1] == "with:":
        return _parse_kv(header[2:], WITH_KV_RE, "action input")[0] is not None
    return _parse_run_env(header)[0] is not None


def _step_matches(meta: dict, header: tuple[str, ...]) -> bool:
    if meta["name"] == CHECKOUT_STEP:
        return header[0] == "##[group]Run actions/checkout@v4" and len(header) >= 2 and header[1] == "with:"
    return True


def _assign_steps(lines: list[tuple[str, str]], main: list[dict],
                  cands: list[tuple[int, int, tuple[str, ...]]],
                  setup_end: int, main_end: int) -> list[int]:
    m, c = len(main), len(cands)
    _need(c >= m and cands[0][0] == setup_end + 1, "step headers do not match executed job steps")
    _need(_step_matches(main[0], cands[0][2]), "step headers do not match executed job steps")
    _need(main[0]["started_at"] <= lines[cands[0][0]][0], "step output falls outside step window")
    counts: dict[int, int] = {0: 1}
    paths: dict[int, list[int]] = {0: [0]}
    for k in range(m - 1):
        nxt_counts: dict[int, int] = {}
        nxt_paths: dict[int, list[int]] = {}
        meta_k, meta_next = main[k], main[k + 1]
        for j, cnt in counts.items():
            hdr_end = cands[j][1]
            for jn in range(j + 1, c):
                lo_n = cands[jn][0]
                if lo_n <= hdr_end:
                    continue
                if lines[lo_n - 1][0] > meta_k["completed_at"]:
                    break
                if lines[lo_n][0] < meta_next["started_at"] or not _step_matches(meta_next, cands[jn][2]):
                    continue
                nxt_counts[jn] = min(2, nxt_counts.get(jn, 0) + cnt)
                if jn not in nxt_paths:
                    nxt_paths[jn] = paths[j] + [jn]
        counts, paths = nxt_counts, nxt_paths
        if not counts:
            break
    valid_last = [j for j in counts if lines[main_end - 1][0] <= main[-1]["completed_at"]]
    total = min(2, sum(counts[j] for j in valid_last))
    if total == 0:
        header_ok = all(_step_matches(meta, cands[k][2]) for k, meta in enumerate(main))
        raise Unknown("step output falls outside step window" if header_ok
                      else "step headers do not match executed job steps")
    _need(total == 1, "ambiguous step boundaries")
    chosen = paths[valid_last[0]]
    _need(chosen == list(range(m)), "unexpected step header before final step")
    for k in range(m - 1):
        depth = 0
        for idx in range(cands[chosen[k]][1] + 1, cands[chosen[k + 1]][0]):
            body = lines[idx][1]
            if body.startswith("##[group]"):
                depth += 1
            elif body == "##[endgroup]":
                depth -= 1
                _need(depth >= 0, "unbalanced log groups before final step")
        _need(depth == 0, "unbalanced log groups before final step")
    return chosen


def split_steps(job: dict, text: str) -> dict[str, Step]:
    """Split a job's raw log into its executed steps, bound to JOB's step list and timestamps."""
    job_name, jstart, jend, main, post, setup_m, comp_m = _job_steps(job)
    lines = _parse_lines(text, jstart, jend)
    setup_end, main_end, post_start, comp_start = _lifecycle_bounds(lines, job_name, setup_m, post, comp_m)
    out = {"Set up job": Step("Set up job", setup_m["number"], setup_m["conclusion"], (),
                              tuple(b for _, b in lines[:setup_end + 1]))}
    if not main:
        _need(setup_end + 1 == main_end, "unexpected output without executed steps")
    else:
        cands: list[tuple[int, int, tuple[str, ...]]] = []
        for i in range(setup_end + 1, main_end):
            if lines[i][1].startswith("##[group]Run "):
                hdr_end = _find_header_end(lines, i, main_end)
                if hdr_end is not None:
                    hdr = tuple(b for _, b in lines[i:hdr_end])
                    if _valid_step_header(hdr):
                        cands.append((i, hdr_end, hdr))
        chosen = _assign_steps(lines, main, cands, setup_end, main_end)
        for k, meta in enumerate(main):
            _lo, hdr_end, hdr = cands[chosen[k]]
            hi = cands[chosen[k + 1]][0] if k + 1 < len(main) else main_end
            out[meta["name"]] = Step(meta["name"], meta["number"], meta["conclusion"],
                                     hdr, tuple(b for _, b in lines[hdr_end + 1:hi]))
    if post is not None and post_start is not None:
        out[post["name"]] = Step(post["name"], post["number"], post["conclusion"], (),
                                 tuple(b for _, b in lines[post_start:comp_start]))
    out["Complete job"] = Step("Complete job", comp_m["number"], comp_m["conclusion"], (),
                               tuple(b for _, b in lines[comp_start:]))
    return out


def _action_with(step: Step, run_name: str) -> dict[str, str]:
    _need(len(step.header) >= 2 and step.header[0] == "##[group]Run " + run_name and step.header[1] == "with:",
          "unexpected action step header")
    return _kv_block(step.header[2:], WITH_KV_RE, "action input")


def _run_env(step: Step) -> dict[str, str]:
    got, why = _parse_run_env(step.header)
    _need(got is not None, why)
    return got  # type: ignore[return-value]


def _runner_class(job: dict, setup: Step) -> str:
    labels = job.get("labels")
    _need(isinstance(labels, list) and all(isinstance(x, str) for x in labels), "runner labels do not read")
    group = job.get("runner_group_name")
    is_hosted, has_self = group == "GitHub Actions", any(x.lower() == "self-hosted" for x in labels)
    _need(is_hosted != has_self, "conflicting runner class" if is_hosted else "unrecognised runner class")
    rc, has_agent = ("hosted" if is_hosted else "self-hosted"), "Hosted Compute Agent" in setup.body
    groups = [b for b in setup.body if b.startswith("Runner group name: ")]
    names = [b for b in setup.body if b.startswith("Runner name: ")]
    if rc == "hosted":
        _need(has_agent and not groups, "runner class conflicts with setup log")
    else:
        _need(not has_agent and isinstance(group, str) and groups == ["Runner group name: '%s'" % group],
              "runner class conflicts with setup log")
        _need(job.get("runner_name") is None or names == ["Runner name: '%s'" % job["runner_name"]],
              "runner name conflicts with setup log")
    return rc


def _arch_from_labels(labels: list[str]) -> str | None:
    arm = x64 = False
    for raw in labels:
        low = raw.lower()
        is_arm = bool(ARM_LABEL_RE.search(low))
        arm = arm or is_arm
        x64 = x64 or bool(X64_LABEL_RE.search(low)) or (low.startswith("ubuntu-") and not is_arm)
    _need(not (arm and x64), "conflicting architecture labels")
    return "arm64" if arm else "x64" if x64 else None


def _read_seed_checkout(seed: Step, target: str, repo: str) -> Checkout:
    env = _run_env(seed)
    _need(env.get("URL") == "https://github.com/" + repo, "seed checkout names another repository")
    env_sha = env.get("HEAD_SHA", "")
    _need(SHA_RE.fullmatch(env_sha), "seed checkout lacks full HEAD_SHA corroboration")
    shorts = []
    for line in seed.body:
        if line.startswith(ECHO):
            continue
        _need(not line.endswith(": checkout as before"), "seed checkout fell back while checkout was skipped")
        _need(not (HEAD_NOW_RE.match(line) or BRANCH_SW_RE.match(line)), "unexpected checkout output in seed step")
        if (m := SEED_OUT_RE.match(line)):
            shorts.append(m.group(1))
    _need(len(shorts) == 1, "missing or duplicate seed checkout confirmation")
    _need(HEX_PREFIX_RE.fullmatch(shorts[0]), "ambiguous checkout abbreviation")
    _need(env_sha.startswith(shorts[0]) and env_sha == target, "conflicting checkout SHA")
    return Checkout("seed", env_sha, None)


def _read_action_checkout(co: Step, workflow: str, target: str, repo: str) -> Checkout:
    with_map = _action_with(co, "actions/checkout@v4")
    _need(with_map.get("repository") == repo, "checkout names another repository")
    with_ref = with_map.get("ref")
    if with_ref is not None:
        _need(not SHORT_HEX_RE.fullmatch(with_ref), "ambiguous checkout abbreviation")
        if workflow == "pr" or SHA_RE.fullmatch(with_ref):
            _need(SHA_RE.fullmatch(with_ref) and with_ref == target, "conflicting checkout SHA")
        else:
            _need(with_ref in ("main", "refs/heads/main"), "conflicting checkout ref")
    log_shas, full_shas, detached_shas, branches, fetch_branches = [], [], [], [], []
    for i, line in enumerate(co.body):
        if line.startswith(ECHO):
            continue
        if GIT_LOG_H_RE.match(line):
            nxt = co.body[i + 1] if i + 1 < len(co.body) else ""
            sm = SHA_LINE_RE.match(nxt)
            _need(sm, "ambiguous checkout abbreviation" if SHORT_HEX_RE.match(nxt) else "missing checkout SHA after git log")
            log_shas.append(sm.group(2))
        elif (hm := HEAD_NOW_RE.match(line)):
            _need(HEX_PREFIX_RE.fullmatch(hm.group(1)), "ambiguous checkout abbreviation")
            detached_shas.append(hm.group(1))
        elif (cm := GIT_CO_LINE_RE.match(line)):
            rest = cm.group(1)
            if (cb := GIT_CO_BR_RE.match(rest)):
                _need(cb.group(1) == cb.group(2), "conflicting checkout branch")
                branches.append(cb.group(1))
            elif (cf := GIT_CO_FORCE_RE.match(rest)):
                ref = cf.group(1)
                _need(SHA_RE.fullmatch(ref),
                      "ambiguous checkout abbreviation" if SHORT_HEX_RE.fullmatch(ref) else "unrecognised git checkout ref")
                detached_shas.append(ref)
            else:
                raise Unknown("unrecognised git checkout command")
        elif (rm := GIT_REVPARSE_RE.match(line)):
            full_shas.append(rm.group(1))
        elif (bm := BRANCH_SW_RE.match(line)):
            branches.append(bm.group(1))
        elif (fm := GIT_FETCH_SHA_RE.match(line)):
            full_shas.append(fm.group(1))
            fetch_branches.append(fm.group(2))
    _need(log_shas, "missing full checkout confirmation")
    full = log_shas[0]
    _need(len(set(log_shas)) == 1 and full == target and all(s == full for s in full_shas)
          and all(full.startswith(s) for s in detached_shas), "conflicting checkout SHA")
    _need(bool(detached_shas) != bool(branches),
          "conflicting checkout mode" if branches else "missing checkout mode confirmation")
    if branches:
        _need(len(set(branches)) == 1 and (not fetch_branches or set(fetch_branches) == {branches[0]}),
              "conflicting checkout branch")
        _need(workflow != "nightly" or branches[0] == "main", "nightly checkout is not main")
        return Checkout("branch", full, branches[0])
    return Checkout("detached", full, None)


def read_checkout(job: dict, step_map: dict[str, Step], *, workflow: str, runner_class: str, repo: str,
                  expected_sha: str | None = None) -> Checkout:
    """Verify checkout of REPO (owner/name) strictly from the job's seed or actions/checkout@v4 step."""
    _need(isinstance(repo, str) and repo, "workflow run lacks repository")
    head = job.get("head_sha")
    _need(isinstance(head, str) and SHA_RE.fullmatch(head), "job has no full head SHA")
    target = head if expected_sha is None else expected_sha
    _need(isinstance(target, str) and SHA_RE.fullmatch(target) and target == head,
          "job head SHA conflicts with expected SHA")
    meta: dict[str, dict] = {}
    for s in job["steps"]:
        if s["name"] in (SEED_STEP, CHECKOUT_STEP):
            _need(s["name"] not in meta, "duplicate checkout step")
            meta[s["name"]] = s
    seed_m, co_m = meta.get(SEED_STEP), meta.get(CHECKOUT_STEP)
    _need(workflow != "nightly" or seed_m is None, "nightly workflow does not seed checkouts")
    if seed_m and seed_m["conclusion"] == "success" and co_m and co_m["conclusion"] == "skipped":
        _need(workflow == "pr" and runner_class == "self-hosted" and SEED_STEP in step_map,
              "seeded checkout on unsupported workflow or runner")
        return _read_seed_checkout(step_map[SEED_STEP], target, repo)
    _need(co_m and co_m["conclusion"] == "success" and CHECKOUT_STEP in step_map, "checkout step did not succeed")
    if seed_m is not None:
        if seed_m["conclusion"] == "success":
            _need(SEED_STEP in step_map, "missing seed step log")
            sbody = [ln for ln in step_map[SEED_STEP].body if not ln.startswith(ECHO)]
            _need(not any(SEED_OUT_RE.match(ln) for ln in sbody) and any(ln.endswith(": checkout as before") for ln in sbody),
                  "conflicting seed and checkout steps")
        else:
            _need(seed_m["conclusion"] == "skipped", "seed step did not succeed or skip")
    return _read_action_checkout(step_map[CHECKOUT_STEP], workflow, target, repo)


def read_tools(job: dict, step_map: dict[str, Step], *, workflow: str, runner_class: str) -> Context:
    """Extract comparable execution context strictly from the job's tools step."""
    step = step_map.get(PR_TOOLS if workflow == "pr" else NIGHTLY_TOOLS)
    _need(step is not None and step.conclusion == "success", "tools step did not succeed")
    _run_env(step)
    os_val = shell_val = ls_val = py_val = ws_py = ws_whl = None
    node_val = node_arch_ver = arch_val = claude_val = claude_cache = ruff_val = sc_val = None
    for line in step.body:
        if line.startswith(ECHO):
            continue
        if (m := OS_LINE_RE.match(line)):
            os_val, shell_val, ls_val = (_same(os_val, m.group(1), "OS"), _same(shell_val, m.group(2), "shell"),
                                         _same(ls_val, m.group(3), "coreutils"))
        elif (m := PY_LINE_RE.match(line)):
            py_val = _same(py_val, "%s: %s; %s" % m.groups()[:3], "Python environment")
            if m.group(4) is not None:
                ws_py = _same(ws_py, m.group(4), "websockets version")
        elif (m := WS_WHL_RE.match(line)):
            ws_whl = _same(ws_whl, m.group(1), "websockets version")
        elif (m := NODE_LINE_RE.match(line)):
            node_val = _same(node_val, m.group(1), "Node version")
        elif (m := NODE_TAR_RE.match(line) or NODE_CACHE_RE.match(line)):
            node_arch_ver, arch_val = _same(node_arch_ver, m.group(1), "Node version"), _same(arch_val, m.group(2), "architecture")
        elif (m := CLAUDE_LINE_RE.match(line)):
            claude_val = _same(claude_val, m.group(1), "Claude CLI version")
        elif (m := CLAUDE_CACHE_RE.match(line)):
            claude_cache = _same(claude_cache, m.group(1), "Claude CLI version")
        elif (m := QTOOLS_LINE_RE.match(line)):
            ruff_val, sc_val = _same(ruff_val, m.group(1), "ruff version"), _same(sc_val, m.group(2), "shellcheck version")
        else:
            for found in ARCH_ANY_RE.findall(line):
                arch_val = _same(arch_val, found, "architecture")
    missing = [k for k, v in (("OS", os_val), ("shell", shell_val), ("coreutils", ls_val), ("architecture", arch_val),
                              ("Node", node_val), ("Node architecture", node_arch_ver), ("Claude CLI", claude_val),
                              ("Python", py_val), ("ruff", ruff_val), ("shellcheck", sc_val)) if not v]
    _need(not missing, "missing tools evidence (%s)" % ", ".join(missing))
    _need(node_arch_ver == node_val, "conflicting Node version")
    _need(claude_cache is None or claude_val.split()[0] == claude_cache, "conflicting Claude CLI version")
    _need(ws_whl is None or ws_whl == ws_py, "conflicting websockets version")
    label_arch = _arch_from_labels(job.get("labels") or [])
    _need(label_arch is None or label_arch == arch_val, "runner labels conflict with log architecture")
    return Context(runner_class, os_val, shell_val, ls_val, arch_val, node_val, claude_val, py_val, ruff_val, sc_val)


def context_diff(a: Context, b: Context) -> tuple[str, ...]:
    """Field names on which two verified Contexts differ (empty when equivalent)."""
    return tuple(f for f in Context._fields if getattr(a, f) != getattr(b, f))


def read_setup(job: dict, text: str, *, run: dict, expected_sha: str | None = None,
               sha256: str | None = None) -> Setup:
    """Verify step boundaries, runner/workflow pair, checkout and tools for one Linux suite or nightly job."""
    _need(isinstance(job, dict) and isinstance(job.get("name"), str), "the job has no name")
    pm, nm = PR_JOB_RE.match(job["name"]), NIGHTLY_JOB_RE.match(job["name"])
    _need(pm or nm, "unrecognised suite job name")
    workflow, suite_id = ("pr", pm.group(1)) if pm else ("nightly", nm.group(1))
    _need(isinstance(run, dict), "job does not match its workflow run")
    rid, jrid = run.get("id"), job.get("run_id")
    ratt, jratt = run.get("run_attempt"), job.get("run_attempt")
    _need(_pos_int(rid) and _pos_int(jrid) and jrid == rid
          and _pos_int(ratt) and _pos_int(jratt) and jratt == ratt
          and isinstance(run.get("head_sha"), str) and job.get("head_sha") == run.get("head_sha"),
          "job does not match its workflow run")
    want_pair = (PR_PATH, "pull_request") if workflow == "pr" else (NIGHTLY_PATH, "schedule")
    _need((run.get("path"), run.get("event")) == want_pair, "unsupported workflow or event")
    rdict = run.get("repository")
    repo = rdict.get("full_name") if isinstance(rdict, dict) else None
    _need(isinstance(repo, str) and bool(repo.strip()) and repo == repo.strip(),
          "workflow run lacks repository")
    step_map = split_steps(job, text)
    runner_class = _runner_class(job, step_map["Set up job"])
    _need((workflow, runner_class) in SAVED_PAIRS, "no saved example for %s %s" % (runner_class, workflow))
    tools_name = PR_TOOLS if workflow == "pr" else NIGHTLY_TOOLS
    suite_name = "the suite" if workflow == "pr" else "nightly " + suite_id
    allowed = ({SEED_STEP, CHECKOUT_STEP} if workflow == "pr" else {CHECKOUT_STEP}) | {tools_name, suite_name}
    _need(all(s.name in allowed for s in step_map.values()
              if s.name not in ("Set up job", "Complete job") and not s.name.startswith("Post ")),
          "unexpected step in job")
    _need(suite_name in step_map, "suite step did not run")
    _need(step_map[suite_name].conclusion == job["conclusion"], "job conclusion conflicts with suite step")
    _run_env(step_map[suite_name])
    checkout = read_checkout(job, step_map, workflow=workflow, runner_class=runner_class,
                             expected_sha=expected_sha, repo=repo)
    _need(checkout.kind == "seed" or (workflow, runner_class) != ("pr", "self-hosted"),
          "no saved example for self-hosted pr on the plain checkout")
    context = read_tools(job, step_map, workflow=workflow, runner_class=runner_class)
    co_num = step_map[SEED_STEP].number if checkout.kind == "seed" else step_map[CHECKOUT_STEP].number
    _need(co_num < step_map[tools_name].number < step_map[suite_name].number, "unexpected setup step order")
    digest = sha256 if sha256 is not None else hashlib.sha256(text.encode("utf-8")).hexdigest()
    return Setup(workflow, suite_id, checkout, context, step_map[suite_name], digest)
