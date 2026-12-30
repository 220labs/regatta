"""A vendor build's exit 6 taken whole, through the split, its design pass, the publication and the hand-over
(early-redesign S13). test_vendor.py mixes these cases into VendorTests: run-vendor runs in this process on that fixture's
bare origin with the real build-review and keel, and only the vendor turns, the reviewers and the relay are stand-ins."""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from unittest.mock import patch

import vendorhandover as hand
import vendorlib as v
import vendorreview
from test_design_pass import ANSWER as CART
from test_split_handover import FULL

BRANCH = "claude/laptop/build"
REF = "refs/build-review/" + BRANCH
DOC, HANDOFF = "docs/plan.md", "docs/handoff/2026-11-04-build.md"
PLAN = ("# Plan (design, 2026-12-22)\n\nStatus: building — 0 of 0 decisions answered · action plan: 0 of 1 steps done\n\n"
        "## Action plan\n\n- **S1 — build it** — the thing · session `sr-worker` | project `repo` · status: not started\n\n"
        "## Open feedback\n")
ANSWER = CART.replace("shop/cart.py:2", "f.py:1")
BRIEF = "Task: Build S1 of %s\nSteps: S1 of %s\n" % (DOC, DOC)
TRIP = (9, 8, 7, 7, 6, 6)   # the first trip goes on by rule, the second lands and splits (exit 6)


def git(wt, *args, rc=0):
    r = subprocess.run(["git", "-C", str(wt), *args], capture_output=True, text=True)
    if rc is not None and r.returncode != rc:
        raise AssertionError("git %s: %s" % (" ".join(args), r.stderr))
    return r.stdout.strip()


class SplitRoadCases:
    open_s1 = 0   # the unsettled S1s each review leaves
    worded = staticmethod(lambda text: text)   # a case's own words for a round's report

    def road(self, counts=TRIP, answer=ANSWER, on=None, wire=None, plan=PLAN, brief=BRIEF, limits=(), extra=(),
             next_step=False, also=None, shape="loop", again=False, seeded=False, turns=None, **env):
        """One vendor run of COUNTS' rounds; its record. ON(verb, argv) may stand in for a build-review or ask call, and
        WIRE() for the reply a push of the branch gets once its split is written: `lost` after it landed, or `refused`. ALSO {path: text} is what
        the builder's first turn commits beside its work. AGAIN: a second run on what the last one left, its session new.
        TURNS(wt, prompt) answers a turn in the builder's place, None for one it leaves to it.
        SEEDED: the round ref holds TRIP's rounds but the last already, another session's, so one round trips."""
        self.said, self.verbs, self.passes, rounds = "", [], [], iter(counts)
        check, self.red, self.litter = (self.root / n for n in ("check", "red", "litter"))
        check.write_text('#!/bin/sh\ngit -C "$1" rev-parse HEAD >> "%s.heads"\n'
                         '[ ! -e "%s" ] || echo x > "$1/leftover.txt"\n[ ! -e "%s" ]\n' % (check, self.litter, self.red))
        check.chmod(0o755)
        env = dict({"VENDOR_CHECK": str(check), "VENDOR_SPLIT_WAITS": "0,0,0"}, **env)
        cfg = self.config_copy()
        for key, val in dict({"diverge-mode": "arm", "build-review-rounds": "5", "builder-oversight": "codex=all"}, **dict(limits)).items():
            (cfg / "wharf-runs" / key).write_text(val + "\n")
        full, real = self.root / "full.py", subprocess.run
        full.write_text(FULL)

        def run(a, *k, **kw):
            b = [str(x) for x in a] if isinstance(a, (list, tuple)) else [str(a)]
            tool = Path(b[1]).name if len(b) > 2 else ""
            if Path(b[0]).name == "dispatch":
                self.verbs.append(["dispatch", *b[1:]])
                return subprocess.CompletedProcess(b, 0, "", "")
            if tool in ("build-review", "ask"):
                self.verbs.append(b[2:])
                self.kw, self.call = kw, lambda argv, b=b, k=k, kw=kw: real([b[0], str(full), *argv], *k, **kw)
                got = on(b[2], b[2:]) if on else None
                if got is None and tool == "ask":
                    got = 0, "relayed.\n⏳ RELAYED TO the skipper — D1\n"
                if got is not None:
                    return subprocess.CompletedProcess(b, got[0], got[1], "")
                a = [b[0], str(full), *b[2:]]
            if wire and "push" in b and b[-1].endswith(":refs/heads/" + BRANCH) and self.did("split"):
                self.verbs.append(["push"])
                got = wire()
                if got:
                    if got == "lost":
                        real(a, *k, **kw)
                    return subprocess.CompletedProcess(b, 1, "", "fatal: the remote end hung up unexpectedly")
            return real(a, *k, **kw)

        def turn(n, wt, prompt):
            if "waits for its design pass" in prompt:
                self.passes.append(prompt)
                return {"last_answer": answer(wt) if callable(answer) else answer, "cost": {}, "conversation": "c"}
            said = turns(wt, prompt) if turns else None
            if said is not None:
                return said
            (wt / "f.py").write_text("built %d\n" % n)
            for path, text in (also or {}).items() if n == 1 else ():
                (wt / path).write_text(text)
                git(wt, "add", path)
            git(wt, "commit", "-qam", "turn %d" % n)
            self.s2_done(wt)
            return "Built."

        def review(at, *_a, **_k):
            n, out = next(rounds), self.root / ("verdicts-%d" % len(self.verbs))
            self.verbs.append(["review"])
            if isinstance(n, Exception):   # a review that did not end
                raise n
            with open(os.environ["REVIEW_GATE_LOG"], "a", encoding="utf-8") as f:
                f.write(json.dumps({"branch": BRANCH, "project": "repo" if Path(at) == self.wt else Path(at).name,
                                    "phase": "build", "head": git(at, "rev-parse", "HEAD"),
                                    "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}) + "\n")
            out.write_text(self.worded("".join("f.py:%d — [S2] a defect\nverdict: WRONG\nevidence: traced, x=1 gives 2\n\n" % k for k in range(n))))
            return {"found": n, "items": n, "open_s1": self.open_s1, "raised": n, "at_bar": n, "verdicts": str(out), "cli": "codex", "model": "m", "efforts": {}}

        def pre():
            (self.wt / DOC).write_text(plan)
            git(self.wt, "add", DOC)
            git(self.wt, "commit", "-qm", "plan", "--allow-empty")
            if seeded:
                self.seed_rounds()

        out = io.StringIO()
        extra = (patch.object(subprocess, "run", side_effect=run), patch.object(vendorreview, "review", side_effect=review),
                 patch.object(vendorreview, "ready", return_value=None), *extra)
        self.fresh = again or self.record.read_text()
        with patch.dict(os.environ, dict(env, REGATTA_CONFIG=str(cfg))), \
                contextlib.redirect_stdout(out):
            if again:
                self.record.write_text(again)
            s = self.s2_run(turn, shape, extra, next_step) if again else self.s2_go(
                turn, brief=brief, shape=shape, pre=pre, next_step=next_step, extra=extra)
        self.said = out.getvalue()
        return s

    def seed_rounds(self):
        tree, tip = git(self.wt, "hash-object", "-t", "tree", "-w", "/dev/null"), None
        for n, found in enumerate(TRIP[:-1], 1):
            says = ["round %d found=%d fixed=%d left=0 check=green added=10 source=build session=seed%s" % (
                n, found, found, " armed=A road=continue" if n == 3 else "")]
            for said in says + (["continue session=seed by=rule hit=%s cap=5 window=24/3"] if n == 3 else []):
                tip = git(self.wt, "commit-tree", tree, *(("-p", tip) if tip else ()), "-m", "Round %d\n\nBuild-review: %s" % (
                    n, said % tip if "%s" in said else said))
        git(self.wt, "update-ref", REF, tip)
        git(self.wt, "push", "-q", "origin", REF)

    def did(self, *verbs):
        return [a[0] for a in self.verbs if a[0] in verbs]

    def trailers(self):
        """The round ref's trailers on origin, oldest first."""
        text = git(self.root / "origin.git", "log", "--reverse", "--format=%B", REF, rc=None)
        return re.findall(r"^Build-review: (.*)", text, re.M)

    def origin_tip(self):
        return git(self.root / "origin.git", "rev-parse", "refs/heads/" + BRANCH, rc=None)

    def refuse(self, ref, words="", times=99):
        """Origin refuses a push of REF whose commit says WORDS, TIMES times."""
        hook = self.root / "origin.git/hooks/pre-receive"
        hook.write_text('#!/bin/sh\nwhile read -r old new ref; do\n  [ "$ref" = "%s" ] || continue\n'
                        '  git log -1 --format=%%B "$new" | grep -q -e "%s" || continue\n  echo x >> "%s.count"\n'
                        '  [ "$(wc -l < "%s.count")" -gt %d ] || exit 1\ndone\n' % (ref, words, hook, hook, times))
        hook.chmod(0o755)

    def asked(self):
        """The docs a question is written in, as the worktree holds them."""
        return "".join(p.read_text() for p in (self.wt / DOC, self.wt / HANDOFF) if p.exists())

    def split_open(self):
        """The hit stays a split's: no split and no road=ask on origin, no question written or relayed."""
        self.assertFalse([t for t in self.trailers() if t.startswith("split ") or "road=ask" in t])
        self.assertEqual(self.did("redesign", "relay"), [])
        self.assertNotIn("Redesign?", self.asked())

    def test_s13_an_exit_6_splits_publishes_and_hands_its_landing_over(self):
        s = self.road()
        self.assertEqual((s["outcome"], s.get("split", {}).get("step")), ("clean", "S2"), s["end_reason"] + self.said)
        self.assertEqual((self.did("split", "redesign", "end", "relay"), len(self.passes)), (["split", "end"], 1))
        doc = git(self.wt, "show", "HEAD:" + DOC)
        self.assertRegex(doc, r"S1 — build it.*status: done")
        self.assertIn("**Design pass.**", doc)
        tip = git(self.wt, "rev-parse", "HEAD")
        self.assertEqual((self.origin_tip(), s["tip"], git(self.wt, "status", "--porcelain")), (tip, tip, ""))
        self.assertRegex(self.trailers()[-1], r"^split .*step=S2 ")
        # the land-split end left the landing's evidence on origin, and nothing after it retires the intent again
        ref = git(self.wt, "ls-remote", "origin", "refs/build-intent/" + git(self.wt, "branch", "--show-current")).split()[0]
        self.assertIn("landing", json.loads(git(self.wt, "show", ref + ":carried.json")))
        cfg = {"REGATTA_CONFIG": str(self.root / "cfg")}
        spec = self.root / "spec.json"
        with patch.dict(os.environ, cfg), contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(hand.handover_spec(self.wt, self.record, spec), 0, said.getvalue() + self.record.read_text())
            data = json.loads(spec.read_text())["meta"]["build_record"]
            there = self.root / "there/repo"
            git(self.root, "clone", "-q", "-b", BRANCH, str(self.root / "origin.git"), str(there))
            hand.receive(data, there, BRANCH, tip)
        keel = [sys.executable, str(v._keel()[0]), "held", DOC, "S2"]
        self.assertEqual(subprocess.run(keel, cwd=there, capture_output=True).returncode, 0, "the pass releases the remainder")
        git(self.repo, "fetch", "-q", "origin")
        git(self.repo, "merge", "-q", "--ff-only", "origin/" + BRANCH)
        self.assertEqual(subprocess.run(keel, cwd=self.repo, capture_output=True).returncode, 0, "after the merge too")

    def test_s13_a_split_dispatches_no_next_step_before_it_lands(self):
        s = self.road(next_step=True)
        self.assertEqual((s["outcome"], self.did("dispatch"), s.get("next_scheduled")), ("clean", [], None), s["end_reason"] + self.said)
        self.assertIn("the split lands first", self.said)

    def test_s13_the_owners_road_keeps_exit_5(self):
        s = self.road(limits={"diverge-road": "ask"}, counts=TRIP[:5])
        self.assertEqual((s["outcome"], self.did("split", "redesign", "end", "relay")), ("held", ["redesign", "end", "relay"]), self.said)

    def test_s13_dirty_work_before_the_split_holds_it_untouched(self):
        def on(verb, argv):
            if verb == "round" and len(self.did("round")) == 6:
                (self.wt / "mine.txt").write_text("somebody's\n")
        s = self.road(on=on)
        self.assertEqual((s["outcome"], self.did("split", "redesign", "relay")), ("held", []), self.said)
        self.assertIn("uncommitted work", s["end_reason"])
        self.assertEqual((self.wt / "mine.txt").read_text(), "somebody's\n")
        self.split_open()

    def test_s13_a_split_with_no_step_asks_the_owner_once_origin_holds_the_road(self):
        s = self.road(brief="Task: Build the thing\n")
        self.assertEqual((s["outcome"], self.did("split", "redesign", "end", "relay")),
                         ("held", ["split", "redesign", "end", "relay"]), s["end_reason"] + self.said)
        self.assertIn("the split was refused", s["end_reason"])
        self.assertTrue([t for t in self.trailers() if "road=ask" in t])
        self.assertNotIn("Split from", (self.wt / DOC).read_text())

    def test_s13_a_newer_hosts_trailer_on_the_ref_does_not_stop_the_question(self):
        def on(verb, argv):
            if verb == "redesign":
                sha = git(self.wt, "commit-tree", REF + "^{tree}", "-p", REF, "-m", "A later host\n\nBuild-review: later-kind a=1")
                git(self.wt, "push", "-q", "origin", sha + ":" + REF)
                git(self.wt, "update-ref", REF, sha)
        s = self.road(brief="Task: Build the thing\n", on=on)
        self.assertEqual((s["outcome"], self.did("redesign", "relay")), ("held", ["redesign", "relay"]), s["end_reason"] + self.said)
        self.assertEqual([t.split()[0] for t in self.trailers() if "later-kind" in t or "road=ask" in t], ["later-kind", "road"])

    def test_s13_a_road_origin_refuses_writes_and_relays_no_question(self):
        self.refuse(REF, "road=ask")
        s = self.road(brief="Task: Build the thing\n")
        self.assertEqual((s["outcome"], s["hold_code"], self.did("redesign", "relay")), ("held", "other", ["redesign"]), s["end_reason"])
        self.assertIn("its question is not asked", s["end_reason"])
        self.assertFalse([t for t in self.trailers() if "road=ask" in t])
        self.assertNotIn("Redesign?", self.asked())

    def test_s13_a_later_steps_brief_on_the_branch_is_never_split_or_stamped(self):
        plan = PLAN.replace("\n\n## Open", "\n- **S2 — sell it** — the next thing · session `sr-worker` | project `repo` · after: S1 · "
                            "status: not started\n\n## Open").replace("0 of 1 steps", "0 of 2 steps")
        s = self.road(plan=plan, also={"docs/handoff/2026-11-05-build.md": "Task: Build S2 of %s\nSteps: S2 of %s\n" % (DOC, DOC)})
        self.assertEqual((s["outcome"], len(self.passes), self.did("redesign", "relay")), ("held", 0, ["redesign", "relay"]), s["end_reason"])
        self.assertIn("no step this run built", s["end_reason"])
        doc = git(self.wt, "show", "HEAD:" + DOC)
        self.assertNotIn("Split from", doc)
        self.assertRegex(doc, r"S2 — sell it.*status: not started")

    def test_s13_a_question_whose_push_failed_is_open_not_unasked(self):
        drop = iter(("refused",))
        s = self.road(brief="Task: Build the thing\n", wire=lambda: next(drop, None))
        self.assertEqual((s["outcome"], s["retry_vendor"], self.did("relay")), ("failed", True, []), s["end_reason"] + self.said)
        self.assertNotIn("not asked", s["end_reason"])
        self.assertIn("Redesign?", git(self.root / "origin.git", "show", BRANCH + ":" + HANDOFF))

    def kept(self, s, outcome):
        """The road stopped in the pass: the split stays committed and nobody is asked."""
        self.assertEqual((s["outcome"], len(self.passes)), (outcome, 1), s["end_reason"] + self.said)
        self.assertIn("Split from", (self.wt / DOC).read_text())
        self.split_open()

    def test_s13_a_stop_in_the_pass_keeps_the_split_and_asks_nobody(self):
        def stopped(_wt):
            raise v.Refused("launcher stopped by signal 15")
        self.kept(self.road(answer=stopped), "failed")

    def test_s13_a_pass_past_the_time_cap_keeps_the_split_and_asks_nobody(self):
        real, late = time.monotonic, [0]
        def spent(_wt):
            late[0] = 10 ** 6
            raise v.Refused("the design turn timed out (fixture)")
        s = self.road(answer=spent, extra=(patch.object(time, "monotonic", side_effect=lambda: real() + late[0]),))
        self.kept(s, "failed")
        self.assertIn("time cap", s["end_reason"])

    def test_s13_a_split_committed_before_this_try_is_never_undone_or_asked(self):
        def on(verb, argv):
            if verb == "round" and len(self.did("round")) == 6:
                r = self.call(argv)
                self.assertEqual(self.call(["split", str(self.wt)]).returncode, 0)
                return r.returncode, r.stdout
        s = self.road(answer="no fields at all", on=on)
        self.kept(s, "held")
        self.assertIn("committed before this run", s["end_reason"])

    def test_s13_a_record_that_does_not_read_after_the_push_holds(self):
        s = self.road(on=lambda verb, _: (2, "no record (fixture)") if verb == "show" and self.passes else None)
        self.assertEqual((s["outcome"], s["hold_code"]), ("held", "other"), s["end_reason"] + self.said)
        self.assertIn("could not be judged", s["end_reason"])
        self.split_open()

    def test_s13_a_dropped_push_is_sent_again(self):
        drop = iter(("refused",))
        s = self.road(wire=lambda: next(drop, None))
        self.assertEqual((s["outcome"], len(self.did("push"))), ("clean", 2), s["end_reason"] + self.said)

    def test_s13_a_refused_pass_takes_this_attempts_commits_off_and_asks(self):
        at = []
        s = self.road(answer="no fields at all", on=lambda verb, _: at.append(git(self.wt, "rev-parse", "HEAD")) if verb == "split" else None)
        self.assertEqual((s["outcome"], self.did("split", "redesign", "end", "relay")),
                         ("held", ["split", "redesign", "end", "relay"]), s["end_reason"] + self.said)
        self.assertNotIn("Split from", (self.wt / DOC).read_text())
        self.assertNotIn("build-review split", git(self.wt, "log", "--format=%B", "HEAD"))
        self.assertEqual(git(self.wt, "log", "--reverse", "--format=%s", at[0] + "..HEAD").splitlines(),
                         ["Docs: restore the dispatch brief for Redesign?", "Docs: Redesign? D1 — build's review loop is diverging"])

    def test_s13_a_commit_that_is_not_the_splits_is_never_taken_off(self):
        rv = v.common.load_source("s13_undo", str(Path(v.__file__).parent / "run-vendor"))
        at, sid = rv.split_state(self.wt), "s-1"
        def commit(name, body):
            (self.wt / name).write_text("x\n")
            git(self.wt, "add", name)
            git(self.wt, "commit", "-qm", "add " + name, "-m", body)
        commit("a.md", "Stood-By: build-review split, codex session s-1")
        commit("b.md", "Stood-By: vendorlib stamp_steps")
        rv.undo_split(self.wt, sid, at)
        self.assertEqual(rv.split_state(self.wt), at)
        for bodies in (("a stranger's",), ("Stood-By: build-review split, codex session s-2",),
                       ("Stood-By: build-review split, codex session s-1", "a stranger's")):
            with self.subTest(bodies=bodies):
                for n, body in enumerate(bodies):
                    commit("c%d.md" % n, body)
                now = rv.split_state(self.wt)
                with self.assertRaisesRegex(v.Held, "holds more than its commits"):
                    rv.undo_split(self.wt, sid, at)
                self.assertEqual(rv.split_state(self.wt), now)
                git(self.wt, "reset", "-q", "--hard", at[0].split("\n")[0])
        (self.wt / "f.py").write_text("staged\n")
        git(self.wt, "add", "f.py")
        git(self.wt, "restore", "--worktree", "--source=HEAD", "f.py")
        for state in ("staged and restored", "unstaged", "untracked"):
            name = "new.py" if state == "untracked" else "f.py"
            with self.subTest(state), self.assertRaisesRegex(v.Held, r"uncommitted work.*\(%s\)" % re.escape(name)):
                rv.split_state(self.wt)
            git(self.wt, "reset", "-q", "--hard")
            (self.wt / ("f.py" if state == "staged and restored" else "new.py")).write_text("mine\n")

    def test_s13_a_limit_in_the_pass_keeps_the_split_and_asks_nobody(self):
        def spent(_wt):
            raise v.LimitStop("usage limit (fixture)")
        s = self.road(answer=spent)
        self.assertEqual((s["outcome"], self.did("redesign", "relay")), ("limit", []), s["end_reason"] + self.said)
        self.assertIn("Split from", (self.wt / DOC).read_text())
        self.split_open()

    def test_s13_a_push_origin_refuses_keeps_the_prepared_split_and_the_hit_open(self):
        s = self.road(wire=lambda: "refused")
        self.assertEqual((s["outcome"], s["hold_code"]), ("held", "other"), s["end_reason"] + self.said)
        self.assertIn("**Design pass.**", git(self.wt, "show", "HEAD:" + DOC))
        self.assertIn("its hit stays open", s["end_reason"])
        self.split_open()

    def test_s13_a_push_whose_reply_was_lost_is_judged_by_origin(self):
        lost = iter(("lost",))
        s = self.road(wire=lambda: next(lost, None))
        self.assertEqual((s["outcome"], self.did("push")[:1]), ("clean", ["push"]), s["end_reason"] + self.said)
        self.assertRegex(self.trailers()[-1], "^split ")

    def test_s13_an_end_origin_refuses_is_sent_again_and_never_twice(self):
        self.refuse(REF, "Build-review: split ", times=4)
        s = self.road()
        self.assertEqual((s["outcome"], len(self.did("end")) > 1), ("clean", True), s["end_reason"] + self.said)
        self.assertEqual(len([t for t in self.trailers() if t.startswith("split ")]), 1)

    def test_s13_an_end_never_proved_holds_with_the_branch_published(self):
        self.refuse(REF, "Build-review: split ")
        s = self.road()
        self.assertEqual((s["outcome"], s["hold_code"]), ("held", "other"), s["end_reason"] + self.said)
        self.assertIn("**Design pass.**", git(self.root / "origin.git", "show", BRANCH + ":" + DOC))
        self.assertEqual(self.origin_tip(), git(self.wt, "rev-parse", "HEAD"))
        self.split_open()

    def lost(self, tries, **how):
        """A run whose land-split end loses its push of the round ref TRIES times, no reply and nothing on origin."""
        cut = self.root / "cut/git"
        cut.parent.mkdir(exist_ok=True)
        cut.write_text('#!/bin/sh\ncase " $* " in *" push "*refs/build-review/*) echo "fatal: the remote end hung up unexpectedly" '
                       '>&2; exit 128;; esac\nexec "%s" "$@"\n' % shutil.which("git"))
        cut.chmod(0o755)
        def on(verb, argv):
            if verb == "end" and "land-split" in argv and len(self.did("end")) <= tries:
                env = dict(self.kw.get("env") or os.environ)
                self.kw["env"] = dict(env, PATH="%s:%s" % (cut.parent, env["PATH"]))
                r = self.call(argv)
                return r.returncode, r.stdout + r.stderr
        return self.road(on=on, **how)

    def test_s13_an_end_whose_reply_is_lost_is_never_closed_as_held(self):
        s = self.lost(99)
        self.assertEqual((s["outcome"], s["hold_code"]), ("held", "other"), s["end_reason"] + self.said)
        self.assertIn("its end is not proved", s["end_reason"])
        self.assertEqual([a for a in self.verbs if a[0] == "end" and "land-split" not in a], [], "a held end publishes the split's trailer")
        self.assertEqual(self.origin_tip(), git(self.wt, "rev-parse", "HEAD"))
        self.split_open()

    def test_s13_an_end_proved_at_its_last_try_lands(self):
        s = self.lost(4)
        self.assertEqual((s["outcome"], len(self.did("end"))), ("clean", 5), s["end_reason"] + self.said)
        self.assertEqual(len([t for t in self.trailers() if t.startswith("split ")]), 1)

    def late(self, red, litter=False):
        """A run whose split finds code committed after its last round, the check of it RED or green, leaving a file where LITTER."""
        def on(verb, _argv):
            if verb == "split":
                (self.wt / "late.py").write_text("late\n")
                git(self.wt, "add", "late.py")
                git(self.wt, "commit", "-qm", "late code")
                if red:
                    self.red.touch()
                if litter:
                    self.litter.touch()
        return self.road(on=on)

    def test_s13_code_after_the_last_round_is_checked_on_the_published_tip(self):
        s = self.late(red=False)
        self.assertEqual((s["outcome"], s.get("land_split")), ("clean", {"tip": s["tip"], "check": "green"}), s["end_reason"] + self.said)
        self.assertEqual((self.root / "check.heads").read_text().split()[-1], s["tip"])

    def test_s13_a_red_check_of_the_split_holds_it(self):
        s = self.late(red=True)
        self.assertEqual((s["outcome"], self.did("redesign", "relay")), ("held", []), s["end_reason"] + self.said)
        self.assertIn("the check of", s["end_reason"])
        self.split_open()

    def test_s13_a_green_check_that_leaves_a_file_holds_the_split(self):
        s = self.late(red=False, litter=True)
        self.assertEqual((s["outcome"], self.did("redesign", "relay")), ("held", []), s["end_reason"] + self.said)
        self.assertIn("left uncommitted changes", s["end_reason"])
        self.assertIn("leftover.txt", s["end_reason"])
        self.assertTrue((self.wt / "leftover.txt").exists())
        self.split_open()

    def test_s13_a_relay_that_times_out_leaves_the_refused_splits_question_held(self):
        def on(verb, argv):
            if verb == "relay":
                raise subprocess.TimeoutExpired(argv, 1)
        s = self.road(brief="Task: Build the thing\n", on=on)
        self.assertEqual((s["outcome"], s["redesign"]["relayed"], s["redesign"]["relay_exit"]), ("held", False, 124), s["end_reason"])
        self.assertIn("Redesign?", git(self.root / "origin.git", "show", BRANCH + ":" + HANDOFF))

    def test_s13_the_narrow_rounds_exit_names_its_road(self):
        self.narrow_exit(5, "redesign")

    def test_s13_the_narrow_rounds_split_is_a_split(self):
        self.narrow_exit(6, "split")

    def narrow_exit(self, rc, road):
        def on(verb, argv):
            if verb == "narrow":
                tip = git(self.wt, "rev-parse", "HEAD")
                return 0, json.dumps({"granted": True, "from": git(self.wt, "rev-parse", "HEAD~1"), "to": tip})
            if verb == "round" and len(self.did("round")) == 6:
                return rc, "diverging (fixture)"
            if verb in ("split", "redesign"):
                return 2, "build-review: refused (fixture)"
        self.road(counts=(1,) * 6, limits={"diverge-mode": "shadow"}, on=on)
        self.assertEqual(self.did("split", "redesign")[:1], [road], self.said)

    def test_s13_the_docs_rounds_exit_names_its_road(self):
        self.docs_exit(5, "redesign")

    def test_s13_the_docs_rounds_split_is_a_split(self):
        self.docs_exit(6, "split")

    def docs_exit(self, rc, road):
        def on(verb, argv):
            if verb == "cap" and not self.did("review"):
                self.red.touch()
            if verb == "lane" and self.did("review"):
                return 0, json.dumps({"build_loop": False, "name": "docs"})
            if verb == "round" and len(self.did("round")) == 1:
                self.red.unlink()
                return None
            if verb == "round":
                return rc, "diverging (fixture)"
            if verb in ("split", "redesign"):
                return 2, "build-review: refused (fixture)"
        self.road(counts=(1,) * 6, limits={"diverge-mode": "shadow"}, on=on)
        self.assertEqual(self.did("split", "redesign")[:1], [road], self.said)

    def test_s13_a_narrow_read_that_never_answers_grants_nothing(self):
        def on(verb, argv):
            if verb == "narrow":
                bounds.append(self.kw.get("timeout"))
                raise subprocess.TimeoutExpired(argv, 1)
        bounds = []
        s = self.road(counts=(1,) * 6, limits={"diverge-mode": "shadow"}, on=on)
        self.assertEqual((s["outcome"], len(self.did("round"))), ("cap", 5), s["end_reason"] + self.said)
        self.assertEqual(bounds, [120])
        self.assertIn("the cap stands", self.said)

    def test_s13_an_unread_origin_is_asked_again_for_the_hand_over_alone(self):
        rv = v.common.load_source("s13_handover", str(Path(v.__file__).parent / "run-vendor"))
        def tries(answers, sleep=None, flags=()):
            calls = []
            def handover(_wt, _record, on_main=False, last=True):
                self.assertEqual(on_main, bool(flags), "every try judges by the mode dispatch read")
                calls.append(last)
                return answers[len(calls) - 1]
            argv = ["run-vendor", str(self.wt), "--cli", "codex", "--record", str(self.record), *flags, "--handover"]
            with patch.object(rv.vendorhandover, "handover", side_effect=handover), patch.object(rv, "HANDOVER_WAITS", (0, 0, 0)), \
                    patch.object(sys, "argv", argv), patch.object(rv.time, "sleep", side_effect=sleep), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(rv.main(), 0)
            return calls
        self.assertEqual(tries((False, False, None)), [False, False, False])
        self.assertEqual(tries((False, False, False, None)), [False, False, False, True], "the last try says so")
        self.assertEqual(tries((False, False, None), flags=("--settled-on-main",)), [False, False, False])
        self.assertEqual(tries((False,), v.Refused("launcher stopped by signal 15")), [False])

    def hand_over(self):
        """`run-vendor --handover` on this record as dispatch runs it, with no real wait: (its waits, what it said)."""
        rv, naps = v.common.load_source("s13_hand", str(Path(v.__file__).parent / "run-vendor")), []
        argv = ["run-vendor", str(self.wt), "--cli", "codex", "--record", str(self.record), "--handover"]
        with patch.dict(os.environ, {"REGATTA_CONFIG": str(self.root / "cfg")}), patch.object(sys, "argv", argv), \
                patch.object(rv.time, "sleep", side_effect=naps.append), contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(rv.main(), 0)
        return [n for n in naps if n >= 1], said.getvalue()   # less than that is subprocess's own poll

    def test_s13_a_split_whose_origin_is_gone_waits_for_it_and_writes_no_launch(self):
        self.road()
        before = self.record.read_text()
        (self.root / "origin.git").rename(self.root / "gone.git")
        naps, said = self.hand_over()
        self.assertEqual((naps, said.count("to be tried again"), said.count("on this record again")), ([15, 60, 180], 3, 1), said)
        self.assertEqual(self.record.read_text(), before)

    def test_s13_a_stop_while_origin_is_asked_judges_nothing(self):
        self.road()
        before, spec = self.record.read_text(), self.root / "spec.json"
        with patch.object(hand, "_origin_has_tip", side_effect=v.Refused("launcher stopped by signal 15")):
            naps, said = self.hand_over()
            self.assertEqual((naps, said.count("on this record again")), ([], 1), said)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(hand.handover_spec(self.wt, self.record, spec), 4)
        self.assertEqual((self.record.read_text(), spec.exists()), (before, False))
        with patch.dict(os.environ, {"REGATTA_CONFIG": str(self.root / "cfg")}):
            self.assertEqual(hand.handover_spec(self.wt, self.record, spec), 0, self.record.read_text())

    def test_s13_a_stop_in_the_hand_over_keeps_a_principal_runs_row(self):
        self.road()
        stop, run = v.Refused("launcher stopped by signal 15"), json.loads(self.record.read_text())
        for cls, kept in (("principal-worker", 1), ("plain", 0)):
            for where in ("origin", "wait"):
                with self.subTest(cls=cls, where=where):
                    self.record.write_text(json.dumps(dict(run, brief_class=cls)))
                    before, rows = self.record.read_text(), []
                    rv = v.common.load_source("s13_stop", str(Path(v.__file__).parent / "run-vendor"))
                    argv = ["run-vendor", str(self.wt), "--cli", "codex", "--record", str(self.record), "--handover"]
                    tip = stop if where == "origin" else hand.OriginUnread("origin does not answer")
                    with patch.dict(os.environ, {"REGATTA_CONFIG": str(self.root / "cfg")}), patch.object(sys, "argv", argv), \
                            patch.object(rv.vendorhandover, "_origin_has_tip", side_effect=tip), \
                            patch.object(rv.vendorhandover, "append_once", side_effect=lambda _p, new: rows.extend(new)), \
                            patch.object(rv.time, "sleep", side_effect=stop), contextlib.redirect_stdout(io.StringIO()) as said:
                        self.assertEqual(rv.main(), 0)
                    self.assertEqual((len(rows), said.getvalue().count("on this record again")), (kept, 1), said.getvalue())
                    self.assertEqual(self.record.read_text(), before, "a stop writes no launch")
                    with patch.dict(os.environ, {"REGATTA_CONFIG": str(self.root / "cfg")}), patch.object(sys, "argv", argv), \
                            patch.object(rv.vendorhandover, "_origin_has_tip", side_effect=stop), \
                            patch.object(rv.vendorhandover, "append_once", side_effect=stop), contextlib.redirect_stdout(io.StringIO()):
                        self.assertEqual(rv.main(), 0, "a second stop, as the row is kept, ends no traceback")

    def undoing(self, edit):
        """A run whose pass is refused, EDIT made as its undo's reset starts; its record."""
        real = v.git
        def spy(wt, *a):
            if a[0] == "reset" and "-q" in a:
                edit()
            return real(wt, *a)
        return self.road(answer="no fields at all", extra=(patch.object(v, "git", side_effect=spy),))

    def test_s13_an_edit_made_as_the_undo_starts_is_kept(self):
        s = self.undoing(lambda: (self.wt / DOC).write_text("mine\n"))
        self.assertEqual((s["outcome"], (self.wt / DOC).read_text()), ("held", "mine\n"), s["end_reason"] + self.said)
        self.split_open()

    def test_s13_a_commit_made_as_the_undo_starts_is_named(self):
        def late():
            git(self.wt, "commit", "-q", "--allow-empty", "-m", "late")
            at.append(git(self.wt, "rev-parse", "HEAD"))
        at = []
        s = self.undoing(late)
        self.assertEqual(s["outcome"], "held", s["end_reason"] + self.said)
        self.assertIn(at[0], s["end_reason"])
        self.assertEqual(self.did("redesign", "relay"), [])

    def test_s13_two_splits_of_one_hit_ask_nobody(self):
        s = self.road(on=lambda verb, _: (2, "build-review: two splits of it stand: settle which of them stands first")
                      if verb == "split" else None)
        self.assertEqual((s["outcome"], s["hold_code"]), ("held", "other"), s["end_reason"] + self.said)
        self.split_open()

    def test_s13_a_split_that_fails_with_no_refusal_is_held_where_it_stands(self):
        with patch.object(v, "stamp_steps", side_effect=OSError(28, "disk full")):
            s = self.road()
        self.assertEqual((s["outcome"], s["hold_code"]), ("held", "other"), s["end_reason"] + self.said)
        self.assertIn("could not be prepared", s["end_reason"])
        self.assertIn("Split from", (self.wt / DOC).read_text())
        self.split_open()

    OPEN = PLAN.replace("## Action plan", "- **D4 — Choose the rule**\n  - A — strict\n  - B — soft\n  ➤ Answer:\n\n## Action plan")

    def test_s13_the_brief_an_open_question_restores_is_published_before_the_end(self):
        s = self.road(plan=self.OPEN)
        self.assertEqual((s["outcome"], self.did("end")), ("clean", ["end", "end"]), s["end_reason"] + self.said)
        self.assertEqual(self.origin_tip(), git(self.wt, "rev-parse", "HEAD"))
        self.assertEqual(len([t for t in self.trailers() if t.startswith("split ")]), 1)

    def test_s13_code_that_comes_as_the_split_ends_is_checked_too(self):
        def on(verb, _argv):
            first = verb == "end" and len(self.did("end")) == 1
            if verb == "split" or first:
                (self.wt / (verb + ".py")).write_text("late\n")
                git(self.wt, "add", verb + ".py")
                git(self.wt, "commit", "-qm", "late code")
            return (2, "build-review: " + words) if first else None
        words = v.common.load_source("s13_words", str(Path(v.__file__).parent / "run-vendor")).SPLIT_PUSH
        s = self.road(on=on)
        self.assertEqual((s["outcome"], s.get("land_split")), ("clean", {"tip": s["tip"], "check": "green"}), s["end_reason"] + self.said)
        self.assertEqual((self.root / "check.heads").read_text().split()[-1], s["tip"])

    def stopped(self, **how):
        s = self.road(**how)
        self.assertIn("launcher stopped by signal 15", s["end_reason"])
        self.assertNotIn(s["outcome"], ("clean", "held"), s["end_reason"] + self.said)
        self.split_open()

    def test_s13_a_stop_in_the_push_is_a_stop(self):
        def stop():
            if len(self.did("push")) == 1:
                raise v.Refused("launcher stopped by signal 15")
        self.stopped(wire=stop)

    def test_s13_a_stop_in_the_end_is_a_stop(self):
        def on(_verb, argv):
            if "land-split" in argv:
                raise v.Refused("launcher stopped by signal 15")
        self.stopped(on=on)
