#!/usr/bin/env python3
"""park-wakes-redo S41: one bounded answer from GitHub Actions (bin/ci_actions.py), its gh a stand-in on PATH. No network,
no login. Run by test_main_red.sh, or alone. Every name and number is synthetic."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import ci_actions as ca

JOB, RUN, SECRET = 71, 900, "hush-hush"
ROW = {"id": JOB, "run_id": RUN, "run_attempt": 2, "status": "completed", "conclusion": "failure"}
NOISE = ("GH_DEBUG", "DEBUG", "GH_FORCE_TTY", "CLICOLOR_FORCE")
SAID = {"GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1"}
# It logs its arguments and gh's switches, holds a lock for as long as it or a child of it lives, then answers as the
# case's plan says. A `child` keeps both pipes open long after the script itself has ended.
GH = r'''#!%s
import fcntl, json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
hold = open(os.path.join(here, "alive"), "w")
fcntl.flock(hold, fcntl.LOCK_SH)
with open(os.path.join(here, "calls"), "a") as f:
    told = {k: v for k, v in os.environ.items() if k.startswith("GH_") or k in ("DEBUG", "CLICOLOR_FORCE")}
    f.write(json.dumps([sys.argv[1:], told]) + "\n")
with open(os.path.join(here, "plan.json")) as f:
    plan = json.load(f)
part = plan["log" if "/logs" in sys.argv[2] else "json"]
if part.get("old") and "--allow-escape-sequences" in sys.argv:
    sys.exit("unknown flag: --allow-escape-sequences")
if part.get("child") and not os.fork():
    time.sleep(120)
    os._exit(0)
if part.get("flood"):
    while True:
        os.write(2, b"x" * 4096)
if part.get("file"):
    with open(part["file"], "rb") as f:
        sys.stdout.buffer.write(f.read())
    sys.stdout.flush()
sys.stderr.write(part.get("err", ""))
sys.exit(part.get("rc", 0))
'''


class Kept(subprocess.Popen):
    made: list = []

    def __init__(self, *args, **kwargs):
        self.made.append(self)
        super().__init__(*args, **kwargs)


class Bounded(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = Path(tmp.name)
        (self.t / "gh").write_text(GH % sys.executable)
        (self.t / "gh").chmod(0o755)
        Kept.made.clear()
        for p in (patch.dict(os.environ, dict({k: "1" for k in NOISE}, PATH="%s:%s" % (self.t, os.environ["PATH"]))),
                  patch.object(subprocess, "Popen", Kept)):
            p.start()
            self.addCleanup(p.stop)
        for name in [k for k in os.environ if k.startswith("GH_") and k not in NOISE]:
            del os.environ[name]   # the caller's own; patch.dict puts it back
        self.gh = ca.Actions("sam/shop", time.monotonic() + 60)

    def plan(self, log=b"", job=ROW, **ways):
        """The stand-in's answers: JOB as JSON (bytes as they are) and LOG's bytes, ended in one of the script's WAYS."""
        plan = {}
        for name, body in (("json", job if isinstance(job, bytes) else json.dumps(job).encode()), ("log", log)):
            (self.t / name).write_bytes(body)
            plan[name] = dict(ways if name == "log" else {}, file=str(self.t / name))
        (self.t / "plan.json").write_text(json.dumps(plan))

    def calls(self):
        with contextlib.suppress(FileNotFoundError):
            return [json.loads(line)[0] for line in (self.t / "calls").read_text().splitlines()]
        return []

    def refused(self, want, call, *args, **query):
        with self.assertRaises(ca.Unknown) as got:
            call(*args, **query)
        self.assertIn(want, str(got.exception))
        self.assertNotIn(SECRET, str(got.exception))

    def log(self):
        return self.gh.log(JOB, RUN, 2)

    def nothing_left(self):
        """Every gh is reaped, and no child of one still holds the stand-in's lock (its own sleep is two minutes)."""
        self.assertNotIn(None, [p.returncode for p in Kept.made])
        with open(self.t / "alive", "r+") as f:   # there: the stand-in had started
            for _ in range(100):
                with contextlib.suppress(BlockingIOError):
                    return fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                time.sleep(0.05)
        self.fail("a process of the call is still running")

    def test_a_log_at_the_limit_is_whole_and_one_byte_more_is_unknown(self):
        raw = "\ufeffcaf\u00e9\r\n\x1b[31mFAIL\x1b[0m\n".encode()
        raw += b"x" * (ca.MAX_BYTES - len(raw))
        self.plan(raw)
        got = self.log()
        self.assertEqual((got.job, got.sha256, got.text == raw.decode()), (ROW, hashlib.sha256(raw).hexdigest(), True))
        self.assertEqual(self.calls()[1], ["api", "repos/sam/shop/actions/jobs/71/logs", "--method", "GET", "--hostname",
                                           "github.com", "--allow-escape-sequences"])
        self.assertEqual(json.loads((self.t / "calls").read_text().splitlines()[1])[1], SAID)
        self.plan(raw + b"x", child=True)
        self.refused("past %d bytes" % ca.MAX_BYTES, self.log)
        self.nothing_left()

    def test_json_has_the_same_limit_and_must_be_an_object(self):
        body = json.dumps(ROW).encode()
        self.plan(job=body + b" " * (ca.MAX_BYTES - len(body)))
        self.assertEqual(self.gh.json("actions/jobs/71"), ROW)
        self.plan(job=body + b" " * (ca.MAX_BYTES - len(body) + 1))
        self.refused("past", self.gh.json, "actions/jobs/71")
        for bad in (b"", b"{", b"[]", b'{"a": "\xff"}', b"[" * 200_000):
            self.plan(job=bad)
            self.refused("no JSON object", self.gh.json, "actions/jobs/71")

    def test_a_stderr_flood_ends_the_call_and_the_process(self):
        self.plan(b"ok\n", flood=True, child=True)
        self.refused("gh's stderr is past", self.log)
        self.nothing_left()

    def test_a_pipe_a_child_holds_open_ends_at_the_deadline_with_no_partial_log(self):
        self.plan(b"half a log\n", child=True)
        real, late = time.monotonic, []

        def clock():   # the log's own call has started: a third of a second is left, then none, however slow the host is
            if len(self.calls()) < 2:
                return real()
            late.append(True)
            return self.gh.until - (0.3 if len(late) == 1 else 0)

        with patch.object(ca, "time", SimpleNamespace(monotonic=clock)):
            self.refused(ca.OUT_OF_TIME, self.log)
        self.assertGreater(len(late), 1)
        self.nothing_left()

    def test_calls_share_one_deadline_and_none_starts_past_it(self):
        self.plan(b"ok\n")
        real, late = time.monotonic, []
        with patch.object(ca, "time", SimpleNamespace(monotonic=lambda: self.gh.until if late else real())):
            self.gh.job(JOB, RUN, 2)
            late.append(True)
            self.refused(ca.OUT_OF_TIME, self.log)
        self.assertEqual(len(self.calls()), 1)

    def test_a_log_that_is_not_text_or_is_empty_is_unknown(self):
        for raw, want in ((b"ok \xff\n", "not UTF-8"), (b" \n", "empty")):
            self.plan(raw)
            self.refused(want, self.log)

    def test_a_refusal_says_its_status_and_never_ghs_words(self):
        for err, want in (("gh: HTTP 410\n", "gone, or not this login's to read (HTTP 410)"),
                          ("gh: Not Found (HTTP 404)\n", "HTTP 404"),
                          ("gh: Resource not accessible by %s (HTTP 403)\n" % SECRET, "refused (auth, HTTP 403)"),
                          ("gh: API rate limit exceeded for %s (HTTP 403)\n" % SECRET, "refused (rate limit, HTTP 403)"),
                          ("%s\n" % SECRET, "refused (exit 1)")):
            self.plan(b"a part of it %s\n" % SECRET.encode(), rc=1, err=err)
            self.refused(want, self.log)

    def test_a_replaced_or_running_job_is_unknown_and_its_log_is_never_asked_for(self):
        for other, want in ((dict(ROW, id=72), "not that run"), (dict(ROW, run_id=901), "not that run"),
                            (dict(ROW, run_attempt=3), "not that run"), ({}, "not that run"),
                            (dict(ROW, status="in_progress"), "not ended")):
            self.plan(b"ok\n", job=other)
            self.refused(want, self.log)
        self.assertFalse([c for c in self.calls() if c[1].endswith("/logs")])

    def test_an_older_gh_is_asked_again_without_the_flag(self):
        self.plan(b"ok\n", old=True)
        self.assertEqual(self.log().text, "ok\n")

    def test_no_other_repository_path_or_query_reaches_gh(self):
        for slug in ("shop", "sam/..", "sam/shop/x", "{owner}/{repo}", "-x/shop", "sam/shop\n", None):
            self.refused("no repository", ca.Actions, slug, 0)
        for path in ("", "actions/jobs/0", "actions/jobs/71/logs", "actions/jobs/71/../../x", "actions/runs/9/rerun",
                     "commits/main/status", "actions/jobs/71\n", "/user", None):
            self.refused("no path", self.gh.json, path)
        for query in ({"q": "x"}, {"page": "1&x=2"}, {"event": "issues"}, {"head_sha": "abc"}, {"created": ">2026-01-01"},
                      {"branch": None}, {"branch": ["x"]}, {"branch": "x\udcff"}, {"page": True}):
            self.refused("no query", self.gh.json, "actions/workflows/check.yml/runs", **query)
        for ids in ((True, RUN, 2), (1.5, RUN, 2), ("71", RUN, 2), (JOB, 0, 2)):
            self.refused("number", self.gh.log, *ids)
        self.assertEqual(self.calls(), [])
        self.plan(job={"total_count": 0, "workflow_runs": []})
        self.gh.json("actions/workflows/check.yml/runs", branch="a&b", created="2026-12-01T00:00:00Z..2026-12-02T00:00:00Z")
        self.assertEqual(self.calls()[0][1], "repos/sam/shop/actions/workflows/check.yml/runs?branch=a%26b"
                         "&created=2026-12-01T00%3A00%3A00Z..2026-12-02T00%3A00%3A00Z")

    def test_a_gh_that_does_not_start_is_unknown(self):
        with patch.dict(os.environ, {"PATH": str(self.t / "none")}):
            self.refused("did not start (FileNotFoundError)", self.gh.job, JOB, RUN, 2)


if __name__ == "__main__":
    unittest.main()
