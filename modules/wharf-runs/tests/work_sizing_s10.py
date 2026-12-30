"""work-sizing S10: the work a build starts on, carried from its run record to its review loops, to the fix round a
park hands on and to a split's child, and never by a branch's or a topic's name.

Called by test_build_review.sh in its fixture:
    python3 work_sizing_s10.py BIN T
With no arguments it makes a scratch root of its own. Every name is synthetic; writes only under T."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
if len(sys.argv) < 3:
    BOX = tempfile.TemporaryDirectory(prefix="s10.")
    os.environ.update(HOME=BOX.name + "/own", REGATTA_CONFIG=BOX.name + "/config")
    for made in (os.environ["HOME"], os.environ["REGATTA_CONFIG"]):
        os.mkdir(made)
    sys.argv[1:] = [str(HERE.parent / "bin"), BOX.name]
sys.path.insert(0, str(HERE))
import work_sizing_s4 as s4  # noqa: E402 — its fixture: a repo, an origin, a config of its own

rw = s4.load_mod("runwhy_s10", s4.B / "runwhy.py")
ur = s4.load_mod("usage_report_s10", s4.B.parents[1] / "plumb/bin/usage-report")
A, C = "a" * 24, "c" * 24
STAMPS = ("original_id", "fix_kind", "fix_blob", "build_tip", "split_ref")
FIX = "\n## Build fix round 2026-12-25\n\nFix each finding below.\n"


def work(oid):
    return {"version": 1, "original_id": oid, "bundle_id": oid, "kind": "step", "members": ["docs/plan.md#S1"]}


class WorkSizingS10(unittest.TestCase):
    _restore_env, _git, _write, _reg, _wt, _br, _rec = (
        getattr(s4.WorkSizingS4, n) for n in ("_restore_env", "_git", "_write", "_reg", "_wt", "_br", "_rec"))

    def setUp(self):
        s4.WorkSizingS4.setUp(self)
        os.environ["HOME"] = str(self.root / "own")
        self.runs = self.root / "own/Library/Logs/claude-weekly/run-seed-runs"
        self.runs.mkdir(parents=True)

    def _run(self, session, oid=None, n=0, repo=None, **links):
        self._write(self.runs, "20261225-00000%d-shop.x.%s.json" % (n, session[:8]), json.dumps(
            {"session": session, "repo": str(repo or self.repo), "started": n, "work": oid and work(oid), **links}))

    def _log(self):
        return [json.loads(x) for x in (self.logs / "build-review.jsonl").read_text().splitlines()]

    def _links(self, branch=None):
        return [x for x in self._log() if x.get("kind") == "fix-link" and branch in (None, x["branch"])]

    def _loop(self, wt, session, outcome="clean"):
        real = ("--verdicts", str(self.root / "v.txt")) if outcome == "cap" else ("--found", "0")
        self._write(self.root, "v.txt", "src/a.py:1 — [S2] defect\nverdict: WRONG\nclass: A\nevidence: traced\nfix: x\n")
        for args in (("round", *real, "--fixed", "0", "--check", "green"), ("end", "--outcome", outcome)):
            r = self._br(wt, session, *args)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return self._rec(wt), r.stdout

    def _commit(self, wt, message="brief"):
        self._git(wt, "add", "-A")
        self._git(wt, "commit", "-q", "--allow-empty", "-m", message)

    def test_a_loop_takes_its_own_sessions_work(self):
        self._run("sess-one", A)
        self._run("sess-one", None, n=1)          # the same session resumed where its work could not be planned
        self._run("sess-two", A)
        self._run("sess-two", C, n=1)             # one session, two works
        self._run("sess-fix", A, fix_kind="build", fix_blob="b" * 40)
        self._run("sess-fix", C, n=1, fix_kind="build", fix_blob="b" * 40)
        self._run("sess-far", A, repo=self.root)  # another repo's record
        self._run("sess-odd", "no id")

        def links(session):
            return rw.session_links(str(self.repo), session)
        self.assertEqual(links("sess-one"), {"original_id": A})
        self.assertEqual(links("sess-two"), {"original_id": None}, "unknown for good, once one record has expired too")
        self.assertEqual(links("sess-fix"), {"original_id": None, "fix_kind": "build", "fix_blob": "b" * 40},
                         "what its records agree on stands")
        self.assertEqual([links(s) for s in ("sess-far", "sess-odd", "sess-non", "", None, "../x")], [{}] * 6)

    def test_an_end_names_its_work_and_tip_and_decides_as_it_did(self):
        seen = {}
        for topic, oid in (("plain", None), ("known", A)):
            wt, _ = self._wt(topic, {"src/a.py": "x\n" * 200})
            if oid:
                self._run("s-" + topic, oid)
            d, out = self._loop(wt, "s-" + topic)
            self.assertEqual((d.get("original_id"), d["build_tip"]), (oid, self._git(wt, "rev-parse", "HEAD")))
            self.assertEqual("original_id" in d, bool(oid))
            row = ur.sizing(self._log()[-1])
            self.assertEqual((row.get("original_id"), row["build_tip"]), (oid, d["build_tip"]), "the export takes both")
            cap = self._br(wt, "s-" + topic, "cap").stdout
            seen[topic] = ({k: d.get(k) for k in ("outcome", "hold_cause", "landed_pair", "planned_pair", "first_review_pair")},
                           d["coverage"]["covered"], out.replace(topic, ""), cap.replace(topic, ""), sorted(set(d) - set(STAMPS)))
        self.assertEqual(seen["plain"], seen["known"], "no cap, end or coverage reads a stamp")

    def test_a_run_that_died_keeps_its_work_and_the_next_never_takes_it(self):
        # one branch, one topic: the task changed, then a session whose work is not known
        wt, branch = self._wt("reuse", {"src/a.py": "x\n"}, brief="Task: one\n")
        first = rw.branch_work(str(self.repo), branch)["original_id"]
        self._write(wt, "docs/handoff/2026-12-19-reuse.md", "Task: another\n")
        self._commit(wt)
        second = rw.branch_work(str(self.repo), branch)["original_id"]
        self.assertNotEqual(first, second)
        self._run("one-first", first)
        self._run("two-second", second)
        r = self._br(wt, "one-first", "round", "--found", "0", "--fixed", "0", "--check", "green")
        self.assertEqual(r.returncode, 0, r.stderr)
        tip = self._git(wt, "rev-parse", "HEAD")
        self._commit(wt, "later work")
        d, _ = self._loop(wt, "two-second")
        self.assertEqual(d["original_id"], second)
        died = next(x for x in self._log() if x.get("outcome") == "died")
        self.assertEqual((died["original_id"], died["build_tip"]), (first, tip), "its last round's commit, not the next run's")
        self._commit(wt, "unrelated")
        d, _ = self._loop(wt, "three-third")
        self.assertNotIn("original_id", d)

    def test_a_finish_never_stands_for_the_build(self):
        wt, branch = self._wt("fin", {"src/a.py": "x\n"})
        self._run("s-finish", A)
        d = s4.br.fresh_record(str(wt), branch, str(self.repo), "s-finish", "finish")
        self.assertFalse(set(d) & set(STAMPS))
        self.assertEqual(s4.br.build_tip_of(str(wt), "HEAD", "finish"), {})

    def _stub(self, name, body):
        self._write(self.root, name, "#!/bin/sh\n" + body)
        (self.root / name).chmod(0o755)
        return str(self.root / name)

    def _park(self, wt, session, dispatch):
        with patch.dict(os.environ, {"BUILD_REVIEW_DISPATCH": self._stub("dispatch", dispatch),
                                     "BUILD_REVIEW_ASK": self._stub("ask", "exit 1\n")}):
            self._loop(wt, session, "cap")
            r = self._br(wt, session, "park")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return self._rec(wt)["parked"]["road"]

    def _parked(self, road, dispatch):
        """A capped build whose park went ROAD: its fix brief's path, its one link's row as exported, and another clone."""
        topic, sid = "park-" + road, road + "-stopped"
        wt, branch = self._wt(topic, {"src/a.py": "x\n" * 200}, brief="# b\nTask: build it\n")
        rel = "docs/handoff/2026-12-19-%s.md" % topic
        self._run(sid, A)
        self.assertEqual(self._park(wt, sid, dispatch), road)
        rows = self._links(branch)
        self.assertEqual([x["session"] for x in rows], [sid], "one link a park, a refused dispatch's note included")
        first = self._git(wt, "log", "--reverse", "--format=%H", "-S## Build fix round", "--", rel).splitlines()[0]
        row = ur.sizing(rows[0])
        self.assertEqual({k: row.get(k) for k in ("original_id", "relation", "fix_kind", "fix_blob")},
                         {"original_id": A, "relation": "retry", "fix_kind": "build",
                          "fix_blob": self._git(wt, "rev-parse", "%s:%s" % (first, rel))})
        far = self.root / ("far-" + road)
        subprocess.run(["git", "clone", "-q", "-b", branch, str(wt), str(far)], check=True)
        return rel, row, far

    def test_a_park_that_asks_at_once_links_its_own_round(self):
        rel, row, _ = self._parked("fix-round", "echo queued\n")
        wt = self.root / "wt-park-fix-round"
        self._commit(wt, "the round's work")
        self._run("again-stopped", C)
        self.assertEqual(self._park(wt, "again-stopped", "echo queued\n"), "ask", "no progress")
        last = self._links()[-1]
        self.assertEqual((last["session"], last["original_id"]), ("again-stopped", C))
        self.assertNotEqual(last["fix_blob"], row["fix_blob"], "a second round is not the first one's")
        self.assertEqual(rw.fix_links(str(wt), rel)["fix_blob"], last["fix_blob"])

    def test_a_reopened_loop_drops_the_end_it_had(self):
        wt, _ = self._wt("again", {"src/a.py": "x\n"})
        self._run("s-again", A)
        r = self._br(wt, "s-again", "end", "--outcome", "held", "--why", "x")
        self.assertEqual((r.returncode, self._rec(wt)["build_tip"]), (0, self._git(wt, "rev-parse", "HEAD")), r.stderr)
        rec = Path(self._git(wt, "rev-parse", "--absolute-git-dir")) / "claude/build-review.json"
        rec.write_text(json.dumps(dict(self._rec(wt), split_ref="docs/plan.md#S9")))
        self._commit(wt, "more")
        r = self._br(wt, "s-again", "round", "--found", "0", "--fixed", "0", "--check", "green")
        self.assertEqual(r.returncode, 0, r.stderr)
        d = self._rec(wt)
        self.assertEqual((d["original_id"], "build_tip" in d, "split_ref" in d), (A, False, False))

    def test_a_merge_branch_keeps_its_recorded_source_and_no_other(self):
        # merge-shop, seeded by hand, serves the work A; a newer branch then takes the topic for C
        old, _ = self._wt("merge-shop", {"src/a.py": "x\n"})
        new, _ = self._wt("shop", {"src/b.py": "x\n"})
        self._run("m-source", A, relation="merge")
        self._run("n-newer", C)
        self.assertEqual(self._loop(new, "n-newer")[0]["original_id"], C)
        self.assertEqual(self._loop(old, "m-source")[0]["original_id"], A)
        self._commit(old, "another run of it")
        self.assertNotIn("original_id", self._loop(old, "x-unknown")[0], "no record names it: unresolved, never the topic's")

    def test_a_parks_fix_round_names_the_stopped_build_on_any_clone(self):
        for road, dispatch in (("fix-round", "echo queued\n"), ("ask", "echo refused; exit 1\n")):
            with self.subTest(road):
                rel, row, far = self._parked(road, dispatch)
                same = {k: row[k] for k in ("fix_kind", "fix_blob")}
                self.assertEqual(rw.fix_links(str(far), rel), same)
                for more in ("\n## D-list\n\n- **D1 — Cap park: x**\n  ➤ Answer: A\n", "\n## Continue from here (requeued)\n\nx\n"):
                    self._write(far, rel, (far / rel).read_text() + more)
                    self._commit(far)
                    self.assertEqual(rw.fix_links(str(far), rel), same, more)
                self._git(far, "config", "uploadpack.allowFilter", "true")
                for name, origin, want in (("sparse-", far, same), ("cut-", self.root / "gone", {})):
                    part = self.root / (name + road)
                    subprocess.run(["git", "clone", "-q", "--filter=blob:none", "file://%s" % far, str(part)], check=True)
                    self._git(part, "remote", "set-url", "origin", "file://%s" % origin)
                    self.assertEqual(rw.fix_links(str(part), rel), want, "an older blob is fetched, or nothing is said")
                self._run("%s-next" % road, C, **same)
                self.assertEqual(rw.session_links(str(self.repo), "%s-next" % road), {"original_id": C, **same},
                                 "the run that takes it keeps an id of its own beside the link")

    def test_a_park_of_a_build_whose_work_is_not_known_links_nothing(self):
        wt, _ = self._wt("blank", {"src/a.py": "x\n" * 200}, brief="Task: x\n")
        self._park(wt, "s-blank", "echo queued\n")
        self.assertEqual(self._links(), [])

    def test_whose_fix_round_a_brief_asks_for(self):
        land = "\n## Fix round 2026-12-26\n\nx\n"
        wt, _ = self._wt("kinds", {}, brief="Task: x\n")
        rel, blobs = "docs/handoff/2026-12-19-kinds.md", []
        self.assertEqual(rw.fix_links(str(wt), rel), {})
        self.assertEqual(rw.fix_links(str(wt), "docs/handoff/none.md"), {})
        for add, kind in ((FIX, "build"), (land, "landing"), (FIX.replace("## ", "### "), "build"), (FIX, "build"),
                          ("\n## Open feedback\n\nx\n", "build"), ("\n# The next step\n", None)):
            self._write(wt, rel, (wt / rel).read_text() + add)
            self._commit(wt)
            got = rw.fix_links(str(wt), rel)
            self.assertEqual(got.get("fix_kind"), kind, add)
            blobs.append(got.get("fix_blob"))
        self.assertEqual(len(set(blobs[:4])), 4, "a second round of one day is a round of its own")
        self.assertEqual(blobs[4:], [blobs[3], None])

    def test_two_stops_of_one_day_over_a_rewritten_brief_are_two_rounds(self):
        wt, _ = self._wt("twice", {}, brief="Task: x\n")
        rel, blobs = "docs/handoff/2026-12-19-twice.md", []
        for finding in ("A", "B", None, "C", "\n```text\nD\n```", "\n```text\nE\n```"):
            if finding is None:
                (wt / rel).unlink()
            else:
                self._write(wt, rel, "# b\n\n## Fix round 2026-12-25\n\nFix it.\n\nsrc/a.py:1 finding %s\n" % finding)
            self._commit(wt)
            if finding:
                blobs.append(rw.fix_links(str(wt), rel)["fix_blob"])
        self.assertEqual(len(set(blobs)), 5, "a finding quoted in a fence counts as any other")

    def test_a_round_keeps_its_blob_through_a_preparation(self):
        lr = s4.load_mod("landingready_s10", s4.B / "landingready.py")
        mail = "test" + "@" + "example.invalid"
        wt, branch = self._wt("folded", {"src/a.py": "x\n"}, brief="Task: x\n")
        rel = "docs/handoff/2026-12-19-folded.md"
        self._write(wt, rel, "Task: x\n" + FIX)
        self._commit(wt, "park")
        same = rw.fix_links(str(wt), rel, branch)
        answered = (wt / rel).read_text() + "\n## D-list\n\n- **D1 — Cap park: x**\n  ➤ Answer: A\n"
        self._write(wt, rel, answered)
        self._commit(wt, "answer")
        lr.prepare(wt, "origin/main", "x: prepared\n\nBody.\n\nCo-Authored-By: Test <%s>\n" % mail, brief=wt / rel,
                   identity=("Test", mail))
        self.assertEqual(self._git(wt, "log", "--format=%s", "origin/main..HEAD"), "x: prepared", "the park's commit folded away")
        r = self._br(wt, "s-folded", "end", "--outcome", "held", "--why", "x")
        self.assertEqual((r.returncode, (wt / rel).read_text()), (0, answered), r.stderr)
        self.assertNotEqual(rw.fix_links(str(wt), rel), same, "HEAD's own history no longer holds it")
        self.assertEqual(rw.fix_links(str(wt), rel, branch), same)
        self._write(wt, rel, answered + "\n## Continue from here (requeued)\n\nx\n")
        self._commit(wt, "requeued")
        self.assertEqual(rw.fix_links(str(wt), rel, branch), same)

    def test_a_splits_child_as_its_own_members_name_it(self):
        repo = str(self.repo)
        for doc in ("docs/plan.md", "docs/my plan.md", "/elsewhere/plan.md", "docs/a..b.md"):
            said = rw.split_ref(repo, doc, "S12")
            self.assertEqual(said, ur.work_member(rw.step_member(rw.step_path(repo, doc), "S12")), doc)
            self.assertEqual(ur.sizing({"split_ref": said})["split_ref"], said, "in a form that may leave the node")
        self.assertEqual(rw.split_ref(repo, "docs/plan.md", "S12"), "docs/plan.md#S12")
        self.assertIsNone(rw.split_ref(repo, "docs/plan.md", None))

    def test_a_merge_runs_links(self):
        def links(*args, handed=""):
            return subprocess.run([sys.executable, str(s4.B / "runwhy.py"), "links", *args], capture_output=True, text=True,
                                  env=dict(os.environ, DISPATCH_WORK=handed)).stdout.strip()
        self.assertEqual(json.loads(links("--merge", handed=json.dumps(work(A)))), {"original_id": A, "relation": "merge"})
        self.assertEqual([links("--merge", handed=w) for w in ("null", "", "{", "{}")], ["{}"] * 4)
        self.assertEqual(links(), "{}")


if __name__ == "__main__":
    unittest.main(verbosity=1)
