"""Answer provenance across real Git moves, and the weekly report's interruptions cell.

Run through test_corpus.sh; every repository and subprocess is synthetic and local.
"""
import contextlib
import datetime as dt
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).parents[1] / "bench/decisions"
T = Path(sys.argv.pop(1)) / "date-tests"
T.mkdir()
os.environ.update(HOME=str(T / "user"), REGATTA_CONFIG=str(T / "config"),
                  CLAUDE_REPOS_JSON=str(T / "no-registry"), ACCOUNTS_FILE=str(T / "no-accounts"))
(T / "user").mkdir()
(T / "config").mkdir()
sys.path.insert(0, str(HERE))
import corpus  # noqa: E402


def load(name, path):
    import importlib.machinery
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


interruptions = load("date_interruptions", HERE.parents[1] / "bin/interruptions")
numbers = load("date_numbers", HERE.parents[1] / "bin/knowledge-numbers")
asks = load("date_asks", HERE.parents[1] / "bin/asks")
memo = corpus.load_memo()
DOC = """# Fixture

- **D1 — Pick one.**
  A — first
  B — second
  ➤ Recommended: A
  ➤ Answer:

- **D2 — Pick later.**
  A — first
  B — second
  ➤ Recommended: A
  ➤ Answer:

- **D3 — Old shape.**
  ➤ Answer: first

## Open feedback
"""


def stamp(day):
    return int(dt.datetime.fromisoformat(day + "T12:00:00+00:00").timestamp())


class Dates(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.temp.cleanup)
        # Keep discovery independent of the enclosing checkout's folder names.
        self.root = Path(os.path.relpath(self.temp.name))
        self.repo = self.root / "overlay"
        self.repo.mkdir()
        self.git("init", "-q")
        self.path = self.repo / "docs/original-2026-10-01.md"
        self.path.parent.mkdir()
        self.path.write_text(DOC)
        self.commit("2026-10-01", "questions")
        text = DOC.replace("  ➤ Answer:\n", "  ➤ Answer:\n  A\n", 1)
        text = text.replace("➤ Answer: first", "➤ Answer: second")
        self.path.write_text(text)
        self.answer = self.commit("2026-10-05", "answers")

    def git(self, *args):
        r = subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=fixture",
                            "-c", "user.email=t@t", *args], capture_output=True, text=True, check=True)
        return r.stdout.strip()

    def commit(self, day, message):
        self.git("add", "-A")
        with patch.dict(os.environ, GIT_AUTHOR_DATE=day + "T12:00:00Z", GIT_COMMITTER_DATE=day + "T12:00:00Z"):
            self.git("commit", "-qm", message)
        return self.git("rev-parse", "HEAD")

    def rows_all(self):
        with patch.object(corpus, "ROOT", str(self.root)), patch.object(corpus, "DIRS", ("overlay",)):
            rows, _ = corpus.build(memo)
        return rows

    def rows(self):
        return {r["id"]: r for r in self.rows_all()}

    def move(self, suffix=".md"):
        target = self.repo / ("docs/records/moved space\t-2026-10-01" + suffix)
        target.parent.mkdir()
        self.path.rename(target)
        self.path = target

    def assert_answer(self):
        rows = self.rows()
        for key in ("D1", "D3"):
            self.assertEqual(rows[key]["answered_ts"], stamp("2026-10-05"))
            self.assertEqual(rows[key]["answered_commit"], self.answer)
        self.assertIsNone(rows["D2"]["answered_ts"])

    def test_pure_move(self):
        self.move()
        self.commit("2026-10-20", "move")
        self.assert_answer()

    def test_answer_in_a_new_documents_own_commit(self):
        doc = self.repo / "docs/introduced-2026-10-08.md"
        doc.write_text("# Fixture\n\n- **D4 — A new question.**\n  ➤ Recommended: wait\n  ➤ Answer: wait\n")
        sha = self.commit("2026-10-08", "new doc with answer")
        self.assertEqual(self.rows()["D4"]["answered_ts"], stamp("2026-10-08"))
        self.assertEqual(self.rows()["D4"]["answered_commit"], sha)

    def test_move_with_edits_and_later_answer(self):
        filler = "".join("retained paragraph %d with some detail\n" % i for i in range(30))
        self.path.write_text(self.path.read_text() + filler)
        self.commit("2026-10-06", "context")
        self.move()
        self.path.write_text(self.path.read_text().replace(filler, filler + "new context with appended detail\n" * 100))
        self.commit("2026-10-20", "move and edit")
        self.assert_answer()
        text = self.path.read_text().replace("  ➤ Answer:\n\n", "  ➤ Answer:\n  B\n\n")
        self.path.write_text(text)
        later = self.commit("2026-10-22", "later answer")
        row = self.rows()["D2"]
        self.assertEqual(row["answered_ts"], stamp("2026-10-22"))
        self.assertEqual(row["answered_commit"], later)

    def test_move_converts_old_answer_boxes(self):
        self.path.write_text(self.path.read_text().replace("## Open feedback", "- **D4 — Prefilled.**\n  ➤ Answer: wait\n\n## Open feedback"))
        self.commit("2026-10-06", "another old question")
        self.move()
        text = self.path.read_text().replace("➤ Answer: second", "➤ Recommended: first\n  ➤ Answer: second")
        text = text.replace("➤ Answer: wait", "➤ Recommended: wait\n  ➤ Answer: wait")
        self.path.write_text(text)
        self.commit("2026-10-20", "move and convert boxes")
        rows = self.rows()
        self.assertEqual(rows["D3"]["answered_ts"], stamp("2026-10-05"))
        self.assertEqual(rows["D3"]["answered_commit"], self.answer)
        # D4's prefill stood through the conversion: asked and answered at its own commit.
        self.assertEqual(rows["D4"]["rec_date"], "2026-10-06")
        self.assertEqual(rows["D4"]["answered_ts"], stamp("2026-10-06"))

    def test_copy_from_a_sibling_that_stays(self):
        # A memo written from a sibling's template is its own document: --follow reports a copy.
        copy = self.repo / "docs/sibling-2026-11-01.md"
        copy.write_text(DOC + "".join("copied context %d\n" % i for i in range(5)))
        self.commit("2026-11-01", "new memo from the template")
        copy.write_text(copy.read_text().replace("  ➤ Answer:\n", "  ➤ Answer:\n  B\n", 1))
        later = self.commit("2026-11-05", "answer the copy")
        rows = {(r["file"].rsplit("/", 1)[-1], r["id"]): r for r in self.rows_all()}
        row = rows[("sibling-2026-11-01.md", "D1")]
        self.assertEqual(row["answered_ts"], stamp("2026-11-05"))
        self.assertEqual(row["answered_commit"], later)
        self.assertEqual(row["rec_date"], "2026-11-01")

    def test_deleted_memo_replaced_by_another_is_not_its_history(self):
        other = DOC.replace("Pick one.", "Choose a host.").replace("Pick later.", "Choose a port.") \
                   .replace("Old shape.", "Choose a name.")
        self.path.unlink()
        self.path = self.repo / "docs/other-2026-11-01.md"
        self.path.write_text(other)
        self.commit("2026-11-01", "delete one memo, add another")
        self.path.write_text(other.replace("  ➤ Answer:\n", "  ➤ Answer:\n  B\n", 1))
        later = self.commit("2026-11-05", "answer the new memo")
        row = self.rows()["D1"]
        self.assertEqual(row["answered_ts"], stamp("2026-11-05"))
        self.assertEqual(row["answered_commit"], later)

    def test_dated_memo_replaced_by_its_next_dated_sibling_starts_fresh(self):
        # The week's memo written from last week's template: --follow pairs them, the dates do not.
        self.path.unlink()
        self.path = self.repo / "docs/original-2026-11-30.md"
        self.path.write_text(DOC)
        sha = self.commit("2026-11-30", "next memo replaces the last")
        self.assert_followed_rename(self.path, "docs/original-2026-10-01.md")
        rows = self.rows()
        self.assertEqual(rows["D3"]["kind"], "accepted-silent")
        self.assertEqual(rows["D3"]["rec_date"], "2026-11-30")
        self.path.write_text(DOC.replace("  ➤ Answer:\n", "  ➤ Answer:\n  B\n", 1))
        later = self.commit("2026-12-01", "answer the new memo")
        row = self.rows()["D1"]
        self.assertEqual(row["answered_ts"], stamp("2026-12-01"))
        self.assertEqual(row["answered_commit"], later)
        self.assertNotEqual(sha, later)

    def new_doc_at(self, day, message, name="docs/new-2026-11-01.md", answered=True):
        doc = self.repo / name
        doc.write_text(DOC.replace("  ➤ Answer:\n", "  ➤ Answer:\n  B\n", 1) if answered else DOC)
        return doc, self.commit(day, message)

    def by_file(self):
        return {(r["file"].rsplit("/", 1)[-1], r["id"]): r for r in self.rows_all()}

    def assert_followed_rename(self, doc, source):
        rel = str(doc.relative_to(self.repo))
        parts = self.git("log", "--follow", "-M20%", "--format=", "--name-status", "-z", "--", rel).split("\0")
        self.assertTrue(any(status.startswith("R") and parts[i + 1:i + 3] == [source, rel]
                            for i, status in enumerate(parts)), parts)

    def test_new_document_paired_with_a_deleted_brief_starts_fresh(self):
        brief = self.repo / "docs/handoff/brief space\t.md"
        brief.parent.mkdir()
        context = "# Fixture\n\n" + "".join("shared context paragraph %d\n" % i for i in range(40))
        brief.write_text(context)
        self.commit("2026-10-06", "a brief without decisions")
        brief.unlink()
        doc = self.repo / "docs/new-2026-11-01.md"
        doc.write_text(context + DOC.replace("  ➤ Answer:\n", "  ➤ Answer:\n  B\n", 1))
        sha = self.commit("2026-11-01", "replace the brief with a decision document")
        self.assert_followed_rename(doc, str(brief.relative_to(self.repo)))
        row = self.by_file()[(doc.name, "D1")]
        self.assertEqual(row["rec_date"], "2026-11-01")
        self.assertEqual(row["answered_ts"], stamp("2026-11-01"))
        self.assertEqual(row["answered_commit"], sha)

    def test_new_document_paired_with_a_source_moved_elsewhere_dates_its_later_answer(self):
        source = str(self.path.relative_to(self.repo))
        self.move()
        doc, _ = self.new_doc_at("2026-11-01", "file the old memo and ask new questions", answered=False)
        doc.write_text(doc.read_text().replace("  ➤ Answer:\n", "  ➤ Answer:\n  B\n", 1))
        later = self.commit("2026-11-03", "answer the new memo")
        self.assert_followed_rename(doc, source)
        row = self.by_file()[(doc.name, "D1")]
        self.assertEqual(row["rec_date"], "2026-11-01")
        self.assertEqual(row["answered_ts"], stamp("2026-11-03"))
        self.assertEqual(row["answered_commit"], later)

    def test_whole_commit_pairs_the_old_document_with_its_record(self):
        source = str(self.path.relative_to(self.repo))
        self.move()
        doc, sha = self.new_doc_at("2026-11-01", "file the old memo beside an answered new memo")
        self.assert_followed_rename(doc, source)
        changes = self.git("diff-tree", "-r", "-M20%", "--name-status", "-z", sha + "^", sha)
        self.assertIn("A\0" + str(doc.relative_to(self.repo)) + "\0", changes)
        self.assertIn("R100\0" + source + "\0" + str(self.path.relative_to(self.repo)) + "\0", changes)
        rows = self.by_file()
        row = rows[(doc.name, "D1")]
        self.assertEqual(row["rec_date"], "2026-11-01")
        self.assertEqual(row["answered_ts"], stamp("2026-11-01"))
        self.assertEqual(row["answered_commit"], sha)
        record = rows[(self.path.name, "D1")]
        self.assertEqual(record["rec_date"], "2026-10-01")
        self.assertEqual(record["answered_commit"], self.answer)

    def test_new_document_paired_with_an_excluded_source_starts_fresh(self):
        template = self.repo / "templates/decision.md"
        template.parent.mkdir()
        template.write_text(DOC)
        self.commit("2026-10-06", "a decision template")
        template.unlink()
        doc, _ = self.new_doc_at("2026-11-01", "turn the template into a decision document", answered=False)
        self.assert_followed_rename(doc, "templates/decision.md")
        row = self.by_file()[(doc.name, "D1")]
        self.assertEqual(row["rec_date"], "2026-11-01")
        self.assertIsNone(row["answered_ts"])
        self.assertIsNone(row["answered_commit"])

    def test_new_document_beside_an_unpaired_move_stays_dated(self):
        # A decision doc filed into records in the same commit is no re-file candidate.
        self.move()
        doc = self.repo / "docs/unlike-2026-11-01.md"
        doc.write_text("# Unlike\n\n- **D7 — Something else entirely.**\n  ➤ Recommended: go\n  ➤ Answer: stop\n")
        sha = self.commit("2026-11-01", "file a record, add an unlike memo")
        row = self.by_file()[("unlike-2026-11-01.md", "D7")]
        self.assertEqual(row["rec_date"], "2026-11-01")
        self.assertEqual(row["answered_commit"], sha)

    def test_new_document_beside_a_non_markdown_move_stays_dated(self):
        source = str(self.path.relative_to(self.repo))
        self.move(".txt")
        doc = self.repo / "docs/unlike-2026-11-01.md"
        doc.write_text("# Unlike\n\n- **D7 — Something else entirely.**\n  ➤ Recommended: go\n  ➤ Answer: stop\n")
        sha = self.commit("2026-11-01", "file a text record, add an unlike memo")
        changes = self.git("diff-tree", "-r", "-M20%", "--name-status", "-z", sha + "^", sha)
        self.assertIn("R100\0" + source + "\0" + str(self.path.relative_to(self.repo)) + "\0", changes)
        self.assertIn("A\0" + str(doc.relative_to(self.repo)) + "\0", changes)
        self.assertEqual(corpus.refiled_from(str(self.repo), sha + "^", sha), [])
        row = self.by_file()[(doc.name, "D7")]
        self.assertEqual(row["rec_date"], "2026-11-01")
        self.assertEqual(row["answered_ts"], stamp("2026-11-01"))
        self.assertEqual(row["answered_commit"], sha)

    def test_deleted_non_markdown_source_does_not_hide_a_new_documents_dates(self):
        source = self.repo / "docs/template.txt"
        source.write_text(DOC)
        self.commit("2026-10-06", "a text template with answer markers")
        source.unlink()
        doc = self.repo / "docs/unlike-2026-11-01.md"
        doc.write_text("# Unlike\n\n- **D7 — Something else entirely.**\n  ➤ Recommended: go\n  ➤ Answer: stop\n")
        sha = self.commit("2026-11-01", "remove a text template, add an unlike memo")
        changes = self.git("diff-tree", "-r", "-M20%", "--name-status", "-z", sha + "^", sha)
        self.assertIn("D\0docs/template.txt\0", changes)
        self.assertEqual(corpus.refiled_from(str(self.repo), sha + "^", sha), [])
        row = self.by_file()[(doc.name, "D7")]
        self.assertEqual(row["rec_date"], "2026-11-01")
        self.assertEqual(row["answered_ts"], stamp("2026-11-01"))
        self.assertEqual(row["answered_commit"], sha)

    def test_reused_id_with_a_new_title_at_a_move_starts_fresh(self):
        self.path.write_text(self.path.read_text().replace("- **D1 — Pick one.**", "- **D9 — Placeholder.**"))
        self.commit("2026-10-10", "drop D1")
        self.move()
        text = self.path.read_text().replace("- **D9 — Placeholder.**", "- **D1 — Entirely new question.**")
        self.path.write_text(text)
        self.commit("2026-10-20", "move, D1 back with a new question")
        row = self.rows()["D1"]
        self.assertNotEqual(row["answered_commit"], self.answer)
        self.assertNotEqual(row["rec_date"], "2026-10-01")

    def test_item_added_at_a_move_dates_at_the_move(self):
        self.move()
        self.path.write_text(self.path.read_text().replace(
            "## Open feedback", "- **D5 — Added at the move.**\n  ➤ Recommended: wait\n  ➤ Answer: wait\n\n## Open feedback"))
        sha = self.commit("2026-10-20", "move and add D5")
        rows = self.rows()
        self.assertEqual(rows["D5"]["rec_date"], "2026-10-20")
        self.assertEqual(rows["D5"]["answered_ts"], stamp("2026-10-20"))
        self.assertEqual(rows["D5"]["answered_commit"], sha)
        self.assertEqual(rows["D1"]["answered_ts"], stamp("2026-10-05"))

    def test_pick_first_filled_at_a_move_dates_at_the_move(self):
        self.path.write_text(self.path.read_text().replace(
            "## Open feedback", "- **D6 — Filled at the move.**\n  ➤ Recommended:\n  ➤ Answer:\n\n## Open feedback"))
        self.commit("2026-10-10", "D6 asked without a pick")
        self.move()
        self.path.write_text(self.path.read_text().replace(
            "  ➤ Recommended:\n  ➤ Answer:\n\n## Open", "  ➤ Recommended: A\n  ➤ Answer:\n  B\n\n## Open"))
        sha = self.commit("2026-10-20", "move and fill D6")
        rows = self.rows()
        self.assertEqual(rows["D6"]["answered_ts"], stamp("2026-10-20"))
        self.assertEqual(rows["D6"]["answered_commit"], sha)
        self.assertEqual(rows["D1"]["answered_ts"], stamp("2026-10-05"))

    def test_whole_commit_pairs_another_source_with_the_new_path(self):
        def doc(ans):
            return ("# Plan\n\n- **D7 — Plan.**\n  A — first\n  B — second\n  ➤ Recommended: A\n  ➤ Answer:\n  %s\n\n"
                    "## Open feedback\n%s" % (ans, "".join("line common %d\n" % i for i in range(30))))
        near = "\n".join(l if i % 8 else l + " changed" for i, l in enumerate(doc("B").split("\n")))
        (self.repo / "docs/old").mkdir()
        (self.repo / "docs/old/plan.md").write_text(near)
        (self.repo / "docs/other.md").write_text(doc("A"))
        self.commit("2026-10-02", "two sources")
        self.git("rm", "-q", "docs/old/plan.md", "docs/other.md")
        (self.repo / "docs/new").mkdir()
        (self.repo / "docs/new/plan.md").write_text(doc("B"))
        self.commit("2026-10-20", "one destination")
        full = self.git("diff-tree", "-r", "-M20%", "--name-status", "HEAD^", "HEAD")
        if "docs/old/plan.md\tdocs/new/plan.md" not in full:
            self.skipTest("this git pairs the sources differently: " + full)
        row = [r for r in self.rows_all() if r["id"] == "D7" and "new/plan" in r["file"]]
        self.assertTrue(row)
        self.assertNotEqual(row[0]["answered_ts"], stamp("2026-10-02"))

    def test_log_cut_mid_entry_keeps_the_channel(self):
        self.move()
        self.commit("2026-10-20", "move")
        real = corpus.sh

        def cut(*args, **kw):
            out = real(*args, **kw)
            if "--follow" in args:
                out += "%s %d\0\nR087\0" % ("a" * 40, stamp("2026-09-01"))
            return out
        with patch.object(corpus, "sh", cut):
            self.assert_answer()

    def test_undecodable_old_revision_keeps_the_channel(self):
        self.path.write_bytes(self.path.read_bytes() + b"caf\xe9\n")
        self.commit("2026-10-06", "a latin-1 byte")
        self.path.write_text(self.path.read_text(errors="replace").replace("caf\ufffd\n", ""))
        self.commit("2026-10-07", "fixed")
        self.move()
        self.commit("2026-10-20", "move")
        self.assert_answer()

    def test_unrelated_deletion_beside_a_new_document(self):
        (self.repo / "README.md").write_text("readme\n")
        self.commit("2026-10-06", "readme")
        (self.repo / "README.md").unlink()
        doc = self.repo / "docs/introduced-2026-10-08.md"
        doc.write_text("# Fixture\n\n- **D4 — A new question.**\n  ➤ Recommended: wait\n  ➤ Answer: wait\n")
        sha = self.commit("2026-10-08", "new doc with answer, readme removed")
        row = self.rows()["D4"]
        self.assertEqual(row["answered_ts"], stamp("2026-10-08"))
        self.assertEqual(row["answered_commit"], sha)
        self.assertEqual(row["rec_date"], "2026-10-08")

    def test_move_converts_and_changes_old_answers(self):
        self.path.write_text(self.path.read_text().replace("## Open feedback", "- **D4 — Prefilled.**\n  ➤ Answer: wait\n\n## Open feedback"))
        self.commit("2026-10-06", "another old question")
        self.move()
        # D3 reverts to its first recommendation; compare with the preceding answer, second.
        text = self.path.read_text().replace("➤ Answer: second", "➤ Recommended: first\n  ➤ Answer: first")
        text = text.replace("➤ Answer: wait", "➤ Recommended: wait\n  ➤ Answer: ship")
        self.path.write_text(text)
        changed = self.commit("2026-10-20", "move, convert and answer")
        rows = self.rows()
        for key in ("D3", "D4"):
            self.assertEqual(rows[key]["answered_ts"], stamp("2026-10-20"))
            self.assertEqual(rows[key]["answered_commit"], changed)

    def test_unfollowable_refile_stays_undated(self):
        self.path.write_text(self.path.read_text() + "".join("old context %d\n" % i for i in range(500)))
        self.commit("2026-10-06", "old context")
        self.move()
        self.path.write_text(DOC.replace("  ➤ Answer:\n", "  ➤ Answer:\n  A\n", 1)
                             + "".join("entirely different content %d\n" % i for i in range(500)))
        self.commit("2026-10-20", "refile beyond rename similarity")
        self.assertIsNone(self.rows()["D1"]["answered_ts"])
        self.assertIsNone(self.rows()["D1"]["rec_date"])

    def test_records_moved_in_from_another_repo_stay_undated(self):
        doc, _ = self.new_doc_at("2026-10-20", "records move in\n\nRecords-moved-from: the old repo",
                                 name="docs/moved-in-2026-10-01.md")
        row = self.by_file()[(doc.name, "D1")]
        self.assertIsNone(row["answered_ts"])
        self.assertIsNone(row["rec_date"])
        self.assertEqual(self.by_file()[(self.path.name, "D1")]["answered_ts"], stamp("2026-10-05"))  # its own doc stays dated
        doc2, sha = self.new_doc_at("2026-10-21", "a plain new doc", name="docs/plain-2026-10-21.md")
        self.assertEqual(self.by_file()[(doc2.name, "D1")]["answered_ts"], stamp("2026-10-21"))

    def test_scoped_move_dates_the_steps_own_doc(self):
        # logbook moved-trailer-scope: a curated step adds its own doc in the import's commit; the trailer's path
        # scope keeps it dated while the imported one stays undated
        (self.repo / "docs/record").mkdir()
        own = self.repo / "docs/own-2026-10-22.md"
        own.write_text(DOC.replace("  ➤ Answer:\n", "  ➤ Answer:\n  B\n", 1))
        moved, _ = self.new_doc_at("2026-10-22", "a step and its import\n\n"
                                   "Records-moved-from: the old repo -- docs/record/", name="docs/record/moved-2026-10-02.md")
        rows = self.by_file()
        self.assertIsNone(rows[(moved.name, "D1")]["answered_ts"])
        self.assertEqual(rows[(own.name, "D1")]["answered_ts"], stamp("2026-10-22"))

    def test_shallow_edit_stays_undated(self):
        self.path.write_text(self.path.read_text() + "\nA later title note.\n")
        tip = self.commit("2026-10-20", "edit")
        (self.repo / ".git/shallow").write_text(tip + "\n")
        self.assertIsNone(self.rows()["D1"]["answered_ts"])

    def test_shallow_move_stays_undated(self):
        self.move()
        tip = self.commit("2026-10-20", "move")
        (self.repo / ".git/shallow").write_text(tip + "\n")
        self.assertIsNone(self.rows()["D1"]["answered_ts"])
        self.assertIsNone(self.rows()["D1"]["rec_date"])

    def test_undated_answer_is_listed_but_not_in_week(self):
        self.move()
        tip = self.commit("2026-10-20", "move")
        (self.repo / ".git/shallow").write_text(tip + "\n")
        with patch.object(interruptions, "PROJECTS", self.root), \
                patch.object(interruptions.common, "load_source", return_value=corpus):
            self.assertEqual(interruptions._memo_rows(stamp("2026-10-15")), [])
            rows = interruptions._memo_rows(0)
        self.assertTrue(rows)
        self.assertTrue(all(r["ts"] is None and r["date"] == "undated" for r in rows))
        interruptions.summarise(rows, 0, {})


class AllHistoryReaders(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.temp.cleanup)
        self.tool = Path(self.temp.name) / "interruptions.py"
        self.dated = [
            interruptions.row("memo", stamp("2026-10-05"), "overlay", "s1", "D1", "recommended", "wait", "wait"),
            interruptions.row("memo", stamp("2026-10-06"), "overlay", "s2", "D2", "overruled", "wait", "ship"),
            interruptions.row("ask", stamp("2026-10-07"), "overlay", "s3", "Q1", "other-option", "wait", "ship"),
        ]
        self.undated = [
            interruptions.row("memo", None, "overlay", "s4", "D3", "recommended", "wait", "wait"),
            interruptions.row("memo", None, "overlay", "s5", "D4", "overruled", "wait", "ship"),
        ]

    def read(self, rows, reader):
        self.tool.write_text("import sys\nassert sys.argv[1:] == ['--days', '0', '--json', '--list', 'all']\n"
                             + "print(" + repr(json.dumps({"rows": rows})) + ")\n")
        with patch.object(asks.common, "tool", return_value=str(self.tool)):
            return reader(0)

    def test_answer_rows_all_history_replays_only_dated_answers(self):
        rows, why = self.read(self.dated + self.undated, asks.answer_rows)
        self.assertIsNone(why)
        self.assertEqual([took for _, _, took in rows], [1, 0, 0])
        replay = asks.cusum_replay(rows, base_min=1)
        self.assertEqual((replay["items"], replay["read"]), (3, 2))
        self.assertEqual(asks.cusum_replay(rows, order="declines-first")["items"], 3)

    def test_overrule_rows_all_history_keeps_dated_weeks(self):
        rows, why = self.read(self.dated + self.undated, asks.overrule_rows)
        self.assertIsNone(why)
        self.assertEqual([(r["date"], r["week"], r["kind"]) for r in rows],
                         [("2026-10-06", "2026-W41", "overruled"), ("2026-10-07", "2026-W41", "other-option")])

    def test_all_undated_history_is_empty_for_both_readers(self):
        for reader in (asks.answer_rows, asks.overrule_rows):
            with self.subTest(reader=reader.__name__):
                rows, why = self.read(self.undated, reader)
                self.assertIsNone(why)
                self.assertEqual(rows, [])


class Numbers(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(self.temp.cleanup)
        self.tool = Path(self.temp.name) / "interruptions"
        self.tool.write_text("#!/usr/bin/env python3\nimport json,sys\n" +
                            "assert sys.argv[1:] == ['--days','7','--json','--timeout','810','--scope','fixture']\n" +
                            "print(open(__file__ + '.json').read())\n")
        self.tool.chmod(0o700)
        self.summary = interruptions.summarise([
            interruptions.row("memo", stamp("2026-10-05"), "overlay", "", "pick", "recommended"),
            interruptions.row("ask", stamp("2026-10-05"), "overlay", "", "pick", "overruled")], 7, {})

    def read(self, data):
        Path(str(self.tool) + ".json").write_text(data)
        return numbers.interruptions_numbers("fixture", self.tool)

    def test_fixture_numbers_reach_the_cell(self):
        got = self.read(json.dumps(self.summary))
        self.assertEqual(got, self.summary)
        text = numbers.interruptions_text(got)
        self.assertIn("2 — questions: AskUserQuestion 1 (0 took the pick), D-items 1 (1 took the pick), 50% predictable", text)

    def test_the_cell_names_each_kind_outside_the_total(self):
        for kinds, note in ((("whole",), "(whole 1); "), (("whole", "unknown"), "(whole 1, unknown 1; unknown not in the total); "),
                            (("unknown", "unattended"), "(unknown 1, unattended 1; unattended, unknown not in the total); ")):
            rows = [interruptions.row("repeat", stamp("2026-10-05"), "overlay", "", "", k) for k in kinds]
            self.assertIn(note, numbers.interruptions_text(self.read(json.dumps(interruptions.summarise(rows, 7, {})))))

    def test_a_notice_of_kind_unknown_is_in_the_total(self):
        got = interruptions.summarise([interruptions.row("notice", stamp("2026-10-05"), "overlay", "", "", "unknown")], 7, {})
        self.assertEqual((got["total"], got["outside_total"]["unknown"]), (1, 0))

    def test_the_cell_says_what_was_not_read(self):
        got = dict(interruptions.summarise([], 7, {}), partial=True, unavailable_sources=["transcript mirror"])
        self.assertTrue(numbers.interruptions_text(self.read(json.dumps(got))).endswith("; partial, not read: transcript mirror"))
        self.assertNotIn("partial", numbers.interruptions_text(self.read(json.dumps(interruptions.summarise([], 7, {})))))

    def test_zero_rows_are_a_measurement(self):
        got = self.read(json.dumps(interruptions.summarise([], 7, {})))
        self.assertTrue(numbers.interruptions_text(got).startswith("0 — questions:"))

    def test_inner_timeout_keeps_partial_counts_before_the_outer_timeout(self):
        self.tool.write_text("#!/usr/bin/env python3\nimport json,sys\n"
                            "seconds = float(sys.argv[sys.argv.index('--timeout') + 1])\n"
                            "assert 0 < seconds < 2\n"
                            "print(open(__file__ + '.json').read())\n"
                            "sys.exit(4)\n")
        Path(str(self.tool) + ".json").write_text(json.dumps(self.summary))
        got = numbers.interruptions_numbers("fixture", self.tool, timeout=2)
        self.assertEqual(got["total"], 2)
        self.assertTrue(got["partial"])
        self.assertTrue(got["timed_out"])
        self.assertIn("2 — questions:", numbers.interruptions_text(got))
        self.assertIn("partial, timed out: a channel shown as 0 may be unread", numbers.interruptions_text(got))
        self.assertIn("trust dialogs waiting not read", numbers.interruptions_text(got))
        # cut before the memo channel: its zero was never read
        asked = interruptions.summarise([interruptions.row("ask", stamp("2026-10-05"), "overlay", "", "pick", "recommended")], 7, {})
        Path(str(self.tool) + ".json").write_text(json.dumps(asked))
        text = numbers.interruptions_text(numbers.interruptions_numbers("fixture", self.tool, timeout=2))
        self.assertIn("AskUserQuestion 1 (1 took the pick), D-items not read,", text)
        # cut before any channel: no table of zeros
        Path(str(self.tool) + ".json").write_text(json.dumps(interruptions.summarise([], 7, {})))
        got = numbers.interruptions_numbers("fixture", self.tool, timeout=2)
        self.assertEqual(got, {"error": "timed out before any channel gave a row"})

    def test_empty_invalid_and_missing_channels_say_why(self):
        for raw, reason in [("", "empty stdout"), ("bad", "invalid JSON"), ("{}", "without channels"),
                            ("[]", "without channels"), ('{"channels":{"ask":{}}}', "incomplete JSON")]:
            with self.subTest(raw=raw):
                self.assertIn(reason, numbers.interruptions_text(self.read(raw)))

    def test_timeout_error_and_missing_tool_say_why(self):
        self.tool.write_text("#!/usr/bin/env python3\nimport time\ntime.sleep(10)\n")
        got = numbers.interruptions_numbers(None, self.tool, timeout=0.1)
        self.assertIn("timed out after 0.1 s", numbers.interruptions_text(got))
        self.tool.write_text("#!/bin/sh\necho private-diagnostic >&2\nexit 7\n")
        got = numbers.interruptions_numbers(None, self.tool)
        self.assertIn("exited 7", numbers.interruptions_text(got))
        self.assertNotIn("private-diagnostic", json.dumps(got))
        self.tool.write_text("#!/bin/sh\nprintf '\\377\\376'\n")
        self.assertIn("undecodable output", numbers.interruptions_text(numbers.interruptions_numbers(None, self.tool)))
        self.tool.unlink()
        self.assertIn("FileNotFoundError", numbers.interruptions_text(numbers.interruptions_numbers(None, self.tool)))

    def test_main_renders_the_summary_and_diagnostic(self):
        # Exercise the actual Markdown and JSON entry points without any live sources.
        with patch.object(numbers, "HOME", T / "user"), patch.object(numbers, "PROJECTS", T / "no-projects"), \
                patch.object(numbers, "LAYER", None), patch.object(numbers, "VAULT", None), \
                patch.object(numbers, "course_goals", return_value=[]), patch.object(numbers, "wharf_goals", return_value=[]), \
                patch.object(numbers, "memory_unlinked", return_value=[]), patch.object(numbers, "asks_numbers", return_value={}), \
                patch.object(numbers.common, "tool", return_value=None), \
                patch.object(numbers.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "{}", "")):
            for summary in (self.summary, {"error": "timed out after 300 s"}):
                with patch.object(numbers, "interruptions_numbers", return_value=summary), patch.object(sys, "argv", ["knowledge-numbers"]):
                    out = io.StringIO()
                    with contextlib.redirect_stdout(out):
                        numbers.main()
                    self.assertIn(numbers.interruptions_text(summary), out.getvalue())
                    self.assertNotIn("no output", out.getvalue())
                with patch.object(numbers, "interruptions_numbers", return_value=summary), patch.object(sys, "argv", ["knowledge-numbers", "--json"]):
                    out = io.StringIO()
                    with contextlib.redirect_stdout(out):
                        numbers.main()
                    self.assertEqual(json.loads(out.getvalue())["interruptions_7d"], summary)


if __name__ == "__main__":
    unittest.main()
