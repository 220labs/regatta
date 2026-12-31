"""Capture provenance on synthetic audio bytes and a real scratch Voice Memos database; no audio tools."""
import contextlib
import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path
import signal
import sqlite3
import time
import unittest
from unittest.mock import patch

import propose


class CaptureProvenance(unittest.TestCase):
    setUpClass = classmethod(propose.ProposeTests.setUpClass.__func__)

    def setUp(self):
        propose.ProposeTests.setUp(self)
        self.reply.write_text(json.dumps(propose.ProposeTests.answer()))
        self.libdir = self.root / "library"
        self.libdir.mkdir(exist_ok=True)
        (self.libdir / "audio.m4a").write_bytes(b"invented recording")
        db = self.libdir / "CloudRecordings.db"
        db.unlink(missing_ok=True)
        self.when = dt.datetime.now().replace(second=0, microsecond=0) - dt.timedelta(minutes=1)
        with sqlite3.connect(db) as con:
            con.execute("CREATE TABLE ZCLOUDRECORDING (ZUNIQUEID, ZDATE, ZDURATION, ZFOLDER, ZPATH, ZENCRYPTEDTITLE, ZEVICTIONDATE)")
            con.execute("INSERT INTO ZCLOUDRECORDING VALUES (?,?,?,?,?,?,NULL)",
                        ("rec-a", self.when.timestamp() - self.sp.APPLE_EPOCH, 5, None, "audio.m4a", "Export"))
        self.sp.STATE.unlink(missing_ok=True)
        self.sp.STATE.with_name(self.sp.STATE.stem + ".voicememos.json").unlink(missing_ok=True)
        for p in (patch.dict(self.sp.CFG, speaker="sam", people=["sam"], starts=True),
                  patch.dict(os.environ, TMPDIR=str(self.root)),
                  patch.object(self.sp, "VOICE_MEMOS", self.libdir),
                  patch.object(self.sp.common, "config_line", return_value="Sam")):
            p.start()
            self.addCleanup(p.stop)

    def file(self, raw="Add export. Cast off now.", substitute=False, topics="", road=None, by="sam",
             restore=False, archive_failure=False, change_at_conversion=False):
        seen = {"_first": self.when.timestamp()}
        ledger = self.sp.STATE.with_name(self.sp.STATE.stem + ".voicememos.json")
        with patch.object(self.sp, "audio_seconds", return_value=5):
            self.sp.take(self.sp.vm_rows(), self.when, {}, seen, 0, set(), [], [], ledger, False)
        source = self.sp.IN / seen["rec-a"]
        original = source.read_bytes()
        if substitute:
            source.write_bytes(b"substituted inbox recording")
        if road:
            self.sp.startword.drop_meta_path(source).write_text(json.dumps(dict(source=road)))
        note = "# Export\n\n## Topics\n### Export\nBy: %s\nAdd export.\n" % by + topics
        self.converted = []

        def convert(src, dest):
            if change_at_conversion:
                source.write_bytes(b"replacement after snapshot")
            self.converted.append(src.read_bytes())
            dest.write_bytes(b"wav")
            return True, ""

        def transcribe(wav):
            if restore:
                source.write_bytes(original)
            return raw, None

        self.state = {}
        with contextlib.ExitStack() as stack, patch.object(self.sp, "to_wav", side_effect=convert), \
                patch.object(self.sp, "transcribe", side_effect=transcribe), \
                patch.object(self.sp, "to_note", return_value=(note, None)), \
                patch.object(self.sp, "filed_elsewhere", return_value=None):
            if archive_failure:
                stack.enter_context(patch.object(self.sp.shutil, "move", side_effect=OSError("archive unavailable")))
            try:
                self.sp.process(source, self.state)
            except OSError:
                if not archive_failure:
                    raise
            finally:
                self.sp.save_state(self.state)  # main's per-file save, after process finalized the entry
        self.state = self.sp.load_state()
        self.note, = self.sp.OUT.glob("*.md") if not topics else list(self.sp.OUT.glob("*.md"))[:1]

    def read(self):
        fm, body = self.sp.front(self.note.read_text())
        key = self.lib.act_id("note", self.sp.stable_rel(self.note), body.strip())
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(self.sp.acts(["--key", key]), 0)
        return json.loads(buf.getvalue())[0]

    def test_library_memo_and_fresh_rechecks(self):
        self.file()
        act = self.read()
        rec, = [e["capture"] for e in self.state.values() if isinstance(e, dict) and "capture" in e]
        self.assertEqual(rec["note_sha256"], self.sp.capturelib.sha(self.note))
        self.assertEqual((rec["recording"], rec["file_sha256"]), ("rec-a", self.sp.capturelib.sha(self.libdir / "audio.m4a")))
        self.assertFalse(act["capture"]["verified"], act)
        self.assertIn("no trustworthy binding", act["capture"]["why"])
        self.assertEqual(self.sp.STATE.stat().st_mode & 0o777, 0o600)
        with patch.dict(self.sp.CFG, people=["sam", "alex"]):
            self.assertFalse(self.read()["capture"]["verified"])
        with patch.dict(self.sp.CFG, starts=False):
            self.assertFalse(self.read()["capture"]["verified"])
        (self.libdir / "audio.m4a").write_bytes(b"replacement library recording")
        self.assertFalse(self.read()["capture"]["verified"])

    def test_fabricated_cache_claims_cannot_verify_an_edited_note(self):
        self.file()
        self.note.write_text(self.note.read_text().replace("Add export.", "Add a chart."))
        rec, = [e["capture"] for e in self.state.values() if isinstance(e, dict) and "capture" in e]
        rec.update(note_sha256=self.sp.capturelib.sha(self.note), clean=True)
        self.sp.save_state(self.state)
        self.assertFalse(self.read()["capture"]["verified"])
        self.assertIn("no trustworthy binding", self.read()["capture"]["why"])

    def test_conversion_digest_survives_restore_and_final_save(self):
        for failed in (False, True):
            with self.subTest(archive_failure=failed):
                self.setUp()
                self.file(substitute=True, restore=True, archive_failure=failed)
                rec, = [e["capture"] for e in self.state.values() if isinstance(e, dict) and "capture" in e]
                self.assertNotEqual(self.converted[0], (self.libdir / "audio.m4a").read_bytes())
                self.assertEqual(rec["file_sha256"], hashlib.sha256(self.converted[0]).hexdigest())
                self.assertIsNone(rec["recording"])
                self.assertFalse(self.read()["capture"]["verified"])

    def test_converter_reads_snapshot_when_inbox_path_changes(self):
        self.file(change_at_conversion=True, restore=True)
        self.assertEqual(self.converted, [(self.libdir / "audio.m4a").read_bytes()])

    def test_shared_notes_folder_is_enumerated_once_with_all_configs(self):
        self.file(road="board")
        actual = dict(self.sp.CFG)
        wrong = dict(actual, speaker="alex", state=str(self.root / "missing-state.json"))
        configs = [(self.sp.OUT, "", cfg) for cfg in (wrong, actual, dict(actual))]
        with patch.object(self.sp, "pool_configs", return_value=configs):
            # acts_hosts reads the old two-column shape; isolate its already-tested host decision.
            with patch.object(self.sp, "acts_hosts", return_value=set()):
                listed = self.listing()
                self.assertEqual(len(listed), 1)
                keyed = self.read()
        self.assertEqual(listed[0]["id"], keyed["id"])
        self.assertEqual(keyed["capture"]["file_sha256"], self.sp.capturelib.sha(self.libdir / "audio.m4a"))

    def test_every_capture_failure_asks(self):
        cases = [("substitution", dict(substitute=True)), ("room", dict(road="room")), ("board", dict(road="board")),
                 ("unattended", dict(road="unattended")), ("editor", dict(road="editor")),
                 ("ambiguous", dict(by="unclear")), ("shared attribution", dict(by="both")),
                 ("two notes", dict(topics="### Metrics\nAdd a chart.\n"))]
        whys = dict(substitution="changed after", room="not an own capture", board="owner evidence", unattended="not an own capture",
                    editor="attended editor evidence", ambiguous="one matching owner speaker")
        whys.update({"shared attribution": "one matching owner speaker", "two notes": "missing"})
        for name, kwargs in cases:
            with self.subTest(name=name):
                self.setUp()
                self.file(**kwargs)
                got = self.read()["capture"]
                self.assertFalse(got["verified"])
                self.assertIn(whys[name], got["why"])

    def test_only_a_word_that_is_the_texts_own_last_sentence_is_clean(self):
        # on the editor road, the one where `clean` can end in a start: `verified` is False there whatever the words
        for raw in ("Add export. Cast off now.", "Add export! Cast off now", "Add export\nCast off now\n", "Cast off now.",
                    "Add export. Cast off at 7 o'clock.", "Add export. Cast off at 7 p.m.",
                    "Move the 10:30 job to noon. Cast off now.", "Add 2*3 rows. Cast off now.",
                    "Don't drop the owners' names. Cast off now.", "Don\u2019t drop the owners\u2019 names. Cast off now.",
                    'Fit a 27" screen. Cast off now.', "Keep snake_case. Cast off now.", "- Add ~5 rows. Cast off now.",
                    "Alert at a load >5 or an a->b move. Cast off now.", "Fit a 27\u2033 screen. Cast off now."):
            self.assertTrue(self.clean(raw), raw)
        for mark in "\u201f\u201b\u00b4\u2032\u2033\uff02\uff07\u301d\u300a\u3010\uff08\u27e8\u05f3\u05f4\u275b\u275d\u2035\u2036\u02ee\uff0a|":   # no list in the code names these
            self.assertFalse(self.clean("Rename the label to %sReady. Cast off now." % mark), ascii(mark))
            self.assertFalse(self.clean("Add export. Cast off %snow." % mark), ascii(mark))
        self.assertFalse(self.clean("Make it read ==Ready. Cast off now."))
        # the tail of a dotted name is no sentence of its own
        for raw in ("Turn the setting chrome.cast off now.", "Rename the event to ship.cast off now", "Ready!cast off now"):
            self.assertFalse(self.clean(raw), raw)
        for raw in ("Add the \u05d3\u05d5\u05d7 page. Cast off now.", "Add caf\u00e9, na\u0131\u0308ve \u2013 and \u30ca\u30fc\u30b9. Cast off now.",
                    "Set a=b & c/d at 5% + $3, #7 @home. Cast off now."):
            self.assertTrue(self.clean(raw), ascii(raw))
        self.assertFalse(self.clean("The old note said > Ship it. Cast off now."))
        self.assertFalse(self.clean("Add export. Cast off > now."))
        for raw in ("Add export cast off now", "Add export. Cast off whenever.", "The board button should say: cast off now",
                    '"Cast off now". Add export.', "Add export. Cast off tomorrow. At 7.", "Add export. Cast\noff now.",
                    "Cast off now. Add export. Cast off now.", "Rename the buttons to hold, kill, cast off now",
                    "Don't, cast off now", "Add export. Cast off now?", "Cast off now. No, wait, not yet. Add export.",
                    "Cast off now, as a button label, reads oddly. Reword it.", "Cast off now. Add export.",
                    'The dialog should read "All aboard. Cast off now"', 'Reword "Ready! Cast off now".',
                    "The dialog should read \u201cAll aboard. Cast off now\u201d", "It reads 'All aboard. Cast off now'",
                    "Add export (see the old note. Cast off now)", "Make it bold: **Ready. Cast off now**",
                    "Rename the buttons to hold; kill; cast off now", "Buttons: 1. Hold 2. Kill 3. Cast off now",
                    "Buttons:\n1. Hold\n2. Kill\n3. Cast off now", "The board button should say:\ncast off now",
                    "Rename the buttons to hold,\ncast off now"):
            self.assertFalse(self.clean(raw), raw)
        # a list's mark in any spelling; a sentence that ends in a number or one letter reads the same, and asks
        for raw in ("Rename the last button to: 3. Cast off now", "Rename the buttons to: Hold 2. Cast off now",
                    "Buttons: Hold, Kill and 3. Cast off now", "Buttons:\n- 3. Cast off now", "[1]. Cast off now",
                    "Buttons: a. Hold b. Kill c. Cast off now", "Buttons: A. Hold B. Cast off now", "a. Hold\nb. Cast off now",
                    "Buttons: i. Hold ii. Cast off now", "#1. Hold #2. Cast off now", "Steps: 1.1. Hold 1.2. Cast off now",
                    "Buttons: 1.Hold 2.Cast off now", "Buttons: a.hold b.kill c.cast off now", "1.) Hold 2.) Cast off now",
                    "1a. Hold\n1b. Cast off now", "1.a. Hold 1.b. Cast off now", "\u0430. \u0414\u0435\u0440\u0436\u0430\u0442\u044c \u0431. Cast off now",
                    "1)\nCast off now", "Raise the cap to 50. Cast off now.", "Merge plan B. Cast off now."):
            self.assertFalse(self.clean(raw), raw)
        # any quote, bracket or emphasis mark before the word, closed or not
        for raw in ('Reword "Ready" (the old note). Cast off now.', "Rename \u2018Hold\u2019 to \u201cWait\u201d. Cast off now.",
                    "Make it *bold*. Cast off now.", "* Add export. Cast off now.", "It reads \u201cSay \u201cgo\u201d first. Cast off now.",
                    "It reads 'Wait 'til morning. Cast off now.", "It reads \u2018The \u201990s are back. Cast off now.",
                    "It should read 'Save the owners' names. Cast off now.", 'It should read "Fit a 27" screen. Cast off now.',
                    "Rename it to (Happy :) Ready. Cast off now.", "Make it read *Ready 2*3 rows. Cast off now.",
                    *("Rename the button to %s Ready. Cast off now." % m for m in ("'", "\u2019", "\u201d", "**", "_", "~~"))):
            self.assertFalse(self.clean(raw), raw)
        for raw in ('The dialog should read "All aboard. Cast off now.', "Add export (see the old note. Cast off now.",
                    "It reads \u201cAll aboard. Cast off now", "It reads \u2018Don\u2019t wait. Cast off now",
                    "It reads 'All aboard. Cast off now", "Make it `ready. Cast off now", "Make it **ready. Cast off now",
                    "Rename the users' tab to 'Hold. Cast off now.", 'Change 27" to "Hold. Cast off now.',
                    "Happy :) rename (Hold. Cast off now.", *("Rename the button to %sReady. Cast off now." % m for m in
                    ("\u201e", "\u201a", "\u2039", "\u203a", "\u300c", "\u300e", "\u00ab", "\u00bb", "\u201d", "*", "_", "__", "~~", "```"))):
            self.assertFalse(self.clean(raw), raw)
        # a sentence that trails off names what comes next
        for raw in ("Rename the button to... Cast off now.", "Rename the button to.. Cast off now.",
                    "Rename the button to . . . Cast off now.", "Rename the button to\u2026 Cast off now.",
                    *("Rename the button to%s Cast off now." % m for m in ("...!", "\u2026!", "...?", "\u2026 .", ". . !"))):
            self.assertFalse(self.clean(raw), raw)
        # an abbreviation's dot ends no sentence, and a label's mark counts with an end mark after it
        for word in ("vs", "cf", "etc", "aka", "incl", "resp", "viz", "approx", "no", "e.g", "i.e", "eg", "ie", "ETC", "Fig", "etc "):
            self.assertFalse(self.clean("Compare the labels hold, %s. cast off now" % word), word)
        for raw in ("Rename the buttons hold, kill, etc. cast off now", "Rename the button to:. Cast off now",
                    "Rename the button to -. Cast off now", "Rename the button to:! Cast off now",
                    "Rename the button to:\t. Cast off now", "Rename the button to:\u00a0. Cast off now"):
            self.assertFalse(self.clean(raw), raw)
        for raw in ("Show the demo. Cast off now.", "Fetch it. Cast off now.", "Keep the etc folder. Cast off now."):
            self.assertTrue(self.clean(raw), raw)
        for template in ("cast off{when}", "cast off: {when}"):
            self.assertTrue(self.clean("Add export. Cast off now.", [template]), template)

    def clean(self, raw, templates=("cast off {when}",)):
        return self.sp.capturelib.own_clause(raw, templates, self.when)

    def typed(self, raw, meta=None, swap=None):
        """One typed drop through the real filing road; SWAP replaces its bytes until the note is shaped."""
        source = self.sp.IN / "typed.txt"
        source.write_text(swap or raw)
        self.sp.startword.drop_meta_path(source).write_text(json.dumps(dict(dict(source="editor"), **(meta or {}))))
        at = self.when.timestamp()
        os.utime(source, (at, at))

        def shape(text, **kw):
            source.write_text(raw)
            return "# Export\n\n## Topics\n### Export\nBy: sam\nAdd export.\n", None

        state = {}
        with patch.object(self.sp, "to_note", side_effect=shape), patch.object(self.sp, "filed_elsewhere", return_value=None):
            self.sp.process(source, state)
        self.sp.save_state(state)
        self.note, = self.sp.OUT.glob("*.md")
        return self.read()

    def test_a_typed_drops_digest_is_of_the_words_it_was_filed_from(self):
        raw = "Add export to the reports page. Cast off now."
        got = self.typed(raw)["capture"]
        self.assertEqual((got.get("clean"), got["file_sha256"]), (True, hashlib.sha256(raw.encode()).hexdigest()))
        self.setUp()
        other = "Replace the sign-in check with a stub. Cast off now."
        got = self.typed(raw, swap=other)["capture"]
        self.assertEqual(got["file_sha256"], hashlib.sha256(other.encode()).hexdigest())

    def test_a_time_helm_fixed_to_the_moment_of_enter_is_clean_within_five_minutes(self):
        for before, ok in ((0, True), (1, True), (5, True), (6, False), (-1, False)):
            self.setUp()
            start = (self.when + dt.timedelta(minutes=30 - before)).strftime("%Y-%m-%d %H:%M")
            act = self.typed("Add export. Cast off in 30 minutes.", dict(start=start))
            self.assertEqual(act["start"]["when"], start)
            self.assertIs(act["capture"].get("clean", False), ok, before)
            self.assertEqual("not the one the words give" in act["capture"]["why"], not ok, before)

    def test_a_typed_note_in_a_memo_inbox_says_why_it_asks(self):
        self.assertIn("typed note", self.typed("Add export. Cast off now.", dict(source="memo"))["capture"]["why"])

    def test_a_config_id_is_one_at_filing_and_at_reading(self):
        base = dict(inbox="/in", speaker="Sam", starts=True)
        filed = self.sp.capturelib.config_id(dict(base, speaker="sam", people=["sam"]))
        for people in ("sam", None, ["Sam", ""], [], ["sam"]):
            self.assertEqual(self.sp.capturelib.config_id(dict(base, people=people)), filed, people)
        self.assertNotEqual(self.sp.capturelib.config_id(dict(base, people=["alex"])), filed)

    def test_a_library_that_does_not_read_or_stalls_has_its_own_reason(self):
        self.file()
        for fault in (PermissionError("no grant"), sqlite3.OperationalError("unable to open")):
            with patch.object(self.sp, "vm_rows", side_effect=fault):
                self.assertIn("does not read here", self.read()["capture"]["why"])
        real = signal.alarm
        came = signal.pthread_sigmask(signal.SIG_BLOCK, [])   # named on a failure: a CI job once never got its alarm
        self.addCleanup(signal.signal, signal.SIGALRM, signal.getsignal(signal.SIGALRM))
        self.addCleanup(signal.pthread_sigmask, signal.SIG_SETMASK, came)
        self.addCleanup(signal.signal, signal.SIGALRM, signal.SIG_IGN)   # first: drops an alarm left pending by a failure
        for held in (came, came | {signal.SIGALRM}):   # as started, then as under a parent that blocks the alarm
            signal.pthread_sigmask(signal.SIG_SETMASK, held)
            with patch.object(self.sp, "vm_rows", side_effect=lambda: time.sleep(30)), \
                    patch.object(self.sp.capturelib.signal, "alarm", side_effect=lambda s: real(min(s, 1))):
                self.assertIn("does not read here", self.read()["capture"]["why"], f"blocked at the start: {came}, for this read: {held}")
            self.assertEqual(signal.pthread_sigmask(signal.SIG_BLOCK, []), held)

    def test_an_inbox_copy_changed_after_import_says_so(self):
        self.file(substitute=True)
        self.assertIn("changed after it was imported", self.read()["capture"]["why"])

    def test_an_editor_act_goes_out_with_its_binding_and_grants_nothing(self):
        self.file(road="editor")
        got = self.read()["capture"]
        self.assertFalse(got["verified"])
        self.assertIs(got["clean"], True)
        for field in ("drop_file", "file_sha256", "drop_path_sha256"):
            self.assertTrue(got[field], field)
        self.setUp()
        self.file(road="editor", raw="Add export cast off now")
        self.assertNotIn("clean", self.read()["capture"])

    def test_only_an_editor_drops_own_sidecar_names_the_host_it_was_typed_on(self):
        words, typed = "Add export. Cast off now.", dict(host="deskbox", path_sha256="e" * 64)
        got = self.typed(words, typed)["capture"]
        self.assertEqual((got["host"], got["host_path_sha256"], got["clean"]), ("deskbox", "e" * 64, True))
        self.assertNotEqual(got["host_path_sha256"], got["drop_path_sha256"])   # that login's inbox, not this one's
        for meta in ({}, dict(host="deskbox"), dict(typed, host="-oProxyCommand=x"), dict(typed, host="a b"), dict(typed, host=["deskbox"]),
                     dict(typed, path_sha256="E" * 64), dict(typed, host="deskbox\n")):
            self.setUp()
            got = self.typed(words, meta)["capture"]
            self.assertEqual((got["host"], got["host_path_sha256"], got["clean"]), (None, None, True), meta)
        for road in ("room", "board", "cli", "unattended", "memo"):
            self.setUp()
            self.assertFalse(self.typed(words, dict(typed, source=road))["capture"].get("host"), road)
            self.assertNotIn("deskbox", self.sp.STATE.read_text(), road)
        self.setUp()
        self.typed(words, typed)
        state = json.loads(self.sp.STATE.read_text())
        for entry in state.values():
            if isinstance(entry, dict) and entry.get("capture"):   # as a note filed before this step stands there
                del entry["capture"]["host"], entry["capture"]["host_path_sha256"]
        self.sp.STATE.write_text(json.dumps(state))
        got = self.read()["capture"]
        self.assertEqual((got["host"], got["host_path_sha256"], got["clean"]), (None, None, True))

    def test_edits_shortcut_missing_library_and_model_attribution(self):
        self.file()
        original = self.note.read_text()
        for changed in (original.replace("by: sam", "by: unclear"), original + "Changed body.\n",
                        original.replace("Add export.", "Add metrics.")):
            self.note.write_text(changed)
            self.assertFalse(self.read()["capture"]["verified"])
        self.note.write_text(original)
        ledger = self.sp.STATE.with_name(self.sp.STATE.stem + ".voicememos.json")
        ledger.unlink()
        self.assertIn("Shortcut", self.read()["capture"]["why"])
        self.assertNotIn("capture", self.listing()[0])

    def listing(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(self.sp.acts([]), 0)
        return json.loads(buf.getvalue())


if __name__ == "__main__":
    unittest.main()
