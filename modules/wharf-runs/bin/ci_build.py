"""Validate a build's frozen CI check summary at A (park-wakes-redo S48).

Internal, never a command: S49, S50 and S52 build on it. Reads S19's frozen check output through
`check_compare.Run.read`, reconciles its commands and coverage with the committed check lines at A and O, requires
every local input's recorded passing exit, TSV row and log, and refuses partial, skipped, cached, unrun, missing or
contradictory evidence. A contract command CI never covers and check does not run here is named in `unrun`, never
counted as passed: the caller judges it. A parsed summary identifies red CI targets only; local refusals in `check_compare` and
`main_red.stands` remain untouched.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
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
