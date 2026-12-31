"""ops land — the desk follows each bug it labelled takeable to its close (the issue loop's S7,
docs/issue-loop-2026-11-21.md, R9, R11, R17), and `ops arm`, the switch every desk write waits on. Loaded by
lighthouse's bin/ops, which hands itself in as `o`: its GitHub reads and writes (gh_json, gh_lines, gh_write,
Refused), its fences (place_of, repo_fenced), its host rule (ops_host), its state files and the core (`o.common`).
Nothing here runs on its own.

One pass (`land(o)`): every bug classify-state.json's `cand` holds as labelled joins ops-land.json, a bug a key; for
each still open, its target judged against this pass's read of the registry (a target place_of refuses, or an issue
in a repo fenced here, is held and never touched):
  taken     the issue carries ops:auto (S10's starter swapped the label): a comment says so
  linked    the fix's pull request, found by its head branch's topic (S10's bl-bug-<n>-<slug>, never a fork's
            branch, never one made before the bug was labelled: an older one is another bug's of that number),
            labelled ops:auto (the open-PR cap's count, R17) and its link commented on the issue
  cost      the list USD every host's day CSVs in plumb's usage data hold for its branch, its growth written to the
            verdict log as an `amends` row (run_cost_usd, which week_cap sums: R17)
  closed    R9's three facts read back: the pull request merged, its landed commit on the base branch (GitHub's
            compare, read-only: no clone is fetched), and check.yml's newest scheduled run on that branch whose head
            holds it, made after the merge, green on every part (run_proof); the head's own check is never read
  reopened  after a close, the newest scheduled run failed and its range — past the head of the newest green run
            before it, up to its own head — holds the landed commit (R9's main-red naming the merge); a later green
            must then be newer than that red. The close's own green holds the merge, so only a rerun of that run
            that fails reopens; a later night's red starts past it
  failed    the pull request closed unmerged, or none came FAIL_NO_PR days after the bug was taken: a digest comment
            and ops:failed, never tried again (R11)
  given back  ops:auto gone and ops:takeable back (S10 gave the label back after a seed or dispatch that failed): the
            clock of the take is cleared, as no attempt ran; ops:auto gone with neither label back, the attempt failed
  gone      closed or reopened by a person, moved, or, with no pull request, carrying neither ops:takeable nor
            ops:auto (classify took the label back, or a person did): the desk follows it no further, until classify
            labels it again where no attempt ran (no take, no pull request). S10 adds ops:auto before it takes
            ops:takeable off, so the swap never reads as neither
  riders    (S23) the merged pull request's body names other bugs of the lead's logbook on `Covers: <ref>[ [<key>]]` or
            `Duplicate: <ref> of <lead ref>` lines: on the lead's own proof each one the starter's marker comment on
            the lead (RIDERS_MARK, the seed branch's, the machine account's or the owner's) lists, still open, on the
            lead's target and naming the lead's file in its `Where:`, joins the followed set as the lead's rider and
            closes with its own comment (completed, or duplicate naming the lead), watched for a reopen as the lead
            is; at most helm/bug-group-max of them (`ride`). The lead itself closes only once each named ref is
            settled: closed, its close spent, or refused for good; an unread one, or a cap that does not read, waits
            for the next pass. A `Left:` one, one the body does not name, or one the marker does not list stays open.
            A curated commit keeps a claim in its key form (`Covers: issue [<key>]`, `Duplicate: issue [<key>] of
            issue [<lead key>]`, `Left: issue [<key>] — why`): the marker's `Rider: <ref> [<key>]` lines resolve it
            (claim-lines-edges), the lead's own head its key; a key neither maps names no rider at all (`claims`)
  hand      (hand-seed-close) a fix seeded by hand, its branch no bl-bug topic, names its own logbook bug on one
            `Lead: <ref> [<key>]` line, which wharf's `pr ready` writes from the seed brief: a merged pull request of
            a registry target, the machine account's or the owner's, with exactly one such line, joins that bug to the
            followed set as a lead already linked, its key checked against the issue's head (`hand`), and from there
            it closes on R9's proof and is watched for a reopen as any lead is. Only a target the registry routes to
            the logbook is read, after the followed bugs, and a body whose `Left:` names that bug joins nothing
  covers    (S27) any other merged pull request of those targets, whoever started its run: each logbook bug its body
            names `Covers: issue [<key>]` (or by ref) that the desk does not follow already joins the same way and closes
            on the same proof, comment and reopen watch. Each target's own cursor (ops-land.json's `covers`) says where
            the last look ended, so a desk that was off misses none (`covers`)
  judged    (S28) a bug whose fix `ops judge` names by its commit joins the same way (`follow`); a comment on it after
            the judge's read ends that, as if no fix had been named (`reworded`), as does a close or reopen not the desk's, and a merged pull request that names
            the bug itself (a Lead or a Covers line, a lead's rider) takes its place (`guess`)
Every write is the machine account's gh, armed only (`ops arm`), each named and made once. A comment is posted only
after the issue's comments were read for its marker, so a POST whose reply was lost, or a pass that died before its
state was saved, never posts twice; a close or reopen whose reply was lost is the desk's when the issue reads so. A
failed write is tried on the next pass, then once every WRITE_RETRY, and WRITE_DAYS after its first failure it is spent:
one `spent` row, which the digest counts. Unarmed, a `would` row says what it would write, once. A wait, a hold or an
unread read is one row when it changes, never one each pass; one bug's crash is its own `unread` row, never the pass's
end; the state is saved after each bug, and a pass stops taking bugs LAND_DEADLINE in. A bug that ended after an
attempt is kept LAND_KEEP_DAYS, then as a tombstone while classify still holds it labelled, so it is never taken up
again. Two followed bugs with one number aimed at one target (a logbook's and a project tracker's) share the topic:
each then links only a pull request whose body names its issue, and no pull request another followed bug linked; one
with none is held, never failed, as nothing writes that line yet (docs/todo-parked-2026-12-27.md [il-twin-issue]).
"""
import contextlib
import csv
import datetime
import fcntl
import hashlib
import json
import os
import re
import secrets
import sys
import time
from pathlib import Path
from typing import Any, Iterator, Optional

# the last line of a comment of `ops bound`'s: `moved`, `expired` or `pruned`, and when (lib/ops_bound.py, MARK)
BOUND_MARK = re.compile(r"<!-- ops-bound: (moved|expired|pruned) (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) -->")
# days after a bug was taken (ops:auto) with no pull request: the attempt failed. Counted from the desk's first sight of
# ops:auto, which S10's starter puts on before its seed, so the run's wait in the fleet queue is inside it, and a fix at
# normal priority waits behind everything a person started: two weeks, not days (the build review, round 1)
FAIL_NO_PR = 14
PR_PAGES = 10             # pages of a target's pull requests one search reads, newest first, back to the bug's label
PR_SLACK = 600            # s a fix's pull request may read as made before its bug's label (two clocks)
MARK = "<!-- ops-desk: %s %s -->"   # a comment's own marker (the bug's key, the write's name), read back before a post
WRITE_RETRY = 3600        # s between tries of a write that failed twice
WRITE_DAYS = 2            # days a failed write is tried, from its first failure: then it is spent
LAND_DEADLINE = 300       # s a pass takes bugs: one still out then is followed on the next pass
REOPEN_DAYS = 7           # days after a close the desk still watches main for a red over the merge
LAND_KEEP_DAYS = 30       # days a closed, failed or gone bug stays in ops-land.json
RUNS_READ = 20            # scheduled runs one proof reads, newest first
# The parts of main's scheduled check (check.yml's `check` matrix on a schedule, nightly-split and mac-light): a run
# proves only when one shape is whole, each part green. lighthouse's tests/ops.sh holds this to check.yml's matrix.
PART_SHAPES = (("check (nightly 1/3)", "check (nightly 2/3)", "check (nightly 3/3)"),
               ("check (nightly the macOS share)", "nightly-linux"))
PART_PREFIXES = ("check (nightly ", "nightly-linux")
ENDED = ("closed", "failed", "gone")
# S23: a fix's pull request body names the related bugs its run fixed (`Covers: <ref>[ [<key>]]`, the brief's `Rider:`
# line's text after `Covers: `) or found one defect with the lead (`Duplicate: <ref> of <lead ref>`), each at column 0;
# refs are `<owner>/<name>#<n>` alone (CLAIM_EXACT, below, with their key forms). RIDER_LINE is the one form of a
# carried rider: the seed brief's `Rider:` lines and the starter's marker comment's. The lander (wharf-runs'
# autofinish) reads the same `Covers:` form, key optional, and this file's marker_riders
RIDER_LINE = re.compile(r"^Rider:[ \t]*([\w.-]+/[\w.-]+)#([1-9]\d*)(?:[ \t]*\[([\w-]{1,24})\])?[ \t]*$", re.M)
# claim-lines-edges: the shapes `claims` reads, wharf's pr (CLAIM_REF, CLAIM_KEY, LEFT_*, CLAIM_ANY) mirrored. A curated
# or prepared commit cannot carry a ref (the publish gate's message scan refuses one), so a claim may stand in its key
# form, resolved here through the marker's Rider lines; pr ready writes one it could not resolve as it stands
_REF, _KEY = r"([\w.-]+/[\w.-]+)#([1-9]\d*)", r"\[([\w-]{1,24})\]"
CLAIM_EXACT = re.compile(r"^(Covers|Duplicate):[ \t]*(?:" + _REF + r"(?:[ \t]*" + _KEY + r")?|issue[ \t]*" + _KEY + r")"
                         r"(?:[ \t]+of[ \t]+(?:" + _REF + r"|issue[ \t]*" + _KEY + r"))?[ \t]*$")
# any column-0 claim line naming a ref or a key, `Left:` and a malformed one included: it decides each bug CLAIM_HEAD,
# the list right after its keyword, names (`Left: a#6, a#7 — why`), never one its why or a Duplicate's `of` names
CLAIM_ANY = re.compile(r"^(?:Covers|Duplicate|Left):[ \t]*(?:" + _REF + r"|issue[ \t]*" + _KEY + r")")
_ITEM = r"(?:" + _REF + r"(?:[ \t]*" + _KEY + r")?|(?:issue[ \t]*)?" + _KEY + r")"
CLAIM_HEAD = re.compile(r"^(?:Covers|Duplicate|Left):[ \t]*" + _ITEM + r"(?:(?:[ \t]*,[ \t]*(?:and[ \t]+)?|[ \t]+and[ \t]+)"
                        + _ITEM + r")*")
# hand-seed-close: a hand-seeded fix's own bug, wharf's pr own_bug(): the ref and the bug's key, both required
LEAD_LINE = re.compile(r"^Lead:[ \t]*" + _REF + r"[ \t]*" + _KEY + r"[ \t]*$")
HAND_DAYS = 7             # days after its merge a hand-seeded fix's pull request is still looked for
HAND_PAGE = 30            # a target's pull requests one look reads, the most recently updated first
HAND_BUDGET = 60          # s the hand look has at least, after the followed bugs took the pass's LAND_DEADLINE
COVERS_PAGES = 20         # S27: pages of HAND_PAGE one look for `Covers:` lines reads back to its cursor
COVERS_LAP = 3600         # s the cursor stays behind the newest merge read: a list may show a merge late
COVERS_WAIT = 2 * 86400   # s a merged body whose bugs do not read is asked again, COVERS_TRIES looks at least; then
COVERS_TRIES = 3          # what did not read is refused (a desk that was off spends no try)
COVERS_BODIES = 20        # s a look has at least for the bodies, after a slow list
COVERS_LINE = re.compile(r"^Covers:", re.M)
TOPIC = re.compile(r"claude/[^/]+/\d{4}-\d{2}-\d{2}-(.+)$")   # wharf's pr TOPIC_RE; `bl-bug-` first is a starter's fix
# the starter's marker comment on a lead whose start carries riders (helm's backlog_start, riders_comment): this line,
# naming the seed branch, then one RIDER_LINE each. Only the machine account's or the owner's counts
RIDERS_MARK = re.compile(r"^<!-- helm-riders: (claude/[\w.-]+/[\w./-]+) -->[ \t]*$", re.M)
GROUP_KEY, GROUP_MAX = "helm/bug-group-max", 4   # helm's limit: the riders one start carries, so one fix closes
# S23: the first parts of a repo path a Where may name with no extension (`modules/helm/bin/backlog`); any other word
# with a `/` names a file only when its last part has one (`Mac/Linux`, `and/or`, `S10/S19` name none)
WHERE_ROOTS = ("modules", "docs", "bin", "lib", "libexec", "hooks", "tests", "scripts", "src", "settings",
               ".github", ".circleci", ".claude")


def state_file(o):
    return o.common.LOG_DIR / "ops-land.json"


def log_file(o):
    return o.common.LOG_DIR / "ops-land.jsonl"


def run_order(run):
    return int(run.get("run_number") or 0), int(run.get("run_attempt") or 1)


def whole_line(jobs):
    """True when a run's jobs hold PART_SHAPES' first shape, the whole line's three parts (each run, whatever its
    conclusion): Sunday's, which a weekday's split (the macOS share and nightly-linux) is not."""
    pn = {str(j.get("name") or "") for j in jobs if j.get("conclusion") != "skipped"}
    return all(any(n == p or n.startswith(p + " (") for n in pn) for p in PART_SHAPES[0])


def run_proof(run, jobs):
    """None when scheduled run `run` (its jobs `jobs`) proves a tree whole, else why not: it concluded success, no job
    carried another commit's green (`check (carried)`), and where its jobs are nightly parts (PART_PREFIXES) one of
    PART_SHAPES is whole, each part green; in a repo whose run has no parts, every job green or skipped, one green."""
    if run.get("conclusion") != "success":
        return "it concluded %s" % run.get("conclusion")
    if not jobs:
        return "no job read"
    names = [str(j.get("name") or "") for j in jobs]
    if any("(carried)" in n for n in names):
        return "a carried green: no suite ran on its tree"
    # a job skipped by its own `if:` was never meant to run that night (Sunday's nightly-plan and nightly-linux, every
    # night's with the Linux share off): no part, as main_check reads it; a part a shape needs and lacks is still missing
    parts = [j for j, n in zip(jobs, names) if n.startswith(PART_PREFIXES) and j.get("conclusion") != "skipped"]
    if not parts:
        bad = sorted(n for j, n in zip(jobs, names) if j.get("conclusion") not in ("success", "skipped"))
        if bad:
            return "%s did not pass" % ", ".join(bad)
        return None if any(j.get("conclusion") == "success" for j in jobs) else "no job passed"
    pn = {str(j.get("name")) for j in parts}
    if not any(all(any(n == p or n.startswith(p + " (") for n in pn) for p in shape) for shape in PART_SHAPES):
        return "a nightly part is missing (its parts: %s)" % ", ".join(sorted(pn))
    bad = sorted(str(j.get("name")) for j in parts if j.get("conclusion") != "success")
    return "%s did not pass" % ", ".join(bad) if bad else None


class GitHub:
    """The pass's reads of one target, each answered once a pass (`memo`)."""

    def __init__(self, o):
        self.o, self.memo = o, {}

    def fix_pr(self, tslug, number, since, skip=(), ref=None):
        """The newest pull request of `tslug` whose head branch carries the fix's topic, `bl-bug-<n>`, from the repo
        itself (never a fork's branch of that name), made since `since` (the bug's label, less PR_SLACK: an older one
        is an earlier bug's of that number, a pruned one's or another tracker's), none of `skip` (linked by another
        bug, on more than the judge's guess: S28), and where `ref` is given (an issue's slug), one whose body names that issue; or None. Newest first, page
        by page, until a page reaches past `since`, PR_PAGES at most."""
        rx = re.compile(r"(?:^|[/-])bl-bug-%d(?:-|$)" % int(number))
        names = re.compile(r"(?<![\w/.-])%s#%d(?!\d)|/%s/issues/%d(?!\d)" % (re.escape(ref), int(number), re.escape(ref), int(number))) if ref else None
        floor, hits = since - PR_SLACK, []
        for page in range(1, PR_PAGES + 1):
            prs = self.o.gh_lines("repos/%s/pulls?state=all&sort=created&direction=desc&per_page=100&page=%d" % (tslug, page), paginate=False)
            hits += [p for p in prs if rx.search(str((p.get("head") or {}).get("ref") or "")) and p.get("number") not in skip
                     and (self.o.epoch(p.get("created_at")) or 0) >= floor
                     and str(((p.get("head") or {}).get("repo") or {}).get("full_name") or "").lower() == tslug.lower()
                     and (names is None or names.search(str(p.get("body") or "")))]
            oldest = min(((self.o.epoch(p.get("created_at")) or 0) for p in prs), default=0)
            if len(prs) < 100 or oldest < floor:
                break
        return max(hits, key=lambda p: p.get("number") or 0) if hits else None

    def holds(self, tslug, sha, head):
        """True when commit `sha` is `head` or an ancestor of it (GitHub's compare), False when it is not, None when
        the compare did not read. `head` a sha or a branch."""
        k = ("holds", tslug, sha, head)
        if k not in self.memo:
            try:
                d = self.o.gh_json("repos/%s/compare/%s...%s" % (tslug, sha, head), jq="{status: .status}")
                st = d.get("status") if isinstance(d, dict) else None
                self.memo[k] = st in ("ahead", "identical") if st in ("ahead", "identical", "behind", "diverged") else None
            except self.o.Refused:
                self.memo[k] = None
        return self.memo[k]

    def recent_prs(self, tslug, state="closed", page=1, fresh=False):
        """One page of the pull requests of `tslug` in STATE, HAND_PAGE, the most recently updated first; Refused unread.
        FRESH reads it anew and keeps the pass's pages as they were: one page of a later moment among them could hide
        what moved between two pages from a second key on that repo."""
        k = ("pulls", tslug, state, page)
        if not fresh and k in self.memo:
            return self.memo[k]
        got = self.o.gh_lines("repos/%s/pulls?state=%s&sort=updated&direction=desc&per_page=%d%s" % (
            tslug, state, HAND_PAGE, "&page=%d" % page if page > 1 else ""), paginate=False)
        return got if fresh else self.memo.setdefault(k, got)

    def reopened_at(self, slug, n):
        """When issue N of SLUG was last reopened, 0 for never; Refused unread."""
        return max([self.o.epoch(e.get("created_at")) or 0 for e in self.o.gh_lines(
            "repos/%s/issues/%d/events?per_page=100" % (slug, n)) if e.get("event") == "reopened"], default=0)

    def merged_since(self, tslug, since, page, seen, deadline):
        """([pull request], next page or None, newest update): those of `tslug` merged at or after `since`, oldest merge
        first. A merge is an update, so the page whose oldest update is before `since` is the last. A look ends after
        COVERS_PAGES pages or past the deadline, and names the page the next one goes on from (PAGE): what was updated
        since then (SEEN, that look's newest update) is on the first pages, read again before the jump. The list is of
        every state: one closed or reopened meanwhile moves to its front, so the rest only ever moves to later pages.
        The deadline cuts no look before it read PAGE itself, however many pages of new updates stand before it, so each
        look goes further than the last. A whole look of several pages reads page 1 again at its end."""
        got, at, reads, newest = {}, 1, 0, seen or 0
        while True:
            if reads == COVERS_PAGES or (at > (page or 1) and deadline is not None and time.monotonic() > deadline):
                break
            prs, reads = self.recent_prs(tslug, "all", at), reads + 1
            got.update({p.get("number"): p for p in prs})
            ups = [self.o.epoch(p.get("updated_at")) or 0 for p in prs]
            newest = max([newest] + ups)
            if len(prs) < HAND_PAGE or min(ups) < since:
                if reads > 1:
                    got.update({p.get("number"): p for p in self.recent_prs(tslug, "all", fresh=True)})
                at = None
                break
            at = max(at + 1, page) if page and min(ups) < (seen or 0) else at + 1
        return sorted((p for p in got.values() if (self.o.epoch(p.get("merged_at")) or 0) >= since),
                      key=lambda p: (self.o.epoch(p.get("merged_at")), p.get("number"))), at, newest

    def open_bugs(self, log):
        """[(n, head's fields)] of LOG's open `bug` issues, read once a pass; Refused unread."""
        k = ("bugs", log)
        if k not in self.memo:
            self.memo[k] = [(i.get("number"), head_fields(i.get("body")) or {}) for i in self.o.gh_lines(
                "repos/%s/issues?state=open&labels=bug&per_page=100" % log) if "pull_request" not in i]
        return self.memo[k]

    def open_keys(self, log, tkey):
        """[(LOG folded, n, key)] of LOG's open bugs on target TKEY whose head's `Key:` no other of them carries: what a
        claim's key form names where no riders marker maps it (S27)."""
        by = {}
        for n, h in self.open_bugs(log):
            if h.get("Repo") == tkey and h.get("Key"):
                by.setdefault(h["Key"], set()).add(n)
        return [(log.casefold(), min(ns), key) for key, ns in sorted(by.items()) if len(ns) == 1]

    def runs(self, tslug, base):
        """check.yml's completed scheduled runs on `base`, newest first (each run's latest attempt); Refused unread."""
        import urllib.parse
        k = ("runs", tslug, base)
        if k not in self.memo:
            d = self.o.gh_json("repos/%s/actions/workflows/check.yml/runs?branch=%s&event=schedule&status=completed&per_page=%d"
                               % (tslug, urllib.parse.quote(base), RUNS_READ))
            runs = d.get("workflow_runs") if isinstance(d, dict) else None
            if not isinstance(runs, list):
                raise self.o.Refused("the scheduled runs did not read")
            self.memo[k] = sorted((r for r in runs if isinstance(r, dict) and r.get("event") == "schedule"
                                   and r.get("head_branch") == base and r.get("status") == "completed"), key=run_order, reverse=True)
        return self.memo[k]

    def jobs(self, tslug, run):
        """The jobs of a run's latest attempt, every page, or Refused."""
        out = []
        for page in range(1, 6):
            d = self.o.gh_json("repos/%s/actions/runs/%s/attempts/%s/jobs?per_page=100&page=%d"
                               % (tslug, run.get("id"), run.get("run_attempt") or 1, page))
            batch = d.get("jobs") if isinstance(d, dict) else None
            if not isinstance(batch, list):
                raise self.o.Refused("the run's jobs did not read")
            out += [j for j in batch if isinstance(j, dict)]
            if len(batch) < 100:
                return out
        raise self.o.Refused("the run holds over 500 jobs")

    def proof(self, tslug, base, landed, merged_at, after, whole=False):
        """(run, None): the newest scheduled run on `base` whose head holds `landed` and that run_proof passes; else
        (None, why). A run made before the merge cannot hold it and is not read; nor is one at or before `after` (the
        red run a reopen named: a green before it proves nothing since)."""
        why = "no scheduled run on %s since the merge" % base
        for run in self.runs(tslug, base):
            if after and run_order(run) <= tuple(after):
                break
            if (self.o.epoch(run.get("created_at")) or 0) < (merged_at or 0):
                continue
            h = self.holds(tslug, landed, run.get("head_sha"))
            if h is None:
                return None, "unread: the compare to run %s did not read" % run.get("run_number")
            if not h:
                why = "no scheduled run since the merge holds the landed commit"
                continue
            try:
                jobs = self.jobs(tslug, run)
                bad = run_proof(run, jobs)
            except self.o.Refused as e:
                return None, "unread: %s" % e
            if bad is None and whole and not whole_line(jobs):
                bad = "a weekday's split, and its reopen was the whole line's red"   # only the whole line proves it now
            if bad is None:
                return run, None
            why = "scheduled run %s: %s" % (run.get("run_number"), bad)
        return None, why

    def red_over(self, tslug, base, landed):
        """The newest scheduled run on `base` when it failed (failure, timed_out) and its range holds `landed`: past
        the head of the newest green run before it, up to its own head. None otherwise, a range whose start is not
        among the runs read included: a reopen is a write, made only on proof."""
        runs = self.runs(tslug, base)
        if not runs or runs[0].get("conclusion") not in ("failure", "timed_out"):
            return None
        red = runs[0]
        if self.holds(tslug, landed, red.get("head_sha")) is not True:
            return None
        greens = [r for r in runs[1:] if r.get("conclusion") == "success"]
        try:
            whole = whole_line(self.jobs(tslug, red))
        except self.o.Refused:
            whole = False   # its shape unread: judged against the newest green of any shape, as a weekday's is
        red["whole"] = whole
        if whole:
            # Sunday's whole line runs the Darwin branches a weekday split leaves out: its red is judged against the
            # newest whole-line green, so a weekday green that closed the bug never hides it (the landing review)
            try:
                greens = [g for g in greens if whole_line(self.jobs(tslug, g))]
            except self.o.Refused:
                return None
        green = greens[0] if greens else None
        if green is None:
            return None
        return red if self.holds(tslug, landed, green.get("head_sha")) is False else None


_UR = []


def usage_data(o):
    """plumb's usage data folder: USAGE_DATA (usage-report's own first rule), else usage-report's data_dir(), or None."""
    if os.environ.get("USAGE_DATA"):
        return Path(os.environ["USAGE_DATA"])
    if not _UR:
        p = o.common.tool("usage-report")
        try:
            _UR.append(o.common.load_source("usage_report_for_ops", str(p)).data_dir() if p else None)
        except (Exception, SystemExit):   # cq: broad-except an unloadable peer is a cost unread, never the pass's end
            _UR.append(None)
    return _UR[0]


HEAD_KEYS = ("Repo", "Where", "Found", "Class", "Size", "Auto", "Reversible", "Done means", "Key")


def head_fields(body):
    """{field: value} of the filer's head: the body's lines before its first blank line, each `<Field>: <value>`
    of HEAD_KEYS, every field once and `Repo` among them; None when the block is no such head (a line that is no
    field, a field given twice), so a head that does not read is no head."""
    out = {}
    for line in str(body or "").replace("\r\n", "\n").split("\n"):
        if not line.strip():
            break
        k, sep, v = line.partition(": ")
        if not sep or k not in HEAD_KEYS or k in out:
            return None
        out[k] = v.strip()
    return out if "Repo" in out else None


# S24: a `similar` filing's link to its near bug, its evidence's first line (wharf's todo-md related_line): the one
# reader, which helm's backlog source reads through bin/ops as the desk does here
RELATED_RE = re.compile(r"Related: (?:issue \[([\w-]{1,24})\] \(#(\d{1,9})\)|#(\d{1,9}))[ \t]*$")


def related_of(body):
    """{key, number} of the near bug a filed BODY's `Related:` line names (`Related: issue [<key>] (#<n>)`, or
    `Related: #<n>` for one with no key: a number of the same logbook), else None. Only the evidence's first line,
    right after the head's blank line, reads: it is the filer's alone, the rest anyone's prose."""
    lines = str(body or "").replace("\r\n", "\n").split("\n")
    for i, line in enumerate(lines):
        if not line.strip():
            m = RELATED_RE.fullmatch(lines[i + 1].strip()) if i + 1 < len(lines) else None
            return {"key": m.group(1), "number": int(m.group(2) or m.group(3))} if m else None
    return None


def related(link, num, key):
    """True when LINK (related_of's, or None) names the bug numbered NUM or keyed KEY."""
    return isinstance(link, dict) and ((link.get("number") is not None and link.get("number") == num)
                                       or bool(link.get("key") and link.get("key") == key))


def linked(b, n, h, issue):
    """S24: True when a `Related:` line links lead B and rider N either way: the rider's names the lead (its number in
    the lead's logbook, or its Key), or the lead's, read at the merge (`lead_head`), names the rider. Both are issues of
    the lead's logbook (rider_why reads the rider's repository first), so a number names one bug there."""
    head = b.get("lead_head") or {}
    return related(related_of(issue.get("body")), b.get("number"), head.get("key")) \
        or related(head.get("related"), n, (h or {}).get("Key"))


def where_files(where):
    """The files a head's `Where:` names, in order, each once. A word (split at blanks, quotes, backticks, brackets,
    commas and semicolons) names one when it holds a `/` between plain parts and either its last part has an extension
    (`bin/parse.py`) or its first is a WHERE_ROOTS root (`modules/helm/bin/backlog`); its `:<line>`, a `#` anchor, a
    leading `./`, a trailing `/` and closing punctuation are dropped. A glob, a URL, a `..` and prose with a slash
    (`Mac/Linux`, `read/write`) name no file. The first is the bug's own file, which S23's group shares: helm's starter
    picks a lead's riders by it, the desk checks them so. (bin/ops' named_paths reads paths for the publish check,
    where a word like `Mac/Linux` costs nothing; this one must not group by one.)"""
    out = []
    for tok in re.split(r"[\s,;()\[\]{}<>`'\"]+", str(where or "")):
        if "://" in tok or "*" in tok or "?" in tok:
            continue
        p = re.sub(r"#.*$", "", tok)
        p = re.sub(r"[.,:;!]+$", "", p)
        p = re.sub(r":\d+(?:[-:]\d+)*$", "", p)
        p = re.sub(r"^(?:\./)+", "", re.sub(r"[.,:;!]+$", "", p)).rstrip("/")
        parts = p.split("/")
        if len(parts) < 2 or not all(re.fullmatch(r"[\w.-]+", x) for x in parts) or {".", ".."} & set(parts):
            continue
        if not (re.search(r"[^.]\.[A-Za-z][A-Za-z0-9]{0,7}$", parts[-1]) or parts[0] in WHERE_ROOTS):
            continue
        if p not in out:
            out.append(p)
    return out


def read_group_max(common):
    """(n, None) of GROUP_KEY, helm's limit on the riders one start carries (default GROUP_MAX); (None, why) when it
    does not read or is no whole number of ASCII digits. The one reader: helm's starter (bug_group_max, through bin/ops),
    the desk (ride) and the lander (wharf-runs' autofinish, which loads this file) judge by it alike. An unread cap
    carries no rider, grows no fix's size cap, and the desk waits on it rather than refuse a named rider for good."""
    try:
        words, why = common.config_read(GROUP_KEY)
    except (OSError, ValueError, UnicodeError, AttributeError):
        return None, "%s did not read" % GROUP_KEY
    if why:
        return None, "%s did not read" % GROUP_KEY
    v = " ".join(words or []).strip() or str(GROUP_MAX)
    if not re.fullmatch(r"[0-9]+", v):
        return None, "%s is not a whole number" % GROUP_KEY
    return int(v), None


def marker_riders(comments, branch, trusted):
    """[(slug folded, n, key or None)] the oldest riders marker (RIDERS_MARK) of seed BRANCH lists among an issue's
    COMMENTS (GitHub's order, oldest first), only a TRUSTED login's (the machine account's or the owner's); [] where
    none does. The oldest, never the newest (round desk1): every run on a machine-account host posts as that account,
    so a build could post a newer marker for its own branch listing more riders and grow its own size cap (the lander's
    fix_riders) or the bugs its lead closes (ride). The starter's first post is the one the seed brief was written
    with; a retry (helm's post_riders, the seed branch kept) posts the riders as its pass reads them, so a rider the
    brief lacked never counts, and one taken or closed since is refused by ride's own checks (rider_why).
    An oldest marker edited since its post (GitHub's `updated_at` other than its `created_at`, or either missing) gives
    no riders at all (review round desk2): the same account could PATCH it to list more, and passing over it to the
    next one would hand the record to a marker a build may have posted (fails closed: the lead closes alone)."""
    want = {x.casefold() for x in trusted if isinstance(x, str) and x}
    for c in comments or []:
        body = str((c or {}).get("body") or "").replace("\r\n", "\n")
        m = RIDERS_MARK.search(body)
        if not m or m.group(1) != branch or str(((c.get("user") or {}).get("login")) or "").casefold() not in want:
            continue
        made = c.get("created_at")
        if not isinstance(made, str) or not made or c.get("updated_at") != made:
            return []   # an edited (or unstamped) oldest marker is no record
        return [(s.casefold(), int(n), k or None) for s, n, k in RIDER_LINE.findall(body)]   # the oldest marker wins
    return []


def carried(comments, branch, trusted):
    """{(slug folded, n)} of marker_riders(): the riders the starter carried."""
    return {(s, n) for s, n, _k in marker_riders(comments, branch, trusted)}


def needs_marker(body):
    """True when a claim line of BODY holds a key no ref right before it carries: only the riders marker resolves it."""
    for line in str(body or "").replace("\r\n", "\n").split("\n"):
        if CLAIM_ANY.match(line) and set(re.findall(_KEY, line)) - {m[2] for m in re.findall(_REF + r"[ \t]*" + _KEY, line)}:
            return True
    return False


def claims(body, slug, number, marker=None, lead_key=None):
    """([[role, n]], [unresolved keys]): the bugs a merged pull request's BODY names (S23), body order, each once:
    `covers` and `duplicate` lines whose bug is an issue of the lead's own logbook SLUG other than the lead (NUMBER);
    a `Duplicate:` only of this lead. A bug is its ref, or its key as MARKER's Rider lines map it (marker_riders(),
    on SLUG; LEAD_KEY the lead's own). Each bug's first line decides it, of any kind (claim-lines-edges: pr ready
    writes the newest word first): a `Left:`, a malformed claim, a `Duplicate:` of another bug or a `Covers: … of`
    names nothing, and decides each bug the list after its keyword names (CLAIM_HEAD), never one its why names. A key
    nothing maps leaves its bug unknown, and an older line naming that bug by ref may follow: a key names one bug, so
    only a bug whose key the marker does not give could be it, and none of those is named (fails closed)."""
    fold = str(slug).casefold()
    keys = {k: n for s, n, k in marker or [] if k and s == fold}
    if lead_key:
        keys.setdefault(str(lead_key), int(number))
    out, seen, unresolved = [], set(), []

    def bug(s, n, k):
        """n of a ref on SLUG, or of a key; None for a ref elsewhere; 'key:<k>' for a key nothing maps."""
        if s:
            return int(n) if s.casefold() == fold else None
        if k in keys:
            return keys[k]
        if k not in unresolved:
            unresolved.append(k)
        return "key:" + k
    for line in str(body or "").replace("\r\n", "\n").split("\n"):
        line = line.rstrip()
        if not CLAIM_ANY.match(line):
            continue
        m = CLAIM_EXACT.match(line)
        if m:
            role = m.group(1).lower()
            n = bug(m.group(2), m.group(3), m.group(5))
            has_of = bool(m.group(6) or m.group(8))
            # whether an `of` was written, never what it resolved to: one on another repo resolves to None as no `of`
            # does, and a `Covers: … of <foreign ref>` names nothing (round desk1)
            of = bug(m.group(6), m.group(7), m.group(8)) if has_of else None
            if n is None or n in seen or n == int(number):
                continue
            seen.add(n)
            if isinstance(n, int) and ((role == "covers" and not has_of) or (role == "duplicate" and of == int(number))):
                out.append([role, n])
            continue
        # a Left, or a claim in no exact shape: it decides each bug its head lists, and names none. An item that
        # carries its own ref (`Left: o/log#8 [rider-c] — why`, pr ready's resolved form) is that ref's bug, decided
        # by it; only a bare key goes through the marker, needs_marker's rule (round desk1: a ref-carried key sent
        # through bug() read as unresolved with no marker read, and every Covers of the fix was dropped)
        head = CLAIM_HEAD.match(line)
        hl = head.group(0) if head else ""
        for s, n in re.findall(_REF, hl):
            if s.casefold() == fold:
                seen.add(int(n))
        tied = {m[2] for m in re.findall(_REF + r"[ \t]*" + _KEY, hl)}
        for k in re.findall(_KEY, hl):
            if k not in tied:
                seen.add(bug(None, None, k))
    if unresolved:
        known = set(keys.values())
        out = [x for x in out if x[1] in known]
    return out, unresolved


def named(body, slug, number, marker=None, lead_key=None):
    """claims()'s bugs alone: [[role, n]]."""
    return claims(body, slug, number, marker, lead_key)[0]


def unfenced(body: str) -> str:
    """BODY without its fenced code blocks (``` or ~~~; one never closed runs to the end): a claim quoted there is no
    word of the pull request's own (S27)."""
    out, fence = [], None
    for line in str(body or "").replace("\r\n", "\n").split("\n"):
        m = re.match(r" {0,3}(`{3,}|~{3,})(.*)$", line)
        if fence is None and m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            fence = m.group(1)
        elif fence is None:
            out.append(line)
        elif m and m.group(1).startswith(fence) and not m.group(2).strip():
            fence = None
    return "\n".join(out)


def logbook_routed(key: str, reg: dict, log: str, common: object) -> bool:
    """True when the registry routes registry key KEY's bugs to logbook LOG (`<owner>/<name>`): its `issues` key, its
    row's own, else the one value every scope that takes it sets (wharf's todo-md issues_value), is `logbook` or LOG
    itself. Absent, `off`, another repo, scopes that disagree or a scope that does not read: False, so hand reads
    no pull request of a target no logbook bug can name (fails closed: such a bug stays open)."""
    def routes(v: object) -> bool:
        return isinstance(v, str) and (v == "logbook" or v.casefold() == log.casefold())
    repos = (reg or {}).get("repos") if isinstance((reg or {}).get("repos"), dict) else {}
    row = repos.get(key)
    if isinstance(row, dict) and "issues" in row:
        return routes(row["issues"])
    vals = set()
    for name, sc in sorted(((reg or {}).get("scopes") or {}).items()):
        if not isinstance(sc, dict) or "issues" not in sc:
            continue
        try:
            took = common.scope_of_repo(key, reg={"scopes": {name: sc}, "repos": repos})[0]
        except Exception:  # cq: broad-except a scope that does not read routes nothing here
            return False
        if took is not None:
            vals.add(json.dumps(sc["issues"], sort_keys=True))
    return len(vals) == 1 and routes(json.loads(next(iter(vals))))


def claim_on(body: str, slug: str, number: int, key: str) -> "str | None":
    """The keyword (`Covers`, `Duplicate`, `Left`) of the first column-0 claim line of BODY that lists bug NUMBER of
    logbook SLUG, by its ref or its KEY, in the list right after its keyword (CLAIM_HEAD), or None: the newest word on
    the bug decides it."""
    for line in str(body or "").replace("\r\n", "\n").split("\n"):
        head = CLAIM_HEAD.match(line.rstrip())
        hl = head.group(0) if head else ""
        if any(s.casefold() == str(slug).casefold() and int(n) == int(number) for s, n in re.findall(_REF, hl)) \
                or (key and key in re.findall(_KEY, hl)):
            return line.split(":", 1)[0]
    return None


def left_names(body: str, slug: str, number: int, key: str) -> bool:
    """True when the first claim line of BODY that names bug NUMBER of logbook SLUG, by its ref or its KEY (claim_on), is
    a `Left:`: a hand fix whose newest word on its own bug left it closes nothing by its Lead line (wharf's pr writes none then; this is the desk's own check of the merged body).
    The first line decides, as claims() reads a body (pr ready writes the newest word first): an older `Left:` a later
    `Covers:` took back leaves the Lead line standing (review round desk2)."""
    return claim_on(body, slug, number, key) == "Left"


def lead_line(body):
    """(slug, n, key) of a merged body's one `Lead:` line (hand-seed-close, LEAD_LINE), or None: none, a second
    column-0 `Lead:` line, or one in another shape, names no bug (fails closed)."""
    lines = [l.rstrip() for l in str(body or "").replace("\r\n", "\n").split("\n") if l.startswith("Lead:")]
    m = LEAD_LINE.match(lines[0]) if len(lines) == 1 else None
    return (m.group(1), int(m.group(2)), m.group(3)) if m else None


def owner_of(common):
    """The owner's GitHub login, lowercased: the first `@login` of `helm/mention` (the line the stall road leads an
    alarm with), or the line itself when it is a bare login; None when the key is absent or reads neither. The core's
    reader, which its topic notes share, under the name its callers know: bin/ops' owner_login, and the lander's riders
    marker read (wharf-runs' autofinish, which loads this file)."""
    return common.owner_login()


def filer_of(issue, me, owner):
    """`self` when the issue's author is the machine account, `owner` when it is the owner's login, else `other`."""
    login = str(((issue.get("user") or {}).get("login")) or "").lower() if isinstance(issue, dict) else ""
    if login and me and login == me.lower():
        return "self"
    if login and owner and login == owner:
        return "owner"
    return "other"



def branch_cost(o, branch, since):
    """The list USD the usage data's day CSVs hold for `branch` from the day before epoch `since` on (a zone's edge),
    each host's folder once (its own over an export's copy), or None when the folder is unread. Claude's calls only:
    a vendor builder's run is priced elsewhere (the report's S17)."""
    files = _day_files(o, since)
    return None if files is None else round(sum(_csv_cost(f, branch) for f in files), 6)


FIX_BRANCH = re.compile(r"claude/[^/]+/(\d{4}-\d\d-\d\d)-bl-bug-[1-9]\d*-[\w-]+")   # the backlog starter's topic


def fix_costs(o, since):
    """{branch: (list USD, whether a landing's rows are among them)} of each fix branch made since epoch SINCE, over the
    files branch_cost reads (a landing: a row of the finish skill, or of a session that opened with /finish), or None when the folder is unread:
    what helm's starter prices a fix by (backlog-flow S5). A branch older than the first day read of a host
    that holds rows of it is left out, its first days there being unread. Claude's calls only, as branch_cost: a vendor
    builder's fix counts its landing here."""
    files, out, first, partial = _day_files(o, since), {}, {}, set()
    if files is None:
        return None
    for f in files:
        first[f.parent] = min(f.stem, first.get(f.parent, f.stem))
    for f in files:
        try:
            with open(f, newline="", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    m = FIX_BRANCH.fullmatch(row.get("branch") or "")
                    if m and m.group(1) < first[f.parent]:
                        partial.add(row["branch"])
                    elif m:
                        usd, landing = out.get(row["branch"], (0.0, False))
                        landing = landing or (row.get("skill") or "").split(":")[-1] == "finish" \
                            or (row.get("title") or "").lstrip("\u201c\"' ").startswith("/finish")
                        out[row["branch"]] = (usd + float(row.get("cost") or 0), landing)
        except (OSError, ValueError, csv.Error):   # an undecodable byte is a ValueError too
            return None   # a day missing from the sums would read as cheaper fixes
    return {branch: cost for branch, cost in out.items() if branch not in partial}


def _day_of(at):
    return datetime.datetime.fromtimestamp(at - 86400).strftime("%Y-%m-%d")


def _day_files(o, since):
    """The usage data's day CSVs from the day before epoch SINCE on, each host's folder once, or None when unread."""
    data = usage_data(o)
    if data is None:
        return None
    day0 = _day_of(since)
    hosts, out = {}, []
    try:   # a share that answers its stat and refuses its listing (a stale mount, a mode) is a cost unread, never a crash
        if not Path(data).is_dir():
            return None
        for root in (Path(data) / "export", Path(data)):   # the export first, so a host's own folder replaces its copy
            if root.is_dir():
                hosts.update({h.name: h / "calls" for h in root.iterdir() if h.name != "export" and (h / "calls").is_dir()})
        for _, calls in sorted(hosts.items()):
            out += [f for f in sorted(calls.glob("*.csv")) if re.fullmatch(r"\d{4}-\d\d-\d\d", f.stem) and f.stem >= day0]
    except OSError:
        return None
    return out


def _csv_cost(f, branch):
    """One day CSV's cost on `branch`; a file that does not read counts nothing."""
    total = 0.0
    try:
        with open(f, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if row.get("branch") == branch:
                    try:
                        total += float(row.get("cost") or 0)
                    except ValueError:
                        continue
    except (OSError, UnicodeDecodeError, csv.Error):
        return 0.0
    return total


class Pass:
    """One land pass: its clock, the arm, the rows it writes and the bug it is on."""

    def __init__(self, o, now, arm, bugs):
        self.o, self.now, self.arm, self.bugs = o, now, arm, bugs
        self.gh, self.events, self.amends = GitHub(o), [], []
        self.owner_unread = None   # why the owner's login did not read, from the one read that gave `trusted` (land)

    def ev(self, key, b, event, **kw):
        self.events.append(dict({"ts": int(self.now), "key": key, "repo": b.get("repo"), "number": b.get("number"),
                                 "target": b.get("target"), "state": b.get("state"), "event": event, "armed": self.arm}, **kw))

    def note(self, key, b, event, **kw):
        """An event row only when it differs from the bug's last note of its kind (the event and what it would write):
        a wait is said once, not every 10 minutes."""
        slot, sig = "%s:%s" % (event, kw.get("what", "")), json.dumps(sorted(kw.items()))   # a string: it survives the state's JSON
        noted = b.setdefault("noted", {})
        if noted.get(slot) != sig:
            noted[slot] = sig
            self.ev(key, b, event, **kw)

    def act(self, key, b, name, method, path, body, readback=None):
        """One write NAME for bug B, armed, done once. Where `readback` reads whether it landed already (True, False,
        None unread), it is asked before every try, the first included. A failed write is tried on the next pass, then
        once every WRITE_RETRY, until WRITE_DAYS after its first failure, when it is spent (a last read back first).
        Unarmed, the note says what it would write."""
        done, what = b.setdefault("done", {}), name.split(":")[0]
        if done.get(name) is True:
            return True
        if not self.arm:
            self.note(key, b, "would", what=what)
            return False
        t = b.setdefault("tries", {}).get(name)    # a write that failed: [its first failure, its last try, how many]
        if t and t[2] >= 2 and self.now - t[1] < WRITE_RETRY:
            return False
        if readback is not None:
            seen = readback()
            if seen:
                done[name] = True
                self.ev(key, b, what, readback=True)
                return True
            if seen is None:
                self.note(key, b, "unread", why="whether its %s landed" % what)
                return False
        if t and self.now - t[0] > WRITE_DAYS * 86400:
            t[1], t[2] = int(self.now), max(t[2], 2)   # never written again; read back once a WRITE_RETRY
            self.note(key, b, "spent", what=what)
            return False
        try:
            self.o.gh_write(method, path, body)
        except self.o.Refused as e:
            b["tries"][name] = [t[0] if t else int(self.now), int(self.now), (t[2] if t else 0) + 1]
            self.note(key, b, what, error=str(e))
            return False
        done[name] = True
        b["tries"].pop(name, None)
        self.ev(key, b, what)
        return True

    def tried(self, b, name):
        """True when write NAME was tried and its reply was not read as landed: it may have landed all the same."""
        return bool((b.get("tries") or {}).get(name)) and b.get("done", {}).get(name) is not True

    def posted(self, b, mark):
        """True when the bug's issue holds a comment carrying `mark`, False when none does, None when unread."""
        try:
            return any(mark in str(c.get("body") or "")
                       for c in self.o.gh_lines("repos/%s/issues/%d/comments?per_page=100" % (b["slug"], b["number"])))
        except self.o.Refused:
            return None

    def comment(self, key, b, name, text):
        mark = MARK % (key, name)
        return self.act(key, b, name, "POST", "repos/%s/issues/%d/comments" % (b["slug"], b["number"]),
                        {"body": "%s\n\n%s" % (text, mark)}, readback=lambda: self.posted(b, mark))

    def nth(self, b, n):
        """The name of a close or reopen comment N: by its pull request too where another fix may have written its own
        on the issue before (join), whether or not an entry of that one is left."""
        return "%d:%d" % (n, b["pr"]) if b.get("by_pr") else "%d" % n

    def spend(self, b):
        c = float(b.get("cost") or 0) + float(b.get("cost_prior") or 0)
        return " Its run cost %s." % self.o.common.cost_text(c) if c else ""

    def end(self, key, b, state, event, **kw):
        if state == "gone" and b.get("judged"):
            b.pop("pr", None)   # S28: the judge's guess was no attempt at the bug: its next fix is taken up (unattempted)
        b.update({"state": state, "%s_at" % state: int(self.now)})
        self.ev(key, b, event, **kw)

    def fail(self, key, b, why):
        pr = " Its pull request: %s." % b["pr_url"] if b.get("pr_url") else " No pull request was made."
        text = "The fix attempt for this bug failed: %s.%s%s It is not tried again: a bug has one attempt (%s)." % (
            why, pr, self.spend(b), self.o.FAILED)
        if self.comment(key, b, "fail comment", text) and self.act(
                key, b, "fail label", "POST", "repos/%s/issues/%d/labels" % (b["slug"], b["number"]), {"labels": [self.o.FAILED]}):
            b["why"] = why
            self.end(key, b, "failed", "failed", why=why)

    def watch(self, key, b, tslug, issue):
        """A closed bug: reopened when main's newest scheduled run failed over its merge; one a person reopened is theirs,
        bar one the desk's own reopen, its reply lost, left so."""
        n = int(b.get("reopened") or 0) + 1
        if issue.get("state") != "closed":
            if self.tried(b, "reopen:%d" % n) and b.get("red"):
                b["done"]["reopen:%d" % n] = True
                return self.reopened(key, b, n, readback=True)
            return self.end(key, b, "gone", "gone", why="reopened, not by the desk")
        red = self.gh.red_over(tslug, b["base"], b["landed"])
        if red is None or run_order(red) <= tuple(b.get("after") or (0, 0)):
            return None
        b["red"] = [list(run_order(red)), red.get("html_url")]
        b["red_whole"] = bool(red.get("whole"))
        if self.comment(key, b, "reopen comment:" + self.nth(b, n), "Reopened: main's scheduled check failed over this bug's merge "
                        "(%s, landed %s): %s" % (b.get("pr_url"), str(b["landed"])[:12], red.get("html_url"))) and \
                self.act(key, b, "reopen:%d" % n, "PATCH", "repos/%s/issues/%d" % (b["slug"], b["number"]), {"state": "open"}):
            self.reopened(key, b, n)
        return None

    def reopened(self, key, b, n, **kw):
        after, url = b.pop("red")
        # reopened on the whole line's red: a weekday's split never closes it again, or it would close and reopen weekly
        b.update(state="landed", after=after, reopened=n, whole_after=bool(b.pop("red_whole", False)))
        b.pop("closed_at", None)
        self.ev(key, b, "reopened", run=url, **kw)

    def link(self, key, b, tslug):
        """True once the bug's pull request is known; a bug taken FAIL_NO_PR days ago with none has failed."""
        if b.get("pr"):
            return True
        others = [x for k, x in self.bugs.items() if k != key and x.get("target") == b.get("target")]
        twin = any(x.get("number") == b["number"] for x in others)
        pr = self.gh.fix_pr(tslug, b["number"], b.get("since") or self.now, skip={x.get("pr") for x in others if x.get("pr") and not x.get("judged")},
                            ref=b["slug"] if twin else None)
        if pr is None:
            if twin:
                # a twin links only a pull request naming it, a line nothing writes yet: held, never failed for its want
                self.note(key, b, "held", why="a bug of its number aims at its target too: its pull request must name "
                          "%s#%d in its body" % (b["slug"], b["number"]))
            elif b.get("taken_at") and self.now - b["taken_at"] > FAIL_NO_PR * 86400:
                self.fail(key, b, "no pull request %d days after it was taken" % FAIL_NO_PR)
            else:
                self.note(key, b, "waiting", why="no pull request yet")
            return False
        b.update(pr=pr["number"], pr_url=pr.get("html_url"), branch=(pr.get("head") or {}).get("ref"),
                 base=(pr.get("base") or {}).get("ref") or "main", state="linked")
        self.ev(key, b, "linked", pr=b["pr"])
        return True

    def relink(self, key, b, tslug, pr):
        """True when the bug's closed, unmerged pull request was not its last: a trusted "Launched via #N" comment on
        it (wharf's pr, a branch carried into another landing) names a merged #N, or a newer pull request of the topic
        was made since. The bug then follows that one (the landing review); else False, and the attempt failed."""
        n = None
        trusted = {x.casefold() for x in getattr(self, "trusted", ()) if isinstance(x, str) and x}
        for c in self.o.gh_lines("repos/%s/issues/%d/comments?per_page=100" % (tslug, b["pr"])):
            who = str((c.get("user") or {}).get("login") or "").casefold()
            m = re.match(r"Launched via #(\d+)\b", str(c.get("body") or ""))
            if m and who in trusted:
                n = int(m.group(1))
        if n is not None and n != b["pr"]:
            got = self.o.gh_json("repos/%s/pulls/%d" % (tslug, n))
            if isinstance(got, dict) and got.get("merged"):
                old = b["pr"]
                b.update(pr=n, pr_url=got.get("html_url"), carried_from=old, state="linked", relinked=True, base=(got.get("base") or {}).get("ref") or b.get("base") or "main")
                self.ev(key, b, "relinked", pr=n, why="its pull request #%d was launched via #%d" % (old, n))
                return True
        others = [x for k, x in self.bugs.items() if k != key and x.get("target") == b.get("target")]
        twin = any(x.get("number") == b["number"] for x in others)
        newer = self.gh.fix_pr(tslug, b["number"], b.get("since") or self.now, skip={x.get("pr") for x in others if x.get("pr") and not x.get("judged")} | {b["pr"]},
                               ref=b["slug"] if twin else None)
        if newer is not None and (newer.get("number") or 0) > b["pr"]:
            old, branch = b["pr"], (newer.get("head") or {}).get("ref")
            if branch != b.get("branch"):
                # the new branch's cost is its own: the old one's total set aside, so its growth is never read as the old's
                b["cost_prior"] = float(b.get("cost_prior") or 0) + float(b.get("cost") or 0)
                b["cost"] = 0
            b.update(pr=newer["number"], pr_url=newer.get("html_url"), branch=branch,
                     base=(newer.get("base") or {}).get("ref") or "main", state="linked", relinked=True)
            self.ev(key, b, "relinked", pr=b["pr"], why="its pull request #%d closed; #%d is newer, of its topic" % (old, b["pr"]))
            return True
        return False

    def cost(self, key, b):
        """The run's cost written back (R17): an amends row with its growth since the last one, which week_cap sums."""
        if not b.get("branch"):
            return
        c = branch_cost(self.o, b["branch"], b.get("since") or self.now)
        if c is not None and c > float(b.get("cost") or 0) + 1e-9:
            self.amends.append({"ts": int(self.now), "key": key, "repo": b.get("repo"), "number": b.get("number"),
                                "target": b.get("target"), "amends": b.get("verdict_ts"), "pr": b["pr"],
                                "run_cost_usd": round(c - float(b.get("cost") or 0), 6)})
            b["cost"] = c

    def close(self, key, b, tslug):
        """R9: the bug closes on its three facts, each read back; a fact that does not hold leaves it open, said once."""
        if b.get("judged") and not self.unsaid(key, b):
            return None
        on = self.gh.holds(tslug, b["landed"], b["base"])
        if on is not True:
            return self.note(key, b, "waiting", why="its landed commit is %s" % (
                "unread on %s" % b["base"] if on is None else "not on %s" % b["base"]))
        run, why = self.gh.proof(tslug, b["base"], b["landed"], b.get("merged_at"), b.get("after"), whole=b.get("whole_after"))
        if run is None:
            return self.note(key, b, "waiting", why=why)
        n = int(b.get("reopened") or 0)
        facts = ("its landed commit %s is on %s, and main's scheduled check passed on every part at a commit holding it: "
                 "%s." % (str(b["landed"])[:12], b["base"], run.get("html_url")))
        reason = "completed"
        if b.get("role") == "duplicate":
            text, reason = "Closed as a duplicate of %s, on its proof: its pull request %s merged, %s" % (
                b.get("lead_ref"), b.get("pr_url"), facts), "duplicate"
        elif b.get("lead"):
            text = "Closed on proof with %s: its pull request %s fixed this bug too (`Covers:`) and merged, %s" % (
                b.get("lead_ref"), b.get("pr_url"), facts)
        else:
            text = "Closed on proof: its pull request %s merged, %s%s" % (b.get("pr_url"), facts, self.spend(b))
        b["proof"] = run.get("html_url")
        if not b.get("lead"):
            self.ride(key, b, tslug)   # S23: the bugs its pull request names close on this same proof
            owed = self.unsettled(b)
            if owed:
                # the lead closes last: once closed it is only watched, so a rider left unjudged here never would be
                return self.note(key, b, "waiting", what="riders", why="its riders are not settled (%s)" % ", ".join(owed))
        if self.comment(key, b, "close comment:" + self.nth(b, n), text) and self.act(
                key, b, "close:%d" % n, "PATCH", "repos/%s/issues/%d" % (b["slug"], b["number"]), {"state": "closed", "state_reason": reason}):
            self.end(key, b, "closed", "closed", run=run.get("html_url"))
        return None

    def unsaid(self, key: str, b: dict) -> bool:
        """S28: whether judged bug B may go on to its proof: nobody commented on it since the judge's read. A comment ends
        the entry on the first pass after it, before any proof, with no pull request and at the comment's own time: the
        fix that follows it is then taken up on any road. A close comment whose close never landed is taken back first."""
        word, said = self.reworded(b), "close comment:" + self.nth(b, int(b.get("reopened") or 0))
        if word is None:
            self.note(key, b, "unread", what="judged comments", why="what was said on it since the judge's read")
        elif word and (not (b.get("done", {}).get(said) or self.tried(b, said))
                       or self.comment(key, b, "not closed:" + self.nth(b, 0), "Not closed after all: a comment on this bug came first.")
                       or self.now - word > WRITE_DAYS * 86400):   # tried once at least, however long the desk was off
            self.end(key, b, "gone", "gone", why="a comment on it since the judge read it")
            b["gone_at"] = int(word)
        return word == 0

    def reworded(self, b: dict) -> Optional[float]:
        """The time of the newest comment but the desk's own on bug B since `ops judge` read it, 0 for none, None when they
        do not read. Its fix is a vendor's word, so a later one on the bug outweighs it, a stranger's that ends on the
        bound's marker included."""
        me, owner = getattr(self, "trusted", (None, None))
        try:
            cs = self.o.gh_lines("repos/%s/issues/%d/comments?per_page=100" % (b["slug"], b["number"]))
        except self.o.Refused:
            return None
        at = [self.o.epoch(c.get("updated_at") or c.get("created_at")) or self.now for c in cs
              if not re.search(r"<!-- ops-desk: [^\n]* -->\s*\Z", str(c.get("body") or ""))
              and not (bound_said(c) and filer_of(c, me, owner) != "other")]
        return max([t for t in at if t > b["seen"]] or [0])

    def ride(self, key, b, tslug):
        """S23: each bug lead B's merged pull request names (`named`, read at its merge) and the starter's marker on the
        lead lists (`carried`, read once) joins the followed set as its rider and closes on the lead's proof (close, its
        own comment and state reason), once: B's `rode` keeps each ref's outcome, so a later pass, a reopen's second
        close or a write that failed never judges it twice. A ref whose issue, or the lead's comments or the cap, does
        not read is judged on the next pass, nothing recorded. At most read_group_max riders, in body order."""
        rode = b.setdefault("rode", {})
        todo = [(role, n) for role, n in b.get("named") or [] if "%s#%d" % (b["slug"], n) not in rode]
        if not todo:
            return
        cap, why = read_group_max(self.o.common)
        if cap is None:
            return self.note(key, b, "waiting", what="rider cap", why="its riders wait: %s" % why)
        if "carried" not in b:
            try:
                cs = self.o.gh_lines("repos/%s/issues/%d/comments?per_page=100" % (b["slug"], b["number"]))
            except self.o.Refused:
                return self.note(key, b, "unread", what="riders marker", why="the lead's riders marker")
            b["carried"] = sorted("%s#%d" % x for x in carried(cs, b.get("branch"), getattr(self, "trusted", ())))
        listed = {x.casefold() for x in b["carried"]}
        for role, n in todo:
            ref = "%s#%d" % (b["slug"], n)
            if sum(1 for v in rode.values() if v in ("covers", "duplicate")) >= cap:
                rode[ref] = "refused: past %s (%d)" % (GROUP_KEY, cap)
                self.ev(key, b, "rider refused", rider=ref, why=rode[ref])
                continue
            rk = "%s#%d" % (b.get("repo"), n)
            old = self.bugs.get(rk)
            # an entry with no attempt (classify took its label back, `gone` with no take and no pull request) is free
            # to ride, as take_up reads it never tried; one taken, linked, another's rider, closed or failed is not
            why = "not on the lead's riders marker" if ref.casefold() not in listed else \
                "followed on its own road" if old is not None and not guess(old) and unattempted(old) is None and (
                    old.get("taken_at") or old.get("pr") or old.get("lead") or old.get("state") in ENDED) else None
            why = why or self.rider_why(b, n)
            if why is None:
                continue   # unread: the next pass asks again
            if why:
                rode[ref] = "refused: %s" % why
                self.ev(key, b, "rider refused", rider=ref, why=why)
                continue
            # in place: a candidate the desk labelled (followed, never taken) is that dict in this pass's own list
            r = self.bugs.setdefault(rk, {})
            if r.get("judged"):
                r.clear()   # S28: nothing of the judge's guess rides along, ended or giving way; an earlier close may have
                r["by_pr"] = True   # left its comment on the issue, so this one's is named by its pull request (nth)
            for k in ("done", "tries", "verdict_ts", "gone_at", "why"):
                r.pop(k, None)
            r.update(slug=b["slug"], number=n, repo=b.get("repo"), target=b.get("target"), lead=key, role=role,
                     lead_ref="%s#%d" % (b["slug"], b["number"]), pr=b["pr"], pr_url=b.get("pr_url"),
                     branch=b.get("branch"), base=b["base"], landed=b["landed"], merged_at=b.get("merged_at"),
                     after=b.get("after"), whole_after=b.get("whole_after"), since=int(self.now), state="landed")
            rode[ref] = role
            self.ev(rk, r, "rides", lead=key, role=role)
            self.close(rk, r, tslug)

    def unsettled(self, b):
        """The refs lead B names that are not settled yet (S23), body order: one never judged (unread), or a rider still
        open whose close is not spent. Settled: refused for good, or a rider closed, gone, failed or past WRITE_DAYS of
        tries of its close."""
        out = []
        for _role, n in b.get("named") or []:
            ref = "%s#%d" % (b["slug"], n)
            v = (b.get("rode") or {}).get(ref)
            if isinstance(v, str) and v.startswith("refused"):
                continue
            r = self.bugs.get("%s#%d" % (b.get("repo"), n)) if v else None
            if v and (r is None or r.get("state") in ENDED):
                continue   # a rider closed, gone or failed (or its entry no longer kept)
            t = (r or {}).get("tries") or {}
            if any(k.startswith("close") and self.now - x[0] > WRITE_DAYS * 86400 for k, x in t.items()):
                continue   # its close spent: a person's now, as any spent write is
            out.append(ref)
        return out

    def rider_why(self, b, n):
        """Why issue N of lead B's logbook may not close as its rider ('' when it may; None when it does not read): it
        must be an open bug, no alarm, neither failed nor another run's (ops:auto), its head on the lead's target and
        its `Where:` naming the lead's file (`lead_head`, read at the merge) or a `Related:` line linking it to the lead
        either way (S24, `linked`). A recheck of what may have changed since
        the start: what the starter carried at all (its class, the desk's gate, the Course's word) is its marker's
        list, which ride judges first, so a body naming a bug the start never carried closes nothing."""
        o, head = self.o, b.get("lead_head") or {}
        if not head.get("file"):
            return "the lead's Where names no file"
        try:
            issue = o.gh_json("repos/%s/issues/%d" % (b["slug"], n))
        except o.Refused:
            return None
        if not isinstance(issue, dict) or not str(issue.get("repository_url") or "").lower().endswith(
                "/repos/" + b["slug"].lower()) or "pull_request" in issue:
            return "no issue of the lead's logbook"
        low = {str(x.get("name") if isinstance(x, dict) else x).lower() for x in issue.get("labels") or []}
        h = head_fields(issue.get("body"))
        return ("not open" if issue.get("state") != "open" else "not a bug" if "bug" not in low
                else "an alarm" if low & set(getattr(o, "ALARM_KINDS", ())) else "labelled %s" % o.FAILED if o.FAILED in low
                else "another run has it (%s)" % o.AUTO if o.AUTO in low else "its head does not read" if h is None
                else "another target" if h.get("Repo") != head.get("repo")
                else "its Where names another file, and no Related line links it to the lead"
                if head["file"] not in where_files(h.get("Where")) and not linked(b, n, h, issue) else "")

    def one(self, key, b, tslug):
        o = self.o
        issue = o.gh_json("repos/%s/issues/%d" % (b["slug"], b["number"]))
        if not isinstance(issue, dict) or not str(issue.get("repository_url") or "").lower().endswith("/repos/" + b["slug"].lower()):
            return self.end(key, b, "gone", "gone", why="the issue moved or is gone")
        low = {str(x.get("name") if isinstance(x, dict) else x).lower() for x in issue.get("labels") or []}
        if b["state"] == "closed":
            return self.watch(key, b, tslug, issue)
        if issue.get("state") == "closed":
            if self.tried(b, "close:%d" % int(b.get("reopened") or 0)) and b.get("proof"):
                # the desk's own close on proof, its reply lost: closed, and watched for a red over the merge
                b["done"]["close:%d" % int(b.get("reopened") or 0)] = True
                return self.end(key, b, "closed", "closed", run=b["proof"], readback=True)
            return self.end(key, b, "gone", "gone", why="closed, not by the desk")
        if b.get("lead"):
            # S23: a rider follows its lead's merged pull request alone: no label, link or cost of its own
            return self.close(key, b, tslug)
        if o.FAILED in low:
            b["why"] = "labelled %s by hand" % o.FAILED
            return self.end(key, b, "failed", "failed", why=b["why"])
        if o.AUTO not in low and b.get("taken_at") and not b.get("pr"):
            if o.TAKEABLE not in low:
                # ops:auto taken off and ops:takeable not put back: an attempt was made, so it is one that failed, never
                # a bug that reads as never tried and is taken up again (R11; the build review, round 3)
                return self.fail(key, b, "%s was taken off and %s not put back" % (o.AUTO, o.TAKEABLE))
            b.pop("taken_at")   # S10 gave the label back (a seed or dispatch that failed): no attempt ran
            self.ev(key, b, "given back")
        if o.TAKEABLE not in low and o.AUTO not in low and not b.get("pr"):
            return self.end(key, b, "gone", "gone", why="no longer labelled takeable, and nothing took it")
        if o.AUTO in low and not b.get("taken_at"):
            b["taken_at"] = int(self.now)
            self.ev(key, b, "taken")
        if b.get("taken_at"):
            self.comment(key, b, "taken comment", "Taken: a fix run has this bug (%s). The desk links its pull request "
                         "here, and closes this issue once main's scheduled check passes on a commit holding the fix." % o.AUTO)
        if not self.link(key, b, tslug):
            return None
        pr = o.gh_json("repos/%s/pulls/%d" % (tslug, b["pr"]))
        if not isinstance(pr, dict):
            raise o.Refused("gh answered no pull request")
        # the open-PR cap counts ops:auto on pull requests (R17): the label is the fix's, whoever opened it
        per = ":%d" % b["pr"] if b.get("relinked") else ""   # a relinked PR's own writes, never the first one's done
        if not b.get("hand"):   # a hand seed's is merged already, no run of the desk's: no label, no cost (`hand`)
            self.act(key, b, "pr label" + per, "POST", "repos/%s/issues/%d/labels" % (tslug, b["pr"]), {"labels": [o.AUTO]})
        if b.get("judged") and not b.get("done", {}).get("linked comment" + per) and not self.unsaid(key, b):
            return None   # a comment came before the desk's first word on it: the guess is never announced after that
        self.comment(key, b, "linked comment" + per, "Its pull request: %s%s" % (b.get("pr_url"), (
            "\n\nThe weekly judge read this bug beside its file's changes and names commit %s as the fix." % b["judged"][:12])
            if b.get("judged") else ""))
        if not b.get("hand"):
            self.cost(key, b)
        if not pr.get("merged"):
            if pr.get("state") == "closed":
                if self.relink(key, b, tslug, pr):
                    return None   # followed on the next pass, by the pull request that carries the fix now
                return self.fail(key, b, "its pull request closed unmerged")
            return self.note(key, b, "waiting", why="its pull request is open")
        if not b.get("landed"):
            first = "merged_at" not in b   # a merge that names no commit yet is one `merged` row, not one a pass
            b.update(landed=pr.get("merge_commit_sha"), merged_at=o.epoch(pr.get("merged_at")), state="landed")
            if first:
                self.ev(key, b, "merged", pr=b["pr"])
        if not b.get("landed"):
            return self.note(key, b, "waiting", why="the merge names no landed commit")
        if "named" not in b:
            # S23: what the merged body names, and the lead's own head its riders are judged against, read once. A
            # claim in its key form (claim-lines-edges) is resolved through the starter's marker on the lead, read
            # here then, and kept as `carried` for ride; unread, nothing is judged until a later pass reads it
            h = head_fields(issue.get("body")) or {}
            files = where_files(h.get("Where"))
            marks = None
            if needs_marker(pr.get("body")):
                try:
                    cs = o.gh_lines("repos/%s/issues/%d/comments?per_page=100" % (b["slug"], b["number"]))
                except o.Refused:
                    return self.note(key, b, "unread", what="riders marker", why="the lead's riders marker, for its keys")
                marks = marker_riders(cs, b.get("branch"), getattr(self, "trusted", ()))
                b["carried"] = sorted("%s#%d" % (s, n) for s, n, _k in marks)
            got, unresolved = claims(pr.get("body"), b["slug"], b["number"], marks, h.get("Key"))
            b.update(named=got, lead_head={"repo": h.get("Repo"), "file": files[0] if files else None, "key": h.get("Key"),
                                           "related": related_of(issue.get("body")) if h else None})
            if unresolved:
                self.ev(key, b, "riders unresolved", keys=unresolved,
                        why="a key the riders marker does not map: no rider it gives no key for closes")
        return self.close(key, b, tslug)

    def hand(self, reg, repos, host, deadline=None):
        """hand-seed-close: each merged pull request of a registry target whose body names its own logbook bug on
        exactly one `Lead: <ref> [<key>]` line (lead_line; wharf's pr writes it for a fix seeded by hand, from its seed
        brief) joins that bug to the followed set as a lead already linked (`hand`), so `one` closes it on R9's proof
        and watches it for a reopen, as any lead. GitHub's own `Closes` is no road: it closes no cross-repo issue when
        the bot token merges, and closes with no proof. Only on what every check below reads, else it is left for a
        later pass or for good (fails closed: the bug stays open):
          the pull request  merged within HAND_DAYS, from a `claude/*` branch of the target itself whose topic is no
                            bl-bug- (the desk follows those by topic), opened by the machine account or the owner
          the bug           an open `bug` of the logbook (helm/logbook-repo), no alarm, not ops:failed, not ops:auto,
                            the same issue still (not moved), its head's `Repo:` the target and its `Key:` the line's
                            key (a line naming another bug closes nothing), made before the merge, and not followed on
                            a road of its own (taken, linked or another's rider)
        One page of each target's most recently updated pull requests a pass (HAND_PAGE), only a target whose bugs the
        registry routes to that logbook (logbook_routed: a bug's `Repo:` names no other) and the fences let the desk
        touch (place_of). The logbook is keyed as bin/ops' extra_repos keys it, the registry key whose github is its
        slug, else the slug itself (the live shape: the registry lists no logbook), so its bugs' keys are classify's
        `<key>#<n>`; its own repo's fence is asked only of a registry key, as `due` asks it."""
        trusted = self.trusted_logins()
        for log, logkey, tkey, tslug in self.logbook_targets(reg, repos, host):
            if deadline is not None and time.monotonic() > deadline:
                return
            try:
                prs = self.gh.recent_prs(tslug)
            except self.o.Refused:
                continue   # unread: the next pass reads it again
            for pr in prs:
                try:
                    self.hand_one(pr, tslug, tkey, log, logkey, trusted)
                except self.o.Refused:
                    continue

    def trusted_logins(self):
        return {x.casefold() for x in getattr(self, "trusted", ()) if isinstance(x, str) and x}

    def logbook_targets(self, reg, repos, host):
        """(log, logkey, tkey, tslug) of each registry target whose merged pull requests may name a logbook bug, as
        `hand` says: none without a logbook key that reads, or with its repo fenced here."""
        o = self.o
        try:
            words, why = o.common.config_read("helm/logbook-repo")
        except (OSError, ValueError, UnicodeError, AttributeError):
            return
        log = " ".join(words or []).strip()
        if why or not re.fullmatch(r"[\w.-]+/[\w.-]+", log):
            return
        logkey = next((k for k, e in sorted(repos.items()) if isinstance(e, dict)
                       and str(e.get("github") or "").casefold() == log.casefold()), log)
        if logkey in repos and o.repo_fenced(logkey, reg, host):
            return
        for tkey, ent in sorted(repos.items()):
            tslug = ent.get("github") if isinstance(ent, dict) else None
            if isinstance(tslug, str) and tslug.count("/") == 1 and logbook_routed(tkey, reg, log, o.common) \
                    and o.place_of(tkey, reg) == "ok":
                yield log, logkey, tkey, tslug

    def hand_one(self, pr, tslug, tkey, log, logkey, trusted):
        """One pull request of `hand`: its bug joined to the followed set when every check reads and passes."""
        o, head = self.o, pr.get("head") or {}
        merged = o.epoch(pr.get("merged_at"))
        topic = TOPIC.match(str(head.get("ref") or ""))
        if not merged or self.now - merged > HAND_DAYS * 86400 or not topic or topic.group(1).startswith("bl-bug-") \
                or str((head.get("repo") or {}).get("full_name") or "").casefold() != tslug.casefold() \
                or str((pr.get("user") or {}).get("login") or "").casefold() not in trusted:
            return
        got = lead_line(pr.get("body"))
        if not got or got[0].casefold() != log.casefold():
            return
        n, lkey = got[1], got[2]
        if left_names(pr.get("body"), log, n, lkey):
            return   # the fix says it left its own bug (a partial fix, a first stage): no close on its proof
        rk = "%s#%d" % (logkey, n)
        if not self.followed(rk, pr, merged) and not self.unfit(log, n, tkey, lkey, merged):
            self.join(rk, log, logkey, n, tkey, pr, "its own Lead line, on a fix seeded by hand")

    def followed(self, rk, pr, merged):
        """True when bug RK is on a road of its own: taken, linked or a rider, or ended after an attempt. One closed, by
        the desk or a person, and followed no more is free again for another pull request PR merged (MERGED) after that
        close: a second fix of a bug a person reopened (unfit judges it against the reopen). A failed one is not (R11).
        One followed on the judge's guess alone is free: an author's own line outranks it."""
        old = self.bugs.get(rk)
        if old is None or guess(old) or (old.get("state") in ENDED and unattempted(old) is not None):
            return False
        if old.get("state") in ("closed", "gone") and old.get("pr") != pr.get("number"):
            return merged <= (old.get("closed_at") or old.get("gone_at") or merged)
        return bool(old.get("pr") or old.get("lead") or old.get("taken_at") or old.get("state") in ENDED)

    def unfit(self, log, n, tkey, lkey, merged):
        """Why issue N of logbook LOG may not close on a pull request of target TKEY merged at MERGED, '' when it may;
        LKEY the key its line names it by, or None. A merge before the bug's last reopen is no proof against it, whether
        or not the desk has an entry of it. Refused when it does not read."""
        o = self.o
        issue = o.gh_json("repos/%s/issues/%d" % (log, n))
        if not isinstance(issue, dict) or "pull_request" in issue or not str(issue.get("repository_url") or "").lower() \
                .endswith("/repos/" + log.lower()):
            return "no issue of the logbook"
        low = {str(x.get("name") if isinstance(x, dict) else x).lower() for x in issue.get("labels") or []}
        h = head_fields(issue.get("body"))
        # a bug still labelled takeable is the desk's own road's (review round desk2): helm's backlog reads that label
        # alone and may start a fix of its own, so such a PR joins none of it (its own road closes it, or gives it back)
        mine = [x for x in (o.FAILED, o.AUTO, o.TAKEABLE) if x in low]
        return ("not open" if issue.get("state") != "open" else "not a bug" if "bug" not in low
                else "an alarm" if low & set(getattr(o, "ALARM_KINDS", ())) else "labelled %s" % mine[0] if mine
                else "its head does not read" if h is None else "another target" if h.get("Repo") != tkey
                else "its key is another" if lkey is not None and h.get("Key") != lkey
                else "filed after the merge" if (o.epoch(issue.get("created_at")) or float("inf")) > merged + PR_SLACK
                else "reopened after the merge" if merged <= self.gh.reopened_at(log, n) else "")

    def join(self, rk, log, logkey, n, tkey, pr, why):
        """Bug RK followed as a lead already linked to its merged pull request PR. `hand`: no run of the desk's, so no
        ops:auto label and no cost; `named` empty: the other bugs its body names are `covers`'s, never its riders."""
        b = self.bugs.setdefault(rk, {})
        b.clear()
        # its comments named by its pull request: an earlier fix's markers may stand on the issue (nth)
        b.update(relinked=True, by_pr=True, slug=log, number=n, repo=logkey, target=tkey, hand=True, named=[], pr=pr.get("number"),
                 pr_url=pr.get("html_url"), branch=(pr.get("head") or {}).get("ref"),
                 base=(pr.get("base") or {}).get("ref") or "main", since=int(self.now), state="linked")
        self.ev(rk, b, "linked", pr=b["pr"], why=why)

    def covers(self, reg, repos, host, cursors, deadline=None):
        """S27: the bugs merged pull requests name on `Covers:` lines, whoever started the run, joined as `hand` joins a
        Lead line's (covers_pr). CURSORS is the state's {target key: {at, done, wait, page, seen}}: `at`, the merge time
        a look reads back to (none yet: HAND_DAYS), moved only by a look that read the whole list and never past a pull
        request still owed one; `done`, {number: merge time} of those judged since `at`; `wait`, {number: [first look
        that did not read, such looks, merge time, the crash its row named]}; `page` and `seen`, where a look cut short goes on (merged_since),
        the list stopping at half the time where it can, the bodies having COVERS_BODIES s after it at least. A list or an
        owner's login that does not read moves nothing."""
        if self.owner_unread:
            return   # the owner's login does not read: their pull requests would be judged a stranger's, for good
        trusted = self.trusted_logins()
        for log, logkey, tkey, tslug in self.logbook_targets(reg, repos, host):
            t = time.monotonic()
            if deadline is not None and t > deadline:
                return
            cur = cursors.get(tkey) if isinstance(cursors.get(tkey), dict) else {}
            since = cur.get("at") if isinstance(cur.get("at"), int) else int(self.now) - HAND_DAYS * 86400
            done, wait = dict(cur.get("done") or {}), dict(cur.get("wait") or {})
            try:
                prs, page, seen = self.gh.merged_since(tslug, since, cur.get("page"), cur.get("seen"),
                                                       None if deadline is None else t + (deadline - t) / 2)
            except self.o.Refused:
                continue
            late = None if deadline is None else max(deadline, time.monotonic() + COVERS_BODIES)
            for pr in prs:
                num, merged = str(pr["number"]), int(self.o.epoch(pr["merged_at"]))
                if num in done:
                    continue
                first, tries, _m, *said = wait.get(num) or (None, 0, merged)
                body = self.covers_body(pr, trusted)
                if body and late is not None and time.monotonic() > late:
                    wait[num] = [first, tries, merged, *said]   # not looked at: no try spent
                    continue
                last = tries + 1 >= COVERS_TRIES and self.now - (first or self.now) > COVERS_WAIT
                try:
                    if body:
                        self.covers_pr(pr, body, tkey, log, logkey, last)
                except Exception as e:   # cq: broad-except one body's crash is its row and its wait, never the look's end
                    crash = [] if isinstance(e, self.o.Refused) else [type(e).__name__]
                    if crash and crash != said:
                        self.events.append({"ts": int(self.now), "event": "unread", "target": tkey, "pr": pr["number"],
                                            "why": "the Covers look failed on it (%s)" % crash[0]})
                    if not crash or not last:
                        wait[num] = [first or int(self.now), tries + 1, merged, *crash]
                        continue
                done[num] = merged
                wait.pop(num, None)
            at = since
            if page is None:
                at = max(since, min([max(done.values(), default=since) - COVERS_LAP] + [w[2] for w in wait.values()]))
            cursors[tkey] = {"at": at, "done": {n: m for n, m in done.items() if m >= at}, "wait": wait}
            if page is not None:
                cursors[tkey].update(page=page, seen=seen)

    def covers_body(self, pr, trusted):
        """The body of merged pull request PR that `covers` reads claims from, its fenced blocks dropped (unfenced), or
        "" when it names none it may close: only the machine account's or the owner's, merged into the repo's default
        branch, on no bl-bug- branch: the starter's fixes keep S7's and S23's road, where the riders marker says what a
        run may close."""
        base, body = pr.get("base") or {}, unfenced(pr.get("body"))
        main = (base.get("repo") or {}).get("default_branch")
        topic = TOPIC.match(str((pr.get("head") or {}).get("ref") or ""))
        if not COVERS_LINE.search(body) or str((pr.get("user") or {}).get("login") or "").casefold() not in trusted \
                or (main and base.get("ref") != main) or (topic and topic.group(1).startswith("bl-bug-")):
            return ""
        return body

    def covers_pr(self, pr, body, tkey, log, logkey, last):
        """One merged pull request of `covers`: each bug BODY names is judged before any joins, so one that does not read
        (Refused) leaves the whole of it to the next pass; on the LAST look that one is refused and the rest join. BODY
        is read as a fix's is (claims: each bug's newest word, a key nothing maps naming none), its keys through the
        target's open bugs; a bug the desk follows already keeps its road, and each it may not close is one `covers
        refused` row."""
        o, merged, own = self.o, self.o.epoch(pr.get("merged_at")), {}
        for m in filter(None, (CLAIM_EXACT.match(l.rstrip()) for l in body.split("\n"))):
            if m.group(4) and m.group(2).casefold() == log.casefold():
                own.setdefault(int(m.group(3)), m.group(4))
        marks = [(log.casefold(), n, k) for n, k in own.items()]
        if needs_marker(body):
            try:
                marks += self.gh.open_keys(log, tkey)   # last: what the logbook says of a key wins
            except o.Refused:
                if not last:
                    raise
        got, unresolved = claims(body, log, 0, marks)
        rows = []
        for _role, n in got:
            rk = "%s#%d" % (logkey, n)
            if self.followed(rk, pr, merged):
                rows.append((rk, n, None if self.bugs[rk].get("pr") == pr.get("number") else "followed on its own road"))
                continue
            try:
                rows.append((rk, n, self.unfit(log, n, tkey, own.get(n), merged)))
            except o.Refused as e:
                if not last:
                    if getattr(e, "status", None) not in (404, 410):
                        raise
                    self.gh.open_bugs(log)   # the logbook reads (else Refused): the number is wrong, or its issue deleted
                rows.append((rk, n, "its issue does not read"))
        for rk, n, why in rows:
            if why:
                self.ev(rk, {"repo": logkey, "number": n, "target": tkey}, "covers refused", pr=pr.get("number"), why=why)
            elif why is not None:
                self.join(rk, log, logkey, n, tkey, pr, "a Covers line of its merged pull request")
        if unresolved:
            self.ev(None, {"repo": logkey, "target": tkey}, "covers unresolved", pr=pr.get("number"), keys=unresolved,
                    why="no one open bug of the target carries the key")

    def due(self, key, b, reg, repos, host):
        """The bug's target's github slug when this pass follows it, else None (ended, past its watch, or held)."""
        if b.get("state") in ("failed", "gone") or (b.get("state") == "closed" and self.now - b.get("closed_at", self.now) > REOPEN_DAYS * 86400):
            return None
        twin_fn = getattr(self.o, "is_public_twin", None)
        if twin_fn and twin_fn(b.get("repo"), b.get("slug"), repos, reg=reg, host=host):
            self.note(key, b, "held", why="public twin is read-only", target=None)
            return None
        # the fences as this pass reads the registry: the target and the issue's own repo, judged now, never touched held
        place = self.o.place_of(b.get("target"), reg)
        if place != "ok" or (b.get("repo") in repos and self.o.repo_fenced(b["repo"], reg, host)):
            self.note(key, b, "held", why=place if place != "ok" else "the issue's repo is fenced here", target=None)
            return None
        ent = repos.get(b["target"])
        tslug = ent.get("github") if isinstance(ent, dict) else None
        if not isinstance(tslug, str) or tslug.count("/") != 1:
            self.note(key, b, "held", why="its target has no github repo", target=None)
            return None
        return tslug


def read_json(path):
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return {}
    return d if isinstance(d, dict) else {}


def bound_said(c: dict) -> bool:
    """Whether comment C is `ops bound`'s own of a move, an expiry or a prune: it says nothing of whether the bug still stands."""
    return bool(re.search(BOUND_MARK.pattern + r"\s*\Z", str(c.get("body") or "")))


@contextlib.contextmanager
def lock_held(o: Any) -> Iterator[bool]:
    """The land lock for one act of classify's, or False where another pass holds it: `ops judge` joins a bug under it."""
    lock = o.land_lock()
    try:
        yield lock is not None
    finally:
        if lock is not None:
            lock.close()


def handed(o: Any, key: str, whole: bool = False) -> dict:
    """S27: the bug KEY as this file's state has it now, where a merged pull request names it (`Lead:`, `Covers:`, the
    judge's guess) and its close waits for proof, so a label would start a second run; else {}. WHOLE: a file that does
    not read is o.Refused, not an empty one."""
    bugs = (read_state(o) if whole else read_json(state_file(o))).get("bugs")
    b = bugs.get(key) if isinstance(bugs, dict) else None
    return b if isinstance(b, dict) and b.get("hand") and b.get("state") not in ENDED else {}


def labelled(cst):
    """{key: candidate} of the bugs classify holds as labelled."""
    cand = (cst.get("cand") if isinstance(cst, dict) else None) or {}
    return {k: c for k, c in cand.items() if isinstance(c, dict) and c.get("state") == "labelled"}


def guess(b: dict) -> bool:
    """S28: whether bug B is followed on `ops judge`'s word alone, still open."""
    return bool(b.get("judged")) and b.get("state") not in ENDED


def unattempted(b):
    """The gone_at of a bug that ended gone with no attempt (never taken, no pull request), else None: a label classify
    puts on it after that time is a fresh start, as nothing of the old one ran."""
    if b.get("state") == "gone" and not b.get("taken_at") and not b.get("pr"):
        return int(b.get("gone_at") or 0)
    return None


def take_up(bugs, cst, now, ended):
    """The bugs classify labelled (its candidates' `labelled` state) joined to the followed set, each once: one followed
    before (in `bugs`, or `ended`, its tombstone) only when it ended with no attempt and classify labelled it since."""
    for key, c in sorted(labelled(cst).items()):
        vts, old, t = int(c.get("verdict_ts") or 0), bugs.get(key), ended.get(key)
        if old is not None and not (unattempted(old) is not None and vts > unattempted(old)):
            continue
        if t is not None and not (isinstance(t, dict) and vts > int(t.get("gone_at") or 0)):
            continue
        if c.get("slug") and c.get("target") and isinstance((c.get("row") or {}).get("number"), int):
            ended.pop(key, None)
            bugs[key] = {"slug": c["slug"], "number": c["row"]["number"], "repo": c["row"].get("repo"), "target": c["target"],
                         "verdict_ts": c.get("verdict_ts"), "since": int(c.get("ts") or now), "state": "takeable"}


def write_rows(path, rows):
    if not rows:
        return
    os.makedirs(path.parent, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        os.write(fd, "".join(json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n" for r in rows).encode())
    finally:
        os.close(fd)


def read_state(o: Any) -> dict:
    """ops-land.json for another pass than land's own (`read_whole`)."""
    return read_whole(o, state_file(o))


def read_whole(o: Any, path: Path) -> dict:
    """The state file at PATH: {} where there is none, o.Refused where it does not read, so a torn file is never taken for
    an empty one, nor written back as one."""
    try:
        st = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if link_gone(path):
            raise o.Refused("%s is behind a link whose target moved" % path)
        return {}
    except (OSError, ValueError, RecursionError) as e:
        raise o.Refused("%s does not read (%s)" % (path, type(e).__name__))
    if not isinstance(st, dict):
        raise o.Refused("%s holds no state" % path)
    return st


def write_state(o: Any, st: dict) -> None:
    path = state_file(o)
    os.makedirs(path.parent, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(st, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def follow(o: Any, now: float, log: str, logkey: str, n: int, tkey: str, pr: dict, sha: str, seen: Any,
           *, before_write: Any = None) -> Optional[str]:
    """S28: bug N of logbook LOG joined as `covers` joins one, on `ops judge`'s word that commit SHA of merged pull request
    PR fixed it, the bug read as it stood at SEEN: "" once joined, else why not. The caller holds the land lock; the next pass closes it on R9's facts.
    A false BEFORE_WRITE check returns None without persisting a handover; the exchange keeps its verdict owed."""
    st, merged, rk = read_state(o), o.epoch(pr.get("merged_at")), "%s#%d" % (logkey, n)
    bugs = st["bugs"] = {k: b for k, b in (st.get("bugs") or {}).items() if isinstance(b, dict)}
    p = Pass(o, now, True, bugs)
    why = "followed on its own road" if guess(bugs.get(rk) or {}) or p.followed(rk, pr, merged) else p.unfit(log, n, tkey, None, merged)
    if not why:
        p.join(rk, log, logkey, n, tkey, pr, "the weekly judge names its commit %s" % sha[:12])
        bugs[rk].update(judged=sha, seen=o.epoch(seen) or now)
        if before_write is not None and not before_write():
            return None
        write_rows(log_file(o), p.events)
        write_state(o, st)
    return why


def land(o, now=None):
    """(events, summary, code): one land pass over the bugs the desk labelled takeable. code 0, or 3 when the registry
    or ops.json will not read (nothing done). Off (no ops.json): nothing, the summary says so."""
    now = time.time() if now is None else now
    cfg, why = o.ops_config()
    if why:
        return [], why, 3
    if cfg is None:
        return [], "off: no %s (the desk is off)" % (o.common.CONFIG / "lighthouse" / "ops.json"), 0
    reg, torn = o.common.read_registry()
    if torn:
        return [], "the registry %s cannot be read: nothing landed (a torn registry is no fence)" % o.common.repos_json(), 3
    reg = reg or {}
    repos = reg.get("repos") if isinstance(reg.get("repos"), dict) else {}
    host, (arm, arm_why) = o.common.host_name(), o.armed()
    st, cst = read_json(state_file(o)), read_json(o.classify_state_file())
    bugs = st["bugs"] = {k: b for k, b in (st.get("bugs") or {}).items() if isinstance(b, dict)}
    held = labelled(cst)
    # a tombstone goes once classify no longer holds the bug labelled (its issue closed, or gone from the intake)
    ended = st["ended"] = {k: t for k, t in (st.get("ended") or {}).items() if k in held}
    take_up(bugs, cst, now, ended)
    p, start, left, kept = Pass(o, now, arm, bugs), time.monotonic(), 0, [0, 0]
    # who may say a pull request was carried into another landing: the machine account and the owner's login. One read
    # gives the login and why it did not read: a second could clear in between, and `covers` would judge without it
    words, p.owner_unread = o.common.config_read("helm/mention")
    owner = o.common.owner_login(words[0]) if words else None
    p.trusted = (reg.get("machine_account"), owner)
    if words and not owner:
        p.owner_unread = p.owner_unread or "it names no login"
    if p.owner_unread and p.owner_unread != st.get("owner_unread"):
        p.events.append({"ts": int(now), "event": "unread", "why": "helm/mention gives no login, so no Covers line is judged (%s)"
                         % p.owner_unread})
    st["owner_unread"] = p.owner_unread

    def save():
        """The rows since the last save, then the state: a pass that dies leaves at most one bug's writes unsaved, and
        a comment's marker keeps even those from being posted twice."""
        o.append_verdicts(p.amends[kept[0]:])
        write_rows(log_file(o), p.events[kept[1]:])
        kept[:] = [len(p.amends), len(p.events)]
        write_state(o, st)
    for key, b in sorted(bugs.items()):
        if b.get("state") in ENDED and now - (b.get("closed_at") or b.get("failed_at") or b.get("gone_at") or now) > LAND_KEEP_DAYS * 86400:
            bugs.pop(key)
            g = unattempted(b)
            ended[key] = {"gone_at": g} if g is not None else int(now)
            continue
        try:
            tslug = p.due(key, b, reg, repos, host)
            if tslug is None:
                continue
            if time.monotonic() - start > LAND_DEADLINE:
                left += 1   # a slow GitHub or a stalled share: the rest wait for the next pass, the job's 10 minutes kept
                continue
            p.one(key, b, tslug)
        except o.Refused as e:
            p.note(key, b, "unread", why=str(e))
        except Exception as e:   # cq: broad-except one bug's crash is its unread row, never the pass's end
            p.note(key, b, "unread", why="the pass failed on it (%s)" % type(e).__name__)
        save()
    # hand-seed-close: after the followed bugs, so a slow GitHub on its look never starves them (round desk1); a bug it
    # joins is judged on the next pass. Its own budget: the rest of the pass's, and at least HAND_BUDGET s
    try:
        p.hand(reg, repos, host, deadline=max(start + LAND_DEADLINE, time.monotonic() + HAND_BUDGET))
    except Exception as e:   # cq: broad-except the look for hand seeds failing is its row, never the pass's end
        p.events.append({"ts": int(now), "event": "unread", "why": "the hand seeds' look failed (%s)" % type(e).__name__})
    try:   # S27: the same look for `Covers:` lines, its state the cursor of each target
        cursors = st["covers"] = st["covers"] if isinstance(st.get("covers"), dict) else {}
        p.covers(reg, repos, host, cursors, deadline=max(start + LAND_DEADLINE, time.monotonic() + HAND_BUDGET))
    except Exception as e:   # cq: broad-except the look for covered bugs failing is its row, never the pass's end
        p.events.append({"ts": int(now), "event": "unread", "why": "the Covers look failed (%s)" % type(e).__name__})
    save()
    by = {}
    for e in p.events:
        by[e["event"]] = by.get(e["event"], 0) + 1
    live = sum(1 for b in bugs.values() if b.get("state") not in ENDED)
    return p.events, "%d bugs followed, %d open; events: %s%s%s%s" % (
        len(bugs), live, ", ".join("%d %s" % (n, w) for w, n in sorted(by.items())) or "none",
        "; %d run cost rows" % len(p.amends) if p.amends else "",
        "; %d left for the next pass (past %d s)" % (left, LAND_DEADLINE) if left else "", "" if arm else "; %s" % arm_why), 0


# ---- ops arm: the owner's word on the ops host, which every write above and classify's label wait on ----------------

def arm_file(o):
    return o.common.CONFIG / "lighthouse" / "ops-arm.json"


def armed(o):
    """(True, None) when `ops arm` armed the desk (lighthouse/ops-arm.json reads {"armed": true}); else (False, why).
    A file that does not read is unarmed: the switch only widens, so it fails closed."""
    p = arm_file(o)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False, "not armed (no %s: `ops arm` on the ops host, the owner's word)" % p
    except (OSError, ValueError, UnicodeDecodeError) as e:
        return False, "not armed (%s does not read: %s)" % (p, type(e).__name__)
    if isinstance(d, dict) and d.get("armed") is True:
        return True, None
    return False, "not armed (%s says so)" % p


def owner_only(o: Any, verb: str, act: str) -> "str | None":
    """Why this caller may not run VERB, which ACT says the effect of, or None: the owner's word, attended, on the ops
    host."""
    code, why = o.ops_host()
    if code == 3:
        return "%s; run `%s` there" % (why, verb)
    who = o.common.unattended_caller()
    if who:
        return "%s, the owner's word alone, and this caller is unattended (%s)" % (act, who)
    if os.environ.get("LIGHTHOUSE_DESK"):
        return "the desk's own job never runs `%s` (LIGHTHOUSE_DESK is set)" % verb
    return why if code else None


def cmd_arm(o, a):
    """`ops arm`: the desk labels, comments, closes and reopens (S7), the owner's word on the ops host; `--off` takes it
    back, from anyone there; `--check` says which, exit 0 armed, 3 not."""
    return switch(o, a, "ops arm", arm_file(o), lambda: armed(o), "", "armed: the desk labels takeable bugs, links and closes "
                  "their fixes, sends bugs whose file changed to a vendor to read, and closes one whose code is gone",
                  "off: the desk labels, comments and closes nothing",
                  generation=secrets.token_hex(16), lock=arm_lock(o, ADMIT_S + 1))


ADMIT_S = 5              # s from a request to start a vendor's read to the start it allows: the most one holds the switch


def link_gone(p: Path) -> bool:
    """P, a config key's file, or a folder it is in, is a link whose target moved: unreadable, where a read says absent."""
    return any(x.is_symlink() and not x.exists() for x in (p, p.parent, p.parent.parent))


def arm_generation(o: Any) -> Optional[str]:
    """The id of the arming that stands, or None where the desk is off: no file, or one that says so. o.Refused where the
    file does not say which. An armed file from before the ids is named by its bytes, until the next `ops arm`."""
    p = arm_file(o)
    try:
        raw = p.read_bytes()
        d = json.loads(raw.decode("utf-8"))
    except FileNotFoundError:
        if link_gone(p):
            raise o.Refused("the desk's switch is behind a link whose target moved")
        return None
    except (OSError, ValueError, RecursionError) as e:
        raise o.Refused("the desk's switch does not read (%s)" % type(e).__name__)
    if not isinstance(d, dict) or type(d.get("armed")) is not bool:
        raise o.Refused("the desk's switch says neither armed nor off")
    if not d["armed"]:
        return None
    if "generation" not in d:
        return "file-" + hashlib.sha256(raw).hexdigest()
    if not (isinstance(d["generation"], str) and re.fullmatch(r"[0-9a-f]{32}", d["generation"])):
        raise o.Refused("the desk's switch names no arming")
    return str(d["generation"])


class NoLock:
    """arm_lock's false answer where the lock's file did not open: WHY names the file and the error."""

    def __init__(self, why: str) -> None:
        self.why = why

    def __bool__(self) -> bool:
        return False


@contextlib.contextmanager
def arm_lock(o: Any, wait: float) -> "Iterator[bool | NoLock]":
    """The switch's own lock, waited for WAIT s: False where it was not had, a NoLock where its file did not open. A vendor's start is allowed and an arming written under
    it, and `--off` waits for it after its write, so none is allowed once `--off` returned. One allowed before it may
    still be on its way to its vendor (council's and harness's preparation). It is never held over a vendor's turn or a ref."""
    path = o.common.LOG_DIR / "ops-arm.lock"
    fault = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        lock = open(path, "a", encoding="utf-8")
    except OSError as e:
        fault = NoLock("%s does not open (%s)" % (path, e.strerror or type(e).__name__))
    if fault is not None:
        yield fault
        return
    with lock:
        end, held = time.monotonic() + wait, False
        while not held:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                held = True
            except OSError:
                if time.monotonic() >= end:
                    break
                time.sleep(0.05)
        yield held


def switch(o: Any, a: Any, verb: str, p: Any, armed_now: Any, on: str, said_on: str, said_off: str,
           *, generation: Optional[str] = None, lock: Any = None) -> int:
    """VERB's switch, file P, on the ops host: ON is the flag that arms. The file is that host's own, so on another host
    each refuses and names where to run it (exit 2); a host rule that does not read leaves `--off` writing here. Arming
    what is armed changes nothing: the bound's clocks start at `at`. GENERATION, a new id for this arming, and LOCK (arm_lock)
    are the judge exchange's (S41), for `ops arm` alone. A lock not had refuses an arming. `--off` writes first, so
    no later start is allowed, then waits out one allowed before and writes again over an arming it met."""
    code, why = o.ops_host()
    if code == 3:
        print("%s: refused: %s; the switch is that host's own file, so run `%s%s` there" % (
            verb, why, verb, " --check" if a.check else " --off" if a.off else on), file=sys.stderr)
        return 2
    ok, unarmed = armed_now()
    if a.check:
        print("%s: armed (%s)" % (verb, p) if ok else "%s: %s" % (verb, unarmed))
        return 0 if ok else 3
    if not a.off:
        why = owner_only(o, verb + on, "arming lets the desk write to GitHub unattended")
        if why:
            print("%s: refused: %s" % (verb, why), file=sys.stderr)
            return 2
    row = {"armed": not a.off, "at": o.iso(time.time()), "by": verb + (" --off" if a.off else on)}
    if generation and not a.off:
        row["generation"] = generation

    def put() -> None:
        os.makedirs(p.parent, exist_ok=True)
        tmp = p.with_name(p.name + ".%d.tmp" % os.getpid())
        tmp.write_text(json.dumps(row, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, p)
    if a.off and lock is not None:
        put()
    with lock if lock is not None else contextlib.nullcontext(True) as held:
        if not a.off:
            if not held:
                print("%s: refused: %s" % (verb, getattr(held, "why", None) or "the switch is busy; run it again"), file=sys.stderr)
                return 2
            if armed_now()[0]:
                print("%s: armed already (%s)" % (verb, p))
                return 0
        put()
    print("%s: %s (%s)" % (verb, said_off if a.off else said_on, p))
    return 0
