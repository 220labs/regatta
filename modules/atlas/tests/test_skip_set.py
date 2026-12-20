"""Compare the original skip walk with scoped reads; bound a real keel stamp at 2,000 refs.

Run by docs-index.sh with its scratch root. Only fixture repositories and config are written.
"""
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch


TEMP = Path(sys.argv[1]).resolve()
sys.argv = [sys.argv[0]] + sys.argv[2:]
ROOT = Path(__file__).resolve().parents[3]
REL = "docs/choice-2026-12-15.md"
DOC = """# A choice

Status: proposed — 0 of 1 decision answered · action plan: 0 of 0 steps done

- **D1 — Pick a route.**
  - A — First
  - B — Second
  Reversible: yes
  ➤ Recommended: A
  ➤ Answer:
"""


def load(path):
    spec = importlib.util.spec_from_loader("skip_docs_index", importlib.machinery.SourceFileLoader("skip_docs_index", str(path)))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def legacy_skip_set(di, repo):
    """The pre-fix algorithm, kept as an independent answer oracle for the fixtures."""
    git = di.git
    base_ref = "origin/main" if git(repo, "rev-parse", "-q", "--verify", "origin/main").strip() else "main"
    refs = git(repo, "for-each-ref", "--format=%(refname)", "refs/heads/claude/", "refs/remotes/origin/claude/").split()
    own = git(repo, "symbolic-ref", "-q", "--short", "HEAD").strip()
    names = {}
    for ref in refs:
        short = re.sub(r"^refs/(heads|remotes/origin)/", "", ref)
        if short != own and not short.endswith("-raw"):
            names.setdefault(short, ref)
    hist, out = {}, {}
    for short, ref in sorted(names.items()):
        base = git(repo, "merge-base", base_ref, ref).strip()
        if not base:
            continue
        for f in git(repo, "-c", "core.quotePath=false", "diff", "--name-only", base, ref).splitlines():
            if f not in hist:
                hist[f] = {""} | set(git(repo, "log", "--format=", "--raw", "--no-abbrev", base_ref, "--", f).split())
            if git(repo, "rev-parse", "-q", "--verify", f"{ref}:{f}").strip() not in hist[f]:
                out.setdefault(f, []).append(short)
    return out


class SkipSet(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=TEMP)
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        # No caller identity, config, hooks or Git discovery enters the fixtures.
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "REGATTA_", "MEMO_", "ATLAS_"))}
        env.update(HOME=str(self.temp / "user"), REGATTA_CONFIG=str(self.temp / "config"),
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TEMPLATE_DIR=str(self.temp / "template"),
                   GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t",
                   GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="gc.auto", GIT_CONFIG_VALUE_0="0",
                   GIT_CONFIG_KEY_1="maintenance.auto", GIT_CONFIG_VALUE_1="false")
        p = patch.dict(os.environ, env, clear=True)
        p.start()
        self.addCleanup(p.stop)
        (self.temp / "user").mkdir()
        (self.temp / "template").mkdir()
        (self.temp / "config/regatta").mkdir(parents=True)
        (self.temp / "config/home").write_text(str(ROOT) + "\n")
        (self.temp / "config/regatta/owner").write_text("t\n")
        self.repo = self.temp / "repo"
        self.g("init", "-q", "-b", "main", str(self.repo), outside=True)
        (self.repo / "docs").mkdir()
        (self.repo / REL).write_text(DOC)
        (self.repo / "docs/source.md").write_text("source for a rename\n")
        (self.repo / "docs/README.md").write_text(
            "# Map\n\nmode: dry\n\n| Topic | Chart | Records | Code |\n| --- | --- | --- | --- |\n"
            "| choice | — | [choice-2026-12-15.md](choice-2026-12-15.md) | |\n")
        self.g("add", ".")
        self.g("commit", "-qm", "initial")
        self.initial = self.g("rev-parse", "HEAD").strip()
        self.di = load(ROOT / "modules/atlas/bin/docs-index")

    def g(self, *args, input=None, outside=False):
        r = subprocess.run(["git", *([] if outside else ["-C", str(self.repo)]), *args],
                           input=input, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def branch(self, name, files, base=None):
        self.g("checkout", "-q", "-B", name, base or self.initial)
        for rel, text in files.items():
            p = self.repo / rel
            if text is None:
                p.unlink()
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text)
        self.g("add", "-A")
        self.g("commit", "-qm", name)
        tip = self.g("rev-parse", "HEAD").strip()
        self.g("checkout", "-q", "main")
        return tip

    def assert_equivalent(self):
        expected = legacy_skip_set(self.di, self.repo)
        self.assertEqual(self.di.skip_set(self.repo), expected)
        paths = set(expected) | {REL, "docs/absent.md", "docs/source.md"}
        for f in sorted(paths):
            with self.subTest(path=f):
                self.assertEqual(self.di.skip_set(self.repo, paths=(f,)), {f: expected[f]} if f in expected else {})
        self.assertEqual(self.di.skip_set(self.repo, paths=paths), expected)
        self.assertEqual(self.di.skip_set(self.repo, paths=()), {})
        return expected

    def test_original_answers_local_remote_own_raw_renames_and_history(self):
        (self.repo / REL).write_text(DOC + "\nmain version two\n")
        self.g("commit", "-qam", "main second version")
        second = self.g("rev-parse", "HEAD").strip()
        self.g("update-ref", "refs/remotes/origin/main", second)
        self.branch("claude/edit", {REL: DOC + "\nbranch edit\n", "src/noise": "code\n"})
        remote = self.branch("remote-seed", {REL: DOC + "\nremote edit\n"})
        self.g("update-ref", "refs/remotes/origin/claude/remote", remote)
        self.branch("claude/duplicate", {"src/only": "local wins\n"})
        self.g("update-ref", "refs/remotes/origin/claude/duplicate", remote)
        self.branch("claude/old-main", {REL: DOC}, base=second)
        self.branch("claude/rebase-merged", {REL: DOC + "\nmain version two\n"})
        self.branch("claude/deletion", {REL: None})
        self.branch("claude/rename", {"docs/source.md": None, "docs/renamed-2026-12-15.md": "source for a rename\n"})
        self.branch("claude/rename-away", {REL: None, "docs/away.md": DOC})
        self.branch("claude/backup-raw", {REL: DOC + "\nraw backup\n"})
        self.branch("claude/own", {REL: DOC + "\nown edit\n"})
        self.g("update-ref", "refs/remotes/origin/claude/own", remote)
        tree = self.g("rev-parse", remote + "^{tree}").strip()
        orphan = self.g("commit-tree", tree, input="unrelated root\n").strip()
        self.g("update-ref", "refs/heads/claude/unrelated", orphan)
        self.g("checkout", "-q", "claude/own")
        expected = self.assert_equivalent()
        self.assertEqual(expected[REL], ["claude/edit", "claude/remote"])
        self.assertEqual(expected["docs/renamed-2026-12-15.md"], ["claude/rename"])
        # Without origin/main the same readers fall back to local main; detached HEAD has no own ref.
        self.g("update-ref", "-d", "refs/remotes/origin/main")
        self.g("checkout", "-q", "--detach")
        self.assertIn("claude/own", self.assert_equivalent()[REL])

    def test_literal_paths(self):
        paths = ("docs/a space.md", "docs/[literal].md", ":literal.md")
        for f in paths:
            self.branch("claude/literal-" + str(len(f)), {f: "new content\n"})
        for f in paths:
            (self.repo / f).write_text("new content\n")
        self.g("add", "-A")
        self.g("commit", "-qm", "main holds these copies too")
        self.assert_equivalent()
        # a copy main never held is a hold under a special but legal name, scoped as in full
        self.branch("claude/space-edit", {"docs/a space.md": "branch only\n", "docs/[literal].md": "branch only\n"})
        expected = self.assert_equivalent()
        for f in ("docs/a space.md", "docs/[literal].md"):
            self.assertEqual(self.di.skip_set(self.repo, paths=(f,)), {f: ["claude/space-edit"]})
            self.assertEqual(expected[f], ["claude/space-edit"])

    def test_gitlink_is_not_a_scoped_holder(self):
        # the contract names regular files: a gitlink answers as not held when scoped,
        # while the full walk still names the branch that moved it
        sub = "docs/sub"
        self.g("update-index", "--add", "--cacheinfo", "160000," + "1" * 40 + "," + sub)
        self.g("commit", "-qm", "main gitlink")
        self.g("checkout", "-q", "-B", "claude/bump")
        self.g("update-index", "--cacheinfo", "160000," + "2" * 40 + "," + sub)
        self.g("commit", "-qm", "bump gitlink")
        self.g("checkout", "-q", "main")
        self.assertEqual(self.di.skip_set(self.repo).get(sub), ["claude/bump"])
        self.assertEqual(self.di.skip_set(self.repo, paths=(sub,)), {})

    def test_stamp_with_two_thousand_distinct_refs(self):
        # Every tip differs and adds an unrelated file. Only two also edit the asked doc.
        # fast-import builds this graph in one process, not 2,000 checkout/commit pairs.
        stream = []
        for i in range(2000):
            stream.append(f"commit refs/heads/claude/many/{i:04d}\ncommitter t <t@t> 1797292800 +0000\n"
                          f"data 5\nnoise\nfrom {self.initial}\nM 100644 inline src/noise-{i}\ndata 5\nnoise\n")
            if i < 2:
                body = DOC + f"\nbranch {i}\n"
                stream.append(f"M 100644 inline {REL}\ndata {len(body.encode())}\n{body}\n")
            stream.append("\n")
        self.g("fast-import", "--quiet", input="".join(stream))
        trace = self.temp / "git.trace"
        calls = []
        original = self.di.git

        def counted(repo, *args, **kwargs):
            calls.append(args)
            return original(repo, *args, **kwargs)

        with patch.object(self.di, "git", counted):
            self.assertEqual(self.di.skip_set(self.repo, paths=(REL,)),
                             {REL: ["claude/many/0000", "claude/many/0001"]})
        self.assertLessEqual(len(calls), 9, calls)
        self.assertEqual(sum("cat-file" in call for call in calls), 1)
        for call in calls:
            if "log" in call or "diff" in call:
                self.assertEqual(call[call.index("--") + 1:], (REL,))

        if not (ROOT / "modules/keel/bin/keel").is_file():
            print("  skip keel stamp: optional peer absent (scoped skip-set bounds checked)")
            return
        started = time.monotonic()
        r = subprocess.run([sys.executable, str(ROOT / "modules/keel/bin/keel"), "status", "--stamp", REL],
                           cwd=self.repo, env=dict(os.environ, GIT_TRACE=str(trace)),
                           capture_output=True, text=True, timeout=60)
        elapsed = time.monotonic() - started
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("skipped " + REL, r.stdout)
        self.assertIn("claude/many/0000", r.stdout)
        git_calls = [l for l in trace.read_text().splitlines() if "trace: built-in: git " in l]
        self.assertLessEqual(len(git_calls), 50, trace.read_text())
        print(f"  stamp with 2,000 refs: {elapsed:.2f}s, {len(git_calls)} git calls; skip_set: {len(calls)}")
        self.assertNotIn("> **Record.**", (self.repo / REL).read_text())
        # No competing edit: the same command really writes the banner, and stays bounded.
        self.g("update-ref", "-d", "refs/heads/claude/many/0000")
        self.g("update-ref", "-d", "refs/heads/claude/many/0001")
        r = subprocess.run([sys.executable, str(ROOT / "modules/keel/bin/keel"), "status", "--stamp", REL],
                           cwd=self.repo, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("stamped " + REL, r.stdout)
        self.assertIn("review: opened", (self.repo / REL).read_text())


if __name__ == "__main__":
    unittest.main()
