"""step_publish's cases (queue-root-cause S24): a fleet of stand-ins over the publisher's own rules (tugpublish.py), the
skipper's schema from the real `helm skipper --status`; run by step-report.sh, which owns the HOME, config and registry."""
import copy
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

T, TOOL = Path(sys.argv[1]), sys.argv[2]
sys.path.insert(0, str(Path(TOOL).resolve().parent.parent / "lib"))
import find_core  # noqa: E402

sys.path.insert(0, str(Path(find_core.require()).parent / "tests"))
import own_config  # noqa: E402

own_config.own(str(T), "step-report.sh")
import common  # noqa: E402
import step_publish as sp  # noqa: E402

absent = [x for x in ("tugpublish.py", "hail", "helm") if common.tool(x) is None]
if absent:
    print("skip: the publication's cases, no %s in this copy" % ", ".join(absent))
    sys.exit(0)
tp = common.load_source("publish_tp", str(common.tool("tugpublish.py")))
hail = common.load_source("publish_hail", str(common.tool("hail")))
DAY = 86400
NOW = 1799500000
ROLLOUT, SINCE = NOW - 20 * DAY, NOW - 16 * DAY
UNTIL = SINCE + 14 * DAY
ASK = sp.Ask("shop", ROLLOUT, SINCE, UNTIL)
SID = "11111111-2222-3333-4444-555555555555"
FIELD = "s1"


def verdict(result, numerator=10, denominator=25, why=()):
    return {"result": result, "numerator": numerator, "denominator": denominator, "why": list(why),
            "gates": {"built": {"judged": 5, "qualified": 1}, "cap": {"judged": 9, "qualified": 9}, "land": {"judged": 3, "qualified": 1}}}


def status(scope="shop", session=SID, alive=True, lapsed=False, record=True, holder=None):
    ship = {"plan": "p", "gen": 1, "lapsed": lapsed, "session": session, "session_alive": alive}
    return {"scopes": [{"scope": scope, "ships": 1, "record": {"session": session, "scope": scope, "space": "@o/page"} if record else None,
                        "holders": [{"holder": holder or "skipper · " + scope, "session": session, "pid": 1, "alive": alive, "since": 1, "ships": [ship]}]}],
            "unreadable": []}


class Fleet:
    """dispatch-queue's `tug`, helm's status and hail, as `run` calls them. The receipt follows the publisher's own rules."""

    def __init__(self):
        self.doc, self.calls, self.hails, self.status = {}, [], [], status()
        self.exits, self.hail = [], {"verdict": "delivered", "why": ""}   # EXITS: the next publications', 0 where none is left
        self.unread = False

    def __call__(self, tool, args, seconds, env):
        self.calls.append((tool, *args))
        if tool == "helm":
            return 0, json.dumps(self.status), ""
        if tool == "hail":
            self.hails.append((args, env))
            return {"delivered": 0, "queued": 0, "held": 0, "refused": 2}.get(self.hail.get("verdict"), 3), json.dumps(self.hail), "its words"
        if args[1] == "receipt":
            rows = self.doc.get("scopes", {}).get("shop", {})
            return (4, "", "no answer") if self.unread else (3, json.dumps({"ok": False, "why": "dry", "word": "shop", "receipts": rows}), "")
        a = dict(zip(args[3::2], args[4::2]))
        return self.publish(a["--result"], int(a["--rollout"]), int(a["--since"]), int(a["--until"]), a.get("--report", ""), "--dry-run" in args)

    def publish(self, result, rollout, since, until, report, dry):
        code = self.exits.pop(0) if self.exits else 0   # None: it did not answer
        try:
            if report == "sent" and tp.deliver(self.doc, "shop", FIELD, until):
                if code == 0 and not dry:
                    self.doc = tp.deliver(self.doc, "shop", FIELD, until)
                return code, "marked", "words of %s" % code if code != 0 else ""
            row = {"id": "x%d" % len(self.calls), "host": "h", "rollout": rollout, "since": since, "until": until, "result": result, "at": NOW}
            doc = tp.invalidate(self.doc, "shop", FIELD, row, report, [], [])
        except tp.Held as x:
            return 2, "", "refused: %s" % x
        if code == 2 or dry:
            return code, "", "words of %s" % code
        self.doc = doc if code != 0 else tp.verify(doc, "shop", FIELD, row, NOW)
        return code, "published" if code == 0 else "", "words of %s" % code if code != 0 else ""

    @property
    def row(self):
        return self.doc.get("scopes", {}).get("shop", {}).get(FIELD)

    def published(self):
        return [c[c.index("--result") + 1] + (":" + c[c.index("--report") + 1] if "--report" in c else "") for c in self.calls if "publish" in c]


class Write(unittest.TestCase):
    def setUp(self):
        self.fleet, self.folder, self.said = Fleet(), Path(tempfile.mkdtemp(dir=T)) / "step-verdicts", []

    def write(self, got, ask=ASK, now=NOW):
        self.said = []
        try:
            return sp.write(got, ask, self.fleet, self.folder, now, self.said.append)
        except sp.Stop as x:
            self.said.append(str(x))
            return x.code

    def test_a_pass_is_published_and_told_to_nobody(self):
        self.assertEqual(self.write(verdict("pass", 14)), 0)
        self.assertEqual((self.fleet.published(), self.fleet.row["state"], self.fleet.hails), (["pass"], "verified", []))
        call = next(c for c in self.fleet.calls if "publish" in c)
        self.assertEqual(call[1:6], ("tug", "publish", "tug-s1", "--project", "shop"))
        self.assertEqual([call[call.index(k) + 1] for k in ("--rollout", "--since", "--until")], [str(x) for x in (ROLLOUT, SINCE, UNTIL)])
        self.assertIn("14 of 25", call[call.index("--why") + 1])
        self.assertEqual(list(self.folder.glob("*.json")), [])

    def test_a_miss_is_told_once_and_marked(self):
        self.assertEqual(self.write(verdict("fail")), 0)
        self.assertEqual(self.fleet.published(), ["fail:owed", "fail:sent"])
        self.assertEqual((self.fleet.row["owed"], self.fleet.row["sent_until"]), ([], UNTIL))
        (args, env), = self.fleet.hails
        self.assertEqual((args[0], args[1:5], "--no-file" in args), (SID, ["--kind", "report", "--when", "now"], True))
        self.assertEqual((env["HAIL_SPACE"], env["HAIL_FROM"]), ("@o/page", "step-report"))
        self.assertFalse({"--about", "--thread"} & set(args))
        self.assertIn("10 of 25", args[-1])
        self.assertIn("8 of the judged, 2 of them such", args[-1])   # the built and land gates' sums
        self.assertEqual(self.write(verdict("fail")), 0)   # the same line again
        self.assertEqual((len(self.fleet.hails), self.fleet.row["owed"], self.fleet.row["state"]), (1, [], "verified"))

    def test_the_report_is_one_hail_takes_and_names_nothing(self):
        text = sp.miss(ASK, {"numerator": 123456, "denominator": 987654, "early": 8, "early_qualified": 2}, True)
        self.assertIsNone(hail.text_refusal(text))
        self.assertNotIn("shop", text)
        self.assertIn("123456 of 987654", text)
        self.assertIn("8 of the judged, 2 of them such", text)
        self.assertIn("Window 2026-12-24T13:06Z to 2027-01-07T13:06Z", text)

    def test_an_unread_window_writes_nothing(self):
        self.assertEqual(self.write(verdict("unread", why=["few", "coverage"])), 4)
        self.assertEqual((self.fleet.published(), self.fleet.hails, list(self.folder.glob("*.json"))), ([], [], []))
        self.assertIn("few coverage", self.said[-1])

    def test_an_old_window_is_stale_but_what_it_left_is_settled(self):
        late = UNTIL + sp.FRESH + 1
        self.assertEqual((self.write(verdict("pass"), now=late), self.fleet.published()), (2, []))
        self.assertEqual(self.write(verdict("pass"), now=late - 1), 0)
        for left in ("unverified", "owed"):
            with self.subTest(left=left):
                self.setUp()
                self.fleet.exits, self.fleet.hail["verdict"] = [3] if left == "unverified" else [], "refused"
                self.assertEqual(self.write(verdict("fail")), 3 if left == "unverified" else 5)
                self.fleet.hail["verdict"] = "delivered"
                self.assertEqual((self.write(verdict("fail"), now=late), self.fleet.row["owed"], self.fleet.row["state"]), (0, [], "verified"))

    def test_a_write_that_fails_says_what_stands_and_hails_nobody(self):
        for code, want in ((2, 2), (3, 3), (4, 4), (1, 4), (None, 4)):
            for result in ("pass", "fail"):
                with self.subTest(code=code, result=result):
                    self.setUp()
                    self.fleet.exits = [code]
                    self.assertEqual(self.write(verdict(result)), want)
                    self.assertEqual((self.fleet.hails, len(self.fleet.published())), ([], 1))
                    self.assertTrue(any(x == "words of %s" % code for x in self.said))
                    self.assertTrue(any(sp.STANDS[want] in x for x in self.said))

    def test_no_live_holder_keeps_the_report_owed(self):
        named = status(record=False)
        named["scopes"][0]["holders"][0]["ships"].append({"plan": "q", "gen": 2, "lapsed": False, "session": "other", "session_alive": True})
        for got in (status(alive=False), status(lapsed=True), status(scope="other"), status(holder="yard"), status(session=None), named,
                    {"scopes": [], "unreadable": []}, {"scopes": [{"scope": "shop"}]}, [], None):
            with self.subTest(got=got):
                self.setUp()
                self.fleet.status = got
                self.assertEqual(self.write(verdict("fail")), 5)
                self.assertEqual((self.fleet.hails, self.fleet.row["owed"], self.fleet.row["state"]), ([], [UNTIL], "verified"))
                self.assertEqual(any("two live sessions" in x for x in self.said), got is named)
                self.assertEqual(self.write(verdict("pass", 20)), 5)   # what was published stands: no pass takes its place

    def test_a_skipper_with_no_page_gets_none_this_process_was_handed(self):
        self.fleet.status["scopes"][0]["record"].pop("space")
        with mock.patch.dict(os.environ, {"HAIL_SPACE": "@o/another"}):
            self.assertEqual(self.write(verdict("fail")), 0)
        self.assertNotIn("HAIL_SPACE", self.fleet.hails[0][1])

    def test_a_failed_delivery_is_tried_again_with_the_counts_as_published(self):
        for got in ({"verdict": "refused", "why": "at work"}, {"verdict": "unreachable"}, {}):
            with self.subTest(got=got):
                self.setUp()
                self.fleet.hail = got
                self.assertEqual((self.write(verdict("fail")), self.fleet.row["owed"]), (5, [UNTIL]))
                self.fleet.hail = {"verdict": "held"}
                self.assertEqual(self.write(verdict("unread", 1, 2, ["unplaced"])), 0)   # the logs say otherwise by now
                self.assertEqual(self.fleet.published(), ["fail:owed", "fail:sent"])
                self.assertEqual((len(self.fleet.hails), self.fleet.row["owed"]), (2, []))
                self.assertIn("10 of 25", self.fleet.hails[-1][0][-1])

    def test_a_delivery_that_was_not_marked_is_not_sent_again(self):
        for code in (2, 3, 4):
            with self.subTest(code=code):
                self.setUp()
                self.fleet.exits = [0, code]
                self.assertEqual((self.write(verdict("fail")), self.fleet.row["owed"]), (5, [UNTIL]))
                if code == 4:   # and an older writer dropped the receipt since
                    self.fleet.doc = {}
                self.assertEqual((self.write(verdict("fail")), len(self.fleet.hails), self.fleet.row["owed"]), (0, 1, []))

    def test_owed_from_another_host_is_told_only_from_a_window_that_reads_so_here(self):
        self.fleet.hail = {"verdict": "refused"}
        self.write(verdict("fail"))
        self.folder = self.folder / "elsewhere"
        self.assertEqual(self.write(verdict("unread", why=["coverage"])), 4)
        self.assertIn("the host that published", self.said[-1])
        self.assertEqual(self.write(verdict("pass", 20)), 2)   # the publisher's own refusal
        self.fleet.hail = {"verdict": "delivered"}
        self.assertEqual((self.write(verdict("fail")), self.fleet.published()[-1]), (0, "fail:sent"))

    def test_a_dry_run_writes_nothing(self):
        dry = ASK._replace(dry=True)
        for result in ("pass", "fail"):
            self.assertEqual(self.write(verdict(result), dry), 0)
        self.assertEqual((self.fleet.doc, self.fleet.hails, self.folder.exists()), ({}, [], False))
        self.assertTrue(all("--dry-run" in c for c in self.fleet.calls if "publish" in c))
        self.assertTrue(any("would hail" in x for x in self.said))
        self.fleet.hail = {"verdict": "refused"}
        self.write(verdict("fail"))
        for code in (2, 4):   # the mark's own preview
            self.fleet.exits = [code]
            self.assertEqual(self.write(verdict("fail"), dry), code)
        before, files = copy.deepcopy(self.fleet.doc), [p.read_text() for p in self.folder.glob("*.json")]
        self.assertEqual(self.write(verdict("fail"), dry), 0)
        self.assertEqual((self.fleet.doc, [p.read_text() for p in self.folder.glob("*.json")], len(self.fleet.hails)), (before, files, 1))
        self.fleet.status = status(alive=False)
        self.assertEqual(self.write(verdict("fail"), dry), 5)

    def test_a_receipt_or_kept_counts_that_do_not_read_stop_it(self):
        self.fleet.unread = True
        self.assertEqual((self.write(verdict("fail")), self.fleet.published()), (4, []))
        self.fleet.unread = False
        self.folder.mkdir(exist_ok=True)
        (self.folder / ("tug-s1-shop-%d.json" % UNTIL)).write_text("{")
        self.assertEqual((self.write(verdict("fail")), self.fleet.published()), (2, []))
        self.folder = self.folder / ("tug-s1-shop-%d.json" % UNTIL) / "x"   # a file where the folder would be
        self.assertEqual((self.write(verdict("fail")), self.fleet.published()), (2, []))

    def test_a_receipt_gone_or_unread_after_the_publication_leaves_the_report_to_be_told(self):
        for how in ("gone", "unread"):
            with self.subTest(how=how):
                self.setUp()
                def cut(*a, how=how, fleet=self.fleet, real=self.fleet.publish):
                    got = real(*a)
                    fleet.doc, fleet.unread = ({}, False) if how == "gone" else (fleet.doc, True)
                    return got
                with mock.patch.object(self.fleet, "publish", cut):
                    self.assertEqual((self.write(verdict("fail")), self.fleet.hails), (5, []))
                self.fleet.unread = False
                self.assertEqual((self.write(verdict("fail")), len(self.fleet.hails), self.fleet.row["owed"]), (0, 1, []))

    def test_a_caller_that_has_gone_is_no_second_report(self):
        self.fleet.hail = {"verdict": "refused"}
        self.write(verdict("fail"))
        self.fleet.hail = {"verdict": "delivered"}
        with self.assertRaises(BrokenPipeError):
            sp.write(verdict("fail"), ASK, self.fleet, self.folder, NOW, mock.Mock(side_effect=BrokenPipeError))
        self.assertEqual((self.write(verdict("fail")), len(self.fleet.hails), self.fleet.row["owed"]), (0, 2, []))   # the refused one, and one

    def test_two_runs_tell_it_once(self):
        real, second = self.fleet.__call__, []
        def slow(tool, *a):
            if tool == "hail":
                said = []
                with self.assertRaises(sp.Stop) as x:
                    sp.write(verdict("fail"), ASK, self.fleet, self.folder, NOW, said.append)
                second.append(x.exception.code)
            return real(tool, *a)
        self.assertEqual((sp.write(verdict("fail"), ASK, slow, self.folder, NOW, self.said.append), second, len(self.fleet.hails)), (0, [2], 1))

    def test_an_off_published_since_is_not_called_a_fail(self):
        self.fleet.hail = {"verdict": "refused"}
        self.write(verdict("fail"))
        self.fleet.publish("off", ROLLOUT, SINCE, UNTIL, "", False)
        self.fleet.hail = {"verdict": "delivered"}
        self.assertEqual((self.write(verdict("fail")), self.fleet.row["result"], self.fleet.row["owed"]), (0, "off", []))
        self.assertIn("It was published as a fail. Nothing", self.fleet.hails[-1][0][-1])

    def test_an_off_left_unverified_is_not_turned_into_a_fail(self):
        self.fleet.hail = {"verdict": "refused"}
        self.write(verdict("fail"))
        self.assertIn("keeps the tug dry", self.fleet.hails[-1][0][-1])
        self.fleet.exits, self.fleet.hail = [3], {"verdict": "delivered"}
        self.fleet.publish("off", ROLLOUT, SINCE, UNTIL, "", False)
        self.assertEqual(self.write(verdict("unread", why=["few"]), now=UNTIL + sp.FRESH + 1), 0)
        self.assertEqual((self.fleet.published(), self.fleet.row["result"], self.fleet.row["state"], self.fleet.row["owed"]),
                         (["fail:owed", "fail:sent"], "off", "writing", []))

    def test_a_window_set_off_stays_off_once_its_report_was_told(self):
        for state, code in (("verified", 0), ("writing", 3)):
            with self.subTest(state=state):
                self.setUp()
                self.assertEqual(self.write(verdict("fail")), 0)
                self.fleet.exits = [code]
                self.fleet.publish("off", ROLLOUT, SINCE, UNTIL, "", False)
                for dry in (True, False):
                    self.assertEqual(self.write(verdict("fail"), ASK._replace(dry=dry)), 2)
                self.assertEqual((self.fleet.row["result"], self.fleet.row["state"], len(self.fleet.hails)), ("off", state, 1))
                self.assertIn("by hand", self.said[-1])

    def test_counts_that_were_never_published_are_not_told_for_another_host_s(self):
        here, there = self.folder, self.folder.with_name("there")
        with mock.patch.object(self.fleet, "publish", return_value=(4, "", "no road")):
            self.assertEqual((self.write(verdict("fail", 1, 21)), list(here.glob("*.json"))), (4, []))
        self.folder, self.fleet.hail = there, {"verdict": "refused"}
        self.assertEqual(self.write(verdict("fail", 9, 30)), 5)
        self.folder, self.fleet.hail = here, {"verdict": "delivered"}
        self.assertEqual(self.write(verdict("fail", 9, 30)), 0)
        self.assertIn("9 of 30", self.fleet.hails[-1][0][-1])
        self.setUp()   # one that did reach the queue, though its exit could not tell
        self.fleet.exits = [4]
        self.assertEqual((self.write(verdict("fail")), len(list(self.folder.glob("*.json")))), (4, 1))
        self.setUp()   # nor could the receipt
        def dark(*a, fleet=self.fleet, real=self.fleet.publish):
            fleet.unread = True
            return (4, *real(*a)[1:])
        with mock.patch.object(self.fleet, "publish", dark):
            self.assertEqual((self.write(verdict("fail")), len(list(self.folder.glob("*.json")))), (4, 1))

    def test_an_owed_report_is_told_with_the_rollout_it_was_published_with(self):
        self.fleet.hail = {"verdict": "refused"}
        self.write(verdict("fail"))
        self.fleet.hail = {"verdict": "delivered"}
        other = ASK._replace(rollout=ROLLOUT - DAY)
        self.assertEqual((self.write(verdict("fail"), other), len(self.fleet.hails)), (2, 1))
        self.assertIn(str(ROLLOUT), self.said[-1])
        later = ASK._replace(since=SINCE + DAY, until=UNTIL + DAY)   # a newer window is the row's now
        self.fleet.publish("fail", ROLLOUT, later.since, later.until, "owed", False)
        self.assertEqual((self.write(verdict("fail"), other), len(self.fleet.hails)), (2, 1))
        self.assertEqual((self.write(verdict("fail")), self.fleet.row["owed"]), (0, [later.until]))

    def test_a_fail_the_publisher_refused_leaves_no_counts(self):
        self.fleet.exits = [2]
        self.write(verdict("fail"))
        self.assertEqual(list(self.folder.glob("*.json")), [])
        for got, late, want in ((verdict("fail"), UNTIL + sp.FRESH + 1, 2), (verdict("unread", why=["few"]), NOW, 4)):
            self.assertEqual(self.write(got, now=late), want)
            self.assertNotIn("by hand", self.said[-1])
        self.write(verdict("fail"))   # told, and then a repeat refused: what was published is kept
        self.fleet.exits = [2]
        self.assertEqual(self.write(verdict("fail", 9, 30)), 2)
        kept, = self.folder.glob("*.json")
        self.assertEqual({k: json.loads(kept.read_text())[k] for k in ("numerator", "hailed")}, {"numerator": 10, "hailed": True})

    def test_a_delivery_neither_kept_nor_marked_promises_nothing(self):
        self.fleet.hail = {"verdict": "refused"}
        self.write(verdict("fail"))
        self.fleet.hail, self.fleet.exits = {"verdict": "delivered"}, [4]
        with mock.patch.object(sp, "_keep", side_effect=OSError):
            self.assertEqual(self.write(verdict("fail")), 5)
        self.assertTrue(any("hails again" in x for x in self.said))
        self.assertFalse(any("no second one" in x for x in self.said))

    def test_a_receipt_an_older_writer_dropped_names_the_way_on(self):
        self.fleet.hail = {"verdict": "refused"}
        self.write(verdict("fail"))
        self.fleet.doc = {}
        for got, late, want in ((verdict("fail"), UNTIL + sp.FRESH + 1, 2), (verdict("unread", why=["few"]), NOW, 4)):
            self.assertEqual(self.write(got, now=late), want)
            self.assertIn("--report owed", self.said[-1])

    def test_over_is_passed_on(self):
        self.write(verdict("pass"), ASK._replace(over=True))
        self.assertIn("--over", self.fleet.calls[-1])


class Asked(unittest.TestCase):
    def test_a_window_is_one_scope_s_closed_fortnight_of_its_rollout(self):
        self.assertIsNone(sp.amiss(ASK, NOW))
        for kw in ({"scope": "*"}, {"scope": ""}, {"until": UNTIL - 1}, {"since": SINCE - DAY}, {"rollout": SINCE + 1}, {"rollout": 0}):
            self.assertIsNotNone(sp.amiss(ASK._replace(**kw), NOW), kw)
        self.assertIsNone(sp.amiss(ASK._replace(rollout=SINCE), UNTIL))
        self.assertIsNotNone(sp.amiss(ASK, UNTIL - 1))

    def test_every_marker_of_a_job_refuses_its_preview_too(self):
        marks = {**{k: "1" for k in (*common.UNATTENDED_NAMES, "AUTOFINISH_CALLER_UNATTENDED", "SKIPPER_SCOPE", "WEEKLY_RUN")},
                 "DISPATCH_WIP_UNATTENDED": "1", "CLAUDE_CODE_SESSION_ATTENDED": "0", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1", "DISPATCH_DEPTH": "1"}
        plain = {k: v for k, v in os.environ.items() if k not in {*marks, "DISPATCH_LABEL"}}
        self.assertIsNone(sp.barred(common, plain))
        self.assertIsNone(sp.barred(common, {**plain, "DISPATCH_DEPTH": "1", "DISPATCH_LABEL": "x"}))
        for k, v in marks.items():
            for more in ([], ["--dry-run"]):
                r = subprocess.run([sys.executable, TOOL, "--write-limit", "--scope", "shop", "--rollout", str(ROLLOUT), "--since", str(SINCE), *more],
                                   env={**plain, k: v}, capture_output=True, text=True, stdin=subprocess.DEVNULL)
                self.assertEqual((r.returncode, r.stdout, k in r.stderr and "is set" in r.stderr), (2, "", True), r.stderr)

    def test_a_refusal_keeps_its_exit_with_no_reader(self):
        for args, want in ((["--write-limit", "--scope", "*", "--rollout", str(ROLLOUT), "--since", str(SINCE)], 2), (["--scope", "nosuch"], 3)):
            r, w = os.pipe()
            os.close(r)
            with os.fdopen(w, "wb") as gone:
                got = subprocess.run([sys.executable, TOOL, *args], stdout=subprocess.DEVNULL, stderr=gone, stdin=subprocess.DEVNULL)
            self.assertEqual(got.returncode, want, args)

    def test_a_scope_the_registry_lacks_is_no_publication(self):
        """Its 3 is the report's own; here 3 says published, not verified."""
        tool = common.load_source("step_report_asked", TOOL)
        argv = ["step-report", "--write-limit", "--scope", "nosuch", "--rollout", str(ROLLOUT), "--since", str(SINCE)]
        with mock.patch.object(tool.step_publish, "barred", return_value=None), mock.patch.object(sys, "argv", argv), \
                mock.patch.object(tool, "time", mock.Mock(time=lambda: NOW)), mock.patch.object(tool, "peer", side_effect=AssertionError), \
                mock.patch.object(tool, "say") as said:
            self.assertEqual(tool.main(), 2)
        self.assertTrue(said.called)

    def test_the_counts_are_looked_for_beside_every_checkout_of_the_scope(self):
        tool, base = common.load_source("step_report_roots", TOOL), Path(tempfile.mkdtemp(dir=T))
        roots, used = [base / "old" / "x"], []
        with mock.patch.object(tool.step_capture, "roots", lambda *_: list(roots)), mock.patch.object(tool.step_report, "Fence"), \
                mock.patch.object(tool.step_publish, "write", lambda v, a, r, folder, *_: used.append(folder) or 0):
            tool.publish(ASK, {})
            used[0].mkdir(parents=True)
            (used[0] / ("tug-s1-shop-%d.json" % UNTIL)).write_text("{}")
            roots.insert(0, base / "new" / "x")   # cloned since, and the queue's own
            tool.publish(ASK, {})
            tool.publish(ASK._replace(until=UNTIL + DAY), {})
            roots.clear()
            with self.assertRaises(tool.step_report.Refused) as x:
                tool.publish(ASK, {})
        self.assertEqual((used, x.exception.code), ([base / "old/step-verdicts"] * 2 + [base / "new/step-verdicts"], 2))

    def test_its_flags_go_with_it_alone(self):
        for args in (["--dry-run"], ["--rollout", "1799000000"], ["--over"], ["capture", "--write-limit"],
                     ["--write-limit", "--scope", "shop", "--rollout", str(ROLLOUT), "--since", str(SINCE), "--moves", "x"], ["--write-limit", "--scope", "shop", "--since", str(SINCE)],
                     ["--write-limit", "--scope", "shop", "--rollout", str(ROLLOUT)]):
            r = subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, stdin=subprocess.DEVNULL)
            self.assertEqual((r.returncode, "do not read" in r.stderr), (2, True), args)


class Peer(unittest.TestCase):
    BIN = ("import signal, sys, time\ntry:\n    print('up', flush=True)\n    open(sys.argv[1], 'w').close()\n    time.sleep(60)\n"
           "except KeyboardInterrupt:\n    time.sleep(1)\n    print('let go', file=sys.stderr)\n    open(sys.argv[1] + '.done', 'w').close()\n")
    RUN = ("import os, sys; sys.argv[0] = sys.argv[1]; sys.path.insert(0, sys.argv[2]); import find_core; find_core.require(); import common\n"
           "t = common.load_source('t', sys.argv[1]); common.tool = lambda name: sys.argv[3]\n"
           "try:\n    t.peer(sys.argv[5], [sys.argv[4]], 50, None)\nexcept KeyboardInterrupt:\n    sys.exit(130)\n")

    def test_an_interrupted_publisher_is_let_finish_and_heard(self):
        for stream, tool in (("stderr", "dispatch-queue"), ("stdout", "dispatch-queue"), ("stderr", "hail")):
            with self.subTest(stream=stream, tool=tool):
                self.interrupt(stream, tool)

    def interrupt(self, stream, tool):
        home = Path(tempfile.mkdtemp(dir=T))
        exe, up = home / "x", home / "up"
        exe.write_text("#!%s\n%s" % (sys.executable, self.BIN.replace("sys.stderr", "sys." + stream)))
        exe.chmod(0o755)
        p = subprocess.Popen([sys.executable, "-c", self.RUN, TOOL, str(Path(TOOL).resolve().parent.parent / "lib"), str(exe), str(up), tool],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True,
                             preexec_fn=lambda: signal.signal(signal.SIGINT, signal.default_int_handler))   # a background shell's child ignores it
        end = time.time() + 40
        while not up.exists() and p.poll() is None and time.time() < end:
            time.sleep(0.05)
        os.killpg(p.pid, signal.SIGINT)
        _, err = p.communicate(timeout=60)
        self.assertEqual((p.returncode, (home / "up.done").exists(), "let go\n" in err, "waiting up to" in err, "Traceback" in err), (130, True, True, True, False), err)
        self.assertEqual("key locked" in err, tool == "dispatch-queue", err)   # the one that holds it


class Skipper(unittest.TestCase):
    """What the real `helm skipper --status --json` prints over a lease and a session of this case's own."""
    LAY = ("import sys; sys.path.insert(0, sys.argv[1]); import leaselib\n"
           "leaselib.write_yard('p-1', 'shop', 'h', 'case'); leaselib.take('p-1', 'shop', sys.argv[2], int(sys.argv[3]))\n"
           "import json; p = leaselib.record_path('shop'); p.parent.mkdir(parents=True, exist_ok=True)\n"
           "p.write_text(json.dumps({'session': sys.argv[2], 'scope': 'shop', 'pid': int(sys.argv[3]), 'space': '@o/page'}))\n")

    def test_the_live_holder_is_found_in_the_real_schema(self):
        helm, home = common.tool("helm"), Path(tempfile.mkdtemp(dir=T))
        env = {**os.environ, "HOME": str(home), "PLANS_DIR": str(home / "plans"), "ASK_SESSIONS_DIR": str(home / "sessions"),
               "ASK_MANAGER_DIR": str(home / "manager")}
        (home / "sessions").mkdir()
        (home / "plans/p-1").mkdir(parents=True)
        (home / "plans/p-1/plan.json").write_text(json.dumps({"id": "p-1", "tasks": {}}))
        subprocess.run([sys.executable, "-c", self.LAY, str(helm.parent.parent / "bin"), SID, str(os.getpid())], env=env, check=True, capture_output=True)
        def asked():
            r = subprocess.run([sys.executable, str(helm), "skipper", "--status", "--json"], env=env, capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL)
            return json.loads(r.stdout)
        self.assertEqual([s["scope"] for s in asked()["scopes"]], ["shop"])
        self.assertIsNone((sp.holders(asked(), "shop") or [None])[0])   # its session is in no registry
        (home / "sessions/a.json").write_text(json.dumps({"sessionId": SID, "pid": os.getpid(), "updatedAt": 1}))
        self.assertEqual((sp.holders(asked(), "shop"), sp.holders(asked(), "other")), ([(SID, "@o/page")], []))


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
