"""agy_profile.sh's cases: each way the attended profile can look right and be wrong is a FAIL, and nothing is written."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

LH = Path(__file__).resolve().parent.parent
BIN = LH / "bin" / "vendor-hooks"
KEEP = {k: os.environ[k] for k in ("PATH", "TMPDIR", "LANG", "PYTHONDONTWRITEBYTECODE") if k in os.environ}


def snapshot(root):
    """Every file under ROOT, less the scratch home's Library: Apple's python3 keeps its bytecode cache there."""
    return {str(p): p.read_bytes() if p.is_file() else None for p in sorted(root.rglob("*"))
            if root / "seat" / "Library" not in (p, *p.parents)}


class Profile(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(os.path.realpath(tempfile.mkdtemp()))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = self.tmp / "seat"
        self.gemini = self.home / ".gemini"
        (self.home / ".claude" / "rules").mkdir(parents=True)
        (self.home / ".claude" / "rules" / "a.md").write_text("a rule\n")
        self.gemini.mkdir()
        self.hooks = self.gemini / "config" / "hooks.json"
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.python(f'exec "{sys.executable}" "$@"')
        self.env = {**KEEP, "PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.home),
                    "REGATTA_CONFIG": str(self.tmp / "config"), "REGATTA_STATE": str(self.tmp / "state"),
                    "ACCOUNTS_FILE": str(self.tmp / "none"), "ACCOUNT_ORCA_FILE": str(self.tmp / "none-orca"),
                    "VENDOR_HOOKS_ROOT": str(LH.parent.parent), "AGY_PROOF_APPS": str(self.tmp / "apps")}
        p = patch.dict(os.environ, self.env, clear=True)
        p.start()
        self.addCleanup(p.stop)
        loader = importlib.machinery.SourceFileLoader("profile_vendor_hooks", str(BIN))
        self.vh = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(self.vh)
        self.vh.APP_PATH = self.env["PATH"]
        self.vh.account_home = lambda: self.home
        self.app("app", "2.0")
        self.record("app", "2.0")
        self.assertEqual(self.run_verb("apply")[0], 0)

    def python(self, line):
        (self.bin / "python3").write_text(f"#!/bin/sh\n{line}\n")
        (self.bin / "python3").chmod(0o755)

    def app(self, product, build):
        d = self.tmp / "apps" / f"{product}.app" / "Contents"
        d.mkdir(parents=True)
        ident = "com.google.antigravity" + ("-ide" if product == "ide" else "")
        (d / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": ident, "CFBundleShortVersionString": build}))

    def record(self, product, build, verdict="ok", entry_on=True):
        f = self.tmp / "state" / "agy-proof" / "records.jsonl"
        f.parent.mkdir(parents=True, exist_ok=True)
        with open(f, "a") as out:
            out.write(json.dumps({"product": product, "build": build, "verdict": verdict, "fixture": 1, "date": "2026-12-24",
                                  "ran": 1, "rows": {"edit refused": [verdict, ""]}, "regatta": entry_on}) + "\n")

    def run_verb(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = self.vh.main(list(argv))
        return rc, out.getvalue()

    def edit(self, change):
        cfg = json.loads(self.hooks.read_text())
        change(cfg)
        self.hooks.write_text(json.dumps(cfg))

    def says(self, code, *words, argv=()):
        """The profile exits CODE, a row of that verdict holds each of WORDS, and no file under the scratch folder changed."""
        before = snapshot(self.tmp)
        rc, out = self.run_verb("profile", *argv)
        self.assertEqual(rc, code, out)
        self.assertEqual(snapshot(self.tmp), before)
        rows = [r for r in out.splitlines() if r.startswith({0: "ok", 1: "FAIL", 3: "owed"}[code])]
        for w in words:
            self.assertTrue(any(w in r for r in rows), f"{w!r} in no row of:\n{out}")
        self.assertIn({0: "ready.", 1: "not ready: close the project in Antigravity and use Claude", 3: "not proven"}[code],
                      out.splitlines()[-1])
        return out

    def root(self, **stubs):
        """A checkout whose named hook files are stubs, applied: {vendor_hook, secrets_guard, checkpoint: text or None}."""
        top = self.tmp / "root"
        (top / "modules").mkdir(parents=True)
        for module in LH.parent.iterdir():
            if module.name in ("lighthouse", "wharf"):
                hooks = top / "modules" / module.name / "hooks"
                hooks.mkdir(parents=True)
                for f in module.iterdir():
                    if f.name != "hooks":
                        (hooks.parent / f.name).symlink_to(f)
                for f in (module / "hooks").iterdir():
                    if f.stem not in stubs:
                        (hooks / f.name).symlink_to(f)
                    elif stubs[f.stem] is not None:
                        (hooks / f.name).write_text(stubs[f.stem])
            else:
                (top / "modules" / module.name).symlink_to(module)
        os.environ["VENDOR_HOOKS_ROOT"] = str(top)
        self.run_verb("apply")

    # --- the ready profile, and the three that `check` passed ------------------------------------

    def test_ready(self):
        out = self.says(0, "home: ", "pointer: ", "entry: ", "interpreter: ", "secrets_guard and checkpoint each refused",
                        "ui: app 2.0: tried")
        self.assertIn("Not judged here: whether the UI reads GEMINI.md, the account", out)

    def test_ready_in_a_run_nobody_watches(self):
        os.environ["REGATTA_UNATTENDED"] = "case"
        self.says(0, "secrets_guard and checkpoint each refused")

    def test_an_owners_disable_fails_and_stays(self):
        self.edit(lambda c: c["regatta"].update(enabled=False))
        self.says(1, "disabled by its owner")
        self.run_verb("apply")
        self.assertIs(json.loads(self.hooks.read_text())["regatta"]["enabled"], False)
        rc, out = self.run_verb("check")
        self.assertIn("disabled by its owner", out)
        self.edit(lambda c: c["regatta"].update(Enabled=c["regatta"].pop("enabled")))   # Go reads this spelling too
        self.says(1, "disabled by its owner")
        self.run_verb("apply")
        self.assertIs(json.loads(self.hooks.read_text())["regatta"]["enabled"], False)
        for entry, off in (({"Enabled": False, "enabled": True}, False), ({"enabled": True, "Enabled": False}, True),
                           ({"enabled": False, "Enabled": None}, False),
                           ({"Enabled": False, "enabled": None}, False), ({"enabled": None, "Enabled": False}, True), ({"enabled": None}, False), ({}, False),
                           (None, False)):   # the last one wins, and a null is on
            self.assertIs(self.vh.turned_off(entry), off)

    def test_a_spelling_given_twice_is_read_where_the_file_gives_it_last(self):
        rest = json.dumps(json.loads(self.hooks.read_text())["regatta"]["PreToolUse"])
        for first, between in (("true", "false"), ("false", "true")):
            self.hooks.write_text(f'{{"regatta": {{"enabled": {first}, "Enabled": {between}, "enabled": {first}, "PreToolUse": {rest}}}}}')
            self.says(1, "gives 'enabled' twice")
            self.run_verb("apply")
            self.assertIs(json.loads(self.hooks.read_text())["regatta"]["enabled"], first == "true")

    def test_a_null_matcher_is_not_called_narrowed(self):
        self.edit(lambda c: c["regatta"]["PreToolUse"][0].update(matcher=None))
        self.assertNotIn("narrowed", self.says(1, "not the entry apply writes") or "")
        rc, out = self.run_verb("check")
        self.assertEqual((rc, "narrowed" in out, "not current" in out), (1, False, True), out)

    def test_a_folder_that_refuses_is_a_row(self):
        if not os.geteuid():
            self.skipTest("root reads any mode")
        for folder in (self.gemini / "config", self.gemini):
            for mode in (0o000, 0o444):
                folder.chmod(mode)
                try:
                    rc, out = self.run_verb("profile")
                finally:
                    folder.chmod(0o755)
                self.assertEqual(rc, 1, out)
                self.assertNotIn("Traceback", out)
                self.assertIn("not ready", out)

    def test_a_narrowed_matcher(self):
        self.edit(lambda c: c["regatta"]["PreToolUse"][0].update(matcher="read_file"))
        self.says(1, "narrowed to 'read_file'", "not run, as the entry is not the one")
        rc, out = self.run_verb("check")
        self.assertEqual(rc, 1)
        self.assertIn("narrowed to 'read_file'", out)
        self.run_verb("apply")
        self.says(0)
        self.edit(lambda c: c["regatta"]["PreToolUse"][0].pop("matcher"))   # every tool still, but not as apply writes it
        self.assertNotIn("narrowed", self.says(1, "not the entry apply writes"))
        self.assertNotIn("narrowed", self.run_verb("check")[1])

    def test_a_narrowed_codex_matcher_fails_check(self):
        (self.home / ".codex").mkdir()
        self.run_verb("apply")
        self.assertEqual(self.run_verb("check")[0], 0)
        f = self.home / ".codex" / "hooks.json"
        cfg = json.loads(f.read_text())
        for matcher, code in (("Bash", 1), (None, 1), ("*", 0), (".*", 0), ("gone", 0)):   # as codex_pass judges them
            cfg["hooks"]["PreToolUse"][0]["matcher"] = matcher
            if matcher == "gone":
                del cfg["hooks"]["PreToolUse"][0]["matcher"]
            f.write_text(json.dumps(cfg))
            rc, out = self.run_verb("check")
            self.assertEqual((rc, "narrowed" in out), (code, bool(code)), out)

    def test_a_pointer_that_is_stale_foreign_gone_or_twice(self):
        rule = self.home / ".claude" / "rules" / "b.md"
        rule.write_text("a newer rule\n")
        self.says(1, "GEMINI.md is stale")
        rule.unlink()
        pointer = self.gemini / "GEMINI.md"
        text = pointer.read_text()
        (self.gemini / "config" / "rules").mkdir()
        copy = self.gemini / "config" / "rules" / "old.md"
        copy.write_text("---\ntrigger: always_on\n---\n" + text)
        self.says(1, f"a second copy in {copy}")
        copy.write_text("a rule of the owner's\n")
        (self.gemini / "notes.md").mkdir()
        (self.gemini / "gone.md").symlink_to(self.tmp / "nowhere")
        self.says(0)
        copy.parent.rename(self.tmp / "rules")
        copy.parent.symlink_to(self.tmp / "nowhere")
        self.says(0)
        copy.parent.unlink()
        (self.tmp / "rules").rename(copy.parent)
        if os.geteuid():   # root reads any mode
            for mode in (0o000, 0o444):
                copy.parent.chmod(mode)
                try:
                    rc, out = self.run_verb("profile")
                finally:
                    copy.parent.chmod(0o755)
                self.assertEqual((rc, "what is beside it does not read" in out), (1, True), out)
        pointer.write_text("mine\n")
        self.says(1, "is not ours")
        pointer.unlink()
        self.says(1, "is not there")

    # --- the entry --------------------------------------------------------------------------------

    def test_duplicates(self):
        def twin(c):
            c["old"] = {"PreToolUse": c["regatta"]["PreToolUse"]}
        self.edit(twin)
        self.says(1, "2 handlers of the guards")
        self.edit(lambda c: c.pop("old"))
        self.says(0)

        def spelled(c):
            h = dict(c["regatta"]["PreToolUse"][0]["hooks"][0])
            c["old"] = {"Stop": [dict(h, Command=h.pop("command"))]}
        self.edit(spelled)
        self.says(1, "2 handlers of the guards")
        self.edit(lambda c: c.pop("old"))
        self.edit(lambda c: c["regatta"]["PreToolUse"].append(c["regatta"]["PreToolUse"][0]))
        self.says(1, "2 handlers of the guards")
        self.run_verb("apply")
        good = self.hooks.read_text()
        self.hooks.write_text('{"regatta": {"enabled": false},' + good.lstrip()[1:])
        self.says(1, "gives 'regatta' twice")

    def test_another_tools_entry_is_no_duplicate(self):
        self.edit(lambda c: c.update(orca={"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": "x"}]}]}))
        self.says(0)

    def test_a_file_agys_loader_skips(self):
        good = self.hooks.read_text()
        run = {"type": "command", "command": "x"}

        def spec(**fields):
            return dict(json.loads(good), orca=fields)

        def stop(**fields):
            return spec(Stop=[{**run, **fields}])

        def group(*hooks, **fields):
            return spec(PreToolUse=[{"matcher": "*", "hooks": list(hooks), **fields}])
        # each judged by `agy plugin validate` 1.6.2 on 2026-12-24
        for cfg, where in (({"version": 1}, ("version", "")), ({"": 1}, ("", "")), ({"regatta.old": 1}, ("regatta.old", "")),
                           (spec(enabled="no"), ("orca", "enabled")), (spec(**{"\u017ftop": 1}), ("orca", "\u017ftop")),
                           (spec(PreToolUse=[{"hook\u017f": 1}]), ("orca", "PreToolUse.0.hook\u017f")),
                           (spec(PreToolUse=[{"hook\u017f": [None]}]), ("orca", "PreToolUse.0.hooks.0, which has no command,")),
                           (spec(Enabled=1), ("orca", "Enabled")),
                           (spec(PreToolUse={}), ("orca", "PreToolUse")), (spec(PreToolUse=[1]), ("orca", "PreToolUse.0")),
                           (group(matcher=1), ("orca", "PreToolUse.0.matcher")), (group(hooks={}), ("orca", "PreToolUse.0.hooks")),
                           (stop(timeout="10"), ("orca", "Stop.0.timeout")), (stop(timeout=True), ("orca", "Stop.0.timeout")),
                           (stop(timeout=2**31), ("orca", "Stop.0.timeout")), (stop(timeout=30.0), ("orca", "Stop.0.timeout")),
                           (stop(command=["x"]), ("orca", "Stop.0.command")), (stop(prompt=1), ("orca", "Stop.0.prompt")),
                           (stop(model=1), ("orca", "Stop.0.model")), (stop(type="zz"), ("orca", "Stop.0.type")),
                           (stop(command=""), ("orca", "Stop.0, which has no command,")),
                           (stop(type="prompt"), ("orca", "Stop.0, which has no prompt,")),
                           (spec(Stop=[{"matcher": "*", "hooks": [run]}]), ("orca", "Stop.0, which has no command,")),
                           (spec(enabled=False, stop=[None]), ("orca", "stop.0, which has no command,")),
                           (group(None), ("orca", "PreToolUse.0.hooks.0, which has no command,")),
                           (stop(prompt="y"), ("orca", "Stop.0, a command handler with a prompt,")),
                           (stop(model="flash"), ("orca", "Stop.0, a command handler with a model,")),
                           (stop(type="prompt", prompt="y"), ("orca", "Stop.0, a prompt handler with a command,")),
                           (spec(Stop=[{"type": "prompt", "prompt": "y", "model": "gemini-3-pro"}]), ("orca", "Stop.0.model")),
                           (spec(Stop=[{"type": "prompt", "prompt": "y", "model": " "}]), ("orca", "Stop.0.model")),
                           (stop(type="zz", Type=None), ("orca", "Stop.0.type")),
                           (stop(prompt="y", Prompt=None), ("orca", "Stop.0, a command handler with a prompt,")),
                           (spec(Stop=[{"type": "prompt", "prompt": "y", "model": "zz", "Model": None}]), ("orca", "Stop.0.model")),
                           (spec(PostToolUse=[{"hooks": [{"type": "prompt", "prompt": "y"}]}]),
                            ("orca", "PostToolUse.0.hooks.0, a prompt handler,"))):
            self.assertEqual(list(self.vh.faults(cfg)), [where])
        for cfg in (spec(enabled=None, Stop=None, Zed=1), dict(json.loads(good), orca=None), stop(timeout=None, extra=1), stop(timeout=-1),
                    stop(type=""), stop(matcher=1, hooks=1), spec(Stop=[{"type": "prompt", "prompt": "x"}]), spec(Stop=[{"Command": "x"}]),
                    stop(prompt="", model=""), stop(Command=None), spec(Stop=[{"type": "prompt", "prompt": "y", "model": "Flash", "command": ""}]),
                    spec(Stop=[{"type": "prompt", "prompt": "y", "model": " flash\n"}]), spec(Stop=[{"type": "prompt", "prompt": "y", "model": ""}]),
                    group(run, timeout="x", command=1), group({"type": "prompt", "prompt": "x"}), spec(PreToolUse=[None, {}, {"hooks": None}])):
            self.assertEqual(list(self.vh.faults(cfg)), [])
        for key, fix in (("orca", "correct it"), ("", "correct it"), ("regatta.old", "correct it")):
            self.hooks.write_text(json.dumps(dict(json.loads(good), **{key: 1})))
            self.says(1, f"it refuses the value under {key!r}: {fix}")
        self.hooks.write_text(json.dumps(spec(Stop=[{"type": "prompt", "prompt": "x"}])))
        self.says(0)
        self.hooks.write_text(good.replace('"timeout": 30', '"timeout": NaN'))
        self.says(1, "NaN is no JSON")
        self.hooks.write_text(good.rstrip()[:-1] + ', "deep": {"Zed": ' + "[" * 5000 + "]" * 5000 + "}}")
        self.says(1, f"entry: {self.hooks} ")

    def test_apply_repairs_a_type_that_python_takes_for_the_same(self):
        for change in (lambda c: c["regatta"].update(enabled=1),
                       lambda c: c["regatta"]["PreToolUse"][0]["hooks"][0].update(timeout=30.0)):
            self.edit(change)
            self.says(1, "agy skips this whole file, as it refuses ")
            self.assertEqual(self.run_verb("check")[0], 1)
            self.run_verb("apply")
            self.says(0)

    def test_an_entry_of_another_checkout_is_never_run(self):
        ran = self.tmp / "ran"

        def other(c):
            c["regatta"]["PreToolUse"][0]["hooks"][0]["command"] = f"touch {ran} # /hooks/vendor_hook.py"
        self.edit(other)
        self.says(1, "not the entry apply writes", "not run")
        self.assertFalse(ran.exists())

    def test_no_entry_and_files_that_do_not_read(self):
        self.edit(lambda c: c.pop("regatta"))
        self.says(1, "no `regatta` entry")
        for text, why in (("{not json", "does not read"), ("[]", "is not a JSON object"), ('{"regatta": []}', "no `regatta` entry"),
                          ('{"regatta": {"PreToolUse": {"a": 1}}}', "no `regatta` entry")):
            self.hooks.write_text(text)
            self.says(1, why)
        self.hooks.unlink()
        self.says(1, "entry: no ")

    # --- the interpreter and the guards -----------------------------------------------------------

    def test_the_interpreter(self):
        for line in ("exit 1", "exit 127"):
            self.python(line)
            self.says(1, "does not run, or is older than 3.9")
        (self.bin / "python3").unlink()
        self.vh.APP_PATH = os.environ["PATH"] = str(self.bin)
        self.says(1, "is on none of")

    def test_the_apps_python_is_judged_apart_from_this_shells(self):
        bare = self.tmp / "bare"
        bare.mkdir()
        self.vh.APP_PATH = str(bare)
        out = self.says(1, "interpreter: the app's python3 is on none of")
        self.assertIn("ok     interpreter: this shell's python3", out)

    def test_a_macs_python_stub_is_not_run(self):
        with patch.object(self.vh, "sys", SimpleNamespace(platform="darwin", path=sys.path, executable=sys.executable)), \
             patch.object(self.vh.subprocess, "run", return_value=SimpleNamespace(returncode=2)) as run:
            self.assertIn("is a stub", self.vh.python_problem("/usr/bin/python3", {}))
        self.assertEqual([c.args[0][0] for c in run.call_args_list], ["/usr/bin/xcode-select"])

    def test_a_guard_that_gives_no_answer(self):
        self.root(secrets_guard="import sys; sys.exit(1)\n")
        self.says(1, "let through what secrets_guard must refuse")

    def test_a_secrets_guard_whose_walls_do_not_build(self):
        text = (LH / "hooks" / "secrets_guard.py").read_text()
        self.assertEqual(text.count("    def walls():"), 1)
        self.root(secrets_guard=text.replace("    def walls():", "    def walls():\n        raise ValueError"))
        self.says(1, "let through what secrets_guard must refuse")

    def test_no_bytecode_is_left_beside_the_guards(self):
        self.root(secrets_guard="import cachemark\n")
        (self.tmp / "root/modules/lighthouse/hooks/cachemark.py").write_text("")
        self.says(1, "let through what secrets_guard must refuse")   # says() compares every file, a new __pycache__ too

    def test_a_home_that_is_a_checkout_is_not_touched(self):
        def git(*args):
            subprocess.run(["git", "-C", str(self.home), "-c", "user.name=t", "-c", "user.email=t", *args], check=True,
                           capture_output=True, env={**self.env, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"})
        git("init", "-q", str(self.home))
        (self.home / ".claude" / "workflow.json").write_text('{"checkpoint": true}\n')
        git("add", ".claude")
        git("commit", "-q", "-m", "x")
        git("checkout", "-q", "-b", "claude/x/2026-12-24-t")
        self.says(0)   # says() compares every path, checkpoint's state folder among them

    def test_the_other_guard_that_gives_no_answer(self):
        self.root(checkpoint="import sys; sys.exit(1)\n")
        self.says(1, "let through what checkpoint must refuse")

    def test_a_guard_that_refuses_everything(self):
        self.root(checkpoint="import sys; sys.stderr.write('no'); sys.exit(2)\n")
        self.says(1, "does not pass a plain `ls`")

    def test_an_adapter_that_answers_an_empty_object(self):
        self.root(vendor_hook='ENTRIES = ("guards", "trailer")\nprint("{}")\n')
        self.says(1, "secrets_guard and checkpoint must refuse", "does not pass a plain `ls`")

    def test_a_guard_or_an_adapter_that_is_not_there(self):
        self.root(checkpoint=None)
        self.says(1, "guards: checkpoint is not there")

    def test_an_adapter_from_before_the_one_entry(self):
        self.root(vendor_hook="")
        self.says(1, "vendor_hook.py is not there, or too old")

    # --- the home ---------------------------------------------------------------------------------

    def test_the_home(self):
        self.vh.account_home = lambda: self.tmp / "other"
        out = self.says(1, "an app opened from the Dock gets")
        self.assertNotIn("pointer:", out)
        self.vh.account_home = lambda: self.home
        shutil.rmtree(self.gemini)
        self.says(1, "start Antigravity once")

    def test_a_moved_gemini_home_counts_on_a_mac_alone(self):
        os.environ["GEMINI_CLI_HOME"] = str(self.tmp / "elsewhere")
        self.vh.sys = SimpleNamespace(platform="linux", path=sys.path, executable=sys.executable)
        self.says(0)
        self.vh.sys.platform = "darwin"
        self.says(1, "GEMINI_CLI_HOME is")
        os.environ["GEMINI_CLI_HOME"] = str(self.gemini)
        self.says(0)

    # --- the UI's own proof -----------------------------------------------------------------------

    def test_the_ui_rows(self):
        self.app("ide", "1.0")
        self.says(3, "ui: ide 1.0: no trial yet")
        self.says(0, "ui: app 2.0", argv=("--product", "app"))
        self.says(3, "ui: ide 1.0", argv=("--product", "ide"))
        rule = self.gemini / "config" / "rules" / "agy-proof-global.md"
        rule.parent.mkdir()
        rule.write_text("a trial's\n")
        self.says(3, "is still there", argv=("--product", "app"))
        rule.unlink()
        self.record("app", "2.0", "FAIL")
        self.says(1, "open: edit refused", argv=("--product", "app"))
        with open(self.tmp / "state" / "agy-proof" / "records.jsonl", "a") as f:
            f.write('{"product": "ide", "build": "1.0", "fixture": 1}\n')
        self.says(1, "open: edit refused", argv=("--product", "app"))   # still, beside a record that does not read

    def test_a_trial_made_with_the_entry_off_is_owed(self):
        self.record("app", "2.0", entry_on=False)
        self.says(3, "regatta's entry was off", "a new trial (")
        self.record("app", "2.0", entry_on=None)   # none was recorded
        self.says(3, "unrecorded", "a new trial (")
        self.record("app", "2.0")
        self.says(0)

    def test_an_upgrade_and_a_record_that_does_not_read_are_owed(self):
        shutil.rmtree(self.tmp / "apps")
        self.says(3, "no Antigravity app is installed here")
        for product in ("app", "ide"):
            out = self.says(3, f"no Antigravity {product} is installed here", argv=("--product", product))
            self.assertEqual(out.count("ui: "), 1, out)
        self.app("app", "2.1")
        self.says(3, "the last trial was on 2.0")
        self.says(3, "no Antigravity ide is installed here", argv=("--product", "ide"))
        self.record("app", "2.1")
        self.says(0)
        self.app("ide", "1.0")
        with open(self.tmp / "state" / "agy-proof" / "records.jsonl", "a") as f:
            f.write('{"product": "ide", "build": "1.0", "fixture": 1}\n')
        out = self.says(3, "agy-proof does not answer", argv=("--product", "app"))   # though the app's own row was printed
        self.assertNotIn("ui: app", out)

    def test_usage(self):
        with contextlib.redirect_stderr(io.StringIO()):
            for argv in (["--product"], ["--product", "cli"], ["app"]):
                self.assertEqual(self.vh.main(["profile", *argv]), 2)


if __name__ == "__main__":
    unittest.main()
