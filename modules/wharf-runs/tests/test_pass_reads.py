"""What a pass over every run record reads once (helm's stalls judge, 2026-12-12): landed.py's walk of main by one
`git log` answers as a tree read a commit did, and the Claude adapter's keep() answers as fresh reads do. A scratch
repo and a scratch home; nothing of this host is read."""
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

BIN = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(BIN))
sys.path.insert(0, str(BIN / "harness_adapters"))
import claude_code as cc  # noqa: E402
import landed  # noqa: E402


def by_tree(repo, tip, fork, main):
    """The walk as it was: each commit's own tree, newest first."""
    paths = landed.changed(repo, fork, tip)
    want = landed.entries(repo, tip, paths) if paths else None
    for c in landed._must(repo, "rev-list", "--first-parent", "--max-count=%d" % landed.MAX_COMMITS,
                          "%s..%s" % (fork, main), "--", *paths).split() if paths else ():
        if landed.entries(repo, c, paths) == want:
            return c
    return None


class Walk(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="pass-reads-")
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / "r"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.put({"a": "0", "b": "0", "d/x": "0"})
        self.fork = self.commit()

    def git(self, *args):
        env = dict(os.environ, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null", GIT_AUTHOR_NAME="t",
                   GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        return subprocess.run(["git", "-C", str(self.repo)] + list(args), check=True, capture_output=True, text=True, env=env).stdout.strip()

    def put(self, files):
        """Each path's text; None removes it. A path under a file's name replaces that file by a folder."""
        for rel, text in files.items():
            self.git("rm", "-rq", "--cached", "--ignore-unmatch", "--", rel)
            if text is not None:
                top = rel.split("/")[0]
                if top != rel:
                    self.git("rm", "-q", "--cached", "--ignore-unmatch", "--", top) if top in self.git("ls-files").splitlines() else None
                sha = subprocess.run(["git", "-C", str(self.repo), "hash-object", "-w", "--stdin"], input=text,
                                     capture_output=True, text=True, check=True).stdout.strip()
                self.git("update-index", "--add", "--cacheinfo", "%s,%s,%s" % ("100755" if text.endswith("!") else "100644", sha, rel))

    def commit(self, parents=None):
        tree = self.git("write-tree")
        head = parents if parents is not None else [self.head] if getattr(self, "head", None) else []
        self.head = self.git("commit-tree", tree, "-m", "c", *[x for p in head for x in ("-p", p)])
        return self.head

    def branch(self, files):
        """A one-commit branch off the fork, main's own tip and index left as they were."""
        kept, tree = self.head, self.git("write-tree")
        self.git("read-tree", self.fork)
        self.put(files)
        tip = self.commit([self.fork])
        self.git("read-tree", tree)
        self.head = kept
        return tip

    def same(self, tip, want="any"):
        got = landed.on_main_once(str(self.repo), tip, self.fork, self.head)
        self.assertEqual(got, by_tree(str(self.repo), tip, self.fork, self.head))
        if want != "any":
            self.assertEqual(got, want)

    def test_landed_then_moved_on(self):
        tip = self.branch({"a": "1", "new": "n"})
        self.same(tip, None)
        self.put({"a": "1"})
        self.commit()
        self.put({"new": "n"})
        at = self.commit()
        self.put({"a": "2"})
        self.commit()
        self.put({"b": "9"})
        self.commit()
        self.same(tip, at)

    def test_a_removal_a_mode_and_a_merge(self):
        gone, mode = self.branch({"a": None}), self.branch({"b": "0!"})
        self.put({"b": "0!"})
        side = self.commit([self.head])
        self.head = self.fork
        self.put({"b": "0"})
        self.put({"a": None})
        out = self.commit()
        self.put({"b": "0!"})
        merged = self.commit([out, side])
        self.put({"a": "back", "b": "0"})
        self.commit()
        self.same(gone, out)
        self.same(mode, merged)

    def test_a_file_that_is_a_folder_on_main(self):
        tip, gone = self.branch({"a": "1"}), self.branch({"a": None})
        self.put({"a": "1"})
        at = self.commit()
        self.put({"a/b": "x"})
        self.commit()
        self.put({"a/b": "y"})
        self.commit()
        self.same(tip, at)
        self.same(gone)

    def test_random_histories_read_alike(self):
        for seed in range(3):
            r = random.Random(seed)
            names = ["a", "b", "d/x", "n"]

            def change():
                return {n: r.choice(["0", "1", "1!", None]) for n in r.sample(names, r.randint(1, 3))}
            tips = [self.branch(change()) for _ in range(4)]
            for _ in range(8):
                self.put(change())
                self.commit()
            for t in tips:
                self.same(t)

    def test_a_log_that_does_not_read_is_unknown(self):
        tip = self.branch({"a": "1"})
        self.put({"a": "2"})
        self.commit()
        real = landed._must
        with patch.object(landed, "_must", lambda repo, *a: "\x02abc\0\n:garbled\0a\0" if a[0] == "log" else real(repo, *a)):
            with self.assertRaises(landed.Unknown):
                landed.on_main_once(str(self.repo), tip, self.fork, self.head)


class Keep(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="pass-keep-")
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.reads = {"registry": 0, "live": 0}

        def count(name, answer):
            def read(*_):
                self.reads[name] += 1
                return answer
            return read
        for p in (patch.dict(os.environ, {"HOME": str(self.home)}), patch.object(cc, "_home", lambda: str(self.home)),
                  patch.object(cc, "_registry", count("registry", {})), patch.object(cc, "_live_runs", count("live", {})),
                  patch.object(cc, "_all_runs", lambda *_: [])):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(cc.keep, 0)

    def session(self, login, slug, sid, subagent=False):
        d = self.home / login / "projects" / slug
        d.mkdir(parents=True, exist_ok=True)
        (d / (sid + ".jsonl")).write_text(json.dumps({"type": "user", "message": {"content": "hi"}}) + "\n")
        if subagent:
            (d / sid / "subagents").mkdir(parents=True)
            (d / sid / "subagents" / "agent-1.jsonl").write_text("{}\n")

    def test_one_read_for_the_pass_and_the_same_answers(self):
        self.session(".claude", "-p-a", "s1", True)
        self.session(".claude-x", "-p-b", "s2", True)
        self.session(".claude-x", "-p-b", "s3")
        sids = ["s1", "s2", "s3", "absent"]
        read = lambda: [(cc.status(s), cc.transcript(s), cc._subagent_transcripts(s)) for s in sids]   # noqa: E731
        fresh = read()
        self.assertEqual(self.reads, {"registry": 4, "live": 4})
        cc.keep(60)
        self.assertEqual(read(), fresh)
        self.assertEqual(self.reads, {"registry": 5, "live": 5})
        self.assertTrue(fresh[1][2] and fresh[1][1])
        cc.keep(0)
        self.session(".claude-x", "-p-b", "absent")
        self.assertTrue(cc.transcript("absent"), "past the pass, every read is fresh")
        cc.status("s1")
        self.assertEqual(self.reads["registry"], 6)


if __name__ == "__main__":
    unittest.main(verbosity=0)
