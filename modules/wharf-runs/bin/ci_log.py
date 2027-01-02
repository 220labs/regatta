"""Read a GitHub Actions job's checkout, tools and suite result from its own steps (park-wakes-redo S43, S44), by
docs/park-wakes-redo-2026-12-22/ci-comparison.md. Internal, never a command: S50, S52 and S53 build on it.

Evidence is whole or it is `Unknown`. Every line must carry a monotonic Actions timestamp within its job and step
window; echoed script lines (`ESC[36;1m`) are ignored, and checkout, tool and suite facts are read strictly from their
own verified steps so suite output has no effect on setup. Only runner and workflow combinations saved in S40 are
accepted: hosted PR, self-hosted PR and self-hosted nightly. Any other pair (such as a hosted nightly) raises `Unknown`.
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
import contextlib
from datetime import datetime
import hashlib
import importlib.util
from pathlib import Path
import re
import sys
import threading
from types import ModuleType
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

SUITE_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")
SUITE_SHELL_RE = re.compile(r"^shell: (?:/usr)?/bin/bash -e \{0\}$")
_PR_SUITE_PRELUDE = (
    'if [ "${RUNNER_ENVIRONMENT:-}" = self-hosted ]; then',
    'export HOME="$RUNNER_TEMP/h' 'ome" TMPDIR="$RUNNER_TEMP/tmp" GIT_CONFIG_GLOBAL="$RUNNER_TEMP/h' 'ome/.gitconfig"',
    '[ -f "$H' 'OME/.linux-path" ] || { echo "check-linux: this head\'s linux-tools.sh '
    'predates the self-hosted lane: rebase onto main"; exit 1; }',
    "fi",
    'export PATH="$(cat "$H' 'OME/.linux-path")" LINUX_TOOLS=1',
    'd=.github/ci; [ -f "$d/share.sh" ] || d=.circleci',
)
_NIGHTLY_SUITE_PRELUDE = (
    'if [ "${RUNNER_ENVIRONMENT:-}" = self-hosted ]; then',
    'jh="$RUNNER_TEMP/h' 'ome"   # linux-tools.sh\'s job HOME, its git config inside',
    'export HOME="$jh" TMPDIR="$RUNNER_TEMP/tmp" GIT_CONFIG_GLOBAL="$jh/.gitconfig"',
    "fi",
    'export PATH="$(cat "$H' 'OME/.linux-path")"',
)
SHARE_CALL_RE = re.compile(
    r'^(?P<wrap>rc=0;\s*)?bash\s+(?P<script>"\$d/share\.sh"|\.github/ci/share\.sh)\s+linux\s+'
    r'(?:"(?P<dq>[^"]+)"|\'(?P<sq>[^\']+)\'|(?P<bare>[^\s|;&]+))(?:\s*(?P<cap>\|\|\s*rc=\$\?))?$'
)
EXIT_RC_RE = re.compile(r'^exit\s+(?:"\$rc"|\$rc)$')
METER_IF_RE = re.compile(
    r'^if \[ "\$\{RUNNER_ENVIRONMENT:-\}" = self-hosted \] && \[ -f (?P<script>"\$d/fetch-meter\.sh"|\.github/ci/fetch-meter\.sh) \]; then$'
)
METER_MARK_RE = re.compile(
    r'^bash (?P<script>"\$d/fetch-meter\.sh"|\.github/ci/fetch-meter\.sh) mark suite(?:\s*\|\|\s*true)?$'
)
METER_REPORT_RE = re.compile(
    r'^bash\s+(?P<script>"\$d/fetch-meter\.sh"|\.github/ci/fetch-meter\.sh)\s+report\s+'
    r'(?:"(?P<dq>[^"]+)"|\'(?P<sq>[^\']+)\'|(?P<bare>[^\s|;&]+))(?:\s*\|\|\s*true)?$'
)
WHOLE_MEMBER_SKIP_PREFIXES = (
    "  --   skipped: not in this checkout",
    "  --   skipped: Linux proof pending",
    "  --   skipped: run on Linux",
)
SHARE_RC_RE = re.compile(r"^=== rc=(-?\d{1,5}) (\d+)s$")
ACTIONS_EXIT_RE = re.compile(r"^##\[error\]Process completed with exit code (-?\d+)\.$")
METER_CALL_RE = re.compile(
    r"^  (?:  )?\S.*: (?:0|\d+\.\d+ MB) \((?:downloaded at job time|nothing downloaded: a cache hit, or no fetch)\)$"
)
WHARF_RUNS_CHECK_RE = re.compile(r"^bash modules/wharf-runs/tests/check\.sh(?: --shard [a-z0-9-]+)?$")
LANE_HDR = "== lanes: 1, printed as it runs"
LANE_START_RE = re.compile(r"^== lane 1 of 1: (.+) \(printed as it runs\)$")
LANE_END_RE = re.compile(r"^== lane 1 of 1 — exit (-?\d{1,5}), (\d+) s$")
LANES_DONE_RE = re.compile(r"^== lanes: all ended in (\d+) s$")
FAIL_SUMMARY_HDR = "== failure summary (last 24 entries; full logs above)"
FAIL_SUMMARY_ROW_RE = re.compile(r"^\[([^\]]+)\] ")
PRE_LANE_OK_PREFIXES = ("== C1:", "== lib/core_path.py", "  ok   ", "  --   skipped: no lib/core_path.py")
SLICE_RE = re.compile(r"^\[(\d+)\] (.*)$")   # test_vendor prints each parallel slice's lines behind `[k] `
SLICES_END_RE = re.compile(r"^(?:FAIL \S+: slice\(s\)((?: \d+)+) of \d+ failed \(lines \[k\] above\)"
                           r"|\S+: part \d+ of \d+, \d+ slices, all passed)$")
# bash gave up on the script here: the cases after it never ran, and no line of the suite says so
ABORT_RE = re.compile(r"\bline \d+: .*(?:unbound variable|parameter (?:null or )?not set|bad substitution|syntax error"
                      r"|unexpected EOF|unexpected end of file)")
# a child the shell saw die by a signal, and a script Python could not read: the suite may count one with no FAIL line
KILLED_RE = re.compile(r"\bline \d+: +\d+ (?:Killed|Terminated|Aborted|Hangup|Quit|Alarm clock|Segmentation fault|Bus error"
                       r"|Illegal instruction|Floating point exception|Trace/breakpoint trap|User defined signal)\b")
UNREAD_RE = re.compile(r"^(?:SyntaxError|IndentationError|TabError)\b")
UT_RAN_RE, UT_RESULT_RE = re.compile(r"^Ran \d+ tests? in "), re.compile(r" \.\.\. (?:ok|FAIL|ERROR|skipped\b.*)$")
BARE_EXC_RE = re.compile(r"^Traceback: [\w.]+:?(?: #\d+)?$")   # an exception with no message does not say which crash
# a failure in a suite's own form. `FAILED: …` and a line that only mentions an error are noise passing members print too
OWN_FAIL_RE = re.compile(r"^(?:(?:FAIL|ERROR)(?::\s*|\s+)(?!\()\S|not ok\b|[✗✘✖❌×])")
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

_HOSTED_WORK = "/h" "ome/runner/work"   # hosted Actions workspace root
# a path starts after anything but a character that may be part of a longer path or expansion, or after an escaped
# newline, tab or return, or a one-letter option (`-I/tmp/…`)
_LEAD = r"(?:(?<![\w.~%$*?+/\\)}\]…-])|(?<=\\[ntr])|(?<=[\s'\"`]-[A-Za-z]))"
_PATH_BOUND = r"(?:" + _LEAD + r"|(?<=" + _LEAD + r"file://))"
_DELIMS = r"\s'\"`()\[\]{}<>=!:,;|&#?\\"
_END = r"(?:$|[" + _DELIMS + r"])"
_SEG = r"[^/" + _DELIMS + r"]+"
_TMP_CH = r"[A-Za-z0-9._@+-]"   # what mktemp and tempfile names hold: text joined to a name by anything else is kept
_TMP_SEG = _TMP_CH + r"+"
_FIXED_TEMP = r"(?:h" r"ome|fetch-meter)(?!" + _TMP_CH + r")"   # the job's own folders under _temp, the same every run
_SELF_WORK = (
    r"(?!(?:" + re.escape(_HOSTED_WORK) + r"|/var/tmp|/tmp|/__w|/work)(?:/|" + _END + r"))"
    r"(?:/(?!_work(?:/|" + _END + r"))[A-Za-z0-9._@-]+)*/_work"
)
_WORK_ROOTS = r"(?:" + re.escape(_HOSTED_WORK) + r"|" + _SELF_WORK + r"|/__w|/work)"
_TEMP_VAR_PAT = (
    r"(?P<tv>" + _PATH_BOUND + r"(?:" + _WORK_ROOTS + r"/_temp(?:/tmp/" + _TMP_SEG
    + r"|/(?!tmp(?!" + _TMP_CH + r")|" + _FIXED_TEMP + r")" + _TMP_SEG + r")|(?:/var/tmp|/tmp)/" + _TMP_SEG + r"))"
)
_TEMP_ROOT_PAT = (r"(?P<tr>" + _PATH_BOUND + _WORK_ROOTS + r"/_temp(?:/tmp)?(?=/(?=" + _END + r"|" + _FIXED_TEMP + r")|"
                  + _END + r"))")
_ANY_WS_PAT = (
    r"(?P<ws>" + _PATH_BOUND + _WORK_ROOTS
    + r"/(?P<r>(?!_temp(?:/|" + _END + r")|_actions(?:/|" + _END + r")|_tool(?:/|" + _END + r"))"
    + _SEG + r")/(?P=r)(?=/|" + _END + r"))"
)
_CI_NORM_ANY_RE = re.compile(_TEMP_VAR_PAT + "|" + _TEMP_ROOT_PAT + "|" + _ANY_WS_PAT)
_CHECK_COMPARE = None
_CHECK_COMPARE_LOCK = threading.Lock()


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


class MemberResult(NamedTuple):
    name: str
    rc: int
    fails: dict[str, int]     # normalized failing case counts (empty when rc == 0)
    oks: frozenset[str]       # normalized passing case labels
    diagnostics: tuple[tuple[str, tuple[str, ...]], ...] = ()   # failing case key + raw local detail span; never exported
    diagnostic_tails: tuple[tuple[str, ...], ...] = ()   # per failing member/slice: every row past the last ok before its first failure
    unittest_diagnostics: tuple[tuple[str, tuple[str, ...]], ...] = ()   # occurrence + block; empty block means unread


class SuiteResult(NamedTuple):
    setup: Setup
    command: str                        # exact command from outer `=== <cmd>`
    rc: int                             # outer `=== rc=<N> <S>s` exit code (0 <= rc < 126)
    laned: bool                         # True for one-lane shard runner, False for direct suite
    members: tuple[MemberResult, ...]   # declared members in run order (or (suite_id,) for direct)
    fails: dict[tuple[str, str], int]   # {(member, case): count} across failing members
    oks: frozenset[tuple[str, str]]     # {(member, case)} across all members
    sha256: str                         # raw log digest (same as setup.sha256)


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


def _check_compare() -> ModuleType:
    global _CHECK_COMPARE
    if _CHECK_COMPARE is not None:
        return _CHECK_COMPARE
    with _CHECK_COMPARE_LOCK:
        if _CHECK_COMPARE is None:
            loaded = sys.modules.get("check_compare")
            if loaded is not None and hasattr(loaded, "cases"):
                _CHECK_COMPARE = loaded
            else:
                path = Path(__file__).resolve().parent / "check_compare.py"
                spec = importlib.util.spec_from_file_location("_ci_log_check_compare", str(path))
                _need(spec is not None and spec.loader is not None, "check_compare helper could not be loaded")
                try:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)  # type: ignore[union-attr]  # cq: path-load standalone reader loads sibling check_compare without core
                except (OSError, ImportError, SyntaxError, ValueError):
                    raise Unknown("check_compare helper could not be loaded") from None
                _CHECK_COMPARE = mod
    return _CHECK_COMPARE


def ci_normalizer(repo: str | None = None, *, spaces: bool = True) -> Callable[[str], str]:
    """Normalize CI log case text: strip ANSI, replace temp variable parts before checkout roots, collapse spaces.
    spaces=False keeps whitespace as printed: a diagnostic's values may differ in nothing else."""
    if repo:
        name = repo.rsplit("/", 1)[-1]
        ws_pat = (r"(?P<ws>" + _PATH_BOUND + _WORK_ROOTS + r"/" + re.escape(name) + r"/" + re.escape(name)
                  + r"(?=/|" + _END + r"))")
        pat = re.compile(_TEMP_VAR_PAT + "|" + _TEMP_ROOT_PAT + "|" + ws_pat)
    else:
        pat = _CI_NORM_ANY_RE

    def _sub(m: re.Match[str]) -> str:
        return "<tmp>/*" if m.group("tv") else "<tmp>" if m.group("tr") else "<checkout>"

    def norm(text: str) -> str:
        text = pat.sub(_sub, ANSI_RE.sub("", text))
        return " ".join(text.split()) if spaces else text
    return norm


def _suite_arg(m: re.Match[str], env: dict[str, str]) -> str:
    if m.group("sq") is not None:
        arg = m.group("sq")
    else:
        raw = m.group("dq") if m.group("dq") is not None else m.group("bare")
        assert raw is not None
        if raw == "$ID":
            _need("ID" in env, "suite step lacks ID environment variable")
            arg = env["ID"]
        else:
            arg = raw
    _need(SUITE_ID_RE.fullmatch(arg), "unexpected share.sh suite id")
    return arg


def _check_wrapped_tail(tail: list[str], setup: Setup, env: dict[str, str]) -> bool:
    _need(bool(tail) and EXIT_RC_RE.match(tail[-1]), "suite step does not propagate share.sh exit code")
    mid = tail[:-1]
    if not mid:
        return False
    _need(len(mid) == 4 and mid[3] == "fi", "unexpected command after share.sh in suite step")
    m_if, m_mk, m_rp = METER_IF_RE.match(mid[0]), METER_MARK_RE.match(mid[1]), METER_REPORT_RE.match(mid[2])
    _need(m_if and m_mk and m_rp, "unexpected command after share.sh in suite step")
    assert m_if is not None and m_mk is not None and m_rp is not None
    want_meter = '"$d/fetch-meter.sh"' if setup.workflow == "pr" else ".github/ci/fetch-meter.sh"
    _need(m_if.group("script") == want_meter and m_mk.group("script") == want_meter
          and m_rp.group("script") == want_meter, "unexpected command after share.sh in suite step")
    _need(_suite_arg(m_rp, env) == setup.suite_id, "fetch-meter report names another suite id")
    return True


def _verify_suite_header(setup: Setup) -> bool:
    hdr = setup.suite_step.header
    env = _run_env(setup.suite_step)
    shells = [i for i, line in enumerate(hdr[1:], 1) if not line.startswith(ECHO) and SHELL_HDR_RE.match(line)]
    _need(len(shells) == 1, "missing or ambiguous shell header")
    _need(SUITE_SHELL_RE.fullmatch(hdr[shells[0]]), "unexpected shell in suite step")
    if setup.workflow == "nightly":
        _need("ID" in env, "nightly suite step lacks ID environment variable")
        _need(env["ID"] == setup.suite_id, "suite step ID conflicts with job name")
        _need(set(env) == {"ID"}, "unexpected env in suite step")
    else:
        _need(not env, "unexpected env in suite step")
    script = []
    for raw in hdr[1:shells[0]]:
        _need(raw.startswith(ECHO) and raw.endswith("\x1b[0m"), "unexpected line in suite step header")
        line = raw[len(ECHO):-4].strip()
        if line and not line.startswith("#"):
            script.append(line)
    calls = [(i, m) for i, ln in enumerate(script) if (m := SHARE_CALL_RE.match(ln))]
    _need(len(calls) == 1,
          "ambiguous share.sh command in suite step" if len(calls) > 1 else "unexpected share.sh command in suite step")
    call_idx, m = calls[0]
    prelude = _PR_SUITE_PRELUDE if setup.workflow == "pr" else _NIGHTLY_SUITE_PRELUDE
    want_script = '"$d/share.sh"' if setup.workflow == "pr" else ".github/ci/share.sh"
    _need(tuple(script[:call_idx]) == prelude, "unexpected prelude before share.sh in suite step")
    wrapped, capped = m.group("wrap") is not None, m.group("cap") is not None
    _need(wrapped == capped, "suite step lacks exact share.sh command")
    _need(m.group("script") == want_script, "unexpected share.sh command in suite step")
    _need(_suite_arg(m, env) == setup.suite_id, "suite step command names another suite id")
    if wrapped:
        return _check_wrapped_tail(script[call_idx + 1:], setup, env)
    _need(call_idx == len(script) - 1, "unexpected command after share.sh in suite step")
    return False


def _valid_outer_tail(tail: tuple[str, ...], rc: int, suite_id: str, allow_meter: bool) -> bool:
    if rc == 0:
        meter = tail
    else:
        if not tail or tail[-1] != "##[error]Process completed with exit code %d." % rc:
            return False
        meter = tail[:-1]
    if any(ACTIONS_EXIT_RE.match(ln) or SHARE_RC_RE.match(ln) for ln in meter):
        return False
    if not meter:
        return True
    if not allow_meter:
        return False
    sid = re.escape(suite_id)
    if len(meter) == 1 and re.fullmatch(r"fetch-meter: %s — no reading \(.*\)" % sid, meter[0]):
        return True
    if not re.fullmatch(r"fetch-meter: %s — .*; (?:0|\d+\.\d+ MB) up" % sid, meter[0]):
        return False
    j = 1
    while j < len(meter) and METER_CALL_RE.match(meter[j]):
        j += 1
    if j >= len(meter):
        return False
    sm = re.fullmatch(r"fetch-meter: id=%s(?: [a-z]+=-?\d+)* up=-?\d+ flags=(\d+)" % sid, meter[j])
    if not sm:
        return False
    warns = meter[j + 1:]
    return len(warns) == int(sm.group(1)) and all(w.startswith("##[warning]") for w in warns)


def _rows_by_slice(lines: tuple[str, ...]) -> tuple[list[list[str]], list[list[str]]]:
    """A member's rows in parts, each read apart so none runs on into the next: its own, then each parallel slice's
    without the `[k] ` prefix. Then the failed slices' parts. The closing line is left out: it holds the slice count."""
    rows = [ANSI_RE.sub("", ln) for ln in "\n".join(lines).splitlines()]
    ends = [m for ln in rows if (m := SLICES_END_RE.match(ln.strip()))]
    if not ends:
        return [rows], []
    _need(len(ends) == 1, "ambiguous slice framing")
    plain: list[str] = []
    slices: dict[str, list[str]] = {}
    for ln in rows:
        m = SLICE_RE.match(ln)
        if m:
            slices.setdefault(m.group(1), []).append(m.group(2))
        elif not SLICES_END_RE.match(ln.strip()):
            plain.append(ln)
    return [plain, *slices.values()], [slices.get(k, []) for k in (ends[0].group(1) or "").split()]


def _explains(rows: list[str]) -> bool:
    return any(s == _check_compare().TRACEBACK or OWN_FAIL_RE.match(s) for s in (ln.strip() for ln in rows))


def _in_traceback(rows: list[str], at: int) -> bool:
    """Whether row `at` is a traceback's exception line: only indented rows stand between the two."""
    while at and rows[at - 1][:1].isspace():
        at -= 1
        if rows[at].strip() == _check_compare().TRACEBACK:
            return True
    return bool(at) and rows[at - 1] == _check_compare().TRACEBACK


def _finished(rows: list[str]) -> bool:
    """Whether a failed slice reached its end: unittest's closing total, or a crash whose exception is its last word."""
    said = [ln for ln in rows if ln.strip()]
    for i in range(len(said) - 1, 0, -1):
        if UT_RESULT_RE.search(said[i]):
            break
        if said[i].startswith("FAILED (") and UT_RAN_RE.match(said[i - 1]):
            return True
    return bool(said) and not said[-1][:1].isspace() and _in_traceback(said, len(said) - 1)


def _unittest_spans(rows: list[str], headers: list[tuple[str, int]]):
    """Keep each unittest block through its closing rule, excluding the elapsed-time total. Never guess a boundary.
    Past the last header several totals may follow (later programs that passed, or a message that prints one): the
    block runs to the last of them, so no text between is dropped. The comparison levels the totals' times."""
    out = []
    for n, (key, start) in enumerate(headers):
        stop = headers[n + 1][1] if n + 1 < len(headers) else len(rows)
        ends = [i for i in range(start + 2, stop - 1) if
                re.fullmatch(r"-{10,}", rows[i]) and UT_RAN_RE.match(rows[i + 1])]
        if stop < len(rows):
            # A summary before another header may be inside a multiline exception message. Cutting there
            # would lose the text before that header; even a following rule cannot disambiguate it.
            # Keep the rule too: it may itself be a continuation of the preceding exception message.
            ends = [stop] if not ends and re.fullmatch(r"={10,}", rows[stop - 1]) else []
        out.append((key, tuple(rows[start:ends[-1]]) if ends else ()))
    return out


def _diagnostic_spans(parts: list[tuple[list[str], list[tuple[str, int, str | None]], set[str]]]):
    """Keep occurrence-keyed spans and uncut tails: an apparent case may be a multiline value's continuation."""
    out, tails, unittests = [], [], []
    for rows, cases, oks in parts:
        headers = [(key, start) for key, start, detail in cases if detail is not None
                   and rows[start].strip().startswith(("FAIL:", "ERROR:"))
                   and _check_compare().unittest_header(rows[start].strip(), rows, start + 1)]
        unittests.extend(_unittest_spans(rows, headers))
        unit_starts = {start for _, start in headers}
        for n, (key, start, detail) in enumerate(cases):
            mark = _check_compare().DETAIL.search(detail) if detail is not None else None
            if mark is not None and start not in unit_starts:
                end = cases[n + 1][1] if n + 1 < len(cases) else len(rows)
                out.append((key, (detail[mark.start() + 2:], *rows[start + 1:end])))
        failed = next((start for key, start, _ in cases if key not in oks), None)
        if failed is not None:
            # A command's own words stand above the line that judges it, a diff or a dump below it, and values are
            # printed verbatim: no row past the last passing case before the first failure is provably apart from it.
            # Store the remainder once, rather than a suffix per assertion (quadratic in the log's size).
            tails.append(tuple(rows[max((s + 1 for key, s, _ in cases if key in oks and s < failed), default=0):]))
    return tuple(out), tuple(tails), tuple(unittests)


def _eval_member(name: str, rc: int, lines: tuple[str, ...], norm: Callable[[str], str],
                 *, laned: bool = False) -> MemberResult:
    if laned:
        _need(not any(ln.startswith(WHOLE_MEMBER_SKIP_PREFIXES) for ln in lines), "skipped member in lane")
    _need(0 <= rc < 126, "member exited with non-comparable status")
    parts, failed = _rows_by_slice(lines)
    fails: dict[str, int] = {}
    oks: set[str] = set()
    diagnostic_parts = []
    whole = True
    for part in parts:
        seen = []
        part_fails, part_oks, probs = _check_compare().cases(
            "\n".join(part), norm=norm, on_case=(lambda *row: seen.append(row)) if rc else None)
        diagnostic_parts.append((part, seen, part_oks))
        for key, count in part_fails.items():
            fails[key] = fails.get(key, 0) + count
        oks |= part_oks
        whole = whole and not probs
    if rc == 0:
        _need(bool(oks), "passing member has no passing cases")
        return MemberResult(name, 0, {}, frozenset(oks))
    _need(whole, "unaccounted failure or malformed traceback in failing member")
    _need(bool(fails), "failing member has no parsed failure cases")
    _need(all(_explains(part) for part in (failed or parts)), "failing member does not explain its exit")
    _need(all(_finished(part) for part in failed), "failed slice was cut off")
    for part in parts:
        _need(not any(ABORT_RE.search(ln) for ln in part), "failing member stopped at a shell error")
        _need(not any(KILLED_RE.search(ln) or (UNREAD_RE.match(ln) and not _in_traceback(part, i))
                      for i, ln in enumerate(part)), "failing member has a child that died without a case")
    _need(not any(BARE_EXC_RE.match(key) for key in fails), "failing member has an exception with no message")
    return MemberResult(name, rc, fails, frozenset(oks), *_diagnostic_spans(diagnostic_parts))


def _partition_members(lane_lines: tuple[str, ...], declared: tuple[str, ...]) -> list[tuple[str, int, tuple[str, ...]]]:
    k, n = len(declared), len(lane_lines)
    _need(n >= 2 * k and lane_lines[0] == "== " + declared[0], "incomplete or missing member output")
    exit_res = [re.compile(r"^  \(%s: (\d+) s, exit (-?\d{1,5})\)$" % re.escape(m)) for m in declared]
    last_m = exit_res[-1].match(lane_lines[-1])
    _need(last_m, "incomplete or missing member output")
    last_rc = int(last_m.group(2))
    if k == 1:
        _need(not any(exit_res[0].match(ln) for ln in lane_lines[1:-1]), "ambiguous member framing")
        return [(declared[0], last_rc, lane_lines[1:-1])]
    cands: list[list[tuple[int, int]]] = []
    for j in range(k - 1):
        nxt_hdr = "== " + declared[j + 1]
        cands.append([(i, int(m.group(2))) for i in range(1, n - 1)
                      if (m := exit_res[j].match(lane_lines[i])) and lane_lines[i + 1] == nxt_hdr])
        _need(cands[-1], "incomplete or skipped member in lane")
    counts: dict[int, int] = {i: 1 for i, _ in cands[0] if i + 2 * (k - 1) <= n - 1}
    paths: dict[int, list[tuple[int, int]]] = {i: [(i, rc)] for i, rc in cands[0] if i in counts}
    for j in range(1, k - 1):
        nc: dict[int, int] = {}
        np: dict[int, list[tuple[int, int]]] = {}
        max_i = n - 1 - 2 * (k - 1 - j)
        for idx, rc in cands[j]:
            if idx > max_i:
                continue
            for prev_i, cnt in counts.items():
                if prev_i + 2 <= idx:
                    nc[idx] = min(2, nc.get(idx, 0) + cnt)
                    if idx not in np:
                        np[idx] = paths[prev_i] + [(idx, rc)]
        counts, paths = nc, np
        _need(counts, "incomplete or skipped member in lane")
    total = min(2, sum(counts.values()))
    _need(total > 0, "incomplete or skipped member in lane")
    _need(total == 1, "ambiguous member framing")
    chosen = next(iter(paths.values()))
    out: list[tuple[str, int, tuple[str, ...]]] = []
    start = 0
    for j, (exit_i, m_rc) in enumerate(chosen):
        body = lane_lines[start + 1:exit_i]
        _need(not any(exit_res[j].match(ln) for ln in body), "ambiguous member framing")
        out.append((declared[j], m_rc, body))
        start = exit_i + 1
    tail_body = lane_lines[start + 1:n - 1]
    _need(not any(exit_res[-1].match(ln) for ln in tail_body), "ambiguous member framing")
    out.append((declared[-1], last_rc, tail_body))
    return out


def _parse_lane(inner: tuple[str, ...], rc: int, expected_members: Sequence[str] | None,
                norm: Callable[[str], str]) -> tuple[MemberResult, ...]:
    hdr_i = next((i for i in range(len(inner) - 1) if inner[i] == LANE_HDR and LANE_START_RE.match(inner[i + 1])), None)
    _need(hdr_i is not None, "missing one-lane suite header")
    for line in inner[:hdr_i]:
        if line and not line.startswith(PRE_LANE_OK_PREFIXES):
            raise Unknown("unexpected pre-lane output")
    sm = LANE_START_RE.match(inner[hdr_i + 1])
    assert sm is not None
    declared = tuple(sm.group(1).split())
    _need(declared and len(set(declared)) == len(declared), "invalid lane member list")
    if expected_members is not None:
        _need(declared == tuple(expected_members), "lane members conflict with expected shard")
    if rc == 0:
        _need(len(inner) >= hdr_i + 4 and LANES_DONE_RE.match(inner[-1]), "missing lane end marker")
        em = LANE_END_RE.match(inner[-2])
        _need(em, "missing lane end marker")
        lane_end, lane_rc = len(inner) - 2, int(em.group(1))
    else:
        footers = []
        for s_i in range(hdr_i + 4, len(inner)):
            if inner[s_i] != FAIL_SUMMARY_HDR or not LANES_DONE_RE.match(inner[s_i - 1]):
                continue
            em = LANE_END_RE.match(inner[s_i - 2])
            if not em:
                continue
            summary = inner[s_i + 1:]
            if all((rm := FAIL_SUMMARY_ROW_RE.match(ln)) and rm.group(1) in declared for ln in summary):
                footers.append((s_i - 2, int(em.group(1))))
        _need(len(footers) == 1, "missing or ambiguous lane failure footer")
        lane_end, lane_rc = footers[0]
    _need(lane_rc == rc, "lane exit conflicts with suite exit")
    parts = _partition_members(inner[hdr_i + 2:lane_end], declared)
    members = tuple(_eval_member(name, m_rc, m_lines, norm, laned=True) for name, m_rc, m_lines in parts)
    _need(any(m.rc != 0 for m in members) == (lane_rc != 0), "member exits conflict with lane exit")
    return members


def read_suite_step(setup: Setup, *, expected_cmd: str | None = None,
                    expected_members: Sequence[str] | None = None, repo: str | None = None) -> SuiteResult:
    """Parse and verify the suite command, lane/member exits and normalized cases from a verified Setup."""
    has_meter = _verify_suite_header(setup)
    body = setup.suite_step.body
    _need(len(body) >= 2 and body[0].startswith("=== ") and body[0][4:] and body[0][4:] == body[0][4:].strip(),
          "missing share.sh command header")
    cmd = body[0][4:]
    if expected_cmd is not None:
        _need(cmd == expected_cmd, "suite command conflicts with expected command")
    allow_meter = has_meter and setup.context.runner_class == "self-hosted"
    rc_hits = [(i, int(m.group(1))) for i in range(1, len(body))
               if (m := SHARE_RC_RE.match(body[i]))
               and _valid_outer_tail(body[i + 1:], int(m.group(1)), setup.suite_id, allow_meter)]
    _need(len(rc_hits) == 1, "missing or ambiguous outer share.sh exit")
    end_idx, rc = rc_hits[0]
    _need(0 <= rc < 126, "suite exited with non-comparable status")
    _need((rc == 0) == (setup.suite_step.conclusion == "success"), "suite exit conflicts with step conclusion")
    inner = body[1:end_idx]
    norm = ci_normalizer(repo)
    laned = bool(WHARF_RUNS_CHECK_RE.match(cmd)) or expected_members is not None
    if laned:
        members = _parse_lane(inner, rc, expected_members, norm)
    else:
        members = (_eval_member(setup.suite_id, rc, inner, norm),)
    fails = {(m.name, k): v for m in members for k, v in m.fails.items()}
    oks = frozenset((m.name, k) for m in members for k in m.oks)
    return SuiteResult(setup, cmd, rc, laned, members, fails, oks, setup.sha256)


def read_suite(job: dict, text: str, *, run: dict, expected_sha: str | None = None,
               expected_cmd: str | None = None, expected_members: Sequence[str] | None = None,
               sha256: str | None = None) -> SuiteResult:
    """Verify setup and read the suite result from one Linux suite or nightly job log."""
    setup = read_setup(job, text, run=run, expected_sha=expected_sha, sha256=sha256)
    return read_suite_step(setup, expected_cmd=expected_cmd, expected_members=expected_members,
                           repo=run["repository"]["full_name"])
