"""Two board publishers over one synthetic server. No network, keys or live state."""
import contextlib
import concurrent.futures
import copy
import io
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[3]
BOX = tempfile.TemporaryDirectory(prefix="board-publish-")
T = Path(BOX.name)
ENV = patch.dict(os.environ, {
    "HOME": str(T / "user"), "REGATTA_CONFIG": str(T / "config"),
    "REGATTA_HOME": str(ROOT), "CLAUDE_REPOS_JSON": str(T / "repos.json"),
    "PLAN_CACHE_DIR": str(T / "cache"), "PLAN_HOST": "buildbox", "REGATTA_LAPTOP": "laptop",
    "PLAN_NO_GH": "1", "PLAN_NO_MEMO": "1", "PLAN_NO_HOSTS": "1", "PLAN_NO_BACKLOG": "1",
    "PLAN_NO_DEPLOY": "", "STALLS_DEADLINE": "",
    "HELM_BOARD_POLL": "1", "STALLS_PEERS": "", "ASK_NO_KEY_FILES": "1",
    "MEMO_STATE_DIR": str(T / "memo"), "MEMO_SHEEP_STATE": str(T / "memo/sheep"),
})
ENV.start()
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_board_publish.py")
(T / "user").mkdir()
(T / "config/regatta").mkdir(parents=True)
(T / "config/helm").mkdir()
(T / "config/regatta/guarded").write_text("transcripts\n")
(T / "repos.json").write_text('{"scopes": {}}')
sys.path.insert(0, str(ROOT / "modules/helm/bin"))
import board_publish as bp  # noqa: E402
import helm_render as h  # noqa: E402
BOARD_URL = h.board_url
MCP = h._mcp


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.config = T / "config/helm"
        for path in self.config.iterdir():
            path.unlink()
        self.now = 1_800_000_000
        self.page = {"kind": "overview", "as_of": self.now - 7201,
                     "publication": {"at": self.now - 7201, "role": "primary"}}
        self.latest = "live1"
        self.snapshots, self.chunk_size = {}, 60000
        self.server_lock = threading.RLock()
        self.events, self.version_n, self.lose_reply, self.move_at_claim = [], 0, False, False
        self.calls, self.capped, self.retry = [], False, 3600
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        for setting in (patch.object(bp.time, "time", return_value=self.now),
                        patch.object(h, "board_url", return_value="https://example.invalid/board"),
                        patch.object(h, "_mcp", return_value=self),
                        patch.object(h.surfaces, "host", return_value="buildbox")):
            self.stack.enter_context(setting)
        self.config.joinpath("board-publisher").write_text("fallback\n")
        self.config.joinpath("board-space").write_text("board-space\n")
        self.config.joinpath("board-url").write_text("https://example.invalid/board\n")
        self.page["publication"]["mask"] = bp.masking_policy()
        T.joinpath("state.json").write_text(json.dumps(self.page))

    def call(self, name, args):
        with self.server_lock:
            return self.server_call(name, args)

    def server_call(self, name, args):
        self.calls.append((name, copy.deepcopy(args)))
        if name == "list_versions":
            self.assertEqual(args, {"uuid": "board-space"})
            return {"versions": [{"sha": "old0"}, {"sha": self.latest, "latest": True}]}
        if name == "get_file":
            self.assertEqual(args["space"], self.config.joinpath("board-url").read_text().strip())
            self.assertEqual(args["file"], "state.json")
            version = args.get("version", self.latest)
            page = self.page if version == self.latest else self.snapshots[version]
            text = json.dumps(page)
            start = args["offset"]
            end = start + self.chunk_size
            return {"file": {"path": "state.json", "content": text[start:end]}, "version": {"id": version},
                    "next_offset": end if end < len(text) else 0}
        if name == "live_events":
            return {"events": [e for e in self.events if e["seq"] > args["after"]], "next_after": len(self.events)}
        if name == "live_push":
            return {"ok": True}
        self.assertEqual(name, "create_version")
        if self.capped:   # the server's JSON answer, as the CLI reads it: the object itself, or its text in an error
            refusal = {"error": "rate_limited", "message": "400 publishes per 24h reached for this account", "retry_after": self.retry}
            if self.capped == "text":
                raise RuntimeError("spacesheep create_version refused: " + json.dumps(refusal))
            return refusal
        self.assertEqual(args["space_id"], "board-space")
        self.assertEqual([f["path"] for f in args["files"]], ["state.json"])
        if self.move_at_claim:
            self.move_at_claim = False
            self.latest = "rival"
            self.page["publication"]["role"] = "fallback"
        if args["parent"] != self.latest:
            raise RuntimeError("conflict: another publisher won")
        self.snapshots[self.latest] = copy.deepcopy(self.page)
        self.page = json.loads(args["files"][0]["content"])
        self.version_n += 1
        self.latest = "action%d" % self.version_n
        if self.lose_reply:
            self.lose_reply = False
            raise OSError("reply lost after save")
        return {"version": {"id": self.latest}, "outcome": "saved"}

    def actions_fixture(self):
        self.action_root = T / self._testMethodName
        self.action_root.mkdir()
        self.hail_log = self.action_root / "hails.jsonl"
        stub = self.action_root / "hail.py"
        stub.write_text('import json, sys\nwith open(%r, "a") as out: out.write(json.dumps(sys.argv[1:]) + "\\n")\n'
                        'print(json.dumps(dict(verdict="delivered", road="fixture")))\n' % str(self.hail_log))
        self.stack.enter_context(patch.dict(os.environ, {"HELM_HAIL": str(stub)}))
        self.stack.enter_context(patch.object(h, "_keel", return_value=None))
        self.page["publisher_actions"] = {"version": 1, "consumed": {}}
        self.holds = []
        core = h.helmlib._common()
        self.stack.enter_context(patch.object(core, "token", return_value="t"))

        def api(method, path, *args, **kwargs):
            if path.endswith("/issues/7/labels"):
                self.holds.append(path)
            return (201, {}) if path.endswith("/labels") and "/issues/" not in path else (200, {"body": "owner"})
        self.stack.enter_context(patch.object(core, "api", side_effect=api))

    def event(self, eid, kind="hail", age=0):
        import asklib
        env = {"id": eid, "kind": kind, "key": "run:demo/" + eid, "session": "run-" + eid,
               "slug": "acme/demo", "repo": "demo", "pr": 7}
        if kind == "idea":
            env.update(key="", text="A synthetic harbour improvement")
        self.events.append({"seq": len(self.events) + 1, "name": h.ACTION_EVENT, "at": self.now - age,
                            "from": {"name": h.helmlib.display(asklib.owner())}, "data": env})

    def drain(self, publisher, fresh=False, pin=True, verified=None):
        root = self.action_root / (str(publisher) + ("-restored" if fresh else ""))
        root.mkdir(exist_ok=True)
        if pin:
            root.joinpath("overview-space.txt").write_text("board-space")   # both hosts keep the old pin after hand-back
        with patch.object(bp, "role", return_value=publisher), patch.object(h, "cache_root", return_value=root), \
                patch.object(h, "state_actions_file", return_value=root / "own/actions.jsonl"):
            return h.act_drain(root, verified=verified)

    def publish(self, publisher, files):
        root = self.action_root / publisher
        root.mkdir(exist_ok=True)
        root.joinpath("state.json").write_text(json.dumps({"kind": "overview", "as_of": self.now,
                                                        "publication": {"at": self.now, "role": publisher,
                                                                        "mask": bp.masking_policy()}}))

        def deploy(source, files, **kwargs):
            self.assertEqual(kwargs["base"], self.latest)
            self.snapshots[self.latest] = copy.deepcopy(self.page)
            self.page = json.loads(source.joinpath("state.json").read_text())
            self.version_n += 1
            self.latest = "page%d" % self.version_n
            kwargs["got"]["version"] = self.latest
            return "board-space", "https://example.invalid/board"
        with patch.object(bp, "role", return_value=publisher), patch.object(h, "cache_root", return_value=root), \
                patch.object(h, "state_actions_file", return_value=root / "own/actions.jsonl"), \
                patch.object(h, "deploy_dir", side_effect=deploy), patch("asklib.sheep_cli", return_value="fixture-cli"), \
                patch.object(h, "sheep_pins", return_value=True):
            lines = []
            h.board_deploy(root, files, "board-space", lines)
            return lines

    def sent(self):
        return [json.loads(row)[0] for row in self.hail_log.read_text().splitlines()] if self.hail_log.exists() else []

    def ideas_fixture(self):
        self.actions_fixture()
        self.drops, self.captures, self.drop_reply, self.drop_words = [], [], None, []

        def drop(text, road, start=None, timeout=None):
            folder = h.state_actions_file().parent / "drops"
            folder.mkdir(parents=True, exist_ok=True)
            self.drops.append(str(folder))
            self.drop_words.append((text, start, road))
            if self.drop_reply and self.drop_reply != "uncertain":
                return self.drop_reply
            path = folder / ("idea-%d.md" % len(self.drops))
            path.write_text(text)
            self.captures.append(path)
            if self.drop_reply == "uncertain":
                return None, h.idea_capture.DROP_UNKNOWN, False
            return {"path": str(path), "source": road, "start": start}, None, False
        self.stack.enter_context(patch.object(h.idea_capture, "_run_drop", side_effect=drop))

    def test_shared_ideas_survive_takeover_hand_back_and_separate_proof_stores(self):
        self.ideas_fixture()
        self.event("idea-one", "idea", age=86400)
        self.drain("primary")
        self.drain("fallback", pin=False)
        self.assertEqual(len(self.captures), 1)
        self.publish("fallback", h.BOARD_DEPLOYED)
        self.drain("fallback")
        self.assertEqual(len(self.captures), 1)
        self.event("idea-two", "idea")
        self.drain("fallback")
        self.publish("primary", h.BOARD_DATA)
        self.drain("primary", fresh=True)
        self.event("idea-three", "idea")
        self.drain("primary", fresh=True)
        self.assertEqual(len(self.captures), 3)
        self.assertIsNotNone(h.idea_capture.find_proof(self.action_root / "primary/own/actions.jsonl", eid="idea-one"))
        self.assertIsNone(h.idea_capture.find_proof(self.action_root / "fallback/own/actions.jsonl", eid="idea-one"))
        shared = json.dumps(self.page["publisher_actions"])
        self.assertNotIn("harbour improvement", shared)
        self.assertNotIn(str(self.action_root), shared)

    def test_an_uncertain_idea_drop_is_not_retried_by_a_new_publisher(self):
        self.ideas_fixture()
        self.event("idea-unsure", "idea")
        self.drop_reply = "uncertain"
        self.drain("primary")
        self.assertEqual(self.page["publisher_actions"]["consumed"]["idea-unsure"]["state"], "uncertain")
        self.publish("fallback", h.BOARD_DATA)
        result = self.drain("fallback")
        self.publish("primary", h.BOARD_DEPLOYED)
        self.drain("primary", fresh=True)
        self.assertEqual(len(self.drops), 1)
        self.assertEqual(len(self.captures), 1)
        self.assertEqual(result["receipts"]["idea-unsure"]["detail"], h.idea_capture.DROP_UNKNOWN)

    def test_a_signed_idea_keeps_its_capture_proof_and_is_not_captured_again_from_the_room(self):
        self.ideas_fixture()
        self.event("idea-post", "idea")
        root = self.action_root / "primary"
        root.mkdir()
        env = h.idea_capture.post_envelope(self.events[0]["data"], "t", "http://127.0.0.1:8484", self.now)
        with patch.object(h, "state_actions_file", return_value=root / "own/actions.jsonl"):
            h.append_local_action(env, root, strict=True)
        with patch.object(h.idea_capture, "unattended_marker", return_value=None):
            self.drain("primary", verified=h.idea_capture.verified_args([env]))
        proof = h.idea_capture.find_proof(root / "own/actions.jsonl", eid="idea-post")
        self.assertTrue(proof["token_verified"])
        self.assertEqual(proof["source"], "board")
        self.publish("fallback", h.BOARD_DEPLOYED)
        self.drain("fallback")
        self.assertEqual(len(self.captures), 1)
        self.assertIsNone(h.idea_capture.find_proof(self.action_root / "fallback/own/actions.jsonl", eid="idea-post"))

    def test_a_lost_idea_claim_reply_stays_uncertain_and_never_drops(self):
        self.ideas_fixture()
        self.event("idea-lost", "idea")
        self.lose_reply = True
        self.drain("primary")
        self.publish("fallback", h.BOARD_DATA)
        result = self.drain("fallback")
        self.drain("fallback")
        self.assertEqual(self.drops, [])
        self.assertEqual(result["receipts"]["idea-lost"]["detail"], h.idea_capture.DROP_UNKNOWN)
        self.assertNotIn("idea-lost", h.read_board_state(self.action_root / "fallback")["drained"])

    def test_known_unfiled_idea_retries_are_bounded_across_publishers(self):
        self.ideas_fixture()
        self.event("idea-retry", "idea")
        self.drop_reply = (None, "temporarily unavailable", True)
        result = self.drain("primary")
        self.assertEqual(result["receipts"]["idea-retry"]["state"], "retry")
        self.assertEqual(self.page["publisher_actions"]["consumed"]["idea-retry"]["tries"], 1)
        self.publish("fallback", h.BOARD_DATA)
        result = self.drain("fallback")
        self.assertEqual(result["receipts"]["idea-retry"]["state"], "refused")
        self.publish("primary", h.BOARD_DEPLOYED)
        self.drain("primary", fresh=True)
        self.assertEqual(len(self.drops), 2)
        self.assertEqual(self.captures, [])

    def lost_retry_finish(self):
        self.ideas_fixture()
        self.event("idea-retry", "idea")
        self.drop_reply = (None, "temporarily unavailable", True)
        server = self.server_call

        def fail_finish(name, args):
            if name == "create_version" and json.loads(args["files"][0]["content"])["publisher_actions"]["consumed"]["idea-retry"]["state"] == "retry":
                raise OSError("not saved")
            return server(name, args)
        with patch.object(self, "server_call", side_effect=fail_finish):
            self.drain("primary")
        self.assertEqual(self.page["publisher_actions"]["consumed"]["idea-retry"]["state"], "claimed")
        log = self.action_root / "primary/own/actions.jsonl"
        proof = h.idea_capture.find_proof(log, eid="idea-retry", status="pending")
        self.assertIsNotNone(proof)
        self.assertEqual((proof["state"], proof["tries"], len(self.drops)), ("retry", 1, 1))
        return log, proof

    def test_a_lost_unfiled_finish_retries_on_the_next_drain_with_the_original_count(self):
        self.lost_retry_finish()
        with patch.object(bp, "write_action_state", side_effect=OSError("still offline")):
            self.drain("primary")
        self.assertEqual(len(self.drops), 1)   # a retry still needs its new shared claim confirmed
        result = self.drain("primary")
        self.assertEqual(result["receipts"]["idea-retry"]["state"], "refused")
        self.assertEqual(len(self.drops), 2)
        self.publish("fallback", h.BOARD_DATA)
        self.drain("fallback")
        self.assertEqual(len(self.drops), 2)

    def test_publication_recovers_a_lost_unfiled_finish_before_takeover(self):
        self.lost_retry_finish()
        self.publish("primary", h.BOARD_DATA)
        row = self.page["publisher_actions"]["consumed"]["idea-retry"]
        self.assertEqual((row["state"], row["tries"]), ("retry", 1))
        self.page["publication"]["at"] = self.now - 7201
        self.publish("fallback", h.BOARD_DEPLOYED)
        result = self.drain("fallback")
        self.assertEqual(result["receipts"]["idea-retry"]["state"], "refused")
        self.publish("primary", h.BOARD_DATA)
        self.drain("primary", fresh=True)
        self.assertEqual((len(self.drops), len(self.captures)), (2, 0))

    def test_a_standby_claimant_can_recover_its_unfiled_finish_for_the_new_publisher(self):
        self.lost_retry_finish()
        self.publish("fallback", h.BOARD_DATA)
        self.drain("fallback")   # it has no proof of the primary's unfiled result
        self.assertEqual(len(self.drops), 1)
        self.drain("primary")   # releases its claim but cannot do the fallback's retry
        self.assertEqual(len(self.drops), 1)
        self.assertEqual(self.page["publisher_actions"]["consumed"]["idea-retry"]["state"], "retry")
        self.drain("fallback")
        self.assertEqual(len(self.drops), 2)

    def test_an_unfiled_proof_cannot_release_a_different_shared_claim(self):
        self.lost_retry_finish()
        self.page["publisher_actions"]["consumed"]["idea-retry"]["claim"] = "0" * 32
        self.drain("primary")
        self.publish("primary", h.BOARD_DATA)
        self.assertEqual(self.page["publisher_actions"]["consumed"]["idea-retry"]["state"], "claimed")
        self.page["publication"]["at"] = self.now - 7201
        self.publish("fallback", h.BOARD_DEPLOYED)
        self.drain("fallback")
        self.assertEqual(len(self.drops), 1)

    def test_a_signed_retry_keeps_its_capture_proof_after_a_lost_shared_finish(self):
        log, verified = self.signed_idea()
        self.drop_reply = (None, "temporarily unavailable", True)
        with patch.object(bp, "finish_action", side_effect=OSError("not saved")):
            self.drain("primary", verified=verified)
        proof = h.idea_capture.find_proof(log, eid="idea-post", status="pending")
        self.assertTrue(proof["token_verified"])
        self.assertEqual(proof["publisher_claim"], self.page["publisher_actions"]["consumed"]["idea-post"]["claim"])
        changed = dict(proof, publisher_claim="0" * 32)
        self.assertFalse(h.idea_capture.verify_proof(changed, log))
        changed.pop("publisher_claim")
        self.assertFalse(h.idea_capture.verify_proof(changed, log))
        self.drop_reply = None
        self.drain("primary")   # this later pass has no POST binding of its own
        self.assertTrue(h.idea_capture.find_proof(log, eid="idea-post")["token_verified"])
        self.assertEqual((len(self.drops), len(self.captures)), (2, 1))

    def test_a_repeated_signed_post_with_a_failed_claim_keeps_its_bound_retry_proof(self):
        log, verified = self.signed_idea()
        self.drop_reply = (None, "temporarily unavailable", True)
        with patch.object(bp, "finish_action", side_effect=OSError("not saved")):
            self.drain("primary", verified=verified)
        proof_path = h.idea_capture.proofs_path(log)
        before = proof_path.read_bytes()
        claimed = copy.deepcopy(self.page["publisher_actions"]["consumed"]["idea-post"])
        with patch.object(bp, "write_action_state", side_effect=OSError("claim not saved")):
            self.drain("primary", verified=verified)   # Send again, with its POST binding, calls keep_unclaimed
        self.assertEqual(proof_path.read_bytes(), before)
        self.assertEqual(self.page["publisher_actions"]["consumed"]["idea-post"], claimed)
        with patch.object(h, "state_actions_file", return_value=log):
            self.assertTrue(bp.recover_idea_retry("idea-post", copy.deepcopy(claimed)))
        self.assertEqual(len(self.drops), 1)
        result = self.drain("primary")
        self.assertEqual(result["receipts"]["idea-post"]["state"], "refused")
        self.assertEqual(result["receipts"]["idea-post"]["tries"], 2)
        self.assertEqual((len(self.drops), len(self.captures)), (2, 0))

    def test_an_uncertain_drop_with_a_lost_shared_finish_is_not_retried(self):
        self.ideas_fixture()
        self.event("idea-uncertain-finish", "idea")
        self.drop_reply = "uncertain"
        with patch.object(bp, "finish_action", side_effect=OSError("not saved")):
            self.drain("primary")
        self.drain("primary")
        self.publish("primary", h.BOARD_DATA)
        self.page["publication"]["at"] = self.now - 7201
        self.publish("fallback", h.BOARD_DEPLOYED)
        self.drain("fallback")
        self.assertEqual((len(self.drops), len(self.captures)), (1, 1))
        self.assertEqual(self.page["publisher_actions"]["consumed"]["idea-uncertain-finish"]["state"], "uncertain")

    def edited_retry(self):
        log, verified = self.signed_idea(text="Original wording", start="tomorrow")
        self.drop_reply = (None, "temporarily unavailable", True)
        with patch.object(bp, "finish_action", side_effect=OSError("not saved")):
            self.drain("primary", verified=verified)
        original = h.idea_capture.find_proof(log, eid="idea-post", status="pending")
        claimed = copy.deepcopy(self.page["publisher_actions"]["consumed"]["idea-post"])
        corrected = h.idea_capture.post_envelope(
            {"id": "idea-post", "kind": "idea", "text": "Corrected wording", "start": "now"},
            "t", "http://127.0.0.1:8484", self.now + 1,
        )
        with patch.object(h, "state_actions_file", return_value=log):
            h.append_local_action(corrected, log.parent.parent, strict=True)
        with patch.object(bp, "write_action_state", side_effect=OSError("claim not saved")):
            self.drain("primary", verified=h.idea_capture.verified_args([corrected]))
        self.assertEqual(self.page["publisher_actions"]["consumed"]["idea-post"], claimed)
        self.assertEqual(len(self.drops), 1)
        pending = h.idea_capture.find_proof(log, eid="idea-post", status="pending")
        self.assertEqual({k: v for k, v in pending.items() if k not in ("mac", "superseding")},
                         {k: v for k, v in original.items() if k != "mac"})
        with patch.object(h, "state_actions_file", return_value=log):
            self.assertTrue(bp.recover_idea_retry("idea-post", copy.deepcopy(claimed)))
        self.assertTrue(h.idea_capture.matches_proof(corrected, pending))
        self.assertNotIn("Corrected wording", json.dumps(self.page))
        return log, corrected, pending

    def test_an_edited_signed_retry_survives_a_failed_replacement_claim(self):
        log, corrected, pending = self.edited_retry()
        self.drop_reply = None
        result = self.drain("primary")   # no fresh POST binding on the later pass
        self.assertEqual(self.drop_words[-1], ("Corrected wording", "now", "board"))
        self.assertEqual((len(self.drops), len(self.captures)), (2, 1))
        filed = h.idea_capture.find_proof(log, eid="idea-post")
        self.assertTrue(filed["token_verified"])
        self.assertEqual((filed["text_sha256"], filed["start"], filed["tries"]),
                         (corrected["capture_proof"]["text_sha256"], "now", 2))
        self.assertNotIn("superseding", filed)   # the confirmed new attempt replaces both pending bindings
        self.assertEqual(result["drained"], 1)
        self.drain("primary")
        self.publish("fallback", h.BOARD_DATA)
        self.drain("fallback")
        self.assertEqual(len(self.drops), 2)

    def test_an_edited_signed_retry_keeps_the_original_failure_bound(self):
        log, corrected, pending = self.edited_retry()
        with patch.object(bp, "write_action_state", side_effect=OSError("still offline")):
            self.drain("primary")   # no binding: this pass must preserve the saved correction
        self.assertEqual(len(self.drops), 1)
        result = self.drain("primary")
        self.assertEqual(self.drop_words[-1], ("Corrected wording", "now", "board"))
        receipt = result["receipts"]["idea-post"]
        self.assertEqual((receipt["state"], receipt["tries"]), ("refused", 2))
        self.assertIn("drop failed after retry", receipt["why"])
        self.drain("primary")
        self.publish("fallback", h.BOARD_DATA)
        self.drain("fallback")
        self.assertEqual((len(self.drops), len(self.captures)), (2, 0))

    def test_further_signed_edits_replace_only_the_pending_correction(self):
        log, corrected, pending = self.edited_retry()
        latest = h.idea_capture.post_envelope(
            dict(corrected, text="Final wording", start=None), "t", "http://127.0.0.1:8484", self.now + 2,
        )
        with patch.object(h, "state_actions_file", return_value=log):
            h.append_local_action(latest, log.parent.parent, strict=True)
        with patch.object(bp, "write_action_state", side_effect=OSError("claim not saved")):
            self.drain("primary", verified=h.idea_capture.verified_args([latest]))
        saved = h.idea_capture.find_proof(log, eid="idea-post", status="pending")
        self.assertEqual((saved["publisher_claim"], saved["tries"]), (pending["publisher_claim"], 1))
        self.assertTrue(h.idea_capture.matches_proof(latest, saved))
        self.assertFalse(h.idea_capture.matches_proof(corrected, saved))
        self.drop_reply = None
        self.drain("primary")
        self.assertEqual(self.drop_words[-1], ("Final wording", None, "board"))
        self.assertEqual(h.idea_capture.find_proof(log, eid="idea-post")["tries"], 2)

    def test_a_pending_correction_is_bound_to_the_verified_post(self):
        log, corrected, pending = self.edited_retry()
        changed = copy.deepcopy(pending)
        changed["superseding"]["start"] = "tomorrow"
        self.assertFalse(h.idea_capture.verify_proof(changed, log))
        changed = dict(pending)
        changed.pop("superseding")
        self.assertFalse(h.idea_capture.verify_proof(changed, log))
        proof_path = h.idea_capture.proofs_path(log)
        before = proof_path.read_bytes()
        unverified = h.idea_capture.post_envelope(
            dict(corrected, text="Unverified words"), "t", "http://127.0.0.1:8484", self.now + 2,
        )
        with patch.object(h, "state_actions_file", return_value=log):
            h.append_local_action(unverified, log.parent.parent, strict=True)
        with patch.object(bp, "write_action_state", side_effect=OSError("claim not saved")):
            self.drain("primary", verified=h.idea_capture.verified_args([corrected]))
        self.assertEqual(proof_path.read_bytes(), before)
        self.drop_reply = None
        self.drain("primary")
        self.assertEqual(self.drop_words[-1], ("Corrected wording", "now", "board"))

    def test_publication_carries_ideas_captured_before_shared_claims_covered_them(self):
        self.ideas_fixture()
        self.event("idea-legacy", "idea", age=86400)
        with patch.object(bp, "action", return_value=contextlib.nullcontext(None)):
            self.drain("primary")
        proof = h.idea_capture.find_proof(self.action_root / "primary/own/actions.jsonl", eid="idea-legacy")
        self.assertIsNotNone(proof)
        self.assertNotIn("publisher_claim", proof)   # old proofs retain their original signed schema
        self.assertNotIn("idea-legacy", self.page["publisher_actions"]["consumed"])
        self.publish("primary", h.BOARD_DEPLOYED)
        self.page["publication"]["at"] = self.now - 7201
        self.publish("fallback", h.BOARD_DATA)
        self.drain("fallback")
        self.assertEqual(len(self.drops), 1)

    def test_legacy_uncertain_captures_keep_their_warning_across_takeover(self):
        self.ideas_fixture()
        self.event("idea-legacy-unsure", "idea")
        self.drop_reply = "uncertain"
        with patch.object(bp, "action", return_value=contextlib.nullcontext(None)):
            self.drain("primary")
        self.publish("primary", h.BOARD_DEPLOYED)
        self.page["publication"]["at"] = self.now - 7201
        self.publish("fallback", h.BOARD_DATA)
        result = self.drain("fallback")
        self.assertEqual(len(self.drops), 1)
        self.assertEqual(result["receipts"]["idea-legacy-unsure"]["detail"], h.idea_capture.DROP_UNKNOWN)

    def test_concurrent_idea_drains_have_separate_host_stores_and_capture_once(self):
        self.ideas_fixture()
        self.event("idea-concurrent", "idea")
        self.page["publication"]["role"] = "fallback"
        thread = threading.local()
        barrier = threading.Barrier(2)

        def drain(publisher):
            thread.publisher, thread.root = publisher, self.action_root / publisher
            thread.root.mkdir()
            thread.root.joinpath("overview-space.txt").write_text("board-space")
            barrier.wait(timeout=10)
            return h.act_drain(thread.root)
        with patch.object(bp, "role", side_effect=lambda: thread.publisher), \
                patch.object(h, "cache_root", side_effect=lambda: thread.root), \
                patch.object(h, "state_actions_file", side_effect=lambda: thread.root / "own/actions.jsonl"):
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                results = [pool.submit(drain, p) for p in ("primary", "fallback")]
                for result in results:
                    result.result(timeout=15)
        self.assertEqual(len(self.captures), 1)
        self.assertEqual(self.captures[0].parent, self.action_root / "fallback/own/drops")

    def test_takeover_during_an_idea_drop_preserves_its_known_unfiled_retry(self):
        self.ideas_fixture()
        self.event("idea-moving", "idea")
        entered, release = threading.Event(), threading.Event()
        drop = h.idea_capture._run_drop.side_effect

        def first_waits(*args, **kwargs):
            if not entered.is_set():
                self.drops.append("primary retry")
                entered.set()
                self.assertTrue(release.wait(timeout=10))
                return None, "temporarily unavailable", True
            return drop(*args, **kwargs)
        with patch.object(h.idea_capture, "_run_drop", side_effect=first_waits), \
                concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            primary = pool.submit(self.drain, "primary")
            try:
                self.assertTrue(entered.wait(timeout=10))
                self.publish("fallback", h.BOARD_DEPLOYED)
                waiting = self.drain("fallback")
                self.assertEqual(waiting["receipts"]["idea-moving"]["detail"], h.idea_capture.DROP_UNKNOWN)
            finally:
                release.set()
            primary.result(timeout=15)
        final = self.drain("fallback")
        self.assertEqual(final["receipts"]["idea-moving"]["state"], "kept")
        self.assertEqual(len(self.captures), 1)
        self.assertEqual(len(self.drops), 2)

    def test_shared_hails_have_one_consumer_through_takeover_hand_back_and_a_lost_local_cache(self):
        self.actions_fixture()
        self.event("one")
        self.drain("primary")
        self.drain("fallback")
        self.assertEqual(self.sent(), ["run-one"])
        self.publish("fallback", h.BOARD_DEPLOYED)
        self.event("two")
        self.drain("primary")
        self.drain("fallback")
        self.drain("fallback")
        self.assertEqual(self.sent(), ["run-one", "run-two"])
        self.publish("primary", h.BOARD_DATA)
        self.event("three")
        self.drain("fallback")
        result = self.drain("primary", fresh=True)
        self.assertEqual(self.sent(), ["run-one", "run-two", "run-three"])
        self.assertEqual(set(self.page["publisher_actions"]["consumed"]), {"one", "two", "three"})
        self.assertEqual(result["receipts"]["one"]["state"], "delivered")

    def test_shared_holds_are_not_reapplied_after_the_owner_releases_them_elsewhere(self):
        self.actions_fixture()
        self.event("brake", "hold")
        self.drain("primary")
        self.publish("fallback", h.BOARD_DATA)
        self.drain("fallback")
        self.publish("primary", h.BOARD_DEPLOYED)
        self.drain("primary", fresh=True)
        self.assertEqual(len(self.holds), 1)

    def test_a_publisher_change_between_read_and_claim_does_not_send(self):
        self.actions_fixture()
        self.event("race")
        self.move_at_claim = True
        self.drain("primary")
        self.assertEqual(self.sent(), [])
        self.drain("fallback")
        self.assertEqual(self.sent(), ["run-race"])

    def test_a_lost_claim_reply_never_replays_the_potentially_consumed_action(self):
        self.actions_fixture()
        self.event("unsure")
        self.lose_reply = True
        self.drain("primary")
        self.assertEqual(self.sent(), [])
        self.publish("fallback", h.BOARD_DATA)
        result = self.drain("fallback")
        self.assertEqual(self.sent(), [])
        self.assertNotIn("unsure", result["receipts"])   # it may still run on the other host: no answer yet
        self.page["publisher_actions"]["consumed"]["unsure"]["at"] -= bp.CLAIM_WAIT
        result = self.drain("fallback")
        self.assertEqual(self.sent(), [])
        self.assertEqual(result["receipts"]["unsure"]["state"], "unclear")
        self.assertIn("unsure", h.read_board_state(self.action_root / "fallback")["drained"])

    def test_a_hold_whose_claim_reply_was_lost_never_reads_as_held(self):
        self.actions_fixture()
        self.event("brake", "hold")
        self.lose_reply = True
        self.drain("primary")
        self.page["publisher_actions"]["consumed"]["brake"]["at"] -= bp.CLAIM_WAIT
        result = self.drain("primary")
        self.assertEqual(self.holds, [])
        self.assertEqual(result["receipts"]["brake"]["state"], "unclear")
        board = (ROOT / "modules/helm/bin/board.js").read_text()
        self.assertIn("v.kind === 'hold' ? 'Hold'", board.split("if (st === 'unclear')")[1].splitlines()[0])

    def test_a_standby_gives_no_answer_to_an_action_still_running_on_the_publisher(self):
        self.actions_fixture()
        for eid, kind, runs, state in (("one", "hail", "_drain_hail", "delivered"), ("two", "hold", "_drain_hold", "held")):
            self.event(eid, kind)
            real, seen = getattr(h, runs), []

            def running(*args, _real=real, _seen=seen, **kwargs):
                if not _seen:
                    _seen.append(self.drain("fallback"))
                return _real(*args, **kwargs)
            with patch.object(h, runs, side_effect=running):
                self.drain("primary")
            self.assertNotIn(eid, seen[0]["receipts"])
            self.assertEqual(self.drain("fallback")["receipts"][eid]["state"], state)

    def test_the_next_publication_carries_an_outcome_whose_own_write_was_lost(self):
        self.actions_fixture()
        self.event("one")
        with patch.object(bp, "finish_action", side_effect=bp.Standby("the shared board moved")):
            self.drain("primary")
        self.assertEqual(self.page["publisher_actions"]["consumed"]["one"]["state"], "claimed")
        self.publish("primary", h.BOARD_DATA)
        self.assertEqual(self.page["publisher_actions"]["consumed"]["one"]["state"], "delivered")
        self.page["publication"]["at"] = self.now - 7201
        self.publish("fallback", h.BOARD_DEPLOYED)
        self.assertEqual(self.drain("fallback")["receipts"]["one"]["state"], "delivered")
        self.assertEqual(self.sent(), ["run-one"])

    def signed_idea(self, eid="idea-post", **words):
        self.ideas_fixture()
        self.event(eid, "idea")
        self.events[-1]["data"].update(words)
        root = self.action_root / "primary"
        root.mkdir()
        env = h.idea_capture.post_envelope(self.events.pop()["data"], "t", "http://127.0.0.1:8484", self.now)
        with patch.object(h, "state_actions_file", return_value=root / "own/actions.jsonl"):
            h.append_local_action(env, root, strict=True)
        self.stack.enter_context(patch.object(h.idea_capture, "unattended_marker", return_value=None))
        return root / "own/actions.jsonl", h.idea_capture.verified_args([env])

    def test_a_signed_idea_whose_claim_fails_keeps_its_proof_and_files_on_the_next_drain(self):
        log, verified = self.signed_idea()
        for down in (patch.object(self, "call", side_effect=OSError("offline")), patch.object(h, "_mcp", return_value=None)):
            with down:
                receipt = self.drain("primary", verified=verified)["receipts"]["idea-post"]
            self.assertEqual(receipt["state"], "not drained")
            self.assertIn("not filed yet", receipt["why"])
        self.assertEqual(self.drops, [])
        self.drop_reply = (None, "temporarily unavailable", True)   # the kept proof spent no try
        self.assertEqual(self.drain("primary")["receipts"]["idea-post"]["state"], "retry")
        self.drop_reply = None
        self.drain("primary")
        self.assertEqual(len(self.captures), 1)
        proof = h.idea_capture.find_proof(log, eid="idea-post")
        self.assertTrue(proof["token_verified"])
        self.assertEqual(proof["source"], "board")

    def test_an_idea_not_due_yet_writes_nothing_to_the_shared_page(self):
        self.signed_idea()   # its POST's drain never came: a later drain waits before it files the line unverified
        for _ in range(2):
            self.assertNotIn("idea-post", self.drain("primary")["receipts"])
        self.assertFalse(any(name == "create_version" for name, _ in self.calls))
        with patch.object(bp.time, "time", return_value=self.now + 961):
            self.drain("primary")
        self.assertEqual(len(self.captures), 1)

    def test_a_retry_from_the_other_publisher_is_not_said_to_be_captured(self):
        self.ideas_fixture()
        self.event("idea-retry", "idea")
        self.drop_reply = (None, "temporarily unavailable", True)
        self.drain("primary")
        self.assertEqual(self.drain("fallback")["receipts"]["idea-retry"]["detail"], "not filed yet")

    def test_a_host_that_only_reads_the_room_keeps_the_local_road(self):
        self.config.joinpath("board-url").unlink()
        self.config.joinpath("board-publisher").unlink()
        self.assertIsNone(bp.shared_space())
        log, verified = self.signed_idea()
        with patch.object(bp, "role", return_value=None), patch.object(h, "cache_root", return_value=log.parents[1]), \
                patch.object(h, "state_actions_file", return_value=log):
            self.assertEqual(h.board_space(), "board-space")
            result = h.act_drain(log.parents[1], verified=verified)
            self.assertIn("open-save", h.public_receipts(self.receipt_rows()))
        self.assertEqual(result["receipts"]["idea-post"]["state"], "kept")
        self.assertTrue(h.idea_capture.find_proof(log, eid="idea-post")["token_verified"])

    def test_the_shared_room_goes_before_a_hosts_own_older_pin(self):
        import board_room
        folder = T / self._testMethodName
        folder.mkdir()
        folder.joinpath("overview-space.txt").write_text("old-space")
        self.assertEqual(h.board_space(folder), "board-space")
        self.assertEqual(board_room.binding(folder), ("board-space", True))
        space = self.config.joinpath("board-space").read_text()
        self.config.joinpath("board-space").write_text("no name\n")   # torn: the older pin is not the board's room
        self.assertEqual(board_room.binding(folder), (None, False))
        self.config.joinpath("board-space").write_text(space)
        self.config.joinpath("board-publisher").write_text("off")
        self.config.joinpath("board-url").unlink()
        self.assertEqual(h.board_space(folder), "old-space")
        self.assertEqual(board_room.binding(folder), ("old-space", True))

    def test_mixed_or_unread_claim_replies_do_not_authorize_an_action(self):
        self.actions_fixture()
        call = self.call
        for index, reply in enumerate(({}, {"ok": False}, {"error": "conflict"},
                                       {"version": {"id": "v"}, "outcome": "rebased"},
                                       {"version": {"id": "v"}, "merged": {}},
                                       {"version": {"id": True}})):
            with self.subTest(reply=reply):
                def uncertain(name, args):
                    result = call(name, args)
                    return reply if name == "create_version" else result
                self.event("unclear%d" % index)
                with patch.object(self, "call", side_effect=uncertain):
                    self.drain("primary")
                self.assertEqual(self.sent(), [])

    def test_legacy_primary_history_is_seeded_before_the_backup_can_drain(self):
        self.ideas_fixture()
        self.page.pop("publisher_actions")
        self.publish("fallback", h.BOARD_DEPLOYED)
        self.event("queued")
        self.drain("fallback")
        self.assertEqual(self.sent(), [])
        root = self.action_root / "primary"
        root.mkdir(exist_ok=True)
        with patch.object(h, "state_actions_file", return_value=root / "own/actions.jsonl"):
            h.write_board_state({"drained": {"past": self.now - 8 * 86400}, "later": [], "receipts": {}}, root)
        self.publish("primary", h.BOARD_DATA)
        self.assertIn("past", self.page["publisher_actions"]["consumed"])
        self.event("past", "idea")
        result = self.drain("primary", fresh=True)
        self.assertEqual(self.sent(), ["run-queued"])
        self.assertEqual(self.drops, [])
        self.assertEqual(result["receipts"]["past"]["detail"], h.idea_capture.DROP_UNKNOWN)

    def test_unread_history_holds_both_actions_and_publication(self):
        self.actions_fixture()
        self.page["publisher_actions"] = {"version": 1, "consumed": None}
        self.event("closed")
        self.drain("primary")
        self.assertEqual(self.sent(), [])
        with self.assertRaises(bp.Unread):
            self.publish("primary", h.BOARD_DEPLOYED)

    def test_a_damaged_local_press_record_never_stops_a_page_that_has_its_history(self):
        self.actions_fixture()
        self.event("one")
        self.drain("primary")
        history = copy.deepcopy(self.page["publisher_actions"])
        for damage in ('{"drained": {', json.dumps({"drained": {"bad id": 1}, "later": [], "receipts": {}})):
            (self.action_root / "primary/board-state.json").write_text(damage)
            for files in (h.BOARD_DATA, h.BOARD_DEPLOYED):
                lines = self.publish("primary", files)
                self.assertEqual(self.page["publisher_actions"], history)
                self.assertEqual(len([l for l in lines if "damaged" in l]), 1, lines)

    def test_a_damaged_local_press_record_holds_a_page_with_no_history_yet(self):
        self.actions_fixture()
        self.page.pop("publisher_actions")
        (self.action_root / "primary").mkdir()
        (self.action_root / "primary/board-state.json").write_text('{"drained": {')
        live = self.latest
        with self.assertRaisesRegex(bp.Unread, "damaged and the page has no history yet"):
            self.publish("primary", h.BOARD_DEPLOYED)
        self.assertEqual(self.latest, live)

    def cap_fixture(self):
        self.actions_fixture()
        self.stack.enter_context(patch.dict(os.environ, {"MEMO_SHEEP_STATE": str(self.action_root / "sheep")}))
        core = h.helmlib._common()
        self.stack.enter_context(patch.object(core, "sheep_dir", return_value=self.action_root / "sheep"))
        self.capped = True

    def test_a_press_at_the_publish_cap_waits_says_so_once_and_runs_when_it_lifts(self):
        self.cap_fixture()
        self.event("one")
        self.event("brake", "hold")
        first = self.drain("primary")
        self.assertEqual((self.sent(), self.holds), ([], []))
        for eid in ("one", "brake"):
            receipt = first["receipts"][eid]
            self.assertEqual(receipt["state"], "not drained")
            self.assertIn("24-hour publish cap", receipt["why"])
            self.assertIn("local board", receipt["why"])
            self.assertNotIn(eid, h.read_board_state(self.action_root / "primary")["drained"])
        pushes = [a["edits"][0]["html"] for n, a in self.calls if n == "live_push"]
        self.assertEqual(len(pushes), 1)
        self.assertIn("publish cap", pushes[0])
        self.assertEqual(len([n for n, _ in self.calls if n == "create_version"]), 1)   # the refusal is kept: not asked twice
        self.drain("primary")
        self.assertEqual(len([n for n, _ in self.calls if n == "live_push"]), 1)
        self.assertEqual(len([n for n, _ in self.calls if n == "create_version"]), 1)
        self.capped = False
        with patch.object(bp.time, "time", return_value=self.now + 3601):
            result = self.drain("primary")
            self.drain("primary")
        self.assertEqual(self.sent(), ["run-one"])
        self.assertEqual(len(self.holds), 1)
        self.assertEqual(result["receipts"]["one"]["state"], "delivered")
        self.assertEqual(result["receipts"]["brake"]["state"], "held")

    def test_both_shapes_of_the_cap_refusal_keep_the_servers_own_retry(self):
        self.cap_fixture()
        self.retry = 7200
        for n, shape in enumerate((True, "text")):
            self.capped = shape
            (self.action_root / "sheep/deploys.jsonl").unlink(missing_ok=True)
            self.event("press-%d" % n)
            result = self.drain("primary")
            self.assertEqual(bp.cap_until(), self.now + 7200)
            self.assertIn("publish cap is reached until", result["receipts"]["press-%d" % n]["why"])
        self.assertIsNone(bp.note_cap("rate_limited: slow down, one call a second (retry in 5s)"))   # a pace is no cap

    def test_two_notes_to_one_skipper_held_at_the_cap_are_both_sent(self):
        self.cap_fixture()
        for eid, text in (("note-1", "stop: use option B"), ("note-2", "and rebase first")):
            self.event(eid)
            self.events[-1]["data"].update(key="skipper:acme", session="run-acme", text=text)
        first = self.drain("primary")
        self.assertNotIn("press", h.public_receipts(first["receipts"])["note-1"])   # the digest stays on this host
        root = self.action_root / "primary"
        with patch.object(h, "state_actions_file", return_value=root / "own/actions.jsonl"):   # another note, pressed locally
            h.append_local_action(dict(self.events[0]["data"], id="local", text="how is it going?", road="board (signed)"), root, strict=True)
        self.drain("primary")
        self.capped = False
        with patch.object(bp.time, "time", return_value=self.now + 3601):
            result = self.drain("primary")
        self.assertEqual(len(self.sent()), 3)
        self.assertEqual({result["receipts"][e]["state"] for e in ("note-1", "note-2")}, {"delivered"})

    def test_a_hold_the_cap_outlasts_is_never_promised_to_run(self):
        self.cap_fixture()
        self.retry = 10800
        self.event("brake", "hold", age=60)
        self.event("one")
        result = self.drain("primary")
        self.assertIn("it will not run from here", result["receipts"]["brake"]["why"])
        self.assertIn("it runs once the cap lifts", result["receipts"]["one"]["why"])
        for receipt in result["receipts"].values():
            self.assertEqual(h.scrub(receipt["why"]), receipt["why"])   # kept whole, so no later pass reads it as changed

    def test_a_cap_refusal_on_the_data_road_pauses_the_next_pass(self):
        self.cap_fixture()
        source = self.action_root / "page"
        source.mkdir()
        source.joinpath("state.json").write_text("{}")
        for shape in (True, "text"):
            self.capped = shape
            log = self.action_root / "sheep/deploys.jsonl"
            log.unlink(missing_ok=True)
            with self.assertRaises(RuntimeError):
                h.deploy_data(source, ("state.json",), "board-space", by="helm-board", parent=self.latest)
            self.assertEqual(bp.cap_until(), self.now + 3600)
            with patch.object(h, "cache_root", return_value=self.action_root):
                self.assertIn("refused a publish", h.budget_hold())

    def test_a_backup_stood_down_only_reads_the_room_and_never_deploys_over_it(self):
        self.actions_fixture()
        for name in ("board-publisher", "board-url"):
            self.config.joinpath(name).unlink()
        self.event("one", "hold")
        self.drain(None)   # its takeover left the shared page's pin
        self.assertEqual(self.holds, [])
        root = self.action_root / "None"
        self.assertFalse(bp.own_pin(root))
        with patch.object(h, "cache_root", return_value=root), patch.object(h, "_overview", return_value=["local"]) as render:
            self.assertIn("only reads the shared board", h.overview(deploy=True)[-1])
        render.assert_called_once_with(deploy=False)
        root.joinpath("overview-space.txt").write_text("a-page-of-its-own")
        self.assertTrue(bp.own_pin(root))

    def test_one_laptop_alone_is_the_shared_boards_primary(self):
        core = h.helmlib._common()
        self.config.joinpath("board-publisher").unlink()
        with patch.object(h.surfaces, "host", return_value="travelbook"), patch.object(core, "LAPTOP", "travelbook"), \
                patch.object(core, "primary_laptop", return_value="laptop"):
            self.assertIsNone(bp.role())
            self.config.joinpath("board-publisher").write_text("fallback\n")
            self.assertEqual(bp.role(), "fallback")
            self.config.joinpath("board-space").unlink()
            self.assertEqual(bp.role(), "primary")   # with no shared page each laptop renders its own, as before

    def test_a_publishing_backup_names_the_scheduled_main_check_it_does_not_read(self):
        import main_check
        root = T / self._testMethodName
        root.mkdir()
        sources = {"ops_json": None, "poll_cards": [], "memo_cards": [], "lookout_cards": [],
                   "stall_cards": ([], {}), "run_cards": [], "waiting_cards": [], "road_cards": [],
                   "answer_wait_cards": [], "trim_cards": [], "doc_watch_cards": [], "todo_cards": [],
                   "draft_cards": [], "held_cards": [], "pr_cards": ([], 0), "done_cards": [],
                   "intake_cards": [], "read_later": [], "read_receipts": [], "skippers_view": [],
                   "reports_kept": [], "day_reports": {}, "ops_row": None, "week_line": None,
                   "paused_note": None, "talk_note": None, "timeline": [], "_doc_ships_safe": [],
                   "fired_rungs": {}, "landed_save": None, "local_main_red_cards": []}
        notice = "Main's scheduled check is not read on this host."
        states = []
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.dict(os.environ, {"ASK_CACHE_DIR": str(root / "asks")}))
            stack.enter_context(patch.object(h, "cache_root", return_value=root))
            stack.enter_context(patch.object(h.helmlib, "list_plans", return_value=[]))
            core = h.helmlib._common()
            stack.enter_context(patch.object(core, "LAPTOP", "laptop"))
            stack.enter_context(patch.object(core, "primary_laptop", return_value="laptop"))
            for name, value in sources.items():
                stack.enter_context(patch.object(h, name, return_value=value))
            self.assertFalse(main_check.cache_path().exists())
            for host, role in (("buildbox", "fallback"), ("laptop", "primary"), ("buildbox", "fallback")):
                with self.subTest(host=host), patch.object(h.surfaces, "host", return_value=host):
                    self.assertEqual(bp.role(), role)
                    self.assertTrue(bp.candidate())
                    state = h.overview_state()
                    states.append(state)
                    self.assertEqual(state["header"].get("main_check_note"), notice if role == "fallback" else None)
                    self.assertEqual(state["header"]["needs_owner"], 0)
                    self.assertFalse(any(col["cards"] for col in state["columns"]))
        # The line must reach a state-only publication even when no card or count changed.
        self.assertNotEqual(h.board_sig(states[0]), h.board_sig(states[1]))
        self.assertEqual(h.board_sig(states[0]), h.board_sig(states[2]))
        self.assertEqual(self.calls, [])   # rendering never reads GitHub or the shared page
        script = r"""
const assert = require('node:assert/strict'), fs = require('node:fs'), vm = require('node:vm');
const source = fs.readFileSync(process.argv[1], 'utf8');
const patched = source.replace('  var kdc =', '  B.notes = notes; return; var kdc =');
assert.notEqual(patched, source);
const input = JSON.parse(fs.readFileSync(0, 'utf8')), states = input.states;
for (const state of states.concat([{ header: {} }])) {
  const window = {}, document = { getElementById(id) {
    return id === 'snapshot' ? { textContent: JSON.stringify(state) } : null;
  } };
  vm.runInNewContext(patched, { window, document, URLSearchParams, location: { search: '' },
    localStorage: { getItem() { return null; } } });
  const notes = window.HELM.notes();
  assert.equal(notes.includes('scheduled check is not read on this host.'), !!state.header.main_check_note);
  assert.equal((notes.match(/<li /g) || []).length, state.header.main_check_note ? 1 : 0);
}
const plain = input.plain.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
for (const state of states) {
  const nodes = { snapshot: { textContent: JSON.stringify(state) } };
  const document = { documentElement: { dataset: {} }, addEventListener() {}, querySelectorAll() { return []; },
    getElementById(id) { return nodes[id] || (nodes[id] = {}); } };
  vm.runInNewContext(plain, { document, localStorage: { getItem() { return null; } }, setInterval() {} });
  assert.equal(nodes.head.textContent.includes('scheduled check is not read on this host.'), !!state.header.main_check_note);
}
"""
        result = subprocess.run(["node", "-e", script, str(h.HERE / "board.js")],
                                input=json.dumps({"states": states, "plain": h.page(states[0], "Board")}),
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_a_reader_given_the_url_files_its_own_boards_ideas(self):
        self.ideas_fixture()
        self.config.joinpath("board-publisher").unlink()
        state = {"drained": {}, "receipts": {}}
        with bp.action({"id": "own", "kind": "idea"}, state, self, "board-space", signed=True) as grant:
            self.assertIsNone(grant)
        with bp.action({"id": "room", "kind": "idea"}, state, self, "board-space") as grant:
            self.assertIs(grant, False)
        self.assertNotIn("create_version", [name for name, _ in self.calls])

    def test_a_masking_difference_slows_the_page_watch_to_the_polls_pace(self):
        root, waits = T / self._testMethodName, []
        root.mkdir()
        note = root / "saves"
        note.write_text("a")

        def wait(seconds):
            waits.append(seconds)
            note.write_text("a" * (len(waits) + 1))
            return len(waits) > 4
        stop = SimpleNamespace(is_set=lambda: len(waits) > 4, wait=wait)
        with patch.object(h, "page_saves_file", return_value=note), patch.object(h, "poll_peer_page_saves", return_value=False), \
                patch.object(h, "PEER_PAGE_SAVES_EVERY", 0), patch("threading.Thread"), \
                patch.object(h, "read_receipts", return_value={"one": {"key": "skipper:acme"}}), \
                patch.object(bp, "masking_policy", return_value="v1:" + "0" * 64):
            h._page_watch(root, self.now + 9, stop)
        self.assertEqual(waits, [1] + [h.POLICY_HOLD_WAIT] * 4)

    def test_a_press_the_cap_held_is_not_run_beside_its_repeat_on_the_local_board(self):
        self.cap_fixture()
        self.event("one")
        self.event("brake", "hold")
        self.drain("primary")
        root = self.action_root / "primary"
        with patch.object(h, "state_actions_file", return_value=root / "own/actions.jsonl"):
            for e in list(self.events):
                h.append_local_action(dict(e["data"], id="again-" + e["data"]["id"], road="board (signed)"), root, strict=True)
        self.drain("primary")
        self.assertEqual((len(self.sent()), len(self.holds)), (1, 1))   # the local road needs no publish
        self.capped = False
        with patch.object(bp.time, "time", return_value=self.now + 3601):
            result = self.drain("primary")
        self.assertEqual((len(self.sent()), len(self.holds)), (1, 1))
        for eid in ("one", "brake"):
            self.assertEqual(result["receipts"][eid]["why"], h.PRESSED_AGAIN)
            self.assertEqual(self.page["publisher_actions"]["consumed"][eid]["state"], "refused")

    def test_takeover_and_hand_back_follow_the_published_clock(self):
        self.assertTrue(bp.candidate())
        self.assertEqual(bp.base_for_publish("board-space"), "live1")
        self.page["publication"] = {"at": self.now, "role": "fallback", "mask": bp.masking_policy()}
        self.assertTrue(bp.may_publish(bp.published(), "fallback"))
        self.page["publication"] = {"at": self.now, "role": "primary"}
        with self.assertRaises(bp.Standby):
            bp.base_for_publish("board-space")
        with patch.object(h.surfaces, "host", return_value="laptop"):
            self.assertEqual(bp.role(), "primary")
            self.assertEqual(bp.base_for_publish("board-space"), "live1")

    def test_non_publishers_and_malformed_settings_cannot_take_over(self):
        self.config.joinpath("board-publisher").unlink()
        self.assertFalse(bp.candidate())
        for value in ("", "yes", "Fallback"):
            self.config.joinpath("board-publisher").write_text(value)
            with self.assertRaises(bp.Unread):
                bp.candidate()
        self.config.joinpath("board-publisher").write_text("fallback")
        for value in ("0", "-1", "nan", "inf", "oops"):
            self.config.joinpath("board-takeover-minutes").write_text(value)
            with self.assertRaises(bp.Unread):
                bp.base_for_publish("board-space")
        self.config.joinpath("board-takeover-minutes").write_text("180")
        with self.assertRaises(bp.Standby):
            bp.base_for_publish("board-space")

    def test_an_unread_or_absent_shared_pin_creates_no_page(self):
        self.config.joinpath("board-space").unlink()
        with patch.object(h, "_overview", return_value=["rendered"]) as render:
            self.assertIn("fallback needs helm/board-space", h.overview(deploy=True)[-1])
            render.assert_called_once_with(deploy=False)
        self.config.joinpath("board-space").symlink_to(T / "absent")
        with self.assertRaises(bp.Unread):
            bp.shared_space()

    def test_losing_the_pin_or_role_before_publication_writes_nothing(self):
        self.config.joinpath("board-space").unlink()
        with patch.object(h, "deploy_dir") as deploy:
            with self.assertRaises(bp.Unread):
                h.board_deploy(T, h.BOARD_DEPLOYED, "board-space")
            deploy.assert_not_called()
        self.config.joinpath("board-space").write_text("board-space")
        self.config.joinpath("board-publisher").write_text("off")
        with patch.object(h, "deploy_dir") as deploy:
            with self.assertRaises(bp.Unread):
                h.board_deploy(T, h.BOARD_DEPLOYED, "board-space")
            deploy.assert_not_called()

    def test_standby_clears_whole_files_left_by_an_interrupted_deploy(self):
        folder = T / self._testMethodName
        whole = folder / h.BOARD_WHOLE_DIR
        whole.joinpath("deploy").mkdir(parents=True)
        for path in (whole / "state.json", whole / "deploy/state.json"):
            path.write_text("interrupted guarded content")
        self.page["publication"] = {"at": self.now, "role": "primary"}
        with patch.object(h, "cache_root", return_value=folder), \
                patch.object(h, "_overview", return_value=["local render"]) as render:
            self.assertIn("stands by", h.overview(deploy=True)[-1])
            render.assert_called_once_with(deploy=False)
        self.assertFalse(whole.joinpath("state.json").exists())
        self.assertFalse(whole.joinpath("deploy/state.json").exists())

    def test_standby_deploy_open_renders_and_serves_an_empty_or_stale_local_cache(self):
        cli = h._load_source("helm_standby_test", ROOT / "modules/helm/libexec/helm")
        self.page["publication"]["at"] = self.now
        before = copy.deepcopy(self.page)
        self.config.joinpath("board-guarded").write_text("whole")
        state = {"kind": "overview", "as_of": self.now, "timeline": [],
                 "header": {"owner": "Sam", "needs_owner": 2}, "columns": [{"name": "Sam", "cards": [
                     {"key": "open-card", "title": "Fresh local board card", "repo": "demo"},
                     {"key": "private-card", "title": "Private local details", "repo": "transcripts", "fenced": True},
                 ]}]}
        for cached in (False, True):
            with self.subTest(cached=cached), contextlib.ExitStack() as stack:
                folder = T / self._testMethodName / ("stale" if cached else "empty")
                folder.mkdir(parents=True)
                index = folder / "overview/index.html"
                if cached:
                    index.parent.mkdir()
                    index.write_text("old local content")
                folder.joinpath(".server.json").write_text(json.dumps({
                    "pid": os.getpid(), "port": 43210, "code": "fixture-code", "script": str(h.__file__),
                }))
                for setting in (patch.object(h, "cache_root", return_value=folder),
                                patch.object(h, "overview_state", side_effect=lambda: copy.deepcopy(state)),
                                patch.object(h, "hosts_start", return_value=None),
                                patch.object(h, "engine_state", return_value={}),
                                patch.object(h, "backlog_last", return_value={"items": []}),
                                patch.object(h, "backlog_fresh", return_value=None),
                                patch.object(h, "_keel", return_value=SimpleNamespace(foundation_head=lambda: "<style></style>")),
                                patch.object(h, "_code_stamp", return_value="fixture-code"),
                                patch.object(h, "_start_act_listen")):
                    stack.enter_context(setting)
                render = stack.enter_context(patch.object(h, "_overview", wraps=h._overview))
                publish = stack.enter_context(patch.object(h, "board_pass"))
                deploy = stack.enter_context(patch.object(h, "deploy_dir"))
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    cli.cmd_board(SimpleNamespace(published=False, scope=None, deploy=True, open=True, json=False))
                render.assert_called_once_with(deploy=False)
                publish.assert_not_called()
                deploy.assert_not_called()
                self.assertIn(str(index), output.getvalue())
                self.assertIn("stands by", output.getvalue())
                self.assertIn("http://localhost:43210/overview/index.html", output.getvalue())
                self.assertTrue(index.is_file())
                local = json.loads(index.with_name("state.json").read_text())
                self.assertEqual(local["as_of"], self.now)
                self.assertEqual(local["columns"][0]["cards"][1]["title"], "guarded — open it")
                handler, _, _ = h._serve_handler(folder, 43210, token="tk")
                request = handler.__new__(handler)
                request.path, request.wfile = "/overview/index.html", io.BytesIO()
                status = []
                request.send_response = lambda code, *args: status.append(code)
                request.send_header = lambda *args: None
                request.end_headers = lambda: None
                request.do_GET()
                self.assertEqual(status, [200])
                body = request.wfile.getvalue().decode()
                self.assertIn("Fresh local board card", body)
                self.assertNotIn("old local content", body)
                self.assertNotIn("Private local details", body)
                self.assertNotIn('"transcripts"', body)
        self.assertEqual(self.page, before)
        self.assertFalse(any(name == "create_version" for name, _ in self.calls))

    def test_a_primary_publication_during_the_backup_read_holds_the_backup(self):
        def moved():
            self.latest = "live2"
            return {"configured": True, "at": self.now - 7201, "role": "primary", "mask": bp.masking_policy()}
        with patch.object(bp, "published", side_effect=moved):
            with self.assertRaises(bp.Standby):
                bp.base_for_publish("board-space")

    def test_a_conflict_between_two_publishers_never_replaces_the_winner(self):
        with patch.object(h, "deploy_dir", side_effect=h.BaseRefused("another publisher won")) as deploy, \
                patch("asklib.sheep_cli", return_value="synthetic-cli"), patch.object(h, "sheep_pins", return_value=True):
            with self.assertRaises(h.BaseRefused):
                h.board_deploy(T, h.BOARD_DEPLOYED, "board-space")
            self.assertEqual(deploy.call_count, 1)
            self.assertEqual(deploy.call_args.kwargs["base"], "live1")
            self.assertFalse(deploy.call_args.kwargs["replace"])
        self.page["publication"] = {"at": self.now, "role": "primary"}
        with patch.object(h, "deploy_dir") as deploy:
            with self.assertRaises(bp.Standby):
                h.board_deploy(T, h.BOARD_DATA, "board-space")
            deploy.assert_not_called()

    def test_simultaneous_primary_and_backup_keep_one_page_and_the_primary_wins(self):
        both = threading.Barrier(2)
        primary_done = threading.Event()
        thread = threading.local()
        writes = []

        def deploy(*args, **kwargs):
            writes.append((thread.role, kwargs["space"], kwargs["base"], kwargs["replace"]))
            both.wait(timeout=10)
            if thread.role == "fallback":
                self.assertTrue(primary_done.wait(timeout=10))
            if kwargs["base"] != self.latest:
                raise h.BaseRefused("the live version changed")
            self.latest = "live2"
            self.page["publication"] = {"at": self.now, "role": thread.role}
            kwargs["got"]["version"] = self.latest
            primary_done.set()
            return "board-space", "https://example.invalid/board"

        def publish(publisher):
            thread.role = publisher
            source = T / ("source-" + publisher)
            source.mkdir(exist_ok=True)
            source.joinpath("state.json").write_text(json.dumps(self.page))
            try:
                return h.board_deploy(source, h.BOARD_DEPLOYED, "board-space")
            except h.BaseRefused:
                return "conflict"

        with patch.object(h, "deploy_dir", side_effect=deploy), patch.object(bp, "role", side_effect=lambda: thread.role), \
                patch.object(h, "cache_root", side_effect=lambda: T / thread.role), \
                patch("asklib.sheep_cli", return_value="synthetic-cli"), patch.object(h, "sheep_pins", return_value=True):
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                primary, backup = (pool.submit(publish, r) for r in ("primary", "fallback"))
                self.assertEqual(primary.result(timeout=15)[0], "board-space")
                self.assertEqual(backup.result(timeout=15), "conflict")
        self.assertEqual(sorted(writes), [("fallback", "board-space", "live1", False),
                                         ("primary", "board-space", "live1", False)])
        self.assertEqual(self.page["publication"], {"at": self.now, "role": "primary"})
        with self.assertRaises(bp.Standby):
            bp.base_for_publish("board-space")

    def test_the_data_road_also_uses_the_live_base(self):
        def sent(*args, **kwargs):
            kwargs["got"]["version"] = "live2"
            return "board-space", "https://example.invalid/board"
        h.board_version_keep("board-space", {"version": "old0"})
        with patch.object(h, "deploy_dir", side_effect=sent) as deploy, \
                patch("asklib.sheep_cli", return_value="synthetic-cli"), patch.object(h, "sheep_pins", return_value=True):
            h.board_deploy(T, h.BOARD_DATA, "board-space")
            self.assertEqual(deploy.call_args.kwargs["base"], "live1")
            self.assertEqual(h.board_version("board-space"), "live2")

    def test_old_or_unread_cli_support_never_writes_a_shared_board(self):
        for supports in (False, None):
            with patch.object(h, "deploy_dir") as deploy, patch("asklib.sheep_cli", return_value="synthetic-cli"), \
                    patch.object(h, "board_cli_seen", return_value=supports):
                with self.assertRaises(bp.Unread):
                    h.board_deploy(T, h.BOARD_DEPLOYED, "board-space")
                deploy.assert_not_called()

    def test_the_backup_never_widens_guarded_rows_and_restores_the_local_policy(self):
        self.config.joinpath("board-guarded").write_text("whole")
        self.assertFalse(h.helmlib.board_strips())
        def render(*args):
            self.assertTrue(h.helmlib.board_guarded("transcripts"))
            raise OSError("render interrupted")
        with patch.object(h, "_overview", side_effect=render), self.assertRaisesRegex(OSError, "render interrupted"):
            h.overview(deploy=True)   # the render's own error fails the command: it is no publisher's hold
        self.assertFalse(h.helmlib.board_strips())
        with bp.narrowed("primary"):
            self.assertFalse(h.helmlib.board_strips())

    @contextlib.contextmanager
    def host_policy(self, publisher, names):
        folder = T / self._testMethodName / publisher
        cfg = folder / "config"
        for name in ("regatta", "helm"):
            cfg.joinpath(name).mkdir(parents=True, exist_ok=True)
        cfg.joinpath("regatta/guarded").write_text("\n".join(names))
        for key in ("board-space", "board-url", "board-publisher"):
            cfg.joinpath("helm", key).write_text(self.config.joinpath(key).read_text())
        cfg.joinpath("helm/board-guarded").write_text("strip")
        asks = folder / "asks"
        asks.mkdir(exist_ok=True)
        asks.joinpath("asks.json").write_text(json.dumps({"asks": [{
            "repo": "demo", "branch": "claude/laptop/private-course", "rel": "docs/private-course.md", "item": "D1",
            "title": "Private project choice", "section": {"item": "Private section words"}, "t": self.now,
        }]}))
        core = h.helmlib._common()
        with patch.dict(os.environ, {"REGATTA_CONFIG": str(cfg), "PLAN_CACHE_DIR": str(folder / "cache"),
                                     "ASK_CACHE_DIR": str(asks)}), patch.object(core, "CONFIG", cfg), \
                patch.object(h.surfaces, "host", return_value="laptop" if publisher == "primary" else "buildbox"), \
                patch.object(h.helmlib, "repo_tops", return_value={"demo": [folder / "projects/demo"]}):
            gate = h.helmlib._load_gate(h.helmlib.peer("sheep_gate.py"))
            self.assertIsNotNone(gate)
            with patch.object(h.helmlib, "_sheep_gate", gate), patch.object(h.helmlib, "GUARDED", gate.PRIVATE_REPOS):
                self.assertTrue(h.helmlib.board_strips())
                self.assertFalse(h.helmlib.guard_unread(fresh=True))
                yield

    def test_takeover_with_different_readable_guard_lists_preserves_the_primary_payload(self):
        payloads = []

        def state():
            cards = h.strip_guarded(h.poll_cards())
            return {"kind": "overview", "as_of": self.now, "timeline": [],
                    "header": {"owner": "Sam", "needs_owner": len(cards)},
                    "columns": [{"name": "Sam", "cards": cards}]}

        def deploy(source, files, **kwargs):
            self.assertEqual(kwargs["base"], self.latest)
            payload = {name: source.joinpath(name).read_text() for name in files}
            payloads.append(payload)
            self.snapshots[self.latest] = copy.deepcopy(self.page)
            self.page = json.loads(payload["state.json"])
            self.latest = "masked%d" % len(payloads)
            kwargs["got"]["version"] = self.latest
            return "board-space", "https://example.invalid/board"

        with contextlib.ExitStack() as stack:
            for setting in (patch.object(h, "overview_state", side_effect=state),
                            patch.object(h, "hosts_start", return_value=None),
                            patch.object(h, "engine_state", return_value={}),
                            patch.object(h, "backlog_last", return_value={"items": []}),
                            patch.object(h, "backlog_fresh", return_value=None),
                            patch.object(h, "budget_hold", return_value=None),
                            patch.object(h, "board_page", side_effect=lambda st, *args, **kw: json.dumps(st)),
                            patch.object(h, "ask_links", return_value=(None, None)),
                            patch.object(h, "ask_frame", return_value=None),
                            patch.object(h, "ask_page_from", return_value=None),
                            patch.object(h, "ask_here", return_value=None),
                            patch.object(h.helmlib, "branch_ended", return_value=None),
                            patch.object(h, "deploy_dir", side_effect=deploy),
                            patch("asklib.sheep_cli", return_value="fixture-cli"),
                            patch.object(h, "sheep_pins", return_value=True)):
                stack.enter_context(setting)
            with self.host_policy("primary", ["transcripts", "demo"]):
                self.assertTrue(h.helmlib.guarded("demo"))
                h.overview(deploy=True)
            self.assertEqual(len(payloads), 1)
            card = self.page["columns"][0]["cards"][0]
            self.assertTrue(card["guarded"])
            self.assertEqual(card["title"], "guarded — open it")
            self.page["publication"]["at"] = self.now - 7201
            before = copy.deepcopy(self.page)
            with self.host_policy("fallback", ["transcripts"]):
                self.assertFalse(h.helmlib.guarded("demo"))
                out = h.overview(deploy=True)
                with self.assertRaises(bp.PolicyHold):   # nothing leaves the host; its own page keeps its own strip
                    h.public_receipts({"private": {"key": "demo@branch:docs/private-course.md#D1"}}, outgoing=True)
                self.assertIn("plain", h.public_receipts({"plain": {"key": "skipper:acme"}}))
            self.assertEqual(len(payloads), 1, "an unverified fallback must publish nothing")
            self.assertEqual(self.page, before)
            self.assertIn("masking policy", " ".join(out))
            with self.host_policy("fallback", ["transcripts", "demo"]):
                h.overview(deploy=True)
            self.assertEqual(len(payloads), 2, "matching masking policy still permits takeover")
            self.assertEqual(self.page["publication"]["role"], "fallback")
        for payload in payloads:
            for text in payload.values():
                for private in ("Private project choice", "Private section words", "private-course", '"demo"'):
                    self.assertNotIn(private, text)

    def test_missing_or_unread_primary_masking_policy_holds_takeover(self):
        for mask in (None, "", [], "v2:" + "a" * 64, "v1:" + "a" * 64):
            self.page["publication"]["mask"] = mask
            with patch.object(h, "_overview", return_value=["rendered"]) as render:
                self.assertIn("masking policy", " ".join(h.overview(deploy=True)))
                render.assert_called_once_with(deploy=False)   # the local page alone
            for files in (h.BOARD_DEPLOYED, h.BOARD_DATA):
                with patch.object(h, "deploy_dir") as deploy:
                    with self.assertRaises(bp.Unread):
                        h.board_deploy(T, files, "board-space")
                    deploy.assert_not_called()
        self.page["publication"]["mask"] = bp.masking_policy()
        with patch.object(h.helmlib, "guard_unread", return_value=True), \
                patch.object(h, "_overview", return_value=["rendered"]) as render:
            self.assertIn("masking policy", " ".join(h.overview(deploy=True)))
            render.assert_called_once_with(deploy=False)
        self.page.pop("publication")   # a legacy clock establishes no masking policy either
        with patch.object(h, "_overview", return_value=["rendered"]) as render:
            self.assertIn("masking policy", " ".join(h.overview(deploy=True)))
            render.assert_called_once_with(deploy=False)

    def test_the_masking_proof_holds_what_masks_and_nothing_else(self):
        core = h.helmlib._common()
        scope = {"confidential": True, "repos": ["quay/one", "quay/*"], "accounts": ["a"]}

        def proof(sc, repos=("quay/one", "open/two"), tops=None):
            reg = {"repos": {k: {} for k in repos}, "scopes": {"qz-sealed": sc}}
            with patch.object(core, "read_registry", return_value=(reg, False)), \
                    patch.object(h.helmlib, "repo_tops", return_value=tops or {}):
                return bp.masking_policy()
        first = proof(scope)
        self.assertEqual(first, proof(dict(scope, accounts=["a", "b"], fence="logins")))
        self.assertEqual(first, proof(scope, repos=("quay/one", "open/two", "open/three")))
        self.assertEqual(first, proof(scope, tops={"aa": [T / "projects/transcripts/aa"]}))
        self.assertNotEqual(first, proof(dict(scope, repos=["quay/one"])))
        self.assertNotEqual(first, proof(scope, repos=("quay/one", "transcripts/aa")))   # guarded by a part of its key

    def test_the_fallback_carries_on_over_its_own_by_hand_deploy_alone(self):
        folder = T / self._testMethodName
        folder.mkdir()
        self.page["publication"].update(at=self.now - 60, role="manual")
        with patch.object(h, "cache_root", return_value=folder), \
                patch.object(h, "_overview", return_value=["rendered"]) as render:
            self.assertIn("stands by", h.overview(deploy=True)[-1])   # made on another host
            with self.assertRaises(bp.Standby):
                bp.base_for_publish("board-space")
            h.board_version_keep("board-space", {"version": "live1"})
            render.reset_mock()
            self.assertEqual(h.overview(deploy=True), ["rendered"])
            render.assert_called_once_with(True, False)
            self.assertEqual(bp.base_for_publish("board-space"), "live1")

    def test_a_poll_replaces_a_by_hand_stamp_on_an_unshared_board(self):
        for key in ("board-space", "board-url", "board-publisher"):
            self.config.joinpath(key).unlink()
        folder = T / self._testMethodName
        folder.mkdir()
        state = {"kind": "overview", "as_of": self.now, "header": {}, "columns": [], "timeline": []}

        def run():
            if (folder / "overview-deployed.sha").exists():
                os.utime(folder / "overview-deployed.sha", (self.now, self.now))
            return " ".join(h.board_pass(state, {}, {"items": []}, folder, [], lambda: None, lambda: None))
        with patch.object(h, "cache_root", return_value=folder), patch.object(h.surfaces, "host", return_value="laptop"), \
                patch.object(h, "budget_hold", return_value=None), patch.object(h, "board_page", return_value="shell"), \
                patch.object(h, "board_data_alone", return_value=False), \
                patch.object(h, "board_deploy", return_value=("own-space", "https://example.invalid/board")) as deploy:
            with patch.dict(os.environ, {"HELM_BOARD_POLL": ""}):
                run()
            self.assertEqual(state["publication"]["role"], "manual")
            run()
            self.assertEqual((deploy.call_count, state["publication"]["role"]), (2, "primary"))
            self.assertIn("unchanged", run())
            with patch.dict(os.environ, {"HELM_BOARD_POLL": ""}):
                self.assertIn("unchanged", run())   # by hand over an unchanged board: nothing goes

    def test_a_masking_policy_change_during_render_or_before_the_live_base_holds_both_deploy_roads(self):
        original = self.page["publication"]["mask"]
        for files in (h.BOARD_DEPLOYED, h.BOARD_DATA):
            self.page["publication"]["mask"] = original
            with bp.narrowed("fallback"):
                self.page["publication"]["mask"] = "v1:" + "a" * 64
                with patch.object(h, "deploy_dir") as deploy:
                    with self.assertRaises(bp.Unread):
                        h.board_deploy(T, files, "board-space")
                    deploy.assert_not_called()
            self.page["publication"]["mask"] = original
            source = copy.deepcopy(self.page)
            source["publication"]["mask"] = "v1:" + "b" * 64
            T.joinpath("state.json").write_text(json.dumps(source))
            with patch("asklib.sheep_cli", return_value="fixture-cli"), patch.object(h, "sheep_pins", return_value=True), \
                    patch.object(h, "deploy_dir") as deploy:
                with self.assertRaises(bp.Unread):
                    h.board_deploy(T, files, "board-space")
                deploy.assert_not_called()

    def receipt_rows(self):
        return {"guarded-save": {"id": "guarded-save", "kind": "answer", "state": "applied",
                                  "key": "transcripts@claude/laptop/demo:docs/course.md#D1", "text": "private pick C"},
                "open-save": {"id": "open-save", "kind": "answer", "state": "applied",
                              "key": "demo@claude/laptop/demo:docs/course.md#D1", "text": "public pick A"}}

    def pushed_receipts(self):
        return [args["edits"][0]["html"] for name, args in self.calls if name == "live_push"]

    def test_the_fallback_drain_strips_receipts_even_with_a_local_whole_key(self):
        self.actions_fixture()
        self.config.joinpath("board-guarded").write_text("whole")
        self.page["publication"].update(role="fallback", guarded="strip")
        self.event("filtered")
        with patch.object(h, "page_rungs", side_effect=self.receipt_rows):
            self.drain("fallback")
        pushed = self.pushed_receipts()
        self.assertEqual(len(pushed), 1)
        self.assertNotIn("transcripts", pushed[0])
        self.assertNotIn("private pick", pushed[0])
        self.assertIn("open-save", pushed[0])
        self.assertFalse(h.helmlib.board_strips())   # the outgoing filter does not mutate local policy
        self.assertNotIn("guarded-save", h.public_receipts(self.receipt_rows(), strip=False))

    def test_a_room_only_host_holds_shared_receipt_pushes_without_a_publication_url(self):
        self.actions_fixture()
        for name in ("board-publisher", "board-url"):
            self.config.joinpath(name).unlink()
        self.config.joinpath("board-guarded").write_text("whole")
        self.page["publication"].update(role="fallback", guarded="strip")
        self.event("room-only")
        with patch.object(h, "page_rungs", side_effect=self.receipt_rows), \
                patch.object(h, "read_receipts", side_effect=lambda *a: self.receipt_rows()):
            self.drain(None)
            with patch.object(bp, "role", return_value=None):
                self.assertIsNone(h.push_page_rungs(self.action_root / "None", "board-space", self))
                with patch.object(h, "read_receipts", return_value={}):
                    self.assertIsNone(h.push_page_rungs(self.action_root / "None", "board-space", self))
        self.assertEqual(self.pushed_receipts(), [])
        with patch.object(bp, "role", return_value=None), \
                patch.object(h, "read_receipts", side_effect=lambda *a: self.receipt_rows()):
            self.assertIn("guarded-save", h.public_receipts(self.receipt_rows()))   # its independent local view
            self.assertTrue(h.push_page_rungs(self.action_root, "own-space", self))
        self.assertIn("private pick", self.pushed_receipts()[0])   # only its own room received these words
        self.assertEqual([args["uuid"] for name, args in self.calls if name == "live_push"], ["own-space"])

    def test_a_room_reader_with_a_url_verifies_the_shared_mask_on_both_receipt_roads(self):
        self.actions_fixture()
        self.config.joinpath("board-publisher").unlink()
        self.config.joinpath("board-guarded").write_text("whole")
        self.page["publication"].update(role="fallback", guarded="strip")
        self.event("room-with-url")
        root = self.action_root / "None"
        root.mkdir()
        with patch.object(h, "state_actions_file", return_value=root / "own/actions.jsonl"):
            h.append_local_action(dict(self.events[0]["data"], id="local", road="board (signed)"), root, strict=True)
        with patch.object(h, "page_rungs", side_effect=self.receipt_rows), \
                patch.object(h, "read_receipts", side_effect=lambda *a: self.receipt_rows()):
            self.drain(None)
            with patch.object(bp, "role", return_value=None):
                self.assertTrue(h.push_page_rungs(self.action_root, "board-space", self))
                self.page["publication"]["mask"] = "v1:" + "0" * 64
                self.assertIsNone(h.push_page_rungs(self.action_root, "board-space", self))
        self.assertEqual(len(self.pushed_receipts()), 2)
        for pushed in self.pushed_receipts():
            self.assertIn("open-save", pushed)
            self.assertNotIn("transcripts", pushed)
            self.assertNotIn("private pick", pushed)

    def test_a_fallback_page_watcher_stays_narrow_after_primary_hand_back(self):
        self.actions_fixture()
        self.config.joinpath("board-guarded").write_text("whole")
        self.page["publication"].update(role="fallback", guarded="strip")
        note = self.action_root / "page-saves.jsonl"
        note.write_text("")
        test = self

        class Stop:
            n = 0
            def is_set(self):
                return self.n >= 3
            def wait(self, seconds):
                self.n += 1
                note.write_text("x" * self.n)
                if self.n == 2:
                    test.page["publication"].update(role="primary", guarded="strip")
        with patch.object(bp, "role", return_value="fallback"), patch.object(h, "page_saves_file", return_value=note), \
                patch.object(h, "read_receipts", side_effect=lambda *a: self.receipt_rows()), \
                patch("threading.Thread"):
            h._page_watch(self.action_root, self.now + 30, Stop())
        pushed = self.pushed_receipts()
        self.assertEqual(len(pushed), 2)   # one cached MCP client and listener, across hand-back
        for payload in pushed:
            self.assertNotIn("transcripts", payload)
            self.assertNotIn("private pick", payload)
            self.assertIn("open-save", payload)

    def test_primary_receipt_streams_follow_the_published_policy_and_fail_closed(self):
        self.config.joinpath("board-guarded").write_text("whole")
        with patch.object(bp, "role", return_value="primary"):
            for publisher, policy in (("fallback", "strip"), ("primary", "strip"), ("primary", None)):
                self.page["publication"] = {"at": self.now, "role": publisher, "guarded": policy, "mask": bp.masking_policy()}
                self.assertNotIn("guarded-save", h.public_receipts(self.receipt_rows()))
            self.page["publication"].update(role="primary", guarded="whole")
            self.assertIn("guarded-save", h.public_receipts(self.receipt_rows()))
            with patch.object(self, "call", side_effect=OSError("unread")):
                self.assertEqual(set(h.public_receipts(self.receipt_rows())), {"open-save"})   # stripped, never emptied
                self.assertEqual(set(h.public_receipts(self.receipt_rows(), strip=True)), {"open-save"})
            with patch.object(bp, "published", side_effect=bp.Unread("down")), \
                    patch.object(h, "read_receipts", side_effect=lambda *a: self.receipt_rows()):
                self.assertFalse(h.push_page_rungs(T, "board-space", self))   # a failed push, tried again; no empty block
            self.assertEqual(self.pushed_receipts(), [])
            self.config.joinpath("board-guarded").write_text("strip")
            with patch.object(bp, "published", side_effect=bp.Unread("down")) as read:
                self.assertEqual(set(h.public_receipts(self.receipt_rows(), outgoing=True)), {"open-save"})
                self.assertFalse(read.called)   # a stripped primary needs no word from the page

    def test_private_dashboard_reads_use_the_real_authenticated_mcp_transport(self):
        keel = h._load_source("keel_board_read_test", ROOT / "modules/keel/bin/keel")
        url = "https://spacesheep.dev/@example/config-board"
        self.config.joinpath("board-url").write_text(url)
        calls, denied = [], [False]

        class Reply(io.BytesIO):
            headers = {"Content-Type": "application/json", "Mcp-Session-Id": "fixture"}

        def transport(request, timeout):
            self.assertEqual(request.full_url, "https://mcp.spacesheep.dev/mcp")
            self.assertEqual(request.get_header("Authorization"), "Bearer t")
            message = json.loads(request.data)
            if denied[0]:
                raise urllib.error.HTTPError(request.full_url, 401, "not signed in", {}, None)
            result = {}
            if message["method"] == "tools/call":
                self.assertEqual(message["params"]["name"], "get_file")
                args = message["params"]["arguments"]
                self.assertEqual(args, {"space": url, "file": "state.json", "offset": 0})
                calls.append(args)
                result = {"content": [{"type": "text", "text": json.dumps({
                    "file": {"path": "state.json", "content": json.dumps(self.page)},
                    "version": {"id": "private1"}, "next_offset": 0})}]}
            return Reply(json.dumps({"jsonrpc": "2.0", "id": message.get("id"), "result": result}).encode())

        with patch.object(h, "_mcp", side_effect=MCP), patch.object(h, "_keel", return_value=keel), \
                patch("asklib.sheep_key", return_value="t"), patch.dict(os.environ, {"MEMO_SHEEP_MCP": ""}), \
                patch.object(keel, "SHEEP_MCP", "https://mcp.spacesheep.dev/mcp"), \
                patch.object(urllib.request, "urlopen", side_effect=transport):
            for age in (0, 180 * 60, 8 * 86400):
                self.page["publication"].update(at=self.now - age, role="primary")
                self.assertEqual(bp.published()["at"], self.now - age)
            self.page["publication"]["role"] = "manual"
            self.assertEqual(bp.published()["role"], "manual")
            denied[0] = True
            with self.assertRaises(bp.Unread):
                bp.published()
        self.assertEqual(len(calls), 4)

    def test_chunked_private_reads_stay_on_one_version_when_the_page_moves(self):
        self.chunk_size = 13
        before = copy.deepcopy(self.page)
        call = self.call
        moved = []

        def read(name, args):
            result = call(name, args)
            if name == "get_file" and not moved:
                moved.append(True)
                self.snapshots[self.latest] = copy.deepcopy(self.page)
                self.latest = "rival2"
                self.page["publication"]["at"] = self.now
            return result
        with patch.object(self, "call", side_effect=read):
            self.assertEqual(bp.published()["at"], before["publication"]["at"])
        reads = [args for name, args in self.calls if name == "get_file"]
        self.assertGreater(len(reads), 1)
        self.assertTrue(all(args["version"] == "live1" for args in reads[1:]))

    def test_private_file_chunks_can_split_a_unicode_character(self):
        text = json.dumps(dict(self.page, note="rocket"))
        before, after = text.split("rocket")
        chunks = iter((before + "\ud83d", "\ude80" + after))
        def part(name, args):
            return {"file": {"path": "state.json", "content": next(chunks)}, "version": {"id": "live1"},
                    "next_offset": 1 if args["offset"] == 0 else 0}
        with patch.object(self, "call", side_effect=part):
            self.assertEqual(bp.published(_state=True)["note"], "\U0001f680")

    def test_private_file_reads_refuse_incomplete_or_mixed_answers(self):
        for version, offset, content in (("wrong", 0, "{}"), ("live1", True, "{}"),
                                         ("live1", -1, "{}"), ("live1", 1, "")):
            with self.subTest(version=version, offset=offset):
                result = {"file": {"path": "state.json", "content": content}, "version": {"id": version}, "next_offset": offset}
                with patch.object(self, "call", return_value=result), self.assertRaises(bp.Unread):
                    bp.published(_version="live1")

    def test_unread_server_and_bad_stamps_fail_closed(self):
        for state in ({}, [], {"kind": "plan"}, {"kind": "overview", "publication": []},
                      *({"kind": "overview", "publication": {"at": x, "role": "primary"}}
                        for x in (None, True, "1", 10 ** 400, float("nan"), float("inf"), self.now + 301))):
            self.page = state
            with self.assertRaises(bp.Unread):
                bp.published()
        with patch.object(self, "call", side_effect=OSError("down")):
            with self.assertRaises(bp.Unread):
                bp.published()
        with patch.object(self, "call", return_value={"file": {"content": "torn"}}):
            with self.assertRaises(bp.Unread):
                bp.published()
        with patch.object(h, "_mcp", return_value=None):
            with self.assertRaises(bp.Unread):
                bp.live_base("board-space")

    def test_a_local_render_cannot_change_the_published_clock(self):
        folder = T / "cache/overview"
        folder.mkdir(parents=True, exist_ok=True)
        folder.joinpath("index.html").write_text("just rendered")
        self.page["publication"]["at"] = self.now - 8 * 86400
        self.assertEqual(bp.published()["at"], self.now - 8 * 86400)

    def test_primary_hand_back_bypasses_its_unchanged_local_signature(self):
        folder = T / self._testMethodName
        folder.mkdir()
        state = {"kind": "overview", "as_of": self.now, "header": {}, "columns": [], "timeline": []}
        engine, backlog = {}, {"items": []}
        signature = hashlib.sha256((h.board_sig(state, engine) + json.dumps(backlog, sort_keys=True)).encode()).hexdigest()
        folder.joinpath("overview-space.txt").write_text("board-space")
        folder.joinpath("overview-url.txt").write_text(json.dumps({"space": "board-space", "url": "https://example.invalid/board"}))
        folder.joinpath("overview-deployed.sha").write_text("board-space " + signature)
        os.utime(folder / "overview-deployed.sha", (self.now, self.now))
        self.page["publication"] = {"at": self.now, "role": "fallback"}
        with patch.object(h, "cache_root", return_value=folder), patch.object(h.surfaces, "host", return_value="laptop"), \
                patch.object(h, "budget_hold", return_value=None), patch.object(h, "board_page", return_value="shell"), \
                patch.object(h, "board_deploy", return_value=("board-space", "https://example.invalid/board")) as deploy:
            h.board_version_keep("board-space", {"version": "live1"})
            out = h.board_pass(state, engine, backlog, folder, [], lambda: None, lambda: None)
            deploy.assert_called_once()
            self.assertNotIn("unchanged", " ".join(out))
            self.assertEqual(state["publication"], {"at": self.now, "role": "primary", "guarded": "whole", "mask": bp.masking_policy()})
            self.page["publication"] = dict(state["publication"])
            os.utime(folder / "overview-deployed.sha", (self.now, self.now))
            deploy.reset_mock()
            self.assertIn("unchanged", " ".join(h.board_pass(state, engine, backlog, folder, [], lambda: None, lambda: None)))
            deploy.assert_not_called()
            self.page["publication"].pop("mask")
            h.board_pass(state, engine, backlog, folder, [], lambda: None, lambda: None)
            deploy.assert_called_once()   # upgrade an unchanged primary page that has no masking proof yet

    def test_takeover_reuses_the_shared_pin_instead_of_creating_a_space(self):
        folder = T / self._testMethodName
        folder.mkdir()
        folder.joinpath("overview-space.txt").write_text("old-space")
        state = {"kind": "overview", "as_of": self.now, "header": {}, "columns": [], "timeline": []}
        with patch.object(h, "cache_root", return_value=folder), patch.object(h, "budget_hold", return_value=None), \
                patch.object(h, "board_page", return_value="shell"), bp.narrowed("fallback"), \
                patch.object(h, "board_deploy", return_value=("board-space", "https://example.invalid/board")) as deploy:
            h.board_pass(state, {}, {"items": []}, folder, [], lambda: None, lambda: None)
            self.assertEqual(deploy.call_args.args[2], "board-space")
            self.assertEqual(folder.joinpath("overview-space.txt").read_text(), "board-space")
            self.assertEqual(state["publication"]["role"], "fallback")
            self.assertTrue(h.helmlib.board_strips())

    def test_configured_url_wins_over_an_old_hosts_cached_deploy_url(self):
        self.config.joinpath("board-url").write_text("https://example.invalid/board")
        with patch.object(h, "board_url", return_value="https://example.invalid/old"):
            self.assertEqual(bp.published()["role"], "primary")
        folder = T / self._testMethodName
        folder.mkdir()
        folder.joinpath("overview-space.txt").write_text("old-space")
        folder.joinpath("overview-url.txt").write_text(json.dumps({"space": "old-space", "url": "https://example.invalid/old"}))
        with patch.object(h, "cache_root", return_value=folder):
            self.assertEqual(BOARD_URL(), "https://example.invalid/board")
        self.config.joinpath("board-url").write_text("not a URL")
        with self.assertRaises(bp.Unread):
            bp.published()
        self.config.joinpath("board-url").unlink()
        with self.assertRaises(bp.Unread):
            bp.published()

    def test_an_unshared_board_keeps_its_deployed_url_and_local_base(self):
        self.config.joinpath("board-space").unlink()
        self.config.joinpath("board-publisher").unlink()
        folder = T / self._testMethodName
        folder.mkdir()
        folder.joinpath("overview-space.txt").write_text("old-space")
        folder.joinpath("overview-url.txt").write_text(json.dumps({"space": "old-space", "url": "https://example.invalid/old"}))
        with patch.object(h, "cache_root", return_value=folder), \
                patch.object(h, "deploy_dir", return_value=("old-space", "https://example.invalid/old")) as deploy, \
                patch("asklib.sheep_cli", return_value="synthetic-cli"), patch.object(h, "sheep_pins", return_value=True):
            self.assertEqual(BOARD_URL(), "https://example.invalid/old")
            h.board_version_keep("old-space", {"version": "old0"})
            h.board_deploy(T, h.BOARD_DEPLOYED, "old-space")
            self.assertEqual(deploy.call_args.kwargs["base"], "old0")
            self.assertEqual(self.calls, [])

    def test_the_read_only_command_works_without_rendering(self):
        self.config.joinpath("board-publisher").unlink()
        self.config.joinpath("board-space").unlink()
        self.config.joinpath("board-url").unlink()
        result = subprocess.run([sys.executable, str(ROOT / "modules/helm/libexec/helm"), "board", "--published"],
                                text=True, capture_output=True, timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {"configured": False})


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        ENV.stop()
        BOX.cleanup()
