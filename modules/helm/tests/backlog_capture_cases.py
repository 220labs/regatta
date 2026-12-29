"""S13's closed eligibility seam: trusted keyed source fixtures, no admission or queue calls."""
import json
import os
from pathlib import Path
import time
import unittest
from unittest.mock import patch

# ssh to the one host the fleet's config names: the far shell parses the words again, in that login's own home
SSH = """#!/bin/sh
printf '%s\\n' "$*" >> "$SSH_LOG"
while [ "$1" = -o ]; do shift 2; done
host=$1; shift
[ "$host" = deskbox-fleet ] && [ "$SSH_ROAD" != down ] || { echo "ssh: connect to $host: refused" >&2; exit 255; }
[ "$SSH_ROAD" != slow ] || exec sleep 20
printf 'Welcome to deskbox\\n'
cat > "$SSH_LOG.sent"
export HOME="$SSH_HOME" REGATTA_CONFIG="$SSH_HOME/cfg" HELM_STATE_DIR="$SSH_HOME/state"
sh -c "$*" < "$SSH_LOG.sent"
"""
DROP = "2026-12-28-101500-drop-0a1b2c3d.txt"


def cases(base):
    import backlog_idea_brief as ib
    import backlog_ideas as ideas
    import idea_capture
    import test_backlog as fixtures

    class CaptureEligibility(unittest.TestCase):
        setUpClass = classmethod(base.setUpClass.__func__)
        tearDownClass = classmethod(base.tearDownClass.__func__)
        setUp, idea = base.setUp, base.idea

        def fixture(self, mode="spoken", road="memo", **fields):
            stamp = dict(when="now", strength="clause", mode=mode, road=road)
            i, act = self.idea(start=stamp, **fields)
            act["capture"] = dict(verified=True)
            return i, act

        def judge(self, i, act):
            with patch.object(fixtures.b, "peer_read", return_value=[act]), \
                    patch.object(ib.st, "run_tool", side_effect=AssertionError("admission ran")):
                result = ib.eligibility(i, self.c)
            self.assertNotIn("canary", json.dumps(result))
            return result

        def typed(self, proof, mode="typed", **capture):
            i, act = self.fixture(mode, "editor")
            act["capture"] = dict(dict(clean=True, drop_file="drop.txt", file_sha256="a" * 64, drop_path_sha256="b" * 64), **capture)
            with patch.object(idea_capture, "find_proof", return_value=proof) as read:
                got = self.judge(i, act)
            self.assertEqual(read.call_args.kwargs, dict(drop_file="drop.txt", file_sha256="a" * 64))
            return got

        def test_an_attended_editor_act_is_eligible_and_each_lack_of_it_asks(self):
            proof = dict(road=idea_capture.EDITOR_ROAD, source="editor", token_verified=False, drop_path_sha256="b" * 64,
                         held=[], state="queued")
            got = self.typed(proof)
            self.assertTrue(got["eligible"], got)
            self.assertFalse(got["spoken_wait"])
            for bad in (None, dict(proof, road="editor"), dict(proof, source="unattended"), dict(proof, source="board"),
                        dict(proof, held=["send"], state="yours"), dict(proof, state="kept"), dict(proof, held=None),
                        dict(proof, drop_path_sha256="c" * 64), dict(proof, road="board (signed)", token_verified=True)):
                self.assertFalse(self.typed(bad)["eligible"], bad)
            self.assertIn("owner step", self.typed(dict(proof, held=["send"], state="yours"))["why"])
            self.assertIn("no attended proof", self.typed(None)["why"])
            unclean = self.typed(proof, clean=False, why="capture word is not one plain parsed clause")
            self.assertEqual((unclean["eligible"], unclean["why"]), (False, "capture word is not one plain parsed clause"))
            self.assertFalse(self.typed(proof, mode="spoken")["eligible"])
            i, act = self.fixture("typed", "editor")   # the label, and a `verified` the note's reader never gives an editor act
            with patch.object(idea_capture, "find_proof", return_value=None):
                self.assertFalse(self.judge(i, act)["eligible"])

        def peer(self):
            """`deskbox`, where the act was typed: a home, a key and a store of its own behind the ssh stand-in."""
            self.desk, self.log, stub = self.root / "desk", self.root / "ssh.log", self.root / "ssh"
            self.store = self.desk / "state/actions.jsonl"
            for path, text in ((stub, SSH), (self.desk / "cfg/home", str(Path(ib.__file__).resolve().parents[3]) + "\n"), (self.log, "")):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
            stub.chmod(0o755)
            self.env = dict(ASK_SSH=str(stub), SSH_LOG=str(self.log), SSH_HOME=str(self.desk), SSH_ROAD="up",
                            HELM_STATE_DIR=str(self.root / "here"), PLAN_HOST="buildbox")
            quiet = patch.dict(ib._QUIET, clear=True)
            quiet.start()
            self.addCleanup(quiet.stop)
            self.file_there()

        def file_there(self, eid="editor-1", **changed):
            rec = dict(eid=eid, status="filed", road=idea_capture.EDITOR_ROAD, source="editor", token_verified=False,
                       cap_meta={"received_at": 1.0}, now=2.0, start=None, text_sha256="d" * 64, file_sha256="a" * 64, drop_file=DROP,
                       drop_path_sha256="e" * 64, held=[], state="queued")
            with patch.object(idea_capture.helmlib, "host", return_value=changed.pop("host", "deskbox")):
                idea_capture._save_proof_unlocked(self.store, idea_capture.load_proofs(self.store), eid,
                                                  lambda key: idea_capture._make_proof_record(key=key, **dict(rec, **changed)))

        def ask(self, road="up", mode="typed", calls=None, **capture):
            """Eligibility on `buildbox`, whose own store is empty and whose inbox stands at another path. CALLS: how often ssh ran."""
            import asklib
            i, act = self.fixture(mode, "editor")
            act["capture"] = dict(dict(clean=True, drop_file=DROP, file_sha256="a" * 64, drop_path_sha256="b" * 64, host="deskbox",
                                       host_path_sha256="e" * 64), **capture)
            lines = {"regatta/fleet-ssh": ["DeskBox: deskbox-fleet"]}
            before = len(self.log.read_text().splitlines())
            with patch.dict(os.environ, dict(self.env, SSH_ROAD=road)), patch.object(asklib, "peer_hosts", return_value={}), \
                    patch.object(asklib._common(), "config_lines", side_effect=lambda key: lines.get(key)):
                os.environ.pop("PLAN_NO_PEER", None)
                got = self.judge(i, act)
            self.assertFalse((self.root / "here").exists(), "asking wrote here")
            self.assertEqual(set(got), {"eligible", "spoken_wait", "why"})
            if calls is not None:
                self.assertEqual(len(self.log.read_text().splitlines()) - before, calls)
            return got["eligible"], got["why"]

        def test_the_host_an_act_was_typed_on_answers_for_its_own_record_alone(self):
            self.peer()
            before = sorted((p.name, p.read_bytes()) for p in self.store.parent.iterdir())
            for _ in "ab":   # asked twice: the same yes, and nothing kept of the first
                self.assertEqual(self.ask(calls=1), (True, "capture eligible; admission checks still required"))
            self.assertEqual(sorted((p.name, p.read_bytes()) for p in self.store.parent.iterdir()), before)
            sent = self.log.with_name("ssh.log.sent").read_text() + self.log.read_text()
            key = idea_capture.proofs_key_path(self.store).read_text().strip()
            for private in ("canary", key, "d" * 64, str(self.root / "here")):
                self.assertNotIn(private, sent)
            self.assertIn(DROP, sent)
            for lack in (dict(file_sha256="c" * 64), dict(host_path_sha256="b" * 64), dict(drop_file=DROP.replace("0a", "0b"))):
                self.assertEqual(self.ask(**lack), (False, "the host it was typed on holds no attended proof of it"), lack)

        def test_a_record_on_the_peer_that_is_edited_doubled_or_no_attended_act_asks(self):
            none = "the host it was typed on holds no attended proof of it"
            self.peer()
            store = idea_capture.proofs_path(self.store)
            whole = store.read_text()
            store.write_text(whole.replace('"kept"', '"queued"').replace('"held": []', '"held": ["send"]'))
            self.assertNotEqual(store.read_text(), whole)
            self.assertEqual(self.ask(), (False, none))
            store.write_text(whole)
            for changed, why in ((dict(road="editor"), none), (dict(road="board (signed)", source="board"), none),
                                 (dict(held=["send"], state="yours"), "the typed words name an owner step or were not queued"),
                                 (dict(state="kept"), "the typed words name an owner step or were not queued"),
                                 (dict(host="farbox"), "the proof of it names another host"), (dict(host="Desk Box"), "the proof of it names another host")):
                self.file_there(**changed)
                self.assertEqual(self.ask(), (False, why), changed)
            self.file_there(host="DeskBox")   # a Mac's own spelling
            self.assertTrue(self.ask()[0])
            self.file_there("editor-2")
            self.assertEqual(self.ask(), (False, none))

        def test_a_peer_that_gives_no_answer_asks_says_which_and_is_asked_again_later(self):
            self.peer()
            for road, why in (("down", "the host it was typed on could not be asked"), ("slow", "the host it was typed on did not answer in time")):
                with patch.object(ib, "PEER_WAIT", 8 if road == "slow" else 15):
                    self.assertEqual(self.ask(road, calls=1), (False, why))
                self.assertEqual(self.ask(calls=0), (False, why), "a pass waits for a silent host once")
                until, kept = ib._QUIET["deskbox"]
                self.assertLessEqual(until - time.monotonic(), ib.PEER_QUIET)
                ib._QUIET["deskbox"] = (time.monotonic(), kept)
                self.assertTrue(self.ask(calls=1)[0])

        def test_only_a_host_of_the_fleet_is_asked_and_only_about_a_drop(self):
            here = "editor capture has no attended proof on this host"
            self.peer()
            for host in ("farbox", "deskbox-fleet", "localhost"):
                self.assertEqual(self.ask(host=host, calls=0), (False, "this host has no road to the host it was typed on"), host)
            for host in (None, "", 7, ["deskbox"], "-oProxyCommand=x", "deskbox; id", "user@deskbox", "DeskBox", "deskbox\n", "x" * 64, "buildbox"):
                self.assertEqual(self.ask(host=host, calls=0), (False, here), host)
            for odd in (dict(drop_file="Sell the boat canary.txt"), dict(drop_file=DROP + "\n"), dict(drop_file=None), dict(file_sha256="A" * 64),
                        dict(host_path_sha256=None)):   # the last: a note filed before its drop named a host
                self.assertEqual(self.ask(calls=0, **odd), (False, here), odd)
            self.assertFalse(self.ask(mode="spoken", calls=0)[0])
            self.assertEqual(self.ask(clean=False, why="its own reason", calls=0), (False, "its own reason"))

        def test_only_a_peers_whole_answer_about_this_drop_counts(self):
            self.peer()
            ask = idea_capture.proof_ask(DROP, "a" * 64, "e" * 64)
            good = dict(ask, host="deskbox", source="editor", road=idea_capture.EDITOR_ROAD, held=[], state="queued")
            self.assertEqual(idea_capture.peer_record(ask, "deskbox", good)[1], "")
            shape, other = "the host it was typed on gave an answer that is no proof", "the host it was typed on answered about another note"
            wrong = [(dict(good, **x), shape) for x in (
                {"version": 2}, {"version": True}, {"version": 1.0}, {"why": "x"}, {"host": None}, {"host": 7}, {"source": "board"},
                {"road": "editor"}, {"held": None}, {"held": "send"}, {"held": [1]}, {"held": {}}, {"state": "refused"}, {"state": ["queued"]})]
            wrong += [({k: v for k, v in good.items() if k != gone}, shape) for gone in good] + [(x, shape) for x in ([good], None, 7, "yes", {})]
            wrong += [(dict(good, **x), other) for x in ({"drop_file": DROP.replace("0a", "0b")}, {"file_sha256": "b" * 64}, {"drop_path_sha256": None})]
            for got, why in wrong:
                self.assertEqual(idea_capture.peer_record(ask, "deskbox", got), ({}, why), got)
            import asklib
            for out in ("", "\n", "{", json.dumps(good) + "\nbye", "[" * 100000):
                with patch.object(asklib, "peer_ssh", return_value=(out, None)):
                    self.assertEqual(self.ask(), (False, shape), out[:50])
            with patch.object(asklib, "peer_ssh", return_value=("banner\n" + json.dumps(good) + "\n", None)):
                self.assertTrue(self.ask()[0])
            for bad in (None, [], {}, dict(ask, version=True), dict(ask, drop_file="../actions.jsonl"), dict(ask, more=1), dict(ask, file_sha256=7)):
                self.assertEqual(idea_capture.peer_proof(bad), dict.fromkeys(good, None) | {"version": 1}, bad)

        def test_a_record_here_that_does_not_fit_is_never_asked_about_elsewhere(self):
            with patch.object(ib, "typed_elsewhere", side_effect=AssertionError("asked")) as asked:
                self.assertFalse(self.typed(dict(road="editor", source="editor", drop_path_sha256="b" * 64), host="deskbox")["eligible"])
                # an attended act of another path here: a record all the same, so nobody else is asked
                self.assertFalse(self.typed(dict(source="editor", road=idea_capture.EDITOR_ROAD, held=[], state="queued",
                                                 drop_path_sha256="c" * 64), host="deskbox")["eligible"])
            self.assertFalse(asked.called)

        def test_a_settled_row_is_not_judged_again(self):
            i, act = self.fixture("typed", "editor")
            i["est"] = fixtures.b.estimate(i, fixtures.b.PRIORS, .02, {})
            for row, asks in ((None, 1), (dict(state="waiting"), 1), (dict(state="refused"), 1), (dict(state="held"), 0),
                              (dict(state="started"), 0), (dict(state="ended"), 0), (dict(state="go", grant={}), 0),
                              (dict(state="waiting", grant={}), 0)):
                with patch.object(ib, "eligibility", return_value=dict(eligible=False, why="asked")) as judged:
                    ideas.start_state(i, self.c, row)
                self.assertEqual((judged.call_count, i["word_why"]), (asks, "asked" if asks else "waiting for Go"), row)

        def test_the_build_gives_each_idea_its_own_row(self):
            i, act = self.fixture("typed", "editor")
            i["identity"] = "note:own"
            state = {"ideas": {"note:own": dict(state="held"), "note:other": dict(state="waiting")}}
            with patch("backlog_sources.Sources") as sources, patch.object(fixtures.b, "fold", return_value=[i]), \
                    patch.object(ideas, "listed", return_value=True), patch.object(ideas, "start_state", side_effect=KeyboardInterrupt) as judged:
                sources.return_value.states, sources.return_value.ci.return_value = {}, {}
                with self.assertRaises(KeyboardInterrupt):
                    fixtures.b.build(course_state=state)
            self.assertEqual(judged.call_args[0][2], dict(state="held"))

        def test_verified_spoken_fixture_and_research(self):
            i, act = self.fixture()
            got = self.judge(i, act)
            self.assertTrue(got["eligible"], got)
            self.assertTrue(got["spoken_wait"])
            i, act = self.fixture("spoken", "board")
            self.assertTrue(self.judge(i, act)["spoken_wait"])
            self.assertFalse(self.judge(i, act)["eligible"])
            i, act = self.fixture(kind="question", size=None)
            self.assertTrue(self.judge(i, act)["eligible"])

        def test_each_predicate_fails_alone(self):
            for field, value in (("road", "room"), ("road", "unattended"), ("road", "cli"),
                                 ("strength", "trailing"), ("when", "unparsed")):
                i, act = self.fixture()
                i["start"][field] = act["start"][field] = value
                self.assertFalse(self.judge(i, act)["eligible"])
            for fields in (dict(held=["send"]), dict(size="l"), dict(size=None), dict(kind="design", size=None), dict(home=None)):
                i, act = self.fixture(**fields)
                self.assertFalse(self.judge(i, act)["eligible"])
            for text in ("word " * 6000, "Add export. Cast off now.", "Add export.\n## Your notes\nMore work."):
                i, act = self.idea(text, start=dict(when="now", strength="clause", mode="spoken", road="memo"))
                act["capture"] = dict(verified=True)
                self.assertFalse(self.judge(i, act)["eligible"])
            i, act = self.fixture()
            for changed in (dict(text="edited"), dict(capture={}), dict(start={}), dict(rel="another/note.md")):
                self.assertFalse(self.judge(i, dict(act, **changed))["eligible"])
            i["lines"] = 1000
            self.assertFalse(self.judge(i, act)["eligible"])

        def test_parent_proof_is_judged_but_never_becomes_owner_evidence(self):
            i, act = self.fixture("typed", "board")
            act["capture"] = dict(drop_file="drop.txt", file_sha256="a" * 64, drop_path_sha256="b" * 64)
            for proof in (None, dict(token_verified=True, source="board", drop_path_sha256="b" * 64),
                          dict(token_verified=False, source="room", drop_path_sha256="b" * 64)):
                with patch.object(idea_capture, "find_proof", return_value=proof) as read:
                    got = self.judge(i, act)
                self.assertFalse(got["eligible"])
                self.assertEqual(read.call_args.kwargs, dict(drop_file="drop.txt", file_sha256="a" * 64))

        def test_an_editor_idea_with_no_proof_here_says_so_on_its_card(self):
            i, act = self.fixture("typed", "editor")
            i["est"] = fixtures.b.estimate(i, fixtures.b.PRIORS, .02, {})
            act["capture"] = dict(clean=True, drop_file="drop.txt", file_sha256="a" * 64, drop_path_sha256="b" * 64)
            with patch.object(fixtures.b, "peer_read", return_value=[act]), \
                    patch.object(idea_capture, "find_proof", return_value=None):
                ideas.start_state(i, self.c)
            self.assertIn("no attended proof", "\n".join(ideas.lines(i)))

        def test_shortcut_reason_reaches_card_without_source_words(self):
            i, act = self.fixture()
            i["est"] = fixtures.b.estimate(i, fixtures.b.PRIORS, .02, {})
            act["capture"] = dict(verified=False, why="memo has no independent library entry; Shortcut audio only asks")
            with patch.object(fixtures.b, "peer_read", return_value=[act]):
                ideas.start_state(i, self.c)
            self.assertIn("Shortcut", "\n".join(ideas.lines(i)))
            self.assertNotIn("canary", "\n".join(ideas.lines(i)))

        def test_only_a_plain_idea_costs_a_keyed_read_and_a_question_has_no_build_price(self):
            cap = self.c.CONFIG / "helm/backlog-auto-start-cap"
            cap.parent.mkdir(parents=True, exist_ok=True)
            cap.write_text("1")
            for fields, reads in ((dict(held=["send"]), 0), (dict(home=None), 0), (dict(size="l"), 0), (dict(kind="question", size=None), 1)):
                i, act = self.fixture(**fields)
                i["est"] = fixtures.b.estimate(i, fixtures.b.PRIORS, .02, {})
                with patch.object(fixtures.b, "peer_read", return_value=[act]) as read:
                    ideas.start_state(i, self.c)
                self.assertEqual(read.call_count, reads, fields)
            self.assertIn("waiting for starter", i["word_why"])
            cap.write_text("0")
            with patch.object(fixtures.b, "peer_read", return_value=[act]):
                ideas.start_state(i, self.c)
            self.assertIn("cap $0", i["word_why"])

        def test_a_cap_that_holds_an_idea_says_so_and_costs_no_keyed_read(self):
            cap = self.c.CONFIG / "helm/backlog-auto-start-cap"
            cap.parent.mkdir(parents=True, exist_ok=True)
            for mode, road in (("spoken", "memo"), ("typed", "editor")):
                for value, says in (("1", "over auto-start cap"), ("0", "cap $0"), ("junk", "cap or hold unread")):
                    cap.write_text(value)
                    i, act = self.fixture(mode, road)
                    act["capture"] = dict(verified=False, why="its own capture reason")
                    i["est"] = fixtures.b.estimate(i, fixtures.b.PRIORS, .02, {})
                    with patch.object(fixtures.b, "peer_read", return_value=[act]) as read:
                        ideas.start_state(i, self.c)
                    self.assertIn(says, i["word_why"])
                    self.assertEqual(read.call_count, 0, (road, value))

    return CaptureEligibility
