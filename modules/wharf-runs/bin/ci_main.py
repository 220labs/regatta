"""The one main run a comparison or a release is judged by (park-wakes-redo S51), under "Which run counts" in
docs/park-wakes-redo-2026-12-22/ci-comparison.md. Internal, never a command: main_red.py's CI comparison builds on it.

The order comes from main's own line and the workflow's run numbers, never from a result: the first run in that order that
owed the Linux list decides, and one that does not read whole ends the search as `Unknown` with a fixed reason. No later
or older run stands in for it, so a pass, a cancelled night or a failed plan is never stepped over to reach a red.

Pushes and schedules are all it lists, as the design asks: a night started by hand is not seen. Two kinds of run owed
no Linux share, each by its own evidence, and are passed over: a push whose every job was skipped (GitHub's `skipped`
for the run), and a night whose every attempt had both plan jobs skipped and ran nothing but the Macs' whole-line parts
(Sunday's cron).
The day itself is no evidence: a cron has started 19 hours late. Any other push is one this has no audit of.

What comes back is an inventory, not a verdict: each job of the revision's Linux list once, as that attempt ran it, red or
green. That its steps, setup and log are what they should be is ci_profile's and ci_log's to say.
"""
from __future__ import annotations

import contextlib
from pathlib import Path
import re
from typing import Iterator, Mapping, NamedTuple, Sequence

import ci_actions
from ci_actions import Actions, Unknown, at
import ci_profile

WORKFLOW, BRANCH, LINUX_IDS = ci_profile.MAIN_WORKFLOW, "main", ".github/ci/linux-ids"
PLAN, TWIN_PLAN, TWIN_SUITE = "nightly-plan", "plan", "suite"
UNFILLED = "nightly-linux (${{ matrix.id }})"   # the name GitHub shows for a matrix job skipped before it had an id
NIGHT_RE = re.compile(r"nightly-linux \(([a-z0-9][a-z0-9-]*)\)", re.ASCII)
PART_RE = re.compile(r"check \(nightly ([1-9])/([1-9])\)", re.ASCII)
ENDS = ("success", "failure")


class Main(NamedTuple):
    """A main run that owed the Linux list and ran all of it."""

    run: Mapping   # its row, read again after its jobs
    jobs: Mapping[str, Mapping]   # the job of each id on its revision's Linux list


class Red(NamedTuple):
    """What a release needs of a recorded main red: plain values, to be saved with the evidence."""

    run_id: int
    run_number: int
    run_attempt: int
    head_sha: str
    created_at: str
    ended_at: str   # its last Linux job's end


def red_of(main: Main) -> Red:
    if not any(j["conclusion"] == "failure" for j in main.jobs.values()):
        raise Unknown("the main run has no red Linux job")
    return Red(*(main.run[k] for k in ("id", "run_number", "run_attempt", "head_sha", "created_at")),
               max((j["completed_at"] for j in main.jobs.values()), key=at))


@contextlib.contextmanager
def _one_unknown() -> Iterator[None]:
    """ci_profile's Unknown as ci_actions': a caller here has one to catch."""
    try:
        yield
    except ci_profile.Unknown as x:
        raise Unknown(str(x)) from None


def _skipped(job: Mapping) -> bool:
    return (job.get("status"), job.get("conclusion")) == ("completed", "skipped")


def _ours(api: Actions, row: Mapping) -> Mapping:
    """ROW, once it names this repository, on both sides, and the check's workflow."""
    repos = [row.get(k) for k in ("repository", "head_repository")]
    if [r.get("full_name") if isinstance(r, dict) else None for r in repos] != [api.slug] * 2 or row.get("path") != WORKFLOW:
        raise Unknown("a run of another repository or workflow")
    return row


class _Line:
    """Main's first-parent line up to TIP, and where a commit stands on it: the older the lower."""

    def __init__(self, repo: ci_profile.GitRepo, tip: str) -> None:
        self.repo, line = repo, repo.line(tip)
        self.places = {sha: len(line) - n for n, sha in enumerate(line)}

    def place(self, sha: object) -> int:
        if not isinstance(sha, str) or sha not in self.places:
            raise Unknown("a commit that is not on main's line up to the tip")
        return self.places[sha]

    def linux_ids(self, sha: str) -> set:
        """The Linux list at SHA, read as share.sh reads it: `#` to the line's end, and all white space, dropped."""
        try:
            text = self.repo.read(sha, LINUX_IDS)[1].decode("utf-8")
        except UnicodeDecodeError:
            raise Unknown("the revision's Linux list does not read") from None
        ids = list(filter(None, ("".join(row.split("#", 1)[0].split()) for row in text.split("\n"))))
        if not ids or len(set(ids)) != len(ids) or not all(map(ci_profile.ID_RE.fullmatch, ids)):
            raise Unknown("the revision's Linux list does not read")
        return set(ids)


def _candidates(api: Actions, line: _Line, window: "tuple[str, str]") -> list:
    """The runs of WINDOW that ran anything, the oldest first: by their commit's place on main, then by run number."""
    rows = [_ours(api, r) for event in ("push", "schedule")
            for r in api.runs("check.yml", event, branch=BRANCH, created=window)]
    # a rerun that skipped everything hides an attempt that may have run
    ran = [r for r in rows if not (r["event"] == "push" and _skipped(r) and r["run_attempt"] == 1)]
    ran.sort(key=lambda r: (line.place(r.get("head_sha")), r["run_number"]))
    if any(a["run_number"] >= b["run_number"] for a, b in zip(ran, ran[1:])):
        raise Unknown("main's runs are not in the order of its commits")
    return ran


def _named(jobs: "Sequence[Mapping]") -> "dict[str, Mapping]":
    names = {j["name"]: j for j in jobs if isinstance(j.get("name"), str)}
    if len(names) != len(jobs):
        raise Unknown("a main run names a job twice, or not at all")
    return names


def _owed_no_linux(names: Mapping[str, Mapping]) -> bool:
    """Whether a night's jobs show that no Linux share was due. A night still running can show it: a skip is final."""
    ran = [n for n, j in names.items() if not _skipped(j)]
    parts = [PART_RE.fullmatch(n) for n in ran]
    return (all(n in names for n in (PLAN, TWIN_PLAN, TWIN_SUITE, UNFILLED)) and bool(parts) and all(parts)
            and {m.groups() for m in parts} == {(str(k), str(len(parts))) for k in range(1, len(parts) + 1)})


def _inventory(api: Actions, line: _Line, row: Mapping) -> "Main | None":
    """The whole Linux list ROW's newest attempt ran, None where it owed none, or Unknown."""
    if row["event"] != "schedule":
        if row.get("status") != "completed":   # it may yet be skipped whole
            raise Unknown("a main run has not ended")
        raise Unknown("a push to main ran, and there is no audit of a push")
    n, sha = row["run_attempt"], row["head_sha"]
    jobs = api.jobs(row["id"], n)
    names = _named(jobs)
    if any((j.get("head_sha"), j["run_attempt"]) != (sha, n) for j in jobs):
        raise Unknown("a job that is not of its main run's attempt")
    if _owed_no_linux(names):
        if not all(_owed_no_linux(_named(api.jobs(row["id"], k))) for k in range(1, n)):   # its rerun must not hide a red
            raise Unknown("an earlier attempt of a main run may have run the Linux list")
        return None
    if row.get("status") != "completed":
        raise Unknown("a main run has not ended")
    if row.get("conclusion") not in ENDS:
        raise Unknown("a main run was cut short")
    plan = names.get(PLAN, {})
    if (plan.get("status"), plan.get("conclusion")) != ("completed", "success"):
        raise Unknown("a main run's Linux plan did not pass")
    if any(not _skipped(j) for name, j in names.items() if name == TWIN_PLAN or name.split(" (")[0] == TWIN_SUITE):
        raise Unknown("a main run with a second Linux matrix")
    linux = {name: j for name, j in names.items() if name.startswith("nightly-linux")}
    ids = {m.group(1): linux[m.string] for m in map(NIGHT_RE.fullmatch, linux) if m}
    if len(ids) != len(linux) or set(ids) != line.linux_ids(sha):
        raise Unknown("a main run's matrix is not its revision's Linux list")
    if any(j.get("status") != "completed" or j.get("conclusion") not in ENDS for j in ids.values()):
        raise Unknown("a main run has a Linux job with no result")
    began = at(row.get("run_started_at"))
    if not all(began <= at(j.get("started_at")) <= at(j.get("completed_at")) for j in (plan, *ids.values())):
        raise Unknown("a main run's attempt lists jobs it did not run")   # a rerun of the failed ones lists the rest again
    if row["conclusion"] == "success" and any(j["conclusion"] == "failure" for j in ids.values()):
        raise Unknown("a main run and its jobs do not agree")
    again = _ours(api, api.run(row["id"]))
    if any(again.get(k) != row.get(k) for k in ("run_number", "run_attempt", "head_sha", "head_branch", "event", "status",
                                                "conclusion", "created_at", "run_started_at")):
        raise Unknown("a main run changed while it was read")
    return Main(again, ids)


def _first(api: Actions, line: _Line, rows: "Sequence[Mapping]") -> "Main | None":
    """The first of ROWS, in the order given, that owed the Linux list; None where none did."""
    return next(filter(None, (_inventory(api, line, r) for r in rows)), None)


def for_comparison(api: Actions, wt: "str | Path", *, observed: str, tip: str, failed: str, now: str) -> Main:
    """The main run a build's red at FAILED is compared with, OBSERVED being main as the build saw it: the newest on that
    commit or an older one, and only where a week either side has none, the first after FAILED on a later one. TIP is
    main as read by NOW, the time of reading; a run on a commit past it is Unknown."""
    with _one_unknown():
        line = _Line(ci_profile.GitRepo(wt, api.until), tip)
        here = line.place(observed)
        rows = _candidates(api, line, ci_actions.around(failed, now))
        older = [r for r in rows if line.place(r["head_sha"]) <= here]
        found = _first(api, line, older[::-1])
        if found is None:
            found = _first(api, line, [r for r in rows[len(older):] if at(r["created_at"]) > at(failed)])
        if found is None:
            raise Unknown("no main run owed the Linux list within a week of the failure")
        return found


def for_release(api: Actions, wt: "str | Path", reds: "Sequence[Red]", *, observed: str, tip: str, failed: str,
                now: str) -> Main:
    """The newest main run that can end a wait on REDS, whatever its result: on a commit after each red's and not before
    OBSERVED, with a higher run number, and created after FAILED (the build's own red) and after each red had ended."""
    if not reds:
        raise Unknown("no recorded main red")
    with _one_unknown():
        line = _Line(ci_profile.GitRepo(wt, api.until), tip)
        here, after = line.place(observed), at(failed)
        for red in reds:
            was, newest = (_ours(api, api.run(red.run_id, n)) for n in (red.run_attempt, None))
            # the creation is the run's own, as red_of saved it: an attempt's address may answer a later one
            if (was["run_number"], was.get("head_sha"), newest.get("created_at"), was.get("status"), was.get("conclusion")) \
                    != (red.run_number, red.head_sha, red.created_at, "completed", "failure"):
                raise Unknown("a recorded main red is not what was recorded")
            if newest.get("status") != "completed":
                raise Unknown("a recorded main red is running again")
            # the newest row's last change too: a saved end may be damaged, and a rerun may have failed later still
            after = max(after, at(red.ended_at), at(newest.get("updated_at")))
        place, number = max(line.place(red.head_sha) for red in reds), max(red.run_number for red in reds)
        rows = [r for r in _candidates(api, line, (min((red.created_at for red in reds), key=at), now))
                if line.place(r["head_sha"]) > place and r["run_number"] > number
                and line.place(r["head_sha"]) >= here and at(r["created_at"]) > after]
        found = _first(api, line, rows[::-1])
        if found is None:
            raise Unknown("no newer main run on a later commit yet")
        return found
