"""Idea boundary regressions, registered by test_backlog's fixture-owning runner."""
import copy
import json
import subprocess
import unittest
from unittest.mock import patch


def cases(fixtures):
    b, s = fixtures.b, fixtures.s
    import backlog_answers as answers
    import backlog_course as c
    import backlog_rows as rows
    import backlog_ideas as ideas
    from backlog_row_cases import SIZED

    class Ideas(unittest.TestCase):
        setUpClass = classmethod(fixtures.Backlog.setUpClass.__func__)
        tearDownClass = classmethod(fixtures.Backlog.tearDownClass.__func__)
        reader = fixtures.Backlog.reader

        def setUp(self):
            fixtures.Backlog.setUp(self)
            common = patch.object(b.helmlib, "_common", return_value=self.c)  # the binding key is made in the fixture
            common.start()
            self.addCleanup(common.stop)

        def state(self):
            return dict(version=1, numbers={}, words={}, asked={}, cards=[], next_id=1)

        def row(self, home="demo", start=None):
            proposer, _ = ideas.libraries(self.core)
            p = proposer.check_proposal(dict(kind="code", home=home, size="s", held=[]), "", self.reg["repos"])
            return dict(kind="note", id="note-abcdef123456", proposal=p, start=start,
                        title="canary-secret-slug", path="canary-secret-path", text="canary-secret-body")

        def stand(self, i, state, at, **event):
            """One event on the idea's row, made first where it has none; the row."""
            if not answers.row_of(state, i["key"])[1]:
                c.constrain([i], state, at)
            if event:
                rows.transition(state, i["identity"], dict(dict(at=at, id="e%s" % at), **event))
            return answers.row_of(state, i["key"])[1]

        def go(self, i, state, at, choice="go"):
            return self.stand(i, state, at, event="choose", choice=choice, by="course", offer=self.stand(i, state, at)["offer"])

        def read(self, notes):
            r = self.reader()
            notes = notes and [dict(dict(rel="pool/%s.md" % n["id"]), **n) for n in notes]
            with patch.object(s, "peer_read", return_value=notes):
                r.ideas()
            return r

        def test_boundary_size_and_generated_fields(self):
            row = dict(self.row(), proposal_binding="f" * 64)
            r = self.read([row, dict(kind="promise", id="promise-abcdef123456")])
            self.assertEqual(len(r.items), 1)
            i = r.items[0]
            self.assertNotIn("proposal_binding", i, "the source cannot supply a canonical binding")
            i["est"] = b.estimate(i, b.PRIORS, .02, {})
            ideas.start_state(i, self.c)
            self.assertEqual(i["est"]["lines_from"], "Size s")
            out = b.public(dict(b.empty("ok"), items=r.items), self.fence)
            self.assertEqual(out["items"][0]["proposal"]["home"], "demo")
            self.assertEqual(out["items"][0]["proposal_binding"], ideas.signature(i))
            self.assertNotIn("canary-secret", json.dumps(out))
            self.assertEqual(b.refence(out, self.fence)["items"], [])

        def test_guarded_home_and_malformed_proposals(self):
            row = self.row("sealed-repo")
            r = self.read([row])
            i = r.items[0]
            self.assertTrue(i["guarded_home"])
            self.assertIsNone(i["proposal"]["home"])
            self.assertNotIn("sealed-repo", json.dumps(i))
            for changes in (dict(size="unknown"), dict(arm="unknown"), dict(money="unknown"),
                            dict(home="invented"), dict(ways=[dict(id="build", label="canary-secret")])):
                bad = copy.deepcopy(self.row())
                bad["proposal"].update(changes)
                self.assertEqual(self.read([bad]).items, [], changes)
            self.assertIn("unread", self.read(None).states["ideas"])
            self.assertFalse(self.read(None).ideas_whole)

        def test_urgent_addition_keeps_offered_course_and_board_cards(self):
            rows = [dict(self.row(), id="note-%012x" % n) for n in range(10)]
            ordinary = self.read(rows).items
            limits = {k: str(v) for k, v in b.LIMITS.items()}
            limits["decisions-week"] = "10"
            state = dict(version=1, numbers={}, words={}, asked={}, cards=[], next_id=1)
            doc = dict(b.empty("ok"), items=ordinary, limits=limits, budgets={"attention": {}})
            for i in ordinary:
                i["est"] = b.estimate(i, b.PRIORS, .02, {})
            c.constrain(ordinary, state, 1000)
            b.rank(doc["items"], limits)
            c.apply(doc, state, 1000)
            c.choose(b.public(doc, self.fence), state, 1000)
            offered = {i["key"] for i in ordinary}
            stamp = dict(when="now", strength="clause", mode="typed", road="board")
            urgent = self.read([dict(self.row(start=stamp), id="note-abcdefabcdef")]).items[0]
            urgent["size"] = urgent["proposal"]["size"] = "xs"
            urgent["est"] = b.estimate(urgent, b.PRIORS, .02, {})
            doc["items"].append(urgent)
            c.constrain(doc["items"], state, 1001)
            b.rank(doc["items"], limits)
            c.apply(doc, state, 1001)
            projected = b.public(doc, self.fence)
            selected = c.choose(projected, state, 1001)
            expected = offered | {urgent["key"]}
            self.assertEqual({i["key"] for i, _ in selected}, expected)
            # Feed the real rank/apply output to the actual board renderer, not a
            # stand-in for its shown filter.
            script = """const fs = require('fs'), vm = require('vm');
const d = JSON.parse(fs.readFileSync(0, 'utf8')); global.window = {};
vm.runInThisContext(fs.readFileSync(process.argv[1], 'utf8'));
const html = window.BACKLOG_VIEW({D: () => d, esc: s => String(s == null ? '' : s)}).html();
console.log(JSON.stringify(d.items.filter(i => html.includes('data-bl-key="' + i.key + '"')).map(i => i.key)));
"""
            rendered = subprocess.run(["node", "-e", script, str(fixtures.BIN / "backlog.js")],
                                      input=json.dumps(projected), capture_output=True, text=True, timeout=10, check=True)
            self.assertEqual(set(json.loads(rendered.stdout)), expected)

        def test_public_opaque_key_survives_scope_words_but_invalid_keys_do_not(self):
            i = self.read([self.row()]).items[0]
            i.update(group="word", est=b.estimate(i, b.PRIORS, .02, {}))
            doc = dict(b.empty("ok"), items=[i], limits=b.LIMITS)
            for scope in ("note", "abcdef123456"):
                self.reg["scopes"] = {scope: dict(repos=["sealed-repo"], confidential=True)}
                fence = b.Fence(self.c)
                projected = b.public(doc, fence)
                self.assertEqual(projected["items"][0]["key"], i["key"])
                self.assertEqual(b.public(projected, fence)["items"][0]["key"], i["key"])
                state = self.state()
                c.constrain([i], state, 999)
                self.assertEqual([x["key"] for x, _ in c.choose(projected, state, 1000, only=i["key"])], [i["key"]])
            self.reg["scopes"] = {"note": dict(repos=["sealed-repo"], confidential=True)}
            fence = b.Fence(self.c)
            for key in ("note-private", "note-abcdef123456-private", "note-ABCDEF123456", "note-abcdef123456\nprivate"):
                bad = copy.deepcopy(i)
                bad["key"] = key
                out = b.public(dict(doc, items=[bad]), fence)["items"][0]
                self.assertNotEqual(out["key"], key)

        def test_public_keeps_a_ventures_words_old_and_new_past_a_scope_word(self):
            proposer, _ = ideas.libraries(self.core)
            self.reg["scopes"] = {"names": dict(repos=["sealed-repo"], confidential=True)}
            fence = b.Fence(self.c)
            for does, whole in ((proposer.WAYS["venture"][1], True), (proposer.WAS["venture"], True),
                                ("Somebody's own names", False)):
                p = proposer.check_proposal(dict(kind="venture", home=None, size=None, held=[]), "", self.reg["repos"])
                way = next(w for w in p["ways"] if w["id"] == "venture")
                way["does"] = does
                scrubbed = fence.scrub(copy.deepcopy(p))
                self.assertNotIn("names", json.dumps([w["does"] for w in scrubbed["ways"]]), "the scope word is scrubbed first")
                ideas.public_proposal(p, scrubbed, proposer)
                out = next(w for w in scrubbed["ways"] if w["id"] == "venture")["does"]
                self.assertEqual(out == does, whole, out)

        def test_waiting_over_limit_and_untrusted_road(self):
            stamp = dict(when="reset", strength="clause", mode="typed", road="board")
            i = self.read([self.row(start=stamp)]).items[0]
            i["est"] = b.estimate(i, b.PRIORS, .02, {})
            ideas.start_state(i, self.c)
            self.assertEqual(i["start_state"]["when"], "reset")
            self.assertIn("verification", i["word_why"])
            cap = self.c.CONFIG / "helm/backlog-auto-start-cap"
            cap.parent.mkdir(parents=True)
            cap.write_text("1")
            ideas.start_state(i, self.c)
            self.assertIn("hold $", i["word_why"])
            self.assertIn("cap $1", i["word_why"])
            for road in ("room", "inbox", "cli", "unattended"):
                i["start"]["road"] = road
                ideas.start_state(i, self.c)
                self.assertIn("not an own capture", i["word_why"])

        def test_cap_timeout_and_course_privacy(self):
            ordinary = self.read([self.row()]).items[0]
            urgent = copy.deepcopy(ordinary)
            urgent.update(key="note-123456abcdef", identity=ideas.identity("pool/two.md"), start=dict(when="unparsed", road="memo", mode="spoken", strength="clause"))
            for i in (ordinary, urgent):
                i.update(group="word", est=b.estimate(i, b.PRIORS, .02, {}))
                ideas.start_state(i, self.c)
            doc = dict(b.empty("ok"), items=[ordinary, urgent], limits={**b.LIMITS, "decisions-week": 0})
            b.mark_shown([ordinary, urgent], doc["limits"])
            self.assertFalse(ordinary["shown"])
            self.assertTrue(urgent["shown"], "a stamped question has a visible card even over the ask cap")
            urgent.update(group="blocked", blocked=True, barred=True, blocked_why="starter's test refused")
            state = self.state()
            c.constrain([ordinary, urgent], state, 999)
            selected = c.choose(doc, state, 1000)
            self.assertEqual([i["key"] for i, _ in selected], [urgent["key"]])
            text = c.render(doc, state, selected, keel=self.keel)
            self.assertNotIn("canary-secret", text)
            self.assertIn("way:design", text)
            self.assertIn("starter's test refused", text)
            self.assertIn("time did not parse", urgent["word_why"])
            self.stand(urgent, state, 1000, event="stop", kind="kill")
            self.assertEqual(c.choose(doc, state, 1001), [], "a failed test must not reopen a kill")

        def test_an_edited_body_changes_the_key_and_keeps_the_identity_no_surface_shows(self):
            proposer, _ = ideas.libraries(self.core)
            def note(words, rel="pool/canary-secret-slug.md"):
                i = self.read([dict(self.row(), rel=rel, id=proposer.act_id("note", rel, words))]).items[0]
                i["est"] = b.estimate(i, b.PRIORS, .02, {})
                return i
            one, edited, other = note("first words"), note("other words"), note("first words", "pool/second.md")
            self.assertNotEqual(one["key"], edited["key"])
            self.assertEqual(one["identity"], edited["identity"])
            self.assertNotEqual(one["identity"], other["identity"])
            bare = self.read([dict(self.row(), rel=None)]).items
            self.assertIsNone(bare[0]["identity"], "a sparks with no rel gives none")
            state = self.state()
            self.assertEqual(c.constrain(bare, state, 1000), "1 ideas name no location; not offered")
            self.assertEqual((bare, state["ideas"]), ([], {}))
            text = json.dumps(b.public(dict(b.empty("ok"), items=[one]), b.Fence(self.c)))
            for private in (one["identity"], "canary-secret", "identity"):
                self.assertNotIn(private, text)

        def test_changed_proposal_retires_lease_and_approval(self):
            i = self.read([self.row()]).items[0]
            i.update(group="word", est=b.estimate(i, b.PRIORS, .02, {}))
            doc = dict(b.empty("ok"), items=[i], limits=b.LIMITS, budgets={"attention": {}})
            state = self.state()
            c.constrain([i], state, 999)
            c.choose(doc, state, 1000)
            row = copy.deepcopy(state["numbers"][i["key"]])
            self.go(i, state, 1000)
            self.assertEqual(c.apply(doc, state, 1001)["items"][0]["approval"], "go")
            i["proposal"]["size"] = "xs"
            c.constrain([i], state, 1002)
            c.choose(doc, state, 1002)
            self.assertNotEqual(row["id"], state["numbers"][i["key"]]["id"])
            self.assertIsNone(c.apply(doc, state, 1002)["items"][0]["approval"])

        def test_replacement_gets_seven_days_after_obsolete_go_or_way(self):
            for word in ("go", "way:design"):
                with self.subTest(word=word):
                    i = self.read([self.row()]).items[0]
                    i.update(group="word", est=b.estimate(i, b.PRIORS, .02, {}))
                    doc = dict(b.empty("ok"), items=[i], limits=b.LIMITS)
                    state = self.state()
                    c.constrain([i], state, 1000)
                    c.choose(doc, state, 1000)
                    old = copy.deepcopy(state["numbers"][i["key"]])
                    self.stand(i, state, 1000, event="published", offer=old["id"])
                    self.go(i, state, 1001, word)
                    i["proposal"]["size"] = "xs"
                    replaced = 1000 + 6 * c.DAY
                    c.constrain([i], state, replaced)
                    self.assertNotIn("grant", self.stand(i, state, replaced))
                    c.choose(doc, state, replaced)
                    self.assertEqual(state["asked"][i["key"]], replaced)
                    self.assertNotEqual(old["id"], state["numbers"][i["key"]]["id"])
                    self.stand(i, state, replaced, event="published", offer=state["numbers"][i["key"]]["id"])
                    c.constrain([i], state, replaced + 6 * c.DAY)
                    self.assertFalse(i["blocked"])
                    c.constrain([i], state, replaced + 7 * c.DAY)
                    self.assertEqual(self.stand(i, state, 0)["stop"]["kind"], "unanswered")

        def test_replacement_keeps_hold_and_kill(self):
            for word in ("hold", "kill"):
                i = self.read([self.row()]).items[0]
                i.update(group="word")
                state = dict(self.state(), asked={i["key"]: 1000})
                c.constrain([i], state, 1000)
                c.lease(i, "go", state, 1000)
                self.stand(i, state, 1001, event="stop", kind=word)
                i["proposal"]["size"] = "xs"
                c.constrain([i], state, 1002)
                self.assertEqual((self.stand(i, state, 0)["stop"]["kind"], self.stand(i, state, 0)["stop"]["at"]), (word, 1001))
                self.assertEqual(state["asked"][i["key"]], 1000)
                self.assertTrue(i["blocked"])

        def test_template_vocabulary_survives_scope_scrubbing_without_leaking_text(self):
            self.reg["scopes"]["design"] = dict(repos=["sealed-repo"], confidential=True)
            self.fence = b.Fence(self.c)
            i = self.read([self.row()]).items[0]
            i.update(group="word", title="design owner words", est=b.estimate(i, b.PRIORS, .02, {}))
            doc = dict(b.empty("ok"), items=[i], limits=b.LIMITS)
            projected = b.public(doc, self.fence)
            self.assertEqual(projected["items"][0]["proposal"], i["proposal"])
            self.assertEqual(projected["items"][0]["title"], "<scope> owner words")
            state = self.state()
            c.constrain([i], state, 999)
            selected = c.choose(projected, state, 1000)
            row = state["numbers"][i["key"]]
            with patch.object(b.helmlib, "_common", return_value=self.c):
                c.save(state)
                self.assertEqual(c.load()["numbers"][i["key"]]["options"], ["go", "way:design", "hold", "kill"])
            text = c.render(projected, state, selected, keel=self.keel) + "\n## Open feedback\n\ndesign private words\n"
            text = c.scrub_page(text, self.fence, self.keel, projected, state)
            item = self.keel.parse(text)[1][0]
            self.assertEqual(answers.read("B", item["options"], row["options"]), "way:design")
            self.assertNotIn("design private words", text)
            self.go(i, state, 1001)
            c.constrain([i], state, 1002)
            self.assertEqual(self.stand(i, state, 0)["grant"]["choice"], "go")
            guarded = self.read([self.row("sealed-repo")]).items[0]
            guarded["est"] = i["est"]
            self.assertIsNone(b.public(dict(doc, items=[guarded]), self.fence)["items"][0]["proposal"]["home"])

        def test_a_dropped_start_word_or_refused_row_is_said(self):
            stamp = dict(when="now", strength="clause", mode="typed", road="board")
            plain = dict(self.row(), proposal=None)
            self.assertEqual(self.read([plain, self.row()]).states["ideas"], "ok", "an ordinary note is no unread idea")
            bad = self.row()
            bad["proposal"]["size"] = "unknown"
            for row in (bad, dict(plain, start=stamp)):
                r = self.read([row, self.row()])
                self.assertEqual((len(r.items), r.states["ideas"]), (1, "1 ideas unread or without a proposal"))
                self.assertTrue(r.ideas_whole, "a note without a proposal keeps no other idea off the page")
                self.assertEqual(self.read([dict(row, day="2020-01-01")]).states["ideas"], "ok", "an old one is past telling")

        def test_scoped_read_leaves_out_other_scopes_ideas_and_guards_confidential_ones(self):
            self.reg["repos"]["other"] = {}
            self.reg["scopes"] = {"team": {"repos": ["demo"]}, "sealed-scope": {"repos": ["sealed-repo"], "confidential": True}}
            self.fence = b.Fence(self.c, "team")
            rows = [dict(self.row(home), id="note-%012x" % n) for n, home in enumerate(("demo", "other", "sealed-repo"))]
            items = self.read(rows).items
            self.assertEqual([(i["key"][-1], i["project"], i["guarded_home"]) for i in items],
                             [("0", "demo", False), ("2", "ideas", True)])

        def test_binding_confirms_no_guessed_home_and_survives_a_new_process(self):
            self.reg["repos"]["design"] = {}
            self.reg["scopes"]["design"] = dict(repos=["sealed-repo"], confidential=True)
            i = self.read([self.row("design")]).items[0]
            i["est"] = b.estimate(i, b.PRIORS, .02, {})
            out = b.public(dict(b.empty("ok"), items=[i]), b.Fence(self.c))["items"][0]
            self.assertEqual(out["proposal"]["home"], "<scope>")
            import hashlib
            for home in ("design", "demo", None):
                guess = json.dumps([dict(i["proposal"], home=home), False], sort_keys=True).encode()
                self.assertNotEqual(out["proposal_binding"], hashlib.sha256(guess).hexdigest())
            self.assertEqual(ideas.signature(i), ideas.signature(out))
            p = self.c.CONFIG / "state/helm/backlog-binding-key"
            self.assertEqual(p.stat().st_mode & 0o777, 0o600)
            self.assertEqual([x.name for x in p.parent.iterdir()], [p.name], "no part file is left")
            p.write_text("torn")
            with self.assertRaises(b.ScopeRefused):
                ideas.signature(i)

        def test_homeless_idea_takes_no_project_share(self):
            def steps():
                out = []
                for name in "abc":
                    i = b.item(name, "step", name + ":d.md#S1", "step", class_sails=True)
                    i["est"] = dict(b.estimate(i, b.PRIORS, .02, {}), cost_list=60)
                    out.append(i)
                return out
            idea = self.read([self.row(None)]).items[0]
            idea["est"] = b.estimate(idea, b.PRIORS, .02, {})
            self.assertEqual(idea["project"], "ideas")
            for share in ("equal", "a=0.7,b=0.3"):
                limits = dict({k: str(v) for k, v in b.LIMITS.items()}, **{"project-share": share})
                alone, beside = steps(), steps()
                want = b.rank(alone, limits)
                got = b.rank(beside + [idea], limits)
                self.assertEqual([p for p in got if p["name"] != "ideas"], want)
                self.assertEqual([(p["share_list"], p["items"]) for p in got if p["name"] == "ideas"], [(0.0, 1)])
                self.assertEqual([i["group"] for i in beside], [i["group"] for i in alone])

        def test_old_idea_stays_while_the_course_holds_it(self):
            import datetime
            day = lambda n: (datetime.date.today() - datetime.timedelta(days=n)).isoformat()
            now = datetime.datetime.now().timestamp()
            i, state = self.read([dict(self.row(), day=day(20))]).items[0], self.state()
            self.assertFalse(ideas.listed(i, state, now), "an old idea nobody was asked about leaves")
            self.assertTrue(ideas.listed(dict(i, day=day(3)), state, now))
            self.assertTrue(ideas.listed(dict(i, start={"when": "now"}), state, now))
            for field, value in (("asked", now), ("words", dict(word="hold", at=now)), ("numbers", dict(seen=now))):
                self.assertTrue(ideas.listed(i, dict(state, **{field: {i["key"]: value}}), now), field)
            self.stand(i, state, now)
            self.assertFalse(ideas.listed(i, state, now), "a row whose question nobody saw keeps nothing")
            c.constrain([dict(i, key="note-123456abcdef")], state, now)
            self.assertFalse(ideas.listed(dict(i, key="note-123456abcdef"), state, now), "nor does one edited since")
            c.constrain([i], state, now)
            self.stand(i, state, now, event="stop", kind="hold")
            self.assertTrue(ideas.listed(i, state, now), "a held row stays")
            state = self.state()
            self.stand(i, state, now, event="stop", kind="kill")
            c.constrain([i], state, now + rows.KILL)
            self.assertEqual(self.stand(i, state, now)["state"], "waiting")
            self.assertTrue(ideas.listed(i, state, now + rows.KILL), "an ended kill waits for room to be asked")
            r = self.reader()
            with patch.object(s, "peer_read", return_value=[]) as read:
                r.ideas()
            read.assert_called_once_with("sparks", ["acts", "--days", str(ideas.READ_DAYS)])

        def test_a_partial_look_lists_ideas_before_the_rows_exist(self):
            i = self.read([self.row()]).items[0]
            def collect(r):
                r.selected, r.ideas_whole = ["demo"], True
                return [copy.deepcopy(i)]
            with patch.object(s.Sources, "collect", collect), patch.object(c, "load", side_effect=self.state):
                for repos, scope in ((None, None), ([self.repo], None)):
                    self.assertEqual([x["key"] for x in b.build(repos, scope)["items"]], [i["key"]])
                state = self.state()
                self.assertEqual(b.build([self.repo], course_state=state)["items"], [], "a pass offers none")
                self.assertEqual((state["version"], "ideas" in state), (1, False))

        def asks(self, count, start=None):
            out = [self.read([dict(self.row(start=start), id="note-%012x" % n)]).items[0] for n in range(count)]
            for i in out:
                i.update(group="word", est=b.estimate(i, b.PRIORS, .02, {}))
            return out

        def words(self, count):
            return [dict(b.item("demo", "step", "demo:docs/x.md#S%d" % n, "step"), group="word", est={})
                    for n in range(1, count + 1)]

        def test_stamped_ideas_leave_the_weekly_allowance_whole(self):
            limits = {k: str(v) for k, v in b.LIMITS.items()}
            limit = int(limits["decisions-week"])
            stamped = self.asks(limit, dict(when="now", strength="clause", mode="typed", road="board"))
            words, state = self.words(3), self.state()
            doc = dict(b.empty("ok"), items=stamped + words, limits=limits, budgets={"attention": {}})
            c.constrain(stamped, state, 999)
            for at in (1000, 1000 + c.DAY):
                selected = c.choose(doc, state, at)
                self.assertEqual(sum(i["kind"] == "step" for i, _ in selected), 3)
                self.assertEqual({state["asked"][i["key"]] for i in stamped}, {1000}, "the answer window never restarts")
            self.assertEqual(c.weekly_asks(state, 1001), 3)
            for i in stamped:
                self.stand(i, state, 1000, event="published", offer=state["numbers"][i["key"]]["id"])
            c.constrain(stamped, state, 1000 + 7 * c.DAY)
            self.assertEqual({r["state"] for r in state["ideas"].values()}, {"held"})
            self.assertEqual({i["blocked_why"] for i in stamped}, {"held: unanswered for seven days"})

        def test_an_expired_kill_asked_again_becomes_a_hold(self):
            killed, state = self.asks(1), self.state()
            key, step = killed[0]["key"], self.words(1)
            self.stand(killed[0], state, 1000, event="stop", kind="kill")
            state["asked"][key] = 1000 - c.DAY
            limits = dict({k: str(v) for k, v in b.LIMITS.items()}, **{"decisions-week": "1"})
            def day(n):
                at = 1000 + n * c.DAY
                items = copy.deepcopy(killed) + step
                c.constrain(items, state, at)
                items[0]["group"] = "blocked" if items[0]["blocked"] else "word"
                doc = dict(b.empty("ok"), items=items, limits=limits)
                out = {i["key"]: action for i, action in c.choose(doc, state, at)}
                if out.get(key) == "go":
                    self.stand(killed[0], state, at, event="published", offer=state["numbers"][key]["id"])
                return out
            self.assertNotIn(key, day(89))
            self.assertEqual(day(96).get(key), "go", "the cooldown ended: asked once, its old ask no timeout")
            self.assertEqual(self.stand(killed[0], state, 0)["state"], "waiting")
            self.assertEqual(day(102).get(key), "go")
            self.assertEqual(day(103), {key: "release", step[0]["key"]: "approve"})
            self.assertEqual(self.stand(killed[0], state, 0)["stop"]["kind"], "unanswered")
            self.assertEqual(state["asked"][key], 1000 + 96 * c.DAY, "no second question was spent on it")

        def test_a_replacement_after_an_expired_kill_gets_its_own_week(self):
            killed, state = self.asks(1), self.state()
            key = killed[0]["key"]
            self.stand(killed[0], state, 1000, event="stop", kind="kill")
            limits = {k: str(v) for k, v in b.LIMITS.items()}
            def day(n, size="s"):
                items = copy.deepcopy(killed)
                items[0]["proposal"]["size"] = size
                items[0].pop("proposal_binding", None)
                at = 1000 + n * c.DAY
                c.constrain(items, state, at)
                items[0]["group"] = "blocked" if items[0]["blocked"] else "word"
                asked = [a for _, a in c.choose(dict(b.empty("ok"), items=items, limits=limits), state, at)]
                if asked == ["go"]:
                    self.stand(killed[0], state, at, event="published", offer=state["numbers"][key]["id"])
                return asked
            self.assertEqual(day(95), ["go"])
            first = state["numbers"][key]["id"]
            self.assertEqual(day(101, "m"), ["go"])
            self.assertNotEqual(state["numbers"][key]["id"], first)
            self.assertEqual(day(103, "m"), ["go"], "the old question's clock never holds the new one")
            self.assertEqual(day(108, "m"), ["release"])

        def test_an_unreadable_binding_key_costs_ideas_alone(self):
            p = self.c.CONFIG / "state/helm/backlog-binding-key"
            p.parent.mkdir(parents=True)
            p.write_text("")
            step = self.words(1)[0]
            r = self.reader()
            r.items.append(step)
            with patch.object(s, "peer_read", return_value=[self.row()]):
                r.ideas()
            self.assertEqual((r.items, r.states["ideas"]), ([step], "unread: the proposal binding key does not read"))
            p.unlink()
            with patch("os.link", side_effect=PermissionError(1, "no hard links")):
                self.assertEqual(self.read([self.row()]).items, [])
            self.assertEqual(list(p.parent.iterdir()), [])
            self.assertEqual(len(self.read([self.row()]).items), 1)

        def test_an_answered_go_is_no_new_weekly_question(self):
            limits = {k: str(v) for k, v in b.LIMITS.items()}
            answered, state = self.asks(int(limits["decisions-week"])), self.state()
            doc = dict(b.empty("ok"), items=answered, limits=limits, budgets={"attention": {}})
            c.constrain(answered, state, 999)
            c.choose(doc, state, 1000)
            for i in answered:
                self.go(i, state, 1001)
            words, at = self.words(3), 1000 + 8 * c.DAY
            doc["items"] = answered + words
            c.constrain(doc["items"], state, at)
            c.apply(doc, state, at)
            self.assertTrue(all(i["shown"] for i in doc["items"]), "an answered idea takes no card slot")
            selected = c.choose(doc, state, at)
            self.assertEqual({i["key"] for i, _ in selected}, {i["key"] for i in doc["items"]})
            self.assertEqual({state["asked"][i["key"]] for i in answered}, {1000})

        def card(self, start=None, **row):
            """One idea as a pass built it, asked and on the page: (it, the state on disk, that pass's public doc)."""
            i = self.read([dict(self.row(start=start), rel="pool/one.md", **row)]).items[0]
            i.update(group="word", est=b.estimate(i, b.PRIORS, .02, {}))
            ideas.start_state(i, self.c)
            state = self.state()
            c.constrain([i], state, 1000)
            doc = dict(b.empty("ok"), items=[i], limits={k: str(v) for k, v in b.LIMITS.items()}, budgets={"attention": {}})
            c.choose(doc, state, 1000)
            self.stand(i, state, 1000, event="published", offer=state["numbers"][i["key"]]["id"])
            c.apply(doc, state, 1000)
            c.save(state)
            return i, state, b.public(copy.deepcopy(doc), self.fence)

        def test_a_running_card_never_waits_for_go_however_late_an_older_cache_is_written(self):
            import helm_render
            i, state, old = self.card()
            self.assertEqual((old["items"][0]["group"], old["items"][0]["start_state"]["asks"]), ("word", 1))
            stop = dict(event="stop", kind="hold")
            run = [dict(event="start", attempt="a", usd=12.5, **SIZED), dict(event="admitted", attempt="a", job="j")]
            ended = lambda how: [*run, dict(event="ended", attempt="a", outcome=how)]
            seen = [("go", "ready", "waits for the starter", []), ("starting", "at_sea", "being queued", run[:1]),
                    ("starting", "at_sea", "a stop is recorded, pending", run[:1] + [stop]), ("started", "at_sea", "queued or at work", run),
                    ("started", "at_sea", "the run is not undone", run + [stop]), ("ended", "blocked", "landed", ended("landed")),
                    ("ended", "blocked", "without landing", ended("died")), ("ended", "blocked", "cancelled", ended("cancelled")),
                    ("refused", "ready", "no room; go stands and is tried again", [dict(event="fail", why="no room", keep=True)]),
                    ("held", "blocked", "held on the Course doc", [stop]), ("held", "blocked", "90-day cooldown", [dict(stop, kind="kill")])]
            for name, group, why, events in seen:
                with self.subTest(state=name, why=why), patch.object(c.time, "time", return_value=2001):
                    now = copy.deepcopy(state)
                    self.go(i, now, 1001)
                    for n, event in enumerate(events):
                        self.stand(i, now, 1010 + n, **event)
                    c.save(now)
                    b.write_pass(old, self.fence, 2000)   # a pass built before the row moved ends after it
                    written = json.loads(b.pass_path(self.c).read_text())["doc"]
                    b.pass_path(self.c).write_text(json.dumps({"at": 2000, "sig": b.pass_sig(self.fence), "doc": old}))
                    child = helm_render._backlog_judged({"at": 2000, "sig": b.pass_sig(self.fence), "doc": copy.deepcopy(old)})
                    for road, doc in (("written", written), ("read", b.read_pass(self.fence, 2001)), ("child", child)):
                        card = doc["items"][0]
                        self.assertEqual((card["start_state"]["state"], card["group"], doc["counts"][group]), (name, group, 1), road)
                        self.assertIn(why, card["start_state"]["why"])
                        self.assertEqual((card["start_state"]["asks"], card["est"]["owner_asks"], card["est"]["decisions_before"]), (0, 0, 0))
                        self.assertNotIn("waiting for Go", json.dumps(doc) + "".join(ideas.lines(card)))
                    if name in ("starting", "started", "ended"):
                        self.assertEqual(card["start_state"]["amount"], "$12.5 charged")
                    page = dict(old, items=[dict(copy.deepcopy(i))])   # the Course page reads the same row
                    selected = c.choose(c.apply(page, now, 2000), now, 2000)
                    self.assertEqual(ideas.lines(page["items"][0])[2], ideas.lines(card)[2])
                    self.assertEqual([a for _, a in selected], {"ready": ["go"]}.get(group, ["release"] if "doc" in why else []))
            c.save(state)
            self.assertEqual(b.read_pass(self.fence, 2001)["items"], old["items"], "a row that stood still changes nothing")

        def test_a_card_whose_row_does_not_answer_is_unread_and_asks_nothing(self):
            i, state, old = self.card()
            moved = copy.deepcopy(state)
            rows.transition(moved, i["identity"], dict(event="propose", at=1002, revision=dict(moved["ideas"][i["identity"]]["revision"], binding="a" * 64)))
            edited = copy.deepcopy(state)
            rows.transition(edited, i["identity"], dict(event="propose", at=1002, revision=dict(edited["ideas"][i["identity"]]["revision"], key="note-ffffffffffff")))
            def read(why):
                card = b.shown(copy.deepcopy(old), self.fence)["items"][0]
                self.assertEqual((card["start_state"]["state"], card["group"], card["est"]["owner_asks"], card["blocked_why"]), ("unread", "blocked", 0, why))
                self.assertIn("  Start: unread; when: unread; %s." % why, ideas.lines(card))
            unmade = copy.deepcopy(state)
            unmade["ideas"].clear()   # captured since the last saved pass
            for changed in (moved, edited, unmade):
                c.save(changed)
                read(c.MOVED)
            for event in (None, dict(event="defer", due=1010 + 9 * c.DAY), dict(event="fail", why="no room", keep=True)):
                answered = copy.deepcopy(moved)   # a Go on the new proposal is none on this card's
                self.go(i, answered, 1003)
                if event:
                    self.stand(i, answered, 1010, **event)
                c.save(answered)
                read(c.MOVED)
            c.save(state)
            for verdict in ("skip", "closed", "refuse"):
                with patch.object(self.c, "weekly_host", return_value=(verdict, "not here", []), create=True):
                    read(c.AWAY)
            c.state_path().write_text("{")
            read("the Course state does not read here")

        def test_a_nine_day_wait_asks_nothing_and_seven_days_run_again_only_from_a_reoffer(self):
            i, state, _ = self.card()
            doc = dict(b.empty("ok"), items=[i], limits={**b.LIMITS, "decisions-week": 0}, budgets={"attention": {}})
            first, due = state["numbers"][i["key"]]["id"], 1002 + 9 * c.DAY
            self.go(i, state, 1001)
            self.stand(i, state, 1002, event="defer", due=due)
            for at in (1003, 1000 + 8 * c.DAY, due - 1):
                c.constrain([i], state, at)
                self.assertEqual([a for _, a in c.choose(c.apply(doc, state, at), state, at)], ["go"], "it stays on the page, over no allowance")
                self.assertEqual((i["start_state"]["state"], i["start_state"]["when"], i["start_state"]["asks"]), ("waiting", answers.clock(due), 0))
                self.assertIn("0 questions for you", ideas.lines(i)[3])
                self.assertIn("; hold $%g; go stands; it starts then." % i["est"]["hold_list_usd"], ideas.lines(i)[2])
            self.assertEqual((state["asked"], state["numbers"][i["key"]]["id"]), ({i["key"]: 1000}, first))
            self.stand(i, state, due, event="fail", why="its text failed")
            doc["limits"]["decisions-week"] = 1
            c.constrain([i], state, due + 1)
            c.choose(c.apply(doc, state, due + 1), state, due + 1)
            offer = state["numbers"][i["key"]]["id"]
            self.assertNotEqual(offer, first)
            self.assertEqual((i["start_state"]["state"], i["start_state"]["asks"], i["group"]), ("refused", 1, "word"))
            self.assertIn("its text failed; a fresh Go is needed", ideas.lines(i)[2])
            c.constrain([i], state, due + 8 * c.DAY)
            self.assertEqual(i["start_state"]["state"], "refused", "unpublished, its seven days have not begun")
            self.stand(i, state, due + 8 * c.DAY, event="published", offer=offer)
            c.constrain([i], state, due + 15 * c.DAY - 1)
            self.assertEqual(i["start_state"]["state"], "refused")
            c.constrain([i], state, due + 15 * c.DAY)
            self.assertEqual((i["start_state"]["state"], i["blocked_why"]), ("held", "held: unanswered for seven days"))

        def test_a_card_of_another_start_word_is_unread_and_an_unread_one_stays_so_until_a_build(self):
            i, state, old = self.card(start=dict(when="reset", strength="clause", mode="typed", road="board"))
            for start in (None, dict(when="now", strength="clause", mode="typed", road="board")):
                moved = copy.deepcopy(state)
                rows.transition(moved, i["identity"], dict(event="propose", at=1002, revision=dict(moved["ideas"][i["identity"]]["revision"], start=start)))
                for go in (False, True):
                    if go:
                        self.go(i, moved, 1003)
                    c.save(moved)
                    self.assertEqual(b.shown(old, self.fence)["items"][0]["start_state"]["state"], "unread")
            c.save(state)
            self.assertEqual(b.shown(old, self.fence)["items"], old["items"])
            for change in (dict(at_sea=True, group="at_sea"), dict(blocked=True, group="blocked", blocked_why="its CI lane is unread")):
                doc = copy.deepcopy(old)
                doc["items"][0].update(change)
                with patch.object(self.c, "weekly_host", return_value=("closed", "not told", []), create=True):
                    b.write_pass(doc, self.fence, 2000)
                card = b.read_pass(self.fence, 2001)["items"][0]   # the row reads again; what held the card is gone
                self.assertEqual((card["start_state"]["state"], card["group"], card["est"]["owner_asks"]), ("unread", "blocked", 0))

        def test_a_build_on_another_host_shows_no_row_of_its_own(self):
            i, state, _ = self.card()
            i.update(group="word", blocked=False)
            def collect(r):
                r.selected, r.ideas_whole = ["demo"], True
                return [copy.deepcopy(i)]
            keep = {}
            with patch.object(s.Sources, "collect", collect):
                for verdict, seen in (("skip", "unread"), ("run", "held")):   # asked in 1970, unanswered since
                    with patch.object(self.c, "weekly_host", return_value=(verdict, "", []), create=True):
                        doc = b.build(None, None, keep=keep)
                    for card in (doc["items"][0], keep["raw"]["items"][0]):
                        self.assertEqual((card["start_state"]["state"], card["start_state"]["asks"]), (seen, 0))
                    self.assertEqual(doc["items"][0]["blocked_why"], c.AWAY if seen == "unread" else "held: unanswered for seven days")

        def test_the_letter_is_named_only_where_the_page_offers_one_and_a_hold_only_for_the_build(self):
            i, state, _ = self.card()
            doc = dict(b.empty("ok"), items=[i], limits=b.LIMITS, budgets={"attention": {}})
            hint = "answer with its letter, for = recommended holds it"
            for selected, count in ([(i, "go")], 1), ([], 0):
                page = c.render(doc, copy.deepcopy(state), selected, keel=self.keel)
                self.assertEqual((page.count(hint), page.count("➤ Answer:")), (count, count))
                self.assertIn(hint if count else "waiting for Go.", c.scrub_page(page, self.fence, self.keel, doc, state))
            for choice, amount in (("go", "hold $%g" % i["est"]["hold_list_usd"]), ("way:design", None)):
                now = copy.deepcopy(state)
                self.stand(i, now, 1001, event="choose", id="g", offer=now["numbers"][i["key"]]["id"], choice=choice, by="course")
                answers.show(i, answers.row_of(now, i["key"])[1], 1002)
                self.assertEqual((i["start_state"]["state"], i["start_state"]["amount"]), ("go", amount))

        def test_an_unanswered_card_at_sea_keeps_its_time_however_often_it_is_shown(self):
            i, state, _ = self.card(start=dict(when="reset", strength="clause", mode="typed", road="board"))
            i.update(at_sea=True, group="at_sea")
            for _ in range(3):
                answers.show(i, answers.row_of(state, i["key"])[1], 1001)
                self.assertEqual((i["group"], i["start_state"]["when"], i["start_state"]["asks"]), ("at_sea", "reset", 0))
            i["start"] = None
            answers.show(i, answers.row_of(state, i["key"])[1], 1001)
            self.assertIn("when: not asked now; work that names it is at sea; no Go is asked meanwhile", ideas.lines(i)[2])

        def test_a_guarded_card_keeps_its_guard_and_a_reason_leaves_scrubbed(self):
            self.reg["repos"]["sealed-repo"] = {}
            self.reg["scopes"] = {"started": dict(repos=["sealed-repo"], confidential=True)}
            self.fence = b.Fence(self.c)
            i = self.read([dict(self.row("sealed-repo"), rel="pool/one.md")]).items[0]
            i["est"], state = b.estimate(i, b.PRIORS, .02, {}), self.state()
            ideas.start_state(i, self.c)
            c.constrain([i], state, 1000)
            self.assertEqual((i["start_state"]["why"], i["start_state"]["asks"]), ("home is guarded; start held", 1))
            old = b.public(dict(b.empty("ok"), items=[copy.deepcopy(i)], limits=b.LIMITS), self.fence)
            self.go(i, state, 1001)
            self.stand(i, state, 1002, event="fail", why="sealed-repo has no room", keep=True)
            c.save(state)
            b.write_pass(old, self.fence, 2000)
            for text in (b.pass_path(self.c).read_text(), json.dumps(b.read_pass(self.fence, 2001))):
                self.assertNotIn("sealed-repo", text)
                self.assertIn("has no room; go stands", text)
            self.stand(i, state, 1003, event="retry")
            self.stand(i, state, 1004, event="start", attempt="a", usd=5, **SIZED)
            self.stand(i, state, 1005, event="admitted", attempt="a", job="sealed-repo-job")
            c.save(state)
            card = b.read_pass(self.fence, 2001)["items"][0]
            self.assertEqual((card["start_state"]["state"], card["guarded_home"], card["proposal"]["home"]), ("started", True, None))
            self.assertNotIn("sealed", json.dumps(card))

    return Ideas
