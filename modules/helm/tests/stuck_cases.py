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
ME = {"login": "machine-bot"}   # the registry's machine account: this host's token


class API:
    def __init__(self):
        self.calls, self.issues, self.events, self.last_id = [], {}, [], 1000
        self.pr = {"number": 7, "state": "open", "head": {"ref": "claude/test/2026-11-09-demo", "sha": "old"},
                   "body": helmlib._common().CI_HOLD_NOTE, "labels": [{"name": "lander-hold"}]}

    def logbook(self):
        return "example/logbook", None

    def rung_road(self, via):
        assert via == "github-issue"
        return True, None

    def push(self, via, title, body):
        n = len(self.issues) + 1
        self.issues[n] = {"number": n, "body": body, "state": "open", "user": ME, "created_at": self.stamp(), "said": [], "moved": []}
        return {"road": "github-issue", "issue": n, "said": "opened"}

    def issue_state(self, number, state, comment):
        """The road of an issue whose body names no writer."""
        self.calls.append(("state", number, state, comment))
        self.issues[number]["state"] = state
        return True, None

    def stamp(self):
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def new_id(self):
        self.last_id += 1
        return self.last_id

    def issue_comment(self, repo, number, body, comment_id=None, op=None, reposted=None):
        found, _ = self.comment_by_op(repo, number, op)
        if not found:
            _, row, _ = self.gh_api("POST", "/repos/%s/issues/%d/comments" % (repo, number), {"body": body})
            row["op"], found = op, row["id"]
        return found, None

    def comment_by_op(self, repo, number, op):
        return next((c["id"] for c in self.issues[number]["said"] if c.get("op") == op), None), None

    def notes(self, number, state):
        """The texts of issue NUMBER's notes that say STATE (open or cleared), oldest first."""
        c = helmlib._common()
        return [x["body"] for x in self.issues[number]["said"] if (c.subject_of(x["body"]) or {}).get("state") == state]

    def gh_api(self, method, path, body=None):
        if self.calls and self.calls[-1][1] == "/user":
            assert path != "/user", "a viewer is asked once before a note, and once before a state change"
        self.calls.append((method, path, body))
        if path == "/user":
            return 200, dict(ME), None
        if path.startswith("/repos/example/logbook/issues?state=open&labels=stall&"):   # the topics' listing (issue-loop S36)
            assert method == "GET" and path.endswith("&per_page=100&page=1")
            return 200, [{k: v for k, v in x.items() if k not in ("said", "moved")} for x in copy.deepcopy(self.issues).values()
                         if x["state"] == "open"], None
        hit = re.fullmatch(r"/repos/example/logbook/issues/(\d+)(/comments|/events)?(\?per_page=100&page=1)?", path)
        it = self.issues.get(int(hit.group(1))) if hit else None
        if it and method == "PATCH":
            it["state"] = body["state"]
            it["moved"].append({"id": self.new_id(), "event": "closed" if body["state"] == "closed" else "reopened",
                                "actor": ME, "created_at": self.stamp()})
            return 200, {}, None
        if it and method == "POST":
            it["said"].append({"id": self.new_id(), "body": body["body"], "user": ME, "created_at": self.stamp()})
            return 201, it["said"][-1], None
        if it and hit.group(2) == "/comments":
            return 200, copy.deepcopy(it["said"]), None
        if it and not hit.group(2):
            return 200, dict(copy.deepcopy({k: v for k, v in it.items() if k not in ("said", "moved")}), comments=len(it["said"])), None
        if "/events?" in path:
            assert method == "GET" and "per_page=100&page=" in path
            return 200, copy.deepcopy(self.events + (it["moved"] if it else [])), None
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


def writer(s):
    """The writer a stall's own row is: this yard and its key."""
    return helmlib._common().note_writer("helm", helmlib.host(), tick._k(["stall", s["key_kind"], s["key"]]))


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
assert os.environ.get("REGATTA_QUEUE_ACTOR") == "tick", "a stuck ship's queue moves are the tick's (queue-root-cause S14)"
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

    def test_revision_from_origins_ref_holds_its_head(self):
        tip = self.git("rev-parse", self.branch)
        self.git("update-ref", "refs/remotes/origin/" + self.branch, tip)
        self.git("branch", "-D", self.branch)
        self.addCleanup(self.git, "branch", self.branch, tip)
        self.addCleanup(self.git, "update-ref", "-d", "refs/remotes/origin/" + self.branch)
        self.run_pass()
        self.assertEqual(self.last()["source_tip"], "")   # origin's cached ref may be an older incarnation's
        tick.append_escalation(dict(self.last(), run=tip))
        self.label("owner-login")
        self.run_pass()
        self.assertTrue(self.last()["action_done"])
        self.assertTrue(self.last()["revision"])
        tick.append_escalation(dict(self.last(), state="closed", stuck=False, label_action=None, action_done=None, issue=2))
        s = {"repo": "repo", "branch": self.branch, "tip": tip, "since": time.time() + 10}
        self.assertTrue(stuck.revision_holds(s, pr=True))
        self.assertFalse(stuck.revision_holds(dict(s, tip="f" * 40), pr=True))

    def test_an_unread_sweep_keeps_its_card(self):
        self.afr.lander_path().unlink()
        key = ["lander", "repo", self.branch]
        ek = tick._k(["stall", "lander", key])
        card = {"kind": "stall", "key": key, "key_kind": "lander", "src": "orphans", "class": "S5", "rule": "held orphan",
                "run": "orphan:" + "a" * 40, "stop_at": 1.0, "since": 1.0, "after": 0, "ready": True, "title": "a held PR",
                "body": ["held"], "guarded": False, "ladder": "stall", "floor": 0, "frozen": 0, "stall": {}}
        ships = {"ships": True, "plans": set(), "answered": set()}
        def at(want, hours, **unread):
            self.res["unread"] = unread
            with patch.object(tick, "wanted", return_value=(want, ships)):
                tick._escalate(self.res, [], tick.Memory([]), time.time() + hours * 3600, False)
            return self.api.issues[1]["state"]
        self.assertEqual(at({ek: card}, 0), "open")
        for n, unread in enumerate(({"orphan_repos": ["*"]}, {"orphan_repos": ["repo"]},
                                    {"orphan_branches": [["repo", self.branch]]})):
            self.assertEqual([at({}, 2 * n + 1, **unread), at({}, 2 * n + 2, **unread)], ["open", "open"], unread)
        at({}, 8)
        self.assertEqual(at({}, 9), "closed")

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

    def test_s29_step_stall_subject_uses_registry_key_job_id_tip_and_reopen_note_updates_tip(self):
        import stalls
        c = helmlib._common()
        self.afr.lander_update(self.key, self.afr.reset_entry)
        nested = c.PROJECTS / "org" / "app-step"
        if nested.exists():
            import shutil
            shutil.rmtree(nested)
        nested.mkdir(parents=True)
        self.addCleanup(lambda: __import__("shutil").rmtree(nested, ignore_errors=True))
        def ngit(*args):
            return subprocess.run(["git", "-C", str(nested), *args], check=True, capture_output=True, text=True).stdout.strip()
        ngit("init", "-q", "-b", "main")
        (nested / "a").write_text("1")
        ngit("add", "a")
        ngit("commit", "-qm", "c1")
        br = "claude/testhost/2026-12-20-s29-step"
        ngit("checkout", "-qb", br)
        tip1 = ngit("rev-parse", "HEAD")

        t0 = time.time() - 3600
        rec1 = {"repo": str(nested), "branch": br, "topic": "s29-step", "brief_blob": "blob1",
                "started": t0, "ended": t0 + 10, "end_reason": "exit 1", "session": "sess-1",
                "queue_job_id": "job-q-77", "depth": 1, "tip": "unknown"}
        view1 = {"home": os.environ["HOME"], "raw": {"run1.json": rec1},
                 "records": {"run1.json": {"alive": False, "watcher": False, "branch": True, "branch_tip": [tip1, int(t0)]}}}
        found1, _ = stalls.judge_runs("testhost", view1, [("testhost", "run1.json", rec1)], set(), set(), t0 + 20)
        self.assertEqual(len(found1), 1)
        s1 = dict(found1[0], action="raise", raise_to="owner")
        self.assertEqual(s1["repo"], "app-step")   # board basename unchanged
        mem1 = tick.Memory([{"key_kind": "step", "key": s1["key"], "run": s1["run"], "t": t0}])
        with patch.object(tick, "wanted", side_effect=REAL_WANTED), patch.object(tick, "yard_here", return_value=True):
            tick._escalate(self.res, [(s1, {"action": "raise"}, True)], mem1, t0 + 1200, False)
            self.assertEqual(c.subject_of(self.api.issues[1]["body"]), {
                "v": 1, "kind": "step", "repo": "org/app-step", "branch": br, "tip": tip1, "job_id": "job-q-77", "writer": writer(s1)})
            # Clear across two passes: the row's own note reads cleared, and the issue closes on it.
            tick._escalate(self.res, [], mem1, t0 + 2000, False)
            tick._escalate(self.res, [], mem1, t0 + 2700, False)
            self.assertEqual(self.api.issues[1]["state"], "closed")
            self.assertEqual([c.subject_of(x)["writer"] for x in self.api.notes(1, "cleared")], [writer(s1)])
            self.assertFalse([x for x in self.api.calls if x[0] == "state"])

            # Branch advances to tip2 and stalls again (even while rec1 still holds tip1): reopen comment writes tip2.
            rec1["tip"] = tip1
            (nested / "a").write_text("2")
            ngit("add", "a")
            ngit("commit", "-qm", "c2")
            tip2 = ngit("rev-parse", "HEAD")
            self.assertNotEqual(tip1, tip2)
            view2 = {"home": os.environ["HOME"], "raw": {"run1.json": rec1},
                     "records": {"run1.json": {"alive": False, "watcher": False, "branch": True, "branch_tip": [tip2, int(t0 + 2800)]}}}
            found2, _ = stalls.judge_runs("testhost", view2, [("testhost", "run1.json", rec1)], set(), set(), t0 + 2800)
            s2 = dict(found2[0], action="raise", raise_to="owner")
            tick._escalate(self.res, [(s2, {"action": "raise"}, True)], mem1, t0 + 3500, False)
            self.assertEqual(self.api.issues[1]["state"], "open")
            reopen_note = self.api.notes(1, "open")[-1]
            self.assertTrue(reopen_note.startswith("Back on "))
            self.assertEqual(c.subject_of(reopen_note), {
                "v": 1, "kind": "step", "repo": "org/app-step", "branch": br, "tip": tip2, "job_id": "job-q-77", "writer": writer(s2),
                "state": "open"})

            # A step record without queue_job_id and without tip omits both fields.
            br_nt = "claude/testhost/2026-12-20-s29-notip"
            rec_nt = {"repo": str(nested), "branch": br_nt, "topic": "s29-notip", "brief_blob": "blob2",
                      "started": t0, "ended": t0 + 10, "end_reason": "exit 1", "session": "sess-2", "depth": 1}
            view_nt = {"home": os.environ["HOME"], "raw": {"run2.json": rec_nt},
                       "records": {"run2.json": {"alive": False, "watcher": False, "branch": True}}}
            found_nt, _ = stalls.judge_runs("testhost", view_nt, [("testhost", "run2.json", rec_nt)], set(), set(), t0 + 20)
            s_nt = dict(found_nt[0], action="raise", raise_to="owner")
            mem_nt = tick.Memory([{"key_kind": "step", "key": s_nt["key"], "run": s_nt["run"], "t": t0}])
            tick._escalate(self.res, [(s_nt, {"action": "raise"}, True)], mem_nt, t0 + 4200, False)
            self.assertEqual(c.subject_of(self.api.issues[2]["body"]), {
                "v": 1, "kind": "step", "repo": "org/app-step", "branch": br_nt, "writer": writer(s_nt)})

    def test_s29_landing_stall_and_stuck_promotion_subjects_and_no_tip_omits_tip(self):
        import stalls
        c = helmlib._common()
        # Stuck ship from setUp (`key_kind == "lander"`) carries `kind: landing` with repo, branch and 40-hex tip.
        self.run_pass()
        head_sha = self.git("rev-parse", "refs/heads/" + self.branch)
        self.assertEqual(c.subject_of(self.api.issues[1]["body"]), {
            "v": 1, "kind": "landing", "repo": c.repo_key(str(self.repo)), "branch": self.branch, "tip": head_sha,
            "writer": writer(self.last())})

        # Promotion comment (`Stuck past the caps...`) on an already-open escalation also carries the current subject.
        old = self.last()
        for k in ("stuck", "episode", "source_tip", "findings"):
            old.pop(k, None)
        tick.append_escalation(dict(old, state="open", **{"class": "S4"}))
        self.run_pass()
        promo = [x[2]["body"] for x in self.api.calls if x[0] == "POST" and str(x[1]).endswith("/comments")][-1]
        self.assertTrue(promo.startswith("Stuck past the caps."))
        self.assertEqual(c.subject_of(promo), {
            "v": 1, "kind": "landing", "repo": c.repo_key(str(self.repo)), "branch": self.branch, "tip": head_sha,
            "writer": writer(self.last())})

        # Plain `key_kind == "landing"` from judge_launches and a landing record without a 40-hex tip.
        self.afr.lander_update(self.key, self.afr.reset_entry)
        nested = c.PROJECTS / "org" / "app-land"
        if nested.exists():
            import shutil
            shutil.rmtree(nested)
        nested.mkdir(parents=True)
        self.addCleanup(lambda: __import__("shutil").rmtree(nested, ignore_errors=True))
        def lgit(*args):
            return subprocess.run(["git", "-C", str(nested), *args], check=True, capture_output=True, text=True).stdout.strip()
        lgit("init", "-q", "-b", "main")
        (nested / "x").write_text("1")
        lgit("add", "x")
        lgit("commit", "-qm", "init")
        lbr = "claude/testhost/2026-12-20-land"
        lgit("branch", lbr)
        ltip = lgit("rev-parse", "refs/heads/" + lbr)
        af_dir = nested / ".git/claude"
        af_dir.mkdir(parents=True, exist_ok=True)
        (af_dir / "autofinished").write_text("2026-12-20T12:00:00Z never-started %s no-reply none\n" % lbr)
        t0 = time.time()
        with patch.dict(os.environ, STALLS_REPOS=str(nested)):
            l_stalls, _ = stalls.judge_launches("testhost", set(), t0)
        self.assertEqual(len(l_stalls), 1)
        ls = l_stalls[0]
        ls_notip = dict(ls, branch="claude/testhost/2026-12-20-land-notip", key=["testhost", "claude/testhost/2026-12-20-land-notip", None], tip="tip0")
        mem = tick.Memory([{"key_kind": "landing", "key": ls["key"], "run": None, "t": t0 - 1200},
                           {"key_kind": "landing", "key": ls_notip["key"], "run": None, "t": t0 - 1200}])
        with patch.object(tick, "wanted", side_effect=REAL_WANTED), patch.object(tick, "yard_here", return_value=True):
            tick._escalate(self.res, [(ls, {"action": "raise"}, True), (ls_notip, {"action": "raise"}, True)], mem, t0, False)
        self.assertEqual(c.subject_of(self.api.issues[2]["body"]), {
            "v": 1, "kind": "landing", "repo": "org/app-land", "branch": lbr, "tip": ltip, "writer": writer(ls)})
        self.assertEqual(c.subject_of(self.api.issues[3]["body"]), {
            "v": 1, "kind": "landing", "repo": "org/app-land", "branch": "claude/testhost/2026-12-20-land-notip",
            "writer": writer(ls_notip)})

    def check_revised_relay_display(self, pid, repo, doc, text, git, subject):
        """The relay's hash stays the subject's alone: the board's Later reads the question as it stands now."""
        import asklib
        import helm_render as render
        keel = render._keel()
        rkey = render.repo_name(str(repo))
        mirror = helmlib.ask_mirror(repo)

        def card(local_doc=None, legacy=False):
            state = helmlib.state(pid)
            row = state["tasks"][0]["asks"][0]
            if local_doc is not None:
                row["doc"] = str(local_doc)
            if legacy:
                row.pop("ask_hash")
            cards = render.absorb_polled(render.plan_cards(render.plan_view(state)), [])
            render.key_cards(cards)
            return next(c for c in cards if c["kind"] == "ask")

        with patch.object(helmlib, "repo_tops", return_value={rkey: [repo]}):
            first = card()
            self.assertEqual(first["hash"], subject["hash"])
            self.assertNotIn("ask_hash", first)
            snooze = [{"key": first["key"], "hash": first["hash"], "kind": "snooze", "until": None}]
            queue, later = render.decide_queue([first], snooze)
            self.assertEqual(queue["docs"][0]["open"], 0)
            self.assertEqual(len(later), 1)

            # the poll's bare mirror still holds the old question while the relayed document is revised
            self.assertFalse(mirror.exists())
            mirror.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(["git", "clone", "-q", "--bare", str(repo), str(mirror)], check=True, capture_output=True)
            self.addCleanup(lambda: __import__("shutil").rmtree(mirror, ignore_errors=True))
            revised = text.replace("Choose the storage format", "Choose the revised storage format")
            doc.write_text(revised)
            git("add", str(doc.relative_to(repo)))
            git("commit", "-qm", "revise D1 without another relay")
            new_hash = helmlib.doc_decisions(keel, revised)[1]["D1"]["hash"]
            self.assertNotEqual(new_hash, subject["hash"])
            self.assertEqual(render._ship_doc_fields(dict(first))["hash"], subject["hash"])   # the mirror is stale, and read
            for legacy in (False, True):
                with self.subTest(legacy=legacy):
                    current = card(legacy=legacy)
                    self.assertEqual(current["hash"], new_hash)
                    queue, later = render.decide_queue([current], snooze)
                    self.assertEqual(queue["docs"][0]["open"], 1)
                    self.assertEqual(later, [])
            # a relayed document gone from this host: the branch's own copy is read, never the relay's hash
            __import__("shutil").rmtree(mirror)
            self.assertEqual(card(repo / "missing.md")["hash"], new_hash)

            # Rendering current questions must not rewrite the relay's historical subject.
            state = helmlib.state(pid)
            self.assertEqual(state["tasks"][0]["asks"][0]["ask_hash"], subject["hash"])
            self.assertEqual(helmlib._common().subject_of(asklib.escalation_subject_mark({
                "kind": "ask", "key_kind": "ask", "plan": pid,
                "ask_task": state["tasks"][0], "ask_row": state["tasks"][0]["asks"][0]})), subject)

    def test_s29_standing_ask_subject_round_trips_from_relay_and_git_fallback(self):
        c = helmlib._common()
        self.afr.lander_update(self.key, self.afr.reset_entry)
        nested = c.PROJECTS / "org" / "app-ask"
        if nested.exists():
            import shutil
            shutil.rmtree(nested)
        nested.mkdir(parents=True)
        self.addCleanup(lambda: __import__("shutil").rmtree(nested, ignore_errors=True))
        def agit(*args):
            return subprocess.run(["git", "-C", str(nested), *args], check=True, capture_output=True, text=True).stdout.strip()
        agit("init", "-q", "-b", "main")
        br = "claude/testhost/2026-12-20-ask-s29"
        agit("checkout", "-qb", br)
        doc = nested / "docs/plan-2026-12-20.md"
        doc.parent.mkdir(parents=True)
        doc_body = (
            "# Plan\n\n## Decisions\n\n"
            "- **D1 — Choose the storage format**\n"
            "  - A — JSON marker in an HTML comment\n"
            "  - B — Trailer line\n\n"
            "  Reversible: yes\n\n"
            "  ➤ Recommended: A — hidden in rendered prose\n\n"
            "  ➤ Answer:\n"
        )
        doc.write_text(doc_body)
        agit("add", "docs/plan-2026-12-20.md")
        agit("commit", "-qm", "add D1")
        ask_head = agit("rev-parse", "HEAD")
        keel_mod = c.load_source("keel_s29_test", str(helmlib.peer("keel")))
        want_hash = helmlib.doc_decisions(keel_mod, doc_body, open_ids=["D1"])[1]["D1"]["hash"]
        self.assertRegex(want_hash, r"^[0-9a-f]{16}$")

        plans_dir = T / "s29-plans"
        plans_dir.mkdir(exist_ok=True)
        self.addCleanup(lambda: __import__("shutil").rmtree(plans_dir, ignore_errors=True))
        env = dict(os.environ, PLANS_DIR=str(plans_dir), DISPATCH_MODE="ask")
        r = subprocess.run([sys.executable, str(BIN / "ask"), "relay", str(doc), "D1", "--task", "s29"],
                           capture_output=True, text=True, timeout=30, env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

        with patch.dict(os.environ, PLANS_DIR=str(plans_dir)), \
                patch.object(surfaces, "snapshot", return_value=json.dumps({
                    "notify": {"stall": [{"via": "github-issue", "after": "0m"}],
                               "question": [{"via": "github-issue", "after": "0m"}]}})), \
                patch.object(tick, "wanted", side_effect=REAL_WANTED), \
                patch.object(tick, "yard_here", return_value=True):
            pids = helmlib.list_plans()
            self.assertEqual(len(pids), 1)
            st = helmlib.state(pids[0])
            self.assertEqual(st["tasks"][0]["asks"][0]["ask_hash"], want_hash)
            self.assertNotIn("ask_hash", helmlib.public(st)["tasks"][0]["asks"][0])
            tick._escalate(self.res, [], tick.Memory([]), time.time() + 2000, False)
            want_subj = {"v": 1, "kind": "ask", "repo": "org/app-ask", "branch": br,
                         "ask_head": ask_head, "ref": "docs/plan-2026-12-20.md#D1", "hash": want_hash,
                         "writer": "ask|docs/plan-2026-12-20.md#D1|" + want_hash}
            self.assertEqual(c.subject_of(self.api.issues[1]["body"]), want_subj)

            # Fallback: an older ask row written before `ask_hash` still resolves the exact hash from `ask_head`.
            import asklib
            import stalls
            old_row = dict(st["tasks"][0]["asks"][0])
            old_row.pop("ask_hash")
            fb_mark = asklib.escalation_subject_mark({
                "kind": "ask", "key_kind": "ask", "plan": pids[0], "guarded": False,
                "ask_task": st["tasks"][0], "ask_row": old_row})
            self.assertEqual(c.subject_of(fb_mark), want_subj)

            # A skipper_record plan (`repo=None`) preserves `repo` from the relay event, and a truncated re-relay
            # clears stale `ask_head` alongside `ask_hash` so the old question hash is never re-derived.
            helmlib.new_plan("skrec1", "skipper skrec1", repo=None, skipper_record=True)
            helmlib.append_event("skrec1", {
                "task": "s29", "branch": br, "status": "relayed", "ask": "docs/plan-2026-12-20.md#D1",
                "repo": str(nested), "to": "mgr1", "ask_head": ask_head, "ask_hash": want_hash, "t": 100})
            sk_st = helmlib.state("skrec1")
            self.assertIsNone(sk_st["tasks"][0]["repo"])
            self.assertNotIn("repo", helmlib.public(sk_st)["tasks"][0]["asks"][0])
            self.assertNotIn("branch", helmlib.public(sk_st)["tasks"][0]["asks"][0])
            self.assertEqual(c.subject_of(asklib.escalation_subject_mark({
                "kind": "ask", "key_kind": "ask", "plan": "skrec1", "guarded": False,
                "ask_task": sk_st["tasks"][0], "ask_row": sk_st["tasks"][0]["asks"][0]})), want_subj)
            ref = "docs/plan-2026-12-20.md#D1"

            def after(ev):
                helmlib.append_event("skrec1", dict({"task": "s29", "status": "relayed", "ask": ref}, **ev))
                return helmlib.state("skrec1")["tasks"][0]["asks"][0]

            # a report about the ask, from another checkout and trimmed to its essential keys, moves none of the identity
            long = ["docs/" + "x" * 60 + str(i) for i in range(120)]
            row = after({"repo": str(self.repo), "branch": "claude/testhost/elsewhere", "owns": long, "t": 200})
            self.assertTrue(helmlib.events("skrec1")[-1]["truncated"])
            self.assertEqual((row["repo"], row["branch"], row["ask_head"], row["ask_hash"]),
                             (str(nested), br, ask_head, want_hash))
            # a re-relay keeps its own identity through the trim; a newer head without a hash drops the older hash
            row = after({"repo": str(nested), "to": "mgr1", "ask_head": "b" * 40, "ask_hash": "f" * 16, "owns": long, "t": 300})
            self.assertEqual((row["ask_head"], row["ask_hash"]), ("b" * 40, "f" * 16))
            self.assertIsNone(row["branch"])   # the trimmed relay lost it: never the older relay's, nor the task's
            self.assertNotIn("branch", c.subject_of(asklib.escalation_subject_mark({
                "kind": "ask", "key_kind": "ask", "plan": "skrec1", "ask_task": sk_st["tasks"][0], "ask_row": row})))
            row = after({"repo": str(self.repo), "branch": "claude/testhost/elsewhere", "t": 350})
            self.assertIsNone(row["branch"])   # and a report fills no gap a relay left
            row = after({"repo": str(nested), "to": "mgr1", "ask_head": ask_head, "t": 400})
            self.assertEqual(row["ask_head"], ask_head)
            self.assertIsNone(row["ask_hash"])

            def subject():
                task = helmlib.state("skrec1")["tasks"][0]
                return c.subject_of(asklib.escalation_subject_mark({
                    "kind": "ask", "key_kind": "ask", "plan": "skrec1", "ask_task": task, "ask_row": task["asks"][0]}))
            # a re-relay whose HEAD did not read: never the older relay's commit beside the newer question
            row = after({"repo": str(nested), "branch": br, "to": "mgr1", "ask_head": None, "ask_hash": "e" * 16, "t": 500})
            self.assertIsNone(row["ask_head"])
            self.assertEqual((row["ask_hash"], row["branch"]), ("e" * 16, br))
            # a branch fit() cut names none, and a later report fills neither gap
            row = after({"repo": str(nested), "branch": br[:20] + "…", "to": "mgr1", "ask_head": None, "ask_hash": None, "t": 600})
            self.assertEqual([k for k in ("ask_head", "ask_hash", "branch") if row[k]], [])
            self.assertNotIn("branch", subject())   # nor does the subject take the task's, which the cut name reached
            row = after({"repo": str(self.repo), "branch": "claude/testhost/elsewhere", "t": 650})
            self.assertIsNone(row["branch"])
            self.assertNotIn("branch", subject())

            # a document keel refuses at that commit costs the hash alone, never the notification
            doc.write_text(doc_body + "\n- **D1 — Again**\n  - A — x\n  - B — y\n\n  ➤ Answer:\n")
            agit("commit", "-qam", "D1 twice")
            twice = agit("rev-parse", "HEAD")
            doc.write_text(doc_body)
            agit("commit", "-qam", "D1 once")
            with self.assertRaises(keel_mod.Stop):
                helmlib.doc_decisions(keel_mod, agit("show", twice + ":docs/plan-2026-12-20.md"), open_ids=["D1"])
            got = asklib.with_subject({"kind": "ask", "key_kind": "ask", "plan": "skrec1",
                                       "ask_task": sk_st["tasks"][0], "ask_row": dict(row, ask_head=twice)}, "Question")
            self.assertTrue(got.startswith("Question\n\n"))
            self.assertNotIn("hash", c.subject_of(got))

            # `_yard_stall` question stall raised to the owner and `after` queue stall carry their subjects.
            ys = stalls._yard_stall(
                "testhost", {"repo": str(nested), "branch": br, "topic": "s29"}, "r-yard",
                {"rel": "docs/plan-2026-12-20.md", "item": "D1", "ask_head": ask_head, "ask_hash": want_hash},
                [], time.time(), time.time() - 600, ["testhost", "app-ask", "s29", "deaf", "r-yard"],
                "closing line: RELAYED", ("open", "testhost", "testhost"), "mgr1", False)
            self.assertEqual(c.subject_of(asklib.escalation_subject_mark({
                "kind": "stall", "key_kind": "question", "stall": ys})), want_subj)
            # a question relayed from another branch than the run's, or from none, names its own
            for own, want in (("claude/testhost/asked", dict(want_subj, branch="claude/testhost/asked")),
                              (None, {k: v for k, v in want_subj.items() if k != "branch"})):
                ident = stalls._ask_identity({"branch": own, "ask_head": ask_head, "ask_hash": want_hash}, want_subj["ref"])
                s_own = stalls._stall("S6", "testhost", {"repo": str(nested), "branch": br, "topic": "s29"}, "r", "deaf", [],
                                      time.time(), time.time() - 600, key=["k"], key_kind="question", **ident)
                self.assertEqual(c.subject_of(asklib.escalation_subject_mark({
                    "kind": "stall", "key_kind": "question", "stall": s_own})), want)
            as_q = stalls._stall(
                "S6", "testhost", {"repo": "org/app-ask", "topic": "s29", "branch": br}, None,
                "waits on pred", [], time.time(), time.time() - 600,
                key=["testhost", "fleet:app-ask--s29", "pred"], key_kind="after",
                repo_path="org/app-ask", qid="fleet:app-ask--s29", job_id="job-af-1", tip=ask_head)
            self.assertEqual(c.subject_of(asklib.escalation_subject_mark({
                "kind": "stall", "key_kind": "after", "stall": as_q})), {
                "v": 1, "kind": "queue", "store": "fleet", "job_id": "job-af-1",
                "qid": "fleet:app-ask--s29", "repo": "org/app-ask", "branch": br, "tip": ask_head})

            self.check_revised_relay_display(pids[0], nested, doc, doc_body, agit, want_subj)

    def test_s29_failed_ask_metadata_preserves_this_and_later_notifications(self):
        import asklib
        c = asklib._common()
        bad_repo = str(self.repo / "loop")
        repo_key = c.repo_key

        def resolve(repo):
            if repo == bad_repo:
                raise RuntimeError("symlink loop")
            return repo_key(repo)

        t0 = time.time()
        rows = {}
        for name, repo in (("0-bad", bad_repo), ("1-good", str(self.repo))):
            rows[name] = {"kind": "ask", "key_kind": "ask", "class": "ask", "key": [name],
                          "title": name, "body": ["Question " + name], "rule": "unanswered",
                          "since": t0 - 1200, "after": 0, "ready": True, "ladder": "question",
                          "ask_task": {"repo": repo, "branch": self.branch},
                          "ask_row": {"ref": "docs/d.md#D1", "ask_head": "a" * 40, "ask_hash": "0123456789abcdef"}}
        with patch.object(c, "repo_key", side_effect=resolve), \
                patch.object(tick, "wanted", return_value=(rows, {"ships": True, "plans": set(), "answered": set()})), \
                patch.object(surfaces, "snapshot", return_value=json.dumps({
                    "notify": {"question": [{"via": "github-issue", "after": "0m"}]}})):
            tick._escalate(dict(self.res, asks_only=True), [], tick.Memory([]), t0, False)
        self.assertEqual(len(self.api.issues), 2)
        self.assertTrue(self.api.issues[1]["body"].startswith("Question 0-bad"))
        self.assertNotIn("regatta-subject", self.api.issues[1]["body"])
        self.assertTrue(self.api.issues[2]["body"].startswith("Question 1-good"))
        self.assertEqual(c.subject_of(self.api.issues[2]["body"])["kind"], "ask")

    def test_s29_guarded_and_scoped_stalls_and_asks_write_no_subject(self):
        import asklib
        import stalls
        c = helmlib._common()
        self.afr.lander_update(self.key, self.afr.reset_entry)
        t0 = time.time() - 3600
        sha = "c" * 40
        # 1) Guarded step, scoped step (`origin_mark`), node-local queue step (`local=...`), and guarded landing stall.
        s_guard = dict(stalls._stall("S1", "testhost", {"repo": str(c.PROJECTS / "org/g"), "branch": "claude/testhost/2026-12-20-g",
                                                        "topic": "g", "brief_blob": "b", "tip": sha, "queue_job_id": "j1"},
                                     "r1", "gone", [], t0, t0), guarded=True, action="raise", raise_to="owner")
        s_scoped = stalls._stall("S1", "testhost", {"repo": str(c.PROJECTS / "org/o"), "branch": "claude/testhost/2026-12-20-sc",
                                                    "topic": "sc", "brief_blob": "b2", "tip": sha, "origin_mark": "confidential:12345678"},
                                 "r2", "gone", [], t0, t0, action="raise", raise_to="owner")
        s_localq = stalls._stall("S1", "testhost", {"repo": str(c.PROJECTS / "org/o"), "branch": "claude/testhost/2026-12-20-lq",
                                                    "topic": "lq", "brief_blob": "b3", "tip": sha, "queue": "local=priv:o--lq"},
                                 "r3", "gone", [], t0, t0, action="raise", raise_to="owner")
        s_land_g = stalls._stall("S5", "testhost", {"repo": str(c.PROJECTS / "org/lg"), "branch": "claude/testhost/2026-12-20-lg",
                                                    "topic": "lg"}, None, "stopped", [], t0, t0,
                                 key=["testhost", "claude/testhost/2026-12-20-lg", sha], key_kind="landing",
                                 tip=sha, repo_path=str(c.PROJECTS / "org/lg"), guarded=True)
        decs = [(x, {"action": "raise"}, True) for x in (s_guard, s_scoped, s_localq, s_land_g)]
        mem = tick.Memory([{"key_kind": x["key_kind"], "key": x["key"], "run": x.get("run"), "t": t0} for x, _, _ in decs])
        with patch.object(tick, "wanted", side_effect=REAL_WANTED), patch.object(tick, "yard_here", return_value=True):
            tick._escalate(self.res, decs, mem, t0 + 1800, False)
        self.assertEqual(len(self.api.issues), 4)
        for it in self.api.issues.values():
            self.assertNotIn("regatta-subject", it["body"])

        # 2) Confidential scope in CLAUDE_REPOS_JSON and guarded standing ask also emit "" from escalation_subject_mark.
        s_conf = stalls._stall("S1", "testhost", {"repo": str(c.PROJECTS / "priv-org/sec"), "branch": "claude/testhost/2026-12-20-c",
                                                  "topic": "c", "brief_blob": "bc", "tip": sha}, "rc", "gone", [], t0, t0,
                               action="raise", raise_to="owner")
        reg_f = T / "s29-conf-reg.json"
        reg_f.write_text(json.dumps({"repos": {}, "scopes": {"priv": {"repos": ["priv-org/*"], "confidential": True}}}))
        with patch.dict(os.environ, CLAUDE_REPOS_JSON=str(reg_f)):
            self.assertEqual(asklib.escalation_subject_mark({"kind": "stall", "key_kind": "step", "stall": s_conf}), "")
        self.assertEqual(asklib.escalation_subject_mark({
            "kind": "ask", "key_kind": "ask", "guarded": True,
            "ask_task": {"repo": str(c.PROJECTS / "org/a"), "branch": "claude/testhost/2026-12-20-a", "guarded": True},
            "ask_row": {"ref": "docs/d.md#D1", "ask_head": sha, "ask_hash": "0123456789abcdef"}}), "")


class AfterCardReads(unittest.TestCase):
    def setUp(self):
        import stalls
        self.stalls = stalls
        self.log = T / "after-cards.jsonl"
        self.now = time.time()
        self.card = {"at": self.now - 60, "event": "card", "card": "after-gone", "key": "fleet:demo--step",
                     "repo": "demo", "branch": "claude/test/step", "after": "claude/test/pre"}
        self.waits = [{"branch": self.card["after"]}]
        # Keep QueueRead and Holds real; only dispatch-queue's process is synthetic.
        self.reader = stalls.queue_reader()
        self.assertIsNotNone(self.reader)
        self.addCleanup(self.log.unlink, missing_ok=True)

    def judge(self, cards, entries=(), unread=False, bad=(), first=None, judge=None):
        self.log.write_text("".join(json.dumps(card) + "\n" for card in cards))
        proc = SimpleNamespace(args=[self.reader.q, "list", "--all", "--json"], returncode=0,
                               communicate=lambda **kw: (json.dumps({"entries": entries, "unreadable": unread, "bad_stores": list(bad)}), ""))
        queued = self.stalls.QueueRead()
        with patch.object(self.stalls, "queue_log", return_value=self.log), \
             patch("queue_holds.subprocess.Popen", return_value=proc) as launch:
            if first:
                queued(*first)
            rows = (judge or self.stalls.judge_after_cards)("testhost", self.now, queued)
        return rows, queued, launch

    def test_a_predecessor_that_can_land_again_withdraws_its_card(self):
        back = {"at": self.now - 30, "event": "after-revived", "key": self.card["key"], "after": self.card["after"]}
        entry = [dict(repo="demo", branch=self.card["branch"], qid=self.card["key"], state="queued", after=self.waits)]
        self.assertEqual(len(self.judge([self.card], entry)[0]), 1)
        self.assertEqual(self.judge([self.card, back], entry)[0], [])
        self.assertEqual(len(self.judge([self.card, dict(back, after="claude/test/other")], entry)[0]), 1)
        rows = self.judge([self.card, back, dict(self.card, at=self.now - 10, redo="claude/test/pre-redo")], entry)[0]
        self.assertEqual(len(rows), 1)   # it ended again since: a new card
        self.assertIn("its redo claude/test/pre-redo merged", rows[0]["evidence"])

    def test_only_the_cards_own_unread_store_costs_its_identity(self):
        entry = dict(repo="demo", branch=self.card["branch"], qid=self.card["key"], state="queued", job_id="job-1", tip="1" * 40, after=self.waits)
        # its store lists the last fetch it had: the card stays, that fetch's job and tip do not
        rows, _, _ = self.judge([self.card], [entry], unread=True, bad=[{"store": "fleet", "keys": None}])
        self.assertEqual([(r["job_id"], r["tip"]) for r in rows], [(None, None)])
        # another store unread, and an earlier branch held by it: this card's own store read
        other = "claude/test/other"
        rows, _, _ = self.judge([self.card], [entry], unread=True, first=("demo", other),
                                bad=[{"store": "local=x", "keys": ["demo--other"]}])
        self.assertEqual([(r["job_id"], r["tip"]) for r in rows], [("job-1", "1" * 40)])

    def test_a_card_under_a_long_log_still_stands(self):
        entry = dict(repo="demo", branch=self.card["branch"], qid=self.card["key"], state="queued", job_id="job-1", tip="1" * 40, after=self.waits)
        said = [{"at": self.now, "event": "redrive-dry", "act": "send", "key": "fleet:p%d" % (i % 60)} for i in range(6000)]
        for kind in self.stalls.AFTER_CARDS:
            with self.subTest(card=kind):
                rows, _, _ = self.judge([dict(self.card, card=kind)] + said, [entry])
                self.assertEqual([r["job_id"] for r in rows], ["job-1"])

    def test_a_card_whose_step_waits_no_more_is_skipped(self):
        entry = dict(repo="demo", branch=self.card["branch"], qid=self.card["key"], state="queued", job_id="job-1", tip="1" * 40, after=self.waits)
        other = {"branch": self.card["after"], "repo": "lib"}
        for want, card, kw in ((1, {}, {}), (0, {}, {"after_clear_at": self.now}), (0, {}, {"state": "running"}), (0, {}, {"state": "parked"}),
                               (0, {}, {"after": None}), (0, {}, {"after": [{"branch": "claude/test/new"}]}), (0, {}, {"after": [other]}),
                               (1, {"after": "lib:" + self.card["after"]}, {"after": [other]}), (1, {}, {"queued_at": self.now})):
            with self.subTest(card=card, entry=kw):
                rows, _, _ = self.judge([dict(self.card, **card)], [dict(entry, **kw)])
                self.assertEqual(len(rows), want)

    def test_no_eligible_after_card_does_not_read_queue(self):
        for cards in ([], [dict(self.card, card="queue-failed")],
                      [dict(self.card, at=self.now - 8 * 86400)], [dict(self.card, branch="")]):
            with self.subTest(cards=cards):
                rows, queued, launch = self.judge(cards)
                self.assertEqual(rows, [])
                self.assertFalse(queued.made)
                launch.assert_not_called()

    def test_eligible_cards_share_one_queue_read_and_keep_subject_fields(self):
        cards = [self.card, dict(self.card, key="fleet:demo--next", branch="claude/test/next", card="after-overdue")]
        entries = [dict(repo="demo", branch=c["branch"], qid=c["key"], state="queued", after=self.waits,
                        job_id="job-" + str(i), tip=str(i + 1) * 40) for i, c in enumerate(cards)]
        rows, queued, launch = self.judge(cards, entries)
        self.assertEqual(len(rows), 2)
        self.assertIsNone(queued.last_bad)
        launch.assert_called_once()
        self.assertEqual(launch.call_args[0][0][-3:], ["list", "--all", "--json"])
        self.assertEqual({r["branch"]: (r["job_id"], r["tip"]) for r in rows},
                         {e["branch"]: (e["job_id"], e["tip"]) for e in entries})

    def test_queue_account_stall_takes_no_identity_from_an_unread_store(self):
        entry = dict(repo="demo", branch=self.card["branch"], qid=self.card["key"], state="queued", job_id="job-1",
                     tip="1" * 40, args=["--account", "acct-cool"], **{"from": "testhost"})
        logins = SimpleNamespace(returncode=0, stdout=json.dumps([{"label": "acct-cool", "why": "cooling down"}]))

        def accounts(host, now, queued):
            queued(None, None)   # an earlier reader made this pass's one read
            with patch.object(self.stalls.subprocess, "run", return_value=logins):
                return self.stalls.judge_queue_accounts(host, queued, now)

        for bad, want in (([], ("job-1", "1" * 40)), ([{"store": "local=x", "keys": []}], ("job-1", "1" * 40)),
                          ([{"store": "fleet", "keys": None}], (None, None))):
            with self.subTest(bad=bad), patch.dict(os.environ, STALLS_ACCOUNT="account"):
                rows, _, _ = self.judge([], [entry], unread=bool(bad), bad=bad, judge=accounts)
                self.assertEqual([(r["job_id"], r["tip"]) for r in rows], [want])

    def test_queue_account_stall_of_a_scope_store_is_guarded(self):
        logins = SimpleNamespace(returncode=0, stdout=json.dumps([{"label": "acct-cool", "why": "cooling down"}]))

        def accounts(host, now, queued):
            with patch.object(self.stalls.subprocess, "run", return_value=logins):
                return self.stalls.judge_queue_accounts(host, queued, now)

        for qid, want in (("local=x:demo--step", True), ("scope=x:demo--step", True), (self.card["key"], False)):
            entry = dict(repo="demo", branch=self.card["branch"], qid=qid, state="queued",
                         args=["--account", "acct-cool"], **{"from": "testhost"})
            queued = SimpleNamespace(made=True, last_bad=None, entries=lambda e=entry: [e])
            with self.subTest(qid=qid), patch.dict(os.environ, STALLS_ACCOUNT="account"), \
                    patch.object(self.stalls, "_queue_bad_stores", return_value=[]):
                self.assertEqual([bool(r.get("guarded")) for r in accounts("testhost", self.now, queued)], [want])

    def test_gone_card_is_skipped_and_unread_queue_keeps_stall_without_identity(self):
        rows, _, launch = self.judge([self.card])
        self.assertEqual(rows, [])
        launch.assert_called_once()
        rows, queued, launch = self.judge([self.card], unread=True)
        self.assertEqual(len(rows), 1)
        self.assertTrue(queued.last_bad)
        self.assertIsNone(rows[0]["job_id"])
        self.assertIsNone(rows[0]["tip"])
        launch.assert_called_once()


if __name__ == "__main__":
    unittest.main()
