"""Saved GitHub Actions answers for the CI readers' cases, offline (park-wakes-redo S40): real attempts, scrubbed.

fixtures/ci-actions/attempts.json holds one entry per attempt: `run` and `jobs` as the API gave them, `total_count`, and
`others`, the names of the jobs left out by conclusion. Ids, run numbers, revisions, branches, runners and the
repository are stand-ins; times, step names, labels and conclusions are GitHub's.

fixtures/ci-actions/logs/<job id>.txt is a real job's log, the same stand-ins in it, cut to what a reader parses: the
checkout, the tools, the outer command, each member's exit and every line check_compare.cases counts as a failure.
`<time> [fixture: N lines omitted]` stands for each cut, so a long member's passing cases are not all there. A job with
no file has no saved log, and `Provider.job_log` raises for it. A case that changes a log puts its own text in
`Provider.logs`: that one is synthetic.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

SAVED = Path(__file__).resolve().parent / "fixtures/ci-actions"
ATTEMPTS, LOGS = SAVED / "attempts.json", SAVED / "logs"
PR, NIGHTLY = ".github/workflows/check-linux.yml", ".github/workflows/check.yml"


class Missing(Exception):
    """An answer the saved examples do not hold: a reader takes it as unknown, never as empty."""


class Provider:
    """The saved attempts behind the reads a comparison makes. Every answer is a copy, so a case may change it."""

    def __init__(self, path: Path = ATTEMPTS) -> None:
        self.attempts = {(a["run"]["id"], a["run"]["run_attempt"]): a for a in json.loads(path.read_text())}
        self.logs: dict[int, str] = {}

    def _attempt(self, run_id: int, attempt: int | None) -> dict:
        """One attempt, the latest where none is named, as the API's run endpoint answers."""
        n = attempt or max((n for r, n in self.attempts if r == run_id), default=0)
        if (run_id, n) not in self.attempts:
            raise Missing("run %s attempt %s is not saved" % (run_id, attempt))
        return self.attempts[run_id, n]

    def run(self, run_id: int, attempt: int | None = None) -> dict:
        return copy.deepcopy(self._attempt(run_id, attempt)["run"])

    def jobs(self, run_id: int, attempt: int | None = None) -> dict:
        """The saved jobs under the attempt's true total: short of it, so no reader may take them as complete."""
        got = self._attempt(run_id, attempt)
        return copy.deepcopy({"total_count": got["total_count"], "jobs": got["jobs"]})

    def runs(self, path: str, event: str) -> list:
        """The latest attempt of each saved run of one workflow and event, newest first: never a whole
        window. A pair with none saved is no answer: GitHub was not asked."""
        latest = [self.run(r) for r in {r for r, _n in self.attempts}]
        got = [r for r in latest if (r["path"], r["event"]) == (path, event)]
        if not got:
            raise Missing("no %s run of %s is saved" % (event, path))
        return sorted(got, key=lambda r: r["created_at"], reverse=True)

    def job_log(self, job_id: int) -> str:
        if job_id in self.logs:
            return self.logs[job_id]
        path = LOGS / ("%d.txt" % job_id)
        if not path.is_file():
            raise Missing("the log of job %s is not saved" % job_id)
        return path.read_bytes().decode()   # the bytes as GitHub sent them: its first mark and no newline changed
