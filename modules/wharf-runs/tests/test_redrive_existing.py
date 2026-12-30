#!/usr/bin/env python3
"""S9: the hand pass and real sweep share CI, base-pair and hand-back proofs on synthetic stores.
Reuse S10's isolated config, Git repositories and Talk stand-in."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
import test_redrive_transient as fixture  # noqa: E402


class ExistingWakes(fixture.TransientPass):
    def setUp(self):
        super().setUp()
        self.q.landed_mod().forget_heads(str(self.repo), self.branch)

    def call(self, hand, expected=0):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            if hand:
                result = self.r.by_hand(self.ns(), as_json=True)
                self.assertEqual(result, expected, buf.getvalue())
                got = json.loads(buf.getvalue())
                self.assertFalse(got["unread"], got)
                return
            # Keep the complete sweep's selection and reducers; incidental maintenance and starts are stand-ins.
            with contextlib.ExitStack() as stack:
                for name, fn in (("stores", lambda reg=None: [self.store]), ("claim", lambda *a: []),
                                 ("retired_hosts", lambda: set()), ("reput_dead", lambda *a: []), ("shadow_sweep", lambda *a: None),
                                 ("sample_soon", lambda **kw: None), ("poll_tend", lambda *a: None), ("close_cards", lambda: []),
                                 ("answers_sweep", lambda *a: None), ("audit_pass", lambda: None), ("kicks_mid_pass", lambda *a: False),
                                 ("sweep_canaries", lambda *a: None), ("sweep_leftovers", lambda *a: None), ("memory_alarm", lambda *a: False)):
                    stack.enter_context(patch.object(self.q, name, fn))
                stack.enter_context(patch.object(self.q.Fleet, "collect", lambda *a, **kw: None))
                self.assertEqual(self.q._sweep(SimpleNamespace(cap=1), SimpleNamespace(
                    launchctl="/bin/false", cap=1, prefix="org.example", jobbin="/bin/false")), 0)

    def test_ci_both_callers_resume_once_on_green_and_red_and_wait_on_unread(self):
        for hand in (True, False):
            for verdict in ("green", "red", None):
                with self.subTest(hand=hand, verdict=verdict), patch.object(self.q, "ci_wake", wraps=self.q.ci_wake) as proof, \
                        patch.object(self.q, "required_of", return_value=["check"]), patch.object(self.q, "red_no_verdict", return_value=False), \
                        patch.object(self.q.common, "check_state", return_value=({"green": "success", "red": "failure"}.get(verdict, "pending"), "check")):
                    self.put(self.job(park={"code": "ci", "wake": "ci", "by": "laptop", "tip": self.live_sha}))
                    self.call(hand)
                    e = self.at()
                    self.assertEqual(e["state"], "queued" if verdict else "parked")
                    self.assertEqual(proof.call_count, 2 if verdict else 1, "one selection, plus a commit's fresh recheck")
                    if verdict:
                        self.assertEqual((e["actor"], e["woke_n"]), ("sweep", 1))
                        self.assertTrue(e["vendor_wake"])
                        self.assertEqual(e["redrive"]["tries"][self.live_sha + " ci"]["n"], 1)
                        self.assertNotIn("tip", e)
                        self.call(hand)
                        self.assertEqual(proof.call_count, 2)

    def test_legacy_ci_both_callers_resume_without_a_park_generation(self):
        for hand in (True, False):
            for verdict in ("success", "failure", "pending"):
                with self.subTest(hand=hand, verdict=verdict):
                    e = self.job(park={"code": "ci", "wake": "ci", "by": "laptop", "tip": self.live_sha})
                    e.pop("park_gen")
                    self.put(e)
                    with patch.object(self.q, "required_of", return_value=["check"]), \
                            patch.object(self.q, "red_no_verdict", return_value=False), \
                            patch.object(self.q.common, "check_state", return_value=(verdict, "check")), \
                            patch.object(self.q, "ci_wake", wraps=self.q.ci_wake) as proof:
                        self.call(hand)
                    now = self.at()
                    self.assertEqual(now["state"], "parked" if verdict == "pending" else "queued")
                    self.assertEqual(proof.call_count, 1 if verdict == "pending" else 2)
                    self.assertNotIn("park_gen", now, "the wake need not invent a legacy park's generation")
                    if verdict == "pending":
                        self.assertEqual(now, e, "a pending verdict changes nothing")
                    else:
                        self.assertTrue(now["vendor_wake"], "the existing CI reducer resumes the build")
                        self.assertEqual(now["woke_n"], 1)
                        self.assertEqual(now["redrive"]["tries"][self.live_sha + " ci"]["n"], 1)
                        self.call(hand)
                        self.assertEqual(self.at()["woke_n"], 1, "the legacy park wakes only once")

    def test_legacy_ci_final_read_cannot_wake_a_changed_entry(self):
        for hand in (True, False):
            for field in ("id", "job_id", "lease_n", "park", "park_gen"):
                with self.subTest(hand=hand, field=field):
                    e = self.job(park={"code": "ci", "wake": "ci", "by": "laptop", "tip": self.live_sha})
                    e.pop("park_gen")
                    replacement = dict(e, **{field: {"id": "id-replaced", "job_id": "f" * 32,
                                                  "lease_n": e["lease_n"] + 1, "park_gen": 1,
                                                  "park": dict(e["park"], at=e["park"]["at"] + 1)}[field]})
                    self.put(e)
                    reads = []
                    def verdict(*args):
                        reads.append(1)
                        if len(reads) == 2:
                            self.put(replacement)
                        return "success", "check"
                    with patch.object(self.q, "required_of", return_value=["check"]), \
                            patch.object(self.q.common, "check_state", verdict):
                        self.call(hand)
                    self.assertEqual(len(reads), 2, "the replacement arrived during the final CI read")
                    self.assertEqual(self.at(), replacement, "the before-image fence retains the replacement without spend")

    def test_ci_host_live_work_and_old_tip_are_not_proof(self):
        for hand in (True, False):
            for fields in ({"park": {"by": "buildbox"}}, {"running_on": "buildbox"}, {"tip": "f" * 40}):
                park = dict({"code": "ci", "wake": "ci", "by": "laptop", "tip": fields.get("tip", self.live_sha)}, **fields.get("park", {}))
                self.put(self.job(park=park, **{k: v for k, v in fields.items() if k != "park"}))
                with patch.object(self.q, "ci_wake", return_value=("green", "CI green")):
                    self.call(hand)
                self.assertEqual(self.at()["state"], "parked", fields)

    @contextlib.contextmanager
    def proofs(self):
        """Every existing proof but the base pair's says yes."""
        with patch.object(self.q, "ci_wake", return_value=("green", "CI green")), \
                patch.object(self.q, "lander_wake", return_value="its hold is gone"), \
                patch.object(self.q, "store_wake", return_value="the answer store reads"):
            yield

    def handback(self, code="store-unread", **kw):
        return self.job(park={"cls": self.q.HANDBACK_CLS, "code": code, "wake": self.q.HANDBACK_WAKES[code], "by": "laptop",
                              "tip": self.live_sha}, **kw)

    def ci_held(self, by="laptop", **kw):
        return self.job(park={"code": "ci", "wake": "ci", "by": by, "tip": self.live_sha}, **kw)

    def test_held_work_is_woken_with_its_pin_or_unsaved_mark_kept(self):
        pin = {"host": "laptop", "pin_kind": None, "pinned_why": "its worktree holds uncommitted work"}
        for hand in (True, False):
            for make in (self.ci_held, self.handback):
                for held in (pin, {"vendor_snapshot": {"ref": "refs/wip/saved", "pushed": True, "behind": False}},
                             {"vendor_snapshot": {"ref": "refs/wip/saved", "pushed": True, "behind": True}}):
                    with self.subTest(hand=hand, make=make.__name__, held=held), self.proofs():
                        e = make(**held)
                        self.assertTrue(self.r._unsaved(self.ns(), e), "the fixture holds work")
                        self.put(e)
                        self.call(hand)
                        now = self.at()
                        self.assertEqual(now["state"], "queued")
                        if held is pin:
                            self.assertEqual((now["host"], now["pinned_why"]), (pin["host"], pin["pinned_why"]))
                        else:
                            # ledger_restart's rule: origin holds a whole snapshot; one the worktree outran leaves its mark
                            self.assertEqual(now.get("vendor_snapshot_behind"), held["vendor_snapshot"]["behind"] or None)

    def test_a_proved_wake_is_not_refused_for_the_steps_spent_runs(self):
        cut = [dict(fixture.CUT, i=i, n=i + 1) for i in range(3)]
        for hand in (True, False):
            for name, e in (("ci after two cut runs", self.ci_held(history=cut)), ("hand-back after two wakes", self.handback(woke_n=2))):
                with self.subTest(hand=hand, name=name), self.proofs():
                    self.posts.clear()
                    self.assertTrue(self.r._worn(self.ns(), e, "wake"), "the fixture's counts are spent")
                    self.put(e)
                    self.call(hand)
                    self.assertEqual((self.at()["state"], self.posts), ("queued", []))

    def test_unnumbered_handback_and_base_parks_wake_once(self):
        fixture.subprocess.run([fixture.sys.executable, str(self.q.common.tool("list-merge")), "install", str(self.repo)],
                               check=True, capture_output=True)
        for hand in (True, False):
            for name, e in (("build", self.handback()), ("finish", self.handback("stuck-key", kind="finish")),
                            ("base", self.job(park={"code": "merge-conflict", "wake": "merge-conflict"}))):
                with self.subTest(hand=hand, name=name), self.proofs():
                    e.pop("park_gen")
                    self.put(e)
                    self.call(hand)
                    now = self.at()
                    self.assertEqual(now["state"], "queued")
                    self.assertNotIn("park_gen", now, "no generation is invented")
                    self.assertEqual([r["n"] for r in now["redrive"]["tries"].values()], [1])

    def test_a_builder_rows_own_sweep_still_wakes_the_parks_it_alone_may_prove(self):
        source = self.t / "cfg/wharf-runs/builder-source"
        self.addCleanup(source.unlink, missing_ok=True)
        for builder in (True, False):
            for make in (self.ci_held, self.handback):
                with self.subTest(builder=builder, make=make.__name__), self.proofs():
                    e = make()
                    e["park"]["by"] = "laptop-gpt"
                    self.put(e)
                    if builder:
                        source.write_text("laptop\n")
                    else:
                        source.unlink(missing_ok=True)
                    with patch.object(self.q, "host_name", lambda: "laptop-gpt" if builder else "laptop"):
                        self.call(False)
                    if builder:
                        self.assertEqual(self.at()["state"], "queued", "its own pass never runs, so its loop does")
                        self.assertNotIn("redrive", self.at())
                    elif make == self.ci_held:
                        self.assertEqual(self.at()["state"], "parked", "a CI verdict is read by the host it parked on")

    def test_an_asks_words_keep_the_tip_its_proof_read_however_slow_the_send(self):
        real = self.r.tell_skipper
        def slow(*args, **kw):
            for seen in (self.r._EXISTING_SEEN, self.q._ORIGIN_SEEN):
                for key, (tip, at) in list(seen.items()):
                    seen[key] = (tip, at - 10 * self.r.FIRST_S)
            return real(*args, **kw)
        for hand in (True, False):
            self.posts.clear()
            e = self.handback(redrive={"tries": {self.live_sha + " store-unread": {"n": 3, "waits": 0, "at": 1}}})
            e["park"]["tip"] = "f" * 40
            self.put(e)
            with patch.object(self.r, "tell_skipper", slow):
                self.call(hand)
            self.assertEqual(len(self.posts), 1)
            self.assertIn("the pass tried it 3 times", self.posts[0]["text"])
            self.assertNotIn("48 h", self.posts[0]["text"])

    def test_ci_origin_moving_or_unread_during_the_final_verdict_keeps_the_park(self):
        for hand in (True, False):
            for changed in ("b" * 40, None):
                with self.subTest(hand=hand, origin=changed):
                    e = self.job(park={"code": "ci", "wake": "ci", "by": "laptop", "tip": self.live_sha})
                    self.put(e)
                    current, calls = [self.live_sha], []
                    def verdict(*args):
                        calls.append(1)
                        if len(calls) == 2:
                            current[0] = changed
                        return "success", "check"
                    with patch.object(self.q, "origin_tip", side_effect=lambda *a, **kw: current[0]), \
                            patch.object(self.q, "required_of", return_value=["check"]), \
                            patch.object(self.q.common, "check_state", verdict):
                        self.call(hand)
                    self.assertEqual(len(calls), 2, "origin changed during the final CI read")
                    now = self.at()
                    self.assertEqual((now["state"], now.get("park")), ("parked", e["park"]))
                    self.assertNotIn("redrive", now, "an invalidated CI proof spends no try")

    def test_each_handback_and_moved_finish_uses_its_original_reducer(self):
        for hand in (True, False):
            for code, wake in self.q.HANDBACK_WAKES.items():
                with self.subTest(hand=hand, code=code):
                    held_tip = "f" * 40 if code == "tip-held" else self.live_sha
                    self.put(self.job(kind="finish", park={"cls": self.q.HANDBACK_CLS, "code": code, "wake": wake,
                                                         "by": "laptop", "tip": held_tip}, tip=held_tip, died_n=1))
                    with patch.object(self.q, "lander_wake", return_value="its hold is gone"), \
                            patch.object(self.q, "store_wake", return_value="the answer store reads"):
                        self.call(hand)
                    e = self.at()
                    self.assertEqual(e["state"], "done" if code == "tip-held" else "queued")
                    self.assertEqual(e["actor"], "sweep")
                    if code == "tip-held":
                        self.assertEqual(e["proof"]["road"], "superseded")
                    else:
                        self.assertEqual((e["tip"], e["died_n"], e.get("woke_n")), (held_tip, 1, None))
                        self.assertNotIn("vendor_wake", e)
            self.put(self.job(park={"cls": self.q.HANDBACK_CLS, "code": "store-unread", "wake": "store-reads", "tip": "", "by": "laptop"}, tip=None))
            with patch.object(self.q, "store_wake", return_value="the answer store reads"):
                self.call(hand)
            self.assertEqual(self.at()["state"], "queued", "tipless build hand-back")

    def test_handback_failed_proof_and_peer_rules_keep_it(self):
        for hand in (True, False):
            for code, wake in self.q.HANDBACK_WAKES.items():
                self.put(self.job(kind="finish", park={"cls": self.q.HANDBACK_CLS, "code": code, "wake": wake,
                                                     "by": "buildbox", "tip": self.live_sha}, tip=self.live_sha))
                with patch.object(self.q, "lander_wake", return_value=None), patch.object(self.q, "store_wake", return_value=None):
                    self.call(hand)
                self.assertEqual(self.at()["state"], "parked", code)

    @contextlib.contextmanager
    def local_copy(self):
        with tempfile.TemporaryDirectory(dir=self.t) as td:
            repo = Path(td) / "shop"
            self._git(self.t, self.t / "gitconfig", "clone", "-q", str(self.repo), str(repo))
            self._git(repo, self.t / "gitconfig", "remote", "remove", "origin")
            self.assertTrue(self.q.no_origin(str(repo)))
            yield repo

    def test_local_only_listing_never_discovers_branches_before_its_guard(self):
        with self.local_copy() as repo:
            self.put(self.job(repo=str(repo), host="laptop", tip=None,
                              park={"cls": self.q.HANDBACK_CLS, "code": "store-unread", "wake": "store-reads", "by": "laptop"}))
            for held, budget in (("the studio brake holds", self.r.PASS_BUDGET), ("", 0)):
                with self.subTest(held=held, budget=budget), patch.object(self.r, "PASS_BUDGET", budget), \
                        patch.object(self.q, "no_origin", side_effect=AssertionError("listing discovered origin")) as origin, \
                        patch.object(self.q, "branch_tip", side_effect=AssertionError("listing discovered a branch")) as branch:
                    got = self.r.survey(self.ns(), self.clock[0], held=held)
                origin.assert_not_called()
                branch.assert_not_called()
                self.assertFalse(got["unread"], got)
                self.assertEqual(len(got["parks"]), 1, got)
                self.assertIn("its proof was not asked", got["parks"][0]["stays"])
                self.assertFalse(got["parks"][0]["proposal"])

    def test_local_only_listing_retains_the_row_when_guarded_discovery_fails(self):
        with self.local_copy() as repo:
            self.put(self.job(repo=str(repo), host="laptop", tip=None,
                              park={"cls": self.q.HANDBACK_CLS, "code": "store-unread", "wake": "store-reads", "by": "laptop"}))
            with patch.object(self.q, "branch_tip", side_effect=OSError("branch unread")) as branch:
                got = self.r.survey(self.ns(), self.clock[0])
            self.assertGreater(branch.call_count, 0, "an authorized proof tried discovery")
            self.assertFalse(got["unread"], got)
            self.assertEqual(len(got["parks"]), 1, got)
            self.assertIn("proof failed", got["parks"][0]["stays"])
            self.assertFalse(got["parks"][0]["proposal"])
            self.assertEqual(self.at()["state"], "parked")

    def test_listing_with_cold_identity_caches_never_probes_before_its_guard(self):
        lm = self.q.landed_mod()
        for local in (False, True):
            with self.local_copy() if local else contextlib.nullcontext(self.repo) as repo:
                self.put(self.job(repo=str(repo), host="laptop", tip=None,
                                  park={"cls": self.q.HANDBACK_CLS, "code": "store-unread", "wake": "store-reads"}))
                for held, budget in (("the studio brake holds", self.r.PASS_BUDGET), ("", 0)):
                    lm.remote_key.cache_clear()
                    lm.git_dir.cache_clear()
                    with self.subTest(local=local, held=held, budget=budget), patch.object(self.r, "PASS_BUDGET", budget), \
                            patch.dict(self.r._EXISTING_SEEN, {}, clear=True), patch.dict(self.q._ORIGIN_SEEN, {}, clear=True), \
                            patch.object(lm, "_git", wraps=lm._git) as landed_git, \
                            patch.object(self.q, "git_in", wraps=self.q.git_in) as queue_git:
                        got = self.r.survey(self.ns(), self.clock[0], held=held)
                    landed_git.assert_not_called()
                    repo_reads = [c for c in queue_git.call_args_list if str(c.args[0]) == str(repo)]
                    self.assertEqual(repo_reads, [], "a retained observation must not discover repository identity")
                    self.assertFalse(got["unread"], got)
                    self.assertEqual(len(got["parks"]), 1, got)
                    self.assertIn("its proof was not asked", got["parks"][0]["stays"])

    def test_handback_authority_changing_during_the_final_read_keeps_the_park(self):
        for hand in (True, False):
            for local in (False, True):
                for changed in ("b" * 40, None):
                    with self.subTest(hand=hand, local=local, changed=changed), \
                            self.local_copy() if local else contextlib.nullcontext(self.repo) as repo:
                        e = self.job(repo=str(repo), host="laptop", tip=None,
                                     park={"cls": self.q.HANDBACK_CLS, "code": "store-unread", "wake": "store-reads"})
                        self.put(e)
                        current, calls = [self.live_sha], []
                        def recovered(*args):
                            calls.append(1)
                            if len(calls) == 2:
                                current[0] = changed
                            return "the answer store reads"
                        source = "branch_tip" if local else "origin_tip"
                        with patch.object(self.q, source, side_effect=lambda *a, **kw: current[0]), \
                                patch.object(self.q, "store_wake", recovered):
                            self.call(hand)
                        self.assertEqual(len(calls), 2, "authority changed during the final recovery read")
                        now = self.at()
                        self.assertEqual((now["state"], now.get("park")), ("parked", e["park"]))
                        self.assertNotIn("redrive", now, "changed or unread authority spends no try")

    def test_local_only_descriptions_use_a_retained_proofs_tip_for_spend(self):
        with self.local_copy() as repo:
            e = self.job(repo=str(repo), host="laptop", tip=None,
                         park={"cls": self.q.HANDBACK_CLS, "code": "store-unread", "wake": "store-reads", "by": "laptop"},
                         redrive={"tries": {self.live_sha + " store-unread": {"n": 3, "waits": 0, "at": 1}}})
            self.assertEqual(self.r.existing_tip(self.ns(), e, "store-unread"), self.live_sha)
            with patch.object(self.q, "no_origin", side_effect=AssertionError("description discovered origin")), \
                    patch.object(self.q, "branch_tip", side_effect=AssertionError("description discovered a branch")):
                self.assertEqual(self.r.tries_tip(self.ns(), e, "store-unread"), self.live_sha)
                self.assertEqual(self.r.described(self.ns(), e, e["park"])["actor"], self.hc.SKIPPER)

    def test_local_only_handbacks_use_the_pinned_hosts_branch_without_origin(self):
        for hand in (True, False):
            for host in ("laptop", "buildbox", None):
                with self.subTest(hand=hand, host=host), self.local_copy() as repo:
                    self.put(self.job(repo=str(repo), host=host, tip=None,
                                      park={"cls": self.q.HANDBACK_CLS, "code": "store-unread", "wake": "store-reads", "by": "laptop", "tip": ""}))
                    with patch.object(self.q, "origin_tip", side_effect=AssertionError("a local-only park has no origin")), \
                            patch.object(self.q, "store_wake", return_value="the answer store reads") as proof:
                        self.call(hand)
                    e = self.at()
                    self.assertEqual(e["state"], "queued" if host == "laptop" else "parked")
                    self.assertEqual(proof.call_count, 2 if host == "laptop" else 0)
                    if host == "laptop":
                        self.assertEqual(e["host"], "laptop")
                        self.assertEqual(e["redrive"]["tries"][self.live_sha + " store-unread"]["n"], 1)

    def test_local_only_handback_rechecks_a_changed_local_branch_before_waking(self):
        for hand in (True, False):
            with self.subTest(hand=hand), self.local_copy() as repo:
                self.put(self.job(repo=str(repo), host="laptop", tip=None,
                                  park={"cls": self.q.HANDBACK_CLS, "code": "store-unread", "wake": "store-reads", "by": "laptop"}))
                calls = []
                def recovered(*args):
                    if not calls:
                        self._git(repo, self.t / "gitconfig", "commit", "--allow-empty", "-qm", "local branch moved")
                    calls.append(1)
                    return "the answer store reads"
                with patch.object(self.q, "store_wake", recovered):
                    self.call(hand)
                self.assertEqual(len(calls), 1, "a changed local tip invalidates even the first proof")
                self.assertEqual(self.at()["state"], "parked")
                self.assertNotIn("redrive", self.at(), "a changed local proof spends no try")

    def test_a_local_run_record_appearing_during_final_handback_proof_keeps_the_park(self):
        for hand in (True, False):
            with self.subTest(hand=hand):
                e = self.job(kind="finish", park={"cls": self.q.HANDBACK_CLS, "code": "stuck-key", "wake": "lander-reset", "by": "laptop"})
                key = self.q.key_of(str(self.repo), self.branch)
                self.put(e, keys=[key])
                record = self.q.logdir() / "run-seed-runs/s9-person.json"
                record.parent.mkdir(parents=True, exist_ok=True)
                calls = []
                def reset_key(*args, **kwargs):
                    calls.append(1)
                    if len(calls) == 2:
                        record.write_text(json.dumps({"session": "s9-person", "repo": str(self.repo), "branch": self.branch, "pid": fixture.LIVE}))
                    return "its stuck key was reset"
                try:
                    with patch.object(self.q, "lander_wake", reset_key):
                        self.call(hand)
                    self.assertEqual(len(calls), 2, "the run appeared during the final proof")
                    self.assertTrue(self.q.branch_live_here(key, self.q.records()))
                    now = self.at(key)
                    self.assertEqual(now["state"], "parked")
                    self.assertEqual((now["state"], now["park"]), ("parked", e["park"]))
                    self.assertNotIn("redrive", now, "a live fallback run prevents the wake without spending")
                finally:
                    record.unlink(missing_ok=True)

    def test_clean_base_pair_dry_has_no_driver_or_wake_cache_writes(self):
        tool = self.q.common.tool("list-merge")
        self.put(self.job(park={"code": "merge-conflict", "wake": "merge-conflict"}))
        config = self.repo / ".git/config"
        before = config.read_bytes()
        row = self.r.survey(self.ns(), self.clock[0])["parks"][0]
        self.assertIn("drivers", row["stays"])
        self.assertEqual(config.read_bytes(), before)
        # Install the real drivers in the fixture alone, as dispatch does before a start.
        fixture.subprocess.run([fixture.sys.executable, str(tool), "install", str(self.repo)], check=True, capture_output=True)
        before = config.read_bytes()
        files = [self.q.qdir() / name for name in ("base-wakes.json", "base-wakes-asked.json")]
        saved = [p.read_bytes() if p.exists() else None for p in files]
        self.assertTrue(self.r.survey(self.ns(), self.clock[0])["parks"][0]["proposal"].startswith("wake:"))
        self.assertEqual(config.read_bytes(), before)
        self.assertEqual([p.read_bytes() if p.exists() else None for p in files], saved)
        for hand in (True, False):
            self.put(self.job(park={"code": "merge-conflict", "wake": "merge-conflict"}))
            with patch.object(self.q, "base_wake", wraps=self.q.base_wake) as proof:
                self.call(hand)
                self.assertEqual(proof.call_count, 2)
            e = self.at()
            self.assertEqual((e["state"], e["woke_n"]), ("queued", 1))
            self.assertNotIn("woke", e)
            self.assertNotIn("vendor_wake", e)
            self.put(self.job(park={"code": "merge-conflict", "wake": "merge-conflict"}, base_woke=e["base_woke"]))
            self.call(hand)
            self.assertEqual(self.at()["state"], "parked", "one proof per origin pair")

    def test_final_base_authority_changing_during_the_merge_keeps_the_park(self):
        lm = self.q.landed_mod()
        git = lambda *args: self._git(self.origin, self.t / "gitconfig", *args)
        main = git("rev-parse", "refs/heads/main")
        other = git("commit-tree", self.live_sha + "^{tree}", "-p", self.live_sha, "-m", "another tip")
        fixture.subprocess.run([fixture.sys.executable, str(self.q.common.tool("list-merge")), "install", str(self.repo)],
                               check=True, capture_output=True)
        for hand in (True, False):
            for change in ("main", self.branch, "unread"):
                with self.subTest(hand=hand, change=change):
                    e = self.job(park={"code": "merge-conflict", "wake": "merge-conflict"})
                    self.put(e)
                    lm.forget_heads(str(self.repo), self.branch)
                    merge_reads, unread, real_git = [], [], lm._git
                    def read(repo, *args, **kw):
                        if args[0] == "ls-remote" and unread:
                            return fixture.subprocess.CompletedProcess(args, 1, "", "origin unread")
                        result = real_git(repo, *args, **kw)
                        if args[:2] == ("merge-tree", "--write-tree"):
                            merge_reads.append(1)
                            if len(merge_reads) == 2:
                                if change == "unread":
                                    unread.append(1)
                                else:
                                    git("update-ref", "refs/heads/" + change, other)
                        return result
                    try:
                        with patch.object(lm, "_git", read):
                            self.call(hand)
                        self.assertEqual(len(merge_reads), 2, "authority changed during the final merge read")
                        now = self.at()
                        self.assertEqual((now["state"], now.get("park")), ("parked", e["park"]))
                        self.assertNotIn("redrive", now, "an obsolete pair spends no try")
                    finally:
                        git("update-ref", "refs/heads/main", main)
                        git("update-ref", "refs/heads/" + self.branch, self.live_sha)
                        lm.forget_heads(str(self.repo), self.branch)

    def test_remedy_disabled_or_active_stays_and_unsupported_or_spent_asks_once(self):
        main = self._git(self.repo, self.t / "gitconfig", "rev-parse", "origin/main")
        for hand in (True, False):
            for code in ("merge", "sandbox"):
                for mode in ("disabled", "active", "unsupported", "spent", "old-main"):
                    self.posts.clear()
                    self.put(self.job(park={"code": code}, remedy={"code": code} if mode == "active" else None,
                                      remedies=[{"code": code, "main": "f" * 40 if mode == "old-main" else main,
                                                 "outcome": "held"}] if mode in ("spent", "old-main") else []))
                    with patch.object(self.hc, "REMEDY_READY", mode != "disabled"):
                        self.call(hand)
                        self.call(hand)
                    self.assertEqual(len(self.posts), int(mode not in ("disabled", "active")), (hand, code, mode))
                    self.assertEqual(self.at()["state"], "parked")

    def test_real_conflict_and_dry_listing_keep_both_wake_files(self):
        with tempfile.TemporaryDirectory(dir=self.t) as td:
            repo, origin = Path(td) / "repo", Path(td) / "origin.git"
            git = lambda *a: self._git(repo if repo.exists() else Path(td), self.t / "gitconfig", *a)
            git("init", "-q", "--bare", "-b", "main", str(origin))
            git("clone", "-q", str(origin), str(repo))
            (repo / "f").write_text("base\n")
            git("add", "f")
            git("commit", "-qm", "base")
            git("checkout", "-qb", self.branch)
            (repo / "f").write_text("branch\n")
            git("commit", "-qam", "branch")
            git("push", "-q", "origin", "HEAD:" + self.branch)
            git("checkout", "-q", "main")
            (repo / "f").write_text("main\n")
            git("commit", "-qam", "main")
            git("push", "-q", "origin", "HEAD:main")
            fixture.subprocess.run([fixture.sys.executable, str(self.q.common.tool("list-merge")), "install", str(repo)], check=True, capture_output=True)
            e = self.job(repo=str(repo), park={"code": "merge-conflict", "wake": "merge-conflict"})
            files = [self.q.qdir() / name for name in ("base-wakes.json", "base-wakes-asked.json")]
            saved = [p.read_bytes() if p.exists() else None for p in files]
            self.put(e)
            self.assertFalse(self.r.survey(self.ns(), self.clock[0])["parks"][0]["proposal"])
            self.assertEqual([p.read_bytes() if p.exists() else None for p in files], saved)
            for hand in (True, False):
                self.put(e)
                self.call(hand)
                self.assertEqual(self.at()["state"], "parked")

    def test_off_dry_legacy_wakes_and_a_changed_proof_before_commit(self):
        e = self.job(park={"code": "ci", "wake": "ci", "by": "laptop", "tip": self.live_sha})
        for mode in ("off", "dry"):
            (self.t / "cfg/wharf-runs/redrive").write_text(mode + "\n")
            for hand in (True, False):
                self.put(e)
                with patch.object(self.q, "ci_wake", return_value=("green", "CI green")):
                    self.call(hand, expected=3 if mode == "off" and hand else 0)
                self.assertEqual(self.at()["state"], "parked" if hand else "queued")
        (self.t / "cfg/wharf-runs/redrive").write_text("on\n")
        for hand in (True, False):
            self.put(e)
            with patch.object(self.q, "ci_wake", side_effect=[("green", "CI green"), None]):
                self.call(hand)
            self.assertEqual(self.at()["state"], "parked")
            self.assertNotIn("redrive", self.at(), "a stale proof spends nothing")

    def test_spent_current_tip_asks_once_and_peer_store_wake_keeps_the_host_skip(self):
        for hand in (True, False):
            self.posts.clear()
            self.put(self.job(park={"code": "ci", "wake": "ci", "by": "laptop", "tip": "f" * 40},
                              redrive={"tries": {self.live_sha + " ci": {"n": 3, "waits": 0, "at": 1}}}))
            self.call(hand)
            self.call(hand)
            self.assertEqual(len(self.posts), 1)
            self.assertIn("read its branch first", self.posts[0]["text"])
            self.assertIn("the pass tried it 3 times", self.posts[0]["text"])
            self.put(self.job(host=None, needs=[], park={"cls": self.q.HANDBACK_CLS, "code": "store-unread", "wake": "store-reads"}))
            with patch.object(self.q, "store_wake", return_value="the answer store reads"):
                self.call(hand)
            self.assertEqual(self.at()["state"], "queued")
            self.assertIn("buildbox", self.at()["refused_by"])

    def test_an_overdue_ci_park_is_asked_about_even_when_origin_does_not_read(self):
        for hand in (True, False):
            self.posts.clear()
            self.put(self.job(park={"code": "ci", "wake": "ci", "by": "laptop", "at": fixture.NOW - 49 * 3600}))
            with patch.object(self.q, "origin_tip", return_value=None):
                self.call(hand)
            self.assertEqual(len(self.posts), 1)
            self.assertEqual(self.at()["state"], "parked")
            self.assertEqual(self.at()["redrive_card"]["state"], "carded")


def load_tests(loader, tests, pattern):
    # S10 runs its own cases in test_queue.sh; inherit only its fixture here.
    return unittest.TestSuite(ExistingWakes(name) for name in loader.getTestCaseNames(ExistingWakes)
                              if name in ExistingWakes.__dict__)


if __name__ == "__main__":
    unittest.main()
