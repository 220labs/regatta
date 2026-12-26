"""Scaffold contracts, run by keel.sh with its own config and scratch root."""
import contextlib
import datetime
import re
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import unittest
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader

B, T = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(B.parent / "lib"))
import find_core  # noqa: E402 — find the configured core
sys.path.insert(0, str(Path(find_core.hooks()).parent / "tests"))
import own_config  # noqa: E402 — the runner's scratch guard
own_config.own(T, "keel.sh")
loader = SourceFileLoader("choice_keel", str(B / "keel"))
m = module_from_spec(spec_from_loader(loader.name, loader))
loader.exec_module(m)
DATE = datetime.date.today().isoformat()


def doc_date(name):
    """The date `keel choice` put in a doc's name: each case compares with it, never with DATE alone."""
    return re.search(r"(\d{4}-\d{2}-\d{2})\.md$", str(name)).group(1)
FILLED = {
    1: "# Which road for the chip's label — one choice (decision memo, %s)" % DATE,
    7: "- **D1 — Where the label is cut** (the chip must fit a phone; today it overflows).",
    8: "  - A — At the first break — where the option's own dash sits, as `option_chip` cuts",
    9: "  - B — At five words — whatever the punctuation",
    13: "  | A | the doc's own break | a long first clause still overflows | at the landing |",
    14: "  | B | a fixed width | a word cut mid-phrase | at the landing |",
    16: "  Reversible: yes",
    18: "  ➤ Recommended: A",
}


class ChoiceTests(unittest.TestCase):
    def setUp(self):
        self.top = T / self._testMethodName
        self.top.mkdir()
        self.git("init", "-q", "-b", "main")
        (self.top / "README.md").write_text("# Test\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.git("checkout", "-qb", "claude/choice")
        self.git("remote", "add", "origin", "https://github.com/owner/choice.git")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.top), *args], capture_output=True, text=True, check=True).stdout

    def run_keel(self, *args, cwd=None, env=None):
        return subprocess.run([sys.executable, str(B / "keel"), *map(str, args)], cwd=cwd or self.top,
                              capture_output=True, text=True, timeout=20, env=env)

    def create(self, *args):
        r = self.run_keel("choice", "chip-label", *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.doc = self.top / r.stdout.strip()
        return r

    def filled(self):
        lines = self.doc.read_text().split("\n")
        for k, line in FILLED.items():
            lines[k - 1] = line.replace(DATE, doc_date(self.doc.name)) if k == 1 else line
        self.doc.write_text("\n".join(lines))
        return lines

    def test_scaffold(self):
        for n in (2, 3, 4):
            r = self.run_keel("choice", "choice-%d" % n, "--options", n, "--topic", "chip label")
            self.assertEqual(r.returncode, 0, r.stderr)
            lines = (self.top / r.stdout.strip()).read_text().splitlines()
            day = doc_date(r.stdout.strip())  # the run's own date: one read at import fails past midnight
            self.assertEqual(len(lines), 22 + 2 * (n - 2))
            self.assertEqual(lines[2], 'Written by `session` on %s for "chip label".' % day)
            self.assertEqual(lines[4], "Status: proposed — 0 of 1 decisions answered · handed over %s" % day)
            self.assertEqual(lines[-3:], ["  ➤ Answer:", "", "---"])
            for i, letter in enumerate("ABCD"[:n]):
                self.assertEqual(lines[7 + i], "  - %s — <fill: option %s, a label of five words at most> — <fill: what it means>" % (letter, letter))
                self.assertEqual(lines[12 + n - 2 + i], "  | %s | <fill: gets> | <fill: costs or risks> | <fill: when the result shows> |" % letter)
            self.assertIn("4 blanks on %d lines" % (8 + 2 * (n - 2)), r.stderr)
        r = self.create()
        self.assertIn('for "chip-label".', self.doc.read_text())
        self.assertEqual(sorted({k for k, _ in m.blanks(self.doc.read_text())}), [1, 7, 8, 9, 13, 14, 16, 18])
        parsed = json.loads(self.run_keel("parse", self.doc).stdout)  # autofinish's _open_d_items holds on this
        self.assertEqual((parsed["items"], parsed["blanks"]), ([], len(m.blanks(self.doc.read_text()))))
        before = self.doc.read_bytes()
        r = self.run_keel("choice", "chip-label")
        self.assertEqual(r.returncode, 1)
        self.assertIn("exists already", r.stderr)
        self.assertEqual(self.doc.read_bytes(), before)
        subdir = self.top / "subdir"
        subdir.mkdir()
        r = self.run_keel("choice", "from-subdir", cwd=subdir)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((subdir / r.stdout.strip()).is_file())
        r = self.run_keel("choice", "multiline-topic", "--topic", "one\ntwo")
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = (self.top / r.stdout.strip()).read_text().splitlines()
        self.assertEqual(len(lines), 22)
        self.assertIn('for "one two".', lines[2])

    def test_refusals(self):
        for slug in ("../other", "Bad", "bad_name", "bad/name", ""):
            self.assertEqual(self.run_keel("choice", slug).returncode, 1, slug)
        for n in (1, 5):
            self.assertEqual(self.run_keel("choice", "bad-count", "--options", n).returncode, 1)
        outside = T / "outside-git"
        outside.mkdir()
        # never a checkout above T: a TMPDIR inside one would take the scaffold (the enclosing-checkout trap)
        r = self.run_keel("choice", "outside", cwd=outside, env=dict(os.environ, GIT_CEILING_DIRECTORIES=str(T)))
        self.assertEqual(r.returncode, 1)
        self.assertIn("outside git", r.stderr)
        self.assertFalse((outside / "docs").exists())
        (self.top / "docs").write_text("a file, not a folder\n")
        r = self.run_keel("choice", "docs-file")
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("docs is not a folder", r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        (self.top / "docs").unlink()
        (self.top / "docs").mkdir()
        (self.top / "docs").chmod(0o555)
        try:
            if not os.access(self.top / "docs", os.W_OK):  # root writes anyway: nothing to refuse
                r = self.run_keel("choice", "read-only")
                self.assertEqual(r.returncode, 1, r.stderr)
                self.assertIn("cannot write docs/read-only-", r.stderr)
                self.assertNotIn("Traceback", r.stderr)
        finally:
            (self.top / "docs").chmod(0o755)

    def test_filled(self):
        self.create()
        self.filled()
        r = self.run_keel("lint", self.doc, "--strict")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("no findings", r.stdout)
        _, items, _ = m.parse(self.doc.read_text())
        self.assertEqual(len(items), 1)
        self.assertEqual([m.option_chip(*opt) for opt in items[0]["options"]],
                         [("At the first break", "where the option's own dash sits, as option_chip cuts"),
                          ("At five words", "whatever the punctuation")])
        rows = json.loads(self.run_keel("list", "--root", T, "--json").stdout)
        self.assertIn(str(self.doc), [r["path"] for r in rows])

    def test_each_blank(self):
        self.create()
        template = self.doc.read_text().split("\n")
        filled = self.filled()
        for k in FILLED:
            with self.subTest(line=k):
                lines = filled.copy()
                lines[k - 1] = template[k - 1]
                self.doc.write_text("\n".join(lines))
                r = self.run_keel("lint", self.doc)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("line %d: a scaffold blank left in" % k, r.stdout)
                r = self.run_keel("line", self.doc)
                self.assertEqual(r.returncode, 1)
                self.assertEqual(r.stdout, "")
                self.assertIn("first on line %d" % k, r.stderr)
                self.assertFalse((Path(os.environ["MEMO_STATE_DIR"]) / "lookout-subs.json").exists())

    def test_blank_status_and_page(self):
        self.create()
        self.git("remote", "remove", "origin")
        for partial in (False, True):
            if partial:
                lines = self.doc.read_text().split("\n")
                lines[6] = FILLED[7]
                self.doc.write_text("\n".join(lines))
            r = self.run_keel("status", self.doc, "--json")
            self.assertEqual(r.returncode, 0, r.stderr)
            st = json.loads(r.stdout)
            self.assertEqual(st["verdict"], "blank")
            self.assertEqual(st["standable"], [])
            self.assertEqual(st["deadline"], None)
            self.assertEqual(st["picks"], {})
            self.assertEqual(st["held"], [])
            before = self.doc.read_text()
            r = self.run_keel("stand", self.doc, "--by", "0")
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn("never stands", r.stderr)
            self.assertEqual(self.doc.read_text(), before)
            self.assertTrue(st["keel"][0].startswith("keel: proposed —"), st["keel"])
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(m.keel_stamp(self.doc), [])  # a blank scaffold keeps the Status line it was written with
            self.assertEqual(m.keel_parse(self.doc.read_text().split("\n"))["status"]["word"], "proposed")
            page = m.build(self.doc.read_text(), self.doc.name, draw=False)
            self.assertNotIn('data-ss-id="D1"', page)
            self.assertNotIn('data-letter="A"', page)
        self.filled()
        lines = self.doc.read_text().split("\n")
        lines[19] = "  ➤ Answer: A"
        self.assertEqual(m.keel_derive("\n".join(lines))["word"], "answered")
        lines[0] = "# <fill: question>"
        self.assertEqual(m.keel_derive("\n".join(lines))["word"], "proposed")
        r = self.run_keel("status", self.doc, "--json", "--no-fetch")
        self.assertEqual(r.returncode, 1)
        self.assertIn("origin is not on GitHub", r.stderr)

    def test_code_examples(self):
        text = "`<fill: inline>`\n``<fill: with ` inside>``\n```text\n<fill: fenced>\n~~~\n```\n"
        text += "~~~text\n<fill: tilde>\n~~~\n`a\n<fill: multi>\nb`\n<fill: real> <fill: another>\n"
        self.assertEqual(m.blanks(text), [(13, "<fill: real>"), (13, "<fill: another>")])
        self.assertEqual(m.blanks("`unclosed\n\n<fill: real>\n\n`"), [(3, "<fill: real>")])

    def test_block_boundaries(self):
        self.assertIn("&lt;fill: question&gt;</h2>", m.render_md("`unmatched\n## <fill: question>\n`".split("\n")))
        for middle in ("## <fill: question>", "- <fill: item>", "1. <fill: item>", "> <fill: quote>",
                       "| <fill: cell> |"):
            with self.subTest(middle=middle):
                text = "`unmatched\n" + middle + "\n`"
                self.assertEqual(m.blanks(text), [(2, m.BLANK_RE.search(middle).group())])
                self.assertIsNotNone(m.blank_refusal(text, "choice.md"))
                self.assertTrue(m.lint(text, strict=True)[0])
        self.assertEqual(m.blanks("## `unmatched\n<fill: question>\n`"), [(2, "<fill: question>")])
        # parse starts a field at Reversible, Recommended and Answer: a backtick above one never hides its blank
        for field in ("  ➤ Recommended: <fill: the letter you would pick> (see `c`)",
                      "  ➤ Answer: <fill: x> `c`", "  Reversible: <fill: yes or no> `c`"):
            with self.subTest(field=field):
                text = "  Reversible: yes — keep the flag `x\n" + field
                if field.lstrip().startswith("Reversible"):
                    text = "  Context, with a stray `x\n" + field
                self.assertEqual([k for k, _ in m.blanks(text)], [2])
        # every CommonMark list marker, a thematic break and a setext underline end the block; `\`` opens no span
        for text, line in (("`unmatched\n+ <fill: x>\n`", 2), ("`unmatched\n1) <fill: x>\n`", 2),
                           ("`unmatched\n***\n<fill: x>\n`", 3), ("`unmatched\n___\n<fill: x>\n`", 3),
                           ("`unmatched <fill: x>\n===\n`", 1), ("a \\` <fill: x> \\` b", 1),
                           ("`a\\` <fill: x> `b`", 1)):
            with self.subTest(text=text):
                self.assertEqual([k for k, _ in m.blanks(text)], [line])
        # a row splits into cells before spans pair: a backtick in one cell hides no blank in the next
        row = "| A | cuts at `option_chip's dash | <fill: costs or risks> | when `keel build` runs |"
        self.assertEqual(m.blanks(row), [(1, "<fill: costs or risks>")])
        self.assertEqual(m.blanks("| A | `<fill: shown as code>` | b |"), [])
        for text in ("`a\n<fill: example>\nb`", "- `a\n  <fill: example>\n  b`",
                     "> `a\n> <fill: example>\n> b`", "`a\nI — <fill: example>\nb`",
                     "`a\n  Status: <fill: example>\nb`"):
            self.assertEqual(m.blanks(text), [], text)

    def test_option_boundaries(self):
        self.create()
        lines = self.filled()
        lines[7:9] = ["  - A — An unmatched `tick", "  - B — <fill: what it means> and another `tick"]
        self.doc.write_text("\n".join(lines))
        self.assertEqual(m.parse(self.doc.read_text())[1][0]["shape"], "new")
        self.assertEqual(m.blanks(self.doc.read_text()), [(9, "<fill: what it means>")])
        r = self.run_keel("lint", self.doc, "--strict")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("line 9: a scaffold blank left in", r.stdout)
        r = self.run_keel("line", self.doc)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "")
        self.assertIn("first on line 9", r.stderr)
        st = json.loads(self.run_keel("status", self.doc, "--json", "--no-fetch").stdout)
        self.assertEqual(st["verdict"], "blank")
        out = Path(T) / "blank-build.html"
        r = self.run_keel("build", self.doc, "--out", out)
        self.assertIn(": 0 decisions →", r.stdout)  # page_parts drew no card, so build counts none
        self.assertTrue(st["keel"][0].startswith("keel: proposed —"), st["keel"])
        page = m.build(self.doc.read_text(), self.doc.name, draw=False)
        self.assertNotIn('data-ss-id="D1"', page)
        self.assertNotIn('data-letter="A"', page)

    def test_bad_topic_writes_nothing(self):
        r = subprocess.run([sys.executable, str(B / "keel"), "choice", "bad-topic", "--topic", "x\udcffy"],
                           cwd=self.top, capture_output=True, text=True, timeout=20, errors="surrogateescape")
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("--topic is not valid UTF-8", r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertFalse(list((self.top / "docs").glob("bad-topic-*")) if (self.top / "docs").exists() else [])

    def test_yolo_and_embark_on_a_blank(self):
        self.create()
        lines = self.doc.read_text().split("\n")
        lines[6] = FILLED[7]
        self.doc.write_text("\n".join(lines))
        before = self.doc.read_text()
        for args in ((), ("--dnd",)):
            r = self.run_keel("yolo", self.doc, *args)
            self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
            self.assertIn("scaffold blank", r.stdout)
            self.assertEqual(self.doc.read_text(), before)
        self.filled()
        lines = self.doc.read_text().split("\n")
        lines[0] = "# <fill: the choice, as a question> — one choice (decision memo, %s)" % doc_date(self.doc.name)
        self.doc.write_text("\n".join(lines))
        self.git("add", "docs")
        self.git("commit", "-qm", "choice")
        self.assertEqual([(why, it["id"]) for why, it in m.embark_doc(self.doc)], [("a scaffold blank", "D1")])

    def test_status_count_waits_for_blanks(self):
        """A scaffold's Status says 0 of 1 while its item line is blank: lint does not compare the count, the stamp
        leaves the line alone, and the filled doc lints clean (the finish review: the stamp's 0 of 0 broke it)."""
        self.create()
        status = self.doc.read_text().split("\n")[4]
        r = self.run_keel("lint", self.doc)
        self.assertNotIn("decisions answered, derives", r.stdout + r.stderr)
        r = self.run_keel("status", "--stamp", self.doc)
        self.assertEqual(self.doc.read_text().split("\n")[4], status, r.stdout + r.stderr)
        self.assertIn("holds a scaffold blank", r.stdout)
        self.filled()
        r = self.run_keel("lint", self.doc)
        self.assertNotIn("decisions answered, derives", r.stdout + r.stderr)

    def test_merge_keeps_items(self):
        self.create()
        self.filled()
        text = self.doc.read_text() + "\nA later note quoting <fill: x> in prose.\n"
        self.assertTrue(m.blanks(text))
        _, res = m.merge(text, {"items": {"D1": "A"}})
        self.assertEqual(res["changed"], ["D1"], res)
        self.assertNotIn("D1", res.get("unknown", []))

    def test_set_line_refuses_first(self):
        date = DATE
        docs = self.top / "docs"
        docs.mkdir()
        comp = docs / ("topic-part-%s.md" % date)
        (docs / ("topic-%s.md" % date)).write_text(
            "# Topic (design, %s)\n\nStatus: proposed — 0 of 0 decisions answered\n\n"
            "Its part: [the part](topic-part-%s.md).\n" % (date, date))
        comp.write_text("# Topic, the part (design, %s)\n\nStatus: proposed — 0 of 0 decisions answered\n\n"
                        "<fill: the part's question>\n" % date)
        self.git("add", "docs")
        self.git("commit", "-qm", "set")
        self.assertIsNotNone(m.set_of(docs / ("topic-%s.md" % date)))
        r = self.run_keel("line", docs / ("topic-%s.md" % date))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(r.stdout, "")
        self.assertIn("topic-part-%s.md holds a scaffold blank" % date, r.stderr)
        self.assertFalse((Path(os.environ["MEMO_STATE_DIR"]) / "lookout-subs.json").exists())

    def test_unread_diff_holds(self):
        config = self.top / ".claude" / "workflow.json"
        config.parent.mkdir()
        config.write_text('{"records":["docs/"]}')
        self.git("add", ".")
        self.git("commit", "-qm", "workflow")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.create()
        self.git("add", "docs")
        self.git("commit", "-qm", "choice")
        self.assertIsNone(m.beside_code(self.top))
        self.git("checkout", "--orphan", "claude/unrelated")
        self.git("rm", "-rf", ".")
        (self.top / "README.md").write_text("# Unrelated history\n")
        self.git("add", ".")
        self.git("commit", "-qm", "unrelated")
        self.assertIn("the branch diff could not be read", m.beside_code(self.top))

    @unittest.skipUnless((B.parents[1] / "wharf" / "bin" / "agy-handoff").is_file(), "wharf is not installed")
    def test_the_antigravity_windows_keel_drafts_what_keel_reads(self):
        """The skill as wharf's `agy-handoff bind` writes it: its commands run here as it gives them."""
        wharf = SourceFileLoader("choice_agy", str(B.parents[1] / "wharf" / "bin" / "agy-handoff"))
        agy = module_from_spec(spec_from_loader(wharf.name, wharf))
        wharf.exec_module(agy)
        text = agy.rendered("keel", "keel", B.parents[2])
        self.assertRegex(text, r"\A---\nname: keel\ndescription: \S.*\n---\n")   # wharf's cases read it too, and a change to it alone runs these
        self.assertNotIn("@REGATTA@", text)
        spans = re.findall(r"`([^`\n]+)`", text)
        self.assertEqual(shlex.split(spans[1])[-1], str(B / "keel"))
        drafts = [x.split()[1] for x in spans if re.match(r"K [a-z]", x)]
        self.assertEqual(drafts, ["choice", "lint", "status", "parse", "choice"], "it runs no other verb")
        kept = re.search(r"the answers \((.*?), helm's", text, re.S).group(1)
        usage = self.run_keel("--help").stdout
        for verb in [*drafts, *re.findall(r"`(\w+)`", kept)]:
            self.assertRegex(usage, r"[{,]%s[,}]" % verb)

        def keel(verb):
            line = next(x for x in spans if x.startswith("K %s " % verb)).replace("K ", spans[1] + " ", 1).replace("<doc>", '"$1"')
            r = subprocess.run(["/bin/sh", "-c", line, "sh", str(self.doc)], cwd=self.top, capture_output=True, text=True, timeout=20)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            return r.stdout
        self.create()
        self.assertIn("<fill: ", self.doc.read_text(), "the blanks it tells of")
        self.filled()
        keel("lint")
        line = next(x for x in spans if x.startswith("- **D<n>"))
        for a, b in (("<n>", "2"), ("<question>", "Which colour?"), ("<why it comes up>", "two are ready")):
            line = line.replace(a, b)
        with open(self.doc, "a") as fh:
            fh.write("\n%s\n  - A — red\n  - B — blue\n\n  | | Gets | Costs or risks | Outcome when |\n  | --- | --- | --- | --- |\n"
                     "  | A | warmth | glare | at once |\n  | B | calm | gloom | at once |\n\n"
                     "  Reversible: yes\n\n  ➤ Recommended: B\n\n  ➤ Answer:\n" % line)
        keel("status")
        keel("lint")
        items = json.loads(keel("parse"))["items"]
        self.assertEqual([(i["id"], i["title"], i["options"], i["recommended"], i["answered"]) for i in items[1:]],
                         [("D2", "Which colour?", [["A", "red"], ["B", "blue"]], "B", False)])
        self.assertIn("0 of 2 decisions answered", self.doc.read_text())


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
