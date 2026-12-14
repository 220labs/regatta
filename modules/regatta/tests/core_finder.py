"""Compatibility cases for the canonical finder, including source bundles without __file__."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SOURCE = Path(sys.argv.pop(1)).read_text(encoding="utf-8")


class CoreFinder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="core-finder-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.cfg = self.root / "config"
        self.cfg.mkdir()
        self.registry = self.root / "claude/plugins/installed_plugins.json"
        self.registry.parent.mkdir(parents=True)
        env = patch.dict(os.environ, {
            "HOME": str(self.root / "hm"), "REGATTA_CONFIG": str(self.cfg),
            "CLAUDE_CONFIG_DIR": str(self.registry.parent.parent),
        }, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.finder = {"__name__": "finder_fixture"}
        exec(compile(SOURCE, "finder_fixture.py", "exec"), self.finder)

    def core(self, rel):
        core = self.root / rel
        (core / "hooks").mkdir(parents=True)
        (core / "hooks/common.py").touch()
        return core

    def test_checkout_override_precedes_config(self):
        env_core = self.core("clone/modules/regatta")
        self.core("configured/modules/regatta")
        (self.cfg / "home").write_text(str(self.root / "configured") + "\n")
        os.environ["REGATTA_HOME"] = str(self.root / "clone")
        self.assertEqual(self.finder["find_hooks"](), str(env_core / "hooks"))

    def test_installed_core_override_precedes_config(self):
        env_core = self.core("installed-core")
        self.core("configured/modules/regatta")
        (self.cfg / "home").write_text(str(self.root / "configured") + "\n")
        os.environ["REGATTA_HOME"] = str(env_core)
        self.assertEqual(self.finder["find_hooks"](), str(env_core / "hooks"))

    def test_sibling_checkout_precedes_override(self):
        sibling = self.core("modules/regatta")
        os.environ["REGATTA_HOME"] = str(self.core("other-core"))
        self.finder["__file__"] = str(self.root / "modules/peer/lib/find_core.py")
        self.assertEqual(self.finder["find_hooks"](), str(sibling / "hooks"))

    def test_sibling_checkout_under_linked_temp_root(self):
        real_temp = self.root / "real-temp"
        real_temp.mkdir()
        linked_temp = self.root / "linked-temp"
        os.symlink(real_temp, linked_temp, target_is_directory=True)
        case = CoreFinder("test_sibling_checkout_precedes_override")
        self.addCleanup(case.doCleanups)
        # Exercise setUp's path normalization even on hosts whose default temp root is plain.
        with patch.object(tempfile, "tempdir", str(linked_temp)):
            case.setUp()
        case.test_sibling_checkout_precedes_override()

    def test_bad_registry_rows_do_not_hide_valid_install(self):
        core = self.core("registered-core")
        for bad in (None, [], "bad", {"installPath": 123}, {"installPath": ""}):
            with self.subTest(row=bad):
                self.registry.write_text(json.dumps({"plugins": {"regatta@regatta": [
                    bad, {"installPath": str(core)},
                ]}}))
                self.assertEqual(self.finder["find_hooks"](), str(core / "hooks"))

    def test_malformed_registry_is_absent(self):
        for payload in ([], None, {"plugins": []}, {"plugins": {"regatta@regatta": 123}},
                        {"plugins": {"regatta@regatta": {"row": {"installPath": "unused"}}}}):
            with self.subTest(payload=payload):
                self.registry.write_text(json.dumps(payload))
                self.assertIsNone(self.finder["find_hooks"]())
        self.registry.write_text("{torn")
        self.assertIsNone(self.finder["find_hooks"]())

    def test_missing_core_hook_and_tool_contracts(self):
        self.assertIsNone(self.finder["add"]())
        for verb in ("hooks", "require"):
            with self.subTest(verb=verb), contextlib.redirect_stderr(io.StringIO()) as err:
                with self.assertRaises(SystemExit) as raised:
                    self.finder[verb]()
                self.assertEqual(raised.exception.code, 2)
                self.assertIn("the regatta core is missing", err.getvalue())


if __name__ == "__main__":
    unittest.main()
