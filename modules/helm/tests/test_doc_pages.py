"""Where a doc's page is (bin/doc_pages.py, helm-course-links): this host's keel pins, every peer's as the poll read
them, a sibling branch's page last; the cards and doc ships link it, GitHub only where no host deployed one. A stub
ssh and stub pins, nothing leaves the machine."""
import contextlib
import json
import os
from pathlib import Path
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
MEMO_SHEEP_STATE="$(dirname "$0")/peer-$alias" exec sh -c "$*"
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
        self.assertEqual(dp.peer_pins(), {"box": {DOC: {"url": url("far"), "space": "space-far", "deployed": "2026-12-01T00:00:00"}}})
        self.assertEqual(dp.cache_path().stat().st_mode & 0o777, 0o600)
        self.far({})
        dp.poll()
        self.assertIn(DOC, dp.peer_pins()["box"], "not due: the cache stands")
        with patch.dict(os.environ, {"HELM_DOC_PAGES_EVERY": "0"}):
            dp.poll()
        self.assertEqual(dp.peer_pins(), {"box": {}})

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
        self.assertEqual(self.find({DOC: pin("here")}, {"box": {DOC: pin("far", "2027")}})["url"], url("here"))
        self.assertEqual(self.find({sib: pin("old")}, {"box": {DOC: pin("far")}})["url"], url("far"))
        got = self.find({sib: pin("old", "2026-11-01")}, {"box": {"demo@main:docs/x.md": pin("main", "2026-11-09")}})
        self.assertEqual((got["url"], got["branch"]), (url("main"), "main"))
        self.assertIsNone(self.find({"other@claude/a/1-x:docs/x.md": pin("o"), "demo@main:docs/y.md": pin("y")}))

    def test_a_dated_doc_filed_elsewhere_keeps_its_page(self):
        pages = dp.Pages({"demo@claude/a/0-x:docs/x-2026-10-19.md": pin("x"), "demo@claude/a/0-x:docs/a/README.md": pin("a")})
        self.assertEqual(pages.find("demo", "main", "docs/record/x-2026-10-19.md")["url"], url("x"))
        self.assertIsNone(pages.find("demo", "main", "docs/b/README.md"), "an undated name says nothing")
        self.assertIsNone(pages.find("other", "main", "docs/record/x-2026-10-19.md"))

    def test_a_pin_with_a_space_alone_takes_its_twins_address(self):
        got = self.find({DOC: {"space": "space-far"}}, {"box": {"demo@main:docs/z.md": pin("far")}})
        self.assertEqual((got["url"], got["branch"]), (url("far"), "claude/a/1-x"))
        self.assertIsNone(self.find({DOC: {"space": "space-unknown"}}))

    def test_only_a_plain_https_address_is_a_link(self):
        for bad in ("javascript:alert(1)", "http://x", 'https://x" onclick="y', 7, None):
            self.assertIsNone(self.find({}, {"box": {DOC: {"url": bad, "space": "s"}}}), bad)


class Cards(Base):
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

    def test_the_scrub_drops_a_changed_link(self):
        fence = type("Fence", (), {"scrub": lambda _, v: v.replace("secret", "<scope>")})()
        row = h._doc_row_scrub(fence, {"plan": "p", "course": url("secret-plan"), "github": "https://github.com/a/b", "bars": []})
        self.assertEqual((row["course"], row["github"]), (None, "https://github.com/a/b"))


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        unittest.main(verbosity=0)
