#!/usr/bin/env python3
"""Sparks intake on scratch files: no store, app, model, network or grants."""
import fcntl
import json
import os
from pathlib import Path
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


if __name__ == "__main__":
    unittest.main()
