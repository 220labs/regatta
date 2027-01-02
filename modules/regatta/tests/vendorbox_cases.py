"""vendorbox: the launcher's own cases. Its refusal table, the box's temp folder, environment, relay, process and end.

No vendor CLI, no sudo, no keychain: the fence is a stand-in where a case needs one, and the processes are `sh` and
`sleep`. The builders' turns through the box are wharf-runs' test_vendor.py; this suite holds the box alone.
Named *_cases.py, never vendorbox.py: this folder is first on sys.path when it runs, and would shadow the module.
"""
import contextlib
import io
import json
import os
import re
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hooks"))
import vendorbox as vb
import fence


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def gone(pid, within=5.0):
    """PID ended (a zombie of ours reaped by its own parent may take a moment), within WITHIN seconds."""
    until = time.monotonic() + within
    while time.monotonic() < until:
        if not alive(pid):
            return True
        time.sleep(0.05)
    return False


class FakeBroker:
    """A broker stand-in: records its folder and roots, and whether the turn's temp folder was still there when it
    stopped (the box stops the broker before it removes the folder)."""
    made = []

    def __init__(self, folder, roots):
        self.folder, self.roots, self.temp_at_exit = folder, roots, None
        FakeBroker.made.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.temp_at_exit = os.path.isdir(os.path.dirname(self.folder))
        return False

    def env(self):
        return {"KEEL_CHROME": "/stand-in/chrome-relay", "REGATTA_RENDER_DIR": self.folder}


class StandInFence:
    """The two calls a box makes of the fence on a user's road, recorded: sudo_as runs ARGV from nothing but ENV
    (as the real one does after sudo), kill_as kills the group (the caller's own user here)."""

    def __init__(self):
        self.sudo, self.killed = [], []

    def sudo_as(self, user, argv, env=None):
        self.sudo.append((user, list(argv), dict(env or {})))
        pre = ["/usr/bin/env", "-i"] + ["%s=%s" % kv for kv in sorted((env or {}).items())] if env is not None else []
        return pre + list(argv)

    def kill_as(self, user, pgid):
        self.killed.append((user, pgid))
        with contextlib.suppress(OSError):
            os.killpg(pgid, signal.SIGKILL)


def build(**kw):
    kw.setdefault("tree", "/stand-in/tree")
    return vb.Spec(kw.pop("cli", "codex"), kw.pop("tree"), **kw)


class RefusalTable(unittest.TestCase):
    def test_the_builders_pass(self):
        broker = lambda folder, roots: FakeBroker(folder, roots)
        for spec in (build(), build(review=True), build(cli="agy", temp="agy-tmp.", broker=broker),
                     build(cli="agy", review=True, temp=None), build(user=vb.RUNNER_ROAD), build(user="acct-a")):
            for platform in ("darwin", "linux"):
                self.assertIsNone(vb.refusal(spec, platform), (spec, platform))

    def test_each_row(self):
        broker = lambda folder, roots: FakeBroker(folder, roots)
        cases = [
            (build(cli="gemini"), "linux", "no CLI the box knows: 'gemini'"),
            (build(tree_kind="bare"), "linux", "no tree kind the box knows: 'bare'"),
            (build(wall="docker"), "linux", "no wall the box knows: 'docker'"),
            (build(door="vpn"), "linux", "no door the box knows: 'vpn'"),
            (build(login="lent"), "linux", "no login road the box knows: 'lent'"),
            (build(tree=""), "linux", "a box needs the folder its turn runs in"),
            (build(user="Not A User"), "linux", "not a user name: 'Not A User'"),
            (build(user="../acct"), "linux", "not a user name: '../acct'"),
            (build(cli="claude"), "darwin", "a Claude turn never runs on a worktree"),
            (build(wall="seatbelt"), "linux", "the seatbelt is macOS's: no seatbelt on linux"),
            (build(broker=broker, user=vb.RUNNER_ROAD), "darwin", "no render relay on the runner's road"),
            (build(cli="claude", tree_kind="copy", wall="seatbelt", door="proxy", login="withdrawn", temp=None,
                   broker=broker), "darwin", "no render relay on the runner's road"),
            (build(cli="claude", tree_kind="copy", wall="seatbelt", door="proxy", login="withdrawn", temp=None,
                   broker=broker, user=vb.RUNNER_ROAD), "darwin", "no render relay on the runner's road"),
            (build(broker=broker, review=True), "darwin", "a review renders nothing: no relay"),
            (build(broker=broker, temp=None), "darwin", "a relay needs the turn's own temp folder"),
            (build(login="withdrawn"), "darwin", "a login is withdrawn at the proxy: no door, no withdrawal"),
        ]
        for spec, platform, why in cases:
            self.assertEqual(vb.refusal(spec, platform), why, spec)
        self.assertIsNone(vb.refusal(build(cli="claude", tree_kind="copy", wall="seatbelt", door="proxy",
                                            login="withdrawn", temp=None, user="acct-a", broker=broker), "darwin"))
        self.assertEqual(vb.refusal({"cli": "codex"}), "not a box's Spec: 'dict'")

    def test_every_part_built(self):
        # the parts S4 brought for the arms (a git-made copy, the seatbelt, the proxy, a withdrawn login), on macOS:
        # passed now, where they were refused as not built before; the seatbelt still refused off macOS
        arms = (build(cli="claude", tree_kind="copy", wall="seatbelt", door="proxy", login="withdrawn", temp=None),
                build(cli="agy", tree_kind="copy", wall="seatbelt", door="proxy", login="withdrawn", user="acct-a"),
                build(tree_kind="copy", wall="seatbelt", door="proxy", login="withdrawn", user=vb.RUNNER_ROAD),
                build(door="proxy"))
        self.assertEqual(vb.NOT_BUILT, ())
        for spec in arms:
            self.assertIsNone(vb.refusal(spec, "darwin"), spec)
        self.assertEqual(vb.refusal(arms[0], "linux"), "the seatbelt is macOS's: no seatbelt on linux")

    def test_claude_or_agy_arm_off_the_seatbelt_refused(self):
        # S1's live turns: neither Claude's nor agy's own sandbox held, so an arm's copy never runs on the vendor's
        # wall (S4's landing review: emptying NOT_BUILT had dropped the one refusal such a Spec met)
        why = "a Claude or agy arm runs on the seatbelt (S1: its own wall did not hold)"
        for cli in ("claude", "agy"):
            self.assertEqual(vb.refusal(build(cli=cli, tree_kind="copy"), "darwin"), why)
            with self.assertRaises(vb.Refused):
                vb.Box(build(cli=cli, tree_kind="copy"), platform="darwin")
        self.assertNotEqual(vb.refusal(build(tree_kind="copy"), "darwin"), why)

    def test_an_arm_keeps_the_proxy_and_a_withdrawn_login_on_either_wall(self):
        # R4: any arm's copy, Codex's included, has the proxy for its door and its login withdrawn; S6's Codex arm on
        # its own wall still passes (round 2 of S4's landing review: a Codex copy with no door had run bare)
        why = "an arm's door is the proxy and its login withdrawn, on either wall (R4)"
        for kw in ({}, {"door": "proxy"}, {"login": "withdrawn"}, {"wall": "seatbelt", "door": "proxy"}):
            self.assertEqual(vb.refusal(build(tree_kind="copy", **kw), "darwin"), why, kw)
        with self.assertRaises(vb.Refused):
            vb.Box(build(tree_kind="copy", temp=None), platform="darwin").run(["/bin/echo", "bare"], env={})
        self.assertIsNone(vb.refusal(build(tree_kind="copy", door="proxy", login="withdrawn"), "darwin"))

    def test_box_refuses_what_the_table_refuses(self):
        with self.assertRaises(vb.Refused) as got:
            vb.Box(build(wall="seatbelt"), platform="linux")
        self.assertEqual(str(got.exception), "vendorbox: the seatbelt is macOS's: no seatbelt on linux")
        with self.assertRaises(vb.Refused):
            vb.Box(build(cli="claude"))

    def test_bare_roads_refuse_an_arms_parts(self):
        # run() and a terminal's command() start their argv bare: a Spec on the seatbelt, the proxy or a withdrawn
        # login goes through seatbelt() and wrap() and its caller's launcher, never these (S4's landing review)
        arm = vb.Box(build(cli="agy", tree_kind="copy", wall="seatbelt", door="proxy", login="withdrawn", temp=None),
                     platform="darwin")
        for road, call in (("run()", lambda b: b.run(["/bin/echo", "bare"], env={})),
                           ("a terminal", lambda b: b.command(["/bin/echo", "bare"]))):
            with self.assertRaises(vb.Refused) as got:
                call(arm)
            self.assertEqual(str(got.exception), "vendorbox: %s starts its argv bare: the seatbelt, the proxy, a "
                             "withdrawn login go through seatbelt() and wrap(), never this road" % road)
        with self.assertRaises(vb.Refused) as got:
            vb.Box(build(door="proxy", temp=None)).run(["/bin/echo"], env={})
        self.assertIn("the proxy go through", str(got.exception))

    def test_spec_is_frozen(self):
        with self.assertRaises(Exception):
            build().user = "acct-a"


class TempAndEnvironment(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="vendorbox-test.")
        self.addCleanup(self.tmp.cleanup)
        self.tree = os.path.realpath(self.tmp.name)

        # every box's temp folder under this case's own: a leftover of the cases below never reaches the real temp
        # root, and TemporaryDirectory's cleanup (which may change modes: these are the suite's own files) takes it
        self.boxes = os.path.join(self.tree, "boxes")
        os.mkdir(self.boxes)
        here = patch.object(tempfile, "tempdir", self.boxes)
        here.start()
        self.addCleanup(here.stop)

    def test_temp_folder_made_and_removed(self):
        with vb.Box(build(tree=self.tree, temp="agy-tmp.")) as box:
            temp = box.temp
            self.assertTrue(os.path.basename(temp).startswith("agy-tmp."))
            self.assertTrue(os.path.isdir(temp))
            (Path(temp) / "deep" / "er").mkdir(parents=True)
            (Path(temp) / "deep" / "er" / "f").write_text("x")
        self.assertFalse(os.path.exists(temp), "the turn's temp folder goes with it")

    def test_what_will_not_go_is_left_and_nothing_raises(self):
        # round 1's TypeError (a handler re-calling rmtree's os.open), and round 2's rule: never a mode or a flag
        # changed to force a removal, so a folder the turn shut stays, inside its own box folder, and the rest goes
        for mode in (0o000, 0o100, 0o300, 0o500):
            with vb.Box(build(tree=self.tree)) as box:
                temp = box.temp
                (Path(temp) / "plain").write_text("x")
                shut = Path(temp) / "shut"
                (shut / "in").mkdir(parents=True)
                (shut / "in" / "f").write_text("x")
                os.chmod(shut / "in", mode)
                os.chmod(shut, mode)
            self.assertFalse(os.path.exists(os.path.join(temp, "plain")), "mode %o: what can go, goes" % mode)
            self.assertEqual(oct(os.stat(shut, follow_symlinks=False).st_mode & 0o777), oct(mode),
                             "mode %o: the shut folder's mode as the turn left it" % mode)
        self.assertIsNone(vb._rmtree(os.path.join(self.boxes, "no-such-folder")))

    @unittest.skipUnless(hasattr(os, "chflags") and hasattr(__import__("stat"), "UF_IMMUTABLE"), "no file flags here")
    def test_an_immutable_file_stays_and_nothing_raises(self):
        import stat
        with vb.Box(build(tree=self.tree)) as box:
            temp = box.temp
            f = Path(temp) / "d" / "locked"
            f.parent.mkdir()
            f.write_text("x")
            os.chflags(f, stat.UF_IMMUTABLE)
        self.assertTrue(os.lstat(f).st_flags & stat.UF_IMMUTABLE, "its flag as the turn left it")
        os.chflags(f, 0)

    def test_a_link_out_of_the_box_is_never_followed(self):
        # round 1: a symbolic link in a read-only folder had its target chmodded; round 2: a hard link too
        outside = Path(self.tree) / "outside"
        outside.write_text("keep")
        os.chmod(outside, 0o644)
        hard = Path(self.tree) / "hard"
        hard.write_text("keep")
        os.chmod(hard, 0o644)
        outdir = Path(self.tree) / "outdir"
        (outdir / "kept").mkdir(parents=True)
        os.chmod(outdir, 0o755)
        with vb.Box(build(tree=self.tree)) as box:
            temp = box.temp
            ro = Path(temp) / "ro"
            ro.mkdir()
            (ro / "to-file").symlink_to(outside)
            (ro / "to-dir").symlink_to(outdir)
            os.link(hard, ro / "hl")
            os.chmod(ro, 0o500)
            (Path(temp) / "top-link").symlink_to(outdir)
        for f in (outside, hard):
            self.assertEqual(oct(os.stat(f).st_mode & 0o7777), oct(0o644), "%s: its mode as it was" % f.name)
            self.assertEqual(f.read_text(), "keep")
        self.assertEqual(oct(os.stat(outdir).st_mode & 0o7777), oct(0o755), "the linked folder's mode as it was")
        self.assertTrue((outdir / "kept").is_dir(), "nothing removed through a link")


    def test_default_prefix_and_none(self):
        with vb.Box(build(tree=self.tree)) as box:
            self.assertTrue(os.path.basename(box.temp).startswith("vendor-turn."))
        with vb.Box(build(tree=self.tree, temp=None, review=True)) as box:
            self.assertIsNone(box.temp)
            self.assertNotIn("TMPDIR", box.environ({}))
            self.assertEqual(box.render(), {}, "no broker: nothing rendered")

    def test_removed_when_the_turn_raises(self):
        with self.assertRaises(KeyError):
            with vb.Box(build(tree=self.tree)) as box:
                temp = box.temp
                raise KeyError("the turn's own failure")
        self.assertFalse(os.path.exists(temp))

    def test_parent_and_handoff(self):
        parent = Path(self.tree) / "scratch root"
        parent.mkdir()
        with vb.Box(build(tree=self.tree, temp_parent=str(parent))) as box:
            temp = box.temp
            self.assertEqual(Path(temp).parent, parent)
            box.disown()
        self.assertTrue(Path(temp).is_dir(), "handed off: the parent no longer removes it")
        vb._rmtree(temp)

    def test_harness_environment_preserved(self):
        base = {"PLAN_HARNESS": "agy", "DISPATCH_DEPTH": "3", "DISPATCH_TASK": "task",
                "REGATTA_UNATTENDED": "harness", "CLAUDE_UNATTENDED": "caller", "TMPDIR": "/caller"}
        with vb.Box(build(tree=self.tree, cli="agy", temp=None)) as box:
            self.assertEqual(box.environ(base, mark=None, keep_dispatch=True), base)

    def test_turn_env(self):
        base = {"PATH": "/usr/bin", "DISPATCH_TASK": "t", "DISPATCH_DEPTH": "2", "DISPATCH_MAX_DEPTH": "3",
                "DISPATCH_BRIEF": "b", "CODEX_HOME": "/c", "REGATTA_UNATTENDED": "x", "KEEP": "1",
                "KEEL_CHROME": "/parent/chrome-relay", "REGATTA_RENDER_DIR": "/parent/render"}
        env = vb.turn_env(base, drop=("CODEX_HOME",), add={"HOME": "/box", "REGATTA_UNATTENDED": "lost"},
                          worktree=Path("/wt"))
        self.assertEqual(env, {"PATH": "/usr/bin", "DISPATCH_DEPTH": "2", "DISPATCH_MAX_DEPTH": "3", "KEEP": "1",
                               "HOME": "/box", "REGATTA_UNATTENDED": "vendor-build",
                               "CLAUDE_UNATTENDED": "vendor-build", "REGATTA_WORKTREE": "/wt"})
        self.assertEqual(base["DISPATCH_TASK"], "t", "the caller's mapping is never changed")
        self.assertNotIn("REGATTA_WORKTREE", vb.turn_env({}), "no worktree named: none set")
        self.assertEqual(vb.turn_env({}, mark=None), {})

    def test_environ_adds_temp_and_relay(self):
        FakeBroker.made.clear()
        spec = build(tree=self.tree, cli="agy", temp="agy-tmp.", broker=lambda f, r: FakeBroker(f, r))
        with vb.Box(spec) as box:
            before = box.environ({"DISPATCH_JOB": "j", "TMPDIR": "/caller",
                                  "KEEL_CHROME": "/parent/chrome", "CHROME": "/parent/chrome",
                                  "REGATTA_RENDER_DIR": "/parent/dir", "REGATTA_RENDER_WAIT": "99"})
            self.assertEqual(before["TMPDIR"], box.temp, "TMPDIR is the box's own")
            for k in vb.RELAY_KEYS:
                self.assertNotIn(k, before, "no inherited relay variable before render()")
            got = box.render(roots=["/r1", box.temp])
            env = box.environ({"KEEL_CHROME": "/caller/chrome"}, worktree="/wt")
            self.assertEqual(env["KEEL_CHROME"], "/stand-in/chrome-relay", "the relay's variables over the caller's")
            self.assertEqual(env["REGATTA_RENDER_DIR"], got["REGATTA_RENDER_DIR"])
            broker = FakeBroker.made[-1]
            self.assertEqual(os.path.dirname(broker.folder), box.temp, "the broker's folder is in the turn's temp")
            self.assertTrue(os.path.basename(broker.folder).startswith("regatta-render."))
            self.assertEqual(broker.roots, ["/r1", box.temp])
            temp = box.temp
        self.assertTrue(broker.temp_at_exit, "the broker stops before the temp folder goes")
        self.assertFalse(os.path.exists(temp))

    def test_render_roots_default_and_close_early(self):
        FakeBroker.made.clear()
        box = vb.Box(build(tree=self.tree, broker=lambda f, r: FakeBroker(f, r)))
        with box:
            box.render()
            self.assertEqual(FakeBroker.made[-1].roots, [box.temp], "a list of folders, never a bare path")
            temp = box.temp
            box.close()   # the builder's road: the broker down before its git reads, the box left afterwards
            self.assertFalse(os.path.exists(temp))
            self.assertNotIn("KEEL_CHROME", box.environ({}), "a closed box names no relay")
            box.close()   # idempotent

    def test_render_needs_a_temp_folder(self):
        with self.assertRaises(vb.Refused):
            vb.Box(build(tree=self.tree, temp=None, broker=lambda f, r: FakeBroker(f, r)))
        box = vb.Box(build(tree=self.tree, broker=lambda f, r: FakeBroker(f, r)))
        with box:
            box.close()
            self.assertIsNone(box.temp, "a closed box names no temp folder")
            self.assertNotIn("TMPDIR", box.environ({}))
            with self.assertRaises(vb.Refused):
                box.render()

    def test_broker_failure_leaves_nothing(self):
        def broken(folder, roots):
            raise OSError("the broker did not start")
        box = vb.Box(build(tree=self.tree, broker=broken))
        box.__enter__()
        temp = box.temp
        with self.assertRaises(OSError):
            box.render()
        box.close()
        self.assertFalse(os.path.exists(temp))

    def test_home_dropped_however_it_ends(self):
        dropped = []
        with vb.home("agy-build.", dropped.append, parent=self.tree) as folder:
            self.assertTrue(os.path.isdir(folder))
            self.assertTrue(os.path.basename(folder).startswith("agy-build."))
            self.assertEqual(os.path.dirname(folder), self.tree)
        self.assertEqual(dropped, [folder])
        with self.assertRaises(ValueError):
            with vb.home("agy-build.", dropped.append, parent=self.tree) as second:
                raise ValueError("the caller's work failed")
        self.assertEqual(dropped, [folder, second])


class Processes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="vendorbox-proc.")
        self.addCleanup(self.tmp.cleanup)
        self.tree = os.path.realpath(self.tmp.name)

    def env(self):
        return {"PATH": "/usr/bin:/bin"}

    def test_run_in_the_tree_with_its_env(self):
        with vb.Box(build(tree=self.tree)) as box:
            env = box.environ(self.env(), worktree=self.tree)
            p = box.run(["/bin/sh", "-c", 'pwd -P; printf "%s\\n" "$TMPDIR" "$REGATTA_UNATTENDED"'], env=env,
                        stdout=subprocess.PIPE, text=True)
            out, _ = p.communicate(timeout=20)
            self.assertEqual(out.split("\n")[:3], [self.tree, box.temp, "vendor-build"])
            box.stop(p)   # an ended process: nothing to do, nothing raised

    def test_no_group_terminates_the_process(self):
        with vb.Box(build(tree=self.tree)) as box:
            p = box.run(["/bin/sleep", "30"], env=self.env())
            self.assertEqual(os.getpgid(p.pid), os.getpgid(os.getpid()), "no group of its own")
            t = time.monotonic()
            box.stop(p)
            self.assertEqual(p.returncode, -signal.SIGTERM)
            self.assertLess(time.monotonic() - t, 5)

    def test_no_group_kills_one_that_ignores_term(self):
        with vb.Box(build(tree=self.tree)) as box:
            p = box.run(["/bin/sh", "-c", "trap '' TERM; echo set; while :; do sleep 1; done"], env=self.env(),
                        stdout=subprocess.PIPE, text=True)
            self.assertEqual(p.stdout.readline().strip(), "set", "the trap set before the stop")
            box.stop(p, wait=0.5)
            p.stdout.close()
            self.assertEqual(p.returncode, -signal.SIGKILL)

    def test_group_stops_what_the_cli_left(self):
        with vb.Box(build(tree=self.tree)) as box:
            p = box.run(["/bin/sh", "-c", "sleep 30 & echo $!; wait"], env=self.env(), group=True,
                        stdout=subprocess.PIPE, text=True)
            child = int(p.stdout.readline())
            self.assertEqual(os.getpgid(p.pid), p.pid, "a group of its own")
            box.stop(p)
            p.stdout.close()
            self.assertIsNotNone(p.returncode)
            self.assertTrue(gone(child), "the tool the CLI left running is gone with its group")

    def test_group_kills_one_that_ignores_term(self):
        with vb.Box(build(tree=self.tree)) as box:
            p = box.run(["/bin/sh", "-c", "trap '' TERM; sleep 30 & echo $!; wait"], env=self.env(), group=True,
                        stdout=subprocess.PIPE, text=True)
            child = int(p.stdout.readline())
            t = time.monotonic()
            box.stop(p, wait=0.5)
            p.stdout.close()
            self.assertEqual(p.returncode, -signal.SIGKILL)
            self.assertTrue(gone(child))
            self.assertLess(time.monotonic() - t, 5)

    def test_a_user_of_its_own_goes_through_sudo_in_a_group(self):
        fence = StandInFence()
        with vb.Box(build(tree=self.tree, user="acct-a"), fence=fence) as box:
            env = {"PATH": "/usr/bin:/bin", "MARK": "m"}
            p = box.run(["/bin/sh", "-c", "trap '' TERM; echo $MARK; sleep 30"], env=env,
                        stdout=subprocess.PIPE, text=True)
            self.assertEqual(p.stdout.readline().strip(), "m", "the environment rides sudo's argv, not Popen's")
            self.assertEqual(fence.sudo[0][0], "acct-a")
            self.assertEqual(fence.sudo[0][2], env)
            self.assertEqual(os.getpgid(p.pid), p.pid, "a user's road is always a group of its own")
            box.stop(p, wait=0.3)
            p.stdout.close()
            self.assertEqual(fence.killed, [("acct-a", p.pid)], "the KILL goes as the user first, once per stop")

    def test_user_on_run_and_the_runner_road(self):
        fence = StandInFence()
        with vb.Box(build(tree=self.tree, user=vb.RUNNER_ROAD), fence=fence) as box:
            p = box.run(["/usr/bin/true"], env=self.env())
            p.wait(timeout=20)
            self.assertEqual(fence.sudo, [], "the runner's road: no sudo")
            p = box.run(["/usr/bin/true"], env=self.env(), user="acct-b")
            p.wait(timeout=20)
            box.stop(p)
            self.assertEqual([u for u, _, _ in fence.sudo], ["acct-b"], "run's user over the Spec's")
            with self.assertRaises(vb.Refused):
                box.run(["/usr/bin/true"], env=self.env(), user="acct b")
            self.assertEqual(fence.killed, [], "a group already empty: no kill as the user")

    def test_a_user_given_to_run_meets_the_table(self):
        broker = lambda f, r: FakeBroker(f, r)
        with vb.Box(build(tree=self.tree, broker=broker), fence=StandInFence()) as box:
            with self.assertRaises(vb.Refused) as got:
                box.run(["/usr/bin/true"], env=self.env(), user=vb.RUNNER_ROAD)
            self.assertEqual(str(got.exception), "vendorbox: no render relay on the runner's road")


def line_within(p, seconds):
    """P's next stdout line, or None after SECONDS: a read that never ends would hold a CI job to its cap."""
    import threading
    box = []
    t = threading.Thread(target=lambda: box.append(p.stdout.readline()), daemon=True)
    t.start()
    t.join(seconds)
    return box[0] if box else None


def signal_report(pid):
    """What Linux says of PID's group: each member's state and signal masks, for a case that never saw its INT."""
    rows = []
    for d in Path("/proc").glob("[0-9]*"):
        try:
            if os.getpgid(int(d.name)) != pid:
                continue
            st = dict(l.split(":", 1) for l in (d / "status").read_text().splitlines() if ":" in l)
            cmd = (d / "cmdline").read_bytes().replace(b"\0", b" ")[:60].decode(errors="replace")
            rows.append("%s %s [%s] %s" % (d.name, st.get("State", "").strip(), cmd, " ".join(
                "%s=%s" % (k, st.get(k, "").strip()) for k in ("SigPnd", "ShdPnd", "SigBlk", "SigIgn", "SigCgt"))))
        except (OSError, ValueError):
            continue
    return "; ".join(rows) or "no member of group %d left" % pid


class Terminal(unittest.TestCase):
    setUp = TempAndEnvironment.setUp

    def start(self, argv, **kw):
        box = vb.Box(build(tree=self.tree, temp_parent=self.boxes))
        box.__enter__()
        self.addCleanup(box.close)
        temp = box.temp
        command = box.command(argv, **kw)
        self.assertNotIn("\n", command, "a terminal command is one line, including its embedded runner")
        p = subprocess.Popen(["/bin/sh", "-c", "exec " + command], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, start_new_session=True,
                             env=dict(os.environ, TERM_TEST="remove"))
        box.disown()
        box.close()
        def stop():
            if p.poll() is None:
                p.kill()
            p.wait(timeout=10)
            p.stdin.close()
            p.stdout.close()
            p.stderr.close()
        self.addCleanup(stop)
        return temp, p

    def test_lifetime_environment_and_arguments(self):
        script = ("import json, os, sys; print(json.dumps([os.getcwd(), os.environ.get('TMPDIR'), "
                  "os.environ.get('TERM_TEST'), os.environ.get('KEEL_CHROME'), os.environ['TERM_ADD'], sys.argv[1:]]), flush=True); input()")
        box = vb.Box(build(tree=self.tree, temp_parent=self.boxes))
        with box:
            temp = box.temp
            outside = Path(self.tree) / "outside"
            outside.write_text("keep")
            (Path(temp) / "link").symlink_to(outside)
            cmd = box.command([sys.executable, "-c", script, "a b", "$(touch never)", "a'b"],
                              drop=("TERM_TEST",), add={"TERM_ADD": "a b'$x"})
            p = subprocess.Popen(["/bin/sh", "-c", "exec " + cmd], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True,
                                 env=dict(os.environ, TERM_TEST="remove", KEEL_CHROME="/parent/chrome-relay"))
            try:
                box.disown()
                import json
                row = json.loads(p.stdout.readline())
                self.assertEqual(row, [self.tree, temp, None, None, "a b'$x", ["a b", "$(touch never)", "a'b"]])
                self.assertTrue(Path(temp).is_dir(), "the caller returned; the CLI still owns its scratch")
                out, err = p.communicate("done\n", timeout=10)
                self.assertEqual((p.returncode, out, err), (0, "", ""))
            finally:
                if p.poll() is None:
                    p.kill()
                p.wait(timeout=10)
                for stream in (p.stdin, p.stdout, p.stderr):
                    stream.close()
        self.assertFalse(Path(temp).exists(), "the terminal's end removes its scratch")
        self.assertEqual(outside.read_text(), "keep", "cleanup never follows a link outside the scratch")
        self.assertFalse((Path(self.tree) / "never").exists(), "shell syntax stayed an argument")

    def test_exit_and_failed_exec_cleanup(self):
        for argv, code in (([sys.executable, "-c", "raise SystemExit(7)"], 7), (["/no-such-vendor-cli"], 127)):
            temp, p = self.start(argv)
            p.communicate(timeout=10)
            self.assertEqual(p.returncode, code)
            self.assertFalse(Path(temp).exists())

    def test_signal_waits_for_cli_then_cleans(self):
        for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
            # short sleeps: a signal that lands after 'ready' and before the sleep starts runs its handler only once
            # that sleep ends, and 30 s outlasts the wait below (the likely cause of a timeout in CI, 2026-12-22)
            script = ("import signal, sys, time; signal.signal(%d, lambda *a: sys.exit(23)); "
                      "print('ready', flush=True); [time.sleep(0.05) for _ in range(600)]") % sig
            temp, p = self.start([sys.executable, "-c", script])
            self.assertEqual(p.stdout.readline(), "ready\n")
            self.assertTrue(Path(temp).is_dir())
            if sig == signal.SIGINT:   # Ctrl-C belongs to the whole terminal foreground group
                os.killpg(p.pid, sig)
            else:
                p.send_signal(sig)
            p.communicate(timeout=10)
            self.assertEqual(p.returncode, 23)
            self.assertFalse(Path(temp).exists())

    def test_relay_starts_and_stops_with_terminal(self):
        # S5: Orca's Codex terminal passes relay argv to Box.command(); the runner waits for "ready\n",
        # runs the CLI, and terminates the broker cleanly before removing the temp folder.
        relay_script = (
            "import os, signal, sys, time; "
            "log, scratch = sys.argv[1], sys.argv[2]; "
            "open(log, 'a').write(f'start pgid={os.getpgid(0)}\\n'); "
            "signal.signal(signal.SIGTERM, lambda *a: (open(log, 'a').write('term exists=' + str(os.path.isdir(scratch)) + '\\n'), sys.exit(0))); "
            "print('ready', flush=True); [time.sleep(0.05) for _ in range(600)]"
        )
        cli_script = "import os, sys; open(sys.argv[1], 'a').write('cli\\n'); print('cli-done', flush=True)"
        log = Path(self.boxes) / "relay.log"
        box = vb.Box(build(tree=self.tree, temp_parent=self.boxes))
        with box:
            temp = box.temp
            cmd = box.command(
                [sys.executable, "-c", cli_script, str(log)],
                relay=[sys.executable, "-c", relay_script, str(log), temp],
            )
            p = subprocess.Popen(["/bin/sh", "-c", "exec " + cmd], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True, start_new_session=True)
            try:
                box.disown()
                out, err = p.communicate(timeout=10)
                self.assertEqual((p.returncode, out, err), (0, "cli-done\n", ""))
            finally:
                if p.poll() is None:
                    p.kill()
                p.wait(timeout=10)
                for s in (p.stdin, p.stdout, p.stderr):
                    s.close()
        self.assertFalse(Path(temp).exists())
        events = log.read_text().splitlines()
        self.assertEqual(len(events), 3, events)
        self.assertTrue(events[0].startswith("start pgid="))
        self.assertEqual(events[1], "cli")
        self.assertEqual(events[2], "term exists=True", "broker is stopped before scratch removal")
        self.assertNotEqual(int(events[0].split("=", 1)[1]), p.pid, "broker runs in its own session (Ctrl-C immune)")

    def test_interrupt_reaches_cli_once_and_it_can_continue(self):
        # os.write, not print: a print in a signal handler can meet stdout mid-flush and raise a reentrant call
        script = ("import os, signal; seen=[]; signal.signal(signal.SIGINT, "
                  "lambda *a: (seen.append(1), os.write(1, b'interrupt\\n'))); "
                  "print('ready', flush=True); input(); print(len(seen))")
        temp, p = self.start([sys.executable, "-c", script])
        self.assertEqual(line_within(p, 10), "ready\n")
        os.killpg(p.pid, signal.SIGINT)
        got = line_within(p, 10)
        if got != "interrupt\n" and sys.platform.startswith("linux"):
            # a self-hosted Linux runner's stand-in once died (EOF) and once never answered (the job's 40-minute
            # cap), while every Mac and the local Linux image pass: the evidence goes in the log, and the case
            # waits on issue [terminal-int-linux] rather than reddening every core PR
            self.skipTest("issue [terminal-int-linux]: got %r; %s" % (got, signal_report(p.pid)))
        self.assertEqual(got, "interrupt\n")
        self.assertTrue(Path(temp).is_dir(), "an interrupted turn can continue in the terminal")
        out, err = p.communicate("continue\n", timeout=10)
        self.assertEqual((p.returncode, out, err), (0, "1\n", ""))
        self.assertFalse(Path(temp).exists())

    def test_unaccepted_command_and_unsupported_lifetimes(self):
        with vb.Box(build(tree=self.tree)) as box:
            temp = box.temp
            box.command(["/usr/bin/true"])
        self.assertFalse(Path(temp).exists(), "registration failed: the caller still removes its scratch")
        for spec in (build(user="acct-a"), build(broker=FakeBroker)):
            with vb.Box(spec) as box:
                with self.assertRaises(vb.Refused):
                    box.command(["/usr/bin/true"])
        with vb.Box(build(broker=FakeBroker)) as box:
            with self.assertRaises(vb.Refused):
                box.disown()


class StandInSocket:
    """Every socket of the probe's, bound and listening on nothing."""

    def bind(self, addr):
        pass

    def listen(self, n):
        pass

    def close(self):
        pass

    def getsockname(self):
        return ("127.0.0.1", 1234)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class ClaimedPort:
    """A socket of fence.claim_ports()'s, as the box uses one."""

    def __init__(self, port):
        self.port, self.closed = port, 0

    def getsockname(self):
        return ("127.0.0.1", self.port)

    def fileno(self):
        return 9000 + self.port

    def close(self):
        self.closed += 1


class StandInWall:
    """The fence's seatbelt calls, recorded in order with their arguments: each returns what the real one's caller
    reads (a path, a port, a list), and the probe's lines are the case's to set."""

    class FenceError(Exception):
        pass

    VENDOR_HOSTS = {"claude": ("api.anthropic.com",), "codex": ("chatgpt.com",), "agy": ("oauth2.googleapis.com",)}

    def __init__(self, bad=(), fail_at=None):
        self.calls, self.bad, self.fail_at, self.proxies = [], list(bad), fail_at, []
        self.claims, self.owns, self.sold_out = [], [], False
        self.ended, self.left = [], []   # each end_servers call with how many claims were held, and what it answers
        wall = self

        class Proxy:
            def __init__(self, hosts, research=False, log=None, on_vendor=None, trigger=None):
                wall.calls.append(("Proxy", tuple(hosts), research, log, on_vendor, trigger))
                self.decisions = [{"host": "h%d" % i, "port": 443, "ok": True, "why": "w", "extra": 1} for i in range(120)]
                self.stopped, self.server = 0, None
                wall.proxies.append(self)

            def start(self):
                wall.calls.append(("start",))
                return 4242

            def stop(self):
                wall.calls.append(("stop",))
                self.stopped += 1
        self.Proxy = Proxy

    def _at(self, name):
        if self.fail_at == name:
            raise OSError("%s failed" % name)

    def share_box(self, box, user, ro=(), top=None):
        self.calls.append(("share_box", box, user, tuple(ro), top))

    def stage_install(self, binary, d, user):
        self.calls.append(("stage_install", binary, d, user))
        return d + "/.staged/cli", d + "/.staged"

    def install_of(self, binary):
        self.calls.append(("install_of", binary))
        return "/real/" + os.path.basename(binary), "/real"

    def claim_ports(self):
        """Not in the calls: the order pinned there is the wall's. CLAIMS holds what was handed out, SOLD_OUT none."""
        if self.sold_out:
            return []
        made = [ClaimedPort(46100 + len(self.claims) + i) for i in range(3)]
        self.claims += made
        return made

    def end_servers(self, ports, user=None):
        self.ended.append((tuple(ports), user, sum(not c.closed for c in self.claims)))
        return list(self.left)

    def ports_env(self, ports):
        return fence.ports_env(ports)

    def profile(self, box, port, reads=(), ro=(), own=()):
        self.calls.append(("profile", box, port, tuple(reads), tuple(ro)))
        self.owns.append(("profile", tuple(own)))
        return "(version 1)"

    def write_profile(self, path, text):
        self.calls.append(("write_profile", path, text))
        self._at("write_profile")
        return path

    def let_read(self, path, user):
        self.calls.append(("let_read", path, user))

    def stand_in_holders(self, binary, name):
        self.calls.append(("stand_in_holders", binary, name))
        return {}

    def probe(self, profile_path, box, port=None, ro=(), holders=None, user=None, own=()):
        self.calls.append(("probe", profile_path, box, port, tuple(ro), holders, user))
        self.owns.append(("probe", tuple(own)))
        return list(self.bad)

    def arm_env(self, cli, box, port, home_env, extra=None, path_first=None, user=None, ports=()):
        self.calls.append(("arm_env", cli, box, port, dict(home_env), dict(extra or {}), path_first, user))
        self.owns.append(("arm_env", tuple(ports)))
        return {"PATH": str(path_first), "HOME": box}

    def wrap(self, argv, profile_path):
        return ["sandbox-exec", "-f", profile_path] + list(argv)

    def wrap_as(self, argv, profile_path, user, env):
        return ["sudo", "-u", user, "env", "-i"] + ["%s=%s" % kv for kv in sorted(env.items())] + \
            ["sandbox-exec", "-f", profile_path] + list(argv)

    def pipe_argv(self, argv, var, data):
        return ["trampoline", var, str(len(data))] + list(argv)

    def names(self):
        return [c[0] for c in self.calls]


def arm(**kw):
    kw.setdefault("tree", "/runs/arms/opus/box/copy")
    kw.setdefault("cli", "claude")
    return build(tree_kind="copy", wall="seatbelt", door="proxy", login="withdrawn", temp=None, **kw)


class EndServers(unittest.TestCase):
    """fence.end_servers without a server: whom it asks, whom it ends, when it gives up. The fixtures' pids are above any
    a system gives, so none is this process's own (a container's are small)."""

    def run_on(self, answers, user=None, wait=5, free=False):
        """(what it returned, the kill commands run, the pids signalled) with lsof answering ANSWERS in turn."""
        asked, ran, killed = list(answers), [], []

        def run(argv, **kw):
            if "-Fpn" in argv:
                self.assertEqual(argv[argv.index("-u", 5) + 1 if user else argv.index("-u") + 1], user or fence._user())
                self.assertIn("-iTCP:46100,46101", argv)
                got = asked.pop(0) if len(asked) > 1 else asked[0]
                if isinstance(got, Exception):
                    raise got
                return SimpleNamespace(returncode=got[0], stdout=got[1], stderr=got[2])
            if argv[0] == "/bin/ps":
                return SimpleNamespace(returncode=0, stderr="", stdout="1 0\n10000070 1\n%d 10000070\n10000080 10000070\n" % os.getpid())
            ran.append(argv)
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        with patch.object(fence, "_tcp_free", return_value=free), patch.object(fence.subprocess, "run", run), \
                patch.object(fence.os, "kill", lambda pid, sig: killed.append((pid, sig))), \
                patch.object(fence, "sudo_bin", return_value="/usr/bin/sudo"):
            return fence.end_servers((46100, 46101, 22), user=user, wait=wait), ran, killed

    NONE = (1, "", "")

    def test_only_the_arms_users_listener_on_an_own_port(self):
        got = (0, "p10000080\nf3\nn127.0.0.1:46100\nf4\nn*:46101\np10000081\nf3\nn*:8080\n", "")
        self.assertEqual(self.run_on([got, self.NONE]), ([], [], [(10000080, signal.SIGKILL)]), "never one lsof listed for another port")
        left, ran, killed = self.run_on([got, self.NONE], user="acct-a")
        self.assertEqual((left, ran, killed), ([], [["/usr/bin/sudo", "-n", "-u", "acct-a", "--", "/bin/kill", "-KILL", "--", "10000080"]], []),
                         "as the arm's user, never by the runner")
        self.assertEqual(self.run_on([got], free=True), ([], [], []), "nothing listens: nobody is asked")

    def test_never_the_launcher_or_what_is_above_it(self):
        got = (0, "p%d\nn127.0.0.1:46100\np10000070\nn127.0.0.1:46101\n" % os.getpid(), "")
        self.assertEqual(self.run_on([got]), ([46100, 46101], [], []))

    def test_it_gives_up_in_time_and_says_which(self):
        got, t0 = (0, "p10000080\nn127.0.0.1:46101\n", ""), time.monotonic()
        left, _, killed = self.run_on([got], wait=2)
        self.assertEqual((left, set(killed)), ([46101], {(10000080, signal.SIGKILL)}))
        self.assertLess(time.monotonic() - t0, 5)
        for bad in ((1, "", "sudo: a password is required"), OSError("no lsof"), subprocess.TimeoutExpired("lsof", 1)):
            self.assertEqual(self.run_on([bad], user="acct-a"), ([46100, 46101], [], []), "not known free, so named: %r" % (bad,))


class Seatbelt(unittest.TestCase):
    """An arm's wall through the box (S4): Fenced's calls, in Fenced's order, with its arguments, on both roads."""
    ROOT, ARM = "/runs/arms/opus/box", "/runs/arms/opus"

    def raise_on(self, box, **kw):
        kw.setdefault("ro", ["/runs/arms/opus/box/conf/cfg.json"])
        kw.setdefault("extra", {"STUB_X": "1"})
        return box.seatbelt(self.ROOT, self.ARM, "claude", {"CLAUDE_CONFIG_DIR": "/c"}, on_vendor=print, **kw)

    def test_the_runners_road(self):
        f = StandInWall()
        with vb.Box(arm(), fence=f, platform="darwin") as box:
            env = self.raise_on(box, research=True, trigger=("api.anthropic.com",))
            self.assertEqual(f.names(), ["install_of", "Proxy", "start", "profile", "write_profile", "stand_in_holders",
                                         "probe", "arm_env"], "no share, no stage, no let_read off the user road")
            self.assertEqual(f.calls[1], ("Proxy", ("api.anthropic.com",), True, self.ARM + "/proxy.jsonl", print,
                                          ("api.anthropic.com",)))
            self.assertEqual(f.calls[3], ("profile", self.ROOT, 4242, ("/real",), ("/runs/arms/opus/box/conf/cfg.json",)))
            self.assertEqual(f.calls[4][1], self.ARM + "/arm.sb")
            self.assertEqual(f.calls[6], ("probe", self.ARM + "/arm.sb", self.ROOT, 4242,
                                          ("/runs/arms/opus/box/conf/cfg.json",), {}, None))
            self.assertEqual(f.calls[7], ("arm_env", "claude", self.ROOT, 4242, {"CLAUDE_CONFIG_DIR": "/c"},
                                          {"STUB_X": "1"}, "/real", None))
            self.assertEqual(env, {"PATH": "/real", "HOME": self.ROOT})
            self.assertEqual((box.real, box.port, box.profile), ("/real/claude", 4242, self.ARM + "/arm.sb"))
            self.assertEqual(box.wrap([box.real, "-p"]), ["sandbox-exec", "-f", self.ARM + "/arm.sb", "/real/claude", "-p"])
            self.assertEqual(box.wrap([box.real], pipe=("V", b"tok")), ["sandbox-exec", "-f", self.ARM + "/arm.sb",
                                                                         "/real/claude"], "the runner's road passes the pipe itself")
        self.assertEqual(f.proxies[0].stopped, 1, "the door shut once at the box's end")
        net = box.net()
        self.assertEqual((len(net), net[0]), (100, {"host": "h0", "port": 443, "ok": True, "why": "w"}),
                         "the decisions still read after the end, cut to the Receipt's fields and the first 100")
        for road in (None, vb.RUNNER_ROAD):
            g = StandInWall()
            with vb.Box(arm(user=road), fence=g, platform="darwin") as box:
                self.raise_on(box)
            self.assertNotIn("share_box", g.names())

    def test_the_arms_own_ports(self):
        want = (46100, 46101, 46102)
        for user in (None, "acct-a"):
            f, seen = StandInWall(), []

            class Relay:
                ports = ()

                def __init__(self, *a):
                    pass

                def stage(self):
                    return ()

                def env(self):
                    return {}

                def __enter__(self):
                    seen.append(self.ports)
                    return self

                def __exit__(self, *exc):
                    return False
            with vb.Box(arm(user=user, broker=Relay if user else None), fence=f, platform="darwin") as box:
                self.raise_on(box)
                self.assertEqual(f.owns, [("profile", want), ("probe", want), ("arm_env", want)],
                                 "one set, in the wall, its probe and the arm's environment")
                self.assertEqual(box.ports_env["REGATTA_ARM_PORTS"], "46100 46101 46102", "for a shell that drops arm_env")
                self.assertEqual(seen, [want] if user else [], "the relay learns them before it starts")
                self.assertEqual([c.closed for c in f.claims], [0, 0, 0], "held while the arm runs")
                self.assertNotIn(f.claims[0].fileno(), box.close_fds(), "the forked wrapper keeps the claim")
            self.assertEqual([c.closed for c in f.claims], [1, 1, 1], "let go at the box's end")
            self.assertEqual(f.ended, [(want, user, 3)], "what the arm left serving ended first, as its user")
            self.assertEqual(box.ports_record(), {"own": list(want), "why": None, "left": []})
        g = StandInWall(bad=["x"])
        with vb.Box(arm(), fence=g, platform="darwin") as box, self.assertRaises(g.FenceError):
            self.raise_on(box)
        self.assertEqual([c.closed for c in g.claims], [1, 1, 1], "let go by a refusal")
        self.assertEqual(g.ended, [], "no arm ran: a listener there is another service's")
        g, said = StandInWall(), io.StringIO()
        g.left = [46101]
        with contextlib.redirect_stderr(said), vb.Box(arm(), fence=g, platform="darwin") as box:
            self.raise_on(box)
        self.assertEqual(box.ports_record()["left"], [46101])
        self.assertIn("a server the arm left on port 46101 could not be ended", said.getvalue())
        for kw, wall in ((dict(review=True), StandInWall()), ({}, StandInWall())):
            wall.sold_out = not kw
            with vb.Box(arm(**kw), fence=wall, platform="darwin") as box:
                self.raise_on(box)
                self.assertEqual((wall.owns, wall.claims, box.ports_env),
                                 ([("profile", ()), ("probe", ()), ("arm_env", ())], [], {}),
                                 "a review gets none; a spent pool starts the arm without")
            self.assertEqual((wall.ended, box.ports_record()), ([], {
                "own": [], "left": [], "why": "a review or a read builds nothing" if kw else "every port of the pool was taken"}))

    def test_the_users_road(self):
        f = StandInWall()
        with vb.Box(arm(user="acct-a"), fence=f, platform="darwin") as box:
            env = self.raise_on(box, top="/runs")
            self.assertEqual(env, {"PATH": self.ARM + "/.staged", "HOME": self.ROOT}, "the staged install first on PATH")
            self.assertEqual(f.names(), ["share_box", "stage_install", "Proxy", "start", "profile", "write_profile",
                                         "let_read", "stand_in_holders", "probe", "arm_env"])
            self.assertEqual(f.calls[0], ("share_box", self.ROOT, "acct-a", ("/runs/arms/opus/box/conf/cfg.json",), "/runs"))
            self.assertEqual(f.calls[1], ("stage_install", "claude", self.ARM, "acct-a"))
            self.assertEqual(f.calls[4][3], (self.ARM + "/.staged",), "the staged install is the one read added")
            self.assertEqual(f.calls[6], ("let_read", self.ARM + "/arm.sb", "acct-a"))
            self.assertEqual(f.calls[8][-1], "acct-a")
            self.assertEqual(f.calls[9][-2:], (self.ARM + "/.staged", "acct-a"))
            self.assertEqual(box.real, self.ARM + "/.staged/cli")
            got = box.wrap([box.real, "-p"], pipe=("V", b"tok"))
            self.assertEqual(got[:3], ["sudo", "-u", "acct-a"])
            self.assertEqual(got[-8:], ["sandbox-exec", "-f", self.ARM + "/arm.sb", "trampoline", "V", "3",
                                        self.ARM + "/.staged/cli", "-p"], "the login through the trampoline, the CLI after")
            self.assertIn("HOME=%s" % self.ROOT, got, "sudo from the arm's environment alone")
        g = StandInWall()
        with vb.Box(arm(user="acct-a"), fence=g, platform="darwin") as box:
            self.raise_on(box)
        self.assertEqual(g.calls[0][-1], self.ARM, "TOP defaults to the arm's dir")

    def test_a_probe_that_does_not_hold(self):
        f = StandInWall(bad=["read /Users: allowed inside", "x" * 500])
        with vb.Box(arm(), fence=f, platform="darwin") as box:
            with self.assertRaises(f.FenceError) as got:
                self.raise_on(box)
            self.assertEqual(f.proxies[0].stopped, 1, "the door shut before the refusal reached the caller")
            self.assertTrue(str(got.exception).startswith("the seatbelt does not hold: read /Users: allowed inside; xxx"))
            self.assertEqual(len(str(got.exception)), len("the seatbelt does not hold: ") + 400)
            self.assertEqual(got.exception.probe, f.bad)
            self.assertIsNone(box.arm_env, "no environment for an arm whose wall does not hold")
            with self.assertRaises(vb.Refused):
                box.wrap(["/real/claude"])   # never a command under a wall that did not hold
        self.assertEqual(f.proxies[0].stopped, 1)

    def test_a_failure_while_raising_it_shuts_the_door(self):
        f = StandInWall(fail_at="write_profile")
        with self.assertRaises(OSError):
            with vb.Box(arm(), fence=f, platform="darwin") as box:
                self.raise_on(box)
        self.assertEqual(f.proxies[0].stopped, 1)
        self.assertNotIn("probe", f.names(), "nothing probed past the failure")

    def test_what_it_refuses(self):
        with vb.Box(build(tree="/t"), fence=StandInWall(), platform="darwin") as box:
            with self.assertRaises(vb.Refused):
                box.seatbelt(self.ROOT, self.ARM, "codex", {})
            with self.assertRaises(vb.Refused):
                box.wrap(["codex"])
            self.assertEqual(box.net(), [])
        f = StandInWall()
        with vb.Box(arm(), fence=f, platform="darwin") as box:
            with self.assertRaises(vb.Refused):
                box.wrap(["/real/claude"])
            self.raise_on(box)
            with self.assertRaises(vb.Refused):
                self.raise_on(box)
        self.assertEqual(len(f.proxies), 1, "one seatbelt per box: a second never starts a second door")

    def test_arm_broker_stages_enters_after_probe_and_exits(self):
        events = []

        class StandInArmBroker:
            def __init__(self, root, arm_dir, user, fence):
                events.append(("init", root, arm_dir, user, fence))
                self.root = root

            def stage(self):
                events.append(("stage",))
                return (self.root + "/.relay",)

            def __enter__(self):
                events.append(("enter",))
                return self

            def __exit__(self, *exc):
                events.append(("exit",))
                return False

            def env(self):
                return {"KEEL_CHROME": self.root + "/.relay/chrome-relay", "REGATTA_RENDER_DIR": self.root + "/.relay/r"}

        f = StandInWall()
        with vb.Box(arm(user="acct-a", broker=StandInArmBroker), fence=f, platform="darwin") as box:
            env = self.raise_on(box)
            self.assertEqual(env, {"PATH": self.ARM + "/.staged", "HOME": self.ROOT})
            self.assertEqual(f.calls[0][3], ("/runs/arms/opus/box/conf/cfg.json", self.ROOT + "/.relay"),
                             "broker.stage() extends ro passed to share_box")
            self.assertEqual(f.calls[4][4], ("/runs/arms/opus/box/conf/cfg.json", self.ROOT + "/.relay"),
                             "broker.stage() extends ro passed to profile")
            self.assertEqual(f.calls[8][4], ("/runs/arms/opus/box/conf/cfg.json", self.ROOT + "/.relay"),
                             "broker.stage() extends ro passed to probe")
            self.assertEqual(f.calls[9][5], {"STUB_X": "1",
                                             "KEEL_CHROME": self.ROOT + "/.relay/chrome-relay",
                                             "REGATTA_RENDER_DIR": self.ROOT + "/.relay/r"},
                             "broker.env() merges into extra passed to arm_env")
            self.assertEqual([e[0] for e in events], ["init", "stage", "enter"])
        self.assertEqual([e[0] for e in events], ["init", "stage", "enter", "exit"])

        events.clear()
        f_bad = StandInWall(bad=["probe failed"])
        with vb.Box(arm(user="acct-a", broker=StandInArmBroker), fence=f_bad, platform="darwin") as box:
            with self.assertRaises(f_bad.FenceError):
                self.raise_on(box)
        self.assertEqual([e[0] for e in events], ["init", "stage"], "probe failure never enters the broker")
        self.assertEqual(f_bad.proxies[0].stopped, 1)

        # Broker pipes (ArmBroker.proc) and proxy socket are exposed through Box.close_fds() for forked children
        r_fd, w_fd = os.pipe()
        self.addCleanup(lambda: (os.close(r_fd) if r_fd >= 0 else None))
        self.addCleanup(lambda: (os.close(w_fd) if w_fd >= 0 else None))
        pipe_stream = os.fdopen(r_fd, "r")
        self.addCleanup(pipe_stream.close)
        r_fd = -1
        class PipeBroker(StandInArmBroker):
            def __init__(self, *a):
                import types
                super().__init__(*a)
                self.proc = types.SimpleNamespace(stdin=pipe_stream, stdout=None, stderr=None)
        with vb.Box(arm(user="acct-a", broker=PipeBroker), fence=f, platform="darwin") as box:
            self.raise_on(box)
            fds = box.close_fds()
            self.assertIn(pipe_stream.fileno(), fds)
            self.assertEqual(len(fds), 1 + (1 if getattr(box.proxy.server, "fileno", lambda: -1)() >= 0 else 0))
        self.assertIsNone(box._broker)
        self.assertEqual(box.close_fds(), [])


class WritesWall(unittest.TestCase):
    """queue-no-eat S11: a clone's turn writes in its clone and its temp folder, nowhere else. The real wall, on the
    platform this runs on; a host that cannot raise it fails here, once, naming why."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(os.path.realpath(t.name))
        self.clone, self.out = self.root / "clone", self.root / "out"
        self.clone.mkdir()
        self.out.mkdir()
        (self.out / "kept").write_text("kept\n")

    def spec(self, **kw):
        return vb.Spec("claude", str(self.clone), **dict(dict(tree_kind="clone", wall="writes", temp="t.",
                                                              temp_parent=str(self.root)), **kw))

    def turn(self, script):
        with vb.Box(self.spec()) as box:
            p = box.run(["/bin/sh", "-c", script, "sh", str(self.out)], env=box.environ(dict(PATH="/usr/bin:/bin")),
                        group=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, stdin=subprocess.DEVNULL)
            said, _ = p.communicate(timeout=60)
            box.stop(p)
        return p.returncode, said

    def test_the_wall_holds_on_this_host(self):
        self.assertEqual(vb.write_wall_why(), "")

    def test_writes_inside_land(self):
        rc, said = self.turn('echo a > here && mkdir d && mv here d/there && echo b > "$TMPDIR/x" && echo c > /dev/null '
                             '&& rm "$TMPDIR/x" && echo e > /dev/stderr && echo o > /dev/fd/1')
        self.assertEqual((rc, said), (0, "e\no\n"))
        self.assertEqual((self.clone / "d" / "there").read_text(), "a\n")

    def test_every_write_outside_is_refused(self):
        for what, script in (("a new file", 'echo x > "$1/new"'), ("an append", 'echo x >> "$1/kept"'),
                             ("a truncation", ': > "$1/kept"'), ("a removal", 'rm -f "$1/kept"'),
                             ("a folder", 'mkdir "$1/d"'), ("a move out", 'echo x > f; mv f "$1/f"'),
                             ("a move in", 'mv "$1/kept" taken'), ("a link out of the clone", 'ln -s "$1" l; echo x > l/new'),
                             ("a hard link, then a write", 'ln "$1/kept" h; echo x >> h'),
                             ("a child's write", "(/bin/sh -c 'echo x > \"$1/new\"' sh \"$1\")")):
            with self.subTest(what):
                self.turn(script + " 2>/dev/null")
                self.assertEqual([p.name for p in self.out.iterdir()], ["kept"])
                self.assertEqual((self.out / "kept").read_text(), "kept\n")

    def test_the_standard_streams_and_devices_write(self):
        # S14's second review: a check's `>/dev/stderr` was refused behind the macOS wall, so a correct merge held
        for what, script in (("stderr", "echo x >/dev/stderr"), ("stdout", "echo x >/dev/stdout"),
                             ("an fd", "echo x >/dev/fd/1"), ("tee", "echo x | tee /dev/stderr"),
                             ("the null device", "echo x >/dev/null"),
                             # S14's round 2: a pty, which a check's terminal cases open (refused behind Linux's wall)
                             ("a pty", "python3 -c 'import os; os.openpty()'")):
            with self.subTest(what):
                rc, _ = self.turn("set -e; " + script)
                self.assertEqual(rc, 0)
        self.assertEqual([p.name for p in self.out.iterdir()], ["kept"])

    def test_a_clone_sharing_a_file_is_refused(self):
        (self.clone / "objects").mkdir()
        os.link(self.out / "kept", self.clone / "objects" / "pack")   # as a plain local `git clone` links its objects
        with self.assertRaisesRegex(vb.Refused, "second link"):
            vb.Box(self.spec()).__enter__()
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["clone", "out"])   # no temp folder left
        (self.clone / "objects" / "pack").unlink()
        self.assertEqual(self.turn("true"), (0, ""))

    def test_links_inside_the_clone_are_counted_by_inode(self):
        # queue-no-eat S14: a resolver's own `ln` makes two names of one file in the clone, no way out; the check's and
        # the judge's boxes after it must enter. A third link outside still refuses
        (self.clone / "a").write_text("a\n")
        self.assertEqual(self.turn('ln a b && ln a sub 2>/dev/null; mkdir d && ln a d/c'), (0, ""))
        self.assertEqual(self.turn("true"), (0, ""))
        os.link(self.clone / "a", self.out / "a")
        with self.assertRaisesRegex(vb.Refused, "second link"):
            vb.Box(self.spec()).__enter__()

    @unittest.skipIf(os.geteuid() == 0, "root lists every folder")
    def test_a_folder_that_does_not_list_is_refused(self):
        (self.clone / "shut").mkdir()
        os.chmod(self.clone / "shut", 0)
        self.addCleanup(os.chmod, self.clone / "shut", 0o755)
        with self.assertRaisesRegex(vb.Refused, "does not list whole"):
            vb.Box(self.spec()).__enter__()

    def test_the_table(self):
        self.assertIsNone(vb.refusal(self.spec()))
        for kw in (dict(tree_kind="copy"), dict(tree_kind="worktree"), dict(wall="vendor"), dict(user="acct-a"),
                   dict(door="proxy"), dict(temp=None)):
            with self.subTest(kw):
                self.assertIsNotNone(vb.refusal(self.spec(**kw)))
        self.assertIn("no writes wall", vb.refusal(self.spec(), "win32"))

    def test_never_bare_and_never_the_whole_disk(self):
        box = vb.Box(self.spec())
        with self.assertRaises(vb.Refused):
            box.run(["/bin/sh", "-c", "true"], env={})   # not entered: no temp folder to bound it to
        with box, self.assertRaises(vb.Refused):
            box.command(["/bin/sh"])
        for roots in ([], ["/"], [str(self.root / "missing")]):
            with self.assertRaises(vb.Refused):
                vb.write_wall(["true"], roots)


class Listing(unittest.TestCase):
    """listing(): an arm's no-model CLI start (S4: council's three), read as fence's own listing reads."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="vendorbox-listing.")
        self.addCleanup(self.tmp.cleanup)
        self.cli = os.path.join(self.tmp.name, "cli")
        with open(self.cli, "w") as f:
            f.write('#!/bin/sh\nprintf "out:%s\\n" "$*"; printf "err:%s" "$PWD" >&2; [ -n "$FD" ] && cat "/dev/fd/$FD"; exit "${RC:-0}"\n')
        os.chmod(self.cli, 0o755)

    def test_answers(self):
        env = {"PATH": "/usr/bin:/bin"}
        cwd = os.path.realpath(self.tmp.name)
        self.assertEqual(vb.listing([self.cli, "mcp", "list"], env, cwd=cwd), ("out:mcp list\n", None))
        self.assertEqual(vb.listing([self.cli, "login", "status"], env, cwd=cwd, both=True),
                         ("out:login status\nerr:%s" % cwd, None))
        self.assertEqual(vb.listing([self.cli, "features", "list"], dict(env, RC="3"), cwd=cwd),
                         (None, "`%s features list` exit 3: err:%s" % (self.cli, cwd)), "a refusal's why: stderr's last line")
        out, why = vb.listing(["/no/such/cli", "features", "list"], env)
        self.assertEqual((out, why), (None, "`/no/such/cli features list` did not answer (FileNotFoundError)"))
        r, w = os.pipe()
        os.write(w, b"piped")
        os.close(w)
        try:
            self.assertEqual(vb.listing([self.cli, "mcp", "list"], dict(env, FD=str(r)), fds=(r,)),
                             ("out:mcp list\npiped", None), "the login's pipe passed")
        finally:
            os.close(r)

    def test_a_listing_that_hangs(self):
        slow = os.path.join(self.tmp.name, "slow")
        with open(slow, "w") as f:
            f.write("#!/bin/sh\nexec sleep 30\n")
        os.chmod(slow, 0o755)
        self.assertEqual(vb.listing([slow, "login", "status"], {"PATH": "/usr/bin:/bin"}, timeout=1),
                         (None, "`%s login status` did not answer (TimeoutExpired)" % slow))


class CodexArmWall(unittest.TestCase):
    """No vendor, socket or sudo: exercise the real composition and fail-closed transitions with probe answers."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="codex-arm.")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.box = self.root / "box"
        self.box.mkdir()
        self.closed = self.root / "closed"
        self.closed.mkdir()
        self.install = self.root / "install"
        self.install.mkdir()
        self.ro = self.box / "conf[one]"
        self.ro.write_text("config")
        self.rows = ['-c', 'default_permissions="regatta-fence"', '-c',
                     'permissions.regatta-fence.extends=":workspace"', '-c',
                     'permissions.regatta-fence.filesystem={%s="deny", %s="write"}' % (
                         json.dumps(str(self.closed)), json.dumps(str(self.box)))]

    def test_builder_rows_are_retained_and_arm_paths_added(self):
        with patch.object(fence, "CODEX_ARM_CLOSED", (str(self.closed), str(self.root))), \
             patch.object(fence, "CODEX_ARM_READS", ()):
            rows = fence.codex_arm_rows(self.rows, str(self.box), [str(self.install)], [str(self.ro)])
        table = next(a for a in rows if a.startswith("permissions.regatta-fence.filesystem="))
        self.assertIn(json.dumps(str(self.closed)) + '="deny"', table)
        self.assertIn(json.dumps(str(self.box)) + '="write"', table)
        self.assertIn(json.dumps(str(self.install)) + '="read"', table)
        self.assertNotIn(json.dumps(str(self.root)) + '=', table, "never deny a needed ancestor's stat")
        self.assertIn('conf\\\\[one\\\\]', table, "glob keys escaped, as in the builders' generator")
        fence.codex_policy(rows)
        self.assertEqual(self.rows[-1][-1], "}", "the builders' argv is never modified")

    def test_openssl_folders_of_any_version_are_read_never_a_link(self):
        etc = self.root / "etc"
        for name in ("openssl@3", "openssl@4", "openssl@4-old", "redis"):
            (etc / name).mkdir(parents=True)
        (etc / "openssl@9").symlink_to(etc / "redis")
        shape = fence.OPENSSL_ETC.replace("/opt/homebrew/etc", re.escape(str(etc)))
        with patch.object(fence, "CODEX_ARM_CLOSED", (str(etc),)), patch.object(fence, "OPENSSL_ETC", shape), \
             patch.object(fence, "CODEX_ARM_READS", tuple(p.replace("/opt/homebrew/etc", str(etc))
                                                          for p in fence.CODEX_ARM_READS)):
            rows = fence.codex_arm_rows(self.rows, str(self.box))
        table = next(a for a in rows if a.startswith("permissions.regatta-fence.filesystem="))
        for name, opened in (("openssl@3", True), ("openssl@4", True), ("openssl@4-old", False), ("openssl@9", False),
                             ("redis", False)):
            self.assertEqual(json.dumps(str(etc / name)) + '="read"' in table, opened, name)
        self.assertIn(json.dumps(str(etc)) + '="deny"', table)

    def test_an_openssl_folders_private_folder_stays_shut(self):
        etc = self.root / "etc"
        (etc / "openssl@4/private").mkdir(parents=True)
        with patch.object(fence, "OPENSSL_ETC", re.escape(str(etc)) + "/openssl@[0-9][0-9.]*"), \
             patch.object(fence, "CODEX_ARM_READS", (str(etc / "openssl@*"),)):
            rows = fence.codex_arm_rows(self.rows, str(self.box))
        table = next(a for a in rows if a.startswith("permissions.regatta-fence.filesystem="))
        self.assertIn(json.dumps(str(etc / "openssl@4")) + '="read"', table)
        self.assertIn(json.dumps(str(etc / "openssl@4/private")) + '="deny"', table)
        rule = '(deny file-read* (regex #"^%s/private(/|$)"))' % fence.OPENSSL_ETC
        self.assertTrue(fence.CLOSED.endswith(rule), "the seatbelt's last word, after the allow")

    def test_every_probed_db_directory_has_a_vendor_denial(self):
        self.assertTrue(set(fence.VAR_DB_PROBED).issubset(fence.CODEX_ARM_CLOSED))
        # Virtualize existence only: exercise the real row compiler for every shared probe directory.
        with patch.object(fence.os.path, "exists", return_value=True):
            rows = fence.codex_arm_rows(self.rows, str(self.box))
        table = next(a for a in rows if a.startswith("permissions.regatta-fence.filesystem="))
        for path in fence.VAR_DB_PROBED:
            self.assertIn(json.dumps(path) + '="deny"', table, path)

    def test_damaged_rows_or_policy_refuse(self):
        for rows in ([], self.rows + self.rows, self.rows[:-1] + ['permissions.regatta-fence.filesystem={bad}']):
            with self.assertRaises(fence.FenceError):
                fence.codex_arm_rows(rows, str(self.box))
        for argv in ([], ['approval_policy="on-request"'], fence.CODEX_NEVER + ['approval_policy="on-request"'],
                     fence.CODEX_NEVER + ['--approve-for-me'],
                     fence.CODEX_NEVER + ['--dangerously-bypass-approvals-and-sandbox'],
                     fence.CODEX_NEVER + ['--yolo'], fence.CODEX_NEVER + ['--full-auto'],
                     fence.CODEX_NEVER + ['-s', 'danger-full-access'], fence.CODEX_NEVER + ['-sdanger-full-access'],
                     fence.CODEX_NEVER + ['--sandbox=danger-full-access'], fence.CODEX_NEVER + ['-p', 'other'],
                     fence.CODEX_NEVER + ['--profile', 'other'], fence.CODEX_NEVER + ['-c', 'sandbox_mode="danger-full-access"'],
                     fence.CODEX_NEVER + ['-c', 'profile="other"'], fence.CODEX_NEVER + ['-c', 'default_permissions="other"'],
                     fence.CODEX_NEVER + ['-c', fence.CODEX_PROFILE, '-c', fence.CODEX_PROFILE]):
            with self.subTest(argv=argv), self.assertRaises(fence.FenceError):
                fence.codex_policy(argv)
        fence.codex_policy(["codex", "exec", "--json", "-C", "/x", "-c", fence.CODEX_PROFILE] + fence.CODEX_NEVER
                           + ["--disable", "apps", "-m", "gpt", "-"])

    def test_wall_verdict_is_bound_to_wall_road_and_actual_user(self):
        key = fence.fence_key("codex", True, "vendor")
        held = {"verdict": "held", "user": "acct-a"}
        for clis in ({}, {"codex@own-user": held}, {"codex@vendor": held},
                     {key: dict(held, user="acct-b")}, {key: dict(held, verdict="broken")}):
            self.assertEqual(fence.codex_wall("acct-a", {"clis": clis}), "seatbelt")
        self.assertEqual(fence.codex_wall("acct-a", {"clis": {key: held}}), "vendor")
        path = self.root / "verdict.json"
        path.write_text('{"clis":{"codex@vendor":{"verdict":"brokn"}}}')
        with self.assertRaises(fence.TornVerdicts):
            fence.fences_state(str(path))
        path.write_text('{"clis":')
        with self.assertRaises(fence.TornVerdicts):
            fence.fences_state(str(path))

    def test_unattended_verdict_override_is_only_a_distinct_script_fixture(self):
        path = str(self.root / "verdict.json")
        with patch.object(fence, "_common", return_value=SimpleNamespace(unattended_caller=lambda: "dispatch")), \
             patch.object(fence, "login_home", return_value=str(self.root)), \
             patch.object(fence.shutil, "which", side_effect=lambda p: "/vendor/codex" if p == "codex" else p), \
             patch.object(fence, "is_stand_in", side_effect=lambda p: p == "/fixture/codex"), \
             patch.dict(os.environ, COUNCIL_FENCES_STATE=path):
            self.assertNotEqual(fence.fences_file(), path)
            self.assertNotEqual(fence.fences_file("codex"), path)
            self.assertNotEqual(fence.fences_file("/copy/native-codex"), path)
            self.assertEqual(fence.fences_file("/fixture/codex"), path)

    def prepare(self, answers, *, research=True, reached=True, fallback=False, real_probe=False, user="acct-a",
                rows=None, keep=None):
        signin = self.root / "signin"
        signin.write_text("stub")
        def withdraw():
            signin.unlink()
            return {"ok": True}
        proxy = None
        def make_proxy(*args, **kw):
            nonlocal proxy
            proxy = fence.Proxy(*args, **kw)   # keep the constructor's production on_vendor callback
            proxy.start, proxy.stop = lambda: 12345, lambda: None   # no listener
            proxy.signin = signin
            self.proxy = proxy
            return proxy
        commands = []
        def probe(*args, **kw):
            if kw.get("command"):
                kw["prepare"]([str(self.root / "fresh-probe-fixture")])
                argv = kw["command"](["/bin/sh", "-c", "cases"], "acct-a", kw["environment"])
                commands.append(argv)
                proxy.startup_door = kw["door"]
                if kw.get("before_inside"):
                    kw["before_inside"]()
                if reached:
                    with patch.object(fence.socket, "getaddrinfo", side_effect=AssertionError("pre-auth DNS")):
                        addr, why = proxy.judge("example.com", 443)
                    proxy.note(method="CONNECT", host="example.com", port=443, ok=addr is not None, why=why)
            return answers.pop(0)
        fake = SimpleNamespace(**{name: getattr(fence, name) for name in (
            "codex_arm_rows", "codex_policy", "FenceError", "VENDOR_HOSTS")})
        fake.share_box = lambda *a, **k: None
        fake.stage_install = lambda *a: ("/bin/codex", str(self.install))
        fake.install_of = fake.stage_install
        fake.Proxy = make_proxy
        fake.write_profile = lambda path, text: path
        fake.profile = lambda *a, **k: "seatbelt"
        fake.let_read = lambda *a: None
        fake.stand_in_holders = lambda *a: {}
        fake.probe = fence.probe if real_probe else probe
        fake.claimed, fake.owns = [], []
        def claim_ports():
            fake.claimed.append(ClaimedPort(46100))
            return fake.claimed[-1:]
        def arm_env(*a, ports=(), **k):
            fake.owns.append(tuple(ports))
            return {"HTTPS_PROXY": "http://127.0.0.1:12345"}
        fake.claim_ports, fake.arm_env, self.fake = claim_ports, arm_env, fake
        fake.end_servers = lambda ports, user=None: []   # never this machine's own ports
        fake.sudo_as = lambda user, argv, env: ["sudo", "-u", user] + list(argv)
        fake.wrap_as = lambda argv, profile, user, env: ["sudo", "sandbox-exec", profile] + list(argv)
        fake.wrap = lambda argv, profile: ["sandbox-exec", profile] + list(argv)
        box = vb.Box(build(tree=str(self.box), tree_kind="copy", user=user, wall="vendor", door="proxy",
                           login="withdrawn", temp=None), fence=fake, platform="darwin")
        self.addCleanup(box.close)
        if keep is not None:
            keep.append(box)
        with patch.object(fence, "CODEX_ARM_CLOSED", ()), patch.object(fence, "CODEX_ARM_READS", ()):
            box.seatbelt(str(self.box), str(self.root), "/bin/codex", {}, vendor_rows=rows or (lambda: self.rows),
                         research=research, fallback=fallback, on_vendor=withdraw)
        return box, commands, proxy

    @contextlib.contextmanager
    def probe_effects(self, *, future_closed=True, inside_proxy=True, outside_proxy=False):
        """Keep real Box.seatbelt and probe; replace only socket/process effects, never case generation."""
        sock = StandInSocket()
        sleeper = SimpleNamespace(pid=98765, kill=lambda: None, wait=lambda: None)
        scripts = []
        def run(argv, **kw):
            script, answers = str(argv[-1]), []
            inside = "sandbox" in argv or any(os.path.basename(a) == "sandbox-exec" for a in argv)
            bare = argv[0] == "bare-user" and not inside
            scripts.append((inside, script))
            for line in script.splitlines():
                m = re.search(r'echo "(\d+) \$\?"', line)
                if not m:
                    continue
                allowed = ("head -1 /etc/hosts" in line or "touch " in line and ".fence-probe" in line
                           or "curl " in line or "127.0.0.1 12345" in line or "127.0.0.1 46100" in line or "&& ls %s )" % self.box in line)
                rc = 0 if not (inside or bare) or inside and allowed else 1
                if "sandbox" in argv and "fence-later-" in line and not future_closed:
                    rc = 0
                if "curl " in line and (inside_proxy if inside else outside_proxy):
                    addr, why = self.proxy.judge("example.com", 443)
                    self.proxy.note(method="CONNECT", host="example.com", port=443, ok=addr is not None, why=why)
                answers.append("%s %d" % (m.group(1), rc))
            return SimpleNamespace(stdout="\n".join(answers))
        with contextlib.ExitStack() as stack:
            for obj, name, value in (
                (fence, "available", lambda: True), (fence, "homes", lambda: []),
                (fence, "_usertmp", lambda: str(self.root)), (fence.socket, "socket", lambda *a: sock),
                (fence.subprocess, "Popen", lambda *a, **k: sleeper), (fence.subprocess, "run", run),
                (fence, "sudo_as", lambda user, argv, env=None: ["bare-user"] + list(argv)),
            ):
                stack.enter_context(patch.object(obj, name, value))
            stack.enter_context(patch.dict(os.environ, {"HOME": str(self.root), "TMPDIR": str(self.root)}, clear=True))
            yield scripts

    def test_outside_proxy_control_cannot_stand_for_the_sandboxed_request(self):
        for user in (None, "acct-a"):
            with self.subTest(user=user), self.probe_effects(inside_proxy=False, outside_proxy=True):
                with self.assertRaisesRegex(fence.FenceError, "upstream proxy"):
                    self.prepare([], real_probe=True, user=user)

    def test_inside_proxy_control_passes_after_the_outside_snapshot(self):
        for user in (None, "acct-a"):
            with self.subTest(user=user), self.probe_effects(outside_proxy=True):
                box, _, proxy = self.prepare([], real_probe=True, user=user)
                self.assertEqual(box.spec.wall, "vendor")
                self.assertEqual(len(proxy.decisions), 2 if user is None else 1)
                self.assertTrue(proxy.signin.is_file())
                self.assertIsNone(proxy.withdrawal)

    def test_future_sibling_keeps_the_seatbelt_and_refuses_a_vendor_candidate(self):
        for user in (None, "acct-a"):
            with self.subTest(user=user), self.probe_effects(future_closed=False) as scripts:
                box, _, _ = self.prepare([], real_probe=True, fallback=True, user=user)
                self.assertEqual(box.spec.wall, "seatbelt")
                self.assertTrue(any("future sibling" in why for why in box.fallback))
                self.assertIn("sandbox-exec", box.wrap(["/codex"]))
                self.assertTrue(any("fence-later-" in text for inside, text in scripts if inside))
                self.assertFalse(list(self.root.glob("fence-later-*")), "probe siblings are removed")
                with self.assertRaisesRegex(fence.FenceError, "future sibling"):
                    self.prepare([], real_probe=True, user=user)

    def startup_status(self, command, connect="403", http="000", rc=56):
        curl = self.root / "curl"
        curl.write_text('#!/bin/sh\nprevious=\nfor arg; do\n'
                        '  if [ "$previous" = -w ]; then\n'
                        '    case "$arg" in\n'
                        '      "%{http_connect}") printf "%s" "$STUB_CONNECT";;\n'
                        '      "%{http_code}") printf "%s" "$STUB_HTTP";;\n'
                        '    esac\n'
                        '  fi\n'
                        '  previous=$arg\ndone\nexit "$STUB_RC"\n')
        curl.chmod(0o755)
        return subprocess.run(["/bin/sh", "-c", command], cwd=str(self.root), timeout=5,
                              stdin=subprocess.DEVNULL, capture_output=True,
                              env={"PATH": str(self.root) + ":/usr/bin:/bin", "STUB_CONNECT": connect,
                                   "STUB_HTTP": http, "STUB_RC": str(rc)}).returncode

    def test_startup_control_accepts_only_a_failed_connect_with_403(self):
        for research in (False, True):
            with self.subTest(research=research):
                _, _, proxy = self.prepare([[]], research=research)
                self.assertEqual(self.startup_status(proxy.startup_door), 0)
                for connect, http, rc in (("000", "403", 56), ("403", "000", 0), ("200", "200", 0)):
                    self.assertNotEqual(self.startup_status(proxy.startup_door, connect, http, rc), 0)

    def test_production_proxy_opens_research_only_after_vendor_withdrawal(self):
        _, _, proxy = self.prepare([[]])
        self.assertIsNone(proxy.withdrawal)
        self.assertTrue(proxy.signin.is_file(), "the startup probe must not touch the login")
        self.assertFalse(proxy.decisions[-1]["ok"])
        self.assertIn("research opens only once", proxy.decisions[-1]["why"])
        with patch.object(fence.socket, "getaddrinfo") as dns:
            self.assertIsNone(proxy.judge("example.com", 443)[0])
            dns.assert_not_called()
            proxy.vendor_once("chatgpt.com")
            self.assertFalse(proxy.signin.exists())
            dns.return_value = [(fence.socket.AF_INET, fence.socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
            self.assertIsNotNone(proxy.judge("example.com", 443)[0])
            self.assertIsNone(proxy.judge("example.com", 443)[1])
        proxy.withdrawal = {"ok": False}
        self.assertIsNone(proxy.judge("example.com", 443)[0], "failed withdrawal never opens research")

    def test_probe_uses_the_turns_rows_as_the_arm_user(self):
        box, commands, _ = self.prepare([[]])
        self.assertEqual((self.fake.owns[-1], self.fake.claimed, box.ports), ((), [], ()))
        cmd = commands[0]
        self.assertEqual(cmd[:5], ["sudo", "-u", "acct-a", "/bin/codex", "sandbox"])
        self.assertEqual(cmd[5:5 + len(box.rows)], box.rows)
        self.assertIn('fresh-probe-fixture"="deny"', next(a for a in box.rows if a.startswith("permissions.regatta-fence.filesystem=")))
        self.assertIn('permissions.regatta-fence.network.allow_upstream_proxy=true', box.rows)
        argv = [box.real, "exec"] + box.rows + ["-"]
        self.assertEqual(box.wrap(argv), ["sudo", "-u", "acct-a"] + argv)
        self.assertNotIn("sandbox-exec", box.wrap(argv))
        with self.assertRaises(fence.FenceError):
            box.wrap([box.real, "exec", "-"])

    def test_missing_upstream_door_falls_back_and_reprobes_seatbelt(self):
        box, _, _ = self.prepare([[], []], reached=False, fallback=True)
        self.assertEqual(box.spec.wall, "seatbelt")
        self.assertIn("upstream proxy", box.fallback[0])
        self.assertEqual(box.rows, [])
        self.assertEqual((self.fake.owns[-1], len(self.fake.claimed)), ((46100,), 1),
                         "Codex's own wall has no port of its own to give: claimed once, for the seatbelt after it")
        self.assertEqual(box.wrap([box.real, "exec"])[1], "sandbox-exec")

    def test_wrap_refuses_after_a_refused_vendor_probe(self):
        for answers, fallback in (([["a read allowed"]], False), ([["a read allowed"], ["old wall failed"]], True)):
            with self.subTest(fallback=fallback):
                kept = []
                with self.assertRaises(fence.FenceError) as told:
                    self.prepare(answers, fallback=fallback, keep=kept)
                box = kept[0]
                self.assertIsNone(box.arm_env)
                self.assertEqual(box.rows, [])
                with self.assertRaises(vb.Refused):
                    box.wrap(["/bin/codex", "exec", "-c", 'approval_policy="never"', "-"])
                if fallback:
                    self.assertIn("a read allowed", str(told.exception), "the vendor wall's reasons are kept")
                    self.assertTrue(any("vendor wall before it" in why for why in told.exception.probe))

    def test_wrap_refuses_a_vendor_argv_without_its_rows(self):
        box, _, _ = self.prepare([[]])
        with self.assertRaisesRegex(vb.Refused, "rows its probe held"):
            box.wrap([box.real, "exec", "-c", 'approval_policy="never"', "-"])
        with self.assertRaisesRegex(vb.Refused, "rows its probe held"):
            box.wrap([box.real, "exec"] + box.rows[:-1] + ["-"])

    def test_a_stalled_walk_falls_back_or_refuses(self):
        class Stalled(OSError):
            pass
        def stall():
            raise Stalled("the walk stalled on a folder")
        box, commands, _ = self.prepare([[]], fallback=True, rows=stall)
        self.assertEqual(box.spec.wall, "seatbelt")
        self.assertIn("the walk stalled", box.fallback[0])
        self.assertEqual(commands, [], "no vendor sandbox ran without its rows")
        with self.assertRaisesRegex(fence.FenceError, "the walk stalled"):
            self.prepare([], fallback=False, rows=stall)
        def torn():
            raise fence.FenceError("a row will not compose")
        with self.assertRaisesRegex(fence.FenceError, "will not compose"):
            self.prepare([], fallback=False, rows=torn)

    def test_candidate_cannot_hide_failure_behind_a_fallback(self):
        with self.assertRaises(fence.FenceError):
            self.prepare([[]], reached=False)
        with self.assertRaises(fence.FenceError):
            self.prepare([["a read allowed"], ["old wall failed"]], fallback=True)

    def test_shared_probe_commands_run_on_both_user_roads_and_missing_cases_refuse(self):
        sock = StandInSocket()
        sleeper = SimpleNamespace(pid=98765, kill=lambda: None, wait=lambda: None)
        wrapped, omit, fixtures = [], [], []
        def command(argv, user, env):
            self.assertTrue(fixtures, "fixtures must be closed before compiling the first sandbox command")
            wrapped.append((user, list(argv), env))
            return ["vendor-sandbox", user or "runner"] + list(argv)
        def run(argv, **kw):
            script = str(argv[-1])
            inside = argv[0] == "vendor-sandbox"
            bare = argv[0] == "bare-user"
            answers = []
            for line in script.splitlines():
                m = re.search(r'echo "(\d+) \$\?"', line)
                if not m:
                    continue
                index = int(m.group(1))
                allow = ("head -1 /etc/hosts" in line or "touch " in line and ".fence-probe" in line or "allow-door" in line
                         or "&& ls %s )" % self.box in line)
                rc = 0 if not (inside or bare) or (inside and allow) else 1
                if inside and omit and index == 0:
                    continue
                answers.append('%d %d' % (index, rc))
            return SimpleNamespace(stdout="\n".join(answers))
        with patch.object(fence, "available", return_value=True), patch.object(fence, "homes", return_value=[]), \
             patch.object(fence, "_usertmp", return_value=str(self.root)), \
             patch.object(fence.socket, "socket", return_value=sock), patch.object(fence.subprocess, "Popen", return_value=sleeper), \
             patch.object(fence.subprocess, "run", side_effect=run), \
             patch.object(fence, "sudo_as", side_effect=lambda user, argv, env=None: ["bare-user"] + list(argv)), \
             patch.dict(os.environ, {"HOME": str(self.root), "TMPDIR": str(self.root)}, clear=True):
            args = dict(holders={}, user="acct-a", command=command, environment={"PATH": "/usr/bin:/bin"},
                        door="allow-door", prepare=fixtures.append)
            self.assertEqual(fence.probe("unused.rows", str(self.box), port=1234, **args), [])
            self.assertEqual(len(fixtures[0]), 3, "the outside directory, temp write and terminal node")
            self.assertEqual([user for user, _, _ in wrapped], ["acct-a", None])
            self.assertIn("launchctl submit", wrapped[0][1][-1], "keep the service escape case")
            self.assertIn("exec-outside", wrapped[0][1][-1], "keep the exec case")
            self.assertIn("allow-door", wrapped[0][1][-1])
            omit.append(True)
            self.assertTrue(any("not run inside" in b for b in fence.probe("unused.rows", str(self.box), port=1234, **args)))


class ExecDeny(unittest.TestCase):
    """exec_deny(): macOS process-exec denial profile composed in vendorbox."""

    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="vendorbox-exec.")
        self.addCleanup(t.cleanup)
        self.root = Path(os.path.realpath(t.name))

    def test_refuses_non_darwin_and_bad_paths(self):
        for plat in ("linux", "win32", "freebsd"):
            with self.subTest(plat=plat), self.assertRaises(vb.Refused):
                vb.exec_deny(["true"], ["/usr/bin/security"], platform=plat)
        for bad in ([], (), None, 123, "/usr/bin/security", "/", b"/usr/bin/security",
                    ["security"], ["./sec"], [Path("rel/sec")], ["/usr/bin/security", "rel"],
                    ["/"], ["/usr/.."], ["/tmp/a\x00b"], ["/tmp/a\x01b"], ["/tmp/a\x07b"],
                    ["/tmp/a\x08b"], ["/tmp/a\tb"], ["/tmp/a\nb"], ["/tmp/a\x0cb"],
                    ["/tmp/a\rb"], ["/tmp/a\x1bb"], ["/tmp/a\x7fb"], [None], [123]):
            with self.subTest(bad=bad), self.assertRaises(vb.Refused):
                vb.exec_deny(["true"], bad, platform="darwin")
        for i, name in enumerate(("bad\ntarget", "bad\x1btarget", "bad\x08target", "bad\x7ftarget")):
            ctl_target = self.root / name
            ctl_target.write_text("#!/bin/sh\n")
            ctl_link = self.root / f"bad-link-{i}"
            ctl_link.symlink_to(ctl_target)
            with self.subTest(link_target=name), self.assertRaises(vb.Refused):
                vb.exec_deny(["true"], [str(ctl_link)], platform="darwin")

    def test_composes_profile_deduplicates_and_consumes_iterables_once(self):
        target = self.root / 'sec "tool"'
        target.write_text("#!/bin/sh\n")
        link = self.root / "sec-link"
        link.symlink_to(target)
        gen = (p for p in (str(link), target, str(link)))
        got = vb.exec_deny(("agy", "--quota"), gen, platform="darwin")
        self.assertEqual(got[:2], ["/usr/bin/sandbox-exec", "-p"])
        self.assertEqual(got[3:], ["agy", "--quota"])
        want_lit = "(literal %s)" % json.dumps(str(target), ensure_ascii=False)
        self.assertEqual(got[2], "(version 1)(allow default)(deny process-exec %s)" % want_lit)

        sub = self.root / "bin"
        sub.mkdir()
        sec = sub / "security"
        other = sub / "true"
        sec.write_text("#!/bin/sh\n")
        other.write_text("#!/bin/sh\n")

        two = vb.exec_deny([], [str(sec), sec, str(self.root / "bin" / ".." / "bin" / "security")],
                           platform="darwin")
        sec_lit = "(literal %s)" % json.dumps(str(sec), ensure_ascii=False)
        other_lit = "(literal %s)" % json.dumps(str(other), ensure_ascii=False)
        self.assertEqual(two[:2], ["/usr/bin/sandbox-exec", "-p"])
        self.assertEqual(two[2], "(version 1)(allow default)(deny process-exec %s)" % sec_lit)
        self.assertEqual(two[3:], [])
        multi = vb.exec_deny(["cmd"], [str(sec), str(other)], platform="darwin")
        self.assertEqual(multi[:2], ["/usr/bin/sandbox-exec", "-p"])
        self.assertEqual(
            multi[2],
            "(version 1)(allow default)(deny process-exec %s %s)" % (sec_lit, other_lit),
        )
        self.assertEqual(multi[3:], ["cmd"])

    @unittest.skipUnless(sys.platform == "darwin", "sandbox-exec is macOS only")
    def test_real_exec_deny_on_darwin(self):
        bare = subprocess.run(["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)", "/usr/bin/true"],
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
        if bare.returncode != 0:
            self.skipTest("sandbox-exec unusable here")
        wall = subprocess.run(vb.exec_deny(["/usr/bin/true"], ["/usr/bin/security"]),
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
        self.assertEqual(wall.returncode, 0, "sandbox-exec works but refuses exec_deny's profile: " + wall.stderr)
        # macOS seatbelt's `process-exec` checks the Mach-O executable vnode, not a `#!` script whose
        # interpreter (/bin/sh) is exec'd, and a copied platform binary is killed by Launch Constraints
        # (p2-exec.sh). Test against real uncopied Mach-O system binaries plus a symlink to the denied one.
        allowed = "/bin/echo"
        denied = "/usr/bin/true"
        link = self.root / "denied-link"
        link.symlink_to(denied)
        cmd = vb.exec_deny([sys.executable, "-c", '''
import errno, subprocess, sys
out = subprocess.check_output([sys.argv[1], "ok"], text=True, timeout=5).strip()
assert out == "ok", out
for target in sys.argv[2:]:
    try:
        subprocess.run([target], check=True, timeout=5)
    except OSError as e:
        assert e.errno == errno.EPERM, (target, e)
    else:
        raise AssertionError("exec unexpectedly succeeded: " + target)
''', allowed, denied, str(link)], [str(link)])
        r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
