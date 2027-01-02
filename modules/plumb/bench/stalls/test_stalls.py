#!/usr/bin/env python3
"""score.py's cases on synthetic stalls.jsonl lines, shaped as helm's tick writes them, and put and depart rows, shaped as
dispatch-queue's moves log holds them; no network."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
import score  # noqa: E402  (beside this file, which runs as a script)


def _stall_line(i, t, branch, label="retry", p=0.85, repo="demo", **over):
    """A shadow raise; a field given as None is left off the line."""
    ln = {"t": t, "host": "host-a", "repo": repo, "branch": branch, "tip": "aaa", "topic": "topic-%d" % i,
          "class": None, "run": "r%d.json" % i, "key": ["host-a", repo, "topic-%d" % i, "blob-%d" % i],
          "key_kind": "step", "action": "raise",
          "why": "plan.stall is in shadow (classifier said %s) — raised until benched" % label,
          "classifier": {"label": label, "p": p, "provider": "jev", "model": "jev-1.14.0"}}
    ln.update(over)
    return {k: v for k, v in ln.items() if v is not None}


TIP = "a" * 40


def _put(i, at, branch="b", repo="demo", kind="build", **over):
    """An entry put in the queue."""
    return dict({"move": "put", "op": "put", "at": at, "id": i, "job_id": "job-" + i, "key": "fleet:demo--" + branch, "branch": branch,
                 "repo": repo, "kind": kind, "state": "queued", "uid": "put-" + i, "why": "enqueue demo--b by host-a"}, **over)


def _depart(i, at, road=None, branch="b", action="removed", op="expire", why="done, kept 7 days", **over):
    """An entry gone; it names no repo, and ROAD is its proof's."""
    row = {"move": "depart", "op": op, "action": action, "at": at, "id": i, "job_id": "job-" + i, "key": "fleet:demo--" + branch,
           "branch": branch, "kind": "build", "state": "done", "uid": "depart-" + i, "why": why}
    return dict(row, **({"proof": {"road": road}} if road else {}), **over)


def _write(path, lines):
    path.write_text("".join(json.dumps(ln) + "\n" for ln in lines), encoding="utf-8")
    return str(path)


class TestRaised(unittest.TestCase):
    def test_one_row_a_stall_with_its_prediction(self):
        rows = score.extract_raised([
            _stall_line(2, 2000, "b-two", label="raise", p=0.1, repo="org/Demo"),
            _stall_line(1, 1300, "b-one", tip="bbb"),
            _stall_line(1, 1000, "b-one"),
        ])
        self.assertEqual([(r["branch"], r["t"], r["tip"]) for r in rows], [("b-one", 1000, "aaa"), ("b-two", 2000, "aaa")])
        self.assertEqual(rows[0]["classifier"], {"label": "retry", "p": 0.85, "provider": "jev", "model": "jev-1.14.0"})
        self.assertEqual((rows[1]["repo"], rows[1]["repo_name"], rows[1]["brief_blob"]), ("org/Demo", "demo", "blob-2"))

    def test_a_new_run_of_the_same_step_is_its_own_stall(self):
        rows = score.extract_raised([_stall_line(1, 1000, "b"), _stall_line(1, 2000, "b", run="later.json")])
        self.assertEqual(len(rows), 2)

    def test_an_answer_given_while_it_waited_stays(self):
        rows = score.extract_raised([_stall_line(1, 1000, "b", p=0.81, action="wait"),
                                     _stall_line(1, 1300, "b", classifier=None)])
        self.assertEqual([(r["t"], r["classifier"]["p"]) for r in rows], [(1300, 0.81)])

    def test_a_failed_ask_is_listed_and_a_later_answer_fills_it(self):
        failed = _stall_line(1, 1000, "b", classifier=None, classifier_error="exit 4")
        self.assertEqual([r["classifier"] for r in score.extract_raised([failed])], [None])
        rows = score.extract_raised([failed, _stall_line(1, 4700, "b", label="raise")])
        self.assertEqual([(r["t"], r["classifier"]["label"], r["shadow"]) for r in rows], [(1000, "raise", True)])

    def test_only_a_shadow_raise_is_scored_and_it_counts_from_there(self):
        failed = _stall_line(1, 1000, "b", classifier=None, classifier_error="x", why="the classifier failed (x) — raised; asked again after 60 min")
        held = _stall_line(1, 4700, "b", action="wait", why="queued on buildbox; the queue owns the retry — not counted")
        ruled = _stall_line(2, 1300, "c", why="no depth recorded (a run before B2): raised, not retried")
        for lines in ([failed, held], [ruled]):
            rows = [dict(s, outcome="dropped") for s in score.extract_raised(lines)]
            self.assertEqual([(s["shadow"], s["classifier"]["label"]) for s in rows], [(False, "retry")])
            res = score.evaluate(rows, 1)
            self.assertEqual([r["jev_labelled"] for r in res["readings"].values()], [0, 0])
            self.assertIn("not scored: no shadow raise", score.format_report(res))
        rows = score.extract_raised([failed, held, _stall_line(1, 9000, "b")])
        self.assertEqual([(s["t"], s["shadow"]) for s in rows], [(9000, True)])
        self.assertEqual(score.evaluate([dict(rows[0], outcome="dropped")], 1)["readings"]["reput_left_out"]["jev_labelled"], 1)

    def test_a_rules_raise_of_the_same_run_is_not_the_unsure_one(self):
        ruled = _stall_line(1, 1000, "b", tip="old", classifier=None, why="live: waiting", **{"class": "S6"})
        rows = score.extract_raised([ruled, _stall_line(1, 90000, "b", tip="new")])
        self.assertEqual([(r["t"], r["tip"], r["classifier"]["label"]) for r in rows], [(90000, "new", "retry")])
        waited = _stall_line(1, 500, "b", action="wait")
        self.assertEqual(score.extract_raised([waited, ruled]), [])

    def test_what_was_never_asked_or_never_raised_is_left_out(self):
        self.assertEqual(score.extract_raised([
            _stall_line(1, 1000, "b", classifier=None, why="gate"),
            _stall_line(2, 1000, "b", action="wait"),
            _stall_line(3, 1000, "b", action="dry", would="raise"),
        ]), [])


class TestLabels(unittest.TestCase):
    def label(self, moves, *later, **stall):
        lines = [dict(_stall_line(1, 1000, "b", tip=TIP), **stall)] + list(later)
        return score.label_stall(score.extract_raised(lines)[0], lines, moves)

    def test_a_landing_with_no_build_put_since_is_no_retry(self):
        landed = {"road": "landed", "head": "c" * 40, "merge": "d" * 40, "pr": 19}
        self.assertEqual(self.label([
            _put("one", 500), _depart("one", 2000, action="replaced", op="put", state="parked", next_id="two"),
            _put("two", 2000, kind="finish"), _depart("two", 3000, action="tombstoned", op="settle", why="its run ended"),
            _depart("two", 9000, proof=landed)]), "landed_without_reput")

    def test_a_landing_after_a_reput_needs_proof_of_the_same_brief(self):
        def moves(**put):
            return [_put("one", 500), _depart("one", 2000, action="replaced", op="put", next_id="two"),
                    _put("two", 2000, **put), _depart("two", 9000, "landed")]
        self.assertEqual(self.label(moves()), "landed_after_reput")
        self.assertEqual(self.label(moves(op="resume", tip="b" * 40)), "landed_after_reput")
        self.assertEqual(self.label(moves(tip=TIP)), "retried_and_landed")
        self.assertEqual(self.label(moves(), tip=None), "landed_after_reput", "two tips not known are not the same tip")
        again = _stall_line(1, 2500, "b", run="later.json", tip="b" * 40)
        self.assertEqual(self.label(moves(), again), "retried_and_landed")
        self.assertEqual(self.label(moves(), dict(again, t=1500)), "landed_after_reput", "a stall before the put says nothing of it")
        self.assertEqual(self.label(moves(), dict(again, run="r1.json")), "landed_after_reput", "nor does the stalled run's own line")

    def test_a_next_step_that_waited_is_a_reput_though_its_put_is_not_archived(self):
        self.assertEqual(self.label([
            _put("one", 500), _depart("one", 2000, action="replaced", op="settle", next_id="held", why="build-review round cap"),
            _put("two", 3000, kind="finish"), _depart("two", 9000, "landed")]), "landed_after_reput")

    def test_a_later_run_on_the_same_brief_proves_a_retry_without_a_put(self):
        again = _stall_line(1, 2500, "b", run="later.json", tip="b" * 40)
        self.assertEqual(self.label([_put("one", 500), _depart("one", 9000, "landed")], again), "retried_and_landed")

    def test_an_archive_that_starts_after_the_stall_proves_no_missing_reput(self):
        fin = [_put("fin", 3000, kind="finish"), _depart("fin", 9000, "landed")]
        self.assertEqual(self.label(fin), "unlabelled")
        self.assertEqual(self.label([_put("else", 500, branch="other")] + fin), "landed_without_reput", "any older row shows its reach")

    def test_another_brief_before_the_landing_is_rework(self):
        new = _stall_line(1, 2500, "b", run="later.json", key=["host-a", "demo", "topic-1", "blob-new"])
        moves = [_put("one", 500), _put("two", 2000, tip=TIP), _depart("two", 9000, "landed")]
        self.assertEqual(self.label(moves, new), "reworked")
        self.assertEqual(self.label([], new), "reworked")
        self.assertEqual(self.label(moves, dict(new, t=9500)), "retried_and_landed")
        self.assertEqual(self.label(moves, dict(new, repo="other")), "retried_and_landed")

    def test_a_later_line_that_names_no_brief_is_no_rework(self):
        moves = [_put("one", 500), _depart("one", 9000, "landed")]
        for kind, key in (("question", ["host-a", "demo", "topic-1", "deaf docs/x.md#D1", "r1.json"]),
                          ("queue-account", ["host-a", "queue-account", "q1", "acct"]), ("step", ["host-a", "demo", "topic-1", None])):
            line = _stall_line(1, 2000, "b", run="later.json", key=key, key_kind=kind)
            self.assertEqual(self.label(moves, line), "landed_without_reput", kind)

    def test_a_put_as_it_landed_is_the_next_work(self):
        self.assertEqual(self.label([_put("one", 500), _depart("one", 9000, "landed", action="replaced", op="put", next_id="two"),
                                     _put("two", 9000)]), "landed_without_reput")

    def test_a_cancel_is_a_drop_only_where_nothing_took_its_place(self):
        self.assertEqual(self.label([_put("one", 500), _depart("one", 9000, "cancelled")]), "dropped")
        replaced = [_put("one", 500), _depart("one", 2000, "cancelled", action="replaced", op="put", next_id="two"), _put("two", 2000)]
        self.assertEqual(self.label(replaced), "unlabelled")
        self.assertEqual(self.label(replaced + [_depart("two", 9000, "landed")]), "landed_after_reput")

    def test_what_proves_no_end_labels_nothing(self):
        put = _put("one", 500)
        for row in (_depart("one", 2000, action="tombstoned", op="settle", state="running", why="its run ended"),
                    _depart("one", 2000, why="its branch is gone and nothing proves it landed"),
                    _depart("one", 2000, "superseded"), _depart("one", 900, "landed"), _depart("no-put", 2000, "landed")):
            self.assertEqual(self.label([put, row]), "unlabelled", row)
        self.assertEqual(self.label([put, _depart("one", 2000, "landed")], branch=None), "unlabelled")

    def test_two_repos_with_one_branch_name(self):
        moves = [_put("one", 500, repo="org/Demo"), _depart("one", 9000, "landed"),
                 _put("two", 500, repo="other"), _depart("two", 8000, "cancelled")]
        self.assertEqual(self.label(moves), "landed_without_reput")
        self.assertEqual(self.label(moves, repo="other"), "dropped")
        leaf = moves + [_put("three", 500, repo="else/demo"), _depart("three", 8000, "cancelled")]
        self.assertEqual(self.label(leaf), "unlabelled", "the leaf alone fits both")
        self.assertEqual(self.label(leaf, repo="org/demo"), "landed_without_reput")

    def test_a_landing_after_a_reput_counts_once_as_a_retry_and_once_left_out(self):
        n = score.count_labels([{"outcome": o} for o in score.OUTCOMES + ("landed_after_reput",)])
        self.assertEqual((n["reput_as_retry"], n["reput_left_out"]), ({"retry": 3, "raise": 3}, {"retry": 1, "raise": 3}))
        self.assertEqual(n["outcomes"]["landed_after_reput"], 2)


class TestScores(unittest.TestCase):
    def rows(self, n=30, outcome=None):
        rows = score.extract_raised([_stall_line(i, 1000 + i, "b%d" % i, label="retry" if i % 2 else "raise",
                                                p=0.8 if i % 2 else 0.2) for i in range(n)])
        return [dict(s, outcome=outcome or ("retried_and_landed" if i % 2 else "dropped")) for i, s in enumerate(rows)]

    def test_metrics_have_hand_counted_denominators_and_undefined_values(self):
        m = score._metrics([1, 1, 1, 0, 0], [1, 1, 0, 1, 0])
        self.assertEqual([m[k] for k in ("n", "tp", "fp", "fn", "tn")], [5, 2, 1, 1, 1])
        self.assertEqual((m["accuracy"], m["precision"], m["recall"], m["false_retry_rate"]), (0.6, 2/3, 2/3, 0.5))
        self.assertEqual(score._metrics([0], [0])["precision"], None)
        self.assertEqual(score._metrics([0], [0])["recall"], None)
        self.assertEqual(score._metrics([1], [1])["false_retry_rate"], None)
        self.assertEqual(score._metrics([], [])["ci95"], [None, None])

    def test_auroc_ties_and_calibration_bin_edges(self):
        self.assertEqual(score.auroc([(0.8, 1), (0.2, 0), (0.8, 0)]), 0.75)
        self.assertEqual(score.auroc([(0.5, 1), (0.5, 0)]), 0.5)
        self.assertEqual(score.auroc([(0, 1), (1, 0)]), 0)
        for pairs in ([], [(0.8, 1)], [(0.2, 0)]):
            self.assertIsNone(score.auroc(pairs))
        self.assertIsNone(score.ece([]))
        self.assertEqual(score.ece([(0, 0), (1, 1)]), 0)
        self.assertAlmostEqual(score.ece([(0.1, 0), (0.1, 1), (1, 0)]), 0.6)

    def test_bootstrap_is_reproducible_and_resamples_the_stalls(self):
        self.assertEqual(score.boot([]), (None, None))
        self.assertEqual(score.boot([1] * 30), (1, 1))
        self.assertEqual(score.boot([0] * 30), (0, 0))
        lo, hi = score.boot([0, 1] * 15)
        self.assertEqual((lo, hi), score.boot([0, 1] * 15))
        self.assertTrue(0 < lo < 0.5 < hi < 1)
        self.assertEqual(score.boot(list(range(100))), (44.01, 54.88))

    def test_the_bar_applies_independently_to_both_readings(self):
        self.assertFalse(score.evaluate([])["ready"])
        self.assertFalse(score.evaluate(self.rows(29))["ready"])
        rows = self.rows()
        rows[-1]["outcome"] = "landed_after_reput"
        res = score.evaluate(rows)
        self.assertEqual((res["readings"]["reput_as_retry"]["ready"], res["ready"]), (True, False))
        self.assertEqual(res["readings"]["reput_left_out"], {"jev_labelled": 29, "ready": False})
        self.assertNotIn("jev_logged", score.evaluate(self.rows(29))["readings"]["reput_as_retry"])
        self.assertTrue(score.evaluate(self.rows())["ready"])

    def test_only_complete_jev_predictions_with_known_outcomes_count(self):
        self.assertFalse(score._jev_prediction({}))
        bad = [None, {"provider": "claude"}, {"label": "?"}, {"model": ""}]
        bad += [{"p": p} for p in (None, "0.8", True, -0.01, 1.01, float("nan"), float("inf"))]
        rows = self.rows(29)
        for c in bad:
            row = self.rows(1)[0]
            row["classifier"] = dict(row["classifier"], **c) if c is not None else None
            self.assertFalse(score.evaluate(rows + [row])["ready"], c)
        self.assertFalse(score.evaluate(rows + self.rows(1, "unlabelled"))["ready"])
        for p in (0, 1):
            row["classifier"] = {"provider": "jev", "model": "jev-1.14.0", "label": "raise", "p": p}
            self.assertTrue(score.evaluate(rows + [row])["ready"])

    def test_baseline_logged_label_probabilities_and_threshold_sweep(self):
        res = score.evaluate(self.rows())
        for r in res["readings"].values():
            self.assertEqual((r["baseline_raise_all"]["accuracy"], r["jev_logged"]["accuracy"]), (0.5, 1))
            self.assertEqual((r["delta_accuracy"], r["auroc"]), (0.5, 1))
            self.assertAlmostEqual(r["ece"], 0.2)
            self.assertEqual(r["jev_logged"]["ci95"], [1, 1])
            self.assertTrue(0 < r["delta_ci95"][0] < 0.5 < r["delta_ci95"][1] < 1)
            self.assertEqual(r["models"], {"jev-1.14.0": 30})
            self.assertEqual(r["thresholds"]["0.8"]["tp"], 15)
            self.assertEqual(r["thresholds"]["0.9"]["fn"], 15)
        rows = self.rows(1, "landed_after_reput") + self.rows(1, "reworked")
        r = score.evaluate(rows, min_labelled=1)["readings"]
        self.assertEqual((r["reput_as_retry"]["baseline_raise_all"]["n"], r["reput_left_out"]["baseline_raise_all"]["n"]), (2, 1))
        self.assertEqual((r["reput_as_retry"]["jev_logged"]["fn"], r["reput_left_out"]["jev_logged"]["tn"]), (1, 1))
        rows = self.rows(1, "retried_and_landed")  # logged raise despite high p: score what the tick actually logged
        rows[0]["classifier"]["p"] = 0.9
        r = score.evaluate(rows, min_labelled=1)["readings"]["reput_as_retry"]
        self.assertEqual((r["jev_logged"]["fn"], r["thresholds"]["0.9"]["tp"]), (1, 1))
        rows = self.rows(2, "landed_without_reput")  # finished work: a raise is right, a retry is a false one
        r = score.evaluate(rows, min_labelled=1)["readings"]["reput_left_out"]
        self.assertEqual([r["jev_logged"][k] for k in ("tn", "fp", "tp", "fn")], [1, 1, 0, 0])
        self.assertEqual((r["delta_accuracy"], r["delta_ci95"]), (-0.5, [-1, 0]))
        mixed = [dict(s, outcome=o, classifier=dict(s["classifier"], label=lb, p=p)) for s, (o, lb, p) in zip(self.rows(5), (
            ("retried_and_landed", "retry", 0.9), ("retried_and_landed", "raise", 0.3), ("retried_and_landed", "raise", 0.2),
            ("dropped", "retry", 0.8), ("dropped", "raise", 0.1)))]
        self.assertIn("| Jev (logged label) | 5 | 40.000% (0.000%–80.000%) | 50.000% | 33.333% | 50.000% | 0.667 | 0.500 |",
                      score.format_report(score.evaluate(mixed, 1)))
        text = score.format_report(res)
        for phrase in ("raise everything (baseline)", "95% CI", "AUROC", "ECE", "Delta", "paired 95% CI", "Models: jev-1.14.0 30", "D-item", "S10"):
            self.assertIn(phrase, text)
        self.assertNotIn("| arm |", score.format_report(score.evaluate(self.rows(29))))


class TestCli(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def run_score(self, *args, log=None):
        env = {k: v for k, v in os.environ.items() if k not in ("STALLS_LOG", "STALLS_ARCHIVE")}
        env["HOME"] = str(self.tmp)
        env["STALLS_ARCHIVE"] = str(self.tmp / "moves.jsonl")
        if log:
            env["STALLS_LOG"] = str(log)
        return subprocess.run([sys.executable, str(HERE / "score.py")] + list(args), env=env,
                              capture_output=True, text=True, timeout=30)

    def test_the_default_is_the_ticks_log(self):
        own = self.tmp / "Library" / "Logs" / "claude-weekly"
        own.mkdir(parents=True)
        _write(own / "stalls.jsonl", [_stall_line(1, 0, "b-own")])
        _write(self.tmp / "moved.jsonl", [_stall_line(1, 0, "b-moved", classifier=None, classifier_error="exit 4")])
        lines = self.run_score().stdout.splitlines()
        self.assertEqual((lines[0], lines[4]), (
            "Raised unsure stalls: 1 (1 with a prediction)",
            "1970-01-01 00:00Z  host-a  demo  b-own  retry p=0.85 (jev jev-1.14.0)  unlabelled"))
        lines = self.run_score(log=self.tmp / "moved.jsonl").stdout.splitlines()
        self.assertEqual((lines[0], lines[4]), (
            "Raised unsure stalls: 1 (0 with a prediction)", "1970-01-01 00:00Z  host-a  demo  b-moved  no prediction  unlabelled"))

    def test_the_default_archive_is_the_one_health_writes(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("STALLS_ARCHIVE", None)
            self.assertEqual(score._default_moves(), Path(score._regatta.common().LOG_DIR) / "bench" / "stalls" / "moves.jsonl")

    def test_outcomes_come_from_the_archive_and_none_yet_is_said(self):
        log = _write(self.tmp / "s.jsonl", [_stall_line(1, 1000, "b")])
        r = self.run_score(log=log)
        self.assertEqual((r.returncode, "no archive at" in r.stderr, r.stdout.splitlines()[4].split()[-1]), (0, True, "unlabelled"))
        rows = [_put("one", 500), _put("two", 1500), _depart("two", 9000, "landed")]
        _write(self.tmp / "moves.jsonl", rows)
        r = self.run_score(log=log)
        self.assertEqual((r.stderr, r.stdout.splitlines()[1:4]), ("", [
            "What happened next: retried_and_landed 0, landed_after_reput 1, landed_without_reput 0, reworked 0, dropped 0, unlabelled 0",
            "  landed_after_reput as a retry: 1 to retry, 0 to raise", "  landed_after_reput left out: 0 to retry, 0 to raise"]))
        a, b = _write(self.tmp / "a.jsonl", rows[:1]), _write(self.tmp / "b.jsonl", [_depart("one", 9000, "cancelled")])
        d = json.loads(self.run_score("--moves", a, b, "--json", log=log).stdout)
        self.assertEqual((d["outcomes"]["dropped"], d["stalls"][0]["outcome"]), (1, "dropped"))
        r = self.run_score("--moves", str(self.tmp / "none.jsonl"), log=log)
        self.assertEqual((r.returncode, r.stdout, "cannot read" in r.stderr), (2, "", True))

    def test_two_logs_a_torn_line_and_an_array(self):
        a = _write(self.tmp / "a.jsonl", [_stall_line(1, 1000, "b-one")])
        with open(a, "a", encoding="utf-8") as fh:
            fh.write('{"t": 1200, "bran\n[]\n')
        b = self.tmp / "b.json"
        b.write_text(json.dumps([_stall_line(1, 1000, "b-one"), _stall_line(2, 900, "b-two")]), encoding="utf-8")
        d = json.loads(self.run_score("--stalls", a, str(b), "--json").stdout)
        self.assertEqual((d["raised"], d["predicted"], [s["branch"] for s in d["stalls"]]), (2, 2, ["b-two", "b-one"]))

    def test_a_log_that_is_not_there_is_no_zero(self):
        r = self.run_score()
        self.assertEqual((r.returncode, r.stdout), (2, ""))
        self.assertIn("cannot read", r.stderr)

    def test_a_log_that_does_not_parse_is_no_zero(self):
        array = json.dumps([_stall_line(1, 1000, "b")])
        f = self.tmp / "x.json"
        for text, rc in ((array[:-3], 2), ("not a log\n", 2), (json.dumps({"stalls": ["x"]}, indent=2), 2), ("[]", 0), ("", 0)):
            f.write_text(text, encoding="utf-8")
            r = self.run_score("--stalls", str(f))
            self.assertEqual((r.returncode, "cannot read" in r.stderr), (rc, rc == 2), text)

    def test_cli_scores_thirty_labels_and_never_changes_the_inputs(self):
        lines = [_stall_line(i, 1000, "b%d" % i, label="retry" if i % 2 else "raise", p=0.8 if i % 2 else 0.2) for i in range(30)]
        moves = [r for i in range(30) for r in (_put(str(i), 1500, branch="b%d" % i, tip="aaa"),
                 _depart(str(i), 9000, "landed" if i % 2 else "cancelled", branch="b%d" % i))]
        log = Path(_write(self.tmp / "stalls.jsonl", lines))
        archive = Path(_write(self.tmp / "moves.jsonl", moves))
        before = [p.read_bytes() for p in (log, archive)]
        r = self.run_score("--json", log=log)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        res = json.loads(r.stdout)
        self.assertTrue(res["ready"])
        self.assertEqual(res["readings"]["reput_left_out"]["delta_accuracy"], 0.5)
        self.assertIn("Jev (logged label)", self.run_score(log=log).stdout)
        self.assertFalse(json.loads(self.run_score("--min-labelled", "31", "--json", log=log).stdout)["ready"])
        for value in ("0", "-1", "bad"):
            self.assertEqual(self.run_score("--min-labelled", value, log=log).returncode, 2)
        self.assertEqual([p.read_bytes() for p in (log, archive)], before)


if __name__ == "__main__":
    unittest.main()
