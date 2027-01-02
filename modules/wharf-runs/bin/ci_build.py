"""Validate a build's frozen CI summary (S48), red context (S49) and complete PR attempt (S50) (park-wakes-redo).

Internal, never a command: S52 builds on it. `read_summary`/`validate_summary` (S48) reads S19's frozen check
output through `check_compare.Run.read`, reconciles its commands and coverage with the committed check lines at A and O,
requires every local input's recorded passing exit, TSV row and log, and refuses partial, skipped, cached, unrun,
missing or contradictory evidence. A contract command CI never covers and check does not run here is named in `unrun`,
never counted as passed: the caller judges it. `resolve_red_context` (S49) joins a validated summary and its frozen
`.check-ci.json` to O's branch protection and live GitHub Actions state via `ci_actions.Actions`, proving a genuine
successful `check` job (including its executed step, never a carried or round surrogate), resolving Linux aliases under
`check_ci`'s round rules, cross-checking every supplied capture, summary link, status target and attempt, and resolving
each failing `suite (<id>)` child independently from the aggregate. `validate_pr_attempt` (S50) proves the latest whole
attempt, its trigger and gather, and every suite's setup and audited workflow. Local refusals in `check_compare` and
`main_red.stands` remain untouched.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
import copy
from dataclasses import dataclass, replace
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
from types import MappingProxyType

import check_compare as cc
import ci_actions as ca
import ci_log as cl
import ci_profile as cp

try:
    import yaml
except ImportError:
    yaml = None

# Mirrors check_ci.LOCAL_COMMANDS: the explicit private-input commands check_ci runs beside CI.
LOCAL_COMMANDS = (
    "python3 modules/helloworld/bin/helloworld check . --ref HEAD",
    "python3 modules/regatta/tests/overlay_refs.py .",
    "python3 modules/lighthouse/libexec/private_names.py .",
    "python3 scripts/private_words.py",
)
LOCAL_SET = frozenset(LOCAL_COMMANDS)
ROUND_CTX = "check-linux: round"
MAC_ROUND_CTX = "check (round)"
LINUX_CTX = "ci/circleci: check-linux"
ROUND_CTXS = {LINUX_CTX: ROUND_CTX, "check": MAC_ROUND_CTX}
LINUX_CTX_ALIASES = (LINUX_CTX, "check-linux", ROUND_CTX)
LINUX_UNFILLED = "suite (${{ matrix.id }})"   # the name GitHub shows for a matrix job skipped before it had an id
LINUX_NOOP_JOBS = frozenset({"trigger", LINUX_UNFILLED, "gather", "supersede"})
SUITE_JOB_RE = re.compile(r"^suite \(([a-z0-9][a-z0-9-]*)\)$", re.ASCII)
RUN_KEY_RE = re.compile(r"^([1-9]\d{0,18}):([1-9]\d{0,18})$", re.ASCII)
CHECK_EXECUTED_STEPS = frozenset({"check, the macOS share", "check, the scoped whole line", "check"})
CARRIED_CHECK_STEP = "the previous head's green, carried"
CARRIED_CHECK_NAME = "check (carried)"
CARRIED_DESC_TOKENS = ("carried from ", "waits on run ", "the run it waited on", CARRIED_CHECK_STEP)
GITHUB_ACTIONS_APP = "github-actions"
CHECK_STATUSES = frozenset({"queued", "in_progress", "completed", "waiting", "requested", "pending"})
CHECK_BUCKETS = {
    "success": "pass", "failure": "fail", "error": "fail", "timed_out": "fail", "action_required": "fail",
    "cancelled": "cancel", "neutral": "skipping", "skipped": "skipping", "stale": "pending",
}
STATUS_BUCKETS = {"success": "pass", "failure": "fail", "error": "fail", "pending": "pending"}
OBS_BUCKETS = frozenset({"pass", "fail", "cancel", "skipping", "pending"})
GREEN_CONCLUSIONS = frozenset({"success", "skipped", "neutral"})
REQUIRED_FILES = frozenset({"summary", cc.RUN_META, cc.ROWS})
RESERVED_LOGS = frozenset({"summary", cc.RUN_META, cc.ROWS, ".check-ci.json"})
CI_DIAG_RE = re.compile(r"^ci-\d+\.(?:log|failures)$", re.ASCII)
TSV_RC_RE = re.compile(r"^-?\d{1,9}$", re.ASCII)
SUMMARY_RC_RE = re.compile(r"^\d{2}:\d{2} rc=(-?\d{1,9}) \d{1,9}s (.*)$", re.ASCII)
ASSIGN_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?$", re.ASCII)
SHELL_KEYWORDS = frozenset({
    "if", "then", "else", "elif", "fi", "for", "while", "until", "select",
    "do", "done", "case", "esac", "in", "function", "!", "time", "{", "}", "[[", "]]",
    "coproc",
    "exit", "return", "exec", "eval", "source", ".", ":", "break", "continue",
    "trap", "set", "shopt", "shift", "command", "builtin",
    "export", "unset", "readonly", "declare", "typeset", "local",
    "alias", "unalias", "enable", "logout",
    "hash", "printf", "cd", "pushd", "popd", "dirs",
    "read", "mapfile", "readarray", "getopts", "let",
    "umask", "ulimit", "bind", "times", "fc", "history",
    "complete", "compgen", "compopt", "caller",
    "bg", "fg", "jobs", "disown", "kill", "suspend", "wait",
})
SHELL_META = frozenset("#;|&()`$<>{}\r\n\x00")
RAW_CHECK_STEP_RE = re.compile(r"^\s*- name: check\s*$")

SESSION_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$", re.ASCII)
QUEUE_RE = re.compile(r"^[^\s:]+:\S+$")
HEX32_RE = re.compile(r"^[0-9a-f]{32}$", re.ASCII)
CHECK_LINE_RE = re.compile(r"^- check: *`([^`]+)`")
GUARDED_RE = re.compile(r"^\{ \[ ! -([fd]) ([A-Za-z0-9_./-]+) \] \|\| (.+); \}$")
FAILED_CI_RE = re.compile(r"^FAILED (\d{1,9})/(\d{1,9}) CI checks passed$", re.ASCII)
FAILED_ALL_RE = re.compile(r"^FAILED (\d{1,9})/(\d{1,9}) checks passed; (\d{1,9})/(\d{1,9}) CI checks passed$", re.ASCII)
ACTIONS_LINK_RE = re.compile(
    r"^https://github\.com/([A-Za-z0-9][A-Za-z0-9-]{0,38}/(?!\.{1,2}/)[A-Za-z0-9._-]{1,100})"
    r"/actions/runs/([1-9]\d{0,18})(?:/job/([1-9]\d{0,18}))?(?:[?#]\S*)?$",
    re.ASCII,
)
REFUSED_PREFIXES = ("SKIP ", "PASSED ", "ABSENT ", "UNRUN ", "PENDING ", "INTERRUPTED", "REFUSED", "check: local ")


class Unknown(Exception):
    """Unproved, incomplete or contradictory check summary. Its text is a safe fixed reason."""


class LocalFailure(Unknown):
    """Complete, valid CI capture where a local input exited nonzero on the branch."""


@dataclass(frozen=True)
class LocalVerdict:
    command: str
    rc: int
    log: str
    log_path: Path
    log_sha256: str


@dataclass(frozen=True)
class SummaryTarget:
    name: str
    detail: str
    link: str | None
    slug: str | None
    run_id: int | None
    job_id: int | None


@dataclass(frozen=True)
class BuildSummary:
    capture_id: str
    tested: str
    base: str
    observed_main: str
    failed_at: float
    ci_failed_at: str | None
    session: str
    branch: str
    queue: str
    job_id: str
    lease_n: int
    worktree: str
    host: str
    check_host: str
    mode: str
    pointer_id: str
    pointer_out: str
    run_out: Path
    commands: tuple[str, ...]
    ci_covered: tuple[str, ...]
    unrun: tuple[str, ...]   # contract commands neither CI nor a local input judged: S52 decides, never a pass
    local_verdicts: tuple[LocalVerdict, ...]
    ci_passed_contexts: tuple[str, ...]
    targets: tuple[SummaryTarget, ...]
    ci_passed_count: int
    ci_total_count: int
    end_line: str
    ci_mode: str | None
    ci_observation: Mapping[str, object] | None
    capture: Mapping[str, object]


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def _pos_num(v: object) -> bool:
    if type(v) not in (int, float):
        return False
    try:
        f = float(v)
    except OverflowError:
        return False
    return math.isfinite(f) and f > 0


def _valid_utc_stamp(v: object) -> bool:
    try:
        cp._utc_epoch(v)
    except cp.Unknown:
        return False
    return True


def _nonempty_str(v: object) -> bool:
    return isinstance(v, str) and bool(v) and "\x00" not in v


def _is_ancestor(repo: cp.GitRepo, older: str, newer: str) -> bool:
    return repo._git("merge-base", "--is-ancestor", older, newer, none_on=1) is not None


def _ls_entry(repo: cp.GitRepo, rev: str, path: str) -> tuple[str, str] | None:
    """(mode, oid) for PATH at REV, or None when absent; raises Unknown on non-blobs."""
    raw = repo._git("ls-tree", "--full-tree", "-z", rev, "--", path)
    parts = [p for p in raw.split(b"\x00") if p]
    if not parts:
        return None
    if len(parts) != 1 or b"\t" not in parts[0]:
        raise Unknown("Git tree entry did not read")
    meta, raw_path = parts[0].split(b"\t", 1)
    try:
        fields, got = meta.decode("ascii", "strict").split(" "), raw_path.decode("utf-8", "strict")
    except UnicodeDecodeError:
        raise Unknown("Git tree entry did not decode") from None
    if len(fields) != 3 or fields[1] != "blob" or got != path or not cp.SHA40_RE.fullmatch(fields[2]):
        raise Unknown("contract path is not a blob")
    return fields[0], fields[2]


def _read_contract_file(repo: cp.GitRepo, rev: str, path: str) -> str:
    """Read PATH at REV, following a single in-tree relative symlink as bin/check does."""
    entry = _ls_entry(repo, rev, path)
    if entry is None:
        raise Unknown("AGENTS.md is missing at %s" % rev[:12])
    mode, oid = entry
    if mode == "120000":
        try:
            target = repo._git("cat-file", "blob", oid).decode("utf-8", "strict")
        except UnicodeDecodeError:
            raise Unknown("AGENTS.md symlink target did not decode") from None
        if (not target or "\x00" in target or target != target.strip()
                or target.startswith("/") or ".." in target.split("/")):
            raise Unknown("AGENTS.md links outside the tree")
        norm = os.path.normpath(os.path.join(os.path.dirname(path), target))
        if norm in ("", ".") or norm == ".." or norm.startswith("../") or "\x00" in norm:
            raise Unknown("AGENTS.md links outside the tree")
        _, raw = repo.read(rev, norm)
    elif mode in cp.VALID_MODES:
        raw = repo._git("cat-file", "blob", oid)
    else:
        raise Unknown("AGENTS.md has an invalid mode")
    try:
        return raw.decode("utf-8", "strict")
    except UnicodeDecodeError:
        raise Unknown("AGENTS.md did not decode as UTF-8") from None


def _contract_at(repo: cp.GitRepo, rev: str) -> tuple[str, ...]:
    """The `- check:` command list from AGENTS.md at REV."""
    text = _read_contract_file(repo, rev, "AGENTS.md")
    raw = next((ln for ln in text.splitlines() if ln.startswith("- check:")), None)
    if raw is None:
        raise Unknown("no `- check:` line in AGENTS.md")
    m = CHECK_LINE_RE.match(raw)
    if not m:
        raise Unknown("`- check:` is not a command line")
    cmds = tuple(c.strip() for c in m.group(1).split(" && ") if c.strip())
    if not cmds or any(any(ch in c for ch in "\r\n\t\x00") for c in cmds) or len(set(cmds)) != len(cmds):
        raise Unknown("check contract commands are empty or malformed")
    return cmds


def _ends_unescaped_backslash(text: str) -> bool:
    n = 0
    for ch in reversed(text):
        if ch == "\\":
            n += 1
        else:
            break
    return (n % 2) == 1


def _check_single_line_quotes(line: str) -> None:
    """Reject multiline quotes, double-quoted expansions or dangling escapes within one line of a check.yml run block."""
    quote: str | None = None
    i = 0
    while i < len(line):
        ch = line[i]
        if quote == "'":
            if ch == "'":
                quote = None
        elif quote == '"':
            if ch == "\\":
                if i + 1 >= len(line):
                    raise Unknown("check.yml check step has unclosed quote or escape")
                i += 2
                continue
            if ch in ("$", "`"):
                raise Unknown("check.yml check step contains unsupported shell expansion")
            if ch == '"':
                quote = None
        elif ch == "\\":
            if i + 1 < len(line):
                i += 2
                continue
            break
        elif ch in "'\"":
            quote = ch
        i += 1
    if quote is not None:
        raise Unknown("check.yml check step has multiline or unclosed quote")


def _join_yml_lines(run_val: str) -> str:
    """Join a check.yml run script only across valid backslash or `&&` continuations."""
    if any(ch in run_val for ch in ("\x00", "\r", "\v", "\f", "\u2028", "\u2029")):
        raise Unknown("check.yml check step contains invalid line characters")
    raw_lines = run_val[:-1].split("\n") if run_val.endswith("\n") else run_val.split("\n")
    parts: list[str] = []
    pending_bs = False
    pending_and = False
    for raw in raw_lines:
        stripped = raw.strip(" \t")
        if not stripped or stripped.startswith("#"):
            if pending_bs:
                raise Unknown("check.yml check step has backslash continuation before blank or comment line")
            continue
        cont_bs = _ends_unescaped_backslash(raw)
        if not cont_bs and _ends_unescaped_backslash(raw.rstrip(" \t")):
            raise Unknown("check.yml check step has trailing whitespace after backslash")
        _check_single_line_quotes(raw)
        body = raw[:-1] if cont_bs else raw
        if pending_bs:
            parts[-1] = parts[-1] + body
            pending_bs = cont_bs
            if not pending_bs:
                _check_single_line_quotes(parts[-1])
                end_trim = parts[-1].rstrip(" \t")
                pending_and = end_trim.endswith("&&") and not _ends_unescaped_backslash(end_trim[:-2])
        else:
            if parts and not pending_and:
                raise Unknown("check.yml check step has uncontinued multi-line statements")
            parts.append(body)
            pending_bs = cont_bs
            if not pending_bs:
                end_trim = body.rstrip(" \t")
                pending_and = end_trim.endswith("&&") and not _ends_unescaped_backslash(end_trim[:-2])
            else:
                pending_and = False
    if not parts:
        raise Unknown("check.yml check step has no commands")
    if pending_bs:
        raise Unknown("check.yml check step ends with trailing continuation")
    if pending_and:
        raise Unknown("check.yml check step has an empty or trailing && command")
    return " ".join(p.strip(" \t") for p in parts if p.strip(" \t"))


def _shell_words(body: str) -> list[tuple[str, bool, bool]]:
    """Tokenize a simple shell command respecting quotes/escapes, rejecting meta and double-quoted expansions."""
    words: list[tuple[str, bool, bool]] = []
    cur: list[str] = []
    raw_prefix: list[str] = []
    seen_eq = False
    prefix_quoted = False
    unquoted_special = False
    in_word = False
    quote: str | None = None
    i = 0
    while i < len(body):
        ch = body[i]
        if quote == "'":
            if ch == "'":
                quote = None
            else:
                cur.append(ch)
                if not seen_eq:
                    prefix_quoted = True
            in_word = True
        elif quote == '"':
            if ch == "\\":
                if i + 1 >= len(body):
                    raise Unknown("check.yml check step has trailing escape")
                nxt = body[i + 1]
                cur.append(nxt if nxt in ("$", "`", '"', "\\") else "\\" + nxt)
                if not seen_eq:
                    prefix_quoted = True
                in_word = True
                i += 2
                continue
            if ch in ("$", "`"):
                raise Unknown("check.yml check step contains unsupported shell expansion")
            if ch == '"':
                quote = None
            else:
                cur.append(ch)
                if not seen_eq:
                    prefix_quoted = True
            in_word = True
        elif ch == "\\":
            if i + 1 >= len(body):
                raise Unknown("check.yml check step has trailing escape")
            cur.append(body[i + 1])
            if not seen_eq:
                prefix_quoted = True
            in_word = True
            i += 2
            continue
        elif ch in "'\"":
            quote = ch
            if not seen_eq:
                prefix_quoted = True
            in_word = True
        elif ch in SHELL_META:
            raise Unknown("check.yml check step contains unsupported shell syntax")
        elif ch in (" ", "\t"):
            if in_word:
                is_assign = seen_eq and not prefix_quoted and bool(ASSIGN_NAME_RE.fullmatch("".join(raw_prefix)))
                words.append(("".join(cur), is_assign, unquoted_special))
                cur, raw_prefix, seen_eq, prefix_quoted, unquoted_special, in_word = [], [], False, False, False, False
        else:
            if ch in ("=", "[", "]"):
                unquoted_special = True
            if ch == "=" and not seen_eq:
                seen_eq = True
            elif not seen_eq:
                raw_prefix.append(ch)
            cur.append(ch)
            in_word = True
        i += 1
    if quote is not None:
        raise Unknown("check.yml check step has unclosed quote")
    if in_word:
        is_assign = seen_eq and not prefix_quoted and bool(ASSIGN_NAME_RE.fullmatch("".join(raw_prefix)))
        words.append(("".join(cur), is_assign, unquoted_special))
    return words


def _validate_yml_cmd(cmd: str) -> None:
    """Reject shell control flow, flow-stopping builtins or unquoted operators outside GUARDED_RE."""
    m = GUARDED_RE.fullmatch(cmd)
    body = m.group(3) if m else cmd
    words = _shell_words(body)
    idx = 0
    while idx < len(words) and words[idx][1]:
        idx += 1
    if idx >= len(words):
        raise Unknown("check.yml check step contains unsupported shell syntax")
    cmd_word, _is_assign, unquoted_special = words[idx]
    if not cmd_word or cmd_word in SHELL_KEYWORDS or unquoted_special:
        raise Unknown("check.yml check step contains unsupported shell syntax")


def _split_and_cmds(joined: str) -> tuple[str, ...]:
    """Split a check.yml command line on unquoted, depth-0 `&&` respecting shell escapes."""
    cmds: list[str] = []
    cur: list[str] = []
    depth, quote, i = 0, None, 0
    while i < len(joined):
        ch = joined[i]
        if quote == "'":
            if ch == "'":
                quote = None
            cur.append(ch)
        elif quote == '"':
            if ch == "\\":
                if i + 1 >= len(joined):
                    raise Unknown("check.yml check step has trailing escape")
                cur.append(ch)
                cur.append(joined[i + 1])
                i += 2
                continue
            if ch in ("$", "`"):
                raise Unknown("check.yml check step contains unsupported shell expansion")
            if ch == '"':
                quote = None
            cur.append(ch)
        elif ch == "\\":
            if i + 1 >= len(joined):
                raise Unknown("check.yml check step has trailing escape")
            cur.append(ch)
            cur.append(joined[i + 1])
            i += 2
            continue
        elif ch in "'\"":
            quote = ch
            cur.append(ch)
        elif ch == "{":
            depth += 1
            cur.append(ch)
        elif ch == "}":
            depth -= 1
            if depth < 0:
                raise Unknown("check.yml check step has unbalanced braces")
            cur.append(ch)
        elif depth == 0 and joined.startswith("&&", i):
            piece = "".join(cur).strip()
            if not piece:
                raise Unknown("check.yml check step has an empty command")
            _validate_yml_cmd(piece)
            cmds.append(piece)
            cur = []
            i += 2
            continue
        else:
            cur.append(ch)
        i += 1
    if quote is not None or depth != 0:
        raise Unknown("check.yml check step has unclosed quote or brace")
    tail = "".join(cur).strip()
    if not tail:
        raise Unknown("check.yml check step has an empty or trailing && command")
    _validate_yml_cmd(tail)
    cmds.append(tail)
    return tuple(cmds)


def _map_entry(mapping: object, key: str) -> tuple[object, object] | None:
    for k_node, v_node in mapping.value:
        if isinstance(k_node, yaml.ScalarNode) and k_node.tag == "tag:yaml.org,2002:str" and k_node.value == key:
            return k_node, v_node
    return None


def _map_get(mapping: object, key: str) -> object | None:
    entry = _map_entry(mapping, key)
    return entry[1] if entry is not None else None


def _parse_check_yml(text: str) -> tuple[str, ...]:
    """Parse check.yml's single `name: check` step via PyYAML compose without executing checked-out code."""
    if yaml is None:
        raise Unknown("PyYAML is unavailable to parse check.yml")

    class _StrictLoader(yaml.SafeLoader):
        def compose_node(self, parent: object, index: object) -> object:
            if self.check_event(yaml.AliasEvent):
                raise Unknown("check.yml uses unsupported YAML aliases")
            return super().compose_node(parent, index)

    try:
        loader = _StrictLoader(text)
        try:
            root = loader.get_single_node()
            if not isinstance(root, yaml.MappingNode):
                raise Unknown("check.yml has no jobs mapping")
            stack: list[object] = [root]
            while stack:
                node = stack.pop()
                if isinstance(node, yaml.MappingNode):
                    seen_keys: set[object] = set()
                    for k_node, v_node in node.value:
                        if not isinstance(k_node, yaml.ScalarNode):
                            raise Unknown("check.yml contains non-scalar YAML mapping key")
                        if k_node.tag == "tag:yaml.org,2002:merge":
                            raise Unknown("check.yml uses unsupported YAML merge key")
                        k_val = loader.construct_object(k_node)
                        k_id = (type(k_val), k_val)
                        if k_id in seen_keys:
                            raise Unknown("check.yml contains duplicate YAML mapping key")
                        seen_keys.add(k_id)
                        stack.append(v_node)
                elif isinstance(node, yaml.SequenceNode):
                    stack.extend(node.value)
        finally:
            loader.dispose()
    except Unknown:
        raise
    except (yaml.YAMLError, ValueError, TypeError, RecursionError):
        raise Unknown("check.yml did not parse as YAML") from None

    jobs_node = _map_get(root, "jobs")
    if not isinstance(jobs_node, yaml.MappingNode):
        raise Unknown("check.yml has no jobs mapping")
    matches: list[tuple[object, object]] = []
    for _, job_node in jobs_node.value:
        if not isinstance(job_node, yaml.MappingNode):
            continue
        steps_node = _map_get(job_node, "steps")
        if not isinstance(steps_node, yaml.SequenceNode):
            continue
        for step_node in steps_node.value:
            if not isinstance(step_node, yaml.MappingNode):
                continue
            entry = _map_entry(step_node, "name")
            if entry is not None:
                name_key, name_node = entry
                if (isinstance(name_node, yaml.ScalarNode)
                        and name_node.tag == "tag:yaml.org,2002:str" and name_node.value == "check"):
                    matches.append((step_node, name_key))
    if len(matches) != 1:
        raise Unknown("check.yml does not define a single check step")
    step_node, name_key = matches[0]
    raw_lines = text.splitlines()
    raw_matches = [i for i, ln in enumerate(raw_lines) if RAW_CHECK_STEP_RE.match(ln)]
    if (len(raw_matches) != 1
            or raw_matches[0] != step_node.start_mark.line
            or raw_matches[0] != name_key.start_mark.line):
        raise Unknown("check.yml check step does not match raw share.sh line scan")
    run_node = _map_get(step_node, "run")
    if (not isinstance(run_node, yaml.ScalarNode) or run_node.tag != "tag:yaml.org,2002:str"
            or run_node.style != "|"):
        raise Unknown("check.yml check step has no literal block run script")
    if not run_node.value.strip():
        raise Unknown("check.yml check step has no run script")
    return _split_and_cmds(_join_yml_lines(run_node.value))


def _ci_coverage_at(repo: cp.GitRepo, rev: str) -> tuple[str, frozenset[str], tuple[str, ...]]:
    """Read the CI coverage declaration at REV from Git objects alone."""
    share = _ls_entry(repo, rev, ".github/ci/share.sh")
    if share is not None:
        if share[0] not in cp.VALID_MODES:
            raise Unknown(".github/ci/share.sh is not a regular file")
        _, raw = repo.read(rev, ".github/workflows/check.yml")
        try:
            text = raw.decode("utf-8", "strict")
        except UnicodeDecodeError:
            raise Unknown("check.yml did not decode as UTF-8") from None
        return "share", frozenset(), _parse_check_yml(text)
    line_entry = _ls_entry(repo, rev, ".github/ci/line")
    if line_entry is None:
        raise Unknown("revision declares no CI coverage")
    if line_entry[0] not in cp.VALID_MODES:
        raise Unknown(".github/ci/line is not a regular file")
    _, raw = repo.read(rev, ".github/ci/line")
    try:
        text = raw.decode("utf-8", "strict")
    except UnicodeDecodeError:
        raise Unknown(".github/ci/line did not decode as UTF-8") from None
    if any(ch in text for ch in ("\x00", "\r", "\v", "\f", "\u2028", "\u2029")):
        raise Unknown(".github/ci/line contains invalid line characters")
    declared = frozenset(ln.strip(" \t") for ln in text.split("\n")
                         if ln.strip(" \t") and not ln.strip(" \t").startswith("#"))
    if not declared:
        raise Unknown(".github/ci/line declares no commands")
    return "line", declared, ()


def _guard_holds(repo: cp.GitRepo, rev: str, kind: str, path: str) -> bool:
    """Whether a file/dir guard path in check.yml actually holds at REV (never following symlinks)."""
    parts = path.split("/")
    if not path or path.startswith("/") or path.endswith("/") or any(p in ("", ".", "..") for p in parts):
        return False
    if kind == "f":
        entry = _ls_entry(repo, rev, path)
        return entry is not None and entry[0] in cp.VALID_MODES
    raw = repo._git("ls-tree", "--full-tree", "-d", "-z", rev, "--", path)
    items = [p for p in raw.split(b"\x00") if p]
    if len(items) != 1 or b"\t" not in items[0]:
        return False
    meta, raw_path = items[0].split(b"\t", 1)
    try:
        fields, got = meta.decode("ascii", "strict").split(" "), raw_path.decode("utf-8", "strict")
    except UnicodeDecodeError:
        return False
    return len(fields) == 3 and fields[0] == "040000" and fields[1] == "tree" and got == path


def _covers(repo: cp.GitRepo, rev: str, kind: str, exact: frozenset[str],
            share_cmds: tuple[str, ...], cmd: str) -> bool:
    if kind == "line":
        return cmd in exact
    for sc in share_cmds:
        if sc == cmd:
            return True
        m = GUARDED_RE.fullmatch(sc)
        if m and m.group(3) == cmd and _guard_holds(repo, rev, m.group(1), m.group(2)):
            return True
    return False


def _verify_capture_files(capture: object, out_dir: object) -> tuple[dict[str, str], dict[str, bytes]]:
    """Verify capture digest, out_dir and every frozen file against capture['manifest'] before Run.read."""
    if not isinstance(out_dir, (str, Path)):
        raise Unknown("frozen check folder is invalid")
    raw_out = str(out_dir)
    if not raw_out or "\x00" in raw_out:
        raise Unknown("frozen check folder path is invalid")
    if not isinstance(capture, Mapping) or type(capture.get("version")) is not int or capture.get("version") != 1:
        raise Unknown("capture record is malformed")
    ident = capture.get("id")
    if not isinstance(ident, str) or not cp.SHA256_RE.fullmatch(ident):
        raise Unknown("capture identity is invalid")
    if capture.get("local") is not None or capture.get("matched_at") is not None:
        raise Unknown("CI capture carries local comparison state")
    try:
        expected = _digest({k: v for k, v in capture.items() if k != "id"})
    except (TypeError, ValueError, RecursionError):
        raise Unknown("capture record is not canonical JSON") from None
    if expected != ident:
        raise Unknown("capture digest does not match")
    manifest = capture.get("manifest")
    if not isinstance(manifest, Mapping) or not REQUIRED_FILES <= set(manifest):
        raise Unknown("capture manifest is incomplete")
    for name, sha in manifest.items():
        if not isinstance(name, str) or "\x00" in name or Path(name).name != name or name in ("", ".", ".."):
            raise Unknown("capture manifest contains an invalid filename")
        if not isinstance(sha, str) or not cp.SHA256_RE.fullmatch(sha):
            raise Unknown("capture manifest contains an invalid digest")
    out = Path(raw_out)
    try:
        if not stat.S_ISDIR(os.lstat(out).st_mode):
            raise Unknown("frozen check folder is not a directory")
        present = set(os.listdir(out))
    except (OSError, ValueError):
        raise Unknown("frozen check folder does not read") from None
    if present != set(manifest):
        raise Unknown("frozen check folder does not match capture manifest")
    raw_files: dict[str, bytes] = {}
    for name, want in manifest.items():
        path = out / name
        try:
            st = os.lstat(path)
            if not stat.S_ISREG(st.st_mode):
                raise Unknown("frozen check input is not a regular file")
            body = path.read_bytes()
        except (OSError, ValueError):
            raise Unknown("frozen check input does not read") from None
        if hashlib.sha256(body).hexdigest() != want:
            raise Unknown("frozen check input digest mismatch")
        raw_files[name] = body
    try:
        json.loads(raw_files[cc.RUN_META].decode("utf-8", "strict"))
        raw_files["summary"].decode("utf-8", "strict")
        raw_files[cc.ROWS].decode("utf-8", "strict")
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise Unknown("frozen metadata, summary or TSV does not decode") from None
    return dict(manifest), raw_files


def _verify_identity(repo: cp.GitRepo, capture: Mapping, run: cc.Run,
                     expected_tested: str | None, observed_main: str | None) -> tuple[str, str, str]:
    """Verify clean A, capture identity, supervisor binding and CI road."""
    meta = run.meta
    if not isinstance(meta, Mapping) or type(meta.get("version")) is not int or meta.get("version") != 1:
        raise Unknown("run metadata is missing or invalid")
    if meta.get("road") != "ci":
        raise Unknown("check run did not use the CI road")
    if meta.get("partial") is not None:
        raise Unknown("check run was partial")
    if meta.get("ci_known") is not True:
        raise Unknown("CI coverage was not known for this check run")
    tested = repo._require_commit(capture.get("tested"), "tested")
    if expected_tested is not None and repo._require_commit(expected_tested, "expected tested") != tested:
        raise Unknown("capture tested commit is stale")
    if meta.get("head") != tested:
        raise Unknown("check run head does not match capture tested commit")
    if meta.get("dirty") is not False or meta.get("untracked") is not False:
        raise Unknown("checked commit A was not clean")
    base = repo._require_commit(meta.get("base"), "base")
    obs = repo._require_commit(capture.get("observed_main"), "observed main")
    if observed_main is not None and repo._require_commit(observed_main, "observed main") != obs:
        raise Unknown("observed main SHA conflicts with capture")
    if not _is_ancestor(repo, base, tested) or not _is_ancestor(repo, base, obs):
        raise Unknown("run base is not an ancestor of tested commit and observed main")
    pointer = capture.get("pointer")
    session, branch = capture.get("session"), capture.get("branch")
    if (not isinstance(pointer, Mapping) or not isinstance(session, str) or not SESSION_RE.fullmatch(session)
            or not isinstance(pointer.get("id"), str) or not HEX32_RE.fullmatch(pointer["id"])
            or pointer.get("session") != session or not _nonempty_str(pointer.get("out"))
            or not os.path.isabs(str(pointer["out"]))):
        raise Unknown("capture pointer or session identity is invalid")
    if not _nonempty_str(branch) or any(ch.isspace() for ch in str(branch)):
        raise Unknown("capture branch identity is invalid")
    queue, job_id, lease_n = capture.get("queue"), capture.get("job_id"), capture.get("lease_n")
    if (not isinstance(queue, str) or not QUEUE_RE.fullmatch(queue)
            or not isinstance(job_id, str) or not HEX32_RE.fullmatch(job_id)
            or type(lease_n) is not int or lease_n < 1):
        raise Unknown("capture lacks valid supervisor queue, job_id or lease_n")
    worktree, host, check_host = capture.get("worktree"), capture.get("host"), capture.get("check_host")
    login, mode = capture.get("login"), capture.get("mode")
    if (not _nonempty_str(worktree) or not os.path.isabs(str(worktree))
            or not _nonempty_str(host) or not _nonempty_str(check_host)
            or mode not in ("attended", "unattended")
            or not isinstance(login, Mapping) or set(login) != {"home", "config", "claude"}
            or not all(isinstance(login[k], str) for k in ("home", "config", "claude"))
            or not login["home"] or not login["config"]):
        raise Unknown("capture host, login, mode or worktree identity is invalid")
    if not _pos_num(meta.get("started")) or not _pos_num(capture.get("failed_at")):
        raise Unknown("capture or run timestamp is invalid")
    ci_failed = capture.get("ci_failed_at")
    if ci_failed is not None and not _valid_utc_stamp(ci_failed):
        raise Unknown("capture ci_failed_at timestamp is invalid")
    expected_meta = {
        "id": pointer["id"], "session": session, "branch": branch, "queue": queue, "job_id": job_id,
        "lease_n": lease_n, "worktree": worktree, "host": check_host, "login": login, "mode": mode,
    }
    if any(meta.get(k) != v for k, v in expected_meta.items()):
        raise Unknown("capture identity does not match run metadata")
    return tested, base, obs


def _verify_tsv(run: cc.Run, manifest: Mapping[str, str],
                raw_files: Mapping[str, bytes]) -> dict[str, LocalVerdict]:
    """Decode SHA-256-verified .check-commands.tsv strictly and verify every referenced log."""
    out = Path(run.out)
    try:
        text = raw_files[cc.ROWS].decode("utf-8", "strict")
    except (KeyError, UnicodeDecodeError):
        raise Unknown("check commands TSV does not read") from None
    if any(ch in text for ch in ("\x00", "\u2028", "\u2029")):
        raise Unknown("check commands TSV contains invalid separator")
    lines = text[:-1].split("\n") if text.endswith("\n") else (text.split("\n") if text else [])
    tsv: dict[str, LocalVerdict] = {}
    seen_logs: set[str] = set()
    for line in lines:
        line = line[:-1] if line.endswith("\r") else line
        parts = line.split("\t", 2)
        if len(parts) != 3 or not TSV_RC_RE.fullmatch(parts[0]):
            raise Unknown("check commands TSV row is malformed")
        try:
            rc = int(parts[0])
        except ValueError:
            raise Unknown("check commands TSV exit code is invalid") from None
        log_name, cmd = parts[1], parts[2]
        if (not cmd or Path(log_name).name != log_name or log_name in ("", ".", "..")
                or log_name not in manifest or log_name not in raw_files):
            raise Unknown("check commands TSV references a missing or invalid log")
        if log_name in RESERVED_LOGS or CI_DIAG_RE.fullmatch(log_name):
            raise Unknown("check commands TSV references a reserved capture file")
        if log_name in seen_logs:
            raise Unknown("check commands TSV reuses a log filename")
        if cmd in tsv:
            raise Unknown("check commands TSV repeats a command")
        seen_logs.add(log_name)
        tsv[cmd] = LocalVerdict(cmd, rc, log_name, out / log_name, manifest[log_name])
    return tsv


def _parse_target(name: str, detail: str) -> SummaryTarget:
    """Parse one red CI summary line into its target identity and optional trailing URL."""
    link, slug, run_id, job_id = None, None, None, None
    cand = detail.rsplit("; ", 1)[-1].strip() if detail else ""
    if cand.startswith(("https://", "http://")) and not any(ch.isspace() for ch in cand):
        link = cand
        m = ACTIONS_LINK_RE.fullmatch(link)
        if m:
            slug, run_id = m.group(1), int(m.group(2))
            job_id = int(m.group(3)) if m.group(3) else None
    return SummaryTarget(name=name, detail=detail, link=link, slug=slug, run_id=run_id, job_id=job_id)


def _canonical_ctx(name: str) -> str:
    """Map known CI context aliases and round names to one logical slot for summary contradiction checks."""
    if name in (LINUX_CTX, "check-linux", ROUND_CTX):
        return LINUX_CTX
    if name in ("check", MAC_ROUND_CTX):
        return "check"
    return name


def _parse_summary_lines(run: cc.Run, tsv: Mapping[str, LocalVerdict]) -> tuple[
    tuple[str, ...], tuple[SummaryTarget, ...], int, int, str
]:
    """Validate every line of summary, refusing skips, cached passes, unrun lines and contradictions."""
    if run.no_verdict or run.unrun:
        raise Unknown("check run has incomplete or unreadable verdicts")
    if not run.lines:
        raise Unknown("check summary is empty")
    end_lines = [(i, ln) for i, ln in enumerate(run.lines) if ln.startswith(("DONE ", "FAILED"))]
    if len(end_lines) != 1 or end_lines[0][0] != len(run.lines) - 1 or not end_lines[0][1].startswith("FAILED "):
        raise Unknown("check summary does not end in a single FAILED verdict")
    end_line = end_lines[0][1]
    ci_passed: list[str] = []
    targets: list[SummaryTarget] = []
    seen_local: dict[str, int] = {}
    for line in run.lines[:-1]:
        if line.startswith(REFUSED_PREFIXES):
            raise Unknown("check summary contains skipped, cached, unrun or interrupted line")
        m = SUMMARY_RC_RE.match(line)
        if not m:
            raise Unknown("check summary contains an unreadable line")
        rc, rest = int(m.group(1)), m.group(2)
        if rest.startswith("CI ") and rest not in tsv:
            if rc == 0:
                ctx = rest[3:]
                if not ctx or ctx != ctx.strip() or " \u2014 " in ctx or ctx in ci_passed:
                    raise Unknown("passing CI summary line is malformed or duplicated")
                ci_passed.append(ctx)
            elif rc == 1:
                ctx, _sep, detail = rest[3:].partition(" \u2014 ")
                if not ctx or ctx != ctx.strip():
                    raise Unknown("failing CI summary line has no context name")
                targets.append(_parse_target(ctx, detail))
            else:
                raise Unknown("CI summary line has an invalid exit code")
        else:
            row = tsv.get(rest)
            if row is None or row.rc != rc or rest in seen_local:
                raise Unknown("local summary line conflicts with TSV rows")
            seen_local[rest] = rc
    if not targets:
        raise Unknown("check summary records no red CI target")
    target_names = {t.name for t in targets}
    all_names = set(ci_passed) | target_names
    if (LINUX_CTX in all_names or "check-linux" in all_names) and ROUND_CTX in all_names:
        raise Unknown("CI summary mixes full and round Linux contexts")
    if "check" in all_names and MAC_ROUND_CTX in all_names:
        raise Unknown("CI summary mixes full and round Mac contexts")
    passed_slots = {_canonical_ctx(c) for c in ci_passed}
    if len(passed_slots) != len(ci_passed):
        raise Unknown("passing CI summary line is malformed or duplicated")
    if passed_slots & {_canonical_ctx(name) for name in target_names}:
        raise Unknown("CI context appears both passing and failing in summary")
    if set(seen_local) != set(tsv) or set(run.verdicts) != set(tsv):
        raise Unknown("TSV rows do not match local summary lines")
    local_ok = sum(1 for v in tsv.values() if v.rc == 0)
    if tsv:
        em = FAILED_ALL_RE.fullmatch(end_line)
        if not em:
            raise Unknown("FAILED summary line does not account for local inputs")
        try:
            all_p, all_t, ci_p, ci_t = map(int, em.groups())
        except ValueError:
            raise Unknown("FAILED summary counts are invalid") from None
        if all_t != ci_t + len(tsv) or all_p != ci_p + local_ok:
            raise Unknown("FAILED summary counts contradict local and CI verdicts")
    else:
        em = FAILED_CI_RE.fullmatch(end_line)
        if not em:
            raise Unknown("FAILED summary line is not a CI failure verdict")
        try:
            ci_p, ci_t = map(int, em.groups())
        except ValueError:
            raise Unknown("FAILED summary counts are invalid") from None
    if ci_t <= 0 or ci_p < 0 or ci_p >= ci_t or len(ci_passed) > ci_p:
        raise Unknown("FAILED summary CI counts are inconsistent")
    return tuple(ci_passed), tuple(targets), ci_p, ci_t, end_line


def _verify_coverage(repo: cp.GitRepo, tested: str, observed_main: str, mode: str,
                     meta: Mapping, tsv: Mapping[str, LocalVerdict]) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    """Reconcile meta commands and CI coverage with the committed check lines at A and O: (commands, covered, unrun)."""
    cmds_a, cmds_o = _contract_at(repo, tested), _contract_at(repo, observed_main)
    raw_cmds, raw_cov = meta.get("commands"), meta.get("ci_covered")
    if (not isinstance(raw_cmds, list) or not raw_cmds or not all(_nonempty_str(c) for c in raw_cmds)
            or len(set(raw_cmds)) != len(raw_cmds)):
        raise Unknown("run metadata commands are missing or malformed")
    commands = tuple(raw_cmds)
    if mode == "unattended":
        want = cmds_o + tuple(c for c in cmds_a if c not in cmds_o)
        if commands != want:
            raise Unknown("run commands do not match the unattended contract at A and O")
    else:
        if commands != cmds_a or not set(cmds_o) <= set(cmds_a):
            raise Unknown("run commands do not match the check lines at A and O")
    if (not isinstance(raw_cov, list) or not raw_cov or not all(_nonempty_str(c) for c in raw_cov)
            or len(set(raw_cov)) != len(raw_cov)):
        raise Unknown("CI coverage list is empty or malformed")
    ci_covered = tuple(raw_cov)
    kind_a, exact_a, share_a = _ci_coverage_at(repo, tested)
    kind_o, exact_o, share_o = _ci_coverage_at(repo, observed_main)
    if kind_a != kind_o:
        raise Unknown("CI coverage declaration mechanism differs between A and O")
    cmd_set = set(commands)
    for c in ci_covered:
        if c not in cmd_set or c in LOCAL_SET:
            raise Unknown("false CI coverage for command outside CI line")
        if not _covers(repo, tested, kind_a, exact_a, share_a, c) or not _covers(repo, observed_main, kind_o, exact_o, share_o, c):
            raise Unknown("false CI coverage: command is not covered at both A and O")
    cov_set = set(ci_covered)
    expected_local = [c for c in commands if c not in cov_set]
    # A red ends check before it says UNRUN, so its summary never names these: the caller must (regatta's own line has
    # two, spelled otherwise in check.yml).
    unrun = tuple(c for c in expected_local if c not in LOCAL_SET)
    if any(_covers(repo, tested, kind_a, exact_a, share_a, c) and _covers(repo, observed_main, kind_o, exact_o, share_o, c)
           for c in unrun):
        raise Unknown("a command CI covers at A and O is missing from the coverage list")
    if set(tsv) != set(expected_local) - set(unrun):
        raise Unknown("local input verdicts do not cover every required local command")
    return commands, ci_covered, unrun


def _own_link(target: SummaryTarget, obs: Mapping[str, object] | None) -> SummaryTarget:
    """TARGET with its link only where the frozen observation holds it for that check: a red line may end in log text."""
    rows = obs.get("rows") if obs is not None else None
    if target.link is None or any(isinstance(r, dict) and r.get("name") == target.name and r.get("link") == target.link
                                  for r in (rows if isinstance(rows, list) else [])):
        return target
    return replace(target, link=None, slug=None, run_id=None, job_id=None)


def _verify_ci_observation(manifest: Mapping[str, str], raw_files: Mapping[str, bytes],
                           tested: str, observed_main: str, ci_failed_at: str | None,
                           started: float, failed_at: float,
                           ci_passed_count: int, ci_total: int,
                           ci_passed_contexts: Sequence[str],
                           targets: Sequence[SummaryTarget]) -> tuple[str | None, Mapping[str, object] | None]:
    """Validate frozen SHA-256-verified .check-ci.json when present; S49 consumes it for resolution."""
    if ".check-ci.json" not in manifest:
        if ci_failed_at is not None:
            raise Unknown("capture records ci_failed_at without frozen .check-ci.json")
        return None, None
    try:
        obs = json.loads(raw_files[".check-ci.json"].decode("utf-8", "strict"))
    except (KeyError, ValueError, UnicodeDecodeError, RecursionError):
        raise Unknown("frozen CI observation does not read") from None
    if not isinstance(obs, dict):
        raise Unknown("frozen CI observation is malformed")
    if "unknown" in obs:
        raise Unknown("frozen CI observation is incomplete")
    if obs.get("head") != tested:
        raise Unknown("frozen CI observation is for another commit")
    if obs.get("observed_main") != observed_main:
        raise Unknown("frozen CI observation main SHA conflicts with capture")
    ci_mode = obs.get("mode")
    if ci_mode not in ("round", "full"):
        raise Unknown("frozen CI observation has an invalid mode")
    obs_failed = obs.get("failed_at")
    if not _valid_utc_stamp(obs_failed):
        raise Unknown("frozen CI observation failed_at is missing or invalid")
    if obs_failed != ci_failed_at:
        raise Unknown("frozen CI observation failed_at conflicts with capture")
    # A reused folder can keep an earlier run's file: check empties its own outputs, not this one.
    if not int(started) <= cp._utc_epoch(obs_failed) <= failed_at + 1:
        raise Unknown("frozen CI observation failed_at is outside this check run")
    contexts = obs.get("contexts")
    if not isinstance(contexts, list) or not contexts or not all(_nonempty_str(c) for c in contexts):
        raise Unknown("frozen CI observation contexts are missing or malformed")
    if len(set(contexts)) != len(contexts):
        raise Unknown("frozen CI observation repeats a context")
    if len(contexts) != ci_total:
        raise Unknown("frozen CI observation contexts disagree with FAILED summary count")
    ctx_set = set(contexts)
    target_names = {t.name for t in targets}
    all_names = set(ci_passed_contexts) | target_names
    if ci_mode == "full" and any(rctx in all_names for rctx in ROUND_CTXS.values()):
        raise Unknown("full-mode CI capture reports a round-only context")
    if (LINUX_CTX in all_names or "check-linux" in all_names) and ROUND_CTX in all_names:
        raise Unknown("CI summary mixes full and round Linux contexts")
    if "check" in all_names and MAC_ROUND_CTX in all_names:
        raise Unknown("CI summary mixes full and round Mac contexts")
    for full_ctx, round_ctx in ROUND_CTXS.items():
        if round_ctx in all_names and full_ctx not in ctx_set:
            raise Unknown("round-only context is absent from frozen CI observation")
    round_to_full = {rctx: fctx for fctx, rctx in ROUND_CTXS.items() if fctx in ctx_set} if ci_mode == "round" else {}
    allowed_passed = ctx_set | set(round_to_full)
    if any(c not in allowed_passed for c in ci_passed_contexts):
        raise Unknown("passing CI summary context is absent from frozen CI observation")
    failed_slots: set[str] = set()
    for name in target_names:
        if name in ctx_set:
            failed_slots.add(name)
        elif name in round_to_full:
            failed_slots.add(round_to_full[name])
        elif name == "check-linux" and LINUX_CTX in ctx_set:
            failed_slots.add(LINUX_CTX)
    if not failed_slots:
        raise Unknown("check summary records no failed required CI context")
    passed_slots = {round_to_full.get(c, c) for c in ci_passed_contexts}
    if passed_slots & failed_slots:
        raise Unknown("CI context appears both passing and failing in summary")
    if ci_passed_count + len(failed_slots) > ci_total:
        raise Unknown("FAILED summary counts contradict failed required contexts")
    return ci_mode, MappingProxyType(obs)


def validate_summary(wt: str | Path, capture: Mapping[str, object], run_or_out: cc.Run | str | Path, *,
                     tested: str | None = None, observed_main: str | None = None,
                     until: float | None = None) -> BuildSummary:
    """Validate S19's frozen capture and check run at A, returning parsed targets only."""
    out_dir = run_or_out.out if isinstance(run_or_out, cc.Run) else run_or_out
    manifest, raw_files = _verify_capture_files(capture, out_dir)
    try:
        run = cc.Run.read(str(out_dir))
    except (cc.Unreadable, UnicodeDecodeError, ValueError, RecursionError, OSError) as e:
        raise Unknown("frozen check output does not read: %s" % type(e).__name__) from None
    try:
        if json.loads(raw_files[cc.RUN_META]) != run.meta:
            raise Unknown("frozen run metadata does not match Run")
        if [ln for ln in raw_files["summary"].decode("utf-8", "strict").splitlines() if ln.strip()] != run.lines:
            raise Unknown("frozen summary does not match Run")
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise Unknown("frozen metadata or summary does not decode") from None
    if isinstance(run_or_out, cc.Run) and (run_or_out.meta != run.meta or run_or_out.lines != run.lines):
        raise Unknown("supplied Run does not match frozen check output")
    try:
        repo = cp.GitRepo(wt, until)
        tested_sha, base, obs_main = _verify_identity(repo, capture, run, tested, observed_main)
        tsv = _verify_tsv(run, manifest, raw_files)
        ci_passed_ctx, targets, ci_p, ci_t, end_line = _parse_summary_lines(run, tsv)
        commands, ci_covered, unrun = _verify_coverage(repo, tested_sha, obs_main, str(capture["mode"]), run.meta, tsv)
        ci_mode, ci_obs = _verify_ci_observation(manifest, raw_files, tested_sha, obs_main,
                                                 capture.get("ci_failed_at"), run.meta["started"],
                                                 capture["failed_at"], ci_p, ci_t, ci_passed_ctx, targets)
    except cp.Unknown as e:
        raise Unknown(str(e)) from None
    if any(v.rc < 0 or v.rc >= 126 for v in tsv.values()):
        raise Unknown("local input ended without a test verdict")
    failed_locals = [c for c in commands if c in tsv and tsv[c].rc != 0]
    if failed_locals:
        if ci_obs is None:
            raise Unknown("local input failed without frozen CI observation")
        raise LocalFailure("local input failed on branch: %s" % ", ".join(failed_locals))
    ordered_locals = tuple(tsv[c] for c in commands if c in tsv)
    return BuildSummary(
        capture_id=str(capture["id"]), tested=tested_sha, base=base, observed_main=obs_main,
        failed_at=float(capture["failed_at"]), ci_failed_at=capture.get("ci_failed_at"),
        session=str(capture["session"]), branch=str(capture["branch"]), queue=str(capture["queue"]),
        job_id=str(capture["job_id"]), lease_n=int(capture["lease_n"]), worktree=str(capture["worktree"]),
        host=str(capture["host"]), check_host=str(capture["check_host"]), mode=str(capture["mode"]),
        pointer_id=str(capture["pointer"]["id"]), pointer_out=str(capture["pointer"]["out"]),
        run_out=Path(run.out), commands=commands, ci_covered=ci_covered, unrun=unrun, local_verdicts=ordered_locals,
        ci_passed_contexts=ci_passed_ctx, targets=tuple(_own_link(t, ci_obs) for t in targets), ci_passed_count=ci_p, ci_total_count=ci_t,
        end_line=end_line, ci_mode=ci_mode, ci_observation=ci_obs, capture=MappingProxyType(dict(capture)),
    )


def _check_capture_paths(mr: object, capture_id: str) -> Path | None:
    """Verify capture directory, metadata files and run folder are non-symlinks before build_red.read."""
    root_fn = getattr(mr, "root", None)
    if not callable(root_fn):
        return None
    try:
        home = Path(root_fn()) / "captures" / capture_id
        cap_path, run_dir, loc_path = home / "capture.json", home / "run", home / "local.json"
        if (not stat.S_ISDIR(os.lstat(home).st_mode)
                or not stat.S_ISREG(os.lstat(cap_path).st_mode)
                or not stat.S_ISDIR(os.lstat(run_dir).st_mode)):
            raise Unknown("frozen capture path is not a regular directory or file")
        for entry in os.listdir(run_dir):
            if not stat.S_ISREG(os.lstat(run_dir / entry).st_mode):
                raise Unknown("frozen capture path is not a regular directory or file")
        if os.path.lexists(loc_path) and not stat.S_ISREG(os.lstat(loc_path).st_mode):
            raise Unknown("frozen comparison path is not a regular file")
    except (OSError, TypeError, ValueError):
        raise Unknown("frozen capture path does not read") from None
    return run_dir


def read_summary(mr: object, wt: str | Path, capture_id: str, *,
                 tested: str | None = None, observed_main: str | None = None,
                 until: float | None = None) -> BuildSummary:
    """Read S19's frozen capture by id via `main_red.build_red.read`, then validate its summary."""
    read_fn = mr.build_red.read
    if not isinstance(capture_id, str) or not cp.SHA256_RE.fullmatch(capture_id):
        raise Unknown("capture identity is invalid")
    run_dir = _check_capture_paths(mr, capture_id)
    try:
        capture, run = read_fn(mr, capture_id)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, RecursionError, cc.Unreadable) as e:
        raise Unknown("frozen build capture does not read: %s" % type(e).__name__) from None
    if run_dir is not None:
        if not isinstance(run, cc.Run) or run.out != os.path.realpath(str(run_dir)):
            raise Unknown("frozen check folder does not match capture path")
        summary = validate_summary(wt, capture, run_dir, tested=tested, observed_main=observed_main, until=until)
        return summary
    return validate_summary(wt, capture, run, tested=tested, observed_main=observed_main, until=until)


@dataclass(frozen=True)
class CheckProof:
    """Verified genuine successful `check` job on A (never carried or partial round)."""

    run_id: int
    run_attempt: int
    job_id: int
    check_run_id: int
    job_name: str
    executed_step: str
    app_slug: str
    workflow_path: str
    link: str


@dataclass(frozen=True)
class ResolvedRun:
    """One failing Linux aggregate context joined to its live GitHub Actions PR run."""

    context: str
    judged_as: str
    aliases: tuple[str, ...]
    run_id: int
    attempt: int
    captured_jobs: tuple[str, ...]
    target_url: str
    captured_run: dict[str, object] | None
    run: dict[str, object]
    jobs: tuple[dict[str, object], ...]
    status_row: dict[str, object]


@dataclass(frozen=True)
class ResolvedChild:
    """One failing `suite (<id>)` child job resolved independently from the aggregate."""

    name: str
    matrix_id: str
    run_id: int
    job_id: int
    attempt: int
    check_run_id: int
    link: str
    occurrences: int
    check_run: dict[str, object]
    job: dict[str, object]


@dataclass(frozen=True)
class ResolvedContext:
    """Joined S49 context resolution for S50 attempt validation and S52 comparison."""

    summary: BuildSummary
    slug: str
    pr_number: int
    base_ref: str
    ci_mode: str
    required_contexts: tuple[str, ...]
    judged_contexts: Mapping[str, str]
    check_proof: CheckProof | None
    red_runs: tuple[ResolvedRun, ...]
    children: tuple[ResolvedChild, ...]


def _pos_int(v: object) -> bool:
    return type(v) is int and v > 0


def _plain_json(v: object) -> object:
    """Return an isolated plain JSON dict/list copy compatible with ci_profile and ci_log."""
    if isinstance(v, Mapping):
        return {k: _plain_json(val) for k, val in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain_json(item) for item in v]
    return copy.deepcopy(v)


def _is_carried_desc(text: object) -> bool:
    lower = str(text or "").lower()
    return any(tok in lower for tok in CARRIED_DESC_TOKENS)


def _repo_name(obj: object) -> str | None:
    return obj.get("full_name") if isinstance(obj, Mapping) and isinstance(obj.get("full_name"), str) else None


def _verify_actions_link(url: object, slug: str, *, want_job: bool) -> tuple[int, int | None]:
    if not isinstance(url, str) or not url:
        raise Unknown("missing GitHub Actions URL")
    m = ACTIONS_LINK_RE.fullmatch(url)
    if not m:
        raise Unknown("context link is not a GitHub Actions URL")
    if m.group(1) != slug:
        raise Unknown("context link points to another repository")
    run_id, job_id = int(m.group(2)), (int(m.group(3)) if m.group(3) else None)
    if want_job and job_id is None:
        raise Unknown("job link does not identify an Actions job")
    if not want_job and job_id is not None:
        raise Unknown("aggregate status link unexpectedly identifies a single job")
    return run_id, job_id


def _read_protection_at(repo: cp.GitRepo, observed_main: str,
                        required: Sequence[str] | None) -> tuple[tuple[str, ...], dict[str, int | None]]:
    """Read main's required contexts and optional app_id pins from O's .github/main-protection.json."""
    if required is not None:
        if isinstance(required, (str, bytes)) or not isinstance(required, Sequence) or not required:
            raise Unknown("required contexts list is empty or invalid")
        names: list[str] = []
        for item in required:
            if not _nonempty_str(item) or item in names:
                raise Unknown("required contexts list is malformed or duplicated")
            if item in ROUND_CTXS.values():
                raise Unknown("a round verdict cannot be a required protection context")
            names.append(item)
        return tuple(names), {n: None for n in names}
    try:
        _, raw = repo.read(observed_main, ".github/main-protection.json")
    except cp.Unknown as e:
        raise Unknown("main protection file is missing or unreadable at observed main: %s" % e) from None
    try:
        data = json.loads(raw.decode("utf-8", "strict"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise Unknown("main protection file did not decode as JSON") from None
    rsc = data.get("required_status_checks") if isinstance(data, Mapping) else None
    if not isinstance(rsc, Mapping):
        raise Unknown("main protection lacks required_status_checks")
    checks_raw, ctxs_raw = rsc.get("checks"), rsc.get("contexts")
    if checks_raw is not None and not isinstance(checks_raw, list):
        raise Unknown("main protection checks field is malformed")
    if ctxs_raw is not None and not isinstance(ctxs_raw, list):
        raise Unknown("main protection contexts field is malformed")
    order: list[str] = []
    app_ids: dict[str, int | None] = {}
    for entry in (checks_raw or ()):
        if not isinstance(entry, Mapping) or not _nonempty_str(entry.get("context")):
            raise Unknown("main protection check entry is malformed")
        ctx = str(entry["context"])
        raw_app = entry.get("app_id")
        if raw_app is not None and type(raw_app) is not int:
            raise Unknown("main protection app_id is malformed")
        app_id = None if raw_app in (None, -1) else raw_app
        if app_id is not None and app_id <= 0:
            raise Unknown("main protection app_id is invalid")
        if ctx in app_ids:
            if app_ids[ctx] != app_id:
                raise Unknown("main protection repeats a context with conflicting app_id")
            continue
        order.append(ctx)
        app_ids[ctx] = app_id
    for entry in (ctxs_raw or ()):
        if not _nonempty_str(entry):
            raise Unknown("main protection context entry is malformed")
        if entry not in app_ids:
            order.append(entry)
            app_ids[entry] = None
    if not order:
        raise Unknown("main protection declares no required status checks")
    if any(ctx in ROUND_CTXS.values() for ctx in order):
        raise Unknown("a round verdict cannot be a required protection context")
    return tuple(order), app_ids


def _validate_observation_meta(summary: object, slug: str) -> tuple[int, str, tuple[Mapping[str, object], ...],
                                                                    dict[tuple[int, int], Mapping[str, object]]]:
    """Verify frozen .check-ci.json repository, PR, rows and captured runs before joining live Actions."""
    if not isinstance(summary, BuildSummary):
        raise Unknown("build summary is invalid")
    obs = summary.ci_observation
    if obs is None or summary.ci_mode not in ("full", "round"):
        raise Unknown("frozen CI observation is missing")
    if obs.get("mode") != summary.ci_mode:
        raise Unknown("frozen CI observation mode conflicts with summary")
    if obs.get("repository") != slug:
        raise Unknown("frozen CI observation repository does not match expected slug")
    pr_num = obs.get("pr")
    if not _pos_int(pr_num):
        raise Unknown("frozen CI observation lacks a valid PR number")
    pr_obj = obs.get("pull_request")
    if not isinstance(pr_obj, Mapping) or pr_obj.get("number") != pr_num or pr_obj.get("draft") is True:
        raise Unknown("frozen CI observation pull_request is missing, draft or mismatched")
    base_obj, head_obj = pr_obj.get("base"), pr_obj.get("head")
    if not isinstance(base_obj, Mapping) or not isinstance(head_obj, Mapping):
        raise Unknown("frozen CI observation pull_request lacks base or head")
    base_ref = base_obj.get("ref")
    if base_ref != "main":
        raise Unknown("pull request does not target main")
    if _repo_name(base_obj.get("repo")) != slug or _repo_name(head_obj.get("repo")) != slug:
        raise Unknown("pull request repository does not match expected slug")
    if head_obj.get("sha") is not None and head_obj.get("sha") != summary.tested:
        raise Unknown("frozen CI observation pull_request head does not match tested commit")
    raw_rows = obs.get("rows")
    if not isinstance(raw_rows, list) or not raw_rows:
        raise Unknown("frozen CI observation rows are missing or empty")
    rows: list[Mapping[str, object]] = []
    for r in raw_rows:
        if (not isinstance(r, Mapping) or not _nonempty_str(r.get("name"))
                or r.get("bucket") not in OBS_BUCKETS
                or (r.get("link") is not None and not isinstance(r.get("link"), str))):
            raise Unknown("frozen CI observation row is malformed")
        rows.append(r)
    raw_runs = obs.get("runs")
    if not isinstance(raw_runs, Mapping):
        raise Unknown("frozen CI observation runs map is missing or malformed")
    runs: dict[tuple[int, int], Mapping[str, object]] = {}
    for k, val in raw_runs.items():
        m = RUN_KEY_RE.fullmatch(k) if isinstance(k, str) else None
        if not m or not isinstance(val, Mapping):
            raise Unknown("frozen CI observation runs entry is malformed")
        rid, att = int(m.group(1)), int(m.group(2))
        r_obj, j_obj = val.get("run"), val.get("jobs")
        if (not isinstance(r_obj, Mapping) or r_obj.get("id") != rid or r_obj.get("run_attempt") != att
                or not isinstance(j_obj, list) or not all(isinstance(j, Mapping) for j in j_obj)):
            raise Unknown("frozen CI observation run snapshot is malformed")
        if (_repo_name(r_obj.get("repository")) != slug or _repo_name(r_obj.get("head_repository")) != slug
                or r_obj.get("head_sha") != summary.tested or r_obj.get("event") != "pull_request"):
            raise Unknown("frozen CI observation run snapshot does not belong to this PR head")
        cp._check_pr_metadata(dict(r_obj), base_ref, pr_num)
        runs[rid, att] = val
    return pr_num, base_ref, tuple(rows), runs


def _parse_capture_entry(entry: object, slug: str, head: str) -> dict[str, object]:
    if not isinstance(entry, Mapping):
        raise Unknown("supplied pr_runs capture entry is malformed")
    for k in ("repository", "slug"):
        if entry.get(k) is not None and entry.get(k) != slug:
            raise Unknown("supplied pr_runs capture repository does not match expected slug")
    for k in ("head", "head_sha"):
        if entry.get(k) is not None and entry.get(k) != head:
            raise Unknown("supplied pr_runs capture head does not match tested commit")
    out: dict[str, object] = {}
    for field in ("run_id", "attempt", "job_id"):
        v = entry.get(field)
        if v is not None:
            if not _pos_int(v):
                raise Unknown("supplied pr_runs capture %s is invalid" % field)
            out[field] = v
    jobs = entry.get("jobs")
    if jobs is not None:
        if isinstance(jobs, (str, bytes)) or not isinstance(jobs, Sequence) or not jobs:
            raise Unknown("supplied pr_runs capture jobs list is empty or malformed")
        names: list[str] = []
        for j in jobs:
            if not _nonempty_str(j) or j in names:
                raise Unknown("supplied pr_runs capture jobs entry is invalid or duplicated")
            names.append(j)
        out["jobs"] = tuple(names)
    return out


def _parse_pr_runs(pr_runs: Mapping[str, object] | Sequence[object] | None, slug: str,
                   head: str, ci_mode: str) -> dict[str, dict[str, object]]:
    if pr_runs is None:
        return {}
    caps: dict[str, dict[str, object]] = {}
    if isinstance(pr_runs, Mapping):
        for ctx, entry in pr_runs.items():
            if not _nonempty_str(ctx):
                raise Unknown("supplied pr_runs capture context name is invalid")
            caps[str(ctx)] = _parse_capture_entry(entry, slug, head)
    elif isinstance(pr_runs, Sequence) and not isinstance(pr_runs, (str, bytes)):
        for entry in pr_runs:
            if not isinstance(entry, Mapping) or not _nonempty_str(entry.get("context")):
                raise Unknown("supplied pr_runs capture entry lacks context")
            ctx = str(entry["context"])
            parsed = _parse_capture_entry(entry, slug, head)
            if ctx in caps and caps[ctx] != parsed:
                raise Unknown("conflicting supplied pr_runs captures for context")
            caps[ctx] = parsed
    else:
        raise Unknown("supplied pr_runs capture is malformed")
    if MAC_ROUND_CTX in caps:
        raise Unknown("a round verdict grants no protection credit")
    if ci_mode == "full" and ROUND_CTX in caps:
        raise Unknown("full-mode capture carries round-only pr_runs entry")
    return caps


def _normalize_live_rows(api: ca.Actions, head: str) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    """Read and normalize live check runs (latest) and combined commit statuses on HEAD."""
    check_rows: list[dict[str, object]] = []
    for raw in api.check_runs(head, "latest"):
        name, status, conc = raw.get("name"), raw.get("status"), raw.get("conclusion")
        if not _nonempty_str(name) or status not in CHECK_STATUSES:
            raise Unknown("live check run is malformed")
        if status == "completed":
            if conc not in CHECK_BUCKETS:
                raise Unknown("live check run has an unrecognized conclusion")
            bucket = CHECK_BUCKETS[conc]
        else:
            bucket = "pending"
        app = raw.get("app") if isinstance(raw.get("app"), Mapping) else {}
        app_slug = app.get("slug") if isinstance(app.get("slug"), str) else ""
        app_id = app.get("id") if _pos_int(app.get("id")) else None
        out = raw.get("output") if isinstance(raw.get("output"), Mapping) else {}
        out_text = " ".join(str(out.get(k) or "") for k in ("title", "summary")).strip()
        details_url = raw.get("details_url") if isinstance(raw.get("details_url"), str) else ""
        html_url = raw.get("html_url") if isinstance(raw.get("html_url"), str) else ""
        check_rows.append({
            "kind": "check_run", "id": raw["id"], "name": name, "status": status, "conclusion": conc,
            "bucket": bucket, "app_slug": app_slug, "app_id": app_id, "output_text": out_text,
            "details_url": details_url, "html_url": html_url, "link": details_url or html_url, "raw": raw,
        })
    status_rows: list[dict[str, object]] = []
    seen_ctx: set[str] = set()
    for raw in api.statuses(head):
        ctx, state = raw.get("context"), raw.get("state")
        if not _nonempty_str(ctx) or state not in STATUS_BUCKETS:
            raise Unknown("live commit status is malformed")
        if ctx in seen_ctx:
            raise Unknown("live commit statuses repeat a context")
        seen_ctx.add(ctx)
        link = raw.get("target_url") if isinstance(raw.get("target_url"), str) else ""
        desc = raw.get("description") if isinstance(raw.get("description"), str) else ""
        status_rows.append({
            "kind": "status", "id": raw["id"], "name": ctx, "status": "pending" if state == "pending" else "completed",
            "conclusion": state, "bucket": STATUS_BUCKETS[state], "link": link, "desc": desc, "raw": raw,
        })
    return check_rows, status_rows


def _check_run_job_link(row: Mapping[str, object], slug: str) -> tuple[int, int, str]:
    """Extract and cross-check (run_id, job_id, link) from a GitHub Actions check run."""
    details_url, html_url = str(row["details_url"]), str(row["html_url"])
    parsed: list[tuple[int, int, str]] = []
    for url in (details_url, html_url):
        if not url:
            continue
        rid, jid = _verify_actions_link(url, slug, want_job=True)
        parsed.append((rid, jid, url))
    if not parsed:
        raise Unknown("check run lacks a GitHub Actions job URL")
    if len(parsed) == 2 and parsed[0][:2] != parsed[1][:2]:
        raise Unknown("check run details_url and html_url disagree")
    run_id, job_id, link = parsed[0]
    if job_id != row["id"]:
        raise Unknown("check run job URL disagrees with check run id")
    return run_id, job_id, link


def _verify_run_owner(run: Mapping[str, object], slug: str, head: str, workflow: str,
                      pr_num: int, base_ref: str) -> int:
    """Verify repository, event, head SHA, workflow path, PR binding and completed status of a live Actions run."""
    if _repo_name(run.get("repository")) != slug or _repo_name(run.get("head_repository")) != slug:
        raise Unknown("Actions run belongs to another repository")
    if run.get("event") != "pull_request" or run.get("path") != workflow:
        raise Unknown("Actions run does not match expected pull_request workflow")
    if run.get("head_sha") != head:
        raise Unknown("Actions run belongs to another commit")
    if run.get("status") != "completed":
        raise Unknown("Actions run has not completed")
    cp._check_pr_metadata(dict(run), base_ref, pr_num)
    return int(run["run_attempt"])


def _verify_check_job_steps(run: Mapping[str, object], jobs: Sequence[Mapping[str, object]], head: str,
                            run_id: int, attempt: int, job_id: int) -> str:
    """Verify check.yml's attempt jobs, timestamps, bookend steps and single executed check step."""
    if any(j.get("name") in (CARRIED_CHECK_NAME, MAC_ROUND_CTX) for j in jobs):
        raise Unknown("required context check is a carried or round surrogate")
    if any(j.get("status") != "completed" for j in jobs):
        raise Unknown("check.yml run has an unfinished job")
    same_name = [j for j in jobs if j.get("name") == "check"]
    if len(same_name) != 1 or same_name[0].get("id") != job_id:
        raise Unknown("check job does not match a single job in the latest run attempt")
    job = same_name[0]
    if (job.get("head_sha") != head or job.get("run_id") != run_id or job.get("run_attempt") != attempt
            or job.get("status") != "completed" or job.get("conclusion") != "success"):
        raise Unknown("check job did not succeed in the latest run attempt")
    if not ca.at(run.get("run_started_at")) <= ca.at(job.get("started_at")) <= ca.at(job.get("completed_at")):
        raise Unknown("check job timestamps do not belong to its run attempt")
    steps = job.get("steps")
    if not isinstance(steps, list) or not steps or not all(isinstance(s, Mapping) for s in steps):
        raise Unknown("check job lacks step evidence")
    if any(s.get("name") == CARRIED_CHECK_STEP for s in steps):
        raise Unknown("required context check is a carried surrogate")
    if not all(any(s.get("name") == bn and s.get("status") == "completed" and s.get("conclusion") == "success"
                   for s in steps) for bn in ("Set up job", "Complete job")):
        raise Unknown("check job bookend steps did not succeed")
    exec_steps = [s for s in steps if s.get("name") in CHECK_EXECUTED_STEPS]
    if any(s.get("status") != "completed" or s.get("conclusion") not in GREEN_CONCLUSIONS
           for s in exec_steps):
        raise Unknown("check job executed step did not succeed")
    passed_exec = [str(s["name"]) for s in exec_steps if s.get("conclusion") == "success"]
    if len(passed_exec) != 1:
        raise Unknown("check job did not execute a genuine check step")
    return passed_exec[0]


def _is_benign_check_sibling(rid: int, snap: Mapping[str, object],
                             live_run_number: int, live_run_id: int) -> bool:
    """Whether an extra check.yml snapshot in obs_runs is an older completed non-competing run (e.g. draft)."""
    sr = snap["run"]
    if sr.get("status") != "completed" or sr.get("conclusion") not in GREEN_CONCLUSIONS:
        return False
    if not _pos_int(sr.get("run_number")) or (sr["run_number"], rid) >= (live_run_number, live_run_id):
        return False
    for j in snap["jobs"]:
        if j.get("name") in ("check", CARRIED_CHECK_NAME, MAC_ROUND_CTX):
            return False
        if j.get("status") not in (None, "completed") or j.get("conclusion") not in GREEN_CONCLUSIONS:
            return False
    return True


def _is_earlier_round(snap: Mapping[str, object]) -> bool:
    """Whether a captured check.yml attempt is a completed green round that ran no `check` of its own."""
    names = [j.get("name") for j in snap["jobs"]]
    return (snap["run"].get("status") == "completed" and snap["run"].get("conclusion") == "success"
            and names.count(MAC_ROUND_CTX) == 1 and "check" not in names and CARRIED_CHECK_NAME not in names
            and all(j.get("status") == "completed" and j.get("conclusion") in GREEN_CONCLUSIONS for j in snap["jobs"]))


def _verify_check_capture(obs_rows: Sequence[Mapping[str, object]],
                          obs_runs: Mapping[tuple[int, int], Mapping[str, object]],
                          pr_run_caps: Mapping[str, Mapping[str, object]],
                          live_run: Mapping[str, object],
                          live_jobs: Sequence[Mapping[str, object]],
                          slug: str, head: str, run_id: int, attempt: int, job_id: int) -> None:
    """Cross-check live verified `check` against frozen observation rows, snapshots and supplied pr_runs."""
    for row in obs_rows:
        if row["name"] == "check" and row.get("link"):
            if _verify_actions_link(row["link"], slug, want_job=True) != (run_id, job_id):
                raise Unknown("captured check link disagrees with live check job")
    for (rid, _att), snap in obs_runs.items():
        if rid != run_id and snap["run"].get("path") == cp.MAIN_WORKFLOW:
            if not _is_benign_check_sibling(rid, snap, int(live_run["run_number"]), run_id):
                raise Unknown("captured check run snapshot conflicts with live check run")
    cap_atts = [att for rid, att in obs_runs if rid == run_id]
    if cap_atts:
        for att in cap_atts:
            sr = obs_runs[run_id, att]["run"]
            if (sr.get("head_sha") != head or _repo_name(sr.get("repository")) != slug
                    or _repo_name(sr.get("head_repository")) != slug
                    or sr.get("event") != "pull_request" or sr.get("path") != cp.MAIN_WORKFLOW):
                raise Unknown("captured check run snapshot conflicts with live check run")
        snap = obs_runs[run_id, max(cap_atts)]
        # A full check may rerun a round's own run whole: the capture then holds only the round's attempt, and the
        # later attempt's `check` was proved live. The round's attempt lends no credit, so nothing more is read of it.
        earlier_round = max(cap_atts) < attempt and _is_earlier_round(snap)
        if max(cap_atts) != attempt and not earlier_round:
            raise Unknown("captured check attempt conflicts with live check attempt")
        if not earlier_round and snap["run"].get("status") == "completed":
            if (snap["run"].get("run_number") != live_run.get("run_number")
                    or snap["run"].get("conclusion") != "success"):
                raise Unknown("captured completed check snapshot conflicts with live check run")
            if any(j.get("name") in (CARRIED_CHECK_NAME, MAC_ROUND_CTX) for j in snap["jobs"]):
                raise Unknown("captured check run snapshot shows a carried or round surrogate")
            for j in snap["jobs"]:
                if (j.get("status") != "completed" or j.get("conclusion") not in GREEN_CONCLUSIONS
                        or j.get("run_id") != run_id
                        or not _pos_int(j.get("run_attempt")) or j["run_attempt"] > attempt
                        or j.get("head_sha") != head):
                    raise Unknown("captured completed check snapshot has an invalid or failing job")
            named_check = [j for j in snap["jobs"] if j.get("name") == "check"]
            if (len(named_check) != 1 or named_check[0].get("id") != job_id
                    or named_check[0].get("run_attempt") != attempt
                    or named_check[0].get("conclusion") != "success"):
                raise Unknown("captured completed check snapshot conflicts with live check job")
            if "steps" in named_check[0]:
                csteps = named_check[0]["steps"]
                if not isinstance(csteps, list) or not all(isinstance(s, Mapping) for s in csteps):
                    raise Unknown("captured completed check snapshot has malformed steps")
                if any(s.get("name") == CARRIED_CHECK_STEP for s in csteps):
                    raise Unknown("captured check run snapshot shows a carried surrogate")
    cap = pr_run_caps.get("check")
    if cap:
        if (cap.get("run_id") not in (None, run_id) or cap.get("attempt") not in (None, attempt)
                or cap.get("job_id") not in (None, job_id)):
            raise Unknown("supplied pr_runs capture for check conflicts with live check job")
        if cap.get("jobs") is not None:
            live_names = {j.get("name") for j in live_jobs if isinstance(j.get("name"), str)}
            if "check" not in cap["jobs"] or any(jn not in live_names for jn in cap["jobs"]):
                raise Unknown("supplied pr_runs capture jobs for check conflict with live check jobs")


def _verify_genuine_check(api: ca.Actions, slug: str, head: str, pr_num: int, base_ref: str,
                          check_rows: Sequence[Mapping[str, object]], status_rows: Sequence[Mapping[str, object]],
                          obs_rows: Sequence[Mapping[str, object]],
                          obs_runs: Mapping[tuple[int, int], Mapping[str, object]],
                          pr_run_caps: Mapping[str, Mapping[str, object]],
                          req_app_id: int | None) -> CheckProof:
    """Independently prove a genuine successful full `check` job and its executed step on HEAD."""
    if any(r["name"] == "check" and r["bucket"] in ("fail", "cancel", "skipping") for r in obs_rows):
        raise Unknown("captured observation records a non-passing check context")
    if any(r["name"] == MAC_ROUND_CTX for r in obs_rows) and not any(r["name"] == "check" for r in obs_rows):
        raise Unknown("round verdict check (round) grants no protection credit")
    if any(r["name"] == "check" for r in status_rows):
        raise Unknown("commit status cannot stand in for Actions check job")
    matched = [r for r in check_rows if r["name"] == "check"]
    if not matched:
        if any(r["name"] == MAC_ROUND_CTX for r in check_rows):
            raise Unknown("round verdict check (round) grants no protection credit")
        raise Unknown("required context check is missing on HEAD")
    if len(matched) != 1:
        raise Unknown("required context check has multiple check runs on HEAD")
    cr = matched[0]
    if cr["status"] != "completed" or cr["conclusion"] != "success":
        raise Unknown("required context check did not succeed on HEAD")
    if cr["app_slug"] != GITHUB_ACTIONS_APP:
        raise Unknown("required context check is not from github-actions app")
    if req_app_id is not None and cr["app_id"] != req_app_id:
        raise Unknown("required context check app_id does not match protection")
    if _is_carried_desc(cr["output_text"]):
        raise Unknown("required context check is a carried surrogate")
    run_id, job_id, link = _check_run_job_link(cr, slug)
    run = api.run(run_id)
    attempt = _verify_run_owner(run, slug, head, cp.MAIN_WORKFLOW, pr_num, base_ref)
    if run.get("conclusion") != "success":
        raise Unknown("check.yml run did not succeed")
    siblings = api.runs("check.yml", "pull_request", head_sha=head)
    seen_self = False
    for sib in siblings:
        if (_repo_name(sib.get("repository")) != slug or _repo_name(sib.get("head_repository")) != slug
                or sib.get("path") != cp.MAIN_WORKFLOW):
            raise Unknown("check.yml run belongs to another repository or workflow")
        if sib.get("status") != "completed":
            raise Unknown("a check.yml run on HEAD is still pending")
        if sib["id"] == run_id:
            if (sib.get("run_attempt") != attempt or sib.get("run_number") != run["run_number"]
                    or sib.get("conclusion") != "success"):
                raise Unknown("check.yml run changed or did not succeed")
            seen_self = True
        elif (sib["run_number"], sib["id"]) > (run["run_number"], run["id"]):
            raise Unknown("a newer check.yml run on HEAD supersedes check")
    if not seen_self:
        raise Unknown("check run is absent from check.yml pull_request runs on HEAD")
    live_jobs = api.jobs(run_id, attempt)
    executed_step = _verify_check_job_steps(run, live_jobs, head, run_id, attempt, job_id)
    _verify_check_capture(obs_rows, obs_runs, pr_run_caps, run, live_jobs, slug, head, run_id, attempt, job_id)
    return CheckProof(
        run_id=run_id, run_attempt=attempt, job_id=job_id, check_run_id=int(cr["id"]),
        job_name="check", executed_step=executed_step, app_slug=str(cr["app_slug"]),
        workflow_path=cp.MAIN_WORKFLOW, link=link,
    )


def _merge_alias_captures(pr_run_caps: Mapping[str, Mapping[str, object]],
                          aliases: Sequence[str]) -> tuple[int | None, int | None, tuple[str, ...] | None]:
    """Cross-check and merge pr_runs entries across all matched aliases, refusing any conflict."""
    run_ids: set[int] = set()
    attempts: set[int] = set()
    jobs_sets: list[tuple[str, ...]] = []
    for name in aliases:
        cap = pr_run_caps.get(name)
        if not cap:
            continue
        if cap.get("job_id") is not None:
            raise Unknown("aggregate Linux capture unexpectedly specifies a job_id")
        if cap.get("run_id") is not None:
            run_ids.add(int(cap["run_id"]))
        if cap.get("attempt") is not None:
            attempts.add(int(cap["attempt"]))
        if cap.get("jobs") is not None:
            jobs_sets.append(tuple(cap["jobs"]))
    if len(run_ids) > 1:
        raise Unknown("conflicting run ids across Linux context aliases")
    if len(attempts) > 1:
        raise Unknown("conflicting attempts across Linux context aliases")
    if len(jobs_sets) > 1 and any(set(js) != set(jobs_sets[0]) for js in jobs_sets[1:]):
        raise Unknown("conflicting job lists across Linux context aliases")
    return (next(iter(run_ids)) if run_ids else None,
            next(iter(attempts)) if attempts else None,
            jobs_sets[0] if jobs_sets else None)


def _pick_linux_status(ci_mode: str, slug: str, check_rows: Sequence[Mapping[str, object]],
                       status_rows: Sequence[Mapping[str, object]]) -> tuple[str, Mapping[str, object], bool, int | None]:
    """Select the judged Linux status row under check_ci's round rules, refusing conflicts and non-red verdicts."""
    if any(r["name"] in LINUX_CTX_ALIASES for r in check_rows):
        raise Unknown("Linux aggregate check run conflicts with commit status")
    by_ctx = {str(r["name"]): r for r in status_rows}
    if "check-linux" in by_ctx:
        raise Unknown("unexpected bare check-linux commit status on HEAD")
    full_row, round_row = by_ctx.get(LINUX_CTX), by_ctx.get(ROUND_CTX)
    has_live_round_pass = False
    round_pass_run_id: int | None = None
    if ci_mode == "full":
        if round_row is not None:
            if round_row["bucket"] != "pass":
                raise Unknown("round Linux status contradicts full-mode capture")
            if _is_carried_desc(round_row["desc"]):
                raise Unknown("round Linux status is carried or forwarded")
            has_live_round_pass = True
            if round_row["link"]:
                round_pass_run_id = _verify_actions_link(round_row["link"], slug, want_job=False)[0]
        if full_row is None:
            raise Unknown("required context %s is missing on HEAD" % LINUX_CTX)
        judged_as, status_row = LINUX_CTX, full_row
    else:
        if full_row is not None and round_row is not None:
            if full_row["bucket"] == "pass":
                raise Unknown("required context %s is passing on HEAD" % LINUX_CTX)
            raise Unknown("conflicting full and round Linux statuses on HEAD")
        if round_row is not None:
            judged_as, status_row = ROUND_CTX, round_row
        elif full_row is not None:
            judged_as, status_row = LINUX_CTX, full_row
        else:
            raise Unknown("required Linux context is missing on HEAD")
    if status_row["bucket"] == "pass":
        if judged_as == ROUND_CTX:
            raise Unknown("round verdict check-linux: round grants no protection credit")
        raise Unknown("required Linux context is no longer red on HEAD")
    if status_row["bucket"] != "fail":
        raise Unknown("required Linux context did not end in failure on HEAD")
    if _is_carried_desc(status_row["desc"]):
        raise Unknown("Linux status is carried or forwarded")
    return judged_as, status_row, has_live_round_pass, round_pass_run_id


def _is_benign_linux_sibling(rid: int, snap: Mapping[str, object], ci_mode: str,
                             live_run_number: int, live_run_id: int,
                             round_pass_run_id: int | None) -> bool:
    """Whether an extra check-linux.yml snapshot in obs_runs is a benign no-op or prior passing round run."""
    sr = snap["run"]
    if (sr.get("status") != "completed" or sr.get("conclusion") not in GREEN_CONCLUSIONS
            or not _pos_int(sr.get("run_number"))):
        return False
    jobs = snap["jobs"]
    if (not jobs or any(j.get("status") not in (None, "completed")
                        or j.get("conclusion") not in GREEN_CONCLUSIONS for j in jobs)):
        return False
    is_noop = all(
        j.get("name") in LINUX_NOOP_JOBS
        and (j.get("name") == "trigger" or j.get("conclusion") == "skipped")
        for j in jobs
    )
    if is_noop:
        return True
    return (ci_mode == "full" and round_pass_run_id is not None and rid == round_pass_run_id
            and sr.get("conclusion") == "success"
            and (sr["run_number"], rid) < (live_run_number, live_run_id))


def _verify_linux_snapshot(obs_runs: Mapping[tuple[int, int], Mapping[str, object]], slug: str, head: str,
                           ci_mode: str, run_id: int, attempt: int, run: Mapping[str, object],
                           live_jobs: Sequence[Mapping[str, object]],
                           cap_jobs: tuple[str, ...] | None,
                           round_pass_run_id: int | None) -> Mapping[str, object] | None:
    """Cross-check S19's captured run snapshot and supplied pr_runs job list against live Actions."""
    for (rid, _att), snap in obs_runs.items():
        if rid != run_id and snap["run"].get("path") == cp.PR_WORKFLOW:
            if not _is_benign_linux_sibling(rid, snap, ci_mode, int(run["run_number"]), run_id, round_pass_run_id):
                raise Unknown("captured Linux run snapshot conflicts with live run")
    cap_atts = [att for rid, att in obs_runs if rid == run_id]
    captured_run: Mapping[str, object] | None = None
    if cap_atts:
        for att in cap_atts:
            sr = obs_runs[run_id, att]["run"]
            if (sr.get("head_sha") != head or _repo_name(sr.get("repository")) != slug
                    or _repo_name(sr.get("head_repository")) != slug
                    or sr.get("event") != "pull_request" or sr.get("path") != cp.PR_WORKFLOW):
                raise Unknown("captured Linux run snapshot conflicts with live run")
        if max(cap_atts) != attempt:
            raise Unknown("captured Linux run attempt is stale")
        captured_run = obs_runs[run_id, attempt]
        if captured_run["run"].get("status") == "completed":
            if (captured_run["run"].get("run_number") != run.get("run_number")
                    or captured_run["run"].get("conclusion") != run.get("conclusion")):
                raise Unknown("captured completed Linux run conflicts with live run")
    live_job_names = {j.get("name") for j in live_jobs if isinstance(j.get("name"), str)}
    if cap_jobs is not None:
        if not cap_jobs or any(jn not in live_job_names for jn in cap_jobs):
            raise Unknown("supplied pr_runs capture jobs do not match live run jobs")
        if captured_run is not None and captured_run["run"].get("status") == "completed":
            cap_snap_names = {j.get("name") for j in captured_run["jobs"] if isinstance(j.get("name"), str)}
            if any(jn not in cap_snap_names for jn in cap_jobs):
                raise Unknown("supplied pr_runs capture jobs conflict with captured run snapshot")
    return captured_run


def _resolve_linux_aggregate(api: ca.Actions, summary: BuildSummary, slug: str, pr_num: int, base_ref: str,
                             check_rows: Sequence[Mapping[str, object]], status_rows: Sequence[Mapping[str, object]],
                             obs_rows: Sequence[Mapping[str, object]],
                             obs_runs: Mapping[tuple[int, int], Mapping[str, object]],
                             pr_run_caps: Mapping[str, Mapping[str, object]],
                             req_app_id: int | None) -> tuple[ResolvedRun, int | None]:
    """Resolve the red Linux aggregate status under check_ci's round rules and cross-check all aliases."""
    head, ci_mode = summary.tested, str(summary.ci_mode)
    judged_as, status_row, has_live_round_pass, round_pass_run_id = _pick_linux_status(
        ci_mode, slug, check_rows, status_rows,
    )
    if req_app_id is not None:
        raw_app = status_row["raw"].get("app") if isinstance(status_row["raw"], Mapping) else None
        if not isinstance(raw_app, Mapping) or raw_app.get("id") != req_app_id:
            raise Unknown("Linux status app_id does not match protection")
    run_id, _ = _verify_actions_link(status_row["link"], slug, want_job=False)
    if round_pass_run_id == run_id:
        raise Unknown("round Linux status conflicts with failing Linux run")
    agg_targets = [t for t in summary.targets if t.name in LINUX_CTX_ALIASES]
    if not agg_targets:
        raise Unknown("summary records no failing Linux aggregate target")
    if judged_as == ROUND_CTX and any(t.name == LINUX_CTX for t in agg_targets):
        raise Unknown("summary names full Linux context while HEAD only has round status")
    if judged_as == LINUX_CTX and any(t.name == ROUND_CTX for t in agg_targets):
        raise Unknown("summary names round Linux context while HEAD has full status")
    for t in agg_targets:
        if t.link is not None and _verify_actions_link(t.link, slug, want_job=False)[0] != run_id:
            raise Unknown("summary link disagrees with live Linux status run id")
    seen_obs_linux = False
    for row in obs_rows:
        if row["name"] not in LINUX_CTX_ALIASES:
            continue
        if ci_mode == "full" and row["name"] == ROUND_CTX:
            if row["bucket"] != "pass":
                raise Unknown("captured observation mixes full mode with round Linux row")
            if not has_live_round_pass:
                raise Unknown("captured round Linux row has no matching live round status")
            if row.get("link"):
                obs_round_rid = _verify_actions_link(row["link"], slug, want_job=False)[0]
                if obs_round_rid != round_pass_run_id:
                    raise Unknown("captured round Linux row link disagrees with live round status")
            continue
        seen_obs_linux = True
        if judged_as == ROUND_CTX and row["name"] == LINUX_CTX:
            raise Unknown("captured observation names full Linux context while HEAD only has round status")
        if judged_as == LINUX_CTX and row["name"] == ROUND_CTX:
            raise Unknown("captured observation names round Linux context while HEAD has full status")
        if row["bucket"] != "fail":
            raise Unknown("captured observation does not record Linux context failing")
        if row.get("link") and _verify_actions_link(row["link"], slug, want_job=False)[0] != run_id:
            raise Unknown("captured Linux row link disagrees with live status run id")
    if not seen_obs_linux:
        raise Unknown("captured observation lacks a failing Linux row")
    cap_run_id, cap_attempt, cap_jobs = _merge_alias_captures(pr_run_caps, LINUX_CTX_ALIASES)
    if cap_run_id is not None and cap_run_id != run_id:
        raise Unknown("supplied pr_runs capture run id disagrees with live Linux status run id")
    run = api.run(run_id)
    attempt = _verify_run_owner(run, slug, head, cp.PR_WORKFLOW, pr_num, base_ref)
    if run.get("conclusion") != "failure":
        raise Unknown("Linux Actions run did not conclude in failure")
    if cap_attempt is not None and cap_attempt != attempt:
        raise Unknown("supplied pr_runs capture attempt disagrees with live run attempt")
    verified_round_run_id: int | None = None
    if ci_mode == "full" and round_pass_run_id is not None:
        round_run = api.run(round_pass_run_id)
        _verify_run_owner(round_run, slug, head, cp.PR_WORKFLOW, pr_num, base_ref)
        if (round_run.get("conclusion") != "success" or not _pos_int(round_run.get("run_number"))
                or (round_run["run_number"], round_pass_run_id) >= (run["run_number"], run_id)):
            raise Unknown("prior round Linux run is invalid or does not precede failing full run")
        verified_round_run_id = round_pass_run_id
    live_jobs = api.jobs(run_id, attempt)
    if any(j.get("status") != "completed" for j in live_jobs):
        raise Unknown("Linux run attempt has an unfinished job")
    captured_run = _verify_linux_snapshot(
        obs_runs, slug, head, ci_mode, run_id, attempt, run, live_jobs, cap_jobs, verified_round_run_id,
    )
    matched_aliases = tuple(dict.fromkeys([
        judged_as, *(t.name for t in agg_targets),
        *(str(r["name"]) for r in obs_rows
          if r["name"] in LINUX_CTX_ALIASES and not (ci_mode == "full" and r["name"] == ROUND_CTX)),
        *(a for a in LINUX_CTX_ALIASES if a in pr_run_caps),
    ]))
    return ResolvedRun(
        context=LINUX_CTX, judged_as=judged_as, aliases=matched_aliases, run_id=run_id, attempt=attempt,
        captured_jobs=cap_jobs or (), target_url=str(status_row["link"]),
        captured_run=_plain_json(captured_run) if captured_run is not None else None,
        run=_plain_json(run), jobs=tuple(_plain_json(j) for j in live_jobs),
        status_row=_plain_json(status_row["raw"]),
    ), verified_round_run_id


def _is_prior_round_child_pass(row: Mapping[str, object], slug: str, round_pass_run_id: int | None,
                               *, is_live: bool) -> bool:
    """Whether a passing child check run or obs_row belongs to the verified prior passing round run."""
    if round_pass_run_id is None:
        return False
    if is_live:
        if (row["status"] != "completed" or row["conclusion"] != "success"
                or row["app_slug"] != GITHUB_ACTIONS_APP):
            return False
        rid, _jid, _link = _check_run_job_link(row, slug)
        return rid == round_pass_run_id
    if row["bucket"] != "pass" or not row.get("link"):
        return False
    rid, _jid = _verify_actions_link(row["link"], slug, want_job=True)
    return rid == round_pass_run_id


def _resolve_one_child(child_name: str, slug: str, head: str, resolved_run: ResolvedRun,
                       check_rows: Sequence[Mapping[str, object]], obs_rows: Sequence[Mapping[str, object]],
                       stargets: Sequence[SummaryTarget], pr_run_caps: Mapping[str, Mapping[str, object]],
                       live_jobs_by_id: Mapping[int, Mapping[str, object]],
                       cap_jobs_by_id: Mapping[int, Mapping[str, object]], cap_done: bool,
                       round_pass_run_id: int | None = None) -> ResolvedChild:
    """Resolve one failing child suite target independently to one exact Actions job."""
    m = SUITE_JOB_RE.fullmatch(child_name)
    prior_live: list[Mapping[str, object]] = []
    live_matches: list[Mapping[str, object]] = []
    for r in check_rows:
        if r["name"] != child_name:
            continue
        if _is_prior_round_child_pass(r, slug, round_pass_run_id, is_live=True):
            prior_live.append(r)
        else:
            live_matches.append(r)
    if len(prior_live) > 1:
        raise Unknown("child suite %s has multiple prior round check runs on HEAD" % child_name)
    if len(live_matches) != 1:
        raise Unknown("child suite %s does not resolve to one exact check run on HEAD" % child_name)
    cr = live_matches[0]
    if cr["status"] != "completed" or cr["conclusion"] != "failure":
        raise Unknown("child suite %s is not failing on HEAD" % child_name)
    if cr["app_slug"] != GITHUB_ACTIONS_APP:
        raise Unknown("child suite %s is not from github-actions app" % child_name)
    c_run_id, c_job_id, link = _check_run_job_link(cr, slug)
    for t in stargets:
        if t.link is not None and _verify_actions_link(t.link, slug, want_job=True) != (c_run_id, c_job_id):
            raise Unknown("summary link for %s conflicts with live child job" % child_name)
    for row in obs_rows:
        if row["name"] != child_name:
            continue
        if _is_prior_round_child_pass(row, slug, round_pass_run_id, is_live=False):
            continue
        if row["bucket"] != "fail":
            raise Unknown("captured observation does not record failing child %s failing" % child_name)
        if row.get("link") and _verify_actions_link(row["link"], slug, want_job=True) != (c_run_id, c_job_id):
            raise Unknown("captured link for %s conflicts with live child job" % child_name)
    cap = pr_run_caps.get(child_name)
    if cap:
        if (cap.get("run_id") not in (None, c_run_id) or cap.get("job_id") not in (None, c_job_id)
                or cap.get("attempt") not in (None, resolved_run.attempt)):
            raise Unknown("supplied pr_runs capture for %s conflicts with live child job" % child_name)
        if cap.get("jobs") is not None:
            if child_name not in cap["jobs"]:
                raise Unknown("supplied pr_runs capture jobs for %s omits child" % child_name)
            live_names = {j.get("name") for j in resolved_run.jobs if isinstance(j.get("name"), str)}
            if any(jn not in live_names for jn in cap["jobs"]):
                raise Unknown("supplied pr_runs capture jobs for %s conflict with live attempt jobs" % child_name)
            if cap_done:
                cap_names = {j.get("name") for j in resolved_run.captured_run["jobs"]
                             if isinstance(j, Mapping) and isinstance(j.get("name"), str)}
                if any(jn not in cap_names for jn in cap["jobs"]):
                    raise Unknown("supplied pr_runs capture jobs for %s conflict with captured run snapshot" % child_name)
    if c_run_id != resolved_run.run_id:
        raise Unknown("child suite %s belongs to a different run than the Linux aggregate" % child_name)
    if sum(1 for j in resolved_run.jobs if j.get("name") == child_name) != 1:
        raise Unknown("child suite %s does not resolve to one exact job in live attempt" % child_name)
    job = live_jobs_by_id.get(c_job_id)
    if (job is None or job.get("name") != child_name or job.get("head_sha") != head
            or job.get("run_id") != c_run_id or job.get("run_attempt") != resolved_run.attempt
            or job.get("status") != "completed" or job.get("conclusion") != "failure"):
        raise Unknown("child suite %s does not match a failing job in the latest attempt" % child_name)
    if c_job_id in cap_jobs_by_id:
        cj = cap_jobs_by_id[c_job_id]
        if (cj.get("name") != child_name or cj.get("run_id") != c_run_id
                or cj.get("run_attempt") != resolved_run.attempt):
            raise Unknown("captured job snapshot for %s conflicts with live child job" % child_name)
        if cap_done and cj.get("conclusion") != "failure":
            raise Unknown("captured completed job snapshot for %s was not failing" % child_name)
    elif cap_done:
        raise Unknown("failing child %s is missing from captured completed run snapshot" % child_name)
    return ResolvedChild(
        name=child_name, matrix_id=m.group(1), run_id=c_run_id, job_id=c_job_id,
        attempt=resolved_run.attempt, check_run_id=int(cr["id"]), link=link,
        occurrences=len(stargets), check_run=_plain_json(cr["raw"]), job=_plain_json(job),
    )


def _resolve_children(summary: BuildSummary, slug: str, resolved_run: ResolvedRun,
                      check_rows: Sequence[Mapping[str, object]], status_rows: Sequence[Mapping[str, object]],
                      obs_rows: Sequence[Mapping[str, object]],
                      pr_run_caps: Mapping[str, Mapping[str, object]],
                      round_pass_run_id: int | None = None) -> tuple[ResolvedChild, ...]:
    """Resolve each failing `suite (<id>)` child independently from the aggregate and refuse unrelated reds."""
    for row in status_rows:
        if row["bucket"] in ("fail", "cancel") and row["name"] != resolved_run.judged_as:
            raise Unknown("unrelated failing commit status on HEAD")
    for row in obs_rows:
        if (row["bucket"] in ("fail", "cancel") and row["name"] not in LINUX_CTX_ALIASES
                and not SUITE_JOB_RE.fullmatch(str(row["name"]))):
            raise Unknown("captured observation records an unrelated failing check")
    for row in check_rows:
        if row["bucket"] in ("fail", "cancel"):
            if not SUITE_JOB_RE.fullmatch(str(row["name"])):
                raise Unknown("unrelated failing check run on HEAD")
            if row["conclusion"] != "failure":
                raise Unknown("child suite check run did not end in failure")
            if row["app_slug"] != GITHUB_ACTIONS_APP:
                raise Unknown("child suite check run is not from github-actions app")
    summary_by_child: dict[str, list[SummaryTarget]] = {}
    for t in summary.targets:
        if t.name in LINUX_CTX_ALIASES:
            continue
        if not SUITE_JOB_RE.fullmatch(t.name):
            raise Unknown("red summary target is not a comparable Linux context or suite")
        summary_by_child.setdefault(t.name, []).append(t)
    obs_red_children = [str(r["name"]) for r in obs_rows
                        if r["bucket"] in ("fail", "cancel") and SUITE_JOB_RE.fullmatch(str(r["name"]))]
    live_red_children = [str(r["name"]) for r in check_rows
                         if r["bucket"] == "fail" and SUITE_JOB_RE.fullmatch(str(r["name"]))]
    child_order = list(dict.fromkeys([*summary_by_child, *obs_red_children, *live_red_children]))
    if not child_order:
        raise Unknown("no failing Linux suite child job found on HEAD")
    live_jobs_by_id = {j["id"]: j for j in resolved_run.jobs if isinstance(j, Mapping) and _pos_int(j.get("id"))}
    cap_jobs_by_id: dict[int, Mapping[str, object]] = {}
    cap_done = False
    if resolved_run.captured_run is not None:
        cap_done = resolved_run.captured_run["run"].get("status") == "completed"
        for j in resolved_run.captured_run["jobs"]:
            if isinstance(j, Mapping) and _pos_int(j.get("id")):
                cap_jobs_by_id[int(j["id"])] = j
    children = tuple(_resolve_one_child(
        child_name, slug, summary.tested, resolved_run, check_rows, obs_rows,
        summary_by_child.get(child_name, ()), pr_run_caps, live_jobs_by_id, cap_jobs_by_id, cap_done,
        round_pass_run_id=round_pass_run_id,
    ) for child_name in child_order)
    child_ids = {c.job_id for c in children}
    for j in resolved_run.jobs:
        if j.get("conclusion") not in GREEN_CONCLUSIONS and j.get("id") not in child_ids:
            raise Unknown("Linux run attempt has an unaccounted non-green job")
    if cap_done:
        cap_fail_ids = {jid for jid, cj in cap_jobs_by_id.items()
                        if cj.get("conclusion") not in GREEN_CONCLUSIONS}
        if cap_fail_ids != child_ids:
            raise Unknown("captured completed run failing jobs disagree with live failing children")
    if resolved_run.captured_jobs and any(c.name not in resolved_run.captured_jobs for c in children):
        raise Unknown("failing child suite is missing from supplied pr_runs jobs list")
    return children


def _verify_other_required(req: str, check_rows: Sequence[Mapping[str, object]],
                           status_rows: Sequence[Mapping[str, object]],
                           obs_rows: Sequence[Mapping[str, object]],
                           pr_run_caps: Mapping[str, Mapping[str, object]],
                           slug: str, req_app_id: int | None) -> None:
    """Verify any additional required context beyond `check` and `ci/circleci: check-linux` passed genuinely."""
    if any(r["name"] == req and r["bucket"] in ("fail", "cancel", "skipping") for r in obs_rows):
        raise Unknown("captured observation records a non-passing required context %s" % req)
    matched = [r for r in (*check_rows, *status_rows) if r["name"] == req]
    if not matched:
        raise Unknown("required context %s is missing on HEAD" % req)
    for r in matched:
        if r["kind"] == "check_run" and _is_carried_desc(r["output_text"]):
            raise Unknown("required context %s is carried" % req)
        if r["kind"] == "status" and _is_carried_desc(r["desc"]):
            raise Unknown("required context %s is carried or forwarded" % req)
        if r["bucket"] != "pass":
            raise Unknown("required context %s is not passing on HEAD" % req)
        if req_app_id is not None:
            got_app = r["app_id"] if r["kind"] == "check_run" else (
                r["raw"].get("app", {}).get("id") if isinstance(r["raw"].get("app"), Mapping) else None
            )
            if got_app != req_app_id:
                raise Unknown("required context %s app_id does not match protection" % req)
    cap = pr_run_caps.get(req)
    if cap:
        if cap.get("attempt") is not None or cap.get("jobs") is not None or len(matched) != 1:
            raise Unknown("supplied pr_runs capture for %s cannot be verified" % req)
        if cap.get("run_id") is not None or cap.get("job_id") is not None:
            rid, jid = _verify_actions_link(matched[0]["link"], slug, want_job=(matched[0]["kind"] == "check_run"))
            if cap.get("run_id") not in (None, rid) or cap.get("job_id") not in (None, jid):
                raise Unknown("supplied pr_runs capture for %s conflicts with live context" % req)


def resolve_red_context(
    api: ca.Actions,
    wt: str | Path | cp.GitRepo,
    summary: BuildSummary,
    *,
    required: Sequence[str] | None = None,
    pr_runs: Mapping[str, object] | Sequence[object] | None = None,
) -> ResolvedContext:
    """Join S48's validated summary and S19's capture to O's protection and live Actions runs on A (S49)."""
    if not isinstance(api, ca.Actions):
        raise Unknown("Actions provider is invalid")
    slug = api.slug
    try:
        repo = wt if type(wt) is cp.GitRepo else cp.GitRepo(wt, api.until)
        pr_num, base_ref, obs_rows, obs_runs = _validate_observation_meta(summary, slug)
        req_contexts, req_app_ids = _read_protection_at(repo, summary.observed_main, required)
        obs_contexts = summary.ci_observation.get("contexts")
        if not isinstance(obs_contexts, list) or set(obs_contexts) != set(req_contexts):
            raise Unknown("captured CI contexts do not match protection at observed main")
        if any(c in ROUND_CTXS.values() for c in summary.ci_passed_contexts):
            raise Unknown("round verdict grants no protection credit")
        if any(c not in req_contexts for c in summary.ci_passed_contexts):
            raise Unknown("passing summary context is not required by protection at observed main")
        if LINUX_CTX not in req_contexts:
            raise Unknown("protection at observed main does not require %s" % LINUX_CTX)
        pr_run_caps = _parse_pr_runs(pr_runs, slug, summary.tested, str(summary.ci_mode))
        check_rows, status_rows = _normalize_live_rows(api, summary.tested)
        if any(r["bucket"] == "pending" for r in (*check_rows, *status_rows)):
            raise Unknown("a peer check on HEAD is still pending")
        if any(r["name"] == CARRIED_CHECK_NAME for r in (*check_rows, *obs_rows)):
            raise Unknown("required context check is a carried surrogate")
        check_proof: CheckProof | None = None
        judged: dict[str, str] = {}
        if "check" in req_contexts:
            check_proof = _verify_genuine_check(
                api, slug, summary.tested, pr_num, base_ref,
                check_rows, status_rows, obs_rows, obs_runs, pr_run_caps, req_app_ids["check"],
            )
            judged["check"] = "check"
        resolved_run, round_pass_run_id = _resolve_linux_aggregate(
            api, summary, slug, pr_num, base_ref,
            check_rows, status_rows, obs_rows, obs_runs, pr_run_caps, req_app_ids[LINUX_CTX],
        )
        judged[LINUX_CTX] = resolved_run.judged_as
        for req in req_contexts:
            if req not in ("check", LINUX_CTX):
                _verify_other_required(req, check_rows, status_rows, obs_rows, pr_run_caps, slug, req_app_ids[req])
                judged[req] = req
        children = _resolve_children(
            summary, slug, resolved_run, check_rows, status_rows, obs_rows, pr_run_caps,
            round_pass_run_id=round_pass_run_id,
        )
        known_cap_keys = set(req_contexts) | set(LINUX_CTX_ALIASES) | {c.name for c in children}
        if any(k not in known_cap_keys for k in pr_run_caps):
            raise Unknown("supplied pr_runs capture names an unmatched context")
    except (ca.Unknown, cp.Unknown) as e:
        raise Unknown(str(e)) from None
    return ResolvedContext(
        summary=summary, slug=slug, pr_number=pr_num, base_ref=base_ref, ci_mode=str(summary.ci_mode),
        required_contexts=req_contexts, judged_contexts=MappingProxyType(judged),
        check_proof=check_proof, red_runs=(resolved_run,), children=children,
    )


# A run's own identity. `pull_requests` is left out: it follows the PR, so a push elsewhere moves it under a settled run.
RUN_IDENTITY = ("id", "run_number", "run_attempt", "event", "path", "head_sha", "head_branch", "created_at",
                "run_started_at", "status", "conclusion")
# check-linux.yml's exits for a label event that starts no share and posts nothing, each its step's only line.
LABEL_EXITS = (
    r"%(sha)s already has check-linux \((?:success|failure|error)\) from a run: label event spends nothing",
    r"%(sha)s already has its round verdict \((?:success|failure)\) from a run: spends nothing",
    r"skipped \u2014 held, no check asked",
    r"skipped \u2014 held, ask is pinned to [0-9a-f]{12}, not %(sha12)s",
    r"\S+ is at [0-9a-f]{40} now, not %(sha)s: its own run judges it",
    r"\S+ is gone: nothing to judge",
)
# The full road's lines on the way to a whole share that carried nothing.
ZERO_CARRY_RE = re.compile(
    r"check-linux: (?:nothing carried from [0-9a-f]{8} \(.+\)|no judge worktree of origin/main: nothing carried"
    r"|run \d+ ended (?:failure|error) as this head began to wait: its own share runs)", re.ASCII)


@dataclass(frozen=True)
class PRSuite:
    job: dict[str, object]
    setup: cl.Setup
    profile: cp.SideRecord


@dataclass(frozen=True)
class PRAttempt:
    context: ResolvedContext
    run: dict[str, object]
    jobs: tuple[dict[str, object], ...]
    suites: tuple[PRSuite, ...]   # all children, including successes; failing jobs are never reduced to one
    control_digests: Mapping[str, str]


def _attempt_names(jobs: Sequence[dict], run: dict) -> dict[str, dict]:
    names: dict[str, dict] = {}
    for j in jobs:
        name = j.get("name")
        if (not isinstance(name, str) or name in names or not _pos_int(j.get("id"))
                or (j.get("run_id"), j.get("run_attempt"), j.get("head_sha"))
                != (run["id"], run["run_attempt"], run["head_sha"])
                or j.get("status") != "completed"):
            raise Unknown("PR attempt has duplicate, unfinished or foreign jobs")
        names[name] = j
    if len({j["id"] for j in jobs}) != len(jobs):
        raise Unknown("PR attempt has duplicate job ids")
    return names


def _attempt_log(api: ca.Actions, job: dict, snapshot: Mapping | None = None) -> ca.Log:
    logs = (snapshot or {}).get("logs", {})
    if not isinstance(logs, Mapping):
        raise Unknown("captured job logs did not read")
    saved = logs.get(str(job["id"]))
    if snapshot is not None and job.get("conclusion") == "failure" and saved is None:
        raise Unknown("captured failing job log is missing")
    if saved is not None:
        if (not isinstance(saved, Mapping) or not isinstance(saved.get("text"), str)
                or hashlib.sha256(saved["text"].encode("utf-8")).hexdigest() != saved.get("sha256")):
            raise Unknown("captured job log is absent or unread")
        return ca.Log(job, saved["text"], saved["sha256"])
    return api.log(job["id"], job["run_id"], job["run_attempt"], job)


def _control_step(api: ca.Actions, job: dict, name: str, ctx: ResolvedContext,
                  snapshot: Mapping | None = None) -> tuple[cl.Step, str]:
    got = _attempt_log(api, job, snapshot)
    steps = cl.split_steps(job, got.text)
    step = steps.get(name)
    if step is None or step.conclusion != "success" or job.get("conclusion") != "success":
        raise Unknown("PR control step did not succeed")
    env = cl._run_env(step)
    if any(env.get(k) != v for k, v in {"REPO": ctx.slug, "SHA": ctx.summary.tested,
                                       "PR": str(ctx.pr_number)}.items()):
        raise Unknown("PR control log belongs to another repository, head or PR")
    if job["name"] == "trigger":
        cl.read_checkout(job, steps, workflow="pr", runner_class=cl._runner_class(job, steps["Set up job"]),
                         repo=ctx.slug, expected_sha=ctx.summary.tested)
    return step, got.sha256


def _same_run(a: Mapping, b: Mapping) -> bool:
    return all(a.get(k) == b.get(k) for k in RUN_IDENTITY)


def _base_seen_after(created: int, ctx: ResolvedContext, snapshot: Mapping) -> str | None:
    """A tip of the base branch read after CREATED: the merge's own read, else the failing pass's."""
    if _pos_num(snapshot.get("captured_at")) and snapshot["captured_at"] >= created and snapshot.get("base_tip"):
        return snapshot["base_tip"]
    failed = ctx.summary.ci_failed_at   # stamped before that pass read observed_main
    if failed is not None and ctx.summary.observed_main and cp._utc_epoch(failed) >= created:
        return ctx.summary.observed_main
    return None


def _label_noop(api: ca.Actions, run: dict, ctx: ResolvedContext, repo: cp.GitRepo, snapshot: Mapping) -> bool:
    if run["run_attempt"] != 1:
        return False   # a rerun with skipped jobs cannot erase an earlier share or post
    names = _attempt_names(api.jobs(run["id"], run["run_attempt"]), run)
    if set(names) != LINUX_NOOP_JOBS or any(
            j.get("conclusion") != "skipped" for n, j in names.items() if n != "trigger"):
        return False
    if any(s.get("conclusion") != "skipped" for j in names.values() if j.get("conclusion") == "skipped"
           for s in j.get("steps") or ()):
        return False
    if names["trigger"].get("conclusion") == "skipped":
        return True   # no step of any job executed, so no share or replacement verdict
    # The selected merge's workflow is audited below. A later trigger owes a base read after its own creation too:
    # otherwise a changed workflow could print the old no-op line while posting a replacement verdict silently.
    created = ca.at(run["created_at"])
    tip = _base_seen_after(created, ctx, snapshot)
    if tip is None or not snapshot.get("merge"):
        return False
    parents = repo.parents(snapshot["merge"])
    if len(parents) != 2 or parents[1] != run["head_sha"]:
        return False
    base = parents[0]
    if any(t <= created for t in repo.edit_times(base, tip, cp.PR_WORKFLOW)):
        return False
    step, _ = _control_step(api, names["trigger"], "scope, then run here, trigger or report", ctx)
    env = cl._run_env(step)
    return (env.get("ACTION") in ("labeled", "unlabeled")
            and env.get("RUN_URL") == "https://github.com/%s/actions/runs/%s" % (ctx.slug, run["id"])
            and len(step.body) == 1 and any(
                re.fullmatch("check-linux: " + line % {"sha": ctx.summary.tested, "sha12": ctx.summary.tested[:12]},
                             step.body[0]) for line in LABEL_EXITS))


def _pr_siblings(api: ca.Actions, ctx: ResolvedContext, selected: dict, repo: cp.GitRepo, snapshot: Mapping) -> None:
    rows = api.runs("check-linux.yml", "pull_request", head_sha=ctx.summary.tested)
    if sum(r["id"] == selected["id"] for r in rows) != 1:
        raise Unknown("selected PR run is missing from its complete listing")
    for r in rows:
        _verify_run_owner(r, ctx.slug, ctx.summary.tested, cp.PR_WORKFLOW, ctx.pr_number, ctx.base_ref)
        if r["id"] == selected["id"]:
            if any(r.get(k) != selected.get(k) for k in ("run_number", "run_attempt", "status", "conclusion")):
                raise Unknown("selected PR run changed while it was listed")
        elif r["run_number"] == selected["run_number"]:
            raise Unknown("PR sibling run numbers are ambiguous")
        elif r["run_number"] >= selected["run_number"]:
            if r.get("conclusion") not in GREEN_CONCLUSIONS or not _label_noop(api, r, ctx, repo, snapshot):
                raise Unknown("a newer PR run may replace the selected verdict")
        elif r["run_attempt"] > 1 and ca.at(r.get("run_started_at")) >= ca.at(selected.get("run_started_at")):
            raise Unknown("an older PR run was rerun after the selected one")   # a rerun keeps its run number


def _verify_pr_controls(api: ca.Actions, ctx: ResolvedContext, red: ResolvedRun,
                        names: Mapping[str, dict], suites: Mapping[str, dict]) -> Mapping[str, str]:
    """Reconcile the executed share, rather than the requested mode, with the trigger and actual gather post."""
    if red.judged_as not in (LINUX_CTX, ROUND_CTX):
        raise Unknown("PR execution context is not a Linux verdict")
    is_round = red.judged_as == ROUND_CTX
    trigger, td = _control_step(api, names["trigger"], "scope, then run here, trigger or report", ctx, red.captured_run)
    env = cl._run_env(trigger)
    if env.get("RUN_URL") != red.target_url or env.get("BASE") != ctx.base_ref:
        raise Unknown("PR trigger log does not bind this run and base")
    prefix = "check-linux: " + ("round " if is_round else "") + "on GitHub Actions: "
    matrices = [s[len(prefix):] for s in trigger.body if s.startswith(prefix)]
    try:
        ids = json.loads(matrices[0]) if len(matrices) == 1 else None
    except (ValueError, RecursionError):
        ids = None
    if (not isinstance(ids, list) or not ids or not all(isinstance(i, str) and cp.ID_RE.fullmatch(i) for i in ids)
            or len(set(ids)) != len(ids) or {"suite (%s)" % i for i in ids} != set(suites)):
        raise Unknown("PR trigger matrix differs from attempt inventory")
    # Empty BEFORE bypasses the audited full workflow's carry block, so no refused-carry diagnostic is emitted.
    zero = env.get("BEFORE") == "" or any(ZERO_CARRY_RE.fullmatch(s) for s in trigger.body)
    if is_round:
        zero = any(s in (
            "check-linux: round — carried 0 of %d" % len(ids),
            "check-linux: round — the earlier heads' verdicts did not read: the round's whole scope runs",
            "check-linux: round — what the round leaves out did not read: its whole scope runs",
        ) for s in trigger.body) and not any(s.startswith("SKIP ") for s in trigger.body)
    if not zero:
        raise Unknown("PR trigger has no proved zero carry")
    gather, gd = _control_step(api, names["gather"], "post check-linux", ctx, red.captured_run)
    ge = cl._run_env(gather)
    if (ge.get("RESULT") != "failure" or ge.get("URL") != red.target_url
            or ge.get("COUNT", "") not in ("", "0")
            or (ge.get("ROUND") == "true") != is_round
            or [s for s in gather.body if s.startswith(("check-linux: failure, ", "check-linux: success, "))]
            != ["check-linux: failure, " + (red.status_row.get("description") or "")]):
        raise Unknown("PR gather did not post this attempt's red verdict")
    return MappingProxyType({"trigger": td, "gather": gd})


def validate_pr_attempt(api: ca.Actions, wt: str | Path | cp.GitRepo, ctx: ResolvedContext) -> PRAttempt:
    """S50: prove one whole PR attempt, read-only. Give this the S49 result from this same bounded Actions reader.

    Every selected and passing suite owes checkout, tools and workflow proof. S52 still owes shard equivalence,
    suite exits and cases. An incomplete capture, supersession or failed-only rerun is Unknown, never partial credit.
    """
    if not isinstance(api, ca.Actions) or not isinstance(ctx, ResolvedContext) or api.slug != ctx.slug:
        raise Unknown("PR attempt context is invalid")
    try:
        until = min(api.until, wt.until) if type(wt) is cp.GitRepo and wt.until is not None else api.until
        repo = cp.GitRepo(wt.wt if type(wt) is cp.GitRepo else wt, until, keep=True)   # every suite is on one commit
        if len(ctx.red_runs) != 1:
            raise Unknown("PR attempt needs one red run")
        red = ctx.red_runs[0]
        run = api.run(red.run_id)
        _verify_run_owner(run, ctx.slug, ctx.summary.tested, cp.PR_WORKFLOW, ctx.pr_number, ctx.base_ref)
        if not _same_run(run, red.run) or run["run_attempt"] != red.attempt:
            raise Unknown("PR run or latest attempt changed")
        snap = red.captured_run
        if (not isinstance(snap, Mapping) or snap.get("merge_unknown") or not snap.get("merge")
                or not snap.get("base_tip") or not _pos_num(snap.get("captured_at"))
                or snap["captured_at"] < cp._utc_epoch(run["created_at"])
                or snap["run"].get("status") != "completed"):
            raise Unknown("PR capture lacks a complete run and bound merge")
        if not _same_run(snap["run"], run):
            raise Unknown("captured PR run identity changed")
        _pr_siblings(api, ctx, run, repo, snap)
        jobs = api.jobs(red.run_id, red.attempt)
        names = _attempt_names(jobs, run)
        _attempt_names(snap["jobs"], snap["run"])
        if (sorted(jobs, key=lambda j: j["id"]) != sorted(red.jobs, key=lambda j: j["id"])
                or sorted(jobs, key=lambda j: j["id"]) != sorted(snap["jobs"], key=lambda j: j["id"])):
            raise Unknown("PR capture and attempt inventory disagree")
        if red.captured_jobs and set(red.captured_jobs) != set(names):
            raise Unknown("supplied capture omits attempt jobs")
        attempts = api.attempts(red.run_id)
        if (len(attempts) != red.attempt or attempts[-1]["run_attempt"] != red.attempt
                or any(attempts[-1].get(k) != run.get(k) for k in
                       ("run_number", "status", "conclusion", "run_started_at", "head_sha"))):
            raise Unknown("PR latest attempt changed")
        began = ca.at(attempts[-1].get("run_started_at"))
        old = {tuple(j.get(k) for k in ("name", "runner_id", "runner_name", "started_at", "completed_at", "conclusion"))
               for a in attempts[:-1] for j in api.jobs(red.run_id, a["run_attempt"])}
        for j in jobs:
            if j.get("conclusion") != "skipped" and (
                    not began <= ca.at(j.get("started_at")) <= ca.at(j.get("completed_at"))
                    or tuple(j.get(k) for k in ("name", "runner_id", "runner_name", "started_at", "completed_at", "conclusion")) in old):
                raise Unknown("PR attempt mixes jobs retained from an earlier attempt")
        suites = {n: j for n, j in names.items() if SUITE_JOB_RE.fullmatch(n)}
        if (not suites or set(names) - set(suites) != {"trigger", "gather", "supersede"}
                or names["supersede"].get("conclusion") not in ("success", "skipped")
                or any(j.get("conclusion") not in ("success", "failure") for j in suites.values())):
            raise Unknown("PR attempt has unexplained, missing or non-green children")
        failed = {j["id"] for j in suites.values() if j["conclusion"] == "failure"}
        if not failed or failed != {c.job_id for c in ctx.children}:
            raise Unknown("PR attempt failures disagree with resolved child checks")
        control_digests = _verify_pr_controls(api, ctx, red, names, suites)
        proofs = []
        for name, j in sorted(suites.items()):
            got = _attempt_log(api, j, snap)
            setup = cl.read_setup(j, got.text, run=run, expected_sha=ctx.summary.tested, sha256=got.sha256)
            steps = cl.split_steps(j, got.text)
            action = [m.group(1) for s in steps["Set up job"].body
                      if (m := re.fullmatch(r"Download action repository 'actions/checkout@v4' \(SHA:([0-9a-f]{40})\)", s))]
            profile = cp.verify_pr(repo, run, j, SUITE_JOB_RE.fullmatch(name).group(1), slug=ctx.slug,
                                   pr_number=ctx.pr_number, base_ref=ctx.base_ref,
                                   captured_base=snap.get("captured_base"), captured_merge=snap["merge"],
                                   base_tip=snap["base_tip"], checkout_action_sha=action[0] if len(action) == 1 else None)
            proofs.append(PRSuite(copy.deepcopy(j), setup, profile))
        _pr_siblings(api, ctx, run, repo, snap)
        if not _same_run(api.run(red.run_id), run):
            raise Unknown("PR run changed during validation")
        api._left()
        return PRAttempt(ctx, copy.deepcopy(run), tuple(copy.deepcopy(jobs)), tuple(proofs),
                         control_digests)
    except (ca.Unknown, cp.Unknown, cl.Unknown) as e:
        raise Unknown(str(e)) from None
