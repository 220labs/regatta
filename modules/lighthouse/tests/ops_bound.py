"""`ops bound`'s cases (backlog-flow S3): each case the step names, and each hard rule of lib/ops_bound.py's header. GitHub
is a strict stand-in: a read nobody expects fails the case."""
import contextlib
import copy
import io
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, unquote, urlsplit

OPS, ROOT = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(OPS.parents[2] / "regatta/tests"))
import own_config  # noqa: E402
own_config.own(ROOT, "ops_bound.sh")
sys.path.insert(0, str(OPS.parent.parent / "lib"))
import find_core  # noqa: E402
sys.path.insert(0, find_core.hooks())
import common  # noqa: E402

ops = common.load_source("ops_for_bound", str(OPS))
B = ops.ops_bound
BOT, STRANGER = "acct-bot", "acct-else"
DAY = 86400
T0 = 1_800_000_000   # the arming, unless a case says otherwise
iso = ops.iso


class Bound(unittest.TestCase):
    def setUp(self):
        self.now, self.issues, self.comments, self.events, self.pulls = T0, {}, {}, {}, {}
        self.writes, self.reads, self.verdicts = [], [], []
        self.refuse, self.refuse_write, self.on_get, self.hits = None, None, None, None
        self.arm, self.armed_at, self.places = True, T0, {}
        self.cfg = {"lighthouse/bug-bound-floor": ["2"]}
        self.logbook, self.repos = "ex/log", {"demo": {"github": "ex/demo"}, "other": {"github": "ex/other"}, "log": {"github": "ex/log"}}
        self.logs = ROOT / self._testMethodName
        self.conf = self.logs / "config"
        ask = SimpleNamespace(LOGBOOK_KEY="helm/logbook-repo", logbook=lambda: (self.logbook, None))
        for obj, name, value in (
                (ops.common, "read_registry", lambda: ({"machine_account": BOT, "repos": self.repos}, False)),
                (ops.common, "host_name", lambda: "server"), (ops.common, "tool", lambda *_: "ask"),
                (ops.common, "config_read", lambda key: (["ex/log"] if key == "helm/logbook-repo" else self.cfg.get(key), None)),
                (ops.common, "note_logins", lambda: ({BOT}, None)), (ops.common, "LOG_DIR", self.logs),
                (ops.common, "CONFIG", self.conf), (B, "armed", self.bound_armed),
                (ops, "place_of", lambda key, reg: self.places.get(key) or ("ok" if key in reg["repos"] else ops.PLACE_GONE[0])),
                (ops, "repo_fenced", lambda *_: None), (ops, "helm_ask", lambda: (ask, None)),
                (ops, "armed", lambda: (self.arm, None if self.arm else "the desk is not armed")),
                (ops, "read_verdicts", lambda since: list(self.verdicts)), (ops, "append_verdicts", self.verdicts.extend),
                (B.ops_prune, "READERS", {}),   # no clone here: ops_prune_git.py has the prunes by a commit
                (ops, "gh_lines", self.lines), (ops, "gh_json", self.get), (ops, "gh_write", self.write)):
            p = patch.object(obj, name, value)
            p.start()
            self.addCleanup(p.stop)

    # ---- the stand-ins

    def bound_armed(self, _):
        return (self.armed_at, None) if self.armed_at else (None, "the bound is not armed")

    def issue(self, n, age=0, cls="A", labels=(), repo="demo", key=None, size="s", auto="yes", where="lib/x.py:3", imp=2, **kw):
        """Bug N filed AGE days before T0, its verdict's importance IMP (None: never judged)."""
        at, key = iso(T0 - age * DAY), key or "bug-%d" % n
        self.issues[n] = dict({
            "number": n, "repository_url": "https://api.github.com/repos/ex/log", "title": "%s: a fault [%s]" % (repo, key), "state": "open", "state_reason": None, "user": {"login": BOT},
            "labels": [{"name": x} for x in ("bug",) + tuple(labels)], "comments": 0, "created_at": at, "updated_at": at,
            "closed_at": None, "body": "Repo: %s\nWhere: %s\nFound: f\nClass: %s\nSize: %s\nAuto: %s\nReversible: yes\n"
            "Done means: d\nKey: %s\n\nIt fails." % (repo, where, cls, size, auto, key)}, **kw)
        if imp:
            self.verdict(n, imp)

    def verdict(self, n, imp, cost="s", held=()):
        self.verdicts.append({"ts": T0, "key": "log#%d" % n, "repo": "log", "number": n, "rung": 1, "held": list(held),
                              "labels": {"importance": str(imp), "cost": cost}})

    def fixed(self, n, days=1, cls="A", linked=True, **kw):
        """Bug N closed as completed DAYS days ago, its pull request 100+N linked in the closing comment."""
        self.issue(n, age=20, cls=cls, **kw)
        at = self.now - days * DAY
        self.pull(100 + n, at=at - 60)
        if linked:
            self.say(n, "Fixed in https://github.com/ex/demo/pull/%d" % (100 + n), at=at)
        self.issues[n].update(state="closed", state_reason="completed", closed_at=iso(at), updated_at=iso(at))

    def pull(self, num, at=None, title="a change", body="", ref="claude/h/2027-01-01-x", base="main", merged=True):
        self.pulls[num] = {"number": num, "title": title, "body": body, "merged": merged, "merged_at": iso(at or self.now) if merged else None,
                           "updated_at": iso(at or self.now),
                           "html_url": "https://github.com/ex/demo/pull/%d" % num, "head": {"ref": ref},
                           "base": {"ref": base, "repo": {"default_branch": "main"}}}

    def say(self, n, body, at=None, by=BOT):
        at = self.now if at is None else at
        self.comments.setdefault(n, []).append({
            "id": len(self.reads), "body": body, "user": {"login": by}, "created_at": iso(at), "updated_at": iso(at),
            "issue_url": "https://api.github.com/repos/ex/log/issues/%d" % n})
        self.issues[n].update(comments=len(self.comments[n]), updated_at=iso(at))

    def seen(self, n, at=None):
        at = self.now if at is None else at
        self.say(n, "Seen again: a run\n\nKey: bug-%d\nSeen: %s\n\nIt fails again." % (n, iso(at)), at=at)

    def read(self, path):
        self.reads.append(path)
        if self.refuse and re.search(self.refuse, path):
            raise ops.Refused("refused " + path)

    def lines(self, path, paginate=True):
        self.read(path)
        u = urlsplit(path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "repos/ex/log/issues":
            want = set(q["labels"].split(","))
            return copy.deepcopy([i for i in self.issues.values() if i["state"] == q["state"] and i["updated_at"] >= q.get("since", "")
                                  and want <= set(B.labels_of(i))])
        if u.path == "repos/ex/log/issues/comments":
            rows = sorted((c for cs in self.comments.values() for c in cs if c["updated_at"] >= q["since"]), key=lambda c: c["updated_at"])
            page = int(q["page"])
            return copy.deepcopy(rows[(page - 1) * 100:page * 100])
        if u.path in ("repos/ex/demo/pulls", "repos/ex/other/pulls"):   # the newest merge first
            rows = sorted(self.pulls.values() if "demo" in u.path else [], key=lambda p: p["updated_at"], reverse=True)
            size, at = int(q["per_page"]), int(q.get("page", 1))
            return copy.deepcopy(rows[(at - 1) * size:at * size])
        m = re.fullmatch(r"repos/ex/log/issues/(\d+)/(comments|events)", u.path)
        if m:
            return copy.deepcopy((self.comments if m[2] == "comments" else self.events).get(int(m[1]), []))
        if u.path == "repos/ex/demo/commits":
            return [{"sha": "a"}, {"sha": "b"}]
        raise AssertionError("unexpected GitHub read " + path)

    def get(self, path, jq=None):
        self.read(path)
        m = re.fullmatch(r"repos/ex/log/issues/(\d+)", path)
        if m:
            if self.on_get:
                self.on_get(int(m[1]))
            return copy.deepcopy(self.issues[int(m[1])])
        m = re.fullmatch(r"repos/ex/demo/pulls/(\d+)", path)
        if m:
            if int(m[1]) not in self.pulls:
                raise ops.Refused("gone", status=404)
            return copy.deepcopy(self.pulls[int(m[1])])
        if path.startswith("search/issues?"):
            if "is:open" in unquote(path):   # classify's count of the desk's open pull requests
                return {"items": [], "total_count": 0}
            size, page, since, last, key = re.search(r'per_page=(\d+)&page=(\d+)&.* merged:([\d-]+)\.\.([\d-]+) "([^"]+)"$',
                                                     unquote(path)).groups()
            # as GitHub's search: the text alone, never a branch, a page at a time
            got = [p for p in self.pulls.values() if key in p["title"] + " " + p["body"]
                   and since <= (p["merged_at"] or "")[:10] <= last] if self.hits is None else self.hits
            at = (int(page) - 1) * int(size)
            return {"items": [{k: p[k] for k in ("number", "title", "body")} for p in got[at:at + int(size)]], "total_count": len(got),
                    "incomplete_results": False}
        raise AssertionError("unexpected GitHub read " + path)

    def write(self, method, path, body):
        parts = path.split("/")
        n = int(parts[4])
        if self.refuse_write and re.search(self.refuse_write, method + " " + path):
            raise ops.Refused("gh exited 1: gh: Server Error (HTTP 502)")
        self.writes.append((method, "/".join(parts[4:]), body))
        i = self.issues[n]
        if parts[5:] == ["comments"]:
            return self.say(n, body["body"])
        if parts[5:6] == ["labels"]:
            have = B.labels_of(i)
            names = have + [x for x in body["labels"] if x not in have] if method == "POST" else [x for x in have if x != unquote(parts[6])]
            i["labels"] = [{"name": x} for x in names]
        else:
            assert method == "PATCH" and len(parts) == 5, path
            if body["state"] != i["state"]:
                self.events.setdefault(n, []).append({"event": "closed" if body["state"] == "closed" else "reopened",
                                                      "created_at": iso(self.now)})
            i.update(state=body["state"], state_reason=body.get("state_reason"),
                     closed_at=iso(self.now) if body["state"] == "closed" else None)
        i["updated_at"] = iso(self.now)

    # ---- what a case asserts

    def run_at(self, day, code=0):
        """The pass DAY days after the arming: {repo: its counts}, its rows."""
        self.now = T0 + int(day * DAY)
        counts, rows, summary, got = B.bound(ops.OPS, self.now)
        self.assertEqual(got, code, (summary, rows))
        self.summary = summary
        return {c["bound_of"]: c for c in counts}, rows

    def labels(self, n):
        return sorted(B.labels_of(self.issues[n]))

    def state(self, n):
        return self.issues[n]["state"], self.labels(n)

    def nothing(self, day=0, why="", code=3):
        _, rows = self.run_at(day, code)
        self.assertEqual((rows, self.writes), ([], []))
        self.assertIn(why, self.summary)

    # ---- the valve (R8)

    def test_over_the_bound_the_longest_unseen_move(self):
        for n, age in ((1, 3), (2, 9), (3, 5), (4, 1)):
            self.issue(n, age)
        counts, _ = self.run_at(0)
        self.assertEqual([self.labels(n) for n in (1, 2, 3, 4)], [["bug"], ["bug", "latent"], ["bug", "latent"], ["bug"]])
        self.assertEqual((counts["demo"]["live"], counts["demo"]["bound"], counts["demo"]["over"]), (4, 2, 2))
        text = self.comments[2][0]["body"]
        self.assertIn("4 live bugs the fixer may take, over its bound of 2", text)
        self.assertRegex(text, r"<!-- ops-bound: moved %s -->$" % iso(self.now))
        self.assertEqual(self.run_at(0.1)[0]["demo"]["over"], 0)   # at the bound, nothing more moves
        self.assertEqual(len(self.writes), 4)

    def test_a_sighting_orders_the_valve(self):
        for n, age in ((1, 30), (2, 9), (3, 5)):
            self.issue(n, age)
        self.seen(1, T0 - 3600)
        self.run_at(0)
        self.assertEqual([self.labels(n)[1:] for n in (1, 2, 3)], [[], ["latent"], []])

    def test_a_bug_a_person_reopened_is_seen_then(self):
        for n, age in ((1, 40), (2, 10), (3, 9)):
            self.issue(n, age)
        self.events[1] = [{"event": "reopened", "created_at": iso(T0 - 60)}]
        _, rows = self.run_at(0)
        self.assertEqual([(r["event"], r.get("why")) for r in rows], [("left", "reopened since it was last seen")])
        self.assertFalse(self.writes)
        self.run_at(0.1)
        self.assertEqual([self.labels(n) for n in (1, 2, 3)], [["bug"], ["bug", "latent"], ["bug"]])

    def test_a_proved_fix_reopened_is_seen_then(self):
        self.fixed(1)
        self.run_at(0)
        self.issue(1, 40)   # open again, an hour on
        self.events[1] = [{"event": "reopened", "created_at": iso(T0 + 3600)}]
        self.issue(2, 10)
        self.issue(3, 9)
        self.run_at(0.1)
        self.run_at(0.2)
        self.assertEqual([self.labels(n) for n in (1, 2, 3)], [["bug"], ["bug", "latent"], ["bug"]])

    def test_a_bug_resting_after_a_failure_gives_its_place(self):
        for n, age in ((1, 40), (2, 30), (3, 20)):
            self.issue(n, age)
        self.refuse = "issues/1/events"
        self.run_at(0, code=3)
        self.refuse = None
        self.run_at(0.05)
        self.assertEqual([self.labels(n) for n in (1, 2, 3)], [["bug"], ["bug", "latent"], ["bug"]])

    def test_an_edited_bug_waits_for_its_new_verdict(self):
        for n, age in ((1, 40), (2, 30), (3, 20)):
            self.issue(n, age)
            self.verdicts[-1]["body_sha"] = ops.body_sha(self.issues[n]["body"])
        self.issues[1]["body"] += "\nIt also loses data."
        self.run_at(0)
        self.assertEqual([self.labels(n) for n in (1, 2, 3)], [["bug"], ["bug", "latent"], ["bug"]])

    def test_a_latent_label_taken_off_counts_once(self):
        """In a quiet logbook the comment of the move is read again each pass: the removal keeps the time it was seen."""
        for n, age in ((1, 40), (2, 10), (3, 9)):
            self.issue(n, age)
        self.run_at(0)
        self.assertEqual(self.labels(1), ["bug", "latent"])
        self.issues[1].update(labels=[{"name": "bug"}], updated_at=iso(T0 + 1800))
        self.issues[2].update(labels=[{"name": "bug"}, {"name": "latent"}])
        for hour in range(1, 7):
            self.run_at(hour / 24)
        self.assertEqual(B.load_state(ops.OPS, "ex/log")["back"]["1"], T0 + 3600)

    def test_the_floor(self):
        self.cfg = {}
        for n in range(1, 42):
            self.issue(n, age=n)
        counts, _ = self.run_at(0)
        self.assertEqual((counts["demo"]["bound"], counts["demo"]["over"]), (40, 1))
        self.assertEqual([n for n in self.issues if "latent" in self.labels(n)], [41])

    def test_the_fixes_widen_the_bound(self):
        for n in range(1, 5):
            self.issue(n, age=n)
        for n in (11, 12, 13):
            self.fixed(n)
        counts, _ = self.run_at(0)
        self.assertEqual((counts["demo"]["fixed"], counts["demo"]["bound"], counts["demo"]["over"]), (3, 3, 1))
        self.assertEqual(self.labels(11), ["bug", "fixed"])
        self.assertEqual(self.run_at(14.5)[0]["demo"]["bound"], 2)   # out of the window

    def test_a_class_b_or_a_held_fix_leaves_the_bound(self):
        for n in (11, 12, 13):
            self.fixed(n, cls="B")
        self.fixed(14, size="m")
        counts, _ = self.run_at(0)
        self.assertEqual((counts["demo"]["fixed"], counts["demo"]["bound"]), (0, 2))
        self.assertEqual(self.labels(11), ["bug", "fixed"])

    def test_a_held_bug_over_the_bound_stays(self):
        self.issue(1, 50, size="m")
        self.issue(2, 50, imp=4)
        self.issue(3, 50, imp=None)
        self.verdict(3, 2, held=["secrets"])
        self.issue(4, 50, imp=None)
        self.verdict(4, 2, cost="l")
        self.issue(5, 50, auto="no")
        for n in (6, 7):
            self.issue(n, 1)
        counts, _ = self.run_at(0)
        self.assertEqual((counts["demo"]["live"], counts["demo"]["held"]), (2, 5))
        self.assertEqual([self.labels(n) for n in range(1, 8)], [["bug", "held"]] * 5 + [["bug"]] * 2)

    def test_a_bug_in_hand_counts_and_is_not_moved(self):
        self.issue(1, 9, labels=["ops:auto"])
        self.issue(2, 8, labels=["ops:takeable"])
        self.issue(3, 7)
        self.run_at(0)
        self.assertEqual([self.labels(n)[-1] for n in (1, 2, 3)], ["ops:auto", "ops:takeable", "latent"])

    def test_a_bug_ops_land_follows_is_in_hand(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        self.logs.mkdir()
        (self.logs / "ops-land.json").write_text(json.dumps({"bugs": {"log#1": {"state": "landed", "hand": True}}}))
        self.run_at(20)
        self.assertEqual(self.state(1)[0], "open")
        (self.logs / "ops-land.json").write_text(json.dumps({"bugs": {"log#1": {"state": "gone"}}}))
        self.run_at(20.1)
        self.assertEqual(self.state(1)[0], "closed")

    def test_an_importance_nobody_read_moves_nothing(self):
        for n in (1, 2, 3, 4):
            self.issue(n, 90 - n, imp=None if n == 1 else 5 if n == 2 else 2)
        self.verdicts.append({"ts": T0, "key": "log#2", "repo": "log", "number": 2, "rung": None, "labels": None})   # errored since
        self.issue(5, 90, labels=["latent"], imp=None)   # a person's
        counts, _ = self.run_at(0)
        self.assertEqual((counts["demo"]["live"], counts["demo"]["over"]), (4, 2))
        self.run_at(20)
        self.assertEqual([self.state(n) for n in (1, 2, 5)], [("open", ["bug"])] * 2 + [("open", ["bug", "latent"])])
        self.assertEqual([self.state(n)[0] for n in (3, 4)], ["closed"] * 2)

    def test_a_failed_attempt_is_held_and_takes_no_room(self):
        for n in (1, 2, 3):
            self.issue(n, 40, labels=["ops:auto", "ops:failed"])
        for n in (4, 5):
            self.issue(n, 1)
        counts, _ = self.run_at(0)
        self.assertEqual((counts["demo"]["live"], counts["demo"]["held"], counts["demo"]["over"]), (2, 3, 0))
        self.assertEqual(self.labels(1), ["bug", "held", "ops:auto", "ops:failed"])
        self.assertEqual(self.labels(4), ["bug"])
        self.run_at(28)
        self.assertEqual(self.state(1)[0], "closed")

    def test_the_bound_is_a_repos_own(self):
        for n in (1, 2, 3):
            self.issue(n, n)
        for n in (4, 5):
            self.issue(n, 40, repo="other")
        counts, _ = self.run_at(0)
        self.assertEqual((counts["demo"]["over"], counts["other"]["over"]), (1, 0))
        self.assertEqual(self.labels(5), ["bug"])

    # ---- what is unread moves nothing (R10)

    def test_a_read_that_fails_changes_nothing(self):
        for n in (1, 2, 3):
            self.issue(n, 40)
        self.issue(4, 40, cls="B", labels=["latent"])
        for part in ("state=open", "state=closed", "issues/comments"):
            with self.subTest(part=part):
                self.refuse = part
                self.nothing(30, "refused")
        self.refuse = None
        self.cfg["lighthouse/bug-latent-days"] = ["soon"]
        self.nothing(30, "bug-latent-days does not read")

    def test_a_close_nobody_asked_about_holds_its_repo(self):
        for n in (1, 2, 3):
            self.issue(n, 40)
        self.issue(4, 40, cls="B", labels=["latent"])
        self.fixed(11)
        self.refuse = "pulls/111"
        counts, rows = self.run_at(0, code=3)
        self.assertEqual([counts["demo"][k] for k in ("fixed", "bound", "over")], [None] * 3)
        self.assertEqual([r["event"] for r in rows], ["unread"])
        self.assertFalse(self.writes)
        self.assertIn("bound unread", B.line(counts["demo"]))

    def test_more_closes_than_a_pass_asks_about(self):
        self.cfg["lighthouse/bug-bound-floor"] = ["0"]
        self.issue(1, 40)
        for n in range(11, 11 + B.SEARCH_MAX + 1):
            self.fixed(n)
        self.assertIsNone(self.run_at(0)[0]["demo"]["bound"])
        self.assertEqual(self.run_at(0.1)[0]["demo"]["bound"], B.SEARCH_MAX + 1)

    def test_the_comments_go_on_past_a_pass(self):
        for n in (1, 2, 3):
            self.issue(n, 40)
        for k in range(150):
            self.seen(1, T0 - 5 * DAY + k)
        with patch.object(B, "COMMENT_PAGES", 1):
            self.nothing(0, "go on past", code=0)
        self.run_at(0.1)
        self.assertEqual(self.labels(1), ["bug"])   # its newest sighting was on the second page

    def test_a_repo_whose_closes_never_read_stops_itself_alone(self):
        for n in range(1, 5):
            self.issue(n, n)
        for n in range(21, 21 + B.SEARCH_MAX + 5):
            self.fixed(n, repo="other", days=2)
        self.fixed(11)
        self.refuse = "repo%3Aex%2Fother"
        counts, _ = self.run_at(0, code=3)
        self.assertEqual((counts["demo"]["over"], counts["other"]["over"]), (2, None))

    def test_closes_that_never_read_give_way_to_the_others(self):
        self.repos.update({"r%d" % k: {"github": "ex/r%d" % k} for k in range(5)})
        for k in range(5):
            for j in range(3):
                self.fixed(20 + 3 * k + j, days=2, repo="r%d" % k, linked=False)
        self.fixed(11)
        real = self.lines
        with patch.object(ops, "gh_lines", lambda path, paginate=True: [] if re.match(r"repos/ex/r\d/pulls", path) else real(path, paginate)):
            self.refuse = "^search/"
            self.assertIsNone(self.run_at(0, code=3)[0]["demo"]["bound"])
            counts, _ = self.run_at(0.05, code=3)
        self.assertEqual((counts["demo"]["fixed"], counts["r0"]["bound"]), (1, None))

    def test_a_close_that_failed_is_tried_again_beside_one_just_asked(self):
        self.fixed(11, linked=False)   # no proof: asked, and left for the day
        self.fixed(12)
        self.refuse = "pulls/112"
        self.assertIsNone(self.run_at(0, code=3)[0]["demo"]["bound"])
        self.refuse = None
        self.assertEqual(self.run_at(0.05)[0]["demo"]["fixed"], 1)

    def test_a_repo_github_will_not_search_is_unread(self):
        for n in range(1, 5):
            self.issue(n, n)
        for n in range(5, 9):
            self.issue(n, n, repo="other")
        self.issue(9, 90, repo="other", cls="B", labels=["latent"])
        self.issue(10, 90, cls="B", labels=["latent"])
        self.fixed(21, repo="other", linked=False)
        self.armed_at = T0 - 20 * DAY

        def get(path, jq=None):
            if path.startswith("search/"):
                raise ops.Refused("no", status=422, body={"errors": [{"message": "The listed repositories cannot be searched"}]})
            return self.get(path, jq)
        with patch.object(ops, "gh_json", get):
            counts, _ = self.run_at(0, code=3)
        self.assertEqual([counts["other"][k] for k in ("fixed", "bound", "over")], [None] * 3)
        self.assertEqual([n for n in range(1, 9) if "latent" in self.labels(n)], [3, 4])   # demo's alone move
        self.assertEqual([self.state(n)[0] for n in (9, 10)], ["open", "closed"])          # and expire

    def test_a_confidential_logbook_under_a_second_key(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        self.repos["zlog"] = {"github": "ex/log"}
        self.places["zlog"] = "in a confidential scope"
        self.nothing(60, "confidential", code=0)

    def test_a_confidential_logbook_is_untouched(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        self.places["log"] = "in a confidential scope"
        self.nothing(60, "confidential", code=0)
        self.assertFalse(self.reads)
        with patch.object(ops, "repo_fenced", lambda *_: "fenced"):
            self.nothing(60, "fenced")
        self.assertFalse(self.reads)

    def test_a_fenced_repos_bug_is_neither_touched_nor_named(self):
        self.issue(1, 90, cls="B", labels=["latent"], repo="other")
        self.issue(2, 90, cls="B", labels=["latent"], repo="gone")
        self.places = {"other": ops.PLACE_GONE[-1]}
        self.assertEqual(self.run_at(60), ({}, []))
        self.assertFalse(self.writes)

    def test_a_bug_changed_since_the_list_is_left(self):
        for n in (1, 2, 3):
            self.issue(n, n)
        self.on_get = lambda n: self.issues[n].update(updated_at=iso(self.now + 1))
        _, rows = self.run_at(0)
        self.assertEqual([(r["event"], r["what"]) for r in rows], [("left", "moved")])
        self.assertFalse(self.writes)

    # ---- unarmed

    def test_unarmed_it_says_what_it_would_do_once(self):
        for n in (1, 2, 3):
            self.issue(n, 40)
        self.issue(4, 90, cls="B")
        for self.arm, self.armed_at in ((False, T0), (True, None)):
            with self.subTest(desk=self.arm):
                (self.logs / "ops-bound.json").unlink(missing_ok=True)
                counts, rows = self.run_at(40)
                self.assertIn(("would", "moved"), [(r["event"], r["what"]) for r in rows])
                self.assertFalse(counts["demo"]["armed"])
                self.assertEqual(self.run_at(40.1)[1], [])
                self.assertIn("moved", [r["what"] for r in B.bound(ops.OPS, self.now, write=False)[1]])   # the report says all
        self.assertFalse(self.writes)
        self.assertNotIn("expired", [r["what"] for r in rows])   # no arming, no clock

    def test_the_report_writes_not_even_its_state(self):
        self.issue(1, 90, cls="B")
        B.bound(ops.OPS, self.now, write=False)
        self.assertFalse(self.writes or self.logs.exists())

    def test_a_week_of_takeable_filings_is_counted(self):   # S5: helm's starter follows it
        for n, age in ((1, 0), (2, 6), (3, 8), (4, 13)):
            self.issue(n, age)
        self.issue(5, 1, cls="B")
        self.issue(6, 1, labels=["held"])
        self.issue(7, 3)
        self.issues[7].update(state="closed", state_reason="completed", closed_at=iso(T0 - DAY), updated_at=iso(T0 - DAY))
        counts, _ = self.run_at(0)
        self.assertEqual((counts["demo"]["filed_week"], counts["demo"]["filed"]), (3, 5))
        self.cfg["lighthouse/bug-bound-days"] = ["6"]   # closes read for six days alone: no week's count
        self.assertIsNone(self.run_at(0.1)[0]["demo"]["filed_week"])

    def test_a_rider_of_a_fix_under_way_does_not_expire(self):   # S5: a latent rider has no label that says so
        for n in (1, 2, 3):
            self.issue(n, 90, cls="B", labels=["latent"])
        self.issue(4, 1)
        self.now = T0 + 13 * DAY
        text = "Riders: x\n\n<!-- helm-riders: claude/h/2027-01-13-bl-bug-4-x -->\nRider: %s#%d [bug-%d]"
        self.say(4, text % ("ex/log", 1, 1))
        self.say(4, text % ("ex/other", 2, 2))
        self.say(4, text % ("ex/log", 3, 3), by="stranger")
        self.run_at(20)
        self.assertEqual([self.state(n)[0] for n in (1, 2, 3)], ["open", "closed", "closed"])
        self.assertEqual(self.labels(1), ["bug", "latent"])   # no sighting: it is not put back
        self.run_at(27.1)
        self.assertEqual(self.state(1)[0], "closed")

    # ---- the latent expiry (R9)

    def test_a_moved_bug_stays_14_days_more(self):
        for n in (1, 2, 3):
            self.issue(n, 20 if n == 1 else 1)
        self.run_at(20)
        self.assertEqual(self.state(1), ("open", ["bug", "latent"]))
        self.run_at(33.9)
        self.assertEqual(self.state(1)[0], "open")
        counts, _ = self.run_at(34)
        self.assertEqual(self.state(1), ("closed", ["bug", "expired", "latent"]))
        self.assertEqual(self.issues[1]["state_reason"], "not_planned")
        text = self.comments[1][-1]["body"]
        for part in ("not seen for 14 days", "54 days ago", "0 `Seen again` comments", "2 commits on `lib/x.py`"):
            self.assertIn(part, text)
        self.assertEqual(counts["demo"]["bound"], 2)
        self.assertEqual(self.run_at(34.1)[0]["demo"]["bound"], 2)   # an expiry leaves the bound as it was
        self.assertEqual(self.verdicts[-1]["forgotten"], 1)

    def test_the_clock_starts_at_the_arming(self):
        self.issue(1, 300, cls="B", labels=["latent"])
        self.run_at(13.9)
        self.assertEqual(self.state(1)[0], "open")
        self.run_at(14)
        self.assertEqual(self.state(1)[0], "closed")

    def test_a_sighting_beats_an_expiry(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        self.run_at(1)
        self.on_get = lambda n: self.on_get and (setattr(self, "on_get", None), self.seen(n))
        _, rows = self.run_at(20)   # seen between the list and the write
        self.assertEqual([r["event"] for r in rows], ["left"])
        self.assertEqual(self.run_at(30)[1], [])
        self.assertEqual(self.state(1), ("open", ["bug", "latent"]))   # class B: latent still, its clock reset
        self.run_at(34)
        self.assertEqual(self.state(1)[0], "closed")

    def test_a_bug_seen_as_the_desk_closed_it_opens_again(self):
        self.issue(1, 90, labels=["latent"])
        self.run_at(1)
        self.run_at(20)
        self.assertEqual(self.state(1)[0], "closed")
        self.seen(1)
        self.run_at(20.05)
        self.assertEqual(self.state(1), ("open", ["bug"]))
        self.run_at(30)
        self.assertEqual(self.state(1), ("open", ["bug"]))

    def test_a_sighting_between_the_read_and_the_close(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        self.run_at(1)
        real = self.write

        def write(method, path, body):   # posted after the desk read the comments, before its close
            if method == "PATCH" and body["state"] == "closed":
                self.now += 5
                self.seen(1)
                self.now += 5
            real(method, path, body)
        with patch.object(ops, "gh_write", write):
            self.run_at(20)
        self.assertEqual(self.state(1)[0], "closed")
        self.run_at(20.05)
        self.assertEqual(self.state(1), ("open", ["bug", "latent"]))

    def test_a_fix_that_takes_a_rider_between_the_read_and_the_close(self):   # S5: the marker is on the lead
        for n in (1, 2):
            self.issue(n, 90, cls="B", labels=["latent"])
        self.issue(4, 1)
        self.run_at(1)
        real = self.write

        def write(method, path, body):
            if method == "PATCH" and body["state"] == "closed" and path.endswith("/1"):
                self.now += 5
                self.say(4, "Riders: x\n\n<!-- helm-riders: claude/h/2027-01-13-bl-bug-4-x -->\nRider: ex/log#1 [bug-1]")
                self.now += 5
            real(method, path, body)
        with patch.object(ops, "gh_write", write):
            self.run_at(20)
        self.assertEqual([self.state(n)[0] for n in (1, 2)], ["closed", "closed"])
        for at in (20.05, 21):
            self.run_at(at)
            self.assertEqual([self.state(n)[0] for n in (1, 2)], ["open", "closed"])
        self.assertEqual(self.labels(1), ["bug", "latent"])

    def test_a_moved_bug_a_fix_takes_as_it_expires_stays_latent(self):   # a ride is no sighting: nothing moves out for it
        for n in (1, 2, 3):
            self.issue(n, 90 - n)
        self.issue(4, 1)
        for at in (0.1, 5, 10, 14):
            self.run_at(at)
        self.assertEqual(self.labels(1), ["bug", "latent"])
        real = self.write

        def write(method, path, body):
            if method == "PATCH" and body["state"] == "closed" and path.endswith("/1"):
                self.now += 5
                self.say(4, "Riders: x\n\n<!-- helm-riders: claude/h/2027-01-13-bl-bug-4-x -->\nRider: ex/log#1 [bug-1]")
                self.now += 5
            real(method, path, body)
        with patch.object(ops, "gh_write", write):
            self.run_at(14.2)
        self.assertEqual(self.state(1)[0], "closed")
        for at in (14.3, 14.4):
            self.run_at(at)
            self.assertEqual((self.state(1), self.state(3)), (("open", ["bug", "latent"]), ("open", ["bug"])))

    def test_an_answer_that_is_no_issue_stops_the_pass_and_says_so(self):
        for n in (1, 2, 3, 4):
            self.issue(n, n)
        self.on_get = lambda n: n == 3 and self.issues.pop(3)
        counts, rows = self.run_at(0, code=3)
        self.assertEqual((counts, [r["event"] for r in rows]), ({}, ["moved"]))
        self.assertIn("stopped: KeyError", self.summary)

    def test_a_label_put_on_as_the_desk_closes_keeps_the_bug(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        self.run_at(1)
        real = self.write

        def write(method, path, body):
            real(method, path, body)
            if path.endswith("/labels"):
                self.issues[1]["labels"].append({"name": "ops:auto"})
        with patch.object(ops, "gh_write", write):
            _, rows = self.run_at(20)
        self.assertEqual(self.state(1), ("open", ["bug", "latent", "ops:auto"]))
        self.assertEqual([r["event"] for r in rows], ["left"])

    def test_a_bug_edited_before_its_label(self):
        self.issue(1, 1, cls="B")
        self.issue(2, 1, cls="B")
        self.on_get = lambda n: n == 1 and self.issues[2].update(updated_at=iso(self.now + 1))
        self.run_at(0)
        self.assertEqual([self.labels(n) for n in (1, 2)], [["bug", "latent"], ["bug"]])

    def test_a_latent_limit_past_what_a_closed_bug_is_kept(self):
        self.cfg["lighthouse/bug-latent-days"] = ["100"]
        for n in (1, 2, 3):
            self.issue(n, n)
        for day in range(0, 100, 9):
            self.run_at(day)
            self.seen(1)   # the comments' cursor goes on past the move's marker
        self.assertEqual(self.state(3)[0], "open")
        self.run_at(100)
        self.assertEqual(self.state(3)[0], "closed")

    def test_a_close_that_does_not_read_back(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        self.run_at(1)
        self.refuse_write = "^PATCH"
        _, rows = self.run_at(20, code=3)
        self.assertEqual(rows[-1]["event"], "error")
        self.refuse_write = None
        self.assertEqual(self.run_at(20.1)[1], [])   # its own day's rest
        self.run_at(21.1)
        self.assertEqual(self.state(1)[0], "closed")
        self.assertEqual(len(self.comments[1]), 1)

    # ---- the held expiry (R19)

    def test_a_held_bug_expires_at_28_days(self):
        self.issue(1, 90, size="m", labels=["held"], imp=3)
        self.issue(2, 90, size="m", labels=["held"], imp=4)
        self.issue(3, 90, size="m", labels=["held"], imp=None)
        self.run_at(27.9)
        self.assertEqual(self.state(1)[0], "open")
        self.run_at(28)
        self.assertEqual(self.state(1), ("closed", ["bug", "expired", "held"]))
        self.run_at(40)
        self.assertEqual([self.state(n)[0] for n in (2, 3)], ["open", "open"])

    def test_a_sighting_restarts_a_held_bugs_clock(self):
        self.issue(1, 90, size="m", labels=["held"], imp=3)
        self.seen(1, T0 + 20 * DAY)
        self.run_at(47)
        self.assertEqual(self.state(1), ("open", ["bug", "held"]))
        self.run_at(48)
        self.assertEqual(self.state(1)[0], "closed")

    def test_held_days_off(self):
        self.cfg["lighthouse/bug-held-days"] = ["off"]
        self.issue(1, 90, size="m", labels=["held"], imp=3)
        self.run_at(400)
        self.assertEqual(self.state(1)[0], "open")

    def test_a_label_is_first_and_a_class_4_bug_of_class_b_is_held(self):
        self.issue(1, 90, cls="B", imp=4)
        self.issue(2, 90, cls="B")
        self.run_at(60)
        self.assertEqual([self.state(n) for n in (1, 2)], [("open", ["bug", "held"]), ("open", ["bug", "latent"])])
        self.run_at(60.1)
        self.assertEqual([self.state(n)[0] for n in (1, 2)], ["open", "closed"])

    def test_a_later_verdict_holds_a_moved_bug(self):
        self.issue(1, 9, labels=["latent"])
        self.run_at(0)
        self.verdict(1, 4)
        self.run_at(1)
        self.run_at(1.1)
        self.assertEqual(self.labels(1), ["bug", "held"])

    # ---- fixed (R18)

    def test_a_changed_file_alone_never_proves_a_fix(self):
        self.fixed(11, linked=False)   # its pull request names no key, and the search finds it by nothing
        self.hits = [self.pulls[111]]
        counts, _ = self.run_at(0)
        self.assertEqual((self.labels(11), counts["demo"]["fixed"]), (["bug"], 0))

    def test_a_pull_request_that_names_the_key(self):
        for n, kw in ((11, {"title": "Fix [bug-11]"}), (12, {"body": "Covers: issue [bug-12]"}), (15, {"body": "Lead: ex/log#15 [bug-15]"}), (13, {"ref": "claude/h/2027-01-01-bug-13"}),
                      (14, {"ref": "claude/h/2027-01-01-bl-bug-14-x", "body": "bug-14x"})):
            self.fixed(n, linked=False)
            self.pull(100 + n, at=self.now - 2 * DAY, **kw)
        self.assertEqual(self.run_at(0)[0]["demo"]["fixed"], 5)

    def test_a_pull_request_that_names_it_outside_its_text_or_by_its_ref(self):
        for n, kw in ((11, {"ref": "claude/h/2027-01-01-bug-11"}), (12, {"ref": "claude/h/2027-01-01-bl-bug-12-x"}),
                      (13, {"body": "Covers: ex/log#13"}), (14, {"ref": "claude/h/2027-01-01-bl-bug-1"})):
            self.fixed(n, linked=False)
            self.pull(100 + n, at=self.now - 2 * DAY, **kw)
        self.assertEqual(self.run_at(0)[0]["demo"]["fixed"], 3)
        self.assertEqual(self.labels(14), ["bug"])

    def test_a_quoted_claim_is_no_word_of_its_own(self):
        for n, kw in ((11, {"body": "The form:\n```\nCovers: ex/log#11\n```"}),
                      (12, {"title": "Fix bug-12", "body": "The form:\n```\nLeft: ex/log#12 not done\n```"})):
            self.fixed(n, linked=False)
            self.pull(100 + n, at=self.now - 2 * DAY, **kw)
        self.run_at(0)
        self.assertEqual([self.labels(n) for n in (11, 12)], [["bug"], ["bug", "fixed"]])

    def test_the_list_of_merges_read_in_part(self):
        """A fix on a branch alone may be on the part still to come: unread, and no failure."""
        for n in (1, 2, 3):
            self.issue(n, n)
        self.fixed(11, linked=False)
        self.pull(111, at=self.now - 2 * DAY, ref="claude/h/2027-01-01-bug-11")
        for n in range(200, 200 + 2 * ops.ops_land.HAND_PAGE):
            self.pull(n, at=self.now - DAY)
        with patch.object(ops.ops_land, "COVERS_PAGES", 1):
            self.assertIsNone(self.run_at(0)[0]["demo"]["bound"])
        self.assertFalse(self.writes)
        counts, _ = self.run_at(0.1)
        self.assertEqual((counts["demo"]["fixed"], counts["demo"]["over"]), (1, 1))

    def test_a_window_raised_after_the_first_pass(self):
        for n in range(1, 5):
            self.issue(n, n)
        self.fixed(11)
        self.fixed(12, linked=False)   # no proof: the list of merges is read for it
        self.run_at(0)
        for n in range(21, 25):   # fixed on a branch named after the key alone, before the first list's start
            self.fixed(n, days=19, linked=False)
            self.pulls[100 + n]["head"]["ref"] = "claude/h/2027-01-01-bug-%d" % n
        self.cfg["lighthouse/bug-bound-days"] = ["30"]
        counts, _ = self.run_at(0.05)
        self.assertEqual((counts["demo"]["fixed"], counts["demo"]["bound"]), (5, 5))
        self.assertEqual(counts["demo"]["over"], 0)

    def test_a_search_with_more_than_its_page(self):
        self.fixed(11, linked=False, key="cache")
        for n in range(200, 200 + B.SEARCH_PAGE):   # before the filing: never asked for
            self.pull(n, at=T0 - 30 * DAY, title="the cache")
        self.pull(400, at=T0 - 2 * DAY, title="Fix [cache]")
        self.assertEqual(self.run_at(0)[0]["demo"]["fixed"], 1)
        self.fixed(12, linked=False, key="queue")
        for n in range(500, 501 + B.SEARCH_PAGE):
            self.pull(n, at=self.now - DAY, title="the queue")
        with patch.object(B, "SEARCH_PAGES", 1):
            self.assertIsNone(self.run_at(0.1, code=3)[0]["demo"]["fixed"])   # its fix may be past what GitHub gives
        self.assertEqual(self.run_at(0.2)[0]["demo"]["fixed"], 1)   # every page read, and none names it: asked, no fix
        self.pull(700, at=self.now - DAY, title="Fix [queue]")
        self.assertEqual(self.run_at(1.3)[0]["demo"]["fixed"], 2)   # on the second page

    def test_the_searches_a_pass_may_make(self):
        """Closes whose searches run past the pass's room wait, unread and no failure, and come first in the next one."""
        for n in (11, 12):
            self.fixed(n, linked=False, key="queue")
        for n in range(500, 501 + B.SEARCH_PAGE):
            self.pull(n, at=T0 - 2 * DAY, title="the queue")
        with patch.object(B, "SEARCHES_MAX", 4):   # three a close: two pages of its key, one of its ref
            self.assertIsNone(self.run_at(0)[0]["demo"]["fixed"])
            self.assertEqual(self.run_at(0.1)[0]["demo"]["fixed"], 0)

    def test_a_slow_github_leaves_the_writes_their_time(self):
        for n in range(1, 5):
            self.issue(n, n, repo="other")
        for n in range(11, 11 + B.SEARCH_MAX):
            self.fixed(n)
        clock, read = [0], self.read

        def slow(path):
            clock[0] += 15
            read(path)
        with patch.object(self, "read", slow), patch.object(B.time, "monotonic", lambda: clock[0]):
            counts, _ = self.run_at(0)
        self.assertEqual((counts["demo"]["bound"], counts["other"]["over"]), (None, 2))
        self.assertEqual([n for n in range(1, 5) if "latent" in self.labels(n)], [3, 4])

    def test_a_body_that_only_mentions_the_key(self):
        """The branch that filed a bug lists it in its pull request's body, and proves nothing."""
        for n, text in enumerate(("next: desk — issue [bug-%d] checked: filed", "Still open: issue [bug-%d].",
                                  "Part of issue [bug-%d], which stays open."), 11):
            self.fixed(n, linked=False)
            self.pull(100 + n, at=self.now - 2 * DAY, body=text % n)
        self.fixed(14, linked=False)
        self.pull(114, at=self.now + DAY, title="Fix [bug-14]")   # merged two days after the close
        self.assertEqual(self.run_at(1.5)[0]["demo"]["fixed"], 0)

    def test_an_older_comment_is_no_closing_one(self):
        self.fixed(11, linked=False)
        self.say(11, "Seen again: review of demo#150", at=self.now - 9 * DAY)
        self.fixed(12, linked=False)
        self.say(12, "Seen again: review of demo#150", at=self.now - DAY)
        for n in (11, 12):
            self.issues[n]["updated_at"] = iso(self.now - DAY)
        self.pull(150, at=self.now - 10 * DAY)
        self.assertEqual(self.run_at(0)[0]["demo"]["fixed"], 0)

    def test_what_is_no_proof(self):
        for n, kw in ((11, {"merged": False}), (12, {"base": "next"}), (13, {"body": "Left: issue [bug-13]"}),
                      (14, {"at": T0 - 30 * DAY})):   # unmerged, off main, left the bug, merged before the filing
            self.fixed(n)
            self.pull(100 + n, **dict({"title": "Fix [bug-%d]" % n, "at": self.now - 2 * DAY}, **kw))
        self.fixed(15)
        self.issues[15]["state_reason"] = "not_planned"
        self.assertEqual(self.run_at(0)[0]["demo"]["fixed"], 0)
        self.assertFalse(self.writes)

    def test_a_close_with_no_proof_is_asked_again_a_day_later(self):
        self.fixed(11, linked=False)
        self.run_at(0)
        self.pull(111, at=T0 - 2 * DAY, title="Fix [bug-11]")
        self.assertEqual(self.run_at(0.5)[0]["demo"]["fixed"], 0)
        self.assertEqual(self.run_at(1.1)[0]["demo"]["fixed"], 1)

    def test_an_open_bug_loses_a_closed_ones_labels(self):
        self.issue(1, 9, labels=["expired", "fixed"])
        self.run_at(0)
        self.assertEqual(self.labels(1), ["bug"])

    def test_a_fixed_bug_closed_again_as_not_planned_loses_the_label(self):
        self.fixed(11)
        self.run_at(0)
        self.assertEqual(self.labels(11), ["bug", "fixed"])
        self.issues[11].update(state_reason="not_planned", closed_at=iso(T0 + 60), updated_at=iso(T0 + 60))
        self.assertEqual((self.run_at(0.1)[0]["demo"]["fixed"], self.labels(11)), (0, ["bug"]))

    def test_a_repo_fenced_after_its_fix_was_proved_gets_no_label(self):
        self.fixed(11)
        self.armed_at = None
        self.run_at(0)
        self.armed_at, self.places = T0, {"demo": "a guarded repo"}
        self.run_at(0.1)
        self.assertEqual((self.writes, self.labels(11)), ([], ["bug"]))

    def test_a_held_class_nobody_read_holds_nothing(self):
        """The verdict of a pass whose money check did not load (R10): live, and neither moved, labelled nor closed."""
        for n in range(1, 4):
            self.issue(n, 9, imp=None)
            self.verdict(n, 2, held=["money unread (no autofinish)"])
        counts, _ = self.run_at(0)
        self.assertEqual((counts["demo"]["live"], counts["demo"]["over"], counts["demo"]["held"]), (3, 1, 0))
        self.run_at(28.5)
        self.assertFalse(self.writes)
        self.verdict(1, 2, held=["money unread (no autofinish)", "a public publish"])   # one it did read
        self.run_at(28.6)
        self.assertEqual(self.labels(1), ["bug", "held"])

    def test_a_verdict_read_in_part_moves_nothing(self):
        """Its cost gate failed: the row has an importance, and names no held class it would have found (R10)."""
        for n in range(1, 4):
            self.issue(n, 9, imp=None)
            self.verdicts.append({"ts": T0, "key": "log#%d" % n, "repo": "log", "number": n, "rung": None,
                                  "error": "gate: cost: timeout", "labels": {"importance": "2", "cost": None}})
        counts, _ = self.run_at(0)
        self.assertEqual((counts["demo"]["live"], counts["demo"]["over"]), (3, 1))
        self.run_at(20)
        self.assertFalse(self.writes)

    # ---- the intake and the lays (R3)

    def intake(self):
        """One read of the logbook by the intake, its rows and state written; the rows' events."""
        st = ops.load_intake_state()
        rows, after = ops.repo_rows("log", "ex/log", None, (st.get("repos") or {}).get("log") or {}, list(self.issues.values()), [],
                                    BOT, self.now)[:2]
        self.logs.mkdir(exist_ok=True)
        with open(ops.intake_file(), "a", encoding="utf-8") as fh:
            fh.write("".join(json.dumps(x) + "\n" for x in rows))
        ops.save_intake_state({"repos": {"log": after}})
        return [x["event"] for x in rows]

    def classified(self):
        """The numbers one classify pass sent to the gate."""
        sent = []

        def gate(batch, _):
            sent.extend(re.search(r"\[bug-(\d+)\]", text)[1] for text in batch.values())
            answer = {"importance": "2", "urgency": "2", "cost": "s", "clarity": "clear"}
            return {d: ({i: answer[d] for i in batch}, None) for d in ops.SITES}, 0.0, {}
        with patch.object(ops, "ops_config", lambda: (dict(ops.OPS_DEFAULTS), None)), patch.object(ops, "gate_down", lambda: None), \
                patch.object(ops, "run_gate", gate), patch.object(ops, "owner_login", lambda: "acct-owner"), \
                patch.object(ops, "repo_paths", lambda _: None):
            rows, summary, code = ops.classify(self.now)
        self.assertEqual(code, 0, summary)
        ops.append_verdicts(rows)
        return sorted(int(n) for n in sent)

    def test_a_latent_bug_is_never_classified(self):
        self.issue(1, 1, imp=None)
        self.issue(2, 1, cls="B", labels=["latent"], imp=None)
        self.intake()
        self.assertEqual(self.classified(), [1])
        self.issues[1].update(labels=[{"name": "bug"}, {"name": "latent"}], updated_at=iso(self.now + 60))
        self.now += 2 * DAY   # a day on, the candidate's second pass would be due
        self.assertEqual(self.classified(), [])   # latent since the intake read it
        self.assertEqual(self.intake(), ["edited"])
        self.assertEqual(self.classified(), [])
        self.issues[1].update(labels=[{"name": "bug"}], updated_at=iso(self.now + 60))
        self.assertEqual(self.intake(), ["edited"])
        self.assertEqual(self.classified(), [1])   # live again: judged anew

    def test_latent_on_and_off_before_the_intake_saw_it(self):
        self.issue(1, 1, imp=None)   # never judged
        self.issue(2, 1, imp=None)   # judged once: a candidate
        with patch.object(ops, "judge_caps", lambda *_: {}):
            self.intake()
            self.issues[1]["labels"] = [{"name": "bug"}, {"name": "latent"}]
            self.assertEqual(self.classified(), [2])
            self.now += 2 * DAY
            self.issues[2]["labels"] = [{"name": "bug"}, {"name": "latent"}]
            self.assertEqual(self.classified(), [])
            for n in (1, 2):
                self.issues[n]["labels"] = [{"name": "bug"}]
            self.assertEqual((self.intake(), self.classified()), ([], []))   # the cards never saw it
            self.now += 2 * DAY
            self.assertEqual([self.classified(), self.classified()], [[1, 2], []])

    def test_a_held_bug_is_never_laid(self):
        facts = {"filer": "self", "head": {"Auto": "yes", "Size": "s", "Reversible": "yes"}, "labels": ["bug"]}
        self.assertEqual(ops.rung1_misses(facts), [])
        self.assertEqual(ops.rung1_misses(dict(facts, labels=["bug", "held"])), ["labelled held"])

    def relabelled(self, n, *names):
        """Bug N's labels as a person left them, and the events the intake then reads."""
        self.now += 60
        self.issues[n].update(labels=[{"name": x} for x in names], updated_at=iso(self.now))
        return self.intake()

    def test_a_bug_no_longer_held_is_judged_anew(self):
        caps = patch.object(ops, "judge_caps", lambda *_: {})
        caps.start()
        self.addCleanup(caps.stop)
        self.issue(1, 1, labels=["held"], imp=None)   # held as it was filed
        self.issue(2, 1, imp=None)                    # held after its verdict
        self.intake()
        self.assertEqual(self.classified(), [1, 2])
        self.assertEqual(self.relabelled(2, "bug", "held"), ["edited"])
        self.assertEqual(self.classified(), [])   # the label alone costs no reading
        self.assertEqual(self.relabelled(2, "bug"), ["edited"])
        self.assertEqual(self.relabelled(1, "bug"), ["edited"])
        self.assertEqual(self.classified(), [1, 2])
        self.now += 2 * DAY
        self.assertEqual(self.classified(), [1, 2])   # both are candidates again: the second pass, a day on
        self.assertEqual(sorted(w[1] for w in self.writes), ["1/labels", "2/labels"])
        self.assertEqual([self.labels(n) for n in (1, 2)], [["bug", "ops:takeable"]] * 2)

    def test_a_lost_intake_state_asks_for_no_held_bug_again(self):
        self.issue(1, 1, labels=["held"], imp=None)   # held as it was filed
        self.issue(2, 1, imp=None)                    # held after its verdict
        self.issue(3, 1, imp=None)                    # held between the intake's read and its verdict
        self.issue(4, 1, imp=None)
        self.intake()
        self.issues[3]["labels"] = [{"name": "bug"}, {"name": "held"}]
        self.assertEqual(self.classified(), [1, 2, 3, 4])
        self.relabelled(2, "bug", "held")
        self.relabelled(3, "bug", "held")
        self.assertEqual(self.classified(), [])
        ops.intake_state_file().unlink()
        self.assertEqual((self.intake(), self.classified()), (["seen"] * 4, []))
        self.assertEqual((self.relabelled(1, "bug"), self.classified()), (["edited"], [1]))   # off: judged anew

    def test_held_a_person_took_off_waits_for_the_new_verdict(self):
        for n in (1, 2):
            self.issue(n, 1, labels=["held"], imp=4)
        self.intake()
        self.now += 60
        self.issues[1].update(labels=[{"name": "bug"}], updated_at=iso(self.now))
        self.assertEqual(self.intake(), ["edited"])   # read by the intake, its judging queued
        ops.classify_state_file().write_text(json.dumps({"pending": {"log#1": {"row": {}, "tries": 0}}}))
        self.issues[2].update(labels=[{"name": "bug"}], updated_at=iso(self.now + 60))   # not read yet
        self.run_at(0.05)
        self.assertEqual([self.labels(n) for n in (1, 2)], [["bug"]] * 2)
        ops.classify_state_file().write_text("{}")
        self.intake()
        self.run_at(0.1)   # nothing waits: the verdict stands
        self.assertEqual([self.labels(n) for n in (1, 2)], [["bug", "held"]] * 2)

    def test_held_taken_off_before_the_next_pass(self):
        self.issue(1, 1, labels=["held"], imp=None)
        self.intake()
        self.assertEqual(self.classified(), [1])
        self.assertEqual(self.relabelled(1, "bug"), ["edited"])   # no pass ran while it stood
        self.assertEqual(self.classified(), [1])

    def test_held_between_the_intakes_read_and_the_verdict(self):
        self.issue(1, 1, imp=None)
        self.intake()
        self.issues[1]["labels"] = [{"name": "bug"}, {"name": "held"}]
        self.assertEqual(self.classified(), [1])
        self.issues[1]["labels"] = [{"name": "bug"}]
        self.assertEqual(self.intake(), [])   # the card never saw it
        self.assertEqual([self.classified(), self.classified()], [[1], []])

    def test_held_seen_by_the_intake_after_its_verdict_costs_one_reading(self):
        self.issue(1, 1, imp=None)
        self.intake()
        self.issues[1]["labels"] = [{"name": "bug"}, {"name": "held"}]
        self.assertEqual(self.classified(), [1])
        self.assertEqual((self.relabelled(1, "bug", "held"), self.classified()), (["edited"], []))
        self.assertEqual((self.relabelled(1, "bug"), self.classified()), (["edited"], [1]))   # off: judged anew

    def test_a_candidate_held_between_the_read_and_its_second_verdict(self):
        caps = patch.object(ops, "judge_caps", lambda *_: {})
        caps.start()
        self.addCleanup(caps.stop)
        self.issue(1, 1, imp=None)
        self.intake()
        self.assertEqual(self.classified(), [1])
        self.now += 2 * DAY
        self.issues[1]["labels"] = [{"name": "bug"}, {"name": "held"}]
        self.assertEqual(self.classified(), [1])
        self.issues[1]["labels"] = [{"name": "bug"}]
        self.assertEqual((self.intake(), self.classified()), ([], [1]))

    def test_a_held_bug_whose_card_does_not_say_so_costs_one_reading(self):
        """A card of before the mark: the label is looked at again a day on, and the gate asked once it is off."""
        self.issue(1, 1, labels=["held"], imp=None)
        self.intake()
        st = ops.load_intake_state()
        del st["repos"]["log"]["open"]["1"]["held"]
        ops.save_intake_state(st)
        looks = lambda: sum(1 for p in self.reads if p == "repos/ex/log/issues/1")   # noqa: E731
        self.assertEqual([self.classified() for _ in range(5)], [[1], [], [], [], []])
        self.assertEqual(looks(), 2)
        self.now += 2 * DAY
        self.assertEqual((self.classified(), self.classified(), looks()), ([], [], 3))
        self.issues[1]["labels"] = [{"name": "bug"}]
        self.now += 2 * DAY
        self.assertEqual([self.classified(), self.classified()], [[1], []])

    def test_held_on_what_is_no_bug_is_judged_once(self):
        self.issue(1, 1, imp=None)
        self.issues[1]["labels"] = [{"name": "feature"}, {"name": "held"}]
        self.intake()
        self.assertEqual([self.classified(), self.classified()], [[1], []])

    def test_a_latent_bug_loses_the_desks_takeable_label(self):
        self.issue(1, 9, labels=["ops:takeable", "latent"])
        self.intake()
        state = {"cand": {"log#1": {"row": {"repo": "log", "number": 1}, "slug": "ex/log", "target": "demo", "state": "labelled",
                                    "by": "desk", "ts": self.now}}}
        ops.classify_state_file().write_text(json.dumps(state))
        self.assertEqual(self.classified(), [])
        self.assertEqual(self.writes, [("DELETE", "1/labels/ops%3Atakeable", {})])

    # ---- the pass's own bounds

    def test_a_pass_writes_to_few_and_the_next_goes_on(self):
        for n in range(1, 8):
            self.issue(n, n)
        with patch.object(B, "ACTS_MAX", 3):
            self.run_at(0)
            self.assertIn("2 wait", self.summary)
            self.run_at(0.1)
        self.assertEqual(sum("latent" in self.labels(n) for n in self.issues), 5)

    def test_failed_writes_end_the_writing(self):
        for n in range(1, 9):
            self.issue(n, n)
        self.refuse_write = "labels"
        _, rows = self.run_at(0, code=3)
        self.assertEqual([r["event"] for r in rows], ["error"] * B.FAILS_MAX)

    def test_a_move_whose_reply_was_lost(self):
        for n in (1, 2, 3):
            self.issue(n, n)
        real = self.write

        def write(method, path, body):
            real(method, path, body)
            if path.endswith("/labels"):
                raise ops.Refused("gh took over 60 s")
        with patch.object(ops, "gh_write", write):
            self.run_at(0)
        self.assertIn("Moved to `latent`", self.comments[3][0]["body"])

    def test_a_move_whose_comment_failed_is_told_later(self):
        for n in (1, 2, 3):
            self.issue(n, n)
        self.refuse_write = "comments$"
        self.run_at(0, code=3)
        self.assertEqual((self.labels(3), 3 in self.comments), (["bug", "latent"], False))
        self.refuse_write = None
        self.run_at(1)
        self.run_at(1.1)
        self.assertEqual(len(self.comments[3]), 1)

    def test_a_move_nobody_could_read_back_is_told_later(self):
        for n in (1, 2, 3):
            self.issue(n, n)
        real = self.write

        def write(method, path, body):
            real(method, path, body)
            if path.endswith("/labels"):
                self.refuse = "issues/3$"
                raise ops.Refused("gh took over 60 s")
        with patch.object(ops, "gh_write", write):
            self.run_at(0, code=3)
        self.assertEqual((self.labels(3), 3 in self.comments), (["bug", "latent"], False))
        self.refuse = None
        self.run_at(1.1)
        self.assertIn("Moved to `latent`", self.comments[3][0]["body"])

    def test_a_late_comment_on_a_bug_no_longer_latent_is_dropped(self):
        for n in (1, 2, 3, 4):
            self.issue(n, n)
        self.refuse_write = "comments$"
        self.run_at(0, code=3)
        self.refuse_write = None
        self.issues[3].update(labels=[{"name": "bug"}], updated_at=iso(T0 + 60))
        self.issues[4].update(state="closed", state_reason="not_planned", closed_at=iso(T0 + 60), updated_at=iso(T0 + 60))
        self.run_at(0.05)
        self.run_at(1.1)
        self.assertFalse([c for n in (3, 4) for c in self.comments.get(n, [])])
        self.assertFalse(B.load_state(ops.OPS, "ex/log")["owed"])

    # ---- the verbs

    def cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = ops.main(["bound", *args])
            except SystemExit as e:
                code = e.code
        return code, out.getvalue()

    def test_the_switch(self):
        with patch.object(ops, "ops_host", lambda: (0, None)), patch.object(ops.common, "unattended_caller", lambda: None), \
                patch.object(B, "armed", self.real_armed):
            self.assertEqual(self.cli("--check")[0], 3)
            self.assertEqual(self.cli("--arm")[0], 0)
            at = json.loads((self.conf / "lighthouse/ops-bound.json").read_text())["at"]
            self.assertIn("armed already", self.cli("--arm")[1])
            self.assertEqual(json.loads((self.conf / "lighthouse/ops-bound.json").read_text())["at"], at)
            self.assertEqual(self.cli("--check")[0], 0)
            self.assertEqual((self.cli("--off")[0], self.cli("--check")[0]), (0, 3))
            with patch.object(ops.common, "unattended_caller", lambda: "CLAUDE_UNATTENDED=1"):
                for args in (("--arm",), ("--reopen", "2027-01-15")):
                    code, said = self.cli(*args)
                    self.assertEqual(code, 2)
                    self.assertIn("unattended", said)
                self.assertEqual(self.cli("--check")[0], 3)

    real_armed = staticmethod(B.armed)

    def test_reopen_undoes_the_desks_own_closes(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        self.issue(2, 90, labels=["latent"])
        self.issue(3, 90, cls="B", labels=["latent", "expired"], state="closed", state_reason="not_planned",
                   closed_at=iso(T0 + 19 * DAY), updated_at=iso(T0 + 19 * DAY))
        self.run_at(1)
        self.run_at(20)
        day = iso(self.now)[:10]
        with patch.object(ops, "ops_host", lambda: (0, None)), patch.object(ops.common, "unattended_caller", lambda: None):
            self.assertEqual(self.cli("--reopen", "soon")[0], 2)
            self.assertIn("2 reopened", self.cli("--reopen", day)[1])
        self.assertEqual([self.state(n) for n in (1, 2)], [("open", ["bug", "latent"]), ("open", ["bug"])])
        self.assertEqual(self.state(3)[0], "closed")

    def test_a_refused_reopen_names_its_own_verb(self):
        with patch.object(ops, "ops_host", lambda: (3, "the ops host is server")):
            code, said = self.cli("--reopen", "2027-01-15")
        self.assertEqual(code, 2)
        self.assertIn("run `ops bound --reopen 2027-01-15` there", said)

    def test_reopen_after_a_close_put_off_a_day(self):
        for n in (1, 2, 3):
            self.issue(n, 90, cls="B", labels=["latent"])
        self.run_at(1)
        day = iso(T0 + 20 * DAY)[:10]
        self.refuse_write = "PATCH .*/[13]$"
        self.run_at(20, code=3)
        self.refuse_write = None
        self.run_at(21.1)
        self.assertEqual([self.state(n)[0] for n in (1, 2, 3)], ["closed"] * 3)
        self.events[3] += [{"event": "reopened", "created_at": iso(self.now + 60)}]   # and a person closed it again
        with patch.object(ops, "ops_host", lambda: (0, None)), patch.object(ops.common, "unattended_caller", lambda: None):
            self.assertEqual(self.cli("--reopen", day), (0, "ops bound: 2 reopened\n"))
        self.assertEqual([self.state(n)[0] for n in (1, 2, 3)], ["open", "open", "closed"])

    def test_reopen_says_which_changed_while_it_ran(self):
        for n in (1, 2, 3):
            self.issue(n, 90, cls="B", labels=["latent"])
        self.run_at(1)
        self.run_at(20)
        day, at = iso(self.now)[:10], self.now

        def touch(n):   # a stranger's word on bug 2 while bug 1 is reopened
            if n == 1:
                self.on_get = None
                self.say(2, "a word", at=at + 60, by=STRANGER)
        self.on_get = touch
        with patch.object(ops, "ops_host", lambda: (0, None)), patch.object(ops.common, "unattended_caller", lambda: None):
            code, said = self.cli("--reopen", day)
            self.assertEqual((code, [self.state(n)[0] for n in (1, 2, 3)]), (3, ["open", "closed", "open"]))
            self.assertIn("2 reopened, 1 left closed", said)
            self.assertEqual(self.cli("--reopen", day), (0, "ops bound: 1 reopened\n"))
        self.assertEqual(self.state(2)[0], "open")

    def test_the_limits_and_the_report(self):
        self.assertEqual(self.cli("--limit", "bound-days"), (0, "14\n"))
        self.cfg["lighthouse/bug-held-days"] = ["off"]
        self.assertEqual(self.cli("--limit", "held-days"), (0, "off\n"))
        self.cfg["lighthouse/bug-bound-days"] = ["0"]
        self.assertEqual(self.cli("--limit", "bound-days")[0], 2)
        self.cfg.pop("lighthouse/bug-bound-days")
        self.issue(1, 9)
        self.issue(2, 9, cls="B")
        with patch.object(ops, "ops_host", lambda: (3, "the desk is elsewhere's")):
            self.assertEqual((self.cli("--limit", "bound-days")[0], self.cli()[0]), (0, 2))
            self.assertIn("elsewhere", self.cli("--json")[1])   # its files are not here: no wrong report
        p = patch.object(ops, "ops_host", lambda: (0, None))
        p.start()
        self.addCleanup(p.stop)
        code, said = self.cli()
        self.assertEqual(code, 0)
        self.assertIn("demo: 1 takeable live, bound 2 · 14 days: 1 filed, 0 fixed, 0 forgotten · latent 1 · held 0", said)
        row = json.loads(self.cli("--json")[1])["counts"][0]
        self.assertEqual((row["live"], row["armed"]), (1, True))   # it writes nothing, and says both switches stand
        self.arm = False
        self.assertFalse(json.loads(self.cli("--json")[1])["counts"][0]["armed"])

    def test_the_digest_reads_the_last_counts(self):
        self.issue(1, 1)
        self.run_at(0)
        self.issue(2, 1)
        self.run_at(0.1)
        with patch.object(ops.common, "config_read", lambda key: (None, None)):
            d = B.digest(ops.OPS, self.verdicts, T0 - DAY)
        self.assertEqual(d["repos"]["demo"]["live"], 2)
        self.assertFalse([r for r in self.verdicts if r.get("event") == "bound" and "repo" in r])


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
