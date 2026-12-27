"""The strict reads' cases (keel-deploy-saves S12), run by deploy_saves.sh: the real keel, as a command and loaded, against
a stand-in CLI and MCP server that share one served page and one room."""
import contextlib
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import threading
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


if __name__ == "__main__":
    unittest.main()
