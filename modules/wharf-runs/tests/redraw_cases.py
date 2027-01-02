#!/usr/bin/env python3
"""queue-root-cause S35 (docs/queue-root-cause-2026-12-15.md, D3-B, R14): how long a vendor arm the coin drew has not
started. The dispatch host's sweep stamps a queued build with the time it first found it free to start
(`arm_busy_since`) and first found its arm's breakers open (`arm_shut_since`); a hold clears both, and neither room on a
row nor a hand-back touches them. S36 (R14, R15): past either bound that sweep draws one such build a pass again, among the
arms some host says it would start. S37: `dispatch-queue rotation redraws` counts those moves.

Run by test_builder_coin.sh:
    python3 redraw_cases.py BIN
Its own scratch HOME, config dir and repo, and a queue home a case; nothing is fetched. Every name is synthetic."""
import argparse
import contextlib
import datetime
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

BIN = Path(sys.argv.pop(1)).resolve()
NOW = 4_000_000_000   # 2096: a case that leaves the clock alone writes its moves at the real time, which must stay out of the 14 days before NOW
MIN = 60
BRANCH = "claude/laptop/2026-12-22-tide"
UNTIL = (datetime.date.today() + datetime.timedelta(days=20)).isoformat()
ODDS = "opus-high=1,gpt-big=1,neon-high=1"
GPT, OPUS, NEON, NEON_X = (w % UNTIL for w in ("gpt-big:3:%s:0", "opus-high:0:%s:0", "neon-high:6:%s:0", "neon-xhigh:10:%s:0"))
BRIEF = "# Tide\n\nTier: sr-worker\n\n## Goal\n\nBuild it.\n"


def load(top):
    config = Path(top) / "config"
    (config / "wharf-runs").mkdir(parents=True)
    (config / "lighthouse").mkdir()
    (config / "lighthouse/ff-sweep").write_text("off\n")   # no real detached checkout upkeep from the case that sweeps
    (config / "home").write_text(str(BIN.parents[2]) + "\n")
    keys = {"hosts-sample": "off", "dispatch-host": "laptop", "builder-odds": ODDS, "builder-rotation": "until " + UNTIL,
            "features": "laptop:macos\nboxc:codex\nboxd:codex\nboxa:agy", "hosts": "laptop\nboxc\nboxd\nboxa"}
    for k, v in keys.items():
        (config / "wharf-runs" / k).write_text(v + "\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "DISPATCH_", "REGATTA_", "BUILDERCOIN_"))}
    os.environ.clear()
    os.environ.update(env, REGATTA_CONFIG=str(config), HOME=top + "/home", DISPATCH_HOST="laptop", BUILDERCOIN_PUBLISH="off",
                      CLAUDE_REPOS_JSON=top + "/repos.json", ACCOUNTS_FILE=top + "/no-accounts.json", GIT_CONFIG_GLOBAL=top + "/gitconfig")
    Path(top, "gitconfig").write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n")
    repo = Path(top) / "home/projects/tide"
    (repo / "docs/handoff").mkdir(parents=True)
    Path(top, "repos.json").write_text(json.dumps({"repos": {"tide": {"github": "example-org/tide"}}, "scopes": {"open": {"repos": ["*"]}}}))
    git = lambda *a, cwd=repo: subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, stdin=subprocess.DEVNULL)  # noqa: E731
    git("init", "-q")
    git("commit", "-q", "--allow-empty", "-m", "base")
    git("checkout", "-q", "-b", BRANCH)
    (repo / "docs/handoff/2026-12-22-tide.md").write_text(BRIEF)
    git("add", "-A")
    git("commit", "-q", "-m", "seed")
    loader = importlib.machinery.SourceFileLoader("redraw_queue", str(BIN / "dispatch-queue"))
    q = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(q)
    return q


NONE = {"arm_busy_since": None, "arm_shut_since": None}


def setUpModule():
    """One load for every class: the core binds its config dir at its first import."""
    Fixture.top = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(Fixture.top.cleanup)
    Fixture.conf = Path(Fixture.top.name) / "config"   # this suite's own, made by load(), never its caller's
    Fixture.q = load(Fixture.top.name)
    Fixture.coin = Fixture.q.coin_mod()


class Fixture(unittest.TestCase):
    def setUp(self):
        """Each case has a queue home of its own. One case writes its moves-log line by the real clock and another counts the lines since
        NOW less 14 days: in a shared home it took the first one's line in once the real date was inside that window."""
        home = tempfile.mkdtemp(prefix="queue-", dir=self.top.name) + "/queue.git"
        subprocess.run(["git", "init", "-q", "--bare", home], check=True, capture_output=True, stdin=subprocess.DEVNULL)
        self.config("queue-repo", home)
        self.said = []
        self.blame = self.q.queue_blame()
        self.health = self.blame.new_state()
        self.patch(self.q, "event", lambda name, **kw: self.said.append((name, kw)) or True)
        self.store = self.q.Fleet(self.q.home())

    def patch(self, of, name, to):
        p = patch.object(of, name, to)
        p.start()
        self.addCleanup(p.stop)

    def entry(self, word=GPT, busy=None, shut=None, **extra):
        """A build put five hours ago on arm WORD, its stamps BUSY and SHUT."""
        need = self.coin.need_of(word)
        e = dict(id="i1", state="queued", priority="normal", rank=2, repo="tide", branch=BRANCH, job_id="j1",
                 env={"DISPATCH_ARM": word, "DISPATCH_ARM_STEP": "new"}, needs=[need] if need else [], step=1, step_since=1, history=[],
                 args=["--needs", need] if need else [], arm_need=need, put_at=NOW - 300 * MIN, queued_at=NOW - 300 * MIN, lease_n=0)
        e.update({f: v for f, v in (("arm_busy_since", busy), ("arm_shut_since", shut)) if v is not None}, **extra)
        return e

    def open(self, host, arm="codex", state="open", until=NOW + 3600):
        self.blame._h(self.health, host, "arm:" + arm).update(state=state, until=until)

    def config(self, key, text):
        """KEY of this suite's config, put back at the case's end."""
        p = self.conf / "wharf-runs" / key
        self.addCleanup(p.write_text, p.read_text()) if p.exists() else self.addCleanup(p.unlink)
        p.write_text(text + "\n")

    def sweep(self, claim=lambda *a, **kw: []):
        """This host's own sweep, CLAIM in its claim's place; what it printed."""
        lc = self.conf.parent / "launchctl"   # never this machine's
        lc.write_text("#!/bin/sh\nexit 0\n")
        lc.chmod(0o755)
        out = io.StringIO()
        with patch.object(self.q, "claim", claim), patch.object(self.q, "words_tend", lambda: None), \
                patch.object(self.q, "poll_tend", lambda *a, **kw: None), contextlib.redirect_stdout(out):
            self.assertEqual(self.q.main(["sweep", "--launchctl", str(lc)]), 0, "the sweep goes on past its claim")
        return out.getvalue()


class Stamps(Fixture):
    def setUp(self):
        super().setUp()
        self.patch(self.q.Hosts, "rows", lambda *a, **kw: self.fail("a stamp reads no hosts row"))

    def tearDown(self):
        self.assertEqual([x for x in self.said if x[0] == "arm-stamp-error"], [])

    def ask(self, e, t=NOW, health=None):
        return self.q.arm_stamp_op(self.store, "fleet:k", "k", e, t, health or self.health)

    def stamps(self, e, t=NOW):
        """E's two stamps once the sweep at T judged it."""
        op = self.ask(e, t)
        now = dict(e, **(op["fields"] if op else {}))
        return now.get("arm_busy_since"), now.get("arm_shut_since")

    def test_the_first_free_sweep_stamps_its_own_time(self):
        op = self.ask(self.entry())
        self.assertEqual((op["fields"], op["firm"]), ({"arm_busy_since": NOW, "arm_shut_since": None}, True))
        self.assertEqual(op["cond"], dict(NONE, id="i1", state="queued"), "it holds the stamps as read")
        self.assertIsNone(self.ask(self.entry(busy=NOW), NOW + 600 * MIN), "stamped: it stands, however long")

    def test_a_stamp_from_ahead_or_from_the_arm_before_starts_anew(self):
        self.open("*")
        self.assertEqual(self.stamps(self.entry(busy=NOW + 120 * MIN, shut=NOW + 120 * MIN)), (NOW, NOW), "the clock ran ahead for a sweep")
        e = self.entry(busy=NOW - 90 * MIN, shut=NOW - 40 * MIN, redrawn_at=NOW - 5 * MIN)
        self.assertEqual(self.stamps(e), (NOW - 90 * MIN, NOW), "the breakers were the old arm's")
        self.assertIsNone(self.ask(dict(e, arm_shut_since=NOW - 5 * MIN)))

    def test_a_hold_ends_the_wait_and_an_old_refusal_dates_none(self):
        old = dict(refused_by={"boxc": NOW - 118 * MIN}, refused_until={"boxc": NOW + 5 * MIN}, last_refusal="usage limit")
        for name, extra in (("wip_limit_hold", {}), ("after_holds", {"after": [{"branch": "claude/laptop/2026-12-22-first"}]})):
            with self.subTest(name):
                e = self.entry(**old, **extra)
                with patch.object(self.q, name, lambda *a, **kw: "held"):
                    self.assertIsNone(self.ask(e), "held: no stamp")
                    self.assertEqual(self.ask(dict(e, arm_busy_since=NOW - MIN, arm_shut_since=NOW - MIN))["fields"], NONE)
                with patch.object(self.q, name, lambda *a, **kw: None):
                    self.assertEqual(self.stamps(e), (NOW, None), "released behind a refusal 118 min old: the sweep's time")

    def test_an_overdue_predecessor_is_carded_by_the_host_that_may_claim(self):
        lm, asked = self.q.landed_mod(), []
        e = self.entry(after=[{"branch": "claude/laptop/2026-12-22-first"}], queued_at=NOW - 60 * 60 * MIN)
        for verdict in ("waiting", "gone"):
            with self.subTest(verdict), patch.object(self.q, "card", lambda *a, **kw: asked.append(a)), \
                    patch.object(lm, "judge", lambda *a, **kw: (verdict, "not on main", None)):   # noqa: B023
                self.assertIsNone(self.q.arm_stamp_op(self.store, "fleet:" + verdict, "k", e, NOW, self.health), "held: no stamp")
                self.assertEqual(asked, [])
                self.assertTrue(self.q.after_holds("fleet:%s-own" % verdict, e, NOW))
                self.assertEqual(len(asked), 1, "the host that may claim it files one")
                asked.clear()

    def test_a_stored_open_pr_hold_stands_while_the_count_does_not_read(self):
        self.config("wip-limit", "3")
        e = self.entry(wip_step=True, wip_hold="held: tide has 9 open PRs (limit 3)")
        for count, want in ((None, (None, None)), (9, (None, None)), (2, (NOW, None))):
            with self.subTest(count), patch.object(self.q, "open_pr_count", lambda *a, **kw: (count, None)), \
                    patch.object(self.q, "_wip_seen_count", lambda *a: count):   # noqa: B023
                self.assertEqual(self.stamps(e), want)
        with patch.object(self.q, "open_pr_count", lambda *a, **kw: (None, None)), patch.object(self.q, "_wip_seen_count", lambda *a: None):
            self.assertEqual(self.stamps(self.entry(wip_step=True)), (NOW, None), "no hold stored: free, as the claim reads it")

    def test_a_retry_time_clears_it(self):
        self.open("*")
        e = self.entry(busy=NOW - 60 * MIN, shut=NOW - 20 * MIN, not_before=NOW + 1)
        self.assertEqual(self.ask(e)["fields"], NONE)
        self.assertEqual(self.stamps(self.entry(not_before=NOW)), (NOW, NOW), "the time come: it starts anew")

    def hand_back(self, key, code, start_held, cls="wait"):
        """An entry stamped 100 min ago, claimed by boxc through the queue's own put and claim, and handed back CODE as
        dispatch does (`refused --cls CLS --code CODE [--start-held]`)."""
        q, s = self.q, self.store
        with patch.object(q, "now", lambda: NOW - 1), patch.object(q, "records", lambda *a, **kw: []):
            s.do([{"op": "put", "key": key, "entry": self.entry(busy=NOW - 100 * MIN, id=key)}], "put")
            self.assertEqual(s.do([{"op": "claim", "key": key, "host": "boxc", "at": NOW - 5 * MIN, "job": "J"}], "claim"), ["claimed"])
            e = s.entries()[key]
            a = argparse.Namespace(why="lost", cls=cls, code=code, wait_s=0, host_failure=False, start_held=start_held, skip_hour=not start_held,
                                   refused_at=None, contended=False, job_id=e.get("job_id"), lease=e.get("lease_n"))
            s.do([q._refused_settle_op(a, key, e, "boxc", {"id": key})[0]], "refused")
            e = s.entries()[key]
        self.assertEqual((e["state"], q.step_attempts(e)[-1]["code"]), ("queued", code or "start-held"))
        return e

    def test_a_claim_that_started_nothing_keeps_it(self):
        for code, held in (("queue-contended", True), ("start-lock", True), (None, True), ("vendor-limit", False)):
            with self.subTest(code):
                e = self.hand_back("lost-%s" % code, code, held, "wait" if code else None)
                self.assertEqual(e["arm_busy_since"], NOW - 100 * MIN)
                self.assertIsNone(self.ask(e), "a start lost to the lock, or a spent plan's hourly hand-back")

    def test_a_host_with_room_changes_nothing(self):
        row = {"host": "boxd", "at": NOW, "headroom": {"room": True}, "slots": {"busy": 0, "cap": 2}, "runs": [], "claims": ["tide"], "claims_pinned": []}
        e = self.entry(busy=NOW - 60 * MIN, refused_by={"boxc": NOW - MIN})
        view = ({"boxd": row}, {}, {"rows": {}, "bad": set(), "unreadable": None}, self.q.features())
        with patch.object(self.q, "hosts_rows_cached", lambda: {"boxd": row}), patch.object(self.q, "_CLAIM_VIEW", [view]):
            self.assertTrue(self.q.taker_word(e, "boxd", row, NOW).startswith("has room"), "boxd idle beside it")
            self.assertIsNone(self.ask(e))

    def test_an_open_breaker_is_the_fleet_s_or_every_host_s(self):
        for hosts, state, until, shut in ((("*",), "open", NOW + 1, True), (("*",), "open", NOW, True), (("boxc", "boxd"), "open", NOW + 1, True),
                                          (("boxc", "boxd"), "open", NOW, True), (("boxc",), "open", NOW + 1, False), (("boxa",), "open", NOW + 1, False),
                                          (("boxc", "boxd"), "half", NOW + 1, False)):
            with self.subTest((hosts, state, until)):
                self.health = self.blame.new_state()
                for h in hosts:
                    self.open(h, state=state, until=until)
                self.assertEqual(self.stamps(self.entry(busy=NOW - MIN)), (NOW - MIN, NOW if shut else None))
        self.health = self.blame.new_state()
        self.open("*", arm="antigravity")
        self.assertEqual(self.stamps(self.entry()), (NOW, None), "another arm's is not its own")
        self.open("*")
        self.assertEqual(self.stamps(dict(self.entry(), job_id=None)), (NOW, None), "a breaker holds no entry off the ledger")

    def test_a_host_that_never_claims_leaves_the_arm_shut(self):
        self.open("boxc")
        self.assertEqual(self.stamps(self.entry()), (NOW, None))
        self.store.retirements = {"boxd": {"retired": True}}
        self.assertEqual(self.stamps(self.entry()), (NOW, NOW), "boxd is retired")
        self.store.retirements = {}
        self.config("queue-mode", "boxd:writes")
        self.assertEqual(self.stamps(self.entry()), (NOW, NOW), "boxd only writes")
        self.config("queue-mode", "boxc:writes\nboxd:writes")
        self.assertEqual(self.stamps(self.entry()), (NOW, None), "no host may take it: no breaker keeps it")

    def test_a_breaker_that_closes_clears_its_own_stamp_alone(self):
        self.open("*")
        e = self.entry(busy=NOW - 90 * MIN, shut=NOW - 20 * MIN)
        self.assertIsNone(self.ask(e))
        self.blame._h(self.health, "*", "arm:codex").update(state="closed")
        self.assertEqual(self.ask(e)["fields"], {"arm_busy_since": NOW - 90 * MIN, "arm_shut_since": None})

    def test_what_does_not_read_changes_nothing(self):
        q, e = self.q, self.entry(busy=NOW - 90 * MIN, shut=NOW - 20 * MIN)

        def torn(*a):
            raise q.Torn("the moves log did not read")
        with patch.object(q, "cached_ref_moves", torn):
            health = q.store_blame(self.store, entries={}, now_t=NOW)
        for x in (e, self.entry(), dict(e, not_before=NOW + 60)):
            self.assertIsNone(self.ask(x, health=health))
        self.assertNotIn("unread", q.store_blame(self.store, entries={}, now_t=NOW))
        with patch.object(q, "eligibility", lambda *a, **kw: q.UNREAD_WHY):
            self.assertIsNone(self.ask(e), "a registry that does not read: the breakers' stamp stands")
            self.assertEqual(self.stamps(self.entry()), (NOW, None), "  and the wait is still timed")
        with patch.object(q, "carry_judge_here", lambda: False):
            self.assertIsNone(self.ask(self.entry()), "the dispatch host's sweep alone")

    def test_a_pin_a_forced_word_and_a_started_arm_are_never_stamped(self):
        ran = dict(i=1, step=1, arm=GPT, host="boxc", cls="host", code="signal", outcome="failed", session="s1")
        self.open("*")
        for why, e in {
                "the owner's word": self.entry(GPT[:-1] + "1"),
                "a typed --harness": self.entry(args=["--needs", "codex", "--harness", "codex"]),
                "a typed vendor need": self.entry(arm_need=None),
                "another vendor's typed need": self.entry(needs=["agy", "codex"], args=["--needs", "agy,codex"]),
                "a typed host": self.entry(host="boxc", pin_kind="typed"),
                "a held worktree": self.entry(pinned_why="commits origin lacks"),
                "a live run": self.entry(running_on="boxc"),
                "an owed mark": self.entry(redraw_owed=GPT),
                "read stranded, redraw_op's": self.entry(stranded_since=NOW - 60),
                "a Claude arm": self.entry(OPUS),
                "no arm": dict(self.entry(), env={}),
                "a finish": self.entry(kind="finish"),
                "a requeued run": self.entry(requeued_from="boxc"),
                "a vendor retry": self.entry(vendor_retries=1),
                "its arm ran": self.entry(history=[ran]),
                "its arm ran before an unpark": self.entry(history=[ran], step_since=2)}.items():
            with self.subTest(why):
                self.assertIsNone(self.ask(e))
                self.assertEqual(self.ask(dict(e, arm_busy_since=NOW - MIN, arm_shut_since=NOW - MIN))["fields"], NONE, "  one stamped before is cleared")
        self.assertEqual(self.stamps(self.entry(history=[ran], step=2, step_since=2)), (NOW, NOW), "an earlier step's run is not this one's")
        self.config("draw-override", "claude")
        self.assertIsNone(self.ask(self.entry()), "under the draw-override the turn is redraw_op's")

    def test_a_claude_build_asks_neither_origin_nor_github(self):
        asked = lambda *a, **kw: self.fail("a hold asked for a build that is never timed")  # noqa: E731
        with patch.object(self.q, "wip_limit_hold", asked), patch.object(self.q, "after_holds", asked):
            self.assertIsNone(self.ask(self.entry(OPUS, after=[{"branch": "claude/laptop/2026-12-22-first"}])))

    def test_an_attempt_that_never_ran_its_arm(self):
        a = dict(i=1, step=1, arm=GPT, session="")
        for att, ran in ((dict(a, cls="wait", code="own-cap"), False), (dict(a, cls="arm", code="vendor-preflight"), False),
                         (dict(a, cls="wait", code="vendor-limit", session="s1"), False), (dict(a, cls="lost", code="reservation expired"), False),
                         (dict(a, cls="wait", code="vendor limit", session="s1"), True), (dict(a, cls="host", code="worktree"), False),
                         (dict(a, cls="host", code="signal", session="s1"), True), (dict(a, cls="unknown", code="x"), True)):
            with self.subTest(att["code"]):
                self.assertEqual(self.ask(self.entry(history=[att])) is None, ran)

    def test_the_queue_keeps_them_as_a_sweep_s_notes(self):
        q, s = self.q, self.store
        put = lambda e: s.do([{"op": "put", "key": "k", "entry": e}], "put")  # noqa: E731
        put(self.entry())
        lines = len(q.ref_moves(s, s.fetch()))
        self.open("*")
        op = self.ask(s.entries()["k"])
        self.assertEqual(s.do([op, op], "sweep"), ["set", "moved"], "the second finds other stamps than it read")
        self.assertEqual(len(q.ref_moves(s, s.fetch())), lines, "no line of the moves log")
        e = s.entries()["k"]
        self.assertEqual((e["arm_busy_since"], e["arm_shut_since"]), (NOW, NOW))
        self.assertIsNone(q.bad_args(e), "a shape a claim takes")
        put(self.entry(id="i2"))
        self.assertFalse(set(NONE) & set(s.entries()["k"]), "a re-put starts anew")
        ents = {"k": self.entry(busy=NOW - MIN, shut=NOW - MIN)}
        self.assertEqual(q.apply_op(ents, {"op": "claim", "key": "k", "host": "boxc", "at": NOW}), (True, "claimed"))
        self.assertEqual((ents["k"].get("arm_busy_since"), ents["k"].get("arm_shut_since")), (NOW - MIN, None), "a claim ends the breakers' alone")
        self.assertFalse(set(NONE) & (set(q.RESUME_COPY) | set(q.REPUT_FIELDS)), "in no copy list")

    def test_an_unpark_and_a_landing_drop_them(self):
        cur = self.entry(busy=NOW, shut=NOW, state="parked", park={"reason": "x"})
        self.q.ledger_restart(cur, False)
        self.assertFalse(set(NONE) & set(cur))
        cur = self.entry(busy=NOW, shut=NOW)
        self.q.ledger_to_finish(cur, {"by": "chain", "rule": "B"}, "a" * 40)
        self.assertFalse(set(NONE) & set(cur))

    def test_a_breaker_s_unpark_drops_them(self):
        """A park on host evidence that a breaker's trip takes back: the build waited on no arm while it was parked."""
        b, st = self.blame, self.blame.new_state(fleet=("boxc", "boxd"))
        lim, kind = self.q.queue_limits(), "build:codex"
        fail = lambda i, at: dict(i=i, step=1, arm=GPT, host="boxc", cls="host", code="worktree", session="", end=at)  # noqa: E731
        ents = {"k": self.entry(busy=NOW - 700 * MIN, shut=NOW - 650 * MIN, history=[fail(1, NOW - 600 * MIN)])}
        b._apply_park(ents["k"], NOW - 600 * MIN, "failed on every host that may take it", "host", "worktree", "sweep")
        ents.update({"o%d" % n: self.entry(id="o%d" % n, job_id="o%d" % n, history=[fail(1, NOW - n)]) for n in range(lim["trip"])})
        b._h(st, "boxc", kind)["ring"] += [("o%d" % n, "bad", "host", NOW - n) for n in range(lim["trip"])]
        self.assertTrue(b._trip_breaker(st, ents, "boxc", kind, NOW, lim, strike=True, eligible_fn=None, active_hosts=("boxc", "boxd", "boxa"), effects=b.new_effects()))
        self.assertEqual((ents["k"]["state"], "park" in ents["k"]), ("queued", False))
        self.assertFalse(set(NONE) & set(ents["k"]), "the sweep stamps its own time")
        self.assertEqual(self.stamps(ents["k"])[0], NOW)

    def test_the_listing_says_how_long(self):
        said = self.q.arm_waited_said
        self.assertIsNone(said(self.entry(), NOW))
        self.assertEqual(said(self.entry(busy=NOW - 45 * MIN), NOW), "on gpt-big 45 min without a start")
        self.assertEqual(said(self.entry(busy=NOW - 45 * MIN, shut=NOW - 30 * MIN), NOW), "on gpt-big 45 min without a start, its breakers open 30 min")
        self.assertEqual(said(self.entry(busy=NOW - 45 * MIN, redrawn_at=NOW - 5 * MIN), NOW), "on gpt-big 5 min without a start", "the arm before it waited the rest")
        self.assertEqual(said(self.entry(busy=NOW - 45 * MIN, freed_at=NOW - 5 * MIN), NOW), "on gpt-big 5 min without a start")
        self.assertEqual(said(self.entry(busy=NOW + 90), NOW), "on gpt-big 0 min without a start")
        for odd in (dict(busy=float("inf")), dict(busy=float("nan")), dict(busy=NOW, env="x"), dict(busy=NOW, env={"DISPATCH_ARM": "no word"})):
            self.assertIsNone(said(self.entry(**odd), NOW), odd)
        self.store.do([{"op": "put", "key": "said", "entry": self.entry(id="said", busy=NOW - 45 * MIN)}], "put")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), patch.object(self.q, "now", lambda: NOW), patch.object(self.q.Hosts, "rows", lambda *a: {}):
            self.assertEqual(self.q.main(["list"]), 0)
        self.assertEqual(out.getvalue().count(" · on gpt-big 45 min without a start · "), 1, out.getvalue())

    def test_the_listing_judges_the_entry_as_it_stands(self):
        """Between two sweeps the arm may have run, or been drawn again: the old stamps say nothing of either."""
        said, old = self.q.arm_waited_said, dict(busy=NOW - 90 * MIN, shut=NOW - 40 * MIN)
        cut = dict(i=1, step=1, arm=GPT, host="boxc", cls="unfinished", code="cut", outcome="unfinished", session="s1", end=NOW - MIN)
        self.assertIsNone(said(self.entry(history=[cut], **old), NOW), "its arm ran, and the cut run waits to go on")
        for word in (OPUS, GPT[:-1] + "1"):
            self.assertIsNone(said(self.entry(word, redrawn_at=NOW - 5 * MIN, **old), NOW), "a Claude arm, and the owner's own redraw")
        self.assertEqual(said(self.entry(redrawn_at=NOW - 5 * MIN, **old), NOW), "on gpt-big 5 min without a start", "the breakers were the old arm's")
        self.assertIsNone(said(self.entry(not_before=NOW + 60, **old), NOW), "a retry time ahead: held, not waiting on its arm")

    def test_the_sweep_s_claim_counts_the_open_prs_anew(self):
        q, seen = self.q, []

        def judged(*a):
            q._WIP_COUNTS["tide"] = (20, None)   # what no_room_guard's open-PR hold reads for a stamp
        self.store.do([{"op": "put", "key": "wip", "entry": self.entry(id="wip")}], "put")
        with patch.object(q, "arm_stamp_op", judged), patch.object(self.q.Hosts, "rows", lambda *a: {}):
            self.sweep(lambda *a, **kw: seen.append(dict(q._WIP_COUNTS)) or [])
        self.assertEqual(seen, [{}])

    def test_the_bounds_are_live_limits(self):
        for key, default in (("wharf-runs/redraw-shut", 1800), ("wharf-runs/redraw-busy", 7200)):
            self.assertEqual(self.q.queue_limit(key), default)
        self.config("redraw-busy", "900")
        self.assertEqual(self.q.queue_limit("wharf-runs/redraw-busy"), 900)


def row(takes=None, waits=None, busy=0, **kw):
    """A hosts row whose sampler said TAKES and WAITS (S34)."""
    words = {f: v for f, v in (("takes", takes), ("waits", waits)) if v is not None}
    return dict({"at": NOW, "slots": {"busy": busy, "cap": 2}, "runs": [], "claims": ["tide"], "claims_pinned": [],
                 "headroom": {"room": True}}, **words, **kw)


class Moves(Fixture):
    """S36. The Codex hosts are full, boxa would start an Antigravity build and laptop, the dispatch host, a Claude one."""

    def setUp(self):
        super().setUp()
        self.rows = {"boxc": row({}), "boxd": row({}), "boxa": row({"antigravity": "low"}), "laptop": row({"claude": "low"})}
        self.switches = {"rows": {}, "bad": set(), "unreadable": None}
        self.read_view = self.q.claim_view
        self.patch(self.q, "claim_view", lambda within=None: (self.rows, {}, self.switches, self.q.features()))

    def queued(self, *es):
        """ES put on the queue, each keyed by its id, and the queue's only entries; gone at the case's end, as a transfer drops them."""
        def clear():
            self.store.do([{"op": "remove", "key": k, "migration": e.get("id"), "transferred": True} for k, e in self.store.entries().items()], "gone")
        clear()
        self.addCleanup(clear)
        self.store.do([{"op": "put", "key": e["id"], "entry": e} for e in es], "put")

    def old(self, word=GPT, waited=130, **extra):
        return self.entry(word, busy=NOW - waited * MIN, **extra)

    def move(self, *es, ops=(), t=NOW, health=None, at=NOW):
        """The op, at AT, of a pass begun at T over ES, each keyed by its id."""
        for r in self.rows.values():
            r["at"] = t
        with patch.object(self.q, "now", lambda: at):
            return self.q.no_room_redraw_op(self.store, {e["id"]: e for e in es}, list(ops), t, health or self.health)

    def to(self, *es, **kw):
        op = self.move(*es, **kw)
        return op and op["drawn"]["to"]

    def errors(self):
        return [kw["why"] for name, kw in self.said if name == "redraw-error"]

    def test_each_bound(self):
        self.assertIsNone(self.move(self.old(waited=119)))
        op = self.move(self.old(waited=120))
        self.assertIn(op["drawn"]["to"], ("opus-high", "neon-high"))
        self.assertEqual((op["drawn"]["from"], op["drawn"]["cause"], op["firm"], op["age"]), ("gpt-big", "busy", True, 120 * MIN))
        self.assertEqual(op["why"], "gpt-big did not start it for 120 min (no host of its own says room): drawn again among the arms with room")
        self.rows["boxc"] = row({"codex": "low"})   # idle, as a broken arm's hosts are
        self.open("*")
        self.assertIsNone(self.move(self.entry(busy=NOW - 29 * MIN, shut=NOW - 29 * MIN)))
        op = self.move(self.entry(busy=NOW - 30 * MIN, shut=NOW - 30 * MIN))
        self.assertEqual((op["drawn"]["cause"], op["why"]), ("breakers", "gpt-big did not start it for 30 min (its breakers are open): "
                                                             "drawn again among the arms with room"))
        for f in ("freed_at", "redrawn_at"):
            self.assertIsNone(self.move(self.old(waited=600, **{f: NOW - 60 * MIN})), f)
            self.assertIsNotNone(self.move(self.old(waited=600, **{f: NOW - 120 * MIN})), f)

    def test_no_arm_with_room_leaves_the_draw(self):
        self.rows.update(boxa=row({}), laptop=row({"claude": "low"}, headroom={"room": False}))
        for pri in ("normal", "force"):
            self.assertIsNone(self.move(self.old(priority=pri)), pri)
        self.rows["laptop"] = row({"claude": "high"})
        self.assertIsNone(self.move(self.old()), "the slot it keeps for high work")
        self.assertEqual(self.to(self.old(priority="high")), "opus-high")
        self.rows["laptop"] = row({"claude": "low"}, waits="low")
        self.assertIsNone(self.move(self.old(priority="high")), "a waiter takes that slot first")
        self.assertEqual(self.errors(), [])

    def test_its_own_arm_s_room_defers_it_to_four_hours(self):
        """The row's words from S34's verb, for a host whose only waiting build is the entry: a start lost to the lock."""
        self.queued(self.old(id="only"))
        ask = lambda *a: subprocess.run([sys.executable, str(BIN / "dispatch-queue"), *a], env=dict(os.environ, DISPATCH_HOST="boxc"),  # noqa: E731
                                        stdin=subprocess.DEVNULL, capture_output=True, text=True, check=True).stdout
        ask("switch", "off", "otherbox", "--lane", "builds")   # a hosts ref to read, as any fleet's is
        out = ask("takes", "--cap", "2")
        said = json.loads(out)
        self.assertEqual((said["takes"]["codex"], said["waits"]), ("low", "normal"), out)
        self.rows["boxc"] = row(said["takes"], said["waits"])
        self.assertIsNone(self.move(self.old(waited=239)))
        op = self.move(self.old(waited=240))
        self.assertEqual(op["drawn"]["cause"], "busy")
        self.assertIn("for 240 min (a host of its own says room now)", op["why"])

    def test_an_idle_arm_with_its_breaker_open_is_never_drawn_into(self):
        self.rows["laptop"] = row({})
        self.assertEqual(self.to(self.old()), "neon-high")
        self.open("*", arm="antigravity")
        self.assertIsNone(self.move(self.old()))

    def test_one_move_a_pass(self):
        for ahead in ({"op": "set", "key": "o", "fields": {"env": {}}, "redraw": GPT, "owed": True}, {"op": "set", "key": "o", "fields": {"redrawn_at": NOW}}):
            self.assertIsNone(self.move(self.old(), ops=[ahead]), "an owed, a stranded or a no-carrier one ahead of it")
        self.assertIsNotNone(self.move(self.old(), ops=[{"op": "set", "key": "i1", "fields": {"by_seen": NOW}}]))
        self.assertIsNone(self.move(self.old(), ops=[{"op": "set", "key": "i1", "fields": NONE}]), "its stamps end in this pass")
        self.rows["boxa"] = row({})
        fresh = self.entry(OPUS, id="o", redrawn_at=NOW - 10 * MIN)
        self.assertIsNone(self.move(self.old(), fresh), "drawn there one sweep ago: the row may not show it yet")
        for gone in (dict(redrawn_at=NOW - 20 * MIN), dict(state="running")):
            self.assertEqual(self.to(self.old(), dict(fresh, **gone)), "opus-high", gone)

    def test_a_pass_longer_than_two_sweeps(self):
        self.rows["boxa"] = row({})
        op = self.move(self.old(), at=NOW + 15 * MIN)
        self.assertEqual((op["fields"]["redrawn_at"], op["age"]), (NOW + 15 * MIN, 130 * MIN), "dated when it is written")
        self.assertIsNone(self.move(self.old(), at=NOW + 39 * MIN), "rows two sweeps old by the clock say nothing")

    def test_the_rows_are_read_again_after_a_long_loop(self):
        q, e, clock, reads = self.q, self.old(), [NOW], []

        def after(minutes, own):
            """The word E moves to, asked MINUTES after the loop read the view; every host put its row again 1 min before."""
            self.rows["boxc"], clock[0] = row({"codex": "low"} if own else {}, at=NOW - 9 * MIN), NOW
            del reads[:]
            q._CLAIM_VIEW.clear()
            self.read_view()
            clock[0] = NOW + minutes * MIN
            for r in self.rows.values():
                r["at"] = clock[0] - MIN
            op = q.no_room_redraw_op(self.store, {"i1": e}, [], NOW, self.health)
            return op and op["drawn"]["to"], len(reads)
        self.addCleanup(q._CLAIM_VIEW.clear)
        with patch.object(q, "claim_view", self.read_view), patch.object(q, "now", lambda: clock[0]), \
                patch.object(q, "switch_fetch", lambda *a: reads.append(1) or "tip"), patch.object(q.Hosts, "switches_raw", lambda *a: {}), \
                patch.object(q, "switch_rows", lambda raw: ({}, set())), patch.object(q, "retirement_view", lambda **kw: {}), \
                patch.object(q.Hosts, "rows", lambda *a: json.loads(json.dumps(self.rows))):
            self.assertEqual([after(0, False)[1], after(25, False)[1]], [1, 2], "a view just read is not read again")
            self.assertIn(after(25, False)[0], ("neon-high", "opus-high"), "past two sweeps, by the rows as they are")
            self.assertIsNone(after(12, True)[0], "a host of its own arm whose first row went stale meanwhile")
            with patch.object(q, "switch_fetch", side_effect=[None, None]):
                self.assertIsNone(after(25, False)[0])
        self.assertEqual([kw["why"] for name, kw in self.said if name == "redraw-unread"], ["the hosts ref does not read"])

    def test_a_host_s_word_on_the_repo_holds_on_any_arm(self):
        self.rows["laptop"] = row({})
        said = lambda why: self.to(self.old(inelig_boxa=NOW, inelig_why_boxa=self.q.inelig_text(why)))  # noqa: E731
        with patch.object(self.q.sys, "platform", "linux"), patch.object(self.q, "gh_pushes", lambda r: True), \
                patch.object(self.q, "workflow_scope_said", lambda: "repo"):
            words = [self.q.code_need_refusal(n, "boxa", repo="tide") for n in (self.q.MACOS_NEED, self.q.WORKFLOW_NEED)]
        self.assertEqual([said(w) for w in words], [None, None], words)
        self.assertEqual(said("boxa lacks codex"), "neon-high", "a word on the arm it has")

    def test_the_first_in_rank_that_a_draw_moves(self):
        a, b, c = (self.old(id=i, priority=p, queued_at=NOW) for i, p in (("a", "normal"), ("b", "high"), ("c", "low")))
        self.assertEqual(self.move(c, a, b)["key"], "b")
        self.assertEqual(self.move(c, a, dict(b, brief_class="x", branch=BRANCH + "-none"))["key"], "a", "a brief that does not read")
        self.assertEqual(self.move(c, a, dict(b, repo=7), dict(a, id="d", queued_at="x", priority=["x"]))["key"], "a", "no shape of an entry")
        step = lambda primary, branch, **kw: self.fail("asked") if branch != BRANCH + "-torn" else 1 / 0  # noqa: E731
        with patch.object(self.coin, "step_arm", step), patch.object(self.q, "branch_brief_text", lambda *x: BRIEF):
            torn = dict(b, branch=BRANCH + "-torn", env={"DISPATCH_ARM": GPT})
            self.assertEqual(self.move(torn, a)["key"], "a", "one that raises")
        self.assertEqual(len(self.errors()), 1)

    def test_the_odds_and_the_brief(self):
        self.config("builder-odds", "gpt-big=1,neon-high=1")
        op = self.move(self.old())
        self.assertEqual((op["drawn"]["to"], op["fields"]["needs"], op["fields"]["arm_need"], op["fields"]["brief_class"]),
                         ("neon-high", ["agy"], "agy", "gpt-big"))
        self.config("builder-odds", "gpt-big=1")
        self.assertIsNone(self.move(self.old()), "no arm with room weighs anything")
        self.config("builder-odds", ODDS)
        for text in ("# Tide\n\nTier: architect\n", "# Tide\n\nno tier\n", "", None):
            with self.subTest(text), patch.object(self.q, "branch_brief_text", lambda *a: text):   # noqa: B023
                self.assertIsNone(self.move(self.old()))
        self.assertEqual(self.errors(), [])

    def test_a_principal_build_keeps_its_class(self):
        self.rows["boxa"] = row({})
        self.rows["boxc"] = row({"codex": "low"})
        e = self.old(NEON_X, brief_class="principal-worker")
        with patch.object(self.q, "branch_brief_text", lambda *a: "# Tide\n\n## Fix round 2026-12-23\n\nFix it.\n"):
            op = self.move(e)
        self.assertEqual((op["drawn"]["to"], op["fields"]["brief_class"]), ("opus-xhigh", "principal-worker"), "never Codex, idle beside it")

    def test_one_arm_per_step(self):
        for step, found, moves in (("", (None, None), True), ("", (None, "the hosts ref did not answer"), False), ("", ({"word": GPT}, None), False),
                                   ("redrawn:odds0", ({"word": GPT}, None), True)):
            with self.subTest((step, found)), patch.object(self.coin, "step_arm", lambda *a, **kw: found):   # noqa: B023
                e = self.old(env=dict({"DISPATCH_ARM": GPT}, **({"DISPATCH_ARM_STEP": step} if step else {})))
                self.assertEqual(self.move(e) is not None, moves)

    def test_an_unread_fix_key_is_said_inside_the_window_alone(self):
        self.patch(self.coin, "fix_unread", lambda *a: "the key does not read")
        self.assertIsNone(self.move(self.old()))
        self.assertEqual(self.errors(), ["the draw stands: the key does not read"])
        for name, says in (("rotation_window", (None, "the rotation ended")), ("fence_verdict", ("fenced", {}))):
            with self.subTest(name), patch.object(self.coin, name, lambda *a: says), patch.object(self.coin, "rotation_gate", lambda *a: ("fenced", {})):   # noqa: B023
                self.assertIsNone(self.move(self.old()))
        self.assertEqual(len(self.errors()), 1)

    def test_what_does_not_read_moves_nothing(self):
        e = self.old(waited=600)
        self.assertIsNone(self.move(e, health=dict(self.health, unread=True)))
        for name, says in (("carry_judge_here", False), ("claim_view", None), ("eligibility", self.q.UNREAD_WHY), ("wip_limit_hold", "held")):
            with self.subTest(name), patch.object(self.q, name, lambda *a, **kw: says):   # noqa: B023
                self.assertIsNone(self.move(e))
        self.switches["unreadable"] = "torn"
        self.assertIsNone(self.move(e))
        self.assertEqual(self.errors(), [])

    def test_this_host_s_own_fence_is_no_room(self):
        self.rows["boxa"] = row({})
        self.assertEqual(self.to(self.old()), "opus-high")
        self.config("queue-repos", "other")
        self.assertIsNone(self.move(self.old()), "its row says nothing of the repos it is fenced off")

    def test_the_moved_entry(self):
        q, s = self.q, self.store
        self.queued(self.old(shut=NOW - 10 * MIN, refused_by={"boxc": NOW - 5}, refused_until={"boxc": NOW + 5}, inelig_laptop=NOW, nohost_since=NOW,
                             owed_rounds=2))
        op = self.move(s.entries()["i1"])
        self.assertEqual(s.do([op, op], "sweep"), ["set", "moved"], "it holds the entry as read")
        e = s.entries()["i1"]
        self.assertIsNone(q.bad_args(e), "a shape a claim takes")
        self.assertEqual((e["env"]["DISPATCH_ARM"].split(":")[0], e["env"]["DISPATCH_ARM_STEP"], e["redrawn_from"], e["redrawn_at"]),
                         (op["drawn"]["to"], "new", GPT, NOW))
        self.assertFalse({"arm_busy_since", "arm_shut_since", "inelig_laptop", "nohost_since", "owed_rounds"} & set(e))
        self.assertFalse(e.get("refused_by") or e.get("refused_until"))
        lines = [m for m in q.ref_moves(s, s.fetch()) if m.get("drawn")]
        self.assertEqual([(m["drawn"], m["why"]) for m in lines], [(op["drawn"], op["why"])])
        for copy in (q.RESUME_COPY, q.REPUT_FIELDS):
            self.assertLessEqual({"env", "args", "needs", "arm_need", "brief_class"}, set(copy))
        a = self.coin.ARMS[[x[0] for x in self.coin.ARMS].index(op["drawn"]["to"])]
        name, coin, until, forced = e["env"]["DISPATCH_ARM"].split(":")
        ran = {"repo": "/x/tide", "branch": e["branch"], "model": a[1], "effort": a[2], "mode": "vendor", "session": "", "brief_class": e["brief_class"],
               "arm": {"name": name, "coin": coin, "until": until, "forced": int(forced), "model": a[1], "effort": a[2]}}
        back = q.entry_of_record(ran, "boxa", NOW)
        self.assertEqual([back["env"]["DISPATCH_ARM"]] + [back.get(f) for f in ("needs", "arm_need", "brief_class")],
                         [e["env"]["DISPATCH_ARM"]] + [e.get(f) for f in ("needs", "arm_need", "brief_class")], "the third copy, a run's record")
        self.assertIsNone(q.bad_args(back))

    def test_the_sweep_moves_one_and_never_keeps_it_for_later(self):
        q, s, real = self.q, self.store, self.q.Fleet.do
        self.patch(q, "now", lambda: NOW)
        self.queued(*(self.old(id=k, queued_at=NOW - n) for n, k in ((60, "m1"), (90, "m2"))))

        def down(st, ops, *a, **kw):
            if any(o.get("drawn") for o in ops):
                raise q.Unreachable("no answer")
            return real(st, ops, *a, **kw)
        self.sweep()   # writes that this host may not take a Codex build: an entry the pass wrote to is judged at the next
        moved = lambda: [k for k in ("m1", "m2") if s.entries()[k].get("redrawn_from")]  # noqa: E731
        self.assertEqual(moved(), [])
        with patch.object(q.Fleet, "do", down):
            self.sweep()
        self.assertEqual([(n, kw["key"]) for n, kw in self.said if n.endswith("-dropped")], [("arm-redraw-dropped", "fleet:m2")])
        self.assertEqual(s.ob_ops(), [], "nothing waits in the outbox")
        out = self.sweep()
        self.assertEqual(moved(), ["m2"], out)
        self.assertEqual(out.count("re-drew fleet:m2: %s unclaimed 130 min" % GPT), 1, out)
        self.assertEqual(", for any host" in out, s.entries()["m2"]["env"]["DISPATCH_ARM"].startswith("opus-high"), out)
        to = self.coin.arm_of(s.entries()["m2"]["env"]["DISPATCH_ARM"], shape=False)["name"]
        self.assertEqual(self.redraws("--cached"),
                         (0, "1 arm(s) that did not start their build drawn again in 14 days; busy 1; gpt-big to %s 1\n" % to))

    def redraws(self, *args):
        """(exit, stdout) of `dispatch-queue rotation redraws ARGS`; its stderr is kept as self.err."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = self.q.main(["rotation", "redraws", *args])
        self.err = err.getvalue()
        return rc, out.getvalue()

    def test_the_count_by_cause_and_by_arms(self):
        good = {"from": "gpt-big", "to": "opus-high", "cause": "busy"}
        # after the three, what no sweep wrote: no field, another shape, an arm or a cause that is not the coin's
        drawn = [good, dict(good, cause="breakers"), dict(good, to="neon-high"), None, "gpt-big", ["gpt-big"], {},
                 {"from": "gpt-big", "to": "opus-high"}, dict(good, to=["opus-high"]), dict(good, to=OPUS),
                 dict(good, **{"from": "a host's words"}), dict(good, cause="room"), dict(good, cause=1)]
        asked = []
        self.queued(self.old())
        self.patch(self.q, "now", lambda: NOW)
        self.patch(self.q, "ref_moves", lambda s, sha, since=0: asked.append(since) or [{}] + [{"drawn": d} for d in drawn])
        rc, out = self.redraws("--json")
        self.assertEqual((rc, json.loads(out)), (0, {"days": 14, "redraws": 3, "cause": {"breakers": 1, "busy": 2}, "offline": None,
                                                     "arms": {"gpt-big to neon-high": 1, "gpt-big to opus-high": 2}}))
        self.assertEqual(asked, [NOW - 14 * 86400])
        with patch.object(self.q.Fleet, "fetch", side_effect=self.q.Unreachable("no answer")):
            rc, out = self.redraws("--json")
        self.assertEqual((rc, json.loads(out)["redraws"], json.loads(out)["offline"]), (0, 3, "no answer"))
        self.assertIn("this host's last fetch", self.err)

    def test_a_log_that_does_not_read_is_no_zero(self):
        self.queued(self.old())
        with patch.object(self.q, "ref_moves", side_effect=self.q.Torn("the moves log does not list")):
            self.assertEqual(self.redraws("--json"), (4, ""))
        with patch.object(self.q.Fleet, "fetch", side_effect=self.q.Unreachable("no answer")), \
                patch.object(self.q.Fleet, "cached", lambda s: None):
            self.assertEqual(self.redraws(), (4, ""))
        with patch.object(self.q, "home", lambda: None):
            self.assertEqual(self.redraws(), (4, ""))
        self.assertIn("no queue home here", self.err)

    def test_a_replay_after_a_claim_changes_nothing(self):
        e = self.old()
        op, ents = self.move(e), {"i1": e}
        self.assertEqual(self.q.apply_op(ents, {"op": "claim", "key": "i1", "host": "boxc", "at": NOW}), (True, "claimed"))
        was = json.dumps(ents, sort_keys=True)
        self.assertEqual(self.q.apply_op(ents, op)[1], "moved")
        self.assertEqual(json.dumps(ents, sort_keys=True), was)


if __name__ == "__main__":
    unittest.main()
