#!/usr/bin/env python3
"""armscore.py — the early redesign's half-and-half, read through the original requirement (S28 of
docs/early-redesign-2026-12-16.md, whose readout.md is the contract). `build-review compare --ab` runs it. A read only:
it writes nothing, fetches nothing and opens no checkout, least of all one a log line names.

This version lists the decisions once. A *decision* is one reservation, an `early-redesign` line of build-review.jsonl
(approach_row); its copies on several hosts, or one written again later, are one. A *root* is one whole `step` identity,
the project with every doc and id of the group, or the standalone branch; a step's decision on another branch is a retry of
the same root, while a build of no step made again on another branch is a root of its own. The arm is the one the line recorded and is never drawn again. An identity is provisional here: a split's rest,
or a group that shares a step with another, is resolved by the ownership read still to come (LATER).

  signalled      the first assigned decision of the root was asked for by E1 or E; `proposal alone` where the fixer's
                 proposal was all that asked. A `diverge-early` line, BLOAT's among them, is a diagnostic and counts nowhere
  not followed   copies of one reservation that disagree, a field that does not read, or two arms drawn: the root is named
                 once with every reason, and its whole family is in no other figure
  no arm         decisions the draw did not decide (another mode, or a gated path whose dial is off), by reservation
  unjudged       signals no judge ruled on, by project, branch and reviewed commit; a decision on that commit removes one,
                 a decision of a root not followed too

`--since` asks when the root's first assigned decision settled, and keeps or leaves the family whole. A confidential
scope's lines are never decoded (readerscore's Fence). A damaged line whose project does not read is counted apart from
those, as is a damaged open one, both in every copy of a log; an open one that speaks of an early redesign, and a row no root can be told for, refuse
the whole read (Refused, exit 3), as do a registry, a folder or a log that does not read."""
from __future__ import annotations

import collections
import datetime
import json
import math
import os
import re
import stat
from pathlib import Path
from typing import Any, Dict, Iterator
from urllib.parse import unquote

LOG, KIND, UNJUDGED = "build-review.jsonl", "early-redesign", "early-unjudged"
ARMS = ("treatment", "control")
SIGNALS = ("E1", "E")   # build-review's judge_early; a proposal alone is ""
BOTH, NONE, UNREAD = "both", "none", "unread"   # the arm of a root not followed, where it is no single one
_GROUP = r"[\w./~%-]+#[\w.-]+(?:,[\w.-]+)*"
STEP_RE = re.compile(r"[\w.~%%-]+:(?:@[\w./~%%-]+|%s(?:\+%s)*)" % (_GROUP, _GROUP), re.A)   # step_identity's spelling
NUMBER_RE = re.compile(r"-?\d[\d.eE+-]*")
# what this version does not read yet, by the step that brings it: named in every answer, so no figure's absence reads as zero
LATER = {"descendants, reservations with no row, main's tip and the round refs": "S29", "landings and the land-rate stop": "S30",
         "build rounds and findings": "S31", "landing reviews, audits and their stop": "S32", "time, cost and size": "S33", "the week after a landing": "S34"}
Row = Dict[str, Any]


# ---------- the logs ----------

def logs(folder: Path, rs: Any, only: Path | None) -> list[Path]:
    """FOLDER's own log and each host folder's, a file reached twice once. One that is there and does not open refuses."""
    try:
        if not only and not stat.S_ISDIR(os.stat(folder).st_mode):
            raise rs.Refused("the log folder %s is no folder" % folder.name)
    except OSError as err:
        raise rs.Refused("the log folder %s does not open" % folder.name) from err
    out: dict[str, Path] = {}
    for f in [only] if only else [folder / LOG, *(host / LOG for host in rs.listed(folder))]:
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
    shape = rs.TOKEN_RE.sub(lambda m: '""' if m.group()[0] == '"' else m.group(), text)
    try:
        if isinstance(json.loads(NUMBER_RE.sub("0", shape)), dict):
            return False
    except (ValueError, RecursionError):
        pass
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


# ---------- one decision ----------

def said(x: Any) -> bool:
    """A name that reads, and that a terminal may be shown."""
    return isinstance(x, str) and bool(x) and x.isprintable()


def whole_step(row: Row) -> bool:
    return said(row.get("step")) and bool(STEP_RE.fullmatch(row["step"]))


def faults(row: Row, peer: Any) -> list[str]:
    """The fields of an early-redesign ROW that do not read as approach_row writes them."""
    good = {"project": said(row.get("project")) and unquote(row["step"].partition(":")[0]).lower() == row["project"].lower(),
            **{k: said(row.get(k)) for k in ("branch", "session", "reviewed", "reservation")},
            "at": peer.rs.number(row.get("at")) is not None, "arm": "arm" in row and row["arm"] in (*ARMS, None),
            "gated": isinstance(row.get("gated"), bool), "signal": row.get("signal") in ("", *SIGNALS), "outcome": row.get("outcome") in peer.ends,
            "valid": row.get("valid") is None or isinstance(row["valid"], bool), **{k: row.get(k) is None or said(row[k]) for k in ("verdict", "provider", "judge_agent", "fallback")}}
    return [k for k, fine in good.items() if not fine]


def decision(row: Row, rs: Any) -> Row:
    """What the inventory keeps of ROW: ids and the judge's word, never its `why`."""
    def text(k: str) -> str | None:
        return row[k] if said(row.get(k)) else None

    arm = row.get("arm", UNREAD)
    lacks = [w for w, gone in (
        ("no ruling", not text("verdict")), ("the ruling was not valid", text("verdict") and row.get("valid") is not True),
        ("no judge named", not (text("provider") or text("judge_agent")))) if gone]
    return {"reservation": text("reservation"), "settled": rs.number(row.get("at")), "arm": arm if arm in (*ARMS, None) else UNREAD, "missing": lacks,
            "gated": row.get("gated") is True, "signal": "" if row.get("signal") == "" else text("signal"), **{k: text(k) for k in ("branch", "session", "reviewed", "verdict", "outcome", "provider", "judge_agent", "fallback")}}


def order(d: Row) -> tuple[float, str, str]:
    """By when it settled, one with no time last; the rest only so that no input order shows."""
    return math.inf if d["settled"] is None else d["settled"], d["reservation"] or "", json.dumps(d, sort_keys=True)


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


def told(roots: list[Row]) -> dict[str, int]:
    """An arm's row. Its decisions are those the draw made; a root's others stay in its own list, and in `no_arm`."""
    drawn = [d for r in roots for d in r["decisions"] if d["arm"] is not None]
    return {"roots": len(roots), "signalled": sum(r["signalled"] for r in roots), "proposal alone": sum(not r["signalled"] for r in roots),
            "gated": sum(r["gated"] for r in roots), "retried": sum(len({d["branch"] for d in r["decisions"] if d["arm"] is not None}) > 1 for r in roots), "decisions": len(drawn),
            **{w: sum(w in d["missing"] for d in drawn) for w in ("no ruling", "the ruling was not valid", "no judge named")}}


def score(folder: Path, peer: Any, since: float, only: Path | None = None) -> Row:
    """The read as a dict. The partition into followed and not is made here, once, after the last read: every figure is of
    what it kept."""
    rs = peer.rs
    fence, count = rs.Fence(peer.core()), {"torn": 0, "damaged": 0}
    rows: list[Row] = []
    crossed: set[Any] = set()
    events: dict[tuple[str, ...], Row] = {}
    read = []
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
        read.append({"from": "." if f.parent == folder or only else f.parent.name, "newest": newest})

    roots, out, bare, gone = [], [], [], set()
    for step, family in sorted(families(rows, crossed, peer).items()):
        some, why = family["decisions"], sorted(family["why"])
        drawn = [d for d in some if d["arm"] is not None]
        first = (drawn or some)[0]
        if (drawn or why) and first["settled"] is not None and first["settled"] < since:
            gone.add(step)
        elif why:
            gone.add(step)
            out.append({"step": step, "arm": arm_of(some), "why": why, "parts": sorted(peer.units(step)),
                        "decisions": [{k: d[k] for k in ("reservation", "branch", "arm")} for d in some]})
        elif drawn:
            roots.append({"step": step, "arm": first["arm"], "signal": first["signal"], "signalled": first["signal"] in SIGNALS, "gated": first["gated"],
                          "first_settled": first["settled"], "branches": sorted({d["branch"] for d in some}), "decisions": some})
            bare += [d for d in some if d["arm"] is None]
        else:
            bare += [d for d in some if d["settled"] >= since]
    kept = {r["step"] for r in roots}
    ruled = {tuple(str(r.get(k)) for k in ("project", "branch", "reviewed")) for r in rows}
    waiting = [d for key, d in events.items() if key not in ruled and str(d.get("step")) not in gone and (d["at"] >= since or str(d.get("step")) in kept)]
    bars = [w for w, bad in (("no log was found", not read), ("%d damaged lines whose project does not read" % count["torn"], count["torn"]),
                             ("%d damaged open lines" % count["damaged"], count["damaged"])) if bad]
    return {"identities": "provisional", "since": since, "arms": {a: told([r for r in roots if r["arm"] == a]) for a in ARMS}, "roots": roots,
            "not_followed": {"count": len(out), "arms": dict(sorted(collections.Counter(r["arm"] for r in out).items())), "roots": out},
            "unassigned": {"no_arm": len(bare), "unjudged": len(waiting)}, "lines": {"fenced": fence.left, **count},
            "coverage": {"logs": read, "newest": max((x["newest"] for x in read if x["newest"] is not None), default=None)},
            "unavailable": dict(LATER), "bars_a_go": [*bars, "this version reads no landing and no review yet"]}


# ---------- the text ----------

def day(at: float | None) -> str:
    try:
        return "no time" if at is None else datetime.datetime.fromtimestamp(at, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except (OverflowError, OSError, ValueError):
        return "no time"


def render(got: Row) -> str:
    arms, apart, lines, seen = got["arms"], got["not_followed"], got["lines"], got["coverage"]
    out = ["early redesign, half and half: %s; %d not followed; provisional identities" % (" and ".join("%d %s" % (arms[a]["roots"], a) for a in ARMS), apart["count"]),
           "read: %d log(s), newest line %s; since %s" % (len(seen["logs"]), day(seen["newest"]), day(got["since"])),
           *("  %-24s newest line %s" % (x["from"], day(x["newest"])) for x in seen["logs"]), "", "%-28s %-12s %s" % ("", *ARMS)]
    out += ["%-28s %-12d %d" % (k, *(arms[a][k] for a in ARMS)) for k in arms[ARMS[0]]]
    for r in got["roots"]:
        out += ["", "%s  %s, %s%s, first settled %s" % (r["step"], r["arm"], r["signal"] or "proposal alone", ", gated" if r["gated"] else "", day(r["first_settled"]))]
        out += ["  %s  %s  %s on %s: %s, %s%s" % (day(d["settled"]), d["reservation"][:9], d["arm"] or "no arm", d["branch"], d["verdict"] or "-", d["outcome"],
                                                  " (%s)" % ", ".join(d["missing"]) if d["missing"] else "") for d in r["decisions"]]
    out += ["", "not followed, in no figure above: %d%s" % (apart["count"], " (%s)" % ", ".join("%s %d" % x for x in apart["arms"].items()) if apart["count"] else "")]
    for r in apart["roots"]:
        out += ["  %s  %s: %s" % (r["step"], r["arm"], "; ".join(r["why"])),
                "    parts: %s" % ", ".join(r["parts"]),
                "    decisions: %s" % ", ".join("%s on %s" % ((d["reservation"] or "no id")[:9], d["branch"] or "no branch") for d in r["decisions"])]
    out += ["", "in no arm: %d decisions the draw did not decide, %d signals no judge ruled on" % (got["unassigned"]["no_arm"], got["unassigned"]["unjudged"]),
            "lines left out: %d by the scope fence, %d damaged whose project does not read, %d damaged open ones (in all copies)" % (lines["fenced"], lines["torn"], lines["damaged"]),
            "", "not read by this version:", *("  %s (%s)" % x for x in got["unavailable"].items()), "no go can stand on this read:", *("  %s" % x for x in got["bars_a_go"])]
    return "\n".join(out)
