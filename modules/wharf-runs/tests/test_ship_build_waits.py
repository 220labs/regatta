"""Foreign builds keep their own waits even when their returns share a local branch.

Exercise plan, queue_far and refresh_after with discovery/publication stand-ins;
all environment and paths belong to this fixture, with no remote or live queue.
"""
from contextlib import ExitStack, redirect_stdout
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


sys.dont_write_bytecode = True
BIN = Path(__file__).resolve().parents[1] / "bin"
SHARED = "claude/h/shared"
BUILD = "claude/h/build"
REL = "docs/course.md"


class ShipBuildWaits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch.cleanup)
        root = Path(scratch.name).resolve()
        cls.top, cls.foreign = root / "projects/docrepo", root / "projects/buildrepo"
        for path in (cls.top, cls.foreign, root / "config"):
            path.mkdir(parents=True)
        drop = ("GIT_", "REGATTA_", "DISPATCH_", "CLAUDE", "AUTOFINISH", "SKIPPER", "WEEKLY_RUN", "LANDED_")
        env = {k: v for k, v in os.environ.items() if not k.startswith(drop)}
        env.update(HOME=str(root), REGATTA_CONFIG=str(root / "config"),
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", PYTHONDONTWRITEBYTECODE="1")
        scoped = patch.dict(os.environ, env, clear=True)
        scoped.start()
        cls.addClassCleanup(scoped.stop)
        sys.path.insert(0, str(BIN))
        cls.addClassCleanup(sys.path.remove, str(BIN))
        import shipqueue
        cls.q = shipqueue

    @staticmethod
    def step(sid, after=(), foreign=False, finished=False):
        return dict(id=sid, n=int(sid[1:]), what=sid, kind="session", who="foreign" if foreign else "local",
                    after=list(after), status="done" if finished else "not started", status_text="")

    def planned(self, local="put", build="seed", external=False, done=False, course=None, skip=(), fit=()):
        """The plan of a course; COURSE is another one: (steps, {step: its return}, {step: its build}). FIT: the steps the
        size rule, or the note's, holds: judged once a step's own waits are known."""
        q, step, builds = self.q, self.step, {"S2": BUILD}
        steps = [step("S1", ["S0"] if external else (), finished=done),
                 step("S2", ["S3"] if external else ["S1"], foreign=True)]
        branches = {"S1": SHARED, "S2": SHARED}
        if external:
            # New seeds get their actual names only in cmd_queue, after resolve_waits.
            steps = [step("S0"), *steps, step("S3")]
        if course:
            steps, branches, builds = course
        values = dict(
            git=lambda *a, **k: subprocess.CompletedProcess(a, 0, "# course\n" if a[1] == "show" else "abc123\n", ""),
            keel_parse=lambda *a: {"steps": steps, "items": []},
            read_picks=lambda *a: (q.empty_picks(), "", ""), host_word=lambda *a: "h",
            branch_refs=lambda *a: {SHARED: (1, "ref")}, typed_pins=lambda *a: set(),
            briefs_naming=lambda *a, **k: {}, queue_entries=lambda *a: [],
            projects_of=lambda who: ["buildrepo"] if who == "foreign" else [], tier_of=lambda *a: "worker",
            discover=lambda repo, s, *a: (branches.get(s["id"]), branches.get(s["id"])),
            branch_state=lambda *a, **k: (local, ""),
            tip_built=lambda repo, b, found: "buildrepo:" + builds[found[1]] if found[1] in builds else "",
            far_side=lambda *a: (self.foreign, [], ""), find_build=lambda root, word, *a: (build, builds[word[2]], ""),
            unattended=lambda: False, tips_of=lambda *a: ("new", "old"),
            briefs_at=lambda *a: [], _intent_briefs=lambda *a, **k: [], far_fit=lambda *a: lambda row: q.hold(row, "too small") if row["id"] in fit and row["state"] == "put" else None,
            picks_conflicts=lambda *a, **k: [], ship_sizes=lambda *a: ([], ""))
        with ExitStack() as stack:
            for name, value in values.items():
                stack.enter_context(patch.object(q, name, value))
            stack.enter_context(patch.object(q.landed, "main_name", return_value="main"))
            stack.enter_context(patch.object(q.shipforeign, "elsewhere", side_effect=lambda repo, named: named))
            return q.plan(self.top, REL, BIN / "dispatch", fetch=False, skip=skip)

    def queue(self, head, rows, ships=None):
        """(puts, refreshed briefs) of a run; SHIPS is {build: the step its brief's Ship: line names}."""
        q, puts, briefs, ships = self.q, [], [], ships or {BUILD: "S2"}
        for row in rows:
            if not row.get("project"):
                row["fresh"] = True   # local seed publication is outside this regression
        def seed(top, head, row, *a):
            self.assertEqual(top, self.top)
            row.update(branch="claude/h/new-" + row["id"], state="put", fresh=True)
            return True
        def brief(top, branch):
            if top == self.top:
                return ""   # a return's brief is another regression's
            return "Ship: docrepo:%s %s\nAfter: docrepo:claude/h/stale\n" % (REL, ships[branch])
        def publish(argv, **kw):
            self.assertEqual(argv[1], "brief")
            self.assertIn(argv[2], ships)
            briefs.append(kw["input"])
            return subprocess.CompletedProcess(argv, 0, "", "")
        def put(top, row, *a, **kw):
            puts.append((top, row["id"], list(row["waits"])))
            row["state"] = "queued"
        args = SimpleNamespace(clear_picks=False, step=[], skip=[], only=None, size_why=None, json=False,
                               dry_run=False, dispatch=str(BIN / "dispatch"), pickup=str(BIN / "pickup"),
                               no_fetch=True, doc=REL, repo=str(self.top))
        with ExitStack() as stack, redirect_stdout(io.StringIO()):
            for name, value in dict(_resolve_doc=lambda a: (self.top, REL), plan=lambda *a, **k: (head, rows),
                                    size_gate=lambda *a: None, _seed_row=seed, _branch_brief=brief,
                                    ensure_pushed=lambda *a: True, put_row=put).items():
                stack.enter_context(patch.object(q, name, value))
            stack.enter_context(patch.object(q.subprocess, "run", side_effect=publish))
            self.assertEqual(q.cmd_queue(args), 0)
        return puts, briefs

    def test_shared_return_cycle_is_held_by_the_actual_plan(self):
        head, rows = self.planned()
        local, foreign = rows
        self.assertTrue(foreign.get("back_queued"))   # the reachable paired(seed, queued) road
        self.assertEqual(foreign.get("build_waits"), [("S1", SHARED)])
        self.assertEqual([r["state"] for r in rows], ["held", "held"])
        self.assertEqual([r["branch"] for r in rows], [SHARED, SHARED])
        self.assertIn("cycle", foreign["why"])
        self.assertEqual(self.queue(head, rows), ([], []))

    def test_cycle_does_not_cancel_an_already_queued_return(self):
        head, rows = self.planned(local="queued")
        self.assertEqual([r["state"] for r in rows], ["queued", "held"])
        self.assertEqual(rows[1].get("build_waits"), [("S1", SHARED)])
        self.assertEqual(self.queue(head, rows), ([], []))

    def test_existing_moving_build_does_not_gain_a_new_cycle(self):
        _, rows = self.planned(build="moving")
        self.assertEqual([r["state"] for r in rows], ["put", "queued"])
        self.assertEqual([r["waits"] for r in rows], [[], []])

    def test_landed_local_predecessor_leaves_no_build_wait_or_cycle(self):
        _, rows = self.planned(done=True)
        self.assertEqual([r["state"] for r in rows], ["done", "put"])
        self.assertEqual(rows[1].get("build_waits"), [])

    def test_separate_build_refresh_and_put_keep_only_its_own_prerequisites(self):
        head, rows = self.planned(external=True)
        foreign = rows[2]
        self.assertEqual([i for i, _ in foreign["waits"]], ["S0", "S3"])
        self.assertEqual([i for i, _ in foreign.get("build_waits", [])], ["S3"])
        preview = self.q.show(head, rows, True)
        build_waits = next(line for line in preview.splitlines() if "the build waits on:" in line)
        self.assertIn("docrepo:%s (S3)" % rows[3]["branch"], build_waits)
        self.assertNotIn("(S0)", build_waits)
        puts, briefs = self.queue(head, rows)
        build_puts = [waits for top, sid, waits in puts if top == self.foreign and sid == "S2 build"]
        self.assertEqual(build_puts, [[("S3", "docrepo:claude/h/new-S3")]])
        self.assertEqual(briefs, ["Ship: docrepo:%s S2\nAfter: docrepo:claude/h/new-S3\n" % REL])

    def build_puts(self, puts):
        return [(sid, sorted(i for i, _ in waits)) for top, sid, waits in puts if top == self.foreign]

    def assert_shared(self, steps, want, returns=None):
        """Every put of the one build S1 and S2 share, the first above all, and its refreshed brief wait on WANT."""
        returns = returns or {"S1": SHARED, "S2": SHARED}
        head, rows = self.planned(course=(steps, returns, {"S1": BUILD, "S2": BUILD}))
        self.assertEqual({r["id"]: r["state"] for r in rows if r["id"] in returns}, {"S1": "put", "S2": "put"})
        puts, briefs = self.queue(head, rows, {BUILD: "S1"})
        self.assertEqual(self.build_puts(puts), [("S1 build", want), ("S2 build", want)])
        names = ["docrepo:claude/h/new-" + i for i in want]   # as seeded: a put before its predecessor's seed has a planned one
        for top, _, waits in puts:
            if top == self.foreign:
                self.assertEqual(sorted(b for _, b in waits), names)
        self.assertEqual(briefs, ["Ship: docrepo:%s S1\nAfter: %s\n" % (REL, ", ".join(names))])

    def test_one_build_of_two_steps_first_goes_with_both_steps_prerequisites(self):
        self.assert_shared([self.step("S0"), self.step("S1", ["S0"], True), self.step("S2", ["S3"], True),
                            self.step("S3")], ["S0", "S3"])

    def test_one_build_whose_first_step_waits_on_nothing_waits_for_the_second(self):
        self.assert_shared([self.step("S1", (), True), self.step("S2", ["S3"], True), self.step("S3")], ["S3"])

    def test_one_build_with_two_returns_waits_for_both_steps(self):
        self.assert_shared([self.step("S1", (), True), self.step("S2", ["S3"], True), self.step("S3")], ["S3"],
                           {"S1": SHARED, "S2": "claude/h/second"})

    def test_a_step_after_another_of_its_own_build_is_no_cycle(self):
        for second in (SHARED, "claude/h/second"):
            with self.subTest(second=second):
                self.assert_shared([self.step("S0"), self.step("S1", ["S0"], True), self.step("S2", ["S1"], True)],
                                   ["S0"], {"S1": SHARED, "S2": second})

    def test_two_builds_with_one_return_keep_their_own_waits(self):
        other = "claude/h/other"
        head, rows = self.planned(course=(
            [self.step("S0"), self.step("S1", ["S0"], True), self.step("S2", ["S3"], True), self.step("S3")],
            {"S1": SHARED, "S2": SHARED}, {"S1": BUILD, "S2": other}))
        puts, briefs = self.queue(head, rows, {BUILD: "S1", other: "S2"})
        self.assertEqual(self.build_puts(puts), [("S1 build", ["S0"]), ("S2 build", ["S3"])])
        self.assertEqual(briefs, ["Ship: docrepo:%s %s\nAfter: docrepo:claude/h/new-%s\n" % (REL, sid, dep)
                                  for sid, dep in (("S1", "S0"), ("S2", "S3"))])

    def test_what_holds_one_step_of_a_build_with_two_returns_holds_the_build(self):
        returns = {"S1": SHARED, "S2": "claude/h/second"}
        for after, skip, more in ((["D1"], (), []),                                 # unanswered
                                  (["S3"], ["S3"], [self.step("S3")]),              # a held predecessor
                                  ([], ["S2"], []),                                 # the step itself
                                  (["S3"], (), [self.step("S3", ["S1"])])):         # S1's own dependent: a cycle
            with self.subTest(after=after, skip=skip):
                head, rows = self.planned(skip=skip, course=(
                    [self.step("S1", (), True), self.step("S2", after, True), *more], returns, {"S1": BUILD, "S2": BUILD}))
                self.assertEqual([r["state"] for r in rows], ["held"] * len(rows))
                self.assertEqual(self.queue(head, rows), ([], []))

    def test_a_step_held_once_its_build_was_judged_holds_the_build_and_what_waits_on_it(self):
        steps = [self.step("S1", (), True), self.step("S2", (), True), self.step("S3", ["S1"]), self.step("S4", ["S3"])]
        head, rows = self.planned(fit=("S2",), course=(
            steps, {"S1": SHARED, "S2": "claude/h/second"}, {"S1": BUILD, "S2": BUILD}))
        self.assertEqual({r["id"]: (r["state"], r["why"]) for r in rows}, {
            "S1": ("held", "its build is S2's too, held: too small"), "S2": ("held", "too small"),
            "S3": ("held", "waits on S1, held"), "S4": ("held", "waits on S3, held")})
        self.assertEqual(self.queue(head, rows), ([], []))

    def test_either_step_held_holds_the_build_of_a_return_already_queued(self):
        for held in ("S1", "S2"):
            for how in ("fit", "skip"):
                with self.subTest(held=held, how=how):
                    head, rows = self.planned(local="queued", **{how: (held,)}, course=(
                        [self.step("S1", (), True), self.step("S2", (), True)],
                        {"S1": SHARED, "S2": SHARED}, {"S1": BUILD, "S2": BUILD}))
                    self.assertEqual([r.get("back_queued") for r in rows], [True, True])
                    self.assertEqual([r["state"] for r in rows], ["held", "held"])
                    self.assertEqual(self.queue(head, rows), ([], []))


if __name__ == "__main__":
    unittest.main()
