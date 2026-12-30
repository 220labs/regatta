#!/usr/bin/env bash
# `ops bound` where a bug's words wait for their verdict, and where a list or a state is read in part (backlog-flow S3): the
# cases run on ops_bound.py's stand-in for GitHub, in their own process. Nothing live is read.
#   bash modules/lighthouse/tests/ops_bound_waits.sh
set -eu
C="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d) || exit 2
[ -n "$T" ] && [ -d "$T" ] || exit 2
trap 'rm -rf "$T"' EXIT
export HOME="$T/hm" REGATTA_CONFIG="$T/config"
unset LIGHTHOUSE_DESK CLAUDE_UNATTENDED REGATTA_UNATTENDED AUTOFINISH_CALLER_UNATTENDED
mkdir -p "$HOME" "$T/config"
cat > "$T/waits.py" <<'PY'
import contextlib
import fcntl
import importlib.util
import io
import json
import sys
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("bound_cases", sys.argv[3])
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)
DAY_FIXED = C.OPS.parents[2] / "plumb/lib/day_fixed.py"


class Waits(C.Bound):
    def test_a_bug_in_the_queue_waits_though_its_old_verdict_names_no_text(self):
        for n, age in ((1, 40), (2, 30), (3, 20)):
            self.issue(n, age)   # a verdict of before `body_sha`
        self.logs.mkdir(exist_ok=True)
        C.ops.classify_state_file().write_text(json.dumps({"pending": {"log#1": {"row": {}, "tries": 0}}}))
        self.run_at(0)
        self.assertEqual([self.labels(n) for n in (1, 2, 3)], [["bug"], ["bug", "latent"], ["bug"]])

    def test_a_held_bug_with_new_words_does_not_expire_on_the_old(self):
        for n in (1, 2, 3, 4):
            self.issue(n, 40, labels=["held"])
        self.verdicts[0]["body_sha"] = C.ops.body_sha(self.issues[1]["body"])
        self.issues[1]["body"] += "\nIt also loses data."
        self.logs.mkdir(exist_ok=True)
        C.ops.classify_state_file().write_text(json.dumps({"pending": {   # 3: judged under its label, only looked at again
            "log#2": {"row": {}, "tries": 0}, "log#3": {"row": {}, "tries": 0, "held": True}}}))
        self.run_at(28.5)
        self.assertEqual([self.state(n)[0] for n in (1, 2, 3, 4)], ["open", "open", "closed", "closed"])

    def test_a_window_longer_than_what_is_kept(self):
        self.cfg["lighthouse/bug-bound-days"] = ["120"]
        for n in range(1, 4):
            self.issue(n, n)
        for n in range(21, 25):
            self.fixed(n, days=100, linked=False)
            self.issues[n]["created_at"] = C.iso(C.T0 - 110 * C.DAY)
            self.pulls[100 + n]["head"]["ref"] = "claude/h/2027-01-01-bug-%d" % n
        counts, _ = self.run_at(0)
        self.assertEqual((counts["demo"]["fixed"], counts["demo"]["over"]), (4, 0))

    def test_a_window_raised_past_what_is_kept_after_months(self):
        for day in range(0, 200, 19):   # a close no pull request fixed, each pass: the list of merges is read on for it
            self.now = C.T0 + day * C.DAY
            self.fixed(300 + day, linked=False)
            if day == 95:
                for n in range(21, 25):   # fixed on a branch named after the key alone
                    self.fixed(n, linked=False)
                    self.pulls[100 + n]["head"]["ref"] = "claude/h/2027-01-01-bug-%d" % n
            self.run_at(day)
        for n in (1, 2, 3):
            self.issue(n, -199)
        self.cfg.update({"lighthouse/bug-bound-days": ["120"], "lighthouse/bug-bound-floor": ["1"]})
        counts, _ = self.run_at(200)
        self.assertEqual((counts["demo"]["fixed"], counts["demo"]["over"]), (4, 0))
        self.assertEqual([self.labels(n) for n in (1, 2, 3)], [["bug"]] * 3)

    def hand_over(self, n):
        self.logs.mkdir(exist_ok=True)
        (self.logs / "ops-land.json").write_text(json.dumps({"bugs": {"log#%d" % n: {"state": "linked", "hand": True}}}))

    def test_a_bug_the_judge_hands_over_during_the_pass(self):
        for n, age in ((1, 40), (2, 30), (3, 20)):
            self.issue(n, age)
        with patch.object(C.B.Pass, "judge_fixed", lambda p: self.hand_over(1) or {}):
            _, rows = self.run_at(0)
        self.assertEqual(([self.labels(n) for n in (1, 2, 3)], [r.get("why") for r in rows]), ([["bug"]] * 3, ["a fix has it"]))

    def test_a_held_bug_the_judge_hands_over_during_the_pass(self):
        self.issue(1, 40, labels=["held"])
        with patch.object(C.B.Pass, "judge_fixed", lambda p: self.hand_over(1) or {}):
            self.run_at(28.5)
        self.assertEqual((self.state(1), self.writes), (("open", ["bug", "held"]), []))

    def test_nothing_moves_beside_a_land_pass(self):
        for n in (1, 2, 3):
            self.issue(n, n)
        with patch.object(C.ops, "land_lock", lambda: None):
            _, rows = self.run_at(0)
        self.assertEqual(([r.get("why") for r in rows], self.writes), (["a land pass is running"], []))
        self.run_at(0.1)
        self.assertEqual(self.labels(3), ["bug", "latent"])

    def test_the_comment_of_a_second_move_is_told_later(self):
        for n, age in ((1, 40), (2, 1), (3, 1)):
            self.issue(n, age)
        self.run_at(0)
        self.issues[1].update(labels=[{"name": "bug"}], updated_at=C.iso(C.T0 + 1800))
        for n in (2, 3):   # filed later; no comment follows, so the first move's is read again each pass
            self.issues[n].update(created_at=C.iso(C.T0 + C.DAY), updated_at=C.iso(C.T0 + C.DAY))
        self.cfg["lighthouse/bug-bound-floor"] = ["3"]
        self.run_at(0.1)   # a person took it off: seen then
        self.cfg["lighthouse/bug-bound-floor"] = ["2"]
        self.refuse_write = "comments$"
        self.run_at(2, code=3)
        self.assertEqual((self.labels(1), len(self.comments[1])), (["bug", "latent"], 1))
        self.refuse_write = None
        self.run_at(2.1)
        self.assertEqual(len(self.comments[1]), 2)

    def test_an_expiry_that_never_landed_is_no_reopening(self):
        self.issue(1, 20, cls="B", labels=["latent"])
        real = self.write

        def write(method, path, body):
            if method == "PATCH":
                self.refuse = "issues/1$"   # nor does the look after it read
                raise C.ops.Refused("gh took over 60 s")
            real(method, path, body)
        with patch.object(C.ops, "gh_write", write):
            self.run_at(20, code=3)
        self.refuse = None
        for day in (20.1, 21.2, 21.3):   # its label goes first
            self.run_at(day)
        self.assertEqual((self.state(1), len(self.comments[1])), (("closed", ["bug", "expired", "latent"]), 1))

    def test_an_expired_bug_a_person_reopened_is_seen_then(self):
        self.issue(1, 20, cls="B", labels=["latent"])
        self.run_at(20)
        self.issues[1].update(state="open", closed_at=None, labels=[{"name": "bug"}, {"name": "latent"}], updated_at=C.iso(self.now + 600))
        self.events[1].append({"event": "reopened", "created_at": C.iso(self.now + 600)})
        self.run_at(21)
        self.assertEqual((self.state(1)[0], C.B.load_state(C.ops.OPS, "ex/log")["back"]["1"]), ("open", C.T0 + 20 * C.DAY + 600))

    def test_a_linked_pull_request_that_does_not_read_leaves_the_other_looks(self):
        self.fixed(11)
        self.pull(150, at=self.now - 2 * C.DAY, title="Fix [bug-11]")
        self.refuse = "pulls/111$"
        self.assertEqual(self.run_at(0)[0]["demo"]["fixed"], 1)

    def test_refused_comments_end_the_moves(self):
        for n in range(1, 13):
            self.issue(n, n)
        self.refuse_write = "comments$"
        self.run_at(0, code=3)
        self.assertEqual(sum("latent" in self.labels(n) for n in range(1, 13)), C.B.FAILS_MAX)

    def test_a_label_spelled_with_a_capital_reads_back(self):
        self.issue(1, 20, cls="B", labels=["latent"])
        real = self.write

        def write(method, path, body):
            real(method, path, body)
            self.issues[1]["labels"] = [{"name": x.capitalize() if x == "expired" else x} for x in C.B.labels_of(self.issues[1])]
        with patch.object(C.ops, "gh_write", write):
            self.run_at(20)
        self.assertEqual(self.issues[1]["state"], "closed")

    @unittest.skipUnless(DAY_FIXED.exists(), "plumb's day_fixed is not here")
    def test_an_expiry_reads_as_a_closers(self):
        day_fixed = C.common.load_source("day_fixed_for_bound", str(DAY_FIXED))
        self.issue(1, 20, cls="B", labels=["latent"])
        self.issue(2, 40, labels=["held"])
        self.run_at(28.5)
        for n in (1, 2):
            said = self.comments[n][-1]["body"]
            self.assertTrue(day_fixed.proof_of(said, day_fixed.AFTER_CLOSE[1:]), said)

    def undo(self, day):
        """`ops bound --reopen` of the day the stand-in's clock says, a while on."""
        self.now = C.T0 + int(day * C.DAY)
        with patch.object(C.ops, "ops_host", lambda: (0, None)), patch.object(C.common, "unattended_caller", lambda: None), \
                patch.object(C.B.time, "time", lambda: self.now):
            return self.cli("--reopen", C.iso(C.T0)[:10])

    def test_reopen_with_no_day_is_refused(self):
        a = C.ops.argparse.Namespace(limit=None, arm=False, off=False, check=False, reopen="", json=False)
        err = io.StringIO()
        with patch.object(C.ops.OPS.ops_land, "owner_only", lambda *_: None), contextlib.redirect_stderr(err):
            self.assertEqual(C.B.cmd(C.ops.OPS, a), 2)
        self.assertIn("--reopen takes a day", err.getvalue())

    def test_reopen_leaves_a_repo_out_of_reach(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        self.run_at(20)
        self.places = {"demo": C.ops.PLACE_GONE[0]}
        code, said = self.undo(20.1)
        self.assertEqual((code, self.state(1)[0]), (0, "closed"), said)
        self.assertIn("1 left closed", said)
        self.places = {"demo": "the guarded list does not read"}
        self.assertEqual((self.undo(20.1)[0], self.state(1)[0]), (3, "closed"))
        self.places = {}
        self.assertEqual((self.undo(20.1)[0], self.state(1)), (0, ("open", ["bug", "latent"])))

    def test_the_pass_after_a_reopen_reads_no_events(self):
        for n in range(1, 21):
            self.issue(n, 90, cls="B", labels=["latent"])
        self.run_at(20)
        self.assertEqual(self.undo(20.1)[0], 0)
        self.reads.clear()
        self.run_at(20.2)
        self.assertEqual([r for r in self.reads if "/events" in r], [])
        self.assertEqual(C.B.load_state(C.ops.OPS, "ex/log")["expired"], {})

    def test_a_reopen_waits_for_the_hourly_pass(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        self.run_at(20)
        with open(self.logs / "bound.lock", "a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual((self.undo(20.1)[0], self.state(1)[0]), (3, "closed"))

    def test_a_fix_the_judge_has_yet_to_hand_over(self):
        self.issue(1, 20, cls="B", labels=["latent"])
        for n, age in ((2, 40), (3, 30), (4, 20)):
            self.issue(n, age)
        self.logs.mkdir(exist_ok=True)
        owed = {n: {"verdict": "fixed", "at": C.T0 + 14 * C.DAY} for n in ("1", "2")}
        (self.logs / "ops-judge.json").write_text(json.dumps({"log": "ex/log", "owed": owed}))
        self.run_at(14.1)
        self.assertEqual((self.state(1), self.state(2)), (("open", ["bug", "latent"]), ("open", ["bug"])))
        self.run_at(21.2)   # the judge drops one a week old
        self.assertEqual(self.state(1)[0], "closed")

    def test_an_alarm_is_never_touched(self):
        self.issue(1, 40, cls="B", labels=["override"])
        self.issue(2, 40, cls="B", labels=["latent", "stall"])
        for day in (0, 14.1, 28.5):
            self.run_at(day)
        self.assertEqual((self.state(1), self.state(2)), (("open", ["bug", "override"]), ("open", ["bug", "latent", "stall"])))

    def test_a_link_beside_the_closing_comment_is_no_proof(self):
        self.fixed(11, linked=False)
        closed = self.now - C.DAY
        self.say(11, "It no longer reproduces.", at=closed)
        self.say(11, "unrelated, but see demo#150", at=closed + 600, by=C.STRANGER)
        self.pull(150, at=self.now - 3 * C.DAY, title="another thing")
        self.assertEqual(self.run_at(0)[0]["demo"]["fixed"], 0)

    def test_a_label_added_as_the_bug_closes_or_opens_stays(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        real = self.write

        def write(method, path, body):
            if method == "PATCH":
                self.issues[1]["labels"].append({"name": "ui" if body["state"] == "closed" else "docs"})
            real(method, path, body)
        with patch.object(C.ops, "gh_write", write):
            self.run_at(20)
            self.assertEqual(self.state(1), ("closed", ["bug", "expired", "latent", "ui"]))
            self.undo(20.1)
        self.assertEqual(self.state(1), ("open", ["bug", "docs", "latent", "ui"]))

    def test_a_close_refused_after_its_label_keeps_the_clock(self):
        self.issue(1, 20, cls="B", labels=["latent"])
        self.refuse_write = "^PATCH"
        self.run_at(20, code=3)
        self.assertEqual(self.state(1), ("open", ["bug", "latent"]))
        self.refuse_write = "^PATCH|^DELETE"
        self.run_at(21.2, code=3)
        self.assertEqual(self.state(1), ("open", ["bug", "expired", "latent"]))
        self.refuse_write = None
        for day in (21.3, 22.3, 22.4):   # the label goes a day on, and the next pass closes the bug
            self.run_at(day)
        self.assertEqual((self.state(1)[0], len(self.comments[1])), ("closed", 1))

    def test_a_sighting_just_before_the_close_leaves_no_closing_comment(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        real, first = self.write, []

        def write(method, path, body):
            real(method, path, body)
            if not first:   # right after the expiry's first write
                first.append(self.seen(1))
        with patch.object(C.ops, "gh_write", write):
            _, rows = self.run_at(20)
        self.assertEqual([(r["event"], r.get("why")) for r in rows], [("left", "it changed as it was being closed")])
        self.assertEqual((self.state(1), len(self.comments[1])), (("open", ["bug", "latent"]), 1))   # the sighting alone
        st = C.B.load_state(C.ops.OPS, "ex/log")
        self.assertEqual((st["expired"], st["owed"]), ({}, {}))
        self.run_at(33.9)
        self.assertEqual(self.state(1)[0], "open")
        self.run_at(34.1)
        self.assertEqual((self.state(1)[0], len(self.comments[1])), ("closed", 2))

    def test_a_close_whose_comment_failed_is_told_later(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        self.refuse_write = "comments$"
        _, rows = self.run_at(20, code=3)
        self.assertEqual([r["event"] for r in rows], ["owed", "expired"])
        self.assertEqual((self.state(1), 1 in self.comments), (("closed", ["bug", "expired", "latent"]), False))
        self.refuse_write = None
        self.run_at(20.1)
        self.run_at(20.2)
        self.assertEqual([c["body"][:41] for c in self.comments[1]], ["Closed as not planned: this latent bug wa"])
        self.assertEqual(C.B.load_state(C.ops.OPS, "ex/log")["owed"], {})

    def test_a_close_that_did_not_read_back_is_told_later(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        real = self.write

        def write(method, path, body):
            real(method, path, body)
            if method == "PATCH":
                self.refuse = "issues/1$"
        with patch.object(C.ops, "gh_write", write):
            self.run_at(20, code=3)
        self.assertEqual((self.state(1)[0], 1 in self.comments), ("closed", False))
        self.refuse = None
        self.run_at(21.1)   # past its day's rest
        self.assertEqual((self.state(1)[0], len(self.comments[1])), ("closed", 1))

    def test_a_close_whose_label_came_off_is_told_once(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        real = self.write

        def write(method, path, body):
            real(method, path, body)
            if method == "PATCH":   # a `Seen again` crossing the close takes `expired` off
                self.issues[1]["labels"] = [{"name": "bug"}, {"name": "latent"}]
        with patch.object(C.ops, "gh_write", write):
            self.run_at(20)
        self.assertEqual((self.state(1), len(self.comments[1])), (("closed", ["bug", "latent"]), 1))
        self.run_at(21.1)
        self.assertEqual((self.state(1)[0], len(self.comments[1])), ("closed", 1))

    def test_a_reopen_finds_a_close_whose_comment_is_owed(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        self.refuse_write = "comments$"
        self.run_at(20, code=3)
        self.refuse_write = None
        self.assertEqual((self.undo(20.1), self.state(1)), ((0, "ops bound: 1 reopened\n"), ("open", ["bug", "latent"])))
        self.run_at(20.2)
        self.assertFalse(self.comments.get(1))   # open again: told nothing

    def test_an_owed_closing_comment_is_dropped_once_the_close_is_undone(self):
        for n in (1, 2, 3):
            self.issue(n, 90, cls="B", labels=["latent"])
        self.refuse_write = "comments$"
        self.run_at(20, code=3)
        self.refuse_write = None
        at = self.now + 600
        self.seen(1, at)   # the pass reopens it
        self.issues[2].update(state="open", state_reason=None, closed_at=None, updated_at=C.iso(at))   # a person did
        self.events[2].append({"event": "reopened", "created_at": C.iso(at)})
        self.issues[3].update(state_reason="completed", closed_at=C.iso(at), updated_at=C.iso(at))   # closed again as fixed
        self.run_at(20.1)
        self.assertEqual([self.state(n)[0] for n in (1, 2, 3)], ["open", "open", "closed"])
        self.assertFalse([c for cs in self.comments.values() for c in cs if "Clos" in c["body"][:4]])
        self.assertEqual(C.B.load_state(C.ops.OPS, "ex/log")["owed"], {})

    def test_a_close_refused_keeps_the_moves_owed_comment(self):
        for n, age in ((1, 40), (2, 1), (3, 1)):
            self.issue(n, age)
        self.refuse_write = "comments$|^PATCH"
        self.run_at(0, code=3)
        st = C.B.load_state(C.ops.OPS, "ex/log")
        owed = st["owed"]["1"]
        self.assertIn("Moved to `latent`", owed)
        with patch.object(C.B.Pass, "mend", lambda p: None):   # no room for it that day
            self.run_at(20, code=3)
        self.assertEqual((self.state(1)[0], C.B.load_state(C.ops.OPS, "ex/log")["owed"]["1"]), ("open", owed))

    def test_an_edit_of_an_old_sighting_reopens_nothing(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        self.seen(1, C.T0 - 60 * C.DAY)
        self.run_at(20)
        self.comments[1][0].update(updated_at=C.iso(C.T0 + 27 * C.DAY))
        self.issues[1]["updated_at"] = C.iso(C.T0 + 27 * C.DAY)
        self.run_at(27.1)
        self.assertEqual(self.state(1)[0], "closed")

    def test_a_pass_with_no_intake_state_forgets_no_held_bug(self):
        for n in (1, 2):
            self.issue(n, 1, labels=["held"], imp=None)
        self.intake()
        self.assertEqual(self.classified(), [1, 2])
        C.ops.save_intake_state({"repos": {"log": {"skip": "HTTP 502"}}})   # lost, and the logbook did not read
        self.assertEqual(self.classified(), [])
        self.assertEqual((self.intake(), self.classified()), (["seen"] * 2, []))

    def test_an_owed_comment_is_dropped_with_its_repo_out_of_reach(self):
        for n in (1, 2, 3):
            self.issue(n, n)
        self.refuse_write = "comments$"
        self.run_at(0, code=3)
        self.assertEqual(self.labels(3), ["bug", "latent"])
        self.refuse_write, self.places["demo"] = None, C.ops.PLACE_GONE[0]
        before = len(self.writes)
        self.run_at(1.1)
        self.assertEqual((self.writes[before:], C.B.load_state(C.ops.OPS, "ex/log")["owed"]), ([], {}))

    def test_an_arming_taken_back_ends_a_running_pass(self):
        for switch in ("arm", "armed_at"):
            with self.subTest(switch):
                self.setUp()
                for n in range(1, 7):
                    self.issue(n, n)
                real = C.ops.gh_write

                def write(*a, switch=switch, real=real):
                    setattr(self, switch, None)
                    return real(*a)
                with patch.object(C.ops, "gh_write", write):
                    self.run_at(0)
                self.assertEqual(sum("latent" in self.labels(n) for n in self.issues), 1)
                self.assertIn("taken back", self.summary)

    def test_an_edited_latent_bug_is_judged_again(self):
        for n in (1, 2):
            self.issue(n, 40, labels=["latent"])
            self.verdicts[-1]["body_sha"] = C.ops.body_sha(self.issues[n]["body"])
        self.issue(3, 40, cls="B", labels=["latent"])
        self.run_at(0)
        self.issues[1]["body"] += "\nIt also deletes the user's data."
        self.run_at(14.1)
        self.assertEqual([self.state(n) for n in (1, 2, 3)], [
            ("open", ["bug"]), ("closed", ["bug", "expired", "latent"]), ("closed", ["bug", "expired", "latent"])])

    def test_an_edited_latent_bug_whose_old_verdict_names_no_text_is_judged_again(self):
        self.logs.mkdir(exist_ok=True)
        kept = {}
        for n in (1, 2, 3):
            self.issue(n, 40, labels=["latent"])   # a verdict of before `body_sha`
            kept["log#%d" % n] = [C.ops.body_sha(self.issues[n]["body"]), None]
        C.ops.classify_state_file().write_text(json.dumps({"aside": {"log#1": kept["log#1"]}, "done": {"log#2": kept["log#2"], "log#3": kept["log#3"]}}))
        self.run_at(0)
        for n in (1, 2):
            self.issues[n]["body"] += "\nIt also deletes the user's data."
        self.run_at(14.1)
        self.assertEqual([self.state(n) for n in (1, 2, 3)], [
            ("open", ["bug"]), ("open", ["bug"]), ("closed", ["bug", "expired", "latent"])])

    def test_an_edited_bug_is_not_held_on_its_old_verdict(self):
        for n, labels in ((1, ()), (2, ["latent"]), (3, ())):
            self.issue(n, 1, labels=labels, imp=4)
            self.verdicts[-1]["body_sha"] = C.ops.body_sha(self.issues[n]["body"])
        for n in (1, 2):
            self.issues[n]["body"] += "\nIt is only a typo."
        self.run_at(0)   # 2: `latent` off, or classify never reads its new text
        self.assertEqual([self.labels(n) for n in (1, 2, 3)], [["bug"], ["bug"], ["bug", "held"]])

    def test_reopen_leaves_a_persons_close_after_one_that_never_landed(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        real = self.write

        def write(method, path, body):
            if method == "PATCH":
                self.refuse = "issues/1$"
                raise C.ops.Refused("gh took over 60 s")
            real(method, path, body)
        with patch.object(C.ops, "gh_write", write):
            self.run_at(20, code=3)
        self.refuse, at = None, C.iso(self.now + 3 * 3600)
        self.issues[1].update(state="closed", state_reason="not_planned", closed_at=at, updated_at=at)
        self.assertEqual((self.undo(20.2), self.state(1)[0]), ((0, "ops bound: 0 reopened\n"), "closed"))

    def test_reopen_finds_a_close_whose_owed_comment_was_dropped(self):
        self.issue(1, 90, cls="B", labels=["latent"])
        self.refuse_write = "comments$"
        self.run_at(20, code=3)
        self.refuse_write, self.places["demo"] = None, C.ops.PLACE_GONE[0]
        self.run_at(20.1)
        self.assertEqual(C.B.load_state(C.ops.OPS, "ex/log")["owed"], {})
        self.places = {}
        self.assertEqual((self.undo(20.2), self.state(1)[0]), ((0, "ops bound: 1 reopened\n"), "open"))

    def test_a_busy_land_lock_costs_no_room(self):
        for n in range(1, 9):
            self.issue(n, n)
        self.issue(9, 1, size="m")
        with patch.object(C.ops, "land_lock", lambda: None), patch.object(C.B, "ACTS_MAX", 3):
            self.run_at(0)
        self.assertEqual(([m for m, *_ in self.writes], self.labels(9)), (["POST"], ["bug", "held"]))

    def test_a_label_or_an_issue_gone_is_read_by_its_status(self):
        for n in (1, 2, 3):
            self.issue(n, n)
        self.refuse_write = "comments$"
        self.run_at(0, code=3)
        self.refuse_write = None
        self.issues[1]["labels"].append({"name": "expired"})
        real = C.ops.gh_write

        def write(method, path, body):
            if method == "DELETE" or path.endswith("/comments"):
                raise C.ops.Refused("gh exited 1: a hint on the token's scopes", status=404 if method == "DELETE" else 410)
            return real(method, path, body)
        with patch.object(C.ops, "gh_write", write):
            self.run_at(1.1)   # no failed write: exit 0
        self.assertEqual(C.B.load_state(C.ops.OPS, "ex/log")["owed"], {})

    def test_a_dry_pass_that_read_in_part_tells_no_move_again(self):
        self.armed_at = None
        for n in range(1, 7):
            self.issue(n, n)
        told = [len([r for r in self.run_at(0)[1] if r["event"] == "would"])]
        for day, unread in ((0.1, {"demo": 1}), (0.2, {})):
            with patch.object(C.B.Pass, "judge_fixed", lambda p, unread=unread: unread):
                told.append(len([r for r in self.run_at(day)[1] if r["event"] == "would"]))
        self.assertEqual(told, [4, 0, 0])

    def test_an_arming_made_anew_ends_a_running_pass(self):
        for n in (1, 2, 3):
            self.issue(n, 1, cls="B", labels=["latent"])
        real = C.ops.gh_write

        def write(*a):
            self.armed_at = self.now
            return real(*a)
        with patch.object(C.ops, "gh_write", write):
            self.run_at(20)
        self.assertEqual([self.state(n)[0] for n in (1, 2, 3)], ["closed", "open", "open"])

    def test_a_fix_marked_not_planned_leaves_the_count_for_good(self):
        self.fixed(11)
        self.assertEqual(self.run_at(0)[0]["demo"]["fixed"], 1)
        self.issues[11].update(state_reason="not_planned", updated_at=C.iso(C.T0 + 60))   # its closed_at stays
        self.assertEqual([self.run_at(h / 24)[0].get("demo", {}).get("fixed", 0) for h in (1, 2, 3)], [0, 0, 0])
        self.assertEqual([w[0] for w in self.writes], ["POST", "DELETE"])

    def test_a_state_file_that_does_not_read_changes_nothing(self):
        self.issue(1, 1, cls="B", labels=["latent"])
        self.logs.mkdir(exist_ok=True)
        for name in ("ops-land.json", "ops-bound.json", "classify-state.json"):
            with self.subTest(name):
                (self.logs / name).write_text('{"bugs": {"log#1": {"state"')
                self.nothing(20, "%s does not read" % name)
                (self.logs / name).unlink()
        torn = (self.logs / "ops-land.json").write_text
        with patch.object(C.B.Pass, "judge_fixed", lambda p: torn("{") and {}):   # torn once the lists are read
            self.run_at(20, code=3)
        self.assertEqual((self.state(1)[0], self.writes), ("open", []))


own = [n for n in vars(Waits) if n.startswith("test_")]   # its own cases: ops_bound.sh runs the ones it inherits
sys.exit(not unittest.TextTestRunner().run(unittest.TestSuite(Waits(n) for n in own)).wasSuccessful())
PY
python3 "$T/waits.py" "$C/bin/ops" "$T" "$C/tests/ops_bound.py"
