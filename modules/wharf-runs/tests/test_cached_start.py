"""cached_start/sitecustomize.py: a tool started from the bytecode cache runs as a plain start runs it, and only a
checkout's own tool is started so (wharf-runs-test-time, 2026-12-28); beside.py: whole test files run a few at once;
lanes.sh: blocks of one suite do, on copies of its fixture. Run by test_shards.sh."""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROBE = '''#!/usr/bin/env python3
import argparse, os, sys
print(__spec__, __package__, argparse.ArgumentParser().prog)
print(__name__, __file__, sys.argv, sys.path[0], sys.modules["__main__"].__dict__ is globals(), sys._getframe().f_code.co_filename)
print("runpy" in sys.modules, file=sys.stderr)   # only the importer's road loads it
if sys.argv[1:] == ["boom"]:
    raise ValueError("x")
sys.exit({"seven": 7}.get("".join(sys.argv[1:]), 0))
'''


class CachedStart(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp(prefix="wharf-runs-lanes.")).resolve()
        self.addCleanup(shutil.rmtree, self.t)
        self.mods = self.t / "modules"
        for folder in ("mod/bin", "mod/libexec", "mod/tests", "mod/bin/deep"):
            (self.mods / folder).mkdir(parents=True)
            self.tool(self.mods / folder / "probe")
        self.tool(self.t / "copy")
        (self.t / "link").symlink_to(self.mods / "mod/bin/probe")
        self.env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "WHARF_RUNS_CACHED_MODULES", "PYTHONPYCACHEPREFIX")}

    @staticmethod
    def tool(path, text=PROBE):
        path.write_text(text)
        path.chmod(0o755)

    def limits(self):
        """lighthouse's drive-limits, whose own suite asserts that no cache of it is there."""
        tool = self.mods / "lighthouse/bin/drive-limits"
        tool.parent.mkdir(parents=True)
        self.tool(tool)
        return tool

    def run_it(self, argv, cached, **more):
        env = dict(self.env, **more)
        if cached:
            env.update(PYTHONPATH=str(HERE / "cached_start"), WHARF_RUNS_CACHED_MODULES=str(self.mods))
        p = subprocess.run([str(a) for a in argv], cwd=self.mods / "mod", env=env, capture_output=True, text=True, check=False)
        return p.returncode, p.stdout, p.stderr

    def both(self, argv, claimed):
        """The two starts of `argv` agree; `claimed`: whether the second took the cached road."""
        plain, cached = self.run_it(argv, False), self.run_it(argv, True)
        self.assertEqual(plain[:2], cached[:2], argv)
        self.assertEqual((plain[2].splitlines()[0], cached[2].splitlines()[0]), ("False", str(claimed)), argv)
        self.assertEqual(plain[2].splitlines()[-1] == "ValueError: x", cached[2].splitlines()[-1] == "ValueError: x")

    def test_a_tool_runs_as_a_plain_start_runs_it(self):
        for tool in (self.mods / "mod/bin/probe", self.mods / "mod/libexec/probe", self.t / "link", "bin/probe", "../mod/bin/probe"):
            for word in ("a", "seven", "boom"):
                self.both([tool, word], True)
                self.both([sys.executable, tool, word], True)

    def test_a_copy_a_test_and_an_isolated_start_are_left_alone(self):
        for tool in (self.t / "copy", self.mods / "mod/tests/probe", self.mods / "mod/bin/deep/probe"):
            self.both([sys.executable, tool, "a"], False)
        self.both([sys.executable, "-I", self.mods / "mod/bin/probe", "a"], False)
        self.both([sys.executable, self.limits(), "a"], False)

    def test_an_edited_tool_is_read_again(self):
        tool = self.mods / "mod/bin/probe"
        self.both([tool], True)
        self.tool(tool, PROBE + "print('never')\n")
        self.both([tool], True)
        self.tool(tool, "import sys; print('new'); print('runpy' in sys.modules, file=sys.stderr)\n")
        self.assertEqual(self.run_it([sys.executable, tool], True), (0, "new\n", "True\n"))

    def test_a_start_in_a_folder_that_is_gone_imports_as_ever(self):
        here = f"d=$(mktemp -d {self.t}/gone.XXXXXX); cd $d; rmdir $d; exec {sys.executable} -c 'import json; print(json.__name__)'"
        for cached in (False, True):
            rc, out, _ = self.run_it(["bash", "-c", here], cached)
            self.assertEqual((rc, out), (0, "json\n"))

    def test_off_is_off_under_a_caller_that_had_it_on(self):
        said = f". {HERE}/cached_start.sh; python3 -c 'import os; print(os.environ.get(\"WHARF_RUNS_CACHED_MODULES\"))'"
        on = {"PYTHONPATH": str(HERE / "cached_start"), "WHARF_RUNS_CACHED_MODULES": str(self.mods)}
        self.assertEqual(self.run_it(["bash", "-c", said], False, WHARF_RUNS_CACHED_START="off", **on)[:2], (0, "None\n"))

    def test_a_broken_tool_says_so_and_exits_1(self):
        tool = self.mods / "mod/bin/probe"
        self.tool(tool, "def (:\n")
        for cached in (False, True):
            rc, _, err = self.run_it([sys.executable, tool], cached)
            self.assertEqual((rc, "SyntaxError" in err), (1, True))

    def test_the_cache_is_filled_for_starts_that_never_write_it(self):
        (self.mods / "mod/lib").mkdir()
        self.tool(self.mods / "mod/lib/part.py", "import sys; sys.exit('ran')\n")
        self.tool(self.mods / "mod/bin/broken", "#!/usr/bin/env python3\ndef (:\n")
        self.tool(self.mods / "mod/bin/shell", "#!/bin/sh\nexit 1\n")
        self.limits()
        self.env["PYTHONPYCACHEPREFIX"] = str(self.t / "cache")   # Apple's python3 has one of its own, outside the tree
        prime = [sys.executable, HERE / "cached_start/prime.py", self.mods]
        self.assertEqual(self.run_it(prime, False, PYTHONDONTWRITEBYTECODE="1"), (0, "", ""))   # no file runs
        made = {p.name.split("cpython")[0].rstrip("."): p for p in (self.t / "cache").rglob("*.pyc")}
        self.assertEqual(sorted(made), ["part", "probe"])
        kept = {p: p.stat().st_mtime_ns for p in made.values()}
        self.run_it(prime, False)
        self.assertEqual({p: p.stat().st_mtime_ns for p in made.values()}, kept, "one that is current is left as it is")
        self.both([sys.executable, "-B", self.mods / "mod/bin/probe", "a"], True)
        cut = made["probe"]
        whole = cut.read_bytes()
        cut.write_bytes(whole[:40])
        self.assertEqual(self.run_it(prime, False), (0, "", ""))
        self.assertEqual(cut.read_bytes(), whole, "one cut short is written again")


class Beside(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp(prefix="wharf-runs-lanes.")).resolve()
        self.addCleanup(shutil.rmtree, self.t)

    def files(self, **text):
        """beside.py's words: each file's title is its name."""
        words = []
        for name, body in text.items():
            f = self.t / name.replace("_", ".")
            f.write_text(body)
            words += [f.name, str(f)]
        return [sys.executable, str(HERE / "beside.py"), *words]

    def test_every_file_runs_and_the_exit_counts_the_failed(self):
        argv = self.files(a_py="print('one'); raise SystemExit(3)\n", b_sh="echo two >&2; exit 1\n", c_py="print('three')\n",
                          d_sh="read -r x || echo no input\n", e_py="print('five')\n")
        p = subprocess.run(argv, input="typed\n", capture_output=True, text=True, check=False)
        self.assertEqual((p.returncode, p.stderr), (2, ""), p.stdout)
        for said in ("a.py\none\nFAIL a.py: exit 3\n", "b.sh\ntwo\nFAIL b.sh: exit 1\n", "c.py\nthree\n", "d.sh\nno input\n", "e.py\nfive\n"):
            self.assertIn(said, p.stdout)
        self.assertEqual(subprocess.run(argv[:2], capture_output=True, check=False).returncode, 1, "no file named: refused")

    def test_a_verdict_and_a_title_start_a_line_of_their_own(self):
        p = subprocess.run(self.files(a_sh="printf cut; exit 1\n", b_sh="printf two\n", c_sh="echo three\n"), capture_output=True, text=True, check=False, timeout=60)
        self.assertEqual(p.stdout, "a.sh\ncut\nFAIL a.sh: exit 1\nb.sh\ntwo\nc.sh\nthree\n")

    def test_a_closed_reader_leaves_nothing_running(self):
        """Two files, then two slices: the first one's output meets a closed stdout while the second still runs."""
        hold = f"import os, time; open({str(self.t / 'pid')!r}, 'w').write(str(os.getpid())); time.sleep(300)\n"
        ready = f"import os, time\nwhile not (os.path.exists({str(self.t / 'pid')!r}) and os.path.getsize({str(self.t / 'pid')!r})): time.sleep(0.05)\nprint('x')\n"
        suite = self.t / "suite.py"
        suite.write_text(f"import sys, unittest\nsys.path.insert(0, {str(HERE)!r})\nimport beside\nbeside.width = lambda: 2\n"
                         f"class T(unittest.TestCase):\n    def test_a(self): exec({ready!r})\n    def test_b(self): exec({hold!r})\n"
                         "beside.cases(unittest.defaultTestLoader.loadTestsFromTestCase(T))\n")
        beside = f"import sys; sys.path.insert(0, {str(HERE)!r}); import beside; beside.width = lambda: 2; sys.exit(beside.main(sys.argv[1:]))"
        for argv in ([sys.executable, "-c", beside, *self.files(a_py=ready, b_py=hold)[2:]], [sys.executable, str(suite)]):
            (self.t / "pid").unlink(missing_ok=True)
            reader, writer = os.pipe()
            p = subprocess.Popen(argv, stdout=writer, stderr=subprocess.PIPE, text=True)
            self.addCleanup(p.kill)
            os.close(writer)
            os.close(reader)
            err = p.communicate(timeout=60)[1]
            self.assertIn("BrokenPipeError", err)
            self.assertNotEqual(p.returncode, 0)
            self.assertTrue(until(lambda: gone((self.t / "pid").read_text())), "the other one still runs")

    def test_a_note_ends_where_its_pid_is_another_process_s(self):
        (self.t / "out").write_text("x\n")
        code = (f"import sys; sys.path.insert(0, {str(HERE)!r}); import beside; beside.END_S = 0.2; seen = []\n"
                "def listed():\n    seen.append(1)\n    return {int(sys.argv[3]): (1, 'then' if len(seen) < 3 else 'now')}\n"
                "beside.listed = listed; beside.notes_on('a', sys.argv[1], sys.argv[2], sys.argv[3]); print(len(seen))")
        p = subprocess.run([sys.executable, "-c", code, str(self.t / "out"), str(self.t / "never"), str(os.getpid())], capture_output=True, text=True, check=False, timeout=60)
        self.assertEqual((p.stdout, p.stderr), ("3\n", ""))

    def test_kill_goes_only_to_what_ignored_term(self):
        deaf = "import signal, sys, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('up', flush=True); time.sleep(300)"
        kids = [subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True) for code in (deaf, deaf.replace("SIG_IGN", "SIG_DFL"))]
        for kid in kids:
            self.addCleanup(kid.stdout.close)
            self.addCleanup(kid.wait)
            self.addCleanup(kid.kill)
            self.assertEqual(kid.stdout.readline(), "up\n")
        code = (f"import os, sys; sys.path.insert(0, {str(HERE)!r}); import beside; beside.END_S = 1; kill = os.kill\n"
                "def told(pid, sig):\n    sig in (15, 9) and print(pid, int(sig)); kill(pid, sig)\n"
                "os.kill = told; beside.main(['--end', *sys.argv[1:]])")
        out = subprocess.run([sys.executable, "-c", code, *(str(kid.pid) for kid in kids)], capture_output=True, text=True, check=True, timeout=60).stdout
        self.assertEqual(sorted(out.split("\n")[:-1]), sorted([f"{kids[0].pid} 15", f"{kids[1].pid} 15", f"{kids[0].pid} 9"]))

    def test_one_at_a_time_where_check_sh_is_told_so(self):
        out = subprocess.run([sys.executable, str(HERE / "beside.py"), "--width"], env=dict(os.environ, WHARF_RUNS_CHECK_LANES="1"), capture_output=True, text=True, check=True).stdout
        self.assertEqual(out, "1\n")

    def test_what_starts_as_the_end_comes_is_stopped_too(self):
        """A shell that starts one short tool after another: none writes once end() is back."""
        for k in range(8):
            mark = self.t / f"mark{k}"
            p = subprocess.Popen(["bash", "-c", f"while :; do {sys.executable} -c 'import time; time.sleep(0.05); open(\"{mark}\", \"a\").write(\"x\")'; done"])
            self.assertTrue(until(mark.exists))
            subprocess.run([sys.executable, str(HERE / "beside.py"), "--end", str(p.pid)], check=True, timeout=60)
            size = mark.stat().st_size
            p.wait(timeout=60)
            time.sleep(0.3)
            self.assertEqual(mark.stat().st_size, size)

    def test_a_slice_that_cannot_flush_ends_as_itself(self):
        f = self.t / "suite.py"
        f.write_text(f"import resource, signal, sys, time, unittest\nsys.path.insert(0, {str(HERE)!r})\nimport beside\nbeside.width = lambda: 2\n"
                     "class T(unittest.TestCase):\n    def test_a(self): time.sleep(1)\n"
                     "    def test_b(self): signal.signal(signal.SIGXFSZ, signal.SIG_IGN); resource.setrlimit(resource.RLIMIT_FSIZE, (10, 10)); print('x' * 50)\n"
                     "try:\n    print('ran', beside.cases(unittest.defaultTestLoader.loadTestsFromTestCase(T)))\n"
                     f"except BaseException:\n    open({str(self.t / 'back')!r}, 'w')\n")
        p = subprocess.run([sys.executable, str(f)], capture_output=True, text=True, check=False, timeout=60)
        self.assertIn("ran 0\n", p.stdout)
        self.assertRegex(p.stdout, r"test_a .*ok")
        self.assertFalse((self.t / "back").exists(), "a slice came back into the caller")

    def test_files_print_in_the_order_given(self):
        argv = self.files(a_sh=f"for _ in $(seq 60); do [ -e {self.t}/b ] || sleep 0.05; done; echo one\n", b_sh=f": > {self.t}/b; echo two; exit 1\n", c_sh="echo three\n")
        p = subprocess.run(argv, capture_output=True, text=True, check=False, timeout=60)
        self.assertEqual((p.returncode, p.stdout), (1, "a.sh\none\nb.sh\ntwo\nFAIL b.sh: exit 1\nc.sh\nthree\n"))

    def test_one_suite_shared_out_runs_every_case_once(self):
        body = (f"import sys, unittest\nsys.path.insert(0, {str(HERE)!r})\nimport beside\n"
                "class T(unittest.TestCase):\n"
                "    def test_a(self): pass\n    def test_b(self): pass\n    def test_c(self): pass\n    def test_d(self): pass\n"
                "    def test_e(self): self.assertNotIn('red', sys.argv)\n"
                "print('ran', beside.cases(unittest.defaultTestLoader.loadTestsFromTestCase(T)))\n")
        f = self.t / "suite.py"
        f.write_text(body)
        for word, ran, end in (("green", "ran 5\n", "ok"), ("red", "ran 0\n", "FAIL")):
            p = subprocess.run([sys.executable, str(f), word], capture_output=True, text=True, check=False)
            said = p.stdout + p.stderr
            self.assertIn(ran, p.stdout, said)
            told = [line.split(" ", 1)[0] for line in said.splitlines() if " ... " in line]
            self.assertEqual(sorted(told), ["test_a", "test_b", "test_c", "test_d", "test_e"], said)
            self.assertEqual([line.rsplit(" ", 1)[1] for line in said.splitlines() if line.startswith("test_e ")], [end], said)

    def test_a_run_says_how_far_each_file_got_and_a_cut_one_leaves_none(self):
        pid = self.t / "pid"
        argv = self.files(a_py=f"import os, time\nprint('begun: a failed error', flush=True)\nopen({str(pid)!r}, 'w').write(str(os.getpid()))\ntime.sleep(300)\n")
        p = subprocess.Popen(argv, stdout=subprocess.PIPE, text=True, env=dict(os.environ, BESIDE_NOTE_S="0.2"))
        self.addCleanup(p.kill)
        self.assertEqual(p.stdout.readline(), '  .. a.py: 22 bytes so far, at "begun: a fai-led err-or"\n')   # while it still runs
        until(lambda: pid.exists() and pid.read_text())
        p.send_signal(signal.SIGTERM)
        self.assertEqual((p.communicate(timeout=60)[0], p.returncode), ("a.py\nbegun: a failed error\nFAIL a.py: cut by SIGTERM\n", 143))
        self.assertTrue(until(lambda: gone(pid.read_text())), "the cut file still runs")

    def test_a_cut_suite_of_cases_leaves_no_slice(self):
        f = self.t / "suite.py"
        f.write_text(f"import os, signal, sys, time, unittest\nsignal.signal(signal.SIGHUP, signal.SIG_DFL)   # a nohup run ignores it\nsys.path.insert(0, {str(HERE)!r})\nimport beside\nbeside.width = lambda: 2\n"
                     "class T(unittest.TestCase):\n"
                     f"    def hold(self, k): open({str(self.t)!r} + '/pid' + k, 'w').write(str(os.getpid())); time.sleep(300)\n"
                     "    def test_a(self): self.hold('a')\n    def test_b(self): self.hold('b')\n"
                     "beside.cases(unittest.defaultTestLoader.loadTestsFromTestCase(T))\n")
        pids = [self.t / "pida", self.t / "pidb"]
        for sig in (signal.SIGTERM, signal.SIGHUP):
            for one in pids:
                one.unlink(missing_ok=True)
            p = subprocess.Popen([sys.executable, str(f)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.addCleanup(p.kill)
            self.assertTrue(until(lambda: all(one.exists() and one.read_text() for one in pids)))
            p.send_signal(sig)
            self.assertEqual(p.wait(timeout=60), -sig)
            for one in pids:
                self.assertTrue(until(lambda one=one: gone(one.read_text())), f"a slice still runs after {sig.name}")

    def test_a_cut_file_s_children_go_and_its_last_words_are_kept(self):
        hold = "import os, signal, sys, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(300)"
        argv = self.files(a_sh=f"""trap 'sleep 0.5; echo last words' EXIT
python3 -c "{hold}" {self.t}/pid
""")
        p = subprocess.Popen(argv, stdout=subprocess.PIPE, text=True)
        self.addCleanup(p.kill)
        self.assertTrue(until(lambda: (self.t / "pid").exists() and (self.t / "pid").read_text()))
        p.send_signal(signal.SIGTERM)
        self.assertEqual((p.communicate(timeout=60)[0], p.returncode), ("a.sh\nlast words\nFAIL a.sh: cut by SIGTERM\n", 143))
        self.assertTrue(until(lambda: gone((self.t / "pid").read_text())), "a child that ignores TERM still runs")

    def test_a_suite_that_is_gone_starts_no_more_files(self):
        argv = self.files(**{f"f{k}_sh": f": > {self.t}/ran{k}; sleep 1\n" for k in range(8)})
        suite = self.t / "suite"
        suite.write_text('"$@" &\necho $! > "$0.pid"; wait\n')
        p = subprocess.Popen(["bash", str(suite), *argv], stdout=subprocess.DEVNULL)
        self.addCleanup(p.kill)
        self.assertTrue(until((self.t / "ran0").exists))
        p.kill()
        p.wait(timeout=60)
        self.assertTrue(until(lambda: gone((self.t / "suite.pid").read_text())), "beside.py outlives its suite")
        self.assertLess(len(list(self.t.glob("ran*"))), 8)

    def test_a_suite_of_cases_cut_as_it_prints_ends_by_the_signal(self):
        f = self.t / "suite.py"
        f.write_text(f"import os, sys, time, unittest\nsys.path.insert(0, {str(HERE)!r})\nimport beside\nbeside.width = lambda: 2\n"
                     "class T(unittest.TestCase):\n"
                     "    def test_a(self): print('x' * 400000)\n"
                     f"    def test_b(self): open({str(self.t / 'pid')!r}, 'w').write(str(os.getpid())); time.sleep(300)\n"
                     "beside.cases(unittest.defaultTestLoader.loadTestsFromTestCase(T))\n")
        p = subprocess.Popen([sys.executable, str(f)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(p.kill)
        self.assertEqual(p.stdout.read(5), "slice")   # the rest waits for a reader
        self.assertTrue(until(lambda: (self.t / "pid").exists() and (self.t / "pid").read_text()))
        p.send_signal(signal.SIGTERM)
        time.sleep(0.3)
        _, err = p.communicate(timeout=60)
        self.assertEqual((p.returncode, err), (-signal.SIGTERM, ""))
        self.assertTrue(until(lambda: gone((self.t / "pid").read_text())), "the other slice still runs")


LANED = """set -u
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
echo "$T" > "$SAID/T"
fails=0; mkdir "$T/lib"; printf 'at %s\\n' "$T" > "$T/conf"; printf 'x\\0%s' "$T" > "$T/binary"
mkdir "$T/lib/__pycache__"; : > "$T/lib/__pycache__/m.pyc"
one="$T/a b"; list=(git "--dir=$T/q" "$T/r s"); empty=()
. "$HERE/lanes.sh"
LANE_JOBS=$ROOM
"""


class Lanes(unittest.TestCase):
    def setUp(self):
        self.t = Path(tempfile.mkdtemp(prefix="wharf-runs-lanes.")).resolve()
        self.addCleanup(shutil.rmtree, self.t)

    def suite(self, body, room=3):
        f = self.t / "suite.sh"
        f.write_text(LANED + body)
        env = dict(os.environ, HERE=str(HERE), SAID=str(self.t), ROOM=str(room), TMPDIR=str(self.t))
        return subprocess.Popen(["bash", str(f)], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def test_a_lane_has_a_copy_and_every_name_of_it(self):
        out, _ = self.suite("""lane_copy 1; ( lane_in 1
echo "$T|$one|${#list[@]}|${list[0]}|${list[1]}|${list[2]}|${#empty[@]}|$(cat "$T/conf")|$(ls "$T/lib")|$(tr -d '\\0' < "$T/binary")"
fails=2; echo own > "$T/new"
lane_out ) > "$T/lane1.out" 2>&1 & lane_on 1
lanes_end; echo "end $fails $(ls "$T" | tr '\\n' ' ')"
""").communicate(timeout=120)
        t = (self.t / "T").read_text().strip()
        n = t + "/lane1"
        self.assertEqual(out.splitlines(), [
            "lane 1:", f"{n}|{n}/a b|3|git|--dir={n}/q|{n}/r s|0|at {n}||x{t}", "end 2 binary conf lane1 lane1.out lane1.rc lib "])
        self.assertFalse(Path(t).exists(), "the suite's own cleanup still runs")

    def test_a_lane_that_dies_fails_the_suite(self):
        out, _ = self.suite("""lane_copy 1; ( lane_in 1
echo begun; echo "$never_set"
lane_out ) > "$T/lane1.out" 2>&1 & lane_on 1
lanes_end; echo "end $fails"
""").communicate(timeout=120)
        self.assertIn("lane 1:\nbegun\n", out)
        self.assertIn("  FAIL lane 1 ended before its last line\nend 1\n", out)

    def test_a_note_that_ends_first_fails_no_lane(self):
        out, _ = self.suite("""echo "at $T" > "$T/kept"; echo mine > "$T/lanes"; chmod 444 "$T/kept"
lane_copy 1; ( lane_in 1
sleep 4; cat "$T/lanes" "$T/kept"
lane_out ) > "$T/lane1.out" 2>&1 & lane_on 1
sleep 1; kill $LANE_NOTES; lanes_end; echo "end $fails"   # the note is up by then
""").communicate(timeout=120)
        t = (self.t / "T").read_text().strip()
        self.assertEqual([line for line in out.splitlines() if "Terminated" not in line], ["lane 1:", "mine", f"at {t}/lane1", "end 0"], out)

    def test_no_more_lanes_run_than_the_width(self):
        lane = """lane_copy %(k)d; ( lane_in %(k)d
stamp() { python3 -c "import time; print(time.time_ns())"; }   # a BSD date has no nanoseconds
stamp > "$SAID/in%(k)d"; sleep 1; stamp > "$SAID/out%(k)d"
lane_out ) > "$T/lane%(k)d.out" 2>&1 & lane_on %(k)d
lanes_running; [ "$LANE_N" -le "$ROOM" ] || echo "too many"
"""
        for room in (1, 2):
            out, _ = self.suite("".join(lane % {"k": k} for k in (1, 2, 3)) + 'lanes_end; echo "end $fails"\n', room).communicate(timeout=120)
            spans = [[int((self.t / f"{end}{k}").read_text()) for end in ("in", "out")] for k in (1, 2, 3)]
            most = max(sum(a <= at < b for a, b in spans) for at, _ in spans)
            self.assertEqual((most, "too many" in out, out.splitlines()[-1]), (room, False, "end 0"), out)

    def test_a_suite_that_ends_early_stops_its_lanes_and_says_what_they_had_said(self):
        lane = """lane_copy 1; ( lane_in 1
echo "  FAIL a case in the lane"; python3 -c 'import os, sys, time; open(sys.argv[1], "w").write(str(os.getpid())); time.sleep(300)' "$SAID/pid"
lane_out ) > "$T/lane1.out" 2>&1 & lane_on 1
while [ ! -s "$SAID/pid" ]; do sleep 0.1; done
"""
        for how, rc in (('echo "$never_set"\n', 1), ("sleep 300 & echo $! > \"$SAID/nap\"; : > \"$SAID/ready\"; wait $!\n", -signal.SIGTERM)):
            for old in ("pid", "ready"):
                (self.t / old).unlink(missing_ok=True)
            p = self.suite(lane + how)
            self.addCleanup(p.kill)
            if rc < 0:
                self.assertTrue(until((self.t / "ready").exists))
                p.send_signal(rc * -1)   # first: its child's end wakes it, and a TERM just then cuts off its clean-up
                os.kill(int((self.t / "nap").read_text()), signal.SIGTERM)   # its own child, which would hold the output open
            out = p.communicate(timeout=60)[0]
            self.assertIn("lane 1, cut off:\n  FAIL a case in the lane\n", out)
            self.assertNotEqual(p.returncode, 0)
            self.assertTrue(until(lambda: gone((self.t / "pid").read_text())), "the lane's child still runs")
            time.sleep(0.5)
            self.assertFalse(Path((self.t / "T").read_text().strip()).exists(), "no lane made the scratch folder again")

    def test_a_second_signal_cuts_no_clean_up_and_a_deaf_child_goes_too(self):
        p = self.suite("""lane_copy 1; ( lane_in 1
echo begun; python3 -c 'import os, signal, sys, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); open(sys.argv[1], "w").write(str(os.getpid())); time.sleep(300)' "$SAID/pid"
lane_out ) > "$T/lane1.out" 2>&1 & lane_on 1
while [ ! -s "$SAID/pid" ]; do sleep 0.1; done
: > "$SAID/ready"; while :; do sleep 0.1; done
""")
        self.addCleanup(p.kill)
        self.assertTrue(until((self.t / "ready").exists))
        for _ in range(3):
            p.send_signal(signal.SIGTERM)
            time.sleep(0.4)
        self.assertIn("lane 1, cut off:\nbegun\n", p.communicate(timeout=60)[0])
        self.assertTrue(until(lambda: gone((self.t / "pid").read_text())), "the lane's child still runs")
        self.assertFalse(Path((self.t / "T").read_text().strip()).exists())

    def test_a_dead_lane_s_pid_is_not_signalled(self):
        out, _ = self.suite("""python3() { case "$*" in *--end*) echo "$*" >> "$SAID/kills";; esac; command python3 "$@"; }
lane_copy 1; ( lane_in 1
echo "$never_set"
lane_out ) > "$T/lane1.out" 2>&1 & lane_on 1
echo "$!" > "$SAID/lane"; wait "${LANES#*:}"; exit 3
""").communicate(timeout=120)
        self.assertIn("lane 1, cut off:", out)
        self.assertFalse((self.t / "kills").exists(), (self.t / "kills").read_text() if (self.t / "kills").exists() else "")

    def test_a_stopped_check_shows_what_a_lane_had_said(self):
        """check.sh's own stop, cut from it, around a suite whose lane failed a case."""
        check = (HERE / "check.sh").read_text()
        (self.t / "stop.sh").write_text("lanes=(a b); streamed=0; pids=(); logs=$SAID/logs; mkdir \"$logs\"\n"
                                        + check[check.index("tree() {"):check.index("# Each lane's log is printed with cat")]
                                        + 'bash "$1" > "$logs/lane-1.log" 2>&1 & pids+=($!)\n: > "$logs/lane-1.up"; while :; do sleep 0.1; done\n')
        (self.t / "suite.sh").write_text(LANED + """lane_copy 1; ( lane_in 1
echo "  FAIL a case in the lane"; : > "$SAID/ready"; sleep 300
lane_out ) > "$T/lane1.out" 2>&1 & lane_on 1
while :; do sleep 0.1; done
""")
        env = dict(os.environ, HERE=str(HERE), SAID=str(self.t), ROOM="3", TMPDIR=str(self.t))
        p = subprocess.Popen(["bash", str(self.t / "stop.sh"), str(self.t / "suite.sh")], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(p.kill)
        self.assertTrue(until((self.t / "ready").exists))
        p.send_signal(signal.SIGTERM)
        out = p.communicate(timeout=60)[0]
        self.assertEqual(p.returncode, 143, out)
        self.assertIn("lane 1, cut off:\n  FAIL a case in the lane\n", out)


def until(true):
    end = time.monotonic() + 60
    while not true() and time.monotonic() < end:
        time.sleep(0.05)
    return true()


def gone(pid):
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return True
    return False


if __name__ == "__main__":
    unittest.main()
