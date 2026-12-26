"""A vendor's land-split handed from one clone to another over a bare origin, with the real build-review (early-redesign
S11), loaded by test_vendor.sh through test_vendor.py."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import vendorhandover as hand
import vendorlib as v

B = Path(hand.__file__).resolve().parent
BRANCH = "claude/laptop/2026-12-22-split-send"
REF = "refs/build-review/" + BRANCH
DOC, BRIEF = "docs/plan.md", "docs/handoff/2026-12-22-split-send.md"
PLAN = ("# Plan (design, 2026-12-22)\n\nStatus: building — 0 of 0 decisions answered · action plan: 0 of 1 steps done\n\n"
        "## Action plan\n\n- **S1 — build it** — the thing · session `sr-worker` | project `shop` · status: not started\n\n"
        "## Open feedback\n")
# build-review on the full lane, as test_build_review.sh pins it: the trip needs more rounds than a small diff's cap
ATTENDED_HIT = "round 1 found=2 source=attended session=p armed=B road=ask"
GO_ON = "continue session=q by=user source=attended"
FULL = ("import sys\nsys.path.insert(0, %r)\nimport vendorhandover\nm = vendorhandover.review_tool()\n"
        "m.review_lane = lambda wt, head=None, full=False, base=None: {'name': 'full', 'build_loop': True, 'round_cap': None}\n"
        "sys.exit(m.main(sys.argv[1:]))\n" % str(B))


TRIP = "round 1 found=9 source=finish session=f armed=A road=continue"
WENT_ON = "continue session=f by=rule hit={top} cap=5 window=9/1"


class SplitHandoverTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.t = Path(tmp.name).resolve()
        cfg = self.t / "cfg/wharf-runs"
        cfg.mkdir(parents=True)
        for key, value in (("diverge-mode", "arm"), ("build-review-rounds", "5"), ("builder-oversight", "codex=all")):
            (cfg / key).write_text(value + "\n")
        (self.t / "full.py").write_text(FULL)
        (self.t / "repos.json").write_text(json.dumps({"repos": {}, "scopes": {"open": {"repos": ["*"]}}}))
        # patch.dict puts every name back, the ones unset here included
        env = patch.dict(os.environ, {"REGATTA_CONFIG": str(self.t / "cfg"), "BUILDERCOIN_PUBLISH": "off",
                                      "CLAUDE_REPOS_JSON": str(self.t / "repos.json")})
        env.start()
        self.addCleanup(env.stop)
        for k in ("CLAUDE_CODE_SESSION_ID", "REGATTA_BUILD_AGENT", "BUILD_REVIEW_KIND", "CLAUDE_UNATTENDED"):
            os.environ.pop(k, None)
        self.origin = self.t / "origin.git"
        v.git(self.t, "init", "-q", "--bare", "-b", "main", str(self.origin))
        self.wt = self.t / "sender/shop"
        self.clone(self.wt, None)
        v.git(self.wt, "commit", "-q", "--allow-empty", "-m", "init")
        v.git(self.wt, "push", "-q", "origin", "HEAD:refs/heads/main")
        v.git(self.wt, "fetch", "-q", "origin")
        v.git(self.wt, "checkout", "-q", "-b", BRANCH)
        (self.wt / BRIEF).parent.mkdir(parents=True)
        (self.wt / DOC).write_text(PLAN)
        (self.wt / BRIEF).write_text("Task: Build S1 of %s\nSteps: S1 of %s\n" % (DOC, DOC))
        v.git(self.wt, "add", "docs")
        v.git(self.wt, "commit", "-qm", "plan and brief")
        self.record = self.t / "run.json"

    def clone(self, to, branch):
        to.parent.mkdir(parents=True)
        v.git(self.t, "clone", "-q", *(("-b", branch) if branch else ()), str(self.origin), str(to))
        for k, val in (("user.useConfigOnly", "true"), ("user.name", "t"), ("user.email", "t")):
            v.git(to, "config", k, val)

    @contextlib.contextmanager
    def on(self, host, session=None):
        """HOST's own logs, and the vendor SESSION its commands run in."""
        env = {"BUILD_REVIEW_LOG": str(self.t / host / "log/build-review.jsonl"),
               "REVIEW_GATE_LOG": str(self.t / host / "log/review-gate.jsonl")}
        if session:
            env.update(CLAUDE_CODE_SESSION_ID=session, REGATTA_BUILD_AGENT="codex")
        with patch.dict(os.environ, env):
            yield

    def br(self, wt, verb, *args, rc=0):
        r = subprocess.run([sys.executable, str(self.t / "full.py"), verb, str(wt), *args], capture_output=True, text=True)
        self.assertEqual(r.returncode, rc, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def rounds(self):
        """The builder's rounds up to the second trip, on the split road."""
        with self.on("sender", "one"):
            for i, n in enumerate((9, 8, 7, 7, 6, 6)):
                report = self.t / ("verdicts-%d" % i)
                report.write_text("".join("a.py:%d — [S2] a defect\nverdict: WRONG\nevidence: traced, x=1 gives 2\n\n" % k
                                          for k in range(n)))
                self.br(self.wt, "round", "--verdicts", str(report), "--fixed", str(n), "--check", "green", rc=6 if i == 5 else 0)

    def trip(self):
        """The rounds, their split written and S1 stamped, the tip on origin."""
        self.rounds()
        with self.on("sender", "one"):
            self.br(self.wt, "split")
        text = (self.wt / DOC).read_text()
        self.assertIn("· status: not started", text)
        (self.wt / DOC).write_text(text.replace("· status: not started", "· status: done 2026-12-22 " + BRANCH, 1))
        v.git(self.wt, "commit", "-qam", "stamp S1")
        v.git(self.wt, "push", "-q", "origin", BRANCH)

    def run_record(self, wt, session, **more):
        tip = v.git(wt, "rev-parse", "HEAD")
        run = dict(mode="vendor", agent="codex", session=session, branch=BRANCH, tip=tip, repo=str(wt), started=1,
                   ended=int(time.time()), outcome="clean", review_mode="build", rounds=6, dispatch_mode="default",
                   last_answer="Built.")
        self.record.write_text(json.dumps(dict(run, **more)))
        return tip

    def gate_row(self, host, tip):
        log = self.t / host / "log/review-gate.jsonl"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(json.dumps(dict(branch=BRANCH, project="shop", phase="build", head=tip, ts="2026-12-22T10:00:00Z")) + "\n")

    def sent(self):
        """A split with its rounds, ended on origin, and the run's record beside a gate row."""
        self.trip()
        with self.on("sender", "one"):
            self.br(self.wt, "end", "--outcome", "land-split")
        tip = self.run_record(self.wt, "one")
        self.gate_row("sender", tip)
        return tip

    def spec(self, wt, host="sender", rc=0):
        out = self.t / "spec.json"
        out.unlink(missing_ok=True)
        with self.on(host), contextlib.redirect_stdout(io.StringIO()) as said:
            got = hand.handover_spec(wt, self.record, out)
        self.assertEqual(got, rc, said.getvalue() + self.record.read_text())
        return json.loads(out.read_text()) if rc == 0 else json.loads(self.record.read_text()).get("launch")

    def data(self):
        self.sent()
        return self.spec(self.wt)["meta"]["build_record"]

    def receiver(self):
        wt = self.t / "receiver/shop"
        if not wt.exists():
            self.clone(wt, BRANCH)
        return wt

    def receive(self, data, tip=None):
        """What the receiving host answers for a finish at TIP (its HEAD's): None once taken, else the exception."""
        wt = self.receiver()
        with self.on("receiver"), contextlib.redirect_stdout(io.StringIO()):
            try:
                hand.receive(data, wt, BRANCH, tip or v.git(wt, "rev-parse", "HEAD"))
            except (OSError, ValueError) as ex:
                return ex
        return None

    def over(self, *trailers):
        """Origin's round ref with TRAILERS committed over it, as another host writes them; {top} is the ref's tip."""
        tree = subprocess.run(["git", "-C", str(self.origin), "mktree"], input="", capture_output=True, text=True).stdout.strip()
        for line in trailers:
            top = v.git(self.origin, "rev-parse", REF)
            sha = v.git(self.origin, "-c", "user.name=o", "-c", "user.email=o", "commit-tree", tree, "-p", top,
                        "-m", "Another host", "-m", "Build-review: " + line.replace("{top}", top))
            v.git(self.origin, "update-ref", REF, sha)

    def test_a_split_with_rounds_keeps_its_review_and_lands_uncredited_with_its_findings_carried(self):
        data = self.data()
        self.assertEqual((data["run"]["review_mode"], data["review"]["outcome"], len(data["review"]["rounds"]),
                          len(data["gates"])), ("build", "land-split", 6, 1))
        q = v.common.load_source("split_handover_queue", str(B / "dispatch-queue"))
        entry = {"kind": q.FINISH, "repo": str(self.wt), "branch": BRANCH, "tip": data["run"]["tip"], "build_record": data,
                 "finish": {"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop", "origin_has_tip": True}}
        self.assertIsNone(q.finish_bad(json.loads(json.dumps(entry))))
        self.assertIsNone(self.receive(data))
        wt = self.receiver()
        with self.on("receiver"):
            self.br(wt, "gate", "--session", "one")
            self.assertIn("ended land-split", self.br(wt, "covers", "--base", "origin/main", rc=1))
            self.assertIn("a.py:0 — [S2] a defect", self.br(wt, "carried"))
        # the landing's verifier: an S2 those findings name is the new step's, an S1 is counted whatever the split carries
        block = "a.py:0 — [%s] a defect\nverdict: CARRIED\nevidence: traced, x=1 gives 2\n"
        br = hand.review_tool()
        for sev, kept in (("S2", 1), ("S1", 0)):
            text, n = br.carried_text(block % sev, lambda: br.split_stands(wt))
            self.assertEqual((n, "verdict: WRONG" in text), (kept, not kept))

    def test_a_vendors_question_waits_for_its_road_on_origin(self):
        # early-redesign S13: `redesign` writes no item while origin still reads the hit as a split's
        self.rounds()
        hook, asks = self.origin / "hooks/pre-receive", lambda at: v.git(at, "log", "--format=%B", REF).count("road=ask")
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        head = v.git(self.wt, "rev-parse", "HEAD")
        with self.on("sender", "one"):
            self.assertIn("not proved on origin", self.br(self.wt, "redesign", rc=2))
            self.assertEqual((v.git(self.wt, "rev-parse", "HEAD"), asks(self.wt), asks(self.origin)), (head, 0, 0), "taken back")
            # an unproved trailer an earlier try left is sent again, never written twice
            br = hand.review_tool()
            hit = br.open_hit(str(self.wt), BRANCH)[0]
            judged = br.ref_tip(str(self.wt), REF)
            self.assertTrue(br.append(str(self.wt), BRANCH, *br.road_trailer(hit), push=False)[0])
            self.assertIn("moved since its stop was judged", br.road_on_origin(str(self.wt), BRANCH, hit, judged))
            self.assertIn("not proved on origin", self.br(self.wt, "redesign", rc=2))
            self.assertEqual((asks(self.wt), asks(self.origin)), (1, 0))
            hook.unlink()
            self.assertIn("D1 " + DOC, self.br(self.wt, "redesign"))
        self.assertEqual((asks(self.wt), asks(self.origin)), (1, 1))

    def test_another_sessions_record_holds_no_claude_run_to_the_vendors_rule(self):
        self.rounds()
        (self.origin / "hooks/pre-receive").write_text("#!/bin/sh\nexit 1\n")
        (self.origin / "hooks/pre-receive").chmod(0o755)
        with self.on("sender"), patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "two"}):
            self.assertIn("D1 " + DOC, self.br(self.wt, "redesign"))

    def test_code_moved_after_the_last_round_owes_its_own_check(self):
        self.trip()
        (self.wt / "late.py").write_text("raise SystemExit('never checked')\n")
        v.git(self.wt, "add", "late.py")
        v.git(self.wt, "commit", "-qm", "late code")
        v.git(self.wt, "push", "-q", "origin", BRANCH)
        with self.on("sender", "one"):
            self.br(self.wt, "end", "--outcome", "land-split")
        tip = self.run_record(self.wt, "one")
        self.gate_row("sender", tip)
        self.assertIn("late.py moved after its last round", self.spec(self.wt, rc=3))
        self.run_record(self.wt, "one", land_split={"tip": tip, "check": "green"})
        self.assertIsNone(self.receive(self.spec(self.wt)["meta"]["build_record"]))

    def test_an_unjudged_principal_build_leaves_the_record_a_typed_finish_quotes(self):
        self.sent()
        run = dict(json.loads(self.record.read_text()), brief_class="principal-worker")
        self.record.write_text(json.dumps(run))
        v.git(self.wt, "config", "remote.origin.uploadpack", "false")
        with self.on("sender"), contextlib.redirect_stdout(io.StringIO()) as said:
            hand.handover(self.wt, self.record)
        self.assertIn("--handover` on this record again", said.getvalue())
        self.assertNotIn("launch", json.loads(self.record.read_text()))
        rows = (self.t / "sender/log/vendor-builds.jsonl").read_text().splitlines()
        self.assertEqual([json.loads(r)["last_answer"] for r in rows], ["Built."])

    def test_no_recorded_round_selects_land_split_whatever_was_attempted(self):
        self.trip()
        other = self.t / "other/shop"
        self.clone(other, BRANCH)
        with self.on("other", "two"):
            self.br(other, "end", "--outcome", "land-split")
        proof = {"tip": self.run_record(other, "two", rounds=1), "check": "green"}
        self.gate_row("other", proof["tip"])   # the attempt's reviewers left a row, and the record no round
        self.assertIn("no green check", self.spec(other, "other", rc=3))
        self.run_record(other, "two", rounds=1, land_split=dict(proof, check="red"))
        self.assertIn("no green check", self.spec(other, "other", rc=3))
        self.run_record(other, "two", rounds=1, land_split=proof)
        data = self.spec(other, "other")["meta"]["build_record"]
        self.assertEqual((data["run"]["review_mode"], data["review"]["rounds"], data["gates"]), ("land_split", [], []))
        self.assertIsNone(self.receive(data))
        with self.on("receiver"):
            self.assertIn("ended land-split", self.br(self.receiver(), "covers", "--base", "origin/main", rc=1))
        for change in (lambda d: d["run"].update(review_mode="build"), lambda d: d["gates"].append({}),
                       lambda d: d["review"].update(outcome="clean")):
            forged = copy.deepcopy(data)
            change(forged)
            self.assertIsInstance(self.receive(forged), ValueError)

    def test_an_origin_that_does_not_answer_leaves_both_senders_to_try_again(self):
        self.sent()
        # origin answers N reads, then none: the tip's, then the evidence's own reads of the tip and the round ref
        count, up = self.t / "reads", self.t / "upload-pack"
        up.write_text('#!/bin/sh\necho >> "%s"\n[ "$(wc -l < "%s")" -gt "$(cat "%s.max")" ] && exit 1\nexec git-upload-pack "$@"\n'
                      % (count, count, count))
        up.chmod(0o755)
        v.git(self.wt, "config", "remote.origin.uploadpack", str(up))
        real, puts = subprocess.run, []

        def run(cmd, *a, **kw):
            if "enqueue" in cmd:
                puts.append(cmd)
                return subprocess.CompletedProcess(cmd, 0, "queued", "")
            return real(cmd, *a, **kw)

        def send():
            with self.on("sender"), patch.object(hand.subprocess, "run", run), contextlib.redirect_stdout(io.StringIO()):
                hand.handover(self.wt, self.record)
            return json.loads(self.record.read_text()).get("launch")
        for answers in (0, 1, 2):
            with self.subTest(answers=answers):
                Path(str(count) + ".max").write_text("%d\n" % answers)
                count.write_text("")
                self.assertIsNone(self.spec(self.wt, rc=4))
                count.write_text("")
                self.assertIsNone(send())
                self.assertEqual(puts, [])
        # dispatch's ask judge reads no origin, answering or not
        with self.on("sender"):
            self.assertIsNone(hand.prepare_handover(self.wt, json.loads(self.record.read_text()), check_origin=False)[2])
        v.git(self.wt, "config", "--unset", "remote.origin.uploadpack")
        self.assertEqual(self.spec(self.wt)["finish"]["by"], "handed")
        self.assertEqual((send(), len(puts)), ("queued: queued", 1))

    def test_a_receipt_origin_does_not_answer_is_handed_back_with_no_refused_row(self):
        data, wt = self.data(), self.receiver()
        v.git(wt, "config", "remote.origin.uploadpack", "false")
        self.assertIsInstance(self.receive(data), hand.OriginUnread)
        self.assertFalse((self.t / "receiver/log/vendor-builds.jsonl").exists())
        v.git(wt, "config", "--unset", "remote.origin.uploadpack")
        self.assertIsNone(self.receive(data))

    def test_a_receiver_on_an_older_rewritten_copy_takes_the_split_at_its_tip(self):
        # autofinish-run judges the evidence before start() moves such a copy to the tip
        v.git(self.wt, "push", "-q", "origin", BRANCH)
        wt = self.receiver()
        old = v.git(wt, "rev-parse", "HEAD")
        v.git(self.wt, "commit", "-q", "--amend", "-m", "prepared again")
        v.git(self.wt, "push", "-qf", "origin", BRANCH)
        data = self.data()
        self.assertIsNone(self.receive(data, data["run"]["tip"]))
        self.assertEqual([v.git(wt, "rev-parse", r) for r in ("HEAD", "origin/" + BRANCH)], [old, old])

    def test_a_vanished_worktree_is_declined_on_both_verbs(self):
        self.run_record(self.wt, "one")
        gone = self.t / "gone/shop"
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertIn("declined: ", self.spec(gone, rc=3))
            self.run_record(self.wt, "one")
            with contextlib.redirect_stdout(io.StringIO()):
                hand.handover(gone, self.record)
        self.assertIn("declined: ", json.loads(self.record.read_text())["launch"])

    def test_what_may_stand_over_the_split(self):
        data, at = self.data(), v.git(self.origin, "rev-parse", REF)
        for ok, lines in ((True, ["landing-held session=x source=build", "dispatched session=x"]),
                          # the landing's own loop, whose claimed finish a requeue takes again
                          (True, ["round 1 found=2 source=finish session=f", "clean session=f source=finish"]),
                          # and a person's own loop before it (attended-review-split S11)
                          (True, ["round 1 found=2 source=attended session=p", "clean session=p source=attended"]),
                          (True, ["stop session=p source=attended outcome=held", "continue session=q by=user source=attended"]),
                          (True, [ATTENDED_HIT, "stop session=p source=attended outcome=diverging", GO_ON,
                                  "clean session=q source=attended"]),
                          (False, [ATTENDED_HIT, "stop session=p source=attended outcome=diverging"]),
                          (False, [GO_ON, ATTENDED_HIT]),
                          (False, [ATTENDED_HIT.replace("=attended", "=finish"), GO_ON]),
                          # its first trip, gone on by D11-B's rule, then a requeue; never the trip alone, a build's, or
                          # another hit's continue
                          (True, [TRIP, WENT_ON, "round 2 found=1 source=finish session=f"]),
                          (False, [TRIP]),
                          (False, [TRIP, WENT_ON.replace("{top}", "a" * 40)]),
                          (False, [TRIP.replace("=finish", "=build"), WENT_ON]),
                          (False, [TRIP, WENT_ON, TRIP]),
                          (False, ["round 1 found=2 source=finish session=f armed=A road=ask"]),
                          (False, ["round 1 found=2 source=build session=n"]),
                          (False, ["cap session=f source=finish found=1"]),
                          (False, ["continue session=f by=rule"]),   # a damaged one
                          (False, ["continue session=o by=owner"])):
            with self.subTest(lines=lines):
                v.git(self.origin, "update-ref", REF, at)
                self.over(*lines)
                got = self.receive(data)
                self.assertIsNone(got) if ok else self.assertIn("a newer", str(got))
                sent = self.spec(self.wt, rc=0 if ok else 3)
                if not ok:
                    self.assertIn("a newer", sent)
                self.run_record(self.wt, "one")

    def test_a_pair_that_is_not_the_published_one_is_refused(self):
        data, at = self.data(), v.git(self.origin, "rev-parse", REF)
        for key, val in (("trailer", v.git(self.origin, "rev-parse", REF + "~1")), ("hit", "a" * 40), ("step", "S3"),
                         ("doc", "docs/other.md"), ("from", ["S2"]), ("session", "z"), ("from", []), ("trailer", "HEAD")):
            with self.subTest(key=key, val=val):
                forged = copy.deepcopy(data)
                forged["review"]["split"][key] = val
                self.assertIsInstance(self.receive(forged), ValueError)
        # a trailer somebody else wrote over it, matched by a record that names it: it answers no open hit
        self.over(v.git(self.origin, "log", "-1", "--format=%b", REF).split("Build-review: ", 1)[1].splitlines()[0])
        forged = copy.deepcopy(data)
        forged["review"]["split"]["trailer"] = v.git(self.origin, "rev-parse", REF)
        self.assertIn("answers no open hit", str(self.receive(forged)))
        v.git(self.origin, "update-ref", REF, at)
        # the last round's check red, no proof of the tip's own beside it
        forged = copy.deepcopy(data)
        forged["review"]["rounds"][-1]["check"] = "red"
        self.assertIn("no green check", str(self.receive(forged)))
        # another session's ended record is no evidence of this run
        self.run_record(self.wt, "another")
        self.assertTrue(self.spec(self.wt, rc=3).startswith("declined:"))
        # origin's branch moved past the tip the evidence is of
        wt = self.receiver()
        v.git(self.wt, "commit", "-q", "--allow-empty", "-m", "later")
        v.git(self.wt, "push", "-q", "origin", BRANCH)
        self.assertIn("not the tip handed over", str(self.receive(data)))
        # the same evidence for a tip whose doc lost the split's section
        (wt / DOC).write_text(PLAN)
        v.git(wt, "commit", "-qam", "no section")
        v.git(wt, "push", "-qf", "origin", BRANCH)
        forged, tip = copy.deepcopy(data), v.git(wt, "rev-parse", "HEAD")
        forged["run"]["tip"] = forged["review"]["tip"] = tip
        self.assertIn("holds no section", str(self.receive(forged)))
