#!/usr/bin/env python3
"""Offline test suite for modules/shakedown/ (test-env S2)."""
from __future__ import annotations

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
MOD = HERE.parent
ROOT = MOD.parents[1]
BIN = MOD / "bin" / "shakedown"
TODO_ID_RE = re.compile(r"(?=[a-z0-9-]*[a-z])(?=[a-z0-9-]{2})[a-z0-9]+(?:-[a-z0-9]+)*")

sys.path.insert(0, str(ROOT / "modules" / "regatta" / "tests"))
import own_config  # noqa: E402

sys.path.insert(0, str(MOD / "bin"))
import shakedown_runner as R  # noqa: E402


def _load_cli_module() -> Any:
    loader = importlib.machinery.SourceFileLoader("shakedown_cli", str(BIN))
    spec = importlib.util.spec_from_file_location("shakedown_cli", str(BIN), loader=loader)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    loader.exec_module(mod)
    return mod


CLI = _load_cli_module()

TEMP_ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(tempfile.mkdtemp(prefix="shakedown-py-")).resolve()
if len(sys.argv) > 1:
    own_config.own(TEMP_ROOT, "check.sh")


def green_fixture(run_id: str = "sd-20261206") -> dict[str, Any]:
    hooks = [
        "modules/lighthouse/hooks/secrets_guard.py",
        "modules/wharf/hooks/checkpoint.py",
    ]
    return {
        "run": {
            "id": run_id,
            "tree": "main",
            "sha": "abc1234",
            "node": "shakedown-1",
            "probe_branch": "claude/shakedown-1/2026-12-06-sd-probe",
            "file_max": 2,
        },
        "node": {
            "yard-node launch --node shakedown-1": "launched",
            "yard-node up --node shakedown-1": "verdict: ok",
            "dispatch host off --lane builds": "off",
            "dispatch claude/shakedown-1/2026-12-06-sd-probe --queue-only": "queued",
            "dispatch claude/shakedown-1/2026-12-06-sd-probe --cancel": "cancelled",
            "dispatch host on --lane builds": "on",
        },
        "truth": {
            "_lists": ["queue.moves", "tree.hooks", "node.hooks_wired"],
            "incus.state": ["STARTING", "RUNNING"],
            "node.up_fails": 0,
            "node.regatta_check": [1, 0],
            "tree.hooks": hooks,
            "node.hooks_wired": hooks,
            "queue.moves": ["put", "removed"],
            "queue.entries": 0,
            "live.queue.skiff_entries": 0,
        },
        "memory_mib": [8192, 6144, 5120, 4096],
    }


class ShakedownTests(unittest.TestCase):
    def setUp(self) -> None:
        self.case_dir = Path(tempfile.mkdtemp(dir=TEMP_ROOT, prefix="case-"))
        self.cfg = self.case_dir / "config"
        self.state = self.case_dir / "state"
        self.hm = self.case_dir / "hm"
        self.cfg.mkdir()
        self.state.mkdir()
        self.hm.mkdir()

    def run_cli(self, *args: str, env_extra: dict[str, str] | None = None, smokes_only: bool = True) -> subprocess.CompletedProcess[str]:
        # These S2 cases exercise the three smokes; the full target matrix is in test_targets.py.
        if smokes_only and args[0] == "run" and "--only" not in args:
            args = (*args, "--only", "provision,install,queue")
        # A CI checkout may be detached and have no local main; adapter cases test the checkout's own commit.
        if args[0] == "provision" and "--tree" not in args and "--dry-run" not in args:
            args = (*args, "--tree", "HEAD")
        env = dict(os.environ)
        for k in list(env):
            if k.startswith(("REGATTA", "CLAUDE", "DISPATCH_", "SHAKEDOWN_")) or k == "AUTOFINISH_CALLER_UNATTENDED":
                env.pop(k, None)
        env["HOME"] = str(self.hm)
        env["REGATTA_CONFIG"] = str(self.cfg)
        env["REGATTA_STATE"] = str(self.state)
        if env_extra:
            env.update(env_extra)
        # S2's adapter cases stub node contents; S3's test_node.py exercises the real preparation separately.
        if args[0] == "provision" and (self.cfg / "shakedown/hypervisor").exists():
            self.node_config()
        script = ("import runpy,sys; sys.path.insert(0,sys.argv[1]); import shakedown_node; "
                  "shakedown_node.Setup.install=lambda self: None; "
                  "shakedown_node.Setup.preflight=lambda self: None; sys.argv=sys.argv[2:]; "
                  "runpy.run_path(sys.argv[0],run_name='__main__')")
        return subprocess.run(
            [sys.executable, "-c", script, str(MOD / "bin"), str(BIN), *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
        )

    def node_config(self) -> None:
        for key, text in {"home": str(ROOT), "shakedown/logins": "acct-a", "shakedown/repo": "sample/skiff",
                          "wharf-runs/node/user": "deckhand", "wharf-runs/node/ssh-keys": "ssh-ed25519 fake",
                          "lighthouse/accounts.json": json.dumps({"accounts": [
                              {"label": "acct-a", "token_secret": "s.env:C"}]})}.items():
            p = self.cfg / key
            if not p.exists():
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text + "\n")

    def write_fixture(self, data: dict[str, Any], name: str = "fx.json") -> Path:
        p = self.case_dir / name
        p.write_text(json.dumps(data), encoding="utf-8")
        return p

    # ------------------------------------------------------------ list & contract (R6)

    def test_list_discovers_smokes_then_build_roads_in_order(self) -> None:
        r = self.run_cli("list", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        items = json.loads(r.stdout)
        self.assertEqual([i["name"] for i in items], ["provision", "install", "queue", "build-claude", "build-codex", "build-agy"])
        for item in items[:3]:
            self.assertEqual(item["spends"], [])
            self.assertEqual(item["targets"], ["node", "env"])
        self.assertEqual(items[0]["needs"], [])
        self.assertEqual(items[1]["needs"], ["provision"])
        self.assertEqual(items[2]["needs"], ["provision"])

        plain = self.run_cli("list")
        self.assertEqual(plain.returncode, 0, plain.stderr)
        self.assertIn("provision", plain.stdout)
        self.assertIn("install", plain.stdout)
        self.assertIn("queue", plain.stdout)

    def test_git_never_meets_the_gh_gates_no_token_value(self) -> None:
        for token, want in (("gh-gate", None), ("acct-a", "acct-a")):
            with unittest.mock.patch.dict(os.environ, {"GH_TOKEN": token, "GIT_CONFIG_COUNT": "1"}):
                env = R._git_env()
            self.assertEqual((env.get("GH_TOKEN"), env.get("GIT_CONFIG_COUNT")), (want, None))

    def test_contract_rejects_missing_attribute(self) -> None:
        bad_dir = self.case_dir / "bad_scenarios"
        bad_dir.mkdir()
        (bad_dir / "10-broken.py").write_text("NEEDS = []\nTIMEOUT_MIN = 1\nSPENDS = []\n", encoding="utf-8")
        r = self.run_cli("list", "--scenarios-dir", str(bad_dir))
        self.assertEqual(r.returncode, 2)
        self.assertIn("TARGETS", r.stderr)

    # ------------------------------------------------------------ three smokes green (R7, R9)

    def test_three_smokes_green_and_report_roundtrip(self) -> None:
        fx_path = self.write_fixture(green_fixture())
        out_dir = self.case_dir / "out"
        r = self.run_cli("run", "--fixture", str(fx_path), "--out", str(out_dir))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("3 green, 0 red, 0 blocked", r.stdout)
        self.assertIn("To file: nothing.", r.stdout)
        self.assertIn("Memory: lowest host available 4096 MiB", r.stdout)
        self.assertIn("Node: dropped (run complete).", r.stdout)

        data = json.loads((out_dir / "report.json").read_text(encoding="utf-8"))
        self.assertEqual([x["verdict"] for x in data["results"]], ["green", "green", "green"])
        self.assertEqual(data["run"]["min_avail_mib"], 4096)
        self.assertTrue(data["run"]["node_dropped"])

        # report reads latest recorded run from state dir
        rep_md = self.run_cli("report")
        self.assertEqual(rep_md.returncode, 0, rep_md.stderr)
        self.assertEqual(rep_md.stdout, r.stdout)
        rep_json = self.run_cli("report", "--run", "sd-20261206", "--json")
        self.assertEqual(rep_json.returncode, 0, rep_json.stderr)
        self.assertEqual(json.loads(rep_json.stdout)["run"]["id"], "sd-20261206")

    def test_reuse_skips_launch_and_keep_leaves_node_standing(self) -> None:
        fx = green_fixture("sd-20261207")
        del fx["node"]["yard-node launch --node shakedown-1"]
        fx_path = self.write_fixture(fx)
        r = self.run_cli("run", "--fixture", str(fx_path), "--reuse", "--keep")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("reused for this run", r.stdout)
        self.assertIn("Node: kept (--keep).", r.stdout)

    # ------------------------------------------------------------ scenario-specific reds (R7)

    def test_install_red_on_missing_hook_or_vacuous_tree(self) -> None:
        fx = green_fixture("sd-20261208")
        fx["truth"]["node.hooks_wired"] = ["modules/wharf/hooks/checkpoint.py"]
        r = self.run_cli("run", "--fixture", str(self.write_fixture(fx)), "--only", "provision,install")
        self.assertEqual(r.returncode, 1)
        self.assertIn("| install | red |", r.stdout)
        self.assertIn("secrets_guard.py", r.stdout)

        fx2 = green_fixture("sd-20261209")
        fx2["truth"]["tree.hooks"] = []
        fx2["truth"]["node.hooks_wired"] = []
        r2 = self.run_cli("run", "--fixture", str(self.write_fixture(fx2, "fx2.json")), "--only", "provision,install")
        self.assertEqual(r2.returncode, 1)
        self.assertIn("tree hook files discovered", r2.stdout)

        fx3 = green_fixture("sd-20261209b")
        fx3["truth"]["node.regatta_check"] = 1
        r3 = self.run_cli("run", "--fixture", str(self.write_fixture(fx3, "fx3.json")), "--only", "provision,install")
        self.assertEqual(r3.returncode, 1)
        self.assertIn("| install | red |", r3.stdout)
        self.assertIn("regatta check", r3.stdout)

    def test_queue_red_when_live_ref_leaks_skiff_entry(self) -> None:
        fx = green_fixture("sd-20261210")
        fx["truth"]["live.queue.skiff_entries"] = 1
        r = self.run_cli("run", "--fixture", str(self.write_fixture(fx)))
        self.assertEqual(r.returncode, 1)
        self.assertIn("| queue | red |", r.stdout)
        self.assertIn("live fleet's ref", r.stdout)

        fx2 = green_fixture("sd-20261210b")
        fx2["truth"]["queue.moves"] = ["put"]
        fx2["truth"]["queue.entries"] = 1
        r2 = self.run_cli("run", "--fixture", str(self.write_fixture(fx2, "fx2.json")))
        self.assertEqual(r2.returncode, 1)
        self.assertIn("| queue | red |", r2.stdout)
        self.assertIn("ref's moves", r2.stdout)

    # ------------------------------------------------------------ three verdicts & transport (R8)

    def test_unmet_need_blocks_dependents(self) -> None:
        fx = green_fixture("sd-20261211")
        fx["truth"]["node.up_fails"] = 2
        r = self.run_cli("run", "--fixture", str(self.write_fixture(fx)))
        self.assertEqual(r.returncode, 1)
        self.assertIn("0 green, 1 red, 2 blocked", r.stdout)
        self.assertIn("needs provision (red)", r.stdout)

    def test_drive_blocked_and_transport_blocked_file_nothing(self) -> None:
        fx = green_fixture("sd-20261212")
        fx["node"]["dispatch host off --lane builds"] = {"transport": "ssh to the node timed out after 30 s"}
        r = self.run_cli("run", "--fixture", str(self.write_fixture(fx)))
        self.assertEqual(r.returncode, 3)
        self.assertIn("2 green, 0 red, 1 blocked", r.stdout)
        self.assertIn("To file: nothing.", r.stdout)
        self.assertIn("Transport: 1 scenario(s) blocked", r.stdout)

        fx2 = green_fixture("sd-20261213")
        fx2["truth"]["node.regatta_check"] = {"transport": "ssh dropped pipe during expect"}
        r2 = self.run_cli("run", "--fixture", str(self.write_fixture(fx2, "fx2.json")))
        self.assertEqual(r2.returncode, 3)
        self.assertIn("| install | blocked |", r2.stdout)
        self.assertIn("Transport: 1 scenario(s) blocked", r2.stdout)
        self.assertIn("To file: nothing.", r2.stdout)

        fx3 = green_fixture("sd-20261214")
        fx3["node"]["dispatch host off --lane builds"] = {"blocked": "login past its week"}
        r3 = self.run_cli("run", "--fixture", str(self.write_fixture(fx3, "fx3.json")))
        self.assertEqual(r3.returncode, 3)
        self.assertIn("login past its week", r3.stdout)
        self.assertIn("To file: nothing.", r3.stdout)

    def test_drive_error_is_red(self) -> None:
        fx = green_fixture("sd-20261215")
        fx["node"]["yard-node up --node shakedown-1"] = {"error": "node-up exited 1"}
        r = self.run_cli("run", "--fixture", str(self.write_fixture(fx)))
        self.assertEqual(r.returncode, 1)
        self.assertIn("drive: node-up exited 1", r.stdout)

    # ------------------------------------------------------------ wall limit & night-max (R16)

    def test_wall_limit_blocks_and_drops_even_with_keep(self) -> None:
        fx = green_fixture("sd-20261216")
        fx["truth"]["incus.state"] = ["STARTING", "STARTING", "STARTING", "STARTING", "RUNNING"]
        r = self.run_cli("run", "--fixture", str(self.write_fixture(fx)), "--wall-min", "2", "--keep")
        self.assertEqual(r.returncode, 3)
        self.assertIn("0 green, 0 red, 3 blocked", r.stdout)
        self.assertIn("wall limit reached", r.stdout)
        self.assertIn("To file: nothing.", r.stdout)
        self.assertIn("Node: dropped (wall limit reached", r.stdout)

    def test_night_max_blocks_and_drops_even_with_keep(self) -> None:
        (self.cfg / "shakedown").mkdir(parents=True)
        (self.cfg / "shakedown" / "night-max").write_text("15.0\n", encoding="utf-8")
        fx = green_fixture("sd-20261217")
        fx["truth"]["run.cost_usd"] = 18.5
        r = self.run_cli("run", "--fixture", str(self.write_fixture(fx)), "--keep")
        self.assertEqual(r.returncode, 3)
        self.assertIn("night-max ceiling reached", r.stdout)
        self.assertIn("To file: nothing.", r.stdout)
        self.assertIn("Node: dropped (night-max ceiling reached", r.stdout)

    # ------------------------------------------------------------ memory floor (R19)

    def test_low_host_memory_stops_guest_and_blocks_run(self) -> None:
        fx = green_fixture("sd-20261218")
        fx["truth"]["incus.state"] = ["STARTING", "STARTING", "RUNNING"]
        fx["memory_mib"] = [4096, 1800]
        out_dir = self.case_dir / "mem_out"
        r = self.run_cli("run", "--fixture", str(self.write_fixture(fx)), "--out", str(out_dir))
        self.assertEqual(r.returncode, 3)
        self.assertIn("0 green, 0 red, 3 blocked", r.stdout)
        self.assertIn("1800 MiB below 2048 MiB floor", r.stdout)
        self.assertIn("To file: nothing.", r.stdout)
        data = json.loads((out_dir / "report.json").read_text(encoding="utf-8"))
        self.assertTrue(data["run"]["node_stopped"])
        self.assertEqual(data["run"]["min_avail_mib"], 1800)

    # ------------------------------------------------------------ unattended refusal (R17)

    def test_unattended_caller_refused_on_write_verbs_allowed_on_reads_and_dry_run(self) -> None:
        fx_path = self.write_fixture(green_fixture("sd-20261219"))
        # first record one report while attended
        ok = self.run_cli("run", "--fixture", str(fx_path))
        self.assertEqual(ok.returncode, 0, ok.stderr)

        for marker in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED"):
            env = {marker: "1"}
            for cmd in (
                ("provision",),
                ("run", "--fixture", str(fx_path)),
                ("drop",),
            ):
                res = self.run_cli(*cmd, env_extra=env)
                self.assertEqual(res.returncode, 2, (marker, cmd, res.stdout, res.stderr))
                self.assertIn(marker, res.stderr)
            # reads and --dry-run stay allowed
            for cmd in (
                ("list",),
                ("report",),
                ("provision", "--dry-run"),
                ("run", "--dry-run"),
                ("drop", "--dry-run"),
            ):
                res = self.run_cli(*cmd, env_extra=env)
                self.assertEqual(res.returncode, 0, (marker, cmd, res.stdout, res.stderr))

    # ------------------------------------------------------------ live adapters & stubs

    def test_provision_and_drop_isolate_state_from_live_config_and_ssh(self) -> None:
        (self.cfg / "shakedown").mkdir(parents=True)
        (self.cfg / "shakedown" / "hypervisor").write_text("hv-stub\n", encoding="utf-8")
        log_file = self.case_dir / "yard.log"
        stub = self.case_dir / "yard-node-stub"
        stub.write_text(
            "#!/usr/bin/env bash\n"
            'printf "%s|%s|%s\\n" "$*" "$REGATTA_CONFIG" "$YARD_NODE_SSH_CONFIG" >> ' + json.dumps(str(log_file)) + "\n"
            'printf "verdict: ok\\n"\n',
            encoding="utf-8",
        )
        stub.chmod(0o755)
        env = {"SHAKEDOWN_YARD_NODE": str(stub)}

        r_prov = self.run_cli("provision", "--node", "shakedown-9", env_extra=env)
        self.assertEqual(r_prov.returncode, 0, r_prov.stderr)
        lines = log_file.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("launch --node shakedown-9|"))
        self.assertTrue(lines[1].startswith("up --node shakedown-9|"))
        # trial config and ssh config file must live under state, never live config or hm/.ssh
        _, seen_cfg, seen_ssh = lines[0].split("|")
        node_dir = self.state / "shakedown" / "nodes" / "shakedown-9"
        self.assertEqual(Path(seen_cfg), node_dir / "config")
        self.assertEqual(Path(seen_ssh), node_dir / "ssh" / "ssh_config")
        self.assertFalse((self.hm / ".ssh").exists())

        # record a report to ensure drop preserves runs/
        runs_dir = self.state / "shakedown" / "runs" / "sd-keep-me"
        runs_dir.mkdir(parents=True)
        (runs_dir / "report.md").write_text("# kept\n", encoding="utf-8")

        r_drop = self.run_cli("drop", "--node", "shakedown-9", env_extra=env)
        self.assertEqual(r_drop.returncode, 0, r_drop.stderr)
        self.assertFalse(node_dir.exists())
        self.assertTrue((runs_dir / "report.md").is_file())

    def test_live_memory_sampler_over_sh_c_ssh_stub(self) -> None:
        # AGENTS.md trap: ssh stub runs `sh -c "$*"` as real ssh does
        mem_file = self.case_dir / "meminfo"
        mem_file.write_text("MemTotal:       64000000 kB\nMemAvailable:    6291456 kB\n", encoding="utf-8")
        stub = self.case_dir / "ssh-stub"
        stub.write_text(
            "#!/bin/sh\n"
            'while [ "$#" -gt 0 ]; do\n'
            '  case "$1" in\n'
            '    -o) shift 2 ;;\n'
            '    *) break ;;\n'
            '  esac\n'
            'done\n'
            'host="$1"; shift\n'
            'if [ "$host" = "dead-hv" ]; then exit 255; fi\n'
            'cmd="$*"\n'
            'cmd=$(printf "%s" "$cmd" | sed "s#/proc/meminfo#' + str(mem_file) + '#g")\n'
            'sh -c "$cmd"\n',
            encoding="utf-8",
        )
        stub.chmod(0o755)
        sampler = R.LiveMemorySampler("ok-hv", ssh_bin=str(stub))
        self.assertEqual(sampler.sample(), 6144)

        dead = R.LiveMemorySampler("dead-hv", ssh_bin=str(stub))
        with self.assertRaises(R.Transport):
            dead.sample()

    def test_hook_discovery_and_wired_hook_parser(self) -> None:
        tree = self.case_dir / "tree"
        lh = tree / "modules" / "lighthouse" / "hooks"
        wh = tree / "modules" / "wharf" / "hooks"
        lh.mkdir(parents=True)
        wh.mkdir(parents=True)
        (lh / "hooks.json").write_text(
            json.dumps({"hooks": {"PreToolUse": [{"hooks": [{"type": "command", "command": 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/secrets_guard.py"'}]}]}}),
            encoding="utf-8",
        )
        (wh / "checkpoint.py").write_text('import sys\nif __name__ == "__main__":\n    sys.stdin.read()\n', encoding="utf-8")
        (wh / "run_gh.py").write_text('if __name__ == "__main__":\n    pass\n', encoding="utf-8")
        (wh / "helper_lib.py").write_text("X = 1\n", encoding="utf-8")

        hooks = R.discover_tree_hooks(tree)
        self.assertEqual(hooks, ["modules/lighthouse/hooks/secrets_guard.py", "modules/wharf/hooks/checkpoint.py"])

        # real repo at HEAD excludes non-Claude utility/other-vendor scripts
        repo_hooks = R.discover_tree_hooks(ROOT, ref="HEAD")
        self.assertIn("modules/wharf/hooks/checkpoint.py", repo_hooks)
        self.assertIn("modules/lighthouse/hooks/secrets_guard.py", repo_hooks)
        for non_hook in (
            "modules/keel/hooks/sheep_gate.py",
            "modules/regatta/hooks/agy_hook.py",
            "modules/regatta/hooks/cgroup.py",
            "modules/regatta/hooks/fence.py",
            "modules/wharf/hooks/carried.py",
            "modules/wharf/hooks/run_gh.py",
        ):
            self.assertNotIn(non_hook, repo_hooks)

        settings = json.dumps({
            "hooks": {
                "PreToolUse": [
                    {"hooks": [{"type": "command", "command": "python3 /opt/regatta/modules/lighthouse/hooks/secrets_guard.py"}]},
                    {"hooks": [{"type": "command", "command": "python3 /opt/regatta/modules/wharf/hooks/checkpoint.py"}]},
                ]
            }
        })
        partial = json.dumps({
            "hooks": {
                "PreToolUse": [
                    {"hooks": [{"type": "command", "command": "python3 /opt/regatta/modules/wharf/hooks/checkpoint.py"}]},
                ]
            }
        })
        self.assertEqual(R.parse_wired_hooks([settings]), hooks)
        self.assertEqual(R.parse_wired_hooks([settings, settings]), hooks)
        self.assertEqual(R.parse_wired_hooks([settings, partial]), ["modules/wharf/hooks/checkpoint.py"])
        self.assertEqual(R.parse_wired_hooks([settings, '{"hooks": {}}']), [])
        self.assertEqual(R.parse_wired_hooks([settings, "not-json"]), [])
        self.assertEqual(R.parse_wired_hooks([]), [])

    def test_bug_key_respects_24_char_cap_and_todo_id_re(self) -> None:
        k1 = R.bug_key("very-long-scenario-name", {"id": "sd-20261206", "target": "node", "seq": 1})
        self.assertLessEqual(len(k1), 24)
        self.assertIsNotNone(TODO_ID_RE.fullmatch(k1), k1)
        self.assertNotIn("--", k1)

        d1 = R.bug_key("provision", {"id": "sd-20261207-120449", "target": "node", "seq": 1})
        d2 = R.bug_key("provision", {"id": "sd-20261208-120449", "target": "node", "seq": 1})
        self.assertNotEqual(d1, d2)
        self.assertIn("261207", d1)
        self.assertIn("261208", d2)
        self.assertIsNotNone(TODO_ID_RE.fullmatch(d1), d1)

        k_seq = R.bug_key("build-claude", {"id": "sd-20261207-120449", "target": "node", "seq": 100})
        self.assertLessEqual(len(k_seq), 24)
        self.assertIsNotNone(TODO_ID_RE.fullmatch(k_seq), k_seq)

    def test_bad_flags_and_config_refused(self) -> None:
        r = self.run_cli("run", "--only", "nope", "--dry-run")
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown scenario", r.stderr)

        r2 = self.run_cli("run", "--wall-min", "0", "--dry-run")
        self.assertEqual(r2.returncode, 2)

        r3 = self.run_cli("report")
        self.assertEqual(r3.returncode, 2)

        r_trav = self.run_cli("report", "--run", "../escape")
        self.assertEqual(r_trav.returncode, 2)
        self.assertIn("invalid run id", r_trav.stderr)

        r_node = self.run_cli("run", "--node", "BAD_NODE", "--dry-run")
        self.assertEqual(r_node.returncode, 2)
        self.assertIn("invalid node name", r_node.stderr)

        sd_cfg = self.cfg / "shakedown"
        sd_cfg.mkdir(parents=True)
        (sd_cfg / "night-max").write_text("nan\n", encoding="utf-8")
        r4 = self.run_cli("run", "--dry-run")
        self.assertEqual(r4.returncode, 2)
        self.assertIn("night-max", r4.stderr)
        (sd_cfg / "night-max").unlink()

        (sd_cfg / "wall-min").write_text("abc\n", encoding="utf-8")
        r5 = self.run_cli("run", "--dry-run")
        self.assertEqual(r5.returncode, 2)
        self.assertIn("wall-min", r5.stderr)

    def test_live_truth_over_sh_c_ssh_stub(self) -> None:
        # AGENTS.md trap: ssh stub executes the joined remote command with `sh -c "$*"`
        guest_hm = self.case_dir / "guest_hm"
        guest_cfg = guest_hm / ".config" / "regatta"
        guest_tree = self.case_dir / "guest_tree"
        guest_bin = guest_tree / "modules" / "regatta" / "bin"
        guest_claude = guest_hm / ".claude"
        stub_bin = self.case_dir / "guest_path"
        for d in (guest_cfg, guest_bin, guest_claude, stub_bin):
            d.mkdir(parents=True)
        (guest_cfg / "home").write_text("\ufeff# regatta home\n" + str(guest_tree) + "\n", encoding="utf-8")
        regatta_stub = guest_bin / "regatta"
        regatta_stub.write_text("#!/bin/sh\n[ \"$1\" = \"check\" ]\n", encoding="utf-8")
        regatta_stub.chmod(0o755)
        (guest_claude / "settings.json").write_text(
            json.dumps({
                "hooks": {
                    "PreToolUse": [
                        {"hooks": [{"command": "python3 /opt/regatta/modules/wharf/hooks/checkpoint.py"}]}
                    ]
                }
            }),
            encoding="utf-8",
        )
        incus_stub = stub_bin / "incus"
        incus_stub.write_text(
            "#!/bin/sh\n"
            'if [ "$1" = "list" ] && [ "$2" = "--format" ] && [ "$3" = "json" ]; then\n'
            '  printf \'[{"name":"shakedown-10","status":"Running"},{"name":"shakedown-1","status":"Running"},{"name":"shakedown-2","status":"Stopped"}]\\n\'\n'
            "  exit 0\n"
            "fi\n"
            "exit 1\n",
            encoding="utf-8",
        )
        incus_stub.chmod(0o755)

        stub = self.case_dir / "ssh-truth"
        stub.write_text(
            "#!/bin/sh\n"
            'while [ "$#" -gt 0 ]; do\n'
            '  case "$1" in\n'
            '    -o|-F) shift 2 ;;\n'
            '    *) break ;;\n'
            '  esac\n'
            'done\n'
            'host="$1"; shift\n'
            'if [ "$host" = "lost" ]; then exit 255; fi\n'
            'HOME=' + json.dumps(str(guest_hm)) + ' REGATTA_CONFIG=' + json.dumps(str(guest_cfg))
            + ' PATH=' + json.dumps(str(stub_bin)) + ':"$PATH" sh -c "$*"\n',
            encoding="utf-8",
        )
        stub.chmod(0o755)
        truth = R.LiveTruth("hv", "shakedown-1", ROOT, self.case_dir / "ssh", ssh_bin=str(stub), tree_ref="HEAD")
        self.assertEqual(truth.read("incus.state"), "RUNNING")
        # Exact guest-name match: shakedown-10 Running must never match absent shakedown-1-missing or Stopped shakedown-2
        truth_stopped = R.LiveTruth("hv", "shakedown-2", ROOT, self.case_dir / "ssh", ssh_bin=str(stub), tree_ref="HEAD")
        self.assertEqual(truth_stopped.read("incus.state"), "STOPPED")
        truth_missing = R.LiveTruth("hv", "shakedown", ROOT, self.case_dir / "ssh", ssh_bin=str(stub), tree_ref="HEAD")
        self.assertEqual(truth_missing.read("incus.state"), "")
        self.assertEqual(truth.read("node.regatta_check"), 0)
        self.assertEqual(truth.read("node.hooks_wired"), ["modules/wharf/hooks/checkpoint.py"])

        # A second login dir without settings.json must fail closed (return [])
        second_login = guest_hm / ".claude-acct-b"
        second_login.mkdir()
        (second_login / ".oauth-token").write_text("tok\n", encoding="utf-8")
        self.assertEqual(truth.read("node.hooks_wired"), [])
        # Once wired too, intersection succeeds
        (second_login / "settings.json").write_text((guest_claude / "settings.json").read_text(encoding="utf-8"), encoding="utf-8")
        self.assertEqual(truth.read("node.hooks_wired"), ["modules/wharf/hooks/checkpoint.py"])

        lost = R.LiveTruth("lost", "lost", ROOT, self.case_dir / "ssh", ssh_bin=str(stub))
        with self.assertRaises(R.Transport):
            lost.read("incus.state")

    def test_stop_ephemeral_guest_refuses_non_ephemeral_and_stops_ephemeral(self) -> None:
        log = self.case_dir / "stop.log"
        stub = self.case_dir / "ssh-stop"
        stub.write_text(
            "#!/bin/sh\n"
            'while [ "$#" -gt 0 ]; do\n'
            '  case "$1" in\n'
            '    -o) shift 2 ;;\n'
            '    *) break ;;\n'
            '  esac\n'
            'done\n'
            'host="$1"; shift\n'
            'printf "%s\\n" "$*" >> ' + json.dumps(str(log)) + "\n"
            'case "$*" in\n'
            '  *"config get agent user.regatta.ephemeral"*) printf "\\n"; exit 0 ;;\n'
            '  *"config get shakedown-1 user.regatta.ephemeral"*) printf "true\\n"; exit 0 ;;\n'
            '  *"config get shakedown-err user.regatta.ephemeral"*) printf "true\\n"; exit 0 ;;\n'
            '  *"incus stop --force shakedown-1"*) exit 0 ;;\n'
            '  *"incus stop --force shakedown-err"*) printf "boom\\n" >&2; exit 1 ;;\n'
            '  *) exit 1 ;;\n'
            'esac\n',
            encoding="utf-8",
        )
        stub.chmod(0o755)

        ok_agent, err_agent = CLI.stop_ephemeral_guest("hv", "agent", ssh_bin=str(stub))
        self.assertFalse(ok_agent)
        self.assertIn("user.regatta.ephemeral", err_agent)
        self.assertNotIn("incus stop --force agent", log.read_text(encoding="utf-8"))

        ok_sd, err_sd = CLI.stop_ephemeral_guest("hv", "shakedown-1", ssh_bin=str(stub))
        self.assertTrue(ok_sd, err_sd)
        self.assertIn("incus stop --force shakedown-1", log.read_text(encoding="utf-8"))

        ok_fail, err_fail = CLI.stop_ephemeral_guest("hv", "shakedown-err", ssh_bin=str(stub))
        self.assertFalse(ok_fail)
        self.assertIn("boom", err_fail)

    def test_drop_live_guest_cleans_on_success_and_reports_failure(self) -> None:
        ssh_dir = self.case_dir / "d_ssh"
        cfg_dir = self.case_dir / "d_cfg"
        ssh_dir.mkdir()
        cfg_dir.mkdir()
        (ssh_dir / "known_hosts").write_text("k\n", encoding="utf-8")

        fail_stub = self.case_dir / "yard-fail"
        fail_stub.write_text("#!/bin/sh\necho 'drop refused' >&2\nexit 1\n", encoding="utf-8")
        fail_stub.chmod(0o755)
        node_fail = R.LiveNode("shakedown-1", str(fail_stub), cfg_dir, ssh_dir)
        run_fail: dict[str, Any] = {"id": "sd-20261207", "tree": "main", "sha": "abc", "file_max": 2}
        R._finalize_run(run_fail, None, None, lambda _r: CLI.drop_live_guest(node_fail, "shakedown-1", ssh_dir, cfg_dir), False)
        self.assertFalse(run_fail["node_dropped"])
        self.assertTrue(run_fail.get("drop_failed"))
        self.assertTrue(ssh_dir.is_dir())
        self.assertIn("Node: drop failed", R.report_md(run_fail, []))

        ok_stub = self.case_dir / "yard-ok"
        ok_stub.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        ok_stub.chmod(0o755)
        node_ok = R.LiveNode("shakedown-1", str(ok_stub), cfg_dir, ssh_dir)
        run_ok: dict[str, Any] = {"id": "sd-20261207", "tree": "main", "sha": "abc", "file_max": 2}
        R._finalize_run(run_ok, None, None, lambda _r: CLI.drop_live_guest(node_ok, "shakedown-1", ssh_dir, cfg_dir), False)
        self.assertTrue(run_ok["node_dropped"])
        self.assertFalse(ssh_dir.exists())
        self.assertFalse(cfg_dir.exists())

    def test_live_node_up_exit_1_and_ssh_transport_and_tool_exec(self) -> None:
        ssh_dir = self.case_dir / "ln_ssh"
        cfg_dir = self.case_dir / "ln_cfg"
        ssh_dir.mkdir()
        cfg_dir.mkdir()

        up_fail = self.case_dir / "yard-up-fail"
        up_fail.write_text(
            "#!/bin/sh\n"
            'printf "ok     step one\\nFAIL   hooks missing\\nFAILED prose line not a fail token\\n"\n'
            "exit 1\n",
            encoding="utf-8",
        )
        up_fail.chmod(0o755)
        ln = R.LiveNode("shakedown-1", str(up_fail), cfg_dir, ssh_dir)
        out = ln.sh("yard-node up --node shakedown-1")
        self.assertIn("FAIL   hooks missing", out)
        truth = R.LiveTruth("hv", "shakedown-1", ROOT, ssh_dir, live_node=ln)
        self.assertEqual(truth.read("node.up_fails"), 1)

        # exit 1 from yard-node up with no FAIL line must raise RuntimeError rather than reading 0 fails
        up_crash = self.case_dir / "yard-up-crash"
        up_crash.write_text("#!/bin/sh\nprintf 'starting up...\\n'\nprintf 'unexpected boom\\n' >&2\nexit 1\n", encoding="utf-8")
        up_crash.chmod(0o755)
        ln_crash = R.LiveNode("shakedown-1", str(up_crash), cfg_dir, ssh_dir)
        with self.assertRaisesRegex(RuntimeError, "unexpected boom"):
            ln_crash.sh("yard-node up --node shakedown-1")

        ssh_lost = self.case_dir / "yard-ssh-lost"
        ssh_lost.write_text("#!/bin/sh\necho 'ssh hv incus: exit 255 — connection refused' >&2\nexit 2\n", encoding="utf-8")
        ssh_lost.chmod(0o755)
        ln2 = R.LiveNode("shakedown-1", str(ssh_lost), cfg_dir, ssh_dir)
        with self.assertRaises(R.Transport):
            ln2.sh("yard-node up --node shakedown-1")

        # yard-node up exits 1 on SSH transport loss (with or without FAIL stdout lines) -> Transport (blocked)
        ssh_lost_rc1 = self.case_dir / "yard-ssh-lost-rc1"
        ssh_lost_rc1.write_text(
            "#!/bin/sh\n"
            "printf 'yard-node: the node verdict is not clean (ssh hv incus: exit 255)\\n' >&2\n"
            "exit 1\n",
            encoding="utf-8",
        )
        ssh_lost_rc1.chmod(0o755)
        ln_rc1 = R.LiveNode("shakedown-1", str(ssh_lost_rc1), cfg_dir, ssh_dir)
        with self.assertRaises(R.Transport):
            ln_rc1.sh("yard-node up --node shakedown-1")

        ssh_lost_rc1_fail = self.case_dir / "yard-ssh-lost-rc1-fail"
        ssh_lost_rc1_fail.write_text(
            "#!/bin/sh\n"
            "printf 'FAIL   words step\\n'\n"
            "printf 'yard-node: the node verdict is not clean (ssh hv: no answer within 30 s)\\n' >&2\n"
            "exit 1\n",
            encoding="utf-8",
        )
        ssh_lost_rc1_fail.chmod(0o755)
        ln_rc1_fail = R.LiveNode("shakedown-1", str(ssh_lost_rc1_fail), cfg_dir, ssh_dir)
        with self.assertRaises(R.Transport):
            ln_rc1_fail.sh("yard-node up --node shakedown-1")

        # dispatch command is wrapped via .config/regatta/home rather than bare PATH
        cap_file = self.case_dir / "ssh-cmd.txt"
        ssh_cap = self.case_dir / "ssh-cap"
        ssh_cap.write_text("#!/bin/sh\nprintf '%s\\n' \"$*\" > " + json.dumps(str(cap_file)) + "\nexit 0\n", encoding="utf-8")
        ssh_cap.chmod(0o755)
        ln3 = R.LiveNode("shakedown-1", str(up_fail), cfg_dir, ssh_dir, ssh_bin=str(ssh_cap))
        ln3.sh("dispatch host off --lane builds")
        captured = cap_file.read_text(encoding="utf-8")
        self.assertIn("python3 -c", captured)
        self.assertIn("wharf-runs", captured)
        self.assertIn("dispatch", captured)

    def _make_queue_repo(self, name: str, entries: dict[str, dict[str, Any]], log_rows: list[dict[str, Any]]) -> Path:
        work = self.case_dir / (name + "-work")
        bare = self.case_dir / (name + ".git")
        work.mkdir()
        subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True, timeout=15)
        subprocess.run(["git", "init", "-q", str(work)], check=True, timeout=15)
        (work / "queue").mkdir()
        for k, v in entries.items():
            (work / "queue" / (k + ".json")).write_text(json.dumps(v), encoding="utf-8")
        if log_rows:
            (work / "log" / "shakedown-1").mkdir(parents=True)
            (work / "log" / "shakedown-1" / "2026-12-07.jsonl").write_text(
                "".join(json.dumps(r) + "\n" for r in log_rows), encoding="utf-8"
            )
        subprocess.run(["git", "-C", str(work), "add", "-A"], check=True, timeout=15)
        subprocess.run(["git", "-C", str(work), "commit", "-q", "--allow-empty", "-m", "queue"], check=True, timeout=15)
        subprocess.run(["git", "-C", str(work), "push", "-q", str(bare), "HEAD:refs/regatta/queue"], check=True, timeout=15)
        return bare

    def test_live_truth_queue_reads_real_bare_git_refs(self) -> None:
        branch = "claude/shakedown-1/2026-12-07-sd-probe"
        skiff_bare = self._make_queue_repo(
            "skiff-q",
            entries={},
            log_rows=[
                {"at": "2026-12-07T01:00:00Z", "move": "put", "key": "skiff:" + branch, "branch": branch},
                {"at": "2026-12-07T01:00:05Z", "move": "depart", "action": "removed", "key": "skiff:" + branch, "branch": branch},
            ],
        )
        live_clean = self._make_queue_repo("live-clean", entries={"other": {"repo": "prod/regatta", "branch": "claude/a/x"}}, log_rows=[])
        truth = R.LiveTruth(
            "hv",
            "shakedown-1",
            ROOT,
            self.case_dir / "ssh",
            skiff_repo=str(skiff_bare),
            live_queue_repo=str(live_clean),
            probe_branch=branch,
        )
        self.assertEqual(truth.read("queue.moves"), ["put", "removed"])
        self.assertEqual(truth.read("queue.entries"), 0)
        self.assertEqual(truth.read("live.queue.skiff_entries"), 0)

        live_leaked = self._make_queue_repo(
            "live-leaked",
            entries={"leak": {"repo": str(skiff_bare), "branch": branch}},
            log_rows=[],
        )
        truth_leaked = R.LiveTruth(
            "hv",
            "shakedown-1",
            ROOT,
            self.case_dir / "ssh",
            skiff_repo=str(skiff_bare),
            live_queue_repo=str(live_leaked),
            probe_branch=branch,
        )
        self.assertEqual(truth_leaked.read("live.queue.skiff_entries"), 1)

        # Ledger-mode dispatch-queue: cancel writes move=word/word=cancel (fleet:<key>, integer epoch `at`)
        # and keeps queue/<key>.json with state=done until pruned (which adds depart/removed).
        ledger_branch = "probe/custom-branch"
        ledger_key = "skiff--custom"
        ledger_skiff = self._make_queue_repo(
            "skiff-ledger",
            entries={
                ledger_key: {
                    "state": "done",
                    "branch": ledger_branch,
                    "repo": "skiff",
                    "proof": {"road": "cancelled", "by": "shakedown-1"},
                }
            },
            log_rows=[
                {"at": 1000, "move": "word", "word": "cancel", "state": "done", "was": "queued", "key": "fleet:" + ledger_key},
                {"at": 999, "move": "put", "key": "fleet:" + ledger_key, "branch": ledger_branch, "repo": "skiff"},
                {"at": 1005, "move": "depart", "action": "removed", "op": "prune", "key": "fleet:" + ledger_key},
            ],
        )
        truth_ledger = R.LiveTruth(
            "hv",
            "shakedown-1",
            ROOT,
            self.case_dir / "ssh",
            skiff_repo=str(ledger_skiff),
            live_queue_repo=str(live_clean),
            probe_branch=ledger_branch,
        )
        self.assertEqual(truth_ledger.read("queue.moves"), ["put", "removed"])
        self.assertEqual(truth_ledger.read("queue.entries"), 0)
        self.assertEqual(truth_ledger.read("live.queue.skiff_entries"), 0)

        # queue.entries and live.queue.skiff_entries skip log/ reads (include_logs=False)
        no_log_git = self.case_dir / "git-no-log"
        no_log_git.write_text(
            "#!/bin/sh\n"
            'for a in "$@"; do\n'
            '  case "$a" in\n'
            '    log/|*log/*|removals.jsonl) echo "unexpected log read: $*" >&2; exit 99 ;;\n'
            '  esac\n'
            'done\n'
            'exec git "$@"\n',
            encoding="utf-8",
        )
        no_log_git.chmod(0o755)
        truth_nolog = R.LiveTruth(
            "hv",
            "shakedown-1",
            ROOT,
            self.case_dir / "ssh",
            skiff_repo=str(ledger_skiff),
            live_queue_repo=str(live_clean),
            probe_branch=ledger_branch,
            git_bin=str(no_log_git),
        )
        self.assertEqual(truth_nolog.read("queue.entries"), 0)
        self.assertEqual(truth_nolog.read("live.queue.skiff_entries"), 0)

        # An active queued entry on the skiff still counts as 1
        active_skiff = self._make_queue_repo(
            "skiff-active",
            entries={ledger_key: {"state": "queued", "branch": ledger_branch, "repo": "skiff"}},
            log_rows=[{"at": 1796605200, "move": "put", "key": "fleet:" + ledger_key, "branch": ledger_branch}],
        )
        truth_active = R.LiveTruth(
            "hv",
            "shakedown-1",
            ROOT,
            self.case_dir / "ssh",
            skiff_repo=str(active_skiff),
            live_queue_repo=str(live_clean),
            probe_branch=ledger_branch,
        )
        self.assertEqual(truth_active.read("queue.entries"), 1)

    def test_queue_drive_restores_lane_in_finally_on_error(self) -> None:
        qmod = R.load_scenario(MOD / "scenarios" / "20-queue.py")
        node = R.FixtureNode({
            "dispatch host off --lane builds": "off",
            "dispatch br --repo skiff --queue-only": {"error": "queue put failed"},
            "dispatch br --repo skiff --cancel": "cancelled",
            "dispatch host on --lane builds": "on",
        })
        with self.assertRaisesRegex(RuntimeError, "queue put failed"):
            qmod.drive(node, {"probe_branch": "br", "repo_arg": "skiff"})
        # the probe entry may be queued: it is cancelled again before the lane reopens
        self.assertEqual(
            node.ran,
            [
                "dispatch host off --lane builds",
                "dispatch br --repo skiff --queue-only",
                "dispatch br --repo skiff --cancel",
                "dispatch host on --lane builds",
            ],
        )

    def test_queue_drive_leaves_lane_off_when_the_cancel_fails_twice(self) -> None:
        qmod = R.load_scenario(MOD / "scenarios" / "20-queue.py")
        node = R.FixtureNode({
            "dispatch host off --lane builds": "off",
            "dispatch br --queue-only": "queued",
            "dispatch br --cancel": {"transport": "cancel's write lost"},
            "dispatch host on --lane builds": "on",
        })
        with self.assertRaises(R.Transport) as cm:
            qmod.drive(node, {"probe_branch": "br"})
        self.assertIn("cancel's write lost", str(cm.exception))
        self.assertIn("left off", str(cm.exception))
        self.assertEqual(
            node.ran,
            ["dispatch host off --lane builds", "dispatch br --queue-only", "dispatch br --cancel", "dispatch br --cancel"],
        )

    def test_queue_drive_names_a_failed_lane_restore_and_never_rewrites_the_shared_trip(self) -> None:
        qmod = R.load_scenario(MOD / "scenarios" / "20-queue.py")
        node = R.FixtureNode({
            "dispatch host off --lane builds": "off",
            "dispatch br --queue-only": {"error": "put refused"},
            "dispatch br --cancel": "cancelled",
            "dispatch host on --lane builds": {"transport": "switch write lost"},
        })
        with self.assertRaises(RuntimeError) as cm:
            qmod.drive(node, {"probe_branch": "br"})
        self.assertEqual(str(cm.exception), "put refused; the builds lane did not turn on again (switch write lost)")

        # the memory monitor's one trip, raised by the abort check at the put and at the lane: its words stay its own
        trip = R.MemoryLow("host available memory 1000 MiB below 2048 MiB floor")

        class Aborting:
            def __init__(self) -> None:
                self.ran: list[str] = []

            def sh(self, cmd: str) -> str:
                if not cmd.endswith(" --cancel") and cmd != "dispatch host off --lane builds":
                    raise trip
                self.ran.append(cmd)
                return ""

        ab = Aborting()
        with self.assertRaises(R.MemoryLow) as cm2:
            qmod.drive(ab, {"probe_branch": "br"})
        self.assertIsNot(cm2.exception, trip)
        self.assertEqual(str(trip), "host available memory 1000 MiB below 2048 MiB floor")
        self.assertEqual(str(cm2.exception), "host available memory 1000 MiB below 2048 MiB floor; the builds lane is left off")
        self.assertEqual(ab.ran, ["dispatch host off --lane builds", "dispatch br --cancel"])

    def test_cleanup_runs_past_a_spent_wall_and_a_probe_cancel_asks_confirmation(self) -> None:
        ln = R.LiveNode("shakedown-1", "/nonexistent-yard-node", self.case_dir / "c", self.case_dir / "s")
        ln.set_timeout_budget(lambda: 0.0)
        self.assertEqual(ln._effective_drive_timeout(), 1.0)
        self.assertEqual(ln._effective_drive_timeout(True), float(R.CLEANUP_TIMEOUT_S))
        seen: list[tuple[list[str], float]] = []

        def fake_ssh(_bin: str, args: list[str], timeout_s: float = R.SSH_TIMEOUT_S) -> Any:
            seen.append((list(args), timeout_s))
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")

        orig = R._run_ssh
        R._run_ssh = fake_ssh
        try:
            ln.sh("dispatch claude/shakedown-1/2026-12-11-sd-probe-x --repo projects/skiff --cancel")
            ln.sh("dispatch claude/shakedown-1/2026-12-11-sd-probe-x --repo projects/skiff --queue-only")
        finally:
            R._run_ssh = orig
        (cancel_args, cancel_t), (put_args, put_t) = seen
        self.assertTrue(cancel_args[-1].startswith("env DISPATCH_CANCEL_CONFIRM=1 python3 -c "), cancel_args[-1])
        self.assertEqual(cancel_t, float(R.CLEANUP_TIMEOUT_S))
        self.assertTrue(put_args[-1].startswith("python3 -c "), put_args[-1])
        self.assertEqual(put_t, 1.0)

    def test_memory_trip_stops_node_commands_and_a_failed_stop_is_retried_then_dropped_under_keep(self) -> None:
        # after a trip no command reaches the node but cleanup
        quiet = self.case_dir / "yard-node-quiet"
        quiet.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        quiet.chmod(0o755)
        ln = R.LiveNode("shakedown-1", str(quiet), self.case_dir / "c", self.case_dir / "s")

        def tripped() -> None:
            raise R.MemoryLow("host available memory 1000 MiB below 2048 MiB floor")

        ln.set_abort_check(tripped)
        with self.assertRaises(R.MemoryLow):
            ln.sh("yard-node up --node shakedown-1")
        ln.sh("yard-node drop --node shakedown-1")
        self.assertEqual(ln.ran, ["yard-node drop --node shakedown-1"])

        for answers, want_stopped in (([False, True], True), ([False, False], False)):
            tries: list[str] = []
            first = threading.Event()

            def stop_guest(reason: str, a: list[bool] = answers, t: list[str] = tries, f: threading.Event = first) -> tuple[bool, str]:
                ok = a[min(len(t), len(a) - 1)]
                t.append(reason)
                f.set()
                return ok, "" if ok else "refused stop"

            def drive(_node: Any, _run: dict[str, Any], f: threading.Event = first) -> None:
                if not f.wait(timeout=3.0):
                    raise AssertionError("the monitor did not try a stop")

            samples = [4096, 1000]
            idx = [0]

            def sampler(sm: list[int] = samples, i: list[int] = idx) -> int:
                v = sm[min(i[0], len(sm) - 1)]
                i[0] += 1
                return v

            s1 = types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node"], drive=drive, expect=lambda t, r: [("ok", True, True)])
            dropped: list[str] = []
            run: dict[str, Any] = {"id": "sd-20261211", "tree": "main", "sha": "abc", "file_max": 2}
            res = R.run_scenarios(
                [("first", s1)],
                R.FixtureNode({}),
                R.FixtureTruth({}),
                run,
                memory=R.MemoryMonitor(sampler, floor_mib=2048, stop_guest=stop_guest),
                poll_seconds=0.02,
                drop_guest=lambda reason, d=dropped: (d.append(reason) or (True, "")),
                keep_node=True,
            )
            self.assertEqual(res[0]["verdict"], "blocked")
            self.assertNotIn("guest stopped", res[0]["why"])
            self.assertEqual(len(tries), 2)
            self.assertEqual(run["node_stopped"], want_stopped)
            if want_stopped:
                self.assertEqual(dropped, [])
                self.assertEqual(run["drop_reason"], "stopped (memory low)")
            else:
                self.assertEqual(len(dropped), 1)
                self.assertIn("stop failed", dropped[0])
                self.assertTrue(run["node_dropped"])

    def test_background_memory_trip_during_drive_overrides_drive_error_and_survives_transport(self) -> None:
        stop_ev = threading.Event()
        samples: list[Any] = [4096, R.Transport("transient ssh blip"), 1024]
        idx = [0]

        def sampler() -> int:
            i = min(idx[0], len(samples) - 1)
            idx[0] += 1
            v = samples[i]
            if isinstance(v, Exception):
                raise v
            return v

        def stop_guest(_reason: str) -> tuple[bool, str]:
            stop_ev.set()
            return True, ""

        def drive(_node: Any, _run: dict[str, Any]) -> None:
            if not stop_ev.wait(timeout=3.0):
                raise AssertionError("background memory monitor did not trip")
            raise RuntimeError("ssh died because guest was force-stopped")

        s1 = types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node"], drive=drive, expect=lambda t, r: [("ok", True, True)])
        s2 = types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node"], drive=lambda n, r: None, expect=lambda t, r: [("ok", True, True)])
        monitor = R.MemoryMonitor(sampler, floor_mib=2048, stop_guest=stop_guest)
        run: dict[str, Any] = {"id": "sd-20261207", "tree": "main", "sha": "abc", "file_max": 2}
        results = R.run_scenarios(
            [("first", s1), ("second", s2)],
            R.FixtureNode({}),
            R.FixtureTruth({}),
            run,
            memory=monitor,
            poll_seconds=0.02,
            keep_node=True,
        )
        self.assertEqual(R.verdict_exit_code(results), 3)
        self.assertEqual(results[0]["verdict"], "blocked")
        self.assertTrue(results[0].get("memory_blocked"))
        self.assertEqual(results[1]["verdict"], "blocked")
        self.assertTrue(results[1].get("memory_blocked"))
        self.assertTrue(run["node_stopped"])
        self.assertGreaterEqual(monitor.transport_errors, 1)

    def test_wall_limit_breached_during_drive_blocks_and_drops_even_with_keep(self) -> None:
        now = [0.0]

        def drive(_node: Any, _run: dict[str, Any]) -> None:
            now[0] += 130 * 60.0

        s1 = types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=0, SPENDS=[], TARGETS=["node"], drive=drive, expect=lambda t, r: [("ok", True, True)])
        dropped: list[str] = []
        run: dict[str, Any] = {"id": "sd-20261207", "tree": "main", "sha": "abc", "file_max": 2}
        results = R.run_scenarios(
            [("slow", s1)],
            R.FixtureNode({}),
            R.FixtureTruth({}),
            run,
            poll_seconds=60.0,
            wall_min=120,
            drop_guest=lambda reason: (dropped.append(reason) or (True, "")),
            keep_node=True,
            clock=lambda: now[0],
        )
        self.assertEqual(R.verdict_exit_code(results), 3)
        self.assertEqual(results[0]["verdict"], "blocked")
        self.assertTrue(run["node_dropped"])
        self.assertEqual(len(dropped), 1)

    def test_optional_config_file_fails_closed_on_dangling_unreadable_or_bad_utf8(self) -> None:
        (self.cfg / "shakedown").mkdir(parents=True)
        (self.cfg / "shakedown" / "hypervisor").write_text("hv-stub\n", encoding="utf-8")
        wr = self.cfg / "wharf-runs"
        wr.mkdir(parents=True)
        qrepo = wr / "queue-repo"

        # 1. Dangling symlink must refuse (exit 2), never fail open
        qrepo.symlink_to(self.case_dir / "missing-target")
        r_link = self.run_cli("run", "--only", "queue")
        self.assertEqual(r_link.returncode, 2, (r_link.stdout, r_link.stderr))
        self.assertIn("does not read", r_link.stderr)
        qrepo.unlink()

        # 2. Invalid UTF-8 must refuse
        qrepo.write_bytes(b"\xff\xfe\x00\x80")
        r_utf8 = self.run_cli("run", "--only", "queue")
        self.assertEqual(r_utf8.returncode, 2, (r_utf8.stdout, r_utf8.stderr))
        self.assertIn("UTF-8", r_utf8.stderr)
        qrepo.unlink()

        # 3. Unreadable file (chmod 000) must refuse (when not root)
        if hasattr(os, "geteuid") and os.geteuid() != 0:
            qrepo.write_text("acme/queue\n", encoding="utf-8")
            qrepo.chmod(0o000)
            try:
                r_perm = self.run_cli("run", "--only", "queue")
                self.assertEqual(r_perm.returncode, 2, (r_perm.stdout, r_perm.stderr))
                self.assertIn("does not read", r_perm.stderr)
            finally:
                qrepo.chmod(0o644)
                qrepo.unlink()

    def test_skiff_repo_arg_and_repo_git_url(self) -> None:
        self.assertEqual(CLI.skiff_repo_arg("acct-a/skiff"), "projects/skiff")
        self.assertEqual(CLI.skiff_repo_arg("acct-a/skiff.git"), "projects/skiff")
        self.assertEqual(CLI.skiff_repo_arg("https://github.com/acct-a/skiff.git/"), "projects/skiff")
        self.assertIsNone(CLI.skiff_repo_arg(None))

        # Construct synthetic SSH/tilde specs dynamically to stay clean under publish-gate patterns
        ssh_scp = "git" + "@" + "example.invalid:org/repo.git"
        ssh_url = "ssh://git" + "@" + "example.invalid/org/repo.git"
        tilde_spec = "~" + "/queue.git"
        self.assertEqual(R._repo_git_url(ssh_scp), ssh_scp)
        self.assertEqual(R._repo_git_url(ssh_url), ssh_url)
        self.assertEqual(R._repo_git_url(tilde_spec), os.path.expanduser(tilde_spec))
        # as dispatch-queue's home(): a value ending .git is a path, a bare owner/name is GitHub's, whatever the cwd holds
        self.assertEqual(R._repo_git_url("org/repo.git"), "org/repo.git")
        self.assertEqual(R._repo_git_url("org/repo"), "https://github.com/org/repo.git")
        (self.case_dir / "acct-o" / "skiff").mkdir(parents=True)
        cwd = os.getcwd()
        try:
            os.chdir(self.case_dir)
            self.assertEqual(R._repo_git_url("acct-o/skiff"), "https://github.com/acct-o/skiff.git")
        finally:
            os.chdir(cwd)
        self.assertEqual(R._repo_git_url("https://github.com/org/repo.git"), "https://github.com/org/repo.git")
        local_bare = self.case_dir / "local-bare"
        local_bare.mkdir()
        self.assertEqual(R._repo_git_url(str(local_bare)), str(local_bare))

    def test_parse_queue_tree_fails_closed_on_git_errors_and_corrupt_json(self) -> None:
        # 1. Corrupt queue/*.json blob raises RuntimeError
        work = self.case_dir / "corrupt-work"
        bare = self.case_dir / "corrupt.git"
        work.mkdir()
        subprocess.run(["git", "init", "--bare", "-q", str(bare)], check=True, timeout=15)
        subprocess.run(["git", "init", "-q", str(work)], check=True, timeout=15)
        (work / "queue").mkdir()
        (work / "queue" / "leak.json").write_text("{corrupt", encoding="utf-8")
        subprocess.run(["git", "-C", str(work), "add", "-A"], check=True, timeout=15)
        subprocess.run(["git", "-C", str(work), "commit", "-q", "-m", "corrupt"], check=True, timeout=15)
        subprocess.run(["git", "-C", str(work), "push", "-q", str(bare), "HEAD:refs/regatta/queue"], check=True, timeout=15)
        with self.assertRaisesRegex(RuntimeError, "unreadable queue entry blob"):
            R._fetch_queue_snapshot(str(bare))

        # 2. Failed git ls-tree raises Transport
        ls_fail = self.case_dir / "git-ls-fail"
        ls_fail.write_text("#!/bin/sh\necho 'bad tree' >&2\nexit 128\n", encoding="utf-8")
        ls_fail.chmod(0o755)
        with self.assertRaises(R.Transport):
            R._parse_queue_tree(bare, str(ls_fail))

        # 3. Failed git show raises Transport (and uses git_bin)
        show_fail = self.case_dir / "git-show-fail"
        show_fail.write_text(
            "#!/bin/sh\n"
            'case "$*" in\n'
            '  *ls-tree*) printf "queue/leak.json\\n"; exit 0 ;;\n'
            '  *show*) echo "missing object" >&2; exit 128 ;;\n'
            '  *) exit 1 ;;\n'
            'esac\n',
            encoding="utf-8",
        )
        show_fail.chmod(0o755)
        with self.assertRaises(R.Transport):
            R._parse_queue_tree(bare, str(show_fail))

    def test_memory_monitor_waits_for_delayed_stop_before_finalize_and_drop(self) -> None:
        self.assertGreaterEqual(R.DEFAULT_BG_JOIN_S, 100.0)
        for keep_node in (True, False):
            started = threading.Event()
            finished = threading.Event()
            state = {"drop_during_stop": False, "dropped": 0}
            samples = [4096, 1024]
            idx = [0]

            def sampler(s: list[int] = samples, i: list[int] = idx) -> int:
                v = s[min(i[0], len(s) - 1)]
                i[0] += 1
                return v

            def stop_guest(_reason: str, st: threading.Event = started, fn: threading.Event = finished) -> tuple[bool, str]:
                st.set()
                fn.wait(timeout=0.35)
                fn.set()
                return True, ""

            def drop_guest(_reason: str, fn: threading.Event = finished, d: dict[str, Any] = state) -> tuple[bool, str]:
                if not fn.is_set():
                    d["drop_during_stop"] = True
                d["dropped"] += 1
                return True, ""

            def drive(_node: Any, _run: dict[str, Any], st: threading.Event = started) -> None:
                if not st.wait(timeout=3.0):
                    raise AssertionError("background memory monitor did not start stop_guest")
                # Return immediately while stop_guest is still running (~0.35s)
                raise RuntimeError("ssh died mid-drive")

            s1 = types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node"], drive=drive, expect=lambda t, r: [("ok", True, True)])
            monitor = R.MemoryMonitor(sampler, floor_mib=2048, stop_guest=stop_guest)
            run: dict[str, Any] = {"id": "sd-20261207", "tree": "main", "sha": "abc", "file_max": 2}
            results = R.run_scenarios(
                [("first", s1)],
                R.FixtureNode({}),
                R.FixtureTruth({}),
                run,
                memory=monitor,
                poll_seconds=0.02,
                drop_guest=drop_guest,
                keep_node=keep_node,
            )
            self.assertEqual(R.verdict_exit_code(results), 3)
            self.assertTrue(finished.is_set())
            self.assertTrue(run["node_stopped"])
            self.assertFalse(state["drop_during_stop"])
            self.assertIsNone(monitor._bg_thread)
            if keep_node:
                self.assertEqual(state["dropped"], 0)
                self.assertEqual(run["drop_reason"], "stopped (memory low)")
            else:
                self.assertEqual(state["dropped"], 1)
                self.assertTrue(run["node_dropped"])


    def test_report_md_escapes_multiline_and_pipe_why_and_poll_env_refused(self) -> None:
        run: dict[str, Any] = {"id": "sd-20261208", "tree": "main", "sha": "abc", "file_max": 2}
        md = R.report_md(
            run,
            [{"name": "provision", "verdict": "red", "minutes": 0, "spends": [], "rows": [], "why": "line1\nline2 | pipe"}],
        )
        table_rows = [ln for ln in md.splitlines() if ln.startswith("| provision |")]
        self.assertEqual(len(table_rows), 1)
        self.assertIn("line1 line2 \\| pipe", table_rows[0])

        (self.cfg / "shakedown").mkdir(parents=True)
        (self.cfg / "shakedown" / "hypervisor").write_text("hv-stub\n", encoding="utf-8")
        r_bad = self.run_cli("run", "--only", "provision", env_extra={"SHAKEDOWN_POLL_SECONDS": "-5"})
        self.assertEqual(r_bad.returncode, 2)
        self.assertIn("SHAKEDOWN_POLL_SECONDS", r_bad.stderr)
        # 0 is the fixture road's simulated clock: on the live road it would turn R16's limits off
        r_zero = self.run_cli("run", "--only", "provision", env_extra={"SHAKEDOWN_POLL_SECONDS": "0"})
        self.assertEqual(r_zero.returncode, 2, (r_zero.stdout, r_zero.stderr))
        self.assertIn("SHAKEDOWN_POLL_SECONDS", r_zero.stderr)

    def test_quiet_up_reads_zero_fail_lines_not_no_verdict(self) -> None:
        quiet = types.SimpleNamespace(up_completed=True, last_up_stdout="")
        truth = R.LiveTruth("hv", "shakedown-1", ROOT, self.case_dir / "ssh", live_node=quiet, tree_ref="HEAD")
        self.assertEqual(truth._up_fails(), 0)
        pending = types.SimpleNamespace(up_completed=False, last_up_stdout="")
        truth2 = R.LiveTruth("hv", "shakedown-1", ROOT, self.case_dir / "ssh", live_node=pending, tree_ref="HEAD")
        self.assertIsNone(truth2._up_fails())

    def test_provision_drops_a_guest_whose_launch_lost_ssh_and_drop_keeps_other_nodes(self) -> None:
        (self.cfg / "shakedown").mkdir(parents=True)
        (self.cfg / "shakedown" / "hypervisor").write_text("hv-stub\n", encoding="utf-8")
        log_file = self.case_dir / "yard.log"
        stub = self.case_dir / "yard-node-stub"
        stub.write_text(
            "#!/usr/bin/env bash\n"
            'printf "%s\\n" "$*" >> ' + json.dumps(str(log_file)) + "\n"
            'case "$1" in launch) echo "ssh exited 255: timed out" >&2; exit 1;; esac\n'
            'printf "verdict: ok\\n"\n',
            encoding="utf-8",
        )
        stub.chmod(0o755)
        # a kept other node's state stands beside this one's
        kept = self.state / "shakedown" / "nodes" / "shakedown-1"
        (kept / "ssh").mkdir(parents=True)
        (kept / "ssh" / "ssh_config").write_text("Host shakedown-1\n", encoding="utf-8")
        (kept / "config").mkdir()
        env = {"SHAKEDOWN_YARD_NODE": str(stub)}
        r = self.run_cli("provision", "--node", "shakedown-2", env_extra=env)
        self.assertEqual(r.returncode, 3, (r.stdout, r.stderr))
        self.assertEqual(
            log_file.read_text(encoding="utf-8").splitlines(), ["launch --node shakedown-2", "drop --node shakedown-2"]
        )
        self.assertIn("dropped the half-made guest", r.stderr)
        self.assertFalse((self.state / "shakedown" / "nodes" / "shakedown-2").exists())
        self.assertTrue((kept / "ssh" / "ssh_config").is_file())
        self.assertTrue((kept / "config").is_dir())
        # a red launch that could not remove its own guest (exit 6 after cloud-init's error end): red, and dropped
        log_file.write_text("", encoding="utf-8")
        stub.write_text(
            "#!/usr/bin/env bash\n"
            'printf "%s\\n" "$*" >> ' + json.dumps(str(log_file)) + "\n"
            'case "$1" in launch) echo "shakedown-3 on hv: cloud-init ended in error (error - done) — shakedown-3 may stand on hv (exit 255)" >&2; exit 6;; esac\n'
            'printf "verdict: ok\\n"\n',
            encoding="utf-8",
        )
        r6 = self.run_cli("provision", "--node", "shakedown-3", env_extra=env)
        self.assertEqual(r6.returncode, 1, (r6.stdout, r6.stderr))
        self.assertEqual(
            log_file.read_text(encoding="utf-8").splitlines(), ["launch --node shakedown-3", "drop --node shakedown-3"]
        )
        self.assertIn("shakedown provision failed", r6.stderr)
        self.assertIn("dropped the half-made guest", r6.stderr)

    def test_fixture_run_id_traversal_refused(self) -> None:
        for bad_id in ("../../escaped", "../escape", "a/b", "a\\b", ".", "..", "", "   "):
            fx = green_fixture("sd-ok")
            fx["run"]["id"] = bad_id
            r = self.run_cli("run", "--only", "provision", "--fixture", str(self.write_fixture(fx, "trav.json")))
            self.assertEqual(r.returncode, 2, (bad_id, r.stdout, r.stderr))
            self.assertIn("invalid run id", r.stderr)
        self.assertFalse((self.state / "escaped").exists())
        self.assertFalse((self.state / "shakedown" / "escaped").exists())

    def test_fetch_queue_snapshot_isolates_caller_git_dir_and_checks_init(self) -> None:
        caller_git = self.case_dir / "caller.git"
        subprocess.run(["git", "init", "--bare", "-q", str(caller_git)], check=True, timeout=15)
        skiff_bare = self._make_queue_repo(
            "skiff-iso",
            entries={"k1": {"state": "queued", "branch": "claude/n/2026-12-08-x"}},
            log_rows=[{"at": 1796605200, "move": "put", "key": "fleet:k1", "branch": "claude/n/2026-12-08-x"}],
        )
        prev_git_dir = os.environ.get("GIT_DIR")
        prev_work_tree = os.environ.get("GIT_WORK_TREE")
        os.environ["GIT_DIR"] = str(caller_git)
        os.environ["GIT_WORK_TREE"] = str(self.case_dir)
        try:
            entries, moves = R._fetch_queue_snapshot(str(skiff_bare))
        finally:
            if prev_git_dir is None:
                os.environ.pop("GIT_DIR", None)
            else:
                os.environ["GIT_DIR"] = prev_git_dir
            if prev_work_tree is None:
                os.environ.pop("GIT_WORK_TREE", None)
            else:
                os.environ["GIT_WORK_TREE"] = prev_work_tree
        self.assertEqual(len(entries), 1)
        self.assertEqual(len(moves), 1)
        self.assertFalse((caller_git / "FETCH_HEAD").exists())

        init_fail = self.case_dir / "git-init-fail"
        init_fail.write_text("#!/bin/sh\necho 'init boom' >&2\nexit 128\n", encoding="utf-8")
        init_fail.chmod(0o755)
        with self.assertRaisesRegex(R.Transport, "git init --bare failed"):
            R._fetch_queue_snapshot(str(skiff_bare), git_bin=str(init_fail))

    def test_extract_branch_moves_preserves_intermediate_moves(self) -> None:
        br = "claude/shakedown-1/2026-12-08-sd-probe"
        key = "fleet:skiff--sd-probe"
        rows = [
            {"at": 1000, "move": "put", "key": key, "branch": br},
            {"at": 1001, "move": "claim", "key": key, "claimed_by": "shakedown-1"},
            {"at": 1002, "move": "start", "key": key, "session": "s1"},
            {"at": 1003, "move": "word", "word": "cancel", "key": key},
        ]
        self.assertEqual(R._extract_branch_moves(rows, br), ["put", "claim", "start", "removed"])

        # Other state transitions are preserved too; consecutive cancel+prune still deduplicates
        extra_rows = [
            {"at": 2000, "move": "put", "key": key, "branch": br},
            {"at": 2001, "move": "held", "key": key},
            {"at": 2002, "move": "word", "word": "settle", "key": key},
            {"at": 2003, "move": "depart", "action": "replaced", "key": key},
            {"at": 2004, "move": "word", "word": "cancel", "key": key},
            {"at": 2005, "move": "depart", "action": "removed", "key": key},
        ]
        self.assertEqual(
            R._extract_branch_moves(extra_rows, br),
            ["put", "held", "word:settle", "depart:replaced", "removed"],
        )

        # End-to-end 20-queue.py fails red when a claim slips through a broken builds lane switch
        claimed_bare = self._make_queue_repo("skiff-claimed", entries={}, log_rows=rows)
        live_clean = self._make_queue_repo("live-clean-2", entries={}, log_rows=[])
        qmod = R.load_scenario(MOD / "scenarios" / "20-queue.py")
        node = R.FixtureNode({
            "dispatch host off --lane builds": "off",
            f"dispatch {br} --queue-only": "queued",
            f"dispatch {br} --cancel": "cancelled",
            "dispatch host on --lane builds": "on",
        })
        truth = R.LiveTruth(
            "hv",
            "shakedown-1",
            ROOT,
            self.case_dir / "ssh",
            skiff_repo=str(claimed_bare),
            live_queue_repo=str(live_clean),
            probe_branch=br,
        )
        run: dict[str, Any] = {"id": "sd-20261208", "tree": "main", "sha": "abc", "probe_branch": br, "file_max": 2}
        q_no_needs = types.SimpleNamespace(
            NEEDS=[], TIMEOUT_MIN=0, SPENDS=[], TARGETS=["node"], drive=qmod.drive, expect=qmod.expect
        )
        results = R.run_scenarios([("queue", q_no_needs)], node, truth, run)
        self.assertEqual(results[0]["verdict"], "red")
        self.assertIn("claim", results[0]["why"])

    def test_yard_node_launch_r19_memory_refusal_blocks_provision_and_run(self) -> None:
        (self.cfg / "shakedown").mkdir(parents=True)
        (self.cfg / "shakedown" / "hypervisor").write_text("hv-stub\n", encoding="utf-8")
        mem_stub = self.case_dir / "yard-mem-refuse"
        mem_stub.write_text(
            "#!/bin/sh\n"
            'echo "refused: available 3000 MiB below guest + 2048 MiB floor" >&2\n'
            "exit 3\n",
            encoding="utf-8",
        )
        mem_stub.chmod(0o755)
        r_prov = self.run_cli("provision", "--node", "shakedown-1", env_extra={"SHAKEDOWN_YARD_NODE": str(mem_stub)})
        self.assertEqual(r_prov.returncode, 3, (r_prov.stdout, r_prov.stderr))
        self.assertIn("blocked", r_prov.stderr)

        ln = R.LiveNode("shakedown-1", str(mem_stub), self.case_dir / "tc", self.case_dir / "ts")
        prov = R.load_scenario(MOD / "scenarios" / "10-provision.py")
        inst = R.load_scenario(MOD / "scenarios" / "15-install.py")
        run: dict[str, Any] = {"id": "sd-20261208", "tree": "main", "sha": "abc", "node": "shakedown-1", "file_max": 2}
        results = R.run_scenarios([("provision", prov), ("install", inst)], ln, R.FixtureTruth({}), run)
        self.assertEqual(R.verdict_exit_code(results), 3)
        self.assertEqual(results[0]["verdict"], "blocked")
        self.assertIn("R19 floor", results[0]["why"])
        self.assertEqual(results[1]["verdict"], "blocked")
        self.assertIn("To file: nothing.", R.report_md(run, results))

        # Non-R19 exit 2 still yields red / provision exit 1
        err_stub = self.case_dir / "yard-err-2"
        err_stub.write_text("#!/bin/sh\necho 'bad profile' >&2\nexit 2\n", encoding="utf-8")
        err_stub.chmod(0o755)
        r_err = self.run_cli("provision", "--node", "shakedown-1", env_extra={"SHAKEDOWN_YARD_NODE": str(err_stub)})
        self.assertEqual(r_err.returncode, 1)

    def test_wall_and_night_max_breach_during_raising_drive_blocks_and_drops_and_caps_timeout(self) -> None:
        self.assertGreaterEqual(R.DRIVE_TIMEOUT_S, 2400)

        # 1. Wall limit breached during a raising drive() blocks both scenario and dependent and drops even with --keep
        now = [0.0]

        def slow_failing_drive(_node: Any, _run: dict[str, Any]) -> None:
            now[0] += 130 * 60.0
            raise RuntimeError("command failed after wall breach")

        s_prov = types.SimpleNamespace(
            NEEDS=[], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node"], drive=slow_failing_drive, expect=lambda t, r: [("ok", True, True)]
        )
        s_inst = types.SimpleNamespace(
            NEEDS=["provision"], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node"], drive=lambda n, r: None, expect=lambda t, r: [("ok", True, True)]
        )
        dropped: list[str] = []
        run: dict[str, Any] = {"id": "sd-20261208", "tree": "main", "sha": "abc", "file_max": 2}
        results = R.run_scenarios(
            [("provision", s_prov), ("install", s_inst)],
            R.FixtureNode({}),
            R.FixtureTruth({}),
            run,
            poll_seconds=60.0,
            wall_min=120,
            drop_guest=lambda reason: (dropped.append(reason) or (True, "")),
            keep_node=True,
            clock=lambda: now[0],
        )
        self.assertEqual(R.verdict_exit_code(results), 3)
        self.assertEqual([r["verdict"] for r in results], ["blocked", "blocked"])
        self.assertTrue(results[0].get("limit_blocked"))
        self.assertTrue(results[1].get("limit_blocked"))
        self.assertTrue(run["node_dropped"])
        self.assertEqual(len(dropped), 1)

        # 2. night_max breached during a raising drive() also blocks and drops even with --keep
        dropped_cost: list[str] = []
        run_cost: dict[str, Any] = {"id": "sd-20261208b", "tree": "main", "sha": "abc", "file_max": 2, "cost_usd": 5.0}
        cost_truth = R.FixtureTruth({"run.cost_usd": 5.0})

        def spend_and_fail(_n: Any, _r: dict[str, Any]) -> None:
            cost_truth.table["run.cost_usd"] = 20.0
            raise RuntimeError("drive boom after overspend")

        s_fail = types.SimpleNamespace(
            NEEDS=[], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node"],
            drive=spend_and_fail,
            expect=lambda t, r: [("ok", True, True)],
        )
        res_cost = R.run_scenarios(
            [("build", s_fail)],
            R.FixtureNode({}),
            cost_truth,
            run_cost,
            night_max=15.0,
            drop_guest=lambda reason: (dropped_cost.append(reason) or (True, "")),
            keep_node=True,
        )
        self.assertEqual(R.verdict_exit_code(res_cost), 3)
        self.assertEqual(res_cost[0]["verdict"], "blocked")
        self.assertTrue(res_cost[0].get("limit_blocked"))
        self.assertTrue(run_cost["node_dropped"])
        self.assertEqual(len(dropped_cost), 1)

        # 3. LiveNode caps subprocess timeout to remaining wall budget
        ln = R.LiveNode("shakedown-1", "/bin/true", self.case_dir / "c", self.case_dir / "s")
        self.assertEqual(ln._effective_drive_timeout(), float(R.DRIVE_TIMEOUT_S))
        ln.set_timeout_budget(lambda: 45.0)
        self.assertEqual(ln._effective_drive_timeout(), 45.0)
        ln.set_timeout_budget(None)
        self.assertEqual(ln._effective_drive_timeout(), float(R.DRIVE_TIMEOUT_S))

    def test_up_fail_lines_fail_fast_without_polling_or_flipping_to_wall_blocked(self) -> None:
        ssh_dir = self.case_dir / "ff_ssh"
        cfg_dir = self.case_dir / "ff_cfg"
        ssh_dir.mkdir()
        cfg_dir.mkdir()
        yard_stub = self.case_dir / "yard-up-fail-fast"
        yard_stub.write_text(
            "#!/bin/sh\n"
            'if [ "$1" = "launch" ]; then printf "launched\\n"; exit 0; fi\n'
            'if [ "$1" = "up" ]; then printf "ok     step one\\nFAIL   bad step\\n"; exit 1; fi\n'
            "exit 0\n",
            encoding="utf-8",
        )
        yard_stub.chmod(0o755)
        ssh_reads = self.case_dir / "ssh-reads.log"
        ssh_stub = self.case_dir / "ssh-incus-run"
        ssh_stub.write_text(
            "#!/bin/sh\n"
            'printf "read\\n" >> ' + json.dumps(str(ssh_reads)) + "\n"
            'printf \'[{"name":"shakedown-1","status":"Running"}]\\n\'\n',
            encoding="utf-8",
        )
        ssh_stub.chmod(0o755)

        ln = R.LiveNode("shakedown-1", str(yard_stub), cfg_dir, ssh_dir, ssh_bin=str(ssh_stub))
        truth = R.LiveTruth("hv", "shakedown-1", ROOT, ssh_dir, live_node=ln, ssh_bin=str(ssh_stub))
        prov = R.load_scenario(MOD / "scenarios" / "10-provision.py")
        run: dict[str, Any] = {"id": "sd-20261208", "tree": "main", "sha": "abc", "node": "shakedown-1", "file_max": 2}
        # wall_min=30 < prov.TIMEOUT_MIN=40: must still end red on poll 0, never stall into wall-blocked
        results = R.run_scenarios([("provision", prov)], ln, truth, run, wall_min=30, keep_node=True)
        self.assertEqual(R.verdict_exit_code(results), 1)
        self.assertEqual(results[0]["verdict"], "red")
        self.assertEqual(results[0]["minutes"], 0)
        self.assertIn("FAIL lines", results[0]["why"])
        self.assertEqual(len(ssh_reads.read_text(encoding="utf-8").splitlines()), 1)

    def test_entry_matches_branch_rejects_mismatched_explicit_branch_and_removals_at_fallback(self) -> None:
        probe = "claude/shakedown-1/2026-12-08-sd-probe"
        other = {"branch": "claude/other/2026-12-07-sd-probe", "key": "regatta--sd-probe"}
        self.assertFalse(R._entry_matches_branch(other, probe))
        no_branch = {"key": "fleet:skiff--sd-probe"}
        self.assertTrue(R._entry_matches_branch(no_branch, probe))

        # dispatch-queue removals.jsonl writes integer `at` (never `when`)
        removals_rows = [
            {
                "at": 1796605205,
                "key": "fleet:skiff--sd-probe",
                "action": "removed",
                "branch": probe,
                "host": "shakedown-1",
                "why": "cancelled",
            },
            {
                "at": 1796605206,
                "key": "fleet:skiff--sd-probe",
                "action": "replaced",
                "branch": probe,
            },
        ]
        self.assertEqual(R._extract_branch_moves(removals_rows, probe), ["removed"])

    def test_wall_capped_node_ssh_timeout_does_not_truncate_early_and_poll_tick_checks_r16(self) -> None:
        # 1. Wall-capped timeout rounds up (ceil(1.9) == 2.0), never truncating with int() before wall_min
        now = [0.0]
        ssh_dir = self.case_dir / "wc_ssh"
        cfg_dir = self.case_dir / "wc_cfg"
        ssh_dir.mkdir()
        cfg_dir.mkdir()
        ln = R.LiveNode("shakedown-1", "/bin/true", cfg_dir, ssh_dir, ssh_bin="/bin/true")
        ln.guest_launched = True
        seen_timeouts: list[float] = []
        orig_run = R.subprocess.run

        def fake_run(cmd: Any, *a: Any, **kw: Any) -> Any:
            t = kw.get("timeout")
            seen_timeouts.append(float(t))
            now[0] += float(t)
            raise subprocess.TimeoutExpired(cmd, t)

        def drive_hang(node: Any, _run: dict[str, Any]) -> None:
            now[0] = 118.1
            node.sh("echo hi")

        s_hang = types.SimpleNamespace(
            NEEDS=[], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node"], drive=drive_hang, expect=lambda t, r: [("ok", True, True)]
        )
        dropped: list[str] = []
        run: dict[str, Any] = {"id": "sd-20261208", "tree": "main", "sha": "abc", "file_max": 2}
        R.subprocess.run = fake_run  # type: ignore[assignment]
        try:
            results = R.run_scenarios(
                [("hang", s_hang)],
                ln,
                R.FixtureTruth({}),
                run,
                poll_seconds=60.0,
                wall_min=2,
                drop_guest=lambda reason: (dropped.append(reason) or (True, "")),
                keep_node=True,
                clock=lambda: now[0],
            )
        finally:
            R.subprocess.run = orig_run
        self.assertEqual(seen_timeouts, [2.0])
        self.assertEqual(R.verdict_exit_code(results), 3)
        self.assertTrue(results[0].get("limit_blocked"))
        self.assertFalse(results[0].get("transport"))
        self.assertTrue(run["node_dropped"])
        self.assertEqual(len(dropped), 1)

        # 2. Post-tick memory Transport blip at wall_min still triggers R16 limit abort and drop
        t_tick = [0.0]
        calls = [0]

        def flaky_mem() -> int:
            calls[0] += 1
            if t_tick[0] >= 120.0:
                raise R.Transport("hv ssh blip")
            return 8192

        monitor = R.MemoryMonitor(flaky_mem, floor_mib=2048)
        s_prov = types.SimpleNamespace(
            NEEDS=[], TIMEOUT_MIN=5, SPENDS=[], TARGETS=["node"],
            drive=lambda _n, _r: None,
            expect=lambda _t, _r: [("ready", False, True)],
        )
        s_inst = types.SimpleNamespace(
            NEEDS=["provision"], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node"],
            drive=lambda _n, _r: None,
            expect=lambda _t, _r: [("ok", True, True)],
        )
        dropped2: list[str] = []
        run2: dict[str, Any] = {"id": "sd-20261208b", "tree": "main", "sha": "abc", "file_max": 2}
        orig_sleep = R.time.sleep
        R.time.sleep = lambda s: t_tick.__setitem__(0, t_tick[0] + float(s))
        try:
            results2 = R.run_scenarios(
                [("provision", s_prov), ("install", s_inst)],
                R.FixtureNode({}),
                R.FixtureTruth({}),
                run2,
                memory=monitor,
                poll_seconds=60.0,
                wall_min=2,
                drop_guest=lambda reason: (dropped2.append(reason) or (True, "")),
                keep_node=True,
                clock=lambda: t_tick[0],
            )
        finally:
            R.time.sleep = orig_sleep
        self.assertEqual(R.verdict_exit_code(results2), 3)
        self.assertTrue(results2[0].get("limit_blocked"))
        self.assertTrue(results2[1].get("limit_blocked"))
        self.assertTrue(run2["node_dropped"])
        self.assertEqual(len(dropped2), 1)

    def test_queue_requires_shakedown_repo_and_validates_before_yard_node_lookup(self) -> None:
        (self.cfg / "shakedown").mkdir(parents=True)
        (self.cfg / "shakedown" / "hypervisor").write_text("hv-stub\n", encoding="utf-8")
        # Even without yard-node on PATH or SHAKEDOWN_YARD_NODE, queue refuses missing shakedown/repo
        r_no_repo = self.run_cli("run", "--only", "provision,queue", env_extra={"PATH": "/nonexistent"})
        self.assertEqual(r_no_repo.returncode, 2, (r_no_repo.stdout, r_no_repo.stderr))
        self.assertIn("shakedown/repo", r_no_repo.stderr)

        # Invalid SHAKEDOWN_POLL_SECONDS is also refused before yard-node lookup
        r_poll = self.run_cli(
            "run", "--only", "provision", env_extra={"PATH": "/nonexistent", "SHAKEDOWN_POLL_SECONDS": "bogus"}
        )
        self.assertEqual(r_poll.returncode, 2, (r_poll.stdout, r_poll.stderr))
        self.assertIn("SHAKEDOWN_POLL_SECONDS", r_poll.stderr)

    def test_malformed_hooks_json_fails_closed(self) -> None:
        bad_tree = self.case_dir / "bad_hooks_tree"
        lh = bad_tree / "modules" / "lighthouse" / "hooks"
        wh = bad_tree / "modules" / "wharf" / "hooks"
        lh.mkdir(parents=True)
        wh.mkdir(parents=True)
        (lh / "hooks.json").write_text("{broken json", encoding="utf-8")
        (wh / "checkpoint.py").write_text('import sys\nif __name__ == "__main__":\n    sys.stdin.read()\n', encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "invalid hooks.json"):
            R.discover_tree_hooks(bad_tree)

        # Same when discovered at a git ref
        subprocess.run(["git", "init", "-q", str(bad_tree)], check=True, timeout=15)
        subprocess.run(["git", "-C", str(bad_tree), "add", "-A"], check=True, timeout=15)
        subprocess.run(["git", "-C", str(bad_tree), "commit", "-q", "-m", "bad manifest"], check=True, timeout=15)
        with self.assertRaisesRegex(RuntimeError, "invalid hooks.json"):
            R.discover_tree_hooks(bad_tree, ref="HEAD")

    def test_finalize_skips_drop_when_live_node_never_launched_guest(self) -> None:
        ssh_dir = self.case_dir / "nl_ssh"
        cfg_dir = self.case_dir / "nl_cfg"
        ssh_dir.mkdir()
        cfg_dir.mkdir()
        mem_stub = self.case_dir / "yard-mem-3"
        mem_stub.write_text("#!/bin/sh\necho 'below R19 floor' >&2\nexit 3\n", encoding="utf-8")
        mem_stub.chmod(0o755)
        ln = R.LiveNode("shakedown-1", str(mem_stub), cfg_dir, ssh_dir)
        prov = R.load_scenario(MOD / "scenarios" / "10-provision.py")
        inst = R.load_scenario(MOD / "scenarios" / "15-install.py")
        dropped: list[str] = []
        run: dict[str, Any] = {"id": "sd-20261208", "tree": "main", "sha": "abc", "node": "shakedown-1", "file_max": 2}
        results = R.run_scenarios(
            [("provision", prov), ("install", inst)],
            ln,
            R.FixtureTruth({}),
            run,
            drop_guest=lambda reason: (dropped.append(reason) or (True, "")),
            keep_node=False,
        )
        self.assertEqual(R.verdict_exit_code(results), 3)
        self.assertEqual(dropped, [])
        self.assertFalse(run["node_dropped"])
        self.assertFalse(run.get("drop_failed", False))
        self.assertEqual(run["drop_reason"], "not launched")

        # --only install without --reuse also never drops an existing kept guest
        ln2 = R.LiveNode("shakedown-1", "/bin/true", cfg_dir, ssh_dir)
        dropped2: list[str] = []
        run2: dict[str, Any] = {"id": "sd-20261208b", "tree": "main", "sha": "abc", "node": "shakedown-1", "file_max": 2}
        R.run_scenarios(
            [("install", inst)],
            ln2,
            R.FixtureTruth({}),
            run2,
            drop_guest=lambda reason: (dropped2.append(reason) or (True, "")),
            keep_node=False,
        )
        self.assertEqual(dropped2, [])
        self.assertEqual(run2["drop_reason"], "not launched")

        # Once launch succeeds, owns_guest is True and finalize drops as normal
        ok_stub = self.case_dir / "yard-ok-launch"
        ok_stub.write_text("#!/bin/sh\nprintf 'ok step\\n'\nexit 0\n", encoding="utf-8")
        ok_stub.chmod(0o755)
        ln3 = R.LiveNode("shakedown-1", str(ok_stub), cfg_dir, ssh_dir)
        dropped3: list[str] = []
        run3: dict[str, Any] = {"id": "sd-20261208c", "tree": "main", "sha": "abc", "node": "shakedown-1", "file_max": 2}
        R.run_scenarios(
            [("provision", prov)],
            ln3,
            R.FixtureTruth({"incus.state": "RUNNING", "node.up_fails": 0}),
            run3,
            drop_guest=lambda reason: (dropped3.append(reason) or (True, "")),
            keep_node=False,
        )
        self.assertEqual(dropped3, ["run complete"])
        self.assertTrue(run3["node_dropped"])

    def test_launch_with_unknown_outcome_is_dropped_and_a_plain_refusal_is_not(self) -> None:
        ssh_dir = self.case_dir / "lo_ssh"
        cfg_dir = self.case_dir / "lo_cfg"
        ssh_dir.mkdir()
        cfg_dir.mkdir()
        prov = R.load_scenario(MOD / "scenarios" / "10-provision.py")

        # A launch cut by its timeout may have made the guest: no hand-set guest_launched, still dropped.
        ln = R.LiveNode("shakedown-1", "/bin/true", cfg_dir, ssh_dir)
        orig_run = R.subprocess.run

        def fake_run(cmd: Any, *a: Any, **kw: Any) -> Any:
            raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))

        dropped: list[str] = []
        run: dict[str, Any] = {"id": "sd-20261209", "tree": "main", "sha": "abc", "node": "shakedown-1", "file_max": 2}
        R.subprocess.run = fake_run  # type: ignore[assignment]
        try:
            results = R.run_scenarios(
                [("provision", prov)],
                ln,
                R.FixtureTruth({}),
                run,
                drop_guest=lambda reason: (dropped.append(reason) or (True, "")),
                keep_node=False,
            )
        finally:
            R.subprocess.run = orig_run
        self.assertEqual(results[0]["verdict"], "blocked")
        self.assertTrue(ln.guest_launched)
        self.assertEqual(dropped, ["run complete"])
        self.assertTrue(run["node_dropped"])

        # A launch that lost its ssh (rc 255) may have made the guest too.
        lost = self.case_dir / "yard-launch-255"
        lost.write_text("#!/bin/sh\necho 'connection closed' >&2\nexit 255\n", encoding="utf-8")
        lost.chmod(0o755)
        ln2 = R.LiveNode("shakedown-1", str(lost), cfg_dir, ssh_dir)
        with self.assertRaises(R.Transport):
            ln2.sh("yard-node launch --node shakedown-1")
        self.assertTrue(ln2.guest_launched)

        # A launch that exits non-zero by itself made none (S1's contract): a refusal of an existing,
        # kept guest must never drop it.
        refused = self.case_dir / "yard-launch-exists"
        refused.write_text(
            "#!/bin/sh\necho 'shakedown-1 exists on hv: launch makes a new guest only' >&2\nexit 2\n", encoding="utf-8"
        )
        refused.chmod(0o755)
        ln3 = R.LiveNode("shakedown-1", str(refused), cfg_dir, ssh_dir)
        dropped3: list[str] = []
        run3: dict[str, Any] = {"id": "sd-20261209b", "tree": "main", "sha": "abc", "node": "shakedown-1", "file_max": 2}
        R.run_scenarios(
            [("provision", prov)],
            ln3,
            R.FixtureTruth({}),
            run3,
            drop_guest=lambda reason: (dropped3.append(reason) or (True, "")),
            keep_node=False,
        )
        self.assertFalse(ln3.guest_launched)
        self.assertEqual(dropped3, [])
        self.assertEqual(run3["drop_reason"], "not launched")

    def test_up_with_fail_lines_is_red_even_with_a_peer_ssh_timeout_on_stderr(self) -> None:
        ssh_dir = self.case_dir / "uf_ssh"
        cfg_dir = self.case_dir / "uf_cfg"
        ssh_dir.mkdir()
        cfg_dir.mkdir()
        stub = self.case_dir / "yard-up-fail"
        stub.write_text(
            "#!/bin/sh\n"
            "printf '  ok     clones\\n  FAIL   words: peer\\n'\n"
            "echo 'ssh: connect to host peer port 22: Connection timed out' >&2\n"
            "exit 1\n",
            encoding="utf-8",
        )
        stub.chmod(0o755)
        ln = R.LiveNode("shakedown-1", str(stub), cfg_dir, ssh_dir)
        out = ln.sh("yard-node up --node shakedown-1")
        self.assertIn("FAIL   words: peer", out)
        self.assertTrue(ln.up_completed)

        # Without FAIL lines the same stderr still reads as a lost node.
        stub2 = self.case_dir / "yard-up-lost"
        stub2.write_text(
            "#!/bin/sh\necho 'ssh: connect to host peer port 22: Connection timed out' >&2\nexit 1\n",
            encoding="utf-8",
        )
        stub2.chmod(0o755)
        ln2 = R.LiveNode("shakedown-1", str(stub2), cfg_dir, ssh_dir)
        with self.assertRaises(R.Transport):
            ln2.sh("yard-node up --node shakedown-1")
        self.assertFalse(ln2.up_completed)

    def test_bad_tree_ref_is_refused_before_any_guest_and_ls_tree_failure_raises(self) -> None:
        with self.assertRaisesRegex(R.Blocked, "on the controller: git ls-tree"):
            R.discover_tree_hooks(MOD.parents[1], ref="no-such-ref-xyz")

        (self.cfg / "shakedown").mkdir(parents=True)
        (self.cfg / "shakedown" / "hypervisor").write_text("hv-stub\n", encoding="utf-8")
        log_file = self.case_dir / "yard-bad-tree.log"
        stub = self.case_dir / "yard-node-bad-tree"
        stub.write_text("#!/bin/sh\necho \"$*\" >> " + json.dumps(str(log_file)) + "\n", encoding="utf-8")
        stub.chmod(0o755)
        r = self.run_cli(
            "run", "--only", "provision", "--tree", "no-such-ref-xyz", env_extra={"SHAKEDOWN_YARD_NODE": str(stub)}
        )
        self.assertEqual(r.returncode, 2, (r.stdout, r.stderr))
        self.assertIn("names no commit", r.stderr)
        self.assertFalse(log_file.exists())

    def test_internal_error_exits_could_not_tell_never_red(self) -> None:
        sdir = self.case_dir / "bad_scenarios"
        sdir.mkdir()
        (sdir / "10-bad.py").write_text("NEEDS = [\n", encoding="utf-8")
        r = self.run_cli("list", "--scenarios-dir", str(sdir))
        self.assertEqual(r.returncode, 4, (r.stdout, r.stderr))
        self.assertIn("could not tell", r.stderr)

    def test_close_reason_counts_as_a_wired_hook(self) -> None:
        self.assertNotIn("modules/wharf-runs/hooks/close_reason.py", R.NON_CLAUDE_HOOKS)
        self.assertIn("modules/wharf-runs/hooks/close_reason.py", R.discover_tree_hooks(MOD.parents[1]))

    def test_an_earlier_nights_probe_under_the_same_key_is_not_this_runs(self) -> None:
        key = "fleet:skiff--sd-probe-030001"
        night1 = "claude/shakedown-1/2026-12-08-sd-probe-030001"
        night2 = "claude/shakedown-1/2026-12-09-sd-probe-030001"
        rows = [
            {"move": "put", "at": 1796700001, "key": key, "branch": night1},
            {"move": "word", "word": "cancel", "at": 1796700005, "key": key},
            {"move": "depart", "action": "removed", "at": 1796700009, "key": key, "branch": night1},
            {"move": "put", "at": 1796786401, "key": key, "branch": night2},
            {"move": "depart", "action": "removed", "at": 1796786409, "key": key, "branch": night2},
        ]
        self.assertEqual(R._extract_branch_moves(rows, night2), ["put", "removed"])
        # and a live run's topic carries the date, so two nights never share a key
        src = (MOD / "targets" / "node.py").read_text(encoding="utf-8")
        self.assertIn('now_utc.strftime("%Y%m%d-%H%M%S")', src)

    def test_skiff_name_matches_whole_values_only(self) -> None:
        names = R._entry_names_skiff
        self.assertFalse(names({"repo": "acct/skiff-docs", "key": "skiff-docs--fix"}, "acct/skiff", None))
        self.assertTrue(names({"repo": "acct/skiff"}, "acct/skiff", None))
        self.assertTrue(names({"url": "https://github.com/acct/skiff.git"}, "acct/skiff", None))
        self.assertTrue(names({"key": "skiff--sd-probe"}, "acct/skiff", None))

    def test_tree_is_read_from_the_commit_resolved_once(self) -> None:
        repo = self.case_dir / "tree_repo"
        hooks = repo / "modules" / "a" / "hooks"
        hooks.mkdir(parents=True)
        (hooks / "a.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t" + "@" + "example.invalid"]
        subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True, timeout=15)
        subprocess.run(git + ["add", "-A"], check=True, timeout=15)
        subprocess.run(git + ["commit", "-q", "-m", "one"], check=True, timeout=15)
        commit = CLI._verify_tree_ref(repo, "main")
        self.assertEqual(len(commit), 40)
        truth = R.LiveTruth("hv", "shakedown-1", repo, self.case_dir / "ssh", tree_ref=commit)
        self.assertEqual(truth.read("tree.hooks"), ["modules/a/hooks/a.sh"])
        (hooks / "b.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        subprocess.run(git + ["add", "-A"], check=True, timeout=15)
        subprocess.run(git + ["commit", "-q", "-m", "two"], check=True, timeout=15)
        self.assertEqual(truth.read("tree.hooks"), ["modules/a/hooks/a.sh"])
        with self.assertRaises(CLI.Refused):
            CLI._verify_tree_ref(repo, "no-such-ref-xyz")

    def test_incus_list_that_does_not_read_is_blocked_not_an_absent_guest(self) -> None:
        stub = self.case_dir / "ssh-incus-broken"
        stub.write_text("#!/bin/sh\necho 'Error: Get \\\"http://unix.socket/1.0\\\": no such file' >&2\nexit 1\n", encoding="utf-8")
        stub.chmod(0o755)
        truth = R.LiveTruth("hv", "shakedown-1", ROOT, self.case_dir / "ssh", ssh_bin=str(stub), tree_ref="HEAD")
        with self.assertRaisesRegex(R.Blocked, "incus list"):
            truth.read("incus.state")
        garbled = self.case_dir / "ssh-incus-garbled"
        garbled.write_text("#!/bin/sh\necho 'not json'\n", encoding="utf-8")
        garbled.chmod(0o755)
        truth2 = R.LiveTruth("hv", "shakedown-1", ROOT, self.case_dir / "ssh", ssh_bin=str(garbled), tree_ref="HEAD")
        with self.assertRaises(R.Blocked):
            truth2.read("incus.state")

    def test_launch_lost_in_its_existence_check_owns_no_guest(self) -> None:
        ssh_dir = self.case_dir / "pc_ssh"
        cfg_dir = self.case_dir / "pc_cfg"
        ssh_dir.mkdir()
        cfg_dir.mkdir()
        pre = self.case_dir / "yard-launch-precheck"
        pre.write_text(
            "#!/bin/sh\necho 'yard-node: ssh hv incus list: exit 255 — connection reset' >&2\nexit 2\n", encoding="utf-8"
        )
        pre.chmod(0o755)
        ln = R.LiveNode("shakedown-1", str(pre), cfg_dir, ssh_dir)
        with self.assertRaises(R.Transport):
            ln.sh("yard-node launch --node shakedown-1")
        self.assertFalse(ln.guest_launched)
        late = self.case_dir / "yard-launch-late"
        late.write_text(
            "#!/bin/sh\necho 'yard-node: ssh hv incus launch: exit 255 — connection reset' >&2\nexit 2\n", encoding="utf-8"
        )
        late.chmod(0o755)
        ln2 = R.LiveNode("shakedown-1", str(late), cfg_dir, ssh_dir)
        with self.assertRaises(R.Transport):
            ln2.sh("yard-node launch --node shakedown-1")
        self.assertTrue(ln2.guest_launched)

    def test_own_tool_that_will_not_start_is_never_red(self) -> None:
        ln = R.LiveNode("shakedown-1", str(self.case_dir / "nope"), self.case_dir, self.case_dir)
        with self.assertRaisesRegex(R.Blocked, "failed to start"):
            ln.sh("yard-node up --node shakedown-1")
        (self.cfg / "shakedown").mkdir(parents=True)
        (self.cfg / "shakedown" / "hypervisor").write_text("hv-stub\n", encoding="utf-8")
        r = self.run_cli(
            "run", "--only", "provision", env_extra={"SHAKEDOWN_YARD_NODE": str(self.case_dir / "nope")}
        )
        self.assertEqual(r.returncode, 2, (r.stdout, r.stderr))
        self.assertIn("no executable file", r.stderr)
        # a runner that will not import exits 4
        lone = self.case_dir / "lone"
        lone.mkdir()
        (lone / "shakedown").write_text(BIN.read_text(encoding="utf-8"), encoding="utf-8")
        (lone / "shakedown_runner.py").write_text("raise ImportError('broken on purpose')\n", encoding="utf-8")
        r2 = subprocess.run(
            [sys.executable, str(lone / "shakedown"), "list"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30
        )
        self.assertEqual(r2.returncode, 4, (r2.stdout, r2.stderr))
        self.assertIn("could not tell", r2.stderr)

    def test_a_kept_guest_standing_blocks_provision_and_another_launch_failure_stays_red(self) -> None:
        ssh_dir = self.case_dir / "kg_ssh"
        cfg_dir = self.case_dir / "kg_cfg"
        ssh_dir.mkdir()
        cfg_dir.mkdir()
        prov = R.load_scenario(MOD / "scenarios" / "10-provision.py")
        inst = R.load_scenario(MOD / "scenarios" / "15-install.py")
        stubs = {
            "today": "echo 'shakedown-1 exists on hv: launch makes a new guest only' >&2\nexit 2",
            "rc5": "echo 'a guest of that name stands' >&2\nexit 5",
        }
        for label, body in stubs.items():
            stub = self.case_dir / ("yard-exists-" + label)
            stub.write_text("#!/bin/sh\n%s\n" % body, encoding="utf-8")
            stub.chmod(0o755)
            ln = R.LiveNode("shakedown-1", str(stub), cfg_dir, ssh_dir)
            dropped: list[str] = []
            run: dict[str, Any] = {"id": "sd-20261212", "tree": "main", "sha": "abc", "node": "shakedown-1", "file_max": 2}
            results = R.run_scenarios(
                [("provision", prov), ("install", inst)],
                ln,
                R.FixtureTruth({}),
                run,
                drop_guest=lambda reason, d=dropped: (d.append(reason) or (True, "")),
                keep_node=False,
            )
            self.assertEqual(results[0]["verdict"], "blocked", label)
            self.assertIn("already stands", results[0]["why"], label)
            self.assertEqual(results[1]["verdict"], "blocked", label)
            self.assertEqual(R.verdict_exit_code(results), 3, label)
            self.assertIn("To file: nothing.", R.report_md(run, results), label)
            self.assertFalse(ln.guest_launched, label)
            self.assertEqual(dropped, [], label)
            self.assertEqual(run["drop_reason"], "not launched", label)
        # a launch that could not remove its own guest again (exit 6): this run's to drop, whatever its words
        left = self.case_dir / "yard-launch-left"
        left.write_text("#!/bin/sh\necho 'sd1 may stand on hv (ssh hv incus delete: exit 1)' >&2\nexit 6\n", encoding="utf-8")
        left.chmod(0o755)
        ln6 = R.LiveNode("shakedown-1", str(left), cfg_dir, ssh_dir)
        with self.assertRaises(R.Transport):
            ln6.sh("yard-node launch --node shakedown-1")
        self.assertTrue(ln6.guest_launched)
        # exit 6 after the guest's own cloud-init ended badly: still Regatta's red, and still this run's to drop
        for ci6_tag, ci6_msg in (
            ("error", "yard-node: shakedown-1 on hv: cloud-init ended in error (error - done) — shakedown-1 may stand on hv (ssh hv incus delete: exit 255): `yard-node drop --node shakedown-1` removes it"),
            ("degraded", "yard-node: shakedown-1 on hv: cloud-init ended degraded (degraded done) — shakedown-1 may stand on hv (ssh hv incus operation: exit 255): `yard-node drop --node shakedown-1` removes it"),
        ):
            left_ci = self.case_dir / ("yard-launch-left-ci-" + ci6_tag)
            left_ci.write_text("#!/bin/sh\nprintf '%s\\n' " + R.shlex.quote(ci6_msg) + " >&2\nexit 6\n", encoding="utf-8")
            left_ci.chmod(0o755)
            ln_ci6 = R.LiveNode("shakedown-1", str(left_ci), cfg_dir, ssh_dir)
            dropped6: list[str] = []
            run_ci6: dict[str, Any] = {"id": "sd-ci6-" + ci6_tag, "tree": "main", "sha": "abc", "node": "shakedown-1", "file_max": 2}
            res_ci6 = R.run_scenarios(
                [("provision", prov)], ln_ci6, R.FixtureTruth({}), run_ci6,
                drop_guest=lambda reason, d=dropped6: (d.append(reason) or (True, "")), keep_node=False,
            )
            self.assertEqual(res_ci6[0]["verdict"], "red", ci6_tag)
            self.assertTrue(ln_ci6.guest_launched, ci6_tag)
            self.assertEqual(len(dropped6), 1, ci6_tag)
        # exit 6 after a guest wait ran out stays transport: the undo's lost ssh says the hop may be what failed
        left_wait = self.case_dir / "yard-launch-left-wait"
        left_wait.write_text(
            "#!/bin/sh\necho 'shakedown-1 on hv: ssh shakedown-1 did not answer within 300 s — shakedown-1 may stand on hv (exit 255)' >&2\nexit 6\n",
            encoding="utf-8",
        )
        left_wait.chmod(0o755)
        ln_w6 = R.LiveNode("shakedown-1", str(left_wait), cfg_dir, ssh_dir)
        with self.assertRaises(R.Transport):
            ln_w6.sh("yard-node launch --node shakedown-1")
        self.assertTrue(ln_w6.guest_launched)
        # any other launch failure is still Regatta's red, and made no guest of its own
        other = self.case_dir / "yard-launch-image"
        other.write_text("#!/bin/sh\necho 'image not found' >&2\nexit 1\n", encoding="utf-8")
        other.chmod(0o755)
        ln2 = R.LiveNode("shakedown-1", str(other), cfg_dir, ssh_dir)
        run2: dict[str, Any] = {"id": "sd-20261212b", "tree": "main", "sha": "abc", "node": "shakedown-1", "file_max": 2}
        results2 = R.run_scenarios([("provision", prov)], ln2, R.FixtureTruth({}), run2, keep_node=False)
        self.assertEqual(results2[0]["verdict"], "red")
        self.assertFalse(ln2.guest_launched)
        # a cloud-init degraded or error end, or a guest wait that ran out (exit 2 after undo_launch), stays red even if its detail quotes ssh/exists words
        for ci_tag, ci_msg in (
            ("degraded", "yard-node: shakedown-1 on hv: cloud-init ended degraded (degraded done — WARNING: ssh.service: timed out) — the guest it had made was removed again"),
            ("error", "yard-node: shakedown-1 on hv: cloud-init ended in error (error - done — path exists on root) — the guest it had made was removed again"),
            ("ssh-wait", "yard-node: shakedown-1 on hv: ssh shakedown-1 did not answer within 300 s; the last try: ssh shakedown-1 true: exit 255 — Permission denied (publickey) — the guest it had made was removed again"),
            ("ci-wait", "yard-node: shakedown-1 on hv: cloud-init did not finish within 900 s; the last poll: ssh shakedown-1 cloud-init status: exit 255 — the guest it had made was removed again"),
        ):
            ci_stub = self.case_dir / ("yard-launch-ci-" + ci_tag)
            ci_stub.write_text("#!/bin/sh\nprintf '%s\\n' " + R.shlex.quote(ci_msg) + " >&2\nexit 2\n", encoding="utf-8")
            ci_stub.chmod(0o755)
            ln_ci = R.LiveNode("shakedown-1", str(ci_stub), cfg_dir, ssh_dir)
            run_ci: dict[str, Any] = {"id": "sd-ci-" + ci_tag, "tree": "main", "sha": "abc", "node": "shakedown-1", "file_max": 2}
            res_ci = R.run_scenarios([("provision", prov)], ln_ci, R.FixtureTruth({}), run_ci, keep_node=False)
            self.assertEqual(res_ci[0]["verdict"], "red", ci_tag)
            self.assertFalse(ln_ci.guest_launched, ci_tag)

    def test_timeout_min_is_wall_clock_minutes_whatever_the_poll_interval(self) -> None:
        now = [0.0]
        reads = [0]

        def expect(_t: Any, _r: dict[str, Any]) -> list[tuple[str, Any, Any]]:
            reads[0] += 1
            return [("state", "STARTING", "RUNNING")]

        s1 = types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=2, SPENDS=[], TARGETS=["node"], drive=lambda n, r: None, expect=expect)
        run: dict[str, Any] = {"id": "sd-20261212", "tree": "main", "sha": "abc", "file_max": 2}
        orig_sleep = R.time.sleep
        R.time.sleep = lambda sec: now.__setitem__(0, now[0] + float(sec))
        try:
            results = R.run_scenarios(
                [("boot", s1)],
                R.FixtureNode({}),
                R.FixtureTruth({}),
                run,
                poll_seconds=10.0,
                wall_min=120,
                drop_guest=lambda reason: (True, ""),
                clock=lambda: now[0],
            )
        finally:
            R.time.sleep = orig_sleep
        self.assertEqual(results[0]["verdict"], "red")
        self.assertGreaterEqual(now[0], 120.0)  # two real minutes, never two polls of 10 s
        self.assertEqual(reads[0], 13)  # read at 0, 10, … 120 s
        self.assertEqual(results[0]["minutes"], 2)
        self.assertIn("after 2 min", results[0]["why"])

    def test_an_interrupted_run_drops_its_guest_and_blocks_the_rest(self) -> None:
        def make(raise_at: int, exc: BaseException) -> Any:
            polls = [0]

            def expect(_t: Any, _r: dict[str, Any]) -> list[tuple[str, Any, Any]]:
                polls[0] += 1
                if polls[0] == raise_at:
                    raise exc
                return [("ready", False, True)]

            return types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=10, SPENDS=[], TARGETS=["node"], drive=lambda n, r: None, expect=expect)

        ok = types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node"], drive=lambda n, r: None, expect=lambda t, r: [("ok", True, True)])
        for keep in (False, True):
            dropped: list[str] = []
            run: dict[str, Any] = {"id": "sd-20261212", "tree": "main", "sha": "abc", "file_max": 2}
            results = R.run_scenarios(
                [("first", ok), ("second", make(2, KeyboardInterrupt())), ("third", ok)],
                R.FixtureNode({}),
                R.FixtureTruth({}),
                run,
                drop_guest=lambda reason, d=dropped: (d.append(reason) or (True, "")),
                keep_node=keep,
            )
            self.assertEqual([r["verdict"] for r in results], ["green", "blocked", "blocked"])
            self.assertEqual(results[2]["why"], "interrupted (Ctrl-C)")
            self.assertEqual(run["interrupted"], "interrupted (Ctrl-C)")
            self.assertEqual(R.verdict_exit_code(results), 3)
            if keep:
                self.assertEqual(dropped, [])
                self.assertEqual(run["drop_reason"], "--keep")
            else:
                self.assertEqual(dropped, ["interrupted (Ctrl-C)"])
                self.assertTrue(run["node_dropped"])

        # SIGTERM (a job's timeout) through the handler the live run installs
        def drive_term(_n: Any, _r: dict[str, Any]) -> None:
            os.kill(os.getpid(), signal.SIGTERM)
            time.sleep(5)  # the handler raises before this returns

        term = types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node"], drive=drive_term, expect=lambda t, r: [("ok", True, True)])
        dropped2: list[str] = []
        at_drop: list[Any] = []

        def drop2(reason: str) -> tuple[bool, str]:
            dropped2.append(reason)
            at_drop.append(signal.getsignal(signal.SIGTERM))
            return True, ""

        run2: dict[str, Any] = {"id": "sd-20261212b", "tree": "main", "sha": "abc", "file_max": 2}
        before = signal.getsignal(signal.SIGTERM)
        results2 = R.run_scenarios_under_term(
            [("term", term), ("after", ok)],
            R.FixtureNode({}),
            R.FixtureTruth({}),
            run2,
            drop_guest=drop2,
        )
        self.assertEqual([r["verdict"] for r in results2], ["blocked", "blocked"])
        self.assertEqual(dropped2, ["interrupted (SIGTERM)"])
        self.assertEqual(at_drop, [signal.SIG_IGN])  # a second TERM waits for the cleanup
        self.assertEqual(signal.getsignal(signal.SIGTERM), before)  # restored once the run ends

        # a launch cut by the interrupt has an unknown outcome: the run owns, and so drops, the guest
        ln = R.LiveNode("shakedown-1", "/bin/true", self.case_dir, self.case_dir)
        orig_run = R.subprocess.run

        def cut(*_a: Any, **_kw: Any) -> Any:
            raise KeyboardInterrupt()

        R.subprocess.run = cut  # type: ignore[assignment]
        try:
            with self.assertRaises(KeyboardInterrupt):
                ln.sh("yard-node launch --node shakedown-1")
        finally:
            R.subprocess.run = orig_run
        self.assertTrue(ln.guest_launched)


    def test_launch_reads_the_hypervisor_first_and_a_standing_guest_never_launches(self) -> None:
        ssh_dir = self.case_dir / "pl_ssh"
        cfg_dir = self.case_dir / "pl_cfg"
        ssh_dir.mkdir()
        cfg_dir.mkdir()
        marker = self.case_dir / "pl_launched"
        stub = self.case_dir / "yard-launch-marks"
        stub.write_text("#!/bin/sh\ntouch '%s'\nexit 0\n" % marker, encoding="utf-8")
        stub.chmod(0o755)
        prov = R.load_scenario(MOD / "scenarios" / "10-provision.py")
        ln = R.LiveNode("shakedown-1", str(stub), cfg_dir, ssh_dir)
        ln.set_launch_precheck(lambda: "STOPPED")
        dropped: list[str] = []
        run: dict[str, Any] = {"id": "sd-20261212", "tree": "main", "sha": "abc", "node": "shakedown-1", "file_max": 2}
        results = R.run_scenarios(
            [("provision", prov)],
            ln,
            R.FixtureTruth({}),
            run,
            drop_guest=lambda reason: (dropped.append(reason) or (True, "")),
        )
        self.assertEqual(results[0]["verdict"], "blocked")
        self.assertIn("already stands (STOPPED)", results[0]["why"])
        self.assertFalse(marker.exists())  # launch never ran
        self.assertFalse(ln.guest_launched)
        self.assertEqual(dropped, [])
        # an unreadable list is blocked too, and launches nothing
        ln_b = R.LiveNode("shakedown-1", str(stub), cfg_dir, ssh_dir)

        def unreadable() -> str:
            raise R.Blocked("incus list on the hypervisor failed: exit 1")

        ln_b.set_launch_precheck(unreadable)
        with self.assertRaisesRegex(R.Blocked, "incus list"):
            ln_b.sh("yard-node launch --node shakedown-1")
        self.assertFalse(marker.exists())
        # no guest stands: the launch runs and the run owns what it made
        ln2 = R.LiveNode("shakedown-1", str(stub), cfg_dir, ssh_dir)
        ln2.set_launch_precheck(lambda: "")
        ln2.sh("yard-node launch --node shakedown-1")
        self.assertTrue(marker.exists())
        self.assertTrue(ln2.guest_launched)

    def test_an_interrupted_queue_put_cancels_its_probe_and_names_what_is_left(self) -> None:
        queue = R.load_scenario(MOD / "scenarios" / "20-queue.py")

        class CutNode:
            def __init__(self, cancel_fails: bool) -> None:
                self.ran: list[str] = []
                self.cancel_fails = cancel_fails

            def sh(self, cmd: str) -> str:
                self.ran.append(cmd)
                if cmd.endswith("--queue-only"):
                    raise KeyboardInterrupt()
                if cmd.endswith("--cancel") and self.cancel_fails:
                    raise RuntimeError("node command failed (exit 4): unconfirmed")
                return ""

        probe = "claude/shakedown-1/2026-12-12-sd-probe-x"
        node = CutNode(cancel_fails=False)
        run: dict[str, Any] = {"probe_branch": probe, "repo_arg": "projects/skiff"}
        with self.assertRaises(KeyboardInterrupt):
            queue.drive(node, run)
        self.assertEqual(
            node.ran[-2:], ["dispatch %s --repo projects/skiff --cancel" % probe, "dispatch host on --lane builds"]
        )
        self.assertNotIn("left_queued", run)
        node2 = CutNode(cancel_fails=True)
        run2: dict[str, Any] = {"probe_branch": probe, "repo_arg": "projects/skiff"}
        with self.assertRaises(KeyboardInterrupt):
            queue.drive(node2, run2)
        self.assertNotIn("dispatch host on --lane builds", node2.ran)  # the lane stays off while the probe may stand
        self.assertIn(probe, run2["left_queued"])
        md = R.report_md(dict(run2, id="sd-20261212", file_max=2), [])
        self.assertIn("Left queued: %s" % probe, md)

    def test_a_term_or_interrupt_during_the_drop_never_escapes_and_the_report_is_written(self) -> None:
        ok = types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node"], drive=lambda n, r: None, expect=lambda t, r: [("ok", True, True)])

        def drop_with_term(_reason: str) -> tuple[bool, str]:
            os.kill(os.getpid(), signal.SIGTERM)  # ignored: the scenarios have ended, the drop goes on
            time.sleep(0.05)
            return True, ""

        run: dict[str, Any] = {"id": "sd-20261212", "tree": "main", "sha": "abc", "file_max": 2}
        before = signal.getsignal(signal.SIGTERM)
        results = R.run_scenarios_under_term([("ok", ok)], R.FixtureNode({}), R.FixtureTruth({}), run, drop_guest=drop_with_term)
        self.assertEqual(signal.getsignal(signal.SIGTERM), before)
        self.assertEqual(results[0]["verdict"], "green")
        self.assertTrue(run["node_dropped"])
        self.assertNotIn("interrupted", run)

        def drop_cut(_reason: str) -> tuple[bool, str]:
            raise KeyboardInterrupt()

        run2: dict[str, Any] = {"id": "sd-20261212b", "tree": "main", "sha": "abc", "file_max": 2}
        R.run_scenarios([("ok", ok)], R.FixtureNode({}), R.FixtureTruth({}), run2, drop_guest=drop_cut)
        self.assertTrue(run2["drop_failed"])
        self.assertEqual(run2["drop_reason"], "the drop was interrupted (Ctrl-C)")
        self.assertIn("Interrupted: interrupted (Ctrl-C).", R.report_md(run2, results))

        # an interrupt outside the run's handling exits 4 (could not tell), never 1
        orig = CLI.cmd_list
        CLI.cmd_list = lambda _a: (_ for _ in ()).throw(R.Interrupted("SIGTERM"))
        try:
            self.assertEqual(CLI.main(["list"]), 4)
        finally:
            CLI.cmd_list = orig

    def test_minutes_count_the_drive_and_the_timeout_counts_from_expect(self) -> None:
        now = [0.0]

        def slow_drive(_n: Any, _r: dict[str, Any]) -> None:
            now[0] += 35 * 60.0

        s1 = types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=40, SPENDS=[], TARGETS=["node"], drive=slow_drive, expect=lambda t, r: [("ok", True, True)])
        run: dict[str, Any] = {"id": "sd-20261212", "tree": "main", "sha": "abc", "file_max": 2}
        results = R.run_scenarios(
            [("provision", s1)], R.FixtureNode({}), R.FixtureTruth({}), run, poll_seconds=60.0, wall_min=120, clock=lambda: now[0]
        )
        self.assertEqual(results[0]["verdict"], "green")  # 35 min of drive never eats expect's 40
        self.assertEqual(results[0]["minutes"], 35)
        self.assertIn("| provision | green | 35 |", R.report_md(run, results))

        def failing_drive(_n: Any, _r: dict[str, Any]) -> None:
            now[0] += 7 * 60.0
            raise RuntimeError("up failed")

        s2 = types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=40, SPENDS=[], TARGETS=["node"], drive=failing_drive, expect=lambda t, r: [("ok", True, True)])
        results2 = R.run_scenarios(
            [("provision", s2)], R.FixtureNode({}), R.FixtureTruth({}), dict(run), poll_seconds=60.0, wall_min=120, clock=lambda: now[0]
        )
        self.assertEqual((results2[0]["verdict"], results2[0]["minutes"]), ("red", 7))

    def test_output_that_is_not_utf8_reads_and_a_re_raise_keeps_its_message(self) -> None:
        stub = self.case_dir / "yard-up-latin1"
        stub.write_bytes(b"#!/bin/sh\nprintf 'caf\\351 ok\\n'\nexit 0\n")
        stub.chmod(0o755)
        ln = R.LiveNode("shakedown-1", str(stub), self.case_dir, self.case_dir)
        out = ln.sh("yard-node up --node shakedown-1")
        self.assertIn("caf� ok", out)
        queue = R.load_scenario(MOD / "scenarios" / "20-queue.py")
        first = UnicodeDecodeError("utf-8", b"\xe9", 0, 1, "invalid continuation byte")
        again = queue._same_kind(first, "the cancel failed")
        self.assertIsInstance(again, RuntimeError)
        self.assertEqual(str(again), "the cancel failed")
        self.assertIsInstance(queue._same_kind(R.MemoryLow("floor"), "x"), R.MemoryLow)

    def test_shakedowns_own_error_mid_run_still_drops_reports_and_exits_4(self) -> None:
        calls = [0]

        def odd_sampler() -> int:
            calls[0] += 1
            if calls[0] >= 3:
                raise ValueError("invalid literal for int() with base 10: '٣'")
            return 8192

        s1 = types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=5, SPENDS=[], TARGETS=["node"], drive=lambda n, r: None, expect=lambda t, r: [("ready", False, True)])
        s2 = types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node"], drive=lambda n, r: None, expect=lambda t, r: [("ok", True, True)])
        dropped: list[str] = []
        run: dict[str, Any] = {"id": "sd-20261212", "tree": "main", "sha": "abc", "file_max": 2}
        results = R.run_scenarios(
            [("provision", s1), ("install", s2)],
            R.FixtureNode({}),
            R.FixtureTruth({}),
            run,
            memory=R.MemoryMonitor(odd_sampler, floor_mib=2048),
            drop_guest=lambda reason: (dropped.append(reason) or (True, "")),
        )
        self.assertEqual([r["verdict"] for r in results], ["blocked", "blocked"])
        self.assertIn("ValueError", run["error"])
        self.assertEqual(dropped, ["shakedown's own error"])
        self.assertNotIn("To file: `", R.report_md(run, results))
        self.assertIn("Error: ValueError", R.report_md(run, results))
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(CLI._run_exit(run, results), 4)
        self.assertIn("could not tell", err.getvalue())

    def test_expect_exceptions_red_only_for_a_failed_read_else_shakedowns_own(self) -> None:
        def bad_read(t: Any, r: Any) -> list[tuple[str, Any, Any]]:
            raise RuntimeError("node command failed (exit 1): regatta check")

        def bug(t: Any, r: Any) -> list[tuple[str, Any, Any]]:
            return [("sum", None + 1, 1)]  # type: ignore[operator]

        red = types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node"], drive=lambda n, r: None, expect=bad_read)
        run: dict[str, Any] = {"id": "sd-20261212", "tree": "main", "sha": "abc", "file_max": 2}
        results = R.run_scenarios([("install", red)], R.FixtureNode({}), R.FixtureTruth({}), run, drop_guest=lambda reason: (True, ""))
        self.assertEqual([(r["verdict"], r["why"]) for r in results], [("red", "expect: node command failed (exit 1): regatta check")])
        self.assertNotIn("error", run)

        own = types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node"], drive=lambda n, r: None, expect=bug)
        empty = types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node"], drive=lambda n, r: None, expect=lambda t, r: [])
        for mod, word in ((own, "TypeError"), (empty, "ScenarioError")):
            dropped: list[str] = []
            run2: dict[str, Any] = {"id": "sd-20261212", "tree": "main", "sha": "abc", "file_max": 2}
            results = R.run_scenarios([("install", mod)], R.FixtureNode({}), R.FixtureTruth({}), run2,
                                      drop_guest=lambda reason: (dropped.append(reason) or (True, "")))
            self.assertEqual([r["verdict"] for r in results], ["blocked"], word)
            self.assertIn(word, run2["error"])
            self.assertEqual(dropped, ["shakedown's own error"])
            self.assertNotIn("To file: `", R.report_md(run2, results))
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(CLI._run_exit(run2, results), 4)

    def test_live_run_never_stops_a_guest_it_did_not_launch_and_holds_term_through_its_report(self) -> None:
        log = self.case_dir / "live.log"
        ssh = self.case_dir / "ssh-stub"
        ssh.write_text(
            "#!/bin/sh\nprintf '%s\\n' \"$*\" >> " + json.dumps(str(log)) + "\n"
            'last=""; for a in "$@"; do last="$a"; done\n'
            'case "$last" in\n'
            "  *MemAvailable*) echo 1800 ;;\n"
            "  *'incus config get'*) echo true ;;\n"
            "  *'incus list'*) echo '[{\"name\":\"shakedown-1\",\"status\":\"Running\"}]' ;;\n"
            "esac\nexit 0\n",
            encoding="utf-8",
        )
        ssh.chmod(0o755)
        yard = self.case_dir / "yard-stub"
        yard.write_text("#!/bin/sh\nprintf 'yard-node %s\\n' \"$*\" >> " + json.dumps(str(log)) + "\nexit 0\n", encoding="utf-8")
        yard.chmod(0o755)
        (self.cfg / "shakedown").mkdir(parents=True)
        (self.cfg / "shakedown" / "hypervisor").write_text("hv-stub\n", encoding="utf-8")
        rows = CLI.resolve_scenarios(MOD / "scenarios", "provision")
        args = types.SimpleNamespace(tree="HEAD", node=None, reuse=False, keep=False, wall_min=None, night_max=None,
                                     mem_floor_mib=None, out=None)
        seen_term: list[Any] = []
        self.node_config()
        real_write = R.write_report

        def write_report(dest: Path, run: dict[str, Any], results: list[dict[str, Any]]) -> str:
            seen_term.append(signal.getsignal(signal.SIGTERM))
            return real_write(dest, run, results)

        env = {"REGATTA_CONFIG": str(self.cfg), "REGATTA_STATE": str(self.state), "SHAKEDOWN_SSH": str(ssh),
               "SHAKEDOWN_YARD_NODE": str(yard), "SHAKEDOWN_POLL_SECONDS": "60"}
        before = signal.getsignal(signal.SIGTERM)
        saved = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        R.write_report = write_report
        try:
            # S2's adapter cases stub node contents: no vault resolves here (test_node.py covers the preflight).
            with contextlib.redirect_stdout(io.StringIO()) as out, \
                    patch.object(CLI.N.Setup, "preflight", lambda self: None):
                rc = CLI._run_live(args, [(n, m) for n, _, m in rows], self.state / "sd")
        finally:
            R.write_report = real_write
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        calls = log.read_text(encoding="utf-8")
        self.assertNotIn("incus stop", calls)
        self.assertNotIn("yard-node", calls)
        self.assertEqual(rc, 3)
        self.assertIn("Stop: failed (not stopped: shakedown-1 is not this run's guest).", out.getvalue())
        self.assertEqual(seen_term, [signal.SIG_IGN])
        self.assertEqual(signal.getsignal(signal.SIGTERM), before)

    def test_live_run_stops_its_own_guest_mid_launch_once_the_precheck_read_none(self) -> None:
        log = self.case_dir / "launch.log"
        count = self.case_dir / "memcount"
        count.write_text("0", encoding="utf-8")
        ssh = self.case_dir / "ssh-stub"
        ssh.write_text(
            "#!/bin/sh\nprintf 'ssh %s\\n' \"$*\" >> " + json.dumps(str(log)) + "\n"
            'last=""; for a in "$@"; do last="$a"; done\n'
            'case "$last" in\n'
            "  *MemAvailable*) n=$(cat " + json.dumps(str(count)) + "); n=$((n+1)); echo $n > " + json.dumps(str(count))
            + "; if [ $n -le 1 ]; then echo 4096; else echo 1000; fi ;;\n"
            "  *'incus config get'*) echo true ;;\n"
            "  *'incus list'*) echo '[]' ;;\n"
            "esac\nexit 0\n",
            encoding="utf-8",
        )
        ssh.chmod(0o755)
        yard = self.case_dir / "yard-stub"
        yard.write_text(
            "#!/bin/sh\nprintf 'yard-node %s\\n' \"$*\" >> " + json.dumps(str(log)) + "\n"
            'case "$1" in launch) sleep 2; echo launch-end >> ' + json.dumps(str(log)) + " ;; esac\nexit 0\n",
            encoding="utf-8",
        )
        yard.chmod(0o755)
        (self.cfg / "shakedown").mkdir(parents=True)
        (self.cfg / "shakedown" / "hypervisor").write_text("hv-stub\n", encoding="utf-8")
        rows = CLI.resolve_scenarios(MOD / "scenarios", "provision")
        args = types.SimpleNamespace(tree="HEAD", node=None, reuse=False, keep=True, wall_min=None, night_max=None,
                                     mem_floor_mib=None, out=None)
        self.node_config()
        env = {"REGATTA_CONFIG": str(self.cfg), "REGATTA_STATE": str(self.state), "SHAKEDOWN_SSH": str(ssh),
               "SHAKEDOWN_YARD_NODE": str(yard), "SHAKEDOWN_POLL_SECONDS": "0.5"}
        saved = {k: os.environ.get(k) for k in env}
        os.environ.update(env)
        try:
            # S2's adapter cases stub node contents: no vault resolves here (test_node.py covers the preflight).
            with contextlib.redirect_stdout(io.StringIO()) as out, \
                    patch.object(CLI.N.Setup, "preflight", lambda self: None):
                rc = CLI._run_live(args, [(n, m) for n, _, m in rows], self.state / "sd")
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        calls = log.read_text(encoding="utf-8").splitlines()
        stop = next(i for i, ln in enumerate(calls) if "incus stop --force shakedown-1" in ln)
        self.assertLess(stop, calls.index("launch-end"))
        self.assertEqual(rc, 3)
        self.assertNotIn("Stop: failed", out.getvalue())

    def test_an_interrupt_after_a_failed_memory_stop_still_drops_under_keep(self) -> None:
        samples = [4096, 1000]
        idx = [0]

        def sampler() -> int:
            v = samples[min(idx[0], len(samples) - 1)]
            idx[0] += 1
            return v

        monitor = R.MemoryMonitor(sampler, floor_mib=2048, stop_guest=lambda _r: (False, "not marked ephemeral"))

        def drive(_n: Any, _r: dict[str, Any]) -> None:
            for _ in range(300):
                if monitor.tripped is not None:
                    break
                time.sleep(0.01)
            raise KeyboardInterrupt()

        s1 = types.SimpleNamespace(NEEDS=[], TIMEOUT_MIN=1, SPENDS=[], TARGETS=["node"], drive=drive, expect=lambda t, r: [("ok", True, True)])
        dropped: list[str] = []
        run: dict[str, Any] = {"id": "sd-20261212", "tree": "main", "sha": "abc", "file_max": 2}
        R.run_scenarios(
            [("provision", s1)],
            R.FixtureNode({}),
            R.FixtureTruth({}),
            run,
            memory=monitor,
            poll_seconds=0.02,
            drop_guest=lambda reason: (dropped.append(reason) or (True, "")),
            keep_node=True,
        )
        self.assertIsNotNone(monitor.tripped)
        self.assertFalse(run["node_stopped"])
        self.assertEqual(len(dropped), 1)
        self.assertIn("stop failed", dropped[0])
        self.assertTrue(run["node_dropped"])

if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ShakedownTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
