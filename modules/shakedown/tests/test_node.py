"""S3: isolated config, exact tree delivery, hook lists, narrow token and skiff writes on stand-ins."""
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch
from unittest.mock import call

ROOT = Path(__file__).resolve().parents[3]
MOD = ROOT / "modules/shakedown"
sys.path.insert(0, str(MOD / "bin"))
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config  # noqa: E402 — locate the suite ownership helper first
import shakedown_node as N  # noqa: E402 — locate the module's standalone tools first
import shakedown_runner as R  # noqa: E402 — locate the module's standalone tools first

T = Path(sys.argv.pop(1)).resolve()
own_config.own(T, "check.sh")
BOOT = runpy.run_path(str(MOD / "overlay/render.py"))["render"]


class NodeCase(unittest.TestCase):
    """The shared guest fixture; test_node_up.py (kept off the twin) builds on it too."""
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.hm = self.base / "guest"
        self.hm.mkdir()
        self.cfg = self.hm / ".config/regatta"
        self.overlay = self.hm / "projects/shakedown-overlay"
        shutil.copytree(MOD / "overlay", self.overlay)
        self.data = dict(repo="sample/skiff", node="shakedown-1", hypervisor="hv-stub", logins=["acct-a"],
                         accounts=[dict(label="acct-a", token_secret="s.env:C", home="~/.claude-acct-a")],
                         provider="incus", size="4 4GiB 40GiB", token_secret="s.env:T",
                         values={"home": str(ROOT), "wharf-runs/node/user": "deckhand",
                                 "wharf-runs/node/ssh-keys": "ssh-ed25519 fake"}, granted_at="2026-12-12T00:00:00Z")
        spec = {k: self.data[k] for k in ("repo", "node", "logins", "granted_at")}
        (self.overlay / "node.json").write_text(json.dumps(spec))

    def git(self, *args, cwd=None):
        return subprocess.run(["git", "-c", "user.name=CI", "-c", "user.email=ci@example.invalid", *args],
                              cwd=cwd, check=True, capture_output=True, text=True,
                              env=R._git_env(), timeout=20).stdout.strip()


class NodeTests(NodeCase):
    def test_controller_allow_list_and_live_bytes_unchanged(self):
        live, trial = self.base / "live", self.base / "trial"
        (live / "regatta").mkdir(parents=True)
        (live / "regatta/secrets").symlink_to(self.base / "vault", target_is_directory=True)
        (live / "private").write_bytes(b"live bytes\x00")
        before = (live / "private").read_bytes()
        N.write_trial(trial, live, self.data)
        paths = {str(p.relative_to(trial)) for p in trial.rglob("*") if p.is_file() or p.is_symlink()}
        self.assertEqual(paths, {"home", "regatta/secrets", "lighthouse/accounts.json", "wharf/repos.json",
                               "wharf-runs/node/ssh", "wharf-runs/node/ssh-keys", "wharf-runs/node/user"} |
                         {"wharf-runs/nodes/shakedown-1/" + k for k in
                          ("role", "ephemeral", "provider", "size", "overlay", "logins", "volumes", "acl", "carry")})
        self.assertEqual((trial / "wharf-runs/nodes/shakedown-1/logins").read_text(), "acct-a\n")
        self.assertEqual((live / "private").read_bytes(), before)
        self.assertEqual(sorted(p.name for p in live.iterdir()), ["private", "regatta"])
        (trial / "home").unlink()
        (trial / "home").symlink_to(live / "private")
        with self.assertRaises(ValueError):
            N.write_trial(trial, live, self.data)
        self.assertEqual((live / "private").read_bytes(), before)

    def test_settings_select_only_enabled_fenced_claude_rows(self):
        live = self.base / "controller"
        (live / "lighthouse").mkdir(parents=True)
        selected = {"label": "acct-a", "home": "/unused", "token_secret": "s.env:C"}
        walk = live / "lighthouse/accounts.json"
        walk.write_text(json.dumps({"accounts": [selected, {"label": "acct-b", "provider": "codex"}]}))
        reader = types.SimpleNamespace(read_config_key=lambda k: {"repo": "sample/skiff", "logins": "acct-a"}.get(k),
                                       config_dir=lambda: live, _read_config_path=lambda p, **kw: "synthetic", DEFAULT_SIZE="4 4GiB 40GiB")
        got = N.settings(reader, "shakedown-1", "hv-stub", ROOT)
        self.assertEqual(got["logins"], ["acct-a"])
        self.assertEqual(len(got["accounts"]), 1)
        self.assertEqual(got["accounts"][0]["home"], "~/.claude-acct-a")
        selected["enabled"] = False
        walk.write_text(json.dumps({"accounts": [selected]}))
        with self.assertRaisesRegex(ValueError, "enabled Claude"):
            N.settings(reader, "shakedown-1", "hv-stub", ROOT)

    def test_settings_and_trial_preserve_separate_authorized_keys(self):
        live = self.base / "controller"
        (live / "lighthouse").mkdir(parents=True)
        (live / "lighthouse/accounts.json").write_text(json.dumps({"accounts": self.data["accounts"]}))
        for key, value in {**self.data["values"], "shakedown/repo": "sample/skiff",
                           "shakedown/logins": "acct-a"}.items():
            path = live / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value + "\n")
        keys = ["ssh-ed25519 AAAA controller-a", "ssh-ed25519 BBBB controller-b"]
        path = live / "wharf-runs/node/ssh-keys"
        original = ("\ufeff# allowed keys\r\n  " + keys[0] + "  \r\n\r\n" + keys[1] + "\r\n").encode()
        path.write_bytes(original)
        cli = runpy.run_path(str(MOD / "bin/shakedown"))
        with patch.dict(os.environ, REGATTA_CONFIG=str(live)):
            data = cli["_node_settings"]("shakedown-1", "hv-stub", ROOT)
        trial = self.base / "trial"
        N.write_trial(trial, live, data)
        self.assertEqual((trial / "wharf-runs/node/ssh-keys").read_text().splitlines(), keys)
        self.assertEqual(path.read_bytes(), original)
        path.write_bytes(b"\xff")
        with patch.dict(os.environ, REGATTA_CONFIG=str(live)), self.assertRaisesRegex(cli["Refused"], "UTF-8"):
            cli["_node_settings"]("shakedown-1", "hv-stub", ROOT)

    def test_bootstrap_wires_every_tree_hook_and_the_fleet_guards(self):
        BOOT("--config", self.overlay, self.cfg, self.hm)
        tree = self.hm / "projects/regatta"
        tree.symlink_to(ROOT, target_is_directory=True)
        BOOT("--hooks", self.overlay, self.cfg, self.hm)
        walk = self.cfg / "lighthouse/accounts.json"
        self.assertFalse(walk.is_symlink())
        self.assertEqual((self.cfg / "wharf-runs/queue-repos").read_text().strip(), "")
        for d in (".claude", ".claude-acct-a"):   # the environment's rules, never the plain node's
            self.assertFalse((self.hm / d / "rules").exists())
        texts = [(self.hm / d / "settings.json").read_text() for d in (".claude", ".claude-acct-a")]
        self.assertEqual(set(R.discover_tree_hooks(ROOT)) - set(R.parse_wired_hooks(texts)), set())
        hooks = json.loads(texts[0])["hooks"]
        self.assertTrue(any(x.get("matcher") == "mcp__.*" for x in hooks["PreToolUse"]))
        # As the fleet's overlay checks them: at least three guard handlers, every one failing closed.
        guards = [h for x in hooks["PreToolUse"] for h in x["hooks"]
                  if any(g in h["command"] for g in ("checkpoint.py", "secrets_guard.py"))]
        self.assertGreaterEqual(len(guards), 3)
        self.assertTrue(all(h.get("onFailure") == "block" for h in guards), guards)
        self.assertTrue(all("onFailure" not in h for ev, xs in hooks.items() if ev != "PreToolUse"
                            for x in xs for h in x["hooks"]))
        self.assertIn('python3 "%s" --stop-hook' % (tree / "modules/keel/bin/paste-paths"),
                      [h["command"] for x in hooks["Stop"] for h in x["hooks"]])

    def test_exact_commit_and_private_stdin_delivery(self):
        source = self.base / "tree"
        source.mkdir()
        shutil.copytree(MOD / "overlay", source / "modules/shakedown/overlay")
        self.git("init", "-q", "-b", "main", cwd=source)
        self.git("add", ".", cwd=source)
        self.git("commit", "-qm", "tested", cwd=source)
        tested = self.git("rev-parse", "HEAD", cwd=source)
        (source / "later").write_text("not tested")
        self.git("add", ".", cwd=source)
        self.git("commit", "-qm", "later", cwd=source)
        # Neither a later commit's overlay nor the controller's uncommitted edit reaches the guest.
        hook_list = source / "modules/shakedown/overlay/hooks/wharf.json"
        tested_list = hook_list.read_text()
        hook_list.write_text(tested_list.replace("worktree_allow.py", "untested.py"))
        (source / "modules/shakedown/overlay/stray.txt").write_text("untracked")
        # ssh preserves the remote shell's parsing and stdin. gh only stands in for the skiff clone.
        ssh = self.base / "ssh"
        ssh.write_text("#!/usr/bin/env python3\nimport os,sys\nos.environ['HOME']=" + repr(str(self.hm)) +
                       "\nos.environ.pop('REGATTA_CONFIG',None)\nos.execvp('sh',['sh','-c',sys.argv[-1]])\n")
        ssh.chmod(0o755)
        node = R.LiveNode("shakedown-1", "/bin/true", self.base / "trial", self.base / "ssh-dir", str(ssh))
        node.trial_config.mkdir()
        setup = N.Setup(node, source, tested, self.data)
        commands = []
        real_remote = setup.remote
        def remote(cmd, feed=None, private=False):
            commands.append(cmd)
            if "gh repo clone" in cmd:
                return ""
            return real_remote(cmd, feed, private)
        fake = types.SimpleNamespace(resolve_secret=lambda *a: ("short", 1796605200, "stub"),
                                     token_digest=lambda t: "digest", REMOTE_AGENT="import sys; sys.stdin.read()")
        with patch.object(N, "delivery_tool", return_value=fake), patch.object(setup, "remote", side_effect=remote):
            setup.install()
        self.assertEqual(self.git("rev-parse", "HEAD", cwd=self.hm / "projects/regatta"), tested)
        self.assertEqual(self.git("--git-dir=" + str(self.hm / "origins/regatta.git"), "rev-parse", "main"), tested)
        self.assertFalse((self.hm / "projects/regatta/later").exists())
        guest_overlay = self.hm / "projects/shakedown-overlay"
        self.assertEqual((guest_overlay / "hooks/wharf.json").read_text(), tested_list)
        self.assertFalse((guest_overlay / "stray.txt").exists())
        env_file = self.cfg / "regatta/.env"
        self.assertEqual(env_file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(env_file.read_text(), "GH_TOKEN=short\n")
        self.assertNotIn("short", "\n".join(commands))
        self.assertFalse(any(p.is_file() and "short" in p.read_text(errors="replace")
                             for p in node.trial_config.rglob("*")))

    def test_controller_failures_block_and_preflight_resolves_before_launch(self):
        node = types.SimpleNamespace(trial_config=self.base / "trial", _effective_drive_timeout=lambda: 30)
        node.trial_config.mkdir()
        setup = N.Setup(node, ROOT, "HEAD", self.data)
        seen = []
        def missing(label, spec):
            seen.append(label)
            raise ValueError("secrets folder is missing (mount Drive or set SECRETS_DIR)")
        tool = types.SimpleNamespace(resolve_secret=missing)
        with patch.object(N, "delivery_tool", return_value=tool), patch.object(setup, "remote") as remote:
            with self.assertRaisesRegex(R.Blocked, "skiff does not resolve on the controller"):
                setup.preflight()
            with self.assertRaisesRegex(R.Blocked, "does not resolve on the controller"):
                setup.install()
            remote.assert_not_called()
        self.assertEqual(seen, ["skiff", "skiff"])
        with patch.object(N, "delivery_tool", side_effect=ImportError("no module")), \
                self.assertRaisesRegex(R.Blocked, "delivery tool does not load"):
            setup.preflight()
        resolved = []
        tool = types.SimpleNamespace(resolve_secret=lambda label, spec: resolved.append(label) or ("short", 1, "s"))
        with patch.object(N, "delivery_tool", return_value=tool):
            setup.preflight()
        self.assertEqual(resolved, ["skiff", "acct-a"])
        # A vault value the guest's PUT_TOKEN would refuse blocks here, naming no value.
        odd = types.SimpleNamespace(resolve_secret=lambda label, spec: ("ghp-abc.def", 1, "s"))
        with patch.object(N, "delivery_tool", return_value=odd), \
                self.assertRaisesRegex(R.Blocked, "not a GitHub token's shape") as caught:
            setup.preflight()
        self.assertNotIn("ghp-abc.def", str(caught.exception))
        setup.commit = "0" * 40
        with self.assertRaisesRegex(R.Blocked, "overlay"):
            setup.overlay_files()

    def test_stale_probe_cleanup_is_confirmed_before_preparing_new_branch(self):
        calls = []
        stale = "claude/shakedown-1/2026-12-10-sd-probe-old"
        def sh(cmd):
            calls.append(cmd)
            return json.dumps({"entries": [{"branch": stale, "state": "queued"}], "unreadable": False})
        node = types.SimpleNamespace(sh=sh)
        setup = N.Setup(node, ROOT, "unused", self.data)
        run = {"probe_branch": "claude/shakedown-1/2026-12-12-sd-probe-new", "repo_arg": "projects/skiff"}
        with patch.object(setup, "python") as send:
            setup.probe(run)
        self.assertTrue(calls[0].startswith("dispatch host off"))
        self.assertIn(stale, calls[-1])
        self.assertTrue(calls[-1].endswith(" --cancel"))
        self.assertEqual(send.call_args_list, [call(N.OPEN_REPOS, "skiff"),
                                              call(N.PUT_PROBE, {"repo": "sample/skiff", "branch": run["probe_branch"]})])
        node.sh = lambda cmd: json.dumps({"unreadable": True})
        with patch.object(setup, "python") as send, self.assertRaises(R.Blocked):
            setup.probe(run)
        send.assert_not_called()
        node.sh = sh
        def failed_cancel(cmd):
            if cmd.endswith(" --cancel"):
                raise RuntimeError("unconfirmed")
            return sh(cmd)
        node.sh = failed_cancel
        with patch.object(setup, "python") as send, self.assertRaises(RuntimeError):
            setup.probe(run)
        send.assert_not_called()
        self.assertEqual(run["left_queued"], stale)
        self.assertEqual(run["lane_left_off"], "unconfirmed")
        def interrupted_cancel(cmd):
            if cmd.endswith(" --cancel"):
                raise KeyboardInterrupt()
            return sh(cmd)
        node.sh = interrupted_cancel
        with patch.object(setup, "python") as send, self.assertRaises(KeyboardInterrupt):
            setup.probe(run)
        send.assert_not_called()
        self.assertEqual(run["left_queued"], stale)
        self.assertEqual(run["lane_left_off"], "KeyboardInterrupt")

    def test_guest_preparation_failures_block_never_red(self):
        node = types.SimpleNamespace(trial_config=self.base / "trial", _effective_drive_timeout=lambda: 30)
        node.trial_config.mkdir()
        setup = N.Setup(node, ROOT, "HEAD", self.data)
        tool = types.SimpleNamespace(resolve_secret=lambda label, spec: ("short", 1, "s"),
                                     token_digest=lambda t: "digest", REMOTE_AGENT="agent")
        packed = types.SimpleNamespace(returncode=0)
        failed = RuntimeError("node preparation failed (exit 1): gh: not found")
        with patch.object(N, "delivery_tool", return_value=tool), patch.object(setup, "overlay_files", return_value={}), \
                patch.object(N.subprocess, "run", return_value=packed):
            with patch.object(setup, "remote", side_effect=failed), \
                    self.assertRaisesRegex(R.Blocked, "node preparation: the tree push failed"):
                setup.install()
            # A private step's failure names the step and keeps its token out.
            def python(script, data, private=False):
                if script == N.PUT_TOKEN:
                    raise RuntimeError("node preparation failed (exit 1)")
                return ""
            with patch.object(setup, "remote", return_value=""), patch.object(setup, "python", side_effect=python), \
                    self.assertRaisesRegex(R.Blocked, "the skiff token failed") as caught:
                setup.install()
            self.assertNotIn("short", str(caught.exception))
            def clone(cmd, feed=None, private=False):
                if "gh repo clone" in cmd:
                    raise RuntimeError("node preparation failed (exit 1): repository not found")
                return ""
            with patch.object(setup, "remote", side_effect=clone), patch.object(setup, "python", return_value=""), \
                    self.assertRaisesRegex(R.Blocked, "the skiff clone failed"):
                setup.install()
        # A controller that cannot stage the pack is blocked, not red.
        node.trial_config = self.base / "gone/trial"
        with patch.object(N, "delivery_tool", return_value=tool), patch.object(setup, "overlay_files", return_value={}), \
                patch.object(setup, "remote") as remote, \
                self.assertRaisesRegex(R.Blocked, "could not stage the pack on the controller"):
            setup.install()
        remote.assert_not_called()

    def test_failed_probe_setup_reports_the_lane_left_off(self):
        node = types.SimpleNamespace(sh=lambda cmd: json.dumps({"entries": [], "unreadable": False}))
        setup = N.Setup(node, ROOT, "unused", self.data)
        run = {"probe_branch": "claude/shakedown-1/2026-12-12-sd-probe-new", "repo_arg": "projects/skiff"}
        def python(script, data, private=False):
            if script == N.PUT_PROBE:
                raise RuntimeError("node preparation failed (exit 1)")
            return ""
        # The probe's own guest-side setup is shakedown's preparation: blocked, never a red.
        with patch.object(setup, "python", side_effect=python), \
                self.assertRaisesRegex(R.Blocked, "the probe branch failed"):
            setup.probe(run)
        self.assertEqual(run["lane_left_off"], "node preparation: the probe branch failed "
                                               "(node preparation failed (exit 1)); queue-repos names skiff")
        run = {"probe_branch": "claude/shakedown-1/2026-12-12-sd-probe-new", "repo_arg": "projects/skiff"}
        def closed(script, data, private=False):
            if script == N.OPEN_REPOS:
                raise RuntimeError("node preparation failed (exit 1)")
            return ""
        with patch.object(setup, "python", side_effect=closed) as send, \
                self.assertRaisesRegex(R.Blocked, "the queue-repos opening failed"):
            setup.probe(run)
        self.assertEqual(send.call_count, 1)
        self.assertNotIn("queue_repos_opened", run)
        run = {"probe_branch": "claude/shakedown-1/2026-12-12-sd-probe-new", "repo_arg": "projects/skiff"}
        node.sh = lambda cmd: "not json" if cmd.startswith("dispatch --queue") else ""
        with patch.object(setup, "python") as send, self.assertRaises(ValueError):
            setup.probe(run)
        send.assert_not_called()
        self.assertIn("lane_left_off", run)

    def test_another_entry_on_the_skiff_queue_keeps_the_lane_off(self):
        # Another node's leftover probe, or any entry not this run's, could be claimed once builds turn on.
        for row in ({"branch": "claude/shakedown-2/2026-12-10-sd-probe-old", "state": "queued"},
                    {"branch": "claude/someone/2026-12-10-a-build", "state": "claimed"}):
            calls = []
            def sh(cmd, row=row):
                calls.append(cmd)
                return json.dumps({"entries": [row], "unreadable": False})
            setup = N.Setup(types.SimpleNamespace(sh=sh), ROOT, "unused", self.data)
            run = {"probe_branch": "claude/shakedown-1/2026-12-12-sd-probe-new", "repo_arg": "projects/skiff"}
            with patch.object(setup, "python") as send, \
                    self.assertRaisesRegex(R.Blocked, "not this run's is %s" % row["state"]):
                setup.probe(run)
            send.assert_not_called()
            self.assertFalse(any(c.endswith(" --cancel") for c in calls))
            self.assertIn(row["branch"], run["lane_left_off"])
        # A finished foreign entry (an ended tombstone, a parked build) is claimed by no sweep: it holds nothing.
        for state in ("ended", "parked", "relayed", "landing"):
            row = {"branch": "claude/shakedown-1/2026-12-10-a-build", "state": state}
            setup = N.Setup(types.SimpleNamespace(sh=lambda cmd, row=row: json.dumps(
                {"entries": [row], "unreadable": False})), ROOT, "unused", self.data)
            with patch.object(setup, "python") as send:
                setup.probe({"probe_branch": "claude/shakedown-1/2026-12-12-sd-probe-new", "repo_arg": "projects/skiff"})
            self.assertEqual(send.call_count, 2, state)

    def test_overlay_drops_what_the_commit_no_longer_has(self):
        home = self.base / "home"
        files = {"bootstrap.sh": "exit 0\n", "hooks/keel.json": "{}", "hooks/wharf.json": "{}"}
        def put(files):
            subprocess.run([sys.executable, "-c", N.PUT_OVERLAY], input=json.dumps({"files": files, "spec": {}}),
                           text=True, check=True, env=dict(os.environ, HOME=str(home)))
        put(files)
        del files["hooks/keel.json"]
        put(files)
        base = home / "projects/shakedown-overlay"
        self.assertEqual(sorted(p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()),
                         ["bootstrap.sh", "hooks/wharf.json", "node.json"])

    def test_completed_ledger_probe_allows_another_preparation(self):
        queue = runpy.run_path(str(ROOT / "modules/wharf-runs/bin/dispatch-queue"))
        stale = "claude/shakedown-1/2026-12-10-sd-probe-old"
        entry = dict(key="skiff--probe", branch=stale, state="queued", job_id="probe-job", by="probe-session")
        entries = {entry["key"]: entry}
        calls = []
        def sh(cmd):
            calls.append(cmd)
            if cmd == "dispatch --queue --all --json":
                return json.dumps({"entries": list(entries.values()), "unreadable": False})
            if cmd.endswith(" --cancel"):
                self.assertEqual(queue["ledger_op"](entries, entry["key"], entry,
                                                   dict(op="cancel", at=123, by="probe-session")), (True, "done"))
            return ""
        setup = N.Setup(types.SimpleNamespace(sh=sh), ROOT, "unused", self.data)
        with patch.object(setup, "python") as send:
            for topic in ("first", "second"):
                branch = "claude/shakedown-1/2026-12-12-sd-probe-" + topic
                setup.probe(dict(probe_branch=branch, repo_arg="projects/skiff"))
                self.assertEqual(send.call_args_list[-2:], [call(N.OPEN_REPOS, "skiff"),
                                                          call(N.PUT_PROBE, dict(repo="sample/skiff", branch=branch))])
        self.assertEqual(entry["state"], "done")
        self.assertEqual(entry["proof"]["road"], "cancelled")
        self.assertEqual(sum(cmd.endswith(" --cancel") for cmd in calls), 1)
        self.assertEqual(calls[-2:], ["dispatch host off --lane builds", "dispatch --queue --all --json"])
        entry["state"] = "claimed"
        with patch.object(setup, "python") as send, self.assertRaisesRegex(R.Blocked, "stale probe is claimed"):
            setup.probe(dict(probe_branch=branch, repo_arg="projects/skiff"))
        send.assert_not_called()
        entry["state"] = "running"
        with patch.object(setup, "python") as send, self.assertRaisesRegex(R.Blocked, "stale probe is running"):
            setup.probe(dict(probe_branch=branch, repo_arg="projects/skiff"))
        send.assert_not_called()
        for state in ("parked", "relayed", "landing", "ended"):
            entry["state"] = state
            calls.clear()
            def cancelled(cmd):
                calls.append(cmd)
                if cmd == "dispatch --queue --all --json":
                    return json.dumps({"entries": list(entries.values()), "unreadable": False})
                if cmd.endswith(" --cancel"):
                    entry["state"] = "done"
                return ""
            setup.node.sh = cancelled
            with patch.object(setup, "python") as send:
                setup.probe(dict(probe_branch=branch, repo_arg="projects/skiff"))
            self.assertEqual(sum(cmd.endswith(" --cancel") for cmd in calls), 1, state)
            self.assertEqual(len(send.call_args_list), 2, state)

    def test_seed_and_scratch_guard_and_seed_check(self):
        for verb in ("seed", "scratch-pr"):
            for marker in ("REGATTA_UNATTENDED", "CLAUDE_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED"):
                r = subprocess.run([sys.executable, str(MOD / "bin/shakedown"), verb],
                                   env=dict(os.environ, **{marker: "1"}), capture_output=True, text=True)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn(marker, r.stderr)
        r = subprocess.run(["sh", "check.sh"], cwd=MOD / "skiff", capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)

    def test_seed_never_resets_and_scratch_reads_merged_ground_truth(self):
        bare = self.base / "skiff.git"
        self.git("init", "--bare", "-q", "-b", "main", str(bare))
        (self.hm / ".gitconfig").write_text('[url "' + bare.as_uri() + '"]\n'
                                          '\tinsteadOf = https://github.com/sample/skiff.git\n')
        gh = self.base / "gh"
        calls, branch_file = self.base / "calls", self.base / "branch"
        gh.write_text("#!/usr/bin/env python3\nimport json,os,subprocess,sys\nfrom pathlib import Path\n"
                      "a=sys.argv[1:]\nassert '--repo' in a and a[a.index('--repo')+1]=='sample/skiff'\n"
                      "assert os.environ.get('GH_TOKEN')=='short'\n"
                      "p=Path(" + repr(str(branch_file)) + ")\n"
                      "with open(" + repr(str(calls)) + ",'a') as f: f.write(a[1]+'\\n')\n"
                      "if a[:2]==['pr','create']:\n assert '--draft' in a\n"
                      " p.write_text(a[a.index('--head')+1]); print('https://github.com/sample/skiff/pull/1')\n"
                      "elif a[:2]==['pr','merge']:\n assert '--rebase' in a\n"
                      " subprocess.run(['git','--git-dir=' + " + repr(str(bare)) +
                      ",'update-ref','refs/heads/main','refs/heads/'+p.read_text()],check=True)\n"
                      "elif a[:2]==['pr','view']:\n assert a[-1]=='state,mergedAt'\n"
                      " print(json.dumps(dict(state='MERGED',mergedAt='2026-12-12')))\n"
                      "else: assert a[:2]==['pr','ready']\n")
        gh.chmod(0o755)
        tool = types.SimpleNamespace(resolve_secret=lambda *a: ("short", 1796605200, "stub"))
        state = self.base / "state"
        with patch.dict(os.environ, HOME=str(self.hm), PATH=str(self.base) + os.pathsep + os.environ["PATH"]), \
                patch.object(N, "delivery_tool", return_value=tool):
            self.assertEqual(N.skiff_write(ROOT, state, "sample/skiff", "stub"), "seeded sample/skiff")
            seed = self.git("--git-dir=" + str(bare), "rev-parse", "main")
            seeded = self.git("--git-dir=" + str(bare), "ls-tree", "--name-only", "main").split()
            self.assertIn(".gitattributes", seeded)
            self.assertNotIn("gitattributes", seeded)
            with self.assertRaisesRegex(ValueError, "nonempty"):
                N.skiff_write(ROOT, state, "sample/skiff", "stub")
            self.assertEqual(self.git("--git-dir=" + str(bare), "rev-parse", "main"), seed)
            self.assertTrue(N.skiff_write(ROOT, state, "sample/skiff", "stub", scratch=True).endswith("/pull/1"))
        self.assertNotEqual(self.git("--git-dir=" + str(bare), "rev-parse", "main"), seed)
        self.assertEqual(calls.read_text().splitlines(), ["create", "ready", "merge", "view"])
        self.assertEqual(list(state.iterdir()), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
