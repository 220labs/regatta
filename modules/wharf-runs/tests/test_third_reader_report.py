"""Third-reader trial report: synthetic logs, real usage fence and bar, no network or vendor turn."""
import csv
import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[3]
BR = ROOT / "modules/wharf-runs/bin/build-review"
UR = ROOT / "modules/plumb/bin/usage-report"
T0 = 1798286400  # 2026-12-26 12:00 UTC, independent of the clock and local midnight
R, C, T = "reviewer", "code-review", "third-reader"


def item(sources=(T,), severity="S2", verdict="WRONG", file="a.py", **more):
    more.setdefault("at_bar", verdict == "WRONG" and severity != "S3")  # the fixture's default live bar is any
    return dict(sources=[{"role": x} for x in sources], severity=severity, verdict=verdict, file=file,
                matched=True, **more)


def rnd(n=1, rows=(), **more):
    return dict(round=n, at=T0 + n, ledger=list(rows), bar="any", at_bar=sum(x["verdict"] == "WRONG" for x in rows),
                check="green", **more)


def trial(rows=(), **more):
    return rnd(rows=rows, third_reader={"ran": True, "state": "ok", "seconds": 800}, **more)


class Report(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="third-reader.")
        self.addCleanup(temp.cleanup)
        self.t = Path(temp.name).resolve()
        self.cfg, self.logs, self.projects = (self.t / x for x in ("config", "logs", "workbench"))
        for p in (self.cfg, self.logs, self.projects / "shop"):
            p.mkdir(parents=True)
        (self.cfg / "home").write_text(str(ROOT) + "\n")
        (self.cfg / "regatta").mkdir()
        (self.cfg / "regatta/projects").write_text(str(self.projects) + "\n")
        self.reg = self.t / "repos.json"
        self.registry = {"repos": {"shop": {}}, "scopes": {"qz-sealed": {"confidential": True, "repos": ["lab/*"]}}}
        self.reg.write_text(json.dumps(self.registry))
        self.data, self.weekly, self.core_logs = (self.t / x for x in ("data", "weekly", "core-logs"))
        for p in (self.data, self.weekly, self.core_logs):
            p.mkdir()
        (self.cfg / "regatta/log-dir").write_text(str(self.core_logs) + "\n")
        queue = self.t / "queue.py"
        queue.write_text("import os, sys\nassert sys.argv[1:] == ['trial', 'status', '--json']\n"
                         "print(os.environ['TR_STATUS'])\nsys.exit(int(os.environ.get('TR_EXIT', 0)))\n")
        self.env = dict(PATH=os.environ["PATH"], HOME=str(self.t), REGATTA_CONFIG=str(self.cfg),
                        CLAUDE_REPOS_JSON=str(self.reg), PYTHONDONTWRITEBYTECODE="1", GIT_CONFIG_GLOBAL=os.devnull,
                        USAGE_CONFIG=str(self.t / "usage.json"), USAGE_HOST="laptop", USAGE_DATA=str(self.data),
                        USAGE_WEEKLY=str(self.weekly), USAGE_LIMIT_LOG=str(self.t / "limits.jsonl"),
                        BUILD_REVIEW_QUEUE=str(queue), TR_STATUS=json.dumps(dict(state="cap", count=30, cap=30, complete=True)))

    def write(self, rounds, **more):
        d = dict(project="shop", repo=str(self.projects / "shop"), branch="claude/mast/work", session="report-session",
                 started=T0, ended=T0 + 100, rounds=rounds)
        d.update(more)
        (self.logs / "build-review.jsonl").write_text(json.dumps(d) + "\n")
        return d

    def call(self, *args, rc=0, logs=True):
        paths = ["--logs", str(self.logs)] if logs else []
        p = subprocess.run([sys.executable, str(BR), "third-reader-report", *paths, *args],
                           env=self.env, text=True, capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
        self.assertEqual(p.returncode, rc, p.stderr)
        return p.stdout

    def read(self, *args):
        return json.loads(self.call("--json", *args))

    def export_logs(self):
        env = dict(self.env, USAGE_CLAUDE_JSON=str(self.t / "no-cache.json"), USAGE_CODEX="",
                   USAGE_NOW="2026-12-26T12:00:00+00:00")
        p = subprocess.run([sys.executable, str(UR), "export"], env=env, text=True, capture_output=True,
                           timeout=120, stdin=subprocess.DEVNULL)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def live_ledger(self, text, items, bar):
        loader = importlib.machinery.SourceFileLoader("trial_bar_review", str(BR))
        spec = importlib.util.spec_from_file_location(loader.name, str(BR), loader=loader)
        br = importlib.util.module_from_spec(spec)
        sys.modules[loader.name] = br
        loader.exec_module(br)
        repo = str(self.projects / "shop")
        with patch.dict(os.environ, self.env, clear=True), patch.object(br, "bar_mode", return_value=bar), \
                patch.object(br, "git", return_value=repo), patch.object(br, "base_ref", return_value="main"), \
                patch.object(br, "gated_paths", return_value=("gate/first.py", "gate/second.py")), \
                patch.object(br, "in_place", return_value=False):
            blocks = br._ledger_blocks(text, (repo,))
            score = br.bar_judge(text, repo, repo, blocks)
            rows, _ = br._build_round_ledger({"items": items}, blocks, (repo,), "a" * 40, None, [R, C])
        return score, rows

    def test_catches_unique_false_and_extra_round_with_duplicate_logs(self):
        d = self.write([trial([item((R, T), "S1"), item((C,)), item(), item(verdict="RIGHT")]), rnd(2)])
        peer = self.logs / "mast"
        peer.mkdir()
        (peer / "build-review.jsonl").write_text(json.dumps(d) + "\n")
        got = self.read()
        self.assertEqual((got["rounds_seen"], got["third_only_confirmed"], got["extra_fix_rounds"]), (1, 1, 0))
        self.assertEqual(got["readers"][T], dict(confirmed_s1_s2=2, confirmed_s1=1, false_items=1))
        self.assertEqual(got["readers"][C]["confirmed_s1_s2"], 1)
        self.assertIn("1 of 30 rounds seen here", self.call())
        self.write([trial([item()]), rnd(2)])
        (peer / "build-review.jsonl").unlink()
        self.assertEqual(self.read()["extra_fix_rounds"], 1)

    def test_canonical_replacement_round_timeouts_and_unmerged_lists(self):
        replacement = trial([item()], n=3, merge_id="replacement")
        self.write([rnd(1, [item()]), rnd(2, third_reader={"ran": False, "state": "timeout", "seconds": 0}), replacement,
                    rnd(4, third_reader={"ran": False, "state": "timeout", "seconds": 20})])
        self.assertEqual((self.read()["rounds_seen"], self.read()["timeouts"]), (1, 1))
        (self.logs / "review-gate.jsonl").write_text(json.dumps(dict(project="shop", merge_id="replacement", opus_ok=False)) + "\n")
        self.assertEqual(self.read()["readers"][T]["confirmed_s1_s2"], 0)
        self.write([replacement])
        self.assertEqual(self.read()["ambiguous_followup_loops"], 0)

    def test_non_trial_third_only_findings_cannot_grant_extra_rounds(self):
        self.write([trial([item((R,), at_bar=True)]), rnd(2, [item(at_bar=True)]), rnd(3)])
        got = self.read()
        self.assertEqual((got["extra_fix_rounds"], got["ambiguous_followup_loops"]), (0, 1))
        self.assertEqual(got["readers"][T]["confirmed_s1_s2"], 0)
        # A promoted replacement really did run the reader, even past round 1.
        self.write([rnd(1, [item((R,), at_bar=True)]), trial([item(at_bar=True)], n=2), rnd(3)])
        got = self.read()
        self.assertEqual((got["extra_fix_rounds"], got["ambiguous_followup_loops"]), (1, 0))

    def test_historical_bar_totals_do_not_establish_each_findings_cause(self):
        rows = [item(severity="S1", file="failure.py", at_bar=None), item((C,), file="gate/second.py", at_bar=None)]
        r = trial(rows)
        r.update(bar="s1", at_bar=1, judge="gate/first.py")
        self.write([r, rnd(2)])
        got = self.read()
        self.assertEqual((got["extra_fix_rounds"], got["ambiguous_followup_loops"]), (0, 1))

    def test_live_bar_stamps_survive_pairing_with_a_basename_and_a_second_gate(self):
        text = ("a.py:3 — [S2] disproved claim\nverdict: RIGHT\nevidence: traced\n\n"
                "tests/failure.py:1 — [S1] missing input crashes the fixture\nverdict: WRONG\nclass: A\nevidence: traced\n\n"
                "gate/second.py:2 — [S2] guard drops valid requests\nverdict: WRONG\nclass: B\nevidence: traced\n")
        items = [dict(item(file="failure.py"), line=1, claim="missing input crashes the fixture"),
                 dict(item((C,), file="gate/second.py"), line=2, claim="guard drops valid requests")]
        for bar in ("any", "code", "s1", "class-a"):
            score, rows = self.live_ledger(text, items, bar)
            expected = [bar == "any", True, False]
            self.assertEqual([r["at_bar"] for r in rows], expected, bar)
            self.assertEqual((rows[0]["file"], score["at_bar"]), ("failure.py", sum(expected)))
            r = trial(rows)
            r.update(bar=bar, at_bar=score["at_bar"], judge="gate/first.py")
            self.write([r, rnd(2)])
            got = self.read()
            self.assertEqual((got["extra_fix_rounds"], got["ambiguous_followup_loops"]), (0, 0), bar)

    def test_default_log_overrides_use_the_gate_merge_status(self):
        self.write([trial([item()], merge_id="custom")])
        gate = self.logs / "custom-gate.jsonl"
        gate.write_text(json.dumps(dict(project="shop", merge_id="custom", opus_ok=False)) + "\n")
        self.env.update(BUILD_REVIEW_LOG=str(self.logs / "build-review.jsonl"), REVIEW_GATE_LOG=str(gate))
        self.assertEqual(json.loads(self.call("--json", logs=False))["readers"][T]["confirmed_s1_s2"], 0)

    def test_tied_bar_decisions_remain_ambiguous_in_either_order(self):
        for sent_file, paths, cls in (("?", ("src/alpha.py", "tests/beta.py"), "A"),
                                      ("?", ("src/a.py", "tests/a.py"), "B"),
                                      ("a.py", ("src/a.py", "tests/a.py"), "B")):
            blocks = [f"{p}:1 — [S2] missing input crashes the fixture\nverdict: WRONG\nclass: {cls}\nevidence: traced\n"
                      for p in paths]
            items = [dict(item((role,), file=sent_file), line=None, claim="missing input crashes the fixture")
                     for role in (T, C)]
            for reverse_blocks in (False, True):
                for reverse_items in (False, True):
                    with self.subTest(file=sent_file, blocks=reverse_blocks, items=reverse_items):
                        score, rows = self.live_ledger("\n".join(blocks[::(-1 if reverse_blocks else 1)]),
                                                       items[::(-1 if reverse_items else 1)], "code")
                        self.assertEqual(score["at_bar"], 1)
                        r = trial(rows)
                        r.update(bar="code", at_bar=score["at_bar"])
                        self.write([r, rnd(2)])
                        got = self.read()
                        self.assertEqual((got["extra_fix_rounds"], got["ambiguous_followup_loops"]), (0, 1))
                        # both raisers keep their catch, only whose finding was at the bar is unknown; a bare name
                        # two verified paths share is paired with neither, whatever the bar said
                        kept = sent_file == "?"
                        self.assertEqual([got["readers"][x]["confirmed_s1_s2"] for x in (T, C)], [int(kept)] * 2)
                        if kept:
                            self.assertEqual([(x["matched"], x["at_bar"]) for x in rows], [(True, None)] * 2)

    def test_third_only_followup_needs_a_green_check(self):
        for check, want in (("green", (1, 0)), ("red", (0, 1)), (None, (0, 1))):
            r = trial([item()])
            r["check"] = check
            self.write([r, rnd(2)])
            got = self.read()
            self.assertEqual((got["extra_fix_rounds"], got["ambiguous_followup_loops"]), want, check)
            self.write([r])   # no round followed: nothing to attribute
            self.assertEqual(self.read()["ambiguous_followup_loops"], 0, check)

    def test_an_unanswered_own_item_leaves_the_credit_in_doubt(self):
        def loose(role):
            return dict(item((role,), verdict=None, raised_severity="S1"), matched=False, sent=True)
        block = dict(item((), verdict="RIGHT", raised_severity=None), matched=False, sent=True)
        unsent = dict(item((R,), "S3", None, raised_severity="S3"), matched=False, sent=False)
        for more, want in (([loose(R)], (0, 1, 0, 1)), ([loose(T)], (1, 0, 1, 0)), ([], (1, 0, 1, 0)),
                           ([loose(R), block], (1, 0, 1, 0)), ([loose(R), block, unsent], (0, 1, 0, 1))):
            self.write([trial([item(), *more]), rnd(2)])
            got = self.read()
            self.assertEqual(tuple(got[k] for k in ("third_only_confirmed", "third_only_in_doubt", "extra_fix_rounds",
                                                    "ambiguous_followup_loops")), want, more)

    def test_doubt_agrees_with_the_loop_s_own_rule(self):
        text = "src/a.py:10 — [S1] one claim\nverdict: WRONG\nclass: A\nevidence: probe\n"
        third = dict(file="src/a.py", line=10, claim="one claim", severity="S1", sources=[{"role": T}])
        own = dict(file="src/loader.py", line=88, claim="other words", severity="S1", sources=[{"role": R}])
        for items, want in (([third], (1, 0, 1, 0)), ([third, own], (0, 1, 0, 1))):
            score, rows = self.live_ledger(text, items, "any")
            r = trial()
            r.update(ledger=rows, at_bar=score["at_bar"])
            self.write([r, rnd(2)])
            got = self.read()
            self.assertEqual(tuple(got[k] for k in ("third_only_confirmed", "third_only_in_doubt", "extra_fix_rounds",
                                                    "ambiguous_followup_loops")), want)

    def test_a_round_where_no_reader_found_anything_is_no_failed_merge(self):
        gate = dict(project="shop", merge_id="m1", opus_ok=False, items=[])
        empty = dict(trial(merge_id="m1"), check="red")
        for rounds, want in (([empty, rnd(2)], 0), ([trial([item()]), dict(empty, round=2, at=T0 + 2), rnd(3)], 1)):
            self.write(rounds)
            (self.logs / "review-gate.jsonl").write_text(json.dumps(gate) + "\n")
            got = self.read()
            self.assertEqual((got["extra_fix_rounds"], got["ambiguous_followup_loops"]), (want, 0))
        (self.logs / "review-gate.jsonl").write_text(json.dumps({k: v for k, v in gate.items() if k != "items"}) + "\n")
        self.assertEqual(self.read()["ambiguous_followup_loops"], 1)   # a row that keeps no list says nothing of it

    def test_the_newest_row_of_a_loop_is_the_one_judged(self):
        old = self.write([trial([item()])])
        new = dict(old, ended=T0 + 200, rounds=[*old["rounds"], rnd(2, note="about qz-sealed")])
        for rows in ((old, new), (new, old), (new, new)):
            (self.logs / "build-review.jsonl").write_text("".join(json.dumps(d) + "\n" for d in rows))
            got = self.read()
            self.assertEqual((got["rounds_seen"], got["fenced_omitted"]), (0, 1))

    def test_unread_severity_takes_the_raised_one(self):
        for raised, matched, want in (("S1", True, (1, 1)), ("S2", True, (1, 0)), ("S3", True, (0, 0)), ("S1", False, (0, 0))):
            self.write([trial([dict(item(severity="S?", raised_severity=raised), matched=matched)])])
            got = self.read()["readers"][T]
            self.assertEqual((got["confirmed_s1_s2"], got["confirmed_s1"]), want, (raised, matched))

    def test_a_fenced_gate_row_still_names_an_unmerged_round(self):
        self.write([trial([item()], merge_id="m1")])
        gate = dict(project="shop", merge_id="m1", opus_ok=False, items=[dict(claim="see lab/team/inner/a.py")])
        (self.logs / "review-gate.jsonl").write_text(json.dumps(gate) + "\n")
        got = self.read()
        self.assertEqual((got["rounds_seen"], got["third_only_confirmed"]), (1, 0))

    def test_missing_or_unopened_logs_refuse_the_report(self):
        self.assertEqual(self.read()["rounds_seen"], 0)   # a folder that reads and holds no log is a true zero
        logs, self.logs = self.logs, self.t / "mistyped"
        self.call("--json", rc=2)
        self.logs = logs
        for name in ("build-review.jsonl", "review-gate.jsonl"):
            path = self.logs / name
            path.write_text("{}\n")
            path.chmod(0)
            try:
                if not os.access(path, os.R_OK):   # root opens it all the same
                    self.call("--json", rc=2)
            finally:
                path.chmod(0o600)
                path.unlink()

    def test_only_loops_with_a_look_in_the_window_count_as_fenced(self):
        shut = dict(project="lab/team", repo=str(self.projects / "lab/team"))
        for rounds, want in (([trial()], 1), ([rnd()], 0), ([dict(trial(), at=T0 - 86400 * 30)], 0)):
            self.write(rounds, **shut)
            self.assertEqual(self.read("--since", "2026-12-26")["fenced_omitted"], want)

    def test_confidential_records_taint_open_sessions_across_repositories(self):
        clean = self.write([trial([item()])], session="clear-session")
        tainted = dict(clean, session="sealed-session", branch="claude/mast/other")
        for source in ("build-review.jsonl", "mast/branch-sessions.jsonl", "plumb/asks/asks.jsonl"):
            with self.subTest(source=source):
                path = self.logs / source
                path.parent.mkdir(parents=True, exist_ok=True)
                sid = "sealed-s" if source.startswith("plumb/") else tainted["session"]
                # Older, non-build records still taint a later open trial before --since is applied.
                closed = dict(project="lab/team", repo=str(self.projects / "lab/team"), session=sid,
                              phase="landing", at=T0 - 86400, confidential=True)
                lines = [clean, tainted] + ([closed] if source == "build-review.jsonl" else [])
                (self.logs / "build-review.jsonl").write_text("".join(json.dumps(d) + "\n" for d in lines))
                if source != "build-review.jsonl":
                    path.write_text(json.dumps(closed) + "\n")
                got = self.read("--since", "2026-12-26")
                self.assertEqual((got["rounds_seen"], got["third_only_confirmed"]), (1, 1))
                self.assertEqual(got["fenced_omitted"], 1)
                if source != "build-review.jsonl":
                    path.unlink()

    def test_configured_local_sources_taint_reports_with_separate_directories(self):
        tainted = self.write([trial([item()])])
        clean = dict(tainted, session="clear-session", branch="claude/mast/clear")
        (self.logs / "build-review.jsonl").write_text("".join(json.dumps(d) + "\n" for d in (clean, tainted)))
        closed = dict(project="lab/team", repo=str(self.projects / "lab/team"), session=tainted["session"],
                      at=T0 - 86400, confidential=True)
        sources = [(self.weekly / n, False) for n in ("builder-rotation.jsonl", "finisher-rotation.jsonl",
                                                    "run-seed-runs/old.json")]
        sources += [(self.core_logs / n, True) for n in ("plumb/asks/asks.jsonl", "plumb/asks/overrules.jsonl")]
        sources += [(self.core_logs / "ops.jsonl", False), (self.data / "build-review.jsonl", False),
                    (self.t / "limits.jsonl", False)]
        self.assertEqual(self.read()["rounds_seen"], 2)
        for path, short in sources:
            with self.subTest(source=path.relative_to(self.t)):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(dict(closed, session=closed["session"][:8] if short else closed["session"])) + "\n")
                try:
                    got = self.read("--since", "2026-12-26")
                    self.assertEqual((got["rounds_seen"], got["third_only_confirmed"], got["fenced_omitted"]), (1, 1, 1))
                    self.assertEqual((got["count"], got["complete"]), (30, True))
                finally:
                    path.unlink()

    def test_default_report_uses_configured_data_and_separate_weekly_taint(self):
        tainted = self.write([trial([item()])])
        (self.data / "build-review.jsonl").write_text(json.dumps(tainted) + "\n")
        # The production default resolves the reporting host's data through usage.json.
        self.env.pop("USAGE_DATA")
        (self.t / "usage.json").write_text(json.dumps({"hosts": {"laptop": {"data": str(self.data)}}}))
        self.assertEqual(json.loads(self.call("--json", logs=False))["rounds_seen"], 1)
        (self.weekly / "builder-rotation.jsonl").write_text(json.dumps(dict(
            session=tainted["session"], primary=str(self.projects / "lab/team"), confidential=True, at=T0 - 86400)) + "\n")
        got = json.loads(self.call("--json", "--since", "2026-12-26", logs=False))
        self.assertEqual((got["rounds_seen"], got["third_only_confirmed"], got["fenced_omitted"]), (0, 0, 1))
        self.assertEqual((got["count"], got["complete"]), (30, True))

    def test_csv_session_taint_precedes_display_filter_and_preserves_clean_sessions(self):
        tainted = self.write([trial([item()])])
        clean = dict(tainted, session="clear-session", branch="claude/mast/clear")
        (self.logs / "build-review.jsonl").write_text("".join(json.dumps(d) + "\n" for d in (clean, tainted)))
        self.assertEqual(self.read()["rounds_seen"], 2)  # an absent calls inventory is still supported
        roots = [self.data / "laptop", self.data / "mast", self.logs, self.logs / "mast"]
        for root in roots:
            for short in (False, True):
                with self.subTest(root=root.relative_to(self.t), short=short):
                    calls = root / "calls"
                    calls.mkdir(parents=True, exist_ok=True)
                    older, newer = (calls / (day + ".csv") for day in ("2026-12-25", "2026-12-26"))
                    for path, rows in (
                            (older, [dict(session=tainted["session"][:8] if short else tainted["session"], project="lab/team")]),
                            (newer, [dict(session=d["session"], project="shop") for d in (clean, tainted)])):
                        with path.open("w", newline="") as fh:
                            writer = csv.DictWriter(fh, fieldnames=("session", "project"))
                            writer.writeheader()
                            writer.writerows(rows)
                    try:
                        got = self.read("--since", "2026-12-26")
                        self.assertEqual((got["rounds_seen"], got["third_only_confirmed"], got["fenced_omitted"]), (1, 1, 1))
                        self.assertEqual((got["count"], got["complete"]), (30, True))
                    finally:
                        older.unlink()
                        newer.unlink()
        self.assertEqual(self.read()["rounds_seen"], 2)

    def test_default_report_csv_taint_and_open_csv_metadata_blanking(self):
        d = self.write([trial([item()])])
        (self.data / "build-review.jsonl").write_text(json.dumps(d) + "\n")
        calls = self.data / "laptop/calls"
        calls.mkdir(parents=True)
        path = calls / "2026-12-25.csv"
        for project, want in (("shop", (1, 1, 0)), ("lab/team", (0, 0, 1))):
            with path.open("w", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=("session", "project", "title"))
                writer.writeheader()
                writer.writerow(dict(session=d["session"], project=project, title="qz-sealed"))
            got = json.loads(self.call("--json", "--since", "2026-12-26", logs=False))
            self.assertEqual((got["rounds_seen"], got["third_only_confirmed"], got["fenced_omitted"]), want)

    def test_pulled_run_records_are_rejudged_after_a_scope_change(self):
        d = self.write([trial([item()])])
        for root in (self.logs / "mast", self.data / "mast", self.data / "export/mast", self.logs / "export/mast"):
            with self.subTest(root=root.relative_to(self.t)):
                path = root / "runs/old.json"
                path.parent.mkdir(parents=True)
                path.write_text(json.dumps(dict(session=d["session"], repo=str(self.projects / "lab/team"),
                                                started=T0 - 86400)))
                self.reg.write_text(json.dumps(dict(self.registry, scopes={})))
                self.assertEqual(self.read()["rounds_seen"], 1)
                self.reg.write_text(json.dumps(self.registry))
                try:
                    got = self.read("--since", "2026-12-26")
                    self.assertEqual((got["rounds_seen"], got["third_only_confirmed"], got["fenced_omitted"]), (0, 0, 1))
                finally:
                    path.unlink()

    def test_retained_record_taint_survives_proving_record_removal(self):
        d = self.write([trial([item()])])
        (self.data / "build-review.jsonl").write_text(json.dumps(d) + "\n")
        calls = self.data / "laptop/calls"
        calls.mkdir(parents=True)
        (calls / "2026-12-25.csv").write_text("session,project\nreport-session,shop\n")
        proof = self.weekly / "builder-rotation.jsonl"
        proof.write_text(json.dumps(dict(session=d["session"], primary=str(self.projects / "lab/team"))) + "\n")
        self.export_logs()
        hfile = self.data / "export/.laptop.hot"
        self.assertIn("(records)", json.loads(hfile.read_text())[d["session"]])
        proof.unlink()
        self.export_logs()
        self.assertIn("(records)", json.loads(hfile.read_text())[d["session"]])
        self.assertFalse((self.data / "export/laptop/build-review.jsonl").exists())
        got = self.read()
        self.assertEqual((got["rounds_seen"], got["third_only_confirmed"], got["fenced_omitted"]), (0, 0, 1))

    def test_retained_export_dates_clear_only_after_all_source_days_read(self):
        d = self.write([trial([item()])])
        hfile = self.data / "export/.mast.hot"
        hfile.parent.mkdir()
        days = ("2026-12-25.csv", "2026-12-26.csv")
        hfile.write_text(json.dumps({d["session"]: list(days)}))
        cached = self.data / "export/mast/calls"
        cached.mkdir(parents=True)
        (cached / days[0]).write_text("session,project\nreport-session,lab/team\n")
        calls = self.data / "mast/calls"
        for fresh, want in ((0, 0), (1, 0), (2, 1)):
            if fresh:
                calls.mkdir(parents=True, exist_ok=True)
                (calls / days[fresh - 1]).write_text("session,project\nreport-session,shop\n")
            with self.subTest(fresh=fresh):
                self.assertEqual(self.read()["rounds_seen"], want)
        self.assertEqual(json.loads(hfile.read_text()), {d["session"]: list(days)})  # reports never rewrite state

    def test_retained_export_short_ids_taint_full_sessions(self):
        d = self.write([trial([item()])])
        hfile = self.data / "export/.laptop.hot"
        hfile.parent.mkdir()
        for sid in (d["session"], d["session"][:8]):
            with self.subTest(sid=sid):
                hfile.write_text(json.dumps({sid: ["(records)"]}))
                got = self.read()
                self.assertEqual((got["rounds_seen"], got["third_only_confirmed"], got["fenced_omitted"]), (0, 0, 1))

    def test_a_copied_export_s_holds_are_found_by_any_spelling(self):
        d = self.write([trial([item()])])
        store = self.t / "copy/export"
        (store / "laptop").mkdir(parents=True)
        (store / "laptop/build-review.jsonl").write_text(json.dumps(d) + "\n")
        (store / ".laptop.hot").write_text(json.dumps({d["session"]: ["(records)"]}))
        (self.t / "short").symlink_to(store, target_is_directory=True)
        plain = self.t / "plain"   # the store itself under another name, reached by a link named export
        shutil.copytree(store, plain)
        (self.t / "far").mkdir()
        (self.t / "far/export").symlink_to(plain, target_is_directory=True)
        for logs, cwd in ((store, None), (".", store), (self.t / "short", None), (self.t / "far/export", None),
                          (store / "laptop", None), (".", store / "laptop")):
            with self.subTest(logs=str(logs), cwd=str(cwd)):
                p = subprocess.run([sys.executable, str(BR), "third-reader-report", "--logs", str(logs), "--json"], env=self.env,
                                   cwd=cwd, text=True, capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
                self.assertEqual(p.returncode, 0, p.stderr)
                got = json.loads(p.stdout)
                self.assertEqual((got["rounds_seen"], got["fenced_omitted"]), (0, 1))

    def test_a_host_folder_that_links_to_nothing_refuses_the_report(self):
        self.write([trial([item()])])
        for root in (self.data, self.logs):
            link = root / "mast"
            link.symlink_to(self.t / "gone", target_is_directory=True)
            with self.subTest(root=root.name):
                self.call("--json", rc=2)
            link.unlink()

    def test_the_export_s_own_reading_is_unmoved(self):
        d = self.write([trial([item()])])
        calls = self.data / "laptop/calls"
        calls.mkdir(parents=True)
        (calls / "2026-12-25.csv").write_text("session,project\nreport-session,shop\n")
        (self.weekly / "runs").mkdir()
        (self.weekly / "runs/x.json").write_text(json.dumps(dict(session=d["session"], repo=str(self.projects / "lab/team"))))
        store = self.data / "export"
        store.mkdir()
        (store / ".laptop.hot").symlink_to(self.t / "missing-hot")
        self.export_logs()   # neither a `runs` folder of the weekly data nor a link to no holds is the export's to refuse
        self.assertTrue((store / "laptop/calls/2026-12-25.csv").exists())

    def test_unreadable_retained_export_state_closes_report(self):
        self.write([trial([item()])])
        hfile = self.data / "export/.laptop.hot"
        hfile.parent.mkdir()
        for text in ("{", "[]", '{"report-session":"(records)"}'):
            with self.subTest(text=text):
                hfile.write_text(text)
                self.call("--json", rc=2)
        hfile.unlink()
        hfile.symlink_to(self.t / "missing-hot")
        with self.subTest(state="dangling"):
            self.call("--json", rc=2)
        hfile.unlink()
        hfile.mkdir()
        with self.subTest(state="directory"):
            self.call("--json", rc=2)

    def test_a_push_s_retained_taint_survives_proving_record_removal(self):
        tainted = self.write([trial([item()])])
        clean = dict(tainted, session="clear-session", branch="claude/mast/clear")
        both = "".join(json.dumps(d) + "\n" for d in (tainted, clean))
        (self.logs / "build-review.jsonl").write_text(both)
        host = self.data / "laptop"
        (host / "calls").mkdir(parents=True)
        (host / "calls/2026-12-25.csv").write_text("session,project\nreport-session,shop\nclear-session,shop\n")
        proof = json.dumps(dict(tainted, project="lab/team", repo=str(self.projects / "lab/team"))) + "\n"
        code = ("import importlib.machinery as m, importlib.util as u, pathlib, sys\n"
                "l = m.SourceFileLoader('ur', sys.argv[1]); r = u.module_from_spec(u.spec_from_loader('ur', l))\n"
                "sys.modules['ur'] = r; l.exec_module(r); c = r.record_config()\n"
                "assert r.push_copy(c['data'] / c['host'], pathlib.Path(sys.argv[2]), r.record_sources(c),"
                " parsed=r.common.read_registry()) is not None\n")
        for n, text in enumerate((both + proof, both)):   # the production push, then again once its proof has aged out
            (self.data / "build-review.jsonl").write_text(text)
            p = subprocess.run([sys.executable, "-c", code, str(UR), str(self.t / ("sent%d" % n))], text=True,
                               env=dict(self.env, USAGE_CODEX=""), capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
            self.assertEqual(p.returncode, 0, p.stderr)
            got = self.read()
            self.assertEqual((got["rounds_seen"], got["fenced_omitted"]), (1, 1), n)
        state = host / ".pushed-sessions"
        held = state.read_text()
        self.assertNotIn("report-session", held)   # digests alone, so a plain membership test would miss them
        for bad in ("{", "[]", '{"hot": "x"}', '{"short_hot": [1]}'):
            state.write_text(bad)
            self.call("--json", rc=2)
        state.unlink()
        self.assertEqual(self.read()["rounds_seen"], 2)

    def test_a_proof_source_that_does_not_open_refuses_the_report(self):
        self.write([trial([item()])])
        for path in (self.weekly / "builder-rotation.jsonl", self.weekly / "run-seed-runs/a.json", self.core_logs / "ops.jsonl",
                     self.logs / "mast/branch-sessions.jsonl"):
            path.mkdir(parents=True)   # a folder there opens for no login, root included
            with self.subTest(source=path.name):
                self.call("--json", rc=2)
            path.rmdir()
        for path in (self.data / "laptop/calls", self.logs / "calls", self.logs / "mast/runs"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("")   # a listing of it fails, where a glob reads it as empty
            with self.subTest(folder=path.name):
                self.call("--json", rc=2)
            path.unlink()
        torn = self.weekly / "run-seed-runs/torn.json"
        torn.write_text("{")   # opens, and is skipped as the export skips it
        self.assertEqual(self.read()["rounds_seen"], 1)

    def test_unreadable_local_record_configuration_closes_report(self):
        self.write([trial([item()])])
        config = self.t / "usage.json"
        config.write_text("{")
        with self.subTest(config="malformed"):
            self.call("--json", rc=2)
        config.unlink()
        config.symlink_to(self.t / "missing-usage.json")
        with self.subTest(config="dangling"):
            self.call("--json", rc=2)

    def test_bar_and_ambiguous_followups(self):
        for bar, severity, file, more, want in (
                ("s1", "S2", "a.py", {}, 0), ("s1", "S?", "a.py", {}, 1),
                ("code", "S1", "tests/a.py", {}, 0), ("code", "S2", "./.claude/rules/a.md", {"judge": ".claude/"}, 1),
                ("s1", "S2", "a.py", {"judge_path": True}, 0),
                ("class-a", "S2", "a.py", {}, 1), ("any", "S3", "a.py", {}, 0)):
            r = trial([item(severity=severity, file=file, at_bar=bool(want))])
            r.update(bar=bar, at_bar=want, **more)
            self.write([r, rnd(2)])
            self.assertEqual(self.read()["extra_fix_rounds"], want, (bar, severity, file, more))
        for severity in ("S?", "?"):
            r = trial([item(severity=severity, **{"class": "?"})])
            r["bar"] = "class-a"
            self.write([r, rnd(2)])
            self.assertEqual(self.read()["extra_fix_rounds"], 1)
        for rows, gap in (([item(())], 1), ([item()], 2)):
            r = rnd(2, rows)
            r["at_bar"] = gap
            self.write([trial([item()]), r, rnd(3)])
            got = self.read()
            self.assertEqual((got["ambiguous_followup_loops"], got["extra_fix_rounds"]), (1, 0))

    def test_since_only_filters_local_metrics_and_off_preserves_count(self):
        self.write([trial()])
        got = self.read("--since", "2026-12-27")
        self.assertEqual((got["complete"], got["count"], got["rounds_seen"]), (True, 30, 0))
        (self.logs / "build-review.jsonl").unlink()
        self.assertIs(self.read()["complete"], True)
        self.env["TR_STATUS"] = json.dumps(dict(state="off", count=30, cap=0, complete=False))
        self.assertEqual((self.read()["state"], self.read()["complete"], self.read()["count"]), ("off", False, 30))
        for code in (4, 7):
            self.env.update(TR_EXIT=str(code), TR_STATUS='{"state":"unread"}')
            self.assertEqual((self.read()["complete"], self.read()["count"]), ("unknown", "unknown"))

    def test_usage_fence_custom_root_nested_globs_and_malformed_text(self):
        shut = self.projects / "lab/team/inner"
        shut.mkdir(parents=True)
        (self.projects / "alias").symlink_to(shut, target_is_directory=True)
        paths = ["lab/team/inner", "inner", "?", str(self.t / "elsewhere"), str(self.projects / "alias"),
                 str(self.projects / "shop/../lab/team"), str(self.projects / "lab"), "shop\x00", "shop\ud800"]
        for path in paths:
            self.write([trial([item()])], project=path, repo=None if path == "inner" else path)
            got = self.read()
            self.assertEqual((got["rounds_seen"], got["fenced_omitted"]), (0, 1), repr(path))
        for text in ("see lab/team/inner/a.py", "x\x00", "x\ud800"):
            self.write([trial([item(note=text)])])
            self.assertEqual(self.read()["rounds_seen"], 0)
        self.write([trial()])
        self.assertEqual(self.read()["rounds_seen"], 1)  # no local calls/*.csv needed
        self.reg.write_text("{")
        self.call("--json", rc=2)

    def test_missing_registry_overlay_and_bad_peer_config_close_the_report(self):
        self.write([trial()])
        nodes = self.cfg / "wharf-runs/nodes/qz-node"
        nodes.mkdir(parents=True)
        (nodes / "scope").symlink_to(self.t / "missing")
        self.call("--json", rc=2)
        (nodes / "scope").unlink()
        self.reg.unlink()
        self.reg.symlink_to(self.t / "lost-registry")
        self.call("--json", rc=2)
        self.reg.unlink()
        self.call("--json", rc=2)  # a missing registry closes the report without an overlay too
        self.reg.write_text(json.dumps(self.registry))
        (self.cfg / "regatta/overlay").symlink_to(self.t / "lost-overlay")
        self.call("--json", rc=2)


if __name__ == "__main__":
    unittest.main()
