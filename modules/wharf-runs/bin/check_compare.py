#!/usr/bin/env python3
"""check_compare — a landing's red check judged against main's red on this host (the finish-stops study's D2-B).

  check <worktree> --main-red <out>   check hands this road to `check_compare.py run`: <out> is a finished check run
                                      of the worktree (its --out folder); prints `MAIN-RED LAND …` or `MAIN-RED STOP …`
                                      and writes <out>/main-red.json and <out>/main-red.md, the verdict record, last
  check_compare.py judge <worktree> --branch <out> [--branch <out>…] --main <out> [--write <out>]
                                      the verdict alone, over runs already made (the suite's road, and a reader's)
  check_compare.py meta --worktree W --out O --road ci|local [--ci-unknown] [--ci-covered TEXT]
                                      check writes this beside every run's summary: .check-run.json (where, by whom,
                                      on which commit, and which commands the PR's CI covers) and an empty
                                      .check-commands.tsv, to which check adds `rc<TAB>log<TAB>command` per local command
  check_compare.py rehead --worktree W --out O
                                      check_ci.py, after it merged origin/main: the meta's head, base and dirty again
  check_compare.py cases <log>        how one log reads: `FAIL <case>` and `ok <case>` lines, exit 1 when no failure parses

Exit 0 land, 1 stop (the record says why), 2 a usage error. Before this, 55 stops over 43 PRs in 33 days were a check
red the way main's was (docs/finish-stops-2026-11-30.md, section 1): each waited for main's fix and a restart. The owner's
D2-B: such a landing goes on when ALL of these hold, and stops as before otherwise —

  1. Every failing case or line of the branch's run also fails on main's run of the same command, on this host, under
     this login and mode, at the branch's base or a later main. Compared by case, never by exit code: one branch in that
     window added a fourth failure to a command main failed with three. A case failing twice on the branch must fail
     twice on main, and every case main's run passed or failed must be in the branch's run, passed or failed (a run
     that stopped early fails fewer cases and would otherwise read as a subset). A label a log repeats is keyed by its
     occurrence (`<label> #2`), so a failure at one never stands for main's at another. The exit codes must match
     too: a branch that exits 2 where main exits 1 failed some way no case line shows. A command a run lists twice is
     no verdict.
  2. The branch's change touches none of the failing commands' files. A command whose in-tree path words all lie under
     modules/<m>/ reads those modules (a module stands for the code its suite tests); one that a scope map
     (.claude/check-scope.json, read from main's tree, so a branch cannot drop its own globs; a trailing `/` is the
     folder's every file) names reads its globs; any other command reads the whole tree, as does one with `.`, a
     `$(…)`, a backtick, a redirect or operator, a glob or brace (`{a,b}`, `{1..2}`), a short flag's attached value
     (`-Ilib`), a response file (`@lib`), a `:`-joined list or a variable but a leading HOME among its words (a
     `--flag=path` word's value counts as a path): only what the words show is known, so a
     `make check`, a root script or a gate that reads the tree is touched by any change until main's map names it.
     The command's own in-tree path words always count beside a map's globs, and a `.` word reads the whole tree even
     where a map names the command, so a command with one (the publish gate, `overlay_refs.py .`, `todo-md lint .`)
     never lands on a change beyond the prose records (below). And check's own scope (check_scope.py over the change, main's map at the base) must not
     run the command: a module's dependencies, a path the map places nowhere, a command no map names all reach it, as
     they reach it in a scoped run, so a red a scoped run reached never lands. Outside a repo whose main carries a
     complete scope map (`.claude/check-scope.json`), check's scope runs every command bar a module suite whose module
     the change missed, so nothing but a prose-only change lands there yet: regatta's suites are all CI-covered (a stop) and its uncovered
     commands all hold a `.`, so a regatta map alone lands nothing either; the overlay has neither map nor modules/
     (the landing reviews of 2026-12-02 and -03, probed; TODO.md [main-red-yield]).
     Two exceptions (main-red-records, 2026-12-13): root TODO.md and CHANGELOG.md, and prose under docs/
     (.md, .markdown, .txt, .rst), never count towards ownership, including check's scope. Missing-key lines
     (`KEY missing — in .env.example, not in the file (…)`) are host state even when the branch edits a command's
     files, unless the branch introduced that key in a changed .env.example. Every failure must be such a line to
     waive ownership: a missing-key case, or `bootstrap.sh --check`'s `secrets check:` header above secrets' own
     `!! … missing — …` lines (no cases; compared with main's run's line by line instead). The waiver is asked only
     where ownership would stop, and a manifest it cannot read leaves that stop standing. Case, exit-code and
     completeness comparisons against main still apply. The real `secrets check` reads the primary checkouts'
     manifests, never a branch worktree's, so there the "introduced" clause meets only a key main's run reports too.
  3. Every command ran to a verdict: a refused, interrupted, killed (rc 128+), unrunnable (126, 127), unrun or
     unrecorded command is never a pass, and neither is a run whose summary has no end line.

What fails closed (a stop, said in the record): a run without check's .check-run.json (one made before this); a log or
summary that does not read; a failing command whose log yields no failure line in a form this file knows; a main run
from another host, login or mode, or at a commit that is not main's at or after the branch's base; a branch run made at
another HEAD than the worktree's, or with uncommitted work; a command red on CI; an UNRUN command the caller names with
--hand-failed whose rerun here passes (a second try is no red main shares), whatever else is red; a run with UNRUN
lines whose caller said neither --hand-failed nor --hand-all-passed.

Why a red on CI stops (the protection, 2026-12-01): main's protection requires the PR's `check` (and `check-linux`)
green, `pr merge` waits for them with an admin token too (wharf's pr, merge), and automerge merges only on green. A
command CI's line covers is therefore red on the PR as on main, and no compare can merge it: only an admin override or
a change to the protection would, and neither is taken here (the hand-back's design question). So the land verdict
can only cover what the PR's CI does not run: the UNRUN commands (this road runs them) and every command of a repo with
no CI line, each still under rule 2 (above: a `.` command never lands, and nothing lands where check's scope runs every
command). GitHub's required checks still gate the merge afterwards, as before.

The rules that need no main run (CI covers a red command, rule 2, a partial run, a branch run that does not stand) are
judged first: main's checkout and run are made only when none of them stops, so a red that cannot land costs no run.

Where main's run comes from: this road makes it whenever one is needed, never reusing one — a detached checkout of the branch's base in a temporary
folder, the red commands alone run there through `check --local --fresh --only`. Main's nightly
is never read: it runs on CI's runners, another host and another login, and a host's state is half of what main's red
is (`bootstrap.sh --check` red on the host's live config: 25 of the study's stops). A main run is not cached either: a
host's state moves within hours.
"""
import argparse
import collections
import fnmatch
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import uuid

RUN_META = ".check-run.json"
ROWS = ".check-commands.tsv"
RECORD = "main-red.json"
REPORT = "main-red.md"
STATE = "main-red.json"   # the copy in the worktree's <git dir>/claude/, which autofinish-run's rotation row reads
LATEST = "check-latest.json"   # pointer only: a build freezes the run before restoring its brief
RC_RE = re.compile(r"^\d{2}:\d{2} rc=(-?\d+) \d+s (.*)$")   # a negative rc: check_ci's input killed from outside
SENTINEL = " \u2014 launcher sentinel refused"   # what bin/check adds to the line of a command that reached the real launcher
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
# the house helpers' detail after a case's label (`check`, `has`, `hasnt`, `lacks`): the label is the case
DETAIL = re.compile(r": (?:expected \[|missing \[|unexpected \[|found \[|\[|no line matching \[)")
FAIL_RE = [
    re.compile(r"^(?:FAIL|FAILED|ERROR)(?::\s*|\s+)(?!\()(.*)$"),   # never unittest's `FAILED (failures=2)` total
    re.compile(r"^not ok\b\s*(?:\d+\s*)?(?:-\s*)?(.*)$"),             # TAP
    re.compile(r"^[✗✘✖❌×]\s*(.*)$"),                       # a cross mark (✖: node:test's spec reporter)
    re.compile(r"^⚠\s*(.*)$"),                                   # a warning sign: `bootstrap.sh --check`'s problem line
]
# any other line that reads as an error (`error: …`, `failed`, a cross mark) is a case too, keyed by its whole text: a
# stray line both logs share (a `⚠` warning) must never stand for a failure the two logs word differently; unittest's
# `FAILED (failures=N)` total is left out, its cases already counted (the landing review, 2026-12-02)
ERRORISH = re.compile(r"\b(?:error|fail(?:ed|ure|ures)?)\b|[✗✘✖❌]", re.I)
TOTAL = re.compile(r"^FAILED \(")
OK_RE = [re.compile(r"^ok\b\s*(?:\d+\s*-\s*)?(.+)$"), re.compile(r"^(.+?) \.\.\. ok$"), re.compile(r"^[✓✔]\s*(.+)$")]
TRACEBACK = "Traceback (most recent call last):"
CAP = 500   # cases kept per list in the JSON record; the report shows fewer


class Unreadable(Exception):
    """Something the verdict rests on did not read: always a stop."""


def host_name():
    """This host's name: CHECK_HOST, else LocalHostName, else the short host name; lower case,
    any other character a dash. One function writes the meta and judges it, so the two always agree."""
    h = os.environ.get("CHECK_HOST") or ""
    for cmd in ([] if h else (["scutil", "--get", "LocalHostName"], ["hostname", "-s"])):
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            continue
        if p.returncode == 0 and p.stdout.strip():
            h = p.stdout.strip()
            break
    return re.sub(r"[^a-z0-9-]", "-", h.lower()).strip("-")


def login():
    """Who runs: the home, the regatta config dir and the Claude config dir — a host's red is often its login's."""
    home = os.environ.get("HOME") or ""
    return {"home": home, "config": os.environ.get("REGATTA_CONFIG") or os.path.join(home, ".config", "regatta"),
            "claude": os.environ.get("CLAUDE_CONFIG_DIR") or ""}


def mode():
    """check's own rule: unattended under CLAUDE_UNATTENDED (a suite may pass in one mode only)."""
    return "unattended" if os.environ.get("CLAUDE_UNATTENDED") else "attended"


def git(wt, *args, ok=(0,), raw=False):  # cq: git-wrapper its failure is Unreadable, the judge's stop
    try:
        p = subprocess.run(["git", "-C", wt, *args], capture_output=True, text=not raw, timeout=300)
    except (OSError, subprocess.SubprocessError) as e:
        raise Unreadable("git %s did not answer (%s)" % (args[0], type(e).__name__)) from None
    if p.returncode not in ok:
        raise Unreadable("git %s failed (exit %d)" % (args[0], p.returncode))
    if p.returncode:
        return None
    return os.fsdecode(p.stdout) if raw else p.stdout.strip()


def base_ref(wt):
    """origin/main, else main: check's base for the scope, and the PR's."""
    for ref in ("origin/main", "main"):
        if git(wt, "rev-parse", "-q", "--verify", ref + "^{commit}", ok=(0, 1)):
            return ref
    raise Unreadable("no origin/main or main in %s" % wt)


def is_ancestor(wt, a, b):
    return git(wt, "merge-base", "--is-ancestor", a, b, ok=(0, 1)) is not None


def write_json(path, data):
    tmp = path + ".tmp.%d" % os.getpid()
    # backslashreplace: a changed path that is not UTF-8 reaches the record as a surrogate, written as its \udcXX
    # JSON escape instead of failing the write
    with open(tmp, "w", errors="backslashreplace") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


# --- the meta: what check writes beside its summary ------------------------------------------------------------------
def queue_identity(wt, branch, session):
    """The matching supervisor's normalized identity; build children scrub the qualified launcher variables."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", session or ""):
        return {}
    root = os.path.join(os.path.expanduser("~"), "Library/Logs/claude-weekly/run-seed-runs")
    identities = set()
    try:
        for name in os.listdir(root):
            if not name.endswith(".%s.json" % session[:8]):
                continue
            with open(os.path.join(root, name)) as f:
                row = json.load(f)
            if (not isinstance(row, dict) or row.get("session") != session or row.get("branch") != branch
                    or not isinstance(row.get("wt"), str) or not os.path.isabs(row["wt"])
                    or os.path.realpath(row["wt"]) != os.path.realpath(wt)):
                continue
            if row.get("ended") or row.get("lease_lost"):
                continue   # a resumed session can retain earlier ended supervisor records
            queue, job, lease = row.get("queue"), row.get("queue_job_id"), row.get("queue_lease_n")
            if (not isinstance(queue, str) or not re.fullmatch(r"[^\s:]+:\S+", queue)
                    or not re.fullmatch(r"[0-9a-f]{32}", str(job or ""))
                    or type(lease) is not int or lease < 1):
                return {}
            identities.add((queue, job, lease))
        if len(identities) != 1:
            return {}
        queue, job, lease = identities.pop()
        for key, expected in (("DISPATCH_QUEUE_JOB", "%s %s" % (queue, job)),
                              ("DISPATCH_QUEUE_LEASE", "%s %d" % (queue, lease))):
            if os.environ.get(key) and os.environ[key] != expected:
                return {}
        return dict(queue=queue, job_id=job, lease_n=lease)
    except (OSError, ValueError, TypeError, RecursionError):
        return {}


def meta(wt, out, road, ci_known, covered, commands="", partial=""):
    """.check-run.json for this run, and its rows file emptied. Never fails check: a field that does not read is null,
    and the judge stops on a null it needs. COMMANDS is the run's whole line, so the judge can tell a run that said
    nothing of a command (an --only run, a CI-road run that failed before its UNRUN lines) from one that passed it;
    PARTIAL says why the run left part of the line out by request (--only, --builder)."""
    rec = {"version": 1, "host": host_name(), "login": login(), "mode": mode(), "worktree": os.path.realpath(wt),
           "id": uuid.uuid4().hex, "session": os.environ.get("CLAUDE_CODE_SESSION_ID") or "",
           "queue": None, "job_id": "", "branch": None, "lease_n": None,
           "road": road, "ci_known": bool(ci_known), "ci_covered": [c for c in covered.splitlines() if c.strip()],
           "commands": [c for c in commands.splitlines() if c.strip()], "partial": partial or None,
           "head": None, "base": None, "dirty": None, "untracked": None, "started": int(time.time())}
    try:
        rec["head"] = git(wt, "rev-parse", "HEAD")
        rec["branch"] = git(wt, "branch", "--show-current")
        rec["base"] = git(wt, "merge-base", base_ref(wt), "HEAD")
        # tracked changes only, as judge() reads the worktree: an untracked file a suite left is no part of HEAD
        rec["dirty"] = bool(git(wt, "status", "--porcelain", "--untracked-files=no"))
        # untracked files before any suite ran: a green that may lean on them is no green of HEAD for build-review's
        # `checked` (S1's landing review)
        rec["untracked"] = bool(git(wt, "ls-files", "--others", "--exclude-standard"))
    except Unreadable:
        pass
    rec.update(queue_identity(wt, rec["branch"], rec["session"]))
    write_json(os.path.join(out, RUN_META), rec)
    open(os.path.join(out, ROWS), "w").close()
    if partial.startswith("--only"):
        return   # a lone rerun of one case leaves the whole run's pointer; a --builder run is that builder's whole one
    try:
        folder = os.path.join(git(wt, "rev-parse", "--absolute-git-dir"), "claude")
        os.makedirs(folder, exist_ok=True)
        write_json(os.path.join(folder, LATEST), {"out": os.path.realpath(out), "id": rec["id"],
                                                "session": rec["session"]})
    except (OSError, Unreadable):
        pass   # no pointer is no capture; check's verdict remains its own


def rehead(wt, out):
    """check_ci.py merged origin/main into a held PR's branch after check wrote the meta: the run judges the merged
    HEAD, so the meta's head, base and dirty are read again. A meta that is not there or does not read stays as it is
    (the judge stops on it)."""
    path = os.path.join(out, RUN_META)
    try:
        with open(path) as f:
            rec = json.load(f)
        if not isinstance(rec, dict):
            return
    except (OSError, ValueError):
        return
    rec.update(head=None, base=None, dirty=None, untracked=None)
    try:
        rec["head"] = git(wt, "rev-parse", "HEAD")
        rec["base"] = git(wt, "merge-base", base_ref(wt), "HEAD")
        rec["dirty"] = bool(git(wt, "status", "--porcelain", "--untracked-files=no"))
        rec["untracked"] = bool(git(wt, "ls-files", "--others", "--exclude-standard"))
    except Unreadable:
        pass
    write_json(path, rec)


# --- reading one run --------------------------------------------------------------------------------------------------
class Run:
    """One check run's folder: its meta, each command's verdict, and what had none."""

    def __init__(self, out):
        self.out = os.path.realpath(out)
        self.meta = None
        self.verdicts = collections.OrderedDict()   # command -> (rc, log path or None)
        self.ci_red = []
        self.unrun = []
        self.no_verdict = []                        # (command or line, why)
        self.end = None
        self.ci_seen = False                        # a CI verdict line: `rc=… CI <name>` or `PASSED <when> CI`
        self.lines = []                             # the summary's lines, as written

    @classmethod
    def read(cls, out):
        r = cls(out)
        try:
            with open(os.path.join(r.out, RUN_META)) as f:
                r.meta = json.load(f)
            if not isinstance(r.meta, dict):
                raise ValueError
        except FileNotFoundError:
            # a check refused before its first command writes its summary alone: say its words, not the missing meta
            try:
                with open(os.path.join(r.out, "summary")) as f:
                    ended = [ln.strip() for ln in f if ln.startswith(("REFUSED", "INTERRUPTED"))]
            except OSError:
                ended = []
            if ended:
                raise Unreadable("%s: %s" % (r.out, ended[-1])) from None
            raise Unreadable("%s has no %s: a run made by a check older than this compare" % (r.out, RUN_META)) from None
        except (OSError, ValueError):
            raise Unreadable("%s/%s does not read" % (r.out, RUN_META)) from None
        rows = collections.defaultdict(list)
        try:
            with open(os.path.join(r.out, ROWS)) as f:
                for line in f:
                    parts = line.rstrip("\n").split("\t", 2)
                    if len(parts) != 3 or not re.fullmatch(r"-?\d+", parts[0]) or "/" in parts[1] or not parts[1]:
                        raise Unreadable("a row of %s/%s does not read: %r" % (r.out, ROWS, line[:120]))
                    rows[parts[2]].append((int(parts[0]), os.path.join(r.out, parts[1])))
            with open(os.path.join(r.out, "summary")) as f:
                lines = [ln.rstrip("\n") for ln in f if ln.strip()]
        except OSError as e:
            raise Unreadable("%s: %s" % (r.out, e.strerror or type(e).__name__)) from None
        r.lines = lines
        for line in lines:
            r.take(line, rows)
        if r.end is None:
            r.no_verdict.append(("the run", "its summary has no DONE or FAILED line: still running, or cut short"))
        elif r.end.startswith("FAILED") and not r.ci_red and not any(rc for rc, _ in r.verdicts.values()):
            r.no_verdict.append(("the run", r.end))
        if r.meta.get("road") == "ci" and not r.ci_seen and not r.ci_red:
            # the CI road's local commands run beside the wait and say their rc whatever CI did: a head that moved or a
            # wait that ended unread leaves local lines and no CI line, and that is no verdict on what CI covers
            r.no_verdict.append(("CI", "no CI verdict on this run (%s)" % (r.end or "no end line")))
        return r

    def take(self, line, rows):
        if line.startswith("check: local — "):
            return   # the logged local reason is metadata, not a command's verdict
        if line.startswith(("SKIP ", "PASSED ", "ABSENT ")):
            self.ci_seen = self.ci_seen or (line.startswith("PASSED ") and line.endswith(" CI"))
            return   # passing, as check counts them: out of scope, remembered green, or a script main added since
        if line.startswith("UNRUN "):
            self.unrun.append(line[len("UNRUN "):])
        elif line.startswith(("DONE ", "FAILED")):
            self.end = line
        elif line.startswith(("INTERRUPTED", "REFUSED")):
            self.no_verdict.append(("the run", line))
        else:
            m = RC_RE.match(line)
            if not m:
                self.no_verdict.append(("the run", "a summary line that does not read: %s" % line[:200]))
                return
            rc, rest = int(m.group(1)), m.group(2)
            if rest.startswith("CI ") and rest not in rows:
                self.ci_seen = True
                if rc:
                    self.ci_red.append(rest[3:].split(" \u2014 ")[0])
                return
            command, refused, call = rest.partition(SENTINEL)
            if refused:   # no verdict on purpose: the FAIL line is the same for any call, so main's would excuse another
                if rows.get(command):
                    rows[command].pop(0)
                self.no_verdict.append((command, "a launcher call was refused%s" % call))
                return
            row = rows[rest].pop(0) if rows.get(rest) else None
            if rc < 0:
                self.no_verdict.append((rest.split(" — ")[0], "killed by signal %d from outside (rc %d)" % (-rc, rc)))
            elif rc >= 126:
                why = {126: "could not run (rc 126)", 127: "not found (rc 127)"}.get(
                    rc, "killed by signal %d (rc %d)" % (rc - 128, rc) if rc > 128 else "rc %d" % rc)
                self.no_verdict.append((rest.split(" — ")[0], why))
            elif row is None or row[0] != rc:
                self.no_verdict.append((rest, "its log is not recorded in %s" % ROWS))
            elif rest in self.verdicts:
                # a command the line lists twice: which of its verdicts stands is no question this compare answers
                self.no_verdict.append((rest, "it ran twice in one run, rc %d then rc %d" % (self.verdicts[rest][0], rc)))
            else:
                self.verdicts[rest] = (rc, row[1])

    def red(self):
        return [c for c, (rc, _) in self.verdicts.items() if rc]


# --- reading one log ---------------------------------------------------------------------------------------------------
def normalizer(paths):
    """A key's text without what differs between two runs of one case: colour, spacing, each run's checkout and log
    folder, and the name of a temporary folder (a suite's mktemp -d, one per run)."""
    subs = []
    for p, label in paths:
        if p:
            for s in {p, os.path.realpath(p)}:
                subs.append((s, label))
    tmp = tempfile.gettempdir()
    tmps = sorted({tmp, os.path.realpath(tmp)}, key=len, reverse=True)
    subs.sort(key=lambda s: len(s[0]), reverse=True)

    def norm(text):
        text = ANSI.sub("", text)
        for s, label in subs:
            text = text.replace(s, label)
        for t in tmps:
            text = re.sub(re.escape(t.rstrip("/")) + r"/[^/\s'\"\]\):]+", "<tmp>/*", text)
        return " ".join(text.split())
    return norm


def unittest_header(s, lines, i):
    """unittest's FAIL:/ERROR: block: its label ends `(module.Class…)` or a rule of `-` or `=` follows it. A house
    `FAIL: …` line is no such header, so a traceback after it is a case of its own (the landing review, 2026-12-03)."""
    if re.search(r"\([\w.]+\)\s*$", s):
        return True
    for t in lines[i:i + 2]:
        t = ANSI.sub("", t).strip()
        if t:
            return bool(re.fullmatch(r"-{10,}|={10,}", t))
    return False


def label_of(rest):
    m = DETAIL.search(rest)
    return rest[:m.start()] if m else rest


def cases(text, norm=lambda s: " ".join(s.split()), *, on_case=None):
    """(failing cases as a Counter, passing cases as a set, problems), each keyed by its label and, past the first, its
    occurrence of that label in the log (`<label> #2`). A case is a failure line's label in a form this
    file knows (FAIL_RE; the house helpers' label before their detail), or a bare traceback's exception line; a passing
    one an `ok` line's. A recognised failure line with no label, or a traceback with no exception line, is a problem.
    Optional on_case(key, row, detail) observes the same occurrence keys and zero-based rows; detail is a recognised
    failure's full label/detail text, else None. It changes none of the returned cases (the CI diagnostic reader)."""
    fails, oks, problems = collections.Counter(), set(), []
    seen = collections.Counter()

    def key_of(label, detail=None):
        # a label a log repeats (`…said` in several cases) is keyed by its occurrence, so a failure at the second one
        # never reads as main's failure at the first; a branch that shifts the order touched the suite (rule 2)
        seen[label] += 1
        key = label if seen[label] == 1 else "%s #%d" % (label, seen[label])
        if on_case is not None:
            on_case(key, i - 1, detail)
        return key

    lines = text.splitlines()
    header_at = -10
    i = 0
    while i < len(lines):
        raw = ANSI.sub("", lines[i])
        s = raw.strip()
        i += 1
        if not s:
            continue
        if s == TRACEBACK:
            if i - header_at <= 4:   # unittest's FAIL:/ERROR: block holds its own traceback: the header is the case
                continue
            exc = None
            for j in range(i, len(lines)):
                t = ANSI.sub("", lines[j])
                if t.strip() and not t[:1].isspace() and not t.startswith(("Traceback", "During handling", "The above")):
                    exc = t
                    break
            if exc is None:
                problems.append("a traceback with no exception line")
            else:
                fails[key_of("Traceback: " + norm(exc))] += 1
            continue
        for rx in FAIL_RE:
            m = rx.match(s)
            if m:
                key = norm(label_of(m.group(1)))
                if key:
                    fails[key_of(key, m.group(1))] += 1
                else:
                    problems.append("a failure line with no case: %s" % s[:120])
                if s.startswith(("FAIL:", "ERROR:")) and unittest_header(s, lines, i):
                    header_at = i
                break
        else:
            for rx in OK_RE:
                m = rx.match(s)
                if m and norm(m.group(1)):
                    oks.add(key_of(norm(label_of(m.group(1)))))
                    break
            else:
                if ERRORISH.search(s) and not TOTAL.match(s):
                    fails[key_of("error line: " + norm(s))] += 1
    return fails, oks, problems


def read_log(path, norm):
    try:
        with open(path, errors="replace") as f:
            return cases(f.read(), norm)
    except OSError as e:
        raise Unreadable("%s: %s" % (path, e.strerror or type(e).__name__)) from None


# --- the files of a command ---------------------------------------------------------------------------------------------
def script_names(command):
    """The names --only and a scope map know a command by (check_scope.py's key match): the command, its script path,
    that path's `~` spelling, its basename, basename without .sh. A lead of `~`, `$HOME` or `${HOME}` is expanded as bash
    will."""
    try:
        words = shlex.split(command)
    except ValueError:
        words = command.split()
    home = os.environ.get("HOME", "")
    names = {command}
    for w in words:
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", w):
            continue
        lead = re.match(r"(~|\$HOME|\$\{HOME\})/", w)
        if lead:
            w = home + w[len(lead.group(1)):]
        if "/" in w or w.endswith((".sh", ".py")):
            b = os.path.basename(w)
            tilde = "~" + (w[len(home):] if home and w.startswith(home) else w)
            names |= {w, tilde, b, b[:-3] if b.endswith(".sh") else b}
            break
    else:
        if words:   # check_scope.py's script_of: no path word, so the first word names it (`make` for `make check`)
            names |= {words[0], "~" + words[0], os.path.basename(words[0])}
    return names


def map_globs(command, scope_map):
    """The scope map's globs for COMMAND, a trailing `/` read as the folder's every file (check_scope.py's rule), or None
    when the map does not name it. Raises Unreadable on globs that do not read."""
    names, found = script_names(command), None
    for key, gl in (scope_map.get("commands") or {}).items():
        if key in names:
            if not isinstance(gl, list) or not all(isinstance(g, str) for g in gl):
                raise Unreadable("the scope map's globs for %s do not read" % key)
            found = (found or []) + [g + "*" if g.endswith("/") else g for g in gl]
    return found


def files_of(command, wt, base, scope_map):
    """(paths, globs): what a red command reads of the tree, "" for the whole of it. A command whose in-tree path words
    all lie under modules/<m>/ reads those module folders; one main's scope map names reads its globs (plus any module
    folder); any other command reads the whole tree, as does a word whose value a shell computes (`$(…)`, a backtick, a
    variable but a leading HOME): only what the words show is known, and the rest fails closed (a stop on any change).
    Raises Unreadable on a command that does not split."""
    try:
        words = shlex.split(command)
    except ValueError:
        raise Unreadable("the command does not split into words: %s" % command) from None
    real = os.path.realpath(wt)
    mods, own, whole = set(), set(), False
    for w in words:
        m = re.match(r"^[A-Za-z_][A-Za-z0-9_]*=(.*)$", w)
        if m:
            w = m.group(1)
        if "$(" in w or "`" in w or "$" in re.sub(r"^(\$HOME|\$\{HOME\})(?=/|$)", "", w):
            whole = True
            continue
        if re.search(r"[<>|;&()]", w) or re.search(r"[*?\[]", w) or re.search(r"\{[^}]*(?:,|\.\.)[^}]*\}", w) \
                or re.match(r"^(?:-[A-Za-z]\S|@)", w):
            # a redirect or operator `bash -c` reads, a glob or brace the shell expands, a short flag's attached value
            # (`-Ilib`) or a response file (`@lib`): which files it names is not in the words, so the whole tree
            whole = True
            continue
        if w.startswith("-") and "=" in w:
            w = w.split("=", 1)[1]   # `--root=lib`: the value is a path word like any other
        if not w or w.startswith(("~", "$", "-")):
            continue   # a path from the home folder is outside the tree; a flag is no path
        if ":" in w:
            whole = True   # a `:`-joined list (`PYTHONPATH=lib:x`): its parts are not judged one by one
            continue
        if os.path.isabs(w):
            w = os.path.realpath(w)
            if w != real and not w.startswith(real + os.sep):
                continue
            w = os.path.relpath(w, real)
        w = os.path.normpath(w)
        if w == ".":
            whole = True
            continue
        if w == ".." or w.startswith("../"):
            continue
        in_base = git(wt, "cat-file", "-e", "%s:%s" % (base, w), ok=(0, 1, 128)) is not None
        if not (in_base or os.path.lexists(os.path.join(wt, w))):
            continue   # a plain word (bash, check, origin/main): no file of either tree
        parts = w.split("/")
        if parts[0] == "modules" and len(parts) >= 3:
            mods.add("modules/%s/" % parts[1])
        elif os.path.isdir(os.path.join(wt, w)) or git(wt, "cat-file", "-t", "%s:%s" % (base, w), ok=(0, 1, 128)) == "tree":
            own.add(w + "/")
        else:
            own.add(w)
    globs = map_globs(command, scope_map)
    if whole or (globs is None and (own or not mods)):
        return [""], globs or []
    return sorted(mods | own), globs or []


def _link_in_tree(wt, base, path):
    """PATH at BASE, a link (mode 120000) followed one level to the path it names in the tree, as check's unattended
    road reads the map; None for a link out of the tree."""
    entry = git(wt, "ls-tree", base, "--", path, ok=(0, 128)) or ""
    if not entry.startswith("120000"):
        return path
    target = git(wt, "cat-file", "blob", "%s:%s" % (base, path), ok=(0, 128)) or ""
    p = os.path.normpath(os.path.join(os.path.dirname(path) or ".", target))
    return None if not target or os.path.isabs(target) or p == ".." or p.startswith("../") else p


def map_text(wt, base):
    """main's scope map's text at BASE, `.claude` and the map each followed one level where a link; None for none."""
    d = _link_in_tree(wt, base, ".claude")
    p = d and _link_in_tree(wt, base, d + "/check-scope.json")
    return git(wt, "show", "%s:%s" % (base, p), ok=(0, 128)) if p else None


def read_scope_map(wt, base):
    """main's .claude/check-scope.json at the base ({} when there is none); one that does not read stops."""
    text = map_text(wt, base)
    if text is None:
        return {}
    try:
        d = json.loads(text)
    except ValueError:
        raise Unreadable("main's .claude/check-scope.json does not read") from None
    if not isinstance(d, dict) or not isinstance(d.get("commands", {}), dict):
        raise Unreadable("main's .claude/check-scope.json is not a map of commands")
    return d


def scope_says(command, line, wt, base, changed):
    """check's own scope (check_scope.py, main's map at BASE, the run's whole LINE of commands, as a scoped run asks it)
    over the change for COMMAND: (runs, why). A RUN means the
    change reaches the command: its dependencies, the paths a map places nowhere, a command no map names, all as the
    scoped run judges them, so the two judges never drift apart. Raises Unreadable when it gives no one verdict."""
    if any("\n" in path for path in changed):
        raise Unreadable("check_scope.py cannot preserve a filename containing a newline")
    env = {k: v for k, v in os.environ.items() if not k.startswith("CHECK_MAP")}
    text = map_text(wt, base)
    if text is not None:
        env.update(CHECK_MAP_SRC="%s:.claude/check-scope.json" % base, CHECK_MAP=text, CHECK_MAP_REF=base)
    if command not in line:
        line = list(line) + [command]
    env["CHECK_CMDS"] = "\n".join(line)
    scope = os.path.join(os.path.dirname(os.path.realpath(__file__)), "check_scope.py")
    try:
        p = subprocess.run([sys.executable, scope, wt, base, "\n".join(changed)], capture_output=True, text=True,
                           env=env, timeout=300)
    except (OSError, subprocess.SubprocessError) as e:
        raise Unreadable("check_scope.py did not answer for %s (%s)" % (command, type(e).__name__)) from None
    said = [ln for ln in p.stdout.splitlines() if ln.startswith(("RUN\t", "SKIP\t"))]
    if p.returncode or len(said) != len(line):
        raise Unreadable("check_scope.py gave no verdict per command for %s (exit %d)" % (command, p.returncode))
    one = said[line.index(command)]
    return one.startswith("RUN"), one.split("\t", 1)[1]


def touched(changed, paths, globs):
    hits = []
    for p in changed:
        if any(f == "" or (f.endswith("/") and p.startswith(f)) or p == f for f in paths) \
                or any(fnmatch.fnmatchcase(p, g) for g in globs):
            hits.append(p)
    return hits


def prose_path(path):
    """Records that never assign a shared red to the branch (main-red-records)."""
    return path in ("TODO.md", "CHANGELOG.md") or path.startswith("docs/") and \
        os.path.splitext(path)[1].lower() in (".md", ".markdown", ".txt", ".rst")


def example_tree(wt, ref):
    """Committed entries, including directories, with literal Git paths."""
    entries = {}
    for row in git(wt, "ls-tree", "-r", "-t", "-z", ref, raw=True).split("\0"):
        if row:
            header, path = row.split("\t", 1)
            entries[path] = header.split()
    return entries


def example_keys(wt, ref, tree, path, follow_links=False):
    """Read only committed blobs. Existing manifest links resolve inside each revision, never on the host."""
    pending, resolved, seen = path.split("/"), [], set()
    entry = None
    while pending:
        part, pending = pending[0], pending[1:]
        if part in ("", "."):
            continue
        if part == "..":
            if not resolved:
                raise Unreadable("%s at %s leaves the committed tree" % (path, ref))
            resolved.pop()
            continue
        name = "/".join(resolved + [part])
        entry = tree.get(name)
        if entry is None:
            if not follow_links:
                return set()
            raise Unreadable("%s at %s has no committed target" % (path, ref))
        mode, kind, oid = entry
        if mode == "120000":
            if not follow_links or name in seen or len(seen) >= 40:
                raise Unreadable("%s at %s is no plain manifest" % (path, ref))
            seen.add(name)
            target = git(wt, "cat-file", "blob", oid, raw=True)
            if not target or target.startswith("/"):
                raise Unreadable("%s at %s has no in-tree manifest target" % (path, ref))
            pending = target.split("/") + pending
        else:
            if pending and kind != "tree":
                if not follow_links:
                    return set()   # a file where a folder would be: no manifest at that ref, as a missing part
                raise Unreadable("%s at %s has no committed target" % (path, ref))
            resolved.append(part)
    entry = tree.get("/".join(resolved))
    if not entry or entry[0] not in ("100644", "100755") or entry[1] != "blob":
        raise Unreadable("%s at %s is no plain manifest" % (path, ref))
    text = git(wt, "cat-file", "blob", entry[2], raw=True)
    keys = set()
    for line in text.splitlines():
        s = line.strip()
        if s and not s.startswith("#") and "=" in s:
            key = s.split("=", 1)[0].strip()
            keys.add(key.removeprefix("export ").strip())
    return keys


MISSING_KEY = re.compile(r"(?:^|: )([A-Za-z_][A-Za-z0-9_]*) missing — in \.env\.example, not in the file "
                         r"\(--fix adds the line(?: once .+ is back)?\)(?: #\d+)?$")
SECRETS_HEADER = re.compile(r"^secrets check:(?: #\d+)?$")


def secrets_lines(path, norm):
    """secrets' own `!!` failure lines in a raw log, normalized. `bootstrap.sh --check` relays a red `secrets check` as
    a `⚠ secrets check:` header (the only case cases() reads) above secrets' lines, indented, each `!! <text>`."""
    try:
        with open(path, errors="replace") as f:
            text = f.read()
    except OSError as e:
        raise Unreadable("%s: %s" % (path, e.strerror or type(e).__name__)) from None
    lines = (ANSI.sub("", raw).strip() for raw in text.splitlines())
    return [norm(s[2:]) for s in lines if s.startswith("!!")]


def host_missing_keys(wt, base, head, changed, failures, problems, bang):
    """The keys of a red made only of missing-key lines, or None. Only the existing missing-key diagnostic is host
    state, unless this branch introduced a named key. Every failure must qualify, as a missing-key label or the
    `secrets check:` header with secrets' `!!` lines (BANG) under it, every one of them a missing key: a second kind
    of red retains ordinary suite ownership and case comparison."""
    if problems or not failures:
        return None
    keys, header = set(), False
    for label in failures:
        if SECRETS_HEADER.match(label):
            header = True
            continue
        match = MISSING_KEY.search(label)
        if not match:
            return None
        keys.add(match.group(1))
    if header and not bang:
        return None
    for s in bang:
        match = MISSING_KEY.search(s)
        if not match:
            return None
        keys.add(match.group(1))
    before, after = example_tree(wt, base), example_tree(wt, head)
    manifests = {p for p in changed if p.rsplit("/", 1)[-1] == ".env.example"}
    manifests.update(p for tree in (before, after) for p, entry in tree.items()
                     if entry[0] == "120000" and p.rsplit("/", 1)[-1] == ".env.example")
    for path in sorted(manifests):
        # Changed manifest links retain the existing refusal; unchanged links may read an edited target.
        follow = path not in changed
        added = example_keys(wt, head, after, path, follow) - example_keys(wt, base, before, path, follow)
        if keys & added:
            return None
    return sorted(keys)


# --- the verdict -------------------------------------------------------------------------------------------------------
def same_place(a, b, what):
    """Reasons a run's meta B is not where and by whom A's was."""
    out = []
    if not a.get("host") or a.get("host") != b.get("host"):
        out.append("%s ran on host %s, not %s" % (what, b.get("host") or "(unknown)", a.get("host") or "(unknown)"))
    if a.get("login") != b.get("login") or not isinstance(a.get("login"), dict):
        out.append("%s ran under another login (home, config or Claude config dir)" % what)
    if a.get("mode") != b.get("mode"):
        out.append("%s ran %s, the other %s" % (what, b.get("mode"), a.get("mode")))
    return out


def judge(wt, branch_dirs, main_dir, need_main=True, hand=None):
    """The verdict record over runs already made. Every reason to stop is collected; none means land. Without
    NEED_MAIN the rules that need no main run are judged alone (road's first pass): a red with no reason to stop then
    reads `needs_main`, never land. HAND is the UNRUN commands whose hand run failed ([] when every hand run passed),
    None when the caller said neither."""
    wt = os.path.realpath(wt)
    rec = {"version": 1, "verdict": "stop", "reasons": [], "host": host_name(), "worktree": wt, "head": None,
           "base": None, "main_head": None, "branch_runs": [os.path.realpath(d) for d in branch_dirs],
           "main_run": os.path.realpath(main_dir) if main_dir else None, "at": int(time.time()),
           "commands": [], "both": 0, "branch_only": [], "no_verdict": [], "touched": [], "ci_red": []}
    stop = rec["reasons"].append
    here = {"host": rec["host"], "login": login(), "mode": mode()}
    try:
        head = rec["head"] = git(wt, "rev-parse", "HEAD")
        base = rec["base"] = git(wt, "merge-base", base_ref(wt), "HEAD")
        # tracked changes only: an untracked file a suite left is no part of HEAD, which is what lands
        if git(wt, "status", "--porcelain", "--untracked-files=no"):
            stop("the worktree has uncommitted work: the landing takes HEAD, which the run may not have judged")
        runs = [Run.read(d) for d in branch_dirs]
    except Unreadable as e:
        stop(str(e))
        return rec
    verdict, ci_known, covered = branch_verdicts(rec, runs, here, wt, head)
    red = [(c, v) for c, v in verdict.items() if v and v[0][0]]
    # a failed hand run of an UNRUN command (SKILL step 1) that passes on this rerun is a flake's second try, never the
    # red main shares: it stays the caller's failure, whatever else is red; which hand runs failed only the caller
    # knows, so a run with UNRUN lines and no word on them stops (the landing reviews of 2026-12-03, picks A then B)
    if runs[0].unrun and hand is None:
        stop("the run has UNRUN commands (%s), and the call named none whose hand run failed: pass --hand-failed "
             "<command> for each, or --hand-all-passed" % ", ".join("`%s`" % c for c in runs[0].unrun))
    for c in hand or ():
        if c not in runs[0].unrun:
            stop("--hand-failed `%s` is no UNRUN command of the run" % c)
        elif verdict.get(c) and not verdict[c][0][0]:
            stop("the red that sent you here did not recur here: `%s` failed by hand and passed on this rerun, and the "
                 "hand run's failure stands: run it again by hand" % c)
    if not red:
        if not rec["reasons"]:
            rec["verdict"] = "land"
            rec["note"] = "nothing red: every command passed"
        return rec
    if not ci_known:
        stop("which commands the PR's CI covers was not read on the branch's run (an --only, --full or --fresh run): "
             "judge a plain `check <worktree>` run")
    for c, _ in red:
        if c in covered:
            stop("%s is red and the PR's CI runs it: the PR's required check is red the same way, and protection "
                 "refuses the merge without an admin override (not taken)" % c)
    try:
        scope_map = read_scope_map(wt, base)
        changed = sorted(set(filter(None, (git(wt, "diff", "--no-renames", "--name-only", "-z", base, head, raw=True) or "").split("\0"))))
    except Unreadable as e:
        stop(str(e))
        return rec
    rec["changed"] = len(changed)
    mrun = main_run(rec, main_dir, here, wt, base) if need_main else None
    line = whole_of(runs[0], verdict)
    for c, ((rc, log), r) in red:
        compare_one(rec, c, rc, log, r, mrun, (wt, base, scope_map, changed, line), need_main)
    if not rec["reasons"]:
        rec["verdict"] = "land" if need_main else "needs_main"
    return rec


def whole_of(r, verdict):
    """The run's whole line, as check's scope judges it: the meta's commands, then its UNRUN ones, then any other the
    branch's runs name, each once and in order."""
    m = r.meta or {}
    cmds = m.get("commands") if isinstance(m.get("commands"), list) else []
    return list(dict.fromkeys([*cmds, *r.unrun, *verdict]))


def branch_verdicts(rec, runs, here, wt, head):
    """Each command's last verdict over the branch's runs, ((rc, log), run) or None for one never run, and which
    commands CI covers; every reason a branch run cannot stand goes into REC."""
    stop = rec["reasons"].append
    verdict, ci_known, covered = collections.OrderedDict(), False, set()
    for why in whole_line(runs[0]):
        stop(why)
    for r in runs:
        m = r.meta
        for why in same_place(here, m, "the branch's run %s" % r.out):
            stop(why)
        if m.get("worktree") != wt:
            stop("the branch's run %s checked %s, not this worktree" % (r.out, m.get("worktree")))
        if m.get("head") != head:
            stop("the branch's run %s judged %s, and the worktree is at %s" % (r.out, str(m.get("head"))[:12], head[:12]))
        if m.get("dirty") is not False:
            stop("the branch's run %s had uncommitted work (or did not say)" % r.out)
        if m.get("ci_known"):
            ci_known = True
            covered |= set(m.get("ci_covered") or ())
        for name in r.ci_red:
            rec["ci_red"].append(name)
            stop("CI's required check %s is red: protection refuses the merge, and only an admin override would pass "
                 "it (not taken)" % name)
        rec["no_verdict"].extend("%s: %s" % nv for nv in r.no_verdict)
        for c in r.unrun:
            verdict.setdefault(c, None)
        for c, v in r.verdicts.items():
            verdict[c] = (v, r)
    rec["no_verdict"].extend("%s: UNRUN, never run here" % c for c, v in verdict.items() if v is None)
    for nv in rec["no_verdict"]:
        stop("no verdict — " + nv)
    return verdict, ci_known, covered


def whole_line(r):
    """Why the branch's own run (the first: the later ones are the compare's own --only runs of its UNRUN commands)
    does not speak for the whole check line: it left part out by request, or a command of its line has no line in its
    summary (a verdict, a SKIP, PASSED or ABSENT line, an UNRUN line, or CI's green over a command CI covers)."""
    m = r.meta
    if m.get("partial"):
        return ["the branch's run %s ran part of the line (%s): judge a run of the whole line" % (r.out, m["partial"])]
    cmds = m.get("commands")
    if not isinstance(cmds, list) or not cmds:
        return ["the branch's run %s does not say its check line (a meta older than this compare)" % r.out]
    covered = set(m.get("ci_covered") or ()) if r.ci_seen and not r.ci_red else set()
    said = {said_command(ln) for ln in r.lines}
    out = []
    for c in cmds:
        if c in r.verdicts or c in r.unrun or c in covered:
            continue
        if c not in said:
            out.append("the branch's run %s says nothing of `%s`: no verdict on it (%s)" % (r.out, c, r.end or "no end line"))
    return out


def said_command(line):
    """The command a summary line speaks of, exactly (never a substring: `bash t.sh` is not `bash t.sh --all`), or None:
    an rc line's command, `SKIP|ABSENT <command> — <why>`, `UNRUN <command>`, `PASSED <date> <time> <command>`."""
    m = RC_RE.match(line)
    if m:
        return m.group(2).partition(SENTINEL)[0]
    for lead in ("SKIP ", "ABSENT "):
        if line.startswith(lead):
            return line[len(lead):].split(" \u2014 ")[0]
    if line.startswith("UNRUN "):
        return line[len("UNRUN "):]
    if line.startswith("PASSED "):
        parts = line.split(" ", 3)
        return parts[3] if len(parts) == 4 else None
    return None


def main_run(rec, main_dir, here, wt, base):
    """Main's run when it stands: here, by this login, clean, at main's own commit at or after the branch's base."""
    stop = rec["reasons"].append
    if not main_dir:
        stop("no main run to compare with")
        return None
    try:
        mrun = Run.read(main_dir)
    except Unreadable as e:
        stop("main's run: %s" % e)
        return None
    mm = mrun.meta
    for why in same_place(here, mm, "main's run"):
        stop(why)
    mh = rec["main_head"] = mm.get("head")
    try:
        if not mh or not is_ancestor(wt, base, mh):
            stop("main's run is at %s, older than the branch's base %s" % (str(mh)[:12], base[:12]))
        elif not is_ancestor(wt, mh, base_ref(wt)):
            stop("main's run is at %s, no commit of main" % mh[:12])
    except Unreadable as e:
        stop("main's run: %s" % e)
    if mm.get("dirty") is not False:
        stop("main's run had uncommitted work (or did not say)")
    for c, why in mrun.no_verdict:
        stop("no verdict on main — %s: %s" % (c, why))
    return mrun


def compare_one(rec, c, rc, log, r, mrun, tree, need_main=True):
    """One red command of the branch's run R: its files against the change, then its cases against main's run."""
    wt, base, scope_map, changed, line = tree
    changed = [p for p in changed if not prose_path(p)]
    stop = rec["reasons"].append
    row = {"command": c, "branch_rc": rc, "main_rc": None, "both": [], "branch_only": [], "missing": [],
           "files": [], "touched": []}
    rec["commands"].append(row)
    bnorm = normalizer([(wt, "<checkout>"), (r.out, "<logs>")])
    try:
        bf, bok, bp = read_log(log, bnorm)
        paths, globs = files_of(c, wt, base, scope_map)
    except Unreadable as e:
        stop(str(e))
        return
    row["files"] = paths + globs
    row["touched"] = touched(changed, paths, globs)
    reach = None
    if changed and not row["touched"]:
        try:
            runs, why = scope_says(c, line, wt, base, changed)
        except Unreadable as e:
            stop(str(e))
            return
        if runs:
            reach = why
            row["touched"] = ["(check's scope) " + why]
    # The missing-key waiver is asked only where ownership would stop, so a manifest it cannot read never stops a
    # change ownership lets through; there it means no waiver, and the ownership stop names why.
    host, unread, bang = None, "", []
    if row["touched"]:
        try:
            bang = secrets_lines(log, bnorm)
            host = host_missing_keys(wt, base, rec["head"], changed, bf, bp, bang)
        except Unreadable as e:
            unread = " (no host-state waiver: %s)" % e
    if host:
        row["host_state"] = host
        rec.setdefault("waived", []).append("%s: %s" % (c, ", ".join(host)))
    elif reach:
        rec["touched"].append("%s: %s" % (c, reach))
        stop("the branch's change reaches %s by check's own scope: %s%s" % (c, reach, unread))
    elif row["touched"]:
        rec["touched"].append("%s: %s" % (c, ", ".join(row["touched"][:5])))
        stop("the branch touches %s, a file of the failing %s%s" % (", ".join(row["touched"][:3]), c, unread))
    if not mrun or not need_main:
        return
    mv = mrun.verdicts.get(c)
    if mv is None:
        stop("main's run has no verdict for %s" % c)
        return
    row["main_rc"] = mv[0]
    if mv[0] and mv[0] != rc:
        stop("%s exits %d on the branch's run and %d on main's: a failure no case line shows" % (c, rc, mv[0]))
    mnorm = normalizer([(mrun.meta.get("worktree"), "<checkout>"), (mrun.out, "<logs>")])
    lost = []
    try:
        mf, mok, mp = read_log(mv[1], mnorm)
        if host and mv[0]:
            # secrets' `!!` lines are no cases, so under the waiver they are compared here, both ways: a missing key
            # only the branch's run reports is the branch's, and one only main's reports went unreported because the
            # branch edited the check (rule 1's "lacks" cannot see a line that is no case)
            mbang = secrets_lines(mv[1], mnorm)
            lost = sorted(collections.Counter(mbang) - collections.Counter(bang))
            gone = collections.Counter(bang) - collections.Counter(mbang)
            if gone:
                new = sorted(gone)
                row["branch_only"] = new[:CAP]
                rec["branch_only"].extend("%s: %s" % (c, k) for k in new[:CAP])
                stop("%s fails %d case(s) main's run does not: %s" % (c, len(new), "; ".join(new[:3])))
    except Unreadable as e:
        stop(str(e))
        return
    if not mv[0]:
        row["branch_only"] = sorted(bf)[:CAP]
        rec["branch_only"].extend("%s: %s" % (c, k) for k in sorted(bf)[:CAP])
        stop("%s passes on main's run and fails on the branch's" % c)
        return
    for who, f, p in (("the branch's", bf, bp), ("main's", mf, mp)):
        for problem in p:
            stop("%s log of %s: %s" % (who, c, problem))
        if not f:
            stop("%s log of %s holds no failing case in a form this compare reads" % (who, c))
    only = sorted(k for k in bf if bf[k] > mf.get(k, 0))
    row["both"] = sorted(k for k in bf if k in mf)[:CAP]
    row["branch_only"] = (row["branch_only"] + only)[:CAP]
    lacks = sorted((mok | set(mf)) - bok - set(bf))
    row["missing"] = (lost + lacks)[:CAP]
    rec["both"] += sum(min(bf[k], mf[k]) for k in bf if k in mf)
    rec["branch_only"].extend("%s: %s" % (c, k) for k in only[:CAP])
    if only:
        stop("%s fails %d case(s) main's run does not: %s" % (c, len(only), "; ".join(only[:3])))
    if lost:
        stop("the branch's run of %s lacks %d secrets line(s) main's run reported: %s"
             % (c, len(lost), "; ".join(lost[:3])))
    if lacks:
        stop("the branch's run of %s lacks %d case(s) main's run passed or failed (a run that stopped early?): %s"
             % (c, len(lacks), "; ".join(lacks[:3])))


# --- the record --------------------------------------------------------------------------------------------------------
def code(s):
    return "`%s`" % str(s).replace("`", "'")


def report(rec):
    """The record as the landing's report quotes it (step 10, then the PR body)."""
    out = []
    if rec["verdict"] == "land" and rec.get("note"):
        out.append("**Main-red compare: land** — %s." % rec["note"])
    elif rec["verdict"] == "land":
        # a command whose every failure is a missing .env.example key may be one the branch edits (D1 B)
        waived = "".join(", bar %s, whose every failure is a missing .env.example key (%s: host state, the owner's D1 B)"
                         % (code(w.rsplit(": ", 1)[0]), w.rsplit(": ", 1)[1]) for w in rec.get("waived", []))
        out.append("**Landed past main's red** (`check --main-red`, the finish-stops study's D2-B): every failing case "
                   "of this branch's check fails the same way on main's run on this host, at main %s (the branch's base "
                   "%s), and the branch touches none of the failing commands' files%s. GitHub's required checks still "
                   "gated the merge." % (code(str(rec.get("main_head"))[:12]), code(str(rec.get("base"))[:12]), waived))
    else:
        out.append("**Main-red compare: stop** — the check's red is not main's alone:")
        out.extend("- %s" % why for why in rec["reasons"][:20])
        if len(rec["reasons"]) > 20:
            out.append("- … %d more in %s" % (len(rec["reasons"]) - 20, RECORD))
    if rec["commands"]:
        out += ["", "| Command | Fails on both | Only on the branch | Branch rc | Main rc |", "| --- | ---: | ---: | ---: | ---: |"]
        for row in rec["commands"]:
            out.append("| %s | %d | %d | %s | %s |" % (code(row["command"]), len(row["both"]), len(row["branch_only"]),
                                                      row["branch_rc"], "-" if row["main_rc"] is None else row["main_rc"]))
        for row in rec["commands"]:
            if row["both"]:
                shown = ", ".join(code(k) for k in row["both"][:10])
                more = " and %d more" % (len(row["both"]) - 10) if len(row["both"]) > 10 else ""
                out.append("")
                out.append("Failing on both in %s: %s%s." % (code(row["command"]), shown, more))
    out += ["", "Host %s; branch run %s; main run %s; record %s." % (
        code(rec["host"]), ", ".join(code(d) for d in rec["branch_runs"]), code(rec.get("main_run") or "none"), code(RECORD))]
    return "\n".join(out) + "\n"


def write_record(rec, out, wt, state=True):
    """main-red.json and main-red.md beside the run, then the state copy autofinish-run reads (the JSON last of the two
    in the run's folder: a caller polls for it)."""
    with open(os.path.join(out, REPORT), "w", errors="backslashreplace") as f:
        f.write(report(rec))
    write_json(os.path.join(out, RECORD), rec)
    if not state:
        return   # a refusal with no worktree named, or a judge run by hand: no copy for autofinish-run's row
    try:
        gd = git(wt, "rev-parse", "--absolute-git-dir")
        os.makedirs(os.path.join(gd, "claude"), exist_ok=True)
        write_json(os.path.join(gd, "claude", STATE), dict(rec, session=os.environ.get("CLAUDE_CODE_SESSION_ID"),
                                                           tip=rec.get("head"), record=os.path.join(out, RECORD)))
    except (Unreadable, OSError):
        pass   # the record beside the run stands; the rotation row then reads no compare


def say(rec):
    first = rec["reasons"][0] if rec["reasons"] else rec.get("note") or "%d failing case(s) main shares" % rec["both"]
    line = "MAIN-RED %s — %s" % (rec["verdict"].upper(), first)
    print(line.encode("utf-8", "backslashreplace").decode("utf-8"), flush=True)   # a non-UTF-8 path, named


def stopped(wt, out, why):
    """A stop record for a road that never reached the judge (a signal, an unreadable fact, a bug)."""
    return {"version": 1, "verdict": "stop", "reasons": [why], "host": host_name(), "worktree": os.path.realpath(wt),
            "head": None, "base": None, "main_head": None, "branch_runs": [os.path.realpath(out)], "main_run": None,
            "at": int(time.time()), "commands": [], "both": 0, "branch_only": [], "no_verdict": [], "touched": [],
            "ci_red": []}


# --- the road: make main's run, then judge ------------------------------------------------------------------------------
class Stopped(Exception):
    pass


def child(check, checkout, out_dir, commands, procs):
    """check --local --fresh --only <commands> on CHECKOUT into OUT_DIR; its stdout beside it, its own refusals.
    Its own process group, so a signal to the compare stops the suites it started too."""
    os.makedirs(out_dir, exist_ok=True)
    with open(out_dir + ".out", "w") as log:
        p = subprocess.Popen([check, checkout, "--local", "--fresh", "--out", out_dir, "--only", *commands],
                             stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        procs.append(p)
        rc = p.wait()
        procs.remove(p)
    return rc


def stop_children(procs):
    """TERM each child's group, then wait for it (up to 10 s, then KILL): main's checkout is removed only after."""
    for p in list(procs):
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except OSError:
            pass
    for p in list(procs):
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass
            p.wait()


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True   # someone else's process: alive, never swept
    return True


def sweep(wt):
    """An earlier compare killed outright (SIGKILL skips road's cleanup) leaves main's checkout under the temp folder
    and registered in the repo: removed here when the pid it wrote has ended. Only folders this file made, each by the
    pid file it wrote, never the newest folder by name (AGENTS.md's trap): a live compare's checkout is never touched."""
    tmp = tempfile.gettempdir()
    try:
        names = os.listdir(tmp)
    except OSError:
        return
    for name in names:
        d = os.path.join(tmp, name)
        if not name.startswith("check-main-") or not os.path.isdir(d):
            continue
        try:
            with open(os.path.join(d, "pid")) as f:
                pid = int(f.read().strip())
        except (OSError, ValueError):
            continue
        if alive(pid):
            continue
        git(wt, "worktree", "remove", "--force", os.path.join(d, "main"), ok=(0, 1, 128))
        shutil.rmtree(d, ignore_errors=True)
    git(wt, "worktree", "prune", ok=(0, 1, 128))


def main_checkout(wt, base):
    """A detached checkout of BASE in a temporary folder that names its owner's pid (sweep's mark); a project's .env
    linked as every worktree of it is (git-workflow), unless the base tracks one."""
    tmp = tempfile.mkdtemp(prefix="check-main-")
    with open(os.path.join(tmp, "pid"), "w") as f:
        f.write("%d\n" % os.getpid())
    mwt = os.path.join(tmp, "main")
    git(wt, "worktree", "add", "--detach", "-q", mwt, base)
    env = os.path.join(wt, ".env")
    if os.path.lexists(env) and not os.path.lexists(os.path.join(mwt, ".env")):
        os.symlink(os.path.realpath(env), os.path.join(mwt, ".env"))
    return tmp, mwt


def road(wt, out, check, hand=None):
    wt, out = os.path.realpath(wt), os.path.realpath(out)
    procs, tmp, mwt = [], None, None

    def on_signal(n, _frame):
        raise Stopped("interrupted by signal %d" % n)

    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        if signal.getsignal(s) != signal.SIG_IGN:   # bash's rule: a signal ignored at entry (nohup's HUP) stays so
            signal.signal(s, on_signal)
    work = os.path.join(out, "main-red")
    for stale in (RECORD, REPORT):   # a caller polls for the record: an earlier compare's must not answer for this one
        try:
            os.unlink(os.path.join(out, stale))
        except FileNotFoundError:
            pass
    try:
        sweep(wt)
        try:
            first = Run.read(out)
        except Unreadable:
            first = None
        branch_dirs = [out]
        # a run already lost (a CI red, a command with no verdict): judged as it is, no command run for nothing
        if first and not first.ci_red and not first.no_verdict and first.unrun:
            shutil.rmtree(work, ignore_errors=True)
            # owed commands: run on the branch here, under check's own rules (unattended, main's line only)
            print("check: main-red — running %d UNRUN command(s) on the branch" % len(first.unrun), flush=True)
            child(check, wt, os.path.join(work, "branch"), first.unrun, procs)
            branch_dirs.append(os.path.join(work, "branch"))
        # the rules that need no main run first: main's checkout and run only when none of them stops
        rec = judge(wt, branch_dirs, None, need_main=False, hand=hand)
        if rec["verdict"] == "needs_main":
            red = []
            for d in branch_dirs:
                red += [c for c in Run.read(d).red() if c not in red]
            base = git(wt, "merge-base", base_ref(wt), "HEAD")
            tmp, mwt = main_checkout(wt, base)
            print("check: main-red — running %d red command(s) on main's tree at %s" % (len(red), base[:12]), flush=True)
            main_dir = os.path.join(work, "main")
            shutil.rmtree(main_dir, ignore_errors=True)
            child(check, mwt, main_dir, red, procs)
            rec = judge(wt, branch_dirs, main_dir, hand=hand)
        elif rec["verdict"] == "stop":
            rec["note"] = "no main run made: the branch's own run already stops"
    except (Stopped, Unreadable) as e:
        rec = stopped(wt, out, str(e))
    finally:
        for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(s, signal.SIG_IGN)
        stop_children(procs)
        if mwt:
            git(wt, "worktree", "remove", "--force", mwt, ok=(0, 1, 128))
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    write_record(rec, out, wt)
    say(rec)
    print("record: %s" % os.path.join(out, REPORT), flush=True)
    return 0 if rec["verdict"] == "land" else 1


def main(argv):
    ap = argparse.ArgumentParser(prog="check_compare.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="verb", required=True)
    r = sub.add_parser("run")
    r.add_argument("worktree")
    r.add_argument("out")
    r.add_argument("--check", required=True)
    r.add_argument("--refuse", help="check refused the call: write this stop record and exit 2")
    r.add_argument("--no-state", action="store_true", help="no copy in the worktree's git dir (no worktree was named)")
    j = sub.add_parser("judge")
    j.add_argument("worktree")
    j.add_argument("--branch", action="append", required=True)
    j.add_argument("--main")
    j.add_argument("--write")
    for p in (r, j):
        p.add_argument("--hand-failed", action="append", default=None, metavar="COMMAND",
                       help="an UNRUN command whose hand run failed (repeatable)")
        p.add_argument("--hand-all-passed", action="store_true", help="every UNRUN command's hand run passed")
    m = sub.add_parser("meta")
    m.add_argument("--worktree", required=True)
    m.add_argument("--out", required=True)
    m.add_argument("--road", choices=("ci", "local"), required=True)
    m.add_argument("--ci-unknown", action="store_true")
    m.add_argument("--ci-covered", default="")
    m.add_argument("--commands", default="")
    m.add_argument("--partial", default="")
    h = sub.add_parser("rehead")
    h.add_argument("--worktree", required=True)
    h.add_argument("--out", required=True)
    c = sub.add_parser("cases")
    c.add_argument("log")
    a = ap.parse_args(argv)
    hand = None
    if a.verb in ("run", "judge"):
        hand = list(a.hand_failed or ()) if (a.hand_failed or a.hand_all_passed) else None
        if a.hand_failed and a.hand_all_passed:
            if a.verb == "judge":
                print("check_compare: --hand-failed and --hand-all-passed say opposite things", file=sys.stderr)
                return 2
            a.refuse = a.refuse or "--hand-failed and --hand-all-passed say opposite things"
    if a.verb == "rehead":
        rehead(a.worktree, a.out)
        return 0
    if a.verb == "meta":
        try:
            meta(a.worktree, a.out, a.road, not a.ci_unknown, a.ci_covered, a.commands, a.partial)
        except OSError as e:
            print("check: no run meta written (%s)" % (e.strerror or type(e).__name__), file=sys.stderr)
        return 0
    if a.verb == "cases":
        try:
            fails, oks, problems = read_log(a.log, normalizer([]))
        except Unreadable as e:
            print(e, file=sys.stderr)
            return 2
        for k in sorted(fails):
            print("FAIL %s%s" % (k, " (x%d)" % fails[k] if fails[k] > 1 else ""))
        for k in sorted(oks):
            print("ok %s" % k)
        for p in problems:
            print("PROBLEM %s" % p)
        return 0 if fails and not problems else 1
    if a.verb == "run" and a.refuse and os.path.isdir(a.out):
        # the poller's answer too: a refusal is never a silence it waits on, whatever else check refused
        rec = stopped(a.worktree, a.out, "refused: %s" % a.refuse)
        write_record(rec, os.path.realpath(a.out), a.worktree, state=not a.no_state)
        print("check: %s" % a.refuse, file=sys.stderr)
        return 2
    if not os.path.isdir(a.worktree):
        print("check_compare: no such worktree: %s" % a.worktree, file=sys.stderr)
        return 2
    if a.verb == "run":
        if not os.path.isdir(a.out):
            print("check_compare: no such run folder: %s" % a.out, file=sys.stderr)
            return 2
        try:
            return road(a.worktree, a.out, a.check, hand)
        except Exception as e:  # noqa: BLE001  # cq: broad-except any bug becomes a stop record, never a land
            tb = e.__traceback__
            while tb and tb.tb_next:
                tb = tb.tb_next
            rec = stopped(a.worktree, a.out, "internal error: %s at check_compare.py:%s" % (
                type(e).__name__, tb.tb_lineno if tb else "?"))
            write_record(rec, os.path.realpath(a.out), a.worktree)
            say(rec)
            return 1
    rec = judge(a.worktree, a.branch, a.main, hand=hand)
    if a.write:
        write_record(rec, os.path.realpath(a.write), a.worktree, state=False)
    say(rec)
    return 0 if rec["verdict"] == "land" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
