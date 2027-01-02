"""Queue-issues S4: a ship's issue above its steps, their blockers, its table and its close, and the Project's fields."""
from pathlib import Path
import json
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_issues_writer as base  # noqa: E402

issues, w, REPO, T0 = base.issues, base.w, base.REPO, base.T0
SHIP = "acme-app:docs/harbour-2026-11-10.md"
URL = "https://github.com/acme-co/acme/blob/main/docs/harbour-2026-11-10.md"
OPTIONS = {n: "opt-" + n for n in issues.STATUS_OPTION_NAMES}


class Hub(base.Hub):
    """The issues Hub, with GraphQL ids, sub-issue lists, blockers and one Project that answers what its queries select."""

    def __init__(self):
        super().__init__()
        self.items, self.gql_errors, self.gql, self.fields = {}, [], [], True   # items: {issue number: {field: value}}; FIELDS False: the Project has no Host
        self.can, self.options = True, dict(OPTIONS)

    def view(self, n):
        return dict(super().view(n), node_id="I_%d" % n)

    def by_id(self, ident):
        return next((it for it in self.issues.values() if it["id"] == int(ident)), None)

    def request(self, method, url, headers, body=None):
        path = url.partition("?")[0].partition("127.0.0.1:9")[2]
        m = re.fullmatch(r"/repos/%s/issues/(\d+)/(sub_issues|dependencies/blocked_by)(?:/(\d+))?" % REPO, path)
        if path != "/graphql" and not (m and (method == "GET" or m.group(2) != "sub_issues")) or any(f[0] == method and re.search(f[1], path) for f in self.fail):
            return super().request(method, url, headers, body)
        self.calls.append((method, path, body))
        if path == "/graphql":
            return self.graphql(body["query"], body["variables"])
        n = int(m.group(1))
        if n in self.gone or n not in self.issues:
            return self.gone.get(n, 404), {"message": "gone"}, {}
        it = self.issues[n]
        if method == "GET":
            return 200, [self.view(self.by_id(i)["number"]) for i in (it["subs"] if m.group(2) == "sub_issues" else it.get("blocked", []))], {}
        have, one = it.setdefault("blocked", []), int(m.group(3) or body["issue_id"])
        if (method == "POST") == (one in have):
            return (422 if method == "POST" else 404), {"message": "no"}, {}
        (have.append if method == "POST" else have.remove)(one)
        return 201 if method == "POST" else 200, self.view(n), {}

    def graphql(self, query, v):
        self.gql.append((query, v))
        if self.gql_errors:
            return 200, {"data": None, "errors": [self.gql_errors.pop(0)]}, {}
        if "projectV2(number" in query:
            assert v == {"login": "acme", "number": 7}, v
            fields = [{"name": "Title", "id": "F_t"}, {"name": "Status", "id": "F_s", "options": [{"name": n, "id": i} for n, i in self.options.items()]}]
            can = {"viewerCanUpdate": self.can} if "viewerCanUpdate" in query else {}
            return 200, {"data": {"user": {"projectV2": {"id": "P_7", "closed": False, **can, "fields": {"nodes": fields + [{"name": "Host", "id": "F_h"}] * self.fields}}}}}, {}
        if "addProjectV2ItemById" in query:
            n = int(v["content"][2:])
            x = self.items.setdefault(n, {"Status": None, "Host": None})
            assert 'status: fieldValueByName(name: "Status")' in query and 'host: fieldValueByName(name: "Host")' in query
            return 200, {"data": {"addProjectV2ItemById": {"item": {"id": "PVTI_%d" % n, "status": x["Status"] and {"name": x["Status"]}, "host": x["Host"] and {"text": x["Host"]}}}}}, {}
        for name, x in v.items():
            verb = re.search(r"\b%s: (update|clear)ProjectV2ItemFieldValue\(input: \$%s\)" % (name, name), query).group(1)
            assert "$%s: %sProjectV2ItemFieldValueInput!" % (name, verb.capitalize()) in query, query
            assert (verb == "update") == ("value" in x) and x["projectId"] == "P_7", x
            value = x.get("value", {})
            back = {i: n for n, i in self.options.items()}
            self.items[int(x["itemId"][5:])][{"F_s": "Status", "F_h": "Host"}[x["fieldId"]]] = back.get(value.get("singleSelectOptionId"), value.get("text"))
        return 200, {"data": {name: {"clientMutationId": None} for name in v}}, {}


def step(n, status="not started", after=(), what=None):
    return {"id": "S%d" % n, "what": what or "part %d" % n, "after": list(after), "status": status.split(" ")[0] if status != "not started" else status,
            "status_text": status, "line": 37 + n}


step_ = step


class ShipBase(base.StepBase):
    PROJECT = "user/acme/7"

    def setUp(self):
        with patch.object(base, "Hub", Hub):
            super().setUp()
        key = self.cfg / "helm/ships-project"
        key.write_text(self.PROJECT + "\n")
        self.addCleanup(key.unlink)
        self.steps = [step(1, "done 2026-11-12 claude/x/harbour-s1"), step(2, "superseded by S3"), step(3, after=["S1"]),
                      step(4, after=["S3", "D2", "other S9"], what="the view | a @mention of #12")]
        self.word = "building"
        p = patch.object(w, "doc_plan", self.doc_plan)
        p.start()
        self.addCleanup(p.stop)

    def doc_plan(self, repo, doc):
        self.read.append(doc)
        return {"words": {x["id"]: x["status"] for x in self.steps}, "steps": self.steps, "word": self.word, "title": "Harbour — one table",
                "status": "%s — action plan: 1 of 4 steps done" % self.word, "repo_url": "https://github.com/acme-co/acme", "url": URL} if self.steps else {}

    def ship(self):
        return self.hub.find("ship", SHIP)

    def s(self, n):
        return self.step("%s#S%d" % (SHIP, n))

    def item(self, it):
        x = self.hub.items.get(it["number"])
        return x and (x["Status"], x["Host"])

    def move(self):
        """The writer's role on a new host: no state there."""
        Path(self.tmp.name, "state", "state.json").unlink()
        self.assertEqual(self.run_pass(), 0)

    def lost(self, match, lands=True):
        """The hub's next call MATCH(method, path, body) takes gets no answer, though the write LANDS."""
        real, done = self.hub.request, []

        def request(method, url, headers, body=None):
            if done or not match(method, url, body):
                return real(method, url, headers, body)
            done.append(real(method, url, headers, body) if lands else 1)
            return 0, None, {}
        return patch.object(issues, "request", request)

    def put3(self):
        self.assertEqual(self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS)), 0)


class TestShips(ShipBase):
    def test_a_first_put_opens_the_ship_and_every_step_of_its_plan(self):
        self.put3()
        ship = self.ship()
        self.assertEqual((ship["title"], ship["labels"], ship["state"]), ("Ship: Harbour (acme-app)", ["ship"], "open"))
        self.assertEqual(ship["subs"], [self.s(n)["id"] for n in (1, 2, 3, 4)])
        self.assertEqual([(self.s(n)["state"], self.s(n)["state_reason"], self.s(n)["labels"], self.s(n)["comments"]) for n in (1, 2, 3, 4)],
                         [("closed", "completed", ["step"], []), ("closed", "not_planned", ["step"], []),
                          ("open", None, ["step", "running"], []), ("open", None, ["step", "planned"], [])])
        self.assertEqual((self.s(3)["blocked"], self.s(4)["blocked"]), ([self.s(1)["id"]], [self.s(3)["id"]]))
        self.hub.calls.clear()
        self.assertEqual(self.sweep(), 0)
        self.assertEqual(self.hub.calls, [])   # nothing changed: no call

    def test_the_table_reads_its_plan_and_its_jobs(self):
        self.put3()
        rows = [x for x in self.ship()["body"].split("\n") if x.startswith("| [")]
        n = {i: self.s(i)["number"] for i in (1, 2, 3, 4)}
        self.assertEqual(rows[0], "| [S1](%s?plain=1#L39) — part 1 · #%d | done 2026-11-12 | [by branch](https://github.com/acme-co/acme/pulls?q=is%%3Apr%%20head%%3Aclaude%%2Fx%%2Fharbour-s1) |" % (URL, n[1]))
        self.assertIn("part 2 · #%d | superseded |  |" % n[2], rows[1])
        self.assertRegex(rows[2], r"part 3 · #%d \| running · mac-b · 11-1\d \d\d:\d\d \| \[by branch\]\(.*harbour-s3\) \|$" % n[3])
        self.assertIn("the view \\| a @\u200bmention of #\u200b12 · #%d | planned · after S3, D2, other S9 |  |" % n[4], rows[3])
        self.assertIn("Ship: **Harbour — one table**\nDoc: [`docs/harbour-2026-11-10.md`](%s) · building — action plan: 1 of 4 steps done\n" % URL, self.ship()["body"])
        self.assertEqual([t for t in self.hub.texts() if base.MENTION.search(t)], [])

    def test_the_table_is_edited_at_most_every_quarter_hour_and_keeps_a_persons_words(self):
        self.put3()
        self.ship()["body"] = "my note\n\n%s\nbelow" % self.ship()["body"]
        before = self.ship()["body"]
        self.add(self.ENDS, ("put", "f1", dict(kind="finish")), ("claim", "f1", dict(state="claimed", claimed_by="node-a")))
        self.assertEqual(self.ship()["body"], before)
        self.sweep()
        body = self.ship()["body"]
        self.assertTrue(body.startswith("my note\n\nShip: ") and body.endswith("-->\nbelow"))
        self.assertIn("claimed · node-a", body)

    def test_a_ship_closes_and_opens_with_its_docs_word(self):
        self.put3()
        for word, want in (("built", ("closed", "completed")), ("measured", ("closed", "completed")), ("building", ("open", "reopened")), ("superseded", ("closed", "not_planned"))):
            self.word = word
            self.sweep()
            self.assertEqual((self.ship()["state"], self.ship()["state_reason"]), want)
        self.ship()["state"] = "open"   # a person's
        self.steps[3]["what"] = "another"
        self.sweep()
        self.assertEqual(self.ship()["state"], "open")

    def test_a_plan_that_changes_moves_the_blockers_and_adds_the_step(self):
        self.put3()
        self.steps[3]["after"] = ["S5"]
        self.steps.append(step(5))
        self.sweep()
        self.assertEqual((self.s(4)["blocked"], self.s(5)["labels"]), ([self.s(5)["id"]], ["step", "planned"]))
        self.assertIn(self.s(5)["id"], self.ship()["subs"])

    def test_a_step_done_later_closes_with_one_comment(self):
        self.put3()
        self.steps[3].update(status="superseded", status_text="superseded")
        self.sweep()
        self.assertEqual((self.s(4)["state_reason"], len(self.s(4)["comments"]), len(self.s(2)["comments"])), ("not_planned", 1, 0))

    def test_no_ship_without_a_plan_and_none_of_a_guarded_repo(self):
        steps, self.steps = self.steps, []
        self.put3()
        self.assertIsNone(self.ship())
        self.steps = steps
        self.guarded.add("acme-app")
        self.sweep()
        self.assertIsNone(self.ship())
        self.guarded.clear()
        self.sweep()
        self.assertEqual(len(self.ship()["subs"]), 4)

    def test_a_pass_cut_at_any_write_ends_as_a_whole_one(self):
        def shape():
            return [(it["title"], it["state"], it["labels"], [self.hub.by_id(i)["title"] for i in it["subs"]], [self.hub.by_id(i)["title"] for i in it.get("blocked", [])],
                     self.item(it)) for it in sorted(self.hub.issues.values(), key=lambda it: it["title"])]
        self.put3()
        whole, n = shape(), len(self.hub.calls)
        self.assertGreater(n, 30)
        for cut in range(1, n + 1):
            for lost in False, True:   # the answer refused, or lost with the write done
                with self.subTest(cut=cut, lost=lost):
                    self.doCleanups()
                    self.setUp()
                    real, seen = self.hub.request, []

                    def request(method, url, headers, body=None):
                        seen.append(url)
                        if len(seen) != cut:
                            return real(method, url, headers, body)
                        if lost:
                            real(method, url, headers, body)
                        return 0, None, {}
                    with patch.object(issues, "request", request):
                        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
                    self.run_pass()
                    self.sweep()
                    self.sweep()
                    self.assertEqual(shape(), whole)

    def test_a_ship_whose_issue_is_gone_is_made_anew_twice(self):
        self.put3()
        for left in 2, 1, 0:
            self.hub.gone[self.ship()["number"]] = 410
            old = self.ship()["number"]
            for it in self.hub.issues.values():
                if it["number"] == old:
                    it["body"] = ""
            self.steps[3]["what"] = "round %d" % left   # the table's next write meets it
            self.sweep()
            self.sweep()
            self.assertEqual(self.ship() is not None, left > 0)
            if left:
                self.assertEqual(len(self.ship()["subs"]), 4)
        self.hub.calls.clear()
        self.sweep()
        self.assertEqual(self.hub.calls, [])

    def test_a_new_host_reads_the_ships_back_and_opens_none_again(self):
        self.put3()
        made, body, items = len(self.hub.issues), self.ship()["body"], json.dumps(self.hub.items)
        self.move()
        self.hub.calls.clear()
        self.assertEqual((self.sweep(), self.sweep()), (0, 0))
        self.assertEqual((len(self.hub.issues), self.ship()["body"], json.dumps(self.hub.items)), (made, body, items))
        self.assertEqual({c[1].rpartition("/")[2] for c in self.hub.writes()}, {"graphql"})   # each item asked for what it reads

    def test_a_blocker_whose_answer_was_lost_or_an_older_host_set_goes_with_the_plan(self):
        self.put3()
        self.steps[3]["after"] = ["S3", "S1"]
        with self.lost(lambda m, u, b: m == "POST" and "blocked_by" in u):
            self.assertEqual(self.sweep(), 5)
        self.steps[3]["after"] = ["S3"]
        self.sweep()
        self.assertEqual(self.s(4)["blocked"], [self.s(3)["id"]])
        own = self.job()["id"]
        self.s(4)["blocked"].append(own)   # a person's own
        self.move()
        self.steps[3]["after"] = ["S1"]
        self.sweep()
        self.assertEqual(self.s(4)["blocked"], [own, self.s(1)["id"]])

    def test_a_step_no_job_ran_closes_when_its_plan_drops_it(self):
        self.put3()
        four = self.s(4)
        del self.steps[2:]   # S3 has a job, S4 none
        self.sweep()
        self.assertEqual((four["state"], four["state_reason"], four["labels"], self.item(four)), ("closed", "not_planned", ["step"], ("Done", None)))
        self.assertEqual(self.s(3)["state"], "open")
        self.hub.calls.clear()
        self.sweep()
        self.assertEqual(self.hub.calls, [])
        steps, self.steps = self.steps, []   # a doc that does not read drops nothing
        self.sweep()
        self.assertEqual((steps and self.hub.calls), [])

    def test_a_step_whose_status_does_not_read_stays_as_it_is(self):
        self.put3()
        self.steps[3].update(status=None, status_text="not started. Where it lives")
        self.sweep()
        self.assertEqual((self.s(4)["state"], self.s(4)["labels"], self.s(4)["comments"]), ("open", ["step", "planned"], []))

    def test_a_dropped_step_the_plan_names_again_opens_again(self):
        self.put3()
        four = self.steps.pop()
        self.sweep()
        self.assertEqual(self.s(4)["state"], "closed")
        self.steps.append(four)
        self.sweep()
        self.assertEqual((self.s(4)["state"], self.s(4)["labels"], self.item(self.s(4))), ("open", ["step", "planned"], ("planned", None)))
        self.s(4)["state"] = "closed"   # a person's: left so
        self.sweep()
        self.assertEqual(self.s(4)["state"], "closed")

    def test_after_a_move_a_step_opened_again_closes_with_its_doc_and_a_persons_stays(self):
        for word, why in ("done 2026-11-13", "completed"), (None, "not_planned"):
            for person in False, True:
                with self.subTest(word=word, person=person):
                    self.doCleanups()
                    self.setUp()
                    self.put3()
                    four = self.steps.pop()
                    self.sweep()
                    if person:
                        self.s(4).update(state="open", state_reason="reopened")
                    else:
                        self.steps.append(four)
                        self.sweep()
                    self.assertEqual(self.s(4)["state"], "open")
                    self.move()
                    self.steps = self.steps[:3] + ([dict(four, status="done", status_text=word)] if word else [])
                    self.sweep()
                    self.sweep()
                    self.assertEqual((self.s(4)["state"], self.s(4)["state_reason"]), ("open", "reopened") if person else ("closed", why))

    def test_after_a_move_a_dropped_step_named_again_opens_again(self):
        self.put3()
        four = self.steps.pop()
        self.sweep()
        self.move()
        self.sweep()
        self.assertEqual((self.s(4)["state"], len(self.s(4)["comments"])), ("closed", 1))
        self.steps.append(four)
        self.sweep()
        self.assertEqual((self.s(4)["state"], self.s(4)["labels"]), ("open", ["step", "planned"]))
        self.s(4).update(state="closed", state_reason="not_planned")   # a person's, which leaves the label: left so
        self.move()
        self.sweep()
        self.assertEqual(self.s(4)["state"], "closed")

    def test_a_dropped_steps_close_with_no_answer_is_known_and_said(self):
        for lands in True, False:
            for named in True, False:
                with self.subTest(lands=lands, named=named):
                    self.doCleanups()
                    self.setUp()
                    self.put3()
                    four = self.steps.pop()
                    with self.lost(lambda m, u, b: m == "PATCH" and (b or {}).get("state") == "closed", lands=lands):
                        self.assertEqual(self.sweep(), 5)
                    if not named:
                        self.sweep()
                        self.assertEqual((self.s(4)["state"], len(self.s(4)["comments"])), ("closed", 1))
                    self.steps.append(four)
                    self.sweep()
                    self.assertEqual((self.s(4)["state"], self.s(4)["labels"]), ("open", ["step", "planned"]))
                    self.assertEqual(self.add(("put", "e4", dict(branch="claude/x/s4", steps=["docs/harbour-2026-11-10.md S4"]))), 0)
                    self.assertEqual(self.s(4)["labels"], ["step", "queued"])

    def test_a_dropped_step_whose_issue_is_gone_for_good_is_asked_after_no_more(self):
        self.put3()
        four = self.steps.pop()
        self.sweep()
        path = Path(self.tmp.name, "state", "state.json")
        st = json.loads(path.read_text())
        st["lost"][SHIP + "#S4"] = w.REMAKE_MAX
        path.write_text(json.dumps(st))
        self.hub.gone[self.s(4)["number"]] = 410
        self.steps.append(four)
        self.sweep()
        self.sweep()
        self.hub.calls.clear()
        self.sweep()
        self.assertEqual(self.hub.calls, [])

    def test_after_a_move_a_later_step_of_an_old_jobs_brief_is_not_dropped(self):
        self.assertEqual(self.add(("put", "e1", dict(self.ON3, steps=["docs/harbour-2026-11-10.md S3", "docs/harbour-2026-11-10.md S4"])), ("start", "e1", self.RUNS)), 0)
        self.add(self.ENDS)
        self.assertEqual((self.s(4)["labels"], self.s(4)["subs"]), (["step", "running"], []))
        self.rows = []
        self.clock[0] += w.KEEP_CLOSED + 86400
        self.move()
        del self.steps[2:]
        self.sweep()
        self.assertEqual([self.s(n)["state"] for n in (3, 4)], ["open", "open"])

    def plan4(self, word):
        """S4 left out of the plan (None), or in it reading WORD."""
        self.steps = self.steps[:3] + ([step(4, word, after=["S3"])] if word is not None else [])

    def back_after(self, *words):
        """The role on another host for a sweep of each of WORDS, S4's in turn, and back here; no job line meanwhile."""
        with patch.dict(base.os.environ, {"HELM_ISSUES_STATE": str(Path(self.tmp.name, "state-b"))}):
            self.clock[0] += 100
            self.assertEqual(self.run_pass(), 0)
            for word in words:
                self.plan4(word)
                self.sweep()
        self.clock[0] += 100
        p = patch.object(w, "AWAY", 90)
        p.start()
        self.addCleanup(p.stop)

    def test_a_role_that_comes_back_takes_in_what_the_other_host_did_to_a_step(self):
        # what A's plan reads before, what B's does, and after: S4's issue then
        for before, there, after, want in (((), (None,), "not started", ("open", "reopened")), ((None,), ("not started",), "done 2026-11-13", ("closed", "completed")),
                                           ((None,), ("not started",), None, ("closed", "not_planned")), ((), ("done 2026-11-13",), "done 2026-11-13", ("closed", "completed"))):
            with self.subTest(before=before, there=there, after=after):
                self.doCleanups()
                self.setUp()
                self.put3()
                for word in before:
                    self.plan4(word)
                    self.sweep()
                self.back_after(*there)
                self.plan4(after)
                self.sweep()
                self.sweep()
                self.assertEqual((self.s(4)["state"], self.s(4)["state_reason"]), want)
                self.assertEqual(self.item(self.s(4))[0], "planned" if want[0] == "open" else "Done")
                self.assertEqual("[S4]" in self.ship()["body"], after is not None)
                self.assertNotIn("another host wrote", " ".join(self.out))

    def test_a_role_that_comes_back_takes_in_a_ships_close_and_a_blocker(self):
        self.put3()
        self.word = "built"
        self.back_after("not started")
        self.assertEqual(self.ship()["state"], "closed")
        self.word = "building"
        self.sweep()
        self.assertEqual((self.ship()["state"], self.item(self.ship())), ("open", ("running", None)))
        with patch.object(sys.modules[__name__], "step", lambda n, status, after: step_(n, status, ["S3", "S1"])):
            self.back_after("not started")
        self.assertEqual(len(self.s(4)["blocked"]), 2)
        self.plan4("not started")
        self.sweep()
        self.assertEqual(self.s(4)["blocked"], [self.s(3)["id"]])

    def test_a_ship_a_person_closed_stays_closed_through_a_gap(self):
        self.put3()
        self.clock[0] += 600
        self.ship().update(state="closed", state_reason="completed", closed_at=self.hub.stamp(), updated_at=self.hub.stamp())
        self.clock[0] += 600
        self.assertEqual(self.run_pass(), 0)
        with patch.object(w, "AWAY", 90):
            self.clock[0] += 900
            self.assertEqual((self.run_pass(), self.run_pass()), (0, 0))
        self.sweep()
        self.assertEqual(self.ship()["state"], "closed")

    def gap(self):
        """Ten minutes with no pass here, and none anywhere else."""
        self.clock[0] += 600
        with patch.object(w, "AWAY", 90):
            self.assertEqual(self.run_pass(), 0)

    def by_hand(self, n, state, reason):
        self.s(n).update(state=state, state_reason=reason, closed_at=self.hub.stamp() if state == "closed" else None, updated_at=self.hub.stamp())

    def test_a_step_a_person_opened_again_stays_open_through_a_gap(self):
        self.put3()
        self.by_hand(3, "closed", "completed")   # its landing's keyword
        self.steps[2].update(status="done", status_text="done 2026-11-13")
        self.sweep()
        for n in 1, 3:
            self.by_hand(n, "open", "reopened")
        self.gap()
        self.sweep()
        self.assertEqual([(self.s(n)["state"], self.s(n)["comments"]) for n in (1, 3)], [("open", [])] * 2)

    def test_the_label_a_closed_step_missed_is_written_though_it_opened_in_a_gap(self):
        for last, want in (self.RUNS, "running"), (dict(state="parked", was="running", why="its run failed"), "stopped"):
            with self.subTest(want=want):
                self.doCleanups()
                self.setUp()
                self.add(("put", "e1", self.ON3), ("claim", "e1", dict(state="claimed", claimed_by="mac-b")))
                self.by_hand(3, "closed", "not_planned")
                self.add(("start", "e1", self.RUNS))
                if want == "stopped":
                    self.add(("word", "e1", last))
                self.by_hand(3, "open", "reopened")
                self.gap()
                self.sweep()
                self.sweep()
                self.assertEqual((self.s(3)["labels"], self.item(self.s(3))[0]), (["step", want], want))

    def test_a_drops_close_with_no_answer_is_said_after_a_gap_too(self):
        self.put3()
        self.plan4(None)
        with self.lost(lambda m, u, b: m == "PATCH" and (b or {}).get("state") == "closed"):
            self.assertEqual(self.sweep(), 5)
        self.gap()
        self.sweep()
        self.assertEqual((self.s(4)["state"], len(self.s(4)["comments"])), ("closed", 1))

    def test_a_finished_step_whose_word_stops_reading_stays_closed(self):
        self.put3()
        for x in self.steps[:2]:
            x.update(status=None, status_text="landed")
        self.sweep()
        self.move()
        self.sweep()
        self.assertEqual([self.s(n)["state"] for n in (1, 2)], ["closed", "closed"])

    def test_a_born_steps_close_with_no_answer_opens_again_all_the_same(self):
        for sweeps in 0, 2:
            with self.subTest(sweeps=sweeps):
                self.doCleanups()
                self.setUp()
                with self.lost(lambda m, u, b: m == "PATCH" and (b or {}).get("state") == "closed"):
                    self.assertEqual(self.add(("put", "e1", self.ON3)), 5)
                for _ in range(sweeps):
                    self.sweep()
                self.assertEqual(self.s(1)["state"], "closed")
                self.steps[0].update(status="not started", status_text="not started")
                self.sweep()
                self.assertEqual((self.s(1)["state"], self.s(1)["labels"]), ("open", ["step", "planned"]))

    def test_a_step_found_by_its_marker_keeps_the_label_it_was_made_with(self):
        for made, now, want in ("done", "not started", ("open", ["step", "planned"])), ("not started", "done", ("closed", ["step"])):
            with self.subTest(made=made):
                self.doCleanups()
                self.setUp()
                self.steps[0].update(status=made, status_text=made)
                with self.lost(lambda m, u, b: m == "POST" and "Step S1 of" in (b or {}).get("title", "")):
                    self.assertEqual(self.add(("put", "e1", self.ON3)), 5)
                self.steps[0].update(status=now, status_text=now)
                self.sweep()
                self.sweep()
                self.assertEqual((self.s(1)["state"], self.s(1)["labels"]), want)

    def test_a_day_row_from_before_the_states_passes_a_gap(self):
        self.put3()
        self.add(("put", "o1", dict(branch="claude/one")))
        path = Path(self.tmp.name, "state", "state.json")
        st = json.loads(path.read_text())
        for d in st["days"].values():
            del d["open"]
        path.write_text(json.dumps(st))
        self.gap()

    def test_a_dropped_step_that_comes_back_done_closes_as_completed(self):
        for cut in None, "open", "closed":   # no answer to the opening, or to the close after it
            for person in (False, True) if not cut else (False,):
                with self.subTest(cut=cut, person=person):
                    self.doCleanups()
                    self.setUp()
                    self.put3()
                    self.plan4(None)
                    self.sweep()
                    if person:
                        self.by_hand(4, "open", "reopened")
                    self.plan4("done 2026-11-13")
                    if cut:
                        with self.lost(lambda m, u, b: m == "PATCH" and (b or {}).get("state") == cut):
                            self.assertEqual(self.sweep(), 5)
                    self.sweep()
                    self.sweep()
                    self.assertEqual((self.s(4)["state"], self.s(4)["state_reason"]), ("open", "reopened") if person else ("closed", "completed"))

    def test_the_table_is_not_edited_by_a_pass_that_only_opens_a_step(self):
        self.put3()
        before = self.ship()["body"]
        self.add(("requeue", "e1", dict(state="queued")), ("put", "e9", dict(branch="claude/x/s9", steps=["docs/harbour-2026-11-10.md S9"])))
        self.assertIsNotNone(self.s(9))
        self.assertEqual(self.ship()["body"], before)
        self.sweep()
        self.assertNotEqual(self.ship()["body"], before)

    def test_a_ship_whose_docs_word_stops_reading_stays_as_it_is(self):
        self.put3()
        for self.word, want in (None, "open"), ("built", "closed"), (None, "closed"), ("building", "open"):
            self.sweep()
            self.assertEqual(self.ship()["state"], want)

    def test_a_drops_close_with_no_answer_is_said_though_a_job_named_it_since(self):
        self.put3()
        self.plan4(None)
        with self.lost(lambda m, u, b: m == "PATCH" and (b or {}).get("state") == "closed"):
            self.assertEqual(self.sweep(), 5)
        self.add(("put", "e4", dict(branch="claude/x/s4", steps=["docs/harbour-2026-11-10.md S4"])))
        self.sweep()
        self.assertEqual((self.s(4)["state"], len(self.s(4)["comments"])), ("closed", 1))
        self.hub.calls.clear()
        self.sweep()
        self.assertEqual(self.hub.calls, [])
        self.plan4("not started")
        self.sweep()
        self.assertEqual((self.s(4)["state"], self.s(4)["labels"]), ("open", ["step", "queued"]))

    def test_a_step_gone_for_good_whose_blockers_change_is_asked_after_no_more(self):
        self.put3()
        path = Path(self.tmp.name, "state", "state.json")
        st = json.loads(path.read_text())
        st["lost"][SHIP + "#S4"] = w.REMAKE_MAX
        path.write_text(json.dumps(st))
        self.hub.gone[self.s(4)["number"]] = 410
        self.steps[3]["after"] = ["S1"]
        self.sweep()
        self.sweep()
        self.hub.calls.clear()
        self.sweep()
        self.assertEqual(self.hub.calls, [])
        self.hub.gone.clear()   # there after all: a job's word finds it
        self.add(("put", "e4", dict(branch="claude/x/s4", steps=["docs/harbour-2026-11-10.md S4"])))
        self.sweep()
        self.assertEqual((self.s(4)["labels"], self.s(4)["blocked"]), (["step", "queued"], [self.s(1)["id"]]))

    def test_a_dropped_step_back_with_a_word_that_does_not_read_opens_again(self):
        self.put3()
        self.plan4(None)
        self.sweep()
        self.plan4("not started")
        self.steps[3].update(status=None, status_text="")
        self.sweep()
        self.assertEqual((self.s(4)["state"], self.s(4)["labels"]), ("open", ["step", "planned"]))

    def test_a_step_opened_closed_opens_once_its_plan_has_it_undone(self):
        for move in False, True:
            with self.subTest(move=move):
                self.doCleanups()
                self.setUp()
                self.put3()
                self.s(2)["comments"].append("a person's")
                if move:
                    self.move()
                    self.sweep()
                    self.assertEqual([self.s(n)["state"] for n in (1, 2)], ["closed", "closed"])
                for x in self.steps[:2]:
                    x.update(status="not started", status_text="not started")
                self.sweep()
                self.assertEqual([(self.s(n)["state"], self.s(n)["labels"]) for n in (1, 2)], [("open", ["step", "planned"])] * 2)
                self.hub.calls.clear()
                self.sweep()
                self.assertEqual(self.hub.calls, [])

    def test_a_ship_whose_every_step_is_gone_still_closes(self):
        self.steps = [step(3)]
        self.put3()
        self.add(self.ENDS)
        old = self.s(3)
        old["body"], self.hub.gone[old["number"]] = "", 410
        self.steps[0].update(status="done", status_text="done 2026-11-13")
        self.sweep()
        self.word = "built"
        self.sweep()
        self.sweep()
        self.assertEqual((self.ship()["state"], self.s(3)["state"]), ("closed", "closed"))

    def test_a_later_step_of_a_running_job_made_anew_has_its_label(self):
        self.add(("put", "e1", dict(self.ON3, steps=["docs/harbour-2026-11-10.md S3", "docs/harbour-2026-11-10.md S4"])), ("start", "e1", self.RUNS))
        old = self.s(4)
        old["body"], self.hub.gone[old["number"]] = "", 410
        self.steps[3]["after"] = ["S1"]
        self.sweep()
        self.sweep()
        self.sweep()
        self.assertEqual((self.s(4)["labels"], self.item(self.s(4))), (["step", "running"], ("running", "mac-b")))

    def test_after_a_move_a_step_an_old_job_ran_is_not_dropped(self):
        self.put3()
        self.add(self.ENDS)
        self.rows = []
        self.clock[0] += w.KEEP_CLOSED + 86400
        self.move()
        del self.steps[2:]
        self.sweep()
        self.assertEqual([self.s(n)["state"] for n in (3, 4)], ["open", "closed"])

    def test_a_born_step_whose_close_was_cut_and_that_is_undone_reads_planned(self):
        with self.lost(lambda m, u, b: m == "PATCH" and (b or {}).get("state") == "closed", lands=False):
            self.assertEqual(self.add(("put", "e1", self.ON3)), 5)
        self.steps[0].update(status="not started", status_text="not started")
        self.sweep()
        self.assertEqual((self.s(1)["state"], self.s(1)["labels"]), ("open", ["step", "planned"]))

    def test_a_ships_close_with_no_answer_is_sent_again(self):
        self.put3()
        for word, back, want in ("built", "building", "open"), ("building", "built", "closed"):
            if back == "built":
                self.word = back
                self.sweep()
            self.word = word
            with self.lost(lambda m, u, b: m == "PATCH" and u.endswith("/%d" % self.ship()["number"]) and "state" in b):
                self.assertEqual(self.sweep(), 5)
            self.word = back
            self.sweep()
            self.assertEqual(self.ship()["state"], want)

    def test_a_branch_with_a_stop_after_it_is_found(self):
        self.steps[0]["status_text"] = "done 2026-11-12 claude/x/harbour-s1. Landed"
        self.put3()
        self.assertIn("head%3Aclaude%2Fx%2Fharbour-s1)", self.ship()["body"])

    def test_a_born_step_that_vanishes_ends_no_pass(self):
        self.put3()
        path = Path(self.tmp.name, "state", "state.json")
        st = json.loads(path.read_text())
        st["steps"][SHIP + "#S1"].update(born=True, want="planned", state=None, open=False)
        st["steps"][SHIP + "#S1"].pop("settled")
        path.write_text(json.dumps(st))
        self.steps[0].update(status="not started", status_text="not started")
        self.steps.append(step(5))
        self.hub.gone[self.s(1)["number"]] = 410
        self.assertEqual(self.add(("put", "e5", dict(branch="claude/x/s5", steps=["docs/harbour-2026-11-10.md S5"]))), 0)

    def test_an_idle_sweep_writes_no_state_a_step(self):
        self.put3()
        self.sweep()
        saves = []
        real = w.Writer.save
        with patch.object(w.Writer, "save", lambda x: saves.append(1) or real(x)):
            self.sweep()
        self.assertLessEqual(len(saves), 2)


class TestBoard(ShipBase):
    def test_a_project_the_token_may_not_write_spends_nothing(self):
        self.hub.can = False
        self.put3()
        self.assertEqual((len(self.hub.gql), self.hub.items), (1, {}))
        self.assertIn("the token may not write it", "\n".join(self.out))
        self.hub.can, real = True, self.hub.graphql
        self.hub.graphql = lambda q, v: real(q, v) if "projectV2(number" in q else (200, {"errors": [{"type": "FORBIDDEN", "message": "no"}]}, {})
        self.clock[0] += w.PROJECT_RETRY
        spent = len(self.state()["content"])
        for _ in range(5):
            self.assertEqual(self.run_pass(), 0)
        self.assertLessEqual(len(self.state()["content"]), spent + 1)   # one add, then none for an hour
        for _ in range(w.SETTLE_TRIES + 2):
            self.clock[0] += w.PROJECT_RETRY
            self.run_pass()
        self.hub.graphql = real   # the scope mended: every one gets there
        self.clock[0] += w.PROJECT_RETRY
        self.run_pass()
        self.assertEqual([self.item(self.s(n))[0] for n in (1, 2, 3, 4)], ["Done", "Done", "running", "planned"])

    def test_the_projects_adds_leave_the_jobs_lines_room(self):
        with patch.object(w, "HOUR_CONTENT_MAX", 20), patch.object(w, "LINES_KEEP", 10):
            self.assertEqual(self.add(("put", "e1", self.ON3)), 5)
            n = len(self.job()["comments"])
            self.add(("claim", "e1", dict(state="claimed")))
            self.assertEqual(len(self.job()["comments"]), n + 1)

    def test_after_a_move_a_host_the_log_forgot_stands(self):
        self.put3()
        self.rows = []
        self.move()
        self.sweep()
        self.assertEqual(self.item(self.s(3)), ("running", "mac-b"))

    def test_a_step_its_plan_dropped_says_nothing_of_the_ship(self):
        self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS), ("depart", "e1", dict(action="removed", state="running", why="its run ended: failed")))
        self.assertEqual((self.s(3)["labels"], self.item(self.ship())), (["step", "stopped"], ("stopped", None)))
        del self.steps[2]
        self.sweep()
        self.assertEqual((self.s(3)["state"], self.item(self.ship())), ("open", ("planned", None)))

    def test_a_full_hour_of_adds_holds_up_no_field_of_an_item_already_there(self):
        self.put3()
        path = Path(self.tmp.name, "state", "state.json")
        st = json.loads(path.read_text())
        del st["steps"][SHIP + "#S1"]["board"]
        path.write_text(json.dumps(st))
        with patch.object(w, "HOUR_CONTENT_MAX", len(st["content"]) + 5), patch.object(w, "LINES_KEEP", 4):
            self.assertEqual(self.add(("requeue", "e1", dict(state="queued"))), 5)
        self.assertEqual(self.item(self.s(3)), ("queued", None))

    def test_an_answer_with_no_body_ends_the_pass(self):
        self.hub.graphql = lambda q, v: (200, None, {})
        self.assertEqual(self.add(("put", "e1", self.ON3)), 5)

    def test_after_a_move_the_project_reads_as_the_issues_do(self):
        self.put3()
        self.add(("put", "o1", dict(branch="claude/one")), ("depart", "o1", dict(action="removed", state="queued", why="cancelled")))
        day = self.day()
        self.assertEqual(self.item(day), ("Done", None))
        self.s(4).update(state="closed", closed_at=self.hub.stamp())   # its landing's keyword, no pass since
        self.move()
        self.run_pass()   # the arming writes nothing
        self.assertEqual(self.item(self.s(4)), ("Done", None))
        self.add(self.ENDS, ("put", "e2", {}), ("put", "o2", dict(branch="claude/two")))
        self.assertEqual((self.item(self.s(3)), self.item(day)), (("queued", None), (None, None)))   # the older host's Host and Done, cleared

    def test_a_ship_closed_long_before_a_move_reads_done_once_it_opens_and_closes_again(self):
        self.put3()
        self.word = "built"
        self.sweep()
        self.clock[0] += w.OFF_AFTER + 60
        self.move()
        for self.word, want in ("building", "running"), ("built", "Done"):
            self.sweep()
            self.assertEqual(self.item(self.ship()), (want, None))

    def test_a_field_write_with_no_answer_is_asked_after(self):
        self.put3()
        self.add(self.ENDS, ("put", "e2", {}))
        with self.lost(lambda m, u, b: b and "claimed" in json.dumps(b) and "query" in b and "opt-" in json.dumps(b)):
            self.assertEqual(self.add(("claim", "e2", dict(state="claimed", claimed_by="node-a"))), 5)
        self.assertEqual(self.item(self.s(3)), ("claimed", "node-a"))
        self.add(("requeue", "e2", dict(state="queued")))
        self.assertEqual((self.s(3)["labels"], self.item(self.s(3))), (["step", "queued"], ("queued", None)))

    def test_status_options_in_other_letters_are_the_same_and_a_missing_one_is_said(self):
        self.hub.options = {n.title(): i for n, i in OPTIONS.items() if n != "planned"}
        self.put3()
        self.assertEqual((self.item(self.s(3)), self.item(self.s(4))), (("Running", "mac-b"), (None, None)))
        self.assertIn("no Status option for planned", "\n".join(self.out))
        self.hub.options["Planned"] = OPTIONS["planned"]
        self.clock[0] += w.PROJECT_EVERY
        self.run_pass()
        self.assertEqual(self.item(self.s(4)), ("Planned", None))

    def test_a_number_alone_is_no_project_and_a_passing_no_keeps_the_ids(self):
        self.put3()
        self.hub.gql_errors = [{"type": "INTERNAL", "message": "try again"}]
        self.clock[0] += w.PROJECT_EVERY
        self.assertEqual(self.add(("claim", "e1", dict(state="claimed"))), 0)
        self.assertEqual(self.item(self.s(3))[0], "claimed")
        (self.cfg / "helm/ships-project").write_text("7\n")
        self.clock[0] += w.PROJECT_EVERY
        n = len(self.hub.gql)
        self.run_pass()
        self.assertEqual(len(self.hub.gql), n)
        self.assertIn("write user/<login>/<n> or org/<login>/<n>", "\n".join(self.out))

    def test_ships_steps_and_days_stand_on_the_project_and_no_job(self):
        self.put3()
        self.add(("put", "o1", dict(branch="claude/one")))
        self.assertEqual([self.item(self.s(n)) for n in (1, 2, 3, 4)], [("Done", None), ("Done", None), ("running", "mac-b"), ("planned", None)])
        self.assertEqual((self.item(self.ship()), self.item(self.day())), (("running", None), (None, None)))
        self.assertEqual(len(self.hub.items), 6)
        self.add(("depart", "o1", dict(action="removed", state="queued", why="cancelled")), self.ENDS, ("put", "e2", {}))
        self.assertEqual((self.item(self.day()), self.item(self.s(3)), self.item(self.ship())), (("Done", None), ("queued", None), ("queued", None)))

    def test_a_graphql_no_is_that_items_and_a_limit_ends_the_pass(self):
        self.add(("put", "o1", dict(branch="claude/one")))
        self.assertEqual(self.item(self.day()), (None, None))
        self.hub.gql_errors = [{"type": "NOT_FOUND", "message": "Could not resolve"}]
        self.put3()
        self.assertEqual(sum(x["Status"] is not None for x in self.hub.items.values()), 4)   # one of five waits
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(sum(x["Status"] is not None for x in self.hub.items.values()), 5)
        self.hub.gql_errors = [{"type": "RATE_LIMITED", "message": "API rate limit exceeded"}]
        self.assertEqual(self.add(("claim", "e1", dict(state="claimed"))), 5)
        self.hub.calls.clear()
        self.assertEqual((self.run_pass(), self.hub.calls), (0, []))   # inside the wait
        self.clock[0] += 60
        self.assertEqual(self.run_pass(), 0)
        self.assertEqual(self.item(self.s(3))[0], "claimed")

    def test_an_item_always_refused_is_left_after_its_tries(self):
        self.put3()
        real = self.hub.graphql
        self.hub.graphql = lambda q, v: real(q, v) if "projectV2(number" in q else (200, {"errors": [{"type": "NOT_FOUND", "message": "gone"}]}, {})
        self.assertEqual(self.add(("claim", "e1", dict(state="claimed"))), 0)
        for _ in range(w.SETTLE_TRIES):
            self.run_pass()
        self.hub.calls.clear()
        self.assertEqual((self.run_pass(), self.hub.calls), (0, []))

    def test_a_project_that_does_not_answer_leaves_the_labels(self):
        for spoil in (lambda: self.hub.gql_errors.append({"type": "INSUFFICIENT_SCOPES", "message": "needs project"}), lambda: setattr(self.hub, "fields", False)):
            self.doCleanups()
            self.setUp()
            spoil()
            self.put3()
            self.assertEqual((self.hub.items, self.s(3)["labels"], len(self.hub.gql)), ({}, ["step", "running"], 1))
            self.assertIn("the labels alone carry the state", "\n".join(self.out))
            self.run_pass()
            self.assertEqual(len(self.hub.gql), 1)   # asked again in an hour
            self.hub.fields = True
            self.clock[0] += w.PROJECT_RETRY
            self.run_pass()
            self.assertEqual(self.item(self.s(3)), ("running", "mac-b"))

    def test_with_no_project_nothing_is_asked(self):
        (self.cfg / "helm/ships-project").write_text("")
        self.put3()
        self.assertEqual((self.hub.gql, len(self.ship()["subs"])), ([], 4))

    def test_a_dry_run_says_each_write_a_real_pass_makes(self):
        self.rows = []
        self.assertEqual(self.run_pass(dry=True), 0)
        self.hub.calls.clear()
        with patch.object(self, "run_pass", lambda: 0):
            self.add(("put", "e1", self.ON3), ("start", "e1", self.RUNS))
        self.out.clear()
        self.assertEqual(self.run_pass(dry=True), 0)
        would = [tuple(x.split(" ")[1:3]) for x in self.out if x.startswith("would ")]
        self.assertEqual(self.hub.calls, [])
        self.assertEqual(self.run_pass(), 0)
        plain = lambda calls: [(m, re.sub(r"\d+", "N", p)) for m, p in calls]
        real = [c[:2] for c in self.hub.writes() if not (c[1] == "/graphql" and "query" in c[2]["query"][:5])]
        self.assertEqual(plain(would), plain(real))
        self.assertGreater(len(would), 25)


class TestPlan(unittest.TestCase):
    def test_a_docs_plan_reads_its_lines_and_its_address(self):
        text = "# Harbour — a table\n\nStatus: building — action plan: 0 of 1 steps done\n\n## Action plan\n\n- **S1 — a** — x · after: D1 · status: not started\n"
        with tempfile.TemporaryDirectory() as d:
            root = Path(d, "app")
            (root / "docs").mkdir(parents=True)
            (root / "docs/a b.md").write_text(text)
            git = lambda *a: subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)
            git("init", "-q", "-b", "main")
            git("add", "-A")
            git("commit", "-qm", "p")
            git("remote", "add", "origin", "https://github.com/acme-co/acme.git")
            with patch.object(w._common(), "PROJECTS", Path(d)):
                p = w.doc_plan("app", "docs/a b.md")
        self.assertEqual((p["word"], p["title"], p["status"]), ("building", "Harbour — a table", "building — action plan: 0 of 1 steps done"))
        self.assertEqual((p["url"], p["steps"][0]["line"], p["steps"][0]["after"]), ("https://github.com/acme-co/acme/blob/main/docs/a%20b.md", 6, ["D1"]))


if __name__ == "__main__":
    unittest.main()
