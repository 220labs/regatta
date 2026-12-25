"""Role table regressions, loaded by test_vendor.sh through test_vendor.py; no live CLI calls."""
import copy
import contextlib
import datetime
import io
import json
import os
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import vendorlib as v


class RoleShapeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.gate = v.buildercoin.role_gate()
        self.shipped = v.HERE.parent / "settings/models.json"
        self.data = json.loads(self.shipped.read_text())
        self.table = self.root / "models.json"
        self.table.write_text(json.dumps(self.data))

    def resolve(self, site="vendor.review", builder="codex", providers=("codex", "antigravity", "claude"), **kw):
        return self.gate.resolve_role(site, builder, table=str(self.table), installed=lambda p: p in providers, **kw)

    def test_shipped_models_and_all_drawn_arms_unchanged(self):
        expected = [("opus", "high"), ("sonnet", "high"),
                    ("gemini-4-argon-high", "high"), ("gpt-6.1-sol", "xhigh"), ("gpt-6.1-sol", "high"),
                    ("gemini-4-carbon-high", "high"), ("gemini-4-neon-high", "high"),
                    ("gemini-4-hydrogen-high", "high"), ("gemini-4-hydrogen-xhigh", "xhigh"),
                    ("opus", "xhigh"), ("gemini-4-neon-xhigh", "xhigh")]
        with patch.object(self.gate, "module_table", return_value=str(self.table)):
            for i, (identity, want) in enumerate(zip(v.buildercoin.ARMS, expected)):
                row = v.buildercoin.arm_of("%s:%d:2099-01-01:0" % (identity[0], i))
                self.assertEqual((row["model"], row["effort"]), want)
                self.assertEqual(row["agent"], identity[3])
            self.assertEqual(v.model_for("codex"), "gpt-6.1-sol")
            self.assertEqual(v.model_for("antigravity"), "gemini-4-neon-high")
        self.assertEqual(self.resolve()["provider"], "antigravity")
        self.assertEqual(self.resolve(builder="antigravity")["provider"], "codex")

    def test_every_role_falls_back_to_each_single_vendor(self):
        for site in self.data["sites"]:
            for provider in ("codex", "antigravity", "claude"):
                with self.subTest(site=site, provider=provider):
                    row = self.resolve(site, provider, (provider,))
                    self.assertEqual((row["provider"], row["fallback"]), (provider, "same"))
        self.assertEqual(self.resolve("vendor.rebuild")["provider"], "codex")

    def test_off_spent_and_missing_providers_are_skipped(self):
        row = self.data["sites"]["vendor.review"]
        row["shapes"]["antigravity"] = "off"
        self.table.write_text(json.dumps(self.data))
        self.assertEqual(self.resolve()["provider"], "claude")
        self.assertEqual(self.resolve(limits=lambda p: p != "claude")["fallback"], "same")
        with self.assertRaises(self.gate.GateOff):
            self.resolve(limits=lambda p: False)
        with self.assertRaises(self.gate.GateOff):
            self.resolve(providers=())
        row["provider"] = "off"
        self.table.write_text(json.dumps(self.data))
        with self.assertRaises(self.gate.GateOff):
            self.resolve()
        row["when_off"] = "skip"
        self.assertTrue(self.gate.validate(self.data), "a role takes no skip: its callers need a shape")

    def test_gate_check_show_set_overrides_and_whole_config_table(self):
        g = self.gate
        with patch.dict(os.environ, GATE_TABLE=str(self.table)), patch.object(g, "module_tables", return_value={}), \
                patch("sys.stdout", new_callable=io.StringIO):
            self.assertEqual(g.main(["check"]), 0)
            self.assertEqual(g.main(["show"]), 0)
            self.assertEqual(g.main(["set", "vendor.review", "prefer=same"]), 0)
        self.assertEqual(self.resolve()["fallback"], "same")
        shape = {"codex": {"model": "fixture", "effort": "low"}}
        with patch.dict(os.environ, GATE_VENDOR_REVIEW_SHAPES=json.dumps(shape)):
            self.assertEqual(self.resolve()["model"], "fixture")
        with patch.dict(os.environ, REGATTA_CONFIG=str(self.root)):
            target = self.root / "wharf-runs/models.json"
            target.parent.mkdir()
            target.write_text(json.dumps({"sites": {"vendor.review": self.data["sites"]["vendor.review"]}}))
            self.assertEqual(g.module_table("wharf-runs"), str(target))
            with self.assertRaises(g.GateError):
                g.resolve_role("vendor.rebuild", "codex", table=g.module_table("wharf-runs"))
            # gate check refuses a config table that drops a shipped role site or a build arm (buildercoin's readers
            # would fail on every word), and passes one that keeps them all
            shipped_dir = {"wharf-runs": str(v.HERE.parent)}
            with patch.object(g, "_module_dirs", return_value=shipped_dir), \
                    patch.object(g, "module_tables", return_value={"wharf-runs": str(target)}), \
                    patch.dict(os.environ, GATE_TABLE=str(self.table)), \
                    patch("sys.stdout", new_callable=io.StringIO), patch("sys.stderr", new_callable=io.StringIO) as err:
                self.assertEqual(g.main(["check"]), 1)
                self.assertIn("role site vendor.build is missing", err.getvalue())
                armless = copy.deepcopy(self.data)
                del armless["sites"]["vendor.build"]["arms"]["gpt-big"]
                target.write_text(json.dumps(armless))
                self.assertEqual(g.main(["check"]), 1)
                self.assertIn("vendor.build.arms.gpt-big is missing", err.getvalue())
                # an ordinary row in a role's place keeps no role: its readers would refuse it at run time
                plain = copy.deepcopy(self.data)
                plain["sites"]["vendor.review"] = {"kind": "review", "provider": "claude", "model": "opus", "effort": "high"}
                target.write_text(json.dumps(plain))
                err.truncate(0)
                err.seek(0)
                self.assertEqual(g.main(["check"]), 1)
                self.assertIn("role site vendor.review is missing", err.getvalue())
                target.write_text(json.dumps(self.data))
                self.assertEqual(g.main(["check"]), 0)
        for field, value in (("prefer", "any"), ("shapes", []), ("shapes", {"unknown": "off"}),
                             ("shapes", {"codex": {"model": "x", "effort": "unknown"}}), ("arms", [])):
            bad = copy.deepcopy(self.data)
            bad["sites"]["vendor.review"][field] = value
            self.assertTrue(g.validate(bad), (field, value))

    def test_vendor_resolver_checks_real_limits_and_keeps_same_builder_model(self):
        with patch.object(self.gate, "module_table", return_value=str(self.table)), \
                patch.object(v, "features_here", return_value={"codex", "agy"}), \
                patch.object(v, "login_env", side_effect=lambda *a: contextlib.nullcontext()), \
                patch.object(v.shutil, "which", side_effect=lambda p: p), \
                patch.object(v, "limits_gate") as limits:
            def spent(provider, wt):
                if provider == "antigravity":
                    raise v.LimitStop("spent")
            limits.side_effect = spent
            role = v.resolve_role("vendor.review", "codex", self.root, builder_shape={"model": "fixture-build"})
            self.assertEqual((role["provider"], role["fallback"], role["model"]), ("codex", "same", "fixture-build"))
            self.assertEqual(v.reviewer_cli("codex", self.root), "codex")
            # every provider spent, the builder's own included: its own wait, class kept (the run ends `limit`)
            for stop in (v.LimitStop("all spent"), v.OwnerUnsure("unsure"), v.HostNotReady("not here")):
                limits.side_effect = stop
                with self.subTest(stop=type(stop).__name__), self.assertRaises(type(stop)) as cm:
                    v.resolve_role("vendor.review", "codex", self.root)
                self.assertIs(cm.exception, stop)
            # a plain hold of the builder's (a fence) stays a hold, and a live resolve needs its worktree
            limits.side_effect = v.Held("held: fence")
            with self.assertRaises(v.Held) as cm:
                v.resolve_role("vendor.review", "codex", self.root)
            self.assertNotIsInstance(cm.exception, v.LimitStop)
            self.assertTrue(str(cm.exception).startswith("held"), str(cm.exception))
            # the builder's own plain refusal is judged as a pre-flight's: a host fault waits for another host
            limits.side_effect = v.Refused("codex limits did not answer")
            with self.assertRaises(v.HostNotReady):
                v.resolve_role("vendor.review", "codex", self.root)
            with self.assertRaises(v.Refused):
                v.resolve_role("vendor.review", "codex")
            # the builder's own review shape off: never judged, so the other reviewer's limit is the wait, never a hold
            self.data["sites"]["vendor.review"]["shapes"]["codex"] = "off"
            self.table.write_text(json.dumps(self.data))
            for stop in (v.LimitStop("spent"), v.OwnerUnsure("unsure"), v.HostNotReady("not here")):
                limits.side_effect = stop
                with self.subTest(off="codex", stop=type(stop).__name__), self.assertRaises(type(stop)) as cm:
                    v.resolve_role("vendor.review", "codex", self.root)
                self.assertIs(cm.exception, stop)
            limits.side_effect = v.Held("held: fence")
            with self.assertRaises(v.Held) as cm:
                v.resolve_role("vendor.review", "codex", self.root)
            self.assertNotIsInstance(cm.exception, v.LimitStop)
            self.data["sites"]["vendor.review"]["shapes"]["codex"] = {"model": "gpt-6.1-sol", "effort": "high"}
            self.table.write_text(json.dumps(self.data))
        # the builder's own CLI needs no feature line at review: its build's pre-flight proved it
        with patch.object(self.gate, "module_table", return_value=str(self.table)), \
                patch.object(v, "features_here", return_value=set()), \
                patch.object(v, "login_env", side_effect=lambda *a: contextlib.nullcontext()), \
                patch.object(v, "limits_gate"):
            self.assertEqual(v.resolve_role("vendor.review", "antigravity", self.root)["fallback"], "same")

    def test_a_preflight_with_no_model_never_raises_for_a_switch_or_a_torn_table(self):
        defaults = {"codex": v.MODEL, "antigravity": v.agybuild.MODEL}
        with patch.object(self.gate, "module_table", return_value=str(self.table)), \
                patch.object(v, "login_env", side_effect=lambda *a: contextlib.nullcontext()):
            for cli, default in defaults.items():
                data = copy.deepcopy(self.data)
                shapes = {site: data["sites"][site]["shapes"] for site in ("vendor.review", "vendor.build")}
                shapes["vendor.review"][cli] = {"model": "review-model", "effort": "high"}
                shapes["vendor.build"][cli] = {"model": "build-model", "effort": "high"}
                for off, want in ((None, "review-model"), ("vendor.review", "build-model"), ("vendor.build", default)):
                    if off:
                        shapes[off][cli] = "off"
                    self.table.write_text(json.dumps(data))
                    with self.subTest(cli=cli, off=off):
                        self.assertEqual(v.preflight_model(cli), want)
                        self.assertIsInstance(v.preflight(cli, check_feature=False), str)
            self.table.write_text("{")
            for cli in defaults:
                with self.subTest(cli=cli, table="torn"):
                    self.assertIn("role table does not read", v.preflight(cli, check_feature=False))

    def test_an_arm_whose_role_table_does_not_answer_blames_the_row_never_the_vendor(self):
        c = v.buildercoin
        argv = ["arm", "gpt-big:3:2099-01-01:0", "--repo", str(self.root)]
        lacks = copy.deepcopy(self.data)
        del lacks["sites"]["vendor.build"]["arms"]["gpt-big"]
        with patch.object(self.gate, "module_table", return_value=str(self.table)):
            for name, text in (("torn", "{"), ("no such arm", json.dumps(lacks))):
                self.table.write_text(text)
                for builder, want in ((True, c.ARM_UNREAD), (False, 1)):
                    with self.subTest(table=name, builder=builder), patch.object(c, "builder_row", return_value=builder), \
                            contextlib.redirect_stdout(io.StringIO()) as said:
                        self.assertEqual(c.main(argv), want)
                    self.assertIn("role table does not answer", said.getvalue())

    def test_each_non_build_role_turn_is_fresh_and_carries_instructions_and_receipt(self):
        for site in self.data["sites"]:
            if site == "vendor.build":
                continue
            for provider in ("codex", "antigravity"):
                row = self.resolve(site, provider, (provider,))
                with patch.object(v, "turn", side_effect=lambda *a, **kw: {"effort": kw["effort"]}) as turn:
                    for _ in range(2):
                        result = v.role_turn(row, self.root, "see-role\n\nBrief, diff and findings.")
                        self.assertEqual(result["role"], row)
                    self.assertEqual(turn.call_count, 2)

                    for call in turn.call_args_list:
                        self.assertIsNone(call.kwargs["conversation"])
                        stranger = "you did not write this; judge it as a stranger would" in call.args[2]
                        # judging roles alone: a rebuild on its own vendor is its preferred road, not a fallback
                        self.assertEqual(stranger, site != "vendor.rebuild", site)
                        self.assertTrue(call.args[2].startswith("see-role\n"))
                        self.assertIn((v.HERE.parent / "prompts" / (site.split(".")[1] + ".md")).read_text(), call.args[2])
                    with self.assertRaises(v.Refused):
                        v.role_turn(row, self.root, "prompt", conversation="old-thread")
                    self.assertEqual(turn.call_count, 2)

    def test_receipt_names_the_actual_antigravity_model_and_effort(self):
        row = self.resolve(builder="antigravity", providers=("antigravity",))
        with patch.object(v, "turn", return_value={"effort": "xhigh"}):
            result = v.role_turn(row, self.root, "see-role\nBrief", effort="xhigh")
        self.assertEqual(result["role"]["model"], "gemini-4-neon-xhigh")
        self.assertEqual(result["role"]["effort"], "xhigh")

    def test_disabled_build_provider_is_never_drawn_or_retained(self):
        c = v.buildercoin
        self.data["sites"]["vendor.build"]["shapes"]["codex"] = "off"
        self.table.write_text(json.dumps(self.data))
        weights = tuple(1 if i in (3, 6) else 0 for i in range(len(c.ARMS)))
        word = "gpt-big:3:2099-01-01:0"
        with patch.object(self.gate, "module_table", return_value=str(self.table)), \
                patch.object(c, "rotation_window", return_value=(datetime.date(2099, 1, 1), "on")), \
                patch.object(c, "rotation_gate", return_value=(None, {})), \
                patch.object(c, "_read_odds", return_value=(weights, "fixture", "fixture")), \
                patch.object(c, "road_weights", side_effect=lambda w, *a: w), \
                patch.object(c, "builder_host", return_value=("buildbox", None, False)), \
                patch.object(c, "steer_weights", return_value=({}, "off", "")), \
                patch.object(c, "step_arm", return_value=({"word": word, "session": "first"}, "")), \
                patch.dict(os.environ, DISPATCH_COIN="3"):
            drawn, _, _ = c.draw(str(self.root))
            self.assertTrue(drawn.startswith("neon-high:6:"), drawn)
            drawn, step, _ = c.draw(str(self.root), branch="build")
            self.assertTrue(drawn.startswith("neon-high:6:"), drawn)
            self.assertEqual(step, "redrawn:odds0")
            # A history row stays readable so its disabled arm can be rejected deliberately.
            self.assertEqual(c.row_word(dict(coin=3, arm="gpt-big", until="2099-01-01", forced=False)), word)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(c.main(["need", word]), c.ARM_OWED)
                self.assertEqual(c.main(["arm", word, "--repo", str(self.root)]), c.ARM_OFF)
            # Only disabled vendors weighed, Claude on: the roll is off and today's builder runs (no refusal, no word).
            with patch.object(c, "_read_odds", return_value=(tuple(1 if i == 3 else 0 for i in range(len(c.ARMS))),
                                                           "fixture", "fixture")):
                with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                    self.assertEqual(c.main(["draw", str(self.root)]), 0)
                self.assertEqual(out.getvalue(), "")
                self.assertIn("every weighted build provider is disabled", err.getvalue())
            # the owed sweep reads that why as firm: today's builder, never a mark carded as stuck
            self.assertTrue(c.draw_firm("builder rotation off:" + c.ROTATION_OFF_DISABLED))
            # Filtering happens after the size weights: a disabled provider may be the size's only eligible arm.
            codex_only = tuple(1 if i == 3 else 0 for i in range(len(c.ARMS)))
            with patch.object(c, "sized_weights", return_value=codex_only):
                with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(c.main(["draw", str(self.root), "--brief-class", "gpt-mid"]), 0)
                self.assertEqual(out.getvalue(), "")
            # The fallback word reads identity only: a disabled vendor arm still names its Opus fallback.
            self.assertEqual(c.fallback_word(word), "opus-high:3:2099-01-01:0")

    def test_disabled_provider_is_judged_after_road_and_confidential_filters(self):
        c = v.buildercoin
        weights = tuple(1 if i in (0, 3) else 0 for i in range(len(c.ARMS)))
        for confidential in (True, False):
            with self.subTest(confidential=confidential), \
                    patch.object(self.gate, "module_table", return_value=str(self.table)), \
                    patch.object(c, "rotation_window", return_value=(datetime.date(2099, 1, 1), "on")), \
                    patch.object(c, "rotation_gate", return_value=(None, {"confidential": confidential})), \
                    patch.object(c, "_read_odds", return_value=(weights, "fixture", "fixture")), \
                    patch.object(c, "has_road", side_effect=lambda p, *a: confidential or p == "claude"), \
                    patch.object(c, "steer_weights", return_value=({}, "off", "")), \
                    patch.dict(os.environ, DISPATCH_COIN="0"):
                self.data["sites"]["vendor.build"]["shapes"]["claude"] = "off"
                self.table.write_text(json.dumps(self.data))
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(c.main(["draw", str(self.root)]), c.ARM_OWED)
                self.assertIn("every weighted build provider is off", out.getvalue())
                self.data["sites"]["vendor.build"]["shapes"]["claude"] = {"model": "claude-opus-5-5", "effort": "high"}
                self.table.write_text(json.dumps(self.data))
                word, _, _ = c.draw(str(self.root))
                self.assertTrue(word.startswith("opus-high:0:"), word)

    def test_dispatch_refuses_unclaimed_carried_disabled_arm_before_claude_fallback(self):
        self.data["sites"]["vendor.build"]["shapes"]["codex"] = "off"
        config = self.root / "config"
        table = config / "wharf-runs/models.json"
        table.parent.mkdir(parents=True)
        table.write_text(json.dumps(self.data))
        source = (v.HERE / "dispatch").read_text()
        start = source.index('if [ -n "$arm_word" ] && [ "$start$probe$cancel" = 000 ]')
        block = source[start:source.index('# Drawn vendor arms', start)]
        setup = ('start=0; probe=0; cancel=0; model=opus; effort=high; needs=""; '
                 'on_coin=1; brief_read=1; model_given=0; effort_given=0; fired=0\n'
                 'queue_on() { return 1; }\n')
        env = dict(os.environ, REGATTA_CONFIG=str(config), here=str(v.HERE.parent),
                   arm_word="gpt-big:3:2099-01-01:0", fromq="")
        run = subprocess.run(["bash", "-c", setup + block + '\nprintf "CLAUDE_STARTED"\n'],
                             env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, v.buildercoin.ARM_OWED, run.stdout + run.stderr)
        self.assertIn("refused for now", run.stderr)
        self.assertNotIn("CLAUDE_STARTED", run.stdout)

    def test_keeps_checks_size_identity_even_when_claude_is_disabled(self):
        c = v.buildercoin
        self.data["sites"]["vendor.build"]["shapes"]["claude"] = "off"
        self.table.write_text(json.dumps(self.data))
        with patch.object(self.gate, "module_table", return_value=str(self.table)), \
                patch.object(c, "size_odds", side_effect=lambda size: (c.size_default(size), "default")):
            for name, coin in (("opus-high", 0), ("sonnet-high", 1), ("opus-xhigh", 9)):
                word = "%s:%d:2099-01-01:0" % (name, coin)
                for size in ("gpt-big", "gpt-mid"):
                    with self.subTest(word=word, size=size), contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(c.main(["keeps", word, size]), 0 if c.sized_keeps(coin, size) else 1)
                        self.assertEqual(c.main(["arm", word, "--repo", str(self.root)]), c.ARM_OFF)

    def test_fired_disabled_arm_removes_job_before_bootout_and_refusal(self):
        config = self.root / "config"
        table = config / "wharf-runs/models.json"
        table.parent.mkdir(parents=True)
        source = (v.HERE / "dispatch").read_text()
        start = source.index('if [ -n "$arm_word" ] && [ "$start$probe$cancel" = 000 ]')
        block = source[start:source.index('# Drawn vendor arms', start)]
        setup = '''
set -u
start=0; probe=0; cancel=0; model=opus; effort=high; needs=""; arm_step=""
on_coin=1; brief_read=1; model_given=0; effort_given=0; fired=1; LC=launcher; DOM=fixture
queue_on() { return 1; }
rm_job() { rm -f "$PROBE_ROOT/job.plist"; }
attempt_early() { echo "RECEIPT $*"; }
launcher() {
  [ ! -e "$PROBE_ROOT/job.plist" ] || exit 99
  printf '%s\n' "$*" > "$PROBE_ROOT/bootout"
}
'''
        for provider, word in (("claude", "opus-high:0"), ("claude", "sonnet-high:1"),
                               ("claude", "opus-xhigh:9"), ("codex", "gpt-big:3"),
                               ("antigravity", "neon-high:6")):
            for enabled in (False, True):
                with self.subTest(word=word, enabled=enabled):
                    data = copy.deepcopy(self.data)
                    if not enabled:
                        data["sites"]["vendor.build"]["shapes"][provider] = "off"
                    table.write_text(json.dumps(data))
                    (self.root / "job.plist").touch()
                    (self.root / "bootout").unlink(missing_ok=True)
                    env = dict(os.environ, REGATTA_CONFIG=str(config), here=str(v.HERE.parent),
                               arm_word=word + ":2099-01-01:0", fromq="", PROBE_ROOT=str(self.root),
                               DISPATCH_LABEL="fixture")
                    run = subprocess.run(["bash", "-c", setup + block + '\necho NEEDS_PASSED\n'],
                                         env=env, capture_output=True, text=True, timeout=60)
                    # no queue home: nothing fires it again, so refused for good (never the waiting words)
                    self.assertEqual(run.returncode, 0 if enabled else 2, run.stdout + run.stderr)
                    self.assertEqual("NEEDS_PASSED" in run.stdout, enabled)
                    self.assertEqual((self.root / "job.plist").exists(), enabled)
                    if not enabled:
                        self.assertEqual((self.root / "bootout").read_text().strip(), "bootout fixture/fixture")
                        self.assertIn("FAILED: refused for good", run.stderr)
                        self.assertNotIn("waits for a run to end", run.stderr)
                        self.assertIn("RECEIPT job refused-for-good", run.stdout)   # its try's receipts (queue-root-cause S18)
                    if provider == "claude" and not enabled:
                        # with a queue home it goes in with its word: its claim hands it back owed for a re-draw
                        (self.root / "job.plist").touch()
                        queued = setup.replace("queue_on() { return 1; }", "queue_on() { return 0; }")
                        run = subprocess.run(["bash", "-c", queued + block + '\necho NEEDS_PASSED "$arm_word"\n'],
                                             env=env, capture_output=True, text=True, timeout=60)
                        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                        self.assertIn("NEEDS_PASSED " + env["arm_word"], run.stdout)
                        self.assertIn("queued, its claim hands it back owed", run.stderr)
                        self.assertTrue((self.root / "job.plist").exists())

    def dispatch_fire_fixture(self):
        config = self.root / "config"
        table = config / "wharf-runs/models.json"
        table.parent.mkdir(parents=True)
        source = (v.HERE / "dispatch").read_text()

        def block(start, end):
            first = source.index(start)
            return source[first:source.index(end, first)]

        need = block('if [ -n "$arm_word" ] && [ "$start$probe$cancel" = 000 ]', '# Drawn vendor arms')
        functions = (block('arm_keep_gpt() {', '# arm_row:') +
                     block('vendor_pending() {', '\n}\n') + '\n}\n' +
                     block('arm_redraw() {', '# An agy pre-flight') +
                     block('cleanup() {', 'qlog0=0; [ -f'))
        fire = block('  vendor_fire=0; vendor_kind=codex', '  # run_vendor fell back to Claude')
        queue = self.root / "queue.py"
        queue.write_text('import json, os, sys\nfrom pathlib import Path\n'
                         'root = Path(os.environ["PROBE_ROOT"])\n'
                         'with (root / "calls").open("a") as f: f.write(json.dumps(sys.argv[1:]) + "\\n")\n'
                         'if sys.argv[1] == "vendor-fallback" and os.environ["QUEUE_REFUSE"] == "1": sys.exit(1)\n'
                         '(root / "reservation").unlink()\n')
        setup = '''
set -u
start=0; probe=0; cancel=0; model=opus; effort=high; needs=""; arm_need=""; arm_step=""
on_coin=1; brief_read=1; model_given=0; effort_given=0; fired=1; gpt_size="${BRIEF_SIZE:-}"; rotates="$gpt_size"
fromq=claimed; landq=""; dry=0; harness=""; tier=""; vendor_cancel_why=""; remedy_code=""
core="$here/../regatta/hooks"
qdone=0; qsig=""; qnoclaim=""; qchain=""; bm_tip=""; qcls=""; qcode=""; qwait=""; qfailwhy=""
qlog0=0; log="$PROBE_ROOT/log"; qctx=(--host buildbox); DOM=fixture; LC=true
repo="$PROBE_ROOT"; wt="$repo"; self_host=buildbox
queue_on() { return 1; }
queue_claim() { :; }
queue_refused() { return 1; }
set_fail_class() { qcls="$1"; qcode="$2"; }
q_done() { qdone=1; }
drop_lock() { :; }
rm_job() { rm -f "$PROBE_ROOT/job.plist"; }
landq_unclassed() { :; }
qfc_build() { qfc_args=(--cls "$qcls" --code "$qcode"); }
stored_vendor() { :; }
vendor_model_default() { :; }
run_vendor() { echo CLI_STARTED; exit 99; }
'''
        return config, table, queue, setup + functions, need, fire

    def test_claimed_disabled_providers_settle_owed_and_cleanup_before_any_cli(self):
        config, table, queue, setup, need, fire = self.dispatch_fire_fixture()
        for provider in ("codex", "antigravity", "claude"):
            self.data["sites"]["vendor.build"]["shapes"][provider] = "off"
        table.write_text(json.dumps(self.data))
        cases = [("gpt-big:3", ""), ("neon-high:6", ""), ("opus-high:0", ""),
                 ("opus-high:0", "gpt-mid"), ("sonnet-high:1", "gpt-mid"),
                 ("opus-high:0", "gpt-big"), ("opus-xhigh:9", "gpt-big"), ("sonnet-high:1", "gpt-big")]
        for word, size in cases:
            for refused in (False, True):
                with self.subTest(word=word, size=size, refused=refused):
                    (self.root / "calls").write_text("")
                    (self.root / "reservation").touch()
                    (self.root / "job.plist").touch()
                    env = dict(os.environ, REGATTA_CONFIG=str(config), here=str(v.HERE.parent),
                               arm_word=word + ":2099-01-01:0", PROBE_ROOT=str(self.root), Q=str(queue),
                               DISPATCH_LABEL="fixture", QUEUE_REFUSE=str(int(refused)), BRIEF_SIZE=size)
                    # Preserve the real order: carried-needs validation precedes the EXIT trap and the fire block.
                    script = setup + need + '\ntrap cleanup EXIT\n' + fire + '\necho CLI_STARTED\nexit 99\n'
                    run = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, timeout=60)
                    self.assertEqual(run.returncode, int(refused), run.stdout + run.stderr)
                    self.assertNotIn("CLI_STARTED", run.stdout)
                    calls = [json.loads(line) for line in (self.root / "calls").read_text().splitlines()]
                    self.assertEqual([args[0] for args in calls], ["vendor-fallback", "failed"] if refused else ["vendor-fallback"])
                    self.assertEqual(calls[0][calls[0].index("--arm-dead") + 1], env["arm_word"])
                    self.assertEqual(calls[0][calls[0].index("--arm-road") + 1], "owed")
                    for args in calls:
                        self.assertEqual(args[args.index("--host") + 1], "buildbox")
                    if refused:
                        self.assertEqual(calls[1][calls[1].index("--cls") + 1], "wait")
                        self.assertEqual(calls[1][calls[1].index("--code") + 1], "arm-redrawn")
                    self.assertFalse((self.root / "reservation").exists())
                    self.assertFalse((self.root / "job.plist").exists())

    def test_claimed_disabled_vendor_arm_with_answers_waiting_takes_the_claude_road(self):
        # stored_vendor runs before the off arm's owed hand-back: answers waiting keep the fallback road, no re-draw
        config, table, queue, setup, need, fire = self.dispatch_fire_fixture()
        self.data["sites"]["vendor.build"]["shapes"]["codex"] = "off"
        table.write_text(json.dumps(self.data))
        (self.root / "calls").write_text("")
        (self.root / "reservation").touch()
        (self.root / "job.plist").touch()
        answers = setup.replace("stored_vendor() { :; }",
                                'stored_vendor() { vendor_cancelled=1; vendor_cancel_why="answers wait for this branch"; }')
        env = dict(os.environ, REGATTA_CONFIG=str(config), here=str(v.HERE.parent),
                   arm_word="gpt-big:3:2099-01-01:0", PROBE_ROOT=str(self.root), Q=str(queue),
                   DISPATCH_LABEL="fixture", QUEUE_REFUSE="0", BRIEF_SIZE="")
        script = answers + need + '\ntrap cleanup EXIT\n' + fire + '\necho CLAUDE_GATE_PASSED\nexit 98\n'
        run = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 99, run.stdout + run.stderr)
        self.assertIn("CLI_STARTED", run.stdout)
        calls = [json.loads(x)[0] for x in (self.root / "calls").read_text().splitlines()]
        self.assertNotIn("vendor-fallback", calls, "no owed hand-back while answers wait")
        self.assertNotIn("redraw", calls)

    def test_one_shot_disabled_after_early_check_refuses_and_cleans_up(self):
        config, table, queue, setup, need, fire = self.dispatch_fire_fixture()
        switch = self.root / "disable.py"
        switch.write_text('import json, sys\nfrom pathlib import Path\n'
                          'p = Path(sys.argv[1]); data = json.loads(p.read_text())\n'
                          'data["sites"]["vendor.build"]["shapes"][sys.argv[2]] = "off"\n'
                          'p.write_text(json.dumps(data))\n')
        for provider, word in (("claude", "opus-high:0"), ("codex", "gpt-big:3"),
                               ("antigravity", "neon-high:6")):
            for disabled in (False, True):
                with self.subTest(provider=provider, disabled=disabled):
                    self.one_shot_provider_case(config, table, queue, setup, need, fire, provider, word, disabled)

    def one_shot_provider_case(self, config, table, queue, setup, need, fire, provider, word, disabled):
        table.write_text(json.dumps(self.data))
        (self.root / "calls").write_text("")
        (self.root / "job.plist").touch()
        env = dict(os.environ, REGATTA_CONFIG=str(config), here=str(v.HERE.parent),
                   arm_word=word + ":2099-01-01:0", PROBE_ROOT=str(self.root), Q=str(queue),
                   DISPATCH_LABEL="fixture", QUEUE_REFUSE="0", BRIEF_SIZE="")
        late = ('\npython3 "$PROBE_ROOT/disable.py" "$REGATTA_CONFIG/wharf-runs/models.json" ' + provider + '\n'
                if disabled else "")
        script = setup + '\nfromq=""\n' + need + '\ntrap cleanup EXIT\n' + late + fire + '\necho CLI_STARTED\nexit 99\n'
        run = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, timeout=60)
        # a one-shot switched off after its early check is refused for good, a Claude one too: nothing fires it again
        self.assertEqual(run.returncode, 2 if disabled else 99, run.stdout + run.stderr)
        if disabled:
            self.assertIn("FAILED: refused for good", run.stdout + run.stderr)
        self.assertEqual("CLI_STARTED" in run.stdout, not disabled)
        self.assertFalse((self.root / "job.plist").exists())
        self.assertEqual((self.root / "calls").read_text(), "")

    def test_final_provider_gate_reads_shapes_with_an_incomplete_overlay(self):
        config, table, _, setup, _, _ = self.dispatch_fire_fixture()
        (config / "regatta").mkdir()
        (config / "regatta/overlay").write_text(str(self.root / "overlay"))
        for disabled in (False, True):
            data = copy.deepcopy(self.data)
            if disabled:
                data["sites"]["vendor.build"]["shapes"]["claude"] = "off"
            table.write_text(json.dumps(data))
            env = dict(os.environ, REGATTA_CONFIG=str(config), here=str(v.HERE.parent), PROBE_ROOT=str(self.root))
            script = setup + '\nfromq=""; arm_was=""\nclaude_build_gate\necho CLI_STARTED\n'
            run = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, timeout=60)
            with self.subTest(disabled=disabled):
                self.assertEqual(run.returncode, 2 if disabled else 0, run.stdout + run.stderr)
                self.assertEqual("CLI_STARTED" in run.stdout, not disabled)

    def test_merge_judge_uses_its_review_shape_when_its_build_shape_is_off(self):
        judges = {"codex": (("antigravity", None),), "antigravity": (("codex", None),)}
        for resolver, judge in (("codex", "antigravity"), ("antigravity", "codex")):
            data = copy.deepcopy(self.data)
            data["sites"]["vendor.build"]["shapes"][judge] = "off"
            data["sites"]["vendor.review"]["shapes"][judge] = {"model": "fixture-judge", "effort": "low"}
            self.table.write_text(json.dumps(data))
            with self.subTest(judge=judge), patch.object(self.gate, "module_table", return_value=str(self.table)):
                self.assertEqual(v.merge_judge_for(resolver, None, True, judges, "sonnet", {"codex", "agy"}),
                                 (judge, "fixture-judge", None))
                self.assertEqual(v.merge_judge_for(resolver, None, True, {resolver: ((judge, "explicit"),)},
                                                  "sonnet", {"codex", "agy"}), (judge, "explicit", None))

    def test_claude_road_merge_judge_never_reads_the_review_table(self):
        judges = {"claude": (("claude", "claude-opus-5-5"),)}
        for shapes in ({"claude": "off"}, None):
            data = copy.deepcopy(self.data)
            if shapes is None:
                del data["sites"]["vendor.review"]
            else:
                data["sites"]["vendor.review"]["shapes"].update(shapes)
            self.table.write_text(json.dumps(data))
            with self.subTest(shapes=shapes), patch.object(self.gate, "module_table", return_value=str(self.table)):
                self.assertEqual(v.merge_judge_for("codex", None, False, judges, "claude-sonnet-5-5", set()),
                                 ("claude", "claude-opus-5-5", None))

    def test_merge_judge_skips_undeclared_disabled_and_missing_review_providers(self):
        launcher = v.common.load_source("role_shapes_merge_judges", str(v.HERE / "run-vendor"))
        for cli, other, fallback in (("codex", "antigravity", "gpt-6.1-terra"),
                                     ("antigravity", "codex", "gemini-4-carbon-high")):
            for state in ("enabled", "off", "missing"):
                data = copy.deepcopy(self.data)
                shapes = data["sites"]["vendor.review"]["shapes"]
                if state == "off":
                    shapes[other] = "off"
                elif state == "missing":
                    del shapes[other]
                self.assertFalse(self.gate.validate(data))
                self.table.write_text(json.dumps(data))
                for both in (False, True):
                    features = {"codex", "agy"} if both else {v.CLIS[cli]}
                    want = ((other, shapes[other]["model"], None) if both and state == "enabled"
                            else (cli, fallback, None))
                    with self.subTest(cli=cli, state=state, both=both), \
                            patch.object(self.gate, "module_table", return_value=str(self.table)):
                        self.assertEqual(launcher.merge_judge_for(cli, None, True, features), want)
                        # An explicit judge model still cannot enable an off or absent provider.
                        if state != "enabled":
                            judges = {cli: ((other, "explicit"), (cli, fallback))}
                            self.assertEqual(v.merge_judge_for(cli, None, True, judges, "sonnet", features),
                                             (cli, fallback, None))

    def test_harness_defaults_resolve_build_shapes_before_preflight(self):
        config, table, queue, setup, _, fire = self.dispatch_fire_fixture()
        source = (v.HERE / "dispatch").read_text()
        start = source.index('  vendor_model_default() {')
        default = source[start:source.index('  if [ "$dry" = 1 ] && vendor_pending;', start)]
        for provider, harness in (("codex", "codex"), ("antigravity", "agy")):
            for state in ("shipped", "configured", "off", "missing"):
                data = copy.deepcopy(self.data)
                shapes = data["sites"]["vendor.build"]["shapes"]
                if state == "configured":
                    shapes[provider] = {"model": "fixture-build", "effort": "xhigh"}
                elif state == "off":
                    shapes[provider] = "off"
                elif state == "missing":
                    del shapes[provider]
                    arms = data["sites"]["vendor.build"]["arms"]
                    data["sites"]["vendor.build"]["arms"] = {k: a for k, a in arms.items() if a["provider"] != provider}
                self.assertFalse(self.gate.validate(data))
                table.write_text(json.dumps(data))
                for explicit_model, explicit_effort in ((False, False), (False, True), (True, False), (True, True)):
                    with self.subTest(provider=provider, state=state, model=explicit_model, effort=explicit_effort):
                        (self.root / "job.plist").touch()
                        (self.root / "calls").write_text("")
                        env = dict(os.environ, REGATTA_CONFIG=str(config), here=str(v.HERE.parent),
                                   arm_word="", PROBE_ROOT=str(self.root), Q=str(queue), DISPATCH_LABEL="fixture")
                        flags = ('\nfromq=""; harness=' + harness + '\n' +
                                 ('model_given=1; model=explicit\n' if explicit_model else '') +
                                 ('effort_given=1; effort=low\n' if explicit_effort else ''))
                        script = (setup + default + flags + '\ntrap cleanup EXIT\n' +
                                  'run_vendor() { printf "PREFLIGHT %s %s\\n" "$model" "$effort"; exit 99; }\n' + fire)
                        run = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, timeout=60)
                        allowed = explicit_model or state in ("shipped", "configured")
                        self.assertEqual(run.returncode, 99 if allowed else 2, run.stdout + run.stderr)
                        if allowed:
                            model = "explicit" if explicit_model else shapes[provider]["model"]
                            effort = "low" if explicit_effort else "high" if explicit_model else shapes[provider]["effort"]
                            self.assertIn("PREFLIGHT %s %s" % (model, effort), run.stdout)
                        else:
                            self.assertNotIn("PREFLIGHT", run.stdout)
                            self.assertIn("refused for good", run.stdout)
                        self.assertFalse((self.root / "job.plist").exists())
                        self.assertEqual((self.root / "calls").read_text(), "")

    def test_the_model_default_keeps_a_drawn_arms_model_and_tells_a_switch_from_a_torn_table(self):
        config, table, queue, setup, _, _ = self.dispatch_fire_fixture()
        source = (v.HERE / "dispatch").read_text()
        start = source.index('  vendor_model_default() {')
        default = source[start:source.index('  if [ "$dry" = 1 ] && vendor_pending;', start)]
        off = copy.deepcopy(self.data)
        off["sites"]["vendor.build"]["shapes"]["codex"] = "off"
        arm, agy_off = copy.deepcopy(self.data), copy.deepcopy(self.data)
        arm["sites"]["vendor.build"]["arms"]["hydrogen-high"].update(model="fixture-hydrogen", effort="xhigh")
        agy_off["sites"]["vendor.build"]["shapes"]["antigravity"] = "off"
        no_arm, no_agy = copy.deepcopy(self.data), copy.deepcopy(self.data)
        del no_arm["sites"]["vendor.build"]["arms"]["hydrogen-high"]
        del no_agy["sites"]["vendor.build"]["shapes"]["antigravity"]
        no_agy["sites"]["vendor.build"]["arms"] = {k: a for k, a in no_agy["sites"]["vendor.build"]["arms"].items()
                                                   if a["provider"] != "antigravity"}
        cases = (("a drawn arm", json.dumps(self.data), 'arm_word=gpt-big:3:2099-01-01:0; arm_json="{}"; model=vendor-next', 0,
                  "RUNS vendor-next high "),
                 ("a cancelled arm", json.dumps(self.data), 'harness=codex; vendor_cancelled=1; model=opus', 0, "RUNS opus high "),
                 # a typed agy build follows Claude's tier (the owner, 2026-12-22), its Hydrogen read from the arm's row
                 ("agy on a Sonnet brief", json.dumps(arm), "harness=agy; agy_sonnet=sonnet", 0, "RUNS fixture-hydrogen xhigh "),
                 ("agy on an Opus brief", json.dumps(arm), "harness=agy; agy_sonnet=-", 0, "RUNS gemini-4-neon-high high "),
                 ("codex on a Sonnet brief", json.dumps(arm), "harness=codex; agy_sonnet=sonnet", 0, "RUNS gpt-6.1-sol high "),
                 ("agy off, a Sonnet brief", json.dumps(agy_off), "harness=agy; agy_sonnet=sonnet", 4, "waits for a run to end"),
                 # no Antigravity in the table is a switch, never a table that does not read; no arm keeps its own shape
                 ("agy absent, a Sonnet brief", json.dumps(no_agy), "harness=agy; agy_sonnet=sonnet", 4, "waits for a run to end"),
                 ("no Hydrogen arm, a Sonnet brief", json.dumps(no_arm), "harness=agy; agy_sonnet=sonnet", 0,
                  "RUNS gemini-4-neon-high high "),
                 ("claimed, off", json.dumps(off), "harness=codex", 4, "waits for a run to end"),
                 ("claimed, torn", "{", "harness=codex", 1, "HOST vendor-preflight the build role table does not read"))
        for name, text, flags, code, words in cases:
            table.write_text(text)
            env = dict(os.environ, REGATTA_CONFIG=str(config), here=str(v.HERE.parent), arm_word="",
                       PROBE_ROOT=str(self.root), Q=str(queue))
            script = (setup + default + '\nhost_fail() { echo "HOST $2 $1"; return 1; }\n' + flags +
                      '\nvendor_model_default\necho "RUNS $model $effort "\n')
            run = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, timeout=60)
            with self.subTest(name):
                self.assertEqual(run.returncode, code, run.stdout + run.stderr)
                self.assertIn(words, run.stdout)

    def test_recovery_keeps_disabled_coin_identity_instead_of_a_typed_harness(self):
        c = v.buildercoin
        q = v.common.load_source("role_shapes_recovery_queue", str(v.HERE / "dispatch-queue"))
        word = "gpt-big:3:2099-01-01:0"
        record = dict(repo=str(self.root), branch="claude/laptop/build", session="first", mode="vendor", agent="codex",
                      model="gpt-6.1-sol", effort="xhigh",
                      arm=dict(c.arm_of(word, shape=False), model="gpt-6.1-sol", effort="xhigh"), arm_source="coin")
        for disabled in (False, True):
            data = copy.deepcopy(self.data)
            if disabled:
                data["sites"]["vendor.build"]["shapes"]["codex"] = "off"
            self.table.write_text(json.dumps(data))
            with self.subTest(disabled=disabled), patch.object(self.gate, "module_table", return_value=str(self.table)), \
                    patch.object(q, "coin_mod", return_value=c), patch.object(q, "event") as event:
                entry = q.entry_of_record(record, "laptop", 10)
                self.assertEqual(entry["env"]["DISPATCH_ARM"], word)
                self.assertEqual(entry["env"]["DISPATCH_ARM_STEP"], "kept:first")
                self.assertEqual(entry["needs"], ["codex"])
                self.assertNotIn("--harness", entry["args"])
                self.assertNotIn("--model", entry["args"])
                self.assertFalse(event.called)

    def test_builder_handover_copies_role_overrides_and_disabled_provider(self):
        from types import SimpleNamespace
        bh = v.common.load_source("role_shapes_builder_host", str(v.HERE / "builder-host"))
        self.data["sites"]["vendor.build"]["shapes"]["codex"] = "off"
        self.data["sites"]["vendor.review"]["shapes"]["codex"] = {"model": "fixture-review", "effort": "low"}
        raw = json.dumps(self.data).encode()
        config = self.root / "builder-config"
        host = SimpleNamespace(home=self.root / "builder", cfg=config, cap=1,
                               value=lambda key, how: raw if key == "wharf-runs/models.json" else None)
        writes = []

        def write(h, path, data, **kw):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            writes.append(path.relative_to(config).as_posix())
            return "ok"

        with patch.object(bh, "mkdir_as"), patch.object(bh, "write_as", side_effect=write), \
                patch.object(bh, "say"), patch.object(bh, "safe_read", return_value=None):
            bh.step_config(host, SimpleNamespace(dry_run=False))
        self.assertIn("wharf-runs/models.json", bh.KEY_NAMES)
        self.assertIn("wharf-runs/models.json", writes)
        self.assertEqual((config / "wharf-runs/models.json").read_bytes(), raw)
        with patch.dict(os.environ, REGATTA_CONFIG=str(config)):
            table = self.gate.module_table("wharf-runs")
        self.assertEqual(Path(table), config / "wharf-runs/models.json")
        row = self.gate.resolve_role("vendor.review", "codex", table=table, installed=lambda p: p == "codex")
        self.assertEqual((row["model"], row["effort"]), ("fixture-review", "low"))
        with self.assertRaises(self.gate.GateOff):
            self.gate.resolve_role("vendor.build", "codex", table=table, installed=lambda p: p == "codex")
        self.owner_table_gone(bh, config)

    def owner_table_gone(self, bh, config):
        """The owner's table deleted: the shipped one applies, so make takes the builder's old copy away."""
        from types import SimpleNamespace
        copied, owner = config / "wharf-runs/models.json", self.root / "owner-config"
        host = SimpleNamespace(home=self.root / "builder", cfg=config, ocfg=owner, cap=1, vendor="codex",
                               value=lambda key, how: None)
        self.assertFalse(bh.owner_lacks(host, bh.ROLE_TABLE), "an owner's config that is not there says nothing")
        owner.mkdir()

        def rm(argv, **kw):
            self.assertEqual((argv[:2], kw["user"]), (["rm", "-f"], "codex"))
            Path(argv[2]).unlink()

        for dry, word in ((True, "would"), (False, "made")):
            with patch.object(bh, "mkdir_as"), patch.object(bh, "say") as said, patch.object(bh, "run", side_effect=rm), \
                    patch.object(bh, "safe_read", return_value=None):
                bh.step_config(host, SimpleNamespace(dry_run=dry))
            self.assertEqual(copied.exists(), dry)
            self.assertEqual([c.args[0] for c in said.call_args_list if bh.ROLE_TABLE in c.args[1]], [word])

    def test_review_role_records_same_and_other_provider_choices(self):
        for provider in ("codex", "antigravity"):
            row = dict(provider=provider, model="fixture", effort="low")
            state = {}
            with patch.object(v, "resolve_role", return_value=row) as resolve:
                self.assertEqual(v.review_role("codex", self.root, "fixture-build", state), row)
                resolve.assert_called_once_with("vendor.review", "codex", self.root, builder_shape={"model": "fixture-build"})
            self.assertEqual(state["review_role"], row)
            self.assertEqual(state.get("review_model"), "fixture" if provider != "codex" else None)

    def test_a_review_with_no_builder_model_runs_the_rows_own_and_a_torn_table_waits_for_a_host(self):
        # an undrawn Hydrogen build's (run-vendor's own_review_model): Neon on its own CLI, by the live resolve alone
        with patch.object(self.gate, "module_table", return_value=str(self.table)), \
                patch.object(v, "features_here", return_value=set()), \
                patch.object(v, "limits_gate"), patch.object(v, "login_env", return_value=contextlib.nullcontext()):
            state = {}
            row = v.review_role("antigravity", self.root, None, state)
            want = self.data["sites"]["vendor.review"]["shapes"]["antigravity"]["model"]
            self.assertEqual((row["provider"], row["fallback"], row["model"]), ("antigravity", "same", want))
            self.assertIn("neon", want)
            self.table.write_text("{ torn")
            with self.assertRaises(v.HostNotReady):
                v.review_role("antigravity", self.root, None, {})

    def test_a_landing_round_keeps_the_vendor_its_key_named_and_that_launchers_model(self):
        with patch.object(self.gate, "module_table", return_value=str(self.table)), \
                patch.object(v, "limits_gate", side_effect=AssertionError("its pre-flight judged the limits")):
            for cli in ("codex", "antigravity"):
                state = {}
                row = v.review_role(cli, self.root, "launcher-model", state, landing=True)
                with self.subTest(cli=cli):
                    self.assertEqual((row["site"], row["provider"], row["model"], row["fallback"]),
                                     ("vendor.review", cli, "launcher-model", "unknown"))
                    self.assertEqual(state, {"review_role": row})
                    self.assertNotIn("stranger", v.role_prompt(row, "review it"))

    def test_owed_disabled_arm_draws_enabled_replacement_and_clears_its_mark(self):
        c = v.buildercoin
        q = v.common.load_source("role_shapes_owed_queue", str(v.HERE / "dispatch-queue"))
        for provider, prefix, coin, target in (("codex", "gpt-big:3", 3, 6),
                                            ("claude", "opus-high:0", 0, 6),
                                            ("claude", "opus-high:3", 3, 6),
                                            ("antigravity", "neon-high:6", 6, 3)):
            for enabled in (False, True):
                data = copy.deepcopy(self.data)
                if not enabled:
                    data["sites"]["vendor.build"]["shapes"][provider] = "off"
                self.table.write_text(json.dumps(data))
                word = prefix + ":2099-01-01:0"
                entry = dict(id="entry", repo=str(self.root), branch="build", state="queued", args=[],
                             needs=["codex"], arm_need="codex", env={"DISPATCH_ARM": word, "DISPATCH_ARM_STEP": "new"},
                             redraw_owed=word, redraw_owed_at=1, owed_rounds=1, redraw_brief="gpt-big")
                weights = tuple(1 if i in (coin, target) else 0 for i in range(len(c.ARMS)))
                with self.subTest(word=word, enabled=enabled), \
                        patch.object(self.gate, "module_table", return_value=str(self.table)), \
                        patch.object(q, "coin_mod", return_value=c), \
                        patch.object(q, "only_here", return_value=(None, None)), \
                        patch.object(q, "dispatch_host_read", return_value=("", False)), \
                        patch.object(q.hold_mod(), "leaks", return_value=None), \
                        patch.object(q, "event") as event, patch.dict(q._OWED_PASS, clear=True), \
                        patch.object(c, "builder_row", return_value=False), \
                        patch.object(c, "rotation_window", return_value=(datetime.date(2099, 1, 1), "on")), \
                        patch.object(c, "_read_odds", return_value=(weights, "fixture", "fixture")), \
                        patch.object(c, "rotation_gate", return_value=(None, {})), \
                        patch.object(c, "fence_verdict", return_value=(None, {}, True)), \
                        patch.object(c, "has_road", return_value=True), \
                        patch.object(c, "builder_host", return_value=("buildbox", None, False)), \
                        patch.object(c, "steer_weights", return_value=({}, "off", "")), \
                        patch.object(c, "draw", wraps=c.draw) as draw, \
                        patch.dict(os.environ, DISPATCH_COIN=str(target)):
                    op = q.owed_redraw_op("Q", "entry", entry, 10)
                    self.assertIsNotNone(op, event.call_args_list)
                    fields = op["fields"]
                    expected = word if enabled else "%s:%d:2099-01-01:1" % (c.ARMS[target][0], target)
                    self.assertEqual(fields["env"]["DISPATCH_ARM"], expected)
                    self.assertIsNone(fields["redraw_owed"])
                    self.assertEqual(op["cond"]["redraw_owed"], word)
                    self.assertEqual(draw.call_count, 0 if enabled else 1)
                    self.assertNotIn("redraw-error", [call.args[0] for call in event.call_args_list])

    def test_standalone_review_uses_review_defaults_even_when_build_is_disabled(self):
        import vendorreview
        self.data["sites"]["vendor.build"]["shapes"]["codex"] = "off"
        self.data["sites"]["vendor.review"]["shapes"]["codex"] = {"model": "gpt-review-fixture", "effort": "low"}
        self.table.write_text(json.dumps(self.data))
        supplied = dict(site="vendor.review", provider="codex", model="explicit-role", effort="medium", fallback="same")
        with patch.object(self.gate, "module_table", return_value=str(self.table)), \
                patch.object(v, "fence"), patch.object(v, "preflight", return_value=None) as preflight, \
                patch.object(v, "vendor_home", side_effect=lambda *a: contextlib.nullcontext()), \
                patch.object(v, "model_for", side_effect=AssertionError("review queried the build shape")), \
                patch.object(vendorreview, "_review", return_value={"found": 0}) as review:
            for options, expected in (({}, ("gpt-review-fixture", "low")),
                                      ({"model": "explicit-model"}, ("explicit-model", "low")),
                                      ({"effort": "xhigh"}, ("gpt-review-fixture", "xhigh")),
                                      ({"role": supplied}, ("explicit-role", "medium"))):
                vendorreview.review(self.root, "codex", self.root / "out", **options)
                self.assertEqual(preflight.call_args.args[1:3], expected)
                self.assertEqual(review.call_args.args[5:7], expected)
                self.assertEqual(tuple(review.call_args.args[-1][k] for k in ("model", "effort")), expected)
            # The standalone build-review command takes the same defaults without model/role arguments.
            br = v.common.load_source("role_shapes_build_review", str(v.HERE / "build-review"))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(br.main(["review", str(self.root), "--cli", "codex", "--out", str(self.root / "out")]), 0)
            self.assertEqual(preflight.call_args.args[1:3], ("gpt-review-fixture", "low"))
            # no builder named: its fallback is unknown, never a same-vendor stranger line; a named builder judges it
            self.assertEqual(review.call_args.args[-1]["fallback"], "unknown")
            for builder, fallback in (("antigravity", "other"), ("codex", "same")):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(br.main(["review", str(self.root), "--cli", "codex", "--builder", builder,
                                              "--out", str(self.root / "out")]), 0)
                self.assertEqual(review.call_args.args[-1]["fallback"], fallback)
            self.assertNotIn("Same-vendor fallback", v.role_prompt(dict(supplied, fallback="unknown"), "title\nbody"))
            # a prefer-same role on its own vendor builds: no stranger line; a judging role's same fallback gets one
            self.assertNotIn("Same-vendor fallback",
                             v.role_prompt(dict(supplied, site="vendor.rebuild", fallback="same"), "title\nbody"))
            self.assertIn("Same-vendor fallback", v.role_prompt(dict(supplied, fallback="same"), "title\nbody"))
