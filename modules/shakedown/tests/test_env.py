"""S20: scan/render both repositories, then bootstrap them in an isolated host home."""
import csv
import json
import os
from pathlib import Path
import plistlib
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
MOD = ROOT / "modules/shakedown"
sys.path.insert(0, str(MOD / "bin"))
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config  # noqa: E402 — the suite's ownership helper
import shakedown_env as E  # noqa: E402 — standalone tool beside the CLI

T = Path(sys.argv.pop(1)).resolve()
own_config.own(T, "check.sh")
BOOT = runpy.run_path(str(MOD / "overlay/render.py"))
SPEC = dict(owner="trial-org", node="trial-node", logins=["acct-a", "acct-b"],
            granted_at="2026-12-20T00:00:00Z", night_max=1.5, week_max=7)


class EnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.words = self.base / "words.txt"
        self.words.write_text("qz-private-owner\n")
        self.hm = self.base / "guest"
        self.cfg = self.hm / ".config/regatta"
        self.out = self.hm / "projects"
        E.render(MOD, SPEC, self.out, self.words)
        self.overlay = self.out / "overlay"

    def bootstrap(self, flag):
        return BOOT["render"](flag, self.overlay, self.cfg, self.hm)

    def read(self, key):
        return (self.cfg / key).read_text().strip()

    def test_local_cli_under_an_unattended_caller_and_existing_destination(self):
        spec = self.base / "spec.json"
        spec.write_text(json.dumps(SPEC))
        dest = self.base / "rendered"
        argv = [sys.executable, str(MOD / "bin/shakedown"), "env", "render", "--spec", str(spec),
                "--out", str(dest), "--wordlist", str(self.words)]
        env = dict(os.environ, CLAUDE_UNATTENDED="1")
        for expected in (0, 2):
            result = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        self.assertEqual(json.loads((dest / "overlay/environment.json").read_text()), SPEC)
        spec.write_text(json.dumps({**SPEC, "token_secret": "short"}))
        with self.assertRaisesRegex(ValueError, "exactly"):
            E.render(MOD, json.loads(spec.read_text()), self.base / "invalid", self.words)
        self.assertFalse((self.base / "invalid").exists())

    def test_scan_refuses_content_paths_and_credentials_before_writing(self):
        self.words.write_text("trial-org\n")
        with self.assertRaisesRegex(ValueError, "publish scan"):
            E.render(MOD, SPEC, self.base / "bad", self.words)
        self.assertFalse((self.base / "bad").exists())
        self.words.write_text("qz-private-owner\n")
        for files in ({"vault/qz-private-owner.md": "safe"}, {"vault/log.md": "qz-private-owner"},
                      {"vault/log.md": "api_key=" + "long" * 4}):
            with self.subTest(files=list(files)), self.assertRaisesRegex(ValueError, "publish scan"):
                E.scan(MOD, files, self.words)
        self.words.write_text("")
        with self.assertRaisesRegex(ValueError, "empty"):
            E.render(MOD, SPEC, self.base / "empty-words", self.words)
        self.assertFalse((self.base / "empty-words").exists())

    def test_spec_has_no_paths_or_nonfinite_ceilings(self):
        for change in ({"node": "../other"}, {"logins": ["acct-a", "acct-a"]}, {"logins": ["/source"]},
                       {"week_max": 101}, {"night_max": 10 ** 400}, {"night_max": float("nan")}, {"week_max": True},
                       {"logins": ["acct-a", "walk"]}, {"granted_at": "2026-12-20Z"}, {"granted_at": "2026-12-20T00Z"},
                       {"granted_at": 20261220}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                E.specification({**SPEC, **change})

    def test_default_controller_wordlist_and_missing_list_refusal(self):
        with patch.dict(os.environ, HELLOWORLD_WORDLIST=str(self.words)):
            E.render(MOD, SPEC, self.base / "default-list")
        self.assertFalse((self.base / "default-list/overlay/controller-words.txt").exists())
        with patch.dict(os.environ, HELLOWORLD_WORDLIST=str(self.base / "absent")):
            with self.assertRaisesRegex(ValueError, "no private word list"):
                E.render(MOD, SPEC, self.base / "missing-list")
        self.assertFalse((self.base / "missing-list").exists())

    def test_incomplete_config_is_a_refusal_not_a_crash(self):
        spec = self.base / "spec.json"
        spec.write_text(json.dumps(SPEC))
        config = self.base / "incomplete"
        (config / "regatta").mkdir(parents=True)
        (config / "regatta/overlay").write_text(str(self.overlay) + "\n")
        result = subprocess.run([sys.executable, str(MOD / "bin/shakedown"), "env", "render", "--spec", str(spec),
                                 "--out", str(self.base / "never"), "--wordlist", str(self.words)],
                                env=dict(os.environ, REGATTA_CONFIG=str(config)), capture_output=True, text=True,
                                stdin=subprocess.DEVNULL, timeout=30)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertFalse((self.base / "never").exists())

    def test_config_registry_tenancy_vault_and_queue_stay_local(self):
        self.bootstrap("--config")
        self.assertEqual(self.read("wharf-runs/queue-repos"), "")
        self.assertEqual(self.read("wharf-runs/queue-repo"), "trial-org/logbook")
        self.assertEqual(self.read("helm/logbook-repo"), "trial-org/logbook")
        self.assertEqual(self.read("wharf-runs/dispatch-host"), SPEC["node"])
        self.assertEqual(self.read("lighthouse/hosts"), SPEC["node"])
        registry = json.loads(self.read("wharf/repos.json"))
        self.assertEqual(set(registry["repos"]), {"skiff", "overlay", "vault"})
        self.assertTrue(all(r["github"].startswith("trial-org/") for r in registry["repos"].values()))
        self.assertEqual(json.loads(self.read("lighthouse/tenants.json"))["trial"]["logins"], SPEC["logins"])
        self.assertEqual(json.loads(self.read("lighthouse/budgets.json"))["acct-b"],
                         {"week_soft_max": 7, "week_hard_max": 7})
        self.assertEqual(self.read("shakedown/night-max"), "1.5")
        self.assertEqual(self.read("atlas/vault").splitlines()[1], str(self.out / "vault"))
        self.assertEqual(json.loads(self.read("regatta/cost-ratio.json"))["providers"]["anthropic"]["ratio"], 1)
        self.assertFalse((self.cfg / "lighthouse/accounts.json").is_symlink())
        self.assertNotIn(self.words.read_text().strip(), self.read("helloworld/wordlist.txt"))
        workflow = json.loads((self.out / "vault/.claude/workflow.json").read_text())
        for name in workflow["in_place"]:
            self.assertTrue((self.out / "vault" / name).exists(), name)
        self.assertEqual((self.out / "vault/bulletin.md").read_text(), "")
        switch = json.loads((self.hm / ".local/state/autofinish/landings").read_text())
        self.assertEqual(switch, dict(by="shakedown", ts=SPEC["granted_at"]))

    def test_a_disarm_holds_over_later_configs_until_a_new_grant(self):
        switch = self.hm / ".local/state/autofinish/landings"
        record = self.cfg / "shakedown/.landings-granted"
        self.bootstrap("--config")
        self.assertEqual(record.read_text().strip(), SPEC["granted_at"])
        switch.unlink()   # autofinish's disarm_landings
        self.bootstrap("--config")   # node-up's pass when the overlay clone moves
        self.assertFalse(switch.exists())
        record.unlink()   # a first config cut short before its record: the next one arms
        self.bootstrap("--config")
        self.assertEqual(json.loads(switch.read_text())["ts"], SPEC["granted_at"])
        switch.unlink()
        node = self.overlay / "node.json"
        node.write_text(json.dumps({**json.loads(node.read_text()), "granted_at": "2026-12-23T00:00:00Z"}))
        self.bootstrap("--config")   # a new grant takes effect
        self.assertEqual(json.loads(switch.read_text()), dict(by="shakedown", ts="2026-12-23T00:00:00Z"))
        self.assertEqual(record.read_text().strip(), "2026-12-23T00:00:00Z")

    def test_hooks_drop_a_rule_the_overlay_drops_and_keep_the_logins_own(self):
        self.bootstrap("--config")
        login = self.hm / ".claude-acct-a/rules"
        login.mkdir(parents=True)
        (login / "own.md").write_text("the login's own\n")
        self.bootstrap("--hooks")
        for name in ("environment.md", "records.md", "workflow.md"):   # copies, not links to the overlay
            self.assertFalse((login / name).is_symlink(), name)
            self.assertEqual((login / name).read_text(), (self.overlay / "rules" / name).read_text())
        (self.overlay / "rules/workflow.md").write_text("edited in the clone\n")
        (self.overlay / "rules/records.md").unlink()
        self.bootstrap("--hooks")
        for folder in (".claude", ".claude-acct-a", ".claude-acct-b"):
            rules = self.hm / folder / "rules"
            self.assertFalse(os.path.lexists(rules / "records.md"), folder)
            self.assertEqual((rules / "workflow.md").read_text(), "edited in the clone\n", folder)
            self.assertEqual(sorted(p.name for p in rules.glob("*.md") if p.name != "own.md"),
                             ["environment.md", "workflow.md"], folder)
        self.assertEqual((login / "own.md").read_text(), "the login's own\n")
        (self.overlay / "environment.json").unlink()   # no environment: every rule it installed leaves
        self.bootstrap("--hooks")
        self.assertEqual([p.name for p in login.glob("*.md")], ["own.md"])

    def test_rules_manifest_keeps_names_whole_and_strands_none(self):
        copy, src, rules = BOOT["copy_rules"], self.base / "src", self.base / "login/rules"
        src.mkdir()
        rules.mkdir(parents=True)
        for name in ("team notes.md", "a.md", "b.md"):
            (src / name).write_text(name + "\n")
        (rules / "notes.md").write_text("the login's own\n")
        copy(rules, [src / "team notes.md", src / "a.md"])
        real = BOOT["write"]

        def cut(path, value):   # the run is killed at its first copy, after the manifest
            if path.name != ".shakedown-rules":
                raise OSError("cut short")
            real(path, value)
        with patch.dict(copy.__globals__, write=cut), self.assertRaises(OSError):
            copy(rules, [src / "team notes.md", src / "a.md", src / "b.md"])
        self.assertIn("b.md", (rules / ".shakedown-rules").read_text().splitlines())
        (rules / "a.md").unlink()
        (rules / "a.md").mkdir()   # a folder where a listed rule was: left, and the run goes on
        copy(rules, [])
        self.assertEqual(sorted(p.name for p in rules.iterdir()), [".shakedown-rules", "a.md", "notes.md"])
        self.assertEqual((rules / "notes.md").read_text(), "the login's own\n")
        self.assertEqual((rules / ".shakedown-rules").read_text(), "")

    def test_a_login_whose_rules_cannot_be_written_leaves_every_login_wired(self):
        self.bootstrap("--config")
        linked, blocked = self.hm / ".claude-acct-a", self.hm / ".claude-acct-b"
        linked.mkdir()
        (linked / "rules").symlink_to(self.hm / ".claude/rules")   # lighthouse's link, dangling until the first --hooks
        self.bootstrap("--hooks")
        self.assertEqual(len(list((linked / "rules").glob("*.md"))), 3)
        self.assertTrue((linked / "rules").is_symlink())
        for path in (self.hm / ".claude/rules", blocked / "rules"):
            for rule in path.iterdir():
                rule.unlink()
            path.rmdir()
        for path in self.hm.glob(".claude*/settings.json"):
            path.unlink()
        (self.hm / ".claude/rules").write_text("a file, not a folder\n")   # the first folder copied to fails
        with self.assertRaisesRegex(ValueError, "rules not copied into .*/.claude: .*rules not copied into .*acct-a: "):
            self.bootstrap("--hooks")
        for folder in (".claude", ".claude-acct-a", ".claude-acct-b"):
            self.assertIn("hooks", json.loads((self.hm / folder / "settings.json").read_text()), folder)
        self.assertEqual(len(list((blocked / "rules").glob("*.md"))), 3)

    def test_write_replaces_whole_keeps_the_mode_and_never_follows_a_link(self):
        write, key, target = BOOT["write"], self.base / "conf/key", self.base / "target"
        write(key, "old\n")
        key.chmod(0o600)
        with key.open() as reader:   # a reader that opened the old file still reads it whole
            write(key, "new\n")
            self.assertEqual(reader.read(), "old\n")
        self.assertEqual((key.read_text(), key.stat().st_mode & 0o777), ("new\n", 0o600))
        with patch.object(BOOT["os"], "replace", side_effect=OSError("cut short")), self.assertRaises(OSError):
            write(key, "never\n")
        self.assertEqual((key.read_text(), [p.name for p in key.parent.iterdir()]), ("new\n", ["key"]))
        target.write_text("the target's own\n")
        key.unlink()
        key.symlink_to(target)
        write(key, "plain\n")
        self.assertEqual((key.is_symlink(), key.read_text(), target.read_text()),
                         (False, "plain\n", "the target's own\n"))

    def test_scan_without_helloworld_beside_it_is_a_refusal(self):
        lone = self.base / "cache/shakedown"
        lone.mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "helloworld beside shakedown"):
            E.scan(lone, {}, self.words)

    def test_installed_budget_is_a_ceiling_account_never_lifts_and_no_row_is_primary(self):
        self.bootstrap("--config")
        # Every reading is under the week's pace, which lifts a soft bar; the last is inside the drain line's hours.
        probe = """
import json, sys, time
sys.path.insert(0, sys.argv[1] + "/modules/regatta/lib")
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
loader = SourceFileLoader("account_probe", sys.argv[1] + "/modules/lighthouse/bin/account")
acct = module_from_spec(spec_from_loader(loader.name, loader))
sys.modules[loader.name] = acct
loader.exec_module(acct)
now, out = time.time(), []
for row in acct.load_registry()["accounts"]:
    row["_login_off"] = None
    for used, hours in ((3, 100), (8, 100), (60, 60), (90, 1)):
        lim = {"five_hour": 0, "seven_day": used, "seven_day_resets": now + hours * 3600,
               "five_hour_resets": now + 3600, "at": now}
        out.append([row["label"], bool(row.get("primary")), used, bool(acct.judge(row, lim, now)[0])])
print(json.dumps(out))
"""
        env = {k: v for k, v in os.environ.items() if not k.startswith(("ACCOUNT", "TENANTS"))}
        env.update(HOME=str(self.hm), REGATTA_CONFIG=str(self.cfg), REGATTA_HOME=str(ROOT))
        result = subprocess.run([sys.executable, "-c", probe, str(ROOT)], env=env, capture_output=True, text=True,
                                stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout.splitlines()[-1]),
                         [[label, False, used, used < 7] for label in SPEC["logins"] for used in (3, 8, 60, 90)])

    def test_later_config_keeps_an_opened_lane_until_the_queue_home_moves(self):
        self.bootstrap("--config")
        opened = self.cfg / "wharf-runs/queue-repos"
        opened.write_text("skiff\n")
        self.bootstrap("--config")
        self.assertEqual(opened.read_text(), "skiff\n")
        queue = self.cfg / "wharf-runs/queue-repo"
        queue.write_text("off\n")   # node-up's pause: the lane stays, and so does the pause
        self.bootstrap("--config")
        self.assertEqual((opened.read_text(), queue.read_text()), ("skiff\n", "off\n"))
        for typed in ("Off\n", "OFF", "\noff\n# paused by hand\n"):   # every reader takes these as a pause too
            queue.write_text(typed)
            self.bootstrap("--config")
            self.assertEqual((opened.read_text(), queue.read_text()), ("skiff\n", "off\n"), repr(typed))
        table = self.overlay / "values.json"
        table.write_text(table.read_text().replace('"wharf-runs/queue-repo": "{owner}/logbook"',
                                                   '"wharf-runs/queue-repo": "{owner}/elsewhere"'))
        self.bootstrap("--config")   # the home moves during the pause: closed, still paused
        self.assertEqual((opened.read_text().strip(), queue.read_text()), ("", "off\n"))
        opened.write_text("skiff\n")
        queue.write_text("trial-org/elsewhere\n")
        table.write_text(table.read_text().replace("{owner}/elsewhere", "{owner}/logbook"))
        self.bootstrap("--config")
        self.assertEqual((opened.read_text().strip(), queue.read_text()), ("", "trial-org/logbook\n"))

    def test_a_second_host_keeps_the_row_node_up_wrote(self):
        self.bootstrap("--config")
        first = self.read("wharf-runs/dispatch-host")
        self.assertEqual((self.read("wharf-runs/host"), self.read("wharf-runs/run-cap")), (first, first + ":2"))
        (self.cfg / "wharf-runs/host").write_text("second-agent\n")
        self.bootstrap("--config")
        self.assertEqual((self.read("wharf-runs/host"), self.read("wharf-runs/run-cap")), ("second-agent", "second-agent:2"))
        self.assertEqual(self.read("wharf-runs/dispatch-host"), first)   # the first host stays the dispatch host

    def test_only_tracked_templates_render_and_no_published_file_spells_the_sentinel(self):
        words = (self.overlay / "wordlist.txt").read_text().split()
        self.assertIn(E.SENTINEL, words)
        for path in E.sources(MOD) + sorted((MOD / "bin").glob("*")) + sorted((MOD / "tests").glob("*.py")):
            if path.is_file():
                self.assertNotIn(E.SENTINEL, path.read_text(encoding="utf-8"), str(path))
        module = self.base / "module"
        for name in ("overlay", "vault"):
            (module / name).mkdir(parents=True)
            (module / name / "kept.md").write_text("kept\n")
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        for args in (("init", "-q"), ("add", ".")):
            subprocess.run(["git", "-C", str(module), *args], env=env, check=True, capture_output=True,
                           stdin=subprocess.DEVNULL, timeout=30)
        (module / "vault/stray.md").write_text("stray\n")
        (module / "vault/.DS_Store").write_bytes(b"\xff\xfe")
        names = [n for n in E.trees(module, SPEC) if n.endswith(".md")]
        self.assertEqual(names, ["overlay/kept.md", "vault/kept.md"])
        empty = self.base / "no-git"
        empty.mkdir()
        with patch.dict(os.environ, PATH=str(empty)), self.assertRaisesRegex(ValueError, "git did not list"):
            E.trees(module, SPEC)
        (module / "vault/kept.md").write_bytes(b"\xff")
        with self.assertRaisesRegex(ValueError, "vault/kept.md"):
            E.trees(module, SPEC)

    def test_installed_registry_passes_the_real_scope_consumer(self):
        self.bootstrap("--config")
        registry = json.loads(self.read("wharf/repos.json"))
        (self.out / "skiff").mkdir()
        scopes = runpy.run_path(str(ROOT / "modules/wharf/bin/scopes"))
        self.assertEqual(scopes["faults"](registry["repos"], registry["scopes"]), [])
        scope = registry["scopes"]["trial"]
        self.assertEqual(scope["file"], "trial.code-workspace")
        body, notes = scopes["render"]("trial", scope, registry["repos"], {}, self.out)
        self.assertEqual(notes, [])
        self.assertEqual([row["path"] for row in body["folders"]], ["skiff", "overlay", "vault"])

    def test_rendered_vault_has_no_standing_merge_grant(self):
        workflow = json.loads((self.out / "vault/.claude/workflow.json").read_text())
        self.assertNotIn("merge", workflow)

    def knowledge_environment(self):
        self.bootstrap("--config")
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        email = "test%sexample.invalid" % "@"
        env.update(HOME=str(self.hm), REGATTA_CONFIG=str(self.cfg), REGATTA_HOME=str(ROOT),
                   ATLAS_LAYER=str(self.overlay), ATLAS_VAULT=str(self.out / "vault"),
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_COUNT="2",
                   GIT_CONFIG_KEY_0="core.hooksPath", GIT_CONFIG_VALUE_0=os.devnull,
                   GIT_CONFIG_KEY_1="core.excludesFile", GIT_CONFIG_VALUE_1=os.devnull,
                   GIT_AUTHOR_NAME="Test", GIT_AUTHOR_EMAIL=email,
                   GIT_COMMITTER_NAME="Test", GIT_COMMITTER_EMAIL=email,
                   KNOWLEDGE_NO_PUSH="1", DISPATCH_HOST=SPEC["node"])
        for name in ("overlay", "vault"):
            repo = self.out / name
            for args in (("init", "-q", "-b", "main"), ("add", "."), ("commit", "-qm", "seed")):
                subprocess.run(["git", "-C", str(repo), *args], env=env, check=True,
                               capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
        return env

    def test_health_posts_and_commits_to_the_generated_vault_name(self):
        env = self.knowledge_environment()
        health = (ROOT / "modules/lighthouse/bin/health").read_text()
        # Exercise health's actual posting/commit path without its live maintenance passes.
        post = health[health.index("post_once() {"):health.index('\npython3 "$LIB/health_ff.py"')]
        logdir = self.base / "health-log"
        logdir.mkdir()
        env.update(VAULT_REPO=self.read("lighthouse/vault"), C=str(self.overlay), LOGDIR=str(logdir),
                   host=SPEC["node"], BULLETIN=str(ROOT / "modules/atlas/hooks/bulletin.py"),
                   COMMIT=str(ROOT / "modules/atlas/bin/knowledge-commit"))
        result = subprocess.run(["bash", "-e", "-c", post +
                                 '\npost_once "$LOGDIR/health.last" "synthetic check" "synthetic failure"\n'],
                                env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        committed = subprocess.run(["git", "-C", str(self.out / "vault"), "show", "HEAD:bulletin.md"],
                                   env=env, check=True, capture_output=True, text=True, timeout=30)
        self.assertIn("synthetic failure", committed.stdout)
        self.assertEqual(self.read("atlas/vault").splitlines()[1], str(self.out / "vault"))

    def test_the_vault_gets_the_knowledge_push_guard(self):
        env = self.knowledge_environment()
        env["CLAUDE_REPOS_JSON"] = str(self.cfg / "wharf/repos.json")
        result = subprocess.run([sys.executable, str(ROOT / "modules/wharf/bin/repos"), "--hooks"], env=env,
                                capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        templates = ROOT / "modules/wharf/templates/code/git-hooks"
        for name, guard in (("overlay", "pre-push"), ("vault", "pre-push-knowledge")):
            self.assertEqual((self.out / name / ".git/hooks/pre-push").read_bytes(), (templates / guard).read_bytes(), name)

    def test_both_knowledge_repositories_open_review_worktrees_without_global_ignores(self):
        env = self.knowledge_environment()
        for name in ("overlay", "vault"):
            with self.subTest(repo=name):
                repo = self.out / name
                result = subprocess.run(["bash", str(ROOT / "modules/atlas/bin/knowledge-commit"),
                                         name, "--open", "update-profile"], cwd=repo,
                                        env=env, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                worktree = repo / ".claude" / "worktrees" / "update-profile"
                self.assertEqual(result.stdout.strip(), str(worktree))
                self.assertTrue((worktree / ".git").is_file())

    def test_hooks_cover_default_selected_and_walked_homes_preserving_local_walk(self):
        self.bootstrap("--config")
        walk = self.cfg / "lighthouse/accounts.json"
        data = json.loads(walk.read_text())
        data["accounts"].append(dict(label="acct-c", home=str(self.hm / ".claude-acct-c")))
        walk.write_text(json.dumps(data))
        self.bootstrap("--config")
        self.assertEqual(json.loads(walk.read_text()), data)
        self.bootstrap("--hooks")
        for folder in (".claude", ".claude-acct-a", ".claude-acct-b", ".claude-acct-c"):
            self.assertEqual(len(list((self.hm / folder / "rules").glob("*.md"))), 3)
            hooks = json.loads((self.hm / folder / "settings.json").read_text())["hooks"]
            guards = [h for entry in hooks["PreToolUse"] for h in entry["hooks"]
                      if any(x in h["command"] for x in ("checkpoint.py", "secrets_guard.py"))]
            self.assertTrue(guards and all(h["onFailure"] == "block" for h in guards))
        data["accounts"].append(dict(label="acct-outside", home=str(self.base / "outside")))
        walk.write_text(json.dumps(data))
        (self.hm / ".claude-acct-a/settings.json").unlink()
        with self.assertRaisesRegex(ValueError, "outside.*acct-outside"):
            self.bootstrap("--hooks")
        self.assertFalse((self.base / "outside").exists())
        self.assertIn("hooks", json.loads((self.hm / ".claude-acct-a/settings.json").read_text()))   # still wired

    def test_core_check_clean_on_the_scratch_render(self):
        self.bootstrap("--config")
        (self.out / "regatta").symlink_to(ROOT, target_is_directory=True)
        self.bootstrap("--hooks")
        label = "dev.regatta.shakedown.queue-sweep"
        sweep = self.hm / "Library/LaunchAgents" / (label + ".plist")
        sweep.parent.mkdir(parents=True)
        sweep.write_bytes(plistlib.dumps({"Label": label}))
        launcher = self.base / "launchctl"
        launcher.write_text("#!/usr/bin/env python3\nimport sys\nsys.exit(0 if sys.argv[1:] == %r else 1)\n" %
                            ["print", "gui/%d/%s" % (os.getuid(), label)])
        launcher.chmod(0o755)
        result = subprocess.run(["bash", str(self.overlay / "bootstrap.sh"), "--check"],
                                env=dict(os.environ, HOME=str(self.hm), REGATTA_CONFIG=str(self.cfg),
                                         DISPATCH_LAUNCHCTL=str(launcher)),
                                capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_schedule_delegates_to_installers_and_health_and_propagates_failure(self):
        self.bootstrap("--config")
        self.assertIn("dev.regatta.autofinish", self.read("wharf-runs/clock-scripts").splitlines())
        with patch.dict(os.environ, {}, clear=True), patch.object(BOOT["subprocess"], "run") as run:
            with self.assertRaisesRegex(ValueError, "nothing was scheduled"):
                self.bootstrap("--schedule")
            self.assertEqual(run.call_count, 0)
            clock = self.out / "regatta/modules/wharf-runs/bin/clock"
            clock.parent.mkdir(parents=True)
            clock.write_text("")
            mirror = self.cfg / "wharf/transcript-mirror"
            mirror.write_text("# the peer goes here\n")
            self.bootstrap("--schedule")
            commands = [c.args[0] for c in run.call_args_list]
            self.assertEqual([c[-1] for c in commands[:-1]],
                             ["--schedule", "--schedule", "--schedule-backlog", "--schedule",
                              "--schedule-usage" if sys.platform == "darwin" else "--export"])
            self.assertIn("health", commands[-1])
            self.assertIn("--launchd", commands[-1])
            self.assertIn("04:10", commands[-1])
            self.assertIn(str(self.out / "regatta/modules/lighthouse/bin/health"), commands[-1][5])
            self.assertTrue(all(c.kwargs["env"]["REGATTA_CONFIG"] == str(self.cfg) for c in run.call_args_list))
            run.reset_mock()
            run.side_effect = subprocess.CalledProcessError(9, "installer")
            with self.assertRaises(subprocess.CalledProcessError):
                self.bootstrap("--schedule")
            self.assertEqual(run.call_count, 1)
        for mark in (dict(REGATTA_UNATTENDED="1"), dict(CLAUDE_CODE_SESSION_ATTENDED="0"),
                     dict(CLAUDE_CODE_DISABLE_BACKGROUND_TASKS="1")):
            with self.subTest(mark=mark), patch.dict(os.environ, mark, clear=True), \
                    patch.object(BOOT["subprocess"], "run") as run:
                with self.assertRaisesRegex(ValueError, "requires an attended"):
                    self.bootstrap("--schedule")
                self.assertEqual(run.call_count, 0)

    @unittest.skipUnless((ROOT / "modules/wharf-runs/bin/clock").is_file(), "clock is not in this tree (the public twin)")
    def test_health_schedule_uses_real_clock_and_keeps_config_in_the_job(self):
        self.bootstrap("--config")
        (self.out / "regatta").symlink_to(ROOT, target_is_directory=True)
        launcher = self.base / "clock-launchctl"
        launcher.write_text("#!/bin/sh\nexit 0\n")
        launcher.chmod(0o755)
        real_run = subprocess.run

        def install(argv, **kwargs):
            if argv[1].endswith("/bin/clock"):
                result = real_run(argv, **kwargs, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                return result
            return subprocess.CompletedProcess(argv, 0)

        env = dict(PATH=os.environ["PATH"], PYTHONDONTWRITEBYTECODE="1", CLOCK_BOOTOUT_WAIT="0",
                   CLOCK_LAUNCHCTL=str(launcher))
        with patch.dict(os.environ, env, clear=True), patch.object(BOOT["subprocess"], "run", side_effect=install):
            self.bootstrap("--schedule")
        job = plistlib.loads((self.hm / "Library/LaunchAgents/dev.regatta.shakedown.health.plist").read_bytes())
        argv = job["ProgramArguments"]
        self.assertEqual(argv[0], "/usr/bin/env")
        self.assertIn("REGATTA_CONFIG=" + str(self.cfg), argv)
        self.assertIn("REGATTA_HOME=" + str(self.out / "regatta"), argv)
        self.assertEqual(argv[-2:], ["bash", str(self.out / "regatta/modules/lighthouse/bin/health")])
        self.assertEqual(job["StartCalendarInterval"], dict(Hour=4, Minute=10))

    def test_surface_map_s20_rows_have_rendered_artifacts(self):
        path = ROOT / "docs/test-env-environment-2026-12-05/fixtures/surfaces-map.csv"
        if not path.exists():
            self.skipTest("private surface map is absent on the twin")
        with path.open() as stream:
            rows = [r for r in csv.DictReader(stream) if r["from step"] == "S20"]
        paths = {
            "the overlay: installer; registry; settings; rules": ("overlay/bootstrap.sh", "overlay/values.json",
                                                                  "overlay/rules/environment.md"),
            "the vault: the owner's profile; bulletin; memory; dreams; ideas; log; reports": (
                "vault/me/profile.md", "vault/dreams/.gitkeep", "vault/ideas/.gitkeep"),
            "the registry of repositories and scopes": ("overlay/repos.json",),
            "the login walk": ("overlay/accounts.json",),
            "tenants and week budgets": ("overlay/tenants.json", "overlay/budgets.json"),
            "the publish gate's private word list": ("overlay/wordlist.txt",),
            "the bulletin; memory; the weekly log": ("vault/bulletin.md", "vault/memory/.gitkeep", "vault/log.md"),
            "usage data and the cost ratio": ("overlay/cost-ratio.json", "vault/reports/.gitkeep"),
        }
        self.assertEqual({r["production's surface"] for r in rows}, set(paths))
        for row in rows:
            artifacts = paths[row["production's surface"]]
            for artifact in artifacts:
                self.assertTrue((self.out / artifact).is_file(), row["production's surface"] + ": " + artifact)


if __name__ == "__main__":
    unittest.main(verbosity=2)
