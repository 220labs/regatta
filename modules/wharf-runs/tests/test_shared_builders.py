"""The first builders-by-scope slice: every start road refuses `none`; puts can wait."""
import contextlib
import copy
import errno
import fnmatch
import io
import itertools
import json
import os
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

B, T = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
sys.path.insert(0, str(B.parents[1] / "regatta/tests"))
import own_config

own_config.own(T, "test_shared_builders.sh")
sys.path.insert(0, str(B))
sys.path.insert(0, str(B.parents[1] / "regatta/hooks"))
import common

q = common.load_source("shared_queue", str(B / "dispatch-queue"))
af = common.load_source("shared_finish", str(B / "autofinish-run"))
berth = common.load_source("shared_berth", str(B / "berth"))
scopes = common.load_source("shared_scopes", str(B.parents[1] / "wharf/bin/scopes"))
import vendorlib


class SharedBuilders(unittest.TestCase):
    def setUp(self):
        self.reg = {"repos": {"sealed/app": {}, "open": {}}, "scopes": {
            "umbrella": {"repos": ["open"], "berths": ["buildbox"]},
            "sealed": {"repos": ["sealed/app"], "confidential": True, "yard": "sealed-agent",
                       "berths": ["buildbox", "buildbox-gpt", "buildbox-agy", "buildbox-cc", "sealed-agent"]}}}
        self.path = Path(os.environ["CLAUDE_REPOS_JSON"])
        self.repo = common.PROJECTS / "sealed/app"
        self.repo.mkdir(parents=True, exist_ok=True)
        self.write()
        self.host = patch.object(common, "host_name", return_value="buildbox")
        self.host.start()
        self.addCleanup(self.host.stop)
        self.entry = {"repo": "sealed/app", "state": "queued", "host": "", "needs": [], "args": [],
                      "priority": "normal", "branch": "claude/laptop/2026-12-28-sample"}

    def write(self, value=...):
        if value is not ...:
            self.reg["scopes"]["sealed"]["shared_builders"] = value
        self.path.write_text(json.dumps(self.reg))

    def test_policy_matrix_and_all_builder_rows(self):
        self.assertIsNone(common.shared_builders_refusal(self.repo))
        for value in ("none", "all", "unknown", None, False, [], {}):
            self.write(value)
            for host in ("buildbox", "BUILDBOX", "buildbox-gpt", "buildbox-agy", "buildbox-cc"):
                with self.subTest(value=value, host=host):
                    self.assertEqual(common.shared_builders_refusal(self.repo, host), common.SHARED_BUILDERS_REFUSAL)
            self.assertIsNone(common.shared_builders_refusal(self.repo, "sealed-agent"))
            self.assertIsNone(common.shared_builders_refusal("open", "buildbox"))

    def test_every_matching_scope_and_absolute_worktree(self):
        self.reg["scopes"]["umbrella"]["repos"] = ["*"]
        self.write("none")
        self.assertEqual(common.shared_builders_refusal(self.repo), common.SHARED_BUILDERS_REFUSAL)
        self.reg["scopes"]["sealed"]["repos"] = [str(self.repo)]
        self.write()
        self.assertEqual(common.shared_builders_refusal(self.repo / ".claude/worktrees/task"), common.SHARED_BUILDERS_REFUSAL)

    def test_padded_own_yard_keeps_the_established_exemption(self):
        for yard in ("buildbox", " buildbox ", "\tBUILDBOX\n"):
            with self.subTest(yard=yard):
                self.reg["scopes"]["sealed"]["yard"] = yard
                self.write("none")
                self.assertEqual(common.scope_yard("sealed").lower(), "buildbox")
                self.assertEqual(common.scope_yard_allowed("sealed", "buildbox", reg=self.reg), (True, None))
                for host in ("buildbox", "buildbox-gpt", "buildbox-agy", "buildbox-cc"):
                    self.assertIsNone(common.shared_builders_refusal(self.repo, host))
                    self.assertIsNone(q.shared_builders_fence(self.entry, host))

    def test_confidential_local_fallback_counts_as_shared_placement(self):
        self.reg["repos"]["other/app"] = {}
        sealed = dict(self.reg["scopes"]["sealed"], berths=["buildbox"], shared_builders="none")
        cases = (({}, None, ["buildbox"]), ({"hosts": ["laptop"]}, None, ["laptop"]),
                 ({"hosts": []}, None, []), ({}, ["laptop"], []), ({}, ["buildbox"], ["buildbox"]))
        with patch.object(common, "host_name", return_value="laptop"), \
                patch.object(q, "host_name", return_value="laptop"), \
                patch.object(q, "repo_check_needs", return_value=([], None)):
            for spec, umbrella, other_hosts in cases:
                with self.subTest(spec=spec, umbrella=umbrella):
                    self.reg["repos"]["other/app"] = spec
                    self.reg["scopes"] = {"sealed": sealed, "other": {"repos": ["other/app"], "confidential": True}}
                    if umbrella is not None:
                        self.reg["scopes"]["umbrella"] = {"repos": ["other/app"], "berths": umbrella}
                    self.write()
                    self.assertEqual(berth.candidates(self.repo, "buildbox")[0], ["buildbox"])
                    self.assertEqual(berth.candidates("other/app", "buildbox")[0], other_hosts)
                    why = common.SHARED_BUILDERS_REFUSAL if "buildbox" in other_hosts else None
                    self.assertEqual(common.shared_builders_refusal(self.repo, "buildbox"), why)
                    self.assertEqual(q.eligibility(self.entry, "buildbox", {}), why)
                    self.assertIsNone(q.eligibility(self.entry, "buildbox", {}, placing=True))

    def test_vendor_roles_with_an_installed_core_before_shared_builders(self):
        legacy = SimpleNamespace(**{k: v for k, v in vars(common).items()
                                   if k not in {"shared_builders_refusal", "shared_builders_problem", "SHARED_BUILDERS_REFUSAL"}})
        with patch.object(vendorlib, "common", legacy):
            with patch.object(vendorlib, "features_here", return_value={"codex"}), \
                    patch.object(vendorlib, "login_env", side_effect=lambda *a: contextlib.nullcontext()), \
                    patch.object(vendorlib, "limits_gate", return_value=None):
                self.assertEqual(vendorlib.reviewer_cli("codex", self.repo), "codex")
                # Another scope's key does not take the no-key road away from this repo.
                self.reg["scopes"]["unrelated"] = {"repos": ["unrelated/app"], "confidential": True, "shared_builders": "none"}
                self.write()
                self.assertEqual(vendorlib.reviewer_cli("codex", self.repo), "codex")
            with patch.object(vendorlib.buildercoin, "role_gate", side_effect=AssertionError("picked before policy")):
                for value in ("none", "all", "unknown", None):
                    self.write(value)
                    for check in (lambda: vendorlib.reviewer_cli("codex", self.repo),
                                  lambda: vendorlib.fence(self.repo, "codex")):
                        with self.subTest(value=value), self.assertRaisesRegex(vendorlib.HostNotReady, "shared_builders.*installed regatta core"):
                            check()
                    with self.assertRaisesRegex(vendorlib.HostNotReady, "shared_builders.*installed regatta core"):
                        with vendorlib.login_env("codex", self.repo):
                            self.fail("configured policy reached login selection on an older core")
                self.reg["scopes"]["sealed"]["confidential"] = "invalid"
                self.write("none")
                with self.assertRaisesRegex(vendorlib.HostNotReady, "shared_builders.*installed regatta core"):
                    vendorlib.reviewer_cli("codex", self.repo)
                self.path.write_text('{"scopes":')
                with self.assertRaisesRegex(vendorlib.HostNotReady, "shared_builders.*registry does not read"):
                    vendorlib.reviewer_cli("codex", self.repo)

    def test_placement_with_an_installed_core_before_shared_builders(self):
        legacy = SimpleNamespace(**{k: v for k, v in vars(common).items()
                                   if k not in {"shared_builders_refusal", "shared_builders_problem", "SHARED_BUILDERS_REFUSAL"}})
        tree = SimpleNamespace(primary=str(self.repo))
        with patch.object(q, "common", legacy), patch.object(af, "common", legacy), \
                patch.object(berth, "common", legacy), patch.object(q, "host_name", return_value="laptop"), \
                patch.object(q, "repo_check_needs", return_value=([], None)), \
                patch.object(af, "checked_lander_entry", return_value=(None, None)), \
                patch.object(af, "self_host", return_value="buildbox"):
            # A key on a different scope does not activate policy for this repo.
            self.reg["scopes"]["unrelated"] = {"repos": ["unrelated/app"], "confidential": True, "shared_builders": "none"}
            self.write()
            self.assertIsNone(q.eligibility(self.entry, "buildbox", {}))
            self.assertIsNone(af.tree_refusal(tree, None, by="typed"))
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(berth.main([str(self.repo), "--shared-builders", "buildbox"]), 0)
            self.assertEqual(out.getvalue(), "")
            for value in ("none", "all", "unknown", None, False, [], {}):
                self.write(value)
                with self.subTest(value=value):
                    self.assertIn("shared_builders cannot be judged", q.eligibility(self.entry, "buildbox", {}))
                    self.assertIn("installed regatta core", str(af.tree_refusal(tree, None, by="typed")))
                    with contextlib.redirect_stdout(io.StringIO()) as out:
                        self.assertEqual(berth.main([str(self.repo), "--shared-builders", "buildbox"]), 3)
                    self.assertIn("installed regatta core", out.getvalue())
            self.path.write_text('{"scopes":')
            self.assertEqual(q.eligibility(self.entry, "buildbox", {}), q.UNREAD_WHY)
            self.assertEqual(q.shared_builders_fence(self.entry, "buildbox"), q.UNREAD_WHY)
            self.assertIn("registry does not read", str(af.tree_refusal(tree, None, by="typed")))

    def test_scope_validation_with_an_installed_core_before_shared_builders(self):
        legacy = SimpleNamespace(**{k: v for k, v in vars(common).items() if k != "shared_builders_problem"})
        repos = {"sealed/app": {}}
        rows = {"sealed": {"repos": ["sealed/app"], "file": "sealed.code-workspace", "confidential": True}}
        with patch.object(scopes, "common", legacy):
            self.assertEqual(scopes.faults(repos, rows), [])
            raw = json.dumps({"repos": repos, "scopes": rows})
            new, _ = scopes.flag_edit(raw, "sealed", confidential=False)
            self.assertIsNot(json.loads(new)["scopes"]["sealed"].get("confidential"), True)
            for value in ("none", "all", "unknown", None, False, [], {}):
                rows["sealed"]["shared_builders"] = value
                with self.subTest(value=value):
                    self.assertEqual(len(scopes.faults(repos, rows)), 1)
                    self.assertIn("shared_builders cannot be judged", scopes.faults(repos, rows)[0])
                    raw = json.dumps({"repos": repos, "scopes": rows})
                    with self.assertRaisesRegex(ValueError, "installed regatta core"):
                        scopes.flag_edit(raw, "sealed", confidential=False)
                    new, _ = scopes.flag_edit(raw, "sealed", drop_shared_builders=True)
                    self.assertNotIn("shared_builders", json.loads(new)["scopes"]["sealed"])
            with self.assertRaisesRegex(ValueError, "installed regatta core"):
                scopes.flag_edit(new, "sealed", shared_builders="none")

    def test_unregistered_glob_members_count_as_shared_placement(self):
        self.reg["repos"]["other/anchor"] = {"hosts": []}
        self.reg["repos"]["other/short"] = {"hosts": []}
        self.reg["scopes"]["umbrella"] = {"repos": ["other/anchor", "other/*"], "berths": ["buildbox"]}
        # A pattern used as a representative key would match this narrower glob and hide other/app.
        self.reg["scopes"]["short"] = {"repos": ["other/short", "other/?"], "berths": []}
        self.write("none")
        with patch.object(q, "host_name", return_value="laptop"), \
                patch.object(q, "repo_check_needs", return_value=([], None)):
            for registered in (False, True):
                if registered:
                    self.reg["repos"]["other/app"] = {}
                self.write()
                with self.subTest(registered=registered):
                    self.assertEqual(berth.candidates(self.repo, "buildbox")[0], ["buildbox", "buildbox-gpt", "buildbox-agy", "buildbox-cc", "sealed-agent"])
                    self.assertEqual(berth.candidates("other/app", "buildbox")[0], ["buildbox"])
                    self.assertEqual(common.shared_builders_refusal(self.repo, "buildbox"), common.SHARED_BUILDERS_REFUSAL)
                    self.assertEqual(q.eligibility(self.entry, "buildbox", {}), common.SHARED_BUILDERS_REFUSAL)
            for berths in ([], ["laptop"]):
                self.reg["scopes"]["umbrella"]["berths"] = berths
                self.write()
                self.assertNotIn("buildbox", berth.candidates("other/app", "buildbox")[0])
                self.assertIsNone(common.shared_builders_refusal(self.repo, "buildbox"))
                self.assertIsNone(q.eligibility(self.entry, "buildbox", {}))

    def test_disjoint_glob_berths_leave_an_exclusive_host_usable(self):
        self.reg = {"repos": {"sealed/app": {}, "other-anchor": {"hosts": []}, "restrict-anchor": {"hosts": ["laptop"]}}, "scopes": {
            "sealed": {"repos": ["sealed/app"], "file": "sealed.code-workspace", "confidential": True,
                       "shared_builders": "none", "berths": ["buildbox"]},
            "other": {"repos": ["other-anchor", "other/*"], "file": "other.code-workspace", "berths": ["buildbox"]},
            "restrict": {"repos": ["restrict-anchor", "other/*"], "file": "restrict.code-workspace", "berths": ["laptop"]}}}
        self.write()
        self.assertEqual(scopes.faults(self.reg["repos"], self.reg["scopes"]), [])
        self.assertEqual(berth.candidates(self.repo, "buildbox")[0], ["buildbox"])
        self.assertEqual(berth.candidates("other-anchor", "buildbox")[0], [])
        self.assertEqual(berth.candidates("restrict-anchor", "buildbox")[0], ["laptop"])
        for pattern, berths, expected in (("other/*", ["laptop"], None), ("other/*", [], None),
                                           ("other/*", ["buildbox-gpt"], None),
                                           (str(common.PROJECTS / "other/*"), ["laptop"], None),
                                           ("other/?", ["laptop"], common.SHARED_BUILDERS_REFUSAL),
                                           ("other/*", ["buildbox"], common.SHARED_BUILDERS_REFUSAL)):
            self.reg["scopes"]["restrict"].update(repos=["restrict-anchor", pattern], berths=berths)
            self.write()
            with self.subTest(pattern=pattern, berths=berths), \
                    patch.object(q, "host_name", return_value="laptop"), \
                    patch.object(q, "repo_check_needs", return_value=([], None)):
                self.assertEqual(berth.candidates("other-anchor", "buildbox")[0], [])
                self.assertEqual(berth.candidates("other/app", "buildbox")[0],
                                 ["buildbox"] if expected else [])
                self.assertEqual(common.shared_builders_refusal(self.repo, "buildbox"), expected)
                self.assertEqual(q.eligibility(self.entry, "buildbox", {}), expected)
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(berth.main([str(self.repo), "--shared-builders", "buildbox"]), 3 if expected else 0)
                self.assertEqual(out.getvalue().strip(), expected or "")

    def test_glob_coverage_uses_the_union_of_intersecting_restrictions(self):
        self.reg["repos"]["other-anchor"] = {"hosts": []}
        self.reg["scopes"]["umbrella"] = {"repos": ["other-anchor", "other/[ab]*"], "berths": ["buildbox"]}
        for letter in "ab":
            self.reg["scopes"]["restrict-" + letter] = {"repos": ["other/" + letter + "*"], "berths": ["laptop"]}
        self.write("none")
        self.assertIsNone(common.shared_builders_refusal(self.repo, "buildbox"))
        self.reg["scopes"].pop("restrict-b")
        self.write()
        self.assertEqual(berth.candidates("other/beyond", "buildbox")[0], ["buildbox"])
        self.assertEqual(common.shared_builders_refusal(self.repo, "buildbox"), common.SHARED_BUILDERS_REFUSAL)

    def test_glob_coverage_matches_fnmatch_on_finite_languages(self):
        # These included patterns have only two single-character tokens, so this is their
        # complete language. The excluded patterns may contain stars, negations and ranges.
        words = ["".join(w) for w in itertools.product("ab[]", repeat=2)]
        masks = ["a*", "*b", "[!a]?", "?[a-b]", "[[]*", "*[]]", "*", ""]
        for parts in itertools.product(("a", "b", "[ab]", "[a-b]", "[[]", "[]]"), repeat=2):
            pattern = "".join(parts)
            for blocked in itertools.combinations(masks, 2):
                expected = any(fnmatch.fnmatchcase(w, pattern) and not any(fnmatch.fnmatchcase(w, p) for p in blocked)
                               for w in words)
                self.assertEqual(common._glob_uncovered(pattern, blocked), expected, (pattern, blocked))
        self.assertFalse(common._glob_uncovered("other/*", ["other/", "other/?", "other/??*"]))
        self.assertTrue(common._glob_uncovered("other/*", ["other/", "other/?"]))
        self.assertFalse(common._glob_uncovered("other/*", ["other/*"]))
        try:   # a reversed range matches nothing on a newer Python; on 3.9 it cannot be judged, so it counts as shared
            shared = fnmatch.fnmatchcase("a", "[b-a]")
        except re.error:
            shared = True
        self.assertEqual(common._glob_uncovered("[b-a]", []), shared)
        self.assertTrue(common._glob_uncovered("*", ["[b-a]"]))

    def test_other_scope_builder_row_and_builder_node_inventory(self):
        self.reg["scopes"]["umbrella"]["berths"] = ["buildbox-gpt"]
        self.write("none")
        self.assertEqual(common.shared_builders_refusal(self.repo, "buildbox-agy"), common.SHARED_BUILDERS_REFUSAL)
        del self.reg["scopes"]["umbrella"]
        self.write()
        node = common.CONFIG / "wharf-runs/node/scope"
        node.parent.mkdir(parents=True, exist_ok=True)
        node.write_text("")
        try:
            with patch.object(common, "host_name", return_value="buildbox-gpt"):
                self.assertEqual(common.shared_builders_refusal(self.repo), common.SHARED_BUILDERS_REFUSAL)
        finally:
            node.unlink()

    def test_known_shared_node_and_unread_node_metadata(self):
        del self.reg["scopes"]["umbrella"]
        self.write("none")
        snap = ({"buildbox": None}, None, {}, {"buildbox"}, {}, {}, {})
        with patch.object(common, "_nodes_snapshot", return_value=snap):
            self.assertEqual(common.shared_builders_refusal(self.repo), common.SHARED_BUILDERS_REFUSAL)
        # Older renders have clones but no scope key: a node the inventory binds to no scope is shared too.
        snap = ({"buildbox": None}, None, {}, set(), {}, {}, {})
        with patch.object(common, "_nodes_snapshot", return_value=snap):
            self.assertEqual(common.shared_builders_refusal(self.repo), common.SHARED_BUILDERS_REFUSAL)
        snap = ({}, "unread", {}, set(), {}, {}, {"node": "unread"})
        with patch.object(common, "_nodes_snapshot", return_value=snap):
            self.assertEqual(common.shared_builders_refusal(self.repo), common.SHARED_BUILDERS_REFUSAL)
        # Its own yard stays outside this policy even where metadata cannot be read.
        self.reg["scopes"]["sealed"]["yard"] = "buildbox"
        self.write()
        self.assertIsNone(common.shared_builders_refusal(self.repo))

    def test_local_node_evidence_survives_an_unreadable_peer_folder(self):
        del self.reg["scopes"]["umbrella"]
        self.reg["scopes"]["sealed"].pop("yard")
        node = common.CONFIG / "wharf-runs/node/scope"
        node.parent.mkdir(parents=True, exist_ok=True)
        self.addCleanup(node.unlink)
        peer = common.CONFIG / "wharf-runs/nodes/unread-peer"
        peer.mkdir(parents=True)
        self.addCleanup(peer.rmdir)
        stat = os.stat

        def denied(path, *args, **kwargs):
            if os.fspath(path) == str(peer):
                raise PermissionError(errno.EACCES, "fixture peer denied", str(peer))
            return stat(path, *args, **kwargs)

        with patch.object(common.os, "stat", side_effect=denied), \
                patch.object(q, "host_name", return_value="buildbox"), \
                patch.object(q, "repo_check_needs", return_value=([], None)):
            for owner, yard in (("", None), ("sealed", None), ("", " buildbox ")):
                node.write_text(owner)
                if yard is None:
                    self.reg["scopes"]["sealed"].pop("yard", None)
                else:
                    self.reg["scopes"]["sealed"]["yard"] = yard
                for value in (..., "none", "all", "unknown", None):
                    self.reg["scopes"]["sealed"].pop("shared_builders", None)
                    self.write(value)
                    peers, why, _, shared, scoped, _, errors = common._nodes_snapshot(self.reg, me="buildbox")
                    self.assertEqual((peers, shared, scoped), ({}, set(), {}))
                    self.assertIn("fixture peer denied", why)
                    self.assertIsNone(errors["node"])
                    self.assertEqual(errors["local_peers"], {"buildbox": owner or None})
                    self.assertEqual(errors["local_scoped"], {"buildbox": owner} if owner else {})
                    refusal = common.SHARED_BUILDERS_REFUSAL if value is not ... and not owner and not yard else None
                    for host in ("buildbox", "buildbox-gpt", "buildbox-agy", "buildbox-cc"):
                        with self.subTest(owner=owner, yard=yard, value=value, host=host):
                            self.assertEqual(common.shared_builders_refusal(self.repo, host), refusal)
                            self.assertEqual(q.eligibility(self.entry, host, {}), refusal)
                            with contextlib.redirect_stdout(io.StringIO()) as out:
                                self.assertEqual(berth.main([str(self.repo), "--shared-builders", host]), 3 if refusal else 0)
                            self.assertEqual(out.getvalue().strip(), refusal or "")

    def test_writer_layout_dry_run_removal_and_refusals(self):
        before = self.path.read_text()
        lines = scopes.set_flags(self.path, "sealed", shared_builders="none", dry=True)
        self.assertIn("would write", lines[0])
        self.assertEqual(self.path.read_text(), before)
        scopes.set_flags(self.path, "sealed", shared_builders="none")
        self.assertEqual(json.loads(self.path.read_text())["scopes"]["sealed"]["shared_builders"], "none")
        kept, _ = scopes.flag_edit(self.path.read_text(), "sealed", login="acct-seat")
        self.assertEqual(json.loads(kept)["scopes"]["sealed"]["shared_builders"], "none")
        for opts in ({"shared_builders": "all"}, {"shared_builders": "unknown"},
                     {"shared_builders": "none", "drop_shared_builders": True}, {"confidential": False}):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                scopes.flag_edit(self.path.read_text(), "sealed", **opts)
        with self.assertRaises(ValueError):
            scopes.flag_edit(before, "umbrella", shared_builders="none")
        scopes.set_flags(self.path, "sealed", drop_shared_builders=True)
        self.assertEqual(self.path.read_text(), before)
        for args in (("--shared-builders",), ("--shared-builders", "all"),
                     ("--shared-builders", "none", "--shared-builders", "none"),
                     ("--shared-builders", "none", "--no-shared-builders")):
            result = subprocess.run([sys.executable, str(B.parents[1] / "wharf/bin/scopes"), "set", "sealed", *args],
                                    capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertEqual(self.path.read_text(), before)

    def test_a_large_registry_leaves_a_closed_berth_exclusive(self):
        self.reg["scopes"]["umbrella"] = {"repos": ["group/anchor", "group/*"], "berths": ["laptop"]}
        self.reg["repos"] = {"sealed/app": {}, "group/anchor": {}, **{"group/member-%03d" % n: {} for n in range(150)}}
        self.write("none")
        self.assertIsNone(common.shared_builders_refusal(self.repo, "buildbox"))
        self.reg["scopes"]["umbrella"]["berths"] = ["laptop", "buildbox"]
        self.write()
        self.assertEqual(common.shared_builders_refusal(self.repo, "buildbox"), common.SHARED_BUILDERS_REFUSAL)

    def test_a_repo_two_scopes_list_is_no_other_work(self):
        self.reg["repos"]["sealed/lib"] = {}
        self.reg["scopes"]["sealed"]["repos"] = ["sealed/app", "sealed/*"]
        for listed in (["sealed/app"], ["open", "sealed/app"], ["sealed/*"]):
            self.reg["scopes"]["umbrella"] = {"repos": listed}
            self.reg["repos"]["open"] = {"hosts": ["laptop"]}
            self.write("none")
            with self.subTest(listed=listed):
                self.assertIsNone(common.shared_builders_refusal(self.repo, "buildbox"))
        self.reg["repos"]["open"] = {"hosts": ["buildbox"]}
        self.reg["scopes"]["umbrella"] = {"repos": ["open", "sealed/app"]}
        self.write()
        self.assertEqual(common.shared_builders_refusal(self.repo, "buildbox"), common.SHARED_BUILDERS_REFUSAL)

    def test_berth_picks_a_host_the_policy_allows(self):
        fit = {"answered": True, "load": 0.1, "cores": 8, "busy": 0, "max": 2}
        with patch.object(berth, "here", return_value="buildbox"), patch.object(berth, "sample_here", return_value=fit), \
                patch.object(berth, "sample_peer", return_value=fit) as peer:
            self.assertEqual(berth.berth(str(self.repo), write_log=False)["pick"], "buildbox")
            self.write("none")
            row = berth.berth(str(self.repo), write_log=False)
            self.assertEqual((row["pick"], row["candidates"]), ("sealed-agent", ["sealed-agent"]))
            self.assertIn("left out: buildbox", row["reason"])
            self.reg["scopes"]["sealed"]["berths"] = ["buildbox"]
            self.write()
            peer.reset_mock()
            row = berth.berth(str(self.repo), write_log=False)
            self.assertIsNone(row["pick"])
            self.assertIn(common.SHARED_BUILDERS_REFUSAL, row["reason"])
            self.assertFalse(peer.called)
            # what the queue reads to say where work may wait keeps every berth
            self.assertEqual(berth.candidates(self.repo, "buildbox")[0], ["buildbox"])

    def test_a_registry_torn_between_reads_is_no_verdict(self):
        for value in (..., "none"):
            self.write(value)
            good = common.read_registry()
            with self.subTest(value=value), patch.object(q, "host_name", return_value="laptop"), \
                    patch.object(q, "repo_check_needs", return_value=([], None)), \
                    patch.object(common, "read_registry", side_effect=[good, (None, "torn")]):
                self.assertEqual(q.eligibility(self.entry, "buildbox", {}), q.UNREAD_WHY)

    def test_claims_queue_placement_and_finishes(self):
        for value in (..., "none", "all", "unknown", None):
            self.write(value)
            expected = None if value is ... else common.SHARED_BUILDERS_REFUSAL
            for kind in (None, q.FINISH):
                for host in ("buildbox", "buildbox-gpt", "buildbox-agy", "buildbox-cc"):
                    e = dict(self.entry, kind=kind)
                    with self.subTest(value=value, kind=kind, host=host), \
                            patch.object(q, "host_name", return_value="laptop"), \
                            patch.object(q, "repo_check_needs", return_value=([], None)):
                        self.assertEqual(q.eligibility(e, host, {}), expected)
                        self.assertIsNone(q.eligibility(e, host, {}, placing=True))
                        if expected:
                            self.assertEqual(q.claimable(e, host), expected)

    def test_policy_wait_never_parks_and_clears_old_clock(self):
        self.write("none")
        e = dict(self.entry, job_id="job-fixture", id="entry-fixture", queued_at=1, nohost_since=1)
        store = SimpleNamespace()
        with patch.object(q, "fleet_hosts", return_value=["buildbox"]), \
                patch.object(q, "scope_of_store", return_value=None), \
                patch.object(q, "features", return_value={}):
            op = q.unclaimed_sweep_op(store, "sample", e, "buildbox", 10**7,
                                      common.SHARED_BUILDERS_REFUSAL, False, {}, set())
            self.assertEqual(op["fields"], {"nohost_since": None})
            e.pop("nohost_since")
            self.assertIsNone(q.unclaimed_sweep_op(store, "sample", e, "buildbox", 10**7,
                                                  common.SHARED_BUILDERS_REFUSAL, False, {}, set()))

    def test_independent_refusals_still_expire_with_a_shared_berth(self):
        self.write("none")
        base = dict(self.entry, job_id="job-fixture", id="entry-fixture", queued_at=1, nohost_since=1)
        cases = [
            (dict(base, host="sealed-agent", needs=["gpu-rack"]), ["sealed-agent", "buildbox"], set(), ""),
            (dict(base, needs=["gpu-rack"]), ["buildbox"], set(), ""),
            (base, ["buildbox"], {"buildbox"}, ""),
            (base, ["buildbox"], set(), "writes"),
        ]
        for entry, hosts, retired, mode in cases:
            with self.subTest(entry=entry, retired=retired, mode=mode), \
                    patch.object(q, "fleet_hosts", return_value=hosts), \
                    patch.object(q, "scope_of_store", return_value=None), \
                    patch.object(q, "features", return_value={}), \
                    patch.object(q, "host_name", return_value="laptop"), \
                    patch.object(q, "repo_check_needs", return_value=([], None)), \
                    patch.object(q, "named_mode", return_value=mode):
                op = q.unclaimed_sweep_op(SimpleNamespace(), "sample", entry, "laptop", 10**7,
                                          "no clone here", False, {}, retired)
                self.assertEqual(op["fields"]["park"]["code"], "unclaimed")
        # A stale fleet host outside the repo's placement is also no policy-only wait.
        self.reg["scopes"]["sealed"]["berths"] = ["sealed-agent"]
        self.write()
        with patch.object(q, "berth_candidates", return_value=(["sealed-agent"], {})):
            self.assertFalse(q.shared_builders_wait(base, "buildbox", {}, set()))

    def test_floor_and_diverged_holds_still_clear_the_unclaimed_clock(self):
        for floor, pinned in (("held: landing floor", ""), (None, "diverged work: fixture")):
            entry = dict(self.entry, job_id="floor-job", nohost_since=1, queued_at=1, pinned_why=pinned)
            with patch.object(q, "features", return_value={}), patch.object(q, "fleet_hosts", return_value=[]), \
                    patch.object(q, "scope_of_store", return_value=None), patch.object(q, "floor_refusal", return_value=floor):
                op = q.unclaimed_sweep_op(SimpleNamespace(), "floor-entry", entry, "laptop", 10**7, None, False, {}, set())
            self.assertEqual(op["fields"], {"nohost_since": None})

    def test_finish_spec_reaches_the_origin_gate_from_a_refused_shared_host(self):
        args = SimpleNamespace(launcher="", session=None, queue=False, sent=False, by="handed", road=None, dry=False)
        tree = SimpleNamespace(primary=str(self.repo), path=str(self.repo))
        with patch.object(af, "self_host", return_value="buildbox"), \
                patch.object(af, "read_state", return_value=None), \
                patch.object(af, "checked_lander_entry", return_value=(None, None)), \
                patch.object(af, "lock_refusal", return_value=None), patch.object(af, "store_refusal", return_value=None), \
                patch.object(af, "tip_gate", return_value="stop before publication") as tip, \
                patch.object(af, "refuse_tip", return_value=17), patch.object(af, "refuse", return_value=3) as refuse:
            for value in (..., "none", "all", "unknown", None):
                self.reg["scopes"]["sealed"].pop("shared_builders", None)
                self.write(value)
                for spec in (False, True):
                    args.finish_spec = spec
                    tip.reset_mock()
                    with self.subTest(value=value, spec=spec):
                        allowed = spec or value is ...
                        self.assertEqual(af.start(tree, args), 17 if allowed else 3)
                        self.assertEqual(tip.called, allowed)
                        if not allowed:
                            self.assertEqual(str(refuse.call_args.args[2]), common.SHARED_BUILDERS_REFUSAL)
            # A transferable spec still meets every independent tree refusal.
            args.finish_spec = True
            with patch.object(af, "checked_lander_entry", return_value=(None, "independent landing hold")):
                tip.reset_mock()
                self.assertEqual(af.start(tree, args), 3)
                self.assertFalse(tip.called)
                self.assertEqual(refuse.call_args.args[2], "independent landing hold")

    def test_an_unpinned_landing_is_put_and_never_started_on_a_refused_host(self):
        self.write("none")
        tree = SimpleNamespace(primary=str(self.repo), path=str(self.repo), branch="b", tip="a" * 40)
        args = SimpleNamespace(queue=False, by="typed", dry=False)
        with patch.object(af, "self_host", return_value="buildbox"), \
                patch.object(af, "checked_lander_entry", return_value=(None, None)), \
                patch.object(af, "refusal", return_value=None):
            for by in ("typed", "handed", "chain", "lander"):
                with self.subTest(by=by):
                    tree.policy_put = None
                    self.assertIsNone(af.tree_refusal(tree, None, by=by, placing=lambda: True))
                    self.assertEqual(tree.policy_put, common.SHARED_BUILDERS_REFUSAL)
                    self.assertEqual(str(af.tree_refusal(tree, None, by=by, placing=lambda: False)), common.SHARED_BUILDERS_REFUSAL)
                    self.assertEqual(str(af.tree_refusal(tree, None, by=by)), common.SHARED_BUILDERS_REFUSAL)
        # start() asks the queue home only for an unclaimed start, and the policy only where the key refuses
        for home, queued, want in ((True, False, 17), (False, False, 3), (True, True, 3)):
            args = SimpleNamespace(launcher="", session=None, queue=queued, sent=False, by="handed", road=None, dry=False,
                                   finish_spec=False, job="j", queued_tip=None)
            with self.subTest(home=home, queued=queued), patch.object(af, "self_host", return_value="buildbox"), \
                    patch.object(af, "read_state", return_value=None), patch.object(af, "queue_home", return_value=home), \
                    patch.object(af, "checked_lander_entry", return_value=(None, None)), \
                    patch.object(af, "lock_refusal", return_value=None), patch.object(af, "store_refusal", return_value=None), \
                    patch.object(af, "tip_gate", return_value="stop before the put"), \
                    patch.object(af, "refuse_tip", return_value=17), patch.object(af, "refuse", return_value=3):
                self.assertEqual(af.start(tree, args), want)

    def test_lander_put_transfers_or_queues_a_policy_wait_without_spending_retries(self):
        tip, key = "a" * 40, "sealed--sample"
        rights = {"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "buildbox"}
        spec = {"tip": tip, "origin_has_tip": True, "finish": rights, "meta": {"host": "", "prefer": "buildbox"}}
        for hosts, held in ((["buildbox", "sealed-agent"], None), (["buildbox"], None),
                            (["buildbox", "sealed-agent"], "uncommitted fixture work")):
            for value in ("none", "all", "unknown", None):
                self.write(value)
                entries = {key: dict(self.entry, id="built-entry", job_id="built-job", lease_n=1,
                                    state=q.PARKED, tip=tip, history=[{"outcome": "built", "kind": "build:claude", "n": 1}],
                                    park={"code": "land", "cls": q.LAND_CLS, "wake": q.LAND_WAKE,
                                          "by": "buildbox", "at": 100})}
                before = copy.deepcopy(entries[key])
                store = SimpleNamespace(name="memory", offline=None,
                                        do=lambda ops, *a, **kw: [q.apply_op(entries, op)[1] for op in ops])
                with self.subTest(hosts=hosts, held=held, value=value), \
                        patch.object(q, "lander_waits", return_value=None), patch.object(q, "lander_declines", return_value=None), \
                        patch.object(q, "lander_put", return_value=(0, "judged", spec)), \
                        patch.object(q, "held_here", return_value=held), patch.object(q, "fleet_hosts", return_value=hosts), \
                        patch.object(q, "host_name", return_value="laptop"), patch.object(q, "features", return_value={}), \
                        patch.object(q, "repo_check_needs", return_value=([], None)), patch.object(q, "builtin_met", return_value=True), \
                        patch.object(q, "finish_feature_refusal", return_value=None), patch.object(q, "doc_priority", return_value=None), \
                        patch.object(q, "scope_of_store", return_value=None), patch.object(q, "event"), \
                        contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(q.land_put_step(store, key, before, "buildbox", 10000), (0, "queued: its landing"), entries[key])
                    finish = entries[key]
                    self.assertEqual((finish["kind"], finish["state"], finish["job_id"]), (q.FINISH, "queued", "built-job"))
                    self.assertNotIn("land_put", finish)
                    self.assertNotIn("park", finish)
                    self.assertEqual(q.step_counted(finish), [])
                    self.assertIsNone(q.finish_bad(finish))
                    self.assertEqual(q.eligibility(finish, "buildbox", {}), common.SHARED_BUILDERS_REFUSAL)
                    if held:
                        self.assertEqual(finish["host"], "buildbox")
                        self.assertEqual(finish["pinned_why"], held)
                    elif "sealed-agent" in hosts:
                        self.assertIsNone(q.eligibility(finish, "sealed-agent", {}))
                    if held or hosts == ["buildbox"]:
                        # Repeated long waits remain queued; no landing budget or unclaimed park is spent.
                        for now in (10**7, 2 * 10**7, 3 * 10**7):
                            waiting = dict(finish, nohost_since=1, queued_at=1)
                            op = q.unclaimed_sweep_op(store, key, waiting, "buildbox", now,
                                                      common.SHARED_BUILDERS_REFUSAL, False, {}, set())
                            self.assertEqual(op["fields"], {"nohost_since": None})

    def test_lander_and_vendor_reviewer_picks(self):
        t = SimpleNamespace(primary=str(self.repo))
        for value in ("none", "all", "unknown", None):
            self.write(value)
            for by in ("typed", "handed", "chain", "lander", "yard"):
                with self.subTest(value=value, by=by), patch.object(af, "self_host", return_value="buildbox"):
                    why = af.tree_refusal(t, None, by=by)
                    self.assertEqual(str(why), common.SHARED_BUILDERS_REFUSAL)
                    self.assertFalse(af.claim_final(why.rc, False, by, why))
            for cli in ("codex", "antigravity"):
                with self.subTest(value=value, cli=cli), \
                        patch.object(vendorlib.buildercoin, "role_gate", side_effect=AssertionError("picked before policy")), \
                        self.assertRaises(vendorlib.HostNotReady) as got:
                    vendorlib.resolve_role("vendor.review", cli, self.repo)
                self.assertEqual(str(got.exception), common.SHARED_BUILDERS_REFUSAL)
                with self.assertRaises(vendorlib.HostNotReady) as got:
                    vendorlib.fence(self.repo, cli)
                self.assertEqual(str(got.exception), common.SHARED_BUILDERS_REFUSAL)

    def test_typed_dispatch_uses_the_policy_before_starting(self):
        # Execute dispatch's actual gate unchanged: its refusal happens before any live launcher or vendor.
        text = (B / "dispatch").read_text()
        start = text.index("shared_builders_gate() {")
        end = text.index("\nwip_limit_refuse()", start)
        gate = text[start:end]
        for value in (..., "none", "all", "unknown", None):
            self.write(value)
            script = 'here="$1"; repo="$2"; fromq=; ' + gate + '\nshared_builders_gate buildbox\n'
            result = subprocess.run(["bash", "-c", script, "gate", str(B.parent), str(self.repo)],
                                    capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
            self.assertEqual(result.returncode, 0 if value is ... else 2, result.stderr)
            self.assertEqual(result.stderr.strip(), "" if value is ... else "dispatch: " + common.SHARED_BUILDERS_REFUSAL)
        script = ('here="$1"; repo="$2"; fromq=fixture; '
                  'drop_lock() { :; }; set_fail_class() { :; }; '
                  'queue_refused() { printf "%s|%s\\n" "$1" "$2"; }; '
                  + gate + '\nshared_builders_gate buildbox\n')
        result = subprocess.run(["bash", "-c", script, "gate", str(B.parent), str(self.repo)],
                                capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.strip(), common.SHARED_BUILDERS_REFUSAL + "|hold")
        for args in (("--shared-builders", "buildbox"),):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(berth.main([str(self.repo), *args]), 3)
            self.assertEqual(out.getvalue().strip(), common.SHARED_BUILDERS_REFUSAL)

    def test_a_late_refusal_is_a_wait_for_a_claimed_finish_and_a_fired_run(self):
        self.write("none")
        text = (B / "dispatch").read_text()
        start = text.index("shared_builders_gate() {")
        gate = text[start:text.index("\nwip_limit_refuse()", start)]
        queue = T / "late-queue.py"
        queue.write_text("import os, sys\nprint(*sys.argv[1:], file=open(os.environ['LATE'], 'a'))\nsys.exit(int(os.environ['RC']))\n")
        for landq, fired, rc, said, done in (("fin", 0, 0, "refused fin --label job --why", "done"),
                                             ("fin", 0, 5, "refused fin --label job --why", ""), ("", 1, 0, "", "ended")):
            log = T / "late-queue.log"
            log.write_text("")
            script = ('set -u; here="$1"; repo="$2"; Q="$3"; fromq=; landq="$4"; fired="$5"; qlabel=job; qctx=(--host buildbox); '
                      'drop_lock() { echo dropped; }; set_fail_class() { echo "class $*"; }; '
                      'queue_ended() { echo ended; }; q_done() { echo "done"; }; ' + gate + '\nshared_builders_gate buildbox\n')
            got = subprocess.run(["bash", "-c", script, "gate", str(B.parent), str(self.repo), str(queue), landq, str(fired)],
                                 env=dict(os.environ, LATE=str(log), RC=str(rc)), capture_output=True, text=True, timeout=20,
                                 stdin=subprocess.DEVNULL)
            with self.subTest(landq=landq, rc=rc):
                self.assertEqual(got.returncode, 1, got.stdout + got.stderr)
                self.assertEqual(got.stdout.splitlines(), ["dropped", "class wait shared-builders", *([done] if done else []),
                                                           "FAILED: %s; not starting" % common.SHARED_BUILDERS_REFUSAL])
                self.assertIn(said, log.read_text())
                self.assertEqual("--cls wait --code shared-builders" in log.read_text(), bool(landq))

    def test_typed_dispatch_cli_refuses_before_installing_job(self):
        self.write("none")
        for args in (("init", "-q", "-b", "main"), ("commit", "-q", "--allow-empty", "-m", "fixture"),
                     ("checkout", "-q", "-b", self.entry["branch"])):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)
        env = dict(os.environ, DISPATCH_HOST="buildbox", DISPATCH_DEFAULT_ON="")
        result = subprocess.run([str(B / "dispatch"), self.entry["branch"], "--repo", str(self.repo),
                                 "--on", "here", "--dry-run"], env=env, capture_output=True,
                                text=True, timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("dispatch: " + common.SHARED_BUILDERS_REFUSAL, result.stderr)
        self.assertFalse(list((Path(os.environ["HOME"]) / ".local/state/wharf-runs/jobs").glob("*.plist")))

    def test_torn_registry_landing_cli_refuses_with_current_diagnostic(self):
        branch = "claude/laptop/2026-12-28-torn-policy"
        worktree = T / "torn-policy-worktree"
        for args in (("init", "-q", "-b", "main"), ("commit", "-q", "--allow-empty", "-m", "fixture"),
                     ("worktree", "add", "-q", "-b", branch, str(worktree))):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)
        self.path.write_text('{"repos": {}, "scopes": {<<<<<<< HEAD\n')
        env = dict(os.environ, AUTOFINISH_HOST="buildbox")
        result = subprocess.run([str(B / "autofinish-run"), str(worktree), "--dry"], env=env,
                                capture_output=True, text=True, timeout=30, stdin=subprocess.DEVNULL)
        self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
        self.assertIn("not starting — the registry %s does not parse (JSONDecodeError)" % self.path,
                      result.stderr)

    def test_no_core_preserves_no_key_fallback_and_configured_refusals(self):
        text = (B / "dispatch").read_text()
        functions = text[text.index("start_floor_gate() {"):text.index("\nwip_limit_refuse()")]
        script = ('here="$1"; repo="$2"; self_host=buildbox; fromq=; dry=0; prio=normal; '
                  'start=0; landq=; QG="$1/bin/dispatch-queue"; Q="$QG"; qctx=(); '
                  'drop_lock() { :; }; set_fail_class() { :; }; queue_ended() { :; }; '
                  + functions + '\nstart_floor_gate\n')
        marker = common.CONFIG / "regatta/overlay"
        floor = common.CONFIG / "wharf-runs/start-floor"
        marker.write_text(str(T))   # The missing overlay keys make the real core import fail.
        try:
            for raw in (json.dumps(self.reg), '{"repos": {', '{"scopes": {"sealed": {"repos": ['):
                self.path.write_text(raw)
                got = subprocess.run(["bash", "-c", script, "gate", str(B.parent), str(self.repo)],
                                     capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
                self.assertEqual(got.returncode, 0, got.stdout + got.stderr)
            self.write()
            floor.write_text("high\n")
            got = subprocess.run(["bash", "-c", script, "gate", str(B.parent), str(self.repo)],
                                 capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
            self.assertEqual(got.returncode, 1, got.stdout + got.stderr)
            self.assertIn("held: below the start floor (force)", got.stdout)
            floor.unlink()
            for raw in ('{"scopes":{"sealed":{"shared_builders":null}}}',
                        '{"scopes":{"sealed":{"shared_\\u0062uilders":',
                        json.dumps({**self.reg, "scopes": {"sealed": {"shared_builders": "none"}}})):
                self.path.write_text(raw)
                got = subprocess.run(["bash", "-c", script, "gate", str(B.parent), str(self.repo)],
                                     capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
                self.assertEqual(got.returncode, 2, got.stdout + got.stderr)
                self.assertIn("shared_builders cannot be judged", got.stderr)
        finally:
            marker.unlink()
            floor.unlink(missing_ok=True)

    def test_policy_activation_does_not_treat_dangling_registry_as_absent(self):
        self.path.unlink()
        self.path.symlink_to(T / "missing-registry")
        try:
            self.assertTrue(berth.shared_builders_configured())
        finally:
            self.path.unlink()
            self.write()

    def test_policy_activation_survives_a_stray_or_missing_quote(self):
        self.write("none")
        whole = self.path.read_text()
        for torn in (whole.replace('"sealed/app"', '"sealed/app', 1), whole.replace('"repos":', '"repos":"', 1)):
            self.path.write_text(torn)
            with self.subTest(torn=torn[:40]):
                self.assertRaises(ValueError, json.loads, torn)
                self.assertTrue(berth.shared_builders_configured())

    def test_typed_named_peers_refuse_before_any_ssh_or_install(self):
        self.write("none")
        branch = "claude/laptop/2026-12-28-peer-policy"
        for args in (("init", "-q", "-b", "main"), ("commit", "-q", "--allow-empty", "-m", "fixture"),
                     ("checkout", "-q", "-b", branch)):
            subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)
        origin = T / "peer-origin.git"
        subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
        subprocess.run(["git", "-C", str(self.repo), "remote", "add", "origin", str(origin)], check=True)
        ssh = T / "peer-ssh"
        calls = T / "peer-ssh.calls"
        ssh.write_text('#!/bin/sh\nprintf called >> "' + str(calls) + '"\nexit 76\n')
        ssh.chmod(0o755)
        (common.CONFIG / "wharf-runs/pin-reasons").write_text("buildbox:physical fixture device\n")
        env = dict(os.environ, DISPATCH_HOST="laptop", DISPATCH_DEFAULT_ON="", DISPATCH_SSH=str(ssh))
        future = "@%d" % (int(time.time()) + 3600)
        for flags in (("--on", "buildbox", "--at", future),
                      ("--pin", "buildbox", "--why", "physical: fixture device", "--at", future)):
            got = subprocess.run([str(B / "dispatch"), branch, "--repo", str(self.repo), *flags],
                                 env=env, cwd=str(self.repo), capture_output=True, text=True,
                                 timeout=30, stdin=subprocess.DEVNULL)
            self.assertEqual(got.returncode, 2, got.stdout + got.stderr)
            self.assertIn("dispatch: " + common.SHARED_BUILDERS_REFUSAL, got.stderr)
            self.assertFalse(calls.exists(), got.stdout + got.stderr)
            self.assertFalse(list((Path(os.environ["HOME"]) / ".local/state/wharf-runs/jobs").glob("*.plist")))


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0], *sys.argv[3:]], verbosity=2)
