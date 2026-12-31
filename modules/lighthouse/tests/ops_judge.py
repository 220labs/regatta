"""`ops judge`'s cases (issue-loop S28), over a real scratch repository: the step's six by name, then each wall. GitHub and
the vendors are strict stand-ins: a read nobody expects fails the case."""
import calendar
import contextlib
import copy
import fcntl
import io
import json
import os
from pathlib import Path
import re
import select
import shutil
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

OPS, ROOT = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(OPS.parents[2] / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(ROOT, "ops_judge.sh")
sys.path.insert(0, str(OPS.parent.parent / "lib"))
import find_core  # noqa: E402
sys.path.insert(0, find_core.hooks())
import common  # noqa: E402
import fence  # noqa: E402

ops = common.load_source("ops_for_judge", str(OPS))
J, L, GH_WRITE, LAND_LOCK, REAL_COUNCIL, REAL_TURN = (
    ops.ops_judge, ops.ops_land, ops.gh_write, ops.land_lock, ops.ops_judge.council, ops.ops_judge.turn)
PATH_PRESENT, common_read = J._path_present, common.config_read
LOG, SLUG, BOT, OWNER = "ex/log", "ex/demo", "acct-bot", "acct-owner"
T0 = calendar.timegm((2026, 12, 1, 0, 0, 0))   # the bugs are filed here; the repository began the day before
H = 3600
FILE, OTHER = "modules/demo/bin/parse.py", "modules/demo/bin/still.py"
DAY_FIXED = OPS.parents[2] / "plumb/lib/day_fixed.py"
SECRET = "gh" + "p_" + "A1b2" * 10   # a credential's shape, built here: no file holds one


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


class Case(unittest.TestCase):
    def setUp(self):
        self.root = ROOT / self._testMethodName
        self.clone, self.logs = self.root / "projects/demo", self.root / "logs"
        self.clone.mkdir(parents=True)
        self.git("init", "-q", "-b", "main")
        self.git("remote", "add", "origin", str(self.clone))   # GitHub's main is this repository's own; main() is a fetch
        self.commit(T0 - 24 * H, "the parser", {FILE: "def split_row(x):\n    return x\n", OTHER: "still = 1\n"})
        self.fix = self.commit(T0 + H, "parse: split rows", {FILE: "def split_row(x):\n    return x.split()\n"})
        self.main()
        self.now, self.arm, self.cap = T0 + 48 * H, True, None
        self.issues, self.comments, self.events, self.writes, self.asked = {}, {}, {}, [], []
        self.answers, self.refuse, self.runs, self.locked = {}, set(), [], False
        self.pulls = [self.pull()]
        self.reg = {"machine_account": BOT, "repos": {"demo": {"github": SLUG, "issues": "logbook"}, "log": {"github": LOG}}}
        self.c = SimpleNamespace(STOP={"sig": None}, leave_where=lambda text, name: ["a credential"] if SECRET in text else [],
                                 fence=SimpleNamespace(leave_names=fence.leave_names))
        self.wall, self.gate, self.places, self.during, self.lost = None, (None, None), {}, None, None
        for obj, name, value in ((ops.common, "read_registry", lambda: (self.reg, False)),
                                 (ops.common, "host_name", lambda: "server"),
                                 (ops.common, "owner_login", lambda *_: OWNER),
                                 (ops.common, "config_read", self.config),
                                 (ops.common, "LOG_DIR", self.logs), (ops.common, "PROJECTS", self.root / "projects"),
                                 (ops, "place_of", lambda key, reg: self.places.get(key) or ("ok" if key in reg["repos"] else ops.PLACE_GONE[0])),
                                 (ops, "repo_fenced", lambda *_: None),
                                 (ops, "desk_gate", lambda: self.gate),
                                 (ops, "armed", lambda: (self.arm, None if self.arm else "not armed")),
                                 (ops, "gh_lines", self.lines), (ops, "gh_json", self.get), (ops, "gh_write", self.write),
                                 (ops, "land_lock", lambda: None if self.locked else open(self.root / "land.lock", "a")),
                                 (J, "council", self.council), (J, "turn", self.turn),
                                 # Host ancestors are outside this filesystem fixture (and may be sandbox-denied).
                                 (J, "_path_present", lambda p: (False, "") if p.name == ".git" and p.parent in ROOT.parents else PATH_PRESENT(p)),
                                 (J, "time", SimpleNamespace(time=lambda: self.now, monotonic=time.monotonic))):
            p = patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)

    # ---- the stand-ins

    def git(self, *args, at=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        if at:
            env.update(GIT_AUTHOR_DATE="%d +0000" % at, GIT_COMMITTER_DATE="%d +0000" % at)
        return subprocess.run(["git", "-C", str(self.clone), "-c", "user.name=t", "-c", "user.email=t", *args],
                              check=True, capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL).stdout.strip()

    def commit(self, at, subject, files):
        for path, text in files.items():
            p = self.clone / path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.unlink() if text is None else p.write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-qm", subject, at=at)
        return self.git("rev-parse", "HEAD")

    def main(self):
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def config(self, key):
        return ({J.CAP_KEY: self.cap, "helm/logbook-repo": [LOG], "helm/mention": ["@" + OWNER]}.get(key), None)

    def council(self, o):
        if self.wall:
            raise ops.Refused(self.wall)
        return self.c

    def turn(self, o, c, provider, site, b, prompt, logkey):
        self.asked.append((b.n, provider, prompt))
        if self.during:
            self.during()
        got = self.answers.get(provider, self.answers.get(b.n, "VERDICT: live"))
        return dict(got) if isinstance(got, dict) else {"state": "ok", "text": got}

    def bug(self, n=1, where=FILE + " split_row()", labels=("bug",), by=BOT, at=T0, repo="demo", body="Rows are not split.", done="rows split"):
        self.issues[n] = {"number": n, "title": "parse: rows are whole", "state": "open", "user": {"login": by},
                          "labels": [{"name": x} for x in labels], "created_at": iso(at), "updated_at": iso(at),
                          "repository_url": "https://api.github.com/repos/" + LOG,
                          "body": "Repo: %s\nWhere: %s\nDone means: %s\nKey: k%d\n\n%s" % (repo, where, done, n, body)}

    def pull(self, **kw):
        return dict({"number": 9, "merged": True, "state": "closed", "merged_at": iso(T0 + 2 * H), "merge_commit_sha": self.fix,
                     "html_url": "https://github.com/ex/demo/pull/9", "body": "", "user": {"login": BOT},
                     "head": {"ref": "claude/h/2026-12-01-x", "sha": self.fix, "repo": {"full_name": SLUG}},
                     "base": {"ref": "main", "repo": {"default_branch": "main"}}}, **kw)

    def read(self, path):
        if any(x in path for x in self.refuse):
            raise ops.Refused("refused " + path)

    def lines(self, path, paginate=True):
        self.read(path)
        if path == "repos/ex/log/issues?state=open&labels=bug&per_page=100":
            return copy.deepcopy([i for i in self.issues.values() if i["state"] == "open"])
        m = re.fullmatch(r"repos/ex/log/issues/(\d+)/(events|comments)\?per_page=100", path)
        if not m:
            raise AssertionError("unexpected GitHub read " + path)
        return copy.deepcopy((self.events if m[2] == "events" else self.comments).get(int(m[1]), []))

    def get(self, path, jq=None):
        self.read(path)
        m = re.fullmatch(r"repos/ex/log/issues/(\d+)", path)
        if m:
            return copy.deepcopy(self.issues[int(m[1])])
        if path == "repos/ex/demo/commits/%s/pulls" % self.fix:
            return copy.deepcopy(self.pulls)
        if path == "repos/ex/demo/pulls/9":
            return copy.deepcopy(self.pulls[0])
        if "/compare/" in path:
            return {"status": "ahead"}
        if "/actions/workflows/" in path:
            return {"workflow_runs": self.runs}
        if "/actions/runs/" in path:
            return {"jobs": [{"name": "check", "conclusion": "success"}]}
        raise AssertionError("unexpected GitHub read " + path)

    def write(self, method, path, body):
        self.read(method + " " + path)
        self.writes.append((method, path, body))
        n = int(path.split("/issues/")[1].split("/")[0])
        self.issues[n]["updated_at"] = iso(self.now)
        if method == "POST":
            self.comments.setdefault(n, []).append({"id": len(self.writes), "body": body["body"], "user": {"login": BOT},
                                                    "created_at": iso(self.now), "updated_at": iso(self.now)})
        else:
            self.issues[n].update(body)
        if self.lost == method:   # it landed, and its reply never came
            self.lost = None
            raise ops.Refused("timed out")

    def comment(self, n, body, by=BOT, at=None):
        self.comments.setdefault(n, []).append({"id": 900, "body": body, "user": {"login": by}, "created_at": iso(at or self.now)})
        self.issues[n]["updated_at"] = iso(self.now + 1)

    # ---- what a case asks

    def go(self):
        """(exit code, output) of one pass."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = J.run(ops.OPS)
        return code, out.getvalue()

    def state(self):
        p = self.logs / "ops-judge.json"
        return json.loads(p.read_text()) if p.exists() else {}

    def followed(self):
        p = self.logs / "ops-land.json"
        return json.loads(p.read_text())["bugs"] if p.exists() else {}

    def closed(self):
        return sorted((int(p.rsplit("/", 1)[1]), b["state_reason"]) for m, p, b in self.writes if b.get("state") == "closed")

    def follow(self, n, state):
        self.logs.mkdir(exist_ok=True)
        (self.logs / "ops-land.json").write_text(json.dumps({"bugs": {"log#%d" % n: {"state": state, "pr": 7}}}), encoding="utf-8")

    def land(self, bugs, now):
        for key, b in sorted(bugs.items()):
            L.Pass(ops.OPS, now, True, bugs).one(key, b, SLUG)


class Verdicts(Case):
    def test_a_fixed_bug_with_a_cited_commit_closes_on_proof(self):
        self.bug()
        self.comment(1, "The evidence, sent with the filing.", at=T0 + 60)   # said before the read: it stops nothing
        self.issues[1]["updated_at"] = iso(T0 + 60)
        self.answers[1] = "It splits now.\nVERDICT: fixed %s" % self.fix
        code, out = self.go()
        bugs = self.followed()
        self.assertEqual((code, sorted(bugs), bugs["log#1"]["pr"], bugs["log#1"]["judged"], self.writes), (0, ["log#1"], 9, self.fix, []), out)
        self.land(bugs, self.now)
        self.assertEqual(self.closed(), [], "main's check proved nothing yet")
        self.assertTrue(any("names commit " + self.fix[:12] in w[2].get("body", "") for w in self.writes))
        self.runs = [{"id": 5, "run_number": 5, "run_attempt": 1, "event": "schedule", "head_branch": "main", "status": "completed",
                      "conclusion": "success", "head_sha": "main", "created_at": iso(T0 + 3 * H), "html_url": "https://ci/run/5"}]
        self.land(bugs, self.now + H)
        self.assertEqual(self.closed(), [(1, "completed")])

    def test_a_fixed_without_a_commit_on_main_keeps(self):
        side = self.commit(T0 + 2 * H, "never landed", {FILE: "side = 1\n"})   # origin/main stays where it was
        old = self.git("rev-parse", self.fix + "~1")
        for n, answer in enumerate(("fixed " + side, "fixed " + old, "fixed 0000000", "fixed", "fixed it in " + self.fix), 1):
            self.bug(n)
            self.answers[n] = "VERDICT: " + answer
        self.go()
        self.assertEqual((len(self.asked), self.followed(), self.writes, self.state()["owed"]), (5, {}, [], {}))

    def test_a_fixed_whose_commit_no_merged_pull_request_holds_keeps(self):
        for pulls in ([], [self.pull(merged_at=None)], [self.pull(base={"ref": "side", "repo": {"default_branch": "main"}})]):
            with self.subTest(pulls=pulls):
                self.pulls, self.answers[1] = pulls, "VERDICT: fixed " + self.fix
                self.bug()
                self.go()
                self.assertEqual((self.followed(), self.writes, self.state()["owed"]), ({}, [], {}))
                (self.logs / "ops-judge.json").unlink()

    def test_a_bug_reopened_after_that_merge_is_not_handed_on(self):
        self.bug()
        self.events[1] = [{"event": "reopened", "created_at": iso(T0 + 4 * H)}]
        self.answers[1] = "VERDICT: fixed " + self.fix
        self.assertIn("did not change since the last word", self.go()[1])
        self.assertEqual((self.asked, self.followed(), self.writes), ([], {}, []), "no read is spent on it")
        later = self.commit(T0 + 5 * H, "parse: quote rows", {FILE: "def split_row(x):\n    return x.split(',')\n"})
        self.main()
        self.now += 8 * 24 * H
        self.go()
        self.assertIn(later, self.asked[0][2])
        self.assertNotIn(self.fix, self.asked[0][2])
        self.assertEqual((self.followed(), self.writes), ({}, []))

    def gone(self, held=None):
        self.commit(T0 + 3 * H, "parse: rows go elsewhere", dict({FILE: "x = 1\n"}, **(held or {})))
        self.main()
        self.answers[1] = "VERDICT: gone " + FILE

    def test_a_gone_symbol_closes_as_not_planned(self):
        self.gone()
        self.bug()
        self.assertEqual((self.go()[0], self.closed(), len(self.comments[1])), (0, [(1, "not_planned")], 1))
        self.assertIn("`split_row`", self.comments[1][0]["body"])

    def test_a_moved_symbol_keeps(self):
        self.gone({"modules/other/lib/rows.py": "def split_row(x):\n    return x\n"})
        self.bug()
        self.assertIn("still holds a symbol", self.go()[1])
        self.assertEqual(self.writes, [])

    def test_a_gone_whose_other_symbol_came_after_the_filing_keeps(self):
        self.gone({FILE: "def new_rows(x):\n    return x\n"})
        self.bug(where=FILE + " split_row(), new_rows() (branch claude/h/x)")
        self.assertIn("still holds a symbol", self.go()[1])
        self.assertEqual(self.writes, [])
        self.commit(T0 + 60 * H, "parse: those too", {FILE: "x = 2\n"})
        self.main()
        self.now += 8 * 24 * H
        self.go()
        self.assertEqual(self.closed(), [(1, "not_planned")])
        self.assertNotIn("new_rows", self.comments[1][0]["body"], "main never held it as the bug was filed")

    def test_a_gone_said_to_stand_after_the_removal_keeps(self):
        self.gone()
        for n, by in enumerate((OWNER, "acct-else"), 1):
            self.bug(n)
            self.comment(n, "Still broken here: the rows code moved.", by, at=T0 + 20 * H)
            self.issues[n]["updated_at"] = iso(T0 + 20 * H)
            self.answers[n] = "VERDICT: gone " + FILE
        self.commit(T0 + 30 * H, "parse: something else", {FILE: "x = 2\n"})
        self.main()
        self.assertIn("at the last word on it", self.go()[1])
        self.assertEqual((len(self.asked), self.writes), (2, []))

    def test_a_gone_fetches_main_before_it_looks(self):
        self.gone()
        self.bug()
        self.commit(T0 + 40 * H, "Revert: rows go elsewhere", {FILE: "def split_row(x):\n    return x\n"})   # not fetched
        self.assertIn("still holds a symbol", self.go()[1])
        self.assertEqual(self.writes, [])

    def test_a_gone_whose_fetch_or_grep_fails_is_owed_and_not_asked_again(self):
        self.gone()
        self.bug(1)
        self.bug(2)
        self.answers[2], real = "VERDICT: live", J.git
        for fails in ("fetch", "grep"):
            def git(o, clone, *args, fails=fails, **kw):
                if args[0] == fails:
                    raise ops.Refused("git %s exited 128" % fails)
                return real(o, clone, *args, **kw)
            with patch.object(J, "git", git):
                self.go()
                self.assertEqual((self.go()[0], self.writes, sorted(self.state()["owed"])), (3, [], ["1"]), fails)
        self.assertEqual([n for n, _, _ in self.asked], [1, 2])
        self.go()
        self.assertEqual((self.closed(), len(self.asked)), ([(1, "not_planned")], 2))

    @unittest.skipUnless(DAY_FIXED.exists(), "plumb's day_fixed is not here")
    def test_a_gone_close_reads_as_a_closers(self):
        day_fixed = ops.common.load_source("day_fixed_for_judge", str(DAY_FIXED))
        self.gone()
        self.bug()
        self.go()
        said = self.comments[1][0]["body"]
        self.assertTrue(day_fixed.proof_of(said, day_fixed.AFTER_CLOSE), said)

    def moved(self, n, at):
        self.comment(n, "Moved to `latent`: demo has 90 live bugs.\n\n" + ops.ops_bound.MARK % ("moved", iso(at)), at=at)

    def test_the_bounds_own_comment_is_no_word_on_the_bug(self):
        self.answers[1] = "VERDICT: fixed " + self.fix
        self.bug(labels=("bug", "latent"))
        self.moved(1, T0 + 20 * H)   # the fix is on main since T0 + 1 h
        self.go()
        self.assertEqual((len(self.asked), sorted(self.followed())), (1, ["log#1"]))
        self.assertNotIn("Moved to `latent`", str(self.asked[0]))
        self.moved(1, self.now + 60)   # one that lands after the hand-over
        self.now += H
        p = L.Pass(ops.OPS, self.now, True, self.followed())
        p.trusted = (self.comments[1][-1]["user"]["login"], None)
        self.assertEqual(p.reworded(p.bugs["log#1"]), 0)
        self.comment(1, "It still fails.", at=self.now)
        self.assertEqual(p.reworded(p.bugs["log#1"]), self.now)
        self.moved(1, self.now + 60)   # a stranger's, with the desk's comment pasted below
        self.comments[1][-1]["user"]["login"] = "stranger"
        self.assertEqual(p.reworded(p.bugs["log#1"]), self.now + 60)

    def test_an_owed_verdict_ends_with_its_issue_or_after_a_week(self):
        self.answers[1], self.locked = "VERDICT: fixed " + self.fix, True
        self.bug()
        self.go()
        self.locked, self.refuse = False, {"issues/1"}
        self.assertEqual((self.go()[0], sorted(self.state()["owed"])), (3, ["1"]), "a read that timed out is no end")
        self.refuse = set()
        with patch.object(ops, "gh_json", lambda path, jq=None: (_ for _ in ()).throw(ops.Refused("HTTP 404", status=404))):
            self.assertIn("not there any more", self.go()[1])
        self.assertEqual(self.state()["owed"], {})
        (self.logs / "ops-judge.json").unlink()
        self.refuse = {"/commits/"}
        self.assertEqual(self.go()[0], 3, "the pass that read it")
        self.assertEqual((self.go()[0], sorted(self.state()["owed"])), (3, ["1"]))
        self.now += 8 * 24 * H
        self.assertIn("a week went", self.go()[1])
        self.assertEqual((len(self.asked), sorted(self.state()["owed"]), self.followed()), (3, ["1"], {}), "read again, owed anew")
        self.refuse, self.locked = set(), True
        self.assertEqual((self.go()[0], sorted(self.state()["owed"])), (0, ["1"]), "a busy lock is no failure")
        self.now += 8 * 24 * H
        self.assertIn("a week went", self.go()[1])
        self.assertEqual(len(self.asked), 4)

    def test_a_fix_whose_pull_request_left_the_bug_keeps(self):
        self.answers[1] = "VERDICT: fixed " + self.fix
        for body, handed in (("Left: issue [k1] - only the reader", []), ("Left: ex/log#1 [k1] - only half", []),
                             ("Left: issue [k2] - another bug", ["log#1"])):
            self.bug()
            self.pulls = [self.pull(body=body)]
            self.go()
            self.assertEqual(sorted(self.followed()), handed, body)
            (self.logs / "ops-judge.json").unlink()

    def test_a_word_after_the_hand_over_stops_the_close(self):
        self.answers[1] = "VERDICT: fixed " + self.fix
        green = [{"id": 5, "run_number": 5, "run_attempt": 1, "event": "schedule", "head_branch": "main", "status": "completed",
                  "conclusion": "success", "head_sha": "main", "created_at": iso(self.now + 6 * H), "html_url": "https://ci/run/5"}]
        for text, by in (("Still broken here with that fix on.", OWNER), ("Seen again: today", BOT), ("Same for me.", "acct-else")):
            with self.subTest(text=text):
                self.bug()
                self.comments.clear()
                self.writes.clear()
                self.go()
                bugs = self.followed()
                self.runs = []   # main's proof is not in yet: linked, and no more
                self.land(bugs, self.now)
                self.assertIn("names commit", self.comments[1][0]["body"])
                self.comment(1, text, by, at=self.now + H)
                early = copy.deepcopy(bugs)
                self.land(early, self.now + 2 * H)
                self.assertEqual((early["log#1"]["state"], early["log#1"]["gone_at"], "pr" in early["log#1"]),
                                 ("gone", self.now + H, False), "on the next pass, before any proof")
                self.assertEqual(L.unattempted(early["log#1"]), self.now + H, "the desk may take it up again")
                self.assertFalse(L.Pass(ops.OPS, self.now, True, early).followed("log#1", {"number": 12}, self.now + 3 * H))
                self.runs = green
                self.refuse = {"/comments?"}
                self.land(bugs, self.now + 7 * H)
                self.assertEqual((self.closed(), bugs["log#1"]["state"]), ([], "landed"), "comments that do not read wait")
                self.refuse = set()
                self.land(bugs, self.now + 7 * H)
                self.assertEqual((self.closed(), bugs["log#1"]["state"]), ([], "gone"))
                (self.logs / "ops-judge.json").unlink()
                (self.logs / "ops-land.json").unlink()

    def green(self, at):
        return [{"id": 5, "run_number": 5, "run_attempt": 1, "event": "schedule", "head_branch": "main", "status": "completed",
                 "conclusion": "success", "head_sha": "main", "created_at": iso(at), "html_url": "https://ci/run/5"}]

    def handed(self, say=None):
        """Bug 1 handed on by the judge, then the first pass over it, SAY commented before that."""
        self.answers[1] = "VERDICT: fixed " + self.fix
        self.bug()
        self.go()
        bugs = self.followed()
        if say:
            self.comment(1, say, OWNER, at=self.now + 60)
        self.land(bugs, self.now + 600)
        return bugs

    def test_a_word_before_the_first_pass_leaves_the_guess_unsaid(self):
        bugs = self.handed("Still broken.")
        self.assertEqual((bugs["log#1"]["state"], [c["body"] for c in self.comments[1]]), ("gone", ["Still broken."]))

    def test_an_authors_line_outranks_the_guess(self):
        first = self.handed()
        for line, road in (("Covers: issue [k1]", "covers"), ("Lead: ex/log#1 [k1]", "hand")):
            with self.subTest(road=road):
                bugs, cursors, real = copy.deepcopy(first), {}, self.lines
                late = self.pull(number=12, merged_at=iso(self.now + H), body=line, html_url="https://github.com/ex/demo/pull/12",
                                 updated_at=iso(self.now + H))
                p = L.Pass(ops.OPS, self.now + 2 * H, True, bugs)
                p.trusted = (BOT, OWNER)
                with patch.object(ops, "gh_lines", lambda path, paginate=True: [copy.deepcopy(late)] if "/pulls?" in path else real(path)), \
                        patch.object(p.gh, "recent_prs", lambda *_: [copy.deepcopy(late)]):
                    for _ in range(2):   # once: the second look finds it on the author's road
                        p.covers(self.reg, self.reg["repos"], "server", cursors) if road == "covers" else \
                            p.hand(self.reg, self.reg["repos"], "server")
                b = bugs["log#1"]
                self.assertEqual((b["pr"], "judged" in b, [e["event"] for e in p.events]), (12, False, ["linked"]))
                self.comment(1, "Seen again: today", BOT, at=self.now + 2 * H)
                with patch.object(ops, "gh_json", lambda path, jq=None: late if path.endswith("/pulls/12") else self.get(path)):
                    self.runs = self.green(self.now + 6 * H)
                    self.land(bugs, self.now + 7 * H)
                self.assertEqual((b["state"], self.closed()), ("closed", [(1, "completed")]), "an author's claim closes as before")
                self.issues[1]["state"] = "open"
                self.writes.clear()
                self.comments[1].clear()

    def test_the_judge_never_takes_over_its_own_guess(self):
        self.handed()
        why = L.follow(ops.OPS, self.now, LOG, "log", 1, "demo", self.pull(number=12), self.fix, iso(self.now))
        self.assertEqual((why, self.followed()["log#1"]["pr"]), ("followed on its own road", 9))

    def test_a_guess_ended_or_waiting_lets_the_bug_ride(self):
        branch = "claude/h/2026-12-04-bl-bug-2-x"
        for word in (True, False):
            with self.subTest(word=word):
                self.comments[1] = [{"id": 1, "body": "Closed before.\n\n" + L.MARK % ("log#1", "close comment:0"), "user": {"login": BOT},
                                     "created_at": iso(T0), "updated_at": iso(T0)}]
                bugs = self.handed()
                if word:
                    self.comment(1, "Seen again: today", BOT, at=self.now + H)
                    self.land(bugs, self.now + 2 * H)
                    self.assertEqual(bugs["log#1"]["state"], "gone")
                self.bug(2, labels=("bug", "ops:auto"))
                self.comments[2] = [{"id": 1, "body": "<!-- helm-riders: %s -->\nRider: ex/log#1 [k1]" % branch, "user": {"login": BOT},
                                     "created_at": iso(self.now), "updated_at": iso(self.now)}]
                lead = bugs["log#2"] = {"slug": LOG, "number": 2, "repo": "log", "target": "demo", "state": "linked", "since": self.now,
                                        "pr": 9, "pr_url": "u", "branch": branch, "base": "main", "taken_at": self.now, "hand": True}
                old, self.pulls = self.pulls, [self.pull(merged_at=iso(self.now + 3 * H), body="Covers: ex/log#1 [k1]")]
                self.runs = self.green(self.now + 6 * H)
                p = L.Pass(ops.OPS, self.now + 7 * H, True, bugs)
                p.trusted = (BOT, OWNER)
                p.one("log#2", lead, SLUG)
                p.one("log#2", lead, SLUG)
                self.assertEqual((self.closed(), bugs["log#1"]["lead"]), ([(1, "completed"), (2, "completed")], "log#2"))
                self.assertIn("Closed on proof with", self.comments[1][-1]["body"], "said, though an earlier rider's close was")
                self.pulls, self.runs = old, []
                self.issues.clear()
                self.comments.clear()
                self.writes.clear()
                (self.logs / "ops-judge.json").unlink()
                (self.logs / "ops-land.json").unlink()

    def test_a_bug_handed_on_during_the_gates_calls_is_not_labelled(self):
        self.bug()
        self.answers[1] = "VERDICT: fixed " + self.fix
        self.candidate()
        put = []
        with self.classifier(put, during=self.go):
            ops.classify(self.now + 25 * H)
        self.assertEqual((put, list(self.followed())), ([], ["log#1"]))

    def test_a_label_is_not_written_while_the_judge_hands_the_bug_on(self):
        self.bug()
        self.answers[1] = "VERDICT: fixed " + self.fix
        self.candidate()
        put, ran = [], []

        def lines(path, paginate=True):
            if "/events" in path and self.asked and not ran:   # the hand-over's last read, its state not written yet
                ran.append(path)
                with self.classifier(put):
                    ops.classify(self.now + 25 * H)
            return self.lines(path, paginate)
        with patch.object(ops, "land_lock", LAND_LOCK), patch.object(ops, "gh_lines", lines):
            self.go()
            self.assertEqual((len(ran), put, list(self.followed())), (1, [], ["log#1"]))
            (self.logs / "ops-land.json").unlink()
            with self.classifier(put):
                ops.classify(self.now + 50 * H)
        self.assertEqual(put, [{"labels": ["ops:takeable"]}], "a candidate still, once nobody holds the lock")

    def test_a_guess_a_person_reopened_leaves_the_bug_its_own_attempt(self):
        for closed_by in ("the desk", "a person"):
            with self.subTest(closed_by=closed_by):
                self.comments.clear()
                self.runs = []
                bugs = self.handed()
                if closed_by == "the desk":
                    self.runs = self.green(self.now + 6 * H)
                    self.land(bugs, self.now + 7 * H)
                    self.assertEqual(bugs["log#1"]["state"], "closed")
                    self.issues[1].update(state="open")
                else:
                    self.issues[1].update(state="closed")
                self.land(bugs, self.now + 9 * H)
                self.assertEqual(bugs["log#1"]["state"], "gone")
                at = self.now + 72 * H
                L.take_up(bugs, {"cand": {"log#1": {"state": "labelled", "verdict_ts": at, "ts": at, "slug": LOG, "target": "demo",
                                                    "row": {"number": 1, "repo": "log"}}}}, at, {})
                self.assertEqual((bugs["log#1"]["state"], "judged" in bugs["log#1"]), ("takeable", False))
                (self.logs / "ops-land.json").unlink()
                (self.logs / "ops-judge.json").unlink()

    def test_a_guess_takes_no_pull_request_from_the_bug_it_was_made_for(self):
        self.bug(1)
        self.bug(2, labels=("bug", "ops:auto"))
        self.answers[1] = "VERDICT: fixed " + self.fix
        self.pulls = [self.pull(created_at=iso(T0 + H), head={"ref": "claude/h/2026-12-01-bl-bug-2-x", "sha": self.fix, "repo": {"full_name": SLUG}})]
        own = {"slug": LOG, "number": 2, "repo": "log", "target": "demo", "verdict_ts": T0, "since": T0, "state": "takeable", "taken_at": T0 + H}
        self.logs.mkdir(exist_ok=True)
        (self.logs / "ops-land.json").write_text(json.dumps({"bugs": {"log#2": own}}))
        self.assertIn("#1 handed", self.go()[1])
        bugs, real = self.followed(), self.lines
        relinks = copy.deepcopy(bugs)
        with patch.object(ops, "gh_lines", lambda path, paginate=True: copy.deepcopy(self.pulls) if "/pulls?" in path else
                          [] if "/demo/issues/8/" in path else real(path)):
            p = L.Pass(ops.OPS, self.now, True, bugs)
            self.assertTrue(p.link("log#2", bugs["log#2"], SLUG))
            relinks["log#2"].update(pr=8, branch="claude/h/2026-12-01-bl-bug-2-old", state="linked")
            p = L.Pass(ops.OPS, self.now, True, relinks)
            self.assertTrue(p.relink("log#2", relinks["log#2"], SLUG, {"number": 8}))
        self.assertEqual((bugs["log#1"]["pr"], bugs["log#2"]["pr"], relinks["log#2"]["pr"]), (9, 9, 9))

    def test_a_close_comment_names_the_main_that_was_searched(self):
        self.gone()
        self.bug()
        self.lost, tip = "PATCH", self.git("rev-parse", "HEAD")[:12]
        self.go()
        self.commit(T0 + 40 * H, "Revert: rows go elsewhere", {FILE: "def split_row(x):\n    return x\n"})
        self.main()
        self.go()
        self.assertEqual((self.closed(), len(self.comments[1])), ([(1, "not_planned")], 1))
        self.assertIn("on main at %s holds" % tip, self.comments[1][0]["body"])

    def test_a_close_github_refused_leaves_a_later_one_a_persons(self):
        real = ops.gh_write
        for status, said in ((403, 0), (502, 1)):   # a 5xx may have landed: its close stays the desk's to explain
            with self.subTest(status=status):
                self.gone() if said == 0 else None
                self.bug()

                def refuse(method, path, body, status=status):
                    raise ops.Refused("gh exited 1", status=status)
                with patch.object(ops, "gh_write", refuse):
                    self.assertEqual(self.go()[0], 3)
                self.issues[1].update(state="closed", state_reason="not_planned")
                with patch.object(ops, "gh_write", real):
                    self.go()
                self.assertEqual((len(self.comments.get(1, [])), self.state()["owed"]), (said, {}))
                (self.logs / "ops-judge.json").unlink()

    def test_a_target_on_a_branch_of_another_name_is_judged(self):
        self.gone()
        self.git("branch", "-m", "main", "trunk")
        self.git("update-ref", "refs/remotes/origin/trunk", "HEAD")
        self.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.bug()
        self.assertEqual((self.go()[0], self.closed()), (0, [(1, "not_planned")]))

    def test_a_write_gh_refuses_names_its_status(self):
        self.root.joinpath("gh").write_text("#!/bin/sh\necho 'gh: Forbidden (HTTP 403)' >&2\necho 'a hint' >&2\nexit 1\n")
        self.root.joinpath("gh").chmod(0o755)
        with patch.dict(os.environ, {"LIGHTHOUSE_OPS_GH": str(self.root / "gh")}), self.assertRaises(ops.Refused) as got:
            GH_WRITE("PATCH", "repos/ex/log/issues/1", {})
        self.assertEqual(got.exception.status, 403)

    def candidate(self):
        """Bug 1 as classify's candidate, its first pass made now."""
        row = {"repo": "log", "slug": LOG, "number": 1, "kind": "bug", "label": "bug", "event": "opened", "state": "open", "author": BOT,
               "scope": None, "body_sha": "s1", "seen": 1}
        self.logs.mkdir(exist_ok=True)
        (self.logs / "classify-state.json").write_text(json.dumps({"done": {"log#1": ["s1", "bug"]}, "cand": {"log#1": {
            "row": row, "slug": LOG, "target": "demo", "verdict_ts": self.now, "ts": self.now, "sha": ops.body_sha(self.issues[1]["body"])}}}))

    @contextlib.contextmanager
    def classifier(self, put, during=lambda: None):
        """classify with every judge of its own saying yes: the labels it writes go in PUT; DURING runs in its gate's calls."""
        def gate(items, repos):
            during()
            return {d: ({i: "x" for i in items}, None) for d in ops.SITES}, 0.0, {}
        with contextlib.ExitStack() as st:
            st.enter_context(patch.object(ops, "gh_write", lambda method, path, body: put.append(body)))
            for name, value in (("ops_config", lambda: ({"dry": True}, None)), ("gate_down", lambda: None),
                                ("load_intake_state", lambda: {"repos": {"log": {"open": {"1": {"kind": "bug", "label": "bug"}}}}}), ("run_gate", gate),
                                ("ladder", lambda labels, f: (1, "")), ("judge_caps", lambda *a: {}), ("would_of", lambda *a: "lay"),
                                ("is_public_twin", lambda *a, **k: False), ("extra_repos", lambda *a, **k: {}),
                                ("held_classes", lambda *a: []), ("published_of", lambda *a: "no"), ("repo_paths", lambda *a: None)):
                st.enter_context(patch.object(ops, name, value))
            yield

    def test_a_candidate_waits_out_the_guess(self):
        self.handed()
        land = json.loads((self.logs / "ops-land.json").read_text())
        self.candidate()
        put = []
        with self.classifier(put):
            ops.classify(self.now + 25 * H)
            self.assertEqual(put, [], "no second run while the guess waits for its proof")
            land["bugs"]["log#1"].update(state="gone", gone_at=self.now + 26 * H)
            land["bugs"]["log#1"].pop("pr")
            (self.logs / "ops-land.json").write_text(json.dumps(land))
            ops.classify(self.now + 50 * H)
        self.assertEqual(put, [{"labels": ["ops:takeable"]}])

    def test_a_close_comment_whose_close_failed_is_taken_back(self):
        self.answers[1] = "VERDICT: fixed " + self.fix
        self.bug()
        self.go()
        self.runs = [{"id": 5, "run_number": 5, "run_attempt": 1, "event": "schedule", "head_branch": "main", "status": "completed",
                      "conclusion": "success", "head_sha": "main", "created_at": iso(self.now), "html_url": "https://ci/run/5"}]
        bugs, self.refuse = self.followed(), {"PATCH"}
        self.land(bugs, self.now + H)
        self.assertIn("Closed on proof", self.comments[1][-1]["body"])
        self.comment(1, "Still broken.", OWNER, at=self.now + 2 * H)
        self.refuse = {"POST"}
        self.land(bugs, self.now + 3 * H)
        self.assertEqual(bugs["log#1"]["state"], "landed", "not left under a comment that says it is closed")
        self.refuse = set()
        self.land(bugs, self.now + 4 * H)
        self.assertEqual((self.closed(), bugs["log#1"]["state"]), ([], "gone"))
        self.assertIn("Not closed after all", self.comments[1][-1]["body"])

    def test_a_desk_off_for_days_still_takes_its_close_comment_back(self):
        self.answers[1] = "VERDICT: fixed " + self.fix
        self.bug()
        self.go()
        self.runs = [{"id": 5, "run_number": 5, "run_attempt": 1, "event": "schedule", "head_branch": "main", "status": "completed",
                      "conclusion": "success", "head_sha": "main", "created_at": iso(self.now), "html_url": "https://ci/run/5"}]
        bugs, self.refuse = self.followed(), {"PATCH"}
        self.land(bugs, self.now + H)
        self.comment(1, "Still broken.", OWNER, at=self.now + 2 * H)
        self.refuse = set()
        self.land(bugs, self.now + 75 * H)
        self.assertEqual((self.closed(), bugs["log#1"]["state"]), ([], "gone"))
        self.assertIn("Not closed after all", self.comments[1][-1]["body"])

    def test_a_gone_whose_other_word_its_file_defines_keeps(self):
        for word, line in (("_rows", "_rows = 1\n"), ("full", "def full(x): pass\n"), ("Rows", "class Rows: pass\n")):
            with self.subTest(word=word):
                self.commit(T0 - H, "more", {FILE: "def split_row(x):\n    return x\n" + line})
                self.commit(T0 + 3 * H, "less", {FILE: line})
                self.main()
                self.bug(where=FILE + " split_row(), " + word)
                self.answers[1] = "VERDICT: gone " + FILE
                self.assertIn("still holds a symbol it names", self.go()[1])
                self.assertEqual(self.closed(), [])
                (self.logs / "ops-judge.json").unlink()

    def test_a_gone_whose_other_word_may_be_a_method_keeps(self):
        self.commit(T0 - H, "report", {FILE: "def split_row(x):\n    return x\nclass Report:\n    def json(self): pass\n"})
        self.gone({FILE: "class Report:\n    def json(self): pass\n"})
        self.bug(where=FILE + " split_row() and `Report.json`")
        self.assertIn("still holds a symbol", self.go()[1])
        self.assertEqual(self.writes, [])

    def test_a_gone_whose_other_word_is_no_plain_name_keeps(self):
        self.commit(T0 + 3 * H, "parse: rows go", {FILE: "class Rows:\n    flag = '--dry-run'\n"})
        self.main()
        for n, word in enumerate(("`class Rows`", "`parse.py:Rows`", "`--dry-run`"), 1):
            self.answers[n] = "VERDICT: gone " + FILE
            self.bug(n, where="%s split_row() and %s" % (FILE, word))
        self.go()
        self.assertEqual((self.closed(), len(self.asked)), ([], 3))

    def test_a_word_during_the_last_look_keeps(self):
        self.gone()
        self.bug()
        real = J.git

        def git(o, clone, *args, **kw):
            if args[0] == "fetch":
                self.comment(1, "Not gone: it moved, keep this open.", OWNER)
            return real(o, clone, *args, **kw)
        with patch.object(J, "git", git):
            self.assertIn("changed since the read", self.go()[1])
        self.assertEqual((self.writes, self.state()["owed"], self.state()["bugs"]), ([], {}, {}))

    def test_a_gone_a_person_closed_first_is_theirs(self):
        self.gone()
        self.bug()
        self.during = lambda: self.refuse.add("/events")   # the act's own look fails, not the read's
        self.go()
        self.during = None
        self.refuse = set()
        self.issues[1].update(state="closed", state_reason="not_planned")
        self.assertIn("its issue is closed", self.go()[1])
        self.assertEqual((self.writes, self.state()["owed"]), ([], {}))

    def test_the_commit_a_fixed_cites_is_the_one_recorded(self):
        self.commit(T0 + 5 * H, "parse: newer", {FILE: "def split_row(x):\n    return 2\n"})
        self.main()
        self.bug()
        self.answers[1] = "**VERDICT: fixed `%s`.**" % self.fix.upper()
        self.go()
        self.assertEqual(self.followed()["log#1"]["judged"], self.fix)

    def test_a_symbol_main_held_only_after_the_filing_proves_nothing(self):
        self.commit(T0 + 2 * H, "parse: new", {FILE: "def new_rows(x):\n    return x\n"})
        self.gone()
        self.bug(where=FILE + " new_rows()")
        self.comment(1, "Seen again: here", at=T0 + 2 * H + 60)
        self.issues[1]["updated_at"] = iso(T0 + 2 * H + 60)
        self.assertIn("names no symbol main held", self.go()[1])
        self.assertEqual((len(self.asked), self.writes), (1, []))

    def test_a_bug_ops_land_linked_while_it_was_read_keeps_that_road(self):
        self.bug()
        self.answers[1], self.during = "VERDICT: fixed " + self.fix, lambda: self.follow(1, "linked")
        self.assertIn("followed on its own road", self.go()[1])
        self.assertEqual(self.followed()["log#1"]["pr"], 7)

    def test_a_gone_no_symbol_file_or_person_backs_keeps(self):
        self.gone()
        self.bug(1, where=FILE + " land_rows (branch claude/h/x)")   # a symbol main never held
        self.bug(4, where=FILE)                        # no symbol named
        self.answers[4] = self.answers[1]
        self.bug(2)
        self.answers[2] = "VERDICT: gone " + OTHER     # not its file
        self.bug(3)
        self.answers[3] = self.answers[1]
        self.events[3] = [{"event": "reopened", "created_at": iso(T0 - H)}]   # reopened, ever
        self.go()
        self.assertEqual((len(self.asked), self.writes), (4, []))

    def test_a_close_that_failed_is_owed_and_says_nothing_until_it_stands(self):
        self.gone()
        self.bug()
        self.refuse = {"PATCH"}
        self.assertEqual((self.go()[0], self.closed(), self.comments, sorted(self.state()["owed"])), (3, [], {}, ["1"]))
        self.refuse = set()
        self.go()
        self.assertEqual((self.closed(), len(self.comments[1]), len(self.asked), self.state()["owed"]), ([(1, "not_planned")], 1, 1, {}))

    def test_a_close_whose_comment_failed_for_a_week_still_gets_it(self):
        self.gone()
        self.bug()
        self.refuse = {"POST"}
        self.go()
        self.assertEqual((self.closed(), self.comments), ([(1, "not_planned")], {}))
        self.now += 8 * 24 * H
        self.assertEqual((self.go()[0], sorted(self.state()["owed"])), (3, ["1"]))
        self.refuse = set()
        self.go()
        self.assertEqual((len(self.comments[1]), self.state()["owed"]), (1, {}))

    def test_a_close_whose_target_went_out_still_gets_its_comment(self):
        self.gone()
        self.bug()
        self.refuse = {"POST"}
        self.go()
        self.refuse = set()
        self.reg["repos"]["other"] = {"github": "ex/other", "issues": "logbook"}   # another target keeps the pass going
        shutil.copytree(self.clone, self.root / "projects/other")
        self.clone.rename(self.root / "away")
        self.go()
        self.assertEqual((sorted(self.state()["owed"]), self.comments), (["1"], {}))
        (self.root / "away").rename(self.clone)
        self.go()
        self.assertEqual((self.closed(), len(self.comments[1]), self.state()["owed"]), ([(1, "not_planned")], 1, {}))

    def test_a_write_whose_reply_was_lost_is_finished_once(self):
        for lost in ("PATCH", "POST"):
            with self.subTest(lost=lost):
                self.gone() if lost == "PATCH" else None
                self.bug()
                self.lost, self.writes = lost, []
                self.go()
                self.assertEqual(sorted(self.state()["owed"]), ["1"])
                self.go()
                self.assertEqual((self.closed(), len(self.comments[1]), self.state()["owed"]), ([(1, "not_planned")], 1, {}))
                (self.logs / "ops-judge.json").unlink()
                self.comments.clear()

    def test_a_word_or_a_label_between_two_tries_keeps(self):
        self.gone()
        self.bug()
        self.refuse = {"PATCH"}
        self.go()
        self.refuse, self.answers[1] = set(), "VERDICT: live"
        self.comment(1, "Not gone, keep this open.", OWNER)
        self.go()
        self.assertEqual((self.closed(), self.issues[1]["state"], self.state()["owed"]), ([], "open", {}))

    def test_a_gone_outside_modules_looks_in_the_whole_tree(self):
        path = ".github/ci/share.sh"
        self.commit(T0 - 2 * H, "share", {path: "share_of() { :; }\n"})
        self.commit(T0 + 3 * H, "share: more", {path: "share_of() { echo; }\n"})
        self.main()
        self.bug(where=path + " share_of()")
        self.answers[1] = "VERDICT: gone " + path
        self.assertIn("still holds a symbol", self.go()[1])
        self.assertEqual(self.writes, [])
        self.commit(T0 + 4 * H, "share: gone", {path: ":\n"})
        self.main()
        self.now += 8 * 24 * H
        self.go()
        self.assertEqual(self.closed(), [(1, "not_planned")])
        self.assertIn("no file on main at", self.comments[1][0]["body"])

    def test_a_word_after_the_fix_outweighs_it_whoever_wrote_it(self):
        said = (("Seen again: on another host", BOT), ("Still broken here with that fix on.", OWNER),
                ("Reopened/occurred again (opened #7).", BOT), ("Same for me.", "acct-else"))
        for n, (text, by) in enumerate(said, 1):
            self.bug(n)
            self.comment(n, "The evidence, sent with the filing.", at=T0 + 60)
            self.comment(n, text, by, at=T0 + 20 * H)
            self.issues[n]["updated_at"] = iso(T0 + 20 * H)
            self.answers[n] = "VERDICT: fixed " + self.fix
        self.assertIn("since the last word on it", self.go()[1])
        self.assertEqual((self.asked, self.followed()), ([], {}), "its file did not change since: nothing to read")
        later = self.commit(T0 + 30 * H, "parse: once more", {FILE: "def split_row(x):\n    return 2\n"})
        self.main()
        self.now += 8 * 24 * H
        self.go()
        self.assertEqual((len(self.asked), self.followed()), (4, {}), "a commit before the word is none of its fixes")
        for (n, _p, prompt), (text, by) in zip(self.asked, said):
            self.assertEqual((text in prompt, self.fix in prompt, later in prompt), (by != "acct-else", False, True), text)
            self.assertIn("The evidence, sent with the filing.", prompt)

    def test_a_comment_edited_after_the_fix_counts_from_its_edit(self):
        self.bug()
        self.comment(1, "Still broken here.", OWNER, at=T0 + 60)
        self.comments[1][0]["updated_at"] = iso(T0 + 20 * H)
        self.go()
        self.assertEqual(self.asked, [])

    def test_the_newest_word_is_the_last_a_long_thread_loses(self):
        self.bug()
        for k in range(4):
            self.comment(1, "word %d " % k + "x" * 5000, at=T0 + 60 * (k + 1))
        self.go()
        self.assertEqual([("word %d" % k) in self.asked[0][2] for k in range(4)], [False, True, True, True])
        self.assertIn("of the comments, newest first, are not shown", self.asked[0][2])

    def test_a_long_body_leaves_the_comments_their_room(self):
        self.bug(body="log line\n" * 1500)
        self.comment(1, "The crash is fixed, but the retry half is still broken.", OWNER, at=T0 + 60)
        self.go()
        self.assertIn("the retry half is still broken.", self.asked[0][2])
        self.assertIn("more characters of its text are not shown", self.asked[0][2])

    def test_a_sighting_while_the_verdict_is_owed_keeps(self):
        self.bug()
        self.answers[1], self.locked = "VERDICT: fixed " + self.fix, True
        self.go()
        self.locked = False
        self.comment(1, "Seen again: today")
        self.go()
        self.assertEqual((self.followed(), len(self.asked)), ({}, 1))

    def test_a_disarm_or_a_moved_desk_mid_read_stops_every_write(self):
        self.gone()
        for change in (lambda: setattr(self, "arm", False), lambda: setattr(self, "gate", (0, "the desk is elsewhere"))):
            self.bug(1)
            self.bug(2)
            self.answers[2] = self.answers[1]
            self.during = change
            code, _out = self.go()
            self.assertEqual((code, len(self.asked), self.writes, sorted(self.state()["owed"])), (0, 1, [], ["1"]))
            self.arm, self.gate, self.during = True, (None, None), None
            (self.logs / "ops-judge.json").unlink()
            self.asked.clear()

    def test_a_bug_ops_land_follows_is_neither_read_nor_closed(self):
        self.gone()
        self.bug()
        self.follow(1, "landed")
        self.go()
        self.assertEqual((self.asked, self.writes), ([], []))
        self.follow(1, "closed")   # closed once, then open again by no reopen the desk lists: free to be read
        self.during = lambda: self.follow(1, "linked")
        self.go()
        self.assertEqual((len(self.asked), self.writes, self.state()["owed"]), (1, [], {}))

    def test_a_land_state_that_does_not_read_is_never_written_over(self):
        self.bug()
        self.answers[1] = "VERDICT: fixed " + self.fix
        self.during = lambda: (self.logs / "ops-land.json").write_text('{"bugs": {"log#7": {}}', encoding="utf-8")
        self.go()
        self.assertEqual(((self.logs / "ops-land.json").read_text(), sorted(self.state()["owed"])), ('{"bugs": {"log#7": {}}', ["1"]))

    def test_an_issue_edited_after_the_read_keeps(self):
        self.gone()
        self.bug()
        self.during = lambda: self.refuse.add("/events")   # the act's own look fails, not the read's
        self.go()
        self.during = None
        self.issues[1]["updated_at"], self.refuse = iso(self.now + 60), set()
        self.answers[1] = "VERDICT: live"
        self.go()
        self.assertEqual((self.closed(), self.comments, len(self.asked)), ([], {}, 2), "the verdict is dropped, the new text read")

    def test_a_held_land_lock_leaves_the_verdict_owed(self):
        self.bug()
        self.answers[1], self.locked = "VERDICT: fixed " + self.fix, True
        self.go()
        self.assertEqual((self.followed(), sorted(self.state()["owed"])), ({}, ["1"]))
        self.locked = False
        self.go()
        self.assertEqual((sorted(self.followed()), len(self.asked)), (["log#1"], 1))

    def test_live_unsure_and_an_answer_with_no_verdict_keep(self):
        for n, answer in enumerate(("VERDICT: live", "VERDICT: unsure", "VERDICT: fixed %s\nor maybe not" % self.fix, ""), 1):
            self.bug(n)
            self.answers[n] = answer
        self.go()
        self.assertEqual((len(self.asked), self.writes, self.followed()), (4, [], {}))


class Reads(Case):
    def test_a_bug_whose_file_is_unchanged_is_not_read(self):
        self.bug(1, where=OTHER + " still")
        self.bug(2, at=T0 + 2 * H)   # filed after its file's last change
        self.go()
        self.assertEqual(self.asked, [])

    def test_a_bug_another_road_or_person_owns_is_not_read(self):
        for n, kw in enumerate(({"labels": ("bug", "ops:takeable")}, {"labels": ("bug", "ops:auto")}, {"labels": ("bug", "ops:failed")},
                                {"labels": ("bug", "stall")}, {"by": "acct-else"}, {"repo": "log"}, {"where": "the parser"}), 1):
            self.bug(n, **kw)
        self.go()
        self.assertEqual(self.asked, [])

    def test_one_read_is_not_read_again_until_its_file_moves_and_a_week_went(self):
        self.bug()
        self.go()
        self.now += 8 * 24 * H
        self.go()
        self.assertEqual(len(self.asked), 1, "its file did not move")
        self.commit(self.now - H, "parse: more", {FILE: "def split_row(x):\n    return 2\n"})
        self.main()
        self.go()
        self.assertEqual(len(self.asked), 2)
        self.commit(self.now + H, "parse: again", {FILE: "def split_row(x):\n    return 3\n"})
        self.main()
        self.now += 2 * H
        self.go()
        self.assertEqual(len(self.asked), 2, "moved, but read this week")

    def test_the_cap_holds(self):
        self.cap = ["15"]   # no multiple of 7: the day's share alone would pass it within the week
        for n in range(1, 31):
            self.bug(n)
        self.go()
        self.go()
        self.assertEqual(len(self.asked), 3, "a day takes a seventh of the week's")
        for _day in range(9):
            self.now += 24 * H + 1
            self.go()
            self.assertLessEqual(sum(1 for at, _ in self.state()["calls"] if at > self.now - 7 * 24 * H), 15)
        self.assertEqual((len(self.asked), len({n for n, _, _ in self.asked})), (24, 24), "each a bug not read before")

    def test_a_cap_of_0_closes_nothing_owed(self):
        self.commit(T0 + 3 * H, "parse: rows go elsewhere", {FILE: "x = 1\n"})
        self.main()
        self.bug()
        self.answers[1], self.refuse = "VERDICT: gone " + FILE, {"PATCH"}
        self.go()
        self.cap, self.refuse = ["0"], set()
        self.go()
        self.assertEqual((self.writes, sorted(self.state()["owed"])), ([], ["1"]))

    def test_a_cap_of_0_or_one_that_does_not_read_reads_nothing(self):
        self.bug()
        for cap, code in (("0", 0), ("many", None)):
            self.cap = [cap]
            if code is None:
                self.assertRaises(ops.Refused, self.go)
            else:
                self.assertEqual(self.go()[0], code)
        self.assertEqual(self.asked, [])

    def test_a_vendor_that_does_not_answer_closes_nothing(self):
        self.bug()
        for state in ("timeout", "failed"):
            self.answers["codex"] = {"state": state, "why": "no answer", "text": "VERDICT: fixed " + self.fix}
            self.go()
            self.go()
            self.assertEqual((self.followed(), self.writes, len(self.state()["calls"])), ({}, [], 1), "a read that started counts")
            (self.logs / "ops-judge.json").unlink()
        self.assertEqual([p for _, p, _ in self.asked], ["codex", "codex"], "one call a bug a week")

    def test_an_unanswered_read_is_tried_again_after_a_week_and_two_end_the_pass(self):
        for n in range(1, 5):
            self.bug(n)
        self.answers["codex"] = {"state": "failed", "why": "no login"}
        self.assertIn("2 bugs in a row did not read or went unanswered", self.go()[1])
        self.assertEqual([n for n, _, _ in self.asked], [1, 2])
        self.now += 8 * 24 * H
        del self.answers["codex"]
        self.go()
        self.assertEqual(sorted(n for n, _, _ in self.asked[2:]), [1, 2, 3, 4], "its file never moved meanwhile")

    def test_a_bug_whose_comments_do_not_read_holds_no_other(self):
        for n in (1, 2, 3):
            self.bug(n)
        self.refuse = {"issues/1/comments"}
        code, out = self.go()
        self.assertEqual((code, [n for n, _, _ in self.asked]), (3, [2, 3]), out)
        self.refuse = set()
        self.now += 8 * 24 * H
        self.go()
        self.assertEqual([n for n, _, _ in self.asked], [2, 3, 1], "asked once its words read")

    def test_a_stop_while_codex_waits_for_a_slot_counts_nothing(self):
        self.bug()
        self.during = lambda: self.c.STOP.update(sig=15)
        self.answers["codex"] = {"state": "failed", "why": "stopped by signal 15"}
        self.assertIn("stopped by a signal", self.go()[1])
        self.assertEqual((len(self.asked), self.state()["calls"], self.state()["bugs"]), (1, [], {}))
        self.answers["codex"]["raw"] = {"state": "failed"}   # its CLI ran: a read
        self.go()
        self.assertEqual((len(self.state()["calls"]), sorted(self.state()["bugs"])), (1, ["1"]))

    def test_a_read_a_kill_cuts_short_still_counts(self):
        self.bug()

        def kill():
            raise KeyboardInterrupt
        self.during = kill
        self.assertRaises(KeyboardInterrupt, self.go)
        self.assertEqual(len(self.state()["calls"]), 1)

    def test_a_landing_fetched_after_the_read_is_read_later(self):
        self.bug()
        self.commit(self.now - 60, "parse: landed, not fetched yet", {FILE: "def split_row(x):\n    return 2\n"})
        self.go()   # origin/main stands behind
        self.main()
        self.now += 8 * 24 * H
        self.go()
        self.assertEqual(len(self.asked), 2)

    def second(self):
        """A second target, `two`, whose clone holds no origin/main."""
        self.reg["repos"]["two"] = {"github": "ex/two", "issues": "logbook"}
        subprocess.run(["git", "clone", "-q", "--no-local", "-o", "elsewhere", str(self.clone), str(self.root / "projects/two")], check=True)
        self.bug(1, repo="two")
        self.bug(2)

    def test_a_target_whose_git_does_not_read_holds_no_other(self):
        self.second()
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            self.assertEqual(J.cmd(ops.OPS, SimpleNamespace(limit=False, dry_run=True)), 3)
        self.assertIn("unread: two: git log exited", out.getvalue())
        code, said = self.go()
        self.assertEqual((code, "two: git log exited" in said, [n for n, _, _ in self.asked]), (3, True, [2]))

    def test_a_target_both_arms_refuse_holds_no_other(self):
        self.second()
        subprocess.run(["git", "-C", str(self.root / "projects/two"), "update-ref", "refs/remotes/origin/main", "HEAD"], check=True)
        self.answers["antigravity"] = {"state": "refused", "why": "off"}
        no, real = {"state": "refused", "why": "a public repo"}, self.turn
        with patch.object(J, "turn", lambda o, c, p, s, b, *a: dict(no) if b.target == "two" else real(o, c, p, s, b, *a)):
            self.assertIn("no vendor took a read for two", self.go()[1])
        self.assertEqual([n for n, _, _ in self.asked], [2])

    def test_a_target_out_for_one_pass_keeps_what_was_read(self):
        self.second()
        subprocess.run(["git", "-C", str(self.root / "projects/two"), "update-ref", "refs/remotes/origin/main", "HEAD"], check=True)
        self.places["demo"] = "a guarded repo"
        self.go()
        self.places = {"two": "a guarded repo"}
        self.go()
        self.places = {}
        self.go()
        self.assertEqual([n for n, _, _ in self.asked], [1, 2])

    def test_an_owed_verdict_whose_target_was_out_for_a_pass_is_read_again(self):
        self.second()
        subprocess.run(["git", "-C", str(self.root / "projects/two"), "update-ref", "refs/remotes/origin/main", "HEAD"], check=True)
        self.answers[2], self.refuse = "VERDICT: fixed " + self.fix, {"/pulls"}
        self.go()
        self.places, self.refuse = {"demo": "a guarded repo"}, set()
        self.go()
        self.assertEqual((self.state()["owed"], self.followed()), ({}, {}))
        self.places = {}
        self.go()
        self.assertEqual(([n for n, _, _ in self.asked].count(2), sorted(self.followed())), (2, ["log#2"]))

    def test_a_guarded_list_that_does_not_read_is_no_off(self):
        self.bug()
        self.answers[1], self.refuse = "VERDICT: fixed " + self.fix, {"/pulls"}
        self.go()
        self.places = {"demo": "the guarded list does not read (x)"}
        self.assertRaises(ops.Refused, self.go)
        self.assertIn("1", self.state()["owed"], "nothing owed is dropped on it")

    def test_an_owner_who_does_not_read_judges_nothing(self):
        self.bug()
        self.comment(1, "The Linux half still fails.", OWNER, at=T0 + 60)
        for got, who, why in ((["@org/team"], None, "names none"), ((None), OWNER, "does not read")):
            with self.subTest(why=why), patch.object(ops.common, "owner_login", lambda *_, who=who: who), patch.object(
                    ops.common, "config_read", lambda key, got=got: (got, None if got else "does not read") if key == "helm/mention" else self.config(key)):
                self.assertRaisesRegex(ops.Refused, "helm/mention gives no login .*" + why, self.go)
        self.assertEqual(self.asked, [])
        with patch.object(ops.common, "config_read", lambda key: (None, None) if key == "helm/mention" else self.config(key)):
            self.assertEqual((self.go()[0], len(self.asked)), (0, 1), "no key at all: no owner, and the pass goes on")

    def test_a_logbook_key_that_does_not_read_is_no_off(self):
        self.bug()
        for got in ((None, "does not read"), (["not a slug"], None)):
            with patch.object(ops.common, "config_read", lambda key, got=got: got if key == "helm/logbook-repo" else (None, None)):
                self.assertRaises(ops.Refused, self.go)

    def test_the_desks_marker_reaches_no_git(self):
        with patch.dict(os.environ, {"LIGHTHOUSE_DESK": "1"}), patch.object(J.subprocess, "run") as run:
            run.return_value = SimpleNamespace(returncode=0, stdout=b"")
            J.git(ops.OPS, self.clone, "log")
        self.assertNotIn("LIGHTHOUSE_DESK", run.call_args[1]["env"])

    def test_a_guarded_logbook_sends_no_words(self):
        self.bug()
        self.places["log"] = "a guarded repo"
        self.go()
        self.assertEqual(self.asked, [])

    def test_an_arm_refused_at_its_start_hands_on_and_both_refused_end_the_pass(self):
        self.bug(1)
        self.bug(2)
        self.answers["codex"] = {"state": "refused", "why": "no slot"}
        self.go()
        self.assertEqual([(n, p) for n, p, _ in self.asked], [(1, "codex"), (1, "antigravity"), (2, "codex"), (2, "antigravity")])
        self.assertEqual({p for _, p in self.state()["calls"]}, {"antigravity"})
        (self.logs / "ops-judge.json").unlink()
        self.asked.clear()
        self.answers["antigravity"] = self.answers["codex"]
        self.assertIn("no vendor took a read", self.go()[1])
        self.assertEqual((len(self.asked), self.state().get("bugs", {}), self.state().get("calls", [])), (2, {}, []), "nothing counted or marked read")

    def test_codex_takes_its_days_share_and_antigravity_the_rest(self):
        for n in range(1, 10):
            self.bug(n)
        self.go()
        self.assertEqual([p for _, p, _ in self.asked], ["codex"] * J.CODEX_DAY + ["antigravity"] * 3)

    def test_unarmed_or_with_no_wall_nothing_is_read(self):
        self.bug()
        self.arm = False
        code, out = self.go()
        self.assertEqual((code, self.asked, "not armed" in out), (0, [], True))
        self.arm, self.wall = True, "no seatbelt here"
        code, out = self.go()
        self.assertEqual((code, self.asked, "no seatbelt here" in out), (0, [], True))

    def test_the_prompt_holds_the_bug_and_its_files_changes_alone(self):
        self.commit(T0 + 2 * H, "another file", {OTHER: "still = 2\n"})
        self.main()
        self.bug(1)
        self.bug(2, labels=("bug", "imported"), done="the parser splits rows")
        self.go()
        first, second = (p for _, _, p in self.asked)
        self.assertIn(self.fix + " parse: split rows", first)
        self.assertIn("+    return x.split()", first)
        self.assertIn("Rows are not split.", first)
        self.assertNotIn("still.py", first)
        self.assertIn("since the last word on the issue", first)
        self.assertIn(J.DEFECT, first)
        self.assertNotIn(J.DEFECT, second)
        self.assertIn("`Done means: the parser splits rows`", second)

    def test_a_long_change_is_cut_and_says_so(self):
        self.commit(T0 + 2 * H, "big", {FILE: "x = 1\n" * 20000})
        self.main()
        self.bug()
        self.go()
        self.assertIn("(cut here: ", self.asked[0][2])
        self.assertLess(len(self.asked[0][2]), J.CHANGE_MAX + J.BODY_MAX)
        self.assertIn("+    return x.split()", self.asked[0][2], "the small change before it is whole")

    def test_a_fixed_citing_a_change_cut_short_keeps(self):
        big = self.commit(T0 + 2 * H, "big", {FILE: "x = 1\n" * 20000})
        self.main()
        for n, sha in ((1, big), (2, self.fix)):
            self.bug(n)
            self.answers[n] = "VERDICT: fixed " + sha
        self.assertIn("whose change it was shown whole", self.go()[1])
        self.assertIn(big + " big " + J.CUT_SHORT, self.asked[0][2])
        self.assertIn(self.fix + " parse: split rows\n", self.asked[0][2])
        self.assertEqual(sorted(self.followed()), ["log#2"])

    def test_a_fixed_citing_a_commit_past_the_list_keeps(self):
        self.commit(T0 + 2 * H, "later", {FILE: "x = 1\n"})
        self.main()
        self.bug()
        self.answers[1] = "VERDICT: fixed " + self.fix
        with patch.object(J, "LISTED", 1):
            self.go()
        self.assertNotIn(self.fix, self.asked[0][2])
        self.assertIn("(and 1 older commits, not listed)", self.asked[0][2])
        self.assertEqual(self.followed(), {})

    def test_the_room_goes_to_the_small_changes_first(self):
        got = J.share(["a" * 5000, "b" * 10, "c" * 5000], 2010)
        self.assertEqual((got[1], [w for _, w in got]), (("b" * 10, True), [False, True, False]))
        self.assertTrue(all(800 < len(got[i][0]) <= 1000 for i in (0, 2)), got)
        self.assertEqual(J.share([], 10), [])

    def test_a_file_the_secrets_guard_closes_leaves_for_no_vendor(self):
        for n, path in ((1, "_secrets/accounts.md"), (2, "modules/x/.env")):
            self.commit(T0 + 2 * H, "words", {path: "the word is hunter2\n"})
            self.bug(n, where=path)
        self.main()
        out = self.go()[1]
        self.assertEqual((self.asked, out.count("the secrets guard closes")), ([], 2))

    def test_an_imported_item_with_no_done_means_is_kept_unread(self):
        self.bug(labels=("bug", "imported"))
        self.issues[1]["body"] = self.issues[1]["body"].replace("Done means: rows split\n", "")
        self.assertIn("no `Done means` line", self.go()[1])
        self.assertEqual(self.asked, [])

    def test_another_logbook_keeps_the_weeks_count(self):
        self.logs.mkdir()
        (self.logs / "ops-judge.json").write_text(json.dumps(
            {"log": "ex/old", "calls": [[self.now - H, "codex"]], "bugs": {"1": [1, 1]}, "owed": {"1": {}}}), encoding="utf-8")
        j = J.Judge(ops.OPS, self.now)
        self.assertEqual((j.calls(J.WEEK), j.st["bugs"], j.st["owed"]), (1, {}, {}))

    def test_a_credential_in_the_text_leaves_for_no_vendor(self):
        self.bug(body="It printed " + SECRET)
        self.assertNotIn(SECRET, self.go()[1])
        self.assertEqual((self.asked, sorted(self.state()["bugs"])), ([], ["1"]))

    def test_a_read_that_fails_reads_no_bug(self):
        self.bug()
        self.refuse = {"labels=bug"}
        self.assertEqual(self.go()[0], 3)
        self.refuse = set()
        self.logs.mkdir(exist_ok=True)
        (self.logs / "ops-judge.json").write_text("{torn", encoding="utf-8")
        self.assertRaises(ops.Refused, self.go)
        self.assertEqual((self.asked, (self.logs / "ops-judge.json").read_text()), ([], "{torn"))

    def test_a_dry_run_asks_nobody_and_writes_nothing(self):
        self.bug()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = J.cmd(ops.OPS, SimpleNamespace(limit=False, dry_run=True))
        self.assertEqual((code, self.asked, self.writes, self.logs.exists()), (0, [], [], False))
        self.assertIn("#1 would be read", out.getvalue())

    def test_the_plain_pass_refuses_a_caller_that_is_not_the_desks_job(self):
        self.bug()
        drop = {*J.SESSION, *J.SESSION_ENV, *J.UNATTENDED_ENV, "LIGHTHOUSE_DESK", J.READER_ENV,
                "AUTOFINISH_CALLER_UNATTENDED", "DISPATCH_WIP_UNATTENDED", "CLAUDE_CODE_SESSION_ATTENDED",
                *getattr(ops.common, "AGENT_MARKS", ()),
                *(k for _, k in getattr(ops.common, "SESSION_CALLER_IDS", ()))}
        env = {k: v for k, v in os.environ.items() if k not in drop}
        with patch.dict(os.environ, env, clear=True), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(J.cmd(ops.OPS, SimpleNamespace(limit=False, dry_run=False)), 2)
        with patch.dict(os.environ, dict(env, LIGHTHOUSE_DESK="1", CLAUDECODE="1"), clear=True), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(J.cmd(ops.OPS, SimpleNamespace(limit=False, dry_run=False)), 2)
        self.assertEqual(self.asked, [])


class Turn(unittest.TestCase):
    """The turn itself, on a stand-in for council's arms."""

    def ask(self, provider="codex", row="same", why=None, arm=None, left=None):
        seen, gates, top = {}, [], ROOT / "turn" / self._testMethodName
        top.mkdir(parents=True, exist_ok=True)

        class Refused(Exception):
            pass

        def run_arm(rec, *args, **kw):
            seen.update(kw, args=args, caller=os.environ.get("REGATTA_UNATTENDED"), desk=os.environ.get("LIGHTHOUSE_DESK"))
            if left is not None:   # what council leaves on disk before its CLI speaks
                Path(top, "judge", provider, "prompt.md" if provider == "codex" else "agy.jsonl").write_text(left, encoding="utf-8")
            if arm:
                raise arm
            return dict(rec, state="ok", text="VERDICT: live")

        c = SimpleNamespace(Refused=Refused, fence=SimpleNamespace(FenceError=KeyError), STOP_SIGNALS=(), stop_signals=lambda: None,
                            judge_home=lambda home: (home, "demo"), fence_root=lambda out: str(top), run_uuid=lambda: "u",
                            arm_gates=lambda *a: gates.append(a[2]) or (why, "arm-user"), run_codex=run_arm, run_agy=run_arm,
                            drop_boxes=lambda run, phase: seen.update(dropped=(run, phase)))
        got = {"provider": provider, "model": "m"} if row == "same" else row
        with patch.object(ops, "gate_module", lambda: SimpleNamespace(resolve=lambda site: got)), patch.object(J, "git", lambda *a: "c0"), \
                patch.dict(os.environ, {"LIGHTHOUSE_DESK": "1"}):
            os.environ.pop("REGATTA_UNATTENDED", None)
            rec = J.turn(ops.OPS, c, provider, "site", SimpleNamespace(clone=top, main=J.MAIN % "main"), "words", "ex/log")
            self.assertEqual((os.environ.get("LIGHTHOUSE_DESK"), os.environ.get("REGATTA_UNATTENDED")), ("1", None))
        self.assertTrue(all(g == ["demo", "ex/log", "log"] for g in gates), "the logbook's words are judged as the target's")
        return rec, seen, str(top)

    def test_each_arm_runs_unattended_in_a_box_dropped_after_it(self):
        for provider in ("codex", "antigravity"):
            rec, seen, top = self.ask(provider)
            self.assertEqual((rec["state"], seen["caller"], seen["desk"], seen["dropped"], seen["user"], seen["read_only"]),
                             ("ok", "ops-judge", None, (top, "judge"), "arm-user", True))
            self.assertTrue(Path(top, "judge", provider, "box/copy").is_dir())

    def test_a_gate_an_off_row_or_another_provider_starts_nothing(self):
        for kw in ({"why": "no fence"}, {"row": None}, {"row": {"provider": "claude", "model": "m"}}):
            rec, seen, _ = self.ask(**kw)
            self.assertEqual((rec["state"], seen), ("refused", {}))

    def test_an_error_counts_as_a_read_only_once_the_arm_ran(self):
        for provider, left, state in (("codex", "words", "failed"), ("antigravity", "{", "failed"), ("codex", "wo", "refused"),
                                      ("codex", None, "refused"), ("antigravity", None, "refused")):
            rec, seen, top = self.ask(provider, arm=FileNotFoundError("x"), left=left)
            self.assertEqual((rec["state"], seen["dropped"]), (state, (top, "judge")), (provider, left))
            shutil.rmtree(top)

    def test_the_real_council_is_refused_where_no_arm_can_be_fenced(self):
        c = SimpleNamespace(fence=SimpleNamespace(available=lambda: False), NO_SEATBELT="no seatbelt on %s")
        with patch.object(ops.common, "load_source", lambda *a: c), patch.object(ops.common, "tool", lambda name: "council"):
            self.assertRaisesRegex(ops.Refused, "no seatbelt", J.council, ops.OPS)

    def test_the_names_the_turn_takes_from_council_are_there(self):
        text = (OPS.parents[2] / "wharf/bin/council").read_text(encoding="utf-8")
        for name in ("judge_home", "arm_gates", "fence_root", "run_codex", "run_agy", "run_uuid", "drop_boxes", "leave_where", "stop_signals"):
            self.assertRegex(text, r"(?m)^def %s\(" % name)
        self.assertTrue(callable(fence.leave_names))
        for name in ("run_codex", "run_agy"):
            self.assertRegex(text, r"(?m)^def %s\([^)]*read_only=False" % name)
        rows = json.loads((OPS.parents[2] / "regatta/settings/models.json").read_text(encoding="utf-8"))["sites"]
        self.assertEqual([rows[site]["provider"] for _, site in J.SITES], [p for p, _ in J.SITES])

    def test_symbols(self):
        for where, want in ((FILE + " split_row()", ["split_row"]), (FILE + ":40", []), ("`%s` `Rows.split`" % FILE, ["split"]),
                            (FILE + " (MAX_ROWS, near the top)", ["MAX_ROWS"]), (FILE + " near the top", []),
                            ("`still.py` in " + FILE, []), (FILE + " and test_judge.py:40, split_row()", ["split_row"]),
                            (FILE + ", ops_judge.jsonl and test_judge.py.", []), ("`%s`,`Rows`, `old_row`" % FILE, ["Rows", "old_row"]),
                            (FILE + " `still.py`/`Rows`", ["Rows"]), (FILE + " `def split_row(x)`", ["split_row"])):
            self.assertEqual(J.symbols(where)[0], want, where)
        self.assertEqual(J.symbols(FILE + " split_row() `Report.json` `still.py`"), (["split_row"], ["json"]), "no method is called py")
        for text, want in (("`class Rows`", ["Rows"]), ("`parse.py:Rows`", ["Rows"]), ("`%s:Rows`" % FILE, ["Rows"]), ("`Rows[int]`", ["Rows", "int"]),
                           ("`--dry-run`", ["--dry-run"]), ("with --dry-run on", ["--dry-run"]), ("`judge-max`", ["judge-max"]),
                           ("`lighthouse/judge-max`", ["judge-max", "lighthouse"]), ("`%s:40`" % FILE, []), ("`Rows.split(a, b)`", []),
                           ("`split_row (class Rows)`", ["Rows", "split_row"]), ("`split_row() in Rows (the parser)`", ["Rows", "parser", "split_row", "the"]),
                           ("class Rows", ["Rows"]), ("and MAX", ["MAX"]), ("and Rows.load", ["Rows", "load"]), ("(e.g. rows)", []), ("in RowParser, near the top", ["RowParser"]),
                           ("and _rows", ["_rows"]), ("and Rows.", ["Rows"]), ("and judge-max", ["judge-max"]), ("and rows", [])):
            self.assertEqual(J.symbols(FILE + " split_row() " + text)[1], want, text)


JUDGE_STORE = OPS.parents[2] / "wharf-runs/lib/judge_store.py"
DISPATCH_QUEUE = OPS.parents[2] / "wharf-runs/bin/dispatch-queue"


class S39(Case):
    """S39: shared question building, pinned git output, full repo_action_guard fencing and desk verification."""

    def bug(self, n=1, **kw):
        super().bug(n, **kw)
        self.issues[n]["id"] = 4_000_000_000 + n

    def ask_of(self, q, at=None):
        return {"v": 1, "state": "ask", "id": q.ask_id, "issue": q.issue, "github_id": q.github_id,
                "updated": q.updated, "at": int(self.now if at is None else at)}

    def answer_of(self, q, outcome, evidence=None, provider="codex", **overrides):
        row = dict(self.ask_of(q), state="answer", nonce="b" * 32, outcome=outcome)
        if outcome != "no-start":
            row["provider"] = provider
        if evidence is not None:
            row["evidence"] = evidence
        row.update(overrides)
        return row

    def clone_to(self, path, src=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        subprocess.run(["git", "clone", "-q", "--no-local", str(src or self.clone), str(path)], check=True, env=env)
        subprocess.run(["git", "-C", str(path), "update-ref", "refs/remotes/origin/main", "HEAD"], check=True, env=env)

    def test_two_clones_of_different_size_and_git_config_give_one_digest(self):
        self.bug(1, body="Rows stay whole.", where=FILE + " split_row()")
        self.comment(1, "Confirmed on Linux.", OWNER, at=T0 + 30)
        self.comment(1, "Stranger note excluded from prompt.", "acct-stranger", at=T0 + 40)
        self.issues[1]["updated_at"] = iso(T0 + 40)
        desk = J.Judge(ops.OPS, self.now)
        b_desk = desk.due()[0]
        q_desk, why = desk.prepare_question(b_desk, "a" * 32)
        self.assertEqual(why, "")
        self.assertIn("Confirmed on Linux.", q_desk.prompt)
        self.assertNotIn("Stranger note excluded from prompt.", q_desk.prompt)
        self.assertRegex(q_desk.prompt, r"index [0-9a-f]{40}\.\.[0-9a-f]{40}")
        # Build a second, larger clone with hostile local git config and GIT_DIFF_OPTS
        mac_projects = self.root / "mac_projects"
        mac_clone = mac_projects / "demo"
        self.clone_to(mac_clone)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
                   GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t")
        subprocess.run(["git", "-C", str(mac_clone), "checkout", "-qb", "bloat"], check=True, env=env)
        for k in range(30):
            (mac_clone / ("extra_%02d.txt" % k)).write_text("payload %d\n" % k, encoding="utf-8")
            subprocess.run(["git", "-C", str(mac_clone), "add", "-A"], check=True, env=env)
            subprocess.run(["git", "-C", str(mac_clone), "commit", "-qm", "extra %d" % k], check=True, env=env)
        for k, v in (("core.abbrev", "12"), ("diff.noprefix", "true"), ("diff.mnemonicPrefix", "true"),
                     ("diff.srcPrefix", "OLD/"), ("diff.dstPrefix", "NEW/"), ("diff.algorithm", "histogram"),
                     ("diff.context", "1"), ("diff.interHunkContext", "5"), ("diff.relative", "true"),
                     ("log.follow", "true"), ("log.showSignature", "true")):
            subprocess.run(["git", "-C", str(mac_clone), "config", k, v], check=True, env=env)
        with patch.object(ops.common, "PROJECTS", mac_projects), patch.dict(os.environ, {"GIT_DIFF_OPTS": "-u1"}):
            mac = J.Judge(ops.OPS, self.now, load_local=False)
            self.assertRaises(ops.Refused, mac.save)
            q_mac, mwhy = mac.reconstruct_question(self.ask_of(q_desk), q_desk.main_sha)
        self.assertEqual((mwhy, q_mac.prompt, q_mac.digest, q_mac.commits),
                         ("", q_desk.prompt, q_desk.digest, q_desk.commits))

    def test_linux_desk_prepares_guards_and_verifies_without_council(self):
        self.bug(1)
        self.bug(2, body="Leaked " + SECRET)
        self.commit(T0 + 2 * H, "secret file", {"_secrets/accounts.md": "word\n", "modules/demo/.env": "K=1\n"})
        self.main()
        self.bug(3, where="_secrets/accounts.md")
        self.bug(4, where="modules/demo/.env")
        with patch.object(ops.common, "tool", lambda name: None), \
                patch.object(fence, "available", lambda: False), \
                patch.object(J, "council", side_effect=AssertionError("council must not run")):
            self.assertRaises(ops.Refused, REAL_COUNCIL, ops.OPS)
            desk = J.Judge(ops.OPS, self.now)
            by_n = {b.n: b for b in desk.due()}
            q1, why1 = desk.prepare_question(by_n[1], "1" * 32)
            self.assertEqual(why1, "")
            self.assertIsNotNone(q1)
            for n, needle in ((2, "token"), (3, "vault folder"), (4, "env file")):
                q, why = desk.prepare_question(by_n[n], ("%d" % n) * 32)
                self.assertIsNone(q, n)
                self.assertIn(needle, why)
                self.assertNotIn(SECRET, why)
            chk = desk.verify_answer(q1.binding(), self.answer_of(q1, "fixed", self.fix))
            self.assertEqual((chk.status, chk.owed["sha"], chk.tip), ("owed", self.fix, q1.tip))

    def test_later_file_change_keeps_valid_answer_and_retains_original_tip_time(self):
        self.bug(1)
        desk = J.Judge(ops.OPS, self.now)
        q1, why = desk.prepare_question(desk.due()[0], "a" * 32)
        self.assertEqual(why, "")
        orig_tip = q1.tip
        # A small later change lands on FILE after the offer
        later = self.commit(T0 + 5 * H, "parse: tiny tweak", {FILE: "def split_row(x):\n    return x.split()  # ok\n"})
        self.main()
        chk_fix = desk.verify_answer(q1.binding(), self.answer_of(q1, "fixed", self.fix))
        self.assertEqual((chk_fix.status, chk_fix.owed["sha"], chk_fix.tip), ("owed", self.fix, orig_tip))
        chk_live = desk.verify_answer(q1.binding(), self.answer_of(q1, "live"))
        self.assertEqual((chk_live.status, chk_live.tip, chk_live.clear_delay), ("keep", orig_tip, False))
        # Pushed out of LISTED on fresh main -> rejected
        with patch.object(J, "LISTED", 1):
            chk_old = desk.verify_answer(q1.binding(), self.answer_of(q1, "fixed", self.fix))
        self.assertEqual((chk_old.status, chk_old.clear_delay), ("reject", False))
        # Side-branch commit not an ancestor of fresh main -> rejected on both hosts
        side = self.commit(T0 + 6 * H, "side", {FILE: "side = 1\n"})
        self.git("reset", "--hard", later)
        self.main()
        self.assertIn("not on main", desk.reconstruct_question(self.ask_of(q1), side)[1])
        bad_bind = dict(q1.binding(), main_sha=side)
        self.assertEqual(desk.verify_answer(bad_bind, self.answer_of(q1, "fixed", self.fix)).status, "drop")

    def test_gone_verifies_path_digest_derives_symbols_locally_and_checks_fresh_main(self):
        self.commit(T0 + 3 * H, "parse: remove split_row", {FILE: "x = 1\n"})
        self.main()
        self.bug(1)
        desk = J.Judge(ops.OPS, self.now)
        q, why = desk.prepare_question(desk.due()[0], "c" * 32)
        self.assertEqual(why, "")
        pv = J.parse_verdict(q.path, "Removed.\nVERDICT: gone " + FILE, q.commits)
        self.assertEqual((pv.outcome, pv.evidence), ("gone", J.path_digest(FILE)))
        # Later unrelated change to FILE keeps gone valid and retains original tip
        self.commit(T0 + 4 * H, "parse: comment", {FILE: "x = 2\n"})
        self.main()
        chk = desk.verify_answer(q.binding(), self.answer_of(q, "gone", pv.evidence))
        self.assertEqual((chk.status, chk.tip, chk.owed["path"], chk.owed["names"], chk.owed["bases"]),
                         ("owed", q.tip, FILE, ["split_row"], q.bases))
        # Wrong path digest rejected
        bad = desk.verify_answer(q.binding(), self.answer_of(q, "gone", J.path_digest(OTHER)))
        self.assertEqual((bad.status, bad.why), ("reject", "it names another file"))
        # Symbol reappearing on fresh main rejected
        self.commit(T0 + 5 * H, "parse: moved elsewhere", {"modules/other/moved.py": "def split_row(x):\n    return x\n"})
        self.main()
        moved = desk.verify_answer(q.binding(), self.answer_of(q, "gone", pv.evidence))
        self.assertEqual(moved.status, "reject")
        self.assertIn("still holds a symbol", moved.why)

    def test_a_core_without_the_action_guard_is_refused_in_words(self):
        with patch.object(ops.common, "repo_action_guard", None), self.assertRaisesRegex(ops.Refused, "core predates repo_action_guard"):
            J.Judge(ops.OPS, self.now)

    def test_defect7_full_repo_action_guard_and_symlink_loop_send_no_words(self):
        cfg = self.root / "cfg"
        (cfg / "regatta").mkdir(parents=True)

        def cfg_read(key):
            if key == "regatta/guarded":
                p = cfg / "regatta/guarded"
                if p.is_symlink() and not p.exists():
                    return None, "dangling"
                return (p.read_text(encoding="utf-8").splitlines(), None) if p.exists() else (None, None)
            return self.config(key)

        with patch.object(ops.common, "CONFIG", cfg), patch.object(ops.common, "config_read", cfg_read), \
                patch.object(ops, "place_of", ops.place_of):
            # 1. Guarded parent folder (both target and logbook)
            (cfg / "regatta/guarded").write_text("guard-org\n", encoding="utf-8")
            self.clone_to(self.root / "projects/guard-org/sub-app")
            self.reg["repos"]["guard-org/sub-app"] = {"github": "ex/sub-app", "issues": "logbook"}
            self.assertNotIn("guard-org/sub-app", J.Judge(ops.OPS, self.now).targets)
            # 2. owner/repo alias
            (cfg / "regatta/guarded").write_text("ex/guard-full\n", encoding="utf-8")
            self.clone_to(self.root / "projects/local-alias")
            self.reg["repos"]["local-alias"] = {"github": "ex/guard-full", "issues": "logbook"}
            self.assertNotIn("local-alias", J.Judge(ops.OPS, self.now).targets)
            # 3. Linked worktree of guarded repo and of confidential scope repo
            (cfg / "regatta/guarded").write_text("guarded-gh-name\n", encoding="utf-8")
            guard_main = self.root / "projects/guard-gh"
            self.clone_to(guard_main)
            wt_guard = self.root / "projects/wt-guard"
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
            subprocess.run(["git", "-C", str(guard_main), "worktree", "add", "-q", str(wt_guard), "-b", "wt-g"], check=True, env=env)
            subprocess.run(["git", "-C", str(wt_guard), "update-ref", "refs/remotes/origin/main", "HEAD"], check=True, env=env)
            self.reg["repos"]["guard-gh"] = {"github": "ex/guarded-gh-name"}
            self.reg["repos"]["wt-guard"] = {"github": "ex/open-wt", "issues": "logbook"}
            self.assertNotIn("wt-guard", J.Judge(ops.OPS, self.now).targets)
            # 3b. Linked worktree of confidential scope repo
            (cfg / "regatta/guarded").write_text("", encoding="utf-8")
            conf_main = self.root / "projects/conf-main"
            self.clone_to(conf_main)
            wt_conf = self.root / "projects/wt-conf"
            subprocess.run(["git", "-C", str(conf_main), "worktree", "add", "-q", str(wt_conf), "-b", "wt-c"], check=True, env=env)
            self.reg["repos"]["conf-main"] = {"github": "ex/conf-main"}
            self.reg["repos"]["wt-conf"] = {"github": "ex/open-wt2", "issues": "logbook"}
            self.reg["scopes"] = {"qz-sealed": {"confidential": True, "repos": ["conf-main"]}}
            self.assertNotIn("wt-conf", J.Judge(ops.OPS, self.now).targets)
            # 6. Symlink loop target and logbook clone (never crashes, never allowed)
            la, lb = self.root / "projects/loop-a", self.root / "projects/loop-b"
            os.symlink(str(lb), str(la))
            os.symlink(str(la), str(lb))
            self.reg["repos"]["loop-a"] = {"github": "ex/loop", "issues": "logbook"}
            j = J.Judge(ops.OPS, self.now)
            self.assertNotIn("loop-a", j.targets)
            w = ops.common.repo_action_guard((self.reg, False))
            self.assertTrue(J.repo_fenced_why(ops.OPS, "loop-a", "ex/loop", la, self.reg, w, ops.common.scope_resolver(self.reg), require_clone=True))
            log_loop = self.root / "projects/log"
            os.symlink(str(la), str(log_loop))
            self.assertEqual(J.Judge(ops.OPS, self.now).targets, {})
            log_loop.unlink()
            # Guarded logbook blocks all targets
            (cfg / "regatta/guarded").write_text("ex/log\n", encoding="utf-8")
            self.assertEqual(J.Judge(ops.OPS, self.now).targets, {})
            # 4. Malformed guarded list in repos.json fails closed
            (cfg / "regatta/guarded").write_text("", encoding="utf-8")
            self.reg["guarded"] = "demo"
            self.assertRaises(ops.Refused, J.Judge, ops.OPS, self.now)
            del self.reg["guarded"]
            # 5. Missing overlay registry fails closed
            (cfg / "regatta/overlay").write_text(str(self.root / "ov") + "\n", encoding="utf-8")
            with patch.object(ops.common, "read_registry", lambda: (None, False)):
                self.assertRaises(ops.Refused, J.Judge, ops.OPS, self.now)

    def test_rejections_identity_path_stale_diff_truncated_omitted_and_imported(self):
        big = self.commit(T0 + 2 * H, "parse: giant", {FILE: "x = 1\n" * 20000})
        self.main()
        self.bug(1, body="Defect body.")
        self.bug(2, labels=("bug", "imported"))
        self.issues[2]["body"] = self.issues[2]["body"].replace("Done means: rows split\n", "")
        desk = J.Judge(ops.OPS, self.now)
        by_n = {b.n: b for b in desk.due()}
        # Missing imported Done means rejected on both hosts
        self.assertIsNone(desk.prepare_question(by_n[2], "2" * 32)[0])
        q1, why = desk.prepare_question(by_n[1], "1" * 32)
        self.assertEqual(why, "")
        self.assertIn(self.fix, q1.commits)
        self.assertNotIn(big, q1.commits)
        # parse_verdict cases: valid fixed, truncated/omitted/ambiguous fixed, wrong path gone, live, unsure
        self.assertEqual(J.parse_verdict(FILE, "**VERDICT: fixed `%s`.**" % self.fix.upper(), q1.commits)[:2], ("fixed", self.fix))
        self.assertEqual(J.parse_verdict(FILE, "VERDICT: fixed 1234567", ["1234567" + "a" * 33, "1234567" + "b" * 33]).outcome, "unsure")
        self.assertEqual(J.parse_verdict(FILE, "VERDICT: fixed " + big, q1.commits).outcome, "unsure")
        self.assertEqual(J.parse_verdict(FILE, "VERDICT: fixed " + "0" * 40, q1.commits).outcome, "unsure")
        self.assertEqual(J.parse_verdict(FILE, "VERDICT: gone " + OTHER, q1.commits).outcome, "unsure")
        self.assertEqual(J.parse_verdict(FILE, "VERDICT: live", q1.commits)[:2], ("live", None))
        self.assertEqual(J.parse_verdict(FILE, "not a verdict", q1.commits)[:2], ("unsure", None))
        # Both hosts reject ineligible issues (closed, PR, untrusted author, wrong label, wrong repo URL, missing imported Done means)
        self.assertIsNone(desk.reconstruct_question(dict(self.ask_of(q1, at=self.now), issue=2, github_id=self.issues[2]["id"], updated=self.issues[2]["updated_at"]), q1.main_sha)[0])
        for mutate in (lambda d: d.update(state="closed"), lambda d: d.update(pull_request={}),
                       lambda d: d.update(user={"login": "acct-stranger"}),
                       lambda d: d.update(labels=[{"name": "bug"}, {"name": "ops:takeable"}]),
                       lambda d: d.update(repository_url="https://api.github.com/repos/ex/other")):
            saved = copy.deepcopy(self.issues[1])
            mutate(self.issues[1])
            self.assertIsNone(desk.reconstruct_question(self.ask_of(q1), q1.main_sha)[0])
            self.issues[1] = saved
        # Truncated commit forged on ref rejected by desk
        self.assertEqual(desk.verify_answer(q1.binding(), self.answer_of(q1, "fixed", big)).status, "reject")
        # Different issue with the same number rejected on both hosts
        self.issues[1]["id"] = 9_999_999
        self.assertIn("identity", desk.reconstruct_question(self.ask_of(q1), q1.main_sha)[1])
        self.assertEqual(desk.verify_answer(q1.binding(), self.answer_of(q1, "fixed", self.fix)).status, "drop")
        self.issues[1]["id"] = q1.github_id
        # Stale diff / changed prompt digest rejected (e.g. edited comment without updated_at change)
        self.comment(1, "New trusted word.", OWNER, at=T0 + 30)
        self.issues[1]["updated_at"] = q1.updated
        stale = desk.verify_answer(q1.binding(), self.answer_of(q1, "fixed", self.fix))
        self.assertEqual((stale.status, stale.clear_delay), ("reject", True))
        # Followed bug excluded on desk verification
        self.comments[1].clear()
        self.follow(1, "linked")
        self.assertEqual(desk.verify_answer(q1.binding(), self.answer_of(q1, "fixed", self.fix)).status, "drop")

    @unittest.skipUnless(JUDGE_STORE.exists() and DISPATCH_QUEUE.exists(), "wharf-runs judge_store is not here")
    def test_serialized_ref_holds_no_private_names_or_bug_words(self):
        js = ops.common.load_source("judge_store_s39", str(JUDGE_STORE))
        dq = ops.common.load_source("dq_s39", str(DISPATCH_QUEUE))
        bare = self.root / "queue.git"
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
                   GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t")
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True, env=env)
        blob = subprocess.run(["git", "--git-dir=%s" % bare, "hash-object", "-w", "--stdin"],
                              input=js.encode({"v": 1, "state": "idle", "last": None}), capture_output=True, check=True, env=env).stdout.decode().strip()
        tree = subprocess.run(["git", "--git-dir=%s" % bare, "mktree"],
                              input=("100644 blob %s\t%s\n" % (blob, js.FILE)).encode(), capture_output=True, check=True, env=env).stdout.decode().strip()
        cm = subprocess.run(["git", "--git-dir=%s" % bare, "commit-tree", tree, "-m", "init"],
                            capture_output=True, check=True, env=env).stdout.decode().strip()
        subprocess.run(["git", "--git-dir=%s" % bare, "update-ref", js.REF, cm], check=True, env=env)
        self.bug(1, body="qz-private-body-word", where=FILE + " split_row()")
        self.issues[1]["title"] = "qz-private-title-word"
        desk = J.Judge(ops.OPS, self.now)
        ask_row = js.new_ask(1, self.issues[1]["id"], self.issues[1]["updated_at"], int(self.now))
        q, why = desk.prepare_question(desk.due()[0], ask_row["id"])
        self.assertEqual(why, "")
        with patch.object(dq.common, "config_read", lambda key: ([str(bare)], None) if key == "wharf-runs/queue-repo" else (None, None)):
            st = js.open_store(dq, clock=lambda: self.now)
            st.clone = self.root / "qclone/clone.git"
            dq._DOWN.clear()
            r_off = js.offer(st, cm, ask_row)
            self.assertTrue(r_off.ok)
            r_take = js.take(st, r_off.row)
            self.assertTrue(r_take.ok)
            pv = J.parse_verdict(q.path, "VERDICT: fixed " + self.fix, q.commits)
            r_ans = js.answer(st, r_take.row, pv.outcome, "codex", pv.evidence)
            self.assertTrue(r_ans.ok)
        raw_commit = subprocess.run(["git", "--git-dir=%s" % bare, "cat-file", "-p", js.REF],
                                    capture_output=True, text=True, check=True, env=env).stdout
        raw_blob = subprocess.run(["git", "--git-dir=%s" % bare, "cat-file", "blob", "%s:%s" % (js.REF, js.FILE)],
                                  capture_output=True, text=True, check=True, env=env).stdout
        for needle in ("demo", "ex/demo", LOG, FILE, "parse.py", "split_row", "qz-private-title-word", "qz-private-body-word"):
            self.assertNotIn(needle, raw_commit + raw_blob)
        chk = desk.verify_answer(q.binding(), r_ans.row)
        self.assertEqual((chk.status, chk.owed["sha"]), ("owed", self.fix))
        # Also verify serialized ref for `gone` (path_digest only, no path or symbol)
        self.commit(T0 + 3 * H, "parse: drop split_row", {FILE: "x = 1\n"})
        self.main()
        ask2 = js.new_ask(1, self.issues[1]["id"], self.issues[1]["updated_at"], int(self.now))
        q2, why2 = desk.prepare_question(desk.due()[0], ask2["id"])
        self.assertEqual(why2, "")
        pv2 = J.parse_verdict(q2.path, "VERDICT: gone " + FILE, q2.commits)
        ans2_blob = js.encode(dict(ask2, state="answer", nonce="c" * 32, outcome=pv2.outcome, provider="antigravity", evidence=pv2.evidence)).decode()
        for needle in ("demo", "ex/demo", LOG, FILE, "parse.py", "split_row", "qz-private-title-word", "qz-private-body-word"):
            self.assertNotIn(needle, ans2_blob)
        chk2 = desk.verify_answer(q2.binding(), json.loads(ans2_blob))
        self.assertEqual((chk2.status, chk2.owed["path"], chk2.owed["names"]), ("owed", FILE, ["split_row"]))

    def test_global_system_and_count_diff_drivers_keep_one_digest(self):
        self.commit(T0 - 2 * H, "attrs", {".gitattributes": "*.py diff=python\n",
                                          FILE: "def alpha():\n    a = 1\n    b = 2\n    c = 3\n    d = 4\n    return a + b + c + d\n"})
        self.commit(T0 + 2 * H, "edit alpha", {FILE: "def alpha():\n    a = 1\n    b = 2\n    c = 3\n    d = 5\n    return a + b + c + d\n"})
        self.main()
        self.bug(1)
        desk = J.Judge(ops.OPS, self.now)
        q_desk, why = desk.prepare_question(desk.due()[0], "d" * 32)
        self.assertEqual(why, "")
        self.assertIn("@@ ", q_desk.prompt)
        self.assertNotIn("Binary files", q_desk.prompt)
        cfg_file = self.root / "hostile.gitconfig"
        cfg_file.write_text('[diff "default"]\n\txfuncname = ^def\n\tbinary = true\n[diff "python"]\n\txfuncname = ^def\n\tbinary = true\n', encoding="utf-8")
        mac_projects = self.root / "mac_cfg_projects"
        self.clone_to(mac_projects / "demo")
        for extra_env in (
            {"GIT_CONFIG_GLOBAL": str(cfg_file)},
            {"GIT_CONFIG_SYSTEM": str(cfg_file)},
            {"GIT_CONFIG_COUNT": "4",
             "GIT_CONFIG_KEY_0": "diff.default.xfuncname", "GIT_CONFIG_VALUE_0": "^def",
             "GIT_CONFIG_KEY_1": "diff.default.binary", "GIT_CONFIG_VALUE_1": "true",
             "GIT_CONFIG_KEY_2": "diff.python.xfuncname", "GIT_CONFIG_VALUE_2": "^def",
             "GIT_CONFIG_KEY_3": "diff.python.binary", "GIT_CONFIG_VALUE_3": "true"},
        ):
            with self.subTest(env=sorted(extra_env)), patch.object(ops.common, "PROJECTS", mac_projects), \
                    patch.dict(os.environ, extra_env):
                mac = J.Judge(ops.OPS, self.now, load_local=False)
                q_mac, mwhy = mac.reconstruct_question(self.ask_of(q_desk), q_desk.main_sha)
                self.assertEqual((mwhy, q_mac.prompt, q_mac.digest), ("", q_desk.prompt, q_desk.digest))

    def test_unreadable_logbook_parent_and_clone_fail_closed(self):
        cfg = self.root / "cfg_perm"
        (cfg / "regatta").mkdir(parents=True)
        (cfg / "regatta/guarded").write_text("guard-main\n", encoding="utf-8")
        guard_main = self.root / "projects/guard-main"
        self.clone_to(guard_main)
        self.reg["repos"]["guard-main"] = {"github": "ex/guard-main"}

        def cfg_read(key):
            if key == "regatta/guarded":
                return (cfg / "regatta/guarded").read_text(encoding="utf-8").splitlines(), None
            return self.config(key)

        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        locked = self.root / "projects/locked"
        locked.mkdir()
        os.symlink(str(guard_main), str(locked / "log"))
        log2 = self.root / "projects/log2"
        subprocess.run(["git", "-C", str(guard_main), "worktree", "add", "-q", str(log2), "-b", "wt-log"], check=True, env=env)
        with patch.object(ops.common, "CONFIG", cfg), patch.object(ops.common, "config_read", cfg_read), \
                patch.object(ops, "place_of", ops.place_of):
            if os.geteuid() != 0:
                try:
                    # 1. Mode-000 parent directory hides symlink to guarded repo
                    self.reg["repos"].pop("log", None)
                    self.reg["repos"]["locked/log"] = {"github": LOG}
                    locked.chmod(0o000)
                    j1 = J.Judge(ops.OPS, self.now, load_local=False)
                    self.assertEqual(j1.targets, {})
                    # 2. Mode-000 logbook clone directory hides .git worktree pointer to guarded repo
                    locked.chmod(0o755)
                    self.reg["repos"].pop("locked/log", None)
                    self.reg["repos"]["log2"] = {"github": LOG}
                    log2.chmod(0o000)
                    j2 = J.Judge(ops.OPS, self.now, load_local=False)
                    self.assertEqual(j2.targets, {})
                finally:
                    locked.chmod(0o755)
                    log2.chmod(0o755)
            # Also verify EACCES from os.lstat directly (covers root runners too)
            real_lstat = os.lstat

            def deny_log(p):
                if str(p).endswith(("/locked/log", "/log2/.git")):
                    raise PermissionError(13, "Permission denied", p)
                return real_lstat(p)

            with patch.object(os, "lstat", deny_log):
                self.reg["repos"].pop("log", None)
                self.reg["repos"].pop("log2", None)
                self.reg["repos"]["locked/log"] = {"github": LOG}
                self.assertEqual(J.Judge(ops.OPS, self.now, load_local=False).targets, {})
                self.reg["repos"].pop("locked/log", None)
                self.reg["repos"]["log2"] = {"github": LOG}
                self.assertEqual(J.Judge(ops.OPS, self.now, load_local=False).targets, {})

    def test_fenced_logbook_or_empty_targets_make_zero_github_calls(self):
        self.bug(1)
        desk = J.Judge(ops.OPS, self.now)
        q1, why = desk.prepare_question(desk.due()[0], "e" * 32)
        self.assertEqual(why, "")
        cfg = self.root / "cfg_zero_gh"
        (cfg / "regatta").mkdir(parents=True)
        (cfg / "regatta/guarded").write_text("ex/log\n", encoding="utf-8")

        def cfg_read(key):
            if key == "regatta/guarded":
                return (cfg / "regatta/guarded").read_text(encoding="utf-8").splitlines(), None
            return self.config(key)

        boom = AssertionError("must not query GitHub when logbook is fenced or no targets exist")
        with patch.object(ops.common, "CONFIG", cfg), patch.object(ops.common, "config_read", cfg_read), \
                patch.object(ops, "place_of", ops.place_of), \
                patch.object(ops, "gh_lines", side_effect=boom), \
                patch.object(ops, "gh_json", side_effect=boom):
            fenced = J.Judge(ops.OPS, self.now, load_local=False)
            self.assertEqual((fenced.log, fenced.targets), (LOG, {}))
            self.assertEqual(fenced.due(), [])
            self.assertIsNone(fenced.reconstruct_question(self.ask_of(q1), q1.main_sha)[0])
            self.assertEqual(fenced.verify_answer(q1.binding(), self.answer_of(q1, "fixed", self.fix)).status, "drop")
            # Empty targets (uncloned) with open logbook also makes zero GitHub calls
            (cfg / "regatta/guarded").write_text("", encoding="utf-8")
            with patch.object(ops.common, "PROJECTS", self.root / "empty_projects"):
                empty = J.Judge(ops.OPS, self.now, load_local=False)
                self.assertEqual((empty.log, empty.targets), (LOG, {}))
                self.assertEqual(empty.due(), [])
                self.assertIsNone(empty.reconstruct_question(self.ask_of(q1), q1.main_sha)[0])
                self.assertEqual(empty.verify_answer(q1.binding(), self.answer_of(q1, "fixed", self.fix)).status, "drop")

    def test_worktree_gitattributes_info_attributes_and_repo_local_config_keep_one_digest(self):
        c1 = self.commit(T0 - 2 * H, "parser class", {
            FILE: "class Parser:\n    def split_row(self, x):\n        a = 1\n        b = 2\n        c = 3\n        return x\n",
        })
        c2 = self.commit(T0 + 2 * H, "fix split", {
            FILE: "class Parser:\n    def split_row(self, x):\n        a = 1\n        b = 2\n        c = 3\n        return x.split()\n",
        })
        self.main()
        self.bug(1)
        desk = J.Judge(ops.OPS, self.now)
        q_desk, why = desk.prepare_question(desk.due()[0], "f" * 32)
        self.assertEqual((why, q_desk.main_sha), ("", c2))
        self.assertIn("class Parser:", q_desk.prompt)
        self.assertNotIn("Binary files", q_desk.prompt)
        # Advance origin with a .gitattributes commit while desk worktree stays at c2
        origin_bare = self.root / "attr_origin.git"
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
                   GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t")
        subprocess.run(["git", "clone", "-q", "--bare", str(self.clone), str(origin_bare)], check=True, env=env)
        mac_projects = self.root / "mac_attr_projects"
        mac_clone = mac_projects / "demo"
        subprocess.run(["git", "clone", "-q", str(origin_bare), str(mac_clone)], check=True, env=env)
        (mac_clone / ".gitattributes").write_text("*.py diff=python\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(mac_clone), "add", ".gitattributes"], check=True, env=env)
        subprocess.run(["git", "-C", str(mac_clone), "commit", "-qm", "add attrs"], check=True, env=env)
        subprocess.run(["git", "-C", str(mac_clone), "push", "-q", "origin", "main"], check=True, env=env)
        self.git("remote", "set-url", "origin", str(origin_bare))
        # Mac has .gitattributes in its worktree (at c3), plus hostile info/attributes and repo-local config
        (mac_clone / ".git/info/attributes").write_text("*.py -diff\n", encoding="utf-8")
        for k, v in (("diff.python.binary", "true"), ("diff.python.xfuncname", "^def"), ("core.bigFileThreshold", "10")):
            subprocess.run(["git", "-C", str(mac_clone), "config", k, v], check=True, env=env)
        with patch.object(ops.common, "PROJECTS", mac_projects):
            mac = J.Judge(ops.OPS, self.now, load_local=False)
            q_mac, mwhy = mac.reconstruct_question(self.ask_of(q_desk), c2)
        self.assertEqual((mwhy, q_mac.prompt, q_mac.digest), ("", q_desk.prompt, q_desk.digest))
        # Fast-forward desk's working tree to c3 (with .gitattributes) and add hostile clone-local config before verify_answer
        self.git("fetch", "-q", "origin", "+refs/heads/main:refs/remotes/origin/main")
        self.git("merge", "--ff-only", "-q", "refs/remotes/origin/main")
        (self.clone / ".git/info/attributes").write_text("*.py -diff\n", encoding="utf-8")
        self.git("config", "diff.python.binary", "true")
        self.git("config", "core.bigFileThreshold", "10")
        chk = desk.verify_answer(q_desk.binding(), self.answer_of(q_desk, "fixed", c2))
        self.assertEqual((chk.status, chk.owed["sha"], chk.tip), ("owed", c2, q_desk.tip))
        self.assertTrue(c1)

    def test_grep_config_and_diff_driver_do_not_pass_false_gone_in_verify_answer(self):
        self.commit(T0 - 2 * H, "two symbols", {
            ".gitattributes": "*.py diff=python\n",
            FILE: "def split_row(x):\n    return x\nfull = 1\n",
        })
        self.commit(T0 + 2 * H, "drop split_row keep full", {FILE: "full = 1\n"})
        self.main()
        self.bug(1, where=FILE + " split_row(), full")
        cases = (
            ("lineNumber", '[grep]\n\tlineNumber = true\n', {}),
            ("column", '[grep]\n\tcolumn = true\n', {}),
            ("color", '[color]\n\tgrep = always\n[color "grep"]\n\tselected = red\n', {}),
            ("binary_driver", '[diff "python"]\n\tbinary = true\n', {}),
            ("count", "", {"GIT_CONFIG_COUNT": "2",
                           "GIT_CONFIG_KEY_0": "grep.lineNumber", "GIT_CONFIG_VALUE_0": "true",
                           "GIT_CONFIG_KEY_1": "diff.python.binary", "GIT_CONFIG_VALUE_1": "true"}),
        )
        for label, cfg_text, extra in cases:
            with self.subTest(case=label):
                env_patch = dict(extra)
                if cfg_text:
                    cfg_file = self.root / ("grep_%s.gitconfig" % label)
                    cfg_file.write_text(cfg_text, encoding="utf-8")
                    env_patch["GIT_CONFIG_GLOBAL"] = str(cfg_file)
                with patch.dict(os.environ, env_patch):
                    desk = J.Judge(ops.OPS, self.now)
                    q, why = desk.prepare_question(desk.due()[0], "a" * 32)
                    self.assertEqual(why, "")
                    self.assertIn("full", q.maybe)
                    chk = desk.verify_answer(q.binding(), self.answer_of(q, "gone", J.path_digest(FILE)))
                    self.assertEqual(chk.status, "reject")
                    self.assertIn("still holds a symbol", chk.why)
        # Also verify repo-local config and .git/info/attributes cannot break defined()/held()
        self.git("config", "grep.lineNumber", "true")
        self.git("config", "grep.column", "true")
        self.git("config", "diff.python.binary", "true")
        (self.clone / ".git/info/attributes").write_text("*.py -diff\n", encoding="utf-8")
        desk = J.Judge(ops.OPS, self.now)
        q, why = desk.prepare_question(desk.due()[0], "a" * 32)
        self.assertEqual(why, "")
        self.assertIn("full", q.maybe)
        chk = desk.verify_answer(q.binding(), self.answer_of(q, "gone", J.path_digest(FILE)))
        self.assertEqual(chk.status, "reject")
        self.assertIn("still holds a symbol", chk.why)

    def test_uncloned_logbook_under_confidential_parent_or_symlink_parent_is_fenced(self):
        cfg = self.root / "cfg_uncloned_log"
        (cfg / "regatta").mkdir(parents=True)
        (cfg / "regatta/guarded").write_text("", encoding="utf-8")

        def cfg_read(key):
            if key == "regatta/guarded":
                return (cfg / "regatta/guarded").read_text(encoding="utf-8").splitlines(), None
            return self.config(key)

        with patch.object(ops.common, "CONFIG", cfg), patch.object(ops.common, "config_read", cfg_read), \
                patch.object(ops, "place_of", ops.place_of):
            # 1. Uncloned logbook under a confidential scope parent directory
            self.reg["repos"].pop("log", None)
            self.reg["repos"]["org"] = {"github": "ex/org"}
            self.reg["repos"]["org/log"] = {"github": LOG}
            self.reg["scopes"] = {"qz-sealed": {"confidential": True, "repos": ["org"]}}
            self.assertEqual(J.Judge(ops.OPS, self.now, load_local=False).targets, {})
            # 2. Uncloned logbook under a symlinked parent pointing to a confidential scope repo
            self.reg["repos"].pop("org", None)
            self.reg["repos"].pop("org/log", None)
            conf_main = self.root / "projects/conf-main"
            conf_main.mkdir(parents=True)
            os.symlink(str(conf_main), str(self.root / "projects/alias-parent"))
            self.reg["repos"]["conf-main"] = {"github": "ex/conf-main"}
            self.reg["repos"]["alias-parent/log"] = {"github": LOG}
            self.reg["scopes"] = {"qz-sealed": {"confidential": True, "repos": ["conf-main"]}}
            self.assertEqual(J.Judge(ops.OPS, self.now, load_local=False).targets, {})

    def test_secondary_logbook_alias_and_url_form_confidential_alias_are_fenced(self):
        cfg = self.root / "cfg_alias_fence"
        (cfg / "regatta").mkdir(parents=True)
        (cfg / "regatta/guarded").write_text("guard-main\n", encoding="utf-8")

        def cfg_read(key):
            if key == "regatta/guarded":
                return (cfg / "regatta/guarded").read_text(encoding="utf-8").splitlines(), None
            return self.config(key)

        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        guard_main = self.root / "projects/guard-main"
        self.clone_to(guard_main)
        z_log = self.root / "projects/z-log"
        subprocess.run(["git", "-C", str(guard_main), "worktree", "add", "-q", str(z_log), "-b", "wt-zlog"], check=True, env=env)
        z_demo = self.root / "projects/z-demo"
        subprocess.run(["git", "-C", str(guard_main), "worktree", "add", "-q", str(z_demo), "-b", "wt-zdemo"], check=True, env=env)
        with patch.object(ops.common, "CONFIG", cfg), patch.object(ops.common, "config_read", cfg_read), \
                patch.object(ops, "place_of", ops.place_of):
            # 1. Secondary logbook alias (alphabetically after uncloned a-log) is a guarded worktree
            self.reg["repos"].pop("log", None)
            self.reg["repos"]["guard-main"] = {"github": "ex/guard-main"}
            self.reg["repos"]["a-log"] = {"github": LOG}
            self.reg["repos"]["z-log"] = {"github": LOG}
            self.assertEqual(J.Judge(ops.OPS, self.now, load_local=False).targets, {})
            # 2. Target has a URL-form confidential alias
            self.reg["repos"].pop("a-log", None)
            self.reg["repos"].pop("z-log", None)
            self.reg["repos"]["log"] = {"github": LOG}
            (cfg / "regatta/guarded").write_text("", encoding="utf-8")
            self.reg["repos"]["secret-alias"] = {"github": "https://github.com/%s.git" % SLUG}
            self.reg["scopes"] = {"qz-sealed": {"confidential": True, "repos": ["secret-alias"]}}
            self.assertEqual(J.Judge(ops.OPS, self.now, load_local=False).targets, {})
            # 3. Target has a secondary URL-form alias cloned as a guarded worktree
            self.reg["repos"].pop("secret-alias", None)
            self.reg["scopes"] = {}
            (cfg / "regatta/guarded").write_text("guard-main\n", encoding="utf-8")
            self.reg["repos"]["z-demo"] = {"github": "https://github.com/%s.git" % SLUG}
            self.assertEqual(J.Judge(ops.OPS, self.now, load_local=False).targets, {})

    def test_unanswered_drops_on_closed_updated_followed_or_fenced_and_fenced_makes_no_gh_calls(self):
        self.bug(1)
        desk = J.Judge(ops.OPS, self.now)
        q1, why = desk.prepare_question(desk.due()[0], "a" * 32)
        self.assertEqual(why, "")
        # Unchanged open bug keeps unanswered (retaining retry delay)
        ok = desk.verify_answer(q1.binding(), self.answer_of(q1, "unanswered"))
        self.assertEqual((ok.status, ok.outcome, ok.clear_delay, ok.tip), ("keep", "unanswered", False, q1.tip))
        # Closed issue drops unanswered and clears delay
        saved = copy.deepcopy(self.issues[1])
        self.issues[1]["state"] = "closed"
        chk = desk.verify_answer(q1.binding(), self.answer_of(q1, "unanswered"))
        self.assertEqual((chk.status, chk.clear_delay), ("drop", True))
        self.issues[1] = copy.deepcopy(saved)
        # Updated / reopened issue drops unanswered and clears delay
        self.issues[1]["updated_at"] = iso(self.now + 10)
        chk = desk.verify_answer(q1.binding(), self.answer_of(q1, "unanswered"))
        self.assertEqual((chk.status, chk.clear_delay), ("drop", True))
        self.issues[1] = copy.deepcopy(saved)
        # Followed issue drops unanswered and clears delay
        self.follow(1, "linked")
        chk = desk.verify_answer(q1.binding(), self.answer_of(q1, "unanswered"))
        self.assertEqual((chk.status, chk.clear_delay), ("drop", True))
        (self.logs / "ops-land.json").unlink()
        # Fenced logbook drops both unanswered and no-start with zero GitHub calls
        cfg = self.root / "cfg_unans_fence"
        (cfg / "regatta").mkdir(parents=True)
        (cfg / "regatta/guarded").write_text("ex/log\n", encoding="utf-8")

        def cfg_read(key):
            if key == "regatta/guarded":
                return (cfg / "regatta/guarded").read_text(encoding="utf-8").splitlines(), None
            return self.config(key)

        boom = AssertionError("must not query GitHub when fenced")
        with patch.object(ops.common, "CONFIG", cfg), patch.object(ops.common, "config_read", cfg_read), \
                patch.object(ops, "place_of", ops.place_of), \
                patch.object(ops, "gh_lines", side_effect=boom), \
                patch.object(ops, "gh_json", side_effect=boom):
            fenced = J.Judge(ops.OPS, self.now, load_local=False)
            for outc in ("unanswered", "no-start"):
                chk = fenced.verify_answer(q1.binding(), self.answer_of(q1, outc))
                self.assertEqual((chk.status, chk.outcome, chk.clear_delay), ("drop", outc, True), outc)

    def test_guarded_worktree_subdir_logbook_and_alias_are_fenced(self):
        cfg = self.root / "cfg_wt_sub"
        (cfg / "regatta").mkdir(parents=True)
        (cfg / "regatta/guarded").write_text("guard-main\n", encoding="utf-8")

        def cfg_read(key):
            if key == "regatta/guarded":
                return (cfg / "regatta/guarded").read_text(encoding="utf-8").splitlines(), None
            return self.config(key)

        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        guard_main = self.root / "projects/guard-main"
        self.clone_to(guard_main)
        wt_sub = self.root / "projects/wt-sub"
        subprocess.run(["git", "-C", str(guard_main), "worktree", "add", "-q", str(wt_sub), "-b", "wt-sub"], check=True, env=env)
        (wt_sub / "log").mkdir()
        (wt_sub / "demo-sub").mkdir()
        with patch.object(ops.common, "CONFIG", cfg), patch.object(ops.common, "config_read", cfg_read), \
                patch.object(ops, "place_of", ops.place_of):
            self.reg["repos"]["guard-main"] = {"github": "ex/guard-main"}
            # 1. Existing subdirectory (without its own .git) inside guarded worktree registered as logbook
            self.reg["repos"].pop("log", None)
            self.reg["repos"]["wt-sub/log"] = {"github": LOG}
            self.assertEqual(J.Judge(ops.OPS, self.now, load_local=False).targets, {})
            # 2. Uncloned subdirectory inside guarded worktree registered as logbook
            self.reg["repos"].pop("wt-sub/log", None)
            self.reg["repos"]["wt-sub/missing-log"] = {"github": LOG}
            self.assertEqual(J.Judge(ops.OPS, self.now, load_local=False).targets, {})
            # 3. Existing subdirectory (without its own .git) inside guarded worktree registered as target alias
            self.reg["repos"].pop("wt-sub/missing-log", None)
            self.reg["repos"]["log"] = {"github": LOG}
            self.reg["repos"]["wt-sub/demo-sub"] = {"github": SLUG}
            self.assertEqual(J.Judge(ops.OPS, self.now, load_local=False).targets, {})

    def test_tilde_prefixed_logbook_and_alias_keys_are_expanded_and_fenced(self):
        cfg = self.root / "cfg_tilde"
        (cfg / "regatta").mkdir(parents=True)
        (cfg / "regatta/guarded").write_text("guard-main\n", encoding="utf-8")

        def cfg_read(key):
            if key == "regatta/guarded":
                return (cfg / "regatta/guarded").read_text(encoding="utf-8").splitlines(), None
            return self.config(key)

        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        guard_main = self.root / "projects/guard-main"
        self.clone_to(guard_main)
        wt_log = self.root / "wt-log"
        wt_alias = self.root / "wt-alias"
        subprocess.run(["git", "-C", str(guard_main), "worktree", "add", "-q", str(wt_log), "-b", "wt-tlog"], check=True, env=env)
        subprocess.run(["git", "-C", str(guard_main), "worktree", "add", "-q", str(wt_alias), "-b", "wt-talias"], check=True, env=env)
        with patch.object(ops.common, "CONFIG", cfg), patch.object(ops.common, "config_read", cfg_read), \
                patch.object(ops, "place_of", ops.place_of), \
                patch.dict(os.environ, {"HOME": str(self.root)}):
            self.reg["repos"]["guard-main"] = {"github": "ex/guard-main"}
            # 1. ~/wt-log (guarded linked worktree) fences the logbook
            self.reg["repos"].pop("log", None)
            self.reg["repos"]["~/wt-log"] = {"github": LOG}
            self.assertEqual(J.Judge(ops.OPS, self.now, load_local=False).targets, {})
            # 2. ~/wt-alias (confidential linked worktree) fences the target
            self.reg["repos"].pop("~/wt-log", None)
            self.reg["repos"]["log"] = {"github": LOG}
            (cfg / "regatta/guarded").write_text("", encoding="utf-8")
            self.reg["scopes"] = {"qz-sealed": {"confidential": True, "repos": ["guard-main"]}}
            self.reg["repos"]["~/wt-alias"] = {"github": SLUG}
            self.assertEqual(J.Judge(ops.OPS, self.now, load_local=False).targets, {})
            # 3. Uncloned ~/projects/sec/log under confidential scope "sec" fences the logbook
            self.reg["repos"].pop("~/wt-alias", None)
            self.reg["repos"].pop("log", None)
            self.reg["repos"]["sec"] = {"github": "ex/sec"}
            self.reg["repos"]["~/projects/sec/log"] = {"github": LOG}
            self.reg["scopes"] = {"qz-sealed": {"confidential": True, "repos": ["sec"]}}
            self.assertEqual(J.Judge(ops.OPS, self.now, load_local=False).targets, {})
            # 4. Unexpandable ~user key fails closed
            self.reg["repos"].pop("~/projects/sec/log", None)
            self.reg["scopes"] = {}
            self.reg["repos"]["~qx-no-such-user/log"] = {"github": LOG}
            self.assertEqual(J.Judge(ops.OPS, self.now, load_local=False).targets, {})
        # 5. NUL byte and lone surrogate fail closed before expanduser
        self.assertIsNone(J._key_clone(ops.OPS, "~/bad\x00path")[0])
        self.assertIsNone(J._key_clone(ops.OPS, "~/bad\ud800path")[0])

    def fence_config(self, *guarded):
        """Point the core at a config whose guarded list is GUARDED."""
        cfg = self.root / "cfg_fence"
        (cfg / "regatta").mkdir(parents=True)
        for obj, name, value in ((ops.common, "CONFIG", cfg),
                                 (ops.common, "config_read", lambda key: (list(guarded), None)
                                  if key == "regatta/guarded" else self.config(key))):
            p = patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)

    def targets_with(self, key, slug):
        """The judge's targets with one more registry entry, KEY at SLUG (as the logbook: in place of `log`)."""
        repos = {k: v for k, v in self.reg["repos"].items() if k != "log" or slug != LOG}
        with patch.dict(self.reg, {"repos": dict(repos, **{key: {"github": slug}})}):
            return list(J.Judge(ops.OPS, self.now, load_local=False).targets)

    def test_a_folder_below_a_checkout_git_cannot_read_is_fenced(self):
        self.fence_config("guard-main")
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        guard, wt = self.root / "projects/guard-main", self.root / "projects/wt-sub"
        self.clone_to(guard)
        subprocess.run(["git", "-C", str(guard), "worktree", "add", "-q", str(wt), "-b", "wt-sub"], check=True, env=env)
        (wt / "log").mkdir()
        (wt / "demo-sub").mkdir()
        self.reg["repos"]["guard-main"] = {"github": "ex/guard-main"}
        dot, conf = wt / ".git", guard / ".git/config"
        dot_text, conf_text = dot.read_text(encoding="utf-8"), conf.read_text(encoding="utf-8")

        def link(to):
            dot.unlink()
            os.symlink(str(to), str(dot))

        shapes = {"intact": lambda: None, "symlink loop": lambda: link(dot), "dangling symlink": lambda: link(wt / "gone"),
                  "dangling gitdir": lambda: dot.write_text("gitdir: %s\n" % (guard / ".git/worktrees/gone"), encoding="utf-8"),
                  "no gitdir line": lambda: dot.write_text("torn\n", encoding="utf-8"),
                  "torn config": lambda: conf.write_text("[core\n", encoding="utf-8"),
                  "a format git lacks": lambda: conf.write_text("[core]\n\trepositoryformatversion = 99\n", encoding="utf-8")}
        if os.geteuid() != 0:   # root reads a mode-000 file
            shapes.update({"unreadable .git": lambda: dot.chmod(0o000), "unreadable main .git": lambda: (guard / ".git").chmod(0o000)})
        with patch.dict(os.environ, {"HOME": str(self.root)}):
            for shape, tear in shapes.items():
                tear()
                try:
                    for key, slug in (("wt-sub/log", LOG), ("wt-sub/missing/log", LOG), ("~/projects/wt-sub/missing-log", LOG),
                                      ("wt-sub/demo-sub", SLUG), ("wt-sub/missing-demo", SLUG)):
                        with self.subTest(shape=shape, key=key):
                            self.assertEqual(self.targets_with(key, slug), [])
                finally:
                    (guard / ".git").chmod(0o755)
                    if dot.is_symlink():
                        dot.unlink()
                    else:
                        dot.chmod(0o644)
                    dot.write_text(dot_text, encoding="utf-8")
                    conf.write_text(conf_text, encoding="utf-8")

    def test_a_torn_checkout_inside_an_open_one_is_never_read_as_the_open_one(self):
        # git passes a `.git` that is no repository and no plain file, and climbs, so it answers with the repository around it.
        self.fence_config()
        for at in ("open", "open/inner"):
            self.clone_to(self.root / "projects" / at)
        (self.root / "projects/open/inner/sub").mkdir()
        self.assertEqual(self.targets_with("open/inner/sub", SLUG), ["demo"])
        dot = self.root / "projects/open/inner/.git"
        for shape, tear in (("no HEAD", (dot / "HEAD").unlink),
                            ("a pipe", lambda: (dot.rename(dot.with_name("was")), os.mkfifo(str(dot)))),
                            ("an empty file", lambda: (dot.unlink(), dot.touch()))):
            tear()
            for key, slug in (("open/inner", SLUG), ("open/inner/sub", SLUG), ("open/inner/missing", SLUG), ("open/inner/sub", LOG)):
                with self.subTest(shape=shape, key=key, slug=slug):
                    self.assertEqual(self.targets_with(key, slug), [])

    def test_ordinary_folders_stay_open(self):
        self.fence_config("guard-main")
        self.clone_to(self.root / "projects/open")
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        subprocess.run(["git", "-C", str(self.root / "projects/open"), "worktree", "add", "-q", str(self.root / "projects/open-wt"),
                        "-b", "open-wt"], check=True, env=env)
        for d in ("open/sub", "open-wt/sub", "plain/sub"):
            (self.root / "projects" / d).mkdir(parents=True)
        os.symlink(str(self.root / "projects/open"), str(self.root / "projects/open-link"))
        for key in ("open", "open/sub", "open/missing", "open-wt", "open-wt/sub", "open-wt/missing/log", "open-link",
                    "open-link/sub", "plain", "plain/sub", "plain/missing", "missing", "missing/log"):
            for slug in (SLUG, LOG):
                with self.subTest(key=key, slug=slug):
                    self.assertEqual(self.targets_with(key, slug), ["demo"])


@unittest.skipUnless(JUDGE_STORE.exists() and DISPATCH_QUEUE.exists(), "needs wharf-runs")
class Remote(Case):
    """S40: the real S38 leased store on a bare queue, with the same strict GitHub and fake clock as S28/S39."""
    def setUp(self):
        super().setUp()
        self.js = common.load_source("judge_store_s40", str(JUDGE_STORE))
        self.dq = common.load_source("dq_s40", str(DISPATCH_QUEUE))
        self.bare, self.generation = self.root / "queue.git", "generation-one"
        self.qenv = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
                         GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t")
        subprocess.run(["git", "init", "-q", "--bare", str(self.bare)], check=True, env=self.qenv)
        self.plant(self.js.encode({"v": 1, "state": "idle", "last": None}))
        self.store = self.js.open_store(self.dq, clock=lambda: self.now)
        self.store.clone = self.root / "queue-clone/clone.git"
        self.dq._DOWN.clear()
        j = J.Judge(ops.OPS, self.now)
        j.st["desk"] = J.desk_ledger()
        j.save()
        self.bug()

    def config(self, key):
        return ([str(self.bare)], None) if key == "wharf-runs/queue-repo" else super().config(key)

    def qgit(self, *args, input=None):
        return subprocess.run(["git", "--git-dir=%s" % self.bare, *args], input=input, text=True,
                              capture_output=True, check=True, env=self.qenv).stdout.strip()

    def plant(self, blob):
        b = self.qgit("hash-object", "-w", "--stdin", input=blob.decode())
        t = self.qgit("mktree", input="100644 blob %s\tjudge.json\n" % b)
        self.qgit("update-ref", self.js.REF, self.qgit("commit-tree", t, "-m", "fixture"))

    def bug(self, n=1, **kw):
        super().bug(n, **kw)
        self.issues[n]["id"] = 4_000_000_000 + n

    def go(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = J.exchange(ops.OPS, self.js, self.store, lambda: self.generation if self.arm else None)
        self.assertEqual(self.asked, [], "a desk exchange must never call a local vendor")
        return code, out.getvalue()

    def edit_state(self, fn):
        st = self.state()
        fn(st)
        (self.logs / "ops-judge.json").write_text(json.dumps(st), encoding="utf-8")

    def pending(self):
        return self.state()["desk"]["pending"]

    def answer(self, outcome="live", evidence=None, provider="codex"):
        take = self.js.take(self.store, self.js.get(self.store).row)
        self.assertTrue(take.ok)
        self.assertTrue(self.js.answer(self.store, take.row, outcome,
                                      None if outcome == "no-start" else provider, evidence).ok)

    def crash_save(self, predicate):
        save = J.Desk.save
        def failing(j):
            if predicate(j):
                raise OSError("injected atomic replacement failure")
            save(j)
        return patch.object(J.Desk, "save", failing)

    def test_fixed_handover_and_replay_act_once_on_r9(self):
        self.assertEqual(self.go()[0], 0)
        p = self.pending()
        self.assertEqual(self.state()["calls"], [p["call"]])
        self.assertEqual(p["call"], [self.now + self.js.START_S, "codex"])
        self.answer("fixed", self.fix)
        self.assertEqual(self.go()[0], 0)
        self.assertEqual((len(self.followed()), len(self.state()["calls"]), self.writes), (1, 1, []))
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(len(self.followed()), 1)
        self.assertEqual(self.closed(), [], "a merged PR alone is not R9 proof")

    def test_pending_is_durable_before_offer_and_failed_save_publishes_nothing(self):
        with self.crash_save(lambda j: j.d["pending"] is not None):
            self.assertEqual(self.go()[0], 3)
        self.assertEqual(self.js.get(self.store).row["state"], "idle")
        self.assertEqual(self.state()["calls"], [])
        offer = self.js.offer
        def inspect(store, base, ask):
            self.assertEqual((self.pending()["base"], self.pending()["ask"]), (base, ask))
            return offer(store, base, ask)
        with patch.object(self.js, "offer", inspect):
            self.assertEqual(self.go()[0], 0)

    def test_delayed_offer_is_fenced_before_releasing_the_reservation(self):
        with patch.object(self.js, "offer", side_effect=OSError("killed before publication")):
            self.assertEqual(self.go()[0], 3)
        p = self.pending()
        self.now += self.js.START_S
        self.assertEqual(self.go()[0], 0)
        self.assertNotEqual(self.pending()["ask"]["id"], p["ask"]["id"])
        self.assertEqual(self.state()["calls"], [self.pending()["call"]])
        self.assertEqual(self.state()["desk"]["last"], p["ask"]["id"])
        self.assertEqual(self.js.offer(self.store, p["base"], p["ask"]).word, "lost")

    def test_uncertain_offer_that_was_taken_is_never_republished_or_released(self):
        offer = self.js.offer
        def uncertain(store, base, ask):
            result = offer(store, base, ask)
            self.assertTrue(self.js.take(store, result.row).ok)
            raise self.js.JudgeError("unsure", "lost reply")
        with patch.object(self.js, "offer", uncertain):
            self.assertEqual(self.go()[0], 3)
        with patch.object(self.js, "offer", side_effect=AssertionError("republished a take")):
            self.assertEqual(self.go()[0], 0)
        self.assertEqual(len(self.state()["calls"]), 1)
        self.now += self.js.ACCEPT_S
        with patch.object(self.js, "retire", side_effect=self.js.JudgeError("refused", "no write")):
            self.assertEqual(self.go()[0], 3)
        self.assertIsNone(self.pending())
        self.assertIsNotNone(self.state()["desk"]["retiring"])
        self.assertEqual(self.go()[0], 0)
        self.assertEqual((len(self.state()["calls"]), self.state()["owed"]), (1, {}))

    def test_lost_withdrawal_lease_requires_a_fresh_look(self):
        self.go()
        retire = self.js.retire
        def racing(store, base, ask_id):
            self.js.take(store, self.js.get(store).row)
            return retire(store, base, ask_id)
        self.generation = "generation-two"
        with patch.object(self.js, "retire", racing):
            self.assertEqual(self.go()[0], 0)
        self.assertEqual(len(self.state()["calls"]), 1)
        self.assertIsNotNone(self.pending())
        self.assertEqual(self.go()[0], 0)

    def test_withdrawal_crash_finishes_only_the_unused_release(self):
        self.go()
        old_id = self.pending()["ask"]["id"]
        self.now += self.js.START_S
        with self.crash_save(lambda j: j.d["pending"] is None):
            self.assertEqual(self.go()[0], 3)
        self.assertIsNotNone(self.pending())
        self.assertEqual(self.js.get(self.store).row["state"], "idle")
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(self.state()["desk"]["last"], old_id)
        self.assertNotEqual(self.pending()["ask"]["id"], old_id)
        self.assertEqual(self.state()["calls"], [self.pending()["call"]])

    def test_retirement_crash_and_lost_ack_do_not_recreate_owed(self):
        self.go()
        self.answer("fixed", self.fix)
        with patch.object(self.js, "retire", side_effect=self.js.JudgeError("unsure", "lost ack")):
            self.assertEqual(self.go()[0], 3)
        self.assertEqual((self.pending(), len(self.state()["owed"]), self.followed()), (None, 1, {}))
        with patch.object(J.Desk, "record", side_effect=AssertionError("answer replayed")):
            self.assertEqual(self.go()[0], 0)
            self.assertEqual(self.go()[0], 0)
        self.assertEqual((len(self.followed()), len(self.state()["calls"])), (1, 1))

    def test_torn_ref_blocks_owed_and_tried_close_recovers_after_issue_changes(self):
        self.commit(T0 + 3 * H, "remove parser", {FILE: "x = 1\n"})
        self.main()
        self.go()
        self.answer("gone", J.path_digest(FILE))
        self.lost = "POST"
        self.assertEqual(self.go()[0], 3)
        self.assertTrue(self.state()["owed"]["1"]["tried"])
        old = self.qgit("rev-parse", self.js.REF)
        self.plant(b"{}\n")
        before = list(self.writes)
        self.assertEqual(self.go()[0], 3)
        self.assertEqual(self.writes, before)
        self.qgit("update-ref", self.js.REF, old)
        self.comment(1, "A later word on the closed issue.")
        self.generation = "generation-two"   # an existing close still owes its comment after rearming
        self.assertEqual(self.go()[0], 0)
        self.assertEqual((len(self.closed()), sum(m == "POST" for m, _, _ in self.writes), self.state()["owed"]), (1, 1, {}))

    def test_changed_answer_clears_delay_but_counts_its_started_turn(self):
        self.go()
        self.answer("fixed", self.fix)
        self.issues[1]["updated_at"] = iso(self.now + 1)
        self.assertEqual(self.go()[0], 0)
        self.assertEqual((self.state()["bugs"], self.state()["owed"], len(self.state()["calls"])), ({}, {}, 2))
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(self.pending()["ask"]["issue"], 1)

    def test_reopen_clears_all_read_kinds_between_listings_and_at_quota(self):
        for kind in ("live", "unsure", "skipped", "fixed"):
            with self.subTest(kind=kind):
                self.bug()
                self.edit_state(lambda s: s.update(bugs={}, calls=[], owed={}, desk=J.desk_ledger(self.js.get(self.store).row["last"])))
                if kind == "skipped":
                    with patch.object(J.Desk, "prepare_question", return_value=(None, "guarded")):
                        self.go()
                else:
                    self.go()
                    self.answer(kind, self.fix if kind == "fixed" else None)
                    self.locked = kind == "fixed"
                    self.go()
                self.now += H
                self.issues[1].update(state="closed", updated_at=iso(self.now))
                if kind in ("live", "skipped"):
                    self.cap = ["1"]
                    self.edit_state(lambda s: s.update(calls=[[self.now, "codex"]]))
                    self.go()   # complete listing prunes even when no room remains
                    self.assertNotIn("1", self.state()["bugs"])
                self.issues[1].update(state="open", updated_at=iso(self.now + 1))
                self.events[1] = [{"event": "reopened", "created_at": iso(self.now + 1)}]
                self.commit(self.now + 2, "parser changed after reopen", {FILE: "def split_row(x): return x.split(',')\n" + "#" * len(kind)})
                self.main()
                self.now += 3
                self.cap, self.locked = None, False
                self.go()
                if self.pending() is None:   # a changed owed verdict was retired by this pass
                    self.go()
                self.assertEqual(self.pending()["ask"]["issue"], 1)
                self.issues[1]["state"] = "closed"   # leave no due work between these independent reopen scenarios
                self.answer("no-start")
                self.go()

    def test_ordinary_edit_keeps_delay_and_unanswered_keeps_last_answered_tip(self):
        self.go()
        self.answer()
        self.go()
        tip = self.state()["bugs"]["1"][1]
        self.issues[1]["updated_at"] = iso(self.now + 1)
        self.go()
        self.assertIsNone(self.pending())
        self.now += J.WEEK + 1
        self.commit(self.now - H, "new parser", {FILE: "def split_row(x): return list(x)\n"})
        self.main()
        self.go()
        self.answer("unanswered")
        self.assertEqual(self.go()[0], 3)
        self.assertEqual(self.state()["bugs"]["1"][1], tip)
        charged, read = self.state()["calls"], self.state()["bugs"]["1"]
        self.assertIsNone(self.pending())
        self.assertEqual(self.js.get(self.store).row["state"], "idle")
        rows = [json.loads(line) for line in (self.logs / "ops-judge.jsonl").read_text().splitlines()]
        failed = [r for r in rows if r.get("event") == "unread" and r.get("verdict") == "unanswered"]
        self.assertEqual((len(failed), failed[0]["number"], failed[0]["provider"]), (1, 1, "codex"))
        self.assertEqual(self.go()[0], 0)
        self.assertEqual((self.state()["calls"], self.state()["bugs"]["1"]), (charged, read))
        self.assertIsNone(self.pending(), "an unanswered read keeps its weekly retry delay after replay")

    def test_preserved_s28_read_checks_reopens_without_a_seen_version(self):
        read, charge = [self.now, T0 + H], [self.now, "codex"]
        self.edit_state(lambda s: s.update(bugs={"1": read}, calls=[charge]))
        self.now += H
        self.issues[1]["updated_at"] = iso(self.now)
        self.commit(self.now, "parser changed after preserved read", {FILE: "def split_row(x): return list(x)\n"})
        self.main()
        self.assertEqual(self.go()[0], 0)
        self.assertIsNone(self.pending(), "an ordinary edit retains the preserved retry delay")
        self.assertEqual((self.state()["bugs"]["1"], self.state()["calls"]), (read, [charge]))
        self.now += 1
        self.events[1] = [{"event": "reopened", "created_at": iso(self.now)}]
        self.issues[1]["updated_at"] = iso(self.now)
        self.commit(self.now + 1, "parser changed after reopen", {FILE: "def split_row(x): return tuple(x)\n"})
        self.main()
        self.now += 2
        self.cap = ["1"]
        self.assertEqual(self.go()[0], 0)
        self.assertNotIn("1", self.state()["bugs"], "reopen invalidates preserved reads even at quota")
        self.assertEqual(self.state()["calls"], [charge])
        self.cap = None
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(self.pending()["ask"]["issue"], 1)
        self.assertNotIn("1", self.state()["bugs"])
        self.assertEqual(self.state()["calls"], [charge, self.pending()["call"]])

    def owe_gone(self):
        self.commit(T0 + 3 * H, "remove parser", {FILE: "x = 1\n"})
        self.main()
        self.go()
        self.answer("gone", J.path_digest(FILE))
        with patch.object(J.Desk, "before_settle", return_value=False):
            self.assertEqual(self.go()[0], 0)
        return copy.deepcopy(self.state()["owed"]["1"])

    def test_a_close_revoked_before_its_write_is_no_tried_close(self):
        self.owe_gone()
        with patch.object(J.Desk, "before_write", return_value=False):
            self.assertEqual(self.go()[0], 0)
        self.assertNotIn("tried", self.state()["owed"]["1"])
        self.issues[1].update(state="closed", state_reason="not_planned", updated_at=iso(self.now + 1))
        self.assertEqual(self.go()[0], 0)
        self.assertEqual((self.writes, self.state()["owed"]), ([], {}), "a person's own close is not ours to explain")

    def test_a_tried_close_whose_issue_is_gone_is_dropped(self):
        self.owe_gone()
        with patch.object(ops, "gh_write", side_effect=ops.Refused("timed out")):
            self.assertEqual(self.go()[0], 3)
        get = ops.gh_json
        def missing(path, **kw):
            if path.endswith("/issues/1"):
                raise ops.Refused("not found", 404)
            return get(path, **kw)
        with patch.object(ops, "gh_json", missing):
            self.assertEqual(self.go()[0], 0)
        self.assertEqual((self.state()["owed"], self.writes), ({}, []))

    def test_a_torn_log_line_does_not_hold_an_unanswered_retirement(self):
        self.go()
        self.answer("unanswered")
        path = self.logs / "ops-judge.jsonl"
        path.write_bytes(b'{"event": "ke\xff\n')
        self.assertEqual(self.go()[0], 3)
        self.assertIsNone(self.state()["desk"]["retiring"])
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(path.read_bytes().count(b'"unanswered"'), 1)

    def test_an_absent_logbook_key_saves_nothing(self):
        self.edit_state(lambda s: s.update(bugs={"1": [self.now - H, 5]}))
        before, config = self.state(), self.config
        with patch.object(common, "config_read", lambda key, *a, **k: (None, None) if key == "helm/logbook-repo" else config(key)):
            self.assertEqual(self.go(), (0, "ops judge: off: no logbook is configured\n"))
            self.assertEqual(self.state(), before)
            self.edit_state(lambda s: s.update(owed={"1": {"target": "demo", "seen": iso(T0), "at": self.now, "verdict": "fixed", "sha": self.fix}}))
            before = self.state()
            self.assertEqual(self.go(), (0, "ops judge: off: no logbook is configured\n"))
        self.assertEqual(self.state(), before, "work still owed waits for the key")

    def test_one_bugs_unread_events_hold_up_nothing_else_and_an_edit_is_asked_about_once(self):
        self.go()
        self.answer("fixed", self.fix)
        with patch.object(J.Desk, "before_settle", return_value=False):
            self.go()
        self.bug(2)
        self.bug(3)
        self.edit_state(lambda s: (s["bugs"].update({"2": [self.now, T0]}), s["desk"]["seen"].update({"2": [4_000_000_002, iso(T0 - 1)]})))
        lines, asked = ops.gh_lines, []
        def events(path, **kw):
            if "issues/2/events" in path:
                asked.append(path)
                if len(asked) == 1:
                    raise ops.Refused("events unread")
            return lines(path, **kw)
        with patch.object(ops, "gh_lines", events):
            self.assertEqual(self.go()[0], 3)
            self.assertEqual((len(self.followed()), self.pending()["ask"]["issue"]), (1, 3))
            self.assertEqual(self.state()["bugs"]["2"], [self.now, T0])
            for _ in range(3):
                self.answer("no-start")
                self.assertEqual(self.go()[0], 0)
        self.assertEqual(len(asked), 2, "one failed read, one that answered, then no more until the next edit")

    def test_an_outage_delays_no_more_bugs_than_s28_would(self):
        for n in range(2, 7):
            self.bug(n)
        with patch.object(J.Desk, "prepare_question", side_effect=ops.Refused("rate limit")):
            code, said = self.go()
        self.assertEqual((code, len(self.state()["bugs"])), (3, J.MISSES))
        self.assertIn("%d bugs in a row did not read" % J.MISSES, said)
        self.go()
        self.assertEqual(self.pending()["ask"]["issue"], J.MISSES + 1)

    def test_a_reopen_while_a_question_is_prepared_clears_the_delay(self):
        def reopened(j, b, ask_id):
            self.now += 60
            self.issues[1]["updated_at"] = iso(self.now)
            self.events[1] = [{"event": "reopened", "created_at": iso(self.now)}]
            self.now += 60
            raise ops.Refused("comments unread")
        with patch.object(J.Desk, "prepare_question", reopened):
            self.assertEqual(self.go()[0], 3)
        self.commit(self.now, "parser changed after the reopen", {FILE: "def split_row(x): return list(x)\n"})
        self.main()
        self.now += H
        self.go()
        self.assertEqual(self.pending()["ask"]["issue"], 1)

    def test_a_verdict_dropped_by_a_new_arming_is_read_again_after_its_week(self):
        self.go()
        self.answer("fixed", self.fix)
        with patch.object(J.Desk, "before_settle", return_value=False):
            self.go()
        read, self.generation = self.state()["bugs"]["1"][0], "generation-two"
        self.assertEqual(self.go()[0], 0)
        self.assertEqual((self.state()["owed"], self.state()["bugs"], self.pending()), ({}, {"1": [read, 0]}, None))
        self.now += J.WEEK + 1
        self.go()
        self.assertEqual(self.pending()["ask"]["issue"], 1)

    def test_slow_skips_do_not_age_the_question_and_only_a_published_one_is_called_offered(self):
        self.bug(2)
        prepare = J.Desk.prepare_question
        def slow(j, b, ask_id):
            if b.n == 1:
                self.now += 900
                return None, "guarded"
            return prepare(j, b, ask_id)
        with patch.object(J.Desk, "prepare_question", slow):
            self.assertIn("one question offered", self.go()[1])
        self.assertEqual(self.pending()["ask"]["at"], self.now)
        self.answer("no-start")
        def off(j, b, ask_id):
            self.arm = False
            return prepare(j, b, ask_id)
        with patch.object(J.Desk, "prepare_question", off):
            self.assertIn("the question was not published", self.go()[1])

    def test_a_target_whose_git_does_not_read_is_named(self):
        with patch.object(J, "landings", side_effect=ops.Refused("git log exited 128")):
            code, said = self.go()
        self.assertEqual(code, 3)
        self.assertIn("demo: git log exited 128", said)

    def test_a_busy_land_lock_costs_no_answer(self):
        self.go()
        self.answer("fixed", self.fix)
        self.now += H
        self.locked = True
        self.assertEqual(self.go()[0], 0)
        self.assertEqual((list(self.state()["owed"]), self.followed(), self.pending()), (["1"], {}, None))
        self.locked, self.now = False, self.now + H
        self.assertEqual(self.go()[0], 0)
        self.assertEqual((self.state()["owed"], len(self.followed())), ({}, 1))

    def test_a_target_that_does_not_read_keeps_its_answer_and_verdict(self):
        fenced = J.repo_fenced_why
        def why(said, log):
            def judged(o, key, slug, clone, *a, **kw):
                return said if (slug == LOG) == log else fenced(o, key, slug, clone, *a, **kw)
            return patch.object(J, "repo_fenced_why", judged)
        self.go()
        self.answer("fixed", self.fix)
        pending = self.pending()
        for log in (False, True):
            with self.subTest("a finished answer", log=log), why("git checkout does not read", log):
                self.assertEqual(self.go()[0], 3)
                self.assertEqual((self.pending(), self.state()["owed"]), (pending, {}))
        self.locked = True
        self.go()
        self.locked, owed = False, self.state()["owed"]
        self.assertEqual(list(owed), ["1"])
        for log in (False, True):
            with self.subTest("an owed verdict", log=log), why("path does not resolve (Permission denied)", log):
                self.assertEqual(self.go()[0], 3)
                self.assertEqual((self.state()["owed"], self.followed()), (owed, {}))
        self.assertEqual(self.go()[0], 0)
        self.assertEqual((self.state()["owed"], len(self.followed()), len(self.state()["calls"])), ({}, 1, 1))

    def test_a_checkout_that_does_not_read_is_named_with_nothing_waiting(self):
        for key, said in (("demo", "demo: path does not resolve"), ("log", "the logbook: path does not resolve")):
            at, aside = self.root / "projects" / key, self.root / "aside"
            with self.subTest(key):
                if at.exists():
                    at.rename(aside)
                at.symlink_to(self.root / "nowhere")
                code, out = self.go()
                self.assertEqual(code, 3)
                self.assertIn(said, out)
                self.assertIsNone(self.pending())
                at.unlink()
                if aside.exists():
                    aside.rename(at)
        self.assertEqual(self.go()[0], 0)
        self.assertIsNotNone(self.pending())

    def test_an_answer_that_lands_over_a_retired_take_is_retired_too(self):
        for order in ("after a failed retire", "before the retire"):
            with self.subTest(order):
                self.go()
                take = self.js.take(self.store, self.js.get(self.store).row)
                charge, retire, landed = self.pending()["call"], self.js.retire, []
                self.now += 2 * H + 60
                def late():
                    with patch.object(self.js, "POST_S", 5 * H):   # judged at the Mac's fetch, an hour before its push lands
                        landed.append(self.js.answer(self.store, take.row, "fixed", "codex", self.fix).ok)
                def raced(store, base, ask_id):
                    late()
                    return retire(store, base, ask_id)
                failed = self.js.JudgeError("unsure", "the push timed out")
                with patch.object(self.js, "retire", side_effect=failed if order.startswith("after") else raced):
                    self.assertEqual(self.go()[0], 3 if order.startswith("after") else 0)
                if order.startswith("after"):
                    late()
                self.assertEqual((landed, self.js.get(self.store).row["state"]), ([True], "answer"))
                self.assertIsNotNone(self.state()["desk"]["retiring"])
                self.assertEqual(self.go()[0], 0)
                self.assertIsNone(self.state()["desk"]["retiring"])
                self.assertEqual((self.js.get(self.store).row["state"], self.state()["owed"], self.followed()), ("idle", {}, {}))
                self.assertIn(charge, self.state()["calls"])
                self.now += J.WEEK + H

    def test_half_a_log_row_is_no_logged_failure(self):
        self.go()
        ask_id = self.pending()["ask"]["id"]
        self.answer("unanswered")
        path = self.logs / "ops-judge.jsonl"
        def short(at, rows):
            if rows:
                with at.open("ab") as f:
                    f.write(json.dumps(rows[0], sort_keys=True).encode()[:60])
        with patch.object(L, "write_rows", short):
            self.assertEqual(self.go()[0], 3)
        self.assertIn(ask_id, path.read_text())
        self.assertIsNotNone(self.state()["desk"]["retiring"])
        self.assertEqual(self.go()[0], 3)
        self.assertIsNone(self.state()["desk"]["retiring"])
        whole = []
        for line in path.read_text().splitlines():
            with contextlib.suppress(ValueError):
                whole.append(json.loads(line))
        self.assertEqual([r.get("ask_id") for r in whole], [ask_id])
        self.assertEqual(self.go()[0], 0)

    def test_a_target_known_to_be_out_still_drops_its_verdict(self):
        self.go()
        self.answer("fixed", self.fix)
        self.locked = True
        self.go()
        self.locked = False
        with patch.object(J, "repo_fenced_why", return_value="a guarded repo"):
            self.assertEqual(self.go()[0], 0)
        self.assertEqual((self.state()["owed"], self.followed()), ({}, {}))

    def test_a_save_is_on_disk_before_the_ref_moves(self):
        synced, real, moves = [], os.fsync, []
        def fsync(fd):
            synced.append(os.fstat(fd).st_ino)
            real(fd)
        def moving(name):
            move = getattr(self.js, name)
            def moved(*a, **kw):
                ours = [os.stat(p).st_ino for p in (self.logs / "ops-judge.json", self.logs)]
                self.assertEqual([i for i in synced if i in ours][-2:], ours, name)
                moves.append(name)
                return move(*a, **kw)
            return patch.object(self.js, name, moved)
        with patch.object(os, "fsync", fsync), moving("offer"), moving("retire"):
            self.assertEqual(self.go()[0], 0)
            self.answer("live")
            self.assertEqual(self.go()[0], 0)
        self.assertEqual(moves, ["offer", "retire"])

    def test_a_failed_open_listing_holds_up_no_owed_act(self):
        self.go()
        self.answer("fixed", self.fix)
        with patch.object(J.Desk, "before_settle", return_value=False):
            self.go()
        lines = ops.gh_lines
        def unlisted(path, **kw):
            if "?state=open" in path:
                raise ops.Refused("timed out")
            return lines(path, **kw)
        with patch.object(ops, "gh_lines", unlisted):
            self.assertEqual(self.go()[0], 3)
        self.assertEqual((self.state()["owed"], len(self.followed())), ({}, 1))

    def test_slow_reads_end_a_pass_and_it_says_so(self):
        for n in range(2, 9):
            self.bug(n)
        read = {str(n): [self.now, T0] for n in range(2, 9)}
        self.edit_state(lambda s: s.update(bugs=dict(read)))
        lines, clock, asked = ops.gh_lines, [0], []
        def slow(path, **kw):
            if "/events?" in path:
                clock[0] += 100
                asked.append(path)
                raise ops.Refused("timed out")
            return lines(path, **kw)
        timed = SimpleNamespace(time=lambda: self.now, monotonic=lambda: clock[0])
        with patch.object(J, "time", timed), patch.object(ops, "gh_lines", slow), \
                patch.object(J.Desk, "prepare_question", return_value=(None, "guarded")):
            self.assertEqual(self.go()[0], 3)
        self.assertEqual(len(asked), J.LIST_S // 100 + 1)
        self.assertEqual({n: self.state()["bugs"][n] for n in read}, read)
        def slow_skip(j, b, ask_id):
            clock[0] += J.PASS_S + 1
            return None, "guarded"
        self.edit_state(lambda s: s.update(bugs={}))
        with patch.object(J, "time", timed), patch.object(J.Desk, "prepare_question", slow_skip):
            self.assertEqual(self.go(), (0, "ops judge: out of time with questions still due\n"))
        self.assertEqual(len(self.state()["bugs"]), 1)

    def test_ambiguous_close_that_did_not_land_cannot_reuse_an_old_generation(self):
        self.owe_gone()
        with patch.object(ops, "gh_write", side_effect=ops.Refused("timed out before close")):
            self.assertEqual(self.go()[0], 3)
        self.assertTrue(self.state()["owed"]["1"]["tried"])
        self.assertEqual(self.issues[1]["state"], "open")
        self.generation = "generation-two"
        self.assertEqual(self.go()[0], 0)
        self.assertEqual((self.writes, self.closed()), ([], []))

    def test_fixed_handover_rechecks_authority_after_each_late_read(self):
        self.go()
        self.answer("fixed", self.fix)
        with patch.object(J.Desk, "before_settle", return_value=False):
            self.assertEqual(self.go()[0], 0)
        base, get, lines, follow = self.state(), ops.gh_json, ops.gh_lines, L.follow
        for boundary in ("pulls", "reopen"):
            for mode in ("off", "paused", "new generation"):
                with self.subTest(boundary=boundary, mode=mode):
                    (self.logs / "ops-judge.json").write_text(json.dumps(base), encoding="utf-8")
                    for name in ("ops-land.json", "ops-land.jsonl", "ops-judge.jsonl"):
                        (self.logs / name).unlink(missing_ok=True)
                    self.arm, self.cap, self.generation = True, None, "generation-one"
                    following, revoked = [], []
                    def revoke():
                        revoked.append(mode)
                        if mode == "off":
                            self.arm = False
                        elif mode == "paused":
                            self.cap = ["0"]
                        else:
                            self.generation = "generation-two"
                    def late_get(path, **kw):
                        value = get(path, **kw)
                        if boundary == "pulls" and "/commits/" in path:
                            revoke()
                        return value
                    def late_lines(path, **kw):
                        value = lines(path, **kw)
                        if boundary == "reopen" and following and "/events?" in path:
                            revoke()
                        return value
                    def real_follow(*args, **kw):
                        following.append(True)
                        try:
                            return follow(*args, **kw)
                        finally:
                            following.clear()
                    with patch.object(ops, "gh_json", late_get), patch.object(ops, "gh_lines", late_lines), \
                            patch.object(L, "follow", real_follow):
                        self.assertEqual(self.go()[0], 0)
                    self.assertEqual(revoked, [mode], "the selected late read must have been reached")
                    self.assertEqual((self.followed(), self.state()["owed"], self.state()["calls"]),
                                     ({}, base["owed"], base["calls"]))
                    self.assertFalse((self.logs / "ops-land.jsonl").exists(), "no handover event may persist")
                    self.assertEqual(self.writes, [])
        self.arm, self.cap, self.generation = True, None, "generation-one"
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(self.go()[0], 0)
        self.assertEqual((len(self.followed()), self.state()["owed"]), (1, {}))

    def test_preparation_refusals_keep_the_old_tip_and_weekly_delay_without_a_start(self):
        prepare, lines = J.Desk.prepare_question, ops.gh_lines
        for source in ("comments", "git"):
            with self.subTest(source=source):
                self.edit_state(lambda s: s.update(bugs={"1": [self.now - J.WEEK - 1, T0]}, calls=[]))
                (self.logs / "ops-judge.jsonl").unlink(missing_ok=True)
                def unread_lines(path, **kw):
                    if source == "comments" and "/comments?" in path:
                        raise ops.Refused("preparation comments unread")
                    return lines(path, **kw)
                def unread_prepare(j, *args, **kw):
                    if source == "git":
                        with patch.object(J, "git", side_effect=ops.Refused("preparation git unread")):
                            return prepare(j, *args, **kw)
                    return prepare(j, *args, **kw)
                with patch.object(ops, "gh_lines", unread_lines), patch.object(J.Desk, "prepare_question", unread_prepare):
                    self.assertEqual(self.go()[0], 3)
                    self.assertEqual((self.state()["bugs"]["1"], self.state()["calls"], self.pending()),
                                     ([self.now, T0], [], None))
                    self.assertEqual(self.go()[0], 0, "the failed preparation must wait a week before retrying")
                rows = [json.loads(line) for line in (self.logs / "ops-judge.jsonl").read_text().splitlines()]
                unread = [r for r in rows if r["event"] == "unread"]
                self.assertEqual((len(unread), unread[0]["number"]), (1, 1))
                self.assertEqual(self.js.get(self.store).row["state"], "idle")

    def test_final_close_evidence_cannot_outlive_authority(self):
        owed, fetch = self.owe_gone(), J.fetch_main
        for mode in ("off", "new generation", "paused"):
            with self.subTest(mode=mode):
                calls = []
                def revoke(*args):
                    fetch(*args)
                    calls.append(1)
                    if len(calls) == 2:   # acceptance proof first; gone's final fresh-main check second
                        if mode == "off":
                            self.arm = False
                        elif mode == "new generation":
                            self.generation = "generation-two"
                        else:
                            self.cap = ["0"]
                with patch.object(J, "fetch_main", revoke):
                    self.assertEqual(self.go()[0], 0)
                self.assertEqual(len(calls), 2)
                self.assertEqual(self.writes, [], "the final fetch revoked permission to close or comment")
                self.assertIn("1", self.state()["owed"])
                self.arm, self.cap, self.generation = True, None, "generation-one"
                self.edit_state(lambda s: s["owed"].update({"1": copy.deepcopy(owed)}))
        self.assertEqual(self.go()[0], 0)
        self.assertEqual((len(self.closed()), sum(m == "POST" for m, _, _ in self.writes)), (1, 1))

    def test_comment_rechecks_authority_after_close_and_final_comment_listing(self):
        self.owe_gone()
        lines = ops.gh_lines
        def revoke(path, **kw):
            rows = lines(path, **kw)
            if "/comments?" in path and self.issues[1]["state"] == "closed":
                self.generation = "generation-two"
            return rows
        with patch.object(ops, "gh_lines", revoke):
            self.assertEqual(self.go()[0], 0)
        self.assertEqual([m for m, _, _ in self.writes], ["PATCH"])
        self.assertTrue(self.state()["owed"]["1"]["tried"])
        self.assertEqual(self.go()[0], 0)
        self.assertEqual([m for m, _, _ in self.writes], ["PATCH", "POST"])
        self.assertEqual(self.state()["owed"], {})

    def test_later_preparation_failure_flushes_a_completed_close_log_once(self):
        self.owe_gone()
        self.bug(2)
        with patch.object(J.Desk, "prepare_question", side_effect=ops.Refused("later question unread")):
            self.assertEqual(self.go()[0], 3)
        self.assertEqual((len(self.closed()), self.state()["owed"]), (1, {}))
        path = self.logs / "ops-judge.jsonl"
        self.assertTrue(path.exists(), "completed settlement logs survive a later failure")
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        self.assertEqual(sum(r.get("event") == "closed" and r["number"] == 1 for r in rows), 1)
        before = list(self.writes)
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(self.writes, before, "the completed close and comment must not replay")

    def test_rolling_limits_possible_codex_and_preserved_calls_on_logbook_move(self):
        self.edit_state(lambda s: s.update(calls=[[self.now, "codex"]] * J.CODEX_DAY))
        self.go()
        self.assertEqual(self.pending()["call"][1], "antigravity")
        self.answer("no-start")
        self.cap = ["7"]
        self.go()
        self.assertEqual(len(self.state()["calls"]), J.CODEX_DAY)
        self.go()
        self.assertIsNone(self.pending())
        self.now += J.DAY
        self.go()
        self.assertIsNotNone(self.pending(), "exact day boundary must free old calls")
        self.issues[1]["state"] = "closed"
        self.answer("no-start")
        self.go()
        self.edit_state(lambda s: s.update(log="ex/old"))
        j = J.Desk(ops.OPS, self.now, self.js, self.store, lambda: self.generation)
        self.assertEqual(len(j.st["calls"]), J.CODEX_DAY)

    def test_unanswered_log_survives_retirement_errors_without_replaying_the_read(self):
        self.edit_state(lambda s: s.update(bugs={"1": [self.now - J.WEEK - 1, T0]}))
        self.go()
        ask_id, charge = self.pending()["ask"]["id"], self.pending()["call"]
        self.answer("unanswered")
        with patch.object(self.js, "retire", side_effect=self.js.JudgeError("refused", "no write")):
            self.assertEqual(self.go()[0], 3)
        state = self.state()
        self.assertEqual((state["calls"], state["bugs"]["1"][1], state["owed"]), ([charge], T0, {}))
        self.assertIsNone(self.pending())
        self.assertIsNotNone(state["desk"]["retiring"])
        path = self.logs / "ops-judge.jsonl"
        def failed():
            return [json.loads(line) for line in path.read_text().splitlines() if '"unanswered"' in line]
        self.assertEqual(len(failed()), 1, "failure must be logged even while acknowledgement is refused")
        self.assertEqual((failed()[0]["number"], failed()[0]["provider"]), (1, "codex"))
        with patch.object(J.Desk, "record", side_effect=AssertionError("read replayed")), \
                patch.object(J.Desk, "verify_answer", side_effect=AssertionError("answer replayed")):
            self.assertEqual(self.go()[0], 0)
            self.assertEqual(self.go()[0], 0)
        self.assertEqual((self.state()["calls"], self.state()["bugs"], self.state()["owed"]),
                         (state["calls"], state["bugs"], {}))
        self.assertEqual(len(failed()), 1)
        self.assertIsNone(self.state()["desk"]["retiring"])
        self.assertEqual(self.js.get(self.store).row["last"], ask_id)

    def test_unanswered_log_recovers_a_crash_after_durable_accounting(self):
        self.go()
        self.answer("unanswered")
        with patch.object(J.Desk, "acknowledge", side_effect=OSError("crash before acknowledgement")):
            self.assertEqual(self.go()[0], 3)
        state = self.state()
        with patch.object(J.Desk, "record", side_effect=AssertionError("read replayed")):
            self.assertEqual(self.go()[0], 3, "recovered unanswered failure still makes this pass fail")
            self.assertEqual(self.go()[0], 0)
        rows = [json.loads(line) for line in (self.logs / "ops-judge.jsonl").read_text().splitlines()]
        self.assertEqual(sum(r.get("verdict") == "unanswered" for r in rows), 1)
        self.assertEqual((self.state()["calls"], self.state()["bugs"]), (state["calls"], state["bugs"]))

    def test_unanswered_log_append_and_ack_crashes_recover_once(self):
        self.go()
        self.answer("unanswered")
        with patch.object(L, "write_rows", side_effect=OSError("log unavailable")):
            self.assertEqual(self.go()[0], 3)
        state = self.state()
        self.assertIsNotNone(state["desk"]["retiring"])
        self.assertEqual(self.js.get(self.store).row["state"], "answer")
        writer, retire = L.write_rows, self.js.retire
        def lost_append(path, rows):
            writer(path, rows)
            raise OSError("crash after append")
        def lost_ack(store, base, ask_id):
            self.assertTrue(retire(store, base, ask_id).ok)
            raise self.js.JudgeError("unsure", "crash after retirement")
        with patch.object(J.Desk, "record", side_effect=AssertionError("read replayed")), \
                patch.object(J.Desk, "verify_answer", side_effect=AssertionError("answer replayed")):
            with patch.object(L, "write_rows", lost_append):
                self.assertEqual(self.go()[0], 3)
            with patch.object(self.js, "retire", lost_ack):
                self.assertEqual(self.go()[0], 3)
            self.assertEqual(self.js.get(self.store).row["state"], "idle")
            with self.crash_save(lambda j: j.d["retiring"] is None):
                self.assertEqual(self.go()[0], 3)
            self.assertIsNotNone(self.state()["desk"]["retiring"])
            self.assertEqual(self.go()[0], 0)
            self.assertEqual(self.go()[0], 0)
        rows = [json.loads(line) for line in (self.logs / "ops-judge.jsonl").read_text().splitlines()]
        failed = [r for r in rows if r.get("verdict") == "unanswered"]
        self.assertEqual((len(failed), failed[0]["ask_id"]), (1, state["desk"]["last"]))
        self.assertEqual((self.state()["calls"], self.state()["bugs"], self.state()["owed"]),
                         (state["calls"], state["bugs"], {}))
        self.assertIsNone(self.state()["desk"]["retiring"])

    def test_off_pause_unknown_id_lost_state_and_malformed_history_fail_closed(self):
        for arm, cap in ((False, None), (True, ["0"])):
            self.arm, self.cap = arm, cap
            with patch.object(ops, "gh_lines", side_effect=AssertionError("GitHub while off")), \
                    patch.object(self.js, "get", side_effect=AssertionError("ref while off")):
                self.assertEqual(self.go()[0], 0)
        self.arm, self.cap = True, None
        self.plant(self.js.encode(self.js.new_ask(1, self.issues[1]["id"], iso(T0), self.now)))
        self.assertEqual(self.go()[0], 3)
        self.assertEqual(self.writes, [])
        for bad in ({}, {"calls": ["bad"], "bugs": {}, "owed": {}, "desk": J.desk_ledger()}):
            (self.logs / "ops-judge.json").write_text(json.dumps(bad), encoding="utf-8")
            self.assertEqual(self.go()[0], 3)

    def test_no_start_advances_to_another_target_on_the_next_pass(self):
        shutil.copytree(self.clone, self.root / "projects/other")
        self.reg["repos"]["other"] = {"github": "ex/other", "issues": "logbook"}
        self.bug(2, repo="other")
        self.go()
        self.assertEqual(self.pending()["ask"]["issue"], 1)
        self.answer("no-start")
        self.go()
        self.assertEqual((self.pending()["ask"]["issue"], len(self.state()["calls"])), (2, 1))

    def test_no_start_retirement_keeps_every_hourly_opportunity_and_rotates_all_targets(self):
        for n, key in ((2, "other"), (3, "third")):
            shutil.copytree(self.clone, self.root / ("projects/" + key))
            self.reg["repos"][key] = {"github": "ex/" + key, "issues": "logbook"}
            self.bug(n, repo=key)
        offered = []
        for _hour in range(24):
            self.assertEqual(self.go()[0], 0)
            offered.append(self.pending()["ask"]["issue"])
            self.assertEqual(self.state()["calls"], [self.pending()["call"]], "only the next reservation may be charged")
            self.assertEqual(self.state()["bugs"], {}, "proven no-start is not a read")
            self.answer("no-start")
            self.now += H
        self.assertEqual(offered, [1, 2, 3] * 8)

    def test_no_start_cycles_issues_independently_within_each_target(self):
        shutil.copytree(self.clone, self.root / "projects/other")
        self.reg["repos"]["other"] = {"github": "ex/other", "issues": "logbook"}
        for n, key in ((2, "other"), (3, "other"), (4, "demo")):
            self.bug(n, repo=key)
        offered = []
        for _hour in range(24):
            self.assertEqual(self.go()[0], 0)
            offered.append(self.pending()["ask"]["issue"])
            self.assertEqual(self.state()["calls"], [self.pending()["call"]])
            self.assertEqual(self.state()["bugs"], {}, "no-starts remain eligible and uncharged")
            self.answer("no-start")
            self.now += H
        self.assertEqual(offered, [1, 2, 4, 3] * 6)

    def test_owed_verification_rechecks_disarm_pause_and_generation_before_real_close(self):
        self.commit(T0 + 3 * H, "remove parser", {FILE: "x = 1\n"})
        self.main()
        self.go()
        self.answer("gone", J.path_digest(FILE))
        with patch.object(J.Desk, "before_settle", return_value=False):
            self.assertEqual(self.go()[0], 0)
        owed, verify = self.state()["owed"]["1"], J.Desk.verify_answer
        for mode in ("off", "paused", "new generation"):
            with self.subTest(mode=mode):
                def revoke(j, binding, row):
                    chk = verify(j, binding, row)
                    self.assertEqual(chk.status, "owed")
                    if mode == "off":
                        self.arm = False
                    elif mode == "paused":
                        self.cap = ["0"]
                    else:
                        self.generation = "generation-two"
                    return chk
                with patch.object(J.Desk, "verify_answer", revoke):
                    self.assertEqual(self.go()[0], 0)
                self.assertEqual(self.writes, [], "neither the close nor its comment may pass the revoked authority")
                self.assertEqual(self.state()["owed"]["1"], owed)
                self.arm, self.cap, self.generation = True, None, "generation-one"
        self.assertEqual(self.go()[0], 0)
        self.assertEqual((len(self.closed()), sum(m == "POST" for m, _, _ in self.writes)), (1, 1))

    def test_acceptance_rechecks_time_after_slow_verification(self):
        self.go()
        self.answer("fixed", self.fix)
        verify = J.Desk.verify_answer
        def slow(j, binding, row):
            chk = verify(j, binding, row)
            self.now += self.js.ACCEPT_S
            return chk
        with patch.object(J.Desk, "verify_answer", slow):
            self.assertEqual(self.go()[0], 0)
        self.assertEqual((self.state()["owed"], self.followed(), len(self.state()["calls"])), ({}, {}, 1))

    def test_new_generation_discards_a_started_answer_and_admission_can_tighten_its_time(self):
        self.go()
        self.now += 10
        def admitted(st):
            st["calls"][-1][0] = self.now
            st["desk"]["pending"]["call"][0] = self.now
        self.edit_state(admitted)
        self.answer("fixed", self.fix)
        self.generation = "generation-two"
        self.assertEqual(self.go()[0], 0)
        self.assertEqual((self.state()["owed"], self.followed(), self.state()["calls"]), ({}, {}, [[self.now, "codex"]]))

    def test_revalidation_under_land_lock_rejects_a_symbol_moved_since_intake(self):
        self.commit(T0 + 3 * H, "remove parser", {FILE: "x = 1\n"})
        self.main()
        self.go()
        self.answer("gone", J.path_digest(FILE))
        before = J.Desk.before_settle
        def moved(j, n, issue):
            self.commit(T0 + 4 * H, "move parser", {OTHER: "def split_row(x): return x\n"})
            self.main()
            return before(j, n, issue)
        with patch.object(J.Desk, "before_settle", moved):
            self.assertEqual(self.go()[0], 0)
        self.assertEqual((self.closed(), self.state()["owed"]), ([], {}))

    def test_incomplete_open_list_at_quota_never_prunes_and_week_boundary_is_rolling(self):
        self.go()
        self.answer()
        self.go()
        self.cap = ["1"]
        lines = ops.gh_lines
        def partial(path, **kw):
            if "?state=open" not in path:
                return lines(path, **kw)
            def rows():
                yield dict(self.issues[1], number=2)
                raise ops.Refused("a later page did not read")
            return rows()
        with patch.object(ops, "gh_lines", partial):
            self.assertEqual(self.go()[0], 3)
        self.assertIn("1", self.state()["bugs"])
        self.cap = ["7"]
        self.edit_state(lambda s: s.update(bugs={}, calls=[[self.now - J.WEEK + 1 + d * J.DAY, "antigravity"] for d in range(7)]))
        self.go()
        self.assertIsNone(self.pending())
        self.now += 1
        self.go()
        self.assertIsNotNone(self.pending())

    def test_clock_disagreement_preserves_an_unpublished_pending_record(self):
        with patch.object(self.js, "offer", side_effect=OSError("killed")):
            self.go()
        p, before = self.pending(), self.state()["calls"]
        self.now -= self.js.SKEW_S + 1
        self.assertEqual(self.go()[0], 3)
        self.assertEqual((self.pending(), self.state()["calls"]), (p, before))

    def test_owed_edit_clears_delay_before_rechecking_and_tried_fixed_reopen_is_free(self):
        self.go()
        self.answer("fixed", self.fix)
        before = J.Desk.before_settle
        def changed(j, n, issue):
            self.issues[1]["labels"].append({"name": ops.AUTO})
            self.issues[1]["updated_at"] = iso(self.now + 1)
            return before(j, n, issue)
        with patch.object(J.Desk, "before_settle", changed):
            self.go()
        self.assertEqual((self.state()["owed"], self.state()["bugs"], self.followed()), ({}, {}, {}))
        self.issues[1]["labels"] = [{"name": "bug"}]
        self.go()
        self.answer("fixed", self.fix)
        self.go()
        bugs = self.followed()
        self.land(bugs, self.now)
        self.runs = [{"id": 5, "run_number": 5, "run_attempt": 1, "event": "schedule", "head_branch": "main", "status": "completed",
                      "conclusion": "success", "head_sha": "main", "created_at": iso(T0 + 3 * H), "html_url": "https://ci/run/5"}]
        self.land(bugs, self.now + H)
        self.assertEqual(len(self.closed()), 1)
        (self.logs / "ops-land.json").write_text(json.dumps({"bugs": bugs}), encoding="utf-8")
        self.now += 2 * H
        self.issues[1].update(state="open", updated_at=iso(self.now))
        self.events[1] = [{"event": "reopened", "created_at": iso(self.now)}]
        self.commit(self.now + 1, "change after the reopen", {FILE: "def split_row(x): return list(x)\n"})
        self.main()
        self.now += 2
        self.go()
        self.assertIsNotNone(self.pending(), "a fixed bug reopened before the next listing must be read again")


    # ---- S41: the desk's live check. The desk's end runs here on pipes, in a thread; the last cases start a stand-in ssh

    @contextlib.contextmanager
    def desk(self, home="desk"):
        """One question offered under a switch file, and a channel to this very desk in ssh's place."""
        cfg, popen = self.root / "cfg", subprocess.Popen
        self.switch = cfg / "lighthouse/ops-arm.json"
        self.switch.parent.mkdir(parents=True, exist_ok=True)
        self.switch.write_text('{"armed": true, "at": "2026-12-01T00:00:00Z", "by": "ops arm"}\n')
        self.role, self.peers, self.cut, self.sent = (0, None), ["desk:desk-alias"], None, []
        env = self.clean_env()
        env.pop(J.READER_ENV, None)

        def channel(argv, **kw):
            if argv[-1] not in (J.CHECK_CMD, "--check-read"):
                return popen(argv, **kw)
            self.sent.append((argv, kw["env"]))
            (r1, w1), (r2, w2) = os.pipe(), os.pipe()

            def end():
                J.check_read(ops.OPS, self.js, r1, w2)
                os.close(r1)
                os.close(w2)
            t = threading.Thread(target=end)
            t.start()
            self.addCleanup(t.join)
            return SimpleNamespace(stdin=os.fdopen(w1, "wb", 0), stdout=os.fdopen(r2, "rb", 0), kill=lambda: None, wait=lambda timeout: 0)
        with patch.dict(os.environ, env, clear=True), patch.object(ops.common, "CONFIG", cfg), patch.object(ops, "ops_host", lambda: self.role), \
                patch.object(ops.common, "role_home", lambda *_: (home, "roles.desk", None if home else "the role is closed")), \
                patch.object(ops.common, "host_name", lambda: "desk"), patch.object(L, "owner_only", lambda *_: None), \
                patch.object(L, "ADMIT_S", 4), patch.object(subprocess, "Popen", channel):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(J.exchange(ops.OPS, self.js, self.store, lambda: J.desk_authority(ops.OPS)), 0)
            self.ask = self.pending()["ask"]
            yield self.pending()["binding"]["digest"]

    def flip(self, off=False, **kw):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return L.switch(ops.OPS, SimpleNamespace(off=off, check=False), "ops arm", self.switch, lambda: L.armed(ops.OPS), "", "on", "off",
                            lock=L.arm_lock(ops.OPS, 6), **kw)

    def word(self, digest=None, provider="codex", **ask):
        """The desk's word, or `!` and why the reader was refused."""
        try:
            with J.admission(ops.OPS, self.js, dict(self.ask, **ask), provider if digest else None, digest) as look:
                return look.word
        except ops.Refused as e:
            return "!" + str(e).replace("the desk refused: ", "")

    def test_the_desk_admits_one_start_from_its_own_files_alone(self):
        with self.desk() as digest, patch.object(ops, "gh_json", side_effect=AssertionError("GitHub")), \
                patch.object(ops, "gh_lines", side_effect=AssertionError("GitHub")):
            shutil.rmtree(self.bare)   # no working ref either
            before = (self.logs / "ops-judge.json").read_bytes()
            look = J.preflight(ops.OPS, self.js, self.ask)
            self.assertEqual((look.word, look.main_sha, look.providers, look.offset),
                             ("ok", self.git("rev-parse", "HEAD"), ["codex", "antigravity"], 0))
            self.assertRaises(ops.Refused, look.launch)   # a preflight allows no start
            with J.admission(ops.OPS, self.js, self.ask, "codex", digest) as look:
                with L.arm_lock(ops.OPS, 0) as free:
                    self.assertFalse(free, "the switch stands still between the desk's word and the start")
                look.launch()
                with L.arm_lock(ops.OPS, 1) as free:
                    self.assertTrue(free, "the acknowledged start still held the switch")
                self.assertRaises(ops.Refused, look.launch)
            with J.admission(ops.OPS, self.js, self.ask, "codex", digest) as look:
                pass
            self.assertRaises(ops.Refused, look.launch)
            self.assertEqual((self.logs / "ops-judge.json").read_bytes(), before)

    def test_switch_and_cap_states_stop_a_read_with_no_github_call(self):
        with self.desk() as digest, patch.object(ops, "gh_json", side_effect=AssertionError("GitHub")), \
                patch.object(ops, "gh_lines", side_effect=AssertionError("GitHub")):
            armed = self.switch.read_bytes()
            for raw, want in ((None, "off"), (b'{"armed": false}', "off"), (b"\xff\xfe", "!arm"), (b'{"armed": 1}', "!arm"), (b"[]", "!arm"),
                              (b'{"armed": true, "generation": "x"}', "!arm"), ("gone", "!arm"), (armed, "ok")):
                with self.subTest(raw=raw):
                    self.switch.unlink(missing_ok=True)
                    if raw == "gone":
                        self.switch.symlink_to(self.root / "nowhere")
                    elif raw is not None:
                        self.switch.write_bytes(raw)
                    self.assertEqual((self.word(), self.word(digest)), (want, want))
            for key, want in ((J.CAP_KEY, "!cap"), ("helm/logbook-repo", "!logbook"), ("live/" + J.CAP_KEY, "!cap")):
                link = ops.common.CONFIG / key
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(self.root / "nowhere")
                self.assertEqual(self.word(digest), want, "a link whose target moved is no absent key")
                link.unlink()
            link.write_bytes(b"\xff0")   # the live cap, the loop's last key
            self.assertEqual((self.word(), self.word(digest)), ("!cap", "!cap"), "a pause that does not read is no base cap")
            link.unlink()
            for cap, want in ((["0"], "paused"), (["x"], "!cap"), (["7"], "ok"), (None, "ok")):
                self.cap = cap
                self.assertEqual(self.word(digest), want, cap)
            self.edit_state(lambda s: s["calls"].append([self.now, "antigravity"]))
            self.cap = ["7"]
            self.assertEqual(self.word(digest), "full", "a smaller cap leaves the reserved read no room")
            self.cap = None
            self.edit_state(lambda s: s["calls"].extend([[self.now, "codex"]] * J.CODEX_DAY))
            self.assertEqual((self.word(digest), self.word(digest, "antigravity"), J.preflight(ops.OPS, self.js, self.ask).providers),
                             ("!provider", "ok", ["antigravity"]))

    def test_the_weeks_cap_and_an_antigravity_reservation_bound_a_start(self):
        with self.desk() as digest:
            state = (self.logs / "ops-judge.json").read_text()
            self.cap = ["7"]
            self.edit_state(lambda s: s["calls"].extend([[self.now - 48 * H, "antigravity"]] * 7))
            self.assertEqual(self.word(digest), "full", "the week's calls fill the cap with none of them today")
            self.cap = None
            (self.logs / "ops-judge.json").write_text(state)

            def antigravity(s):
                call = s["desk"]["pending"]["call"]
                s["calls"].remove(call)
                s["desk"]["pending"]["call"] = [call[0], "antigravity"]
                s["calls"].append([call[0], "antigravity"])
            self.edit_state(antigravity)
            self.assertEqual((self.word(digest), self.word(digest, "antigravity"), J.preflight(ops.OPS, self.js, self.ask).providers),
                             ("!provider", "ok", ["antigravity"]))

    def test_a_question_that_is_not_the_desks_standing_one_starts_nothing(self):
        with self.desk() as digest:
            for ask, want in (({"id": "0" * 32}, "!unknown"), ({"issue": 2}, "!ask"), ({"github_id": 5}, "!ask"), ({"at": self.ask["at"] + 1}, "!ask")):
                self.assertEqual(self.word(digest, **ask), want)
            self.assertEqual(self.word("0" * 64), "!digest")
            self.now += self.js.START_S - 1
            self.assertEqual(self.word(digest), "expired", "a start allowed now could come after minute 40")
            self.now -= self.js.START_S + self.js.SKEW_S
            self.assertEqual(self.word(digest), "!clock")
            self.now += self.js.SKEW_S + 1
            state = (self.logs / "ops-judge.json").read_text()
            self.edit_state(lambda s: s.update(log="ex/other"))
            self.assertEqual(self.word(digest), "!logbook")
            (self.logs / "ops-judge.json").write_text(state[:-9])
            self.assertEqual(self.word(digest), "!ledger")
            (self.logs / "ops-judge.json").write_text(state)
            self.role = (3, "this host is a standby")
            self.assertEqual((self.word(), self.word(digest)), ("!role", "!role"))
            self.assertRaises(ops.Refused, J.desk_authority, ops.OPS)

    def test_off_waits_for_a_start_in_flight_and_a_new_arming_ends_the_question(self):
        with self.desk() as digest:
            took = self.js.take(self.store, self.ask)
            with J.admission(ops.OPS, self.js, self.ask, "codex", digest) as look:
                t = threading.Thread(target=self.flip, args=(True,))
                t.start()
                t.join(0.3)
                self.assertTrue(t.is_alive(), "off returned with a start still to come")
                self.assertEqual(J.preflight(ops.OPS, self.js, self.ask).word, "off", "off waits before it is written")
                look.launch()
                t.join(5)
            self.assertFalse(t.is_alive() or L.armed(ops.OPS)[0])
            self.assertEqual(self.word(digest, "antigravity"), "off", "a fallback after off")
            self.assertEqual(self.flip(generation="a" * 32), 0)
            self.assertEqual((L.arm_generation(ops.OPS), self.word(), self.word(digest)), ("a" * 32, "changed", "changed"))
            self.flip(generation="b" * 32)
            self.assertEqual(L.arm_generation(ops.OPS), "a" * 32, "arming what is armed is no new arming")
            self.assertTrue(self.js.answer(self.store, took.row, "fixed", "codex", self.fix).ok)
            charged = self.pending()["call"]
            with contextlib.redirect_stdout(io.StringIO()):
                J.exchange(ops.OPS, self.js, self.store, lambda: J.desk_authority(ops.OPS))
            self.assertEqual((self.state()["owed"], self.followed()), ({}, {}))
            self.assertIn(charged, self.state()["calls"])

    def test_off_never_waits_past_a_dead_start_and_arming_needs_the_lock(self):
        with self.desk() as digest:
            with J.admission(ops.OPS, self.js, self.ask, "codex", digest) as look:
                look.p.stdin.close()   # the channel is cut with no word of a start
            began = time.monotonic()
            self.assertEqual(self.flip(off=True), 0)
            self.assertTrue(0.5 < time.monotonic() - began < 6, "the switch is held for the start's whole time, and no longer")
            self.flip(generation="d" * 32)
            self.edit_state(lambda s: s["desk"]["pending"].update(generation="d" * 32))
            with J.admission(ops.OPS, self.js, self.ask, "codex", digest) as look:
                look.p.stdin.close()
            t, words = threading.Thread(target=self.flip, args=(True,)), []
            t.start()
            t.join(0.2)
            while t.is_alive():   # starts asked for all through the wait, which could take the lock ahead of it
                words.append(self.word(digest))
            self.assertEqual(set(words) - {"off", "!the desk did not answer in 4 s"}, set())
            # the last start asked for above may still hold it on a slow host
            with L.arm_lock(ops.OPS, 6) as held, patch.object(L, "arm_lock", lambda o, _wait, had=L.arm_lock: had(o, 0.1)):
                self.assertTrue(held)
                self.assertEqual((self.flip(generation="c" * 32), L.armed(ops.OPS)[0]), (2, False))
                self.assertEqual(self.flip(off=True), 0)

    def test_a_late_or_wrong_answer_is_no_grant(self):
        with self.desk() as digest:
            with J.admission(ops.OPS, self.js, self.ask, "codex", digest) as look:
                self.now += 5   # the wall clock alone: this Mac slept
                self.assertRaises(ops.Refused, look.launch)
            with J.admission(ops.OPS, self.js, self.ask, "codex", digest) as look:
                select.select([], [], [], 4.2)
                self.assertRaises(ops.Refused, look.launch)
            line = J._line
            for change, why in (({"challenge": "0" * 32}, "does not read"), ({"extra": 1}, "does not read"), ({"word": "yes"}, "does not read"),
                                ({"providers": []}, "does not read"), ({"desk": "other"}, "another host"), ({"at": self.now - 31}, "31 s apart")):
                with self.subTest(change=change), patch.object(J, "_line", lambda r: line(dict(r, **change) if "word" in r else r)), \
                        patch.object(J, "_frame", lambda fd, end: json.loads(os.read(fd, 2048) or b"null") if select.select([fd], [], [], 2)[0] else None):
                    self.assertIn(why, self.word(digest))
            with patch.dict(os.environ, {"CLAUDECODE": "1"}):
                self.assertIn("session", self.word(digest))
            for session, want in (({"CLAUDECODE": "1"}, (3, b"")), ({}, (0, b"{"))):   # the desk's end, on one good request
                (r1, w1), (r2, w2) = os.pipe(), os.pipe()
                os.write(w1, J._line({"v": 1, "challenge": "0" * 32, "id": self.ask["id"], "issue": 1, "github_id": self.ask["github_id"],
                                      "ask": J.ask_digest(self.js, self.ask)}))
                with patch.dict(os.environ, session), contextlib.redirect_stderr(io.StringIO()):
                    code = J.check_read(ops.OPS, self.js, r1, w2)
                os.close(w2)
                self.assertEqual((code, os.read(r2, 1)), want)
                for fd in (r1, w1, r2):
                    os.close(fd)

    def test_the_road_is_the_roles_host_by_a_node_or_peer_alias(self):
        with self.desk() as digest, patch.object(ops.common, "host_name", lambda: "reader"), \
                patch.object(ops.common, "config_read", lambda k: (self.peers, None) if k == "wharf-runs/ssh" else common_read(k) if "nodes/" in k else self.config(k)), \
                patch.object(ops.common, "overlay_installed", lambda: False), patch.dict(os.environ, {"LIGHTHOUSE_DESK": "1"}):
            home, argv = J.desk_road(ops.OPS)
            self.assertEqual((home, argv[0], argv[-3:]), ("desk", "ssh", ["--", "desk-alias", J.CHECK_CMD]))
            self.assertLessEqual({"BatchMode=yes", "StrictHostKeyChecking=yes"}, set(argv))
            self.assertIn("another host", self.word(digest), "the alias led to a host that is not the desk")
            self.assertNotIn("LIGHTHOUSE_DESK", self.sent[-1][1])
            node = ops.common.CONFIG / "wharf-runs/nodes/yard"
            node.mkdir(parents=True)
            (node / "ssh").write_text("node-alias\n")
            with patch.object(ops.common, "role_home", lambda *_: ("yard-agent", "roles.desk", None)):
                self.assertEqual(J.desk_road(ops.OPS)[1][-2], "node-alias")
            self.peers = []
            self.assertIn("no ssh alias", self.word(digest))
            with patch.object(ops.common, "role_home", lambda *_: (None, "roles.desk", "the role is closed")):
                self.assertIn("the role is closed", self.word(digest))

    def test_the_fixed_command_over_a_stand_in_ssh_and_a_channel_that_hangs(self):
        root, log = self.root / "far", self.root / "ssh.log"
        far = root / "modules/lighthouse/bin/ops"
        far.parent.mkdir(parents=True)
        far.write_text("#!/bin/sh\nread -r line\nprintf '%%s\\n' \"$*\" \"$line\" \"desk=${LIGHTHOUSE_DESK:-none}\" > '%s'\nexec sleep 30\n" % log)
        far.chmod(0o755)
        (self.root / "farcfg").mkdir()
        (self.root / "farcfg/home").write_text("%s\n" % root)
        ssh = self.root / "ssh"
        ssh.write_text("#!/bin/sh\nwhile [ \"$1\" != -- ]; do shift; done\nshift 2\nexport REGATTA_CONFIG='%s'\nexec sh -c \"$*\"\n" % (self.root / "farcfg"))
        ssh.chmod(0o755)
        popen = subprocess.Popen
        with self.desk() as digest, patch.object(subprocess, "Popen", popen), patch.dict(os.environ, {"LIGHTHOUSE_DESK": "1"}), \
                patch.object(J, "desk_road", lambda o: ("desk", [str(ssh), "-T", "--", "desk-alias", J.CHECK_CMD])):
            began = time.monotonic()
            self.assertIn("did not answer in 4 s", self.word(digest))
            self.assertLess(time.monotonic() - began, 10)
        verb, line, desk = log.read_text().splitlines()
        self.assertEqual((verb, desk), ("judge --check-read", "desk=none"))
        self.assertEqual(set(json.loads(line)), {"v", "challenge", "id", "issue", "github_id", "ask", "provider", "digest"})


    # ---- S42: the Mac reader pass over the real S38 bare store, S39 reconstruction, S41 live admission and real J.turn

    def mac_store(self, name="mac-a", clock=None):
        st = self.js.open_store(self.dq, clock=clock or (lambda: self.now))
        st.clone = self.root / ("reader-clone-" + name) / "clone.git"
        return st

    def mac_ops(self, name="mac-a"):
        logs = self.root / ("reader-logs-" + name)
        base_common = ops.common

        class _MacCommon:
            def __getattr__(self, item):
                return logs if item == "LOG_DIR" else getattr(base_common, item)

        class _MacOps:
            def __getattr__(self, item):
                if item == "common":
                    return _MacCommon()
                if item == "gh_write":
                    raise AssertionError("Mac reader must never write to the logbook")
                return getattr(ops.OPS, item)

        return _MacOps(), logs

    def make_council(self, handlers=None, gate_why=None, events=None):
        """Stand-in council exercising real J.turn: checks arm_gates, box prep, COUNCIL_SLOT_WAIT=0, read_only and drop_boxes."""
        handlers = dict(handlers or {})
        events = events if events is not None else []
        stop = {"sig": None}
        calls, seen_env, dropped = [], [], []

        def fresh_root(_out):
            self._box_seq = getattr(self, "_box_seq", 0) + 1
            top = self.root / ("mac-box-%d" % self._box_seq)
            top.mkdir(parents=True, exist_ok=True)
            return str(top)

        def run_arm(provider):
            def _run(rec, row, prompt, d, box, timeout, *args, **kw):
                events.append("run_" + provider)
                calls.append(provider)
                seen_env.append((provider, os.environ.get("COUNCIL_SLOT_WAIT"), os.environ.get("LIGHTHOUSE_DESK"),
                                 os.environ.get(J.READER_ENV), kw.get("read_only"), timeout))
                fn = handlers.get(provider)
                if callable(fn):
                    return fn(rec, d, stop)
                if isinstance(fn, dict):
                    return dict(rec, **fn)
                return dict(rec, state="ok", text=fn or ("VERDICT: fixed " + self.fix), raw={"state": "completed"})
            return _run

        def gates(row, rec, sources, approved, home, commit, cfg):
            events.append("arm_gates:" + row["provider"])
            why = gate_why(row["provider"]) if callable(gate_why) else gate_why
            return why, "arm-user"

        c = SimpleNamespace(
            STOP=stop, STOP_SIGNALS=(), stop_signals=lambda: None,
            fence=SimpleNamespace(available=lambda: True, leave_names=fence.leave_names),
            judge_home=lambda home: (home, "demo"),
            arm_gates=gates,
            fence_root=fresh_root,
            run_uuid=lambda: "u1",
            run_codex=run_arm("codex"),
            run_agy=run_arm("antigravity"),
            drop_boxes=lambda run, phase: dropped.append((run, phase)),
        )
        return c, calls, seen_env, dropped

    def clean_env(self, **extra):
        drop = {*J.SESSION, *J.SESSION_ENV, *J.UNATTENDED_ENV, "LIGHTHOUSE_DESK",
                "AUTOFINISH_CALLER_UNATTENDED", "DISPATCH_WIP_UNATTENDED", "CLAUDE_CODE_SESSION_ATTENDED",
                *getattr(ops.common, "AGENT_MARKS", ()),
                *(k for _, k in getattr(ops.common, "SESSION_CALLER_IDS", ()))}
        env = {k: v for k, v in os.environ.items() if k not in drop}
        env[J.READER_ENV] = "1"
        env.update(extra)
        return env

    def mac_go(self, c, store=None, name="mac-a", env_extra=None, platform="darwin", trace=None):
        mac_o, mac_logs = self.mac_ops(name)
        st = store or self.mac_store(name)
        out = io.StringIO()
        real_admit = J.admission

        @contextlib.contextmanager
        def traced_admit(o, js, ask, provider=None, digest=None):
            if trace is not None and provider:
                trace.append("admit:" + provider)
            with real_admit(o, js, ask, provider, digest) as look:
                if trace is not None and provider:
                    orig_launch = look.launch

                    def traced_launch():
                        trace.append("launch:" + provider)
                        return orig_launch()

                    look.launch = traced_launch
                yield look

        gate_mod = SimpleNamespace(resolve=lambda site: {"provider": site.rsplit(".", 1)[1], "model": "m"})
        with patch.dict(os.environ, self.clean_env(**(env_extra or {})), clear=True), \
                patch.object(sys, "platform", platform), \
                patch.object(J, "turn", REAL_TURN), \
                patch.object(J, "council", lambda o: c if c is not None else (_ for _ in ()).throw(ops.Refused("no seatbelt"))), \
                patch.object(J, "admission", traced_admit), \
                patch.object(ops, "gate_module", lambda: gate_mod), \
                patch.object(ops, "gh_write", side_effect=AssertionError("logbook write on Mac")), \
                patch.object(L, "follow", side_effect=AssertionError("follow on Mac")), \
                patch.object(J, "settle", side_effect=AssertionError("settle on Mac")), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = J.run_read(mac_o, self.js, st)
        self.assertFalse((mac_logs / "ops-judge.json").exists(), "Mac must never write ops-judge.json")
        self.assertFalse((mac_logs / "ops-judge.jsonl").exists(), "Mac must never write ops-judge.jsonl")
        self.assertEqual(self.writes, [], "Mac must never write to logbook")
        return code, out.getvalue(), mac_logs

    def assert_given_back(self):
        """The take was answered `no-start`, so the desk's next pass drops its charge instead of waiting for ACCEPT_S."""
        row = self.js.get(self.store).row
        self.assertEqual((row["state"], row["outcome"], row.get("provider")), ("answer", "no-start", None))

    def test_mac_reads_offered_bug_hands_answer_to_desk_with_no_local_state_or_logbook_writes(self):
        events = []
        c, calls, seen_env, dropped = self.make_council(events=events)
        with self.desk():
            code, out, _ = self.mac_go(c, trace=events)
            self.assertEqual((code, calls), (0, ["codex"]), out)
            self.assertEqual(events, ["arm_gates:codex", "admit:codex", "launch:codex", "run_codex"])
            self.assertEqual(seen_env, [("codex", "0", None, None, True, J.TURN_S)])
            self.assertEqual(len(dropped), 1)
            row = self.js.get(self.store).row
            self.assertEqual((row["state"], row["outcome"], row["provider"], row["evidence"]),
                             ("answer", "fixed", "codex", self.fix))
            blob = json.dumps(row)
            for forbidden in (FILE, "split_row", "parse", "demo", LOG):
                self.assertNotIn(forbidden, blob)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(J.exchange(ops.OPS, self.js, self.store, lambda: J.desk_authority(ops.OPS)), 0)
            self.assertEqual((len(self.followed()), len(self.state()["calls"])), (1, 1))
        # When Codex day cap is full, preflight restricts providers to antigravity; `gone` posts path_digest only
        self.now += J.WEEK + H
        self.plant(self.js.encode({"v": 1, "state": "idle", "last": None}))
        self.edit_state(lambda s: s.update(desk=J.desk_ledger(), calls=[[self.now, "codex"]] * J.CODEX_DAY, bugs={}, owed={}))
        (self.logs / "ops-land.json").unlink(missing_ok=True)
        with self.desk():
            c_g, calls_g, _, _ = self.make_council(handlers={"antigravity": "VERDICT: gone " + FILE})
            code, out, _ = self.mac_go(c_g)
            self.assertEqual((code, calls_g), (0, ["antigravity"]), out)
            row = self.js.get(self.store).row
            self.assertEqual((row["state"], row["outcome"], row["provider"], row["evidence"]),
                             ("answer", "gone", "antigravity", J.path_digest(FILE)))
            self.assertNotIn(FILE, json.dumps(row))

    def test_two_macs_race_only_one_runs_and_one_call_counts(self):
        with self.desk():
            barrier = threading.Barrier(2)
            real_take = self.js.take

            def racing_take(store, ask):
                barrier.wait(timeout=10)
                return real_take(store, ask)

            c_a, calls_a, _, _ = self.make_council()
            c_b, calls_b, _, _ = self.make_council()
            st_a, st_b = self.mac_store("race-a"), self.mac_store("race-b")
            mac_a, logs_a = self.mac_ops("race-a")
            mac_b, logs_b = self.mac_ops("race-b")
            by_logs = {logs_a: c_a, logs_b: c_b}
            tls = threading.local()

            class _ThreadStream:
                def __init__(self, fallback):
                    self.fallback = fallback

                def write(self, s):
                    buf = getattr(tls, "buf", None)
                    return (buf if buf is not None else self.fallback).write(s)

                def flush(self):
                    buf = getattr(tls, "buf", None)
                    (buf if buf is not None else self.fallback).flush()

            results = []

            def worker(mac_o, mac_logs, st, name):
                tls.buf = io.StringIO()
                code = J.run_read(mac_o, self.js, st)
                results.append((name, code, tls.buf.getvalue(), mac_logs))

            gate_mod = SimpleNamespace(resolve=lambda site: {"provider": site.rsplit(".", 1)[1], "model": "m"})
            with patch.dict(os.environ, self.clean_env(), clear=True), \
                    patch.object(sys, "platform", "darwin"), \
                    patch.object(J, "turn", REAL_TURN), \
                    patch.object(J, "council", lambda o: by_logs[o.common.LOG_DIR]), \
                    patch.object(self.js, "take", racing_take), \
                    patch.object(ops, "gate_module", lambda: gate_mod), \
                    patch.object(ops, "gh_write", side_effect=AssertionError("logbook write")), \
                    contextlib.redirect_stdout(_ThreadStream(sys.stdout)), \
                    contextlib.redirect_stderr(_ThreadStream(sys.stderr)):
                t1 = threading.Thread(target=worker, args=(mac_a, logs_a, st_a, "race-a"))
                t2 = threading.Thread(target=worker, args=(mac_b, logs_b, st_b, "race-b"))
                t1.start()
                t2.start()
                t1.join(30)
                t2.join(30)
            self.assertFalse(t1.is_alive() or t2.is_alive(), "race workers did not finish")
            self.assertEqual([r[1] for r in results], [0, 0], results)
            self.assertEqual(len(calls_a) + len(calls_b), 1, "exactly one Mac may run a vendor turn")
            self.assertTrue(any("lost" in r[2] for r in results), results)
            for _, _, _, ml in results:
                self.assertFalse((ml / "ops-judge.json").exists())
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(J.exchange(ops.OPS, self.js, self.store, lambda: J.desk_authority(ops.OPS)), 0)
            self.assertEqual((len(self.followed()), len(self.state()["calls"])), (1, 1))

    def test_refusal_falls_back_with_fresh_admission_and_full_slot_then_off_starts_nothing(self):
        # 1. Codex pre-start refusal (full slot under COUNCIL_SLOT_WAIT=0) falls back to antigravity with fresh admission
        events = []
        c, calls, seen_env, _ = self.make_council(
            handlers={"codex": {"state": "refused", "why": "slot full (waited 0.0 s)"},
                      "antigravity": "VERDICT: fixed " + self.fix},
            events=events)
        with self.desk():
            code, out, _ = self.mac_go(c, trace=events)
            self.assertEqual((code, calls), (0, ["codex", "antigravity"]), out)
            self.assertEqual(events, ["arm_gates:codex", "admit:codex", "launch:codex", "run_codex",
                                      "arm_gates:antigravity", "admit:antigravity", "launch:antigravity", "run_antigravity"])
            self.assertEqual(seen_env[0][1], "0")
            row = self.js.get(self.store).row
            self.assertEqual((row["state"], row["outcome"], row["provider"], row["evidence"]),
                             ("answer", "fixed", "antigravity", self.fix))

        # 2. Full slot on codex followed by desk off starts nothing on fallback
        self.now += J.WEEK + H
        self.plant(self.js.encode({"v": 1, "state": "idle", "last": None}))
        self.edit_state(lambda s: s.update(desk=J.desk_ledger(), calls=[], bugs={}, owed={}))
        with self.desk():
            def full_then_off(rec, d, stop):
                self.assertEqual(self.flip(off=True), 0)
                return dict(rec, state="refused", why="slot full (waited 0.0 s)")
            c2, calls2, _, _ = self.make_council(handlers={"codex": full_then_off})
            code, out, _ = self.mac_go(c2)
            self.assertEqual((code, calls2), (0, ["codex"]), out)
            self.assertIn("off", out)
            self.assert_given_back()

        # 3. Started failure on codex does NOT fall back to antigravity, posts unanswered and exits 3
        self.now += J.WEEK + H
        self.plant(self.js.encode({"v": 1, "state": "idle", "last": None}))
        self.edit_state(lambda s: s.update(desk=J.desk_ledger(), calls=[], bugs={}, owed={}))
        with self.desk():
            c3, calls3, _, _ = self.make_council(
                handlers={"codex": {"state": "failed", "why": "codex exited 1", "raw": {"state": "failed"}}})
            code, out, _ = self.mac_go(c3)
            self.assertEqual((code, calls3), (3, ["codex"]), out)
            row = self.js.get(self.store).row
            self.assertEqual((row["state"], row["outcome"], row["provider"]), ("answer", "unanswered", "codex"))

    def test_caller_platform_wall_lock_and_desk_env_guards(self):
        c, calls, _, _ = self.make_council()
        with self.desk():
            for bad_env in ({"CLAUDECODE": "1"}, {"CLAUDE_UNATTENDED": "1"}, {"CODEX_THREAD_ID": "t1"},
                            {"REGATTA_UNATTENDED": "1"}, {"LIGHTHOUSE_DESK": "1"}, {J.READER_ENV: ""}):
                with self.subTest(env=bad_env), patch.object(self.js, "get", side_effect=AssertionError("ref read")):
                    code, _, _ = self.mac_go(c, env_extra=bad_env)
                    self.assertEqual(code, 2, bad_env)
            with patch.object(self.js, "get", side_effect=AssertionError("ref read")), \
                    patch.object(ops, "gh_json", side_effect=AssertionError("GitHub")):
                self.assertEqual(self.mac_go(c, platform="linux")[0], 3)
                self.assertEqual(self.mac_go(None)[0], 3, "missing council wall fails closed before ref or GitHub")
            mac_o, mac_logs = self.mac_ops("locked")
            mac_logs.mkdir(parents=True, exist_ok=True)
            with open(mac_logs / "judge-read.lock", "a", encoding="utf-8") as held:
                fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
                with patch.object(self.js, "get", side_effect=AssertionError("ref read")):
                    code, out, _ = self.mac_go(c, name="locked")
            self.assertEqual((code, calls), (0, []), out)
            self.assertIn("another pass holds", out)
            # Idle ref exits 0 with no preflight or GitHub call
            self.plant(self.js.encode({"v": 1, "state": "idle", "last": None}))
            with patch.object(J, "preflight", side_effect=AssertionError("preflight on idle")), \
                    patch.object(ops, "gh_json", side_effect=AssertionError("GitHub on idle")):
                self.assertEqual(self.mac_go(c)[0], 0)

    def test_missed_deadlines_and_desk_clock_offset(self):
        c, calls, _, _ = self.make_council()
        with self.desk():
            # 1. Past START_S at preflight: stops cleanly before GitHub
            self.now += self.js.START_S
            with patch.object(ops, "gh_json", side_effect=AssertionError("GitHub after expiry")):
                code, out, _ = self.mac_go(c)
            self.assertEqual((code, calls), (0, []), out)
            self.assertIn("expired", out)
            # 2. Desk clock offset (+20s) applied to store.clock catches expiry even when local clock lags
            self.now -= 15   # desk is at ask.at + START_S - 15 (still ok for preflight, 15s left)
            mac_now = self.now - 20   # Mac clock lags desk by 20s (within SKEW_S=30)
            st_lag = self.mac_store("lag", clock=lambda: mac_now)
            real_take = self.js.take
            seen_clocks = []

            def check_offset_take(store, ask):
                seen_clocks.append(store.clock())
                return real_take(store, ask)

            real_admit = J.admission

            @contextlib.contextmanager
            def skew_preflight(o, js, ask, provider=None, digest=None):
                with real_admit(o, js, ask, provider, digest) as look:
                    look.offset = 20
                    yield look

            with patch.object(self.js, "take", check_offset_take), patch.object(J, "admission", skew_preflight):
                code, out, _ = self.mac_go(c, store=st_lag)
            self.assertEqual((code, seen_clocks), (0, [self.now]), out)
            self.assertEqual(st_lag.clock(), mac_now, "store.clock restored after pass")

        # 3. Take lands late (past START_S after take) stops before vendor
        self.now += J.WEEK + H
        self.plant(self.js.encode({"v": 1, "state": "idle", "last": None}))
        self.edit_state(lambda s: s.update(desk=J.desk_ledger(), calls=[], bugs={}, owed={}))
        with self.desk():
            c2, calls2, _, _ = self.make_council()
            real_take = self.js.take

            def late_take(store, ask):
                res = real_take(store, ask)
                self.now += self.js.START_S + 1
                return res

            with patch.object(self.js, "take", late_take):
                code, out, _ = self.mac_go(c2)
            self.assertEqual((code, calls2), (0, []), out)
            self.assertIn("expired", out)
            self.assert_given_back()

        # 4. ADMIT_S elapsed before launch() raises Refused -> exit 3, zero vendor calls
        self.now += J.WEEK + H
        self.plant(self.js.encode({"v": 1, "state": "idle", "last": None}))
        self.edit_state(lambda s: s.update(desk=J.desk_ledger(), calls=[], bugs={}, owed={}))
        with self.desk():
            c_late, calls_late, _, dropped_late = self.make_council()
            real_admit = J.admission

            @contextlib.contextmanager
            def expired_grant(o, js, ask, provider=None, digest=None):
                with real_admit(o, js, ask, provider, digest) as look:
                    if provider:
                        self.now += L.ADMIT_S + 1
                    yield look

            with patch.object(J, "admission", expired_grant):
                code, out, _ = self.mac_go(c_late)
            self.assertEqual((code, calls_late, len(dropped_late)), (3, [], 1), out)
            self.assert_given_back()

        # 5. Turn finishes past POST_S -> answer returns expired cleanly, ref stays taken
        self.now += J.WEEK + H
        self.plant(self.js.encode({"v": 1, "state": "idle", "last": None}))
        self.edit_state(lambda s: s.update(desk=J.desk_ledger(), calls=[], bugs={}, owed={}))
        with self.desk():
            def slow_turn(rec, d, stop):
                self.now += self.js.POST_S + 10
                return dict(rec, state="ok", text="VERDICT: fixed " + self.fix, raw={"state": "completed"})
            c3, calls3, _, _ = self.make_council(handlers={"codex": slow_turn})
            code, out, _ = self.mac_go(c3)
            self.assertEqual((code, calls3), (0, ["codex"]), out)
            self.assertIn("expired", out)
            self.assertEqual(self.js.get(self.store).row["state"], "taken")

    def test_killed_winner_cannot_be_resumed_and_desk_retires_at_minute_120(self):
        def killed(rec, d, stop):
            raise KeyboardInterrupt("killed mid-turn")

        with self.desk():
            c_kill, calls_kill, _, dropped = self.make_council(handlers={"codex": killed})
            with self.assertRaises(KeyboardInterrupt):
                self.mac_go(c_kill)
            self.assertEqual((calls_kill, len(dropped)), (["codex"], 1))
            self.assertEqual(self.js.get(self.store).row["state"], "taken")
            # Second Mac cannot resume or steal the taken row
            c_b, calls_b, _, _ = self.make_council()
            self.assertEqual(self.mac_go(c_b, name="mac-b")[0], 0)
            self.assertEqual(calls_b, [])
            # Desk waits before minute 120, then retires and keeps the possible-start charge at minute 120
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(J.exchange(ops.OPS, self.js, self.store, lambda: J.desk_authority(ops.OPS)), 0)
            self.assertEqual(self.js.get(self.store).row["state"], "taken")
            self.now += self.js.ACCEPT_S
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(J.exchange(ops.OPS, self.js, self.store, lambda: J.desk_authority(ops.OPS)), 0)
            self.assertEqual((self.js.get(self.store).row["state"], len(self.state()["calls"]), self.state()["owed"]),
                             ("idle", 1, {}), "retired take stays charged and bug keeps weekly delay")

    def test_signals_before_launch_pre_start_and_after_start(self):
        for mode, want_code, want_calls, want_outcome, want_provider in (
            ("before_launch", 0, [], "no-start", None),
            ("codex_refused_then_signal", 0, ["codex"], "no-start", None),
            ("codex_failed_no_raw", 3, ["codex"], "unanswered", "codex"),
            ("codex_with_raw", 3, ["codex"], "unanswered", "codex"),
        ):
            with self.subTest(mode=mode):
                self.now += J.WEEK + H
                self.plant(self.js.encode({"v": 1, "state": "idle", "last": None}))
                self.edit_state(lambda s: s.update(desk=J.desk_ledger(), calls=[], bugs={}, owed={}))
                with self.desk():
                    def on_codex(rec, d, stop, mode=mode):
                        stop["sig"] = 15
                        if mode == "codex_refused_then_signal":
                            return dict(rec, state="refused", why="slot full (waited 0.0 s)")
                        if mode == "codex_with_raw":
                            return dict(rec, state="failed", why="stopped by signal 15", raw={"state": "failed"})
                        return dict(rec, state="failed", why="stopped by signal 15")

                    c, calls, _, _ = self.make_council(handlers={"codex": on_codex})
                    if mode == "before_launch":
                        orig_gates = c.arm_gates

                        def sig_gates(*a):
                            c.STOP["sig"] = 15
                            return orig_gates(*a)

                        c.arm_gates = sig_gates
                    code, out, _ = self.mac_go(c)
                    self.assertEqual((code, calls), (want_code, want_calls), out)
                    row = self.js.get(self.store).row
                    self.assertEqual((row["state"], row["outcome"], row.get("provider")),
                                     ("answer", want_outcome, want_provider))

    def test_changed_prompt_refused_at_admission_with_no_vendor_start(self):
        c, calls, _, dropped = self.make_council()
        with self.desk():
            orig_reconstruct = J.Judge.reconstruct_question

            def tampered(j, ask, main_sha):
                q, why = orig_reconstruct(j, ask, main_sha)
                return q._replace(digest="0" * 64), why

            with patch.object(J.Judge, "reconstruct_question", tampered):
                code, out, _ = self.mac_go(c)
            self.assertEqual((code, calls, len(dropped)), (3, [], 1), out)
            self.assertIn("digest", out)
            self.assert_given_back()

    def test_a_take_that_starts_nothing_is_given_back_and_uncharged(self):
        def reset():
            self.now += J.WEEK + H
            self.plant(self.js.encode({"v": 1, "state": "idle", "last": None}))
            self.edit_state(lambda s: s.update(desk=J.desk_ledger(), calls=[], bugs={}, owed={}))

        # Off at the first admission: exit 0, and the take is given back
        with self.desk():
            c, calls, _, _ = self.make_council()
            gates = c.arm_gates

            def off_at_gates(*a):
                self.assertEqual(self.flip(off=True), 0)
                return gates(*a)

            c.arm_gates = off_at_gates
            code, out, _ = self.mac_go(c)
            self.assertEqual((code, calls), (0, []), out)
            self.assertIn("off", out)
            self.assert_given_back()
        reset()
        with self.desk():
            c, calls, _, _ = self.make_council()
            real_get, real_take, took = self.js.get, self.js.take, []

            def take(store, ask):
                took.append(real_take(store, ask))
                return took[-1]

            def get(store):
                if took:
                    raise self.js.JudgeError("unread", "the confirming read failed")
                return real_get(store)

            with patch.object(self.js, "take", take), patch.object(self.js, "get", get):
                code, out, _ = self.mac_go(c)
            self.assertEqual((code, calls), (3, []), out)
            self.assertIn("the confirming read failed", out)
            self.assert_given_back()
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(J.exchange(ops.OPS, self.js, self.store, lambda: J.desk_authority(ops.OPS)), 0)
            self.assertNotEqual(self.js.get(self.store).row.get("id"), took[0].row["id"], "the desk went on at once")
        reset()
        # An admission's error keeps its own words when the give-back fails too; a clean stop's failed write exits 3
        with self.desk():
            denied = self.js.JudgeError("refused", "push denied")

            @contextlib.contextmanager
            def no_desk(o, js, ask, provider=None, digest=None):
                if provider:
                    raise ops.Refused("the desk did not answer")
                with real_admit(o, js, ask, provider, digest) as look:
                    yield look

            real_admit = J.admission
            c, calls, _, _ = self.make_council()
            with patch.object(J, "admission", no_desk), patch.object(self.js, "answer", side_effect=denied):
                code, out, _ = self.mac_go(c)
            self.assertEqual((code, calls), (3, []), out)
            self.assertIn("the desk did not answer", out)
        reset()
        with self.desk():
            c, calls, _, _ = self.make_council()
            gates = c.arm_gates

            def off_again(*a):
                self.flip(off=True)
                return gates(*a)

            c.arm_gates = off_again
            with patch.object(self.js, "answer", side_effect=denied):
                code, out, _ = self.mac_go(c)
            self.assertEqual((code, calls), (3, []), out)
            self.assertIn("push denied", out)

    def test_known_skip_ineligible_work_and_answer_push_denied_defect_3(self):
        # 1. Known skip / ineligible target leaves ask on ref for another Mac, never lists open bugs, costs no turn
        self.bug(2)
        c, calls, _, _ = self.make_council()
        with self.desk():
            with patch.object(ops, "gh_lines", side_effect=lambda p, **k: (_ for _ in ()).throw(AssertionError("scanned list")) if "?state=open" in p else self.lines(p, **k)), \
                    patch.object(ops.common, "PROJECTS", self.root / "empty-projects"):
                code, out, _ = self.mac_go(c)
            self.assertEqual((code, calls), (0, []), out)
            self.assertEqual(self.js.get(self.store).row["state"], "ask", "ineligible ask left for another Mac")
            # Known skip via file_guard also costs no turn and leaves ask untouched
            with patch.object(J, "file_guard", return_value="vault path"):
                code, out, _ = self.mac_go(c)
            self.assertEqual((code, calls), (0, []), out)
            self.assertEqual(self.js.get(self.store).row["state"], "ask")
            # Torn checkout fails closed with exit 3 and zero vendor turns
            with patch.object(J, "repo_fenced_why", return_value="path does not resolve (ELOOP)"):
                code, out, _ = self.mac_go(c)
            self.assertEqual((code, calls), (3, []), out)
            # Dangling Mac config link fails closed with exit 3 after preflight and with zero GitHub or vendor calls
            mac_cfg = self.root / "mac-bad-cfg"
            bad_link = mac_cfg / "helm/logbook-repo"
            bad_link.parent.mkdir(parents=True, exist_ok=True)
            bad_link.symlink_to(self.root / "missing-target")
            orig_mac_ops = self.mac_ops

            def bad_cfg_ops(name="mac-a"):
                mo, ml = orig_mac_ops(name)
                base_c = mo.common

                class _BadCfgCommon:
                    def __getattr__(self, item):
                        return mac_cfg if item == "CONFIG" else getattr(base_c, item)

                class _BadCfgOps:
                    def __getattr__(self, item):
                        return _BadCfgCommon() if item == "common" else getattr(mo, item)

                return _BadCfgOps(), ml

            with patch.object(self, "mac_ops", bad_cfg_ops), \
                    patch.object(ops, "gh_json", side_effect=AssertionError("GitHub on dangling link")):
                code, out, _ = self.mac_go(c)
            self.assertEqual((code, calls), (3, []), out)
            self.assertIn("helm/logbook-repo", out)
            # Uncertain take stops with exit 3 and zero vendor turns
            with patch.object(self.js, "take", side_effect=self.js.JudgeError("unsure", "lost push")):
                code, out, _ = self.mac_go(c)
            self.assertEqual((code, calls), (3, []), out)

        # 2. Both arms refused pre-start -> no-start push denied MUST exit 3 (defect 3)
        self.now += J.WEEK + H
        self.plant(self.js.encode({"v": 1, "state": "idle", "last": None}))
        self.edit_state(lambda s: s.update(desk=J.desk_ledger(), calls=[], bugs={}, owed={}))
        with self.desk():
            c_ref, calls_ref, _, _ = self.make_council(gate_why="arm fenced")
            with patch.object(self.js, "answer", side_effect=self.js.JudgeError("refused", "push denied")):
                code, out, _ = self.mac_go(c_ref)
            self.assertEqual((code, calls_ref), (3, []), out)
            # Answer push denied after an ok turn also exits 3 and never repeats the turn
            self.plant(self.js.encode(self.ask))
            c_ok, calls_ok, _, _ = self.make_council()
            with patch.object(self.js, "answer", side_effect=self.js.JudgeError("refused", "push denied")):
                code, out, _ = self.mac_go(c_ok)
            self.assertEqual((code, calls_ok), (3, ["codex"]), out)
            # When no-start push succeeds -> exit 0 and desk releases reservation
            self.plant(self.js.encode(self.ask))
            code, out, _ = self.mac_go(c_ref)
            self.assertEqual((code, calls_ref), (0, []), out)
            row = self.js.get(self.store).row
            self.assertEqual((row["state"], row["outcome"], "provider" in row), ("answer", "no-start", False))

    def test_bounded_ref_call_strips_desk_parses_json_and_kills_timeout(self):
        with patch.object(J, "ref_tool", lambda o: None):
            rc, data, err = J.ref_call(ops.OPS, "get")
            self.assertEqual((rc, data), (7, {"no_home": True}), err)
        stub = self.root / "dq-stub.py"
        stub.write_text(
            "import json, os, sys, time\n"
            "if sys.argv[2] == 'hang':\n"
            "    time.sleep(30)\n"
            "print('DeprecationWarning: ignored line')\n"
            "print(json.dumps({'verb': sys.argv[2], 'desk': os.environ.get('LIGHTHOUSE_DESK')}))\n",
            encoding="utf-8")
        with patch.object(J, "ref_tool", lambda o: stub), patch.dict(os.environ, {"LIGHTHOUSE_DESK": "1"}):
            rc, data, err = J.ref_call(ops.OPS, "get")
            self.assertEqual((rc, data), (0, {"verb": "get", "desk": None}), err)
            with patch.object(J, "REF_TIMEOUT", 0.3):
                began = time.monotonic()
                rc, data, err = J.ref_call(ops.OPS, "hang")
                self.assertEqual(rc, 6, err)
                self.assertLess(time.monotonic() - began, 5)


    # ---- S43: full CLI wiring, ops arm lock/generation, bootstrap, --reset, mixed versions, Mac desk and S37's five cases

    @contextlib.contextmanager
    def s43_env(self):
        cfg = self.root / "s43-cfg"
        cfg.mkdir(parents=True, exist_ok=True)
        qcfg = cfg / "wharf-runs/queue-repo"
        qcfg.parent.mkdir(parents=True, exist_ok=True)
        qcfg.write_text("%s\n" % self.bare, encoding="utf-8")
        (cfg / "wharf-runs/host").write_text("%s\n" % ops.common.host_name(), encoding="utf-8")
        switch = cfg / "lighthouse/ops-arm.json"
        switch.parent.mkdir(parents=True, exist_ok=True)
        (cfg / "lighthouse/ops-host").write_text("%s\n" % ops.common.host_name(), encoding="utf-8")
        state = {"queue_on": True, "desk_role": (0, None)}
        base_config = self.config
        self.now = int(time.time())

        def cfg_fn(key):
            if key == "wharf-runs/queue-repo":
                return ([str(self.bare)], None) if state["queue_on"] else (None, None)
            return base_config(key)

        def arm_desk(off=False):
            out = io.StringIO()
            env = self.clean_env()
            env.pop(J.READER_ENV, None)
            with patch.dict(os.environ, env, clear=True), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                return L.cmd_arm(ops.OPS, SimpleNamespace(off=off, check=False)), out.getvalue()

        def run_cmd(flag_ns, env_extra=None):
            out = io.StringIO()
            env = self.clean_env(**(env_extra or {}))
            env["REGATTA_CONFIG"] = str(cfg)
            with patch.dict(os.environ, env, clear=True), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = J.cmd(ops.OPS, flag_ns)
            return code, out.getvalue()

        def desk_cmd(env_extra=None):
            ns = SimpleNamespace(limit=False, dry_run=False, read=False, check_read=False, reset=False)
            extra = {"LIGHTHOUSE_DESK": "1", J.READER_ENV: ""}
            extra.update(env_extra or {})
            return run_cmd(ns, extra)

        def mac_cmd(c, name="mac-a", platform="darwin", admit_fn=None):
            mac_o, mac_logs = self.mac_ops(name)
            mcfg = self.root / ("s43-cfg-" + name)
            (mcfg / "wharf-runs").mkdir(parents=True, exist_ok=True)
            (mcfg / "lighthouse").mkdir(parents=True, exist_ok=True)
            (mcfg / "wharf-runs/queue-repo").write_text("%s\n" % self.bare, encoding="utf-8")
            (mcfg / "wharf-runs/host").write_text("%s\n" % name, encoding="utf-8")
            (mcfg / "lighthouse/ops-host").write_text("%s\n" % ops.common.host_name(), encoding="utf-8")
            ns = SimpleNamespace(limit=False, dry_run=False, read=True, check_read=False, reset=False)
            out = io.StringIO()
            gate_mod = SimpleNamespace(resolve=lambda site: {"provider": site.rsplit(".", 1)[1], "model": "m"})
            env = self.clean_env(REGATTA_CONFIG=str(mcfg))
            with patch.dict(os.environ, env, clear=True), \
                    patch.object(sys, "platform", platform), \
                    patch.object(J, "turn", REAL_TURN), \
                    patch.object(J, "council", lambda o: c), \
                    patch.object(J, "admission", admit_fn or J.admission), \
                    patch.object(ops, "gate_module", lambda: gate_mod), \
                    patch.object(ops, "gh_write", side_effect=AssertionError("Mac logbook write")), \
                    patch.object(L, "follow", side_effect=AssertionError("Mac follow")), \
                    patch.object(J, "settle", side_effect=AssertionError("Mac settle")), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = J.cmd(mac_o, ns)
            self.assertFalse((mac_logs / "ops-judge.json").exists(), "Mac must never write ops-judge.json")
            self.assertFalse((mac_logs / "ops-judge.jsonl").exists(), "Mac must never write ops-judge.jsonl")
            return code, out.getvalue()

        def inproc_admit(o, js, ask, provider=None, digest=None):
            r_in, w_in = os.pipe()
            r_out, w_out = os.pipe()
            req = {"v": 1, "challenge": J.secrets.token_hex(16), "id": ask["id"], "issue": ask["issue"],
                   "github_id": ask["github_id"], "ask": J.ask_digest(js, ask)}
            if provider:
                req.update(provider=provider, digest=digest)
            t = threading.Thread(target=J.check_read, args=(ops.OPS, js, r_in, w_out), daemon=True)
            t.start()
            os.write(w_in, J._line(req))
            a = J._frame(r_out, time.monotonic() + L.ADMIT_S)
            if a is None or a["word"] in J.FAULTS:
                os.close(w_in)
                t.join(2)
                os.close(r_in); os.close(r_out); os.close(w_out)
                raise o.Refused("desk refused: %s" % (a["word"] if a else "no answer"))
            p_stub = SimpleNamespace(stdin=SimpleNamespace(fileno=lambda: w_in), stdout=r_out)
            look = J.Look(o, p_stub, req, (time.monotonic(), J.time.time()))
            look.word, look.main_sha, look.providers, look.offset = a["word"], a["main_sha"], a["providers"], 0

            @contextlib.contextmanager
            def cm():
                try:
                    yield look
                finally:
                    look.used = True
                    look.let_go()
                    os.close(w_in)
                    t.join(2)
                    os.close(r_in); os.close(r_out); os.close(w_out)
            return cm()

        def inproc_ref_call(o, verb, payload=None, *extra, as_desk=False):
            env = dict(os.environ)
            if not as_desk:
                env.pop("LIGHTHOUSE_DESK", None)
            sin = io.StringIO(json.dumps(payload) if payload is not None else "")
            sout, serr = io.StringIO(), io.StringIO()
            with patch.dict(os.environ, env, clear=True), \
                    patch.object(sys, "stdin", sin), \
                    patch.object(self.dq.common, "CONFIG", Path(env["REGATTA_CONFIG"])), \
                    patch.object(self.dq.common, "config_read", lambda k: (
                        ([str(self.bare)], None) if k == "wharf-runs/queue-repo" and state["queue_on"] else
                        ([ops.common.host_name()], None) if k == "lighthouse/ops-host" else (None, None))), \
                    patch.object(self.dq.common, "role_home", lambda *_: (ops.common.host_name(), "roles.desk", None)), \
                    patch.object(self.dq, "now", lambda: self.now), \
                    contextlib.redirect_stdout(sout), contextlib.redirect_stderr(serr):
                rc = self.js.cmd(self.dq, SimpleNamespace(judge_verb=verb, host=None))
            data = {}
            for ln in reversed(sout.getvalue().splitlines()):
                if ln.strip().startswith("{"):
                    data = json.loads(ln)
                    break
            return rc, data, str(data.get("why") or serr.getvalue().strip())

        ctx = SimpleNamespace(cfg=cfg, qcfg=qcfg, switch=switch, state=state,
                              arm_desk=arm_desk, run_cmd=run_cmd, desk_cmd=desk_cmd,
                              mac_cmd=mac_cmd, admit=inproc_admit, fast_ref=inproc_ref_call)
        with patch.object(ops.common, "CONFIG", cfg), \
                patch.object(ops.common, "config_read", cfg_fn), \
                patch.object(ops, "ops_host", lambda: state["desk_role"]), \
                patch.object(ops, "armed", lambda: L.armed(ops.OPS)):
            arm_desk(off=False)
            yield ctx

    def test_s43_ops_arm_generation_and_off_second_write_undoes_racing_arm(self):
        with self.s43_env() as e:
            self.assertEqual(e.arm_desk(off=True)[0], 0)
            self.assertEqual(e.arm_desk(off=False)[0], 0)
            gen = L.arm_generation(ops.OPS)
            self.assertIsNotNone(gen)
            self.assertTrue(J.HEX32.fullmatch(gen), gen)
            with L.arm_lock(ops.OPS, 1) as held:
                self.assertTrue(held)
                done = []
                t = threading.Thread(target=lambda: done.append(e.arm_desk(off=True)[0]))
                t.start()
                deadline = time.monotonic() + 3
                while L.armed(ops.OPS)[0] and time.monotonic() < deadline:
                    time.sleep(0.02)
                self.assertFalse(L.armed(ops.OPS)[0], "--off writes off immediately while waiting on lock")
                e.switch.write_text(json.dumps({"armed": True, "at": iso(self.now), "by": "race", "generation": "d" * 32}), encoding="utf-8")
                self.assertTrue(L.armed(ops.OPS)[0])
            t.join(5)
            self.assertEqual(done, [0])
            self.assertFalse(L.armed(ops.OPS)[0], "--off's second write under the lock must undo the racing arm")

    def test_s43_bootstrap_standalone_activation_loss_and_desk_move(self):
        with self.s43_env() as e:
            e.state["queue_on"] = False
            e.qcfg.unlink()
            (self.logs / "ops-judge.json").unlink()
            self.qgit("update-ref", "-d", self.js.REF)
            code, out = e.desk_cmd()
            self.assertEqual((code, len(self.asked)), (0, 1), out)
            self.assertNotIn("desk", self.state())
            prior_calls = list(self.state()["calls"])

            e.state["queue_on"] = True
            e.qcfg.write_text("%s\n" % self.bare, encoding="utf-8")
            self.asked.clear()
            self.bug(2)
            code, out = e.desk_cmd()
            self.assertEqual((code, self.asked), (0, []), out)
            self.assertIn("desk", self.state())
            self.assertEqual(self.state()["calls"][:len(prior_calls)], prior_calls, "bootstrap preserves existing S28 calls")
            self.assertEqual(self.js.get(self.store).row["state"], "ask")

            e.state["queue_on"] = False
            e.qcfg.unlink()
            code, out = e.desk_cmd()
            self.assertEqual((code, self.asked), (3, []), out)
            self.assertIn("paired", out)

            e.state["queue_on"] = True
            e.qcfg.write_text("%s\n" % self.bare, encoding="utf-8")
            saved_ledger = (self.logs / "ops-judge.json").read_text(encoding="utf-8")
            ref_before = self.js.get(self.store).sha
            (self.logs / "ops-judge.json").unlink()
            code, out = e.desk_cmd()
            self.assertEqual(code, 3, out)
            self.assertFalse((self.logs / "ops-judge.json").exists())
            self.assertEqual(self.js.get(self.store).sha, ref_before)

            (self.logs / "ops-judge.json").write_text(saved_ledger, encoding="utf-8")
            self.assertEqual(e.desk_cmd()[0], 0)

    def test_s43_ops_judge_reset_recovers_torn_ref_and_charges_lost_ledger(self):
        ns = SimpleNamespace(limit=False, dry_run=False, read=False, check_read=False, reset=True)
        with self.s43_env() as e:
            code, out = e.run_cmd(ns, {J.READER_ENV: ""})
            self.assertEqual(code, 2, out)
            self.assertIn("armed", out)
            self.assertEqual(e.arm_desk(off=True)[0], 0)
            self.assertEqual(e.run_cmd(ns, {"CLAUDE_UNATTENDED": "1", J.READER_ENV: ""})[0], 2)
            self.assertEqual(e.run_cmd(ns, {"LIGHTHOUSE_DESK": "1", J.READER_ENV: ""})[0], 2)
            self.assertEqual(e.run_cmd(ns, {J.READER_ENV: "1"})[0], 2)
            e.state["desk_role"] = (3, "not desk")
            self.assertEqual(e.run_cmd(ns, {J.READER_ENV: ""})[0], 2)
            e.state["desk_role"] = (0, None)

            self.edit_state(lambda s: s.update(calls=[[self.now - 10, "codex"]]))
            self.plant(b"{torn-blob")
            code, out = e.run_cmd(ns, {J.READER_ENV: ""})
            self.assertEqual(code, 0, out)
            self.assertIn("preserved", out)
            row = self.js.get(self.store).row
            self.assertEqual((row["state"], row["last"], len(self.state()["calls"])), ("idle", self.state()["desk"]["last"], 1))

            self.cap = ["12"]
            (self.logs / "ops-judge.json").unlink()
            code, out = e.run_cmd(ns, {J.READER_ENV: ""})
            self.assertEqual(code, 0, out)
            self.assertEqual(len(self.state()["calls"]), 12)
            self.assertEqual(e.arm_desk(off=False)[0], 0)
            self.assertEqual(e.desk_cmd()[0], 0)
            self.assertEqual(self.js.get(self.store).row["state"], "idle")

            self.assertEqual(e.arm_desk(off=True)[0], 0)
            self.cap = ["0"]
            (self.logs / "ops-judge.json").write_text("{torn", encoding="utf-8")
            self.assertEqual(e.run_cmd(ns, {J.READER_ENV: ""})[0], 0)
            self.assertEqual(len(self.state()["calls"]), J.CAP_DEFAULT)

    def test_s43_standby_missing_ssh_mixed_versions_and_mac_desk(self):
        with self.s43_env() as e:
            self.reg["roles"] = {"desk": ["other-desk", ops.common.host_name()]}
            self.assertEqual(e.desk_cmd()[0], 0)
            self.assertEqual(self.js.get(self.store).row["state"], "idle")
            self.reg.pop("roles", None)

            self.assertEqual(e.desk_cmd()[0], 0)
            self.assertEqual(self.js.get(self.store).row["state"], "ask")
            c, calls, _, _ = self.make_council()
            orig_tool = ops.common.tool
            with patch.object(ops.common, "role_home", lambda role, key: ("remote-desk", "roles.desk", None)), \
                    patch.object(ops.common, "tool", lambda name: None if name == "orca-host" else orig_tool(name)):
                code, out = e.mac_cmd(c)
            self.assertEqual((code, calls), (3, []), out)
            self.assertIn("no road to the desk", out)

            old_dq = self.root / "old-dq.py"
            old_dq.write_text("import sys; sys.stderr.write('invalid choice: judge\\n'); sys.exit(2)\n", encoding="utf-8")
            with patch.object(J, "ref_tool", lambda o: old_dq), patch.object(J, "load_judge_store", lambda o: self.js):
                self.assertEqual(e.desk_cmd()[0], 3)
                self.assertEqual(e.mac_cmd(c)[0], 3)

            old_ops = self.root / "old-ops.py"
            old_ops.write_text("import sys; sys.stderr.write('unrecognized arguments: --check-read\\n'); sys.exit(2)\n", encoding="utf-8")
            with patch.object(J, "desk_road", lambda o: (ops.common.host_name(), [sys.executable, str(old_ops), "judge", "--check-read"])):
                code, out = e.mac_cmd(c)
            self.assertEqual((code, calls), (3, []), out)

            code, out = e.mac_cmd(c, name=ops.common.host_name(), admit_fn=e.admit)
            self.assertEqual((code, calls, self.asked), (0, ["codex"], []), out)
            self.assertEqual(e.desk_cmd()[0], 0)
            self.assertEqual((len(self.followed()), self.js.get(self.store).row["state"]), (1, "idle"))

    def test_s43_s37_five_cases_end_to_end(self):
        with self.s43_env() as e, patch.object(J, "ref_call", e.fast_ref), patch.object(J, "load_judge_store", lambda o: self.js):
            self.commit(T0 + 3 * H, "parse: rows go elsewhere", {FILE: "x = 1\n"})
            self.main()
            self.bug(1, body="UniquePhraseInBody", done="UniqueDoneLine")
            self.bug(2, where=FILE + " split_row()", body="SecondBugSecretWords")
            self.assertEqual(e.desk_cmd()[0], 0)
            c1, calls1, _, _ = self.make_council(handlers={"codex": "VERDICT: gone " + FILE})
            code, out = e.mac_cmd(c1, "mac-a", admit_fn=e.admit)
            self.assertEqual((code, calls1, self.writes), (0, ["codex"], []), out)
            blob = json.dumps(self.js.get(self.store).row)
            for secret in ("UniquePhraseInBody", "UniqueDoneLine", "SecondBugSecretWords", "split_row", FILE, LOG):
                self.assertNotIn(secret, blob)
            self.assertEqual(e.desk_cmd()[0], 0)
            self.assertEqual(self.closed(), [(1, "not_planned")])
            writes_after_1 = len(self.writes)
            c2, _, _, _ = self.make_council(handlers={"codex": "VERDICT: fixed " + self.fix})
            self.assertEqual(e.mac_cmd(c2, "mac-a", admit_fn=e.admit)[0], 0)
            self.assertEqual(e.desk_cmd()[0], 0)
            self.assertEqual((len(self.writes), sorted(self.followed())), (writes_after_1, ["log#2"]))
            self.assertEqual(e.desk_cmd()[0], 0)
            self.assertEqual((len(self.writes), sorted(self.followed())), (writes_after_1, ["log#2"]))

            self.bug(3)
            self.assertEqual(e.desk_cmd()[0], 0)
            c3, calls3, _, _ = self.make_council(handlers={"codex": "VERDICT: gone " + FILE})
            self.assertEqual(e.mac_cmd(c3, "mac-a", admit_fn=e.admit)[0], 0)
            self.issues[3]["updated_at"] = iso(self.now + 60)
            self.assertEqual(e.desk_cmd()[0], 0)
            self.assertNotIn((3, "not_planned"), self.closed())
            self.assertEqual((self.js.get(self.store).row["state"], self.js.get(self.store).row["issue"]), ("ask", 3))
            self.assertEqual(e.mac_cmd(c3, "mac-a", admit_fn=e.admit)[0], 0)
            self.assertEqual(len(calls3), 2)
            self.assertEqual(e.desk_cmd()[0], 0)
            self.assertIn((3, "not_planned"), self.closed())

            self.bug(4)
            self.assertEqual(e.desk_cmd()[0], 0)
            self.assertEqual(e.mac_cmd(c3, "mac-a", admit_fn=e.admit)[0], 0)
            closed_before = list(self.closed())
            with patch.object(J, "ref_call", lambda o, verb, *a, **k: (6, {}, "offline")):
                self.assertEqual(e.desk_cmd()[0], 3)
                self.assertEqual(e.mac_cmd(c3, "mac-a", admit_fn=e.admit)[0], 3)
            self.assertEqual(self.closed(), closed_before)
            self.plant(b"{torn")
            self.assertEqual(e.desk_cmd()[0], 3)
            self.assertEqual(e.mac_cmd(c3, "mac-a", admit_fn=e.admit)[0], 3)
            self.assertEqual(self.closed(), closed_before)

            self.assertEqual(e.arm_desk(off=True)[0], 0)
            self.assertEqual(e.run_cmd(SimpleNamespace(limit=False, dry_run=False, read=False, check_read=False, reset=True), {J.READER_ENV: ""})[0], 0)
            self.edit_state(lambda s: s.update(calls=[], bugs={}, owed={}))
            self.assertEqual(e.arm_desk(off=False)[0], 0)
            self.bug(5)
            self.assertEqual(e.desk_cmd()[0], 0)
            self.assertEqual(self.js.get(self.store).row["state"], "ask")
            self.assertEqual(e.arm_desk(off=True)[0], 0)
            c4, calls4, _, _ = self.make_council(handlers={"codex": "VERDICT: live"})
            self.assertEqual(e.mac_cmd(c4, "mac-a", admit_fn=e.admit)[0], 0)
            self.assertEqual(calls4, [], "unarmed desk stops an already-offered ask before any Mac read")

            self.assertEqual(e.run_cmd(SimpleNamespace(limit=False, dry_run=False, read=False, check_read=False, reset=True), {J.READER_ENV: ""})[0], 0)
            self.edit_state(lambda s: s.update(calls=[], bugs={}, owed={}))
            self.assertEqual(e.arm_desk(off=False)[0], 0)
            self.cap = ["7"]   # daily share ceil(7/7) = 1
            for n in (6, 7, 8):
                self.bug(n)
            c5, calls5, _, _ = self.make_council(handlers={"codex": "VERDICT: live"})
            self.assertEqual(e.desk_cmd()[0], 0)
            self.assertEqual(e.mac_cmd(c5, "mac-a", admit_fn=e.admit)[0], 0)
            self.assertEqual(e.desk_cmd()[0], 0)
            self.assertEqual(self.js.get(self.store).row["state"], "idle")
            self.assertEqual(e.mac_cmd(c5, "mac-b", admit_fn=e.admit)[0], 0)
            self.assertEqual((len(calls5), len(self.state()["calls"])), (1, 1))

    def test_s43_fix_round_guards_and_fail_closed(self):
        ns_reset = SimpleNamespace(limit=False, dry_run=False, read=False, check_read=False, reset=True)
        ns_limit = SimpleNamespace(limit=True, dry_run=False, read=False, check_read=False, reset=False)
        real_ref_call = J.ref_call
        with self.s43_env() as e, patch.object(J, "ref_call", e.fast_ref), patch.object(J, "load_judge_store", lambda o: self.js):
            # 1. Paired desk passes fail closed (exit 3) on dangling helm/logbook-repo or helm/mention symlinks
            self.assertEqual(e.desk_cmd()[0], 0)
            for key in ("helm/logbook-repo", "helm/mention"):
                link = e.cfg / key
                link.parent.mkdir(parents=True, exist_ok=True)
                os.symlink(str(self.root / "missing-target"), link)
                try:
                    code, out = e.desk_cmd()
                    self.assertEqual(code, 3, (key, out))
                    self.assertIn("link whose target moved", out)
                    if key == "helm/mention":
                        with self.assertRaises(ops.Refused):
                            J.Desk(ops.OPS, self.now, self.js, self.store, lambda: J.desk_authority(ops.OPS))
                finally:
                    link.unlink()

            # 2. Unsearchable CONFIG/live (mode 0000): fail closed (no PermissionError crash) on --limit, desk, --read, --reset
            live_dir = e.cfg / ops.common.LIVE
            live_dir.mkdir(parents=True, exist_ok=True)
            c, _, _, _ = self.make_council()
            os.chmod(live_dir, 0o000)
            try:
                self.assertEqual(e.run_cmd(ns_limit)[0], 2)
                self.assertEqual(e.desk_cmd()[0], 3)
                self.assertEqual(e.mac_cmd(c, admit_fn=e.admit)[0], 3)
                self.assertEqual(e.arm_desk(off=True)[0], 0)
                self.assertEqual(e.run_cmd(ns_reset, {J.READER_ENV: ""})[0], 3)
            finally:
                os.chmod(live_dir, 0o755)
            self.assertEqual(e.arm_desk(off=False)[0], 0)

            # 3. Dual desk/reader markers & non-Claude sessions refused (exit 2) on plain ops judge; ref_call preserves READER_ENV
            self.assertEqual(e.desk_cmd({J.READER_ENV: "1"})[0], 2)
            for k, v in (("CODEX_SESSION_ID", "c1"), ("AGY_SESSION_ID", "a1"), ("REGATTA_UNATTENDED", "1"),
                         ("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "1"), ("CLAUDE_CODE_SESSION_ATTENDED", "0")):
                self.assertEqual(e.desk_cmd({k: v})[0], 2, (k, v))
            probe_dq = self.root / "probe-dq.py"
            probe_dq.write_text("import json, os; print(json.dumps({'reader': os.environ.get('LIGHTHOUSE_JUDGE_READ')}))\n", encoding="utf-8")
            with patch.object(J, "ref_tool", lambda o: probe_dq), patch.dict(os.environ, {J.READER_ENV: "1"}):
                _, pdata, _ = real_ref_call(ops.OPS, "get", as_desk=True)
                self.assertEqual(pdata.get("reader"), "1")

            # 4. Unpatched role/ops_host failures exit 3 (torn registry, closed role, non-UTF-8/dangling/wrong ops-host)
            with patch.object(ops, "ops_host", lambda: ops.desk_gate_lib.ops_host(ops.common)):
                with patch.object(ops.common, "read_registry", lambda: (None, True)):
                    self.assertEqual(e.desk_cmd()[0], 3)
                self.reg["roles"] = {"desk": []}
                self.assertEqual(e.desk_cmd()[0], 3)
                self.reg.pop("roles", None)
                oh = e.cfg / "lighthouse/ops-host"
                oh_saved = oh.read_bytes()
                try:
                    oh.write_bytes(b"\xff\xfe\n")
                    live_read = ops.common.config_read   # the queue home stays configured: the exchange's exits
                    with patch.object(ops.common, "config_read", lambda k: (None, "not UTF-8") if k == "lighthouse/ops-host" else live_read(k)):
                        self.assertEqual(e.desk_cmd()[0], 3)
                    oh.unlink()
                    os.symlink(str(self.root / "missing-ops-host"), oh)
                    self.assertEqual(e.desk_cmd()[0], 3)
                    oh.unlink()
                    oh.write_text("other-host\n", encoding="utf-8")
                    with patch.object(ops.common, "config_read", lambda k: (["other-host"], None) if k == "lighthouse/ops-host" else live_read(k)):
                        self.assertEqual(e.desk_cmd()[0], 3)
                finally:
                    if oh.is_symlink() or oh.exists():
                        oh.unlink()
                    oh.write_bytes(oh_saved)

            # 5. ops judge --reset: unattended markers refused, interactive attended allowed; torn pending/retiring/log & RecursionError charge full cap
            self.assertEqual(e.arm_desk(off=True)[0], 0)
            for k, v in (("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "1"), ("CODEX_CI", "1"), ("WEEKLY_RUN", "1"),
                         ("SKIPPER_SCOPE", "s1"), ("DISPATCH_WIP_UNATTENDED", "1"), ("CLAUDE_CODE_SESSION_ATTENDED", "0")):
                self.assertEqual(e.run_cmd(ns_reset, {k: v, J.READER_ENV: ""})[0], 2, (k, v))
            self.cap = ["12"]
            # Torn pending, torn retiring, invalid log with owed -> each treated as lost and charged 12
            for label, mut in (
                ("torn-pending", lambda s: s["desk"].update(pending="corrupted-not-a-dict")),
                ("torn-retiring", lambda s: s["desk"].update(retiring="corrupted-not-a-dict")),
                ("bad-log-with-owed", lambda s: s.update(log=123, owed={"9": {"target": "t", "seen": "2026-10-01T00:00:00Z", "at": self.now, "verdict": "gone"}})),
            ):
                self.edit_state(lambda s: (s.update(calls=[], log=LOG, owed={}), s["desk"].update(pending=None, retiring=None), mut(s)))
                code, out = e.run_cmd(ns_reset, {"CLAUDECODE": "1", J.READER_ENV: ""})
                self.assertEqual(code, 0, (label, out))
                self.assertEqual((len(self.state()["calls"]), self.state()["log"]), (12, LOG), label)
            # Subsequent armed desk pass must NOT wedge after bad-log-with-owed reset
            self.assertEqual(e.arm_desk(off=False)[0], 0)
            self.assertEqual(e.desk_cmd()[0], 0)
            # Logbook change with unfinished work: armed pass wedges (exit 3); --reset preserves calls and clears logbook state
            kept_calls = [[int(self.now) - 60, "codex"], [int(self.now) - 30, "antigravity"]]
            self.edit_state(lambda s: (
                s.update(
                    log="ex/old-log",
                    calls=list(kept_calls),
                    bugs={"1": [int(self.now) - 60, 0]},
                    owed={"1": {"target": "demo", "seen": "2026-10-01T00:00:00Z", "at": int(self.now) - 60, "verdict": "gone"}},
                ),
                s["desk"].update(
                    pending=None,
                    retiring=None,
                    seen={"1": [1001, "2026-10-01T00:00:00Z"]},
                    proofs={"1": {"binding": {}, "row": {}, "generation": "g1"}},
                    cursor=["demo", {"demo": 1}],
                ),
            ))
            rc_wedge, out_wedge = e.desk_cmd()
            self.assertEqual(rc_wedge, 3, out_wedge)
            self.assertIn("logbook changed with unfinished judge work", out_wedge)
            self.assertEqual(e.arm_desk(off=True)[0], 0)
            rc_rlog, out_rlog = e.run_cmd(ns_reset, {J.READER_ENV: ""})
            self.assertEqual(rc_rlog, 0, out_rlog)
            self.assertIn("logbook state cleared", out_rlog)
            self.assertIn("2 call(s) preserved", out_rlog)
            st_rlog = self.state()
            self.assertEqual((st_rlog["log"], st_rlog["calls"], st_rlog["bugs"], st_rlog["owed"]), (LOG, kept_calls, {}, {}))
            self.assertEqual((st_rlog["desk"]["seen"], st_rlog["desk"]["proofs"], st_rlog["desk"]["cursor"],
                              st_rlog["desk"]["pending"], st_rlog["desk"]["retiring"]), ({}, {}, [None, {}], None, None))
            self.assertEqual(e.arm_desk(off=False)[0], 0)
            self.assertEqual(e.desk_cmd()[0], 0)
            self.assertEqual(e.arm_desk(off=True)[0], 0)
            # RecursionError (both real deep nesting and injected at json.loads) treated as torn, charged full cap
            (self.logs / "ops-judge.json").write_text("[" * 5000 + "]" * 5000, encoding="utf-8")
            self.assertEqual(e.run_cmd(ns_reset, {J.READER_ENV: ""})[0], 0)
            self.assertEqual(len(self.state()["calls"]), 12)
            real_loads = json.loads
            valid_zero = json.dumps({"log": LOG, "calls": [], "bugs": {}, "owed": {}, "desk": J.desk_ledger(None)})
            def boom_on_ledger(s, *a, **k):
                if s == valid_zero:
                    raise RecursionError("depth")
                return real_loads(s, *a, **k)
            (self.logs / "ops-judge.json").write_text(valid_zero, encoding="utf-8")
            with patch.object(J.json, "loads", side_effect=boom_on_ledger):
                self.assertEqual(e.run_cmd(ns_reset, {J.READER_ENV: ""})[0], 0)
            self.assertEqual(len(self.state()["calls"]), 12)

            # 6. Deeply nested, non-dict & injected RecursionError in ops-judge.json fail closed (exit 3) across paired, standalone and --dry-run
            ns_dry = SimpleNamespace(limit=False, dry_run=True, read=False, check_read=False, reset=False)
            self.assertEqual(e.arm_desk(off=False)[0], 0)
            for label, payload, patch_loads in (
                ("deep-json", "[" * 5000 + "]" * 5000, False),
                ("non-dict", "[1]", False),
                ("injected-recursion", valid_zero, True),
            ):
                (self.logs / "ops-judge.json").write_text(payload, encoding="utf-8")
                cm = contextlib.ExitStack()
                if patch_loads:
                    cm.enter_context(patch.object(J.json, "loads", side_effect=boom_on_ledger))
                    cm.enter_context(patch.object(L.json, "loads", side_effect=boom_on_ledger))
                with cm:
                    rc_p, out_p = e.desk_cmd()
                    e.state["queue_on"] = False
                    rc_s, out_s = e.desk_cmd()
                    e.state["queue_on"] = True
                    rc_d, out_d = e.run_cmd(ns_dry, {J.READER_ENV: ""})
                self.assertEqual((rc_p, rc_s, rc_d), (3, 3, 3), (label, out_p, out_s, out_d))
                if patch_loads:
                    for mode, out in (("paired", out_p), ("standalone", out_s), ("dry-run", out_d)):
                        self.assertIn("RecursionError", out, (mode, out))

            # 7. AGENT_MARKS (AGY_CLI, GEMINI_CLI_HOME, CLAUDE_CODE_SESSION_ATTENDED=1) refused on ops judge, --read, --check-read, and admission
            self.assertEqual(e.arm_desk(off=True)[0], 0)
            self.assertEqual(e.run_cmd(ns_reset, {J.READER_ENV: ""})[0], 0)
            self.edit_state(lambda s: s.update(calls=[], bugs={}, owed={}))
            self.assertEqual(e.arm_desk(off=False)[0], 0)
            self.bug(9)
            self.assertEqual(e.desk_cmd()[0], 0)
            ask = self.pending()["ask"]
            digest = self.pending()["binding"]["digest"]
            for k, v in (("AGY_CLI", "1"), ("GEMINI_CLI_HOME", str(self.root / "gem")),
                         ("CLAUDE_CODE_SESSION_ATTENDED", "1"), ("CODEX_SESSION_ID", "c1"),
                         ("AGY_SESSION_ID", "a1"), ("ANTIGRAVITY_CONVERSATION_ID", "cid1")):
                self.assertEqual(e.desk_cmd({k: v})[0], 2, ("desk", k))
                ns_read = SimpleNamespace(limit=False, dry_run=False, read=True, check_read=False, reset=False)
                self.assertEqual(e.run_cmd(ns_read, {k: v})[0], 2, ("read", k))
                r1, w1 = os.pipe()
                r2, w2 = os.pipe()
                os.write(w1, J._line({"v": 1, "challenge": "0" * 32, "id": ask["id"], "issue": ask["issue"],
                                      "github_id": ask["github_id"], "ask": J.ask_digest(self.js, ask),
                                      "provider": "codex", "digest": digest}))
                with patch.dict(os.environ, self.clean_env(**{k: v}), clear=True), contextlib.redirect_stderr(io.StringIO()):
                    rc = J.check_read(ops.OPS, self.js, r1, w2)
                os.close(w2)
                self.assertEqual((rc, os.read(r2, 1)), (3, b""), ("check_read", k))
                for fd in (r1, w1, r2):
                    os.close(fd)
                with patch.dict(os.environ, self.clean_env(**{k: v}), clear=True), self.assertRaises(ops.Refused):
                    with J.admission(ops.OPS, self.js, ask, "codex", digest):
                        pass
            # REGATTA_UNATTENDED=ops-judge stays allowed inside check_read (local Mac-desk turn_env())
            r1, w1 = os.pipe()
            r2, w2 = os.pipe()
            os.write(w1, J._line({"v": 1, "challenge": "1" * 32, "id": ask["id"], "issue": ask["issue"],
                                  "github_id": ask["github_id"], "ask": J.ask_digest(self.js, ask)}))
            with patch.dict(os.environ, self.clean_env(REGATTA_UNATTENDED="ops-judge"), clear=True):
                rc = J.check_read(ops.OPS, self.js, r1, w2)
            os.close(w2)
            reply = json.loads(os.read(r2, 2048).decode("ascii"))
            for fd in (r1, w1, r2):
                os.close(fd)
            self.assertEqual((rc, reply["word"]), (0, "ok"))

            # 8. desk_word / --check-read fails closed when wharf-runs/queue-repo is missing/off/unreadable/dangling or helm/mention is dangling
            req = {"v": 1, "challenge": "2" * 32, "id": ask["id"], "issue": ask["issue"],
                   "github_id": ask["github_id"], "ask": J.ask_digest(self.js, ask),
                   "provider": "codex", "digest": digest}
            e.state["queue_on"] = False
            self.assertEqual(J.desk_word(ops.OPS, self.js, req)[0], "queue", "missing queue-repo")
            e.state["queue_on"] = True
            with patch.object(ops.common, "config_read", lambda k: (["off"], None) if k == "wharf-runs/queue-repo" else self.config(k)):
                self.assertEqual(J.desk_word(ops.OPS, self.js, req)[0], "queue", "off queue-repo")
            with patch.object(ops.common, "config_read", lambda k: (None, "not UTF-8") if k == "wharf-runs/queue-repo" else self.config(k)):
                self.assertEqual(J.desk_word(ops.OPS, self.js, req)[0], "queue", "non-UTF-8 queue-repo")
            qlink = e.cfg / "wharf-runs/queue-repo"
            qsaved = qlink.read_bytes()
            qlink.unlink()
            os.symlink(str(self.root / "missing-q"), qlink)
            try:
                self.assertEqual(J.desk_word(ops.OPS, self.js, req)[0], "queue", "dangling queue-repo")
            finally:
                qlink.unlink()
                qlink.write_bytes(qsaved)
            mlink = e.cfg / "helm/mention"
            mlink.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(str(self.root / "missing-m"), mlink)
            try:
                self.assertEqual(J.desk_word(ops.OPS, self.js, req)[0], "mention", "dangling helm/mention")
            finally:
                mlink.unlink()
            self.assertEqual(J.desk_word(ops.OPS, self.js, req)[0], "ok")

    def test_s43_round2_guards_and_validation(self):
        ns_reset = SimpleNamespace(limit=False, dry_run=False, read=False, check_read=False, reset=True)
        with self.s43_env() as e, patch.object(J, "ref_call", e.fast_ref), patch.object(J, "load_judge_store", lambda o: self.js):
            # 1. Pre-bootstrap ops-judge.json with non-dict or explicit null containers fails closed (exit 3), creates no ref, leaves file intact
            self.qgit("update-ref", "-d", self.js.REF)
            state_path = self.logs / "ops-judge.json"
            self.logs.mkdir(parents=True, exist_ok=True)
            for label, bad in (
                ("list-bugs", {"log": LOG, "calls": [], "bugs": [1], "owed": {}}),
                ("int-bugs", {"log": LOG, "calls": [], "bugs": 123, "owed": {}}),
                ("list-owed", {"log": LOG, "calls": [], "bugs": {}, "owed": [1]}),
                ("null-all", {"log": LOG, "calls": None, "bugs": None, "owed": None}),
                ("null-calls", {"log": LOG, "calls": None, "bugs": {}, "owed": {}}),
                ("bad-log-type", {"log": 123, "calls": [], "bugs": {}, "owed": {}}),
            ):
                blob = json.dumps(bad)
                state_path.write_text(blob, encoding="utf-8")
                code, out = e.desk_cmd()
                self.assertEqual(code, 3, (label, out))
                self.assertEqual(state_path.read_text(encoding="utf-8"), blob, label)
                self.assertEqual(subprocess.run(["git", "--git-dir=" + str(self.bare), "rev-parse", "-q", "--verify", self.js.REF],
                                                capture_output=True).returncode, 1, label)

            # 2. Dangling ops-judge.json symlink fails closed in both paired bootstrap and absent queue-repo paths
            state_path.unlink()
            os.symlink(str(self.root / "missing-ledger"), state_path)
            try:
                code, out = e.desk_cmd()
                self.assertEqual(code, 3, ("paired-dangling", out))
                self.assertTrue(state_path.is_symlink(), "paired bootstrap must not replace dangling symlink")
                self.assertEqual(subprocess.run(["git", "--git-dir=" + str(self.bare), "rev-parse", "-q", "--verify", self.js.REF],
                                                capture_output=True).returncode, 1)
                e.state["queue_on"] = False
                code_s, out_s = e.desk_cmd()
                self.assertEqual(code_s, 3, ("absent-queue-dangling", out_s))
                self.assertTrue(state_path.is_symlink())
                e.state["queue_on"] = True
            finally:
                state_path.unlink()

            # 3. Unreadable or invalid base CONFIG/helm/mention fails closed even with no target repos cloned locally
            saved_repos = dict(self.reg["repos"])
            self.reg["repos"] = {}
            mbase = e.cfg / "helm/mention"
            mbase.parent.mkdir(parents=True, exist_ok=True)
            try:
                mbase.write_bytes(b"\xff\xfe\n")
                self.assertEqual(e.desk_cmd()[0], 3, "bad UTF-8 base helm/mention with no targets")
                self.assertEqual(subprocess.run(["git", "--git-dir=" + str(self.bare), "rev-parse", "-q", "--verify", self.js.REF],
                                                capture_output=True).returncode, 1)
                mbase.write_text("@owner\n", encoding="utf-8")
                mbase.chmod(0o000)
                try:
                    self.assertEqual(e.desk_cmd()[0], 3, "chmod 000 base helm/mention with no targets")
                finally:
                    mbase.chmod(0o600)
                mbase.write_text("not a valid login!\n", encoding="utf-8")
                orig_cfg_read = ops.common.config_read
                with patch.object(ops.common, "owner_login", lambda *_: None), \
                        patch.object(ops.common, "config_read", lambda k: (["not a valid login!"], None) if k == "helm/mention" else orig_cfg_read(k)):
                    self.assertEqual(e.desk_cmd()[0], 3, "invalid login helm/mention with no targets")
                    self.assertEqual(subprocess.run(["git", "--git-dir=" + str(self.bare), "rev-parse", "-q", "--verify", self.js.REF],
                                                    capture_output=True).returncode, 1)
            finally:
                mbase.unlink(missing_ok=True)
                self.reg["repos"] = saved_repos

            # 4. Bootstrap clean, offer one ask, then verify REGATTA_UNATTENDED values and multi-line queue-repo off
            self.bug(9)
            self.assertEqual(e.desk_cmd()[0], 0)
            ask = self.pending()["ask"]
            digest = self.pending()["binding"]["digest"]
            req = {"v": 1, "challenge": "3" * 32, "id": ask["id"], "issue": ask["issue"],
                   "github_id": ask["github_id"], "ask": J.ask_digest(self.js, ask),
                   "provider": "codex", "digest": digest}

            # read_pass fails closed on unreadable base CONFIG/helm/mention even with no local targets
            mac_o, _ = self.mac_ops("mac-mention")
            mcfg = self.root / "s43-cfg-mac-mention"
            (mcfg / "helm").mkdir(parents=True, exist_ok=True)
            (mcfg / "helm/mention").write_bytes(b"\xff\xfe\n")
            c, _, _, _ = self.make_council()
            with patch.object(mac_o.common, "CONFIG", mcfg), \
                    patch.object(J, "council", lambda o: c), \
                    patch.object(J, "preflight", lambda o, js, a: SimpleNamespace(word="ok", main_sha=self.pending()["binding"]["main_sha"], providers=["codex"], offset=0)), \
                    patch.object(mac_o.common, "read_registry", lambda: ({"repos": {}, "machine_account": BOT}, False)):
                summary, rc = J.read_pass(mac_o, self.js, self.store)
            self.assertEqual(rc, 3, summary)

            # REGATTA_UNATTENDED values other than "ops-judge" are refused by check_read and admission
            for val in ("1", "autofinish", "evolve-meta", "vendor-build", "dispatch"):
                r1, w1 = os.pipe()
                r2, w2 = os.pipe()
                os.write(w1, J._line(req))
                with patch.dict(os.environ, self.clean_env(REGATTA_UNATTENDED=val), clear=True), contextlib.redirect_stderr(io.StringIO()):
                    rc = J.check_read(ops.OPS, self.js, r1, w2)
                os.close(w2)
                self.assertEqual((rc, os.read(r2, 1)), (3, b""), ("check_read", val))
                for fd in (r1, w1, r2):
                    os.close(fd)
                with patch.dict(os.environ, self.clean_env(REGATTA_UNATTENDED=val), clear=True), self.assertRaises(ops.Refused):
                    with J.admission(ops.OPS, self.js, ask, "codex", digest):
                        pass

            # Multi-line "off\n# comment\n" in wharf-runs/queue-repo classifies as off (not configured)
            with patch.object(ops.common, "config_read", lambda k: (["off", "# disabled on this desk"], None) if k == "wharf-runs/queue-repo" else self.config(k)):
                self.assertEqual(J.queue_home_state(ops.OPS), ("off", ""))
                self.assertEqual(J.desk_word(ops.OPS, self.js, req)[0], "queue")

            # 5. Non-numeric issue keys in owed/bugs/seen/proofs rejected by Desk.validate and replaced by ops judge --reset
            self.assertEqual(e.arm_desk(off=True)[0], 0)
            self.cap = ["12"]
            for field, val in (
                ("owed", {"bad": {"target": "t", "seen": "2026-12-30T00:00:00Z", "at": int(self.now), "verdict": "fixed"}}),
                ("bugs", {"bad": [int(self.now), 0]}),
                ("seen", {"bad": [1, "2026-12-30T00:00:00Z"]}),
                ("proofs", {"bad": {"binding": {}, "row": {}, "generation": "g"}}),
            ):
                def _corrupt(s, f=field, v=val):
                    s.update(calls=[], log=LOG, bugs={}, owed={})
                    s["desk"].update(pending=None, retiring=None, seen={}, proofs={})
                    (s["desk"] if f in ("seen", "proofs") else s)[f] = v
                self.edit_state(_corrupt)
                code, out = e.run_cmd(ns_reset, {J.READER_ENV: ""})
                self.assertEqual(code, 0, (field, out))
                self.assertEqual(len(self.state()["calls"]), 12, field)
                self.assertNotIn("bad", self.state()["owed"])
                self.assertNotIn("bad", self.state()["bugs"])
                self.assertNotIn("bad", self.state()["desk"]["seen"])
                self.assertNotIn("bad", self.state()["desk"]["proofs"])
            self.assertEqual(e.arm_desk(off=False)[0], 0)
            self.assertEqual(e.desk_cmd()[0], 0)

    def test_s43_landing_bootstrap_is_finished_by_the_next_pass(self):
        reset = SimpleNamespace(limit=False, dry_run=False, read=False, check_read=False, reset=True)
        s28 = {"log": LOG, "calls": [[int(time.time()) - 60, "codex"], [int(time.time()) - 30, "antigravity"]],
               "bugs": {"7": [int(time.time()) - 60, 0]},
               "owed": {"7": {"target": "demo", "seen": "2026-10-01T00:00:00Z", "at": int(time.time()) - 60, "verdict": "gone", "tried": True}}}
        with self.s43_env() as e, patch.object(J, "ref_call", e.fast_ref), patch.object(J, "load_judge_store", lambda o: self.js):
            path, keep = self.logs / "ops-judge.json", ("calls", "bugs", "owed")

            def fresh():
                self.qgit("update-ref", "-d", self.js.REF)
                path.write_text(json.dumps(s28), encoding="utf-8")

            def lost_answer(o, verb, *a, **k):
                got = e.fast_ref(o, verb, *a, **k)
                return (6, {}, "took over 120 s") if verb == "bootstrap" else got

            real_save = J._save_state

            def dies_pairing(p, st):
                if "desk" in st:
                    raise OSError("disk full")
                real_save(p, st)

            stops = {"the push's answer lost": patch.object(J, "ref_call", lost_answer),
                     "stopped before the pairing": patch.object(J, "_save_state", dies_pairing)}
            for label, stop in stops.items():
                with self.subTest(label):
                    fresh()
                    with stop:
                        self.assertEqual(e.desk_cmd()[0], 3)
                    self.assertNotIn("desk", self.state())
                    mark = self.state()["bootstrap"]
                    self.assertEqual(self.js.get(self.store).row, {"v": 1, "state": "idle", "last": mark})
                    with patch.object(J.Desk, "pass_once", lambda *_: "stub"):
                        code, out = e.desk_cmd()
                    self.assertEqual(code, 0, out)
                    st = self.state()
                    self.assertEqual((st["desk"]["last"], "bootstrap" in st), (mark, False))
                    self.assertEqual({k: st[k] for k in keep}, {k: s28[k] for k in keep})

            # another desk's idle ref, whatever it names, is never taken over
            for last in (None, "a" * 32):
                fresh()
                self.assertTrue(self.js.bootstrap(self.store, last).ok)
                before = self.js.get(self.store).sha
                for _ in range(2):
                    code, out = e.desk_cmd()
                    self.assertEqual(code, 3, out)
                    self.assertIn("already exists", out)
                self.assertEqual((self.js.get(self.store).sha, self.state()), (before, s28))

            # a lost ledger beside a standing ref, torn or whole: nothing is written, so a reset still charges the week
            for torn_ref in (False, True):
                path.unlink(missing_ok=True)
                if torn_ref:
                    self.plant(b"{torn")
                self.assertEqual(e.desk_cmd()[0], 3)
                self.assertFalse(path.exists())
            self.assertIsNone(J._valid_ledger_state(ops.OPS, self.js, {"bootstrap": "b" * 32}))

            # …nor by a pass cut short before one that is refused: what stood, or its absence, is back whole
            self.cap = ["12"]
            unread = patch.object(J, "ref_call", lambda *a, **k: (6, {}, "took over 120 s"))
            kept = {"log": LOG, "calls": [], "bugs": {"7": [int(time.time()) - 60, 0]}, "owed": {}}
            for was in (None, kept, {"log": "ex/old", "calls": [], "bugs": {"7": [5, 5]}, "owed": {}}):
                for passes in (1, 2):
                    fresh()
                    self.assertTrue(self.js.bootstrap(self.store, "a" * 32).ok)
                    path.unlink() if was is None else path.write_text(json.dumps(was), encoding="utf-8")
                    with unread:
                        self.assertEqual(e.desk_cmd()[0], 3)
                    self.assertEqual({k: v for k, v in self.state().items() if k != "bootstrap"}, was or {})
                    if passes == 2:
                        self.assertEqual(e.desk_cmd()[0], 3)
                        self.assertEqual(json.loads(path.read_text(encoding="utf-8")) if path.exists() else None, was)
                    if was is None or was is kept:
                        self.assertEqual(e.arm_desk(off=True)[0], 0)
                        code, out = e.run_cmd(reset, {J.READER_ENV: ""})
                        self.assertEqual(code, 0, out)
                        self.assertEqual((len(self.state()["calls"]), self.state()["bugs"]), (12, {}) if was is None else (0, kept["bugs"]))
                        self.assertEqual(e.arm_desk(off=False)[0], 0)
            self.cap = None

            # the queue home lost in mid-activation: no standalone read, and the pairing finishes once it is back
            fresh()
            with patch.object(J, "ref_call", lost_answer):
                self.assertEqual(e.desk_cmd()[0], 3)
            half, qtext = self.state(), e.qcfg.read_text(encoding="utf-8")
            e.state["queue_on"] = False
            e.qcfg.unlink()
            code, out = e.desk_cmd()
            e.state["queue_on"] = True
            e.qcfg.write_text(qtext, encoding="utf-8")
            self.assertEqual((code, self.state()), (3, half), out)
            with patch.object(J.Desk, "pass_once", lambda *_: "stub"):
                self.assertEqual(e.desk_cmd()[0], 0)
            self.assertEqual(self.state()["desk"]["last"], half["bootstrap"])

            # a file under live/ for a key the core gives no live layer is ignored, as config_read ignores it
            stray = e.cfg / ops.common.LIVE / "helm/logbook-repo"
            stray.parent.mkdir(parents=True, exist_ok=True)
            stray.symlink_to(self.root / "missing-stray")
            J._check_key_files(ops.OPS, "helm/logbook-repo")
            stray.unlink()

            # a reply of the wrong shape is the reader's exit 3, never a traceback
            with patch.object(J, "council", side_effect=AttributeError("'str' object has no attribute 'get'")):
                self.assertEqual(J.read_pass(ops.OPS, self.js, self.store)[1], 3)

            # a marker that is no id: refused, the file as it was
            path.write_text(json.dumps(dict(s28, bootstrap="x")), encoding="utf-8")
            self.assertEqual(e.desk_cmd()[0], 3)
            self.assertEqual(self.state()["bootstrap"], "x")

            # the way out the refusal names keeps a whole ledger that was never paired
            fresh()
            self.assertTrue(self.js.bootstrap(self.store, None).ok)
            self.assertEqual(e.arm_desk(off=True)[0], 0)
            code, out = e.run_cmd(reset, {J.READER_ENV: ""})
            self.assertEqual(code, 0, out)
            self.assertIn("existing ledger preserved", out)
            st = self.state()
            self.assertEqual({k: st[k] for k in keep}, {k: s28[k] for k in keep})
            self.assertEqual(st["desk"]["last"], self.js.get(self.store).row["last"])

            # one that does not read is kept beside the new one, byte for byte
            torn, had = '{"log": "torn', set(self.logs.glob("ops-judge.json.lost-*"))
            path.write_text(torn, encoding="utf-8")
            code, out = e.run_cmd(reset, {J.READER_ENV: ""})
            self.assertEqual(code, 0, out)
            aside = [p for p in self.logs.glob("ops-judge.json.lost-*") if p not in had]
            self.assertEqual([p.read_text(encoding="utf-8") for p in aside], [torn])
            self.assertIn(str(aside[0]), out)

    def test_s43_landing_standalone_exits_and_messages(self):
        dry = SimpleNamespace(limit=False, dry_run=True, read=False, check_read=False, reset=False)
        with self.s43_env() as e:
            e.state["queue_on"] = False
            e.qcfg.unlink()
            path = self.logs / "ops-judge.json"
            real_host = patch.object(ops, "ops_host", lambda: ops.desk_gate_lib.ops_host(ops.common))
            real_gate = patch.object(ops, "desk_gate", lambda: ops.desk_gate_lib.gate(ops.common, ops.desk_refusal(), ops.ops_host()))
            with real_host, real_gate:
                live_read = ops.common.config_read
                with patch.object(ops.common, "config_read", lambda k: (["other-host"], None) if k == "lighthouse/ops-host" else live_read(k)):
                    self.assertEqual(e.desk_cmd()[0], 2, "another host, standalone")
                self.reg["roles"] = {"desk": []}
                self.assertEqual(e.desk_cmd()[0], 2, "role closed, standalone")
                self.reg.pop("roles", None)

            path.write_text("{torn", encoding="utf-8")
            self.assertEqual(e.desk_cmd()[0], 3, "armed and torn")
            self.assertEqual(e.arm_desk(off=True)[0], 0)
            code, out = e.desk_cmd()
            self.assertEqual(code, 0, out)
            self.assertIn("off:", out)
            self.assertEqual(path.read_text(encoding="utf-8"), "{torn")
            self.assertEqual(e.arm_desk(off=False)[0], 0)

            path.write_text(json.dumps({"log": LOG, "calls": [], "bugs": {}, "owed": {}}), encoding="utf-8")
            saved = dict(self.reg["repos"])
            live_read = ops.common.config_read
            no_login = lambda k: (["a team"], None) if k == "helm/mention" else live_read(k)
            with patch.object(ops.common, "owner_login", lambda *_: None), patch.object(ops.common, "config_read", no_login):
                self.assertEqual(e.run_cmd(dry, {J.READER_ENV: ""})[0], 3, "a target cloned here still needs the login")
                self.reg["repos"] = {}
                try:
                    self.assertEqual(e.run_cmd(dry, {J.READER_ENV: ""})[0], 0, "--dry-run with nothing to judge")
                    self.assertEqual(e.desk_cmd()[0], 0, "the standalone pass with nothing to judge")
                finally:
                    self.reg["repos"] = saved

            # the switch says which fault it met: a lock's file that does not open is no busy switch
            self.assertEqual(e.arm_desk(off=True)[0], 0)
            lock = self.logs / "ops-arm.lock"
            lock.unlink()
            lock.mkdir()   # opening it for append fails for every login, root too
            try:
                code, out = e.arm_desk(off=False)
            finally:
                lock.rmdir()
            self.assertEqual(code, 2, out)
            self.assertIn(str(lock), out)
            self.assertNotIn("busy", out)

            store = SimpleNamespace(as_desk=True)
            with patch.object(J, "ref_call", lambda *a, **k: (3, {"kind": "torn"}, "torn: not a row")):
                with self.assertRaises(self.js.JudgeError) as got:
                    J._CliJS(ops.OPS, self.js).get(store)
            self.assertEqual(str(got.exception), "torn: not a row")

    def test_s43_landing_reader_waits_quietly_for_a_desk_that_never_started(self):
        def has_ref():
            return subprocess.run(["git", "--git-dir=%s" % self.bare, "rev-parse", "-q", "--verify", self.js.REF],
                                  capture_output=True, env=self.qenv).returncode == 0

        with self.s43_env() as e:   # the real dispatch-queue answers every read below, bar where a patch says so
            c, calls, _, _ = self.make_council(handlers={"codex": "VERDICT: live"})
            path = self.logs / "ops-judge.json"
            path.unlink()
            self.qgit("update-ref", "-d", self.js.REF)
            self.assertEqual(e.arm_desk(off=True)[0], 0)
            code, out = e.desk_cmd()
            self.assertEqual((code, has_ref(), path.exists()), (0, False, False), out)
            code, out = e.mac_cmd(c, admit_fn=e.admit)
            self.assertEqual(code, 0, out)
            self.assertIn("the desk has not started the exchange", out)
            self.assertEqual((len(out.splitlines()), has_ref()), (1, False), out)

            # a home that does not answer, or one that holds a ref that does not parse, is never read as an absent ref
            away = self.bare.with_name("away.git")
            self.bare.rename(away)
            try:
                code, out = e.mac_cmd(c, admit_fn=e.admit)
            finally:
                away.rename(self.bare)
            self.assertEqual(code, 3, out)
            self.assertIn("unread: unread:", out)
            self.plant(b"{torn")
            code, out = e.mac_cmd(c, admit_fn=e.admit)
            self.assertEqual(code, 3, out)
            self.assertIn("unread: torn:", out)
            self.qgit("update-ref", "-d", self.js.REF)

            # the first armed pass creates the ref and offers; the reader then sees the question
            self.assertEqual(e.arm_desk(off=False)[0], 0)
            code, out = e.desk_cmd()
            self.assertEqual((code, self.js.get(self.store).row["state"]), (0, "ask"), out)

            # a ref that goes between the reader's take and its next look is an error, and no vendor starts
            def gone_after_take(o, verb, *a, **k):
                got = e.fast_ref(o, verb, *a, **k)
                if verb == "take":
                    self.assertEqual(got[0], 0, got)
                    self.qgit("update-ref", "-d", self.js.REF)
                return got

            with patch.object(J, "ref_call", gone_after_take):
                code, out = e.mac_cmd(c, admit_fn=e.admit)
            self.assertEqual((code, calls, has_ref()), (3, [], False), out)
            self.assertIn("absent:", out)

            # lost after activation: the desk's own exit 3, and it is never made again
            before = path.read_text(encoding="utf-8")
            code, out = e.desk_cmd()
            self.assertEqual((code, has_ref(), path.read_text(encoding="utf-8")), (3, False, before), out)
            self.assertIn("is not there", out)

            # a first activation whose ref went before it was read back: refused as over a torn one, the file as it was
            path.unlink()

            def lost_race(o, verb, *a, **k):
                return (0, {"word": "lost", "sha": "", "row": {}}, "") if verb == "bootstrap" else e.fast_ref(o, verb, *a, **k)

            with patch.object(J, "ref_call", lost_race):
                code, out = e.desk_cmd()
            self.assertEqual((code, path.exists()), (3, False), out)
            self.assertIn("desk ledger missing", out)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
