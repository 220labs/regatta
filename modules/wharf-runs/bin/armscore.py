#!/usr/bin/env python3
"""armscore.py — the early redesign's half-and-half, read through the original requirement (S28–S29 of
docs/early-redesign-2026-12-16.md, whose readout.md is the contract). `build-review compare --ab` runs it. A read only:
it writes and fetches nothing. It reads the supplied checkout and selected projects under the configured projects folder,
never a checkout a log line names. Git calls are bounded and cannot download missing objects.

This version lists the decisions once. A *decision* is one reservation, an `early-redesign` line of build-review.jsonl
(approach_row); its copies on several hosts, or one written again later, are one. A *root* is one whole `step` identity,
the project with every doc and id of the group, or the standalone branch; a step's decision on another branch is a retry of
the same root, and the one thing `retried` counts, while a build of no step made again on another branch is a root of its own. Only split trailers transfer
ownership, and a split no decision or reservation reaches is in the coverage count alone. A child's draw belongs to its
original root, whose `decisions` and missing rulings count it too; cycles, overlapping groups and conflicting owners leave all affected
roots out. Course statuses come from keel on main: superseded work needs inspection and status prose creates no edges.

  signalled      the first assigned decision of the root was asked for by E1 or E; `proposal alone` where the fixer's
                 proposal was all that asked. A `diverge-early` line, BLOAT's among them, is a diagnostic and counts nowhere
  not followed   copies of one reservation that disagree, a field that does not read, or two arms drawn: the root is named
                 once with every reason, and its whole family is in no other figure
  no arm         decisions the draw did not decide (another mode, or a gated path whose dial is off), by reservation
  unjudged       signals no judge ruled on, by project, branch and reviewed commit; a decision on that commit removes one,
                 a decision of a root not followed too

`--since` uses the original reservation time of the root's first assigned decision, keeping the family whole. A child's
earlier reservation cannot change that cohort. Replayed-From aliases identify copied reservations. Missing decision rows
stay pending with an unconfirmed draw only while no further round, end or stop is known; otherwise they need inspection.
A confidential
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
import subprocess
from pathlib import Path
from typing import Any, Dict, Iterator
from urllib.parse import quote, unquote

LOG, KIND, UNJUDGED = "build-review.jsonl", "early-redesign", "early-unjudged"
ARMS = ("treatment", "control")
RECLASSIFIED = {"round", "cap", "clean", "continue", "land", "split", "redesign-auto", "park", "stop"}   # sync_ref's supported rewrites
SIGNALS = ("E1", "E")   # build-review's judge_early; a proposal alone is ""
BOTH, NONE, UNREAD = "both", "none", "unread"   # the arm of a root not followed, where it is no single one
_GROUP = r"[\w./~%-]+#[\w.-]+(?:,[\w.-]+)*"
STEP_RE = re.compile(r"[\w.~%%-]+:(?:@[\w./~%%-]+|%s(?:\+%s)*)" % (_GROUP, _GROUP), re.A)   # step_identity's spelling
NUMBER_RE = re.compile(r"-?\d[\d.eE+-]*")
# what this version does not read yet, by the step that brings it: named in every answer, so no figure's absence reads as zero
LATER = {"landings and the land-rate stop": "S30",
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
    return {"reservation": text("reservation"), "step": text("step"), "settled": rs.number(row.get("at")), "arm": arm if arm in (*ARMS, None) else UNREAD, "missing": lacks,
            "gated": row.get("gated") is True, "signal": "" if row.get("signal") == "" else text("signal"), **{k: text(k) for k in ("branch", "session", "reviewed", "verdict", "outcome", "provider", "judge_agent", "fallback")}}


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


def told(roots: list[Row]) -> dict[str, int]:
    """An arm's row. Its decisions are those the draw made; a root's others stay in its own list, and in `no_arm`."""
    drawn = [d for r in roots for d in r["decisions"] if d["arm"] is not None]
    return {"roots": len(roots), "signalled": sum(r["signalled"] for r in roots), "proposal alone": sum(not r["signalled"] for r in roots),
            "gated": sum(r["gated"] for r in roots), "retried": sum(map(retried, roots)), "decisions": len(drawn),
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
    doc, ids = t.get("doc"), t.get("from") if t.get("kind") == "split" else t.get("steps")
    if isinstance(ids, str) and "=" in ids:
        fields = dict(x.split("=", 1) for x in ids.split() if "=" in x)
        doc, ids = fields.get("doc", doc), fields.get("steps", "")
    ids = ids.split(",") if isinstance(ids, str) else ids
    return {unit(doc, s) for s in ids if isinstance(s, str) and re.fullmatch(r"S\d+", s)} if said(doc) and isinstance(ids, list) else set()


def loop_refs(d: Row) -> set[str]:
    """Only readable trailer identities can corroborate a loop; an end clock establishes no ref order."""
    rounds = d.get("rounds")
    refs = [r.get("trailer") for r in rounds if isinstance(r, dict)] if isinstance(rounds, list) else []
    sp = d.get("split")
    refs += [d.get("continue_trailer"), sp.get("trailer") if isinstance(sp, dict) else None]
    return {ref for ref in refs if said(ref)}


def ended_reservations(marks: list[tuple[str, Row]], work: list[Row], peer: Any) -> tuple[set, set]:
    """Exact reserving-loop ends, including the log written before decision settlement, and ambiguous matches.
    A zero-round end names its unchanged head in `tip`; other loops name reviewed heads in their rounds. No clock join."""
    ended, ambiguous = set(), set()
    for d in work:
        if peer.rs.number(d.get("ended")) is None or d.get("phase", "build") != "build" or d.get("review") == "landing":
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
    """One authorized checkout's local evidence. A log's `repo` is never an authority."""

    def __init__(self, top: str, project: str, peer: Any, fence: Any) -> None:
        self.top, self.project, self.peer, self.docs = top, project, peer, {}
        self.why: set[str] = set()
        self.marks, self.refs = [], []
        self.fenced_refs = 0
        self.main = None
        if not top:
            self.why.add("the checkout has no unique physical folder")
            return
        if git(top, "rev-parse", "--git-dir") is None:
            self.why.add("the checkout does not read")
            return
        try:
            cfg = json.loads((Path(top) / ".claude/workflow.json").read_text())
        except FileNotFoundError:
            cfg = {}
        except (OSError, ValueError, RecursionError):
            self.why.add("the main branch configuration does not read")
            cfg = {}
        default = (git(top, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD") or "origin/main").strip().partition("/")[2]
        main = cfg.get("main", default) if isinstance(cfg, dict) else ""
        if not said(main) or not re.fullmatch(r"[\w./-]+", main):
            self.why.add("the main branch configuration does not read")
            main = "main"
        ref = "refs/remotes/origin/" + main if git(top, "config", "--get", "remote.origin.url") is not None else "refs/heads/" + main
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
                m = {**fields, "kind": match[1], "sha": key, "at": int(at), "branch": branch}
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
        f["parts"].append({"unit": part, "branches": sorted(branches), "status": status, "pending": "landing evidence" if status == "done" else "outstanding" if status else "not on main"})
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
        if p != unquote(d["step"].partition(":")[0]).lower() or any(d[x] != m.get(x) for x in ("step", "session", "reviewed")) or m["branches"] != {d["branch"]} or d["arm"] is not None and d["arm"] != m.get("arm") or d["signal"] != ("" if m.get("signal") == "-" else m.get("signal")) or d["gated"] != (m.get("gated") == "yes"):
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
    if len({(d["arm"], d["signal"], d["gated"]) for d in tied}) > 1:
        f["why"].add("conflicting first assignments without an order")
    if set(ARMS) <= {d["arm"] for d in f["decisions"]}:
        f["why"].add("its decisions drew both arms")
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


def ownership(rows: list[Row], crossed: set[Any], peer: Any, fence: Any, work: list[Row]) -> tuple[dict[str, Row], list[Row]]:
    """Index every original and descendant globally; attach reasons here, partition only in score."""
    repos = selected_repos(rows, peer, fence)
    marks = [(p, m) for p, repo in repos.items() for m in repo.marks]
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
    edges: dict[str, set[str]] = collections.defaultdict(set)
    splits = set()
    malformed_splits = []
    for p, m in marks:
        if m["kind"] != "split":
            continue
        edge = split_edge(m)
        if edge is None:
            malformed_splits.append((p, m))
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
    malformed_split_owners(malformed_splits, roots, reached, families_, work, peer)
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
    coverage = [{"project": p, "supplied": bool(repo.top) and repo.top == peer.repo, "main": repo.main, "refs": repo.refs, "fenced_refs": repo.fenced_refs, "approaches": sum(m["kind"] == "approach" for m in repo.marks),
                 "splits": sum(m["kind"] == "split" for m in repo.marks), "why": sorted(repo.why)} for p, repo in repos.items()]
    return {k: families_[k] for k in sorted(roots)}, coverage


def score(folder: Path, peer: Any, since: float, only: Path | None = None) -> Row:
    """The read as a dict. The partition into followed and not is made here, once, after the last read: every figure is of
    what it kept."""
    rs = peer.rs
    fence, count = rs.Fence(peer.core()), {"torn": 0, "damaged": 0}
    rows: list[Row] = []
    work: list[Row] = []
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
            elif not d.get("kind") and said(d.get("project")) and said(d.get("branch")):
                work.append(d)
        read.append({"from": "." if f.parent == folder or only else f.parent.name, "newest": newest})

    fenced_lines = fence.left
    families_, inventories = ownership(rows, crossed, peer, fence, work)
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
            # S28's field name is kept as an alias; both clocks now use the original reservation, not its delayed row.
            roots.append({"step": step, "arm": first["arm"], "signal": first["signal"], "signalled": first["signal"] in SIGNALS, "gated": first["gated"],
                          "first_settled": at, "first_assignment": at, "branches": sorted({b for p in family["parts"] for b in p["branches"]}),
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
    bars = [w for w, bad in (("no log was found", not read), ("%d damaged lines whose project does not read" % count["torn"], count["torn"]),
                             ("%d damaged open lines" % count["damaged"], count["damaged"]),
                             ("the supplied checkout was not read", not any(x["supplied"] for x in inventories))) if bad]
    return {"identities": "explicit ownership", "since": since, "arms": {a: told([r for r in roots if r["arm"] == a]) for a in ARMS}, "roots": roots,
            "not_followed": {"count": len(out), "arms": dict(sorted(collections.Counter(r["arm"] for r in out).items())), "roots": out},
            "unassigned": {"no_arm": len(bare), "unjudged": len(waiting)}, "pending_reservations": pending, "lines": {"fenced": fenced_lines, **count},
            "coverage": {"logs": read, "newest": max((x["newest"] for x in read if x["newest"] is not None), default=None), "repos": inventories, "fenced_inputs": fence.left - fenced_lines},
            "unavailable": dict(LATER), "bars_a_go": [*bars, "this version reads no landing and no review yet"]}


# ---------- the text ----------

def day(at: float | None) -> str:
    try:
        return "no time" if at is None else datetime.datetime.fromtimestamp(at, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except (OverflowError, OSError, ValueError):
        return "no time"


def render(got: Row) -> str:
    arms, apart, lines, seen = got["arms"], got["not_followed"], got["lines"], got["coverage"]
    out = ["early redesign, half and half: %s; %d not followed; explicit ownership" % (" and ".join("%d %s" % (arms[a]["roots"], a) for a in ARMS), apart["count"]),
           "read: %d log(s), newest line %s; since %s" % (len(seen["logs"]), day(seen["newest"]), day(got["since"])),
           *("  %-24s newest line %s" % (x["from"], day(x["newest"])) for x in seen["logs"]), "", "%-28s %-12s %s" % ("", *ARMS)]
    out += ["%-28s %-12d %d" % (k, *(arms[a][k] for a in ARMS)) for k in arms[ARMS[0]]]
    for repo in seen["repos"]:
        out += ["%s: main %s; %d approach and %d split trailers; %d round refs, %d fenced%s" % (repo["project"], repo["main"] or "unread", repo["approaches"], repo["splits"], len(repo["refs"]), repo["fenced_refs"], "; " + "; ".join(repo["why"]) if repo["why"] else "")]
        out += ["  %s %s" % (r["ref"], r["tip"]) for r in repo["refs"]]
    for r in got["roots"]:
        out += ["", "%s  %s, %s%s, first assignment %s; %d splits" % (r["step"], r["arm"], r["signal"] or "proposal alone", ", gated" if r["gated"] else "", day(r["first_assignment"]), r["splits"])]
        out += ["  %s  %s  %s on %s: %s, %s%s" % (day(d["settled"]), d["reservation"][:9], d["arm"] or "no arm", d["branch"], d["verdict"] or "-", d["outcome"],
                                                  " (%s)" % ", ".join(d["missing"]) if d["missing"] else "") for d in r["decisions"]]
        out += ["  %s: %s; %s; %s" % (p["unit"], p["status"] or "absent on main", ", ".join(p["branches"]) or "no known branch", p["pending"]) for p in r["parts"]]
    for p in got["pending_reservations"]:
        out += ["  %s %s on %s: pending, draw %s (unconfirmed), reserved %s; %d splits" % (p["step"], p["reservation"][:9], p["branch"], p["draw_unconfirmed"], day(p["at"]), p["splits"])]
        out += ["    %s: %s; %s" % (u["unit"], ", ".join(u["branches"]) or "no known branch", u["pending"]) for u in p["parts"]]
    out += ["", "not followed, in no figure above: %d%s" % (apart["count"], " (%s)" % ", ".join("%s %d" % x for x in apart["arms"].items()) if apart["count"] else "")]
    for r in apart["roots"]:
        out += ["  %s  %s: %s; %d splits" % (r["step"], r["arm"], "; ".join(r["why"]), r["splits"]),
                "    parts: %s" % ", ".join("%s (%s; %s)" % (p["unit"], p["status"] or "absent on main", ", ".join(p["branches"]) or "no known branch") for p in r["parts_evidence"]),
                "    decisions: %s" % ", ".join("%s on %s" % ((d["reservation"] or "no id")[:9], d["branch"] or "no branch") for d in r["decisions"])]
        out += ["    %s on %s: draw %s (unconfirmed)" % (p["reservation"][:9], p["branch"], p["draw_unconfirmed"]) for p in r["reservations"]]
    out += ["", "in no arm: %d decisions the draw did not decide, %d signals no judge ruled on" % (got["unassigned"]["no_arm"], got["unassigned"]["unjudged"]),
            "lines left out: %d by the scope fence, %d damaged whose project does not read, %d damaged open ones (in all copies)" % (lines["fenced"], lines["torn"], lines["damaged"]),
            "scope refusals during checkout and trailer reads: %d" % seen["fenced_inputs"],
            "", "not read by this version:", *("  %s (%s)" % x for x in got["unavailable"].items()), "no go can stand on this read:", *("  %s" % x for x in got["bars_a_go"])]
    return "\n".join(out)
