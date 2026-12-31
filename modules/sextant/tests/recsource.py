#!/usr/bin/env python3
"""Offline suite for sextant's recording-source loader (`lib/recsource.py`) and platform isolation."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

MOD = Path(__file__).resolve().parent.parent
ROOT = MOD.parent.parent
sys.path.insert(0, str(MOD / "lib"))
import recsource  # noqa: E402  suite path setup for sextant lib


def _fake_core(modules_dir: Path) -> types.ModuleType:
    """Minimal core stand-in using the real core's load_source logic on a scratch modules tree."""
    real_hooks = ROOT / "modules" / "regatta" / "hooks"
    if str(real_hooks) not in sys.path:
        sys.path.insert(0, str(real_hooks))
    import common  # type: ignore[import-not-found]

    fake = types.ModuleType("fake_core")
    fake.load_source = common.load_source

    def module_path(name: str) -> Path | None:
        p = modules_dir / name
        return p if (p / ".claude-plugin" / "plugin.json").is_file() else None

    fake.module_path = module_path
    return fake


def _write_rig(modules_dir: Path, mod_name: str, lib_name: str, body: str) -> None:
    plug = modules_dir / mod_name / ".claude-plugin"
    plug.mkdir(parents=True, exist_ok=True)
    (plug / "plugin.json").write_text(f'{{"name": "{mod_name}", "version": "0.1.0"}}\n', encoding="utf-8")
    lib = modules_dir / mod_name / "lib"
    lib.mkdir(parents=True, exist_ok=True)
    (lib / lib_name).write_text(body, encoding="utf-8")


VALID_RIG = (
    "API = 1\n"
    "PLATFORM = 'sample'\n"
    "def listed(token, since=None): return []\n"
    "def look(token, file_id, key=None): return {'id': file_id}\n"
    "def fetch(token, file_id, into, key=None): return into\n"
    "def captions(stream_text): return [{'start': 0.0, 'end': 1.0, 'name': '', 'words': stream_text}]\n"
    "def notes(text): return [{'text': text}]\n"
)


class RecsourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._scratch = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._scratch.cleanup)
        root = Path(cls._scratch.name)
        for sub in ("u", "cfg", "cl"):
            (root / sub).mkdir()
        cls._env = {
            "PATH": os.environ.get("PATH", os.defpath),
            "HOME": str(root / "u"),
            "REGATTA_CONFIG": str(root / "cfg"),
            "CLAUDE_CONFIG_DIR": str(root / "cl"),
        }
        if "TZ" in os.environ:
            cls._env["TZ"] = os.environ["TZ"]
        env_patch = patch.dict(os.environ, cls._env, clear=True)
        env_patch.start()
        cls.addClassCleanup(env_patch.stop)

    def test_load_by_stem_and_rig_name(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            mods = Path(td)
            _write_rig(mods, "sample-rig", "samplelib.py", VALID_RIG)
            core = _fake_core(mods)
            m1 = recsource.load("sample-rig", core=core)
            m2 = recsource.load("sample", core=core)
            self.assertIs(m1, m2)
            self.assertEqual(m1.API, 1)
            self.assertEqual(m2.PLATFORM, "sample")
            self.assertEqual(m1.captions("hi"), [{"start": 0.0, "end": 1.0, "name": "", "words": "hi"}])
            self.assertTrue(recsource.available("sample", core=core))
            self.assertTrue(recsource.available("sample-rig", core=core))
            self.assertFalse(recsource.available("missing", core=core))

    def test_refuses_wrong_or_missing_api(self) -> None:
        for label, api_line in (
            ("api2", "API = 2\n"),
            ("api0", "API = 0\n"),
            ("apistr", "API = '1'\n"),
            ("apibool", "API = True\n"),
            ("apinone", ""),
        ):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as td:
                mods = Path(td)
                body = api_line + "\n".join(VALID_RIG.splitlines()[1:]) + "\n"
                _write_rig(mods, f"{label}-rig", f"{label}lib.py", body)
                core = _fake_core(mods)
                with self.assertRaises(recsource.Refused) as ctx:
                    recsource.load(label, core=core)
                self.assertIn("API", str(ctx.exception))
                self.assertFalse(recsource.available(label, core=core))

    def test_refuses_missing_or_noncallable_interface_call(self) -> None:
        for missing_fn in recsource.REQUIRED_CALLS:
            with self.subTest(missing=missing_fn), tempfile.TemporaryDirectory() as td:
                mods = Path(td)
                lines = [ln for ln in VALID_RIG.splitlines() if not ln.startswith(f"def {missing_fn}(")]
                _write_rig(mods, "part-rig", "partlib.py", "\n".join(lines) + "\n")
                core = _fake_core(mods)
                with self.assertRaises(recsource.Refused) as ctx:
                    recsource.load("part-rig", core=core)
                self.assertIn(missing_fn, str(ctx.exception))

        with tempfile.TemporaryDirectory() as td:
            mods = Path(td)
            body = VALID_RIG.replace("def notes(text): return [{'text': text}]", "notes = 42")
            _write_rig(mods, "badcall-rig", "badcalllib.py", body)
            with self.assertRaises(recsource.Refused) as ctx:
                recsource.load("badcall", core=_fake_core(mods))
            self.assertIn("notes", str(ctx.exception))

    def test_refuses_invalid_names_missing_lib_and_broken_syntax(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            mods = Path(td)
            core = _fake_core(mods)
            for bad in ("", "../evil", "a/b", "-rig", "Meet-Rig", "foo-rig-rig", "bad name"):
                with self.assertRaises(recsource.Refused):
                    recsource.load(bad, core=core)
            # Manifest exists but lib file missing.
            plug = mods / "nolib-rig" / ".claude-plugin"
            plug.mkdir(parents=True)
            (plug / "plugin.json").write_text('{"name": "nolib-rig", "version": "0.1.0"}\n', encoding="utf-8")
            with self.assertRaises(recsource.Refused):
                recsource.load("nolib", core=core)
            # Syntax error in lib file.
            _write_rig(mods, "broken-rig", "brokenlib.py", "def oops(:\n")
            with self.assertRaises(recsource.Refused):
                recsource.load("broken", core=core)

    def test_refuses_import_runtime_errors_symlink_loops_and_unreadable_dirs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            mods = Path(td)
            core = _fake_core(mods)
            # Runtime import failures must raise Refused (and make available() return False), leaving sys.modules clean.
            for label, body in (
                ("zdiv", "1 / 0\n"),
                ("nerr", "missing_name\n"),
                ("terr", "1 + 'x'\n"),
            ):
                with self.subTest(label=label):
                    _write_rig(mods, f"{label}-rig", f"{label}lib.py", body)
                    with self.assertRaises(recsource.Refused):
                        recsource.load(label, core=core)
                    self.assertFalse(recsource.available(label, core=core))
                    self.assertNotIn(f"regatta_recsource_{label}", sys.modules)

            # Symlink loop on lib file must raise Refused (not uncaught RuntimeError/OSError).
            loop_lib = mods / "loop-rig" / "lib"
            loop_lib.mkdir(parents=True)
            plug = mods / "loop-rig" / ".claude-plugin"
            plug.mkdir(parents=True)
            (plug / "plugin.json").write_text('{"name": "loop-rig", "version": "0.1.0"}\n', encoding="utf-8")
            (loop_lib / "looplib.py").symlink_to("looplib.py")
            with self.assertRaises(recsource.Refused):
                recsource.load("loop", core=core)
            self.assertFalse(recsource.available("loop", core=core))

            # Unreadable lib/ dir (mode 0o000) must raise Refused (not uncaught PermissionError).
            if os.geteuid() != 0:
                _write_rig(mods, "locked-rig", "lockedlib.py", VALID_RIG)
                locked_lib = mods / "locked-rig" / "lib"
                locked_lib.chmod(0o000)
                try:
                    with self.assertRaises(recsource.Refused):
                        recsource.load("locked", core=core)
                    self.assertFalse(recsource.available("locked", core=core))
                finally:
                    locked_lib.chmod(0o700)

    def test_loaded_by_file_path_like_navigate_still_resolves_core(self) -> None:
        if not (ROOT / "modules" / "meet-rig" / ".claude-plugin" / "plugin.json").is_file():
            print("  skipped: meet-rig is not installed here (an install of sextant alone)")
            return
        script = (
            "import importlib.util\n"
            f"p = {str(MOD / 'lib' / 'recsource.py')!r}\n"
            "spec = importlib.util.spec_from_file_location('path_recsource', p)\n"
            "mod = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(mod)\n"
            "assert mod.available('meet'), 'expected meet available when loaded by path'\n"
            "rig = mod.load('meet')\n"
            "assert rig.API == 1 and rig.PLATFORM == 'meet'\n"
            "print('ok')\n"
        )
        r = subprocess.run(
            [sys.executable, "-I", "-c", script],
            env=self._env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.strip(), "ok")

    def test_ignores_unrelated_common_on_pythonpath(self) -> None:
        if not (ROOT / "modules" / "meet-rig" / ".claude-plugin" / "plugin.json").is_file():
            print("  skipped: meet-rig is not installed here (an install of sextant alone)")
            return
        with tempfile.TemporaryDirectory() as td:
            fake_pp = Path(td)
            (fake_pp / "common.py").write_text("ANSWER = 42\n", encoding="utf-8")
            env = dict(self._env, PYTHONPATH=str(fake_pp))
            for preload in (False, True):
                with self.subTest(preload_common=preload):
                    prefix = "import common; assert common.ANSWER == 42\n" if preload else ""
                    script = (
                        prefix
                        + "import importlib.util, sys\n"
                        + f"p = {str(MOD / 'lib' / 'recsource.py')!r}\n"
                        + "spec = importlib.util.spec_from_file_location('path_recsource', p)\n"
                        + "mod = importlib.util.module_from_spec(spec)\n"
                        + "spec.loader.exec_module(mod)\n"
                        + "assert mod.available('meet'), 'expected meet available with unrelated common on PYTHONPATH'\n"
                        + "rig = mod.load('meet')\n"
                        + "assert rig.API == 1 and rig.PLATFORM == 'meet'\n"
                        + ("assert sys.modules['common'].ANSWER == 42\n" if preload else "")
                        + "print('ok')\n"
                    )
                    r = subprocess.run(
                        [sys.executable, "-c", script],
                        env=env,
                        stdin=subprocess.DEVNULL,
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                    self.assertEqual(r.stdout.strip(), "ok")

    def test_validate_in_process_source(self) -> None:
        src = SimpleNamespace(
            API=1,
            listed=lambda t, s=None: [],
            look=lambda t, fid, key=None: {},
            fetch=lambda t, fid, into, key=None: into,
            captions=lambda s: [],
            notes=lambda t: [],
        )
        self.assertIs(recsource.validate(src, name="by-hand"), src)
        bad = SimpleNamespace(API=2, listed=lambda *a: [])
        with self.assertRaises(recsource.Refused):
            recsource.validate(bad, name="by-hand")

    def test_loads_installed_meet_rig_through_real_core(self) -> None:
        if not (ROOT / "modules" / "meet-rig" / ".claude-plugin" / "plugin.json").is_file():
            print("  skipped: meet-rig is not installed here (an install of sextant alone)")
            return
        rig = recsource.load("meet-rig")
        self.assertEqual(rig.API, 1)
        self.assertEqual(rig.PLATFORM, "meet")
        self.assertIs(recsource.load("meet"), rig)
        blocks = rig.captions("1\n00:00:01,000 --> 00:00:03,000\n[Robin Vale] I will send it at 3:30.\n")
        self.assertEqual(blocks, [{"start": 1.0, "end": 3.0, "name": "Robin Vale", "words": "I will send it at 3:30."}])
        items = rig.notes("Suggested next steps\n* Robin Vale will send the deck by Friday.\n")
        self.assertEqual(items, [{"text": "Robin Vale will send the deck by Friday."}])

    def test_navigate_sparks_and_recsource_name_no_platform(self) -> None:
        # R23: what knows a platform stays in its rig behind recsource; navigate, sparks and recsource name none.
        platform_re = re.compile(
            r"\b(?:meet-rig|teams-rig|zoom-rig|webex-rig|"
            r"meetlib|teamslib|zoomlib|webexlib|"
            r"gemini|meet\.google\.com|zoom\.us|teams\.microsoft\.com|"
            r"drive\.meet\.readonly|Meet Recordings)\b",
            re.I,
        )
        targets = (
            MOD / "bin" / "navigate",
            MOD / "bin" / "sparks",
            MOD / "lib" / "recsource.py",
        )
        hits: list[str] = []
        for path in targets:
            if not path.is_file():
                continue
            for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                m = platform_re.search(line)
                if m:
                    hits.append(f"{path.relative_to(MOD)}:{lineno}: {m.group(0)}")
        self.assertEqual(hits, [], f"platform reference(s) found outside rigs: {hits}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
