#!/usr/bin/env python3
"""A redo takes its step's place in line (ship-order S2, docs/ship-order-2026-12-29.md): what a brief's or a doc head's
`Replaces:` line gives the redo's ship, and the hand road, `ship-order from`. On test_queue_tips.py's fixture. Run by
test_rank.sh. No launchd or network; every name is synthetic."""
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


class ShipFrom(unittest.TestCase):
    setUpClass = classmethod(tips.Tips.setUpClass.__func__)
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

    # ---- the redo's own design ----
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
    def leave(self, *branches):
        """The entries of BRANCHES leave the store, as a landing's or a cancelled one's do."""
        s, entries, _ = self.store()
        s.do([{"op": "remove", "key": k, "cond": {"id": e["id"]}} for k, e in entries.items() if e["branch"] in branches], "cancelled")
        self.assertFalse({e["branch"] for e in self.store()[1].values()} & set(branches))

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

    def test_the_logs_start_of_a_doc_only_where_the_store_has_none(self):
        new, old = self.doc(NEW), self.doc(OLD)
        for born, want in (({}, NOW - 9 * DAY), ({old: NOW - 4 * DAY}, NOW - 4 * DAY)):
            rows = self.q.ShipRows(type("S", (), {"ships": (None, json.dumps({"born": born}).encode())}))
            self.assertEqual(self.q.link_ship(rows, new, [old], [], NOW, {old: NOW - 9 * DAY}), (True, "linked", want))
            self.assertEqual(rows.born, dict(born, **{new: want}))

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


if __name__ == "__main__":
    unittest.main()
