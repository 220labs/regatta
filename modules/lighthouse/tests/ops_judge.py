"""`ops judge`'s cases (issue-loop S28), over a real scratch repository: the step's six by name, then each wall. GitHub and
the vendors are strict stand-ins: a read nobody expects fails the case."""
import calendar
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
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
J, L, GH_WRITE, LAND_LOCK = ops.ops_judge, ops.ops_land, ops.gh_write, ops.land_lock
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
        with patch.object(ops, "stands_off", lambda verb: 2):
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


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
