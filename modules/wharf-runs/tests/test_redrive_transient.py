#!/usr/bin/env python3
"""park-wakes-redo S10: prove kind-3 (transient) service recovery before requeue (redrive.py's transient_wake).

Drives GitHub's 5xx and the owner's missing or stale routing verdict through the real pass, a vendor end's settle and
dispatch-rc's slot_data reader on synthetic repos and stores; GitHub alone is a stand-in.
Also covers S10 carry notes from S2, S4, S5, S7 and S24. Run by test_queue.sh, or alone. Every name is synthetic."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
DROP = ("CLAUDE", "DISPATCH_", "REGATTA_", "AUTOFINISH", "SKIPPER", "WEEKLY_RUN", "GIT_", "ASK_", "PLAN_", "HARNESS_",
        "HELM_", "SPACESHEEP", "MEMO_", "SRT_", "CHECK_LOGS")
NOW, LIVE, TIP = 1_800_000_000, os.getpid(), "a" * 40
HEX_ID, HEX_EM = "1" * 64, "2" * 64
DOWN = {"kind": "http", "service": "github", "op": "pulls", "status": 503, "lease": 5}
CUT = {"host": "buildbox", "at": 1, "end": 2, "outcome": "held", "cls": "unfinished", "code": "other", "session": "s1"}
ROUTE = {"kind": "routing", "service": "antigravity", "lease": 5}
SCOPES = {"dock": {"repos": ["shop"], "yard": "laptop"}}


class Reply(io.BytesIO):
    def __enter__(self):
        return self


class TransientPass(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if "t" in TransientPass.__dict__:
            return
        cls, top = TransientPass, tempfile.TemporaryDirectory()
        unittest.addModuleCleanup(top.cleanup)
        cls.t = t = Path(top.name).resolve()
        for d in ("user", "cfg/regatta", "cfg/wharf-runs", "cfg/wharf", "cfg/lighthouse", "proj", "slots"):
            (t / d).mkdir(parents=True)
        gcfg = t / "gitconfig"
        gcfg.write_text("[user]\n\tname = Test\n\temail = t@t\n[init]\n\tdefaultBranch = main\n"
                        "[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n")
        cls.qgit = t / "queue.git"
        cls.origin = t / "origin.git"
        cls.repo = t / "proj/shop"
        cls.branch = "claude/laptop/2026-12-26-blip"
        cls._git(t, gcfg, "init", "-q", "--bare", "-b", "main", str(cls.qgit))
        cls._git(t, gcfg, "init", "-q", "--bare", "-b", "main", str(cls.origin))
        cls._git(t, gcfg, "clone", "-q", str(cls.origin), str(cls.repo))
        (cls.repo / "f").write_text("x\n")
        cls._git(cls.repo, gcfg, "add", "f")
        cls._git(cls.repo, gcfg, "commit", "-qm", "init")
        cls._git(cls.repo, gcfg, "push", "-q", "origin", "HEAD:main")
        cls._git(cls.repo, gcfg, "checkout", "-q", "-B", cls.branch)
        (cls.repo / "work").write_text("w\n")
        cls._git(cls.repo, gcfg, "add", "work")
        cls._git(cls.repo, gcfg, "commit", "-qm", "work")
        cls.live_sha = cls._git(cls.repo, gcfg, "rev-parse", "HEAD")
        cls._git(cls.repo, gcfg, "push", "-q", "origin", "HEAD:" + cls.branch)
        cls._git(cls.repo, gcfg, "fetch", "-q", "origin")
        for key, text in (("home", ROOT), ("regatta/projects", t / "proj"), ("wharf-runs/queue-repo", cls.qgit),
                          ("wharf-runs/hosts-sample", "off"), ("lighthouse/ff-sweep", "off"),
                          ("wharf-runs/slot-share", t / "slots"), ("wharf-runs/redrive", "on")):
            (t / "cfg" / key).write_text("%s\n" % text)
        (t / "cfg/wharf/repos.json").write_text(json.dumps({"repos": {"shop": {}}, "scopes": SCOPES}))
        env = {k: v for k, v in os.environ.items() if not k.startswith(DROP)}
        env.update(HOME=str(t / "user"), REGATTA_CONFIG=str(t / "cfg"), REGATTA_HOME=str(ROOT),
                   CLAUDE_REPOS_JSON=str(t / "cfg/wharf/repos.json"), ACCOUNTS_FILE=str(t / "no-accounts.json"),
                   GIT_CONFIG_GLOBAL=str(gcfg), DISPATCH_HOST="laptop", DISPATCH_QUEUE_NOW=str(NOW),
                   ASK_NO_KEY_FILES="1", SPACESHEEP_KEY="k", SPACESHEEP_URL="https://talk.example",
                   MEMO_SHEEP_BIN="", TZ="UTC", BUILDERCOIN_PUBLISH="off", PYTHONDONTWRITEBYTECODE="1")
        p = patch.dict(os.environ, env, clear=True)
        p.start()
        unittest.addModuleCleanup(p.stop)
        sys.path[:0] = [str(ROOT / "modules/regatta/tests"), str(ROOT / "modules/regatta/hooks")]
        import own_config
        own_config.own(t, "test_redrive_transient.py")
        import common
        cls.q = common.load_source("dq_redrive_s10", str(ROOT / "modules/wharf-runs/bin/dispatch-queue"))
        cls.r = cls.q.redrive_lib()
        cls.hc = cls.q.hold_mod()
        cls.ask, why = cls.q.helm_ask()
        assert cls.ask, why
        cls.store = cls.q.Fleet(str(cls.qgit))
        cls.me = cls.q.rc_mod()._me()
        (t / "slots" / cls.me).mkdir(parents=True, exist_ok=True)
        cls.runs_json = t / "slots" / cls.me / "runs.json"

    @staticmethod
    def _git(cwd, gcfg, *args):
        env = dict(os.environ, GIT_CONFIG_GLOBAL=str(gcfg))
        return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True, check=True, env=env).stdout.strip()

    def setUp(self):
        self.clock = [NOW]
        self.posts, self.events, self.cards = [], [], []
        self.reply = b'{"ok": true, "id": "m1"}'
        self.asked, self.answer, real_git_in = [], (200, []), self.q.git_in
        (self.t / "cfg/wharf-runs/redrive").write_text("on\n")
        (self.t / "cfg/wharf-runs/redrive-per-pass").unlink(missing_ok=True)
        (self.q.qdir() / "redrive-next.json").unlink(missing_ok=True)
        (self.q.qdir() / "cards.json").unlink(missing_ok=True)
        self.runs_json.unlink(missing_ok=True)
        self.q._DOWN.clear()
        self.q._FRESH.clear()
        for f in (self.t / "user").rglob("*.json"):
            f.unlink()
        self.skipper("laptop", "dock", "sk-dock")
        for p in (patch.object(self.q, "now", lambda: self.clock[0]),
                  patch.object(self.q.common, "api", lambda m, p, **kw: (self.asked.append((m, p, kw.get("_plain"))), self.answer)[1]),
                  patch.object(self.q, "git_in", lambda wt, *a, **kw: (0, "https://github.com/octo/shop.git")
                               if a == ("config", "--get", "remote.origin.url") else real_git_in(wt, *a, **kw)),
                  patch.object(self.q, "claims_here", lambda: True),
                  patch.object(self.q, "caller_unattended", lambda: False),
                  patch.object(self.q, "retirement_view", lambda cached=False: {}),
                  patch.object(self.q, "handback_bounds", lambda: {"wait": 600, "wait_max": 7200, "park": 5}),
                  patch.object(self.q, "event", lambda kind, **kw: self.events.append((kind, kw))),
                  patch.object(self.q, "logbook_card", lambda kind, qid, e, why, skip=None: (self.cards.append((kind, qid, why)), True)[1]),
                  patch.object(self.ask.asklib.urllib.request, "urlopen", self._post)):
            p.start()
            self.addCleanup(p.stop)

    def _post(self, req, timeout=None):
        self.posts.append(json.loads(req.data))
        return Reply(self.reply)

    def skipper(self, host, scope, sid):
        d = self.t / "user/Library/Logs/claude-weekly/manager"
        d.mkdir(parents=True, exist_ok=True)
        (d / ("%s-%s.json" % (host, scope))).write_text(json.dumps(
            {"session": sid, "scope": scope, "host": host, "pid": LIVE, "name": "skipper", "space": "sp-" + sid, "account": ""}))
        sd = self.t / "user/.claude/sessions"
        sd.mkdir(parents=True, exist_ok=True)
        (sd / (sid + ".json")).write_text(json.dumps({"sessionId": sid, "pid": LIVE, "name": sid, "status": "idle", "updatedAt": 1}))

    def ns(self):
        return SimpleNamespace(**vars(self.q))

    def put(self, *entries, keys=None):
        items = dict(zip(keys or ["j%d" % i for i in range(len(entries))], entries))
        top = "--git-dir=%s" % self.qgit
        rows = "".join("100644 blob %s\t%s.json\n" % (
            subprocess.run(["git", top, "hash-object", "-w", "--stdin"], input=json.dumps(e), capture_output=True, text=True, check=True).stdout.strip(),
            k) for k, e in sorted(items.items()))
        sub = subprocess.run(["git", top, "mktree"], input=rows, capture_output=True, text=True, check=True).stdout.strip()
        tree = subprocess.run(["git", top, "mktree"], input="040000 tree %s\tqueue\n" % sub, capture_output=True, text=True, check=True).stdout.strip()
        cid = subprocess.run(["git", top, "commit-tree", tree, "-m", "fixture"], capture_output=True, text=True, check=True).stdout.strip()
        subprocess.run(["git", top, "update-ref", self.q.REF, cid], check=True)
        self.q._FRESH.clear()

    def at(self, k="j0"):
        self.q._FRESH.clear()
        return self.store.entries()[k]

    def job(self, n=1, park=None, **kw):
        p = dict({"cls": "job", "by": "buildbox", "at": NOW - 3600, "code": "other", "why": "HTTP 503 from GitHub", "wake": None},
                 **(park or {}))
        e = {"id": "id-%d" % n, "job_id": "%032x" % n, "repo": str(self.repo), "kind": "build", "state": "parked",
             "branch": self.branch, "topic": "blip", "lease_n": 5, "park_gen": 1, "queued_at": NOW - 9000,
             "priority": "high", "host": "buildbox", "pin_kind": "typed", "needs": ["keep"],
             "after": [{"branch": "claude/laptop/2026-12-20-dep"}], "step_since": 0, "attempts": 3, "tip": self.live_sha,
             "history": [{"i": 0, "n": 5, "host": "buildbox", "at": 1, "end": 2, "outcome": "failed", "cls": "unknown",
                          "code": "other", "session": "s1"}],
             "args": [], "env": {}, "park": p}
        e.update(kw)
        return e

    def run_pass(self, step=0, hand=False):
        self.clock[0] += step
        self.q._FRESH.clear()
        return self.r.run(self.ns(), hand=hand)

    def verdict(self, at=NOW - 60, repo="shop", host_at=None, fence_at=None, **rv):
        """An owner's runs.json as dispatch-rc publishes it, one login allowed REPO."""
        rv = dict({"eligible": True, "why": "allowed", "at": at, "logins": [{"id": HEX_ID, "email_sha256": HEX_EM, "room": True}]}, **rv)
        return {"at": host_at or at, "cap": 3, "antigravity": {"at": at, "fence": {"at": fence_at or at, "repos": {repo: rv}}}}

    def woken(self, park=None, **kw):
        """What one pass makes of a parked job: its moves' results, why it stays, its state."""
        self.put(self.job(park=park, **kw))
        said = self.r.survey(self.ns(), self.clock[0])["parks"][0]["stays"]
        self.asked.clear()
        got = self.run_pass()
        self.assertEqual(got["unread"], [])
        return [m["result"] for m in got["moves"]], said, self.at()["state"]

    def test_github_answering_the_same_read_wakes_the_build_in_its_place(self):
        was = self.job(park={"transient": DOWN}, vendor_end_session="s1", refused_by={"buildbox": 9})
        self.put(was)
        got = self.run_pass(hand=True)
        e = self.at()
        self.assertEqual([(m["act"], m["result"]) for m in got["moves"]], [("wake", "queued")])
        self.assertEqual(self.asked, [("GET", "/repos/octo/shop/pulls?state=open&head=octo:" + self.branch.replace("/", "%2F"), True)],
                         "build-review's own PR-hold read, with no kept answer")
        self.assertEqual((e["state"], e["actor"], e["woke_n"], e["attempts"]), ("queued", "sweep", 1, 0))
        for f in ("job_id", "queued_at", "priority", "host", "pin_kind", "after", "needs", "history", "step_since", "lease_n"):
            self.assertEqual(e[f], was[f], "retained field " + f)
        self.assertEqual(e["redrive"]["tries"][self.live_sha + " other"]["n"], 1)
        self.assertNotIn("park", e)

    def test_words_alone_or_evidence_off_the_list_read_nothing(self):
        got = self.woken({"why": "HTTP 503 from https://attacker.example/health"})
        self.assertEqual((got, self.asked), (([], "its run named no service that a fresh read could prove", "parked"), []))
        for bad in (dict(DOWN, url="https://attacker.example/x"), dict(DOWN, status=404), dict(DOWN, status=True), dict(DOWN, service="unknown"),
                    dict(DOWN, op="delete"), {k: v for k, v in DOWN.items() if k != "status"}, dict(ROUTE, status=503), dict(DOWN, lease="5"),
                    {"kind": "bogus"}, ["http"], "http"):
            with self.subTest(bad=bad):
                self.assertIsNone(self.hc.transient_evidence(bad))
                self.assertEqual((self.woken({"transient": bad})[::2], self.asked), (([], "parked"), []))

    def test_an_earlier_runs_evidence_and_time_alone_prove_nothing(self):
        for lease in (4, None):
            moves, said, _ = self.woken({"transient": dict(DOWN, lease=lease)} if lease else {"transient": {k: v for k, v in DOWN.items() if k != "lease"}})
            self.assertEqual((moves, said, self.asked), ([], "the service it names failed under an earlier run", []))
        # a put, or a store's copy taken back, raises the lease number with no run
        self.assertEqual(self.woken({"transient": DOWN}, lease_n=9)[0], ["queued"])
        for answer, words in (((0, None), "no answer"), ((503, None), "HTTP 503"), ((200, {"wrong": "shape"}), "no list")):
            with self.subTest(answer=answer):
                self.answer = answer
                moves, said, state = self.woken({"transient": DOWN, "at": NOW - 47 * 3600})
                self.assertEqual((moves, state), ([], "parked"))
                self.assertIn(words, said)
                self.assertFalse(self.at().get("redrive"), "a service that does not answer spends no try")
        self.assertIn("time for proofs was spent", self.r.transient_wake(self.ns(), self.store, "j0", self.at(), self.r.time.monotonic() - 1))
        self.answer = (200, [])
        self.assertEqual(self.woken({"transient": DOWN}, park_gen=None)[0], [], "parked before its run said whether it had built")

    def test_a_newer_routing_verdict_for_its_own_repo_wakes_it(self):
        def says(data, **kw):
            self.runs_json.unlink(missing_ok=True)
            self.runs_json.write_text(data if isinstance(data, str) else json.dumps(data))
            moves, said, state = self.woken({"why": "owner routing verdict unavailable", "transient": ROUTE}, **kw)
            self.assertEqual(self.asked, [], "GitHub says nothing of it")
            return moves, said, state
        login = {"id": HEX_ID, "email_sha256": HEX_EM}
        for label, data in (
                ("same second as the park", self.verdict(NOW - 3600)), ("older than the park", self.verdict(NOW - 4000)),
                ("past its fresh time", self.verdict(NOW - 1500)), ("another repo's", self.verdict(repo="other-repo")),
                ("still refused", self.verdict(eligible=False)), ("an old file", self.verdict(host_at=NOW - 3600)),
                ("an old fence", self.verdict(fence_at=NOW - 3600)), ("no room", self.verdict(logins=[dict(login, room=False, why="full")])),
                ("a carried login's own old word", self.verdict(logins=[], carried=[dict(login, at=NOW - 3600)])),
                ("broken", "{"), ("no object", "[]"), ("a bool time", dict(self.verdict(), at=True)), ("a truthy word", self.verdict(eligible=1)),
                ("a login that does not read", self.verdict(logins=[dict(login, id="short")])), ("no block", {"at": NOW - 60, "cap": 3})):
            with self.subTest(label):
                self.assertEqual(says(data)[::2], ([], "parked"))
        self.assertIn("pinned host", says(self.verdict())[1])
        with patch.object(self.q.rc_mod(), "slot_data", side_effect=RecursionError):
            self.assertEqual(says(self.verdict(), host="laptop")[::2], ([], "parked"))
        self.assertIn("pinned host", says(self.verdict(), host="buildbox-agy")[1])
        for host in ("laptop", "laptop-agy", None):
            self.assertEqual(says(self.verdict(), host=host)[::2], (["queued"], "queued"))

    def test_what_a_launcher_recorded_reaches_the_park_and_leaves_with_it(self):
        for built in (True, False):
            running = self.job(state="running", running_on="buildbox", claimed_by="buildbox", session="s9", provider="codex")
            running.pop("park")
            cond = {f: running[f] for f in ("id", "job_id", "lease_n")}
            rec = {"outcome": "held", "built": built, "end_reason": "build-review prepare: the PR hold does not read: HTTP 503", "ended": NOW - 3600,
                   "failure_class": "unfinished", "hold_code": "other", "transient": {k: v for k, v in DOWN.items() if k != "lease"}}
            self.put(running)
            op = self.q.vendor_end_settle("j0", running, rec, str(self.repo), "buildbox", "fleet:j0", cond, {}, rec["end_reason"], False, code="other")
            self.assertEqual(self.store.do([op], "settle", defer=False), ["parked"])
            self.assertEqual(self.at()["park"]["transient"], DOWN)
            self.assertEqual(self.run_pass()["moves"][0]["result"], "queued")
            woken = self.at()
            self.assertEqual(woken.get("vendor_wake"), "redrive transient: GitHub's pull requests read again" if built else None)
            self.assertNotIn("park", woken)

    def test_the_listing_says_why_no_wake_goes_after_the_ask(self):
        self.answer = (503, None)
        self.put(self.job(park={"at": NOW - 49 * 3600, "transient": DOWN}))
        op = self.r.card_or_ask(self.ns(), self.store, "j0", self.at(), [(self.store, self.store.entries())], NOW + 60, NOW)[1]
        self.assertEqual(self.r.act(self.ns(), self.store, "j0", op, self.r.ASK, [0]), "sent")
        row = self.r.survey(self.ns(), NOW)["parks"][0]
        self.assertIn("HTTP 503", row["stays"], "not that its ask was delivered")

    def test_spent_tries_or_wakes_ask_the_skipper_and_dry_or_off_move_nothing(self):
        self.assertIn("%d tries" % self.r.TRIES, self.hc.TRIES_SPENT)
        for kw, said in ((dict(redrive={"tries": {self.live_sha + " other": {"n": 3, "waits": 0, "at": 1}}}), "3 tries of it are spent"),
                         (dict(woke_n=self.hc.WAKE_MAX), "its wakes are spent"),
                         (dict(history=[dict(CUT, i=i, n=i + 3) for i in range(3)]), "its step's unfinished runs are spent"),
                         (dict(history=[dict(CUT, i=i, n=i, cls="unknown") for i in range(6)]), "its step's attempts are spent")):
            self.posts.clear()
            self.put(self.job(park={"transient": DOWN}, **kw))
            self.assertIn(said, self.r.described(self.ns(), self.at(), self.at()["park"])["blocked"])
            self.assertEqual(([m["act"] for m in self.run_pass()["moves"]], len(self.posts)), (["send"], 1))
        self.put(self.job(23, park={"transient": DOWN}))
        for mode in ("dry", "off"):
            (self.t / "cfg/wharf-runs/redrive").write_text(mode + "\n")
            self.assertEqual([m["result"] for m in self.run_pass()["moves"]], ["dry"] if mode == "dry" else [])
            self.assertEqual(self.at()["state"], "parked")

    def test_by_evidence_s4_and_spent_describe_s7(self):
        for code in ("transient", "other"):
            with self.subTest(code=code):
                self.put(self.job(30, park={"code": code, "by_evidence": True, "transient": DOWN}))
                op = self.r.operation(self.ns(), self.store, "j0", self.at(), "wake", tip=self.live_sha, why="ok")
                self.assertIn("breaker frees", self.r.commit(self.ns(), self.store, op))
                self.assertEqual(self.at()["state"], "parked")
                # Once tries are spent, ask still goes out with the "may run twice" caution preserved
                self.posts.clear()
                self.put(self.job(31, park={"code": code, "by_evidence": True, "transient": DOWN},
                                  redrive={"tries": {self.live_sha + " " + code: {"n": 3, "waits": 0, "at": 1}}}))
                self.assertEqual(([m["act"] for m in self.run_pass()["moves"]], len(self.posts)), (["send"], 1))
                self.assertIn("may run twice", self.posts[0]["text"])
        # S7: describe(..., spent=True) offers _READ for builds on their branch (ci, review-held, vendor_built)
        for park in ({"code": "ci", "wake": "ci"}, {"code": "review-held"}, {"code": "transient", "vendor_built": True}):
            d = self.hc.describe({"kind": "build", "state": "parked"}, park, spent=True)
            self.assertEqual((d["actor"], d["move"]), ("skipper", self.hc._READ), park)
        d_plain = self.hc.describe({"kind": "build", "state": "parked"}, {"code": "transient"}, spent=True)
        self.assertEqual((d_plain["actor"], d_plain["move"]), ("skipper", self.hc._REDO))

    def test_s5_used_counted_before_act_returns_and_unjudged_listing(self):
        # 1) Fault in bookkeeping after commit still counts against redrive-per-pass=1
        (self.t / "cfg/wharf-runs/redrive-per-pass").write_text("1\n")
        self.put(self.job(40, park={"code": "no-commit", "at": NOW - 7200}),
                 self.job(41, park={"code": "no-commit", "at": NOW - 3600}))
        with patch.object(self.r, "settle", side_effect=RuntimeError("bookkeeping boom")):
            got = self.run_pass()
        self.assertEqual((got["left"], len(self.posts), len(got["unread"])), (1, 1, 1),
                         "first ask faulted in settle after commit; cap=1 still holds back the second (%s)" % got)

        # 2) Unjudged queued jobs behind dead branch appear in JSON and listing summary
        dep = self.job(42, state="queued", park=None, after=[{"branch": "claude/laptop/2026-12-20-x"}])
        dep.pop("park")
        self.put(dep)
        brake = self.t / "user/.studio-brake"
        brake.write_text("")
        self.addCleanup(brake.unlink, missing_ok=True)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.r.listing(self.ns(), as_json=True)
        self.assertEqual(json.loads(buf.getvalue())["unjudged"], 1)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.r.listing(self.ns(), as_json=False)
        self.assertIn("0 queued behind a dead branch (1 not judged)", buf.getvalue())

    def test_s24_overdue_transient_wake_first_then_fallthrough_and_cap(self):
        # 1) Overdue transient with positive proof wakes instead of asking/carding
        self.put(self.job(50, park={"at": NOW - 49 * 3600, "transient": DOWN}))
        got = self.run_pass()
        self.assertEqual(([m["act"] for m in got["moves"]], got["cards"], self.posts, self.at()["state"]),
                         (["wake"], [], [], "queued"))
        # 2) Overdue text-only 503 (no safe probe) falls through to skipper ask + overdue card
        self.put(self.job(51, park={"at": NOW - 49 * 3600, "why": "HTTP 503 from text"}))
        got = self.run_pass()
        self.assertEqual(([m["act"] for m in got["moves"]], [c["result"] for c in got["cards"]], len(self.posts)),
                         (["send"], ["carded"], 1))
        # 3) Under used >= cap, overdue transient bypasses wake and goes straight to card_or_ask
        (self.t / "cfg/wharf-runs/redrive-per-pass").write_text("1\n")
        self.posts.clear()
        self.cards.clear()
        (self.q.qdir() / "cards.json").unlink(missing_ok=True)
        self.put(self.job(52, park={"at": NOW - 50 * 3600, "transient": DOWN}),
                 self.job(53, park={"at": NOW - 49 * 3600, "transient": DOWN},
                          redrive={"relays": {self.live_sha + " other": {"n": 3, "waits": 0, "at": 1}}}))
        got = self.run_pass()
        self.assertEqual(([(m["key"], m["act"]) for m in got["moves"]], [(c["key"], c["result"]) for c in got["cards"]]),
                         ([("j0", "wake")], [("j1", "carded")]))


if __name__ == "__main__":
    unittest.main()
