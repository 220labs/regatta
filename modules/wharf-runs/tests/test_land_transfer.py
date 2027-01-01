#!/usr/bin/env python3
"""park-wakes-redo S17: transfer a proved built park's landing once to an eligible peer.

Exercises real `_sweep`, `by_hand` (`lift --cleared`), `survey` (`--dry-run`), `land_approve`,
`land_put_step`, `_land_pass`, `ledger_to_finish`, `finish_bad`, `claimable`, `record_launch_state`,
`resume_force`, `op_moves`, and `queue_blame.fold_moves` on scratch git repositories and a bare queue home.
Run by test_queue.sh, or alone. Every name is synthetic."""
import contextlib
import copy
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
DROP = ("CLAUDE", "DISPATCH_", "REGATTA_", "AUTOFINISH", "SKIPPER", "WEEKLY_RUN", "GIT_", "ASK_", "PLAN_",
        "HARNESS_", "HELM_", "SPACESHEEP", "MEMO_", "SRT_", "CHECK_LOGS", "PLANS_DIR")
T0 = 1_800_000_000


def git(*args, inp=None):
    return subprocess.run(["git", *args], input=inp, stdin=None if inp is not None else subprocess.DEVNULL,
                          capture_output=True, text=True, check=True).stdout.strip()


class LandTransferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if "t" in LandTransferTests.__dict__:
            return
        top = tempfile.TemporaryDirectory()
        unittest.addModuleCleanup(top.cleanup)
        cls.t = t = Path(top.name).resolve()
        for d in ("user", "config/wharf-runs", "config/wharf", "config/regatta", "config/lighthouse", "af-open", "af-shut", "plans"):
            (t / d).mkdir(parents=True)
        (t / "af-open/landings").write_text('{"by": "test", "ts": 1}\n')
        (t / "gitconfig").write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n"
                                     "[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n")
        (t / "launchctl").write_text("#!/bin/sh\nexit 0\n")
        (t / "launchctl").chmod(0o755)
        cls.lander_args, cls.lander_spec = t / "lander.calls", t / "lander.spec.json"
        (t / "lander").write_text(
            "#!/bin/sh\nprintf '%%s\\n' \"$*\" >> '%s'\n"
            "if [ -n \"${LANDER_SAYS:-}\" ]; then printf '%%s\\n' \"$LANDER_SAYS\"; else cat '%s'; fi\n"
            "exit \"${LANDER_RC:-0}\"\n" % (cls.lander_args, cls.lander_spec)
        )
        (t / "lander").chmod(0o755)
        cls.acct_state, cls.acct_calls = t / "acct-state.json", t / "acct.calls"
        (t / "account").write_text(
            "#!%s\nimport json, sys\n"
            "with open(%r, 'a') as f: f.write(json.dumps(sys.argv[1:]) + '\\n')\n"
            "st = json.loads(open(%r).read())\n"
            "if sys.argv[1:2] != ['limits']: sys.exit(1)\n"
            "lbl = sys.argv[2]\n"
            "mode = st.get(lbl, 'missing')\n"
            "if mode == 'ok':\n"
            "    print(json.dumps([{'label': lbl, 'provider': 'claude', 'here': True, 'enabled': True}]))\n"
            "    sys.exit(0)\n"
            "if mode == 'logged_out':\n"
            "    print(json.dumps([{'label': lbl, 'provider': 'claude', 'here': True, 'enabled': True, 'logged_out': True}]))\n"
            "    sys.exit(0)\n"
            "if mode == 'unread':\n"
            "    sys.stderr.write('boom\\n')\n"
            "    sys.exit(2)\n"
            "sys.stderr.write(f'account: no account {lbl!r} in registry\\n')\n"
            "sys.exit(1)\n" % (sys.executable, str(cls.acct_calls), str(cls.acct_state))
        )
        (t / "account").chmod(0o755)
        for key, text in (("home", ROOT), ("regatta/laptop", "travelbook"), ("wharf-runs/queue-repo", t / "queue.git"),
                          ("wharf-runs/hosts-sample", "off"), ("lighthouse/ff-sweep", "off"),
                          ("wharf-runs/redrive", "on"), ("wharf-runs/land-put-bound", "600"),
                          ("wharf-runs/land-park-bound", "3600"), ("wharf-runs/features", "laptop:finish-queue\nbuildbox:finish-queue\n")):
            (t / "config" / key).write_text("%s\n" % text)
        env = {k: v for k, v in os.environ.items() if not k.startswith(DROP)}
        env.update(HOME=str(t / "user"), REGATTA_CONFIG=str(t / "config"), REGATTA_HOME=str(ROOT),
                   GIT_CONFIG_GLOBAL=str(t / "gitconfig"), ACCOUNTS_FILE=str(t / "no-accounts.json"),
                   DISPATCH_HOST="laptop", DISPATCH_LAUNCHCTL=str(t / "launchctl"),
                   DISPATCH_QUEUE_PUT_PAUSE="0", DISPATCH_QUEUE_LANDER=str(t / "lander"),
                   DISPATCH_ACCOUNT=str(t / "account"), AUTOFINISH_STATE_DIR=str(t / "af-open"),
                   PLANS_DIR=str(t / "plans"), BUILDERCOIN_PUBLISH="off", DISPATCH_DOC_PRIORITY="0", TZ="UTC", PYTHONDONTWRITEBYTECODE="1")
        p = patch.dict(os.environ, env, clear=True)
        p.start()
        unittest.addModuleCleanup(p.stop)
        sys.path[:0] = [str(ROOT / "modules/regatta/tests"), str(ROOT / "modules/regatta/hooks")]
        import own_config
        import common
        own_config.own(t, "test_land_transfer.py")
        cls.q = common.load_source("dq_land_transfer", str(ROOT / "modules/wharf-runs/bin/dispatch-queue"))
        cls.rd = cls.q.redrive_lib()
        cls.lt = sys.modules["land_transfer"]
        git("init", "-q", "--bare", str(t / "queue.git"))
        cls.orig = t / "repo-origin.git"
        cls.repo = t / "repo"
        git("init", "-q", "--bare", str(cls.orig))
        git("init", "-q", "-b", "main", str(cls.repo))
        (cls.repo / "f").write_text("base\n")
        git("-C", str(cls.repo), "add", "f")
        git("-C", str(cls.repo), "commit", "-qm", "init")
        git("-C", str(cls.repo), "remote", "add", "origin", str(cls.orig))
        git("-C", str(cls.repo), "push", "-q", "origin", "main")
        (t / "config/wharf/repos.json").write_text(json.dumps({
            "repos": {"repo": {"path": str(cls.repo), "hosts": ["laptop", "buildbox"]}},
            "scopes": {},
        }))

    def setUp(self):
        q, t = self.q, self.t
        for ref in (q.REF, q.HOSTS_REF):
            subprocess.run(["git", "--git-dir=" + str(t / "queue.git"), "update-ref", "-d", ref], capture_output=True)
        for p in (q.qdir(), q.cache() / "queue-local", q.logdir() / "queue.jsonl", q.logdir() / "run-seed-runs",
                  t / "plans", self.lander_args, self.acct_calls):
            shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)
        (t / "plans").mkdir(parents=True, exist_ok=True)
        q._FRESH.clear()
        q._DOWN.clear()
        q._ORIGIN_SEEN.clear()
        q._RETIRED.clear()
        self.rd._clear_claim_caches(q)
        (t / "config/wharf-runs/redrive").write_text("on\n")
        (t / "config/wharf-runs/features").write_text("laptop:finish-queue\nbuildbox:finish-queue\n")
        (t / "config/wharf-runs/only").unlink(missing_ok=True)
        (t / "config/wharf-runs/queue-repos").unlink(missing_ok=True)
        self.acct_state.write_text(json.dumps({"acct-here": "ok", "acct-gone": "missing", "acct-unread": "unread"}))
        self.clock = [T0 + 1000]
        os.environ["AUTOFINISH_STATE_DIR"] = str(t / "af-open")
        os.environ["DISPATCH_HOST"] = "laptop"
        self.store = q.Fleet(str(t / "queue.git"))
        self.wts = []
        self.refs = []
        self.addCleanup(self._cleanup_git)
        self.set_host_row("buildbox", self.clock[0] - 60)

    def _cleanup_git(self):
        for wt in self.wts:
            subprocess.run(["git", "-C", str(self.repo), "worktree", "remove", "--force", str(wt)], capture_output=True)
        for ref in self.refs:
            subprocess.run(["git", "--git-dir=" + str(self.orig), "update-ref", "-d", ref], capture_output=True)
            if ref.startswith("refs/heads/"):
                subprocess.run(["git", "-C", str(self.repo), "branch", "-D", ref[len("refs/heads/"):]], capture_output=True)

    def ns(self):
        return SimpleNamespace(**vars(self.q))

    def set_mode(self, br, mode):
        f = self.t / "plans/branch-modes.json"
        bm = json.loads(f.read_text()) if f.exists() else {}
        key = self.q.helm_lib().branch_key(br, str(self.q.repo_path(str(self.repo))))
        bm.pop(key, None) if mode is None else bm.__setitem__(key, {"mode": mode, "ts": 1})
        f.write_text(json.dumps(bm))

    def set_host_row(self, host, at):
        hs = self.q.Hosts(str(self.t / "queue.git"))
        hs.put(host, {"host": host, "at": at, "features": ["finish-queue"], "protocol": self.q.QUEUE_PROTOCOL}, refresh=True)

    def mk_branch(self, topic, brief=False):
        br = "claude/buildbox/2026-12-22-" + topic
        wt = self.t / ("wt-" + topic)
        git("-C", str(self.repo), "worktree", "add", "-q", "-b", br, str(wt), "origin/main")
        self.wts.append(wt)
        self.refs.append("refs/heads/" + br)
        (wt / "f").write_text("work " + topic + "\n")
        if brief:
            (wt / "docs/handoff").mkdir(parents=True, exist_ok=True)
            (wt / ("docs/handoff/2026-12-22-%s.md" % topic)).write_text("# brief %s\n" % topic)
            git("-C", str(wt), "add", "docs/handoff/2026-12-22-%s.md" % topic)
        git("-C", str(wt), "add", "f")
        git("-C", str(wt), "commit", "-qm", "build " + topic)
        tip = git("-C", str(wt), "rev-parse", "HEAD")
        git("-C", str(wt), "push", "-q", "origin", br)
        # Remove destination worktree by default so peer only has the clone & origin ref.
        git("-C", str(self.repo), "worktree", "remove", "--force", str(wt))
        self.wts.remove(wt)
        git("-C", str(self.repo), "branch", "-D", br)
        return br, tip

    def built_entry(self, topic, br, tip, code="land", src="buildbox", pat=None, ra_at=None,
                    approval=True, evidence=None, **extra):
        pat = T0 if pat is None else pat
        ra_at = (self.clock[0] - 120) if ra_at is None else ra_at
        sid = "sess-" + topic
        jid = ("%032x" % (abs(hash(topic)) % (1 << 120)))
        eid = "id-" + topic
        park = {"at": pat, "by": src, "cls": "landing", "code": code, "reason": "built", "tip": tip, "wake": "lander-put"}
        lp = {"at": pat, "n": 0, "waited": ra_at, "wait_why": self.q.LANDINGS_OFF_WAIT}
        if approval is True:
            ra = {"session": sid, "job": jid, "id": eid, "park_at": pat, "park_code": code, "park_gen": 1,
                  "lease": 1, "tip": tip, "host": src, "status": "approved", "at": ra_at,
                  "switch": "off", "held_work": False, "mode": "default"}
            if evidence is not None:
                ra["evidence"] = evidence
            lp["reply_approval"] = ra
        elif isinstance(approval, dict):
            lp["reply_approval"] = approval
        e = {"id": eid, "job_id": jid, "key": "repo--" + topic, "repo": str(self.repo), "branch": br,
             "topic": topic, "state": "parked", "kind": "", "priority": "normal", "rank": 2,
             "needs": ["keep"], "host": "", "prefer": src, "args": [], "env": {}, "mode": "default",
             "account": "", "queued_at": pat - 100, "put_at": pat - 100, "event_at": pat, "lease_n": 1,
             "park_gen": 1, "step": 1, "step_since": 0, "ran_on": src, "tip": tip, "land_end_session": sid,
             "park": park, "land_put": lp,
             "history": [{"n": 1, "host": src, "session": sid, "outcome": "built", "kind": "build:claude", "at": pat}]}
        e.update(extra)
        return e

    def put_entries(self, entries, with_meta=False):
        top = "--git-dir=" + str(self.t / "queue.git")
        rows = "".join("100644 blob %s\t%s.json\n" % (
            git(top, "hash-object", "-w", "--stdin", inp=json.dumps(e)), k) for k, e in sorted(entries.items()))
        sub = git(top, "mktree", inp=rows)
        root_rows = "040000 tree %s\tqueue\n" % sub
        if with_meta:
            empty_blob = git(top, "hash-object", "-w", "--stdin", inp="{}\n")
            root_rows += "100644 blob %s\tretired.json\n100644 blob %s\t%s\n" % (empty_blob, empty_blob, self.q.WORK_FILE)
        tree = git(top, "mktree", inp=root_rows)
        git(top, "update-ref", self.q.REF, git(top, "commit-tree", tree, "-m", "fixture"))
        self.q._FRESH.clear()

    def get_entry(self, key):
        self.q._FRESH.clear()
        return self.store.entries().get(key)

    def run_pass(self, hand=True, expect_rc=0):
        buf = io.StringIO()
        with patch.object(self.q, "now", lambda: self.clock[0]), contextlib.redirect_stdout(buf):
            if hand:
                rc = self.rd.by_hand(self.ns(), as_json=True)
                self.assertEqual(rc, expect_rc, buf.getvalue())
                return json.loads(buf.getvalue())
            with contextlib.ExitStack() as stack:
                for name, fn in (("stores", lambda reg=None: [self.store]), ("claim", lambda *a: []),
                                 ("retired_hosts", lambda: set()), ("reput_dead", lambda *a: []),
                                 ("shadow_sweep", lambda *a: None), ("sample_soon", lambda **kw: None),
                                 ("poll_tend", lambda *a: None), ("close_cards", lambda: []),
                                 ("answers_sweep", lambda *a: None), ("audit_pass", lambda: None),
                                 ("kicks_mid_pass", lambda *a: False), ("sweep_canaries", lambda *a: None),
                                 ("sweep_leftovers", lambda *a: None), ("memory_alarm", lambda *a: False)):
                    stack.enter_context(patch.object(self.q, name, fn))
                stack.enter_context(patch.object(self.q.Fleet, "collect", lambda *a, **kw: None))
                rc = self.q._sweep(SimpleNamespace(cap=1), SimpleNamespace(
                    launchctl=str(self.t / "launchctl"), cap=1, prefix="org.example", jobbin="/bin/false"))
                self.assertEqual(rc, expect_rc, buf.getvalue())
            return buf.getvalue()

    def test_transfer_both_callers_land_and_no_handover_once_and_disabled_paths(self):
        for hand in (True, False):
            for code in ("land", "no-handover"):
                with self.subTest(hand=hand, code=code):
                    topic = "ok-%s-%s" % (code, "h" if hand else "s")
                    br, tip = self.mk_branch(topic)
                    key = "repo--" + topic
                    # Healthy source approval 800 s old (> 600 s, < 1500 s) still transfers (S16 carry note).
                    e = self.built_entry(topic, br, tip, code=code, ra_at=self.clock[0] - 800)
                    self.put_entries({key: e})

                    # Off and dry paths never mutate.
                    for mode in ("off", "dry"):
                        (self.t / "config/wharf-runs/redrive").write_text(mode + "\n")
                        self.run_pass(hand=hand, expect_rc=3 if (hand and mode == "off") else 0)
                        self.assertEqual(self.get_entry(key)["state"], "parked", mode)
                    (self.t / "config/wharf-runs/redrive").write_text("on\n")

                    # Before D4-C bound: refused NOT_DUE and listing reports next try time.
                    self.clock[0] = T0 + 300
                    self.set_host_row("buildbox", self.clock[0] - 30)
                    e_early = self.built_entry(topic, br, tip, code=code, ra_at=self.clock[0] - 10)
                    self.put_entries({key: e_early})
                    with patch.object(self.q, "now", lambda: self.clock[0]):
                        sv = self.rd.survey(self.ns(), self.clock[0])
                    row = next(r for r in sv["parks"] if r["key"] == key)
                    self.assertEqual(row["next"], T0 + 600)
                    self.run_pass(hand=hand)
                    self.assertEqual(self.get_entry(key)["state"], "parked")

                    # Past D4-C bound: dry listing proposes `land`, then `on` transfers once.
                    self.clock[0] = T0 + 1000
                    self.set_host_row("buildbox", self.clock[0] - 60)
                    e_due = self.built_entry(topic, br, tip, code=code, ra_at=self.clock[0] - 800)
                    self.put_entries({key: e_due})
                    with patch.object(self.q, "now", lambda: self.clock[0]):
                        sv = self.rd.survey(self.ns(), self.clock[0])
                    row = next(r for r in sv["parks"] if r["key"] == key)
                    self.assertTrue(row["proposal"].startswith("land:"), row)

                    self.run_pass(hand=hand)
                    got = self.get_entry(key)
                    self.assertEqual(got["state"], "queued")
                    self.assertEqual(got["kind"], "finish")
                    self.assertEqual(got["actor"], "sweep")
                    self.assertEqual(got["tip"], tip)
                    self.assertEqual(got["args"], [])
                    self.assertEqual(got["env"], {})
                    self.assertTrue(got["unattended"])
                    self.assertEqual(got["finish"]["by"], "handed")
                    self.assertEqual(got["finish"]["rule"], "C")
                    self.assertFalse(got["finish"]["merge"])
                    self.assertFalse(got["finish"]["hold"])
                    self.assertTrue(got["finish"]["origin_has_tip"])
                    self.assertNotIn("land_put", got)
                    self.assertNotIn("park", got)
                    self.assertEqual(got["redrive"]["tries"][tip + " " + code]["n"], 1)
                    self.assertIsNone(self.q.finish_bad(got))
                    self.assertIsNone(self.q.claimable(got, "laptop", t=self.clock[0], fleet=True))

                    # Ledger replay clears park evidence and records shadow kind == finish.
                    qb = self.q.queue_blame()
                    moves = self.q.op_moves({"op": "redrive", "act": "land", "key": key, "by": "sweep", "actor": "sweep",
                                             "rid": "a" * 32, "code": code, "tip": tip}, e_due, got, None)
                    st = qb.fold_moves([{"at": T0, "key": key, "word": "poison-park", "park_cls": "host"},
                                        dict(moves[0], at=self.clock[0])], {key: got}, now=self.clock[0])
                    self.assertNotIn(key, st["job_parks"])

                    # cmd_health activity["put"] counts S17 peer landing transfers (`word='redrive', act='land', state='queued'`).
                    hbuf = io.StringIO()
                    with patch.object(self.q, "now", lambda: self.clock[0]), contextlib.redirect_stdout(hbuf):
                        hrc = self.q.cmd_health(SimpleNamespace(cached=True, json=True, store="fleet"), SimpleNamespace())
                    self.assertEqual(hrc, 0, hbuf.getvalue())
                    self.assertGreaterEqual(json.loads(hbuf.getvalue())["stores"]["fleet"]["activity"]["put"], 1)

                    # Re-parked on the exact same tip + code cannot transfer a second time (LAND_TRIES == 1).
                    reparked = self.built_entry(topic, br, tip, code=code, ra_at=self.clock[0] - 10,
                                                redrive=got["redrive"], park_gen=2)
                    reparked["land_put"]["reply_approval"]["park_gen"] = 2
                    self.put_entries({key: reparked})
                    self.run_pass(hand=hand)
                    # Nor under the other built code: the two share the one transfer of a tip.
                    other = "no-handover" if code == "land" else "land"
                    self.assertEqual(self.rd.spent(reparked, "tries", other, tip)["n"], 1)
                    self.assertEqual(self.rd.spent(reparked, "tries", other, "f" * 40)["n"], 0)
                    self.assertEqual(self.get_entry(key)["state"], "parked")

    def test_source_freshness_stale_silent_revoked_and_switch_on_rest(self):
        br, tip = self.mk_branch("fresh")
        key = "repo--fresh"

        # Silent source: missing host row on refs/regatta/hosts.
        subprocess.run(["git", "--git-dir=" + str(self.t / "queue.git"), "update-ref", "-d", self.q.HOSTS_REF], check=True)
        self.put_entries({key: self.built_entry("fresh", br, tip)})
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(key)["state"], "parked")

        # Stale source host row (> BERTH_FRESH = 1200 s).
        self.set_host_row("buildbox", self.clock[0] - 1300)
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(key)["state"], "parked")

        # A row a little ahead is a clock's difference or one put during the pass; far ahead is a fault.
        for ahead, why in ((20, ""), (300, "in the future")):
            self.set_host_row("buildbox", self.clock[0] + ahead)
            with patch.object(self.q, "now", lambda: self.clock[0]):
                got = self.lt._source_fresh(self.ns(), "buildbox", self.clock[0], self.rd.time.monotonic() + 30)
            self.assertTrue(got.endswith(why) if why else got == "", (ahead, got))

        # Fresh source host row, but stale reply_approval (> 1500 s for 1 park) or future timestamp.
        self.set_host_row("buildbox", self.clock[0] - 60)
        for ra_at in (self.clock[0] - 1600, self.clock[0] + 60):
            self.put_entries({key: self.built_entry("fresh", br, tip, ra_at=ra_at)})
            self.run_pass(hand=True)
            self.assertEqual(self.get_entry(key)["state"], "parked")

        # Multi-park scaling: 4 parks on buildbox widen max_age to 2100 s (3 passes), refusing 2200 s.
        extra = {}
        for i in range(3):
            extra["repo--other-%d" % i] = self.built_entry("other-%d" % i, br, tip, ra_at=self.clock[0] - 10)
        self.assertEqual(self.lt.approval_max_age(self.ns(), "buildbox", [(self.store, {key: self.built_entry("fresh", br, tip), **extra})]), 2100)
        self.put_entries({key: self.built_entry("fresh", br, tip, ra_at=self.clock[0] - 1800), **extra})
        # Still transfers the oldest due entry cleanly when within 2100 s.
        self.put_entries({key: self.built_entry("fresh", br, tip, pat=T0 - 50, ra_at=self.clock[0] - 1800), **extra})
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(key)["state"], "queued")

        # Revoked / mismatched approvals are refused.
        for bad in ({"status": "retry"}, {"status": "vetoed"}, {"switch": "on"}, {"held_work": True}, {"mode": "ask"}, {"lease": 99}):
            e = self.built_entry("fresh", br, tip)
            e["land_put"]["reply_approval"].update(bad)
            self.put_entries({key: e})
            self.run_pass(hand=True)
            self.assertEqual(self.get_entry(key)["state"], "parked", bad)

        # Source host itself never peer-transfers its own park.
        self.put_entries({key: self.built_entry("fresh", br, tip, src="laptop")})
        self.set_host_row("laptop", self.clock[0] - 60)
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(key)["state"], "parked")

        # Retired source host and torn retirement register (both on Hosts ref and queue ref) fail closed.
        # A host that was retired and later unretired (retained in retired.json with retired=False) transfers cleanly.
        self.set_host_row("buildbox", self.clock[0] - 60)
        self.put_entries({key: self.built_entry("fresh", br, tip)})
        with patch.object(self.q, "retirement_view", lambda cached=False: {"buildbox": {"at": T0, "why": "gone"}}):
            self.run_pass(hand=True)
        self.assertEqual(self.get_entry(key)["state"], "parked")
        with patch.object(self.q.Hosts, "register_state", lambda self_, sha, timeout=60: (_ for _ in ()).throw(self.q.Torn("torn"))):
            self.run_pass(hand=True, expect_rc=3)
            self.assertIn("did not read", self.lt._source_fresh(self.ns(), "buildbox", self.clock[0], self.rd.time.monotonic() + 30))
        self.assertEqual(self.get_entry(key)["state"], "parked")
        with patch.object(self.q, "retirement_view", lambda cached=False: (_ for _ in ()).throw(self.q.Torn("torn"))):
            self.assertIn("did not read", self.lt._source_fresh(self.ns(), "buildbox", self.clock[0], self.rd.time.monotonic() + 30))
        self.set_host_row("buildbox", self.clock[0] - 7 * 3600)
        with patch.object(self.q, "now", lambda: self.clock[0]):
            self.assertEqual(self.store.do([{"op": "retire", "host": "buildbox",
                                             "record": {"at": T0, "who": "test", "why": "down", "from": "laptop"}}],
                                           "retire buildbox", defer=False), ["retired"])
        self.q._RETIRED.clear()
        self.set_host_row("buildbox", self.clock[0] - 60)
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(key)["state"], "parked")
        with patch.object(self.q, "now", lambda: self.clock[0]):
            self.assertEqual(self.store.do([{"op": "unretire", "host": "buildbox",
                                             "record": {"at": T0 + 10, "who": "test", "why": "back", "from": "laptop"}}],
                                           "unretire buildbox", defer=False), ["unretired"])
        self.q._RETIRED.clear()
        self.set_host_row("buildbox", self.clock[0] - 60)
        self.put_entries({key: self.built_entry("fresh", br, tip)})
        hs_chk = self.q.Hosts(str(self.t / "queue.git"))
        h_ret, _ = hs_chk.register_state(hs_chk.fetch())
        self.assertIn("buildbox", h_ret)
        self.assertFalse(h_ret["buildbox"]["retired"])
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(key)["state"], "queued")

        # When source's landing switch turns ON, _land_pass revokes reply_approval even on the 3rd park in `rest`.
        entries = {}
        cands = []
        for i in range(3):
            tp = "rev%d" % i
            b_i, t_i = self.mk_branch(tp)
            k_i = "repo--" + tp
            e_i = self.built_entry(tp, b_i, t_i, pat=T0 + i, src="buildbox")
            entries[k_i] = e_i
            cands.append((self.store, k_i, e_i, []))
        self.put_entries(entries)
        with patch.dict(os.environ, {"DISPATCH_HOST": "buildbox", "AUTOFINISH_STATE_DIR": str(self.t / "af-open")}), \
                patch.object(self.q, "now", lambda: self.clock[0]), \
                patch.object(self.q, "land_put_step", lambda *a: (1, "refused")):
            self.q._land_pass("buildbox", SimpleNamespace(cap=1), {"cands": cands, "wait": [None]})
        third = self.get_entry("repo--rev2")
        self.assertNotIn("reply_approval", third["land_put"], "3rd park in rest had its approval revoked when switch turned on")

        # A non-due built park on source also has its stale reply_approval revoked by _sweep when landings turn ON.
        b_nd, t_nd = self.mk_branch("rev-not-due")
        k_nd = "repo--rev-not-due"
        e_nd = self.built_entry("rev-not-due", b_nd, t_nd, pat=self.clock[0] - 10, src="buildbox")
        self.put_entries({k_nd: e_nd})
        with patch.dict(os.environ, {"DISPATCH_HOST": "buildbox", "AUTOFINISH_STATE_DIR": str(self.t / "af-open")}):
            self.run_pass(hand=False)
        self.assertNotIn("reply_approval", self.get_entry(k_nd)["land_put"])

    def test_prepared_build_evidence_preserved_and_open_intent_refused(self):
        # Ended prepared build: approval carries `evidence` matching origin's refs/build-intent/<branch>, transferred finish names it.
        br1, tip1 = self.mk_branch("prep-ok")
        k1 = "repo--prep-ok"
        # Missing or mismatched intent ref on origin for approved evidence is refused.
        self.put_entries({k1: self.built_entry("prep-ok", br1, tip1, evidence=tip1)})
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(k1)["state"], "parked")
        git("--git-dir=" + str(self.orig), "update-ref", "refs/build-intent/" + br1, tip1)
        self.refs.append("refs/build-intent/" + br1)
        self.put_entries({k1: self.built_entry("prep-ok", br1, tip1, evidence="e" * 40)})
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(k1)["state"], "parked")
        # Matching intent ref on origin transfers and preserves finish.evidence.
        self.put_entries({k1: self.built_entry("prep-ok", br1, tip1, evidence=tip1)})
        self.run_pass(hand=True)
        got1 = self.get_entry(k1)
        self.assertEqual((got1["state"], got1["finish"].get("evidence")), ("queued", tip1))

        # Malformed evidence in approval is refused.
        self.put_entries({k1: self.built_entry("prep-ok", br1, tip1, evidence="not-a-sha")})
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(k1)["state"], "parked")

        # Open-loop prepared build: refs/build-intent/<branch> exists on origin, no brief at tip, no approval evidence -> refused.
        br2, tip2 = self.mk_branch("prep-open", brief=False)
        git("--git-dir=" + str(self.orig), "update-ref", "refs/build-intent/" + br2, tip2)
        self.refs.append("refs/build-intent/" + br2)
        k2 = "repo--prep-open"
        self.put_entries({k2: self.built_entry("prep-open", br2, tip2, code="no-handover")})
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(k2)["state"], "parked")

        # Branch WITH a brief at tip (superseding any old intent ref) is allowed.
        br3, tip3 = self.mk_branch("prep-brief", brief=True)
        git("--git-dir=" + str(self.orig), "update-ref", "refs/build-intent/" + br3, tip3)
        self.refs.append("refs/build-intent/" + br3)
        k3 = "repo--prep-brief"
        self.put_entries({k3: self.built_entry("prep-brief", br3, tip3, code="no-handover")})
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(k3)["state"], "queued")

    def test_active_suspended_resumed_unvouched_logins_and_cas_withdrawal(self):
        # 1. Active vouched forced login: login available on destination -> finish.login + account + force_attended preserved.
        br1, tip1 = self.mk_branch("force-act")
        k1 = "repo--force-act"
        e1 = self.built_entry("force-act", br1, tip1, args=["--account", "acct-here", "--force"],
                              account="acct-here", force_attended=True)
        self.put_entries({k1: e1})
        self.run_pass(hand=True)
        g1 = self.get_entry(k1)
        self.assertEqual((g1["state"], g1["finish"].get("login"), g1.get("account"), g1.get("force_attended")),
                         ("queued", "acct-here", "acct-here", True))
        self.assertNotIn("forced_off", g1["finish"])
        self.assertIsNone(self.q.claimable(g1, "laptop", t=self.clock[0], fleet=True))
        # Claim recheck: if acct-here signs out before claim, claimable refuses.
        self.acct_state.write_text(json.dumps({"acct-here": "logged_out", "acct-gone": "missing", "acct-unread": "unread"}))
        self.rd._clear_claim_caches(self.q)
        self.assertIsNotNone(self.q.claimable(g1, "laptop", t=self.clock[0], fleet=True))
        self.acct_state.write_text(json.dumps({"acct-here": "ok", "acct-gone": "missing", "acct-unread": "unread"}))
        self.rd._clear_claim_caches(self.q)
        # tomb_state preserves active force when the peer finish settles with matching account.
        wt_act = self.t / "wt-rec-force-act"
        git("-C", str(self.repo), "worktree", "add", "-q", "-b", br1, str(wt_act), tip1)
        self.wts.append(wt_act)
        self.q.tomb_state(dict(g1, outcome="stopped", ran_on="laptop"), "2026-12-22T00:10:00Z ended", "laptop")
        gd1 = Path(git("-C", str(wt_act), "rev-parse", "--absolute-git-dir"))
        st1 = json.loads((gd1 / "claude/autofinish.json").read_text())
        self.assertEqual((st1.get("forced"), st1.get("account"), st1.get("forced_off")), ("acct-here", "acct-here", None))
        git("-C", str(self.repo), "worktree", "remove", "--force", str(wt_act))
        self.wts.remove(wt_act)
        git("-C", str(self.repo), "branch", "-D", br1)

        # 2. Suspended vouched forced login (both unavailable AND unread) -> finish.forced_off, no account, force_attended preserved,
        # and stale build-time `inelig_*` / `inelig_why_*` keys are cleared so peers do not mark destination ineligible.
        for lbl, topic in (("acct-gone", "force-sus-off"), ("acct-unread", "force-sus-unr")):
            br, tip = self.mk_branch(topic)
            k = "repo--" + topic
            e = self.built_entry(topic, br, tip, args=["--account", lbl, "--force"], account=lbl, force_attended=True,
                                 inelig_laptop=T0 - 50, inelig_why_laptop="login %s is unavailable here" % lbl)
            self.put_entries({k: e})
            self.run_pass(hand=True)
            g = self.get_entry(k)
            self.assertEqual((g["state"], g["finish"].get("forced_off"), g["finish"].get("login"), g.get("account"), g.get("force_attended")),
                             ("queued", lbl, None, None, True), lbl)
            self.assertEqual([fk for fk in g if fk.startswith("inelig_")], [], lbl)
            self.assertNotIn("unavailable", self.q.taker_word(g, "laptop", {"at": self.clock[0] - 60}, self.clock[0]) or "")
            self.assertIsNone(self.q.claimable(g, "laptop", t=self.clock[0], fleet=True))
            self.assertTrue(self.q.force_vouched(g, lbl))
            # Verify tomb_state records forced_off on a real worktree git dir.
            wt = self.t / ("wt-rec-" + topic)
            git("-C", str(self.repo), "worktree", "add", "-q", "-b", br, str(wt), tip)
            self.wts.append(wt)
            self.q.tomb_state(dict(g, outcome="stopped", ran_on="laptop"), "2026-12-22T00:10:00Z ended", "laptop")
            gd = Path(git("-C", str(wt), "rev-parse", "--absolute-git-dir"))
            rec_st = json.loads((gd / "claude/autofinish.json").read_text())
            self.assertEqual((rec_st.get("forced"), rec_st.get("forced_off")), (None, lbl))
            git("-C", str(self.repo), "worktree", "remove", "--force", str(wt))
            self.wts.remove(wt)
            git("-C", str(self.repo), "branch", "-D", br)

        # 3. Resumed login: suspended finish in store resumes back to active finish.login via resume_force when login is available.
        br_r, tip_r = self.mk_branch("force-res")
        kr = "repo--force-res"
        self.acct_state.write_text(json.dumps({"acct-here": "missing"}))
        self.rd._clear_claim_caches(self.q)
        self.put_entries({kr: self.built_entry("force-res", br_r, tip_r, args=["--account", "acct-here", "--force"],
                                               account="acct-here", force_attended=True)})
        self.run_pass(hand=True)
        g_sus = self.get_entry(kr)
        self.assertEqual((g_sus["finish"].get("forced_off"), g_sus.get("force_attended")), ("acct-here", True))
        # Now host has acct-here again -> unattended relaunch resumes the vouched force!
        self.acct_state.write_text(json.dumps({"acct-here": "ok"}))
        self.rd._clear_claim_caches(self.q)
        fin_relaunch = {"by": "chain", "rule": "C", "from": "laptop", "forced_off": "acct-here", "forced_resume": True}
        verdict = self.q.resume_force(fin_relaunch, self.store, kr, br_r, str(self.repo), unattended=True)
        self.assertEqual((verdict, fin_relaunch.get("login"), fin_relaunch.get("forced_off")), ("resumed", "acct-here", None))

        # 4. Unvouched forced login: force_attended missing or False -> force dropped completely!
        for att in (None, False):
            topic = "force-unv-%s" % att
            br_u, tip_u = self.mk_branch(topic)
            ku = "repo--" + topic
            extra = {} if att is None else {"force_attended": att}
            self.put_entries({ku: self.built_entry(topic, br_u, tip_u, args=["--account", "acct-here", "--force"],
                                                   account="acct-here", **extra)})
            self.run_pass(hand=True)
            gu = self.get_entry(ku)
            self.assertEqual((gu["state"], gu["finish"].get("login"), gu["finish"].get("forced_off"),
                              gu.get("account"), gu.get("force_attended")),
                             ("queued", None, None, None, None), att)

        # 5. Rejection of withdrawal during CAS & before commit.
        br_w, tip_w = self.mk_branch("force-cas")
        kw = "repo--force-cas"
        ew = self.built_entry("force-cas", br_w, tip_w, args=["--account", "acct-here", "--force"],
                              account="acct-here", force_attended=True)
        self.put_entries({kw: ew})
        # Subcase A: force_attended withdrawn on store entry during CAS (commit hook mutates store right before s.do).
        real_commit = self.rd.commit
        def withdraw_on_cas(q_, s_, op_, dry=False):
            if not dry and op_.get("act") == "land":
                cur_e = self.get_entry(kw)
                cur_e.pop("force_attended", None)
                self.put_entries({kw: cur_e})
            return real_commit(q_, s_, op_, dry=dry)
        with patch.object(self.rd, "commit", withdraw_on_cas):
            got_w = self.run_pass(hand=True)
        self.assertEqual(got_w["moves"][0]["result"], "moved")
        self.assertEqual(self.get_entry(kw)["state"], "parked")
        self.assertIsNone(self.get_entry(kw).get("force_attended"))

        # Subcase B: login becomes unavailable between propose and act's final recheck -> held, nothing committed.
        self.put_entries({kw: ew})
        calls = [0]
        real_recheck = self.lt.recheck
        def drop_login_before_recheck(*a, **kw_r):
            calls[0] += 1
            self.acct_state.write_text(json.dumps({"acct-here": "missing"}))
            return real_recheck(*a, **kw_r)
        with patch.object(self.lt, "recheck", drop_login_before_recheck):
            got_b = self.run_pass(hand=True)
        self.assertEqual(calls[0], 1)
        self.assertIn("held:", got_b["moves"][0]["result"])
        self.assertEqual(self.get_entry(kw)["state"], "parked")
        self.acct_state.write_text(json.dumps({"acct-here": "ok"}))

        # Subcase C: direct reducer checks reject unvouched force or dropped vouched force.
        unv_e = copy.deepcopy(ew)
        unv_e.pop("force_attended", None)
        fin_forged = {"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop",
                      "origin_has_tip": True, "login": "acct-here"}
        op_unv = self.rd.operation(self.ns(), self.store, kw, unv_e, "land", tip=tip_w, finish=fin_forged,
                                   finish_meta={"prefer": "", "unattended": True, "account": "acct-here"}, at=self.clock[0])
        self.assertEqual(self.rd.apply(self.ns(), copy.deepcopy(unv_e), op_unv), (False, "refused: unvouched forced login"))
        fin_dropped = {"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop", "origin_has_tip": True}
        op_drop = self.rd.operation(self.ns(), self.store, kw, ew, "land", tip=tip_w, finish=fin_dropped,
                                    finish_meta={"prefer": "", "unattended": True}, at=self.clock[0])
        self.assertEqual(self.rd.apply(self.ns(), copy.deepcopy(ew), op_drop), (False, "refused: vouched forced login mismatch"))

    def test_destination_refusals_finish_bad_hard_pin_dirty_copy_mode_landings_and_host(self):
        br, tip = self.mk_branch("dest")
        key = "repo--dest"

        # Missing destination clone -> refused.
        self.put_entries({key: self.built_entry("dest", br, tip, repo=str(self.t / "no-such-repo"))})
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(key)["state"], "parked")

        # Destination landings OFF.
        os.environ["AUTOFINISH_STATE_DIR"] = str(self.t / "af-shut")
        self.put_entries({key: self.built_entry("dest", br, tip)})
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(key)["state"], "parked")
        os.environ["AUTOFINISH_STATE_DIR"] = str(self.t / "af-open")

        # Destination non-default local mode (`ask`, `yolo`, `dnd`, torn), non-default scope mode, and non-default entry mode
        # are refused; absent destination `branch-modes.json` (no local task on peer) is accepted when source approval is default.
        for mode in ("ask", "yolo", "dnd"):
            self.set_mode(br, mode)
            self.run_pass(hand=True)
            self.assertEqual(self.get_entry(key)["state"], "parked", mode)
        (self.t / "plans/branch-modes.json").write_text("{")
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(key)["state"], "parked")
        (self.t / "plans/branch-modes.json").unlink()
        reg_file = self.t / "config/wharf/repos.json"
        saved_reg = reg_file.read_text()
        try:
            for smode in ("ask", "yolo"):
                reg_file.write_text(json.dumps({
                    "repos": {"repo": {"path": str(self.repo), "hosts": ["laptop", "buildbox"]}},
                    "scopes": {"open-sc": {"repos": ["repo"], "mode": smode}},
                }))
                self.run_pass(hand=True)
                self.assertEqual(self.get_entry(key)["state"], "parked", smode)
        finally:
            reg_file.write_text(saved_reg)
        for bad_entry in (
            {"mode": "ask"},
            {"env": {"DISPATCH_MODE": "yolo"}},
            {"args": ["--mode", "dnd"]},
            {"mode": "", "args": ["--yolo"]},
            {"mode": "default", "args": ["--mode", "default", "--yolo"]},
            {"mode": "", "args": ["--mode"]},
            {"mode": "", "args": ["--mode", ""]},
            {"mode": "", "args": ["--mode=ask"]},
            {"mode": "", "args": ["--yolo=1"]},
            {"mode": "", "args": ["--account", "--mode", "ask"]},
            {"mode": "", "args": ["--account", "--yolo"]},
            {"mode": "", "args": ["--effort", "--mode", "ask"]},
            {"mode": "", "args": ["--effort", "--yolo"]},
            {"mode": "", "args": "--mode ask"},
            {"mode": "", "args": ["--mode", 1]},
            {"mode": "", "env": "DISPATCH_MODE=ask"},
        ):
            eb = self.built_entry("dest", br, tip, **bad_entry)
            self.assertTrue(self.lt._entry_mode_refusal(self.ns(), eb), bad_entry)
            self.put_entries({key: eb})
            self.run_pass(hand=True)
            self.assertEqual(self.get_entry(key)["state"], "parked", bad_entry)
            ok_fin_m = {"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop", "origin_has_tip": True}
            op_m = self.rd.operation(self.ns(), self.store, key, eb, "land", tip=tip, finish=ok_fin_m,
                                     finish_meta={"prefer": "", "unattended": True, "waiter": ""}, at=self.clock[0])
            ok_m, why_m = self.rd.apply(self.ns(), copy.deepcopy(eb), op_m)
            self.assertFalse(ok_m, (bad_entry, why_m))
        # Shifted --account --yolo even when `account` key is absent from the entry is refused; non-string env keys fail closed.
        eb_no_acct = self.built_entry("dest", br, tip, mode="", args=["--account", "--yolo"])
        eb_no_acct.pop("account", None)
        self.assertTrue(self.lt._entry_mode_refusal(self.ns(), eb_no_acct))
        eb_bad_envk = self.built_entry("dest", br, tip, mode="", env={1: "ask"})
        self.assertTrue(self.lt._entry_mode_refusal(self.ns(), eb_bad_envk))
        op_envk = self.rd.operation(self.ns(), self.store, key, eb_bad_envk, "land", tip=tip,
                                    finish={"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop", "origin_has_tip": True},
                                    finish_meta={"prefer": "", "unattended": True, "waiter": ""}, at=self.clock[0])
        self.assertFalse(self.rd.apply(self.ns(), copy.deepcopy(eb_bad_envk), op_envk)[0])
        # Direct redrive.apply rejects combined non-default mode/env/args even if caller bypassed propose().
        eb_all = self.built_entry("dest", br, tip, mode="ask", env={"DISPATCH_MODE": "ask"}, args=["--mode", "ask"])
        op_all = self.rd.operation(self.ns(), self.store, key, eb_all, "land", tip=tip,
                                   finish={"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop", "origin_has_tip": True},
                                   finish_meta={"prefer": "", "unattended": True, "waiter": ""}, at=self.clock[0])
        self.assertFalse(self.rd.apply(self.ns(), copy.deepcopy(eb_all), op_all)[0])
        # Plain default args (including a --note whose value is '--yolo') remain allowed.
        self.assertEqual(self.lt._entry_mode_refusal(self.ns(), self.built_entry("dest", br, tip, args=["--mode", "default", "--note", "--yolo"])), "")
        # With no destination branch-modes.json at all, helmlib.branch_mode returns None and transfer succeeds.
        self.put_entries({key: self.built_entry("dest", br, tip)})
        self.assertIsNone(self.q.helm_lib().branch_mode(br, str(self.repo))[0])
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(key)["state"], "queued")

        # Hard pin (typed or bare) to another host is refused and preserved; untyped held pin on source is allowed.
        for pin_fields in ({"host": "buildbox", "pin_kind": "typed", "pin_why": "live system"},
                           {"host": "buildbox"}):
            self.put_entries({key: self.built_entry("dest", br, tip, **pin_fields)})
            self.run_pass(hand=True)
            got = self.get_entry(key)
            self.assertEqual((got["state"], got["host"]), ("parked", "buildbox"), pin_fields)
        # Untyped non-diverged held pin on source clears through ledger_to_finish when approval says held_work=False.
        self.put_entries({key: self.built_entry("dest", br, tip, host="buildbox", pinned_why="worktree here before build")})
        self.run_pass(hand=True)
        self.assertEqual((self.get_entry(key)["state"], self.get_entry(key).get("host")), ("queued", None))

        # Dirty copy on destination worktree (uncommitted edit -> held_here) is refused.
        self.put_entries({key: self.built_entry("dest", br, tip)})
        wt = self.t / "wt-dirty"
        git("-C", str(self.repo), "worktree", "add", "-q", "-b", br, str(wt), tip)
        self.wts.append(wt)
        (wt / "f").write_text("uncommitted dirty edit on destination\n")
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(key)["state"], "parked")
        # Clean destination worktree (no dirty edit, matching origin) allows transfer!
        (wt / "f").write_text("work dest\n")
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(key)["state"], "queued")

        # Disallowed destination host (-finish-queue) refused via claimable.
        self.put_entries({key: self.built_entry("dest", br, tip)})
        (self.t / "config/wharf-runs/features").write_text("laptop:-finish-queue\nbuildbox:finish-queue\n")
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(key)["state"], "parked")
        (self.t / "config/wharf-runs/features").write_text("laptop:finish-queue\nbuildbox:finish-queue\n")

        # Origin moved off approved tip -> refused.
        self.put_entries({key: self.built_entry("dest", br, tip)})
        (wt / "f").write_text("newer commit\n")
        git("-C", str(wt), "add", "f")
        git("-C", str(wt), "commit", "-qm", "move")
        git("-C", str(wt), "push", "-q", "origin", br)
        self.run_pass(hand=True)
        self.assertEqual(self.get_entry(key)["state"], "parked")

        # finish_bad / invalid rights and unauthorized finish/meta keys rejected directly by reducer.
        e0 = self.built_entry("dest", br, tip)
        ok_fin = {"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop", "origin_has_tip": True}
        for bad_fin in (
            {"by": "handed", "rule": "C", "merge": True, "hold": False, "from": "laptop", "origin_has_tip": True},
            {"by": "typed", "rule": "C", "merge": False, "hold": False, "from": "laptop", "origin_has_tip": True},
            {"by": "handed", "rule": "A", "merge": False, "hold": False, "from": "laptop", "origin_has_tip": True},
            {"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop", "origin_has_tip": True, "bogus": 1},
            {"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop", "origin_has_tip": True, "launched_by": "not-valid"},
            dict(ok_fin, owed=["docs/a.md S1"]),
            dict(ok_fin, fix_round="a" * 40),
        ):
            op = self.rd.operation(self.ns(), self.store, key, e0, "land", tip=tip, finish=bad_fin,
                                   finish_meta={"prefer": "", "unattended": True, "waiter": ""})
            ok, why = self.rd.apply(self.ns(), copy.deepcopy(e0), op)
            self.assertFalse(ok, (bad_fin, why))
        for bad_meta in (
            {"prefer": "", "unattended": True, "waiter": "", "priority": "urgent"},
            {"prefer": "", "unattended": True, "waiter": "", "build_record": {"arm": "codex"}},
            {"prefer": "buildbox", "unattended": True, "waiter": ""},
            {"prefer": "", "unattended": True, "waiter": "sess-1"},
            {"prefer": "", "unattended": True, "waiter": "", "host": "laptop"},
        ):
            op = self.rd.operation(self.ns(), self.store, key, e0, "land", tip=tip, finish=ok_fin, finish_meta=bad_meta)
            ok, why = self.rd.apply(self.ns(), copy.deepcopy(e0), op)
            self.assertFalse(ok, (bad_meta, why))

        # The arm's owed re-draw and a job parked in another store stay where they are.
        for extra, word in (({"redraw_owed": "x"}, "re-draw is owed"), ({"migrate_parked": "y"}, "parked in y")):
            em = self.built_entry("dest", br, tip, **extra)
            with patch.object(self.q, "now", lambda: self.clock[0]):
                why = self.lt._check_destination_eligible(self.ns(), self.store, em, "laptop", self.clock[0], tip,
                                                          em["land_put"]["reply_approval"], {key: em}, True)[0]
            self.assertIn(word, why)

        # Unread store blame / open destination finish breaker rejected directly in reducer.
        op_ok = self.rd.operation(self.ns(), self.store, key, e0, "land", tip=tip, finish=ok_fin,
                                  finish_meta={"prefer": "", "unattended": True, "waiter": ""}, at=self.clock[0])
        prev_rb = self.q._ROUND_BLAME[0]
        try:
            self.q._ROUND_BLAME[0] = {"unread": True, "state": {}}
            ok_u, why_u = self.rd.apply(self.ns(), copy.deepcopy(e0), op_ok)
            self.assertFalse(ok_u)
            self.assertIn("health did not read", why_u)
        finally:
            self.q._ROUND_BLAME[0] = prev_rb

        # Confidential scope words in recheck's "held:" refusal are redacted before output.
        br_sc, tip_sc = self.mk_branch("scope-redact")
        k_sc = "repo--scope-redact"
        self.put_entries({k_sc: self.built_entry("scope-redact", br_sc, tip_sc)})
        reg_file = self.t / "config/wharf/repos.json"
        saved_reg = reg_file.read_text()
        try:
            reg_file.write_text(json.dumps({
                "repos": {"repo": {"path": str(self.repo), "hosts": ["laptop", "buildbox"]}},
                "scopes": {"qz-sealed": {"confidential": True, "repos": ["other"]}},
            }))
            with patch.object(self.lt, "recheck", lambda *a, **kw: "destination holds qz-sealed secret"):
                got_sc = self.run_pass(hand=True)
            self.assertNotIn("qz-sealed", got_sc["moves"][0]["result"])
            self.assertIn("held:", got_sc["moves"][0]["result"])
        finally:
            reg_file.write_text(saved_reg)

    def test_the_docs_priority_raises_the_landing_and_never_lowers_it(self):
        br, tip = self.mk_branch("doc-rank")
        key = "repo--doc-rank"
        # As the source's own put reads it (`land_meta`): the better of the doc's word and the build's rank.
        for doc_word, had, want in (("high", "normal", "high"), ("low", "normal", "normal"), ("high", "force", "force"), (None, "normal", "normal")):
            self.put_entries({key: self.built_entry("doc-rank", br, tip, priority=had, rank=self.q.RANKS[had])})
            with patch.object(self.q, "doc_priority", lambda repo, branch, w=doc_word: w):
                self.run_pass(hand=True)
            got = self.get_entry(key)
            self.assertEqual((got["state"], got["priority"], got["rank"]), ("queued", want, self.q.RANKS[want]), (doc_word, had))
        # The reducer takes no rank but a better one.
        e = self.built_entry("doc-rank", br, tip)
        fin = {"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop", "origin_has_tip": True}
        for word, ok in (("high", True), ("normal", False), ("low", False), (1, False)):
            op = self.rd.operation(self.ns(), self.store, key, e, "land", tip=tip, finish=fin, at=self.clock[0],
                                   finish_meta={"prefer": "", "unattended": True, "waiter": "", "priority": word})
            self.assertEqual(self.rd.apply(self.ns(), copy.deepcopy(e), op)[0], ok, word)

    def test_non_transferable_fixable_vendor_clean_launch_declined_started_and_held(self):
        br, tip = self.mk_branch("nontrans")
        key = "repo--nontrans"
        cases = {
            "fixable": lambda e: e["park"].update(fixable=True),
            "vendor-clean": lambda e: e.update(history=[{"n": 1, "host": "buildbox", "session": "s", "outcome": "ended", "code": "vendor clean", "at": T0}]),
            "vendor-built": lambda e: e.update(history=[{"n": 1, "host": "buildbox", "session": "s", "outcome": "built", "kind": "build:codex", "at": T0}]),
            "launch-declined": lambda e: (e["park"].update(code="launch-declined"), e["land_put"]["reply_approval"].update(park_code="launch-declined")),
            "land-ended": lambda e: e.update(history=[{"n": 1, "host": "buildbox", "session": "s", "outcome": "ended", "kind": "build:claude", "at": T0}]),
            "started-put": lambda e: e["land_put"].update(n=1, t=self.clock[0] - 10, by="buildbox"),
            "live-run": lambda e: e.update(running_on="buildbox"),
            "diverged-pin": lambda e: e.update(host="buildbox", pinned_why="diverged work: local vs origin"),
            "competing-replace": lambda e: e.update(replace={"id": "other"}),
        }
        for name, mutate in cases.items():
            with self.subTest(case=name):
                e = self.built_entry("nontrans", br, tip)
                mutate(e)
                self.put_entries({key: e})
                self.run_pass(hand=True)
                self.assertEqual(self.get_entry(key)["state"], "parked", name)

    def test_peer_vs_local_put_race_one_winner(self):
        # Race A: source writes its local land_put mark first -> peer CAS returns moved, source wins.
        br1, tip1 = self.mk_branch("race-local")
        k1 = "repo--race-local"
        e1 = self.built_entry("race-local", br1, tip1)
        self.put_entries({k1: e1})
        real_commit = self.rd.commit
        def source_wins_first(q_, s_, op_, dry=False):
            if not dry and op_.get("act") == "land":
                cond = {"id": e1["id"], "state": "parked", "park": e1["park"], "land_put": e1["land_put"]}
                mark = {"at": T0, "n": 1, "t": self.clock[0], "by": "buildbox"}
                res = self.store.do([{"op": "set", "key": k1, "fields": {"land_put": mark}, "cond": cond}],
                                    "source local put mark", defer=False)
                self.assertEqual(res, ["set"])
            return real_commit(q_, s_, op_, dry=dry)
        with patch.object(self.rd, "commit", source_wins_first):
            got1 = self.run_pass(hand=True)
        self.assertEqual(got1["moves"][0]["result"], "moved")
        after1 = self.get_entry(k1)
        self.assertEqual((after1["state"], after1["land_put"]["n"], after1["land_put"]["by"]), ("parked", 1, "buildbox"))

        # Race B: peer transfer wins first -> source's real land_put_step sees state != parked and does nothing!
        br2, tip2 = self.mk_branch("race-peer")
        k2 = "repo--race-peer"
        e2 = self.built_entry("race-peer", br2, tip2)
        self.put_entries({k2: e2})
        got2 = self.run_pass(hand=True)
        self.assertEqual(got2["moves"][0]["result"], "queued")
        with patch.dict(os.environ, {"DISPATCH_HOST": "buildbox", "AUTOFINISH_STATE_DIR": str(self.t / "af-open")}):
            res_local = self.q.land_put_step(self.store, k2, e2, "buildbox", self.clock[0])
        self.assertIsNone(res_local)
        self.assertFalse(self.lander_args.exists(), "source lander never ran after peer won CAS")
        after2 = self.get_entry(k2)
        self.assertEqual((after2["state"], after2["kind"], after2["actor"], after2["from"]),
                         ("queued", "finish", "sweep", "laptop"))

        # Race C: two peers race with the same snapshot -> only the first wins, the second returns moved.
        br3, tip3 = self.mk_branch("race-peers")
        k3 = "repo--race-peers"
        e3 = self.built_entry("race-peers", br3, tip3)
        self.put_entries({k3: e3})
        with patch.object(self.q, "now", lambda: self.clock[0]):
            op1, _, _, _ = self.rd.propose(self.ns(), self.store, k3, e3, [(self.store, {k3: e3})],
                                           self.rd.time.monotonic() + 30)
            op2 = copy.deepcopy(op1)
            op2["rid"] = "b" * 32
            r1 = self.rd.commit(self.ns(), self.store, op1)
            r2 = self.rd.commit(self.ns(), self.store, op2)
        self.assertEqual((r1, r2), ("queued", "moved"))

    def test_a_held_tug_stops_the_transfer_and_the_revoke_keeps_its_conditions(self):
        br, tip = self.mk_branch("tug-held")
        key = "repo--tug-held"
        claim = {"by": "tug-pass", "until": self.clock[0] + 300}
        e = dict(self.built_entry("tug-held", br, tip), tug=claim)
        self.put_entries({key: e})
        # A transfer is a landing put: one mover per PR, so a live tug claim holds it as it holds the lander's own put.
        # The pass asks it before any network read, so no listing proposes the move.
        with patch.object(self.lt, "_source_fresh", side_effect=AssertionError("probed a tug-held park")):
            got = self.run_pass(hand=True)
            with patch.object(self.q, "now", lambda: self.clock[0]):
                row = next(r for r in self.rd.survey(self.ns(), self.clock[0])["parks"] if r["key"] == key)
        self.assertEqual((got["moves"], row["proposal"]), ([], ""))
        self.assertIn("held by the tug", row["stays"])
        self.assertEqual(self.get_entry(key), e, "no try spent, nothing written")
        # A claim, or a torn tug record, that came after the proof meets the commit's fence: busy, nothing written.
        fin = {"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop", "origin_has_tip": True}
        op = self.rd.operation(self.ns(), self.store, key, e, "land", tip=tip, finish=fin, at=self.clock[0],
                               finish_meta={"prefer": "", "unattended": True, "waiter": ""})
        with patch.object(self.q, "now", lambda: self.clock[0]):
            self.assertEqual(self.rd.commit(self.ns(), self.store, op), "busy: held by the tug")
            with patch.object(self.q, "tug_doc", side_effect=self.q.Torn("torn")):
                self.assertEqual(self.rd.commit(self.ns(), self.store, op), "busy: the tug's record does not read")
                self.assertEqual(self.lt._tug_refusal(self.ns(), self.store, e, self.clock[0]), "the tug's record does not read")
        self.assertEqual(self.get_entry(key), e)
        # The claim lapsed: the same park transfers.
        self.put_entries({key: dict(e, tug=dict(claim, until=self.clock[0] - 1))})
        self.assertEqual(self.run_pass(hand=True)["moves"][0]["result"], "queued")

        # The source's revoke, with and without the park's reshape, is conditioned on the tug as land_record_op is.
        with patch.object(self.q, "now", lambda: self.clock[0]):
            for shape in (None, {"op": "set", "key": key, "fields": {"park": dict(e["park"], cls="built")}, "cond": {}}):
                op = self.q.land_revoke_op(key, e, "buildbox", "", (), shape)
                self.assertEqual((op["cond"]["tug"], op["cond"]["tug_receipt"]), (claim, None))
                self.assertEqual("park" in op["fields"], shape is not None)
                self.put_entries({key: dict(e, tug=dict(claim, by="another-pass"))})
                self.assertNotEqual(self.store.do([op], "revoke against a moved tug", defer=False), ["set"])
                self.put_entries({key: e})
                self.assertEqual(self.store.do([op], "revoke", defer=False), ["set"])
                self.assertNotIn("reply_approval", self.get_entry(key)["land_put"])

    def test_scope_mode_tilde_and_symlinked_projects_refused(self):
        reg_file = self.t / "config/wharf/repos.json"
        saved_reg = reg_file.read_text()
        projects = self.q.common.PROJECTS
        projects.mkdir(parents=True, exist_ok=True)
        home_repo = self.t / "user/custom-repo"
        real_proj = projects / "real-proj"
        link_proj = projects / "link-proj"
        ext_repo = self.t / "ext-target-repo"
        link_ext = projects / "link-ext"
        created = []
        try:
            for clone_dir, topic in ((home_repo, "tilde-ask"), (real_proj, "sym-in"), (ext_repo, "sym-ext")):
                git("clone", "-q", str(self.orig), str(clone_dir))
                created.append(clone_dir)
            os.symlink(str(real_proj), str(link_proj))
            created.append(link_proj)
            os.symlink(str(ext_repo), str(link_ext))
            created.append(link_ext)

            # (a) repos.json registers a tilde path under scope `sc-ask` with `mode: "ask"`.
            br1, tip1 = self.mk_branch("tilde-ask")
            k1 = "custom-repo--tilde-ask"
            e1 = self.built_entry("tilde-ask", br1, tip1, repo=str(home_repo.resolve()))
            reg_file.write_text(json.dumps({
                "repos": {"custom": {"path": "~" + "/custom-repo", "hosts": ["laptop", "buildbox"]}},
                "scopes": {"sc-ask": {"repos": ["custom"], "mode": "ask"}},
            }))
            self.assertIn("not default", self.lt._dest_scope_mode_refusal(self.ns(), e1, home_repo.resolve()))
            self.put_entries({k1: e1})
            self.run_pass(hand=True)
            self.assertEqual(self.get_entry(k1)["state"], "parked")

            # (b) Intra-PROJECTS symlink: PROJECTS/link-proj -> PROJECTS/real-proj; scope lists `"real-proj"` (no path field).
            br2, tip2 = self.mk_branch("sym-in")
            k2 = "link-proj--sym-in"
            e2 = self.built_entry("sym-in", br2, tip2, repo=str(link_proj))
            reg_file.write_text(json.dumps({
                "repos": {"real-proj": {"hosts": ["laptop", "buildbox"]}},
                "scopes": {"careful": {"repos": ["real-proj"], "mode": "ask"}},
            }))
            self.assertIn("not default", self.lt._dest_scope_mode_refusal(self.ns(), e2, link_proj))
            self.put_entries({k2: e2})
            self.run_pass(hand=True)
            self.assertEqual(self.get_entry(k2)["state"], "parked")

            # (c) External symlink under PROJECTS: PROJECTS/link-ext -> <ext>/ext-target-repo; scope lists resolved external path.
            br3, tip3 = self.mk_branch("sym-ext")
            k3 = "link-ext--sym-ext"
            e3 = self.built_entry("sym-ext", br3, tip3, repo=str(link_ext))
            reg_file.write_text(json.dumps({
                "repos": {},
                "scopes": {"careful": {"repos": [str(ext_repo.resolve())], "mode": "ask"}},
            }))
            self.assertIn("not default", self.lt._dest_scope_mode_refusal(self.ns(), e3, link_ext))
            self.put_entries({k3: e3})
            self.run_pass(hand=True)
            self.assertEqual(self.get_entry(k3)["state"], "parked")

            # (c2) Reverse symlink: repos.json lists `link-ext` (no path field -> PROJECTS/link-ext -> ext_repo)
            # under scope `careful` with `mode: "ask"`, while entry names the resolved external path directly.
            e3_rev = self.built_entry("sym-ext", br3, tip3, repo=str(ext_repo.resolve()))
            reg_file.write_text(json.dumps({
                "repos": {"link-ext": {"hosts": ["laptop", "buildbox"]}},
                "scopes": {"careful": {"repos": ["link-ext"], "mode": "ask"}},
            }))
            self.assertIn("not default", self.lt._dest_scope_mode_refusal(self.ns(), e3_rev, ext_repo.resolve()))

            # (d) Local plan.json naming the branch on a tilde path with no mode on plan/task falls back to
            # `("default", "the default")` in helmlib; _check_destination_local still enforces scope `mode: "ask"`.
            reg_file.write_text(json.dumps({
                "repos": {"custom": {"path": "~" + "/custom-repo", "hosts": ["laptop", "buildbox"]}},
                "scopes": {"sc-ask": {"repos": ["custom"], "mode": "ask"}},
            }))
            plan_dir = self.t / "plans/p-tilde"
            plan_dir.mkdir(parents=True, exist_ok=True)
            (plan_dir / "plan.json").write_text(json.dumps({
                "id": "p-tilde", "repo": str(home_repo.resolve()),
                "tasks": {"t1": {"branch": br1, "repo": str(home_repo.resolve())}},
            }))
            self.put_entries({k1: e1})
            self.run_pass(hand=True)
            self.assertEqual(self.get_entry(k1)["state"], "parked")
            shutil.rmtree(plan_dir)

            # (e) Local runs_dir/*.json with mode_unread=True on PROJECTS/link-proj -> PROJECTS/real-proj
            # falls back to `("default", "the default")`; _check_destination_local still enforces scope `mode: "ask"`.
            reg_file.write_text(json.dumps({
                "repos": {"real-proj": {"hosts": ["laptop", "buildbox"]}},
                "scopes": {"careful": {"repos": ["real-proj"], "mode": "ask"}},
            }))
            rdir = self.q.helm_lib().runs_dir()
            rdir.mkdir(parents=True, exist_ok=True)
            rec_file = rdir / "run-sym-in.json"
            rec_file.write_text(json.dumps({
                "branch": br2, "repo": str(link_proj), "mode_unread": True, "started": self.clock[0] - 50,
            }))
            self.put_entries({k2: e2})
            self.run_pass(hand=True)
            self.assertEqual(self.get_entry(k2)["state"], "parked")
            rec_file.unlink(missing_ok=True)

            # (f) branch-modes.json stores `real-proj|<branch>: ask` while entry names `PROJECTS/link-proj`
            # (with no scope mode): _check_destination_local checks both spelling and realpath and refuses.
            reg_file.write_text(json.dumps({
                "repos": {"real-proj": {"hosts": ["laptop", "buildbox"]}},
                "scopes": {},
            }))
            bm_file = self.t / "plans/branch-modes.json"
            bm_key = self.q.helm_lib().branch_key(br2, str(real_proj.resolve()))
            bm_file.write_text(json.dumps({bm_key: {"mode": "ask", "ts": 1}}))
            self.put_entries({k2: e2})
            self.run_pass(hand=True)
            self.assertEqual(self.get_entry(k2)["state"], "parked")
            bm_file.unlink(missing_ok=True)

            # (g) Malformed open scopes or repo paths in repos.json fail closed in _dest_scope_mode_refusal.
            for bad_reg in (
                {"scopes": {"open-ask": {"repos": str(self.repo), "mode": "ask"}}},
                {"scopes": {"open-ask": {"repos": [1], "mode": "ask"}}},
                {"scopes": {"bad": "ask"}},
                {"repos": ["not-a-dict"], "scopes": {}},
                {"repos": {"custom": "not-a-dict"}, "scopes": {}},
                {"repos": {"custom": {"path": [str(self.repo)]}}, "scopes": {"sc-ask": {"repos": ["custom"], "mode": "ask"}}},
                {"repos": {"custom": {"path": str(self.repo) + "\x00"}}, "scopes": {"sc-ask": {"repos": ["custom"], "mode": "ask"}}},
                {"repos": {"custom": {"path": "../repo"}}, "scopes": {"sc-ask": {"repos": ["custom"], "mode": "ask"}}},
            ):
                reg_file.write_text(json.dumps(bad_reg))
                self.assertEqual(self.lt._dest_scope_mode_refusal(self.ns(), e1, self.repo), self.q.UNREAD_WHY, bad_reg)
            # A registry path on a mount that does not answer: the child is left behind and the mode is unread, never a hang.
            reg_file.write_text(json.dumps({"repos": {"far": {"path": str(self.t / "far")}}, "scopes": {}}))
            stuck = self.t / "stuck-python"
            stuck.write_text("#!/bin/sh\nexec sleep 30\n")
            stuck.chmod(0o755)
            began = self.rd.time.monotonic()
            with patch.object(self.lt.sys, "executable", str(stuck)), patch.object(self.lt, "PATHS_S", 0.2):
                self.assertEqual(self.lt._dest_scope_mode_refusal(self.ns(), e1, self.repo), self.q.UNREAD_WHY)
            self.assertLess(self.rd.time.monotonic() - began, 10)
            self.assertEqual(self.lt._dest_scope_mode_refusal(self.ns(), e1, self.repo), "")
            # Python 3.9 fnmatch raises re.error on reversed character ranges; fail closed on re.error too.
            reg_file.write_text(json.dumps({"repos": {}, "scopes": {"bad-glob": {"repos": ["[b-a]"], "mode": "ask"}}}))
            with patch.object(self.q.common, "scope_of_repo", side_effect=self.lt.re.error("bad range")):
                self.assertEqual(self.lt._dest_scope_mode_refusal(self.ns(), e1, self.repo), self.q.UNREAD_WHY)
        finally:
            reg_file.write_text(saved_reg)
            for p in reversed(created):
                if p.is_symlink() or p.is_file():
                    p.unlink(missing_ok=True)
                elif p.is_dir():
                    shutil.rmtree(p, ignore_errors=True)

    def test_fenced_or_ineligible_destination_skips_worktree_hosts_and_origin_probes(self):
        br, tip = self.mk_branch("no-probe")
        key = "repo--no-probe"
        # Attach a logged-out vouched forced login so any premature `_derive_force` invokes `account` (including `--probe`).
        self.acct_state.write_text(json.dumps({"acct-here": "logged_out", "acct-gone": "missing", "acct-unread": "unread"}))
        self.put_entries({key: self.built_entry(
            "no-probe", br, tip, args=["--account", "acct-here", "--force"],
            account="acct-here", force_attended=True,
        )}, with_meta=True)
        reg_file = self.t / "config/wharf/repos.json"
        saved_reg = reg_file.read_text()

        def read_acct_calls():
            if not self.acct_calls.exists():
                return []
            return [json.loads(ln) for ln in self.acct_calls.read_text().splitlines() if ln.strip()]

        def check_zero_probes(label):
            probes = []
            real_git_in = self.q.git_in

            def spy_held(*a, **kw):
                probes.append("held_here")
                return None

            def spy_hosts_fetch(self_, *a, **kw):
                probes.append("Hosts.fetch")
                return ""

            def spy_source_fresh(*a, **kw):
                probes.append("_source_fresh")
                return ""

            def spy_origin(q_, e_, until_):
                probes.append("origin_branch")
                return self.repo, tip

            def spy_git_in(repo_, *args, **kw):
                probes.append("git_in:" + " ".join(str(x) for x in args))
                return real_git_in(repo_, *args, **kw)

            self.acct_calls.unlink(missing_ok=True)
            self.rd._clear_claim_caches(self.q)
            e_now = self.get_entry(key)
            with patch.object(self.q, "held_here", spy_held), \
                    patch.object(self.q.Hosts, "fetch", spy_hosts_fetch), \
                    patch.object(self.rd, "origin_branch", spy_origin), \
                    patch.object(self.q, "git_in", spy_git_in), \
                    patch.object(self.q, "now", lambda: self.clock[0]):
                for is_dry in (True, False):
                    op, _, _, _ = self.rd.propose(self.ns(), self.store, key, e_now, [(self.store, {key: e_now})],
                                                  self.rd.time.monotonic() + 30, dry=is_dry)
                    self.assertIsNone(op, (label, is_dry))
            self.assertEqual(probes, [], (label, "propose", probes))
            self.assertEqual(read_acct_calls(), [], (label, "propose-acct", read_acct_calls()))

            self.acct_calls.unlink(missing_ok=True)
            self.rd._clear_claim_caches(self.q)
            with patch.object(self.q, "held_here", spy_held), \
                    patch.object(self.lt, "_source_fresh", spy_source_fresh), \
                    patch.object(self.rd, "origin_branch", spy_origin), \
                    patch.object(self.q, "git_in", spy_git_in):
                with patch.object(self.q, "now", lambda: self.clock[0]):
                    self.rd.survey(self.ns(), self.clock[0])
                self.run_pass(hand=True)
            self.assertEqual(probes, [], (label, "callers", probes))
            self.assertEqual(read_acct_calls(), [], (label, "callers-acct", read_acct_calls()))
            self.assertEqual(self.get_entry(key)["state"], "parked", label)

        # (a) Confidential-scope repo in open Fleet WITH `laptop` in `berths` -> fleet_fence rejects before git/account/hosts probes.
        try:
            reg_file.write_text(json.dumps({
                "repos": {"repo": {"path": str(self.repo), "hosts": ["laptop", "buildbox"]}},
                "scopes": {"qz-sealed": {"confidential": True, "repos": [str(self.repo)], "berths": ["laptop", "buildbox"]}},
            }))
            check_zero_probes("confidential-in-fleet")
        finally:
            reg_file.write_text(saved_reg)

        # (b) Ineligible host (`wharf-runs/only=agy`) -> only_refusal rejects before git/account/hosts probes.
        (self.t / "config/wharf-runs/only").write_text("agy\n")
        try:
            check_zero_probes("only-agy")
        finally:
            (self.t / "config/wharf-runs/only").unlink(missing_ok=True)

        # (c) Valid `finishes`-off lane switch for `laptop`: dry mode skips local/hosts/origin/account probes via cached switch;
        # live mode fetches Hosts once (never twice) and stops at `switch_hold` before origin/intent/account probes.
        hs = self.q.Hosts(str(self.t / "queue.git"))
        base = hs.fetch()
        sw_commit = hs.switch_commit(base, {"laptop": self.q.switch_entry(
            {"finishes"}, {"finishes": {"at": self.clock[0] - 10, "by": "test", "why": "pause"}},
        )}, said="off laptop finishes")
        self.assertEqual(hs.push(sw_commit, base)[0], "ok")
        self.rd._clear_claim_caches(self.q)

        real_hosts_fetch = self.q.Hosts.fetch
        real_git_in = self.q.git_in
        e_now = self.get_entry(key)

        # Dry mode (`propose(dry=True)` and `survey`): zero held_here, zero Hosts.fetch/_source_fresh, zero origin/ls-remote, zero account.
        dry_probes = []
        self.acct_calls.unlink(missing_ok=True)
        with patch.object(self.q, "held_here", lambda *a, **kw: dry_probes.append("held_here") or None), \
                patch.object(self.q.Hosts, "fetch", lambda self_, *a, **kw: dry_probes.append("Hosts.fetch") or real_hosts_fetch(self_, *a, **kw)), \
                patch.object(self.rd, "origin_branch", lambda q_, e_, u_: dry_probes.append("origin_branch") or (self.repo, tip)), \
                patch.object(self.q, "git_in", lambda r_, *a, **kw: dry_probes.append("git_in:" + " ".join(str(x) for x in a)) or real_git_in(r_, *a, **kw)), \
                patch.object(self.q, "now", lambda: self.clock[0]):
            op_d, _, why_d, _ = self.rd.propose(self.ns(), self.store, key, e_now, [(self.store, {key: e_now})],
                                                self.rd.time.monotonic() + 30, dry=True)
        self.assertIsNone(op_d)
        self.assertIn("finish lane switched off on laptop", why_d)
        self.assertEqual(dry_probes, [], dry_probes)
        self.assertEqual(read_acct_calls(), [], read_acct_calls())

        sv_probes = []
        self.acct_calls.unlink(missing_ok=True)
        with patch.object(self.q, "held_here", lambda *a, **kw: sv_probes.append("held_here") or None), \
                patch.object(self.lt, "_source_fresh", lambda *a, **kw: sv_probes.append("_source_fresh") or ""), \
                patch.object(self.rd, "origin_branch", lambda q_, e_, u_: sv_probes.append("origin_branch") or (self.repo, tip)), \
                patch.object(self.q, "git_in", lambda r_, *a, **kw: sv_probes.append("git_in:" + " ".join(str(x) for x in a)) or real_git_in(r_, *a, **kw)), \
                patch.object(self.q, "now", lambda: self.clock[0]):
            sv = self.rd.survey(self.ns(), self.clock[0])
        self.assertEqual(sv_probes, [], sv_probes)
        self.assertEqual(read_acct_calls(), [], read_acct_calls())
        sv_row = next(r for r in sv["parks"] if r["key"] == key)
        self.assertIn("finish lane switched off on laptop", sv_row["proposal"] or sv_row["stays"])

        # Live mode (`propose(dry=False)`) and uncached dry mode (`cv.get("unreadable")`) with a local branch on `laptop`
        # (both matching tip and behind origin, missing origin's tip object): fetch Hosts exactly once, zero held_here,
        # zero git_in (no worktree list, rev-parse, ls-remote, or git fetch), zero origin_branch, zero account.
        git("-C", str(self.repo), "branch", br, "origin/main")   # local branch behind origin/br
        try:
            for label, is_dry, patch_cv in (
                ("live-local-behind", False, False),
                ("dry-uncached-local-behind", True, True),
            ):
                probes = []
                self.acct_calls.unlink(missing_ok=True)
                self.rd._clear_claim_caches(self.q)
                with contextlib.ExitStack() as stack:
                    stack.enter_context(patch.object(self.q, "held_here", lambda *a, **kw: probes.append("held_here") or None))
                    stack.enter_context(patch.object(self.q.Hosts, "fetch", lambda self_, *a, **kw: probes.append("Hosts.fetch") or real_hosts_fetch(self_, *a, **kw)))
                    stack.enter_context(patch.object(self.rd, "origin_branch", lambda q_, e_, u_: probes.append("origin_branch") or (self.repo, tip)))
                    stack.enter_context(patch.object(self.q, "git_in", lambda r_, *a, **kw: probes.append("git_in:" + " ".join(str(x) for x in a)) or real_git_in(r_, *a, **kw)))
                    stack.enter_context(patch.object(self.q, "now", lambda: self.clock[0]))
                    if patch_cv:
                        stack.enter_context(patch.object(self.q, "switch_view", lambda cached=False, **kw: {
                            "rows": {}, "bad": set(), "unreadable": "uncached", "offline": "uncached", "at": self.clock[0],
                        }))
                    op_l, _, why_l, _ = self.rd.propose(self.ns(), self.store, key, e_now, [(self.store, {key: e_now})],
                                                        self.rd.time.monotonic() + 30, dry=is_dry)
                self.assertIsNone(op_l, label)
                self.assertIn("finish lane switched off on laptop", why_l, label)
                self.assertEqual(probes, ["Hosts.fetch"], (label, probes))
                self.assertEqual(read_acct_calls(), [], (label, read_acct_calls()))
        finally:
            git("-C", str(self.repo), "branch", "-D", br)

        # Normal `finishes`-ON live `propose(dry=False)` also fetches Hosts only once (never twice).
        base2 = hs.fetch()
        sw_on = hs.switch_commit(base2, {"laptop": self.q.switch_entry(set(), {})}, said="on laptop finishes")
        self.assertEqual(hs.push(sw_on, base2)[0], "ok")
        self.rd._clear_claim_caches(self.q)
        on_fetches = []
        with patch.object(self.q.Hosts, "fetch", lambda self_, *a, **kw: on_fetches.append("Hosts.fetch") or real_hosts_fetch(self_, *a, **kw)), \
                patch.object(self.q, "now", lambda: self.clock[0]):
            op_on, _, _, _ = self.rd.propose(self.ns(), self.store, key, e_now, [(self.store, {key: e_now})],
                                             self.rd.time.monotonic() + 30, dry=False)
        self.assertIsNotNone(op_on)
        self.assertEqual(on_fetches, ["Hosts.fetch"], on_fetches)


if __name__ == "__main__":
    unittest.main()
