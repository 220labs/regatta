"""S15: live writes and truth readers on stand-ins; fence on real scratch Git trees."""
import base64
import contextlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import test_shakedown as S
from shakedown_fence import FENCE, FOLDER, judge, main

L = S.R.load_target("live")


class LiveTests(unittest.TestCase):
    setUp = S.ShakedownTests.setUp
    run_cli = S.ShakedownTests.run_cli
    write_fixture = S.ShakedownTests.write_fixture

    def driver(self, road="codex"):
        d = L.Driver(self.case_dir, L.rows("row-a " + road), "sample/framework", "sample/queue")
        d.remote = lambda *a: "low"
        d.open_prs = lambda **kw: []
        d.api = lambda path, data=None: {"object": {"sha": "main"}, "tree": {"sha": "tree"}, "sha": "new"}
        d.queue = lambda: []
        d.calls = []
        d.call = lambda argv, *a, **kw: d.calls.append(argv) or "[]"
        return d

    def record(self):
        return dict(id="sd-trial", date="2026-12-13", target="live")

    def seed(self, road="codex"):
        d, r = self.driver(road), self.record()
        d.seed_build(road, r)
        return d, r, r["builds"][0]

    def test_a_builder_probe_gets_the_preflight_s_wait(self):
        # `builder-host probe` runs the vendor road's whole pre-flight (agy's bound 300 s): the 60 s every other ssh
        # gets would read a healthy row as blocked; the wall budget still caps it
        d = L.Driver(self.case_dir, L.rows("row-a agy"), "sample/framework", "sample/queue")
        seen = []
        def run(argv, **kw):
            seen.append(kw["timeout"])
            return subprocess.CompletedProcess(argv, 0, "ok\n", "")
        with patch.object(L.subprocess, "run", side_effect=run):
            d.remote("row-a", "wharf-runs", "builder-host", ["probe", "antigravity"])
            d.remote("row-a", "wharf-runs", "builder-host", ["check", "antigravity"])
            d.set_timeout_budget(lambda: 120)
            d.remote("row-a", "wharf-runs", "builder-host", ["probe", "antigravity"])
        self.assertEqual(seen, [L.PROBE_TIMEOUT, 60, 120])
        self.assertGreater(L.PROBE_TIMEOUT, 600)
        def late(argv, **kw):
            raise subprocess.TimeoutExpired(argv, kw["timeout"])
        with patch.object(L.subprocess, "run", side_effect=late):
            with self.assertRaises(S.R.LimitReached):
                d.remote("row-a", "wharf-runs", "builder-host", ["probe", "antigravity"])

    def test_rows_and_no_node_setup(self):
        for text in ("", "row-a bogus", "-bad codex", "row-a codex\nrow-a agy", "\n".join("row-%s codex" % n for n in range(7))):
            with self.assertRaises(S.R.TargetError):
                L.rows(text)
        self.assertEqual([r["slot"] for r in L.rows("# rows\nrow-a claude\nrow-b agy")], [1, 2])
        # the queue lower-cases its hosts: a row is kept lower-case so its claim compares equal
        self.assertEqual([r["row"] for r in L.rows("Row-A codex")], ["row-a"])
        # bootstrap's config table writes one word a line: paired back into rows; an odd count is refused
        self.assertEqual([(r["row"], r["road"]) for r in L.rows("row-a\ncodex\nrow-b\nagy\n")],
                         [("row-a", "codex"), ("row-b", "agy")])
        with self.assertRaises(S.R.TargetError):
            L.rows("row-a\ncodex\nrow-b")
        # with wharf-runs/ssh: each row a key there whose ssh alias is its own name
        self.assertEqual([r["row"] for r in L.rows("row-a codex", "row-a:row-a\nother:other-alias")], ["row-a"])
        self.assertEqual([r["row"] for r in L.rows("row-a codex\nrow-b agy", "Row-A:row-a\nrow-b:row-b")],
                         ["row-a", "row-b"])
        for ssh in ("", "Row-A", "other:other", "row-a:row-a-alias", "row-a: other", "row-a:row-a other:other"):
            with self.assertRaises(S.R.TargetError):
                L.rows("row-a codex", ssh)
        result = self.run_cli("run", "--target", "live", "--dry-run", smokes_only=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("builder-check, cli-versions, build-claude, build-codex, build-agy", result.stdout)
        self.assertEqual(list(self.state.iterdir()), [])

    def test_config_reader_preserves_live_row_boundaries_and_validation(self):
        path = self.cfg / "shakedown/live-rows"
        path.parent.mkdir()
        path.write_text("# rows\nrow-a-codex codex\nrow-b-agy agy # second row\n")
        with patch.object(S.CLI, "config_dir", return_value=self.cfg):
            raw = S.CLI.read_config_key("live-rows")
            self.assertEqual(raw, "row-a-codex codex\nrow-b-agy agy")
            self.assertEqual([r["slot"] for r in L.rows(raw)], [1, 2])
            path.write_text("row-a-codex codex row-b-agy agy\n")
            with self.assertRaises(S.R.TargetError):
                L.rows(S.CLI.read_config_key("live-rows"))
            path.write_bytes(b"\xff")
            with self.assertRaises(S.CLI.Refused):
                S.CLI.read_config_key("live-rows")
            path.unlink()
            path.mkdir()
            with self.assertRaises(S.CLI.Refused):
                S.CLI.read_config_key("live-rows")

    def test_seed_brief_pin_preference_and_low_priority(self):
        for road in L.ROADS_BUILT:
            d, r = self.driver(road), self.record()
            writes = []
            def api(path, data=None):
                writes.append((path, data))
                return {"object": {"sha": "main"}, "tree": {"sha": "tree"}, "sha": "new"}
            d.api = api
            d.seed_build(road, r)
            d.start_build(road, r)
            args = d.calls[-1]
            self.assertIn("low", args)
            self.assertIn("--on" if road == "claude" else "--pin", args)
            self.assertEqual("--harness" in args, road != "claude")
            if road != "claude":
                # the pin holds only for a reason a host or a module declares: this module's `canary`, whose
                # pattern must take the branch the build seeded (else dispatch demotes it to --on ROW)
                self.assertTrue(args[args.index("--why") + 1].startswith("canary: "), args)
                declared = json.loads((Path(L.__file__).resolve().parents[1] / "settings" / "pin-reasons.json")
                                      .read_text(encoding="utf-8"))["reasons"]
                branch = r["builds"][-1]["branch"]
                self.assertTrue(any(x["id"] == "canary" and re.fullmatch(x["branch"], branch) for x in declared), branch)
            if road == "claude":
                self.assertEqual(args[args.index("--model") + 1], "sonnet")
                self.assertIn("--model-why", args)
            brief = next(data for path, data in writes if path == "git/trees")["tree"][0]
            self.assertIn("Task: canary", brief["content"])
            self.assertIn("Do not add CHANGELOG lines, learnings", brief["content"])
            self.assertIn("slot-1.py", brief["content"])
            self.assertIn("```python\n" + r["builds"][0]["expected"] + "```", brief["content"])
            self.assertEqual(writes[-1][0], "git/refs")

    def test_open_pr_and_start_floor_block_before_writes(self):
        for condition in ("pr", "floor"):
            d, r = self.driver(), self.record()
            if condition == "pr":
                d.open_prs = lambda **kw: [{"headRefName": "claude/shakedown/2026-12-01-canary-1-old"}]
            else:
                d.remote = lambda *a: "force"
            d.api = lambda *a: self.fail("must not write")
            with self.assertRaises(S.R.Blocked):
                d.seed_build("codex", r)
            self.assertEqual(d.calls, [])

    def truth(self, road="codex", claim="row-a", fallback=False, merged=True):
        d, r, b = self.seed(road)
        d.queue = lambda: [dict(branch=b["branch"], kind="finish", state="done", fallback_at=12 if fallback else None,
                               history=[dict(kind="build:" + road, host=claim), dict(kind="finish:claude", host="landing-host")])]
        pr = [dict(number=1, mergedAt="now", mergeCommit={"oid": "merged"}, baseRefName="main")] if merged else []
        d.call = lambda argv, *a, **kw: d.calls.append(argv) or json.dumps(pr)
        def api(path, data=None):
            if path.startswith("pulls/"):
                return [dict(filename=b["path"], additions=1, deletions=1)]
            return dict(type="file", content=base64.b64encode(b["expected"].encode()).decode())
        d.api = api
        return d, r, b, L.Truth(d)

    def test_ground_truth_and_claim_history_survive_landing(self):
        for road, claim in (("codex", "row-a"), ("agy", "row-a"), ("claude", "another-eligible-host")):
            d, r, b, t = self.truth(road, claim)
            self.assertTrue(all(g == w for _, g, w in t.landed(road, r)))
            self.assertEqual(b["claimed_by"], claim)
        for road, claim, fallback, merged in (("codex", "wrong-host", False, True),
                                             ("codex", "row-a", True, True), ("codex", "row-a", False, False)):
            d, r, b, t = self.truth(road, claim, fallback, merged)
            self.assertFalse(all(g == w for _, g, w in t.landed(road, r)))
            if fallback:
                self.assertTrue(t.terminal)
                self.assertIn("--cancel", d.calls[0])
                self.assertIn(b["branch"], d.calls[0])

    def test_escaped_merged_diff_stops_later_builds(self):
        d, r, b, t = self.truth()
        old = d.api
        d.api = lambda path, data=None: [dict(filename="AGENTS.md", additions=1, deletions=0)] if path.startswith("pulls/") else old(path)
        self.assertFalse(all(g == w for _, g, w in t.landed("codex", r)))
        with self.assertRaisesRegex(S.R.Blocked, "escaped"):
            d.seed_build("codex", r)

    def test_fallback_is_red_without_later_reads_even_when_cancellation_fails(self):
        scenario = S.CLI.resolve_scenarios(S.MOD / "scenarios", "build-codex", "live")[0][2]
        for error in (None, S.R.Transport("queue read failed"), S.R.LimitReached("wall limit")):
            with self.subTest(error=error):
                d, r, b, truth = self.truth(fallback=True, merged=False)
                d.call = lambda *a, **kw: self.fail("fallback must not wait for GitHub")
                with patch.object(d, "seed_build"), patch.object(d, "start_build"), \
                     patch.object(d, "cancel", side_effect=error) as cancel:
                    results = S.R.run_scenarios([("build-codex", scenario)], d, truth, r)
                cancel.assert_called_once_with(b)
                self.assertEqual(results[0]["verdict"], "red")
                self.assertIn("fallback", results[0]["why"])
                self.assertNotIn("error", r)
                self.assertEqual(b.get("cancel_error"), str(error) if error else None)

    def test_missing_slot_and_wrong_claude_harness_are_red_and_finish_claim_waits(self):
        d, r, b, t = self.truth()
        old = d.api
        def api(path, data=None):
            if path.startswith("contents/"):
                raise S.R.Transport("HTTP 404")
            return old(path)
        d.api = api
        self.assertFalse(all(g == w for _, g, w in t.landed("codex", r)))
        self.assertTrue(t.terminal)
        d, r, b, t = self.truth("claude")
        d.queue = lambda: [dict(branch=b["branch"], kind="finish", state="done",
                               history=[dict(kind="build:codex", host="row-a")])]
        self.assertFalse(all(g == w for _, g, w in t.landed("claude", r)))
        d, r, b, t = self.truth()
        d.queue = lambda: [dict(branch=b["branch"], kind="finish", state="running", running_on="landing-host",
                               history=[dict(kind="build:codex", host="row-a")])]
        result = t.landed("codex", r)
        self.assertFalse(all(g == w for _, g, w in result))
        self.assertFalse(t.terminal)

    def test_cleanup_queued_claimed_and_failed_queue_read_still_closes_pr(self):
        for state in ("queued", "claimed", "running", "waiting", "unreadable", "claim-raced"):
            d, r, b = self.seed()
            if state == "unreadable":
                def broken():
                    raise S.R.Transport("queue read failed")
                d.queue = broken
            else:
                def queue():
                    cancelled = any("--cancel" in a for a in d.calls)
                    if state == "claim-raced":
                        return [dict(branch=b["branch"], state="claimed" if cancelled else "queued")]
                    return [] if cancelled else [dict(branch=b["branch"], state=state)]
                d.queue = queue
            d.open_prs = lambda **kw: [dict(headRefName=b["branch"], number=4), dict(headRefName="unrelated", number=5)]
            results = []
            d.cleanup(r, results)
            self.assertEqual(any("--cancel" in a for a in d.calls), state in ("queued", "claim-raced"))
            self.assertEqual(len(results), int(state != "queued"))
            self.assertEqual(d.calls[-1][:4], ["gh", "pr", "close", "4"])

    def test_cleanup_leaves_a_settled_branch_uncancelled(self):
        for state in ("done", "ended", "cancelled"):
            with self.subTest(state=state):
                d, r, b = self.seed()
                d.start_build("codex", r)
                d.calls.clear()
                d.queue = lambda: [dict(branch=b["branch"], state=state)]
                def call(argv, **kw):
                    if "--cancel" in argv:
                        raise S.R.Transport("peer unreachable")
                    d.calls.append(argv)
                    return "[]"
                d.call = call
                results = []
                d.cleanup(r, results)
                self.assertEqual(results, [])
                self.assertFalse(any("--cancel" in a for a in d.calls))

    def test_cleanup_cancels_scheduled_peers_even_with_an_empty_queue(self):
        for road in L.ROADS_BUILT:
            for start_failed, peer_failed in ((False, False), (True, False), (False, True)):
                with self.subTest(road=road, start_failed=start_failed, peer_failed=peer_failed):
                    d, r, b = self.seed(road)
                    if start_failed:
                        with patch.object(d, "call", side_effect=S.R.Transport("peer did not confirm start")):
                            with self.assertRaises(S.R.Transport):
                                d.start_build(road, r)
                    else:
                        d.start_build(road, r)
                    self.assertEqual(b["scheduled_on"], [b["row"]])
                    d.calls.clear()
                    def cancel(argv, **kw):
                        d.calls.append(argv)
                        if peer_failed and "--on" in argv:
                            raise S.R.Transport("peer cancellation not confirmed")
                        return "dispatch: cancellation confirmed"
                    d.call = cancel
                    results = []
                    d.cleanup(r, results)
                    cancellations = [a for a in d.calls if "--cancel" in a]
                    self.assertEqual(len(cancellations), 2)
                    self.assertNotIn("--on", cancellations[0])
                    self.assertEqual(cancellations[1][-2:], ["--on", b["row"]])
                    self.assertTrue(all(b["branch"] in a and "DISPATCH_CANCEL_CONFIRM=1" in a for a in cancellations))
                    self.assertEqual([v["verdict"] for v in results], ["red"] if peer_failed else [])

    def test_smokes_read_floors_checks_probes_and_versions_without_models(self):
        for road in L.ROADS_BUILT:
            d, r = self.driver(road), self.record()
            commands = []
            d.remote = lambda host, mod, tool, args: commands.append((tool, args)) or "low"
            d.call = lambda argv: commands.append(argv) or "1.2.3"
            for name in ("builder-check", "cli-versions"):
                d.smoke(name, r)
                self.assertTrue(all(g == w for _, g, w in L.Truth(d).smoke(name, r)))
            self.assertEqual(r["smokes"]["cli-versions"][0]["version"], "1.2.3")
            if road != "claude":
                self.assertEqual([c[1][0] for c in commands if c[0] == "builder-host"], ["check", "probe"])
            self.assertNotIn("--with-model", str(commands))
        d, r = self.driver(), self.record()
        d.remote = lambda *args: "force"
        with self.assertRaises(S.R.Blocked):
            d.smoke("builder-check", r)
        # a probe run by a login that is neither root nor the builder prints only `owed` and exits 0: blocked
        d, r = self.driver(), self.record()
        d.remote = lambda host, mod, tool, args: ("owed   run probe as root or as codex, not owner\n"
                                                  if args[:1] == ["probe"] else "low")
        with self.assertRaises(S.R.Blocked) as caught:
            d.smoke("builder-check", r)
        self.assertIn("probe owed on row-a", str(caught.exception))
        self.assertNotIn("setup_ok", d.listed[0])
        # agy run as the builder: its model-call probes are deferred to --with-model, which live never asks for
        builder = ("ok     agy: daemon\nok     agy: sign-in\nok     agy: fence\n"
                   "owed   ask under --dangerously-skip-permissions: an agy model call (probe --with-model)\n"
                   "owed   ask under --sandbox: an agy model call (probe --with-model)\n")
        for probe, ok in ((builder, True), ("owed   run probe as root or as antigravity, not owner\n", False)):
            d, r = self.driver("agy"), self.record()
            d.remote = lambda host, mod, tool, args, probe=probe: probe if args[:1] == ["probe"] else "low"
            if ok:
                d.smoke("builder-check", r)
                self.assertTrue(d.listed[0]["setup_ok"])
            else:
                with self.assertRaises(S.R.Blocked):
                    d.smoke("builder-check", r)

    def test_setup_exit_one_is_red_with_output_and_ssh_failure_is_blocked(self):
        scenario = S.CLI.resolve_scenarios(S.MOD / "scenarios", "builder-check", "live")[0][2]
        for verb, status in (("check", 1), ("probe", 1), ("check", 255)):
            with self.subTest(verb=verb, status=status):
                listed = L.rows("row-a codex")
                d, r = L.Driver(self.case_dir, listed, "sample/framework", "sample/queue"), self.record()
                replies = [subprocess.CompletedProcess([], 0, "low\n", "")]
                if verb == "probe":
                    replies.append(subprocess.CompletedProcess([], 0, "PASS setup\n", ""))
                replies.append(subprocess.CompletedProcess([], status, "FAIL setup drift\n", "detail\n"))
                with patch.object(L.subprocess, "run", side_effect=replies):
                    result = S.R.run_scenarios([("builder-check", scenario)], d, L.Truth(d), r)[0]
                self.assertEqual(result["verdict"], "red" if status == 1 else "blocked")
                self.assertEqual(bool(result.get("transport")), status == 255)
                self.assertEqual(r["smokes"]["builder-check"][0]["start_floor"], "low")
                if status == 1:
                    self.assertIn("FAIL setup drift", r["smokes"]["builder-check"][0][verb])
                    self.assertIn("detail", r["smokes"]["builder-check"][0][verb])

    def test_proved_queue_transition_releases_only_the_canary_vendor_build_pin(self):
        path = S.ROOT / "modules/wharf-runs/bin/dispatch-queue"
        loader = S.importlib.machinery.SourceFileLoader("live_queue_transition", str(path))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        q = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = q
        loader.exec_module(q)
        for road in ("codex", "agy"):
            for branch in ("claude/shakedown/2026-12-13-canary-1-sd-trial", "claude/laptop/2026-12-13-ordinary"):
                e = dict(id="put", key="sample", job_id="job", repo=str(self.case_dir), branch=branch,
                         state="running", step=1, history=[], lease_n=1, attempts=1, session="build-session",
                         running_on="row-a", claimed_by="row-a", claimed_at=100, started=110, needs=["keep"],
                         args=["--harness", road], env={}, priority="low", host="row-a", pin_kind="typed", pin_why="test row")
                entries = {"sample": e}
                op = q.settle_op("sample", e, {"session": "build-session"}, "built", at=200,
                                 proof={"tip": "a" * 40, "tip_on_origin": False},
                                 finish={"by": "handed", "rule": "A"})
                self.assertEqual(q.apply_op(entries, op), (False, "no proof"))
                self.assertEqual(e["host"], "row-a")
                op["proof"]["tip_on_origin"] = True
                self.assertEqual(q.apply_op(entries, op), (True, "queued"))
                self.assertEqual(e["priority"], "low")
                if "canary-" in branch:
                    self.assertFalse(e.get("host") or e.get("pin_kind") or e.get("pin_why"))
                    with patch.object(q, "host_name", return_value="row-a"), \
                         patch.object(q, "berth_candidates", return_value=(["landing-host"], {})), \
                         patch.object(q, "repo_check_needs", return_value=([], None)), \
                         patch.object(q, "builtin_met", return_value=True), \
                         patch.object(q, "only_here", return_value=({road}, None)):
                        self.assertIn("never a finish", q.only_refusal(e))
                        self.assertIsNone(q.eligibility(e, "landing-host", {"landing-host": {q.FINISH_NEED}}))
                else:
                    self.assertEqual((e["host"], e["pin_kind"]), ("row-a", "typed"))

    def test_local_fence_command_accepts_older_cli_and_ci_requires_the_fence(self):
        command = "{ [ ! -f modules/shakedown/bin/shakedown_fence.py ] || python3 modules/shakedown/bin/shakedown fence .; }"
        if (S.ROOT / "AGENTS.md").exists():  # the root contract is private and absent from the public twin
            line = next(line for line in (S.ROOT / "AGENTS.md").read_text().splitlines() if line.startswith("- check:"))
            self.assertIn(command, line.split("`")[1].split(" && "))
        script = self.case_dir / "modules/shakedown/bin/shakedown"
        script.parent.mkdir(parents=True)
        script.write_text("import sys\nprint('old parser rejects fence')\nsys.exit(2)\n")
        result = subprocess.run(["bash", "-c", command], cwd=self.case_dir, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("old parser", result.stdout)
        (script.parent / "shakedown_fence.py").write_text("# adapter present\n")
        script.write_text("import sys\nprint('fence refuses escaped diff')\nsys.exit(1)\n")
        result = subprocess.run(["bash", "-c", command], cwd=self.case_dir, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 1)
        workflow = (S.ROOT / ".github/workflows/check.yml").read_text()
        self.assertIn("{ [ ! -d modules/shakedown ] || python3 modules/shakedown/bin/shakedown fence .; }", workflow)
        self.assertNotIn("[ ! -f modules/shakedown/bin/shakedown_fence.py ]", workflow)

    def test_wall_cancels_queued_entries_and_keeps_claimed_red(self):
        scenario = S.CLI.resolve_scenarios(S.MOD / "scenarios", "build-codex", "live")[0][2]
        d, r, b = self.seed()
        d.queue = lambda: [] if any("--cancel" in a for a in d.calls) else [dict(branch=b["branch"], state="queued")]
        results = S.R.run_scenarios([("build-codex", scenario)], d, L.Truth(d), r, wall_min=0)
        self.assertEqual(results[0]["verdict"], "blocked")
        d.cleanup(r, results)
        self.assertIn("--cancel", d.calls[-1])

    def test_blocked_row_does_not_prevent_the_other_row_on_its_road(self):
        scenario = S.CLI.resolve_scenarios(S.MOD / "scenarios", "build-agy", "live")[0][2]
        listed = L.rows("row-a agy\nrow-b agy")
        seen = []
        class Driver:
            def seed_build(self, road, record):
                seen.append(("seed", record["active_row"]))
                if record["active_row"] == "row-a":
                    raise S.R.Blocked("missing CLI")
            def start_build(self, road, record):
                seen.append(("start", record["active_row"]))
        class Truth:
            def landed(self, road, record):
                return [(record["active_row"], True, True)]
        results = S.R.run_scenarios(L.per_row([("build-agy", scenario)], listed), Driver(), Truth(), self.record())
        self.assertEqual([r["verdict"] for r in results], ["blocked", "green"])
        self.assertEqual(seen, [("seed", "row-a"), ("seed", "row-b"), ("start", "row-b")])
        keys = [S.R.bug_key(r["name"], self.record()) for r in results]
        self.assertEqual(len(set(keys)), 2)

    def test_wall_limit_and_interrupt_run_cleanup_and_report(self):
        # A real run's wrapper must use live cleanup even when the runner fails before returning results.
        args = S.CLI.build_parser().parse_args(["run", "--target", "live", "--wall-min", "1"])
        d = self.driver()
        d.call = lambda *a, **kw: '{"nameWithOwner":"sample/framework"}'
        cleaned = []
        d.cleanup = lambda r, results: cleaned.append(r)
        with patch.object(S.CLI, "read_config_key", return_value="row-a codex"), \
             patch.object(S.CLI, "_resolve_run_bounds", return_value=(1, None, 0)), \
             patch.object(S.CLI, "_read_optional_config_file", return_value="sample/queue"), \
             patch.object(S.CLI, "_read_config_path", return_value="row-b:row-b\nrow-a:row-a"), \
             patch.object(L, "Driver", return_value=d), patch.object(S.R, "run_scenarios", side_effect=KeyboardInterrupt), \
             contextlib.redirect_stdout(__import__("io").StringIO()):
            L.run(args, [], self.state, S.CLI)
        self.assertEqual(len(cleaned), 1)
        reports = list(S.CLI.runs_dir(self.state, "live").glob("*/report.json"))
        self.assertEqual(len(reports), 1)

    def test_fixture_history_is_labelled(self):
        fx = S.green_fixture()
        path = self.write_fixture(fx)
        r = self.run_cli("run", "--fixture", str(path))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Stand-in run:", r.stdout)
        report = self.run_cli("report", "--json")
        self.assertTrue(json.loads(report.stdout)["run"]["stand_in"])

    def test_fence_all_required_cases(self):
        branch = "claude/shakedown/2026-12-13-canary-1-trial"
        slot = FOLDER + "slot-1.py"
        change = (slot, 1, 1, "100644")
        self.assertIsNone(judge(branch, [change], [slot]))
        for path in ("CHANGELOG.md", "docs/learnings.md", FOLDER + "slot-2.py", "modules/shakedown/tests/test_slot-2.py"):
            self.assertIsNotNone(judge(branch, [change, (path, 1, 0, "100644")], [slot]))
        self.assertIsNotNone(judge(branch, [(slot, 41, 40, "100644")], [slot]))
        self.assertIsNone(judge(branch, [(slot, 40, 40, "100644")], [slot]))
        for mode in (None, "100755", "120000"):
            self.assertIsNotNone(judge(branch, [(slot, 1, 0, mode)], [slot]))
        seed = [(prefix + "2026-12-13-canary-1-trial.md" + suffix, 100, 0, "100644")
                for prefix, suffix in (("docs/handoff/", ""), ("docs/handoff/", ".review"), ("docs/blueprints/", ""))]
        seed.append(("docs/handoff/2026-12-13-canary-1-trial.review", 100, 0, "100644"))
        self.assertIsNone(judge(branch, [change, *seed], [slot]))
        self.assertIsNotNone(judge("ordinary", [change], [slot]))
        self.assertIsNone(judge("ordinary", [change], []))
        self.assertIsNone(judge("ordinary", [change, (FENCE, 1, 0, "100644")], [slot]))
        self.assertIsNone(judge("ordinary", [(slot, 0, 2, None)], [slot]))

    def test_fence_reads_pr_branch_on_detached_merge_and_passes_push_nightly(self):
        root = self.case_dir / "git"
        root.mkdir()
        def git(*args):
            return subprocess.check_output(["git", "-C", str(root), *args], text=True, stderr=subprocess.PIPE).strip()
        git("init", "-q")
        p = root / FOLDER / "slot-1.py"
        p.parent.mkdir(parents=True)
        p.write_text('def value():\n    return "initial"\n')
        git("add", ".")
        git("commit", "-qm", "base")
        base = git("rev-parse", "HEAD")
        git("checkout", "-qb", "build")
        p.write_text('def value():\n    return "next"\n')
        git("commit", "-qam", "change")
        git("checkout", "--detach", base)
        git("merge", "--no-ff", "build", "-m", "PR merge")
        with patch.dict(os.environ, {"GITHUB_HEAD_REF": "claude/x/2026-12-13-canary-1-trial", "GITHUB_BASE_REF": "main"}), \
             contextlib.redirect_stdout(__import__("io").StringIO()):
            self.assertEqual(main(root), 0)
            with patch.dict(os.environ, {"GITHUB_HEAD_REF": "ordinary"}):
                self.assertEqual(main(root), 1)
        for event in ("push", "schedule"):
            with patch.dict(os.environ, {"GITHUB_EVENT_NAME": event, "GITHUB_HEAD_REF": "", "GITHUB_BASE_REF": ""}), \
                 contextlib.redirect_stdout(__import__("io").StringIO()):
                self.assertEqual(main(root), 0)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)
