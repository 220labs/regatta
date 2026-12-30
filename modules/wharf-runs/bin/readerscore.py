#!/usr/bin/env python3
"""readerscore.py — what each review reader is worth, by set arithmetic over the finding ledger (S4 of
docs/review-quality-2026-12-18.md). `build-review compare --readers` runs it; a read only, it writes nothing.

A *look* is one whole round whose record holds a `ledger` (build-review's round, S1); a narrow round is no look of its
own, but what it confirmed is an earlier look's miss. A *slot* is a stage (`build`, `landing`, `attended`), a role
(`reviewer`, `code-review`), a CLI, a model and an effort. For each slot:

  catch    an item it raised that the look's verifier confirmed (WRONG) at S1 or S2; A-catch: of class A, or any S1
  unique   a catch no other reader of the look raised. Where no model merged the two lists (a vendor's round, or one
           whose merge model failed) two confirmed items, one a reader, within NEAR lines are one defect both raised (the nearest two first)
  miss     an item confirmed that it did not raise: by a peer of the look, or by a later look of the branch on a line
           that did not change since (git maps the line back; one git cannot map is counted `unread`, never a miss)
  noise    an item it raised that the verifier read and did not confirm at any severity (a split step's, CARRIED, is none)
  minutes  a vendor turn's own seconds; a Claude reader's first to last call, where its session read once. `alone`: the
           minutes the look waits for it by itself (all of a vendor's, whose turns run in series; else past its peer)
  cost     a Claude reader's list dollars from usage-report's call rows, shared over its session's rounds; a vendor's
           tokens, its turns' continuations and reformats in. A `high` reviewer is unpriced where a verifier ran: both are the agent `reviewer-high`

A look whose sent items met no verdict is left out, counted. A confirmed block no item paired with has no known raiser:
it is in no pool, and an S1 among them holds a drop back. An item whose block has no severity that reads counts at the one
it was raised at; one with neither may be an S1, so it holds a drop back too.

The verdict of a slot, under `wharf-runs/reader-rule` (RULE):
  drop   over the looks it shared with a peer: `looks` of them and `items` pooled A-catches, the upper bound (Wilson 95%)
         of its unique share under `a` % of the A-catches and `s` % of the S1/S2, and no unique S1. Both roles of one
         stage and CLI never drop: the tie goes to R6's order (ORDER), and the other reader stays
  swap   for an arm that read the same commits (--replay, S3's replay.json: no commit is read twice in production, 0 of
         182 on 2026-12-26): `commits` and `pool` items, S1/S2 recall within `margin` points, no miss of an S1 both
         readers raised, noise at most `noise` times and minutes at most `minutes` times the incumbent's. Inside the
         margin it is a tie, and R6's order decides: another CLI's arm only where its lower bound beats the incumbent.
         The replay's slot is a role's, with no stage or effort, so a won swap stands on each slot of that role and CLI.
         Both roles go only to one arm whose `pair` won too; else the larger gain goes and the other reader stays. A
         reader is not swapped while the other's drop stands
  thin   under the sample: it changes nothing (R4)
  keep   the rest

The reference table is what a landing's first look, Claude's, confirmed on a branch whose newest build loop had ended
clean, by who read the build. The build's share is all its loops', told only of landings whose every build round has a
ledger and was read by the row's own CLI. A first look that sent items on and has no judged round (an attended /finish's) is
counted apart, unscored, and an audited one holds its arm's credit back; so is a landing after an attended loop. `--since` picks the looks and landings that are counted; which look came first is asked of the whole log. `credit`: `looks` audited landings, A-catches under `credit` a landing by upper bound (Poisson 95%), no S1.

A confidential scope's rows are never decoded (R8): each raw line's identity is judged first, a call row's project before
its other cells are looked at. A registry, a core, a log, its folder or a calls file that is there and does not read refuses
the whole read (Refused, exit 3), as does no registry on a host with the overlay. Nothing here holds a claim, a path or a branch name."""
from __future__ import annotations

import collections
import csv
import fnmatch
import itertools
import json
import math
import os
import re
import statistics
import subprocess
from pathlib import Path
from typing import Any, Iterator

# name: (default, lowest, highest). The four samples only rise: a verdict under its minimum sample is no verdict (R4)
RULE = {"looks": (30, 30, 100000), "items": (20, 20, 100000), "a": (10, 0, 100), "s": (15, 0, 100),
        "commits": (20, 20, 100000), "pool": (60, 60, 100000), "margin": (15, 0, 100), "noise": (2, 0, 100),
        "minutes": (1.5, 0, 100), "credit": (0.2, 0, 100)}
ROLES = ("reviewer", "code-review")
ORDER = "one CLI for build, readers and verifier, then fewer readers, then lower effort"   # R6
EFFORTS = ("low", "medium", "high", "xhigh", "max")
NEAR = 3   # lines apart at which two looks' items are one finding: a verifier may name the line beside
STAGES = {"build": "build", "finish": "landing"}
SEALED = "(confidential)"   # the project usage-report writes for a row it fenced
# token kinds a provider counts inside its input or output already (buildend's INSIDE, both providers'), and their sum
INSIDE = ("cached_input_tokens", "cache_write_input_tokens", "reasoning_output_tokens", "thinking_tokens", "total_tokens")
HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.M)
TOKEN_RE = re.compile(r'"(?:[^"\\]|\\.)*"|[{}\[\]:,]')


class Refused(Exception):
    """The read stops: nothing collected, nothing printed."""


class BadReplay(ValueError):
    """The replay file does not read."""


# ---------- the rule ----------

def parse_rule(words: list[str]) -> tuple[dict[str, float], str]:
    """({name: value}, "") of the limit's words (`looks=30,a=10`, a name left out at its default), or (the defaults, why)."""
    out: dict[str, float] = {k: v[0] for k, v in RULE.items()}
    seen = set()
    for part in filter(None, re.split(r"[\s,]+", " ".join(words))):
        name, eq, text = part.partition("=")
        if not eq or name not in RULE or name in seen or not re.fullmatch(r"\d+(?:\.\d+)?", text, re.A):
            return {k: v[0] for k, v in RULE.items()}, "holds %s, no NAME=NUMBER of %s, each once" % (part, ", ".join(RULE))
        _, low, high = RULE[name]
        if not low <= float(text) <= high:
            return {k: v[0] for k, v in RULE.items()}, "holds %s, outside %g to %g" % (part, low, high)
        seen.add(name)
        out[name] = float(text) if "." in text else int(text)
    return out, ""


def rule_names(words: list[str]) -> list[str]:
    return [p.partition("=")[0] for p in re.split(r"[\s,]+", " ".join(words)) if p]


def rule_text(rule: dict[str, float], names: list[str] | None = None) -> str:
    return ",".join("%s=%g" % (k, rule[k]) for k in names or RULE)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float] | tuple[None, None]:
    if not n:
        return None, None
    p, d = k / n, 1 + z * z / n
    mid, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (mid - half) / d, (mid + half) / d


def poisson_upper(k: int, n: int) -> float | None:
    """The upper end of the exact 95% interval of a mean, K events seen over N looks."""
    if not n:
        return None
    low, high = float(k), k + 10 * math.sqrt(k + 1) + 10
    for _ in range(60):
        mid = (low + high) / 2
        below = sum(math.exp(i * math.log(mid) - mid - math.lgamma(i + 1)) for i in range(k + 1)) if mid else 1.0
        low, high = (mid, high) if below > 0.025 else (low, mid)
    return high / n


# ---------- the fence and the logs ----------

def identity(line: str) -> dict[str, Any] | None:
    """The top-level project, repo and worktree of one raw log line, nothing else decoded; None where one is named twice."""
    depth, key, previous, out = 0, None, "", {}
    for m in TOKEN_RE.finditer(line):
        token = m.group()
        if depth == 1 and token[0] == '"':
            if previous in "{,":
                key = json.loads(token)
            elif previous == ":" and key in ("project", "repo", "worktree"):
                if key in out:
                    return None
                out[key] = json.loads(token)
        depth += (token in "{[") - (token in "}]")
        previous = token
    return out


class Fence:
    """Which log lines may be read: none of a confidential scope's, and none that names no project where one stands."""

    def __init__(self, common: Any) -> None:
        if common is None or not hasattr(common, "read_registry"):
            raise Refused("the core does not load, so no scope can be judged")
        reg, bad = common.read_registry()
        if bad:
            raise Refused("the repo registry does not read")
        if reg is None and getattr(common, "overlay_installed", lambda: False)():
            raise Refused("this host has the overlay and no repo registry, so no scope can be judged")
        self.common, self.left = common, 0
        reg = reg or {}
        self.scopes = {n: s for n, s in (reg.get("scopes") or {}).items()
                       if isinstance(s, dict) and s.get("confidential") is True}
        # a record names its project by the checkout's folder alone, so a member's last word is that member's, one the
        # registry's `repos` does not list included
        entries = [e for s in self.scopes.values() for e in s.get("repos") or [] if isinstance(e, str)]
        globs = [e for e in entries if re.search(r"[*?\[]", e)]
        repos = [str(k) for k in reg.get("repos") or {}]
        self.names = {self.word(k) for k in [*repos, *(e for e in entries if e not in globs)] if self.held(k)} - {""}
        self.known = {self.word(k) for k in repos}
        self.keys: dict[str, list[str]] = {}   # a GitHub owner/name, lower case, to the registry keys that hold it
        for k, e in (reg["repos"].items() if isinstance(reg.get("repos"), dict) else ()):
            if isinstance(e, dict) and isinstance(e.get("github"), str):
                self.keys.setdefault(e["github"].lower(), []).append(str(k))
        # the last part of a glob, for a log line that gives a checkout's bare name; and each folder above an entry
        self.tails = [g.rstrip("/").rsplit("/", 1)[-1].lower() for g in globs if "/" in g]
        tops = [self.parts(re.split(r"[*?\[]", e)[0].rpartition("/")[0]) for e in entries]
        self.above = {"/".join(top[:i]).lower() for top in tops for i in range(1, len(top) + 1)}
        root = getattr(common, "PROJECTS", None)
        homes = {"projects", *([root.name] if root else [])}   # the projects folder as a label: its name, bare or under a tilde
        self.loose = {"", "?", "~", str(root)} | homes | {"~/" + h for h in homes}
        self.seen: dict[tuple[Any, ...], bool] = {}

    @staticmethod
    def word(name: str) -> str:
        return name.split("/.claude/")[0].rstrip("/").rsplit("/", 1)[-1].lower()

    @staticmethod
    def parts(name: str) -> list[str]:
        """The folders of NAME below the projects folder, whoever's home that is in."""
        return [p for p in re.split(r"/projects/", name.split("/.claude/")[0], maxsplit=1)[-1].split("/") if p]

    def held(self, name: str) -> bool:
        try:   # a NUL or a lone surrogate names no checkout this can clear, and Apple's 3.9.6 `realpath` lets both by
            if b"\0" in os.fsencode(name):
                return True
        except ValueError:
            return True
        forms = {name}
        if os.path.isabs(name):
            top = name.split("/.claude/")[0].rstrip("/")
            forms |= {os.path.realpath(name), os.path.realpath(top), "/".join(top.split("/")[-2:]), top.rsplit("/", 1)[-1]}
            tail = re.split(r"/projects/", top, maxsplit=1)   # another host's home, or a builder user's
            if len(tail) == 2:
                forms.add(tail[1])
        try:
            return any(self.common.scope_of_repo(f, reg={"scopes": {n: s}})[0]
                       for f in forms if f for n, s in self.scopes.items())
        except TypeError as err:
            raise Refused("a confidential scope's members do not read") from err

    def within(self, name: str) -> bool:
        """Whether NAME, or a folder above it (a call made from a checkout's subfolder), is a confidential repo."""
        if self.word(name) in self.names or self.held(name):
            return True
        parts = self.parts(name)
        # where the projects folder is not known, any run of the folders may be the key
        return any(p.lower() in self.names for p in parts) \
            or any(self.held("/".join(parts[j:i])) for i in range(1, len(parts) + 1) for j in range(i))

    def nowhere(self, name: str) -> bool:
        """Whether NAME is no project's: a session started in a home or in the projects folder may have worked anywhere."""
        return name.rstrip("/") in self.loose or bool(re.fullmatch(r"[~/].*/projects/?|/(?:home|Users)/[^/]+/?", name))

    def beneath(self, name: str, key: bool) -> bool:
        """Whether NAME, all that a record tells, may stand for a confidential checkout: a folder above one, or (a log
        line's name is the checkout's folder alone, a call row's (KEY) its whole key) one that only a glob takes. A repo
        the registry lists is itself."""
        if self.word(name) in self.known:
            return False
        parts = self.parts(name.lower())   # a key is whole; a path may lie under another root
        return any("/".join(parts[i:]) in self.above for i in range(len(parts) if name[0] in "~/" else 1)) \
            or not key and "/" not in name and any(fnmatch.fnmatchcase(name.lower(), t) for t in self.tails)

    def takes(self, line: str) -> bool:
        if not self.scopes:
            return True
        try:
            said = identity(line)
        except ValueError:
            said = None
        return self.names_open(tuple((said or {}).get(k) for k in ("project", "repo", "worktree")))

    def names_open(self, names: tuple[Any, ...], key: bool = False) -> bool:
        """Whether a record that names its project, repo and worktree so may be read; one left out is counted. KEY: the
        project is its key in the registry (a call row's), not the checkout's folder alone."""
        if not self.scopes:
            return True
        if any(n is not None and not isinstance(n, str) for n in names):
            self.left += 1
            return False
        asked = (*names, key)
        if asked not in self.seen:
            told = [n for n in names if n is not None and not self.nowhere(n)]
            self.seen[asked] = bool(told) and not any(n == SEALED or self.within(n) for n in told) \
                and not (any(told == [n] for n in names[:1]) and self.beneath(told[0], key))
        self.left += not self.seen[asked]
        return self.seen[asked]

    def slug_open(self, slug: Any, top: "str | None") -> bool:
        """names_open for a GitHub owner/name, which a repo need not share with its key or its folder: the keys the
        registry gives that address are judged too, and one confidential key closes it."""
        keys = self.keys.get(slug.lower(), []) if isinstance(slug, str) else []
        return self.names_open((slug, top, None)) and all(self.names_open((k, None, None), key=True) for k in keys)

    def rows(self, path: Path) -> Iterator[dict[str, Any]]:
        try:
            stream = open(path, encoding="utf-8", errors="replace")
        except FileNotFoundError:
            return
        except OSError as err:
            raise Refused("the log %s does not open" % path.name) from err
        with stream:
            for line in stream:
                if not line.strip() or not self.takes(line):
                    continue
                try:
                    row = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if isinstance(row, dict):
                    yield row


def number(x: Any) -> float | None:
    try:
        return x if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None
    except OverflowError:
        return None


def dicts(x: Any) -> list[dict[str, Any]]:
    return [d for d in x if isinstance(d, dict)] if isinstance(x, list) else []


def words(d: dict[str, Any], *keys: str) -> bool:
    return all(d.get(k) is None or isinstance(d.get(k), str) for k in keys)


def listed(folder: Path) -> list[Path]:
    """What FOLDER holds, by name; nothing where there is no such folder. A glob would read one that does not open as empty."""
    try:
        with os.scandir(folder) as entries:
            return sorted(folder / e.name for e in entries)
    except (FileNotFoundError, NotADirectoryError):
        return []
    except OSError as err:
        raise Refused("the log folder %s does not open" % folder.name) from err


def logs_named(folder: Path, name: str) -> list[Path]:
    """FOLDER's own log NAME, then each host folder's."""
    out = [folder / name]
    for host in listed(folder):
        try:
            os.stat(host / name)
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as err:
            raise Refused("the log folder %s does not open" % host.name) from err
        out.append(host / name)
    return out


def call_rows(path: Path) -> Iterator[dict[str, Any]]:
    try:
        with open(path, encoding="utf-8", errors="replace", newline="") as stream:
            yield from csv.DictReader(stream, strict=True)
    except FileNotFoundError:
        return
    except (OSError, csv.Error) as err:   # half a day's costs would read as cheap reviews
        raise Refused("the calls file %s does not parse" % path.name) from err


def stage_of(loop: dict[str, Any]) -> str:
    """A vendor's landing review logs no `phase`, only `review: landing` (build-review's BUILD_REVIEW_KIND)."""
    phase = loop.get("phase") or "build"
    return "landing" if loop.get("review") == "landing" else STAGES.get(phase, phase)


def reader_agent(meta: dict[str, Any]) -> str:
    """The agent name a Claude reader's call rows carry."""
    return "reviewer-high" if meta["role"] == "reviewer" and meta.get("effort") != "xhigh" else meta["role"]


def collect(folder: Path, br: Any, br_only: Path | None = None, rg_only: Path | None = None
            ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[tuple[str, str], dict[str, float]], int]:
    """(loops, gate lines, {(session, reader): its call rows summed}, lines the fence left out), of every day: which look
    of a branch came first, and what a session read, is asked of the whole log."""
    fence = Fence(br.core())
    last: dict[tuple[Any, ...], dict[str, Any]] = {}
    for f in br.dedup([br_only] if br_only else logs_named(folder, "build-review.jsonl")):
        for d in fence.rows(f):
            if d.get("kind") or not isinstance(d.get("rounds"), list) or not d.get("project") or not d.get("branch") \
                    or not words(d, "project", "branch", "session", "phase"):
                continue
            end = number(d.get("ended")) or 0
            if not end:
                continue
            key = (d["project"], d["branch"], d.get("session"), number(d.get("started")) or ("ended", end), d.get("phase") or "build")
            if key not in last or end >= (number(last[key].get("ended")) or 0):   # a reopened loop's newest line stands
                last[key] = d
    gates = []
    for f in br.dedup([rg_only] if rg_only else logs_named(folder, "review-gate.jsonl")):
        for g in fence.rows(f):
            at = br.epoch(g.get("ts"))
            if not g.get("skipped") and at and words(g, "project", "branch", "head", "merge_id"):   # one before S1 has no `items`
                gates.append(dict(g, at=at))
    sessions = {str(d.get("session")) for d in last.values() if d.get("session")}
    calls: dict[tuple[str, str], dict[str, float]] = {}
    csv.field_size_limit(2 ** 31 - 1)   # a title may be long
    # a copy through a NAS leaves AppleDouble `._<day>.csv` files, and csv before 3.11 refuses their NULs
    for f in br.dedup([f for d in logs_named(folder, "calls") for f in listed(d) if f.name.endswith(".csv") and not f.name.startswith(".")]):
        for r in call_rows(f):
            if not fence.names_open((r.get("project"), None, None), key=True):   # before any other cell is looked at
                continue
            agent = "code-review" if r.get("skill") == "code-review" or r.get("agent") == "code-reviewer" else r.get("agent")
            if r.get("session") not in sessions or agent not in ("code-review", "reviewer", "reviewer-high"):
                continue
            start, end = br.epoch(r.get("first")), br.epoch(r.get("last"))
            try:
                usd = float(r.get("cost") or 0)
            except ValueError:
                continue
            c = calls.setdefault((str(r["session"]), agent), {"usd": 0.0, "first": math.inf, "last": -math.inf})
            c["usd"] += usd
            c["first"], c["last"] = min(c["first"], start or math.inf), max(c["last"], end or -math.inf)
    return sorted(last.values(), key=lambda d: number(d.get("ended")) or 0), gates, calls, fence.left


# ---------- the looks ----------

def confirmed(row: dict[str, Any]) -> bool:
    return row.get("verdict") == "WRONG" and row.get("severity") in ("S1", "S2")


def severity_of(row: dict[str, Any]) -> Any:
    """A row's severity: the verifier's; where its block's did not read, the one the item was raised at."""
    told = [row.get("severity"), row.get("raised_severity") if row.get("matched") else None]
    return next((s for s in told if s in ("S1", "S2", "S3")), "S?")


def maybe_s1(row: dict[str, Any]) -> bool:
    """A confirmed block whose severity nobody can tell."""
    return row.get("verdict") == "WRONG" and row.get("severity") == "S?"


def class_a(row: dict[str, Any]) -> bool:
    return row.get("class") == "A" or row.get("severity") == "S1"


def raisers(row: dict[str, Any]) -> set[str]:
    return {s["role"] for s in dicts(row.get("sources")) if s.get("role") in ROLES}


def raiser_known(row: dict[str, Any]) -> bool:
    """Whether ROW says who raised it: one of the pair, or the third blind reader, whose catch is neither slot's."""
    return any(s.get("role") in ROLES + ("third-reader",) for s in dicts(row.get("sources")))


def judged(rd: dict[str, Any]) -> bool:
    """Whether a round keeps a ledger whose sent items met a verdict. A block no item paired with is a row of its own, with
    no `raised_severity`: it says nothing of the items."""
    sent = [r for r in dicts(rd.get("ledger")) if r.get("sent") and r.get("raised_severity") is not None]
    return isinstance(rd.get("ledger"), list) and (not sent or any(r.get("matched") for r in sent))


def head_of(rd: dict[str, Any]) -> str | None:
    return rd["reviewed"] if isinstance(rd.get("reviewed"), str) else None


def readers_of(rd: dict[str, Any], br: Any) -> list[dict[str, Any]]:
    """A round's readers: its own receipt, else what its `--reviewers` words name."""
    said = rd.get("reviewers")
    return dicts(rd.get("readers")) or br.readers([r for r in said if isinstance(r, str)] if isinstance(said, list) else said)


def clis_of(rd: dict[str, Any], br: Any) -> set[str]:
    """The CLIs of a round's two readers: a third blind reader beside them is no arm (third-reader-redo S1)."""
    return {str(r.get("cli") or "?") for r in readers_of(rd, br) if r.get("role") != "third-reader"}


def joined(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """ROWS of a round whose two lists no model merged, one confirmed defect both readers raised made one row of both. The
    nearest two of the readers' rows pair first (one claim before all), whatever order the rows came in."""
    def apart(i: int, j: int) -> tuple[Any, ...]:
        a, b = sorted((rows[i], rows[j]), key=lambda r: sorted(raisers(r)))
        ha, hb = str(a.get("claim_hash") or ""), str(b.get("claim_hash") or "")
        return not (ha and ha == hb), abs(a["line"] - b["line"]), a["severity"] != b["severity"], a["line"], b["line"], ha, hb, i, j

    fit = [i for i, r in enumerate(rows) if confirmed(r) and raisers(r) and number(r.get("line")) is not None]
    pairs = sorted(apart(i, j) for i, j in itertools.combinations(fit, 2) if not raisers(rows[i]) & raisers(rows[j])
                   and alike(rows[i], rows[j].get("file"), rows[j]["line"], rows[j].get("claim_hash")))
    into: dict[int, int] = {}
    for *_, i, j in pairs:
        if not {i, j} & {*into, *into.values()}:
            into[i] = j
    out = []
    for i, row in enumerate(rows):
        if i in into.values():
            continue
        row = dict(row)
        if i in into:
            o = rows[into[i]]
            row.update(spots=[(o["line"], o.get("claim_hash"))], sources=[*dicts(row["sources"]), *dicts(o["sources"])],
                       severity=min(row["severity"], o["severity"]),
                       **{"class": "A" if "A" in (row.get("class"), o.get("class")) else row.get("class")})
        out.append(row)
    return out


def looks_of(loops: list[dict[str, Any]], gates: list[dict[str, Any]], br: Any, since: float) -> tuple[list[dict[str, Any]], int]:
    """(every round with a ledger, oldest first, `narrow` marked, and `asked` where its loop ended SINCE; the rounds since
    then left out as unjudged)."""
    out, merges, unjudged = [], set(), 0
    apart = {g["merge_id"] for g in gates if g.get("opus_ok") is False and g.get("merge_id")}   # its merge model did not answer
    for d in loops:
        asked = (number(d.get("ended")) or 0) >= since
        for i, rd in enumerate(dicts(d["rounds"]), 1):
            mid = rd.get("merge_id") if isinstance(rd.get("merge_id"), str) else None
            if not isinstance(rd.get("ledger"), list) or mid and mid in merges:
                continue
            merges.add(mid)
            rows = [dict(r, severity=severity_of(r), severity_unread=r.get("severity") not in ("S1", "S2", "S3")) for r in dicts(rd["ledger"])]
            if not judged(rd):
                unjudged += asked
                continue
            readers = {}
            for r in dicts(rd.get("readers")) or [s for row in rows for s in dicts(row.get("sources"))]:
                if r.get("role") in ROLES:
                    readers.setdefault(r["role"], r)
            # a vendor's round merges its lists with no model (vendorreview's --no-model)
            two = mid in apart or any(r.get("cli") not in (None, "claude") for r in readers.values())
            out.append({"asked": asked, "stage": stage_of(d), "key": (d["project"], d["branch"]), "session": str(d.get("session")),
                        "at": number(rd.get("at")) or number(d.get("ended")) or 0, "head": head_of(rd),
                        "round": rd.get("round", i), "narrow": bool(rd.get("narrow")), "readers": readers, "rows": joined(rows) if two else rows, "all": rows,
                        "turns": dicts(rd.get("turns")), "merge_id": mid,
                        "repos": [x for x in (br.repo, d.get("repo"), d.get("worktree")) if isinstance(x, str) and x]})
    return sorted(out, key=lambda x: x["at"]), unjudged


class Lines:
    """Lines of a later look's commit mapped back to an earlier look's, one git call a question."""

    def __init__(self) -> None:
        self.kept: dict[tuple[str, ...], Any] = {}

    def ask(self, repo: str, *args: str) -> str | None:
        key = (repo, *args)
        if key not in self.kept:
            try:
                p = subprocess.run(["git", "-C", repo, *args], capture_output=True, timeout=60, stdin=subprocess.DEVNULL,
                                   env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_LITERAL_PATHSPECS="0"))
                self.kept[key] = p.stdout.decode("utf-8", "replace") if p.returncode == 0 else None
            except (OSError, ValueError, subprocess.SubprocessError):
                self.kept[key] = None
        return self.kept[key]

    def back(self, repos: list[str], old: Any, new: Any, path: Any, line: Any) -> tuple[str, int]:
        """("same", its line at OLD), ("changed", 0) or ("unread", 0) of PATH:LINE at NEW."""
        if not all(isinstance(x, str) and re.fullmatch(r"[0-9a-f]{7,64}", x) for x in (old, new)) \
                or not isinstance(path, str) or isinstance(line, bool) or not isinstance(line, int):
            return "unread", 0
        repo = next((r for r in repos if os.path.isdir(r) and all(
            self.ask(r, "cat-file", "-e", c + "^{commit}") is not None for c in (old, new))), None)
        if repo is None or self.ask(repo, "cat-file", "-e", "%s:%s" % (new, path)) is None:
            return "unread", 0
        if old == new:
            return "same", line
        # from the checkout's top, as cat-file reads PATH: REPO may be a folder below it
        diff = self.ask(repo, "diff", "-U0", "--no-color", "--no-ext-diff", "--no-renames", old, new, "--", ":(top,literal)" + path)
        if diff is None:
            return "unread", 0
        shift = 0
        for m in HUNK_RE.finditer(diff):
            gone, start, came = int(m.group(2) or 1), int(m.group(3)), int(m.group(4) or 1)
            if start <= line < start + came:
                return "changed", 0
            if line >= start + max(came, 1):   # `+start,0`: lines went after `start`, which itself did not move
                shift += gone - came
        return "same", line + shift


def spots(row: dict[str, Any]) -> list[tuple[Any, Any]]:
    """Each (line, claim hash) ROW was raised at: two of a joined row."""
    return [(row.get("line"), row.get("claim_hash")), *row.get("spots", [])]


def alike(row: dict[str, Any], file: Any, line: int, claim: Any) -> bool:
    return row.get("file") == file and any(
        bool(claim) and hashed == claim or number(at) is not None and abs(at - line) <= NEAR for at, hashed in spots(row))


def later_misses(look: dict[str, Any], later: list[dict[str, Any]], lines: Lines) -> tuple[list[tuple[dict[str, Any], set[str]]], set[int]]:
    """([(an item LATER confirmed on a line LOOK's commit already held, who of LOOK raised it)], the ids of the items git
    could not map). An item LOOK's own verifier confirmed is none, and one two later looks confirm counts once."""
    out: list[tuple[dict[str, Any], set[str]]] = []
    found: list[dict[str, Any]] = []
    unread: set[int] = set()
    for x in later:
        before = list(found)   # two items of one look are two findings, however near
        for row in filter(confirmed, x["rows"]):
            told = [(*lines.back(x["repos"], look["head"], x["head"], row.get("file"), at), claim) for at, claim in spots(row)]
            held = [(line, claim) for state, line, claim in told if state == "same"]
            if not held:
                if any(state == "unread" for state, _, _ in told):
                    unread.add(id(row))
                continue
            if any(alike(f, row["file"], line, claim) for f in before for line, claim in held):
                continue
            found.append({"file": row["file"], "line": held[0][0], "claim_hash": held[0][1], "spots": held[1:]})
            mine = [r for r in look["rows"] if any(alike(r, row["file"], line, claim) for line, claim in held)]
            if not any(confirmed(r) for r in mine):
                out.append((row, set().union(*map(raisers, mine)) if mine else set()))
    return out, unread


# ---------- the slots ----------

def times_and_costs(looks: list[dict[str, Any]], loops: list[dict[str, Any]], calls: dict[tuple[str, str], dict[str, float]],
                    br: Any) -> None:
    """`spent` on each look: {role: {minutes, alone, usd, tokens}}, each None where the records do not tell. A session's
    calls are shared over every round it read, one with no ledger and a narrow one too."""
    reads: collections.Counter[tuple[str, str]] = collections.Counter()
    verified, seen = set(), set()
    for d in loops:
        for rd in dicts(d["rounds"]):
            at = (str(d.get("session")), number(rd.get("at")), str(rd.get("round")))
            if at not in seen:
                seen.add(at)
                reads.update({(at[0], reader_agent(r)) for r in readers_of(rd, br) if r.get("role") in ROLES})
                if rd.get("raised") or any(r.get("sent") for r in dicts(rd.get("ledger"))):
                    verified.add(at[0])
    for x in looks:
        x["spent"], ends = {}, {}
        for role, meta in x["readers"].items():
            got: dict[str, float | None] = dict.fromkeys(("minutes", "alone", "usd", "tokens"))
            turns = [t for t in x["turns"] if t.get("role") in (role, role + "-continue", "reformat" if role == "reviewer" else "code-reformat")]
            secs = [number(t.get("seconds")) for t in turns]
            if turns and None not in secs:
                got["minutes"] = got["alone"] = sum(s for s in secs if s is not None) / 60
            toks = [number(v) for t in turns if isinstance(t.get("tokens"), dict) for k, v in t["tokens"].items() if k not in INSIDE]
            if any(t is not None for t in toks):
                got["tokens"] = sum(t or 0 for t in toks)
            who = x["session"], reader_agent(meta)
            c = calls.get(who) if meta.get("cli") == "claude" else None
            if c and not (who[1] == "reviewer-high" and x["session"] in verified):
                got["usd"] = c["usd"] / max(reads[who], 1)
                if reads[who] == 1 and c["last"] >= c["first"]:
                    got["minutes"], ends[role] = (c["last"] - c["first"]) / 60, c["last"]
            x["spent"][role] = got
        for role in ends:
            peers = [ends.get(p) for p in x["readers"] if p != role]
            if None not in peers:
                x["spent"][role]["alone"] = max(0.0, ends[role] - max([p for p in peers if p is not None], default=0.0)) / 60 \
                    if peers else x["spent"][role]["minutes"]


COUNTS = ("looks", "pair_looks", "raised", "sent", "unmatched", "catches", "a_catches", "s1", "unique", "unique_a", "unique_s1",
          "peer_misses", "later_misses", "misses_a", "noise", "pool", "pool_a", "unknown_s1")


def slot_table(looks: list[dict[str, Any]], lines: Lines) -> tuple[list[dict[str, Any]], int]:
    """(one row a slot, its counts and medians; the later items git could not map)."""
    by_branch = collections.defaultdict(list)
    for x in looks:
        by_branch[x["key"]].append(x)
    slots: dict[tuple[str, ...], dict[str, Any]] = {}
    unread: set[int] = set()
    for x in looks:
        if x["narrow"] or not x["asked"]:
            continue
        found = [r for r in x["rows"] if confirmed(r)]
        known = [r for r in found if raisers(r)]
        later, missed_read = later_misses(x, [y for y in by_branch[x["key"]] if y["at"] > x["at"]], lines) if x["readers"] else ([], set())
        unread |= missed_read
        for role, meta in x["readers"].items():
            key = (x["stage"], role, *(str(meta.get(k) or "-") for k in ("cli", "model", "effort")))
            s = slots.setdefault(key, dict(zip(("stage", "role", "cli", "model", "effort"), key), **dict.fromkeys(COUNTS, 0), spent=[]))
            mine = [r for r in x["rows"] if role in raisers(r)]
            got = [r for r in mine if confirmed(r)]
            only = [r for r in got if raisers(r) == {role}]
            lost = [r for r in known if role not in raisers(r)]
            after = [r for r, who in later if role not in who]
            pair = len(x["readers"]) > 1
            for name, n in (
                    ("looks", 1), ("pair_looks", pair), ("raised", len(mine)), ("sent", sum(bool(r.get("sent")) for r in mine)),
                    ("unmatched", sum(bool(r.get("sent")) and not r.get("matched") for r in mine)), ("catches", len(got)),
                    ("a_catches", sum(map(class_a, got))), ("s1", sum(r["severity"] == "S1" for r in got)),
                    ("peer_misses", len(lost)), ("later_misses", len(after)), ("misses_a", sum(map(class_a, lost + after))),
                    ("noise", sum(bool(r.get("matched")) and r.get("verdict") not in ("WRONG", "CARRIED") for r in mine)),
                    # a drop is judged on the pair's own looks: a reader alone has no peer to be unique against
                    ("unique", pair and len(only)), ("unique_a", pair and sum(map(class_a, only))),
                    ("unique_s1", pair and sum(r["severity"] == "S1" for r in only)),
                    ("pool", pair and len(known)), ("pool_a", pair and sum(map(class_a, known))),
                    ("unknown_s1", pair and sum(maybe_s1(r) or confirmed(r) and r["severity"] == "S1" and not raiser_known(r) for r in x["rows"]))):
                s[name] += n
            s["spent"].append(x["spent"][role])
    out = []
    for _, s in sorted(slots.items()):
        spent = s.pop("spent")
        for name in ("minutes", "alone", "usd", "tokens"):
            got = [v[name] for v in spent if v[name] is not None]
            s[name] = round(statistics.mean(got) if name == "usd" else statistics.median(got), 2) if got else None
            s[name + "_n"] = len(got)
        missed = s["peer_misses"] + s["later_misses"]
        s["recall"] = round(s["catches"] / (s["catches"] + missed), 3) if s["catches"] + missed else None
        s["recall_a"] = round(s["a_catches"] / (s["a_catches"] + s["misses_a"]), 3) if s["a_catches"] + s["misses_a"] else None
        s["unique_share"], s["unique_a_share"] = ([round(v, 3) for v in (k / n, *wilson(k, n))] if n else None
                                                  for k, n in ((s["unique"], s["pool"]), (s["unique_a"], s["pool_a"])))
        s["usd_per_unique_a"] = round(s["usd"] * s["pair_looks"] / s["unique_a"], 2) if s["usd"] is not None and s["unique_a"] else None
        toks = [v["tokens"] for v in spent if v["tokens"] is not None]   # by the mean, as the dollars: a median times the looks is no total
        s["tokens_per_unique_a"] = round(statistics.mean(toks) * s["pair_looks"] / s["unique_a"]) if toks and s["unique_a"] else None
        out.append(s)
    return out, len(unread)


def drop_verdict(s: dict[str, Any], rule: dict[str, float]) -> tuple[str, str]:
    if s["pair_looks"] < rule["looks"] or s["pool_a"] < rule["items"]:
        return "thin", "%d of %g looks with a peer, %d of %g pooled A-catches" % (s["pair_looks"], rule["looks"], s["pool_a"], rule["items"])
    a_high, s_high = wilson(s["unique_a"], s["pool_a"])[1] or 0.0, wilson(s["unique"], s["pool"])[1] or 0.0
    why = []
    if a_high * 100 >= rule["a"]:
        why.append("alone on up to %.0f%% of the A-catches" % (100 * a_high))
    if s_high * 100 >= rule["s"]:
        why.append("alone on up to %.0f%% of the S1/S2" % (100 * s_high))
    if s["unique_s1"]:
        why.append("%d S1 only it raised" % s["unique_s1"])
    if s["unknown_s1"]:
        why.append("%d confirmed with no known raiser or severity, an S1 or maybe one" % s["unknown_s1"])
    return ("keep", "; ".join(why)) if why else ("drop", "alone on at most %.0f%% of the A-catches and %.0f%% of the S1/S2, no S1" % (
        100 * a_high, 100 * s_high))


def effort_rank(effort: Any) -> int:
    return EFFORTS.index(effort) if effort in EFFORTS else len(EFFORTS)


def judge_slots(slots: list[dict[str, Any]], swaps: list[dict[str, Any]], rule: dict[str, float]) -> None:
    """`verdict`, `why`, `tie` and `to` on each slot; a stage and CLI's two roles are never both dropped."""
    for s in slots:
        (s["verdict"], s["why"]), s["tie"], s["to"] = drop_verdict(s, rule), "", None
    drops = collections.defaultdict(list)
    for s in slots:
        if s["verdict"] == "drop":
            drops[s["stage"], s["cli"]].append(s)
    for both in drops.values():
        if len({s["role"] for s in both}) < 2:
            continue
        # fewer readers settles that one goes; lower effort, then minutes, dollars and noise say which stays
        stays = min(both, key=lambda s: (effort_rank(s["effort"]), *(math.inf if s[k] is None else s[k] for k in ("minutes", "usd")),
                                         s["noise"] / s["looks"], s["role"]))["role"]
        for s in both:
            s["tie"] = "either reader could go: " + ORDER
            if s["role"] == stays:
                s["verdict"], s["why"] = "keep", "the other reader goes; " + s["why"]
    pairs = collections.defaultdict(list)
    for s in slots:
        if s["verdict"] in ("keep", "thin") and not s["tie"]:
            pairs[s["stage"], s["cli"]].append(s)
    for (stage, cli), of in pairs.items():
        won = [w for w in swaps if w["verdict"] == "swap" and w["incumbent"] == cli]
        arms = {role: {w["who"]: w for w in won if w["slot"] == role} for role in ROLES if any(s["role"] == role for s in of)}
        arms = {role: whos for role, whos in arms.items() if whos}
        # a drop was judged against the peer that stays, so that peer is not swapped beside it
        gone = {s["role"] for s in slots if s["verdict"] == "drop" and (s["stage"], s["cli"]) == (stage, cli)}
        for role in [r for r in arms if gone - {r}]:
            del arms[role]
            for s in of:
                if s["role"] == role:
                    s["tie"] = "an arm beat it too, but the other reader's drop goes first"
        if len(arms) > 1:   # both readers at once is the replay's `pair`, and no replay ran two arms together
            both = [w for w in won if w["slot"] == "pair" and all(w["who"] in whos for whos in arms.values())]
            if both:
                who = max(both, key=lambda w: w["gain"])["who"]
                arms = {role: {who: whos[who]} for role, whos in arms.items()}
            else:
                goes = max(arms, key=lambda role: max(w["gain"] for w in arms[role].values()))
                arms = {goes: arms[goes]}
                for s in of:
                    s["tie"] = "" if s["role"] == goes else "an arm beat it too, but no arm's pair won: the larger gain goes"
        for s in of:
            if s["role"] in arms:
                best = max(arms[s["role"]].values(), key=lambda w: w["gain"])
                s.update(verdict="swap", to=best["who"], why=best["why"], tie=best["tie"])


# ---------- the swap, from the replay ----------

def swap_rows(text: str, rule: dict[str, float]) -> list[dict[str, Any]]:
    """S3's replay.json judged anew under RULE: a row per arm and slot (each role, then the pair). BadReplay on another file."""
    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as err:
        raise BadReplay("it is no JSON") from err
    rows = dicts(data.get("slots")) if isinstance(data, dict) else []
    if not rows:
        raise BadReplay("it holds no `slots`")
    out = []
    for r in rows:
        try:
            v, c = ({k: number(r[who][k]) for k in ("caught", "alone", "noise", "minutes")} for who in ("arm", "claude"))
            if any(x[k] is None for x in (v, c) for k in ("caught", "alone", "noise")):   # `minutes` may be unread
                raise ValueError("a count is no number")
            commits, pool, wall, both = (int(r[k]) for k in ("commits", "pool", "wall_missed", "splits_open"))
            gain, apart = (v["caught"] - c["caught"]) / max(pool, 1), v["alone"] + c["alone"]
            noise, minutes = (v["noise"], c["noise"]), (v["minutes"], c["minutes"])
            who, slot, ran = str(r["who"]), str(r["slot"]), [str(x) for x in r["ran"]]
        except (KeyError, TypeError, ValueError, OverflowError) as err:
            raise BadReplay("a slot of it does not read (%s)" % type(err).__name__) from err
        low = gain - 1.96 * math.sqrt(max(apart - gain * gain * pool, 0)) / max(pool, 1)   # the paired difference, 95%
        why, tie = [], ""
        if commits < rule["commits"] or pool < rule["pool"] or both:
            verdict = "thin"
            why.append("%d of %g commits, %d of %g pooled items%s" % (
                commits, rule["commits"], pool, rule["pool"], ", %d splits open" % both if both else ""))
        else:
            if -gain * 100 > rule["margin"] + 1e-9:
                why.append("recall %.0f points under" % (-100 * gain))
            if wall:
                why.append("missed %d S1 both readers raised" % wall)
            if noise[0] > rule["noise"] * noise[1]:
                why.append("noise %g against %g" % noise)
            if minutes[0] is None or minutes[1] is None or minutes[0] > rule["minutes"] * minutes[1]:
                why.append("minutes %s against %s" % tuple("unread" if m is None else "%.1f" % m for m in minutes))
            verdict = "keep" if why else "swap"
            # every replay arm is another CLI's than the incumbent's, so inside the margin the incumbent stands
            if not why and low <= 0:
                verdict, tie = "keep", ORDER
                why.append("a tie: recall %+.0f points, its lower bound %+.0f, and another CLI's" % (100 * gain, 100 * low))
            elif not why:
                why.append("recall %+.0f points, its lower bound %+.0f" % (100 * gain, 100 * low))
        out.append({"who": who, "slot": slot, "incumbent": "claude", "ran": ran, "commits": commits, "pool": pool, "gain": round(gain, 3),
                    "low": round(low, 3), "verdict": verdict, "why": "; ".join(why), "tie": tie})
    return out


# ---------- the reference look ----------

def _finalize_ref_rows(out: dict[str, dict[str, Any]], by_builder: dict[str, dict[str, Any]],
                       aud_builders: dict[str, set[str]], unheard: collections.Counter[str],
                       unheard_b: collections.Counter[str], rule: dict[str, float]
                       ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    for t in out.values():
        t["a_upper"], high = poisson_upper(t["a"], t["landings"]), poisson_upper(t["audited_a"], t["audited"])
        t["audited_a_upper"] = high
        t["audited_unscored"] = unheard[t["arm"]]   # each sent items on: a sample without them leans to a credit
        bs = sorted(aud_builders[t["arm"]])
        t["builders"] = bs
        t["builder"] = bs[0] if len(bs) == 1 and bs[0] in ("claude", "codex", "antigravity") else None
        t["verdict"] = "thin" if t["audited"] < rule["looks"] else "credit" if high is not None and high < rule["credit"] \
            and not t["audited_s1"] and not t["audited_unscored"] else "read"
    for bt in by_builder.values():
        bt["a_upper"], high = poisson_upper(bt["a"], bt["landings"]), poisson_upper(bt["audited_a"], bt["audited"])
        bt["audited_a_upper"] = high
        bt["audited_unscored"] = unheard_b[bt["builder"]]
        bt["verdict"] = "thin" if bt["audited"] < rule["looks"] else "credit" if high is not None and high < rule["credit"] \
            and not bt["audited_s1"] and not bt["audited_unscored"] else "read"
    return [out[k] for k in sorted(out)], [by_builder[k] for k in sorted(by_builder)]


def reference(loops: list[dict[str, Any]], looks: list[dict[str, Any]], gates: list[dict[str, Any]], rule: dict[str, float], br: Any,
              since: float) -> tuple[list[dict[str, Any]], dict[str, int], list[dict[str, Any]]]:
    """(what a branch's first landing look confirmed after a clean build loop, by the CLI that read the build; the landings
    left out, by why: `vendor`, one read them, and every row has one judge (rank.py's table B); `attended`, a person's loop
    read the branch in between; `unscored`, the first look's gate sent items on and no round says what became of them;
    plus the same reference roll-up grouped by builder family for `wharf-runs/builder-oversight`)."""
    gates = [g for g in gates if g.get("phase") == "finish"]
    landings = [d for d in loops if stage_of(d) == "landing"]
    audited = {g["merge_id"] for g in gates if g.get("audit") is True and g.get("merge_id")}
    known = {(x["key"], x["head"]) for x in looks if x["stage"] == "landing"} | {
        ((d["project"], d["branch"]), head_of(r)) for d in landings for r in dicts(d["rounds"])}
    known |= {r["merge_id"] for d in landings for r in dicts(d["rounds"]) if isinstance(r.get("merge_id"), str)}
    scored = {k for x in looks if x["stage"] == "landing" for k in ((x["key"], x["head"]), x["merge_id"])}
    first: dict[Any, dict[str, Any]] = {}
    # a gate line that sent nothing on, of a landing that keeps no round, is a look that confirmed nothing; one that sent
    # items on and has no round that was judged is unscored
    alone = []
    for g in [g for g in gates if isinstance(g.get("items"), list)]:
        sent, key = any(br.sent(i) for i in dicts(g["items"])), (g.get("project"), g.get("branch"))
        if not {(key, g.get("head")), g.get("merge_id") or key} & (scored if sent else known):
            alone.append({"key": key, "at": g["at"], "rows": [], "merge_id": g.get("merge_id"), "asked": g["at"] >= since,
                          "readers": dict(enumerate(dicts(g.get("readers")))), "unscored": sent})
    for x in sorted([x for x in looks if x["stage"] == "landing"] + alone, key=lambda x: x["at"]):
        first.setdefault(x["key"], x)
    # a landing round with no ledger (before S1, or unjudged), or a gate line of then, came first: the look after its fixes
    # is no reference
    begun: dict[Any, float] = collections.defaultdict(lambda: math.inf)
    for key, at in [((d["project"], d["branch"]), number(r.get("at")) or 0) for d in landings for r in dicts(d["rounds"])] + [
            ((g.get("project"), g.get("branch")), g["at"]) for g in gates if not isinstance(g.get("items"), list)]:
        begun[key] = min(at, begun[key])
    built: dict[Any, list[dict[str, Any]]] = collections.defaultdict(list)
    for x in looks:
        if x["stage"] == "build":
            built[x["key"]].append(x)
    out: dict[str, dict[str, Any]] = {}
    by_builder: dict[str, dict[str, Any]] = {}
    aud_builders: dict[str, set[str]] = collections.defaultdict(set)
    left = {"vendor": 0, "attended": 0, "unscored": 0}
    unheard: collections.Counter[str] = collections.Counter()   # an arm's audited landings that nobody can score
    unheard_b: collections.Counter[str] = collections.Counter()   # and a builder family's
    for key, x in first.items():
        builds = [d for d in loops if (d["project"], d["branch"]) == key and stage_of(d) == "build" and (number(d.get("ended")) or 0) <= x["at"]]
        build = builds[-1] if builds else {}   # the newest: a loop that ended at its cap after a clean one is what landed
        rounds = dicts(build.get("rounds"))
        if build.get("outcome") != "clean" or not rounds or x.get("narrow") or not x["asked"] or x["at"] > begun[key]:
            continue
        if any(r.get("cli") not in (None, "claude") for r in x["readers"].values()):
            left["vendor"] += 1
            continue
        if any((d["project"], d["branch"]) == key and stage_of(d) == "attended" and build["ended"] <= d["ended"] <= x["at"] for d in loops):
            left["attended"] += 1
            continue
        own = clis_of(rounds[-1], br)
        arm = "+".join(sorted(own)) or str(build.get("agent") or "no reader named")
        raw_agent = build.get("agent")
        builder = (raw_agent if raw_agent in ("claude", "codex", "antigravity")
                   else ("claude" if raw_agent is None and own == {"claude"} else None))
        is_aud = x.get("merge_id") in audited
        if x.get("unscored"):
            left["unscored"] += 1
            if is_aud:
                unheard[arm] += 1
                aud_builders[arm].add(builder or "unknown")
                if builder:
                    unheard_b[builder] += 1
            continue
        t = out.setdefault(arm, dict(arm=arm, landings=0, any=0, s12=0, a=0, s1=0, shared=0, shared_s12=0, build_s12=0, audited=0, audited_a=0, audited_s1=0))
        got = [r for r in x["rows"] if confirmed(r)]
        a, s1 = sum(map(class_a, got)), sum(r["severity"] == "S1" for r in got)
        aud_s1_inc = s1 + sum(map(maybe_s1, x["rows"]))
        # every build loop's, one that ended at its cap included; no share where a round has no ledger (it found nobody
        # knows what) or another CLI read it (the row is this arm's)
        told = all(judged(r) and clis_of(r, br) <= own for d in builds for r in dicts(d["rounds"]))
        for name, n in (("landings", 1), ("any", bool(got)), ("s12", len(got)), ("a", a), ("s1", s1),
                        ("shared", told), ("shared_s12", told and len(got)),
                        ("build_s12", told and sum(confirmed(r) for y in built[key] if y["at"] <= x["at"] for r in y["rows"]))):
            t[name] += n
        if is_aud:
            t["audited"], t["audited_a"], t["audited_s1"] = t["audited"] + 1, t["audited_a"] + a, t["audited_s1"] + aud_s1_inc
            aud_builders[arm].add(builder or "unknown")
        if builder:
            bt = by_builder.setdefault(builder, dict(builder=builder, landings=0, any=0, s12=0, a=0, s1=0,
                                                     audited=0, audited_a=0, audited_s1=0))
            for name, n in (("landings", 1), ("any", bool(got)), ("s12", len(got)), ("a", a), ("s1", s1)):
                bt[name] += n
            if is_aud:
                bt["audited"], bt["audited_a"], bt["audited_s1"] = bt["audited"] + 1, bt["audited_a"] + a, bt["audited_s1"] + aud_s1_inc
    table, btable = _finalize_ref_rows(out, by_builder, aud_builders, unheard, unheard_b, rule)
    return table, left, btable


def score(folder: Path, br: Any, rule: dict[str, float], since: float, replay: str | None = None, br_only: Path | None = None,
          rg_only: Path | None = None) -> dict[str, Any]:
    """The whole read, as `--json` prints it. BR: build-review's own core, epoch, dedup, readers, sent and --repo."""
    swaps = [] if replay is None else swap_rows(replay, rule)
    loops, gates, calls, fenced = collect(folder, br, br_only, rg_only)
    looks, unjudged = looks_of(loops, gates, br, since)
    times_and_costs(looks, loops, calls, br)
    slots, unread = slot_table(looks, Lines())
    judge_slots(slots, swaps, rule)
    asked = [x for x in looks if x["asked"]]
    whole = [x for x in asked if not x["narrow"]]
    rows = [r for x in whole for r in x["all"]]
    table, left, btable = reference(loops, looks, gates, rule, br, since)
    return {"rule": rule, "looks": len(whole), "narrow": len(asked) - len(whole), "slots": slots,
            "reference": table, "reference_builders": btable, "swaps": swaps,
            "sent": sum(bool(r.get("sent")) and r.get("raised_severity") is not None for r in rows),
            "unmatched": sum(bool(r.get("sent")) and not r.get("matched") and r.get("raised_severity") is not None for r in rows),
            "unknown_raiser": sum(confirmed(r) and not raiser_known(r) for r in rows),
            "severity_unread": sum(r.get("verdict") == "WRONG" and r["severity_unread"] for r in rows),
            "left_out": {"unjudged": unjudged, "unread_lines": unread, "fenced": fenced, **{k + "_landings": n for k, n in left.items()}}}


# ---------- the text ----------

def cell(x: Any, form: str = "%.1f") -> str:
    return "-" if x is None else form % x


def render(d: dict[str, Any], money: Any) -> str:
    """The tables as text; MONEY is build-review's list-and-effective form of a cost."""
    def share(k: int, n: int, s: list[float] | None) -> str:
        return "%d of %d: %.0f%% (%.0f-%.0f)" % (k, n, *(100 * v for v in s)) if s else "-"

    out = ["Readers over %d looks (rule: %s)" % (d["looks"], rule_text(d["rule"])), "",
           "| Stage, reader | Looks | Catches a look | S1 | Only it, of S1/S2 | Only it, of A-catches | Missed: peer, later | Recall | "
           "Recall A | Noise a look | Min | Min alone | Cost a look | Verdict |", "| " + " | ".join(["---"] * 14) + " |"]
    for s in d["slots"]:
        cost = money(s["usd"]) if s["usd"] is not None else "%.1fM tokens" % (s["tokens"] / 1e6) if s["tokens"] is not None else "-"
        out.append("| %s, %s %s %s %s | %d | %.2f | %d | %s | %s | %d, %d | %s | %s | %.1f | %s | %s | %s | %s: %s%s |" % (
            s["stage"], s["role"], s["cli"], s["model"], s["effort"], s["looks"], s["catches"] / s["looks"], s["s1"],
            share(s["unique"], s["pool"], s["unique_share"]), share(s["unique_a"], s["pool_a"], s["unique_a_share"]),
            s["peer_misses"], s["later_misses"], *(cell(s[k] and 100 * s[k], "%.0f%%") for k in ("recall", "recall_a")),
            s["noise"] / s["looks"], cell(s["minutes"]), cell(s["alone"]), cost,
            s["verdict"] + (" for " + s["to"] if s["to"] else ""), s["why"], " [%s]" % s["tie"] if s["tie"] else ""))
    out += ["", "What the landing's first look confirmed after a clean build loop, by who read the build:", "",
            "| Build read by | Landings | S1/S2 a landing | A-catches a landing (95% upper) | Landings with any | Build's share of S1/S2 | "
            "Audited | Verdict |", "| " + " | ".join(["---"] * 8) + " |"]
    for t in d["reference"]:
        n, total = t["landings"], t["shared_s12"] + t["build_s12"]
        share_of = "%.0f%% (%d landings)" % (100 * t["build_s12"] / total, t["shared"]) if total else "-"
        out.append("| %s | %d | %.2f | %.2f (%.2f) | %d | %s | %d | %s |" % (
            t["arm"], n, t["s12"] / n, t["a"] / n, t["a_upper"], t["any"], share_of,
            t["audited"], t["verdict"]))
    if d["swaps"]:
        out += ["", "The replay's arms against the Claude reader each would replace:", "", "| Arm, slot | Commits | Items | Recall gain (low) | Verdict |",
                "| --- | --- | --- | --- | --- |"]
        out += ["| %s, %s | %d | %d | %+.0f (%+.0f) | %s: %s%s |" % (
            w["who"], w["slot"], w["commits"], w["pool"], 100 * w["gain"], 100 * w["low"], w["verdict"], w["why"],
            " [%s]" % w["tie"] if w["tie"] else "") for w in d["swaps"]]
    left = d["left_out"]
    out += ["", "Unmatched: %d of %d sent items met no verdict (%s); %d confirmed with no known raiser, %d at a severity that did not read. Left out: %d rounds unjudged, "
            "%d later items on a line git could not map, %d log lines the scope fence holds, %d landings a vendor read, "
            "%d an attended loop read first, %d with no record of what their items came to." % (
                d["unmatched"], d["sent"], cell(100 * d["unmatched"] / d["sent"] if d["sent"] else None, "%.0f%%"), d["unknown_raiser"], d["severity_unread"],
                left["unjudged"], left["unread_lines"], left["fenced"], left["vendor_landings"], left["attended_landings"], left["unscored_landings"])]
    return "\n".join(out)
