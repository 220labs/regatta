"""Compare the original walk, a git process per branch and file, with the batched skip set; bound the
git calls of every caller, and a real keel stamp, at 2,000 refs.

Run by docs-index.sh with its scratch root. Only fixture repositories and config are written.
"""
import contextlib
import importlib.machinery
import importlib.util
import io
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
    """The pre-fix algorithm, kept as an independent answer oracle for the fixtures. Its one change:
    --literal-pathspecs, since it read a name starting with `:` or holding `*?[` as a pattern."""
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
                hist[f] = {""} | set(git(repo, "--literal-pathspecs", "log", "--format=", "--raw", "--no-abbrev", base_ref, "--", f).split())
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

    def test_gitlink_names_the_branch_that_moved_it(self):
        sub = "docs/sub"
        self.g("update-index", "--add", "--cacheinfo", "160000," + "1" * 40 + "," + sub)
        self.g("commit", "-qm", "main gitlink")
        self.g("checkout", "-q", "-B", "claude/bump")
        self.g("update-index", "--cacheinfo", "160000," + "2" * 40 + "," + sub)
        self.g("commit", "-qm", "bump gitlink")
        self.g("checkout", "-q", "main")
        self.assertEqual(self.assert_equivalent()[sub], ["claude/bump"])

    def test_shared_tips_merged_in_main_and_an_unreadable_branch(self):
        (self.repo / REL).write_text(DOC + "\nmain version two\n")
        self.g("commit", "-qam", "main second version")
        # a branch that took main in: its base is main's tip, so what it took is no edit of its own
        self.branch("claude/took-main", {"src/own": "own\n"})
        self.g("checkout", "-q", "claude/took-main")
        self.g("merge", "-q", "--no-edit", "main")
        self.g("checkout", "-q", "main")
        self.g("branch", "claude/a-second-name", "claude/took-main")
        self.g("branch", "claude/no-commits", "main")
        self.assertEqual(self.assert_equivalent(), {"src/own": ["claude/a-second-name", "claude/took-main"]})
        # a ref whose commit is not here names nothing and hides no other branch
        (self.repo / ".git/refs/heads/claude/broken").write_text("1" * 40 + "\n")
        self.assertEqual(self.di.skip_set(self.repo), {"src/own": ["claude/a-second-name", "claude/took-main"]})
        # one whose parent, or whose tree, is not here is named and left out; the others still answer
        for name, what in (("claude/no-parent", "HEAD~1"), ("claude/no-tree", "HEAD^{tree}")):
            self.branch(name, {"src/first": name})
            self.branch(name, {"src/second": name}, base=name)
            gone = self.g("rev-parse", what.replace("HEAD", name)).strip()
            (self.repo / ".git/objects" / gone[:2] / gone[2:]).unlink()
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            self.assertEqual(self.di.skip_set(self.repo), {"src/own": ["claude/a-second-name", "claude/took-main"]})
        self.assertEqual(sorted(l.split(" left out")[0] for l in said.getvalue().splitlines() if " left out" in l),
                         ["docs-index: claude/no-parent", "docs-index: claude/no-tree"])

    def test_signed_commits_shown_in_the_log(self):
        # log.showSignature prints git's verdict on a signature above each entry
        verifier = self.temp / "gpg"
        verifier.write_text("#!/bin/sh\necho 'not a signature' >&2\nexit 1\n")
        verifier.chmod(0o755)
        self.g("config", "gpg.program", str(verifier))
        (self.repo / REL).write_text(DOC + "\nmain version two\n")
        self.g("commit", "-qam", "main second version")
        head, body = self.g("cat-file", "commit", "HEAD").split("\n\n", 1)
        signed = head + "\ngpgsig -----BEGIN PGP SIGNATURE-----\n \n x\n -----END PGP SIGNATURE-----\n\n" + body
        self.g("reset", "-q", "--hard", self.g("hash-object", "-t", "commit", "-w", "--stdin", input=signed).strip())
        self.g("config", "log.showSignature", "true")
        self.assertIn("not a signature", self.g("log", "--format=", "--raw", "-1"))
        self.branch("claude/rebase-merged", {REL: DOC + "\nmain version two\n"})
        self.assertEqual(self.di.skip_set(self.repo), {})

    def test_a_name_that_is_not_utf8_is_printed_as_git_gave_it(self):
        blob = self.g("hash-object", "-w", "--stdin", input="x\n").strip()
        self.g("checkout", "-q", "-B", "claude/odd-name")
        r = subprocess.run(["git", "-C", str(self.repo), "update-index", "--add", "--cacheinfo",
                            b"100644," + blob.encode() + b",src/caf\xe9"], capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.g("commit", "-qm", "a name no UTF-8 reader takes")
        self.g("symbolic-ref", "HEAD", "refs/heads/main")
        r = subprocess.run([sys.executable, str(ROOT / "modules/atlas/bin/docs-index"), "skips", "--repo",
                            str(self.repo)], env=dict(os.environ, PYTHONUTF8="1"), capture_output=True)
        self.assertEqual((r.returncode, r.stdout), (0, b"src/caf\xe9\tclaude/odd-name\n"), r.stderr)

    def test_main_with_merges(self):
        # main took a side branch and kept its own copy of the record: the side's copy was never main's
        side = self.branch("side", {REL: DOC + "\nside copy\n", "src/side": "side\n"})
        self.branch("claude/merged-copy", {"src/side": "side\n"})
        self.branch("claude/side-copy", {REL: DOC + "\nside copy\n"})
        self.branch("claude/edit", {REL: DOC + "\nbranch edit\n"})
        self.g("merge", "-q", "--no-ff", "--no-commit", side)
        self.g("checkout", "-q", self.initial, "--", REL)
        self.g("commit", "-qm", "merge the side, keep main's record")
        self.branch("claude/after-the-merge", {"src/later": "later\n"}, base="main")
        self.assertEqual(self.assert_equivalent(), {REL: ["claude/edit", "claude/side-copy"],
                                                    "src/later": ["claude/after-the-merge"]})

    def test_no_main_and_no_branches(self):
        self.assertEqual(self.di.skip_set(self.repo), {})
        self.branch("claude/edit", {REL: DOC + "\nbranch edit\n"})
        self.g("checkout", "-q", "--detach")
        self.g("branch", "-q", "-m", "main", "trunk")
        self.assertEqual(self.di.skip_set(self.repo), {})

    def said(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.di.main([*argv, "--repo", str(self.repo)])
        return out.getvalue()

    def test_due_move_and_skips_answer_as_the_original_walk(self):
        charted, free = "docs/charted-2026-12-14.md", "docs/free-2026-12-13.md"
        for f in (charted, "docs/charted.md", free, "src/tool"):
            (self.repo / f).parent.mkdir(exist_ok=True)
            (self.repo / f).write_text("# Text\n\nmain\n")
        with (self.repo / "docs/README.md").open("a") as fh:
            fh.write("| charted | [charted.md](charted.md) | [charted-2026-12-14.md](charted-2026-12-14.md) | |\n"
                     "| free | — | [free-2026-12-13.md](free-2026-12-13.md) | `src/tool` |\n")
        self.g("add", "-A")
        self.g("commit", "-qm", "the map's other topics")
        base = self.g("rev-parse", "HEAD").strip()
        self.branch("claude/record", {REL: DOC + "\nbranch edit\n"}, base)
        self.branch("claude/chart", {"docs/charted.md": "# Text\n\nbranch\n"}, base)
        self.branch("claude/unrelated", {"src/tool": "branch\n"}, base)
        self.branch("claude/rebase-merged", {free: "# Text\n\nlaunched\n"}, base)
        (self.repo / free).write_text("# Text\n\nlaunched\n")
        self.g("commit", "-qam", "the rebase-merged change")

        def answers():
            got = [self.said("skips"), self.said("due", "--since", "7 days ago"),
                   self.said("move", REL, charted, free)]
            self.g("reset", "-q", "--hard")
            self.g("clean", "-qfd")
            return got

        skips, due, move = got = answers()
        with patch.object(self.di, "skip_set", lambda repo, paths=None: legacy_skip_set(self.di, repo)):
            self.assertEqual(got, answers())
        self.assertEqual(skips, f"docs/charted.md\tclaude/chart\n{REL}\tclaude/record\nsrc/tool\tclaude/unrelated\n")
        self.assertIn("pick: free\nskip: ", due)
        self.assertEqual(sorted(due.splitlines()[-1][len("skip: "):].split(", ")), ["charted", "choice"])
        self.assertIn(f"moved {free} → docs/record/", move)
        self.assertIn(f"moved {charted} → docs/record/", move)
        self.assertIn("refused choice-2026-12-15.md: skipped — claude/record edits it", move)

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
            # stop there: a caller that asks git per branch would be here for minutes
            self.assertLessEqual(len(calls), 12, "git calls grow with the branches")
            return original(repo, *args, **kwargs)

        def bounded(ask):
            calls.clear()
            with patch.object(self.di, "git", counted):
                return ask()

        both = ["claude/many/0000", "claude/many/0001"]
        self.assertEqual(bounded(lambda: self.di.skip_set(self.repo, paths=(REL,))), {REL: both})
        whole = bounded(lambda: self.said("skips")).splitlines()
        self.assertEqual(len(whole), 2001)
        self.assertEqual(whole[0], f"{REL}\t{', '.join(both)}")
        self.assertIn("src/noise-1999\tclaude/many/1999", whole)
        self.assertIn("pick: none\nskip: choice\n", bounded(lambda: self.said("due", "--since", "7 days ago")))
        self.assertIn(f"skipped — {', '.join(both)} edits it", bounded(lambda: self.said("move", REL)))
        # one merge on main, as a merge button leaves, and the bound stands
        straight = self.g("rev-parse", "main").strip()
        self.g("merge", "-q", "--no-ff", "-m", "a side branch lands", self.branch("side", {"src/side": "side\n"}))
        self.assertEqual(bounded(lambda: self.di.skip_set(self.repo, paths=(REL,))), {REL: both})
        self.assertEqual(bounded(lambda: self.said("skips")).splitlines(), whole)
        self.g("reset", "-q", "--hard", straight)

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
        print(f"  stamp with 2,000 refs: {elapsed:.2f}s, {len(git_calls)} git calls")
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
