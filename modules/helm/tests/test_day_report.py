#!/usr/bin/env python3
"""The daily report's join and summary: day_ships and day_brief, over synthetic docs, rows and a stand-in gh and claude."""
import contextlib
import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bin"))
import day_brief as B  # noqa: E402
import day_ships as S  # noqa: E402
import gh_prs  # noqa: E402
import helmlib  # noqa: E402

DAY = 86400.0
NOW = 1_800_000_000.0


def noon(text):
    m = S.re.search(r"2026-11-(\d\d)", str(text or ""))
    return NOW + int(m.group(1)) * DAY if m else None


def step(n, status="done", stamp=None, what="Do it"):
    return {"id": "S%d" % n, "what": what, "status": status, "status_text": stamp or status}


def record(steps, rel="docs/tide-2026-11-01.md", title="Tide tables — a table a person can read (design, 2026-11-01)", text="", **parsed):
    doc = dict({"steps": steps, "status": {"handed_over": "2026-11-01", "decisions": (2, 2)}}, **parsed)
    return S.doc_record(doc, title, text, "doc:delta:" + rel, "Tide tables", "delta", rel, noon, lambda v: v.replace("sealed", "<s>"))


def row(what, branch="claude/laptop/2026-11-02-x", title="", ship=None, steps=(), t=NOW):
    return {"_t": t, "_branch": branch, "_title": title, "_steps": list(steps), "ship": ship, "repo": "delta", "what": what,
            "url": "https://example.invalid/" + what, "step": title, "t": "07:10"}


class Join(unittest.TestCase):
    def setUp(self):
        self.r = record([step(1, stamp="done 2026-11-02 claude/laptop/2026-11-02-tide-first"),
                         step(2, stamp="done 2026-11-03 claude/laptop/2026-11-02-tide-first"), step(3, "wip")])
        self.i = S.Index([self.r])

    def test_a_stamp_names_the_branch_and_every_step_it_built(self):
        self.assertEqual(self.i.find("delta", "claude/laptop/2026-11-02-tide-first"), (self.r, ["S1", "S2"]))
        self.assertEqual(self.i.find("other", "claude/laptop/2026-11-02-tide-first"), (None, []))   # a sibling repo's branch of one name

    def test_a_topic_names_the_step_before_its_stamp_lands(self):
        self.assertEqual(self.i.find("delta", "claude/node/2026-11-04-tide-s3"), (self.r, ["S3"]))
        self.assertEqual(self.i.find("delta", "claude/node/2026-11-04-tide-s9"), (self.r, []))   # a step the doc has not

    def test_a_longer_topic_joins_by_a_whole_slug_only(self):
        r = record([step(1)], rel="docs/harbour-lights-2026-11-01.md")
        i = S.Index([r, self.r])
        self.assertEqual(i.find("delta", "claude/node/2026-11-04-harbour-lights-redo")[0], r)
        self.assertIsNone(i.find("delta", "claude/node/2026-11-04-harbour-lightship")[0])
        self.assertIsNone(i.find("delta", "claude/node/2026-11-04-tide-gauge")[0])   # one short word claims no topic

    def test_a_backlog_step_joins_its_doc(self):
        self.assertEqual(self.i.find("delta", "claude/node/2026-11-04-bl-tide-s3-ab12"), (self.r, ["S3"]))
        self.assertIsNone(self.i.find("delta", "claude/node/2026-11-04-bl-todo-tide-s3-ab12")[0])
        r = record([step(1)], rel="docs/idea-v2-rollout-2026-11-01.md")   # backlog_start's `doc-`: `bl-idea-v2` is an idea's own
        self.assertEqual(S.Index([r]).find("delta", "claude/node/2026-11-04-bl-doc-idea-v2-rollout-s1-ab12"), (r, ["S1"]))

    def test_a_branch_two_docs_stamp_is_one_ship_s(self):
        br = "claude/node/2026-11-04-harbour-lights-s1"
        a, b = record([step(1), step(4, stamp="done 2026-11-04 " + br)]), record([step(8, stamp="done 2026-11-04 " + br)], rel="docs/harbour-lights-2026-11-01.md")
        b["sid"] = "doc:delta:b"
        self.assertEqual([S.Index(rs).find("delta", br) for rs in ([a, b], [b, a])], [(b, ["S8"])] * 2)
        other = "claude/node/2026-11-04-x"
        for r in (a, b):
            r["steps"][-1]["branch"] = other
        self.assertEqual(S.Index([a, b]).find("delta", other), (a, ["S4"]))   # neither's name: the first's, with its own steps alone

    def test_a_follow_up_ends_no_step(self):
        named, r = "claude/laptop/2026-11-02-tide-first", record([step(1, stamp="done 2026-11-02")])
        self.assertEqual(self.i.ends("delta", named, ["S1", "S2"], NOW + 30 * DAY), ["S1", "S2"])   # the stamp's own branch, however late
        self.assertEqual(self.i.ends("delta", "claude/laptop/2026-11-20-tide-s1-again", ["S1"], NOW + 2 * DAY), [])
        i = S.Index([r])
        self.assertEqual([i.ends("delta", "claude/laptop/2026-11-02-tide-s1", ["S1"], NOW + d * DAY) for d in (3, 20)], [["S1"], []])

    def test_kinds(self):
        for branch, title, kind in (("claude/h/2026-11-02-bl-bug-7-x", "helm: x", "fix"), ("claude/h/2026-11-02-y", "helm: fixes the clock", "fix"), ("claude/h/2026-11-02-sextant-slides", "sextant: a slide may carry a table", None),
                                    ("claude/h/2026-11-02-sextant", "Weekly pass", "upkeep"), ("claude/h/2026-11-02-bl-todo-new-door-ab12", "helm: a new door", None),
                                    ("claude/h/2026-11-02-y", "Docs: S4 is done", "upkeep"), ("claude/h/2026-11-02-ev26-b1", "wharf: a rule", "upkeep"),
                                    ("claude/h/2026-11-02-y", "wharf: a new door", None), ("claude/h/2026-11-02-prefix-y", "helm: prefix", None)):
            self.assertEqual(S.kind_of(branch, title), kind, title)

    def test_a_day_is_sorted_once_each(self):
        sid = self.r["sid"]
        rows = [row("#1", "claude/laptop/2026-11-02-tide-first", "one", sid, ["S1", "S2"]), row("#2", "b/tide-s1", "two", sid, ["S1"]),
                row("#3", title="helm: fix it"), row("#4", title="TODO: a line"), row("#5", title="A new door"),
                row("#6", title="planned", ship="p-1", steps=["s1"])]
        groups, fixes, upkeep, orphans = S.sort_day(rows, self.i, {"p-1": {"name": "Plan", "url": None, "repo": "delta", "done": 1, "of": 1}},
                                                   [(NOW, sid, "S1", "seen"), (NOW, sid, "S3", "stamped alone")], lambda ts: "Nov 02")
        self.assertEqual([(g["name"], g["done"], g["of"], g["finished"]) for g in groups], [("Tide tables", 2, 3, False), ("Plan", 1, 1, True)])
        self.assertEqual([(s["step"], [p["what"] for p in s["prs"]]) for s in groups[0]["steps"]], [("S1", ["#1", "#2"]), ("S2", ["#1"]), ("S3", [])])
        self.assertEqual([[r["what"] for r in part] for part in (fixes, upkeep, orphans)], [["#3"], ["#4"], ["#5"]])
        part = S.sort_day([row("#6", ship="p-1", steps=["s1"])], self.i, {"p-1": {"name": "Plan", "repo": "delta", "done": 1, "of": 1, "clean": False}}, [], str)[0]
        self.assertFalse(part[0]["finished"])   # a plan with steps this page may not show is never called finished
        self.assertTrue(orphans[0]["why"] and orphans[0]["title"] == "A new door" and not any(k.startswith("_") for k in orphans[0]))

    def test_what_a_ship_brings_and_its_goals(self):
        r = record([step(1)], goals=[{"id": "G1", "metric": "**reads**", "today": "3, by [a script](docs/y.md)", "target": "0 sealed"}],
                   measured={"G1": "2026-11-05"}, text="> **Measured, 2026-11-04:** G1 = 2\n> **Measured, 2026-11-05:** G1 = 1 sealed (target 0)\n")
        self.assertEqual(r["brings"], "a table a person can read")
        self.assertEqual(r["impact"], [{"metric": "reads", "today": "3, by a script", "target": "0 <s>", "measured": "1 <s> (target 0)"}])
        self.assertEqual(record([step(1)], title="Tide", text="Verdict: evolved — one table, not three.\n")["brings"], "one table, not three.")
        self.assertIsNone(record([step(1, "superseded")]))
        card = S.finished_card(r, r["started"] + 2.5 * DAY, 4, 0)
        self.assertEqual((card["steps"], card["days"], card["prs"], card["cost"], card["decisions"]), ([1, 1], 2.5, 4, None, 2))


class Card(unittest.TestCase):
    def test_a_finished_ship_carries_its_timeline(self):
        r = record([step(1, stamp="done 2026-11-03"), step(2, stamp="done 2026-11-02"), step(3, "done", "done")])
        at = S.timeline(r, lambda s: s["stamp"])
        self.assertEqual([(x["step"], x["at"]) for x in at], [("S2", NOW + 2 * DAY), ("S1", NOW + 3 * DAY)])   # by landing, an undated one left out
        self.assertEqual(S.finished_card(r, NOW + 3 * DAY, 2, 0, (), at)["timeline"], at)
        card = S.plan_card("p", {"name": "n", "url": None, "repo": "delta"}, [{"id": 2, "title": "b", "built_at": 9}, {"id": 1, "title": "a", "updated": 5}, {"id": 3}], lambda t: "delta")
        self.assertEqual([(x["step"], x["at"]) for x in card["timeline"]], [("1", 5.0), ("2", 9.0)])

    def test_a_fork_is_read_by_its_own_name(self):
        with tempfile.TemporaryDirectory() as t:
            subprocess.run(["git", "init", "-q", t], check=True)
            for url, slug in (("https://github.com/o/fork.git", "o/fork"), ("git@" + "github.com:o/fork", "o/fork"), ("https://github.com.example.invalid/o/x", None), ("work-alias:o/fork.git", None)):
                subprocess.run(["git", "-C", t, "config", "remote.origin.url", url], check=True)
                self.assertEqual(gh_prs.origin_slug(t), slug, url)
                run = mock.Mock(return_value=mock.Mock(returncode=0, stdout="[]"))
                with mock.patch.object(gh_prs, "origin_slug", lambda _t, remote="origin", slug=slug: slug if remote == "origin" else None), mock.patch.object(subprocess, "run", run):
                    helmlib._gh_prs(t, "all", 5)
                self.assertEqual("--repo" in run.call_args[0][0], bool(slug))
            for url in ("https://github.com/o/fork.git", "https://github.com/up/tool.git"):
                subprocess.run(["git", "-C", t, "config", "remote.%s.url" % ("upstream" if "up/" in url else "origin"), url], check=True)
            with mock.patch.object(gh_prs, "listed", side_effect=lambda slug, *_a, **kw: [{"number": 1, "url": slug, "by": kw.get("search")}]):
                self.assertEqual([(p["url"], p["by"]) for p in helmlib._gh_prs(t, "all", 5)], [("o/fork", None), ("up/tool", "author:@me")])   # those opened on the parent too


class Merged(unittest.TestCase):
    """merged_since on a stand-in gh: pages by update time, kept, and never a short list for a whole one."""

    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.d = Path(self.t.name)
        self.prs = [{"number": n, "state": "MERGED", "url": "https://github.com/acme/delta/pull/%d" % n} for n in range(helmlib.PR_RECENT)]
        env = {k: v for k, v in os.environ.items() if k != "PLAN_NO_GH"}
        for p in (mock.patch.dict(os.environ, env, clear=True), mock.patch.object(helmlib, "guarded", lambda *_a, **_k: False),
                  mock.patch.object(helmlib, "pr_cache_path", lambda _top: self.d / "delta.json")):
            p.start()
            self.addCleanup(p.stop)

    @staticmethod
    def pr(n, age, merged=True):
        at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - age))
        return {"number": n, "title": "t", "url": "u%d" % n, "headRefName": "b", "mergedAt": at if merged else None, "updatedAt": at, "author": {"login": "fleet"}}

    def test_pages_until_the_week_is_whole_then_a_page(self):
        pages = {1: [self.pr(n, 60) for n in range(99)] + [self.pr(500, 3600, merged=False)], 2: [self.pr(900, 5 * DAY), self.pr(901, 9 * DAY)]}
        asked = []
        with mock.patch.object(S, "_merged_page", lambda slug, page: asked.append((slug, page)) or pages[page]):
            since = time.time() - 7 * DAY
            got, at = S.merged_since("/x/delta", self.prs, since)
            self.assertAlmostEqual(at, time.time(), delta=60)
            self.assertEqual((len(got), asked), (100, [("acme/delta", 1), ("acme/delta", 2)]))   # the closed one and the old one are left out
            self.assertEqual(S.merged_since("/x/delta", self.prs, since), (got, at))
            self.assertEqual(len(asked), 2)   # kept for PR_TTL
            f = self.d / "delta.merged.json"
            f.write_text(json.dumps(dict(json.loads(f.read_text()), t=time.time() - 2 * helmlib.PR_TTL)))
            pages[1] = [self.pr(902, 5)]
            self.assertEqual({p["number"] for p in S.merged_since("/x/delta", self.prs, since)[0]}, {p["number"] for p in got} | {902})
            old = time.time() - 2 * helmlib.PR_TTL
            f.write_text(json.dumps(dict(json.loads(f.read_text()), t=old)))
            with mock.patch.object(S, "_merged_page", side_effect=RuntimeError):
                self.assertEqual(S.merged_since("/x/delta", self.prs, since)[1], old)   # a kept copy vouches up to its own read, no later

    def test_rows_kept_without_their_authors_are_read_again(self):
        row, since = self.pr(1, 60), time.time() - 7 * DAY
        kept = self.d / "delta.merged.json"
        for rows, asked in (([row], 0), ([{k: v for k, v in row.items() if k != "author"}], 1)):
            kept.write_text(json.dumps({"t": time.time(), "from": since - 1, "rows": rows}))
            with mock.patch.object(S, "_merged_page", return_value=[row, self.pr(2, 9 * DAY)]) as page:
                self.assertEqual([p["author"] for p in S.merged_since("/x/delta", self.prs, since)[0] if p["number"] == 1], [{"login": "fleet"}])
            self.assertEqual(page.call_count, asked)

    def test_whose_a_pull_request_is(self):
        mine = gh_prs.accounts({"owner_account": " @Sam-Owner ", "machine_account": "fleet-hand"})
        self.assertEqual((mine, gh_prs.accounts({"owner_account": None}), gh_prs.accounts(None)), ({"sam-owner", "fleet-hand"}, set(), set()))
        ours, theirs = "claude/h/2026-11-12-a", "pat/a"
        for row, want in (({"author": {"login": "Fleet-Hand"}, "headRefName": theirs}, True), ({"author": {"login": "pat"}, "headRefName": ours}, False),
                          ({"headRefName": ours}, True), ({"headRefName": "claude/fix"}, False), ({"author": None}, False)):
            self.assertEqual((gh_prs.ours(row, mine), gh_prs.ours(row, set())), (want, True), row)
        one = {"fleet-hand"}   # the other account is not named: its work goes by the fleet's branch
        self.assertEqual([gh_prs.ours({"author": {"login": who}, "headRefName": br}, one) for who, br in (("sam-owner", ours), ("pat", theirs), ("fleet-hand", theirs))], [True, False, True])
        self.assertEqual([gh_prs.waits(p) for p in ({"title": "Wipe it"}, {"title": "WIP: a"}, {"title": "a", "isDraft": True}, {})], [True, False, False, True])

    def test_a_week_read_before_a_day_ended_marks_it(self):
        self.assertIsNone(S.read_at("/x/delta"))
        (self.d / "delta.json").write_text('{"t": 5, "prs": []}')
        self.assertEqual(S.read_at("/x/delta"), 5)
        for read, want in ((NOW + 1.5 * DAY, [False, True, True]), (NOW + 3 * DAY - 3 * 3600, [False, False, True]), (NOW + 3 * DAY - 600, [False] * 3), (None, [False] * 3)):
            days = [{"ends": NOW + n * DAY, "landed": [{"repo": "delta"}]} for n in (1, 2, 3.5)]
            S.mark_unread(days, {"delta": read, "idle": 0}, NOW + 3 * DAY)
            self.assertEqual([bool(d.get("prs_unread")) for d in days], want)
            self.assertEqual([bool(d.get("sent_unread")) for d in days], want)
        for kw, more, want in (({"sent": [{"repo": "delta"}]}, (), True), ({}, ("delta",), True), ({}, (), False)):   # nothing of ours landed there this week
            days = [dict({"ends": NOW + DAY, "landed": []}, **kw)]
            S.mark_unread(days, {"delta": NOW}, NOW + 3 * DAY, more)
            self.assertEqual(bool(days[0].get("prs_unread")), want)

    def test_no_answer_is_none(self):
        full = [self.pr(n, 60) for n in range(100)]
        with mock.patch.object(S, "_merged_page", lambda slug, page: full), contextlib.redirect_stderr(io.StringIO()):
            self.assertIsNone(S.merged_since("/x/delta", self.prs, time.time() - DAY))   # never came to the week's start
        with mock.patch.object(S, "_merged_page", side_effect=RuntimeError):
            self.assertIsNone(S.merged_since("/x/delta", self.prs, time.time() - DAY))
        with mock.patch.object(S, "_merged_page", side_effect=AssertionError):
            self.assertIsNone(S.merged_since("/x/delta", self.prs[:5], 0))   # a short list already holds them all


def day(date, landed=10, today=False, **kw):
    n = int(date[-2:])
    return dict({"date": date, "label": date, "today": today, "starts": NOW + n * DAY, "ends": NOW + (n + 1) * DAY,
                 "landed": [row("#%d%02d" % (n, k)) for k in range(landed)], "ships": [], "groups": [], "fixes": [], "upkeep": [], "orphans": [],
                 "stopped": [], "blocked": [], "resources": None}, **kw)


class Brief(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        p = mock.patch.dict(os.environ, {"PLAN_CACHE_DIR": self.t.name})
        p.start()
        self.addCleanup(p.stop)
        self.days = [day("2026-11-0%d" % n) for n in range(1, 7)] + [day("2026-11-07", 25, today=True)]

    def test_odd_figures(self):
        self.assertEqual(B.odd(self.days, 6), ["Landings: 25, against a usual 10"])
        self.days[6]["landed"] = self.days[6]["landed"][:2]
        self.assertEqual(B.odd(self.days, 6), [])   # a running day is never low
        self.days[5]["landed"] = self.days[5]["landed"][:2]
        self.days[5]["prs_unread"] = True
        self.assertEqual((B.odd(self.days, 5), B.due(self.days[5], None, "a", NOW, NOW)), ([], False))   # an outage is no quiet day
        del self.days[5]["prs_unread"]
        self.assertEqual(B.odd(self.days, 5), ["Landings: 2, against a usual 10"])

    def test_an_unread_part_is_no_figure(self):
        d = day("2026-11-01", resources={"attention": {"state": "unread", "active_min": 0}, "infra": {"state": "ok", "usd": 9.5}, "tokens": None})
        self.assertEqual(B.figures(d), {"landings": 10, "infra dollars": 9.5})

    def test_a_finished_ship_is_priced_on_every_machine(self):
        self.days[0].update(ships=[{"id": "x", "name": "n", "brings": "b", "started": time.time() - 90 * DAY, "branches": [["delta", "claude/h/a"], ["delta", "claude/h/b"]]}])
        asked = []
        with mock.patch.object(B.helmlib, "peer", lambda n: "tool"), mock.patch.object(B.subprocess, "run", lambda a, **k: asked.append(a) or mock.Mock(returncode=0, stderr="", stdout="")), \
                contextlib.redirect_stdout(io.StringIO()):
            B.collect(self.days, "k")
        words = dict(zip(asked[0], asked[0][1:]))
        self.assertEqual(json.loads(words["--ships"]), {"x": [["delta", "claude/h/a"], ["delta", "claude/h/b"]]})
        self.assertAlmostEqual(float(words["--ships-since"]), time.time() - B.SHIP_DAYS * DAY, delta=60)
        self.assertLess(float(words["--timeout"]), B.COLLECT_S, "the job's own bound is past the parts'")
        self.assertLess(B.READ_S + B.CALLS * B.CALL_S, B.EVERY, "a slow run ends before the next start")
        B._save(B._resources_file(), {"days": {}, "ships": {"x": 4.25}})
        B.attach(self.days, "k", str, lambda ts: "12:00")
        self.assertEqual(self.days[0]["ships"][0]["eff"], 4.25)

    def test_the_counted_summary_stands_without_a_model(self):
        self.days[6].update(ships=[{"id": "x", "name": "Tide", "brings": "a table"}], stopped=[{"what": "gauge", "why": "a red check"}],
                            blocked=[{"ship": "Tide", "step": "S2", "title": "t", "why": "waits on a key"}])
        B.attach(self.days, "k", str, lambda ts: "12:00")
        b = self.days[6]["brief"]
        self.assertEqual((b["state"], b["model"], b["headline"]), ("ok", None, ""))
        self.assertEqual(b["achievements"], [{"text": "Tide is finished: a table", "repo": None, "big": True, "refs": [{"label": "Tide", "url": None, "kind": "ship", "id": "x"}]}])
        self.assertEqual([x["refs"] for x in b["issues"]], [[], []])   # neither has a page to open
        self.assertEqual([x["blocker"] for x in b["issues"]], [False, True])
        self.assertIsNone(self.days[6]["resources"])

    def test_a_finished_day_keeps_the_blockers_it_ran_with(self):
        def blocked(step, **kw):
            return dict({"id": "doc:" + kw.get("ship", "Tide"), "ship": "sealed Tide", "repo": "delta", "step": step, "title": "sealed %s" % step, "why": "waits on a sealed key"}, **kw)

        def build(n, rows, fence="k", wide=None, **kw):   # the page as built on the day N: blocked steps on the running day alone
            days = [day("2026-11-0%d" % k) for k in range(1, n)] + [day("2026-11-0%d" % n, today=True, blocked=rows)]
            days[-2].update(kw)
            B.attach(days, fence, lambda v: v.replace("sealed", "<s>"), lambda ts: "12:00", wide)
            return days, [[b["step"] for b in d["blocked"]] for d in days[-3:]]
        self.assertEqual(build(7, [])[1], [[], [], []])
        self.assertFalse((Path(self.t.name) / B.HELD).exists())   # nothing blocked, nothing written
        build(7, [blocked("S1")])
        build(7, [blocked("S2"), blocked("S3", ship="Ebb", repo="else")])   # S1 was freed while the day ran
        self.assertEqual(build(7, None)[1], [[], [], ["S2", "S3"]])   # the docs did not read: the earlier list stands
        days, steps = build(8, [blocked("S9")])
        self.assertEqual(steps, [[], ["S2", "S3"], ["S9"]])   # S9 is blocked since the day ended: not that day's
        self.assertEqual(days[6]["blocked"][0], {"id": "doc:Tide", "ship": "<s> Tide", "repo": "delta", "step": "S2", "title": "<s> S2", "why": "waits on a <s> key"})
        self.assertIn(("<s> Tide S2 is blocked: waits on a <s> key", True, ["S2 · <s> Tide"]),
                      [(x["text"], x["blocker"], [r["label"] for r in x["refs"]]) for x in days[6]["brief"]["issues"]])
        self.assertEqual([b["ship"] for b in B.packet(days, 6, {"delta"})[0]["blocked_steps"]], ["<s> Tide"])   # another login's repo stays out
        self.assertEqual(build(8, [blocked("S9")], ships=[{"id": "doc:Tide", "name": "sealed Tide", "repo": "delta", "brings": ""},
                                                             {"id": "doc:other", "name": "Ebb", "repo": "else", "brings": ""}])[1][1], ["S3"])   # it finished that day, not its namesake
        days, steps = build(8, [blocked("S3", ship="Ebb", repo="else", why="said anew")], fence="another")
        self.assertEqual((steps, days[6]["blocked"][0]["why"]), ([[], ["S3"], ["S3"]], "said anew"))   # another fence: what is still blocked, in its words
        self.assertEqual(build(9, [], fence="another")[1], [["S3"], ["S3"], []])
        kept = (Path(self.t.name) / B.HELD).read_text()
        self.assertEqual(sorted(json.loads(kept)["days"]), ["2026-11-07", "2026-11-08"])
        self.assertNotIn("waits on", kept)
        days, steps = build(9, [], "third", lambda: [blocked("S3", ship="Ebb", repo="else", why="an old sealed doc")])
        self.assertEqual((steps, days[6]["blocked"][0]["why"]), ([["S3"], ["S3"], []], "an old <s> doc"))   # its doc is older than the week
        build(9, [], "third", mock.Mock(side_effect=AssertionError))   # the same fence: no wide read
        with mock.patch.object(B, "_save", side_effect=OSError):
            build(9, [blocked("S3", ship="Ebb", repo="else")], "fourth")
        self.assertFalse((Path(self.t.name) / B.HELD).exists())   # a full disk: the old fence's words go all the same
        build(9, [blocked("S3")], "third")
        build(9, [], "fourth", list)
        self.assertEqual(json.loads((Path(self.t.name) / B.HELD).read_text()), {"fence": "fourth", "days": {}})   # the old fence's words leave the disk
        self.assertEqual([(b["ship"], b["step"], b["why"]) for b in S.blocked_rows([record([step(1), step(2, "blocked", "blocked — on a sealed key")])])],
                         [("Tide tables", "S2", "blocked — on a <s> key")])

    def test_attach_moves_rows_and_reads_its_own_fence_only(self):
        self.days[0].update(orphans=[dict(repo="delta", what="#1", why="w"), dict(repo="delta", what="#2", why="w")], ships=[{"id": "x", "name": "n", "brings": "old"}])
        out = {"achievements": ["sealed door"], "anomalies": [], "issues": [{"text": "sealed", "blocker": True}], "ships": {"x": "new"}, "kinds": {"delta #1": "fix", "delta #2": "work"}}
        kept = {"fence": "k", "days": {"2026-11-01": {"at": NOW, "digest": "d", "model": "m", "out": out}}}
        (Path(self.t.name) / B.KEPT).write_text(json.dumps(kept))
        other = json.loads(json.dumps(self.days))
        B.attach(other, "another", str, str)
        self.assertFalse((Path(self.t.name) / B.KEPT).exists())   # words written under another fence leave the disk
        (Path(self.t.name) / B.KEPT).write_text(json.dumps(kept))
        self.assertEqual((len(other[0]["orphans"]), other[0]["ships"][0]["brings"], other[0]["brief"]["model"]), (2, "old", None))
        B.attach(self.days, "k", lambda v: v.replace("sealed", "<s>"), lambda ts: "12:00")
        d = self.days[0]
        self.assertEqual(d["ships"][0]["about"], "old")
        self.assertEqual(([r["what"] for r in d["fixes"]], [r["what"] for r in d["orphans"]], d["ships"][0]["brings"]), (["#1"], ["#2"], "new"))
        self.assertNotIn("why", d["fixes"][0])
        self.assertEqual((d["brief"]["achievements"], d["brief"]["issues"]), ([{"text": "<s> door", "refs": []}], [{"text": "<s>", "blocker": True, "refs": []}]))   # kept before SHAPE 2
        ref = {"label": "sealed ship", "url": "https://example.invalid/s", "kind": "ship", "id": "x"}
        out.update(headline="A sealed day", achievements=[{"text": "sealed door", "repo": "delta", "big": True, "refs": [ref]}])
        (Path(self.t.name) / B.KEPT).write_text(json.dumps(kept))
        (Path(self.t.name) / B.FIGURES).write_text(json.dumps({"fence": "k", "ships": {"x": [{"kind": "diagram", "src": "data:a", "caption": "a sealed door", "url": None}, {"kind": "shot", "src": "d" * B.FIGURES_MAX}]}}))
        self.days[0]["ships"][0]["url"] = "https://example.invalid/s"
        B.attach(self.days, "k", lambda v: v.replace("sealed", "<s>"), lambda ts: "12:00")
        self.assertEqual((d["brief"]["headline"], d["brief"]["achievements"]),
                         ("A <s> day", [{"text": "<s> door", "repo": "delta", "big": True, "refs": [dict(ref, label="<s> ship")]}]))
        self.assertEqual([(f["kind"], f["url"]) for f in d["ships"][0]["figures"]], [("diagram", "https://example.invalid/s")])   # the second passes the page's bound
        f = d["ships"][0]["figures"][0]
        self.assertEqual(f["caption"], "a <s> door")
        self.assertNotIn("src", f)   # the state is polled whole: the image has a file of its own
        self.assertEqual(B.pictures(self.days), {f["key"]: "data:a"})
        cache = Path(self.t.name) / "day-figures"
        cache.mkdir()
        (cache / "drawn").write_text("x")
        B.attach(self.days, "another", str, lambda ts: "12:00")   # drawn under another fence: off the page and off the disk
        self.assertEqual((d["ships"][0]["figures"], (Path(self.t.name) / B.FIGURES).exists(), cache.exists(), B.pictures(self.days)), ([], False, False, {}))

    def test_a_figure_read_in_part_is_high_or_nothing(self):
        for n, d in enumerate(self.days):
            d["resources"] = {"attention": None, "infra": {"state": "partial", "usd": [10, 10, 10, 10, 2, 30, 1][n]}, "tokens": None}
        self.assertEqual([B.odd(self.days, i) for i in (4, 5)], [[], ["Infra dollars: 30, against a usual 10"]])
        self.assertEqual(B.packet(self.days, 4, {"delta"})[0]["at_least"], ["infra dollars"])
        for d, usd, state in zip(self.days, (4, 4, 4, 14, 14, 14, 14), ["partial"] * 3 + ["ok"] * 4):
            d["resources"]["infra"] = {"state": state, "usd": usd}
        self.assertEqual((B.odd(self.days, 3), B.usual(self.days, 3).get("infra dollars")), ([], None))   # floors are no usual for a day read whole

    def test_a_day_read_without_a_source_is_no_usual_for_one_that_has_it(self):
        def spend(ci, agy, alone):
            return {"attention": None, "infra": {"state": "partial", "usd": 5 + (ci or 0), "rows": [{"name": "CI machines", "usd": ci}, {"name": "Cloud nodes", "usd": 5}]},
                    "tokens": {"state": "partial", "vendors": [{"name": "Antigravity", "state": "partial", "tokens": agy * 1e6, "alone": alone}]}}
        for d in self.days[:5]:
            d["resources"] = spend(None, 4, True)
        for d in self.days[5:]:
            d["resources"] = spend(50, 90, False)
        names = {"infra dollars", "Antigravity tokens (millions)"}
        self.assertEqual([names & set(B.usual(self.days, i)) for i in (0, 5, 6)], [names, set(), set()])
        self.assertEqual(B.odd(self.days, 5), [])
        self.days[5]["resources"]["infra"] = {"state": "partial", "usd": 40, "rows": [{"name": "Cloud nodes", "usd": 40}]}
        self.assertEqual(B.odd(self.days, 5), ["Infra dollars: 40, against a usual 5"])   # it has no CI row either: a real jump
        self.days[5]["resources"] = spend(50, 90, False)
        for d in self.days[1:5]:
            d["resources"] = spend(10, 20, False)
        self.assertEqual({k: v for k, v in B.usual(self.days, 5).items() if k in names}, {"infra dollars": 15, "Antigravity tokens (millions)": 20})

    def test_a_run_reads_what_it_just_collected_and_keeps_what_was_sorted(self):
        root, asked = Path(self.t.name), []
        self.days[6].update(orphans=[dict(row("#9", title="new"), title="new")], ships=[dict({"id": "x", "name": "n", "repo": "delta", "brings": "said before", "about": "the doc's",
                                                                                               "steps": [1, 1], "days": 1, "impact": []})])
        (root / "overview-reports.json").write_text(json.dumps({"sig": "s", "days": self.days}))
        (root / B.KEPT).write_text(json.dumps({"fence": "k", "days": {self.days[6]["date"]: {"at": 0, "digest": "old", "out": {"kinds": {"delta #7": "fix"}}}}}))
        common = mock.Mock(__file__=__file__)
        gate = common.load_source.return_value
        gate.resolve.return_value = {"model": "m"}
        gate._picked_dir = gate._finish_dir = lambda repo: "" if repo == "delta" else None
        self.days[5]["landed"] = [dict(r, repo="elsewhere") for r in self.days[5]["landed"]]   # no login of its own: the days before still get theirs
        (root / "overview-reports.json").write_text(json.dumps({"sig": "s", "days": self.days}))

        def collect(_days, _key):
            B._save(B._resources_file(), {"days": {d["date"]: {"at": time.time(), "infra": {"state": "ok", "usd": 5}} for d in self.days}})

        def ask(_gate, _row, _login, doc):
            asked.append(doc)
            return {"headline": "h", "achievements": [], "issues": [], "anomalies": [], "ships": [], "others": [{"n": n["n"], "kind": "upkeep"} for n in doc["no_ship"]]}, ["m"]
        with mock.patch.object(B.helmlib, "_common", lambda: common), mock.patch.object(B, "collect", collect), mock.patch.object(B, "ask", ask), \
                mock.patch.object(B.os, "nice", lambda _n: 0), contextlib.redirect_stdout(io.StringIO()):
            B._run(root, "s", "k")
        self.assertEqual([d["day"] for d in asked], [self.days[i]["label"] for i in (6, 4, 3)])
        self.assertEqual((asked[0]["figures"]["infra dollars"], asked[0]["finished_ships"][0]["about"]), (5, "the doc's"))
        self.assertEqual(json.loads((root / B.KEPT).read_text())["days"][self.days[6]["date"]]["out"]["kinds"], {"delta #7": "fix", "delta #9": "upkeep"})

    def test_a_fence_set_while_the_numbers_are_read_holds_before_the_model(self):
        root = Path(self.t.name)
        for left in ({"sig": "another", "days": self.days}, None):   # built under the new fence, or removed by the poll
            (root / "overview-reports.json").write_text(json.dumps({"sig": "s", "days": self.days}))

            def collect(_days, _key, left=left):
                (root / "overview-reports.json").write_text(json.dumps(left)) if left else (root / "overview-reports.json").unlink()
            with mock.patch.object(B, "collect", collect), mock.patch.object(B, "ask") as ask, mock.patch.object(B.helmlib, "_common") as common, \
                    mock.patch.object(B.os, "nice", lambda _n: 0), contextlib.redirect_stdout(io.StringIO()) as said:
                self.assertEqual(B._run(root, "s", "k"), 0)
            self.assertEqual((ask.called, common.called), (False, False))
            self.assertIn("moved on", said.getvalue())

    def test_a_reading_from_before_the_day_ended_is_a_floor(self):
        ended = dict(self.days[0], ends=time.time() - DAY)
        for at, state, why in ((time.time() - 1.5 * DAY, "partial", "read at 12:00; x"), (time.time() - 60, "ok", "x")):
            B._save(B._resources_file(), {"days": {ended["date"]: {"at": at, "infra": {"state": "ok", "why": "x", "usd": 1}, "tokens": {"state": "unread", "why": "y"}}}})
            B.attach([ended], "k", str, lambda ts: "12:00")
            self.assertEqual([(ended["resources"][k]["state"], ended["resources"][k]["why"]) for k in ("infra", "tokens")], [(state, why), ("unread", "y")])

    def attention(self, **kw):
        """The owner's time as plumb's day-resources writes it: `sealed` is a confidential scope, and named."""
        link = "vscode://anthropic.claude-code/open?session="
        return dict({"state": "partial", "why": "scope sealed did not read", "active_min": 300, "messages": 9, "sessions": 4, "switches": 3, "longest_focus_min": 7,
                     "interruptions": {"total": 5, "paste": 5}, "predictable": 1, "misses": "no log of sealed", "left_out": ["sealed"],
                     "parts": {"typing": {"min": 100, "state": "ok", "why": "", "misses": ""}, "vscode": {"min": 200, "state": "partial", "why": "sealed", "misses": ""},
                               "pages": {"min": None, "state": "unread", "why": "x", "misses": ""}, "overhead": {"min": 20, "state": "ok", "why": "", "misses": ""}},
                     "by_scope": [{"scope": "red", "min": 200, "overhead": 5}, {"scope": "sealed", "min": 60, "overhead": 0}, {"scope": None, "min": 40, "overhead": 15}],
                     "by_session_top": [{"title": "Read the tides", "url": link + "a-1", "scope": "red", "min": 90}, {"title": "The sealed door", "url": link + "a-2", "scope": "red", "min": 50},
                                        {"title": "A quiet name", "url": link + "a-3", "scope": "sealed", "min": 45}, {"title": None, "url": None, "scope": None, "min": 30},
                                        {"title": "A bad  link", "url": "javascript:x", "scope": None, "min": 10}],
                     "clock_span": [1, 2]}, **kw)

    def spent(self, att, fence, clean=lambda v: v.replace("sealed", "<scope>"), key="k"):
        d = dict(self.days[0], ends=time.time() - DAY)
        B._save(B._resources_file(), {"days": {d["date"]: {"at": time.time(), "fence": key, "attention": att}}})
        B.attach([d], "k", clean, lambda ts: "12:00", fence=fence)
        return d["resources"]["attention"]

    def test_no_confidential_name_reaches_the_page_with_the_owners_time(self):
        fence = mock.Mock(torn=False, blind=False, conf={"sealed": {}}, scrub=lambda t: t.replace("sealed", "<scope>"))
        got = self.spent(self.attention(), fence)
        self.assertNotIn("sealed", json.dumps(got))
        self.assertEqual(got["top"], [{"title": "Read the tides", "url": "vscode://anthropic.claude-code/open?session=a-1", "min": 90}, {"title": "A bad link", "url": None, "min": 10}])
        # a title that names one goes with its link; its minutes stay, and with the confidential line all of it sums to the day
        self.assertEqual((got["confidential_min"], got["other_min"]), (60, 140))
        self.assertNotIn("a-2", json.dumps(got))
        self.assertNotIn("a-3", json.dumps(got))
        self.assertEqual((got["why"], got["misses"], got["parts"]["vscode"]["why"]), ("scope <scope> did not read", "no log of <scope>", "<scope>"))
        self.assertEqual({k: v["min"] for k, v in got["parts"].items()}, {"typing": 100, "vscode": 200, "pages": None, "overhead": 20})
        # a scope no registry flags is no confidential line, and no name either: the day's other minutes
        self.assertEqual(self.spent(self.attention(by_scope=[{"scope": "red", "min": 300, "overhead": 0}]), fence)["confidential_min"], 0)

    def test_a_day_with_assumed_reading_shows_its_total_alone(self):
        fence = mock.Mock(torn=False, blind=False, conf={}, scrub=str)
        got = self.spent(self.attention(parts={"typing": {"min": 100, "state": "ok"}, "reading": {"min": 200, "state": "ok"}}), fence)
        self.assertEqual((got["active_min"], "parts" in got, "top" in got), (300, False, False))
        self.assertEqual(B.sources({"resources": {"attention": got}})[1]["minutes of attention"], {True})   # no usual for a day counted now

    def test_a_day_read_under_another_fence_names_no_session(self):
        import backlog
        import helm_render
        common = helmlib._common()
        open_reg = {"scopes": {}, "repos": {"cellar": {}, "tide": {}}}
        closed = {"scopes": {"hush": {"confidential": True, "repos": ["cellar"]}}, "repos": open_reg["repos"]}
        att = self.attention(by_scope=[{"scope": None, "min": 300, "overhead": 0}], by_session_top=[
            {"title": "Merger price for the big client", "url": "vscode://anthropic.claude-code/open?session=a-1", "scope": None, "min": 300}])

        def shown(reg, guarded, counted_under):
            with mock.patch.object(common, "read_registry", lambda *_a, **_k: (reg, False)), mock.patch.object(helmlib, "GUARDED", guarded), mock.patch.object(helmlib, "guard_unread", lambda **_k: False):
                fence, now = backlog.Fence(common), helm_render._fence_key(reg, {n: s for n, s in reg["scopes"].items() if s.get("confidential")})
                d = dict(self.days[0], ends=time.time() - DAY)
                B._save(B._resources_file(), {"days": {d["date"]: {"at": time.time(), "fence": counted_under or now, "attention": att}}})
                B.attach([d], now, str, lambda ts: "12:00", fence=fence)
            return d["resources"]["attention"]
        guarded = set(helmlib.GUARDED)
        with mock.patch.object(helmlib, "GUARDED", guarded):
            was = helm_render._fence_key(open_reg, {})
        self.assertEqual(shown(open_reg, guarded, was)["top"][0]["title"], "Merger price for the big client")
        # its repo made confidential, or put on the guard list, since: the title says neither, so the key does
        for reg, names in ((closed, guarded), (open_reg, guarded | {"cellar"})):
            got = shown(reg, names, was)
            self.assertEqual((got["active_min"], "top" in got), (300, False))
            self.assertNotIn("Merger", json.dumps(got))
            self.assertIn("top", shown(reg, names, None))   # read again under it: plumb left out what it may not name
        self.assertNotIn("top", self.spent(self.attention(), mock.Mock(torn=False, blind=False, conf={}, scrub=str), key=None))   # counted before days had a key

    def test_the_collector_is_told_the_fence(self):
        with mock.patch.object(B.helmlib, "peer", lambda _n: "/x/day-resources"), mock.patch.object(B.subprocess, "run") as run, contextlib.redirect_stdout(io.StringIO()):
            run.return_value = mock.Mock(returncode=0, stdout="", stderr="")
            B.collect([dict(d, starts=1, ends=2) for d in self.days], "key-1")
        cmd = run.call_args[0][0]
        self.assertEqual(cmd[cmd.index("--fence") + 1], "key-1")

    def test_an_unread_fence_names_no_session(self):
        for fence in (None, mock.Mock(torn=True, blind=False, conf={}), mock.Mock(torn=False, blind=True, conf={})):
            got = self.spent(self.attention(), fence, clean=lambda _v: "")
            self.assertEqual((got["active_min"], got["why"], [k for k in ("top", "other_min", "confidential_min") if k in got]), (300, "", []))
            self.assertNotIn("sealed", json.dumps(got))

    def test_a_day_counted_the_old_way_is_as_it_was_and_no_usual_for_a_new_one(self):
        old = {k: v for k, v in self.attention(why="", state="ok").items() if k not in ("misses", "left_out", "parts", "by_scope", "by_session_top", "clock_span")}
        self.assertEqual(self.spent(old, mock.Mock(torn=False, blind=False, conf={})), old)
        for d in self.days:
            d["resources"] = {"attention": dict(old, active_min=60), "infra": None, "tokens": None}
        self.days[5]["resources"] = {"attention": dict(self.attention(), active_min=600), "infra": None, "tokens": None}
        self.assertNotIn("minutes of attention", B.usual(self.days, 5))
        self.assertEqual(B.usual(self.days, 4)["minutes of attention"], 60)

    def test_the_model_reads_the_owners_time_as_totals_alone(self):
        for d in self.days:
            d["ends"] = d.get("ends") or time.time() - DAY
        B._save(B._resources_file(), {"days": {d["date"]: {"at": time.time(), "attention": self.attention()} for d in self.days}})
        B.put_resources(self.days, lambda ts: "12:00")   # as the job calls it: no fence, no words
        self.assertNotIn("sealed", json.dumps([d["resources"] for d in self.days]))
        doc = B.packet(self.days, 6, {"delta"}, {})[0]
        self.assertEqual((doc["figures"]["minutes of attention"], doc["figures"]["interruptions"]), (300, 5))
        for word in ("sealed", "Read the tides", "vscode", "a-1", "by_scope"):
            self.assertNotIn(word, json.dumps(doc))

    def test_another_repos_steps_stay_out_of_the_packet(self):
        rows = [row("#1", title="own work", ship="p", steps=["a"]), dict(row("#2", title="their step", ship="p", steps=["b"]), repo="tenant")]
        meta = {"name": "Plan", "url": None, "repo": "delta", "done": 2, "of": 2}
        groups = S.sort_day(rows, S.Index([]), {"p": meta}, [], str)[0]
        card = S.plan_card("p", meta, [{"title": "own", "repo": "delta", "branch": "b1"}, {"title": "their step", "repo": "tenant", "branch": "b2"}], lambda t: t["repo"])
        self.assertEqual((card["repos"], card["branches"]), (["delta", "tenant"], [["delta", "b1"], ["tenant", "b2"]]))
        self.days[0].update(groups=groups, ships=[card])
        self.assertNotIn("their step", json.dumps(B.packet(self.days, 0, {"delta"})[0]))
        self.assertIn("their step", json.dumps(B.packet(self.days, 0, {"delta", "tenant"})[0]))
        self.days[0]["groups"] = None   # the sort failed: the landings still count
        self.assertEqual(B.packet(self.days, 0, {"delta"})[0]["steps_landed"], [])

    def test_the_call_runs_on_the_picked_login_alone(self):
        seen = []
        gate = mock.Mock(claude_env=lambda e: seen.append(e) or e, claude_bin=lambda: "claude", claude_flags=lambda _r: [], served_by=lambda *_a: [])
        run = mock.Mock(return_value=mock.Mock(returncode=0, stdout='{"structured_output": {}}'))
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": "/session", "ANTHROPIC_API_KEY": "x"}), mock.patch.object(B.subprocess, "run", run):
            B.ask(gate, {}, "", {})
            B.ask(gate, {}, "/picked", {})
        self.assertEqual([(e.get("CLAUDE_CONFIG_DIR"), "ANTHROPIC_API_KEY" in e) for e in seen], [(None, False), ("/picked", False)])

    def test_when_a_summary_is_due(self):
        d, end = self.days[0], self.days[0]["ends"]
        self.assertTrue(B.due(d, None, "a", end - 10, end))
        self.assertFalse(B.due(d, {"failed": end}, "a", end + 10, end))
        early = {"at": end - 10, "v": B.SHAPE, "digest": "a", "out": {}}
        self.assertTrue(B.due(d, {"at": end + B.SETTLE, "digest": "a", "out": {"x": 1}}, "a", end + 9 * DAY, end))   # kept under an older shape
        self.assertTrue(B.due(d, dict(early, out={"x": 1}), "a", end + B.SETTLE, end))
        self.assertFalse(B.due(d, dict(early, out={"x": 1}), "b", end + 10, end))
        self.assertFalse(B.due(d, {"at": end + B.SETTLE, "v": B.SHAPE, "digest": "a", "out": {"x": 1}}, "b", end + 9 * DAY, end))
        t = self.days[6]
        self.assertFalse(B.due(t, {"at": NOW, "v": B.SHAPE, "digest": "a", "out": {"x": 1}}, "b", NOW + B.TODAY_EVERY - 1, 0))
        self.assertTrue(B.due(t, {"at": NOW, "v": B.SHAPE, "digest": "a", "out": {"x": 1}}, "b", NOW + B.TODAY_EVERY, 0))
        self.assertFalse(B.due(t, {"at": NOW, "v": B.SHAPE, "digest": "a", "out": {"x": 1}}, "a", NOW + B.TODAY_EVERY, 0))
        self.assertFalse(B.due(day("2026-11-01", 0), None, "a", NOW, NOW))
        self.assertTrue(B.due(day("2026-11-01", 0, sent=[row("#9")]), None, "a", NOW, NOW))

    def test_what_was_sent_moves_the_day(self):
        d, more = day("2026-11-01", 0, sent=[row("#9")]), day("2026-11-01", 0, sent=[row("#9"), row("#8")])
        self.assertEqual((B.day_digest(d) == B.day_digest(dict(d)), B.day_digest(d) == B.day_digest(more)), (True, False))
        self.days[0].update(landed=[], sent_unread=True)
        self.assertEqual(B.packet(self.days, 0, None)[0]["sent_waiting_for_merge"], "did not read")

    def test_an_older_summary_of_a_day_with_nothing_of_ours_is_not_shown(self):
        out = {"headline": "their work", "achievements": [], "issues": [], "anomalies": [], "ships": {}, "kinds": {}}
        ship = {"id": "x", "name": "Tide", "brings": "a table", "steps": []}   # finished by its doc: no repo of a landing to ask a login for
        for v, landed, ships, shown in ((B.SHAPE - 1, 0, [], ""), (B.SHAPE - 1, 0, [ship], ""), (B.SHAPE - 1, 2, [], "their work"), (B.SHAPE, 0, [], "their work")):
            d = day("2026-11-01", landed, ships=ships)
            B._save(Path(self.t.name) / B.KEPT, {"fence": "k", "days": {d["date"]: {"v": v, "at": NOW, "model": "m", "out": out}}})
            B.attach([d], "k", str, lambda ts: "12:00")
            self.assertEqual(d["brief"]["headline"], shown, (v, landed))

    def test_the_answer_is_checked(self):
        def ref(n, kind="pr"):
            return {"label": "#%d" % n, "url": "https://example.invalid/%d" % n, "kind": kind}
        items = {1: {"key": "x", "ref": ref(1, "ship"), "repo": "delta", "more": [ref(8), ref(9), ref(10)]}, 2: {"key": "delta #2", "ref": ref(2), "repo": "delta"},
                 3: {"key": None, "ref": dict(ref(3), url="javascript:x"), "repo": "echo"}}
        got = {"headline": "One  day", "achievements": [{"text": "small", "big": False, "sources": [3, 2]}, 3, {"text": " "}] + [{"text": "a%d" % n, "big": True, "sources": [1, 77, True, "2"]} for n in range(4)],
               "issues": [{"text": "t", "blocker": "yes", "sources": "2"}, "x"], "anomalies": [{"text": "odd", "sources": []}],
               "ships": [{"n": 1, "brings": "b"}, {"n": 2, "brings": "c"}, {"n": True, "brings": "d"}], "others": [{"n": 2, "kind": "fix"}, {"n": 1, "kind": "fix"}, {"n": 3, "kind": "fix"}]}
        out = B.shape(got, items)
        self.assertEqual([(a["text"], a["big"], a["repo"]) for a in out["achievements"]],
                         [("a0", True, "delta"), ("a1", True, "delta"), ("a2", True, "delta"), ("small", False, "echo"), ("a3", False, "delta")])
        self.assertEqual([r["label"] for r in out["achievements"][0]["refs"]], ["#1", "#8", "#9"])   # the ship, then what landed on it
        self.assertEqual([r["label"] for r in out["achievements"][3]["refs"]], ["#2"])   # an address that is none is no pointer
        self.assertEqual((out["headline"], out["issues"], out["anomalies"]), ("One day", [{"text": "t", "refs": [], "blocker": False}], [{"text": "odd", "refs": []}]))
        self.assertEqual((out["ships"], out["kinds"]), ({"x": "b"}, {"delta #2": "fix"}))
        with self.assertRaises(ValueError):
            B.shape({"achievements": []}, {})

    def test_what_a_pull_request_says(self):
        body = "**Do this now**, on the machine:\n\n```bash\nrun it\n```\n\n## What\n\n| a | b |\n\nThe **search** can write to [a new index](https://example.invalid/x), and `read` it in shadow.\n\nCheck: CI green on everything that there is to check.\n\n- short"
        self.assertEqual(B.blurb(body), "The search can write to a new index, and read it in shadow.")
        self.assertLessEqual(len(B.blurb("word " * 400)), B.SAID)
        self.assertEqual(B.blurb(None), "")
        self.assertEqual(B.blurb("Now `day_brief.py` reads HELM_DAY_JOB, and _the whole_ __put_figures__ runs once a day."), "Now day_brief.py reads HELM_DAY_JOB, and the whole put_figures runs once a day.")
        self.assertEqual(B.blurb("The sealed scope's ledger now adds up on its own.\n\nThe open side can print its table as well.", hides=lambda t: "sealed" in t),
                         "The open side can print its table as well.")

        for text, kept in (("Fixes the login loop that signed people out every hour.", True), ("Plan pages now open in one click from every card.", True),
                           ("Fixes #12, which signed people out every hour of the day.", False), ("Refs: https://example.invalid/a/very/long/address/indeed", False),
                           ("Check: green on every machine that there is to run it on.", False), ("Step S3 — the third of the plan, as its doc describes it.", False)):
            self.assertEqual(bool(B.blurb(text)), kept, text)

    def test_no_raw_word_is_read_without_a_fence(self):
        for fence in (mock.Mock(torn=True, blind=False), mock.Mock(torn=False, blind=True)):
            with mock.patch.dict(sys.modules, {"backlog": mock.Mock(Fence=lambda _c, fence=fence: fence)}), mock.patch.object(B.helmlib, "_common"):
                self.assertIsNone(B._hides())
        fence = mock.Mock(torn=False, blind=False, scrub=lambda t: t.replace("sealed", "<scope>"))
        with mock.patch.dict(sys.modules, {"backlog": mock.Mock(Fence=lambda _c: fence)}), mock.patch.object(B.helmlib, "_common"):
            self.assertEqual([B._hides()(t) for t in ("a sealed door", "a door")], [True, False])
        with mock.patch.dict(os.environ, {"PLAN_NO_GH": ""}), mock.patch.object(B.gh_prs, "listed") as listed:
            self.assertEqual(B.bodies(self.days[0], {"delta"}, None), {})
        self.assertFalse(listed.called)
        fake = mock.Mock()
        with mock.patch.dict(sys.modules, {"day_figures": fake}), mock.patch.object(B, "_hides", lambda: None):
            B.draw(self.days, "s", "k")
        self.assertFalse(fake.figures.called or (Path(self.t.name) / B.FIGURES).exists())

    def test_a_fence_set_while_a_day_is_prepared_holds_before_the_model(self):
        root = Path(self.t.name)
        gate = mock.Mock(_finish_dir=lambda _repo: "")
        common = mock.Mock(__file__=__file__)
        common.load_source.return_value = gate
        for at in ("draw", "bodies"):
            (root / "overview-reports.json").write_text(json.dumps({"sig": "s", "days": self.days}))

            def moves(*_a):
                (root / "overview-reports.json").write_text(json.dumps({"sig": "another", "days": []}))
                return {}
            with mock.patch.object(B, "collect", lambda *_a: None), mock.patch.object(B, "draw", lambda *_a: None), mock.patch.object(B, "bodies", lambda *_a: {}), \
                    mock.patch.object(B, at, moves), mock.patch.object(B, "ask") as ask, mock.patch.object(B, "_hides", lambda: None), mock.patch.object(B.helmlib, "_common", lambda: common), \
                    mock.patch.object(B.os, "nice", lambda _n: 0), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(B._run(root, "s", "k"), 0)
            self.assertFalse(ask.called, at)

    def test_the_days_words_are_asked_once_a_repo(self):
        d = day("2026-11-01")
        d["landed"] = [dict(row("#1"), url="https://github.com/o/delta/pull/1"), dict(row("#2"), url="https://github.com/o/delta/pull/2"),
                       dict(row("#3"), repo="tenant", url="https://github.com/o/tenant/pull/3")]
        run = mock.Mock(return_value=mock.Mock(returncode=0, stdout=json.dumps([{"url": "https://github.com/o/delta/pull/1", "body": "It now opens a door for everyone who asks for it."}])))
        with mock.patch.dict(os.environ, {"PLAN_NO_GH": ""}), mock.patch.object(B.subprocess, "run", run), mock.patch.object(B.helmlib, "_common"):
            self.assertEqual(B.bodies(d, {"delta"}, lambda _t: False), {"https://github.com/o/delta/pull/1": "It now opens a door for everyone who asks for it."})
        self.assertEqual([c[0][0][4] for c in run.call_args_list], ["o/delta"])
        self.days[0].update(landed=d["landed"], orphans=[dict(d["landed"][0], title="A door")])
        doc, items = B.packet(self.days, 0, {"delta"}, {"https://github.com/o/delta/pull/1": "said"})
        self.assertEqual((doc["projects"], doc["no_ship"]), ({"delta": 2}, [{"n": 1, "repo": "delta", "title": "A door", "said": "said"}]))
        self.assertEqual(items[1]["ref"], {"label": "#1", "url": "https://github.com/o/delta/pull/1", "kind": "pr"})

    def test_pictures_are_drawn_from_a_ships_own_doc(self):
        top = Path(self.t.name) / "delta"
        (top / "docs").mkdir(parents=True)
        (top / "docs/tide.md").write_text("words")
        self.days[0]["ships"] = [{"id": i, "url": None} for i in ("doc:delta:docs/tide.md", "doc:delta:docs/gone.md", "doc:closed:docs/tide.md", "plan-1")]
        fake = mock.Mock(figures=mock.Mock(return_value=[{"src": "data:x"}]))
        with mock.patch.dict(sys.modules, {"day_figures": fake}), mock.patch.object(B.helmlib, "repo_tops", lambda: {"delta": [top], "closed": [top]}), \
                mock.patch.object(B.helmlib, "guarded", lambda n: n == "closed"), mock.patch.object(B, "_hides", lambda: str):
            B.draw(self.days, "s", "k")   # no reports copy of this sig: a fence moved while it drew, and nothing is kept
            self.assertFalse((Path(self.t.name) / B.FIGURES).exists())
            (Path(self.t.name) / "overview-reports.json").write_text(json.dumps({"sig": "s"}))
            fake.figures.reset_mock()
            B.draw(self.days, "s", "k")
        self.assertEqual([c[0][:3] for c in fake.figures.call_args_list], [(top, "docs/tide.md", "words")])
        self.assertEqual(json.loads((Path(self.t.name) / B.FIGURES).read_text()), {"fence": "k", "ships": {"doc:delta:docs/tide.md": [{"src": "data:x"}]}})

    def _run(self, logins, answer, code=0, late=None):
        """The job over a stand-in claude that keeps what it was sent."""
        root = Path(self.t.name)
        claude = root / "claude"
        claude.write_text("#!/bin/sh\ncat > '%s/sent'\necho x >> '%s/calls'\ncat '%s/answer'\nexit %d\n" % (root, root, root, code))
        claude.chmod(claude.stat().st_mode | stat.S_IXUSR)
        (root / "answer").write_text(json.dumps({"structured_output": answer}))
        (root / "overview-reports.json").write_text(json.dumps({"sig": "s", "days": self.days}))
        real = helmlib._common().load_source

        def load(name, path):
            gate = real(name, path)
            gate._picked_dir, gate._finish_dir = logins.get, (late or logins).get
            return gate
        with mock.patch.dict(os.environ, {"CLAUDE_BIN": str(claude)}), mock.patch.object(helmlib._common(), "load_source", load), \
                mock.patch.object(B, "collect", lambda *_a: None), mock.patch.object(B, "CALLS", 1):
            B.run("s", "k")
        return (root / "sent").read_text() if (root / "sent").exists() else None

    GOOD = {"headline": "h", "achievements": [{"text": "done", "big": False, "sources": []}], "issues": [], "anomalies": [], "ships": [], "others": []}

    def test_a_repo_of_another_login_is_never_sent(self):
        self.days[6]["orphans"] = [dict(repo="delta", what="#1", title="open work"), dict(repo="tenant", what="#2", title="their secret")]
        self.days[6]["landed"].append(dict(repo="tenant", what="#2"))
        sent = self._run({"delta": "", "tenant": "/logins/t"}, self.GOOD)
        self.assertIn("open work", sent)
        self.assertNotIn("their secret", sent)
        kept = json.loads((Path(self.t.name) / B.KEPT).read_text())
        self.assertEqual((kept["fence"], kept["days"]["2026-11-07"]["out"]["achievements"][0]["text"]), ("k", "done"))

    def test_no_login_with_room_makes_no_call(self):
        self.assertIsNone(self._run({}, self.GOOD))

    def test_the_landings_ceiling_is_this_jobs_own_road(self):
        self.days[6]["orphans"] = [dict(repo="delta", what="#1", title="open work"), dict(repo="tenant", what="#2", title="their secret")]
        self.days[6]["landed"].append(dict(repo="tenant", what="#2"))
        sent = self._run({}, self.GOOD, late={"delta": "", "tenant": "/logins/t"})
        self.assertIn("open work", sent)
        self.assertNotIn("their secret", sent)   # a repo of another login stays out on this road too

    def test_a_scopes_own_job_never_asks_for_the_landings_ceiling(self):
        root, gate = Path(self.t.name), mock.Mock(_picked_dir=lambda _repo: None)
        with mock.patch.object(helmlib._common(), "load_source", return_value=gate), mock.patch.object(B, "ask") as ask, \
                contextlib.redirect_stdout(io.StringIO()) as said:
            B.summaries(root, self.days, "k", lambda: False, lambda *_a: False)
        self.assertEqual((gate._finish_dir.called, ask.called), (False, False))
        self.assertIn("no login has room", said.getvalue())

    def test_a_failed_call_waits(self):
        self._run({"delta": ""}, self.GOOD, code=1)
        rec = json.loads((Path(self.t.name) / B.KEPT).read_text())["days"]["2026-11-07"]
        self.assertTrue(rec["failed"] and "out" not in rec)

    def test_the_job_starts_once_and_never_in_a_suite(self):
        with mock.patch.object(B.subprocess, "Popen") as start:
            with mock.patch.dict(os.environ, {"HELM_DAY_JOB": "0"}):
                self.assertFalse(B.kick("s", "k"))
            with mock.patch.dict(os.environ, {"HELM_DAY_JOB": "1"}):
                os.environ.pop("PLAN_NO_GH", None)
                self.assertTrue(B.kick("s", "k"))
                self.assertFalse(B.kick("s", "k"))
        self.assertEqual(start.call_count, 1)


if __name__ == "__main__":
    unittest.main()
