#!/usr/bin/env python3
"""A redo takes its step's place in line (ship-order S2, docs/ship-order-2026-12-29.md): what a brief's or a doc head's
`Replaces:` line gives the redo's ship, and the hand road, `ship-order from`. On test_queue_tips.py's fixture. Run by
test_rank.sh. No launchd or network; every name is synthetic."""
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import test_queue_tips as tips  # noqa: E402

OLD, NEW, THIRD = ("docs/%s-2026-12-01.md" % n for n in ("tide", "tide-redo", "tide-redo-2"))
DAY = 86400
WHOLE = "Task: build it.\nSteps: S1 of %s\nShip: %s S1 (queued whole)\n"
NOW = int(time.time())


class _ShipBase(unittest.TestCase):
    _class_cleanups: list = []   # its own: before Python 3.11 every class shares TestCase's, and the first one done empties it

    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        cls._class_cleanups = []

    @classmethod
    def setUpClass(cls):
        if not hasattr(_ShipBase, "_ready"):
            tips.Tips.setUpClass.__func__(_ShipBase)
            _ShipBase._ready = True
        cls.t, cls.env, cls.q, cls.qb = _ShipBase.t, _ShipBase.env, _ShipBase.q, _ShipBase.qb

    @classmethod
    def tearDownClass(cls):
        pass

    git, commit = tips.Tips.git, tips.Tips.commit

    def setUp(self):
        tips.Tips.setUp(self)
        self.ids = self.lib("shipid")

    def lib(self, name):
        return self.q.common.load_source("from_" + name, str(Path(self.qb).parent / (name + ".py")))

    def run_queue(self, *args, at=0, env=None):
        base = {k: v for k, v in self.env[tips.A].items() if not k.startswith("DISPATCH_SHIP")}
        return subprocess.run([sys.executable, self.qb, *args], capture_output=True, text=True, cwd=str(self.repo),
                              env=dict(base, DISPATCH_QUEUE_NOW=str(NOW + at), **(env or {})), check=False)

    def put(self, topic, text, days, env=None):
        """TOPIC's branch with the brief TEXT, its build put DAYS days ago. Returns (the branch, what the put said of links)."""
        b, wt = "claude/laptop/2026-12-23-" + topic, self.t / tips.A / ("wt-%s-%s" % (self.name, topic))
        if not wt.exists():
            self.git(self.repo, "worktree", "add", "-q", "-b", b, str(wt), "main")
            p = wt / "docs/handoff" / ("2026-12-23-%s.md" % topic)
            p.parent.mkdir(parents=True)
            p.write_text(text)
            self.git(wt, "add", "docs")
            self.git(wt, "commit", "-qm", "brief")
            self.git(wt, "push", "-q", "origin", b)
        r = self.run_queue("enqueue", "--repo", str(self.repo), "--branch", b, "--cap", "3", "--launchctl",
                           str(self.t / "launchctl"), "--prefix", "org.example.claude", at=int(-days * DAY), env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return b, [x for x in r.stderr.splitlines() if "Replaces" in x]

    def by_hand(self, new, of, *more):
        return self.run_queue("ship-order", "from", "--repo", str(self.repo), *(("--branch", new) if new.startswith("claude/") else ("--doc", new)),
                              "--of", of, *more)

    def store(self):
        self.q._FRESH.clear()
        self.q._DOWN.clear()
        s = self.q.Fleet(str(self.t / "queue.git"))
        entries = s.entries()
        return s, entries, json.loads(s.ships[1] or b"{}")

    def doc(self, rel):
        return self.ids.ship_id(self.name, doc=rel)

    def job(self, branch):
        return self.ids.ship_id(self.name, branch=branch)

    def ago(self, sid):
        """How many days ago the store has ship SID begin."""
        return (NOW - self.store()[2]["born"][sid]) / DAY

    def order(self):
        """The queued topics, the first to run first."""
        return [e["topic"] for e in sorted(self.store()[1].values(), key=self.q.rank)]

    def quietly(self, topic, days, env=None):
        """The same put again says nothing more of its links."""
        self.assertEqual(self.put(topic, "", days, env)[1], [])

    def leave(self, *branches):
        """The entries of BRANCHES leave the store, as a landing's or a cancelled one's do."""
        s, entries, _ = self.store()
        s.do([{"op": "remove", "key": k, "cond": {"id": e["id"]}} for k, e in entries.items() if e["branch"] in branches], "cancelled")
        self.assertFalse({e["branch"] for e in self.store()[1].values()} & set(branches))

    # ---- the redo's own design ----


class ShipFrom(_ShipBase):
    def test_a_redos_design_stands_where_its_step_did(self):
        old, _ = self.put("step", WHOLE % (OLD, OLD), 6)
        self.put("other", "Task: other work.\n", 3)
        redo, said = self.put("step-redo", "Replaces: `%s`\nTask: design it again.\n" % old, 0)
        self.assertEqual(self.order(), ["step", "step-redo", "other"])
        self.assertEqual(self.ago(self.job(redo)), 6)
        self.assertEqual(len(said), 1)
        self.assertIn("Replaces %s: its ship stands in line since" % old, said[0])
        self.quietly("step-redo", 0)

    def test_a_step_stands_where_its_doc_does(self):
        """The doc began days before the step that parked was put: the redo takes the doc's start, the step's own entry gone too."""
        self.put("first", WHOLE % (OLD, OLD), 6)
        old, _ = self.put("step", (WHOLE % (OLD, OLD)).replace("S1", "S2"), 2)
        redo, _ = self.put("step-redo", "Replaces: %s\nTask: design it again.\n" % old, 0)
        self.assertEqual(self.ago(self.job(redo)), 6)
        s, entries, _ = self.store()
        s.do([{"op": "remove", "key": k, "cond": {"id": e["id"]}} for k, e in entries.items()], "cancelled")
        self.assertEqual(self.ago(self.doc(OLD)), 6, "the doc's start outlives its entries")
        again, _ = self.put("step-redo-2", "Replaces: %s\nTask: design it again.\n" % old, 0)
        self.assertEqual(self.ago(self.job(again)), 6)

    def test_a_step_whose_brief_names_no_doc_stands_by_its_entry(self):
        self.put("first", WHOLE % (OLD, OLD), 6)
        old, _ = self.put("step", "Task: build it.\n", 2, {"DISPATCH_SHIP_STEP": "claude/laptop/2026-12-23-step S2 " + OLD})
        redo, _ = self.put("step-redo", "Replaces: %s\nTask: design it again.\n" % old, 0)
        self.assertEqual(self.ago(self.job(redo)), 6)

    def test_a_branch_of_no_doc_gives_its_own_start(self):
        old, _ = self.put("fix", "Task: a fix.\n", 4)
        redo, _ = self.put("fix-redo", "Replaces: %s\nTask: the fix again.\n" % old, 1)
        self.assertEqual(self.ago(self.job(redo)), 4)

    # ---- an origin that left the queue: the moves log's word ----
    def unref(self, branch):
        """BRANCH in no ref, here or on origin."""
        for repo, ref in ((self.repo, "heads/"), (self.repo, "remotes/origin/"), (self.origin, "heads/")):
            self.git(repo, "update-ref", "-d", "refs/" + ref + branch)

    def links(self, sid):
        """The moves log's link lines of ship SID."""
        s, _, _ = self.store()
        return [x for x in self.q.ref_moves(s, s.cached()) if x["move"] in ("ship-from", "ship-drop") and x["subject"] == sid]

    def test_an_origin_of_no_doc_that_left_the_queue(self):
        old, _ = self.put("fix", "Task: a fix.\n", 9)
        self.leave(old)
        self.put("other", "Task: other work.\n", 3)
        redo, said = self.put("fix-redo", "Replaces: %s\nTask: the fix again.\n" % old, 1)
        self.assertEqual((self.ago(self.job(redo)), len(said)), (9, 1))
        self.assertIn("stands in line since", said[0])
        self.put("later", "Task: more.\n", 0)
        self.assertEqual((self.ago(self.job(redo)), self.order()[0], len(self.links(self.job(redo)))), (9, "fix-redo", 1), "and every later round")
        self.assertNotIn(self.job(old), self.store()[2]["born"])

    def test_an_origin_that_was_a_docs_step_and_is_in_no_ref(self):
        """No brief names its doc: the log's lines of the branch do."""
        self.put("first", WHOLE % (OLD, OLD), 6)
        old, _ = self.put("step", (WHOLE % (OLD, OLD)).replace("S1", "S2"), 2)
        self.leave(old)
        self.unref(old)
        redo, said = self.put("step-redo", "Replaces: %s\nTask: design it again.\n" % old, 0)
        self.assertEqual(self.ago(self.job(redo)), 6)
        self.assertNotIn("did not read", said[0])

    def test_link_ship_takes_the_earlier_of_row_and_log(self):
        new, old = self.doc(NEW), self.doc(OLD)
        for born, want in (({}, NOW - 9 * DAY), ({old: NOW - 4 * DAY}, NOW - 9 * DAY), ({old: NOW - 12 * DAY}, NOW - 12 * DAY)):
            rows = self.q.ShipRows(type("S", (), {"ships": (None, json.dumps({"born": born}).encode())}))
            self.assertEqual(self.q.link_ship(rows, new, [old], [], NOW, {old: NOW - 9 * DAY}), (True, "linked", want))
            self.assertEqual(rows.born, dict(born, **{new: want}))

    def test_a_link_whose_origin_has_a_later_row_here_and_an_earlier_start_in_the_log(self):
        """A branch re-put later has a later row in born than its first put in the moves log: the earlier log start wins
        by both roads and the origin's own row stays unchanged."""
        origin, _ = self.put("origin", "Task: origin.\n", 9)
        self.leave(origin)
        self.put("origin", "", 2)
        self.assertEqual(self.ago(self.job(origin)), 2)

        redo_hand, _ = self.put("redo-hand", "Task: redo by hand.\n", 4)
        r = self.by_hand(redo_hand, origin)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((self.ago(self.job(redo_hand)), self.ago(self.job(origin))), (9, 2))

        redo_put, _ = self.put("redo-put", "Replaces: %s\nTask: redo by put.\n" % origin, 4)
        self.assertEqual((self.ago(self.job(redo_put)), self.ago(self.job(origin))), (9, 2))

    def test_a_redo_of_a_redo_that_left_the_queue(self):
        """The first redo's own first line is days after the start its link gave it: the log's line of that link has it."""
        old, _ = self.put("fix", "Task: a fix.\n", 6)
        redo, _ = self.put("fix-redo", "Replaces: %s\nTask: again.\n" % old, 3)
        self.leave(old, redo)
        again, _ = self.put("fix-redo-2", "Replaces: %s\nTask: once more.\n" % redo, 0)
        self.assertEqual(self.ago(self.job(again)), 6)

    # ---- an entry built again from a run's record, where none stood ----
    def record(self, branch):
        return {"repo": str(self.repo), "branch": branch, "brief": "docs/handoff/x.md", "task_mode": "yolo", "started": NOW - DAY,
                "session": "s-gone", "ended": NOW - 60, "prio": "normal", "topic": branch.split("-", 4)[-1]}

    def test_a_requeued_run_no_entry_held_keeps_its_place(self):
        old, _ = self.put("fix", "Task: a fix.\n", 6)
        redo, _ = self.put("fix-redo", "Replaces: %s\nTask: again.\n" % old, 1)
        self.leave(old, redo)
        s = self.store()[0]
        e, _ = self.q.rebuilt_put(s, self.record(redo), "laptop", NOW, True, False)
        s.do([{"op": "put", "key": e["key"], "entry": e}], "requeue")
        self.assertEqual(self.ago(self.job(redo)), 6)

    def test_an_answer_to_a_run_whose_entry_is_gone_keeps_its_place(self):
        old, _ = self.put("fix", "Task: a fix.\n", 6)
        redo, _ = self.put("fix-redo", "Replaces: %s\nTask: again.\n" % old, 1)
        self.leave(old, redo)
        r = self.run_queue("enqueue", "--resume", "--repo", str(self.repo), "--branch", redo, "--cap", "3", "--launchctl",
                           str(self.t / "launchctl"), "--prefix", "org.example.claude")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([e["topic"] for e in self.store()[1].values()], ["fix-redo"])
        self.assertEqual(self.ago(self.job(redo)), 6)

    # ---- the steps of the doc it writes ----
    def test_the_redos_steps_take_the_place_by_the_docs_head(self):
        old, _ = self.put("step", WHOLE % (OLD, OLD), 6)
        self.put("other", "Task: other work.\n", 3)
        new = "claude/laptop/2026-12-23-redo-s1"
        env = {"DISPATCH_SHIP_REPLACES": "%s %s" % (new, old)}
        _, said = self.put("redo-s1", WHOLE % (NEW, NEW), 0, env)
        self.assertEqual((self.ago(self.doc(NEW)), len(said)), (6, 1))
        self.put("redo-s2", (WHOLE % (NEW, NEW)).replace("S1", "S2"), 0)
        self.assertEqual(self.order()[-1], "other", "a later step of the doc needs no line of its own")
        self.quietly("redo-s1", 0, env)

    def test_the_word_for_another_branch_is_not_this_puts(self):
        old, _ = self.put("step", WHOLE % (OLD, OLD), 6)
        self.put("redo-s1", WHOLE % (NEW, NEW), 0, {"DISPATCH_SHIP_REPLACES": "claude/laptop/2026-12-23-elsewhere " + old})
        self.assertEqual(self.ago(self.doc(NEW)), 0)

    def test_which_lines_say_what_is_replaced(self):
        ship = self.lib("shipqueue")
        old = "claude/laptop/2026-12-23-step"
        for text, brief, head in (("Replaces: " + old, old, old), ("- **Replaces:** `%s`, parked" % old, old, old),
                                  ("Replaces: [%s](x.md)." % OLD, OLD, OLD), ("Replaces: S1 of %s" % OLD, OLD, OLD), ("Replaces: S12 of `%s`" % OLD, OLD, OLD),
                                  ("Replaces: %s — copy this line into the head of the doc you write" % old, old, old), ("Replaces: `far:%s`" % OLD, "far:" + OLD, "far:" + OLD),
                                  ("```\nReplaces: %s\n```" % old, None, None), ("It replaces: nothing", None, None),
                                  ("Replaces:\nTask: x", None, None), ("# T\n\n## Steps\nReplaces: %s" % old, old, None), ("", None, None),
                                  (None, None, None)):
            self.assertEqual((ship.replaces(text), ship.replaces(text, head=True)), (brief, head), text)

    def test_dispatch_ship_hands_the_heads_word_to_each_put(self):
        ship = self.lib("shipqueue")
        done = subprocess.CompletedProcess([], 0, "queued\n", "dispatch-queue: Replaces x: said\nnoise\n")
        for row, want in (({"replaces": OLD}, OLD), ({"replaces": OLD, "doc_repo": "far"}, "far:" + OLD),
                          ({"replaces": "near:" + OLD, "doc_repo": "far"}, "near:" + OLD), ({}, "")):
            with patch.object(ship.subprocess, "run", return_value=done) as run, patch("builtins.print") as out, \
                    patch.dict(os.environ, {ship.SHIP_REPLACES_ENV: "an outer put's"}):
                ship.put_row(self.repo, {"id": "S3", "branch": self.br, "waits": [], **row}, "dispatch", [], doc=NEW)
            self.assertEqual(run.call_args.kwargs["env"].get(ship.SHIP_REPLACES_ENV), want and "%s %s" % (self.br, want))
            self.assertEqual(out.call_args.args, ("  dispatch-queue: Replaces x: said",))

    def test_a_whole_ship_reads_its_docs_head(self):
        """`dispatch --ship`'s own run: the doc on origin's main, the real seed, a dispatch that keeps what its put is handed."""
        old, out = "claude/laptop/2026-12-23-step", self.t / "handed"
        for rel, text in ((".claude/workflow.json", '{"checkpoint": true, "main": "main"}\n'), ("AGENTS.md", "# A repo\n"),
                          (NEW, "# Tide again\n\nReplaces: `%s`\n\n## Action plan — the steps, in order, with their status\n\n"
                                "- **S1 — the base** — the table · session `worker` | project `%s` | — · after: — · lines: 100 · "
                                "status: not started\n" % (old, self.name))):
            (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / rel).write_text(text)
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-qm", "the redo's doc")
        self.git(self.repo, "push", "-q", "origin", "main")
        stub = self.t / "dispatch-stub"
        stub.write_text("#!/bin/sh\ncase \" $* \" in *\" --json \"*) echo '{\"entries\": []}'; exit 0;; esac\n"
                        "echo \"$DISPATCH_SHIP_REPLACES\" >> '%s'\necho queued\n" % out)
        stub.chmod(0o755)
        env = {k: v for k, v in self.env[tips.A].items() if not k.startswith("DISPATCH_SHIP")}
        r = subprocess.run([sys.executable, str(Path(self.qb).parent / "shipqueue.py"), "queue", NEW, "--repo", str(self.repo),
                            "--dispatch", str(stub)], capture_output=True, text=True, env=env, cwd=str(self.repo), check=False)
        self.assertTrue(out.exists(), r.stdout + r.stderr)
        branch, word = out.read_text().split()
        self.assertEqual((branch.rsplit("-", 1)[-1], word), ("s1", old))

    # ---- a redo of a redo ----
    def test_a_redo_of_a_redo_walks_to_the_first(self):
        old, _ = self.put("step", WHOLE % (OLD, OLD), 6)
        redo, _ = self.put("step-redo", "Replaces: %s\nTask: again.\n" % old, 3)
        self.put("redo-s1", WHOLE % (NEW, NEW), 2, {"DISPATCH_SHIP_REPLACES": "claude/laptop/2026-12-23-redo-s1 " + redo})
        again, _ = self.put("redo-s1-redo", "Replaces: claude/laptop/2026-12-23-redo-s1\nTask: once more.\n", 0)
        self.assertEqual([self.ago(i) for i in (self.doc(NEW), self.job(again))], [6, 6])

    def test_a_link_made_late_reaches_the_whole_chain(self):
        """Two hand links, the later redo's first: no entry says either, so the kept link alone moves the later one."""
        self.put("step", WHOLE % (OLD, OLD), 6)
        self.put("redo-s1", WHOLE % (NEW, NEW), 3)
        self.put("redo2-s1", WHOLE % (THIRD, THIRD), 1)
        self.assertEqual(self.by_hand(THIRD, NEW).returncode, 0)
        self.assertEqual(self.ago(self.doc(THIRD)), 3)
        r = self.by_hand(NEW, OLD)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([self.ago(self.doc(d)) for d in (NEW, THIRD)], [6, 6])
        self.assertEqual({e["ship_at"] for e in self.store()[1].values()}, {NOW - 6 * DAY})

    # ---- what changes nothing ----
    def test_a_name_the_store_does_not_know(self):
        self.put("other", "Task: other work.\n", 3)
        self.git(self.repo, "branch", "claude/x/2026-12-20-read", "main")
        for n, (word, want) in enumerate((("claude/x/2026-12-20-never-put", "its brief did not read here"), ("claude/x/2026-12-20-read", "knows no start of it"), ("docs/none-2026-12-01.md", "knows no start of it"),
                                          ("the-old-one", "names no branch and no doc"), ("nowhere:docs/a.md", "no clone here"))):
            topic = "redo-of-%d" % n
            b, said = self.put(topic, "Replaces: %s\nTask: again.\n" % word, 1)
            self.assertEqual((self.ago(self.job(b)), len(said)), (1, 1), word)
            self.assertIn(want, said[0])
            self.assertIn("no change", said[0])
        self.assertNotIn("from", self.store()[2])
        self.quietly("redo-of-0", 1)

    def test_a_loop(self):
        one, _ = self.put("one", "Replaces: claude/laptop/2026-12-23-two\nTask: x.\n", 5)
        two, said = self.put("two", "Replaces: claude/laptop/2026-12-23-one\nTask: x.\n", 2)
        self.assertIn("stands in line since", said[0])
        for new, of in ((one, two), (one, one)):
            r = self.by_hand(new, of)
            self.assertEqual(r.returncode, 2, r.stdout)
            self.assertIn("a loop", r.stderr)
        self.assertEqual((self.ago(self.job(one)), self.ago(self.job(two))), (5, 5))
        self.assertEqual(self.store()[2]["from"], {self.job(two): self.job(one)})

    def test_a_loop_written_by_another_hand_ends_the_walk(self):
        rows = self.q.ShipRows(type("S", (), {"ships": (None, json.dumps({"born": {"a": NOW - 3, "b": NOW - 5}, "from": {"a": "b", "b": "a"}}).encode())}))
        self.assertEqual(self.q.ship_origin(rows, "a", NOW), (NOW - 5, ["a", "b"]))

    def test_another_scopes_ship(self):
        far = self.t / tips.A / "projects" / ("far" + self.name)
        subprocess.run(["git", "clone", "-q", str(self.origin), str(far)], check=True)
        reg = self.t / "scoped.json"
        reg.write_text(json.dumps({"repos": {self.name: {}, far.name: {}}, "scopes": {"vault": {"confidential": True, "repos": [far.name]}}}))
        env = {"CLAUDE_REPOS_JSON": str(reg)}
        b, said = self.put("redo", "Replaces: %s:%s\nTask: again.\n" % (far.name, OLD), 1, env)
        self.assertEqual((self.ago(self.job(b)), len(said)), (1, 1))
        self.assertIn("another scope's", said[0])
        self.assertNotIn("replaces", next(iter(self.store()[1].values())))
        r = self.run_queue("ship-order", "from", "--repo", str(self.repo), "--branch", b, "--of", "%s:%s" % (far.name, OLD), env=env)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("another scope's", r.stderr)
        self.assertNotIn("from", self.store()[2])

    # ---- the hand road ----
    def test_a_hand_link(self):
        self.put("step", WHOLE % (OLD, OLD), 6)
        self.put("other", "Task: other work.\n", 3)
        self.put("redo-s1", WHOLE % (NEW, NEW), 1)
        self.assertEqual(self.order(), ["step", "other", "redo-s1"])
        r = self.by_hand(NEW, OLD)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("%s stands in line since " % NEW, r.stdout)
        self.assertIn("1 live entry", r.stdout)
        self.assertEqual(self.order(), ["step", "redo-s1", "other"])
        s, _, ships = self.store()
        self.assertEqual(ships["from"], {self.doc(NEW): self.doc(OLD)})
        line, = [x for x in self.q.ref_moves(s, s.cached()) if x["move"] == "ship-from" and x["subject"] == self.doc(NEW)]
        self.assertEqual((line["of"], line["was"], line["born"]), (self.doc(OLD), NOW - DAY, NOW - 6 * DAY))
        self.assertTrue(line["actor"])
        self.assertEqual(self.by_hand(NEW, OLD).returncode, 0, "the same link again")
        self.assertEqual(len([x for x in self.q.ref_moves(s, self.store()[0].cached()) if x["move"] == "ship-from" and x["subject"] == self.doc(NEW)]), 1)

    def test_a_hand_link_that_would_move_a_start_later(self):
        self.put("step", WHOLE % (OLD, OLD), 2)
        self.put("redo-s1", WHOLE % (NEW, NEW), 5)
        r = self.by_hand(NEW, OLD)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertIn("began first", r.stderr)
        self.assertEqual(self.ago(self.doc(NEW)), 5)
        self.assertNotIn("from", self.store()[2])

    def test_a_hand_link_of_a_doc_not_put_yet_waits_for_its_steps(self):
        self.put("step", WHOLE % (OLD, OLD), 6)
        r = self.by_hand(NEW, OLD)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("0 live entries", r.stdout)
        self.put("other", "Task: other work.\n", 3)
        self.put("redo-s1", WHOLE % (NEW, NEW), 0)
        self.assertEqual(self.order(), ["step", "redo-s1", "other"])

    def test_a_hand_link_to_what_left_the_queue_reads_the_moves_log(self):
        """What was replaced before the queue kept starts: its entry gone, no start of it, its lines in the log alone."""
        old, _ = self.put("fix", "Task: a fix.\n", 6)
        self.put("redo-s1", WHOLE % (NEW, NEW), 1)
        s, entries, _ = self.store()
        s.do([{"op": "remove", "key": k, "cond": {"id": e["id"]}} for k, e in entries.items() if e["branch"] == old], "cancelled")
        self.assertNotIn(self.job(old), self.store()[2]["born"])
        r = self.by_hand(NEW, old)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.ago(self.doc(NEW)), 6)
        self.put("early", "Task: work.\n", 9)
        r = self.by_hand("claude/laptop/2026-12-23-early", old)
        self.assertEqual((r.returncode, "began first" in r.stderr), (2, True), r.stderr)

    def test_hand_links_the_queue_refuses(self):
        self.put("step", WHOLE % (OLD, OLD), 6)
        for new, of, want in ((NEW, THIRD, "know no start of"), ("claude/x/none", OLD, "has no entry"), (NEW, "words", "names no branch and no doc"),
                              ("claude/x/a b", OLD, "takes a claude/* branch")):
            r = self.by_hand(new, of)
            self.assertEqual((r.returncode, want in r.stderr), (2, True), r.stderr)
        self.assertNotIn("from", self.store()[2])

    def test_a_branchs_link_leaves_with_its_last_entry(self):
        old, _ = self.put("step", WHOLE % (OLD, OLD), 6)
        redo, _ = self.put("step-redo", "Replaces: %s\nTask: again.\n" % old, 0)
        self.assertEqual(self.by_hand(NEW, OLD).returncode, 0)
        s, entries, ships = self.store()
        self.assertEqual(set(ships["from"]), {self.job(redo), self.doc(NEW)})
        s.do([{"op": "remove", "key": k, "cond": {"id": e["id"]}} for k, e in entries.items() if e["branch"] == redo], "cancelled")
        self.assertEqual(set(self.store()[2]["from"]), {self.doc(NEW)})

    def test_a_refused_link_leaves_no_start_from_the_log(self):
        rows = self.q.ShipRows(type("S", (), {"ships": (None, json.dumps({"born": {self.doc(NEW): NOW - 5 * DAY}}).encode())}))
        op = {"ship": self.doc(NEW), "of": [self.doc(OLD)], "logged": {self.doc(OLD): NOW - 2 * DAY}}
        self.assertEqual(self.q.ship_from({}, rows, op, []), (False, "later"))
        self.assertEqual((rows.born, rows.links), ({self.doc(NEW): NOW - 5 * DAY}, {}))

    def test_a_file_that_does_not_read_takes_no_link(self):
        rows = self.q.ShipRows(type("S", (), {"ships": ("x", b"{torn")}))
        moves = []
        self.assertEqual(self.q.ship_from({}, rows, {"ship": self.doc(NEW), "of": [self.doc(OLD)], "logged": {}}, moves), (False, "unread"))
        self.assertEqual((moves, rows.links), ([], {}))

    # ---- the way back ----
    def drop(self, of, *more):
        return self.run_queue("ship-order", "drop", "--repo", str(self.repo), "--branch" if of.startswith("claude/") else "--doc", of, *more)

    def test_a_dropped_hand_link(self):
        self.put("step", WHOLE % (OLD, OLD), 6)
        self.put("other", "Task: other work.\n", 3)
        self.put("redo-s1", WHOLE % (NEW, NEW), 1)
        self.put("redo2-s1", WHOLE % (THIRD, THIRD), 0)
        self.assertEqual([self.by_hand(NEW, OLD).returncode, self.by_hand(THIRD, NEW).returncode], [0, 0])
        r = self.drop(NEW)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("%s stands in line since %s, its link gone: 1 live entry" % (NEW, self.q.start_said(NOW - DAY)), r.stdout)
        self.assertIn("linked onto it, and keeping the start they took: " + THIRD, r.stdout)
        self.assertEqual([self.ago(self.doc(d)) for d in (NEW, THIRD)], [1, 6])
        self.assertEqual(self.order(), ["step", "redo2-s1", "other", "redo-s1"])
        line = self.links(self.doc(NEW))[-1]
        self.assertEqual((line["move"], line["of"], line["was"], line["born"]), ("ship-drop", self.doc(OLD), NOW - 6 * DAY, NOW - DAY))
        r = self.drop(NEW)
        self.assertEqual((r.returncode, "has no link" in r.stderr), (2, True), r.stderr)

    def test_a_dropped_put_link_stays_gone(self):
        old, _ = self.put("step", WHOLE % (OLD, OLD), 6)
        redo, _ = self.put("step-redo", "Replaces: %s\nTask: again.\n" % old, 1)
        self.assertEqual(self.drop(redo).returncode, 0)
        self.put("other", "Task: other work.\n", 0)
        self.assertEqual(self.ago(self.job(redo)), 1, "the next round links nothing")
        self.assertFalse([e for e in self.store()[1].values() if "replaces" in e])

    def test_a_drop_of_a_link_that_took_nothing_keeps_the_docs_start(self):
        """Its first step has left the queue, and the log no longer has it: only the start kept says when the doc began."""
        first, _ = self.put("redo-s1", WHOLE % (NEW, NEW), 40)
        self.leave(first)
        rows = self.q.ShipRows(self.store()[0])
        entries = {"b": {"state": "queued", "queued_at": NOW - DAY, "replaces": [{"ship": self.doc(NEW), "of": ["doc-none"], "name": "x"}]}}
        self.assertEqual((rows.born[self.doc(NEW)], rows.links), (NOW - 40 * DAY, {}), "the scene: a start, and no link")
        self.assertEqual(self.q.ship_drop(entries, rows, {"ship": self.doc(NEW), "logged": None}, []), (True, "dropped"))
        self.assertEqual((rows.born[self.doc(NEW)], entries["b"].get("replaces")), (NOW - 40 * DAY, None))

    def test_a_drop_reaches_done_and_held_back_puts(self):
        new, row = self.job(self.br), {"ship": self.job(self.br), "of": [self.doc(OLD)], "name": OLD}
        kept = {"ship": self.doc(NEW), "of": [self.doc(OLD)], "name": OLD}
        entries = {"a": {"state": "done", "replaces": [dict(row), dict(kept)]}, "b": {"state": "running", "next": {"replaces": [dict(row)]},
                   "replace": {"replaces": [dict(row)]}}, "c": {"state": "queued", "replaces": "torn"}}
        rows = self.q.ShipRows(type("S", (), {"ships": (None, b"{}")}))
        self.assertEqual(self.q.ship_drop(entries, rows, {"ship": new, "logged": None}, []), (True, "dropped"))
        self.assertEqual(entries, {"a": {"state": "done", "replaces": [kept]}, "b": {"state": "running", "next": {}, "replace": {}},
                                   "c": {"state": "queued", "replaces": "torn"}})

    def test_a_dropped_doc_with_no_entry_left_has_its_start_from_the_log(self):
        self.put("step", WHOLE % (OLD, OLD), 6)
        new, _ = self.put("redo-s1", WHOLE % (NEW, NEW), 2)
        self.assertEqual(self.by_hand(NEW, OLD).returncode, 0)
        self.leave(new)
        r = self.drop(NEW)
        self.assertEqual((r.returncode, self.ago(self.doc(NEW))), (0, 2), r.stderr)

    def test_the_start_a_ship_had_before_its_link(self):
        """The first link since the last drop says it, wherever the ship's own first line is later or gone."""
        sid = self.doc(NEW)
        at = lambda move, was: {"move": move, "subject": sid, "was": was, "born": 5, "at": 90}
        for rows, want in (([], None), ([at("ship-from", 40), at("ship-from", 5)], 40), ([at("ship-from", 7), at("ship-drop", 5), at("ship-from", 30)], 30),
                           ([at("ship-from", None)], None)):
            self.assertEqual(self.q.unlinked_start(rows, sid), want)

    def test_a_puts_link_is_a_line_of_the_log(self):
        old, _ = self.put("step", WHOLE % (OLD, OLD), 6)
        redo, _ = self.put("step-redo", "Replaces: %s\nTask: again.\n" % old, 1)
        self.put("other", "Task: other work.\n", 0)
        line, = self.links(self.job(redo))
        self.assertEqual((line["name"], line["was"], line["born"], line["host"]), (old, NOW - DAY, NOW - 6 * DAY, "laptop"))
        put, = [x for x in self.lines() if x["move"] == "put" and (x["repo"], x["branch"]) == (self.name, redo)]
        self.assertEqual((line["actor"], line["op_id"]), (put["actor"], put["op_id"]), "by the put's own actor, in its operation")

    def lines(self):
        s, _, _ = self.store()
        return self.q.ref_moves(s, s.cached())

    def test_a_dry_run_writes_nothing(self):
        self.put("step", WHOLE % (OLD, OLD), 6)
        self.put("redo-s1", WHOLE % (NEW, NEW), 1)
        s = self.store()[0]
        was = s.cached()
        r = self.by_hand(NEW, OLD, "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("dry run, nothing written: %s stands in line since %s" % (NEW, self.q.start_said(NOW - 6 * DAY)), r.stdout)
        self.assertEqual(self.drop(NEW, "--dry-run").returncode, 2, "no link to drop: the dry run before it made none")
        self.assertEqual(self.store()[0].cached(), was)
        self.assertEqual(self.by_hand(NEW, OLD).returncode, 0)
        was = self.store()[0].cached()
        r = self.drop(NEW, "--dry-run")
        self.assertIn("dry run, nothing written: %s stands in line since %s" % (NEW, self.q.start_said(NOW - DAY)), r.stdout)
        self.assertEqual((self.store()[0].cached(), self.ago(self.doc(NEW))), (was, 6))


class ShipOrder(_ShipBase):
    """ship-order S5: `dispatch-queue order`, passed-over counts and reasons in the moves log, PST daily flow, and
    unreadable log handling."""

    def claim_once(self, at_off=0, cap=10, busy=0):
        """One claim on the laptop with BUSY runs of CAP: no login has room for a chrome build, and no job starts."""
        def fake_pick(repo, purpose, overdraw, bound, chrome=False, skip=(), live=False):
            if chrome:
                return (3, {"skipped": [["acct-a", "5h 94% > 90%; resets in 1 h"]]})
            return (0, {"login": "acct-a"})

        self.q._FRESH.clear()
        self.q._DOWN.clear()
        self.q.login_room.cache_clear()
        ctx = self.q.argparse.Namespace(
            host="laptop", cap=cap, cap_unsaid=False, jobbin=str(Path(self.qb).parent / "dispatch"),
            prefix="org.example.claude", prefix_previous="", launchctl=str(self.t / "launchctl"),
            rch="", actor=None, event_at=None, exit_claim=False, no_live_pick=True,
        )
        with patch.dict(os.environ, {"DISPATCH_QUEUE_NOW": str(NOW + at_off), "DISPATCH_HOST": "laptop"}), \
                patch.object(self.q, "headroom_refuses", return_value=None), \
                patch.object(self.q, "busy", return_value=busy), \
                patch.object(self.q, "dark_wake", return_value=False), \
                patch.object(self.q, "login_pick", side_effect=fake_pick), \
                patch.object(self.q, "start_job", side_effect=lambda c, s, k, e, lbl: (lbl, str(self.t / "job.log"))):
            return self.q.claim(ctx, sample=False)

    def stamped(self, claimed, *waiting):
        """What a claim of CLAIMED says of WAITING, each noted as the claim's scan notes it."""
        s, rows, op = self.store()[0], {}, {}
        entries = {e["key"]: dict({"repo": "r", "state": "queued", "priority": "normal"}, **e) for e in (claimed,) + waiting}
        lifts = self.q.lift_ranks(entries, NOW)
        for w in waiting:
            self.q._note_passed(rows, s, w["key"], entries[w["key"]], "laptop", frozenset(), lifts.get(w["key"]), "why " + w["key"])
        mine = entries[claimed["key"]]
        self.q._stamp_passed(op, rows, s.name, self.q.rank_here(mine, "laptop", s, frozenset(), lift=lifts.get(mine["key"])), mine)
        return op.get("passed"), op.get("passed_why")

    def test_passed_counts_older_work_that_does_not_wait_on_the_claimed(self):
        s1 = {"key": "s1", "branch": "b1", "queued_at": NOW - 60, "ship_at": NOW - 5 * DAY}
        s2 = {"key": "s2", "branch": "b2", "queued_at": NOW - 4 * DAY, "ship_at": NOW - 5 * DAY, "after": [{"branch": "b1"}]}
        s3 = dict(s2, key="s3", branch="b3", queued_at=NOW - 3 * DAY, after=[{"branch": "b2"}])
        older = {"key": "older", "branch": "o", "queued_at": NOW - 9 * DAY}
        self.assertEqual(self.stamped(s1, s2, s3), (None, None))
        self.assertEqual(self.stamped(s1, s2, s3, older), (1, "why older"))
        landing = {"key": "young", "branch": "y", "kind": self.q.FINISH, "queued_at": NOW - 60}
        self.assertEqual(self.stamped(older, landing), (None, None))
        op, held = {}, "scope=ab12:secret--thing ranks ahead"
        rk = [self.q.rank_here(dict(e, repo="r", priority="normal"), "laptop", self.store()[0], frozenset()) for e in (older, s1)]
        self.q._stamp_passed(op, {"fleet": [(rk[0], "older", held, older)]}, "fleet", rk[1], s1)
        self.assertEqual(op["passed_why"], "another entry ranks ahead")
        self.assertEqual(self.stamped(s1, dict(older, queued_at=float("inf")), dict(older, key="o2")), (1, "why o2"))

    def test_a_start_past_an_entry_the_kept_high_slot_stopped(self):
        """A lent band puts a normal build ahead of a newer high one; the slot kept for high work passes it."""
        dep, _ = self.put("dep", "Task: dep.\n", 6)
        for topic, days, more in (("waits", 6, ("--after", dep)), ("new-high", 1, ())):
            b, _ = self.put(topic, "Task: %s.\n" % topic, days)
            r = self.run_queue("enqueue", "--repo", str(self.repo), "--branch", b, "--priority", "high", *more, "--cap", "3",
                               "--launchctl", str(self.t / "launchctl"), "--prefix", "org.example.claude", at=-days * DAY)
            self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual([x[0] for x in self.claim_once(cap=2, busy=1)], ["fleet:%s--new-high" % self.name])
        r = self.run_queue("order", "--json", "--repo", str(self.repo), at=10)
        self.assertEqual([(x["passed"], x["first_key"].split("--")[-1]) for x in json.loads(r.stdout)["passed"]], [(2, "dep")])   # and the high step that waits on dep
        self.assertTrue(json.loads(r.stdout)["passed"][0]["why"])

    def test_order_marks_lifted_only_what_a_loan_moved(self):
        s = self.store()[0]
        def row(k, days, **kw):
            return dict({"key": k, "branch": k, "repo": "r", "state": "queued", "priority": "normal", "queued_at": NOW - days * DAY}, **kw)
        rows = [row("first", 9), row("then", 8, after=[{"branch": "first"}]), row("late", 1), row("old", 5, after=[{"branch": "late"}]),
                row("torn", 1, queued_at=float("inf"))]
        got = self.q._order_bands({e["key"]: e for e in rows}, s, NOW, "")["normal"]
        bad = [row("a", 1, replaces=5), row("b", 1, replaces=[{"name": 7}, {"name": "c"}])]
        self.assertEqual([x["replaces"] for x in self.q._order_bands({e["key"]: e for e in bad}, s, NOW, "")["normal"]], [[], ["c"]])
        self.assertEqual([(x["topic"], x["lifted"]) for x in got], [("first", False), ("then", False), ("old", False), ("late", True)])

    def test_order_repo_takes_a_path_and_says_when_nothing_matches(self):
        self.put("x", "Task: x.\n", 1)
        listed = subprocess.run(["git", "-C", str(self.repo), "worktree", "list", "--porcelain"], capture_output=True, text=True, check=True).stdout
        wt = [ln.partition(" ")[2] for ln in listed.splitlines() if ln.startswith("worktree ")][1]   # this case's own
        for word in (str(self.repo), wt):
            self.assertEqual(self.q._order_repo_asked(word), self.q._order_repo_name(self.repo), word)
        r = self.run_queue("order", "--repo", str(self.repo), at=10)
        self.assertIn("x (build)", r.stdout)
        r = self.run_queue("order", "--repo", "no-such-repo", at=10)
        self.assertEqual((r.returncode, "nothing queued or logged for a repo named no-such-repo" in r.stderr), (0, True))
        self.assertEqual(self.q._order_repo_asked("~no-such-user-here"), "~no-such-user-here")
        r = self.run_queue("order", "--store", "", at=10)
        self.assertEqual((r.returncode, r.stdout), (2, ""), r.stderr)
        named = self.q._order_key_repo([{"key": "fleet:film--a", "repo": "group/film"}], {}, "fleet")
        self.assertEqual([named(k) for k in ("fleet:film--a", "fleet:film--b", "fleet:other--c")], ["group/film", "group/film", "other"])

    def test_order_passes_wait_vendor_login_and_band_sort(self):
        feats = self.t / tips.A / "config/wharf-runs/features"
        old_feats = feats.read_text()
        self.addCleanup(feats.write_text, old_feats)
        feats.write_text("laptop: x, chrome\nbuildbox: x, codex\n")
        dep = "claude/laptop/2026-12-23-dep"
        wt = self.t / tips.A / "wt-dep"
        self.git(self.repo, "worktree", "add", "-q", "-b", dep, str(wt), "main")
        (wt / "f").write_text("dep\n")
        self.git(wt, "add", "f")
        self.git(wt, "commit", "-qm", "dep")
        self.git(wt, "push", "-q", "origin", dep)

        wait_b, _ = self.put("wait-step", "Task: waits.\n", 5)
        r = self.run_queue("enqueue", "--repo", str(self.repo), "--branch", wait_b, "--after", dep,
                           "--cap", "3", "--launchctl", str(self.t / "launchctl"), "--prefix", "org.example.claude", at=-5 * DAY)
        self.assertEqual(r.returncode, 0, r.stderr)
        vend_b, _ = self.put("vend-step", "Task: needs codex.\n", 4)
        r = self.run_queue("enqueue", "--repo", str(self.repo), "--branch", vend_b, "--needs", "codex",
                           "--cap", "3", "--launchctl", str(self.t / "launchctl"), "--prefix", "org.example.claude", at=-4 * DAY)
        self.assertEqual(r.returncode, 0, r.stderr)
        login_b, _ = self.put("login-step", "Task: needs chrome.\n", 3)
        r = self.run_queue("enqueue", "--repo", str(self.repo), "--branch", login_b, "--needs", "chrome",
                           "--cap", "3", "--launchctl", str(self.t / "launchctl"), "--prefix", "org.example.claude", at=-3 * DAY)
        self.assertEqual(r.returncode, 0, r.stderr)

        self.put("ready-a", "Task: a.\n", 1)
        self.assertEqual([x[0] for x in self.claim_once()], ["fleet:%s--ready-a" % self.name])
        self.run_queue("cancel", "--repo", str(self.repo), "--branch", wait_b, "--cap", "3",
                       "--launchctl", str(self.t / "launchctl"), "--prefix", "org.example.claude")

        self.put("ready-b", "Task: b.\n", 1)
        self.assertEqual([x[0] for x in self.claim_once(1)], ["fleet:%s--ready-b" % self.name])
        self.run_queue("cancel", "--repo", str(self.repo), "--branch", vend_b, "--cap", "3",
                       "--launchctl", str(self.t / "launchctl"), "--prefix", "org.example.claude")

        self.put("ready-c", "Task: c.\n", 1)
        self.assertEqual([x[0] for x in self.claim_once(2)], ["fleet:%s--ready-c" % self.name])

        # Add a newer normal entry, a redo linked to wait_b (put 0d ago, ship 5d ago), and a high entry
        self.put("young", "Task: young.\n", 1)
        self.put("redo-old", "Replaces: %s\nTask: redo.\n" % wait_b, 0)
        hi_b, _ = self.put("urgent", "Task: urgent.\n", 0)
        r = self.run_queue("enqueue", "--repo", str(self.repo), "--branch", hi_b, "--priority", "high",
                           "--cap", "3", "--launchctl", str(self.t / "launchctl"), "--prefix", "org.example.claude", at=0)
        self.assertEqual(r.returncode, 0, r.stderr)

        r = self.run_queue("order", "--json", at=10)
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual([x["topic"] for x in data["bands"]["high"]], ["urgent"])
        self.assertEqual([x["topic"] for x in data["bands"]["normal"]], ["redo-old", "login-step", "young"])
        passed = {x["key"].split("--")[-1]: x for x in data["passed"]}
        self.assertEqual(passed["ready-a"]["passed"], 3)
        self.assertIn("after ", passed["ready-a"]["why"])
        self.assertEqual(passed["ready-b"]["passed"], 2)
        self.assertIn("lacks codex", passed["ready-b"]["why"])
        self.assertEqual(passed["ready-c"]["passed"], 1)
        self.assertIn("no login here has room", passed["ready-c"]["why"])

        rt = self.run_queue("order", at=10)
        self.assertEqual(rt.returncode, 0, rt.stderr)
        self.assertIn("== band: normal (3)", rt.stdout)
        self.assertIn("passed 3", rt.stdout)
        self.assertIn("lacks codex", rt.stdout)
        self.assertIn("no login here has room", rt.stdout)

    def test_order_flow_across_midnight_pst(self):
        midnight = dt.datetime.fromtimestamp(NOW, self.q._pst_tz()).replace(hour=0, minute=0, second=0, microsecond=0)
        t1, t2 = int(midnight.timestamp()) - 1800, int(midnight.timestamp()) + 1800
        d1, d2_name = self.q.pst_day(t1), self.q.pst_day(t2)
        off2 = t2 - NOW
        repo_name = self.q._order_repo_name(self.repo)
        def mk_branch(topic):
            b = "claude/laptop/2026-12-23-" + topic
            wt = self.t / tips.A / ("wt-%s-%s" % (self.name, topic))
            self.git(self.repo, "worktree", "add", "-q", "-b", b, str(wt), "main")
            p = wt / "docs/handoff" / ("2026-12-23-%s.md" % topic)
            p.parent.mkdir(parents=True)
            p.write_text("Task: %s.\n" % topic)
            self.git(wt, "add", "docs")
            self.git(wt, "commit", "-qm", "brief")
            self.git(wt, "push", "-q", "origin", b)
            return b
        b1, b2, b3 = mk_branch("f1"), mk_branch("f2"), mk_branch("f3")
        def put_at(branch, t_epoch):
            r = self.run_queue("enqueue", "--repo", str(self.repo), "--branch", branch,
                               "--cap", "3", "--launchctl", str(self.t / "launchctl"), "--prefix", "org.example.claude",
                               at=t_epoch - NOW)
            self.assertEqual(r.returncode, 0, r.stderr)
        put_at(b1, t1)
        put_at(b2, t1)
        put_at(b3, t2)
        r = self.run_queue("cancel", "--repo", str(self.repo), "--branch", b1,
                           "--cap", "3", "--launchctl", str(self.t / "launchctl"), "--prefix", "org.example.claude", at=off2)
        self.assertEqual(r.returncode, 0, r.stderr)
        s = self.store()[0]
        e2 = s.entries()["%s--f2" % self.name]
        with patch.dict(os.environ, {"DISPATCH_QUEUE_NOW": str(t2), "DISPATCH_HOST": "laptop"}):
            s.do([self.q.spent_op("%s--f2" % self.name, e2, "landed on main", t2, state="queued", road="landed")], "prove", defer=False)

        r = self.run_queue("order", "--json", "--days", "14", at=off2 + 60, env={"TZ": "UTC"})
        self.assertEqual(r.returncode, 0, r.stderr)
        flow = {(x["day"], x["repo"]): x for x in json.loads(r.stdout)["flow"]}
        self.assertEqual((flow[(d1, repo_name)]["put"], flow[(d1, repo_name)]["open"]), (2, 2))
        d2 = flow[(d2_name, repo_name)]
        self.assertEqual((d2["put"], d2["landed"], d2["cancelled"], d2["open"]), (1, 1, 1, 1))

    def test_order_flow_counts_entries_not_log_lines(self):
        """An entry leaves once, on the day it is done: its tombstone's departure, or a put in its place, is no second
        leaving; a put over an entry still open is no arrival. In less out is the change in the open count."""
        def row(n, move, key, **kw):
            return dict(at=NOW - DAY + n, move=move, key="fleet:r--" + key, repo="r", **kw)
        old = [row(-DAY, "put", k, state="queued") for k in ("again", "stays")]
        rows = old + [
            row(1, "depart", "gone", action="removed", state="done", op="expire", proof={"road": "landed"}),
            row(2, "word", "again", word="cancel", was="queued", state="done", road="cancelled"),
            row(3, "depart", "again", action="replaced", state="done", op="put", proof={"road": "cancelled"}),
            row(3, "put", "again", state="queued"),
            row(4, "depart", "stays", action="replaced", state="parked", op="put"),
            row(4, "put", "stays", state="queued"),
            row(5, "put", "new", state="queued"),
            row(6, "word", "new", word="prove", was="landing", state="done", road="landed")]
        entries = {"r--again": {"state": "queued", "repo": "r"}, "r--stays": {"state": "queued", "repo": "r"},
                   "r--new": {"state": "ended", "repo": "r"}}
        store = self.q.argparse.Namespace(name="fleet")
        flow = self.q._order_flow(rows, entries, store, lambda k: "r", NOW, 0, "")
        self.assertEqual([(x["put"], x["landed"], x["cancelled"], x["open"]) for x in flow], [(2, 0, 0, 2), (2, 1, 1, 2)])

    def test_a_kept_entry_whose_after_test_raises_is_counted(self):
        """The kept high slot alone stops it, in the loop, and a newer high entry goes on."""
        base, _ = self.put("base", "Task: base.\n", 7)
        self.leave(base)   # else it stands ahead of dep, lent its start, and meets the kept slot first
        b = {t: self.put(t, "Task: %s.\n" % t, d)[0] for t, d in (("dep", 6), ("waits", 6), ("own-next", 2), ("new-high", 1))}
        for topic, days, more in (("dep", 6, ("--after", base)), ("waits", 6, ("--priority", "high", "--after", b["dep"])),
                                  ("own-next", 2, ("--priority", "high")), ("new-high", 1, ("--priority", "high"))):
            r = self.run_queue("enqueue", "--repo", str(self.repo), "--branch", b[topic], *more, "--cap", "3",
                               "--launchctl", str(self.t / "launchctl"), "--prefix", "org.example.claude", at=-days * DAY)
            self.assertEqual(r.returncode, 0, r.stderr)
        s, entries, _ = self.store()   # a live run's own --next behind dep: only then is dep's after test asked in the loop
        s.do([{"op": "set", "key": k, "cond": {"id": e["id"]}, "fields": {"running_on": "laptop"}}
              for k, e in entries.items() if e["branch"] == b["own-next"]], "running here")
        real = self.q.after_holds

        def after(qid, e, **kw):
            if e["branch"] == b["dep"]:
                raise RuntimeError("no answer")
            return real(qid, e, **kw)
        with patch.object(self.q, "after_holds", side_effect=after):
            took = [x[0].split("--")[-1] for x in self.claim_once(cap=2, busy=1)]
        self.assertIn("new-high", took)
        lines = {x["key"].split("--")[-1]: x for x in json.loads(
            self.run_queue("order", "--json", "--repo", str(self.repo), at=10).stdout)["passed"]}
        self.assertEqual((lines["new-high"]["passed"], lines["new-high"]["first_key"].split("--")[-1]), (2, "dep"))
        self.assertIn("after test failed", lines["new-high"]["why"])

    def test_order_on_a_home_with_no_queue_yet(self):
        s = self.store()[0]
        with patch.object(type(s), "fetch", return_value=""), patch.object(self.q, "store_of", return_value=s), \
                patch("builtins.print") as said:
            rc = self.q.cmd_order(self.q.argparse.Namespace(json=True, repo=""), None)
        self.assertEqual((rc, json.loads(said.call_args.args[0])["flow"]), (0, []))

    def test_a_redos_put_is_judged_by_the_earlier_start_of_what_it_replaces(self):
        """An origin that left the queue and was put again: its row is a day old, the log's start ten."""
        starts = [NOW - d * DAY for d in range(2, 10)]
        e = {"queued_at": NOW, "branch": "b", "repo": "r", self.q.REPLACES: [{"name": "o", "of": ["o"], "logged": {"o": NOW - 10 * DAY}}]}
        with patch.dict(self.q._WIP_STARTS, {"k": starts}), patch.dict(self.q._WIP_BORN, {"k": {"o": NOW - DAY}}):
            self.assertEqual(self.q._wip_as_old(e, "k", len(starts), False), 0)
            self.assertEqual(self.q._wip_as_old(dict(e, **{self.q.REPLACES: []}), "k", len(starts), False), len(starts))

    def flow(self, rows, **states):
        """[(put, landed, cancelled, superseded, open)] a day, of ROWS (days ago, move, key, fields) and the store's STATES."""
        rows = [dict(at=NOW - int(d * DAY), move=mv, key="fleet:r--" + k, repo="r", **kw) for d, mv, k, kw in rows]
        got = self.q._order_flow(rows, {"r--" + k: {"state": v, "repo": "r"} for k, v in states.items()},
                                 self.q.argparse.Namespace(name="fleet"), lambda k: "r", NOW, 0, "")
        return [tuple(x[f] for f in ("put", "landed", "cancelled", "superseded", "open")) for x in got]

    def test_order_flow_of_each_way_out(self):
        done = {"was": "queued", "state": "done"}
        puts = [(3, "put", k, {"state": "queued"}) for k in "abc"]
        self.assertEqual(self.flow(puts + [   # done words from before the road, and a superseded one
            (2, "word", "a", dict(done, word="cancel")), (2, "word", "b", dict(done, word="prove")),
            (2, "word", "c", dict(done, word="prove", road="superseded"))]),
            [(3, 0, 0, 0, 3), (0, 1, 1, 1, 0)])
        self.assertEqual(self.flow(puts[:1] + [   # a settle that says cancelled, then its tombstone's removal
            (2, "word", "a", dict(word="settle", was="running", state="ended", outcome="cancelled")),
            (1, "depart", "a", dict(action="removed", op="expire", state="ended", proof={"road": "cancelled"}))]),
            [(1, 0, 0, 0, 1), (0, 0, 1, 0, 0)])
        self.assertEqual(self.flow(puts[:1] + [   # a proof that hands the key to the waiting --next
            (2, "depart", "a", dict(action="replaced", op="prove", state="landing", landed={"pr": 1})),
            (2, "word", "a", dict(word="prove", was="landing", state="queued"))], a="queued"),
            [(1, 0, 0, 0, 1), (1, 1, 0, 0, 1)])
        self.assertEqual(self.flow(puts[:1] + [   # a cancel that hands the key to the waiting --replace, which then lands
            (2, "depart", "a", dict(action="replaced", op="cancel", state="running")),
            (2, "word", "a", dict(word="cancel", was="running", state="queued", ended_job="j1")),
            (1, "word", "a", dict(done, word="prove", road="landed"))]),
            [(1, 0, 0, 0, 1), (1, 0, 1, 0, 1), (0, 1, 0, 0, 0)])
        self.assertEqual(self.flow(puts[:2] + [   # an outcome set late on an ended entry
            (2, "word", "a", dict(word="settle", was="running", state="ended")), (1, "set", "a", {"state": "ended"})],
            a="ended", b="queued"), [(2, 0, 0, 0, 2), (0, 0, 0, 0, 1), (0, 0, 0, 0, 1)])

    def test_order_unreadable_log_and_no_home(self):
        qrepo = self.t / tips.A / "config/wharf-runs/queue-repo"
        old_qrepo = qrepo.read_text()
        self.addCleanup(qrepo.write_text, old_qrepo)
        self.put("x", "Task: x.\n", 1)
        s = self.store()[0]
        cgit = ["git", "--git-dir=%s" % s.clone]
        base = s.cached()
        top = subprocess.run(cgit + ["ls-tree", base], capture_output=True, text=True, check=True).stdout
        day_tree = subprocess.run(cgit + ["mktree", "--missing"], input="100644 blob %s\tlaptop.jsonl\n" % ("f" * 40),
                                  capture_output=True, text=True, check=True).stdout.strip()
        log_tree = subprocess.run(cgit + ["mktree"], input="040000 tree %s\t2026-12-23\n" % day_tree,
                                  capture_output=True, text=True, check=True).stdout.strip()
        keep = "".join(ln + "\n" for ln in top.splitlines() if ln.split("\t")[-1] != "log") + "040000 tree %s\tlog\n" % log_tree
        root = subprocess.run(cgit + ["mktree"], input=keep, capture_output=True, text=True, check=True).stdout.strip()
        c = subprocess.run(cgit + ["commit-tree", root, "-m", "torn log"], capture_output=True, text=True, check=True).stdout.strip()
        subprocess.run(cgit + ["update-ref", self.q.REF, c, base], check=True)
        r = self.run_queue("order", "--cached")
        self.assertEqual(r.returncode, 4)
        self.assertIn("does not read", r.stderr)

        qrepo.write_text("off\n")
        r2 = self.run_queue("order")
        self.assertEqual(r2.returncode, 4)
        self.assertIn("no queue home", r2.stderr)


def tearDownModule():
    if hasattr(_ShipBase, "_ready"):
        _ShipBase.doClassCleanups()


if __name__ == "__main__":
    unittest.main()
