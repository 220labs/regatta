"""Workflow records discovery; run by keel.sh with its scratch config and root."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest import mock
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader

B, T = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(B.parent / "lib"))
import find_core  # noqa: E402
sys.path.insert(0, str(Path(find_core.hooks()).parent / "tests"))
import own_config  # noqa: E402
own_config.own(T, "keel.sh")
loader = SourceFileLoader("records_keel", str(B / "keel"))
k = module_from_spec(spec_from_loader(loader.name, loader))
loader.exec_module(k)
MEMO = """# A route

- **D1 — Which route?**
  - A — First
  - B — Second

  ➤ Recommended: A

  ➤ Answer:
"""


class RecordsTests(unittest.TestCase):
    def setUp(self):
        self.root = T / self._testMethodName
        self.repo = self.root / "group" / "demo"
        self.repo.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)

    def tearDown(self):
        shutil.rmtree(self.root)

    def write(self, rel, text=MEMO, repo=None):
        p = (repo or self.repo) / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def workflow(self, records, repo=None):
        self.write(".claude/workflow.json", json.dumps({"records": records}), repo)

    def rows(self):
        return {str(p.relative_to(self.root)): label for p, label in k.memo_files(self.root)}

    def test_list_and_open_include_record_memos(self):
        self.workflow(["docs/", "ventures/", "ventures/x/"])
        for rel in ("docs/first.md", "ventures/direct.md", "ventures/x/second.md", "ventures/x/docs/third.md"):
            self.write(rel)
        self.write("ventures/other/deep/ignored.md")
        self.write("ventures/x/not-markdown.txt")
        want = {"docs/first.md", "ventures/direct.md", "ventures/x/second.md", "ventures/x/docs/third.md"}
        for verb in ("list", "open"):
            result = subprocess.run([sys.executable, str(B / "keel"), verb, "--root", str(self.root), "--json"],
                                    capture_output=True, text=True, timeout=30, check=True)
            rows = json.loads(result.stdout)
            self.assertEqual({str(Path(r["path"]).relative_to(self.repo)) for r in rows}, want)
            self.assertEqual(len(rows), len(want))
            self.assertEqual({r["repo"] for r in rows}, {"group/demo"})

    def test_absent_or_malformed_records_preserve_legacy_paths(self):
        for rel in ("docs/first.md", "docs/record/old.md", "root.md", "ventures/x/second.md"):
            self.write(rel)
        want = {"group/demo/docs/first.md", "group/demo/docs/record/old.md", "group/demo/root.md"}
        self.assertEqual(set(self.rows()), want)
        for config in ({}, {"records": "ventures/"}, {"records": None}, [], None):
            self.write(".claude/workflow.json", json.dumps(config))
            self.assertEqual(set(self.rows()), want)
        for text in ("{", '[' * 2000, json.dumps({"records": ["\u0000"]})):
            self.write(".claude/workflow.json", text)
            self.assertEqual(set(self.rows()), want)

    def test_invalid_entries_and_external_links_are_ignored(self):
        self.write("ventures/x/second.md")
        self.write("loose.md")
        outside = self.root / "outside"
        self.write("hidden.md", repo=outside)
        (self.repo / "linked").symlink_to(outside, target_is_directory=True)
        (self.repo / "ventures/escape").symlink_to(outside, target_is_directory=True)
        self.workflow([None, 7, {}, "", "missing/", "loose.md", "../outside/", str(outside), "linked/", "ventures/"])
        self.assertEqual(set(self.rows()), {"group/demo/loose.md", "group/demo/ventures/x/second.md"})

    def test_archive_stays_closed_in_open(self):
        self.workflow(["docs/"])
        self.write("docs/first.md")
        self.write("docs/record/old.md")
        self.assertEqual(len(k.list_memos(self.root, limit=0)), 2)
        self.assertEqual([Path(r["path"]).name for r in k.open_memos(self.root)], ["first.md"])
        self.write("docs/record/2025/older.md")
        self.workflow(["docs/record/"])
        self.assertEqual(len(k.list_memos(self.root, limit=0)), 3)
        self.assertEqual([Path(r["path"]).name for r in k.open_memos(self.root)], ["first.md"])

    def test_worktrees_keep_only_newest_unlanded_copy(self):
        self.workflow(["ventures/"])
        self.write("ventures/x/landed.md")
        for name, stamp in (("a-old", 1), ("newer", 3), ("older", 2)):
            wt = self.repo / ".claude/worktrees" / name
            self.workflow(["ventures/"], repo=wt)
            self.write("ventures/x/landed.md", repo=wt)
            p = self.write("ventures/x/unlanded.md", repo=wt)
            os.utime(p, (stamp, stamp))
        (self.repo / ".claude/worktrees/newer/.claude/workflow.json").unlink()
        self.assertEqual(self.rows(), {
            "group/demo/ventures/x/landed.md": "group/demo",
            "group/demo/.claude/worktrees/newer/ventures/x/unlanded.md": "group/demo@newer",
        })

    def test_configured_directory_without_git_is_a_legacy_root(self):
        (self.repo / ".git").rename(self.root / "saved-git")
        self.workflow(["ventures/"])
        self.write("ventures/x/second.md")
        self.assertEqual(self.rows(), {"group/demo/ventures/x/second.md": "group/demo"})

    def test_records_only_on_a_worktree(self):
        self.workflow(["ventures/"])
        wt = self.repo / ".claude/worktrees/topic"
        self.write("ventures/x/second.md", repo=wt)
        expected = {"group/demo/.claude/worktrees/topic/ventures/x/second.md": "group/demo@topic"}
        self.assertEqual(self.rows(), expected)
        self.workflow(["notes/"], repo=wt)
        self.write("notes/third.md", repo=wt)
        self.assertEqual(self.rows(), {"group/demo/.claude/worktrees/topic/notes/third.md": "group/demo@topic"})

    def test_unreadable_worktree_configuration_keeps_other_memos(self):
        self.write("docs/first.md")
        wt = self.repo / ".claude/worktrees/blocked"
        self.write("docs/third.md", repo=wt)
        denied = self.write(".claude/workflow.json", "{}", repo=wt)
        other = self.root / "group/other"
        self.write("docs/second.md", repo=other)
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        exists, read_text = Path.exists, Path.read_text

        def checked_exists(path):
            if path == denied:
                raise PermissionError("unsearchable worktree config directory")
            return exists(path)

        def checked_read(path, *args, **kwargs):
            if path == denied:
                raise PermissionError("unsearchable worktree config directory")
            return read_text(path, *args, **kwargs)

        expected = {"group/demo/docs/first.md": "group/demo", "group/other/docs/second.md": "group/other",
                    "group/demo/.claude/worktrees/blocked/docs/third.md": "group/demo@blocked"}
        for records in (False, True):
            with self.subTest(records=records):
                if records:
                    self.workflow(["ventures/"])
                    self.write("ventures/x/fourth.md")
                    expected["group/demo/ventures/x/fourth.md"] = "group/demo"
                with mock.patch.object(Path, "exists", checked_exists), mock.patch.object(Path, "read_text", checked_read):
                    self.assertEqual(self.rows(), expected)

    def test_unreadable_record_counterpart_keeps_list_and_open(self):
        self.workflow(["ventures/"])
        first = self.write("docs/first.md")
        wt = self.repo / ".claude/worktrees/topic"
        self.write("ventures/x/second.md", repo=wt)
        third = self.write("ventures/x/third.md", repo=wt)
        other = self.root / "group/other"
        fourth = self.write("docs/fourth.md", repo=other)
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        denied = self.repo / "ventures/x/second.md"
        exists = Path.exists
        expected = {str(first): "group/demo", str(third): "group/demo@topic", str(fourth): "group/other"}
        for error in (PermissionError, OSError, RuntimeError):
            for verb in ("list", "open"):
                with self.subTest(error=error.__name__, command=verb):
                    lookups = []

                    def checked_exists(path):
                        if path == denied:
                            lookups.append(path)
                            raise error("unreadable primary record counterpart")
                        return exists(path)

                    output = io.StringIO()
                    with mock.patch.object(Path, "exists", checked_exists), contextlib.redirect_stdout(output):
                        self.assertEqual(k.main([verb, "--root", str(self.root), "--json"]), 0)
                    rows = json.loads(output.getvalue())
                    self.assertTrue(lookups)
                    self.assertEqual({row["path"]: row["repo"] for row in rows}, expected)
                    self.assertEqual(len(rows), len(expected))

    def test_archive_basename_keeps_distinct_worktree_memos(self):
        self.workflow(["docs/", "docs/proposals/", "docs/embark/"])
        self.write("docs/record/plan.md")
        wt = self.repo / ".claude/worktrees/topic"
        for rel in ("docs/plan.md", "docs/proposals/plan.md", "docs/embark/plan.md"):
            self.write(rel, repo=wt)
        self.assertEqual(self.rows(), {
            "group/demo/docs/record/plan.md": "group/demo",
            "group/demo/.claude/worktrees/topic/docs/proposals/plan.md": "group/demo@topic",
            "group/demo/.claude/worktrees/topic/docs/embark/plan.md": "group/demo@topic",
        })
        self.assertEqual({Path(r["path"]).relative_to(wt).as_posix() for r in k.open_memos(self.root)},
                         {"docs/proposals/plan.md", "docs/embark/plan.md"})

    def commit(self, repo, message):
        for args in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t", "commit", "-qm", message]):
            subprocess.run(["git", "-C", str(repo)] + args, check=True)

    def test_record_archived_on_main_stays_closed_in_an_older_worktree(self):
        self.workflow(["ventures/"])
        (self.repo / "docs/record").mkdir(parents=True)
        for rel, name in (("ventures/x/plan.md", "plan.md"), ("ventures/route.md", "route.md")):
            self.write(rel)
            self.commit(self.repo, "ask")
            subprocess.run(["git", "-C", str(self.repo), "mv", rel, "docs/record/" + name], check=True)
        self.commit(self.repo, "archive")
        wt = self.repo / ".claude/worktrees/topic"
        self.write("ventures/x/plan.md", repo=wt)
        self.write("ventures/route.md", repo=wt)
        self.write("ventures/y/plan.md", repo=wt)
        self.assertEqual(self.rows(), {
            "group/demo/docs/record/plan.md": "group/demo",
            "group/demo/docs/record/route.md": "group/demo",
            "group/demo/.claude/worktrees/topic/ventures/y/plan.md": "group/demo@topic",
        })

    def test_record_archived_before_a_merge_landing_stays_closed(self):
        def git(*args):
            subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t"] + list(args),
                           check=True, capture_output=True)

        self.workflow(["ventures/"])
        self.commit(self.repo, "start")
        git("branch", "trunk")
        self.write("ventures/x/plan.md")
        self.commit(self.repo, "ask")
        (self.repo / "docs/record").mkdir(parents=True)
        git("mv", "ventures/x/plan.md", "docs/record/plan.md")
        self.commit(self.repo, "archive")
        git("branch", "topic")
        git("checkout", "-q", "trunk")
        git("merge", "-q", "--no-ff", "--no-edit", "topic")
        self.write("ventures/x/plan.md", repo=self.repo / ".claude/worktrees/stacked")
        self.assertEqual(self.rows(), {"group/demo/docs/record/plan.md": "group/demo"})

    def test_linked_memo_lists_once(self):
        self.write("docs/first.md")
        self.write("ventures/x/second.md")
        (self.repo / "ventures/current").symlink_to("x", target_is_directory=True)
        (self.repo / "ventures/docs").symlink_to("../docs", target_is_directory=True)
        self.workflow(["ventures/"])
        self.assertEqual(self.rows(), {"group/demo/docs/first.md": "group/demo",
                                       "group/demo/ventures/x/second.md": "group/demo"})
        (self.repo / "docs/second.md").symlink_to("../ventures/x/second.md")
        self.assertEqual(self.rows(), {"group/demo/docs/first.md": "group/demo",
                                       "group/demo/docs/second.md": "group/demo"})

    def test_memo_stays_listed_when_the_link_to_it_is_not_shown(self):
        self.workflow(["ventures/"])
        older, newer = (self.repo / ".claude/worktrees" / name for name in ("a", "b"))
        self.write("ventures/x.md", repo=older)
        os.utime(older / "ventures/x.md", (1, 1))
        (older / "docs").mkdir()
        (older / "docs/x.md").symlink_to("../ventures/x.md")
        self.write("docs/x.md", repo=newer)
        self.assertEqual(self.rows(), {"group/demo/.claude/worktrees/b/docs/x.md": "group/demo@b",
                                       "group/demo/.claude/worktrees/a/ventures/x.md": "group/demo@a"})

    def test_open_judges_the_archive_inside_each_repo(self):
        repo = self.root / "group/docs/record"
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        worktree = repo / ".claude/worktrees/topic@2"
        self.write("docs/first.md", repo=repo)
        self.write("docs/second.md", repo=worktree)
        for top in (repo, worktree):
            self.write("docs/record/2026/%s.md" % top.name, repo=top)
        self.workflow(["docs/record/"], repo=repo)
        self.assertIn("group/docs/record/docs/record/2026/record.md", self.rows())
        self.assertEqual({(row["repo"], Path(row["path"]).name) for row in k.open_memos(self.root)},
                         {("group/docs/record", "first.md"), ("group/docs/record@topic@2", "second.md")})

    def test_child_root_without_git_keeps_its_label(self):
        (self.repo / ".git").rename(self.root / "saved-git")
        self.write("docs/a.md")
        self.workflow(["demo/"], repo=self.root / "group")
        self.assertEqual(self.rows(), {"group/demo/docs/a.md": "group/demo"})

    def test_child_root_without_git_keeps_its_own_records_label(self):
        (self.repo / ".git").rename(self.root / "saved-git")
        self.write("ventures/a.md")
        self.workflow(["demo/"], repo=self.root / "group")
        self.workflow(["ventures/"])
        self.assertEqual(self.rows(), {"group/demo/ventures/a.md": "group/demo"})

    def test_nested_repo_keeps_its_own_label(self):
        inner = self.repo / "ventures/inner"
        self.write("plan.md", repo=inner)
        self.write("ventures/x/second.md")
        subprocess.run(["git", "init", "-q", str(inner)], check=True)
        self.workflow(["ventures/", "ventures/inner/"])
        outer = {"group/demo/ventures/x/second.md": "group/demo"}
        self.assertEqual(self.rows(), outer)
        (self.repo / ".git").rename(self.root / "saved-git")
        self.assertEqual(self.rows(), dict(outer, **{"group/demo/ventures/inner/plan.md": "group/demo/ventures/inner"}))

    def test_moved_record_lists_once_outside_docs(self):
        other = self.root / "group/other"
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        for repo, message in ((self.repo, "ask"), (other, "move\n\nRecords-moved-from: demo")):
            self.workflow(["ventures/"], repo=repo)
            self.write("ventures/x/second.md", repo=repo)
            self.commit(repo, message)
        with mock.patch.dict(os.environ, {"ATLAS_RECORDS": "", "ATLAS_LAYER": ""}):
            self.assertEqual(self.rows(), {"group/demo/ventures/x/second.md": "group/demo"})

    def test_docs_entry_adds_nothing_to_the_legacy_homes(self):
        wt = self.repo / ".claude/worktrees/topic"
        for repo in (self.repo, wt):
            for rel in ("docs/%s.md", "docs/record/%s.md", "docs/embark/%s.md", "docs/blueprints/%s.md", "docs/handoff/%s.md"):
                self.write(rel % ("main" if repo == self.repo else "branch"), repo=repo)
        self.write("docs/embark/main.md", repo=wt)
        before = self.rows()
        self.assertEqual(len(before), 6)
        self.write("node_modules/x.md")
        for entry in ("docs/", "docs", "./docs/", "./"):
            self.workflow([entry])
            self.assertEqual(self.rows(), before)

    def test_configured_claude_records_keep_all_repo_memos(self):
        self.workflow([".claude/records/"])
        paths = {".claude/records/first.md", ".claude/records/second.md", ".claude/records/x/third.md"}
        for rel in paths:
            self.write(rel)
        self.assertEqual(self.rows(), {"group/demo/" + rel: "group/demo" for rel in paths})
        for reader in (k.list_memos, k.open_memos):
            rows = reader(self.root)
            self.assertEqual(len(rows), len(paths))
            self.assertEqual({r["repo"] for r in rows}, {"group/demo"})

    def test_only_checkout_worktrees_deduplicate_configured_records(self):
        self.workflow([".claude/records/", "notes/.claude/worktrees/"])
        self.write(".claude/records/landed.md")
        self.write("notes/.claude/worktrees/x/route.md")
        for name, stamp in (("older", 1), ("newer", 2)):
            wt = self.repo / ".claude/worktrees" / name
            self.write(".claude/records/landed.md", repo=wt)
            p = self.write(".claude/records/unlanded.md", repo=wt)
            os.utime(p, (stamp, stamp))
        self.assertEqual(self.rows(), {
            "group/demo/.claude/records/landed.md": "group/demo",
            "group/demo/notes/.claude/worktrees/x/route.md": "group/demo",
            "group/demo/.claude/worktrees/newer/.claude/records/unlanded.md": "group/demo@newer",
        })

    def test_worktree_walk_skips_checkout_names_before_repo_label(self):
        unchanged = [f"docs/doc-{i:03d}.md" for i in range(100)]
        for rel in unchanged:
            self.write(rel)
        self.write("docs/record/moved.md")
        for i in range(20):
            wt = self.repo / ".claude/worktrees" / f"wt-{i:02d}"
            for rel in unchanged:
                self.write(rel, repo=wt)
            self.write("docs/moved.md", repo=wt)
        self.write("docs/new.md", repo=self.repo / ".claude/worktrees/wt-07")
        want = {f"group/demo/{rel}": "group/demo" for rel in unchanged}
        want["group/demo/docs/record/moved.md"] = "group/demo"
        want["group/demo/.claude/worktrees/wt-07/docs/new.md"] = "group/demo@wt-07"
        calls = []
        orig = k.repo_label

        def spy(root, p, record_base=None):
            calls.append(p)
            return orig(root, p, record_base)

        with mock.patch.object(k, "repo_label", side_effect=spy):
            got = self.rows()
        self.assertEqual(got, want)
        wt_calls = [p for p in calls if ".claude" in p.parts]
        want_wt_calls = {self.repo / ".claude/worktrees" / f"wt-{i:02d}" / "docs/moved.md" for i in range(20)}
        want_wt_calls.add(self.repo / ".claude/worktrees/wt-07/docs/new.md")
        self.assertEqual(set(wt_calls), want_wt_calls)
        self.assertEqual(len(wt_calls), len(want_wt_calls))

    def test_symlinked_checkout_entries_still_use_exists(self):
        self.write("docs/target.md")
        (self.repo / "docs/live-link.md").symlink_to("target.md")
        (self.repo / "docs/dead-link.md").symlink_to("missing.md")
        wt = self.repo / ".claude/worktrees/wt-links"
        for name in ("target.md", "live-link.md", "dead-link.md"):
            self.write(f"docs/{name}", repo=wt)
        wt_tidy = self.repo / ".claude/worktrees/wt-tidy"
        self.write("docs/tidy/.tidy-report", text="", repo=wt_tidy)
        self.write("docs/tidy/tidy-2026-12-26.md", repo=wt_tidy)
        self.write("docs/stale.md", repo=wt_tidy)
        for name, stamp in (("wt-old", 1), ("wt-new", 2)):
            p = self.write("docs/fresh.md", repo=self.repo / ".claude/worktrees" / name)
            os.utime(p, (stamp, stamp))
        calls = []
        orig = k.repo_label

        def spy(root, p, record_base=None):
            calls.append(p)
            return orig(root, p, record_base)

        with mock.patch.object(k, "repo_label", side_effect=spy):
            got = self.rows()
        self.assertEqual(got, {
            "group/demo/docs/target.md": "group/demo",
            "group/demo/docs/live-link.md": "group/demo",
            "group/demo/docs/dead-link.md": "group/demo",
            "group/demo/.claude/worktrees/wt-links/docs/dead-link.md": "group/demo@wt-links",
            "group/demo/.claude/worktrees/wt-tidy/docs/tidy/tidy-2026-12-26.md": "group/demo@wt-tidy",
            "group/demo/.claude/worktrees/wt-new/docs/fresh.md": "group/demo@wt-new",
        })
        wt_links_calls = {p.name for p in calls if "wt-links" in p.parts}
        self.assertEqual(wt_links_calls, {"live-link.md", "dead-link.md"})


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
