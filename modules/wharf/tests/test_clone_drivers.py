"""Offline tests for lib/clone_drivers.py, sync.py's daily clone-drivers sweep,
and bin/repos --clone / status merge-driver integration (ships-default G3)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import fcntl
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

MOD = Path(__file__).resolve().parents[1]
REPO_ROOT = MOD.parents[1]
ATTR_CENSUS = REPO_ROOT / "docs" / "ships-default-2026-12-05" / "probes" / "attr_census.py"


def _git(repo: Path, *args: str, env: dict | None = None, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(
        ["git", "-C", str(repo), *args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    if check and r.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} in {repo} failed ({r.returncode}): {r.stderr}")
    return r


def _init_repo(path: Path, files: dict[str, str] | None = None, bare: bool = False) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if bare:
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(path)],
                       stdin=subprocess.DEVNULL, check=True, timeout=30)
        return path
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)],
                   stdin=subprocess.DEVNULL, check=True, timeout=30)
    for rel, body in (files or {"README.md": "hello\n"}).items():
        p = path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")
    _git(path, "add", "-A")
    _git(path, "commit", "-q", "-m", "init")
    return path


def _load_script(name: str, path: Path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class CloneDriversTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory(prefix="clone-drivers-")
        cls.T = Path(cls.scratch.name).resolve()
        cls.user = cls.T / "user"
        cls.cfg = cls.T / "cfg"
        cls.state = cls.T / "state"
        cls.claude_dir = cls.T / "claude-dir"
        for d in (cls.user / "projects", cls.cfg / "wharf", cls.cfg / "regatta",
                  cls.cfg / "wharf-runs", cls.state, cls.claude_dir / "sessions"):
            d.mkdir(parents=True, exist_ok=True)
        (cls.cfg / "regatta" / "owner").write_text("Sam\n", encoding="utf-8")
        (cls.cfg / "wharf-runs" / "host").write_text("testhost\n", encoding="utf-8")
        cls.gitconfig = cls.T / "gitconfig"
        cls.gitconfig.write_text(
            "[user]\n\tname = Fixture\n\temail = t@t\n"
            "[init]\n\tdefaultBranch = main\n",
            encoding="utf-8",
        )
        clean_env = {
            k: v for k, v in os.environ.items()
            if not k.startswith(("CLAUDE", "DISPATCH_", "REGATTA", "GIT_"))
        }
        clean_env.update({
            "HOME": str(cls.user),
            "REGATTA_CONFIG": str(cls.cfg),
            "REGATTA_STATE": str(cls.state),
            "CLAUDE_CONFIG_DIR": str(cls.claude_dir),
            "GIT_CONFIG_GLOBAL": str(cls.gitconfig),
            "GIT_CONFIG_NOSYSTEM": "1",
            "CLAUDE_HOOK_NO_GITHUB": "1",
            "CLAUDE_HOOK_NO_SHEEP": "1",
            "CLAUDE_HOOK_NO_AUTOFINISH": "1",
            "REGATTA_CONFIG_ON_MOVE": "off",
            "REGATTA_SCOPE_FILES": "off",
            "REGATTA_DRIVE_LIMITS": "off",
            "REGATTA_TOOLS_FETCH": "off",
            "REGATTA_ACCEPT_INVITES": "off",
        })
        cls.env_patch = patch.dict(os.environ, clean_env, clear=True)
        cls.env_patch.start()
        sys.path.insert(0, str(MOD.parent / "regatta" / "tests"))
        import own_config
        own_config.own(str(cls.T), "test_clone_drivers.py", extra=("REGATTA_STATE",))
        sys.path.insert(0, str(MOD / "lib"))
        sys.path.insert(0, str(MOD.parent / "regatta" / "hooks"))
        import clone_drivers
        import common
        cls.cd = clone_drivers
        cls.common = common
        cls.lm = MOD / "bin" / "list-merge"

    @classmethod
    def tearDownClass(cls):
        cls.env_patch.stop()
        cls.scratch.cleanup()

    def _fresh_case(self, name: str) -> tuple[Path, Path, Path]:
        root = self.T / f"case-{name}"
        if root.exists():
            shutil.rmtree(root)
        proj = root / "projects"
        reg = root / "repos.json"
        st = root / "state"
        proj.mkdir(parents=True)
        st.mkdir(parents=True)
        return root, proj, reg

    def _lm_check(self, repo: Path) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(self.lm), "install", str(repo), "--check"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=30,
            env=self.cd.clean_git_env(),
        )

    def test_open_repos_scope_rules_and_fail_closed(self):
        root, proj, _ = self._fresh_case("scope-rules")
        takes = self.common.entry_takes
        reg = {
            "repos": {
                "open-a": {},
                "open-glob": {},
                "org/nested": {},
                "abs-open": {},
                "secret-lit": {},
                "sec-glob": {},
                "sec-abs": {},
                "sec-abs-glob": {},
                "sec-truthy": {},
                "unscoped": {},
            },
            "scopes": {
                "open": {"repos": ["open-a", "open-*", "org/*", str(proj / "abs-open")]},
                "priv": {
                    "confidential": True,
                    "repos": ["secret-lit", "sec-*", str(proj / "sec-abs"), str(proj / "sec-abs-*")],
                },
                "priv-str": {"confidential": "yes", "repos": ["sec-truthy"]},
            },
        }
        got = self.cd.open_repos(reg, takes, proj)
        self.assertEqual(got, ["open-a", "open-glob", "org/nested", "abs-open"])

        # An open umbrella `*` must never expose a confidential repo (literal, glob or absolute).
        reg_umbrella = {
            "repos": dict(reg["repos"]),
            "scopes": {
                "umbrella": {"repos": ["*"]},
                "priv": reg["scopes"]["priv"],
                "priv-str": reg["scopes"]["priv-str"],
            },
        }
        got_u = self.cd.open_repos(reg_umbrella, takes, proj)
        self.assertEqual(got_u, ["open-a", "open-glob", "org/nested", "abs-open", "unscoped"])

        # Symlinked projects root spelling (simulates macOS /var -> /private/var) still matches confidential abs entries.
        proj_alias = proj.parent / "projects-link"
        proj_alias.symlink_to(proj)
        reg_alias = {
            "repos": {"open-a": {}, "sec-abs": {}, "sec-abs-glob": {}},
            "scopes": {
                "umbrella": {"repos": ["*"]},
                "priv": {
                    "confidential": True,
                    "repos": [str(proj_alias / "sec-abs"), str(proj_alias / "sec-abs-*")],
                },
            },
        }
        self.assertEqual(self.cd.open_repos(reg_alias, takes, proj), ["open-a"])
        self.assertEqual(self.cd.open_repos(reg_alias, takes, proj_alias), ["open-a"])

        # Cross-host Linux / alternate-home absolute confidential entries and worktree entries
        # under an umbrella `*` scope must exclude confidential repos (matching common.confidential_takes).
        linux_proj = root / "linux-home" / "projects"
        wt_parts = (".claude", "worktrees")
        reg_xhost = {
            "repos": {"open-a": {}, "secret": {}, "nx/one": {}, "foo": {}, "bar": {}},
            "scopes": {
                "umbrella": {"repos": ["*"]},
                "priv": {
                    "confidential": True,
                    "repos": [
                        "/srv/other-host/projects/secret",
                        "/srv/other-host/projects/nx/*",
                        "/".join(("/srv/other-host/projects/foo", *wt_parts, "x")),
                        str(linux_proj / "bar" / wt_parts[0] / wt_parts[1] / "y"),
                    ],
                },
            },
        }
        self.assertEqual(self.cd.open_repos(reg_xhost, takes, linux_proj), ["open-a"])
        for ckey in ("secret", "nx/one", "bar"):
            self.assertTrue(self.common.confidential_takes(reg_xhost, ckey, linux_proj))
        self.assertFalse(self.common.confidential_takes(reg_xhost, "open-a", linux_proj))

        # Cross-check against attr_census.py when present (absent on public twin).
        if ATTR_CENSUS.is_file():
            census_mod = _load_script("attr_census_cmp", ATTR_CENSUS)
            self.assertEqual(got, census_mod.open_repos(reg, takes, proj.resolve()))
            self.assertEqual(got_u, census_mod.open_repos(reg_umbrella, takes, proj.resolve()))

        # No scopes key => every repo is unscoped => empty list.
        self.assertEqual(self.cd.open_repos({"repos": {"open-a": {}}}, takes, proj), [])

        # An open scope with no `repos` key has no members and stops nobody else's; a confidential one refuses.
        reg_bare = {"repos": {"open-a": {}}, "scopes": {"new": {"yard": "x"}, "pub": {"repos": ["open-a"]}}}
        self.assertEqual(self.cd.open_repos(reg_bare, takes, proj), ["open-a"])

        # Malformed shapes and non-canonical relative keys fail closed with ValueError.
        bad_regs = [
            "not-a-dict",
            {"repos": ["a"], "scopes": {}},
            {"repos": {"a": {}}, "scopes": ["x"]},
            {"repos": {"": {}}, "scopes": {}},
            {"repos": {"/abs": {}}, "scopes": {}},
            {"repos": {"../escape": {}}, "scopes": {}},
            {"repos": {".": {}}, "scopes": {}},
            {"repos": {"secret/": {}}, "scopes": {"u": {"repos": ["*"]}, "p": {"confidential": True, "repos": ["secret"]}}},
            {"repos": {"./secret": {}}, "scopes": {"u": {"repos": ["*"]}, "p": {"confidential": True, "repos": ["secret"]}}},
            {"repos": {"org//secret": {}}, "scopes": {"u": {"repos": ["*"]}, "p": {"confidential": True, "repos": ["org/secret"]}}},
            {"repos": {"org/./secret": {}}, "scopes": {"u": {"repos": ["*"]}}},
            {"repos": {"org\\secret": {}}, "scopes": {"u": {"repos": ["*"]}}},
            {"repos": {"secret\0x": {}}, "scopes": {"u": {"repos": ["*"]}}},
            {"repos": {"a": {}}, "scopes": {"s": "not-a-dict"}},
            {"repos": {"a": {}}, "scopes": {"s": {"repos": 5}}},
            {"repos": {"a": {}}, "scopes": {"s": {"repos": None}}},
            {"repos": {"a": {}}, "scopes": {"u": {"repos": ["*"]}, "s": {"confidential": True}}},
            {"repos": {"a": {}}, "scopes": {"s": {"repos": ["a", 1]}}},
            {"repos": {"a": {}}, "scopes": {"s": {"confidential": True, "repos": 5}}},
        ]
        for bad in bad_regs:
            with self.assertRaises(ValueError, msg=f"expected ValueError for {bad!r}"):
                self.cd.open_repos(bad, takes, proj)

    def test_confidential_and_unscoped_never_opened_or_written(self):
        root, proj, reg_path = self._fresh_case("never-touched")
        open_a = _init_repo(proj / "open-a")
        open_b = _init_repo(proj / "open-b", files={".gitattributes": "TODO.md merge=text\n", "README.md": "b\n"})
        open_c = _init_repo(proj / "org" / "open-c")
        sec_lit = _init_repo(proj / "secret-lit")
        sec_glob = _init_repo(proj / "sec-glob")
        sec_abs = _init_repo(proj / "sec-abs")
        unscoped = _init_repo(proj / "unscoped")
        # Open-scope entries whose checkout path symlinks to a confidential or unscoped repo must never touch the target.
        open_link = proj / "open-link"
        open_link.symlink_to(sec_lit)
        open_unscoped_link = proj / "open-unscoped-link"
        open_unscoped_link.symlink_to(unscoped)

        reg = {
            "repos": {
                "open-a": {},
                "open-b": {},
                "org/open-c": {},
                "open-link": {},
                "open-unscoped-link": {},
                "secret-lit": {},
                "sec-glob": {},
                "sec-abs": {},
                "unscoped": {},
            },
            "scopes": {
                "pub": {"repos": ["open-a", "open-b", "org/*", "open-link", "open-unscoped-link", "secret-lit", "sec-*"]},
                "priv": {
                    "confidential": True,
                    "repos": ["secret-lit", "sec-glob*", str(sec_abs)],
                },
            },
        }
        reg_path.write_text(json.dumps(reg), encoding="utf-8")

        protected = (sec_lit, sec_glob, sec_abs, unscoped)
        before = {
            p: (
                (p / ".git" / "config").read_bytes(),
                (p / ".git" / "info" / "attributes").read_bytes()
                if (p / ".git" / "info" / "attributes").exists() else None,
            )
            for p in protected
        }

        # Run open_repos + sweep_run in a child process tracing open/scandir/listdir/Popen on all
        # confidential and unscoped paths (never opened, listed or invoked), plus os.stat/os.lstat/
        # os.path.realpath on relative confidential, unscoped, and sec_abs/.git paths.
        audit_probe = root / "audit_probe.py"
        audit_probe.write_text(
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "sys.path.insert(0, sys.argv[2])\n"
            "import clone_drivers as cd\n"
            "all_forbidden = [str(Path(p).resolve()) for p in json.loads(sys.argv[4])]\n"
            "stat_forbidden = [str(Path(p).resolve()) for p in json.loads(sys.argv[5])]\n"
            "hits = []\n"
            "def record(ev, text, targets):\n"
            "    for f in targets:\n"
            "        if f in text:\n"
            "            hits.append((ev, text))\n"
            "class Wrap:\n"
            "    def __init__(self, name, fn):\n"
            "        self.name, self.fn = name, fn\n"
            "    def __call__(self, *a, **kw):\n"
            "        if a:\n"
            "            record(self.name, str(a[0]), stat_forbidden)\n"
            "        return self.fn(*a, **kw)\n"
            "os.stat = Wrap('os.stat', os.stat)\n"
            "os.lstat = Wrap('os.lstat', os.lstat)\n"
            "os.path.realpath = Wrap('os.path.realpath', os.path.realpath)\n"
            "def hook(event, args):\n"
            "    if event not in ('open', 'os.scandir', 'os.listdir', 'subprocess.Popen'):\n"
            "        return\n"
            "    record(event, ' '.join(str(a) for a in args), all_forbidden)\n"
            "sys.addaudithook(hook)\n"
            "res = cd.sweep_run(projects=Path(sys.argv[3]))\n"
            "print(json.dumps({'res': list(res), 'hits': hits}))\n",
            encoding="utf-8",
        )
        # First audit without open-link/open-unscoped-link so realpath cannot mention targets; then verify symlinks.
        reg_no_link = json.loads(reg_path.read_text(encoding="utf-8"))
        for k in ("open-link", "open-unscoped-link"):
            del reg_no_link["repos"][k]
            reg_no_link["scopes"]["pub"]["repos"].remove(k)
        reg_path.write_text(json.dumps(reg_no_link), encoding="utf-8")

        env = dict(os.environ, CLAUDE_REPOS_JSON=str(reg_path))
        stat_protected = (sec_lit, sec_glob, unscoped, sec_abs / ".git")
        probe_out = subprocess.run(
            [
                sys.executable, str(audit_probe),
                str(MOD / "lib"), str(MOD.parent / "regatta" / "hooks"),
                str(proj),
                json.dumps([str(p) for p in protected]),
                json.dumps([str(p) for p in stat_protected]),
            ],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env, timeout=60, check=True,
        )
        data = json.loads(probe_out.stdout.splitlines()[-1])
        self.assertEqual(data["res"], [3, 0])
        self.assertEqual(data["hits"], [], f"confidential/unscoped paths touched: {data['hits']}")

        # Now include open-link (symlink -> secret-lit): sweep skips it and never opens/writes secret-lit.
        reg_path.write_text(json.dumps(reg), encoding="utf-8")
        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_path)}):
            ok_n, fail_n = self.cd.sweep_run(projects=proj)
        self.assertEqual((ok_n, fail_n), (3, 0))

        for p in (open_a, open_b, open_c):
            r = self._lm_check(p)
            self.assertEqual(r.returncode, 0, f"{p.name} failed --check: {r.stdout} {r.stderr}")
        # R10 preserved: open-b's committed TODO.md rule is not shadowed in info/attributes.
        b_attrs = (open_b / ".git" / "info" / "attributes").read_text(encoding="utf-8")
        self.assertNotIn("TODO.md", b_attrs)
        self.assertIn("CHANGELOG.md merge=union", b_attrs)
        self.assertIn("docs/**/*.md merge=keel", b_attrs)

        for p in protected:
            after_cfg = (p / ".git" / "config").read_bytes()
            after_attr = ((p / ".git" / "info" / "attributes").read_bytes()
                          if (p / ".git" / "info" / "attributes").exists() else None)
            self.assertEqual((after_cfg, after_attr), before[p], f"{p.name} was modified!")
            self.assertNotEqual(self._lm_check(p).returncode, 0, f"{p.name} unexpectedly has drivers")

    def test_daily_stamp_locking_switches_and_detached_child(self):
        root, proj, reg_path = self._fresh_case("stamp-lock")
        _init_repo(proj / "open-a")
        _init_repo(proj / "secret")
        _init_repo(proj / "unscoped")
        reg = {
            "repos": {"open-a": {}, "secret": {}, "unscoped": {}},
            "scopes": {
                "pub": {"repos": ["open-a"]},
                "priv": {"confidential": True, "repos": ["secret"]},
            },
        }
        reg_path.write_text(json.dumps(reg), encoding="utf-8")

        # Scratch copy of wharf with a recording stand-in bin/list-merge.
        sw = root / "wharf"
        (sw / "hooks").mkdir(parents=True)
        (sw / "lib").mkdir(parents=True)
        (sw / "bin").mkdir(parents=True)
        shutil.copy2(MOD / "hooks" / "sync.py", sw / "hooks" / "sync.py")
        shutil.copytree(MOD / "lib", sw / "lib", dirs_exist_ok=True)
        call_log = root / "lm.log"
        stub_lm = sw / "bin" / "list-merge"
        stub_lm.write_text(
            "#!/usr/bin/env python3\n"
            "import os, sys\n"
            "with open(os.environ['SWEEP_LOG'], 'a', encoding='utf-8') as f:\n"
            "    f.write(' '.join(sys.argv[1:]) + '\\n')\n",
            encoding="utf-8",
        )
        stub_lm.chmod(0o755)

        runner = root / "run_spawn.py"
        runner.write_text(
            "import importlib.util, sys\n"
            "spec = importlib.util.spec_from_file_location('sync', sys.argv[1])\n"
            "m = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(m)\n"
            "print(m.spawn_clone_drivers())\n",
            encoding="utf-8",
        )
        home_dir = root / "u"
        home_dir.mkdir(parents=True)
        (home_dir / "projects").symlink_to(proj)
        default_stamp = home_dir / ".local" / "state" / "regatta" / "clone-drivers-sweep"

        def run_spawn(mode: str = "inline", reg_file: Path | None = reg_path, state_override: str | None = None):
            env = {k: v for k, v in os.environ.items() if k not in ("REGATTA_STATE", "CLAUDE_REPOS_JSON")}
            env.update({
                "HOME": str(home_dir),
                "REGATTA_CONFIG": str(root / "cfg"),
                "SWEEP_LOG": str(call_log),
                "REGATTA_CLONE_DRIVERS_SWEEP": mode,
            })
            (root / "cfg" / "regatta").mkdir(parents=True, exist_ok=True)
            (root / "cfg" / "regatta" / "projects").write_text(str(proj) + "\n", encoding="utf-8")
            (root / "cfg" / "home").write_text(str(REPO_ROOT) + "\n", encoding="utf-8")
            if reg_file is not None:
                env["CLAUDE_REPOS_JSON"] = str(reg_file)
            if state_override is not None:
                env["REGATTA_STATE"] = state_override
            return subprocess.run(
                [sys.executable, str(runner), str(sw / "hooks" / "sync.py")],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env, timeout=30, check=True,
            ).stdout.strip()

        def calls() -> list[str]:
            return call_log.read_text(encoding="utf-8").splitlines() if call_log.exists() else []

        # Off switches: no call, no stamp.
        for off_val in ("off", "0", "no"):
            self.assertEqual(run_spawn(mode=off_val), "False")
        self.assertEqual(calls(), [])
        self.assertFalse(default_stamp.exists())

        # Missing registry: no call, no stamp.
        self.assertEqual(run_spawn(mode="inline", reg_file=None), "False")
        self.assertEqual(calls(), [])
        self.assertFalse(default_stamp.exists())

        # Torn registry & dangling symlink: fail closed, no call, no stamp.
        torn = root / "torn.json"
        torn.write_text('{"repos": {"open-a": {}}, "scopes":', encoding="utf-8")
        self.assertEqual(run_spawn(mode="inline", reg_file=torn), "False")
        dangling = root / "dangling.json"
        dangling.symlink_to(root / "nonexistent.json")
        self.assertEqual(run_spawn(mode="inline", reg_file=dangling), "False")
        self.assertEqual(calls(), [])
        self.assertFalse(default_stamp.exists())

        # First inline run (default .local/state/regatta under the home folder): sweeps open-a only, writes stamp.
        self.assertEqual(run_spawn(mode="inline"), "True")
        self.assertEqual(calls(), [f"install {proj / 'open-a'}"])
        self.assertTrue(default_stamp.is_file())
        lock_file = default_stamp.with_name(default_stamp.name + ".lock")
        lock_ino = lock_file.stat().st_ino

        # Second run within 24 hours: held by stamp.
        self.assertEqual(run_spawn(mode="inline"), "False")
        self.assertEqual(len(calls()), 1)

        # Backwards clock step (stamp in the future): still held.
        future = time.time() + 120
        os.utime(default_stamp, (future, future))
        self.assertEqual(run_spawn(mode="inline"), "False")
        self.assertEqual(len(calls()), 1)

        # Stamp older than 24 hours: sweeps again and refreshes stamp, keeping lock inode stable.
        old = time.time() - 86405
        os.utime(default_stamp, (old, old))
        self.assertEqual(run_spawn(mode="inline"), "True")
        self.assertEqual(len(calls()), 2)
        self.assertEqual(lock_file.stat().st_ino, lock_ino)
        self.assertEqual(run_spawn(mode="inline"), "False")

        # Detached mode (REGATTA_CLONE_DRIVERS_SWEEP empty): child runs and stamps.
        custom_state = root / "custom-state"
        custom_stamp = custom_state / "clone-drivers-sweep"
        self.assertEqual(run_spawn(mode="", state_override=str(custom_state)), "True")
        deadline = time.monotonic() + 30.0
        while len(calls()) < 3 and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual(len(calls()), 3)
        self.assertTrue(custom_stamp.is_file())

        # Detached mode does NOT run open_repos() synchronously in sync.py.
        det_stamp = root / "det-no-open-repos" / "clone-drivers-sweep"
        det_done = root / "det-done"
        noop = root / "noop.py"
        noop.write_text(f"from pathlib import Path\nPath({str(det_done)!r}).write_text('ok')\n", encoding="utf-8")
        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_path), "REGATTA_CLONE_DRIVERS_SWEEP": ""}), \
                patch.object(self.cd, "open_repos", side_effect=AssertionError("open_repos must not run synchronously")):
            self.assertTrue(self.cd.spawn_sweep(noop, stamp=det_stamp))
        t_det = time.monotonic() + 5.0
        while not det_done.exists() and time.monotonic() < t_det:
            time.sleep(0.05)
        self.assertTrue(det_done.exists())

        # Concurrent starts + held lock on sweep_due directly.
        conc_stamp = root / "conc-state" / "clone-drivers-sweep"
        conc_stamp.parent.mkdir(parents=True)
        with open(conc_stamp.with_name(conc_stamp.name + ".lock"), "a", encoding="utf-8") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.assertFalse(self.cd.sweep_due(conc_stamp))
            self.assertFalse(conc_stamp.exists())
        with ThreadPoolExecutor(max_workers=8) as pool:
            due = list(pool.map(lambda _: self.cd.sweep_due(conc_stamp), range(8)))
        self.assertEqual(due.count(True), 1, due)

    def test_bounded_sweep_broken_clone_and_git_dir_isolation(self):
        root, proj, reg_path = self._fresh_case("bounded")
        healthy = _init_repo(proj / "healthy")
        broken = proj / "broken"
        broken.mkdir(parents=True)
        (broken / ".git").write_text(f"gitdir: {root / 'gone'}\n", encoding="utf-8")
        unrelated = _init_repo(root / "unrelated")
        reg_path.write_text(json.dumps({
            "repos": {"broken": {}, "healthy": {}},
            "scopes": {"pub": {"repos": ["broken", "healthy"]}},
        }), encoding="utf-8")

        # Broken gitdir is skipped without invoking list-merge; GIT_DIR pointing elsewhere does not redirect install.
        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_path), "GIT_DIR": str(unrelated / ".git")}):
            ok_n, fail_n = self.cd.sweep_run(projects=proj)
        self.assertEqual((ok_n, fail_n), (1, 0))
        self.assertEqual(self._lm_check(healthy).returncode, 0)
        self.assertNotEqual(self._lm_check(unrelated).returncode, 0)

        # A failing list-merge on one healthy clone counts as failed without stopping the rest of the sweep.
        healthy2 = _init_repo(proj / "healthy2")
        reg_path.write_text(json.dumps({
            "repos": {"healthy": {}, "healthy2": {}},
            "scopes": {"pub": {"repos": ["healthy", "healthy2"]}},
        }), encoding="utf-8")
        partial_lm = root / "partial-lm"
        partial_lm.write_text(
            "#!/usr/bin/env python3\nimport os, sys\n"
            "sys.exit(2 if os.path.basename(sys.argv[-1]) == 'healthy' else 0)\n",
            encoding="utf-8",
        )
        partial_lm.chmod(0o755)
        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_path)}):
            ok_n, fail_n = self.cd.sweep_run(projects=proj, tool=partial_lm)
        self.assertEqual((ok_n, fail_n), (1, 1))
        self.assertTrue(healthy2.is_dir())

        # Slow stand-in list-merge: bounded child is killed promptly.
        slow_lm = root / "slow-lm"
        slow_lm.write_text("#!/usr/bin/env python3\nimport time\ntime.sleep(30)\n", encoding="utf-8")
        slow_lm.chmod(0o755)
        t0 = time.monotonic()
        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_path)}):
            ok_n, fail_n = self.cd.sweep_run(projects=proj, tool=slow_lm, budget=1.0, per_clone=0.5)
        elapsed = time.monotonic() - t0
        self.assertLess(elapsed, 8.0, f"sweep_run did not bound slow child ({elapsed:.1f}s)")
        self.assertEqual(ok_n, 0)
        self.assertGreaterEqual(fail_n, 1)

    def test_a_gone_gitdir_reads_the_same_in_every_git_wording(self):
        repo = _init_repo(self.T / "worded" / "repo")
        real, stand_in = shutil.which("git"), self.T / "worded" / "bin" / "git"
        stand_in.parent.mkdir()
        for words in ("not a git repository: /x/.git/worktrees/wt",   # before git 2.56
                      "gitfile does not point to a valid repository: /x/wt/.git",   # 2.56
                      "invalid gitfile format: /x/wt/.git"):
            stand_in.write_text('#!/bin/sh\ncase "$2 $3" in "%s rev-parse") echo "fatal: %s" >&2; exit 128;; esac\n'
                                'exec "%s" "$@"\n' % (repo, words, real), encoding="utf-8")
            stand_in.chmod(0o755)
            with self.subTest(words=words), patch.dict(
                    os.environ, {"PATH": f"{stand_in.parent}{os.pathsep}{os.environ['PATH']}"}):
                self.assertEqual(self.cd.check_clone(repo), "merge drivers UNREAD (not a git repository)")

    def test_timed_out_install_leaves_no_config_lock(self):
        root, proj, reg_path = self._fresh_case("term-first")
        clone = _init_repo(proj / "one")
        reg_path.write_text(json.dumps({
            "repos": {"one": {}}, "scopes": {"pub": {"repos": ["one"]}},
        }), encoding="utf-8")
        lock = clone / ".git" / "config.lock"
        # The stand-in exits on SIGTERM at once, as list-merge does; its child holds the lock and,
        # as git does, removes it on SIGTERM, here after a moment.
        child = (
            "import os, signal, sys, time\n"
            "def stop(*_):\n    time.sleep(0.4); os.unlink(sys.argv[1]); os._exit(1)\n"
            "signal.signal(signal.SIGTERM, stop)\n"
            "open(sys.argv[1], 'x').close()\ntime.sleep(60)\n"
        )
        holder = root / "holder.py"
        holder.write_text(child, encoding="utf-8")
        held_lm = root / "held-lm"
        held_lm.write_text(
            "import os, subprocess, sys\n"
            f"subprocess.run([sys.executable, {str(holder)!r}, os.path.join(sys.argv[-1], '.git', 'config.lock')])\n",
            encoding="utf-8",
        )
        seen = []
        real_stop = self.cd._stop_group

        def spy_stop(proc, grace):
            seen.append(lock.exists())
            real_stop(proc, grace)

        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_path)}), \
                patch.object(self.cd, "_stop_group", side_effect=spy_stop), \
                patch.object(self.cd, "TERM_GRACE", 20.0):
            self.assertEqual(self.cd.sweep_run(projects=proj, tool=held_lm, budget=60, per_clone=5), (0, 1))
        self.assertEqual(seen, [True], "the stand-in never took the lock before its bound")
        self.assertFalse(lock.exists(), "a timed-out install left config.lock behind")

        # One that ignores SIGTERM is still ended, once the grace is over.
        deaf_lm = root / "deaf-lm"
        deaf_pid = root / "deaf.pid"
        deaf_lm.write_text(
            "import os, signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
            f"open({str(deaf_pid)!r}, 'w').write(str(os.getpid()))\ntime.sleep(60)\n",
            encoding="utf-8",
        )
        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_path)}), patch.object(self.cd, "TERM_GRACE", 0.5):
            self.assertEqual(self.cd.sweep_run(projects=proj, tool=deaf_lm, budget=60, per_clone=5), (0, 1))
        with self.assertRaises(ProcessLookupError):
            os.kill(int(deaf_pid.read_text()), 0)

    def test_sweep_order_varies_and_no_clone_starts_on_a_sliver(self):
        root, proj, reg_path = self._fresh_case("order")
        names = [f"r{i}" for i in range(4)]
        for name in names:
            _init_repo(proj / name)
        reg_path.write_text(json.dumps({
            "repos": {n: {} for n in names}, "scopes": {"pub": {"repos": ["*"]}},
        }), encoding="utf-8")
        calls: list[tuple[str, float]] = []

        def fake_install(_lm, clone, timeout, _env):
            calls.append((clone.name, timeout))
            return 0

        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_path)}), \
                patch.object(self.cd, "_run_bounded_install", side_effect=fake_install):
            with patch.object(self.cd.random, "sample", side_effect=lambda seq, k: list(reversed(seq))[:k]):
                self.assertEqual(self.cd.sweep_run(projects=proj, budget=600, per_clone=30), (4, 0))
            self.assertEqual([n for n, _ in calls], names[::-1])
            self.assertEqual({t for _, t in calls}, {30})
            # A budget under the per-clone bound still serves one clone, and starts no second on what is left.
            calls.clear()
            self.assertEqual(self.cd.sweep_run(projects=proj, budget=20, per_clone=30), (1, 0))
            self.assertLessEqual(calls[0][1], 20)

    def test_session_start_hook_and_attr_census_end_to_end(self):
        root, proj, reg_path = self._fresh_case("e2e-census")
        session_repo = _init_repo(proj / "open-session")
        stale_one = _init_repo(proj / "open-stale")
        stale_nested = _init_repo(proj / "org" / "open-nested")
        secret_repo = _init_repo(proj / "secret")
        unscoped_repo = _init_repo(proj / "unscoped")
        reg_path.write_text(json.dumps({
            "repos": {
                "open-session": {},
                "open-stale": {},
                "org/open-nested": {},
                "secret": {},
                "unscoped": {},
            },
            "scopes": {
                "pub": {"repos": ["open-*", "org/*"]},
                "priv": {"confidential": True, "repos": ["secret"]},
            },
        }), encoding="utf-8")

        if ATTR_CENSUS.is_file():
            before = subprocess.run(
                [sys.executable, str(ATTR_CENSUS), "--registry", str(reg_path), "--projects-root", str(proj)],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=True,
            )
            self.assertIn("both docs and TODO (G3): 0", before.stdout)

        cfg = root / "cfg"
        (cfg / "regatta").mkdir(parents=True)
        (cfg / "wharf").mkdir(parents=True)
        (cfg / "regatta" / "owner").write_text("Sam\n", encoding="utf-8")
        (cfg / "regatta" / "projects").write_text(str(proj) + "\n", encoding="utf-8")
        (cfg / "home").write_text(str(REPO_ROOT) + "\n", encoding="utf-8")
        state = root / "state"
        env = dict(os.environ, REGATTA_CONFIG=str(cfg), REGATTA_STATE=str(state),
                   CLAUDE_REPOS_JSON=str(reg_path), REGATTA_CLONE_DRIVERS_SWEEP="")

        # Fire real hooks/sync.py as a SessionStart hook in session_repo (detached sweep).
        r = subprocess.run(
            [sys.executable, str(MOD / "hooks" / "sync.py")],
            input=json.dumps({"cwd": str(session_repo)}),
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
            check=True,
        )
        self.assertEqual(r.returncode, 0)
        self.assertTrue((state / "clone-drivers-sweep").is_file())

        # Wait boundedly for detached sweep child to finish installing drivers on stale clones.
        deadline = time.monotonic() + 45.0
        while time.monotonic() < deadline:
            if all(self._lm_check(p).returncode == 0 for p in (session_repo, stale_one, stale_nested)):
                break
            time.sleep(0.1)
        for p in (session_repo, stale_one, stale_nested):
            chk = self._lm_check(p)
            self.assertEqual(chk.returncode, 0, f"{p.name} missing drivers after session start: {chk.stdout}")

        # Confidential and unscoped repos still have no drivers installed.
        for p in (secret_repo, unscoped_repo):
            self.assertNotEqual(self._lm_check(p).returncode, 0)
            self.assertFalse((p / ".git" / "info" / "attributes").exists())

        if ATTR_CENSUS.is_file():
            after = subprocess.run(
                [sys.executable, str(ATTR_CENSUS), "--registry", str(reg_path), "--projects-root", str(proj)],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30, check=True,
            )
            self.assertIn("registered repos of open scopes: 3; cloned here: 3; unread: 0", after.stdout)
            self.assertIn("both docs and TODO (G3): 3", after.stdout)

    def test_repos_clone_and_status(self):
        root, proj, reg_path = self._fresh_case("repos-cli")
        # Local bare remote for repos --clone, reached through GIT_CONFIG_GLOBAL url.insteadOf (zero network).
        remotes = root / "remotes"
        seed = _init_repo(root / "seed", files={"README.md": "fresh\n"})
        bare = _init_repo(remotes / "o" / "fresh.git", bare=True)
        _git(seed, "push", "-q", str(bare), "main:main")

        stale = _init_repo(proj / "stale-open")
        custom = _init_repo(proj / "custom-open")
        _git(custom, "config", "--local", "merge.union.driver", "custom-driver %O %A %B")
        ok_open = _init_repo(proj / "ok-open")
        ok_inst, _ = self.cd.install_clone(ok_open)
        self.assertTrue(ok_inst)
        secret = _init_repo(proj / "secret")
        unscoped = _init_repo(proj / "unscoped")
        open_link = proj / "open-link"
        open_link.symlink_to(secret)

        reg = {
            "repos": {
                "fresh": {"github": "o/fresh"},
                "stale-open": {},
                "custom-open": {},
                "ok-open": {},
                "open-link": {},
                "secret": {},
                "unscoped": {},
            },
            "scopes": {
                "pub": {"repos": ["fresh", "stale-open", "custom-open", "ok-open", "open-link", "secret"]},
                "priv": {"confidential": True, "repos": ["secret"]},
            },
        }
        reg_path.write_text(json.dumps(reg), encoding="utf-8")

        gc = root / "gitconfig"
        gc.write_text(
            "[user]\n\tname = Fixture\n\temail = t@t\n"
            "[init]\n\tdefaultBranch = main\n"
            f'[url "{remotes}/"]\n\tinsteadOf = https://github.com/\n',
            encoding="utf-8",
        )
        repos_mod = _load_script("repos_under_test", MOD / "bin" / "repos")
        repos_mod.PROJECTS = proj
        repos_mod.ssh_works = lambda: False

        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_path), "GIT_CONFIG_GLOBAL": str(gc)}):
            note = repos_mod.clone("fresh", reg["repos"]["fresh"])
            self.assertIn("pre-push guard and merge drivers installed", note or "")
            fresh = proj / "fresh"
            self.assertTrue((fresh / ".git" / "hooks" / "pre-push").is_file())
            chk = self._lm_check(fresh)
            self.assertEqual(chk.returncode, 0, f"cloned repo failed --check: {chk.stdout} {chk.stderr}")

            # Verify repos.status reports failing open-scope clones and never calls list-merge on
            # confidential, unscoped, or symlink-to-confidential clones.
            checked_paths: list[str] = []
            orig_check = repos_mod.clone_drivers.check_clone

            def spy_check(repo, *a, **k):
                checked_paths.append(Path(repo).name)
                return orig_check(repo, *a, **k)

            with patch.object(repos_mod.clone_drivers, "check_clone", side_effect=spy_check):
                st_fresh = repos_mod.status("fresh", reg["repos"]["fresh"])
                st_ok = repos_mod.status("ok-open", reg["repos"]["ok-open"])
                st_stale = repos_mod.status("stale-open", reg["repos"]["stale-open"])
                st_custom = repos_mod.status("custom-open", reg["repos"]["custom-open"])
                st_secret = repos_mod.status("secret", reg["repos"]["secret"])
                st_unscoped = repos_mod.status("unscoped", reg["repos"]["unscoped"])
                st_link = repos_mod.status("open-link", reg["repos"]["open-link"])

            self.assertEqual(sorted(checked_paths), ["custom-open", "fresh", "ok-open", "stale-open"])
            self.assertNotIn("merge drivers", st_fresh)
            self.assertNotIn("merge drivers", st_ok)
            self.assertIn("merge drivers MISSING (list-merge install)", st_stale)
            self.assertIn("merge drivers DIFFERS (list-merge install)", st_custom)
            self.assertNotIn("merge drivers", st_secret)
            self.assertNotIn("merge drivers", st_unscoped)
            self.assertNotIn("merge drivers", st_link)

            # A failed list-merge install during clone reports cleanly without failing clone().
            _init_repo(remotes / "o" / "badlm.git", bare=True)
            _git(seed, "push", "-q", str(remotes / "o" / "badlm.git"), "main:main")
            reg["repos"]["badlm"] = {"github": "o/badlm"}
            reg["scopes"]["pub"]["repos"].append("badlm")
            reg_path.write_text(json.dumps(reg), encoding="utf-8")
            with patch.object(repos_mod.clone_drivers, "install_clone", return_value=(False, "boom")):
                bad_note = repos_mod.clone("badlm", reg["repos"]["badlm"])
            self.assertIn("merge drivers FAILED: boom", bad_note or "")

            # An empty remote (unborn HEAD) cloned by repos --clone still gets drivers and R10 attributes.
            _init_repo(remotes / "o" / "empty.git", bare=True)
            reg["repos"]["empty"] = {"github": "o/empty"}
            reg["scopes"]["pub"]["repos"].append("empty")
            reg_path.write_text(json.dumps(reg), encoding="utf-8")
            empty_note = repos_mod.clone("empty", reg["repos"]["empty"])
            self.assertIn("pre-push guard and merge drivers installed", empty_note or "")
            self.assertEqual(self._lm_check(proj / "empty").returncode, 0)

            # Once the install has done all it does, an owner's own driver is named as kept, not as owed.
            self.assertTrue(self.cd.install_clone(custom)[0])
            self.assertEqual(self.cd.check_clone(custom), "merge drivers CUSTOM (kept; list-merge install --force replaces)")

            # Non-executable list-merge surfaces clearly in check_clone.
            noexec = root / "lm-noexec"
            shutil.copy2(self.lm, noexec)
            noexec.chmod(0o644)
            self.assertEqual(
                self.cd.check_clone(stale, tool=noexec),
                "merge drivers UNEXECUTABLE (chmod +x list-merge)",
            )

            # Existing confidential/unscoped clones are skipped by clone() and untouched.
            self.assertIsNone(repos_mod.clone("secret", {"github": "o/fresh"}))
            self.assertIsNone(repos_mod.clone("unscoped", {"github": "o/fresh"}))

            # Torn scopes fail closed: status checks no clone with list-merge.
            bad_reg = root / "bad-scopes.json"
            bad_reg.write_text(json.dumps({
                "repos": {"stale-open": {}},
                "scopes": {"priv": {"confidential": True, "repos": 5}},
            }), encoding="utf-8")
            with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(bad_reg)}):
                called = []
                with patch.object(repos_mod.clone_drivers, "check_clone", side_effect=lambda *a, **k: called.append(a) or ""):
                    st_torn = repos_mod.status("stale-open", {})
                self.assertEqual(called, [])
                self.assertNotIn("merge drivers", st_torn)

        # End-to-end CLI invocation of bin/repos (status only).
        cfg = root / "cli-cfg"
        (cfg / "regatta").mkdir(parents=True)
        (cfg / "wharf-runs").mkdir(parents=True)
        (cfg / "regatta" / "projects").write_text(str(proj) + "\n", encoding="utf-8")
        (cfg / "wharf-runs" / "host").write_text("testhost\n", encoding="utf-8")
        cli_env = dict(os.environ, REGATTA_CONFIG=str(cfg), CLAUDE_REPOS_JSON=str(reg_path),
                       GIT_CONFIG_GLOBAL=str(gc))
        cli = subprocess.run(
            [sys.executable, str(MOD / "bin" / "repos")],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, env=cli_env, timeout=60, check=True,
        )
        lines = {ln.strip().split()[0]: ln for ln in cli.stdout.splitlines()[1:] if ln.strip()}
        self.assertIn("merge drivers MISSING", lines["stale-open"])
        self.assertIn("merge drivers CUSTOM", lines["custom-open"])
        self.assertNotIn("merge drivers", lines["fresh"])
        self.assertNotIn("merge drivers", lines["ok-open"])
        self.assertNotIn("merge drivers", lines["secret"])
        self.assertNotIn("merge drivers", lines["unscoped"])
        self.assertNotIn("UNREAD on every clone", cli.stdout)
        self.assertNotEqual(self._lm_check(secret).returncode, 0)
        self.assertNotEqual(self._lm_check(unscoped).returncode, 0)

        # Scopes that do not read stop the daily install; the status says so, once.
        torn = subprocess.run(
            [sys.executable, str(MOD / "bin" / "repos")],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            env=dict(cli_env, CLAUDE_REPOS_JSON=str(bad_reg)), timeout=60, check=True,
        )
        self.assertEqual(torn.stdout.count("merge drivers UNREAD on every clone"), 1, torn.stdout)

    def test_git_entry_anchors_worktrees_empty_git_and_non_default_projects(self):
        root, proj, reg_path = self._fresh_case("git-anchors")
        open_ok = _init_repo(proj / "open-ok")
        sec1 = _init_repo(proj / "secret1")
        sec2 = _init_repo(proj / "secret2")
        sec3 = _init_repo(proj / "secret3")
        sec4 = _init_repo(proj / "secret4")
        unsc = _init_repo(proj / "unscoped")

        # (a) .git symlink into confidential repo
        open_gitlink = proj / "open-gitlink"
        open_gitlink.mkdir()
        (open_gitlink / ".git").symlink_to(sec1 / ".git")

        # (b) real linked worktrees pointing to confidential and unscoped repos
        open_wt = proj / "open-wt"
        _git(sec2, "worktree", "add", "-q", "-b", "wt-sec", str(open_wt))
        open_wt_unsc = proj / "open-wt-unsc"
        _git(unsc, "worktree", "add", "-q", "-b", "wt-unsc", str(open_wt_unsc))

        # Positive control: a linked worktree of an open-scope repo IS accepted.
        open_wt_ok = proj / "open-wt-ok"
        _git(open_ok, "worktree", "add", "-q", "-b", "wt-open", str(open_wt_ok))

        # (c) nested registered open repo with an EMPTY .git/ directory inside confidential secret3
        nested_empty = sec3 / "open-c"
        (nested_empty / ".git").mkdir(parents=True)

        # (d) symlinked worktree of confidential repo under non-default projects root (proj != common.PROJECTS)
        sec4_wt = sec4 / ".claude" / "worktrees" / "topic"
        _git(sec4, "worktree", "add", "-q", "-b", "wt-sec4", str(sec4_wt))
        open_link_wt = proj / "open-link-wt"
        open_link_wt.symlink_to(sec4_wt)

        # (e) symlink to an unregistered/unscoped repo outside projects
        outside_unreg = _init_repo(root / "outside-unreg")
        open_link_out = proj / "open-link-outside"
        open_link_out.symlink_to(outside_unreg)

        # (f) symlink to a nested repo inside confidential secret1
        sec1_sub = _init_repo(sec1 / "nested-sub")
        open_link_sub = proj / "open-link-sec1-sub"
        open_link_sub.symlink_to(sec1_sub)

        # (g) open-scope repo with a symlinked .git/commondir pointing at secret1/.git
        open_sym_cd = _init_repo(proj / "open-sym-commondir")
        cd_target = root / "cd-target"
        cd_target.write_text(str(sec1 / ".git") + "\n", encoding="utf-8")
        (open_sym_cd / ".git" / "commondir").symlink_to(cd_target)

        reg = {
            "repos": {
                "open-ok": {},
                "open-wt-ok": {},
                "open-gitlink": {},
                "open-wt": {},
                "open-wt-unsc": {},
                "secret3/open-c": {},
                "open-link-wt": {},
                "open-link-outside": {},
                "open-link-sec1-sub": {},
                "open-sym-commondir": {},
                "secret1": {},
                "secret2": {},
                "secret3": {},
                "secret4": {},
                "unscoped": {},
            },
            "scopes": {
                "pub": {
                    "repos": [
                        "open-ok", "open-wt-ok", "open-gitlink", "open-wt",
                        "open-wt-unsc", "secret3/open-c", "open-link-wt",
                        "open-link-outside", "open-link-sec1-sub", "open-sym-commondir",
                    ],
                },
                "priv": {"confidential": True, "repos": ["secret1", "secret2", "secret3", "secret4"]},
            },
        }
        reg_path.write_text(json.dumps(reg), encoding="utf-8")

        protected = (sec1, sec2, sec3, sec4, unsc, outside_unreg, sec1_sub)
        before = {
            p: (
                (p / ".git" / "config").read_bytes(),
                (p / ".git" / "info" / "attributes").read_bytes()
                if (p / ".git" / "info" / "attributes").exists() else None,
            )
            for p in protected
        }

        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_path)}):
            ok_n, fail_n = self.cd.sweep_run(projects=proj)
        self.assertEqual((ok_n, fail_n), (2, 0))  # open-ok and open-wt-ok only
        self.assertEqual(self._lm_check(open_ok).returncode, 0)

        for p in protected:
            after_cfg = (p / ".git" / "config").read_bytes()
            after_attr = ((p / ".git" / "info" / "attributes").read_bytes()
                          if (p / ".git" / "info" / "attributes").exists() else None)
            self.assertEqual((after_cfg, after_attr), before[p], f"{p.name} was modified!")

        # GIT_CEILING_DIRECTORIES defense-in-depth: even direct install_clone on empty nested .git/
        # fails instead of walking upward into secret3/.git.
        ok_direct, _ = self.cd.install_clone(nested_empty)
        self.assertFalse(ok_direct)
        self.assertEqual((sec3 / ".git" / "config").read_bytes(), before[sec3][0])

        # bin/repos skips check_clone on all excluded gitdir/symlink/empty-.git entries.
        repos_mod = _load_script("repos_anchors", MOD / "bin" / "repos")
        repos_mod.PROJECTS = proj
        checked: list[str] = []
        orig_check = repos_mod.clone_drivers.check_clone
        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_path)}), \
                patch.object(repos_mod.clone_drivers, "check_clone",
                             side_effect=lambda r, *a, **k: checked.append(Path(r).name) or orig_check(r, *a, **k)):
            for key in (
                "open-ok", "open-gitlink", "open-wt", "open-wt-unsc", "secret3/open-c",
                "open-link-wt", "open-link-outside", "open-link-sec1-sub", "open-sym-commondir",
            ):
                st = repos_mod.status(key, {})
                if key != "open-ok":
                    self.assertNotIn("merge drivers", st, f"{key} should not report merge drivers: {st}")
        self.assertEqual(checked, ["open-ok"])

        # Cross-host confidential sweep: never writes confidential repos listed by another host's path.
        xroot = root / "xhost-proj"
        xopen = _init_repo(xroot / "open-a")
        xsec = _init_repo(xroot / "secret")
        xnx = _init_repo(xroot / "nx" / "one")
        xfoo = _init_repo(xroot / "foo")
        xreg = root / "xhost-repos.json"
        xreg.write_text(json.dumps({
            "repos": {"open-a": {}, "secret": {}, "nx/one": {}, "foo": {}},
            "scopes": {
                "umbrella": {"repos": ["*"]},
                "priv": {
                    "confidential": True,
                    "repos": [
                        "/srv/other-host/projects/secret",
                        "/srv/other-host/projects/nx/*",
                        str(xroot / "foo" / ".claude" / "worktrees" / "x"),
                    ],
                },
            },
        }), encoding="utf-8")
        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(xreg)}):
            self.assertEqual(self.cd.sweep_run(projects=xroot), (1, 0))
        self.assertEqual(self._lm_check(xopen).returncode, 0)
        for xp in (xsec, xnx, xfoo):
            self.assertNotEqual(self._lm_check(xp).returncode, 0)
            self.assertFalse((xp / ".git" / "info" / "attributes").exists())

    def test_fault_resilience_symlink_loops_and_bad_state_env(self):
        root, proj, reg_path = self._fresh_case("resilience")
        session_repo = _init_repo(proj / "open-session")
        # Symlink loop in a confidential scope's repos AND indirect clone symlink loop.
        loop_a = root / "loop_a"
        loop_b = root / "loop_b"
        loop_a.symlink_to(loop_b)
        loop_b.symlink_to(loop_a)
        open_loop = proj / "open-loop"
        loop_c = root / "loop_c"
        loop_d = root / "loop_d"
        loop_c.symlink_to(loop_d)
        loop_d.symlink_to(loop_c)
        open_loop.symlink_to(loop_c)

        reg_path.write_text(json.dumps({
            "repos": {"open-session": {}, "open-loop": {"hosts": []}},
            "scopes": {
                "pub": {"repos": ["open-session", "open-loop"]},
                "priv": {"confidential": True, "repos": [str(loop_a)]},
            },
        }), encoding="utf-8")

        cfg = root / "cfg"
        (cfg / "regatta").mkdir(parents=True)
        (cfg / "wharf").mkdir(parents=True)
        (cfg / "wharf-runs").mkdir(parents=True)
        (cfg / "regatta" / "owner").write_text("Sam\n", encoding="utf-8")
        (cfg / "regatta" / "projects").write_text(str(proj) + "\n", encoding="utf-8")
        (cfg / "wharf-runs" / "host").write_text("testhost\n", encoding="utf-8")
        (cfg / "home").write_text(str(REPO_ROOT) + "\n", encoding="utf-8")

        # (1) Confidential symlink loop + indirect clone symlink loop: sync.py and bin/repos both succeed cleanly.
        env_loop = dict(os.environ, REGATTA_CONFIG=str(cfg), REGATTA_STATE=str(root / "st1"),
                        CLAUDE_REPOS_JSON=str(reg_path), REGATTA_CLONE_DRIVERS_SWEEP="inline")
        r_sync = subprocess.run(
            [sys.executable, str(MOD / "hooks" / "sync.py")],
            input=json.dumps({"cwd": str(session_repo)}),
            capture_output=True, text=True, env=env_loop, timeout=30, check=True,
        )
        self.assertNotIn("sync hook failed", r_sync.stdout)

        r_repos = subprocess.run(
            [sys.executable, str(MOD / "bin" / "repos")],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env_loop, timeout=30, check=True,
        )
        self.assertIn("open-session", r_repos.stdout)

        # Direct call on indirect clone symlink loop fails closed without raising RuntimeError.
        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_path)}):
            open_keys, reg_obj, common_mod = self.cd.open_state(proj)
            self.assertTrue(self.cd.clone_resolves_excluded(open_loop, "open-loop", open_keys, reg_obj, proj, common_mod))
            self.assertFalse(self.cd.clone_is_open_checkout(open_loop, "open-loop", open_keys, reg_obj, proj, common_mod))

        # (2) Unresolvable ~user in REGATTA_STATE: sync.py succeeds cleanly and does not drop notes.
        env_bad_state = dict(os.environ, REGATTA_CONFIG=str(cfg), REGATTA_STATE="~no_such_user_xyz_999/state",
                             CLAUDE_REPOS_JSON=str(reg_path), REGATTA_CLONE_DRIVERS_SWEEP="")
        r_bad = subprocess.run(
            [sys.executable, str(MOD / "hooks" / "sync.py")],
            input=json.dumps({"cwd": str(session_repo)}),
            capture_output=True, text=True, env=env_bad_state, timeout=30, check=True,
        )
        self.assertNotIn("sync hook failed", r_bad.stdout)
        with patch.dict(os.environ, {"REGATTA_STATE": "~no_such_user_xyz_999/state", "REGATTA_CLONE_DRIVERS_SWEEP": ""}):
            self.assertFalse(self.cd.spawn_sweep(MOD / "hooks" / "sync.py"))

        # (3) Even if spawn_clone_drivers raises unexpectedly, sync.py's main() keeps earlier notes and later steps.
        import contextlib
        import io
        sync_mod = _load_script("sync_resilience", MOD / "hooks" / "sync.py")
        emitted = []
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, env_loop, clear=False))
            for attr, kw in (
                ("tend_repo", {"return_value": (["prior-user-note"], ["prior-model-note"])}),
                ("overlay_workflow", {"return_value": []}),
                ("scope_files_notes", {"return_value": []}),
                ("spawn_scope_files", {}),
                ("drive_limits_notes", {"return_value": []}),
                ("spawn_drive_limits", {}),
                ("secrets_notes", {"return_value": []}),
                ("user_settings_notes", {"return_value": ([], [])}),
                ("tools_notes", {"return_value": []}),
                ("spawn_tools", {}),
                ("config_notes", {"return_value": []}),
                ("spawn_config", {}),
                ("spawn_accept_invitations", {}),
                ("merge_driver_note", {"return_value": []}),
                ("spawn_clone_drivers", {"side_effect": RuntimeError("boom")}),
                ("sheep_notes", {"return_value": ["later-sheep-note"]}),
                ("sitting_notes", {"return_value": []}),
                ("emit", {"side_effect": lambda u, m: emitted.append((list(u), list(m)))}),
            ):
                stack.enter_context(patch.object(sync_mod, attr, **kw))
            stack.enter_context(patch.object(sys, "argv", ["sync.py"]))
            stack.enter_context(patch.object(sys, "stdin", io.StringIO(json.dumps({"cwd": str(session_repo)}))))
            sync_mod.main()
        self.assertEqual(len(emitted), 1)
        self.assertIn("prior-user-note", emitted[0][0])
        self.assertIn("later-sheep-note", emitted[0][0])
        self.assertTrue(any("clone drivers sweep: boom" in x for x in emitted[0][0]))
        self.assertIn("prior-model-note", emitted[0][1])

    def test_review_round2_scope_matching_and_git_internals(self):
        root, proj, _ = self._fresh_case("round2-fixes")
        takes = self.common.entry_takes
        wt_parts = (".claude", "worktrees")

        # Finding 1: registered worktree key under a confidential repo is excluded by open_repos()
        # before sweep_run() ever opens files inside the confidential repository.
        sec_wt_base = _init_repo(proj / "secret-wt-base")
        sec_wt_dir = sec_wt_base / wt_parts[0] / wt_parts[1] / "x"
        _git(sec_wt_base, "worktree", "add", "-q", "-b", "wt-x", str(sec_wt_dir))
        wt_key = "/".join(("secret-wt-base", *wt_parts, "x"))
        reg_wt = {
            "repos": {"secret-wt-base": {}, wt_key: {}},
            "scopes": {
                "umbrella": {"repos": ["*"]},
                "priv": {"confidential": True, "repos": ["secret-wt-base"]},
            },
        }
        self.assertEqual(self.cd.open_repos(reg_wt, takes, proj), [])

        # Finding 2: local absolute confidential entries (and local worktree entries) under this host's
        # projects root do not fall through to tail matching and never falsely exclude open repos;
        # cross-host worktree paths fold before tail matching so "topic" is not excluded.
        p2 = root / "p2"
        app_open = _init_repo(p2 / "app")
        topic_open = _init_repo(p2 / "topic")
        client_app = _init_repo(p2 / "client" / "app")
        sec_p2 = _init_repo(p2 / "secret")
        p2_alias = root / "p2-alias"
        p2_alias.symlink_to(p2)
        reg_p2 = {
            "repos": {"app": {}, "topic": {}, "client/app": {}, "secret": {}},
            "scopes": {
                "pub": {"repos": ["app", "topic"]},
                "priv": {
                    "confidential": True,
                    "repos": [
                        str(p2 / "client" / "app"),
                        str(p2_alias / "client" / "app"),
                        str(p2 / "secret" / wt_parts[0] / wt_parts[1] / "topic"),
                        "/".join(("/srv/other-host/projects/secret", *wt_parts, "topic")),
                    ],
                },
            },
        }
        self.assertEqual(self.cd.open_repos(reg_p2, takes, p2), ["app", "topic"])
        reg_p2_file = root / "reg-p2.json"
        reg_p2_file.write_text(json.dumps(reg_p2), encoding="utf-8")
        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_p2_file)}):
            self.assertEqual(self.cd.sweep_run(projects=p2), (2, 0))
        self.assertEqual(self._lm_check(app_open).returncode, 0)
        self.assertEqual(self._lm_check(topic_open).returncode, 0)
        self.assertNotEqual(self._lm_check(client_app).returncode, 0)
        self.assertNotEqual(self._lm_check(sec_p2).returncode, 0)
        if ATTR_CENSUS.is_file():
            census_mod = _load_script("attr_census_r2", ATTR_CENSUS)
            self.assertEqual(census_mod.open_repos(reg_p2, takes, p2.resolve()), ["app", "topic"])
            c_res = census_mod.census(["app", "topic"], p2)
            self.assertEqual(c_res["both"], 2)

        # Finding 5: symlinked absolute confidential entries and symlinked parent folders exclude
        # the real confidential repos (matching common.entry_takes).
        p5 = root / "p5"
        open5 = _init_repo(p5 / "open-a")
        sec_real = _init_repo(p5 / "secret-real")
        sec_nested = _init_repo(p5 / "org" / "secret-nested")
        alias_a = root / "alias-sec-real"
        alias_a.symlink_to(sec_real)
        clients_dir = root / "clients-dir"
        clients_dir.symlink_to(p5 / "org")
        reg_p5 = {
            "repos": {"open-a": {}, "secret-real": {}, "org/secret-nested": {}},
            "scopes": {
                "umbrella": {"repos": ["*"]},
                "priv": {
                    "confidential": True,
                    "repos": [str(alias_a), str(clients_dir / "secret-nested")],
                },
            },
        }
        self.assertEqual(self.cd.open_repos(reg_p5, takes, p5), ["open-a"])
        reg_p5_file = root / "reg-p5.json"
        reg_p5_file.write_text(json.dumps(reg_p5), encoding="utf-8")
        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_p5_file)}):
            self.assertEqual(self.cd.sweep_run(projects=p5), (1, 0))
        self.assertEqual(self._lm_check(open5).returncode, 0)
        self.assertNotEqual(self._lm_check(sec_real).returncode, 0)
        self.assertNotEqual(self._lm_check(sec_nested).returncode, 0)

        # Finding 6: malformed non-boolean falsy `confidential` flags ("", 0, [], {}, None) fail closed,
        # while literal False and absent `confidential` stay open.
        p6 = root / "p6"
        open_false = _init_repo(p6 / "open-false")
        s_empty = _init_repo(p6 / "s-empty")
        s_zero = _init_repo(p6 / "s-zero")
        s_list = _init_repo(p6 / "s-list")
        s_dict = _init_repo(p6 / "s-dict")
        s_none = _init_repo(p6 / "s-none")
        reg_p6 = {
            "repos": {
                "open-false": {},
                "s-empty": {}, "s-zero": {}, "s-list": {}, "s-dict": {}, "s-none": {},
            },
            "scopes": {
                "explicit-open": {"confidential": False, "repos": ["open-false"]},
                "c-empty": {"confidential": "", "repos": ["s-empty"]},
                "c-zero": {"confidential": 0, "repos": ["s-zero"]},
                "c-list": {"confidential": [], "repos": ["s-list"]},
                "c-dict": {"confidential": {}, "repos": ["s-dict"]},
                "c-none": {"confidential": None, "repos": ["s-none"]},
            },
        }
        self.assertEqual(self.cd.open_repos(reg_p6, takes, p6), ["open-false"])
        reg_p6_file = root / "reg-p6.json"
        reg_p6_file.write_text(json.dumps(reg_p6), encoding="utf-8")
        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_p6_file)}):
            self.assertEqual(self.cd.sweep_run(projects=p6), (1, 0))
        self.assertEqual(self._lm_check(open_false).returncode, 0)
        for sp in (s_empty, s_zero, s_list, s_dict, s_none):
            self.assertNotEqual(self._lm_check(sp).returncode, 0)
            self.assertFalse((sp / ".git" / "info" / "attributes").exists())

        # Findings 3, 4, 7, 8: bare gitdir inside open checkout, unregistered gitdir with open commondir,
        # git-new-workdir / internal .git/ symlinks, and incomplete .git/ via symlinked open checkout.
        p3 = root / "p3"
        open_ok = _init_repo(p3 / "open-ok")
        unreg_bare = _init_repo(open_ok / "unreg-bare.git", bare=True)
        open_trick = p3 / "open-trick"
        open_trick.mkdir()
        (open_trick / ".git").write_text(f"gitdir: {unreg_bare}\n", encoding="utf-8")

        unreg_out = _init_repo(root / "unreg-outside")
        (unreg_out / ".git" / "commondir").write_text(str(open_ok / ".git") + "\n", encoding="utf-8")
        open_trick2 = p3 / "open-trick2"
        open_trick2.mkdir()
        (open_trick2 / ".git").write_text(f"gitdir: {unreg_out / '.git'}\n", encoding="utf-8")

        # git-new-workdir style checkouts (symlinked config/info/objects/refs inside .git/)
        sec_wd = _init_repo(p3 / "secret-wd")
        unsc_wd = _init_repo(p3 / "unscoped-wd")
        sec_cfg = _init_repo(p3 / "secret-cfg")
        sec_info = _init_repo(p3 / "secret-info")
        sec_attr = _init_repo(p3 / "secret-attr")
        (sec_attr / ".git" / "info").mkdir(exist_ok=True)
        (sec_attr / ".git" / "info" / "attributes").write_text("TODO.md merge=mine\n", encoding="utf-8")

        def make_workdir(dest: Path, src: Path) -> Path:
            dest.mkdir(parents=True)
            gd = dest / ".git"
            gd.mkdir()
            (gd / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
            for sub in ("config", "info", "objects", "refs"):
                (gd / sub).symlink_to(src / ".git" / sub)
            return dest

        make_workdir(p3 / "open-wd-sec", sec_wd)
        make_workdir(p3 / "open-wd-unsc", unsc_wd)
        make_workdir(p3 / "open-wd-ok", open_ok)  # positive control: open-scope git-new-workdir allowed

        open_sym_cfg = _init_repo(p3 / "open-sym-cfg")
        (open_sym_cfg / ".git" / "config").unlink()
        (open_sym_cfg / ".git" / "config").symlink_to(sec_cfg / ".git" / "config")

        open_sym_info = _init_repo(p3 / "open-sym-info")
        shutil.rmtree(open_sym_info / ".git" / "info")
        (open_sym_info / ".git" / "info").symlink_to(sec_info / ".git" / "info")

        open_sym_attr = _init_repo(p3 / "open-sym-attr")
        (open_sym_attr / ".git" / "info" / "attributes").symlink_to(sec_attr / ".git" / "info" / "attributes")

        # Finding 7: incomplete .git/ (missing refs/ and empty HEAD) reached via symlinked open repo
        # nested inside confidential secret3.
        sec3 = _init_repo(p3 / "secret3")
        sub_norefs = sec3 / "sub-norefs"
        (sub_norefs / ".git" / "objects").mkdir(parents=True)
        (sub_norefs / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        alias_norefs = p3 / "open-alias-norefs"
        alias_norefs.symlink_to(sub_norefs)

        sub_emptyhead = sec3 / "sub-emptyhead"
        (sub_emptyhead / ".git" / "objects").mkdir(parents=True)
        (sub_emptyhead / ".git" / "refs").mkdir(parents=True)
        (sub_emptyhead / ".git" / "HEAD").write_text("", encoding="utf-8")
        alias_emptyhead = p3 / "open-alias-emptyhead"
        alias_emptyhead.symlink_to(sub_emptyhead)

        reg_p3 = {
            "repos": {
                "open-ok": {}, "open-wd-ok": {},
                "open-trick": {}, "open-trick2": {},
                "open-wd-sec": {}, "open-wd-unsc": {},
                "open-sym-cfg": {}, "open-sym-info": {}, "open-sym-attr": {},
                "secret3/sub-norefs": {}, "open-alias-norefs": {},
                "secret3/sub-emptyhead": {}, "open-alias-emptyhead": {},
                "secret-wd": {}, "unscoped-wd": {}, "secret-cfg": {},
                "secret-info": {}, "secret-attr": {}, "secret3": {},
            },
            "scopes": {
                "pub": {
                    "repos": [
                        "open-ok", "open-wd-ok", "open-trick", "open-trick2",
                        "open-wd-sec", "open-wd-unsc", "open-sym-cfg", "open-sym-info", "open-sym-attr",
                        "secret3/sub-norefs", "open-alias-norefs",
                        "secret3/sub-emptyhead", "open-alias-emptyhead",
                    ],
                },
                "priv": {
                    "confidential": True,
                    "repos": ["secret-wd", "secret-cfg", "secret-info", "secret-attr", "secret3"],
                },
            },
        }
        reg_p3_file = root / "reg-p3.json"
        reg_p3_file.write_text(json.dumps(reg_p3), encoding="utf-8")

        protected_p3 = (unreg_bare, sec_wd, unsc_wd, sec_cfg, sec_info, sec_attr, sec3)

        def snap(repo_dir: Path) -> tuple[bytes, bytes | None]:
            gd = repo_dir if (repo_dir / "HEAD").is_file() else (repo_dir / ".git")
            return (
                (gd / "config").read_bytes(),
                (gd / "info" / "attributes").read_bytes() if (gd / "info" / "attributes").exists() else None,
            )

        before_p3 = {p: snap(p) for p in protected_p3}

        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_p3_file)}):
            self.assertEqual(self.cd.sweep_run(projects=p3), (2, 0))  # open-ok and open-wd-ok only
        for p in protected_p3:
            self.assertEqual(snap(p), before_p3[p], f"{p.name} was modified!")

        # Resolved GIT_CEILING_DIRECTORIES defense-in-depth: direct install_clone / check_clone on
        # symlinked incomplete nested checkouts never walks upward into secret3/.git.
        for alias_p in (alias_norefs, alias_emptyhead):
            ok_d, _ = self.cd.install_clone(alias_p)
            self.assertFalse(ok_d)
            self.assertIn("UNREAD", self.cd.check_clone(alias_p))
        self.assertEqual(snap(sec3), before_p3[sec3])

        # bin/repos skips check_clone on all excluded gitdir/internal-symlink/incomplete entries.
        repos_mod = _load_script("repos_r2", MOD / "bin" / "repos")
        repos_mod.PROJECTS = p3
        checked_r2: list[str] = []
        orig_chk = repos_mod.clone_drivers.check_clone
        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_p3_file)}), \
                patch.object(repos_mod.clone_drivers, "check_clone",
                             side_effect=lambda r, *a, **k: checked_r2.append(Path(r).name) or orig_chk(r, *a, **k)):
            for key in (
                "open-ok", "open-trick", "open-trick2", "open-wd-sec", "open-wd-unsc",
                "open-sym-cfg", "open-sym-info", "open-sym-attr",
                "open-alias-norefs", "open-alias-emptyhead",
            ):
                st = repos_mod.status(key, {})
                if key != "open-ok":
                    self.assertNotIn("merge drivers", st, f"{key} should not report merge drivers: {st}")
        self.assertEqual(checked_r2, ["open-ok"])

    def test_dotdot_after_a_symlink_follows_the_link_first(self):
        root, proj, _ = self._fresh_case("dotdot")
        takes = self.common.entry_takes
        names = ("open-a", "secret-nested", "org/secret-nested", "org/secret-glob", "secret-two", "client/secret-cli")
        clones = {name: _init_repo(proj / name) for name in names}
        for sub in ("org/sub", "secret-two/sub", "client/sub"):
            (proj / sub).mkdir()
        (root / "alias1").symlink_to(proj / "org" / "sub")
        (root / "alias2").symlink_to(proj / "secret-two" / "sub")
        (proj / "org" / "sub-link").symlink_to(proj / "client" / "sub")
        (root / "loop-a").symlink_to(root / "loop-b")
        (root / "loop-b").symlink_to(root / "loop-a")

        def reg_of(private, public=("*",)):
            return {
                "repos": {name: {} for name in names},
                "scopes": {
                    "pub": {"repos": list(public)},
                    "priv": {"confidential": True, "repos": list(private)},
                },
            }

        # Each entry names the link target's sibling; `secret-nested`, which the folded text names, stays open.
        reg = reg_of([
            f"{root}/alias1/../secret-nested",
            f"{root}/alias2/..",
            f"{root}/alias1/../secret-g*",
            f"{proj}/org/sub-link/../secret-cli",
        ])
        self.assertEqual(self.cd.open_repos(reg, takes, proj), ["open-a", "secret-nested"])
        reg_file = root / "reg-dotdot.json"
        reg_file.write_text(json.dumps(reg), encoding="utf-8")
        with patch.dict(os.environ, {"CLAUDE_REPOS_JSON": str(reg_file)}):
            self.assertEqual(self.cd.sweep_run(projects=proj), (2, 0))
        for name, clone in clones.items():
            installed = self._lm_check(clone).returncode == 0
            self.assertEqual(installed, name in ("open-a", "secret-nested"), name)

        # A loop before the `..` fails closed in a confidential scope, trailing slash and glob included.
        for tail in ("..", "../", "../ok", "../secret-*", "../secret-*/"):
            with self.subTest(tail=tail), self.assertRaises(ValueError):
                self.cd.open_repos(reg_of([f"{root}/loop-a/{tail}"]), takes, proj)

        # An open scope's entry opens only what it resolves to, never what its folded text names.
        self.assertEqual(
            self.cd.open_repos(reg_of([], [f"{root}/alias1/../secret-nested"]), takes, proj), ["org/secret-nested"])
        (proj / "loop").symlink_to(proj / "loop")
        self.assertEqual(self.cd.open_repos(reg_of([], [f"{proj}/loop/../open-a"]), takes, proj), [])

        # A projects folder spelled through `<link>/..` is judged by where it leads.
        (root / "elsewhere").symlink_to(proj / "org")
        reg_proj = reg_of([str(proj / "secret-two")])
        self.assertNotIn("secret-two", self.cd.open_repos(reg_proj, takes, f"{root}/elsewhere/.."))


if __name__ == "__main__":
    unittest.main(verbosity=2)
