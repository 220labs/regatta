"""A reviewed replacement's promotion onto the build's branch (early-redesign S27), run by test_vendor_promote.sh; no
vendor starts. Each case has a bare origin, a main checkout and a linked worktree of its own.

    python3 test_vendor_promote.py <bin> <temp root> [case…]"""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

B, T = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "regatta/tests"))   # the core's suite guard
import own_config
own_config.own(T, "test_vendor_promote.sh")
sys.path.insert(0, str(B))
for k in list(os.environ):   # a session's own marks: they choose the road a build's record takes
    if k.startswith(("CLAUDE", "DISPATCH_", "BUILD_RESULT")) or k == "REGATTA_UNATTENDED":
        del os.environ[k]
import vendorlib as v
import vendorredesign as r

MINE = "claude/laptop/2026-12-26-two"
HEADS, ROUNDS = "refs/heads/" + MINE, "refs/build-review/" + MINE
RULED = {"valid": True, "verdict": "REDESIGN_IN_PLACE", "note": "sort once"}
HEAD = {"shop.py": "b = 2\n" * 8, "lib": "one file\n", "pack/a.py": "a = 1\n"}
CUT = "To x\n ! [remote failure] a -> b (remote failed to report status)\nerror: failed to push some refs to 'x'"


def report(*sevs, path="shop.py", word="WRONG"):
    return "".join("%s:%d — [%s] it breaks\nverdict: %s\nclass: A\nevidence: sort([b, a]) gives [b, a]\n\n" % (
        path, n, sev, word) for n, sev in enumerate(sevs, 1))


class VendorPromoteTests(unittest.TestCase):
    def setUp(self):
        self.br = r._br()
        self.fixture()

    def fixture(self, new=None, ignored=(), before=(), pilot=("S2",) * 3, after_cap=False):
        """A build at its reviewed head, its decision reserved, and a replacement in no ref: NEW's files over the head's
        ({name: None} takes one out). BEFORE: trailers under the reservation. PILOT: the reviewed round's findings."""
        tmp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(tmp.cleanup)
        top = Path(tmp.name).resolve()
        self.origin, main, self.wt = top / "origin.git", top / "shop", top / "shop" / ".claude" / "worktrees" / "two"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        main.mkdir()
        for args in (("init", "-q", "-b", "main"), ("config", "user.useConfigOnly", "true"), ("config", "user.name", "vendor"),
                     ("config", "user.email", "vendor"), ("config", "maintenance.auto", "false"), ("config", "gc.auto", "0"),
                     ("remote", "add", "origin", str(self.origin))):
            v.git(main, *args)
        self.main = main
        self.put(main, {".gitignore": ".claude/\n*.log\ncache\n"})
        self.commit(main)
        v.git(main, "worktree", "add", "-q", "-b", MINE, str(self.wt))
        self.put(self.wt, HEAD)
        self.head = self.commit(self.wt)
        new = new or {"shop.py": "c = 3\n" * 5}
        self.put(self.wt, new)
        v.git(self.wt, "add", "-f", "--", *(x for x in new if new[x]))   # an ignored name is a file like any other once tracked
        self.tip = self.commit(self.wt)
        v.git(self.wt, "reset", "-q", "--hard", self.head)
        self.put(self.wt, dict(ignored))
        self.ref = ""
        for line in (*before, "approach step=x reviewed=%s arm=treatment gated=no signal=E1 session=s nonce=1%s" % (
                self.head, " after_cap=yes" if after_cap else "")):
            self.ref = self.trailer(line)
        v.git(main, "update-ref", ROUNDS, self.ref)
        v.git(main, "push", "-q", "origin", "main", HEADS, ROUNDS)
        self.state = self.br.where(self.wt)[0].parent
        self.state.mkdir(exist_ok=True)
        (self.state / "pilot.md").write_text(report(*pilot))
        (self.state / "approach.json").write_text(json.dumps({"reservation": {"tip": self.ref}, "report": str(self.state / "pilot.md")}))
        self.pushes, self.waits = [], (0, 0)

    def put(self, at, files):
        for name, text in files.items():
            path = at / name
            if text is None:
                path.unlink()
                with contextlib.suppress(OSError):
                    path.parent.rmdir()
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

    def commit(self, at):
        v.git(at, "add", "-A")
        v.git(at, "commit", "-qm", "work")
        return v.git(at, "rev-parse", "HEAD")

    def tree(self, files):
        """A commit on the reviewed head that adds FILES; the worktree and its branch stay."""
        with tempfile.TemporaryDirectory(dir=T) as tmp:
            env = dict(os.environ, GIT_INDEX_FILE=tmp + "/index")
            r._raw(self.wt, "read-tree", self.head, env=env)
            for name, text in files.items():
                (Path(tmp) / "blob").write_text(text)
                blob = v.git(self.wt, "hash-object", "-w", "--no-filters", tmp + "/blob")
                r._raw(self.wt, "update-index", "--add", "--cacheinfo", "100644,%s,%s" % (blob, name), env=env)
            tree = r._raw(self.wt, "write-tree", env=env).decode().strip()
        return v.git(self.wt, "commit-tree", tree, "-p", self.head, "-m", "work")

    def trailer(self, line, on=None):
        return self.br.trailer_commit(str(self.main), self.ref if on is None else on, "Review loop: a case", line)[0]

    def ask(self, text="", push=None, read=None, **kw):
        """promote() over the review TEXT ("" for one that raised nothing); PUSH(send) stands in for the promotion's own push,
        READ for every read of origin once it was made."""
        (self.state / "review.md").write_text(text)
        how = {"verdicts": self.state / "review.md", "items": text.count("verdict:")} if text else {"found": 0}
        args = dict({"session": "s", "ruled": RULED, "rebuilt": {"stands": True, "tip": self.tip}, "reservation": self.ref, **how}, **kw)
        net, ls = self.br.net, self.br._ls_remote_origin

        def sent(wt, *a, **bound):
            if "--atomic" not in a:
                return net(wt, *a, **bound)
            self.pushes.append(a)
            self.assertEqual(bound, {"bound": 300}, "a push of code has more than the round ref's 30 s")
            return push(lambda: net(wt, *a, **bound)) if push else net(wt, *a, **bound)

        def asked(*a):
            return ("", "it is gone") if read and self.pushes else ls(*a)
        with patch.object(self.br, "net", side_effect=sent), patch.object(self.br, "_ls_remote_origin", side_effect=asked), \
                patch.object(r, "LOCK_WAITS", self.waits), contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()) as out:
            got = r.promote(self.wt, MINE, args.pop("session"), "main", self.head, args.pop("ruled"), args.pop("rebuilt"),
                            args.pop("reservation"), **args)
        self.assertEqual(out.getvalue(), "", "the verb's JSON has stdout to itself")
        return got

    def there(self, ref):
        return v.git(self.origin, "for-each-ref", "--format=%(objectname)", ref)

    def all_of_it(self):
        """Everything a refusal must leave as it was: the refs here and on origin, the index, each file, the loop's record."""
        files = {str(x.relative_to(self.wt)): os.readlink(x) if x.is_symlink() else x.read_bytes()
                 for x in self.wt.rglob("*") if x.is_symlink() or x.is_file()}
        record = self.state / "build-review.json"
        return (v.git(self.wt, "rev-parse", "HEAD"), v.git(self.wt, "ls-files", "-s"), files, self.there(HEADS), self.there(ROUNDS),
                v.git(self.wt, "for-each-ref", "refs/heads", "refs/build-review"), record.read_text() if record.exists() else None)

    def untouched(self, name, code, words, was=None, **kw):
        was = was or self.all_of_it()
        got = self.ask(**kw)
        self.assertEqual((name, got["promoted"], got["code"], got["tip"]), (name, False, code, None), got["why"])
        self.assertIn(words, got["why"], name)
        self.assertEqual(self.all_of_it(), was, name)

    def promoted(self, got):
        """One forward commit with the candidate's tree, here and on origin; the files are its files; one redesign, one cap."""
        self.assertEqual((got["promoted"], got["code"], got["why"]), (True, 0, ""))
        new = got["tip"]
        self.assertEqual(v.git(self.wt, "rev-list", "--parents", "main..HEAD").split("\n")[0], "%s %s" % (new, self.head))
        self.assertEqual(v.git(self.wt, "rev-parse", new + "^{tree}"), v.git(self.wt, "rev-parse", self.tip + "^{tree}"))
        self.assertEqual((self.there(HEADS), r._off(self.wt, new, MINE)), (new, ""))
        self.assertEqual(v.git(self.wt, "status", "--porcelain", "--untracked-files=all"), "")
        kept = {x.decode(): v.git(self.wt, "rev-parse", "HEAD:" + x.decode()) for x in r._raw(self.wt, "ls-files", "-z").split(b"\0") if x}
        self.assertEqual({x: v.git(self.wt, "hash-object", "--", x) for x in kept}, kept)
        ts = self.br.trailers(self.wt, self.there(ROUNDS))
        self.assertEqual(([t["kind"] for t in ts][-2:], ts[-1]["pre"]), (["approach", "redesign-auto"], self.head))
        self.assertEqual(v.git(self.wt, "rev-parse", ROUNDS), self.there(ROUNDS))
        d = self.br.load(self.state / "build-review.json")
        self.assertEqual((d["session"], d["grants"], d["redesigns"]), ("s", 1, [ts[-1]["sha"]]))
        return new

    def test_a_better_replacement_is_one_forward_commit_and_the_count_starts_over(self):
        new = self.promoted(self.ask(report("S2", "S2")))
        self.assertEqual(self.br.count_rounds(self.wt, {}, MINE, self.there(ROUNDS), None)[0], [])
        self.assertEqual((self.ask(report("S2", "S2"))["tip"], len(self.pushes)), (new, 1), "the same call again adds nothing")
        self.put(self.wt, {"shop.py": "d = 4\n"})
        later = self.commit(self.wt)
        self.assertEqual((self.ask()["tip"], v.git(self.wt, "rev-parse", "HEAD")), (new, later), "nor takes a fix made since away")

    def test_after_cap_promotion_preserves_the_continues_existing_grant_and_boundary(self):
        self.fixture(before=("round 1 found=5 source=build session=s", "continue session=s"), after_cap=True)
        d = self.br.fresh_record(str(self.wt), MINE, str(self.main), "s")
        d.update(rounds=[{"found": 5}], since_round=1, grants=1)
        self.br.save(self.state / "build-review.json", d)
        with patch.object(self.br, "rounds_cap", return_value=1):
            got = self.ask()
            self.assertEqual((got["promoted"], got["code"]), (True, 0), got)
            d = self.br.load(self.state / "build-review.json")
            self.assertEqual((d["grants"], d["since_round"], self.br.loop_cap(d, str(self.wt))), (1, 1, 2))
            self.assertEqual(self.ask()["tip"], got["tip"], "a recovered promotion adds no grant either")
        self.assertEqual(self.br.load(self.state / "build-review.json")["grants"], 1)

    def test_after_cap_promotion_without_a_review_entitlement_changes_nothing(self):
        self.fixture(after_cap=True)
        d = self.br.fresh_record(str(self.wt), MINE, str(self.main), "s")
        d["rounds"] = [{"found": 5}]
        self.br.save(self.state / "build-review.json", d)
        was = self.all_of_it()
        with patch.object(self.br, "rounds_cap", return_value=1):
            got = self.ask()
        self.assertEqual((got["promoted"], got["code"], self.all_of_it()), (False, 2, was))
        self.assertIn("no whole review entitlement", got["why"])

    def test_after_cap_an_unread_branch_copy_holds_the_promotion_for_a_retry(self):
        self.fixture(before=("round 1 found=5 source=build session=prior", "cap session=prior source=build"), after_cap=True)
        was = self.all_of_it()

        def unread(*a, item_out=None, **k):
            item_out.append(self.br.PARK_UNREAD)
            return 2
        with patch.object(self.br, "rounds_cap", return_value=1):
            with patch.object(self.br, "parked", side_effect=unread):
                got = self.ask()
            self.assertEqual((got["promoted"], got["code"], got["why"], self.all_of_it()), (False, 4, self.br.APPROACH_UNREAD, was))
            with patch.object(self.br, "parked", return_value=2):
                self.assertEqual(self.ask()["code"], 2, "a cap that does stand is a refusal")
            self.assertEqual(self.ask()["code"], 0, "the same call again, once origin answers")

    def test_the_same_call_again_leaves_the_next_fix_alone_before_it_is_committed(self):
        new = self.promoted(self.ask())
        for name, act in (("a file deleted", lambda: (self.wt / "shop.py").unlink()), ("the old text put back", lambda: self.put(self.wt, HEAD)),
                          ("another edit", lambda: self.put(self.wt, {"shop.py": "mine\n"}))):
            with self.subTest(name):
                act()
                was = self.all_of_it()
                got = self.ask()
                self.assertEqual((got["code"], got["tip"], self.all_of_it()), (0, new, was), got["why"])

    def test_a_review_that_found_nothing_and_a_loop_with_a_round_on_record(self):
        self.fixture(before=("round 1 found=5 fixed=0 left=0 check=green added=10 source=build session=s tip=-",))
        self.br.save(self.state / "build-review.json", {"branch": MINE, "session": "s", "rounds": [{"found": 5}]})
        self.promoted(self.ask())
        self.assertEqual(self.br.load(self.state / "build-review.json")["since_round"], 1)

    def test_a_file_that_becomes_a_folder_and_a_folder_that_becomes_a_file(self):
        self.fixture({"lib": None, "lib/one.py": "a = 1\n", "lib/two.py": "b = 2\n"})
        self.promoted(self.ask())
        self.fixture({"pack/a.py": None, "pack": "a = 1\n"})
        self.promoted(self.ask())

    def test_an_ignored_file_the_move_would_overwrite_refuses_it(self):
        for name, new, ignored in (("where a file goes", {"run.log": "new\n"}, {"run.log": "mine\n"}),
                                   ("where a folder goes", {"cache/a.py": "a = 1\n"}, {"cache": "mine\n"}),
                                   ("in a folder that becomes a file", {"pack/a.py": None, "pack": "a = 1\n"}, {"pack/run.log": "mine\n"})):
            with self.subTest(name):
                self.fixture(new, ignored)
                self.untouched(name, 2, "an ignored file stands")
                self.assertEqual(self.pushes, [])
        self.fixture({"run.log": "new\n"}, {"RUN.log": "mine\n"})
        v.git(self.wt, "config", "core.ignorecase", "true")
        self.untouched("another case of the name", 2, "an ignored file stands")
        self.lost({"lib": "changed\n"})
        (self.wt / "lib").unlink()
        self.put(self.wt, {"lib/run.log": "mine\n"})
        got = self.ask()
        self.assertEqual((got["code"], v.git(self.wt, "rev-parse", "HEAD"), (self.wt / "lib/run.log").read_text()), (4, self.head, "mine\n"), got["why"])
        self.assertIn("changes of its own: lib/run.log", got["why"])

    def test_a_replacement_that_may_bare_an_ignored_file_is_refused(self):
        for name, new in (("a rule is gone", {".gitignore": ".claude/\n*.log\n"}), ("one file is taken back", {".gitignore": ".claude/\n*.log\ncache\n!run.log\n"}),
                          ("two rules change places", {".gitignore": ".claude/\ncache\n*.log\n"}), ("a folder takes one back", {"pack/.gitignore": "!*.log\n"}),
                          ("the file is gone", {".gitignore": None}), ("a `!` behind a byte order mark", {"pack/.gitignore": "\ufeff!*.log\n"})):
            with self.subTest(name):
                self.fixture(new, {"cache": "mine\n", "run.log": "mine\n"})
                self.untouched(name, 2, "which may bare a file ignored here")
        self.assertEqual(self.pushes, [])
        at = [self.tree({"pack/.gitignore": x}) for x in ("\ufeff*.tmp\n", "x\n\ufeff*.tmp\n")]
        self.assertIn("which may bare", r._unhandled(self.wt, *at), "the mark is part of a rule on any later line")
        self.fixture({".gitignore": "# what stays here\n.claude/\n*.log\nout/\ncache", "pack/.gitignore": "x\n"}, {"cache": "mine\n", "pack/run.log": "mine\n"})
        self.promoted(self.ask())
        self.assertEqual([(self.wt / x).read_text() for x in ("cache", "pack/run.log")], ["mine\n"] * 2)

    def test_a_repository_it_has_no_road_for_is_refused_before_the_push(self):
        blob = v.git(self.wt, "rev-parse", "HEAD:lib")
        for name, words, index in (("a submodule", "holds a submodule", (("--add", "--cacheinfo", "160000,%s,sub" % self.head),)),
                                   ("a file's case", "by case alone, which this disk does not tell apart: LIB", (("--force-remove", "lib"), ("--add", "--cacheinfo", "100644,%s,LIB" % blob))),
                                   ("a folder's case", "by case alone, which this disk does not tell apart: Pack/b.py", (("--add", "--cacheinfo", "100644,%s,Pack/b.py" % blob),))):
            with self.subTest(name):
                self.fixture()
                v.git(self.wt, "config", "core.ignorecase", "false")   # the index as it is told, whatever the disk
                for how in index:
                    v.git(self.wt, "update-index", *how)
                self.tip = v.git(self.wt, "commit-tree", v.git(self.wt, "write-tree"), "-p", self.head, "-m", "work")
                v.git(self.wt, "reset", "-q", "--hard", self.head)
                v.git(self.wt, "config", "core.ignorecase", "true")
                self.untouched(name, 2, words)
                if name == "a submodule":
                    self.assertIn(words, r._unhandled(self.wt, self.tip, self.head), "one it takes out too")
        self.fixture()
        v.git(self.wt, "sparse-checkout", "set", "--no-cone", "/*", "!/lib")
        self.untouched("a sparse checkout", 2, "hides files here from git")
        self.assertEqual(self.pushes, [])

    def test_a_review_that_shows_it_worse_or_does_not_read_leaves_everything(self):
        (self.state / "empty.md").write_text("")
        (self.state / "prose.md").write_text("It all looks fine to me.\n")
        empty, prose, gone = (self.state / x for x in ("empty.md", "prose.md", "gone.md"))
        for name, words, kw in (
                ("an empty file", "review does not read", {"verdicts": empty, "found": None}), ("no block in it", "review does not read", {"verdicts": prose, "found": None}),
                ("no such file", "review does not read", {"verdicts": gone, "found": None}), ("both", "review does not read", {"verdicts": empty, "found": 0}),
                ("neither", "review does not read", {"verdicts": None, "found": None}), ("a count by hand", "review does not read", {"found": 1}),
                ("an S1", "an S1 standing", {"text": report("S1")}), ("one not settled", "an S1 standing", {"text": report("S1", word="UNVERIFIABLE")}),
                ("one it calls carried", "an S1 standing", {"text": report("S1", word="CARRIED")}), ("no severity", "an S1 standing", {"text": report("S?")}),
                ("more than before", "has 4 finding(s) at the bar, the reviewed round had 3", {"text": report("S2", "S2", "S2", "S2")})):
            with self.subTest(name):
                self.untouched(name, 2, words, **kw)
        for name, words, text in (
                ("an S1 with no evidence", "opens on", report("S1").replace("sort([b, a]) gives [b, a]", "none")), ("a word no verifier has", "none of WRONG", report("S1", word="CONFIRMED")),
                ("one not settled, of no severity", "no [S1|S2|S3] tag", report("S?", word="UNVERIFIABLE")),
                ("one with no tag", "no [S1|S2|S3] tag", report("S1", word="UNVERIFIABLE").replace("[S1] ", ""))):
            with self.subTest(name):
                self.untouched(name, 2, "does not read whole: block 1", text=text)
                self.untouched(name, 2, words, text=text)
        self.untouched("one cut short", 2, "holds 1 verdict block(s) for 5 item(s)", text=report("S2"), items=5)
        self.untouched("no word of how many", 2, "nobody said how many", text=report("S2"), items=None)
        (self.state / "pilot.md").write_text("")
        self.untouched("the reviewed round's own report is gone", 2, "reviewed round's report does not read")
        self.assertEqual(self.pushes, [])

    def test_as_many_findings_as_before_is_no_worse(self):
        self.promoted(self.ask(report("S2", "S2", "S2")))

    def test_a_finding_below_the_bar_is_none_by_the_copys_own_path_too(self):
        self.fixture(pilot=("S2",))
        self.promoted(self.ask(report("S2", "S2", path="%s-redesign.abc_1/two/docs/note.md" % self.wt)))

    def test_whatever_moved_or_stands_since_the_reservation_refuses_it(self):
        for name, words, kw in (
                ("another ruling", "no valid", {"ruled": dict(RULED, verdict="SPLIT_AND_REDO")}), ("a reply that did not read", "no valid", {"ruled": dict(RULED, valid=False)}),
                ("one that did not stand", "no replacement stands", {"rebuilt": {"stands": False, "tip": self.tip}}),
                ("one on another head", "no replacement stands", {"rebuilt": {"stands": True, "tip": self.head}}),
                ("another session's decision", "reserves no decision", {"session": "t"}), ("no reservation", "the round ref moved", {"reservation": ""})):
            with self.subTest(name):
                self.untouched(name, 2, words, **kw)
        hit = "round 1 found=5 fixed=0 left=0 check=green added=10 source=build session=s tip=- armed=A road=ask"
        for name, words, fixture, act in (
                ("an armed hit", "an armed hit", {"before": (hit,)}, None), ("a stop", "a stop or a cap", {"before": ("stop session=y source=attended outcome=held",)}, None),
                ("a changed file", "holds changes", {}, lambda: self.put(self.wt, {"shop.py": "mine\n"})),
                ("a new file", "holds changes", {}, lambda: self.put(self.wt, {"new.py": "mine\n"})),
                ("a commit here", "not at the reviewed head", {}, lambda: (self.put(self.wt, {"shop.py": "mine\n"}), self.commit(self.wt))),
                ("an ended loop", "loop ended", {}, lambda: self.br.save(self.state / "build-review.json", {"branch": MINE, "session": "s", "rounds": [], "ended": 5})),
                ("no approach on record", "not on record", {}, lambda: (self.state / "approach.json").unlink()),
                ("a merge begun", "unfinished", {}, lambda: (self.state.parent / "MERGE_HEAD").write_text(self.tip + "\n")),
                ("another host's commit", "origin's branch moved", {}, lambda: v.git(self.main, "push", "-q", "-f", "origin", "%s:%s" % (self.tip, HEADS)))):
            with self.subTest(name):
                self.fixture(**fixture)
                if act:
                    act()
                self.untouched(name, 2, words)
        self.assertEqual(self.pushes, [])

    def test_a_round_another_host_wrote_first_wins(self):
        other = []

        def beaten(send):
            other.append(self.trailer("dispatched session=far"))
            v.git(self.main, "push", "-q", "origin", "%s:%s" % (other[0], ROUNDS))
            return send()
        got = self.ask(push=beaten)
        self.assertEqual((got["code"], self.there(ROUNDS), self.there(HEADS)), (2, other[0], self.head), got["why"])
        self.assertEqual(r._off(self.wt, self.head, MINE), "", "the atomic push took neither half")

    def test_a_push_a_local_hook_refuses_is_refused(self):
        hook = self.main / ".git" / "hooks" / "pre-push"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\necho 'refusing this push: not today' >&2\nexit 1\n")
        hook.chmod(0o755)
        self.untouched("a hook", 2, "did not take the promotion (error: failed to push some refs")
        hook.unlink()
        self.promoted(self.ask())

    def test_a_push_nobody_answered_is_held_and_the_same_call_settles_it(self):
        for name, words in (("timed out after 30s", "timed out"), (CUT, "failed to push some refs"), ("fatal: the remote end hung up unexpectedly", "hung up")):
            with self.subTest(name):
                self.fixture()
                self.untouched(name, 4, words, push=lambda send: (1, name))
                self.promoted(self.ask())

    def test_a_lost_reply_settles_on_the_commit_origin_took(self):
        was = self.all_of_it()
        got = self.ask(read=True, push=lambda send: (send(), (1, "timed out after 30s"))[1])
        sent, now = self.there(HEADS), self.all_of_it()
        self.assertEqual((got["code"], got["tip"], sent != self.head), (4, None, True), got["why"])
        self.assertEqual((now[:3], v.git(self.wt, "rev-parse", HEADS), now[6]), (was[:3], self.head, None), "nothing here says it was promoted")
        self.assertEqual((self.promoted(self.ask(verdicts=None, found=None)), len(self.pushes)), (sent, 1), "no second commit, whatever is handed over")

    def test_a_move_cut_off_part_way_is_finished_never_taken_for_done(self):
        lost = dict(read=True, push=lambda send: (send(), (1, "timed out after 30s"))[1])
        shape = {"shop.py": "c = 3\n" * 5, "lib": None, "lib/one.py": "a = 1\n"}
        for name, act in (("the ref moved, the files did not", lambda new: v.git(self.wt, "update-ref", HEADS, new)),
                          ("one file moved", lambda new: self.put(self.wt, {"shop.py": shape["shop.py"]})),
                          ("the old file is gone, its folder not there yet", lambda new: (self.wt / "lib").unlink()),
                          ("the files moved, the ref did not", lambda new: r._raw(self.wt, "read-tree", "-m", "-u", self.head, new))):
            with self.subTest(name):
                self.fixture(shape)
                self.ask(**lost)
                act(self.there(HEADS))
                self.promoted(self.ask())
        self.fixture(shape)
        self.ask(**lost)
        self.put(self.wt, {"shop.py": "mine\n"})
        got = self.ask()
        self.assertEqual((got["code"], (self.wt / "shop.py").read_text()), (4, "mine\n"), "an edit of someone's own is kept, and is no success")
        self.assertIn("changes of its own: shop.py", got["why"])
        v.git(self.wt, "checkout", "-q", "--", "shop.py")
        self.fixture(shape)
        with patch.object(r, "_raw", side_effect=lambda at, *a, _raw=r._raw, **kw: (_ for _ in ()).throw(v.Refused("cut off")) if a[:2] == ("read-tree", "--reset") else _raw(at, *a, **kw)):
            got = self.ask()
        self.assertEqual((got["code"], (self.state / "build-review.json").exists()), (4, False), "the loop's record waits for the files")
        self.promoted(self.ask())

    def lost(self, *fixture, **kw):
        """A promotion origin took and never answered for: 4, and nothing here moved."""
        self.fixture(*fixture, **kw)
        self.assertEqual(self.ask(read=True, push=lambda send: (send(), (1, "timed out after 30s"))[1])["code"], 4)
        return self.there(HEADS)

    def test_an_earlier_promotion_stands_whatever_the_call_is_handed(self):
        for name, rebuilt in (("no replacement", {"stands": False}), ("another one", {"stands": True, "tip": self.head})):
            with self.subTest(name):
                new = self.lost()
                self.assertEqual(self.promoted(self.ask(rebuilt=rebuilt)), new)

    def test_what_is_staged_or_committed_while_it_settles_is_kept(self):
        self.lost()
        self.put(self.wt, {"shop.py": "staged\n"})
        v.git(self.wt, "add", "shop.py")
        self.put(self.wt, HEAD)
        self.untouched("a staged edit", 4, "changes of its own: shop.py")
        raw = r._raw
        for name, at in (("before the files move", ("read-tree", "--reset")), ("before the branch does", ("update-ref", "-m"))):
            with self.subTest(name):
                self.lost()
                mid = []

                def cut(wt, *a, **kw):
                    if a[:2] == at and not mid:
                        mid.append(self.commit(self.wt) if at[0] == "update-ref" else
                                   v.git(self.wt, "commit", "-q", "--allow-empty", "-m", "mid") or v.git(self.wt, "rev-parse", "HEAD"))
                    return raw(wt, *a, **kw)
                with patch.object(r, "_raw", side_effect=cut):
                    self.assertEqual((self.ask()["code"], v.git(self.wt, "rev-parse", "HEAD")), (4, mid[0]))
                self.untouched(name, 4, "%s was committed here meanwhile" % mid[0][:9])
        self.lost()
        v.git(self.wt, "checkout", "-q", "-b", "other")
        self.untouched("another branch", 4, "this worktree is not on the branch it left")

    def test_a_move_that_failed_never_puts_the_old_code_back_on_the_branch(self):
        raw = r._raw
        for name, at in (("the files", ("read-tree", "--reset")), ("the branch", ("update-ref", "-m"))):
            with self.subTest(name):
                new = self.lost()

                def cut(wt, *a, **kw):
                    if a[:2] == at:
                        raise v.Refused("cut off")
                    return raw(wt, *a, **kw)
                with patch.object(r, "_raw", side_effect=cut):
                    self.assertEqual(self.ask()["code"], 4)
                self.assertEqual(v.git(self.wt, "rev-parse", "HEAD"), self.head)
                if at[0] == "update-ref":   # the checkpoint at the turn's end
                    mid = self.commit(self.wt)
                    got = self.ask()
                    self.assertEqual((got["code"], v.git(self.wt, "rev-parse", mid + "^{tree}")), (4, v.git(self.wt, "rev-parse", new + "^{tree}")), got["why"])
                else:
                    self.assertEqual(self.promoted(self.ask()), new)

    def test_a_killed_gits_lock_is_named_and_the_call_after_it_is_gone_settles(self):
        self.lost()
        lock = Path(v.git(self.wt, "rev-parse", "--path-format=absolute", "--git-path", "index.lock"))
        lock.write_text("")
        for _ in range(2):
            self.untouched("a lock", 4, "a person must remove that file")
        lock.unlink()
        self.promoted(self.ask())

    def test_a_lock_that_stands_before_the_call_refuses_it_before_the_push(self):
        lock = Path(v.git(self.wt, "rev-parse", "--path-format=absolute", "--git-path", "index.lock"))
        lock.write_text("")
        self.untouched("a lock", 2, "a person must remove that file")
        self.assertEqual((self.pushes, lock.exists()), ([], True))
        lock.unlink()
        self.promoted(self.ask())

    def test_a_lock_another_git_holds_for_a_moment_is_waited_for(self):
        lock = Path(v.git(self.wt, "rev-parse", "--path-format=absolute", "--git-path", "index.lock"))
        for name, push in (("before the push", None), ("after it", lambda send: (send(), lock.write_text(""))[0])):
            with self.subTest(name):
                self.fixture()
                lock = Path(v.git(self.wt, "rev-parse", "--path-format=absolute", "--git-path", "index.lock"))
                if not push:
                    lock.write_text("")
                self.waits = (0, 7)
                with patch.object(r.time, "sleep", side_effect=lambda s: lock.unlink() if s == 7 else None):
                    self.promoted(self.ask(push=push))

    def test_what_the_git_that_held_the_lock_wrote_is_kept(self):
        lock = Path(v.git(self.wt, "rev-parse", "--path-format=absolute", "--git-path", "index.lock"))
        self.waits = (0, 7)

        def ends(s):
            if s == 7:
                self.put(self.wt, {"shop.py": "mine\n"})
                lock.unlink()
        with patch.object(r.time, "sleep", side_effect=ends):
            got = self.ask(push=lambda send: (send(), lock.write_text(""))[0])
        self.assertEqual((got["code"], (self.wt / "shop.py").read_text()), (4, "mine\n"), got["why"])
        self.assertIn("changes of its own: shop.py", got["why"])

    def test_an_earlier_push_that_lands_during_the_next_call_is_settled_not_refused(self):
        for name, at in (("before the branch is read", "origin_holds"), ("before the round is weighed", "round_findings")):
            with self.subTest(name):
                self.fixture()
                late, real = [], getattr(self.br, at)
                self.assertEqual(self.ask(push=lambda send: (late.append(send), (1, "timed out after 300s"))[1])["code"], 4)

                def landing(*a, **kw):
                    if late:
                        self.assertEqual(late.pop()()[0], 0)
                    return real(*a, **kw)
                with patch.object(self.br, at, side_effect=landing):
                    self.promoted(self.ask(report("S1") if at == "round_findings" else ""))
                self.assertEqual(len(self.pushes), 1)

    def test_an_origin_without_atomic_pushes_is_a_refusal(self):
        v.git(self.origin, "config", "receive.advertiseAtomic", "false")
        self.untouched("no atomic push", 2, "not support --atomic")

    def test_a_loop_that_ended_meanwhile_gets_no_restart_and_a_final_answer(self):
        new = self.lost()
        self.br.save(self.state / "build-review.json", {"branch": MINE, "session": "s", "rounds": [], "ended": 5})
        for _ in range(2):
            got = self.ask()
            self.assertEqual((got["promoted"], got["code"], got["tip"], r._off(self.wt, new, MINE)), (True, 3, new, ""), got["why"])
            self.assertIn("no open build loop", got["why"])

    def test_a_dead_sessions_loop_is_logged_and_this_ones_stub_is_kept(self):
        path = self.state / "build-review.json"
        self.br.save(path, {"branch": MINE, "session": "dead", "rounds": [{"found": 5}]})
        self.br.save(self.br.stub_path(path, "s"), {"branch": MINE, "session": "s", "loop_full": True, "loop_band": "lt300"})
        with patch.object(self.br, "log_died") as died:
            self.promoted(self.ask())
        d = self.br.load(path)
        self.assertEqual((died.call_count, d["loop_full"], d["loop_band"], self.br.stub_path(path, "s").exists()), (1, True, "lt300", False))


unittest.main(argv=[sys.argv[0], *sys.argv[3:]], verbosity=2)
