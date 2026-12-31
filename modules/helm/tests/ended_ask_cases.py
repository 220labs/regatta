"""Settled questions on the board (board-dead-reopened-asks), run by test_board.sh: a ship's ask whose branch ended is no
card and stays open in its record; one that moved past its pull request, or holds a waiting Save, keeps its card; a doc's
`demo/` folder asks nobody; and `signed_only`, one predicate for the card and the drain, whose room answer is refused.
Scratch repositories only: no network, no model.

    python3 ended_ask_cases.py <T> <helm/bin>
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
from unittest import mock

T, B = Path(sys.argv[1]) / "ended-asks", sys.argv[2]
sys.path.insert(0, B)
import helm_render as h  # noqa: E402
import helmlib  # noqa: E402

G = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
DOC = """# A route

- **D1 — Which route?**
  - A — First
  - B — Second

  Reversible: yes

  ➤ Recommended: A

  ➤ Answer:%s
"""
NOPICK = " neither, both cost too much\n\n  > **Reopened.** no listed option picked"
REL = "docs/route.md"


class EndedAsks(unittest.TestCase):
    def setUp(self):
        self.box = T / self._testMethodName
        self.top, self.origin = self.box / "demo", self.box / "origin.git"
        self.top.mkdir(parents=True)
        subprocess.run(G + ["init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        self.g("init", "-q", "-b", "main")
        self.g("remote", "add", "origin", str(self.origin))
        self.write("base", "base\n", "base")
        self.g("push", "-qu", "origin", "main")
        self.receipts = {}
        for p in (mock.patch.object(helmlib, "repo_tops", side_effect=lambda *a, **k: {"demo": [self.top]}),
                  mock.patch.object(h, "read_board_state", side_effect=lambda *a, **k: {"receipts": self.receipts, "drained": {}, "later": [], "modes": {}})):
            p.start()
            self.addCleanup(p.stop)
        h._REFS.clear()
        h._LANDED.clear()

    def g(self, *args):
        return subprocess.run(G + ["-C", str(self.top)] + list(args), check=True, stdout=subprocess.PIPE, text=True).stdout.strip()

    def write(self, rel, text, why):
        (self.top / rel).parent.mkdir(exist_ok=True)
        (self.top / rel).write_text(text)
        self.g("add", "-A")
        self.g("commit", "-qm", why)
        return self.g("rev-parse", "HEAD")

    def branch(self, name, text=DOC % ""):
        self.g("checkout", "-qb", name, "main")
        head = self.write(REL, text, "question")
        self.g("push", "-qu", "origin", name)
        self.g("checkout", "-q", "main")
        return head

    def pr(self, name, state, head):
        ended = {"MERGED": "mergedAt", "CLOSED": "closedAt"}.get(state)
        row = {"number": 7, "headRefName": name, "state": state, "headRefOid": head}
        if ended:
            row[ended] = helmlib.iso(time.time() - 60)
        return {str(self.top): [row]}

    def ship(self, *names, **task):
        return {"id": "asks-1", "topic": "asks", "standing_asks": True, "repo": str(self.top), "totals": {}, "tasks": [dict({
            "id": "t%d" % i, "title": "a question", "status": "waiting", "repo": str(self.top), "branch": b, "blockers": [], "parked": [],
            "asks": [{"open": True, "ref": REL + "#D1", "doc": str(self.top / REL), "summary": "Which route?", "mode": "ask"}]}, **task)
            for i, b in enumerate(names)]}

    def cards(self, st, prs, waiting=()):
        h.over_asks(st, prs, set(waiting), {})
        return [c for c in h.plan_cards(h.plan_view(st)) if c["kind"] == "ask"]

    def test_an_ended_branch_asks_nothing_and_its_record_stays_open(self):
        for state in ("MERGED", "CLOSED"):
            name = "claude/x/%s" % state.lower()
            head, st = self.branch(name), self.ship(name)
            self.assertEqual(self.cards(st, self.pr(name, state, head)), [], state)
            self.assertTrue(st["tasks"][0]["asks"][0]["open"])
            self.assertEqual(len(self.cards(self.ship(name), self.pr(name, "OPEN", head))), 1)
            self.assertEqual(len(self.cards(self.ship(name), {})), 1, "no pull request read and nothing landed")

    def test_an_old_merge_past_the_pull_request_read_ends_by_the_kept_proof(self):
        name = "claude/x/old"
        head = self.branch(name)
        self.g("push", "-q", "origin", "HEAD:refs/heads/keep")   # the PR read answered, and names other branches only
        prs = {str(self.top): [{"number": 900, "headRefName": "claude/x/new", "state": "OPEN", "headRefOid": head}]}
        self.assertEqual(len(self.cards(self.ship(name), prs)), 1)
        proofs = {name: {"landed": "its PR #7 merged into main", "head": head, "merged_at": helmlib.iso(time.time() - 60)}}
        with mock.patch.object(helmlib, "_top_proofs", return_value=proofs):
            self.assertEqual(self.cards(self.ship(name), prs), [])
            self.assertEqual(len(self.cards(self.ship(name), self.pr(name, "OPEN", head))), 1, "an open pull request is live work")
            self.g("checkout", "-q", name)
            self.write("later", "more\n", "work after the merge")
            self.g("checkout", "-q", "main")
            h._REFS.clear()
            self.assertEqual(len(self.cards(self.ship(name), prs)), 1, "the proof is of an older tip")

    def test_a_branch_that_moved_past_its_merged_pull_request_keeps_its_card(self):
        name = "claude/x/moved"
        head = self.branch(name)
        prs = self.pr(name, "MERGED", head)
        prs[str(self.top)][0]["mergedAt"] = helmlib.iso(time.time() - 3600)
        self.g("checkout", "-q", name)
        self.write("later", "more\n", "work after the merge")
        self.g("push", "-q", "origin", name)
        self.g("checkout", "-q", "main")
        self.assertEqual(len(self.cards(self.ship(name), prs)), 1)

    def test_a_leftover_local_copy_does_not_end_a_branch_that_moved_on_origin(self):
        name = "claude/x/origin-moved"
        head = self.branch(name)
        prs = self.pr(name, "MERGED", head)
        prs[str(self.top)][0]["mergedAt"] = helmlib.iso(time.time() - 3600)
        self.g("checkout", "-q", "--detach", name)
        moved = self.write("later", "more\n", "work after the merge")
        self.g("push", "-q", "origin", "HEAD:refs/heads/" + name)
        self.g("checkout", "-q", "main")
        self.assertEqual([self.g("rev-parse", r) for r in (name, "origin/" + name)], [head, moved])
        self.assertEqual(len(self.cards(self.ship(name), prs)), 1)

    def test_a_newer_relay_from_another_branch_is_judged_by_its_own(self):
        gone, live = "claude/x/first", "claude/x/second"
        prs = self.pr(gone, "CLOSED", self.branch(gone))
        self.branch(live)
        st = self.ship(gone)
        st["tasks"][0]["asks"][0].update(to="skipper", ask_head="x", repo=str(self.top), branch=live)
        self.assertEqual(len(self.cards(st, prs)), 1)
        for stamp, n in (({"to": None, "ask_head": None, "repo": str(self.top), "branch": None}, 1), ({"repo": "elsewhere", "branch": live}, 0)):
            st = dict(self.ship(gone), standing_asks=False, milestones=[])
            st["tasks"][0]["asks"][0].update(stamp)
            self.assertEqual(len(self.cards(st, prs)), n, "a relay that left its branch out is judged by no other: %s" % stamp)

    def test_a_standing_ask_relayed_before_relays_named_a_branch_ends_with_its_own(self):
        name, other = "claude/x/old-relay", "claude/x/old-live"
        prs = self.pr(name, "MERGED", self.branch(name))
        self.branch(other)
        for branch, n in ((name, 0), (other, 1)):
            events = [{"t": 1700000000, "task": "t0", "status": "waiting", "repo": str(self.top), "branch": branch},
                      {"t": 1700000001, "task": "t0", "status": "waiting", "ask": REL + "#D1", "to": None, "ask_head": "a" * 40, "repo": str(self.top),
                       "doc": str(self.top / REL), "summary": "Which route?", "mode": "ask"}]
            plan = {"id": "asks-1", "topic": "asks", "standing_asks": True, "repo": str(self.top), "created": 1700000000, "milestones": [],
                    "tasks": {"t0": {"title": "a question", "repo": str(self.top), "branch": branch, "deps": []}}}
            with mock.patch.object(helmlib, "load_plan", return_value=plan), mock.patch.object(helmlib, "events", return_value=events):
                st = helmlib.state("asks-1")
            self.assertIsNone(st["tasks"][0]["asks"][0]["branch"], "the old event names no branch")
            self.assertEqual(len(self.cards(st, prs)), n, branch)

    def test_refs_that_do_not_read_end_no_question(self):
        name = "claude/x/unread"
        prs = self.pr(name, "MERGED", self.branch(name))
        self.assertEqual(self.cards(self.ship(name), prs), [])
        with mock.patch.object(h, "_refs", return_value={}):
            self.assertEqual(len(self.cards(self.ship(name), prs)), 1)
        self.g("branch", "-qD", name)
        self.g("push", "-q", "origin", ":" + name)
        h._REFS.clear()
        self.assertEqual(self.cards(self.ship(name), prs), [], "deleted here and on origin, it still ended")

    def test_nothing_on_an_ordinary_ship_waits_on_a_question_that_ended(self):
        name = "claude/x/ship"
        head = self.branch(name)
        for state, col, waits in (("OPEN", h.board_columns()[0], 1), ("MERGED", "Parked / Relayed", 0)):
            st = self.ship(name)
            st.update(standing_asks=False, milestones=[])
            st["tasks"][0]["blockers"] = ["open ask %s#D1" % REL]
            h.over_asks(st, self.pr(name, state, head), set(), {})
            view = h.plan_view(st, public=False)
            task = [c for c in h.plan_cards(view) if c["kind"] == "task"][0]
            self.assertEqual((task["column"], len(task.get("blockers") or ()), view["totals"]["open_asks"]), (col, waits, waits), state)

    def test_a_step_gated_on_a_decision_stays_the_owners_beside_an_ended_question(self):
        import skipperlib
        name = "claude/x/gated"
        head = self.branch(name)
        for progress, col in ((skipperlib.OWNER_PROGRESS[0] + "docs/other.md#D2", h.board_columns()[0]), ("asked", "Parked / Relayed")):
            st = self.ship(name, progress=progress)
            st.update(standing_asks=False, milestones=[])
            h.over_asks(st, self.pr(name, "MERGED", head), set(), {})
            task = [c for c in h.plan_cards(h.plan_view(st, public=False)) if c["kind"] == "task"][0]
            self.assertEqual(task["column"], col, progress)

    def test_a_stripping_board_keeps_another_branchs_question(self):
        gone, live = "claude/x/old-strip", "claude/x/new-strip"
        prs, st = self.pr(gone, "MERGED", self.branch(gone)), self.ship(gone, guarded=True)
        self.branch(live)
        cache = self.box / "askcache"
        cache.mkdir()
        (cache / "asks.json").write_text(json.dumps({"asks": [{"repo": "demo", "branch": live, "rel": REL, "item": "D1", "title": "Which route?", "t": 1}]}))
        with mock.patch.object(helmlib, "board_strips", return_value=True), mock.patch.object(helmlib, "guard_unread", return_value=False):
            self.assertEqual(len(self.overview(st, prs)), 1)

    def test_a_picked_answer_the_run_has_not_pulled_is_no_locked_card(self):
        for text, locked in ((DOC % " A", False), (DOC % NOPICK, True), (DOC % "", False)):
            name = "claude/x/answered%d" % len(text)
            self.branch(name, text)
            got = h._ship_doc_fields({"repo": "demo", "branch": name, "rel": REL, "item": "D1"})
            self.assertTrue(got["hash"])
            self.assertIs(got["signed_only"], locked, text)

    def test_a_builders_letter_in_a_box_git_holds_stays_locked(self):
        for i, edited in enumerate((DOC % " A\n\n  > **Reopened.** no listed option picked", DOC % " A")):
            name = "claude/x/held%d" % i
            self.branch(name, DOC % NOPICK)
            self.g("checkout", "-q", name)
            self.write(REL, edited, "a builder's edit\n\nCo-Authored-By: Claude")
            self.g("push", "-q", "origin", name)
            self.g("checkout", "-q", "main")
            got = h._ship_doc_fields({"repo": "demo", "branch": name, "rel": REL, "item": "D1"})
            self.assertIs(got["signed_only"], True, edited)
            key, state = "demo@%s:%s" % (name, REL), {"receipts": {}, "drained": {}}
            env = {"v": 1, "id": "room", "kind": "answer", "key": key + "#D1", "hash": got["hash"], "text": "A", "at": 1700000000}
            h._drain_doc_saves(key, [(env, False, "Sam", "demo", name, REL, "D1")], state, time.time())
            self.assertEqual(state["receipts"]["room"]["state"], "refused", "the drain refuses what the card would have offered")

    def test_a_waiting_save_keeps_the_card(self):
        name = "claude/x/save"
        prs = self.pr(name, "MERGED", self.branch(name))
        self.assertEqual(len(self.cards(self.ship(name), prs, {("demo", name)})), 1)
        self.assertEqual(self.cards(self.ship(name), prs, {("other", name)}), [])
        relayed = "claude/x/save-relay"
        prs[str(self.top)] += self.pr(relayed, "MERGED", self.branch(relayed))[str(self.top)]
        for waits, n in ((name, 1), (relayed, 1), ("claude/x/none", 0)):
            st = self.ship(name)
            st["tasks"][0]["asks"][0].update(to="skipper", ask_head="x", repo=str(self.top), branch=relayed)
            self.assertEqual(len(self.cards(st, prs, {("demo", waits)})), n, waits)

    def test_the_public_and_the_private_cards_stay_paired(self):
        gone, live = "claude/x/gone", "claude/x/live"
        prs = self.pr(gone, "MERGED", self.branch(gone))
        self.branch(live)
        st, private = self.ship(gone, live, guarded=True), {}
        h.over_asks(st, prs, set(), {})
        public = h._ship_private(h.plan_cards(h.plan_view(st)), st, None, private)
        self.assertEqual([c["kind"] for c in public].count("ask"), 1)
        self.assertTrue(all("_ship" in c for c in public))
        self.assertEqual([private[c["_ship"]]["task"] for c in public if c["kind"] == "ask"], ["t1"])

    def overview(self, st, prs, rows=()):
        stub = self.box / "keel-status.py"
        stub.write_text("import json\nprint(json.dumps(%r))\n" % {"armed": True, "cards": list(rows)})
        env = {k: v for k, v in os.environ.items() if k != "PLAN_NO_GH"}
        with mock.patch.dict(os.environ, dict(env, PLAN_KEEL=str(stub), ASK_CACHE_DIR=str(self.box / "askcache")), clear=True), \
                mock.patch.object(helmlib, "prefetch_prs", return_value=prs), \
                mock.patch.object(helmlib, "list_plans", return_value=[st["id"]]), \
                mock.patch.object(helmlib, "state", side_effect=lambda *a, **k: json.loads(json.dumps(st))), \
                mock.patch.object(h, "peer_lookout_rows", return_value={}), mock.patch.object(h, "pr_cards", return_value=([], 0)):
            out = h.overview_state()
        return [c for col in out["columns"] for c in col["cards"] if c.get("kind") == "ask"]

    def test_the_board_reads_pull_requests_and_both_kinds_of_waiting_save_before_the_ships(self):
        name = "claude/x/board"
        prs, st = self.pr(name, "MERGED", self.branch(name)), self.ship(name)
        self.assertEqual(self.overview(st, prs), [])
        key = "demo@%s:%s" % (name, REL)
        row = {"doc": key, "id": "save:page:1", "event": "save", "items": ["D1"], "action": "gated", "answer_retry": True,
               "ts": time.time(), "card": "saved words wait for retry"}
        self.assertEqual(len(self.overview(st, prs, [row])), 1, "a page Save the lookout still retries")
        self.assertEqual(self.overview(st, prs, [dict(row, action="card", answer_retry=False)]), [])
        self.receipts["e1"] = {"id": "e1", "key": key + "#D1", "state": "retry", "answer_wait": True, "why": "main needs a PR"}
        self.assertEqual(len(self.overview(st, prs)), 1, "a board answer kept for retry")

    def test_a_demo_folder_under_docs_asks_nobody(self):
        for rel in ("docs/helm/demo/x.md", "docs/demo/x.md", "modules/helm/docs/topic/demo/deep/x.md"):
            self.assertTrue(helmlib.not_an_ask(rel), rel)
        for rel in ("docs/demo.md", "demo/docs/x.md", "demo/x.md", "docs/demo-day/x.md", "docs/helm/x.md"):
            self.assertFalse(helmlib.not_an_ask(rel), rel)

    def test_one_predicate_marks_the_card_and_refuses_the_rooms_answer(self):
        k, name = h._keel(), "claude/x/reopened"
        fields = lambda text: helmlib.doc_decisions(k, text, {"D1"})[1]["D1"]  # noqa: E731
        emptied = fields(DOC % "\n\n  > **Reopened.** no listed option picked")
        self.assertTrue(emptied["reopened"])
        self.assertIs(emptied["signed_only"], False, "an emptied box takes any answer, reopened or not")
        self.assertIs(fields(DOC % "")["signed_only"], False)
        text = DOC % NOPICK
        self.assertIs(fields(text)["signed_only"], True)
        self.assertIn("signed_only", h.ASK_FIELDS)
        self.assertIn("signed_only", h.SKIPPER_ASK_COPY)
        self.assertIn("signed_only", h.BOARD_SIG_KEYS)
        self.assertNotIn("signed_only", h.CARD_HASH_KEYS)
        self.branch(name, text)
        key = "demo@%s:%s" % (name, REL)

        def drain(eid, signed):
            env = {"v": 1, "id": eid, "kind": "answer", "key": key + "#D1", "hash": fields(text)["hash"], "text": "A", "at": 1700000000}
            state = {"receipts": {}, "drained": {}}
            h._drain_doc_saves(key, [(env, signed, "Sam", "demo", name, REL, "D1")], state, time.time())
            return state["receipts"][eid]
        before = self.g("rev-parse", "origin/" + name)
        room = drain("room-1", False)
        self.assertEqual(room["state"], "refused")
        self.assertIn("only %s's signed road releases it" % h._ask_mod().asklib.owner(), room["why"])
        self.g("fetch", "-q", "origin")
        self.assertEqual(self.g("rev-parse", "origin/" + name), before)
        self.assertEqual(drain("signed-1", True)["state"], "pushed")


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
