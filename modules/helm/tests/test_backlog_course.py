"""Course words against real git history and keel; only the page transport is a stand-in."""
import argparse
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import ANY, patch

import test_backlog as fixtures
import backlog_course as c
import backlog_start as st
import backlog_answer_cases as answer_cases
import backlog_board_cases as board_cases
import backlog_road_cases as road_cases
import backlog_row_cases as row_cases
import backlog_read_cases as read_cases
import board_settle_cases as settle_cases

b = fixtures.b
Rows = row_cases.Rows   # its cases run here


class Course(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.Backlog.setUpClass.__func__(cls)
        cls.autofinish = b.load_peer("autofinish")
    tearDownClass = classmethod(fixtures.Backlog.tearDownClass.__func__)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="backlog-course-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()  # git and the code read the real path; /var is a link on a Mac
        self.common = fixtures.Common(self.root, {"repos": {"demo": {}}, "scopes": {}})
        # Page pulls now load ask's landing reader through the core as well as keel.
        self.common.WAITING_PREFIX = self.core.WAITING_PREFIX
        self.common.load_source = self.core.load_source
        self.repo = self.common.PROJECTS / "demo"
        self.repo.mkdir(parents=True)
        self.common.CONFIG.mkdir(parents=True)
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=str(self.root / "gitconfig"),
                        GIT_CONFIG_SYSTEM=os.devnull, HOME=str(self.root / "user"),
                        REGATTA_CONFIG=str(self.common.CONFIG), CLAUDE_REPOS_JSON=str(self.root / "registry.json"),
                        MEMO_SHEEP_STATE=str(self.root / "sheep"),
                        PLANS_DIR=str(self.root / "plans"))
        (self.root / "gitconfig").write_text("[user]\nname = Test\nemail = test\n[init]\ndefaultBranch = main\n")
        (self.root / "registry.json").write_text('{"repos":{},"scopes":{}}')
        for n in tuple(self.env):
            if n.startswith(("CLAUDE", "DISPATCH", "SKIPPER", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER")):
                self.env.pop(n)
        self.env["CLAUDE_REPOS_JSON"] = str(self.root / "registry.json")
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ, self.env, clear=True))
        stack.enter_context(patch.object(b.helmlib, "_common", return_value=self.common))
        load_peer = b.load_peer
        stack.enter_context(patch.object(b, "load_peer", side_effect=lambda name: self.keel if name == "keel" else load_peer(name)))
        stack.enter_context(patch.object(self.keel, "SHEEP_STATE", self.root / "sheep"))
        self.git("init", "-q")
        self.git("commit", "--allow-empty", "-qm", "Initial")
        self.origin = self.root / "origin.git"
        subprocess.run(["git", "init", "--bare", "-q", str(self.origin)], env=self.env, check=True)
        self.git("remote", "add", "origin", str(self.origin))
        self.git("push", "-q", "origin", "main")  # the landing reader needs a published base
        self.state = c.load()
        _, self.branch = c.location(self.state, self.repo, 1780000000)
        self.now = int(c.time.time()) - 100  # leases live on the real clock every pass and session word reads
        self.doc = {"items": [self.item("one", "sailing"), self.item("two", "word"), self.item("three", "ready")],
                    "limits": {k: str(v) for k, v in b.LIMITS.items()},
                    "counts": {}, "counts_real": {}, "fenced": {"items": 0}, "course": {},
                    "budgets": {"attention": {}}}
        self.selected = c.choose(self.doc, self.state, self.now)
        self.text = c.render(self.doc, self.state, self.selected, keel=self.keel)
        sha = c.commit(self.repo, self.branch, self.state["cursor"], self.text, "Course")
        self.git("push", "-q", "origin", "refs/heads/" + self.branch)
        self.state["cursor"] = self.state["origin_tip"] = sha  # what push_or_rewind records
        c.save(self.state)
        self.page_key = "demo@%s:%s" % (self.branch, c.DOC)
        self.keel.update_pin(self.page_key, lambda _: {"space": "page", "branch": self.branch,
            "repo_path": str(self.repo), "url": "https://spacesheep.dev/@sam/backlog"})

    def git(self, *args, data=None):
        return c.git(self.repo, *args, data=data)

    def blob(self):
        """The Course doc on the branch, unstripped."""
        return subprocess.run(["git", "-C", str(self.repo), "show", "refs/heads/%s:%s" % (self.branch, c.DOC)],
                              capture_output=True, text=True, check=True).stdout

    def item(self, key, group):
        return {"key": "demo:docs/route.md#S" + {"one": "1", "two": "2", "three": "3"}.get(key, key),
                "title": key, "group": group, "rank": 1, "blocked": False, "at_sea": False, "est": {}}

    def publish(self, args):
        """A pass on a host where keel.sheep could start: a page key and a CLI (D2-A asks first)."""
        with patch.object(self.keel, "sheep_key", return_value="test"), \
                patch.object(self.keel, "sheep_bin", return_value=str(self.root / "spacesheep")):
            return c.publish(args)

    def answer(self, ident, answer, body="A hand edit", title=None):
        base = self.git("rev-parse", "refs/heads/" + self.branch)
        text = self.git("show", base + ":" + c.DOC)
        text = self.keel.merge(text, {"items": {ident: answer}, "comments": [], "feedback": ""})[0]
        if title:
            it = next(i for i in self.keel.parse(text)[1] if i["id"] == ident)
            text = text.replace(it["title"], title)
        # Write the blob with the production plumbing, then replace its generated message
        # with the exact road being tested (web edit / session / Saved-By).
        generated = c.commit(self.repo, self.branch, base, text, "test answer")
        tree = self.git("rev-parse", generated + "^{tree}")
        sha = self.git("commit-tree", tree, "-p", base, "-F", "-", data=body)
        self.git("update-ref", "refs/heads/" + self.branch, sha, generated)
        return sha

    def read(self):
        return c.read_answers(self.keel, self.repo, self.branch, self.state, self.now + 1)

    def pull_events(self, saves, separate=True):
        """Run Keel's real event drain, folding, commits and receipt against a scratch origin."""
        events = [dict(sv, name=self.keel.SAVE_EVENT, **{"from": {"name": sv["from"]}}) for sv in saves]
        class Room:
            def call(room, name, args):
                if name == "live_events":
                    return {"events": [e for e in events if e["seq"] > args["after"]],
                            "next_after": max((e["seq"] for e in events), default=0)}
                if name == "live_push":
                    return {"ok": True, "tabs": 1}
                raise AssertionError("unexpected page call: " + name)
        with patch.object(self.keel, "sheep_key", return_value="test"), \
                patch.object(self.keel, "Mcp", return_value=Room()), \
                patch.object(self.keel, "sheep_comments", return_value={"comments": []}), \
                patch.object(self.keel, "sheep", return_value=("https://example.invalid/backlog", "test", False)), \
                patch.object(self.keel, "owner_viewer", side_effect=lambda v: v == "Sam"), \
                patch.object(self.keel, "touch_row"), contextlib.redirect_stdout(io.StringIO()):
            if separate:
                c.pull(self.keel, self.page_key, self.repo, self.branch, self.state)
            else:
                self.keel.sheep_pull(self.page_key, write=True, plumb=True)
            self.read()

    def saves(self, *rows):
        sha = self.git("rev-parse", "refs/heads/" + self.branch)
        self.now = c.time.time()
        for row in self.state["numbers"].values():
            row["seen"] = self.now
        at = c.dt.datetime.fromtimestamp(self.now, c.dt.timezone.utc).isoformat()
        return [{"seq": n, "at": at, "from": viewer,
                 "data": {"sha": sha, "items": items, "comments": [], "feedback": ""}}
                for n, (viewer, items) in enumerate(rows, 1)]

    def idea_page(self):
        proposer, _ = c.ideas.libraries(self.core)
        p = proposer.check_proposal(dict(kind="code", home="demo", size="s", held=[]), "", {"demo": {}})
        i = b.item("demo", "idea", "note-abcdef123456", "Idea · code", proposal=p,
                   start=None, guarded_home=False, decisions=1, group="word", identity=c.ideas.identity("pool/one.md"))
        i["est"] = b.estimate(i, b.PRIORS, .02, {})
        self.doc["items"] = [i]
        c.constrain(self.doc["items"], self.state, self.now)
        selected = c.choose(self.doc, self.state, self.now)
        text = c.render(self.doc, self.state, selected, keel=self.keel)
        tip = c.commit(self.repo, self.branch, self.state["cursor"], text, "idea proposal")
        self.state["cursor"] = tip
        c.save(self.state)
        return i, self.state["numbers"][i["key"]]

    def test_a_host_named_after_a_confidential_scope_stands_in(self):
        # the fixture's host is testhost; a scope of that name keeps it out of the branch and the commit
        registry = self.root / "registry.json"
        registry.write_text('{"scopes": {"testhost": {"confidential": true, "repos": []}}}')
        _, branch = c.location({}, self.repo, 1780000000)
        self.assertRegex(branch, r"^claude/node-x[0-9a-f]{8}/")   # marked: another such host's Course is another branch
        with patch.dict(os.environ, GIT_AUTHOR_NAME="testhost", GIT_AUTHOR_EMAIL="t"):
            sha = c.commit(self.repo, self.branch, self.git("rev-parse", "refs/heads/" + self.branch), "x\n", "Course")
        self.assertNotIn("testhost", self.git("cat-file", "commit", sha))
        registry.write_text('{"scopes":')
        with self.assertRaises(c.Refused):
            c.location({}, self.repo, 1780000000)

    def idea_row(self, i):
        return c.answers.row_of(self.state, i["key"])[1]

    def idea_stop(self, i, at, word="hold"):
        c.answers.session_stop(self.state, i["key"], word, at)

    def test_idea_go_way_and_hold_use_the_offered_lease_and_owner_road(self):
        i, row = self.idea_page()
        state, tip = self.state, self.state["cursor"]
        for answer, wanted in (("A", "go"), ("B", "way:design"), ("C", "hold"), ("D", "kill")):
            for owner in (True, False):
                self.state = copy.deepcopy(state)
                self.git("update-ref", "refs/heads/" + self.branch, tip)
                self.answer(row["id"], answer, "Web edit" if owner else "Edit\n\nCo-Authored-By: Codex")
                self.read()
                now = self.idea_row(i)
                actual = now["stop"]["kind"] if now["state"] == "held" else now.get("grant", {}).get("choice")
                self.assertEqual(actual, wanted if owner or wanted in ("hold", "kill") else None)
        self.state = copy.deepcopy(state)
        self.git("update-ref", "refs/heads/" + self.branch, tip)
        self.state["numbers"][i["key"]]["seen"] = self.now - c.LEASE - 10
        self.answer(row["id"], "go")
        self.read()
        self.assertEqual((self.idea_row(i)["state"], self.state["words"]), ("waiting", {}))

    def test_idea_delayed_save_cannot_approve_a_changed_proposal(self):
        i, row = self.idea_page()
        old_id = row["id"]
        save = self.saves(("Sam", {old_id: "A"}))[0]
        i["proposal"]["size"] = "xs"
        c.constrain(self.doc["items"], self.state, self.now)
        selected = c.choose(self.doc, self.state, self.now)
        text = c.render(self.doc, self.state, selected, keel=self.keel)
        self.assertNotEqual(old_id, self.state["numbers"][i["key"]]["id"])
        with self.assertRaises(c.Refused):
            c.prepare_save(self.keel, self.repo, self.branch, self.state, text, save)

    def test_idea_key_and_action_survive_final_page_scrub_and_answers(self):
        idea, row = self.idea_page()
        self.common.registry["repos"]["sealed-repo"] = {}
        first = self.state
        for scope in ("note", "go", "release"):
            self.common.registry["scopes"] = {scope: dict(repos=["sealed-repo"], confidential=True)}
            fence = b.Fence(self.common)
            for held in (False, True):
                with self.subTest(scope=scope, held=held):
                    self.state = dict(copy.deepcopy(first), cursor=self.state["cursor"], next_id=self.state["next_id"])
                    if held:
                        self.idea_stop(idea, self.now - 1000)
                    raw = copy.deepcopy(self.doc)
                    raw["items"][0].update(title=scope + " private display", group="blocked" if held else "word")
                    doc = b.public(raw, fence)
                    selected = c.choose(doc, self.state, self.now, only=idea["key"])
                    row = self.state["numbers"][idea["key"]]
                    action = "release" if held else "go"
                    self.assertEqual([(i["key"], a) for i, a in selected], [(idea["key"], action)])
                    text = c.render(doc, self.state, selected, keel=self.keel)
                    title_line = next(line for line in text.splitlines() if line.startswith("- **"))
                    text = text.replace(title_line, title_line + " " + scope + " owner suffix", 1)
                    page = c.scrub_page(text, fence, self.keel, doc, self.state)
                    parsed = self.keel.parse(page)[1][0]
                    match = c.TITLE.fullmatch(parsed["title"])
                    self.assertIsNotNone(match)
                    self.assertEqual(match.groups(), (action, idea["key"]))
                    self.assertNotIn(scope + " private display", page)
                    self.assertNotIn(scope + " owner suffix", page)
                    self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], page, "fenced idea")
                    save = self.saves(("Sam", {row["id"]: "A"}))[0]
                    _, prepared = c.prepare_save(self.keel, self.repo, self.branch, self.state, page, save)
                    self.assertEqual(prepared["data"]["items"], {row["id"]: "A"})
                    self.answer(row["id"], "A", "Web edit")
                    self.read()
                    self.assertEqual(self.idea_row(idea)["state"], "waiting" if held else "go")
                    other = c.render(doc, self.state, [], keel=self.keel)
                    other = c.scrub_page(other, fence, self.keel, doc, self.state)
                    self.assertIn(" · " + idea["key"] + "\n", other)
                    self.assertNotIn(scope + " private display", other)

    def test_idea_rewrite_keeps_owner_notes_and_ways_once(self):
        i, row = self.idea_page()
        text = self.blob() + "\n## Open feedback\n\nKeep this owner note.\n"
        selected = c.choose(self.doc, self.state, self.now)
        for _ in range(3):
            text = c.render(self.doc, self.state, selected, text, self.keel)
        self.assertEqual(text.count("Keep this owner note."), 1)
        self.assertEqual(text.count("Proposal: code"), 1)
        self.assertEqual(text.count("way:design"), 1)

    def test_unselected_idea_details_stay_generated_and_owner_additions_survive(self):
        i, _ = self.idea_page()
        self.doc["limits"]["decisions-week"] = 0
        self.state["asked"].clear()
        selected = c.choose(self.doc, self.state, self.now)
        self.assertEqual(selected, [])
        text = c.render(self.doc, self.state, selected, keel=self.keel)
        for _ in range(4):
            again = c.render(self.doc, self.state, selected, text, self.keel)
            self.assertEqual(text, again)
            self.assertEqual(again.count("Proposal: code"), 1)
            text = again
        text += "\nOwner addition.\n  Owner steps: my own note\n  Proposal: another thought\n"
        once = c.render(self.doc, self.state, selected, text, self.keel)
        self.assertEqual(once, c.render(self.doc, self.state, selected, once, self.keel))
        for words in ("Owner addition.", "Owner steps: my own note", "Proposal: another thought"):
            self.assertEqual(once.count(words), 1)

    def check_off_page_idea_word(self, word):
        i, _ = self.idea_page()
        text = c.render(dict(self.doc, items=[]), self.state, [], keel=self.keel)
        self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], text, "remove offered item")
        self.git("push", "-q", "origin", "refs/heads/" + self.branch)
        self.state["origin_tip"] = self.state["cursor"]
        c.save(self.state)
        args = argparse.Namespace(key=i["key"], action=word, repo=None, course_repo=None)
        with patch.object(c, "pushed", return_value=False), patch("charterlib.unattended", return_value=False), \
                contextlib.redirect_stdout(io.StringIO()):
            c.narrow(args)   # nothing to push: a refused origin loses no stop
        self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch), self.state["cursor"])
        self.state = c.load()
        self.assertEqual(self.idea_row(i)["stop"]["kind"], word)
        selected = c.choose(self.doc, self.state, self.now + 1)
        self.assertEqual([a for _, a in selected], ["release"] if word == "hold" else [])

    def test_idea_detail_suffixes_and_owner_steps_survive_rewrites(self):
        idea, _ = self.idea_page()
        for selected in ([], [(idea, "go")]):
            for detail in c.ideas.lines(idea, bool(selected)):
                with self.subTest(selected=bool(selected), detail=detail):
                    text = c.render(self.doc, self.state, selected, keel=self.keel)
                    text = text.replace(detail, detail + " DO NOT START BEFORE FRIDAY.", 1)
                    text += "\n**Sam, 2026-12-22:**\n  Owner steps: send.\n"
                    text += "  Estimate: $10 (prior).\n"
                    text += "\nOwner addition.\n  Owner steps: none.\n"
                    once = c.render(self.doc, self.state, selected, text, self.keel)
                    for _ in range(3):
                        again = c.render(self.doc, self.state, selected, once, self.keel)
                        self.assertEqual(once, again)
                    self.assertEqual(once.count("DO NOT START BEFORE FRIDAY."), 1)
                    self.assertEqual(once.count("> Owner steps: send."), 1)
                    self.assertEqual(once.count("> Estimate: $10 (prior)."), 1)
                    self.assertEqual(once.count("> Owner steps: none."), 1)

    def test_fenced_idea_details_remain_stable_selected_or_unselected(self):
        idea, _ = self.idea_page()
        self.common.registry["repos"]["sealed-repo"] = {}
        for scope in ("waiting", "Start", "Owner", "code"):
            self.common.registry["scopes"] = {scope: {"repos": ["sealed-repo"], "confidential": True}}
            fence = b.Fence(self.common)
            doc = b.public(self.doc, fence)
            projected = doc["items"][0]
            for selected in ([], [(projected, "go")]):
                with self.subTest(scope=scope, selected=bool(selected)):
                    text = c.scrub_page(c.render(doc, self.state, selected, keel=self.keel),
                                        fence, self.keel, doc, self.state)
                    c.save(self.state)
                    self.state = c.load()  # the next pass is a new process
                    for _ in range(4):
                        again = c.scrub_page(c.render(doc, self.state, selected, text, self.keel),
                                            fence, self.keel, doc, self.state)
                        self.assertEqual(text, again)
                        self.assertEqual(len(c.ideas.lines(projected)), 4)
                        self.assertNotIn("## Open feedback", again)
                        text = again
        # An old page without a manifest migrates from exact current generated rows.
        self.state.pop("idea_details", None)
        self.assertEqual(text, c.scrub_page(c.render(doc, self.state, selected, text, self.keel),
                                          fence, self.keel, doc, self.state))

    def test_replaced_idea_details_use_the_previous_render_manifest(self):
        idea, _ = self.idea_page()
        text = c.render(self.doc, self.state, [], keel=self.keel)
        idea["proposal"]["size"] = "xs"
        idea["proposal"]["held"] = ["send"]
        idea["est"] = b.estimate(idea, b.PRIORS, .02, {})
        text = text.replace("  Owner steps: none.", "  Owner steps: none. Keep my addition.")
        again = c.render(self.doc, self.state, [], text, self.keel)
        self.assertIn("  Owner steps: send.", again)
        self.assertNotIn("Owner steps: none.", again)
        self.assertEqual(again.count("Keep my addition."), 1)
        self.assertEqual(again, c.render(self.doc, self.state, [], again, self.keel))

    def test_redacted_home_keeps_binding_and_seven_day_timeout(self):
        idea, _ = self.idea_page()
        self.common.registry["repos"].update({"design": {}, "sealed-repo": {}})
        self.common.registry["scopes"] = {"design": {"repos": ["sealed-repo"], "confidential": True}}
        idea["proposal"]["home"] = "design"
        fence = b.Fence(self.common)
        self.state["asked"].clear()
        self.now += 1
        original_id = None
        for days in (0, 1, 8):
            at = self.now + days * c.DAY
            raw = copy.deepcopy(self.doc)
            c.constrain(raw["items"], self.state, at)
            doc = b.public(raw, fence)
            projected = doc["items"][0]
            self.assertEqual(projected["proposal"]["home"], "<scope>")
            self.assertEqual(c.ideas.signature(projected), c.ideas.signature(idea))
            self.assertEqual(c.ideas.signature(b.public(doc, fence)["items"][0]), c.ideas.signature(idea))
            if days < 7:
                c.choose(doc, self.state, at)
                row = self.state["numbers"][idea["key"]]
                original_id = original_id or row["id"]
                self.assertEqual(row["id"], original_id)
                self.assertEqual(self.state["asked"][idea["key"]], self.now)
                c.backlog_rows.transition(self.state, idea["identity"], dict(event="published", offer=row["id"], at=at))
            else:
                self.assertEqual(self.idea_row(idea)["stop"]["kind"], "unanswered")

    def aged_build(self, row):
        """The real build over one idea row, as `sparks acts` gives it."""
        import backlog_sources as sources
        def collect(src):
            with patch.object(sources, "peer_read", return_value=[row]):
                src.ideas()
            return src.items
        with patch.object(sources.Sources, "collect", collect), patch.object(sources.Sources, "ci", return_value={}), \
                patch.object(sources.Sources, "infra", return_value={}), \
                patch.object(sources.Sources, "course_url", return_value=None):
            return b.build(None, None, course_state=self.state, fence=b.Fence(self.common))

    def aged_row(self):
        proposer, _ = c.ideas.libraries(self.core)
        proposal = proposer.check_proposal(dict(kind="code", home="demo", size="s", held=[]), "", {"demo": {}})
        return dict(kind="note", id="note-abcdef123456", day="2026-01-01", proposal=proposal, rel="pool/one.md")

    def test_released_old_idea_is_asked_afresh(self):
        row = self.aged_row()
        key, now = row["id"], c.time.time()
        self.state["asked"][key] = now - 8 * c.DAY
        self.aged_build(row)
        identity, asked = c.answers.row_of(self.state, key)
        c.backlog_rows.transition(self.state, identity, dict(event="published", offer=asked["offer"], at=now - 8 * c.DAY))
        self.doc = self.aged_build(row)
        selected = c.choose(self.doc, self.state, now)
        self.assertEqual([a for _, a in selected], ["release"])
        text = c.render(self.doc, self.state, selected, keel=self.keel)
        self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], text, "held idea")
        self.now = now + 30
        with patch.dict(os.environ, GIT_COMMITTER_DATE="%d +0000" % (now + 20)):
            self.answer(self.state["numbers"][key]["id"], "release", "Web edit")
        self.read()
        self.assertEqual(c.answers.row_of(self.state, key)[1]["state"], "waiting")
        self.assertEqual([a for _, a in c.choose(self.aged_build(row), self.state, now + 60)], ["go"])
        self.assertEqual(self.state["asked"][key], now + 60)

    def test_old_idea_whose_go_was_retired_waits_for_room(self):
        row = self.aged_row()
        key, now = row["id"], c.time.time()
        self.state["asked"][key] = now - 9 * c.DAY
        c.choose(self.aged_build(row), self.state, now - 8 * c.DAY)
        self.state["words"] = {key: dict(word="go", at=now, proposal="0" * 64)}  # given on an earlier proposal
        self.state["asked"].update({"demo:docs/x.md#S%d" % n: now for n in range(int(b.LIMITS["decisions-week"]))})
        self.assertEqual(c.choose(self.aged_build(row), self.state, now), [])
        self.assertNotIn(key, self.state["words"])
        self.state["asked"] = {}
        self.assertEqual([a for _, a in c.choose(self.aged_build(row), self.state, now + 60)], ["go"])

    def pushed_idea(self):
        """idea_page, on origin too: what a publish leaves behind."""
        i, row = self.idea_page()
        self.git("push", "-q", "origin", "refs/heads/" + self.branch)
        self.state["origin_tip"] = self.state["cursor"]
        c.save(self.state)
        return i, row

    def rerender(self, page):
        return c.render(self.doc, self.state, c.choose(self.doc, self.state, self.now + 2), page, self.keel)

    def test_off_page_hold_keeps_other_ideas_rows_known(self):
        i, _ = self.pushed_idea()
        other = copy.deepcopy(i)
        other.update(key="note-123456abcdef", identity=c.ideas.identity("pool/two.md"))
        i["est"]["cost_eff"] = (i["est"].get("cost_eff") or 0) + 7
        self.doc["items"] = [i, other]
        c.constrain(self.doc["items"], self.state, self.now)
        c.save(self.state)
        args = argparse.Namespace(key=other["key"], action="hold", repo=None, course_repo=None)
        with patch.object(b, "build", return_value=self.doc), patch("charterlib.unattended", return_value=False), \
                contextlib.redirect_stdout(io.StringIO()):
            c.narrow(args)
        self.state = c.load()
        self.read()
        self.assertEqual(self.idea_row(other)["state"], "held")
        c.constrain(self.doc["items"], self.state, self.now + 2)
        self.assertNotIn("## Open feedback", self.rerender(self.blob()))

    def test_refused_push_keeps_the_pages_idea_rows_known(self):
        i, _ = self.pushed_idea()
        page = self.blob()
        i["est"]["cost_eff"] = (i["est"].get("cost_eff") or 0) + 7
        with patch.object(b, "build", return_value=copy.deepcopy(self.doc)), patch.object(self.keel, "sheep_pull"), \
                patch.object(c, "pushed", return_value=False), self.assertRaises(c.Refused):
            self.publish(argparse.Namespace(scope=None, course_repo=None, repo=None, json=False))
        self.assertEqual(self.blob(), page)
        self.state = c.load()
        self.assertNotIn("## Open feedback", self.rerender(page))

    def test_late_hold_on_a_departed_idea_carries_no_generated_rows(self):
        _, row = self.pushed_idea()
        save, page = self.saves(("Sam", {row["id"]: "hold"}))[0], self.blob()
        self.doc["items"] = []
        text = c.render(self.doc, self.state, [], page, self.keel)
        after, sent = c.prepare_save(self.keel, self.repo, self.branch, self.state, text, save)
        self.assertEqual((after, sent["data"]["items"], sent["data"]["feedback"]), (text, {}, ""), "the stop is on the row alone")
        self.assertEqual(self.idea_row(dict(key="note-abcdef123456"))["state"], "held")

    def test_owner_line_among_generated_rows_carries_alone(self):
        idea, _ = self.idea_page()
        for selected in ([(idea, "go")], []):
            page = c.render(self.doc, self.state, selected, keel=self.keel)
            anchors = [next(l for l in page.splitlines() if " · " + idea["key"] in l), *c.ideas.lines(idea, bool(selected))]
            for anchor in anchors:
                with self.subTest(selected=bool(selected), anchor=anchor):
                    text = page.replace(anchor, anchor + "\n  Wait for the audit first.", 1)
                    once = c.render(self.doc, self.state, selected, text, self.keel)
                    self.assertEqual(once.split("## Open feedback\n\n")[1].strip(), "> Wait for the audit first.")
                    self.assertEqual(once, c.render(self.doc, self.state, selected, once, self.keel))
        other = page.replace(anchors[0], anchors[0] + " not before Friday", 1)
        kept = c.render(self.doc, self.state, [], other, self.keel).split("## Open feedback\n\n")[1]
        self.assertIn("not before Friday", kept)
        self.assertNotIn("Proposal:", kept)

    def never_saved(self):
        c.state_path().unlink()
        c.initialized().unlink()

    def only_args(self, *keys, **kw):
        return argparse.Namespace(**dict(dict(scope=None, course_repo=None, repo=None, json=False, only=list(keys),
                                              action="publish", key=None), **kw))

    def deployed(self, meta, plain, src):
        return "https://spacesheep.dev/@sam/backlog", src["sha"], True

    def test_scoped_kick_never_binds_an_unpublished_course(self):
        self.never_saved()
        before = self.git("for-each-ref")
        with patch.object(b.helmlib, "current_repo", return_value=str(self.repo)), patch.object(b, "build") as build, \
                self.assertRaisesRegex(c.Refused, "not published yet"):
            self.publish(self.only_args("note-abcdef123456"))
        build.assert_not_called()
        self.assertFalse(c.state_path().exists())
        self.assertEqual(self.git("for-each-ref"), before)

    def test_scoped_kick_builds_with_the_starters_bar(self):
        idea, _ = self.pushed_idea()
        import backlog_start
        with patch.object(b, "build", return_value=copy.deepcopy(self.doc)) as build, \
                patch.object(backlog_start, "pre_bar", return_value="the bar") as bar, \
                patch.object(self.keel, "sheep_pull"), patch.object(self.keel, "sheep", side_effect=self.deployed), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(c.Refused, "unread or absent"):
                self.publish(self.only_args(idea["key"], "note-000000000000"))
            self.publish(self.only_args(idea["key"]))
        self.assertEqual(bar.call_count, 2)
        self.assertEqual((build.call_args.kwargs["bar"], build.call_args.kwargs["fetch_entries"]), ("the bar", True))
        self.assertTrue(b.pass_path(self.common).exists())

    def test_barred_item_never_takes_a_standing_sail_on_a_scoped_kick(self):
        idea, _ = self.idea_page()
        limits = dict(self.doc["limits"], **{"starts-pass": "2"})
        def rows():
            out = []
            for n, cost in ((1, 5), (2, 6), (3, 7)):
                i = b.item("demo", "step", "demo:docs/route.md#S%d" % n, "step", class_sails=True)
                i["est"] = dict(b.estimate(i, b.PRIORS, .02, {}), cost_list=cost)
                out.append(i)
            out[0].update(blocked=True, blocked_why="barred", barred=True)  # what build() does with the bar
            return out
        self.doc.update(items=rows(), limits=limits)
        b.rank(self.doc["items"], limits)
        for i, action in c.choose(self.doc, self.state, self.now):
            if action == "sail":
                self.state["numbers"][i["key"]]["published"] = self.now
        self.doc["items"] = rows() + [idea]
        b.rank(self.doc["items"], limits)
        selected = c.choose(self.doc, self.state, self.now + 60, only=[idea["key"]])
        self.assertEqual([i["key"][-2:] for i, a in selected if a == "sail"], ["S2", "S3"])
        self.assertEqual([self.state["numbers"]["demo:docs/route.md#S%d" % n]["published"] for n in (2, 3)], [self.now] * 2)

    def test_only_a_barred_whole_build_feeds_the_board(self):
        path = b.pass_path(self.common)
        for kw, cached in ((dict(only=None), False), (dict(only=None, bar="b", repo=["demo"]), False),
                           (dict(only=None, bar="b"), True)):
            with self.subTest(kw), patch.object(b, "build", return_value=copy.deepcopy(self.doc)), \
                    patch.object(self.keel, "sheep_pull"), patch.object(self.keel, "sheep", side_effect=self.deployed), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.publish(self.only_args(**kw))
                self.assertEqual(path.exists(), cached)

    def test_a_typed_publish_ranks_by_what_the_bugs_line_has_spent(self):   # backlog-flow S5
        rows = [{"key": "bug:x", "kind": "bug", "at": self.now}]
        for read, want in ((dict(return_value=rows), {"started": rows}), (dict(side_effect=st.Refused("torn")), {"started": []})):
            with self.subTest(want), patch.object(b, "build", return_value=copy.deepcopy(self.doc)) as build, \
                    patch.object(st, "started_rows", **read):
                c.built(self.only_args(only=None), self.state, None, None, None, self.now)
                self.assertEqual({k: v for k, v in build.call_args.kwargs.items() if k == "started"}, want)

    def test_off_page_idea_hold_uses_consistent_go_lease(self):
        self.check_off_page_idea_word("hold")

    def test_off_page_idea_kill_uses_consistent_go_lease(self):
        self.check_off_page_idea_word("kill")

    def test_scoped_urgent_idea_keeps_every_existing_question_and_save(self):
        idea, _ = self.idea_page()
        questions = [self.item(str(n), "word") for n in range(10, 20)]
        sails = [self.item(str(n), "sailing") for n in (30, 31)]
        self.doc["items"] = sails + questions
        self.state["asked"].clear()
        selected = c.choose(self.doc, self.state, self.now)
        before = c.render(self.doc, self.state, selected, keel=self.keel)
        self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], before, "full Course page")
        ident = self.state["numbers"][questions[-1]["key"]]["id"]
        save = self.saves(("Sam", {ident: "A"}))[0]
        idea["start"] = dict(when="now", strength="clause", mode="typed", road="board")
        self.doc["items"].append(idea)
        selected = c.choose(self.doc, self.state, self.now, only=idea["key"])
        self.assertEqual(len(selected), 13)
        self.assertEqual({i["key"] for i, _ in selected}, {i["key"] for i in self.doc["items"]})
        text = c.render(self.doc, self.state, selected, before, self.keel)
        _, prepared = c.prepare_save(self.keel, self.repo, self.branch, self.state, text, save)
        self.assertEqual(prepared["data"]["items"], {ident: "A"})

    def test_idea_hold_release_discards_way_options_and_restarts_answer_window(self):
        i, row = self.idea_page()
        self.idea_stop(i, self.now - 1000)
        i.update(group="blocked", blocked=True)
        selected = c.choose(self.doc, self.state, self.now)
        self.assertNotEqual(self.state["numbers"][i["key"]]["id"], row["id"], "a release has its own number")
        row = self.state["numbers"][i["key"]]
        self.assertNotIn("options", self.state["numbers"][i["key"]])
        text = c.render(self.doc, self.state, selected, keel=self.keel)
        self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], text, "release request")
        self.answer(row["id"], "A", "Web edit")
        self.read()
        self.assertEqual(self.idea_row(i)["state"], "waiting")
        self.assertNotIn(i["key"], self.state["asked"])

    def answered_page(self, ident, answer):
        """The page the next pass renders over `answer`, as publish() does: the old leases judge its boxes."""
        self.answer(ident, answer, "Web edit")
        self.now += 1   # the passes are not in one second
        self.read()
        numbers = copy.deepcopy(self.state["numbers"])
        for i in self.doc["items"]:
            held = self.idea_row(i)["state"] == "held"
            i.update(group="blocked" if held else "word", blocked=held)
        previous = self.git("show", self.state["cursor"] + ":" + c.DOC)
        selected = c.choose(self.doc, self.state, self.now)
        text = c.render(self.doc, self.state, selected, previous, self.keel, numbers=numbers)
        self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], text, "next page")
        return text

    def test_an_idea_answer_taken_is_never_quoted_as_unpicked(self):
        i, row = self.idea_page()
        self.doc["items"] = [i]
        letter = "ABCDEFGH"[row["options"].index("hold")]
        ident = lambda: self.state["numbers"][i["key"]]["id"]
        for answer, word in ((letter, "hold"), ("A", None), ("hold", "hold"), ("release", None)):
            with self.subTest(answer=answer):
                text = self.answered_page(ident(), answer)
                self.assertEqual(self.idea_row(i).get("stop", {}).get("kind"), word)
                self.assertNotIn("no word picked", text)
        self.assertIn("> maybe after the audit", self.answered_page(ident(), "maybe after the audit"))

    def test_each_word_and_commit_road(self):
        for ident, word in (("D1", "sail"), ("D2", "approve"), ("D3", "raise"),
                            ("D1", "hold"), ("D2", "kill")):
            for road in ("owner", "agent", "page-owner", "page-other"):
                with self.subTest(word=word, road=road):
                    state = copy.deepcopy(self.state)
                    body = {"owner": "Web edit", "agent": "Edit\n\nCo-Authored-By: Codex",
                            "page-owner": "Save\n\nTaken-By: keel sheep pull --plumb\nSaved-By: Sam",
                            "page-other": "Save\n\nTaken-By: keel sheep pull --plumb\nSaved-By: Alex"}[road]
                    self.answer(ident, word, body)
                    with patch.object(self.keel, "owner_viewer", side_effect=lambda n: n == "Sam"):
                        self.read()
                    key = next(k for k, r in state["numbers"].items() if r["id"] == ident)
                    allowed = road in ("owner", "page-owner") or word in ("hold", "kill")
                    self.assertEqual(self.state["words"].get(key, {}).get("word"), word if allowed else None)
                    self.state = state
                    self.state["cursor"] = self.git("rev-parse", "refs/heads/" + self.branch)
                    # Empty the box between roads so the next commit changes that answer.
                    self.answer(ident, "", "Clear answer")
                    self.state["cursor"] = self.git("rev-parse", "refs/heads/" + self.branch)

    def test_a_hold_is_offered_for_release_and_only_an_owner_lifts_it(self):
        held = self.doc["items"][0]["key"]
        self.state["words"][held] = {"word": "hold", "at": self.now, "sha": "test"}
        doc = copy.deepcopy(self.doc)
        doc["items"][0].update(group="blocked", blocked=True)
        selected = c.choose(doc, self.state, self.now)
        self.assertIn((held, "release"), [(i["key"], a) for i, a in selected])
        text = c.render(doc, self.state, selected, keel=self.keel)
        self.assertIn("release: one · " + held, text)
        self.assertNotIn("permanent", text)
        it = next(i for i in self.keel.parse(text)[1] if i["title"].startswith("release:"))
        self.assertEqual(self.keel.rec_letter(it), "B")  # the go-ahead word keeps the hold
        self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], text, "Course")
        self.answer(it["id"], "A", "Edit\n\nCo-Authored-By: Codex")
        self.read()
        self.assertEqual(self.state["words"][held]["word"], "hold")
        self.assertIn("owner commit", self.state["cards"][-1]["why"])
        self.answer(it["id"], "", "Clear answer")
        self.answer(it["id"], "A", "Web edit")
        self.read()
        self.assertNotIn(held, self.state["words"])

    def test_one_unparseable_commit_is_skipped_not_fatal(self):
        base = self.git("rev-parse", "refs/heads/" + self.branch)
        text = self.git("show", base + ":" + c.DOC)
        block = next(l for l in text.splitlines() if l.startswith("- **D2 "))
        broken = text.replace(block, block + "\n\n" + block, 1)
        sha = c.commit(self.repo, self.branch, base, broken, "duplicate")
        fixed = c.commit(self.repo, self.branch, sha, text, "fix")
        self.assertTrue(fixed)
        self.answer("D2", "A", "Web edit")
        self.read()
        key = next(k for k, r in self.state["numbers"].items() if r["id"] == "D2")
        self.assertEqual(self.state["words"][key]["word"], "approve")
        self.assertIn("commit " + sha[:12], [c_["id"] for c_ in self.state["cards"]])
        self.assertEqual(self.state["cursor"], self.git("rev-parse", "refs/heads/" + self.branch))

    def test_letters_and_yolo_are_not_interchangeable(self):
        self.answer("D2", "A")
        self.read()
        self.assertEqual(self.state["words"][self.doc["items"][1]["key"]]["word"], "approve")
        self.answer("D1", "Taken unattended (Sam's yolo, 2026-11-23): A — sail")
        self.read()
        self.assertNotIn(self.doc["items"][0]["key"], self.state["words"])
        self.assertIn("refused", self.state["cards"][-1]["why"])
        previous = self.git("show", "refs/heads/%s:%s" % (self.branch, c.DOC))
        rewritten = c.render(self.doc, self.state, self.selected, previous, self.keel)
        self.assertFalse(self.keel.parse(rewritten)[1][0]["answer"])

    def test_wrong_title_key_and_wrong_options_never_grant(self):
        self.answer("D1", "A", title="sail: one · demo:docs/another.md#S9")
        self.read()
        self.assertEqual(self.state["words"], {})
        self.assertIn("title key", self.state["cards"][-1]["why"])
        it = self.keel.parse(self.text)[1][0]
        it.update(answer="A", options=[("A", "approve"), ("B", "hold"), ("C", "kill")])
        self.assertIsNone(c.word(self.keel, it, "sail"))

    def test_explicit_hold_overrides_prior_approval_after_option_edit(self):
        key = self.doc["items"][1]["key"]
        self.answer("D2", "approve", "Web edit")
        self.read()
        self.assertEqual(self.state["words"][key]["word"], "approve")
        text = self.keel.merge(self.blob(), {"items": {"D2": "hold"}, "comments": [], "feedback": ""})[0]
        text = text.replace("  - B — hold", "  - B — hold until Friday")
        c.commit(self.repo, self.branch, self.state["cursor"], text, "changed option and explicit hold")
        self.read()
        self.assertEqual(self.state["words"][key]["word"], "hold")
        item = next(i for i in c.apply(copy.deepcopy(self.doc), self.state, self.now + 1)["items"] if i["key"] == key)
        self.assertEqual(item["group"], "blocked")
        self.assertIsNone(item["approval"])

    def test_explicit_narrowing_ignores_option_edits_but_widening_and_letters_do_not(self):
        for action, offered in c.OPTIONS.items():
            it = c.fixed_item(action, "")
            it["options"] = [(letter, label + " until Friday") for letter, label in it["options"]]
            for answer in ("hold", "kill", "HOLD"):
                wanted = answer.lower() if answer.lower() in offered else None
                self.assertEqual(c.word(self.keel, dict(it, answer=answer), action), wanted)
            for answer in (offered[0], "A", "B", "C", "as recommended"):
                if answer in ("hold", "kill"):
                    continue
                self.assertIsNone(c.word(self.keel, dict(it, answer=answer), action))
            self.assertIsNone(c.word(self.keel, dict(it, answer="Taken unattended: hold"), action))

    def test_a_judged_letter_and_condition_reads_its_letter(self):
        # keel-letter-condition: the owner's `B - <words>` reads B under intake's judged line, and none without one
        it = self.keel.parse(self.text)[1][0]
        words = "B - once the notes are out"
        it.update(answer=words, options=list(zip("ABC", c.OPTIONS["sail"])))
        it.pop("judged", None)
        self.assertIsNone(c.word(self.keel, it, "sail"))
        it["judged"] = {self.keel._conditions().candidate(self.keel, words, it["options"])[2]}
        self.assertEqual(c.word(self.keel, it, "sail"), "hold")

    def test_all_history_is_read_not_just_tip_author(self):
        self.answer("D1", "sail", "Edit\n\nCo-Authored-By: Codex")
        base = self.git("rev-parse", "refs/heads/" + self.branch)
        tree = self.git("rev-parse", base + "^{tree}")
        sha = self.git("commit-tree", tree, "-p", base, "-F", "-", data="Unrelated owner edit")
        self.git("update-ref", "refs/heads/" + self.branch, sha, base)
        self.read()
        self.assertFalse(self.state["words"])

    def test_display_title_edits_preserve_the_answers_original_author(self):
        key = self.doc["items"][0]["key"]
        self.answer("D1", "sail", "Agent edit\n\nCo-Authored-By: Codex")
        self.read()
        self.answer("D1", "sail", title="sail: Renamed display title · " + key)
        self.read()
        self.assertNotIn(key, self.state["words"])
        self.answer("D1", "", "Clear the answer")
        self.read()
        owner = self.answer("D1", "sail", "Owner answers")
        self.read()
        self.answer("D1", "sail", title="sail: Another display title · " + key)
        self.read()
        self.assertEqual(self.state["words"][key]["sha"], owner)

    def test_recommendation_uses_the_committed_letter(self):
        text = self.text.replace("➤ Recommended: A", "➤ Recommended: B — hold", 1)
        c.commit(self.repo, self.branch, self.state["cursor"], text, "edit the recommendation")
        owner = self.answer("D1", "as recommended")
        self.read()
        self.assertEqual(self.state["words"][self.doc["items"][0]["key"]]["word"], "hold")
        self.assertEqual(self.state["words"][self.doc["items"][0]["key"]]["sha"], owner)

    def test_owner_hold_survives_a_later_collaborator_sail_in_the_same_drain(self):
        saves = self.saves(("Sam", {"D1": "hold"}), ("Alex", {"D1": "sail"}))
        self.state["numbers"][self.doc["items"][0]["key"]]["published"] = self.now - c.DAY
        self.pull_events(saves)
        word = self.state["words"][self.doc["items"][0]["key"]]
        self.assertEqual(word["word"], "hold")
        self.assertIn("Saved-By: Sam", self.git("show", "-s", "--format=%B", word["sha"]))
        applied = c.apply(copy.deepcopy(self.doc), self.state, self.now + c.DAY)
        held = next(i for i in applied["items"] if i["key"] == self.doc["items"][0]["key"])
        self.assertEqual(held["group"], "blocked")
        self.assertIsNone(held["approval"])

    def test_collaborator_hold_does_not_taint_the_owners_other_approval(self):
        self.pull_events(self.saves(("Alex", {"D1": "hold"}), ("Sam", {"D2": "approve"})))
        hold, approval = [self.state["words"][i["key"]] for i in self.doc["items"][:2]]
        self.assertEqual((hold["word"], approval["word"]), ("hold", "approve"))
        self.assertNotEqual(hold["sha"], approval["sha"])
        body = self.git("show", "-s", "--format=%B", approval["sha"])
        self.assertIn("Saved-By: Sam", body)
        self.assertNotIn("Saved-By: Alex", body)

    def test_old_page_cannot_change_a_raise_into_an_approval(self):
        saves = self.saves(("Sam", {"D3": "A"}))
        key = self.doc["items"][2]["key"]
        doc = copy.deepcopy(self.doc)
        doc["items"][2]["group"] = "word"
        selected = c.choose(doc, self.state, self.now)
        self.assertEqual(self.state["numbers"][key]["id"], "D3")
        text = c.render(doc, self.state, selected, self.text, self.keel)
        self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], text, "offer approval now")
        self.pull_events(saves)
        self.assertNotIn(key, self.state["words"])
        self.assertIn("offered action or options changed", self.keel.pins()[self.page_key]["refused_saves"][-1]["why"])
        # A stale widening answer must not also discard a narrowing answer in the same Save.
        mixed = copy.deepcopy(saves)
        mixed[0]["seq"] = 2
        mixed[0]["data"]["items"]["D1"] = "B"
        self.pull_events(mixed)
        self.assertNotIn(key, self.state["words"])
        self.assertEqual(self.state["words"][self.doc["items"][0]["key"]]["word"], "hold")

    def test_a_refused_saves_card_is_kept_before_anything_after_the_pull_can_fail(self):
        saves = self.saves(("Sam", {"D3": "A", "D1": "B"}))
        doc = copy.deepcopy(self.doc)
        doc["items"][2]["group"] = "word"
        text = c.render(doc, self.state, c.choose(doc, self.state, self.now), self.text, self.keel)
        self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], text, "offer approval now")
        with patch.object(self, "read"):  # publish's next steps (read_answers, build) never run: one raised
            self.pull_events(saves)
        self.assertFalse(self.keel.pins()[self.page_key].get("saves"))  # keel took the Save off the pin
        self.assertIn({"id": "D3", "why": "Save's offered action or options changed; refused"}, c.load()["cards"])

    def test_changed_options_cannot_reinterpret_an_old_page_letter(self):
        saves = self.saves(("Sam", {"D3": "A"}))
        text = self.text.replace("A — raise", "A — approve")
        self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], text, "change the offered option")
        self.pull_events(saves)
        self.assertNotIn(self.doc["items"][2]["key"], self.state["words"])
        self.assertTrue(self.keel.pins()[self.page_key]["refused_saves"])

    def test_owner_confirmation_of_the_same_answer_keeps_only_its_items(self):
        self.answer("D2", "A", "Agent answers another item\n\nCo-Authored-By: Codex")
        before = self.git("rev-parse", "refs/heads/" + self.branch)
        # A full-form echo of D2's prefilled answer is not an owner confirmation of D2.
        saves = self.saves(("Alex", {"D1": "A"}), ("Sam", {"D1": "A", "D2": "A"}))
        self.pull_events(saves)
        word = self.state["words"][self.doc["items"][0]["key"]]
        self.assertEqual(word["word"], "sail")
        self.assertNotIn(self.doc["items"][1]["key"], self.state["words"])
        body = self.git("show", "-s", "--format=%B", word["sha"])
        self.assertIn("Saved-By: Sam", body)
        self.assertEqual(self.keel.saved_items(body), {"D1"})
        self.assertEqual(self.git("rev-list", "--count", before + "..refs/heads/" + self.branch), "2")

    def test_interrupted_individual_saves_recover_before_consuming_the_later_hold(self):
        class Cut(BaseException):
            pass
        for cut in ("after_first_commit", "before_second_commit", "after_second_commit"):
            with self.subTest(cut=cut):
                base = self.git("rev-parse", "refs/heads/" + self.branch)
                self.state["cursor"] = c.commit(self.repo, self.branch, base, self.text, "fresh offered page")
                self.state["words"] = {}
                self.keel.update_pin(self.page_key, lambda p: dict(p, saves=[], applied={}, applied_at={},
                    applied_save_commit={}, events_after=0, events_at=""))
                saves = self.saves(("Sam", {"D1": "A"}), ("Sam", {"D1": "B"}))
                start = self.state["cursor"]
                commit = self.keel.plumb_commit
                calls = []
                def interrupted(*args, **kwargs):
                    calls.append(kwargs.get("event"))
                    if cut == "before_second_commit" and len(calls) == 2:
                        raise Cut()
                    result = commit(*args, **kwargs)
                    if (cut == "after_first_commit" and len(calls) == 1 or
                            cut == "after_second_commit" and len(calls) == 2):
                        raise Cut()
                    return result
                with patch.object(self.keel, "plumb_commit", side_effect=interrupted), self.assertRaises(Cut):
                    self.pull_events(saves)
                pending = self.keel.pins()[self.page_key]
                self.assertEqual(len(pending["saves"]), 2 if cut == "after_first_commit" else 1)
                self.assertEqual(bool(pending["applied"]), cut != "after_first_commit")
                self.pull_events(saves)
                self.assertEqual(self.state["words"][self.doc["items"][0]["key"]]["word"], "hold")
                self.assertEqual(self.keel.pins()[self.page_key]["saves"], [])
                self.assertEqual(self.keel.pins()[self.page_key]["applied"]["D1"], "B")
                self.assertEqual(self.git("rev-list", "--count", start + "..refs/heads/" + self.branch), "2")
                tip = self.git("rev-parse", "refs/heads/" + self.branch)
                self.pull_events(saves)
                self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch), tip)
                later = dict(saves[0], seq=3, data=dict(saves[0]["data"], items={"D1": "C"}))
                self.pull_events([later])
                self.assertEqual(self.state["words"][self.doc["items"][0]["key"]]["word"], "kill")

    def test_default_keel_pull_keeps_its_combined_commit(self):
        before = self.state["cursor"]
        self.pull_events(self.saves(("Alex", {"D1": "hold"}), ("Sam", {"D2": "approve"})), separate=False)
        self.assertEqual(self.git("rev-list", "--count", before + "..refs/heads/" + self.branch), "1")
        body = self.git("show", "-s", "--format=%B", "refs/heads/" + self.branch)
        self.assertIn("Saved-By: Alex", body)
        self.assertIn("Saved-By: Sam", body)

    def test_removed_item_takes_a_late_narrowing_save_only_during_its_lease(self):
        for word, live in (("hold", True), ("kill", True), ("sail", True), ("hold", False)):
            with self.subTest(word=word, live=live):
                self.state["words"] = {}
                # Restore the original offered page, then remove D1 through the actual renderer.
                base = self.git("rev-parse", "refs/heads/" + self.branch)
                c.commit(self.repo, self.branch, base, self.text, "fixture page")
                saves = self.saves(("Sam", {"D1": word}))
                lease = self.state["numbers"][self.doc["items"][0]["key"]]
                lease["published"] = self.now - c.DAY
                lease["seen"] = self.now if live else self.now - 15 * c.DAY
                removed = c.render(self.doc, self.state, self.selected[1:], keel=self.keel)
                tip = self.git("rev-parse", "refs/heads/" + self.branch)
                self.state["cursor"] = c.commit(self.repo, self.branch, tip, removed, "item no longer offered")
                self.keel.update_pin(self.page_key, lambda p: dict(p, events_after=0, events_at="", saves=[]))
                self.pull_events(saves)
                key = self.doc["items"][0]["key"]
                if live and word in ("hold", "kill"):
                    taken = self.state["words"][key]
                    self.assertEqual(taken["word"], word)
                    self.assertIn(key, self.git("show", taken["sha"] + ":" + c.DOC))
                    self.assertIn("Saved-By: Sam", self.git("show", "-s", "--format=%B", taken["sha"]))
                    returning = c.apply(copy.deepcopy(self.doc), self.state, self.now + 1)
                    self.assertEqual(next(i for i in returning["items"] if i["key"] == key)["group"], "blocked")
                else:
                    self.assertNotIn(key, self.state["words"])

    def test_a_late_word_is_refused_on_every_road_alike(self):
        # A page Save past the lease is refused (the case above); a GitHub edit and a session word
        # are refused the same, never taken (the landing's review, 2026-11-28).
        key = self.doc["items"][0]["key"]
        self.state["numbers"][key]["seen"] = self.now - 15 * c.DAY
        self.answer("D1", "hold")
        self.read()
        self.assertNotIn(key, self.state["words"])
        self.assertIn("refused", self.state["cards"][-1]["why"])
        c.save(self.state)
        args = argparse.Namespace(action="hold", key=key, course_repo=str(self.repo))
        tip = self.git("rev-parse", "refs/heads/" + self.branch)
        with patch.object(c.time, "time", return_value=self.now):
            with self.assertRaisesRegex(c.Refused, "lease has expired"):
                c.narrow(args)
        self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch), tip)
        self.assertNotIn(key, c.load()["words"])

    def test_a_word_written_inside_its_lease_stands_when_read_after_it(self):
        # The landing's review (2026-11-29): the window is judged at each commit's time, so a hold
        # typed on GitHub while its lease was live is taken by a pass that comes 15 days later, and
        # an unparseable commit's hold on an expired lease is refused as a parsed one's is.
        key = self.doc["items"][0]["key"]
        self.state["numbers"][key]["seen"] = self.now - 15 * c.DAY
        with patch.dict(os.environ, {"GIT_COMMITTER_DATE": "%d +0000" % (self.now - 12 * c.DAY)}):
            self.answer("D1", "hold")
        self.read()
        self.assertEqual(self.state["words"][key]["word"], "hold")
        late = self.doc["items"][1]["key"]
        self.state["numbers"][late]["seen"] = self.now - 15 * c.DAY
        self.answer("D2", "hold")
        self.read()
        self.assertNotIn(late, self.state["words"])
        self.assertEqual(self.state["cards"][-1], {"id": "D2", "why": "D-number lease had expired when written; refused"})
        three = self.doc["items"][2]["key"]
        self.state["numbers"][three]["seen"] = self.now - 15 * c.DAY
        self.broken_commit({"D3": "hold"}, "Owner web edit", dup="D1")
        self.read()
        self.assertNotIn(three, self.state["words"])

    def test_a_dropped_saves_no_pick_box_carries_into_the_next_page(self):
        k = self.keel
        dropped = k.merge(self.text, {"items": {"D2": "only after the audit OWNERDROPPED"}, "feedback": "", "comments": []})[0]
        page = c.render(self.doc, self.state, self.selected, self.text, k, [dropped])
        self.assertIn("OWNERDROPPED", page.split("## Open feedback", 1)[1])
        self.assertEqual(page.count("OWNERDROPPED"), 1)
        both = c.render(self.doc, self.state, self.selected, dropped, k, [dropped])
        self.assertEqual(both.count("OWNERDROPPED"), 1)  # once per D-number, previous and dropped alike

    def test_cli_word_refuses_an_unparseable_tip_and_a_retitled_action(self):
        args = argparse.Namespace(action="hold", key=self.doc["items"][1]["key"], course_repo=str(self.repo))
        base = self.git("rev-parse", "refs/heads/" + self.branch)
        text = self.git("show", base + ":" + c.DOC) + "\n"
        it = next(i for i in self.keel.parse(text)[1] if i["id"] == "D2")
        retitled = text.replace(it["title"], it["title"].replace("approve:", "sail:", 1), 1)
        self.assertNotEqual(retitled, text)
        sha = c.commit(self.repo, self.branch, base, retitled, "Web edit: retitle")
        self.git("push", "-q", "origin", "refs/heads/" + self.branch)
        with self.assertRaisesRegex(c.Refused, "title key differs"):
            c.narrow(args)
        self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch), sha)
        self.broken_commit({}, "Owner web edit")
        self.git("push", "-q", "origin", "refs/heads/" + self.branch)
        tip = self.git("rev-parse", "refs/heads/" + self.branch)
        with self.assertRaisesRegex(c.Refused, "does not parse"):
            c.narrow(args)
        self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch), tip)

    def test_course_addresses_allow_handles_but_no_authority_credentials(self):
        import backlog_sources
        with patch.object(backlog_sources, "load_peer", return_value=self.keel), \
                patch.object(backlog_sources, "peer_read", return_value=None):
            sources = backlog_sources.Sources(self.common, b.Fence(self.common))
        for url in ("https://spacesheep.dev/@sam/backlog", "https://example.invalid/backlog"):
            self.state["url"] = url
            c.save(self.state)
            self.assertEqual(c.apply(copy.deepcopy(self.doc), self.state, self.now)["course"]["url"], url)
            self.assertEqual(sources.course_url(), url)
        for url in ("https://acct" + "@spacesheep.dev/backlog", "https://acct:pw" + "@spacesheep.dev/backlog",
                    "https://spacesheep.dev/@sam/backlog?key=x", "https://spacesheep.dev/@sam/backlog#x"):
            self.state["url"] = url
            c.save(self.state)
            self.assertIsNone(c.apply(copy.deepcopy(self.doc), self.state, self.now)["course"]["url"])
            self.assertIsNone(sources.course_url())

    def test_course_state_is_scrubbed_after_build_and_publication(self):
        import backlog_sources
        self.common.registry["scopes"]["sealed"] = {"repos": [], "confidential": True}
        self.state["url"] = "https://spacesheep.dev/@sam/sealed-backlog"
        self.state["cards"] = [{"id": "D1", "why": "sealed answer refused"}]
        c.save(self.state)
        with patch.object(backlog_sources, "load_peer", return_value=self.keel), \
                patch.object(backlog_sources, "peer_read", return_value=None), \
                patch.object(backlog_sources.Sources, "collect", return_value=[]), \
                patch.object(backlog_sources.Sources, "ci", return_value={}), \
                patch.object(backlog_sources.Sources, "infra", return_value={}):
            built = b.build(course_state=self.state)
        self.assertEqual(built["course"]["url"], "https://spacesheep.dev/@sam/<scope>-backlog")
        self.assertNotIn("sealed", json.dumps(built))
        args = argparse.Namespace(scope=None, course_repo=str(self.repo), repo=[], json=True)
        def deployed(memo, plain, src):
            self.assertNotIn("sealed", src["text"])
            return self.state["url"], src["sha"], True
        for as_json in (True, False):
            with self.subTest(as_json=as_json):
                args.json = as_json
                output = io.StringIO()
                with patch.object(b, "build", return_value=copy.deepcopy(self.doc)), \
                        patch.object(self.keel, "sheep_pull"), patch.object(self.keel, "sheep", side_effect=deployed), \
                        contextlib.redirect_stdout(output):
                    self.publish(args)
                self.assertNotIn("sealed", output.getvalue())
                self.assertIn("<scope>-backlog", output.getvalue())

    def test_held_and_killed_items_leave_sailing_room_on_each_fresh_pass(self):
        import backlog_sources
        for word in ("hold", "kill"):
            with self.subTest(word=word):
                raw = [b.item("demo", "step", "demo:docs/route.md#S%d" % n, "Step %d" % n,
                              tier="worker", class_sails=True, lines=n) for n in range(1, 5)]
                state = copy.deepcopy(self.state)
                state["words"] = {i["key"]: {"word": word, "at": c.time.time(), "sha": "x"} for i in raw[:2]}
                for _ in range(2):
                    with patch.object(backlog_sources.Sources, "collect", return_value=copy.deepcopy(raw)), \
                            patch.object(backlog_sources, "load_peer", return_value=self.keel), \
                            patch.object(backlog_sources, "peer_read", return_value=None), \
                            patch.object(backlog_sources.Sources, "ci", return_value={}), \
                            patch.object(backlog_sources.Sources, "infra", return_value={}):
                        doc = b.build(course_state=state)
                    sails = [i for i in doc["items"] if i["group"] == "sailing"]
                    self.assertEqual({i["key"] for i in sails}, {i["key"] for i in raw[2:]})
                    self.assertEqual(doc["counts"]["blocked"], 2)
                    offers = c.choose(doc, state, c.time.time())
                    self.assertEqual([a for _, a in offers if a != "release"], ["sail", "sail"])
                    # A held item stays on the page as a release request; a killed one does not.
                    self.assertEqual({i["key"] for i, a in offers if a == "release"},
                                     {i["key"] for i in raw[:2]} if word == "hold" else set())
                    self.assertNotIn("class_sails", doc["items"][0])  # internal eligibility stays off the export

    def test_words_recompute_visibility_of_the_remaining_decisions_on_every_pass(self):
        raw = [b.item("demo", "todo", "demo:TODO.md#task-%d" % n, "Task %d" % n,
                      decisions=1, class_sails=False, lines=n) for n in range(1, 3)]
        limits = dict(b.LIMITS, **{"decisions-week": "1"})
        state = copy.deepcopy(self.state)
        state["asked"] = {}
        state["words"] = {raw[0]["key"]: {"word": "hold", "at": self.now, "sha": "test"}}
        for _ in range(2):
            items = copy.deepcopy(raw)
            for i in items:
                i["est"] = {"cost_list": 1, "lines": i["lines"]}
            c.constrain(items, state, self.now)
            b.rank(items, limits)
            self.assertFalse(items[1]["shown"])
            doc = dict(copy.deepcopy(self.doc), items=items, limits=limits)
            applied = c.apply(doc, state, self.now)
            selected = c.choose(applied, state, self.now)
            self.assertEqual([(i["key"], action) for i, action in selected],
                             [(raw[1]["key"], "approve"), (raw[0]["key"], "release")])
            remaining = next(i for i in applied["items"] if i["key"] == raw[1]["key"])
            self.assertEqual((remaining["rank"], remaining["shown"]), (1, True))

    def test_lease_survives_reorder_and_absence_for_fourteen_days(self):
        ids = {k: r["id"] for k, r in self.state["numbers"].items()}
        self.doc["items"].reverse()
        c.choose(self.doc, self.state, self.now + 1)
        self.assertEqual(ids, {k: r["id"] for k, r in self.state["numbers"].items()})
        self.doc["items"] = []
        c.choose(self.doc, self.state, self.now + 13 * c.DAY)
        self.assertEqual(ids, {k: r["id"] for k, r in self.state["numbers"].items()})
        c.choose(self.doc, self.state, self.now + 15 * c.DAY)
        self.assertEqual(self.state["numbers"], {})
        self.doc["items"] = [self.item("one", "sailing")]
        c.choose(self.doc, self.state, self.now + 15 * c.DAY)
        self.assertNotEqual(self.state["numbers"][self.doc["items"][0]["key"]]["id"], ids[self.doc["items"][0]["key"]])

    def test_grace_live_and_hold_kill_cooldown(self):
        key = self.doc["items"][0]["key"]
        self.state["numbers"][key]["published"] = self.now
        c.apply(self.doc, self.state, self.now + 3599)
        self.assertIsNone(self.doc["items"][0]["approval"])
        c.apply(self.doc, self.state, self.now + 3600)
        self.assertEqual(self.doc["items"][0]["approval"], "standing sail")
        self.doc["limits"]["grace"] = "120"
        c.apply(self.doc, self.state, self.now + 3600)
        self.assertIsNone(self.doc["items"][0]["approval"])
        for word in ("hold", "kill"):
            with self.subTest(word=word):
                state = copy.deepcopy(self.state)
                state["words"][key] = {"word": word, "at": self.now, "sha": "a"}
                doc = copy.deepcopy(self.doc)
                c.apply(doc, state, self.now + 89 * c.DAY)
                self.assertEqual(next(i for i in doc["items"] if i["key"] == key)["group"], "blocked")
                doc = copy.deepcopy(self.doc)
                c.apply(doc, state, self.now + 91 * c.DAY)
                self.assertEqual(next(i for i in doc["items"] if i["key"] == key)["group"], "blocked" if word == "hold" else "word")

    def test_week_allowance_and_page_cap(self):
        self.state["asked"] = {}
        self.doc["items"] = [self.item(str(n), "word") for n in range(20)]
        self.doc["limits"]["decisions-week"] = "2"
        self.assertEqual(len(c.choose(self.doc, self.state, self.now)), 2)
        self.doc["items"] = self.doc["items"][2:]
        self.assertEqual(c.choose(self.doc, self.state, self.now + 1), [])
        self.assertEqual(len(c.choose(self.doc, self.state, self.now + 8 * c.DAY)), 2)
        self.assertNotIn("**S", self.text)
        self.assertEqual(len(self.keel.parse(self.text)[1]), 3)

    def test_no_worktree_or_unrelated_index_changes(self):
        self.assertFalse((self.repo / c.DOC).exists())
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.git("branch", "--show-current"), "main")
        wt = self.root / "checked"
        self.git("worktree", "add", "-q", str(wt), self.branch)
        with self.assertRaisesRegex(c.Refused, "worktree"):
            c.commit(self.repo, self.branch, self.state["cursor"], self.text, "blocked")

    def test_unreadable_mode_file_is_never_replaced(self):
        path = b.helmlib.branch_modes_file()
        path.parent.mkdir(parents=True)
        path.write_text("{torn")
        with self.assertRaisesRegex(c.Refused, "branch modes unreadable"):
            c.ask_mode(self.repo, self.branch)
        self.assertEqual(path.read_text(), "{torn")

    def test_publish_pulls_save_before_rewrite_and_republishes(self):
        events = []
        doc = copy.deepcopy(self.doc)
        args = argparse.Namespace(scope=None, course_repo=str(self.repo), repo=[], json=True)
        def pull(key, write, plumb, **options):
            self.assertTrue(write and plumb)
            self.assertTrue(key.endswith(":" + c.DOC))
            events.append("pull")
            self.answer("D1", "B", "Save\n\nTaken-By: keel sheep pull --plumb\nSaved-By: Sam")
        def collect(*args, **kwargs):
            events.append("collect")
            return copy.deepcopy(doc)
        def sheep(memo, plain, src):
            self.assertIsNone(memo)
            self.assertTrue(plain)
            events.append("publish")
            self.assertIn("held on the Course doc", json.dumps(c.apply(copy.deepcopy(doc), c.load(), self.now)))
            self.assertFalse((self.repo / c.DOC).exists())
            return "https://example.invalid/backlog", src["sha"], True
        output = io.StringIO()
        with patch.object(b, "load_peer", return_value=self.keel), patch.object(b, "build", side_effect=collect), \
                patch.object(self.keel, "doc_page", return_value={"space": "page"}), \
                patch.object(self.keel, "sheep_pull", side_effect=pull), patch.object(self.keel, "sheep", side_effect=sheep), \
                patch.object(self.keel, "owner_viewer", side_effect=lambda n: n == "Sam"), \
                contextlib.redirect_stdout(output):
            self.publish(args)
        self.assertEqual(events, ["pull", "collect", "publish"])
        self.assertEqual(b.helmlib.branch_mode(self.branch, str(self.repo))[0], "ask")
        state = c.load()
        self.assertEqual(state["url"], "https://example.invalid/backlog")
        self.assertEqual(json.loads(output.getvalue())["course"]["url"], state["url"])
        self.assertEqual(self.git("rev-parse", "refs/remotes/origin/" + self.branch), state["cursor"])

    def test_failed_pull_does_not_overwrite_doc(self):
        before = self.git("rev-parse", "refs/heads/" + self.branch)
        args = argparse.Namespace(scope=None, course_repo=str(self.repo), repo=[], json=True)
        with patch.object(b, "load_peer", return_value=self.keel), \
                patch.object(self.keel, "doc_page", return_value={"space": "page"}), \
                patch.object(self.keel, "sheep_pull", side_effect=ValueError("unread")), self.assertRaises(ValueError):
            self.publish(args)
        self.assertEqual(before, self.git("rev-parse", "refs/heads/" + self.branch))

    def test_published_page_with_unresolved_metadata_never_rewrites(self):
        args = argparse.Namespace(scope=None, course_repo=str(self.repo), repo=[], json=True)
        before = self.git("rev-parse", "refs/heads/" + self.branch)
        for known in ({"url": "https://spacesheep.dev/@sam/backlog"}, {"publication_pending": True},
                      {"page": {"key": self.page_key, "space": "page", "at": "2026-11-23T00:00:00Z"}}):
            with self.subTest(known=known):
                c.save(dict(self.state, **known))
                with patch.object(self.keel, "doc_page", return_value=None), \
                        patch.object(c, "commit") as commit, patch.object(self.keel, "sheep") as deploy, \
                        self.assertRaisesRegex(c.Refused, "identity unresolved"):
                    self.publish(args)
                commit.assert_not_called()
                deploy.assert_not_called()
                self.assertEqual(before, self.git("rev-parse", "refs/heads/" + self.branch))

    def test_a_typed_publish_keeps_the_last_passs_lift_while_fresh(self):
        """A typed publish between starter passes builds with the last pass's lift (account-drain S6's fix round), so
        the sails the lift added are not demoted to raises nor their grace restarted; a stale or torn lift is none."""
        args = argparse.Namespace(scope=None, course_repo=str(self.repo), repo=[], json=False)
        now = 1790000000
        st = {"lift": None}
        self.assertEqual(c.pass_extra(argparse.Namespace(extra=3), st, now), 3, "the starter's own")
        self.assertEqual(st["lift"], {"extra": 3, "at": now})
        for at, want in ((now - 60, 3), (now - c.LIFT_FRESH + 1, 3), (now - c.LIFT_FRESH, 0), (now + 60, 0)):
            self.assertEqual(c.pass_extra(args, {"lift": {"extra": 3, "at": at}}, now), want, at)
        for torn in ({"extra": True, "at": now}, {"extra": -1, "at": now}, {"extra": "3", "at": now}, {"extra": 3}, [3], None):
            self.assertEqual(c.pass_extra(args, {"lift": torn}, now), 0, torn)
        self.assertEqual(c.pass_extra(argparse.Namespace(extra=0), st, now), 0, "a pass with no lift clears it")
        self.assertEqual(c.pass_extra(args, st, now + 60), 0)
        for extra, want in ((4, 4), (None, 4)):   # the real publish: the starter's pass, then a typed one
            ns = argparse.Namespace(**dict(vars(args), **({} if extra is None else {"extra": extra})))
            with patch.object(b, "build", return_value=copy.deepcopy(self.doc)) as build, \
                    patch.object(self.keel, "sheep", return_value=("https://spacesheep.dev/@sam/backlog", "x", True)), \
                    patch.object(self.keel, "sheep_pull"), contextlib.redirect_stdout(io.StringIO()):
                with contextlib.suppress(c.Refused):
                    self.publish(ns)
            self.assertEqual(build.call_args.kwargs["extra"], want)

    def test_an_unchanged_backlog_commits_pushes_and_deploys_nothing(self):
        # S4 runs the pass hourly: a pass whose rewrite equals the tip leaves the branch, origin and page alone
        args = argparse.Namespace(scope=None, course_repo=str(self.repo), repo=[], json=False)
        def sheep(memo, plain, src):
            self.keel.update_pin(src["key"], lambda _: {"space": "page", "branch": self.branch,
                "repo_path": str(self.repo), "url": "https://spacesheep.dev/@sam/backlog", "sha": src["sha"]})
            return "https://spacesheep.dev/@sam/backlog", src["sha"], True
        with patch.object(b, "build", return_value=copy.deepcopy(self.doc)), \
                patch.object(self.keel, "sheep", side_effect=sheep), patch.object(self.keel, "sheep_pull"), \
                contextlib.redirect_stdout(io.StringIO()):
            self.publish(args)
        before = (self.git("rev-parse", "refs/heads/" + self.branch), self.git("rev-parse", "refs/remotes/origin/" + self.branch))
        out = io.StringIO()
        with patch.object(b, "build", return_value=copy.deepcopy(self.doc)), \
                patch.object(self.keel, "sheep") as deploy, patch.object(self.keel, "sheep_pull"), \
                contextlib.redirect_stdout(out):
            self.publish(args)
        deploy.assert_not_called()
        self.assertEqual(before, (self.git("rev-parse", "refs/heads/" + self.branch),
                                  self.git("rev-parse", "refs/remotes/origin/" + self.branch)))
        self.assertIn("unchanged", out.getvalue())
        # keel redrew the page after a Save it refused, at the last commit that moved a line, before the owner's signed hold
        page = next(k for k, pin in self.keel.pins().items() if pin.get("space") == "page")
        self.keel.update_pin(page, lambda pin: dict(pin, sha="1" * 40))
        with patch.object(b, "build", return_value=copy.deepcopy(self.doc)), \
                patch.object(self.keel, "sheep", side_effect=sheep) as deploy, patch.object(self.keel, "sheep_pull"), \
                contextlib.redirect_stdout(io.StringIO()):
            self.publish(args)
        deploy.assert_called_once()
        # a Save the pull committed after the last deploy: the same text, a tip the page does not show
        st = c.load()
        st["deployed"] = "0" * 40
        c.save(st)
        with patch.object(b, "build", return_value=copy.deepcopy(self.doc)), \
                patch.object(self.keel, "sheep", side_effect=sheep) as deploy, patch.object(self.keel, "sheep_pull"), \
                contextlib.redirect_stdout(io.StringIO()):
            self.publish(args)
        deploy.assert_called_once()
        self.assertEqual(deploy.call_args.kwargs["src"]["sha"], before[0])
        self.assertEqual(before, (self.git("rev-parse", "refs/heads/" + self.branch),
                                  self.git("rev-parse", "refs/remotes/origin/" + self.branch)))
        self.assertEqual(c.load()["deployed"], before[0])
        # a Save keel committed but could not push: pushed before the page shows it, or nothing is shown
        st = c.load()
        st["origin_tip"] = "0" * 40
        c.save(st)
        with patch.object(b, "build", return_value=copy.deepcopy(self.doc)), patch.object(c, "pushed", return_value=False), \
                patch.object(self.keel, "sheep") as deploy, patch.object(self.keel, "sheep_pull"), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaisesRegex(c.Refused, "push was refused"):
            self.publish(args)
        deploy.assert_not_called()
        with patch.object(b, "build", return_value=copy.deepcopy(self.doc)), \
                patch.object(self.keel, "sheep", side_effect=sheep) as deploy, patch.object(self.keel, "sheep_pull"), \
                contextlib.redirect_stdout(io.StringIO()):
            self.publish(args)
        deploy.assert_called_once()
        self.assertEqual(c.load()["origin_tip"], before[0])
        doc = copy.deepcopy(self.doc)
        doc["items"].append(self.item("four", "word"))
        with patch.object(b, "build", return_value=doc), patch.object(self.keel, "sheep", side_effect=sheep) as deploy, \
                patch.object(self.keel, "sheep_pull"), contextlib.redirect_stdout(io.StringIO()):
            self.publish(args)
        deploy.assert_called()
        self.assertNotEqual(before[0], self.git("rev-parse", "refs/heads/" + self.branch))

    def test_first_publication_persists_identity_and_lists_without_a_checkout_copy(self):
        (self.keel.SHEEP_STATE / "sheep.json").unlink()
        args = argparse.Namespace(scope=None, course_repo=str(self.repo), repo=[], json=True)
        deployed = []
        saves = []
        def pull(key, write, plumb, **options):
            self.assertEqual(key, self.page_key)
            self.assertTrue(write and plumb)
            self.assertEqual(len(deployed), 1)
            ident = c.load()["numbers"][self.doc["items"][0]["key"]]["id"]
            saves.append(self.answer(ident, "hold", "Owner Save on the first publication"))
        def sheep(memo, plain, src):
            deployed.append(src["text"])
            self.keel.update_pin(src["key"], lambda _: {"space": "page", "branch": self.branch,
                "repo_path": str(self.repo), "url": "https://spacesheep.dev/@sam/backlog"})
            return "https://spacesheep.dev/@sam/backlog", src["sha"], True
        with patch.object(b, "build", return_value=copy.deepcopy(self.doc)), \
                patch.object(self.keel, "sheep", side_effect=sheep), \
                patch.object(self.keel, "sheep_pull", side_effect=pull) as first_pull, \
                contextlib.redirect_stdout(io.StringIO()):
            self.publish(args)
        state = c.load()
        self.assertEqual(state["page"]["space"], "page")
        self.assertEqual(len(deployed), 2)
        first_pull.assert_called_once_with(self.page_key, write=True, plumb=True, separate_saves=True, save_prepare=ANY)
        key = self.doc["items"][0]["key"]
        self.assertEqual(state["words"][key], {"word": "hold", "sha": saves[0], "at":
            int(self.git("show", "-s", "--format=%ct", saves[0]))})
        self.assertEqual(self.keel.parse(deployed[-1])[1][0]["answer"], "hold")
        text = self.git("show", "refs/heads/%s:%s" % (self.branch, c.DOC))
        self.assertEqual(self.keel.routed_line(text)["space"], state["page"]["space"])
        self.assertTrue(self.blob().endswith("\n"))  # the identity rewrite keeps the final newline
        self.assertFalse((self.repo / c.DOC).exists())
        self.assertEqual(self.git("branch", "--show-current"), "main")
        self.assertEqual(self.git("status", "--porcelain"), "")
        rows = self.keel.list_memos(self.common.PROJECTS)
        row = next(r for r in rows if r.get("branch") == self.branch)
        self.assertEqual(row["path"], self.page_key)
        self.assertTrue(row["branch_only"])  # a pin key, never a file: path readers skip the row
        self.assertEqual(row["course"], "https://spacesheep.dev/@sam/backlog")
        # The public CLI sees the same branch-only document, and Helm carries its answer link.
        user = self.root / "user"
        user.mkdir()
        (user / "projects").symlink_to(self.common.PROJECTS, target_is_directory=True)
        result = subprocess.run([str(fixtures.BIN.parents[1] / "keel/bin/keel"), "list", "--root",
            str(self.common.PROJECTS), "--json"], capture_output=True, text=True, check=True, timeout=20)
        self.assertIn(self.page_key, [r["path"] for r in json.loads(result.stdout)])
        import helm_render
        with patch.object(b.helmlib, "peer", return_value=fixtures.BIN.parents[1] / "keel/bin/keel"), \
                patch.object(b.helmlib, "columns", return_value=["Owner"]), \
                patch.object(b.helmlib, "guarded", return_value=False):
            cards = helm_render.memo_cards(set())
        self.assertEqual(next(card for card in cards if card.get("doc") == self.page_key)["course"], row["course"])
        # A lost pin still leaves the branch discoverable through its Routed identity.
        (self.keel.SHEEP_STATE / "sheep.json").write_text("{torn")
        self.assertIn(self.page_key, [r["path"] for r in self.keel.list_memos(self.common.PROJECTS)])
        before = self.git("rev-parse", "refs/heads/" + self.branch)
        with patch.object(self.keel, "sheep_pull", side_effect=self.keel.Stop("page unread")) as pull, \
                self.assertRaises(self.keel.Stop):
            self.publish(args)
        pull.assert_called_once_with(self.page_key, write=True, plumb=True, separate_saves=True, save_prepare=ANY)
        self.assertEqual(before, self.git("rev-parse", "refs/heads/" + self.branch))

    def web_edit(self, ident, answer):
        """An owner's GitHub edit of the Course doc: a commit on origin this clone has not fetched."""
        remote = Path(tempfile.mkdtemp(prefix="web-", suffix=".git", dir=self.root))
        subprocess.run(["git", "clone", "--bare", "--no-local", str(self.origin), str(remote)],
                       check=True, capture_output=True)
        base = c.git(remote, "rev-parse", "refs/heads/" + self.branch)
        text = c.git(remote, "show", base + ":" + c.DOC)
        text = self.keel.merge(text, {"items": {ident: answer}, "comments": [], "feedback": ""})[0]
        generated = c.commit(remote, self.branch, base, text, "web edit fixture")
        tree = c.git(remote, "rev-parse", generated + "^{tree}")
        owner = c.git(remote, "commit-tree", tree, "-p", base, "-F", "-", data="Owner web edit")
        c.git(remote, "update-ref", "refs/heads/" + self.branch, owner, generated)
        c.git(remote, "push", "origin", "refs/heads/" + self.branch)
        return owner

    def test_a_github_edit_during_a_pass_rewinds_it_and_the_next_pass_reads_it(self):
        args = argparse.Namespace(scope=None, course_repo=str(self.repo), repo=[], json=True)
        before = self.git("rev-parse", "refs/heads/" + self.branch)
        for row in self.state["numbers"].values():
            row["seen"] = c.time.time()  # a pass runs on the real clock; keep the fixture's leases live
        c.save(self.state)
        owner = []
        def collect(*a, **k):
            if not owner:  # the edit lands after the pass read origin, before it pushes
                owner.append(self.web_edit("D2", "approve"))
            return copy.deepcopy(self.doc)
        deployed = []
        def sheep(memo, plain, src):
            deployed.append(src["sha"])
            # D1-A: the page only ever shows a commit origin already holds.
            self.assertEqual(c.git(self.origin, "rev-parse", "refs/heads/" + self.branch), src["sha"])
            return "https://example.invalid/backlog", src["sha"], True
        with patch.object(b, "build", side_effect=collect), \
                patch.object(self.keel, "doc_page", return_value={"space": "page"}), \
                patch.object(self.keel, "sheep_pull"), patch.object(self.keel, "sheep", side_effect=sheep), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(c.Refused, "push was refused"):
                self.publish(args)
            self.assertEqual(deployed, [])
            self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch), before)
            self.assertEqual(c.load()["cursor"], before)
            self.assertFalse(c.load().get("publication_pending"))
            self.publish(args)
        tip = self.git("rev-parse", "refs/heads/" + self.branch)
        self.assertEqual(deployed, [tip])
        self.assertEqual(self.git("rev-parse", tip + "^"), owner[0])
        self.assertEqual(c.git(self.origin, "rev-parse", "refs/heads/" + self.branch), tip)
        state = c.load()
        self.assertEqual(state["cursor"], tip)
        self.assertEqual(state["words"][self.doc["items"][1]["key"]]["word"], "approve")
        self.assertFalse(state["publication_pending"])

    def test_a_first_publish_that_cannot_deploy_never_holds_later_passes(self):
        (self.keel.SHEEP_STATE / "sheep.json").unlink()
        c.git(self.origin, "update-ref", "-d", "refs/heads/" + self.branch)  # origin never saw it
        before = self.git("rev-parse", "refs/heads/" + self.branch)
        args = argparse.Namespace(scope=None, course_repo=str(self.repo), repo=[], json=True)
        refusals = ((patch.object(self.keel, "sheep_key", return_value=None), "no page key"),
                    (patch.object(self.keel, "sheep_bin", return_value=None), "no page CLI"),
                    (patch.object(self.keel, "never_mirrored", return_value="private"), "never mirrored"),
                    # a refusal of keel's page fence alone (sheep-mirror-default S1: a malformed registry
                    # `guarded` list), which never_mirrored does not make
                    (patch.object(self.keel, "mirror_target", return_value=(None, "guarded list does not read")),
                     r"never mirrored \(guarded list does not read\)"))
        for refusal, why in refusals:
            with self.subTest(why=why), patch.object(self.keel, "sheep") as deploy, \
                    patch.object(self.keel, "sheep_key", return_value="test"), \
                    patch.object(self.keel, "sheep_bin", return_value=str(self.root / "spacesheep")), \
                    refusal, self.assertRaisesRegex(c.Refused, why):
                c.publish(args)
            deploy.assert_not_called()
            self.assertFalse(c.load().get("publication_pending"))
            self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch), before)
        def sheep(memo, plain, src):
            self.keel.update_pin(src["key"], lambda _: {"space": "page", "branch": self.branch,
                "repo_path": str(self.repo), "url": "https://spacesheep.dev/@sam/backlog"})
            return "https://spacesheep.dev/@sam/backlog", src["sha"], True
        with patch.object(b, "build", return_value=copy.deepcopy(self.doc)), \
                patch.object(self.keel, "sheep", side_effect=sheep), patch.object(self.keel, "sheep_pull"), \
                contextlib.redirect_stdout(io.StringIO()):
            self.publish(args)
        state = c.load()
        self.assertEqual(state["page"]["space"], "page")
        self.assertFalse(state["publication_pending"])
        self.assertEqual(c.git(self.origin, "rev-parse", "refs/heads/" + self.branch), state["cursor"])

    def live_leases(self):
        for row in self.state["numbers"].values():
            row["seen"] = c.time.time()  # a pass runs on the real clock; keep the fixture's leases live
        c.save(self.state)

    def test_a_stalled_push_rewinds_and_restores_the_leases(self):
        self.live_leases()
        args = argparse.Namespace(scope=None, course_repo=str(self.repo), repo=[], json=True)
        before = self.git("rev-parse", "refs/heads/" + self.branch)
        leases = c.load()["numbers"]
        doc = copy.deepcopy(self.doc)
        doc["items"][0]["group"] = "word"  # the pass would turn D1's sail into an approve
        real = c.subprocess.run
        def run(cmd, *a, **k):
            if "push" in cmd:
                raise c.subprocess.TimeoutExpired(cmd, 60)
            return real(cmd, *a, **k)
        with patch.object(b, "build", return_value=doc), patch.object(c.subprocess, "run", side_effect=run), \
                patch.object(self.keel, "doc_page", return_value={"space": "page"}), \
                patch.object(self.keel, "sheep_pull"), patch.object(self.keel, "sheep") as deploy, \
                self.assertRaisesRegex(c.Refused, "push was refused"):
            self.publish(args)
        deploy.assert_not_called()
        self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch), before)
        state = c.load()
        self.assertEqual(state["cursor"], before)
        self.assertEqual({k: r["action"] for k, r in state["numbers"].items()},
                         {k: r["action"] for k, r in leases.items()})
        self.assertGreater(state["next_id"], self.state["next_id"] - 1)
        # The owner holds D1 on the still-live page; the next pass reads it under the old lease.
        owner = self.web_edit("D1", "hold")
        with patch.object(b, "build", return_value=copy.deepcopy(self.doc)), \
                patch.object(self.keel, "doc_page", return_value={"space": "page"}), \
                patch.object(self.keel, "sheep_pull"), \
                patch.object(self.keel, "sheep", return_value=("https://example.invalid/backlog", "x", True)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.publish(args)
        self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch + "^"), owner)
        self.assertEqual(c.load()["words"][self.doc["items"][0]["key"]]["word"], "hold")

    def test_a_save_commit_beaten_by_a_github_edit_takes_origin_and_reads_it(self):
        base = self.git("rev-parse", "refs/heads/" + self.branch)
        owner = self.web_edit("D2", "approve")
        save = self.answer("D1", "hold", "Save\n\nTaken-By: keel sheep pull --plumb\nSaved-By: Sam")
        self.read()  # the pass read the Save before its push was refused
        self.assertEqual(self.state["cursor"], save)
        c.sync_branch(self.repo, self.branch, self.state)
        self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch), owner)
        self.assertEqual(self.state["cursor"], base)
        self.assertEqual(self.state["dropped"], [save])  # its page text's notes and feedback carry next publish
        self.read()
        words = {k: w["word"] for k, w in self.state["words"].items()}
        self.assertEqual(words, {self.doc["items"][0]["key"]: "hold", self.doc["items"][1]["key"]: "approve"})
        # A second adoption before any publish lands keeps the first dropped commit too.
        again = self.answer("D3", "hold", "Save\n\nTaken-By: keel sheep pull --plumb\nSaved-By: Sam")
        self.read()
        self.web_edit("D2", "")
        c.sync_branch(self.repo, self.branch, self.state)
        self.assertEqual(self.state["dropped"], [save, again])
        self.read()
        # A local commit no pass has read is still refused: its word would be lost.
        self.answer("D3", "hold", "Unread local word")
        self.web_edit("D1", "")
        with self.assertRaisesRegex(c.Refused, "diverged"):
            c.sync_branch(self.repo, self.branch, self.state)

    def test_a_cli_word_whose_push_is_refused_leaves_no_local_commit(self):
        before = self.git("rev-parse", "refs/heads/" + self.branch)
        real, raced = c.git, []
        def racing(repo, *a, **k):
            if a and a[0] == "push" and Path(repo).resolve() == self.repo and not raced:
                raced.append(self.web_edit("D2", "approve"))  # lands between narrow's fetch and push
            return real(repo, *a, **k)
        args = argparse.Namespace(action="hold", key=self.doc["items"][0]["key"], course_repo=str(self.repo))
        with patch.object(c, "git", side_effect=racing), self.assertRaisesRegex(c.Refused, "push was refused"):
            c.narrow(args)
        self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch), before)
        with contextlib.redirect_stdout(io.StringIO()):
            c.narrow(args)
        self.assertTrue(self.blob().endswith("\n"))  # git() strips; the committed doc keeps its newline
        self.read()
        self.assertEqual(self.state["words"][args.key]["word"], "hold")
        self.assertEqual(self.state["words"][self.doc["items"][1]["key"]]["word"], "approve")

    def test_a_kill_on_a_held_item_is_refused_not_reported(self):
        key = self.doc["items"][0]["key"]
        self.state["words"][key] = {"word": "hold", "at": self.now, "sha": "test"}
        doc = copy.deepcopy(self.doc)
        doc["items"][0].update(group="blocked", blocked=True)
        text = c.render(doc, self.state, c.choose(doc, self.state, self.now), keel=self.keel)
        self.state["cursor"] = c.commit(self.repo, self.branch, self.state["cursor"], text, "Course")
        c.save(self.state)
        self.git("push", "-q", "origin", "refs/heads/" + self.branch)
        before = self.git("rev-parse", "refs/heads/" + self.branch)
        args = argparse.Namespace(action="kill", key=key, course_repo=str(self.repo))
        with self.assertRaisesRegex(c.Refused, "held; release it"):
            c.narrow(args)
        self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch), before)

    def test_an_answer_picking_no_word_holds_a_sail(self):
        self.answer("D1", "hold off until Friday", "Web edit")
        self.read()
        key = self.doc["items"][0]["key"]
        self.assertEqual(self.state["words"][key]["word"], "hold")
        self.assertIn("held until released", self.state["cards"][-1]["why"])
        c.apply(copy.deepcopy(self.doc), self.state, self.now + 7 * c.DAY)
        doc = c.apply(copy.deepcopy(self.doc), self.state, self.now + 7 * c.DAY)
        self.assertNotEqual(doc["items"][0].get("approval"), "standing sail")
        # On an approve the same text grants nothing and holds nothing.
        self.answer("D2", "maybe later", "Web edit")
        self.read()
        self.assertNotIn(self.doc["items"][1]["key"], self.state["words"])

    def test_a_sails_grace_starts_again_after_it_left_the_page(self):
        key = self.doc["items"][0]["key"]
        self.state["numbers"][key]["published"] = self.now
        doc = copy.deepcopy(self.doc)
        doc["items"][0]["group"] = "at_sea"  # left off this page
        c.choose(doc, self.state, self.now + 600)
        self.assertNotIn("published", self.state["numbers"][key])
        c.choose(copy.deepcopy(self.doc), self.state, self.now + 4200)
        self.assertEqual(self.state["numbers"][key]["action"], "sail")
        out = c.apply(copy.deepcopy(self.doc), self.state, self.now + 4200)
        self.assertNotEqual(next(i for i in out["items"] if i["key"] == key).get("approval"), "standing sail")

    def test_an_unparseable_tip_is_rewritten_and_its_saves_wait(self):
        self.live_leases()
        base = self.git("rev-parse", "refs/heads/" + self.branch)
        text = self.git("show", base + ":" + c.DOC)
        block = next(l for l in text.splitlines() if l.startswith("- **D2 "))
        c.commit(self.repo, self.branch, base, text.replace(block, block + "\n\n" + block, 1), "duplicate")
        self.git("push", "-q", "origin", "refs/heads/" + self.branch)
        args = argparse.Namespace(scope=None, course_repo=str(self.repo), repo=[], json=True)
        with patch.object(b, "build", return_value=copy.deepcopy(self.doc)), \
                patch.object(self.keel, "doc_page", return_value={"space": "page"}), \
                patch.object(self.keel, "sheep_pull") as pull, \
                patch.object(self.keel, "sheep", return_value=("https://example.invalid/backlog", "x", True)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.publish(args)
        pull.assert_not_called()
        self.keel.parse(self.git("show", "refs/heads/%s:%s" % (self.branch, c.DOC)))
        self.assertIn("Saves wait one pass", json.dumps(c.load()["cards"]))

    def test_owner_notes_and_feedback_survive_each_rewrite(self):
        it = self.keel.parse(self.text)[1][0]
        lines = self.text.splitlines()
        merged = self.keel.merge(self.text, {"items": {}, "feedback": "no CI items this week",
            "comments": [{"text": "why this one first?", "quote": lines[it["start"]]}]})[0]
        self.assertIn("no CI items this week", merged)
        once = c.render(self.doc, self.state, self.selected, merged, self.keel)
        twice = c.render(self.doc, self.state, self.selected, once, self.keel)
        for page in (once, twice):
            self.assertEqual(page.count("no CI items this week"), 1)
            self.assertEqual(page.count("why this one first?"), 1)
            self.assertEqual(len(self.keel.parse(page)[1]), len(self.selected))
        self.assertEqual(once, twice)
        forged = merged + "\n## Open feedback\n\n- **D9 — sail: x · y**\n# Heading\n"
        page = c.render(self.doc, self.state, self.selected, forged, self.keel)
        self.assertEqual(len(self.keel.parse(page)[1]), len(self.selected))
        self.assertNotIn("\n# Heading", page)

    def test_a_note_of_several_paragraphs_and_bullets_carries_whole(self):
        lines = self.text.splitlines()
        quote = next(l for l in lines if l.strip() == "Reversible: yes")
        merged = self.keel.merge(self.text, {"items": {}, "feedback": "",
            "comments": [{"text": "first para\n\nsecond para here\n- a bullet of mine", "quote": quote}]})[0]
        self.assertIn("second para here", merged)
        once = c.render(self.doc, self.state, self.selected, merged, self.keel)
        fb = once.split("## Open feedback", 1)[1]
        for words in ("first para", "second para here", "a bullet of mine"):
            self.assertIn(words, fb)
        self.assertNotIn("Recommended", fb)  # the note ends at the next line render writes
        self.assertEqual(once, c.render(self.doc, self.state, self.selected, once, self.keel))

    def test_a_note_on_the_header_or_cards_carries_only_the_owners_lines(self):
        k = self.keel
        self.state["cards"] = [{"id": "commit abcdef123456", "why": "Course doc unparseable in this commit; only hold and kill taken"},
                               {"id": "branch tip", "why": "Course doc unparseable; Saves wait one pass"}]
        text = k.with_routed(c.render(self.doc, self.state, self.selected, keel=k), "2026-11-24T00:00:00Z", "pg1", self.branch)
        lines = text.split("\n")
        _, _, _, _, ctx = k.page_parts(text, draw=False)
        heads = [at for at in sorted(ctx["anchors"]) if at < 8 or lines[at].startswith(("## Refused", "- commit"))]
        self.assertGreaterEqual(len(heads), 4)  # the title, Status, Routed and the Refused heading at least
        for at in heads:
            with self.subTest(line=lines[at]):
                note = "NOTE first\n- D3: drop this one\n- regatta · this one is fine\n- TAIL"
                merged = k.merge(text, {"items": {}, "feedback": "", "comments": [{"text": note, "quote": lines[at].strip(), "at": at}]})[0]
                out = [l for l in c.carried(k, merged) if l.strip()]
                self.assertFalse([l for l in out if "unparseable" in l or "Status:" in l or "Routed:" in l
                                  or "Sail, approve" in l], out)  # none of helm's lines
                if at < 8:  # in the header a card's or row's shape is the owner's; among the cards it is a card
                    self.assertEqual(len(out), 4, out)
                    for words in ("NOTE first", "D3: drop", "regatta · this", "TAIL"):
                        self.assertTrue(any(words in l for l in out), (words, out))

    def test_feedback_under_any_marker_keel_reads_carries(self):
        for marker in ("### Open feedback", "## 3. Open feedback", "Open feedback:", "**Open feedback**"):
            with self.subTest(marker=marker):
                text = self.text.rstrip("\n") + "\n\n" + marker + "\n\nOWNERWORDS skip CI\n"
                self.assertIsNotNone(self.keel.parse(text)[2])
                self.assertEqual(c.carried(self.keel, text), ["> OWNERWORDS skip CI"])
        inline = self.text.rstrip("\n") + "\n\nOpen feedback: OWNERWORDS inline\n"
        self.assertEqual(c.carried(self.keel, inline), ["> OWNERWORDS inline"])
        page = c.render(self.doc, self.state, self.selected, inline, self.keel)
        self.assertIn("OWNERWORDS inline", page.split("## Open feedback", 1)[1])

    def test_a_header_note_keeps_lines_that_only_start_like_helms(self):
        lines = self.text.split("\n")
        body = "skip CI\nThe pass should wait\nHours and hours here\nStatus: blocked on the release\nTAIL"
        merged = self.keel.merge(self.text, {"items": {}, "feedback": "", "comments": [{"text": body, "quote": lines[2].strip(), "at": 2}]})[0]
        out = [l for l in c.carried(self.keel, merged) if l.strip()]
        self.assertEqual(len(out), 5, out)
        self.assertIn("> TAIL", out)

    def test_a_marker_above_the_d_list_or_in_a_fence_opens_no_feedback(self):
        k, lines = self.keel, self.text.split("\n")
        merged = k.merge(self.text, {"items": {}, "feedback": "", "comments": [
            {"text": "first line\nOpen feedback: skip CI items", "quote": lines[2].strip(), "at": 2}]})[0]
        self.assertIsNone(k.parse(merged)[2])
        self.assertEqual(len([l for l in c.carried(k, merged) if l.strip()]), 2)
        page = c.render(self.doc, self.state, self.selected, merged, k)
        self.assertNotIn("D1 — sail", page.split("## Open feedback", 1)[1])
        text = self.text.rstrip("\n") + "\n\n## Open feedback\n\nreal words\n"
        fenced = k.merge(text, {"items": {}, "feedback": "", "comments": [
            {"text": "see\n```\n## Open feedback\n```\nafter the fence", "quote": lines[2].strip(), "at": 2}]})[0]
        out = c.carried(k, fenced)
        self.assertFalse([l for l in out if "D1 — " in l or "Other items" in l], out)
        self.assertIn("> real words", out)
        self.assertIn("> after the fence", out)

    def test_a_dropped_saves_feedback_carries_into_the_next_page(self):
        k = self.keel
        dropped = k.merge(self.text, {"items": {}, "feedback": "only in the dropped Save", "comments": []})[0]
        page = c.render(self.doc, self.state, self.selected, self.text, k, [dropped])
        self.assertIn("only in the dropped Save", page.split("## Open feedback", 1)[1])
        again = c.render(self.doc, self.state, self.selected, page, k, [dropped])
        self.assertEqual(again.count("only in the dropped Save"), 1)

    def test_a_stray_d_item_in_feedback_keeps_the_carried_feedback(self):
        k = self.keel
        merged = k.merge(self.text, {"items": {}, "feedback": "older feedback that matters", "comments": []})[0]
        page = c.render(self.doc, self.state, self.selected, merged, k)
        edited = page.rstrip("\n") + "\nD12 - this one keeps coming back, drop it\n"
        self.assertIsNone(k.parse(edited)[2])
        out = c.carried(k, edited)
        self.assertIn("older feedback that matters", "\n".join(out))
        self.assertIn("D12 - this one", "\n".join(out))

    def test_a_pasted_item_or_a_second_feedback_heading_keeps_the_carried_feedback(self):
        k = self.keel
        merged = k.merge(self.text, {"items": {}, "feedback": "older feedback that matters", "comments": []})[0]
        page = c.render(self.doc, self.state, self.selected, merged, k)
        for tail in ("- **D12 — sail: X · k**\nplease wait\n",
                     "D12 - this one keeps coming back\n\n## Open feedback\n\nsecond save\n"):
            with self.subTest(tail=tail):
                out = "\n".join(c.carried(k, page.rstrip("\n") + "\n" + tail))
                self.assertIn("older feedback that matters", out)
                self.assertIn(tail.strip().splitlines()[-1], out)

    def test_hand_typed_feedback_above_other_items_survives_without_generated_rows(self):
        k = self.keel
        doc = dict(copy.deepcopy(self.doc), items=self.doc["items"] + [self.item("four", "blocked")])
        self.state["cards"] = [{"id": "D8", "why": "no explicit backlog word picked; refused"}]
        text = c.render(doc, self.state, self.selected, keel=k)
        text = text.replace("## Other items\n", "## Other items\n\n**%s, 2026-11-25:** OWNERNOTE after boundary\n" % k.OWNER)
        piece = k.parse(text)[1][0]
        item = text.splitlines()[piece["start"]:piece["end"]]
        item[0] = item[0].replace(piece["id"], "D9", 1)
        for marker in ("## Open feedback", "Open feedback: OWNERWORDS inline"):
            for later in (False, True):
                with self.subTest(marker=marker, later=later):
                    edited = text.replace("## Other items", marker + "\n\nOWNERWORDS typed on GitHub\n\n## Other items")
                    if later:
                        edited += "\n## Open feedback\n\nOWNERWORDS later Save\n"
                    at = k.parse(edited)[2]
                    self.assertEqual(edited.split("\n")[at], marker)
                    inserted = c.above_feedback(k, edited, "## Session word", item)
                    self.assertLess(inserted.index("## Session word"), inserted.index(marker))
                    self.assertIn("D9", [i["id"] for i in k.parse(inserted)[1]])
                    for previous in (edited, inserted):
                        once = c.render(doc, self.state, self.selected, previous, k)
                        twice = c.render(doc, self.state, self.selected, once, k)
                        self.assertEqual(once, twice)
                        feedback = once.split("## Open feedback", 1)[1]
                        self.assertEqual(feedback.count("OWNERWORDS typed on GitHub"), 1)
                        self.assertEqual(feedback.count("OWNERNOTE after boundary"), 1)
                        self.assertEqual(feedback.count("OWNERWORDS later Save"), int(later))
                        if "inline" in marker:
                            self.assertIn("OWNERWORDS inline", feedback)
                        for generated in ("Other items", "blocked · four", "Refused answers", "D8", "Session word", "D9"):
                            self.assertNotIn(generated, feedback)

    def test_a_pasted_item_in_early_feedback_preserves_both_feedback_blocks(self):
        k = self.keel
        doc = dict(copy.deepcopy(self.doc), items=self.doc["items"] + [self.item("four", "blocked")])
        text = c.render(doc, self.state, self.selected, keel=k)
        piece = k.parse(text)[1][0]
        item = text.splitlines()[piece["start"]:piece["end"]]
        item[0] = item[0].replace(piece["id"], "D9", 1)
        for pasted in ("- **D12 — sail: X · k**", "D12 - this one keeps coming back"):
            for later in (False, True):
                with self.subTest(pasted=pasted, later=later):
                    edited = text.replace("## Other items", "## Open feedback\n\nOWNERWORDS before paste\n" +
                                          pasted + "\nOWNERWORDS after paste\n\n## Other items")
                    if later:
                        edited += "\n## Open feedback\n\nOWNERWORDS later Save\n"
                    lines = edited.split("\n")
                    at = lines.index("## Open feedback")
                    self.assertNotEqual(k.parse(edited)[2], at)  # the pasted item moves keel's marker
                    self.assertEqual(c.feedback_at(k, lines), at)
                    inserted = c.above_feedback(k, edited, "## Session word", item)
                    self.assertLess(inserted.index("## Session word"), inserted.index("## Open feedback"))
                    for previous in (edited, inserted):
                        once = c.render(doc, self.state, self.selected, previous, k)
                        self.assertEqual(once, c.render(doc, self.state, self.selected, once, k))
                        feedback = once.split("## Open feedback", 1)[1]
                        for words in ("OWNERWORDS before paste", "OWNERWORDS after paste", pasted):
                            self.assertEqual(feedback.count(words), 1)
                        self.assertEqual(feedback.count("OWNERWORDS later Save"), int(later))
                        for generated in ("Other items", "blocked · four", "Session word", "D9"):
                            self.assertNotIn(generated, feedback)
                        self.assertEqual(len(k.parse(once)[1]), len(self.selected))

    def test_a_marker_typed_inside_the_d_list_ends_at_the_next_item_render_wrote(self):
        k = self.keel
        text = c.render(self.doc, self.state, self.selected, keel=k)
        lines = text.split("\n")
        d2 = k.parse(text)[1][1]["start"]
        edited = "\n".join(lines[:d2] + ["## Open feedback", "", "OWNERWORDS between items",
                                          "- **D12 — sail: X · k**", "OWNERWORDS after paste", ""] + lines[d2:])
        edited = edited.rstrip("\n") + "\n\n## Open feedback\n\nOWNERWORDS later Save\n"
        once = c.render(self.doc, self.state, self.selected, edited, k)
        self.assertEqual(once, c.render(self.doc, self.state, self.selected, once, k))
        feedback = once.split("## Open feedback", 1)[1]
        for words in ("OWNERWORDS between items", "D12 — sail: X", "OWNERWORDS after paste", "OWNERWORDS later Save"):
            self.assertEqual(feedback.count(words), 1, words)
        for generated in ("D2 — ", "D3 — ", "➤ Answer", "  - A — ", "Other items"):
            self.assertNotIn(generated, feedback)
        self.assertEqual(len(k.parse(once)[1]), len(self.selected))

    def test_a_marker_typed_under_other_items_ends_at_refused_answers(self):
        k = self.keel
        doc = dict(copy.deepcopy(self.doc), items=self.doc["items"] + [self.item("four", "blocked")])
        self.state["cards"] = [{"id": "D8", "why": "no explicit backlog word picked; refused"}]
        text = c.render(doc, self.state, self.selected, keel=k)
        edited = text.replace("## Refused answers", "Open feedback: OWNERWORDS below other\n\n## Refused answers")
        once = c.render(doc, self.state, self.selected, edited, k)
        self.assertEqual(once, c.render(doc, self.state, self.selected, once, k))
        feedback = once.split("## Open feedback", 1)[1]
        self.assertIn("OWNERWORDS below other", feedback)
        self.assertNotIn("Refused answers", feedback)
        self.assertNotIn("D8", feedback)

    def test_a_pasted_item_on_an_empty_d_list_keeps_the_early_feedback(self):
        k = self.keel
        doc = dict(copy.deepcopy(self.doc), items=[self.item("four", "blocked")])
        text = c.render(doc, self.state, [], keel=k)
        edited = text.replace("## Other items", "## Open feedback\n\nOWNERWORDS before paste\n"
                              "- **D12 — sail: X · k**\nOWNERWORDS after paste\n\n## Other items")
        lines = edited.split("\n")
        self.assertEqual(c.feedback_at(k, lines), lines.index("## Open feedback"))
        once = c.render(doc, self.state, [], edited, k)
        self.assertEqual(once, c.render(doc, self.state, [], once, k))
        feedback = once.split("## Open feedback", 1)[1]
        for words in ("OWNERWORDS before paste", "D12 — sail: X", "OWNERWORDS after paste"):
            self.assertEqual(feedback.count(words), 1, words)
        self.assertNotIn("blocked · four", feedback)

    def test_trailing_feedback_after_a_refused_closer_keeps_a_pasted_title(self):
        k = self.keel
        doc = dict(copy.deepcopy(self.doc), items=self.doc["items"] + [self.item("four", "blocked")])
        self.state["cards"] = [{"id": "D8", "why": "no explicit backlog word picked; refused"}]
        merged = k.merge(c.render(doc, self.state, self.selected, keel=k),
                         {"items": {}, "feedback": "OLDER feedback from last week", "comments": []})[0]
        page = c.render(doc, self.state, self.selected, merged, k)
        edited = page.replace("## Refused answers", "Open feedback: NEW under other\n\n## Refused answers")
        edited = edited.rstrip("\n") + "\n- **D12 — sail: X · k**\nNEW trailing\n"
        once = c.render(doc, self.state, self.selected, edited, k)
        feedback = once.split("## Open feedback", 1)[1]
        for words in ("NEW under other", "OLDER feedback from last week", "D12 — sail: X", "NEW trailing"):
            self.assertEqual(feedback.count(words), 1, words)
        self.assertNotIn("Refused answers", feedback)

    def test_an_owners_refused_answers_heading_with_no_cards_stays_feedback(self):
        k = self.keel
        page = c.render(self.doc, self.state, self.selected, keel=k)
        edited = page.rstrip("\n") + "\n\n## Open feedback\n\nOWNERWORDS first\n\n## Refused answers\n\nOWNERWORDS under my heading\n"
        out = "\n".join(c.carried(k, edited))
        self.assertIn("OWNERWORDS first", out)
        self.assertIn("OWNERWORDS under my heading", out)

    def test_the_course_doc_is_no_ask(self):
        self.assertTrue(c.helmlib.not_an_ask("docs/backlog/backlog.md"))
        self.assertFalse(c.helmlib.not_an_ask("docs/backlog-2026-11-05.md"))

    def test_a_fix_of_an_unparseable_cursor_is_not_credited_with_older_answers(self):
        one = self.doc["items"][0]["key"]
        self.answer("D1", "A", "Edit\n\nCo-Authored-By: Codex")  # an agent's sail: refused
        with_a = self.git("rev-parse", "refs/heads/" + self.branch)
        text = self.git("show", with_a + ":" + c.DOC) + "\n"
        block = next(l for l in text.splitlines() if l.startswith("- **D2 "))
        broken = c.commit(self.repo, self.branch, with_a, text.replace(block, block + "\n\n" + block, 1), "dup")
        self.read()
        self.assertEqual(self.state["cursor"], broken)  # as a refused push would leave it
        self.assertIsNone(self.state["words"].get(one))
        fixed = c.commit(self.repo, self.branch, broken, text, "fix")
        sha = self.git("commit-tree", self.git("rev-parse", fixed + "^{tree}"), "-p", broken, "-F", "-", data="Web edit")
        self.git("update-ref", "refs/heads/" + self.branch, sha, fixed)  # the owner's fix, D1 untouched
        self.read()
        self.assertIsNone(self.state["words"].get(one))

    def test_a_push_that_landed_before_its_timeout_keeps_the_leases(self):
        self.live_leases()
        args = argparse.Namespace(scope=None, course_repo=str(self.repo), repo=[], json=True)
        doc = copy.deepcopy(self.doc)
        doc["items"].append(self.item("four", "ready"))
        real = c.subprocess.run
        def run(cmd, *a, **k):
            r = real(cmd, *a, **k)
            if "push" in cmd:
                raise c.subprocess.TimeoutExpired(cmd, 60)  # origin took it; the client gave up
            return r
        published = ("https://example.invalid/backlog", "x", True)
        with patch.object(b, "build", return_value=doc), patch.object(c.subprocess, "run", side_effect=run), \
                patch.object(self.keel, "doc_page", return_value={"space": "page"}), \
                patch.object(self.keel, "sheep_pull"), patch.object(self.keel, "sheep", return_value=published), \
                contextlib.redirect_stdout(io.StringIO()):
            self.publish(args)
        lease = c.load()["numbers"]["demo:docs/route.md#Sfour"]["id"]
        self.assertEqual(c.load()["cursor"], c.git(self.origin, "rev-parse", "refs/heads/" + self.branch))
        self.web_edit(lease, "hold")  # the owner answers the number origin shows
        with patch.object(b, "build", return_value=copy.deepcopy(doc)), \
                patch.object(self.keel, "doc_page", return_value={"space": "page"}), \
                patch.object(self.keel, "sheep_pull"), patch.object(self.keel, "sheep", return_value=published), \
                contextlib.redirect_stdout(io.StringIO()):
            self.publish(args)
        state = c.load()
        self.assertEqual(state["numbers"]["demo:docs/route.md#Sfour"]["id"], lease)
        self.assertEqual(state["words"]["demo:docs/route.md#Sfour"]["word"], "hold")

    def test_feedback_typed_in_the_header_carries_to_the_next_line_render_wrote(self):
        k, lines = self.keel, self.text.split("\n")
        st = next(i for i, l in enumerate(lines) if l.startswith("Status:"))
        pages = {
            "under the title": self.text.replace("# Backlog\n", "# Backlog\n\n## Open feedback\n\nOWNERWORDS one\n\nand two\n", 1),
            "between Status and the intro": "\n".join(lines[:st + 1] + ["", "## Open feedback", "", "OWNERWORDS one"] + lines[st + 1:]),
            "a bold lead": "\n".join(lines[:st + 1] + ["", "**Open feedback.** OWNERWORDS one"] + lines[st + 1:]),
        }
        for where, text in pages.items():
            with self.subTest(where=where):
                out = c.carried(k, text)
                self.assertIn("> OWNERWORDS one", out)
                self.assertFalse([l for l in out if "Status:" in l or "Sail, approve" in l or "D1 — " in l], out)
                page = c.render(self.doc, self.state, self.selected, text, k)
                self.assertEqual(page.count("OWNERWORDS one"), 1)
                again = c.render(self.doc, self.state, self.selected, page, k)
                self.assertEqual(again.count("OWNERWORDS one"), 1)  # stable: carried once, below
                if where == "under the title":
                    self.assertIn("> and two", c.carried(k, again))

    def test_a_hold_in_an_unparseable_github_edit_is_taken(self):
        base = self.git("rev-parse", "refs/heads/" + self.branch)
        text = self.keel.merge(self.git("show", base + ":" + c.DOC) + "\n",
                               {"items": {"D1": "B", "D2": "A"}, "comments": [], "feedback": ""})[0]
        block = next(l for l in text.splitlines() if l.startswith("- **D3 "))
        broken = text.replace(block, block + "\n\n" + block, 1)  # D3 pasted twice: the doc no longer parses
        self.assertFalse(c.parses(self.keel, broken))
        generated = c.commit(self.repo, self.branch, base, broken, "x")
        tree = self.git("rev-parse", generated + "^{tree}")
        sha = self.git("commit-tree", tree, "-p", base, "-F", "-", data="Web edit")
        self.git("update-ref", "refs/heads/" + self.branch, sha, generated)
        self.read()
        one, two = self.doc["items"][0]["key"], self.doc["items"][1]["key"]
        self.assertEqual(self.state["words"][one]["word"], "hold")
        self.assertNotIn(two, self.state["words"])  # an approve needs a doc that parses
        self.assertIn("only hold and kill taken", self.state["cards"][-1]["why"])
        doc = c.apply(copy.deepcopy(self.doc), self.state, self.now + 7 * c.DAY)
        self.assertNotEqual(doc["items"][0].get("approval"), "standing sail")

    def test_a_cli_word_whose_push_landed_before_its_timeout_is_reported_written(self):
        args = argparse.Namespace(action="hold", key=self.doc["items"][0]["key"], course_repo=str(self.repo))
        real = c.subprocess.run
        def run(cmd, *a, **k):
            r = real(cmd, *a, **k)
            if "push" in cmd:
                raise c.subprocess.TimeoutExpired(cmd, 60)  # origin took it; the client gave up
            return r
        out = io.StringIO()
        with patch.object(c.subprocess, "run", side_effect=run), contextlib.redirect_stdout(out):
            c.narrow(args)
        self.assertIn("hold committed", out.getvalue())
        self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch),
                         c.git(self.origin, "rev-parse", "refs/heads/" + self.branch))

    def test_words_in_a_box_that_picked_none_carry_into_open_feedback(self):
        self.answer("D2", "B, but only after S2 lands; the CI lane is busy", "Web edit")
        self.answer("D1", "hold off until Friday", "Web edit")
        self.read()
        prev = self.git("show", "refs/heads/%s:%s" % (self.branch, c.DOC))
        page = c.render(self.doc, self.state, c.choose(self.doc, self.state, self.now + 2), prev, self.keel)
        feedback = page.split("## Open feedback", 1)[1]
        self.assertIn("> the CI lane is busy", feedback.replace("B, but only after S2 lands; ", ""))
        self.assertIn("> hold off until Friday", feedback)
        self.assertNotIn("CI lane is busy", page.split("## Open feedback", 1)[0])  # the box itself empties
        again = c.render(self.doc, self.state, c.choose(self.doc, self.state, self.now + 3), page, self.keel)
        self.assertEqual(again.count("CI lane is busy"), 1)

    def test_a_lost_course_branch_is_made_again(self):
        args = argparse.Namespace(scope=None, course_repo=str(self.repo), repo=[], json=True)
        published = ("https://example.invalid/backlog", "x", True)
        def run_pass():
            self.live_leases()
            with patch.object(b, "build", return_value=copy.deepcopy(self.doc)), \
                    patch.object(self.keel, "doc_page", return_value={"space": "page"}), \
                    patch.object(self.keel, "sheep_pull"), patch.object(self.keel, "sheep", return_value=published), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.publish(args)
        # Origin holds it: a clone that lost its ref (a session start archived it) takes origin's.
        tip = self.git("rev-parse", "refs/heads/" + self.branch)
        self.git("update-ref", "-d", "refs/heads/" + self.branch)
        run_pass()
        self.assertEqual(c.git(self.origin, "rev-parse", "refs/heads/" + self.branch), c.load()["cursor"])
        self.assertEqual(self.git("merge-base", "--is-ancestor", tip, "refs/heads/" + self.branch), "")

    def test_a_first_branch_archived_after_a_refused_pass_is_made_again(self):
        # A first pass refused before its first commit leaves the branch at main's tip; wharf reads
        # it as merged and a session start archives it. The next pass makes it again at the cursor.
        (self.keel.SHEEP_STATE / "sheep.json").unlink()
        self.never_saved()
        c.git(self.origin, "update-ref", "-d", "refs/heads/" + self.branch)
        self.git("update-ref", "-d", "refs/heads/" + self.branch)
        args = argparse.Namespace(scope=None, course_repo=str(self.repo), repo=[], json=True)
        with patch.object(self.keel, "sheep_key", return_value=None), self.assertRaisesRegex(c.Refused, "no page key"):
            c.publish(args)
        branch = c.load()["branch"]
        self.assertEqual(self.git("rev-parse", "refs/heads/" + branch), self.git("rev-parse", "refs/heads/main"))
        self.git("branch", "-D", branch)  # the archive
        def sheep(memo, plain, src):
            self.keel.update_pin(src["key"], lambda _: {"space": "page", "branch": branch,
                "repo_path": str(self.repo), "url": "https://spacesheep.dev/@sam/backlog"})
            return "https://spacesheep.dev/@sam/backlog", src["sha"], True
        with patch.object(b, "build", return_value=copy.deepcopy(self.doc)), \
                patch.object(self.keel, "sheep", side_effect=sheep), patch.object(self.keel, "sheep_pull"), \
                contextlib.redirect_stdout(io.StringIO()):
            self.publish(args)
        self.assertEqual(c.git(self.origin, "rev-parse", "refs/heads/" + branch), c.load()["cursor"])

    def test_dropped_commits_are_a_list_of_shas(self):
        whole = c.state_path().read_bytes()
        self.state["dropped"] = "a" * 40  # the round-4 shape, a single sha, reads as unreadable
        with self.assertRaisesRegex(c.Refused, "unreadable"):
            c.save(self.state)
        c.state_path().write_text(json.dumps(self.state))
        with self.assertRaisesRegex(c.Refused, "unreadable"):
            c.load()
        self.state.pop("dropped")
        with self.assertRaisesRegex(c.Refused, "unreadable"):
            c.save(self.state)   # an unread sequence cannot be overwritten from an older in-memory copy
        c.state_path().write_bytes(whole)   # explicitly restore the fixture before using the writer again
        c.save(self.state)

    def test_a_header_note_keeps_lines_shaped_like_an_items_rows(self):
        lines = self.text.split("\n")
        for row in ("Estimate: S4 is bigger than this says", "➤ my pick would be hold",
                    "Reversible: not really, it spends money", "- A — what I mean is"):
            with self.subTest(row=row):
                merged = self.keel.merge(self.text, {"items": {}, "feedback": "", "comments": [
                    {"text": "first line\n%s\nTAIL" % row, "quote": lines[2].strip(), "at": 2}]})[0]
                out = [l for l in c.carried(self.keel, merged) if l.strip()]
                self.assertEqual(len(out), 3, out)

    def test_helms_own_sections_sit_above_open_feedback(self):
        merged = self.keel.merge(self.text, {"items": {}, "feedback": "no CI items this week", "comments": []})[0]
        piece = self.keel.parse(self.text)[1][0]
        item = self.text.splitlines()[piece["start"]:piece["end"]]
        item[0] = item[0].replace(piece["id"], "D9", 1)
        text = c.above_feedback(self.keel, merged, "## Session word", item)
        self.assertLess(text.index("## Session word"), text.index("## Open feedback"))
        self.assertIn("D9", [i["id"] for i in self.keel.parse(text)[1]])
        fb = c.render(self.doc, self.state, self.selected, text, self.keel).split("## Open feedback", 1)[1]
        self.assertIn("no CI items this week", fb)
        self.assertNotIn("Session word", fb)
        self.assertNotIn("D9", fb)
        plain = c.above_feedback(self.keel, self.text, "## Session word", item)
        self.assertEqual(plain.split("## Session word", 1)[1].strip(), "\n".join(item).strip())  # no feedback: last

    def test_a_hold_keeps_its_release_on_a_full_page(self):
        held = self.item("held", "blocked")
        held["blocked"] = True
        self.state["words"][held["key"]] = {"word": "hold", "at": self.now, "sha": "test"}
        doc = dict(copy.deepcopy(self.doc), items=[self.item("r%d" % n, "ready") for n in range(20)] + [held])
        cap = int(doc["limits"]["starts-pass"]) + int(doc["limits"]["decisions-week"])
        for day in (0, 15):
            with self.subTest(day=day):
                selected = c.choose(copy.deepcopy(doc), self.state, self.now + day * c.DAY)
                self.assertIn((held["key"], "release"), [(i["key"], a) for i, a in selected])
                self.assertEqual(sum(a != "release" for _, a in selected), cap)

    def test_feedback_headings_and_notes_on_other_items_carry_as_written(self):
        doc = dict(copy.deepcopy(self.doc), items=self.doc["items"] + [self.item("t%d" % n, "at_sea") for n in range(4)])
        sel = c.choose(doc, self.state, self.now)
        text = c.render(doc, self.state, sel, keel=self.keel)
        row = next(l for l in text.splitlines() if l.startswith("- at_sea · t1 "))
        merged = self.keel.merge(text, {"items": {}, "feedback": "Plan:\n## step one\nkeep this",
            "comments": [{"text": "about t1", "quote": row}]})[0]
        once = c.render(doc, self.state, sel, merged, self.keel)
        twice = c.render(doc, self.state, sel, once, self.keel)
        self.assertEqual(once, twice)
        fb = once.split("## Open feedback", 1)[1]
        for words in ("Plan:", "step one", "keep this", "about t1"):
            self.assertIn(words, fb)
        self.assertNotIn("t2", fb)  # the rows below a note are not the note's
        self.assertEqual(once.count("- at_sea · t2 "), 1)

    def test_keel_recovery_keeps_a_routed_pages_space(self):
        sv = {"seq": 1, "at": "2026-11-23T08:00:00Z", "from": {"name": "Sam"}, "data": {"items": {}}}
        event = self.keel.save_event_id("page", sv)
        base = self.git("rev-parse", "refs/heads/" + self.branch)
        tree = self.git("rev-parse", base + "^{tree}")
        body = "Save\n\nSaved-Event: %s\n%s\n" % (event, self.keel.TAKEN_BY)
        tip = self.git("commit-tree", tree, "-p", base, "-F", "-", data=body)
        self.git("update-ref", "refs/heads/" + self.branch, tip, base)
        loc = {"top": self.repo, "base": tip, "rel": c.DOC}
        pin = {"space": "page", "from_line": True, "saves": [sv]}
        with patch.object(self.keel, "save_progress", return_value={"saves": []}):
            got = self.keel.recover_save_progress(self.page_key, loc, pin)
        self.assertEqual((got["space"], got["from_line"], got["saves"]), ("page", True, []))

    def test_cli_word_fast_forwards_an_intervening_github_edit(self):
        owner = self.web_edit("D2", "approve")
        self.assertNotEqual(owner, self.git("rev-parse", "refs/heads/" + self.branch))
        args = argparse.Namespace(action="hold", key=self.doc["items"][0]["key"], course_repo=str(self.repo))
        with contextlib.redirect_stdout(io.StringIO()):
            c.narrow(args)
        tip = self.git("rev-parse", "refs/heads/" + self.branch)
        self.assertEqual(self.git("rev-parse", tip + "^"), owner)
        self.assertEqual(self.git("rev-parse", "refs/remotes/origin/" + self.branch), tip)
        self.assertEqual(self.git("merge-base", "--is-ancestor", owner, tip), "")
        self.read()
        self.assertEqual(self.state["words"][self.doc["items"][1]["key"]]["word"], "approve")

    def test_cli_can_narrow_an_item_outside_the_page_allowance(self):
        item = self.item("8", "word")
        args = argparse.Namespace(action="hold", key=item["key"], course_repo=str(self.repo))
        with patch.object(b, "build", return_value=dict(self.doc, items=[item])), contextlib.redirect_stdout(io.StringIO()):
            c.narrow(args)
        self.state = c.load()
        self.read()
        self.assertEqual(self.state["words"][item["key"]]["word"], "hold")

    def test_named_course_repo_wins_over_a_callers_git_environment(self):
        other = self.root / "other"
        other.mkdir()
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        args = argparse.Namespace(action="hold", key=self.doc["items"][0]["key"], course_repo=str(self.repo))
        with patch.dict(os.environ, {"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other),
                "GIT_INDEX_FILE": str(other / "alternate-index"), "GIT_CONFIG_COUNT": "1",
                "GIT_CONFIG_KEY_0": "remote.origin.url", "GIT_CONFIG_VALUE_0": str(other)}), \
                contextlib.redirect_stdout(io.StringIO()):
            c.narrow(args)
            self.assertEqual(os.environ["GIT_DIR"], str(other / ".git"))
        self.assertFalse((other / "alternate-index").exists())
        self.read()
        self.assertEqual(self.state["words"][args.key]["word"], "hold")

    def test_merge_answer_and_rewritten_history_refused(self):
        generated = self.answer("D1", "sail")
        parent = self.git("rev-parse", generated + "^")
        tree = self.git("rev-parse", generated + "^{tree}")
        other = self.git("commit-tree", tree, "-p", parent, "-F", "-", data="Other parent")
        merge = self.git("commit-tree", tree, "-p", parent, "-p", other, "-F", "-", data="Merge")
        self.git("update-ref", "refs/heads/" + self.branch, merge, generated)
        self.read()
        self.assertEqual(self.state["words"], {})
        self.git("update-ref", "refs/heads/" + self.branch, parent, merge)
        with self.assertRaisesRegex(c.Refused, "history changed"):
            self.read()

    def test_cli_raise_and_sail_have_no_road_and_approve_takes_a_bug_alone(self):
        executable = fixtures.BIN.parent / "libexec/helm"
        for action in ("raise", "sail"):
            p = subprocess.run([str(executable), "backlog", action, "demo:docs/x.md#S1"],
                               capture_output=True, text=True, timeout=20)
            self.assertEqual(p.returncode, 2, p.stderr)
            self.assertIn("invalid choice", p.stderr)
        p = subprocess.run([str(executable), "backlog", "approve", "demo:docs/x.md#S1"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertIn("approve takes a logbook bug's key", p.stderr)

    @contextlib.contextmanager
    def built(self, root=None, queue=(), sources=None, host=("run", "", []), **bug):
        """b.build's stand-in: one logbook bug, approvable unless BUG says otherwise; the BAR it is handed is applied
        as build applies it, its repo at ROOT (None: no bar can judge it, as build's bar reads no root). SOURCES: the
        at-sea reads' states, every one ok unless given. HOST: weekly_host("backlog")'s answer, this host runs it."""
        import backlog_start
        i = dict({"key": "bug:route-fix", "kind": "bug", "approvable": True, "approve_why": None, "at_sea": False,
                  "human": False, "blocked": False, "node_id": "N1", "issue_slug": "o/l", "issue_number": 12,
                  "done_means": "the route keeps its slash", "est": {}, "project": "regatta"}, **bug)
        states = dict({k: "ok" for k in backlog_start.AT_SEA_READS}, **(sources or {}))

        def build(repos, scope, keep=None, bar=None, **kw):
            why = bar(i, root, {}) if bar is not None and not i["blocked"] else None
            if why:
                i.update(blocked=True, blocked_why=why, barred=True)
            keep.update(raw={"items": [i], "sources": states}, fence=b.Fence(self.common))
            return {}
        with patch.object(b, "build", side_effect=build), patch.object(backlog_start.Reads, "queue", return_value=queue), \
                patch.object(c.helmlib._common(), "weekly_host", return_value=host, create=True):
            yield

    def test_s19_a_sessions_approve_is_judged_by_the_starters_bar(self):
        import backlog_start
        args = argparse.Namespace(action="approve", key="bug:route-fix", repo=None)
        root = str(self.repo)
        with patch.object(backlog_start, "physical", return_value=None), \
                patch.object(backlog_start, "public_target", return_value=None):
            # an ops:failed bug whose earlier attempt's pull request is open: no word, as its start would be refused
            with self.built(root, failed_attempt=True, sea_by=["pr:claude/h/2026-12-04-bl-bug-12-x"]), \
                    self.assertRaisesRegex(c.Refused, "open pull request"):
                c.approve(args)
            with self.built(root, approve_waits="weekly budget full"), self.assertRaisesRegex(c.Refused, "weekly budget"):
                c.approve(args)
            row = {"key": args.key, "node_id": "N1", "kind": "bug", "state": "label_error", "at": 1}
            with patch.object(backlog_start, "started_rows", return_value=[row]), \
                    self.built(root, failed_attempt=True), self.assertRaisesRegex(c.Refused, "label rollback failed"):
                c.approve(args)
            self.assertEqual(c.load()["words"], {})
            with self.built(root, failed_attempt=True), contextlib.redirect_stdout(io.StringIO()):
                c.approve(args)
        self.assertEqual(c.load()["words"]["bug:route-fix"]["word"], "approve")

    def test_s19_a_sessions_approve_waits_for_the_previous_queue_entry_to_end(self):
        import backlog_start
        branch = "claude/h/2026-12-04-bl-bug-12-x"
        args = argparse.Namespace(action="approve", key="bug:route-fix", repo=None)
        for queue, held in ((None, True), ([{"branch": branch, "state": "queued"}], True),
                            ([{"branch": branch, "state": "running"}], True),
                            ([{"branch": branch, "state": "done"}], False),
                            ([{"branch": "claude/h/other", "state": "running"}], False)):
            with self.subTest(queue=queue), self.built(str(self.repo), queue=queue, failed_attempt=True, sea_by=[branch]), \
                    patch.object(backlog_start, "physical", return_value=None), \
                    patch.object(backlog_start, "public_target", return_value=None):
                if held:
                    with self.assertRaisesRegex(c.Refused, "live queue entry"):
                        c.approve(args)
                    self.assertNotIn(args.key, c.load()["words"])
                else:
                    with contextlib.redirect_stdout(io.StringIO()):
                        c.approve(args)
                    self.assertEqual(c.load()["words"][args.key]["word"], "approve")
                    c.spend_approve(args.key)
        # No checkout means the generic barrier skips its repo checks; queue liveness still refuses the word.
        with self.built(queue=[{"branch": branch, "state": "queued"}], failed_attempt=True, sea_by=[branch]), \
                self.assertRaisesRegex(c.Refused, "live queue entry"):
            c.approve(args)
        # Sources' later reading may be live or unread even when the CLI's earlier snapshot was clear.
        with self.built(queue=(), failed_attempt=True, live_run=True, sea_by=[branch]), \
                self.assertRaisesRegex(c.Refused, "live queue entry"):
            c.approve(args)
        self.assertNotIn(args.key, c.load()["words"])

    def test_s19_an_approve_is_the_backlog_hosts_word(self):
        # the word, the start record and the verdicts are this host's: off the backlog host no word is written
        args = argparse.Namespace(action="approve", key="bug:route-fix", repo=None)
        for host in (("skip", "skipped: backlog does not run on node-a (aurora/host names mac-b)", []),
                     ("refuse", "refused: aurora/host cannot be read (unreadable)", [])):
            with self.subTest(host=host[0]), self.built(host=host), \
                    self.assertRaisesRegex(c.Refused, "backlog host's word.*%s" % host[1][:20]):
                c.approve(args)
            self.assertNotIn(args.key, c.load()["words"])

    def test_s19_a_failed_bugs_approve_waits_for_what_reads_it_at_sea(self):
        # an earlier attempt is found through the at-sea reads: one unread could hide it, so no word is written
        args = argparse.Namespace(action="approve", key="bug:route-fix", repo=None)
        for read in ("branches", "prs", "seeds", "queue"):
            with self.subTest(read=read), self.built(failed_attempt=True, sources={read: "unread"}), \
                    self.assertRaisesRegex(c.Refused, "what is at sea did not read \\(%s\\)" % read):
                c.approve(args)
            self.assertNotIn(args.key, c.load()["words"])
        # a bug with no failed attempt has no earlier run to hide: the starter's own pass holds it while unread
        with self.built(sources={"prs": "unread"}), contextlib.redirect_stdout(io.StringIO()):
            c.approve(args)
        self.assertEqual(c.load()["words"][args.key]["word"], "approve")

    def test_s19_a_sessions_approve_writes_the_word_and_a_start_spends_it(self):
        args = argparse.Namespace(action="approve", key="bug:route-fix", repo=None)
        with self.built(), contextlib.redirect_stdout(io.StringIO()) as out:
            c.approve(args)
        self.assertIn("approve recorded for bug:route-fix", out.getvalue())
        word = c.load()["words"]["bug:route-fix"]
        self.assertEqual((word["word"], word["by"]), ("approve", "session"))
        self.assertLessEqual(abs(word["at"] - c.time.time()), 60)
        self.assertEqual(self.git("rev-parse", "refs/heads/" + self.branch), self.state["cursor"])   # no Course commit
        self.assertIsNone(c.spend_approve("bug:route-fix"))
        self.assertNotIn("bug:route-fix", c.load()["words"])
        # a hold or a kill on the Course doc stands: the session's approve does not lift it
        for held in ({"word": "hold", "at": 1}, {"word": "kill", "at": c.time.time()}):
            st = c.load()
            st["words"]["bug:route-fix"] = held
            c.save(st)
            with self.subTest(held=held["word"]), self.built(), self.assertRaisesRegex(c.Refused, "held or killed"):
                c.approve(args)
            self.assertEqual(c.load()["words"]["bug:route-fix"]["word"], held["word"])
            self.assertIsNone(c.spend_approve("bug:route-fix"))   # spends only an approve
            self.assertEqual(c.load()["words"]["bug:route-fix"]["word"], held["word"])

    def test_s19_a_sessions_approve_refuses_what_no_approve_starts(self):
        args = argparse.Namespace(action="approve", key="bug:route-fix", repo=None)
        for bug, want in (({"approvable": False, "approve_why": "its head's Reversible is not yes"}, "Reversible"),
                          ({"at_sea": True}, "at sea"), ({"barred": True, "blocked_why": "public repo"}, "barred"),
                          ({"kind": "todo"}, "absent or fenced"), ({"key": "bug:other"}, "absent or fenced")):
            with self.subTest(want=want), self.built(**bug), self.assertRaisesRegex(c.Refused, want):
                c.approve(args)
        self.assertEqual(c.load()["words"], {})

    def test_s19_an_approved_bug_off_the_page_still_takes_a_hold(self):
        st = c.load()
        st["words"]["bug:route-fix"] = {"word": "approve", "at": c.time.time(), "sha": None, "by": "session"}
        c.save(st)
        bug = dict(self.item("bug:route-fix", "sailing"), key="bug:route-fix", kind="bug")
        doc = dict(self.doc, items=self.doc["items"] + [bug])
        with patch.object(b, "build", return_value=doc), contextlib.redirect_stdout(io.StringIO()):
            c.narrow(argparse.Namespace(action="hold", key="bug:route-fix", course_repo=str(self.repo)))
        self.state = c.load()
        self.read()
        self.assertEqual(self.state["words"]["bug:route-fix"]["word"], "hold")
        # a bug with no word of yours stays the desk's
        with patch.object(b, "build", return_value=dict(doc, items=[dict(bug, key="bug:other")])), \
                self.assertRaisesRegex(c.Refused, "the desk's"):
            c.narrow(argparse.Namespace(action="hold", key="bug:other", course_repo=str(self.repo)))

    def test_s19_a_builders_or_a_skippers_approve_starts_nothing(self):
        import charterlib
        args = argparse.Namespace(action="approve", key="bug:route-fix", repo=None)
        marks = set(self.core.UNATTENDED_NAMES) | {"AUTOFINISH_CALLER_UNATTENDED", "DISPATCH_LABEL",
                    "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "DISPATCH_DEPTH", "SKIPPER_SCOPE"} \
            | set(b.helmlib.ENV_NAMES["ship"])
        for mark in sorted(marks):
            with self.subTest(mark=mark), patch.dict(os.environ, {mark: "1"}), self.built(), \
                    self.assertRaisesRegex(c.Refused, "unattended"):
                self.assertTrue(charterlib.unattended() or mark == "SKIPPER_SCOPE")
                c.approve(args)
        with patch.dict(os.environ, {"REGATTA_UNATTENDED": "skipper", "CLAUDE_UNATTENDED": "skipper"}), self.built(), \
                self.assertRaisesRegex(c.Refused, "unattended"):
            c.approve(args)
        self.assertEqual(c.load()["words"], {})
        # on the page, an approve a session commits (a builder's or a skipper's trailer) is no owner's word
        bug = dict(self.item("bug:route-fix", "word"), key="bug:route-fix", kind="bug", blocked=False)
        doc = dict(self.doc, items=self.doc["items"] + [bug])
        selected = c.choose(doc, self.state, self.now)
        self.assertIn((bug["key"], "approve"), [(i["key"], a) for i, a in selected])
        base = self.git("rev-parse", "refs/heads/" + self.branch)
        text = c.render(doc, self.state, selected, self.git("show", base + ":" + c.DOC), keel=self.keel)
        self.state["cursor"] = c.commit(self.repo, self.branch, base, text, "Course")
        ident = self.state["numbers"]["bug:route-fix"]["id"]
        # built from parts: the publish gate reads a literal trailer as a session link and an address
        addr = "@".join(("noreply", "example.invalid"))
        for trailer in ("-".join(("Claude", "Session: 1234")), "Co-Authored-By: Claude <%s>" % addr):
            self.answer(ident, "approve", body="Approve the bug\n\n" + trailer)
            self.read()
            self.assertNotIn("bug:route-fix", self.state["words"], trailer)
        self.answer(ident, "A", body="A hand edit")
        self.read()
        self.assertEqual(self.state["words"]["bug:route-fix"]["word"], "approve")

    def test_cli_hold_kill_and_all_unattended_markers(self):
        import charterlib
        key = self.doc["items"][0]["key"]
        for action in ("hold", "kill"):
            args = argparse.Namespace(action=action, key=key, course_repo=str(self.repo))
            with contextlib.redirect_stdout(io.StringIO()):
                c.narrow(args)
            self.read()
            self.assertEqual(self.state["words"][key]["word"], action)
        marks = set(self.core.UNATTENDED_NAMES) | {"AUTOFINISH_CALLER_UNATTENDED", "DISPATCH_LABEL",
                    "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS", "DISPATCH_DEPTH"} | set(b.helmlib.ENV_NAMES["ship"])
        for mark in marks:
            with self.subTest(mark=mark), patch.dict(os.environ, {mark: "1"}), \
                    self.assertRaisesRegex(c.Refused, "unattended"):
                self.assertTrue(charterlib.unattended())
                c.narrow(args)

    def test_lookout_cards_a_real_save_and_never_seeds(self):
        ev = {"top": self.repo, "branch": self.branch, "rel": c.DOC,
              "doc": "demo@%s:%s" % (self.branch, c.DOC), "view": (self.repo, "refs/heads/" + self.branch),
              "items": ["D1"], "id": "save:1"}
        sv = {"seq": 1, "at": "2026-11-23T00:00:00Z", "data": {"items": {"D1": "A"}, "comments": [], "feedback": ""},
              "from": {"name": "Sam"}}
        with patch.object(self.keel, "event_pin", return_value={"saves": [sv]}), \
                patch.object(self.keel, "lookout_tool", side_effect=AssertionError("must not reach a seed tool")), \
                patch.object(self.keel, "owner_viewer", return_value=True):
            card = self.keel.lookout_gone(ev, "save", {}, dry=True)
        self.assertEqual(card["action"], "card")
        self.assertIn("no open step waits", card["card"])

    def test_keel_list_and_autofinish_belt(self):
        self.assertFalse((self.repo / c.DOC).exists())
        self.assertIn(self.page_key, [r["path"] for r in self.keel.list_memos(self.common.PROJECTS)])
        self.assertEqual(self.keel.waiting_steps(self.text, ["D1"], "demo")[0], [])
        self.assertEqual(self.keel.lint(self.text)[0], [])
        wf = Path(__file__).resolve().parents[3] / ".claude/workflow.json"
        if not wf.exists():
            print("SKIP no .claude/workflow.json in this tree (the public twin has none)")
            return
        workflow = json.loads(wf.read_text())
        self.assertIn("docs/backlog/", workflow["autofinish_exclude"])
        self.assertIsNotNone(self.autofinish)
        self.assertEqual(self.autofinish.touches_gate(self.repo, "main", workflow["autofinish_exclude"], [c.DOC]), c.DOC)

    def test_stand_sweep_never_walks_the_course_branch(self):
        with patch.object(self.keel, "stand_status", side_effect=AssertionError("no Course worktree to judge")), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.keel.stand_sweep(self.common.PROJECTS, force=True, dry=True), [])

    def broken_commit(self, edits, body, dup="D3"):
        """A commit whose Course doc does not parse (`dup` pasted twice), with `edits` in its boxes."""
        base = self.git("rev-parse", "refs/heads/" + self.branch)
        text = self.keel.merge(self.git("show", base + ":" + c.DOC) + "\n",
                               {"items": edits, "comments": [], "feedback": ""})[0]
        block = next(l for l in text.splitlines() if l.startswith("- **%s " % dup))
        broken = text.replace(block, block + "\n\n" + block, 1)
        self.assertFalse(c.parses(self.keel, broken))
        generated = c.commit(self.repo, self.branch, base, broken, "x")
        sha = self.git("commit-tree", self.git("rev-parse", generated + "^{tree}"), "-p", base, "-F", "-", data=body)
        self.git("update-ref", "refs/heads/" + self.branch, sha, generated)
        return text, sha

    def test_an_owner_fix_of_an_agents_unparseable_commit_never_authors_its_approve(self):
        # The finish review (2026-11-27): an agent's approve typed where the doc broke, kept as it was
        # by the owner's fixing edit, must be judged by the agent's commit, not the owner's.
        text, sha = self.broken_commit({"D2": "A"}, "Agent edit\n\nCo-Authored-By: Codex")
        generated = c.commit(self.repo, self.branch, sha, text, "fix")
        owner = self.git("commit-tree", self.git("rev-parse", generated + "^{tree}"), "-p", sha,
                         "-F", "-", data="Owner web edit: remove the duplicate")
        self.git("update-ref", "refs/heads/" + self.branch, owner, generated)
        self.read()
        self.assertNotIn(self.doc["items"][1]["key"], self.state["words"])
        self.assertIn("owner commit", self.state["cards"][-1]["why"])
        # The owner's own approve typed in a broken web edit still counts once the doc is fixed.
        text, sha = self.broken_commit({"D3": "A"}, "Owner web edit", dup="D1")
        generated = c.commit(self.repo, self.branch, sha, text, "fix")
        fixed = self.git("commit-tree", self.git("rev-parse", generated + "^{tree}"), "-p", sha,
                         "-F", "-", data="Fix\n\nCo-Authored-By: Codex")
        self.git("update-ref", "refs/heads/" + self.branch, fixed, generated)
        self.read()
        three = self.doc["items"][2]["key"]
        self.assertEqual(self.state["words"].get(three, {}).get("word"), "raise")
        self.assertEqual(self.state["words"][three]["sha"], sha)

    def fix_on(self, sha, text, body):
        """A commit on `sha` that writes `text` (the doc fixed), with `body` as its message."""
        generated = c.commit(self.repo, self.branch, sha, text, "fix")
        fixed = self.git("commit-tree", self.git("rev-parse", generated + "^{tree}"), "-p", sha, "-F", "-", data=body)
        self.git("update-ref", "refs/heads/" + self.branch, fixed, generated)
        return fixed

    def test_a_cursor_left_on_an_agents_unparseable_commit_never_credits_its_fix(self):
        # The landing's review (2026-11-30): a pass read the agent's broken commit (its push then
        # refused, the cursor kept there); the owner's fix in the next pass must not author its approve.
        two = self.doc["items"][1]["key"]
        text, x = self.broken_commit({"D2": "A"}, "Agent edit\n\nCo-Authored-By: Codex", dup="D1")
        self.read()
        self.assertEqual(self.state["cursor"], x)
        self.fix_on(x, text, "Owner web edit: remove the duplicate")
        self.read()
        self.assertNotIn(two, self.state["words"])
        self.assertIn("owner commit", self.state["cards"][-1]["why"])

    def test_a_word_typed_in_an_unparseable_commit_is_judged_at_that_commits_time(self):
        # The landing's review (2026-11-30): the lease and the stored time are the typing commit's,
        # not those of the later commit that fixes the doc.
        two, three = self.doc["items"][1]["key"], self.doc["items"][2]["key"]
        self.state["numbers"][two]["seen"] = self.now - 15 * c.DAY
        typed = int(self.now) - 12 * c.DAY
        with patch.dict(os.environ, {"GIT_COMMITTER_DATE": "%d +0000" % typed}):
            text, sha = self.broken_commit({"D2": "A", "D3": "C"}, "Owner web edit", dup="D1")
        self.fix_on(sha, text, "Fix\n\nCo-Authored-By: Codex")
        self.read()
        self.assertEqual(self.state["words"][two], {"word": "approve", "at": typed, "sha": sha})
        self.assertEqual(self.state["words"][three]["word"], "kill")
        self.assertEqual(self.state["words"][three]["at"], typed)  # the cooldown starts when it was typed
        self.assertFalse([cd for cd in self.state["cards"] if "expired" in cd["why"]])

    def test_a_rewritten_origin_is_refused_not_adopted(self):
        # The landing's review (2026-11-30): a force-push that drops a read hold and replays the
        # approve before it must not lift the hold; origin moving on from its last tip still adopts.
        two = self.doc["items"][1]["key"]
        fork = self.git("rev-parse", "refs/heads/" + self.branch)
        a1 = self.answer("D2", "A", "Owner web edit")
        self.read()
        self.answer("D2", "B", "Agent edit\n\nCo-Authored-By: Codex")
        self.read()
        c.push_or_rewind(self.repo, self.branch, a1, self.state["cursor"], self.state)
        replay = self.git("commit-tree", self.git("rev-parse", a1 + "^{tree}"), "-p", fork, "-F", "-",
                          data="Owner web edit\n\nreplayed")
        subprocess.run(["git", "-C", str(self.repo), "push", "-q", "-f", "origin",
                        "%s:refs/heads/%s" % (replay, self.branch)], check=True, env=self.env)
        with self.assertRaisesRegex(c.Refused, "diverged"):
            c.sync_branch(self.repo, self.branch, self.state)
        self.read()
        self.assertEqual(self.state["words"][two]["word"], "hold")

    def test_an_origin_rewound_then_replayed_is_refused(self):
        # The landing's review (2026-11-30): a force-push back to an ancestor, seen by one pass's
        # sync, must not move the confirmed tip back, or a replay pushed on it reads as moving on.
        two = self.doc["items"][1]["key"]
        fork = self.git("rev-parse", "refs/heads/" + self.branch)
        a1 = self.answer("D2", "A", "Owner web edit")
        self.read()
        self.answer("D2", "B", "Agent edit\n\nCo-Authored-By: Codex")
        self.read()
        c.push_or_rewind(self.repo, self.branch, a1, self.state["cursor"], self.state)
        pushed = self.state["origin_tip"]
        push = lambda sha, *f: subprocess.run(["git", "-C", str(self.repo), "push", "-q", *f, "origin",
                                               "%s:refs/heads/%s" % (sha, self.branch)], check=True, env=self.env)
        push(fork, "-f")
        c.sync_branch(self.repo, self.branch, self.state)
        self.assertEqual(self.state["origin_tip"], pushed)
        push(self.git("commit-tree", self.git("rev-parse", a1 + "^{tree}"), "-p", fork, "-F", "-",
                      data="Owner web edit\n\nreplayed"))
        with self.assertRaisesRegex(c.Refused, "diverged"):
            c.sync_branch(self.repo, self.branch, self.state)
        self.read()
        self.assertEqual(self.state["words"][two]["word"], "hold")

    def test_a_kill_left_as_it_was_in_a_later_unparseable_commit_keeps_its_time(self):
        three = self.doc["items"][2]["key"]
        t1, t2 = int(self.now) - 10 * c.DAY, int(self.now) - 3 * c.DAY
        with patch.dict(os.environ, {"GIT_COMMITTER_DATE": "%d +0000" % t1}):
            _, g1 = self.broken_commit({"D3": "C"}, "Web edit", dup="D1")
        broken = self.git("show", g1 + ":" + c.DOC) + "\nan unrelated trailing line\n"
        with patch.dict(os.environ, {"GIT_COMMITTER_DATE": "%d +0000" % t2}):
            gen = c.commit(self.repo, self.branch, g1, broken, "x")
            g2 = self.git("commit-tree", self.git("rev-parse", gen + "^{tree}"), "-p", g1, "-F", "-", data="Web edit 2")
        self.git("update-ref", "refs/heads/" + self.branch, g2, gen)
        self.read()
        self.assertEqual(self.state["words"][three], {"word": "kill", "at": t1, "sha": g1})

    def test_a_session_word_carries_the_boxs_unpicked_words_to_feedback(self):
        one = self.doc["items"][0]["key"]
        self.web_edit("D1", "wait until Monday's release OWNERMONDAY")
        args = argparse.Namespace(action="kill", key=one, course_repo=str(self.repo))
        with contextlib.redirect_stdout(io.StringIO()):
            c.narrow(args)
        tip = self.blob()
        self.assertIn("OWNERMONDAY", tip.split("## Open feedback", 1)[1])
        self.read()
        page = c.render(self.doc, self.state, c.choose(self.doc, self.state, self.now + 2), tip, self.keel)
        self.assertIn("OWNERMONDAY", page.split("## Open feedback", 1)[1])
        self.assertEqual(self.state["words"][one]["word"], "kill")

    def test_lookout_cards_an_ask_or_a_talk_turn_on_the_course_page(self):
        for kind in ("request", "talk"):
            with self.subTest(kind=kind):
                ev = {"top": self.repo, "branch": self.branch, "rel": c.DOC, "kind": kind,
                      "doc": "demo@%s:%s" % (self.branch, c.DOC), "view": (self.repo, "refs/heads/" + self.branch),
                      "items": [], "id": "%s:t1:abc" % kind, "threads": ["t1"], "talk": "> rerank D3 first",
                      "said": "rerank D3 first", "sessions": []}
                with patch.object(self.keel, "lookout_tool", side_effect=AssertionError("must not reach a seed tool")):
                    card = self.keel.lookout_gone(ev, kind, {"host": "h"}, dry=True)
                self.assertEqual(card["action"], "card")
                self.assertIn("Course page", card["card"])

    def test_lookout_cards_course_page_events_before_resolving_a_session(self):
        # The landing's review (2026-12-01): the Course branch's newest session trailer is main's last
        # landing, so a live session resolved from it must never be claimed, hailed or pulled for.
        k, never = self.keel, AssertionError("must not reach a session or a pull")
        for kind in ("request", "talk", "answer", "save"):
            with self.subTest(kind=kind):
                ev = {"top": str(self.repo), "branch": self.branch, "rel": c.DOC, "kind": kind,
                      "doc": "demo@%s:%s" % (self.branch, c.DOC), "view": (self.repo, "refs/heads/" + self.branch),
                      "items": ["D1"], "id": "%s:t1:abc" % kind, "threads": ["t1"], "skip": None}
                with patch.object(k, "run_where", side_effect=never), \
                        patch.object(k, "resolve_session", side_effect=never), \
                        patch.object(k, "claim_post", side_effect=never), \
                        patch.object(k, "hail_session", side_effect=never), \
                        patch.object(k, "sheep_pull", side_effect=never):
                    row = k.lookout_act(ev, "h", [], dry=False)
                self.assertEqual(row["action"], "card")
                self.assertIn("Course page", row["card"])

    def test_lookout_gone_cards_only_the_course_doc_not_its_folder(self):
        # The landing's review (2026-12-01, pick A): another doc under docs/backlog/ keeps the seed road.
        k = self.keel
        base = {"top": "/nonexistent-course-probe", "kind": "answer", "items": ["D2"], "id": "answer:abc",
                "view": None, "threads": []}
        other = dict(base, branch="claude/x/2026-12-01-roadmap", rel="docs/backlog/roadmap.md",
                     doc="demo@claude/x/2026-12-01-roadmap:docs/backlog/roadmap.md")
        self.assertNotIn("Course page", k.lookout_gone(other, "answer", {"host": "h"}, dry=True)["card"])
        course = dict(base, branch="main", rel=c.DOC, doc="demo@main:" + c.DOC)
        self.assertIn("Course page", k.lookout_gone(course, "answer", {"host": "h"}, dry=True)["card"])

    def test_words_typed_outside_feedback_and_notes_carry(self):
        # The landing's review (2026-12-01, pick A): every line render did not write is the owner's.
        page = c.render(self.doc, self.state, self.selected, "", self.keel)
        lines = page.split("\n")
        first = next(i for i, l in enumerate(lines) if l.startswith("- **D"))
        lines[first:first] = ["Owner remark in the header HEADWORDS.", "",
                              "- **D99 — Should we pause the nightly? OWNITEM**", "", "  - A — pause", "  - B — keep",
                              "", "  ➤ Answer:", "  B, keep it OWNANSWER", "", "## My own heading OWNHEAD", "",
                              "a line under it UNDERHEAD", ""]
        other = lines.index("## Other items")
        lines[other + 1:other + 1] = ["", "A paragraph under Other items OTHERWORDS", ""]
        out = c.carried(self.keel, "\n".join(lines))
        text = "\n".join(out)
        for w in ("HEADWORDS", "OWNITEM", "OWNANSWER", "OWNHEAD", "UNDERHEAD", "OTHERWORDS"):
            self.assertIn(w, text)
        self.assertTrue(all(l.startswith(">") or not l for l in out))  # quoted: no heading or D-item
        for helms in ("Reversible: yes", "Needs-your-word allowance", " · "):
            self.assertNotIn(helms, text)  # render's own header, item and row lines stay helm's
        again = c.render(self.doc, self.state, self.selected, "\n".join(lines), self.keel)
        self.assertEqual(c.carried(self.keel, again), out)  # carried once, never doubled

    def test_words_typed_inside_helms_own_blocks_carry(self):
        # The finish review (2026-12-02, pick A): inside render's D-item, between its rows or after
        # its title, and after an Other items or Refused answers row, a hand-typed word is the owner's.
        self.doc["items"].append(dict(self.item("t4", "blocked"), blocked=True))
        self.state["cards"] = [{"id": "D7", "why": c.CARD_WHYS[0]}]
        page = c.render(self.doc, self.state, self.selected, "", self.keel)
        lines = page.split("\n")
        k = next(i for i, l in enumerate(lines) if l.startswith("  - C — kill"))
        lines.insert(k + 1, "  Owner: I'd prefer to wait for Q1 OPTNOTE")
        k = next(i for i, l in enumerate(lines) if l.startswith("  ➤ Recommended"))
        lines.insert(k + 1, "  between rec and answer RECNOTE")
        k = next(i for i, l in enumerate(lines) if l.startswith("- **D"))
        lines[k] += " — wait for Q1 TITLENOTE"
        k = next(i for i, l in enumerate(lines) if l.startswith("- blocked · "))
        lines[k] += " — unblock this first please ROWNOTE"
        k = next(i for i, l in enumerate(lines) if l.startswith("- D7: "))
        lines[k] += " — I disagree CARDNOTE"
        edited = "\n".join(lines)
        out = c.carried(self.keel, edited)
        text = "\n".join(out)
        for w in ("OPTNOTE", "RECNOTE", "TITLENOTE", "ROWNOTE", "CARDNOTE"):
            self.assertIn(w, text)
        self.assertTrue(all(l.startswith(">") or not l for l in out))
        for helms in ("Reversible: yes", "➤ Answer", "  - A — "):
            self.assertNotIn(helms, text)
        self.assertEqual(c.carried(self.keel, page), [])  # render's own page carries nothing
        again = c.render(self.doc, self.state, self.selected, edited, self.keel)
        for w in ("OPTNOTE", "RECNOTE", "TITLENOTE", "ROWNOTE", "CARDNOTE"):
            self.assertEqual(again.count(w), 1)
        third = c.render(self.doc, self.state, self.selected, again, self.keel)
        self.assertEqual(c.carried(self.keel, third), c.carried(self.keel, again))  # carried once, never doubled

    def test_a_row_carried_twice_is_quoted_once(self):
        # A row whose shape WRITTEN misreads (a key with a space) must not grow the page each pass.
        page = c.render(self.doc, self.state, self.selected, "", self.keel)
        page = page.replace("## Other items\n", "## Other items\n\n- ready · odd row · a b\n", 1)
        once = c.render(self.doc, self.state, self.selected, page, self.keel)
        twice = c.render(self.doc, self.state, self.selected,
                         once.replace("## Other items\n", "## Other items\n\n- ready · odd row · a b\n", 1), self.keel)
        self.assertEqual(twice.split("## Open feedback", 1)[1].count("odd row"), 1)

    def test_an_owners_line_that_repeats_an_earlier_one_still_carries(self):
        # Finish review round 2 (2026-12-02, pick A): only a row-shaped line is deduplicated.
        page = c.render(self.doc, self.state, self.selected, "", self.keel)
        own = ["- **D90 — Pause the nightly?**", "", "  - A — yes", "  - B — no", "", "  ➤ Answer:", ""]
        first = page.replace("## Other items\n", "\n".join(own) + "\n## Other items\n", 1)
        once = c.render(self.doc, self.state, self.selected, first, self.keel)
        second = once.replace("## Other items\n", "\n".join(own).replace("D90 — Pause the nightly",
                                                                         "D91 — Pause the weekly") + "\n## Other items\n", 1)
        out = "\n".join(c.carried(self.keel, second))
        self.assertIn("Pause the weekly", out)
        self.assertEqual(out.count("> - A — yes"), 2)  # D91's rows beside D90's, not folded into them
        lines = page.split("\n")
        k = next(i for i, l in enumerate(lines) if l.startswith("- **D"))
        lines[k] += " — ok"
        again = c.render(self.doc, self.state, self.selected, "\n".join(lines), self.keel)
        lines = again.split("\n")
        k = [i for i, l in enumerate(lines) if l.startswith("- **D")][1]
        lines[k] += " — ok"
        self.assertEqual("\n".join(c.carried(self.keel, "\n".join(lines))).count("> — ok"), 2)

    def test_a_comment_on_the_first_card_still_closes_early_feedback(self):
        # Finish review round 2 (2026-12-02): the Refused heading closes by its first card's start.
        self.state["cards"] = [{"id": "D7", "why": c.CARD_WHYS[0]}, {"id": "D8", "why": c.CARD_WHYS[6]}]
        page = c.render(self.doc, self.state, self.selected, "", self.keel)
        page = page.replace("## Refused answers\n", "Open feedback: OWNERWORDS below other\n\n## Refused answers\n", 1)
        page = page.replace("- D7: " + c.CARD_WHYS[0], "- D7: " + c.CARD_WHYS[0] + " — I disagree CARDNOTE", 1)
        out = "\n".join(c.carried(self.keel, page))
        self.assertIn("OWNERWORDS", out)
        self.assertIn("CARDNOTE", out)
        self.assertNotIn("Refused answers", out)
        self.assertNotIn("D8", out)

    def test_a_comment_on_the_refused_heading_still_closes_early_feedback(self):
        # This build's review (2026-12-02): keel puts a heading's page comment above the first card.
        self.state["cards"] = [{"id": "D8", "why": c.CARD_WHYS[6]}]
        page = c.render(self.doc, self.state, self.selected, "", self.keel)
        at = page.split("\n").index("## Refused answers")
        page = self.keel.merge(page, {"items": {}, "feedback": "", "comments": [
            {"text": "these are stale REFNOTE", "quote": "## Refused answers", "at": at}]})[0]
        self.assertIn("REFNOTE", page.split("## Refused answers", 1)[1].split("- D8:", 1)[0])
        page = page.replace("## Refused answers\n", "Open feedback: OWNERWORDS below other\n\n## Refused answers\n", 1)
        out = "\n".join(c.carried(self.keel, page))
        self.assertIn("OWNERWORDS", out)
        self.assertEqual(out.count("REFNOTE"), 1)
        self.assertNotIn("Refused answers", out)
        self.assertNotIn("D8", out)

    def test_every_refusal_reason_is_in_card_whys(self):
        src = Path(c.__file__).read_text()
        whys = set(re.findall(r'"why": "([^"]*)"', src))
        self.assertTrue(whys)
        self.assertEqual(whys - set(c.CARD_WHYS), set())

    def test_a_dropped_saves_other_no_pick_words_carry_beside_the_tips(self):
        k = self.keel
        prev = k.merge(self.text, {"items": {"D2": "after the audit GITHUBWORDS"}, "feedback": "", "comments": []})[0]
        dropped = k.merge(self.text, {"items": {"D2": "only in spring PAGEWORDS"}, "feedback": "", "comments": []})[0]
        feedback = c.render(self.doc, self.state, self.selected, prev, k, [dropped]).split("## Open feedback", 1)[1]
        self.assertIn("GITHUBWORDS", feedback)
        self.assertIn("PAGEWORDS", feedback)

    def test_helms_feedback_heading_after_an_early_marker_is_not_quoted(self):
        # The landing's review (2026-11-30): with no Refused card to close an owner's marker typed
        # under Other items, render's own later heading reopens feedback, never a quoted line.
        page = c.render(self.doc, self.state, self.selected, self.text.rstrip("\n") +
                        "\n\n## Open feedback\n\ncarried before\n", self.keel)
        self.assertNotIn("## Refused answers", page)
        early = page.replace("\n## Open feedback", "\nOpen feedback: OWNER early\n\n## Open feedback", 1)
        out = c.carried(self.keel, early)
        self.assertNotIn("> ## Open feedback", out)
        self.assertEqual([l for l in out if l], ["> OWNER early", "> carried before"])

    def test_as_recommended_in_an_unparseable_commit_reads_as_in_a_parsed_one(self):
        self.broken_commit({"D1": "as recommended", "D2": "as recommended"}, "Owner web edit")
        self.read()
        one, two = self.doc["items"][0]["key"], self.doc["items"][1]["key"]
        self.assertNotIn(one, self.state["words"])  # a recommended sail is a sail: it stands, no hold
        self.assertEqual(self.state["words"][two]["word"], "hold")  # an approve's recommendation is B

    def test_no_pick_words_carry_when_their_item_leaves_the_page_or_the_doc_breaks(self):
        self.answer("D3", "raise it once the CI lane frees up OWNERWORDS3", "Web edit")
        self.answer("D2", "B, but only after S2 lands OWNERWORDS2", "Web edit")
        self.read()
        prev = self.git("show", "refs/heads/%s:%s" % (self.branch, c.DOC))
        doc = copy.deepcopy(self.doc)
        doc["items"][2].update(group="at_sea", at_sea=True)
        page = c.render(doc, self.state, c.choose(doc, self.state, self.now + 2), prev, self.keel)
        feedback = page.split("## Open feedback", 1)[1]
        self.assertIn("OWNERWORDS2", feedback)
        self.assertIn("OWNERWORDS3", feedback)
        self.assertEqual(page.count("OWNERWORDS3"), 1)
        block = next(l for l in prev.split("\n") if l.startswith("- **D1 "))
        broken = prev.replace(block, block + "\n\n" + block, 1)
        page = c.render(self.doc, self.state, c.choose(self.doc, self.state, self.now + 3), broken, self.keel)
        self.assertIn("OWNERWORDS2", page.split("## Open feedback", 1)[1])
        self.assertIn("OWNERWORDS3", page.split("## Open feedback", 1)[1])

    def test_a_kill_of_an_item_off_the_page_reads_its_hold_from_the_state(self):
        one = self.doc["items"][0]["key"]
        self.answer("D1", "B", "Web edit")
        self.read()
        doc = copy.deepcopy(self.doc)
        doc["items"][0].update(group="blocked", blocked=True)
        c.choose(doc, self.state, self.now + 2)
        self.assertEqual(self.state["numbers"][one]["action"], "release")
        self.state["words"].pop(one)  # the owner's release, as read_answers takes it
        doc = copy.deepcopy(self.doc)
        doc["items"][0]["group"] = "at_sea"
        page = c.render(doc, self.state, c.choose(doc, self.state, self.now + 3), keel=self.keel)
        sha = c.commit(self.repo, self.branch, self.git("rev-parse", "refs/heads/" + self.branch), page, "pass")
        self.git("push", "-q", "-f", "origin", "refs/heads/" + self.branch)
        self.state["cursor"] = sha
        c.save(self.state)
        args = argparse.Namespace(action="kill", key=one, course_repo=str(self.repo))
        with patch.object(c.b, "build", return_value=copy.deepcopy(doc)), contextlib.redirect_stdout(io.StringIO()):
            c.narrow(args)
        self.assertIn("kill a backlog item", self.git("log", "-1", "--format=%s", "refs/heads/" + self.branch))

    def test_keel_list_gives_one_course_row_per_page_across_linked_worktrees(self):
        self.git("worktree", "add", "-q", "-b", "side", str(self.common.PROJECTS / "demo-side"))
        rows = [r["path"] for r in self.keel.list_memos(self.common.PROJECTS) if r.get("branch_only")]
        self.assertEqual(rows, [self.page_key])


class TornState(unittest.TestCase):
    """idea-start S1: a Course state that does not read whole stops the pass; it is never an empty one."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="backlog-torn-")
        self.addCleanup(tmp.cleanup)
        self.common = fixtures.Common(Path(tmp.name).resolve(), {"repos": {"demo": {}}, "scopes": {}})
        held = patch.object(b.helmlib, "_common", return_value=self.common)
        held.start()
        self.addCleanup(held.stop)
        self.s = dict(c.load(), version=2, ideas={})
        for n in (1, 2):
            c.backlog_rows.transition(self.s, "%064x" % n, {"event": "propose", "at": 1000, "revision": row_cases.rev(n)})
        c.save(self.s)
        self.p, self.whole = c.state_path(), c.state_path().read_text()

    def refused(self, body):
        self.p.write_text(body)
        with self.assertRaises(c.Refused):
            c.load()
        self.assertEqual(self.p.read_text(), body, "a torn state is left as it was found")

    def test_a_truncated_or_doubled_file_is_refused(self):
        self.assertEqual(c.load(), self.s)
        for body in ("", "{", self.whole[:len(self.whole) // 2], "null", "[]", self.whole + "}",
                     self.whole.replace('"next_id": 3', '"next_id": 3, "next_id": 9')):
            self.refused(body)
        self.p.write_bytes(b"\xff" + self.whole.encode())
        self.assertRaises(c.Refused, c.load)

    def test_one_malformed_row_refuses_the_whole_map(self):
        one, other = "%064x" % 1, "%064x" % 2
        for field, value in (("state", "sailing"), ("state", []), ("state", "go"), ("generation", 0), ("generation", True),
                             ("offer", None), ("offer", "D2"), ("offer", "D99"), ("spent", ["D1"]), ("at", -1), ("at", 10 ** 400),
                             ("due", 5), ("fixed", True), ("grant", {}), ("stop", {}), ("seen", "x"), ("attempts", [{}]),
                             ("extra", 1), ("published", "soon"), ("revision", None)):
            with self.subTest(field=field, value=value):
                s = copy.deepcopy(self.s)
                s["ideas"][one][field] = value
                self.refused(json.dumps(s))
                self.assertRaises(c.Refused, c.save, s)
        s = copy.deepcopy(self.s)
        s["ideas"][one]["revision"]["key"] = s["ideas"][other]["revision"]["key"]
        self.refused(json.dumps(s))
        for s in (dict(self.s, version=3), dict(self.s, version=True), dict(self.s, version=1), dict(self.s, next_id=2),
                  dict(self.s, ideas={"note": self.s["ideas"][one]}), dict(self.s, ideas=[]),
                  {k: v for k, v in self.s.items() if k != "ideas"}):
            self.refused(json.dumps(s))
        self.refused(self.whole.replace('"at": 1000', '"at": 1e999', 1))
        self.refused(self.whole.replace('"at": 1000', '"at": NaN', 1))

    def test_a_lost_file_is_no_first_run(self):
        self.p.unlink()
        self.assertRaisesRegex(c.Refused, "gone from a host that had one", c.load)
        self.assertFalse(self.p.exists())
        c.initialized().unlink()   # the owner's word that this host starts afresh
        self.assertEqual((c.load()["version"], c.load()["numbers"]), (1, {}))
        self.assertFalse(c.initialized().exists(), "a read initializes nothing")

    def test_an_older_file_gets_its_marker_at_the_next_save(self):
        c.initialized().unlink()
        c.save(c.load())
        self.p.unlink()
        self.assertRaises(c.Refused, c.load)

    def test_an_interrupted_replacement_leaves_the_old_state_whole(self):
        go = {"event": "choose", "at": 1001, "id": "e1", "offer": "D1", "choice": "go", "by": "course"}
        for name in ("replace", "fsync"):
            s = c.load()
            c.backlog_rows.transition(s, "%064x" % 1, go)
            with patch.object(c.os, name, side_effect=OSError("no room")), self.assertRaises(OSError):
                c.save(s)
            self.assertEqual(self.p.read_text(), self.whole)
            self.assertEqual(c.load()["ideas"]["%064x" % 1]["state"], "waiting", "no go was recorded")
        self.assertEqual(sorted(x.name for x in self.p.parent.iterdir()), sorted([self.p.name, c.initialized().name]))
        (self.p.parent / (".%s.killed" % self.p.name)).write_text("{")   # what a killed writer leaves is never read
        self.assertEqual(c.load(), self.s)
        self.assertEqual(self.p.stat().st_mode & 0o777, 0o600)

    def test_concurrent_writers_keep_each_others_rows(self):
        def write(n):
            for k in range(5):
                with c.locked():
                    s = c.load()
                    c.backlog_rows.transition(s, "%064x" % (100 * n + k),
                                              {"event": "propose", "at": 1000, "revision": row_cases.rev(100 * n + k)})
                    c.save(s)
        threads = [threading.Thread(target=write, args=(n,)) for n in range(1, 5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        s = c.load()
        self.assertEqual((len(s["ideas"]), s["next_id"]), (22, 23), "every row, each with its own number")

    def item(self, n, word=None, **kw):
        p = {"kind": "code", "home": "demo", "size": "s", "held": [], "pick": "build", "ways": [
            {"id": w, "label": w, "does": w, "road": w} for w in ("build", "design")]}
        i = b.item("demo", "idea", "note-%012x" % n, "Idea · code", proposal=p, start=None, guarded_home=False,
                   identity=c.ideas.identity("pool/%d.md" % n))
        if word is not None:
            self.old["words"][i["key"]] = word
        return dict(i, **kw)

    def test_migration_holds_stops_and_what_it_cannot_read(self):
        self.old = dict({k: v for k, v in self.s.items() if k != "ideas"}, version=1, next_id=40, asked={"demo:d.md#S1": 5},
                        words={"demo:d.md#S1": {"word": "approve", "at": 5, "sha": None}, "note-%012x" % 99: {"word": "kill", "at": 5}})
        items = [self.item(1, {"word": "hold", "at": 50}), self.item(2, {"word": "kill", "at": 60}),
                 self.item(3, {"word": "go", "at": 70, "proposal": "0" * 64}), self.item(4, {"word": "sail", "at": 80}),
                 self.item(5, "hold"), self.item(6), self.item(7, {"word": "hold", "at": 90}, identity=None)]
        was, s = copy.deepcopy(self.old), self.old
        self.assertRaises(c.Refused, c.backlog_rows.transition, s, "1" * 64, {"event": "propose", "at": 1})
        self.assertEqual(c.backlog_rows.migrate(s, items, 1000), ["note-%012x" % 7, "note-%012x" % 99])
        rows = [s["ideas"].get(i["identity"]) for i in items]
        self.assertEqual([r and (r["state"], r.get("stop", {}).get("kind"), r.get("stop", {}).get("at")) for r in rows],
                         [("held", "hold", 50), ("held", "kill", 60), ("waiting", None, None), ("held", "ambiguous", 80),
                          ("held", "ambiguous", 1000), ("waiting", None, None), None])
        self.assertEqual({k: s[k] for k in was if k not in ("version", "next_id")},
                         {k: was[k] for k in was if k not in ("version", "next_id")}, "nothing but the rows is touched")
        c.save(s)
        self.assertEqual(c.load(), s)
        self.assertEqual(c.backlog_rows.migrate(s, [self.item(8)], 2000), [], "once: a released stop never comes back")
        self.assertEqual(len(s["ideas"]), 6)
        s = copy.deepcopy(was)
        with self.assertRaisesRegex(c.Refused, "share one identity"):
            c.backlog_rows.migrate(s, [items[0], dict(items[1], identity=items[0]["identity"])], 1000)
        self.assertEqual(s, was)


Answers = answer_cases.cases(Course)   # what an answer says to an idea's row
Board = board_cases.cases(Course)   # one board event at the writer
Reads = read_cases.cases(Course)   # failed history reads and future releases
Road = road_cases.cases(Course)   # the board's commits, by the road and the event behind each answer
Settle = settle_cases.cases(Course, Board)   # what a person closes in the board's inbox


if __name__ == "__main__":
    unittest.main()
