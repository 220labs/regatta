#!/usr/bin/env python3
"""Sparks intake on scratch files: no store, app, model, network or grants."""
import fcntl
import json
import os
from pathlib import Path
import pty
import signal
import subprocess
import sys
import tempfile
import time
import unittest


SPARKS = Path(__file__).resolve().parents[1] / "bin" / "sparks"


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ("in", "out", "archive", "cfg", "user"):
            (self.root / name).mkdir()
        self.config = self.root / "sparks.json"
        self.log = self.root / "sparks.log"
        self.marker = self.root / "ran"
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("SPARKS_", "REGATTA_", "CLAUDE", "GATE_", "DISPATCH_"))}
        self.env.update(HOME=str(self.root / "user"), REGATTA_CONFIG=str(self.root / "cfg"),
                        SPARKS_CONFIG=str(self.config), PYTHONDONTWRITEBYTECODE="1")
        self.cfg = {"inbox": str(self.root / "in"), "notes": str(self.root / "out"),
                    "archive": str(self.root / "archive"), "state": str(self.root / "state.json"),
                    "log": str(self.log), "commit": False, "written": True}
        table = self.root / "models.json"
        table.write_text(json.dumps({"sites": {"sparks.shape": {
            "kind": "generate", "provider": "off", "when_off": "fail"}}}))
        self.env["GATE_TABLE"] = str(table)

    def command(self, code, label="fixture"):
        return {"command": [sys.executable, "-c", code], "label": label}

    def pass_command(self, *args, fast_timeout=False, slow_start=False, late_group=False, late_close=False):
        self.config.write_text(json.dumps(self.cfg))
        command = [sys.executable, str(SPARKS), *args]
        if fast_timeout or slow_start or late_group or late_close:
            harness = self.root / "timeout.py"
            harness.write_text(
                "import fcntl, os, runpy, sys, time\nfrom pathlib import Path\n"
                "original_exec, original_wait = os.execvp, os.waitpid\n"
                "def wait(pid, options):\n"
                "    assert options == os.WNOHANG, 'blocking reap'\n"
                "    return original_wait(pid, options)\n"
                "def execute(file, argv):\n"
                "    if argv[-1] == 'import time; time.sleep(10)':\n"
                f"        lock = open({str(self.root / 'starting.lock')!r}, 'w')\n"
                "        fcntl.flock(lock, fcntl.LOCK_EX)\n"
                f"        Path({str(self.root / 'starting')!r}).write_text(str(os.getpid()))\n"
                "        time.sleep(5)\n"
                f"        Path({str(self.root / 'stalled')!r}).touch()\n"
                "    return original_exec(file, argv)\n"
                "os.waitpid = wait\n"
                + ("os.execvp = execute\n" if slow_start else "") +
                # macOS's setpgid race: EPERM in the worker, whose own group shows only a moment later
                ("real_setpgid, real_getpgrp, stale = os.setpgid, os.getpgrp, [1, 1, 1]\n"
                 "def setpgid(pid, group):\n"
                 "    real_setpgid(pid, group)\n"
                 "    if pid == 0:\n"
                 "        raise PermissionError(1, 'the other side is setting it')\n"
                 "os.setpgid, os.getpgrp = setpgid, lambda: stale.pop() if stale else real_getpgrp()\n"
                 if late_group else "") +
                # the error pipe's other end still open once the command has ended: an empty read, not its end
                ("real_pipe, held = os.pipe, []\n"
                 "def pipe():\n"
                 "    ends = real_pipe()\n"
                 "    held.append(os.dup(ends[1]))\n"
                 "    return ends\n"
                 "os.pipe = pipe\n" if late_close else "") +
                "sys.argv = sys.argv[1:]\n"
                "module = runpy.run_path(sys.argv[0], run_name='intake_test')\n"
                "original = module['intake_command']\n"
                "def bounded(command, fh):\n"
                "    slow = command[-1] == 'import time; time.sleep(10)'\n"
                "    return original(command, fh, timeout=1 if slow else 60)\n"
                + ("original.__globals__['intake_command'] = bounded\n" if fast_timeout else "") +
                "sys.exit(module['main']())\n")
            command.insert(1, str(harness))
        return command

    @staticmethod
    def default_signals():
        # A shell starts a background job with SIGINT and SIGQUIT ignored, and the pass keeps an
        # ignore it inherits (nohup); a case that cancels the pass starts it as launchd would.
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT):
            signal.signal(sig, signal.SIG_DFL)

    def run_pass(self, *args, **harness):
        command = self.pass_command(*args, **harness)
        result = subprocess.run(command, env=self.env, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_intake_precedes_listing_and_logs_both_streams(self):
        note = self.root / "in" / "new.txt"
        self.cfg["intake"] = [self.command(
            f"from pathlib import Path; import sys; Path({str(note)!r}).touch(); "
            "print('stdout count: 1'); print('stderr count: 0', file=sys.stderr)")]
        output = self.run_pass()
        self.assertIn("1 recording(s) wait", output)
        self.assertTrue(note.exists())
        self.assertCountEqual(self.log.read_text().splitlines(), ["stderr count: 0", "stdout count: 1"])
        self.assertNotIn("stdout count", output)

    def test_intake_restores_closed_standard_descriptors(self):
        self.cfg["intake"] = [self.command(
            "import os; [os.fstat(fd) for fd in (0, 1, 2)]; "
            "assert os.read(0, 1) == b''; "
            "os.write(1, b'stdout count: 1\\n'); os.write(2, b'stderr count: 0\\n')")]
        for closed in ((0,), (1,), (2,), (0, 1), (0, 2), (1, 2), (0, 1, 2)):
            with self.subTest(closed=closed):
                self.log.write_text("")

                def close_streams():
                    for fd in closed:
                        os.close(fd)

                result = subprocess.run(self.pass_command(), env=self.env, capture_output=True,
                                        text=True, timeout=20, preexec_fn=close_streams)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertCountEqual(self.log.read_text().splitlines(),
                                      ["stdout count: 1", "stderr count: 0"])

    def test_failure_is_one_line_and_next_intake_and_pass_continue(self):
        self.cfg["intake"] = [self.command("raise SystemExit(7)", "failed"),
                              self.command(f"from pathlib import Path; Path({str(self.marker)!r}).touch()")]
        self.assertIn("nothing new", self.run_pass("--verbose"))
        lines = self.log.read_text().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn("failed: exit 7 — pass continues", lines[0])
        self.assertTrue(self.marker.exists())

    def test_other_host_skips_intake(self):
        self.cfg.update(host="fixture-other-host", intake=[self.command("raise SystemExit(7)")])
        self.assertEqual(self.run_pass(), "")
        self.assertFalse(self.log.exists())

    def registry(self, text):
        table = self.root / "repos.json"
        table.write_text(text)
        self.env.update(CLAUDE_REPOS_JSON=str(table), SPARKS_REPOS=str(table))
        (self.root / "in" / "note.md").write_text("# Notes\n\nA line.\n")

    def test_no_host_files_here_whoever_holds_the_role(self):
        self.registry('{"repos": {}, "roles": {"intake": ["fixture-other-host"]}}')
        self.cfg["route"] = True
        self.assertIn("would process: note.md", self.run_pass("--dry-run"))
        self.cfg["host"] = "fixture-third-host"
        self.assertNotIn("would process", self.run_pass("--dry-run"))

    def test_no_host_routed_notes_wait_for_a_registry_that_reads(self):
        self.registry("<<<<<<< HEAD\n")
        self.cfg["route"] = True
        self.assertIn("the registry cannot be read", self.run_pass())
        self.assertTrue((self.root / "in" / "note.md").exists())
        self.assertEqual(list((self.root / "out").iterdir()), [])
        self.cfg["route"] = False
        self.assertIn("would process: note.md", self.run_pass("--dry-run"))

    def test_host_matches_in_any_letter_case(self):
        self.registry('{"repos": {}}')
        (self.root / "cfg" / "wharf-runs").mkdir()
        (self.root / "cfg" / "wharf-runs" / "host").write_text("fixture-here\n")
        self.cfg["host"] = "Fixture-Here"
        self.assertIn("would process: note.md", self.run_pass("--dry-run"))

    def test_lock_owner_alone_runs_intake(self):
        self.cfg["intake"] = [self.command("raise SystemExit(7)")]
        with (self.root / "state.lock").open("w") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertEqual(self.run_pass(), "")
            self.assertIn("another sparks pass is filing — leaving it to that one", self.run_pass("-v"))
            self.assertIn("another pass is filing — leaving it to that one", self.run_pass("--background"))
        self.assertFalse(self.log.exists())

    def test_dry_run_and_lookup_do_not_execute(self):
        self.cfg["intake"] = [self.command(f"from pathlib import Path; Path({str(self.marker)!r}).touch()")]
        self.assertIn("configured command(s)", self.run_pass("--dry-run"))
        self.run_pass("--inboxes")
        self.run_pass("--help")
        self.assertFalse(self.marker.exists())
        self.assertFalse(self.log.exists())
        self.assertFalse((self.root / "state.lock").exists())

    def test_environment_override_is_json_argv_without_a_shell(self):
        target = self.root / "literal ; $(false)"
        self.cfg["intake"] = [self.command("raise SystemExit(7)")]
        entry = {"label": "literal", "command": [sys.executable, "-c",
                 "from pathlib import Path; import sys; assert sys.argv[2] == ''; Path(sys.argv[1]).touch()",
                 str(target), ""]}
        self.env["SPARKS_INTAKE"] = json.dumps([entry])
        self.run_pass()
        self.assertTrue(target.exists())
        self.assertEqual(self.log.read_text(), "")

    def test_chain_dry_run_does_not_execute_intake(self):
        self.cfg["intake"] = [self.command(f"from pathlib import Path; Path({str(self.marker)!r}).touch()")]
        self.assertIn("configured command(s)", self.run_pass("--chain", "--dry-run"))
        self.assertFalse(self.marker.exists())
        self.assertFalse(self.log.exists())

    def test_invalid_entry_or_missing_command_does_not_stop_the_pass(self):
        self.cfg["intake"] = [None, {"label": "bad", "command": "false"},
                              {"label": "missing", "command": [str(self.root / "absent")]},
                              self.command("print('continued')")]
        self.assertIn("nothing new", self.run_pass("-v"))
        log = self.log.read_text()
        self.assertEqual(log.count("invalid label or argv"), 2)
        self.assertIn("could not start (FileNotFoundError)", log)
        self.assertIn("continued", log)
        self.assertNotIn(str(self.root / "absent"), log)

    def test_a_start_failure_names_its_own_kind(self):
        # the child sends the errno, so a failure beyond the old four names keeps its kind
        plain = self.root / "plain"
        plain.write_text("")
        self.cfg["intake"] = [{"label": "notdir", "command": [str(plain / "x")]},
                              self.command("print('continued')")]
        self.assertIn("nothing new", self.run_pass("-v"))
        log = self.log.read_text()
        self.assertIn("notdir: could not start (NotADirectoryError)", log)
        self.assertIn("continued", log)

    def test_invalid_override_and_empty_override(self):
        for value in ("{", "{}", "null"):
            self.env["SPARKS_INTAKE"] = value
            self.run_pass()
        self.assertEqual(self.log.read_text().count("invalid intake list"), 3)
        self.env["SPARKS_INTAKE"] = "[]"
        self.run_pass()
        self.assertEqual(self.log.read_text().count("invalid intake list"), 3)

    def test_dry_run_reports_what_a_real_pass_skips(self):
        self.cfg["intake"] = "reader ideas"
        self.assertIn("invalid intake list", self.run_pass("--dry-run"))
        self.cfg["intake"] = [None, self.command("print(1)")]
        out = self.run_pass("--dry-run")
        self.assertIn("1 invalid entry", out)
        self.assertIn("would run 1 configured command(s)", out)
        self.assertFalse(self.log.exists())

    def test_empty_override_takes_no_lock_and_says_nothing(self):
        self.env["SPARKS_INTAKE"] = "[]"
        with (self.root / "state.lock").open("w") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            out = self.run_pass("-v")
        self.assertIn("nothing new", out)
        self.assertNotIn("another sparks pass is filing", out)
        self.assertFalse(self.log.exists())

    def test_empty_override_opens_no_log(self):
        self.env["SPARKS_INTAKE"] = "[]"
        self.cfg["log"] = str(self.root / "a-file" / "sparks.log")
        (self.root / "a-file").write_text("")
        self.assertNotIn("intake log unavailable", self.run_pass())

    def test_falsy_config_value_is_reported_invalid(self):
        for value in ({}, None, False, ""):
            self.cfg["intake"] = value
            self.assertIn("invalid intake list", self.run_pass("--dry-run"))

    def test_unknown_user_tilde_word_fails_one_entry_only(self):
        self.cfg["intake"] = [{"label": "typo", "command": ["~acct-qz-none/reader"]},
                              self.command("open(%r, 'w')" % str(self.marker), label="next")]
        out = self.run_pass("-v")
        self.assertIn("nothing new", out)
        self.assertTrue(self.marker.exists())
        self.assertIn("typo: could not start", self.log.read_text())
        self.assertIn("would run 2 configured", self.run_pass("--dry-run"))

    def test_unencodable_label_is_an_invalid_entry(self):
        self.cfg["intake"] = [{"label": "bad\ud800", "command": ["false"]},
                              self.command("open(%r, 'w')" % str(self.marker), label="next")]
        out = self.run_pass("-v")
        self.assertIn("nothing new", out)
        self.assertTrue(self.marker.exists())
        self.assertIn("entry 1: invalid label or argv", self.log.read_text())

    def test_a_group_that_shows_late_still_runs_the_command(self):
        self.cfg["intake"] = [self.command("open(%r, 'w')" % str(self.marker))]
        self.assertIn("nothing new", self.run_pass("-v", late_group=True))
        self.assertTrue(self.marker.exists(), self.log.read_text())

    def test_an_error_pipe_that_closes_late_keeps_the_exit_code(self):
        self.cfg["intake"] = [self.command("raise SystemExit(7)", "failed")]
        self.run_pass(late_close=True)
        self.assertIn("failed: exit 7 — pass continues", self.log.read_text())
        self.cfg["intake"] = [{"label": "absent", "command": [str(self.root / "no-such-program")]}]
        self.run_pass(late_close=True)
        self.assertIn("absent: could not start (FileNotFoundError)", self.log.read_text())

    def test_unencodable_tilde_word_is_an_invalid_entry(self):
        # expanduser's pwd lookup raises on a lone surrogate after "~": the entry, never the pass
        self.cfg["intake"] = [{"label": "bad", "command": ["~\ud800/reader"]},
                              self.command("open(%r, 'w')" % str(self.marker), label="next")]
        self.assertIn("1 invalid entry", self.run_pass("--dry-run"))
        out = self.run_pass("-v")
        self.assertIn("nothing new", out)
        self.assertTrue(self.marker.exists(), self.log.read_text())
        self.assertIn("entry 1: invalid label or argv", self.log.read_text())

    def test_log_is_utf8_under_an_ascii_locale(self):
        # every report line holds an em dash: a locale-encoded log would stop the pass at the first
        self.cfg["intake"] = [self.command("raise SystemExit(7)", label="x"),
                              self.command("open(%r, 'w')" % str(self.marker), label="next")]
        self.env.update(LC_ALL="C", LANG="C", PYTHONUTF8="0", PYTHONCOERCECLOCALE="0")
        self.assertIn("nothing new", self.run_pass("-v"))
        self.assertTrue(self.marker.exists())
        self.assertIn("x: exit 7 — pass continues", self.log.read_text(encoding="utf-8"))

    def test_leading_tilde_expands_like_notify(self):
        bindir = self.root / "user" / "bin"
        bindir.mkdir(parents=True, exist_ok=True)
        marker = self.root / "tilde-ran"
        tool = bindir / "reader"
        tool.write_text("#!/bin/sh\n: > '%s'\n" % marker)
        tool.chmod(0o755)
        self.env["HOME"] = str(self.root / "user")
        self.cfg["intake"] = [{"label": "tilde", "command": [os.path.join("~", "bin", "reader")]}]
        self.run_pass()
        self.assertTrue(marker.exists(), self.log.read_text() if self.log.exists() else "no log")

    def test_descendant_does_not_outlive_a_normal_exit(self):
        owned = self.root / "straggler.lock"
        ready = self.root / "straggler"
        self.cfg["intake"] = [{"label": "fixture", "command": [sys.executable, "-c",
            "import fcntl, subprocess, sys, time\n"
            "lock = open(sys.argv[1], 'w'); fcntl.flock(lock, fcntl.LOCK_EX)\n"
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], pass_fds=(lock.fileno(),))\n"
            "open(sys.argv[2], 'w').close()\n", str(owned), str(ready)]}]
        self.assertIn("nothing new", self.run_pass("-v"))
        self.assertTrue(ready.exists())
        with owned.open("a") as lock:
            end = time.monotonic() + 2
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= end:
                        self.fail("a descendant outlived its intake's normal exit")
                    time.sleep(.02)

    def test_a_pass_with_sigchld_ignored_keeps_exit_codes_and_kills_stragglers(self):
        # With SIGCHLD ignored the kernel reaps the child itself and waitpid answers ECHILD.
        owned = self.root / "straggler.lock"
        self.cfg["intake"] = [{"label": "fixture", "command": [sys.executable, "-c",
            "import fcntl, subprocess, sys\n"
            "lock = open(sys.argv[1], 'w'); fcntl.flock(lock, fcntl.LOCK_EX)\n"
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'], pass_fds=(lock.fileno(),))\n"
            "raise SystemExit(7)\n", str(owned)]}]
        result = subprocess.run(self.pass_command("-v"), env=self.env, capture_output=True, text=True,
                                timeout=20, preexec_fn=lambda: signal.signal(signal.SIGCHLD, signal.SIG_IGN))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("fixture: exit 7 — pass continues", self.log.read_text())
        with owned.open("a") as lock:
            end = time.monotonic() + 2
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= end:
                        self.fail("a descendant outlived its intake with SIGCHLD ignored")
                    time.sleep(.02)

    def test_timeout_stops_intake_and_continues(self):
        self.cfg["intake"] = [self.command("import time; time.sleep(10)", "slow"),
                              self.command("print('after timeout')")]
        self.assertIn("nothing new", self.run_pass("-v", fast_timeout=True))
        log = self.log.read_text()
        self.assertIn("slow: timed out after 60 s — pass continues", log)
        self.assertIn("after timeout", log)

    def test_timeout_includes_blocked_startup(self):
        self.cfg["intake"] = [self.command("import time; time.sleep(10)", "slow"),
                              self.command("print('after timeout')")]
        start = time.monotonic()
        self.assertIn("nothing new", self.run_pass("-v", fast_timeout=True, slow_start=True))
        self.assertLess(time.monotonic() - start, 8)
        self.assertTrue((self.root / "starting").exists())
        # The worker was killed at the deadline, inside its 5 s stall: a supervisor that waited
        # in the exec pipe would have let it finish the stall and write this.
        self.assertFalse((self.root / "stalled").exists())
        self.assertIn("slow: timed out after 60 s", self.log.read_text())
        self.assertIn("after timeout", self.log.read_text())

    def test_a_signal_the_caller_ignored_stays_ignored(self):
        # nohup: a pass started with SIGHUP ignored must not die of it during intake.
        ready = self.root / "ready"
        self.cfg["intake"] = [self.command(
            f"from pathlib import Path; import time; Path({str(ready)!r}).touch(); time.sleep(1); "
            "print('intake finished')")]
        parent = subprocess.Popen(self.pass_command("-v"), env=self.env, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True,
                                  preexec_fn=lambda: (self.default_signals(),
                                                      signal.signal(signal.SIGHUP, signal.SIG_IGN)))
        try:
            end = time.monotonic() + 10
            while not ready.exists() and time.monotonic() < end:
                time.sleep(.02)
            self.assertTrue(ready.exists())
            parent.send_signal(signal.SIGHUP)
            out, err = parent.communicate(timeout=15)
            self.assertEqual(parent.returncode, 0, err)
            self.assertIn("nothing new", out)
            self.assertIn("intake finished", self.log.read_text())
        finally:
            if parent.poll() is None:
                parent.kill()
                parent.communicate(timeout=5)

    def test_cancellation_during_blocked_startup_is_nonblocking(self):
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT):
            with self.subTest(signal=sig):
                self.log.write_text("")  # each subtest's "next pass" is its own
                ready = self.root / "starting"
                ready.unlink(missing_ok=True)
                self.cfg["intake"] = [self.command("import time; time.sleep(10)")]
                parent = subprocess.Popen(self.pass_command(slow_start=True), env=self.env,
                                          preexec_fn=self.default_signals,
                                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                try:
                    end = time.monotonic() + 10
                    while not ready.exists() and time.monotonic() < end:
                        self.assertIsNone(parent.poll())
                        time.sleep(.02)
                    self.assertTrue(ready.exists())
                    parent.send_signal(sig)
                    parent.communicate(timeout=2)
                    self.assertEqual(parent.returncode, 128 + sig)
                    with (self.root / "starting.lock").open("a") as lock:
                        end = time.monotonic() + 2
                        while True:
                            try:
                                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                                break
                            except BlockingIOError:
                                if time.monotonic() >= end:
                                    self.fail("startup worker survived cancellation")
                                time.sleep(.02)
                    self.cfg["intake"] = [self.command("print('next pass')")]
                    self.assertIn("nothing new", self.run_pass("-v"))
                    self.assertIn("next pass", self.log.read_text())
                finally:
                    if ready.exists():
                        try:
                            os.killpg(int(ready.read_text()), signal.SIGKILL)
                        except (ProcessLookupError, PermissionError):  # macOS: a zombie-only group
                            pass
                    if parent.poll() is None:
                        parent.kill()
                    parent.communicate(timeout=5)

    def test_cancellation_stops_importer_and_descendant_before_unlocking(self):
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT):
            with self.subTest(signal=sig):
                self.log.write_text("")  # each subtest's "next pass" is its own
                ready = self.root / "ready"
                nested = self.root / "nested"
                owned = self.root / "importer.lock"
                script = self.root / "importer.py"
                script.write_text(
                    "import fcntl, os, signal, subprocess, sys, time\n"
                    "from pathlib import Path\n"
                    "for sig in (signal.SIGINT, signal.SIGTERM): signal.signal(sig, signal.SIG_IGN)\n"
                    "lock = open(sys.argv[1], 'w'); fcntl.flock(lock, fcntl.LOCK_EX)\n"
                    "subprocess.Popen([sys.executable, '-c', "
                    "'import sys, time; from pathlib import Path; Path(sys.argv[1]).touch(); time.sleep(60)', "
                    "sys.argv[3]], pass_fds=(lock.fileno(),))\n"
                    "Path(sys.argv[2]).write_text(str(os.getpid()))\n"
                    "time.sleep(60)\n")
                self.cfg["intake"] = [{"label": "fixture", "command": [sys.executable, str(script),
                                       str(owned), str(ready), str(nested)]}]
                self.config.write_text(json.dumps(self.cfg))
                parent = subprocess.Popen([sys.executable, str(SPARKS)], env=self.env,
                                          preexec_fn=self.default_signals,
                                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                try:
                    end = time.monotonic() + 10
                    while not (ready.exists() and nested.exists()) and time.monotonic() < end:
                        self.assertIsNone(parent.poll(), "pass exited before starting intake")
                        time.sleep(.02)
                    self.assertTrue(ready.exists() and nested.exists(), "intake did not become ready")
                    parent.send_signal(sig)
                    parent.communicate(timeout=5)
                    self.assertEqual(parent.returncode, 128 + sig)
                    # Both importer and descendant hold this separate lock. Parent exit alone
                    # must not make Sparks' pass lock available while either is still importing.
                    with owned.open("a") as lock:
                        end = time.monotonic() + 2
                        while True:
                            try:
                                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                                break
                            except BlockingIOError:
                                if time.monotonic() >= end:
                                    self.fail("cancelled intake still owns its import lock")
                                time.sleep(.02)
                    self.cfg["intake"] = [self.command("print('next pass')")]
                    self.assertIn("nothing new", self.run_pass("-v"))
                    self.assertIn("next pass", self.log.read_text())
                finally:
                    if ready.exists():
                        try:
                            os.killpg(int(ready.read_text()), signal.SIGKILL)
                        except (ProcessLookupError, PermissionError):  # macOS: a zombie-only group
                            pass
                    if parent.poll() is None:
                        parent.kill()
                    parent.communicate(timeout=5)
                    ready.unlink(missing_ok=True)
                    nested.unlink(missing_ok=True)


class ChainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ("cfg", "user", "state"):
            (self.root / name).mkdir()
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("SPARKS_", "REGATTA_", "CLAUDE", "GATE_", "DISPATCH_"))}
        self.env.update(HOME=str(self.root / "user"), REGATTA_CONFIG=str(self.root / "cfg"),
                        PYTHONDONTWRITEBYTECODE="1")
        table = self.root / "models.json"
        table.write_text(json.dumps({"sites": {"sparks.shape": {
            "kind": "generate", "provider": "off", "when_off": "fail"}}}))
        self.env["GATE_TABLE"] = str(table)

    def make_config(self, name, *, intake=None, host="", also=None, with_inbox=True):
        base = self.root / name
        for sub in ("in", "out", "archive"):
            (base / sub).mkdir(parents=True, exist_ok=True)
        cfg = {
            "notes": str(base / "out"),
            "archive": str(base / "archive"),
            "state": str(self.root / "state" / f"{name}.json"),
            "log": str(base / "sparks.log"),
            "commit": False,
            "written": True,
        }
        if with_inbox:
            cfg["inbox"] = str(base / "in")
        if host:
            cfg["host"] = host
        if intake is not None:
            cfg["intake"] = intake
        if also is not None:
            cfg["also"] = also
        path = self.root / f"{name}.json"
        path.write_text(json.dumps(cfg))
        return path, base

    @staticmethod
    def command(code, label="fixture"):
        return {"command": [sys.executable, "-c", code], "label": label}

    @staticmethod
    def default_signals():
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT):
            signal.signal(sig, signal.SIG_DFL)

    def assert_lock_available(self, lock_path, message, timeout=3.0):
        with lock_path.open("a") as lock:
            end = time.monotonic() + timeout
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    return
                except BlockingIOError:
                    if time.monotonic() >= end:
                        self.fail(message)
                    time.sleep(.02)

    def assert_lock_held(self, lock_path, message):
        with lock_path.open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return
            self.fail(message)

    @staticmethod
    def cleanup_group_if_locked(pid_file, lock_path):
        """Kill a fixture's recorded process group only while it still holds its sentinel lock."""
        if not (pid_file.exists() and lock_path.exists()):
            return
        with lock_path.open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                pass
            else:
                return
        try:
            pid = int(pid_file.read_text().strip())
        except (OSError, ValueError):
            return
        if pid > 1:
            try:
                os.killpg(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass

    def test_chain_cancellation_stops_pass_and_intake_descendant_and_skips_remaining(self):
        script = self.root / "importer.py"
        script.write_text(
            "import fcntl, os, signal, subprocess, sys, time\n"
            "from pathlib import Path\n"
            "for sig in (signal.SIGINT, signal.SIGTERM): signal.signal(sig, signal.SIG_IGN)\n"
            "lock = open(sys.argv[1], 'w'); fcntl.flock(lock, fcntl.LOCK_EX)\n"
            "subprocess.Popen([sys.executable, '-c', "
            "'import sys, time; from pathlib import Path; Path(sys.argv[1]).touch(); time.sleep(60)', "
            "sys.argv[3]], pass_fds=(lock.fileno(),))\n"
            "Path(sys.argv[2]).write_text(str(os.getpid()))\n"
            "time.sleep(60)\n")
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT):
            with self.subTest(signal=sig):
                ready = self.root / f"ready-{int(sig)}"
                nested = self.root / f"nested-{int(sig)}"
                owned = self.root / f"importer-{int(sig)}.lock"
                second_ran = self.root / f"second-ran-{int(sig)}"
                first_cfg, first_dir = self.make_config(
                    f"first-{int(sig)}",
                    intake=[{"label": "fixture", "command": [sys.executable, str(script),
                                                             str(owned), str(ready), str(nested)]}],
                )
                second_cfg, second_dir = self.make_config(
                    f"second-{int(sig)}",
                    intake=[self.command(f"from pathlib import Path; Path({str(second_ran)!r}).touch()")],
                )
                root_cfg, _ = self.make_config(
                    f"root-{int(sig)}",
                    also=[first_cfg.name, second_cfg.name],
                    with_inbox=False,
                )
                env = dict(self.env, SPARKS_CONFIG=str(root_cfg))
                chain_proc = subprocess.Popen(
                    [sys.executable, str(SPARKS), "--chain"],
                    env=env,
                    preexec_fn=self.default_signals,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                )
                try:
                    end = time.monotonic() + 10
                    while not (ready.exists() and nested.exists()) and time.monotonic() < end:
                        self.assertIsNone(chain_proc.poll(), "chain exited before starting intake")
                        time.sleep(.02)
                    self.assertTrue(ready.exists() and nested.exists(), "intake did not become ready")
                    self.assert_lock_held(self.root / "state" / "chain.lock", "chain.lock not held")
                    self.assert_lock_held(self.root / "state" / f"first-{int(sig)}.lock", "pass lock not held")
                    chain_proc.send_signal(sig)
                    _out, err = chain_proc.communicate(timeout=10)
                    self.assertEqual(chain_proc.returncode, 128 + sig, err)
                    self.assert_lock_available(owned, "cancelled intake still owns its import lock")
                    self.assert_lock_available(self.root / "state" / f"first-{int(sig)}.lock",
                                               "pass lock stayed held after chain cancel")
                    self.assert_lock_available(self.root / "state" / "chain.lock",
                                               "chain.lock stayed held after chain cancel")
                    self.assertFalse(second_ran.exists(), "subsequent config ran after chain cancel")
                    self.assertFalse((second_dir / "sparks.log").exists())
                    # A subsequent chain acquires all locks and runs every config cleanly.
                    first_done = self.root / f"first-next-{int(sig)}"
                    first_cfg.write_text(json.dumps({
                        **json.loads(first_cfg.read_text()),
                        "intake": [self.command(f"from pathlib import Path; Path({str(first_done)!r}).touch()")],
                    }))
                    res = subprocess.run([sys.executable, str(SPARKS), "--chain"], env=env,
                                         capture_output=True, text=True, timeout=20)
                    self.assertEqual(res.returncode, 0, res.stderr)
                    self.assertTrue(first_done.exists())
                    self.assertTrue(second_ran.exists())
                finally:
                    self.cleanup_group_if_locked(ready, owned)
                    if chain_proc.poll() is None:
                        chain_proc.kill()
                    chain_proc.communicate(timeout=5)
                    self.assertTrue((first_dir / "sparks.log").exists())

    def test_chain_cancellation_escalates_on_unresponsive_pass_and_is_bounded(self):
        stub = self.root / "stub_pass.py"
        stub.write_text(
            "import fcntl, os, signal, subprocess, sys, time\n"
            "from pathlib import Path\n"
            "if Path(os.environ.get('SPARKS_CONFIG', '')).name == os.environ.get('STUB_SECOND_CFG'):\n"
            "    Path(os.environ['STUB_SECOND_RAN']).touch()\n"
            "    sys.exit(0)\n"
            "for sig in (signal.SIGINT, signal.SIGTERM): signal.signal(sig, signal.SIG_IGN)\n"
            "lock = open(os.environ['STUB_LOCK'], 'w'); fcntl.flock(lock, fcntl.LOCK_EX)\n"
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], pass_fds=(lock.fileno(),))\n"
            "Path(os.environ['STUB_READY']).write_text(str(os.getpid()))\n"
            "time.sleep(60)\n")
        for sig in (signal.SIGINT, signal.SIGTERM):
            with self.subTest(signal=sig):
                ready = self.root / f"stub-ready-{int(sig)}"
                stub_lock = self.root / f"stub-{int(sig)}.lock"
                second_ran = self.root / f"stub-second-ran-{int(sig)}"
                first_cfg, _ = self.make_config(f"esc-first-{int(sig)}")
                second_cfg, _ = self.make_config(f"esc-second-{int(sig)}")
                root_cfg, _ = self.make_config(f"esc-root-{int(sig)}",
                                               also=[first_cfg.name, second_cfg.name], with_inbox=False)
                harness = self.root / f"esc-harness-{int(sig)}.py"
                harness.write_text(
                    "import runpy, sys\nfrom pathlib import Path\n"
                    "sys.argv = sys.argv[1:]\n"
                    "mod = runpy.run_path(sys.argv[0], run_name='chain_esc')\n"
                    "orig = mod['chainlib'].run_chain\n"
                    "def wrapped(configs, sparks_path, *a, **kw):\n"
                    f"    return orig(configs, Path({str(stub)!r}), *a, cancel_grace=0.5, **kw)\n"
                    "mod['chainlib'].run_chain = wrapped\n"
                    "sys.exit(mod['main']())\n")
                env = dict(self.env, SPARKS_CONFIG=str(root_cfg),
                           STUB_LOCK=str(stub_lock), STUB_READY=str(ready),
                           STUB_SECOND_CFG=second_cfg.name, STUB_SECOND_RAN=str(second_ran))
                proc = subprocess.Popen(
                    [sys.executable, str(harness), str(SPARKS), "--chain"],
                    env=env, preexec_fn=self.default_signals,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                try:
                    end = time.monotonic() + 10
                    while not ready.exists() and time.monotonic() < end:
                        self.assertIsNone(proc.poll())
                        time.sleep(.02)
                    self.assertTrue(ready.exists())
                    t0 = time.monotonic()
                    proc.send_signal(sig)
                    _out, err = proc.communicate(timeout=6)
                    self.assertLess(time.monotonic() - t0, 5.0)
                    self.assertEqual(proc.returncode, 128 + sig, err)
                    self.assert_lock_available(stub_lock, "unresponsive pass or child survived escalation")
                    self.assert_lock_available(self.root / "state" / "chain.lock",
                                               "chain.lock stayed held after escalation")
                    self.assertFalse(second_ran.exists())
                finally:
                    self.cleanup_group_if_locked(ready, stub_lock)
                    if proc.poll() is None:
                        proc.kill()
                    proc.communicate(timeout=5)

    def test_chain_cancellation_during_blocked_startup_is_bounded(self):
        for sig in (signal.SIGINT, signal.SIGTERM):
            with self.subTest(signal=sig):
                starting = self.root / f"starting-{int(sig)}"
                starting_lock = self.root / f"starting-{int(sig)}.lock"
                stalled = self.root / f"stalled-{int(sig)}"
                second_ran = self.root / f"startup-second-{int(sig)}"
                first_cfg, _ = self.make_config(f"start-first-{int(sig)}")
                second_cfg, _ = self.make_config(
                    f"start-second-{int(sig)}",
                    intake=[self.command(f"from pathlib import Path; Path({str(second_ran)!r}).touch()")],
                )
                root_cfg, _ = self.make_config(f"start-root-{int(sig)}",
                                               also=[first_cfg.name, second_cfg.name], with_inbox=False)
                harness = self.root / f"start-harness-{int(sig)}.py"
                harness.write_text(
                    "import fcntl, os, runpy, signal, sys, time\nfrom pathlib import Path\n"
                    "orig_wait, orig_exec = os.waitpid, os.execvpe\n"
                    "def wait(pid, options):\n"
                    "    assert options == os.WNOHANG, 'blocking reap'\n"
                    "    return orig_wait(pid, options)\n"
                    "def slow_exec(file, argv, env):\n"
                    f"    if Path(env.get('SPARKS_CONFIG', '')).name == {first_cfg.name!r}:\n"
                    "        for s in (signal.SIGINT, signal.SIGTERM): signal.signal(s, signal.SIG_IGN)\n"
                    f"        lock = open({str(starting_lock)!r}, 'w')\n"
                    "        fcntl.flock(lock, fcntl.LOCK_EX)\n"
                    f"        Path({str(starting)!r}).write_text(str(os.getpid()))\n"
                    "        time.sleep(10)\n"
                    f"        Path({str(stalled)!r}).touch()\n"
                    "    return orig_exec(file, argv, env)\n"
                    "os.waitpid, os.execvpe = wait, slow_exec\n"
                    "sys.argv = sys.argv[1:]\n"
                    "mod = runpy.run_path(sys.argv[0], run_name='chain_start')\n"
                    "orig_chain = mod['chainlib'].run_chain\n"
                    "mod['chainlib'].run_chain = lambda *a, **kw: orig_chain(*a, cancel_grace=0.5, **kw)\n"
                    "sys.exit(mod['main']())\n")
                env = dict(self.env, SPARKS_CONFIG=str(root_cfg))
                proc = subprocess.Popen(
                    [sys.executable, str(harness), str(SPARKS), "--chain"],
                    env=env, preexec_fn=self.default_signals,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                )
                try:
                    end = time.monotonic() + 10
                    while not starting.exists() and time.monotonic() < end:
                        self.assertIsNone(proc.poll())
                        time.sleep(.02)
                    self.assertTrue(starting.exists())
                    t0 = time.monotonic()
                    proc.send_signal(sig)
                    _out, err = proc.communicate(timeout=5)
                    self.assertLess(time.monotonic() - t0, 4.0)
                    self.assertEqual(proc.returncode, 128 + sig, err)
                    self.assert_lock_available(starting_lock, "startup worker survived cancellation")
                    self.assert_lock_available(self.root / "state" / "chain.lock",
                                               "chain.lock stayed held after startup cancel")
                    self.assertFalse(stalled.exists())
                    self.assertFalse(second_ran.exists())
                finally:
                    self.cleanup_group_if_locked(starting, starting_lock)
                    if proc.poll() is None:
                        proc.kill()
                    proc.communicate(timeout=5)

    def test_chain_multi_config_progress_and_host_selection(self):
        root_ran = self.root / "root-ran"
        other_ran = self.root / "other-ran"
        second_ran = self.root / "second-ran"
        second_note = self.root / "second" / "in" / "new.txt"
        other_cfg, other_dir = self.make_config(
            "other",
            host="fixture-other-host",
            intake=[self.command(f"from pathlib import Path; Path({str(other_ran)!r}).touch()")],
        )
        second_cfg, _ = self.make_config(
            "second",
            intake=[self.command(
                f"from pathlib import Path; Path({str(second_ran)!r}).touch(); "
                f"Path({str(second_note)!r}).write_text('idea\\n')")],
        )
        root_cfg, _ = self.make_config(
            "root",
            intake=[self.command(f"from pathlib import Path; Path({str(root_ran)!r}).touch()")],
            also=[other_cfg.name, second_cfg.name],
        )
        res = subprocess.run([sys.executable, str(SPARKS), "--chain"],
                             env=dict(self.env, SPARKS_CONFIG=str(root_cfg)),
                             capture_output=True, text=True, timeout=20)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue(root_ran.exists())
        self.assertFalse(other_ran.exists())
        self.assertFalse((other_dir / "sparks.log").exists())
        self.assertTrue(second_ran.exists())
        self.assertTrue(second_note.is_file())
        # Root host gates the whole chain.
        root_ran.unlink()
        second_ran.unlink()
        root_data = json.loads(root_cfg.read_text())
        root_data["host"] = "fixture-other-host"
        root_cfg.write_text(json.dumps(root_data))
        res = subprocess.run([sys.executable, str(SPARKS), "--chain"],
                             env=dict(self.env, SPARKS_CONFIG=str(root_cfg)),
                             capture_output=True, text=True, timeout=20)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertFalse(root_ran.exists())
        self.assertFalse(second_ran.exists())

    def test_chain_dry_run_multi_config_preserves_host_selection_and_runs_nothing(self):
        root_ran = self.root / "dry-root"
        other_ran = self.root / "dry-other"
        second_ran = self.root / "dry-second"
        other_cfg, other_dir = self.make_config(
            "dry-other-cfg",
            host="fixture-other-host",
            intake=[self.command(f"from pathlib import Path; Path({str(other_ran)!r}).touch()")],
        )
        second_cfg, second_dir = self.make_config(
            "dry-second-cfg",
            intake=[self.command(f"from pathlib import Path; Path({str(second_ran)!r}).touch()")],
        )
        root_cfg, root_dir = self.make_config(
            "dry-root-cfg",
            intake=[self.command(f"from pathlib import Path; Path({str(root_ran)!r}).touch()")],
            also=[other_cfg.name, second_cfg.name],
        )
        env = dict(self.env, SPARKS_CONFIG=str(root_cfg))
        res = subprocess.run([sys.executable, str(SPARKS), "--chain", "--dry-run"],
                             env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout.count("would run 1 configured command(s)"), 2, res.stdout)
        self.assertFalse((self.root / "state" / "chain.lock").exists())
        for marker in (root_ran, other_ran, second_ran):
            self.assertFalse(marker.exists())
        for d in (root_dir, other_dir, second_dir):
            self.assertFalse((d / "sparks.log").exists())
        # Dry run still reports even while another chain holds chain.lock.
        with (self.root / "state" / "chain.lock").open("w") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            res2 = subprocess.run([sys.executable, str(SPARKS), "--chain", "--dry-run"],
                                  env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(res2.returncode, 0, res2.stderr)
        self.assertEqual(res2.stdout.count("would run 1 configured command(s)"), 2, res2.stdout)

    def test_chain_preserves_ignored_signal_and_handles_ignored_sigchld(self):
        ready = self.root / "nohup-ready"
        second_ran = self.root / "nohup-second"
        first_cfg, first_dir = self.make_config(
            "nohup-first",
            intake=[self.command(
                f"from pathlib import Path; import time; Path({str(ready)!r}).touch(); "
                "time.sleep(0.5); print('first done')")],
        )
        second_cfg, _ = self.make_config(
            "nohup-second-cfg",
            intake=[self.command(f"from pathlib import Path; Path({str(second_ran)!r}).touch()")],
        )
        root_cfg, _ = self.make_config("nohup-root", also=[first_cfg.name, second_cfg.name], with_inbox=False)

        def setup_signals():
            self.default_signals()
            signal.signal(signal.SIGHUP, signal.SIG_IGN)
            signal.signal(signal.SIGCHLD, signal.SIG_IGN)

        proc = subprocess.Popen(
            [sys.executable, str(SPARKS), "--chain"],
            env=dict(self.env, SPARKS_CONFIG=str(root_cfg)),
            preexec_fn=setup_signals,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            end = time.monotonic() + 10
            while not ready.exists() and time.monotonic() < end:
                time.sleep(.02)
            self.assertTrue(ready.exists())
            proc.send_signal(signal.SIGHUP)
            _out, err = proc.communicate(timeout=20)
            self.assertEqual(proc.returncode, 0, err)
            self.assertIn("first done", (first_dir / "sparks.log").read_text())
            self.assertTrue(second_ran.exists())
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate(timeout=5)

    def test_chain_pass_timeout_stops_intake_and_continues_to_next_config(self):
        ready = self.root / "to-ready"
        nested = self.root / "to-nested"
        owned = self.root / "to-importer.lock"
        second_ran = self.root / "to-second"
        script = self.root / "to_importer.py"
        script.write_text(
            "import fcntl, os, signal, subprocess, sys, time\n"
            "from pathlib import Path\n"
            "for sig in (signal.SIGINT, signal.SIGTERM): signal.signal(sig, signal.SIG_IGN)\n"
            "lock = open(sys.argv[1], 'w'); fcntl.flock(lock, fcntl.LOCK_EX)\n"
            "subprocess.Popen([sys.executable, '-c', "
            "'import sys, time; from pathlib import Path; Path(sys.argv[1]).touch(); time.sleep(60)', "
            "sys.argv[3]], pass_fds=(lock.fileno(),))\n"
            "Path(sys.argv[2]).write_text(str(os.getpid()))\n"
            "time.sleep(60)\n")
        first_cfg, _ = self.make_config(
            "to-first",
            intake=[{"label": "fixture", "command": [sys.executable, str(script),
                                                     str(owned), str(ready), str(nested)]}],
        )
        second_cfg, _ = self.make_config(
            "to-second-cfg",
            intake=[self.command(f"from pathlib import Path; Path({str(second_ran)!r}).touch()")],
        )
        root_cfg, _ = self.make_config("to-root", also=[first_cfg.name, second_cfg.name], with_inbox=False)
        harness = self.root / "to-harness.py"
        harness.write_text(
            "import runpy, sys, time\nfrom pathlib import Path\n"
            "sys.argv = sys.argv[1:]\n"
            "mod = runpy.run_path(sys.argv[0], run_name='chain_to')\n"
            "cl = mod['chainlib']\n"
            "real_mono, jumped = time.monotonic, [False]\n"
            f"ready, nested = Path({str(ready)!r}), Path({str(nested)!r})\n"
            "def fake_mono():\n"
            "    if not jumped[0] and ready.exists() and nested.exists():\n"
            "        jumped[0] = True\n"
            "    return real_mono() + (20000.0 if jumped[0] else 0.0)\n"
            "cl.time.monotonic = fake_mono\n"
            "orig_pass = cl.run_pass\n"
            "def run_pass_wrap(cmd, env, *a, **kw):\n"
            f"    if Path(env.get('SPARKS_CONFIG', '')).name != {first_cfg.name!r}:\n"
            "        cl.time.monotonic = real_mono\n"
            "    return orig_pass(cmd, env, *a, **kw)\n"
            "cl.run_pass = run_pass_wrap\n"
            "sys.exit(mod['main']())\n")
        try:
            res = subprocess.run(
                [sys.executable, str(harness), str(SPARKS), "--chain"],
                env=dict(self.env, SPARKS_CONFIG=str(root_cfg)),
                preexec_fn=self.default_signals,
                capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("a pass ran over 3 h — stopped, the next run retries", res.stdout)
            self.assert_lock_available(owned, "timed-out pass left its intake running")
            self.assertTrue(second_ran.exists())
        finally:
            self.cleanup_group_if_locked(ready, owned)

    def test_chain_cancellation_lets_the_passs_other_children_clean_up(self):
        # A stand-in pass outside intake: it dies on TERM, while its child, as git does, drops its
        # lock file only when asked to end.
        child = ("import os, signal, sys, time\nfrom pathlib import Path\nlock = Path(sys.argv[1])\n"
                 "def end(*_):\n    time.sleep(.1)\n    lock.unlink()\n    os._exit(0)\n"
                 "signal.signal(signal.SIGTERM, end)\nsignal.signal(signal.SIGINT, end)\nlock.write_text(str(os.getppid()))\ntime.sleep(60)\n")
        stand_in = self.root / "stand_in.py"
        stand_in.write_text(
            "import subprocess, sys, time\nfrom pathlib import Path\n"
            f"cmd = [sys.executable, '-c', {child!r}, sys.argv[1]]\n"
            "if sys.argv[2] != 'leave': subprocess.run(cmd)\n"
            "else:\n"
            "    subprocess.Popen(cmd); lock = Path(sys.argv[1])\n"
            "    while not (lock.exists() and lock.read_text()): time.sleep(.02)\n")
        driver = self.root / "clean-driver.py"
        driver.write_text(
            "import signal, sys, threading, time\nfrom pathlib import Path\n"
            f"sys.path.insert(0, {str(SPARKS.parent.parent / 'lib')!r})\nimport chainlib\n"
            "state = {'cancelled': None}\nlock = Path(sys.argv[2])\n"
            "def cancel():\n"
            "    while not (lock.exists() and lock.read_text()): time.sleep(.02)\n"
            "    seen.append(1)\n"
            "    if road == 'timeout': jump[0] = 1000.0\n"
            "    elif road != 'leave': state['cancelled'] = getattr(signal, road)\n"
            "road, seen, jump, real = sys.argv[3], [], [0.0], time.monotonic\n"
            "time.monotonic = lambda: real() + jump[0]\n"
            "watch = threading.Thread(target=cancel, daemon=True)\n"
            "try:\n"
            "    watch.start()\n"
            "    chainlib.run_pass([sys.executable, sys.argv[1], str(lock), road], dict(__import__('os').environ),\n"
            "                      '/', None, (signal.SIGTERM,), state, timeout=60)\n"
            "except chainlib.subprocess.TimeoutExpired: print('timed out')\n"
            "print('never locked' if not seen else 'left' if lock.exists() else 'clean')\n")
        for road, said in (("SIGTERM", "clean"), ("SIGINT", "clean"), ("leave", "clean"),
                           ("timeout", "timed out\nclean")):
            with self.subTest(road=road):
                lock = self.root / f"index-{road}.lock"
                res = subprocess.run([sys.executable, str(driver), str(stand_in), str(lock), road],
                                     env=self.env, capture_output=True, text=True, timeout=30)
                self.assertEqual(res.stdout.strip(), said, res.stderr)

    def test_chain_pass_has_no_terminal_to_stop_at(self):
        # On a terminal, the pass must lead a session of its own: a background group would be
        # stopped by the first child that prompts.
        said = self.root / "tty-said"
        probe = ("import os; from pathlib import Path\n"
                 "try:\n    os.close(os.open('/dev/tty', os.O_RDWR)); r = 'terminal'\n"
                 "except OSError:\n    r = 'none'\n"
                 f"Path({str(said)!r}).write_text(r)")
        cfg, _ = self.make_config("tty-first", intake=[self.command(probe)])
        root_cfg, _ = self.make_config("tty-root", also=[cfg.name], with_inbox=False)
        pid, master = pty.fork()
        if pid == 0:
            try:
                os.execvpe(sys.executable, [sys.executable, str(SPARKS), "--chain"],
                           dict(self.env, SPARKS_CONFIG=str(root_cfg)))
            finally:
                os._exit(127)
        try:
            end = time.monotonic() + 20
            while not (said.exists() and said.read_text()) and time.monotonic() < end:
                time.sleep(.02)
            self.assertTrue(said.exists(), "the pass never ran its command")
            self.assertEqual(said.read_text(), "none")
        finally:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            os.close(master)
            os.waitpid(pid, 0)

    def test_chain_skips_when_chain_lock_is_held(self):
        ran = self.root / "locked-ran"
        first_cfg, _ = self.make_config(
            "locked-first",
            intake=[self.command(f"from pathlib import Path; Path({str(ran)!r}).touch()")],
        )
        root_cfg, _ = self.make_config("locked-root", also=[first_cfg.name], with_inbox=False)
        with (self.root / "state" / "chain.lock").open("w") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            res = subprocess.run([sys.executable, str(SPARKS), "--chain"],
                                 env=dict(self.env, SPARKS_CONFIG=str(root_cfg)),
                                 capture_output=True, text=True, timeout=20)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertFalse(ran.exists())


if __name__ == "__main__":
    unittest.main()
