#!/usr/bin/env python3
"""park-wakes-redo S12: prove Claude can take a kind-4 vendor policy or scope-word fallback once,
under retained pins and non-vendor needs, using real config readers, claimable, claim and sweep.
Run by test_queue.sh, or alone. Every name is synthetic."""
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
DROP = ("CLAUDE", "DISPATCH_", "REGATTA_", "AUTOFINISH", "SKIPPER", "WEEKLY_RUN", "GIT_", "ASK_", "PLAN_", "HARNESS_", "HELM_",
        "SPACESHEEP", "MEMO_", "SRT_", "CHECK_LOGS")
NOW, LIVE = 1_800_000_000, os.getpid()
SCOPES = {"dock": {"repos": ["shop"], "yard": "buildbox"},
          "zephyrine": {"confidential": True, "repos": ["zephyrine-app"], "yard": "buildbox", "berths": ["buildbox"]}}


class Reply(io.BytesIO):
    def __enter__(self):
        return self


class PolicyFallback(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        top = tempfile.TemporaryDirectory()
        unittest.addModuleCleanup(top.cleanup)
        cls.t = t = Path(top.name).resolve()
        for d in ("user", "yard", "config/regatta", "config/wharf-runs", "config/lighthouse", "projects"):
            (t / d).mkdir(parents=True)
        (t / "gitconfig").write_text("[user]\n\tname = t\n\temail = t@t\n"
                                     "[init]\n\tdefaultBranch = main\n[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n")
        (t / "ssh").write_text("#!/bin/sh\nfor c; do :; done\nHOME='" + str(t / "yard") + "' exec sh -c \"$c\"\n")
        (t / "ssh").chmod(0o755)
        (t / "launchctl").write_text("#!/bin/sh\nexit 0\n")
        (t / "launchctl").chmod(0o755)
        for key, text in (("home", ROOT), ("regatta/projects", t / "projects"), ("wharf-runs/ssh", "buildbox:bb-ssh"),
                          ("wharf-runs/hosts-sample", "off"), ("lighthouse/ff-sweep", "off")):
            (t / "config" / key).write_text("%s\n" % text)
        env = {k: v for k, v in os.environ.items() if not k.startswith(DROP)}
        env.update(HOME=str(t / "user"), REGATTA_CONFIG=str(t / "config"), REGATTA_HOME=str(ROOT),
                   CLAUDE_REPOS_JSON=str(t / "repos.json"), ACCOUNTS_FILE=str(t / "no-accounts.json"),
                   DISPATCH_HOST="laptop", DISPATCH_QUEUE_NOW=str(NOW), ASK_SSH=str(t / "ssh"),
                   ASK_NO_KEY_FILES="1", SPACESHEEP_KEY="k", SPACESHEEP_URL="https://talk.example",
                   MEMO_SHEEP_BIN="", TZ="UTC", BUILDERCOIN_PUBLISH="off", PYTHONDONTWRITEBYTECODE="1",
                   GIT_CONFIG_GLOBAL=str(t / "gitconfig"))
        p = patch.dict(os.environ, env, clear=True)
        p.start()
        unittest.addModuleCleanup(p.stop)
        sys.path[:0] = [str(ROOT / "modules/regatta/tests"), str(ROOT / "modules/regatta/hooks")]
        import own_config
        own_config.own(t, "test_redrive_policy.py")
        import common
        cls.q = common.load_source("dq_redrive_policy", str(ROOT / "modules/wharf-runs/bin/dispatch-queue"))
        cls.r = cls.q.redrive_lib()
        cls.ask, why = cls.q.helm_ask()
        assert cls.ask, why
        cls.lib = cls.ask.asklib
        # real bare origin and cloned repo under projects/shop
        cls.origin = t / "origin.git"
        cls.repo = t / "projects/shop"
        cls._git("init", "-q", "--bare", "-b", "main", str(cls.origin))
        cls._git("clone", "-q", str(cls.origin), str(cls.repo))
        (cls.repo / "f").write_text("init\n")
        cls._git("-C", str(cls.repo), "add", "f")
        cls._git("-C", str(cls.repo), "commit", "-qm", "init")
        cls._git("-C", str(cls.repo), "push", "-q", "origin", "HEAD:main")
        cls.branch = "claude/laptop/2026-12-26-pol"
        cls._git("-C", str(cls.repo), "checkout", "-q", "-B", cls.branch, "main")
        (cls.repo / "p").write_text("work\n")
        cls._git("-C", str(cls.repo), "add", "p")
        cls._git("-C", str(cls.repo), "commit", "-qm", "work")
        cls.tip = cls._git("-C", str(cls.repo), "rev-parse", "HEAD")
        cls._git("-C", str(cls.repo), "push", "-q", "origin", "HEAD:" + cls.branch)

    @classmethod
    def _git(cls, *a, stdin=None):
        return subprocess.run(["git", *a], input=stdin, capture_output=True, text=True, check=True).stdout.strip()

    def setUp(self):
        self.cfg = self.t / "config/wharf-runs"
        for k in ("queue-mode", "only", "features", "claim-floor", "start-floor", "queue-repos", "run-cap",
                  "wip-limit", "redrive", "redrive-per-pass", "queue-repo"):
            p = self.cfg / k
            if p.is_symlink() or p.exists():
                p.chmod(0o644) if not p.is_symlink() else None
                p.unlink()
        (self.t / "user/.studio-brake").unlink(missing_ok=True)
        for d in ("user", "yard"):
            for f in (self.t / d).rglob("*.json"):
                f.unlink()
        (self.t / "repos.json").write_text(json.dumps({"repos": {}, "scopes": SCOPES}))
        self.home = Path(tempfile.mkdtemp(dir=self.t)) / "queue.git"
        self._git("init", "-q", "--bare", str(self.home))
        (self.cfg / "queue-repo").write_text("%s\n" % self.home)
        (self.cfg / "redrive").write_text("on\n")
        self.store = self.q.Fleet(str(self.home))
        self.clock, self.events, self.posts = NOW, [], []
        self.lib._PEER_SEEN.clear()
        self.q.login_here.cache_clear()
        self.q.tenancy_refusal.cache_clear()
        self.q._CHECK_NEEDS.clear()
        self.q._SWITCH.clear()
        self.q._WIP_COUNTS.clear()
        for obj, name, fn in (
            (self.lib.urllib.request, "urlopen", self._post),
            (self.q, "now", lambda: self.clock),
            (self.q, "caller_unattended", lambda: False),
            (self.q, "retirement_view", lambda cached=False: {}),
            (self.q, "event", lambda kind, **kw: self.events.append((kind, kw))),
        ):
            p = patch.object(obj, name, fn)
            p.start()
            self.addCleanup(p.stop)
        self._skipper("yard", "buildbox", "dock", "sk-dock")

    def _post(self, req, timeout=None):
        self.posts.append(json.loads(req.data))
        return Reply(b'{"ok": true, "id": "m1"}')

    def _skipper(self, home, host, scope, sid):
        d = self.t / home / "Library/Logs/claude-weekly/manager"
        d.mkdir(parents=True, exist_ok=True)
        (d / ("%s-%s.json" % (host, scope))).write_text(json.dumps(
            {"session": sid, "scope": scope, "host": host, "pid": LIVE, "name": "skipper · " + scope, "space": "sp-" + sid, "account": ""}))
        sd = self.t / home / ".claude/sessions"
        sd.mkdir(parents=True, exist_ok=True)
        (sd / (sid + ".json")).write_text(json.dumps(
            {"sessionId": sid, "pid": LIVE, "name": sid, "status": "idle", "updatedAt": 1, "messagingSocketPath": "/nowhere.sock"}))

    def _cfg(self, name, text):
        p = self.cfg / name
        if text is None:
            if p.is_symlink() or p.exists():
                if not p.is_symlink():
                    p.chmod(0o644)
                p.unlink()
        else:
            p.write_text(text)
        return p

    def _ns(self):
        return SimpleNamespace(**vars(self.q))

    def _fresh(self):
        self.q._FRESH.clear()
        self.q._DOWN.clear()

    def _seed_hosts(self):
        self._seed_hosts_tree(raw=None)

    def _seed_hosts_tree(self, raw=None):
        at = "--git-dir=%s" % self.home
        if raw is None:
            tree = self._git(at, "mktree", stdin="")
        else:
            blob = self._git(at, "hash-object", "-w", "--stdin", stdin=json.dumps(raw) + "\n")
            tree = self._git(at, "mktree", stdin="100644 blob %s\t%s\n" % (blob, self.q.SWITCH_FILE))
        self._git(at, "update-ref", self.q.HOSTS_REF, self._git(at, "commit-tree", tree, "-m", "hosts"))
        if raw is None:
            hs = self.q.Hosts(str(self.home))
            hs.ensure()
            hs.fetch()
            self.q._SWITCH.clear()

    def _put(self, *jobs, keys=None, moves=()):
        at = "--git-dir=%s" % self.home
        names = keys or ["j%d" % i for i in range(len(jobs))]
        rows = "".join("100644 blob %s\t%s.json\n" % (
            self._git(at, "hash-object", "-w", "--stdin", stdin=json.dumps(e)), k) for k, e in sorted(zip(names, jobs)))
        root = "040000 tree %s\tqueue\n" % self._git(at, "mktree", stdin=rows)
        if moves:
            blob = self._git(at, "hash-object", "-w", "--stdin", stdin="".join(json.dumps(m) + "\n" for m in moves))
            day = self._git(at, "mktree", stdin="100644 blob %s\tbuildbox.jsonl\n" % blob)
            log = self._git(at, "mktree", stdin="040000 tree %s\t%s\n" % (day, self.q.log_day(self.clock)))
            root += "040000 tree %s\t%s\n" % (log, self.q.LOG_DIR)
        tree = self._git(at, "mktree", stdin=root)
        self._git(at, "update-ref", self.q.REF, self._git(at, "commit-tree", tree, "-m", "fixture"))
        self._fresh()

    def _at(self, k="j0"):
        self._fresh()
        return self.store.entries()[k]

    def _policy_entry(self, n=1, code="scope-word", why="vendor verdict holds a confidential scope name",
                      age=3600, harness="codex", extra_needs=(), host="", pin_kind="", pin_why="",
                      arm=None, args=None, env=None, park_extra=None, **kw):
        needs = [harness] + list(extra_needs) + ["keep"] if harness else list(extra_needs) + ["keep"]
        if args is None:
            args = (["--harness", harness] if harness else []) + (
                ["--needs", ",".join(n for n in needs if n != "keep")] if [n for n in needs if n != "keep"] else [])
        env = dict(env or {})
        if arm:
            env["DISPATCH_ARM"] = arm
        park = {"cls": "job", "by": "buildbox", "at": self.clock - age, "code": code, "why": why, "tip": self.tip}
        if park_extra:
            park.update(park_extra)
        e = {"id": "id-%d" % n, "job_id": "%032x" % n, "repo": "shop", "state": "parked",
             "topic": "pol", "branch": self.branch, "lease_n": 2, "queued_at": self.clock - 9000, "tip": self.tip,
             "args": args, "env": env, "needs": needs, "park_gen": 1, "park": park}
        if host:
            e["host"] = host
        if pin_kind:
            e["pin_kind"] = pin_kind
        if pin_why:
            e["pin_why"] = pin_why
        e.update(kw)
        return e

    def _run(self, hand=False, writes_only=False):
        self._fresh()
        return self.r.run(self._ns(), hand=hand, writes_only=writes_only)

    def _sweep(self):
        self._fresh()
        argv = ["sweep", "--cap", "1", "--launchctl", str(self.t / "launchctl"),
                "--prefix", "org.example.claude", "--jobbin", str(ROOT / "modules/wharf-runs/bin/dispatch")]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.q.main(argv)
        return rc, buf.getvalue()

    def test_unpinned_scope_word_and_policy_convert_and_claim_once(self):
        """Confirmed scope-word and checkpoint hook policy refusals convert via claude_turn, preserve non-vendor
        needs, pass bad_args and real claim(), respect dry/off, and escalate on a second identical hold."""
        for code, why, extra in (
            ("scope-word", "vendor verdict holds a confidential scope name", ("gpu",)),
            ("other", "vendor checkpoint: the turn changed git's code-running config or hooks", ()),
        ):
            self._seed_hosts()
            self._cfg("features", "laptop: gpu\n")
            arm = "gpt-big:1:2026-12-26:1"
            prior = {"tries": {"%s other" % self.tip: {"n": 1, "waits": 0, "at": self.clock - 3600}}} if code == "other" else {}
            e = self._policy_entry(code=code, why=why, extra_needs=extra, arm=arm,
                                   park_extra={"vendor_built": True},
                                   inelig_laptop=self.clock - 5000, inelig_why_laptop="laptop lacks codex",
                                   nohost_since=self.clock - 5000, stranded_since=self.clock - 5000,
                                   redrive=prior,
                                   history=[{"n": 1, "step": 1, "session": "s1", "outcome": "held", "cls": "unfinished", "code": code, "i": 1, "at": 1, "end": 2}])
            self._put(e)
            # dry and off leave entry parked
            self._cfg("redrive", "off\n")
            self.assertIn("is off", self._run()["held"])
            self.assertEqual(self._at()["state"], "parked")
            self._cfg("redrive", "dry\n")
            dry = self._run()
            self.assertEqual([(m["act"], m["result"]) for m in dry["moves"]], [("wake", "dry")])
            self.assertEqual(self._at()["state"], "parked")
            # on converts once (even after a prior transient `other` wake for checkpoint-hook `policy`)
            self._cfg("redrive", "on\n")
            got = self._run()
            self.assertEqual([(m["act"], m["result"]) for m in got["moves"]], [("wake", "queued")])
            now = self._at()
            self.assertEqual(now["state"], "queued")
            self.assertFalse(self.q.vendor_road(now), "no residual vendor arm")
            self.assertIsNone(self.q.bad_args(now), "valid args after claude_turn")
            self.assertEqual(now["needs"], list(extra) + ["keep"])
            self.assertNotIn("DISPATCH_ARM", now["env"])
            self.assertIn("--model", now["args"])
            self.assertNotIn("--harness", now["args"])
            self.assertFalse([k for k in now if k.startswith("inelig_")], "stale vendor inelig_* stripped")
            self.assertNotIn("nohost_since", now)
            self.assertNotIn("stranded_since", now)
            self.assertEqual(now["woke_n"], 1)
            self.assertIn("woke", now)
            self.assertTrue(now.get("vendor_wake", "").startswith("redrive "))
            bucket = "policy" if code == "other" else code
            self.assertEqual(now["redrive"]["tries"]["%s %s" % (self.tip, bucket)]["n"], 1)
            # real claim() claims the converted entry
            ctx = SimpleNamespace(cap=2, launchctl=str(self.t / "launchctl"), prefix="org.example.claude",
                                  jobbin=str(ROOT / "modules/wharf-runs/bin/dispatch"), rch="")
            with patch.object(self.q, "busy", lambda *a, **kw: 0), \
                 patch.object(self.q, "headroom_refuses", lambda *a, **kw: None), \
                 patch.object(self.q, "start_job", lambda *a, **kw: ("lbl-1", "/tmp/l")):
                claimed = self.q.claim(ctx, sample=False)
            self.assertEqual([c[0] for c in claimed], ["fleet:j0"], "converted entry is claimed (%s)" % code)
            self.assertEqual(self._at()["state"], "claimed")
            # second identical hold on the same tip escalates to skipper instead of a second turn
            self.posts.clear()
            again = self._policy_entry(code=code, why=why, extra_needs=extra, arm=arm,
                                       redrive=now["redrive"])
            self._put(again)
            esc = self._run()
            self.assertEqual([(m["act"], m["result"]) for m in esc["moves"]], [("send", "sent")])
            self.assertEqual(self._at()["state"], "parked")
            self.assertEqual(len(self.posts), 1)
            self.assertIn("one Claude fallback turn is spent", self.posts[0]["text"])

    def test_exclusions_sandbox_unsaved_moved_branch_and_delay(self):
        """Sandbox, unconsumed work, moved branch and pre-10m delay are never converted."""
        # sandbox stays out of policy_turn
        sb = self._policy_entry(code="sandbox", why="builder held: sandbox denied")
        self._put(sb)
        got = self._run()
        self.assertEqual([(m["act"], m["result"]) for m in got["moves"]], [("send", "sent")], "sandbox stays ASK")
        self.assertEqual(self._at()["state"], "parked")
        # unconsumed snapshot excluded (neither converted nor asked)
        self.posts.clear()
        snap = self._policy_entry(vendor_snapshot={"ref": "refs/wip/s", "sha": "b" * 40})
        self._put(snap)
        self.assertEqual(self._run()["moves"], [])
        self.assertEqual(self._at()["state"], "parked")
        self.assertEqual(self.posts, [])
        # moved branch on origin waits
        moved = self._policy_entry(park_extra={"tip": "b" * 40}, tip="b" * 40)
        self._put(moved)
        self.assertEqual(self._run()["moves"], [])
        self.assertEqual(self._at()["state"], "parked")
        # tipless park cannot prove branch stayed at parked commit
        tipless = self._policy_entry(park_extra={"tip": ""}, tip="")
        self._put(tipless)
        self.assertEqual(self._run()["moves"], [])
        self.assertEqual(self._at()["state"], "parked")
        # before 10 min delay waits (no wake, no ask)
        young = self._policy_entry(age=60)
        self._put(young)
        self.assertEqual(self._run()["moves"], [])
        self.assertEqual(self._at()["state"], "parked")
        self.assertEqual(self.posts, [])

    def test_compatible_pin_preserved_and_peer_cannot_prove_pin(self):
        """A compatible hard pin converts on the pinned host preserving pin & needs; peers cannot prove a pin."""
        self._cfg("features", "laptop: gpu\nbuildbox: gpu\n")
        e = self._policy_entry(host="laptop", pin_kind="typed", pin_why="local-check", extra_needs=("gpu",))
        self._put(e)
        # peer buildbox cannot prove laptop's pin
        with patch.object(self.q, "host_name", lambda: "buildbox"):
            self.assertEqual(self._run()["moves"], [])
            self.assertEqual(self._at()["state"], "parked")
        # pinned host laptop proves and converts while keeping pin and non-vendor need
        got = self._run()
        self.assertEqual([(m["act"], m["result"]) for m in got["moves"]], [("wake", "queued")])
        now = self._at()
        self.assertEqual((now["state"], now["host"], now["pin_kind"], now["pin_why"], now["needs"]),
                         ("queued", "laptop", "typed", "local-check", ["gpu", "keep"]))

    def test_builder_only_pin_and_missing_feature_ask_immediately(self):
        """First-1 regression: valid args with an impossible builder-only pin or missing feature asks at once."""
        # builder-only pin (wharf-runs/only = codex), even 1 min after parking
        self._cfg("only", "codex\n")
        e = self._policy_entry(age=60, host="laptop", pin_kind="typed", pin_why="local-check")
        self._put(e)
        got = self._run()
        self.assertEqual([(m["act"], m["result"]) for m in got["moves"]], [("send", "sent")])
        self.assertEqual(self._at()["state"], "parked")
        self.assertEqual(self._at()["host"], "laptop", "pin preserved")
        self.assertIn("without the incompatible pin", self.posts[0]["text"])
        self.assertNotIn("48 h bound", self.posts[0]["text"])
        # missing feature on pinned host asks immediately
        self.posts.clear()
        self._cfg("only", None)
        self._cfg("features", "laptop: otherfeat\n")
        e2 = self._policy_entry(n=2, age=60, host="laptop", pin_kind="typed", extra_needs=("gpu",))
        self._put(e2)
        got2 = self._run()
        self.assertEqual([(m["act"], m["result"]) for m in got2["moves"]], [("send", "sent")])
        self.assertEqual(self._at()["state"], "parked")
        self.assertIn("without the incompatible pin", self.posts[0]["text"])

    def test_peer_only_availability_and_temporary_or_unread_wait(self):
        """Unpinned entry unavailable locally waits for a peer; temporary or unread evidence waits."""
        # peer-only availability: laptop lacks gpu, buildbox has gpu
        self._cfg("features", "buildbox: gpu\n")
        e = self._policy_entry(extra_needs=("gpu",))
        self._put(e)
        self.assertEqual(self._run()["moves"], [], "laptop waits, neither wakes nor asks")
        self.assertEqual(self.posts, [])
        with patch.object(self.q, "host_name", lambda: "buildbox"):
            got = self._run()
        self.assertEqual([(m["act"], m["result"]) for m in got["moves"]], [("wake", "queued")], "peer proves locally")
        # temporary hold (start-floor = force) on pinned host waits
        self._cfg("features", "laptop: gpu\n")
        self._cfg("start-floor", "claude: force\n")
        ep = self._policy_entry(n=2, host="laptop", pin_kind="typed", extra_needs=("gpu",))
        self._put(ep)
        self.assertEqual(self._run()["moves"], [])
        self.assertEqual(self.posts, [])
        self._cfg("start-floor", None)
        # unreadable features (dangling link) waits even on pinned host
        (self.cfg / "features").unlink()
        (self.cfg / "features").symlink_to(self.t / "no-such-file")
        self.assertEqual(self._run()["moves"], [])
        self.assertEqual(self.posts, [])
        # invalid args asks immediately; residual vendor arm refused and asks immediately
        self._cfg("features", "laptop: gpu\n")
        bad = self._policy_entry(n=3, args=["--harness", "codex", "--bogus"])
        self._put(bad)
        self.assertEqual([(m["act"], m["result"]) for m in self._run()["moves"]], [("send", "sent")])
        self.posts.clear()
        res = self._policy_entry(n=4, arm="gpt-big:1:2026-12-26:1")
        self._put(res)
        with patch.object(self.q, "claude_turn", lambda cur: None):
            self.assertEqual([(m["act"], m["result"]) for m in self._run()["moves"]], [("send", "sent")])

    def test_writes_only_real_sweep_bare_named_override_and_conflicting(self):
        """Second-4 regression: real sweep with bare writes, named writes override of claim, named claim override
        of bare writes, conflicting named override, and peer unable to infer bare writes from named_mode."""
        # 1. Bare writes: one proposal for hard-pinned policy park, zero claims or conversions
        self._cfg("queue-mode", "writes\n")
        pinned = self._policy_entry(n=1, age=60, host="laptop", pin_kind="typed")
        unpinned = self._policy_entry(n=2, age=3600)
        other_pin = self._policy_entry(n=3, age=3600, host="buildbox", pin_kind="typed")
        non_pol = self._policy_entry(n=4, code="no-commit", why="committed nothing", age=3600, host="laptop", pin_kind="typed")
        queued = dict(self._policy_entry(n=5, harness=None), state="queued", park=None)
        self._put(pinned, unpinned, other_pin, non_pol, queued)
        with patch.object(self.q, "claim", side_effect=AssertionError("must never claim on writes")):
            rc, out = self._sweep()
        self.assertEqual(rc, 0, out)
        self.assertIn("redrive: send fleet:j0:", out)
        self.assertEqual(len(self.posts), 1)
        self.assertIn("without the incompatible pin", self.posts[0]["text"])
        self.assertEqual(self._at("j0")["state"], "parked")
        self.assertEqual(self._at("j0")["host"], "laptop", "pin never relaxed")
        self.assertEqual(self._at("j1")["state"], "parked", "unpinned untouched")
        self.assertEqual(self._at("j2")["state"], "parked", "peer pin untouched")
        self.assertEqual(self._at("j3")["state"], "parked", "non-policy untouched")
        self.assertEqual(self._at("j4")["state"], "queued", "queued never claimed")
        # peer buildbox (even when claiming itself!) cannot infer laptop's bare writes from named_mode
        self.posts.clear()
        self._cfg("queue-mode", "writes\nbuildbox:claim\n")
        self._put(self._policy_entry(n=6, age=60, host="laptop", pin_kind="typed"))
        with patch.object(self.q, "host_name", lambda: "buildbox"):
            self.assertTrue(self.q.claims_here())
            self.assertIsNone(self.q.named_mode("laptop"))
            self.assertEqual(self._run()["moves"], [])
        self.assertEqual(self.posts, [])
        # lift --cleared --dry-run (listing) matches writes-only scope: lists all parks, proposes only hard-pinned policy
        self._cfg("queue-mode", "writes\n")
        self._put(pinned, unpinned, non_pol)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc_list = self.r.listing(self._ns(), as_json=True)
        self.assertEqual(rc_list, 0)
        listed = json.loads(buf.getvalue())
        by_k = {r["key"]: r for r in listed["parks"]}
        self.assertEqual(listed["held"], "")
        self.assertTrue(by_k["j0"]["proposal"].startswith("send:"), by_k["j0"])
        self.assertEqual(by_k["j1"]["proposal"], "")
        self.assertEqual(by_k["j2"]["proposal"], "")
        # lift --cleared (by_hand) shares the same narrow writes-only pass
        self._put(self._policy_entry(n=10, age=60, host="laptop", pin_kind="typed"))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc_hand = self.r.by_hand(self._ns(), as_json=True)
        self.assertEqual(rc_hand, 0)
        hand_got = json.loads(buf.getvalue())
        self.assertEqual([(m["act"], m["result"]) for m in hand_got["moves"]], [("send", "sent")])
        self.assertEqual(len(self.posts), 1)
        # 2. Named writes overriding bare claim
        self.posts.clear()
        self._cfg("queue-mode", "claim\nlaptop:writes\n")
        self._put(self._policy_entry(n=7, age=60, host="laptop", pin_kind="typed"))
        with patch.object(self.q, "claim", side_effect=AssertionError("must never claim on writes")):
            rc, out = self._sweep()
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(self.posts), 1)
        self.assertEqual(self._at("j0")["state"], "parked")
        # 3. Conflicting named override -> unreadable -> zero proposals or conversions
        self.posts.clear()
        self._cfg("queue-mode", "laptop:writes\nlaptop:claim\n")
        self._put(self._policy_entry(n=8, age=60, host="laptop", pin_kind="typed"))
        rc, out = self._sweep()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.posts, [])
        self.assertEqual(self._at("j0")["state"], "parked")
        # 4. Named claim overriding bare writes -> reaches normal eligibility and converts!
        self.posts.clear()
        self._cfg("queue-mode", "writes\nlaptop:claim\n")
        self._put(self._policy_entry(n=9, age=3600, host="laptop", pin_kind="typed"))
        with patch.object(self.q, "claim", lambda ctx: []):
            rc, out = self._sweep()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self._at("j0")["state"], "queued", "named claim override reaches normal eligibility")
        self.assertFalse(self.q.vendor_road(self._at("j0")))
        self.assertEqual(self.posts, [])

    def test_changed_authority_at_reservation_and_overdue_policy(self):
        """Mode/only change between reservation and read-back refunds without sending; overdue policy runs wake first."""
        # 1. Writes-only host flips to claim right after reservation
        self._cfg("queue-mode", "writes\n")
        self._put(self._policy_entry(n=1, age=60, host="laptop", pin_kind="typed"))
        real_commit = self.r.commit

        def flip_mode(q, s, op, dry=False):
            got = real_commit(q, s, op, dry)
            if got == "reserved":
                self._cfg("queue-mode", "claim\n")
            return got
        with patch.object(self.r, "commit", flip_mode):
            got = self._run(writes_only=True)
        self.assertEqual(self.posts, [], "nothing sent when mode changed after reservation")
        self.assertIn("held:", got["moves"][0]["result"])
        self.assertEqual(self._at()["redrive"]["relays"][self.tip + " scope-word"]["n"], 0, "try refunded")
        # 2. Builder-only host drops `only` right after reservation
        self._cfg("queue-mode", None)
        self._cfg("only", "codex\n")
        self._put(self._policy_entry(n=2, age=60, host="laptop", pin_kind="typed"))

        def drop_only(q, s, op, dry=False):
            got = real_commit(q, s, op, dry)
            if got == "reserved":
                self._cfg("only", None)
            return got
        with patch.object(self.r, "commit", drop_only):
            got2 = self._run()
        self.assertEqual(self.posts, [], "nothing sent when `only` changed after reservation")
        self.assertIn("held:", got2["moves"][0]["result"])
        self.assertEqual(self._at()["redrive"]["relays"][self.tip + " scope-word"]["n"], 0, "try refunded")
        # 3. Overdue (48 h) eligible policy park wakes via propose(..., skip_send=True) instead of carding
        self._put(self._policy_entry(n=3, age=48 * 3600 + 60))
        got3 = self._run()
        self.assertEqual([(m["act"], m["result"]) for m in got3["moves"]], [("wake", "queued")])
        self.assertEqual(got3["cards"], [])
        self.assertEqual(self._at()["state"], "queued")
        # 4. Overdue (48 h) incompatible policy park falls through propose(..., skip_send=True) to card_or_ask
        self.posts.clear()
        self._cfg("only", "codex\n")
        self._put(self._policy_entry(n=4, age=48 * 3600 + 60, host="laptop", pin_kind="typed"))
        got4 = self._run()
        self.assertEqual([(m["act"], m["result"]) for m in got4["moves"]], [("send", "sent")])
        self.assertEqual([c["result"] for c in got4["cards"]], ["carded"])
        self.assertEqual(len(self.posts), 1)
        self.assertIn("without the incompatible pin", self.posts[0]["text"])

    def test_fences_health_login_and_writes_only_brake_cap_dry_off(self):
        """Store fences, health breaker/veto, login refusals, and writes-only dry/off/brake/cap."""
        # store fence: queue-repos excludes shop on pinned host -> permanent ask; dangling queue-repos/only -> wait (even past 10m)
        self._cfg("queue-repos", "other-repo\n")
        self._put(self._policy_entry(n=1, age=60, host="laptop", pin_kind="typed"))
        self.assertEqual([(m["act"], m["result"]) for m in self._run()["moves"]], [("send", "sent")])
        self.posts.clear()
        (self.cfg / "queue-repos").unlink()
        (self.cfg / "queue-repos").symlink_to(self.t / "no-such-file")
        self._put(self._policy_entry(n=2, age=3600, host="laptop", pin_kind="typed"))
        self.assertEqual(self._run()["moves"], [])
        self.assertEqual(self._at()["state"], "parked")
        self._cfg("queue-repos", None)
        (self.cfg / "only").symlink_to(self.t / "no-such-file")
        self._put(self._policy_entry(n=21, age=3600, host="laptop", pin_kind="typed"))
        self.assertEqual(self._run()["moves"], [])
        self.assertEqual(self._at()["state"], "parked")
        self._cfg("only", None)
        # run-cap 0 pauses this host -> waits (neither wakes nor asks)
        self._cfg("run-cap", "laptop:0\n")
        self._put(self._policy_entry(n=22, age=3600))
        self.assertEqual(self._run()["moves"], [])
        self.assertEqual(self._at()["state"], "parked")
        self._cfg("run-cap", None)
        # health breaker open -> temporary wait; health_veto red -> temporary wait
        self._put(self._policy_entry(n=3, host="laptop", pin_kind="typed"))
        open_health = self.q.queue_blame().new_state(fleet=("laptop",))
        open_health["health"]["laptop|build:claude"] = {"state": "open", "until": self.clock + 3600, "ring": [], "trial": None, "canary": False}
        with patch.object(self.q, "store_blame", lambda *a, **kw: open_health):
            self.assertEqual(self._run()["moves"], [])
            self.assertEqual(self.posts, [])
        self._put(self._policy_entry(n=4, host="laptop", pin_kind="typed", extra_needs=("host-config",)))
        with patch.object(self.q, "health_veto", lambda: ({"host-config"}, ["red check"])):
            self.assertEqual(self._run()["moves"], [])
            self.assertEqual(self.posts, [])
        # login refusal: permanent ("not set up") asks; temporary ("not signed in") waits
        e_acct = self._policy_entry(n=5, age=60, host="laptop", pin_kind="typed",
                                    args=["--harness", "codex", "--needs", "codex", "--account", "acct-a"], account="acct-a")
        self._put(e_acct)
        with patch.object(self.q, "login_here", lambda lbl: "login %s is unavailable here (not set up as an enabled Claude login)" % lbl):
            self.assertEqual([(m["act"], m["result"]) for m in self._run()["moves"]], [("send", "sent")])
        self.posts.clear()
        self._put(self._policy_entry(n=6, age=60, host="laptop", pin_kind="typed",
                                     args=["--harness", "codex", "--needs", "codex", "--account", "acct-a"], account="acct-a"))
        with patch.object(self.q, "login_here", lambda lbl: "login %s is unavailable here (not signed in as that login)" % lbl):
            self.assertEqual(self._run()["moves"], [])
        # writes-only respects off, dry, brake, and redrive-per-pass cap
        self._cfg("queue-mode", "writes\n")
        self._cfg("redrive-per-pass", "1\n")
        p1 = self._policy_entry(n=7, age=120, host="laptop", pin_kind="typed")
        p2 = self._policy_entry(n=8, age=60, host="laptop", pin_kind="typed")
        self._put(p1, p2)
        self._cfg("redrive", "off\n")
        self.assertIn("is off", self._run(writes_only=True)["held"])
        self._cfg("redrive", "dry\n")
        dry = self._run(writes_only=True)
        self.assertEqual([(m["act"], m["result"]) for m in dry["moves"]], [("send", "dry"), ("send", "dry")])
        self._cfg("redrive", "on\n")
        (self.t / "user/.studio-brake").write_text("")
        self.assertIn("brake", self._run(writes_only=True)["held"])
        (self.t / "user/.studio-brake").unlink()
        capped = self._run(writes_only=True)
        self.assertEqual([(m["act"], m["result"]) for m in capped["moves"]], [("send", "sent")])
        self.assertEqual(capped["left"], 1, "writes-only honors redrive-per-pass")

    def test_queue_mode_comments_conflicts_dangling_and_node_early_return(self):
        """Finding 1 & CI: queue_mode/claims_here/stands/_changed agree on comments, claim-first conflicts,
        dangling links, and patched claims_here without queue-mode=writes."""
        # 1. Commented writes lines agree across queue_mode_read, claims_here, and real _sweep
        for content in ("writes # laptop sleeps\n", "laptop:writes # sleeps\n", "# laptop sleeps\nwrites\n"):
            self.posts.clear()
            self._cfg("queue-mode", content)
            self.assertEqual(self.q.queue_mode_read("laptop"), ("writes", None), content)
            self.assertFalse(self.q.claims_here(), content)
            self._put(self._policy_entry(n=1, age=60, host="laptop", pin_kind="typed"))
            with patch.object(self.q, "claim", side_effect=AssertionError("must never claim on commented writes")):
                rc, out = self._sweep()
            self.assertEqual(rc, 0, out)
            self.assertEqual(len(self.posts), 1, content)
        # a host's own line with no word after it is `claim`, as named_mode reads it, over a bare line too
        self._cfg("queue-mode", "writes\nlaptop:\n")
        self.assertEqual((self.q.queue_mode_read("laptop"), self.q.named_mode("laptop")), (("claim", None), "claim"))
        # 2. Claim-first conflicts and dangling symlink fail closed in claims_here, _sweep, stands, and _changed
        for kind, setup in (
            ("claim-first named", lambda: self._cfg("queue-mode", "laptop:claim\nlaptop:writes\n")),
            ("claim-first bare", lambda: self._cfg("queue-mode", "claim\nwrites\n")),
            ("dangling link", lambda: (self._cfg("queue-mode", None),
                                       (self.cfg / "queue-mode").symlink_to(self.t / "no-such-mode"))),
        ):
            self.posts.clear()
            setup()
            self.assertIsNone(self.q.queue_mode_read("laptop")[0], kind)
            self.assertFalse(self.q.claims_here(), kind)
            self.assertTrue(self.r.stands(self._ns()), kind)
            self.assertTrue(self.r._changed(self._ns(), "on", writes_only=False), kind)
            self._put(self._policy_entry(n=2, age=3600, host="laptop", pin_kind="typed"))
            with patch.object(self.q, "claim", side_effect=AssertionError("must never claim on " + kind)):
                rc, out = self._sweep()
            self.assertEqual(rc, 0, out)
            self.assertEqual(self.posts, [], kind)
            self.assertNotIn("redrive:", out, kind)
            self.assertEqual(self._at()["state"], "parked", kind)
        # 3. Patched claims_here=False without queue-mode=writes skips writes_only redrive (node.sh early return)
        self._cfg("queue-mode", None)
        self._put(self._policy_entry(n=3, age=60, host="laptop", pin_kind="typed"))
        with patch.object(self.q, "claims_here", lambda: False), patch.object(self.q, "home", lambda: None):
            rc, out = self._sweep()
        self.assertEqual((rc, out), (0, ""))

    def test_described_snap_half_open_breaker_non_pin_wording_and_finish_queue(self):
        """Findings 2, 5, 9: act() supplies _SNAP for stale half-open breaker cleanup in tell_skipper/described,
        non-pin refusals do not blame the pin, and -finish-queue asks immediately."""
        # 1. Stale half-open build:claude trial on Fleet + queue-repos exclusion on 60 s old pinned park
        self._cfg("queue-repos", "other-repo\n")
        e = self._policy_entry(n=1, age=60, host="laptop", pin_kind="typed")
        self._put(e)
        qb = self.q.queue_blame()
        moves = [{"at": self.clock - 9000 + i, "op": "settle", "kind": "build", "arm": "claude", "host": "laptop",
                  "key": "old-%d" % i, "cls": "host", "code": "failed", "job_id": "j%d" % i} for i in range(3)]
        moves.append({"at": self.clock - 100, "op": "claim", "kind": "build", "arm": "claude", "host": "laptop",
                      "key": "departed-trial", "job_id": "jt"})
        with patch.object(self.q, "cached_ref_moves", lambda s, tip="": list(moves)):
            got = self._run()
        self.assertEqual([(m["act"], m["result"]) for m in got["moves"]], [("send", "sent")])
        self.assertEqual(len(self.posts), 1)
        self.assertIn("without the incompatible pin", self.posts[0]["text"])
        self.assertNotIn("48 h bound", self.posts[0]["text"])
        self.assertIsNotNone(qb)
        # 2. Hard-pinned entry on compatible host refused for invalid args or residual vendor arm does NOT blame pin
        self._cfg("queue-repos", None)
        self.posts.clear()
        bad_pin = self._policy_entry(n=2, age=60, host="laptop", pin_kind="typed", args=["--harness", "codex", "--bogus"])
        self._put(bad_pin)
        got2 = self._run()
        self.assertEqual([(m["act"], m["result"]) for m in got2["moves"]], [("send", "sent")])
        self.assertIn("its Claude fallback cannot run as put", self.posts[0]["text"])
        self.assertNotIn("without the incompatible pin", self.posts[0]["text"])
        # 3. finish-queue disabled by laptop:-finish-queue asks immediately on a pinned build carrying finish-queue
        self.posts.clear()
        self._cfg("features", "laptop: -finish-queue\n")
        fq = self._policy_entry(n=3, age=60, host="laptop", pin_kind="typed", extra_needs=("finish-queue",))
        self._put(fq)
        got3 = self._run()
        self.assertEqual([(m["act"], m["result"]) for m in got3["moves"]], [("send", "sent")])
        self.assertIn("without the incompatible pin", self.posts[0]["text"])

    def test_propose_preserves_wait_reasons_and_rechecks_wake_after_origin_tip(self):
        """Findings 7, 8, 12, 13: propose/listing preserve concrete wait reasons instead of ASK's generic refusal,
        and POLICY_WAKE rechecks claiming authority after origin_tip and before commit."""
        # 1. Peer-pinned park keeps concrete wait reason in propose() and dry listing
        peer_pin = self._policy_entry(n=1, age=3600, host="buildbox", pin_kind="typed")
        self._put(peer_pin)
        read = [(self.store, self.store.entries())]
        op, h, why, _ = self.r.propose(self._ns(), self.store, "j0", peer_pin, read, self.clock + 60)
        self.assertIsNone(op)
        self.assertIn("only pinned host buildbox", why)
        self.assertNotIn("its own move still stands", why)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.r.listing(self._ns(), as_json=True)
        self.assertEqual(rc, 0)
        stays = json.loads(buf.getvalue())["parks"][0]["stays"]
        self.assertIn("only pinned host buildbox", stays)
        # 2. Mutating only=codex or claim-first conflicting queue-mode during origin_tip prevents POLICY_WAKE commit
        for label, mutate, want_acts in (
            ("only=codex", lambda: self._cfg("only", "codex\n"), ["send"]),
            ("conflicting queue-mode", lambda: self._cfg("queue-mode", "laptop:claim\nlaptop:writes\n"), []),
        ):
            self._cfg("only", None)
            self._cfg("queue-mode", None)
            self.posts.clear()
            self._put(self._policy_entry(n=2, age=3600, host="laptop", pin_kind="typed"))
            real_tip = self.q.origin_tip

            def flip_during_tip(repo, branch, timeout=20):
                sha = real_tip(repo, branch, timeout=timeout)
                mutate()
                return sha
            with patch.object(self.q, "origin_tip", flip_during_tip):
                got = self._run()
            self.assertEqual([m["act"] for m in got["moves"]], want_acts,
                             "must not wake when %s changed during origin_tip" % label)
            self.assertEqual(self._at()["state"], "parked", label)
        # 3. Mutating only=codex between propose() and act() still blocks POLICY_WAKE commit
        self._cfg("only", None)
        self._cfg("queue-mode", None)
        ep = self._policy_entry(n=3, age=3600, host="laptop", pin_kind="typed")
        self._put(ep)
        read = [(self.store, self.store.entries())]
        op, h, _, _ = self.r.propose(self._ns(), self.store, "j0", ep, read, self.clock + 60)
        self.assertIs(h, self.r.POLICY_WAKE)
        self._cfg("only", "codex\n")
        used = [0]
        res = self.r.act(self._ns(), self.store, "j0", op, h, used, entries=read[0][1])
        self.assertTrue(res.startswith("held:"), res)
        self.assertEqual(used, [0])
        self.assertEqual(self._at()["state"], "parked")

    def test_recheck_clears_switch_and_wip_caches(self):
        """Post-origin_tip and pre-commit POLICY_WAKE rechecks clear _SWITCH and _WIP_COUNTS so lane switches
        and WIP limits changed mid-pass keep the whole park intact. A later eligible hand pass still gets one turn."""
        prs_file = self.t / "wip-prs.json"
        gh = self.t / "gh-wip-stub"
        gh.write_text("#!/bin/sh\n[ \"$1\" = pr ] && [ \"$2\" = list ] || exit 2\ncat '%s'\n" % prs_file)
        gh.chmod(0o755)
        self._cfg("wip-limit", "1\n")
        five_prs = json.dumps([{"number": i} for i in range(1, 6)])
        # 1. Lane switch off and WIP limit exceeded during origin_tip() each block POLICY_WAKE in run()
        for label, mutate in (
            ("builds lane off", lambda: self._seed_hosts_tree({"laptop": {"off": ["builds"], "at": self.clock}})),
            ("wip-limit exceeded", lambda: prs_file.write_text(five_prs)),
        ):
            self._seed_hosts()
            prs_file.write_text("[]")
            self.q._WIP_COUNTS.clear()
            self.posts.clear()
            self.events.clear()
            self._put(self._policy_entry(n=1, age=3600, host="laptop", pin_kind="typed", wip_step=True, history=[]))
            before = self._at()
            real_tip = self.q.origin_tip

            def mutate_during_tip(repo, branch, timeout=20, _fn=mutate):
                sha = real_tip(repo, branch, timeout=timeout)
                _fn()
                return sha
            with patch.dict(os.environ, {"DISPATCH_GH": str(gh)}), \
                 patch.object(self.q, "origin_tip", mutate_during_tip):
                got = self._run()
            self.assertEqual(got["moves"], [], "must not wake when %s during origin_tip" % label)
            cur = self._at()
            self.assertEqual(cur, before, "failed proof must preserve the whole entry: " + label)
            self.assertEqual(self.r.spent(cur, "tries", "scope-word", self.tip)["n"], 0, label)
            self.assertEqual(self.posts, [], "a temporary refusal must not ask: " + label)
            # A fresh pass after the temporary cause clears still owns the original unused turn.
            self._seed_hosts()
            prs_file.write_text("[]")
            self.q._WIP_COUNTS.clear()
            with patch.dict(os.environ, {"DISPATCH_GH": str(gh)}):
                recovered = self._run(hand=True)
            self.assertEqual([(m["act"], m["result"]) for m in recovered["moves"]], [("wake", "queued")], label)
            cur = self._at()
            self.assertEqual(tuple(cur[f] for f in ("host", "pin_kind", "branch")),
                             tuple(before[f] for f in ("host", "pin_kind", "branch")), label)
            self.assertNotIn("tip", cur, "a queued build must shed its held attempt's tip")
            self.assertEqual([d["tip"] for kind, d in self.events if kind == "redrive-accepted" and d["act"] == "wake"],
                             [self.tip], label)
            self.assertFalse(self.q.vendor_road(cur), label)
            self.assertIsNone(self.q.bad_args(cur), label)
            self.assertEqual(self.r.spent(cur, "tries", "scope-word", self.tip)["n"], 1, label)
            self.assertEqual(self._run(hand=True)["moves"], [], "a queued fallback must not wake twice: " + label)
        # 2. Lane switch off and WIP limit exceeded between propose() and act() each block commit in act()
        for label, mutate, want_word in (
            ("builds lane off", lambda: self._seed_hosts_tree({"laptop": {"off": ["builds"], "at": self.clock}}),
             "lane switched off"),
            ("wip-limit exceeded", lambda: prs_file.write_text(five_prs), "open PRs (limit 1)"),
        ):
            self._seed_hosts()
            prs_file.write_text("[]")
            self.q._WIP_COUNTS.clear()
            ep = self._policy_entry(n=2, age=3600, host="laptop", pin_kind="typed", wip_step=True, history=[])
            self._put(ep)
            read = [(self.store, self.store.entries())]
            with patch.dict(os.environ, {"DISPATCH_GH": str(gh)}):
                op, h, _, _ = self.r.propose(self._ns(), self.store, "j0", ep, read, self.clock + 60)
                self.assertIs(h, self.r.POLICY_WAKE, label)
                mutate()
                used = [0]
                res = self.r.act(self._ns(), self.store, "j0", op, h, used, entries=read[0][1])
            self.assertTrue(res.startswith("held:") and want_word in res, (label, res))
            self.assertEqual(used, [0], label)
            cur = self._at()
            self.assertEqual(cur, ep, "pre-commit refusal must preserve the whole entry: " + label)
            self.assertEqual(self.r.spent(cur, "tries", "scope-word", self.tip)["n"], 0, label)

    def test_spent_policy_on_writes_only_local_store_still_asks_once(self):
        self._cfg("queue-mode", "writes\n")
        local = self.q.Local("dock")
        local.dir.mkdir(parents=True, exist_ok=True)
        for n, code, why, row in ((71, "scope-word", "vendor scope-word refusal", "scope-word"),
                                  (72, "other", "vendor checkpoint changed hooks", "policy")):
            e = self._policy_entry(n=n, code=code, why=why, host="laptop", pin_kind="typed",
                                   redrive={"tries": {self.tip + " " + row: {"n": 1, "waits": 0, "at": self.clock - 3600}}})
            (local.dir / "j0.json").write_text(json.dumps(e))
            self.posts.clear()
            self.assertEqual(self.r.described(self._ns(), e, e["park"])["actor"], self.q.hold_mod().SKIPPER)
            got = self._run(writes_only=True)
            self.assertEqual([(m["act"], m["result"]) for m in got["moves"]], [("send", "sent")], row)
            cur = local.entries()["j0"]
            self.assertEqual((cur["state"], cur["host"], cur["args"]), (e["state"], e["host"], e["args"]))
            self.assertEqual(self.r.spent(cur, "tries", row, self.tip)["n"], 1)
            self.assertEqual(self.r.spent(cur, "relays", code, self.tip)["n"], 1)
            self.assertIsNotNone(self.r.receipt(self._ns(), cur))
            self.assertEqual(self._run(writes_only=True)["moves"], [])
            self.assertEqual(len(self.posts), 1)

    def test_origin_change_between_proposal_and_commit_preserves_park(self):
        origin = "--git-dir=%s" % self.origin
        ref = "refs/heads/" + self.branch
        tree = self._git(origin, "rev-parse", self.tip + "^{tree}")
        moved = self._git(origin, "commit-tree", tree, "-p", self.tip, "-m", "later work")
        for change in ("advance", "delete", "unread"):
            e = self._policy_entry(n=73, host="laptop", pin_kind="typed")
            self._put(e)
            op, h, _, _ = self.r.propose(self._ns(), self.store, "j0", e,
                                        [(self.store, self.store.entries())], self.clock + 60)
            self.assertIs(h, self.r.POLICY_WAKE)
            try:
                if change == "advance":
                    self._git(origin, "update-ref", ref, moved)
                elif change == "delete":
                    self._git(origin, "update-ref", "-d", ref)
                probe = patch.object(self.q, "origin_tip", return_value=None) if change == "unread" else contextlib.nullcontext()
                with probe:
                    used = [0]
                    result = self.r.act(self._ns(), self.store, "j0", op, h, used)
                self.assertTrue(result.startswith("held:"), (change, result))
                self.assertEqual(used, [0], change)
                self.assertEqual(self._at(), e, change)
                self.assertEqual(self.r.spent(self._at(), "tries", "scope-word", self.tip)["n"], 0)
            finally:
                self._git(origin, "update-ref", ref, self.tip)

    def test_account_crashes_are_unread_at_proof_and_reserved_ask(self):
        mode = self.t / "account-result"
        acct = self.t / "account-result-stub"
        acct.write_text("#!/bin/sh\ncase \"$(cat '%s')\" in\n"
                        "crash) kill -KILL $$;;\nodd) exit 77;;\nerror) printf 'account failed\\n' >&2; exit 1;;\n"
                        "exit-three) printf '{\"account\":null,\"skipped\":[[\"acct-a\",\"week 99%%\"]]}\\n'; exit 3;;\n"
                        "unknown) printf \"account: no account 'acct-a' in fixture\\n\" >&2; exit 1;;\n"
                        "disabled) printf 'account: acct-a is disabled in fixture\\n' >&2; exit 1;;\n"
                        "esac\n" % mode)
        acct.chmod(0o755)
        e = self._policy_entry(n=74, host="laptop", pin_kind="typed", account="acct-a",
                               args=["--harness", "codex", "--needs", "codex", "--account", "acct-a"])
        with patch.dict(os.environ, {"DISPATCH_ACCOUNT": str(acct)}):
            for ending in ("crash", "odd", "error", "exit-three"):
                mode.write_text(ending)
                self.q.login_here.cache_clear()
                self._put(e)
                self.assertEqual(self._run()["moves"], [], ending)
                self.assertIn(self.q.LOGIN_UNREAD, self.q.login_here("acct-a"), ending)
                self.assertIsNone(self.q.forced_login_fault("acct-a"), ending)
                self.assertEqual(self._at(), e, ending)
                self.assertEqual(self.posts, [], ending)
                for refusal in ("unknown", "disabled"):
                    mode.write_text(refusal)
                    self.q.login_here.cache_clear()
                    op, h, _, _ = self.r.propose(self._ns(), self.store, "j0", e,
                                                [(self.store, self.store.entries())], self.clock + 60)
                    self.assertIs(h, self.r.POLICY_ASK, refusal)
                    mode.write_text(ending)
                    result = self.r.act(self._ns(), self.store, "j0", op, h, [0])
                    self.assertTrue(result.startswith("held:"), (ending, result))
                    cur = self._at()
                    self.assertEqual(cur["park"], e["park"])
                    self.assertEqual(self.r.spent(cur, "relays", "scope-word", self.tip)["n"], 0)
                    self.assertIsNone(self.r.receipt(self._ns(), cur))
                    self.assertEqual(self.posts, [])
                    self._put(e)

    def test_peer_breaker_races_proof_and_reducer(self):
        moves = [{"move": "update", "word": "settle", "key": "peer-%d" % i, "lease": 1,
                  "host": "buildbox" if i % 2 else "peerbox", "entry_kind": "build", "arm": "claude",
                  "outcome": "failed", "cls": "arm", "code": "unavailable", "state": "queued", "at": self.clock - 10 + i}
                 for i in range(4)]
        e = self._policy_entry(n=75, host="laptop", pin_kind="typed")
        for boundary in ("origin", "act", "commit", "unread"):
            self._put(e)
            self.events.clear()
            real_tip, real_commit = self.q.origin_tip, self.r.commit

            def publish_during_tip(*a, **kw):
                tip = real_tip(*a, **kw)
                self._put(e, moves=moves)
                return tip

            def publish_during_commit(q, s, op, dry=False):
                self._put(e, moves=moves)
                if boundary == "unread":
                    with patch.object(self.q, "cached_ref_moves", side_effect=self.q.Torn("log unread")):
                        return real_commit(q, s, op, dry)
                return real_commit(q, s, op, dry)

            if boundary == "origin":
                with patch.object(self.q, "origin_tip", publish_during_tip):
                    self.assertEqual(self._run()["moves"], [])
            else:
                op, h, _, _ = self.r.propose(self._ns(), self.store, "j0", e,
                                            [(self.store, self.store.entries())], self.clock + 60)
                self.assertIs(h, self.r.POLICY_WAKE)
                if boundary == "act":
                    self._put(e, moves=moves)
                fence = patch.object(self.r, "commit", publish_during_commit) if boundary in ("commit", "unread") else contextlib.nullcontext()
                with fence:
                    used = [0]
                    result = self.r.act(self._ns(), self.store, "j0", op, h, used)
                self.assertEqual(used, [0], (boundary, result))
                self.assertIn("health did not read" if boundary == "unread" else "breaker is open", result)
            self.assertEqual(self._at(), e, boundary)
            self.assertEqual(self.r.spent(self._at(), "tries", "scope-word", self.tip)["n"], 0)
            self.assertFalse([d for kind, d in self.events if kind == "redrive-accepted"])
            entries = self.store.entries()
            self.assertEqual(self.q.queue_blame().claim_hold(self.q.store_blame(self.store, entries=entries),
                                                           "laptop", "build", "claude", self.clock),
                             "the claude arm's breaker is open")

    def test_dry_listing_has_no_side_effects(self):
        """Findings 6 & 11: lift --cleared --dry-run creates no switch clone/fetch, writes no wip-counts.json,
        appends no tenancy-refused event, and invokes no live account --probe or expiring call."""
        # Stub account CLI recording every invocation
        acct_log = self.t / "acct.log"
        acct = self.t / "account-stub"
        acct.write_text("#!/bin/sh\necho \"$*\" >> '%s'\n"
                        "if [ \"$1\" = limits ]; then echo '[{\"label\":\"acct-a\",\"provider\":\"claude\",\"here\":true,\"enabled\":true,\"logged_out\":true,\"login_end_off\":true}]'; exit 0; fi\n"
                        "if [ \"$1\" = tenancy ]; then echo '{\"here\":false,\"why\":\"none\"}'; exit 3; fi\n"
                        "exit 0\n" % acct_log)
        acct.chmod(0o755)
        gh_log = self.t / "gh.log"
        gh = self.t / "gh-stub"
        gh.write_text("#!/bin/sh\necho \"$*\" >> '%s'\necho '[]'\n" % gh_log)
        gh.chmod(0o755)
        (self.t / "repos.json").write_text(json.dumps({
            "repos": {},
            "scopes": {
                "dock": {"repos": ["shop"], "yard": "buildbox"},
                "tscope": {"confidential": True, "fence": "logins", "repos": ["shop-t"], "yard": "buildbox", "berths": ["laptop"]},
            },
        }))
        # Put three policy parks: wip_step build (no session), named logged-out account, and tenant-fenced repo
        e_wip = self._policy_entry(n=1, age=3600, wip_step=True, history=[])
        e_acct = self._policy_entry(n=2, age=3600, host="laptop", pin_kind="typed",
                                    args=["--harness", "codex", "--needs", "codex", "--account", "acct-a"], account="acct-a")
        self._put(e_wip, e_acct)
        # Fresh home: no Hosts clone yet
        self.q._SWITCH.clear()
        self.q.login_here.cache_clear()
        self.q.tenancy_refusal.cache_clear()
        self.events.clear()
        wip_file = self.q.cache() / "wip-counts.json"
        wip_file.unlink(missing_ok=True)
        with patch.dict(os.environ, {"DISPATCH_ACCOUNT": str(acct), "PATH": str(self.t) + ":" + os.environ.get("PATH", "")}):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = self.r.listing(self._ns(), as_json=True)
            # Also verify tenant-fenced repo via _policy_judge(..., dry=True) writes no tenancy-refused event
            t_repo = self.t / "projects/shop-t"
            if not (t_repo / ".git").exists():
                self._git("clone", "-q", str(self.origin), str(t_repo))
            e_ten = self._policy_entry(n=3, age=3600, host="laptop", pin_kind="typed", repo="shop-t")
            self.r._policy_judge(self._ns(), None, "j2", e_ten, dry=True)
        self.assertEqual(rc, 0)
        self.assertNotIn("v", self.q._SWITCH, "dry listing must not run live switch_view fetch")
        self.assertEqual(self.q.Hosts(str(self.home)).cached(), "", "dry listing must not fetch hosts ref")
        self.assertFalse(wip_file.exists(), "dry listing must not write wip-counts.json")
        self.assertFalse(gh_log.exists(), "dry listing must not invoke gh pr list")
        self.assertFalse([ev for ev in self.events if ev[0] == "tenancy-refused"], "dry listing must not log tenancy-refused")
        acct_calls = acct_log.read_text().splitlines() if acct_log.exists() else []
        self.assertFalse([c for c in acct_calls if "logged-out" in c or "expiring" in c],
                         "dry listing must not invoke live account probes: %s" % acct_calls)


if __name__ == "__main__":
    unittest.main()
