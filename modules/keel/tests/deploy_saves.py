"""Strict-read and settlement cases (keel-deploy-saves S12–S13), run by deploy_saves.sh: the real keel, as a command
and loaded, against a stand-in CLI and MCP server that share one served page and one room."""
import collections
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

T = Path(os.environ.get("DEPLOY_SAVES_T") or sys.exit("run it through deploy_saves.sh"))
KEEL = Path(__file__).resolve().parent.parent / "bin" / "keel"
DOC = """# Deploy saves

Typo here.

- **D1 — First?** Body.
  - A — alpha
  - B — beta
  ➤ Recommended: A
  ➤ Answer:

- **D2 — Second?** Body.
  - A — one
  - B — two
  ➤ Recommended: B
  ➤ Answer:

- **D3 — Third?** Body.
  - A — yes
  - B — no
  ➤ Recommended: A
  ➤ Answer:

---

## Open feedback
"""
CLI = """#!%s
import json, os, sys
t, a = os.environ["DEPLOY_SAVES_T"], sys.argv[1:]
if a[0] == "deploy":
    space = a[a.index("--space") + 1] if "--space" in a else None
    lost = space and os.path.exists(t + "/lost-" + space)
    open(t + "/sent", "a").write("refused\\n" if lost else "cli\\n")
    if lost:
        sys.exit("✗ space not found")
    n = sum(1 for _ in open(t + "/sent"))
    space = space or "sp-%%d" %% n
    open(t + "/page.html", "w").write(open(a[1] + "/index.html").read())
    print(json.dumps({"uuid": space, "url": "https://spacesheep.dev/@sam/" + space, "sha": "v%%d" %% n, "is_update": n > 1}))
elif a[0] == "versions":
    print('{"versions": []}')
""" % sys.executable


class Room:
    """What the server holds: the room's events, and how live_events misbehaves (`odd`, a function of the call)."""
    events, odd, posts = [], None, []


class Server(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, body, ctype="application/json"):
        with contextlib.suppress(OSError):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.end_headers()
            self.wfile.write(body.encode())

    def do_GET(self):
        self.reply(401, "{}")

    def do_POST(self):
        msg = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        if "method" not in msg:
            return self.reply(404, "{}")
        if msg["method"] != "tools/call":
            return self.reply(200 if "id" in msg else 202, json.dumps({"jsonrpc": "2.0", "id": msg.get("id"), "result": {}}))
        name, args = msg["params"]["name"], msg["params"]["arguments"]
        Room.posts.append(name)
        out, bad = {"ok": True}, None
        if name in ("live_events", "get_space") and (T / ("lost-" + args["uuid"])).exists():
            bad = "not_found: no space"
        elif name == "live_events":
            new = [e for e in Room.events if e["seq"] > args["after"]]
            out = {"events": new, "next_after": max([args["after"]] + [e["seq"] for e in new])}
            out = Room.odd(args, out) if Room.odd else out
        elif name == "list_comments":
            out = {"comments": []}
        elif name == "create_version":
            page = (T / "page.html").read_text()
            for r in args["replacements"]:
                page = page.replace(r["old_string"], r["new_string"], 1)
            (T / "page.html").write_text(page)
            with open(T / "sent", "a") as f:
                f.write("mcp\n")
            out = {"ok": True, "version": "m%d" % len(Room.posts)}
        res = {"content": [{"type": "text", "text": bad or json.dumps(out)}], "isError": bool(bad)}
        self.reply(200, json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": res}))


def git(*a, at=None):
    return subprocess.run(["git", "-C", str(at), *a], check=True, capture_output=True, text=True).stdout.strip()


class DeploySaves(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        at = "http://127.0.0.1:%d" % server.server_address[1]
        (T / "spacesheep").write_text(CLI)
        (T / "spacesheep").chmod(0o755)
        os.environ.update(MEMO_SHEEP_BIN=str(T / "spacesheep"), MEMO_SHEEP_MCP=at + "/mcp", MEMO_SHEEP_APP=at, SPACESHEEP_KEY="k1")
        ld = importlib.machinery.SourceFileLoader("keel_deploy_saves", str(KEEL))
        cls.k = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
        ld.exec_module(cls.k)

    def setUp(self):
        """A page of its own, up and current, on a pushed claude/* branch in a folder with a space in its name."""
        Room.events, Room.odd = [], None
        for f in [T / "sent", T / "sheep" / "sheep.json", *T.glob("lost-*")]:
            f.unlink(missing_ok=True)
        self.name = self._testMethodName[5:]
        self.top, origin = T / "work trees" / self.name, T / (self.name + ".git")
        self.top.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
        git("init", "-q", at=self.top)
        git("remote", "add", "origin", str(origin), at=self.top)
        git("commit", "-q", "--allow-empty", "-m", "base", at=self.top)
        git("push", "-q", "origin", "main", at=self.top)  # the landing reader needs a published base
        git("checkout", "-q", "-b", "claude/ds", at=self.top)
        (self.top / "docs").mkdir()
        self.doc = self.top / "docs" / "ds.md"
        self.doc.write_text(DOC)
        self.commit("doc")
        self.key = "%s@claude/ds:docs/ds.md" % self.name
        self.keel("sheep", self.doc)
        self.shown = self.pin()["sha"]

    def commit(self, what, old=None, new=None):
        if old:
            self.doc.write_text(self.doc.read_text().replace(old, new))
        git("add", "-A", at=self.top)
        git("commit", "-qm", what, at=self.top)
        git("push", "-q", "origin", "claude/ds", at=self.top)

    def keel(self, *a, rc=0, env=None):
        r = subprocess.run([sys.executable, str(KEEL), *map(str, a)], capture_output=True, text=True, cwd=str(self.top),
                           env=dict(os.environ, **(env or {})))
        if rc is not None:
            self.assertEqual(r.returncode, rc, r.stdout + r.stderr)
        return r

    def pin(self, **change):
        f = T / "sheep" / "sheep.json"
        d = json.loads(f.read_text())
        if change:
            d[self.key].update(change)
            f.write_text(json.dumps(d))
        return d[self.key]

    def save(self, seq=1, who="sam", **items):
        at = "2026-12-24T10:%02d:00Z" % seq
        Room.events = Room.events + [{"seq": seq, "at": at, "name": "memo-save", "from": {"name": who},
                                      "data": {"sha": self.shown, "items": items, "comments": [], "feedback": "", "savedAt": at}}]

    def beat(self, seq, name):
        Room.events = Room.events + [{"seq": seq, "at": "2026-12-24T10:%02d:00Z" % seq, "name": name, "from": {"name": "sam", "seed": "s1"},
                                      "data": {"sha": self.shown}}]

    def drain(self, **kw):
        """One drain of the page's room: the seqs it added, and the opens and reads it logged."""
        counts = {}
        got = self.k.drain_saves(self.k.Mcp("k1", timeout=10), self.key, self.pin()["space"], path=self.doc, counts=counts, **kw)
        return [sv["seq"] for sv in got], counts["opens"], counts["reads"]

    def test_unread_rooms(self):
        """Read whole or not at all, a second page like the first; the next drain takes what the bad one showed, once."""
        self.save(seq=3, D1="A")
        self.beat(4, "memo-open")
        self.drain()
        self.save(seq=6, D2="A")
        self.beat(7, "memo-open")
        self.save(seq=9, D3="A")
        late, file = Room.events[-1], T / "sheep" / "sheep.json"
        before = file.read_bytes()
        words = {"no answers": "Save 9 came with no answers document", "same page again": "the same events again past 7"}
        for name, bad in {"no list": {"next_after": 9}, "no cursor": {"events": [late]}, "a true cursor": {"events": [late], "next_after": True},
                          "text": "busy", "not an event": {"events": ["x"], "next_after": 9}, "no seq": {"events": [{"name": "memo-open"}], "next_after": 9},
                          "no answers": {"events": [{k: v for k, v in late.items() if k != "data"}], "next_after": 9},
                          "same page again": {"events": Room.events[2:4], "next_after": 7}}.items():
            for page in (1, 2):
                if (name, page) == ("same page again", 1):
                    continue
                with self.subTest(name, page=page):
                    def odd(a, o, page=page, bad=bad):
                        if page == 2 and a["after"] == 4:
                            return {"events": Room.events[2:4], "next_after": 7}
                        return bad
                    Room.odd = odd
                    with self.assertRaisesRegex(self.k.Stop, words.get(name, "in a shape this tool has not seen")):
                        self.drain()
                    self.assertEqual(file.read_bytes(), before)
        Room.odd = None
        self.assertEqual(self.drain(), ([6, 9], 1, 0))
        self.assertEqual(([sv["seq"] for sv in self.pin()["saves"]], self.pin()["events_after"]), ([3, 6, 9], 9))

    def test_empty_answer_with_a_zero_cursor(self):
        """next_after 0 on an empty read is no restart: what was read just before it is not read again."""
        Room.odd = lambda a, o: o if o["events"] else {"events": [], "next_after": 0}
        self.save(D1="B")
        self.beat(2, "memo-open")
        self.assertEqual(self.drain(), ([1], 1, 0))
        self.assertEqual(self.pin()["events_after"], 2)
        file = T / "sheep" / "sheep.json"
        was = file.stat().st_ino
        self.assertEqual(self.drain(), ([], 0, 0))
        self.assertEqual(file.stat().st_ino, was, "an empty poll rewrites nothing")
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual((self.pin()["saves"], self.pin()["events_after"]), ([], 2))
        self.assertEqual(self.drain(), ([], 0, 0))

    def test_a_save_between_the_read_and_its_probe(self):
        """The probe from 0 reads what the first answer lacked: taken once, with its open and its heartbeat."""
        self.save(seq=7, D2="A")
        self.beat(8, "memo-open")
        self.drain()

        def odd(a, o):
            if a["after"] == 8 and len(Room.events) == 2:
                self.save(seq=9, D1="B")   # these land once this read is answered
                self.beat(10, "memo-open")
                self.beat(11, "memo-read")
                return {"events": [], "next_after": 0}
            return o if o["events"] else {"events": [], "next_after": 0}
        Room.odd = odd
        self.assertEqual(self.drain(), ([9], 1, 1))
        self.assertEqual(([sv["seq"] for sv in self.pin()["saves"]], self.pin()["events_after"]), ([7, 9], 11))
        self.assertEqual(self.drain(), ([], 0, 0))

    def test_a_restarted_room_is_read_from_its_start(self):
        self.save(seq=7, D2="A")
        self.drain()
        Room.events = []
        self.save(seq=1, D1="B")
        Room.events[0]["at"] = "2026-12-25T10:00:00Z"
        Room.odd = lambda a, o: o if o["events"] else {"events": [], "next_after": 0}
        self.assertEqual(self.drain(), ([1], 0, 0))
        self.assertEqual(([sv["seq"] for sv in self.pin()["saves"]], self.pin()["events_after"]), ([7, 1], 1))

    def test_concurrent_drains(self):
        """A second drain runs whole while the first waits on its answer: each event is counted by one of them."""
        self.save(seq=1, D1="A")
        self.beat(2, "memo-open")
        inner = []

        def odd(a, o):
            if not inner:
                inner.append(None)
                self.beat(3, "memo-read")
                self.save(seq=4, D2="A")
                inner[0] = self.drain()   # sees 3 and 4, which this answer lacks
            return o
        Room.odd = odd
        self.assertEqual((self.drain(), inner[0]), (([], 0, 0), ([1, 4], 1, 1)))
        self.assertEqual(([sv["seq"] for sv in self.pin()["saves"]], self.pin()["events_after"]), ([1, 4], 4))

    def test_a_torn_map_is_never_written_over(self):
        """Nor is a second page made, which no pin could record. Repaired, the same calls go through."""
        self.save(D1="B")
        self.commit("typo", "Typo here.", "Fixed here.")
        file = T / "sheep" / "sheep.json"
        whole, sent = file.read_text(), (T / "sent").read_text()
        gone = json.loads(whole)
        gone["old@claude/gone:docs/x.md"] = {}
        for torn in (whole[:-20], "[]", ""):
            with self.subTest(torn[-20:]):
                file.write_text(torn)
                for what in (lambda: self.k.update_pin(self.key, lambda p: dict(p, saves=[])), lambda: self.k.sheep_prune(),
                             lambda: self.k.sheep(self.doc), lambda: self.k.sheep_blob(self.key),
                             lambda: self.k.drain_saves(self.k.Mcp("k1", timeout=10), self.key, "sp-1", path=self.doc)):
                    with self.assertRaisesRegex(self.k.Stop, "keel's pins"):
                        what()
                for a in (("sheep", self.doc), ("sheep", "prune"), ("sheep", "drain"), ("sheep", "pull", self.doc, "--write")):
                    self.keel(*a, rc=None)
                self.assertEqual((file.read_text(), (T / "sent").read_text()), (torn, sent))
        file.write_text(json.dumps(gone))
        self.keel("sheep", "prune")
        self.assertEqual(list(json.loads(file.read_text())), [self.key])
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertIn("B", self.k.answers_of(self.doc.read_text())[0]["D1"])
        self.assertIn("Fixed here.", (T / "page.html").read_text())
        file.unlink()
        self.assertEqual(self.k.pins_strict(), {}, "no map yet is an empty one")

    def figure(self, color):
        (self.doc.with_suffix("")).mkdir(exist_ok=True)
        (self.doc.with_suffix("") / "a.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"><rect fill="%s"/></svg>' % color)

    def blob(self):
        """What sheep_blob hands to sheep: its src, with the figure read as the page would."""
        with patch.object(self.k, "sheep", lambda memo, src, plain: src):
            src = self.k.sheep_blob(self.key)
        return src, src["figs"]("ds/a.svg")

    def test_a_moving_blob_ref(self):
        """The branch moves after each git read in turn: text, figure and version stay the first tip's."""
        self.figure("red")
        self.commit("figure", "Typo here.", "Typo here.\n\n![a](ds/a.svg)")
        old = git("rev-parse", "HEAD", at=self.top)
        self.figure("blue")
        self.commit("both", "Typo here.", "Fixed here.")
        new, real, ref = git("rev-parse", "HEAD", at=self.top), self.k.git, "refs/heads/claude/ds"
        for word in ("rev-parse", "show", "log"):
            git("update-ref", ref, old, at=self.top)

            def git_(top, *a, **kw):
                r = real(top, *a, **kw)
                if a[0] == word:
                    git("update-ref", ref, new, at=self.top)
                return r
            with self.subTest(word), patch.object(self.k, "git", git_):
                src, (svg, why) = self.blob()
                self.assertEqual((src["sha"], src["tip"], src["ref"], src["gd"]), (old, old, ref, self.top))
                self.assertIn("Typo here.", src["text"])
                self.assertIn("red", svg, why)
                self.assertEqual(git("rev-parse", ref, at=self.top), new)
        src, (svg, _) = self.blob()
        self.assertEqual((src["sha"], "Fixed here." in src["text"], "blue" in svg), (new, True, True))

    def test_a_git_that_fails_holds(self):
        """A failed read is a Stop with nothing sent, on a checkout's road and a blob's; a figure not there is not one."""
        self.figure("red")
        self.commit("figure", "Typo here.", "Fixed here.\n\n![a](ds/a.svg)")
        real, was, asked = self.k.git, ((T / "sent").read_text(), self.pin()), []

        def git_(top, *a, **kw):
            if a[0] == fails:
                asked.append(a[0])
                if kw.get("check", True):
                    raise self.k.Stop("git %s: unable to read tree" % a[0])
                return subprocess.CompletedProcess(a, 128, "", "unable to read tree")
            return real(top, *a, **kw)
        for road, words in ((lambda: self.k.sheep(self.doc), ("status", "log")),
                            (lambda: self.k.sheep_blob(self.key), ("rev-parse", "show", "log", "ls-tree"))):
            for fails in words:
                with self.subTest(fails), patch.object(self.k, "git", git_), self.assertRaises(self.k.Stop):
                    road()
                self.assertEqual(asked.pop(), fails)
                self.assertEqual(((T / "sent").read_text(), self.pin()), was)
        read = self.blob()[0]["figs"]
        self.assertEqual((read("ds/none.svg"), read("ds")[0], read("ds/../../x.svg")[0]), ((None, "not there"), None, None))
        lost = git("rev-parse", "HEAD:docs/ds/a.svg", at=self.top)
        (self.top / ".git" / "objects" / lost[:2] / lost[2:]).unlink()
        with self.assertRaisesRegex(self.k.Stop, "docs/ds/a.svg does not read"):
            read("ds/a.svg")

    def unseed_main(self):
        """An origin with no main yet, as a repo's first push of a branch leaves it."""
        git("update-ref", "-d", "refs/heads/main", at=git("remote", "get-url", "origin", at=self.top))
        for ref in ("refs/heads/main", "refs/remotes/origin/main"):
            git("update-ref", "-d", ref, at=self.top)

    def unjudged_pull(self, out):
        """What a writing pull says where origin has no main: the landing guard holds the Save first, then, with that guard
        put aside, the Approve's own check says what it lacks."""
        with contextlib.redirect_stdout(io.StringIO()) as said:
            with self.assertRaisesRegex(self.k.Stop, "origin's main is absent.*saved words wait"):
                self.k.sheep_pull(self.doc, write=True, out={})
            self.assertEqual([sv["seq"] for sv in self.pin()["saves"]], [1])
            with patch.object(self.k, "landed_answer_refusal", return_value=None):
                self.k.sheep_pull(self.doc, write=True, out=out)
        return said.getvalue()

    def seed_main(self):
        """Put an empty `main` on origin so approve_ground can judge claude/ds without main holding docs/ds.md."""
        base = git("rev-list", "--max-parents=0", "claude/ds", at=self.top)   # setUp's own empty first commit
        git("push", "-q", "origin", "%s:refs/heads/main" % base, at=self.top)

    def test_a_settled_save_is_never_folded(self):
        """Settled words are excluded before attribution, priority and merge; preview consumes nothing; write acknowledges."""
        self.save(seq=1, who="guest", D1="B")
        Room.events[-1]["data"].update(feedback="stale feedback",
                                       comments=[{"text": "stale note", "quote": "Typo here."}])
        self.save(seq=2, who="sam", D3="B")
        Room.events[-1]["data"]["priority"] = "high"
        self.drain()
        # before settlement, owner Save 2's priority would apply
        pre, _, _, _ = self.k.fold_page_saves(self.top, "docs/ds.md", self.doc.read_text(), [self.pin()["saves"][1]])
        self.assertEqual(self.k.doc_priority(pre.split("\n")), "high")
        self.commit("settled", "## Open feedback\n",
                    "## Open feedback\n\n> **Settled.** Save 2026-12-24T10:01:00Z: old.\n\n"
                    "> **Settled.** Save 2026-12-24T10:02:00Z: old priority.\n")
        self.save(seq=3, who="sam", D2="A")
        self.drain()
        self.assertEqual([sv["seq"] for sv in self.k.waiting_saves(self.pin(), self.doc.read_text())], [3])
        # preview names the settled Saves and consumes nothing
        head = git("rev-parse", "HEAD", at=self.top)
        preview = self.keel("sheep", "pull", self.doc).stdout
        self.assertIn("[save 1] → left out: the doc settles it", preview)
        self.assertIn("[save 2] → left out: the doc settles it", preview)
        self.assertEqual(([sv["seq"] for sv in self.pin()["saves"]], self.pin().get("receipt"),
                          git("rev-parse", "HEAD", at=self.top)), ([1, 2, 3], None, head))
        self.assertEqual(self.k.answers_of(self.doc.read_text())[0].get("D2") or "", "")
        # written pull alongside a later answer: settled Saves affect neither attribution, priority nor text
        said = self.keel("sheep", "pull", self.doc, "--write").stdout
        self.assertIn("[save 1] → left out: the doc settles it", said)
        self.assertIn("[save 2] → left out: the doc settles it", said)
        text = self.doc.read_text()
        now = self.k.answers_of(text)[0]
        self.assertEqual((now.get("D1") or "", now["D2"], now.get("D3") or "",
                          self.k.doc_priority(text.split("\n")), self.pin()["saves"]),
                         ("", "A", "", "normal", []))
        self.assertNotIn("stale feedback", text)
        self.assertNotIn("stale note", text)
        msg = git("log", "-1", "--format=%B", at=self.top)
        self.assertIn("Saved-By: sam", msg)
        self.assertNotIn("guest", msg)
        self.assertEqual((self.pin()["receipt"]["saves"], self.pin()["receipt"]["what"]),
                         (["2026-12-24T10:01:00Z", "2026-12-24T10:02:00Z", "2026-12-24T10:03:00Z"],
                          "D2, less 2 Saves the doc settles"))
        # alone on the pin: preview still consumes nothing; written pull acknowledges it without a commit
        # and the board hears it was left out, never taken
        self.pin(saves=[dict(Room.events[0], space=self.pin()["space"])], receipt=None)
        head = git("rev-parse", "HEAD", at=self.top)
        self.keel("sheep", "pull", self.doc)
        self.assertEqual((len(self.pin()["saves"]), self.pin().get("receipt"), git("rev-parse", "HEAD", at=self.top)),
                         (1, None, head))
        out = {}
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.sheep_pull(self.doc, write=True, out=out)
        self.assertEqual((out["taken"], [(r["seq"], r["why"]) for r in out["refused"]], self.pin().get("refused_saves") or []),
                         ([], [(1, "the doc settles it")], []))
        self.assertEqual((self.pin()["saves"], self.pin()["receipt"]["saves"], self.pin()["receipt"]["what"],
                          git("rev-parse", "HEAD", at=self.top)),
                         ([], ["2026-12-24T10:01:00Z"], "nothing new (the doc had it, or settled it)", head))
        self.assertEqual(self.k.answers_of(self.doc.read_text())[0].get("D1") or "", "")

    def test_only_an_exact_settlement_drops_words(self):
        """A bare sequence or a closed fenced example (any fence char or length) never settles a Save."""
        stamp = "2026-12-24T10:01:00Z"
        line = "> **Settled.** Save %s: old." % stamp
        cases = [
            ("bare-no-stamp", "> **Settled.** Save seq 1: old room.", None, "D1"),
            ("bare-with-stamp", "> **Settled.** Save seq 1: old room.", stamp, "D1"),
            ("closed-backtick", "```\n%s\n```" % line, stamp, "D2"),
            ("closed-tilde", "~~~\n%s\n~~~" % line, stamp, "D3"),
            ("closed-four-backtick-inner-three", "````\n```\n%s\n```\n````" % line, stamp, "D1"),
            ("closed-longer-closer", "```\n%s\n````" % line, stamp, "D2"),
            ("closed-tilde-inner-backtick", "~~~\n```\n%s\n~~~~" % line, stamp, "D3"),
            ("closed-before-later-unclosed", "```\n%s\n```\n\n~~~\nopen tail" % line, stamp, "D1"),
            ("blockquote-backtick", "> ```\n%s\n> ```" % line, stamp, "D2"),
            ("blockquote-tilde", "> ~~~\n%s\n> ~~~" % line, stamp, "D3"),
            ("blockquote-four-backtick-inner-three", "> ````\n> ```\n%s\n> ```\n> ````" % line, stamp, "D1"),
            ("blockquote-unclosed", "> ```\n%s" % line, stamp, "D2"),
        ]
        base_text = self.doc.read_text()
        for label, block, sent, item in cases:
            with self.subTest(label):
                self.doc.write_text(base_text.replace("## Open feedback\n", "## Open feedback\n\n%s\n" % block))
                self.commit("case " + label)
                Room.events = []
                self.pin(events_after=0, saves=[])
                self.save(**{item: "B"})
                Room.events[0]["data"]["savedAt"] = sent
                self.drain()
                sv, text = self.pin()["saves"][0], self.doc.read_text()
                self.assertFalse(self.k.settled_exactly(sv, text))
                self.assertIsNone(self.k.unclosed_settled_line(sv, text))
                self.assertEqual([w["seq"] for w in self.k.waiting_saves(self.pin(), text)], [1])
                if sent is None:
                    with self.assertRaisesRegex(self.k.Stop, "no savedAt"):
                        self.k.settle_save(str(self.doc), "1", "try")
                self.keel("sheep", "pull", self.doc, "--write")
                self.assertEqual(self.k.answers_of(self.doc.read_text())[0][item], "B")
        # a live settlement right after a closed blockquote fence or after a blank line ending a quote still counts
        sv = {"seq": 1, "data": {"savedAt": stamp}}
        for live in ("> ```\n> example\n> ```\n%s\n" % line, "> ```\n> unclosed\n\n%s\n" % line):
            self.assertTrue(self.k.settled_exactly(sv, base_text + "\n" + live))

    def test_a_settlement_below_an_open_fence_counts(self):
        """`settle_save` closes any open fence first; a legacy line inside an unclosed fence holds pull until repaired."""
        shapes = (
            ("backtick", "look here:\n```\nx = 1", "```"),
            ("merge-broken", "```\nlog line\n```", "```"),
            ("four-backtick-short-inner", "look here:\n````\nx = 1\n```", "````"),
            ("tilde-with-backtick-inner", "look here:\n~~~\nx = 1\n```", "~~~"),
            ("four-tilde-short-inner", "look here:\n~~~~\nx = 1\n~~~", "~~~~"),
        )
        for n, (label, feedback, closer) in enumerate(shapes):
            with self.subTest(label):
                if self.doc.read_text() != DOC:
                    self.doc.write_text(DOC)
                    self.commit("reset " + label)
                Room.events = []
                self.pin(events_after=0, saves=[])
                self.save(seq=2 * n + 1)
                Room.events[-1]["data"]["feedback"] = feedback
                self.keel("sheep", "pull", self.doc, "--write")
                before = self.doc.read_text()
                self.save(seq=2 * n + 2, D1="B")
                self.drain()
                sv = self.pin()["saves"][-1]
                # legacy: written inside the unclosed fence without closing it first
                with patch.object(self.k, "fence_closer", lambda ls: []), contextlib.redirect_stdout(io.StringIO()):
                    self.k.settle_save(str(self.doc), str(2 * n + 2), "a slip")
                self.commit("legacy " + label)
                legacy_text = self.doc.read_text()
                self.assertFalse(self.k.settled_exactly(sv, legacy_text))
                self.assertIsNotNone(self.k.unclosed_settled_line(sv, legacy_text))
                self.assertEqual([w["seq"] for w in self.k.waiting_saves(self.pin(), legacy_text)], [2 * n + 2])
                for args in (("sheep", "pull", self.doc), ("sheep", "pull", self.doc, "--write")):
                    r = self.keel(*args, rc=1)
                    self.assertRegex(r.stderr, r"close the code fence above line \d+ of docs/ds.md.*unclosed code fence")
                self.assertEqual(self.k.answers_of(self.doc.read_text())[0].get("D1") or "", "")
                self.assertEqual([w["seq"] for w in self.pin()["saves"]], [2 * n + 2])
                # repair: close the fence above the genuine settlement record and commit, then retry pull
                repaired = legacy_text.replace("\n> **Settled.**", "\n%s\n\n> **Settled.**" % closer, 1)
                self.doc.write_text(repaired)
                self.commit("repaired " + label)
                self.assertTrue(self.k.settled_exactly(sv, self.doc.read_text()))
                self.assertEqual(self.k.waiting_saves(self.pin(), self.doc.read_text()), [])
                said = self.keel("sheep", "pull", self.doc, "--write").stdout
                self.assertIn("[save %d] → left out: the doc settles it" % (2 * n + 2), said)
                self.assertEqual((self.k.answers_of(self.doc.read_text())[0].get("D1") or "", self.pin()["saves"]), ("", []))
                # new settle_save: closes the fence itself before appending a live settlement
                self.doc.write_text(before)
                self.commit("before " + label)
                self.pin(saves=[sv])
                with contextlib.redirect_stdout(io.StringIO()):
                    self.k.settle_save(str(self.doc), str(2 * n + 2), "a slip")
                live_text = self.doc.read_text()
                self.assertFalse(self.k.fenced(live_text.split("\n"))[-1])
                self.assertTrue(self.k.settled_exactly(sv, live_text))
                self.assertEqual(self.k.waiting_saves(self.pin(), live_text), [])
                self.commit("settled " + label)
                self.keel("sheep", "pull", self.doc, "--write")
                self.assertEqual((self.k.answers_of(self.doc.read_text())[0].get("D1") or "", self.pin()["saves"]), ("", []))

    def test_a_settled_save_holds_no_page(self):
        """A live exact settlement clears `waiting_saves`, including for an already-taken Save pinned on this host."""
        self.save(seq=1, D1="B")
        self.drain()
        self.assertEqual([w["seq"] for w in self.k.waiting_saves(self.pin(), self.doc.read_text())], [1])
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(str(self.doc), "1", "old")
        self.commit("settled 1")
        self.assertEqual(self.k.waiting_saves(self.pin(), self.doc.read_text()), [])
        # an old Save whose answer is already in git still waits on the pin until settled, and `settle_save` settles it
        self.commit("git took D2", "  ➤ Recommended: B\n  ➤ Answer:\n\n- **D3", "  ➤ Recommended: B\n  ➤ Answer:\n  A\n\n- **D3")
        self.save(seq=2, D2="A")
        self.drain()
        self.assertEqual([w["seq"] for w in self.k.waiting_saves(self.pin(), self.doc.read_text())], [2])
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(str(self.doc), "2", "already taken")
        self.commit("settled 2")
        self.assertEqual(self.k.waiting_saves(self.pin(), self.doc.read_text()), [])

    def test_an_approve_alone_holds_no_page(self):
        """An Approve without words never counts as waiting, and stays on the pin until its judge can run."""
        self.unseed_main()
        self.save(seq=1)
        Room.events[0]["data"].update(items={}, approve=True, seal="x")
        self.drain()
        self.assertEqual(self.k.waiting_saves(self.pin(), self.doc.read_text()), [])
        # unjudged (origin has no main yet): kept on the pin for its judge
        out = {}
        self.assertIn("an Approve waits in the pin, not judged:", self.unjudged_pull(out))
        self.assertTrue(out.get("approve_waits"))
        self.assertEqual([sv["seq"] for sv in self.pin()["saves"]], [1])
        # once judgeable (origin has main): the judge runs and consumes it
        self.seed_main()
        out = {}
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.sheep_pull(self.doc, write=True, out=out)
        self.assertEqual((self.pin()["saves"], [v for v, _ in out["approves"]]), ([], ["refused"]))

    def test_an_approve_with_words_says_what_holds_it(self):
        """An Approve carrying words counts as waiting; while unjudged, pull keeps both and names the missing prerequisite."""
        self.unseed_main()
        self.save(seq=1, D1="B")
        Room.events[0]["data"].update(approve=True, seal="x")
        self.drain()
        wait = self.k.waiting_saves(self.pin(), self.doc.read_text())
        self.assertEqual([sv["seq"] for sv in wait], [1])
        self.assertTrue(any(map(self.k.is_approve, wait)))
        # unjudged (no main on origin): neither words nor approval taken; names the missing prerequisite
        out = {}
        self.assertRegex(self.unjudged_pull(out), "an Approve with words waits in the pin, not judged:.*main")
        self.assertIn("main", out.get("approve_waits") or "")
        self.assertEqual((self.k.answers_of(self.doc.read_text())[0].get("D1") or "",
                          [sv["seq"] for sv in self.pin()["saves"]]), ("", [1]))
        # once the prerequisite is met: words are taken, Approve refused for accompanying words, nothing left waiting
        self.seed_main()
        out = {}
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.sheep_pull(self.doc, write=True, out=out)
        self.assertEqual((self.k.answers_of(self.doc.read_text())[0]["D1"],
                          self.pin()["saves"], self.k.waiting_saves(self.pin(), self.doc.read_text()),
                          [v for v, _ in out["approves"]]), ("B", [], [], ["refused"]))

    def test_settle_save_reads_pin_and_guards_other_legacy_lines(self):
        """`settle_save` resolves pinned Saves across restarts and pageless pins, refuses ambiguous seqs, and never closes
        an open fence below another Save's legacy settlement line."""
        # restarted room: pin holds old seq 1, old seq 7 and new seq 1; room only holds new seq 1
        old1 = {"seq": 1, "at": "2026-12-24T10:01:00Z", "space": "sp-1", "from": "sam",
                "data": {"sha": self.shown, "items": {"D1": "B"}, "comments": [], "feedback": "", "savedAt": "2026-12-24T10:01:00Z"}}
        old7 = {"seq": 7, "at": "2026-12-24T10:07:00Z", "space": "sp-1", "from": "sam",
                "data": {"sha": self.shown, "items": {"D2": "A"}, "comments": [], "feedback": "", "savedAt": "2026-12-24T10:07:00Z"}}
        new1 = {"seq": 1, "at": "2026-12-25T10:01:00Z", "space": "sp-1", "from": "sam",
                "data": {"sha": self.shown, "items": {"D3": "B"}, "comments": [], "feedback": "", "savedAt": "2026-12-25T10:01:00Z"}}
        Room.events = [{"seq": 1, "at": new1["at"], "name": "memo-save", "from": {"name": "sam"}, "data": new1["data"]}]
        self.pin(saves=[old1, old7, new1])
        with self.assertRaisesRegex(self.k.Stop, "matches 2 Saves.*2026-12-24T10:01:00Z.*2026-12-25T10:01:00Z.*settle docs/ds.md save:"):
            self.k.settle_save(str(self.doc), "1", "ambiguous")
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(str(self.doc), "7", "from pin")
        self.commit("settled 7")
        self.assertTrue(self.k.settled_exactly(old7, self.doc.read_text()))
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(str(self.doc), "2026-12-24T10:01:00Z", "exact stamp")
        self.commit("settled old 1")
        self.assertTrue(self.k.settled_exactly(old1, self.doc.read_text()))
        self.assertFalse(self.k.settled_exactly(new1, self.doc.read_text()))
        # with one of the two settled, the sequence number means the other; the gate names what a pull alone clears
        bare = dict(old7, seq=8, data=dict(old7["data"], savedAt=None))
        Room.events.append({"seq": 8, "at": bare["at"], "name": "memo-save", "from": {"name": "sam"}, "data": bare["data"]})
        why, _ = self.k.routed_check(self.key, self.doc.read_text(), "sp-1", pin=self.pin(), top=self.top, log=False)
        self.assertIn("[save:8] seq 8 (no savedAt: only the pull clears it)", why)
        self.assertIn("[save:1] 2026-12-25T10:01:00Z", why)
        before = self.doc.read_text()
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(str(self.doc), "1", "the one left")
        self.assertTrue(self.k.settled_exactly(new1, self.doc.read_text()))
        self.doc.write_text(before)
        # pageless held_only pin: settles from pin without a space or SPACESHEEP_KEY
        self.pin(space=None, let_go=["sp-0"], saves=[new1])
        with patch.dict(os.environ, {"SPACESHEEP_KEY": ""}), contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(str(self.doc), "1", "held only")
        self.commit("settled held_only")
        self.assertEqual(self.k.waiting_saves(self.pin(), self.doc.read_text()), [])
        # settling Save 2 must not close an open fence below Save 1's legacy settlement line
        self.doc.write_text(DOC + "\n**sam, 2026-12-24:** look:\n```\nx = 1\n\n> **Settled.** Save 2026-12-24T10:01:00Z: a slip\n")
        self.commit("legacy trapped")
        Room.events = []
        self.pin(space="sp-1", saves=[], events_after=0)
        self.save(seq=2, D2="A")
        self.drain()
        before = self.doc.read_text()
        with self.assertRaisesRegex(self.k.Stop, "inside an unclosed code fence.*close the fence above it"):
            self.k.settle_save(str(self.doc), "2", "also old")
        self.assertEqual(self.doc.read_text(), before)
        self.assertIsNotNone(self.k.unclosed_settled_line(old1, self.doc.read_text()))

    def test_settled_save_excluded_from_fold_and_lookout(self):
        """`fold_page_saves`, `lookout_events`, `lookout_gone`, `seeded_priorities` and `held_steps` honor settlements."""
        plan = "\n## Action plan\n\n- **S2 — Next** — Do it · session worker · after: D2 · status: not started\n"
        self.commit("plan", "---\n", plan + "\n---\n")
        self.save(seq=1, who="guest", D1="maybe later")
        self.save(seq=2, who="sam", D3="B")
        Room.events[-1]["data"]["priority"] = "high"
        self.drain()
        sv1, sv2 = self.pin()["saves"][:2]
        # before settlement, owner Save 2's priority applies in fold_page_saves and seeded_priorities
        pre, _, _, _ = self.k.fold_page_saves(self.top, "docs/ds.md", self.doc.read_text(), [sv2])
        self.assertEqual(self.k.doc_priority(pre.split("\n")), "high")
        with patch.object(self.k, "seed_save_rel", lambda *a, **kw: json.dumps({"rel": "docs/ds.md", "saves": [sv2], "applied": {}})):
            self.assertEqual(self.k.seeded_priorities(str(self.top), "HEAD", "docs/handoff/b.md"), {"docs/ds.md": "high"})
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(str(self.doc), "1", "slip")
        self.commit("settled 1")
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(str(self.doc), "2", "old priority")
        self.commit("settled 2")
        # lookout_events emits no save event for settled Saves whose boxes are still blank
        mcp = self.k.Mcp("k1", timeout=10)
        evs, _ = self.k.lookout_events({self.key: ["D1", "D2", "D3"]}, collections.defaultdict(dict, pending=[]),
                                       self.k.pins(), {self.name: self.top}, [mcp, 0], True, [], only={self.key})
        self.assertEqual([e for e in evs if e["kind"] == "save"], [])
        # a pending save event whose Saves were settled between passes is skipped cleanly, never carded
        stale_ev = {"doc": self.key, "kind": "save", "id": "save:%s:2" % self.pin()["space"][:8], "rel": "docs/ds.md",
                    "top": self.top, "branch": "claude/ds", "items": ["D3"], "seqs": [1, 2],
                    "view": (self.top, "refs/heads/claude/ds")}
        self.assertEqual(self.k.lookout_gone(stale_ev, "save", {"host": "h1"}, False),
                         {"action": "skipped", "why": "the doc settles it"})
        said = [(1, "refused", "the doc settles it"), (2, "refused", "the doc settles it")]
        self.assertEqual(self.outcomes(), said + said, "settle's own word, then the skip's")
        # nor is a live session hailed for it, or its Save pulled
        with patch.object(self.k, "run_where", lambda *a: ("here", "", None)), \
                patch.object(self.k, "resolve_session", lambda *a, **kw: ("idle", {"session_id": "s" * 8, "state": "idle"}, "x")), \
                patch.object(self.k, "sheep_pull", side_effect=AssertionError("pulled")), \
                patch.object(self.k, "lookout_take", side_effect=AssertionError("took")), \
                patch.object(self.k, "hail_session", side_effect=AssertionError("hailed")):
            got = self.k.lookout_act(dict(stale_ev, skip=None, sessions=[], view=None), "h1", {}, False)
        self.assertEqual((got["action"], got["why"]), ("skipped", "the doc settles it"))
        # held_steps judges the committed doc directly when every handed Save is live-settled, and still stops on refusal
        found, notes = self.k.held_steps(self.top, "HEAD", [("docs/ds.md", "S2")], handed={"docs/ds.md": ([sv2], {})})
        self.assertEqual((found, notes), ([], []))
        bad_sv = dict(sv2, seq=9, data=dict(sv2["data"], savedAt="2026-12-24T10:09:00Z", items={"D2": "- **D2 — dup**"}))
        _, bad_notes = self.k.held_steps(self.top, "HEAD", [("docs/ds.md", "S2")], handed={"docs/ds.md": ([bad_sv], {})})
        self.assertTrue(any("Save for docs/ds.md could not merge" in n for n in bad_notes), bad_notes)
        # fresh owner Save 3 beside settled Saves 1 & 2: settled Saves pollute neither event, fold, priority nor seed
        self.save(seq=3, who="sam", D2="A")
        self.drain()
        evs, _ = self.k.lookout_events({self.key: ["D1", "D2", "D3"]}, collections.defaultdict(dict, pending=[]),
                                       self.k.pins(), {self.name: self.top}, [mcp, 0], True, [], only={self.key})
        save_evs = [e for e in evs if e["kind"] == "save"]
        self.assertEqual((len(save_evs), save_evs[0]["items"], save_evs[0]["seqs"], save_evs[0]["saved_by"]),
                         (1, ["D2"], [3], ["sam"]))
        merged, rep, viewers, refused = self.k.fold_page_saves(self.top, "docs/ds.md", self.doc.read_text(), self.pin()["saves"])
        self.assertEqual((self.k.answers_of(merged)[0].get("D1") or "", self.k.answers_of(merged)[0]["D2"],
                          self.k.answers_of(merged)[0].get("D3") or "",
                          self.k.doc_priority(merged.split("\n")), viewers, refused), ("", "A", "", "normal", ["sam"], []))
        ev = dict(save_evs[0], view=(self.top, "refs/heads/claude/ds"))
        with patch.object(self.k, "held_branch", lambda *a: (None, False)), \
                patch.object(self.k, "lookout_week", lambda *a: None), \
                patch.object(self.k, "lookout_tool", lambda n: "/bin/true"):
            got = self.k.lookout_gone(ev, "save", {"host": "h1"}, True)
        self.assertEqual(got["action"], "would dispatch", got)
        # seeded_priorities ignores a settled owner Save's priority and fails closed when git show fails on an existing doc
        with patch.object(self.k, "seed_save_rel", lambda *a, **kw: json.dumps({"rel": "docs/ds.md", "saves": [sv2], "applied": {}})):
            self.assertEqual(self.k.seeded_priorities(str(self.top), "HEAD", "docs/handoff/b.md"), {})
            with patch.object(self.k, "git_bytes_text", lambda *a: None), \
                    self.assertRaisesRegex(self.k.Stop, "git show.*did not answer"):
                self.k.seeded_priorities(str(self.top), "HEAD", "docs/handoff/b.md")
        # ambiguous legacy settlement inside an unclosed fence holds fold_page_saves and lookout_gone, tried again each pass
        self.doc.write_text(self.doc.read_text().replace("\n> **Settled.**", "\n```\nx = 1\n\n> **Settled.**", 1))
        self.commit("unclosed legacy")
        with self.assertRaisesRegex(self.k.Stop, "unclosed code fence"):
            self.k.fold_page_saves(self.top, "docs/ds.md", self.doc.read_text(), self.pin()["saves"])
        got = self.k.lookout_gone(ev, "save", {"host": "h1"}, True)
        self.assertEqual(got["action"], self.k.GATED)
        self.assertRegex(got["card"], r"close the code fence above line \d+ of docs/ds.md, commit it and pull again")
        # the repair survives the lookout's cut on a long path and a millisecond stamp
        stamp, rel = "2026-12-24T10:01:00.000Z", "docs/keel-deploy-saves-2026-12-25.md"
        with self.assertRaises(self.k.Stop) as e:
            self.k.partition_settled([{"seq": 1, "data": {"savedAt": stamp}}], "```\n> **Settled.** Save %s: x" % stamp, rel)
        self.assertIn("close the code fence above line 2 of %s, commit it and pull again" % rel, str(e.exception)[:120])
        # and that doc's seeded word alone is left out, another's stands
        (self.top / "docs" / "other.md").write_text(DOC)
        self.commit("other")
        two = json.dumps({"rel": "docs/ds.md", "saves": [sv2], "applied": {}})
        other = {"docs/ds.md": ([sv1, sv2], {}), "docs/other.md": ([sv2], {})}
        with patch.object(self.k, "seed_save_rel", lambda *a, **kw: two), patch.object(self.k, "parse_handed_save", lambda raw: other), \
                patch.object(self.k, "saves_priority", lambda *a: "high"):   # other.md is younger than the Save's commit
            self.assertEqual(self.k.seeded_priorities(str(self.top), "HEAD", "docs/handoff/b.md"), {"docs/other.md": "high"})

    def test_a_carried_event_of_a_settled_save_is_skipped(self):
        """An event carried from an earlier pass is skipped on both roads once settled, before and after the written pull."""
        self.save(seq=5, D2="A")
        self.drain()
        evs, _ = self.k.lookout_events({self.key: ["D1", "D2", "D3"]}, collections.defaultdict(dict, pending=[]),
                                       self.k.pins(), {self.name: self.top}, [self.k.Mcp("k1", timeout=10), 0], True, [], only={self.key})
        ev = json.loads(json.dumps(self.k.pending_of([e for e in evs if e["kind"] == "save"][0], {})))
        ev = dict(ev, top=self.top, view=None)
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(str(self.doc), "5", "slip")
        self.commit("settled 5")
        for when in ("before", "after"):
            with self.subTest(when + " the pull"), patch.object(self.k, "run_where", lambda *a: ("here", "", None)), \
                    patch.object(self.k, "resolve_session", lambda *a, **kw: ("idle", {"session_id": "s" * 8, "state": "idle"}, "x")), \
                    patch.object(self.k, "hail_session", side_effect=AssertionError("hailed")):
                self.assertEqual(self.k.lookout_act(ev, "h1", {}, True)["action"], "skipped")
                self.assertEqual(self.k.lookout_gone(ev, "save", {"host": "h1"}, True)["action"], "skipped")
            self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual([sv["seq"] for sv in self.pin()["settled_saves"]], [5])

    def test_an_event_of_a_settled_and_a_live_save_is_heard(self):
        """A pull took the live one in and the hail was refused: the next pass still tells the session, or cards it."""
        self.save(seq=5, D2="A")
        self.save(seq=6, D1="B")
        self.drain()
        evs, _ = self.k.lookout_events({self.key: ["D1", "D2", "D3"]}, collections.defaultdict(dict, pending=[]),
                                       self.k.pins(), {self.name: self.top}, [self.k.Mcp("k1", timeout=10), 0], True, [], only={self.key})
        ev = [e for e in evs if e["kind"] == "save"][0]
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(str(self.doc), "5", "slip")
        self.commit("settled 5")
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual((self.k.answers_of(self.doc.read_text())[0]["D1"], self.pin()["saves"]), ("B", []))
        ev = dict(json.loads(json.dumps(self.k.pending_of(ev, {"plumb": "committed x (pushed)"}))), top=self.top, view=None)
        hailed = []
        with patch.object(self.k, "run_where", lambda *a: ("here", "", None)), \
                patch.object(self.k, "resolve_session", lambda *a, **kw: ("idle", {"session_id": "s" * 8, "state": "idle"}, "x")), \
                patch.object(self.k, "lookout_take", lambda *a, **kw: (None, None)), \
                patch.object(self.k, "hail_session", lambda rec, about, kind, *a, **kw: hailed.append(kind) or {"verdict": "delivered"}):
            self.assertEqual(self.k.lookout_act(ev, "h1", {}, False)["action"], "hailed")
        self.assertEqual(hailed, ["save"])
        self.assertNotEqual(self.k.lookout_gone(ev, "save", {"host": "h1"}, True)["action"], "skipped")

    def outcomes(self):
        """The board's notes of what became of each Save."""
        f = self.k.state_dir() / "page-saves.jsonl"
        return [(r["seq"], r["outcome"], r.get("why")) for r in map(json.loads, f.read_text().splitlines()) if "outcome" in r]

    def test_a_page_never_writes_a_settlement(self):
        """A settlement line in a guest's feedback, note or answer is quoted or indented: the Save it names still folds."""
        line = "> **Settled.** Save 2026-12-24T10:01:00Z: old"
        self.save(seq=1, D1="B")
        named = Room.events[0]
        for where in ("feedback", "note", "stray", "answer"):
            with self.subTest(where):
                self.doc.write_text(DOC)
                if git("status", "--porcelain", at=self.top):
                    self.commit("reset " + where)
                Room.events = []
                self.save(seq=2, who="guest", **({"D2": "A\n" + line} if where == "answer" else {}))
                data = Room.events[0]["data"]
                if where == "feedback":
                    data["feedback"] = "hello\n" + line
                elif where != "answer":
                    data["comments"] = [{"text": "hello\n" + line, "quote": "Typo here." if where == "note" else "gone"}]
                self.pin(events_after=0, saves=[])
                self.keel("sheep", "pull", self.doc, "--write")
                text = self.doc.read_text()
                self.assertIn("**Settled.** Save 2026-12-24T10:01:00Z: old", text)
                self.assertFalse(self.k.settled_exactly(named, text))
                self.pin(saves=[dict(named, space=self.pin()["space"])])
                self.keel("sheep", "pull", self.doc, "--write")
                self.assertEqual(self.k.answers_of(self.doc.read_text())[0]["D1"], "B")

    def gate(self, branch="claude/ds"):
        """The gate's refusal of the doc as it stands, for BRANCH: its own pin's, or a seed's, which has none."""
        key = self.key.replace("claude/ds", branch)
        return self.k.routed_check(key, self.doc.read_text(), self.pin()["space"], pin=self.k.pins().get(key), top=self.top, log=False)[0]

    def bare(self, seq, **data):
        """The owner's Save SEQ, sent with no `savedAt`."""
        self.save(seq=seq)
        Room.events[-1]["data"].update(savedAt=None, **data)

    def wait_with(self, rounds, idle, poll=10 ** 6):
        """(rc, words) of a wait in this process on a clock of its own, 30 s a round: ROUNDS acts before each drain, then the
        idle limit."""
        clock, acts, real = [1e9], list(rounds), self.k.drain_saves

        def drain(*a, **kw):
            if not acts:
                clock[0] += idle
            elif (act := acts.pop(0)):
                act()
            clock[0] += 30 if idle > 100 else 1
            return real(*a, **dict(kw, wait=0, path=None))
        with patch.object(time, "time", lambda: clock[0]), patch.object(time, "sleep", lambda s: None), \
                patch.object(self.k, "drain_saves", drain), contextlib.redirect_stdout(io.StringIO()) as said:
            rc = self.k.sheep_wait(self.doc, idle=idle, poll=poll, quiet=20)
        self.assertEqual(acts[:1] if rc == 0 and poll else [], [], said.getvalue())   # an idle end came at the idle limit
        return rc, said.getvalue()

    def test_two_saves_of_one_time(self):
        """A guest's Save that copies the owner's time never settles the owner's: the pull goes first."""
        self.save(seq=8, D1="B")
        self.save(seq=9, who="guest", D2="junk")
        Room.events[1]["data"]["savedAt"] = at = Room.events[0]["data"]["savedAt"]
        self.drain()
        before = self.doc.read_text()
        for which in ("9", "8", at):
            with self.subTest(which), self.assertRaisesRegex(self.k.Stop, "carry one time.*sheep pull docs/ds.md --write. first"):
                self.k.settle_save(str(self.doc), which, "junk")
        self.assertEqual(self.doc.read_text(), before)
        # an Approve alone of that time is no less the owner's
        Room.events[0]["data"].update(items={}, approve=True, seal="x")
        self.pin(events_after=0, saves=[])
        self.drain()
        with self.assertRaisesRegex(self.k.Stop, "carry one time"):
            self.k.settle_save(str(self.doc), "9", "junk")
        # still in the room alone, too
        self.pin(events_after=0, saves=[])
        with self.assertRaisesRegex(self.k.Stop, "carry one time"):
            self.k.settle_save(str(self.doc), "9", "junk")
        # a restarted room's numbers are below the old cursor: its Saves are newer than all the pin has seen
        Room.events[0]["data"].update(items={"D1": "B"}, approve=None)
        self.pin(events_after=50, events_at="2026-12-24T08:00:00Z")
        with self.assertRaisesRegex(self.k.Stop, "carry one time"):
            self.k.settle_save(str(self.doc), "9", "junk")
        # one Save sent twice is one, by either number
        Room.events = [Room.events[1], dict(Room.events[1], seq=10, at="2026-12-24T10:10:00Z")]
        self.pin(events_after=0, saves=[])
        self.drain()
        for which in ("9", at, "10"):
            self.doc.write_text(before)
            with contextlib.redirect_stdout(io.StringIO()):
                self.k.settle_save(str(self.doc), which, "junk")
        self.commit("settled")
        self.assertEqual(self.k.waiting_saves(self.pin(), self.doc.read_text()), [])

    def test_two_saves_of_one_time_after_the_pull(self):
        """With nothing left for a pull to take, one line settles both, by either's name: refused, or taken in and handled."""
        first = self.doc.read_text()
        for n, what in enumerate(("refused", "")):
            for which in range(3):
                with self.subTest(what=what, which=which):
                    a = 5 + 10 * n + 2 * which
                    for seq, who in ((a, "sam"), (a + 1, "guest")):
                        self.save(seq=seq, who=who, **({"D2": "- **D2 — dup %d**" % seq} if what else {}))
                        Room.events[-1]["data"].update(savedAt="2026-12-24T09:%02d:00Z" % a, feedback="" if what else "word %d" % seq)
                    with self.assertRaisesRegex(self.k.Stop, "carry one time"):   # still in the room, on no pin
                        self.k.settle_save(str(self.doc), str(a), "done")
                    self.keel("sheep", "pull", self.doc, "--write")
                    self.assertEqual((self.pin()["saves"], a in [sv["seq"] for sv in self.pin()["refused_saves"]]), ([], bool(what)))
                    if not what:
                        self.assertIn("word %d" % a, self.doc.read_text())
                        self.doc.write_text(first)
                        self.commit("handled %d" % a)
                    self.assertIn("[save:%d]" % (a + 1), self.gate())
                    with contextlib.redirect_stdout(io.StringIO()) as said:
                        self.k.settle_save(str(self.doc), (str(a), str(a + 1), "2026-12-24T09:%02d:00Z" % a)[which], "done")
                    self.assertIn("(%d, %d, of one time)" % (a, a + 1), said.getvalue())
                    self.commit("settled %d" % a)
                    self.assertEqual((self.gate(), self.gate("claude/new")), (None, None))
                    first = self.doc.read_text()

    def test_a_thread_settles_no_save(self):
        """A thread's reason in the form of a Save's own settlement is refused, nothing posted or written."""
        self.save(seq=1, D1="B")
        self.drain()
        at, before = Room.events[0]["data"]["savedAt"], self.doc.read_text()
        note = {"id": "c-1", "body": "why so?", "anchor_id": None, "created_at": "2026-12-24T10:09:00Z"}
        with patch.object(self.k, "sheep_comments", lambda *a, **kw: {"comments": [note]}), \
                patch.object(self.k, "post_mark", side_effect=["m-1"]) as post, contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(self.k.Stop, "would settle that Save too"):
                self.k.settle(str(self.doc), "c-1", "Save %s: said better there" % at)
            self.assertEqual((self.doc.read_text(), post.call_count), (before, 0))
            self.k.settle(str(self.doc), "c-1", "Save %s says it better" % at)
        self.assertEqual([sv["seq"] for sv in self.k.waiting_saves(self.pin(), self.doc.read_text())], [1])

    def test_a_bare_save_is_done_where_its_words_went(self):
        """One with no `savedAt` that a pull took in frees the branch that took it and a ref that holds the commit, no other."""
        git("checkout", "-q", "-b", "claude/two", at=self.top)
        self.doc.write_text(self.k.with_routed(self.doc.read_text(), "2026-12-24T09:00:00Z", self.pin()["space"], "claude/two"))
        git("commit", "-qam", "routed", at=self.top)
        git("checkout", "-q", "claude/ds", at=self.top)
        self.bare(3, items={"D1": "B"}, feedback="look here")
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual(self.pin()["bare_saves"][-1]["commit"], git("rev-parse", "HEAD", at=self.top))
        self.doc.write_text(DOC.replace("Answer:", "Answer: B", 1))
        self.commit("handled")
        seed = lambda ref: self.k.routed_line_cmd(self.top, ref, "claude/new-seed", "Build docs/ds.md.", check=True, dry=True)
        rc, out = seed("claude/two")
        self.assertEqual((rc, "[save:3] seq 3 (no savedAt: a pull on claude/ds took it in" in " ".join(out["refused"])), (3, True), out)
        self.assertNotIn("only the pull clears it", " ".join(out["refused"]))
        self.assertEqual((seed("claude/ds")[0], self.gate()), (0, None))
        # one that changes nothing went where the doc held its words already
        self.bare(4, items={"D1": "B"})
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual(self.pin()["bare_saves"][-1]["commit"], git("rev-parse", "HEAD", at=self.top))

    def test_a_bare_save_stays_done_after_the_landing(self):
        """`bare_saves` moves with the page to main's pin, so the branch's pin can be pruned."""
        git("branch", "-f", "main", at=self.top)
        self.bare(2, feedback="look here")
        self.keel("sheep", "pull", self.doc, "--write")
        self.doc.write_text(DOC.replace("Typo", "Word"))
        self.commit("handled")
        self.keel("sheep", self.doc)
        git("checkout", "-q", "main", at=self.top)
        git("merge", "-q", "--no-ff", "-m", "land", "claude/ds", at=self.top)
        git("push", "-q", "origin", "main", ":claude/ds", at=self.top)
        self.assertIn("landed from claude/ds", self.keel("sheep", self.doc).stderr)
        git("branch", "-qD", "claude/ds", at=self.top)
        f = T / "sheep" / "sheep.json"
        old = json.loads(f.read_text())
        old[self.key]["deployed"] = "2026-01-01T00:00:00+00:00"
        f.write_text(json.dumps(old))
        self.assertIn("dropped " + self.key, self.keel("sheep", "prune").stdout)
        self.key = self.key.replace("claude/ds", "main")
        self.assertEqual(([sv["seq"] for sv in self.pin()["bare_saves"]], self.gate("main")), ([2], None))

    def test_a_stamp_is_a_whole_time(self):
        """A viewer's `savedAt` that is no ISO time is no stamp: settling writes none of it. The pull clears such a Save."""
        owner = "2026-12-24T10:01:00Z"
        for at in (owner + ": x", "x: a\n> **Settled.** Save " + owner, owner + "\n", " " + owner, "2026-12-24"):
            with self.subTest(at):
                sv = {"seq": 2, "data": {"savedAt": at}}
                self.assertEqual(self.k.sent_stamp(sv), owner if at.strip() == owner else "")
        for at in (owner, "2026-12-24T10:01:00.123Z", "2026-12-24T10:01:00+01:00"):
            self.assertEqual(self.k.sent_stamp({"data": {"savedAt": at}}), at)
        self.save(seq=2, who="guest", D2="- **D2 — dup**")
        Room.events[0]["data"]["savedAt"] = "x: a\n> **Settled.** Save " + owner
        self.drain()
        before = self.doc.read_text()
        with self.assertRaisesRegex(self.k.Stop, "no savedAt"):
            self.k.settle_save(str(self.doc), "2", "slip")
        self.assertEqual(self.doc.read_text(), before)
        gate, seed = self.gate, lambda: self.gate("claude/new")
        self.assertIn("only the pull clears it", gate())
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual(([sv["seq"] for sv in self.pin()["refused_saves"]], gate()), ([2], None))
        # nor does it hold a seed's gate, which has no pin of its own, nor once ten more refusals push it off the list
        self.assertIsNone(seed())
        self.pin(refused_saves=[])
        self.assertEqual((gate(), seed()), (None, None))
        # one the pull took in is done with too, its words handled and gone since; one not pulled yet still holds
        self.save(seq=3, who="guest")
        Room.events[-1]["data"].update(savedAt=None, feedback="look here")
        self.assertIn("[save:3]", gate())
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertIn("look here", self.doc.read_text())
        self.doc.write_text(before)
        self.commit("handled")
        self.assertEqual((gate(), seed()), (None, None))

    def test_a_wait_sleeps_on_past_a_settled_save(self):
        """`sheep wait` is no alarm for a Save the doc settles; a new one still wakes it."""
        self.save(seq=3, D1="B")
        self.drain()
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(str(self.doc), "3", "slip")
        self.commit("settled 3")
        self.assertIn("nothing on the page", self.keel("sheep", "wait", self.doc, "--idle", "2").stdout)
        self.assertEqual([sv["seq"] for sv in self.pin()["saves"]], [3])
        # a doc away for a moment (a rebase) ends no wait, and a settled Save is no reason to listen beside the watch
        away = self.doc.with_suffix(".away")
        rc, said = self.wait_with([lambda: self.doc.rename(away), None, lambda: away.rename(self.doc), None], idle=30)
        self.assertEqual((rc, "nothing on the page" in said), (0, True), said)
        # one that stays away (a rename) while the owner saves wakes the session, the Save named and kept
        self.save(seq=5, D3="B")
        rc, said = self.wait_with([lambda: self.doc.rename(away)] + [None] * 8, idle=600)
        self.assertEqual((rc, "docs/ds.md does not read, and a Save (5) still waits in the pin" in said), (1, True), said)
        for words in ("sheep pull %s --write` takes it once the doc is back" % self.doc, "sheep <new path>`, then pull there with --write"):
            self.assertIn(words, said)
        away.rename(self.doc)
        Room.events.pop()
        self.pin(saves=self.pin()["saves"][:1], events_after=3)
        with patch.object(self.k, "watch_reads", lambda p: {"ts": 1}), patch.object(self.k, "run_where", lambda *a: ("here", "", None)), \
                contextlib.redirect_stdout(io.StringIO()) as said:
            self.k.sheep_wait(self.doc, idle=2)
        self.assertIn("no wait is needed", said.getvalue())
        self.save(seq=4, D2="A")
        self.assertIn("taking it in", self.keel("sheep", "wait", self.doc, "--idle", "20").stdout)
        now = self.k.answers_of(self.doc.read_text())[0]
        self.assertEqual((now.get("D1") or "", now["D2"], self.pin()["saves"]), ("", "A", []))

    def test_a_wait_whose_doc_is_away(self):
        """Past WAIT_AWAY only a Save the doc did not settle ends the wait: a settled one and an Approve wait to the idle limit."""
        away = self.doc.with_suffix(".away")
        gone = lambda: self.doc.rename(away)
        self.save(seq=7, D1="B")
        self.drain()
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(str(self.doc), "7", "slip")
        self.commit("settled 7")
        rc, said = self.wait_with([gone] + [None] * 8, idle=6600)
        self.assertEqual((rc, "nothing on the page" in said, "does not read" in said), (0, True, False), said)
        away.rename(self.doc)
        self.save(seq=8)
        Room.events[-1]["data"].update(approve=True, seal="x")
        with patch.object(self.k, "approve_ground", side_effect=self.k.Stop("origin does not answer")):
            rc, said = self.wait_with([gone] + [None] * 8, idle=6600)
        self.assertEqual((rc, "docs/ds.md does not read, and an Approve still waits in the pin" in said), (0, True), said)
        away.rename(self.doc)
        # a comment beside the Save: its thread is shown, then the Save is named
        self.pin(saves=[])
        notes = []

        def both():
            gone()
            self.save(seq=9, D3="B")
            notes.append({"id": "c-1", "body": "why so?", "anchor_id": None, "created_at": "2026-12-24T10:09:00Z"})
        with patch.object(self.k, "sheep_comments", lambda *a, **kw: {"comments": list(notes)}):
            rc, said = self.wait_with([both] + [None] * 8, idle=6600, poll=0)
        self.assertEqual((rc, said.count("why so?"), "a Save (9) still waits in the pin" in said), (1, 1, True), said)
        self.assertEqual((list(self.pin()["woke"]["words"]), [sv["seq"] for sv in self.pin()["saves"]]), (["c-1"], [9]))
        # the doc back by the time the comments are shown: the Save is named, and nothing says the doc does not read
        self.pin(woke=None)
        away.rename(self.doc)
        notes.clear()
        Room.events, reads = [], []

        def read(*a, **kw):
            if notes and len(reads) < 9:
                reads.append(1)
                if len(reads) == 2:
                    away.rename(self.doc)
            return {"comments": list(notes)}
        with patch.object(self.k, "sheep_comments", read):
            self.pin(saves=[], events_after=0, events_at="")
            rc, said = self.wait_with([both] + [None] * 8, idle=6600, poll=0)
        self.assertEqual((rc, said.count("why so?"), "a Save (9) still waits in the pin" in said, "does not read" in said), (0, 1, True, False), said)


if __name__ == "__main__":
    unittest.main()
