"""`ops bound`'s readers of git, each through the whole pass (ops-prune S5–S6: a path or symbol that is gone), and where a pass goes on.

The stand-ins, the clone and the gate are ops_prune.py's, whose own cases ops_prune.sh runs. Nothing live is read.
"""
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("prune_cases", str(Path(__file__).with_name("ops_prune.py")))   # the lib has its name
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)
B, P, ops, DAY, T0, iso = C.B, C.P, C.ops, C.DAY, C.T0, C.iso
REAL = dict(P.READERS)
REP = "claude/h/2027-01-01-rep"   # the branch and pull request 7 are what bug 1 was found on
TEXT = "".join("def f%d(): return %d\n" % (i, i * i) for i in range(12))


class Git(C.Prune):
    def lines(self, path, paginate=True):
        for start, rows in (("repos/ex/demo/branches?", getattr(self, "branches", None)), ("repos/ex/demo/pulls?state=open&", getattr(self, "waiting", None))):
            if path.startswith(start) and rows is not None:
                self.read(path)
                return json.loads(json.dumps(rows))
        return super().lines(path, paginate)

    def put(self, path, days, text=TEXT, message=None):
        at = self.clone / path
        at.parent.mkdir(parents=True, exist_ok=True)
        at.write_text(text)
        return self.save(path, days, message)

    def drop(self, path, days, message=None):
        self.git("rm", "-q", "--", path)
        return self.save(None, days, message or "Drop %s" % path)

    def save(self, path, days, message=None):
        if path:
            self.git("add", "--", path)
        self.git("commit", "-q", "-m", message or path, at=T0 + int(days * DAY))
        return self.git("rev-parse", "HEAD")

    def branch(self, name, sha):
        return {"name": name, "commit": {"sha": sha}}

    def ready(self, answer=None, where="lib/x.py:3", **kw):
        """`judging()` on the real readers, bug 1's `Where:` WHERE."""
        self.judging(answer, **kw)
        self.stub(P, "READERS", REAL)
        self.issues[1]["body"] = self.issues[1]["body"].replace("lib/x.py:3", where)
        self.branches, self.waiting = [self.branch("main", self.head)], []

    def gone(self, answer=None, path="lib/x.py", where=None, **kw):
        """`ready()` where main had PATH from day -9 and lost it on day -4; the commit that removed it."""
        self.ready(answer, where or path + ":3", **kw)
        self.put(path, -9)
        sha = self.drop(path, -4)
        self.push()
        return sha

    def fork(self, name, base="main"):
        self.git("checkout", "-q", "-b", name, base)

    def land(self, name, days, *how):
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--no-ff", *how, "-m", "Merge %s" % name, name, at=T0 + days * DAY)
        return self.git("rev-parse", "HEAD")

    def cited(self):
        return [e["commit"] for _, item, _ in self.calls for e in item["evidence"]]

    def nothing(self, *reads):
        """The pass closes, asks and says nothing of the bug, armed or not."""
        self.assertEqual((self.acts(write=False), self.acts(), self.calls, self.writes), ([], [], [], []))

    def squashed(self, last, on):
        """main as `gone()` left it, but for a commit before the removal that took what the branch then had; the branch's LAST text now."""
        self.git("reset", "-q", "--hard", self.sha + "^")
        self.put("lib/x.py", -7, "new = change_one\n")
        self.sha = self.drop("lib/x.py", -4)
        self.push()
        self.git("checkout", "-q", "-b", "b", self.sha + "^^")
        at = self.put("lib/x.py", -8, last)
        self.git("checkout", "-q", "main")
        self.branches = [self.branch("main", self.head), self.branch(REP, at)]

    # ---- a path that is gone

    def test_removed_file_is_judged_closed_told_with_its_commit_and_undone(self):
        sha = self.gone()
        self.issue(2, where="lib/none.py:1")
        self.assertEqual((self.acts(write=False), self.calls, self.writes), ([(1, "would")], [], []))
        counts, rows = self.run_at(0)
        self.assertEqual([(r["number"], r["event"]) for r in rows], [(1, "pruned")])
        (n, item, spent), = self.calls
        self.assertEqual((n, spent, self.cited()), (1, 1, [sha]))
        shown = item["evidence"][0]
        self.assertEqual(shown["shows"], "path `lib/x.py` gone")
        for words in ("The commit's message: Drop lib/x.py\n", "D\tlib/x.py\n", "The removed file, from its start:\n" + TEXT[:-1]):
            self.assertIn(words, shown["diff"])
        self.assertNotIn(self.head, shown["diff"].replace(sha, ""))
        self.assertEqual(item["filed"], iso(T0 - 20 * DAY))
        said = self.comments[1][-1]["body"]
        self.assertTrue(said.startswith(B.PRUNE_HEAD + "path `lib/x.py` gone, commit %s of `demo`). Read again on its main at %s," % (sha, self.head)), said)
        replay = re.search(r"To see it: `(git diff [^`]+)`", said)[1]
        self.assertIn("deleted file mode 100644", self.git(*shlex.split(replay)[1:]))
        self.assertEqual({k: self.kept()["proof"]["1"]["facts"][0][k] for k in ("kind", "path", "commit", "parent")},
                         {"kind": "path", "path": "lib/x.py", "commit": sha, "parent": self.git("rev-parse", sha + "^")})
        after, _ = self.run_at(0.1)   # what the bound counts is as it was
        self.assertEqual({k: (counts["demo"][k], after["demo"][k]) for k in ("fixed", "bound", "forgotten", "pruned")},
                         {"fixed": (0, 0), "bound": (50, 50), "forgotten": (0, 0), "pruned": (0, 1)})
        self.assertEqual((self.undo(1)[0], self.state(1)), (0, ("open", ["bug"])))
        self.assertEqual((self.acts(1.1), len(self.calls)), ([], 1))   # reopened since its commit

    def test_root_dot_and_numbered_paths(self):
        for path, where in (("AGENTS.md", None), (".gitignore", ".gitignore"), ("Makefile", "`Makefile`, the all target"), (".github/w/x.yml", None),
                            (".circleci/config", "./.circleci/config:3-9"), ("lib/x.py", "lib/x.py:3\u20139"), ("lib/x.py", "main, `lib/x.py:L4`; then f3()"),
                            ("lib/x.py", "lib/x.py#L3.")):
            with self.subTest(where or path):
                sha = self.gone(path=path, where=where)
                self.assertEqual((self.acts(), self.cited()), ([(1, "pruned")], [sha]))
        self.assertEqual(P.where_paths("the read/write path, https://x.y/lib/z.py, lib/*.py, ../a.py, 12:30, v1.2, " + "a" * P.PATH_LEN + ".py"), [])
        self.assertEqual(len(P.where_paths(" ".join("lib/x%d.py" % i for i in range(40)))), P.PATHS_MAX)

    def test_a_file_that_may_still_be_there_proves_nothing(self):
        def folder():
            self.drop("lib/x.py", -4)
            self.put("lib/x.py/part.py", -3)

        def folder_that_went():
            folder()
            self.drop("lib/x.py/part.py", -2)

        def linked():
            self.put("src/x.py", -9, "own\n")
            self.drop("lib/x.py", -4)
            os.symlink("src", self.clone / "lib")   # git took the empty folder away
            self.save("lib", -3)

        def moved():
            (self.clone / "src").mkdir()
            self.git("mv", "lib/x.py", "src/y.py")
            self.save(None, -4, "move")

        def moved_on_a_branch():   # added, then removed: a move all the same, once landed
            self.fork("mv")
            self.put("src/y.py", -4)
            self.drop("lib/x.py", -4)
            self.land("mv", -3)

        def back():
            self.drop("lib/x.py", -4)
            self.put("lib/x.py", -3)

        def moved_in_two():
            self.put("src/y.py", -6, "# its new home\n" + TEXT)
            self.drop("lib/x.py", -4)

        def moved_later():
            self.drop("lib/x.py", -4)
            self.put("src/y.py", -3)

        def moved_with_few_words():
            self.put("lib/x.py", -8, "a = 1\nb = 2\n")
            self.drop("lib/x.py", -4)
            self.put("src/y.py", -3, "a = 1\nb = 2\n")

        def moved_with_short_lines():
            self.put("lib/x.py", -8, "".join("k%d: v\n" % i for i in range(20)))
            self.drop("lib/x.py", -4)
            self.put("src/y.py", -3, "".join("k%d: v\n" % i for i in range(1, 21)))

        def split():
            rows = TEXT.splitlines(True)
            self.git("rm", "-q", "lib/x.py")
            for i in range(3):
                self.put("src/p%d.py" % i, -4, "".join(rows[i::3]))

        def remnant():   # what the report met went first, and the removal took a last line
            self.put("lib/x.py", -25)
            self.put("src/y.py", -8)
            self.put("lib/x.py", -8, "from y import *\n")
            self.drop("lib/x.py", -4)

        def reworked_beside_its_removal():   # main's own text of it, which the removing side never had
            self.fork("rm")
            self.drop("lib/x.py", -8)
            self.git("checkout", "-q", "main")
            text = "".join("def other%d(): return 'other'\n" % i for i in range(12))
            self.put("lib/x.py", -6, text)
            self.put("src/new.py", -6, text)
            self.git("merge", "-q", "--no-ff", "--no-commit", "-s", "ours", "rm", at=T0 - 3 * DAY)
            self.git("rm", "-q", "lib/x.py")
            self.save(None, -3, "Merge rm")

        def folded():
            self.put("lib/big.py", -9, "".join("big%d = %d\n" % (i, i) for i in range(90)))
            self.git("rm", "-q", "lib/x.py")
            self.put("lib/big.py", -4, (self.clone / "lib/big.py").read_text() + "".join("    " + x + "\n" for x in TEXT.split("\n")))

        def moved_past_the_limit():   # git gives up looking for moves there, and says so on stderr alone
            self.git("config", "diff.renameLimit", "1")
            for i in range(3):
                self.put("old%d" % i, -9, "old %d\n" % i)
            for i in range(3):
                self.git("rm", "-q", "old%d" % i)
                (self.clone / ("new%d" % i)).write_text("new %d\n" % i)
            self.git("rm", "-q", "lib/x.py")
            (self.clone / "src").mkdir()
            (self.clone / "src/y.py").write_text(TEXT + "more = 1\n")
            self.git("add", "-A")
            self.save(None, -4, "many")
            with patch.object(P, "lives_on", lambda *_: False):
                self.push()
                self.nothing()

        for name, do in (("moved in two steps", moved_in_two), ("moved a day later", moved_later), ("a short one moved later", moved_with_few_words), ("short lines, moved later", moved_with_short_lines), ("split over three", split), ("moved, its remnant removed", remnant), ("reworked beside its removal", reworked_beside_its_removal), ("into a file that stood", folded),
                         ("moved past git's limit", moved_past_the_limit), ("never tracked", lambda: self.drop("lib/x.py", -4)), ("still there", lambda: None), ("back", back), ("a folder now", folder),
                         ("a folder since, gone too", folder_that_went), ("under a link", linked), ("moved", moved), ("moved on a branch", moved_on_a_branch),
                         ("a longer path", lambda: (self.drop("lib/x.py", -4), self.put("pkg/lib/x.py", -9, "own\n")))):
            with self.subTest(name):
                self.ready(where="lib/w.py:3" if name == "never tracked" else "lib/x.py:3")
                if name != "moved, its remnant removed":
                    self.put("lib/x.py", -9)
                do()
                self.push()
                self.nothing()
        self.ready(where="lib/sub")   # a folder is no file
        self.put("lib/sub/x.py", -9)
        self.drop("lib/sub/x.py", -4)
        self.push()
        self.nothing()
        self.ready(where="lib/l.py")
        (self.clone / "lib").mkdir()
        os.symlink("../old", self.clone / "lib/l.py")
        self.save("lib/l.py", -9)
        self.drop("lib/l.py", -4)
        self.push()
        self.nothing()

    def test_the_commit_that_ended_it_is_cited_through_merges(self):
        self.ready()   # removed twice: the last end counts
        self.put("lib/x.py", -12)
        self.drop("lib/x.py", -11)
        self.put("lib/x.py", -9)
        last = self.drop("lib/x.py", -4)
        self.push()
        self.assertEqual((self.acts(), self.cited()), ([(1, "pruned")], [last]))
        for name in ("side", "resolution", "inner resolution", "back on the way", "both sides"):
            with self.subTest(name):
                self.ready()
                self.put("lib/x.py", -9)
                self.git("tag", "base")
                self.fork("s1")
                want = None
                if name == "side":
                    want = self.drop("lib/x.py", -5)
                    self.put("more", -5, "more\n")
                elif name == "back on the way":
                    self.drop("lib/x.py", -6)
                    self.put("lib/x.py", -5)
                    self.drop("lib/x.py", -4)
                elif name == "both sides":   # main's own removal ended it, whatever else landed later
                    self.drop("lib/x.py", -5)
                    self.git("checkout", "-q", "main")
                    want = self.drop("lib/x.py", -4)
                else:
                    self.put("more", -5, "more\n")
                if name == "inner resolution":
                    self.fork("s2", "base")
                    self.put("own", -5, "own\n")
                    self.git("merge", "-q", "--no-ff", "--no-commit", "s1", at=T0 - 4 * DAY)
                    self.git("rm", "-q", "lib/x.py")
                    self.save(None, -4, "Merge s1")
                    self.land("s2", -3)
                elif name == "resolution":
                    self.git("checkout", "-q", "main")
                    self.git("merge", "-q", "--no-ff", "--no-commit", "s1", at=T0 - 3 * DAY)
                    self.git("rm", "-q", "lib/x.py")
                    want = self.save(None, -3, "Merge s1")
                else:
                    self.land("s1", -3)
                self.push()
                self.assertEqual((self.acts(), self.cited()), ([(1, "pruned")], [want]) if want else ([], []))

    def test_excluded_removal_is_never_judged_and_never_closed_on(self):
        left = "Drop it\n\nLeft: issue [bug-1] - not this one"
        for name, own, late in (("the reporting branch", None, lambda: self.assoc.update({self.sha: [self.pr(8, ref=REP)]})),
                                ("its number", None, lambda: self.assoc.update({self.sha: [self.pr(7)]})),
                                ("left", left, lambda: self.assoc.update({self.sha: [self.pr(8, body=left)]}))):
            with self.subTest(name):
                self.sha = self.gone(lambda item, late=late: (late(), ("prune", self.sha))[1])
                self.assertEqual((self.acts(), len(self.calls), self.writes), ([(1, "left")], 1, []))
                self.sha = self.gone()
                late()
                self.nothing()
                if own:
                    self.ready()
                    self.put("lib/x.py", -9)
                    self.drop("lib/x.py", -4, own)
                    self.push()
                    self.nothing()

    def test_path_back_before_the_close_and_a_bug_that_is_busy(self):
        def back(item, again=False):
            self.put("lib/x.py", -1)
            if again:
                self.drop("lib/x.py", -0.5)
            self.push()
            return "prune", self.sha
        for again in (False, True):
            self.sha = self.gone(lambda item, again=again: back(item, again))
            rows = self.run_at(0)[1]
            self.assertEqual(([(r["event"], r.get("why")) for r in rows], self.writes),
                             ([("left", "`lib/x.py` is on main again, or its end is another commit's by now")], []))
        self.gone()
        self.issues[1]["labels"].append({"name": ops.TAKEABLE})
        self.nothing()
        self.gone(lambda item: ("prune", "it is gone"))   # an answer with no commit in it
        self.assertEqual((self.acts(), self.acts(0.1), len(self.calls), self.writes), ([(1, "kept")], [], 1, []))

    def test_other_paths_the_report_names_are_part_of_the_evidence(self):
        first = self.gone(lambda item: ("keep", "no"), where="lib/x.py:3, lib/y.py:4, old")
        self.put("lib/y.py", -3, "another = file\n")
        self.push()
        self.assertEqual((self.acts(), self.cited()), ([(1, "kept")], [first]))
        self.assertIn("The report also names, and main still has: lib/y.py\n", self.calls[0][1]["evidence"][0]["diff"])
        second = self.drop("lib/y.py", -1)
        self.push()
        self.assertEqual((self.acts(0.1), self.cited()[1:]), ([(1, "kept")], [first, second]))

    def test_work_that_has_not_landed_may_bring_the_path_back(self):
        def took_main(name, how):   # the branch moved the file, then took main's removal in and kept its own copy
            on(name, moved=True)
            self.git("checkout", "-q", name)
            if how == "merge":
                self.git("merge", "-q", "-s", "ours", "--no-edit", "main", at=T0 - 3 * DAY)
            else:
                self.git("reset", "-q", "--hard", "main", "--")
                self.put("own.py", -3, TEXT + "more = 1\n")
            self.assertEqual((self.git("ls-files", "lib/x.py"), self.git("merge-base", name, "main")), ("", self.git("rev-parse", "main")))
            sha = self.git("rev-parse", "HEAD")
            self.git("checkout", "-q", "main")
            self.branches.append(self.branch(REP, sha))

        def reworked():   # the branch moved the text main had, then main rewrote it and removed that
            self.ready()
            self.put("lib/x.py", -25)
            on("b", moved=True, base="main")
            self.put("lib/x.py", -7, "".join("def other%d(): pass\n" % i for i in range(12)))
            self.sha = self.drop("lib/x.py", -4)
            self.push()
            self.branches = [self.branch("main", self.head), self.branch(REP, self.git("rev-parse", "b"))]

        def reworked_and_merged():
            reworked()
            self.git("checkout", "-q", "b")
            self.git("merge", "-q", "-s", "ours", "--no-edit", "main", at=T0 - 3 * DAY)
            self.branches[-1] = self.branch(REP, self.git("rev-parse", "HEAD"))
            self.git("checkout", "-q", "main")

        def older_than_the_move():   # main moved the text out before the filing; the branch has it still
            self.ready()
            self.put("lib/x.py", -30)
            self.fork("b")
            old = self.put("own", -29, "own\n")
            self.git("checkout", "-q", "main")
            self.put("src/y.py", -25)
            self.put("lib/x.py", -25, "from y import *\n")
            self.sha = self.drop("lib/x.py", -4)
            self.push()
            self.branches = [self.branch("main", self.head), self.branch(REP, old)]

        def seen_on(ref):   # found again before the removal, on a branch that still stands
            self.say(1, "Seen again: %s, a run\n\nSeen: %s\n" % (ref, iso(T0 - 6 * DAY)), at=T0 - 6 * DAY)
            self.branches.append(self.branch("claude/h/2027-01-02-two", on("b", "new = change_one\n")))

        def was_a_folder():   # where the branch left main; a file only later
            self.ready()
            self.put("lib/x.py/part.py", -12, "part = 1\n")
            self.fork("b")
            old = self.drop("lib/x.py/part.py", -11)
            self.git("checkout", "-q", "main")
            self.drop("lib/x.py/part.py", -10)
            self.put("lib/x.py", -9)
            self.sha = self.drop("lib/x.py", -4)
            self.push()
            self.branches = [self.branch("main", self.head), self.branch(REP, old)]

        def on(name, text=None, drop=False, moved=False, base=None):   # a branch from before the removal
            self.fork(name, base or self.sha + "^")
            if moved:
                self.git("mv", "lib/x.py", "own.py")
            sha = self.save(None, -8, "move") if moved else self.put("lib/x.py", -8, text) if text else self.drop("lib/x.py", -8) if drop else self.put("own", -8, "own\n")
            self.git("checkout", "-q", "main")
            return sha
        for name, do, want in (
                ("changed there", lambda: self.branches.append(self.branch(REP, on("b", "new = change_one\n"))), None),
                ("moved there", lambda: self.branches.append(self.branch(REP, on("b", moved=True))), None),
                ("moved there, main merged in", lambda: took_main("b", "merge"), None),
                ("moved there, on top of main", lambda: took_main("b", "rebase"), None),
                ("moved there, reworked on main", reworked, None),
                ("reworked, main merged in", reworked_and_merged, None),
                ("older than the move", older_than_the_move, None),
                ("seen again on another", lambda: seen_on("claude/h/2027-01-02-two"), None),
                ("seen again elsewhere", lambda: seen_on("a run"), "pruned"),
                ("a folder where it left main", was_a_folder, "pruned"),
                ("as main had it", lambda: self.branches.append(self.branch(REP, on("b"))), "pruned"),
                ("removed there too", lambda: self.branches.append(self.branch(REP, on("b", drop=True))), "pruned"),
                ("landed by a squash", lambda: self.squashed("new = change_one\n", on), "pruned"),
                ("landed, then more", lambda: self.squashed("newer = change_two\n", on), None),
                ("not fetched", lambda: self.branches.append(self.branch(REP, "f" * 40)), None),
                ("another branch", lambda: self.branches.append(self.branch("claude/h/2027-01-01-other", "f" * 40)), "pruned"),
                ("its open pull request", lambda: self.waiting.append(dict(self.pr(7), head={"ref": "patch-1", "sha": "f" * 40})), None),
                ("another pull request", lambda: self.waiting.append(dict(self.pr(9), head={"ref": "patch-1", "sha": "f" * 40})), "pruned")):
            with self.subTest(name):
                self.sha = self.gone()
                do()
                self.nothing() if want is None else self.assertEqual(self.acts(), [(1, want)])
        self.ready(where="deps.lock")   # git takes it for binary, there and here
        self.put(".gitattributes", -10, "*.lock binary\n")
        self.put("deps.lock", -9)
        self.fork("b")
        self.git("mv", "deps.lock", "own.lock")
        self.put("own.lock", -8, TEXT + "more = 1\n")
        self.branches.append(self.branch(REP, self.git("rev-parse", "HEAD")))
        self.git("checkout", "-q", "main")
        self.drop("deps.lock", -4)
        self.push()
        self.nothing()
        self.sha = self.gone(lambda item: (self.branches.append(self.branch(REP, "f" * 40)), ("prune", self.sha))[1])   # pushed meanwhile
        self.assertEqual((self.acts(), self.writes, len(self.calls)), ([(1, "left")], [], 1))
        for bad in ([], [{"name": "main"}], [self.branch("main", None)], [self.branch("dev", "f" * 40)]):
            with self.subTest(str(bad)):
                self.gone()
                self.branches = bad
                self.assertEqual((self.acts(code=3), self.calls), ([(1, "unread")], []))

    def test_a_source_named_by_number_alone_is_looked_for_once_closed(self):
        def there(found, *names):
            self.sha = self.gone(found=found)
            self.pulls[7] = self.pr(7, ref=REP)
            self.fork("b", self.sha + "^")
            sha = self.put("lib/x.py", -8, "new = change_one\n")
            self.git("checkout", "-q", "main")
            self.branches += [self.branch(name, sha) for name in names]
        for found, name, held in (("PR 7, review round 2", REP, True), ("PR 7, review round 2", "claude/h/2027-01-02-rep-redo", True),
                                  ("PR 7", "claude/h/2027-01-02-other", False), ("PR 8, round 2", REP, False), ("ex/other#7", REP, False)):
            with self.subTest(found, branch=name):
                there(found, name)
                self.nothing() if held else self.assertEqual(self.acts(), [(1, "pruned")])
                self.assertEqual("repos/ex/demo/pulls/7" in self.reads, found.startswith("PR 7"))
        there("PR 7", "claude/h/2027-01-02-rep-redo")   # still open, with the file as main had it, beside its redo
        self.waiting.append(dict(self.pr(7, ref=REP), head={"ref": REP, "sha": self.git("rev-parse", self.sha + "^")}))
        self.nothing()
        there("PR 7", REP)
        self.refuse = "demo/pulls/7$"   # no 404: it may be there
        self.assertEqual((self.acts(code=3), self.calls), ([(1, "unread")], []))

    def test_what_a_later_sighting_met_may_have_moved_out_too(self):
        first = "".join("def other%d(): pass\n" % i for i in range(12))
        for name, at_filing, at_sighting in (("at the filing", TEXT, None), ("at a sighting", first, TEXT)):
            for late in (False, True):   # it stands there before the pass, or comes back while the judge answers
                with self.subTest(name, late=late):
                    def back(item=None, late=late):
                        self.put("src/y.py", -1 if late else -7)
                        self.push()
                        return "prune", item and self.sha
                    self.ready(back if late else None)
                    self.put("lib/x.py", -25, at_filing)
                    if at_sighting:
                        self.put("lib/x.py", -10, at_sighting)
                        self.seen(1, at=T0 - 8 * DAY)
                    self.put("lib/x.py", -7, "from y import *\n")
                    if not late:
                        back()
                    self.sha = self.drop("lib/x.py", -4)
                    self.push()
                    if not late:
                        self.nothing()
                        continue
                    self.assertEqual([(r["event"], r["why"]) for r in self.run_at(0)[1]], [("left", "what the report met in `lib/x.py` stands on main under another name")])
                    self.assertEqual((self.writes, len(self.calls)), ([], 1))

    def test_text_main_took_after_the_filing_may_have_moved_out_too(self):
        first = "".join("def other%d(): pass\n" % i for i in range(12))
        for name, texts, moved, want in (("landed later", [(-18, TEXT)], -10, None), ("grown later", [(-25, first), (-18, first + TEXT * 2)], -10, None),
                                         ("pushed late", [(-25, TEXT)], -20.5, None), ("moved long before", [(-30, TEXT), (-26, first)], -28, "pruned"),
                                         ("dropped whole", [(-18, TEXT)], None, "pruned"),
                                         ("too many", [(-19 + i / 4, "text = 'number %d'\n" % i) for i in range(P.VERSIONS + 1)], None, None)):
            with self.subTest(name):
                self.ready()
                steps = [(at, "lib/x.py", text) for at, text in texts]
                if moved:
                    steps += [(moved, "src/y.py", TEXT), (moved, "lib/x.py", "from y import *\n")]
                for at, path, text in sorted(steps, key=lambda x: x[0]):
                    self.put(path, at, text)
                self.drop("lib/x.py", -4)
                self.push()
                self.nothing() if want is None else self.assertEqual(self.acts(), [(1, want)])

    def test_a_removal_by_a_redo_of_the_pull_request_named_is_excluded(self):
        def by_redo():
            self.assoc.update({self.sha: [self.pr(8, ref="claude/h/2027-01-02-rep-redo")]})
        for found in ("PR 7, review round 2", REP + ", review round 2"):
            with self.subTest(found):
                self.sha = self.gone(found=found)
                self.pulls[7] = self.pr(7, ref=REP)
                by_redo()
                self.nothing()
                self.sha = self.gone(lambda item: (by_redo(), ("prune", self.sha))[1], found=found)
                self.pulls[7] = self.pr(7, ref=REP)
                self.assertEqual(([(r["event"], r["why"]) for r in self.run_at(0)[1]], self.writes), ([("left", "its commit came with the branch that reported it")], []))

    def test_the_judge_is_told_of_a_named_file_whose_proof_was_dropped(self):
        for name, path, words in (("the reporting branch's", "lib/y.py", "its commit came with the branch that reported it"), ("guarded", ".env", "its text may not be shown"),
                                  ("commented on", "lib/y.py", "somebody commented on the bug since"), ("no room", "lib/y.py", "there is no room to show how")):
            with self.subTest(name):
                self.ready(lambda item: ("keep", "no"), where="lib/x.py:3, " + path)
                self.put("lib/x.py", -9)
                self.put(path, -9, "A = 'another file'\n" * (60 if name == "no room" else 1))
                sha = self.drop(path, -6)
                self.drop("lib/x.py", -4)
                self.push()
                if name == "the reporting branch's":
                    self.assoc[sha] = [self.pr(8, ref=REP)]
                if name == "commented on":
                    self.say(1, "It still fails.", at=T0 - 5 * DAY, by=C.STRANGER)
                with patch.object(P, "SHOWN_MAX", 1400 if name == "no room" else P.SHOWN_MAX):
                    self.assertEqual(self.acts(), [(1, "kept")])
                shown, = self.calls[-1][1]["evidence"]
                self.assertEqual(shown["shows"], "path `lib/x.py` gone")
                self.assertTrue(shown["diff"].startswith("The report also names files that may hold the defect still: `%s` is gone, but %s\n" % (path, words)), shown["diff"])

    def test_the_judge_is_told_what_may_have_moved(self):
        def shown():
            return self.calls[-1][1]["evidence"][0]["diff"]
        self.ready(lambda item: ("keep", "it moved"))   # under half of the file moved: gone, but said
        dead = "".join("def dead%d(): return %d\n" % (i, i) for i in range(30))
        self.put("lib/x.py", -9, dead + TEXT)
        self.put("src/y.py", -6)
        self.drop("lib/x.py", -4)
        self.push()
        self.assertEqual(self.acts(), [(1, "kept")])
        self.assertRegex(shown(), r"\nOf \d+ lines of it asked for, main has \d+ elsewhere, the most in: src/y\.py\Z")
        self.put("src/z.py", -1, dead[:60])   # what only main's head says asks nothing again
        self.push()
        self.assertEqual((self.acts(0.1), len(self.calls)), ([], 1))
        self.gone(lambda item: ("keep", "no"))
        self.assertEqual((self.acts(), "elsewhere" in shown()), ([(1, "kept")], False))
        for name, words in (("moved", "`lib/y.py` moved, or no one commit ended it"),
                            ("waits", "the branch it was found on has not landed, and may bring `lib/y.py` back"),
                            ("credential", "`lib/y.py` is gone, in a change that is not shown")):
            with self.subTest(name):
                self.ready(lambda item: ("keep", "no"), where="lib/x.py:3, lib/y.py:4, Fleet.cached")
                self.put("lib/x.py", -9)
                other = "".join("def other%d(): pass\n" % i for i in range(12))
                self.put("lib/y.py", -9, other if name != "credential" else "k = '%s_%s'\n" % ("ghp", "a1B2" * 9))
                self.fork("b")
                sha = self.put("lib/y.py", -8, "new = change_one\n")
                self.git("checkout", "-q", "main")
                if name == "moved":
                    (self.clone / "src").mkdir()
                    self.git("mv", "lib/y.py", "src/z.py")
                    self.save(None, -6, "move")
                else:
                    self.drop("lib/y.py", -6)
                self.drop("lib/x.py", -4)
                self.push()
                self.branches = [self.branch("main", self.head)] + [self.branch(REP, sha)] * (name == "waits")
                self.assertEqual(self.acts(), [(1, "kept")])
                self.assertTrue(shown().startswith("The report also names files that may hold the defect still: %s\n" % words), shown())
                self.assertEqual(len(self.calls[-1][1]["evidence"]), 1)

    def test_no_credential_leaves_and_a_persons_word_stops_the_close(self):
        self.ready(where=".env")
        self.put(".env", -9, "A=1\n")
        self.drop(".env", -4)
        self.push()
        self.nothing()
        self.ready()
        self.put("lib/x.py", -9, "k = '%s_%s'\n" % ("ghp", "a1B2" * 9))
        self.drop("lib/x.py", -4)
        self.push()
        self.nothing()
        for cut in (900, 600):   # half a token at the end of what is shown: no pattern knows it
            self.ready()
            token = "k%s = '%s_%s'\n" % ("k" * 40, "ghp", "a1B2" * 9)
            text = "x = 1\n" * 200
            text = text[:cut - 60] + "\n" + token + text
            self.put("lib/x.py", -9, text if cut == 900 else TEXT)
            self.drop("lib/x.py", -4, None if cut == 900 else "Drop\n\n" + text)
            self.push()
            self.nothing()
        self.stub(ops.common, "note_logins", lambda: ({C.BOT, "acct-owner"}, None))
        desk = "Queued.\r\n\r\n<!-- ops-desk: bug-1 queued -->"
        for days, by, words, closed in ((-3, C.STRANGER, "It still fails.", False), (-5, C.STRANGER, "It still fails.", True), (-3, C.BOT, "Still fails.", False), (-3, C.BOT, desk, True),
                                        (-3, C.BOT, "Still fails: the block after `<!-- BEGIN -->` is wrong", False), (-3, C.BOT, "Still fails.\n\n> <!-- ops-desk: bug-1 queued -->", False),
                                        (-3, C.BOT, "It still fails, see\n<!-- ops-desk: bug-1 queued -->\nabove", False), (-3, C.BOT, "More defects of this loop: y\n\n<!-- regatta-op: cm-1 -->", False),
                                        (-3, C.BOT, "Taken.\n\n<!-- helm-riders: claude/h/x -->\nRider: bug-2", True),
                                        (-3, "acct-owner", "It still fails.", False), (-3, "Acct-Owner", desk, True), (-3, C.STRANGER, desk, False)):
            with self.subTest(days=days, by=by, words=words):
                self.gone()
                self.stub(ops.common, "note_logins", lambda: ({C.BOT, "acct-owner"}, None))
                self.say(1, words, at=T0 + days * DAY, by=by)
                if closed:
                    self.assertEqual((self.acts(), self.state(1)[0]), ([(1, "pruned")], "closed"))
                else:
                    self.nothing()   # no judgment, and the report says so too
        self.gone(lambda item: (self.say(1, "It still fails.", at=T0, by=C.STRANGER), ("prune", self.cited()[-1]))[1])   # said meanwhile
        self.assertEqual(([r.get("why") for r in self.run_at(0)[1]], self.writes, len(self.calls)), (["somebody commented on it since the commit"], [], 1))

    def test_a_file_a_later_sighting_names_is_part_of_the_evidence(self):
        self.gone()
        self.put("lib/z.py", -8, "another = file\n")
        self.push()
        self.say(1, "Seen again: a run\n\nWhere: lib/z.py:1\nSeen: %s\n" % iso(T0 - 6 * DAY), at=T0 - 6 * DAY)
        self.acts()
        self.assertIn("The report also names, and main still has: lib/z.py\n", self.calls[0][1]["evidence"][0]["diff"])

    def test_an_unarmed_pass_tells_of_a_bug_once(self):
        def told():
            return B.digest(ops, [], 0)["events"].get("would pruned", 0)
        self.gone()
        self.arm = False
        real, behind = P.repo_git, []
        self.stub(P, "repo_git", lambda p, repo: (None, "its clone is behind") if behind else real(p, repo))
        for i in range(6):   # behind in every other pass
            behind[:] = [1] * (i % 2)
            self.acts(i / 24)
        self.assertEqual(told(), 1)
        self.issues[1]["labels"].append({"name": ops.TAKEABLE})   # not due now, so forgotten: told anew
        behind[:] = []
        self.acts(0.3)
        self.issues[1]["labels"].pop()
        self.acts(0.4)
        self.assertEqual(told(), 2)

    def test_a_bug_another_fix_carries_waits(self):
        for days, want in ((-2, None), (-5, [(1, "pruned")])):   # before the removal it says nothing
            with self.subTest(days):
                self.gone()
                self.issue(2, where="lib/none.py:1", labels=[ops.TAKEABLE])
                self.say(2, "Taken.\n\n<!-- helm-riders: claude/h/x -->\nRider: ex/log#1", at=T0 + days * DAY)
                self.nothing() if want is None else self.assertEqual(self.acts(), want)

    def test_removed_and_added_files_are_shown_before_a_cut(self):
        self.ready()
        self.put("lib/x.py", -9)
        for i in range(60):
            self.put("a/changed-file-%02d" % i, -9, "old %d\n" % i)
        self.git("rm", "-q", "lib/x.py")
        for i in range(60):
            (self.clone / ("a/changed-file-%02d" % i)).write_text("new %d\n" % i)
        (self.clone / "z.py").write_text("another = 1\n")
        self.git("add", "-A")
        self.save(None, -4, "many")
        self.push()
        self.acts()
        shown = self.calls[0][1]["evidence"][0]["diff"]
        self.assertIn("A: added):\nD\tlib/x.py\nA\tz.py\nM\ta/changed-file-00\n", shown)
        self.assertNotIn("changed-file-59", shown)

    # ---- time, and where a pass goes on

    def test_git_gets_the_time_that_is_left_and_a_failed_read_is_one_bugs(self):
        real, tick, asked = subprocess.run, [1000], []

        def run(cmd, *a, **kw):
            if cmd[0] == "git" and "timeout" in kw:
                asked.append((sum(tick), kw["timeout"]))
                if where in cmd and ("lib/x.py" in cmd or where != "--first-parent") and slow:
                    tick.append(slow[0])
                    raise subprocess.TimeoutExpired("git", kw["timeout"])
            return real(cmd, *a, **kw)
        room = B.BOUND_DEADLINE - P.TAIL
        for where, slow, want in (("--first-parent", [20], [(1, "unread"), (2, "pruned")]), ("--first-parent", [room - P.GIT_S + 5], [(1, "unread"), (2, "left")]),
                                  ("--first-parent", [room + 1], [(1, "left")]), ("merge-base", [room + 1], [(1, "left")]), ("rev-parse", [room + 1], [(1, "left")])):
            with self.subTest(where, slow=slow):
                self.gone()
                self.issue(2, where="lib/y.py:1")
                self.put("lib/y.py", -9)
                self.drop("lib/y.py", -4)
                self.push()
                self.branches = [self.branch("main", self.head)]
                tick[1:], asked[:] = [], []
                with patch.object(B.time, "monotonic", lambda: sum(tick)), patch.object(P.ops_judge.subprocess, "run", run):
                    rows = self.run_at(0, code=3 if want[0][1] == "unread" else 0)[1]
                self.assertEqual([(r["number"], r["event"]) for r in rows], want)
                self.assertTrue(asked and all(P.GIT_LEAST <= t <= max(P.GIT_LEAST, min(P.GIT_S, 1000 + room - at)) for at, t in asked), asked)

    def test_a_slow_path_leaves_the_pass_its_writes(self):
        real, tick = subprocess.run, [1000]

        def run(cmd, *a, **kw):
            if cmd[0] == "git" and "timeout" in kw:
                tick.append(4.9)
            return real(cmd, *a, **kw)

        def lost(p, snap, path):   # the first path's own reads start a second before the room ends
            tick.append(p.end - P.TAIL - 1 - sum(tick))
            return real_lost(p, snap, path)
        self.gone()
        real_lost = P.path_lost
        self.stub(P, "path_lost", lost)
        with patch.object(B.time, "monotonic", lambda: sum(tick)), patch.object(P.ops_judge.subprocess, "run", run):
            self.assertEqual(self.acts(), [(1, "left")])
        self.assertLess(sum(tick), 1000 + B.BOUND_DEADLINE - P.TAIL + 10)

    def test_ancestry_unread_after_the_answer_leaves_its_bug_alone(self):
        real = subprocess.run
        for name, end in (("a timeout", subprocess.TimeoutExpired("git", 1)), ("exit 128", subprocess.CompletedProcess([], 128, b"", b""))):
            with self.subTest(name):
                broken = []

                def run(cmd, *a, broken=broken, end=end, **kw):
                    if broken and cmd[0] == "git" and "merge-base" in cmd:
                        broken.append(cmd)
                        if isinstance(end, Exception):
                            raise end
                        return end
                    return real(cmd, *a, **kw)
                sha = self.gone(lambda item, broken=broken: (broken.append(1), ("prune", self.cited()[-1]))[1])
                self.recurring(3)
                self.issue(4, cls="B", repo="other")
                with patch.object(P.ops_judge.subprocess, "run", run):
                    counts, rows = self.run_at(8, code=3)
                self.assertEqual([(r["event"], "merge-base" in r["why"]) for r in rows if r.get("number") == 1], [("unread", True)])
                self.assertGreater(len(broken), 1)
                self.assertEqual((self.state(1), self.state(3)[0], "latent" in self.state(4)[1]), (("open", ["bug"]), "closed", True))
                again, rows = self.run_at(8.1)   # asked once, proved at the retry; a pass counts what stood as it began
                self.assertEqual(([(r["number"], r["event"]) for r in rows], self.cited()), ([(1, "pruned"), (4, "left")], [sha]))   # `other` has no clone
                self.assertEqual([(c["demo"]["fixed"], c["demo"]["pruned"]) for c in (counts, again, self.run_at(8.2)[0])], [(0, 0), (0, 0), (0, 1)])
                self.assertEqual(self.kept()["failed"], {})

    def test_a_kept_bug_is_quiet_armed_or_not_until_its_evidence_changes(self):
        sha = self.gone(lambda item: ("keep", "it moved"))
        self.assertEqual((self.acts(write=False), self.acts()), ([(1, "would")], [(1, "kept")]))
        self.assertEqual((self.acts(0.1), self.acts(0.2, write=False), self.cited()), ([], [], [sha]))
        self.arm = False
        self.assertEqual((self.acts(0.3), self.acts(0.4, write=False)), ([], []))
        self.arm = True
        self.put("lib/x.py", -2)
        new = self.drop("lib/x.py", -1)
        self.push()
        self.assertEqual((self.acts(0.5, write=False), self.acts(0.5), self.acts(0.6), self.cited()), ([(1, "would")], [(1, "kept")], [], [sha, new]))

    def reading_order(self, slow=(), facts=(), n=5):
        """Bugs 1 to N, the last of repo `other`, on a reader that notes each it is asked for: those of SLOW take the whole pass,
        those of FACTS have one."""
        self.judging(lambda item: ("keep", "no"))
        for i in range(2, n + 1):
            self.issue(i, repo="other" if i == n else "demo")
            self.issues[i]["body"] = self.issues[i]["body"].replace("Found: f", "Found: a run")
        self.tick, self.asked, self.each = [1000], [], 0

        def find(p, b, snap):
            self.asked.append(b.n)
            self.tick.append(B.BOUND_DEADLINE if b.n in slow else self.each)
            if b.n in slow:
                raise B.NoRoom
            return self.find(p, b, snap) if b.n in facts else []
        snap = P.repo_git
        self.stub(P, "READERS", {"key": (find, lambda *a: None)})
        self.stub(P, "repo_git", lambda p, repo: snap(p, "demo") if repo == "demo" else (SimpleNamespace(), None))
        self.stub(B.time, "monotonic", lambda: sum(self.tick))

    def turn(self, day, **kw):
        self.asked, self.tick[1:] = [], []
        self.acts(day, **kw)
        return self.asked

    def test_each_pass_goes_on_where_the_last_one_stopped(self):
        self.reading_order(slow=(1, 2, 3))
        self.assertEqual([self.turn(i / 24) for i in range(6)], [[1], [2], [3], [4, 5, 1], [1], [2]])
        self.reading_order(slow=(3,))
        self.assertEqual(self.turn(0, write=False), [1, 2, 3])   # a report keeps no place
        self.assertEqual([self.turn(0.1), self.turn(0.2), self.turn(0.3)], [[1, 2, 3], [3], [4, 5, 1, 2, 3]])
        self.arm = False   # nor does it take the arming to go on
        self.assertEqual([self.turn(0.4), self.turn(0.5)], [[3], [4, 5, 1, 2, 3]])
        self.issues[4].update(state="closed", state_reason="completed", closed_at=iso(T0))   # its place is the next one's
        B.save_state(ops.OPS, dict(self.kept(), prune_from=[T0 - 20 * DAY, 4]))
        self.assertEqual(self.turn(0.6), [5, 1, 2, 3])
        for torn in (None, [1], ["a", 2], [True, 1], {"a": 1}):
            B.save_state(ops.OPS, dict(self.kept(), prune_from=torn))
            self.assertEqual(self.turn(0.7), [1, 2, 3], torn)
        self.reading_order()
        self.assertEqual([self.turn(0), self.turn(0.1)], [[1, 2, 3, 4, 5]] * 2)
        with patch.object(B, "BOUND_DEADLINE", P.TAIL - 1):   # no time before the first: it keeps its turn
            B.save_state(ops.OPS, dict(self.kept(), prune_from=[T0 - 20 * DAY, 3]))
            self.assertEqual((self.turn(0.2), self.kept()["prune_from"]), ([], [T0 - 20 * DAY, 3]))

    def test_a_spent_day_and_a_judge_that_fails_hold_no_bug_back(self):
        self.reading_order(facts=(1, 2, 3, 4))
        B.save_state(ops.OPS, dict(self.kept(), slug=self.logbook, prune_calls=[T0 - 100] * (P.CALLS_MAX - 2)))
        self.assertEqual((self.turn(0), [c[0] for c in self.calls]), ([1, 2, 3, 4, 5], [1, 2]))
        self.assertEqual((self.turn(0.1), [c[0] for c in self.calls]), ([3, 4, 5, 1, 2], [1, 2]))   # the day is spent: all are read all the same
        self.assertEqual((self.turn(0.2), self.turn(1), [c[0] for c in self.calls]), ([4, 5, 1, 2, 3], [5, 1, 2, 3, 4], [1, 2, 3, 4]))
        self.reading_order(facts=(1, 2, 3, 4))
        self.answer = lambda item: 1 / 0
        self.assertEqual([self.turn(i / 24, code=3) for i in range(2)], [[1, 2, 3, 4, 5], [4, 5, 1, 2, 3]])
        self.assertEqual([c[0] for c in self.calls], [1, 2, 3, 4, 1, 2])
        self.reading_order(facts=(1, 2, 3, 4))   # reads that leave no room for a judgment, and then none for a read
        self.each = 75
        for i in range(12):
            self.turn(i / 24)
        self.assertEqual({c[0] for c in self.calls}, {1, 2, 3, 4})

    # ---- a symbol that is gone (S6)

    def sym_body(self, sym="old_fn"):
        return "def %s(val):\n    step = val + 100\n    return step * 2\n" % sym

    def sym_gone(self, answer=None, path="lib/x.py", sym="old_fn", where=None, extra="", **kw):
        """`ready()` where PATH had SYM from day -9 and lost it on day -4 while PATH stayed; the removing commit."""
        self.ready(answer, where or "%s:3, %s()" % (path, sym), **kw)
        self.put(path, -9, TEXT + extra + self.sym_body(sym))
        sha = self.put(path, -4, TEXT + extra, "Remove %s" % sym)
        self.push()
        return sha

    def test_removed_symbol_is_judged_closed_told_with_its_commit_and_undone(self):
        sha = self.sym_gone()
        self.issue(2, where="lib/x.py:3, keep_fn()")
        self.assertEqual((self.acts(write=False), self.calls, self.writes), ([(1, "would")], [], []))
        counts, rows = self.run_at(0)
        self.assertEqual([(r["number"], r["event"]) for r in rows], [(1, "pruned")])
        (n, item, spent), = self.calls
        self.assertEqual((n, spent, self.cited()), (1, 1, [sha]))
        shown = item["evidence"][0]
        self.assertEqual(shown["shows"], "symbol `old_fn` gone from `lib/x.py`")
        for words in ("The commit's message: Remove old_fn\n", "M\tlib/x.py", "-def old_fn(val):"):
            self.assertIn(words, shown["diff"])
        self.assertNotIn(self.head, shown["diff"].replace(sha, ""))
        said = self.comments[1][-1]["body"]
        self.assertTrue(said.startswith(B.PRUNE_HEAD + "symbol `old_fn` gone from `lib/x.py`, commit %s of `demo`). Read again on its main at %s," % (sha, self.head)), said)
        replay = re.search(r"To see it: `(git diff [^`]+)`", said)[1]
        self.assertIn("-def old_fn(val):", self.git(*shlex.split(replay)[1:]))
        self.assertEqual({k: self.kept()["proof"]["1"]["facts"][0][k] for k in ("kind", "path", "symbol", "commit", "parent")},
                         {"kind": "symbol", "path": "lib/x.py", "symbol": "old_fn", "commit": sha, "parent": self.git("rev-parse", sha + "^")})
        after, _ = self.run_at(0.1)
        self.assertEqual({k: (counts["demo"][k], after["demo"][k]) for k in ("fixed", "bound", "forgotten", "pruned")},
                         {"fixed": (0, 0), "bound": (50, 50), "forgotten": (0, 0), "pruned": (0, 1)})
        self.assertEqual((self.undo(1)[0], self.state(1)), (0, ("open", ["bug"])))
        self.assertEqual((self.acts(1.1), len(self.calls)), ([], 1))
        sha = self.sym_gone(where="x.py:3, old_fn()")   # unique short path resolves
        self.assertEqual((self.acts(), self.cited()), ([(1, "pruned")], [sha]))
        self.sym_gone(where="x.py:3, old_fn()")   # ambiguous short path proves nothing
        self.put("other/x.py", -9, "other = 1\n")
        self.push()
        self.nothing()
        self.sym_gone()   # undo without comment delivery uses the state record
        self.refuse_write = "/comments$"
        self.assertEqual(self.acts(code=3), [(1, "owed"), (1, "pruned")])
        self.refuse_write = None
        self.assertEqual((self.comments.get(1, []), self.undo(1)[0], self.state(1)), ([], 0, ("open", ["bug"])))

    def test_symbol_substring_and_never_present_prove_nothing_while_whole_word_does(self):
        self.ready(where="lib/x.py:3, old_fn()")   # only substrings existed and were removed
        self.put("lib/x.py", -9, TEXT + "def my_old_fn(): return 1\ndef old_fn_v2(): return 2\n")
        self.put("lib/x.py", -4, TEXT, "Drop substrings")
        self.push()
        self.nothing()
        self.ready(where="lib/x.py:3, ghost_fn()")   # never present
        self.put("lib/x.py", -9, TEXT)
        self.put("lib/x.py", -4, TEXT + "more = 1\n")
        self.push()
        self.nothing()
        self.ready(where="lib/x.py:3, old_fn()")   # removed only from an unnamed file
        self.put("lib/x.py", -9, TEXT)
        self.put("lib/other.py", -9, self.sym_body())
        self.put("lib/other.py", -4, "clean = 1\n")
        self.push()
        self.nothing()
        sha = self.sym_gone(extra="def old_fn_v2(): return 9\n")   # substring stays, whole word gone
        self.assertEqual((self.acts(), self.cited()), ([(1, "pruned")], [sha]))
        sha = self.sym_gone(extra="def my_old_fn(): return 9\n")   # later substring edit must not steal the SHA
        self.put("lib/x.py", -2, TEXT, "Drop my_old_fn")
        self.push()
        self.assertEqual((self.acts(), self.cited()), ([(1, "pruned")], [sha]))
        self.ready(lambda item: ("keep", "renamed"), where="lib/x.py:3, old_fn()")   # same substring count (-S would miss)
        self.put("lib/x.py", -9, TEXT + "def old_fn(): return 1\n")
        sha = self.put("lib/x.py", -4, TEXT + "def old_fn_v2(): return 1\n", "Rename to v2")
        self.push()
        self.assertEqual((self.acts(), self.cited()), ([(1, "kept")], [sha]))
        self.ready(where="lib/l.py, old_fn()")   # symlink target is no symbol definition
        (self.clone / "lib").mkdir()
        os.symlink("old_fn", self.clone / "lib/l.py")
        self.save("lib/l.py", -9)
        self.drop("lib/l.py", -4)
        self.push()
        self.nothing()

    def test_moved_symbol_and_renamed_restoration_require_actual_removing_sha(self):
        self.ready(where="modules/a/x.py:3, old_fn()")   # moved outside modules/
        self.put("modules/a/x.py", -9, TEXT + self.sym_body())
        self.put("scripts/y.py", -4, self.sym_body())
        self.put("modules/a/x.py", -4, TEXT, "Move old_fn")
        self.push()
        self.nothing()
        self.put("scripts/y.py", -2, "clean = 1\n", "Drop moved old_fn")   # child tree of move still held old_fn
        self.push()
        self.nothing()
        self.ready(where="lib/x.py:3, old_fn()")   # another file held old_fn at removal, deleted later
        self.put("lib/x.py", -9, TEXT + self.sym_body())
        self.put("lib/other.py", -9, "ref = old_fn\n")
        self.put("lib/x.py", -6, TEXT, "Drop from x")
        self.put("lib/other.py", -4, "ref = None\n", "Drop from other")
        self.push()
        self.nothing()
        self.sym_gone()   # renamed restoration still on main
        self.put("src/restored.py", -2, self.sym_body())
        self.push()
        self.nothing()
        self.put("src/restored.py", -1, "clean = 1\n", "Drop restored")   # restored then removed: C1 is not the final SHA
        self.push()
        self.nothing()
        self.ready(where="lib/x.py:3, src/restored.py:1, old_fn()")   # both named: cites C3, the actual removing SHA
        self.put("lib/x.py", -9, TEXT + self.sym_body())
        self.put("lib/x.py", -6, TEXT, "First remove")
        self.put("src/restored.py", -5, self.sym_body(), "Restore elsewhere")
        c3 = self.put("src/restored.py", -3, "clean = 1\n", "Final remove")
        self.push()
        self.assertEqual((self.acts(), self.cited()), ([(1, "pruned")], [c3]))
        self.sym_gone()   # restored and removed again in same file: cites the last removing SHA
        self.put("lib/x.py", -3, TEXT + self.sym_body(), "Restore")
        last = self.put("lib/x.py", -2, TEXT, "Remove again")
        self.push()
        self.assertEqual((self.acts(), self.cited()), ([(1, "pruned")], [last]))
        for name, do in (("restored in place", lambda: self.put("lib/x.py", -1, TEXT + self.sym_body())),
                         ("restored elsewhere", lambda: self.put("src/restored.py", -1, self.sym_body())),
                         ("restored elsewhere then removed", lambda: (self.put("src/restored.py", -1.5, self.sym_body()),
                                                                      self.put("src/restored.py", -1, "clean = 1\n")))):
            with self.subTest(name):
                self.sha = self.sym_gone(lambda item, do=do: (do(), self.push(), ("prune", self.sha))[2])
                rows = self.run_at(0)[1]
                self.assertEqual(([(r["event"], r.get("why")) for r in rows], self.writes),
                                 ([("left", "`old_fn` is on main again, or its end is another commit's by now")], []))
        self.ready(lambda item: ("keep", "body moved"), where="lib/x.py:3, old_fn()")   # body moved under a new name -> `now`
        body = "".join("    line_%d = val + %d\n" % (i, i * 11) for i in range(6))
        self.put("lib/x.py", -9, TEXT + "def old_fn(val):\n" + body)
        self.put("src/y.py", -4, "def new_fn(val):\n" + body)
        self.put("lib/x.py", -4, TEXT, "Drop old_fn")
        self.push()
        self.assertEqual(self.acts(), [(1, "kept")])
        self.assertRegex(self.calls[-1][1]["evidence"][0]["diff"], r"\nOf \d+ removed lines asked for, main has \d+ elsewhere, the most in: src/y\.py\Z")
        self.put("src/z.py", -1, "    line_0 = val + 0\n")   # `now` is not hashed: no re-ask
        self.push()
        self.assertEqual((self.acts(0.1), len(self.calls)), ([], 1))

    def test_symbol_removal_through_merges_cites_actual_removing_sha(self):
        for name in ("side", "side then old merge", "resolution", "inner resolution", "back on the way", "both sides"):
            with self.subTest(name):
                self.ready(where="lib/x.py:3, old_fn()")
                self.put("lib/x.py", -9, TEXT + self.sym_body())
                self.git("tag", "base")
                if name == "side then old merge":
                    self.fork("old_other", "base")
                    self.put("readme.md", -8, "hi\n")
                    self.git("checkout", "-q", "main")
                self.fork("s1", "base")
                want = None
                if name in ("side", "side then old merge"):
                    self.put("lib/x.py", -7, TEXT + "def old_fn(val):\n    return val + 999\n", "Edit old_fn")
                    want = self.put("lib/x.py", -5, TEXT, "Remove old_fn on side")
                    self.put("more.py", -5, "more = 1\n")
                elif name == "back on the way":
                    self.put("lib/x.py", -6, TEXT, "Remove")
                    self.put("lib/x.py", -5, TEXT + self.sym_body(), "Restore")
                    self.put("lib/x.py", -4, TEXT, "Remove again")
                elif name == "both sides":
                    self.put("lib/x.py", -5, TEXT, "Remove on side")
                    self.git("checkout", "-q", "main")
                    want = self.put("lib/x.py", -4, TEXT, "Remove on main")
                else:
                    self.put("more.py", -5, "more = 1\n")
                if name == "inner resolution":
                    self.fork("s2", "base")
                    self.put("own.py", -5, "own = 1\n")
                    self.git("merge", "-q", "--no-ff", "--no-commit", "s1", at=T0 - 4 * DAY)
                    (self.clone / "lib/x.py").write_text(TEXT)
                    self.save("lib/x.py", -4, "Merge s1")
                    self.land("s2", -3)
                elif name == "resolution":
                    self.git("checkout", "-q", "main")
                    self.git("merge", "-q", "--no-ff", "--no-commit", "s1", at=T0 - 3 * DAY)
                    (self.clone / "lib/x.py").write_text(TEXT)
                    want = self.save("lib/x.py", -3, "Merge s1")
                else:
                    self.land("s1", -3)
                if name == "side then old merge":
                    self.land("old_other", -2)
                self.push()
                self.assertEqual((self.acts(), self.cited()), ([(1, "pruned")], [want]) if want else ([], []))
        self.ready(where="lib/x.py:3, old_fn()")   # file moved to src/y.py while dropping old_fn: symbol reader still fires
        self.put("lib/x.py", -9, TEXT + self.sym_body())
        self.git("rm", "-q", "lib/x.py")
        sha = self.put("src/y.py", -4, TEXT, "Move x to y without old_fn")
        self.push()
        self.assertEqual((self.acts(), self.cited()), ([(1, "pruned")], [sha]))
        for name in ("inner restore dropped at land", "inner restore dropped with left"):
            with self.subTest(name):
                self.ready(where="lib/x.py:3, old_fn()")
                self.put("lib/x.py", -9, TEXT + self.sym_body())
                self.git("tag", "base")
                self.fork("s1", "base")
                self.put("lib/x.py", -7, TEXT, "Remove old_fn on s1")
                self.git("checkout", "-q", "main")
                self.put("readme.md", -6, "hi\n")
                self.git("checkout", "-q", "s1")
                self.git("merge", "-q", "--no-ff", "--no-commit", "main", at=T0 - 5 * DAY)
                (self.clone / "lib/x.py").write_text(TEXT + self.sym_body())
                self.save("lib/x.py", -5, "Restore old_fn in inner merge")
                if name == "inner restore dropped with left":
                    self.fork("s2", "base")
                    self.put("own.py", -5, "own = 1\n")
                    self.git("checkout", "-q", "s1")
                    self.git("merge", "-q", "--no-ff", "--no-commit", "s2", at=T0 - 4 * DAY)
                    (self.clone / "lib/x.py").write_text(TEXT)
                    self.save("lib/x.py", -4, "Drop old_fn in inner merge\n\nLeft: issue [bug-1] - not fixed")
                    self.land("s1", -3)
                else:
                    self.git("checkout", "-q", "main")
                    self.git("merge", "-q", "--no-ff", "--no-commit", "s1", at=T0 - 3 * DAY)
                    (self.clone / "lib/x.py").write_text(TEXT)
                    self.save("lib/x.py", -3, "Drop old_fn at land")
                self.push()
                self.nothing()
        self.ready(where="lib/x.py:3, old_fn()")   # main added old_fn elsewhere and only the merge dropped it
        self.put("lib/x.py", -9, TEXT + self.sym_body())
        self.git("tag", "base")
        self.fork("s1", "base")
        self.put("lib/x.py", -6, TEXT, "Remove old_fn from x on side")
        self.git("checkout", "-q", "main")
        self.put("lib/other.py", -5, self.sym_body(), "Add old_fn to other on main")
        self.git("merge", "-q", "--no-ff", "--no-commit", "s1", at=T0 - 3 * DAY)
        (self.clone / "lib/other.py").write_text("clean = 1\n")
        self.save("lib/other.py", -3, "Drop other old_fn at merge")
        self.push()
        self.nothing()
        self.ready(where="lib/x.py:3, old_fn()")   # two-commit side PR removes old_fn from untouched other.py then x.py
        self.put("lib/x.py", -9, TEXT + self.sym_body())
        self.put("lib/other.py", -9, self.sym_body())
        self.git("tag", "base")
        self.fork("s1", "base")
        self.put("lib/other.py", -6, "clean = 1\n", "Remove old_fn from other")
        s1 = self.put("lib/x.py", -5, TEXT, "Remove old_fn from x")
        self.land("s1", -3)
        self.push()
        self.assertEqual((self.acts(), self.cited()), ([(1, "pruned")], [s1]))
        for name in ("main restored in path", "main added caller in path", "main unrelated edit in path"):
            with self.subTest(name):
                self.ready(where="lib/x.py:3, old_fn()")
                self.put("lib/x.py", -9, TEXT + self.sym_body())
                self.git("tag", "base")
                self.fork("s1", "base")
                c1 = self.put("lib/x.py", -6, TEXT, "Remove old_fn on side")
                self.git("checkout", "-q", "main")
                if name == "main restored in path":
                    self.put("lib/x.py", -5, TEXT, "Drop old_fn on main")
                    self.put("lib/x.py", -4, TEXT + "def old_fn(a, b):\n    return a * b + 42\n", "Restore old_fn on main")
                elif name == "main added caller in path":
                    self.put("lib/x.py", -5, TEXT + self.sym_body() + "def caller():\n    return old_fn(7)\n", "Call old_fn on main")
                else:
                    self.put("lib/x.py", -5, "header = 1\n" + TEXT + self.sym_body(), "Unrelated edit on main")
                if name == "main unrelated edit in path":
                    self.land("s1", -3)
                else:
                    self.git("merge", "-q", "--no-ff", "--no-commit", "-X", "theirs", "s1", at=T0 - 3 * DAY)
                    (self.clone / "lib/x.py").write_text(TEXT)
                    self.save("lib/x.py", -3, "Drop old_fn at merge")
                self.push()
                if name == "main unrelated edit in path":
                    self.assertEqual((self.acts(), self.cited()), ([(1, "pruned")], [c1]))
                else:
                    self.nothing()
        for name in ("dir replace left", "dir replace pr7"):
            with self.subTest(name):
                self.ready(where="lib/x.py:3, old_fn()")
                self.put("lib/x.py", -9, TEXT + self.sym_body())
                self.git("tag", "base")
                self.fork("s1", "base")
                self.git("rm", "-q", "lib/x.py")
                self.put("lib/x.py/part.py", -6, self.sym_body(), "Replace file with dir holding old_fn")
                if name == "dir replace left":
                    self.put("lib/x.py/part.py", -5, "clean = 1\n", "Drop old_fn\n\nLeft: issue [bug-1] - still open")
                else:
                    c2 = self.drop("lib/x.py/part.py", -5)
                self.land("s1", -3)
                self.push()
                if name == "dir replace pr7":
                    self.assoc[c2] = [self.pr(7)]
                self.nothing()

    def test_excluded_symbol_removal_and_late_pr_change_never_judge_or_close(self):
        left = "Remove it\n\nLeft: issue [bug-1] - still open"
        for name, own, late in (("the reporting branch", None, lambda: self.assoc.update({self.sha: [self.pr(8, ref=REP)]})),
                                ("its number", None, lambda: self.assoc.update({self.sha: [self.pr(7)]})),
                                ("left", left, lambda: self.assoc.update({self.sha: [self.pr(8, body=left)]}))):
            with self.subTest(name):
                self.sha = self.sym_gone(lambda item, late=late: (late(), ("prune", self.sha))[1])
                self.assertEqual((self.acts(), len(self.calls), self.writes), ([(1, "left")], 1, []))
                self.sha = self.sym_gone()
                late()
                self.nothing()
                if own:
                    self.ready(where="lib/x.py:3, old_fn()")
                    self.put("lib/x.py", -9, TEXT + self.sym_body())
                    self.put("lib/x.py", -4, TEXT, own)
                    self.push()
                    self.nothing()
        for kind, pr_kw in (("merge reporting branch", {"ref": REP}), ("merge left", {"body": left})):
            with self.subTest(kind):
                self.ready(where="lib/x.py:3, old_fn()")
                self.put("lib/x.py", -9, TEXT + self.sym_body())
                self.fork("s1")
                s1 = self.put("lib/x.py", -5, TEXT, "Remove old_fn")
                merge = self.land("s1", -4)
                self.push()
                self.assoc[merge] = [self.pr(8, **pr_kw)]
                self.nothing()
                self.assoc.clear()
                self.answer = lambda item, s1=s1, merge=merge, pr_kw=pr_kw: (self.assoc.update({merge: [self.pr(8, **pr_kw)]}), ("prune", s1))[1]
                self.assertEqual((self.acts(), len(self.calls), self.writes), ([(1, "left")], 1, []))

        def on(name, text=None, moved=False):
            self.fork(name, self.sha + "^")
            if moved:
                sha = self.put("own.py", -8, self.sym_body())
            elif text is not None:
                sha = self.put("lib/x.py", -8, text)
            else:
                sha = self.put("own.py", -8, "own = 1\n")
            self.git("checkout", "-q", "main")
            return sha

        def bad_utf8(base):
            env = dict({k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, GIT_CONFIG_GLOBAL=os.devnull,
                       GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t", GIT_COMMITTER_NAME="t",
                       GIT_COMMITTER_EMAIL="t", GIT_COMMITTER_DATE="@%d +0000" % (T0 - 8 * DAY),
                       GIT_INDEX_FILE=str(self.root / "bad.idx"))
            blob = subprocess.run(["git", "-C", str(self.clone), "hash-object", "-w", "--stdin"], input=self.sym_body().encode(),
                                  env=env, check=True, capture_output=True).stdout.strip()
            subprocess.run(["git", "-C", str(self.clone), "read-tree", base], env=env, check=True, stdin=subprocess.DEVNULL)
            subprocess.run([b"git", b"-C", os.fsencode(self.clone), b"update-index", b"--add", b"--cacheinfo",
                            b"100644," + blob + b",lib/bad\x80.py"], env=env, check=True, stdin=subprocess.DEVNULL)
            tree = subprocess.run(["git", "-C", str(self.clone), "write-tree"], env=env, check=True, capture_output=True,
                                  stdin=subprocess.DEVNULL).stdout.strip()
            sha = subprocess.run(["git", "-C", str(self.clone), "commit-tree", tree.decode(), "-p", base, "-m", "bad utf8"],
                                 env=env, check=True, capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.strip()
            self.assertIn(b"lib/bad\x80.py", subprocess.run(["git", "-C", str(self.clone), "ls-tree", "-r", "-z", sha],
                                                           env=env, check=True, capture_output=True, stdin=subprocess.DEVNULL).stdout)
            return sha
        for name, do, want in (("changed there", lambda: self.branches.append(self.branch(REP, on("b", TEXT + self.sym_body() + "x = 1\n"))), None),
                               ("moved there", lambda: self.branches.append(self.branch(REP, on("b", moved=True))), None),
                               ("non-utf8 path there", lambda: self.branches.append(self.branch(REP, bad_utf8(self.sha + "^"))), None),
                               ("as main had it", lambda: self.branches.append(self.branch(REP, on("b"))), "pruned"),
                               ("removed there too", lambda: self.branches.append(self.branch(REP, on("b", TEXT))), "pruned"),
                               ("not fetched", lambda: self.branches.append(self.branch(REP, "f" * 40)), None),
                               ("open PR", lambda: self.waiting.append(dict(self.pr(7), head={"ref": "patch-1", "sha": "f" * 40})), None)):
            with self.subTest(name):
                self.sha = self.sym_gone()
                do()
                self.nothing() if want is None else self.assertEqual(self.acts(), [(1, want)])
        self.sha = self.sym_gone(lambda item: (self.branches.append(self.branch(REP, "f" * 40)), ("prune", self.sha))[1])
        self.assertEqual((self.acts(), self.writes, len(self.calls)), ([(1, "left")], [], 1))

    def test_symbol_failed_tree_read_defers_bug_and_preserves_other_work(self):
        real = subprocess.run
        for name, end in (("exit 128", subprocess.CompletedProcess([], 128, b"", b"")), ("timeout", subprocess.TimeoutExpired("git", 1))):
            with self.subTest("before " + name):
                def fail_one(cmd, *a, end=end, **kw):
                    if cmd[0] == "git" and "grep" in cmd and "old_fn" in cmd:
                        if isinstance(end, Exception):
                            raise end
                        return end
                    return real(cmd, *a, **kw)
                self.sym_gone()
                self.issue(2, where="lib/y.py:1, other_fn()")
                self.put("lib/y.py", -9, "def other_fn(): return 1\nkeep = 1\n")
                self.put("lib/y.py", -4, "keep = 1\n", "Remove other_fn")
                self.push()
                with patch.object(P.ops_judge.subprocess, "run", fail_one):
                    rows = self.run_at(0, code=3)[1]
                self.assertEqual([(r["number"], r["event"]) for r in rows], [(1, "unread"), (2, "pruned")])
                self.assertEqual((self.state(1)[0], self.state(2)[0], self.kept()["failed"]), ("open", "closed", {}))
            with self.subTest("at close " + name):
                broken = []

                def fail_close(cmd, *a, broken=broken, end=end, **kw):
                    if broken and cmd[0] == "git" and "grep" in cmd and "old_fn" in cmd:
                        if isinstance(end, Exception):
                            raise end
                        return end
                    return real(cmd, *a, **kw)
                sha = self.sym_gone(lambda item, broken=broken: (broken.append(1), ("prune", self.cited()[-1]))[1])
                self.recurring(3)
                with patch.object(P.ops_judge.subprocess, "run", fail_close):
                    rows = self.run_at(8, code=3)[1]
                self.assertEqual([(r["number"], r["event"]) for r in rows if r["number"] in (1, 3)], [(3, "pruned"), (1, "unread")])
                self.assertEqual((self.state(1)[0], self.kept()["failed"]), ("open", {}))
                self.assertEqual((self.acts(8.1), self.cited()), ([(1, "pruned")], [sha]))   # retried without a second judgment
        self.ready(where=".env, old_fn()")   # guarded file never goes to gate
        self.put(".env", -9, "old_fn=1\nKEEP=2\n")
        self.put(".env", -4, "KEEP=2\n")
        self.push()
        self.nothing()
        self.ready(where="lib/x.py:3, old_fn(), f0()")   # other symbol still on main is told to the judge
        self.put("lib/x.py", -9, TEXT + self.sym_body())
        self.put("lib/x.py", -4, TEXT, "Remove old_fn")
        self.push()
        self.acts()
        self.assertIn("The report also names, and main still has: f0\n", self.calls[0][1]["evidence"][0]["diff"])

    def test_symbol_path_guards_and_shown_budget(self):
        long_path = ("d" * 110 + "/") * 3 + "target.py"
        for name, full in (("comment marker", "<!--x/target.py"), ("newline", "a\nb/target.py"), ("backtick", "a`b/target.py"), ("overlong", long_path)):
            with self.subTest(name):
                self.sym_gone(path=full, where="target.py:3, old_fn()")
                self.nothing()   # exit 0, no unread row, no gate call
        self.ready(where="target.py:3, old_fn()")   # rejected resolved path must not fall back to deleted root target.py
        self.put("target.py", -9, TEXT + self.sym_body())
        self.drop("target.py", -6)
        self.put("<!--x/target.py", -5, TEXT)
        self.push()
        self.nothing()
        self.ready(where="target.py:3, lib/ok.py:3, old_fn()")   # bad resolved path becomes a safe `lost` note on sibling fact
        self.put("<!--x/target.py", -9, TEXT)
        self.put("lib/ok.py", -9, TEXT + self.sym_body())
        sha = self.put("lib/ok.py", -4, TEXT, "Remove old_fn")
        self.push()
        self.assertEqual((self.acts(), self.cited()), ([(1, "pruned")], [sha]))
        self.assertIn("`target.py` resolves to a path that cannot be shown", self.calls[0][1]["evidence"][0]["diff"])
        # two removed symbols at max PATH_LEN with maxed message, changed, diff, still, lost and now still fit shown()'s reduced budget
        path300 = ("p" * 98 + "/") * 2 + "p" * 97 + "/t.py"
        self.assertEqual(len(path300), P.PATH_LEN)
        still_syms = ["keep_sym_%02d_%s" % (i, "k" * 30) for i in range(10)]
        where = ", ".join([path300 + ":3", "old_fn1()", "old_fn2()"] + [s + "()" for s in still_syms] + ["ambig.py:1"])
        self.ready(where=where)
        for d in ("a", "b"):
            self.put("%s/ambig.py" % d, -9, "x = 1\n")
        body1 = "".join("    removed_line_alpha_%02d = val + %d\n" % (i, i * 17) for i in range(40))
        body2 = "".join("    removed_line_beta_%02d = val + %d\n" % (i, i * 19) for i in range(40))
        still_text = "".join("def %s(): return 1\n" % s for s in still_syms)
        self.put(path300, -9, TEXT + still_text + "def old_fn1(val):\n" + body1 + "def old_fn2(val):\n" + body2)
        for i in range(35):
            self.put("extra/file_%02d_%s.py" % (i, "f" * 20), -9, "x = %d\n" % i)
        self.put("src/copy_%s.py" % ("c" * 160), -4, "def moved(val):\n" + body1 + body2)
        for i in range(35):
            (self.clone / ("extra/file_%02d_%s.py" % (i, "f" * 20))).write_text("y = %d\n" % i)
        (self.clone / path300).write_text(TEXT + still_text)
        self.git("add", "-A")
        sha = self.save(None, -4, "Remove both " + "m" * 700)
        self.push()
        self.assertEqual((self.acts(), self.cited()), ([(1, "pruned")], [sha]))
        self.assertEqual(len(self.calls), 1)
        self.assertGreaterEqual(len(self.calls[0][1]["evidence"]), 1)
        # prune_code spends no call and caches nothing when shown() drops every fact
        sha = self.sym_gone()
        real_find, real_holds = P.READERS["symbol"]

        def two_oversized(*a):
            f = real_find(*a)[0]
            pad = "x" * (P.SHOWN_MAX - len(P.said(f)) - 10)
            return [dict(f, diff=f["diff"] + pad), dict(f, symbol="old_fn2", diff=f["diff"] + pad)]
        with patch.dict(P.READERS, symbol=(two_oversized, real_holds)):
            self.nothing()
            self.assertEqual(self.kept()["prune_checked"], {})
        # overlong symbol name is skipped cleanly
        huge = "s" * (P.SYM_LEN + 1)
        self.sym_gone(sym=huge)
        self.nothing()


for name in dir(C.Prune):
    if name.startswith("test_") and name not in vars(Git):   # ops_prune.sh runs those
        setattr(Git, name, None)

if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
