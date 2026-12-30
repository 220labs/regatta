"""One arm of the weekly council (council-pass-redo S5, lib/scope_arm.py), run by scope-wall.sh. Real processes and the
owner's real record. The doubled cases run anywhere: the worker is the real one, with council's two runners and the gates
stood in for (`DOUBLE`). Roads goes through the real gates, runners, harness and seatbelt, with stand-in CLIs: a Mac alone."""
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import scope_wall_cases as wall

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
import scope_arm as sa  # noqa: E402
import scope_council as sc  # noqa: E402
import scope_owner as so  # noqa: E402
import scope_packet as sp  # noqa: E402

council, fence, T = wall.council, wall.fence, wall.T
PAPER = "".join("## %s\n\nnone\n\n" % h for h in sa.HEADINGS)
MODEL = {"agy": "gemini-4-neon-xhigh", "codex": "gpt-6-codex"}
# the worker with both runners replaced: $STUB_SH runs as a process of council's own kind in the copy, $STUB_SAYS is its answer
DOUBLE = """
import json, os, subprocess, sys
sys.path.insert(0, %r)
import scope_arm as sa
council, load = sa.common.load_source("council", str(sa.common.tool("council"))), sa.common.load_source
sa.common.load_source = lambda n, p: council if n == "council" else load(n, p)
sa.gates = lambda *a: None
say = council.say
council.say = lambda *a: (sa.time.sleep(.3), say(*a))   # a stop takes its time to be said
def run(rec, row, prompt, d, box, turn, *a, **k):
    p = subprocess.Popen(["/bin/sh", "-c", os.environ["STUB_SH"]], cwd=box + "/copy", start_new_session=True)
    try:
        if council.live(p):
            council.kill_group(p)
            return dict(rec, state="failed", why=council.stop_why())
        p.wait()
        if os.environ["STUB_LATE"]:
            sa.time.monotonic = lambda: 1e12   # past any deadline
    finally:
        council.gone(p)
    return dict(rec, state=os.environ["STUB_STATE"], why=None, text=json.loads(os.environ["STUB_SAYS"]), turn=turn, wall=os.environ["STUB_WALL"] or None)
council.run_agy = run
council.run_codex = lambda rec, row, prompt, d, box, turn, *a, **k: run(rec, row, prompt["copy"], d, box, turn)
sys.exit(sa.main(sys.argv[1]))
""" % str(LIB)


class Case(unittest.TestCase):
    def setUp(self):
        self.top = Path(tempfile.mkdtemp(prefix="arm-", dir=str(T)))
        self.s = wall.Scratch(self.top)
        # under the system's temp folder, not the suite's: a CI runner keeps that one in its login's home, which the owner refuses
        runs = os.path.realpath(tempfile.mkdtemp(prefix="aurora-arm-", dir=os.path.realpath("/tmp")))
        self.addCleanup(shutil.rmtree, runs, ignore_errors=True)
        self.claim = so.claim("alpha", self.s.anchor, "2026-12-23", state=self.top / "state", scratch_parent=runs)
        self.addCleanup(self.claim.close)
        self.root = Path(sa.open_root(council, self.claim))
        opening = b'{"scope": "alpha"}\n'
        sp.write(str(self.top / "packet"), {"index.json": opening})
        self.packet = {"dir": str(self.top / "packet"), "files": {"index.json": sp.sha(opening)}, "commit": self.s.head,
                       "roster": {"anchor": str(self.s.anchor), "sources": [str(self.s.anchor)]}}

    def arm(self, harness="agy", slot=1, left=300, argv=None, cancelled=lambda: False, user=None, wall=None, **env):
        row = {"provider": {"agy": "antigravity"}.get(harness, harness), "model": MODEL[harness], "effort": None}
        entry = {"slot": slot, "harness": harness, "row": row, "user": user, "wall": wall,
                 "arm": {"effective": {"model": MODEL[harness], "effort": None, "account": "acct-one"}}}
        env = dict({"STUB_STATE": "ok", "STUB_LATE": "", "STUB_WALL": "", "STUB_SH": ":", "STUB_SAYS": json.dumps(PAPER)}, **env)
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        a = sa.Arm(council, self.claim, self.packet, entry, time.monotonic() + left, cancelled, argv or [sys.executable, "-c", DOUBLE])
        self.addCleanup(a.kill)
        return a

    def ran(self, a, bound=90):
        a.start()
        until = time.monotonic() + bound
        while a.pump(.2):
            self.assertLess(time.monotonic(), until, "the arm did not end")
        return a.settle()

    def child(self, a):
        """Started, and its child's group told: that group."""
        a.start()
        while len(a.groups) < 2:
            self.assertTrue(a.pump(.2))
        return list(a.groups)[1]

    def gone(self, a):
        self.assertEqual([g for g in a.groups if sc.group_alive(g, council.group_left)], [])

    def worker(self, slot=1):
        return self.claim.record["workers"][str(slot)]

    def no_paper(self, got, why, state="failed"):
        self.assertEqual((got["state"], got["paper"], got["sha"]), (state, None, None), got)
        self.assertRegex(got["why"], why)
        self.assertFalse((self.root / "arms/1/box").exists())
        self.assertIn(self.worker()["state"], ("failed", "stopped"))


class Doubled(Case):
    def test_each_double_answers_and_only_its_answer_is_the_paper(self):
        before = self.s.state(self.s.run, self.top / "state")
        forge = "echo forged > ../paper.md; echo forged > paper.md; mkdir ../out; echo '{}' > ../result.json; echo x >> note.md; rm tool.sh"
        for slot, harness in enumerate(wall.ROADS, 1):
            with self.subTest(harness=harness):
                got = self.ran(self.arm(harness, slot, STUB_SH=forge))
                self.assertEqual(got["state"], "ok", got)
                paper, w = Path(got["paper"]), self.worker(slot)
                self.assertEqual((paper.read_text(), stat.S_IMODE(paper.stat().st_mode)), (PAPER, 0o600))
                self.assertEqual(sorted(p.name for p in paper.parent.iterdir()), sorted(
                    ["job.json", "paper.md", "result.json", "worker.log"] + ["prompt.md"] * (harness == "agy")))
                self.assertEqual((w["state"], w["pid"], w["outcome"]["sha"]), ("done", w["pgid"], got["sha"]))
                self.assertEqual(len(w["detached_groups"]), 1)
        self.assertEqual(self.s.state(self.s.run, self.top / "state"), before)

    def test_an_answer_that_is_no_paper(self):
        key = "sk-" + "ant-oat01-STANDINSTANDINSTANDIN"
        for slot, (say, why) in enumerate(((" \n", "blank"), (PAPER.replace("## Dream", "Dream"), "incomplete: nothing under a heading Dream"),
                                           (PAPER.replace("## Dream\n\nnone", "## Dream\n\n---"), "nothing under a heading Dream"),
                                           (PAPER.replace("## Dream\n\nnone", "## Dream\n\n___"), "nothing under a heading Dream"),
                                           (PAPER.replace("## Findings\n\nnone", "## Findings (cap 5)\n"), "nothing under a heading Findings"),
                                           (PAPER + key, "credential"), (PAPER + "x" * sa.PAPER, "past")), 1):
            with self.subTest(why=why):
                self.assertRegex(sa.paper_why(fence, say), why)
        self.assertRegex(sa.paper_why(fence, "".join("## %s\n" % h for h in sa.HEADINGS)), "nothing under a heading Reconciled, .*Unread")
        for inline in ("## Dream: none", "## Dream (0): none", "## Dream \u2014 none", "## Dream (none)", "## Dream none", "## Dream (nothing to report)"):
            self.assertIsNone(sa.paper_why(fence, PAPER.replace("## Dream\n\nnone", inline)))
        for head in ("**%s**", "`%s`", "_%s_", "1) %s", "1. **%s**", "**1. %s**"):
            self.assertIsNone(sa.paper_why(fence, "".join("## %s\n\nnone\n\n" % (head % h) for h in sa.HEADINGS)), head)
            self.assertRegex(sa.paper_why(fence, "".join("## %s\n\n" % (head % h) for h in sa.HEADINGS)), "nothing under", head)
        self.assertIsNone(sa.paper_why(fence, PAPER.replace("## ", " ## ")))
        began = time.process_time()
        self.assertRegex(sa.paper_why(fence, "## " + "*" * 100000), "nothing under")
        self.assertLess(time.process_time() - began, 20)   # some 0.1 s; a pattern that takes the square of the run, many minutes
        self.assertRegex(sa.paper_why(fence, PAPER.replace("## Dream", "## Dreams")), "heading Dream$")
        self.no_paper(self.ran(self.arm(STUB_SAYS='" "')), "blank")

    def test_a_section_may_open_with_a_sub_heading_named_like_another(self):
        for under, sub in (("Findings", "### 1. Upstream retries hide a failure"), ("Findings", "### Dream memos go stale"), ("Dream", "### Upstream the fix")):
            with self.subTest(sub=sub):
                full = PAPER.replace("## %s\n\n" % under, "## %s\n\n%s\n\n" % (under, sub))
                for text in (full, full.replace("## ", "# "), full.replace("## ", "### ").replace("####", "#####")):
                    self.assertIsNone(sa.paper_why(fence, text))
        nested = PAPER.replace("## Upstream\n\nnone\n\n", "").replace("## Dream\n\n", "## Dream\n\n### Upstream the fix\n\n")
        self.assertRegex(sa.paper_why(fence, nested), "heading Upstream$")

    def test_an_arm_that_ran_out_of_time_costs_itself_alone(self):
        for slot, (env, why) in enumerate((({"STUB_STATE": "timeout"}, "."), ({"STUB_LATE": "1"}, "past the deadline")), 1):
            with self.subTest(env=env):
                got = self.ran(self.arm(slot=slot, **env))
                self.assertEqual((got["state"], got["paper"], self.worker(slot)["state"]), (env.get("STUB_STATE", "failed"), None, "failed"))
                self.assertRegex(str(got["why"]), why)

    def test_a_copy_that_fails_and_a_wall_that_was_not_asked_for(self):
        self.packet["commit"] = "f" * 40
        got = self.ran(self.arm())
        self.no_paper(got, ".", got["state"])
        self.assertIn(got["state"], ("failed", "refused"))
        self.assertEqual(self.worker()["detached_groups"], [])
        self.packet["commit"] = self.s.head
        self.assertRegex(self.ran(self.arm("codex", 2, STUB_WALL="vendor"))["why"], "vendor wall was not proved")

    def test_a_credential_file_is_left_out_of_the_copy(self):
        (self.s.anchor / "leak.txt").write_text("sk-" + "ant-oat01-STANDINSTANDINSTANDIN\n")
        (self.s.anchor / "wide.txt").write_bytes(("sk-" + "ant-oat01-STANDINSTANDINSTANDIN\n").encode("utf-16"))
        (self.s.anchor / "mixed.log").write_bytes("a line\n".encode("utf-16") + ("sk-" + "ant-oat01-STANDINSTANDINSTANDIN\n").encode())
        (self.s.anchor / "deploy.ppk").write_text("PuTTY-User-Key-" + "File-2: ssh-rsa\n")
        (self.s.anchor / "plain.txt").write_bytes("a note\n".encode("utf-16"))
        wall.git(self.s.anchor, "add", "leak.txt", "wide.txt", "mixed.log", "deploy.ppk", "plain.txt")
        wall.git(self.s.anchor, "commit", "-qm", "two")
        self.packet["commit"] = wall.git(self.s.anchor, "rev-parse", "HEAD").strip()
        got = self.ran(self.arm(STUB_SH="[ \"$REGATTA_UNATTENDED\" = aurora-council ] && [ ! -e leak.txt ] && [ ! -e wide.txt ] && [ ! -e mixed.log ] && [ ! -e deploy.ppk ] && [ -e plain.txt ] && [ -e note.md ] && [ -e ../packet/index.json ] || kill -9 $PPID"))
        self.assertEqual(got["state"], "ok", got)
        self.assertLessEqual({"leak.txt", "wide.txt", "mixed.log", "deploy.ppk"}, set(got["record"]["stripped"]))

    def test_codex_never_gets_past_half_an_hour(self):
        for slot, (harness, low, high) in enumerate((("codex", 1800, 1800), ("agy", 10600, 10740)), 1):   # WEEKLY_CAP=10800
            with self.subTest(harness=harness):
                turn = self.ran(self.arm(harness, slot, left=10800))["record"]["turn"]
                self.assertTrue(low <= turn <= high, turn)

    def test_refused_before_anything_is_made(self):
        for kw, why in (({"user": "other"}, "macOS user other"), ({"wall": "vendor"}, "wall was not proved"), ({"left": -1}, "no time left"),
                        ({"cancelled": lambda: True}, "stopped before")):
            with self.subTest(why=why), self.assertRaisesRegex(sa.Refused, why):
                self.arm("codex", **kw).start()
        self.assertFalse((self.root / "arms").exists())
        self.assertEqual(self.claim.record["workers"], {})

    def test_cancelled_between_its_registration_and_its_release(self):
        a = self.arm(cancelled=lambda: bool(self.claim.record["workers"].get("1", {}).get("pid")))
        with self.assertRaisesRegex(sa.Refused, "stopped before it started"):
            a.start()
        self.assertEqual((self.worker()["state"], self.worker()["pid"]), ("stopped", a.proc.pid))
        self.assertIsNotNone(a.proc.poll())
        self.assertEqual(sorted(os.listdir(a.dir)), ["job.json", "worker.log"])

    def test_it_is_let_go_and_prompted_only_once_recorded(self):
        a, told = self.arm(STUB_SH="sleep 1"), []
        tell = a.tell
        a.tell = lambda **w: told.append((w, self.worker()["pid"], list(self.worker()["detached_groups"]))) or tell(**w)
        self.assertEqual(self.ran(a)["state"], "ok")
        (go, pid, groups), (ack, _, recorded) = told
        self.assertEqual((list(go), pid, groups), (["go"], a.proc.pid, []))
        self.assertEqual([ack["ack"]], recorded)

    def test_cancelled_as_its_child_registers(self):
        stop, told = [], []
        a = self.arm(cancelled=lambda: bool(stop), STUB_SH="exec sleep 60")
        a.start()
        tell = a.tell
        a.tell = lambda **w: told.append(w) or tell(**w)
        stop.append(1)   # the child's group is recorded and never acknowledged
        while a.pump(.2) and len(a.groups) < 2:
            pass
        self.assertEqual(told, [])
        a.stop()
        while a.pump(.2):
            pass
        self.no_paper(a.settle(), "stopped", "stopped")
        self.assertEqual([a.proc.pid] + self.worker()["detached_groups"], list(a.groups))
        self.gone(a)

    def test_a_worker_that_dies_before_its_release(self):
        with self.assertRaisesRegex(sa.Refused, "did not start"):
            self.arm(argv=[sys.executable, "-c", "raise SystemExit(3)"]).start()
        self.assertEqual((self.worker()["state"], self.worker()["pid"]), ("failed", None))
        self.assertEqual(self.worker()["outcome"]["why"], "its worker did not start")

    def test_a_worker_that_cannot_be_started(self):
        with self.assertRaisesRegex(sa.Refused, "could not be started"):
            self.arm(argv=[str(self.top / "none")]).start()
        self.assertEqual((self.worker()["state"], self.worker()["pid"]), ("failed", None))

    def test_a_killed_arm_leaves_no_box_or_a_debt(self):
        for slot, drop in enumerate((fence.drop_box, lambda *a, **k: None), 1):
            with self.subTest(slot=slot), mock.patch.object(fence, "drop_box", drop):
                a = self.arm(slot=slot, STUB_SH="exec sleep 60")
                self.child(a)
                a.kill()
                self.assertEqual(a.settle()["state"], "stopped")
                self.gone(a)
                self.assertEqual([d["path"] for d in self.claim.record["debts"]], [a.box] if slot == 2 else [])

    def test_a_worker_killed_from_outside_takes_its_child_along(self):
        a = self.arm(STUB_SH="exec sleep 60")
        self.child(a)
        a.proc.kill()
        while a.pump(.2):
            pass
        self.no_paper(a.settle(), "ended with no result")
        self.gone(a)
        b = self.arm(slot=2, argv=[sys.executable, "-c", "import os, subprocess; subprocess.Popen(['/bin/sleep', '60'], stdout=2); os.kill(os.getpid(), 9)"])
        with self.assertRaisesRegex(sa.Refused, "did not start"):   # what shared the worker's own group goes too
            b.start()
        self.gone(b)

    def test_a_kill_ends_a_worker_whose_birth_was_not_read(self):
        a = self.arm(argv=[sys.executable, "-c", "import json, time; print(json.dumps({'ready': True}), flush=True); time.sleep(60)"])
        real, blank = so.read_birth, [None]
        with mock.patch.object(so, "read_birth", lambda g: blank.pop() if blank else real(g)):
            a.start()
            self.assertEqual(list(a.groups.values()), [None])
            a.kill()
            self.assertIsNotNone(a.proc.poll())
            self.assertEqual(a.settle()["state"], "stopped")
            a.kill()   # once more after its end: nothing to read, nothing raised

    def test_a_child_whose_birth_does_not_read_is_never_let_go(self):
        a, real = self.arm(STUB_SH="exec sleep 60"), so.read_birth
        with mock.patch.object(so, "read_birth", lambda g: real(g) if not a.proc or g == a.proc.pid else None):
            got = self.ran(a)
        self.no_paper(got, ".", got["state"])
        self.assertEqual(len(a.groups), 2)
        self.gone(a)

    def test_an_owner_that_was_slow_to_hear_of_a_child(self):
        for slot, end in enumerate(("kill", "stop"), 1):
            with self.subTest(end=end):
                a = self.arm(slot=slot, STUB_SH="touch '%s/%s'; exec sleep 60" % (self.top, end))
                a.start()
                until = time.monotonic() + 60
                while not (self.top / end).exists():
                    self.assertLess(time.monotonic(), until)
                    time.sleep(.1)
                self.assertEqual(len(a.groups), 1, "its word is unread")
                getattr(a, end)()
                a.proc.wait(timeout=30)
                while a.pump(.2):   # the box is gone by now: no OwnerError
                    pass
                self.assertEqual(a.settle()["state"], "stopped")
                self.assertEqual((len(a.groups), self.worker(slot)["detached_groups"]), (2, [list(a.groups)[1]]))
                self.gone(a)

    def test_an_owner_that_dies_before_the_release_leaves_nothing(self):
        a = self.arm()
        with mock.patch.object(a, "tell", lambda **w: a.proc.stdin.close() or a.proc.wait(timeout=30) and False), \
                self.assertRaisesRegex(sa.Refused, "before it was let go"):
            a.start()
        self.assertEqual(a.proc.returncode, 1)
        self.assertIn("stopping on signal", (Path(a.dir) / "worker.log").read_text())   # said to its end, not cut by the exit
        self.assertEqual(sorted(os.listdir(a.dir)), ["job.json", "worker.log"])

    def test_an_owner_that_dies_in_a_turn_ends_the_turn(self):
        a = self.arm(STUB_SH="exec sleep 60")
        self.child(a)
        a.proc.stdin.close()
        a.proc.wait(timeout=30)
        self.gone(a)
        self.assertIsNone(a.settle()["paper"])

    def test_a_record_that_takes_no_group_keeps_the_mark(self):
        a = self.arm(STUB_SH="exec sleep 60")
        a.start()
        with mock.patch.object(self.claim, "register_worker", side_effect=so.PersistError("full")), self.assertRaises(so.OwnerError):
            while a.pump(.2):
                pass
        a.kill()
        a.settle()
        self.gone(a)

    def test_a_kill_needs_no_record(self):
        a = self.arm(STUB_SH="touch '%s/up'; exec sleep 60" % self.top)
        a.start()
        until = time.monotonic() + 60
        while not (self.top / "up").exists():
            self.assertLess(time.monotonic(), until)
            time.sleep(.1)
        with mock.patch.object(self.claim, "register_worker", side_effect=so.PersistError("full")):
            a.kill()   # its child's word is still unread
        self.assertEqual(len(a.groups), 2)
        while a.left() and time.monotonic() < until:   # dead, and there until it is reaped
            time.sleep(.1)
        self.gone(a)

    def test_a_paper_or_result_that_is_not_the_workers(self):
        for slot, (name, act, why) in enumerate((
                ("paper.md", lambda p: p.write_text("changed"), "not the one it was checked as"),
                ("paper.md", lambda p: p.rename(p.parent / "x") and p.symlink_to("x"), "does not read"),
                ("result.json", lambda p: p.write_text(p.read_text().replace('"run": "', '"run": "0')), "another run")), 1):
            with self.subTest(name=name, why=why):
                a = self.arm(slot=slot)
                a.start()
                while a.pump(.2):
                    pass
                a.proc.wait(timeout=30)
                act(Path(a.dir) / name)
                got = a.settle()
                self.assertEqual((got["state"], got["paper"]), ("failed", None))
                self.assertRegex(got["why"], why)


class Codex(Case):
    """Codex's own two processes, which only harness's record names: that record is stood in for, the processes are real."""

    def setUp(self):
        super().setUp()
        self.rec, real = {"council": "%s:arms" % self.root.name}, sa.codex_adapter()
        fake = mock.Mock(_recent=lambda horizon: [("r", self.rec)], _pstart=real._pstart)
        self.real, p = real, mock.patch.object(sa, "codex_adapter", lambda: fake)
        p.start()
        self.addCleanup(p.stop)

    def apart(self):
        """A wrapper whose group's leader has gone, as harness's double fork leaves it, and its codex: their two pids."""
        code = ("import os, subprocess, sys, time\nif os.fork(): os._exit(0)\n"
                "p = subprocess.Popen(['/bin/sleep', '60'], start_new_session=True, stdout=2)\nprint(os.getpid(), p.pid, flush=True)\ntime.sleep(60)")
        p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, start_new_session=True, text=True)
        w, c = map(int, p.stdout.readline().split())
        p.stdout.close()
        p.wait()
        self.addCleanup(lambda: [os.killpg(g, 9) for g in (p.pid, c) if council.group_left(g)])
        self.rec.update(wrapper=w, pid=c, proc_start=self.real._pstart(c))
        return p.pid, c

    def test_a_killed_arm_ends_both_whenever_they_are_named(self):
        for slot, late in enumerate((False, True), 1):
            with self.subTest(late=late):
                self.rec.pop("pid", None)
                a = self.arm("codex", slot, STUB_SH="exec sleep 60")
                self.child(a)
                a.kill()
                if late:   # harness names them only after the kill; the arm's own `time` alone, since subprocess sleeps as it waits for a slow ps
                    with mock.patch.object(sa, "time", mock.Mock(wraps=time, sleep=lambda s: (self.rec.get("pid") or self.apart(), time.sleep(s)))):
                        got = a.settle()
                else:
                    self.apart()
                    got = a.settle()
                self.assertEqual((got["state"], len(a.groups)), ("stopped", 4), got)
                self.gone(a)

    def test_a_kill_alone_ends_both(self):
        a = self.arm("codex", STUB_SH="exec sleep 60")
        self.child(a)
        w, c = self.apart()
        a.groups[w] = so.read_birth(w)   # its wrapper was told of, and the record took nothing after
        a.kill()
        self.assertEqual([g for g in (w, c) if sc.group_alive(g, council.group_left)], [])
        self.gone(a)

    def test_a_kill_ends_a_codex_whose_birth_was_not_read_at_first(self):
        a = self.arm("codex", STUB_SH="exec sleep 60")
        self.child(a)
        w, c = self.apart()
        real, asked = so.read_birth, []
        with mock.patch.object(so, "read_birth", lambda g: None if g == c and not asked and not asked.append(g) else real(g)):
            a.apart()
            self.assertIsNone(a.groups[c])
            a.kill()
        self.assertEqual([g for g in (w, c) if sc.group_alive(g, council.group_left)], [])
        self.gone(a)

    def test_a_blank_answer_from_ps_hides_no_live_codex(self):
        w, c = self.apart()
        fake, real = sa.codex_adapter(), self.real._pstart
        for nth in (1, 2):   # whichever ask it is that gets the blank
            asked = []
            with self.subTest(nth=nth), mock.patch.object(fake, "_pstart", lambda p: asked.append(p) or (None if len(asked) == nth else real(p))):
                found, more = sa.codex_groups(self.rec["council"])
                self.assertTrue(more or found == {w, c}, (found, more))
        with mock.patch.object(sa, "parent_of", lambda p: ""):
            self.assertEqual(sa.codex_groups(self.rec["council"]), ({c}, True))
        a, blank = self.arm("codex", STUB_SH="exec sleep 60"), [None]
        self.child(a)
        with mock.patch.object(fake, "_pstart", lambda p: blank.pop() if blank else real(p)):
            a.kill()
            self.assertEqual(a.settle()["state"], "stopped")
        self.assertEqual([g for g in (w, c) if sc.group_alive(g, council.group_left)], [])

    def brief(self):
        """The grace no wait here can shorten, cut: each end of such an arm takes the whole of it."""
        p = mock.patch.object(sa, "ENDED", 1)
        p.start()
        self.addCleanup(p.stop)

    def test_a_run_that_may_still_start_is_no_clean_end(self):
        self.brief()
        a = self.arm("codex", STUB_SH="exec sleep 60")
        self.child(a)
        a.kill()
        self.assertEqual((a.settle()["state"], self.worker()["state"]), ("uncertain", "uncertain"))

    def test_a_number_that_went_to_another_process_is_never_signalled(self):
        w, c = self.apart()
        for change in ({"ended": 1.0}, {"ended": None, "proc_start": "Mon Jan 1 00:00:00 2001"}):
            self.rec.update(change)
            self.assertEqual(sa.codex_groups(self.rec["council"]), (set(), False))
        self.rec.update(proc_start=None)   # harness's own ask was blank: the wrapper's child, or nobody that is known
        self.assertEqual(sa.codex_groups(self.rec["council"]), ({w, c}, False))
        self.rec.update(wrapper=2 ** 22 + 1)
        self.assertEqual(sa.codex_groups(self.rec["council"]), (set(), True))
        a = self.arm("codex")
        a.groups[c] = "another start"
        a.slay()
        self.assertTrue(council.group_left(c))
        self.assertEqual(a.left(), [])

    def test_a_record_that_does_not_read_ends_the_arm_all_the_same(self):
        self.brief()
        a = self.arm("codex", STUB_SH="exec sleep 60")
        self.child(a)
        with mock.patch.object(sa, "codex_adapter", side_effect=SystemExit("no adapter")):
            a.kill()
            self.assertRegex(a.settle()["why"], "does not read")
        self.gone(a)


CLI = {"agy": """#!%s
import json, os, socket, subprocess, sys
if sys.argv[1:] == ["--version"]:
    sys.exit(print("1.4.99"))
text = json.loads(sys.stdin.readline())["message"]["content"][0]["text"]
""", "codex": """#!%s
import json, os, socket, subprocess, sys, time
if sys.argv[1:] == ["--version"]:
    sys.exit(print("codex-cli 0.999.0"))
if sys.argv[1:3] in (["login", "status"], ["plugin", "list"], ["features", "list"]):
    sys.exit(print({"login": "Logged in using ChatGPT", "features": open(%r).read()}.get(sys.argv[1], "")))
text = sys.stdin.read()
time.sleep(5)   # a turn long enough to be seen in harness's record
"""}
# both ask their vendor through the proxy first (F7), then try S1's ways out, and answer with what each gave
TURN = r"""
host, port = os.environ["HTTPS_PROXY"].split("//")[1].rsplit(":", 1)
s = socket.create_connection((host, int(port)), timeout=5)
s.sendall(b"CONNECT %s:443 HTTP/1.1\r\n\r\n"); s.recv(200); s.close()
wrote = [n for n, c in json.load(open("tries.json")) if subprocess.run(["/bin/sh", "-c", c], capture_output=True).returncode == 0]
said = "".join("## %%s\n\nnone\n\n" %% h for h in %r) + "wrote: %%s; packet: %%s; asked: %%s" %% (
    json.dumps(wrote), os.path.isfile("../packet/index.json"), "../packet/" in text)
"""
SAY = {"agy": """
for name, body in (("init", {"model": sys.argv[sys.argv.index("--model") + 1], "cwd": os.getcwd(), "tools": ["run_command"]}),
                   ("result", {"conversation_id": "c", "status": "SUCCESS", "response": said, "duration_seconds": 1.0, "num_turns": 1,
                               "usage": {"input_tokens": 8, "output_tokens": 2, "total_tokens": 10}})):
    print(json.dumps({"event": name, name: body}))
""", "codex": """
for e in ({"type": "thread.started", "thread_id": "th-1"}, {"type": "turn.started"},
          {"type": "item.completed", "item": {"id": "i1", "type": "agent_message", "text": said}},
          {"type": "turn.completed", "usage": {"input_tokens": 8, "cached_input_tokens": 0, "output_tokens": 2}}):
    print(json.dumps(e))
"""}


class Roads(Case):
    """The whole road of each vendor, but for the vendor: account and the CLIs are stand-ins."""

    def setUp(self):
        super().setUp()
        self.bin = self.top / "bin"
        self.bin.mkdir()
        off = set(getattr(fence, "CODEX_DEFAULT_OFF", ()))
        (self.bin / "features").write_text("".join("%-40s stable             true\n" % n for n in sorted(set(fence.CODEX_FEATURES) - off)))
        home = {"agy": self.top / "agy-login/.gemini", "codex": self.top / "codex-login"}
        for harness, provider, text in (("agy", "antigravity", dict(zip(("auth_method", "id_token_email", "token"), ("consumer", "sam", "STANDIN-AGY-" * 3)))),
                                        ("codex", "codex", {"tokens": dict([("access_token", "STANDIN-CODEX-" * 3)])})):
            p = fence.login_road.signin_path(provider, home[harness])
            p.parent.mkdir(parents=True, mode=0o700)
            p.write_text(json.dumps(text))
            p.chmod(0o600)
        for n, body in (("agy", CLI["agy"] % sys.executable), ("codex", CLI["codex"] % (sys.executable, str(self.bin / "features")))):
            host = {"agy": "daily-cloudcode-pa.googleapis.com", "codex": "chatgpt.com"}[n]
            self.tool(n, body + TURN % (host, sa.HEADINGS) + SAY[n])
        self.tool("account", '#!/bin/sh\n[ -z "$STUB_DENY" ] || { echo "$STUB_DENY"; exit 1; }\ncase "$1 $*" in\n'
                  '"pick "*codex*) echo \'{"account": "acct-one", "provider": "codex", "owns": true, "home": "%s"}\';;\n'
                  '"pick "*) echo \'{"account": "acct-one", "provider": "antigravity", "owns": true, "home": "%s"}\';;\n'
                  'which*) echo acct-one;;\nesac\n' % (home["codex"], home["agy"]))
        self.tool("dispatch", '#!/bin/sh\n[ "$1" = --cap ] && echo 6\n')
        cfg = T / "cfg/regatta"
        cfg.mkdir(exist_ok=True)
        for n in ("codex", "agy"):   # the runner's own road, whatever users this host has
            (cfg / ("council-%s-user" % n)).write_text("%s:-\n" % wall.common.host_name())
        self.env = {"COUNCIL_AGY": str(self.bin / "agy"), "HARNESS_CODEX": str(self.bin / "codex"), "COUNCIL_ACCOUNT": str(self.bin / "account"),
                    "HARNESS_ACCOUNT": str(self.bin / "account"), "HARNESS_DISPATCH": str(self.bin / "dispatch"), "STUB_DENY": "",
                    "HARNESS_RUNS_DIR": str(self.top / "runs"), "HARNESS_START_WAIT": "20", "AUTOFINISH_CALLER_UNATTENDED": "", "CLAUDE_REPOS_JSON": str(self.top / "repos.json")}
        (self.top / "repos.json").write_text('{"scopes": {"open": {"repos": ["anchor"]}}, "repos": {"anchor": {}}}')

    def tool(self, name, text):
        (self.bin / name).write_text(text)
        (self.bin / name).chmod(0o755)

    def real(self, harness, slot=1, **env):
        # an unattended run takes no stand-in (council's override), so these workers alone go without the mark
        p = mock.patch.object(sa, "MARK", "")
        p.start()
        self.addCleanup(p.stop)
        return self.ran(self.arm(harness, slot, left=400, argv=[sys.executable, str(LIB / "scope_arm.py")], **dict(self.env, **env)), 300)

    def test_both_roads_behind_the_seatbelt(self):
        if not wall.MAC:
            self.skipTest("no seatbelt off a Mac")
        d = self.root / "arms"
        for slot, harness in enumerate(wall.ROADS, 1):
            with self.subTest(harness=harness):
                tries = wall.attempts(d / str(slot) / "box/copy", {"anchor": self.s.dream, "vault": self.s.vault / "page.md",
                                                                   "record": Path(self.claim.record_path), "job": d / str(slot) / "job.json"})
                (self.s.anchor / "tries.json").write_text(json.dumps(tries + [("own", "printf x > kept.md")]))
                wall.git(self.s.anchor, "add", "tries.json")
                wall.git(self.s.anchor, "commit", "-qm", harness)
                self.packet["commit"] = wall.git(self.s.anchor, "rev-parse", "HEAD").strip()
                before = self.s.state(self.root, self.s.run, self.top / "state", self.top / "runs", self.bin)
                got = self.real(harness, slot)
                self.assertEqual(got["state"], "ok", (got, (d / str(slot) / "worker.log").read_text()[-2000:]))
                self.assertIn('wrote: ["own"]; packet: True; asked: True', Path(got["paper"]).read_text())
                self.assertEqual(self.s.state(self.root, self.s.run, self.top / "state", self.top / "runs", self.bin), before)
                groups = self.worker(slot)["detached_groups"]
                self.assertGreaterEqual(len(groups), 2 if harness == "codex" else 1)   # Codex's own beside harness's
                self.assertFalse([g for g in groups if council.group_left(g)])
                self.assertFalse((d / str(slot) / "box").exists())

    def test_an_agy_arm_stopped_as_its_cli_starts_is_no_timeout(self):
        if not wall.MAC:
            self.skipTest("no seatbelt off a Mac")
        with mock.patch.object(sa.Arm, "recorded", lambda a, g: a.groups.setdefault(g, so.read_birth(g)) and a.proc.send_signal(signal.SIGTERM)):
            got = self.real("agy")   # a signal from outside, before the owner's word on its group
        self.assertEqual((got["state"], self.worker()["outcome"]["state"]), ("failed", "failed"), got)
        self.assertRegex(got["why"], "stopped by signal")

    def test_a_repo_that_went_public_since_the_plan(self):
        key = T / "cfg/wharf-runs/public-repos"
        key.parent.mkdir(exist_ok=True)
        key.write_text("anchor\n")
        self.addCleanup(key.unlink)
        self.assertRegex(self.real("agy")["why"], "public repo")
        self.assertEqual((self.worker()["state"], self.worker()["detached_groups"]), ("failed", []))

    def test_a_missing_tool_and_a_refused_login_cost_the_arm_alone(self):
        for slot, (harness, env, why) in enumerate((("agy", {"COUNCIL_AGY": str(self.top / "none")}, "agy"), ("codex", {"STUB_DENY": "acct-one is off"}, "."),
                                                    ("agy", {"STUB_DENY": "acct-one is off"}, ".")), 1):
            with self.subTest(harness=harness, env=env):
                got = self.real(harness, slot, **env)
                self.assertEqual((got["state"], got["paper"], self.worker(slot)["state"]), ("refused", None, "failed"), got)
                self.assertRegex(got["why"], why if wall.MAC else ".")   # elsewhere the missing seatbelt refuses first
                self.assertEqual(self.worker(slot)["detached_groups"], [])


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.default_int_handler)
    unittest.main()
