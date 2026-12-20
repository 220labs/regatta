"""End-to-end escalation episodes against the real lander store; no external services."""
import copy
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

T = Path(sys.argv.pop(1))
BIN = Path(__file__).resolve().parents[1] / "bin"
sys.path.insert(0, str(BIN))
sys.path.insert(0, str(BIN.parents[1] / "regatta/tests"))
import own_config
own_config.own(T, "test_stuck.sh")
import helmlib
import lander_tick as lander
import stalls_tick as tick
import stucklib as stuck
import surfaces

REAL_WANTED = tick.wanted


class API:
    def __init__(self):
        self.calls, self.issues, self.events = [], {}, []
        self.pr = {"number": 7, "state": "open", "head": {"ref": "claude/test/2026-11-09-demo", "sha": "old"},
                   "body": helmlib._common().CI_HOLD_NOTE, "labels": [{"name": "lander-hold"}]}

    def logbook(self):
        return "example/logbook", None

    def rung_road(self, via):
        assert via == "github-issue"
        return True, None

    def push(self, via, title, body):
        n = len(self.issues) + 1
        self.issues[n] = {"body": body, "state": "open"}
        return {"road": "github-issue", "issue": n, "said": "opened"}

    def issue_state(self, number, state, comment):
        self.calls.append(("state", number, state, comment))
        self.issues[number]["state"] = state
        return True, None

    def gh_api(self, method, path, body=None):
        self.calls.append((method, path, body))
        assert path != "/user", "a machine account's viewer is never the owner"
        if "/events?" in path:
            assert method == "GET" and "per_page=100&page=" in path
            return 200, copy.deepcopy(self.events), None
        if "/pulls?" in path:
            assert method == "GET" and "state=all" in path and "head=" in path
            return 200, [copy.deepcopy(self.pr)] if self.pr else [], None
        if path == "/repos/example/logbook/labels":
            assert method == "POST" and body["name"] in stuck.LABELS
            return 201, {}, None
        if path.endswith("/issues/7/labels"):
            assert method == "POST" and body == {"labels": ["hold"]}
            self.pr["labels"].append({"name": "hold"})
            return 200, [], None
        if path.endswith("/pulls/7"):
            assert method == "PATCH" and set(body) == {"body"}
            self.pr["body"] = body["body"]
            return 200, self.pr, None
        if path.endswith("/issues/7/labels/lander-hold"):
            assert method == "DELETE" and "hold" in [x["name"] for x in self.pr["labels"]]
            self.pr["labels"] = [x for x in self.pr["labels"] if x["name"] != "lander-hold"]
            return 200, [], None
        if path.endswith("/comments"):
            assert method == "POST"
            return 201, {}, None
        raise AssertionError((method, path, body))


class Episodes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = T / "repo"
        cls.repo.mkdir()
        def git(*args):
            return subprocess.run(["git", "-C", str(cls.repo), *args], check=True, capture_output=True, text=True).stdout.strip()
        cls.git = staticmethod(git)
        git("init", "-q", "-b", "main")
        (cls.repo / "f").write_text("work")
        brief = cls.repo / "docs/handoff/2026-11-09-demo.md"
        brief.parent.mkdir(parents=True)
        brief.write_text("# Build\n\n## Fix round\nThe parser drops a required field.\n")
        git("add", "f")
        git("add", "docs")
        git("commit", "-qm", "work")
        cls.branch = "claude/test/2026-11-09-demo"
        git("branch", cls.branch)
        git("remote", "add", "origin", "https://github.com/example/repo.git")
        cls.origin = T / "origin.git"
        subprocess.run(["git", "init", "-q", "--bare", str(cls.origin)], check=True)
        git("config", "url." + str(cls.origin) + ".insteadOf", "https://github.com/example/repo.git")
        os.environ["STALLS_REPOS"] = str(cls.repo)
        # The real lander verb's API seam: no PR of its own, hence no live GitHub call.
        api_stub = T / "afr_api.py"
        api_stub.write_text('def api(method, path, body=None, tok=None, timeout=15):\n    assert method == "GET" and "/pulls?state=open" in path\n    return 200, []\n')
        os.environ["AUTOFINISH_API_STUB"] = str(api_stub)
        cls.afr = lander.afr_mod()
        cls.dispatch = T / "dispatch"
        cls.dispatch.write_text('''#!/usr/bin/env python3
import json, os, subprocess, sys
a = sys.argv[1:]
assert len(a) in (3, 4) and a[0].startswith("claude/") and a[1] == "--repo" and os.path.isdir(a[2]), a
assert len(a) == 3 or a[3] == "--cancel", a
with open(os.environ["STUCK_CALLS"], "a") as f: f.write(json.dumps(a) + "\\n")
print("queued")
''')
        cls.dispatch.write_text(cls.dispatch.read_text().replace('print("queued")', '''if a[-1] == "--cancel":
    assert os.environ.get("DISPATCH_CANCEL_CONFIRM") == "1"
    print(os.environ.get("STUCK_CANCEL_REPLY", "dispatch: cancellation confirmed"))
else:
    ref = "refs/heads/" + a[0]
    tip = subprocess.run(["git", "-C", a[2], "rev-parse", ref], check=True, capture_output=True, text=True).stdout.strip()
    remote = subprocess.run(["git", "-C", a[2], "ls-remote", "--exit-code", "origin", ref], check=True, capture_output=True, text=True).stdout.strip()
    assert remote == tip + "\\t" + ref, "dispatch requires this exact revision on origin"
    print("queued")'''))
        cls.dispatch.chmod(0o755)
        os.environ["STALLS_DISPATCH"] = str(cls.dispatch)
        os.environ["STUCK_CALLS"] = str(T / "calls.jsonl")

    def setUp(self):
        refs = subprocess.run(["git", "--git-dir=" + str(self.origin), "for-each-ref", "--format=%(refname)"],
                              check=True, capture_output=True, text=True).stdout.splitlines()
        for ref in refs:
            subprocess.run(["git", "--git-dir=" + str(self.origin), "update-ref", "-d", ref], check=True)
        for p in (tick.escalations_path(), tick.seen_path(), tick.rungs_path(), self.afr.lander_path(), T / "calls.jsonl"):
            p.unlink(missing_ok=True)
        self.api = API()
        self.key = self.afr.lander_key(str(self.repo), self.branch)
        self.afr.lander_update(self.key, lambda e: e.update(state="stuck", stuck_at=time.time() - 2000,
                                                         rounds=1, refinishes=2, starts=5))
        self.mention = Path(os.environ["REGATTA_CONFIG"]) / "helm/mention"
        self.mention.write_text("@owner-login\n")
        self.patchers = [patch.object(tick, "wanted", return_value=({}, {"ships": True, "plans": set(), "answered": set()})),
                         patch.object(tick, "ask_mod", return_value=self.api),
                         patch.object(helmlib, "guard_unread", return_value=False),
                         patch.object(helmlib, "brake_refusal", return_value=None),
                         patch.object(surfaces, "snapshot", return_value=json.dumps({"notify": {"stall": [{"via": "github-issue", "after": "0m"}]}}))]
        for p in self.patchers:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in reversed(self.patchers)])
        self.res = {"hosts": ["testhost"], "unread": {}}

    def run_pass(self, dry=False):
        return tick._escalate(self.res, [], tick.Memory([]), time.time(), dry)

    def last(self):
        return tick.read_escalations()[-1]

    def label(self, actor, name="architect", id=1):
        self.api.events.append({"id": id, "event": "labeled", "actor": {"login": actor}, "label": {"name": name},
                                "created_at": "2099-01-01T00:00:00Z"})

    def test_episode_and_owner_identity(self):
        self.run_pass()
        self.assertEqual(self.last()["state"], "stuck")
        self.assertIn("`drop`", self.api.issues[1]["body"])
        self.label("machine-bot")
        self.run_pass()
        self.assertNotIn("label_action", self.last())
        self.label("OWNER-LOGIN", id=2)
        self.run_pass()
        self.assertEqual(self.last()["state"], "closed")
        e = self.afr.lander_read()[self.key]
        self.assertIsNone(e["state"])
        self.assertEqual((e["rounds"], e["refinishes"], e["starts"]), (0, 0, 0))
        calls = [json.loads(x) for x in (T / "calls.jsonl").read_text().splitlines()]
        self.assertEqual(len(calls), 1)
        branch = calls[0][0]
        names = self.git("ls-tree", "-r", "--name-only", branch).splitlines()
        brief = next(x for x in names if "stuck-revision" in x)
        text = self.git("show", branch + ":" + brief)
        self.assertIn("Tier: architect", text)
        self.assertIn(self.branch, text)
        self.assertIn("Findings:", text)
        self.assertIn("> The parser drops a required field.", text)
        self.assertIn("> ## Fix round", text)   # quoted: no heading of the revision's own (round-2 build review)
        self.assertFalse(re.search(r"^## Fix round", text, re.M))
        tree = self.afr.Tree(str(self.repo))
        tree.branch = self.branch
        self.assertIsNone(self.afr.checked_lander_entry(tree, "handed")[1])
        self.run_pass()
        self.assertEqual(len(self.api.issues), 1)
        old = {"repo": "repo", "branch": self.branch, "tip": self.git("rev-parse", self.branch), "since": 1}
        self.assertTrue(stuck.revision_holds(old))
        self.assertFalse(stuck.revision_holds(dict(old, since=time.time() + 10)))

    def test_no_mention_no_action(self):
        self.run_pass()
        self.mention.unlink()
        self.label("owner-login")
        self.assertIn("no owner login", " ".join(self.run_pass()))
        self.assertFalse((T / "calls.jsonl").exists())

    def test_revision_publication_retries_before_dispatch(self):
        self.run_pass()
        self.label("owner-login")
        original = stuck.command
        def command(argv, **kw):
            if "push" in argv:
                return False, "origin unavailable"
            return original(argv, **kw)
        with patch.object(stuck, "command", side_effect=command):
            self.run_pass()
        self.assertFalse(self.last().get("revision_sent"))
        self.assertEqual(self.api.issues[1]["state"], "open")
        self.assertFalse((T / "calls.jsonl").exists())
        self.run_pass()
        self.assertTrue(self.last()["action_done"])
        self.assertEqual(len((T / "calls.jsonl").read_text().splitlines()), 1)

    def test_publication_requires_readback_and_never_replaces_origin_work(self):
        self.run_pass()
        self.label("owner-login")
        original = stuck.command
        pushed = []
        def command(argv, **kw):
            if "ls-remote" in argv and pushed:
                return False, "readback unavailable"
            result = original(argv, **kw)
            if "push" in argv:
                pushed.append(argv)
            return result
        with patch.object(stuck, "command", side_effect=command):
            self.run_pass()
        self.assertFalse(self.last().get("revision_sent"))
        self.assertFalse((T / "calls.jsonl").exists())
        row = self.last()
        ref = "refs/heads/" + row["revision"]
        other = self.git("rev-parse", "main")
        # Origin has work at a different tip: the empty lease must preserve it.
        subprocess.run(["git", "--git-dir=" + str(self.origin), "update-ref", ref, other], check=True)
        self.run_pass()
        self.assertFalse(self.last().get("revision_sent"))
        actual = subprocess.run(["git", "--git-dir=" + str(self.origin), "rev-parse", ref],
                                check=True, capture_output=True, text=True).stdout.strip()
        self.assertEqual(actual, other)
        subprocess.run(["git", "--git-dir=" + str(self.origin), "update-ref", "-d", ref], check=True)
        self.run_pass()
        self.assertTrue(self.last()["action_done"])

    def test_later_stop_at_same_tip_survives_real_wanted_memory(self):
        old_stop = {"repo": "repo", "repo_path": str(self.repo), "branch": self.branch, "tip": "same-tip",
                    "host": "testhost", "since": 100, "class": "S5", "rule": "same stop rule"}
        first = lander.lander_stall(old_stop, old_stop["rule"])
        mem = tick.Memory([dict(tick.base_line(first, 150), action="raise")])
        later = lander.lander_stall(dict(old_stop, since=500), old_stop["rule"])
        with patch.object(tick, "yard_here", return_value=True), patch.object(tick, "_owned_hosts", return_value={"testhost"}), \
                patch.object(helmlib, "list_plans", return_value=[]):
            want, _ = REAL_WANTED(self.res, [(later, {"action": "raise"}, None)], mem, 600, fetch=False)
            stale, _ = REAL_WANTED(self.res, [(first, {"action": "raise"}, None)], mem, 600, fetch=False)
        ek = next(iter(want))
        self.assertEqual(want[ek]["since"], 150)
        self.assertEqual(want[ek]["stop_at"], 500)
        self.afr.lander_update(self.key, self.afr.reset_entry)
        previous = dict(stale[ek], ekey=ek, stuck=True, state="closed", action_at=300, t=300)
        kept, _, _ = stuck.reconcile(want, {ek: previous}, 600)
        self.assertIn(ek, kept)
        kept, _, _ = stuck.reconcile(stale, {ek: previous}, 600)
        self.assertNotIn(ek, kept)

    def test_reset_receipt_interruption_replays_without_resetting_again(self):
        self.run_pass()
        self.label("owner-login")
        class Cut(BaseException):
            pass
        original = tick.append_escalation
        def save(row):
            if row.get("caps_reset"):
                raise Cut()
            original(row)
        with patch.object(tick, "append_escalation", side_effect=save), self.assertRaises(Cut):
            self.run_pass()
        planned = self.last()["reset_id"]
        self.assertFalse(self.last().get("caps_reset"))
        self.assertEqual(self.afr.lander_read()[self.key]["reset_id"], planned)
        self.afr.lander_update(self.key, lambda e: e.update(rounds=5))
        self.run_pass()
        self.assertTrue(self.last()["action_done"])
        self.assertEqual(self.afr.lander_read()[self.key]["rounds"], 5)
        self.assertEqual(self.afr.lander_read()[self.key]["reset_id"], planned)

    def test_planned_reset_resumes_or_yields_to_a_later_explicit_reset(self):
        for owner_reset in (False, True):
            with self.subTest(owner_reset=owner_reset):
                for p in (tick.escalations_path(), tick.seen_path(), tick.rungs_path(), T / "calls.jsonl"):
                    p.unlink(missing_ok=True)
                self.api = API()
                self.patchers[1].stop()
                self.patchers[1] = patch.object(tick, "ask_mod", return_value=self.api)
                self.patchers[1].start()
                self.afr.lander_update(self.key, lambda e: e.update(state="stuck", stuck_at=time.time() - 2000))
                self.run_pass()
                self.label("owner-login")
                class Cut(BaseException):
                    pass
                with patch.object(stuck, "reset", side_effect=Cut), self.assertRaises(Cut):
                    self.run_pass()
                row = self.last()
                self.assertTrue(row.get("reset_id"))
                if owner_reset:
                    ok, why = stuck.reset({"repo_path": str(self.repo), "branch": self.branch})
                    self.assertTrue(ok, why)
                    # The CLI also refuses a delayed planned reset after another reset won.
                    ok, _ = stuck.reset({"repo_path": str(self.repo), "branch": self.branch}, row["reset_id"], row["reset_from"])
                    self.assertFalse(ok)
                self.run_pass()
                self.assertEqual(self.api.issues[1]["state"], "closed")
                self.assertEqual((T / "calls.jsonl").exists(), not owner_reset)

    def test_reset_identity_flags_keep_the_existing_cli_guards(self):
        before = self.afr.lander_read()[self.key]
        valid = ["--reset-id", "a" * 32, "--if-reset-id", "none"]
        cases = [("reset", valid[:2], {}), ("reset", ["--reset-id", "bad", "--if-reset-id", "none"], {}),
                 ("reset", valid[:-1] + ["bad"], {}), ("show", valid, {}),
                 ("reset", valid + ["--aside"], {}), ("reset", valid, {"REGATTA_UNATTENDED": "test"})]
        for verb, flags, extra in cases:
            with self.subTest(verb=verb, flags=flags, extra=extra):
                r = subprocess.run([sys.executable, self.afr.__file__, "lander", verb, "--repo", str(self.repo),
                                    "--branch", self.branch] + flags, env=dict(os.environ, **extra),
                                   text=True, capture_output=True, timeout=30)
                self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
                self.assertEqual(self.afr.lander_read()[self.key], before)

    def test_reset_closes_despite_stale_census(self):
        self.run_pass()
        self.afr.lander_update(self.key, self.afr.reset_entry)   # the real typed-start reset's writer
        self.res["unread"] = {"launches": True, "lander_repos": ["repo"]}
        self.run_pass()
        self.assertEqual(self.last()["state"], "closed")

    def test_fresh_episode_new_issue(self):
        self.run_pass()
        self.afr.lander_update(self.key, lambda e: e.update(stuck_at=time.time()))
        self.run_pass()
        self.assertEqual(self.api.issues[1]["state"], "closed")
        self.assertEqual(len(self.api.issues), 2)
        self.run_pass()
        self.assertEqual(len(self.api.issues), 2)

    def test_episode_close_spends_notification_allowance(self):
        self.run_pass()
        # The previous issue's opening is outside this pass's hourly allowance.
        rows = tick.read_escalations(rungs=True)
        for row in rows:
            if row.get("pushed"):
                row["pushed"] -= 7200
        tick.escalations_path().write_text("".join(json.dumps(row) + "\n" for row in rows))
        self.afr.lander_update(self.key, lambda e: e.update(stuck_at=time.time()))
        policy = {"notify": {"stall": [{"via": "github-issue", "after": "0m"}], "cap": {"per_hour": 1}}}
        with patch.object(surfaces, "snapshot", return_value=json.dumps(policy)):
            self.run_pass()
        self.assertEqual(self.api.issues[1]["state"], "closed")
        self.assertEqual(len(self.api.issues), 1)   # its closing comment spent the last push
        closed = self.last()
        self.assertEqual(closed["state"], "closed")
        self.assertEqual(tick.phone_pushes([closed], time.time()), 1)
        # A later pass must remember that comment too, rather than opening immediately.
        with patch.object(surfaces, "snapshot", return_value=json.dumps(policy)):
            self.run_pass()
        self.assertEqual(len(self.api.issues), 1)

    def test_guarded_body(self):
        with patch.object(helmlib, "guarded", return_value=True):
            self.run_pass()
        body = self.api.issues[1]["body"]
        self.assertNotIn(self.branch, body)
        self.assertNotIn(str(self.repo), body)
        self.assertIn("class: S5", body)

    def test_drop_transfers_hold(self):
        self.run_pass()
        self.label("owner-login", "drop")
        ended = []
        rc = SimpleNamespace(live=lambda reap: [("run", {"repo": str(self.repo), "branch": self.branch})],
                             same_repo=lambda a, b: a == b,
                             end_run=lambda p, s, why: ended.append(s) or 0)
        with patch.object(tick, "_load", return_value=rc):
            self.run_pass()
        self.assertEqual(len(ended), 1)
        self.assertEqual(self.last()["state"], "closed")
        self.assertEqual(self.afr.lander_read()[self.key]["state"], "stuck")
        # Ready's real ownership rule must leave the transferred hold on.
        pr = dict(self.api.pr, base={"repo": {"full_name": "example/repo"}}, draft=False)
        with patch.object(helmlib._common(), "api", side_effect=AssertionError("owner hold must survive ready")):
            self.assertTrue(helmlib._common().ready_pr(pr))
        self.run_pass()
        self.assertEqual(len(self.api.issues), 1)

    def test_dry_braked_and_unread_store(self):
        self.run_pass(dry=True)
        self.assertEqual(self.api.issues, {})
        self.run_pass()
        self.label("owner-login")
        with patch.object(helmlib, "brake_refusal", return_value="held"):
            self.run_pass()
        self.assertFalse((T / "calls.jsonl").exists())
        with patch.object(lander, "store", return_value=None):
            self.run_pass()
        self.assertEqual(self.last()["state"], "stuck")

    def test_merge_resets_while_branch_exists(self):
        self.run_pass()
        self.api.pr.update(state="closed", merged_at="2026-12-05T00:00:00Z")
        self.api.pr["head"]["sha"] = self.git("rev-parse", self.branch)
        self.run_pass()
        self.assertEqual(self.last()["state"], "closed")
        self.assertIsNone(self.afr.lander_read()[self.key]["state"])

    def test_card_without_yard(self):
        self.assertEqual(len(stuck.cards()), 1)
        with patch.object(tick, "road_open", return_value=(False, "no yard")):
            lines = tick.escalate(self.res, [], tick.Memory([]), time.time())
        self.assertIn("board cards only", " ".join(lines))

    def test_removed_label_and_old_owner_event_ignored(self):
        self.run_pass()
        self.label("owner-login")
        self.api.events[-1]["created_at"] = "2020-01-01T00:00:00Z"
        self.run_pass()
        self.assertNotIn("label_action", self.last())
        self.label("owner-login", id=2)
        self.api.events.append({"id": 3, "event": "unlabeled", "label": {"name": "architect"}})
        self.run_pass()
        self.assertNotIn("label_action", self.last())

    def test_malformed_entry_and_old_merge_do_not_clear(self):
        self.run_pass()
        self.api.pr.update(state="closed", merged_at="2026-12-05T00:00:00Z")
        self.run_pass()
        self.assertEqual(self.last()["state"], "stuck")
        data = self.afr.lander_read()
        data[self.key]["state"] = "unread"
        self.afr.lander_path().write_text(json.dumps(data))
        self.run_pass()
        self.assertEqual(self.last()["state"], "stuck")

    def test_asks_only_leaves_stuck_episode(self):
        self.run_pass()
        self.label("owner-login")
        self.res["asks_only"] = True
        self.run_pass()
        self.assertEqual(self.last()["state"], "stuck")
        self.assertFalse((T / "calls.jsonl").exists())

    def test_limit_caps_use_lander_key_including_later_pass(self):
        s = {"key": ["testhost", self.branch, "tip"], "key_kind": "landing", "repo": "repo", "branch": self.branch,
             "tip": "tip", "repo_path": str(self.repo), "worktree": str(self.repo), "class": "S4", "action": "relaunch"}
        line = {"action": "raise", "road_spent": True, "rc": 8, "why": "limit road dead"}
        converted = lander.chain_stuck(s, line, False, False, "armed", False)
        self.assertEqual(converted[1]["key"], ["lander", "repo", self.branch])
        self.assertEqual(converted[0]["action"], "wait")
        mem = tick.Memory([dict(tick.base_line(s, time.time()), **line)])
        again = tick.decide(s, mem, time.time(), "armed")
        self.assertEqual(again["rc"], 8)
        self.assertIsNotNone(lander.chain_stuck(s, again, False, False, "armed", False))

    def test_real_stuck_writer_keeps_epoch_until_reset(self):
        def verb(name):
            r = subprocess.run([sys.executable, self.afr.__file__, "lander", name, "--repo", str(self.repo), "--branch", self.branch],
                               text=True, capture_output=True, timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads(r.stdout)
        self.assertNotIn("stuck_at", verb("reset"))
        at = verb("stuck")["stuck_at"]
        self.assertEqual(verb("stuck")["stuck_at"], at)
        self.assertNotIn("stuck_at", verb("reset"))

    def test_uncertain_revision_is_carded_without_second_dispatch_or_reset(self):
        self.run_pass()
        self.label("owner-login")
        original = stuck.command
        puts = []
        def command(argv, **kw):
            if argv[0] == str(self.dispatch):
                puts.append(argv)
                return False, "TimeoutExpired"
            return original(argv, **kw)
        with patch.object(stuck, "command", side_effect=command):
            self.run_pass()
            self.afr.lander_update(self.key, lambda e: e.update(rounds=5))
            self.run_pass()
        self.assertEqual(len(puts), 1)
        self.assertEqual(self.afr.lander_read()[self.key]["rounds"], 5)
        self.assertEqual(self.api.issues[1]["state"], "open")
        self.assertIn("not confirmed", stuck.cards()[0]["why"])

    def test_existing_escalation_becomes_stuck_without_another_issue(self):
        self.run_pass()
        old = self.last()
        for k in ("stuck", "episode", "source_tip", "findings"):
            old.pop(k, None)
        tick.append_escalation(dict(old, state="open", **{"class": "S4"}))
        self.run_pass()
        self.assertEqual(self.last()["state"], "stuck")
        self.assertEqual(len(self.api.issues), 1)

        self.assertIn("source_tip", self.last())
        self.label("owner-login")
        self.run_pass()
        self.assertEqual(self.last()["state"], "closed")
        self.assertEqual(len(self.api.issues), 1)

    def test_promotion_obeys_notification_holds_and_retries(self):
        self.run_pass()
        generic = {k: v for k, v in self.last().items() if k not in ("stuck", "episode", "source_tip", "findings")}
        generic["state"] = "open"
        initial = {"notify": {"stall": [{"via": "github-issue", "after": "0m"}]}}
        policies = [dict(notify=dict(initial["notify"], quiet={"hours": "00:00-00:00"})),
                    {"notify": "unread"}, dict(notify=dict(initial["notify"], cap={"per_hour": 1}))]
        for policy in policies:
            with self.subTest(policy=policy):
                tick.append_escalation(generic)
                self.api.calls.clear()
                with patch.object(surfaces, "snapshot", return_value=json.dumps(policy)), patch.object(tick, "phone_pushes", return_value=1):
                    self.run_pass()
                self.assertEqual(self.last()["state"], "open")
                self.assertFalse([c for c in self.api.calls if c[0] == "POST"])
        tick.append_escalation(generic)
        self.api.calls.clear()
        with patch.dict(os.environ, STALLS_DEADLINE=str(time.time() + 10)):
            self.run_pass()
        self.assertEqual(self.last()["state"], "open")
        self.assertFalse([c for c in self.api.calls if c[0] == "POST"])
        self.run_pass()
        self.assertEqual(self.last()["state"], "stuck")
        self.assertEqual(len([c for c in self.api.calls if c[0] == "POST" and c[1].endswith("/comments")]), 1)
        self.assertGreaterEqual(tick.phone_pushes(tick.read_escalations(), time.time()), 2)

    def test_closed_episode_does_not_remove_fresh_raises_on_later_ticks(self):
        for action in ("architect", "drop"):
            with self.subTest(action=action):
                self.setUp_episode_closed(action)
                row = self.last()
                retired = dict(row, run="pr:old-head")
                stale = dict(retired, since=1)
                kept, _, _ = stuck.reconcile({row["ekey"]: stale}, {row["ekey"]: retired}, time.time())
                self.assertNotIn(row["ekey"], kept)
                kept, _, _ = stuck.reconcile({row["ekey"]: dict(stale, run="pr:new-head")}, {row["ekey"]: retired}, time.time())
                self.assertIn(row["ekey"], kept)
                fresh = dict(row, rule="a fresh required check failed", src="prs", since=time.time(),
                             run="pr:new-head", body=["Fresh required check failure"], ready=True, after=0)
                for k in ("stuck", "episode", "label_action", "action_done"):
                    fresh.pop(k, None)
                with patch.object(tick, "wanted", return_value=({row["ekey"]: fresh}, {"ships": True, "plans": set(), "answered": set()})):
                    self.run_pass()
                    self.run_pass()
                    self.run_pass()
                self.assertEqual(len(self.api.issues), 2)
                self.assertEqual(self.api.issues[2]["state"], "open")

    def setUp_episode_closed(self, action):
        for p in (tick.escalations_path(), tick.seen_path(), tick.rungs_path()):
            p.unlink(missing_ok=True)
        self.api.issues.clear()
        self.afr.lander_update(self.key, lambda e: e.update(state="stuck", stuck_at=time.time() - 2000))
        self.run_pass()
        tick.append_escalation(dict(self.last(), state="closed", action_done=True, label_action=action))
        self.api.issues[1]["state"] = "closed"
        self.afr.lander_update(self.key, self.afr.reset_entry)

    def test_drop_keeps_hold_and_issue_while_cancel_unconfirmed(self):
        self.run_pass()
        self.label("owner-login", "drop")
        rc = SimpleNamespace(live=lambda reap: [])
        for reply in ("queue unreadable", "cancel waits in the outbox", "peer did not answer", "queued"):
            with self.subTest(reply=reply), patch.dict(os.environ, STUCK_CANCEL_REPLY=reply), patch.object(tick, "_load", return_value=rc):
                self.run_pass()
                self.assertEqual(self.api.issues[1]["state"], "open")
                self.assertFalse(self.last().get("action_done"))
                self.assertIn("lander-hold", [x["name"] for x in self.api.pr["labels"]])
        with patch.object(tick, "_load", return_value=rc):
            self.run_pass()
        self.assertEqual(self.api.issues[1]["state"], "closed")
        self.assertNotIn("lander-hold", [x["name"] for x in self.api.pr["labels"]])

    def test_explicit_reset_retires_unconfirmed_architect_action(self):
        self.run_pass()
        self.label("owner-login")
        original = stuck.command
        def command(argv, **kw):
            return (False, "TimeoutExpired") if argv[0] == str(self.dispatch) else original(argv, **kw)
        with patch.object(stuck, "command", side_effect=command):
            self.run_pass()
        own = self.last()["reset_id"]
        self.run_pass()
        self.assertEqual(self.api.issues[1]["state"], "open")
        ok, why = stuck.reset({"repo_path": str(self.repo), "branch": self.branch})
        self.assertTrue(ok, why)
        self.assertNotEqual(own, self.afr.lander_read()[self.key].get("reset_id"))
        self.run_pass()
        self.assertEqual(self.api.issues[1]["state"], "closed")
        self.assertFalse(stuck.cards())
        s = {"repo": "repo", "branch": self.branch, "tip": self.git("rev-parse", self.branch), "since": 1}
        self.assertFalse(stuck.revision_holds(s))

    def test_explicit_reset_releases_completed_revision_hold(self):
        self.run_pass()
        self.label("owner-login")
        self.run_pass()
        self.assertTrue(self.last()["action_done"])
        s = {"repo": "repo", "branch": self.branch, "tip": self.git("rev-parse", self.branch), "since": 1}
        self.assertTrue(stuck.revision_holds(s))
        with patch.object(stuck, "entries", return_value=None):
            self.assertTrue(stuck.revision_holds(s))
        with patch.object(stuck, "entries", return_value={}), patch.object(stuck, "context", return_value=None):
            self.assertTrue(stuck.revision_holds(s))
        ok, why = stuck.reset({"repo_path": str(self.repo), "branch": self.branch})
        self.assertTrue(ok, why)
        self.run_pass()
        self.assertFalse(stuck.revision_holds(s))
        self.assertFalse(stuck.revision_holds(s, pr=True))

    def test_drop_keeps_ended_runs_words_off_the_ticks_stdout(self):
        import contextlib
        import io
        self.run_pass()
        self.label("owner-login", "drop")
        rc = SimpleNamespace(live=lambda reap: [("run", {"repo": str(self.repo), "branch": self.branch})],
                             same_repo=lambda a, b: a == b,
                             end_run=lambda p, s, why: print("12:00:01 ended session abc") or 0)
        out = io.StringIO()
        with patch.object(tick, "_load", return_value=rc), contextlib.redirect_stdout(out):
            self.run_pass()
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(self.last()["state"], "closed")

    def test_drop_waits_for_the_next_pass_without_time_to_end_a_run(self):
        self.run_pass()
        self.label("owner-login", "drop")
        ended = []
        rc = SimpleNamespace(live=lambda reap: [("run", {"repo": str(self.repo), "branch": self.branch})],
                             same_repo=lambda a, b: a == b, end_run=lambda p, s, why: ended.append(s) or 0)
        with patch.object(tick, "_load", return_value=rc), patch.object(stuck, "budget", return_value=30):
            self.assertEqual(stuck.dropped(self.api, {"repo_path": str(self.repo), "branch": self.branch})[0], False)
        self.assertEqual(ended, [])

    def test_orphan_stuck_row_waits_alone(self):
        self.run_pass()
        orphan = dict(self.last(), key=["lander", "gone-repo", "claude/test/2026-11-09-gone"], issue=99)
        orphan["ekey"] = json.dumps(["stall", "lander", orphan["key"]], sort_keys=True)
        tick.append_escalation(orphan)
        self.api.issues[99] = {"body": [], "state": "open"}
        self.label("owner-login", "drop")
        rc = SimpleNamespace(live=lambda reap: [])
        with patch.object(tick, "_load", return_value=rc):
            self.run_pass()
        rows = {r["ekey"]: r for r in tick.read_escalations()}
        self.assertTrue(rows[orphan["ekey"]].get("stuck"))
        self.assertNotEqual(rows[orphan["ekey"]].get("state"), "closed")
        self.assertEqual(self.api.issues[1]["state"], "closed")
        self.assertEqual(self.api.issues[99]["state"], "open")

    def test_architect_with_reset_caps_survives_a_fresh_pr_row(self):
        self.run_pass()
        self.label("owner-login")
        with patch.object(stuck, "publish_revision", return_value=(False, "origin unreachable")):
            self.run_pass()
        prev = self.last()
        self.assertTrue(prev.get("caps_reset"))
        self.assertFalse(prev.get("action_done"))
        now = time.time() + 5
        want = {prev["ekey"]: {"src": "prs", "class": "S2", "rule": "a required check is red", "since": now, "stop_at": now}}
        out, reset, unknown = stuck.reconcile(want, {prev["ekey"]: prev}, now)
        self.assertNotIn(prev["ekey"], reset)
        self.assertEqual(out[prev["ekey"]].get("label_action"), "architect")
        self.assertFalse(unknown)

    def test_revision_hold_survives_a_later_row_on_the_key(self):
        self.run_pass()
        self.label("owner-login")
        self.run_pass()
        self.assertTrue(self.last()["action_done"])
        tick.append_escalation(dict(self.last(), state="open", stuck=False, label_action=None, action_done=None,
                                    issue=2, rule="a required check is red"))
        s = {"repo": "repo", "branch": self.branch, "tip": self.git("rev-parse", self.branch), "since": 1}
        self.assertTrue(stuck.revision_holds(s))

    def test_receipt_reads_stdout_alone(self):
        ok, out = stuck.command([sys.executable, "-c",
                                 "import json, sys; print(json.dumps({'reset_id': 'x'})); print('a warning', file=sys.stderr)"],
                                complete=True)
        self.assertTrue(ok)
        self.assertEqual(json.loads(out), {"reset_id": "x"})
        ok, out = stuck.command([sys.executable, "-c", "import sys; print('why', file=sys.stderr); sys.exit(1)"], complete=True)
        self.assertFalse(ok)
        self.assertIn("why", out)

    def test_gh_api_road_statuses_read_by_message(self):
        self.assertTrue(stuck.status_is(0, "gh: Validation Failed (HTTP 422) already_exists", 422))
        self.assertTrue(stuck.status_is(0, "gh: Not Found (HTTP 404)", 404))
        self.assertTrue(stuck.status_is(422, None, 422))
        self.assertFalse(stuck.status_is(0, "gh: Bad credentials (HTTP 401)", 422))
        self.run_pass()
        original = self.api.gh_api
        def gh_api(method, path, body=None):
            if path == "/repos/example/logbook/labels":
                self.api.calls.append((method, path, body))
                return 0, None, "gh: Validation Failed (HTTP 422) already_exists"
            return original(method, path, body)
        self.label("owner-login")
        with patch.object(self.api, "gh_api", side_effect=gh_api):
            self.run_pass()
        self.assertTrue(self.last().get("labels_offered"))
        self.assertEqual(self.last().get("label_action"), "architect")

    def test_unjournalled_own_reset_survives_a_fresh_pr_row(self):
        self.run_pass()
        self.label("owner-login")
        original = stuck.command
        def command(argv, **kw):
            ok, why = original(argv, **kw)
            return (False, "TimeoutExpired") if "reset" in argv and "--reset-id" in argv else (ok, why)
        with patch.object(stuck, "command", side_effect=command):
            self.run_pass()
        prev = self.last()
        self.assertFalse(prev.get("caps_reset"))
        self.assertEqual(self.afr.lander_read()[self.key].get("reset_id"), prev["reset_id"])
        now = time.time() + 5
        want = {prev["ekey"]: {"src": "prs", "class": "S2", "rule": "a required check is red", "since": now, "stop_at": now}}
        out, reset, _ = stuck.reconcile(want, {prev["ekey"]: prev}, now)
        self.assertNotIn(prev["ekey"], reset)
        self.assertEqual(out[prev["ekey"]].get("label_action"), "architect")

    def test_dispatch_that_never_started_is_retried(self):
        self.run_pass()
        self.label("owner-login")
        original = stuck.command
        calls = []
        def command(argv, **kw):
            if argv[0] == str(self.dispatch):
                calls.append(argv)
                if len(calls) == 1:
                    return False, stuck.NOT_RUN + "the tick's deadline"
            return original(argv, **kw)
        with patch.object(stuck, "command", side_effect=command):
            self.run_pass()
            self.assertFalse(self.last().get("revision_sent"))
            self.assertFalse(self.last().get("action_done"))
            self.run_pass()
        self.assertEqual(len(calls), 2)
        self.assertTrue(self.last()["action_done"])

    def test_no_dispatch_without_the_tools_time(self):
        self.run_pass()
        self.label("owner-login")
        with patch.object(stuck, "budget", side_effect=lambda: 1000 if not getattr(self, "_late", False) else 100):
            self._late = False
            original = stuck.publish_revision
            def publish(*a):
                self._late = True
                return original(*a)
            with patch.object(stuck, "publish_revision", side_effect=publish):
                self.run_pass()
        self.assertFalse(self.last().get("revision_sent"))
        self.assertFalse((T / "calls.jsonl").exists() and any("--cancel" not in l for l in (T / "calls.jsonl").read_text().splitlines()))

    def test_same_pr_head_is_retired_evidence(self):
        prev = {"src": "prs", "class": "S2", "rule": "red", "run": "pr:h1", "stop_at": 1100, "action_at": 1200}
        self.assertTrue(stuck.same_evidence(dict(prev, stop_at=1400, since=1400), prev))
        self.assertFalse(stuck.same_evidence(dict(prev, run="pr:h2", stop_at=1400), prev))

    def test_drop_then_the_same_stop_opens_no_second_issue(self):
        # round-1 build review: the stuck row took reconcile's rule; the old stop came back under chain_stuck's
        self.run_pass()
        self.label("owner-login", "drop")
        rc = SimpleNamespace(live=lambda reap: [])
        with patch.object(tick, "_load", return_value=rc):
            self.run_pass()
        self.assertEqual(self.last()["state"], "closed")
        s = {"key": ["testhost", self.branch, "tip0"], "key_kind": "landing", "repo": "repo", "branch": self.branch,
             "tip": "tip0", "repo_path": str(self.repo), "worktree": str(self.repo), "class": "S4", "host": "testhost",
             "since": time.time() - 5000, "title": "demo stop"}
        _, ls, lline = lander.chain_stuck(s, {"action": "wait", "why": "the lander's key is stuck"}, False, True, "armed", False)
        mem = tick.Memory([dict(tick.base_line(ls, time.time() - 4000), **lline)])
        with patch.object(tick, "wanted", side_effect=lambda res, dec, m, t, fetch=True: REAL_WANTED(
                res, [(ls, lline, None)], mem, t, fetch=False)), \
                patch.object(tick, "yard_here", return_value=True), \
                patch.object(tick, "_owned_hosts", return_value={"testhost"}), \
                patch.object(helmlib, "list_plans", return_value=[]), patch.object(tick, "_load", return_value=rc):
            self.run_pass()
            self.run_pass()
        self.assertEqual([i["state"] for i in self.api.issues.values()], ["closed"])
        self.assertEqual(self.last()["state"], "closed")

    def test_dead_limit_road_keeps_its_reason(self):
        s = {"key": ["testhost", self.branch, "tip"], "key_kind": "landing", "repo": "repo", "branch": self.branch,
             "tip": "tip", "repo_path": str(self.repo), "worktree": str(self.repo), "class": "S4", "action": "relaunch"}
        t = time.time()
        first = dict(tick.base_line(s, t), action="raise", road_spent=True, rc=lander.DEAD_ROAD_RC, why="the road's reason")
        landing, _, l1 = lander.chain_stuck(s, first, False, False, "armed", False)
        for n in (1, 2):
            dec = tick.decide(s, tick.Memory([landing]), t + 300 * n, "armed")
            line = dict(tick.base_line(s, t + 300 * n), **{k: v for k, v in dec.items() if v is not None})
            landing, _, ln = lander.chain_stuck(s, line, False, False, "armed", False)
            self.assertEqual(ln["why"], l1["why"])
        self.assertEqual(l1["why"], "the road's reason")

    def test_board_stuck_card_replaces_only_stop_cards(self):
        import helm_render
        now = time.time()
        def stall(kind, title, host="testhost"):
            return {"key_kind": kind, "repo": "repo", "branch": self.branch, "title": title, "column": "Blocked",
                    "class": "S4" if kind == "landing" else "S6", "action": "raise", "rule": "r", "since": now,
                    "evidence": [], "host": host}
        res = {"stalls": [stall("landing", "the stop"), stall("run", "the run's ask"),
                          stall("landing", "a peer's stop", host="peerhost")], "skipped": [], "notes": []}
        entry = {"repo": "repo", "branch": self.branch, "guarded": False}
        with patch("stalls.judge", return_value=res), patch.object(stuck, "cards", return_value=[entry]), \
                patch.object(helm_render, "stall_gone", return_value=False):
            cards, _ = helm_render.stall_cards()
        self.assertEqual(sorted(c["title"] for c in cards),
                         sorted(["the run's ask", "a peer's stop", self.branch + " · stuck"]))
        with patch("stalls.judge", return_value=res), patch.object(stuck, "cards", side_effect=ValueError("x")), \
                patch.object(helm_render, "stall_gone", return_value=False):
            cards, judged = helm_render.stall_cards()
        self.assertEqual(len(cards), 3)
        self.assertIn("stuck ships", judged["error"])

    def _stop_and_pr(self, with_pr, with_stop=True):
        """The key's census as wanted() reads it: the landing stop chain_stuck converts, and a pr stuck row at its head."""
        sha = self.git("rev-parse", self.branch)
        s = {"key": ["testhost", self.branch, sha], "key_kind": "landing", "repo": "repo", "branch": self.branch,
             "tip": sha, "repo_path": str(self.repo), "worktree": str(self.repo), "class": "S4", "host": "testhost",
             "since": time.time() - 5000, "title": "demo stop"}
        _, ls, lline = lander.chain_stuck(s, {"action": "wait", "why": "the lander's key is stuck"}, False, True, "armed", False)
        dec = [(ls, lline, None)] if with_stop else []
        if with_pr:
            base = {"repo": "repo", "branch": self.branch, "host": "testhost", "tip": sha, "repo_path": str(self.repo),
                    "guarded": False, "evidence": ["pr stuck: #7 red"], "since": time.time(), "title": "PR red"}
            prs = lander.lander_stall(base, "a required check red on a ready PR", run_id=lander.PR_RUN + sha, pr=7)
            dec.append((prs, {"action": "raise", "why": "pr stuck lists a required check red"}, None))
        return lambda res, d, m, t, fetch=True: REAL_WANTED(res, dec, tick.Memory([]), t, fetch=False)

    def test_drop_after_a_pr_row_opened_the_issue(self):
        # round-2 build review: the issue opened from the PR row (src prs, pr:<head>); after the drop the PR is held,
        # so pr stuck sends no row, and the landing stop (src launches, <tip>) on the same commit must stay retired
        rc = SimpleNamespace(live=lambda reap: [])
        common = [patch.object(tick, "yard_here", return_value=True),
                  patch.object(tick, "_owned_hosts", return_value={"testhost"}),
                  patch.object(helmlib, "list_plans", return_value=[]), patch.object(tick, "_load", return_value=rc)]
        for c in common:
            c.start()
        self.addCleanup(lambda: [c.stop() for c in reversed(common)])
        with patch.object(tick, "wanted", side_effect=self._stop_and_pr(True)):
            self.run_pass()
        self.assertEqual(self.last().get("src"), "prs")
        self.label("owner-login", "drop")
        with patch.object(tick, "wanted", side_effect=self._stop_and_pr(True)):
            self.run_pass()
        self.assertEqual(self.last()["state"], "closed")
        for _ in range(3):
            with patch.object(tick, "wanted", side_effect=self._stop_and_pr(False)):
                self.run_pass()
        self.assertEqual([i["state"] for i in self.api.issues.values()], ["closed"])

    def test_a_key_stuck_before_its_episode_time_comes_due(self):
        # round-2 build review: an entry stuck before `lander stuck` stamped stuck_at, with no first stop either
        self.afr.lander_update(self.key, lambda e: e.pop("stuck_at", None))
        policy = {"notify": {"stall": [{"via": "github-issue", "after": "10m"}]}}
        with patch.object(surfaces, "snapshot", return_value=json.dumps(policy)):
            for _ in range(2):
                self.run_pass()
            self.assertEqual(len(self.api.issues), 0)
            tick._escalate(self.res, [], tick.Memory([]), time.time() + 1800, False)
        self.assertEqual(len(self.api.issues), 1)
        self.assertEqual(stuck.episode_of({"first_stop": "2026-12-01T00:00:00+00:00"}), 1796083200.0)
        self.assertEqual(stuck.episode_of({"stuck_at": 5.0, "first_stop": 9}), 5.0)
        self.assertEqual(stuck.episode_of({"first_stop": None}), 0)

    def test_label_cutoff_never_moves_with_the_row(self):
        row = {"issue": 1, "episode": 0, "label_since": 1000.0, "t": 5000.0}
        self.api.events.append({"id": 9, "event": "labeled", "actor": {"login": "owner-login"},
                                "label": {"name": "drop"}, "created_at": "1970-01-01T00:33:20Z"})   # 2000
        with patch.object(self.api, "logbook", return_value=("example/logbook", None), create=True):
            ev, why = stuck.event(self.api, "example/logbook", row)
        self.assertIsNone(why)
        self.assertEqual(ev["id"], 9)

    def test_merge_resets_a_branch_behind_the_merged_head(self):
        # round-2 build review: the PR was pushed on from elsewhere, so the local tip is behind the merged head
        self.run_pass()
        tip = self.git("rev-parse", self.branch)
        later = self.git("commit-tree", tip + "^{tree}", "-p", tip, "-m", "pushed on elsewhere")
        self.api.pr.update(state="closed", merged_at="2026-12-05T00:00:00Z")
        self.api.pr["head"]["sha"] = later
        self.run_pass()
        self.assertEqual(self.last()["state"], "closed")
        self.assertIsNone(self.afr.lander_read()[self.key]["state"])

    def test_finished_drop_card_says_so(self):
        self.run_pass()
        self.label("owner-login", "drop")
        rc = SimpleNamespace(live=lambda reap: [])
        with patch.object(tick, "_load", return_value=rc):
            self.run_pass()
        self.assertEqual(self.last()["state"], "closed")
        card = stuck.cards()[0]
        self.assertIn("dropped", card["why"])

    def test_plain_reset_leaves_no_id_and_is_pruned(self):
        e = self.afr.fresh_entry()
        self.afr.reset_entry(e)
        self.assertNotIn("reset_id", e)
        self.afr.reset_entry(e, "a" * 32)
        self.assertEqual(e["reset_id"], "a" * 32)

    def test_real_dispatch_requires_queue_and_peer_receipts(self):
        root = BIN.parents[1] / "wharf-runs/bin"
        q = T / "cancel-queue.py"
        q.write_text('''import argparse, os
import sys
assert sys.argv[1] == "cancel", sys.argv
p = argparse.ArgumentParser()
for key in ("repo", "branch", "host", "cap", "jobbin", "prefix", "launchctl", "rch", "prefix-previous"):
    p.add_argument("--" + key)
p.parse_args(sys.argv[2:])
print("queue unreadable or cancel pending" if os.environ["CANCEL_QUEUE_RC"] == "4" else "nothing queued")
sys.exit(int(os.environ["CANCEL_QUEUE_RC"]))
''')
        ssh = T / "cancel-ssh"
        ssh.write_text('''#!/usr/bin/env python3
import os, sys
assert "DISPATCH_CANCEL_CONFIRM=1" in sys.argv[-1] and " --cancel" in sys.argv[-1], sys.argv
print(os.environ.get("CANCEL_PEER_REPLY", "dispatch: cancellation confirmed"))
sys.exit(int(os.environ.get("CANCEL_PEER_RC", "0")))
''')
        ssh.chmod(0o755)
        lc = T / "cancel-launchctl"
        lc.write_text("#!/bin/sh\nexit 1\n")
        lc.chmod(0o755)
        env = dict(os.environ, DISPATCH_DEFAULT_ON="", DISPATCH_HOST="testhost", DISPATCH_QUEUE_BIN=str(q),
                   DISPATCH_LAUNCHCTL=str(lc), DISPATCH_SSH=str(ssh), DISPATCH_CANCEL_CONFIRM="1", CANCEL_QUEUE_RC="1")
        def cancel(**kw):
            return subprocess.run([str(root / "dispatch"), self.branch, "--repo", str(self.repo), "--cancel"],
                                  capture_output=True, text=True, timeout=30, env=dict(env, **kw))
        for rc in ("0", "1"):
            r = cancel(CANCEL_QUEUE_RC=rc)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn(stuck.CANCEL_RECEIPT, r.stdout)
        r = cancel(CANCEL_QUEUE_RC="4")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        self.assertNotIn(stuck.CANCEL_RECEIPT, r.stdout)
        r = cancel(CANCEL_QUEUE_RC="4", DISPATCH_CANCEL_CONFIRM="")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)   # legacy best effort remains unchanged
        for rc, reply in (("255", "unreachable"), ("4", "outbox pending"), ("0", "queue unreadable"), ("0", "old peer: cancelled")):
            r = cancel(DISPATCH_DEFAULT_ON="buildbox", CANCEL_PEER_RC=rc, CANCEL_PEER_REPLY=reply)
            self.assertEqual(r.returncode, 4, r.stdout + r.stderr)
        r = cancel(DISPATCH_DEFAULT_ON="buildbox")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(stuck.CANCEL_RECEIPT, r.stdout)
        r = cancel(DISPATCH_DEFAULT_ON="unknown-host")
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)

    def test_queue_receipt_waits_for_remaining_entries_and_unread_stores(self):
        q = tick._load("stuck_cancel_queue", BIN.parents[1] / "wharf-runs/bin/dispatch-queue")
        a = SimpleNamespace(qid=None, repo=str(self.repo), branch=self.branch, no_fleet=False, fleet_only=False,
                            for_session=None, repo_default=False)
        store = SimpleNamespace(name="fixture", offline=False)
        entry = {"state": "running", "running_on": "buildbox"}
        with patch.object(q, "stores", return_value=[]), patch.object(q, "host_name", return_value="testhost"), \
                patch.object(q, "caller_unattended", return_value=False), patch.object(q, "ledger", return_value=False), \
                patch.object(q, "find", return_value=[(store, "key", entry, None)]), patch.object(q, "cancel_entry", return_value=False):
            with patch.dict(os.environ, DISPATCH_CANCEL_CONFIRM="1"):
                self.assertEqual(q.cmd_cancel(a, {}), 4)
            with patch.dict(os.environ, DISPATCH_CANCEL_CONFIRM=""):
                self.assertEqual(q.cmd_cancel(a, {}), 0)
            def hits(repo, branch, torn, judged, **kw):
                torn.append((store, "unread"))
                return [(store, "key", dict(entry, state="queued"), None)]
            with patch.object(q, "find", side_effect=hits), patch.object(q, "cancel_entry", return_value=True), \
                    patch.dict(os.environ, DISPATCH_CANCEL_CONFIRM="1"):
                self.assertEqual(q.cmd_cancel(a, {}), 4)
        offline = SimpleNamespace(name="fixture", offline=True, view=lambda: ({}, "queue unavailable"))
        with patch.object(q, "stores", return_value=[offline]), patch.object(q.common, "read_registry", return_value=({}, False)), \
                patch.dict(os.environ, DISPATCH_CANCEL_CONFIRM="1"):
            self.assertEqual(q.cmd_cancel(a, {}), 4)   # an empty cached store is no authoritative absence


if __name__ == "__main__":
    unittest.main()
