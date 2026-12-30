"""Publish reporting regressions; all state is scratch, every nightly side effect is stubbed."""
import contextlib
import datetime
import importlib.machinery
import importlib.util
import io
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch


class PublishReportTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(scratch.cleanup)
        self.repo = Path(scratch.name)
        self.state = self.repo / "nightly-state.json"
        self.log = patch.object(hw, "log_path", side_effect=lambda repo: Path(repo) / "PUBLISHED.md")
        self.log.start()
        self.addCleanup(self.log.stop)

    def body(self, stat=(), subjects=(), **kwargs):
        shape = dict(commits=len(subjects), folded=12, bodies=2, reworded=1) if subjects else None
        return hw.pr_body(5000, "a" * 40, "b" * 40, list(stat), 4,
                          [("credits.txt", "never print this exemption", 3)],
                          kwargs.get("note"), shape=shape, subjects=list(subjects))

    def assert_report(self, body):
        self.assertLess(len(body), 60_000)
        self.assertIn("Privacy scan (`helloworld`,", body)
        self.assertIn("; 0 findings.", body)
        self.assertIn("5000 files,", body)
        self.assertIn("credits.txt ×3", body)
        self.assertIn("Removes 4 files from main, not named here.", body)
        self.assertNotIn("never print this exemption", body)

    def test_small_report_keeps_every_line(self):
        body = self.body([" tool.py | 1 +", " 1 file changed, 1 insertion(+)"], ["Tool: first", "Tool: second"])
        self.assert_report(body)
        self.assertIn("```\nTool: first\nTool: second\n```", body)
        self.assertIn("```\n tool.py | 1 +\n 1 file changed, 1 insertion(+)\n```", body)
        self.assertNotIn("omitted", body)

    def test_five_thousand_file_stat(self):
        rows = [f" module/file-{i:04d}.py | 123 ++++++++++++++++++++++++" for i in range(5000)]
        summary = " 5000 files changed, 615000 insertions(+)"
        body = self.body(rows + [summary])
        self.assert_report(body)
        self.assertIn(rows[0], body)
        self.assertIn(summary, body)
        kept = sum(row in body for row in rows)
        self.assertIn(f"{5000 - kept} more files omitted", body)
        self.assertGreaterEqual(len(body) + len(rows[kept]) + 1, 60_000, "one more row would have fitted")

    def test_subjects_and_stat_share_the_limit(self):
        subjects = [f"Tool: change {i:04d} " + "x" * 100 for i in range(5000)]
        rows = [f" file-{i:04d}.py | 1 +" for i in range(5000)]
        body = self.body(rows, subjects)
        self.assert_report(body)
        self.assertIn("5000 replayed, 12 folded, 3 refused", body)
        for lines, noun in ((subjects, "subjects"), (rows, "files")):
            self.assertIn(lines[0], body)
            kept = sum(line in body for line in lines)
            self.assertIn(f"{5000 - kept} more {noun} omitted", body)
        self.assertGreater(len(body), 59_800)

    def test_a_short_list_stays_whole_beside_a_long_one(self):
        subjects = [f"Tool: change {i}" for i in range(20)]
        rows = [f" file-{i:04d}.py | 1 +" for i in range(5000)]
        body = self.body(rows, subjects)
        self.assert_report(body)
        self.assertIn("\n".join(subjects) + "\n```", body)
        self.assertNotIn("subjects omitted", body)
        self.assertGreater(len(body), 59_900)

    def test_one_enormous_line_and_untrimmable_metadata(self):
        body = self.body(["x" * 80_000], ["Tool: " + "y" * 80_000])
        self.assert_report(body)
        self.assertIn("\n1 more file omitted\n", body)
        self.assertIn("\n1 more subject omitted\n", body)
        with self.assertRaises(hw.Refused):
            self.body(note="n" * 60_000)

    def test_subject_fence_and_unicode_survive_trimming(self):
        body = self.body(subjects=["Tool: ``` café" + "é" * 100] * 5000)
        self.assert_report(body)
        self.assertIn("````\nTool: ``` café", body)
        self.assertIn("\n````\n", body)

    def night(self, day, *, dry_run=False, recovered=False, merged=False, proposed=False, post=False):
        real_datetime = datetime.datetime

        class Clock(real_datetime):
            @classmethod
            def now(cls, tz=None):
                return real_datetime.fromisoformat(day + "T03:30:00+00:00")

        def published(args, out):
            out.update(state="open" if merged or proposed else "none", head="a" * 40, sha="a" * 40,
                       url="https://github.com/acme/twin/pull/9")
            return 0 if recovered or merged or proposed else 1

        output = io.StringIO()
        mode = "pr" if proposed else "merge" if dry_run else "on-green"   # `merge` is no mode: held at the config
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(hw.dt, "datetime", Clock))
            stack.enter_context(patch.object(hw, "nightly_at", return_value=(
                self.repo, "https://github.com/acme/twin.git", f"mode: {mode}", "fixture")))
            stack.enter_context(patch.object(hw, "entries", return_value={}))
            stack.enter_context(patch.object(hw, "git", return_value=types.SimpleNamespace(stdout="a" * 40)))
            stack.enter_context(patch.object(hw, "repo_words", return_value=(None, [])))
            stack.enter_context(patch.object(hw, "cmd_publish_pr", side_effect=published))
            closed = stack.enter_context(patch.object(hw, "close_held_night", return_value=[]))
            if merged:
                checks = [("OPEN", "a" * 40, {"check": "green"}), ("MERGED", "a" * 40, {})]
                stack.enter_context(patch.object(hw, "pr_checks", side_effect=checks))
                stack.enter_context(patch.object(hw, "merge_actor", return_value=None))
                merges = stack.enter_context(patch.object(hw, "gh", return_value=types.SimpleNamespace(
                    returncode=0, stdout="", stderr="")))
            else:
                merges = None
            posting = dict(wraps=hw.logbook_issue) if post else dict(return_value="filed on scratch logbook")
            filed = stack.enter_context(patch.object(hw, "logbook_issue", **posting))
            filed.closed, filed.merges = closed, merges
            stack.enter_context(contextlib.redirect_stdout(output))
            rc = hw.nightly_one(str(self.repo), types.SimpleNamespace(dry_run=dry_run, wait=0), [])
        return rc, output.getvalue(), filed

    def test_alarm_begins_on_seventh_distinct_night_and_is_filed(self):
        for day in range(1, 9):
            rc, output, filed = self.night(f"2026-12-{day:02d}")
            self.assertEqual(rc, 1)
            self.assertIn(f"Held on {day} night{'s' if day > 1 else ''} since the nightly last confirmed a complete publish.", output)
            self.assertEqual("ALARM:" in output, day >= 7)
            self.assertEqual("ALARM:" in filed.call_args.args[1], day >= 7)
            self.assertEqual(filed.call_args.kwargs["mention"], day >= 7)
            self.assertIn("the gate refused the publish", output)
            self.assertEqual(json.loads(self.state.read_text())["held"], day)
        self.night("2026-12-08")
        self.assertEqual(json.loads(self.state.read_text())["held"], 8)

    def test_a_missed_or_proposed_night_does_not_clear_the_count(self):
        # A stall that misses one date in seven must still alarm.
        for day in range(1, 7):
            self.night(f"2026-12-{day:02d}")
        rc, output, filed = self.night("2026-12-07", proposed=True)
        self.assertEqual(rc, 0)
        self.assertIn("proposed:", output)
        filed.assert_not_called()
        self.assertEqual(json.loads(self.state.read_text())["held"], 6)
        _rc, output, filed = self.night("2026-12-09")
        self.assertIn("ALARM: Held on 7 nights", output)
        self.assertTrue(filed.call_args.kwargs["mention"])

    def test_gap_recovery_and_repo_isolation(self):
        for day in ("2026-12-01", "2026-12-02", "2026-12-04"):
            self.night(day)
        self.assertEqual(json.loads(self.state.read_text())["held"], 3)
        self.assertEqual(hw.nightly_held_count(self.repo / "other", "2026-12-04", True), 1)
        self.assertEqual(self.night("2026-12-05", recovered=True)[0], 0)
        self.assertEqual(json.loads(self.state.read_text())["held"], 0)
        self.night("2026-12-05")
        self.assertEqual(json.loads(self.state.read_text())["held"], 1)

    def test_dry_run_never_changes_state(self):
        self.night("2026-12-01", dry_run=True)
        self.assertFalse(self.state.exists())
        self.night("2026-12-01")
        before = self.state.read_bytes()
        self.night("2026-12-02", dry_run=True)
        self.assertEqual(self.state.read_bytes(), before)

    def test_a_valid_dry_run_and_a_crash_leave_the_count_and_a_current_twin_in_pr_mode_clears_it(self):
        self.night("2026-12-01")
        before = self.state.read_bytes()
        at = (self.repo, "https://github.com/acme/twin.git", "mode: pr", "fixture")
        said = types.SimpleNamespace(stdout="a" * 40, returncode=0)
        words = types.SimpleNamespace(repo=[str(self.repo)], dry_run=True, wait=0)
        env = {k: v for k, v in os.environ.items() if k not in hw.CI_MARKERS and k != "CLAUDECODE"}
        with patch.dict(os.environ, env, clear=True), patch.object(hw.common, "unattended_label", return_value=None), \
                patch.object(hw, "wordlist", return_value=(None, [])), patch.object(hw, "entries", return_value={}), \
                patch.object(hw, "git", return_value=said), patch.object(hw, "repo_words", return_value=(None, [])), \
                patch.object(hw, "cmd_check", return_value=0), patch.object(hw, "logbook_issue") as filed, \
                patch.object(hw, "close_held_night", return_value=[]), \
                patch.object(hw, "nightly_at", return_value=at) as opened, \
                patch.object(hw, "cmd_publish_pr", side_effect=lambda _args, out: out.update(state="none") or 0), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(hw.cmd_nightly(words), 0)
            self.assertEqual(self.state.read_bytes(), before)
            words.dry_run = False
            opened.side_effect = RuntimeError("crash")
            self.assertEqual(hw.cmd_nightly(words), 2)
            self.assertIn("could not tell", filed.call_args.args[0])
            self.assertEqual(self.state.read_bytes(), before)
            opened.side_effect = None
            self.assertEqual(hw.cmd_nightly(words), 0)
        self.assertEqual(json.loads(self.state.read_text())["held"], 0)

    def test_a_home_relative_repo_is_counted_where_it_lives(self):
        with patch.dict(os.environ, {"HOME": str(self.repo)}):
            self.assertEqual(hw.nightly_held_count(os.path.join("~", "twin"), "2026-12-01", True), 1)
        self.assertTrue((self.repo / "twin" / "nightly-state.json").is_file())

    def test_corrupt_state_alarms_and_still_files_the_hold(self):
        for text in ("{", "[]", "[" * 2000, '{"date":"bad","held":6}', '{"date":"2026-12-01","held":true}'):
            self.state.write_text(text)
            rc, output, filed = self.night("2026-12-02")
            self.assertEqual(rc, 1)
            self.assertIn("ALARM: held-night count cannot be read or saved", output)
            filed.assert_called_once()
            self.assertEqual(self.state.read_text(), text)

    def test_a_decoder_recursion_error_alarms_and_still_files_the_hold(self):
        # Injected: no fixed nesting depth raises it on every Python.
        self.state.write_text("{}")
        with patch.object(hw.json, "loads", side_effect=RecursionError("too deep")):
            rc, output, filed = self.night("2026-12-02")
        self.assertEqual(rc, 1)
        self.assertIn("ALARM: held-night count cannot be read or saved", output)
        filed.assert_called_once()

    def test_a_date_saved_by_a_fast_clock_keeps_the_count(self):
        self.night("2030-01-01")
        for day, held in (("2026-12-02", 2), ("2026-12-03", 3)):
            _rc, output, filed = self.night(day)
            self.assertNotIn("ALARM", output)
            self.assertFalse(filed.call_args.kwargs["mention"])
            self.assertEqual(json.loads(self.state.read_text()), {"date": day, "held": held})

    def test_confirmed_recovery_replaces_corrupt_state(self):
        self.state.write_text("{")
        self.assertEqual(self.night("2026-12-02", recovered=True)[0], 0)
        self.assertEqual(json.loads(self.state.read_text())["held"], 0)
        self.night("2026-12-03")
        self.assertEqual(json.loads(self.state.read_text())["held"], 1)

    def test_alarm_posts_owner_mention_on_creation_and_comment(self):
        title = "helloworld nightly: acme/twin held"
        for existing in (False, True):
            with self.subTest(existing=existing):
                posted = []

                def gh(*args, **kwargs):
                    posted.append((args[:2], Path(args[args.index("--body-file") + 1]).read_text()))
                    return types.SimpleNamespace(returncode=0, stdout="https://github.com/acme/logbook/issues/3", stderr="")

                def config(key):
                    return ({"helm/logbook-repo": ["acme/logbook"], "helm/mention": ["@acct-owner"]}.get(key), None)

                issues = [{"title": title, "number": 3, "url": "https://github.com/acme/logbook/issues/3"}] if existing else []
                with patch.object(hw.common, "config_read", side_effect=config), \
                        patch.object(hw, "gh_json", return_value=(issues, None)), \
                        patch.object(hw, "gh", side_effect=gh):
                    self.state.write_text(json.dumps({"date": "2026-12-05", "held": 5}))
                    self.night("2026-12-06", post=True)
                    self.night("2026-12-07", post=True)
                self.assertEqual(len(posted), 2)
                self.assertNotIn("@acct-owner", posted[0][1])
                self.assertTrue(posted[1][1].startswith("@acct-owner\n\n"))
                self.assertIn("ALARM: Held on 7 nights since the nightly last confirmed a complete publish.", posted[1][1])
                self.assertEqual(posted[1][0], ("issue", "comment" if existing else "create"))

    def test_alarm_mention_survives_masking_private_words(self):
        posted = []

        def gh(*args, **kwargs):
            posted.append(Path(args[args.index("--body-file") + 1]).read_text())
            return types.SimpleNamespace(returncode=0, stdout="https://github.com/acme/logbook/issues/3", stderr="")

        def config(key):
            return ({"helm/logbook-repo": ["acme/logbook"], "helm/mention": ["@acct-owner"]}.get(key), None)

        with patch.object(hw.common, "config_read", side_effect=config), \
                patch.object(hw, "gh_json", return_value=([], None)), patch.object(hw, "gh", side_effect=gh):
            hw.logbook_issue("held", "Privateword in the run", hw.words_regex(["acct-owner", "Privateword"]), mention=True)
        self.assertTrue(posted[0].startswith("@acct-owner\n\n"))
        self.assertNotIn("Privateword", posted[0])

    def test_alarm_without_a_mention_line_says_so(self):
        for lines, why, said in ((None, None, "names nobody"), (None, "not UTF-8", "cannot be read: not UTF-8")):
            for existing in (False, True):
                with self.subTest(why=why, existing=existing):
                    config = {"helm/logbook-repo": (["acme/logbook"], None), "helm/mention": (lines, why)}
                    issues = [{"title": "held", "number": 3, "url": "https://github.com/acme/logbook/issues/3"}] if existing else []
                    done = types.SimpleNamespace(returncode=0, stdout="https://github.com/acme/logbook/issues/3", stderr="")
                    with patch.object(hw.common, "config_read", side_effect=config.get), \
                            patch.object(hw, "gh_json", return_value=(issues, None)), \
                            patch.object(hw, "gh", return_value=done):
                        self.assertIn(f"(no mention: helm/mention {said})", hw.logbook_issue("held", "ALARM: x", [], mention=True))
                        self.assertNotIn("no mention", hw.logbook_issue("held", "x", []))

    def test_counter_write_failure_preserves_confirmed_recovery(self):
        for merged in (False, True):
            for stage, error in (("replace", IsADirectoryError("counter is a directory")),
                                 ("temporary", PermissionError("counter directory is read-only"))):
                with self.subTest(merged=merged, stage=stage):
                    target = hw.os if stage == "replace" else hw.tempfile
                    attribute = "replace" if stage == "replace" else "NamedTemporaryFile"
                    self.state.write_text(json.dumps({"date": "2026-12-06", "held": 6}))
                    with patch.object(target, attribute, side_effect=error):
                        rc, output, filed = self.night("2026-12-07", recovered=not merged, merged=merged)
                    self.assertEqual(rc, 0)
                    self.assertIn("counter reset failed after confirmed recovery", output)
                    self.assertEqual(filed.closed.call_count, 2)
                    filed.assert_not_called()
                    self.assertNotIn("Nothing was merged", output)
                    self.assertNotIn("nothing merged", output)
                    if merged:
                        filed.merges.assert_called_once()
                        self.assertIn("merged on green:", output)
                    else:
                        self.assertIn("nothing to publish:", output)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as ROOT:
        # Establish scratch config before importing the core; never touch the caller's config.
        os.environ["REGATTA_CONFIG"] = str(Path(ROOT) / "config")
        os.environ["HOME"] = str(Path(ROOT) / "scratch")
        Path(os.environ["REGATTA_CONFIG"]).mkdir()
        Path(os.environ["HOME"]).mkdir()
        target = Path(__file__).resolve().parents[1] / "bin" / "helloworld"
        spec = importlib.util.spec_from_loader("publish_report", importlib.machinery.SourceFileLoader("publish_report", str(target)))
        hw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(hw)
        result = unittest.main(exit=False)
    sys.exit(not result.result.wasSuccessful())
