"""The bugs' own weekly line (backlog-flow S5): a start charged the median landed fix, the line and its day count, who
leads and who only rides, the order of the leads, and the pull request's label. No fleet, no network: GitHub, the usage
records and a start are stand-ins; the rank, the sources and the pass are the real ones."""
import copy
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

import test_backlog as fixtures
import test_backlog_start as base
import backlog_bugs as bugs
import backlog_start as st

b, s = fixtures.b, fixtures.s
bug, lead, rider, step = base.bug, base.lead, base.rider, base.step
HELM = Path(__file__).resolve().parents[1]
DAY, T0 = 86400, 1_766_000_000
EST = {"cost_list": 35.0, "ci_minutes": 0}


def limits(**kw):
    return dict({k: str(v) for k, v in b.LIMITS.items()}, **{k.replace("_", "-"): str(v) for k, v in kw.items()})


def held(**kw):
    return bug(**dict({"takeable": False, "approvable": True, "group": "word", "decisions": 1,
                       "word_why": "held: it starts on your approve alone"}, **kw))


def latent(n, **kw):
    return rider(n, **dict({"takeable": False, "approvable": False, "latent": True, "latent_why": None, "blocked": True,
                            "blocked_why": bugs.LATENT_WHY, "word_why": bugs.LATENT_WHY}, **kw))


def row(at, cost=35.0, **kw):
    return dict({"key": "bug:x", "kind": "bug", "project": "demo", "state": "started", "cost_list": cost, "at": at}, **kw)


class Price(base.PassBase):
    def put(self, **kw):
        p = bugs.price_path(self.common)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(dict({"version": 1, "at": T0, "n": 12, "median": 41.5}, **kw)))

    def test_the_prior_holds_until_ten_landed_fixes_are_read(self):
        self.assertEqual(bugs.read_price(self.common), (35.0, 0))
        for kw, want in ((dict(), (41.5, 12)), (dict(n=10), (41.5, 10)), (dict(n=9), (35.0, 9)), (dict(median=None), (35.0, 12)),
                         (dict(median=0), (35.0, 12)), (dict(median=float("nan")), (35.0, 12)), (dict(n="12"), (35.0, 0)),
                         (dict(version=2), (35.0, 0))):
            with self.subTest(kw=kw):
                self.put(**kw)
                self.assertEqual(bugs.read_price(self.common), want)

    def test_a_bugs_estimate_is_the_landed_fix_whatever_its_size(self):
        for price, want, words in (((35.0, 3), 35.0, "landed fix prior, 3 of 10 read"), ((41.5, 12), 41.5, "median landed fix, n 12")):
            for size, lines in (("xs", 20), ("s", 100), ("l", 1081)):
                i = b.item("demo", "bug", "bug:k", "x", source="bug", lines=lines, size=size)
                est = b.estimate(i, dict(b.PRIORS, fix_price=price), .01, {})
                self.assertEqual((est["cost_list"], est["cost_eff"]), (want, round(want * .01, 4)))
                self.assertIn(words, json.dumps(est))
        i = b.item("demo", "todo", "demo:TODO.md[x]", "x", source="todo")
        self.assertNotEqual(b.estimate(i, dict(b.PRIORS, fix_price=(41.5, 12)), .01, {})["cost_list"], 41.5)

    def refresh(self, costs, merged, now=T0, roots=("/r",)):
        ops = type("Ops", (), {"OPS": None, "ops_land": type("L", (), {"fix_costs": staticmethod(lambda o, since: costs)})})
        heads = None if merged is None else [{"headRefName": m} for m in merged]
        with patch.object(b, "load_peer", return_value=ops), patch.object(bugs, "gh_prs", return_value=heads) as asked:
            return bugs.refresh_price(self.common, set(roots), now), asked.call_count

    def test_the_price_is_the_median_of_the_merged_landings_read_once_a_day(self):
        costs = {"b%d" % n: (10.0 * n, True) for n in range(1, 12)}
        costs.update(unlanded=(900.0, False), closed=(900.0, True), free=(0.0, True))
        merged = [k for k in costs if k != "closed"]
        self.assertEqual(self.refresh(costs, merged), (None, 1))
        self.assertEqual(bugs.read_price(self.common), (60.0, 11))
        self.assertEqual(self.refresh({}, [], now=T0 + DAY - 1), (None, 0))   # once a day
        self.assertIn("1 landed fixes read", self.refresh({"b1": (10.0, True)}, ["b1"], now=T0 + 1.5 * DAY)[0])
        self.assertEqual(bugs.read_price(self.common), (60.0, 11), "records that lost some fixes measure nothing")
        bugs.price_path(self.common).unlink()
        self.assertEqual(self.refresh(costs, merged, now=T0), (None, 1))
        for got, prs, why in ((None, merged, "usage records did not read"), (costs, None, "pull requests did not read")):
            self.assertIn(why, self.refresh(got, prs, now=T0 + 2 * DAY)[0])
            self.assertEqual(bugs.read_price(self.common), (60.0, 11), "an unread read leaves the price standing")
        self.assertIsNotNone(self.refresh(costs, merged, now=T0 + 2 * DAY, roots=())[0])
        bugs.price_path(self.common).unlink()
        self.assertEqual(self.refresh({"b1": (10.0, True)}, ["b1"]), (None, 1))
        self.assertEqual(bugs.read_price(self.common), (35.0, 1))

    def test_a_repo_that_does_not_read_or_a_file_that_does_not_write_ends_nothing(self):
        costs = {"b%d" % n: (20.0, True) for n in range(12)}
        ops = type("Ops", (), {"OPS": None, "ops_land": type("L", (), {"fix_costs": staticmethod(lambda o, since: costs)})})
        heads = {"/good": [{"headRefName": k} for k in costs], "/bad": None}
        with patch.object(b, "load_peer", return_value=ops), patch.object(bugs, "gh_prs", side_effect=lambda root, *a: heads[root]):
            self.assertIn("1 of 2 repos", bugs.refresh_price(self.common, {"/good", "/bad"}, T0))
            self.assertEqual(bugs.read_price(self.common), (20.0, 12))
            with patch.object(bugs.os, "replace", side_effect=OSError("full")):
                self.assertIn("did not write", bugs.refresh_price(self.common, {"/good"}, T0 + 2 * DAY))
        with patch.object(b, "load_peer", return_value=None):
            self.assertIn("usage records did not read", bugs.refresh_price(self.common, {"/good"}, T0 + 3 * DAY))

    def test_a_dry_run_reads_no_price_and_labels_nothing(self):
        self.items = [bug()]
        with patch.object(bugs, "refresh_price", return_value=None) as price, patch.object(bugs, "label_prs") as label:
            self.run_pass(dry_run=True)
            self.assertFalse(price.called or label.called)
            self.run_pass(arm="off")
            self.assertEqual((price.call_count, label.call_count), (1, 0))


class BugLine(base.PassBase):
    """The Line in the pass: what it charges, refuses and counts."""

    def setUp(self):
        super().setUp()
        p = patch.object(st, "public_repos", return_value=(["pubrepo"], None))
        p.start()
        self.addCleanup(p.stop)
        self.items = [bug(est=EST)]
        self.bug_line = {"week": 735.0, "share": {"demo": 735.0}, "price": 35.0, "priced": 0, "inflow": {"demo": 2.4}}

    def one(self, started=(), **kw):
        st.save_started([dict(r) for r in started])
        self.started = []
        rec = self.run_pass(**kw)
        return rec["items"][0]["verdict"], rec["items"][0]["why"], rec

    def test_a_start_is_charged_the_measured_cost(self):
        self.items = [bug(est=dict(EST, cost_list=41.5), labelled_takeable=True)]
        self.assertEqual(self.one()[0], "start")
        rows = st.load_started()
        self.assertEqual([(r["key"], r["cost_list"], r["road"], r["takeable"]) for r in rows], [("bug:k12", 41.5, "desk", True)])
        line = bugs.line_of({"bug_line": self.bug_line}, rows, time.time())
        self.assertEqual((line.spent["demo"], line.day["demo"]), (41.5, 1))

    def test_a_spent_line_refuses_a_bug_and_leaves_the_steps_their_envelope(self):
        now = time.time()
        spent = [row(now - 2 * DAY - n, node_id="I%d" % n) for n in range(20)]   # $700 of $735: one more fits
        self.assertEqual(self.one(spent)[0], "start")
        self.items = [bug(est=EST), step()]
        verdict, why, rec = self.one(spent + [row(now - 2 * DAY, node_id="I_more")])
        self.assertEqual((verdict, self.started), ("skip", ["demo:docs/route.md#S2"]))
        self.assertIn("helm/bug-week-list-usd", why)
        # a week later it is whole again; and the envelope's spend is no bug's
        self.items = [bug(est=EST)]
        self.assertEqual(self.one([dict(r, at=r["at"] - 6 * DAY) for r in spent + [row(now - 2 * DAY)]])[0], "start")
        self.assertEqual(self.one([dict(row(now - 2 * DAY, cost=299), kind="step")])[0], "start")

    def test_a_start_from_before_the_line_is_charged_the_price_at_least(self):
        now = time.time()
        old = [{k: v for k, v in row(now - 2 * DAY - n, cost=13.8, node_id="I%d" % n).items() if k != "road"} for n in range(21)]
        self.assertEqual(self.one(old)[0], "skip")
        self.assertEqual(self.one(old[1:])[0], "start")
        self.assertEqual(self.one([dict(r, road="approve") for r in old])[0], "start")   # charged as it was recorded

    def test_a_ready_bug_takes_the_slot_of_a_sailing_one_that_was_refused(self):
        a, c, d = (bug(est=EST, key="bug:k%d" % n, node_id="I_%d" % n, issue_number=n, group=g)
                   for n, g in ((1, "sailing"), (2, "ready"), (3, "ready")))
        self.items = [a, c, d]
        self.limits["todo-starts"] = "2"
        verdicts = lambda rec: [(r["key"], r["verdict"]) for r in rec["items"]]
        self.assertEqual(verdicts(self.one()[2]), [("bug:k1", "start")])
        a["done_means"] = ""   # refused inside the pass
        self.assertEqual(verdicts(self.one()[2]), [("bug:k1", "skip"), ("bug:k2", "start")])
        # one whose dispatch refused its seed three times is held before it is judged: its slot goes on too
        a["done_means"] = c["done_means"]
        spent = [row(time.time() - n * DAY, cost=0, key="bug:k1", node_id="I_1", state="dispatch_refused", road="desk",
                     branch="claude/h/x-bl-bug-k1") for n in (2, 3, 4)]
        self.assertEqual(verdicts(self.one(spent)[2]), [("bug:k1", "skip"), ("bug:k2", "start")])

    def test_a_ready_bug_takes_the_slot_of_a_step_the_spent_envelope_holds(self):
        self.items = [step(), bug(est=EST, group="ready")]
        verdicts = lambda rec: [(r["key"], r["verdict"]) for r in rec["items"]]
        self.assertEqual(verdicts(self.one()[2]), [("demo:docs/route.md#S2", "start")])
        rec = self.one([dict(row(time.time() - 2 * DAY, cost=300), kind="step")])[2]
        self.assertEqual(verdicts(rec), [("demo:docs/route.md#S2", "skip"), ("bug:k12", "start")])
        self.assertIn("helm/backlog-week-list-usd", rec["items"][0]["why"])

    def test_two_refused_starts_end_the_passs_bugs(self):   # one GitHub fault bars no more than two bugs for the day
        self.items = [bug(est=EST, key="bug:k%d" % n, node_id="I_%d" % n, issue_number=n, group="sailing" if n == 1 else "ready")
                      for n in range(1, 6)]
        self.items += [dict(self.items[1], key="bug:r%d" % n, node_id="R_%d" % n, issue_number=20 + n, group="at_sea",
                            at_sea=True, retry_branch="claude/h/x-bl-bug-r%d" % n) for n in (1, 2)]   # judged last, as rank puts them
        for arm in ("on", "bugs"):
            with self.subTest(arm):
                self.start.reset_mock()
                self.start.side_effect = lambda i, root, text=None: (None, "gh exited 1: rate limited")
                rec = self.one(arm=arm)[2]
                self.assertEqual([r["verdict"] for r in rec["items"]], ["refused"] * 2)
                self.assertEqual((self.start.call_count, len(st.load_started())), (2, 2))
        slots = st.Slots("on")   # one refused leaves the seeds their retry
        slots.done(self.items[0], "refused")
        self.assertTrue(slots.admits(self.items[-1]))

    def test_a_bug_spends_nothing_of_the_envelope(self):
        self.items = [step()]
        self.assertEqual(self.one([row(time.time() - DAY - n, cost=300) for n in (1, 2)])[0], "start")

    def test_the_days_starts_follow_the_takeable_inflow_up_to_the_line(self):
        now = time.time()
        for flow, price, share, want in ((2.4, 35, 735, 3), (0.2, 35, 735, 1), (0, 35, 735, 0), (3, 35, 735, 3), (12, 35, 735, 3),
                                         (12, 105, 735, 1), (12, 35, 0, 0), (12, 35, 100, 1)):
            with self.subTest(flow=flow, price=price, share=share):
                line = bugs.Line({"demo": float(share)}, float(price), {"demo": flow}, [], now, 735.0)
                self.assertEqual(line.cap("demo"), want)
        self.bug_line["inflow"]["demo"] = 1.6
        day = [row(now - 3600), row(now - 7200)]
        verdict, why, _ = self.one(day)
        self.assertEqual(verdict, "skip")
        self.assertIn("the day's bug starts are taken (2", why)
        self.assertEqual(self.one([day[0], dict(day[1], at=now - DAY - 60)])[0], "start")
        self.assertEqual(self.one([day[0], dict(day[1], road="approve")])[0], "start")   # an approve takes no day's slot
        self.assertEqual(self.one([day[0], dict(day[1], cost_list=0, state="refused")])[0], "start")
        self.assertEqual(self.one([day[0], dict(day[1], cost_list=0, state="attempting")])[0], "skip")   # it may have run

    def test_two_of_one_pass_count_and_a_refused_seed_gives_back(self):
        line = bugs.Line({"demo": 70.0}, 35.0, {"demo": 2}, [], T0, 735.0)
        i = bug(est=EST)
        line.move(i, 1)
        self.assertEqual((line.spent["demo"], line.day["demo"], line.free("demo")), (35.0, 1, 0))
        line.move(i, -1)
        self.assertEqual((line.spent["demo"], line.day["demo"]), (0, 0))
        self.assertIsNone(line.refuse(i))

    def test_the_week_is_one_line_whoevers_share_it_was_charged_to(self):
        gone = [row(time.time() - 2 * DAY - n, project="gone", node_id="I%d" % n) for n in range(21)]   # no bug open there now
        verdict, why, _ = self.one(gone)
        self.assertEqual(verdict, "skip")
        self.assertIn("helm/bug-week-list-usd", why)
        self.assertEqual(self.one(gone[1:])[0], "start")

    def test_an_approve_the_desks_label_overtook_meets_the_line_alone(self):
        self.items = [bug(est=EST, approval="approve", approval_at=time.time() - 60)]
        self.bug_line["inflow"] = {}
        self.assertEqual(self.one()[0], "start")
        self.assertEqual(st.load_started()[0]["road"], "approve")

    def test_an_unread_count_starts_no_unattended_bug(self):
        for flow in ({}, {"other": 3}):
            self.bug_line["inflow"] = flow
            verdict, why, _ = self.one()
            self.assertEqual((verdict, self.started), ("skip", []))
            self.assertIn("count of takeable filings is unread", why)
        self.bug_line = {}   # a build that carries no line starts none either
        self.assertEqual(self.one()[0], "skip")

    def test_a_held_lead_waits_for_its_approve(self):
        self.items = [held(est=EST)]
        self.bug_line["inflow"] = {}   # the owner's word meets the line alone, never the day's count
        self.assertEqual((self.run_pass()["items"], self.started), ([], []))
        self.assertIn("not ops:takeable", st.guard(dict(self.items[0], group="sailing"), self.root))
        ok = held(est=EST, approval="approve", approval_at=time.time() - 60, group="sailing", decisions=0, approve_why=None,
                  approve_waits=None)
        self.items = [ok]
        self.assertEqual(self.one()[0], "start")
        self.assertEqual(st.load_started()[0]["road"], "approve")
        self.bug_line["share"] = {"demo": 30.0}
        verdict, why, _ = self.one()
        self.assertEqual(verdict, "skip")
        self.assertIn("helm/bug-week-list-usd", why)

    def test_the_pass_says_the_line(self):
        rec = self.one()[2]
        self.assertEqual({k: rec["bug_line"][k] for k in ("week", "price", "priced", "inflow")},
                         {"week": "735", "price": 35.0, "priced": 0, "inflow": [["demo", 2.4]]})
        with patch.object(base.Fence, "scrub", lambda self, v: json.loads(re.sub(r"\b(price|demo)\b", "<scope>", json.dumps(v)))):
            rec = self.one()[2]
        self.assertEqual((rec["bug_line"]["price"], rec["bug_line"]["inflow"]), (35.0, [["<scope>", 2.4]]))   # a word, never a key

    def test_the_limits_own_trial_read(self):
        env = dict(os.environ, REGATTA_CONFIG=str(self.common.CONFIG))
        key = self.common.CONFIG / "helm/bug-week-list-usd"
        key.parent.mkdir(parents=True, exist_ok=True)

        def ask():
            return subprocess.run([sys.executable, str(HELM / "libexec/helm"), "backlog", "--limit", "helm/bug-week-list-usd"],
                                  env=env, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
        self.assertEqual(ask().stdout, "735\n")
        key.write_text("245.5\n")
        self.assertEqual(ask().stdout, "245.5\n")
        key.write_text("-1\n")
        self.assertEqual(ask().returncode, 2)


class Rank(unittest.TestCase):
    def rank(self, items, line=None, **kw):
        items = copy.deepcopy(items)
        rows = b.rank(items, limits(**kw), line)
        return items, rows

    def test_leads_go_by_sightings_then_by_the_bugs_on_their_file(self):
        def one(n, f, **kw):
            return lead(**dict({"key": "bug:k%d" % n, "node_id": "I%d" % n, "where_files": [f], "group": "ready", "est": EST}, **kw))
        off = [latent(n, where_files=["b.py"], issue_auto="no") for n in (20, 21, 22)]   # none of these can ride
        items = off + [one(1, "a.py"), one(2, "b.py", sightings=1), one(3, "c.py"), one(4, "c.py", key="bug:k9"), one(0, "b.py"), one(5, "d.py", sightings=4),
                 latent(6, where_files=["a.py"]), latent(7, where_files=["a.py"]), latent(8, where_files=["c.py"], latent_why="held: money")]
        got = [i["key"] for i in self.rank(items)[0] if not i.get("latent")]
        self.assertEqual(got, ["bug:k5", "bug:k2", "bug:k1", "bug:k0", "bug:k3", "bug:k9"])

    def test_a_bug_and_a_step_spend_apart(self):
        items = [bug(key="bug:k%d" % n, est=EST) for n in range(3)] + [step(est={"cost_list": 290.0, "ci_minutes": 0})]
        got, rows = self.rank(items, starts_pass=9, queue_max=9)
        self.assertEqual([i["group"] for i in got], ["sailing"] * 4)
        self.assertEqual((rows[0]["share_list"], rows[0]["spent_list"]), (300.0, 290.0))
        got, _ = self.rank(items, starts_pass=9, queue_max=9, bug_week_list_usd=70)
        self.assertEqual([i["group"] for i in got if i["kind"] == "bug"], ["sailing", "sailing", "ready"])

    def test_a_spent_line_or_day_frees_the_steps_slots(self):
        items = [bug(key="bug:k%d" % n, est=EST) for n in range(3)] + [step()]
        for flow, share, want in (({"demo": 1}, 735.0, 1), ({"demo": 0}, 735.0, 0), ({}, 735.0, 0), ({"demo": 9}, 30.0, 0)):
            line = bugs.Line({"demo": share}, 35.0, flow, [], T0, 735.0)
            got, _ = self.rank(items, line, starts_pass=2, queue_max=2)   # todo-starts, 1: what a pass starts of them
            sails = [i["kind"] for i in got if i["group"] == "sailing"]
            self.assertEqual(sails, ["bug"] * want + ["step"], (flow, share))

    def test_the_line_is_split_among_the_projects_with_bugs(self):
        items = [bug(), step(project="other", key="other:docs/a.md#S1")]
        self.assertEqual(bugs.shares(items, limits()), {"demo": 735.0})
        items.append(bug(project="third", key="bug:t"))
        self.assertEqual(bugs.shares(items, limits()), {"demo": 367.5, "third": 367.5})
        self.assertEqual(bugs.shares([step()], limits()), {})

    def test_the_inflow_is_the_desks_newest_count_a_week_over_seven(self):
        counts = {"a": (T0 - 3600, 14), "old": (T0 - 3 * DAY, 14), "unread": (T0, None), "zero": (T0, 0), "ahead": (T0 + DAY, 7)}
        self.assertEqual(bugs.inflow(counts, T0), {"a": 2.0, "zero": 0.0})


class Leads(base.Riders):
    """Who leads and who only rides, on Riders' fixtures; its own cases run in test_backlog_start.py."""

    def test_a_latent_bug_never_leads(self):
        for i in (latent(13), latent(13, approval="approve", approval_at=time.time(), group="sailing")):
            self.items = [i]
            self.run_pass()
            self.assertEqual(self.started, [])
            self.assertIsNotNone(st.guard(i, self.root))

    def test_a_latent_bug_rides_after_the_takeable_ones(self):
        self.items = [lead(), latent(13), rider(14), latent(15), rider(16)]
        rec = self.run_pass(arm="bugs")
        self.assertEqual((self.started, rec["items"][0]["riders"]), (["bug:k12"], ["bug:k14", "bug:k16", "bug:k13", "bug:k15"]))
        self.assertIn("\nRider: example/logbook#13 [k13]\n", self.briefs[0])

    def test_a_latent_bug_the_desk_would_hold_does_not_ride(self):
        f = "modules/demo/bin/parse.py"
        self.assertIsNone(st.rider_why(lead(), latent(13), f))
        for want, kw in (("held: money", dict(latent_why="held: money")), ("held on the Course", dict(blocked_why="held on the Course doc")),
                         ("latent", dict(decisions=1)), ("outside the unattended class", dict(size="m")),
                         ("outside the unattended class", dict(issue_auto="no")), ("another file", dict(where_files=["x.py"]))):
            with self.subTest(kw=kw):
                self.assertIn(want, st.rider_why(lead(), latent(13, **kw), f) or "")

    def test_sightings_are_read_for_the_unattended_leads_alone(self):
        with patch.object(st, "sightings", side_effect=lambda i: {12: ["a", "b"], 13: None}.get(i["issue_number"], [])) as read:
            bar = st.pre_bar([], time.time(), queue=[])
            items = [lead(), rider(13), rider(14), held(issue_number=15), latent(16)]
            for i in items:
                bar(i, str(self.root / "projects/demo"), {})
            self.assertEqual([i.get("sightings") for i in items], [2, 0, 0, None, None])
            self.assertEqual(read.call_count, 3)   # one that did not answer costs the next its rank nothing
            for n in (13, 13, 13, 14):   # three did not: no more waits this pass
                bar(rider(n), str(self.root / "projects/demo"), {})
            self.assertEqual(read.call_count, 5)

    def test_an_unread_ranking_is_read_again_for_the_brief(self):
        st._SEEN.clear()
        self.addCleanup(st._SEEN.clear)
        i = bug(issue_comments=2, issue_filers=["acct-filer"])
        with patch.dict(os.environ, {"PLAN_NO_GH": ""}), patch.object(st, "_seen_read", side_effect=[None, ["Seen again: x"]]) as read:
            self.assertIsNone(st.sightings(i))
            self.assertIn("    | Seen again: x", st.seen_again_lines(i))
            st.sightings(i)
            self.assertEqual(read.call_count, 2)


for name in [n for n in dir(base.Riders) if n.startswith("test_")]:
    setattr(Leads, name, None)


class Judged(fixtures.Backlog):
    """The labels as the sources read them, and the desk's counts."""
    login = "acct-filer"

    def one(self, labels, verdicts=(), **head):
        raw = self.bug(labels=labels)
        for k, v in head.items():
            raw["body"] = re.sub("^%s: .*\n" % k, "", raw["body"], flags=re.M).replace("Key: ", "%s: %s\nKey: " % (k, v), 1)
        raw["user"] = {"login": self.login}
        return self.bugs([[raw]], verdicts).items[0]

    def test_a_held_label_beside_takeable_is_held(self):
        for label in ("held", "imported", "Held"):
            i = self.one(("bug", "ops:takeable", label), Class="A")
            self.assertFalse(i["takeable"] or i["latent"])
            self.assertEqual(i["decisions"], 1)
            self.assertEqual(i["wait_why"], "held: the desk has not judged it: an approve waits for its verdict")
        self.assertTrue(self.one(("bug", "ops:takeable"), Class="A")["takeable"])

    def test_a_held_bug_says_what_starts_it(self):
        ok = {"key": "example/logbook#42", "target": "demo", "rung": 2, "labels": {"importance": "3", "cost": "s"}}
        self.login = self.reg["machine_account"] = "regatta-bot"   # only its filings and the owner's take an approve
        self.fence = b.Fence(self.c)
        for v, head, want in (({}, {}, "held: it starts on your approve alone"),
                              ({"rung": 4, "labels": {"importance": "5"}}, {}, "held: the desk reads it as an alarm"),
                              ({"held": ["money"]}, {}, "held: money"),
                              ({}, {"Reversible": "no"}, "held: its head's Reversible is not yes: no word starts it")):
            with self.subTest(want):
                i = self.one(("bug", "held"), [dict(ok, **v)], **dict({"Class": "A"}, **head))
                self.assertEqual((i["wait_why"], i["word_why"], i["approvable"]), (want, want, "approve" in want))
        read = s.Sources.bug_verdicts

        def torn(r):
            out = read(r)
            r.states["bug_verdicts"] = "some verdict rows unread"
            return out
        with patch.object(s.Sources, "bug_verdicts", torn):
            i = self.one(("bug", "held"), [ok], Class="A")
            self.assertEqual((i["wait_why"], i["approvable"]), ("held: the desk's verdicts are unread", False))

    def test_a_latent_bug_is_blocked_asked_nothing_and_never_takeable(self):
        for labels, cls in ((("bug", "latent"), "A"), (("bug", "ops:takeable", "latent"), "A"), (("bug", "ops:takeable"), "B"),
                            (("bug",), "B — narrow")):
            i = self.one(labels, Class=cls)
            self.assertEqual((i["latent"], i["takeable"], i["blocked"], i["approvable"], i["decisions"], i["blocked_why"]),
                             (True, False, True, False, 0, bugs.LATENT_WHY), (labels, cls))
        for label in ("held", "ops:failed"):   # one held or failed is held, whatever its class
            self.assertFalse(self.one(("bug", label), Class="B")["latent"])
        self.assertTrue(self.one(("bug", "imported"), Class="B")["latent"])   # an import holds a class A bug alone
        self.assertFalse(self.one(("bug", "imported", "latent"), Class="A")["latent"])
        v = {"key": "example/logbook#42", "target": "demo", "rung": 2, "labels": {"importance": "4", "cost": "s"}}
        i = self.one(("bug",), [v], Class="B")   # one judged important is held, labelled yet or not
        self.assertEqual((i["latent"], i["decisions"]), (False, 1))

    def test_the_state_is_the_desks_own(self):
        sys.path.insert(0, str(HELM.parent / "lighthouse/lib"))
        self.addCleanup(sys.path.remove, str(HELM.parent / "lighthouse/lib"))
        import ops_bound
        small = {"Size": "s", "Auto": "yes", "Reversible": "yes"}
        for cls in ("A", "B", "b.", "B — narrow"):
            for low in (set(), {"latent"}, {"held"}, {"imported"}, {"ops:failed"}, {"imported", "latent"}, {"held", "latent"}):
                for imp in (None, "3", "4", "5"):
                    v = {"labels": {"importance": imp, "cost": "s"}}
                    want = ops_bound.state_of(dict(small, Class=cls), low, v)
                    self.assertEqual(s.desk_state(dict(small, Class=cls), low, v) or "live", want, (cls, low, imp))
            for head, v in (({"Size": "m"}, {}), ({"Size": ""}, {}), ({"Size": "S, by hand"}, {}), ({"Auto": "no"}, {}), ({"Reversible": "no"}, {}),
                            ({}, {"held": ["money"]}), ({}, {"held": ["money unread"]}), ({}, {"labels": {"cost": "l"}})):
                h = dict(small, Class=cls, **head)
                self.assertEqual(s.desk_state(h, {"latent"}, v), ops_bound.state_of(h, {"latent"}, v), (h, v))
                # with no `latent` label the judgement asks the word itself, and says which
                self.assertIn(s.desk_state(h, set(), v), (None, ops_bound.state_of(h, set(), v)))

    def test_a_latent_bugs_refusals(self):
        ops = type("Ops", (), {"held_classes": staticmethod(lambda text, _: ["money"] if "price" in text else []),
                                "filer_of": staticmethod(lambda row, who, _: who)})
        issue = {"title": "x", "body": "y"}
        self.assertIsNone(s.latent_refusal(ops, {}, issue, "demo", ("self", None)))
        self.assertIsNone(s.latent_refusal(ops, {"rung": 1, "target": "demo"}, issue, "demo", ("owner", None)))
        self.assertIsNone(s.latent_refusal(ops, {"rung": 1, "caps": {"max_auto_runs_day": "3 laid"}}, issue, "demo", ("self", None)))
        for v, text, who in (({}, "price", "self"), ({}, "y", "stranger"), ({"rung": 3}, "y", "self"), ({"held": ["money"]}, "y", "self"),
                             ({"error": "x"}, "y", "self"), ({"rung": 1, "target": "other"}, "y", "self"),
                             ({"rung": 1, "target": None}, "y", "self"), ({"rung": 1, "caps": {"cost_auto": "over"}}, "y", "self")):
            self.assertIsNotNone(s.latent_refusal(ops, v, {"title": "x", "body": text}, "demo", (who, None)), (v, text, who))
        self.assertIsNotNone(s.latent_refusal(object(), {}, issue, "demo", ("self", None)))   # an older ops reads no classes

    def test_the_desks_newest_count_a_repo_is_read(self):
        def count(ts, **kw):
            return dict({"event": "bound", "ts": ts, "bound_of": "demo", "filed_week": 9, "filed": 30}, **kw)
        r = self.bugs([[]], [count(1), count(2, filed_week=14), count(3, bound_of="sealed-repo"), count(4, bound_of="nowhere"),
                             count("x", filed_week=1)])
        self.assertEqual(r.filed.get("demo"), (2, 14))
        self.assertNotIn("sealed-repo", r.filed)
        for at in (3, 5):   # a dropped key's old rows, and its row of the repo's own newest pass
            r = self.bugs([[]], [count(1), count(at, bound_of="demo/sub", filed_week=1), count(5)])
            self.assertEqual(r.filed, {"demo": (5, 9)})
        r = self.bugs([[]], [count(1), count(5), count(5, bound_of="demo/sub", filed_week=1)])
        self.assertEqual(r.filed, {"demo": (5, 9)})
        r = self.bugs([[]], [{"event": "bound", "ts": 5, "bound_of": "demo", "filed": 30}])
        self.assertEqual(r.filed, {"demo": (5, None)})   # an older desk's row counts no week: unread


for name in [n for n in dir(fixtures.Backlog) if n.startswith("test_")]:
    setattr(Judged, name, None)


class Labels(unittest.TestCase):
    """R17: `ops:auto` on the pull request of the starter's own runs."""

    def label(self, started, prs, err=None, now=T0):
        writes = []

        def write(method, path, body):
            writes.append((method, path, body))
            return err
        with patch.object(bugs, "gh_prs", return_value=prs):
            return bugs.label_prs(started, {"demo": "/r"}, write, now), writes

    def pr(self, **kw):
        return dict({"number": 7, "headRefName": "claude/h/d-bl-bug-12-x", "labels": [], "state": "OPEN",
                     "url": "https://github.com/example/demo/pull/7"}, **kw)

    def test_each_runs_pull_request_gets_the_label_once(self):
        mine = row(T0 - 3600, branch="claude/h/d-bl-bug-12-x", road="approve")
        want = [("POST", "repos/example/demo/issues/7/labels", {"labels": ["ops:auto"]})]
        started = [dict(mine)]
        self.assertEqual(self.label(started, [self.pr(number=6, headRefName="claude/h/d-bl-bug-1"), self.pr()]), (1, want))
        self.assertEqual(started[0]["pr_label"], 7)
        self.assertEqual(self.label(started, [self.pr()]), (0, []))
        self.assertEqual(self.label([dict(mine)], [self.pr(state="MERGED")]), (1, want))
        self.assertEqual(self.label([dict(mine)], [self.pr(labels=[{"name": "ops:auto"}])]), (1, []))

    def test_a_bug_the_desk_may_follow_waits_a_day_for_ops_land(self):   # its cap would count the bug and its PR both
        for able, worn, approval, want in ((True, True, None, "desk"), (True, True, "approve", "approve"),
                                           (False, True, "approve", "approve"), (False, False, "approve", "approve")):
            i = {"takeable": able, "labelled_takeable": worn, "approval": approval}   # a held bug may wear the label still
            self.assertEqual(bugs.start_row(i), {"road": want, "takeable": worn})
        for road in ("desk", "approve"):   # an approve the desk's label overtook is followed too
            r = row(T0 - 3600, branch="claude/h/d-bl-bug-12-x", road=road, takeable=True)
            self.assertEqual(self.label([r], [self.pr()]), (0, []))
            self.assertNotIn("pr_label", r)
            self.assertEqual(self.label([dict(r)], [self.pr(labels=[{"name": "ops:auto"}])]), (1, []))
            self.assertEqual(self.label([r], [self.pr()], now=T0 + DAY - 1), (0, []))
            self.assertEqual(self.label([r], [self.pr()], now=T0 + DAY)[0], 1)   # the desk followed it not
            self.assertEqual(r["pr_label"], 7)

    def test_a_pull_request_seen_on_the_weeks_last_day_is_labelled_a_day_on(self):
        r = row(T0 - 6.5 * DAY, branch="claude/h/d-bl-bug-12-x", takeable=True)
        for hours, n in ((0, 0), (23, 0), (24, 1)):
            self.assertEqual(self.label([r], [self.pr()], now=T0 + hours * 3600)[0], n)

    def test_a_second_pull_request_on_the_branch_is_labelled_too(self):
        r = row(T0 - 3600, branch="claude/h/d-bl-bug-12-x", road="approve")
        first, second = self.pr(state="MERGED", labels=[{"name": "ops:auto"}]), self.pr(number=9)
        self.assertEqual(self.label([r], [first]), (1, []))
        want = [("POST", "repos/example/demo/issues/9/labels", {"labels": ["ops:auto"]})]
        for prs, out in (([second, first], (1, want)), ([second, first], (0, [])), ([first, second], (0, []))):
            self.assertEqual(self.label([r], prs), out)
            self.assertEqual(r["pr_label"], 9)

    def test_two_pull_requests_no_pass_labelled_get_it_oldest_first(self):   # gh lists the newest first
        prs, base = [self.pr(number=9), self.pr(state="MERGED")], row(T0 - 3600, branch="claude/h/d-bl-bug-12-x", road="approve")
        numbers = lambda out: [w[1].split("/")[4] for w in out[1]]
        r = dict(base)
        self.assertEqual((numbers(self.label([r], prs)), r["pr_label"]), (["7", "9"], 9))
        self.assertEqual(self.label([r], prs), (0, []))
        r = dict(base)   # the older one's write refused, or its day not over: the newer waits, or the older were lost
        self.assertEqual((numbers(self.label([r], prs, err="refused")), r.get("pr_label")), (["7"], None))
        r = dict(base, road="desk", takeable=True)
        worn = [self.pr(number=9, labels=[{"name": "ops:auto"}]), prs[1]]
        self.assertEqual((self.label([r], worn), r.get("pr_label")), ((0, []), None))
        self.assertEqual((numbers(self.label([r], worn, now=T0 + DAY)), r["pr_label"]), (["7"], 9))

    def test_a_row_from_before_the_line_waits_as_the_desks(self):   # it names neither its road nor the label
        r = {k: v for k, v in row(T0 - 3600, branch="claude/h/d-bl-bug-12-x").items() if k not in ("road", "takeable")}
        self.assertEqual(self.label([r], [self.pr()]), (0, []))
        self.assertEqual(self.label([r], [self.pr()], now=T0 + DAY)[0], 1)

    def test_what_is_left_alone_or_tried_again(self):
        mine = row(T0 - 3600, branch="claude/h/d-bl-bug-12-x")
        for r, prs in ((mine, None), (mine, []), (mine, [self.pr(state="CLOSED")]), (mine, [self.pr(url="x")]),
                       (dict(mine, kind="step"), [self.pr()]), (dict(mine, at=T0 - 8 * DAY), [self.pr()]),
                       (dict(mine, state="refused"), [self.pr()]), (dict(mine, project="gone"), [self.pr()])):
            r = dict(r)
            self.assertEqual(self.label([r], prs), (0, []))
            self.assertNotIn("pr_label", r)
        r = dict(mine)
        self.assertEqual(self.label([r], [self.pr()], err="refused")[0], 0)
        self.assertNotIn("pr_label", r)

    def test_a_forks_pull_request_is_no_run_of_ours(self):
        rows = [self.pr(isCrossRepository=x) for x in (True, False, None)]
        with patch.dict(os.environ, {"PLAN_NO_GH": ""}), patch.object(b, "run", return_value=json.dumps(rows)):
            self.assertEqual(bugs.gh_prs("/r", "all", "number", 5), [rows[1]])
        for text in (None, "{", "{}"):
            with patch.dict(os.environ, {"PLAN_NO_GH": ""}), patch.object(b, "run", return_value=text):
                self.assertIsNone(bugs.gh_prs("/r", "all", "number", 5))


if __name__ == "__main__":
    unittest.main()
