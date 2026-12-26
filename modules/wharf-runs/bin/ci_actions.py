"""One bounded, read-only answer from GitHub Actions: a JSON object, or the log of one job (park-wakes-redo S41,
docs/park-wakes-redo-2026-12-22/ci-comparison.md). Internal, never a command: the CI comparison's reader builds on it.

Evidence is whole or it is `Unknown`. A call that is refused, cut by the deadline, past its size or not readable raises
`Unknown`, whose text is a fixed reason: never a byte of the answer or of gh's stderr, which may hold a token, a URL or a
name. Every call of one `Actions` shares the deadline it was made with (a park pass's `until`); at the deadline or past a
size its gh is killed with its process group and reaped before the call ends. Nothing here writes: every request is a GET
on github.com, of a path in PATHS or of one job's log.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import selectors
import signal
import subprocess
import time
from typing import NamedTuple
from urllib.parse import urlencode

import check_ci   # beside this file: who imports this by name has its folder on the path

check_ci.core_path.require()
import common  # noqa: E402, F401 — at import the core takes the gh gate and its no-token out of the environment

MAX_BYTES = 4 * 1024 * 1024   # of one answer's raw bytes, a job's log or a JSON page
MAX_ERR = 64 * 1024   # gh says a refusal in a line or two: more is no gh this can read
REAP_S = 5   # a killed process stuck in the kernel is left behind past this
OUT_OF_TIME = "out of time"

ID, SHA, STAMP = r"[1-9]\d{0,18}", r"[0-9a-f]{40}", r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ"
SLUG_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/(?!\.{1,2}$)[A-Za-z0-9._-]{1,100}")
PATHS = re.compile("|".join((
    "actions/jobs/" + ID,
    "actions/runs/%s(?:/attempts/%s(?:/jobs)?)?" % (ID, ID),
    r"actions/workflows/[A-Za-z0-9_-]+\.ya?ml/runs",
    "commits/%s/(?:status|check-runs)" % SHA)), re.ASCII)
QUERY = {name: re.compile(shape, re.ASCII) for name, shape in (
    ("per_page", r"[1-9]\d?|100"), ("page", r"[1-9]\d{0,3}"), ("event", "pull_request|push|schedule"),
    ("head_sha", SHA), ("branch", r"[^\x00-\x20\x7f\ud800-\udfff]{1,255}"), ("created", r"%s\.\.%s" % (STAMP, STAMP)),
    ("filter", "latest|all"))}
STATUS_RE = re.compile(r"^gh: .*\bHTTP (\d{3})\b", re.M)
# what turns gh's stderr into a trace, or its JSON into coloured text
NOISE = ("GH_DEBUG", "DEBUG", "GH_FORCE_TTY", "CLICOLOR_FORCE")


class Unknown(Exception):
    """No whole answer. Its text is safe to print and to put on the shared queue."""


class Log(NamedTuple):
    job: dict   # the API's own row of the job: a log line supplies no identity
    text: str
    sha256: str   # of the raw bytes, before any decoding


def _refused(rc: int, err: bytes) -> Unknown:
    said = err.decode("utf-8", "replace")
    status = STATUS_RE.findall(said)
    if status and status[-1] in ("404", "410"):   # GitHub answers 404 too where the login may not see it
        return Unknown("gone, or not this login's to read (HTTP %s)" % status[-1])
    parts = [check_ci.gh_refusal(said) or "exit %d" % rc] + ["HTTP " + s for s in status[-1:]]
    return Unknown("refused (%s)" % ", ".join(parts))


def _end(p: subprocess.Popen) -> None:
    """Kill what still runs of P's group and reap P. A leader that ended unreaped still names its group, so a helper
    that outlived it, holding the pipe, goes too; a GET has nothing to clean up, so no TERM first."""
    if p.returncode is None:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(p.pid, signal.SIGKILL)
        with contextlib.suppress(subprocess.TimeoutExpired):
            p.wait(timeout=REAP_S)
    p.stdout.close()
    p.stderr.close()


class Actions:
    """GETs of one repository, SLUG (`owner/name`), all of them ended by UNTIL, a time.monotonic() time."""

    def __init__(self, slug: str, until: float) -> None:
        if not isinstance(slug, str) or not SLUG_RE.fullmatch(slug):
            raise Unknown("no repository name")
        self.slug, self.until = slug, until

    def _left(self) -> float:
        left = self.until - time.monotonic()
        if left <= 0:
            raise Unknown(OUT_OF_TIME)
        return left

    def _run(self, path: str, *flags: str) -> "tuple[int, bytes, bytes]":
        """gh's exit, stdout and stderr, each whole and within its bound, or Unknown."""
        self._left()
        env = {k: v for k, v in os.environ.items() if k not in NOISE}
        try:
            p = subprocess.Popen(("gh", "api", "repos/%s/%s" % (self.slug, path), "--method", "GET",
                                  "--hostname", "github.com", *flags),
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 start_new_session=True, env=dict(env, GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1"))
        except OSError as x:
            raise Unknown("gh did not start (%s)" % type(x).__name__) from None
        out, err = bytearray(), bytearray()
        try:
            with selectors.DefaultSelector() as pipes:
                pipes.register(p.stdout, selectors.EVENT_READ, (out, MAX_BYTES, "the answer"))
                pipes.register(p.stderr, selectors.EVENT_READ, (err, MAX_ERR, "gh's stderr"))
                while pipes.get_map():
                    for key, _ in pipes.select(self._left()):
                        got, most, what = key.data
                        chunk = os.read(key.fd, 65536)
                        got += chunk
                        if len(got) > most:
                            raise Unknown("%s is past %d bytes" % (what, most))
                        if not chunk:
                            pipes.unregister(key.fileobj)
            rc = p.wait(timeout=self._left())
        except subprocess.TimeoutExpired:   # both pipes closed, and it stays
            raise Unknown(OUT_OF_TIME) from None
        finally:
            _end(p)
        return rc, bytes(out), bytes(err)

    def json(self, path: str, **query: object) -> dict:
        """The JSON object at PATH, one of PATHS, asked with QUERY's fields alone."""
        if not isinstance(path, str) or not PATHS.fullmatch(path):
            raise Unknown("no path this reads")
        for name, value in query.items():
            # a None or a list has a text too, and a branch may be spelled as that text
            if type(value) not in (str, int) or name not in QUERY or not QUERY[name].fullmatch(str(value)):
                raise Unknown("no query this asks")
        rc, out, err = self._run(path + ("?" + urlencode(query) if query else ""))
        if rc:
            raise _refused(rc, err)
        try:
            body = json.loads(out.decode("utf-8"))
        except (ValueError, RecursionError):   # bad UTF-8 is a ValueError too
            body = None
        if not isinstance(body, dict):
            raise Unknown("the answer is no JSON object")
        return body

    def job(self, job_id: int, run_id: int, attempt: int) -> dict:
        """The job JOB_ID as the API has it, only where it is of RUN_ID's ATTEMPT: a rerun gives a job a new id."""
        want = (job_id, run_id, attempt)
        if not all(type(n) is int and n > 0 for n in want):
            raise Unknown("no job, run or attempt number")
        row = self.json("actions/jobs/%d" % job_id)
        if (row.get("id"), row.get("run_id"), row.get("run_attempt")) != want:
            raise Unknown("the job is not that run attempt's")
        return row

    def log(self, job_id: int, run_id: int, attempt: int) -> Log:
        """The whole log of that one job, once it has ended."""
        row = self.job(job_id, run_id, attempt)
        if row.get("status") != "completed":
            raise Unknown("the job has not ended")
        path = "actions/jobs/%d/logs" % job_id
        # gh refuses an answer holding terminal escapes, as most logs do, unless told to pass them; an older gh has
        # neither the flag nor that refusal
        rc, out, err = self._run(path, "--allow-escape-sequences")
        if rc and b"unknown flag" in err:
            rc, out, err = self._run(path)
        if rc:
            raise _refused(rc, err)
        try:
            text = out.decode("utf-8")
        except UnicodeDecodeError:
            raise Unknown("the log is not UTF-8") from None
        if not text.strip():
            raise Unknown("the log is empty")
        return Log(row, text, hashlib.sha256(out).hexdigest())
