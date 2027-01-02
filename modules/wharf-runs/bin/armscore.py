#!/usr/bin/env python3
"""armscore.py — the early redesign's half-and-half, read through the original requirement (S28–S32 of
docs/early-redesign-2026-12-16.md, whose readout.md is the contract). `build-review compare --ab` runs it. A read only:
it writes and fetches nothing, and GitHub is asked bounded GETs alone. It reads the supplied checkout and selected
projects under the configured projects folder, never a checkout a log line names. Git calls are bounded and cannot
download missing objects.

This version resolves whole landings, exact-linked build rounds and findings, landing reviews and audits, both stops, the
strata and the control contrast table. A *decision* is one reservation, an `early-redesign` line
of build-review.jsonl (approach_row); its copies on several hosts, or one written again later, are one. A *root* is one
whole `step` identity, the project with every doc and id of the group, or the standalone branch; a step's decision on
another branch is a retry of the same root, and the one thing `retried` counts, while a build of no step made again on
another branch is a root of its own. Only split trailers transfer ownership, and a split no decision or reservation
reaches is in the coverage count alone. A child's draw belongs to its original root, whose `decisions` and missing
rulings count it too; cycles, overlapping groups and conflicting owners leave all affected roots out. Course statuses
come from keel on main: superseded work, a done member with no provable landing, and an expected step missing on main
after its branch merged leave the root out; status prose creates no edges.

  signalled      the first assigned decision of the root was asked for by E1 or E; `proposal alone` is the rest of the
                 arm, shown apart from the 20-per-arm readiness target and kept in the assigned comparison. A
                 `diverge-early` line, BLOAT's among them, is a diagnostic and counts nowhere
  landed         every part of the root has at least one proved pull request merged into the configured base (slashes
                 kept, owner/name compared case-insensitively) with its merge commit proved on selected main. A single
                 unambiguous branch owned by one root with one PR suffices, and none that merged before the step's
                 first assignment counts on any road; reused branches and parent/rest shared
                 branches require a verified work-sizing link (`original_id` and `build_tip` matching a fenced
                 finisher-rotation.jsonl record's `pr_ref` and `landed_head`, whose own `arm` never enters here). All
                 attempts and parts are read before counting; a failed read on any retry or part excludes the whole root
  build rounds   exact-linked across retries and parts (including loops ended before the reservation) by round/split/
                 approach trailer aliases, unique reservation `(project, branch, session, reviewed)`, unambiguous loop
                 targets, `fix-link` `(fix_kind, fix_blob)`, and the unnamed-loop owner rule (standalone owns all
                 non-Course loops on its branch; Course owns unnamed loops only when no other step is named on that
                 branch). Reopened logs deduplicate by round identity; pending loops have no final count; an arm's
                 `rounds` and `found` are of landed roots, the open ones' so far stand apart (`*_open`); a displaced
                 pilot on a `replaced` row counts once with `pilot.at_bar` labelled a lower bound
  contrast       first assigned control ruling (`PATCH`, `REDESIGN_IN_PLACE`, `SPLIT_AND_REDO`, `invalid`, `lost`,
                 including an earlier lost reservation before a ruled retry) versus whole-root outcome (`cap`,
                 `divergence`, `split`, `rule_continue`, `owner_continue` overlapping with union `stuck`, `fast` when
                 landed with complete build evidence and no trouble, `open`, `missing_build`), plus G2 fast redesign
                 controls over scored redesign controls (<= 1/10)
  landing looks  the reviews of a landing: a finish's loop rounds, a vendor's `review=landing` rounds, and a review-gate
                 line that no round answers. A gate is joined to a round by project, branch and merge id, else by the one
                 round that reviewed its head (bar one whose own merge came first), and counts nothing of its own then
                 (`audited` labels the look). A round's `found`, the verifier's count, is counted once. `skipped` (the
                 build's review covered it, by a gate line or the finisher row of a yard landing), `held` (a loop that ended before any round) and `unscored` (a gate that sent
                 items on, or a landing round trailer with no gate, that no verdict answers) are no looks. A gate and its
                 round's trailer are one look, joined by the session or the commit: a gate that sent nothing stays a clean
                 one unless the trailer counts a finding. A look is a root's by the pull request it reviewed, the work id
                 of its build, its own targets, or a branch that is the root's alone; told by none, or by two that
                 disagree, it leaves every root of the branch out. A request that is no root's and that no finisher row
                 gives a work id tells nothing, unless it merged before the first assignment of any root of the branch,
                 wherever that was made; beside a root's own request it leaves the look with no one owner. A look at the
                 head of a request that never merged counts for its owner, and is no word of one that did, unless it
                 also read that one's head, or the build tip or landed head its finisher row names. A skip or a
                 hold, no look, is then counted apart (`loose_skips`, `loose_holds`) and leaves none out, as is a line
                 written outside a checkout (`unplaced_gates`). A skip speaks for its request, not for a commit
  unseen         a root with a landed pull request that no look, skip or clean end speaks of (a hold alone does not). One
                 look speaks for one request: the one it names by a head or build tip it read or by its work id, or, naming
                 none, the only one on its branch that could be the root's (no one's that merged before it began). `unplaced` counts those that fit no single one.
                 One unseen request or unscored look leaves the root out of the findings rate
  third_only     build findings the third reader alone raised: `found - own` where the round has `own` (a lower bound),
                 else the ledger's confirmed rows no other reader raised. A part of `found`, never added to it
  strata         both arms and the control contrast within each value of the first assigned decision's gated flag, builder,
                 judging provider, judge fallback, `after_cap` (S26) and `confirmed_s1` (S35), and of whether the third
                 reader ran on the root's first whole build look (`unknown` where a displaced pilot hid it). Where
                 the original reservation was lost with no row, its trailer (the first's of several, by ancestry and then time) gives `gated` (the stop's too) and `after_cap`,
                 and the rest is `unknown`
  landing stop   landing findings per scored gated root, 3T > 4C on integers: equality passes, any finding against a
                 control of none trips, no scored root on a side is unknown, below 5 a side is thin
  land-rate stop fixed switch clock 2026-12-27 20:56 UTC, due 2027-01-03 20:56 UTC or 20 signalled roots per arm. Stop
                 check compares integer cross-products (3T < 2C) on roots aged at least 2 days (equality passes; zero
                 denominator is unknown; below 5 per arm is thin while still reporting whether 3T < 2C breaches)
  not followed   copies of one reservation that disagree, a field that does not read, two arms drawn, or any failed
                 landing/ownership/loop check: the root is named once with every reason, and its whole family is in no
                 other figure
  no arm         decisions the draw did not decide (another mode, or a gated path whose dial is off), by reservation
  unjudged       signals no judge ruled on, by project, branch and reviewed commit; a decision on that commit removes one,
                 a decision of a root not followed too

`--since` uses the original reservation time of the root's first assigned decision, keeping the family whole; it never
restarts the fixed switch clock. A child's earlier reservation cannot change that cohort. Replayed-From aliases identify
copied reservations. Missing decision rows stay pending with an unconfirmed draw only while no further round, end or
stop is known; otherwise they need inspection. A confidential scope's lines are never decoded (readerscore's Fence). A
damaged line whose project does not read is counted apart from those, as is a damaged open one, both in every copy of a
log; an open one that speaks of an early redesign, and a row no root can be told for, refuse the whole read (Refused,
exit 3), as do a registry, a folder or a log that does not read."""
from __future__ import annotations

import collections
import datetime
import hashlib
import json
import math
import os
import posixpath
import re
import stat
import statistics
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, Iterator, Tuple
from urllib.parse import quote, unquote

LOG, GATES, FINISHER, KIND, UNJUDGED, FIX_LINK = "build-review.jsonl", "review-gate.jsonl", "finisher-rotation.jsonl", "early-redesign", "early-unjudged", "fix-link"
ARMS = ("treatment", "control")
VERDICTS = ("PATCH", "REDESIGN_IN_PLACE", "SPLIT_AND_REDO")
CONTRAST_BINS = ("PATCH", "REDESIGN_IN_PLACE", "SPLIT_AND_REDO", "invalid", "lost")
TROUBLE_FLAGS = ("cap", "divergence", "split", "rule_continue", "owner_continue")
DAY, DAYS, LAND_AGE, FLOOR, READY = 86400, 7, 2, 5, 20
SWITCH_AT = int(datetime.datetime(2026, 12, 27, 20, 56, tzinfo=datetime.timezone.utc).timestamp())
DUE_AT = SWITCH_AT + DAYS * DAY
PER_PAGE, MAX_PAGES = 100, 10
RECLASSIFIED = {"round", "cap", "clean", "continue", "land", "split", "redesign-auto", "park", "stop"}   # sync_ref's supported rewrites
SIGNALS = ("E1", "E")   # build-review's judge_early; a proposal alone is ""
BOTH, NONE, UNREAD = "both", "none", "unread"   # the arm of a root not followed, where it is no single one
_GROUP = r"[\w./~%-]+#[\w.-]+(?:,[\w.-]+)*"
STEP_RE = re.compile(r"[\w.~%%-]+:(?:@[\w./~%%-]+|%s(?:\+%s)*)" % (_GROUP, _GROUP), re.A)   # step_identity's spelling
NUMBER_RE = re.compile(r"-?\d[\d.eE+-]*")
SHA_RE = re.compile(r"[0-9a-f]{40,64}")
SLUG_RE = re.compile(r"^(?:https?://(?:[^@/]+@)?github\.com/|(?:ssh://)?git@github\.com[:/])([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", re.I)
PR_REF_RE = re.compile(r"^([\w.-]+/[\w.-]+)#([1-9]\d*)$")
DOC_SHAPE_RE = re.compile(r"(?:[\w.-]{1,100}:)?[\w.@+-][\w./@+-]{0,199}\.md|doc:[0-9a-f]{24}", re.A)
RTOKEN_RE = re.compile(r'"(?:[^"\\]|\\.)*"|true|false|null|[{}\[\]:,]')
SHAPE_OK_RE = re.compile(r'^(?:""|true|false|null|NaN|-?Infinity|0|[{}\[\]:,\s])*$')
ISO_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2})(?:\.(\d+))?(Z|z|[+-]\d{2}:?\d{2})$")
# what this version does not read yet, by the step that brings it: named in every answer, so no figure's absence reads as zero
LATER = {"time, cost and size": "S33", "the week after a landing": "S34"}
STRATA = ("gated", "builder", "judge", "fallback", "third", "after_cap", "confirmed_s1")
LEDGER_VERDICTS = ("WRONG", "OK-BUT", "UNVERIFIABLE", "CARRIED")   # build-review's VERDICT_WORDS
_OTHER_STEP = object()
Row = Dict[str, Any]
Request = Tuple[str, int]   # a pull request: the lower-case repository and the number


def safe_stage(d: Row, rs: Any) -> str | None:
    """Return rs.stage_of(d) when `phase` is absent/None or a printable string; None if unreadable."""
    phase = d.get("phase")
    if phase is not None and not said(phase):
        return None
    return rs.stage_of(d)


# ---------- the logs ----------

def logs(folder: Path, rs: Any, only: Path | None, name: str = LOG) -> list[Path]:
    """FOLDER's own log NAME and each host folder's, a file reached twice once. One that is there and does not open refuses."""
    try:
        if not only and not stat.S_ISDIR(os.stat(folder).st_mode):
            raise rs.Refused("the log folder %s is no folder" % folder.name)
    except OSError as err:
        raise rs.Refused("the log folder %s does not open" % folder.name) from err
    out: dict[str, Path] = {}
    for f in [only] if only else [folder / name, *(host / name for host in rs.listed(folder))]:
        try:
            os.stat(f)
        except (FileNotFoundError, NotADirectoryError) as err:
            if f.is_symlink() or f.parent.is_symlink() and not f.parent.exists():   # a host's folder too: a share not mounted
                raise rs.Refused("the log of %s is a link to nothing (a share not mounted, or a stale link)" % f.parent.name) from err
            continue
        except OSError as err:
            raise rs.Refused("the log of %s does not open" % f.parent.name) from err
        out.setdefault(os.path.realpath(f), f)
    return list(out.values())


def valid_shape(text: str, rs: Any) -> bool:
    """Whether TEXT has the shape of one JSON object, with strings and numbers blanked so confidential text never decodes."""
    shape = rs.TOKEN_RE.sub(lambda m: '""' if m.group()[0] == '"' else m.group(), text)
    blanked = NUMBER_RE.sub("0", shape)
    if not SHAPE_OK_RE.fullmatch(blanked):
        return False
    try:
        return isinstance(json.loads(blanked), dict)
    except (ValueError, RecursionError):
        return False


def torn(text: str, rs: Any) -> bool:
    """Whether TEXT, which the fence left out, is damaged and may be another's than the scope it names: no project of it
    reads, or a second record is glued on. Its strings and numbers are blanked before its shape is parsed, for it may be a
    confidential scope's."""
    try:
        named = rs.identity(text)
    except ValueError:
        named = None
    if named is None:
        return True
    if valid_shape(text, rs):
        return False
    return text.count('"project":') > 1 or not named.get("project")


def lines_of(path: Path, fence: Any, rs: Any, count: dict[str, int]) -> Iterator[Row]:
    """The open lines of the log at PATH, decoded; what does not read is in COUNT, never skipped in silence."""
    try:
        raw = path.read_bytes()
    except OSError as err:
        raise rs.Refused("the log of %s does not read" % path.parent.name) from err
    for n, line in enumerate(raw.split(b"\n"), 1):
        text = line.decode("utf-8", "replace")
        if not text.strip():
            continue
        if not fence.takes(text):
            if torn(text, rs):
                fence.left -= 1
                count["torn"] += 1
            continue
        try:
            row = json.loads(line.decode("utf-8"))
        except (ValueError, RecursionError):
            row = None
        if isinstance(row, dict):
            yield row
        elif KIND in text:
            raise rs.Refused("line %d of the log of %s is damaged and speaks of an early redesign" % (n, path.parent.name))
        else:
            count["damaged"] += 1


def landing_gate(d: Row, rs: Any) -> bool:
    """Whether D is a landing's review-gate line, or one whose stage nobody can tell. A vendor's landing review writes its
    line as a build's, with `stage: landing`."""
    phase = d.get("phase")
    return phase is not None and not said(phase) or d.get("stage") == "landing" or rs.stage_of(d) == "landing"


def gate_rows(folder: Path, fence: Any, rs: Any, count: dict[str, int], only: Path | None, gates_only: Path | None) -> tuple[list[Row], list[Row], int]:
    """The open review-gate lines of landings, the logs they came from, and how many more name no branch: a review run outside a
    checkout names neither it nor a project, and is no root's. ONLY, one named loop log, is read with its own folder's gates."""
    rows, read, unplaced = [], [], 0
    for f in logs(folder, rs, gates_only or (folder / GATES if only else None), GATES):
        newest = None
        for d in lines_of(f, fence, rs, count):
            newest = max((x for x in (newest, parse_iso(d.get("ts"))) if x is not None), default=None)
            if not landing_gate(d, rs):
                continue
            if said(d.get("project")) and said(d.get("branch")):
                rows.append(d)
            elif d.get("project") or d.get("branch"):
                count["damaged"] += 1
            else:
                unplaced += 1
        read.append({"from": "." if f.parent == folder or gates_only or only else f.parent.name, "newest": newest})
    return rows, read, unplaced


def finisher_logs(folder: Path, weekly: Path | None, rs: Any, only: Path | None = None) -> list[Path]:
    """finisher-rotation.jsonl from the host's own log folder, FOLDER, FOLDER/<host>/ and FOLDER/export/<host>/; absent is no link."""
    candidates = [*([] if weekly is None else [weekly / FINISHER]), folder / FINISHER]
    if not only:
        export = folder / "export"
        if export.is_symlink() and not export.exists():
            raise rs.Refused("the export folder is a link to nothing")
        candidates += [*(host / FINISHER for host in rs.listed(folder)),
                       *(host / FINISHER for host in rs.listed(export))]
    out: dict[str, Path] = {}
    for f in candidates:
        try:
            os.stat(f)
        except (FileNotFoundError, NotADirectoryError) as err:
            if f.is_symlink() or f.parent.is_symlink() and not f.parent.exists():
                raise rs.Refused("the finisher log of %s is a link to nothing" % f.parent.name) from err
            continue
        except OSError as err:
            raise rs.Refused("the finisher log of %s does not open" % f.parent.name) from err
        out.setdefault(os.path.realpath(f), f)
    return list(out.values())


def rotation_identity(line: str) -> dict[str, Any] | None:
    """Top-level repo, scope and confidentiality fields of a finisher-rotation line without decoding its body."""
    depth, key, previous, closed, out = 0, None, "", False, {}
    for m in RTOKEN_RE.finditer(line):
        if closed:
            return None
        token = m.group()
        if depth == 1:
            if previous in "{,":
                if token[0] == '"':
                    key = json.loads(token)
                elif token != "}":
                    return None
            elif previous == ":" and key in ("project", "repo", "primary", "slug", "worktree", "scope"):
                if key in out or (token[0] != '"' and token != "null"):
                    return None
                out[key] = None if token == "null" else json.loads(token)
            elif previous == ":" and key == "confidential":
                if key in out:
                    return None
                out[key] = token not in ("false", "null")
        depth += (token in "{[") - (token in "}]")
        if depth < 0:
            return None
        if depth == 0 and token == "}":
            closed = True
        previous = token
    return out


def rotation_torn(text: str, rs: Any, named: dict[str, Any] | None) -> bool:
    """Whether a fenced finisher-rotation line is torn or glued rather than a confidential record."""
    if named is None:
        return True
    if valid_shape(text, rs):
        return False
    return any(text.count(k) > 1 for k in ('"repo":', '"project":', '"slug":')) or not (
        named.get("repo") or named.get("project") or named.get("slug") or named.get("confidential") is True)


def finisher_rows(path: Path, fence: Any, rs: Any, count: dict[str, int]) -> Iterator[Row]:
    """Open work-sizing link rows from a finisher-rotation.jsonl; fenced before decoding, finisher `arm` dropped."""
    try:
        raw = path.read_bytes()
    except OSError as err:
        raise rs.Refused("the finisher log of %s does not read" % path.parent.name) from err
    for line in raw.split(b"\n"):
        text = line.decode("utf-8", "replace")
        if not text.strip():
            continue
        try:
            named = rotation_identity(text)
        except ValueError:
            named = None
        if named is None or named.get("confidential") is True or (isinstance(named.get("scope"), str) and named["scope"] in fence.scopes):
            if named is not None and not rotation_torn(text, rs, named):
                fence.left += 1
            else:
                count["torn"] += 1
            continue
        primary, wt = named.get("primary"), named.get("worktree")
        open_ok = fence.names_open((named.get("repo") or named.get("project"), primary, wt))
        if open_ok and named.get("repo") and named.get("project") and named["project"] != named["repo"]:
            open_ok = fence.names_open((named["project"], primary, wt))
        if open_ok and named.get("slug") is not None:
            open_ok = fence.slug_open(named["slug"], primary)
        if not open_ok:
            if rotation_torn(text, rs, named):
                fence.left -= 1
                count["torn"] += 1
            continue
        if not valid_shape(text, rs):
            glued = any(text.count(k) > 1 for k in ('"repo":', '"project":', '"slug":')) or (
                bool(fence.scopes) and ('"confidential":' in text or '"scope":' in text or text.count("{") > 1))
            count["torn" if glued else "damaged"] += 1
            continue
        try:
            row = json.loads(line.decode("utf-8"))
        except (ValueError, RecursionError):
            row = None
        if not isinstance(row, dict):
            count["damaged"] += 1
            continue
        yield {k: row.get(k) for k in ("repo", "project", "slug", "branch", "original_id", "build_tip", "pr_ref", "landed_head", "by", "outcome", "pr")}


def parse_iso(ts: Any) -> float | None:
    """An aware ISO-8601 timestamp as Unix seconds, accepting arbitrary fractional digits on Python 3.9+; None if unreadable."""
    if not isinstance(ts, str):
        return None
    m = ISO_RE.fullmatch(ts.strip())
    if not m:
        return None
    frac = "." + m.group(2)[:6].ljust(6, "0") if m.group(2) else ""
    tz = "+00:00" if m.group(3) in ("Z", "z") else (m.group(3)[:3] + ":" + m.group(3)[3:] if len(m.group(3)) == 5 else m.group(3))
    try:
        val = datetime.datetime.fromisoformat(m.group(1) + frac + tz).timestamp()
        return val if math.isfinite(val) else None
    except ValueError:
        return None


# ---------- one decision ----------

def said(x: Any) -> bool:
    """A name that reads, and that a terminal may be shown."""
    return isinstance(x, str) and bool(x) and x.isprintable()


def whole_step(row: Row) -> bool:
    return said(row.get("step")) and bool(STEP_RE.fullmatch(row["step"]))


def nonneg_int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and x >= 0


def pilot_ok(val: Any) -> bool:
    if val is None:
        return True
    if not isinstance(val, dict):
        return False
    return all(val[k] is None or nonneg_int(val[k]) for k in ("code", "support", "at_bar") if k in val)


def faults(row: Row, peer: Any) -> list[str]:
    """The fields of an early-redesign ROW that do not read as approach_row writes them."""
    verdicts = getattr(peer, "verdicts", VERDICTS)
    good = {"project": said(row.get("project")) and unquote(row["step"].partition(":")[0]).lower() == row["project"].lower(),
            **{k: said(row.get(k)) for k in ("branch", "session", "reviewed", "reservation")},
            "at": peer.rs.number(row.get("at")) is not None, "arm": "arm" in row and row["arm"] in (*ARMS, None),
            "gated": isinstance(row.get("gated"), bool), "signal": row.get("signal") in ("", *SIGNALS), "outcome": row.get("outcome") in peer.ends,
            "valid": row.get("valid") is None or isinstance(row["valid"], bool),
            "verdict": row.get("verdict") is None or row["verdict"] in verdicts,
            "pilot": pilot_ok(row.get("pilot")), "count_round": row.get("count_round") is None or nonneg_int(row["count_round"]),
            **{k: row.get(k) is None or isinstance(row[k], bool) for k in ("after_cap", "confirmed_s1")},
            **{k: row.get(k) is None or said(row[k]) for k in ("provider", "judge_agent", "fallback", "agent")}}
    return [k for k, fine in good.items() if not fine]


def decision(row: Row, rs: Any) -> Row:
    """What the inventory keeps of ROW: ids and the judge's word, never its `why`."""
    def text(k: str) -> str | None:
        return row[k] if said(row.get(k)) else None

    arm = row.get("arm", UNREAD)
    lacks = [w for w, gone in (
        ("no ruling", not text("verdict")), ("the ruling was not valid", text("verdict") and row.get("valid") is not True),
        ("no judge named", not (text("provider") or text("judge_agent")))) if gone]
    raw_pilot = row.get("pilot")
    pilot = {k: raw_pilot[k] for k in ("code", "support", "at_bar") if k in raw_pilot and nonneg_int(raw_pilot[k])} if isinstance(raw_pilot, dict) else None
    return {"reservation": text("reservation"), "step": text("step"), "settled": rs.number(row.get("at")), "arm": arm if arm in (*ARMS, None) else UNREAD, "missing": lacks,
            "valid": row.get("valid") if isinstance(row.get("valid"), bool) else None, "pilot": pilot,
            "gated": row.get("gated") is True, "signal": "" if row.get("signal") == "" else text("signal"), **{k: text(k) for k in ("branch", "session", "reviewed", "verdict", "outcome", "provider", "judge_agent", "fallback", "agent")},
            "count_round": row["count_round"] if nonneg_int(row.get("count_round")) else None, **{k: row.get(k) is True for k in ("after_cap", "confirmed_s1")}}


def strata_of(d: Row) -> dict[str, str]:
    """The strata D, a root's first assigned decision, tells by itself (STRATA, bar the first look's third reader)."""
    judge = d["provider"] or ("claude" if d["judge_agent"] else "no judge")   # a Claude judge may be named by its agent alone
    return {"gated": "yes" if d["gated"] else "no", "builder": d["agent"] or "claude", "judge": judge,
            "fallback": "no judge" if judge == "no judge" else d["fallback"] or "unknown",
            "after_cap": "after cap" if d["after_cap"] else "ordinary", "confirmed_s1": "confirmed S1" if d["confirmed_s1"] else "none"}


def ruling_bin(d: Row) -> str:
    """Control-contrast verdict bin for one decision: PATCH, REDESIGN_IN_PLACE, SPLIT_AND_REDO, invalid or lost."""
    if d.get("verdict") is None:
        return "lost"
    if d.get("valid") is not True:
        return "invalid"
    return d["verdict"]


def order(d: Row) -> tuple[float, str, str]:
    """Reservation time where read, settlement otherwise; deterministic ties pending the ref's order check."""
    at = d.get("reserved", d["settled"])
    return math.inf if at is None else at, d["reservation"] or "", json.dumps(d, sort_keys=True)


# ---------- the roots ----------

def families(rows: list[Row], crossed: set[Any], peer: Any) -> dict[str, Row]:
    """{step: {why, decisions}} of every decision ROWS hold, whatever its day or arm, each reservation once. CROSSED holds the
    reservations that another copy gives to a step the fence closes."""
    out: dict[str, Row] = collections.defaultdict(lambda: {"why": set(), "decisions": []})
    copies: dict[Any, dict[str, Row]] = collections.defaultdict(dict)
    lost = []
    for row in rows:
        if not whole_step(row):
            lost.append(row)
            continue
        family = out[row["step"]]
        family["why"] |= {"a decision's %s does not read" % k for k in faults(row, peer)}
        same = json.dumps({k: v for k, v in row.items() if k != "at"}, sort_keys=True)
        # one with no id is a copy of none but its own likeness
        held = copies[row["reservation"] if said(row.get("reservation")) else ("", same)]
        when = [x for x in (peer.rs.number(row.get("at")), peer.rs.number(held.get(same, {}).get("at"))) if x is not None]
        held[same] = {**row, "at": min(when, default=None)}
    for key, held in copies.items():
        for row in held.values():
            out[row["step"]]["decisions"].append(decision(row, peer.rs))
            if len(held) > 1 or key in crossed:
                out[row["step"]]["why"].add("copies of one reservation disagree")
    for row in lost:   # its reservation may still say whose it is
        owners = copies.get(row["reservation"], {}) if said(row.get("reservation")) else {}
        if not owners:
            raise peer.rs.Refused("an early-redesign row names no step that reads")
        for one in owners.values():
            out[one["step"]]["why"].add("a decision's step does not read")
    for family in out.values():
        family["decisions"].sort(key=order)
        if set(ARMS) <= {d["arm"] for d in family["decisions"]}:
            family["why"].add("its decisions drew both arms")
    return out


def arm_of(some: list[Row]) -> str:
    drawn = {d["arm"] for d in some} - {None}
    return NONE if not drawn else BOTH if set(ARMS) <= drawn else next((a for a in ARMS if a in drawn), UNREAD)


def retried(root: Row) -> bool:
    """Whether one step was drawn for on two branches; a split's rest with a draw of its own is no second try."""
    tried = collections.defaultdict(set)
    for d in root["decisions"]:
        if d["arm"] is not None:
            tried[d["step"]].add(d["branch"])
    return any(len(branches) > 1 for branches in tried.values())


def told(roots: list[Row]) -> dict[str, Any]:
    """An arm's row. Its decisions are those the draw made; a root's others stay in its own list, and in `no_arm`."""
    drawn = [d for r in roots for d in r["decisions"] if d["arm"] is not None]
    # a build still open may yet be fixed: its rounds so far stand apart, or the arm with the younger steps reads cheaper
    scored = [r for r in roots if r["build_complete"] and r["landed"]]
    so_far = [r for r in roots if r["build_complete"] and not r["landed"]]
    return {"roots": len(roots), "signalled": sum(r["signalled"] for r in roots), "proposal alone": sum(not r["signalled"] for r in roots),
            "gated": sum(r["gated"] for r in roots), "retried": sum(map(retried, roots)), "decisions": len(drawn),
            "landed": sum(r["landed"] for r in roots), "aged": sum(r["aged"] for r in roots),
            "aged_landed": sum(r["landed"] and r["aged"] for r in roots), "young": sum(not r["aged"] for r in roots),
            "prs": len({(pr["repo"], pr["number"]) for r in roots for pr in r["prs"]}),
            "build_loops": sum(r["build_loops"] for r in roots), "build_scored": len(scored),
            "rounds": sum(r["rounds"] for r in scored),
            "rounds_median": round(statistics.median([r["rounds"] for r in scored]), 2) if scored else None,
            "found": sum(r["found"] for r in scored), "found_lower_bound": sum(r["found_lower_bound"] for r in scored),
            "third_only": sum(r["third_only"] for r in scored), "build_open": len(so_far), "rounds_open": sum(r["rounds"] for r in so_far), "found_open": sum(r["found"] for r in so_far),
            "stuck": sum(r["stuck"] for r in roots), "fast": sum(r["fast"] for r in roots),
            "landing_scored": sum(r["landing_scored"] for r in roots), "landing_found": sum(r["landing_found"] or 0 for r in roots),
            **{"landing_" + k: sum(r["landing_" + k] for r in roots) for k in ("looks", "audited", "skipped", "held", "unscored", "unseen")},
            **{w: sum(w in d["missing"] for d in drawn) for w in ("no ruling", "the ruling was not valid", "no judge named")}}


# ---------- explicit ownership, before any selection ----------

def git(top: str, *args: str) -> str | None:  # cq: git-wrapper bounded, preserves separators and forbids lazy downloads
    """OLD's bounded read, anchored to this checkout even if its gitfile is damaged. Never downloads an object."""
    try:
        r = subprocess.run(["git", "-C", str(top), "--git-dir=" + str(Path(top).absolute() / ".git"), "--literal-pathspecs",
                            "-c", "log.showSignature=false", "-c", "log.follow=false", *args], stdin=subprocess.DEVNULL,
                           capture_output=True, timeout=120, env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "", "GIT_OPTIONAL_LOCKS": "0"})
        return r.stdout.decode("utf-8") if r.returncode == 0 and not (args[0] == "for-each-ref" and r.stderr) else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def ref_text(path: Path) -> str:
    """One regular loose ref, following links inside git as git does, with a bounded read."""
    if not stat.S_ISREG(os.stat(path).st_mode):
        raise ValueError("a ref is no regular file")
    with path.open("rb") as stream:
        raw = stream.read(8193)
    if len(raw) > 8192:
        raise ValueError("a ref is too long")
    return raw.decode("utf-8").strip()


def ref_value(top: str, common: Path, name: str, loose: dict[str, str]) -> str:
    """Resolve a loose hash or symbolic ref, independently of git's directory enumeration."""
    seen = set()
    while name not in seen:
        seen.add(name)
        value = loose.get(name)
        if value is None:
            path = common
            for part in name.split("/"):
                with os.scandir(path) as entries:
                    present = any(e.name == part for e in entries)
                path /= part
                if not present:
                    value = (git(top, "rev-parse", "--verify", name) or "").strip()
                    break   # proved no loose override: git can read the packed target
            else:
                value = ref_text(path)
        if re.fullmatch(r"[0-9a-f]{40,64}", value):
            return value
        name = value.removeprefix("ref: ")
        if name == value or not name.startswith("refs/") or any(p in ("", ".", "..") for p in name.split("/")):
            break
    raise ValueError("a ref does not resolve")


def loose_round_refs(top: str, rs: Any) -> dict[str, str]:
    """Prove relevant loose directories and ancestors readable, including linked and common git layouts.
    Their values must agree with git: an unread loose directory can silently expose an older packed tip."""
    common = git(top, "rev-parse", "--path-format=absolute", "--git-common-dir")
    try:
        if common is None:
            raise ValueError("no common git directory")
        root = Path(common.rstrip("\n"))
        with os.scandir(root) as entries:
            has_refs = any(e.name == "refs" for e in entries)
        if not has_refs:
            return {}
        with os.scandir(root / "refs") as entries:
            namespaces = {e.name for e in entries} & {"build-review", "build-review-origin"}
        ancestors = {(os.stat(p).st_dev, os.stat(p).st_ino) for p in (root, root / "refs")}
        stack = [(root / "refs" / n, "refs/" + n, ancestors) for n in namespaces]
        loose = {}
        while stack:
            folder, name, parents = stack.pop()
            info = os.stat(folder)
            inode = (info.st_dev, info.st_ino)
            if inode in parents:
                raise ValueError("a ref directory cycles")
            with os.scandir(folder) as entries:
                for entry in entries:
                    if entry.name.startswith(".") or entry.name.endswith(".lock"):
                        continue
                    child = name + "/" + entry.name
                    if stat.S_ISDIR(entry.stat().st_mode):
                        stack.append((Path(entry.path), child, parents | {inode}))
                    else:
                        loose[child] = ref_text(Path(entry.path))
        return {name: ref_value(top, root, name, loose) for name in loose}
    except (OSError, ValueError, RuntimeError) as err:
        raise rs.Refused("the loose round ref inventory does not read") from err


def unit(doc: str, sid: str) -> str:
    return "%s#%s" % (quote(unquote(doc), safe="/._-"), sid)


def targets(t: Row, peer: Any) -> set[str]:
    """Explicit units only: original identities, built targets, or a named doc and ids."""
    if whole_step(t):
        return peer.units(t["step"])
    if t.get("built"):
        return {unit(*x.rsplit(":", 1)) for x in t["built"].split(",") if ":" in x} if isinstance(t["built"], str) else set()
    if t.get("_group"):
        return peer.units(t["_group"])
    doc, ids = t.get("doc"), t.get("from") if t.get("kind") == "split" else t.get("steps")
    if isinstance(ids, str) and "=" in ids:
        fields = dict(x.split("=", 1) for x in ids.split() if "=" in x)
        doc, ids = fields.get("doc", doc), fields.get("steps", "")
    ids = ids.split(",") if isinstance(ids, str) else ids
    return {unit(doc, s) for s in ids if isinstance(s, str) and re.fullmatch(r"S\d+", s)} if said(doc) and isinstance(ids, list) else set()


def name_groups(marks: list[tuple[str, Row]], work: list[Row], peer: Any) -> None:
    """Mark as `_group` each trailer and loop that names a group over two docs by its ids and one doc. A Claude build's
    trailers name a single `doc=` beside every id (clean_steps), so the other doc's step reads as one of the first's.
    Only the one group reserved on that branch, with the same ids, and never where the words already name its units."""
    groups: dict[tuple[str, str], set[str]] = collections.defaultdict(set)
    for p, m in marks:
        if m["kind"] == "approach" and whole_step(m) and len({u.partition("#")[0] for u in peer.units(m["step"])}) > 1:
            for b in m["branches"]:
                groups[(p, b)].add(m["step"])
    if not groups:
        return
    named = [(p, m["branches"], m) for p, m in marks if original_kind(m["kind"]) not in ("split", "approach")]
    for p, branches, t in [*named, *((d["project"].lower(), {d["branch"]}, d) for d in work)]:
        here = set().union(*(groups.get((p, b), set()) for b in branches))
        if not here or t.get("built") or whole_step(t):
            continue
        us = targets(t, peer)
        docs, ids = ({u.partition("#")[i] for u in us} for i in (0, 2))
        fit = [g for g in here for own in [peer.units(g)] if us and not us <= own and
               ids == {u.partition("#")[2] for u in own} and docs <= {u.partition("#")[0] for u in own}]
        if len(fit) == 1:
            t["_group"] = fit[0]


def loop_refs(d: Row) -> set[str]:
    """Only readable trailer identities can corroborate a loop; an end clock establishes no ref order."""
    rounds = d.get("rounds")
    refs = [r.get("trailer") for r in rounds if isinstance(r, dict)] if isinstance(rounds, list) else []
    redesigns = d.get("redesigns")
    if isinstance(redesigns, list):
        refs += redesigns
    sp = d.get("split")
    refs += [d.get("continue_trailer"), sp.get("trailer") if isinstance(sp, dict) else None]
    return {ref for ref in refs if said(ref)}


def ended_reservations(marks: list[tuple[str, Row]], work: list[Row], peer: Any) -> tuple[set, set]:
    """Exact reserving-loop ends, including the log written before decision settlement, and ambiguous matches.
    A zero-round end names its unchanged head in `tip`; other loops name reviewed heads in their rounds. No clock join."""
    ended, ambiguous = set(), set()
    for d in work:
        if peer.rs.number(d.get("ended")) is None or safe_stage(d, peer.rs) != "build":
            continue
        rounds = d.get("rounds")
        heads = {r["reviewed"] for r in rounds if isinstance(r, dict) and said(r.get("reviewed"))} if isinstance(rounds, list) else set()
        if rounds == [] and said(d.get("tip")):
            heads.add(d["tip"])
        for head in heads:   # one loop may reserve again at a later head: only one head's two reservations are ambiguous
            matched = {(p, m["sha"]) for p, m in marks if m["kind"] == "approach" and d["project"].lower() == p and
                       m["branches"] == {d["branch"]} and said(d.get("session")) and d["session"] == m.get("session") and m.get("reviewed") == head}
            (ended if len(matched) == 1 else ambiguous).update(matched)
    return ended, ambiguous


def original_kind(kind: str) -> str:
    base = kind[len("replayed-"):] if kind.startswith("replayed-") else kind
    return base if base in RECLASSIFIED else kind


def split_edge(t: Row) -> tuple[str, frozenset[str], str] | None:
    """A complete normalized edge; a reported edge can corroborate, never create, a trailer's edge."""
    doc, sources, child = t.get("doc"), t.get("from"), t.get("step")
    sources = sources.split(",") if isinstance(sources, str) else sources
    if not said(doc) or not isinstance(sources, list) or not sources or not all(
            isinstance(s, str) and re.fullmatch(r"S\d+", s) for s in [*sources, child]):
        return None
    return quote(unquote(doc), safe="/._-"), frozenset(sources), child


def mark_units(t: Row, project: str, peer: Any) -> set[str]:
    normal = {**t, "kind": original_kind(t["kind"])}
    units = targets(normal, peer)
    edge = split_edge(normal) if normal["kind"] == "split" else None
    if edge:
        units.add(unit(edge[0], edge[2]))
    prefix = t["step"].partition(":")[0] if whole_step(t) else quote(project, safe="._-")
    return {prefix + ":" + u for u in units}


def replay_order(copies: dict[str, Row], history: dict[str, str]) -> None:
    """Resolve original parents through aliases before taking transitive ancestry; replay placement supplies no order.
    A parent that does not read is a fault of the order alone: it leaves out what leans on that order, never the project."""
    aliases = {a: key for key, m in copies.items() for a in m["aliases"]}
    parents = {}
    for key, m in copies.items():
        for original in m.pop("legacy_parents"):
            m["parents"].add(history.get(original, "unread"))
        resolved = set()
        for parent in m.pop("parents"):
            seen = set()
            while parent != "root" and parent not in aliases and parent in history and parent not in seen:
                seen.add(parent)
                parent = history[parent]
            resolved.add(aliases.get(parent, parent))
        if any(p not in copies and p != "root" for p in resolved) or len(resolved) > 1:
            m["order_unread"] = True
        parents[key] = resolved - {"root"}
    for key, m in copies.items():
        before, cycle = walk(parents[key], parents)
        m["after"] = before
        m["order_unread"] |= cycle or key in before or any(copies[p]["order_unread"] for p in before if p in copies)


def round_refs(top: str, rs: Any) -> str:
    """The round refs git lists, agreeing with the loose files. Another session may write one between the two reads, so
    both are taken again before a standing disagreement refuses."""
    for left in (2, 1, 0):
        refs = git(top, "for-each-ref", "--format=%(refname) %(objectname)", "refs/build-review/", "refs/build-review-origin/")
        if refs is None:
            raise rs.Refused("the round ref enumeration does not read")
        listed = dict(line.split() for line in refs.splitlines() if len(line.split()) == 2)
        try:
            if all(listed.get(ref) == tip for ref, tip in loose_round_refs(top, rs).items()):
                return refs
        except rs.Refused:
            if not left:
                raise
    raise rs.Refused("the loose round ref inventory disagrees with git")


class Repo:
    """One authorized checkout's local evidence and bounded GitHub PR reads. A log's `repo` is never an authority."""

    def __init__(self, top: str, project: str, peer: Any, fence: Any) -> None:
        self.top, self.project, self.peer, self.docs = top, project, peer, {}
        self.why: set[str] = set()
        self.marks, self.refs = [], []
        self.fenced_refs = 0
        self.main, self.base, self.slug = None, None, None
        self.asked: dict[str, list[Row] | None] = {}
        self.branch_prs: dict[str, list[Row] | None] = {}
        self.inspected: dict[str, Row] = {}
        self.named: str | None = None
        if not top:
            self.why.add("the checkout has no unique physical folder")
            return
        if git(top, "rev-parse", "--git-dir") is None:
            self.why.add("the checkout does not read")
            return
        origin = git(top, "config", "--get", "remote.origin.url")
        m = SLUG_RE.match((origin or "").strip())
        if m:
            slug = (m.group(1), m.group(2))
            if not fence.slug_open("/".join(slug), top):
                self.why.add("the checkout's remote is fenced")
                return
            self.slug = slug
        try:
            cfg = json.loads((Path(top) / ".claude/workflow.json").read_text())
        except FileNotFoundError:
            cfg = {}
        except (OSError, ValueError, RecursionError):
            self.why.add("the main branch configuration does not read")
            cfg = {}
        default = (git(top, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD") or "origin/main").strip().partition("/")[2]
        main = cfg.get("main", default) if isinstance(cfg, dict) else ""
        if not said(main) or not re.fullmatch(r"[\w./-]+", main) or main.startswith("/") or main.endswith("/") or "//" in main or ".." in main.split("/"):
            self.why.add("the main branch configuration does not read")
            main = "main"
        self.base = main
        ref = "refs/remotes/origin/" + main if origin is not None else "refs/heads/" + main
        self.main = (git(top, "rev-parse", "--verify", ref + "^{commit}") or "").strip() or None
        if not self.main:
            self.why.add("main does not read")
        self.read_marks(fence)

    def read_marks(self, fence: Any) -> None:
        refs = round_refs(self.top, self.peer.rs)
        copies: dict[str, Row] = {}
        history: dict[str, str] = {}
        for line in refs.splitlines():
            fields_ = line.split()
            if len(fields_) != 2:
                raise self.peer.rs.Refused("the round ref enumeration does not read")
            ref, tip = fields_
            branch = ref.split("/", 2)[2]
            visible = True
            text = git(self.top, "log", "--first-parent", "--reverse", "--format=%H%x00%ct%x00%B%x01", tip)
            if text is None:
                self.why.add("a round ref does not read")
                continue
            prior = "root"
            for chunk in text.split("\x01"):
                if not chunk.strip("\n"):
                    continue
                fields_ = chunk.strip("\n").split("\0", 2)
                if len(fields_) != 3 or not re.fullmatch(r"[0-9a-f]{40,64}", fields_[0]) or not fields_[1].lstrip("-").isdigit():
                    self.why.add("a round trailer stream does not read")
                    continue
                sha, at, body = fields_
                was = re.findall(r"^Replayed-From: ([0-9a-f]{40,64})\s*$", body, re.M)
                after = re.findall(r"^Replayed-After: (.*)$", body, re.M)
                parent = after[0] if len(set(after)) == 1 else "unread" if after else prior
                for alias in [sha, *was] if after else [sha]:
                    history[alias] = parent if history.get(alias, parent) == parent else "unread"
                prior = sha
                match = re.search(r"^Build-review: ([\w-]+)(?: (.*))?$", body, re.M)
                if not match:
                    continue
                fields = dict(x.split("=", 1) for x in (match[2] or "").split() if "=" in x)
                own = unquote(fields.get("step", "").partition(":")[0]) if match[1] == "approach" else self.project
                if not fence.names_open((own or self.project, self.top, None)):
                    visible = False
                    continue
                key = was[0] if was else sha
                m = {**fields, "kind": match[1], "sha": key, "at": int(at), "branch": branch, "number": (match[2] or "").partition(" ")[0]}
                old = copies.setdefault(key, {**m, "aliases": set(), "branches": set(), "parents": set(), "legacy_parents": set(),
                                               "after": set(), "order_unread": False, "why": set(), "variants": []})
                first = old["variants"][0] if old["variants"] else m
                if original_kind(first["kind"]) != original_kind(m["kind"]) or any(
                        first.get(k) != m.get(k) for k in (set(first) | set(m)) - {"at", "branch", "kind"}):
                    old["why"].add("replayed trailers disagree")
                if m not in old["variants"]:
                    old["variants"].append(m)
                if original_kind(old["kind"]) == original_kind(m["kind"]) and m["kind"].startswith("replayed-"):
                    old["kind"] = m["kind"]   # the writer's inactive classification wins over a stale active copy
                old["aliases"].update([sha, *was])
                old["branches"].add(branch)
                old["at"] = min(old["at"], m["at"])
                if after:
                    old["parents"].update(after)
                elif was:
                    old["legacy_parents"].add(key)
                else:
                    old["parents"].add(history[sha])
            if visible:
                self.refs.append({"ref": ref, "tip": tip})
            else:
                self.fenced_refs += 1
        replay_order(copies, history)
        for m in copies.values():
            m["conflict_units"] = set().union(*(mark_units(v, self.project, self.peer) for v in m["variants"])) if m["why"] else set()
            if m["kind"] == "approach" and not whole_step(m):
                m["step"] = next((v["step"] for v in m["variants"] if whole_step(v)), m.get("step"))
        self.marks = list(copies.values())

    def status(self, u: str) -> str | None:
        doc, _, sid = u.partition("#")
        if not sid or not self.main:
            return None
        doc = unquote(doc)
        if doc not in self.docs:
            prefixes = {"/".join(doc.split("/")[:n]) for n in range(1, len(doc.split("/")) + 1)}
            names = git(self.top, "ls-tree", "-tz", self.main, "--", *sorted(prefixes))
            text = git(self.top, "show", self.main + ":" + doc) if names and any(x.endswith("\t" + doc) for x in names.split("\0")) else ""
            bad = names is None or text is None or any(x.split(" ", 1)[0] not in (("100644", "100755") if x.endswith("\t" + doc) else ("040000",)) for x in (names or "").split("\0") if x.partition("\t")[2] in prefixes)
            try:
                parsed = self.peer.keel().keel_parse((text or "").split("\n"))["steps"]
            except (OSError, ImportError, ValueError, TypeError, AttributeError, KeyError, RecursionError):
                bad, parsed = True, []
            self.docs[doc] = None if bad or len({s["id"] for s in parsed}) != len(parsed) else {s["id"]: s["status"] or "unread" for s in parsed}
        return self.docs[doc].get(sid) if self.docs[doc] is not None else "unread"

    def get(self, path: str) -> list[Row] | None:
        if path not in self.asked:
            api = getattr(self.peer.core(), "api", None)
            if not self.slug or not callable(api):
                self.asked[path] = None
            else:
                code, got = api("GET", "/repos/%s/%s" % ("/".join(self.slug), path))
                self.asked[path] = got if code == 200 and isinstance(got, list) and all(isinstance(x, dict) for x in got) else None
        return self.asked[path]

    def misnamed(self) -> str:
        """Why GitHub's own name for this repository rules its pull requests out, or "": a renamed or transferred one
        answers under its new name, or with an empty list, and either would read as "nothing landed". Asked once."""
        if self.named is None:
            api = getattr(self.peer.core(), "api", None)
            code, got = api("GET", "/repos/%s" % "/".join(self.slug)) if self.slug and callable(api) else (None, None)
            full = got.get("full_name") if code == 200 and isinstance(got, dict) else None
            self.named = ("a branch's pull requests do not read" if not said(full) else
                          "" if full.lower() == "/".join(self.slug).lower() else "the checkout's origin names another repository")
        return self.named

    def pulls(self, branch: str) -> list[Row] | None:
        """All pull requests for BRANCH via bounded paginated GETs; None on error, bad shape or truncation."""
        if branch not in self.branch_prs:
            if not self.slug:
                self.branch_prs[branch] = None
                return None
            seen: dict[int, Row] = {}
            for page in range(1, MAX_PAGES + 1):
                path = "pulls?state=all&sort=created&direction=asc&per_page=%d&head=%s:%s&page=%d" % (
                    PER_PAGE, quote(self.slug[0], safe=""), quote(branch, safe=""), page)
                rows = self.get(path)
                if rows is None:
                    self.branch_prs[branch] = None
                    return None
                for p in rows:
                    num = p.get("number")
                    if not isinstance(num, int) or isinstance(num, bool) or num <= 0 or (num in seen and seen[num] != p):
                        self.branch_prs[branch] = None
                        return None
                    seen[num] = p
                if len(rows) < PER_PAGE:
                    self.branch_prs[branch] = list(seen.values())
                    break
            else:
                self.branch_prs[branch] = None   # truncated: reached page cap with a full page
        return self.branch_prs[branch]

    def on_main(self, sha: str) -> str:
        """Whether SHA exists locally as a commit and is an ancestor of selected main: yes, no, missing or unread."""
        if not self.main:
            return "unread"
        if (git(self.top, "cat-file", "-t", sha) or "").strip() != "commit":
            return "missing"
        base = git(self.top, "merge-base", sha, self.main)
        if base is None:
            return "unread"
        return "yes" if base.strip() == sha else "no"

    def inspect_branch(self, branch: str) -> Row:
        """Validated PR inventory for BRANCH into this repo's configured base; cached per branch."""
        if branch in self.inspected:
            return self.inspected[branch]
        misnamed = self.misnamed()
        prs = None if misnamed else self.pulls(branch)
        if prs is None or not self.base or not self.slug:
            res: Row = {"error": misnamed or "a branch's pull requests do not read", "matching": [], "merged": []}
            self.inspected[branch] = res
            return res
        expected = ("%s/%s" % self.slug).lower()
        matching, merged = [], []
        for p in prs:
            head, base = p.get("head"), p.get("base")
            if not isinstance(head, dict) or not isinstance(base, dict):
                res = {"error": "a pull request does not read", "matching": [], "merged": []}
                self.inspected[branch] = res
                return res
            if (pr_repo_slug(head) != expected or head.get("ref") != branch or
                    pr_repo_slug(base) != expected or base.get("ref") != self.base):
                continue
            state, raw_at, flag = p.get("state"), p.get("merged_at"), p.get("merged")
            if state not in ("open", "closed") or (flag is not None and not isinstance(flag, bool)):
                res = {"error": "a pull request's state does not read", "matching": [], "merged": []}
                self.inspected[branch] = res
                return res
            if (flag is not None and flag != bool(raw_at)) or (raw_at is not None and state != "closed"):
                res = {"error": "a pull request has a contradictory state", "matching": [], "merged": []}
                self.inspected[branch] = res
                return res
            matching.append(p)
            if raw_at is not None:
                merged_at = parse_iso(raw_at)
                merge_sha, head_sha = p.get("merge_commit_sha"), head.get("sha")
                if merged_at is None or not isinstance(merge_sha, str) or not SHA_RE.fullmatch(merge_sha) or not isinstance(head_sha, str) or not SHA_RE.fullmatch(head_sha):
                    res = {"error": "a merged pull request's commit does not read", "matching": [], "merged": []}
                    self.inspected[branch] = res
                    return res
                anc = self.on_main(merge_sha)
                if anc != "yes":
                    why = "a merge commit is missing locally" if anc == "missing" else "a merged pull request is not on main"
                    res = {"error": why, "matching": [], "merged": []}
                    self.inspected[branch] = res
                    return res
                merged.append({"repo": expected, "number": p["number"], "branch": branch,
                               "head": head_sha, "merge_commit": merge_sha, "merged_at": merged_at})
        merged.sort(key=lambda x: (x["merged_at"], x["number"]))
        res = {"error": None, "matching": matching, "merged": merged}
        self.inspected[branch] = res
        return res


def pr_repo_slug(side: Row) -> str | None:
    repo = side.get("repo")
    if not isinstance(repo, dict):
        return None
    full = repo.get("full_name")
    if said(full) and full.count("/") == 1:
        return full.lower()
    owner = (repo.get("owner") or {}).get("login") if isinstance(repo.get("owner"), dict) else None
    name = repo.get("name")
    return ("%s/%s" % (owner, name)).lower() if said(owner) and said(name) else None


def parse_pr_ref(ref: Any) -> tuple[str, int] | None:
    if not isinstance(ref, str):
        return None
    m = PR_REF_RE.fullmatch(ref)
    return (m.group(1).lower(), int(m.group(2))) if m else None


def finisher_matches_repo(r: Row, repo: Repo, project: str) -> bool:
    expected = ("%s/%s" % repo.slug).lower() if repo.slug else ""
    parsed = parse_pr_ref(r.get("pr_ref"))
    if parsed and expected and parsed[0] != expected:
        return False
    if said(r.get("slug")) and expected:
        return r["slug"].lower() == expected
    if parsed and expected:
        return parsed[0] == expected
    label = r.get("repo") or r.get("project")
    return said(label) and os.path.basename(label.rstrip("/")).lower() == project


def loop_links(d: Row, proj: str, branch: str, repo: Repo | None, peer: Any) -> Row:
    """Exact trailer, reservation and target links for one build loop D on (PROJ, BRANCH); shared by S30 and S31."""
    prefix = quote(proj, safe="._-") + ":"
    rounds = d.get("rounds")
    heads = {r["reviewed"] for r in rounds if isinstance(r, dict) and said(r.get("reviewed"))} if isinstance(rounds, list) else set()
    if rounds == [] and said(d.get("tip")):
        heads.add(d["tip"])
    heads |= {t for t in d.get("_prior_tips", ()) if said(t)}
    marks = repo.marks if repo else []
    redesigns = d.get("redesigns")
    redo_refs = {x for x in redesigns if said(x)} if isinstance(redesigns, list) else set()
    if redo_refs and said(d.get("session")):
        for m in marks:
            if (branch in m["branches"] and original_kind(m["kind"]) == "redesign-auto" and
                    redo_refs & m["aliases"] and d["session"] == m.get("session") and said(m.get("pre"))):
                heads.add(m["pre"])
    sp = d.get("split")
    refs = {r["trailer"] for r in rounds if isinstance(r, dict) and said(r.get("trailer"))} if isinstance(rounds, list) else set()
    if isinstance(sp, dict) and said(sp.get("trailer")):
        refs.add(sp["trailer"])
    cont = d.get("continue_trailer")
    if said(cont):
        for m in marks:
            if branch in m["branches"] and original_kind(m["kind"]) == "continue" and cont in m["aliases"] and said(m.get("hit")):
                refs.add(m["hit"])
    linked: list[tuple[Row, set[str]]] = []
    linked_shas: set[str] = set()
    linked_res: set[str] = set()
    ambiguous_res: set[str] = set()
    for m in marks:
        if branch not in m["branches"]:
            continue
        kind = original_kind(m["kind"])
        if kind in ("round", "split", "approach") and refs & m["aliases"]:
            mt = peer.units(m["step"]) if m["kind"] == "approach" and whole_step(m) else targets({**m, "kind": kind}, peer)
            linked.append((m, {prefix + u for u in mt}))
            linked_shas.add(m["sha"])
            if m["kind"] == "approach":
                linked_res.add(m["sha"])
    if said(d.get("session")):
        for head in sorted(heads):
            matched = [m for m in marks if m["kind"] == "approach" and whole_step(m) and branch in m["branches"] and
                       d["session"] == m.get("session") and m.get("reviewed") == head]
            if len(matched) == 1:
                m = matched[0]
                linked_res.add(m["sha"])
                if m["sha"] not in linked_shas:
                    linked.append((m, {prefix + u for u in peer.units(m["step"])}))
                    linked_shas.add(m["sha"])
            elif len(matched) > 1:
                ambiguous_res |= {m["sha"] for m in matched}
    dt_raw = targets(d, peer)
    if isinstance(sp, dict):
        dt_raw |= targets({**sp, "kind": "split"}, peer)
    dt = {prefix + u for u in dt_raw}
    has_untargeted_built = any(m.get("built") and not mt for m, mt in linked)
    bad_built = any(m.get("built") and m.get("built") != "-" and not mt for m, mt in linked)
    return {"heads": heads, "refs": refs, "linked": linked, "linked_res": linked_res, "ambiguous_res": ambiguous_res,
            "dt": dt, "has_untargeted_built": has_untargeted_built, "bad_built": bad_built}


def part_loops_on(proj: str, branch: str, part: str, allowed_units: set[str], repo: Repo,
                  branch_work: list[Row], peer: Any,
                  branch_units: dict[tuple[str, str], set[str]]) -> list[Row]:
    """Round-linked build loops in BRANCH_WORK for PART on (PROJ, BRANCH); target agreement required where both speak."""
    explicit, unnamed = [], []
    part_full = quote(proj, safe="._-") + ":" + part
    branch_ok = branch_units[(proj, branch)] <= allowed_units
    for d in branch_work:
        dt_own = {quote(proj, safe="._-") + ":" + u for u in targets(d, peer)}
        if dt_own and part_full not in dt_own:
            continue
        info = loop_links(d, proj, branch, repo, peer)
        linked = info["linked"]
        if not linked or any(mt and part_full not in mt for _, mt in linked):
            continue
        if any(part_full in mt for _, mt in linked) or (part_full in dt_own and not info["has_untargeted_built"]):
            explicit.append(d)
        elif branch_ok:
            unnamed.append(d)
    if not unnamed:
        return explicit
    explicit_oids = {d["original_id"] for d in explicit if said(d.get("original_id"))}
    return explicit + [d for d in unnamed if said(d.get("original_id")) and d["original_id"] in explicit_oids]


def bad_finisher_row(r: Row) -> bool:
    """Whether a finisher-rotation row carries a malformed non-null link field."""
    if any(r.get(k) is not None and not said(r[k]) for k in ("original_id", "build_tip", "landed_head", "branch", "pr_ref")):
        return True
    return r.get("pr_ref") is not None and parse_pr_ref(r["pr_ref"]) is None


def explicit_prs(branch: str, merged: list[Row], loop_pairs: set[tuple[str, str]],
                 finishes_by_pr: dict[int, list[Row]], repo_finishes: list[Row]) -> tuple[list[Row], set[str]]:
    """Merged PRs explicitly proved by (original_id, build_tip) -> (pr_ref, landed_head), plus any contradictions."""
    out, why = [], set()
    for pr in merged:
        rows = finishes_by_pr.get(pr["number"], [])
        hits = [r for r in rows if r.get("branch") == branch and said(r.get("original_id")) and said(r.get("build_tip")) and
                (r["original_id"], r["build_tip"]) in loop_pairs and said(r.get("landed_head")) and r["landed_head"] == pr["head"]]
        if not hits:
            continue
        oid = hits[0]["original_id"]
        hit_pairs = {(r["original_id"], r["build_tip"]) for r in hits}
        bad = set()
        if any(r.get("original_id") is not None and r.get("original_id") != oid for r in rows):
            bad.add("a pull request belongs to different work")
        if any(r.get("landed_head") is not None and r.get("landed_head") != pr["head"] for r in rows):
            bad.add("a landing link's head disagrees with its pull request")
        if any(said(r.get("branch")) and r["branch"] != branch for r in rows):
            bad.add("a landing link disagrees with its pull request")
        for r in repo_finishes:
            if said(r.get("original_id")) and said(r.get("build_tip")) and (r["original_id"], r["build_tip"]) in hit_pairs:
                if bad_finisher_row(r):
                    bad.add("a landing link does not read")
                elif r.get("landed_head") is not None:
                    if r["landed_head"] != pr["head"]:
                        bad.add("a landing link's head disagrees with its pull request")
                    parsed = parse_pr_ref(r.get("pr_ref"))
                    if r.get("pr_ref") is not None and (not parsed or parsed[1] != pr["number"]):
                        bad.add("a landing link names another pull request")
        if bad:
            why |= bad
        else:
            out.append(pr)
    return out, why


def single_branch_conflict(pr: Row, part_oids: set[str],
                           branch_finishes: list[Row], finishes_by_pr: dict[int, list[Row]],
                           branch_work: list[Row]) -> str | None:
    """Whether work-sizing records contradict crediting PR by branch name alone."""
    pr_rows = finishes_by_pr.get(pr["number"], [])
    if any(r.get("landed_head") is not None and r.get("landed_head") != pr["head"] for r in pr_rows):
        return "a landing link's head disagrees with its pull request"
    if any(said(r.get("branch")) and r["branch"] != pr["branch"] for r in pr_rows):
        return "a landing link disagrees with its pull request"
    if part_oids and any(r.get("original_id") is not None and r.get("original_id") not in part_oids for r in pr_rows):
        return "a pull request belongs to different work"
    for r in branch_finishes:
        if r.get("landed_head") is not None and r["landed_head"] != pr["head"]:
            return "a landing link's head disagrees with its pull request"
        parsed = parse_pr_ref(r.get("pr_ref"))
        if parsed and parsed[1] != pr["number"]:
            return "a landing link names another pull request"
    all_oids = ({d["original_id"] for d in branch_work if said(d.get("original_id"))} |
                {r["original_id"] for r in branch_finishes if said(r.get("original_id"))} |
                {r["original_id"] for r in pr_rows if said(r.get("original_id"))})
    other_work = (bool(part_oids) and bool(all_oids - part_oids)) or len(all_oids) > 1
    return "a reused branch has no explicit landing link" if other_work else None


def branch_landing(k: str, part: str, proj: str, branch: str, repo: Repo | None, f: Row,
                   initial: dict[str, set[str]], reached: dict[str, set[str]],
                   branch_roots: dict[tuple[str, str], set[str]], branch_units: dict[tuple[str, str], set[str]],
                   work: list[Row], finishes: list[Row], peer: Any) -> list[Row]:
    """Proved merged PRs for PART on (PROJ, BRANCH), recording every failure on F['why']."""
    if not repo or repo.why:
        if not repo:
            f["why"].add("a branch's pull requests do not read")
        return []
    info = repo.inspect_branch(branch)
    if info["error"]:
        f["why"].add(info["error"])
        return []
    if not info["merged"]:
        return []
    prefix = quote(proj, safe="._-") + ":"
    part_full = prefix + part
    allowed_units = initial[k] if part_full in initial[k] else {part_full}
    branch_work = [d for d in work if d["project"].lower() == proj and d["branch"] == branch and
                   safe_stage(d, peer.rs) == "build"]
    expected = ("%s/%s" % repo.slug).lower() if repo.slug else ""
    repo_finishes = [r for r in finishes if finisher_matches_repo(r, repo, proj)]
    branch_finishes = [r for r in repo_finishes if r.get("branch") == branch]
    finishes_by_pr: dict[int, list[Row]] = collections.defaultdict(list)
    for r in repo_finishes:
        parsed = parse_pr_ref(r.get("pr_ref"))
        if parsed and parsed[0] == expected:
            finishes_by_pr[parsed[1]].append(r)
    if any(bad_finisher_row(r) for r in branch_finishes) or any(
            bad_finisher_row(r) for pr in info["merged"] for r in finishes_by_pr.get(pr["number"], [])):
        f["why"].add("a landing link does not read")
        return []
    loops = part_loops_on(proj, branch, part, allowed_units, repo, branch_work, peer, branch_units)
    loop_pairs = {(d["original_id"], d["build_tip"]) for d in loops if said(d.get("original_id")) and
                  isinstance(d.get("build_tip"), str) and SHA_RE.fullmatch(d["build_tip"])}
    part_oids = {d["original_id"] for d in loops if said(d.get("original_id"))}
    linked, link_why = explicit_prs(branch, info["merged"], loop_pairs, finishes_by_pr, repo_finishes)
    if link_why:
        f["why"] |= link_why
        return []
    # work landed before the step's first assignment is not the assigned work, on whichever branch and by either road; a
    # split's rest has no assignment of its own and is not judged by this
    since = (f["first"] or {}).get("reserved") if part_full in initial[k] else None

    def early(prs: list[Row]) -> bool:
        if since is None or all(pr["merged_at"] >= since for pr in prs):
            return False
        f["why"].add("a pull request merged before the step's first assignment")
        return True

    if linked:
        return [] if early(linked) else linked
    same_parts = {prefix + x["unit"] for x in f["parts"] if branch in x["branches"]}
    unambiguous = (len(info["matching"]) == 1 and len(info["merged"]) == 1 and len(branch_roots[(proj, branch)]) == 1 and
                   branch_units[(proj, branch)] <= reached[k] and (len(same_parts) == 1 or same_parts <= initial[k]))
    if not unambiguous:
        f["why"].add("a reused branch has no explicit landing link")
        return []
    conflict = single_branch_conflict(info["merged"][0], part_oids, branch_finishes, finishes_by_pr, branch_work)
    if conflict:
        f["why"].add(conflict)
        return []
    return [] if early(info["merged"]) else [info["merged"][0]]


def expected_split_ref(doc: str, sid: str) -> str:
    """runwhy.split_ref's spelling for a split trailer's child (plain doc#sid, or hashed doc:<24hex>#sid)."""
    name = posixpath.normpath(unquote(doc))
    if not DOC_SHAPE_RE.fullmatch(name) or ".." in name:
        name = "doc:" + hashlib.sha256(name.encode("utf-8", "replace")).hexdigest()[:24]
    return "%s#%s" % (name, sid)


def loop_malformed(d: Row, rs: Any) -> bool:
    """Whether build loop record D has an unreadable shape or invalid round/fix-link fields."""
    if d.get("phase") is not None and not said(d["phase"]):
        return True
    rounds = d.get("rounds", [])
    if not isinstance(rounds, list) or not all(isinstance(r, dict) for r in rounds):
        return True
    if d.get("ended") is not None and rs.number(d["ended"]) is None:
        return True
    if d.get("started") is not None and rs.number(d["started"]) is None:
        return True
    if d.get("reviewed_at") is not None and rs.number(d["reviewed_at"]) is None:
        return True
    if d.get("reopened") is not None and not nonneg_int(d["reopened"]):
        return True
    if d.get("checked") is not None and not isinstance(d["checked"], dict):
        return True
    # build-review writes `tip` as "" where git did not answer at the loop's end: absent, not damaged
    if any(d.get(k) is not None and not said(d[k]) and (k, d[k]) != ("tip", "") for k in ("outcome", "session", "continue_trailer", "continued_by", "original_id", "tip")):
        return True
    if d.get("steps") is not None and not isinstance(d["steps"], str):
        return True
    if d.get("redesigns") is not None and (not isinstance(d["redesigns"], list) or not all(said(x) for x in d["redesigns"])):
        return True
    if d.get("fix_kind") is not None or d.get("fix_blob") is not None:
        if d.get("fix_kind") not in ("build", "landing") or not isinstance(d.get("fix_blob"), str) or not SHA_RE.fullmatch(d["fix_blob"]):
            return True
    for r in rounds:
        if r.get("found") is not None and not nonneg_int(r["found"]):
            return True
        if r.get("own") is not None and not (nonneg_int(r["own"]) and r["own"] <= (r.get("found") or 0)):
            return True
        if r.get("ledger") is not None and not (isinstance(r["ledger"], list) and all(
                isinstance(x, dict) and (x.get("verdict") is None or isinstance(x["verdict"], str)) for x in r["ledger"])):
            return True
        if r.get("trailer") is not None and (not isinstance(r["trailer"], str) or (r["trailer"] and not r["trailer"].isprintable())):
            return True
        if r.get("reviewed") is not None and not said(r["reviewed"]):
            return True
    return False


def round_ids(d: Row, aliases: dict[str, str]) -> list[tuple[Any, ...]]:
    """Stable per-round identities for D, canonicalizing trailer SHAs through replay aliases."""
    out = []
    for r in d.get("rounds", []):
        tr = r.get("trailer")
        if said(tr):
            out.append(("t", aliases.get(tr, tr)))
        else:
            out.append(("r", r.get("round"), r.get("reviewed"), r.get("at"), r.get("tip")))
    return out


def round_prefix_agrees(short: Row, full: Row) -> bool:
    """Whether SHORT's rounds agree with FULL's leading rounds on reviewed commit, finding count and diverge metadata."""
    return all(a.get(k) == b.get(k) for a, b in zip(short.get("rounds", []), full.get("rounds", []))
               for k in ("reviewed", "found", "diverge"))


def is_checked_completion(short: Row, full: Row, rs: Any) -> bool:
    """Whether FULL is build-review's `checked` completion of SHORT (`reviewed` -> `clean` at equal `ended`)."""
    end_f = rs.number(full.get("ended"))
    return (short.get("outcome") == "reviewed" and full.get("outcome") == "clean" and
            isinstance(full.get("checked"), dict) and short.get("checked") is None and
            end_f is not None and rs.number(full.get("reviewed_at")) == end_f and rs.number(short.get("ended")) == end_f and
            (short.get("reopened") or 0) == (full.get("reopened") or 0) and
            (short.get("steps") is None or short.get("steps") == full.get("steps")) and
            all(short.get(k) == full.get(k) for k in ("continued", "continued_by", "continue_trailer", "split_ref", "redesigns", "split")))


def continue_tuple(d: Row) -> tuple[Any, Any, Any] | None:
    if d.get("continued") is not None or said(d.get("continued_by")) or said(d.get("continue_trailer")):
        return d.get("continued"), d.get("continued_by"), d.get("continue_trailer")
    return None


def fold_prefix(short: Row, full: Row) -> bool:
    """Retain SHORT's prior outcomes, continues, split_refs and 0-round tips on FULL; False on metadata conflict."""
    for k in ("original_id", "fix_kind", "fix_blob"):
        if short.get(k) is not None and full.get(k) is not None and short[k] != full[k]:
            return False
    for k in ("original_id", "fix_kind", "fix_blob"):
        if full.get(k) is None and short.get(k) is not None:
            full[k] = short[k]
    if not short.get("rounds") and said(short.get("tip")):
        full["_prior_tips"].add(short["tip"])
    full["_prior_tips"] |= short["_prior_tips"]
    if said(short.get("outcome")):
        full["_prior_outcomes"].add(short["outcome"])
    full["_prior_outcomes"] |= short["_prior_outcomes"]
    ct = continue_tuple(short)
    if ct:
        full["_prior_continues"].append(ct)
    full["_prior_continues"].extend(short["_prior_continues"])
    if short.get("split_ref") is not None:
        full["_prior_split_refs"].append(short["split_ref"])
    full["_prior_split_refs"].extend(short["_prior_split_refs"])
    return True


def loop_sort_key(x: Row, rs: Any) -> tuple[Any, ...]:
    end_n = rs.number(x.get("ended"))
    is_chk = x.get("outcome") == "clean" and isinstance(x.get("checked"), dict) and end_n is not None and rs.number(x.get("reviewed_at")) == end_n
    return (-len(x["_rids"]), -(x.get("reopened") or 0), end_n is None, -(end_n or 0), not is_chk,
            json.dumps({k: v for k, v in x.items() if not k.startswith("_")}, sort_keys=True))


def merge_loop_pair(d: Row, c: Row, rs: Any) -> bool:
    """Attempt to fold earlier/prefix loop D into chosen loop C; sets `_conflict` on disagreement and returns merged."""
    rids, crids = d["_rids"], c["_rids"]
    d_end, c_end = rs.number(d.get("ended")), rs.number(c.get("ended"))
    d_start, c_start = rs.number(d.get("started")), rs.number(c.get("started"))
    d_reop, c_reop = d.get("reopened") or 0, c.get("reopened") or 0
    if rids:
        if crids[:len(rids)] == rids:
            same_end_ok = is_checked_completion(d, c, rs) or d_reop < c_reop or all(
                d.get(k) == c.get(k) for k in ("outcome", "continued", "continued_by", "continue_trailer",
                                               "split_ref", "steps", "redesigns", "split"))
            if ((d_start is not None and c_start is not None and d_start != c_start) or
                    not round_prefix_agrees(d, c) or
                    (d_end is not None and c_end is not None and d_end > c_end) or
                    (len(rids) == len(crids) and d_end is not None and c_end is not None and d_end == c_end and not same_end_ok) or
                    not fold_prefix(d, c)):
                c["_conflict"] = d["_conflict"] = "conflicting reopened loop logs"
                return False
            return True
        shared_t = {x for x in rids if x[0] == "t"} & {x for x in crids if x[0] == "t"}
        shared_r = d_start is not None and c_start == d_start and any(x == y for x in rids for y in crids)
        if shared_t or shared_r:
            c["_conflict"] = d["_conflict"] = "conflicting reopened loop logs"
        return False
    if crids:
        if d_start is not None and c_start == d_start:
            if (d_end is not None and c_end is not None and d_end > c_end) or not fold_prefix(d, c):
                c["_conflict"] = d["_conflict"] = "conflicting reopened loop logs"
                return False
            return True
        return False
    same_zero = (d_start == c_start and d_end == c_end and d_reop == c_reop and
                 all(d.get(k) == c.get(k) for k in ("outcome", "tip", "steps", "split_ref", "original_id", "build_tip")))
    if same_zero:
        return True
    if d_start is not None and c_start == d_start:
        valid_step = ((d_end is None and c_end is not None) or
                      (d_end is not None and c_end is not None and d_end < c_end) or
                      (d_end is not None and c_end is not None and d_end == c_end and (is_checked_completion(d, c, rs) or d_reop < c_reop)) or
                      (c_end is None and d_end is not None and d_reop < c_reop))
        if not valid_step or not fold_prefix(d, c):
            c["_conflict"] = d["_conflict"] = "conflicting reopened loop logs"
            return False
        return True
    return False


def dedup_loops(work: list[Row], repos: dict[str, Repo], peer: Any, want: str = "build") -> list[Row]:
    """Deduplicate reopened and copied loops of the stage WANT by round identity in order-independent fashion."""
    rs = peer.rs
    alias_map: dict[tuple[str, str], dict[str, str]] = collections.defaultdict(dict)
    for proj, repo in repos.items():
        for m in repo.marks:
            for b in m["branches"]:
                for a in m["aliases"]:
                    alias_map[(proj, b)][a] = m["sha"]
    groups: dict[tuple[str, str, Any], list[Row]] = collections.defaultdict(list)
    bad: list[Row] = []
    for raw in work:
        stage = safe_stage(raw, rs)
        if stage is not None and stage != want:
            continue
        d = {**raw, "_prior_outcomes": set(), "_prior_continues": [], "_prior_split_refs": [], "_prior_tips": set(),
             "_malformed": False, "_conflict": None}
        if stage is None or loop_malformed(d, rs):
            d["_malformed"] = True
            bad.append(d)
            continue
        proj, branch = d["project"].lower(), d["branch"]
        d["_rids"] = round_ids(d, alias_map.get((proj, branch), {}))
        groups[(proj, branch, d.get("session"))].append(d)
    kept: list[Row] = []
    for items in groups.values():
        items.sort(key=lambda x: loop_sort_key(x, rs))
        chosen: list[Row] = []
        for d in items:
            if not any(merge_loop_pair(d, c, rs) for c in chosen):
                chosen.append(d)
        kept.extend(chosen)
    # Two different sessions claiming the same canonical round trailer on one branch conflict.
    by_trailer: dict[tuple[str, str, str], list[Row]] = collections.defaultdict(list)
    for d in kept:
        for rid in d["_rids"]:
            if rid[0] == "t":
                by_trailer[(d["project"].lower(), d["branch"], rid[1])].append(d)
    for claimers in by_trailer.values():
        if len(claimers) > 1:
            for d in claimers:
                d["_conflict"] = "conflicting reopened loop logs"
    return kept + bad


def build_branch_maps(roots: set[str], families_: dict[str, Row], splits: set[tuple[frozenset[str], str]],
                      marks: list[tuple[str, Row]], work: list[Row], repos: dict[str, Repo], peer: Any
                      ) -> tuple[dict[tuple[str, str], set[str]], dict[tuple[str, str], set[str]], dict[str, set[tuple[str, str]]], dict[str, set[str]]]:
    """Shared (proj, branch) -> roots/units indices used by both landing and build-loop resolution."""
    branch_roots: dict[tuple[str, str], set[str]] = collections.defaultdict(set)
    branch_units: dict[tuple[str, str], set[str]] = collections.defaultdict(set)
    split_branches: dict[str, set[tuple[str, str]]] = collections.defaultdict(set)
    split_sources: dict[str, set[str]] = collections.defaultdict(set)
    for source, child in splits:
        split_sources[child] |= source
    for proj, m in marks:
        prefix = quote(proj, safe="._-") + ":"
        kind = original_kind(m["kind"])
        if kind in ("round", "split", "approach", "clean", "land"):
            us = {prefix + u for u in targets({**m, "kind": kind}, peer)}
            for b in m["branches"]:
                branch_units[(proj, b)] |= us
        if m["kind"] == "split":
            edge = split_edge(m)
            if edge:
                child = prefix + unit(edge[0], edge[2])
                split_branches[child] |= {(proj, b) for b in m["branches"]}
    for d in work:
        if safe_stage(d, peer.rs) == "build":
            proj, branch = d["project"].lower(), d["branch"]
            if not loop_links(d, proj, branch, repos.get(proj), peer)["has_untargeted_built"]:
                branch_units[(proj, branch)] |= {quote(proj, safe="._-") + ":" + u for u in targets(d, peer)}
    for k in roots:
        proj = unquote(k.partition(":")[0]).lower()
        for p in families_[k]["parts"]:
            for b in p["branches"]:
                branch_roots[(proj, b)].add(k)
    return branch_roots, branch_units, split_branches, split_sources


def resolve_landings(roots: set[str], families_: dict[str, Row], initial: dict[str, set[str]],
                     reached: dict[str, set[str]], repos: dict[str, Repo], work: list[Row],
                     finishes: list[Row], peer: Any, branch_roots: dict[tuple[str, str], set[str]],
                     branch_units: dict[tuple[str, str], set[str]], split_branches: dict[str, set[tuple[str, str]]],
                     split_sources: dict[str, set[str]]) -> None:
    """Resolve all attempts and parts for every assigned root before score() partitions once."""
    for k in sorted(roots):
        f = families_[k]
        if not any(d["arm"] is not None for d in f["decisions"]):
            continue
        proj = unquote(k.partition(":")[0]).lower()
        prefix, repo = quote(proj, safe="._-") + ":", repos.get(proj)
        merged_branches: set[tuple[str, str]] = set()
        landed_units: set[str] = set()
        for p in f["parts"]:
            found: dict[tuple[str, int], Row] = {}
            for b in p["branches"]:
                for pr in branch_landing(k, p["unit"], proj, b, repo, f, initial, reached, branch_roots, branch_units, work, finishes, peer):
                    found[(pr["repo"], pr["number"])] = pr
                    merged_branches.add((proj, b))
            p["prs"] = sorted(found.values(), key=lambda x: (x["merged_at"], x["number"]))
            p["landed"] = bool(p["prs"])
            if p["landed"]:
                landed_units.add(prefix + p["unit"])
        for p in f["parts"]:
            u_full = prefix + p["unit"]
            if "#" in p["unit"]:
                if p["status"] == "done" and not p["landed"]:
                    f["why"].add("a done member has no provable landing")
                if p["status"] is None and (any((proj, b) in merged_branches for b in p["branches"]) or
                                            bool(split_branches[u_full] & merged_branches) or
                                            bool(split_sources[u_full] & landed_units)):
                    f["why"].add("an expected step is missing on main after merge")
                p["pending"] = None if p["landed"] else "landing evidence" if p["status"] == "done" else "outstanding" if p["status"] else "not on main"
            else:
                p["pending"] = None if p["landed"] else "open"


def link_explicit_loops(loops: list[Row], families_: dict[str, Row], reached: dict[str, set[str]],
                        owners: dict[str, set[str]], res_root: dict[str, set[str]], repos: dict[str, Repo],
                        branch_roots: dict[tuple[str, str], set[str]], standalone: set[str], peer: Any
                        ) -> tuple[dict[int, Row], dict[int, str], set[int], dict[int, set[str]]]:
    """Pass 1: link loops by round/split/approach trailers, unique reservations and unambiguous loop targets."""
    infos: dict[int, Row] = {}
    assigned: dict[int, str] = {}
    other_step: set[int] = set()
    spoken_by_loop: dict[int, set[str]] = {}
    for d in loops:
        proj, branch = d["project"].lower(), d["branch"]
        info = loop_links(d, proj, branch, repos.get(proj), peer)
        infos[id(d)] = info
        trailer_sets = [mt for _, mt in info["linked"] if mt]
        dt = info["dt"]
        spoken_sets = list(trailer_sets) + ([dt] if dt and not info["has_untargeted_built"] else [])
        all_spoken = set().union(*spoken_sets) if spoken_sets else set()
        spoken_by_loop[id(d)] = all_spoken | dt
        cands: set[str] = set()
        for rsha in info["linked_res"]:
            cands |= res_root.get(rsha, set())
        for u in all_spoken:
            cands |= owners.get(u, set())
        if d["_malformed"] or d["_conflict"]:
            why = "a build loop record does not read" if d["_malformed"] else d["_conflict"]
            for k in cands or branch_roots.get((proj, branch), set()):
                families_[k]["why"].add(why)
            continue
        if info["ambiguous_res"]:
            for rsha in info["ambiguous_res"]:
                for k in res_root.get(rsha, set()):
                    families_[k]["why"].add("a loop matches multiple reservations")
        if info["bad_built"]:
            for k in cands or branch_roots.get((proj, branch), set()):
                families_[k]["why"].add("a round trailer's target does not read")
        if len(cands) > 1:
            for k in cands:
                families_[k]["why"].add("a build loop matches multiple roots")
        elif len(cands) == 1:
            k = next(iter(cands))
            t_union = set().union(*trailer_sets) if trailer_sets else set()
            disagree = (not (all_spoken | dt) <= reached[k]) or (bool(t_union) and bool(dt) and not info["has_untargeted_built"] and not (t_union & dt))
            if disagree:
                families_[k]["why"].add("a build loop's targets disagree")
            else:
                assigned[id(d)] = k
        elif all_spoken or (dt and branch_roots.get((proj, branch), set()) <= standalone):
            other_step.add(id(d))
    return infos, assigned, other_step, spoken_by_loop


def link_fix_loops(loops: list[Row], fix_links: list[Row], families_: dict[str, Row],
                   reached: dict[str, set[str]], spoken_by_loop: dict[int, set[str]],
                   assigned: dict[int, str], other_step: set[int],
                   branch_roots: dict[tuple[str, str], set[str]], rs: Any) -> None:
    """Pass 2: follow recorded fix-link rows by exact (fix_kind, fix_blob) from identified attempts and other steps."""
    valid_fl: list[Row] = []
    for fl in fix_links:
        proj = fl["project"].lower() if said(fl.get("project")) else ""
        branch = fl["branch"] if said(fl.get("branch")) else ""
        bad_fl = (not proj or not branch or not said(fl.get("session")) or fl.get("fix_kind") not in ("build", "landing") or
                  not isinstance(fl.get("fix_blob"), str) or not SHA_RE.fullmatch(fl["fix_blob"]) or
                  (fl.get("started") is not None and rs.number(fl["started"]) is None) or
                  (fl.get("original_id") is not None and not said(fl["original_id"])))
        if bad_fl:
            for k in branch_roots.get((proj, branch), set()):
                families_[k]["why"].add("a fix-link record does not read")
        else:
            valid_fl.append(fl)
    changed = True
    while changed:
        changed = False
        fix_owners: dict[tuple[str, str, str], set[Any]] = collections.defaultdict(set)
        fix_oids: dict[tuple[str, str, str], set[str]] = collections.defaultdict(set)
        for d in loops:
            if d["_malformed"] or d["_conflict"] or not said(d.get("session")):
                continue
            owner: Any = assigned.get(id(d)) or (_OTHER_STEP if id(d) in other_step else None)
            if owner is None:
                continue
            proj, branch, sess = d["project"].lower(), d["branch"], d["session"]
            d_start, d_oid = rs.number(d.get("started")), d.get("original_id")
            for fl in valid_fl:
                if fl["project"].lower() != proj or fl["branch"] != branch:
                    continue
                fl_start, fl_oid = rs.number(fl.get("started")), fl.get("original_id")
                same_sess = fl["session"] == sess and (fl_start is None or d_start is None or fl_start == d_start) and (
                    fl_oid is None or d_oid is None or fl_oid == d_oid)
                landing_oid = fl["fix_kind"] == "landing" and fl_oid is not None and d_oid == fl_oid
                if not (same_sess or landing_oid):
                    continue
                key = (proj, fl["fix_kind"], fl["fix_blob"])
                fix_owners[key].add(owner)
                if fl_oid is not None:
                    fix_oids[key].add(fl_oid)
        for key, ks in fix_owners.items():
            if len(ks) > 1:
                for k in ks:
                    if k is not _OTHER_STEP:
                        families_[k]["why"].add("a fix-link matches multiple roots")
        for d in loops:
            if d["_malformed"] or d["_conflict"] or not d.get("fix_kind"):
                continue
            key = (d["project"].lower(), d["fix_kind"], d["fix_blob"])
            ks = fix_owners.get(key, set())
            if len(ks) != 1:
                continue
            owner = next(iter(ks))
            oid_mismatch = d.get("original_id") is not None and bool(fix_oids[key]) and d["original_id"] not in fix_oids[key]
            if owner is _OTHER_STEP:
                if oid_mismatch:
                    continue
                prev = assigned.get(id(d))
                if prev:
                    families_[prev]["why"].add("a build loop matches multiple roots")
                elif id(d) not in other_step:
                    other_step.add(id(d))
                    changed = True
                continue
            k = owner
            if oid_mismatch:
                families_[k]["why"].add("a fix-link's work identity disagrees")
                continue
            prev = assigned.get(id(d))
            if prev and prev != k:
                families_[prev]["why"].add("a build loop matches multiple roots")
                families_[k]["why"].add("a build loop matches multiple roots")
            elif id(d) in other_step or not (spoken_by_loop.get(id(d), set()) <= reached[k]):
                families_[k]["why"].add("a build loop's targets disagree")
            elif not prev:
                assigned[id(d)] = k
                changed = True


def link_unnamed_loops(loops: list[Row], families_: dict[str, Row], reached: dict[str, set[str]],
                       owners: dict[str, set[str]], standalone: set[str], spoken_by_loop: dict[int, set[str]],
                       assigned: dict[int, str], other_step: set[int], branch_roots: dict[tuple[str, str], set[str]],
                       branch_units: dict[tuple[str, str], set[str]]) -> None:
    """Pass 3: apply the unnamed-loop owner rule for standalone and Course branches."""
    assigned_on: dict[tuple[str, str], set[str]] = collections.defaultdict(set)
    for d in loops:
        k = assigned.get(id(d))
        if k:
            assigned_on[(d["project"].lower(), d["branch"])].add(k)
    for d in loops:
        if d["_malformed"] or d["_conflict"] or id(d) in assigned or id(d) in other_step:
            continue
        proj, branch = d["project"].lower(), d["branch"]
        here = set(branch_roots.get((proj, branch), set())) | assigned_on.get((proj, branch), set())
        for u in branch_units.get((proj, branch), set()):
            here |= owners.get(u, set())
        if not here:
            continue
        if len(here) > 1:
            for k in here:
                families_[k]["why"].add("an unnamed build loop has no unique owner")
            continue
        k = next(iter(here))
        dt_loop = spoken_by_loop.get(id(d), set())
        if k in standalone and ("@" + branch) in {unquote(u.partition(":")[2]) for u in reached[k]}:
            if any("#" in u.partition(":")[2] for u in dt_loop):
                other_step.add(id(d))
            else:
                assigned[id(d)] = k
        elif branch_units[(proj, branch)] <= reached[k] and dt_loop <= reached[k]:
            assigned[id(d)] = k
        else:
            families_[k]["why"].add("an unnamed build loop has no unique owner")


def landing_cap(cap: Row, branch: str, marks: list[Row]) -> bool:
    """Whether CAP ends a vendor landing review: its trailer carries no `review=`, so its session's last round says."""
    before = [r for r in marks if r["kind"] == "round" and branch in r["branches"] and r["sha"] in cap["after"] and
              said(cap.get("session")) and r.get("session") == cap["session"]]
    return any(r.get("review") == "landing" and not any(r["sha"] in x["after"] for x in before) for r in before)


def by_divergence(rules: Any) -> bool:
    """Whether a divergence rule armed the round; `J` alone is the early judge's own split."""
    return (rules.split(",") if isinstance(rules, str) else rules) != ["J"]


def mark_troubles(repo: Repo, root_branches: set[str], clean_b: Any, owned_rounds: dict[str, set[str]],
                  other_rounds: dict[str, set[str]], all_round_aliases: set[str],
                  armed_by_b: dict[str, set[str]]) -> tuple[bool, bool, bool]:
    """Check root-owned `cap` and `continue` trailers on ROOT_BRANCHES (including hit-less Claude `answer_road`)."""
    extra_cap, extra_rule, extra_owner = False, False, False
    cap_by_b: dict[str, set[str]] = collections.defaultdict(set)
    for m in repo.marks:
        bs = m["branches"] & root_branches
        if not bs or m["kind"] != "cap" or m.get("source", "build") != "build":
            continue
        for b in bs:
            if landing_cap(m, b, repo.marks):
                continue
            if clean_b(b) or any(rsha in m["after"] and not any(
                    rsha in mid["after"] and mid["sha"] in m["after"] and
                    (mid["kind"] in ("clean", "land", "split") or mid["sha"] in other_rounds[b])
                    for mid in repo.marks if b in mid["branches"]) for rsha in owned_rounds[b]):
                extra_cap = True
                cap_by_b[b].add(m["sha"])
    for m in repo.marks:
        bs = m["branches"] & root_branches
        if not bs or m["kind"] != "continue":
            continue
        if said(m.get("hit")):
            if m["hit"] in all_round_aliases:
                extra_rule |= m.get("by") == "rule"
                extra_owner |= m.get("by") != "rule"
        elif m.get("by") != "rule":
            for b in bs:
                if any(hsha in m["after"] and not any(
                        hsha in mid["after"] and mid["sha"] in m["after"] and
                        (mid["kind"] in ("clean", "land", "split", "continue") or mid["sha"] in other_rounds[b])
                        for mid in repo.marks if b in mid["branches"]) for hsha in armed_by_b[b] | cap_by_b[b]):
                    extra_owner = True
    return extra_cap, extra_rule, extra_owner


def mark_build_state(k: str, f: Row, mine: list[Row], ended: list[Row], loops: list[Row], infos: dict[int, Row],
                     assigned: dict[int, str], other_step: set[int], reached: dict[str, set[str]], standalone: set[str],
                     repo: Repo | None, branch_roots: dict[tuple[str, str], set[str]],
                     branch_units: dict[tuple[str, str], set[str]], peer: Any, seen_pilots: set[str],
                     mine_aliases: set[str], armed_loop_refs: set[str]) -> tuple[bool, bool, bool, bool, bool, bool]:
    """Check round-ref trailers on root K's branches for unlogged build rounds, missing part loops and mark troubles."""
    proj = unquote(k.partition(":")[0]).lower()
    prefix = quote(proj, safe="._-") + ":"
    root_branches = {b for p in f["parts"] for b in p["branches"]} | {d["branch"] for d in mine}
    ended_branches = {d["branch"] for d in ended}
    missing_part_loop = any(p["landed"] and not any(pr["branch"] in ended_branches for pr in p["prs"]) for p in f["parts"])
    if not repo or not root_branches:
        return False, missing_part_loop, False, False, False, False
    own_standalone = {unquote(u.partition(":")[2])[1:] for u in reached[k] if unquote(u.partition(":")[2]).startswith("@")} if k in standalone else set()
    ended_trailers = {r["trailer"] for d in ended for r in d.get("rounds", []) if said(r.get("trailer"))}
    ended_aliases = set(ended_trailers)
    other_loops = [d for d in loops if not d["_malformed"] and not d["_conflict"] and
                   (id(d) in other_step or (id(d) in assigned and assigned[id(d)] != k)) and
                   d["project"].lower() == proj and d["branch"] in root_branches]
    other_trailers = {r["trailer"] for d in other_loops for r in d.get("rounds", []) if said(r.get("trailer"))}
    other_aliases = set(other_trailers)
    for m in repo.marks:
        if m["branches"] & root_branches:
            if ended_trailers & m["aliases"]:
                ended_aliases |= m["aliases"]
            if other_trailers & m["aliases"]:
                other_aliases |= m["aliases"]
    ended_keys = {(d["branch"], d["session"], h) for d in ended if said(d.get("session")) for h in infos[id(d)]["heads"]} | {
        (dec["branch"], dec["session"], dec["reviewed"]) for dec in f["decisions"]
        if dec.get("outcome") == "replaced" and dec.get("reviewed") in seen_pilots and said(dec.get("branch")) and said(dec.get("session"))}
    other_keys = {(d["branch"], d["session"], h) for d in other_loops if said(d.get("session")) for h in infos[id(d)]["heads"]}

    def clean_b(b: str) -> bool:
        return branch_roots.get((proj, b), set()) <= {k} and branch_units.get((proj, b), set()) <= reached[k]

    def sole_b(b: str) -> bool:
        return (k in standalone and b in own_standalone) or clean_b(b)

    unlogged_round, extra_div, all_round_aliases = False, False, set(mine_aliases)
    owned_rounds: dict[str, set[str]] = collections.defaultdict(set)
    other_rounds: dict[str, set[str]] = collections.defaultdict(set)
    armed_by_b: dict[str, set[str]] = collections.defaultdict(set)
    for m in repo.marks:
        bs = m["branches"] & root_branches
        if not bs:
            continue
        if armed_loop_refs & m["aliases"]:
            for b in bs:
                armed_by_b[b].add(m["sha"])
        if m["kind"] == "round" and m.get("source", "build") == "build" and m.get("review") != "landing":
            m_units = {prefix + u for u in targets(m, peer)}
            claimed_other = bool(m["aliases"] & other_aliases) or (
                said(m.get("session")) and said(m.get("reviewed")) and any((b, m["session"], m["reviewed"]) in other_keys for b in bs))
            owned = (bool(m["aliases"] & mine_aliases) or (bool(m_units) and m_units <= reached[k]) or
                     (not m_units and not claimed_other and any(sole_b(b) for b in bs)))
            if owned:
                all_round_aliases |= m["aliases"]
                for b in bs:
                    owned_rounds[b].add(m["sha"])
                matched = bool(m["aliases"] & ended_aliases) or (
                    said(m.get("session")) and said(m.get("reviewed")) and any((b, m["session"], m["reviewed"]) in ended_keys for b in bs))
                unlogged_round |= not matched
                if said(m.get("armed")) and m.get("road") != "continue":
                    extra_div |= by_divergence(m["armed"])
                    for b in bs:
                        armed_by_b[b].add(m["sha"])
            else:
                for b in bs:
                    other_rounds[b].add(m["sha"])
    extra_cap, extra_rule, extra_owner = mark_troubles(repo, root_branches, clean_b, owned_rounds, other_rounds, all_round_aliases, armed_by_b)
    return unlogged_round, missing_part_loop, extra_cap, extra_div, extra_rule, extra_owner


def third_only(r: Row, rs: Any) -> int:
    """How many of round R's findings the third reader alone raised; two raisers are still one catch, and no such one."""
    found = r.get("found") or 0
    if r.get("own") is not None:
        return found - r["own"]
    return min(found, sum(rs.confirmed(x) and bool(roles := [s.get("role") for s in rs.dicts(x.get("sources"))]) and
                          all(role == "third-reader" for role in roles) for x in rs.dicts(r.get("ledger"))))


def first_look(mine: list[Row], hidden: list[float], rs: Any) -> str:
    """Whether the third reader ran on the first whole build look of MINE, a root's loops: yes, no or unknown. HIDDEN holds
    the times of decisions whose replacement displaced a first round."""
    looks = []
    for d in mine:
        start = rs.number(d.get("started"))
        for r in d.get("rounds", []):
            at = rs.number(r.get("at"))
            if not r.get("narrow"):
                looks.append((start if at is None else at, r.get("round") if nonneg_int(r.get("round")) else math.inf, d, r))
    if not looks or len(looks) > 1 and any(at is None for at, *_ in looks):
        return "unknown"
    _, n, d, r = min(looks, key=lambda x: (x[0] or 0, x[1]))
    ended = rs.number(d.get("ended"))
    if n != 1 or any(ended is None or ended > at for at in hidden):
        return "unknown"
    third = r.get("third_reader")
    if third is None:
        return "no"
    ran = third.get("ran") if isinstance(third, dict) else None
    return "yes" if ran is True else "no" if ran is False else "unknown"


def tally_root_build(k: str, f: Row, mine: list[Row], loops: list[Row], infos: dict[int, Row],
                     assigned: dict[int, str], other_step: set[int], spoken_by_loop: dict[int, set[str]],
                     reached: dict[str, set[str]], standalone: set[str], repo: Repo | None,
                     branch_roots: dict[tuple[str, str], set[str]], branch_units: dict[tuple[str, str], set[str]],
                     peer: Any) -> Row:
    """Compute build rounds, verified findings, displaced pilot lower-bound and trouble flags for root K."""
    rs, proj = peer.rs, unquote(k.partition(":")[0]).lower()
    ended = [d for d in mine if rs.number(d.get("ended")) is not None]
    pending_l = [d for d in mine if rs.number(d.get("ended")) is None]
    rounds_ended = [r for d in ended for r in d.get("rounds", [])]
    rounds_any = [r for d in mine for r in d.get("rounds", [])]
    reviewed_heads = {r["reviewed"] for r in rounds_ended if said(r.get("reviewed"))}
    displaced, pilot_found, seen_pilots, hidden = 0, 0, set(), []
    if ended:
        for dec in f["decisions"]:
            rev = dec.get("reviewed")
            if dec.get("outcome") == "replaced" and said(rev) and rev not in reviewed_heads and rev not in seen_pilots:
                seen_pilots.add(rev)
                displaced += 1
                if dec["count_round"] in (None, 1):
                    hidden.append(order(dec)[0])
                if isinstance(dec.get("pilot"), dict) and nonneg_int(dec["pilot"].get("at_bar")):
                    pilot_found += dec["pilot"]["at_bar"]
    missing_res = sum(
        not any(d["branch"] == dec["branch"] and d.get("session") == dec["session"] and (
            dec["reviewed"] in infos[id(d)]["heads"] or
            (dec.get("outcome") == "replaced" and dec["reviewed"] not in reviewed_heads and bool(d.get("redesigns"))))
            for d in ended)
        for dec in f["decisions"] if dec["arm"] is not None)
    outcomes: set[str] = set()
    conts: list[tuple[str, tuple[Any, Any, Any]]] = []
    loop_branches = {d["branch"] for d in mine}
    round_trailers = {r["trailer"] for r in rounds_any if said(r.get("trailer"))}
    armed_loop_refs: set[str] = set()
    round_aliases = set(round_trailers)
    if repo:
        for m in repo.marks:
            if m["branches"] & loop_branches and round_trailers & m["aliases"]:
                round_aliases |= m["aliases"]
    for d in mine:
        d_outs = ({d["outcome"]} if said(d.get("outcome")) else set()) | d["_prior_outcomes"]
        outcomes |= d_outs
        ct = continue_tuple(d)
        if ct:
            conts.append((d["branch"], ct))
        conts.extend((d["branch"], pct) for pct in d["_prior_continues"])
        for r in d.get("rounds", []):
            is_arm = isinstance(r.get("diverge"), dict) and r["diverge"].get("mode") == "arm" and r["diverge"].get("road") != "continue"
            if said(r.get("trailer")) and (is_arm or "diverging" in d_outs):
                armed_loop_refs.add(r["trailer"])
    unlogged_round, missing_part_loop, extra_cap, extra_div, extra_rule, extra_owner = mark_build_state(
        k, f, mine, ended, loops, infos, assigned, other_step, reached, standalone, repo,
        branch_roots, branch_units, peer, seen_pilots, round_aliases, armed_loop_refs)
    # a reservation with no decision row is an attempt that was lost or is still at work: its rounds are not all here
    build_complete = (bool(ended) and not pending_l and missing_res == 0 and not f.get("pending") and
                      not unlogged_round and not missing_part_loop)
    cap = "cap" in outcomes or extra_cap
    divergence = "diverging" in outcomes or extra_div or any(
        isinstance(r.get("diverge"), dict) and r["diverge"].get("mode") == "arm" and r["diverge"].get("road") != "continue" and
        by_divergence(r["diverge"].get("rules")) for r in rounds_any)
    split_flag = f["splits"] > 0 or "land-split" in outcomes
    rule_cont, owner_cont = extra_rule, extra_owner
    for b, (cval, by_val, csha) in conts:
        cmark = next((m for m in (repo.marks if repo else []) if b in m["branches"] and
                      original_kind(m["kind"]) == "continue" and said(csha) and csha in m["aliases"]), None)
        if by_val == "rule" or (cmark is not None and cmark.get("by") == "rule"):
            rule_cont = True
        elif cval is not None or said(by_val) or said(csha):
            owner_cont = True
    troubles = [name for name, on in (("cap", cap), ("divergence", divergence), ("split", split_flag),
                                      ("rule_continue", rule_cont), ("owner_continue", owner_cont)) if on]
    other_course = 0
    if k in standalone:
        own_branches = {unquote(u.partition(":")[2])[1:] for u in reached[k] if unquote(u.partition(":")[2]).startswith("@")}
        other_course = sum(
            d["project"].lower() == proj and d["branch"] in own_branches and assigned.get(id(d)) != k and
            (id(d) in other_step or any("#" in u.partition(":")[2] for u in spoken_by_loop.get(id(d), set())))
            for d in loops if not d["_malformed"] and not d["_conflict"])
    else:   # on a Course root's branches another step's loop is not its own, and is never dropped unsaid
        own_branches = {b for p in f["parts"] for b in p["branches"]}
        other_course = sum(id(d) in other_step and d["project"].lower() == proj and d["branch"] in own_branches for d in loops)
    return {
        "build_loops": len(ended), "pending_loops": len(pending_l), "build_complete": build_complete,
        "rounds": (len(rounds_ended) + displaced) if build_complete else None,
        "found": (sum(r.get("found") or 0 for r in rounds_ended) + pilot_found) if build_complete else None,
        "found_lower_bound": bool(displaced) if build_complete else False,
        "third_only": sum(third_only(r, rs) for r in rounds_ended) if build_complete else None,
        "third": "unknown" if unlogged_round or missing_res else first_look(mine, hidden, rs),
        "troubles": troubles, "stuck": bool(troubles), "other_step_loops": other_course,
    }


def resolve_loops(roots: set[str], families_: dict[str, Row], reached: dict[str, set[str]],
                  owners: dict[str, set[str]], repos: dict[str, Repo], work: list[Row],
                  fix_links: list[Row], peer: Any, branch_roots: dict[tuple[str, str], set[str]],
                  branch_units: dict[tuple[str, str], set[str]]) -> dict[tuple[str, str], set[Any]]:
    """Exact-link build loops, follow fix-link, check split_ref, apply unnamed-loop rules and tally rounds/troubles. Returns
    whose each (project, work id) of a linked loop is: a root, or _OTHER_STEP. A fix round's loop speaks for the work its
    `fix-link` names too: a landing that capped is logged under the id of the build before the fix."""
    res_root: dict[str, set[str]] = collections.defaultdict(set)
    for k in roots:
        for d in [*families_[k]["decisions"], *families_[k].get("pending", [])]:
            if said(d.get("reservation")):
                res_root[d["reservation"]].add(k)
    standalone = {k for k in roots if all("#" not in u.partition(":")[2] for u in reached[k])}
    loops = dedup_loops(work, repos, peer)
    infos, assigned, other_step, spoken_by_loop = link_explicit_loops(loops, families_, reached, owners, res_root, repos, branch_roots, standalone, peer)
    link_fix_loops(loops, fix_links, families_, reached, spoken_by_loop, assigned, other_step, branch_roots, peer.rs)
    link_unnamed_loops(loops, families_, reached, owners, standalone, spoken_by_loop, assigned, other_step, branch_roots, branch_units)
    root_loops: dict[str, list[Row]] = collections.defaultdict(list)
    for d in loops:
        k = assigned.get(id(d))
        if not k:
            continue
        root_loops[k].append(d)
        split_refs = ([d["split_ref"]] if d.get("split_ref") is not None else []) + d["_prior_split_refs"]
        for sref in split_refs:
            if not said(sref):
                families_[k]["why"].add("a reported split's split_ref does not read")
            else:
                linked_splits = [m for m, _ in infos[id(d)]["linked"] if m["kind"] == "split"]
                if not any((edge := split_edge(m)) is not None and expected_split_ref(edge[0], edge[2]) == sref for m in linked_splits):
                    families_[k]["why"].add("a reported split's split_ref disagrees with its trailer")
    for k in sorted(roots):
        proj = unquote(k.partition(":")[0]).lower()
        families_[k]["build"] = tally_root_build(k, families_[k], root_loops.get(k, []), loops, infos, assigned,
                                                 other_step, spoken_by_loop, reached, standalone, repos.get(proj),
                                                 branch_roots, branch_units, peer)
    works: dict[tuple[str, str], set[Any]] = collections.defaultdict(set)
    for d in loops:
        owner: Any = assigned.get(id(d)) or (_OTHER_STEP if id(d) in other_step else None)
        proj = d["project"].lower()
        linked = [fl.get("original_id") for fl in fix_links if said(fl.get("project")) and fl["project"].lower() == proj and
                  (fl.get("fix_kind"), fl.get("fix_blob")) == (d["fix_kind"], d["fix_blob"])] if owner and d.get("fix_kind") else []
        for oid in [d.get("original_id"), *linked] if owner else []:
            if said(oid):
                works[(proj, oid)].add(owner)
    return works


# ---------- landing reviews and audits ----------

def gate_look(d: Row, peer: Any) -> Row:
    """What a landing's review-gate line D says of its review. `bad`: a field does not read; `sent` is None where the line
    keeps no items. Exported copies drop the items' claims, so two copies are compared by this alone."""
    phase, items = d.get("phase"), d.get("items")
    good = {"phase": phase is None or said(phase), "time": parse_iso(d.get("ts")) is not None, "audit": d.get("audit") is None or isinstance(d["audit"], bool),
            "items": items is None or isinstance(items, list) and all(isinstance(x, dict) and isinstance(x.get("sent"), (bool, type(None))) for x in items),
            **{k: d.get(k) is None or said(d[k]) for k in ("head", "merge_id", "skipped")}}
    bad = [k for k, fine in good.items() if not fine]
    look = {"bad": bool(bad), "at": parse_iso(d.get("ts")), "audit": d.get("audit") is True, "skipped": bool(d.get("skipped")),
            **{k: d[k] if said(d.get(k)) else None for k in ("head", "merge_id")}}
    return {**look, "sent": None if items is None or bad else any(peer.sent(x) for x in items)}


def gate_places(gates: list[Row], peer: Any) -> dict[tuple[str, str], list[Row]]:
    """{(project, branch): its landing gates}, each once whatever its copies; copies of one merge that disagree are bad."""
    out: dict[tuple[str, str], dict[Any, Row]] = collections.defaultdict(dict)
    runs: dict[Any, set[str]] = collections.defaultdict(set)   # the session each names, which no copy is compared by
    for d in gates:
        place = (d["project"].lower(), d["branch"])
        look, held = gate_look(d, peer), out[place]
        key = look["merge_id"] or tuple(look.values())
        held[key] = look if held.get(key, look) == look else {**look, "bad": True}
        runs[(place, key)] |= {d["run"]} if said(d.get("run")) else set()
    return {place: [{**look, "runs": runs[(place, key)]} for key, look in held.items()] for place, held in out.items()}


def bad_review(d: Row) -> bool:
    """Whether a landing loop that reads as a loop has a round whose verdicts, their count, or what it is joined by, do not
    read. An odd verdict word is no fault of a build's round, where it is a finding not confirmed, as its count has it."""
    return any(not nonneg_int(r.get("found")) or r.get("raised") is not None and not nonneg_int(r["raised"]) or
               r.get("audit") is not None and not isinstance(r["audit"], bool) or r.get("merge_id") is not None and not said(r["merge_id"]) or
               any(x.get("verdict") not in (None, *LEDGER_VERDICTS) for x in r.get("ledger") or [])
               for r in d.get("rounds", []))


def same_head(short: Any, head: Any) -> bool:
    """Whether SHORT names the commit HEAD: a round trailer keeps 12 characters of it, a log the whole."""
    return said(short) and said(head) and len(short) >= 12 and head.startswith(short)


def request(pr: Row) -> Request:
    """A pull request's key, as parse_pr_ref spells it."""
    return pr["repo"], pr["number"]


class Reviews:
    """Whose each landing look is, and what the looks of each root found. Every doubt goes to the families' `why`."""

    def __init__(self, roots: set[str], families_: dict[str, Row], reached: dict[str, set[str]], owners: dict[str, set[str]],
                 repos: dict[str, Repo], finishes: list[Row], works: dict[tuple[str, str], set[Any]], peer: Any,
                 branch_roots: dict[tuple[str, str], set[str]], branch_units: dict[tuple[str, str], set[str]]) -> None:
        self.families, self.reached, self.owners, self.repos, self.finishes, self.works = families_, reached, owners, repos, finishes, works
        self.peer, self.branch_roots, self.branch_units = peer, branch_roots, branch_units
        self.loose = {"skips": 0, "holds": 0}   # what is no look and nothing places
        # a root no draw decided has no landing proved either, and no figure a look could enter: it is other work here
        self.drawn = {k for k in roots if any(d["arm"] is not None for d in families_[k]["decisions"])}
        self.tally = {k: {"looks": 0, "found": 0, "audited": 0, "skipped": 0, "held": 0, "unscored": 0, "unplaced": 0} for k in roots}
        self.seen: dict[str, set[Request]] = collections.defaultdict(set)   # a root's pull requests with any word of a review
        self.pr_root: dict[Request, set[str]] = collections.defaultdict(set)
        self.linked: dict[str, list[tuple[Request, Row]]] = {}
        for k in roots:
            for p in families_[k]["parts"]:
                for pr in p["prs"]:
                    self.pr_root[request(pr)].add(k)

    def leave_out(self, ks: set[Any], why: str) -> None:
        for k in ks & self.drawn:
            self.families[k]["why"].add(why)

    def merged(self, place: tuple[str, str]) -> list[Row]:
        repo = self.repos.get(place[0])
        return repo.inspect_branch(place[1])["merged"] if repo and not repo.why else []

    def unmerged(self, place: tuple[str, str]) -> list[Row]:
        """The branch's open requests and those closed with no merge, in the shape `request` reads."""
        repo = self.repos.get(place[0])
        return [{"repo": ("%s/%s" % repo.slug).lower(), "number": p["number"], "head": p["head"].get("sha")}
                for p in repo.inspect_branch(place[1])["matching"] if p.get("merged_at") is None] if repo and repo.slug and not repo.why else []

    def early(self, place: tuple[str, str]) -> set[Request]:
        """The branch's requests that merged before any of its roots began: other work's, where nothing names them."""
        return {request(pr) for pr in self.merged(place) if pr["merged_at"] < self.began(place)}

    def links(self, project: str) -> list[tuple[Request, Row]]:
        """The finisher rows of one project that name a pull request, each with the request."""
        repo = self.repos.get(project)
        if project not in self.linked:
            self.linked[project] = [(ref, r) for r in self.finishes if repo and finisher_matches_repo(r, repo, project) for ref in [parse_pr_ref(r.get("pr_ref"))] if ref]
        return self.linked[project]

    def whose(self, project: str, ref: Request) -> set[Any]:
        """Who landed request REF: the root it is proved for, else the work its finisher rows name; empty where nothing says."""
        return self.pr_root.get(ref) or set().union(*(self.works.get((project, r["original_id"]), set()) for x, r in self.links(project)
                                                      if x == ref and said(r.get("original_id"))))

    def began(self, place: tuple[str, str]) -> float:
        """When the first assignment of any root of the branch was reserved, a lost one too."""
        ats = [x for k in self.branch_roots[place] & self.drawn for f in [self.families[k]]
               for x in ((f["first"] or {}).get("reserved"), *(p["at"] for p in f["original_pending"])) if x is not None]
        return min(ats, default=-math.inf)

    def told(self, place: tuple[str, str], heads: set[str], d: Row) -> tuple[set[Any], set[Request]]:
        """Who the evidence of one look says it is of, roots or _OTHER_STEP, and the pull requests it names. HEADS are the
        commits it read; D, its loop where there is one, adds the work id of the build and its own targets. Never by time: a
        reused branch's clean review is not lent to the landing beside it."""
        oid, merged = d.get("original_id"), self.merged(place)
        here = {request(pr) for pr in merged}
        links = [(ref, r) for ref, r in self.links(place[0]) if ref in here]   # an id may have landed from another branch too

        def read(commit: Any) -> bool:
            return any(same_head(h, commit) for h in heads)

        named = {request(pr) for pr in merged if read(pr["head"])}
        # the head of a request that never merged, where it read nothing of one that did: that request's look, and no other's
        unmerged = set() if named or any(read(r.get(x)) for _, r in links for x in ("build_tip", "landed_head")) else {
            request(pr) for pr in self.unmerged(place) if read(pr["head"])}
        named |= unmerged
        wide: set[Request] = set()
        if said(oid) and not unmerged:   # a vendor's landing loop keeps the commit its own run ended on as `build_tip`, never the build's
            tip = None if d.get("review") == "landing" else d.get("build_tip")
            mine = [(ref, r) for ref, r in links if r.get("original_id") == oid and (not said(tip) or r.get("build_tip") == tip)]
            wide = {ref for ref, _ in mine}
            named |= wide if len(wide) == 1 else {ref for ref, r in mine if read(r.get("build_tip")) or read(r.get("landed_head"))}
        if not named:
            named = {ref for ref, r in links if read(r.get("build_tip"))}
        by_work = self.works.get((place[0], oid), set()) if said(oid) else set()
        out: set[Any] = set(by_work)
        # other work's by a row that names its id, whatever the loop's own id says; or, where that says nothing, as it merged
        # before any of the branch's roots began
        other = {ref for ref, r in self.links(place[0]) if said(r.get("original_id"))} | (set() if by_work else self.early(place))
        owned = {ref: self.whose(place[0], ref) or ({_OTHER_STEP} if ref in other else set()) for ref in named or wide}
        out = out.union(*owned.values())
        if out and not by_work and not all(owned.values()):
            out.add(_OTHER_STEP)   # it read a request nothing speaks of beside an owned one: no one owner
        for u in targets(d, self.peer):
            out |= self.owners.get(quote(place[0], safe="._-") + ":" + u) or {_OTHER_STEP}
        out = {k if k in self.drawn else _OTHER_STEP for k in out}
        roots = self.branch_roots[place]
        if not out and len(roots) == 1:   # the branch tells, where it is one root's alone and the id is not of other work
            k = next(iter(roots))
            known = {x for (p, x), ks in self.works.items() if p == place[0] and k in ks}
            if (not (said(oid) and known) and all(self.whose(place[0], ref) == roots for ref in here) and
                    self.branch_units.get(place, set()) <= self.reached[k]):
                out = {k}
        return out, named

    def owner(self, place: tuple[str, str], heads: set[str], d: Row, loose: str = "", vouch: bool = True) -> str | None:
        """The root whose landing was looked at; None for other work's, or where nothing tells, which leaves the branch's
        roots out, bar what is no look: that is counted under its name, LOOSE. Where it may VOUCH, notes the one pull request it is a word of: the one it
        names, or, naming none, the only one on the branch that could be the root's. One look never speaks for two."""
        out, named = self.told(place, heads, d)
        if len(out) != 1:
            if loose:
                self.loose[loose] += 1
            else:
                self.leave_out(self.branch_roots[place] | out, "a landing review has no unique owner")
            return None
        k = next(iter(out))
        if k is _OTHER_STEP:
            return None
        fits = named or {ref for ref in map(request, self.merged(place)) for ks in [self.whose(place[0], ref)] if k in ks or not ks and ref not in self.early(place)}
        if vouch and len(fits) == 1:
            self.seen[k] |= {ref for ref in fits if k in self.pr_root.get(ref, ())}
        elif vouch and fits:
            self.count(k, unplaced=1)
        return k

    def count(self, k: str | None, **more: int) -> None:
        for name, n in more.items() if k else ():
            self.tally[k][name] += n

    def loop(self, d: Row, k: str | None, joined: dict[int, list[Row]], rs: Any) -> None:
        """Count one landing loop of root K. A round that confirmed nothing is clean only where nothing was sent on, or a
        verifier's report was read (`raised`)."""
        if not d.get("rounds"):
            self.count(k, held=int(d.get("outcome") != "clean"))
            return
        if rs.number(d.get("ended")) is None:
            self.count(k, unscored=1)
            return
        for r in d["rounds"]:
            sent = any(g["sent"] for g in joined[id(r)]) or any(x.get("sent") for x in rs.dicts(r.get("ledger")))
            if sent and not r["found"] and not r.get("raised"):
                self.count(k, unscored=1)
            else:
                self.count(k, looks=1, found=r["found"], audited=int(r.get("audit") is True or any(g["audit"] for g in joined[id(r)])))

    def answered(self, g: Row, rounds: list[Row]) -> list[Row]:
        """The rounds that answer gate G: by merge id, else those that read its head, bar one whose own merge came before it."""
        same = [r for r in rounds if g["merge_id"] and r.get("merge_id") == g["merge_id"]]
        return same or [r for r in rounds if g["head"] and r.get("reviewed") == g["head"] and (
            not g["merge_id"] or not r.get("merge_id") or g["at"] <= (self.peer.rs.number(r.get("at")) or 0))]

    def place(self, place: tuple[str, str], loops: list[Row], gates: list[Row]) -> None:
        """Count every look on one branch: its loops with the gates joined to them, then what no round answers."""
        rs, fine, joined, gaps = self.peer.rs, [], collections.defaultdict(list), collections.defaultdict(list)
        for d in loops:
            if d["_malformed"] or d["_conflict"] or bad_review(d):
                self.leave_out(self.branch_roots[place], d["_conflict"] or "a landing review does not read")
            else:
                heads = {h for h in (d.get("tip"), *(r.get(x) for r in d.get("rounds", []) for x in ("reviewed", "tip"))) if said(h)}
                # a loop that ended before any round is no word of a review, unless it ended clean: nothing was held
                fine.append((d, self.owner(place, heads, d, "" if d.get("rounds") else "holds", vouch=bool(d.get("rounds")) or d.get("outcome") == "clean")))
        rounds = [r for d, _ in fine for r in d.get("rounds", [])]
        for g in gates:
            if g["bad"]:   # first: its time may be what does not read
                self.leave_out(self.branch_roots[place], "a landing gate does not read")
            elif g["skipped"]:   # its writer keeps no head, and it is no look: one that nothing places leaves no root out
                self.count(self.owner(place, {g["head"]} - {None}, {}, "skips"), skipped=1)
            elif len(hits := self.answered(g, rounds)) > 1:
                self.leave_out(self.branch_roots[place], "a landing gate matches several rounds")
            elif hits:
                joined[id(hits[0])].append(g)
            else:
                gaps[g["head"] or g["merge_id"] or g["at"]].append(g)
        lost: dict[Any, list[Row]] = collections.defaultdict(list)
        for m in sorted(self.unlogged(place, [d for d, _ in fine]), key=lambda x: (x["at"], x["sha"])):
            lost[self.gate_of(m, {key: some for key, some in gaps.items() if key not in lost}) or next(
                (h for h in gaps if same_head(m.get("reviewed") or m.get("tip"), h)), m["sha"])].append(m)
        for d, k in fine:
            self.loop(d, k, joined, rs)
        for key in [*gaps, *(x for x in lost if x not in gaps)]:   # two merges of one head are one look, and so are a gate and its round's trailer
            some, trailers = gaps.get(key, []), lost.get(key, [])
            heads = {h for h in (*(g["head"] for g in some), *(m.get("reviewed") or m.get("tip") for m in trailers)) if said(h)}
            k = self.owner(place, heads, {})
            # the gate says what was sent on; a trailer alone does not, and one that counts a finding, or no number, belies it
            if not some or any(g["sent"] is not False for g in some) or any(m.get("found") != "0" for m in trailers):
                self.count(k, unscored=1)
            else:
                self.count(k, looks=1, audited=int(any(g["audit"] for g in some)))

    def gate_of(self, m: Row, gaps: dict[Any, list[Row]]) -> Any:
        """The key in GAPS of the gate trailer M's own session ran last before it: a fix commit moves the tip a finish names."""
        mark = self.peer.mark(m["session"]) if said(m.get("session")) else None
        return max(((g["at"], str(key), key) for key, some in gaps.items() for g in some if mark in g["runs"] and g["at"] <= m["at"]), default=(0, "", None))[2]

    def yard(self, place: tuple[str, str]) -> None:
        """A landing the yard made with no session: it takes a build's clean review alone, so it is a skip, told by its
        finisher row, as no gate line says it. Copies, and two rows of one request, are one."""
        repo, skips = self.repos.get(place[0]), {}
        for r in self.finishes if repo else ():
            if (r.get("by"), r.get("outcome"), r.get("branch")) != ("yard", "launched", place[1]) or not finisher_matches_repo(r, repo, place[0]):
                continue
            ref = parse_pr_ref(r.get("pr_ref"))
            if not ref and repo.slug and nonneg_int(r.get("pr")):   # an older row names it by its number alone
                ref = (("%s/%s" % repo.slug).lower(), r["pr"])
            skips[ref or json.dumps(r, sort_keys=True)] = (ref, r)
        for ref, r in skips.values():
            if not ref:
                self.count(self.owner(place, set(), r, "skips"), skipped=1)
                continue
            ks = self.whose(place[0], ref)   # the request it names and no other, which may be open still
            if len(ks) != 1:
                self.loose["skips"] += 1
                continue
            k = next(iter(ks))
            if k in self.drawn:
                self.seen[k] |= {ref} if k in self.pr_root.get(ref, ()) else set()
                self.count(k, skipped=1)

    def unlogged(self, place: tuple[str, str], loops: list[Row]) -> list[Row]:
        """The landing round trailers on a branch that no logged round answers, replayed ones too: a look was taken, and what
        it was sent is not here. A finish's trailer names its `tip` alone, a vendor's review the commit it read. A logged round
        names its own trailer; one that names none is told by its session, its number and the same commit of the two."""
        repo = self.repos.get(place[0])
        trailers = {r["trailer"] for d in loops for r in d.get("rounds", []) if said(r.get("trailer"))}

        def logged(m: Row) -> bool:
            x = "reviewed" if m.get("reviewed") else "tip"
            return bool(trailers & m["aliases"]) or any(
                not said(r.get("trailer")) and d.get("session") == m.get("session") and str(r.get("round")) == m["number"] and same_head(m.get(x), r.get(x))
                for d in loops for r in d.get("rounds", []))

        return [m for m in (repo.marks if repo else []) if place[1] in m["branches"] and original_kind(m["kind"]) == "round" and
                (m.get("source") == "finish" or m.get("review") == "landing") and not logged(m)]


def resolve_reviews(got: Reviews, work: list[Row], gates: list[Row]) -> None:
    """Give every landing look on the roots' branches its owner, before score() partitions once."""
    loops: dict[tuple[str, str], list[Row]] = collections.defaultdict(list)
    for d in dedup_loops(work, got.repos, got.peer, "landing"):
        if safe_stage(d, got.peer.rs) is not None:   # a phase that does not read is already the build loops' fault
            loops[(d["project"].lower(), d["branch"])].append(d)
    places = gate_places(gates, got.peer)
    for place in sorted(p for p, ks in got.branch_roots.items() if ks & got.drawn):
        got.place(place, loops.get(place, []), places.get(place, []))
        got.yard(place)
    for k, t in got.tally.items():
        f = got.families[k]
        # each landed pull request needs a word of its own review: another's look says nothing of it, and it is no zero
        unseen = any(request(pr) not in got.seen[k] for p in f["parts"] for pr in p["prs"])
        scored = t["looks"] > 0 and not t["unscored"] and not unseen
        f["review"] = {"landing_scored": scored, **{"landing_" + x: n for x, n in t.items()}, "landing_found": t["found"] if scored else None, "landing_unseen": unseen}


def walk(units: set[str], edges: dict[str, set[str]]) -> tuple[set[str], bool]:
    """All descendants and whether any path cycles, without a recursion limit."""
    seen, active, stack, cycle = set(), set(), [(u, False) for u in sorted(units)], False
    while stack:
        u, end = stack.pop()
        if end:
            active.discard(u)
        elif u in active:
            cycle = True
        elif u not in seen:
            seen.add(u)
            active.add(u)
            stack += [(u, True), *((c, False) for c in sorted(edges.get(u, set())))]
    return seen, cycle


def first_of_lost(lost: list[Row]) -> tuple[Row | None, bool]:
    """The first of a root's LOST reservations, by ancestry and then time, and whether those no order parts from it agree."""
    ids: set[str] = set().union(*(m["aliases"] for m in lost))
    heads = [m for m in lost if not m["after"] & (ids - m["aliases"])]
    first = min(heads, key=lambda m: m["at"], default=None)
    words = {(m.get("arm"), m.get("signal"), m.get("gated"), m.get("after_cap") == "yes") for m in heads if first and m["at"] == first["at"]}
    return first, len(words) < 2


def evidence(k: str, f: Row, own: list[Row], units: set[str], peer: Any, repos: dict[str, Repo],
             marks: list[tuple[str, Row]], reservations: dict[str, tuple[str, Row]], work: list[Row]) -> None:
    """Extend one whole root with all local reads. Its own assignments, never a child's, place the cohort."""
    for _, m in marks:
        if units & m["conflict_units"] or any(d["reservation"] in m["aliases"] for d in f["decisions"]):
            f["why"] |= m["why"]
    for u in sorted(units):
        p, _, part = u.partition(":")
        repo = repos.get(unquote(p).lower())
        branches = {d["branch"] for d in f["decisions"] if part in peer.units(d["step"]) and said(d["branch"])}
        for project, m in marks:
            if project == unquote(p).lower() and m["kind"] in ("round", "split", "approach") and part in targets(m, peer):
                branches |= m["branches"]
        status = repo.status(part) if repo else None
        f["parts"].append({"unit": part, "branches": sorted(branches), "status": status, "landed": False, "prs": [],
                           "pending": "landing evidence" if status == "done" else "outstanding" if status else "not on main" if "#" in part else "open"})
        if status == "superseded":
            f["why"].add("a required member is superseded")
        if status == "unread":
            f["why"].add("a Course document does not read")
        if repo:
            f["why"] |= repo.why
    for d in f["decisions"]:
        found = reservations.get(d["reservation"])
        if not found:
            f["why"].add("a reservation is on no round ref")
            continue
        p, m = found
        d["reserved"] = m["at"]
        if p != unquote(d["step"].partition(":")[0]).lower() or any(d[x] != m.get(x) for x in ("step", "session", "reviewed")) or m["branches"] != {d["branch"]} or d["arm"] is not None and d["arm"] != m.get("arm") or d["signal"] != ("" if m.get("signal") == "-" else m.get("signal")) or d["gated"] != (m.get("gated") == "yes") or d["after_cap"] != (m.get("after_cap") == "yes"):
            f["why"].add("a decision disagrees with its reservation")
    for d in work:
        sp = d.get("split")
        if d["project"].lower() == unquote(k.partition(":")[0]).lower() and d.get("outcome") == "land-split":
            ref = sp.get("trailer") if isinstance(sp, dict) else None
            linked = [m for project, m in marks if m["kind"] == "split" and project == d["project"].lower() and
                      d["branch"] in m["branches"] and said(ref) and ref in m["aliases"]]
            named = targets({**sp, "kind": "split"}, peer) if isinstance(sp, dict) else set()
            named |= set().union(*(targets(m, peer) for m in linked)) | targets(d, peer)
            if named and not any(k.partition(":")[0] + ":" + u in units for u in named):
                continue
            if not named and d["branch"] not in {b for p in f["parts"] for b in p["branches"]}:
                continue
            if not said(ref):
                f["why"].add("a reported split's reference does not read")
            elif linked and isinstance(sp, dict) and any(field in sp for field in ("doc", "from", "step")) and (
                    split_edge(sp) is None or not any(split_edge(sp) == split_edge(m) for m in linked)):
                f["why"].add("a reported split disagrees with its trailer")
            elif not {k.partition(":")[0] + ":" + u for u in named} <= units or not any(
                    {k.partition(":")[0] + ":" + u for u in targets(m, peer)} <= units for m in linked):
                f["why"].add("a reported split has no trailer")
    firsts = [d for d in own if d["arm"] is not None]
    priors = {d["reservation"]: reservations.get(d["reservation"], ("", {"after": set()}))[1]["after"]
              for d in f["decisions"] if said(d["reservation"])}
    ancestry = {rid: before & priors.keys() for rid, before in priors.items()}
    f["order_conflict"] = walk(set(ancestry), ancestry)[1] or any(
        reservations[d["reservation"]][1]["order_unread"] for d in f["decisions"] if d["reservation"] in reservations)
    ids = {d["reservation"] for d in firsts}
    heads = [d for d in firsts if not ancestry.get(d["reservation"], set()) & ids]
    at = min((order(d)[0] for d in heads), default=math.inf)
    tied = [d for d in heads if order(d)[0] == at]
    f["first"] = None if f["order_conflict"] else min(tied, key=order, default=None)
    if f["order_conflict"]:
        f["why"].add("conflicting reservation ancestry")
    if len({(d["arm"], d["signal"], d["gated"], ruling_bin(d) if d["arm"] == "control" else None, *strata_of(d).values()) for d in tied}) > 1:
        f["why"].add("conflicting first assignments without an order")
    if set(ARMS) <= {d["arm"] for d in f["decisions"]}:
        f["why"].add("its decisions drew both arms")
    f["first_lost"], lost = False, []
    if f["first"] is not None:
        fm = reservations.get(f["first"]["reservation"])
        f_at = order(f["first"])[0]
        for p in f["original_pending"]:
            pm = reservations.get(p["reservation"])
            if pm and fm and p["reservation"] in fm[1]["after"]:
                f["first_lost"] = True
                lost.append(pm[1])
            elif not (pm and fm and f["first"]["reservation"] in pm[1]["after"]):
                if p["at"] < f_at:
                    f["first_lost"] = True
                    lost += [pm[1]] if pm else []
                elif p["at"] == f_at and pm:
                    m, d = pm[1], f["first"]
                    same = (m.get("arm"), m.get("signal"), m.get("gated"), m.get("after_cap") == "yes") == (
                        d["arm"], d["signal"] or "-", "yes" if d["gated"] else "no", d["after_cap"])
                    if not same or d["arm"] == "control" and ruling_bin(d) != "lost":
                        f["why"].add("conflicting first assignments without an order")
                    lost.append(m)
        f["strata"] = strata_of(f["first"])
        f["strata"]["third"] = "unknown"   # the first build look's, which score() takes from the loops
        if f["first_lost"] or lost:   # the lost first assignment has its trailer alone: what only its row would say is unknown
            m, agreed = first_of_lost(lost)
            if not agreed:
                f["why"].add("conflicting first assignments without an order")
            f["strata"].update({k: "unknown" for k in STRATA})
            if m:
                f["strata"].update(gated=m["gated"] if m.get("gated") in ("yes", "no") else "unknown", after_cap="after cap" if m.get("after_cap") == "yes" else "ordinary")
        f["lost_look"] = bool(f["first_lost"] or lost)
    f["decisions"].sort(key=order)


def selected_repos(rows: list[Row], peer: Any, fence: Any) -> dict[str, Repo]:
    """Resolve selected logical labels to unique physical names, without opening a row's checkout path. A registered
    checkout may lie deeper than the projects folder; a namesake beside it that is no checkout does not hide it."""
    top = peer.repo
    selected = git(top, "rev-parse", "--path-format=absolute", "--git-common-dir") if top and fence.names_open((top, None, None)) else None
    named = os.path.basename(peer.checkout(selected.rstrip("\n"))).lower() if selected else ""
    projects = {unquote(r["step"].partition(":")[0]).lower() for r in rows if whole_step(r)} | ({named} if named else set())
    home = getattr(peer.core(), "PROJECTS", None)
    projects = {p for p in projects if fence.names_open((p, top if p == named else
                str(home / p) if home and p not in (".", "..") and Path(p).name == p else None, None))}
    paths: dict[str, list[str]] = {p: [top] if p == named else [] for p in projects}
    if home and projects - {named}:
        try:
            with os.scandir(home) as entries:
                for entry in entries:
                    label = entry.name.lower()
                    if label in projects - {named} and fence.names_open((label, entry.path, None)):
                        paths[label].append(entry.path)
        except OSError as err:
            raise peer.rs.Refused("the selected project folder enumeration does not read") from err
        for p in getattr(peer.core(), "cloned_repos", list)():
            label = p.name.lower()
            if p.parent != Path(home) and label in projects - {named} and fence.names_open((label, str(p), None)):
                beside = [x for x in paths[label] if os.path.lexists(os.path.join(x, ".git"))]
                paths[label] = beside + [str(p)] * (os.path.realpath(p) not in map(os.path.realpath, beside))
    return {p: Repo(choices[0] if len(choices) == 1 else "", p, peer, fence) for p, choices in sorted(paths.items())}


def malformed_split_owners(malformed: list[tuple[str, Row]], roots: set[str], reached: dict[str, set[str]],
                           families_: dict[str, Row], work: list[Row], peer: Any) -> None:
    """Attribute malformed evidence after the graph; these readable hints create no edge."""
    for p, m in malformed:
        prefix = quote(p, safe="._-") + ":"
        named = mark_units(m, p, peer) | {prefix + u for u in targets({"doc": m.get("doc"), "steps": m.get("step")}, peer)}
        for d in work:
            sp = d.get("split")
            if d["project"].lower() == p and isinstance(sp, dict) and said(sp.get("trailer")) and sp["trailer"] in m["aliases"]:
                named |= {prefix + u for u in targets(d, peer) | targets({**sp, "kind": "split"}, peer)}
        affected = {k for k in roots if reached[k] & named}
        sources = (m.get("from") or "").split(",")
        if not affected and said(m.get("doc")) and all(re.fullmatch(r"S\d+", s) for s in sources):
            continue   # what it split reads, and is no work of the experiment's
        if not affected:
            raise peer.rs.Refused("a split trailer has no owner that reads")
        for k in affected:
            families_[k]["why"].add("a split trailer does not read")


def split_graph(marks: list[tuple[str, Row]], families_: dict[str, Row], work: list[Row],
                peer: Any) -> tuple[dict[str, set[str]], dict[str, set[str]], set[str], dict[str, set[str]], set[tuple[frozenset[str], str]]]:
    """Build global split ownership edges, detect cycles/collisions and isolate malformed splits."""
    edges: dict[str, set[str]] = collections.defaultdict(set)
    splits, malformed = set(), []
    for p, m in marks:
        if m["kind"] != "split":
            continue
        edge = split_edge(m)
        if edge is None:
            malformed.append((p, m))
            continue
        doc, sources, sid = edge
        child = quote(p, safe="._-") + ":" + unit(doc, sid)
        source = frozenset(quote(p, safe="._-") + ":" + unit(doc, s) for s in sources)
        splits.add((source, child))
        for u in source:
            edges[u].add(child)
    initial = {k: {k.partition(":")[0] + ":" + u for u in peer.units(k)} for k in families_}
    # An edge above an assignment exposes its missing original, which a child cannot replace. One no assignment is
    # reached from is no part of the experiment.
    held = {u for us in initial.values() for u in us}
    known = walk(held, edges)[0]
    for source, child in sorted(splits, key=lambda pair: (sorted(pair[0]), pair[1])):
        if not source <= known and walk(set(source), edges)[0] & held:
            k = sorted(source)[0].rpartition("#")[0] + "#" + ",".join(sorted((u.rpartition("#")[2] for u in source), key=lambda s: (len(s), s)))
            families_[k] = {"why": {"a split has no recorded parent decision"}, "decisions": []}
            initial[k] = set(source)
            known |= walk(set(source), edges)[0]
    reached = {}
    for k, us in initial.items():
        reached[k], cycle = walk(us, edges)
        if cycle:
            families_[k]["why"].add("a split cycle")
    parents = {k: {j for j in initial if j != k and initial[k] <= reached[j] and not initial[k] & initial[j]} for k in initial}
    roots = {k for k in initial if not parents[k]} | {k for k in initial if "a split cycle" in families_[k]["why"]}
    owners = {u: {k for k in roots if u in reached[k]} for us in reached.values() for u in us}
    for u, ks in owners.items():
        if len(ks) > 1:
            for k in ks:
                families_[k]["why"].add("two original roots own the same unit")
    malformed_split_owners(malformed, roots, reached, families_, work, peer)
    return initial, reached, roots, owners, splits


def ownership(rows: list[Row], crossed: set[Any], peer: Any, fence: Any, work: list[Row],
              finishes: list[Row], fix_links: list[Row], gates: list[Row]) -> tuple[dict[str, Row], list[Row], dict[str, int]]:
    """Index every original and descendant globally; attach reasons here, partition only in score."""
    repos = selected_repos(rows, peer, fence)
    marks = [(p, m) for p, repo in repos.items() for m in repo.marks]
    name_groups(marks, work, peer)
    reservations = {alias: (p, m) for p, m in marks if m["kind"] == "approach" for alias in m["aliases"]}
    rows = [{**r, "reservation": reservations[r["reservation"]][1]["sha"]} if said(r.get("reservation")) and r["reservation"] in reservations else r for r in rows]
    crossed = {reservations[x][1]["sha"] if x in reservations else x for x in crossed}
    families_ = families(rows, crossed, peer)
    ended, ambiguous_ends = ended_reservations(marks, work, peer)
    for p, m in marks:
        if m["why"] and not m["conflict_units"] and not any(
                d["reservation"] in m["aliases"] for f in families_.values() for d in f["decisions"]):
            repos[p].why |= m["why"]   # only evidence with no isolatable owner can disqualify the project
    for p, m in marks:
        if m["kind"] == "approach":
            if not whole_step(m):
                affected = [f for f in families_.values() if any(d["reservation"] in m["aliases"] for d in f["decisions"])]
                if affected:
                    for f in affected:
                        f["why"].add("a reservation's step does not read")
                    continue
                raise peer.rs.Refused("an approach trailer names no step that reads")
            f = families_.setdefault(m["step"], {"why": set(), "decisions": []})
            if unquote(m["step"].partition(":")[0]).lower() != p:
                f["why"].add("a reservation's project disagrees with its checkout")
            if m.get("arm") not in ARMS or m.get("signal") not in ("-", *SIGNALS) or m.get("gated") not in ("yes", "no") or len(m["branches"]) != 1 or not all(said(m.get(x)) for x in ("session", "reviewed")):
                f["why"].add("an approach trailer does not read")
            if not any(d["reservation"] == m["sha"] for other in families_.values() for d in other["decisions"]):
                later = any(m["sha"] in t["after"] and t["kind"] in ("round", "clean", "land", "split", "cap", "stop") for t in repos[p].marks)
                later |= (p, m["sha"]) in ended
                later |= any(d["project"].lower() == p and d["branch"] in m["branches"] and peer.rs.number(d.get("ended")) is not None and
                             not t["kind"].startswith("replayed-") and loop_refs(d) & t["aliases"] and m["sha"] in t["after"]
                             for d in work for t in repos[p].marks)
                f.setdefault("pending", []).append({"reservation": m["sha"], "branch": m["branch"], "at": m["at"], "draw_unconfirmed": m.get("arm") if m.get("arm") in ARMS else UNREAD})
                if later:
                    f["why"].add("a reservation has no decision row after further work")
                elif m["order_unread"] or any(t["order_unread"] and t["branches"] & m["branches"] for t in repos[p].marks):
                    f["why"].add("a reservation's place among later work does not read")
                if (p, m["sha"]) in ambiguous_ends:
                    f["why"].add("an ended loop matches multiple reservations")
    initial, reached, roots, owners, splits = split_graph(marks, families_, work, peer)
    for k in roots:
        f = families_[k]
        own = list(f["decisions"])
        f["original"], f["original_pending"] = own, list(f.get("pending", []))
        f["first"] = min((d for d in own if d["arm"] is not None), key=order, default=None)
        f["parts"], f["splits"] = [], sum(bool(source & reached[k]) for source, _ in splits)
        f["members"] = {j for j, us in initial.items() if us <= reached[k]} | reached[k]
        if any(source & reached[k] and not source <= reached[k] for source, _ in splits):
            f["why"].add("not every split source has the same owner")
        for child, cs in initial.items():
            if child != k and cs <= reached[k] and all(owners[u] == {k} for u in cs):
                f["decisions"] += families_[child]["decisions"]
                f["why"] |= families_[child]["why"]
                f.setdefault("pending", []).extend(families_[child].get("pending", []))
                if not f["first"] and any(d["arm"] is not None for d in families_[child]["decisions"]):
                    f["why"].add("a descendant has no recorded parent assignment")
        evidence(k, f, own, reached[k], peer, repos, marks, reservations, work)
    branch_roots, branch_units, split_branches, split_sources = build_branch_maps(roots, families_, splits, marks, work, repos, peer)
    resolve_landings(roots, families_, initial, reached, repos, work, finishes, peer, branch_roots, branch_units, split_branches, split_sources)
    works = resolve_loops(roots, families_, reached, owners, repos, work, fix_links, peer, branch_roots, branch_units)
    reviews = Reviews(roots, families_, reached, owners, repos, finishes, works, peer, branch_roots, branch_units)
    resolve_reviews(reviews, work, gates)
    coverage = [{"project": p, "supplied": bool(repo.top) and repo.top == peer.repo, "main": repo.main, "base": repo.base,
                 "slug": "/".join(repo.slug) if repo.slug else None, "refs": repo.refs, "fenced_refs": repo.fenced_refs,
                 "approaches": sum(m["kind"] == "approach" for m in repo.marks),
                 "splits": sum(m["kind"] == "split" for m in repo.marks), "why": sorted(repo.why)} for p, repo in repos.items()]
    return {k: families_[k] for k in sorted(roots)}, coverage, reviews.loose


def stops_of(roots: list[Row]) -> list[Row]:
    """Both stops, by integer cross-products: 3T < 2C on aged landings, and 3T > 4C on landing findings per scored gated root.
    Equality passes, a side with no root is unknown."""
    by_arm = {a: [r for r in roots if r["arm"] == a] for a in ARMS}
    aged = {a: [r for r in by_arm[a] if r["aged"]] for a in ARMS}
    (t, tn), (c, cn) = [(sum(r["landed"] for r in aged[a]), len(aged[a])) for a in ARMS]
    (ta, tna), (ca, cna) = [(sum(r["landed"] for r in by_arm[a]), len(by_arm[a])) for a in ARMS]
    worse = None if not tn or not cn else (3 * t * cn < 2 * c * tn)
    gated = {a: [r for r in by_arm[a] if r["gated"] and r["landing_scored"]] for a in ARMS}
    (g, gn), (h, hn) = [(sum(r["landing_found"] for r in gated[a]), len(gated[a])) for a in ARMS]
    more = None if not gn or not hn else (3 * g * hn > 4 * h * gn)

    def verdict(bad: bool | None, n: int) -> str:
        return "unknown" if bad is None else "thin" if n < FLOOR else "stop" if bad else "go"

    return [{"what": "land rate", "rule": "3T < 2C", "age_days": LAND_AGE, "floor": FLOOR, "treatment": [t, tn], "control": [c, cn],
             "all_ages": {"treatment": [ta, tna], "control": [ca, cna]},
             "young": {"treatment": tna - tn, "control": cna - cn}, "worse": worse, "verdict": verdict(worse, min(tn, cn))},
            {"what": "gated landing findings", "rule": "3T > 4C", "floor": FLOOR, "treatment": [g, gn], "control": [h, hn],
             "worse": more, "verdict": verdict(more, min(gn, hn))}]


def strata_table(roots: list[Row]) -> Row:
    """{stratum: {value: each arm's row, and the control contrast}}: a root has one value of each, so each adds up to its arm."""
    out: Row = {}
    for name in STRATA:
        values = {v: [r for r in roots if r["strata"][name] == v] for v in sorted({r["strata"][name] for r in roots})}
        out[name] = {v: {**{a: told([r for r in some if r["arm"] == a]) for a in ARMS}, "contrast": contrast_of(some)} for v, some in values.items()}
    return out


def contrast_of(roots: list[Row]) -> Row:
    """Control contrast table by first assigned decision bin, plus G2 fast redesign controls (<= 1/10)."""
    controls = [r for r in roots if r["arm"] == "control"]
    bins: dict[str, Row] = {}
    for b in CONTRAST_BINS:
        mine = [r for r in controls if r["first_verdict"] == b]
        bins[b] = {
            "roots": len(mine),
            **{flag: sum(flag in r["troubles"] for r in mine) for flag in TROUBLE_FLAGS},
            "stuck": sum(r["stuck"] for r in mine),
            "fast": sum(r["fast"] for r in mine),
            "open": sum(not r["landed"] and not r["stuck"] for r in mine),
            "missing_build": sum(r["landed"] and not r["build_complete"] and not r["stuck"] for r in mine),
            "scored": sum(r["stuck"] or r["fast"] for r in mine),
        }
    fast_r = bins["REDESIGN_IN_PLACE"]["fast"] + bins["SPLIT_AND_REDO"]["fast"]
    scored_r = bins["REDESIGN_IN_PLACE"]["scored"] + bins["SPLIT_AND_REDO"]["scored"]
    exceeds = None if not scored_r else (10 * fast_r > scored_r)
    return {
        "bins": bins,
        "redesign_g2": {"fast": fast_r, "scored": scored_r, "target": "1/10", "exceeds": exceeds,
                        "verdict": "unknown" if exceeds is None else ("exceeds" if exceeds else "within")},
    }


def bars_of(read: list[Row], gates_read: list[Row], count: dict[str, int], inventories: list[Row], stops: list[Row]) -> list[str]:
    """What no go can stand on, each in words: a missing or half-copied host's logs, damaged lines, an unread checkout, a stop."""
    loops_at, gates_at = ({x["from"] for x in some} for some in (read, gates_read))
    half = [(has, lacks, x) for has, lacks, places in (("loop", "review-gate", loops_at - gates_at), ("review-gate", "loop", gates_at - loops_at)) for x in sorted(places)]
    return [w for w, bad in (("no log was found", not read), ("no review-gate log was found", not gates_read),
                             *(("no %s log from %s, which has a %s log" % (lacks, x, has), loops_at and gates_at) for has, lacks, x in half),
                             ("%d damaged lines whose project does not read" % count["torn"], count["torn"]),
                             ("%d damaged open lines" % count["damaged"], count["damaged"]),
                             ("the supplied checkout was not read", not any(x["supplied"] and x["main"] for x in inventories)),
                             *(("the %s stop tripped" % s["what"].replace("land rate", "land-rate"), s["verdict"] == "stop") for s in stops)) if bad]


def score(folder: Path, peer: Any, since: float, only: Path | None = None, now: float | None = None,
          gates_only: Path | None = None) -> Row:
    """The read as a dict. The partition into followed and not is made here, once, after the last read: every figure is of
    what it kept."""
    rs, clock = peer.rs, time.time() if now is None else now
    fence, count = rs.Fence(peer.core()), {"torn": 0, "damaged": 0}
    rows, work, fix_links, finishes, crossed, events, read, finisher_read = [], [], [], [], set(), {}, [], []
    for f in logs(folder, rs, only):
        newest = None
        for d in lines_of(f, fence, rs, count):
            newest = max((x for x in (newest, rs.number(d.get("at")), rs.number(d.get("ended"))) if x is not None), default=None)
            if d.get("kind") == KIND:
                # the step's own project is judged too: it is printed, and a row may name two
                own = unquote(d["step"].partition(":")[0]) if whole_step(d) else ""
                if not own or own.lower() == str(d.get("project")).lower() or fence.names_open((own, None, None)):
                    rows.append(d)
                elif said(d.get("reservation")):
                    crossed.add(d["reservation"])
            elif d.get("kind") == UNJUDGED:
                if all(said(d.get(k)) for k in ("project", "branch", "reviewed")) and d.get("signal") in SIGNALS and rs.number(d.get("at")) is not None:
                    key = (d["project"], d["branch"], d["reviewed"])
                    events[key] = min(d, events.get(key, d), key=lambda x: (x["at"], json.dumps(x, sort_keys=True)))
                else:
                    count["damaged"] += 1
            elif d.get("kind") == FIX_LINK:
                if said(d.get("project")) and said(d.get("branch")):
                    fix_links.append(d)
                else:
                    count["damaged"] += 1
            elif not d.get("kind") and said(d.get("project")) and said(d.get("branch")):
                work.append(d)
        read.append({"from": "." if f.parent == folder or only else f.parent.name, "newest": newest})
    gates, gates_read, unplaced = gate_rows(folder, fence, rs, count, only, gates_only)
    for f in finisher_logs(folder, getattr(peer, "weekly", None), rs, only):
        finishes.extend(finisher_rows(f, fence, rs, count))
        finisher_read.append("export/" + f.parent.name if f.parent.parent == folder / "export" else "." if f.parent == folder else f.parent.name)

    fenced_lines = fence.left
    families_, inventories, loose = ownership(rows, crossed, peer, fence, work, finishes, fix_links, gates)
    event_units = {key: {d["step"].partition(":")[0] + ":" + u for u in peer.units(d["step"])} if whole_step(d) else set() for key, d in events.items()}
    roots, out, bare, gone, pending = [], [], [], set(), []
    for step, family in families_.items():
        some, why = family["decisions"], sorted(family["why"])
        drawn = [d for d in some if d["arm"] is not None]
        first = family["first"] or min(family["original"], key=order, default=None)
        at = order(first)[0] if first else min((d["at"] for d in family["original_pending"]), default=math.inf)
        if family["order_conflict"]:
            at = math.inf   # contradictory ancestry supplies no cohort date to filter on
        if (drawn or why) and at < since:
            gone |= family["members"]
        elif why:
            gone |= family["members"]
            out.append({"step": step, "arm": arm_of(some) if family["original"] else NONE, "why": why, "parts": [p["unit"] for p in family["parts"]],
                        "parts_evidence": family["parts"], "splits": family["splits"], "reservations": family.get("pending", []),
                        "decisions": [{k: d[k] for k in ("reservation", "branch", "arm")} for d in some]})
        elif drawn:
            prs = sorted({(pr["repo"], pr["number"]): pr for p in family["parts"] for pr in p["prs"]}.values(),
                         key=lambda x: (x["merged_at"], x["number"]))
            aged = clock - at >= LAND_AGE * DAY
            landed = bool(family["parts"]) and all(p["landed"] for p in family["parts"])
            binfo = family["build"]
            fv = "lost" if family.get("first_lost") else ruling_bin(first)
            # S28's field name is kept as an alias; both clocks now use the original reservation, not its delayed row.
            roots.append({"step": step, "arm": first["arm"], "signal": first["signal"], "signalled": first["signal"] in SIGNALS, "gated": family["strata"]["gated"] == "yes",
                          "first_verdict": fv, "first_settled": at, "first_assignment": at,
                          "branches": sorted({b for p in family["parts"] for b in p["branches"]}),
                          "landed": landed, "aged": aged, "young": not aged, "prs": prs,
                          **{x: n for x, n in binfo.items() if x != "third"}, **family["review"],
                          "strata": {x: {**family["strata"], **({} if family["lost_look"] else {"third": binfo["third"]})}[x] for x in STRATA}, "fast": landed and binfo["build_complete"] and not binfo["stuck"],
                          "parts": family["parts"], "splits": family["splits"], "decisions": some})
            bare += [d for d in some if d["arm"] is None]
        else:
            bare += [d for d in some if order(d)[0] >= since]
        if step not in gone:
            pending += [{"step": step, **d, "parts": family["parts"], "splits": family["splits"]} for d in family.get("pending", []) if drawn or d["at"] >= since]
    kept = {m for r in roots for m in families_[r["step"]]["members"]}
    ruled = {tuple(str(r.get(k)) for k in ("project", "branch", "reviewed")) for r in rows}
    waiting = [d for key, d in events.items() if key not in ruled and str(d.get("step")) not in gone and not event_units[key] & gone and
               (d["at"] >= since or str(d.get("step")) in kept or event_units[key] & kept)]
    arm_rows = {a: told([r for r in roots if r["arm"] == a]) for a in ARMS}
    contrast = contrast_of(roots)
    by_count, by_date = all(arm_rows[a]["signalled"] >= READY for a in ARMS), clock >= DUE_AT
    readiness = {"switch_at": SWITCH_AT, "due_at": DUE_AT, "target": READY,
                 "signalled": {a: arm_rows[a]["signalled"] for a in ARMS},
                 "proposal_alone": {a: arm_rows[a]["proposal alone"] for a in ARMS},
                 "ready": by_count or by_date, "by_count": by_count, "by_date": by_date}
    stops = stops_of(roots)
    return {"identities": "explicit ownership", "since": since, "readiness": readiness, "arms": arm_rows, "contrast": contrast, "strata": strata_table(roots), "stops": stops, "roots": roots,
            "not_followed": {"count": len(out), "arms": dict(sorted(collections.Counter(r["arm"] for r in out).items())), "roots": out},
            "unassigned": {"no_arm": len(bare), "unjudged": len(waiting)}, "pending_reservations": pending, "lines": {"fenced": fenced_lines, **count},
            "coverage": {"logs": read, "gate_logs": gates_read, "finisher_logs": finisher_read, "newest": max((x["newest"] for x in read if x["newest"] is not None), default=None),
                         "repos": inventories, "fenced_inputs": fence.left - fenced_lines, "unplaced_gates": unplaced, **{"loose_" + k: n for k, n in loose.items()}},
            "unavailable": dict(LATER), "bars_a_go": bars_of(read, gates_read, count, inventories, stops)}


# ---------- the text ----------

def day(at: float | None) -> str:
    try:
        return "no time" if at is None else datetime.datetime.fromtimestamp(at, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except (OverflowError, OSError, ValueError):
        return "no time"


def frac(k: int, n: int) -> str:
    return "%d/%d%s" % (k, n, " (%d%%)" % round(100 * k / n) if n else "")


def cell(v: Any) -> str:
    return "-" if v is None else "%d" % v if isinstance(v, int) else "%g" % v


def contrast_text(ct: Row) -> str:
    """One stratum's control contrast on one line; the whole arm's has a line for each ruling."""
    bins = ["%s %d%s" % (b, row["roots"], " (%s)" % bits if bits else "") for b, row in ct["bins"].items() if row["roots"]
            for bits in [", ".join("%s %d" % (k, row[k]) for k in (*TROUBLE_FLAGS, "stuck", "fast", "open", "missing_build") if row[k])]]
    return "%s; G2 %s %s" % (", ".join(bins), frac(ct["redesign_g2"]["fast"], ct["redesign_g2"]["scored"]), ct["redesign_g2"]["verdict"])


def strata_text(strata: Row) -> list[str]:
    out = ["", "each arm by stratum (one value a root, from its first assigned decision or first build look):"]
    for name, values in strata.items():
        for v, cell_ in values.items():
            out.append("  %s: %s" % (name, v))
            out += ["    %-10s %d root(s), %d landed; build %d finding(s) in %d round(s) of %d, %d the third reader's alone; landing %d finding(s) of %d scored, %d unscored" % (
                a, t["roots"], t["landed"], t["found"], t["rounds"], t["build_scored"], t["third_only"], t["landing_found"], t["landing_scored"], t["landing_unscored"])
                for a, t in ((a, cell_[a]) for a in ARMS) if t["roots"]]
            if cell_["control"]["roots"]:
                out.append("    controls   %s" % contrast_text(cell_["contrast"]))
    return out


def landing_text(r: Row) -> str:
    bits = ["%d look(s)" % r["landing_looks"], *("%d %s" % (r["landing_" + k], k) for k in ("audited", "skipped", "held", "unscored") if r["landing_" + k])]
    return "  landing review: %s%s" % (", ".join(bits), ", %d finding(s)" % r["landing_found"] if r["landing_scored"] else
                                       "; %d of no single landed pull request; not in the findings rate" % r["landing_unplaced"] if r["landing_unseen"] and r["landing_unplaced"] else
                                       "; a landed pull request has no record of a review" if r["landing_unseen"] else "; not in the findings rate")


def render(got: Row) -> str:
    arms, apart, lines, seen, rd = got["arms"], got["not_followed"], got["lines"], got["coverage"], got["readiness"]
    out = ["early redesign, half and half: %s; %d not followed; explicit ownership" % (" and ".join("%d %s" % (arms[a]["roots"], a) for a in ARMS), apart["count"]),
           "switch %s; due %s; signalled: %s; %s" % (
               day(rd["switch_at"]), day(rd["due_at"]),
               ", ".join("%s %d/%d (%d proposal alone)" % (a, rd["signalled"][a], rd["target"], rd["proposal_alone"][a]) for a in ARMS),
               "ready to read" if rd["ready"] else "not ready to read"),
           "read: %d log(s), %d gate log(s), %d finisher log(s), newest line %s; since %s" % (len(seen["logs"]), len(seen["gate_logs"]), len(seen["finisher_logs"]), day(seen["newest"]), day(got["since"])),
           *("  %-24s newest line %s" % (x["from"], day(x["newest"])) for x in seen["logs"]),
           *("  %-24s newest gate line %s" % (x["from"], day(x["newest"])) for x in seen["gate_logs"]), "", "%-28s %-12s %s" % ("", *ARMS)]
    out += ["%-28s %-12s %s" % (k, *(cell(arms[a][k]) for a in ARMS)) for k in arms[ARMS[0]]]
    out += ["", "the judge's first ruling on controls, and what became of them:"]
    ct = got["contrast"]
    for b in CONTRAST_BINS:
        row = ct["bins"][b]
        bits = [("%s %d" % (k, row[k])) for k in ("roots", *TROUBLE_FLAGS, "stuck", "fast", "open", "missing_build") if row[k]]
        out.append("  %-18s %s" % (b, ", ".join(bits) if bits else "-"))
    g2 = ct["redesign_g2"]
    out.append("  G2 fast redesign controls: %s — target <= %s (%s)" % (frac(g2["fast"], g2["scored"]), g2["target"], g2["verdict"]))
    out += strata_text(got["strata"])
    out += ["", "stop early where treatment is worse by more than a third:"]
    for s in got["stops"]:
        note = " — breaches %s, inspect individually" % s["rule"] if s["verdict"] == "thin" and s["worse"] else " — inspect individually" if s["verdict"] == "thin" else ""
        if "all_ages" in s:
            out.append("  %-26s %-7s treatment %s [all ages %s, %d young], control %s [all ages %s, %d young]%s" % (
                "%s (>= %dd, floor %d)" % (s["what"], s["age_days"], s["floor"]), s["verdict"],
                frac(*s["treatment"]), frac(*s["all_ages"]["treatment"]), s["young"]["treatment"],
                frac(*s["control"]), frac(*s["all_ages"]["control"]), s["young"]["control"], note))
        else:
            out.append("  %-26s %-7s treatment %d over %d root(s), control %d over %d root(s)%s" % (
                "%s (floor %d)" % (s["what"], s["floor"]), s["verdict"], *s["treatment"], *s["control"], note))
    for repo in seen["repos"]:
        out += ["%s: main %s (base %s); %d approach and %d split trailers; %d round refs, %d fenced%s" % (
            repo["project"], repo["main"] or "unread", repo["base"] or "unread", repo["approaches"], repo["splits"],
            len(repo["refs"]), repo["fenced_refs"], "; " + "; ".join(repo["why"]) if repo["why"] else "")]
        out += ["  %s %s" % (r["ref"], r["tip"]) for r in repo["refs"]]
    for r in got["roots"]:
        prs = ", ".join("#%d" % pr["number"] for pr in r["prs"])
        state = "landed (%s)" % prs if r["landed"] else "open"
        out += ["", "%s  %s, %s%s, %s%s, first assignment %s; %d splits" % (
            r["step"], r["arm"], r["signal"] or "proposal alone", ", gated" if r["gated"] else "",
            state, ", young" if r["young"] else "", day(r["first_assignment"]), r["splits"])]
        other_note = ", %d other-step loop(s) left out" % r["other_step_loops"] if r["other_step_loops"] else ""
        trouble_note = ", trouble: %s" % ", ".join(r["troubles"]) if r["troubles"] else ", fast" if r["fast"] else ""
        if r["build_complete"]:
            lb = " (>= lower bound from pilot.at_bar)" if r["found_lower_bound"] else ""
            out.append("  build: %d loop(s), %d round(s), %d finding(s)%s%s%s%s%s" % (
                r["build_loops"], r["rounds"], r["found"], " (%d the third reader's alone)" % r["third_only"] if r["third_only"] else "", "" if r["landed"] else " so far", lb, trouble_note, other_note))
        else:
            out.append("  build: %d ended loop(s), %d pending loop(s), build evidence incomplete%s%s" % (
                r["build_loops"], r["pending_loops"], trouble_note, other_note))
        out += [landing_text(r), "  strata: %s" % ", ".join("%s %s" % x for x in r["strata"].items())]
        out += ["  %s  %s  %s on %s: %s, %s%s" % (day(d["settled"]), d["reservation"][:9], d["arm"] or "no arm", d["branch"], d["verdict"] or "-", d["outcome"],
                                                  " (%s)" % ", ".join(d["missing"]) if d["missing"] else "") for d in r["decisions"]]
        out += ["  %s: %s; %s; %s" % (
            p["unit"], p["status"] or "absent on main", ", ".join(p["branches"]) or "no known branch",
            "landed (%s)" % ", ".join("#%d" % pr["number"] for pr in p["prs"]) if p["landed"] else p["pending"]) for p in r["parts"]]
    for p in got["pending_reservations"]:
        out += ["  %s %s on %s: pending, draw %s (unconfirmed), reserved %s; %d splits" % (p["step"], p["reservation"][:9], p["branch"], p["draw_unconfirmed"], day(p["at"]), p["splits"])]
        out += ["    %s: %s; %s" % (
            u["unit"], ", ".join(u["branches"]) or "no known branch",
            "landed (%s)" % ", ".join("#%d" % pr["number"] for pr in u["prs"]) if u.get("landed") else u["pending"]) for u in p["parts"]]
    out += ["", "not followed, in no figure above: %d%s" % (apart["count"], " (%s)" % ", ".join("%s %d" % x for x in apart["arms"].items()) if apart["count"] else "")]
    for r in apart["roots"]:
        out += ["  %s  %s: %s; %d splits" % (r["step"], r["arm"], "; ".join(r["why"]), r["splits"]),
                "    parts: %s" % ", ".join("%s (%s; %s)" % (p["unit"], p["status"] or "absent on main", ", ".join(p["branches"]) or "no known branch") for p in r["parts_evidence"]),
                "    decisions: %s" % ", ".join("%s on %s" % ((d["reservation"] or "no id")[:9], d["branch"] or "no branch") for d in r["decisions"])]
        out += ["    %s on %s: draw %s (unconfirmed)" % (p["reservation"][:9], p["branch"], p["draw_unconfirmed"]) for p in r["reservations"]]
    out += ["", "in no arm: %d decisions the draw did not decide, %d signals no judge ruled on" % (got["unassigned"]["no_arm"], got["unassigned"]["unjudged"]),
            "lines left out: %d by the scope fence, %d damaged whose project does not read, %d damaged open ones (in all copies)" % (lines["fenced"], lines["torn"], lines["damaged"]),
            "landing records of no root: %d gate lines written outside a checkout; nothing places %d skips and %d holds" % (seen["unplaced_gates"], seen["loose_skips"], seen["loose_holds"]),
            "scope refusals during checkout and trailer reads: %d" % seen["fenced_inputs"],
            "", "not read by this version:", *("  %s (%s)" % x for x in got["unavailable"].items()), "no go can stand on this read:", *("  %s" % x for x in got["bars_a_go"] or ["no bar found; the readiness and the stops above still decide"])]
    return "\n".join(out)
