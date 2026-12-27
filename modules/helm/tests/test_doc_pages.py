"""Where a doc's page is (bin/doc_pages.py, helm-course-links): this host's keel pins, every peer's as the poll read
them, a sibling branch's page last; the cards and doc ships link it, GitHub only where no host deployed one. A stub
ssh and stub pins, nothing leaves the machine."""
import contextlib
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import io
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[1]
ROOT = MODULE.parents[1]
SANDBOX = tempfile.TemporaryDirectory(prefix="doc-pages-")
T = Path(SANDBOX.name)
ENV = patch.dict(os.environ, {
    "HOME": str(T / "user"), "REGATTA_CONFIG": str(T / "config"), "REGATTA_HOME": str(ROOT),
    "CLAUDE_REPOS_JSON": str(T / "repos.json"), "PLANS_DIR": str(T / "plans"), "ASK_CACHE_DIR": str(T / "cache"),
    "PLAN_CACHE_DIR": str(T / "plan"), "PLAN_HOST": "testhost", "PLAN_NO_RENDER": "1", "PLAN_NO_GH": "1",
    "PLAN_NO_DEPLOY": "1", "ASK_NO_KEY_FILES": "1", "ASK_LISTEN_PARENT": "none", "ASK_SSH": str(T / "ssh"),
})
ENV.start()
for k in ("PLAN_NO_PEER", "HELM_DOC_PAGES_EVERY", "MEMO_SHEEP_STATE"):
    os.environ.pop(k, None)
sys.path.insert(0, str(ROOT / "modules/regatta/tests"))
import own_config  # noqa: E402
own_config.own(T, "test_doc_pages.py")
(T / "config/regatta").mkdir(parents=True)
(T / "config/regatta/guarded").write_text("")
(T / "config/helm").mkdir()
(T / "repos.json").write_text('{"scopes": {}, "repos": {"demo": {"github": "example/demo"}}}')
(T / "user").mkdir()
# the stub ssh: runs the script on stdin with the alias's own pin folder, as the far host's login would, after a login
# banner; an alias named `down` answers as a host asleep does
(T / "ssh").write_text('''#!/bin/sh
while [ "$1" = -o ]; do shift 2; done
alias="$1"; shift
[ "$alias" = down ] && { echo "ssh: connect to host down: timed out" >&2; exit 255; }
echo "welcome to $alias"
MEMO_SHEEP_STATE="$(dirname "$0")/peer-$alias" TZ=UTC exec sh -c "$*"
''')
(T / "ssh").chmod(0o755)
sys.path.insert(0, str(MODULE / "bin"))
import asklib  # noqa: E402
import doc_pages as dp  # noqa: E402
import helm_render as h  # noqa: E402

DOC = "demo@claude/a/1-x:docs/x.md"


def url(slug):
    return "https://spacesheep.dev/@ada/" + slug


def pin(slug, deployed="2026-12-01T00:00:00", **more):
    return dict({"url": url(slug), "space": "space-" + slug, "deployed": deployed, "saves": ["private words"]}, **more)


class Base(unittest.TestCase):
    def setUp(self):
        subprocess.run(["rm", "-rf", str(T / "cache"), str(T / "peer-box")], check=True)
        self.peers = {"box": "box"}
        self.pins = {}
        keel = type("Keel", (), {"pins": lambda _: self.pins,
                                 "urls": lambda _, s, b, r: ("https://github.com/%s/blob/%s/%s" % (s, b, r),)})()
        for p in (patch.object(asklib, "peer_hosts", lambda: dict(self.peers)), patch.object(h, "_keel", lambda: keel)):
            p.start()
            self.addCleanup(p.stop)
        h._PINS[:] = []

    def far(self, pins):
        (T / "peer-box").mkdir(exist_ok=True)
        (T / "peer-box/sheep.json").write_text(json.dumps(pins))


class Poll(Base):
    def test_reads_addresses_alone_and_only_when_due(self):
        self.far({DOC: pin("far"), "demo@main:docs/none.md": {"saves": []}})
        self.assertEqual(dp.poll(), [])
        self.assertEqual(dp.peer_pins(), {"box": {DOC: {"url": url("far"), "space": "space-far", "deployed": 1796083200.0}}})
        self.assertEqual(dp.cache_path().stat().st_mode & 0o777, 0o600)
        self.far({})
        dp.poll()
        self.assertIn(DOC, dp.peer_pins()["box"], "not due: the cache stands")
        with patch.dict(os.environ, {"HELM_DOC_PAGES_EVERY": "0"}):
            dp.poll()
        self.assertEqual(dp.peer_pins(), {"box": {}})

    def test_hosts_in_two_time_zones_compare_by_the_moment(self):
        # the far clock reads UTC: its 18:00 is hours before the page deployed here at 15:00 Pacific
        self.far({"demo@claude/a/0-x:docs/x.md": pin("far", "2026-12-01T18:00:00"), "demo@claude/a/0-y:docs/x.md": pin("gone", "2027-01-01T00:00:00", moved_to="demo@main:docs/q.md")})
        dp.poll()
        self.assertEqual(list(dp.peer_pins()["box"]), ["demo@claude/a/0-x:docs/x.md"], "a page that moved to another doc is not this one's")
        was = os.environ.get("TZ")
        os.environ["TZ"] = "America/Los_Angeles"
        time.tzset()
        try:
            got = dp.Pages({"demo@main:docs/x.md": pin("here", "2026-12-01T15:00:00")}, dp.peer_pins()).find("demo", "claude/a/9-z", "docs/x.md")
        finally:
            os.environ.pop("TZ") if was is None else os.environ.update(TZ=was)
            time.tzset()
        self.assertEqual(got["url"], url("here"))

    def test_a_silent_host_keeps_its_rows_and_costs_the_others_nothing(self):
        self.far({DOC: pin("far")})
        dp.poll()
        self.peers = {"asleep": "down", "box": "down"}
        with patch.dict(os.environ, {"HELM_DOC_PAGES_EVERY": "0"}):
            notes = dp.poll()
        self.assertEqual(len(notes), 2)
        self.assertIn(DOC, dp.peer_pins()["box"])
        with patch.dict(os.environ, {"HELM_DOC_PAGES_EVERY": "0"}), patch.object(dp.time, "time", lambda: time.monotonic() + 9e9):
            dp.poll()
        self.assertEqual(dp.peer_pins(), {}, "a host silent past KEEP_S is gone")

    def test_no_time_left_reads_nothing(self):
        self.far({DOC: pin("far")})
        self.assertIn("no time left", dp.poll(time.time() + 20)[0])
        self.assertEqual(dp.peer_pins(), {})

    def test_a_torn_cache_reads_empty(self):
        (T / "cache").mkdir()
        for text in ("{torn", "[]", '{"hosts": []}', '{"hosts": {"box": {"pins": []}}, "tried_at": "x"}'):
            dp.cache_path().write_text(text)
            self.assertEqual(dp.peer_pins(), {}, text)


class Find(unittest.TestCase):
    def find(self, pins, peers=None, branch="claude/a/1-x"):
        return dp.Pages(pins, peers).find("demo", branch, "docs/x.md")

    def test_order(self):
        sib = "demo@claude/a/0-old:docs/x.md"
        self.assertEqual(self.find({DOC: pin("here")}, {"box": {DOC: pin("far", "2027-01-01T00:00:00")}})["url"], url("here"))
        self.assertEqual(self.find({sib: pin("old")}, {"box": {DOC: pin("far")}})["url"], url("far"))
        got = self.find({sib: pin("old", "2026-11-01T00:00:00")}, {"box": {"demo@main:docs/x.md": pin("main", "2026-11-09T00:00:00")}})
        self.assertEqual((got["url"], got["branch"]), (url("main"), "main"))
        self.assertIsNone(self.find({"other@claude/a/1-x:docs/x.md": pin("o"), "demo@main:docs/y.md": pin("y")}))

    def test_a_page_that_moved_to_another_doc_is_not_this_docs(self):
        self.assertIsNone(self.find({DOC: pin("x", moved_to="demo@main:docs/x.md")}))

    def test_a_dated_doc_filed_elsewhere_keeps_its_page(self):
        pages = dp.Pages({"demo@claude/a/0-x:docs/x-2026-10-19.md": pin("x"), "demo@claude/a/0-x:docs/a/README.md": pin("a")})
        self.assertEqual(pages.find("demo", "main", "docs/record/x-2026-10-19.md")["url"], url("x"))
        self.assertIsNone(pages.find("demo", "main", "docs/b/README.md"), "an undated name says nothing")
        self.assertIsNone(pages.find("demo", "main", "docs/other/x-2026-10-19.md"), "the same name in another folder is another doc")
        self.assertIsNone(pages.find("other", "main", "docs/record/x-2026-10-19.md"))

    def test_a_pin_with_a_space_alone_takes_its_twins_address(self):
        got = self.find({DOC: {"space": "space-far"}}, {"box": {"demo@main:docs/z.md": pin("far")}})
        self.assertEqual((got["url"], got["branch"]), (url("far"), "claude/a/1-x"))
        self.assertIsNone(self.find({DOC: {"space": "space-unknown"}}))

    def test_only_a_plain_https_address_is_a_link(self):
        for bad in ("javascript:alert(1)", "http://x", 'https://x" onclick="y', 7, None):
            self.assertIsNone(self.find({}, {"box": {DOC: {"url": bad, "space": "s"}}}), bad)


class Cards(Base):
    def test_ask_poll_carries_the_stop_marker_from_the_parsed_doc(self):
        common = h.helmlib._common()
        keel = common.load_source("board_stop_keel", str(MODULE.parent / "keel/bin/keel"))
        ask = common.load_source("board_stop_ask", str(MODULE / "bin/ask"))
        text = ("# Stop\n\nStop-Doc: yes\n\n- **D1 — Which data may go?**\n"
                "  - A — keep it\n  - B — remove it\n\n  Reversible: no\n\n"
                "  ➤ Recommended: A\n\n  ➤ Answer:\n")
        fields = ask.decision_fields(keel, text)
        self.assertTrue(fields["D1"]["stop_doc"])
        self.assertTrue(fields["D1"]["options"])

    def test_stop_card_needs_its_own_course_page(self):
        cache = T / "cache/asks.json"
        cache.parent.mkdir(exist_ok=True)
        cache.write_text(json.dumps({"asks": [{"repo": "demo", "branch": "claude/a/1-x", "rel": "docs/x.md",
                                              "item": "D1", "title": "A stop question", "stop_doc": True}]}))
        self.pins = {"demo@claude/a/0-old:docs/x.md": pin("old")}
        before = h.poll_cards()[0]
        self.assertIsNone(before.get("course"), "another branch's page cannot answer this stop")
        self.assertNotIn("course_from", before, "a GitHub link is never labelled as the sibling's page (review r2)")
        self.assertNotIn("frame", before)
        self.assertTrue(before["stop_doc"], "the board names a missing Course page for a stop")
        self.assertIn("/claude/a/1-x/", before["github"])
        ship_card = dict(before, plan_id="ship", course=url("old"), frame="old-frame")
        h.absorb_polled([ship_card], [before])
        self.assertIsNone(ship_card.get("course"), "a ship's earlier link cannot mask the stop's missing page")
        self.assertIsNone(ship_card.get("frame"))
        plain = dict(before, stop_doc=False)
        self.assertEqual(h.card_hash(before), h.card_hash(plain))
        def snapshot(card):
            return {"columns": [{"name": "owner", "cards": [card]}]}
        self.assertNotEqual(h.board_sig(snapshot(before)), h.board_sig(snapshot(plain)))
        self.pins[DOC] = pin("stop")
        h._PINS[:] = []
        after = h.poll_cards()[0]
        self.assertEqual(after["course"], url("stop"))
        self.assertEqual(after["github"], before["github"])

    def test_links(self):
        self.far({DOC: pin("far")})
        dp.poll()
        self.assertEqual(h.ask_links("demo", "claude/a/1-x", "docs/x.md")[0], url("far"))
        self.assertIsNone(h.ask_page_from("demo", "claude/a/1-x", "docs/x.md"))
        self.assertEqual(h.ask_links("demo", "claude/a/2-y", "docs/x.md")[0], url("far"))
        self.assertEqual(h.ask_page_from("demo", "claude/a/2-y", "docs/x.md"), "claude/a/1-x")
        self.assertEqual(h.ask_links("demo", "main", "docs/none.md"), (None, "https://github.com/example/demo/blob/main/docs/none.md"))
        self.assertIsNone(h.ask_page_from("demo", "main", "docs/none.md"))

    def test_a_sibling_page_is_never_framed(self):
        self.pins = {DOC: pin("x", space="0f0f0f0f-aaaa")}
        self.assertEqual(h.ask_frame("demo", "claude/a/1-x", "docs/x.md"), h.CONTENT_ORIGIN % "0f0f0f0f-aaaa")
        self.assertIsNone(h.ask_frame("demo", "claude/a/2-y", "docs/x.md"))

    def test_a_found_page_never_wakes_a_lookout_card_done_before(self):
        row = {"card": "no live session", "doc": DOC, "items": ["D1"], "ts": 1, "id": "e1"}
        answer = subprocess.CompletedProcess([], 0, stdout=json.dumps({"cards": [row]}), stderr="")
        with patch.dict(os.environ, {"PLAN_KEEL": "keel", "PLAN_NO_PEER": "1"}), patch.object(h.subprocess, "run", return_value=answer):
            before = h.lookout_cards()[0]
            self.pins, h._PINS[:] = {DOC: pin("here")}, []
            after = h.lookout_cards()[0]
        self.assertEqual((before.get("course"), after.get("course")), (None, url("here")))
        self.assertEqual(h.card_hash(before), h.card_hash(after))

    def test_a_found_page_never_wakes_an_ask_without_a_hash(self):
        ship = {"id": "s1", "topic": "T", "tasks": [{"id": "t1", "title": "S1", "repo": "demo", "branch": "claude/a/1-x", "status": "waiting", "blockers": [],
                "parked": None, "asks": [{"open": True, "ref": "docs/x.md#D1", "summary": "Which road?"}]}], "asks": []}
        def card():
            h._PINS[:] = []
            return [c for c in h.plan_cards(dict(ship)) if c["kind"] == "ask"][0]
        before = card()
        self.far({"demo@claude/a/0-old:docs/x.md": pin("old")})
        dp.poll()
        after = card()
        self.assertEqual((before.get("course"), after["course"], after["course_from"]), (None, url("old"), "claude/a/0-old"))
        self.assertEqual(h.card_hash(before), h.card_hash(after))
        for c in (before, after):   # the same ask in a skipper's own record
            h.unship_standing([c], {"s1"}, frozenset({"s1"}))
        self.assertEqual(h.card_hash(before), h.card_hash(after))

    def test_a_memo_in_a_checkout_links_its_page(self):
        doc = T / "demo/docs/x.md"
        rows = subprocess.CompletedProcess([], 0, stdout=json.dumps([{"path": str(doc), "repo": "demo", "open": 1, "title": "X"}]), stderr="")
        self.pins = {DOC: pin("here")}
        with patch.object(h.helmlib, "peer", lambda _: "keel"), patch.object(h.helmlib, "repo_tops", lambda: {"demo": [T / "demo"]}), \
                patch.object(h, "_checkout_branch", lambda _: "main"), patch.object(h.subprocess, "run", return_value=rows):
            card = h.memo_cards(set())[0]
            self.pins, h._PINS[:] = {}, []
            bare = h.memo_cards(set())[0]
            tree = T / "demo" / ".claude" / "worktrees" / "t"
            with patch.object(h, "_checkout_branch", lambda top: "claude/a/1-x" if Path(top) == tree else "main"):
                self.assertEqual(h._memo_at(str(tree / "docs/x.md")), ("demo", "claude/a/1-x", "docs/x.md"))
        self.assertEqual((card["course"], card["course_from"], bare.get("course")), (url("here"), "claude/a/1-x", None))
        self.assertEqual(h.card_hash(card), h.card_hash(bare))

    def test_a_memo_of_a_guarded_repo_a_folder_down_is_guarded(self):
        rows = subprocess.CompletedProcess([], 0, stdout=json.dumps([{"path": str(T / "grp/inner/docs/x.md"), "repo": "grp/inner", "open": 1, "title": "X"}]), stderr="")
        with patch.object(h.helmlib, "peer", lambda _: "keel"), patch.object(h.helmlib, "guarded", lambda r: r == "grp/inner"), \
                patch.object(h.helmlib, "repo_tops", dict), patch.object(h.subprocess, "run", return_value=rows):
            whole = h.memo_cards(set())[0]   # the owner's whole board: shown whole, marked to stay off this host's copy
            with patch.object(h.helmlib, "board_strips", lambda: True):
                stripped = h.memo_cards(set())[0]
        self.assertEqual((bool(whole.get("guarded")), whole.get("fenced"), stripped.get("guarded"), stripped.get("fenced")),
                         (False, True, True, True))

    def test_memo_cards_names_timeout_and_unreadable_answers_on_stderr(self):
        cases = [
            ("timeout", {"side_effect": subprocess.TimeoutExpired(["keel", "list"], 120)}, "timed out"),
            ("bad-json", {"return_value": subprocess.CompletedProcess([], 0, stdout="{bad", stderr="")}, "unreadable"),
            ("non-list", {"return_value": subprocess.CompletedProcess([], 0, stdout="{}", stderr="")}, "unreadable"),
            ("nonzero", {"return_value": subprocess.CompletedProcess([], 1, stdout="", stderr="boom")}, "unreadable"),
            ("oserror", {"side_effect": OSError("cannot exec")}, "unreadable"),
        ]
        for label, run_kw, want in cases:
            with self.subTest(label=label):
                err = io.StringIO()
                with patch.object(h.helmlib, "peer", lambda _: "keel"), \
                        patch.object(h.subprocess, "run", **run_kw), \
                        contextlib.redirect_stderr(err):
                    self.assertEqual(h.memo_cards(set()), [])
                lines = err.getvalue().splitlines()
                self.assertEqual(len(lines), 1, err.getvalue())
                self.assertIn(want, lines[0])
                self.assertEqual(len(h._MEMO_NOTE), 1, h._MEMO_NOTE)
                self.assertIn(want, h._MEMO_NOTE[0])
        ok_rows = subprocess.CompletedProcess([], 0, stdout="[]", stderr="")
        with patch.object(h.helmlib, "peer", lambda _: "keel"), patch.object(h.subprocess, "run", return_value=ok_rows):
            self.assertEqual(h.memo_cards(set()), [])
        self.assertEqual(h._MEMO_NOTE, [])

    def test_memo_cards_timeout_and_unreadable_reach_ask_poll_log(self):
        loader = SourceFileLoader("test_doc_pages_ask", str(MODULE / "bin" / "ask"))
        ask_mod = module_from_spec(spec_from_loader(loader.name, loader))
        loader.exec_module(ask_mod)
        runner = T / "board-memo-probe.py"
        runner.write_text(
            "import os, subprocess, sys, time\n"
            "from unittest.mock import patch\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import helm_render as h\n"
            "mode = sys.argv[2]\n"
            "if mode in ('timeout', 'deploy'):\n"
            "    kw = {'side_effect': subprocess.TimeoutExpired(['keel', 'list'], 120)}\n"
            "elif mode == 'unreadable':\n"
            "    kw = {'return_value': subprocess.CompletedProcess([], 0, stdout='{bad', stderr='')}\n"
            "else:\n"
            "    kw = {'return_value': subprocess.CompletedProcess([], 0, stdout='[]', stderr='')}\n"
            "def state():\n"
            "    h.memo_cards(set())\n"
            "    return {'kind': 'overview', 'as_of': time.time(), 'header': {'needs_owner': 0, 'owner': 'Sam'},\n"
            "            'timeline': {'now': time.time()}, 'columns': []}\n"
            "with patch.object(h.helmlib, 'peer', lambda _: 'keel'), \\\n"
            "        patch.object(h.subprocess, 'run', **kw), \\\n"
            "        patch.object(h, 'overview_state', state), \\\n"
            "        patch.object(h, 'hosts_start', lambda: None), \\\n"
            "        patch.object(h, 'engine_state', lambda *a, **k: {'at': time.time(), 'sources': {}}), \\\n"
            "        patch.object(h, 'backlog_last', lambda *a, **k: {'as_of': 0}), \\\n"
            "        patch.object(h, 'backlog_fresh', lambda *a, **k: None), \\\n"
            "        patch.object(h, 'board_page', lambda *a, **k: '<html></html>'):\n"
            "    if mode == 'deploy':\n"
            "        with patch.dict(os.environ, {'PLAN_NO_DEPLOY': ''}), \\\n"
            "                patch.object(h, 'board_pass', lambda st, eng, bl, w, out, *_: out + ['sheep: unchanged']):\n"
            "            res = h.overview(deploy=True)\n"
            "        print('\\n'.join(res))\n"
            "    else:\n"
            "        res = h.overview(deploy=False)\n"
            "        print('\\n'.join(res))\n"
        )
        for mode, want in (("timeout", "memos: keel list timed out (120s)"),
                           ("deploy", "sheep: unchanged · memos: keel list timed out (120s)"),
                           ("unreadable", "memos: keel list unreadable (JSONDecodeError)"),
                           ("ok", None)):
            with self.subTest(mode=mode):
                cmd = " ".join(shlex.quote(x) for x in (sys.executable, str(runner), str(MODULE / "bin"), mode))
                out, err = io.StringIO(), io.StringIO()
                with patch.dict(os.environ, {"ASK_BOARD_CMD": cmd, "PLAN_NO_BACKLOG": "1", "PLAN_NO_MEMO": ""}), \
                        contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    ask_mod.poll_board()
                line = out.getvalue().strip()
                self.assertTrue(line.startswith("ask poll: board — "), (line, err.getvalue()))
                if want:
                    self.assertIn(want, line)
                else:
                    self.assertNotIn("memos:", line)
        h._MEMO_NOTE[:] = ["memos: stale"]
        with patch.object(h, "overview_state", lambda: {"kind": "overview", "as_of": 0,
                          "header": {"needs_owner": 0, "owner": "Sam"}, "timeline": {"now": 0}, "columns": []}):
            raw = h.overview(deploy=False, as_json=True)
        self.assertEqual(json.loads(raw)["kind"], "overview")
        self.assertEqual(h._MEMO_NOTE, [])

    def test_the_clone_that_can_land_a_pr_names_its_card(self):
        pr = {"number": 1, "state": "OPEN", "title": "T", "headRefName": "claude/b", "url": "https://github.com/example/app/pull/1"}
        with patch.object(h.helmlib, "repo_tops", lambda: {"app": ["/a"], "app-work": ["/b"]}), \
                patch.object(h, "land_facts", lambda p, top, memo: {"pr": 1, **({"head": "f" * 40} if top == "/b" else {})}):
            cards, _ = h.pr_cards({"/a": [pr], "/b": [pr]})
        self.assertEqual([(c["repo"], c.get("head")) for c in cards], [("app-work", "f" * 40)])

    def test_an_open_pr_of_two_clones_is_one_card(self):
        def pr(n, draft=False):
            return {"number": n, "state": "OPEN", "title": "T%d" % n, "isDraft": draft, "headRefName": "claude/b%d" % n, "url": "https://github.com/example/app/pull/%d" % n}
        prs = {"/a": [pr(1), pr(2, True), pr(3, True)], "/b": [pr(1), pr(2, True), pr(3, True)]}
        with patch.object(h.helmlib, "repo_tops", lambda: {"app": ["/a"], "app-work": ["/b"]}), patch.object(h, "land_facts", lambda *_: {}):
            cards, idle = h.pr_cards(prs, {("app-work", "claude/b3")})
        self.assertEqual(([c["title"] for c in cards], idle), (["#1 T1", "#3 T3"], 1))

    def test_the_scrub_drops_a_changed_link(self):
        fence = type("Fence", (), {"scrub": lambda _, v: v.replace("secret", "<scope>")})()
        row = h._doc_row_scrub(fence, {"plan": "p", "course": url("secret-plan"), "github": "https://github.com/a/b", "bars": []})
        self.assertEqual((row["course"], row["github"]), (None, "https://github.com/a/b"))


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        unittest.main(verbosity=0)
