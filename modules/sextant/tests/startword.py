#!/usr/bin/env python3
"""Portable cases for sextant's start-word parser (`lib/startword.py`), `sparks drop`,
and start-word stamping in `bin/sparks`: scratch dirs and stubs only, any OS."""
import contextlib
import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

SEXTANT = Path(__file__).resolve().parents[1]
SPARKS = SEXTANT / "bin" / "sparks"
STARTWORD_BIN = SEXTANT / "lib" / "startword.py"

sys.path.insert(0, str(SEXTANT / "lib"))
import startword  # noqa: E402

NOW = datetime.datetime(2026, 12, 18, 14, 30)
PUB = (startword.DEFAULT_TEMPLATE,)
ALT = ("green light {when}",)


def p(text, tpl=PUB):
    return startword.parse(text, tpl, NOW)


class FoundTests(unittest.TestCase):
    def test_last_sentence(self):
        r = p("Add a dark mode toggle to the board's settings page. Cast off now.")
        self.assertEqual((r["found"], r["when"], r["place"], r["strength"]), (True, "now", "end", "clause"))
        self.assertEqual(r["rest"], "Add a dark mode toggle to the board's settings page")

    def test_first_sentence(self):
        r = p("Cast off now. Rename the fleet view's column from host to berth.")
        self.assertEqual((r["found"], r["when"], r["place"]), (True, "now", "start"))
        self.assertEqual(r["rest"], "Rename the fleet view's column from host to berth")

    def test_after_a_comma_and_case(self):
        self.assertEqual(p("add csv export to reports, CAST OFF NOW")["when"], "now")

    def test_whole_text(self):
        self.assertEqual(p("cast off now")["when"], "now")

    def test_public_default(self):
        r = startword.parse("Add CSV export to the reports view. Cast off now.", now=NOW)
        self.assertEqual((r["found"], r["when"], r["template"]), (True, "now", "cast off {when}"))

    def test_two_templates(self):
        r = p("Fix the typo on the pricing page. Green light now.", PUB + ALT)
        self.assertEqual(r["template"], "green light {when}")

    def test_russian_words_english_word(self):
        r = p("Добавь экспорт в CSV на страницу отчётов. Cast off now.")
        self.assertEqual((r["found"], r["rest"]), (True, "Добавь экспорт в CSV на страницу отчётов"))

    def test_russian_template(self):
        self.assertEqual(p("Добавь экспорт. Отдать швартовы now.", ("отдать швартовы {when}",))["when"], "now")


class WhenTests(unittest.TestCase):
    def test_reset(self):
        self.assertEqual(p("Port the suite. Cast off reset.")["when"], "reset")
        self.assertEqual(p("Port the suite. Cast off after the reset.")["when"], "reset")
        self.assertEqual(p("Port the suite. Cast off reset plus 30.")["when"], "reset+30")
        self.assertEqual(p("Port the suite. Cast off reset plus two hours.")["when"], "reset+120")

    def test_tomorrow(self):
        self.assertEqual(p("Port the suite. Cast off tomorrow.")["when"], "2026-12-19 09:00")
        self.assertEqual(p("Port the suite. Cast off tomorrow morning.")["when"], "2026-12-19 09:00")
        self.assertEqual(p("Port the suite. Cast off tomorrow at 7.")["when"], "2026-12-19 07:00")
        self.assertEqual(p("Port the suite. Cast off tomorrow at 7:30 p.m.")["when"], "2026-12-19 19:30")
        self.assertEqual(p("Port the suite, cast off tomorrow, at seven")["when"], "2026-12-19 07:00")

    def test_in_and_at(self):
        self.assertEqual(p("Port the suite. Cast off in 45 minutes.")["when"], "2026-12-18 15:15")
        self.assertEqual(p("Port the suite. Cast off in two hours.")["when"], "2026-12-18 16:30")
        self.assertEqual(p("Port the suite. Cast off at 9 pm.")["when"], "2026-12-18 21:00")
        self.assertEqual(p("Port the suite. Cast off at 9 am.")["when"], "2026-12-19 09:00")
        self.assertEqual(p("Port the suite. Cast off tonight.")["when"], "2026-12-18 22:00")

    def test_date(self):
        self.assertEqual(p("Port the suite. Cast off 2026-12-24 08:15.")["when"], "2026-12-24 08:15")
        self.assertEqual(p("Port the suite. Cast off 2026-12-24.")["when"], "2026-12-24 09:00")

    def test_year_before_1000_is_zero_padded(self):
        # glibc's %Y wrote year 1 as "1", which format_stamp then refused (the landing review).
        r = p("Port the suite. Cast off 0001-01-01.")
        self.assertEqual(r["when"], "0001-01-01 09:00")
        self.assertTrue(startword.is_normalized_when(r["when"]))
        startword.format_stamp(r["when"], r["strength"], "typed", "board")
        self.assertEqual(startword.parse_when("0999-05-05 07:00", NOW), "0999-05-05 07:00")

    def test_non_ascii_digits_never_raise(self):
        for text in ("Fix it. Cast off at \u00b2.", "Fix it. Cast off reset plus \u00b3.",
                     "Fix it. Cast off in \u2460 hours."):
            r = p(text)  # raised ValueError from int() before the fix
            if r["found"]:
                self.assertEqual(r["when"], "unparsed", text)
        self.assertIsNone(startword.parse_when("at \u00b2", NOW))

    def test_unparsed_is_kept_never_guessed(self):
        r = p("Port the suite. Cast off whenever the week has room.")
        self.assertEqual((r["found"], r["when"], r["rest"]), (True, "unparsed", "Port the suite. Cast off whenever the week has room."))
        self.assertEqual(p("Port the suite. Cast off 2026-13-40.")["when"], "unparsed")

    def test_exact_offsets_half_hour_oclock_and_overflow(self):
        r1 = p("Cast off in 30 minutes. Fix typo.")
        self.assertEqual((r1["found"], r1["when"], r1["rest"]), (True, "2026-12-18 15:00", "Fix typo"))
        r2 = p("Cast off reset plus 30. Rename the column.")
        self.assertEqual((r2["found"], r2["when"], r2["rest"]), (True, "reset+30", "Rename the column"))
        r3 = p("Cast off in 30 minutes. Add dark mode, and fix the header.")
        self.assertEqual((r3["found"], r3["when"], r3["rest"]), (True, "2026-12-18 15:00", "Add dark mode, and fix the header"))

        self.assertEqual(p("Add CSV export. Cast off in half hour.")["when"], "2026-12-18 15:00")
        self.assertEqual(p("Add CSV export. Cast off in half an hour.")["when"], "2026-12-18 15:00")
        self.assertEqual(p("Add CSV export. Cast off reset plus half hour.")["when"], "reset+30")
        self.assertEqual(p("Add CSV export. Cast off reset plus half an hour.")["when"], "reset+30")

        self.assertEqual(p("Add CSV export. Cast off reset plus 0.")["when"], "unparsed")
        self.assertIsNone(startword.parse_when("reset plus 0", NOW))
        self.assertEqual(p("Add CSV export. Cast off reset plus 30 days.")["when"], "unparsed")
        self.assertIsNone(startword.parse_when("reset plus 30 days", NOW))
        self.assertEqual(p("Add CSV export. Cast off in 0 minutes.")["when"], "unparsed")

        self.assertEqual(p("Add CSV export. Cast off at 7 o'clock.")["when"], "2026-12-19 07:00")
        self.assertEqual(p("Port the suite. Cast off in 9999999999 hours.")["when"], "unparsed")
        self.assertIsNone(startword.parse_when("in 9999999999 hours", NOW))

        # Articles and zero-hour 12h clocks never parse as times or bare offsets.
        for bad in (
            "Add CSV export. Cast off at a.",
            "Add CSV export. Cast off tomorrow at a.",
            "Add CSV export. Cast off at an.",
            "Add CSV export. Cast off at 0 pm.",
            "Add CSV export. Cast off at 0 am.",
            "Add CSV export. Cast off reset plus a.",
            "Add CSV export. Cast off at 9 half.",
        ):
            self.assertEqual(p(bad)["when"], "unparsed", msg=bad)
        for bad_w in ("at a", "tomorrow at a", "at 0 pm", "at 0 am", "reset plus a", "at 9 half"):
            self.assertIsNone(startword.parse_when(bad_w, NOW), msg=bad_w)

    def test_clock_colons_ampm_trailing_spaces_and_crlf(self):
        cases = [
            ("Port the suite cast off tomorrow at 7:30", ("2026-12-19 07:30", "trailing", "Port the suite")),
            ("Port the suite cast off at 7:30 pm", ("2026-12-18 19:30", "trailing", "Port the suite")),
            ("Port the suite cast off at 7 p.m.", ("2026-12-18 19:00", "trailing", "Port the suite")),
            ("Port the suite, cast off tomorrow, at 7:30 p.m.", ("2026-12-19 19:30", "clause", "Port the suite")),
            ("Cast off tomorrow, at 7:30 p.m., add CSV export.", ("2026-12-19 19:30", "clause", "add CSV export")),
            ("Cast off at 7:30 p.m. Add CSV export.", ("2026-12-18 19:30", "clause", "Add CSV export")),
            ("Add CSV export to reports cast off now. ", ("now", "trailing", "Add CSV export to reports")),
            ("Port the suite. Cast off tomorrow at 7:30 p.m. ", ("2026-12-19 19:30", "clause", "Port the suite")),
            ("Add CSV export cast off now.\r\n", ("now", "trailing", "Add CSV export")),
            ("Port the suite. Cast off tomorrow at 7:30 p.m.\r\n", ("2026-12-19 19:30", "clause", "Port the suite")),
            (" \nCast off tomorrow at 7:30 p.m., port the keel suite.", ("2026-12-19 19:30", "clause", "port the keel suite")),
            ("Add CSV export.\r\nCast off now.\r\n", ("now", "clause", "Add CSV export")),
        ]
        for text, expected in cases:
            r = p(text)
            self.assertEqual((r["found"], r["when"], r["strength"], r["rest"]), (True, *expected), msg=repr(text))
            if r["rest_span"] is not None:
                lo, hi = r["rest_span"]
                self.assertEqual(text[lo:hi], r["rest"], msg=repr(text))


class TrailingTests(unittest.TestCase):
    def test_run_on_is_trailing_and_cut(self):
        r = p("Add CSV export to the reports view cast off now.")
        self.assertEqual((r["found"], r["when"], r["strength"]), (True, "now", "trailing"))
        self.assertEqual(r["rest"], "Add CSV export to the reports view")

    def test_a_clause_is_the_stronger_reading(self):
        self.assertEqual(p("Add CSV export to the reports view. Cast off now.")["strength"], "clause")
        r = p("Cast off now. Add CSV export.")
        self.assertEqual((r["strength"], r["when"], r["place"], r["rest"]), ("clause", "now", "start", "Add CSV export"))
        r = p("Green light now. Add CSV export.", ALT)
        self.assertEqual((r["when"], r["place"], r["rest"]), ("now", "start", "Add CSV export"))

    def test_an_unparsed_hit_tries_the_other_templates(self):
        r = p("Green light pending. Cast off now.", ALT + PUB)
        self.assertEqual((r["when"], r["template"], r["rest"]), ("now", "cast off {when}", "Green light pending"))

    def test_a_start_time_over_a_comma_is_read_whole(self):
        r = p("Cast off tomorrow, at 7, port the keel suite to the Linux runner and fix the flaky cases.")
        self.assertEqual((r["when"], r["place"]), ("2026-12-19 07:00", "start"))
        self.assertTrue(r["rest"].startswith("port the keel suite"))

    def test_trailing_takes_a_known_time_only(self):
        self.assertEqual(p("Port the suite cast off tomorrow at 7")["when"], "2026-12-19 07:00")
        self.assertFalse(p("Remind everyone to cast off ballast")["found"])

    def test_strip_phrases_takes_every_start_word_and_no_idea(self):
        for text, want in (
                ("Add export. Cast off now. Then a chart.", "Add export. Then a chart."),
                ("# Export\n\nCast off now.\n- cast off tomorrow, at 7\nAdd export cast off tonight.", "# Export\n\n\n\nAdd export"),
                ("Add x. Cast off tomorrow. Morning. Reports go out", "Add x. Morning. Reports go out"),
                ("Cast off tomorrow\n1. Add export", "1. Add export"),
                ("Add x. Cast off \u2014 now.", "Add x."), ("Add x. Cast off: tomorrow, at 7. Then y.", "Add x. Then y."),
                ("Cast off tomorrow at 7.30 pm. Add chart", "Add chart"), ("Add x. Cast off tomorrow at 7. 30 rows.", "Add x. 30 rows."),
                ("Add x. Cast off. Now.", "Add x."), ("Cast off\nnow\nAdd x", "Add x"), ("Cast off. Now. Morning.", "Morning."),
                ("# Cast off\n\nNow, when I tap it nothing says so. Add a toast.", "# Cast off\n\nNow, when I tap it nothing says so. Add a toast."),
                ("# Cast off\n\nToday, x is slow.", "# Cast off\n\nToday, x is slow."),   # a title never joins the text below it
                ("# Cast off\n\n## Tomorrow\n\nShow the tides", "# Cast off\n\n## Tomorrow\n\nShow the tides"),
                ("# Cast off now\n\nAdd x", "Add x"), ("# Cast off: now\n\nAdd x", "Add x"), ("## Cast off \u2014 today\n\nAdd x", "Add x"),
                ("# Cast off:\nToday, x is slow.", "# Cast off:\nToday, x is slow."),
                ("Add x. [redacted: work \u00b7 r7f3ak] Cast off tomorrow at 7. Then y.", "Add x. [redacted: work \u00b7 r7f3ak] Then y."),
                ("[redacted: work \u00b7 r7f3ak] Keep it.", "[redacted: work \u00b7 r7f3ak] Keep it."),
                ("Cast off [redacted: work \u00b7 r7f3ak] now. x", "Cast off [redacted: work \u00b7 r7f3ak] now. x"),
                ("Cast off now", ""), ("Cast off the boat lines.", "Cast off the boat lines."),
                ("Let guests cast off now, then log it.", "Let guests cast off now, then log it."),
                ("Add export. Cast off whenever you like.", "Add export. Cast off whenever you like.")):
            with self.subTest(text=text):
                self.assertEqual([ln.rstrip() for ln in startword.strip_phrases(text, PUB, NOW).split("\n")], want.split("\n"))
        self.assertEqual(startword.strip_phrases("Add it. Green light now.", ALT, NOW), "Add it.")

    def test_not_after_a_determiner(self):
        self.assertFalse(p("Write a post arguing the green light now.", ALT)["found"])
        self.assertFalse(p("Tell the crew our green light now", ALT)["found"])

    def test_trailing_reads_the_alt_template_too(self):
        r = p("Add CSV export to the reports view green light now", ALT)
        self.assertEqual((r["strength"], r["rest"]), ("trailing", "Add CSV export to the reports view"))

    def test_trailing_preserves_offsets_across_unicode_casefold(self):
        # Dotted capital I lowercases to two codepoints; trailing match must keep exact source offsets.
        text = "İstanbul export cast off now"
        r = p(text)
        self.assertEqual((r["found"], r["strength"], r["when"], r["rest"]), (True, "trailing", "now", "İstanbul export"))
        lo, hi = r["rest_span"]
        self.assertEqual(text[lo:hi], "İstanbul export")


class NotFoundTests(unittest.TestCase):
    def test_prose_mid_sentence(self):
        self.assertFalse(p("I keep thinking we should cast off now for small teams to run on agents.")["found"])

    def test_prose_at_the_end_without_a_break(self):
        self.assertFalse(p("Write a post arguing the green light now.", ALT)["found"])

    def test_prose_opening(self):
        self.assertFalse(p("Cast off ballast for this one, so keep the page to a single screen.")["found"])

    def test_long_tail_is_the_idea(self):
        self.assertFalse(p("Notes. Cast off the thing every founder says they carry and never measure at all")["found"])

    def test_no_word(self):
        r = p("Draft a note about the harbor festival.")
        self.assertEqual((r["found"], r["rest"]), (False, "Draft a note about the harbor festival."))

    def test_wrong_template(self):
        self.assertFalse(p("Add CSV export. Green light now.", PUB)["found"])

    def test_empty_and_template_without_slot(self):
        self.assertFalse(p("")["found"])
        self.assertFalse(p("Do it. Go now.", ("go now",))["found"])

    def test_short_prose_openings_and_mid_clauses_not_misclassified(self):
        for prose, tpl in (
            ("Cast off ballast. Keep it light.", PUB),
            ("Cast off the old API, ship v2.", PUB),
            ("Improve the CLI. Cast off ballast. Ship it.", PUB),
            ("Green light pending. Ship it.", ALT),
        ):
            self.assertFalse(p(prose, tpl)["found"], msg=prose)

        # Genuine trailing start words after a prose opening or mid-text clause are not suppressed.
        for text, want_rest in (
            ("Cast off ballast. Fix it cast off now.", "Cast off ballast. Fix it"),
            ("Improve the CLI. Cast off ballast. Fix it cast off now.", "Improve the CLI. Cast off ballast. Fix it"),
            ("Cast off ballast. Ship cast off now.", "Cast off ballast. Ship"),
        ):
            r = p(text)
            self.assertEqual((r["found"], r["when"], r["strength"], r["rest"]), (True, "now", "trailing", want_rest), msg=text)

        # Full-text multi-clause valid start word still parses via start; closing comma-separated unparsed still asks.
        full = p("Cast off tomorrow, at 7.")
        self.assertEqual((full["found"], full["when"], full["place"], full["strength"], full["rest"]),
                         (True, "2026-12-19 07:00", "start", "clause", ""))
        comma_unparsed = p("Improve the CLI. Cast off whenever, please.")
        self.assertEqual((comma_unparsed["found"], comma_unparsed["when"], comma_unparsed["place"], comma_unparsed["strength"]),
                         (True, "unparsed", "end", "clause"))


class ConfigAndHelpersTests(unittest.TestCase):
    def test_validate_template_refuses_missing_when(self):
        self.assertEqual(startword.validate_template("  cast   off  {when} "), "cast off {when}")
        for bad in ("cast off", "{when}", "cast off {when} {when}", "cast off {when} extra", "", 123):
            with self.assertRaises(ValueError, msg=f"should refuse {bad!r}"):
                startword.validate_template(bad)

    def test_template_from_one_word_per_line(self):
        self.assertEqual(startword.template_from_lines(["green", "light", "{when}"]), "green light {when}")
        self.assertEqual(startword.template_from_lines(["cast off {when}"]), "cast off {when}")
        with self.assertRaises(ValueError):
            startword.template_from_lines(["green", "light"])
        with self.assertRaises(ValueError):
            startword.template_from_lines(["", "   "])

    def test_load_templates_config_states(self):
        class FakeCommon:
            def __init__(self, result):
                self._res = result

            def config_read(self, key):
                self.seen = key
                return self._res

        c_absent = FakeCommon((None, None))
        self.assertEqual(startword.load_templates(c_absent), ("cast off {when}",))
        self.assertEqual(c_absent.seen, "sextant/start-word")

        c_lines = FakeCommon((["green", "light", "{when}"], None))
        self.assertEqual(startword.load_templates(c_lines), ("green light {when}",))

        with self.assertRaises(ValueError):
            startword.load_templates(FakeCommon((["green", "light"], None)))
        with self.assertRaises(ValueError):
            startword.load_templates(FakeCommon((None, "permission denied")))

    def test_parse_when_and_stamps(self):
        self.assertEqual(startword.parse_when("now", NOW), "now")
        self.assertEqual(startword.parse_when("reset", NOW), "reset")
        self.assertEqual(startword.parse_when("reset+45", NOW), "reset+45")
        self.assertEqual(startword.parse_when("reset plus 30", NOW), "reset+30")
        self.assertEqual(startword.parse_when("tomorrow at 7", NOW), "2026-12-19 07:00")
        self.assertIsNone(startword.parse_when("whenever", NOW))
        self.assertIsNone(startword.parse_when("reset+0", NOW))

        raw = startword.format_stamp("2026-12-19 07:00", "clause", "typed", "board")
        self.assertEqual(
            startword.parse_stamp(raw),
            {"when": "2026-12-19 07:00", "strength": "clause", "mode": "typed", "road": "board"},
        )
        self.assertIsNone(startword.parse_stamp("not-json"))
        self.assertIsNone(startword.parse_stamp('{"when": "now", "strength": "bogus", "mode": "typed", "road": "board"}'))
        self.assertIsNone(startword.parse_stamp('{"when": "tomorrow", "strength": "clause", "mode": "typed", "road": "board"}'))
        self.assertEqual(
            startword.parse_stamp('{"when": "unparsed", "strength": "clause", "mode": "typed", "road": "board"}'),
            {"when": "unparsed", "strength": "clause", "mode": "typed", "road": "board"},
        )
        with self.assertRaises(ValueError):
            startword.format_stamp("now", "clause", "typed", "bad road!")
        with self.assertRaises(ValueError):
            startword.format_stamp("tomorrow", "clause", "typed", "board")

    def test_cli_refuses_template_without_when(self):
        r = subprocess.run(
            [sys.executable, str(STARTWORD_BIN), "--template", "cast off"],
            input="Add CSV export. Cast off now.\n",
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(r.returncode, 2)
        self.assertIn("{when}", r.stderr)

        ok = subprocess.run(
            [sys.executable, str(STARTWORD_BIN), "--now", "2026-12-18 14:30"],
            input="Add CSV export. Cast off now.\n",
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(ok.returncode, 0, ok.stderr)
        data = json.loads(ok.stdout)
        self.assertEqual((data["found"], data["when"], data["template"]), (True, "now", "cast off {when}"))


class SparksDropAndStampTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for name in ("in", "out", "archive", "cfg/sextant", "user", "bin"):
            (self.root / name).mkdir(parents=True, exist_ok=True)
        self.config = self.root / "sparks.json"
        self.log = self.root / "sparks.log"
        self.capture = self.root / "capture"
        self.capture.mkdir()
        self.model = self.root / "model.bin"
        self.model.write_bytes(b"stub-model")

        # Clean env: unset unattended, weekly, dispatch, gate and sparks markers so attended behavior is real.
        self.env = {
            k: v for k, v in os.environ.items()
            if not k.startswith(("SPARKS_", "REGATTA_", "CLAUDE", "GATE_", "DISPATCH_"))
            and k not in ("AUTOFINISH_CALLER_UNATTENDED", "WEEKLY_RUN", "WHISPER_BIN", "WHISPER_MODEL", "CLAUDE_BIN")
        }
        table = self.root / "models.json"
        table.write_text(json.dumps({
            "defaults": {"claude": {"model": "opus"}},
            "sites": {
                "sparks.shape": {"kind": "generate", "provider": "claude", "model": "haiku"},
                "sparks.route": {"kind": "generate", "provider": "claude", "model": "haiku"},
            },
        }), encoding="utf-8")

        self._write_stub(
            self.root / "bin" / "afconvert",
            "#!/bin/sh\n"
            "# copy last-but-one arg to last arg\n"
            "prev=''\n"
            "for a in \"$@\"; do prev2=\"$prev\"; prev=\"$a\"; done\n"
            "cp \"$prev2\" \"$prev\"\n",
        )
        self._write_stub(
            self.root / "bin" / "whisper",
            "#!/bin/sh\n"
            "cat \"$SPARKS_TEST_WHISPER\"\n",
        )
        self._write_stub(
            self.root / "bin" / "claude",
            "#!/usr/bin/env python3\n"
            "import os, sys\n"
            "from pathlib import Path\n"
            "cap = Path(os.environ['SPARKS_TEST_CAP'])\n"
            "prompt = sys.argv[sys.argv.index('-p') + 1] if '-p' in sys.argv else ''\n"
            "(cap / 'prompt.txt').write_text(prompt, encoding='utf-8')\n"
            "print(Path(os.environ['SPARKS_TEST_REPLY']).read_text(encoding='utf-8'))\n",
        )

        self.whisper_file = self.capture / "whisper.txt"
        self.whisper_file.write_text("Add CSV export to the reports view. Cast off now.\n", encoding="utf-8")
        self.reply_file = self.capture / "reply.md"
        self.reply_file.write_text(
            "# CSV export for reports\n\n"
            "## Summary\nAdd CSV export.\n\n"
            "## Topics\n"
            "### Add CSV export\n"
            "Tags: board, export\n"
            "Add CSV export to the reports view.\n",
            encoding="utf-8",
        )

        self.env.update(
            HOME=str(self.root / "user"),
            REGATTA_CONFIG=str(self.root / "cfg"),
            SPARKS_CONFIG=str(self.config),
            SPARKS_COMMIT="0",
            SPARKS_ACCOUNT="",
            GATE_TABLE=str(table),
            PATH=f"{self.root / 'bin'}:{os.environ.get('PATH', '')}",
            WHISPER_BIN=str(self.root / "bin" / "whisper"),
            WHISPER_MODEL=str(self.model),
            CLAUDE_BIN=str(self.root / "bin" / "claude"),
            SPARKS_TEST_CAP=str(self.capture),
            SPARKS_TEST_WHISPER=str(self.whisper_file),
            SPARKS_TEST_REPLY=str(self.reply_file),
            PYTHONDONTWRITEBYTECODE="1",
        )

        self.cfg = {
            "inbox": str(self.root / "in"),
            "notes": str(self.root / "out"),
            "archive": str(self.root / "archive"),
            "state": str(self.root / "state.json"),
            "log": str(self.log),
            "split": "topics",
            "commit": False,
        }

    @staticmethod
    def _write_stub(path, content):
        path.write_text(content, encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    def write_cfg(self, cfg=None, path=None):
        target = path or self.config
        target.write_text(json.dumps(self.cfg if cfg is None else cfg), encoding="utf-8")

    def run_sparks(self, *args, env_extra=None, stdin_text=None):
        env = dict(self.env)
        if env_extra:
            env.update(env_extra)
        return subprocess.run(
            [sys.executable, str(SPARKS), *args],
            env=env,
            input=stdin_text,
            capture_output=True,
            text=True,
            timeout=30,
        )

    def _read_single_note(self):
        notes = sorted((self.root / "out").glob("*.md"))
        self.assertEqual(len(notes), 1, [n.name for n in notes])
        return notes[0].read_text(encoding="utf-8")

    @staticmethod
    def _parse_front(text):
        fm = {}
        body = text.split("---\n", 2)[1]
        for line in body.splitlines():
            k, sep, v = line.partition(":")
            if sep:
                fm[k.strip()] = v.strip()
        return fm

    def test_drop_text_atomic_and_stamps_start_cutting_clause(self):
        self.write_cfg()
        r = self.run_sparks("drop", "--text", "Add CSV export to reports. Cast off now.", "--source", "board", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        dropped = json.loads(r.stdout)
        dest = Path(dropped["path"])
        self.assertTrue(dest.is_file())
        self.assertEqual(dropped["source"], "board")
        self.assertEqual(list((self.root / "in").glob(".*.part")), [])
        meta = dest.with_name(f".{dest.name}.drop.json")
        self.assertTrue(meta.is_file())

        p_res = self.run_sparks()
        self.assertEqual(p_res.returncode, 0, p_res.stderr)
        prompt = (self.capture / "prompt.txt").read_text(encoding="utf-8")
        self.assertIn("Add CSV export to reports", prompt)
        self.assertNotIn("Cast off", prompt)
        self.assertNotIn("cast off", prompt.lower())

        fm = self._parse_front(self._read_single_note())
        self.assertEqual(
            startword.parse_stamp(fm.get("start")),
            {"when": "now", "strength": "clause", "mode": "typed", "road": "board"},
        )
        self.assertFalse(meta.exists())

    def test_an_editors_text_alone_names_the_host_and_the_path_it_was_dropped_at(self):
        self.write_cfg()
        real = self.root / "in"
        real.rename(self.root / "real-in")
        real.symlink_to(self.root / "real-in")
        wav = self.root / "sample.wav"
        wav.write_bytes(b"RIFF0000WAVEfmt ")

        def meta(*args, **env):
            r = self.run_sparks("drop", *args, "--json", env_extra=env)
            self.assertEqual(r.returncode, 0, r.stderr)
            dest = Path(json.loads(r.stdout)["path"])
            self.assertNotIn("host", json.loads(r.stdout))
            return dest, json.loads(startword.drop_meta_path(dest).read_text(encoding="utf-8"))

        dest, got = meta("--text", "Add CSV export.", "--source", "editor")
        self.assertEqual(set(got), {"source", "host", "path_sha256"})
        self.assertRegex(got["host"], r"\A[a-z0-9][a-z0-9-]*\Z")
        self.assertEqual(got["path_sha256"], hashlib.sha256(str(dest.resolve()).encode()).hexdigest())
        self.assertEqual(startword.read_drop_meta(dest), dict(got, start=None))
        for road in ("room", "board", "board_log", "cli"):
            self.assertEqual(meta("--text", "From deskbox.", "--source", road)[1], {"source": road})
        self.assertEqual(meta("--text", "Add CSV export.", "--source", "editor", CLAUDE_UNATTENDED="1")[1], {"source": "unattended"})
        self.assertEqual(meta("--audio", str(wav), "--source", "editor")[1], {"source": "editor"})
        self.assertEqual(startword.typed_on("editor", "Desk Box", dest), {})
        asked = []
        for road, text in (("board", True), ("editor", False), ("editor", True)):
            args = ["--text", "Add CSV export."] if text else ["--audio", str(wav)]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(startword.run_drop([*args, "--source", road], self.config, self.cfg, (".wav",), None,
                                                    lambda road=road, text=text: asked.append((road, text)) or "deskbox"), 0)
        self.assertEqual(asked, [("editor", True)])
        self.assertEqual(startword.typed_on("editor", None, dest), {})

    def test_drop_text_stdin_and_literal_help_and_dry_run(self):
        self.write_cfg()
        h = self.run_sparks("drop", "--help")
        self.assertEqual(h.returncode, 0)
        self.assertIn("sparks drop", h.stdout)

        dry = self.run_sparks("drop", "--text", "Idea in dry run", "--source", "editor", "--start", "reset", "--dry-run")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("would drop", dry.stdout)
        self.assertEqual(list((self.root / "in").iterdir()), [])

        st = self.run_sparks("drop", "--text", "--source", "editor", stdin_text="Pipe an idea. Cast off reset.\n")
        self.assertEqual(st.returncode, 0, st.stderr)
        self.assertTrue(Path(st.stdout.strip()).is_file())

        lit = self.run_sparks("drop", "--text=--help", "--dry-run")
        self.assertEqual(lit.returncode, 0, lit.stderr)
        self.assertIn("would drop", lit.stdout)

    def test_drop_text_refused_into_audio_only_inbox_but_audio_allowed(self):
        audio_cfg = dict(self.cfg)
        audio_cfg.pop("split")
        self.write_cfg(audio_cfg)

        bad = self.run_sparks("drop", "--text", "Add CSV export.")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("audio only", bad.stderr)
        self.assertEqual(list((self.root / "in").iterdir()), [])

        wav = self.root / "sample.wav"
        wav.write_bytes(b"RIFF0000WAVEfmt ")
        ok = self.run_sparks("drop", "--audio", str(wav), "--source", "board")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        dest = Path(ok.stdout.strip())
        self.assertTrue(dest.is_file())
        self.assertEqual(dest.read_bytes(), wav.read_bytes())

        # written: true (without split) accepts --text too.
        written_cfg = dict(audio_cfg, written=True)
        self.write_cfg(written_cfg)
        ok_txt = self.run_sparks("drop", "--text", "Meeting note text.", "--source", "cli")
        self.assertEqual(ok_txt.returncode, 0, ok_txt.stderr)
        self.assertTrue(Path(ok_txt.stdout.strip()).is_file())

        # Audio validation and invalid --start refusals.
        empty_wav = self.root / "empty.wav"
        empty_wav.write_bytes(b"")
        self.assertEqual(self.run_sparks("drop", "--audio", str(empty_wav)).returncode, 2)
        self.assertEqual(self.run_sparks("drop", "--audio", str(self.root / "missing.wav")).returncode, 2)
        bad_ext = self.root / "note.pdf"
        bad_ext.write_bytes(b"%PDF")
        self.assertEqual(self.run_sparks("drop", "--audio", str(bad_ext)).returncode, 2)
        self.assertEqual(self.run_sparks("drop", "--text", "Hi", "--start", "whenever").returncode, 2)

    def test_drop_discovers_ideas_config_via_also_and_prefers_starts(self):
        ideas_in_shared = self.root / "in-shared"
        ideas_in_own = self.root / "in-own"
        ideas_in_shared.mkdir()
        ideas_in_own.mkdir()
        shared_cfg = self.root / "ideas-shared.json"
        own_cfg = self.root / "ideas-own.json"
        self.write_cfg({**self.cfg, "inbox": str(ideas_in_shared)}, shared_cfg)
        self.write_cfg({**self.cfg, "inbox": str(ideas_in_own), "starts": True}, own_cfg)
        root_cfg = dict(self.cfg)
        root_cfg.pop("split")
        root_cfg["also"] = ["ideas-shared.json", "ideas-own.json"]
        self.write_cfg(root_cfg)

        r = self.run_sparks("drop", "--text", "Check discovery.", "--source", "board")
        self.assertEqual(r.returncode, 0, r.stderr)
        dest = Path(r.stdout.strip())
        self.assertEqual(dest.parent, ideas_in_own)

        # Without SPARKS_CONFIG, sextant.json beside default sparks.json is discovered too.
        (self.root / "cfg" / "sextant" / "sparks.json").write_text(
            json.dumps({**{k: v for k, v in self.cfg.items() if k != "split"}}), encoding="utf-8"
        )
        (self.root / "cfg" / "sextant" / "sextant.json").write_text(
            json.dumps({"also": [str(shared_cfg)]}), encoding="utf-8"
        )
        env_no_cfg = {k: v for k, v in self.env.items() if k != "SPARKS_CONFIG"}
        r_def = subprocess.run(
            [sys.executable, str(SPARKS), "drop", "--text", "Default config discovery.", "--source", "board"],
            env=env_no_cfg, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r_def.returncode, 0, r_def.stderr)
        self.assertEqual(Path(r_def.stdout.strip()).parent, ideas_in_shared)

    def test_unattended_drop_forces_unattended_road_regardless_of_source(self):
        self.write_cfg()
        markers = [
            ("REGATTA_UNATTENDED", "dispatch"),
            ("CLAUDE_UNATTENDED", "dispatch"),
            ("AUTOFINISH_CALLER_UNATTENDED", "1"),
            ("WEEKLY_RUN", "sextant"),
            ("CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "1"),
            ("CLAUDE_CODE_SESSION_ATTENDED", "0"),
        ]
        for var, val in markers:
            for f in (self.root / "in").iterdir():
                f.unlink()
            for f in (self.root / "out").iterdir():
                f.unlink()
            for f in (self.root / "archive").iterdir():
                f.unlink()
            (self.root / "state.json").unlink(missing_ok=True)
            r = self.run_sparks(
                "drop", "--text", f"Idea for {var}. Cast off now.", "--source", "board", "--json",
                env_extra={var: val},
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(json.loads(r.stdout)["source"], "unattended", msg=var)
            p_res = self.run_sparks()
            self.assertEqual(p_res.returncode, 0, p_res.stderr)
            fm = self._parse_front(self._read_single_note())
            self.assertEqual(startword.parse_stamp(fm.get("start"))["road"], "unattended", msg=var)

    def test_drop_invalid_utf8_overflow_and_bad_config_exit_nonzero(self):
        self.write_cfg()
        ov = self.run_sparks("drop", "--text", "Add feature.", "--start", "in 9999999999 hours", "--dry-run")
        self.assertEqual(ov.returncode, 2)
        self.assertEqual(ov.stdout, "")
        self.assertIn("unrecognized --start", ov.stderr)

        bad_stdin = subprocess.run(
            [sys.executable, str(SPARKS), "drop", "--text", "-"],
            env=self.env, input=b"\xff\xfe", capture_output=True, timeout=15,
        )
        self.assertEqual(bad_stdin.returncode, 2)
        self.assertEqual(bad_stdin.stdout, b"")
        self.assertIn(b"UTF-8", bad_stdin.stderr)

        bad_argv = subprocess.run(
            [sys.executable.encode(), str(SPARKS).encode(), b"drop", b"--text", b"bad\xffbytes"],
            env=self.env, capture_output=True, timeout=15,
        )
        self.assertEqual(bad_argv.returncode, 2)
        self.assertEqual(bad_argv.stdout, b"")
        self.assertIn(b"UTF-8", bad_argv.stderr)
        self.assertEqual(list((self.root / "in").iterdir()), [])

        bad_cfg = self.root / "bad-inbox.json"
        bad_cfg.write_text(json.dumps({"inbox": 123, "split": "topics"}), encoding="utf-8")
        r_cfg = self.run_sparks("drop", "--text", "Add feature.", "--config", str(bad_cfg))
        self.assertEqual(r_cfg.returncode, 2)
        self.assertEqual(r_cfg.stdout, "")
        self.assertIn("no inbox", r_cfg.stderr)

        torn_cfg = self.root / "torn-inbox.json"
        torn_cfg.write_text("{not-json", encoding="utf-8")
        r_torn = self.run_sparks("drop", "--text", "Add feature.", "--config", str(torn_cfg))
        self.assertEqual(r_torn.returncode, 2)
        self.assertEqual(r_torn.stdout, "")
        self.assertIn("cannot read config", r_torn.stderr)

        # NUL bytes in --config or --audio fail closed with exit 2.
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf):
            self.assertEqual(startword.run_drop(["--text", "Hi", "--config", "a\0b"], self.config, self.cfg, (".wav",), None), 2)
            self.assertEqual(startword.run_drop(["--audio", "a\0b.wav"], self.config, self.cfg, (".wav",), None), 2)
        self.assertIn("invalid --config path", buf.getvalue())
        self.assertIn("invalid audio path", buf.getvalue())

    def test_drop_handles_symlink_loop_in_sibling_and_explicit_config(self):
        sextant_cfg_dir = self.root / "cfg" / "sextant"
        (sextant_cfg_dir / "sparks.json").write_text(json.dumps(self.cfg), encoding="utf-8")
        loop_a = sextant_cfg_dir / "sextant.json"
        loop_b = sextant_cfg_dir / "sextant-loop.json"
        os.symlink(loop_b, loop_a)
        os.symlink(loop_a, loop_b)

        env_no_cfg = {k: v for k, v in self.env.items() if k != "SPARKS_CONFIG"}
        ok = subprocess.run(
            [sys.executable, str(SPARKS), "drop", "--text", "Add feature.", "--dry-run"],
            env=env_no_cfg, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertIn(str(self.root / "in"), ok.stdout)

        bad = self.run_sparks("drop", "--text", "Add feature.", "--config", str(loop_a), "--dry-run")
        self.assertEqual(bad.returncode, 2)
        self.assertEqual(bad.stdout, "")
        self.assertIn("cannot read config", bad.stderr)

        # Also exercise RuntimeError from Path.resolve() directly (Python 3.9-3.12 symlink loop behavior).
        orig_resolve = Path.resolve

        def fake_resolve(path_self, strict=False):
            if path_self == loop_a:
                raise RuntimeError(f"Symlink loop from {path_self!r}")
            return orig_resolve(path_self, strict=strict)

        Path.resolve = fake_resolve
        try:
            target, err = startword._resolve_drop_target(sextant_cfg_dir / "sparks.json", self.cfg, config_override=None)
            self.assertIsNone(err)
            self.assertEqual(target["inbox"], self.root / "in")
            target_bad, err_bad = startword._resolve_drop_target(
                sextant_cfg_dir / "sparks.json", self.cfg, config_override=str(loop_a)
            )
            self.assertIsNone(target_bad)
            self.assertIn("cannot read config", err_bad)
        finally:
            Path.resolve = orig_resolve

    def test_redactions_show_and_release_preserve_context_and_start(self):
        red_cfg = dict(self.cfg, redact_approved={"typesafe": "owner ok"})
        self.write_cfg(red_cfg)
        self.reply_file.write_text(
            "# Metrics dashboard\n\n"
            "## Summary\nBuild a metrics dashboard.\n\n"
            "## Topics\n"
            "### Metrics dashboard\n"
            "Tags: metrics\n"
            "Build a metrics dashboard and show weekly trends.\n",
            encoding="utf-8",
        )
        body = "Build a metrics dashboard.\nCall me at 0123456789 tomorrow.\nShow weekly trends.\nCast off now.\n"
        d_res = self.run_sparks("drop", "--text", body, "--source", "board", "--json")
        self.assertEqual(d_res.returncode, 0, d_res.stderr)
        dropped = Path(json.loads(d_res.stdout)["path"])

        script = (
            "import contextlib, importlib.machinery, importlib.util, io, json, sys\n"
            "from pathlib import Path\n"
            "sparks_p, red_p, dropped_p = sys.argv[1], sys.argv[2], Path(sys.argv[3])\n"
            "def load(name, path):\n"
            "    ld = importlib.machinery.SourceFileLoader(name, path)\n"
            "    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, ld))\n"
            "    sys.modules[name] = mod\n"
            "    ld.exec_module(mod)\n"
            "    return mod\n"
            "sp = load('sparks_red_t', sparks_p)\n"
            "def stub_classify(items):\n"
            "    out = {k: {'category': 'secret', 'p': 0.99, 'by': 'regex'} for k, v in items.items() if sp.secret_spans(v)}\n"
            "    return out, 0.0\n"
            "sp.classify_sentences = stub_classify\n"
            "state = {}\n"
            "line = sp.process(dropped_p, state)\n"
            "assert line and line.startswith('✓'), line\n"
            "red = load('redactions_t', red_p)\n"
            "recs = red.records([sp])\n"
            "assert len(recs) == 1, recs\n"
            "rec = recs[0]\n"
            "buf = io.StringIO()\n"
            "with contextlib.redirect_stdout(buf):\n"
            "    rc_show = red.cmd_show(recs, rec.audio)\n"
            "show_out = buf.getvalue()\n"
            "assert rc_show == 0, (rc_show, show_out)\n"
            "assert 'no verbatim transcript' not in show_out, show_out\n"
            "assert 'Build a metrics dashboard.' in show_out, show_out\n"
            "assert 'Show weekly trends' in show_out, show_out\n"
            "rid = next(iter(rec.data['ids']))\n"
            "buf2 = io.StringIO()\n"
            "with contextlib.redirect_stdout(buf2):\n"
            "    rc_rel = red.cmd_release(recs, [rid], force=False, dry=False)\n"
            "assert rc_rel == 0, (rc_rel, buf2.getvalue())\n"
            "notes = sorted(sp.OUT.glob('*.md'))\n"
            "assert len(notes) == 1\n"
            "fm, _ = sp.front(notes[0].read_text(encoding='utf-8'))\n"
            "print(json.dumps(sp.startword.parse_stamp(fm.get('start'))))\n"
        )
        r = subprocess.run(
            [sys.executable, "-c", script, str(SPARKS), str(SEXTANT / "bin" / "redactions"), str(dropped)],
            env=self.env, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertEqual(
            json.loads(r.stdout.strip().splitlines()[-1]),
            {"when": "now", "strength": "clause", "mode": "typed", "road": "board"},
        )

        # Audio recording with leading whitespace in Whisper output + redaction + start word.
        for f in (self.root / "out").iterdir():
            f.unlink()
        for f in (self.root / "archive").iterdir():
            f.unlink()
        (self.root / "state.json").unlink(missing_ok=True)
        audio_cfg = dict(red_cfg, transcript="archive", starts=True)
        self.write_cfg(audio_cfg)
        self.whisper_file.write_text(
            "  Build a metrics dashboard. Call me at 0123456789 tomorrow. Show weekly trends. Cast off now.\n",
            encoding="utf-8",
        )
        src_wav = self.root / "voice-red.wav"
        src_wav.write_bytes(b"RIFF0000WAVEfmt red-audio")
        d_aud = self.run_sparks("drop", "--audio", str(src_wav), "--source", "board", "--json")
        self.assertEqual(d_aud.returncode, 0, d_aud.stderr)
        dropped_aud = Path(json.loads(d_aud.stdout)["path"])
        r_aud = subprocess.run(
            [sys.executable, "-c", script, str(SPARKS), str(SEXTANT / "bin" / "redactions"), str(dropped_aud)],
            env=self.env, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(r_aud.returncode, 0, r_aud.stderr + r_aud.stdout)
        self.assertEqual(
            json.loads(r_aud.stdout.strip().splitlines()[-1]),
            {"when": "now", "strength": "clause", "mode": "spoken", "road": "board"},
        )

    def test_one_word_per_line_config_and_invalid_template_refused(self):
        self.write_cfg()
        (self.root / "cfg" / "sextant" / "start-word").write_text("green\nlight\n{when}\n", encoding="utf-8")

        # Default template does not match once config sets a different template.
        (self.root / "in" / "01.txt").write_text("First idea. Cast off now.\n", encoding="utf-8")
        self.assertEqual(self.run_sparks().returncode, 0)
        fm1 = self._parse_front(self._read_single_note())
        self.assertNotIn("start", fm1)

        # Configured one-word-per-line template matches and cuts.
        for f in (self.root / "out").iterdir():
            f.unlink()
        r = self.run_sparks("drop", "--text", "Second idea. Green light reset.", "--source", "editor")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.run_sparks().returncode, 0)
        prompt = (self.capture / "prompt.txt").read_text(encoding="utf-8")
        self.assertNotIn("Green light", prompt)
        fm2 = self._parse_front(self._read_single_note())
        self.assertEqual(
            startword.parse_stamp(fm2.get("start")),
            {"when": "reset", "strength": "clause", "mode": "typed", "road": "editor"},
        )

        # Invalid template without {when} fails closed: warns and stamps nothing.
        for f in (self.root / "out").iterdir():
            f.unlink()
        (self.root / "cfg" / "sextant" / "start-word").write_text("green\nlight\n", encoding="utf-8")
        (self.root / "in" / "03.txt").write_text("Third idea. Green light now.\n", encoding="utf-8")
        res = self.run_sparks()
        self.assertEqual(res.returncode, 0)
        self.assertIn("start-word config refused", res.stderr)
        fm3 = self._parse_front(self._read_single_note())
        self.assertNotIn("start", fm3)

    def test_several_note_memo_stamps_none(self):
        self.cfg["starts"] = True
        self.write_cfg()
        self.reply_file.write_text(
            "# Two ideas\n\n"
            "## Summary\nTwo separate ideas.\n\n"
            "## Topics\n"
            "### First idea\nTags: one\nBody of first.\n\n"
            "### Second idea\nTags: two\nBody of second.\n",
            encoding="utf-8",
        )
        wav = self.root / "in" / "multi.wav"
        wav.write_bytes(b"RIFF0000WAVEfmt multi")
        res = self.run_sparks()
        self.assertEqual(res.returncode, 0, res.stderr)
        notes = sorted((self.root / "out").glob("*.md"))
        self.assertEqual(len(notes), 2)
        for n in notes:
            fm = self._parse_front(n.read_text(encoding="utf-8"))
            self.assertNotIn("start", fm)

    def test_memo_opted_in_vs_not_opted_in_and_spoken_drop(self):
        # 1. Inbox has NOT opted in ("starts" absent): road is `inbox`, never `memo`.
        self.write_cfg()
        (self.root / "in" / "unopted.wav").write_bytes(b"RIFF0000WAVEfmt unopted")
        self.assertEqual(self.run_sparks().returncode, 0)
        fm1 = self._parse_front(self._read_single_note())
        self.assertEqual(
            startword.parse_stamp(fm1.get("start")),
            {"when": "now", "strength": "clause", "mode": "spoken", "road": "inbox"},
        )

        # 2. Inbox opts in ("starts": true): road is `memo`.
        for f in (self.root / "out").iterdir():
            f.unlink()
        self.cfg["starts"] = True
        self.write_cfg()
        (self.root / "in" / "opted.wav").write_bytes(b"RIFF0000WAVEfmt opted")
        self.assertEqual(self.run_sparks().returncode, 0)
        fm2 = self._parse_front(self._read_single_note())
        self.assertEqual(
            startword.parse_stamp(fm2.get("start")),
            {"when": "now", "strength": "clause", "mode": "spoken", "road": "memo"},
        )

        # 3. Spoken drop via `sparks drop --audio --source board`: mode spoken, road board.
        for f in (self.root / "out").iterdir():
            f.unlink()
        src = self.root / "rec.wav"
        src.write_bytes(b"RIFF0000WAVEfmt board-rec")
        d_res = self.run_sparks("drop", "--audio", str(src), "--source", "board")
        self.assertEqual(d_res.returncode, 0, d_res.stderr)
        self.assertEqual(self.run_sparks().returncode, 0)
        fm3 = self._parse_front(self._read_single_note())
        self.assertEqual(
            startword.parse_stamp(fm3.get("start")),
            {"when": "now", "strength": "clause", "mode": "spoken", "road": "board"},
        )

    def test_explicit_start_flag_trailing_and_acts_carry_start(self):
        self.write_cfg()
        r = self.run_sparks("drop", "--text", "Build the metrics view.", "--source", "board", "--start", "reset+30")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.run_sparks().returncode, 0)
        fm = self._parse_front(self._read_single_note())
        self.assertEqual(
            startword.parse_stamp(fm.get("start")),
            {"when": "reset+30", "strength": "clause", "mode": "typed", "road": "board"},
        )

        # `sparks acts` includes `start` on stamped notes.
        acts_res = self.run_sparks("acts")
        self.assertEqual(acts_res.returncode, 0, acts_res.stderr)
        items = json.loads(acts_res.stdout)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["start"], {"when": "reset+30", "strength": "clause", "mode": "typed", "road": "board"})

        # Trailing start word stamps strength=trailing and cuts it from shaping.
        for f in (self.root / "out").iterdir():
            f.unlink()
        r2 = self.run_sparks("drop", "--text", "Add export button cast off now", "--source", "room")
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertEqual(self.run_sparks().returncode, 0)
        fm2 = self._parse_front(self._read_single_note())
        self.assertEqual(
            startword.parse_stamp(fm2.get("start")),
            {"when": "now", "strength": "trailing", "mode": "typed", "road": "room"},
        )

        # Unparsed <when> keeps text uncut and stamps when=unparsed.
        for f in (self.root / "out").iterdir():
            f.unlink()
        r3 = self.run_sparks("drop", "--text", "Add export button. Cast off whenever.", "--source", "board")
        self.assertEqual(r3.returncode, 0, r3.stderr)
        self.assertEqual(self.run_sparks().returncode, 0)
        self.assertIn("Cast off whenever", (self.capture / "prompt.txt").read_text(encoding="utf-8"))
        fm3 = self._parse_front(self._read_single_note())
        self.assertEqual(
            startword.parse_stamp(fm3.get("start")),
            {"when": "unparsed", "strength": "clause", "mode": "typed", "road": "board"},
        )

    def test_drop_refuses_memo_source_when_unopted_and_malformed_sidecar_fails_closed(self):
        self.write_cfg()
        bad = self.run_sparks("drop", "--text", "Try memo road.", "--source", "memo")
        self.assertEqual(bad.returncode, 2)
        self.assertIn("starts", bad.stderr)

        note_in = self.root / "in" / "corrupt.txt"
        note_in.write_text("Corrupt sidecar idea. Cast off now.\n", encoding="utf-8")
        note_in.with_name(f".{note_in.name}.drop.json").write_text("{broken", encoding="utf-8")
        self.assertEqual(self.run_sparks().returncode, 0)
        fm = self._parse_front(self._read_single_note())
        self.assertEqual(startword.parse_stamp(fm.get("start"))["road"], "unattended")

        for f in (self.root / "out").iterdir():
            f.unlink()
        target_json = self.root / "real-sidecar.json"
        target_json.write_text('{"source": "board"}\n', encoding="utf-8")
        link_in = self.root / "in" / "linked.txt"
        link_in.write_text("Symlinked sidecar idea. Cast off now.\n", encoding="utf-8")
        os.symlink(target_json, link_in.with_name(f".{link_in.name}.drop.json"))
        self.assertEqual(self.run_sparks().returncode, 0)
        fm_link = self._parse_front(self._read_single_note())
        self.assertEqual(startword.parse_stamp(fm_link.get("start"))["road"], "unattended")

        # Tampered non-normalised "start" in sidecar fails closed to road="unattended" with no explicit start.
        for f in (self.root / "out").iterdir():
            f.unlink()
        bad_start_in = self.root / "in" / "tampered.txt"
        bad_start_in.write_text("Plain idea without word.\n", encoding="utf-8")
        bad_start_in.with_name(f".{bad_start_in.name}.drop.json").write_text(
            json.dumps({"source": "board", "start": "whenever"}), encoding="utf-8"
        )
        self.assertEqual(self.run_sparks().returncode, 0)
        fm_tampered = self._parse_front(self._read_single_note())
        self.assertNotIn("start", fm_tampered)

        # Non-split written note containing only a start word leaves no idea text and stamps no start:.
        for f in (self.root / "out").iterdir():
            f.unlink()
        non_split = dict(self.cfg, written=True)
        non_split.pop("split")
        self.write_cfg(non_split)
        r_only = self.run_sparks("drop", "--text", "Cast off now.", "--source", "board")
        self.assertEqual(r_only.returncode, 0, r_only.stderr)
        self.assertEqual(self.run_sparks().returncode, 0)
        fm_empty = self._parse_front(self._read_single_note())
        self.assertNotIn("start", fm_empty)


    def test_a_time_already_past_reads_unparsed(self):
        # An Apple Note's export carries its creation time as mtime: a relative word read against it
        # lands in the past, which is no time to start at (the landing review).
        self.write_cfg()
        note = self.root / "in" / "old-note.txt"
        note.write_text("Add CSV export to the reports view. Cast off tomorrow at 7.\n", encoding="utf-8")
        old = (datetime.datetime.now() - datetime.timedelta(days=10)).timestamp()
        os.utime(note, (old, old))
        self.assertEqual(self.run_sparks().returncode, 0)
        st = startword.parse_stamp(self._parse_front(self._read_single_note()).get("start"))
        self.assertEqual(st["when"], "unparsed")
        prompt = (self.capture / "prompt.txt").read_text(encoding="utf-8")
        self.assertIn("Cast off tomorrow at 7", prompt)

        # A fresh file's relative word still resolves into the future.
        for f in (self.root / "out").iterdir():
            f.unlink()
        fresh = self.root / "in" / "fresh-note.txt"
        fresh.write_text("Add a PDF export to the reports page. Cast off tomorrow at 7.\n", encoding="utf-8")
        self.assertEqual(self.run_sparks().returncode, 0)
        st2 = startword.parse_stamp(self._parse_front(self._read_single_note()).get("start"))
        self.assertRegex(st2["when"], r"^\d{4}-\d{2}-\d{2} 07:00$")

    def test_a_parser_error_never_holds_the_file(self):
        self.write_cfg()
        note = self.root / "in" / "bad.txt"
        note.write_text("Add CSV export to the reports view. Cast off 0001-01-01.\n", encoding="utf-8")
        r = self.run_sparks()
        self.assertEqual(r.returncode, 0, r.stderr)
        self._read_single_note()
        self.assertFalse(note.exists())

    def test_a_duplicate_drop_with_a_start_says_the_start_was_not_applied(self):
        self.write_cfg()
        text = "Add CSV export to the reports view"
        self.assertEqual(self.run_sparks("drop", "--text", text).returncode, 0)
        self.assertEqual(self.run_sparks().returncode, 0)
        again = self.run_sparks("drop", "--text", text, "--start", "now")
        self.assertEqual(again.returncode, 0, again.stderr)
        r = self.run_sparks()
        self.assertEqual(r.returncode, 0, r.stderr)
        said = r.stdout + r.stderr + (self.log.read_text(encoding="utf-8") if self.log.exists() else "")
        self.assertIn("its start (now) was not applied", said)
        self.assertEqual(list((self.root / "in").iterdir()), [])

    def test_a_named_config_is_exact(self):
        named_in = self.root / "named-in"
        named_in.mkdir()
        ideas = self.root / "ideas.json"
        ideas.write_text(json.dumps(self.cfg), encoding="utf-8")
        named = self.root / "named.json"
        named.write_text(json.dumps({"inbox": str(named_in), "written": True, "also": [str(ideas)]}), encoding="utf-8")
        r = self.run_sparks("drop", "--text", "Add feature.", "--config", str(named), "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(str(named_in), r.stdout)
        self.assertNotIn(str(self.root / "in") + "/", r.stdout)


if __name__ == "__main__":
    from capture import CaptureProvenance  # portable source-to-act regressions, also run by sparks.sh
    unittest.main(verbosity=1)
