"""Closed-key-list sanitizer and publisher for fleet record refs (evolve-any-node-build S7).

Every record class that leaves a host onto `refs/regatta/records/<host>` passes through usage-report's
confidential fence and a closed key list (R11): no finding's words, `why`, path, session id, login, title,
or word hash of the asks ledger. Usage day CSVs drop `title` and `account`, normalize `project` to its repo
key, and replace `session` with an HMAC keyed by a secret that stays on its host.
Typed publisher-host fields use the same neutral marker as the fleet ref's suffix.

Classes whose rows name no repo, worktree or project (`PLACELESS_RECORDS`: ops, gate, asks runs, probes,
coverage, fence.log, ci-usage, asks themes) are cut to their closed key list and judged for confidential
words and embedded paths, so having a confidential scope does not drop every row of them.
"""
from __future__ import annotations

import contextlib
import csv
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import secrets
import tempfile
import zlib
from pathlib import Path
from typing import Any, Callable, Iterable

DEFAULT_WINDOW_DAYS = 14
REVIEW_WINDOW_DAYS = 8
PUBLISH_EVERY = dt.timedelta(hours=6)
SIZE_WARN_BYTES = 100 * 1024 * 1024

REVIEW_RECORDS = frozenset({"review-gate.jsonl", "build-review.jsonl"})

EXTRA_RECORD_NAMES = (
    "ops.jsonl",
    "ops-verdicts.jsonl",
    "intake.jsonl",
    "intake-state.json",
    "ci-usage.json",
    "gate.jsonl",
    "fence.log",
    "aurora/evolve/probes.jsonl",
    "aurora/evolve/coverage.jsonl",
    "plumb/asks/asks.jsonl",
    "plumb/asks/themes.json",
    "plumb/asks/runs.jsonl",
    "plumb/asks/overrules.jsonl",
)

SHORT_SESSION_RECORDS = frozenset({"plumb/asks/asks.jsonl", "plumb/asks/overrules.jsonl"})

PUBLISH_RECORDS = (
    "build-review.jsonl",
    "review-gate.jsonl",
    "limit-changes.jsonl",
    "branch-sessions.jsonl",
    *EXTRA_RECORD_NAMES,
)

# Classes whose rows name no repo/worktree/project (or carry per-entry scopes/repos inside a container).
PLACELESS_RECORDS = frozenset({
    "ops.jsonl",
    "gate.jsonl",
    "fence.log",
    "ci-usage.json",
    "aurora/evolve/probes.jsonl",
    "aurora/evolve/coverage.jsonl",
    "plumb/asks/runs.jsonl",
    "plumb/asks/themes.json",
})

JSON_OBJECT_RECORDS = frozenset({
    "intake-state.json",
    "ci-usage.json",
    "plumb/asks/themes.json",
})

# What a copy says of itself, for its reader (S8): {"left_out": classes that did not read here, "calls" for the day files,
# "window": the days it holds, "held": rows of new sessions wait for a source that did not read, "torn": classes with a line that does not parse, which
# no copy carries}. Names of this file's own lists alone, never a count.
COPY_FILE = "copy.json"
VERDICTS = "ops-verdicts.jsonl"   # the one record a torn line of which wakes its reader

PUBLISHED_CSV_FIELDS = (
    "day", "host", "source", "session", "project", "model", "effort", "skill", "agent",
    "entry", "calls", "input", "output", "cache_read", "cache_write_5m", "cache_write_1h",
    "calls_over_200k", "calls_over_400k", "cost", "first", "last", "branch",
)

# A path-like prefix in a published string leaf: never allowed on a fleet ref (R11).
PATHISH_RE = re.compile(r"(?:^|[\s(\[\"'=,:`<|])(?:~/|/[A-Za-z])")
DAY_RE = re.compile(r"^\d{4}-\d\d-\d\d$")
_HASHED_THEME_RE = re.compile(r"t[0-9a-f]{6}")   # asks' HASHED: a theme id made of hashed words, no model slug
ISO_TS_RE = re.compile(r"^\d{4}-\d\d-\d\d[T ]")

# Closed key sets per class
_DIFF_KEYS = ("added", "removed", "files")
_READER_KEYS = ("role", "cli", "model", "effort")
_PAIR_KEYS = ("id", "opus", "jev", "took", "jev_label", "jev_model")
_SIZE_PAIR_KEYS = ("code", "tests", "version")
_REVIEW_ROAD_KEYS = ("lane", "tier", "build_loop", "round_cap", "reviewer", "code_review")
_LINK_KEYS = (
    "original_id", "parent_original_id", "relation", "build_tip",
    "landed_head", "fix_blob", "fix_kind", "pr_ref",
)

_REVIEW_GATE_SCALARS = (
    "ts", "branch", "project", "reviewer", "code_review", "opus_ok", "opus_usd",
    "opus_served", "jev_usd", "secs", "jev_took", "phase", "head", "merge_id",
    "run", "band", "split_band", "band_version", "judge_path", "audit",
    "landing_road", "split_landing_road", "split_cap",
    "hold_cause", *_LINK_KEYS,
)

_BUILD_REVIEW_SCALARS = (
    "branch", "project", "started", "ended", "outcome", "phase", "agent", "kind",
    "grants", "since_round", "continued", "continue_trailer", "tip",
    "hold_cause", "loop_band", "loop_bands", "loop_split_band", "loop_split_bands",
    "loop_split_unread", "band", "split_band", "split_cap", "band_version",
    "landing_road", "split_landing_road", "ts", "at", "since", "found", "added",
    "growth", "rules", "mode", "action", *_LINK_KEYS,
)

_BUILD_ROUND_SCALARS = (
    "round", "tip", "at", "reviewed", "reviewers", "raised", "found", "open_s1",
    "fixed", "left", "check", "bar", "at_bar", "wrong", "source", "added",
    "added_tip", "trailer", "cap", "band", "split_band", "split_cap", "band_version",
    "judge_path", "audit", "merge_id", "turns", "landing_road",
    "split_landing_road",
)

_DIVERGE_KEYS = ("rules", "mode", "action", "since", "found", "added", "growth", "kind", "ts", "at")
_NARROW_KEYS = ("cap", "split_cap", "found", "fixed", "left", "ok")
_COVERAGE_SUB_KEYS = ("band", "split_band", "band_version", "landing_road", "split_landing_road", "ok")

_LIMIT_KEYS = ("ts", "at", "host", "key", "verb", "word", "old", "new", "repository", "project")
_LOGIN_GRANT_KEY_TAIL = "login-grant"
_SHIPPED_REF_RE = re.compile(
    r"(?:PR[ #]?[0-9]{1,7}|#[0-9]{1,7}|[A-Za-z0-9._-]{1,40}/[A-Za-z0-9._-]{1,40}#[0-9]{1,7}|[0-9a-f]{7,40})"
)
_BRANCH_SESSION_KEYS = ("ts", "repo", "branch", "kind", "agent", "source")
_GATE_KEYS = ("ts", "host", "caller", "site", "provider", "model", "model_served", "source", "items", "status", "cost_usd", "ms")

_OPS_TOP = ("as_of", "host", "partial", "took_s", "registry")
_OPS_SUBS = {
    "queue": ("pending", "live", "by_priority", "queued_s"),
    "slots": ("busy", "max"),
    "load": ("per_core", "cores"),
    "mem": ("avail", "swap_gb", "rate"),
    "token": ("plan", "project"),
    "cost": ("week_list", "week_effective", "window"),
}
_OPS_BUDGET_KEYS = ("state", "used", "cap", "unit", "share", "week_used")

_OPS_VERDICT_KEYS = (
    "ts", "key", "repo", "bound_of", "number", "kind", "author", "scope", "event", "dry", "laid",
    "rung", "would", "pass", "takeable", "unlabel", "unlabelled", "labelled_before", "published",
    "importance", "urgency", "cost", "clarity", "gate_cost_usd", "run_cost_usd", "target",
    "armed", "days", "live", "held", "latent", "fixed", "bound", "over", "unsorted",
    "filed", "filed_week", "forgotten", "moved", "expired", "amends", "pr",
)
_OPS_LABEL_KEYS = ("importance", "urgency", "cost", "clarity")

_INTAKE_KEYS = (
    "seen", "repo", "slug", "scope", "event", "state", "updated", "created", "number",
    "comment", "kind", "label", "author", "class_id", "issue_class", "outcome",
    "latent", "held",
)

_CI_USAGE_ACCT_KEYS = ("state", "month_used", "week_used", "net_amount", "unit")
_ASKS_KEYS = ("id", "date", "ts", "week", "project", "sieve", "target", "kind", "level", "detect", "by", "theme")
_ASKS_RUN_KEYS = (
    "ts", "days", "prompts", "machine", "fenced_sessions", "labelled_by", "gate_calls",
    "cost_usd", "matched", "match_retried", "relabelled", "overrules",
)
_OVERRULE_KEYS = ("id", "date", "week", "channel", "kind", "project")


def extra_record_sources(log_dir: Path) -> dict[str, Path]:
    """{name: path} for the ops, intake, asks, gate, fence, CI and Evolve logs."""
    asks_dir = Path(os.environ.get("ASKS_STATE") or (log_dir / "plumb" / "asks"))
    evolve_dir = Path(os.environ.get("EVOLVE_STATE") or (log_dir / "aurora" / "evolve"))
    gate_path = Path(os.environ.get("GATE_LOG") or (log_dir / "gate.jsonl"))
    return {
        "ops.jsonl": log_dir / "ops.jsonl",
        "ops-verdicts.jsonl": log_dir / "ops-verdicts.jsonl",
        "intake.jsonl": log_dir / "intake.jsonl",
        "intake-state.json": log_dir / "intake-state.json",
        "ci-usage.json": log_dir / "ci-usage.json",
        "gate.jsonl": gate_path,
        "fence.log": log_dir / "fence.log",
        "aurora/evolve/probes.jsonl": evolve_dir / "probes.jsonl",
        "aurora/evolve/coverage.jsonl": evolve_dir / "coverage.jsonl",
        "plumb/asks/asks.jsonl": asks_dir / "asks.jsonl",
        "plumb/asks/themes.json": asks_dir / "themes.json",
        "plumb/asks/runs.jsonl": asks_dir / "runs.jsonl",
        "plumb/asks/overrules.jsonl": asks_dir / "overrules.jsonl",
    }


def load_or_create_secret(path: Path, create: bool = True) -> bytes:
    """Load this host's HMAC secret; exclusively create if absent, refuse malformed existing files."""
    def read_secret():
        raw = path.read_text(encoding="utf-8").strip()
        if not re.fullmatch(r"[0-9a-fA-F]{64}", raw):
            raise ValueError("malformed host session secret")
        return raw.encode("ascii")

    try:
        return read_secret()
    except FileNotFoundError:
        pass
    fresh = secrets.token_hex(32)
    if not create:
        return fresh.encode("ascii")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Whole under another name first, then linked into place: a full disk or a kill leaves no torn secret behind,
    # and link refuses an existing name, so the first of two writers wins.
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".tmp-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="ascii") as fh:
            os.fchmod(fh.fileno(), 0o600)
            fh.write(fresh + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.link(tmp, str(path))
        return fresh.encode("ascii")
    except FileExistsError:
        return read_secret()
    finally:
        with contextlib.suppress(OSError):
            os.unlink(tmp)


def hash_session(secret: bytes, session_id: str) -> str:
    """Host-keyed HMAC of a session id so sessions count apart without exposing any session id."""
    if not isinstance(session_id, str) or not session_id:
        return ""
    digest = hmac.new(secret, session_id.encode("utf-8", "surrogatepass"), hashlib.sha256).hexdigest()[:24]
    return "s:" + digest


def _is_scalar(v: Any) -> bool:
    return v is None or isinstance(v, (bool, int, float, str))


def _pick_scalars(d: dict[str, Any], keys: tuple[str, ...]) -> dict[str, Any]:
    return {k: d[k] for k in keys if k in d and _is_scalar(d[k])}


def _pick_int_map(d: Any) -> dict[str, int] | None:
    if not isinstance(d, dict):
        return None
    out = {str(k): v for k, v in d.items() if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool)}
    return out


def _pick_str_list(v: Any) -> list[str] | None:
    if not isinstance(v, list):
        return None
    return [x for x in v if isinstance(x, str)]


def _normalize_repo_key(val: Any, repo_key_fn: Callable[[str], str | None]) -> str | None:
    """Use the supplied ownership resolver; an unresolved value has no publishable repository key."""
    if not isinstance(val, str) or not val.strip():
        return None
    s = val.strip()
    if s in ("?", "-"):
        return None
    key = repo_key_fn(s)
    if key and not key.startswith(("/", "~")):
        return key
    return None


def record_lines(text: str) -> list[str]:
    """A record log's lines: split at a newline alone, as str.splitlines also cuts a JSON row at a pasted U+2028."""
    return text.split("\n")


# Logs this host alone writes: a row's `host` is this host under whatever name the kernel had that day.
OWN_HOST_RECORDS = frozenset({"gate.jsonl", "ops.jsonl", "ci-usage.json"})


def _remap_host(d: Any, aliases: dict[str, str] | None, limit_shapes: dict[str, str] | None = None,
                name: str = "") -> Any:
    """Rewrite only the typed publishing-host fields; other strings still face the strict fleet fence. With
    LIMIT_SHAPES, D is a dial change, whose `word` is a host too where its key's shape says so; a row of one of
    OWN_HOST_RECORDS (NAME) takes the mark whatever host it holds. A dial row's `line` (`<host>:<value>`, cut before
    the ref) begins with the host's name too."""
    if not (isinstance(d, dict) and aliases):
        return d
    if name in OWN_HOST_RECORDS and isinstance(d.get("host"), str):
        return dict(d, host=next(iter(aliases.values())))
    fields = ["host", "by"] if name == "limit-changes.jsonl" else ["host"]   # `limit` writes the host's name in both
    if limit_shapes and isinstance(d.get("key"), str) and limit_shapes.get(d["key"]) == "host":
        fields.append("word")
    new = {k: aliases.get(d[k].casefold(), d[k]) for k in fields if isinstance(d.get(k), str)}
    if name == "limit-changes.jsonl" and isinstance(d.get("line"), str):
        own, colon, rest = d["line"].partition(":")
        if colon and own.casefold() in aliases:
            new["line"] = aliases[own.casefold()] + colon + rest
    return dict(d, **new) if new else d


def parse_fence_line(line: str) -> dict[str, Any] | None:
    """Parse one line of fence.log (TSV from secrets_door.py or already-cut JSONL)."""
    s = line.strip()
    if not s:
        return None
    if s.startswith("{"):
        try:
            d = json.loads(s)
            if isinstance(d, dict) and isinstance(d.get("time"), str):
                return d
        except (ValueError, RecursionError):
            return None
        return None
    parts = line.rstrip("\r\n").split("\t")
    if len(parts) < 5:
        return None
    ts, scope, tool, cwd, sess = parts[0], parts[1], parts[2], parts[3], parts[4]
    kind = parts[5] if len(parts) >= 6 else "in"
    if not ts or not ISO_TS_RE.match(ts):
        return None
    return {"time": ts, "scope": scope, "guard": tool, "cwd": cwd, "session": sess, "verdict": kind}


def cut_fence_row(d: dict[str, Any], repo_key_fn: Callable[[str], str | None]) -> dict[str, Any] | None:
    """Closed key list for fence.log: {time, guard, verdict, repo} — never scope, raw cwd, or session."""
    ts = d.get("time")
    guard = d.get("guard")
    verdict = d.get("verdict")
    if not (isinstance(ts, str) and ts and isinstance(guard, str) and isinstance(verdict, str)):
        return None
    raw_repo = d.get("repo") if "repo" in d else d.get("cwd")
    repo = ""
    if isinstance(raw_repo, str) and raw_repo not in ("", "-"):
        rk = _normalize_repo_key(raw_repo, repo_key_fn)
        if rk is None:
            return None
        repo = rk
    return {"time": ts, "guard": guard, "verdict": verdict, "repo": repo}


def cut_review_gate(
    d: dict[str, Any], repo_key_fn: Callable[[str], str | None], hash_sid: Callable[[str], str] | None = None,
) -> dict[str, Any]:
    out = _pick_scalars(d, _REVIEW_GATE_SCALARS)
    if hash_sid is not None and out.get("run") is not None:
        out["run"] = hash_sid(str(out["run"]))   # review-gate's is an unsalted hash of the session id
    if "skipped" in d and d["skipped"] is not None:
        out["skipped"] = bool(d["skipped"])
    if isinstance(d.get("opus_served"), list):
        out["opus_served"] = [x for x in d["opus_served"] if isinstance(x, str)]
    rk = _normalize_repo_key(d.get("repo") or d.get("project"), repo_key_fn)
    if rk:
        out["project"] = rk
    elif "project" in out:
        proj_k = _normalize_repo_key(out["project"], repo_key_fn)
        if proj_k:
            out["project"] = proj_k
        else:
            out.pop("project", None)
    if isinstance(d.get("diff"), dict):
        out["diff"] = {k: d["diff"][k] for k in _DIFF_KEYS if k in d["diff"] and isinstance(d["diff"][k], int) and not isinstance(d["diff"][k], bool)}
    for fk in ("findings", "wrong"):
        m = _pick_int_map(d.get(fk))
        if m is not None:
            out[fk] = m
    if isinstance(d.get("models"), dict):
        mod: dict[str, Any] = {}
        mains = _pick_str_list(d["models"].get("main"))
        if mains is not None:
            mod["main"] = mains
        if isinstance(d["models"].get("subagents"), list):
            mod["subagents"] = [
                {k: s[k] for k in ("type", "model") if k in s and isinstance(s[k], str)}
                for s in d["models"]["subagents"] if isinstance(s, dict)
            ]
        if mod:
            out["models"] = mod
    if isinstance(d.get("pairs"), list):
        out["pairs"] = [_pick_scalars(p, _PAIR_KEYS) for p in d["pairs"] if isinstance(p, dict)]
    if isinstance(d.get("items"), list):
        items = []
        for it in d["items"]:
            if not isinstance(it, dict):
                continue
            row = _pick_scalars(it, ("id", "severity", "wrong", "sent", "claim_hash"))
            srcs = _pick_str_list(it.get("sources"))
            if srcs is not None:
                row["sources"] = srcs
            items.append(row)
        out["items"] = items
    if isinstance(d.get("readers"), list):
        out["readers"] = [_pick_scalars(r, _READER_KEYS) for r in d["readers"] if isinstance(r, dict)]
    if isinstance(d.get("dials"), dict):
        out["dials"] = {k: v for k, v in d["dials"].items() if isinstance(k, str) and _is_scalar(v)}
    for pk in ("planned_pair", "actual_pair", "size_pair", "first_review_pair", "landed_pair"):
        if isinstance(d.get(pk), dict):
            out[pk] = _pick_scalars(d[pk], _SIZE_PAIR_KEYS)
    if isinstance(d.get("review_road"), dict):
        out["review_road"] = _pick_scalars(d["review_road"], _REVIEW_ROAD_KEYS)
    return out


def _cut_diverge(v: Any) -> dict[str, Any] | None:
    if not isinstance(v, dict):
        return None
    out = _pick_scalars(v, _DIVERGE_KEYS)
    rules = _pick_str_list(v.get("rules"))
    if rules is not None:
        out["rules"] = rules
    return out or None


def _cut_build_round(r: dict[str, Any]) -> dict[str, Any]:
    out = _pick_scalars(r, _BUILD_ROUND_SCALARS)
    revs = _pick_str_list(r.get("reviewers"))
    if revs is not None:
        out["reviewers"] = revs
    cls = _pick_int_map(r.get("classes"))
    if cls is not None:
        out["classes"] = cls
    for dk in ("diverge", "early_diverge", "bloat"):
        dv = _cut_diverge(r.get(dk))
        if dv is not None:
            out[dk] = dv
    if isinstance(r.get("dials"), dict):
        out["dials"] = {k: v for k, v in r["dials"].items() if isinstance(k, str) and _is_scalar(v)}
    if isinstance(r.get("readers"), list):
        out["readers"] = [_pick_scalars(x, _READER_KEYS) for x in r["readers"] if isinstance(x, dict)]
    if isinstance(r.get("narrow"), dict):
        out["narrow"] = _pick_scalars(r["narrow"], _NARROW_KEYS)
    for pk in ("size_pair", "planned_pair", "actual_pair"):
        if isinstance(r.get(pk), dict):
            out[pk] = _pick_scalars(r[pk], _SIZE_PAIR_KEYS)
    return out


def cut_build_review(
    d: dict[str, Any],
    repo_key_fn: Callable[[str], str | None],
    hash_sid: Callable[[str], str] | None = None,
) -> dict[str, Any]:
    out = _pick_scalars(d, _BUILD_REVIEW_SCALARS)
    cb = d.get("continued_by")
    if cb == "rule":
        out["continued_by"] = "rule"
    elif isinstance(cb, str) and cb:
        out["continued_by"] = hash_sid(cb) if hash_sid is not None else "session"
    for lk in ("loop_bands", "loop_split_bands", "rules"):
        vals = _pick_str_list(d.get(lk))
        if vals is not None:
            out[lk] = vals
    rk = _normalize_repo_key(d.get("repo") or d.get("project"), repo_key_fn)
    if rk:
        out["project"] = rk
    elif "project" in out:
        proj_k = _normalize_repo_key(out["project"], repo_key_fn)
        if proj_k:
            out["project"] = proj_k
        else:
            out.pop("project", None)
    if isinstance(d.get("rounds"), list):
        out["rounds"] = [_cut_build_round(r) for r in d["rounds"] if isinstance(r, dict)]
    for pk in ("size_pair", "first_review_pair", "landed_pair", "planned_pair", "actual_pair"):
        if isinstance(d.get(pk), dict):
            out[pk] = _pick_scalars(d[pk], _SIZE_PAIR_KEYS)
    if isinstance(d.get("coverage"), dict):
        out["coverage"] = _pick_scalars(d["coverage"], _COVERAGE_SUB_KEYS)
    return out


def cut_limit_changes(
    d: dict[str, Any],
    repo_key_fn: Callable[[str], str | None],
    limit_shapes: dict[str, str] | None = None,
) -> dict[str, Any]:
    out = _pick_scalars(d, _LIMIT_KEYS)
    key = out.get("key") if isinstance(out.get("key"), str) else ""
    shape = (limit_shapes or {}).get(key)
    # Missing modules and retired keys cannot prove that their selector is safe to publish.
    if shape not in ("host", "plain", "project", "provider", "repository") and out.get("word") != "*":
        out.pop("word", None)
    if key == _LOGIN_GRANT_KEY_TAIL or key.endswith("/" + _LOGIN_GRANT_KEY_TAIL):
        out.pop("old", None)
        out.pop("new", None)
    else:
        for fk in ("old", "new"):
            if isinstance(out.get(fk), str) and "login=" in out[fk]:
                out.pop(fk, None)
    if "project" in out and out["project"] is not None:
        rk = _normalize_repo_key(out["project"], repo_key_fn)
        if rk:
            out["project"] = rk
        else:
            out.pop("project", None)
    return out


def cut_branch_sessions(
    d: dict[str, Any],
    repo_key_fn: Callable[[str], str | None],
    hash_sid: Callable[[str], str] | None,
) -> dict[str, Any] | None:
    """None for the marker a confidential session's row leaves on the ssh roads: R11 keeps it off fleet refs."""
    if d.get("fenced"):
        return None
    out = _pick_scalars(d, _BRANCH_SESSION_KEYS)
    rk = _normalize_repo_key(d.get("repo"), repo_key_fn)
    if rk:
        out["repo"] = rk
    else:
        out.pop("repo", None)
    if hash_sid is not None and isinstance(d.get("session"), str) and d["session"]:
        out["session"] = hash_sid(d["session"])
    return out


def cut_gate(d: dict[str, Any], repo_key_fn: Callable[[str], str | None]) -> dict[str, Any]:
    out = _pick_scalars(d, _GATE_KEYS)
    caller = out.get("caller")
    if caller is not None and (not isinstance(caller, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", caller)):
        out.pop("caller", None)
    if "source" in out and out["source"] not in (None, "", "?"):
        rk = _normalize_repo_key(out["source"], repo_key_fn)
        if rk:
            out["source"] = rk
        else:
            out.pop("source", None)
    return out


def _account_summaries(values, keys, text_ok=None):
    """Anonymous account rows, accepting our own cut lists on a second export/publication pass."""
    if isinstance(values, dict):
        rows = [v for k, v in sorted(values.items()) if isinstance(k, str) and (text_ok is None or text_ok(k))]
    else:
        rows = values if isinstance(values, list) else []
    return [_pick_scalars(v, keys) for v in rows if isinstance(v, dict)]


def _same_as(week: Any) -> str | None:
    """The label a `weeks` entry says it shares its login with, or None."""
    other = week.get("same_as") if isinstance(week, dict) else None
    return other if isinstance(other, str) and other else None


def _refused_logins(weeks: dict[str, Any], text_ok: Callable[[str], bool] | None) -> set[str]:
    """The labels of WEEKS whose figures are a confidential login's: each TEXT_OK refuses, and each such an entry
    names in `same_as`. An entry of any of them, or naming one, is that login signed in under a second label."""
    if text_ok is None:
        return set()
    bad = {x for label, wv in weeks.items() for x in (label, _same_as(wv)) if x is not None and not text_ok(str(x))}
    return bad | {_same_as(wv) for label, wv in weeks.items() if label in bad and _same_as(wv)}


def cut_ops(d: dict[str, Any], text_ok: Callable[[str], bool] | None = None) -> dict[str, Any]:
    out = _pick_scalars(d, _OPS_TOP)
    for k, sub_keys in _OPS_SUBS.items():
        sub = d.get(k)
        if not isinstance(sub, dict):
            continue
        csub = _pick_scalars(sub, sub_keys)
        if k == "queue":
            for mk in ("by_priority", "queued_s"):
                if isinstance(sub.get(mk), dict):
                    csub[mk] = {
                        sk: sv for sk, sv in sub[mk].items()
                        if isinstance(sk, str) and isinstance(sv, (int, float)) and not isinstance(sv, bool)
                    }
        if k == "cost" and isinstance(sub.get("window"), list):
            csub["window"] = [x for x in sub["window"] if isinstance(x, str)]
        if csub:
            out[k] = csub
    if isinstance(d.get("budget"), (dict, list)):
        out["budget"] = _account_summaries(d["budget"], _OPS_BUDGET_KEYS, text_ok)
    # Anonymize `weeks` login labels: keep numeric quota summaries without any login name (R11).
    raw = d.get("weeks")
    if isinstance(raw, (dict, list)):
        weeks = []
        refused = _refused_logins(raw, text_ok) if isinstance(raw, dict) else set()
        for label, wv in sorted(raw.items()) if isinstance(raw, dict) else ((None, x) for x in raw):
            if not isinstance(wv, dict) or refused & {label, _same_as(wv)}:
                continue   # a confidential scope's login goes with its figures, as its budget row does
            item = _pick_scalars(wv, ("weekly", "five_hour", "fable", "sampled"))
            if isinstance(wv.get("locked"), list):
                item["locked"] = [x for x in wv["locked"] if isinstance(x, str)]
            if item:
                weeks.append(item)
        out["weeks"] = weeks
    return out


def cut_ops_verdicts(d: dict[str, Any], repo_key_fn: Callable[[str], str | None]) -> dict[str, Any]:
    out = _pick_scalars(d, _OPS_VERDICT_KEYS)
    for fk in ("repo", "target", "bound_of"):
        if fk in out and out[fk] is not None:
            rk = _normalize_repo_key(out[fk], repo_key_fn)
            if rk:
                out[fk] = rk
            else:
                out.pop(fk, None)
    if isinstance(d.get("labels"), dict):
        lbl = _pick_scalars(d["labels"], _OPS_LABEL_KEYS)
        if lbl:
            out["labels"] = lbl
    if isinstance(d.get("held"), list):
        hl = _pick_str_list(d["held"])
        if hl is not None:
            out["held"] = hl
    if isinstance(d.get("caps"), dict):
        out["caps"] = {
            k: ("ok" if v == "ok" else "refused")
            for k, v in d["caps"].items() if isinstance(k, str)
        }
    return out


def cut_intake(d: dict[str, Any], repo_key_fn: Callable[[str], str | None]) -> dict[str, Any]:
    out = _pick_scalars(d, _INTAKE_KEYS)
    label = out.get("label")
    if isinstance(label, str) and label.casefold() in ("deadman", "stall", "budget", "contact", "override", "bug"):
        out["label"] = label.casefold()
    else:
        out.pop("label", None)
    if "repo" in out and out["repo"] is not None:
        rk = _normalize_repo_key(out["repo"], repo_key_fn)
        if rk:
            out["repo"] = rk
        else:
            out.pop("repo", None)
    return out


def cut_intake_state(
    d: dict[str, Any],
    repo_ok: Callable[[str], bool],
    text_ok: Callable[[str], bool],
    repo_key_fn: Callable[[str], str | None],
) -> dict[str, Any]:
    repos_in = d.get("repos") if isinstance(d, dict) and isinstance(d.get("repos"), dict) else {}
    repos_out: dict[str, Any] = {}
    for k, v in sorted(repos_in.items()):
        if not isinstance(k, str) or not isinstance(v, dict):
            continue
        rk = _normalize_repo_key(k, repo_key_fn)
        if not rk or not repo_ok(rk) or not text_ok(rk):
            continue
        since = v.get("since") if isinstance(v.get("since"), str) else None
        rec = v.get("reconciled") if isinstance(v.get("reconciled"), int) and not isinstance(v.get("reconciled"), bool) else None
        if since is not None and not text_ok(since):
            continue
        repos_out[rk] = {"since": since, "reconciled": rec, "skip": bool(v.get("skip"))}
    return {"repos": repos_out}


def cut_ci_usage(d: dict[str, Any], text_ok: Callable[[str], bool]) -> dict[str, Any] | None:
    if not isinstance(d, dict):
        return None
    out = _pick_scalars(d, ("as_of", "host"))
    if isinstance(d.get("token"), dict):
        out["token"] = {k: v for k, v in d["token"].items() if k in ("github", "circleci") and isinstance(v, str)}
    out["accounts"] = [item for item in _account_summaries(d.get("accounts"), _CI_USAGE_ACCT_KEYS, text_ok)
                       if clean_value(item, text_ok)]
    return out if clean_value(out, text_ok) else None


def cut_probes(d: dict[str, Any], repo_ok: Callable[[str], bool] | None = None) -> dict[str, Any]:
    out = _pick_scalars(d, ("time", "fenced"))
    for list_k in ("journey", "board"):
        if isinstance(d.get(list_k), list):
            out[list_k] = [
                _pick_scalars(s, ("stage", "ok"))
                for s in d[list_k] if isinstance(s, dict) and isinstance(s.get("stage"), str)
            ]
    if isinstance(d.get("docs"), list):
        docs = []
        for entry in d["docs"]:
            if not isinstance(entry, dict):
                continue
            doc_path = entry.get("doc")
            if repo_ok is not None and isinstance(doc_path, str) and doc_path and not repo_ok(doc_path):
                continue
            listed = entry.get("stages")
            stages = [
                _pick_scalars(s, ("stage", "ok"))
                for s in (listed if isinstance(listed, list) else [])
                if isinstance(s, dict) and isinstance(s.get("stage"), str)
            ]
            docs.append({"stages": stages})
        out["docs"] = docs
    return out


def cut_coverage(
    d: dict[str, Any],
    conf_scopes: set[str],
    text_ok: Callable[[str], bool],
) -> dict[str, Any]:
    out = _pick_scalars(d, ("version", "time", "lenses_sha", "bad_scopes", "skipped_confidential"))
    if isinstance(d.get("surface"), dict):
        out["surface"] = {
            k: d["surface"][k] for k in ("items", "fenced", "ignored")
            if k in d["surface"] and isinstance(d["surface"][k], int) and not isinstance(d["surface"][k], bool)
        }
    scopes_out = []
    if isinstance(d.get("scopes"), list):
        for sc in d["scopes"]:
            if not isinstance(sc, dict) or sc.get("confidential") is True:
                continue
            name = sc.get("scope")
            if not isinstance(name, str) or name.casefold() in conf_scopes or not text_ok(name):
                continue
            item: dict[str, Any] = {
                "scope": name,
                "confidential": False,
                "profile_error": bool(sc.get("profile_error")),
            }
            cnt = _pick_int_map(sc.get("counts"))
            if cnt is not None:
                item["counts"] = cnt
            if isinstance(sc.get("cells"), list):
                item["cells"] = [
                    _pick_scalars(c, ("lens", "source", "state", "required", "overdue"))
                    for c in sc["cells"] if isinstance(c, dict)
                ]
            if isinstance(sc.get("manifest"), dict):
                m = sc["manifest"]
                cm = _pick_scalars(m, ("scope", "time", "quiet_ok", "lenses_sha"))
                if isinstance(m.get("collectors"), list):
                    cm["collectors"] = [
                        _pick_scalars(col, ("id", "required", "state"))
                        for col in m["collectors"] if isinstance(col, dict)
                    ]
                item["manifest"] = cm
            if clean_value(item, text_ok):
                scopes_out.append(item)
    out["scopes"] = scopes_out
    return out


def _theme_id(slug: str, hash_sid: Callable[[str], str] | None) -> str:
    """A theme's id as it leaves: a model's slug as it is, the sieve's (an unsalted hash of the ask's words) keyed."""
    return "t:" + hash_sid(slug)[2:] if hash_sid is not None and _HASHED_THEME_RE.fullmatch(slug) else slug


def names_session(name: str, d: dict[str, Any]) -> bool:
    """Whether the `session` of row D of NAME is one: an overrule read from a memo holds its doc's path there, so such
    a row is judged by its repo and text alone."""
    return not (name == "plumb/asks/overrules.jsonl" and d.get("channel") == "memo")


def newest_asks(rows: Any, ledger: Path) -> dict[tuple[str, str], str]:
    """{(theme, eight-character session): the newest day it asked it} from the ROWS of LEDGER, asks.jsonl. A row keeps
    the slug it was given, so one folded since is read as its keeper through theme-merges.json beside it (`asks`'
    canon); a map that does not read folds none."""
    try:
        merges = json.loads((ledger.parent / "theme-merges.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        merges = {}
    out: dict[tuple[str, str], str] = {}
    for r in rows:
        if isinstance(r, dict) and all(isinstance(r.get(k), str) and r[k] for k in ("theme", "session", "date")):
            theme, seen = r["theme"], set()
            while isinstance(merges, dict) and isinstance(merges.get(theme), str) and theme not in seen:
                seen.add(theme)
                theme = merges[theme]
            key = (theme, r["session"][:8])
            out[key] = max(r["date"], out.get(key, ""))
    return out


def untaint_themes(d: dict[str, Any], tainted: Callable[[str], bool],
                   newest: dict[tuple[str, str], str] | None = None) -> dict[str, Any]:
    """themes.json without its tainted sessions: a theme only they asked goes, any other is counted and dated by the
    sessions left. `sessions` holds each one's first day alone, so `last` is dated by NEWEST (newest_asks) where that
    knows a later one. A copy already cut names no session and stands as it was judged."""
    out: dict[str, Any] = {}
    for slug, th in d.items():
        if not isinstance(th, dict):
            continue
        days = {s: day for s, day in th["sessions"].items() if s} if isinstance(th.get("sessions"), dict) else {}
        edges = {e: th[e] for e in ("first", "last") if isinstance(th.get(e), dict)}
        named = {s for s in (*days, *(ev.get("session") for ev in edges.values())) if isinstance(s, str) and s}
        left = {s for s in named if not tainted(s)}
        if left != named:
            if not left:
                continue
            days = {s: day for s, day in days.items() if s in left}
            stamps = sorted(day for day in days.values() if isinstance(day, str))
            th = dict(th, sessions=days, count=len(days))
            if "first" in edges and edges["first"].get("session") not in left:
                th["first"] = {"date": stamps[0]} if stamps else None
            if "last" in edges and edges["last"].get("session") not in left:
                asked = [stamps[-1]] if stamps else []
                asked += [day for s in left if (day := (newest or {}).get((slug, s[:8])))]
                th["last"] = {"date": max(asked)} if asked else None
        out[slug] = th
    return out


def cut_asks(
    d: dict[str, Any],
    repo_key_fn: Callable[[str], str | None],
    hash_sid: Callable[[str], str] | None,
) -> dict[str, Any]:
    out = _pick_scalars(d, _ASKS_KEYS)
    if "project" in out and out["project"] is not None:
        rk = _normalize_repo_key(out["project"], repo_key_fn)
        if rk:
            out["project"] = rk
        else:
            out.pop("project", None)
    if isinstance(out.get("theme"), str):
        out["theme"] = _theme_id(out["theme"], hash_sid)
    if isinstance(d.get("match"), dict):
        out["match"] = _pick_scalars(d["match"], ("label", "finding", "lead_days"))
    if hash_sid is not None and isinstance(d.get("session"), str) and d["session"]:
        out["session"] = hash_sid(d["session"])
    return out


def cut_themes(
    d: dict[str, Any], text_ok: Callable[[str], bool], hash_sid: Callable[[str], str] | None = None,
) -> dict[str, Any]:
    """Closed key list for asks/themes.json: drops `sig` (word hashes) and raw `sessions` (untaint_themes reads them
    first), and keys a sieve's id by HASH_SID."""
    if not isinstance(d, dict):
        return {}
    out: dict[str, Any] = {}
    for slug, th in sorted(d.items()):
        if not isinstance(slug, str) or not isinstance(th, dict) or not text_ok(slug):
            continue
        item = _pick_scalars(th, ("level", "kind", "count"))
        sh = th.get("shipped")
        if "shipped" in th and sh is None:
            item["shipped"] = None
        elif isinstance(sh, dict):
            s_out: dict[str, str] = {}
            if isinstance(sh.get("on"), str) and DAY_RE.fullmatch(sh["on"]):
                s_out["on"] = sh["on"]
            ref = sh.get("ref")
            if isinstance(ref, str) and _SHIPPED_REF_RE.fullmatch(ref) and not PATHISH_RE.search(ref) and text_ok(ref):
                s_out["ref"] = ref
            if s_out:
                item["shipped"] = s_out
        for edge in ("first", "last"):
            ev = th.get(edge)
            if isinstance(ev, dict) and isinstance(ev.get("date"), str):
                item[edge] = {"date": ev["date"]}
        if clean_value(item, text_ok):
            out[_theme_id(slug, hash_sid)] = item
    return out


def cut_asks_runs(d: dict[str, Any]) -> dict[str, Any]:
    return _pick_scalars(d, _ASKS_RUN_KEYS)


def cut_overrules(
    d: dict[str, Any],
    repo_key_fn: Callable[[str], str | None],
    hash_sid: Callable[[str], str] | None,
) -> dict[str, Any]:
    out = _pick_scalars(d, _OVERRULE_KEYS)
    if "project" in out and out["project"] is not None:
        rk = _normalize_repo_key(out["project"], repo_key_fn)
        if rk:
            out["project"] = rk
        else:
            out.pop("project", None)
    if hash_sid is not None and isinstance(d.get("session"), str) and d["session"]:
        out["session"] = hash_sid(d["session"])
    return out


def cut_row(
    name: str,
    d: dict[str, Any],
    *,
    repo_key_fn: Callable[[str], str | None],
    hash_sid: Callable[[str], str] | None = None,
    repo_ok: Callable[[str], bool] | None = None,
    text_ok: Callable[[str], bool] | None = None,
    conf_scopes: set[str] | None = None,
    limit_shapes: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    """Apply NAME's closed key list to dict D. Unknown classes return None (fail closed)."""
    if not isinstance(d, dict):
        return None
    if name == "review-gate.jsonl":
        return cut_review_gate(d, repo_key_fn, hash_sid)
    if name == "build-review.jsonl":
        return cut_build_review(d, repo_key_fn, hash_sid)
    if name == "limit-changes.jsonl":
        return cut_limit_changes(d, repo_key_fn, limit_shapes)
    if name == "branch-sessions.jsonl":
        return cut_branch_sessions(d, repo_key_fn, hash_sid)
    if name == "gate.jsonl":
        return cut_gate(d, repo_key_fn)
    if name == "fence.log":
        return cut_fence_row(d, repo_key_fn)
    if name == "ops.jsonl":
        return cut_ops(d, text_ok)
    if name == "ops-verdicts.jsonl":
        return cut_ops_verdicts(d, repo_key_fn)
    if name == "intake.jsonl":
        return cut_intake(d, repo_key_fn)
    if name == "aurora/evolve/probes.jsonl":
        return cut_probes(d, repo_ok)
    if name == "aurora/evolve/coverage.jsonl":
        return cut_coverage(d, conf_scopes or set(), text_ok or (lambda _: True))
    if name == "plumb/asks/asks.jsonl":
        return cut_asks(d, repo_key_fn, hash_sid)
    if name == "plumb/asks/runs.jsonl":
        return cut_asks_runs(d)
    if name == "plumb/asks/overrules.jsonl":
        return cut_overrules(d, repo_key_fn, hash_sid)
    return None


def cut_object_file(
    name: str,
    d: dict[str, Any],
    *,
    repo_key_fn: Callable[[str], str | None],
    repo_ok: Callable[[str], bool],
    text_ok: Callable[[str], bool],
    hash_sid: Callable[[str], str] | None = None,
) -> dict[str, Any] | None:
    """Apply closed key list to a single-JSON-object record file."""
    if not isinstance(d, dict):
        return None
    if name == "intake-state.json":
        return cut_intake_state(d, repo_ok, text_ok, repo_key_fn)
    if name == "ci-usage.json":
        return cut_ci_usage(d, text_ok)
    if name == "plumb/asks/themes.json":
        return cut_themes(d, text_ok, hash_sid)
    return None


def clean_value(v: Any, text_ok: Callable[[str], bool], allow_paths: bool = False) -> bool:
    """True when every key and string leaf in V passes TEXT_OK, holds no NUL/surrogate, and holds no path."""
    stack = [v]
    while stack:
        cur = stack.pop()
        if isinstance(cur, str):
            if "\x00" in cur:
                return False
            try:
                cur.encode("utf-8")
            except UnicodeEncodeError:
                return False
            if not allow_paths and PATHISH_RE.search(cur):
                return False
            if not text_ok(cur):
                return False
        elif isinstance(cur, dict):
            for k, val in cur.items():
                if not isinstance(k, str):
                    return False
                stack.append(k)
                stack.append(val)
        elif isinstance(cur, (list, tuple)):
            stack.extend(cur)
    return True


def _parse_stamp(val: Any) -> float | None:
    if isinstance(val, (int, float)) and not isinstance(val, bool) and val > 1e9:
        try:
            return float(val) / 1000.0 if val > 1e12 else float(val)
        except OverflowError:   # an integer past any float is no stamp
            return None
    if isinstance(val, str) and val:
        s = val.strip()
        if DAY_RE.fullmatch(s):
            try:
                return dt.datetime(int(s[:4]), int(s[5:7]), int(s[8:10]), 23, 59, 59, tzinfo=dt.timezone.utc).timestamp()
            except ValueError:
                return None
        try:
            iso = s[:-1] + "+00:00" if s.endswith("Z") else s
            # Python 3.9 fromisoformat requires a colon in numeric timezone offsets (+HH:MM, not +HHMM).
            if re.search(r"[+-]\d{4}$", iso):
                iso = iso[:-2] + ":" + iso[-2:]
            parsed = dt.datetime.fromisoformat(iso)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=dt.timezone.utc)
            return parsed.timestamp()
        except (ValueError, OverflowError):
            return None
    return None


def row_epoch(d: dict[str, Any]) -> float | None:
    """Newest timestamp carried by row D (epoch seconds), or None."""
    rows = [d]
    if isinstance(d.get("rounds"), list):
        rows.extend(r for r in d["rounds"] if isinstance(r, dict))
    stamps = (_parse_stamp(row.get(k)) for row in rows
              for k in ("ts", "as_of", "time", "seen", "ended", "started", "at", "updated", "date", "t"))
    return max((t for t in stamps if t is not None), default=None)


def _window_snapshot(name: str, d: dict[str, Any], cutoff: float) -> dict[str, Any] | None:
    if name == "ci-usage.json":
        stamp = row_epoch(d)
        return None if stamp is not None and stamp < cutoff else d
    if name == "intake-state.json":
        kept = {}
        for repo, entry in d.get("repos", {}).items():
            stamps = (_parse_stamp(entry.get(k)) for k in ("since", "reconciled"))
            newest = max((s for s in stamps if s is not None), default=None)
            if newest is None or newest >= cutoff:
                kept[repo] = entry
        return {"repos": kept}
    if name == "plumb/asks/themes.json":
        kept = {}
        for slug, theme in d.items():
            stamps = [_parse_stamp(theme[edge].get("date")) for edge in ("first", "last")
                      if isinstance(theme.get(edge), dict)]
            if isinstance(theme.get("shipped"), dict):
                stamps.append(_parse_stamp(theme["shipped"].get("on")))
            newest = max((s for s in stamps if s is not None), default=None)
            if newest is None or newest >= cutoff:
                kept[slug] = theme
        return kept
    return d


def window_for(name: str, window_days: int = DEFAULT_WINDOW_DAYS, review_days: int = REVIEW_WINDOW_DAYS) -> int:
    return review_days if name in REVIEW_RECORDS else window_days


def first_day(today_iso: str, window_days: int) -> str:
    """The oldest day file a copy published on TODAY_ISO holds: WINDOW_DAYS days, today's included."""
    return (dt.date.fromisoformat(today_iso) - dt.timedelta(days=max(1, window_days) - 1)).isoformat()


def _publish_snapshot(
    name: str,
    src: Path,
    dst: Path,
    cutoff: float,
    *,
    repo_key_fn: Callable[[str], str | None],
    repo_ok: Callable[[str], bool],
    text_ok: Callable[[str], bool],
    hash_sid: Callable[[str], str],
    host_aliases: dict[str, str] | None,
) -> int:
    """Write a cut, windowed snapshot and return the number rejected by the window or fence."""
    try:
        raw_obj = json.loads(src.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return 0
    cut = cut_object_file(
        name,
        _remap_host(raw_obj, host_aliases, name=name),
        repo_key_fn=repo_key_fn,
        repo_ok=repo_ok,
        text_ok=text_ok,
        hash_sid=hash_sid,
    )
    if cut is not None:
        cut = _window_snapshot(name, cut, cutoff)
    if cut is None or not clean_value(cut, text_ok):
        return 1
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(cut, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


def _record_rows(name: str, src: Path) -> list[Any]:
    """The rows of the JSONL record SRC, None for a line that does not parse; none for a file that does not read."""
    try:
        lines = record_lines(src.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return []
    rows: list[Any] = []
    for line in filter(str.strip, lines):
        try:
            rows.append(parse_fence_line(line) if name == "fence.log" else json.loads(line))
        except (ValueError, RecursionError):
            rows.append(None)
    return rows


def torn_records(sources: dict[str, Path]) -> list[str]:
    """[VERDICTS] where this host's own log, before any fence drops the line, holds one whose repo cannot be read."""
    def named(d: Any) -> bool:
        return isinstance(d, dict) and all(d.get(k) is None or isinstance(d[k], str) for k in ("repo", "target"))
    src = sources.get(VERDICTS)
    return [VERDICTS] if src and not all(map(named, _record_rows(VERDICTS, src))) else []


def run_mark(session: str) -> str:
    """The `run` review-gate writes for SESSION (its run_mark's copy), the one trace of it in such a row."""
    return hashlib.sha256(session.encode("utf-8", "replace")).hexdigest()[:12]


def _may_leave(sid: str, only: set[str] | None, bare: bool = True) -> bool:
    """Whether a row of the hashed session SID may leave; BARE is the answer for a row of no session."""
    return only is None or (sid in only if sid else bare)


def publish_calls_csvs(
    src_calls: Path,
    dst_calls: Path,
    *,
    cutoff_day: str,
    repo_key_fn: Callable[[str], str | None],
    hash_sid: Callable[[str], str],
    text_ok: Callable[[str], bool],
    host_aliases: dict[str, str] | None = None,
    only: set[str] | None = None,
    sent: set[str] | None = None,
) -> tuple[int, int]:
    """Rewrite fenced day CSVs into DST_CALLS: window-filtered, no title/account, repo key project, HMAC session.
    ONLY and SENT as build_published_tree takes and gathers them."""
    if not src_calls.is_dir():
        return 0, 0
    files_written = 0
    rows_written = 0
    for f in sorted(src_calls.glob("*.csv")):
        if f.name.startswith(".") or not DAY_RE.fullmatch(f.stem) or f.stem < cutoff_day:
            continue
        try:
            with f.open(newline="", encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
        except (OSError, UnicodeDecodeError, csv.Error):
            continue
        out_rows = []
        for r in rows:
            proj = _normalize_repo_key(r.get("project"), repo_key_fn)
            if proj is None and (r.get("project") or "").strip():
                continue
            sid = hash_sid(r.get("session") or "")
            cleaned = _remap_host({k: (r.get(k) or "") for k in PUBLISHED_CSV_FIELDS}, host_aliases)
            cleaned["project"] = proj or ""
            cleaned["session"] = sid
            if not clean_value(cleaned, text_ok) or not _may_leave(sid, only):
                continue
            out_rows.append(cleaned)
            if sent is not None and sid:
                sent.add(sid)
        if not out_rows:
            continue
        dst_calls.mkdir(parents=True, exist_ok=True)
        with (dst_calls / f.name).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=PUBLISHED_CSV_FIELDS, extrasaction="ignore")
            w.writeheader()
            w.writerows(out_rows)
        files_written += 1
        rows_written += len(out_rows)
    return files_written, rows_written


def _say_copy(out_dir: Path, left_out: Iterable[str], torn: Iterable[str], held: bool, window_days: int) -> None:
    """COPY_FILE. Day files that read and hold fenced rows alone are not left out: a flag on them would say the host does
    confidential work."""
    classes = {n if n in PUBLISH_RECORDS else "calls" for n in left_out}
    (out_dir / COPY_FILE).write_text(json.dumps({"left_out": sorted(classes), "held": held, "torn": sorted(torn), "window": window_days},
                                                sort_keys=True) + "\n",
                                     encoding="utf-8")


def build_published_tree(
    fenced_dir: Path,
    out_dir: Path,
    *,
    now_ts: float,
    today_iso: str,
    repo_key_fn: Callable[[str], str | None],
    hash_sid: Callable[[str], str],
    repo_ok: Callable[[str], bool],
    text_ok: Callable[[str], bool],
    conf_scopes: set[str],
    limit_shapes: dict[str, str] | None = None,
    include_calls: bool = True,
    window_days: int = DEFAULT_WINDOW_DAYS,
    review_days: int = REVIEW_WINDOW_DAYS,
    host_aliases: dict[str, str] | None = None,
    only: set[str] | None = None,
    left_out: Iterable[str] = (),
    torn: Iterable[str] = (),
) -> dict[str, Any]:
    """Build the closed-key, windowed publish tree under OUT_DIR from a fenced copy FENCED_DIR. ONLY, where a source
    did not read: the hashed sessions the last copy held, and no other's row leaves, as that source may be the one that
    says a session is confidential (nor themes.json, nor a dial change that names none). A review-gate row names its
    session by `run`, judged as one. The sessions sent come back. LEFT_OUT: the files the caller goes without, said in
    the copy's COPY_FILE with ONLY and TORN (torn_records)."""
    sent: set[str] = set()
    out_dir.mkdir(parents=True, exist_ok=True)
    cutoff_day = first_day(today_iso, window_days)
    csv_files, csv_rows = (0, 0)
    if include_calls:
        csv_files, csv_rows = publish_calls_csvs(
            fenced_dir / "calls",
            out_dir / "calls",
            cutoff_day=cutoff_day,
            repo_key_fn=repo_key_fn,
            hash_sid=hash_sid,
            text_ok=text_ok,
            host_aliases=host_aliases,
            only=only,
            sent=sent,
        )

    dropped = 0
    for name in PUBLISH_RECORDS:
        src = fenced_dir / name
        if not src.is_file() or src.is_symlink() or (only is not None and name == "plumb/asks/themes.json"):
            continue
        dst = out_dir / name
        cutoff = now_ts - window_for(name, window_days, review_days) * 86400
        if name in JSON_OBJECT_RECORDS:
            dropped += _publish_snapshot(
                name,
                src,
                dst,
                cutoff,
                repo_key_fn=repo_key_fn,
                repo_ok=repo_ok,
                text_ok=text_ok,
                hash_sid=hash_sid,
                host_aliases=host_aliases,
            )
            continue

        kept_lines = []
        for d in _record_rows(name, src):
            if not isinstance(d, dict):
                dropped += 1
                continue
            ts = row_epoch(d)
            if ts is not None and ts < cutoff:
                continue
            cut = cut_row(
                name,
                _remap_host(d, host_aliases, limit_shapes if name == "limit-changes.jsonl" else None, name=name),
                repo_key_fn=repo_key_fn,
                hash_sid=hash_sid,
                repo_ok=repo_ok,
                text_ok=text_ok,
                conf_scopes=conf_scopes,
                limit_shapes=limit_shapes,
            )
            sid = hash_sid(d.get("session") or "") or (str((cut or {}).get("run") or "") if name == "review-gate.jsonl" else "")
            if cut is None or not clean_value(cut, text_ok) or not _may_leave(sid, only, name != "limit-changes.jsonl"):
                dropped += 1
                continue
            sent.add(sid)
            kept_lines.append(json.dumps(cut, sort_keys=True, ensure_ascii=False))
        if kept_lines:
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text("\n".join(kept_lines) + "\n", encoding="utf-8")

    _say_copy(out_dir, left_out, torn, only is not None, max(1, window_days))
    stats = measure_tree(out_dir)
    stats["csv_files"] = csv_files
    stats["csv_rows"] = csv_rows
    stats["dropped"] = dropped
    stats["sessions"] = sorted(sent - {""})
    return stats


def measure_tree(root_dir: Path) -> dict[str, Any]:
    """Count files, raw bytes, and zlib-compressed bytes under ROOT_DIR."""
    files = 0
    raw_bytes = 0
    zlib_bytes = 0
    by_file: dict[str, dict[str, int]] = {}
    if root_dir.is_dir():
        for p in sorted(root_dir.rglob("*")):
            if not p.is_file() or p.is_symlink():
                continue
            data = p.read_bytes()
            z = len(zlib.compress(data, 6))
            rel = p.relative_to(root_dir).as_posix()
            files += 1
            raw_bytes += len(data)
            zlib_bytes += z
            by_file[rel] = {"raw": len(data), "zlib": z, "lines": data.count(b"\n")}
    return {"files": files, "raw_bytes": raw_bytes, "zlib_bytes": zlib_bytes, "by_file": by_file}
