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
            for the next pass. A `Left:` one, one the body does not name, or one the marker does not list stays open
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
with none is held, never failed, as nothing writes that line yet (TODO.md [il-twin-issue]).
"""
import csv
import datetime
import json
import os
import re
import sys
import time
from pathlib import Path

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
# refs are `<owner>/<name>#<n>` alone. RIDER_LINE is the one form of a carried rider: the seed brief's `Rider:` lines
# and the starter's marker comment's. The lander (wharf-runs' autofinish) reads the same `Covers:` form, key optional
NAMED_LINE = re.compile(r"^(Covers|Duplicate):[ \t]*([\w.-]+/[\w.-]+)#([1-9]\d*)"
                        r"(?:[ \t]*\[[\w-]{1,24}\])?(?:[ \t]+of[ \t]+([\w.-]+/[\w.-]+)#([1-9]\d*))?[ \t]*$", re.M)
RIDER_LINE = re.compile(r"^Rider:[ \t]*([\w.-]+/[\w.-]+)#([1-9]\d*)(?:[ \t]*\[[\w-]{1,24}\])?[ \t]*$", re.M)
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
        bug), and where `ref` is given (an issue's slug), one whose body names that issue; or None. Newest first, page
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


def carried(comments, branch, trusted):
    """{(slug folded, n)} the newest riders marker (RIDERS_MARK) of seed BRANCH lists among an issue's COMMENTS, only a
    TRUSTED login's (the machine account's or the owner's); an empty set where none does."""
    want = {x.casefold() for x in trusted if isinstance(x, str) and x}
    out = set()
    for c in comments or []:
        body = str((c or {}).get("body") or "").replace("\r\n", "\n")
        m = RIDERS_MARK.search(body)
        if not m or m.group(1) != branch or str(((c.get("user") or {}).get("login")) or "").casefold() not in want:
            continue
        out = {(s.casefold(), int(n)) for s, n in RIDER_LINE.findall(body)}   # the newest marker wins
    return out


def named(body, slug, number):
    """[[role, n]] of the bugs a merged pull request's BODY names (S23), body order, each once: `covers` and
    `duplicate` lines whose ref is an issue of the lead's own logbook SLUG other than the lead (NUMBER); a
    `Duplicate:` only of this lead. Any other line (`Left:`, a ref elsewhere) names nothing."""
    out, seen = [], set()
    for m in NAMED_LINE.finditer(str(body or "").replace("\r\n", "\n")):
        role, ref_slug, n = m.group(1).lower(), m.group(2), int(m.group(3))
        if ref_slug.casefold() != str(slug).casefold() or n == int(number) or n in seen:
            continue
        if role == "duplicate" and not (m.group(4) and m.group(4).casefold() == str(slug).casefold()
                                        and int(m.group(5)) == int(number)):
            continue
        if role == "covers" and m.group(4):
            continue   # `Covers: <ref> of …` is no line of the brief's
        seen.add(n)
        out.append([role, n])
    return out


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
    data = usage_data(o)
    if data is None or not Path(data).is_dir():
        return None
    day0 = datetime.datetime.fromtimestamp(since - 86400).strftime("%Y-%m-%d")
    hosts, total = {}, 0.0
    try:   # a share that answers its stat and refuses its listing (a stale mount, a mode) is a cost unread, never a crash
        for root in (Path(data) / "export", Path(data)):   # the export first, so a host's own folder replaces its copy
            if root.is_dir():
                hosts.update({h.name: h / "calls" for h in root.iterdir() if h.name != "export" and (h / "calls").is_dir()})
        for _, calls in sorted(hosts.items()):
            for f in sorted(calls.glob("*.csv")):
                if re.fullmatch(r"\d{4}-\d\d-\d\d", f.stem) and f.stem >= day0:
                    total += _csv_cost(f, branch)
    except OSError:
        return None
    return round(total, 6)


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

    def spend(self, b):
        c = float(b.get("cost") or 0) + float(b.get("cost_prior") or 0)
        return " Its run cost %s." % self.o.common.cost_text(c) if c else ""

    def end(self, key, b, state, event, **kw):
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
        if self.comment(key, b, "reopen comment:%d" % n, "Reopened: main's scheduled check failed over this bug's merge "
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
        pr = self.gh.fix_pr(tslug, b["number"], b.get("since") or self.now, skip={x.get("pr") for x in others if x.get("pr")},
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
        newer = self.gh.fix_pr(tslug, b["number"], b.get("since") or self.now, skip={x.get("pr") for x in others if x.get("pr")} | {b["pr"]},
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
        if self.comment(key, b, "close comment:%d" % n, text) and self.act(
                key, b, "close:%d" % n, "PATCH", "repos/%s/issues/%d" % (b["slug"], b["number"]), {"state": "closed", "state_reason": reason}):
            self.end(key, b, "closed", "closed", run=run.get("html_url"))
        return None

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
                "followed on its own road" if old is not None and unattempted(old) is None and (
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
        self.act(key, b, "pr label" + per, "POST", "repos/%s/issues/%d/labels" % (tslug, b["pr"]), {"labels": [o.AUTO]})
        self.comment(key, b, "linked comment" + per, "Its pull request: %s" % b.get("pr_url"))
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
            # S23: what the merged body names, and the lead's own head its riders are judged against, read once
            h = head_fields(issue.get("body")) or {}
            files = where_files(h.get("Where"))
            b.update(named=named(pr.get("body"), b["slug"], b["number"]),
                     lead_head={"repo": h.get("Repo"), "file": files[0] if files else None, "key": h.get("Key"),
                                "related": related_of(issue.get("body")) if h else None})
        return self.close(key, b, tslug)

    def due(self, key, b, reg, repos, host):
        """The bug's target's github slug when this pass follows it, else None (ended, past its watch, or held)."""
        if b.get("state") in ("failed", "gone") or (b.get("state") == "closed" and self.now - b.get("closed_at", self.now) > REOPEN_DAYS * 86400):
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


def labelled(cst):
    """{key: candidate} of the bugs classify holds as labelled."""
    cand = (cst.get("cand") if isinstance(cst, dict) else None) or {}
    return {k: c for k, c in cand.items() if isinstance(c, dict) and c.get("state") == "labelled"}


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
    # who may say a pull request was carried into another landing: the machine account and the owner's login
    p.trusted = (reg.get("machine_account"), o.owner_login())

    def save():
        """The rows since the last save, then the state: a pass that dies leaves at most one bug's writes unsaved, and
        a comment's marker keeps even those from being posted twice."""
        o.append_verdicts(p.amends[kept[0]:])
        write_rows(log_file(o), p.events[kept[1]:])
        kept[:] = [len(p.amends), len(p.events)]
        path = state_file(o)
        os.makedirs(path.parent, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(st, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(tmp, path)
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


def cmd_arm(o, a):
    """`ops arm`: the desk labels, comments, closes and reopens (S7), the owner's word on the ops host; `--off` takes it
    back, from anyone there; `--check` says which, exit 0 armed, 3 not. The file is the ops host's own, so on another
    host each refuses and names where to run it (exit 2); a host rule that does not read leaves `--off` writing here."""
    code, why = o.ops_host()
    if code == 3:
        print("ops arm: refused: %s; the switch is that host's own file, so run `ops arm%s` there" % (
            why, " --check" if a.check else " --off" if a.off else ""), file=sys.stderr)
        return 2
    if a.check:
        ok, why = armed(o)
        print("ops arm: armed (%s)" % arm_file(o) if ok else "ops arm: %s" % why)
        return 0 if ok else 3
    if not a.off:
        who = o.common.unattended_caller()
        if who:
            print("ops arm: refused: arming lets the desk write to GitHub unattended, the owner's word alone, and this "
                  "caller is unattended (%s)" % who, file=sys.stderr)
            return 2
        if os.environ.get("LIGHTHOUSE_DESK"):
            print("ops arm: refused: the desk's own job never arms itself (LIGHTHOUSE_DESK is set)", file=sys.stderr)
            return 2
        if code:
            print("ops arm: refused: %s" % why, file=sys.stderr)
            return 2
    p = arm_file(o)
    os.makedirs(p.parent, exist_ok=True)
    tmp = p.with_name(p.name + ".%d.tmp" % os.getpid())
    tmp.write_text(json.dumps({"armed": not a.off, "at": o.iso(time.time()), "by": "ops arm" + (" --off" if a.off else "")},
                              sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, p)
    print("ops arm: %s (%s)" % ("off: the desk labels, comments and closes nothing" if a.off
                                 else "armed: the desk labels takeable bugs, links and closes their fixes", p))
    return 0
