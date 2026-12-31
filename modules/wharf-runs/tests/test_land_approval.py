#!/usr/bin/env python3
"""park-wakes-redo S16: approve a transferable reply at source on an unchanged switch wait.
Exercises real `_sweep` selection, `land_put_step`, `lander_reply_session`, `land_approval_needed`,
`land_approval_valid`, `held_here`, `origin_tip`, and `helmlib.branch_mode` on scratch git repos
and a bare queue home. Run by test_queue.sh, or alone. Every name is synthetic."""
import contextlib, copy, io, json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
DROP = ("CLAUDE", "DISPATCH_", "REGATTA_", "AUTOFINISH", "SKIPPER", "WEEKLY_RUN", "GIT_", "ASK_", "PLAN_",
        "HARNESS_", "HELM_", "SPACESHEEP", "MEMO_", "SRT_", "CHECK_LOGS", "PLANS_DIR")
T0 = 1_800_000_000


def git(*args):
    return subprocess.run(["git", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True).stdout.strip()


class LandApprovalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if "t" in LandApprovalTests.__dict__:
            return
        top = tempfile.TemporaryDirectory()
        unittest.addModuleCleanup(top.cleanup)
        cls.t = t = Path(top.name).resolve()
        for d in ("user", "config/wharf-runs", "config/regatta", "config/lighthouse", "af-open", "af-shut", "plans"):
            (t / d).mkdir(parents=True)
        (t / "af-open/landings").write_text('{"by": "test", "ts": 1}\n')
        (t / "gitconfig").write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n"
                                     "[maintenance]\n\tauto = false\n[gc]\n\tauto = 0\n")
        (t / "launchctl").write_text("#!/bin/sh\nexit 0\n")
        (t / "launchctl").chmod(0o755)
        cls.lander_args, cls.lander_spec = t / "lander.calls", t / "lander.spec.json"
        (t / "lander").write_text("#!/bin/sh\nprintf '%%s\\n' \"$*\" >> '%s'\n"
                                  "if [ -n \"${LANDER_SAYS:-}\" ]; then printf '%%s\\n' \"$LANDER_SAYS\"; else cat '%s'; fi\n"
                                  "exit \"${LANDER_RC:-0}\"\n" % (cls.lander_args, cls.lander_spec))
        (t / "lander").chmod(0o755)
        for key, text in (("home", ROOT), ("regatta/laptop", "travelbook"), ("wharf-runs/queue-repo", t / "queue.git"),
                          ("wharf-runs/hosts-sample", "off"), ("lighthouse/ff-sweep", "off"), ("wharf-runs/redrive", "on"),
                          ("wharf-runs/land-put-bound", "600"), ("wharf-runs/land-park-bound", "3600")):
            (t / "config" / key).write_text("%s\n" % text)
        env = {k: v for k, v in os.environ.items() if not k.startswith(DROP)}
        env.update(HOME=str(t / "user"), REGATTA_CONFIG=str(t / "config"), REGATTA_HOME=str(ROOT),
                   GIT_CONFIG_GLOBAL=str(t / "gitconfig"), ACCOUNTS_FILE=str(t / "no-accounts.json"),
                   DISPATCH_HOST="laptop", DISPATCH_LAUNCHCTL=str(t / "launchctl"), DISPATCH_QUEUE_PUT_PAUSE="0",
                   DISPATCH_QUEUE_LANDER=str(t / "lander"), AUTOFINISH_STATE_DIR=str(t / "af-shut"),
                   PLANS_DIR=str(t / "plans"), BUILDERCOIN_PUBLISH="off", TZ="UTC", PYTHONDONTWRITEBYTECODE="1")
        p = patch.dict(os.environ, env, clear=True)
        p.start()
        unittest.addModuleCleanup(p.stop)
        sys.path[:0] = [str(ROOT / "modules/regatta/tests"), str(ROOT / "modules/regatta/hooks")]
        import own_config, common
        own_config.own(t, "test_land_approval.py")
        cls.q = common.load_source("dq_land_approval", str(ROOT / "modules/wharf-runs/bin/dispatch-queue"))
        cls.clean = "Built and pushed.\n\n" + cls.q.common.IDLE_PREFIX + "built; ready to land"
        cls.ctx = ["--cap", "3", "--launchctl", str(t / "launchctl"), "--prefix", "org.example.claude",
                   "--jobbin", str(ROOT / "modules/wharf-runs/bin/dispatch")]
        git("init", "-q", "--bare", str(t / "queue.git"))
        cls.repo, cls.repo2 = cls._mk_repo(t, "repo"), cls._mk_repo(t, "repo2")

    @classmethod
    def _mk_repo(cls, t, name):
        orig, repo = t / (name + "-origin.git"), t / name
        git("init", "-q", "--bare", str(orig))
        git("init", "-q", "-b", "main", str(repo))
        (repo / "f").write_text("base\n")
        git("-C", str(repo), "add", "f")
        git("-C", str(repo), "commit", "-qm", "init")
        git("-C", str(repo), "remote", "add", "origin", str(orig))
        git("-C", str(repo), "push", "-q", "origin", "main")
        return repo

    def setUp(self):
        q, t = self.q, self.t
        for ref in (q.REF, q.HOSTS_REF):
            subprocess.run(["git", "--git-dir=" + str(t / "queue.git"), "update-ref", "-d", ref], capture_output=True)
        for p in (q.qdir(), q.cache() / "queue-local", q.logdir() / "queue.jsonl", q.logdir() / "run-seed-runs",
                  t / "plans", self.lander_args):
            shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)
        (t / "plans").mkdir(parents=True, exist_ok=True)
        q._FRESH.clear(); q._DOWN.clear(); q._ORIGIN_SEEN.clear()
        (t / "config/wharf-runs/redrive").write_text("on\n")
        self.wts = []
        self.addCleanup(self._cleanup_wts)

    def _cleanup_wts(self):
        for repo, br, wt in self.wts:
            subprocess.run(["git", "-C", str(repo), "worktree", "remove", "--force", str(wt)], capture_output=True)
            subprocess.run(["git", "-C", str(repo), "branch", "-D", br], capture_output=True)
            subprocess.run(["git", "-C", str(repo), "push", "-q", "origin", "--delete", br], capture_output=True)

    def set_mode(self, repo, br, mode):
        f = self.t / "plans/branch-modes.json"
        bm = json.loads(f.read_text()) if f.exists() else {}
        key = self.q.helm_lib().branch_key(br, str(self.q.repo_path(str(repo))))
        bm.pop(key, None) if mode is None else bm.__setitem__(key, {"mode": mode, "ts": 1})
        f.write_text(json.dumps(bm))

    def write_record(self, sid, reply, at=T0, end_reason="idle", **extra):
        d = self.q.logdir() / "run-seed-runs"
        d.mkdir(parents=True, exist_ok=True)
        p = d / ("land-%s.json" % sid)
        if reply is None:
            p.unlink(missing_ok=True)
        else:
            p.write_text(json.dumps({"session": sid, "started": at - 40, "ended": at, "end_reason": end_reason,
                                     "last_answer": reply, **extra}))

    def entry(self, topic):
        r = subprocess.run(["git", "--git-dir=" + str(self.t / "queue.git"), "show",
                            "%s:queue/repo--%s.json" % (self.q.REF, topic)], capture_output=True, text=True)
        return json.loads(r.stdout) if r.returncode == 0 else None

    def repark(self, topic, **fields):
        e = self.entry(topic)
        return self.q.Fleet(str(self.t / "queue.git")).do(
            [{"op": "set", "key": "repo--" + topic, "fields": fields, "cond": {"id": e["id"], "state": "parked"}}],
            "test: repark", defer=False)

    def events(self, kind):
        ql = self.q.logdir() / "queue.jsonl"
        return [json.loads(x) for x in ql.read_text().splitlines() if '"event": "%s"' % kind in x] if ql.exists() else []

    def make_built(self, topic, at=T0, mode="default", reply=None, code="land", host="laptop"):
        q, repo, br, wt = self.q, self.repo, "claude/laptop/2026-12-22-" + topic, self.t / ("wt-" + topic)
        git("-C", str(repo), "branch", "-f", br, "main")
        git("-C", str(repo), "worktree", "add", "-q", str(wt), br)
        (wt / (topic + ".txt")).write_text(topic + "\n")
        git("-C", str(wt), "add", topic + ".txt")
        git("-C", str(wt), "commit", "-qm", topic)
        tip = git("-C", str(wt), "rev-parse", "HEAD")
        git("-C", str(wt), "push", "-q", "origin", br)
        self.wts.append((repo, br, wt))
        if mode is not None:
            self.set_mode(repo, br, mode)
        sid = "s-" + topic
        self.write_record(sid, self.clean if reply is None else reply, at=at + 50, repo=str(repo), branch=br)
        e = {"id": "id-" + topic, "job_id": "job-" + topic, "ledger": 2, "state": "parked", "kind": "build",
             "repo": q.repo_word(str(repo)), "branch": br, "topic": topic, "tip": tip, "lease_n": 1, "park_gen": 1,
             "ran_on": host, "land_end_session": None if code == "no-handover" else sid,
             "history": [{"i": 1, "n": 1, "outcome": "built", "session": sid, "kind": "build:claude", "at": at + 50}],
             "park": {"at": at + 50, "reason": "built", "cls": "landing", "code": code, "by": host, "wake": "lander-put", "tip": tip}}
        self.assertEqual(q.Fleet(str(self.t / "queue.git")).do(
            [{"op": "put", "key": "repo--" + topic, "entry": e, "at": at + 50, "by": host, "actor": "sweep"}],
            "test: seed", defer=False), ["queued"])
        return br, wt, tip, sid

    def sweep(self, at, host="laptop", gate="af-shut", **env):
        q, prev = self.q, self.q._HOST
        try:
            q._HOST = None
            with patch.dict(os.environ, dict(DISPATCH_HOST=host, DISPATCH_QUEUE_NOW=str(at),
                                             AUTOFINISH_STATE_DIR=str(self.t / gate), **env)), \
                    patch.object(q, "poll_tend", return_value=None), patch.object(q, "audit_pass", return_value=None), \
                    contextlib.redirect_stdout(io.StringIO()):
                return q.main(["sweep", *self.ctx, "--host", host])
        finally:
            q._HOST = prev

    def test_old_identical_wait_and_no_handover_approve_without_local_put(self):
        q = self.q
        _, _, tip, sid = self.make_built("s16old", T0)
        _, _, tip2, sid2 = self.make_built("s16nh", T0, code="no-handover")
        self.assertEqual((q.lander_reply_session(self.entry("s16old")), q.lander_reply_session(self.entry("s16nh")),
                          q.lander_reply_session({})), (sid, sid2, ""))
        (self.t / "config/wharf-runs/redrive").write_text("dry\n")
        self.sweep(T0 + 700)
        e = self.entry("s16old")
        self.assertEqual((e["land_put"].get("wait_why"), e["land_put"].get("n")), (q.LANDINGS_OFF_WAIT, 0))
        self.assertNotIn("reply_approval", e["land_put"])
        (self.t / "config/wharf-runs/redrive").write_text("on\n")
        self.sweep(T0 + 710)
        for topic, exp_tip, exp_sid, exp_code in (("s16old", tip, sid, "land"), ("s16nh", tip2, sid2, "no-handover")):
            cur = self.entry(topic)
            self.assertTrue(q.land_approval_valid(cur, t=T0 + 710, max_age=600), cur)
            ra = cur["land_put"]["reply_approval"]
            self.assertEqual((ra["status"], ra["session"], ra["job"], ra["park_code"], ra["lease"], ra["tip"], ra["host"]),
                             ("approved", exp_sid, "job-" + topic, exp_code, 1, exp_tip, "laptop"))
            self.assertEqual(cur["land_put"]["n"], 0)
        self.assertFalse(self.lander_args.exists())
        self.assertEqual(len([ev for ev in self.events("land-put-waits") if ev.get("key") == "fleet:repo--s16old"]), 1)
        self.sweep(T0 + 720)
        self.assertEqual(self.entry("s16old")["land_put"]["reply_approval"]["at"], T0 + 710)
        self.assertFalse(q.land_approval_needed(self.entry("s16old"), "buildbox", T0 + 5000, wait=q.LANDINGS_OFF_WAIT, on=True))
        self.assertIsNone(q.land_approve(self.entry("s16old"), "buildbox", T0 + 5000)[0])

    def test_failed_read_retries_and_both_vetoes_stop_without_put(self):
        q = self.q
        br, _, _, sid = self.make_built("s16tmp", T0)
        self.write_record(sid, None)
        self.sweep(T0 + 700)
        self.assertEqual((self.entry("s16tmp")["land_put"]["reply_approval"]["status"], self.entry("s16tmp")["land_put"]["n"]), ("retry", 0))
        self.write_record(sid, self.clean, at=T0 + 50, repo=str(self.repo), branch=br)
        self.sweep(T0 + 710)   # inside retry backoff
        self.assertEqual(self.entry("s16tmp")["land_put"]["reply_approval"]["status"], "retry")
        self.sweep(T0 + 1310)  # past put_bound: retries and approves
        self.assertTrue(q.land_approval_valid(self.entry("s16tmp"), t=T0 + 1310, max_age=600))
        self.make_built("s16v1", T0, reply="Built.\n\n⚠ run the migration first")
        self.make_built("s16v2", T0, reply="Built. Shall I land it?")
        self.sweep(T0 + 1320)
        for topic in ("s16v1", "s16v2"):
            self.assertEqual(self.entry(topic)["land_put"]["reply_approval"]["status"], "vetoed")
            self.assertFalse(q.land_approval_valid(self.entry(topic)))
        n_before = len(self.events("land-reply-approval"))
        self.sweep(T0 + 2500)
        self.assertEqual(len([ev for ev in self.events("land-reply-approval") if ev["key"] in ("fleet:repo--s16v1", "fleet:repo--s16v2")]), 2)
        self.assertFalse(self.lander_args.exists())
        self.assertEqual(len(self.events("land-reply-approval")), n_before + 1)   # the approved build's refresh alone

    def test_identical_branch_in_another_repo_and_invalidation(self):
        q = self.q
        br, wt, tip, sid = self.make_built("s16dup", T0, mode=None)
        git("-C", str(self.repo2), "branch", "-f", br, "main")
        git("-C", str(self.repo2), "push", "-q", "origin", br)
        self.set_mode(self.repo2, br, "default")
        self.sweep(T0 + 700)
        self.assertFalse(q.land_approval_valid(self.entry("s16dup")))
        self.set_mode(self.repo, br, "default")
        self.sweep(T0 + 1310)
        self.assertTrue(q.land_approval_valid(self.entry("s16dup")))
        subprocess.run(["git", "-C", str(self.repo2), "branch", "-D", br], capture_output=True)
        subprocess.run(["git", "-C", str(self.repo2), "push", "-q", "origin", "--delete", br], capture_output=True)
        # Changed session or tip invalidates immediately and re-checks on next sweep without waiting.
        self.repark("s16dup", land_end_session="s-other")
        self.assertFalse(q.land_approval_valid(self.entry("s16dup")))
        self.sweep(T0 + 1320)
        self.assertEqual(self.entry("s16dup")["land_put"]["reply_approval"]["status"], "retry")
        self.repark("s16dup", land_end_session=sid)
        self.sweep(T0 + 1330)
        self.assertTrue(q.land_approval_valid(self.entry("s16dup")))
        other_tip = "b" * 40
        self.repark("s16dup", tip=other_tip, park=dict(self.entry("s16dup")["park"], tip=other_tip))
        self.assertFalse(q.land_approval_valid(self.entry("s16dup")))
        self.sweep(T0 + 1340)
        self.assertEqual(self.entry("s16dup")["land_put"]["reply_approval"]["status"], "retry")
        # Dirty worktree revokes approval on refresh; changed lease, park_gen, stale age or started put invalidate at once.
        self.repark("s16dup", tip=tip, park=dict(self.entry("s16dup")["park"], tip=tip))
        self.sweep(T0 + 1350)
        approved = self.entry("s16dup")
        self.assertTrue(q.land_approval_valid(approved, t=T0 + 1350, max_age=600))
        self.assertFalse(q.land_approval_valid(approved, t=T0 + 2000, max_age=600))
        self.assertFalse(q.land_approval_valid(dict(approved, lease_n=2)))
        self.assertFalse(q.land_approval_valid(dict(approved, park_gen=approved["park_gen"] + 1)))
        started = copy.deepcopy(approved)
        started["land_put"].update(n=1)
        started["land_put"].pop("rc", None)
        self.assertTrue(q.land_put_started(started))
        self.assertFalse(q.land_approval_valid(started))
        (wt / "f").write_text("dirty edit\n")
        self.sweep(T0 + 1960)
        self.assertEqual(self.entry("s16dup")["land_put"]["reply_approval"]["status"], "retry")
        self.assertFalse(q.land_approval_valid(self.entry("s16dup")))

    def test_repeated_read_no_starvation_and_local_d4c_put_preserved(self):
        q = self.q
        _, _, _, s1 = self.make_built("s16a", T0)
        _, _, _, s2 = self.make_built("s16b", T0)
        self.make_built("s16c", T0)
        self.write_record(s1, None); self.write_record(s2, None)
        self.sweep(T0 + 700)
        self.sweep(T0 + 710)
        self.assertTrue(q.land_approval_valid(self.entry("s16c")))
        # Even when s16a and s16b retry backoffs expire, fresh due build s16d still sorts ahead of retries.
        self.make_built("s16d", T0)
        self.sweep(T0 + 1320)
        self.assertTrue(q.land_approval_valid(self.entry("s16d")))

    def test_local_d4c_put_preserved_and_clears_approval_when_landings_on(self):
        q = self.q
        _, _, tip, _ = self.make_built("s16loc", T0)
        self.sweep(T0 + 700, gate="af-shut")
        self.assertTrue(q.land_approval_valid(self.entry("s16loc")))
        self.lander_spec.write_text(json.dumps({"tip": tip, "origin_has_tip": True, "meta": {"prefer": "laptop"},
                                                "finish": {"by": "handed", "rule": "C", "merge": False, "hold": False, "from": "laptop"}}) + "\n")
        self.sweep(T0 + 710, gate="af-open", LANDER_RC="5", LANDER_SAYS="refused: held slice")
        e = self.entry("s16loc")
        self.assertEqual((e["land_put"]["n"], e["land_put"]["rc"]), (1, 5))
        self.assertNotIn("reply_approval", e["land_put"])
        self.assertEqual(len(self.lander_args.read_text().splitlines()), 1)

    def test_unsaved_vendor_snapshots_live_runs_and_clock_step_back(self):
        q = self.q
        br, _, _, _ = self.make_built("s16u", T0)
        # Finding 1: vendor_snapshot_behind / unconsumed snapshot or completion blocks approval & revokes.
        self.repark("s16u", vendor_snapshot_behind=True)
        self.sweep(T0 + 700)
        self.assertEqual(self.entry("s16u")["land_put"]["reply_approval"]["status"], "retry")
        self.assertFalse(q.land_approval_valid(self.entry("s16u")))
        self.repark("s16u", vendor_snapshot_behind=None)
        self.sweep(T0 + 1310)
        approved = self.entry("s16u")
        self.assertTrue(q.land_approval_valid(approved, t=T0 + 1310, max_age=600))
        for bad in (dict(approved, vendor_snapshot_behind=True),
                    dict(approved, vendor_snapshot={"sha": "c" * 40, "pushed": True, "behind": True}),
                    dict(approved, vendor_snapshot={"sha": "c" * 40, "pushed": False, "behind": False}),
                    dict(approved, vendor_snapshot_completion={"sha": "c" * 40}),
                    dict(approved, running_on="laptop"), dict(approved, claimed_by="buildbox"),
                    dict(approved, park=dict(approved["park"], live_on="laptop"))):
            self.assertFalse(q.land_approval_valid(bad))
            self.assertTrue(q.land_approval_needed(bad, "laptop", T0 + 1320, wait=q.LANDINGS_OFF_WAIT, on=True))
        # A snapshot origin has whole was spent by the build after it (nothing clears the field before the landing).
        self.assertTrue(q.land_approval_valid(dict(approved, vendor_snapshot={"sha": "c" * 40, "pushed": True, "behind": False})))
        for alone in ({"t": T0 + 1310}, {"max_age": 600}):
            self.assertFalse(q.land_approval_valid(approved, **alone), alone)
        # Finding 6: clock step behind reply_approval.at invalidates and triggers refresh/retry.
        self.assertFalse(q.land_approval_valid(approved, t=T0 + 1300, max_age=600))
        self.assertTrue(q.land_approval_needed(approved, "laptop", T0 + 1300, wait=q.LANDINGS_OFF_WAIT, on=True))
        # Finding 3/8: unended alive local run on same branch blocks approval even with a clean worktree.
        live_p = self.q.logdir() / "run-seed-runs/live-s16u.json"
        live_p.write_text(json.dumps({"session": "s-live", "repo": str(self.repo), "branch": br, "pid": os.getpid()}))
        self.addCleanup(live_p.unlink, missing_ok=True)
        self.sweep(T0 + 1920)
        self.assertEqual(self.entry("s16u")["land_put"]["reply_approval"]["status"], "retry")
        self.assertFalse(q.land_approval_valid(self.entry("s16u")))
        live_p.unlink()
        # Entry-level live marker revokes immediately on next sweep.
        self.sweep(T0 + 2530)
        self.assertTrue(q.land_approval_valid(self.entry("s16u")))
        self.repark("s16u", running_on="laptop")
        self.sweep(T0 + 2540)
        self.assertEqual(self.entry("s16u")["land_put"]["reply_approval"]["status"], "retry")

    def test_brake_darkwake_session_and_unattended_hold_approval(self):
        q = self.q
        self.make_built("s16g", T0)
        brake = self.t / "user/.studio-brake"
        self.addCleanup(brake.unlink, missing_ok=True)
        no_standin = {k: v for k, v in os.environ.items() if k != "DISPATCH_QUEUE_LANDER"}
        with patch.dict(os.environ, no_standin, clear=True):
            # Studio brake holds approval without probing git.
            brake.write_text("stop\n")
            with patch.object(q, "primary_ff_in_session", return_value=False), patch.object(q, "dark_wake", return_value=False):
                self.sweep(T0 + 700)
                self.assertNotIn("reply_approval", self.entry("s16g").get("land_put") or {})
            brake.unlink()
            # DarkWake holds approval.
            with patch.object(q, "primary_ff_in_session", return_value=False), patch.object(q, "dark_wake", return_value=True):
                self.sweep(T0 + 710)
                self.assertNotIn("reply_approval", self.entry("s16g").get("land_put") or {})
            # Session pass holds approval.
            with patch.object(q, "primary_ff_in_session", return_value=True), patch.object(q, "dark_wake", return_value=False):
                self.sweep(T0 + 720)
                self.assertNotIn("reply_approval", self.entry("s16g").get("land_put") or {})
            # Unattended caller holds approval.
            with patch.object(q, "primary_ff_in_session", return_value=False), patch.object(q, "dark_wake", return_value=False), \
                    patch.object(q, "caller_unattended", return_value=True):
                self.sweep(T0 + 730)
                self.assertNotIn("reply_approval", self.entry("s16g").get("land_put") or {})
            # Clear pass without DISPATCH_QUEUE_LANDER approves cleanly.
            with patch.object(q, "primary_ff_in_session", return_value=False), patch.object(q, "dark_wake", return_value=False):
                self.sweep(T0 + 740)
                self.assertTrue(q.land_approval_valid(self.entry("s16g"), t=T0 + 740, max_age=600))

    def test_cross_store_and_retry_vs_refresh_fairness(self):
        q = self.q
        # Findings 4 & 9: two approved Fleet entries cannot starve a fresh Local-store built park.
        self.make_built("s16f1", T0)
        self.make_built("s16f2", T0)
        self.sweep(T0 + 700)
        self.assertTrue(q.land_approval_valid(self.entry("s16f1")) and q.land_approval_valid(self.entry("s16f2")))
        br_l, _, tip_l, sid_l = self.make_built("s16loc1", T0)
        # Move s16loc1 out of Fleet into a Local store.
        q.Fleet(str(self.t / "queue.git")).do(
            [{"op": "cancel", "key": "repo--s16loc1", "at": T0 + 705, "by": "laptop", "actor": "person"}], "drop", defer=False)
        loc = q.Local("s16local")
        le = {"id": "id-s16loc1", "job_id": "job-s16loc1", "ledger": 2, "state": "parked", "kind": "build",
              "repo": q.repo_word(str(self.repo)), "branch": br_l, "topic": "s16loc1", "tip": tip_l, "lease_n": 1,
              "park_gen": 1, "ran_on": "laptop", "land_end_session": sid_l,
              "history": [{"i": 1, "n": 1, "outcome": "built", "session": sid_l, "kind": "build:claude", "at": T0 + 50}],
              "park": {"at": T0 + 50, "reason": "built", "cls": "landing", "code": "land", "by": "laptop", "wake": "lander-put", "tip": tip_l}}
        loc.do([{"op": "put", "key": "repo--s16loc1", "entry": le, "at": T0 + 50, "by": "laptop", "actor": "sweep"}], "seed local", defer=False)
        self.sweep(T0 + 1300)
        self.assertTrue(q.land_approval_valid(loc.entries()["repo--s16loc1"], t=T0 + 1300, max_age=600))
        # Finding 7: staggered ask-mode retries in same store do not starve an approved refresh.
        for r in ("s16r1", "s16r2", "s16r3", "s16r4"):
            self.make_built(r, T0, mode="ask")
        for step_t in (T0 + 1900, T0 + 2500, T0 + 3100, T0 + 3700):
            self.sweep(step_t)
        self.assertGreater(self.entry("s16f1")["land_put"]["reply_approval"]["at"], T0 + 1300)
        self.assertGreater(self.entry("s16f2")["land_put"]["reply_approval"]["at"], T0 + 1300)
        # Finding 4: setUp clears queue-local so local-store entries never leak into subsequent tests.
        self.assertTrue((q.cache() / "queue-local" / "s16local").exists())

    def test_a_veto_is_judged_again_and_goes_after_new_builds(self):
        q = self.q
        br, _, _, sid = self.make_built("s16va", T0, reply="Built. Shall I land it?")
        self.make_built("s16vb", T0, reply="Built. Shall I land it?")
        self.sweep(T0 + 700)
        self.assertEqual(self.entry("s16va")["land_put"]["reply_approval"]["status"], "vetoed")
        self.write_record(sid, self.clean, at=T0 + 900, repo=str(self.repo), branch=br)   # the session answered since
        self.sweep(T0 + 700 + 3200)
        self.assertEqual(self.entry("s16va")["land_put"]["reply_approval"]["status"], "vetoed")   # inside land-park-bound
        self.make_built("s16vc", T0 + 1000)
        self.sweep(T0 + 700 + 3600)
        self.assertTrue(q.land_approval_valid(self.entry("s16vc")))   # a new build goes ahead of both older vetoes
        self.sweep(T0 + 700 + 3610)
        self.assertTrue(q.land_approval_valid(self.entry("s16va")))
        self.assertEqual(self.entry("s16va")["land_put"]["n"], 0)

    def test_a_pass_a_few_seconds_early_still_refreshes(self):
        self.make_built("s16early", T0)
        for step_t in (T0 + 700, T0 + 1295, T0 + 1890):
            self.sweep(step_t)
            self.assertEqual(self.entry("s16early")["land_put"]["reply_approval"]["at"], step_t)

    def test_a_long_stores_pass_dates_the_approval_by_its_own_step(self):
        q = self.q
        self.make_built("s16long", T0)

        def slow(*_a, **_k):
            os.environ["DISPATCH_QUEUE_NOW"] = str(T0 + 3100)
        with patch.object(q, "_sweep_collect", side_effect=slow):
            self.sweep(T0 + 700)
        self.assertTrue(q.land_approval_valid(self.entry("s16long"), t=T0 + 3100, max_age=600))

    def test_a_faulty_store_keeps_no_other_stores_landing_back(self):
        q = self.q
        self.make_built("s16flt", T0)
        with patch.object(q, "shadow_sweep", side_effect=PermissionError("a store that broke")):
            with contextlib.redirect_stderr(io.StringIO()) as said:
                self.assertNotEqual(self.sweep(T0 + 700), 0)
        self.assertIn("a store that broke", said.getvalue())
        self.assertTrue(q.land_approval_valid(self.entry("s16flt")))
        # Two older parks in a store that reads and takes no write give their slot to the fleet's build.
        self.make_built("s16new", T0 + 100)
        loc = q.Local("s16shut")
        for n in ("s16x1", "s16x2"):
            e = dict(self.entry("s16flt"), id="id-" + n, job_id="job-" + n, topic=n, land_put=None)
            loc.do([{"op": "put", "key": "repo--" + n, "entry": e, "at": T0, "by": "laptop", "actor": "sweep"}], "seed", defer=False)
        real, tried = type(loc).do, []

        def shut(store, ops, why, defer=True, **kw):
            if store.name == loc.name and not defer:
                tried.append(why)
                raise q.Unreachable("no write here")
            return real(store, ops, why, defer=defer, **kw)
        with patch.object(type(loc), "do", shut):
            self.sweep(T0 + 750)
        self.assertEqual(len(tried), 1)   # its second park is not tried
        self.assertTrue(q.land_approval_valid(self.entry("s16new")))

    def test_a_try_whose_answer_was_lost_is_approved_after_the_bound(self):
        q = self.q
        self.make_built("s16lost", T0)
        self.repark("s16lost", land_put={"at": T0 + 50, "n": 1, "t": T0 + 700, "by": "laptop"})
        self.sweep(T0 + 700 + 3200)
        self.assertTrue(q.land_put_started(self.entry("s16lost")))   # inside the bound it may still be under way
        self.assertNotIn("reply_approval", self.entry("s16lost")["land_put"])
        for step_t in (T0 + 700 + 3600, T0 + 700 + 4200):
            self.sweep(step_t)
            lp = self.entry("s16lost")["land_put"]
            self.assertEqual((lp["n"], lp["rc"], lp["reply_approval"]["at"]), (1, None, step_t))
            self.assertTrue(q.land_approval_valid(self.entry("s16lost")))

    def test_a_failed_read_is_judged_again_at_the_next_pass(self):
        q = self.q
        br, _, _, sid = self.make_built("s16next", T0)
        self.write_record(sid, None)
        self.sweep(T0 + 755)
        self.write_record(sid, self.clean, at=T0 + 50, repo=str(self.repo), branch=br)
        self.sweep(T0 + 1300)
        self.assertTrue(q.land_approval_valid(self.entry("s16next")))

    def test_a_prepared_build_needs_its_evidence_proved_on_origin(self):
        q = self.q
        br, wt, tip, _ = self.make_built("s16prep", T0)
        claude = Path(git("-C", str(wt), "rev-parse", "--absolute-git-dir")) / "claude"
        claude.mkdir(exist_ok=True)
        (claude / "landing-ready.json").write_text(json.dumps(
            {"branch": br, "tip": tip, "brief_path": "docs/handoff/2026-12-22-s16prep.md", "intent_ref": "refs/build-intent/" + br}))
        (claude / "build-review.json").write_text(json.dumps(
            {"branch": br, "ended": T0 + 40, "outcome": "clean", "preparation": {"tip": tip}}))
        e = self.entry("s16prep")
        status, why, rec = q.land_approve(e, "laptop", T0 + 700)   # the real proof: origin holds no intent of it
        self.assertEqual((status, "restorable only here" in why, "evidence" in rec), ("retry", True, False), why)
        proof = "e" * 40
        with patch.object(q._build_review(), "put_evidence", return_value=(proof, None, True)) as asked:
            self.sweep(T0 + 700)
            e = self.entry("s16prep")
            self.assertTrue(q.land_approval_valid(e))
            self.assertEqual(e["land_put"]["reply_approval"]["evidence"], proof)
            self.assertEqual(asked.call_args.args, (str(wt),))
            (wt / "f").write_text("an edit only this worktree has\n")   # evidence excuses the brief, never an edit
            self.assertEqual(q.land_approve(e, "laptop", T0 + 710)[0], "retry")
            git("-C", str(wt), "checkout", "-q", "--", "f")

    @unittest.skipIf(os.geteuid() == 0, "root writes a read-only folder all the same")
    def test_a_folder_that_takes_no_write_starves_no_other_store(self):
        q = self.q
        self.make_built("s16ro", T0 + 100)
        loc = q.Local("s16shut")
        for n in ("s16x1", "s16x2"):
            e = dict(self.entry("s16ro"), id="id-" + n, job_id="job-" + n, topic=n, land_put=None)
            e["park"] = dict(e["park"], at=T0 + 50)
            loc.do([{"op": "put", "key": "repo--" + n, "entry": e, "at": T0, "by": "laptop", "actor": "sweep"}], "seed", defer=False)
        real, tried = type(loc).do, []

        def shut(store, ops, why, defer=True, **kw):
            if store.name == loc.name and not defer:
                tried.append(why)
                raise PermissionError(13, "Permission denied")
            return real(store, ops, why, defer=defer, **kw)
        for step_t, gate, env in ((T0 + 750, "af-shut", {}),
                                  (T0 + 760, "af-open", {"LANDER_RC": "5", "LANDER_SAYS": "refused: held slice"})):
            tried.clear()
            with patch.object(type(loc), "do", shut):
                self.sweep(step_t, gate=gate, **env)
            self.assertEqual(len(tried), 1)
            if gate == "af-shut":
                self.assertTrue(q.land_approval_valid(self.entry("s16ro")))
        self.assertEqual(self.entry("s16ro")["land_put"]["n"], 1)

    def test_a_lost_lease_costs_one_entry_its_slot(self):
        q = self.q
        self.make_built("s16c1", T0)
        self.make_built("s16c2", T0 + 10)
        real, lost = q.Fleet.do, []

        def race(store, ops, why, defer=True, give_way=False, **kw):
            if "the lander waits" in why and not lost:
                lost.append(ops[0]["key"])
                store.contended = True
                raise q.Unreachable("the lease was lost")
            return real(store, ops, why, defer=defer, give_way=give_way, **kw)
        with patch.object(q.Fleet, "do", race):
            self.sweep(T0 + 700)
        self.assertEqual(lost, ["repo--s16c1"])
        self.assertIsNone(self.entry("s16c1").get("land_put"))
        self.assertTrue(q.land_approval_valid(self.entry("s16c2")))

    def test_a_mark_stamped_late_in_its_pass_waits_no_extra_pass(self):
        q = self.q
        br, _, _, sid = self.make_built("s16skew", T0)
        e = dict(self.entry("s16skew"), land_put={"at": T0 + 50, "n": 1, "t": T0 + 755, "by": "laptop", "rc": 5})
        self.assertFalse(q.land_put_due(e, "laptop", T0 + 3700, 600, 3600))
        self.assertTrue(q.land_put_due(e, "laptop", T0 + 4300, 600, 3600))
        self.write_record(sid, "Built. Shall I land it?", at=T0 + 50, repo=str(self.repo), branch=br)
        self.sweep(T0 + 755)
        self.write_record(sid, self.clean, at=T0 + 900, repo=str(self.repo), branch=br)
        self.sweep(T0 + 3700)
        self.assertEqual(self.entry("s16skew")["land_put"]["reply_approval"]["status"], "vetoed")
        self.sweep(T0 + 4300)
        self.assertTrue(q.land_approval_valid(self.entry("s16skew")))

    def test_a_process_name_that_is_no_utf8_ends_no_sweep(self):
        q = self.q
        self.make_built("s16ps", T0)
        self.sweep(T0 + 700)
        stub = self.t / "ps-stub"
        stub.mkdir(exist_ok=True)
        (stub / "ps").write_text("#!/bin/sh\nprintf '1 0 init\\n2 1 odd\\377name\\n'\n")
        (stub / "ps").chmod(0o755)
        kept = list(q._ANC)
        q._ANC.clear()
        try:
            with patch.dict(os.environ, {"PATH": "%s:%s" % (stub, os.environ["PATH"])}):
                self.assertEqual(q.ancestry() is None, False)
        finally:
            q._ANC[:] = kept
        with patch.object(q, "lander_cmd", side_effect=UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad byte")):
            self.assertTrue(q._land_approval_held())   # whatever the read raises holds approval closed

    def test_a_detached_or_missing_worktree_is_no_proof_of_no_held_work(self):
        q = self.q
        br, wt, _, _ = self.make_built("s16det", T0)
        git("-C", str(wt), "checkout", "-q", "--detach")
        (wt / "f").write_text("an edit only this worktree has\n")
        self.sweep(T0 + 700)
        ra = self.entry("s16det")["land_put"]["reply_approval"]
        self.assertEqual((ra["status"], "no worktree of" in ra["why"]), ("retry", True), ra)
        away = self.t / "wt-s16det-away"
        git("-C", str(wt), "checkout", "-q", "--", "f")
        git("-C", str(wt), "checkout", "-q", br)
        wt.rename(away)
        try:
            self.assertEqual(q.land_approve(self.entry("s16det"), "laptop", T0 + 710)[0], "retry")
            # Symlink loop at the registered path: Path.is_dir() answers False, so _there would fail open.
            wt.symlink_to(wt)
            try:
                status, why, _ = q.land_approve(self.entry("s16det"), "laptop", T0 + 712)
                self.assertEqual((status, "could not be judged" in why), ("retry", True), why)
            finally:
                wt.unlink()
        finally:
            away.rename(wt)
        if os.geteuid():   # root reads a mode-000 directory all the same
            wt.chmod(0o000)
            try:
                status, why, _ = q.land_approve(self.entry("s16det"), "laptop", T0 + 715)
                self.assertEqual((status, "could not be judged" in why), ("retry", True), why)
            finally:
                wt.chmod(0o755)
        self.assertEqual(q.land_approve(self.entry("s16det"), "laptop", T0 + 720)[0], "approved")
        # A second worktree on the branch: held_here judges one of them, whichever holds the edit (or is moved away).
        second = self.t / "wt-s16det-second"
        git("-C", str(self.repo), "worktree", "add", "-q", "-f", str(second), br)
        self.wts.append((self.repo, br, second))
        for tree in (wt, second):
            (tree / "f").write_text("an edit only this worktree has\n")
            status, why, _ = q.land_approve(self.entry("s16det"), "laptop", T0 + 730)
            self.assertEqual((status, "2 worktrees have" in why), ("retry", True), why)
            git("-C", str(tree), "checkout", "-q", "--", "f")
        second_away = self.t / "wt-s16det-second-away"
        (wt / "f").write_text("an edit only this worktree has\n")
        second.rename(second_away)
        try:
            status, why, _ = q.land_approve(self.entry("s16det"), "laptop", T0 + 735)
            self.assertEqual((status, "2 worktrees have" in why), ("retry", True), why)
        finally:
            second_away.rename(second)
            git("-C", str(wt), "checkout", "-q", "--", "f")
        with patch.object(q, "worktrees_of", side_effect=RuntimeError("git worktree list exit 124")):
            status, why, _ = q.land_approve(self.entry("s16det"), "laptop", T0 + 740)
        self.assertEqual((status, "could not be judged" in why), ("retry", True), why)

    def test_a_pin_the_build_spent_is_no_held_work(self):
        q = self.q
        self.make_built("s16pin", T0)
        self.repark("s16pin", host="laptop", pinned_why="uncommitted work in its worktree here")
        self.sweep(T0 + 700)
        self.assertTrue(q.land_approval_valid(self.entry("s16pin")))
        for fields in ({"pinned_why": "diverged work: neither tip holds the other"}, {"host": "buildbox"}):
            self.assertTrue(q._land_entry_held(dict(self.entry("s16pin"), **fields)), fields)

    def test_a_check_that_wrote_nothing_says_so(self):
        q = self.q
        self.make_built("s16drop", T0)
        real = q.Fleet.do

        def shut(store, ops, why, defer=True, give_way=False, **kw):
            if "the lander waits" in why:
                raise q.Unreachable("no write here")
            return real(store, ops, why, defer=defer, give_way=give_way, **kw)
        with patch.object(q.Fleet, "do", shut):
            self.sweep(T0 + 700)
        judge = q.land_approve

        def flips(e, h, t):
            got = judge(e, h, t)
            (self.t / "config/wharf-runs/redrive").write_text("dry\n")
            return got
        with patch.object(q, "land_approve", side_effect=flips):
            self.sweep(T0 + 710)
        (self.t / "config/wharf-runs/redrive").write_text("on\n")
        with patch.object(q, "land_approve", side_effect=lambda e, h, t: (self.repark("s16drop", lease_n=2), judge(e, h, t))[1]):
            self.sweep(T0 + 720)
        self.assertEqual([(ev["status"], ev["why"].split(" (")[0]) for ev in self.events("land-approval-dropped")],
                         [("approved", "the queue did not take it"),
                          ("approved", "the landing switch, recovery or the brake changed while it was judged"),
                          ("approved", "the entry changed while it was judged")])
        self.assertNotIn("reply_approval", self.entry("s16drop").get("land_put") or {})

    def test_upkeep_past_the_cap_gives_way_to_a_waiting_start(self):
        q = self.q
        for n in ("s16u1", "s16u2", "s16u3"):
            self.make_built(n, T0)
            self.repark(n, park=dict(self.entry(n)["park"], cls="person", wake="landed"))
        real, ways = q.Fleet.do, []

        def seen(store, ops, why, defer=True, give_way=False, **kw):
            if "built park upkeep" in why:
                ways.append(give_way)
            return real(store, ops, why, defer=defer, give_way=give_way, **kw)
        with patch.object(q.Fleet, "do", seen):
            self.sweep(T0 + 700)
        self.assertEqual(ways, [True])
        self.assertEqual([self.entry(n)["park"]["wake"] for n in ("s16u1", "s16u2", "s16u3")], ["lander-put"] * 3)

    def test_strict_records_mode_rebase_and_pre_s5_park_migration(self):
        q = self.q
        br, wt, tip, sid = self.make_built("s16strict", T0, mode=None)
        # Build record carries task_mode="default" (as dispatch writes), so lenient helmlib fallback would approve.
        self.write_record(sid, self.clean, at=T0 + 50, repo=str(self.repo), branch=br, task_mode="default")
        # Findings 1 & 5: torn/unreadable run records fail closed to retry instead of approving.
        runs = q.logdir() / "run-seed-runs"
        torn_live = runs / "live-concurrent.json"
        torn_live.write_text("{truncated")
        self.assertEqual(q.land_approve(self.entry("s16strict"), "laptop", T0 + 700)[0], "retry")
        torn_live.unlink()
        locked_live = runs / "live-locked.json"
        locked_live.write_text(json.dumps({"session": "s-locked", "repo": str(self.repo), "branch": br, "pid": os.getpid()}))
        locked_live.chmod(0o000)
        self.addCleanup(lambda p=locked_live: (p.chmod(0o644), p.unlink(missing_ok=True)) if p.exists() else None)
        self.assertEqual(q.land_approve(self.entry("s16strict"), "laptop", T0 + 700)[0], "retry")
        locked_live.chmod(0o644); locked_live.unlink()
        resumed_torn = runs / ("land-%s-resumed.json" % sid)
        resumed_torn.write_text('{"session": "%s", "started":' % sid)
        self.assertEqual(q.land_approve(self.entry("s16strict"), "laptop", T0 + 700)[0], "retry")
        resumed_torn.unlink()
        # Ancient torn record (mtime older than both wall clock and T0) does not block approval on any date.
        ancient = runs / "old-torn.json"
        ancient.write_text("{ancient")
        for fake_now in (None, float(T0 + 10 * 86400)):
            with (patch.object(q.time, "time", return_value=fake_now) if fake_now else contextlib.nullcontext()):
                old_t = min(int(q.time.time()), T0) - 3 * 86400
                os.utime(ancient, (old_t, old_t))
                self.assertEqual(q.land_approve(self.entry("s16strict"), "laptop", T0 + 700)[0], "approved")
        q._ORIGIN_SEEN.clear()
        ancient.unlink()

        # Findings 2 & 6: truncated/unreadable branch-modes.json or plan.json fail closed to retry (never default fallback).
        bmf = self.t / "plans/branch-modes.json"
        self.set_mode(self.repo, br, "ask")
        self.assertEqual(q.land_approve(self.entry("s16strict"), "laptop", T0 + 700)[0], "retry")
        bmf.write_text("{corrupt")
        self.assertEqual(q.land_approve(self.entry("s16strict"), "laptop", T0 + 700)[0], "retry")
        bmf.write_text("[]")
        self.assertEqual(q.land_approve(self.entry("s16strict"), "laptop", T0 + 700)[0], "retry")
        bmf.write_text("{}\n")
        if os.geteuid():   # root reads a mode-000 file all the same
            bmf.chmod(0o000)
            self.addCleanup(lambda p=bmf: p.chmod(0o644) if p.exists() else None)
            self.assertEqual(q.land_approve(self.entry("s16strict"), "laptop", T0 + 700)[0], "retry")
            bmf.chmod(0o644)
        bmf.unlink()
        pdir = self.t / "plans/p1"
        pdir.mkdir(parents=True)
        pf = pdir / "plan.json"
        pf.write_text(json.dumps({"id": "p1", "repo": str(self.repo), "mode": "ask",
                                  "tasks": {"t1": {"branch": br, "repo": str(self.repo), "mode": "ask"}}}))
        self.assertEqual(q.land_approve(self.entry("s16strict"), "laptop", T0 + 700)[0], "retry")
        pf.write_text("{corrupt")
        self.assertEqual(q.land_approve(self.entry("s16strict"), "laptop", T0 + 700)[0], "retry")
        pf.write_text("[]")
        self.assertEqual(q.land_approve(self.entry("s16strict"), "laptop", T0 + 700)[0], "retry")
        pf.write_text("{}\n")
        if os.geteuid():   # as above
            pf.chmod(0o000)
            self.addCleanup(lambda p=pf: p.chmod(0o644) if p.exists() else None)
            self.assertEqual(q.land_approve(self.entry("s16strict"), "laptop", T0 + 700)[0], "retry")
            pf.chmod(0o644)
        pf.unlink(); pdir.rmdir()

        # Finding 7: worktree detached mid-rebase and unreadable .git/worktrees fail closed to retry.
        (self.repo / "s16strict.txt").write_text("main conflict\n")
        git("-C", str(self.repo), "add", "s16strict.txt")
        git("-C", str(self.repo), "commit", "-qm", "conflict on main")
        self.addCleanup(lambda: subprocess.run(["git", "-C", str(self.repo), "reset", "--hard", "origin/main"], capture_output=True))
        rb = subprocess.run(["git", "-C", str(wt), "rebase", "main"], stdin=subprocess.DEVNULL, capture_output=True, text=True)
        self.assertNotEqual(rb.returncode, 0)
        self.assertIsNone(q.worktree_of(str(self.repo), br))
        self.assertIsNone(q.held_here(str(self.repo), br, quiet=True))
        self.assertTrue(q.rebasing_dir(str(self.repo), br))
        self.assertEqual(q.land_approve(self.entry("s16strict"), "laptop", T0 + 700)[0], "retry")
        git("-C", str(wt), "rebase", "--abort")
        wt_dir = self.repo / ".git/worktrees"
        if os.geteuid():   # as above
            wt_dir.chmod(0o000)
            self.addCleanup(lambda p=wt_dir: p.chmod(0o755) if p.exists() else None)
            self.assertEqual(q.land_approve(self.entry("s16strict"), "laptop", T0 + 700)[0], "retry")
            wt_dir.chmod(0o755)

        # Finding 3: pre-S5 built park (cls=person, wake=landed) migrates to (landing, lander-put) on scheduled 600s sweeps.
        self.repark("s16strict", park=dict(self.entry("s16strict")["park"], cls="person", wake="landed"))
        for step_t in (T0 + 700, T0 + 1300, T0 + 1900):
            self.sweep(step_t)
            cur = self.entry("s16strict")
            self.assertEqual((cur["park"]["cls"], cur["park"]["wake"]), ("landing", "lander-put"))
            self.assertTrue(q.land_approval_valid(cur, t=step_t, max_age=600))
            self.assertEqual(cur["land_put"]["reply_approval"]["at"], step_t)
        self.assertEqual(self.entry("s16strict")["land_put"]["n"], 0)
        # Also verify queue-local was cleaned by setUp (Finding 4).
        self.assertFalse((q.cache() / "queue-local" / "s16local").exists())


if __name__ == "__main__":
    unittest.main()
