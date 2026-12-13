#!/usr/bin/env python3
"""Builder kicks: a node's ssh road and local sudo relay, with no real ssh, sudo or user manager.
Run by test_queue.sh; every config read and receiver exec uses a scratch folder or a mock."""
import argparse
from contextlib import redirect_stdout
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


class BuilderKick(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(__file__).resolve().parents[3]
        cls.bin = cls.root / "modules/wharf-runs/bin"
        os.environ.update(HOME=cls.tmp.name, REGATTA_CONFIG=cls.tmp.name)
        loader = importlib.machinery.SourceFileLoader("builder_kick_queue", str(cls.bin / "dispatch-queue"))
        cls.q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(cls.q)
        cls.k = cls.q.kl()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.base = Path(self.scratch.name)
        self.cfg = self.base / "config"
        self.cfg.mkdir()
        self.env = patch.dict(os.environ, HOME=str(self.base), REGATTA_CONFIG=str(self.cfg),
                              DISPATCH_HOST="buildbox-agent")
        self.env.start()
        os.environ.pop("DISPATCH_SUDO", None)   # the suites' stand-in; these cases judge the default
        self.addCleanup(self.env.stop)
        self.q.common.CONFIG = self.cfg
        self.write("wharf-runs/kick-roads", "buildbox-agent:ssh\n")
        self.write("wharf-runs/kick-ssh", "buildbox-agent:buildbox-ssh\n")
        self.pl = {"kick": 1, "from": "laptop", "full": ["laptop"]}

    def write(self, key, value):
        p = self.cfg / key
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(value)

    def test_builder_ssh_uses_parent_but_shared_alias_reader_does_not(self):
        for vendor in self.k.BUILDERS:
            peer = "buildbox-agent-" + vendor
            self.assertEqual(self.k.roads_for(peer, "laptop"), (["ssh"], "derived"))
            self.assertTrue(self.k.reached(peer))
            self.assertIsNone(self.k.ssh_alias(peer))   # hail and placement gain no builder login
            with patch.object(self.k.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run:
                self.assertTrue(self.k.road_ssh(peer, self.pl)[0])
            args = run.call_args.args[0]
            self.assertEqual(args[-2], "buildbox-ssh")
            self.assertIn('--claim --full laptop --from laptop', args[-1])
            self.assertNotIn(vendor, args[-1])   # no login or special payload sent over ssh

    def test_none_switch_and_other_suffixes_do_not_inherit(self):
        peer = "buildbox-agent-codex"
        self.write("wharf-runs/kick-roads", "buildbox-agent:none\n")
        self.assertFalse(self.k.reached(peer))
        self.assertEqual(self.k.roads_for(peer, "laptop")[0], [])
        self.write("wharf-runs/kick-roads", "buildbox-agent:ssh\nbuildbox-agent-codex:none\n")
        self.assertFalse(self.k.reached(peer))
        self.assertEqual(self.k.roads_for(peer, "laptop")[0], [])
        for peer in ("buildbox-agent-unknown", "buildbox-agent-codex-extra", "buildbox-codex"):
            self.assertIsNone(self.k.ssh_target(peer)[0])
        (self.cfg / self.k.ROADS_KEY).unlink()
        self.assertFalse(self.k.reached("buildbox-agent-antigravity"))

    def test_direct_alias_wins_and_roads_lists_builder_features(self):
        self.write("wharf-runs/features", "buildbox-agent-codex:codex\nbuildbox-agent-antigravity:agy\n")
        with patch.object(self.k, "listener_loaded", return_value=False), \
                patch.object(self.k, "press_ready", return_value="unavailable"):
            lines = self.k.roads_lines("laptop", "fixture-launchctl")
        self.assertIn("buildbox-agent-codex:ssh", lines)
        self.assertIn("buildbox-agent-antigravity:ssh", lines)
        self.write("wharf-runs/ssh", "buildbox-agent-codex:direct-builder\n")
        self.assertEqual(self.k.ssh_target("buildbox-agent-codex"), ("direct-builder", "buildbox-agent-codex"))

    def test_one_kick_per_receiver(self):
        # a plain entry eligible for the node and both builder rows sends one kick, on the node's own row
        self.write("wharf-runs/kick-roads", "")
        rows = ["buildbox-agent", "buildbox-agent-antigravity", "buildbox-agent-codex"]
        self.assertEqual(self.k.receiver_groups(rows, "laptop"), [("buildbox-agent", rows)])
        calls = []
        with patch.object(self.k, "kick_peer", side_effect=lambda p, *a: calls.append(p) or "ssh"), \
                patch.object(self.k, "log") as log:
            got = self.k.kick(rows, "laptop", ["laptop"])
        self.assertEqual(calls, ["buildbox-agent"])
        self.assertEqual(got, {r: "ssh" for r in rows})
        self.assertEqual(log.call_count, 2)
        # without the node among the peers, the two builder rows still share one kick
        self.assertEqual(self.k.receiver_groups(rows[1:], "laptop"), [(rows[1], rows[1:])])
        # a builder row whose own line says none keeps its own (no road) verdict, never folded into its node's kick
        self.write("wharf-runs/kick-roads", "buildbox-agent-codex:none\n")
        self.assertEqual(self.k.receiver_groups(rows, "laptop"),
                         [("buildbox-agent", rows[:2]), ("buildbox-agent-codex", [rows[2]])])
        # a builder row whose own line names another road is kicked as itself, never folded: its orca or sheep
        # road reaches its own receiver, which never relays, so a sibling's verdict must not ride on it
        for line in ("buildbox-agent-antigravity: orca\n", "buildbox-agent-antigravity: sheep, ssh\n"):
            self.write("wharf-runs/kick-roads", line)
            self.assertEqual(self.k.receiver_groups(rows[1:], "laptop"), [(rows[1], [rows[1]]), (rows[2], [rows[2]])])
        self.write("wharf-runs/kick-roads", "buildbox-agent: ssh\nbuildbox-agent-codex: sheep, ssh\n")
        self.assertEqual(self.k.receiver_groups(rows, "laptop"),
                         [("buildbox-agent", rows[:2]), ("buildbox-agent-codex", [rows[2]])])
        # a row with its own alias is its own receiver
        self.write("wharf-runs/kick-roads", "")
        self.write("wharf-runs/kick-ssh", "buildbox-agent:buildbox-ssh\nbuildbox-agent-codex:codex-ssh\n")
        self.assertEqual(self.k.receiver_groups(rows, "laptop"),
                         [("buildbox-agent", rows[:2]), ("buildbox-agent-codex", [rows[2]])])

    def test_node_relays_as_each_builder_with_clean_environment(self):
        # Node receivers need no outgoing kick config (NEVER_ON_NODE).
        (self.cfg / self.k.ROADS_KEY).unlink()
        (self.cfg / self.k.KICK_SSH_KEY).unlink()
        users = {v: SimpleNamespace(pw_uid=os.getuid() + i + 1, pw_dir=str(self.base / v))
                 for i, v in enumerate(self.k.BUILDERS)}
        heard = SimpleNamespace(returncode=0, stdout="kick heard; the sweep started\n", stderr="")
        with patch.object(self.k.sys, "platform", "linux"), \
                patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name="deckhand")), \
                patch("pwd.getpwnam", side_effect=users.__getitem__), \
                patch.object(self.k.subprocess, "run", return_value=heard) as run, \
                patch.object(self.k, "log") as log:
            got = self.k.kick_builders("buildbox-agent", self.pl)
        self.assertEqual(got, {"buildbox-agent-antigravity": True, "buildbox-agent-codex": True})
        self.assertEqual(run.call_count, 2)
        for call in run.call_args_list:
            args = call.args[0]
            vendor = args[3]
            self.assertEqual(args[:8], ["/usr/bin/sudo", "-n", "-u", vendor, "-H", "/usr/bin/env", "-i",
                                       "HOME=" + users[vendor].pw_dir])
            self.assertEqual(args[-8:], ["buildbox-agent-" + vendor, "deckhand", self.k.BUILDERS[vendor],
                                        "--claim", "--full", "laptop", "--from", "laptop"])
            self.assertEqual(call.kwargs["cwd"], "/")
            self.assertEqual(call.kwargs["stdin"], subprocess.DEVNULL)
            self.assertEqual(call.kwargs["timeout"], 10)
            self.assertNotIn("REGATTA_CONFIG=", " ".join(args))
            self.assertNotIn("DISPATCH_HOST=", " ".join(args))
        self.assertEqual(log.call_count, 2)
        self.assertFalse((self.cfg / self.k.ROADS_KEY).exists())
        self.assertFalse((self.cfg / self.k.KICK_SSH_KEY).exists())

    def test_builder_and_macos_never_relay(self):
        with patch.object(self.k.sys, "platform", "darwin"), patch("pwd.getpwnam") as lookup:
            self.assertEqual(self.k.kick_builders("buildbox-agent", self.pl), {})
            lookup.assert_not_called()
        self.write("wharf-runs/only", "codex\n")
        self.write("wharf-runs/builder-source", json.dumps({"owner": "deckhand"}))
        with patch.object(self.k.sys, "platform", "linux"), patch("pwd.getpwnam") as lookup:
            self.assertEqual(self.k.kick_builders("buildbox-agent-codex", self.pl), {})
            lookup.assert_not_called()
        # a receipt that will not read (a dangling link) still marks a builder
        (self.cfg / "wharf-runs/builder-source").unlink()
        (self.cfg / "wharf-runs/builder-source").symlink_to(self.base / "gone")
        with patch.object(self.k.sys, "platform", "linux"), patch("pwd.getpwnam") as lookup:
            self.assertEqual(self.k.kick_builders("buildbox-agent-codex", self.pl), {})
            lookup.assert_not_called()

    def test_relayed_payload_always_names_the_sender(self):
        # a hand press may carry an empty full, which parse_payload takes; the relay never hands a builder `--full ""`
        frm, full = self.k.parse_payload('{"from":"laptop","kick":1}')
        self.assertEqual(full, [])
        self.assertEqual(self.k.receiver_args(self.k.payload(frm, full)),
                         ["--claim", "--full", "laptop", "--from", "laptop"])
        src = (self.bin / "dispatch-queue").read_text()
        self.assertIn("kick_builders(h, kl().payload(frm, full))", src)

    def test_builder_role_node_with_only_still_relays(self):
        # a builder-role node's own user carries `only` (yard-node's only_files) and still has builder users
        self.write("wharf-runs/only", "codex\n")
        users = {v: SimpleNamespace(pw_uid=os.getuid() + i + 1, pw_dir=str(self.base / v))
                 for i, v in enumerate(self.k.BUILDERS)}
        heard = SimpleNamespace(returncode=0, stdout="kick heard; the sweep started\n", stderr="")
        with patch.object(self.k.sys, "platform", "linux"), \
                patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name="deckhand")), \
                patch("pwd.getpwnam", side_effect=users.__getitem__), \
                patch.object(self.k.subprocess, "run", return_value=heard) as run, \
                patch.object(self.k, "log"):
            got = self.k.kick_builders("buildbox-agent", self.pl)
        self.assertEqual(got, {"buildbox-agent-antigravity": True, "buildbox-agent-codex": True})
        self.assertEqual(run.call_count, 2)

    def test_missing_setup_refusal_and_timeout_are_independent(self):
        def answer(args, **kwargs):
            if args[3] == "antigravity":
                return SimpleNamespace(returncode=3, stdout="", stderr="")
            raise subprocess.TimeoutExpired(args, 10)
        with patch.object(self.k.sys, "platform", "linux"), \
                patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name="deckhand")), \
                patch("pwd.getpwnam", return_value=SimpleNamespace(pw_uid=os.getuid() + 1, pw_dir=str(self.base))), \
                patch.object(self.k.subprocess, "run", side_effect=answer), patch.object(self.k, "log") as log:
            self.assertEqual(self.k.kick_builders("buildbox-agent", self.pl), {"buildbox-agent-codex": False})
        self.assertEqual(log.call_args.kwargs["why"], "TimeoutExpired")

    def test_dispatch_sudo_names_the_stand_in(self):
        users = {v: SimpleNamespace(pw_uid=os.getuid() + i + 1, pw_dir=str(self.base / v))
                 for i, v in enumerate(self.k.BUILDERS)}
        skipped = SimpleNamespace(returncode=3, stdout="", stderr="")
        with patch.dict(os.environ, DISPATCH_SUDO="/stand-in/sudo"), \
                patch.object(self.k.sys, "platform", "linux"), \
                patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name="deckhand")), \
                patch("pwd.getpwnam", side_effect=users.__getitem__), \
                patch.object(self.k.subprocess, "run", return_value=skipped) as run, \
                patch.object(self.k, "log"):
            got = self.k.kick_builders("buildbox-agent", self.pl)
        self.assertEqual(got, {})
        self.assertEqual(sorted(c.args[0][0] for c in run.call_args_list), ["/stand-in/sudo"] * 2)

    def test_sudo_refusal_does_not_stop_the_other_builder(self):
        def answer(args, **kwargs):
            return SimpleNamespace(returncode=1 if args[3] == "antigravity" else 0,
                                   stdout="the sweep started", stderr="sudo: not permitted")
        with patch.object(self.k.sys, "platform", "linux"), \
                patch("pwd.getpwuid", return_value=SimpleNamespace(pw_name="deckhand")), \
                patch("pwd.getpwnam", return_value=SimpleNamespace(pw_uid=os.getuid() + 1, pw_dir=str(self.base))), \
                patch.object(self.k.subprocess, "run", side_effect=answer), patch.object(self.k, "log") as log:
            self.assertEqual(self.k.kick_builders("buildbox-agent", self.pl), {
                "buildbox-agent-antigravity": False, "buildbox-agent-codex": True})
        failures = [c.kwargs for c in log.call_args_list if not c.kwargs["ok"]]
        self.assertEqual(failures[0]["why"], "sudo: not permitted")

    def receiver_script(self):
        return subprocess.run([sys.executable, "-c", self.k.BUILDER_RECEIVER,
                               "buildbox-agent-codex", "deckhand", "codex"] + self.k.receiver_args(self.pl),
                              capture_output=True, text=True, env=dict(os.environ, HOME=str(self.base)))

    def test_receiver_script_reads_builder_setup_and_executes_its_own_core(self):
        # Execute the actual sudo child's code as this test user, against the builder's default config path.
        self.cfg = self.base / ".config" / "regatta"
        self.write("wharf-runs/host", "buildbox-agent-codex\n")
        self.write("wharf-runs/only", "codex\n")
        self.write("wharf-runs/builder-source", json.dumps({"owner": "deckhand"}))
        core = self.base / "core with spaces"
        dispatch = core / "modules/wharf-runs/bin/dispatch"
        dispatch.parent.mkdir(parents=True)
        dispatch.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
        dispatch.chmod(0o755)
        self.write("home", str(core) + "\n")
        r = self.receiver_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.splitlines(), self.k.receiver_args(self.pl))
        for key, bad in (("wharf-runs/host", "other-agent-codex"), ("wharf-runs/only", "agy"),
                         ("wharf-runs/builder-source", '{"owner":"someone-else"}')):
            p = self.cfg / key
            before = p.read_text()
            p.write_text(bad)
            r = self.receiver_script()
            self.assertEqual(r.returncode, 2, (key, r.stderr))
            self.assertEqual(r.stdout, "")
            p.write_text(before)
        (self.cfg / "wharf-runs/host").unlink()
        self.assertEqual(self.receiver_script().returncode, 3)
        (self.cfg / "wharf-runs/host").symlink_to(self.base / "missing-host")
        self.assertEqual(self.receiver_script().returncode, 2)   # torn setup is a failure, not absent setup

    def test_builder_receiver_kicks_suffixed_service_in_its_own_domain(self):
        a = argparse.Namespace(from_stream=False, from_="laptop", full="laptop")
        ctx = argparse.Namespace(prefix="org.example.claude", prefix_previous="", launchctl="fixture-launchctl")
        self.write("wharf-runs/queue-repo", "example/queue\n")
        sweep = self.q.agents() / "org.example.claude.queue-sweep.codex.plist"
        sweep.parent.mkdir(parents=True)
        sweep.touch()
        with patch("getpass.getuser", return_value="codex"), \
                patch.object(self.q, "domain", return_value="user/1234"), \
                patch.object(self.q.sys, "platform", "linux"), \
                patch.object(self.q.subprocess, "run", return_value=SimpleNamespace(returncode=0)) as run, \
                patch.object(self.k, "kick_builders", return_value={}) as relay, redirect_stdout(io.StringIO()):
            self.assertEqual(self.q.cmd_kicked(a, ctx), 0)
        self.assertEqual(run.call_args.args[0], ["fixture-launchctl", "kickstart",
                                               "user/1234/org.example.claude.queue-sweep.codex"])
        relay.assert_called_once_with("buildbox-agent", self.pl)
        notes = list(self.q.kicks_dir().glob("*.json"))
        self.assertEqual(len(notes), 1)
        self.assertEqual(json.loads(notes[0].read_text())["full"], ["laptop"])

    def test_builder_receiver_tries_previous_suffixed_sweep_after_a_refusal(self):
        a = argparse.Namespace(from_stream=False, from_="laptop", full="laptop")
        ctx = argparse.Namespace(prefix="org.example.claude", prefix_previous="org.old.jobs",
                                 launchctl="fixture-launchctl")
        self.write("wharf-runs/queue-repo", "example/queue\n")
        with patch.object(self.q, "daemon_sweep", side_effect=lambda ctx, prefix: self.base / (
                prefix + ".queue-sweep.codex.plist")), \
                patch.object(self.q, "domain", return_value="user/1234"), \
                patch.object(self.q.sys, "platform", "linux"), \
                patch.object(self.q.subprocess, "run", side_effect=[SimpleNamespace(returncode=1),
                                                                   SimpleNamespace(returncode=0)]) as run, \
                patch.object(self.k, "kick_builders", return_value={}), redirect_stdout(io.StringIO()):
            self.assertEqual(self.q.cmd_kicked(a, ctx), 0)
        self.assertEqual([c.args[0][-1] for c in run.call_args_list], [
            "user/1234/org.example.claude.queue-sweep.codex", "user/1234/org.old.jobs.queue-sweep.codex"])


if __name__ == "__main__":
    unittest.main()
