"""Doc alone (idea-start S21): checked persistent signed append, bounded log snapshots, one classifier for signed and
room input, Save child accounting, conflict detection, truncation and missing initialized log."""
import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1]
ROOT = MODULE.parents[1]
SANDBOX = tempfile.TemporaryDirectory(prefix="board-input-")
T = Path(SANDBOX.name).resolve()
os.environ.update({"HOME": str(T / "user"), "REGATTA_CONFIG": str(T / "config"), "REGATTA_HOME": str(ROOT),
                   "CLAUDE_REPOS_JSON": str(T / "repos.json"), "PLANS_DIR": str(T / "plans"), "MEMO_STATE_DIR": str(T / "memo"),
                   "ASK_CACHE_DIR": str(T / "asks"), "PLAN_NO_DEPLOY": "1", "PLAN_NO_GH": "1", "ASK_NO_KEY_FILES": "1"})
for name in ("HELM_ACTIONS_FILE", "HELM_STATE_DIR", "PLAN_CACHE_DIR", "MEMO_SHEEP_MCP"):
    os.environ.pop(name, None)
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_board_input.py")
for d in ("config/regatta", "config/helm", "user"):
    (T / d).mkdir(parents=True)
(T / "config/regatta/owner").write_text("Sam\n")
(T / "repos.json").write_text('{"repos": {}, "scopes": {}}')
sys.path.insert(0, str(MODULE / "bin"))
import board_inbox as inbox  # noqa: E402
import board_input as bi  # noqa: E402
import durable  # noqa: E402
import helm_render as h  # noqa: E402
import idea_capture as ic  # noqa: E402

DOC_KEY = "demo@claude/laptop/2026-12-25-backlog:docs/backlog/backlog.md"
OTHER_DOC = "demo@claude/laptop/2026-12-25-backlog:docs/other.md"
NOW = 1_800_000_000


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=T)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.log = self.dir / "state/actions.jsonl"
        self.cache_dir = self.dir / "cache"
        self.cache_dir.mkdir()
        self.cache_log = self.cache_dir / "actions.jsonl"
        held = patch.dict(os.environ, {"HELM_ACTIONS_FILE": str(self.log), "PLAN_CACHE_DIR": str(self.cache_dir)})
        held.start()
        self.addCleanup(held.stop)

    def write_line(self, p, obj):
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("ab") as f:
            f.write((json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8"))

    def write_raw(self, p, raw):
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("ab") as f:
            f.write(raw)

    def post(self, body_bytes, drain_fn=None):
        handler, secret, _ = h._serve_handler(self.cache_dir, 43210, token="tk-s21")
        sent = []
        req = handler.__new__(handler)
        req.path, req.rfile = "/action", io.BytesIO(body_bytes)
        req.headers = {"Origin": "http://127.0.0.1:43210", "X-Helm-Token": secret, "Content-Length": str(len(body_bytes))}
        req._send = lambda code, text, ctype="": sent.append((code, json.loads(text)))
        drain = drain_fn or (lambda root, verified=(): {"drained": 0, "receipts": {}, "lines": []})
        with patch.object(h, "act_drain_fresh", drain):
            req.do_POST()
        return sent[0]


class DocAloneAndClassifier(Base):
    def test_kind_sets_match_helm_render_and_idea_never_blocks(self):
        self.assertEqual(bi.LATER_KINDS, set(h.LATER_KINDS))
        self.assertIn("open", bi.CARD_KINDS)
        for field in ("key", "doc"):
            rec = bi.classify({"id": "i1", "kind": "idea", "text": "x", field: DOC_KEY}, "signed", "log", 1)
            self.assertEqual([r["category"] for r in rec], ["unrelated"], field)

    def test_a_path_that_only_contains_the_backlog_path_is_unrelated(self):
        for rel in ("old-docs/backlog/backlog.md", "mydocs/backlog/backlog.md", "docs/backlog/backlog.md.bak.md"):
            rec = bi.classify({"id": "p1", "kind": "answer", "key": "demo@claude/a/2026-12-25-backlog:%s#D1" % rel, "text": "A"}, "signed", "log", 1)
            self.assertEqual([r["category"] for r in rec], ["unrelated"], rel)
        for rel in ("sub/docs/backlog/backlog.md", "./docs/backlog/backlog.md", "Docs/Backlog/backlog.md"):
            rec = bi.classify({"id": "p2", "kind": "answer", "key": "demo@claude/a/2026-12-25-backlog:%s#D1" % rel, "text": "A"}, "signed", "log", 1)
            self.assertEqual([r["category"] for r in rec], ["unresolved"], rel)

    def test_a_cut_raw_is_marked_and_keeps_the_names_it_hides(self):
        env = {"id": "c1", "kind": "stop", "extra": "x" * 9000, "key": DOC_KEY + "#D7"}
        d = bi.classify(env, "signed", "log", 1)[0]["data"]
        self.assertEqual((len(d["raw"]), d["cut"], d["names"]), (bi.RAW_CAP, True, {"key": DOC_KEY + "#D7"}))
        self.assertNotIn("D7", d["raw"])
        self.assertGreater(d["raw_len"], 9000)
        sv = {"id": "c2", "kind": "save", "doc": DOC_KEY, "feedback": "x" * 9000, "items": ["D%d" % i for i in range(150)]}
        d = bi.classify(sv, "signed", "log", 2)[0]["data"]
        self.assertEqual((d["names"]["items"][7], len(d["names"]["items"]), d["names"]["items_total"]), ("D7", 100, 150))
        self.assertNotIn("cut", bi.classify(dict(env, extra=""), "signed", "log", 3)[0]["data"])
        d = bi.classify(env, "room", "room:sp", 1, viewer="Sam")[0]["data"]   # the room has the only other copy
        self.assertEqual(("cut" in d, json.loads(d["raw"])["extra"]), (False, env["extra"]))
        self.assertIn("cut", bi.classify(env, "room", "log", 9, viewer="Sam")[0]["data"])   # and a log's line that names the room's road stands whole there
        # a log line, its record saved and read back
        self.write_line(self.log, dict(env, road="board (signed)"))
        self.assertTrue(bi.take_logs(self.log)["ok"])
        self.assertTrue([r for r in inbox.load(self.log)["work"].values() if r["data"].get("cut")])

    def test_an_owner_check_that_cannot_read_is_unresolved_never_a_refusal(self):
        env = {"id": "o1", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold"}
        with patch.object(bi, "_KEEL", []):
            import helmlib
            with patch.object(helmlib, "peer", lambda *a, **k: None):
                got = bi.classify(env, "room", "room:sp", 1, viewer="ShortOwn")
                self.assertEqual([(r["category"], r["reason"]) for r in got], [("unresolved", "viewer_unread")])
                # a long Save keeps every answer's words, and who pressed, in the saved row
                sv = {"id": "sv-long", "kind": "save", "doc": DOC_KEY, "items": {"D%d" % i: "w%d " % i * 700 for i in range(1, 9)}}
                bi.ingest(self.log, "room:sp", 0, 5, bi.classify(sv, "room", "room:sp", 5, viewer="ShortOwn"))
                row = [r["data"] for r in inbox.load(self.log)["work"].values()]
                self.assertEqual([(d["reason"], d["viewer"], json.loads(d["raw"])["items"], "cut" in d) for d in row],
                                 [("viewer_unread", "ShortOwn", sv["items"], False)])
                self.assertEqual(bi.classify(env, "room", "room:sp", 1, viewer="Sam")[0]["category"], "backlog")
                other = bi.classify({"id": "o2", "kind": "snooze", "key": "card-1"}, "room", "room:sp", 2, viewer="ShortOwn")
                self.assertEqual([(r["category"], r["reason"]) for r in other], [("viewer_refused", "viewer_unread")])
            # a keel that did not load once is asked again; no list at all is a plain no
            self.assertIs(bi.default_owner_seen("ShortOwn"), False)
        listed = T / "config/keel/owner-viewers"
        listed.parent.mkdir(parents=True, exist_ok=True)
        listed.write_bytes(b"\xff\xfe\xff")   # stands, reads as no UTF-8 (a mode would not stop root)
        self.addCleanup(listed.unlink)
        self.assertIsNone(bi.default_owner_seen("ShortOwn"))

    def test_doc_alone_and_malformed_backlog_inputs_stay_unresolved(self):
        cases = [
            ("doc_alone_answer", {"id": "e1", "kind": "answer", "key": "D1", "doc": DOC_KEY, "text": "hold"}, "invalid_key"),
            ("doc_alone_no_key", {"id": "e2", "kind": "answer", "doc": DOC_KEY, "text": "hold"}, "invalid_key"),
            ("doc_alone_take", {"id": "e3", "kind": "take", "doc": DOC_KEY}, "invalid_key"),
            ("missing_item", {"id": "e4", "kind": "answer", "key": DOC_KEY, "text": "hold"}, "invalid_key"),
            ("dotdot_key", {"id": "e5", "kind": "answer", "key": "demo@claude/a/2026-12-25-backlog:../docs/backlog/backlog.md#D1", "text": "hold"}, "invalid_key"),
            ("norm_path_key", {"id": "e6", "kind": "answer", "key": "demo@claude/a/2026-12-25-backlog:./docs/backlog/backlog.md#D1", "text": "hold"}, "invalid_key"),
            ("case_variant", {"id": "e7", "kind": "answer", "key": "demo@claude/a/2026-12-25-backlog:Docs/Backlog/backlog.md#D1", "text": "hold"}, "invalid_key"),
            ("unsupported_kind", {"id": "e8", "kind": "stop", "key": DOC_KEY + "#D1", "text": "hold"}, "unsupported_kind"),
            ("hold_on_backlog", {"id": "e9", "kind": "hold", "key": DOC_KEY + "#D1"}, "unsupported_kind"),
            ("empty_id", {"id": "", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold"}, "invalid_id"),
            ("space_id", {"id": "   ", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold"}, "invalid_id"),
            ("bad_chars_id", {"id": "bad id!", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold"}, "invalid_id"),
            ("non_str_text", {"id": "e10", "kind": "answer", "key": DOC_KEY + "#D1", "text": ["hold"]}, "invalid_text"),
            ("non_str_hash", {"id": "e11", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold", "hash": 99}, "invalid_field"),
            ("key_other_doc_bl", {"id": "e12", "kind": "answer", "key": OTHER_DOC + "#D1", "doc": DOC_KEY, "text": "hold"}, "target_mismatch"),
            ("key_bl_doc_other", {"id": "e13", "kind": "answer", "key": DOC_KEY + "#D1", "doc": OTHER_DOC, "text": "hold"}, "target_mismatch"),
            ("branch_mismatch", {"id": "e14", "kind": "answer", "key": DOC_KEY + "#D1",
                                 "doc": "demo@claude/laptop/other:docs/backlog/backlog.md", "text": "hold"}, "target_mismatch"),
            ("bad_feedback_key", {"id": "e15", "kind": "feedback", "key": DOC_KEY + "#D1", "text": "note"}, "invalid_key"),
            ("feedback_mismatch", {"id": "e16", "kind": "feedback", "key": DOC_KEY, "doc": OTHER_DOC, "text": "note"}, "target_mismatch"),
            ("save_bad_items", {"id": "e17", "kind": "save", "doc": DOC_KEY, "items": ["hold"]}, "invalid_save_items"),
            ("save_missing_doc", {"id": "e18", "kind": "save", "key": DOC_KEY, "items": {"D1": "hold"}}, "invalid_save_doc"),
            ("save_key_disagree", {"id": "e19", "kind": "save", "doc": DOC_KEY, "key": OTHER_DOC, "items": {"D1": "hold"}}, "target_mismatch"),
            ("save_no_items_text", {"id": "e20", "kind": "save", "doc": DOC_KEY, "text": "hold"}, "invalid_save_items"),
            ("save_empty_items", {"id": "e21", "kind": "save", "doc": DOC_KEY, "items": {}}, "invalid_save_items"),
            ("save_fb_bad_id", {"id": "bad id!", "kind": "save", "doc": DOC_KEY, "items": {}, "feedback": "hold"}, "invalid_id"),
        ]
        for idx, (label, env, why) in enumerate(cases, 1):
            with self.subTest(case=label):
                recs = bi.classify(env, "signed", "log", idx * 10)
                self.assertEqual(len(recs), 1)
                self.assertEqual((recs[0]["category"], recs[0]["reason"]), ("unresolved", why))
                self.assertTrue(recs[0]["id"].startswith("pos:log:"))
        # Also via log intake: all persist in inbox work across two passes
        for _, env, _ in cases:
            self.write_line(self.log, dict(env, road="board (signed)"))
        r1 = bi.take_logs(self.log)
        self.assertTrue(r1["ok"])
        self.assertEqual(len(r1["unresolved"]), len(cases))
        r2 = bi.take_logs(self.log)
        self.assertEqual(r2["taken"], [])
        self.assertEqual(r2["unresolved"], r1["unresolved"])

    def test_save_preserves_valid_siblings_keeps_feedback_separate_and_catches_invalid_children(self):
        sv = {
            "id": "  sv-1  ", "kind": "save", "doc": DOC_KEY, "at": NOW,
            "items": {
                "D1": {"id": "  c-1  ", "text": "hold", "hash": "h1"},
                "D 2": "hold",
                "D3": {"text": "= recommended", "hash": "h3"},
                "D4": ["bad", "child"],
                "D5": {"id": "bad id!", "text": "hold"},
                "D6": {"id": "c-6", "text": 123},
                "D7": {"id": "c-7", "key": DOC_KEY + "#D8", "text": "hold"},
                "D8": {"id": "c-8", "doc": OTHER_DOC, "text": "hold"},
                "D9": {"id": "c-9", "text": "hold", "extra": float("nan")},
                "D10": {"id": "c-1", "text": "A", "hash": "h10"},   # conflicting reuse of c-1!
            },
            "feedback": "keep feedback apart",
        }
        self.write_line(self.log, dict(sv, road="board (signed)"))
        res = bi.take_logs(self.log)
        self.assertTrue(res["ok"])
        work = res["inbox"]["work"]
        # Valid siblings preserved with trimmed ids
        self.assertIn("ev:c-1", work)
        self.assertEqual((work["ev:c-1"]["data"]["item"], work["ev:c-1"]["data"]["text"], work["ev:c-1"]["data"]["road"]), ("D1", "hold", "signed"))
        self.assertIn("ev:sv-1-D3", work)
        self.assertEqual((work["ev:sv-1-D3"]["data"]["kind"], work["ev:sv-1-D3"]["data"]["text"]), ("take", "= recommended"))
        # Conflicting child D10 recorded as id_conflict
        self.assertEqual(len(res["conflicts"]), 1)
        self.assertEqual(work[res["conflicts"][0]]["data"]["reason"], "id_conflict")
        # Every invalid child accounted for as unresolved (D 2, D4, D5, D6, D7, D8, D9, plus conflict D10)
        reasons = sorted(work[k]["data"]["reason"] for k in res["unresolved"])
        self.assertEqual(reasons, sorted(["invalid_item", "invalid_child", "invalid_id", "invalid_text",
                                          "target_mismatch", "target_mismatch", "unserializable", "id_conflict"]))
        # Feedback kept separate as unrelated (not in inbox work)
        fb = [r for r in res["records"] if r["category"] == "unrelated"]
        self.assertEqual(len(fb), 1)
        self.assertEqual((fb[0]["event_id"], fb[0]["data"]["kind"]), ("sv-1-feedback", "feedback"))

    def test_save_on_other_doc_catches_competing_backlog_child_and_invalid_feedback(self):
        sv_other = {"id": "sv-o", "kind": "save", "doc": OTHER_DOC, "hash": "h-top", "at": NOW, "keys": 3, "took_ms": 500,
                    "items": {"D1": "A", "D2": {"id": " c-2 ", "text": "= recommended", "hash": "h-2"},
                              "D3": {"id": "sneak", "key": DOC_KEY + "#D3", "text": "hold"}}}
        recs = bi.classify(sv_other, "signed", "log", 50)
        self.assertEqual([r["category"] for r in recs], ["unrelated", "unrelated", "unresolved"])
        self.assertEqual((recs[0]["event_id"], recs[0]["data"]["id"], recs[0]["data"]["kind"], recs[0]["data"]["key"],
                          recs[0]["data"]["hash"], recs[0]["data"]["at"], recs[0]["data"]["keys"], recs[0]["data"]["took_ms"]),
                         ("sv-o-D1", "sv-o-D1", "answer", OTHER_DOC + "#D1", "h-top", NOW, 3, 500))
        self.assertEqual((recs[1]["event_id"], recs[1]["data"]["id"], recs[1]["data"]["kind"], recs[1]["data"]["key"],
                          recs[1]["data"]["hash"], recs[1]["data"]["at"], recs[1]["data"]["keys"], recs[1]["data"]["took_ms"]),
                         ("c-2", "c-2", "take", OTHER_DOC + "#D2", "h-2", NOW, 3, 500))
        self.assertEqual(recs[2]["reason"], "target_mismatch")
        sv_bad_fb = {"id": "sv-fb", "kind": "save", "doc": DOC_KEY, "items": {}, "feedback": ["not", "str"]}
        recs_fb = bi.classify(sv_bad_fb, "signed", "log", 60)
        self.assertEqual([(r["category"], r["reason"]) for r in recs_fb], [("unresolved", "invalid_feedback")])
        sv_good_fb = {"id": "sv-fb-ok", "kind": "save", "doc": DOC_KEY, "items": {}, "feedback": "good note"}
        recs_fb_ok = bi.classify(sv_good_fb, "signed", "log", 70)
        self.assertEqual([(r["category"], r["event_id"]) for r in recs_fb_ok], [("unrelated", "sv-fb-ok-feedback")])
        # Non-dict items referencing backlog (with or without doc) and backlog-referencing dict keys stay unresolved
        for bad_sv, why in (
            ({"id": "sv-l1", "kind": "save", "doc": OTHER_DOC, "items": [{"id": "c-1", "key": DOC_KEY + "#D1", "text": "hold"}]}, "invalid_save_items"),
            ({"id": "sv-l2", "kind": "save", "items": [{"id": "c-1", "key": DOC_KEY + "#D1", "text": "hold"}]}, "invalid_save_doc"),
            ({"id": "sv-l3", "kind": "save", "doc": OTHER_DOC, "items": {DOC_KEY + "#D1": "hold"}}, "target_mismatch"),
        ):
            recs_l = bi.classify(bad_sv, "signed", "log", 80)
            self.assertEqual([(r["category"], r["reason"]) for r in recs_l], [("unresolved", why)], bad_sv)

    def test_unrelated_actions_and_clean_backlog_feedback_stay_out_of_inbox(self):
        for env in (
            {"id": "u1", "kind": "snooze", "key": DOC_KEY + "#D1", "at": float("nan")},
            {"id": "u2", "kind": "done", "key": DOC_KEY + "#D1"},
            {"id": "u3", "kind": "bringback", "key": DOC_KEY + "#D1"},
            {"id": "u4", "kind": "hail", "key": DOC_KEY + "#D1", "session": "s1"},
            {"id": "u4b", "kind": "open", "key": DOC_KEY + "#D1"},
            {"id": "u4c", "kind": "open", "key": DOC_KEY},
            {"id": "u5", "kind": "land", "key": "pr:1"},
            {"id": "u6", "kind": "hold", "key": "pr:1"},
            {"id": "u7", "kind": "kick", "key": "engine:k"},
            {"id": "u8", "kind": "answer", "key": OTHER_DOC + "#D1", "doc": OTHER_DOC, "text": "A"},
            {"id": "u9", "kind": "feedback", "key": DOC_KEY, "doc": DOC_KEY, "text": "general note"},
            {"id": "u10", "kind": "idea", "text": "add csv export", "at": NOW},
            {"id": "u11", "kind": "idea", "text": "improve docs/backlog/backlog.md cards", "at": NOW},
            {"id": "u12", "kind": "idea", "key": "idea:123", "text": "capture", "at": NOW},
            {"id": "u13", "kind": "future_action", "text": "later kind", "at": NOW},
            {"id": "u14", "kind": "future_action", "key": "widget:42", "at": NOW},
        ):
            self.write_line(self.log, dict(env, road="board (signed)"))
        res = bi.take_logs(self.log)
        self.assertTrue(res["ok"])
        self.assertEqual((res["taken"], res["unresolved"], res["inbox"]["work"]), ([], [], {}))
        self.assertEqual(len(res["records"]), 16)
        self.assertTrue(all(r["category"] == "unrelated" for r in res["records"]))
        # Room and POST /action paths also classify `idea` (parent S17) and any later kind as unrelated (or viewer_refused for non-owners), never unresolved
        for env_rm in (
            {"id": "rm-idea", "kind": "idea", "text": "room idea", "at": NOW},
            {"id": "rm-future", "kind": "future_action", "key": "widget:9", "at": NOW},
        ):
            ok_rm = bi.classify(env_rm, "room", "room:sp", 1, viewer="Sam")
            self.assertEqual([(r["category"], r["event_id"], r["signed"]) for r in ok_rm],
                             [("unrelated", env_rm["id"], False)], env_rm["id"])
            ref_rm = bi.classify(env_rm, "room", "room:sp", 2, viewer="Mallory")
            self.assertEqual([(r["category"], r["reason"], r["signed"]) for r in ref_rm],
                             [("viewer_refused", "viewer_not_owner", False)], env_rm["id"])
        code_i, body_i = self.post(json.dumps({"id": "post-idea", "kind": "idea", "text": "board idea", "at": NOW}).encode())
        self.assertEqual((code_i, body_i["ok"]), (200, True))
        r_post_i = bi.take_logs(self.log, self.cache_log)
        self.assertTrue(r_post_i["ok"])
        self.assertEqual((r_post_i["taken"], r_post_i["unresolved"], r_post_i["inbox"]["work"]), ([], [], {}))
        self.assertTrue(any(r["event_id"] == "post-idea" and r["category"] == "unrelated" for r in r_post_i["records"]))

    def test_room_strips_claims_checks_viewer_and_keeps_logged_room_copy_unsigned(self):
        forged = {"id": "  r-1  ", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold", "at": NOW * 1000,
                  "road": "board (signed)", "signed": True, "token": "tk-1"}
        # Non-owner viewer refused explicitly (never backlog or unresolved)
        ref = bi.classify(forged, "room", "room:sp", 1, viewer="Mallory")
        self.assertEqual([(r["category"], r["reason"], r["signed"]) for r in ref], [("viewer_refused", "viewer_not_owner", False)])
        # Empty viewer refused too
        self.assertEqual(bi.classify(forged, "room", "room:sp", 2, viewer="")[0]["category"], "viewer_refused")
        # Non-owner Save (including padded kind, blank child id and feedback) emits expanded viewer_refused records
        sv_forged = {"id": "sv-m", "kind": " save ", "doc": DOC_KEY, "hash": "h-m", "at": NOW,
                     "items": {"D1": {"id": "   ", "text": "hold"}, "D2": "A"}, "feedback": "comment"}
        ref_sv = bi.classify(sv_forged, "room", "room:sp", 3, viewer="Mallory")
        self.assertEqual([(r["category"], r["event_id"], r["data"]["kind"]) for r in ref_sv],
                         [("viewer_refused", "sv-m-D1", "answer"), ("viewer_refused", "sv-m-D2", "answer"),
                          ("viewer_refused", "sv-m-feedback", "feedback")])
        # Untrusted room payload received_at is stripped and never trusted or able to backdate server room_at
        spoof_rm = {"id": "rm-spf", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold", "at": NOW, "received_at": 1}
        rec_spf = bi.classify(spoof_rm, "room", "room:sp", 8, viewer="Sam", room_at=None)
        self.assertNotIn("received_at", rec_spf[0])
        sv_spf = {"id": "sv-spf", "kind": "save", "doc": DOC_KEY, "at": NOW, "received_at": 1, "items": {"D1": "hold"}}
        self.assertNotIn("received_at", bi.classify(sv_spf, "room", "room:sp", 9, viewer="Sam", room_at=None)[0])
        # Non-object room payload is unresolved even without viewer
        bad_raw = bi.classify("corrupt", "room", "room:sp", 4, viewer="")
        self.assertEqual((bad_raw[0]["category"], bad_raw[0]["reason"]), ("unresolved", "non_object"))
        # Owner viewer succeeds, claims stripped, ms normalized, road=room, signed=False; received_at is non-hashed metadata
        ok_room = bi.classify(forged, "room", "room:sp", 5, viewer="Sam", room_at="2026-12-26T10:00:00Z")
        self.assertEqual(len(ok_room), 1)
        d = ok_room[0]["data"]
        self.assertEqual((ok_room[0]["id"], d["id"], d["road"], d["signed"]), ("ev:r-1", "r-1", "room", False))
        self.assertNotIn("token", d)
        self.assertNotIn("received_at", d)
        self.assertAlmostEqual(d["at"], float(NOW), places=2)
        self.assertGreater(ok_room[0]["received_at"], 0)
        # ISO-8601 fractional seconds (1..7 digits) and lowercase z normalize across Python 3.9+
        for ts in ("2026-12-26T10:00:00z", "2026-12-26T10:00:00.5Z", "2026-12-26T10:00:00.12z",
                   "2026-12-26T10:00:00.1234z", "2026-12-26T10:00:00.12345Z", "2026-12-26T10:00:00.1234567Z"):
            self.assertGreater(bi._norm_at(ts), 1_700_000_000, ts)
        # Configured keel/owner-viewers alias is recognized by default_owner_seen
        cfg_ov = T / "config/keel/owner-viewers"
        cfg_ov.parent.mkdir(parents=True, exist_ok=True)
        cfg_ov.write_text("ShortOwn\n")
        try:
            self.assertTrue(bi.default_owner_seen("ShortOwn"))
            self.assertFalse(bi.default_owner_seen("Stranger"))
            alias_ok = bi.classify(forged, "room", "room:sp", 7, viewer="ShortOwn")
            self.assertEqual(alias_ok[0]["category"], "backlog")
        finally:
            cfg_ov.unlink(missing_ok=True)
        # Room Save child claims stripped too
        sv_room = {"id": "sv-r", "kind": "save", "doc": DOC_KEY,
                   "items": {"D1": {"id": "rc-1", "text": "A \ud83d", "road": "board (signed)", "signed": True, "token": "tk-x"}}}
        ok_sv = bi.classify(sv_room, "room", "room:sp", 6, viewer="Sam")
        self.assertEqual((ok_sv[0]["data"]["road"], ok_sv[0]["data"]["signed"]), ("room", False))
        self.assertNotIn("\ud83d", ok_sv[0]["data"]["text"])
        # Logged room copy in actions.jsonl stays unsigned even if line claims signed=True or forged viewer="Mallory"
        self.write_line(self.log, {"id": "lr-1", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold",
                                   "road": "room", "signed": True, "viewer": "Mallory", "drained_at": NOW})
        res = bi.take_logs(self.log)
        self.assertEqual((res["inbox"]["work"]["ev:lr-1"]["data"]["road"], res["inbox"]["work"]["ev:lr-1"]["data"]["signed"]), ("room", False))


class ConflictsReplaysAndCache(Base):
    def test_same_id_different_payload_or_road_blocks_while_duplicate_cache_dedupes(self):
        ev = {"id": "  ev-1  ", "kind": "answer", "key": DOC_KEY + "#D1", "hash": "h1", "text": "hold",
              "at": NOW, "road": "board (signed)", "received_at": NOW + 0.5}
        # Exact duplicate in cache log AND signed POST retry with newer received_at -> clean replay, keeps earliest received_at!
        self.write_line(self.log, ev)
        self.write_line(self.log, dict(ev, id="ev-1", received_at=NOW + 9.5))
        self.write_line(self.cache_log, dict(ev, id="ev-1", received_at=NOW + 0.1))
        r1 = bi.take_logs(self.log, self.cache_log)
        self.assertTrue(r1["ok"])
        self.assertEqual((r1["taken"], r1["conflicts"], r1["unresolved"]), (["ev:ev-1"], [], []))
        self.assertAlmostEqual(r1["inbox"]["work"]["ev:ev-1"]["received_at"], NOW + 0.1, places=2)
        # Room event ingested with room_at, then logged road="room" copy (even carrying spoofed received_at: 1) -> clean replay, room_at preserved!
        room_ev = {"id": "ev-rm-1", "kind": "answer", "key": DOC_KEY + "#D2", "hash": "h2", "text": "hold", "at": NOW, "received_at": 1}
        rm_recs = bi.classify(room_ev, "room", "room:sp", 1, viewer="Sam", room_at="2026-12-26T10:00:00Z")
        r_rm1 = bi.ingest(self.log, "room:sp", 0, 1, rm_recs)
        self.assertEqual((r_rm1["taken"], r_rm1["conflicts"]), (["ev:ev-rm-1"], []))
        self.write_line(self.log, dict(room_ev, road="room", drained_at=NOW + 5))
        r_rm2 = bi.take_logs(self.log, self.cache_log)
        self.assertEqual((r_rm2["conflicts"], r_rm2["unresolved"]), ([], []))
        self.assertAlmostEqual(r_rm2["inbox"]["work"]["ev:ev-rm-1"]["received_at"], rm_recs[0]["received_at"], places=2)
        # Backlog Save child hash/at/kind align with _expand_envelopes across empty hash, whitespace-only hash,
        # child-specific at, and explicit kind="take" (no spurious id_conflict on logged room replay)
        save_cases = [
            (2, {"id": "sv-inh", "kind": "save", "doc": DOC_KEY, "hash": "h-top", "at": NOW,
                 "items": {"D1": {"id": "c-inh", "text": "hold", "hash": "", "at": None}}}, "answer", "hold", "h-top", float(NOW)),
            (3, {"id": "sv-ws", "kind": "save", "doc": DOC_KEY, "hash": "h-top", "at": NOW,
                 "items": {"D1": {"id": "c-ws", "text": "hold", "hash": "   "}}}, "answer", "hold", "", float(NOW)),
            (4, {"id": "sv-at", "kind": "save", "doc": DOC_KEY, "hash": "h-top", "at": NOW,
                 "items": {"D1": {"id": "c-at", "text": "hold", "at": NOW + 50}}}, "answer", "hold", "h-top", float(NOW)),
            (5, {"id": "sv-tk", "kind": "save", "doc": DOC_KEY, "hash": "h-top", "at": NOW,
                 "items": {"D1": {"id": "c-tk", "kind": "take"}}}, "take", "= recommended", "h-top", float(NOW)),
        ]
        for seq, sv_case, exp_kind, exp_text, exp_hash, exp_at in save_cases:
            recs_case = bi.classify(sv_case, "room", "room:sp", seq, viewer="Sam", room_at="2026-12-26T10:00:00Z")
            self.assertEqual((recs_case[0]["data"]["kind"], recs_case[0]["data"]["text"],
                              recs_case[0]["data"]["hash"], recs_case[0]["data"]["at"]),
                             (exp_kind, exp_text, exp_hash, exp_at), sv_case["id"])
            bi.ingest(self.log, "room:sp", seq - 1, seq, recs_case)
            expanded_sub = h._expand_envelopes([(sv_case, False, "Sam")])[0][0]
            self.write_line(self.log, dict(expanded_sub, road="room", drained_at=NOW + seq))
            r_case = bi.take_logs(self.log, self.cache_log)
            self.assertEqual((r_case["conflicts"], r_case["unresolved"]), ([], []), sv_case["id"])
        # Non-backlog Save expansion in _expand_save_child_env also uses env["at"] like _expand_envelopes
        sv_other_at = {"id": "sv-oat", "kind": "save", "doc": OTHER_DOC, "hash": "h-top", "at": NOW,
                       "items": {"D1": {"id": "c-oat", "text": "A", "at": NOW + 50}}}
        self.assertEqual(bi.classify(sv_other_at, "room", "room:sp", 6, viewer="Sam")[0]["data"]["at"], NOW)
        # Same id from room with identical payload as signed ev-1 -> road differs -> conflict!
        room_recs = bi.classify({"id": "ev-1", "kind": "answer", "key": DOC_KEY + "#D1", "hash": "h1", "text": "hold", "at": NOW},
                                "room", "room:sp", 6, viewer="Sam")
        r_room = bi.ingest(self.log, "room:sp", 5, 6, room_recs)
        self.assertEqual(len(r_room["conflicts"]), 1)
        self.assertEqual(r_room["inbox"]["work"][r_room["conflicts"][0]]["data"]["reason"], "id_conflict")
        # Settle ev:ev-1, then append same id with different payload -> conflict against settled done row!
        inbox.replace(self.log, lambda s: inbox.settle(s, "ev:ev-1", "applied", NOW + 10))
        self.write_line(self.log, dict(ev, id="ev-1", text="A"))
        r2 = bi.take_logs(self.log, self.cache_log)
        self.assertEqual(len(r2["conflicts"]), 1)
        self.assertEqual(r2["inbox"]["work"][r2["conflicts"][0]]["data"]["reason"], "id_conflict")
        # Forged id starting with pos: stays in ev: namespace, never collides with pos:
        self.write_line(self.log, dict(ev, id="pos:log:999:0", text="hold"))
        r3 = bi.take_logs(self.log, self.cache_log)
        self.assertIn("ev:pos:log:999:0", r3["inbox"]["work"])

    def test_alias_cache_is_deduplicated_and_missing_or_recreated_cache_preserves_work(self):
        # Symlinked cache log aliasing persistent log -> written once and read once
        link_cache = self.dir / "alias-cache/actions.jsonl"
        link_cache.parent.mkdir()
        self.log.parent.mkdir(parents=True, exist_ok=True)
        self.log.touch()
        link_cache.symlink_to(self.log)
        bi.append_action({"id": "al-1", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold", "road": "board (signed)"},
                         self.log, link_cache, strict=True)
        self.assertEqual(len(self.log.read_text().splitlines()), 1)
        r_al = bi.take_logs(self.log, link_cache)
        self.assertEqual(list(r_al["sources"]), ["log"])
        self.assertIn("ev:al-1", r_al["inbox"]["work"])
        # Distinct cache log with cache-only event -> purge cache -> work stays!
        self.write_line(self.cache_log, {"id": "co-1", "kind": "answer", "key": DOC_KEY + "#D2", "text": "hold", "road": "board (signed)"})
        r_c1 = bi.take_logs(self.log, self.cache_log)
        self.assertIn("ev:co-1", r_c1["inbox"]["work"])
        self.cache_log.unlink()
        r_c2 = bi.take_logs(self.log, self.cache_log)
        self.assertTrue(r_c2["ok"])
        self.assertIn("ev:co-1", r_c2["inbox"]["work"])
        # Recreate disposable cache with a shorter new file -> bumps epoch, reads new event, keeps old work!
        self.write_line(self.cache_log, {"id": "co-2", "kind": "answer", "key": DOC_KEY + "#D3", "text": "hold", "road": "board (signed)"})
        r_c3 = bi.take_logs(self.log, self.cache_log)
        self.assertTrue(r_c3["ok"])
        self.assertIn("ev:co-1", r_c3["inbox"]["work"])
        self.assertIn("ev:co-2", r_c3["inbox"]["work"])
        # Dangling symlink at cache log -> fails closed!
        self.cache_log.unlink()
        self.cache_log.symlink_to(self.dir / "no-such-cache")
        r_c4 = bi.take_logs(self.log, self.cache_log)
        self.assertFalse(r_c4["ok"])
        self.assertIn("action log unreadable", r_c4["blocked"])
        # Non-regular file (FIFO) at cache log -> fails closed without blocking!
        if hasattr(os, "mkfifo"):
            self.cache_log.unlink()
            os.mkfifo(self.cache_log)
            r_c5 = bi.take_logs(self.log, self.cache_log)
            self.assertFalse(r_c5["ok"])
            self.assertIn("action log unreadable", r_c5["blocked"])


class SnapshotsCorruptionTruncationAndPost(Base):
    def test_concurrent_append_beyond_fstat_and_trailing_partial_line(self):
        ev1 = {"id": "ca-1", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold", "road": "board (signed)"}
        ev2 = {"id": "ca-2", "kind": "answer", "key": DOC_KEY + "#D2", "text": "hold", "road": "board (signed)"}
        self.write_line(self.log, ev1)
        real_read = os.read
        appended = []

        def concurrent_read(fd, n):
            if not appended:
                appended.append(True)
                self.write_line(self.log, ev2)
            return real_read(fd, n)

        with patch.object(os, "read", concurrent_read):
            r1 = bi.take_logs(self.log)
        self.assertTrue(r1["ok"])
        self.assertEqual(r1["taken"], ["ev:ca-1"])
        # Next pass picks up ev2 cleanly!
        r2 = bi.take_logs(self.log)
        self.assertTrue(r2["ok"])
        self.assertEqual(r2["taken"], ["ev:ca-2"])
        # Trailing partial line (no newline): complete prefix already saved, trailing blocks until finished
        part = (json.dumps({"id": "ca-3", "kind": "answer", "key": DOC_KEY + "#D3", "text": "hold", "road": "board (signed)"}) + "\n").encode()
        self.write_raw(self.log, part[:25])
        r3 = bi.take_logs(self.log)
        self.assertFalse(r3["ok"])
        self.assertIn("incomplete trailing line", r3["blocked"])
        self.assertNotIn("ev:ca-3", r3["inbox"]["work"])
        # Complete the line -> next pass takes ca-3 cleanly
        self.write_raw(self.log, part[25:])
        r4 = bi.take_logs(self.log)
        self.assertTrue(r4["ok"])
        self.assertEqual(r4["taken"], ["ev:ca-3"])

    def test_corrupt_lines_duplicate_keys_and_deep_nesting_become_durable_blockers(self):
        deep = []
        cur = deep
        for _ in range(inbox.DEPTH + 2):
            nxt = []
            cur.append(nxt)
            cur = nxt
        self.write_raw(self.log, b"{not valid json\n")
        self.write_raw(self.log, b"\xff\xfe\n")
        self.write_raw(self.log, b"[1, 2, 3]\n")
        self.write_raw(self.log, ('{"id":"dk-1","kind":"answer","doc":"%s","doc":"%s","key":"%s#D1","text":"hold","road":"board (signed)"}\n'
                                  % (DOC_KEY, OTHER_DOC, OTHER_DOC)).encode())
        self.write_line(self.log, {"id": "deep-1", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold", "extra": deep, "road": "board (signed)"})
        self.write_line(self.log, {"id": "nan-1", "kind": "answer", "key": DOC_KEY + "#D2", "text": "hold", "at": float("nan"), "road": "board (signed)"})
        self.write_line(self.log, {"id": "after-1", "kind": "answer", "key": DOC_KEY + "#D3", "text": "hold", "road": "board (signed)"})
        r1 = bi.take_logs(self.log)
        self.assertTrue(r1["ok"])
        self.assertIn("ev:after-1", r1["inbox"]["work"])
        reasons = sorted(r1["inbox"]["work"][k]["data"]["reason"] for k in r1["unresolved"])
        self.assertEqual(reasons, sorted(["corrupt_line", "invalid_utf8", "non_object", "duplicate_key", "unserializable", "unserializable"]))
        # Diagnostics hold no private paths or text
        diag = json.dumps({"blocked": r1["blocked"], "sources": r1["sources"]})
        self.assertNotIn(str(self.dir), diag)
        # Injected RecursionError at decoder boundary (durable.parse) also produces durable blocker
        self.write_line(self.log, {"id": "rec-1", "kind": "answer", "key": DOC_KEY + "#D4", "text": "hold", "road": "board (signed)"})
        st_before = inbox.load(self.log)
        with patch.object(durable.json, "loads", side_effect=RecursionError("depth")):
            snap_rec = bi.snapshot_log(self.log, "log", st_before["positions"]["log"], st_before["digests"]["log"], persistent=True)
        self.assertTrue(snap_rec["ok"])
        self.assertEqual(snap_rec["corrupt_lines"], 1)
        self.assertEqual((snap_rec["records"][0]["category"], snap_rec["records"][0]["reason"]), ("unresolved", "corrupt_line"))
        r_rec = bi.ingest(self.log, "log", snap_rec["start"], snap_rec["end"], snap_rec["records"], prefix_digest=snap_rec["digest"])
        self.assertEqual(len([k for k, v in r_rec["inbox"]["work"].items() if v["data"]["type"] == "unresolved"]), 7)

    def test_truncation_prefix_rewrite_and_missing_initialized_log(self):
        ev1 = {"id": "tr-1", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold", "road": "board (signed)"}
        bi.append_action(ev1, self.log, strict=True)
        self.assertTrue(bi.log_initialized(self.log).exists())
        r1 = bi.take_logs(self.log)
        self.assertTrue(r1["ok"])
        orig_bytes = self.log.read_bytes()
        # 1. Truncate shorter than saved position -> blocked
        self.log.write_bytes(orig_bytes[:10])
        r_short = bi.take_logs(self.log)
        self.assertFalse(r_short["ok"])
        self.assertIn("action log truncated", r_short["blocked"])
        # 2. Truncate and rewrite equal/longer size with different prefix -> caught by prefix digest!
        rewritten = (json.dumps(dict(ev1, id="tr-x", text="A" * 40), sort_keys=True) + "\n").encode()
        self.assertGreaterEqual(len(rewritten), len(orig_bytes))
        self.log.write_bytes(rewritten)
        r_rew = bi.take_logs(self.log)
        self.assertFalse(r_rew["ok"])
        self.assertIn("action log truncated", r_rew["blocked"])
        # 3. Missing initialized log -> blocked
        self.log.unlink()
        r_miss = bi.take_logs(self.log)
        self.assertFalse(r_miss["ok"])
        self.assertIn("missing initialized action log", r_miss["blocked"])
        # 4. Also missing initialized log AND truncated-to-zero initialized log BEFORE inbox ever read it
        log2 = self.dir / "state2/actions.jsonl"
        bi.append_action(ev1, log2, strict=True)
        log2.write_bytes(b"")
        r_zero = bi.take_logs(log2)
        self.assertFalse(r_zero["ok"])
        self.assertIn("action log truncated", r_zero["blocked"])
        log2.unlink()
        r_miss2 = bi.take_logs(log2)
        self.assertFalse(r_miss2["ok"])
        self.assertIn("missing initialized action log", r_miss2["blocked"])
        # Restore original log -> recovers cleanly
        self.log.write_bytes(orig_bytes)
        r_ok = bi.take_logs(self.log)
        self.assertTrue(r_ok["ok"])

    def test_inbox_prefix_digest_validation_and_uncertain_recovery(self):
        h0 = hashlib.sha256(b"hello\n").hexdigest()
        h1 = hashlib.sha256(b"hello\nworld\n").hexdigest()
        inbox.replace(self.log, lambda s: inbox.take(s, "log", 0, 6, [], prefix_digest=h0))
        self.assertEqual(inbox.load(self.log)["digests"], {"log": h0})
        # Advancing a digested source without prefix_digest is Refused
        with self.assertRaises(inbox.Refused):
            inbox.replace(self.log, lambda s: inbox.take(s, "log", 6, 12, []))
        # Bad hex digest is Refused
        with self.assertRaises(inbox.Refused):
            inbox.replace(self.log, lambda s: inbox.take(s, "log", 6, 12, [], prefix_digest="bad"))
        # Changing digest without advancing is Refused
        with self.assertRaises(inbox.Refused):
            inbox.replace(self.log, lambda s: inbox.take(s, "log", 6, 6, [], prefix_digest=h1))
        # Dangling digest in check() is Unread
        bad = inbox.load(self.log)
        bad["digests"]["ghost"] = h0
        with self.assertRaises(inbox.Unread):
            inbox.check(bad)
        # Non-hashed received_at validation in take(), check(), and drop on settle()
        for bad_rv in (True, 0, -5, float("nan"), float("inf"), "now"):
            with self.assertRaises(inbox.Refused):
                inbox.replace(self.log, lambda s: inbox.take(s, "room:rv", 0, 1, [{"id": "rv1", "at": 1, "data": {"id": "rv1"}, "received_at": bad_rv}]))
        inbox.replace(self.log, lambda s: inbox.take(s, "room:rv", 0, 1, [{"id": "rv1", "at": 1, "data": {"id": "rv1"}, "received_at": NOW}]))
        self.assertEqual(inbox.load(self.log)["work"]["rv1"]["received_at"], NOW)
        # All-or-none: a Refused batch never mutates existing s["work"][ident]["received_at"] in place
        st_live = inbox.load(self.log)
        with self.assertRaises(inbox.Refused):
            inbox.take(st_live, "room:rv", 1, 2, [
                {"id": "rv1", "at": 2, "data": {"id": "rv1"}, "received_at": NOW - 100},
                {"id": "rv2", "at": 99, "data": {"id": "rv2"}},
            ])
        self.assertEqual(st_live["work"]["rv1"]["received_at"], NOW)
        bad_row = inbox.load(self.log)
        bad_row["work"]["rv1"]["received_at"] = -1
        with self.assertRaises(inbox.Unread):
            inbox.check(bad_row)
        inbox.replace(self.log, lambda s: inbox.settle(s, "rv1", "applied", NOW + 1))
        self.assertNotIn("received_at", inbox.load(self.log)["done"]["rv1"])
        # Uncertain recovery in take_logs: post-rename confirm fails once, preserves committed records (including unrelated), taken & conflicts
        log_u = self.dir / "state_u/actions.jsonl"
        self.write_line(log_u, {"id": "u-1", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold", "road": "board (signed)"})
        self.write_line(log_u, {"id": "u-2", "kind": "snooze", "key": "card-1", "at": NOW, "road": "board (signed)"})
        real_confirm = durable.confirm
        tripped = []

        def flaky_confirm(p, m):
            if not tripped:
                tripped.append(True)
                raise OSError("sync glitch after rename")
            return real_confirm(p, m)

        with patch.object(durable, "confirm", flaky_confirm):
            ru = bi.take_logs(log_u)
        self.assertTrue(ru["ok"])
        self.assertIn("ev:u-1", ru["inbox"]["work"])
        self.assertEqual(ru["taken"], ["ev:u-1"])
        self.assertEqual([r["event_id"] for r in ru["records"]], ["u-1", "u-2"])
        self.assertEqual((ru["sources"]["log"]["start"], ru["sources"]["log"]["end"]), (0, log_u.stat().st_size))

    def test_snapshot_waits_for_locked_append_rollback_so_fsync_failure_never_wedges_inbox(self):
        ev1 = {"id": "lk-1", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold", "road": "board (signed)"}
        ev2 = {"id": "lk-2", "kind": "answer", "key": DOC_KEY + "#D2", "text": "hold", "road": "board (signed)"}
        bi.append_action(ev1, self.log, strict=True)
        self.assertTrue(bi.take_logs(self.log)["ok"])
        entered, release = threading.Event(), threading.Event()
        real_fsync = os.fsync
        state_ino = self.log.stat().st_ino
        failed_once = []

        def slow_failing_fsync(fd):
            if os.fstat(fd).st_ino == state_ino and not failed_once:
                failed_once.append(True)
                entered.set()
                release.wait(timeout=5)
                raise OSError("EIO on fsync")
            return real_fsync(fd)

        snap_res = {}
        with patch.object(os, "fsync", slow_failing_fsync):
            t_app = threading.Thread(target=lambda: self.assertRaises(OSError, bi.append_action, ev2, self.log, None, True))
            t_app.start()
            self.assertTrue(entered.wait(timeout=5))
            t_snap = threading.Thread(target=lambda: snap_res.setdefault("r", bi.take_logs(self.log)))
            t_snap.start()
            release.set()
            t_app.join(timeout=5)
            t_snap.join(timeout=5)
        self.assertTrue(snap_res["r"]["ok"])
        self.assertNotIn("ev:lk-2", snap_res["r"]["inbox"]["work"])
        # Subsequent read still succeeds cleanly (never permanently wedged as truncated)
        self.assertTrue(bi.take_logs(self.log)["ok"])

    def test_checked_signed_append_fsync_short_write_partial_post_and_missing_init(self):
        # 1. Successful POST fsyncs file and parent dir (marker), trims padded id
        seen_fsync = []
        real_fsync = os.fsync

        def spy_fsync(fd):
            seen_fsync.append("dir" if stat.S_ISDIR(os.fstat(fd).st_mode) else "file")
            return real_fsync(fd)

        pay = json.dumps({"id": "  p-1  ", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold"}).encode()
        with patch.object(os, "fsync", spy_fsync):
            code, body = self.post(pay)
        self.assertEqual((code, body["ok"]), (200, True))
        self.assertEqual(seen_fsync, ["file", "dir", "dir"], "the line, then the folder before the marker stands, then the marker")
        self.assertTrue(bi.log_initialized(self.log).exists())
        self.assertEqual(json.loads(self.log.read_text().splitlines()[0])["id"], "p-1")

        # 2. Short write that succeeds across chunks writes complete line
        real_write = os.write
        chunks_written = []

        def chunked_write(fd, buf):
            if len(buf) > 12:
                chunks_written.append(12)
                return real_write(fd, buf[:12])
            return real_write(fd, buf)

        pay2 = json.dumps({"id": "p-2", "kind": "answer", "key": DOC_KEY + "#D2", "text": "hold"}).encode()
        with patch.object(os, "write", chunked_write):
            code2, _ = self.post(pay2)
        self.assertEqual(code2, 200)
        self.assertTrue(chunks_written)
        self.assertEqual(len(self.log.read_text().splitlines()), 2)

        # 3. Short write on persistent log followed by failure rolls back partial bytes; partial batch POST leaves synced prefix replayable
        before_bytes = self.log.read_bytes()
        state_ino = self.log.stat().st_ino
        state_calls = []

        def partial_then_fail(fd, buf):
            if os.fstat(fd).st_ino == state_ino:
                state_calls.append(len(buf))
                if len(state_calls) == 1:
                    return real_write(fd, buf)   # first action in batch succeeds on persistent log
                if len(state_calls) == 2:
                    return real_write(fd, buf[:10])   # second action writes 10 bytes then fails
                raise OSError("ENOSPC")
            return real_write(fd, buf)

        batch = json.dumps({"actions": [
            {"id": "p-3a", "kind": "answer", "key": DOC_KEY + "#D3", "text": "hold"},
            {"id": "p-3b", "kind": "answer", "key": DOC_KEY + "#D4", "text": "hold"},
        ]}).encode()
        drained = []
        with patch.object(os, "write", partial_then_fail):
            code3, body3 = self.post(batch, drain_fn=lambda root, verified=(): (drained.append(verified), {"drained": 0, "receipts": {}, "lines": []})[1])
        self.assertEqual((code3, body3["ok"], len(state_calls)), (500, False, 3))
        self.assertEqual(drained, [], "failed POST must not drain or return 200")
        # p-3a synced cleanly, p-3b's 10 partial bytes rolled back: log ends on '\n' and take_logs reads p-1, p-2, p-3a cleanly!
        after_bytes = self.log.read_bytes()
        self.assertGreater(len(after_bytes), len(before_bytes))
        self.assertTrue(after_bytes.endswith(b"\n"))
        rt = bi.take_logs(self.log)
        self.assertTrue(rt["ok"])
        self.assertEqual(sorted(rt["inbox"]["work"]), ["ev:p-1", "ev:p-2", "ev:p-3a"])

        # 3b. Zero-byte short write rolls back and returns 500
        pre_zero = self.log.read_bytes()
        zero_calls = []

        def zero_short_write(fd, buf):
            if os.fstat(fd).st_ino == state_ino:
                zero_calls.append(len(buf))
                return real_write(fd, buf[:6]) if len(zero_calls) == 1 else 0
            return real_write(fd, buf)

        with patch.object(os, "write", zero_short_write):
            code3z, _ = self.post(json.dumps({"id": "p-3z", "kind": "done", "key": "c1"}).encode())
        self.assertEqual(code3z, 500)
        self.assertEqual(self.log.read_bytes(), pre_zero)

        # 3c. Disposable cache write failure never fails a synced persistent POST
        bad_cache_dir = self.dir / "ro-cache"
        bad_cache_dir.mkdir()
        (bad_cache_dir / "actions.jsonl").mkdir()   # directory blocks cache append
        bi.append_action({"id": "p-3c", "kind": "done", "key": "c1", "road": "board (signed)"},
                         self.log, bad_cache_dir / "actions.jsonl", strict=True)
        self.assertIn('"p-3c"', self.log.read_text())

        # 4. fsync failure returns 500
        with patch.object(os, "fsync", side_effect=OSError("EIO")):
            code4, _ = self.post(json.dumps({"id": "p-4", "kind": "done", "key": "c1"}).encode())
        self.assertEqual(code4, 500)

        # 5. Missing, zero-truncated, or dangling-symlink initialized log refused on BOTH strict and non-strict appends
        self.log.unlink()
        code5, _ = self.post(json.dumps({"id": "p-5", "kind": "done", "key": "c1"}).encode())
        self.assertEqual(code5, 500)
        self.assertFalse(self.log.exists())
        bi.append_action({"id": "p-5ns", "kind": "done", "key": "c1", "road": "room"}, self.log, strict=False)
        self.assertFalse(self.log.exists(), "non-strict append must not recreate deleted initialized log")
        self.assertEqual(bi.take_logs(self.log)["blocked"], ["missing initialized action log"])
        # Zero-truncated initialized log refused on strict and non-strict
        self.log.write_bytes(b"")
        code5z, _ = self.post(json.dumps({"id": "p-5z", "kind": "done", "key": "c1"}).encode())
        self.assertEqual((code5z, self.log.stat().st_size), (500, 0))
        bi.append_action({"id": "p-5zns", "kind": "done", "key": "c1", "road": "room"}, self.log, strict=False)
        self.assertEqual(self.log.stat().st_size, 0)
        self.assertEqual(bi.take_logs(self.log)["blocked"], ["action log truncated"])
        # Dangling symlink at initialized log refused without creating target
        self.log.unlink()
        ghost = self.dir / "ghost-target.jsonl"
        self.log.symlink_to(ghost)
        code5l, _ = self.post(json.dumps({"id": "p-5l", "kind": "done", "key": "c1"}).encode())
        self.assertEqual((code5l, ghost.exists()), (500, False))
        bi.append_action({"id": "p-5lns", "kind": "done", "key": "c1", "road": "room"}, self.log, strict=False)
        self.assertFalse(ghost.exists())
        self.assertEqual(bi.take_logs(self.log)["blocked"], ["action log unreadable"])

        # 6. Pre-S21 action log already tracked by inbox: take_logs confirms marker, and even without marker POST refuses recreation
        log_pre = self.dir / "pre_s21/actions.jsonl"
        self.write_line(log_pre, {"id": "pre-1", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold", "road": "board (signed)"})
        self.assertTrue(bi.take_logs(log_pre)["ok"])
        self.assertTrue(bi.log_initialized(log_pre).exists())
        bi.log_initialized(log_pre).unlink()   # simulate missing marker while inbox tracks positions["log"] > 0
        log_pre.unlink()
        with patch.dict(os.environ, {"HELM_ACTIONS_FILE": str(log_pre)}):
            code6, _ = self.post(json.dumps({"id": "pre-2", "kind": "answer", "key": DOC_KEY + "#D2", "text": "hold"}).encode())
        self.assertEqual((code6, log_pre.exists()), (500, False))

        # 7. Unterminated trailing line in persistent log refuses POST 500 without gluing new press onto torn fragment
        log_torn = self.dir / "torn_tail/actions.jsonl"
        self.write_line(log_torn, {"id": "tt-1", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold", "road": "board (signed)"})
        self.write_raw(log_torn, b'{"id":"crashed","kind":"an')
        before_torn = log_torn.read_bytes()
        with patch.dict(os.environ, {"HELM_ACTIONS_FILE": str(log_torn)}):
            code7, _ = self.post(json.dumps({"id": "tt-2", "kind": "answer", "key": DOC_KEY + "#D2", "text": "hold"}).encode())
        self.assertEqual(code7, 500)
        self.assertEqual(log_torn.read_bytes(), before_torn)
        self.assertIn("incomplete trailing line", bi.take_logs(log_torn)["blocked"])

        # 8. Unterminated trailing line in disposable cache log is left untouched by POST /action (sync=False),
        # never glued into a durable corrupt_line blocker, and recovers cleanly when cache log is purged
        log_ok = self.dir / "torn_cache_state/actions.jsonl"
        cache_torn_dir = self.dir / "torn_cache"
        cache_torn_dir.mkdir()
        cache_torn = cache_torn_dir / "actions.jsonl"
        self.write_line(log_ok, {"id": "tc-1", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold", "road": "board (signed)"})
        self.write_line(cache_torn, {"id": "tc-1", "kind": "answer", "key": DOC_KEY + "#D1", "text": "hold", "road": "board (signed)"})
        self.write_raw(cache_torn, b'{"id":"crashed","kind":"an')
        before_cache_torn = cache_torn.read_bytes()
        r_pre = bi.take_logs(log_ok, cache_torn)
        self.assertEqual((r_pre["ok"], r_pre["blocked"], r_pre["unresolved"]), (False, ["incomplete trailing line"], []))
        with patch.dict(os.environ, {"HELM_ACTIONS_FILE": str(log_ok), "PLAN_CACHE_DIR": str(cache_torn_dir)}):
            saved_cache_dir = self.cache_dir
            self.cache_dir = cache_torn_dir
            try:
                code8, body8 = self.post(json.dumps({"id": "sn-1", "kind": "snooze", "key": "card-1"}).encode())
            finally:
                self.cache_dir = saved_cache_dir
        self.assertEqual((code8, body8["ok"]), (200, True))
        self.assertEqual(cache_torn.read_bytes(), before_cache_torn)
        r_post = bi.take_logs(log_ok, cache_torn)
        self.assertEqual((r_post["ok"], r_post["blocked"], r_post["unresolved"]), (False, ["incomplete trailing line"], []))
        cache_torn.unlink()
        r_purged = bi.take_logs(log_ok, cache_torn)
        self.assertEqual((r_purged["ok"], r_purged["blocked"], r_purged["unresolved"]), (True, [], []))

    def test_a_first_append_whose_folder_sync_fails_is_taken_back_and_the_next_syncs_again(self):
        real = durable.sync
        for failing in (1, 2):   # before the marker is touched, and after
            with self.subTest(failing=failing):
                log = self.dir / ("first-%d" % failing) / "actions.jsonl"
                calls = []

                def sync(folder):
                    calls.append(folder)
                    if len(calls) == failing:
                        raise OSError("EIO")
                    return real(folder)
                with patch.dict(os.environ, {"HELM_ACTIONS_FILE": str(log)}), patch.object(durable, "sync", sync):
                    self.assertEqual(self.post(b'{"id":"h1","kind":"hail","key":"c"}')[0], 500)
                    self.assertEqual((log.read_bytes(), bi.log_initialized(log).exists()), (b"", False))
                    before = len(calls)
                    self.assertEqual(self.post(b'{"id":"h2","kind":"hail","key":"c"}')[0], 200)
                    self.assertGreater(len(calls), before)
                self.assertEqual([json.loads(l)["id"] for l in log.read_text().splitlines()], ["h2"])

    def test_a_batch_with_an_entry_that_has_no_id_is_refused_whole(self):
        good = {"id": "g1", "kind": "done", "key": "card-1"}
        for bad in ({"id": " ", "kind": "answer", "key": DOC_KEY + "#D1"}, {"kind": "done"}, {"id": "x"}, 7):
            code, body = self.post(json.dumps({"actions": [good, bad]}).encode())
            self.assertEqual((code, body["ok"], self.log.exists()), (400, False, False), bad)

    def test_the_drain_never_runs_a_press_whose_append_is_taken_back(self):
        self.assertEqual(self.post(b'{"id":"k0","kind":"done","key":"card-0"}')[0], 200)
        real, ino, drained, threads = os.fsync, self.log.stat().st_ino, [], []

        def fsync(fd):
            if os.fstat(fd).st_ino == ino and not threads:
                t = threading.Thread(target=lambda: drained.append(h.act_drain(self.cache_dir)))
                threads.append(t)
                t.start()
                t.join(0.5)   # the drain meets the held lock
                raise OSError("EIO")
            return real(fd)
        with patch.object(os, "fsync", fsync), self.assertRaises(OSError):
            bi.append_action({"id": "k1", "kind": "done", "key": "card-1", "road": "board (signed)"}, self.log, strict=True)
        threads[0].join(60)
        self.assertTrue(drained)
        seen = h.read_board_state(self.cache_dir).get("drained") or {}
        self.assertIn("k0", seen)
        self.assertNotIn("k1", seen)

    def test_a_press_with_a_line_separator_in_its_text_is_drained(self):
        for i, ch in enumerate("\u2028\u2029\x85"):
            bi.append_action({"id": "ls%d" % i, "kind": "done", "key": "card" + ch, "road": "board (signed)"}, self.log, strict=True)
        self.write_line(self.log, {"id": "ls9", "kind": "done", "key": "old\u2028", "road": "board (signed)"})   # as main wrote it
        self.assertEqual(json.loads(self.log.read_text(encoding="utf-8").splitlines()[0])["key"], "card\u2028")
        h.act_drain(self.cache_dir)
        self.assertLessEqual({"ls0", "ls1", "ls2", "ls9"}, set(h.read_board_state(self.cache_dir).get("drained") or {}))

    def test_code_stamp_moves_with_the_files_that_save_a_press(self):
        me = str(MODULE / "bin/helm_render.py")
        base = h._code_stamp(me)
        fake = self.dir / "fake.py"
        fake.write_text("two")
        for mod in (bi, inbox, durable):
            with patch.object(mod, "__file__", str(fake)):
                self.assertNotEqual(h._code_stamp(me), base, mod.__name__)

    def test_act_drain_snapshots_into_board_inbox(self):
        self.write_line(self.log, {"id": "d-1", "kind": "snooze", "key": "card-1", "at": NOW, "road": "board (signed)"})
        res = h.act_drain(root=self.cache_dir)
        self.assertEqual(res["drained"], 1)
        self.assertTrue(inbox.path(self.log).exists())
        state = inbox.load(self.log)
        self.assertEqual(state["positions"]["log"], self.log.stat().st_size)



@unittest.skipUnless((ROOT / "modules/sextant/lib/startword.py").is_file(), "sextant's startword is not in this tree")
class IdeaStartWord(Base):
    """A start word in an idea's own text counts from when the idea was sent (idea-entry S17). It stands here, not in
    idea_capture_cases.py: it reads the envelope, and no real `sparks drop` runs."""

    def at(self, *a):
        return dt.datetime(2026, 12, *a).timestamp()

    def drain(self, env, sent, clock, signed=False, fail=False):
        """`(the start handed to sparks drop or "no drop", the receipt, the proof record)` for one drain at `clock`."""
        starts, bstate = [], {"later": [], "receipts": {}, "drained": {}}
        (self.cache_dir / "overview-space.txt").write_text("demo")

        def drop(text, road, start=None, **_kw):
            starts.append(start)
            if fail:
                return None, ic.INBOX_AWAY[0], True
            out = self.dir / ("drop-%s.txt" % env["id"])
            out.write_text(text, encoding="utf-8")
            return {"path": str(out), "source": road, "start": start}, None, False

        with patch.object(ic, "_run_drop", drop), patch.object(ic.time, "time", lambda: clock):
            ic.drain_idea(env, bstate, clock, signed, self.cache_dir, actions_file=self.log, room_time=None if signed else sent,
                          verified={ic.verified_binding(env)} if signed else None)
        rec = ic.load_proofs(self.log)["proofs"][env["id"]]
        return starts[0] if starts else "no drop", bstate["receipts"][env["id"]], rec

    def test_the_words_are_read_as_of_the_send(self):
        for words, sent, clock, want in (
            ("Add a chart. Cast off at 9.", self.at(28, 8, 58), self.at(28, 9, 3), ("2026-12-28 09:00", True)),
            ("Add a chart. Cast off at 9.", self.at(28, 8, 50), self.at(28, 8, 55), (None, False)),
            ("Add a chart. Cast off in 5 hours.", self.at(28, 8, 0), self.at(28, 9, 0), ("2026-12-28 13:00", False)),
            ("Add a chart. Cast off tonight.", self.at(27, 22, 30), self.at(28, 8, 0), ("2026-12-27 22:30", True)),
            ("Add a chart. Cast off tonight.", self.at(27, 21, 0), self.at(27, 22, 30), ("2026-12-27 22:00", True)),
            ("Add a chart. Cast off now.", self.at(25, 8, 0), self.at(28, 8, 0), (None, False)),
            ("Add a legend cast off tomorrow at 9", self.at(25, 8, 0), self.at(28, 8, 0), (None, False)),   # trailing
            ("Add a chart.", self.at(25, 8, 0), self.at(28, 8, 0), (None, False)),
            ("Add a chart. Cast off at 9.", None, self.at(28, 9, 3), (None, False)),
            ("Add a chart. Cast off at 9.", self.at(28, 9, 5), self.at(28, 9, 3), (None, False)),   # a send ahead of the clock
        ):
            with self.subTest(words=words, sent=sent):
                self.assertEqual(ic._word_as_sent(words, sent, clock), want)

    def test_a_late_room_idea_keeps_its_time_and_its_replay_is_the_same_idea(self):
        env = {"id": "word-late", "kind": "idea", "text": "Add a filter. Cast off tomorrow at 9."}
        sent, clock = self.at(24, 15, 0), self.at(27, 15, 0)
        start, receipt, rec = self.drain(env, sent, clock)
        self.assertEqual((start, receipt["state"]), ("2026-12-25 09:00", "kept"))
        self.assertIn("has passed", receipt["detail"])
        self.assertEqual((rec["status"], rec["start"]), ("filed", None))
        start, receipt, _ = self.drain(env, sent, clock)
        self.assertEqual((start, receipt["state"]), ("no drop", "kept"))

    def test_a_press_retried_after_its_time_is_never_queued_a_day_late(self):
        env = {"id": "word-retry", "kind": "idea", "text": "Add an axis. Cast off at 9.", "road": "board (signed)",
               "received_at": self.at(28, 8, 58)}
        env["capture_proof"] = ic.token_proof(env, "tok", "http://localhost:43219", env["received_at"])
        start, receipt, _ = self.drain(env, None, self.at(28, 8, 59), signed=True, fail=True)
        self.assertEqual((start, receipt["state"]), (None, "retry"))
        start, receipt, _ = self.drain(env, None, self.at(28, 9, 3), signed=True)
        self.assertEqual((start, receipt["state"]), ("2026-12-28 09:00", "kept"))
        self.assertIn("has passed", receipt["detail"])


if __name__ == "__main__":
    unittest.main()
