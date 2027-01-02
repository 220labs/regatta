"""S27's two-origin admission boundary, using test_board_proof's private state, Course and room fixtures."""
import copy
import fcntl
import json
import os
import shutil
import time
from unittest.mock import patch

import asklib
import backlog_board
import backlog_course as course
import backlog_rows as rows
import board_drain
import board_inbox as inbox
import board_input
import board_origins as origins
import board_settle
import helm_render as h
import helmlib


def cases(base, room):
    class Origins(base):
        def setUp(self):
            super().setUp()
            os.environ["PLAN_HOST"] = "laptop"
            self.set_roster(["buildbox", "laptop"])
            (self.cfg / "lighthouse").mkdir()
            (self.cfg / "lighthouse/hosts").write_text("laptop\nbuildbox\n")
            (self.cfg / "regatta/fleet-ssh").write_text("buildbox: buildbox-fleet\n")
            self.peer = self.case_dir / "peer/actions.jsonl"
            self.peer_cache = self.case_dir / "peer-cache"
            self.peer_cache.mkdir()
            self.calls = []

        def set_roster(self, hosts):
            (self.cfg / "helm/board-origins").write_text(json.dumps({"version": 1, "complete": True, "hosts": hosts}))

        def local_drain(self, root, timeout, attempt, backlog_only):
            self.assertTrue(backlog_only)
            self.assertGreater(timeout, 0)
            with patch.object(h, "_mcp", return_value=None), patch.object(helmlib, "repo_tops", return_value={}):
                return h.act_drain(root=root, deadline=time.time() + timeout, attempt=attempt, backlog_only=backlog_only)

        def call(self, host, module, verb, request, end, *, alias=None):
            self.calls.append(copy.deepcopy(request))
            self.assertEqual((host, module, verb), ("buildbox", "board_origins", "local"))
            self.assertLessEqual(request["seconds"], 120)
            # A second disk inbox and cache, shared Course writer. Neither reachability nor the first host's proof
            # can stand in for this host's outstanding stop. The endpoint itself must stay local.
            with patch.object(asklib, "this_host", return_value="buildbox"), \
                    patch.dict(os.environ, HELM_ACTIONS_FILE=str(self.peer), PLAN_CACHE_DIR=str(self.peer_cache)):
                reply = origins.local(request)
            return "banner\n" + json.dumps(reply), None

        def collect(self, peer=None, **kw):
            with patch.object(origins.backlog_board, "call_peer", side_effect=peer or self.call), \
                    patch.object(h, "act_drain_fresh", side_effect=self.local_drain):
                return origins.collect("attempt-one", **kw)

        def checks(self, result):
            return origins.recheck(result, expected_attempt="attempt-one", expected_request=result["request"])

        def test_both_origins_are_fresh_even_within_one_attempt_and_recheck_is_local(self):
            first, second = self.collect(), self.collect()
            self.assertTrue(first["complete"], first)
            self.assertTrue(second["complete"], second)
            self.assertNotEqual(first["request"], second["request"])
            self.assertEqual(set(second["peers"]), {"buildbox", "laptop"})
            with course.locked(), patch.object(backlog_board, "call_peer") as network:
                self.assertTrue(self.checks(second))
                self.assertFalse(self.checks(first))
                self.assertFalse(origins.recheck(first, expected_attempt="attempt-one", expected_request=second["request"]))
            network.assert_not_called()
            self.assertNotIn("Alpha idea", json.dumps(second))

        def test_absent_unreachable_old_malformed_and_replayed_peers_never_cover(self):
            saved = self.collect()
            self.assertTrue(saved["complete"], saved)
            for answer in (None, "{}", "null", "old version", json.dumps(saved["peers"]["buildbox"]),
                           '{"version":1,"version":1}'):
                with self.subTest(answer=answer):
                    got = self.collect(peer=lambda *a, **kw: (answer, "unanswered"))
                    self.assertFalse(got["complete"], got)
                    self.assertTrue(got["blocked"])
            self.assertTrue(self.collect()["complete"])

        def test_roster_is_explicit_complete_and_covers_macs_and_non_mac_origins(self):
            self.set_roster(["laptop"])
            self.assertFalse(self.collect()["complete"])
            self.assertEqual(self.calls, [])
            for text in ('{"version":1,"complete":false,"hosts":["buildbox","laptop"]}', "", "\ufffd", "{}"):
                (self.cfg / "helm/board-origins").write_text(text)
                self.assertFalse(self.collect()["complete"])
            self.set_roster(["buildbox", "laptop"])
            (self.cfg / "regatta/fleet-ssh").write_text("buildbox: buildbox-fleet\nnode: node-fleet\n")
            self.assertFalse(self.collect()["complete"])
            (self.cfg / "regatta/fleet-ssh").write_text("buildbox: buildbox-fleet\n")
            self.assertTrue(self.collect()["complete"])

        def test_a_removed_origin_cannot_drop_its_pending_stop_and_history_loss_blocks(self):
            self.assertTrue(self.collect()["complete"])
            self.set_roster(["laptop"])
            (self.cfg / "lighthouse/hosts").write_text("laptop\n")
            (self.cfg / "regatta/fleet-ssh").unlink()
            failed = self.collect(peer=lambda *a, **kw: (None, "unanswered"))
            self.assertFalse(failed["complete"])
            self.assertEqual(failed["required"], ["buildbox", "laptop"])
            self.assertEqual(origins._history()["hosts"], ["buildbox", "laptop"])
            clean = self.collect()
            self.assertTrue(clean["complete"], clean)
            self.assertEqual(origins._history()["hosts"], ["laptop"])
            origins._paths()[0].unlink()
            self.assertFalse(self.collect()["complete"])

        def test_a_pending_stop_on_the_second_host_blocks_then_recovers(self):
            self.peer.parent.mkdir(parents=True)
            self.peer.write_text("\n")
            def pending(s):
                inbox.take(s, "log", 0, 1, [{"id": "owed", "at": 1, "data": {"type": "unresolved", "reason": "unassigned", "road": "signed"}}])
            inbox.replace(self.peer, pending)
            result = self.collect()
            self.assertFalse(result["complete"])
            self.assertTrue(inbox.load(self.peer)["work"])
            inbox.replace(self.peer, lambda s: inbox.settle(s, "owed", "refused", time.time()))
            self.assertTrue(self.collect()["complete"])

        def test_no_clone_needs_fresh_matching_writer_evidence_and_a_yes_alone_is_not_evidence(self):
            def append(eid, text):
                board_input.append_action({"v": 1, "id": eid, "kind": "answer", "key": self.doc_key + "#" + self.d1,
                    "text": text, "hash": self.h1, "at": time.time(), "received_at": time.time(), "road": "board (signed)"},
                    self.peer, self.peer_cache / "actions.jsonl", strict=True)
            append("peer-stop", "hold")
            with patch.object(backlog_board, "deliver", return_value={"settled": False, "outcome": "unanswered"}):
                self.assertFalse(self.collect()["complete"])
            self.assertTrue(inbox.load(self.peer)["work"])
            recovered = self.collect()
            self.assertTrue(recovered["complete"], recovered)
            self.assertEqual(course.load()["ideas"][self.ideas[0]["identity"]]["state"], "held")
            self.assertFalse(inbox.load(self.peer)["work"])
            receipt = board_drain.ended_receipt(inbox.load(self.peer), {"id": "peer-stop", "kind": "answer", "key": self.doc_key}, time.time())
            self.assertTrue(receipt["local_only"])
            append("peer-yes", "A")
            self.assertFalse(self.collect()["complete"])
            self.assertTrue(inbox.load(self.peer)["work"])
            self.assertEqual(course.load()["ideas"][self.ideas[0]["identity"]]["state"], "held")

        def test_a_local_revision_racing_the_final_reply_requires_a_new_round(self):
            local = getattr(origins, "local")   # by name: the publish gate reads the dotted form as a LAN host
            def changed(request):
                res = local(request)
                if request["host"] == "laptop":
                    inbox.replace(self.log, lambda s: inbox.take(s, "race", 0, 1, []))
                return res
            with patch.object(origins, "local", side_effect=changed):
                got = self.collect()
            self.assertFalse(got["complete"])
            self.assertIn("board revision changed", got["blocked"])
            self.assertTrue(self.collect()["complete"])

        def test_configured_ssh_road_reparses_the_script_and_runs_the_peers_own_child(self):
            from backlog_board_cases import SSH
            cfg = self.case_dir / "peer-cfg"
            shutil.copytree(self.cfg, cfg)
            (cfg / "wharf-runs/host").write_text("buildbox\n")
            ssh = self.case_dir / "ssh"
            ssh.write_text(SSH.replace('exec sh -c "$*"',
                'export PLAN_HOST=buildbox HELM_ACTIONS_FILE="$SSH_ACTIONS" PLAN_CACHE_DIR="$SSH_CACHE"\nexec sh -c "$*"'))
            ssh.chmod(0o755)
            log = self.case_dir / "ssh.log"
            with patch.dict(os.environ, ASK_SSH=str(ssh), SSH_CONFIG=str(cfg), SSH_LOG=str(log), SSH_ROAD="up",
                            SSH_REPOS=str(self.case_dir / "repos.json"), SSH_ACTIONS=str(self.peer), SSH_CACHE=str(self.peer_cache)), \
                    patch.object(h, "act_drain_fresh", side_effect=self.local_drain), \
                    patch.object(asklib, "peer_hosts", return_value={"buildbox": "buildbox"}):
                os.environ.pop("PLAN_NO_PEER", None)
                (self.case_dir / "repos.json").write_text('{"repos":{},"scopes":{}}')
                got = origins.collect("transport-'\"-round")
                self.assertTrue(got["complete"], got)
                os.environ["SSH_ROAD"] = "down"
                self.assertFalse(origins.collect("transport-next")["complete"])
                # Retired: no config and no discovery names it, and the alias it had still reaches it for its last proof.
                for at in (self.cfg, cfg):
                    (at / "helm/board-origins").write_text(json.dumps({"version": 1, "complete": True, "hosts": ["laptop"]}))
                    (at / "lighthouse/hosts").write_text("laptop\n")
                    (at / "regatta/fleet-ssh").unlink()
                with patch.object(asklib, "peer_hosts", return_value={}):
                    self.assertFalse(origins.collect("transport-gone")["complete"])
                    self.assertEqual(origins._history()["hosts"], ["buildbox", "laptop"])
                    os.environ["SSH_ROAD"] = "up"
                    last = origins.collect("transport-last")
                    self.assertTrue(last["complete"], last)
                self.assertEqual((origins._history()["hosts"], origins._history()["aliases"]), (["laptop"], {}))
            self.assertIn("buildbox-fleet python3 -", log.read_text())
            self.assertNotIn("Alpha idea", log.read_text())

        def test_changed_inbox_course_roster_and_expired_round_require_collection_again(self):
            for change in ("inbox", "course", "roster", "timeout"):
                got = self.collect()
                self.assertTrue(got["complete"], got)
                if change == "inbox":
                    inbox.replace(self.log, lambda s: inbox.take(s, "log", s["positions"].get("log", 0), s["positions"].get("log", 0) + 1, []))
                elif change == "course":
                    with course.locked():
                        state = course.load()
                        course.save_card(state, self.d1, "changed revision")
                        course.save(state)
                elif change == "roster":
                    self.set_roster(["laptop"])
                else:
                    got["until"] = time.time() - 1
                self.assertFalse(self.checks(got), change)
                if change == "inbox":   # the synthetic byte position had no real log; restore that fixture only
                    self.log.write_text("\n")
                self.set_roster(["buildbox", "laptop"])

        def test_a_course_selection_refresh_keeps_the_round_when_only_lease_clocks_move(self):
            got = self.collect()
            self.assertTrue(got["complete"], got)
            with course.locked(), patch.object(backlog_board, "call_peer") as network:
                state = course.load()
                before = copy.deepcopy(state)
                selected = course.choose(self._doc(), state, self.now + 60)
                self.assertEqual(len(selected), len(self.ideas))
                self.assertNotEqual(state["numbers"], before["numbers"])
                for key, lease in state["numbers"].items():
                    self.assertEqual(lease, dict(before["numbers"][key], seen=self.now + 60))
                course.save(state)
                self.assertEqual(state["stop_sequence"], before["stop_sequence"])
                self.assertTrue(self.checks(got))
            network.assert_not_called()

        def test_only_valid_lease_clocks_are_excluded_from_the_course_revision(self):
            got = self.collect()
            self.assertTrue(got["complete"], got)
            original = course.state_path().read_text()
            for field in ("id", "action", "proposal", "options", "missing", "unread", "events"):
                with self.subTest(field=field):
                    state = json.loads(original)
                    key = self.ideas[0]["key"]
                    lease = state["numbers"][key]
                    if field == "id":
                        lease["id"] = "D999"
                        state["next_id"] = 1000
                    elif field == "action":
                        lease["action"] = "release"
                    elif field == "proposal":
                        lease["proposal"] = "f" * 64
                    elif field == "options":
                        lease["options"][1:3] = reversed(lease["options"][1:3])
                    elif field == "missing":
                        del state["numbers"][key]
                    elif field == "unread":
                        lease["seen"] = "unread"
                    else:
                        state["ideas"][self.ideas[0]["identity"]]["seen"].append("new-event")
                    course.state_path().write_text(json.dumps(state))
                    self.assertFalse(self.checks(got))
            course.state_path().write_text(original)
            self.assertTrue(self.checks(got))

        def test_collection_calls_nothing_under_either_admission_lock(self):
            for lock in (course.state_path().with_suffix(".lock"), course.state_path().with_name("backlog-start.lock")):
                with lock.open("a") as f:
                    fcntl.flock(f, fcntl.LOCK_EX)
                    with patch.object(h, "act_drain_fresh") as drain, patch.object(backlog_board, "call_peer") as network:
                        self.assertFalse(origins.collect("attempt-one")["complete"])
                    drain.assert_not_called()
                    network.assert_not_called()

        def test_expiry_during_local_reads_refuses_the_recheck(self):
            got = self.collect()
            self.assertTrue(got["complete"], got)
            clock, read = [time.time()], origins._course
            def delayed():
                state = read()
                clock[0] = got["until"] + 1
                return state
            with patch.object(origins.time, "time", side_effect=lambda: clock[0]), patch.object(origins, "_course", side_effect=delayed):
                self.assertFalse(self.checks(got))

        def test_recheck_requires_the_current_strict_room_binding(self):
            pin = self.cache / "overview-space.txt"
            first, second = "space-s27-first", "space-s27-second"
            pin.write_text(first + "\n")
            def drain(root, timeout, attempt, backlog_only):
                with patch.object(h, "_mcp", return_value=room()), patch.object(helmlib, "repo_tops", return_value={}):
                    return h.act_drain(root=root, deadline=time.time() + timeout, attempt=attempt, backlog_only=backlog_only)
            with patch.object(self, "local_drain", side_effect=drain):
                got = self.collect()
            self.assertTrue(got["complete"], got)
            self.assertEqual(got["peers"]["laptop"]["proof"]["sources"]["room"]["source"], "room:" + first)
            before = inbox.load(self.log), course.load(), origins.roster()
            with course.state_path().with_name("backlog-start.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                with course.locked(), patch.object(backlog_board, "call_peer") as network:
                    self.assertTrue(self.checks(got))
                    for binding in (second, "malformed", ""):
                        pin.write_text(binding + "\n")
                        self.assertFalse(self.checks(got), binding)
                    pin.unlink()
                    self.assertFalse(self.checks(got))
                    pin.write_text(first + "\n")
                    self.assertTrue(self.checks(got))
                network.assert_not_called()
            self.assertEqual((inbox.load(self.log), course.load(), origins.roster()), before)

        def test_an_absent_room_proof_does_not_cover_a_new_binding(self):
            got = self.collect()
            self.assertTrue(got["complete"], got)
            (self.cache / "overview-space.txt").write_text("space-s27-new\n")
            self.assertFalse(self.checks(got))

        def test_a_legacy_stop_waits_for_the_writers_word_and_keeps_its_cutover_time(self):
            old, released = time.time() - 2000, time.time() - 1000
            state = course.load()
            ident = next(k for k, r in state["ideas"].items() if r["revision"]["key"] == self.ideas[0]["key"])
            rows.transition(state, ident, {"event": "stop", "kind": "hold", "at": old - 100, "id": "prior"})
            rows.transition(state, ident, {"event": "release", "by": "course", "at": released, "id": "released"})
            course.save(state)
            self._append({"v": 1, "id": "legacy", "kind": "answer", "key": self.doc_key + "#" + self.d1,
                          "hash": self.h1, "text": "hold", "at": old, "road": "board (signed)"})
            snap = board_drain.snapshot(self.log, self.cache / "actions.jsonl", self.cache, None, before_drained={"legacy": old})
            self.assertTrue(snap["inbox"]["work"]["ev:legacy"]["cutover"])
            with patch.object(backlog_board, "stands", return_value=(None, [])), \
                    patch.object(backlog_board, "deliver", return_value={"settled": True, "outcome": "duplicate"}) as deliver:
                state, pending = board_drain.deliver_pending(self.log, snap["inbox"])
                self.assertEqual(deliver.call_args.args[0]["received"], old)
                deliver.reset_mock()
                kept = board_drain.settle_forwarded(self.log, state, set(), time.time() + 30)
                deliver.assert_not_called()
            self.assertEqual(pending["owed"], {"ev:legacy": "unproved"})
            self.assertIn("ev:legacy", kept["work"])   # no checkout is no reason to drop it unsaid
            state, done = board_drain.deliver_pending(self.log, kept)
            self.assertEqual((done["owed"], state["work"]), ({}, {}))
            row = course.load()["ideas"][ident]
            self.assertEqual((row["state"], row["released"]), ("waiting", released))

        def _hold(self, eid="stop-one"):
            self._append({"v": 1, "id": eid, "kind": "answer", "key": self.doc_key + "#" + self.d1, "text": "hold", "hash": self.h1,
                          "at": time.time(), "received_at": time.time(), "road": "board (signed)"})

        def test_an_old_yes_with_no_checkout_never_stops_a_newer_go(self):
            self._append({"v": 1, "id": "old-yes", "kind": "answer", "key": self.doc_key + "#" + self.d1, "text": "A", "hash": self.h1,
                          "at": time.time(), "received_at": time.time(), "road": "board (signed)"})
            self.assertFalse(self.collect()["complete"])
            row = inbox.load(self.log)["work"]["ev:old-yes"]
            self.assertEqual(row["narrowed"], "yes")
            before = course.state_path().read_bytes()
            with patch.object(backlog_board, "judge", return_value=("applied", None)) as judge, \
                    patch.object(backlog_board, "board_stop", side_effect=AssertionError("sent again")) as stop:
                self.collect()   # a newer choice would make the yes a stop now: weighed, never written
            self.assertTrue(judge.called)
            self.assertFalse(stop.called)
            self.assertEqual(course.state_path().read_bytes(), before)
            self.assertIn("ev:old-yes", inbox.load(self.log)["work"])

        def test_a_room_yes_with_no_checkout_ends_as_forwarded(self):
            state = board_drain.snapshot(self.log, self.cache / "actions.jsonl", self.cache, None)["inbox"]
            row = {"digest": "d", "narrowed": "verify", "data": {"type": "backlog", "id": "room-yes", "doc": self.doc_key,
                   "item": self.d1, "text": "A", "signed": False, "repo": "demo"}}
            for outcome, ends in (("verify", 1), ("duplicate", 1), ("yes", 0), ("applied", 0)):
                with patch.object(backlog_board, "weigh", return_value={"settled": True, "outcome": outcome}), \
                        patch.object(backlog_board, "deliver") as deliver, patch.object(inbox, "settle") as settle, \
                        patch.object(board_drain, "_replace", side_effect=lambda _, f: f(dict(state, work={"w": row}))):
                    board_drain.settle_forwarded(self.log, dict(state, work={"w": row}), set(), time.time() + 30)
                self.assertEqual((settle.call_count, deliver.called), (ends, False), outcome)
            entry = {"id": "room-yes", "doc": self.doc_key, "item": self.d1, "text": "A", "signed": False}
            self.assertEqual(backlog_board.weigh(entry)["outcome"], "verify")

        def test_a_drain_ends_before_the_alarm_over_its_endpoint(self):
            hosts = ["buildbox", "laptop"]
            request = {"version": 1, "host": "laptop", "request": board_drain.fresh_attempt(), "roster": hosts, "seconds": 40.5}
            with patch.object(h, "act_drain_fresh", return_value={}) as drain:
                getattr(origins, "local")(request)
                self.assertLess(drain.call_args.kwargs["timeout"], int(request["seconds"]) - 1)
                drain.reset_mock()
                self.assertIsNone(getattr(origins, "local")(dict(request, seconds=2)))
                self.assertFalse(drain.called)

        def test_ssh_rows_read_a_note_a_split_value_and_an_alias_with_colons(self):
            for text in ("# nodes\nbuildbox: buildbox-fleet\n", "buildbox:\nbuildbox-fleet\n", "buildbox: buildbox-fleet # the yard\n",
                         "buildbox: buildbox-fleet\nbox-x: codex@localhost # builder\n", "buildbox : buildbox-fleet\n",
                         "buildbox:buildbox-fleet\n#\nthe\nyard\n", "#\nnodes\nbuildbox:\nbuildbox-fleet\n",
                         "buildbox: # the yard\nbuildbox-fleet\n", "buildbox: buildbox-fleet\nhelper: codex@::1\n",
                         "buildbox:buildbox-fleet\nhelper:codex@::1\n", "buildbox:\nbuildbox-fleet\nhelper:\ncodex@::1\n"):
                with self.subTest(text=text):
                    (self.cfg / "regatta/fleet-ssh").write_text(text)
                    got = self.collect()
                    self.assertTrue(got["complete"], got)
                    self.assertEqual(origins._history()["aliases"]["buildbox"], "buildbox-fleet")
            # a row that names no one host or no one alias is never skipped: it may be an origin
            for text in ("buildbox-fleet\n", "buildbox:\n", "buildbox: one two\n", "buildbox: buildbox-fleet\nbad_host: node\n",
                         "buildbox: buildbox-fleet\nstray\n", "buildbox: buildbox-fleet # yard\nbad host: node\n",
                         "buildbox: buildbox-fleet # yard\nstray\n", "buildbox: buildbox-fleet\n# nodes below\nstray\n",
                         "ssh://me@buildbox:22\n"):
                with self.subTest(text=text):
                    (self.cfg / "regatta/fleet-ssh").write_text(text)
                    self.assertEqual(self.collect()["blocked"], ["board roster unread"])

        def test_the_fleets_alias_reads_past_a_note_and_a_stray_word(self):
            for text, alias in (("buildbox:bb-fleet\n#\nthe\nyard\n", "bb-fleet"), ("buildbox:bb-fleet\nstray\n", "bb-fleet"),
                                ("buildbox : bb-fleet\n", "bb-fleet"), ("buildbox: bb-fleet # the yard\n", "bb-fleet"),
                                ("buildbox:\nbb-fleet\n", "bb-fleet"), ("BuildBox: bb-fleet\n", "bb-fleet"),
                                ("buildbox: ssh://me@node:22\n", "ssh://me@node:22"), ("buildbox:\nssh://me@node:22\n", "ssh://me@node:22"),
                                ("buildbox:\nnode: bb-fleet\n", None), ("node: bb-fleet\n", None)):
                with self.subTest(text=text):
                    (self.cfg / "regatta/fleet-ssh").write_text(text)
                    self.assertEqual(asklib.fleet_alias("buildbox"), alias)

        def test_a_host_named_in_the_second_ssh_key_alone_is_reached_by_its_alias(self):
            (self.cfg / "regatta/fleet-ssh").write_text("box-x: codex@localhost\n")
            (self.cfg / "wharf-runs").mkdir(exist_ok=True)
            for text in ("buildbox:bb-runs\n", "buildbox: bb-runs # the yard\n", "buildbox:\nbb-runs\n", "BuildBox: bb-runs\n#\nthe\nyard\n"):
                with self.subTest(text=text):
                    (self.cfg / "wharf-runs/ssh").write_text(text)
                    self.assertIsNone(asklib.fleet_alias("buildbox"))
                    self.assertEqual(asklib.peer_alias("buildbox"), "bb-runs")
                    self.assertIn("buildbox", origins.roster())

        def test_a_peers_refusal_is_not_this_hosts_unread_state(self):
            for out in ("banner\nnull\n", "", "torn {"):
                with self.subTest(out=out):
                    self.assertEqual(self.collect(peer=lambda *a, **kw: (out, None))["blocked"], ["board origin proof missing"])

        def test_a_host_reached_by_a_discovered_alias_keeps_it(self):
            with patch.object(asklib, "fleet_alias", return_value=None), \
                    patch.object(asklib, "peer_alias", side_effect=lambda x: "buildbox-wr" if x == "buildbox" else None):
                self.collect()
            self.assertEqual(origins._history()["aliases"], {"buildbox": "buildbox-wr"})

        def test_a_registry_that_does_not_read_is_no_proof_of_no_checkout(self):
            registry = self.case_dir / "torn.json"
            self._hold()
            with patch.dict(os.environ, CLAUDE_REPOS_JSON=str(registry)):
                for text in (None, "{", "[]", '{"scopes":{}}', '{"repos":[]}'):
                    if text is not None:
                        registry.write_text(text)
                    self.assertIsNone(board_drain.clones_here(), text)
                    self.assertFalse(self.collect()["complete"], text)
                    self.assertIn("ev:stop-one", inbox.load(self.log)["work"], text)
                registry.write_text('{"repos":{"demo":{}},"scopes":{}}')
                with patch.object(self.core, "PROJECTS", self.case_dir):
                    self.assertEqual(board_drain.clones_here(), {"demo"})
                    self.assertFalse(self.collect()["complete"])
                    self.assertIn("ev:stop-one", inbox.load(self.log)["work"])
                with patch.object(self.core, "PROJECTS", self.case_dir / "none"):
                    self.assertEqual(board_drain.clones_here(), set())
                    self.assertTrue(self.collect()["complete"])

        def test_a_failed_inbox_write_leaves_the_answer_owed(self):
            self._hold()
            state = board_drain.snapshot(self.log, self.cache / "actions.jsonl", self.cache, None)["inbox"]
            with patch.object(board_drain, "_replace", side_effect=inbox.Uncertain("x")):
                self.assertIs(board_drain.settle_forwarded(self.log, state, set(), time.time() + 30), state)
            self.assertIn("ev:stop-one", inbox.load(self.log)["work"])

        def test_backlog_only_leaves_another_cache_roots_snooze_to_this_root(self):
            other = self.case_dir / "other-cache"
            other.mkdir()
            h.write_board_state({"drained": {"own-one": time.time()}, "receipts": {}, "later": []}, self.cache)
            self._append({"v": 1, "id": "snooze-one", "kind": "snooze", "key": "card", "text": "", "until": time.time() + 9999,
                          "at": time.time(), "road": "board (signed)"})
            with patch.object(h, "_mcp", return_value=None):
                h.act_drain(root=other)
                self.assertIn("snooze-one", h.read_board_state(other)["drained"])
                self._hold()
                with patch.object(board_drain, "clones_here", return_value={"demo"}):   # owed here: a retry receipt is saved
                    h.act_drain(root=self.cache, backlog_only=True)
                saved = h.read_board_state(self.cache)
                self.assertIn("stop-one", saved["receipts"])
                self.assertNotIn("snooze-one", json.loads((self.cache / "board-state.json").read_text())["drained"])
                h.act_drain(root=self.cache)
            self.assertIn("snooze-one", [r.get("id") for r in h.read_board_state(self.cache)["later"]])

        def test_a_builders_ssh_line_is_no_board_origin(self):
            (self.cfg / "regatta/fleet-ssh").write_text(
                "buildbox: buildbox-fleet\nhelper: codex@localhost\nbuildbox-gpt: codex@%s\nbuildbox-agy: own-builder\n" % "buildbox.example")
            (self.cfg / "lighthouse/hosts").write_text("laptop\nbuildbox-cc\n")
            self.assertTrue(self.collect()["complete"])
            (self.cfg / "regatta/fleet-ssh").write_text("buildbox: buildbox-fleet\nnode: me@%s\n" % "node.example")
            self.assertEqual(self.collect()["blocked"], ["board origins uncovered"])

        def test_a_release_ahead_of_the_clock_does_not_change_the_course_revision(self):
            state = course.load()
            ident = next(iter(state["ideas"]))
            rows.transition(state, ident, {"event": "stop", "kind": "hold", "at": time.time() - 9, "id": "held"})
            rows.transition(state, ident, {"event": "release", "by": "course", "at": time.time() - 5, "id": "released"})
            course.save(state)
            raw = json.loads(course.state_path().read_text())
            raw["ideas"][ident]["released"] = time.time() + 120
            course.state_path().write_text(json.dumps(raw))
            self.assertEqual(origins._course(), origins._course())
            self.assertTrue(self.collect()["complete"])

        def test_a_settled_tail_reads_valid_while_the_room_does_not_answer(self):
            first, second = "space-s27-before", "space-s27-after"
            self._drain(room=room(), space=first)
            self._drain(room=room(), space=second)
            gap = board_settle.listing(self.log, self.cache)[0][0]
            with patch.object(board_settle.backlog_board, "stands", return_value=(["stopped"], [])):
                self.assertTrue(board_settle.settle(self.log, self.cache, gap["key"], "checked", lambda: room()))
            with patch.object(h, "_mcp", return_value=None):
                away = h.act_drain(root=self.cache)
            self.assertFalse(away["complete"])
            self.assertIn("board room client missing", away["blocked"])
            self.assertNotIn("invalid hand settlement", away["blocked"])

        def test_backlog_only_preserves_an_unrelated_requeued_answer_for_full_drain(self):
            self._drain()
            doc = "demo@claude/laptop/2026-12-29-other:docs/other.md"
            env = {"v": 1, "id": "requeued-other", "kind": "answer", "key": doc + "#D1", "text": "words",
                   "hash": "a" * 64, "at": time.time(), "road": "board (signed)"}
            self._append(env)
            bs = h.read_board_state(self.cache)
            receipt = dict(env, doc=doc, requeued=True, state="sent", status="sent", publisher_pending=True)
            bs["receipts"][env["id"]] = receipt
            h.write_board_state(bs, self.cache)
            with patch.object(h, "_drain_doc_saves") as doc_drain:
                result = self.collect()
            doc_drain.assert_not_called()
            self.assertTrue(result["complete"], result)
            saved = h.read_board_state(self.cache)
            self.assertEqual(saved["receipts"][env["id"]], receipt)
            self.assertNotIn(env["id"], saved["drained"])
            def handle(key, items, bstate, now):
                self.assertEqual((key, [r[0]["id"] for r in items]), (doc, [env["id"]]))
                bstate["receipts"][env["id"]] = dict(receipt, state="pushed", status="pushed", publisher_pending=False)
                bstate["drained"][env["id"]] = now
            with patch.object(h, "_drain_doc_saves", side_effect=handle) as doc_drain:
                self._drain()
            doc_drain.assert_called_once()
            self.assertEqual(h.read_board_state(self.cache)["receipts"][env["id"]]["state"], "pushed")

        def test_backlog_only_mode_never_runs_unrelated_actions(self):
            self._drain()
            bs = h.read_board_state(self.cache)
            bs["receipts"]["stray"] = {"id": "stray", "kind": "answer", "key": "another-doc", "state": "refused",
                                        "status": "refused", "why": h.DIVERGED_WHY, "at": time.time()}
            bs["drained"]["stray"] = time.time()
            h.write_board_state(bs, self.cache)
            for kind in ("hail", "land", "hold", "idea", "snooze", "answer", "feedback", next(iter(h.ENGINE_KINDS))):
                key = "demo@claude/laptop/2026-12-29-other:docs/other.md#D1" if kind in ("answer", "feedback") else "card"
                self._append({"v": 1, "id": "other-" + kind, "kind": kind, "key": key, "text": "words", "at": time.time(), "road": "board (signed)"})
            with patch.object(h, "_engine_drain") as engine, patch.object(h, "_drain_hail") as hail, \
                    patch.object(h, "_drain_land") as land, patch.object(h, "_drain_doc_saves") as doc:
                result = self.collect()
            for called in (engine, hail, land, doc):
                called.assert_not_called()
            self.assertTrue(result["complete"], result)
            self.assertFalse(h.read_board_state(self.cache)["later"])
            self.assertEqual(set(h.read_board_state(self.cache)["drained"]), {"stray"})
            self.assertEqual(h.read_board_state(self.cache)["receipts"]["stray"]["why"], h.DIVERGED_WHY)

        def test_moved_room_exposes_a_tail_for_attended_settlement_and_no_automatic_clear(self):
            old = "space-s27-before"
            self._drain(room=room(), space=old)
            now = "space-s27-after"
            result = self._drain(room=room(), space=now)
            self.assertFalse(result["complete"])
            rows, _, _ = board_settle.listing(self.log, self.cache)
            gap = next(r for r in rows if r["source"] == "room:" + old)
            self.assertEqual(gap["reason"], "room_gap")
            self.assertFalse(self._drain(room=room(), space=now)["complete"])
            with patch.object(board_settle.backlog_board, "stands", return_value=(["open"], ["note-000000000001"])):
                with self.assertRaises(board_settle.Stop):
                    board_settle.settle(self.log, self.cache, gap["key"], "checked", lambda: room())
            with patch.object(board_settle.backlog_board, "stands", return_value=(["stopped"], [])):
                self.assertTrue(board_settle.settle(self.log, self.cache, gap["key"], "checked", lambda: room()))
            result = self._drain(room=room(), space=now)
            self.assertTrue(result["complete"], result)
            self.assertTrue(board_drain.verify_proof(result["proof"])[0])
            self.assertNotIn("checked", json.dumps(result["proof"]))

        def test_returning_to_a_settled_room_opens_a_fresh_epoch_and_recovers_proof(self):
            first, second = "space-s27-return", "space-s27-away"
            events = [{"seq": n, "at": time.time(), "name": "_applied", "data": {}, "from": {"name": "Sam"}}
                      for n in (1, 2)]
            self.assertTrue(self._drain(room=room(events[:1]), space=first)["complete"])
            moved = self._drain(room=room(), space=second)
            self.assertFalse(moved["complete"])
            def settle_gaps():
                pending, _, _ = board_settle.listing(self.log, self.cache)
                with patch.object(board_settle.backlog_board, "stands", return_value=(["stopped"], [])):
                    for gap in pending:
                        self.assertEqual(gap["reason"], "room_gap")
                        self.assertTrue(board_settle.settle(self.log, self.cache, gap["key"], "checked", lambda: room()))
            settle_gaps()
            self.assertTrue(self._drain(room=room(), space=second)["complete"])
            closed = inbox.load(self.log)
            old = "room:" + first
            self.assertEqual(closed["positions"][old], 2)
            returned = self._drain(room=room(events), space=first)
            self.assertEqual(returned["proof"]["sources"]["room"]["source"], old + "#2")
            after = inbox.load(self.log)
            self.assertEqual(after["positions"][old], closed["positions"][old])
            for key, settlement in closed["done"].items():
                self.assertEqual(after["done"][key], settlement)
            settle_gaps()
            complete = self._drain(room=room(events), space=first)
            self.assertTrue(complete["complete"], complete)
            self.assertTrue(complete["proof"]["inbox"]["hand_valid"])
            self.assertTrue(board_drain.verify_proof(complete["proof"])[0])
            self.assertEqual(complete["proof"]["sources"]["room"]["source"], old + "#2")

        def test_course_fence_is_monotone_through_stale_copy_and_rejects_bad_sequence(self):
            old = course.load()
            course.save(copy.deepcopy(old))
            self.assertEqual(course.load()["stop_sequence"], old["stop_sequence"])
            changed = copy.deepcopy(old)
            changed["words"]["note-000000000001"] = {"word": "hold", "at": time.time()}
            course.save(changed)
            course.save(old)
            self.assertGreater(course.load()["stop_sequence"], changed["stop_sequence"])
            for bad in (True, -1, 1.0, "1"):
                with self.assertRaises(course.Refused):
                    course.check(dict(old, stop_sequence=bad))

    return Origins
