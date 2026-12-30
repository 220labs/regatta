"""Draft summaries through the real comms book and Helm's shared board; no provider or network."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]


class DraftCards(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.import_dir = tempfile.TemporaryDirectory(prefix="comms-board-import-")
        cls.import_env = patch.dict(os.environ, {"HOME": cls.import_dir.name, "REGATTA_CONFIG": cls.import_dir.name})
        cls.import_env.start()
        sys.path.insert(0, str(ROOT / "modules/helm/bin"))
        import helm_render
        cls.h = helm_render
        cls.common = helm_render.helmlib._common()
        cls.comms = cls.common.load_source("commslib", ROOT / "modules/comms/lib/commslib.py")

    @classmethod
    def tearDownClass(cls):
        cls.import_env.stop()
        cls.import_dir.cleanup()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="comms-board-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        cfg, state, projects = [self.root / n for n in ("cfg", "state", "projects")]
        self.anchor = projects / "qz-sealed-card"
        self.anchor.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.anchor)], check=True, timeout=10)
        (self.anchor / ".git/info/exclude").write_text("/.regatta/comms.json\n/.regatta/comms-state/\n")
        (self.anchor / ".regatta").mkdir(mode=0o700)
        self.reg = {"repos": {"qz-sealed-card": {}}, "scopes": {
            "qz-sealed-card": {"repos": ["qz-sealed-card"], "confidential": True, "berths": ["testhost"]}}}
        (cfg / "wharf").mkdir(parents=True)
        (cfg / "wharf/repos.json").write_text(json.dumps(self.reg))
        (cfg / "comms").mkdir()
        def acct(name, rig="gmail", scope="public"):
            return {"id": name, "rig": rig, "address": name + "@" + "example.invalid", "scopes": [scope]}
        (cfg / "comms/book.json").write_text(json.dumps({"v": 1, "accounts": [
            acct("acct-a"), acct("acct-b", "outlook"), acct("empty")], "contacts": []}))
        scoped = self.anchor / ".regatta/comms.json"
        scoped.write_text(json.dumps({"v": 1, "scope": "qz-sealed-card", "accounts": [acct("acct-conf-card", scope="qz-sealed-card")], "contacts": []}))
        scoped.chmod(0o600)
        self.enter = contextlib.ExitStack()
        self.addCleanup(self.enter.close)
        self.enter.enter_context(patch.dict(os.environ, {"HOME": str(self.root), "REGATTA_CONFIG": str(cfg),
            "REGATTA_STATE": str(state), "CLAUDE_REPOS_JSON": str(cfg / "wharf/repos.json"),
            "PLAN_CACHE_DIR": str(self.root / "cache")}))
        self.enter.enter_context(patch.object(self.common, "PROJECTS", projects))
        self.enter.enter_context(patch.object(self.common, "host_name", return_value="testhost"))
        self.enter.enter_context(patch.object(self.h.helmlib, "guard_unread", return_value=False))
        # a board another person reads strips guarded cards (helmlib.board_strips; the core read its config at import)
        self.enter.enter_context(patch.object(self.h.helmlib, "board_strips", return_value=True))
        self.kw = dict(config_dir=cfg, state_dir=state, projects_dir=projects, home=self.root)
        self.book = self.comms.load_book(**self.kw, include_state=False)
        self.accounts = {a["id"]: a for a in self.book["accounts"]}
        self.assertEqual(set(self.accounts), {"acct-a", "acct-b", "empty", "acct-conf-card"})

    def draft(self, account="acct-a"):
        return self.comms.record_draft(self.accounts[account], provider_id="provider-ref", to_names=[],
            recipients_addrs=["someone" + "@" + "example.invalid"], text="PRIVATE BODY", subject="PRIVATE SUBJECT", book=self.book)

    def card_path(self, account="acct-a"):
        return self.comms.account_paths(self.accounts[account], book=self.book)["comms_state_dir"] / "card.json"

    def test_counts_and_withdrawal(self):
        first = self.draft()
        self.draft()
        self.draft("acct-b")
        cards = self.h.draft_cards()
        self.assertEqual([c["title"] for c in cards], ["gmail / acct-a: 2 drafts, 0 proposals waiting", "outlook / acct-b: 1 draft, 0 proposals waiting"])
        key = cards[0]["key"]
        sig = self.h.board_sig({"columns": [{"cards": cards}]})
        self.comms.update_draft_status(self.accounts["acct-a"], first["n"], "sent", book=self.book)
        newer = self.h.draft_cards()
        self.assertEqual(newer[0]["key"], key)
        self.assertNotEqual(self.h.board_sig({"columns": [{"cards": newer}]}), sig)
        self.comms.update_draft_status(self.accounts["acct-a"], first["n"] + 1, "discarded", book=self.book)
        self.assertEqual(len(self.h.draft_cards()), 1)

    def test_proposals_share_one_account_card(self):
        caller = self.comms.caller_scope(self.root, sid=None)
        def propose(n, account="acct-a", scope_caller=caller):
            return self.comms.record_proposal(self.book, scope_caller, name="person-%d" % n,
                channel="mail", handle="person-%d" % n + "@" + "example.invalid", account_id=account)
        propose(1)
        cards = self.h.draft_cards()
        self.assertEqual([c["title"] for c in cards], ["gmail / acct-a: 0 drafts, 1 proposal waiting"])
        key, sig = cards[0]["key"], self.h.board_sig({"columns": [{"cards": cards}]})
        propose(2)
        self.assertNotEqual(self.h.board_sig({"columns": [{"cards": self.h.draft_cards()}]}), sig)
        propose(3)
        self.draft()
        self.draft()
        cards = self.h.draft_cards()
        self.assertEqual([c["title"] for c in cards], ["gmail / acct-a: 2 drafts, 3 proposals waiting"])
        self.assertEqual(cards[0]["key"], key)
        self.assertNotEqual(self.h.board_sig({"columns": [{"cards": cards}]}), sig)
        confidential = self.comms.caller_scope(self.anchor, sid=None)
        propose(4, "acct-conf-card", confidential)
        private = next(c for c in self.h.draft_cards() if c["guarded"])
        self.h.strip_guarded([private])
        self.assertEqual(private["title"], "guarded — open it")
        self.assertNotIn("person-", json.dumps(cards + [private]))
        self.assertNotIn("@", json.dumps(cards + [private]))

    def test_managed_card_parents_are_plain_and_private(self):
        self.draft()
        self.draft("acct-conf-card")
        shared = self.card_path().parent.parent
        base = self.anchor / ".regatta/comms-state"
        for parent in (shared, self.anchor / ".regatta", base, base / "comms"):
            for mode in (0o750, 0o770):
                with self.subTest(parent=parent.name, mode=mode):
                    parent.chmod(mode)
                    try:
                        with self.assertRaises(self.comms.Refused):
                            self.comms.card_summaries(self.book)
                        self.assertEqual(parent.stat().st_mode & 0o777, mode)
                    finally:
                        parent.chmod(0o700)
            target = parent.with_name(parent.name + "-saved")
            parent.rename(target)
            parent.symlink_to(target, target_is_directory=True)
            try:
                with self.subTest(parent=parent.name, link=True):
                    with self.assertRaises(self.comms.Refused):
                        self.comms.card_summaries(self.book)
                    self.assertTrue(parent.is_symlink())
            finally:
                parent.unlink()
                target.rename(parent)
        self.assertEqual(len(self.h.draft_cards()), 2)

    def test_summary_only_and_no_writes(self):
        self.assertEqual(self.h.draft_cards(), [])
        self.assertFalse((self.kw["state_dir"] / "comms").exists())
        self.draft()
        p = self.card_path()
        data = json.loads(p.read_text())
        data.update(text="PRIVATE BODY", address="acct-conf-card" + "@" + "example.invalid", refs={"n": 99})
        p.write_text(json.dumps(data))
        before = {f: f.read_bytes() for f in self.root.rglob("*") if f.is_file()}
        import comms_state
        with patch.object(comms_state, "load_disk_state", side_effect=AssertionError("token/send state read")), \
                patch.object(comms_state, "list_drafts", side_effect=AssertionError("ledger read")):
            cards = self.h.draft_cards()
        self.assertEqual(len(cards), 1)
        self.assertNotIn("PRIVATE", json.dumps(cards))
        self.assertNotIn("@", json.dumps(cards))
        self.assertEqual(before, {f: f.read_bytes() for f in self.root.rglob("*") if f.is_file()})

    def test_confidential_scrub_and_unread_guards(self):
        self.draft("acct-conf-card")
        cards = self.h.draft_cards()
        self.assertTrue(cards[0]["guarded"])
        self.assertEqual(cards[0]["_cwd"], str(self.anchor))
        self.h.key_cards(cards)
        for key in self.h.SCOPE_ONLY:
            cards[0].pop(key, None)
        self.h.strip_guarded(cards)
        self.assertEqual(cards[0]["title"], "guarded — open it")
        self.assertTrue(cards[0]["key"].startswith("guarded:"))
        self.assertNotIn("acct-conf-card", json.dumps(cards))
        self.assertNotIn("qz-sealed-card", json.dumps(cards))
        self.draft()
        with patch.object(self.h.helmlib, "guard_unread", return_value=True):
            self.assertTrue(all(c["guarded"] for c in self.h.draft_cards()))
        with patch.object(self.common, "host_name", return_value="otherhost"):
            self.assertEqual(len(self.h.draft_cards()), 1)

    def test_bad_summaries_never_export_data(self):
        self.draft()
        p = self.card_path()
        data = json.loads(p.read_text())
        for change in ({"waiting_drafts": True}, {"waiting_drafts": -1}, {"waiting_proposals": True},
                       {"waiting_proposals": -1}, {"waiting_proposals": "1"}, {"waiting_proposals": None}, {"v": True},
                       {"account": "other"}, {"updated_at": "PRIVATE BODY"}):
            with self.subTest(change=change):
                p.write_text(json.dumps({**data, **change}))
                with self.assertRaises(self.comms.Refused):
                    self.comms.card_summaries(self.book)
        p.write_text("{PRIVATE BODY")
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.h.draft_cards(), [])
        self.assertNotIn("PRIVATE", err.getvalue())
        p.write_text(json.dumps(data))
        p.chmod(0o644)
        with self.assertRaises(self.comms.Refused):
            self.comms.card_summaries(self.book)
        p.chmod(0o600)
        target = p.with_name("saved")
        p.rename(target)
        p.symlink_to(target)
        with self.assertRaises(self.comms.Refused):
            self.comms.card_summaries(self.book)

    def test_bad_book_and_absent_peer(self):
        for flag in ("torn_registry", "shared_error", "scope_errors"):
            with self.assertRaises(self.comms.Refused):
                self.comms.card_summaries({**self.book, flag: True})
        with patch.object(self.h.helmlib, "peer", return_value=None), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.h.draft_cards(), [])
        self.assertIn("comms not installed", err.getvalue())

    def test_overview_exports_guarded_cards_and_queue(self):
        self.draft()
        self.comms.record_proposal(self.book, self.comms.caller_scope(self.anchor, sid=None),
            name="person-private", channel="mail", handle="person-private" + "@" + "example.invalid",
            account_id="acct-conf-card")
        sources = {"ops_json": None, "poll_cards": [], "memo_cards": [], "lookout_cards": [],
            "stall_cards": ([], {}), "run_cards": [], "waiting_cards": [], "road_cards": [], "trim_cards": [],
            "todo_cards": [], "held_cards": [], "pr_cards": ([], 0), "done_cards": [], "intake_cards": [],
            "read_later": [], "read_receipts": [], "skippers_view": [], "day_reports": {},
            "ops_row": None, "week_line": None, "paused_note": None, "talk_note": None,
            "timeline": [], "_doc_ships_safe": [], "deployed_board_url": None}
        import main_check
        import scope_days
        import scope_doc
        reports_view = self.h.reports_view
        with contextlib.ExitStack() as ctx:
            for name, value in sources.items():
                ctx.enter_context(patch.object(self.h, name, return_value=value))
            ctx.enter_context(patch.object(self.h, "reports_view", side_effect=lambda prs, at, empty=False, **kw:
                              reports_view(prs, at, empty=True) if empty else []))
            ctx.enter_context(patch.object(self.h.helmlib, "list_plans", return_value=[]))
            ctx.enter_context(patch.object(main_check, "cards", return_value=[]))
            ctx.enter_context(patch.object(scope_days, "report"))   # the cards alone: the days are read only from inside the scope
            ctx.enter_context(patch.dict(os.environ, {"PLAN_NO_GH": "1"}))
            overview = self.h.overview_state()
            scope = "qz-sealed-card"
            scoped, _, _ = scope_doc.build(scope, self.common, self.reg, self.reg["scopes"][scope])
            other = "qz-other-card"
            other_sc = {"confidential": True, "repos": [other]}
            other_reg = {**self.reg, "repos": {**self.reg["repos"], other: {}},
                         "scopes": {**self.reg["scopes"], other: other_sc}}
            elsewhere, _, _ = scope_doc.build(other, self.common, other_reg, other_sc)
        cards = overview["columns"][0]["cards"]
        self.assertEqual(len(cards), 2)
        self.assertEqual({c["kind"] for c in cards}, {"drafts"})
        self.assertEqual(set(overview["queue"]["groups"][0][1]), {c["key"] for c in cards})
        self.assertNotIn("acct-conf-card", json.dumps(overview))
        self.assertNotIn("qz-sealed-card", self.h.board_page(overview, "Draft cards"))
        mine = scoped["columns"][0]["cards"]
        self.assertEqual(len(mine), 1)
        self.assertEqual(mine[0]["title"], "gmail / acct-conf-card: 0 drafts, 1 proposal waiting")
        placeholder = next(c for c in cards if c.get("guarded"))
        self.assertEqual(mine[0]["shared_key"], placeholder["key"])
        self.assertNotIn("_cwd", json.dumps(overview))
        self.assertNotIn(str(self.anchor), json.dumps(overview))
        self.assertNotIn("_cwd", mine[0])
        self.assertFalse(any(col["cards"] for col in elsewhere["columns"]))


if __name__ == "__main__":
    unittest.main()
