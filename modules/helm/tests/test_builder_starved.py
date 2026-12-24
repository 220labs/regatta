#!/usr/bin/env python3
"""Builder starvation regressions, called under test_vendor_records.sh's fixture config."""
import datetime
import ast
import inspect
import json
import os
import subprocess
from pathlib import Path
import sys
import tempfile
import textwrap
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
import stalls
from stalls_builder import builder_facts, builder_private, builder_queue_facts, judge_builder


class BuilderStarved(unittest.TestCase):
    def setUp(self):
        self.bc = stalls._load_bin("buildercoin.py")
        self.names = [a[0] for a in self.bc.ARMS]
        self.now = 2000000000
        self.recent = self.now - 3600
        self.weights = [1] * len(self.names)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.logs = Path(self.tmp.name)
        registry = self.logs / "repos.json"
        registry.write_text(json.dumps({"repos": {"shop": {}, "other": {}, "sealed-project": {}}, "scopes": {
            "open": {"repos": ["shop"], "yard": "laptop"},
            "second": {"repos": ["other"], "yard": "buildbox"},
            "sealed": {"repos": ["sealed-project"], "confidential": True}}}))
        env = patch.dict(os.environ, CLAUDE_REPOS_JSON=str(registry))
        env.start()
        self.addCleanup(env.stop)
        stalls.helmlib._sheep_gate.confidential_roots.cache_clear()
        self.addCleanup(stalls.helmlib._sheep_gate.confidential_roots.cache_clear)
        self.assertFalse(stalls.helmlib.guard_unread())

    def config(self, key):
        return {"regatta/laptop": "laptop", "wharf-runs/queue-repo": "fixture"}.get(key)

    def facts(self, rows=(), entries=()):
        return builder_facts(self.logs, rows, self.names, entries, self.now, private=builder_private)

    def judge(self, local=None, peer=None, entries=(), gaps=(), fleet=((), None), notes=None, bad_queue=False, copies=None):
        views = {"laptop": {"builder": local or self.facts()}}
        if peer:
            views["buildbox-gpt"] = {"builder": peer}
        queue = SimpleNamespace(entries=lambda: entries)
        put = copies or {}

        def rows(branch, cached=False, copies=None):
            copies.update(put)
            return fleet
        with patch.object(self.bc, "rotation_window", return_value=(True, "active")), \
                patch.object(self.bc, "_read_odds", return_value=(self.weights, "", "")), \
                patch.object(stalls.helmlib._common(), "config_line", side_effect=self.config), \
                patch.object(self.bc, "fleet_rows", side_effect=rows):
            return judge_builder(lambda _: self.bc, stalls._stall, views, queue, self.now, [] if notes is None else notes,
                                 gaps=gaps, queue_unread=lambda _: bad_queue)

    def row(self, arm="argon-high", **fields):
        return dict({"arm": {"name": arm, "coin": self.names.index(arm)}, "repo": "shop",
                     "agent": self.bc.ARMS[self.names.index(arm)][3], "started": self.recent}, **fields)

    def test_four_days_of_refused_draws_and_latest_why(self):
        rows = [dict(self.row(end_reason="agy pre-flight: no room"), started=self.now - day * 86400 - 10)
                for day in range(4)]
        rows.append(self.row(ended=self.now - 5, end_reason="agy pre-flight: unknown limits"))
        cards = self.judge(local=self.facts(rows))
        self.assertEqual(len(cards), 1)
        card = cards[0]
        self.assertEqual((card["topic"], card["action"], card["last_why"]),
                         ("argon-high", "raise", "agy pre-flight: unknown limits"))
        self.assertIn("no turn started", stalls.title(card, self.now))
        self.assertEqual(card["key"], ["builder-starved", "argon-high"])

    def test_why_a_run_exists_is_no_refusal(self):
        exists = {"kind": "step", "ref": "S6 of docs/x.md", "by": "dispatch"}
        for end, want in (("codex pre-flight: limits unknown",) * 2, (None, "no pre-flight or refusal reason recorded")):
            cards = self.judge(local=self.facts([self.row("gpt-big", why=exists, end_reason=end)]))
            self.assertEqual([(c["arm"], c["last_why"]) for c in cards], [("gpt-big", want)])

    def test_a_guarded_repos_fallback_is_no_demand(self):
        arm = {"name": "opus-high", "coin": self.names.index("gpt-big"), "fallback": True}
        for repo, cards in (("shop", ["gpt-big"]), ("sealed-project", [])):
            self.assertEqual([c["arm"] for c in self.judge(local=self.facts([dict(self.row(repo=repo), arm=arm)]))], cards, repo)

    def test_every_arm_and_same_vendor_arms_are_distinct(self):
        cards = self.judge(local=self.facts([self.row(a) for a in self.names]))
        self.assertEqual({c["topic"] for c in cards}, set(self.names))
        peer = self.facts([self.row("gpt-mid", turns=1, turn_started_at=self.recent)])
        cards = self.judge(local=self.facts([self.row("gpt-big")]), peer=peer)
        self.assertEqual([c["topic"] for c in cards], ["gpt-big"])

    def test_started_turn_on_peer_clears_only_its_arm(self):
        local = self.facts([self.row()])
        self.assertEqual(self.judge(local, self.facts([self.row(turn_started_at=self.recent)])), [])
        codex = self.facts([self.row("gpt-big")])
        self.assertEqual(self.judge(codex, self.facts([self.row("gpt-big", turn_pid=123)])), [])
        self.assertEqual(self.judge(local, self.facts([dict(self.row(turn_started_at=self.recent), started=self.now - 86401)])), [])
        self.assertEqual(self.judge(local, self.facts([dict(self.row(turn_started_at=self.now - 86401), started=self.now - 86401)]))[0]["topic"], "argon-high")
        self.assertEqual(len(self.judge(local, self.facts([self.row(turns=1)]))), 1)
        self.assertEqual(self.judge(local=self.facts([self.row("opus-high", coin_row="started")])), [])

    def test_polling_antigravity_before_authenticated_init_keeps_the_card(self):
        source = (Path(__file__).resolve().parents[2] / "wharf-runs/bin/run-vendor").read_text()
        tree = ast.parse(source)
        state = self.row("neon-high", mode="vendor", turn_started_at=None, conversation=None)
        namespace = {"state": state, "state_lock": threading.RLock(), "save_state": lambda: None, "env": {},
                     "attempts": SimpleNamespace(confirm=lambda st: None),
                     "a": SimpleNamespace(cli="antigravity"), "time": SimpleNamespace(time=lambda: self.recent),
                     "v": SimpleNamespace(codex=SimpleNamespace(_pstart=lambda _: "fixture"))}
        for name in ("pid", "turn_began", "build_pid", "thread"):
            node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
            exec(textwrap.dedent(ast.get_source_segment(source, node)), namespace)
        self.assertEqual([c["arm"] for c in self.judge(local=self.facts([state]))], ["neon-high"])
        namespace["build_pid"](123)
        self.assertEqual(state["turn_pid"], 123)
        self.assertIsNone(state["turn_started_at"])
        self.assertEqual([c["arm"] for c in self.judge(peer=self.facts([state]))], ["neon-high"])
        namespace["thread"]("authenticated")
        self.assertEqual(namespace["env"], {"AGY_SESSION_ID": "authenticated"})   # the builder's checks name it as their launcher
        self.assertEqual(self.judge(peer=self.facts([state])), [])
        # A codex merge run's process (merge_turn calls `pid` alone) starts no turn; its build turn's does.
        state = self.row("gpt-big", mode="vendor", turns=0, merge_turns=1, turn_started_at=None)
        namespace.update(state=state, a=SimpleNamespace(cli="codex"))
        namespace["pid"](124)
        self.assertEqual([c["arm"] for c in self.judge(peer=self.facts([state]))], ["gpt-big"], "the merge run is going")
        state["turn_pid"] = None
        self.assertEqual([c["arm"] for c in self.judge(peer=self.facts([state]))], ["gpt-big"])
        namespace["build_pid"](125)
        self.assertEqual(self.judge(peer=self.facts([state])), [])

    def test_legacy_completed_turn_uses_completion_time_not_launch_time(self):
        for arm in ("gpt-big", "neon-high"):
            with self.subTest(arm=arm):
                demand = self.facts([self.row(arm)])
                row = self.row(arm, mode="vendor", started=self.now - 2 * 86400,
                               turn_pid=None, turns=1, completed_turn=1, last_builder_call=self.recent)
                self.assertNotIn("turn_started_at", row)
                self.assertEqual(self.facts([row])["turns"], {arm: self.recent})
                self.assertEqual(self.judge(demand, self.facts([row])), [])
                for changes in ({"completed_turn": 0}, {"completed_turn": True}, {"last_builder_call": None},
                                {"last_builder_call": self.now - 86401}, {"last_builder_call": self.now + 1}):
                    self.assertEqual([c["arm"] for c in self.judge(demand, self.facts([dict(row, **changes)]))], [arm])

    def test_zero_weight_no_draw_old_draw_and_future_draw_are_quiet(self):
        self.weights[2] = 0
        self.assertEqual(self.judge(local=self.facts([self.row()])), [])
        self.weights[2] = 1
        for rows in ([], [dict(self.row(), started=self.now - 86401)], [dict(self.row(), started=self.now + 1)]):
            self.assertEqual(self.judge(local=self.facts(rows)), [])

    def test_real_rotation_ts_and_fallback_coin(self):
        iso = datetime.datetime.fromtimestamp(self.recent, datetime.timezone.utc).isoformat()
        ledger = self.logs / "builder-rotation.jsonl"
        fallback = {"ts": iso, "coin": 2, "arm": "opus-high", "drawn": "argon-high", "fallback": True, "agent": "claude",
                    "never_started": False, "turns": 1}
        ledger.write_text("torn\n[]\n" + json.dumps(fallback) + "\n")
        self.assertEqual([c["topic"] for c in self.judge()], ["argon-high"])
        with ledger.open("a") as stream:
            stream.write(json.dumps({"ts": iso, "arm": "opus-high", "coin": 0, "never_started": True}) + "\n")
        self.assertEqual([c["topic"] for c in self.judge()], ["argon-high"])   # the fallback really ran Opus
        ledger.write_text(json.dumps(dict(fallback, arm="argon-high", agent="antigravity", fallback=False, turn_started_at=self.recent)) + "\n")
        self.assertEqual(self.judge(), [])
        ledger.write_text(json.dumps(dict(fallback, fallback=False, never_started=True)) + "\n")
        self.assertEqual(len(self.judge()), 1)

    def test_queue_draw_and_latest_refusal_are_not_turns(self):
        entry = {"kind": "build", "state": "running", "started": self.recent, "repo": "shop",
                 "queued_at": self.recent, "env": {"DISPATCH_ARM": "gpt-big:3:2099-01-01:0"},
                 "last_refusal": "codex pre-flight: limits unknown", "handed_back_at": {"buildbox-gpt": self.now - 10}}
        cards = self.judge(entries=[entry, entry])
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]["last_why"], entry["last_refusal"])
        self.assertEqual(self.judge(entries=[dict(entry, kind="finish")]), [])
        self.assertEqual(self.judge(peer=self.facts([self.row("gpt-big", turn_started_at=self.recent)]), entries=[entry]), [])

    def test_guarded_why_and_bad_rows(self):
        row = self.row(repo="/projects/transcripts", end_reason="private branch detail")
        facts = self.facts([row, [], {"arm": {}, "started": "bad"}])
        self.assertNotIn("private", json.dumps(facts))
        self.assertEqual(self.judge(local=facts)[0]["last_why"], "refusal in a guarded repo")
        code = inspect.getsource(builder_queue_facts) + "\n" + inspect.getsource(builder_facts)
        ns = {}
        exec(code, ns)
        self.assertEqual(ns["builder_facts"](None, [row], self.names, now=self.now, private=builder_private), facts)

    def test_replacement_and_redraw_of_aged_queue_entries(self):
        entry = {"kind": "build", "repo": "shop", "queued_at": self.now - 3 * 86400,
                 "env": {"DISPATCH_ARM": "gpt-big:3:2099-01-01:0"}, "last_refusal": "pre-flight refused"}
        for fields in ({"put_at": self.now - 60}, {"put_at": entry["queued_at"], "redrawn_at": self.now - 30}):
            with self.subTest(fields=fields):
                cards = self.judge(entries=[dict(entry, **fields)])
                self.assertEqual([c["arm"] for c in cards], ["gpt-big"])
                self.assertEqual(cards[0]["last_why"], entry["last_refusal"])

    def owner_redraw(self, entry, before=None):
        """The queue's own `redraw … gpt-mid` over ENTRY 30 s ago; the events it logged. BEFORE runs first (an attempt)."""
        q, events = stalls._load_bin("dispatch-queue"), []
        def apply(ops, message):
            entry.update(ops[0]["fields"])
            return ["set"]
        store = SimpleNamespace(offline=False, do=apply)
        with patch.object(q, "hold_mod", return_value=SimpleNamespace(park_why=lambda why, *a, **kw: why)), \
                patch.object(q, "coin_mod", return_value=self.bc), \
                patch.object(q, "caller_unattended", return_value=False), \
                patch.object(q, "caller_scopes", return_value=(set(), None)), \
                patch.object(q, "entry_by_qid", return_value=(store, "shop/build", entry)), \
                patch.object(q, "host_name", return_value="laptop"), \
                patch.object(q, "time", SimpleNamespace(time=lambda: self.now - 30)), \
                patch.object(q, "event", side_effect=lambda kind, **kw: events.append(dict(at=self.now - 30, event=kind, **kw))), \
                patch.object(q, "redraw_shape", side_effect=lambda qid, e, env, new, *a: ([], dict(env, DISPATCH_ARM=new), {})), \
                patch.object(self.bc, "has_road", return_value=True), \
                patch.object(self.bc, "read_odds", return_value=(self.weights, "")), \
                patch.object(self.bc, "rotation_window", return_value=(datetime.date(2099, 1, 1), "active")):
            if before:
                before(q)
            self.assertEqual(q.cmd_redraw(SimpleNamespace(qid="shop/build", arm="gpt-mid", why="use another arm", dry_run=False), {}), 0)
        return events

    def test_actual_queue_redraw_keeps_attempt_arm_and_refusal(self):
        old = "gpt-big:3:2099-01-01:0"
        entry = {"id": "entry", "job_id": "job", "kind": "build", "state": "queued", "repo": "shop",
                 "queued_at": self.recent, "claimed_at": self.recent, "env": {"DISPATCH_ARM": old},
                 "last_refusal": "gpt-big pre-flight: limits unknown", "args": [], "needs": ["codex"],
                 "handed_back_at": {"buildbox-gpt": self.now - 60}}
        events = self.owner_redraw(entry, lambda q: q._attempt(
            entry, {"why": entry["last_refusal"]}, "failed", "arm", "vendor-preflight", self.now - 60))
        self.assertEqual(entry["redrawn_from"], old)
        self.assertTrue(entry["env"]["DISPATCH_ARM"].startswith("gpt-mid:"))
        cards = {c["arm"]: c for c in self.judge(entries=[entry])}
        self.assertEqual(set(cards), {"gpt-big", "gpt-mid"})
        self.assertEqual(cards["gpt-big"]["last_why"], entry["last_refusal"])
        self.assertEqual(cards["gpt-mid"]["last_why"], "no pre-flight or refusal reason recorded")
        # The retained redraw word still identifies the refusal if older attempt history was trimmed.
        trimmed = self.judge(entries=[dict(entry, history=[])])
        self.assertEqual({c["arm"]: c["last_why"] for c in trimmed},
                         {arm: c["last_why"] for arm, c in cards.items()})
        # The event log is no demand source: it cannot say whether its entry may start, or is still there.
        self.assertEqual([e["event"] for e in events], ["owner-redraw"])
        (self.logs / "queue.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n")
        self.assertEqual(self.judge(), [])
        held = dict(entry, after=[{"branch": "claude/laptop/first"}], history=[])
        self.assertEqual(self.judge(entries=[held]), [], "a redraw keeps the entry's hold")

    def test_a_redraw_of_an_aged_entry_is_no_new_demand_for_the_replaced_arm(self):
        aged = self.now - 3 * 86400
        entry = {"id": "entry", "job_id": "job", "kind": "build", "state": "queued", "repo": "shop", "queued_at": aged,
                 "put_at": aged, "env": {"DISPATCH_ARM": "gpt-big:3:2099-01-01:0"}, "args": [], "needs": ["codex"]}
        self.assertEqual(self.judge(entries=[entry]), [])
        events = self.owner_redraw(entry)
        self.assertEqual(entry["redrawn_from"], "gpt-big:3:2099-01-01:0")
        (self.logs / "queue.jsonl").write_text("\n".join(json.dumps(e) for e in events) + "\n")
        facts = self.facts(entries=[entry])
        self.assertEqual(facts["draws"], {"gpt-mid": self.now - 30})
        self.assertEqual([c["arm"] for c in self.judge(facts, entries=[entry])], ["gpt-mid"])
        # The replaced arm's first demand still counts while it is inside the day, dated by the put and not the redraw.
        fresh = self.facts(entries=[dict(entry, queued_at=self.recent, put_at=self.recent)])
        self.assertEqual(fresh["draws"], {"gpt-big": self.recent, "gpt-mid": self.now - 30})

    def test_what_was_not_read_raises_no_card_and_is_said(self):
        entry = {"repo": "shop", "put_at": self.recent, "env": {"DISPATCH_ARM": "gpt-big:3:2099-01-01:0"}}
        torn = dict(self.facts(), unread=True)
        for name, how in (("peer", {"gaps": ["studio-gpt"]}), ("ledger", {"peer": torn}), ("queue", {"bad_queue": True}),
                          ("fleet", {"fleet": ([], "the hosts ref did not answer")})):
            with self.subTest(name):
                notes = []
                self.assertEqual(self.judge(entries=[entry], notes=notes, **how), [])
                self.assertIn("not read; not judged", " ".join(notes))
        notes = []
        self.assertEqual(self.judge(gaps=["studio-gpt"], notes=notes), [])
        self.assertEqual(notes, [], "no arm waits, so nothing is owed a word")

    def test_a_turn_on_a_host_no_ssh_reaches_counts(self):
        iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        entry = {"repo": "shop", "put_at": self.recent, "env": {"DISPATCH_ARM": "gpt-big:3:2099-01-01:0"}}
        row = {"ts": iso(self.recent), "host": "node-gpt", "arm": "gpt-big", "coin": 3, "fallback": False, "never_started": False}
        self.assertEqual(self.judge(entries=[entry], fleet=([row], None)), [])
        for other in (dict(row, never_started=True), dict(row, arm="opus-high", fallback=True), dict(row, ts=iso(self.now - 90000)),
                      dict(row, ts="torn"), dict(row, turn_started_at=None)):   # the last: refused, or a landing's review alone
            self.assertEqual([c["arm"] for c in self.judge(entries=[entry], fleet=([other], None))], ["gpt-big"], other)
        self.assertEqual(self.judge(entries=[entry], fleet=([dict(row, turn_started_at=self.recent)], None)), [])
        self.assertEqual(self.judge(entries=[entry], fleet=([dict(row, never_started=None)], None)), [], "a headless run's row")
        # A later step on the branch, on another arm, leaves this arm's turn in what its host ships.
        after = dict(row, ts=iso(self.now - 5), arm="opus-high", coin=0, repo="shop", branch="b")
        older = dict(row, ts=iso(self.now - 90000), repo="shop", branch="c")
        shipped = self.bc.step_rows([older, dict(row, repo="shop", branch="b"), after])
        self.assertEqual([r["arm"] for r in shipped], ["gpt-big", "gpt-big", "opus-high"])
        self.assertEqual(self.judge(entries=[entry], fleet=(shipped, None)), [])
        self.assertIn("turn_started_at", self.bc.SHIP_KEYS)
        # A vendor's row is written at its end: a run still going there is not judged, one on a host read here is.
        for host, cards in (("node-gpt", []), ("buildbox-gpt", ["gpt-big"]), ("buildbox-codex", ["gpt-big"])):
            notes, going = [], dict(entry, state="running", running_on=host)
            got = self.judge(peer=self.facts(), entries=[going], notes=notes)
            self.assertEqual([c["arm"] for c in got], cards, host)
            self.assertEqual(bool(notes), not cards)
        # A put over a run still live leaves its entry queued with `running_on` kept: that run is going too.
        self.assertEqual(self.judge(entries=[entry, dict(entry, state="queued", running_on="node-gpt")]), [])
        # The ref's turns count for the same 24 hours a peer's do.
        almost = dict(row, turn_started_at=self.now - 86100)
        self.assertEqual(self.judge(entries=[entry], fleet=([almost], None)), [])
        # A run whose turn began over a day ago, its row written at its end since, is no demand and no turn.
        tail = dict(row, ts=iso(self.now - 84600), turn_started_at=self.now - 87120)
        other = dict(entry, env={"DISPATCH_ARM": "neon-high:%d:2099-01-01:0" % self.names.index("neon-high")})
        self.assertEqual([c["arm"] for c in self.judge(entries=[other], fleet=([tail], None))], ["neon-high"])
        refused = dict(tail, turn_started_at=None)
        self.assertEqual([c["arm"] for c in self.judge(entries=[other], fleet=([refused], None))], ["neon-high"], "the ref tells turns alone")
        # A turn begun while this pass ran, or by a clock a little ahead, counts from the ref as it does from a peer.
        self.assertEqual(self.judge(entries=[entry], fleet=([dict(row, turn_started_at=self.now + 30)], None)), [])
        died = dict(entry, state="waiting", running_on="node-gpt")   # its rescue is owed, and its turn unknown
        self.assertEqual(self.judge(entries=[entry, died]), [])

    def test_a_run_ended_past_its_hosts_copy_is_not_judged(self):
        coin = "gpt-big:3:2099-01-01:0"
        ran = {"arm": coin, "host": "node-gpt", "session": "s", "at": self.now - 9000, "end": self.now - 7200,
               "cls": "wait", "code": "held", "why": "held: main red"}
        fresh, old = {"node-gpt": self.now - 60}, {"node-gpt": self.now - 72000}
        for name, change, copies, cards in (
                ("the host has no copy", {}, {"other": self.now}, []), ("its copy is older than the end", {}, old, []),
                ("a torn copy time", {}, {"node-gpt": "x"}, []), ("a copy put since shows no turn", {}, fresh, ["gpt-big"]),
                ("a run that died wrote no row", {"cls": "host", "code": "died"}, fresh, []),
                ("a pre-flight's hand-back never ran", {"code": "vendor-preflight"}, old, ["gpt-big"]),
                ("a refusal before any start", {"session": ""}, old, ["gpt-big"]),
                ("a reservation that expired", {"cls": "lost", "code": "lost"}, old, ["gpt-big"]),
                ("a run the queue calls never started", {"cls": "host", "code": "never-started"}, old, ["gpt-big"]),
                ("a run on a host read here", {"host": "laptop"}, {}, ["gpt-big"]),
                ("its Opus fallback's run", {"arm": "opus-high:3:2099-01-01:0"}, old, ["gpt-big"]),
                ("a run of over a day ago", {"at": self.now - 90000, "end": self.now - 87000}, old, ["gpt-big"])):
            with self.subTest(name):
                notes, entry = [], {"repo": "shop", "put_at": self.recent, "state": "queued", "env": {"DISPATCH_ARM": coin},
                                    "history": [dict(ran, **change)]}
                self.assertEqual([c["arm"] for c in self.judge(entries=[entry], copies=copies, notes=notes)], cards)
                self.assertEqual(notes, [] if cards else
                                 ["builder starvation: gpt-big had a run on node-gpt, its turn not read here; not judged"])

    def test_a_run_whose_own_row_is_on_the_ref_is_seen(self):
        """Its host puts the copy as the run ends, a moment before the queue records that end."""
        coin = "gpt-big:3:2099-01-01:0"
        ran = {"arm": coin, "host": "node-gpt", "session": "s", "at": self.now - 9000, "end": self.now - 7200, "code": "held"}
        entry = {"repo": "shop", "put_at": self.recent, "state": "queued", "env": {"DISPATCH_ARM": coin}, "history": [ran]}
        row = {"host": "node-gpt", "arm": "gpt-big", "coin": 3, "session": "s", "ts": "2033-05-18T00:00:00Z", "turn_started_at": None}
        for change, cards in (({}, ["gpt-big"]), ({"session": "other"}, []), ({"host": "elsewhere"}, []),
                              ({"turn_started_at": self.now - 8000}, [])):
            got = self.judge(entries=[entry], copies={"node-gpt": self.now - 7203}, fleet=([dict(row, **change)], None))
            self.assertEqual([c["arm"] for c in got], cards, change)

    def test_a_turn_that_stays_on_its_host_hides_no_open_one(self):
        day = datetime.date(2033, 5, 18)
        at = lambda h: "2033-05-18T%02d:00:00Z" % h
        row = {"primary": "/p/shop", "repo": "shop", "branch": "a", "never_started": False, "confidential": False}
        rows = [dict(row, ts=at(1), arm="gpt-big", coin=3, turn_started_at=1), dict(row, ts=at(2), arm="opus-high", coin=0)]
        rule = lambda p, reg: (p != "/p/fenced", "", {"confidential": p == "/p/sealed"})
        for name, hides, kept in (("a sealed scope's", {"primary": "/p/sealed"}, "confidential"), ("a fenced repo's", {"primary": "/p/fenced"}, "unsafe"),
                                  ("a row that says so", {"confidential": True}, "confidential"), ("a torn row", {"primary": None}, "unsafe")):
            newest = dict(row, ts=at(3), arm="gpt-big", coin=3, branch="b", turn_started_at=3, **hides)
            with self.subTest(name), patch.object(self.bc, "local_rows", return_value=rows + [newest]), \
                    patch.object(self.bc.common, "read_registry", return_value=({}, None)), \
                    patch.object(self.bc.common, "scope_rotates", rule), patch.object(self.bc.common, "repo_key", return_value="shop"):
                sent, why = self.bc.shippable(day)
                self.assertIsNone(why)
                self.assertEqual([(r["arm"], r["ts"]) for r in sent["rows"]], [("gpt-big", at(1)), ("opus-high", at(2))])
                self.assertEqual(sent["kept_here"][kept], 1)
                # its arm and turn time alone go, where newer than the open rows' own, and read as that arm's turn
                self.assertEqual(sent["kept_turns"], {"gpt-big": 3.0})
                answer = SimpleNamespace(returncode=0, stderr="", stdout=json.dumps({"hosts": {"node": dict(sent, rows=[])}}))
                with patch.object(self.bc, "_queue", return_value=answer):
                    self.assertEqual(self.bc.fleet_rows("", cached=True), ([{"host": "node", "arm": "gpt-big", "turn_started_at": 3.0}], None))
                    self.assertEqual(self.bc.fleet_rows("b", cached=True)[0], [], "no row of a branch's step")
        with patch.object(self.bc, "local_rows", return_value=[dict(rows[0], confidential=True, turn_started_at=None), dict(rows[0], turn_started_at=9), dict(rows[0], confidential=True)]), \
                patch.object(self.bc.common, "read_registry", return_value=({}, None)), \
                patch.object(self.bc.common, "scope_rotates", rule), patch.object(self.bc.common, "repo_key", return_value="shop"):
            self.assertEqual(self.bc.shippable(day)[0]["kept_turns"], {}, "a refused run is no turn, and an older turn says nothing new")
        # Held back on the branch itself, it leaves the older arm's turn, which no peer may read as the step's.
        with patch.object(self.bc, "local_rows", return_value=[rows[0], dict(rows[1], confidential=True)]), \
                patch.object(self.bc.common, "read_registry", return_value=({}, None)), \
                patch.object(self.bc.common, "scope_rotates", rule), patch.object(self.bc.common, "repo_key", return_value="shop"):
            sent = self.bc.shippable(day)[0]["rows"]
        self.assertEqual([(r["arm"], r["turn_started_at"], r.get("branch")) for r in sent], [("gpt-big", 1, None)])

    def test_the_row_shipped_for_an_arm_holds_its_newest_turn(self):
        iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        row = {"repo": "shop", "arm": "gpt-big", "coin": 3, "never_started": False}
        tail = dict(row, branch="a", ts=iso(self.now - 3600), turn_started_at=self.now - 90000)   # its last turn a day back
        later = dict(row, branch="b", ts=iso(self.now - 68400), turn_started_at=self.now - 72000)
        shipped = self.bc.step_rows([later, dict(row, branch="b", arm="opus-high", coin=0, ts=iso(self.now - 5)), tail])
        entry = {"repo": "shop", "put_at": self.recent, "env": {"DISPATCH_ARM": "gpt-big:3:2099-01-01:0"}}
        self.assertEqual(self.judge(entries=[entry], fleet=(shipped, None)), [])
        self.assertEqual([self.bc.turned_at(r) for r in ({}, {"ts": "torn"}, {"turn_started_at": "x"})], [0.0] * 3)

    def test_a_hosts_ref_never_fetched_here_is_unread(self):
        for out, want in (({"hosts": {}}, "fetched here yet"), ({"hosts": {"node": {"at": 7, "rows": []}}}, None)):
            r = SimpleNamespace(returncode=0, stdout=json.dumps(out), stderr="")
            with patch.object(self.bc, "_queue", return_value=r):
                copies = {}
                rows, why = self.bc.fleet_rows("", cached=True, copies=copies)
                self.assertEqual((rows, copies), ([], {} if want else {"node": 7}))
                self.assertIn(want, why) if want else self.assertIsNone(why)
                self.assertIsNone(self.bc.fleet_rows("")[1], "a fetch that answered an empty ref is an answer")

    def queue_mod(self, clone=True):
        """dispatch-queue on this case's own folder, its entry's repo cloned here or not."""
        q = self.bc.common.load_source("starved_queue_hold", Path(__file__).resolve().parents[2] / "wharf-runs/bin/dispatch-queue")
        repo = self.logs / ("shop" if clone else "nowhere")
        if clone:
            (repo / ".git").mkdir(parents=True, exist_ok=True)
        for name, stub in (("repo_path", lambda word: repo), ("qdir", lambda: self.logs / "queue")):
            p = patch.object(q, name, stub)
            p.start()
            self.addCleanup(p.stop)
        return q

    def test_a_sweeps_stamp_files_no_card_of_an_overdue_hold(self):
        entry = {"id": "x", "repo": "shop", "branch": "claude/laptop/second", "state": "queued", "put_at": self.now - 60 * 3600,
                 "queued_at": self.now - 60 * 3600, "after": [{"branch": "claude/laptop/first"}],
                 "env": {"DISPATCH_ARM": "opus-high:0:2099-01-01:0"}}
        for verdict, kind in (("waiting", "after-overdue"), ("gone", "after-gone")):
            with self.subTest(verdict):
                asked, cards = [], []
                landed = SimpleNamespace(judge=lambda *a, **kw: asked.append(1) or (verdict, "not on main", None))
                q = self.queue_mod()
                with patch.object(q, "vendor_no_row_op", return_value=None), patch.object(q, "landed_mod", return_value=landed), \
                        patch.object(q, "card", side_effect=lambda kind, *a, **kw: cards.append(kind)):
                    qid = "q:" + verdict
                    self.assertIsNone(q.redraw_op(qid, "k", entry, self.now))
                    self.assertIsNone(q.redraw_op(qid, "k", entry, self.now + 60))
                    self.assertEqual((cards, len(asked)), ([], 1), "judged once, and said by no host that only sweeps")
                    # A claimer's cached read is not quieted by it: it judges, files the card, and is then reused.
                    for _ in range(2):
                        self.assertTrue(q.after_holds(qid, entry, self.now + 120, cached=True))
                    self.assertEqual((cards, len(asked)), ([kind], 2))
                    away = self.queue_mod(clone=False)
                    # a cleared hold is stamped before any re-draw there too, so its wait starts at the clearing
                    vendor = dict(entry, env={"DISPATCH_ARM": "gpt-big:3:2099-01-01:0"})
                    with patch.object(away, "after_holds", return_value=None), patch.object(away, "wip_limit_hold", return_value=None), \
                            patch.object(away, "coin_mod", return_value=self.bc), patch.object(self.bc, "claude_override", return_value=True):
                        self.assertEqual(away.redraw_op(qid + "3", "k", vendor, self.now)["fields"], {"after_clear_at": self.now})
                        cleared = dict(vendor, after_clear_at=self.now - away.REDRAW_AGE)
                        self.assertIn("redrawn_at", away.redraw_op(qid + "3", "k", cleared, self.now)["fields"])
                    self.assertIsNone(away.redraw_op(qid + "2", "k", entry, self.now))
                    self.assertEqual(len(asked), 2, "no clone here: nothing read")

    def test_a_cleared_after_hold_is_stamped_whatever_the_arm(self):
        q = self.queue_mod()
        for word in ("gpt-big:3:2099-01-01:0", "opus-high:0:2099-01-01:0"):
            entry = {"id": "x", "repo": "shop", "branch": "claude/laptop/second", "state": "queued", "put_at": self.recent,
                     "after": [{"branch": "claude/laptop/first"}], "env": {"DISPATCH_ARM": word}}
            with patch.object(q, "vendor_no_row_op", return_value=None), patch.object(q, "vendor_stranded", return_value=False), \
                    patch.object(q, "after_holds", return_value="after claude/laptop/first: open") as holds:
                self.assertIsNone(q.redraw_op("q:k", "k", entry, self.now))
                holds.return_value = None
                op = q.redraw_op("q:k", "k", entry, self.now)
                self.assertEqual(op["fields"], {"after_clear_at": self.now}, word)
                self.assertEqual([c["arm"] for c in self.judge(entries=[dict(entry, **op["fields"])])], [word.split(":")[0]])
                self.assertIsNone(q.redraw_op("q:k", "k", dict(entry, **op["fields"]), self.now), "stamped once")

    def test_an_open_pr_hold_keeps_the_stamp_back(self):
        """The re-draw's wait starts at the last hold's release: a builder host gets its whole REDRAW_AGE from there."""
        q = self.queue_mod()
        entry = {"id": "x", "repo": "shop", "branch": "claude/laptop/second", "state": "queued", "put_at": self.now - 9 * 3600,
                 "after": [{"branch": "claude/laptop/first"}], "env": {"DISPATCH_ARM": "gpt-big:3:2099-01-01:0"}}
        with patch.object(q, "vendor_no_row_op", return_value=None), patch.object(q, "after_holds", return_value=None), \
                patch.object(q, "coin_mod", return_value=self.bc), patch.object(self.bc, "claude_override", return_value=True), \
                patch.object(q, "wip_limit_hold", return_value="held: shop has 9 open PRs (limit 5)") as hold:
            self.assertIsNone(q.redraw_op("q:k", "k", entry, self.now))
            hold.return_value = None
            released = self.now + 7200
            op = q.redraw_op("q:k", "k", entry, released)
            self.assertEqual(op["fields"], {"after_clear_at": released})
            entry.update(op["fields"])
            self.assertIsNone(q.redraw_op("q:k", "k", entry, released + 600))
            self.assertIn("redrawn_at", q.redraw_op("q:k", "k", entry, released + q.REDRAW_AGE)["fields"])

    def test_a_sweep_drops_an_open_pr_hold_that_ended(self):
        q = self.queue_mod()
        held = "held: shop has 9 open PRs (limit 5)"
        entry = {"id": "x", "repo": "shop", "state": "queued", "put_at": self.recent, "wip_step": True, "wip_hold": held,
                 "env": {"DISPATCH_ARM": "gpt-big:3:2099-01-01:0"}}
        with patch.object(q, "_wip_repo_root", return_value=self.logs / "shop"), patch.object(q, "wip_limit", return_value=5), \
                patch.object(q, "open_pr_count", return_value=(9, None)) as count:
            self.assertIsNone(q.wip_clear_op("k", entry), "still over the limit")
            count.return_value = (None, "gh exit 1")
            self.assertIsNone(q.wip_clear_op("k", entry), "a count that did not read ends no hold")
            count.return_value = (5, None)
            self.assertIsNone(q.wip_clear_op("k", dict(entry, wip_hold=None)))
            entries = {"k": dict(entry)}
            q.apply_op(entries, q.wip_clear_op("k", entry))
        self.assertNotIn("wip_hold", entries["k"])
        self.assertEqual(self.judge(entries=[entry]), [])
        self.assertEqual([c["arm"] for c in self.judge(entries=[entries["k"]])], ["gpt-big"])

    def test_an_entry_that_may_not_start_keeps_no_arm_waiting(self):
        big = "gpt-big:3:2099-01-01:0"
        entry = {"repo": "shop", "put_at": self.recent, "state": "queued", "env": {"DISPATCH_ARM": big}}
        behind = dict(entry, after=[{"branch": "claude/laptop/first"}])
        for held in (behind, dict(entry, running_on="buildbox"), dict(entry, not_before=self.now + 60), dict(entry, wip_hold="held: shop has 9 open PRs (limit 5)"), dict(entry, state="parked"), dict(entry, state="done"), dict(entry, state="ended")):
            self.assertEqual(self.judge(entries=[held]), [], held)
        for free in (entry, dict(entry, not_before=self.now - 60), dict(behind, after_clear_at=self.now - 5), dict(behind, state="running")):
            self.assertEqual([c["arm"] for c in self.judge(entries=[free])], ["gpt-big"], free)
        tried = {"arm": big, "at": self.recent, "end": self.now - 90, "why": "codex pre-flight: limits unknown"}
        self.assertEqual([c["last_why"] for c in self.judge(entries=[dict(entry, state="parked", history=[tried])])], [tried["why"]])

    def test_a_fallbacks_ending_is_no_refusal_of_the_arm(self):
        ran = {"arm": "opus-high:3:2099-01-01:0", "at": self.recent, "end": self.now - 90, "why": "its review loop ended cap"}
        cards = self.judge(entries=[{"repo": "shop", "state": "done", "last_refusal": ran["why"], "history": [ran]}])
        self.assertEqual([(c["arm"], c["last_why"]) for c in cards], [("gpt-big", "no pre-flight or refusal reason recorded")])
        # nor does its run record's ending replace the refusal the arm did get
        tried = {"arm": "gpt-big:3:2099-01-01:0", "at": self.recent, "end": self.now - 90, "why": "codex pre-flight: limits unknown"}
        record = dict(self.row("gpt-big", coin_row="started", ended=self.now - 5, end_reason="idle 10 min"),
                      arm={"name": "opus-high", "coin": 3, "fallback": True, "agent": "claude"})
        cards = self.judge(local=self.facts([record]), entries=[{"repo": "shop", "state": "done", "history": [tried]}])
        self.assertEqual([(c["arm"], c["last_why"]) for c in cards], [("gpt-big", tried["why"])])

    def test_a_hand_back_of_the_fallback_keeps_the_arms_own_refusal(self):
        big, opus = "gpt-big:3:2099-01-01:0", "opus-high:3:2099-01-01:0"
        tried = {"arm": big, "at": self.recent, "end": self.recent + 60, "why": "codex pre-flight: limits unknown"}
        entry = {"repo": "shop", "state": "queued", "put_at": self.recent, "env": {"DISPATCH_ARM": opus}, "redrawn_from": big,
                 "redrawn_at": self.recent + 120, "last_refusal": "OSError: launchctl bootstrap failed 5",
                 "handed_back_at": {"buildbox": self.now - 60}, "history": [tried]}
        why = lambda e: [(c["arm"], c["last_why"]) for c in self.judge(entries=[e])]
        self.assertEqual(why(entry), [("gpt-big", tried["why"])])
        drawn = dict(entry, redrawn_from=None, redrawn_at=None, history=[])   # drawn as the fallback from the start
        self.assertEqual(why(drawn), [("gpt-big", "no pre-flight or refusal reason recorded")])
        # A hand-back before the redraw, its attempt trimmed, is still the replaced arm's.
        early = dict(entry, last_refusal=tried["why"], handed_back_at={"buildbox": self.recent + 60}, history=[])
        self.assertEqual(why(early), [("gpt-big", tried["why"])])
        # and the fallback's own, before the owner's word back to the arm, is not
        back = dict(entry, env={"DISPATCH_ARM": big}, redrawn_from=opus, handed_back_at={"buildbox": self.recent + 60}, history=[])
        self.assertEqual(why(back), [("gpt-big", "no pre-flight or refusal reason recorded")])

    def test_a_turn_begun_while_the_pass_ran_counts(self):
        entry = {"repo": "shop", "put_at": self.recent, "env": {"DISPATCH_ARM": "gpt-big:3:2099-01-01:0"}}
        late = {"turns": {"gpt-big": self.now + 10}}
        self.assertEqual(self.judge(entries=[entry], peer=late), [])
        self.assertEqual(len(self.judge(entries=[entry], peer={"turns": {"gpt-big": self.now + 86400}})), 1)
        # a draw a peer recorded meanwhile hides neither the arm nor its reason
        redrawn = {"draws": {"gpt-big": self.now + 20}, "whys": {"gpt-big": [self.now + 20, "limits unknown", ["shop"]]}}
        self.assertEqual([c["last_why"] for c in self.judge(peer=redrawn)], ["limits unknown"])

    def test_an_arm_whose_provider_is_off_is_quiet(self):
        local = self.facts([self.row("gpt-big"), self.row("neon-high")])
        off = lambda ws: tuple(0 if self.bc.ARMS[i][3] == "codex" else w for i, w in enumerate(ws))
        with patch.object(self.bc, "build_weights", side_effect=off):
            self.assertEqual([c["arm"] for c in self.judge(local)], ["neon-high"])
        notes = []
        with patch.object(self.bc, "build_weights", side_effect=ValueError("torn table")):
            self.assertEqual(self.judge(local, notes=notes), [])
        self.assertIn("build providers do not read", " ".join(notes))

    def test_every_provider_off_is_the_owners_word_and_no_failed_read(self):
        notes = []
        with patch.object(self.bc, "build_weights", side_effect=self.bc.role_gate().GateOff("every weighted build provider is off")):
            self.assertEqual(self.judge(self.facts([self.row("gpt-big")]), notes=notes), [])
        self.assertEqual(notes, [])

    def test_an_arm_only_principal_briefs_draw_is_weighed(self):
        """The principal class rolls its own key, outside the base odds: its Neon starves unseen where they weigh it 0."""
        self.weights = [0] * len(self.names)
        local = self.facts([self.row("neon-xhigh"), self.row("gpt-big")])
        principal = tuple(int(n in self.bc.PRINCIPAL_ARMS) for n in self.names)
        for odds, cards in ((principal, ["neon-xhigh"]), ((0,) * len(self.names), [])):
            with patch.object(self.bc, "size_odds", return_value=(odds, "")):
                self.assertEqual([c["arm"] for c in self.judge(local)], cards)

    def test_unread_base_odds_leave_the_principal_arms_judged(self):
        notes, entries = [], [{"repo": "shop", "put_at": self.recent, "env": {"DISPATCH_ARM": "%s:%d:2099-01-01:0" % (n, self.names.index(n))}}
                              for n in ("neon-xhigh", "gpt-big")]
        principal = tuple(int(n in self.bc.PRINCIPAL_ARMS) for n in self.names)
        self.weights = None
        with patch.object(self.bc, "size_odds", return_value=(principal, "")):
            self.assertEqual([c["arm"] for c in self.judge(entries=entries, notes=notes)], ["neon-xhigh"])
        self.assertIn("only a principal brief's arms judged", " ".join(notes))

    def test_an_arm_only_bug_fixes_draw_is_weighed(self):
        local = self.facts([self.row("gpt-big"), self.row("neon-high")])
        self.weights = [int(n == "opus-high") for n in self.names]
        self.assertEqual(self.judge(local), [])
        fix = tuple(int(n == "gpt-big") for n in self.names)
        for odds, cards in (((fix, "", "", False), ["gpt-big"]), ((None, None, "unreadable", True), [])):
            with patch.object(self.bc, "fix_odds", return_value=odds):
                self.assertEqual([c["arm"] for c in self.judge(local)], cards)

    def test_a_guarded_repos_entry_is_no_demand_by_itself(self):
        tried = {"arm": "opus-xhigh:%d:2099-01-01:0" % self.names.index("opus-xhigh"), "at": self.recent, "end": self.now - 90}
        for repo, cards in (("sealed-project", []), ("shop", ["opus-xhigh"])):
            self.assertEqual([c["arm"] for c in self.judge(entries=[{"repo": repo, "state": "done", "history": [tried]}])], cards)

    def test_a_second_starvation_is_an_episode_of_its_own(self):
        import stalls_tick as st
        now, day = self.now, 86400
        self.now = now - 19 * day
        first = self.judge(self.facts([self.row("gpt-big", started=self.now - 60)]))[0]
        turn = self.row("gpt-big", started=now - 5 * day, turn_started_at=now - 5 * day)
        self.now = now
        rows = [turn, self.row("gpt-big", started=now - 60)]
        second, later = self.judge(self.facts(rows))[0], self.judge(self.facts(rows + [self.row("gpt-big", started=now - 5)]))[0]
        self.assertEqual(first["key"], second["key"])
        self.assertNotEqual(st.ident(first), st.ident(second))
        self.assertEqual(st.ident(second), st.ident(later), "one episode while the starvation lasts")
        mem = st.Memory([{"t": now - 19 * day, "action": "raise", **{k: first[k] for k in ("key", "key_kind", "run")}}])
        self.assertIsNone(mem.first_t(st.ident(second)))

    def test_the_alarm_owner_is_a_yard_and_the_dispatch_host_first(self):
        owner = lambda yards, **keys: self.owner_of(yards, {"regatta/laptop": "laptop", **{k.replace("_", "-"): v for k, v in keys.items()}})
        self.assertEqual(owner({"a-sealed-node", "studio"}, dispatch_host="Studio"), "studio")
        self.assertEqual(owner({"laptop", "studio"}, dispatch_host="elsewhere"), "laptop")
        self.assertEqual(owner({"b-node", "c-node"}, dispatch_host="elsewhere"), "b-node", "never the laptop that is no yard")
        self.assertEqual(owner(set()), "laptop")

    def owner_of(self, yards, keys):
        from stalls_builder import builder_owner
        look = lambda key: keys.get(key) or keys.get(key.partition("/")[2])
        with patch.object(stalls.helmlib, "yard_hosts", return_value=(yards, False)), \
                patch.object(stalls.helmlib._common(), "config_line", side_effect=look):
            return builder_owner()

    def test_a_redraw_that_brings_no_arm_in_renews_nothing(self):
        aged, big, opus = self.now - 3 * 86400, "gpt-big:3:2099-01-01:0", "opus-high:3:2099-01-01:0"
        entry = {"repo": "shop", "queued_at": aged, "put_at": aged, "redrawn_at": self.recent, "redrawn_from": big}
        for name, env in (("a fallback on the drawn coin", {"DISPATCH_ARM": opus}), ("an owed word put back", {"DISPATCH_ARM": big}),
                          ("a dead arm, none in its place", {})):
            with self.subTest(name):
                self.assertEqual(self.facts(entries=[dict(entry, env=env)])["draws"], {})
        rows = [{"at": self.recent, "event": "vendor-redraw", "key": "shop/build", "word": big, "to": opus},
                {"at": self.recent, "event": "arm-redraw", "key": "shop/build", "word": big, "road": "dead", "why": "no road"}]
        (self.logs / "queue.jsonl").write_text("\n".join(json.dumps(e) for e in rows) + "\n")
        self.assertEqual(self.facts()["draws"], {})
        # Another arm's fallback word is demand for that arm: only the coin it was drawn on says so.
        other = dict(entry, env={"DISPATCH_ARM": "opus-high:4:2099-01-01:1"})
        self.assertEqual(self.facts(entries=[other])["draws"], {"gpt-mid": self.recent})
        # The owner's word from the fallback back to the vendor's arm does bring it in, and a later put is the new arm's.
        back = dict(entry, redrawn_from=opus, env={"DISPATCH_ARM": big})
        self.assertEqual(self.facts(entries=[back])["draws"], {"gpt-big": self.recent})
        put = dict(entry, env={"DISPATCH_ARM": "gpt-mid:4:2099-01-01:1"}, put_at=self.now - 60)
        self.assertEqual(self.facts(entries=[put])["draws"], {"gpt-mid": self.now - 60})

    def test_queue_history_dates_and_refusals_stay_with_each_arm(self):
        entry = {"repo": "shop", "queued_at": self.now - 3 * 86400, "redrawn_at": self.recent,
                 "redrawn_from": "gpt-big:3:2099-01-01:0", "env": {"DISPATCH_ARM": "gpt-mid:4:2099-01-01:1"},
                 "last_refusal": "mid refusal", "history": [
                     {"arm": "gpt-mid:4:2099-01-01:1", "at": self.recent, "end": self.now - 5, "why": "mid refusal"},
                     {"arm": "gpt-big:3:2099-01-01:0", "at": self.recent, "end": self.now - 10, "why": "big refusal"},
                     {"arm": "carbon-high:5:2099-01-01:0", "at": self.now - 86401, "end": self.now - 86401},
                     {"arm": "neon-high:6:2099-01-01:0", "at": self.now + 1, "end": self.now + 1}, None]}
        # Build arm words from the real table; fixture coin indices are not tied to the current lineup.
        for h in entry["history"]:
            if isinstance(h, dict):
                name = h["arm"].split(":")[0]
                h["arm"] = "%s:%d:2099-01-01:0" % (name, self.names.index(name))
        cards = {c["arm"]: c for c in self.judge(entries=[entry])}
        self.assertEqual(set(cards), {"gpt-big", "gpt-mid"})
        self.assertEqual(cards["gpt-big"]["last_why"], "big refusal")
        self.assertEqual(cards["gpt-mid"]["last_why"], "mid refusal")
        entry.update(repo="sealed-project")
        self.assertNotIn("big refusal", json.dumps(self.facts(entries=[entry])))
        self.assertNotIn("mid refusal", json.dumps(self.facts(entries=[entry])))
        # History remains evidence even if the current arm was cleared; attempts prove no turn.
        entry.update(env={}, redrawn_from=None, redrawn_at=None)
        facts = self.facts(entries=[entry])
        self.assertEqual(set(facts["draws"]), {"gpt-big", "gpt-mid"})
        self.assertFalse(facts["turns"])

    def test_confidential_scope_and_unread_policy_redact_local_and_peer_reasons(self):
        self.assertTrue(stalls.helmlib.guarded("sealed-project"))
        self.assertTrue(stalls.helmlib.board_strips())
        row = self.row(repo="sealed-project", end_reason="confidential branch detail")
        summary = self.facts([row])
        self.assertNotIn("confidential branch detail", json.dumps(summary))
        unsafe_peer = {"draws": {"argon-high": self.recent}, "whys": {
            "argon-high": [self.recent, "confidential branch detail", ["sealed-project"]]}}
        for cards in (self.judge(local=summary), self.judge(peer=unsafe_peer)):
            self.assertNotIn("confidential branch detail", json.dumps(cards))
            import leaselib
            import stalls_tick as st
            cards[0]["title"] = stalls.title(cards[0], self.now)
            with patch.object(st.helmlib, "host", return_value="laptop"), patch.object(leaselib, "leases", return_value=[]):
                wanted, _ = st.wanted({"hosts": ["laptop"]}, [(cards[0], {"action": "raise"}, True)],
                                      st.Memory([]), self.now, fetch=False)
            self.assertNotIn("confidential branch detail", json.dumps(wanted))
        open_summary = self.facts([self.row(end_reason="public pre-flight detail")])
        with patch.object(stalls.helmlib, "guard_unread", return_value=True):
            self.assertNotIn("public pre-flight detail", json.dumps(self.judge(peer=open_summary)))
            self.assertNotIn("public pre-flight detail", json.dumps(self.facts([self.row(end_reason="public pre-flight detail")])))
        legacy_peer = {"draws": {"argon-high": self.recent}, "whys": {"argon-high": [self.recent, "unlabelled detail"]}}
        self.assertNotIn("unlabelled detail", json.dumps(self.judge(peer=legacy_peer)))

    def test_actual_peer_probe_redacts_confidential_scope_before_summarizing(self):
        runs = self.logs / "Library/Logs/claude-weekly/run-seed-runs"
        runs.mkdir(parents=True)
        row = self.row(repo="sealed-project", end_reason="confidential branch detail", started=int(datetime.datetime.now().timestamp()))
        (runs / "refused.json").write_text(json.dumps(row))
        public = self.row("gpt-big", end_reason="public pre-flight detail", started=row["started"])
        (runs / "public.json").write_text(json.dumps(public))
        event = {"at": row["started"], "event": "owner-redraw", "key": "shop/build",
                 "word": "gpt-big:3:2099-01-01:0", "to": "gpt-mid:4:2099-01-01:1"}
        (runs.parent / "queue.jsonl").write_text(json.dumps(event) + "\n")
        source = stalls.probe_source(stalls._load_bin("dispatch-rc"))
        result = subprocess.run([sys.executable, "-c", source, "[]"],
                                env=dict(os.environ, HOME=str(self.logs)), capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        summary = json.loads(result.stdout)["builder"]
        self.assertIn("argon-high", summary["whys"])
        self.assertNotIn("confidential branch detail", json.dumps(summary))
        self.assertEqual(summary["whys"]["gpt-big"][1], "public pre-flight detail")
        self.assertNotIn("gpt-mid", summary["draws"], "the queue's event log is no demand")
        # a peer whose helmlib does not even parse loses its reasons, never its whole probe
        torn = self.logs / "torn.py"
        torn.write_text("def (\n")
        broken = source.replace('builder_rc.common.tool("helmlib.py")', repr(str(torn)))
        self.assertNotEqual(broken, source)
        result = subprocess.run([sys.executable, "-c", broken, "[]"],
                                env=dict(os.environ, HOME=str(self.logs)), capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("public pre-flight detail", json.dumps(json.loads(result.stdout)["builder"]))

    def test_prelaunch_vendor_refusal_is_no_turn_in_either_summary(self):
        row = self.row("gpt-big", mode="vendor", turns=1, turn_started_at=None)
        self.assertFalse(self.facts([row])["turns"])
        iso = datetime.datetime.fromtimestamp(self.recent, datetime.timezone.utc).isoformat()
        ledger = dict(row, ts=iso, arm="gpt-big", coin=3, never_started=False)
        (self.logs / "builder-rotation.jsonl").write_text(json.dumps(ledger) + "\n")
        self.assertFalse(self.facts()["turns"])
        self.assertEqual([c["arm"] for c in self.judge()], ["gpt-big"])
        ledger["turn_started_at"] = self.recent
        (self.logs / "builder-rotation.jsonl").write_text(json.dumps(ledger) + "\n")
        self.assertEqual(self.judge(), [])

    def test_two_yards_share_one_alarm_owner_key_and_notification(self):
        import leaselib
        import stalls_tick as st
        facts = self.facts([self.row("gpt-big")])
        left, right = self.judge(local=facts), self.judge(local=facts)
        self.assertEqual(left[0]["key"], right[0]["key"])
        self.assertEqual(left[0]["host"], right[0]["host"])
        notifications = []
        for host, cards in (("laptop", left), ("buildbox", right)):
            cards[0]["title"] = stalls.title(cards[0], self.now)
            res = {"hosts": ["laptop", "buildbox"], "stalls": cards, "unsure": [], "self_judging": []}
            with patch.object(st.helmlib, "host", return_value=host), patch.object(leaselib, "leases", return_value=[]):
                elsewhere = st.acted_elsewhere(res)
                wanted, _ = st.wanted(res, [(c, {"action": "raise"}, True) for c in cards if c["host"] not in elsewhere],
                                      st.Memory([]), self.now, fetch=False)
                notifications.extend(wanted)
        self.assertEqual(len(notifications), 1)

    def test_disabled_or_unread_odds_and_missing_peer_tool(self):
        notes = []
        with patch.object(self.bc, "rotation_window", return_value=(None, "builder rotation off: it ended yesterday")):
            self.assertEqual(judge_builder(lambda _: self.bc, stalls._stall, {}, None, self.now, notes), [])
        with patch.object(self.bc, "rotation_window", return_value=(True, "")), \
                patch.object(self.bc, "_read_odds", return_value=(None, None, "unread")):
            self.assertEqual(judge_builder(lambda _: self.bc, stalls._stall, {}, None, self.now, notes), [])
        self.assertTrue(notes)
        self.assertEqual(judge_builder(lambda _: None, stalls._stall, {}, None, self.now, notes), [])

    def test_builder_notifications_have_their_own_read_source(self):
        import leaselib
        import stalls_tick as st
        card = self.judge(local=self.facts([self.row()]))[0]
        card["title"] = stalls.title(card, self.now)
        with patch.object(st, "yard_here", return_value=True), \
                patch.object(st.helmlib, "host", return_value="laptop"), \
                patch.object(leaselib, "leases", return_value=[]):
            wanted, _ = st.wanted({"hosts": ["laptop"]}, [(card, {"action": "raise"}, True)], st.Memory([]), self.now, fetch=False)
        self.assertEqual([w["src"] for w in wanted.values()], ["builders"])

    def test_an_unread_builder_source_keeps_an_existing_notification(self):
        import stalls_tick as st
        import stucklib
        import surfaces
        prev = {"ekey": "builder", "t": 1, "state": "open", "src": "builders", "yard": "laptop",
                "kind": "stall", "class": "S6", "key_kind": "builder-starved", "key": ["builder-starved", "gpt-big"]}
        with patch.object(st.helmlib, "host", return_value="laptop"), \
                patch.object(st, "wanted", return_value=({}, {"ships": True, "plans": set()})), \
                patch.object(st, "read_escalations", return_value=[prev]), \
                patch.object(st, "read_seen", return_value={"builder": [1, 1, False]}), \
                patch.object(st, "read_rungs", return_value={}), \
                patch.object(stucklib, "reconcile", return_value=({}, set(), set())), \
                patch.object(surfaces, "snapshot", return_value="{}"), \
                patch.object(surfaces, "notify_unreadable", return_value="fixture disabled"):
            held = st._escalate({"hosts": ["laptop"], "unread": {"builders": True}}, [], st.Memory([]), self.now, dry=True)
            cleared = st._escalate({"hosts": ["laptop"]}, [], st.Memory([]), self.now, dry=True)
        self.assertFalse(any("would close" in line for line in held), held)
        self.assertTrue(any("would close" in line for line in cleared), cleared)


if __name__ == "__main__":
    unittest.main()
