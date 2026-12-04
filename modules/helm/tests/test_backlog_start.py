"""The backlog's starter (S4): a case per guard, the seed road's argv and environment, dispatch's own refusal of the
run's `--next`, each budget, and the source reads S4 settled. No fleet, no network: peers are stand-ins, bar the real
keel, todo-md and dispatch's depth check."""
import argparse
import contextlib
import copy
import hashlib
import io
import json
import os
from pathlib import Path
import plistlib
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

import test_backlog as fixtures
import backlog_start as st

b, s = fixtures.b, fixtures.s
HELM = Path(__file__).resolve().parents[1]
DISPATCH = HELM.parent / "wharf-runs" / "bin" / "dispatch"


def step(**kw):
    i = {"key": "demo:docs/route.md#S2", "project": "demo", "kind": "step", "title": "The CI lane", "tier": "worker",
         "human": False, "blocked": False, "at_sea": False, "group": "sailing", "approval": "standing sail",
         "status": "not started", "decisions": 0, "irreversible": False, "foreign": False, "odd": False, "class_sails": True,
         "doc": "docs/route.md", "step": "S2", "est": {"cost_list": 20.0, "ci_minutes": 0}}
    i.update(kw)
    return i


def todo(**kw):
    return step(**dict({"key": "demo:TODO.md[fix-it]", "kind": "todo", "title": "Fix it", "tier": None, "doc": None,
                        "step": None, "status": None, "takeable": True}, **kw))


class Guards(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="backlog-start-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_a_clean_step_with_a_standing_or_answered_word_passes(self):
        for word in st.WORDS:
            with self.subTest(word=word):
                self.assertIsNone(st.guard(step(approval=word), self.root))

    def test_each_guard_refuses_whatever_word_the_item_carries(self):
        cases = {"a human step": dict(human=True), "a human (…) tier": dict(tier="human"),
                 "a principal tier": dict(tier="principal-worker"), "no tier": dict(tier=None),
                 "an open Reversible: no": dict(irreversible=True), "a project naming another repo": dict(foreign=True),
                 "an unread kind segment": dict(odd=True), "a step at work": dict(status="wip"),
                 "a decision owed": dict(decisions=1), "inside the grace": dict(approval=None),
                 "ready, not sailing": dict(group="ready"), "blocked": dict(blocked=True), "at sea": dict(at_sea=True),
                 "a proposal": dict(kind="proposal"), "a fenced key": dict(key="demo:docs/<scope>.md#S1")}
        for name, kw in cases.items():
            for word in st.WORDS:
                with self.subTest(guard=name, word=word):
                    self.assertIsNotNone(st.guard(step(approval=word, **kw) if "approval" not in kw else step(**kw), self.root))

    def test_a_word_outside_the_class_needs_approve(self):
        # a doc revised back to proposed after its sail: only approve lifts it (TODO.md [backlog-course-edges])
        out = step(class_sails=False, word_why="doc is not answered")
        for word in ("standing sail", "sail", "raise"):
            with self.subTest(word=word):
                self.assertEqual(st.guard(dict(out, approval=word), self.root), "doc is not answered")
        self.assertIsNone(st.guard(dict(out, approval="approve"), self.root))

    def test_a_physical_repo_never_starts(self):
        (self.root / ".claude").mkdir()
        for value, held in (("bench and soldering", True), ("none", False), (False, False)):
            with self.subTest(value=value):
                (self.root / ".claude/workflow.json").write_text(json.dumps({"physical": value}))
                self.assertEqual(st.guard(step(), self.root) is not None, held)

    def test_a_todo_item_starts_on_two_sorts_or_an_approve(self):
        self.assertIsNone(st.guard(todo(), self.root))
        self.assertIsNone(st.guard(todo(takeable=False, approval="approve"), self.root))
        self.assertIn("two sorts", st.guard(todo(takeable=False), self.root))
        self.assertIn("two sorts", st.guard(todo(takeable=False, approval="raise"), self.root))
        self.assertIsNotNone(st.guard(todo(human=True), self.root))

    def test_slug_is_a_seed_topic(self):
        for i in (step(), todo(), step(doc="docs/" + "a-very-long-design-document-name" * 3 + "-2026-11-05.md")):
            with self.subTest(key=i["key"]):
                t = st.slug(i)
                self.assertRegex(t, r"^bl-[a-z0-9][a-z0-9-]{1,36}[a-z0-9]$")
                self.assertLessEqual(len(t), 40)
        self.assertTrue(st.slug(step()).startswith("bl-route-s2-"))
        self.assertNotEqual(st.slug(step()), st.slug(step(key="demo:docs/other/route.md#S2")))


class StartRoad(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="backlog-road-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_every_forbidden_flag_is_refused(self):
        for flag in st.FORBIDDEN:
            for form in (flag, flag + "=x"):
                with self.subTest(flag=form), self.assertRaises(st.Refused):
                    st.checked(["dispatch", "claude/h/x", form])
        self.assertEqual(st.checked(["dispatch", "claude/h/x", "--repo", "r"]), ["dispatch", "claude/h/x", "--repo", "r"])

    def test_the_seed_road_writes_no_doc_and_runs_unattended_at_the_chains_last_depth(self):
        calls = []

        def run(argv, **kw):
            brief = Path(argv[argv.index("--file") + 1]).read_text() if "--file" in argv else None
            calls.append((argv, kw["env"], brief))
            out = "seeded claude/h/2026-12-03-%s in demo — docs/handoff/x.md, 5 lines; pushed\n" % argv[2] if argv[1] == "seed" else ""
            return subprocess.CompletedProcess(argv, 0, out, "")

        env = {"DISPATCH_LABEL": "x", "DISPATCH_SHIP": "s", "DISPATCH_DEPTH": "2", "CLAUDE_UNATTENDED": ""}
        for max_depth, depth in ((None, "4"), ("3", "2")):
            with self.subTest(max_depth=max_depth):
                calls.clear()
                e = dict(env, **({"DISPATCH_MAX_DEPTH": max_depth} if max_depth else {}))
                with patch.dict(os.environ, e), patch.object(st.helmlib, "peer", side_effect=lambda n: "/x/" + n), \
                        patch.object(st.subprocess, "run", side_effect=run):
                    if not max_depth:
                        os.environ.pop("DISPATCH_MAX_DEPTH", None)
                    branch, why = st.start(step(), str(self.root))
                self.assertIsNone(why)
                (seed, senv, brief), (disp, denv, _) = calls
                self.assertEqual(seed, ["/x/pickup", "seed", st.slug(step()), "--file", seed[4], "--repo", str(self.root), "--no-start"])
                self.assertEqual(disp, ["/x/dispatch", branch, "--repo", str(self.root)])
                for v in (senv, denv):
                    self.assertEqual((v["REGATTA_UNATTENDED"], v["DISPATCH_DEPTH"]), ("1", depth))
                    self.assertNotIn("DISPATCH_LABEL", v)
                    self.assertNotIn("DISPATCH_SHIP", v)
                self.assertFalse(Path(seed[4]).exists())
                self.assertIn("Task: Build S2 of docs/route.md: The CI lane\n", brief)
                self.assertIn("Backlog: demo:docs/route.md#S2\n", brief)
                self.assertIn("This step only; end with the WAITING line", brief)
                self.assertEqual(s.brief_keys(brief, "demo", ["docs/route.md"]), {"demo:docs/route.md#S2"})

    def test_a_refused_seed_or_dispatch_is_said_and_starts_nothing_more(self):
        for refused, want in (("seed", (None, "the seed refused (exit 2)")),
                              ("dispatch", ("claude/h/d-x", "dispatch refused the seeded branch (exit 2)"))):
            def run(argv, **kw):
                rc = 2 if argv[1] == refused or refused == "dispatch" and argv[1] != "seed" else 0
                return subprocess.CompletedProcess(argv, rc, "seeded claude/h/d-x in demo —\n" if argv[1] == "seed" else "", "")
            with self.subTest(refused=refused), patch.object(st.helmlib, "peer", side_effect=lambda n: "/x/" + n), \
                    patch.object(st.subprocess, "run", side_effect=run):
                self.assertEqual(st.start(step(), str(self.root)), want)

    def test_a_todo_start_briefs_the_whole_item(self):
        text = "- [fix-it] **Fix it** — the whole\n  item, two lines."
        brief = st.brief(todo(), text)
        self.assertIn("Task: Fix it (the TODO.md item `fix-it`)", brief)
        self.assertIn("Backlog: demo:TODO.md[fix-it]", brief)
        self.assertTrue(brief.rstrip().endswith("item, two lines."))
        self.assertEqual(s.brief_keys(brief, "demo", []), {"demo:TODO.md[fix-it]"})

    @unittest.skipUnless(DISPATCH.is_file(), "wharf-runs' dispatch is not beside helm")
    def test_the_runs_next_meets_dispatchs_own_refusal(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("DISPATCH_", "CLAUDE", "REGATTA_UNATTENDED"))}
        cfg = self.root / "gitconfig"
        cfg.write_text("[user]\nname = T\nemail = test\n[init]\ndefaultBranch = main\n")
        env.update(HOME=str(self.root / "u"), REGATTA_CONFIG=str(self.root / "cfg"), GIT_CONFIG_GLOBAL=str(cfg),
                   GIT_CONFIG_SYSTEM=os.devnull)
        repo = self.root / "r"
        for args in (["init", "-q", str(repo)], ["-C", str(repo), "commit", "-q", "--allow-empty", "-m", "i"],
                     ["-C", str(repo), "branch", "claude/h/2026-12-03-bl-route-s2-ab12"]):
            subprocess.run(["git", *args], env=env, check=True)
        pass_depth = int(st.start_env()["DISPATCH_DEPTH"])
        for depth, refused in ((pass_depth + 1, True), (pass_depth, False)):
            # the run's session holds the depth its start had (pass + 1); its --next is one deeper again
            with self.subTest(depth=depth):
                p = subprocess.run(["bash", str(DISPATCH), "claude/h/2026-12-03-bl-route-s2-ab12", "--next", "--repo",
                                    str(repo)], env=dict(env, DISPATCH_DEPTH=str(depth)), capture_output=True,
                                   text=True, timeout=120, stdin=subprocess.DEVNULL)
                self.assertEqual(p.returncode, 2)
                self.assertEqual("past %d a person starts the next" % st.max_depth() in p.stderr, refused, p.stderr[-400:])


class Reads(st.Reads):
    def __init__(self, arms=None, floors=None, logins=(), ceilings=None, queue=()):
        self._arms = {"claude": 2} if arms is None else arms
        self._floors, self._ceilings = floors or {}, ceilings
        self._logins = [{"provider": "claude", "eligible": True}] if logins == () else logins
        self._queue = [] if queue == () else queue

    def arms(self, root=None, text=None):
        return self._arms

    def floor(self, provider):
        return self._floors.get(provider)

    def logins(self, root=None):
        self.login_roots = getattr(self, "login_roots", []) + [root]
        return self._logins

    def ceilings(self):
        return self._ceilings

    def queue(self):
        return self._queue


class Fence:
    torn = blind = False
    reg = {}

    def __init__(self, common):
        self.common = common

    def scrub(self, v):
        return v


class Pass(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="backlog-pass-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.common = fixtures.Common(self.root, {"repos": {"demo": {}}, "scopes": {}})
        self.common.weekly = ("run", "", [])
        self.common.weekly_host = lambda job: self.common.weekly
        (self.root / "projects/demo").mkdir(parents=True)
        self.limits = {k: str(v) for k, v in b.LIMITS.items()}
        self.items = [step()]
        self.projects = [{"name": "demo", "share_list": 300.0}]
        self.lanes = {}
        self.sources = {k: "ok" for k in st.AT_SEA_READS}
        self.started = []
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(st.helmlib, "_common", return_value=self.common))
        stack.enter_context(patch.object(b, "public", side_effect=lambda doc, fence: doc))
        self.build = stack.enter_context(patch.object(b, "build", side_effect=self.fake_build))
        self.start = stack.enter_context(patch.object(st, "start", side_effect=self.fake_start))
        stack.enter_context(patch.object(st, "todo_text", return_value="- [fix-it] the item whole"))
        # the fixture's repo has no git: the read of what origin and other branches built has its own cases (Elsewhere)
        self.elsewhere = stack.enter_context(patch.object(st, "built_elsewhere", return_value=None))
        stack.enter_context(patch.object(st, "done_reader", return_value=lambda root, doc: {}))

    def fake_build(self, repos, scope, keep=None, **kw):
        keep.update(raw={"items": copy.deepcopy(self.items), "limits": dict(self.limits), "projects": self.projects,
                         "budgets": {"money": {"lanes": self.lanes}}, "roots": {"demo": str(self.root / "projects/demo")},
                         "sources": dict(self.sources)},
                    fence=Fence(self.common))

    def fake_start(self, i, root, text=None):
        self.started.append(i["key"])
        return "claude/h/2026-12-03-" + st.slug(i), None

    def run_pass(self, reads=None, dry_run=False, arm="on", repo=None):
        self.limits["arm"] = arm
        args = argparse.Namespace(action="start", key=None, repo=repo, scope=None, course_repo=None, limit=None,
                                  json=True, dry_run=dry_run)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            st.run_pass(args, reads or Reads(), now=time.time())
        return json.loads(out.getvalue())

    def whys(self, rec):
        return [r["why"] for r in rec["items"]]

    def test_dry_by_default_logs_the_would_be_start_and_a_queue_sample(self):
        rec = self.run_pass(arm="off", reads=Reads(queue=[{"state": "queued", "priority": "high"},
                                                         {"state": "running", "priority": "normal", "kind": "finish"}]))
        self.assertEqual([r["verdict"] for r in rec["items"]], ["would start"])
        self.assertEqual(self.started, [])
        self.assertFalse(rec["armed"])
        self.assertEqual(rec["queue"], {"queued": {"high build": 1}, "running": {"normal finish": 1}})
        log = (self.root / "logs/backlog/passes.jsonl").read_text().splitlines()
        self.assertEqual(json.loads(log[-1])["items"], rec["items"])
        self.assertFalse((self.common.CONFIG / "state/helm/backlog-started.json").exists())

    def test_armed_it_starts_and_records_the_start_at_once(self):
        rec = self.run_pass()
        self.assertEqual(self.started, ["demo:docs/route.md#S2"])
        self.assertEqual(rec["items"][0]["verdict"], "start")
        rows = st.load_started()
        self.assertEqual([(r["key"], r["state"], r["cost_list"]) for r in rows], [("demo:docs/route.md#S2", "started", 20.0)])

    def test_dry_run_and_the_host_rule_override_an_armed_switch(self):
        self.assertEqual(self.run_pass(dry_run=True)["items"][0]["verdict"], "would start")
        self.assertEqual(self.started, [])
        self.build.reset_mock()
        self.common.weekly = ("skip", "skipped: backlog does not run on testhost", [])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(st.run_pass(argparse.Namespace(repo=None, dry_run=False, json=True), Reads()), 0)
        self.assertIn("skipped", out.getvalue())
        self.build.assert_not_called()
        self.common.weekly = ("refuse", "refused: aurora/host is empty", [])
        with self.assertRaisesRegex(st.Refused, "aurora/host is empty"):
            st.run_pass(argparse.Namespace(repo=None, dry_run=False, json=True), Reads())

    def test_a_floor_above_normal_holds_every_start(self):
        for arms, floors in (({"claude": 2}, {"claude": "held: below the start floor (high)"}),
                             ({"claude": 1, "codex": 1}, {"codex": "held: below the start floor (high)"})):
            with self.subTest(floors=floors):
                rec = self.run_pass(Reads(arms=arms, floors=floors, logins=[{"provider": p, "eligible": True} for p in arms],
                                          ceilings={"codex": {"usd": 150}}))
                self.assertIn("floor holds a normal start", self.whys(rec)[0])
        self.assertEqual(self.started, [])

    def test_each_drawable_arm_needs_room(self):
        cases = (("odds unread", Reads(arms={}), "builder odds are unread"),
                 ("no eligible Claude login", Reads(logins=[{"provider": "claude", "eligible": False}]), "no eligible claude"),
                 ("logins unread", Reads(logins=None), "account limits unread"),
                 ("a vendor arm with no ceiling", Reads(arms={"claude": 1, "codex": 1},
                  logins=[{"provider": "claude", "eligible": True}, {"provider": "codex", "eligible": True}],
                  ceilings={"codex": {"usd": 0}}), "no North Star ceiling"))
        for name, reads, want in cases:
            with self.subTest(name):
                self.assertIn(want, self.whys(self.run_pass(reads))[0])
        self.assertEqual(self.started, [])
        ok = Reads(arms={"claude": 1, "antigravity": 1}, ceilings={"gemini": {"usd": 350}},
                   logins=[{"provider": "claude", "eligible": True}, {"provider": "antigravity", "eligible": True}])
        self.assertEqual(self.run_pass(ok)["items"][0]["verdict"], "start")

    def test_the_budgets(self):
        now = time.time()
        b2 = step(key="demo:docs/route.md#S3", step="S3")
        cases = (
            ("starts-pass", dict(limits={"starts-pass": "1"}, items=[step(), b2]), [None, "starts are spent"]),
            ("todo-starts", dict(items=[todo(), todo(key="demo:TODO.md[other]")]), [None, "TODO starts are spent"]),
            ("week envelope", dict(started=[{"key": "x", "at": now - 3600, "cost_list": 290, "project": "demo"}]),
             ["week's envelope is spent"]),
            ("an old start leaves the week", dict(started=[{"key": "x", "at": now - 8 * 86400, "cost_list": 290,
                                                           "project": "demo"}]), [None]),
            ("project share", dict(projects=[{"name": "demo", "share_list": 10.0}]), ["share is spent"]),
            ("queue-max", dict(started=[{"key": "x", "at": now, "branch": "claude/h/d-bl-x", "project": "o"},
                                        {"key": "y", "at": now, "branch": "claude/h/d-bl-y", "project": "o"}],
                               queue=[{"state": "queued", "topic": "bl-x", "branch": "claude/h/d-bl-x"},
                                      {"state": "queued", "topic": "bl-y", "branch": "claude/h/d-bl-y"},
                                      {"state": "queued", "topic": "bl-z", "branch": "claude/h/a-stranger"}]),
             ["queue-max"]),
            ("a stranger's bl- topic counts for nothing", dict(queue=[{"state": "queued", "topic": "bl-z", "branch": "b"}] * 3),
             [None]),
            ("queue unread", dict(queue=None), ["queue is unread"]),
            ("CI lane unread", dict(items=[step(est={"cost_list": 20, "ci_minutes": 35})]), ["CI lane is unread"]),
            ("CI lane read", dict(items=[step(est={"cost_list": 20, "ci_minutes": 35})], lanes={"demo": {"state": "ok"}}), [None]))
        for name, kw, want in cases:
            with self.subTest(name):
                self.items = kw.get("items", [step()])
                self.projects = kw.get("projects", [{"name": "demo", "share_list": 300.0}])
                self.lanes = kw.get("lanes", {})
                self.limits = dict({k: str(v) for k, v in b.LIMITS.items()}, **kw.get("limits", {}))
                st.save_started(kw.get("started", []))
                rec = self.run_pass(Reads(queue=kw.get("queue", [])))
                got = self.whys(rec)
                self.assertEqual(len(got), len(want))
                for g, w in zip(got, want):
                    self.assertTrue(g is None if w is None else w in (g or ""), (name, got))

    def test_an_unreadable_record_starts_nothing(self):
        p = self.common.CONFIG / "state/helm/backlog-started.json"
        p.parent.mkdir(parents=True)
        for torn in ('{"version": 1, "rows": "x"}', '{"version": 1, "rows": [{"key": "a", "at": 1'):
            with self.subTest(torn=torn):
                p.write_text(torn)
                with self.assertRaises(st.Refused):
                    self.run_pass()
                self.assertEqual(p.read_text(), torn)   # never overwritten with this pass's rows alone
        self.assertEqual(self.started, [])
        # a bound Course is still pulled and published: the record holds the starts alone
        import backlog_course as c
        with patch.object(c, "load", return_value={"repo": str(self.root / "c")}), \
                patch.object(c, "publish") as publish, self.assertRaisesRegex(st.Refused, "record is unreadable"):
            self.run_pass()
        self.assertEqual(publish.call_count, 1)
        self.assertIsNone(publish.call_args.args[0].bar)
        self.assertEqual(self.started, [])

    def test_a_dry_run_pulls_publishes_and_writes_nothing_and_repo_needs_it(self):
        with patch.object(st, "course_pass", side_effect=AssertionError("the Course pass ran")) as course:
            rec = self.run_pass(dry_run=True, repo=[str(self.root / "projects/demo")])
        course.assert_not_called()
        self.assertEqual(rec["items"][0]["verdict"], "would start")
        self.assertIn("dry run", rec["course"])
        self.assertFalse((self.common.CONFIG / "state/helm/backlog-pass.json").exists())
        self.assertFalse((self.common.CONFIG / "state/helm/backlog-started.json").exists())
        self.assertFalse((self.common.CONFIG / "state/helm/backlog-start.lock").exists())
        self.assertFalse((self.root / "logs/backlog/passes.jsonl").exists())   # no sample of the dry fortnight
        with self.assertRaisesRegex(st.Refused, "only with --dry-run"):
            self.run_pass(repo=[str(self.root / "projects/demo")])
        self.assertEqual(self.started, [])

    def test_what_is_at_sea_must_have_read(self):
        for k in st.AT_SEA_READS:
            with self.subTest(k):
                self.sources = dict({x: "ok" for x in st.AT_SEA_READS}, **{k: "unread"})
                self.assertIn("what is at sea did not read (%s)" % k, self.whys(self.run_pass())[0])
        self.assertEqual(self.started, [])

    def test_a_brief_past_pickups_cap_never_spends_a_slot(self):
        self.items = [todo(), todo(key="demo:TODO.md[other]", title="Other")]
        long = "- [fix-it] **Fix it**\n" + "\n".join("  line %d" % n for n in range(70))
        with patch.object(st, "todo_text", side_effect=lambda root, i: long if "fix-it" in i["key"] else "- [other] short"):
            rec = self.run_pass()
        self.assertIn("passes pickup's cap", self.whys(rec)[0])
        self.assertEqual(self.started, ["demo:TODO.md[other]"])   # the one TODO slot went to the item that fits

    def test_an_item_the_starter_could_never_start_is_blocked_before_rank(self):
        now = time.time()
        root = str(self.root / "projects/demo")
        long = "- [fix-it] **Fix it**\n" + "\n".join("  line %d" % n for n in range(70))
        cases = (("clean", step(), [], None, None),
                 ("over pickup's cap", todo(), [], long, "passes pickup's cap"),
                 ("TODO text unread", todo(), [], None, "did not read"),
                 ("seeded inside the record", step(), [{"key": step()["key"], "state": "seeded", "at": now}], None,
                  "seeded it within"),
                 ("refused within the day", step(), [{"key": step()["key"], "state": "refused", "at": now}], None,
                  "refused within the day"))
        for name, item, started, text, want in cases:
            with self.subTest(name), patch.object(st, "todo_text", return_value=text):
                why = st.pre_bar(started, now)(item, root, {})
                self.assertIsNone(why) if want is None else self.assertIn(want, why)
        ci = dict(step(), est=dict(step()["est"], ci_minutes=5))
        self.assertIn("CI lane is unread", st.pre_bar([], now)(ci, root, {}))
        self.assertIsNone(st.pre_bar([], now)(ci, root, {"demo": {"state": "ok"}}))
        self.assertIsNone(st.pre_bar([], now)(dict(step(), at_sea=True), root, {}))
        # a bug (main's S9) has no start road until issue loop S10: barred, so it holds no Sailing next slot
        self.assertIn("no bug until issue loop S10", st.pre_bar([], now)(dict(step(), kind="bug", key="bug:k"), root, {}))
        # a human step stays the owner's word (hands), even in a repo whose contract names physical work
        (Path(root) / ".claude").mkdir(exist_ok=True)
        (Path(root) / ".claude/workflow.json").write_text('{"physical": "bench work"}')
        self.assertIsNone(st.pre_bar([], now)(step(human=True), root, {}))
        self.assertIn("physical work", st.pre_bar([], now)(step(), root, {}))
        (Path(root) / ".claude/workflow.json").unlink()
        self.run_pass()
        self.assertTrue(callable(self.build.call_args.kwargs.get("bar")))

    def test_a_refused_seed_gives_its_budget_back_to_the_next_item(self):
        self.items = [step(), step(key="demo:docs/route.md#S3", step="S3")]
        self.limits["queue-max"] = "1"
        def refuse_first(i, root, text=None):
            self.started.append(i["key"])
            return (None, "the seed refused (exit 2)") if i["step"] == "S2" else ("claude/h/2026-12-03-" + st.slug(i), None)
        self.start.side_effect = refuse_first
        rec = self.run_pass()
        self.assertEqual([r["verdict"] for r in rec["items"]], ["refused", "start"])
        self.assertEqual(self.started, ["demo:docs/route.md#S2", "demo:docs/route.md#S3"])

    def test_a_start_built_elsewhere_is_skipped(self):
        self.elsewhere.return_value = "it reads done on origin/claude/h/x"
        rec = self.run_pass()
        self.assertEqual(self.whys(rec), ["it reads done on origin/claude/h/x"])
        self.assertEqual(self.started, [])

    def test_a_refused_seed_is_recorded_free_and_waits_a_day(self):
        self.start.side_effect = lambda i, root, text=None: (self.started.append(i["key"]), (None, "the seed refused (exit 2)"))[1]
        rec = self.run_pass()
        self.assertEqual((rec["items"][0]["verdict"], rec["items"][0]["why"]), ("refused", "the seed refused (exit 2)"))
        rows = st.load_started()
        self.assertEqual([(r["state"], r["cost_list"], r["branch"]) for r in rows], [("refused", 0, None)])
        self.assertIn("refused within the day", self.whys(self.run_pass())[0])
        self.assertEqual(len(self.started), 1)
        rows[0]["at"] -= 2 * 86400
        st.save_started(rows)
        self.run_pass()
        self.assertEqual(len(self.started), 2)

    def test_a_seeded_item_is_never_seeded_again_inside_the_record(self):
        # its branch may be on no ref here (curated, or queued from another host): the record holds it
        for state in ("started", "seeded"):
            with self.subTest(state=state):
                st.save_started([{"key": "demo:docs/route.md#S2", "at": time.time() - 9 * 86400, "state": state,
                                  "branch": "claude/h/x-bl-route-s2-ab12", "cost_list": 0, "project": "demo"}])
                rec = self.run_pass()
                self.assertIn("the starter seeded it within 30 days", self.whys(rec)[0])
        self.assertEqual(self.started, [])

    def test_a_refused_dispatch_says_seeded(self):
        self.start.side_effect = lambda i, root, text=None: ("claude/h/d-x", "dispatch refused the seeded branch (exit 2)")
        self.assertEqual(self.run_pass()["items"][0]["verdict"], "seeded")
        self.assertEqual([r["state"] for r in st.load_started()], ["seeded"])

    def test_the_boards_snapshot_shows_this_passs_starts_at_sea(self):
        self.items = [step(), step(key="demo:docs/route.md#S3", step="S3", group="ready", approval=None)]
        self.run_pass()
        snap = json.loads((self.common.CONFIG / "state/helm/backlog-pass.json").read_text())["doc"]
        self.assertEqual({i["key"]: (i["group"], i["at_sea"]) for i in snap["items"]},
                         {"demo:docs/route.md#S2": ("at_sea", True), "demo:docs/route.md#S3": ("ready", False)})

    def test_a_scope_word_in_a_branch_or_reason_is_scrubbed_from_the_log(self):
        self.items = [step(), step(key="demo:docs/route.md#S3", step="S3", tier="principal-worker")]
        with patch.object(Fence, "scrub", lambda self, v: json.loads(json.dumps(v).replace("route", "<scope>"))):
            rec = self.run_pass()
        text = json.dumps(rec) + (self.root / "logs/backlog/passes.jsonl").read_text()
        self.assertEqual(self.started, ["demo:docs/route.md#S2"])
        self.assertNotIn("route", text)
        self.assertIn("bl-<scope>-s2-", rec["items"][0]["branch"])
        # the record's room keys name the project: a scope word there is scrubbed too
        st.save_started([])
        with patch.object(Fence, "scrub", lambda self, v: json.loads(json.dumps(v).replace("demo", "<scope>"))):
            self.run_pass()
        last = json.loads((self.root / "logs/backlog/passes.jsonl").read_text().splitlines()[-1])
        self.assertEqual(list(last["room"]), ["claude <scope>"])
        self.assertNotIn("demo", json.dumps(last))

    def test_the_room_read_judges_logins_for_the_items_repo(self):
        reads = Reads()
        self.assertEqual(self.run_pass(reads)["items"][0]["verdict"], "start")
        self.assertEqual(reads.login_roots, [str(self.root / "projects/demo")])
        self.assertEqual(st.provider_room(["claude"], reads, "/r")["claude"], None)
        self.assertEqual(reads.login_roots[-1], "/r")

    def test_a_login_whose_last_probe_failed_grants_no_room(self):
        rec = self.run_pass(Reads(logins=[{"provider": "claude", "eligible": True, "probe": "its start reached no first turn"}]))
        self.assertIn("no eligible claude", self.whys(rec)[0])
        self.assertEqual(self.started, [])

    def test_course_pass_fetches_entry_branches_only_inside_the_starter(self):
        import backlog_course as c
        seen, bars = [], []
        bar = st.pre_bar([], time.time())
        def build(*a, **kw):
            seen.append(kw.get("fetch_entries"))
            bars.append(kw.get("bar"))
            raise c.Refused("stop after build")
        args = argparse.Namespace(action="publish", key=None, repo=None, scope=None, course_repo=str(self.root / "c"),
                                  limit=None, json=False, dry_run=False)
        with patch.object(b, "load_peer", return_value=type("K", (), {"repo_name": lambda self, r: "demo"})()), \
                patch.object(c, "load", return_value={"repo": str(self.root / "c")}), \
                patch.object(c, "location", return_value=(self.root / "c", "claude/h/2026-12-03-backlog")), \
                patch.object(c, "sync_branch"), patch.object(c, "deployable"), patch.object(c, "ask_mode"), \
                patch.object(c, "page_identity", return_value=False), patch.object(c, "read_answers", return_value="abc"), \
                patch.object(c, "git", return_value=""), patch.object(b, "build", side_effect=build):
            with self.assertRaisesRegex(c.Refused, "stop after build"):
                c.publish(args)
            msg, ok = st.course_pass(args, {}, bar)
        self.assertFalse(ok)
        self.assertIn("stop after build", msg)
        self.assertEqual(seen, [False, True])
        self.assertEqual(bars, [None, bar])   # the starter's bar reaches the Course pass's own build (D1-A)

    def test_a_bound_course_gives_a_barred_items_sail_slot_to_the_next(self):
        # The Course pass's build fills KEEP, so it is the one build the starter judges: without the bar there,
        # the item the starter could never start ranks first and holds Sailing next's one slot every hour.
        import backlog_course as c
        first, second = step(group="ready"), step(key="demo:docs/route.md#S3", step="S3", group="ready")
        self.items = [first, second]
        st.save_started([{"key": first["key"], "at": time.time() - 86400, "state": "seeded", "project": "demo",
                          "branch": "claude/h/x-bl-route-s2-ab12", "cost_list": 0}])

        def ranked_build(repos, scope, keep=None, bar=None, **kw):
            self.fake_build(repos, scope, keep=keep)
            slots = 1   # rank()'s Sailing next, one slot: the first item that is not blocked takes it
            for i in keep["raw"]["items"]:
                why = bar and bar(i, keep["raw"]["roots"][i["project"]], self.lanes)
                if why:
                    i.update(blocked=True, blocked_why=why, group="blocked")
                elif slots:
                    i["group"], slots = "sailing", slots - 1

        def publish(args):   # the real publish's build call, past its pull and before its render
            b.build(args.repo, None, keep=args.keep, fetch_entries=args.fetch_entries, bar=getattr(args, "bar", None))

        self.build.side_effect = ranked_build
        with patch.object(c, "load", return_value={"repo": str(self.root / "c")}), \
                patch.object(c, "publish", side_effect=publish):
            rec = self.run_pass()
        self.assertEqual(self.build.call_count, 1)   # the Course pass's build is the pass's only one
        self.assertEqual(self.started, [second["key"]])
        self.assertEqual([i["key"] for i in rec["items"]], [second["key"]])


class LiveShapes(unittest.TestCase):
    """The peers' own output shapes, as a real call prints them."""

    def test_dry_run_belongs_to_start_alone(self):
        for action in (None, "publish", "hold"):
            with self.subTest(action=action), self.assertRaisesRegex(b.ScopeRefused, "starter's alone"):
                b.command(argparse.Namespace(action=action, dry_run=True, key=None, limit=None, scope=None, repo=None))

    def test_a_run_of_no_lines_costs_its_fixed_part(self):
        prior = copy.deepcopy(b.PRIORS)
        i = {"human": False, "lines": 0, "tier": "worker", "kind": "step", "title": "Session worker", "decisions": 0}
        self.assertEqual(b.estimate(i, prior, None, {})["cost_list"], round(prior["fixed_list"], 2))
        self.assertEqual(b.estimate(dict(i, human=True), prior, None, {})["cost_list"], 0.0)

    def test_the_north_star_ceilings_sit_under_north_star(self):
        show = {"file": "/x/north-star.json", "revision": 3, "strategic": True, "why": "",
                "north_star": {"ceilings": {"weekly": {"codex": {"usd": 150}, "gemini": {"usd": 350}}}}}
        with patch.object(b, "peer_read", return_value=show):
            self.assertEqual(st.Reads().ceilings(), {"codex": {"usd": 150}, "gemini": {"usd": 350}})
        with patch.object(b, "peer_read", return_value={"ceilings": {"weekly": {"codex": {"usd": 150}}}}):
            self.assertIsNone(st.Reads().ceilings())

    def test_the_arm_read_sizes_a_brief_through_the_real_peers(self):
        # the real buildercoin and blueprintlib, as libexec/helm loads them: buildercoin's gpt_size imports blueprintlib
        # only when called, after load_peer has put sys.path back, so the read sizes through blueprintlib's own load
        load = b.load_peer
        coin = load("buildercoin.py")
        self.assertIsNotNone(coin)
        vendor = tuple(0 if a[3] == "claude" else 1 for a in coin.ARMS)
        coin.rotation_window = lambda *a: ("2099-01-01", "on")
        coin.rotation_gate = lambda primary: (None, {})
        coin.read_odds = lambda: (vendor, "live")
        text = st.brief(step(tier="sr-worker"))
        with patch.object(b, "load_peer", side_effect=lambda name: coin if name == "buildercoin.py" else load(name)):
            arms = st.Reads().arms("/repo", text)
        self.assertIsInstance(arms, dict)
        self.assertTrue(arms)
        self.assertNotIn("claude", arms)

    def test_the_arm_set_is_what_dispatch_would_draw_for_the_brief(self):
        # buildercoin's _draw: rotation off, a fenced scope or odds of all 0 run today's builder (Claude); a sized
        # brief draws by its size; a confidential scope keeps the Claude arms; odds that do not read grant nothing
        arms = (("opus-high", "", "", "claude"), ("gpt-big", "", "", "codex"), ("carbon-high", "", "", "antigravity"))

        class Coin:
            ARMS, SIZE_ODDS = arms, {"gpt-big": {}}
            window, gate, odds, size = ("2099-01-01", "on"), (None, {}), ((0, 3, 1), "live"), None

            def rotation_window(self):
                return self.window

            def rotation_gate(self, primary):
                return self.gate

            def read_odds(self):
                return self.odds

            def road_weights(self, w):
                return w

            def brief_size(self, text):   # served as blueprintlib.py too (the patch answers every peer)
                return self.size

            def sized_weights(self, w, size):
                return (0, 0, w[2])

        cases = (("rotation on", {}, {"codex": 3, "antigravity": 1}),
                 ("rotation off", dict(window=(None, "off")), {"claude": 1}),
                 ("scope fenced", dict(gate=("no rotation", {})), {"claude": 1}),
                 ("odds all 0", dict(odds=((0, 0, 0), "live")), {"claude": 1}),
                 ("odds unread", dict(odds=(None, "torn")), None),
                 ("a sized brief", dict(size="gpt-big"), {"antigravity": 1}),
                 ("confidential", dict(gate=(None, {"confidential": True}), odds=((2, 3, 1), "live")), {"claude": 2}))
        for name, attrs, want in cases:
            with self.subTest(name):
                coin = Coin()
                coin.__dict__.update(attrs)
                with patch.object(b, "load_peer", return_value=coin):
                    self.assertEqual(st.Reads().arms("/repo", "Task: x\nTier: sr-worker\n"), want)
        with patch.object(b, "load_peer", return_value=None):
            self.assertIsNone(st.Reads().arms("/repo", "x"))

    def test_a_torn_queue_store_is_unread(self):
        for d, want in (({"entries": [], "unreadable": True, "why": ["torn"]}, None),
                        ({"entries": [{"state": "queued"}], "unreadable": True}, None),
                        ({"entries": [{"state": "queued"}]}, [{"state": "queued"}]), (None, None)):
            with self.subTest(d=d), patch.object(b, "peer_read", return_value=d):
                self.assertEqual(st.Reads().queue(), want)


class Elsewhere(unittest.TestCase):
    """built_elsewhere on real git: a checkout behind origin's main holds every start; a step stamped done on origin's
    main or on an unmerged claude/* ref (a curated landing's open PR carries no brief) is not started again."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="backlog-else-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        cfg = self.root / "gitconfig"
        cfg.write_text("[user]\nname = T\nemail = test\n[init]\ndefaultBranch = main\n")
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=str(cfg), GIT_CONFIG_SYSTEM=os.devnull,
                        GIT_CONFIG_NOSYSTEM="1")
        self.origin, self.repo = self.root / "origin.git", self.root / "repo"
        self.git("init", "-q", "--bare", str(self.origin))
        self.git("init", "-q", "-b", "main", str(self.repo))
        self.write("not started")
        self.git("-C", str(self.repo), "remote", "add", "origin", str(self.origin))
        self.git("-C", str(self.repo), "push", "-q", "origin", "main")
        self.git("-C", str(self.repo), "fetch", "-q", "origin")
        patcher = patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": str(cfg), "GIT_CONFIG_SYSTEM": os.devnull})
        patcher.start()
        self.addCleanup(patcher.stop)

    def git(self, *args):
        subprocess.run(["git", *args], env=self.env, check=True, capture_output=True)

    def write(self, status, msg="doc"):
        (self.repo / "docs").mkdir(exist_ok=True)
        (self.repo / "docs/route.md").write_text("# Route\n\n## Action plan\n\n- **S2 — The CI lane** · session `worker` "
                                                 "· status: %s\n" % status)
        self.git("-C", str(self.repo), "add", "-A")
        self.git("-C", str(self.repo), "commit", "-q", "-m", msg)

    def test_a_clean_checkout_with_no_other_copy_passes(self):
        self.assertIsNone(st.built_elsewhere(step(), str(self.repo)))
        self.assertIsNone(st.built_elsewhere(todo(), str(self.repo)))

    def test_a_step_done_on_an_unmerged_branch_is_not_started(self):
        self.git("-C", str(self.repo), "checkout", "-q", "-b", "claude/h/2026-12-03-route-s2")
        self.write("done 2026-12-03 claude/h/2026-12-03-route-s2")
        self.git("-C", str(self.repo), "push", "-q", "origin", "claude/h/2026-12-03-route-s2")
        self.git("-C", str(self.repo), "checkout", "-q", "main")
        self.git("-C", str(self.repo), "branch", "-q", "-D", "claude/h/2026-12-03-route-s2")
        self.git("-C", str(self.repo), "fetch", "-q", "origin")
        why = st.built_elsewhere(step(), str(self.repo))
        self.assertIn("reads done on origin/claude/h/2026-12-03-route-s2", why)
        self.assertIsNone(st.built_elsewhere(step(key="demo:docs/route.md#S3", step="S3"), str(self.repo)))
        # the pre-rank bar reads the same, so the step gives its Sailing next slot away
        self.assertIn("reads done on", st.pre_bar([], time.time())(step(), str(self.repo), {}))

    def test_a_local_head_and_keels_own_status_spellings_count(self):
        # keel's parse_step reads `status : Done …` as done (no grep dialect: Apple git's -E has no \\s)
        self.git("-C", str(self.repo), "checkout", "-q", "-b", "claude/h/2026-12-03-local")
        self.write("x")
        (self.repo / "docs/route.md").write_text((self.repo / "docs/route.md").read_text()
                                                 .replace("· status: x", "· status : Done 2026-12-03"))
        self.git("-C", str(self.repo), "commit", "-q", "-am", "S2 done, spelled oddly")
        self.git("-C", str(self.repo), "checkout", "-q", "main")
        self.assertIn("reads done on claude/h/2026-12-03-local", st.built_elsewhere(step(), str(self.repo)))

    def test_a_grep_that_fails_holds(self):
        read = st.done_reader()
        with patch.object(st, "git_out", side_effect=lambda root, *a: (0, "") if a[0] == "for-each-ref" else (128, "")):
            self.assertIn("do not read", st.done_elsewhere(step(), str(self.repo), read))

    def test_a_checkout_behind_origin_holds_every_start(self):
        work = self.root / "other"
        self.git("clone", "-q", str(self.origin), str(work))
        (work / "docs/route.md").write_text((work / "docs/route.md").read_text().replace("not started", "done"))
        self.git("-C", str(work), "commit", "-q", "-am", "S2 done")
        self.git("-C", str(work), "push", "-q", "origin", "main")
        self.git("-C", str(self.repo), "fetch", "-q", "origin")
        for item in (step(), todo()):
            with self.subTest(item["kind"]):
                self.assertIn("behind origin/main", st.built_elsewhere(item, str(self.repo)))

    def test_more_refs_than_one_grep_takes_are_all_read(self):
        # 205 unmerged refs that read not started fill the first grep; the done one sorts last, in the second
        self.git("-C", str(self.repo), "checkout", "-q", "-b", "side")
        self.git("-C", str(self.repo), "commit", "-q", "--allow-empty", "-m", "side work")
        for n in range(205):
            self.git("-C", str(self.repo), "update-ref", "refs/heads/claude/h/2026-12-03-n%03d" % n, "HEAD")
        self.git("-C", str(self.repo), "checkout", "-q", "-b", "claude/h/2026-12-03-zz-last")
        self.write("done 2026-12-03")
        self.git("-C", str(self.repo), "checkout", "-q", "main")
        refs = subprocess.run(["git", "-C", str(self.repo), "for-each-ref", "--no-merged=origin/main", "refs/heads/claude/"],
                              capture_output=True, text=True, env=self.env).stdout.splitlines()
        self.assertEqual(len(refs), 206)
        self.assertIn("reads done on claude/h/2026-12-03-zz-last", st.built_elsewhere(step(), str(self.repo)))

    def test_no_origin_reads_as_unread_never_as_clean(self):
        self.git("-C", str(self.repo), "remote", "remove", "origin")
        self.assertIn("does not read", st.built_elsewhere(step(), str(self.repo)))


class PassSnapshot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="backlog-snap-")
        self.addCleanup(tmp.cleanup)
        self.reg = {"repos": {"demo": {}}, "scopes": {}}
        self.c = fixtures.Common(Path(tmp.name), self.reg)

    def test_the_board_reads_a_fresh_pass_whole_judges_a_changed_registry_and_drops_a_stale_one(self):
        doc = b.empty("ok")
        fence = b.Fence(self.c)
        b.write_pass(doc, fence, 1000.0)
        self.assertEqual(b.read_pass(b.Fence(self.c), 1010.0), b.public(doc, fence))
        self.assertIsNone(b.read_pass(b.Fence(self.c), 1000.0 + b.PASS_MAX_AGE))
        self.assertIsNone(b.read_pass(b.Fence(self.c), 990.0))   # a clock that stepped back reads no pass
        self.reg["scopes"]["sealed"] = {"repos": ["demo"], "confidential": True}
        with patch.object(b, "refence", return_value="judged again") as again:
            self.assertEqual(b.read_pass(b.Fence(self.c), 1010.0), "judged again")
        again.assert_called_once()


class SourcesS4(unittest.TestCase):
    setUpClass = classmethod(fixtures.Backlog.setUpClass.__func__)
    tearDownClass = classmethod(fixtures.Backlog.tearDownClass.__func__)

    def setUp(self):
        fixtures.Backlog.setUp(self)
        self.todo_md = b.load_peer("todo-md")
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, {"PLAN_NO_GH": "1", "PLAN_NO_WHARF": "1"}))

    def reader(self, lines=None):
        peers = {"keel": self.keel, "todo-md": self.todo_md}
        with patch.object(s, "load_peer", side_effect=peers.get), patch.object(s, "peer_read", return_value=lines):
            return s.Sources(self.c, self.fence)

    def test_council_papers_and_bench_arms_are_no_plans(self):
        aside = ("docs/x/council/draft.md", "docs/x/council-20261109-125140/draft.md", "docs/x/council/papers/p.md",
                 "docs/x/council/r0-arm.md", "docs/plumb/bench-principal-2026-11-09/designs/blind/a/design.md",
                 "docs/plumb/bench-principal-2026-11-09/designs/raw/r1/folder/council/draft.md")
        kept = ("docs/bro/pipeline-council-2026-11-15.md", "docs/plumb/notes.md", "docs/plumb/bench.md")
        for rel in aside + kept:
            (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / rel).write_text(fixtures.DOC)
        r = self.reader()
        r.steps("demo", self.repo)
        docs = {i["doc"] for i in r.items}
        self.assertEqual(docs, {"docs/route.md", *kept})

    def test_a_multi_line_step_reads_unread_and_never_sails(self):
        self.doc.write_text(fixtures.DOC + "- **S5 — CI once per landing.**\n  - a sub-bullet that is no status\n")
        r = self.reader()
        r.steps("demo", self.repo)
        s5 = next(i for i in r.items if i["key"].endswith("#S5"))
        self.assertFalse(s5["class_sails"])
        self.assertEqual(s5["word_why"], "step status unread")

    def test_a_done_step_with_a_parenthesised_description_is_no_item(self):
        self.doc.write_text(fixtures.DOC.replace(
            "- **S1 — Foundation** · session `worker` | project `demo` | — · status: done",
            "- **S1 — notes** (judge section 4, built as T2: the reader over `status: new` notes; G5) · session `worker` "
            "| project `demo` · after: S0 · status: done 2026-10-29 claude/h/2026-10-29-routed-s6"))
        r = self.reader()
        r.steps("demo", self.repo)
        self.assertNotIn("demo:docs/route.md#S1", {i["key"] for i in r.items})
        self.assertEqual(r.docs[("demo", "docs/route.md")]["steps"]["S1"]["status"], "done")

    def test_the_guard_fields_ride_on_each_step(self):
        self.doc.write_text(fixtures.DOC.replace("Reversible: yes", "Reversible: no").replace("  ➤ Answer:\n  A\n", "  ➤ Answer:\n"))
        r = self.reader()
        r.steps("demo", self.repo)
        s2, _s3, s4 = r.items
        self.assertTrue(s2["irreversible"])
        self.assertTrue(s4["foreign"])
        self.assertFalse(s2["odd"])

    def tidy_row(self, sorts, sha):
        p = self.c.LOG_DIR / "tidy" / "last-report.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"followups": [{"repo": "demo", "class": "C11", "key": "demo:fix-it", "id": "fix-it",
                                                "source_key": "demo:TODO.md[fix-it]", "sha": sha, "auto_sorts": sorts}]}))

    def test_two_sorts_a_day_apart_make_a_todo_item_takeable_on_its_text_as_sorted(self):
        text = "# TODO\n\n- [fix-it] **Fix it** — the whole item,\n  over two lines.\n"
        (self.repo / "TODO.md").write_text(text)
        whole = "- [fix-it] **Fix it** — the whole item,\n  over two lines."
        sha = hashlib.sha256(whole.encode()).hexdigest()[:16]
        for sorts, row_sha, takes in ((2, sha, True), (3, sha, True), (1, sha, False), (2, "0" * 16, False), (True, sha, False)):
            with self.subTest(sorts=sorts, sha=row_sha):
                self.tidy_row(sorts, row_sha)
                r = self.reader("fix-it\tFix it\n")
                with patch.object(s.Sources, "at_sea"):
                    items = r.collect()
                t = next(i for i in items if i["key"] == "demo:TODO.md[fix-it]")
                self.assertEqual(bool(t.get("takeable")), takes)
                self.assertEqual(t["class_sails"], takes)

    def test_a_queued_entrys_branch_with_no_ref_here_is_fetched_or_unread(self):
        repo = self.root / "q"
        env = dict(os.environ, GIT_CONFIG_GLOBAL=str(self.root / "qcfg"), GIT_CONFIG_SYSTEM=os.devnull)
        (self.root / "qcfg").write_text("[user]\nname = T\nemail = test\n[init]\ndefaultBranch = main\n")
        origin = self.root / "q-origin"
        for args in (["init", "-q", "--bare", str(origin)], ["init", "-q", str(repo)],
                     ["-C", str(repo), "commit", "-q", "--allow-empty", "-m", "i"],
                     ["-C", str(repo), "remote", "add", "origin", str(origin)],
                     ["-C", str(repo), "push", "-q", "origin", "HEAD:refs/heads/claude/h/2026-12-03-elsewhere"],
                     ["-C", str(repo), "update-ref", "-d", "refs/remotes/origin/claude/h/2026-12-03-elsewhere"]):
            subprocess.run(["git", *args], env=env, check=True)
        remote_ref = "refs/remotes/origin/claude/h/2026-12-03-elsewhere"
        self.assertIsNone(b.run(["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", "refs/heads/claude/h/2026-12-03-elsewhere"]))
        self.assertIsNone(b.run(["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", remote_ref]))
        with patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": env["GIT_CONFIG_GLOBAL"], "GIT_CONFIG_SYSTEM": os.devnull}):
            src = type("S", (), {"states": {}, "fetch_entries": False, "git": lambda self, root, *a: b.run(["git", "-C", root, *a])})()
            s.Sources.entry_brief(src, str(repo), "claude/h/2026-12-03-elsewhere")
            self.assertEqual(src.states.get("branches"), "some branch briefs unread")
            self.assertIsNone(b.run(["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", remote_ref]))
            for branch, want in (("claude/h/2026-12-03-elsewhere", None), ("claude/h/2026-12-03-gone", "some branch briefs unread"),
                                 ("claude/h/../x", "some branch briefs unread")):
                with self.subTest(branch=branch):
                    src = type("S", (), {"states": {}, "fetch_entries": True, "git": lambda self, root, *a: b.run(["git", "-C", root, *a])})()
                    s.Sources.entry_brief(src, str(repo), branch)
                    self.assertEqual(src.states.get("branches"), want)
            self.assertTrue(b.run(["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", remote_ref]))
            # once cached locally, a non-fetching read still sees it without touching origin
            cached = type("S", (), {"states": {}, "fetch_entries": False, "git": lambda self, root, *a: b.run(["git", "-C", root, *a])})()
            s.Sources.entry_brief(cached, str(repo), "claude/h/2026-12-03-elsewhere")
            self.assertIsNone(cached.states.get("branches"))

    def test_at_sea_fetches_an_origin_only_branch_entry_only_in_the_starter_pass(self):
        cfg = self.root / "bcfg"
        cfg.write_text("[user]\nname = T\nemail = test\n[init]\ndefaultBranch = main\n")
        env = dict(os.environ, GIT_CONFIG_GLOBAL=str(cfg), GIT_CONFIG_SYSTEM=os.devnull)
        origin = self.root / "origin.git"
        elsewhere = self.root / "elsewhere"
        branch = "claude/other/2026-12-03-remote-work"
        remote_ref = "refs/remotes/origin/" + branch
        self.doc.write_text(fixtures.DOC.replace("The CI lane", "The route step"))
        for args in (["init", "-q", "--bare", str(origin)], ["init", "-q", "-b", "main", str(self.repo)],
                     ["-C", str(self.repo), "add", "."], ["-C", str(self.repo), "commit", "-qm", "base"],
                     ["-C", str(self.repo), "remote", "add", "origin", str(origin)],
                     ["-C", str(self.repo), "push", "-q", "origin", "main"],
                     ["clone", "-q", str(origin), str(elsewhere)],
                     ["-C", str(elsewhere), "checkout", "-qb", branch]):
            subprocess.run(["git", *args], env=env, check=True)
        brief = elsewhere / "docs/handoff/2026-12-03-remote-work.md"
        brief.parent.mkdir(parents=True)
        brief.write_text("Remote seed\nBacklog: demo:docs/route.md#S2\n")
        for args in (["-C", str(elsewhere), "add", "."], ["-C", str(elsewhere), "commit", "-qm", "seed"],
                     ["-C", str(elsewhere), "push", "-q", "origin", branch]):
            subprocess.run(["git", *args], env=env, check=True)
        self.assertIsNone(b.run(["git", "-C", str(self.repo), "rev-parse", "--verify", "--quiet", "refs/heads/" + branch]))
        self.assertIsNone(b.run(["git", "-C", str(self.repo), "rev-parse", "--verify", "--quiet", remote_ref]))
        self.c.weekly_host = lambda job: ("run", "", [])
        (self.c.CONFIG / "state/helm").mkdir(parents=True, exist_ok=True)
        (self.c.CONFIG / "state/helm/backlog-course.json").write_text(json.dumps({
            "version": 1, "numbers": {}, "next_id": 1,
            "words": {"demo:docs/route.md#S2": {"word": "approve", "at": 1, "sha": "abc"}},
            "asked": {}, "cards": []}))
        (self.c.CONFIG / "helm").mkdir(parents=True, exist_ok=True)
        (self.c.CONFIG / "helm/backlog-arm").write_text("on")
        entries = [{"repo": "demo", "state": "queued", "topic": "remote-work", "branch": branch}]
        def peer(name, args, **kw):
            if name == "dispatch-queue" and args[:1] == ["list"]:
                return {"entries": entries}
            if name == "dispatch-queue" and args[:1] == ["start-floor"]:
                return "normal"
            if name == "pickup":
                return ""
            return None
        with patch.dict(os.environ, {"PLAN_NO_GH": "1", "PLAN_NO_WHARF": "", "GIT_CONFIG_GLOBAL": str(cfg),
                                     "GIT_CONFIG_SYSTEM": os.devnull}), \
                patch.object(b.helmlib, "_common", return_value=self.c), \
                patch.object(s.Sources, "gh_prs", return_value=[]), \
                patch.object(s, "load_peer", side_effect={"keel": self.keel, "todo-md": self.todo_md}.get), \
                patch.object(b, "load_peer", side_effect={"keel": self.keel, "todo-md": self.todo_md}.get), \
                patch.object(s, "peer_read", side_effect=peer), patch.object(b, "peer_read", side_effect=peer):
            # plain preview and Sources(fetch_entries=False) leave origin untouched and mark branches unread
            r = s.Sources(self.c, self.fence)
            items = r.collect()
            self.assertEqual(r.states["branches"], "some branch briefs unread")
            self.assertEqual(r.sea, set())
            self.assertFalse(next(i for i in items if i["key"] == "demo:docs/route.md#S2")["at_sea"])
            self.assertIsNone(b.run(["git", "-C", str(self.repo), "rev-parse", "--verify", "--quiet", remote_ref]))
            preview = b.build()
            self.assertEqual(preview["sources"]["branches"], "some branch briefs unread")
            self.assertIsNone(b.run(["git", "-C", str(self.repo), "rev-parse", "--verify", "--quiet", remote_ref]))
            # starter --dry-run leaves origin untouched and holds on unread branches
            dry_args = argparse.Namespace(action="start", key=None, repo=None, scope=None, course_repo=None, limit=None,
                                          json=True, dry_run=True)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                st.run_pass(dry_args, Reads(queue=entries), now=time.time())
            dry_rec = json.loads(out.getvalue())
            self.assertIn("what is at sea did not read (branches)", dry_rec["items"][0]["why"])
            self.assertIsNone(b.run(["git", "-C", str(self.repo), "rev-parse", "--verify", "--quiet", remote_ref]))
            # starter non-dry pass fetches the entry branch, reads its Backlog: brief, and sees S2 at sea
            live_args = argparse.Namespace(**dict(vars(dry_args), dry_run=False))
            out = io.StringIO()
            with contextlib.redirect_stdout(out), patch.object(st, "start") as started:
                st.run_pass(live_args, Reads(queue=entries), now=time.time())
            started.assert_not_called()
            self.assertTrue(b.run(["git", "-C", str(self.repo), "rev-parse", "--verify", "--quiet", remote_ref]))
            snap = json.loads((self.c.CONFIG / "state/helm/backlog-pass.json").read_text())["doc"]
            self.assertEqual(snap["sources"]["branches"], "ok")
            s2 = next(i for i in snap["items"] if i["key"] == "demo:docs/route.md#S2")
            self.assertEqual((s2["group"], s2["at_sea"]), ("at_sea", True))
            # direct Sources(..., fetch_entries=True) from a clean ref state also fetches and marks at_sea
            subprocess.run(["git", "-C", str(self.repo), "update-ref", "-d", remote_ref], env=env, check=True)
            self.assertIsNone(b.run(["git", "-C", str(self.repo), "rev-parse", "--verify", "--quiet", remote_ref]))
            r = s.Sources(self.c, self.fence, fetch_entries=True)
            items = r.collect()
            self.assertEqual(r.states["branches"], "ok")
            self.assertEqual(r.sea, {"demo:docs/route.md#S2"})
            self.assertTrue(next(i for i in items if i["key"] == "demo:docs/route.md#S2")["at_sea"])
            self.assertTrue(b.run(["git", "-C", str(self.repo), "rev-parse", "--verify", "--quiet", remote_ref]))
            # a claimed or waiting entry is live in dispatch-queue's sense: its origin-only branch reads at sea too
            for live in ("transferring", "claimed", "waiting"):
                with self.subTest(live):
                    subprocess.run(["git", "-C", str(self.repo), "update-ref", "-d", remote_ref], env=env, check=True)
                    entries[0]["state"] = live
                    r = s.Sources(self.c, self.fence, fetch_entries=True)
                    r.collect()
                    self.assertEqual(r.sea, {"demo:docs/route.md#S2"})
            # build()'s bar blocks an item before rank(), with its why on the item: S2 sails once nothing is at sea
            subprocess.run(["git", "-C", str(self.repo), "update-ref", "-d", remote_ref], env=env, check=True)
            entries[0]["state"] = "ended"
            key = "demo:docs/route.md#S2"
            keep = {}
            b.build(keep=keep)
            self.assertEqual(next(i for i in keep["raw"]["items"] if i["key"] == key)["group"], "sailing")
            keep = {}
            b.build(keep=keep, bar=lambda i, root, lanes: "never startable" if i["key"] == key else None)
            item = next(i for i in keep["raw"]["items"] if i["key"] == key)
            self.assertEqual((item["group"], item["blocked_why"]), ("blocked", "never startable"))

    def test_a_barred_item_that_owes_a_word_is_blocked_and_never_asked(self):
        # rank() routes an item owing a word to "word" before "blocked": a barred one must not reach the page's asks
        import backlog_course as c
        now = time.time()

        def item(key, **kw):
            i = b.item("demo", "todo", key, "T " + key, class_sails=False, word_why="TODO item: two sorts owed")
            i.update(est={"cost_list": 10.0, "ci_minutes": 0}, **kw)
            return i

        limits = {k: str(v) for k, v in b.LIMITS.items()}
        items = [item("demo:TODO.md[barred]", blocked=True, blocked_why="its brief passes pickup's cap", barred=True),
                 item("demo:TODO.md[clean]")]
        b.rank(items, limits)
        state = {"numbers": {}, "next_id": 1, "asked": {}, "cards": [],
                 "words": {"demo:TODO.md[barred]": {"word": "approve", "at": now - 8 * 86400}}}
        doc = {"items": items, "limits": limits, "counts": {g: 0 for g in b.GROUPS}, "counts_real": {g: 0 for g in b.GROUPS},
               "budgets": {"attention": {}}, "course": {}}
        c.apply(doc, state, now)
        groups = {i["key"]: i["group"] for i in doc["items"]}
        self.assertEqual(groups, {"demo:TODO.md[barred]": "blocked", "demo:TODO.md[clean]": "word"})
        self.assertEqual([i["key"] for i, _a in c.choose(doc, state, now)], ["demo:TODO.md[clean]"])
        self.assertNotIn("demo:TODO.md[barred]", state["asked"])
        # nor once a kill's 90-day cooldown has ended
        state = {"numbers": {}, "next_id": 1, "asked": {}, "cards": [],
                 "words": {"demo:TODO.md[barred]": {"word": "kill", "at": now - 100 * 86400}}}
        c.apply(doc, state, now)
        self.assertEqual(next(i for i in doc["items"] if i["key"] == "demo:TODO.md[barred]")["group"], "blocked")
        self.assertNotIn("demo:TODO.md[barred]", [i["key"] for i, _a in c.choose(doc, state, now)])
        self.assertNotIn("barred", b.ITEM_FIELDS)   # the mark stays off the public doc

    def test_a_branch_dependency_with_no_local_ref_asks_origin(self):
        self.doc.write_text(fixtures.DOC.replace("after: S1, D1", "after: `claude/h/2026-01-01-base` landed"))
        merged = json.dumps([{"headRefOid": "a" * 40, "mergedAt": "2026-01-02T00:00:00Z"}])
        for remote, blocked in (("b" * 40 + "\trefs/heads/claude/h/2026-01-01-base\n", True),
                                ("a" * 40 + "\trefs/heads/claude/h/2026-01-01-base\n", False),
                                ("", False), (None, True)):
            def run(args, cwd=None):
                if args[0] == "gh":
                    return merged
                if "ls-remote" in args:
                    return remote
                return None
            with self.subTest(remote=remote), patch.dict(os.environ, {"PLAN_NO_GH": ""}):
                r = self.reader()
                r.steps("demo", self.repo)
                with patch.object(s, "run", side_effect=run):
                    i = r.items[0]
                    r.dependencies(i)
                self.assertEqual(i["blocked"], blocked)


class Install(unittest.TestCase):
    def test_the_hourly_job_runs_the_pass_at_minute_25(self):
        with tempfile.TemporaryDirectory(prefix="backlog-plist-") as d:
            p = subprocess.run(["sh", str(HELM / "install.sh"), "--plist-backlog"], capture_output=True,
                               env=dict(os.environ, HELM_LAUNCH_DIR=d, HELM_BACKLOG_LABEL="test.backlog"), timeout=60)
            self.assertEqual(p.returncode, 0, p.stderr)
            pl = plistlib.loads(p.stdout)
        self.assertEqual(pl["Label"], "test.backlog")
        self.assertEqual(pl["ProgramArguments"][-2:], ["backlog", "start"])
        self.assertTrue(pl["ProgramArguments"][1].endswith("libexec/helm"))
        self.assertEqual(pl["StartCalendarInterval"], {"Minute": 25})
        self.assertNotIn("StartInterval", pl)
        self.assertFalse(pl["RunAtLoad"])


if __name__ == "__main__":
    unittest.main()
