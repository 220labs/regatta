#!/usr/bin/env python3
"""Portable cases for `lib/rectranscribelib.py`, `lib/reclivelib.py` and `navigate recordings transcribe` (S3).

A stand-in whisper finds the window it was given inside the whole sound and "hears" a script's words there, so the
cases judge what a window's edge does to a sentence. No model, no microphone, no network but a loopback stub.
"""
import datetime
import http.client
import json
import os
import random
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recordings as base  # noqa: E402 — the stub Google, event shapes and CLI environment of S1's cases
import reccutlib  # noqa: E402
import reclivelib  # noqa: E402
import recordingslib  # noqa: E402
import rectranscribelib as tr  # noqa: E402
import promiselib  # noqa: E402

RATE = tr.RATE
RID = "rec-" + "1" * 16
PID = "p-" + "a" * 16
UTC = datetime.timezone.utc
NOW = datetime.datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
setUpModule, tearDownModule = base.setUpModule, base.tearDownModule

# Words by time. The promise runs over second 27, where a 30 s window with no pause in it is cut; it stands once before.
PROMISE = "I will send you the signed contract tomorrow morning."
FAKE_WHISPER = r'''#!%s
import json, os, sys, wave
d = os.path.dirname(os.path.abspath(__file__))
with open(d + "/calls", "a") as fh:
    fh.write(json.dumps(sys.argv[1:]) + "\n")
n = len(open(d + "/calls").read().splitlines())
script = json.load(open(d + "/script.json"))
if n in script.get("fail", []):
    sys.stderr.write("cannot open /x/canary-path\n"); sys.exit(3)
if n in script.get("raw", {}).get("at", []):
    print(script["raw"]["text"]); sys.exit(0)
with wave.open(sys.argv[-1], "rb") as w:
    assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 16000)
    data = w.readframes(w.getnframes())
a = open(d + "/sound.pcm", "rb").read().find(data) / 32000.0
assert a >= 0, "not a stretch of the sound"
b = a + len(data) / 32000.0
late = script.get("late", 0.0) if a else 0.0
def stamp(t):
    ms = int(round(t * 1000)); return "%%02d:%%02d:%%02d.%%03d" %% (ms // 3600000, ms // 60000 %% 60, ms // 1000 %% 60, ms %% 1000)
print("")
line = []
def flush():
    if line:
        print("[%%s --> %%s]   %%s" %% (stamp(line[0][0] - a + late), stamp(line[-1][0] + 0.4 - a + late), " ".join(w for _, w in line)))
        del line[:]
for t, word in script["words"]:
    if a <= t < b:
        line.append((t, word))
        if word[-1] in ".?!":
            flush()
flush()
''' % sys.executable


def spoken(*sentences):
    """[(second, word)] for (start, text) sentences at two and a half words a second."""
    return [(round(at + 0.4 * i, 2), w) for at, text in sentences for i, w in enumerate(text.split())]


def sound_of(seconds, pauses=()):
    """Loud noise with silence in each (from, to) of PAUSES."""
    pcm = bytearray(random.Random(7).getrandbits(8 * 32000 * seconds).to_bytes(32000 * seconds, "big"))
    for a, b in pauses:
        pcm[int(a * 32000):int(b * 32000)] = bytes(int(b * 32000) - int(a * 32000))
    return bytes(pcm)


def write_wav(path, pcm):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm)


class Bench:
    """A state folder with one own meeting cut as S2 leaves it, and the stand-in whisper."""

    def __init__(self, root):
        self.root = root
        self.state = Path(os.path.realpath(root)) / "rec-state"
        self.log = root / "logs" / "recordings.log"
        self.bin = root / "tools"
        self.bin.mkdir()
        (self.bin / "whisper-cli").write_text(FAKE_WHISPER, encoding="utf-8")
        (self.bin / "whisper-cli").chmod(0o755)
        (self.bin / "model.bin").write_bytes(b"m")
        self.whisper = tr.Whisper(str(self.bin / "whisper-cli"), str(self.bin / "model.bin"), "")

    def say(self, pcm, words, **script):
        (self.bin / "sound.pcm").write_bytes(pcm)
        (self.bin / "script.json").write_text(json.dumps(dict(script, words=words)), encoding="utf-8")

    def calls(self):
        f = self.bin / "calls"
        return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()] if f.exists() else []

    def cut(self, pcm, rid=RID, part=PID, version=1, chunk_s=20, owner="own", **row):
        rel, chunks = f"parts/{part}/v{version}", []
        folder = reccutlib.work_dir(self.state, rid) / rel
        for i in range(0, len(pcm), chunk_s * 32000):
            piece, k = pcm[i:i + chunk_s * 32000], i // (chunk_s * 32000)
            write_wav(folder / f"chunk-{k:04d}.wav", piece)
            chunks.append({"index": k, "file": f"{rel}/chunk-{k:04d}.wav", "start_s": i / 32000, "end_s": (i + len(piece)) / 32000})
        (folder / "captions.srt").write_text("1\n", encoding="utf-8")
        entry = {"part_id": part, "version": version, "sha256": "0" * 64, "size": 1, "mtime_ns": 1, "chunks": chunks,
                 "started": "2026-12-30T10:00:00Z", "started_given": True, "duration_s": len(pcm) / 32000,
                 "has_captions": True, "captions_error": False, "captions_file": f"{rel}/captions.srt",
                 "added": "x", "updated": "x", "prior_versions": []}
        recordingslib.write_json_0600(self.state / "meetings" / (rid + ".json"), dict(
            {"id": rid, "kind": "event", "end": "2026-12-30T11:00:00Z", "owner": owner, "actions": ["kept"],
             "parts": [entry]}, **row))
        return folder

    def row(self, rid=RID):
        return json.loads((self.state / "meetings" / (rid + ".json")).read_text(encoding="utf-8"))

    def run(self, hold=lambda: None, **kw):
        return tr.transcribe(hold, state_dir=self.state, log_path=self.log, whisper=self.whisper, now=lambda: NOW, **kw)

    def lines(self, version=1):
        doc = tr.read_transcript(self.state, RID, PID, version)
        return None if doc is None else doc["lines"]


class TranscribeCase(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.b = Bench(Path(td.name))
        for name, value in (("WINDOW_S", 30.0), ("PAUSE_SEARCH_S", 6.0), ("OVERLAP_S", 4.0)):
            p = unittest.mock.patch.object(tr, name, value)
            p.start()
            self.addCleanup(p.stop)

    def _text(self, version=1):
        return " ".join(ln["text"] for ln in self.b.lines(version))


class WindowTests(TranscribeCase):
    def test_a_promise_across_an_edge_with_no_pause_stays_whole(self):
        # the edge is wherever the noise is quietest in seconds 24 to 30: the promise covers all of them
        words = spoken((2, "We begin."), (23.5, "Well " + PROMISE), (29, "And after that we look at the budget."),
                       (40, "Nothing else."), (52, "Now the other promise I will call Robin about the lease today."),
                       (70, "Goodbye."))
        for version, late in ((1, 0.0), (2, 0.7)):
            with self.subTest(late=late):
                pcm = sound_of(75)
                self.b.say(pcm, words, late=late)
                self.b.cut(pcm, version=version)
                res = self.b.run()
                self.assertEqual((res["status"], res["left"]), ("done", 0))
                self.assertEqual(self._text(version), " ".join(w for _, w in words))
                self.assertEqual(sum(PROMISE in ln["text"] for ln in self.b.lines(version)), 1)
                self.assertTrue(any("I will call Robin about the lease today." in ln["text"] for ln in self.b.lines(version)))
                at = next(ln for ln in self.b.lines(version) if PROMISE in ln["text"])
                self.assertAlmostEqual(at["start_s"], 23.5, delta=1.0)
                self.assertGreaterEqual(res["parts"][0]["windows"], 3)

    def test_the_edge_is_the_pause_and_what_both_windows_heard_stands_once(self):
        words = spoken((22, "The first thing is done."), (26.5, "The second thing is late."), (32, "Fine."))
        pcm = sound_of(60, pauses=[(25.0, 26.0)])
        self.b.say(pcm, words)
        self.b.cut(pcm)
        seen = []
        real = tr.join
        with unittest.mock.patch.object(tr, "join", lambda a, b, e: seen.append(e) or real(a, b, e)):
            self.b.run()
        self.assertTrue(25.0 <= seen[0] <= 26.0, seen)
        self.assertEqual([ln["text"] for ln in self.b.lines()],
                         ["The first thing is done.", "The second thing is late.", "Fine."])

    def test_join_never_pairs_a_phrase_with_its_other_saying(self):
        def ln(a, b, t):
            return {"start_s": a, "end_s": b, "text": t}
        said_twice = [ln(20, 22, "I will send it."), ln(23, 25, "Not the draft."), ln(29, 31, "I will send it.")]
        after = [ln(29.2, 31.2, "I will send it."), ln(33, 34, "Good.")]
        self.assertEqual([x["text"] for x in tr.join(said_twice, after, 28.0)],
                         ["I will send it.", "Not the draft.", "I will send it.", "Good."])
        # too few words in common: the clock decides, and a line only one window heard is kept
        self.assertEqual([x["text"] for x in tr.join([ln(24, 25, "Yes.")], [ln(24.3, 25.2, "Yes."), ln(29, 30, "No.")], 28.0)],
                         ["Yes.", "No."])
        self.assertEqual(tr.join([], after, 28.0), after)
        # (before, after, what stands): whisper stamps a window's first line from its start, over silence
        for before, late, want in (
            ([ln(10, 12, "We begin."), ln(29, 30, "Yes, Thursday.")], [ln(20, 30, "Yes, Thursday.")], ["We begin.", "Yes, Thursday."]),
            ([ln(21, 36, "all of it misheard")], [ln(22, 46, "quite other words that go on")],
             ["all of it misheard", "quite other words that go on"]),
            ([ln(1, 2, "Long ago.")], [ln(21, 32, "Only this window heard it.")], ["Long ago.", "Only this window heard it."]),
            ([ln(18, 27, "One."), ln(29, 34, "Two.")], [ln(40, 43, "Three.")], ["One.", "Two.", "Three."]),
            ([ln(27, 29, "yes")], [ln(22, 38, "after line"), ln(39, 40, "z")], ["after line", "yes", "z"]),
            ([ln(34, 36, "Send him")], [ln(34, 38, "Send him the lease.")], ["Send him the lease."]),
            ([ln(20, 21, "Yes."), ln(35.6, 36, "today")], [ln(35.7, 36.4, "today well about.")], ["Yes.", "today well about."]),
            ([ln(24, 29, "one hearing"), ln(29, 36, "of it")], [ln(25, 35, "another ear")], ["one hearing", "of it"]),
        ):
            got = tr.join(before, late, 28.0)
            self.assertEqual([x["text"] for x in got], want)
            self.assertEqual([x["start_s"] for x in got], sorted(x["start_s"] for x in got))
        self.assertEqual(tr.join(said_twice[:2], [], 28.0), said_twice[:2])

    def test_what_one_window_alone_heard_stays(self):
        def ln(a, b, t):
            return {"start_s": a, "end_s": b, "text": t}
        call, send = "I will call Robin tomorrow.", "And I will send you the contract Friday."
        for before, late, want in (
            # no run in common: a stretched line, a short reply, one that stands in the next line too
            ([ln(20, 35, "Okay.")], [ln(20, 20.4, "Okay."), ln(30, 33, "I will call Robin about the lease.")],
             ["Okay.", "I will call Robin about the lease."]),
            ([ln(20, 27, "Right."), ln(27, 36, "Good.")], [ln(29, 35, send)], ["Right.", "Good.", send]),
            ([ln(21, 25.1, "what about the lease"), ln(32, 33, "Fine.")], [ln(25, 25.5, "No.")],
             ["what about the lease", "No.", "Fine."]),
            ([ln(20, 22, "Can we do it?"), ln(28.8, 29.4, "No.")], [ln(28.8, 29.4, "No."), ln(30.3, 32, "We have no money.")],
             ["Can we do it?", "No.", "We have no money."]),
            # a phrase only the earlier window could hear is not its other saying
            ([ln(20, 22, "I will send it to Robin."), ln(22, 24, "Not the lease though.")], [ln(24.2, 26.2, "I will send it to Robin.")],
             ["I will send it to Robin.", "Not the lease though.", "I will send it to Robin."]),
            # past the run in common: whole lines, and the rest of the two lines that hold it
            ([ln(24, 26.5, call), ln(27.4, 30.5, send)], [ln(24, 26.5, call), ln(34, 37, "The budget is still open.")],
             [call, send, "The budget is still open."]),
            ([ln(20, 21, "Well."), ln(28, 30.5, call)], [ln(25, 27.5, send), ln(28, 30.5, call)], ["Well.", send, call]),
            ([ln(24, 30, "Now I will call Robin tomorrow and I will send you the contract Friday.")],
             [ln(24, 26.4, "Now I will call Robin tomorrow.")],
             ["Now I will call Robin tomorrow.", "and I will send you the contract Friday."]),
            # one sound in other words stands once, and a sentence a window's end cut is not a second line
            ([ln(24, 26.5, call), ln(27, 30, "and eyes end you a contact")], [ln(24, 26.5, call), ln(27, 30, "And I send you the contract")],
             [call, "And I send you the contract"]),
            ([ln(24, 26.5, call), ln(30, 32, "The budget is")], [ln(24, 26.5, call), ln(30, 33.2, "The budget is still open.")],
             [call, "The budget is still open."]),
            # the same talk split into lines otherwise
            ([ln(24, 26.5, call), ln(26.6, 28, "Good."), ln(28.1, 31, send)], [ln(24, 28, call + " Good."), ln(28.1, 31, send)],
             [call, "Good.", send]),
            # a word or two heard otherwise, and a stretch the other window lacks inside a line it has
            ([ln(20, 23, "One word of this is misheard here."), ln(24, 26.5, call)],
             [ln(20, 23, "One bird of this is misheard here."), ln(24, 26.5, call)], ["One word of this is misheard here.", call]),
            ([ln(24, 26.5, call), ln(27, 33, "Then we plan the budget and I pay Robin on Friday morning")],
             [ln(24, 26.5, call), ln(27, 33, "Then we plan the bucket on Friday morning")],
             [call, "Then we plan the bucket on Friday morning", "budget and I pay Robin"]),
            # one line stamped from its window's start, over silence
            ([ln(10, 11, "Hello."), ln(33, 36, "will sign it")], [ln(20, 48, "will sign it today maybe")],
             ["Hello.", "will sign it today maybe"]),
            ([ln(10, 11, "Hello."), ln(28, 36, "a contract we both plan and sign and send away")],
             [ln(20, 40, "a contract we both plan and sign and send away again")],
             ["Hello.", "a contract we both plan and sign and send away again"]),
            ([ln(20, 21, "Yes."), ln(21.2, 22, "No.")], [ln(20, 22, "Yes. No."), ln(30, 31, "Fine.")], ["Yes.", "No.", "Fine."]),
        ):
            with self.subTest(want=want):
                got = tr.join(before, late, 28.0)
                self.assertEqual([x["text"] for x in got], want)
                self.assertEqual([x["start_s"] for x in got], sorted(x["start_s"] for x in got))

    def test_whispers_arguments_and_answers(self):
        pcm = sound_of(10)
        self.b.say(pcm, spoken((1, "Hello there.")))
        self.b.cut(pcm)
        vad = self.b.bin / "vad.bin"
        vad.write_bytes(b"v")
        env = {"WHISPER_BIN": self.b.whisper.exe, "WHISPER_MODEL": self.b.whisper.model, "WHISPER_VAD": str(vad)}
        with unittest.mock.patch.dict(os.environ, env):
            self.b.whisper = tr.find_whisper()
        self.b.run()
        argv = self.b.calls()[0]
        self.assertEqual(argv[:-1], ["-m", env["WHISPER_MODEL"], "-l", "auto", "--vad", "-vm", str(vad), "-mc", "0", "-np"])
        with unittest.mock.patch.dict(os.environ, dict(env, WHISPER_MODEL=str(vad) + "-gone")):
            self.assertRaises(reccutlib.ToolMissing, tr.find_whisper)
        here = os.getcwd()
        self.addCleanup(os.chdir, here)
        os.chdir(self.b.bin)
        with unittest.mock.patch.dict(os.environ, {"WHISPER_BIN": "./whisper-cli", "WHISPER_MODEL": "model.bin", "WHISPER_VAD": "vad.bin"}):
            found = tr.find_whisper()
        os.chdir(here)
        self.assertTrue(all(os.path.isabs(p) and os.path.isfile(p) for p in found[:3]), found)
        out = "\n[00:00:00.000 --> 00:00:02.000]   [BLANK_AUDIO]\n[00:00:02.000 --> 01:00:00.000]  (laughs) So:  yes\n"
        self.assertEqual(tr.parse_whisper(out, 10.0, 40.0), [{"start_s": 12.0, "end_s": 40.0, "text": "(laughs) So: yes"}])
        self.assertEqual(tr.parse_whisper("\n", 0.0, 1.0), [])
        wordless = "".join("[00:00:0%d.000 --> 00:00:0%d.500]  %s\n" % (i, i, t) for i, t in enumerate(("...", "\u266a", "- -", ".")))
        self.assertEqual(tr.parse_whisper(wordless + "[00:00:05.000 --> 00:00:06.000] Да.", 0.0, 9.0),
                         [{"start_s": 5.0, "end_s": 6.0, "text": "Да."}])
        self.assertRaises(tr.Stopped, tr.parse_whisper, "words with no time", 0.0, 1.0)


class JoinRegressionTests(unittest.TestCase):
    """Overlap regressions: similar neighbouring sentences are not proof that one was heard twice."""

    common = (294, 296, "We have now finished checking every line of the old agreement.")

    def _join(self, before, after, edge=300.0):
        def lines(rows):
            return [{"start_s": a, "end_s": b, "text": text} for a, b, text in rows]
        got = tr.join(lines(before), lines(after), edge)
        self.assertEqual([ln["start_s"] for ln in got], sorted(ln["start_s"] for ln in got))
        return [(ln["start_s"], ln["end_s"], ln["text"]) for ln in got]

    def test_a_neighbour_heard_by_both_windows_cannot_replace_an_omitted_promise(self):
        common = self.common
        contract = (298, 300, "I will send Robin the contract.")
        budget = (300.8, 303, "And I will send Alex the budget.")
        fine = (310, 312, "Fine.")
        self.assertEqual(self._join([common, contract, budget], [common, budget, fine]),
                         [common, contract, budget, fine])
        # Mirrored before the common run: the later window alone heard the contract.
        self.assertEqual(self._join([budget, fine], [contract, budget, fine]), [contract, budget, fine])
        # Scattered common words in a different sentence do not prove this one was repeated either.
        for missing, neighbour in (
            ("I will call Alex.", "Then I will pay Alex."),
            ("I want to see the lease.", "We want to pay the rent."),
        ):
            a, b = (298, 300, missing), (300.8, 303, neighbour)
            self.assertEqual(self._join([common, a, b], [common, b, fine]), [common, a, b, fine])

    def test_two_missing_words_keep_a_due_day_and_separate_times_keep_both_claims(self):
        common = self.common
        fine = (303, 309, "The budget is still open, we shall see.")
        got = self._join([common, (299.5, 302, "Then I pay Alex the deposit by Friday.")],
                         [common, (299.5, 301.2, "And I pay Alex the deposit."), fine])
        self.assertEqual([ln[2] for ln in got],
                         [common[2], "And I pay Alex the deposit.", "by Friday.", fine[2]])
        monday, friday = (27, 28.6, "I will send it Monday."), (29, 30.6, "I will send it Friday.")
        self.assertEqual(self._join([monday], [friday], edge=28.0), [monday, friday])

    def test_a_reply_is_not_the_word_in_a_neighbour_both_windows_heard(self):
        question = (290, 291.6, "Can we pay now?")
        reply = (296.2, 296.6, "No.")
        reason = (297.2, 299, "We have no money left.")
        for before, after in (([question, reason], [reply, reason]), ([question, reply, reason], [reason])):
            self.assertEqual(self._join(before, after), [question, reply, reason])

    def test_a_common_run_cannot_jump_into_a_neighbours_matching_opener(self):
        common = self.common
        budget = (300, 302, "I will send Alex the budget.")
        fine = (310, 312, "Fine.")
        for text in ("I will send Robin the contract.", "I will call Robin tomorrow.", "We sign on Friday."):
            neighbour = budget if text.startswith("I will send") else (
                300, 302, ("We" if text.startswith("We") else "I") + " can pay Alex on Monday.")
            missing = (297, 299, text)
            self.assertEqual(self._join([common, missing, neighbour], [common, neighbour, fine]),
                             [common, missing, neighbour, fine])

    def test_a_reply_that_excused_a_joined_line_must_remain(self):
        for first, second in ((20, 21.6), (33, 34.6)):
            yes, no = (first, first + 1, "Yes."), (second, second + 0.6, "No.")
            joined = (first, second + 0.6, "Yes. No.")
            reason = (second + 0.9, second + 2.9, "No money.")
            self.assertEqual(self._join([yes, no], [joined, reason], edge=28.0), [yes, no, reason])

    def test_a_nearby_neighbours_opener_is_not_part_of_the_missing_sentence(self):
        common = (294, 296, self.common[2])
        call = (296.1, 297.1, "I will call Robin.")
        payment = (296.9, 299.5, "I can pay Alex on Monday.")
        fine = (301, 302, "Fine.")
        self.assertEqual(self._join([common, call, payment], [common, payment, fine], edge=298),
                         [common, call, payment, fine])

    def test_distinct_occurrences_heard_by_either_window_are_reserved_one_to_one(self):
        for text in ("I will send it tomorrow.", "No."):
            first, second = (296, 298, text), (298.5, 300.5, text)
            for before, after in (([second], [first, second]), ([first, second], [second]),
                                  ([first], [first, second]), ([first, second], [first]),
                                  ([first, second], [first, second])):
                with self.subTest(text=text, before=before, after=after):
                    self.assertEqual(self._join(before, after), [first, second])

    def test_a_merged_neighbour_cannot_consume_the_missing_promises_opener(self):
        common = self.common
        call = (296.1, 297.1, "I will call Robin.")
        payment = (296.9, 299.5, "I can pay Alex on Monday.")
        merged = (296.9, 300.5, payment[2] + " Fine.")
        got = self._join([common, call, payment], [common, merged], edge=298)
        self.assertEqual(got, [common, call, merged])
        blocks = [{"start": a, "end": b, "words": text, "name": "sam"} for a, b, text in got]
        self.assertTrue(promiselib.quote_stands(call[2], blocks, at=call[0]))
        self.assertIn(call[2], [p["quote"] for p in promiselib.plain_promises(blocks, "sam")])

    def test_a_join_through_the_promise_keeps_its_missing_deadline(self):
        got = self._join([(299.5, 302, "Then I pay Alex the deposit by Friday.")],
                         [(299.5, 302, "And I pay Alex the deposit.")])
        self.assertEqual(got, [(299.5, 302, "Then I pay Alex the deposit."), (301.375, 302, "by Friday.")])

    def test_differently_merged_segments_keep_the_complete_call_and_its_clock(self):
        call = "I will call Robin."
        payment = "I can pay Alex on Monday."
        got = self._join([self.common, (296.1, 299.5, call + " " + payment)],
                         [self.common, (296.9, 300.5, payment + " Fine.")], edge=298)
        self.assertIn((296.1, 297.46, call), got)
        self.assertEqual(got, [self.common, (296.1, 297.46, call), (296.9, 300.5, payment + " Fine.")])
        blocks = [{"start": a, "end": b, "words": text, "name": "sam"} for a, b, text in got]
        self.assertTrue(promiselib.quote_stands(call, blocks, at=296.1))
        self.assertIn(call, [p["quote"] for p in promiselib.plain_promises(blocks, "sam")])

    def test_a_merged_segment_keeps_both_explicit_occurrences(self):
        promise = "I will send it tomorrow."
        got = self._join([(296, 300.5, promise + " " + promise)], [(296, 298, promise)], edge=298)
        self.assertEqual(got, [(296, 298, promise), (298.25, 300.5, promise)])
        self.assertEqual(sum(text.count(promise) for _, _, text in got), 2)

    def test_merged_common_talk_cannot_reserve_the_missing_calls_opener(self):
        call = "I will call Robin."
        payment = "I can pay Alex on Monday."
        before = [(294, 299.5, self.common[2] + " " + call + " " + payment)]
        after = [(294, 300.5, self.common[2] + " " + payment + " Fine.")]
        got = self._join(before, after, edge=298)
        self.assertIn((296.881, 297.929, call), got)
        self.assertEqual(sum(text.count(call) for _, _, text in got), 1)
        self.assertFalse(any(text == "will call Robin. I" for _, _, text in got))
        blocks = [{"start": a, "end": b, "words": text, "name": "sam"} for a, b, text in got]
        self.assertTrue(promiselib.quote_stands(call, blocks, at=296.881))
        self.assertIn(call, [p["quote"] for p in promiselib.plain_promises(blocks, "sam")])

    def test_two_fragments_cannot_reuse_the_same_later_promise(self):
        promise = "I will send it tomorrow."
        before = [(290, 294, self.common[2] + " " + promise), (294, 296, promise)]
        after = [(290, 292, self.common[2]), (294, 297, promise + " Fine.")]
        got = self._join(before, after, edge=294)
        self.assertEqual(sum(text.count(promise) for _, _, text in got), 2)
        self.assertEqual(got, [after[0], (292.75, 294, promise), after[1]])

    def test_unterminated_common_and_payment_keep_the_missing_calls_opener(self):
        common, call = self.common[2].rstrip("."), "I will call Robin."
        payment = "I can pay Alex on Monday"
        got = self._join([(294, 299.5, common + " " + call + " " + payment)],
                         [(294, 300.5, common + " " + payment + " Fine.")], edge=298)
        self.assertIn((296.881, 297.929, call), got)
        blocks = [{"start": a, "end": b, "words": text, "name": "sam"} for a, b, text in got]
        self.assertTrue(promiselib.quote_stands(call, blocks, at=296.881))

    def test_alternative_hearings_consume_their_counterparts_once(self):
        promise, alternative = "I will send it tomorrow.", "I will send it Friday. Fine."
        for start in (293, 294):  # the later window's clock can differ by a second
            with self.subTest(start=start):
                before = [(290, 294, self.common[2] + " " + promise), (294, 296, promise)]
                after = [(290, 292, self.common[2]), (start, 297, alternative)]
                got = self._join(before, after, edge=294)
                self.assertEqual(got, [after[0], (292.75, 294, promise), after[1]])
                blocks = [{"start": a, "end": b, "words": text, "name": "sam"} for a, b, text in got]
                self.assertEqual(len(promiselib.plain_promises(blocks, "sam")), 2)

    def test_a_short_reply_reserves_its_opener_beside_an_omitted_call(self):
        call = "I will call Robin."
        got = self._join([(294, 299.5, self.common[2] + " " + call + " I agree.")],
                         [(294, 300.5, self.common[2] + " I agree. Fine.")], edge=298)
        self.assertIn((297.559, 298.853, call), got)
        self._is_a_promise(call, 297.559, got)

    def _is_a_promise(self, quote, at, got):
        """Both readers S5 takes promises with still see it, whole and at its time."""
        blocks = [{"start": a, "end": b, "words": text, "name": "sam"} for a, b, text in got]
        self.assertTrue(promiselib.quote_stands(quote, blocks, at=at), got)
        self.assertIn(quote, [p["quote"] for p in promiselib.plain_promises(blocks, "sam")])

    def test_a_gap_between_common_words_falls_where_a_sentence_begins(self):
        # the clocks alone favour the gap one word later, which takes the payment's "I" for the promise's
        promise = "I will send it tomorrow."
        for end in (295, 296, 297):
            got = self._join([(290, 298, "We read it all " + promise + " I can pay Alex on Monday")],
                             [(290, end, "We read it all I can pay Alex on Monday")], edge=298)
            self.assertEqual(sum(text.count(promise) for _, _, text in got), 1, got)
            blocks = [{"start": a, "end": b, "words": text, "name": "sam"} for a, b, text in got]
            self.assertTrue(promiselib.quote_stands(promise, blocks, at=292), got)

    def test_a_short_reply_takes_the_same_reply_never_a_part_of_a_promise(self):
        promise = "Yes, I will send it tomorrow."
        for end in (298, 299):
            got = self._join([(294, 299.5, "That is all done. " + promise + " I will.")],
                             [(294, end, "That is all done. I will. Fine.")], edge=298)
            self.assertEqual(got, [(294, end, "That is all done. I will. Fine."), (295.833, 298.583, promise)])
            self._is_a_promise(promise, 295.833, got)

    def test_a_line_with_no_word_in_a_saved_window_joins(self):
        done, fine = (280, 290, "We are done here now."), (306, 307, "Fine.")
        for mark in ("...", "\u266a", "- -"):
            for at in (296, 300, 500):
                line = (at, at + 2, mark)
                self.assertEqual(self._join([done], sorted([line, fine])), sorted([done, line, fine]))
                self.assertEqual(self._join([self.common, line], [self.common, fine])[0], self.common)

    def test_one_shared_word_cuts_no_promise(self):
        call = "I will call Robin."
        for start in (299, 300):
            agreed = (start, start + 1.5, "Yes, then I agree.")
            common = (294, 298, self.common[2])
            got = self._join([(294, 299.5, self.common[2] + " " + call)], [common, agreed], edge=298)
            self.assertEqual(got, [common, (298.033, 299.5, call), agreed])
            self._is_a_promise(call, 298.033, got)

    def test_generated_talk_loses_few_sentences(self):
        """Two windows of one invented talk, cut into segments otherwise, a sentence left out by one of them.

        No reader of clocks and words gets all of them back: the same sentence said twice within seconds, or a segment
        stamped over what it left out, can pass for one hearing. The bounds hold the rest: a rule that saves one
        example and cuts others shows here (the join before this case hurt 69 of the thousand, 25 of them gone).
        """
        said = ("I will call Robin.|I will send it tomorrow.|I can pay Alex on Monday.|I will send Robin the contract."
                "|Then I pay Alex the deposit by Friday.|Yes, I will send it tomorrow.|We sign on Friday.|The budget is open."
                "|We have no money left.|I want to see the lease.|Can we pay now?|It is late today.|Fine.|No.|I agree.|I will."
                "|We have now finished checking every line of the old agreement.").split("|")
        cases, hurt, gone = 1000, 0, 0
        for seed in range(cases):
            rng, talk, t = random.Random(seed), [], 284.0
            while t < 312:
                text = said[int(rng.random() * len(said))]
                end = t + len(text.split()) * (0.25 + rng.random() * 0.2)
                talk.append((t, end, text))
                t = end + (0.1, 0.3, 1.0)[int(rng.random() * 3)]
            windows = [s for s in talk if s[1] <= 308], [s for s in talk if s[0] >= 292]
            both = [s for s in windows[0] if s in windows[1]]
            missed, by = both[int(rng.random() * len(both))], int(rng.random() * 2)
            heard = []
            for n, rows in enumerate(windows):
                lines = [[]]
                for s in rows:
                    if n != by or s is not missed:
                        lines[-1].append(s)
                        if rng.random() < 0.5:
                            lines.append([])
                heard.append([{"start_s": ln[0][0], "end_s": ln[-1][1], "text": " ".join(s[2] for s in ln)} for ln in lines if ln])
            got = [ln["text"] for ln in tr.join(*heard, 300.0)]
            lost = [text for text in {s[2] for s in talk if s in windows[0] or s in windows[1]} if len(text.split()) >= 3 and
                    sum(ln.count(text) for ln in got) < sum(s[2].count(text) for s in talk if s in windows[0] or s in windows[1])]
            hurt += bool(lost)
            gone += any(not any(text in ln for ln in got) for text in lost)
        self.assertLessEqual(hurt, cases * 0.03)
        self.assertLessEqual(gone, cases * 0.005)


class CheckpointTests(TranscribeCase):
    def setUp(self):
        super().setUp()
        self.words = spoken((2, "One is here."), (27, PROMISE), (50, "Three is here."), (70, "Four is here."))
        self.pcm = sound_of(100)

    def test_a_failed_window_is_the_only_one_heard_again(self):
        self.b.say(self.pcm, self.words, fail=[2], raw={"at": [3], "text": "canary words no time"})
        folder = self.b.cut(self.pcm)
        for calls, why in ((2, "whisper_failed"), (3, "whisper_unread")):
            res = self.b.run()
            self.assertEqual((res["status"], res["parts"][0]["reason"], res["left"]), ("stopped", why, 1))
            self.assertEqual(len(self.b.calls()), calls)
            self.assertIsNone(self.b.lines())
            self.assertTrue((folder / "chunk-0000.wav").exists())
        res = self.b.run()
        self.assertEqual(len(self.b.calls()), res["parts"][0]["windows"] + 2)
        self.assertEqual(self._text(), " ".join(w for _, w in self.words))
        said = self.b.log.read_text(encoding="utf-8") + tr.format_transcribe(res, reclivelib.HOLDS)
        for word in ("canary", "contract", "Three"):
            self.assertNotIn(word, said)

    def test_a_checkpoint_that_does_not_read_starts_over(self):
        self.b.say(self.pcm, self.words)
        for text in ("{torn", '{"frames": 1, "windows": []}',
                     json.dumps({"frames": len(self.pcm) // 2, "windows": [{"from": 5, "to": 9, "lines": []}]})):
            (self.b.cut(self.pcm) / "checkpoint.json").write_text(text, encoding="utf-8")
            self.assertEqual(self.b.run()["status"], "done", text)
            self.assertEqual(self._text(), " ".join(w for _, w in self.words))

    def test_working_files_go_after_the_transcript(self):
        self.b.say(self.pcm, self.words)
        folder = self.b.cut(self.pcm)
        self.b.run()
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["captions.srt", "transcript.json"])
        self.assertEqual((folder / "transcript.json").stat().st_mode & 0o777, 0o600)
        self.assertEqual([p.name for p in reccutlib.work_dir(self.b.state, RID).iterdir()], ["parts"])
        part = self.b.row()["parts"][0]
        self.assertEqual((part["transcript_file"], part["transcribed"]),
                         (f"parts/{PID}/v1/transcript.json", "2026-12-30T12:00:00Z"))
        self.assertEqual(self.b.row()["actions"], ["kept"])
        n = len(self.b.calls())
        self.assertEqual(self.b.run(), {"status": "done", "parts": [], "left": 0})
        self.assertEqual(len(self.b.calls()), n)

    def test_the_pass_after_a_kill_and_the_close_clear_what_is_left(self):
        self.b.say(self.pcm, self.words)
        folder = self.b.cut(self.pcm)
        work = reccutlib.work_dir(self.b.state, RID)
        gone = subprocess.Popen([sys.executable, "-c", ""])
        gone.wait()
        dead, live, old = (work / f".staging-{p}-{h}" for p, h in ((gone.pid, "aa"), (os.getpid(), "bb"), (os.getpid(), "cc")))
        for d in (dead, live, old):
            write_wav(d / "window.wav", self.pcm[:3200])
        os.utime(old, (1, 1))
        write_wav(folder.parent / "v7" / "chunk-0000.wav", self.pcm[:3200])
        (folder / ".transcript.json.1.ab.tmp").write_text("half", encoding="utf-8")
        # killed after the transcript was written, before the row named it: nothing is heard again
        recordingslib.write_json_0600(folder / "transcript.json", {"lines": [], "transcribed": "2026-12-30T11:59:00Z"})
        self.assertEqual(self.b.run(), {"status": "done", "parts": [], "left": 0})
        self.assertEqual(self.b.calls(), [])
        self.assertEqual([d.exists() for d in (dead, live, old, folder.parent / "v7")], [False, True, False, False])
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["captions.srt", "transcript.json"])
        self.assertEqual(self.b.row()["parts"][0]["transcribed"], "2026-12-30T11:59:00Z")

        folder = self.b.cut(self.pcm, version=2)
        tr.sweep(self.b.state, RID)
        self.assertTrue((folder / "chunk-0000.wav").exists())
        tr.sweep(self.b.state, RID, closed=True)
        self.assertEqual([p.name for p in folder.iterdir()], ["captions.srt"])
        self.assertEqual(self.b.run()["parts"], [])     # closed unheard: not asked for again

    def test_a_close_while_a_window_is_heard_leaves_no_words(self):
        self.b.say(self.pcm, self.words)
        folder = self.b.cut(self.pcm)
        real = tr._hear

        def hear(*a):
            out = real(*a)
            if len(self.b.calls()) == 2:
                tr.sweep(self.b.state, RID, closed=True)
            return out
        with unittest.mock.patch.object(tr, "_hear", hear):
            self.assertEqual(self.b.run()["parts"][0]["reason"], "closed")
        self.assertEqual([p.name for p in folder.iterdir()], ["captions.srt"])
        (folder / "checkpoint.json").write_text("{}", encoding="utf-8")
        self.assertEqual(self.b.run()["parts"], [])
        self.assertEqual([p.name for p in folder.iterdir()], ["captions.srt"])

    def test_the_close_of_a_skipped_meeting_clears_its_sound_too(self):
        self.b.say(self.pcm, self.words)
        folder = self.b.cut(self.pcm)
        self.b.run(lambda: "due" if self.b.calls() else None)
        row = self.b.state / "meetings" / (RID + ".json")
        for owner, left in (("acme", 7), ("skipped", 1)):
            recordingslib.write_json_0600(row, dict(self.b.row(), owner=owner))
            tr.sweep(self.b.state, RID)
            self.assertTrue((folder / "checkpoint.json").exists())
            tr.sweep(self.b.state, RID, closed=True)
            self.assertEqual(len(list(folder.iterdir())), left, owner)
        self.assertEqual([p.name for p in folder.iterdir()], ["captions.srt"])
        recordingslib.write_json_0600(row, dict(self.b.row(), owner="own"))
        self.assertEqual(self.b.run()["parts"], [])         # placed again, it is not asked for again

    def test_a_row_set_aside_costs_no_transcript(self):
        self.b.say(self.pcm, self.words)
        folder = self.b.cut(self.pcm)
        self.b.run()
        row = self.b.state / "meetings" / (RID + ".json")
        row.replace(row.with_name(row.name + ".unread-ab12"))
        recordingslib.write_json_0600(row, {"id": RID, "kind": "event", "owner": "own"})
        self.assertEqual(self.b.run()["parts"], [])
        self.assertTrue((folder / "transcript.json").exists())

    def test_only_the_owners_own_and_the_version_that_stands(self):
        self.b.say(self.pcm, self.words)
        for owner in ("acme", "ask", "skipped"):
            folder = self.b.cut(self.pcm, owner=owner)
            self.assertRaises(reccutlib.CutRefused, self.b.run, rec_id=RID)
            self.assertEqual(self.b.run()["parts"], [])
            self.assertTrue((folder / "chunk-0000.wav").exists())
        self.assertEqual(self.b.calls(), [])
        for change, why in (({"owner": "acme"}, "not_own"), ({"parts": []}, "replaced")):
            self.b.cut(self.pcm)

            def hold(change=change):        # `whose` or `add` lands while the first window is asked about
                row = self.b.row()
                recordingslib.write_json_0600(self.b.state / "meetings" / (RID + ".json"), dict(row, **change))
            self.assertEqual(self.b.run(hold)["parts"][0]["reason"], why)
            self.assertIsNone(self.b.lines())

    def test_a_part_with_no_sound_is_said_and_another_run_waits_its_turn(self):
        self.b.say(self.pcm, self.words)
        (self.b.cut(self.pcm) / "chunk-0001.wav").unlink()
        self.assertEqual(self.b.run()["parts"][0]["reason"], "no_sound")
        self.b.cut(self.pcm)
        with tr._only_one(self.b.state) as alone:
            self.assertTrue(alone)
            self.assertEqual(self.b.run()["status"], "busy")
        self.assertEqual(self.b.run()["status"], "done")


class CancellationTests(TranscribeCase):
    """Real children prove cancellation owns startup, execution and cleanup before a retry takes the lock."""

    def _parent(self, phase, sig, version=1):
        root = self.b.root
        marker = root / ("spawned" if phase == "fork" else "worker-started")
        for name in ("spawned", "worker-started"):
            (root / name).unlink(missing_ok=True)
        pcm = sound_of(10)
        self.b.say(pcm, [])
        self.b.cut(pcm, version=version)
        worker = self.b.bin / "whisper-cli"
        worker.write_text(f'''#!{sys.executable}
import os, signal, time
from pathlib import Path
for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT):
    signal.signal(s, signal.SIG_IGN)
Path({str(root / 'worker-started')!r}).write_text(str(os.getpid()))
time.sleep(15)
''', encoding="utf-8")
        runner = root / "parent.py"
        runner.write_text('''import json, os, signal, sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import rectranscribelib as tr
root, phase, sig = Path(sys.argv[2]), sys.argv[3], int(sys.argv[4])
for s in tr.CANCEL_SIGNALS:
    signal.signal(s, signal.SIG_DFL)
if phase == "fork":
    real = os.fork
    def fork():
        pid = real()
        if pid:
            (root / "spawned").write_text(str(pid))
            os.kill(os.getpid(), sig)
        return pid
    os.fork = fork
if phase in ("exec", "timeout", "cleanup"):
    def stalled_exec(*_args):
        for s in tr.CANCEL_SIGNALS:
            signal.signal(s, signal.SIG_IGN)
        (root / "worker-started").write_text(str(os.getpid()))
        time.sleep(15)
    os.execv = stalled_exec
if phase in ("timeout", "cleanup"):
    tr.WHISPER_TIMEOUT_S = 0.2
if phase == "cleanup":
    real_end = tr._end_whisper
    def end(*args):
        os.kill(os.getpid(), sig)
        real_end(*args)
    tr._end_whisper = end
result = tr.transcribe(lambda: None, state_dir=root / "rec-state", log_path=root / "recordings.log",
                       whisper=tr.Whisper(str(root / "tools/whisper-cli"), str(root / "tools/model.bin"), ""))
print(json.dumps(result))
''', encoding="utf-8")
        proc = subprocess.Popen([sys.executable, str(runner), str(base.SEXTANT / "lib"), str(root), phase, str(int(sig))],
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        pid = None
        try:
            deadline = time.monotonic() + 5
            while not marker.exists() and proc.poll() is None and time.monotonic() < deadline:
                time.sleep(0.01)
            if not marker.exists() and proc.poll() is not None:
                out, err = proc.communicate(timeout=3)
                self.fail(f"worker never reached startup (parent exit {proc.returncode}): {err.decode()} {out.decode()}")
            self.assertTrue(marker.exists(), "worker never reached startup before the fixture deadline")
            # Wait out an incomplete tiny write before reading the worker's pid.
            while not marker.read_text().strip() and time.monotonic() < deadline:
                time.sleep(0.01)
            pid = int(marker.read_text())
            if phase not in ("fork", "timeout", "cleanup"):
                proc.send_signal(sig)
                self.assertEqual(self.b.run()["status"], "busy")
            out, err = proc.communicate(timeout=8)
            self.assertRaises(ProcessLookupError, os.kill, pid, 0)
            if phase == "timeout":
                self.assertEqual(proc.returncode, 0, err.decode())
                self.assertEqual(json.loads(out)["parts"][0]["reason"], "whisper_timeout")
            else:
                self.assertEqual(proc.returncode, 128 + sig, err.decode())
            self.assertFalse(list(reccutlib.work_dir(self.b.state, RID).glob(".staging-*")))
            worker.write_text(FAKE_WHISPER, encoding="utf-8")
            self.assertEqual(self.b.run()["status"], "done")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=3)
            if pid is not None:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            proc.stdout.close()
            proc.stderr.close()

    def test_each_cancellation_stops_the_worker_before_a_retry(self):
        for i, sig in enumerate(tr.CANCEL_SIGNALS, 1):
            with self.subTest(sig=sig):
                self._parent("execution", sig, version=i)

    def test_cancellation_during_fork_assignment_exec_and_timeout_cleanup(self):
        for i, phase in enumerate(("fork", "exec", "cleanup"), 1):
            with self.subTest(phase=phase):
                self._parent(phase, signal.SIGTERM, version=i)

    def test_a_stalled_exec_is_within_the_whisper_timeout(self):
        self._parent("timeout", signal.SIGTERM)

    def test_signal_arguments_use_numbers_with_python39_enum_spelling(self):
        class LegacySignal(int):
            def __str__(self):
                return "Signals.SIGTERM"
        self._parent("execution", LegacySignal(signal.SIGTERM))


def event(start_min, end_min, **kw):
    """An event MINUTES from now, the owner alone on it with no link unless KW says more."""
    at = [recordingslib.rfc3339(NOW + datetime.timedelta(minutes=m)) for m in (start_min, end_min)]
    return dict({"id": "e", "status": "confirmed", "start": {"dateTime": at[0]}, "end": {"dateTime": at[1]},
                 "organizer": {"email": base.CAL_A, "self": True},
                 "attendees": [{"email": base.CAL_A, "self": True, "responseStatus": "accepted"}]}, **kw)


LINK = {"hangoutLink": "https://video.example/x"}
GUEST = {"attendees": [{"email": base.CAL_A, "self": True}, {"email": base.STRANGER_U}]}
DECLINED = {"attendees": [{"email": base.CAL_A, "self": True, "responseStatus": "declined"}, {"email": base.STRANGER_U}]}


class LiveMeetingTests(TranscribeCase):
    def _hold(self, *events, navigator=False, mic=False):
        def asked(now):
            self.assertEqual(now, NOW)
            return {base.CAL_A: list(events), base.CAL_B: []}

        def heard():
            if isinstance(mic, Exception):
                raise mic
            return mic
        return reclivelib.hold(lambda: navigator, asked, recordingslib, mic=heard, clock=lambda: NOW)

    def test_what_holds_and_what_does_not(self):
        day = {"start": {"date": "2026-12-30"}, "end": {"date": "2026-12-31"}}
        for want, ev in (
            ("meeting", event(-30, 30, **LINK)), ("meeting", event(-30, 30, **GUEST)), ("meeting", event(0, 30, **LINK)),
            ("meeting", event(-30, 30, organizer={"email": base.STRANGER_U})),      # its guests are hidden
            ("due", event(10, 30, **LINK)), ("due", event(1, 30, **GUEST)),
            (None, event(11, 30, **LINK)), (None, event(-60, 0, **LINK)),
            (None, event(-30, 30)),                                                 # a solo block
            (None, event(5, 5)), (None, event(5, 5, **DECLINED)), ("due", event(5, 5, **LINK)),     # of no minutes
            (None, event(-30, 30, attendees=[{"email": base.CAL_B}])),              # with the owner's other calendar
            (None, event(-30, 30, **dict(LINK, **DECLINED))), (None, event(-30, 30, **dict(LINK, status="cancelled"))),
            (None, event(-30, 30, **dict(LINK, **day))),                            # all day, link and all
            (None, event(-30, 30, **dict(LINK, eventType="focusTime"))),
        ):
            with self.subTest(want=want, ev=ev):
                self.assertEqual(self._hold(ev), want)
        self.assertEqual(self._hold(event(5, 9, **LINK), event(-5, 9, **LINK)), "meeting")

    def test_a_meeting_past_its_end_and_signs_that_do_not_read(self):
        ended = event(-60, -5, **LINK)
        self.assertEqual(self._hold(ended, mic=True), "microphone")
        self.assertEqual(self._hold(ended, navigator=True), "navigator")
        self.assertIsNone(self._hold(ended))
        self.assertEqual(self._hold(mic=OSError("no answer")), "microphone_unread")
        self.assertEqual(self._hold(event(-5, 5, start={"dateTime": "no time"})), "calendar_unread")

        def fails(_now):
            raise RuntimeError("HTTP 500")
        self.assertEqual(reclivelib.hold(lambda: False, fails, recordingslib, mic=lambda: False), "calendar_unread")

        def cut_short(_now=None):
            raise http.client.IncompleteRead(b"")
        self.assertEqual(reclivelib.hold(lambda: False, cut_short, recordingslib, mic=lambda: False), "calendar_unread")
        self.assertEqual(reclivelib.hold(cut_short, lambda _now: {}, recordingslib, mic=lambda: False), "navigator")
        self.assertLess(tr.WHISPER_TIMEOUT_S, reclivelib.DUE_S)     # a window begun with none due ends before one starts

    def test_each_stops_the_transcriber_within_one_window_and_it_goes_on_after(self):
        words = spoken((2, "One is here."), (27, PROMISE), (60, "Three is here."))
        pcm = sound_of(100)
        for n, live in enumerate(({"navigator": True}, {"events": (event(-1, 30, **GUEST),)}, {"mic": True})):
            with self.subTest(live=live):
                self.b.say(pcm, words)
                self.b.cut(pcm, version=n + 1)
                before = len(self.b.calls())

                def hold(live=live, before=before):       # the meeting begins while the first window is heard
                    if len(self.b.calls()) == before:
                        return self._hold(event(-60, -5, **LINK))
                    return self._hold(*live.get("events", ()), navigator=live.get("navigator", False), mic=live.get("mic", False))
                res = self.b.run(hold)
                self.assertEqual((res["status"], res["parts"][0]["windows"], res["left"]), ("held", 1, 1))
                self.assertEqual(len(self.b.calls()), before + 1)
                self.assertIn("held reason=", self.b.log.read_text(encoding="utf-8"))
                self.assertEqual(self.b.run()["status"], "done")
                self.assertEqual(self._text(n + 1), " ".join(w for _, w in words))

    def test_one_due_holds_the_start(self):
        pcm = sound_of(10)
        self.b.say(pcm, [])
        self.b.cut(pcm)
        res = self.b.run(lambda: self._hold(event(9, 30, **LINK)))
        self.assertEqual((res["status"], res["parts"][0]["reason"], self.b.calls()), ("held", "due", []))

    def test_a_delayed_successful_read_uses_the_current_time(self):
        at, queried = [NOW], []

        def events(now):
            queried.append(now)
            at[0] += datetime.timedelta(seconds=65)
            return {base.CAL_A: [event(10.5, 40, **LINK)]}
        got = reclivelib.hold(lambda: False, events, recordingslib, mic=lambda: False, clock=lambda: at[0])
        self.assertEqual((got, queried), ("due", [NOW]))

    def test_a_slow_read_refreshes_the_horizon_before_clearing_the_mac(self):
        for delay, slow_again in ((60, False), (65, False), (65, True)):
            at, queried = [NOW], []

            def events(now):
                queried.append(now)
                at[0] += datetime.timedelta(seconds=delay if len(queried) == 1 or slow_again else 1)
                return {base.CAL_A: []}
            got = reclivelib.hold(lambda: False, events, recordingslib, mic=lambda: False, clock=lambda: at[0])
            self.assertEqual(queried, [NOW, NOW + datetime.timedelta(seconds=delay)])
            self.assertEqual(got, "calendar_unread" if slow_again else None)

    def test_a_refreshed_horizon_finds_a_meeting_beyond_the_first_query(self):
        at, queried = [NOW], []

        def events(now):
            queried.append(now)
            at[0] += datetime.timedelta(seconds=65 if len(queried) == 1 else 10)
            return {base.CAL_A: [] if len(queried) == 1 else [event(670 / 60, 40, **LINK)]}
        got = reclivelib.hold(lambda: False, events, recordingslib, mic=lambda: False, clock=lambda: at[0])
        self.assertEqual((got, len(queried)), ("due", 2))

    @unittest.skipUnless(sys.platform == "darwin", "reads a Mac's own audio devices")
    def test_macos_says_whether_the_microphone_is_in_use(self):
        with unittest.mock.patch.dict(os.environ):
            os.environ.pop("NAVIGATE_MIC_IN_USE", None)
            self.assertIn(reclivelib.mic_in_use(), (True, False))

    def test_the_device_walk_reads_the_answers_core_audio_gives(self):
        code = reclivelib._code
        # device: (bytes of input streams, running somewhere)
        for devices, want in (({7: (0, 1), 8: (4, 0)}, False), ({7: (0, 1), 8: (4, 1)}, True), ({}, False),
                              ({7: (None, 1), 8: (4, 1)}, True)):
            def size(obj, addr, _q, _qd, n, devices=devices):
                if addr._obj.selector == code("dev#"):
                    n._obj.value = 4 * len(devices)
                elif devices[obj][0] is None:
                    return code("!obj") - (1 << 32) if code("!obj") >> 31 else code("!obj")
                else:
                    self.assertEqual((addr._obj.selector, addr._obj.scope), (code("stm#"), code("inpt")))
                    n._obj.value = devices[obj][0]
                return 0

            def data(obj, addr, _q, _qd, n, buf, devices=devices):
                values = list(devices) if addr._obj.selector == code("dev#") else [devices[obj][1]]
                buf[:len(values)] = values
                n._obj.value = 4 * len(values)
                return 0
            self.assertEqual(reclivelib._mic_running(size, data), want, devices)
        self.assertRaises(OSError, reclivelib._mic_running, lambda *_a: -50, None)


class NavigatorSignalTests(unittest.TestCase):
    """Real navigator signal readers with filesystem and HTTP stand-ins; no sockets are needed."""

    def setUp(self):
        if not base.NAVIGATE.is_file():
            self.skipTest("bin/navigate is not present in this copy")
        # public-deps: optional — the guard above skips copies without bin/navigate
        self.nav = base._SUITE_COMMON.load_source("nav_s3_signals", str(base.NAVIGATE))
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.nav.HOME_DIR = Path(td.name) / "cache"
        self.nav.CAL_STATE = Path(td.name) / "calendar.json"

    def test_listing_failures_at_either_cache_level_hold_transcription(self):
        folder = self.nav.HOME_DIR / "m1"
        folder.mkdir(parents=True)
        (folder / "state.json").write_text('{"id":"m1"}', encoding="utf-8")
        real = os.scandir
        for refused in (self.nav.HOME_DIR, folder):
            def listing(path, refused=refused):
                if Path(path) == refused:
                    raise PermissionError("cannot list")
                return real(path)
            with self.subTest(refused=refused), unittest.mock.patch.object(os, "scandir", side_effect=listing):
                got = reclivelib.hold(self.nav.navigator_hears, lambda _now: {}, recordingslib, mic=lambda: False)
                self.assertEqual(got, "navigator")

    def test_missing_and_empty_caches_are_idle(self):
        self.assertFalse(self.nav.navigator_hears())
        self.nav.HOME_DIR.mkdir()
        self.assertFalse(self.nav.navigator_hears())

    def test_denied_pid_inspection_holds_but_an_absent_pid_is_idle(self):
        folder = self.nav.HOME_DIR / "m1"
        folder.mkdir(parents=True)
        started = self.nav.started_at(os.getpid())
        self.assertTrue(started)
        for failure, began, want in ((PermissionError("refused"), started, "navigator"), (ProcessLookupError("gone"), started, None),
                                     (PermissionError("refused"), None, "navigator"),
                                     (PermissionError("another user's"), "Mon Dec 28 09:00:00 2026", None)):     # the pid used again
            (folder / "state.json").write_text(json.dumps({"id": "m1", "pid": os.getpid(), "pid_started": began}))
            with self.subTest(failure=failure, began=began), unittest.mock.patch.object(self.nav.os, "kill", side_effect=failure):
                got = reclivelib.hold(self.nav.navigator_hears, lambda _now: {}, recordingslib, mic=lambda: False)
                self.assertEqual(got, want)

    def _calendar_hold(self, *bodies):
        replies = []
        for raw in bodies:
            response = unittest.mock.MagicMock()
            response.__enter__.return_value = response
            response.status, response.read.return_value = 200, raw
            replies.append(response)
        with unittest.mock.patch.object(self.nav, "token_load", return_value={"ok": True}), \
                unittest.mock.patch.object(self.nav, "access_token", return_value="at1"), \
                unittest.mock.patch.object(self.nav, "CAL_SOURCES", (base.CAL_A,)), \
                unittest.mock.patch.object(self.nav.urllib.request, "urlopen", side_effect=replies):
            return reclivelib.hold(lambda: False, self.nav.events_due, recordingslib,
                                   mic=lambda: False, clock=lambda: NOW)

    def test_malformed_calendar_bytes_and_shapes_hold_transcription(self):
        for raw in (b"{torn", b"[]", b'{"items":"torn"}', b"null", b'{"items":[null]}', b"{}", b""):
            with self.subTest(raw=raw):
                self.assertEqual(self._calendar_hold(raw), "calendar_unread")
        self.assertEqual(self._calendar_hold(b'{"items":[],"nextPageToken":"more"}', b"{torn"), "calendar_unread")

    def test_a_well_formed_calendar_reply_still_clears_or_holds(self):
        self.assertIsNone(self._calendar_hold(b'{"items":[]}'))
        self.assertIsNone(self._calendar_hold(b'{"kind":"calendar#events"}'))
        raw = json.dumps({"items": [event(-1, 20, **LINK)]}).encode()
        self.assertEqual(self._calendar_hold(raw), "meeting")

    def test_missing_or_mixed_time_bounds_are_an_unreadable_calendar(self):
        for bounds in ({"end": {}}, {"start": {}}, {"end": None},
                       {"end": {"date": "2026-12-31"}},
                       {"start": {"date": "2026-12-30"}, "end": {"date": "bad"}},
                       {"start": {"date": "2026-12-30", "dateTime": ""}, "end": {"date": "2026-12-31"}},
                       {"start": {"dateTime": "2026-12-30T13:00:00Z"}}):
            with self.subTest(bounds=bounds):
                raw = json.dumps({"items": [event(-5, 20, **dict(LINK, **bounds))]}).encode()
                self.assertEqual(self._calendar_hold(raw), "calendar_unread")
        day = {"start": {"date": "2026-12-30"}, "end": {"date": "2026-12-31"}}
        self.assertIsNone(self._calendar_hold(json.dumps({"items": [event(-5, 20, **dict(LINK, **day))]}).encode()))

    def test_manual_navigator_calls_hold_even_without_guests_or_a_conference_link(self):
        nav_id = "nav-calendar"
        self.nav.CAL_STATE.write_text(json.dumps({"navigator": nav_id}))
        for start, want, change in ((5, "due", {}), (-5, "meeting", {}), (11, None, {}),
                                    (5, None, DECLINED), (5, None, {"status": "cancelled"}),
                                    (5, None, {"extendedProperties": {"private": {}}}),
                                    (5, None, {"start": {"date": "2026-12-30"}, "end": {"date": "2026-12-31"}})):
            with self.subTest(start=start, want=want, change=change):
                manual = self.nav.companion_body("Invented call", event(start, 20)["start"], event(start, 20)["end"],
                                                 "https://launch.example/call", {"navigator_manual": "1"})
                manual.update(change)
                body = json.dumps({"items": [manual]}).encode()
                self.assertEqual(self._calendar_hold(b'{"items":[]}', body), want)
        seen = []
        real_list = self.nav.list_events
        def listed(*args, **kwargs):
            seen.append((args, kwargs))
            return real_list(*args, **kwargs)
        with unittest.mock.patch.object(self.nav, "list_events", side_effect=listed):
            self.assertIsNone(self._calendar_hold(b'{"items":[]}', b'{"items":[]}'))
        self.assertEqual([args[1] for args, _ in seen], [base.CAL_A, nav_id])
        self.assertEqual(seen[1][0][5], {"privateExtendedProperty": "navigator_manual=1"})
        self.assertTrue(all(kwargs["strict"] for _, kwargs in seen))

    def test_an_unreadable_manual_calendar_cannot_clear_the_hold(self):
        for raw in ("{torn", "[]", '{"navigator":42}'):
            with self.subTest(raw=raw):
                self.nav.CAL_STATE.write_text(raw)
                self.assertEqual(self._calendar_hold(b'{"items":[]}'), "calendar_unread")
        self.nav.CAL_STATE.write_text('{"navigator":"nav-calendar"}')
        self.assertEqual(self._calendar_hold(b'{"items":[]}', b'{torn'), "calendar_unread")


class NavigateTranscribeTests(base.NavigateRecordingsCLITests):
    """`navigate recordings transcribe` against the stub Google; the base class's own cases run in their own file."""

    def setUp(self):
        super().setUp()
        self.b = Bench(self.root)
        self.state = self.b.state
        self.pcm = sound_of(12)
        self.b.say(self.pcm, spoken((1, PROMISE)))
        self.b.cut(self.pcm)

    def _env(self, stub):
        env = super()._env(stub)
        env.pop("WHISPER_VAD", None)
        env.update({"WHISPER_BIN": self.b.whisper.exe, "WHISPER_MODEL": self.b.whisper.model,
                    "NAVIGATE_CALENDAR_STATE": str(self.root / "calendar.json"),
                    "NAVIGATE_HOME": str(self.root / "nav"), "NAVIGATE_MIC_IN_USE": "0"})
        return env

    def _go(self, events=(), **env):
        with base._StubGoogle({base.CAL_A: list(events), base.CAL_B: []}) as stub:
            r = self._run(stub, "recordings", "transcribe", "--json", **env)
        self.assertNotIn("Traceback", r.stderr)
        self.assertNotIn("contract", r.stdout + r.stderr + (self.log.read_text(encoding="utf-8") if self.log.exists() else ""))
        return r, stub.requests

    def test_no_request_carries_sound(self):
        got, elsewhere = [], socket.socket()
        elsewhere.bind(("127.0.0.1", 0))
        elsewhere.listen(8)
        self.addCleanup(elsewhere.close)

        def take():
            while True:
                try:
                    c, _ = elsewhere.accept()
                except OSError:
                    return
                got.append(c.recv(4096))
                c.close()
        threading.Thread(target=take, daemon=True).start()
        away = "http://127.0.0.1:%d" % elsewhere.getsockname()[1]      # any other host would be asked for through here
        r, asked = self._go(**{k: away for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")})
        self.assertEqual((r.returncode, json.loads(r.stdout)["status"]), (0, "done"), r.stderr)
        self.assertEqual(len(self.b.calls()), 1)
        self.assertEqual(got, [])
        self.assertEqual({(q["method"], q["path"]) for q in asked}, {
            ("POST", "/token"), ("GET", f"/api/calendars/{base.CAL_A}/events"), ("GET", f"/api/calendars/{base.CAL_B}/events")})
        for q in asked:
            self.assertLess(len(q["body"]) + len(json.dumps(q["query"])), 500)
            self.assertEqual(bool(q["body"]), q["method"] == "POST")

    def test_a_meeting_on_this_mac_holds_the_verb(self):
        now = datetime.datetime.now(UTC)
        live = dict(event(0, 0, **LINK), start={"dateTime": recordingslib.rfc3339(now - datetime.timedelta(minutes=5))},
                    end={"dateTime": recordingslib.rfc3339(now + datetime.timedelta(minutes=30))}, summary="canary contract")
        nav = self.root / "nav" / "m1"
        nav.mkdir(parents=True)
        started = subprocess.run(["ps", "-o", "lstart=", "-p", str(os.getpid())], capture_output=True, text=True, timeout=10,
                                 env=dict(os.environ, LC_ALL="C", LANG="C", TZ="UTC")).stdout.split()
        state = nav / "state.json"
        once = self.root / "ps-once"            # a `ps` that says nothing the first time it is asked, as on a loaded Mac
        once.mkdir()
        (once / "ps").write_text(f"#!/bin/sh\n[ -e {once}/asked ] || {{ : > {once}/asked; exit 1; }}\nexec {shutil.which('ps')} \"$@\"\n")
        (once / "ps").chmod(0o755)
        mine = {"id": "m1", "pid": os.getpid(), "pid_started": " ".join(started)}
        for why, events, env, st in (
            ("meeting", [live], {}, None), ("microphone", [], {"NAVIGATE_MIC_IN_USE": "1"}, None),
            ("navigator", [], {}, mine), ("navigator", [], {"PATH": f"{once}:{os.environ['PATH']}"}, mine), ("navigator", [], {}, "[1]"),
            ("navigator", [], {}, {"id": "m1", "pid": os.getpid(), "pid_started": None}), ("navigator", [], {}, "{torn"),
            ("calendar_unread", [], {"NAVIGATE_TOKEN_FILE": str(self.root / "none")}, {"id": "m1", "pid": 2 ** 22 + 1, "pid_started": "x"}),
        ):
            with self.subTest(why=why):
                state.write_text(st if isinstance(st, str) else json.dumps(st or {}), encoding="utf-8")
                r, _ = self._go(events, **env)
                res = json.loads(r.stdout)
                self.assertEqual((r.returncode, res["status"], res["parts"][0]["reason"]), (0, "held", why), r.stderr)
        self.assertEqual(self.b.calls(), [])

    def test_a_failed_part_is_exit_1_beside_a_held_one(self):
        self.b.say(self.pcm, [], fail=[1])
        self.b.cut(self.pcm, rid="rec-" + "3" * 16, end="2026-12-30T12:00:00Z")
        nav = self.root / "nav" / "m1"
        nav.mkdir(parents=True)
        whisper = self.b.bin / "whisper-cli"        # navigator starts while the first part is heard
        whisper.write_text(whisper.read_text(encoding="utf-8").replace(
            "    sys.stderr.write", f"    open({str(nav / 'state.json')!r}, 'w').write('torn')\n    sys.stderr.write"), encoding="utf-8")
        r, _ = self._go()
        res = json.loads(r.stdout)
        self.assertEqual((r.returncode, res["status"], [p["reason"] for p in res["parts"]]), (1, "held", ["whisper_failed", "navigator"]))

    def test_refusals_and_failures_are_one_line(self):
        with base._StubGoogle({base.CAL_A: [], base.CAL_B: []}) as stub:
            r = self._run(stub, "recordings", "transcribe", "rec-" + "2" * 16)
            self.assertEqual((r.returncode, r.stdout, r.stderr.count("\n")), (1, "", 1), r.stderr)
            r = self._run(stub, "recordings", "transcribe", WHISPER_BIN="whisper-that-is-not-here")
            self.assertEqual((r.returncode, r.stdout), (1, ""))
            self.assertIn("whisper-cli or its model is missing", r.stderr)
            self.b.say(self.pcm, [], fail=[1])
            r = self._run(stub, "recordings", "transcribe", RID)
            self.assertEqual((r.returncode, r.stderr), (1, ""))
            self.assertIn("stopped  whisper_failed\nparts left: 1", r.stdout)
            r = self._run(stub, "recordings", "transcribe")
            self.assertEqual((r.returncode, r.stdout), (0, f"{RID}  {PID}  v1  done  heard=12s  windows=1  lines=0\nparts left: 0\n"))


for _name in dir(base.NavigateRecordingsCLITests):      # inherited cases would run twice
    if _name.startswith("test_"):
        setattr(NavigateTranscribeTests, _name, None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
