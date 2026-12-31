"""Strict-read, settlement, page-loss, receipt and publication-guard cases (keel-deploy-saves S12–S16), run by deploy_saves.sh: the real keel, as a command
and loaded, against a stand-in CLI and MCP server that share one served page and one room."""
import collections
import contextlib
import html
import http.client
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import threading
import time
import unittest
import urllib.request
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
if a[0] == "deploy" and os.path.exists(t + "/busy"):
    sys.exit("✗ the server is busy")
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
    events, odd, posts, threads = [], None, [], []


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
        elif name == "create_version" and (T / "busy").exists():
            bad = "the server is busy"
        elif name == "list_comments":
            out = {"comments": Room.threads}
        elif name == "create_version":
            page = (T / "page.html").read_text()
            for r in args["replacements"]:
                page = page.replace(r["old_string"], r["new_string"], 1)
            (T / "page.html").write_text(page)
            with open(T / "sent", "a") as f:
                f.write("mcp\n")
            out = {"ok": True, "outcome": "saved", "version": {"id": "m%d" % len(Room.posts)}}
        res = {"content": [{"type": "text", "text": bad or json.dumps(out)}], "isError": bool(bad)}
        self.reply(200, json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": res}))


def git(*a, at=None):
    return subprocess.run(["git", "-C", str(at), *a], check=True, capture_output=True, text=True).stdout.strip()


class DeploySaves(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        if os.environ.get("DEPLOY_SAVES_MEMORY") == "1":
            # Exercise the same handler and serialized bodies where a vendor sandbox refuses socket(). CLI calls
            # load a fresh Keel in this process; ordinary runs retain the real subprocess and loopback coverage.
            import urllib.request
            def opened(_, req, data=None, timeout=None):
                if not req.full_url.startswith("http://127.0.0.1:1/"):
                    raise AssertionError("unexpected test URL: " + req.full_url)
                handler, response = Server.__new__(Server), io.BytesIO()
                body = req.data if req.data is not None else (data or b"")
                handler.path, handler.rfile = req.selector, io.BytesIO(body)
                handler.headers = {"Content-Length": str(len(body))}
                def reply(code, body, ctype="application/json"):
                    response.write(body.encode())
                    response.headers, response.status = {"Content-Type": ctype}, code
                handler.reply = reply
                call = handler.do_POST if req.get_method() == "POST" else handler.do_GET
                if isinstance(timeout, (int, float)):
                    err = []
                    def run():
                        try:
                            call()
                        except BaseException as e:
                            err.append(e)
                    th = threading.Thread(target=run, daemon=True)
                    th.start()
                    th.join(timeout)
                    if th.is_alive():
                        raise TimeoutError("timed out")
                    if err:
                        raise err[0]
                else:
                    call()
                response.seek(0)
                if response.status >= 400:
                    import urllib.error
                    raise urllib.error.HTTPError(req.full_url, response.status, "fixture", response.headers, response)
                return response
            cls.transport = patch.object(urllib.request.OpenerDirector, "open", opened)
            cls.transport.start()
            cls.addClassCleanup(cls.transport.stop)
            at = "http://127.0.0.1:1"
        else:
            server = ThreadingHTTPServer(("127.0.0.1", 0), Server)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            cls.addClassCleanup(server.server_close)
            cls.addClassCleanup(server.shutdown)
            at = "http://127.0.0.1:%d" % server.server_address[1]
        (T / "spacesheep").write_text(CLI)
        (T / "spacesheep").chmod(0o755)
        os.environ.update(MEMO_SHEEP_BIN=str(T / "spacesheep"), MEMO_SHEEP_MCP=at + "/mcp", MEMO_SHEEP_APP=at, SPACESHEEP_KEY="k1")
        ld = importlib.machinery.SourceFileLoader("keel_deploy_saves", str(KEEL))
        cls.k = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
        ld.exec_module(cls.k)

    def setUp(self):
        """A page of its own, up and current, on a pushed claude/* branch in a folder with a space in its name."""
        Room.events, Room.odd, Room.threads = [], None, []
        for f in [T / "sent", T / "sheep" / "sheep.json", T / "busy", *T.glob("lost-*")]:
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
        if os.environ.get("DEPLOY_SAVES_MEMORY") == "1":
            before = Path.cwd()
            try:
                os.chdir(self.top)
                with patch.dict(os.environ, env or {}), contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                    ld = importlib.machinery.SourceFileLoader("keel_memory", str(KEEL))
                    fresh = importlib.util.module_from_spec(importlib.util.spec_from_loader(ld.name, ld))
                    ld.exec_module(fresh)
                    code = fresh.main(list(map(str, a)))
                r = subprocess.CompletedProcess(a, code, out.getvalue(), err.getvalue())
            finally:
                os.chdir(before)
        else:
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

    def settlement(self, sv, why="handled"):
        return "> **Settled.** Save %s: [event %s] %s" % (self.k.sent_stamp(sv), self.k.source_save_id(sv, self.pin().get("space")), why)

    def save(self, seq=1, who="sam", **items):
        at = "2026-12-24T10:%02d:00Z" % seq
        Room.events = Room.events + [{"seq": seq, "at": at, "name": "memo-save", "from": {"name": who},
                                      "data": {"sha": self.shown, "items": items, "comments": [], "feedback": "", "savedAt": at}}]

    def beat(self, seq, name):
        Room.events = Room.events + [{"seq": seq, "at": "2026-12-24T10:%02d:00Z" % seq, "name": name, "from": {"name": "sam", "seed": "s1"},
                                      "data": {"sha": self.shown}}]

    def test_repair_advanced_pin_notes_only(self):
        """An old peer consumed the whole Save; one strict repair takes every missing slot, and nothing else."""
        self.save(D1="B")
        Room.events[0]["data"].update(priority="high", approve=True, seal="stale", feedback="unhandled box",
                                       comments=[{"at": 900, "quote": "gone", "row": "A", "text": "yes\nkeep the tail"},
                                                 {"at": 900, "quote": "gone", "row": "z", "text": "yes"}])
        self.drain()
        self.pin(saves=[])
        self.commit("old peer left a labelled note", "## Open feedback\n", "## Open feedback\n\n**Sam, 2026-12-24:** (row “A”) yes\n")
        before, pin, head = self.doc.read_text(), self.pin(), git("rev-parse", "HEAD", at=self.top)
        self.assertIn("would repair 2 missing notes", self.keel("sheep", "pull", self.doc).stdout)
        self.assertEqual((self.doc.read_text(), self.pin(), git("rev-parse", "HEAD", at=self.top)), (before, pin, head))
        out = {}
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.sheep_pull(self.doc, write=True, out=out)
        text = self.doc.read_text()
        self.assertEqual((out["repaired"], out["taken"], out["refused"], self.pin()["saves"]), (2, [], [], []))
        self.assertEqual((self.k.answers_of(text)[0]["D1"], self.k.doc_priority(text.split("\n")), self.k.approval_of(text)), ("", "normal", None))
        self.assertNotIn("unhandled box", text)
        self.assertEqual((len(self.k.note_receipts(text)[0]), self.pin().get("receipt")), (2, pin.get("receipt")))
        self.assertIn("Saved-By: sam", git("log", "-1", "--format=%B", at=self.top))
        self.assertIn("[save:1]", self.gate())   # the other fields remain owed
        fixed = git("rev-parse", "HEAD", at=self.top)
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual((self.doc.read_text(), git("rev-parse", "HEAD", at=self.top)), (text, fixed))
        # Deleting one marker repairs just that slot; cutting its paragraph later repairs it again.
        first = self.k.note_receipts(text)[0][0]
        lines = text.split("\n")
        del lines[first[1]]
        self.doc.write_text("\n".join(lines))
        self.commit("hand deleted marker")
        self.assertIn("repairing 1 missing note", self.keel("sheep", "pull", self.doc, "--write").stdout)
        self.commit("hand cut tail", "│ keep the tail", "│ edited tail")
        self.assertIn("repairing 1 missing note", self.keel("sheep", "pull", self.doc, "--write").stdout)
        self.assertIn("│ edited tail", self.doc.read_text())

    def test_repair_snapshot_and_room_reads(self):
        """No malformed page, bound, restart or race can turn an advanced cursor into repair permission."""
        self.save()
        Room.events[0]["data"]["comments"] = [{"text": "owed"}]
        self.drain()
        self.pin(saves=[])
        before = self.doc.read_text()
        for bad in ({"events": []}, {"events": [Room.events[0]], "next_after": 1}):
            # The drain's empty read succeeds; the repair sees a broken or non-progressing old page.
            calls = []
            Room.odd = lambda args, out, bad=bad: bad if calls.append(args) or len(calls) > 1 else out
            self.assertIn("not checked: spacesheep", self.keel("sheep", "pull", self.doc, "--write").stdout)
            self.assertEqual(self.doc.read_text(), before)
        Room.odd = None
        snap = self.pin()
        for field, value in (("at", "2026-12-25T10:01:00Z"), ("data", {"comments": [{"text": "new room"}]})):
            changed = dict(Room.events[0], **{field: value})
            class Read:
                def call(_, name, args):
                    evs = [changed] if args["after"] < 1 else []
                    return {"events": evs, "next_after": 1}
            with self.assertRaisesRegex(self.k.Stop, "fresh drain"):
                self.k.room_saves(Read(), self.pin()["space"], snapshot=snap)
        class Forever:
            def call(_, name, args):
                evs = [{"seq": i, "name": "other"} for i in range(args["after"] + 1, args["after"] + 3)]
                return {"events": evs, "next_after": evs[-1]["seq"]}
        with self.assertRaisesRegex(self.k.Stop, "truncated"):
            self.k.room_saves(Forever(), "sp-1")
        # A Save arriving after the frozen drain is not repaired; the next ordinary pull drains it.
        self.save(seq=2, D2="A")
        with self.assertRaisesRegex(self.k.Stop, "fresh drain"):
            self.k.room_saves(self.k.Mcp("k1"), self.pin()["space"], snapshot=snap)
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual(self.k.answers_of(self.doc.read_text())[0]["D2"], "A")

    def test_repair_rejects_missing_interior_events(self):
        self.save()
        self.beat(2, "memo-read")
        self.save(seq=3)
        for e in (Room.events[0], Room.events[2]):
            e["data"]["comments"] = [{"text": "retained note %d" % e["seq"]}]
        self.drain()
        self.pin(saves=[])
        first, _, last = Room.events
        before, head, pin = self.doc.read_text(), git("rev-parse", "HEAD", at=self.top), self.pin()
        for pages in (([first, last], [last], []), ([first], [first, last], [last], []),
                      ([first], [first], [last], [last], [])):
            replies = [{"events": page, "next_after": page[-1]["seq"] if page else 3} for page in pages]
            class Read:
                def call(_, name, args):
                    return next(replies_)
            replies_ = iter(replies)
            with self.subTest(pages=pages), self.assertRaisesRegex(self.k.Stop, "fresh drain"):
                self.k.room_saves(Read(), pin["space"], snapshot=pin)
            for write in (False, True):
                replies_ = iter([{"events": [], "next_after": 3}] + replies)
                Room.odd = lambda args, out: next(replies_)
                self.assertIn("fresh drain", self.keel("sheep", "pull", self.doc, *(["--write"] if write else [])).stdout)
                self.assertEqual((self.doc.read_text(), git("rev-parse", "HEAD", at=self.top), {k: self.pin().get(k) for k in pin}), (before, head, pin))
        Room.odd = None
        self.assertIn("repairing 2 missing notes", self.keel("sheep", "pull", self.doc, "--write").stdout)

    def test_repair_validates_an_overlap_only_pages_cursor(self):
        self.save()
        Room.events[0]["data"]["comments"] = [{"text": "retained note"}]
        self.drain()
        self.pin(saves=[])
        event, pin = Room.events[0], self.pin()
        pages = [{"events": [event], "next_after": n} for n in (1, 999)] + [{"events": [], "next_after": 1}]
        class Read:
            def call(_, name, args):
                return next(replies)
        replies = iter(pages)
        with self.assertRaisesRegex(self.k.Stop, "fresh drain"):
            self.k.room_saves(Read(), pin["space"], snapshot=pin)
        before, head = self.doc.read_text(), git("rev-parse", "HEAD", at=self.top)
        for write in (False, True):
            replies = iter([{"events": [], "next_after": 1}] + pages)
            Room.odd = lambda args, out: next(replies)
            self.assertIn("fresh drain", self.keel("sheep", "pull", self.doc, *(["--write"] if write else [])).stdout)
            self.assertEqual((self.doc.read_text(), git("rev-parse", "HEAD", at=self.top), {k: self.pin().get(k) for k in pin}), (before, head, pin))
        replies = iter([dict(page, next_after=1) for page in pages])
        self.assertEqual([sv["seq"] for sv in self.k.room_saves(Read(), pin["space"], snapshot=pin)], [1])

    def test_an_unnamed_event_is_never_repaired(self):
        """No receipt can prove a note whose event has no identity: the pull that drains it writes it once, no repair does."""
        self.save()
        Room.events[0].pop("at")
        Room.events[0]["data"]["comments"] = [{"text": "unnamed note"}]
        for _ in range(3):
            self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual(self.doc.read_text().count("unnamed note"), 1)
        self.commit("the owner took it out", "unnamed note", "gone")
        for refused in ([], [dict(self.k.room_save(Room.events[0], self.pin()["space"]), why="refused")]):
            self.pin(refused_saves=refused)
            self.assertIn("its event cannot be named", self.keel("sheep", "pull", self.doc, "--write").stdout)
            self.assertNotIn("unnamed note", self.doc.read_text())

    def test_an_uncertain_repair_read_leaves_the_pull_whole(self):
        """The repair's read is its own: a heartbeat behind the drain, or an emptied room, holds back no answer."""
        self.save(D1="B")
        real = self.k.room_saves

        def late(*a, **kw):
            self.beat(2, "memo-read")
            return real(*a, **kw)
        with patch.object(self.k, "room_saves", late), contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(self.k.sheep_pull(self.doc, write=True), 0)
        self.assertIn("notes behind the cursor not checked", said.getvalue())
        self.assertEqual((self.k.answers_of(self.doc.read_text())[0]["D1"], self.pin()["saves"]), ("B", []))
        self.save(seq=3, D3="A")

        def cut(*a, **kw):
            raise http.client.IncompleteRead(b"half")
        reads = []

        def third(req, *a, _open=urllib.request.urlopen, **kw):   # the drain reads twice; the repair's own read is cut
            reads.append(b'"live_events"' in (req.data or b""))
            got = _open(req, *a, **kw)
            if reads[-1] and sum(reads) == 3:
                got.read = cut
            return got
        with patch("urllib.request.urlopen", third), contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertEqual(self.k.sheep_pull(self.doc, write=True), 0)
        self.assertIn("not checked: spacesheep MCP unreachable", said.getvalue())
        self.assertEqual((self.k.answers_of(self.doc.read_text())[0]["D3"], self.pin()["saves"]), ("A", []))
        self.save(seq=4, D2="A")
        self.drain()
        Room.events = []
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual((self.k.answers_of(self.doc.read_text())[0]["D2"], self.pin()["saves"]), ("A", []))

    def test_a_tail_an_older_keel_left_behind(self):
        """That keel moves the cursor and its time alone, so the time judges; a tail of the cursor's own event still counts."""
        self.save()
        Room.events[0]["data"]["comments"] = [{"text": "behind the cursor"}]
        self.drain()
        old = self.pin()["events_tail"]
        self.beat(2, "memo-read")
        self.drain()
        self.pin(saves=[], events_tail=old)
        self.assertIn("repairing 1 missing note", self.keel("sheep", "pull", self.doc, "--write").stdout)
        self.assertEqual(self.pin()["events_tail"], old)

    def test_a_viewers_odd_event_and_note(self):
        """An event no file can hold stops no drain, and a retained note of a shape never seen ends its own repair alone."""
        self.save(who="guest")
        Room.events[0]["data"]["comments"] = [{"text": "x", "quote": 5}]
        self.drain()
        self.pin(saves=[])
        self.beat(2, "memo-read")
        Room.events[1]["data"]["sha"] = "\ud83d"
        self.save(seq=3, D1="B")
        self.beat(4, "memo-read")
        Room.events[3]["data"]["sha"] = "\ud83d"
        said = self.keel("sheep", "pull", self.doc, "--write").stdout
        self.assertRegex(said, r"repair refused save 1: AttributeError: .*retained words: .*repair-notes\.")
        self.assertEqual((self.k.answers_of(self.doc.read_text())[0]["D1"], self.pin()["events_after"]), ("B", 4))

    def test_a_repair_alone_redraws_the_page_and_wakes_the_park(self):
        """The commit is on GitHub, so this pull shows it; a wait says there is nothing to act on."""
        self.save()
        Room.events[0]["data"]["comments"] = [{"text": "shown again"}]
        self.drain()
        self.pin(saves=[])
        with patch.object(self.k, "wake_answer_park", return_value=None) as wake, contextlib.redirect_stdout(io.StringIO()) as said:
            self.k.sheep_pull(self.doc, write=True)
        head = git("rev-parse", "HEAD", at=self.top)
        self.assertTrue(wake.called)
        self.assertIn("committed %s" % head[:7], said.getvalue())
        self.assertEqual((self.pin()["sha"], self.pin().get("receipt")), (head, None))
        self.commit("cut again", "shown again", "cut")
        self.save(seq=2)
        Room.events[-1]["data"].update(approve=True, seal="stale")
        rc, said = self.wait_with([], 60)
        self.assertEqual(rc, 0, said)
        self.assertIn("repairing 1 missing note", said)
        self.assertNotIn("act on the answers", said)

    def test_a_repair_says_nothing_of_a_save_with_nothing_missing(self):
        """A Team refusal or an old one is named only where a note is missing; a settlement below an open fence holds it."""
        self.save(who="guest", D1="B")
        self.drain()
        refused = dict(self.pin()["saves"][0], why="no such option")
        self.pin(saves=[], refused_saves=[refused])
        self.assertNotIn("repair refused", self.keel("sheep", "pull", self.doc, "--write").stdout)
        self.pin(refused_saves=[])
        with patch.object(self.k, "team_read", return_value=True), contextlib.redirect_stdout(io.StringIO()) as said:
            self.k.sheep_pull(self.doc, write=True)
        self.assertNotIn("repair refused", said.getvalue())
        self.save(seq=2)
        Room.events[-1]["data"]["comments"] = [{"text": "set aside"}]
        self.drain()
        sv = self.pin()["saves"][0]
        self.pin(saves=[])
        self.commit("fenced settlement", "## Open feedback\n", "## Open feedback\n\n```\n\n" + self.settlement(sv) + "\n")
        self.assertIn("close the code fence above line", self.keel("sheep", "pull", self.doc, "--write").stdout)
        self.assertNotIn("set aside", self.doc.read_text())

    def test_a_repair_moves_no_fresh_note(self):
        """The lines a repair puts in stand above this pull's own words, which keep the line they were made on."""
        for gap in (2, 4, 6):
            with self.subTest(gap):
                Room.events = []
                body = "# A list\n\nTypo here.\n\n- check it\n" + "- other\n" * (gap - 1) + "- check it\n\n## Open feedback\n"
                self.doc.write_text(body)
                self.commit("a repeated line, %d apart" % gap)
                self.save(seq=1)
                Room.events[0]["data"]["comments"] = [{"text": "old word", "quote": "Typo here.", "at": 2}]
                self.pin(events_after=0, saves=[])
                self.drain()
                self.pin(saves=[])
                self.save(seq=2)
                Room.events[1]["data"]["comments"] = [{"text": "fresh word", "quote": "- check it", "at": 4 + gap}]
                self.assertIn("repairing 1 missing note", self.keel("sheep", "pull", self.doc, "--write").stdout)
                text = self.doc.read_text()
                self.assertLess(text.rindex("- check it"), text.index("fresh word"))
                self.assertLess(text.index("fresh word"), text.index("## Open feedback"))
                self.assertLess(text.index("old word"), text.index("- check it"))
                self.assertEqual(len(self.k.note_receipts(text)[0]), 2)

    def test_an_old_line_git_does_not_answer_for(self):
        """No answer is no proof either way: the Save waits in the pin. With one, a wait listens on; a viewer's `sha` that is
        no commit reaches no git command."""
        self.save(D1="B")
        self.drain()
        space, sv = self.pin()["space"], self.pin()["saves"][0]
        line = self.k.SETTLED_SAVE + self.k.sent_stamp(sv) + ": old disposition"
        self.doc.write_text(self.k.with_routed(DOC + "\n" + line + "\n", "2026-12-24T09:00:00Z", space, "claude/ds"))
        self.commit("settled before events were named")
        rc, said = self.wait_with([], 60)
        self.assertIn("nothing on the page", said)
        real = self.k.git

        def slow(top, *args, **kw):
            if any(str(a).startswith("-S" + self.k.SETTLED_SAVE) for a in args):
                raise subprocess.TimeoutExpired("git", 5)
            return real(top, *args, **kw)
        with patch.object(self.k, "git", slow), contextlib.redirect_stdout(io.StringIO()) as said:
            self.k.sheep_pull(self.doc, write=True)
        self.assertIn("git did not answer", said.getvalue())
        self.assertEqual((self.k.answers_of(self.doc.read_text())[0].get("D1") or "", self.pin()["saves"]), ("", [sv]))
        asked = []
        with patch.object(self.k, "git", lambda top, *args, **kw: asked.append(args) or real(top, *args, **kw)):
            odd = dict(sv, data=dict(sv["data"], sha="--output=x"))
            self.assertFalse(self.k.settled_exactly(self.k.settlement_saves([odd], self.doc.read_text(), space, self.top, "docs/ds.md")[0], line))
            self.assertIsNone(self.k.answer_at(self.top, "docs/ds.md", "--output=x", "D1"))
        self.assertFalse([a for a in asked if any("--output" in str(w) for w in a)])
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual((self.k.answers_of(self.doc.read_text())[0].get("D1") or "", self.pin()["saves"]), ("", []))

    def test_a_save_with_no_event_name_can_be_settled(self):
        """Its line says so, and settles no named event of that time."""
        self.save(seq=4)
        Room.events[0].pop("at")
        Room.events[0]["data"]["comments"] = [{"text": "unnamed"}]
        self.drain()
        sv = self.pin()["saves"][0]
        self.assertIn("[save:4]", self.gate())
        self.keel("settle", self.doc, "save:4", "--why", "set aside")
        self.commit("settled an unnamed event")
        text = self.doc.read_text()
        self.assertIn("Save %s: [event none] set aside" % self.k.sent_stamp(sv), text)
        self.assertIsNone(self.gate())
        self.assertFalse(self.k.settled_exactly(dict(sv, at="2026-12-24T10:04:00Z"), text))
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual((self.pin()["saves"], self.doc.read_text()), ([], text))

    def test_a_provable_old_line_ends_a_save_on_main(self):
        self.save(D1="B")
        self.drain()
        space, sv = self.pin()["space"], self.pin()["saves"][0]
        line = self.k.SETTLED_SAVE + self.k.sent_stamp(sv) + ": old disposition"
        self.assertFalse(self.k.saves_on_main(self.top, "claude/ds", "docs/ds.md", [sv]))
        self.doc.write_text(self.k.with_routed(DOC + "\n" + line + "\n", "2026-12-24T09:00:00Z", space, "claude/ds"))
        self.commit("settled before events were named")
        git("push", "-q", "origin", "HEAD:main", at=self.top)
        git("fetch", "-q", "origin", at=self.top)
        self.assertTrue(self.k.saves_on_main(self.top, "claude/ds", "docs/ds.md", [sv]))

    def test_unencodable_identity_does_not_abort_other_saves(self):
        self.save()
        Room.events[0]["data"].update(sha="\ud800", comments=[{"text": "unidentified note"}])
        self.save(seq=2)
        Room.events[1]["data"]["comments"] = [{"text": "later valid note"}]
        space = self.pin()["space"]
        bad, good = [self.k.room_save(e, space) for e in Room.events]
        self.assertEqual(self.k.note_keys(bad), [])
        self.assertIsNone(self.k.source_save_id(bad))
        self.assertFalse(self.k.settled_exactly(bad, DOC))
        legacy = DOC + "\n" + self.k.SETTLED_SAVE + self.k.sent_stamp(bad) + ": no identity proof\n"
        for text in ("", legacy):
            known = self.k.settlement_saves([bad, good], text, space, self.top, "docs/ds.md")
            self.assertFalse(any(self.k.settled_exactly(sv, text) for sv in known))
        self.assertIn("[save:1]", self.gate())
        self.pin(space=None, old_space=space, saves=[bad, good])
        self.keel("sheep", "pull", self.doc, "--write")
        text = self.doc.read_text()
        self.assertIn("unidentified note", text)
        self.assertIn("later valid note", text)
        self.assertEqual((self.pin()["saves"], len(self.k.note_receipts(text)[0])), ([], 1))

    def test_lost_page_legacy_settlement_uses_selected_history(self):
        self.save(D1="B")
        self.drain()
        space, original = self.pin()["space"], self.pin()["saves"][0]
        legacy = self.k.SETTLED_SAVE + self.k.sent_stamp(original) + ": old disposition"
        self.doc.write_text(self.k.with_routed(DOC + "\n" + legacy + "\n", "2026-12-24T09:00:00Z", space, "claude/ds"))
        self.commit("legacy settlement source")
        selected, text = git("rev-parse", "HEAD", at=self.top), self.doc.read_text()
        self.pin(space=None, old_space=space)
        before = self.pin()
        self.assertEqual(self.k.partition_settled([original], text, "docs/ds.md", space=space, top=self.top)[0], [])
        self.assertIsNone(self.k.line_lost_hold(self.k.line_plan(self.doc), None))
        self.k.hold_lost(self.key, before, self.doc, None, selected, text, self.top)
        self.assertEqual(self.pin(), before)
        git("checkout", "-q", "main", at=self.top)
        self.assertEqual(self.k.waiting_saves(before, text, self.top, "docs/ds.md", ref=selected), [])
        unbound = {k: v for k, v in original.items() if k != "space"}
        self.assertEqual(self.k.waiting_saves(dict(before, saves=[unbound]), text, self.top, "docs/ds.md", ref=selected), [])
        self.assertEqual(self.k.waiting_saves(before, text, self.top, "docs/ds.md"), [original])
        with patch.object(self.k, "git", side_effect=subprocess.TimeoutExpired("git", 1)):
            self.assertEqual(self.k.waiting_saves(before, text, self.top, "docs/ds.md", ref=selected), [original])
        collision = dict(original, seq=2)
        self.assertEqual(len(self.k.waiting_saves(dict(before, saves=[original, collision]), text, self.top, "docs/ds.md", ref=selected)), 2)
        foreign = dict(original, space="another-room")
        self.assertEqual(self.k.waiting_saves(dict(before, saves=[foreign]), text, self.top, "docs/ds.md", ref=selected), [foreign])

    def test_repair_refusals_and_unknown_old_outcome(self):
        self.save(who="guest", D1="B")
        Room.events[0]["data"]["comments"] = [{"text": "retained guest note"}]
        self.drain()
        refused = dict(self.pin()["saves"][0], why="explicit refusal")
        self.pin(saves=[], refused_saves=[refused])
        said = self.keel("sheep", "pull", self.doc, "--write").stdout
        self.assertIn("explicit refusal", said)
        self.assertIn("sheep.json", said)
        self.assertNotIn("retained guest note", self.doc.read_text())
        # Once the ten-row refusal list no longer knows an old outcome, recover only safe notes.
        self.pin(refused_saves=[])
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertIn("retained guest note", self.doc.read_text())
        self.assertIn("Saved-By: guest", git("log", "-1", "--format=%B", at=self.top))
        self.assertEqual(self.k.answers_of(self.doc.read_text())[0]["D1"], "")

    def test_removed_settlement_reopens_retained_note_repair(self):
        self.save()
        Room.events[0]["data"]["comments"] = [{"text": "still retained"}]
        self.drain()
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(self.doc, "1", "set aside")
        self.commit("explicitly settled")
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual(len(self.pin()["settled_saves"]), 1)
        line = next(l for l in self.doc.read_text().splitlines() if l.startswith(self.k.SETTLED_SAVE))
        self.commit("removed settlement", line, "")
        self.assertIn("repairing 1 missing note", self.keel("sheep", "pull", self.doc, "--write").stdout)
        self.assertIn("still retained", self.doc.read_text())
        self.assertEqual(len(self.k.note_receipts(self.doc.read_text())[0]), 1)
        self.assertIsNone(self.gate())

    def test_landing_refusal_precedes_retained_note_repair(self):
        self.save()
        Room.events[0]["data"]["comments"] = [{"text": "requires a new branch"}]
        self.drain()
        self.pin(saves=[])
        before, head = self.doc.read_text(), git("rev-parse", "HEAD", at=self.top)
        with patch.object(self.k, "landed_answer_refusal", return_value=("This branch has landed; use a new claude/* branch", False)), \
                patch.object(self.k, "room_saves", side_effect=AssertionError("no repair read under refusal")), \
                patch.object(self.k, "session_takein") as commit, contextlib.redirect_stdout(io.StringIO()) as said:
            self.k.sheep_pull(self.doc, write=True)
        self.assertFalse(commit.called)
        self.assertEqual((self.doc.read_text(), git("rev-parse", "HEAD", at=self.top)), (before, head))
        self.assertIn("This branch has landed", said.getvalue())

    def test_plumbing_and_delayed_event_honor_proven_legacy_settlement(self):
        self.save(D1="B")
        self.drain()
        space, original = self.pin()["space"], self.pin()["saves"][0]
        legacy = self.k.SETTLED_SAVE + self.k.sent_stamp(original) + ": old disposition"
        self.doc.write_text(self.k.with_routed(DOC + "\n" + legacy + "\n", "2026-12-24T09:00:00Z", space, "claude/ds"))
        self.commit("legacy source evidence")
        text, selected = self.doc.read_text(), git("rev-parse", "HEAD", at=self.top)
        git("checkout", "-q", "main", at=self.top)   # the selected revision differs from this checkout's HEAD
        loc = dict(top=self.top, branch="claude/ds", rel="docs/ds.md", slug=None, key=self.key, text=text, base=selected)
        ev = {"top": self.top, "branch": "claude/ds", "rel": "docs/ds.md", "seqs": [1], "space": space}
        self.assertEqual(len(self.k.event_settled(ev, [original], self.pin(), text, ref=selected)), 1)
        with patch.object(self.k, "newer_tip", return_value=(self.top, selected)), patch.object(self.k, "event_pin", return_value=self.pin()):
            self.assertEqual(len(self.k.tip_settled(ev)), 1)
        self.assertEqual(self.k.fold_page_saves(self.top, "docs/ds.md", text, [original], ref=selected)[0], text)
        with patch.object(self.k, "plumb_where", return_value=loc), patch.object(self.k, "plumb_commit") as commit, \
                contextlib.redirect_stdout(io.StringIO()):
            self.k.sheep_pull(self.key, write=True, plumb=True)
        self.assertFalse(commit.called)
        self.assertEqual((self.pin()["saves"], git("rev-parse", "claude/ds", at=self.top)), ([], selected))
        self.assertEqual(len(self.k.event_settled(ev, [], self.pin(), text, ref=selected)), 1)
        with patch.object(self.k, "git", side_effect=subprocess.TimeoutExpired("git", 1)):
            self.assertEqual(self.k.event_settled(ev, [], self.pin(), text, ref=selected), [])
        self.assertEqual(self.k.event_settled(ev, [dict(original, seq=2)], {}, text, ref=selected), [])

    def test_partition_uses_pin_room_for_a_legacy_pending_save(self):
        self.save(D1="B")
        self.drain()
        space, original = self.pin()["space"], self.pin()["saves"][0]
        original.pop("space")
        self.pin(saves=[original])
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(self.doc, "1", "explicit disposition")
        self.commit("settlement with source room")
        text = self.doc.read_text()
        self.assertEqual(self.k.waiting_saves(self.pin(), text), [])
        self.assertEqual(self.k.partition_settled([original], text, "docs/ds.md", space=space)[0], [])
        self.assertEqual(self.k.partition_settled([dict(original, space=space)], text, "docs/ds.md", space="replacement")[0], [])
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual(self.k.answers_of(self.doc.read_text())[0]["D1"], "")

    def test_repair_rechecks_team_and_preserves_answer_authorship(self):
        self.save(who="guest")
        Room.events[0]["data"]["comments"] = [{"text": "guest note"}]
        self.drain()
        self.pin(saves=[])
        with patch.object(self.k, "team_read", return_value=True), contextlib.redirect_stdout(io.StringIO()) as said:
            out = {}
            self.k.sheep_pull(self.doc, write=True, out=out)
        self.assertEqual((out["repaired"], self.pin()["saves"]), (0, []))
        self.assertIn("viewer", said.getvalue())
        self.assertIn("repair-notes.", said.getvalue())
        self.assertNotIn("guest note", self.doc.read_text())
        self.save(seq=2, D1="B")
        # Changing the viewer policy permits the old note, in its own commit beside the owner's fresh answer.
        with patch.object(self.k, "team_read", return_value=True), patch.object(self.k, "team_owner_viewer", return_value=True), \
                contextlib.redirect_stdout(io.StringIO()):
            self.k.sheep_pull(self.doc, write=True)
        self.assertIn("guest note", self.doc.read_text())
        last = git("log", "-1", "--format=%B", at=self.top)
        self.assertEqual((self.k.answers_of(self.doc.read_text())[0]["D1"], self.k.owners_commit(last)), ("B", True))
        self.assertNotIn("guest", last)
        self.assertIn("Saved-By: guest", git("log", "-1", "--format=%B", "HEAD^", at=self.top))

    def test_repair_invalidates_a_pending_approve(self):
        self.doc.write_text("# A plan\n\nStatus: proposed — 0 of 0 decisions answered\n\nContext.\n\n## Open feedback\n")
        self.commit("a plan without questions")
        self.keel("sheep", self.doc)
        self.shown = self.pin()["sha"]
        self.save()
        Room.events[0]["data"]["comments"] = [{"text": "read this before approval"}]
        self.drain()
        self.pin(saves=[])
        self.save(seq=2)
        Room.events[-1]["data"].update(approve=True, seal=self.k.seal(self.doc.read_text()))
        out = {}
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.sheep_pull(self.doc, write=True, out=out)
        self.assertEqual((out["repaired"], [v for v, _ in out["approves"]], self.k.approval_of(self.doc.read_text())), (1, ["refused"], None))

    def test_landed_labelled_note_repaired_on_a_new_branch(self):
        self.save()
        Room.events[0]["data"]["comments"] = [{"row": "A", "text": "old note"}]
        self.drain()
        self.pin(saves=[])
        self.doc.write_text(self.k.with_routed(DOC + "\n**Sam, 2026-12-24:** old note\n", "2026-12-24T10:00:00Z", self.pin()["space"], "claude/ds"))
        self.commit("plain note from before receipts")
        git("push", "-q", "origin", "HEAD:main", at=self.top)
        self.assertIsNone(self.gate("claude/new"))
        self.commit("old peer labelled the note", ":** old note", ":** (row “A”) old note")
        git("push", "-q", "origin", "HEAD:main", at=self.top)
        self.assertIn("new claude/* branch", self.gate("claude/new"))
        git("checkout", "-q", "-b", "claude/new", "origin/main", at=self.top)
        self.key = self.key.replace("claude/ds", "claude/new")
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual(len(self.k.note_receipts(self.doc.read_text())[0]), 1)
        self.assertIsNone(self.gate("claude/new"))

    def test_settlement_event_identity_and_legacy_source(self):
        self.save(D1="B")
        self.drain()
        original, space = self.pin()["saves"][0], self.pin()["space"]
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(self.doc, "1", "a slip")
        text = self.doc.read_text()
        event = self.k.source_save_id(original, space)
        self.assertIn(": [event %s] a slip" % event, text)
        self.assertEqual(self.k.note_receipts(text)[0], [])
        self.assertTrue(self.k.settled_exactly(original, text))
        for change in ({"space": "replacement"}, {"from": "guest"}, {"at": "2026-12-25T10:01:00Z"},
                       {"data": dict(original["data"], items={"D2": "A"})}):
            self.assertFalse(self.k.settled_exactly(dict(original, **change), text))
        row = {"seq": 1, "at": original["at"], "space": space, "event": event, "data": {"savedAt": self.k.sent_stamp(original)}}
        self.assertTrue(self.k.settled_exactly(row, text))
        self.assertFalse(self.k.settled_exactly(dict(row, event="a" * 64), text))
        legacy = self.k.SETTLED_SAVE + self.k.sent_stamp(original) + ": old."
        self.assertFalse(self.k.settled_exactly(original, legacy), "no source evidence means replay")
        self.assertFalse(self.k.settled_exactly(row, legacy), "an event-bound row cannot authorize a bare timestamp")
        self.assertTrue(self.k.settled_exactly({"data": row["data"]}, legacy), "legacy sparse row retains its meaning")
        self.assertTrue(self.k.settled_exactly({k: v for k, v in row.items() if k != "event"}, text), "and names no event to compare")
        self.doc.write_text(self.k.with_routed(DOC + "\n" + legacy + "\n", "2026-12-24", space, "claude/ds"))
        self.commit("legacy source recorded")
        known = self.k.settlement_saves([original], self.doc.read_text(), space, self.top, "docs/ds.md")
        self.assertTrue(self.k.settled_exactly(known[0], self.doc.read_text()))
        with patch.object(self.k, "git", side_effect=subprocess.TimeoutExpired("git", 1)):
            unknown = self.k.settlement_saves([original], self.doc.read_text(), space, self.top, "docs/ds.md")
        self.assertFalse(self.k.settled_exactly(unknown[0], self.doc.read_text()))
        collision = dict(original, seq=2)
        known = self.k.settlement_saves([original, collision], self.doc.read_text(), space, self.top, "docs/ds.md")
        self.assertFalse(any(self.k.settled_exactly(sv, self.doc.read_text()) for sv in known))

    def drain(self, **kw):
        """One drain of the page's room: the seqs it added, and the opens and reads it logged."""
        counts = {}
        got = self.k.drain_saves(self.k.Mcp("k1", timeout=10), self.key, self.pin()["space"], path=self.doc, counts=counts, **kw)
        return [sv["seq"] for sv in got], counts["opens"], counts["reads"]

    @contextlib.contextmanager
    def held(self):
        """Nothing sent by either transport, and the page, the pin's record of it, the local copy and git as they were."""
        def now():
            q = self.pin()
            return ((T / "sent").read_text(), (T / "page.html").read_text(),
                    [q.get(x) for x in ("sha", "version", "receipt_shown", "deployed")],
                    self.k.page_dir(self.key).joinpath("index.html").read_text(),
                    git("rev-parse", "HEAD", at=self.top))
        was = now()
        yield
        self.assertEqual(now(), was)

    def command(self):
        return "sheep pull %s --write" % self.k.shlex.quote(str(self.doc))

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

    def test_pull_after_an_empty_probe_restart_and_duplicate_drain(self):
        """The shell suite's cursor fixture retains its evidence; transient replies do not corrupt the room's history."""
        self.save(D2="A - old room")
        for n in range(2, 7):
            self.beat(n, "other")
        self.save(seq=7, D2="A - old room")
        self.drain()
        self.pin(saves=[])
        calls = []
        def transient(args, out):
            if args["after"] > 0 and not calls:
                calls.append(args)
                return {"events": [], "next_after": 0}
            return out
        Room.odd = transient
        preview = self.keel("sheep", "pull", self.doc).stdout
        self.assertIn("would merge 0 threads", preview)
        self.assertEqual(self.pin()["events_after"], 7)
        self.assertNotIn("[save 1,", preview)
        Room.events = []
        calls.clear()
        self.save(D2="B - the new room")
        Room.events[0]["at"] = "2026-12-25T10:00:00Z"
        self.assertIn("[save 1,", self.keel("sheep", "pull", self.doc).stdout)
        self.save(seq=2, D1="later")
        calls[:] = []
        def repeated(args, out):
            if args["after"] == 1 and not calls:
                calls.append(args)
                return dict(out, events=out["events"] * 2)
            return out
        Room.odd = repeated
        self.assertEqual(self.keel("sheep", "pull", self.doc).stdout.count("[save 2,"), 1)
        Room.odd = None
        self.keel("sheep", "pull", self.doc, "--write")
        source = git("rev-parse", "HEAD", at=self.top)
        self.save(seq=3, D2="A - first")
        Room.events[-1]["data"]["sha"] = source
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual(self.k.answers_of(self.doc.read_text())[0]["D2"], "A - first")
        self.save(seq=4, D2="B - second")
        Room.events[-1]["data"]["sha"] = source
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual(self.k.answers_of(self.doc.read_text())[0]["D2"], "B - second")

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
                if next((x for x in a if not x.startswith("-")), None) == word:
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
            sub = next((x for x in a if not x.startswith("-")), None)
            if sub == fails:
                asked.append(sub)
                if kw.get("check", True):
                    raise self.k.Stop("git %s: unable to read tree" % sub)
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
        self.commit("settled", "## Open feedback\n", "## Open feedback\n\n" +
                    "\n\n".join(self.settlement(sv) for sv in self.pin()["saves"]) + "\n")
        self.save(seq=3, who="sam", D2="A")
        self.drain()
        self.assertEqual([sv["seq"] for sv in self.k.waiting_saves(self.pin(), self.doc.read_text())], [3])
        with self.held():
            self.assertIn("1 Save from the page not taken in yet", self.keel("sheep", self.doc, rc=1).stderr)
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
        # and the board hears it was left out, never taken; a live deploy is not held by a settled Save
        self.pin(saves=[dict(Room.events[0], space=self.pin()["space"])], receipt=None)
        self.commit("typo after settle", "Typo here.", "Fixed here.")
        self.keel("sheep", self.doc)
        self.assertIn("Fixed here.", (T / "page.html").read_text())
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
                Room.events = []
                self.save(**{item: "B"})
                Room.events[0]["data"]["savedAt"] = sent
                if sent:   # the line that settles this very Save, were it live
                    block = block.replace(line, self.settlement(self.k.room_save(Room.events[0], self.pin()["space"]), "old."))
                self.doc.write_text(base_text.replace("## Open feedback\n", "## Open feedback\n\n%s\n" % block))
                self.commit("case " + label)
                self.pin(events_after=0, saves=[])
                self.drain()
                sv, text = self.pin()["saves"][0], self.doc.read_text()
                self.assertFalse(self.k.settled_exactly(sv, text))
                self.assertIsNone(self.k.unclosed_settled_line(sv, text))
                self.assertEqual([w["seq"] for w in self.k.waiting_saves(self.pin(), text)], [1])
                with self.held():
                    self.assertIn(self.command(), self.keel("sheep", self.doc, rc=1).stderr)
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
                with self.held():
                    self.assertIn(self.command(), self.keel("sheep", self.doc, rc=1).stderr)
                for args in (("sheep", "pull", self.doc), ("sheep", "pull", self.doc, "--write")):
                    r = self.keel(*args, rc=1)
                    self.assertRegex(r.stderr, r"close the code fence above line \d+ of docs/ds.md.*unclosed code fence")
                self.assertEqual(self.k.answers_of(self.doc.read_text())[0].get("D1") or "", "")
                self.assertEqual([w["seq"] for w in self.pin()["saves"]], [2 * n + 2])
                # later words closing the open fence turn the trapped line into a closed example: page holds on ordinary pull and pull folds it
                if label == "backtick":
                    self.doc.write_text(legacy_text + "\n%s\n\nLater words.\n" % closer)
                    self.commit("closed by later words")
                    with self.held():
                        self.assertIn(self.command(), self.keel("sheep", self.doc, rc=1).stderr)
                    self.keel("sheep", "pull", self.doc, "--write")
                    self.assertEqual((self.k.answers_of(self.doc.read_text())[0]["D1"], self.pin()["saves"]), ("B", []))
                    self.doc.write_text(legacy_text)
                    self.commit("restore legacy " + label)
                    self.pin(saves=[sv])
                # repair: close the fence above the genuine settlement record and commit, then retry pull
                repaired = legacy_text.replace("\n> **Settled.**", "\n%s\n\n> **Settled.**" % closer, 1)
                self.doc.write_text(repaired)
                self.commit("repaired " + label)
                self.assertTrue(self.k.settled_exactly(sv, self.doc.read_text()))
                self.assertEqual(self.k.waiting_saves(self.pin(), self.doc.read_text()), [])
                self.keel("sheep", self.doc)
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
                self.keel("sheep", self.doc)
                self.keel("sheep", "pull", self.doc, "--write")
                self.assertEqual((self.k.answers_of(self.doc.read_text())[0].get("D1") or "", self.pin()["saves"]), ("", []))

    def test_a_settled_save_holds_no_page(self):
        """A live exact settlement clears `waiting_saves` and live page holds, including for an already-taken Save."""
        self.save(seq=1, D1="B")
        self.drain()
        self.commit("typo", "Typo here.", "Fixed here.")
        self.assertEqual([w["seq"] for w in self.k.waiting_saves(self.pin(), self.doc.read_text())], [1])
        with self.held():
            self.assertIn(self.command(), self.keel("sheep", self.doc, rc=1).stderr)
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(str(self.doc), "1", "old")
        self.commit("settled 1")
        self.assertEqual(self.k.waiting_saves(self.pin(), self.doc.read_text()), [])
        self.keel("sheep", self.doc)
        self.assertIn("Fixed here.", (T / "page.html").read_text())
        # an old Save whose answer is already in git still holds the page until settled, and `settle_save` frees it
        self.commit("git took D2", "  ➤ Recommended: B\n  ➤ Answer:\n\n- **D3", "  ➤ Recommended: B\n  ➤ Answer:\n  A\n\n- **D3")
        self.save(seq=2, D2="A")
        self.drain()
        self.assertEqual([w["seq"] for w in self.k.waiting_saves(self.pin(), self.doc.read_text())], [2])
        with self.held():
            self.assertIn(self.command(), self.keel("sheep", self.doc, rc=1).stderr)
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(str(self.doc), "2", "already taken")
        self.commit("settled 2")
        self.assertEqual(self.k.waiting_saves(self.pin(), self.doc.read_text()), [])
        self.keel("sheep", self.doc)
        self.assertIn(">A</textarea>", (T / "page.html").read_text())

    def test_an_approve_alone_holds_no_page(self):
        """An Approve without words never counts as waiting or holds a live deploy, and stays until its judge can run."""
        self.unseed_main()
        self.save(seq=1)
        Room.events[0]["data"].update(items={}, approve=True, seal="x")
        self.drain()
        self.assertEqual(self.k.waiting_saves(self.pin(), self.doc.read_text()), [])
        self.commit("typo", "Typo here.", "Fixed here.")
        self.keel("sheep", self.doc)
        self.assertEqual(([sv["seq"] for sv in self.pin()["saves"]], "Fixed here." in (T / "page.html").read_text()), ([1], True))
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
        """An Approve carrying words holds live deploys; while unjudged, pull keeps both and names the missing prerequisite."""
        self.unseed_main()
        self.save(seq=1, D1="B")
        Room.events[0]["data"].update(approve=True, seal="x")
        self.drain()
        self.commit("typo", "Typo here.", "Fixed here.")
        wait = self.k.waiting_saves(self.pin(), self.doc.read_text())
        self.assertEqual([sv["seq"] for sv in wait], [1])
        self.assertTrue(any(map(self.k.is_approve, wait)))
        with self.held():
            err = self.keel("sheep", self.doc, rc=1).stderr
            self.assertIn(self.command(), err)
            self.assertRegex(err, r"--write`, then deploy again \(one is an Approve with words:")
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
        with self.assertRaisesRegex(self.k.Stop, "matches 2 Saves.*settle docs/ds.md.*2026-12-24T10:01:00Z.*2026-12-25T10:01:00Z"):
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
        for seq in range(2, 8):
            self.beat(seq, "other")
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
                head = git("rev-parse", "HEAD", at=self.top)
                _, end = self.k.lookout_owe(dict(ev, plumb="failed: a peer did not answer"), "h1", {}, True)
                self.assertEqual((end["action"], git("rev-parse", "HEAD", at=self.top)), ("skipped", head))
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
        self.save(seq=1, D1="B")
        named = self.k.room_save(Room.events[0], self.pin()["space"])
        line = self.settlement(named, "old")
        self.assertTrue(self.k.settled_exactly(named, line))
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
                self.assertIn(line[2:], text)
                self.assertFalse(self.k.settled_exactly(named, text))
                self.pin(saves=[named])
                self.keel("sheep", "pull", self.doc, "--write")
                self.assertEqual(self.k.answers_of(self.doc.read_text())[0]["D1"], "B")

    def gate(self, branch="claude/ds"):
        """The gate's refusal of the doc as it stands, for BRANCH: its own pin's, or a seed's, which has none."""
        key = self.key.replace("claude/ds", branch)
        space = self.pin().get("space") or (self.k.routed_line(self.doc.read_text()) or {}).get("space")
        return self.k.routed_check(key, self.doc.read_text(), space, pin=self.k.pins().get(key), top=self.top, log=False)[0]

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
        """A timestamp collision needs a selector; a sequence settles just its full event."""
        self.save(seq=8, D1="B")
        self.save(seq=9, who="guest", D2="junk")
        Room.events[1]["data"]["savedAt"] = at = Room.events[0]["data"]["savedAt"]
        self.drain()
        with self.assertRaisesRegex(self.k.Stop, "matches 2 Saves.*'save:8@sp-1' .sam, .*'save:9@sp-1' .guest, "):
            self.k.settle_save(self.doc, at, "ambiguous")
        owner, guest = self.pin()["saves"]
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(self.doc, "9@sp-1", "junk")   # a choice as the refusal prints it
        self.commit("settled guest only")
        self.assertTrue(self.k.settled_exactly(guest, self.doc.read_text()))
        self.assertFalse(self.k.settled_exactly(owner, self.doc.read_text()))
        self.assertEqual([sv["seq"] for sv in self.k.waiting_saves(self.pin(), self.doc.read_text())], [8])
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual(self.k.answers_of(self.doc.read_text())[0]["D1"], "B")
        self.assertEqual(self.pin()["settled_saves"][0]["event"], self.k.source_save_id(guest))

    def test_two_saves_of_one_time_after_the_pull(self):
        """Equal payloads at distinct sequences remain distinct, even after a pull refused both."""
        for seq in (5, 6):
            self.save(seq=seq, D2="- **D2 — dup**")
            Room.events[-1]["data"]["savedAt"] = "2026-12-24T09:05:00Z"
        self.keel("sheep", "pull", self.doc, "--write")
        a, b = [self.k.room_save(e, self.pin()["space"]) for e in Room.events]
        with self.assertRaisesRegex(self.k.Stop, "matches 2 Saves"):
            self.k.settle_save(self.doc, self.k.sent_stamp(a), "ambiguous")
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(self.doc, self.k.source_save_id(a), "first only")
        self.commit("first event settled")
        self.assertFalse(self.k.settled_exactly(b, self.doc.read_text()))
        self.assertIn("[save:6]", self.gate())
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(self.doc, "6", "second")
        self.commit("second event settled")
        self.assertEqual((self.gate(), self.gate("claude/new")), (None, None))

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
        for at in (owner + ": x", "x: a\n> **Settled.** Save " + owner, owner + "\n", "\t" + owner, owner + "\r", owner + "\x85", " " + owner, "2026-12-24"):
            with self.subTest(at):
                sv = {"seq": 2, "data": {"savedAt": at}}
                self.assertEqual(self.k.sent_stamp(sv), owner if at.strip() == owner and not any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in at) else "")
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


    def run_recovery(self, said):
        """Run the printed batch recovery unchanged, outside its checkout."""
        command = next(c for c in re.findall(r"`([^`]+)`", said) if " sheep pull " in c)
        r = subprocess.run(["bash", "-c", command], cwd=T, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_deleted_page(self):
        self.commit("typo", "Typo here.", "Fixed here.")
        lost = self.pin()["space"]
        (T / ("lost-" + lost)).touch()
        self.keel("sheep", self.doc)
        self.assertEqual((T / "sent").read_text().split(), ["cli", "refused", "cli"])
        self.assertEqual(self.pin()["old_space"], lost)
        self.save(D1="B")
        self.drain()
        lost, sv = self.pin()["space"], self.pin()["saves"][0]
        self.pin(saves=[{k: v for k, v in sv.items() if k != "space"}], taken=["thread"], talking=["talk"],
                 bare_saves=[{"seq": 7}], refused_saves=[{"seq": 8}])
        self.commit("more", "Fixed here.", "Fixed twice.")
        (T / ("lost-" + lost)).touch()
        said = self.keel("sheep", self.doc, rc=1).stderr
        self.assertIn("no new page goes up", said)
        pin = self.pin()
        self.assertEqual((pin.get("space"), pin["old_space"], pin["saves"][0]["space"]), (None, lost, lost))
        self.assertEqual((pin["taken"], pin["talking"], pin["bare_saves"][0]["space"]), (["thread"], ["talk"], lost))
        Room.posts.clear()
        self.run_recovery(said)
        self.assertNotIn("list_comments", Room.posts)
        self.assertNotIn("live_events", Room.posts)
        self.assertEqual(self.k.answers_of(self.doc.read_text())[0]["D1"], "B")
        self.assertEqual(self.pin()["saves"], [])
        self.keel("sheep", self.doc)
        self.assertNotIn(self.pin()["space"], (None, lost))
        self.assertIn(">B</textarea>", (T / "page.html").read_text())

    def test_loss_needs_confirmation_and_keeps_a_concurrent_move(self):
        self.commit("typo", "Typo here.", "Fixed here.")
        lost, before = self.pin()["space"], self.pin()
        (T / ("lost-" + lost)).touch()
        for proof in (False, None):
            with patch.object(self.k, "team_gone_read", return_value=proof), self.assertRaises(self.k.Stop):
                self.k.sheep(self.doc, plain=True)
            self.assertEqual(self.pin(), before)
        for on in (False, None):
            with patch.object(self.k, "team_read", return_value=True), patch.object(self.k, "team_on", return_value=on), \
                    self.assertRaisesRegex(self.k.DeployHeld, "list_teams"):
                self.k.sheep(self.doc, plain=True)
            self.assertEqual(self.pin(), before)
        def moved(*a):
            self.pin(space="sp-moved", events_after=22)
            return True
        with patch.object(self.k, "team_gone_read", moved), self.assertRaisesRegex(self.k.DeployHeld, "changed"):
            self.k.sheep(self.doc, plain=True)
        self.assertEqual((self.pin()["space"], self.pin()["events_after"]), ("sp-moved", 22))

    def test_empty_loss_failed_replacement_then_retry(self):
        self.commit("typo", "Typo here.", "Fixed here.")
        lost = self.pin()["space"]
        (T / ("lost-" + lost)).touch()
        run = self.k.subprocess.run
        def refuse_new(args, **kw):
            if "deploy" in args and "--space" not in args:
                return subprocess.CompletedProcess(args, 1, "", "✗ upload failed")
            return run(args, **kw)
        with patch.object(self.k.subprocess, "run", refuse_new), self.assertRaisesRegex(self.k.Stop, "upload failed"):
            self.k.sheep(self.doc, plain=True)
        self.assertEqual((self.pin().get("space"), self.pin()["old_space"]), (None, lost))
        self.keel("sheep", self.doc)
        self.assertNotIn(self.pin()["space"], (None, lost))
        self.keel("sheep", self.doc)  # add its new link once
        before = (T / "sent").read_text()
        self.keel("sheep", self.doc)
        self.assertEqual((T / "sent").read_text(), before)

    def test_carried_save_of_an_unknown_page(self):
        sv = {"seq": 1, "at": "2026-12-24T10:01:00Z", "from": "guest", "data": {"items": {"D1": "B"}}}
        for source, gone, viewer, rc in (("sp-old", [], "guest", 0), ("sp-odd", ["sp-team"], "sam", 1),
                                         ("sp-team", ["sp-team"], "guest", 0)):
            with self.subTest(source):
                self.pin(space=None, old_space="sp-old", let_go=gone, saves=[dict(sv, space=source, **{"from": viewer})], refused_saves=[])
                said = self.keel("sheep", "pull", self.doc, "--write", rc=rc)
                self.assertEqual((len(self.pin()["saves"]), len(self.pin()["refused_saves"])), (1, 0) if rc else (0, int(source == "sp-team")))
                if rc:
                    self.assertIn("restore", said.stderr)
        self.pin(saves=[dict(sv, space="sp-old")])
        with patch.object(self.k, "fence_unread", return_value="policy unread"), self.assertRaisesRegex(self.k.Stop, "policy unread"):
            self.k.sheep_pull(self.doc, write=True)
        self.assertEqual(len(self.pin()["saves"]), 1)

    def test_a_pin_with_saves_and_no_page_adopts_none(self):
        old, page = self.key, self.pin()["space"]
        git("mv", "docs/ds.md", "docs/new.md", at=self.top)
        self.doc = self.doc.with_name("new.md")
        self.commit("renamed")
        self.key = old.replace("ds.md", "new.md")
        sv = {"seq": 1, "at": "2026-12-24T10:01:00Z", "from": "sam", "space": "sp-lost",
              "data": {"items": {"D1": "B"}, "savedAt": "2026-12-24T10:01:00Z"}}
        odd = dict(sv, seq=2, why="x")
        self.k.update_pin(self.key, lambda q: dict(old_space="sp-lost", saves=[sv], refused_saves=[odd], bare_saves=[{"seq": 3}]))
        for _ in range(2):
            self.assertIn("no new page goes up", self.keel("sheep", self.doc, rc=1).stderr)
            self.assertIsNone(self.k.adopt_page(self.top, "claude/ds", "docs/new.md", self.key, self.name))
            self.assertEqual(self.pin()["saves"], [sv])
        loc = dict(top=self.top, branch="claude/ds", rel="docs/new.md", slug=None, key=self.key, text=self.doc.read_text())
        with patch.object(self.k, "plumb_where", lambda *a, **kw: loc), self.assertRaisesRegex(self.k.Stop, "one by one") as held:
            self.k.sheep_pull(self.key, write=True, plumb=True, separate_saves=True)
        self.run_recovery(str(held.exception))
        self.keel("sheep", self.doc)
        self.assertEqual((self.pin()["space"], self.pin()["refused_saves"][0]["why"], self.pin()["bare_saves"][0]["seq"]), (page, "x", 3))
        self.assertEqual(self.pin()["bare_saves"][0]["space"], "sp-lost")
        self.commit("settled", "## Open feedback\n", "## Open feedback\n\n" + self.settlement(sv) + "\n")
        for n, one in enumerate((sv, dict(sv, data={"approve": True, "items": {}}))):
            was = self.key
            git("mv", "docs/" + self.doc.name, "docs/new%d.md" % n, at=self.top)
            self.doc = self.doc.with_name("new%d.md" % n)
            self.commit("renamed again")
            self.key = old.replace("ds.md", self.doc.name)
            self.k.update_pin(self.key, lambda q: dict(old_space="sp-lost", saves=[one], refused_saves=[odd]))
            self.keel("sheep", self.doc)
            self.assertEqual((self.pin()["space"], self.pin()["saves"][0]["data"]), (page, one["data"]))
            self.assertEqual(len(self.pin()["refused_saves"]), 1)
            self.assertEqual(self.k.pins()[was]["moved_to"], self.key)

    def test_landing_adopts_only_nonwaiting_carry(self):
        git("branch", "-f", "main", at=self.top)
        stamp = "2026-12-24T10:01:00Z"
        ended = {"seq": 1, "at": stamp, "space": "sp-lost", "data": {"items": {"D1": "B"}, "savedAt": stamp}}
        self.doc.write_text(DOC.replace("Typo here.", "Fixed here.") + "\n" + self.settlement(ended) + "\n")
        self.commit("branch work")
        self.keel("sheep", self.doc)
        git("branch", "-f", "main", "HEAD", at=self.top)
        old, page, original = self.key, self.pin()["space"], self.pin()
        git("checkout", "-q", "main", at=self.top)
        self.key = self.key.replace("@claude/ds:", "@main:")
        sv = dict(ended, data=dict(ended["data"], savedAt="2026-12-24T10:02:00Z"))
        self.k.update_pin(self.key, lambda q: dict(old_space="sp-lost", saves=[sv]))
        self.assertIsNone(self.k.adopt_page(self.top, "main", "docs/ds.md", self.key, self.name))
        other = dict(seq=2, space=page, data={"approve": True})
        for have in (None, "sp-main"):
            for data in (dict(sv["data"], savedAt=stamp), {"approve": True}):
                self.k.update_pin(old, lambda q: dict(original, saves=[other], taken=["thread"], talking=["talk"], let_go=["sp-old"]))
                self.k.update_pin(self.key, lambda q: dict(repo_path=str(self.top), space=have, old_space="sp-lost",
                    saves=[dict(sv, data=data)], refused_saves=[{"seq": 9, "why": "kept"}], bare_saves=[{"seq": 8}], let_go=["sp-own"]))
                with contextlib.redirect_stderr(io.StringIO()):
                    self.k.adopt_page(self.top, "main", "docs/ds.md", self.key, self.name)
                pin = self.pin()
                self.assertEqual((pin["space"], self.k.pins()[old]["moved_to"]), (page, self.key))
                self.assertEqual(([s["seq"] for s in pin["saves"]], pin["refused_saves"][0]["why"], pin["bare_saves"][0]["seq"]), ([1, 2], "kept", 8))
                self.assertEqual((pin["taken"], pin["talking"], pin["let_go"]), (["thread"], ["talk"], ["sp-own", "sp-old"]))

    def test_adoption_keeps_a_concurrent_save_or_move(self):
        old, page = self.key, self.pin()["space"]
        git("mv", "docs/ds.md", "docs/new.md", at=self.top)
        self.doc = self.doc.with_name("new.md")
        self.commit("renamed")
        self.key = old.replace("ds.md", "new.md")
        carry = self.k.adopt_carry
        for target, change in ((old, {"saves": [{"seq": 7, "space": page, "data": {"items": {"D1": "B"}}}]}),
                               (self.key, {"saves": [{"seq": 8, "space": "sp-lost", "data": {"items": {"D2": "A"}}}]}),
                               (old, {"space": "sp-moved", "moved_to": "another"})):
            def race(was, mine):
                self.k.update_pin(target, lambda q: dict(q, **change))
                return carry(was, mine)
            with patch.object(self.k, "adopt_carry", race), self.assertRaises(self.k.DeployHeld):
                self.k.adopt_page(self.top, "claude/ds", "docs/new.md", self.key, self.name)
            self.assertEqual({k: self.k.pins()[target][k] for k in change}, change)
            self.assertIsNone((self.k.pins().get(self.key) or {}).get("space"))
            self.k.update_pin(target, lambda q: dict({k: v for k, v in q.items() if k not in change}, **({"space": page} if target == old else {})))

    def test_pull_commands_with_and_without_a_checkout(self):
        self.save(D1="B")
        self.drain()
        self.pin(space=None, old_space=self.pin()["space"])
        git("checkout", "-q", "--detach", at=self.top)
        loc = dict(top=self.top, branch="claude/ds", rel="docs/ds.md", slug=None, key=self.key, text=self.doc.read_text())
        with patch.object(self.k, "plumb_where", lambda *a, **kw: loc), self.assertRaisesRegex(self.k.Stop, "one by one") as held:
            self.k.sheep_pull(self.key, write=True, plumb=True, separate_saves=True)
        self.assertIn("--plumb`", str(held.exception))
        self.run_recovery(str(held.exception))
        self.assertEqual(self.pin()["saves"], [])
        branch = "claude/x;id"
        git("update-ref", "refs/heads/" + branch, git("rev-parse", "HEAD", at=self.top), at=T / (self.name + ".git"))
        key = self.key.replace("claude/ds", branch)
        command = self.k.pull_command(key, None, {"top": self.top})
        self.assertIn(" fetch origin 'claude/x;id:claude/x;id'`", command)
        self.k.update_pin(key, lambda q: dict(repo_path=str(self.top), old_space="sp-old", saves=[dict(seq=2, space="sp-old", data={"items": {}})]))
        for line in re.findall(r"`([^`]+)`", command):
            r = subprocess.run(["bash", "-c", line], cwd=T, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        git("checkout", "-q", "-B", "main", "claude/ds", at=self.top)
        self.key = self.key.replace("@claude/ds:", "@main:")
        self.k.update_pin(self.key, lambda q: dict(old_space="sp-old", saves=[dict(seq=3, space="sp-old", data={"items": {}})]))
        git("remote", "remove", "origin", at=self.top)   # no origin, so no PR can be made: the local road stays
        main = self.k.pull_command(self.key, None, {"top": self.top})
        self.assertNotIn("--plumb", main)
        self.run_recovery(main)
        self.assertEqual(self.pin()["saves"], [])

    def test_a_published_main_recovers_through_a_pr(self):
        """Main refuses the pull once it has an origin: the hint previews the words, and a settling line frees the page."""
        self.save(D1="B")
        self.drain()
        sv = self.pin()["saves"][0]
        git("checkout", "-q", "-B", "main", at=self.top)
        git("push", "-q", "origin", "main", at=self.top)
        self.key = self.key.replace("@claude/ds:", "@main:")
        self.k.update_pin(self.key, lambda q: dict(repo_path=str(self.top), old_space=sv["space"], saves=[sv]))
        said, before = self.keel("sheep", self.doc, rc=1).stderr, self.doc.read_text()
        self.assertNotIn("--write", said)
        for words in ("no new page goes up", "through a PR"):
            self.assertIn(words, said)
        self.assertEqual(self.k.pull_command(self.key, self.doc), self.k.pull_command(self.key, None, {"top": self.top}))
        command = next(c for c in re.findall(r"`([^`]+)`", said) if " sheep pull " in c)
        r = subprocess.run(["bash", "-c", command], cwd=T, capture_output=True, text=True)
        self.assertEqual((r.returncode, 'waits: Save %s: {"items": {"D1": "B"}}' % sv["data"]["savedAt"] in r.stdout, self.doc.read_text(), self.pin()["saves"]), (0, True, before, [sv]), r.stdout + r.stderr)
        line = next(c for c in re.findall(r"`([^`]+)`", said) if "Settled" in c)
        self.doc.write_text(before + "\n" + line.replace("<savedAt>", sv["data"]["savedAt"]).replace("<E>", self.k.source_save_id(sv)) + "\n")
        git("commit", "-qam", "the words, through a PR", at=self.top)
        git("push", "-q", "origin", "main", at=self.top)
        self.keel("sheep", self.doc)
        self.assertTrue(self.pin()["space"])
        git("checkout", "-q", "--detach", at=self.top)
        self.assertIn("in a checkout of main", self.k.pull_command(self.key, None, {"top": self.top}))

    def test_backlog_loss_keeps_identity_and_never_names_a_batch_pull(self):
        pin = self.pin()
        self.key = self.key.replace("claude/ds:docs/ds.md", "claude/host/2026-12-24-backlog:docs/backlog/backlog.md")
        self.k.update_pin(self.key, lambda q: dict(pin, fmt=None, saves=[{"seq": 1, "data": {"items": {"D1": "B"}}}]))
        before = self.pin()
        (T / ("lost-" + pin["space"])).touch()
        src = dict(top=self.top, branch="claude/host/2026-12-24-backlog", rel=self.k.COURSE_REL, slug=None,
                   key=self.key, repo=self.name, text=self.doc.read_text(), sha=self.shown, figs={})
        with self.assertRaises(self.k.DeployHeld) as held:
            self.k.sheep(None, plain=True, src=src)
        for words in (pin["space"], "backlog host", "regatta helm backlog publish", "issue [backlog-page-deleted]", "no command"):
            self.assertIn(words, str(held.exception))
        self.assertNotIn("sheep pull", str(held.exception))
        self.assertEqual((self.pin()["space"], self.pin()["saves"]), (before["space"], before["saves"]))
        self.pin(space=None, old_space=pin["space"])
        with patch.object(self.k, "plumb_where", lambda *a, **kw: src), self.assertRaises(self.k.Stop) as held:
            self.k.sheep_pull(self.key, write=True, plumb=True, separate_saves=True)
        self.assertIn("regatta helm backlog publish", str(held.exception))
        self.assertNotIn("sheep pull", str(held.exception))

    def test_same_sequence_in_two_carried_spaces(self):
        self.save(D1="B")
        self.drain()
        first = self.pin()["saves"][0]
        second = dict(first, space="sp-earlier", source_team=False, data=dict(first["data"], items={"D2": "A"}))
        self.pin(space=None, old_space=first["space"], saves=[first, second])
        late, takein = dict(first, space="sp-later"), self.k.session_takein
        def concurrent(*a, **kw):
            result = takein(*a, **kw)
            self.pin(saves=self.pin()["saves"] + [late])
            return result
        with patch.object(self.k, "session_takein", concurrent), contextlib.redirect_stdout(io.StringIO()):
            self.k.sheep_pull(self.doc, write=True, wake_park=False)
        self.assertEqual(self.pin()["saves"], [late])
        answers = self.k.answers_of(self.doc.read_text())[0]
        self.assertEqual((answers["D1"], answers["D2"]), ("B", "A"))

    def test_adopted_save_receipts_recover_raw_drains(self):
        """Either host's receipt acknowledges both the adopted and raw representations, without a second commit."""
        for seq in (1, 2):
            self.save(seq=seq, **{"D%d" % seq: "B" if seq == 1 else "A"})
            self.drain()
            raw = self.pin()["saves"][0]
            old = self.key
            git("mv", "docs/" + self.doc.name, "docs/receipt%d.md" % seq, at=self.top)
            self.doc = self.doc.with_name("receipt%d.md" % seq)
            self.commit("renamed for receipt")
            self.key = old.replace(old.partition(":")[2], "docs/" + self.doc.name)
            self.assertIn("the page stays as it is", self.keel("sheep", self.doc, rc=1).stderr)
            adopted, space = self.pin()["saves"][0], self.pin()["space"]
            self.assertIs(adopted["source_team"], False)
            # First the adopting host commits, then the raw-drain host does: recover the other shape each time.
            receipt, pending = (adopted, raw) if seq == 1 else (raw, adopted)
            self.pin(saves=[receipt])
            with contextlib.redirect_stdout(io.StringIO()):
                self.k.sheep_pull(self.key, write=True, plumb=True, separate_saves=True, wake_park=False)
            tip = git("rev-parse", "refs/heads/claude/ds", at=self.top)
            self.assertIn("Saved-Event: " + self.k.save_event_id(space, receipt), git("show", "-s", "--format=%B", tip, at=self.top))
            # A second host or interrupted pin write can retain both shapes, without any local progress.
            self.pin(saves=[pending, receipt], applied={}, applied_at={}, applied_save_commit={})
            with contextlib.redirect_stdout(io.StringIO()):
                self.k.sheep_pull(self.key, write=True, plumb=True, separate_saves=True, wake_park=False)
            self.assertEqual(git("rev-parse", "refs/heads/claude/ds", at=self.top), tip)
            self.assertEqual(self.pin()["saves"], [])
            self.assertEqual(self.pin()["applied"]["D%d" % seq], "B" if seq == 1 else "A")
            self.assertEqual(self.k.save_event_id(space, raw), self.k.save_event_id(space, dict(adopted, source_team=True)))

    def test_pageless_mirror_only_source(self):
        """No primary object is needed for an empty pin or a Save settled by the selected mirror source."""
        self.save(D1="B")
        self.drain()
        raw = self.pin()["saves"][0]
        lost = self.k.page_lost(self.pin(), self.pin()["space"])
        mirror = T / "poll-mirror"
        git("clone", "-q", "--no-local", str(self.top), str(mirror), at=T)
        text = DOC.replace("Typo here.", "Mirror-only source.") + "\n" + self.settlement(raw) + "\n"
        (mirror / "docs/ds.md").write_text(text)
        git("add", "docs/ds.md", at=mirror)
        git("commit", "-qm", "mirror-only source", at=mirror)
        tip = git("rev-parse", "HEAD", at=mirror)
        self.assertNotEqual(self.k.git(self.top, "cat-file", "-e", tip, check=False).returncode, 0)
        for carried in ([], [raw]):
            self.k.update_pin(self.key, lambda q: dict(lost, saves=carried))
            if not carried:
                self.assertIsNone(self.k.adopt_page(self.top, "claude/ds", "docs/ds.md", self.key, self.name, ref=tip))
            with contextlib.redirect_stderr(io.StringIO()):
                _, sha, did = self.k.sheep_blob(self.key, ref="refs/heads/claude/ds", gd=mirror)
            self.assertEqual((sha, did, self.pin()["sha"], self.pin()["saves"]), (tip, True, tip, carried))
            self.assertIn("Mirror-only source.", (T / "page.html").read_text())
            self.assertEqual(self.doc.read_text(), DOC)

    def test_loss_diagnostics_stay_whole(self):
        self.save(D1="B")
        self.drain()
        self.commit("typo", "Typo here.", "Fixed here.")
        message = "Saves wait — run %s, then deploy again" % self.k.pull_command(self.key, self.doc)
        with patch.object(self.k, "sheep_blob", side_effect=self.k.DeployHeld(message)):
            rows = self.k.lookout_redeploy({self.key: {}}, self.k.pins(), False)
        self.assertIn(message, rows[0])
        with patch.object(self.k, "sheep_blob", side_effect=self.k.Stop("x" * 180)):
            rows = self.k.lookout_redeploy({self.key: {}}, self.k.pins(), False)
        self.assertIn("x" * 120, rows[0])
        self.assertNotIn("x" * 121, rows[0])
        self.pin(space=None, old_space=self.pin()["space"])
        with patch.object(self.k, "form_url") as form, contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.k.line_one(self.doc), 1)
        form.assert_not_called()
        self.assertNotIn("[course]", out.getvalue())
        self.assertIn(self.k.pull_command(self.key, self.doc), err.getvalue())

    def test_line_pageless_save_holds_without_key_or_cli(self):
        """Every handover owes recovery before any blank form, including deadline and keyless roads."""
        self.save(D1="B")
        self.drain()
        lost, sv = self.pin()["space"], self.pin()["saves"][0]
        self.pin(space=None, old_space=lost)
        before = self.pin()
        for key, cli in ((None, None), (None, str(T / "spacesheep")), ("k1", None)):
            for deadline in (None, time.time() + 20):
                with self.subTest(key=key, cli=cli, deadline=deadline), \
                        patch.object(self.k, "sheep_key", return_value=key), patch.object(self.k, "sheep_bin", return_value=cli), \
                        patch.object(self.k, "form_url") as form, patch.object(self.k, "sheep") as deploy, \
                        contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                    plan = self.k.line_plan(self.doc)
                    self.assertEqual((plan["owed"]["course"], plan["owed"]["space"]), (None, None))
                    self.assertEqual(self.k.line_one(self.doc, deadline=deadline), 1)
                form.assert_not_called()
                deploy.assert_not_called()
                self.assertNotIn("[course]", out.getvalue())
                self.assertIn(self.k.pull_command(self.key, self.doc), err.getvalue())
                self.assertEqual(self.pin(), before)
        torn = self.k.Stop("keel's pins do not read")
        with patch.object(self.k, "pins_strict", side_effect=torn), patch.object(self.k, "form_url") as form, \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.k.line_one(self.doc), 1)
        form.assert_not_called()
        self.assertIn(str(self.doc), out.getvalue())
        self.assertIn(str(torn), err.getvalue())
        with patch.object(self.k, "pins_strict", side_effect=torn):
            self.assertEqual(self.k.line_lost_hold(self.k.line_plan(self.doc), "private"), "private; also: %s" % torn)
        with patch.object(self.k, "mirror_target", return_value=(None, "private list refused")), \
                patch.object(self.k, "form_url") as form, contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.k.line_one(self.doc), 1)
        form.assert_not_called()
        self.assertIn("private list refused", err.getvalue())
        self.assertNotIn("sheep pull", err.getvalue())
        self.doc.write_text(DOC + "\n" + self.settlement(sv) + "\n")
        with patch.object(self.k, "sheep_key", return_value=None), patch.object(self.k, "form_url") as form, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.k.line_one(self.doc), 1)
        form.assert_not_called()
        self.commit("settled")
        # No waiting words: the existing keyless fallback remains available, even with settled or approval-only carry.
        for carry in ([], [sv], [dict(sv, data={"approve": True})]):
            self.pin(saves=carry)
            with patch.object(self.k, "sheep_key", return_value=None), \
                    patch.object(self.k, "form_url", return_value=("http://127.0.0.1:9/form/", None)) as form, \
                    contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(self.k.line_one(self.doc), 0)
            form.assert_called_once()
            self.assertIn("[course]", out.getvalue())

    def test_pageless_plumbing_never_recreates_a_spent_branch(self):
        """The printed recovery refuses a deleted origin ref, even though its local branch survives."""
        self.save(D1="B")
        self.drain()
        self.pin(space=None, old_space=self.pin()["space"])
        git("checkout", "-q", "--detach", at=self.top)
        before, tip = self.pin(), git("rev-parse", "refs/heads/claude/ds", at=self.top)
        origin = T / (self.name + ".git")
        command = self.k.pull_command(self.key, None, {"top": self.top})
        git("update-ref", "-d", "refs/heads/claude/ds", at=origin)
        command = next(c for c in re.findall(r"`([^`]+)`", command) if " sheep pull " in c)
        r = subprocess.run(["bash", "-c", command], cwd=T, capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("Saves stay pending; follow the current Routed owner or take the correction through review", r.stderr)
        self.assertEqual(self.pin(), before)
        self.assertEqual(git("rev-parse", "refs/heads/claude/ds", at=self.top), tip)
        self.assertNotEqual(self.k.git(origin, "rev-parse", "--verify", "refs/heads/claude/ds", check=False).returncode, 0)

    def test_pageless_plumbing_leases_the_verified_origin_tip(self):
        """A deletion after fetch also refuses the push, preserving the Save and its stranded commit."""
        self.save(D1="B")
        self.drain()
        self.pin(space=None, old_space=self.pin()["space"])
        git("checkout", "-q", "--detach", at=self.top)
        before, tip = self.pin(), git("rev-parse", "refs/heads/claude/ds", at=self.top)
        origin, commit = T / (self.name + ".git"), self.k.plumb_commit
        def deleted(loc, *a, **kw):
            self.assertTrue(loc["origin_only"])
            git("update-ref", "-d", "refs/heads/claude/ds", at=origin)
            return commit(loc, *a, **kw)
        with patch.object(self.k, "plumb_commit", deleted), contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(self.k.Stop, "not pushed"):
            self.k.sheep_pull(self.key, write=True, plumb=True, wake_park=False)
        self.assertEqual(self.pin()["saves"], before["saves"])
        self.assertEqual(git("rev-parse", "refs/heads/claude/ds", at=self.top), tip)
        self.assertNotEqual(self.k.git(origin, "rev-parse", "--verify", "refs/heads/claude/ds", check=False).returncode, 0)
        pending = git("for-each-ref", "--format=%(objectname)", "refs/keel/pending/claude/ds/", at=self.top)
        self.assertEqual(self.k.answers_of(git("show", pending + ":docs/ds.md", at=self.top))[0]["D1"], "B")

    def lose(self, **items):
        """A Save drained, then its page deleted: the deploy that finds out holds."""
        self.save(**items)
        self.drain()
        self.commit("typo", "Typo here.", "Fixed here.")
        (T / ("lost-" + self.pin()["space"])).touch()
        return self.keel("sheep", self.doc, rc=1).stderr

    def route(self, space):
        self.doc.write_text(self.doc.read_text().replace("# Deploy saves\n", "# Deploy saves\n\nRouted: claude/ds · page %s · 2026-12-24\n" % space))
        self.commit("routed")

    def answers(self):
        return {d: a for d, a in self.k.answers_of(self.doc.read_text())[0].items() if a.strip()}

    def test_a_held_docs_saves_follow_a_rename_and_a_landing(self):
        self.lose(D1="B")
        old = self.key
        git("mv", "docs/ds.md", "docs/new.md", at=self.top)
        self.doc = self.doc.with_name("new.md")
        self.commit("renamed")
        self.key = old.replace("ds.md", "new.md")
        said = self.keel("sheep", self.doc, rc=1).stderr
        self.assertIn("the Saves that wait from it are this doc's now", said)
        self.assertIn("no new page goes up", said)
        self.assertEqual((len(self.pin()["saves"]), self.k.pins()[old]["moved_to"], self.k.pins()[old].get("saves")), (1, self.key, None))
        branch, held, before = self.key, self.pin(), json.loads((T / "sheep" / "sheep.json").read_text())
        git("checkout", "-q", "-B", "main", at=self.top)
        git("push", "-qf", "origin", "main", at=self.top)
        self.key = self.key.replace("@claude/ds:", "@main:")
        for own in ({}, {"space": "sp-main", "url": "https://spacesheep.dev/@sam/sp-main", "saves": [dict(held["saves"][0], seq=5, space="sp-main")]}):
            (T / "sheep" / "sheep.json").write_text(json.dumps(dict(before, **({self.key: dict(own, repo_path=str(self.top))} if own else {}))))
            if own:   # main's own page stays, with both rooms' Saves
                with contextlib.redirect_stderr(io.StringIO()):
                    self.k.adopt_page(self.top, "main", "docs/new.md", self.key, self.name)
            else:
                self.assertIn("through a PR", self.keel("sheep", self.doc, rc=1).stderr)
            pin = self.pin()
            self.assertEqual((pin.get("space"), [sv["seq"] for sv in pin["saves"]]), ("sp-main", [5, 1]) if own else (None, [1]))
            self.assertEqual(self.k.pins()[branch]["moved_to"], self.key)
            read = self.keel("sheep", "pull", self.doc).stdout   # the printed preview shows the words and the time to settle
            self.assertIn('waits: Save %s: {"items": {"D1": "B"}}' % held["saves"][0]["data"]["savedAt"], read)
        git("checkout", "-q", "claude/ds", at=self.top)   # the old doc hands over no empty link while main has no page
        (T / "sheep" / "sheep.json").write_text(json.dumps(dict(before, **{branch: dict(before[branch], moved_to=self.key, saves=[], old_space=None),
                                                                           self.key: dict(repo_path=str(self.top), old_space="sp-1", saves=held["saves"])})))
        for env in ({}, {"SPACESHEEP_KEY": ""}):
            said = self.keel("line", self.doc, rc=1, env=env)
            self.assertNotIn("[course]", said.stdout)
            self.assertIn(self.key, said.stderr)

    def test_a_routed_lost_docs_saves_follow_a_rename(self):
        """The Routed: line names the page an earlier pin lost: the new pin is held, never seeded with it; keyless too."""
        self.route("sp-routed")
        self.keel("sheep", self.doc)
        self.lose(D1="B")
        old, sent = self.key, (T / "sent").read_text()
        git("mv", "docs/ds.md", "docs/new.md", at=self.top)
        self.doc = self.doc.with_name("new.md")
        self.commit("renamed")
        self.key = old.replace("ds.md", "new.md")
        with patch.object(self.k, "sheep_key", return_value=None), patch.object(self.k, "form_url") as form, \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.k.line_one(self.doc), 1)
        form.assert_not_called()
        command = next(c for c in re.findall(r"`([^`]+)`", err.getvalue()) if " sheep " in c)
        r = subprocess.run(["bash", "-c", command], cwd=T, capture_output=True, text=True, env=dict(os.environ, SPACESHEEP_KEY=""))
        self.assertEqual((r.returncode, "no new page goes up" in r.stderr), (1, True), r.stdout + r.stderr)
        self.assertEqual((self.pin().get("space"), len(self.pin()["saves"]), (T / "sent").read_text()), (None, 1, sent))
        self.run_recovery(r.stderr)
        self.assertEqual(self.answers(), {"D1": "B"})

    def test_a_landing_beside_mains_own_page_keeps_what_was_applied(self):
        """No origin: the second Save of one page load is the owner's newer word, not git's change; an unstamped one is set aside."""
        self.save(D1="B")
        self.keel("sheep", "pull", self.doc, "--write")
        self.lose(seq=2, D1="A")
        git("remote", "remove", "origin", at=self.top)
        git("branch", "-f", "main", at=self.top)
        git("checkout", "-q", "main", at=self.top)
        old, self.key = self.key, self.key.replace("@claude/ds:", "@main:")
        self.k.update_pin(old, lambda q: dict(q, team_miss={"space": "sp-miss"}, applied=dict(q["applied"], D2="B"), applied_at=dict(q["applied_at"], D2=1)))
        self.k.update_pin(self.key, lambda q: dict(repo_path=str(self.top), space="sp-main", url="https://spacesheep.dev/@sam/sp-main", team_miss={"space": "sp-x", "drained": True},
                                                       applied={"D1": "A", "D2": "A", "D3": "A"}, applied_at={"D1": 1, "D2": 9}))
        with contextlib.redirect_stderr(io.StringIO()):
            self.k.adopt_page(self.top, "main", "docs/ds.md", self.key, self.name)
        pin = self.pin()
        self.assertEqual((pin["space"], pin["applied"], pin["team_miss"], pin.get("adopted_from")), ("sp-main", {"D1": "B", "D2": "A", "D3": "A"}, {"space": "sp-miss"}, None))
        self.pin(team_miss=None, saves=pin["saves"] + [{"seq": 7, "at": "2026-12-24T10:07:00Z", "space": pin["saves"][0]["space"], "data": {"items": {"D2": "A"}}}])
        with patch.object(self.k, "page_saves_outcome") as outcome, contextlib.redirect_stdout(io.StringIO()):
            self.k.settle_save(self.doc, "7", "landed")
        self.assertEqual([r["seq"] for r in outcome.call_args.args[2]["refused"]], [7])
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual((self.answers()["D1"], self.pin()["saves"]), ("A", []))

    def rename(self, name):
        was, self.key = self.key, self.key.replace(self.doc.name, name)
        git("mv", "docs/" + self.doc.name, "docs/" + name, at=self.top)
        self.doc = self.doc.with_name(name)
        self.commit("renamed")
        return was

    def held_line(self):
        """`keel line` with no key: a gap, no form, and what it says."""
        with patch.object(self.k, "sheep_key", return_value=None), patch.object(self.k, "form_url", return_value=("http://127.0.0.1:9/", None)) as form, \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.k.line_one(self.doc), 1)
        form.assert_not_called()
        self.assertNotIn("[course]", out.getvalue())
        return err.getvalue()

    def test_a_dropped_rename_gives_the_saves_back(self):
        """The successor's path is gone, so no pull of it can run: the old doc takes its Saves back, edited since or not."""
        self.lose(D1="B")
        for undo in ("reset", "back"):
            was, doc = self.key, self.doc
            self.rename("moved.md")
            self.keel("sheep", self.doc, rc=1)
            detached = T / ("detached-" + undo)
            git("worktree", "add", "-q", "--detach", str(detached), at=self.top)
            with patch.object(self.k, "pins_strict", return_value={was: dict(self.pin(), moved_to=None), self.key: {}}):
                plan = self.k.line_plan(detached / "docs/moved.md")   # the command names the checkout that can run it
                self.assertIn("sheep %s" % self.k.shlex.quote(str(self.doc)), plan["lost_hold"])
            git("worktree", "remove", "--force", str(detached), at=self.top)
            if undo == "reset":
                git("reset", "-q", "--hard", "HEAD~1", at=self.top)
                git("push", "-qf", "origin", "claude/ds", at=self.top)
                self.key, self.doc = was, doc
            else:
                self.rename("ds.md")
            self.assertIn("which moves them to this doc", self.held_line())
            said = self.keel("sheep", self.doc, rc=1).stderr
            self.assertIn(self.k.pull_command(self.key, self.doc), said)
            self.assertEqual((len(self.pin()["saves"]), self.pin().get("moved_to")), (1, None))
        self.run_recovery(said)
        self.assertEqual(self.answers(), {"D1": "B"})

    def test_a_rename_on_main_gives_no_saves_back(self):
        """The branch landed and main renamed the doc: main's Save is main's, never the old branch copy's again."""
        self.lose(D1="B")
        branch, doc = self.key, self.doc
        git("checkout", "-q", "-B", "main", at=self.top)
        git("push", "-qf", "origin", "main", at=self.top)
        self.key = landed = branch.replace("@claude/ds:", "@main:")
        self.keel("sheep", self.doc, rc=1)
        self.assertEqual(len(self.pin()["saves"]), 1)
        self.rename("archive.md")
        git("checkout", "-q", "claude/ds", at=self.top)
        self.keel("sheep", doc, rc=1)
        old = self.k.pins()[branch]
        self.assertEqual((old["moved_to"], old.get("saves") or [], len(self.k.pins()[landed]["saves"])), (landed, [], 1))

    def test_an_old_doc_hands_over_no_dead_link(self):
        """Its pin kept the page's address: worth nothing once the successor lost that page, or holds one not up yet."""
        gone = self.pin()["space"]
        was = self.rename("new.md")
        self.keel("sheep", self.doc)
        kept, pin = self.k.pins()[was], self.pin()
        self.assertIsNone(self.k.moved_hold(was, kept, self.top))
        for state, words in ((dict(space=None, url=None, old_space=gone, saves=[{"seq": 1}]), "sheep pull"),
                             (dict(space="sp-r2", url=None), "has not gone up"), (dict(space=gone, url=None), None)):
            self.k.update_pin(self.key, lambda q: dict(pin, **state))
            held = self.k.moved_hold(was, kept, self.top)
            self.assertIn(words, str(held)) if words else self.assertIsNone(held)

    def test_an_earlier_lost_page_is_asked_for_past_settled_carry(self):
        """Carry that no longer waits hides no earlier pin's Save, and an adoption that cannot run holds the doc."""
        self.lose(D1="B")
        was, sent = self.rename("new.md"), (T / "sent").read_text()
        lone = {"seq": 4, "space": "sp-x", "data": {"approve": True}}
        before = self.k.pins()[was]
        self.k.update_pin(self.key, lambda q: dict(repo_path=str(self.top), old_space="sp-x", saves=[lone]))
        self.held_line()
        self.k.update_pin(was, lambda q: dict(q, team_miss={"space": "sp-m1"}))
        self.k.update_pin(self.key, lambda q: dict(q, team_miss={"space": "sp-m2"}))
        self.assertIn("both docs hold an undrained miss", self.keel("sheep", self.doc, rc=1).stderr)
        self.k.update_pin(was, lambda q: before)
        self.k.update_pin(self.key, lambda q: dict(q, team_miss=None))
        self.keel("sheep", self.doc, rc=1)
        self.assertEqual(([sv["seq"] for sv in self.pin()["saves"]], (T / "sent").read_text()), ([4, 1], sent))

    def test_a_bare_save_is_named_by_its_page(self):
        bare = lambda space, d: {"seq": 7, "at": "2026-12-24T10:0%s:00Z" % d, "space": space, "data": {"items": {"D" + d: "A"}}}
        self.pin(space=None, old_space="sp-b", saves=[bare("sp-a", "1"), bare("sp-b", "2")])
        said = self.keel("settle", self.doc, "save:7", "--why", "landed", rc=1).stderr
        self.assertIn("'save:seq 7@sp-a'", said)
        self.keel("settle", self.doc, "save:seq 7@sp-b", "--why", "landed")
        self.assertEqual(([w["space"] for w in self.pin()["saves"]], self.pin()["refused_saves"][0]["space"]), (["sp-a"], "sp-b"))
        self.pin(space="sp-live", saves=[bare("sp-live", "3"), bare("sp-a", "1"), dict(bare("sp-live", "2"), data={"items": {}, "savedAt": "2026-12-24T10:02:00Z"})])
        said = self.keel("settle", self.doc, "save:7", "--why", "landed", rc=1).stderr
        for sv, by in zip(self.pin()["saves"], (self.k.source_save_id, lambda sv: "seq 7", self.k.source_save_id)):   # one number on one page: the event
            self.assertIn("'save:%s@%s'" % (by(sv), sv["space"]), said)
        self.keel("settle", self.doc, "save:seq 7@sp-a", "--why", "landed")
        self.assertEqual([w["space"] for w in self.pin()["saves"]], ["sp-live", "sp-live"])

    def test_a_save_keeps_its_page_through_every_move(self):
        """Its rule is bound when its page is given up, so a later loss knows it (a pin from before that too); one never
        stamped is the lost page's."""
        self.save(D1="B")
        self.drain()
        lost = self.pin()["space"]
        for at in ("sp-r1", "sp-r2"):
            self.doc.write_text(re.sub(r"\n\nRouted:.*", "", self.doc.read_text()))
            self.route(at)
            self.assertIn("the page stays as it is", self.keel("sheep", self.doc, rc=1).stderr)
        self.assertIs(self.pin()["saves"][0]["source_team"], False)
        self.pin(gave_up_space=lost, saves=[{k: v for k, v in self.pin()["saves"][0].items() if k != "source_team"}] + [
            {"seq": 2, "at": "2026-12-24T10:02:00Z", "from": "sam", "data": {"items": {"D2": "A"}, "savedAt": "x"}}])
        (T / "lost-sp-r2").touch()
        self.commit("typo", "Typo here.", "Fixed here.")
        self.keel("sheep", self.doc, rc=1)
        self.assertEqual([sv.get("source_team") for sv in self.pin()["saves"]], [False, False])
        self.pin(saves=[{k: v for k, v in sv.items() if sv["seq"] == 1 or k not in ("space", "source_team")} for sv in self.pin()["saves"]])
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual((self.answers(), self.pin()["saves"]), ({"D1": "B", "D2": "A"}, []))

    def test_a_fenced_docs_stranger_stays_refused_after_a_rename(self):
        """The viewer policy moves with the Save: the pin alone names no Team."""
        self.save(who="stranger", D1="B")
        self.drain()
        old = self.key
        git("mv", "docs/ds.md", "docs/new.md", at=self.top)
        self.doc = self.doc.with_name("new.md")
        self.commit("renamed")
        self.key = old.replace("ds.md", "new.md")
        with patch.object(self.k, "gate_fenced", return_value="docs is private — it is never mirrored"), contextlib.redirect_stderr(io.StringIO()):
            with patch.object(self.k, "fence_unread", return_value="the scope registry does not read"), self.assertRaisesRegex(self.k.DeployHeld, "registry"):
                self.k.adopt_page(self.top, "claude/ds", "docs/new.md", self.key, self.name)
            self.k.adopt_page(self.top, "claude/ds", "docs/new.md", self.key, self.name)
            self.assertIs(self.pin()["saves"][0]["source_team"], True)
        lost = self.k.page_lost(dict(self.pin(), let_go=[self.pin()["space"]], saves=[dict(self.pin()["saves"][0], source_team=False)]), self.pin()["space"])
        self.pin(**dict(lost, space=None))
        with contextlib.redirect_stdout(io.StringIO()):
            self.k.sheep_pull(self.doc, write=True, wake_park=False)
        self.assertEqual((self.answers(), len(self.pin()["refused_saves"]), self.pin()["saves"]), ({}, 1, []))

    def test_a_live_page_takes_saves_of_the_page_before_it(self):
        """A pin moved by its Routed: line, or reading a missed page first, never stops on where a Save came from."""
        self.save(D1="B")
        self.drain()
        own = self.pin()["space"]
        self.route("sp-routed")
        self.assertIn("the page stays as it is", self.keel("sheep", self.doc, rc=1).stderr)
        self.assertEqual((self.pin()["space"], self.pin()["gave_up_space"]), ("sp-routed", own))
        self.save(seq=2, D2="A")
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual((self.answers(), self.pin()["saves"]), ({"D1": "B", "D2": "A"}, []))
        self.pin(saves=[{"seq": 9, "at": "2026-12-24T10:09:00Z", "from": "sam", "space": "sp-elsewhere", "data": {"items": {"D3": "B"}}}])
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual((self.answers()["D3"], self.pin()["saves"]), ("B", []))

    def test_a_routed_page_is_not_lost(self):
        """A pin that only drained the Routed: page has no space: that page is up, and a Save without one still leaves."""
        self.route("sp-routed")
        sv = {"seq": 1, "at": "2026-12-24T10:01:00Z", "from": "sam", "data": {"items": {"D1": "B"}, "savedAt": "2026-12-24T10:01:00Z"}}
        fresh = lambda: self.k.update_pin(self.key, lambda q: dict(repo_path=str(self.top), saves=[sv]))
        fresh()
        self.assertIsNone(self.k.line_plan(self.doc)["lost_hold"])
        self.assertIn("the page stays as it is", self.keel("sheep", self.doc, rc=1).stderr)
        self.assertEqual(self.pin()["space"], "sp-routed")
        fresh()
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual((self.answers(), self.pin()["saves"]), ({"D1": "B"}, []))

    def test_only_a_recovery_pull_needs_origins_tip(self):
        self.lose(D1="B")
        git("commit", "-q", "--allow-empty", "-m", "not pushed", at=self.top)
        git("checkout", "-q", "--detach", at=self.top)
        self.assertFalse(self.k.plumb_where(self.key)["origin_only"])   # Helm's board drain
        with self.assertRaisesRegex(self.k.Stop, "ahead of origin"):
            self.k.plumb_where(self.key, recover=True)
        for why, more in (("the branch could not be read (offline); saved words wait for retry", False), ("the branch is absent from origin", True)):
            with patch.object(self.k, "landed_answer_refusal", return_value=(why, False)), self.assertRaises(self.k.Stop) as held:
                self.k.plumb_where(self.key, recover=True)
            self.assertEqual("through review" in str(held.exception), more)

    def test_a_bare_save_on_a_published_main_is_set_aside(self):
        self.lose(D1="B")
        sv = self.pin()["saves"][0]
        git("checkout", "-q", "-B", "main", at=self.top)
        git("push", "-qf", "origin", "main", at=self.top)
        self.key = self.key.replace("@claude/ds:", "@main:")
        bare = dict(sv, data={"items": {"D1": "B"}})
        self.k.update_pin(self.key, lambda q: dict(repo_path=str(self.top), old_space=sv["space"], saves=[bare, dict(sv, seq=2)]))
        said = self.keel("sheep", self.doc, rc=1).stderr
        command = next(c for c in re.findall(r"`([^`]+)`", said) if " settle " in c).replace("<n>", "1").replace("<why>", "landed")
        r = subprocess.run(["bash", "-c", command], cwd=T, capture_output=True, text=True)
        self.assertEqual((r.returncode, '"D1": "B"' in r.stdout), (0, True), r.stdout + r.stderr)
        pin = self.pin()
        self.assertEqual(([w["seq"] for w in pin["saves"]], pin["refused_saves"][0]["why"], pin["bare_saves"][0]["refused"]), ([2], "landed", True))
        self.assertNotIn(" settle ", self.keel("sheep", self.doc, rc=1).stderr)
        self.assertEqual(git("status", "--porcelain", at=self.top), "")

    def test_a_stale_ref_kept_by_a_lock_says_so(self):
        self.lose(D1="B")
        git("checkout", "-q", "--detach", at=self.top)
        plan, kept = self.k.line_plan(self.doc), self.k.Kept("git could not drop the stale ref")
        self.assertTrue(plan["lost_hold"])
        with patch.object(self.k, "line_plan", return_value=dict(plan, slug="o/r", owed=dict(plan["owed"], github=None))), patch.object(self.k, "on_github", return_value=(kept, None)), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.k.line_one(self.doc), 1)
        self.assertNotIn("sheep pull", err.getvalue())
        self.assertIn("no course — " + kept, err.getvalue())


    # ---- S15: a receipt no page has shown yet
    PICK = ("  ➤ Recommended: A\n  ➤ Answer:\n\n- **D2", "  ➤ Recommended: A\n  ➤ Answer:\n\n  B\n\n- **D2")

    def at(self, n):
        return "2026-12-24T10:%02d:00Z" % n

    def held_pull(self, *a):
        """A pull whose own redeploy the server refuses, on either upload road: its receipt stays on the pin."""
        (T / "busy").touch()
        said = self.keel("sheep", "pull", self.doc, "--write", *a).stdout
        (T / "busy").unlink()
        self.assertIn("receipt: not redeployed (", said)
        self.assertNotEqual(self.pin()["receipt"], self.pin().get("receipt_shown"))
        return self.told()

    def told(self, r=None):
        """A receipt as (Saves taken, Saves refused, items kept)."""
        r = r or self.pin()["receipt"]
        return r["saves"], [x["saved"] for x in r["refused"]], [k.split(" ")[0] for k in r["kept"]]

    def served(self):
        """The receipt in the page a reader opens."""
        return json.loads(html.unescape(re.search(r'data-receipt="([^"]*)"', (T / "page.html").read_text()).group(1)))

    def sent(self):
        return len((T / "sent").read_text().split())

    def shows(self):
        """An explicit deploy puts the pin's receipt up once; the next one sends nothing."""
        n = self.sent()
        self.keel("sheep", self.doc)
        self.assertEqual((self.served(), self.pin()["receipt_shown"], self.sent()), (self.pin()["receipt"],) * 2 + (n + 1,))
        self.keel("sheep", self.doc)
        self.assertEqual(self.sent(), n + 1)

    def look(self, dry=False):
        with contextlib.redirect_stderr(io.StringIO()):
            return self.k.lookout_redeploy({self.key: {}}, self.k.pins(), dry)

    def test_a_held_receipt_reaches_the_page_with_the_next_pull(self):
        """A refusal and a kept answer outlive two failed redeploys and the pull between them, show once, then go."""
        self.commit("git answers", *self.PICK)
        self.save(D1="A", D2="A")
        self.save(seq=2, D3="B\n\n- **D1 — Again?** x")
        self.assertEqual(self.held_pull(), ([self.at(1)], [self.at(2)], ["D1"]))
        self.assertNotIn(self.at(2), (T / "page.html").read_text())
        self.save(seq=3, D3="B")
        self.assertEqual(self.held_pull(), ([self.at(3)], [self.at(2)], ["D1"]))
        self.assertNotIn(self.at(2), (T / "page.html").read_text())
        self.shows()
        self.assertEqual((self.told(self.served()), self.answers()), (([self.at(3)], [self.at(2)], ["D1"]), {"D1": "B", "D2": "A", "D3": "B"}))
        self.save(seq=4)
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual((self.told(), self.told(self.served())), (([self.at(4)], [], []),) * 2)

    def test_a_held_receipt_goes_up_though_the_doc_is_unchanged(self):
        """The pull kept git's answer, so nothing was committed: the lookout retries once, holds on a new Save, then stays quiet."""
        self.commit("git answers", *self.PICK)
        self.keel("sheep", self.doc)
        self.save(D1="A")
        head = git("rev-parse", "HEAD", at=self.top)
        self.assertEqual(self.held_pull(), ([self.at(1)], [], ["D1"]))
        was, n = self.pin(), self.sent()
        self.assertEqual(self.look(dry=True), ["%s: would redeploy at %s" % (self.key, head[:7])])
        self.assertEqual((self.pin()["receipt"], self.pin().get("receipt_shown"), self.sent()), (was["receipt"], was.get("receipt_shown"), n))
        # with a new Save waiting, the lookout's retry holds and leaves receipt_shown as it was
        self.save(seq=2, D1="A")
        self.keel("sheep", "pull", self.doc)
        with self.held():
            self.assertIn(self.command(), self.look()[0])
        self.assertEqual(self.pin().get("receipt_shown"), was.get("receipt_shown"))
        # once nothing waits, the lookout retries the unshown receipt once and then falls silent
        self.pin(saves=[])
        Room.events = Room.events[:1]
        self.assertEqual(self.look(), ["%s: redeployed at %s" % (self.key, head[:7])])
        self.assertEqual((self.told(self.served()), self.pin()["receipt_shown"], git("rev-parse", "HEAD", at=self.top)),
                         (([self.at(1)], [], ["D1"]), self.pin()["receipt"], head))
        self.assertEqual((self.look(dry=True), self.look()), ([], []))
        # a non-Approve foreign Team pin (same-name clone owned elsewhere) with an unshown receipt is never retried here
        self.pin(team="team-a", checkout=str(self.top.parent / "other" / ".git"), receipt_shown=None)
        with patch.object(self.k, "sheep_blob", side_effect=AssertionError("must not redeploy foreign Team pin")):
            self.assertEqual((self.look(dry=True), self.look()), ([], []))

    def test_an_answer_the_doc_kept_and_the_owner_then_gave_is_not_untaken(self):
        self.commit("git answers", *self.PICK)
        self.save(D1="A", D2="A")
        self.assertEqual(self.held_pull()[2], ["D1"])
        self.save(seq=2, D1="A", D3="A")
        self.assertEqual(self.held_pull()[2], ["D1"])   # kept again: one line, the newer reason
        self.keel("sheep", self.doc)
        self.pin(receipt_shown=None)
        self.shown = self.pin()["sha"]   # the page now shows git's answer, and the owner changes it
        self.save(seq=3, D1="A")
        self.assertEqual(self.held_pull(), ([self.at(3)], [], []))
        self.shows()
        self.assertEqual(self.answers()["D1"], "A")

    def test_a_repeat_carries_what_no_page_has_shown(self):
        """Another host took the Save in, so this pull adds nothing (held S1's save_the_doc_already_holds)."""
        self.commit("taken elsewhere", *self.PICK)
        self.keel("sheep", self.doc)
        self.shown = self.pin()["sha"]
        old = {"at": "2026-12-24T03:00:00-08:00", "saves": [], "what": "D2", "kept": ["D3 (git changed it)"], "priority": "low",
               "refused": [{"saved": self.at(0), "why": "x"}]}
        late = dict(old, saves=[self.at(30)], approved="2026-12-24", kept=[])
        for seq, was, shown, want, what in ((1, old, None, ([self.at(1)], [self.at(0)], ["D3"]), "nothing new"),
                                            (2, old, old, ([self.at(2)], [], []), "nothing new"),
                                            (3, late, None, ([self.at(3), self.at(30)], [self.at(0)], []), "D2"),
                                            (4, late, late, ([self.at(4), self.at(30)], [self.at(0)], []), "D2"),
                                            (5, dict(late, saves=["2999-01-01T00:00:00Z"]), None, ([self.at(5)], [self.at(0)], []), "nothing new"),
                                            (6, dict(late, saves=["2026-99-99T00:00:00Z"]), None, ([self.at(6)], [self.at(0)], []), "nothing new")):
            self.pin(receipt=was, receipt_shown=shown)
            self.save(seq=seq, D1="B")
            head = git("rev-parse", "HEAD", at=self.top)
            self.keel("sheep", "pull", self.doc, "--write")
            got = self.served()
            self.assertEqual((self.told(got), got["what"].split(" (")[0], got["priority"]), (want, what, "normal"), seq)
            self.assertEqual((got.get("approved"), got), (None, self.pin()["receipt"]))   # the doc holds no approval
            self.assertEqual(git("rev-parse", "HEAD", at=self.top), head)

    def test_a_pass_that_read_before_a_pull_keeps_its_receipt(self):
        """The Save was judged meanwhile: neither the lookout's late verdict nor a second pull's replaces that receipt."""
        self.save(D1="B")
        self.drain()
        ev = {"doc": self.key, "space": self.pin()["space"]}
        sv, words = self.pin()["saves"][0], []
        late = {"at": "2026-12-24T12:00:00Z", "saves": [], "what": "nothing", "kept": [], "refused": [{"saved": self.at(1), "why": "late", "approve": True}]}
        real = self.k.merge

        def race(*a, **kw):   # another pull takes it in between this one's read and its write
            if not words:
                words.append(1)
                self.keel("sheep", "pull", self.doc, "--write")
                self.save(seq=2, D2="A")
                self.keel("sheep", "pull", self.doc, "--write")
                words.append(self.pin()["receipt"])
            return real(*a, **kw)
        with patch.object(self.k, "merge", race), contextlib.redirect_stdout(io.StringIO()), contextlib.suppress(self.k.Stop):
            self.k.sheep_pull(self.doc, write=True)
        self.assertEqual((self.pin()["receipt"], self.told()[0]), (words[1], [self.at(2)]))
        Room.posts.clear()
        self.k._approve_let_go(ev, sv, late, [dict(sv, why="late")])
        self.assertEqual((self.pin()["receipt"], self.pin().get("refused_saves") or [], Room.posts), (words[1], [], []))
        self.pin(saves=[sv], receipt_shown=None)
        with contextlib.redirect_stdout(io.StringIO()):
            self.k._approve_let_go(ev, sv, late)
        self.assertEqual((self.told(), self.pin()["saves"], Room.posts), (([self.at(2)], [self.at(1)], []), [], ["live_push"]))
        self.assertIsNone(self.pin()["receipt_shown"])   # a push reaches open tabs; no page has shown it

    def approve(self, seq, seal=None):
        """An Approve the page sent: sealed on the doc as it stands, else on SEAL."""
        self.save(seq=seq)
        Room.events[-1]["data"].update(items={}, approve=True, seal=seal or self.k.seal(self.doc.read_text()))

    def feedback(self, seq, at=None):
        self.save(seq=seq)
        Room.events[-1]["data"].update(feedback="word %d" % seq, savedAt=self.at(at or seq))

    def approvable(self):
        text = self.doc.read_text().replace("# Deploy saves\n", "# Deploy saves\n\nStatus: answered — 3 of 3 decisions answered · handed over 2026-12-24\n")
        self.doc.write_text(text.replace("➤ Answer:\n", "➤ Answer: A\n"))
        self.commit("every decision answered")
        self.keel("sheep", self.doc)
        self.shown = self.pin()["sha"]

    def test_a_later_approve_ends_an_older_refusal(self):
        """No page said the first Approve was refused; the owner approved again, and the doc's pages say that alone."""
        self.approvable()
        self.approve(1, "old")
        self.assertEqual(self.held_pull(), ([], [self.at(1)], []))
        self.approve(2)
        self.keel("sheep", "pull", self.doc, "--write")
        date = self.k.approval_of(self.doc.read_text())
        self.assertTrue(date)
        self.assertEqual((self.told(self.served()), self.served()["approved"]), (([self.at(2)], [], []), date))
        # both in one unshown receipt: the approval beside the refusal goes with it, so the next Save brings neither back
        both = {"at": "2026-12-24T03:00:00-08:00", "saves": [self.at(2)], "what": "the approval of " + date, "kept": [], "approved": date,
                "refused": [{"saved": self.at(1), "why": "the doc changed", "approve": True}, {"saved": self.at(0), "why": "x"}]}
        self.pin(receipt=both, receipt_shown=None)
        self.feedback(3)
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual(self.told(self.served()), ([self.at(3)], [self.at(0)], []))
        # refused twice: the later reason alone
        no = {"at": "2026-12-24T12:00:00Z", "saves": [], "what": "nothing", "kept": [], "refused": [{"saved": self.at(5), "why": "D2 is open", "approve": True}]}
        old = dict(no, refused=[{"saved": self.at(4), "why": "the doc changed", "approve": True}])
        self.assertEqual(self.k.receipt_after({"url": "u", "receipt": old}, no), no)
        self.assertEqual(self.told(self.k.receipt_after({"url": "u", "receipt": old}, dict(no, saves=[self.at(5)], refused=[]))),
                         ([self.at(5)], [self.at(4)], []))   # an ordinary Save is no verdict on it

    def test_an_approval_edited_out_does_not_come_back(self):
        """A Save stamped before the Approve arrives after it: the approval's word stays only while the doc holds it."""
        self.approvable()
        self.approve(9)
        self.keel("sheep", "pull", self.doc, "--write")
        date = self.k.approval_of(self.doc.read_text())
        self.keel("sheep", self.doc)
        self.shown = self.pin()["sha"]
        self.feedback(10, at=5)
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual((self.served().get("approved"), self.told()[0]), (date, [self.at(5), self.at(9)]))
        self.commit("the approval goes", " · approved " + date, "")
        self.assertIsNone(self.k.approval_of(self.doc.read_text()))
        self.keel("sheep", self.doc)
        self.shown = self.pin()["sha"]
        self.feedback(11, at=4)
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual((self.served().get("approved"), self.told()[0]), (None, [self.at(4), self.at(5), self.at(9)]))

    def test_a_comment_that_answers_a_kept_item_ends_its_line(self):
        self.commit("git answers", *self.PICK)
        self.save(D1="A", D2="A")
        self.assertEqual(self.held_pull()[2], ["D1"])
        Room.threads = [{"id": "t1", "body": "A", "anchor": "D1", "created_at": "2099-12-24T10:20:00Z"}]
        (T / "busy").touch()
        self.keel("sheep", "pull", self.doc, "--write")
        (T / "busy").unlink()
        self.assertEqual((self.answers()["D1"], self.told()), ("A", ([self.at(1)], [], [])))

    def test_an_older_saves_answer_leaves_the_newest_ones_kept_line(self):
        self.commit("git answers", *self.PICK)
        self.save(seq=5, D1="A", D3="A")
        self.keel("sheep", "pull", self.doc, "--write")
        self.keel("sheep", self.doc)
        self.shown = self.pin()["sha"]
        self.save(seq=6, D1="neither, C")
        Room.events[-1]["data"]["savedAt"] = self.at(3)
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual((self.answers()["D1"], self.told(self.served())), ("neither, C", ([self.at(3), self.at(5)], [], ["D1"])))

    def test_a_refusal_for_a_peers_page_repeats_nothing(self):
        """The lookout's own refusal, where this host lost its page and the Routed: line names another host's."""
        old = {"at": "2026-12-24T03:00:00-08:00", "saves": [], "what": "nothing", "kept": ["D3 (x)"], "refused": [{"saved": self.at(0), "why": "x"}]}
        new = {"at": "2026-12-24T12:00:00Z", "saves": [], "what": "nothing", "kept": [], "refused": [{"saved": self.at(1), "why": "y"}]}
        sv = {"seq": 1, "at": self.at(1), "data": {}}
        for space, want in (("sp-peer", ([], [self.at(1)], [])), ("sp-lost", ([], [self.at(1), self.at(0)], ["D3"]))):
            self.k.update_pin(self.key, lambda q: {"old_space": "sp-lost", "saves": [sv], "receipt": old})
            self.k._approve_let_go({"doc": self.key, "space": space}, sv, new)
            self.assertEqual(self.told(), want)

    def test_a_page_another_host_deploys_repeats_no_old_receipt(self):
        """Known here by the doc's Routed: line alone and pulled by plumbing, so no deploy here says what it has shown."""
        self.route(self.pin()["space"])
        self.commit("git answers", *self.PICK)
        pins = T / "sheep" / "sheep.json"
        clones = Path(os.environ["HOME"]) / "projects"
        clones.mkdir(exist_ok=True)
        (clones / self.name).symlink_to(self.top)
        self.addCleanup((clones / self.name).unlink)
        git("checkout", "-q", "--detach", at=self.top)
        n = self.sent()
        for seq, (stored, items, kept) in enumerate((({}, {"D1": "A"}, ["D1"]), (None, {"D2": "A"}, []), (None, {"D3": "B"}, []),
                                                     # a page of this host's own was lost before the line named that one
                                                     ({self.key: {"old_space": "sp-lost"}}, {"D1": "A"}, ["D1"]), (None, {}, [])), 1):
            if stored is not None:
                pins.write_text(json.dumps(stored))
                Room.events = []
            self.save(seq=seq, **items)
            self.keel("sheep", "pull", self.key, "--write", "--plumb")
            self.assertEqual((self.told(), self.sent(), self.look()), (([self.at(seq)], [], kept), n, []))

    def test_an_ahead_checkout_shows_its_own_receipt(self):
        """The branch holds a commit origin lacks: the lookout leaves the page alone, and the checkout's deploy shows both."""
        self.commit("git answers", *self.PICK)
        self.save(D1="A")
        self.held_pull()
        self.doc.write_text(self.doc.read_text().replace("Typo here.", "Fixed here."))
        git("commit", "-qam", "not pushed", at=self.top)
        self.shows()
        self.assertIn("Fixed here.", (T / "page.html").read_text())
        self.pin(receipt_shown=None)
        self.assertEqual((self.look(), self.pin()["sha"]), ([], git("rev-parse", "HEAD", at=self.top)))
        self.shows()

    def test_a_held_receipt_survives_a_lost_page(self):
        self.commit("git answers", *self.PICK)
        self.save(D1="A")
        self.save(seq=2, D3="B\n\n- **D1 — Again?** x")
        want, lost = self.held_pull(), self.pin()["space"]
        self.save(seq=3, D3="B")
        self.drain()
        (T / ("lost-" + lost)).touch()
        self.keel("sheep", self.doc, rc=1)
        self.assertEqual((self.pin().get("space"), self.told()), (None, want))
        self.assertIn("kept on the pin", self.keel("sheep", "pull", self.doc, "--write").stdout)
        self.keel("sheep", self.doc)   # the new page, whose own address its next deploy adds
        Room.events = []   # the replacement space has its own empty room
        self.pin(receipt_shown=None)
        self.shows()
        self.assertEqual(self.told(self.served()), ([self.at(3)],) + want[1:])
        self.assertNotIn(self.pin()["space"], (None, lost))

    def test_adoption_joins_both_pins_receipts(self):
        """Whichever page stays, what either pin still owed is on it, and what the page showed is not said again."""
        def said(n, item):
            return {"at": "2026-12-24T1%d:00:00-08:00" % n, "saves": [self.at(n)], "what": "D2", "kept": [item + " (git changed it)"],
                    "refused": [{"saved": self.at(40 + n), "why": "x"}]}
        one, two = said(1, "D1"), said(2, "D3")
        page = {"space": "sp-1", "url": "u"}
        both = ([self.at(2)], [self.at(42), self.at(41)], ["D3", "D1"])
        for a, b in ((one, two), (two, one)):
            self.assertEqual(self.told(self.k.receipt_joined(dict(page, receipt=a), dict(page, receipt=b))), both)
        for mine, was, want in ((dict(page, receipt=two), dict(page, receipt=one, receipt_shown=one), self.told(two)),   # A's was shown
                                (dict(page, receipt=two, receipt_shown=two), dict(page, receipt=one), self.told(one)),
                                (dict(space="sp-peer", receipt=two), dict(page, receipt=one), self.told(one))):
            self.assertEqual(self.told(self.k.adopt_carry(was, mine)["receipt"]), want)
        self.assertEqual(self.told(self.k.receipt_joined(dict(page, receipt=one), dict(page, receipt=dict(two, what="D1, D2")))),
                         both[:2] + (["D3"],))
        # the page's own newest Save was taken and shown; the other pin's older Save was pulled an hour later
        shown = dict(two, at="2026-12-24T09:00:00-08:00", refused=[])
        got = self.k.receipt_joined(dict(page, receipt=shown, receipt_shown=shown), dict(page, receipt=dict(one, what="D1, D2", kept=["D2 (x)"], refused=[])))
        self.assertEqual((self.told(got), got["what"]), (([self.at(1), self.at(2)], [], ["D3"]), "D2, D1"))
        # an older Save of that receipt took D2: the one judged now was kept out of it, and says so
        both_took = dict(shown, saves=[self.at(0), self.at(5)], what="D1, D2", kept=[])
        got = self.k.receipt_after(dict(page, receipt=both_took, receipt_shown=both_took), dict(two, saves=[self.at(3)], what="D3", kept=["D2 (x)"], refused=[]))
        self.assertEqual((self.told(got), got["what"]), (([self.at(0), self.at(3), self.at(5)], [], ["D2"]), "D1, D2, D3"))
        # a refused Save with no time of its own hides behind no older Save's taken word
        bare = {"at": "x", "saves": [], "what": "nothing", "kept": [], "refused": [{"saved": "", "why": "x"}]}
        self.assertEqual(self.told(self.k.receipt_after(dict(page, receipt=dict(one, refused=[], kept=[])), bare)), ([], [""], []))
        git("branch", "-f", "main", at=self.top)
        self.commit("branch work", "Typo here.", "Fixed here.")
        self.keel("sheep", self.doc)
        git("branch", "-f", "main", "HEAD", at=self.top)
        old, was = self.key, self.pin()
        git("checkout", "-q", "main", at=self.top)
        self.key = old.replace("@claude/ds:", "@main:")
        sv = {"seq": 1, "at": self.at(1), "space": "sp-gone", "data": {"items": {"D1": "B"}, "savedAt": self.at(1)}}
        lost = {k: v for k, v in was.items() if k not in ("space", "url", "sha")}
        for theirs, own, space in ((dict(was, receipt=one, receipt_shown=one), dict(old_space="sp-own", receipt=two), was["space"]),
                                   (dict(lost, old_space="sp-gone", held_sha=was["sha"], saves=[sv], receipt=one),
                                    dict(space="sp-main", url="https://spacesheep.dev/@sam/sp-main", receipt=two, receipt_shown=two), "sp-main")):
            self.k.update_pin(old, lambda q: theirs)
            self.k.update_pin(self.key, lambda q: dict(own, repo_path=str(self.top)))
            with contextlib.redirect_stderr(io.StringIO()):
                self.k.adopt_page(self.top, "main", "docs/ds.md", self.key, self.name)
            pin = self.pin()
            self.assertEqual((pin["space"], self.told(), self.k.pins()[old].get("receipt")),
                             (space, both if own.get("receipt_shown") else self.told(two), None))
            self.assertEqual(pin.get("receipt_shown"), own.get("receipt_shown") or one)

    # ---- S16: guard each publication
    def look_rows(self, **patches):
        """One redeploy pass over a closed doc named only by a recent lookout row."""
        rows = patch.object(self.k, "pass_rows", lambda: [{"doc": self.key, "ts": time.time()}])
        with rows, contextlib.ExitStack() as st, contextlib.redirect_stderr(io.StringIO()):
            for name, fn in patches.items():
                st.enter_context(patch.object(self.k, name, fn))
            return "\n".join(self.k.lookout_redeploy({}, self.k.pins(), False))

    def test_three_picks_and_a_typo(self):
        self.save(D1="B", D2="A", D3="B")
        self.commit("typo", "Typo here.", "Fixed here.")
        with self.held():
            r = self.keel("line", self.doc, rc=1)
        self.assertIn(self.command(), r.stderr)
        self.assertEqual(len(r.stdout.splitlines()), 1, r.stdout)   # file link only: no page and no local form
        self.assertNotIn("http", r.stdout)
        with self.held():
            self.assertIn(self.command(), self.keel("sheep", self.doc, rc=1).stderr)
            row = json.loads(self.keel("sheep", "--hook", "--budget", "20", self.doc).stdout)
        self.assertIn(self.command(), row["error"])
        self.assertNotIn("url", row)
        self.keel("sheep", "pull", self.doc, "--write")
        self.keel("sheep", self.doc)
        page, cache = (T / "page.html").read_text(), self.k.page_dir(self.key).joinpath("index.html").read_text()
        head = git("rev-parse", "HEAD", at=self.top)
        self.assertEqual((page, self.pin()["saves"], self.pin()["sha"], self.pin()["receipt_shown"]),
                         (cache, [], head, self.pin()["receipt"]))
        self.assertIn("Fixed here.", page)
        self.assertEqual([page.count(">%s</textarea>" % x) for x in "AB"], [1, 2])
        # repeat deploy after a stray note, resolved feedback, reverted A and cleared box replays nothing
        self.save(seq=2)
        Room.events[-1]["data"].update(feedback="resolved note", comments=[{"text": "stray one", "quote": "Gone line."}])
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual(self.doc.read_text().count("stray one"), 1)
        text = self.doc.read_text().replace("resolved note", "").replace("  ➤ Answer:\n  B\n", "  ➤ Answer:\n  A\n", 1)
        text = text.replace("  ➤ Answer:\n  A\n\n- **D3", "  ➤ Answer:\n\n- **D3")
        self.doc.write_text(text)
        self.commit("handled", "Fixed here.", "Fixed twice.")
        head2 = git("rev-parse", "HEAD", at=self.top)
        for _ in range(2):
            self.keel("sheep", self.doc)
        final = self.doc.read_text()
        self.assertEqual((git("rev-parse", "HEAD", at=self.top), final.count("stray one"), "resolved note" in final,
                          self.answers().get("D1"), self.answers().get("D2") or ""), (head2, 1, False, "A", ""))
        self.assertIn("Fixed twice.", (T / "page.html").read_text())

    def test_answers_road(self):
        """A pick typed in git goes up by create_version alone; DeployHeld stops it and fallback rechecks too."""
        self.keel("sheep", self.doc)   # second deploy puts the page's own address on it so answers_road is eligible
        self.commit("pick", "  ➤ Recommended: A\n  ➤ Answer:\n\n- **D2", "  ➤ Recommended: A\n  ➤ Answer:\n  A\n\n- **D2")
        self.save(D2="A")
        with self.held():
            self.assertIn(self.command(), self.keel("sheep", self.doc, rc=1).stderr)
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual((T / "sent").read_text().split()[2:], ["mcp"])
        self.assertEqual((T / "page.html").read_text().count(">A</textarea>"), 2)
        # create_version fails with a non-DeployHeld error while a Save lands: whole-page fallback rechecks and holds
        self.commit("pick3", "  ➤ Recommended: A\n  ➤ Answer:\n\n---", "  ➤ Recommended: A\n  ➤ Answer:\n  B\n\n---")
        real_call = self.k.Mcp.call
        def fail_cv(mcp_self, name, args):
            if name == "create_version":
                self.save(seq=2, D1="B")
                raise self.k.Stop("create_version busy")
            return real_call(mcp_self, name, args)
        with self.held(), patch.object(self.k.Mcp, "call", fail_cv), contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaisesRegex(self.k.DeployHeld, "1 Save from the page"):
            self.k.sheep(self.doc)

    def test_waiting_below_the_cursor_and_refused(self):
        """A drained Save holds, a refused Save does not, and a fresh pin with no cursor drains from zero."""
        self.save(D1="B")
        self.k.sheep_drain()
        self.assertEqual((len(self.pin()["saves"]), self.pin()["events_after"]), (1, 1))
        self.commit("typo", "Typo here.", "Fixed here.")
        with self.held():
            self.keel("sheep", self.doc, rc=1)
        self.pin(saves=[], refused_saves=[{"seq": 1, "why": "x"}])
        self.keel("sheep", self.doc)
        # fresh pin with no cursor and a Save already waiting in the room
        self.commit("typo2", "Fixed here.", "Fixed twice.")
        self.k.update_pin(self.key, lambda q: {k: v for k, v in q.items() if k not in ("events_after", "events_at", "saves")})
        self.save(seq=2, D2="A")
        with self.held():
            self.assertIn(self.command(), self.keel("sheep", self.doc, rc=1).stderr)
        self.assertEqual(([sv["seq"] for sv in self.pin()["saves"]], self.pin()["events_after"]), ([1, 2], 2))

    def test_unread_room_holds_deploy_without_naming_pull(self):
        """Malformed room answers, slow reads, tight budgets and missing keys hold deploy without advising a pull."""
        self.commit("typo", "Typo here.", "Fixed here.")
        cursor = self.pin().get("events_after")
        save = {"seq": 9, "at": "2026-12-24T10:09:00Z", "name": "memo-save", "from": {"name": "sam"}}
        for name, odd in {"no list": lambda a, o: {"next_after": 0}, "no cursor": lambda a, o: {"events": []},
                          "text": lambda a, o: "busy", "no seq": lambda a, o: {"events": [{"name": "memo-open"}], "next_after": 1},
                          "no answers": lambda a, o: {"events": [save], "next_after": 9},
                          "same page again": lambda a, o: {"events": [dict(save, name="x")], "next_after": 9},
                          "slow": lambda a, o: time.sleep(4) or o}.items():
            with self.subTest(name), self.held():
                Room.odd = odd
                row = json.loads(self.keel("sheep", "--hook", "--budget", "15" if name == "slow" else "20", self.doc).stdout)
                self.assertIn("room unreadable (live_events), deploy waits for the next pass; retry `keel sheep <doc>`", row["error"][:120])
                self.assertNotIn("sheep pull", row["error"])
                self.assertEqual(self.pin().get("events_after"), cursor)
        Room.odd = None
        with self.held():
            row = json.loads(self.keel("sheep", "--hook", self.doc, env={"SPACESHEEP_KEY": ""}).stdout)
            self.assertIn("no SPACESHEEP_KEY", row["error"][:120])
            row = json.loads(self.keel("sheep", "--hook", "--budget", "7", self.doc).stdout)
            self.assertIn("too little time left", row["error"][:120])
        # a new page (space=None) enforces DEPLOY_MIN too, holding before writing HTML or calling deploy
        fresh = self.top / "docs" / "late-new.md"
        fresh.write_text(DOC)
        self.commit("late new")
        clock, real_page = [5000.0], self.k.sheep_page
        def slow_page(*a, **kw):
            clock[0] += 16.0
            return real_page(*a, **kw)
        with patch.object(self.k.time, "time", lambda: clock[0]), patch.object(self.k, "sheep_page", slow_page), \
                self.held(), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(self.k.sheep_main(["--hook", "--budget", "20", str(fresh)]), 0)
        self.assertIn("too little time left to deploy", json.loads(out.getvalue())["error"])
        self.keel("sheep", self.doc)

    def test_the_read_leaves_the_send_its_seconds(self):
        """A borrowed client is bounded for the guard's read, restored on return or error, and rebudgeted before send."""
        seen, mine = [], type("Client", (), {"timeout": 20})()
        text, sha = self.doc.read_text(), self.shown
        for left, most in ((20, 3), (9, 1), (None, 8)):
            with patch.object(self.k, "drain_saves", lambda mcp, *a, **kw: seen.append(mcp.timeout)):
                self.k.deploy_guard(self.key, self.pin()["space"], self.pin().get("receipt"), self.doc, "docs/ds.md", text, sha,
                                    deadline=left and time.time() + left, mcp=mine)
            self.assertLessEqual(seen[-1], most)
            self.assertEqual(mine.timeout, 20)
        with patch.object(self.k, "drain_saves", side_effect=self.k.Stop("boom")), self.assertRaises(self.k.DeployHeld):
            self.k.deploy_guard(self.key, self.pin()["space"], self.pin().get("receipt"), self.doc, "docs/ds.md", text, sha,
                                deadline=time.time() + 12, mcp=mine)
        self.assertEqual(mine.timeout, 20)
        # answers_road recomputes mcp.timeout from remaining time after guard
        self.keel("sheep", self.doc)
        self.commit("pick", "  ➤ Recommended: A\n  ➤ Answer:\n\n- **D2", "  ➤ Recommended: A\n  ➤ Answer:\n  A\n\n- **D2")
        cv_t, clock = [], [1000.0]
        real_call = self.k.Mcp.call
        def spy_call(mcp_self, name, args):
            if name == "create_version":
                cv_t.append(mcp_self.timeout)
            return real_call(mcp_self, name, args)
        def slow_drain(*a, **kw):
            clock[0] += 8.0
            return []
        with patch.object(self.k.time, "time", lambda: clock[0]), patch.object(self.k, "drain_saves", slow_drain), \
                patch.object(self.k.Mcp, "call", spy_call):
            self.k.sheep(self.doc, deadline=clock[0] + 18.0)
        self.assertEqual(cv_t, [10])

    def test_the_anchors_carry_leaves_the_guard_its_seconds(self):
        """Optional anchor carry and adoption reserve GUARD_LEFT and skip below CARRY_LEFT."""
        self.commit("typo", "Typo here.", "Fixed here.")
        seen = []
        def fake_carry(cli, pin, ctx, timeout=8, last=()):
            seen.append(timeout)
            return {}, [], None
        clock = [2000.0]
        with patch.object(self.k.time, "time", lambda: clock[0]), patch.object(self.k, "carry_anchors", fake_carry), \
                contextlib.redirect_stderr(io.StringIO()):
            self.k.sheep(self.doc, deadline=clock[0] + self.k.CARRY_LEFT - 1)
        self.assertEqual(seen, [], "skipped below CARRY_LEFT to leave GUARD_LEFT for the guard")
        self.commit("typo2", "Fixed here.", "Fixed twice.")
        with patch.object(self.k.time, "time", lambda: clock[0]), patch.object(self.k, "carry_anchors", fake_carry):
            self.k.sheep(self.doc, deadline=clock[0] + 20.0)
        self.assertEqual(len(seen), 1)
        self.assertLessEqual(3 * seen[0], 20 - self.k.GUARD_LEFT)
        # adoption on main skips below CARRY_LEFT too
        git("branch", "-f", "main", "HEAD", at=self.top)
        old = self.key
        git("checkout", "-q", "main", at=self.top)
        mkey = old.replace("@claude/ds:", "@main:")
        self.k.update_pin(mkey, lambda q: dict(space="sp-main", url="https://spacesheep.dev/@sam/sp-main"))
        with patch.object(self.k.time, "time", lambda: clock[0]), patch.object(self.k, "read_threads", side_effect=AssertionError("read")):
            self.assertIsNone(self.k.adopt_page(self.top, "main", "docs/ds.md", mkey, self.name, deadline=clock[0] + self.k.CARRY_LEFT - 1))

    def test_a_key_off_the_team_loses_no_page_and_a_late_read_sends_none(self):
        """Confirmed empty loss still checks Team membership, remaining time, receipt and source before sending."""
        self.commit("typo", "Typo here.", "Fixed here.")
        lost = self.pin()["space"]
        (T / ("lost-" + lost)).touch()
        for on in (False, None):
            with self.held(), patch.object(self.k, "team_on", return_value=on), \
                    self.assertRaisesRegex(self.k.DeployHeld, "list_teams"):
                self.k.deploy_guard(self.key, lost, self.pin().get("receipt"), self.doc, "docs/ds.md",
                                    self.doc.read_text(), git("rev-parse", "HEAD", at=self.top), team="t-crew")
        clock = [3000.0]
        def slow_gone(*a):
            clock[0] += 10.0
            return True
        with self.held(), patch.object(self.k.time, "time", lambda: clock[0]), \
                patch.object(self.k, "team_gone_read", slow_gone), \
                self.assertRaisesRegex(self.k.DeployHeld, "too little time left to deploy"):
            self.k.sheep(self.doc, deadline=clock[0] + 14.0)
        def pulled_meanwhile(*a):
            self.pin(receipt={"at": "now"})
            return True
        with self.held(), patch.object(self.k, "team_gone_read", pulled_meanwhile), \
                self.assertRaisesRegex(self.k.DeployHeld, "pull answered the page"):
            self.k.sheep(self.doc)
        self.pin(receipt=None)
        # concurrent space move during confirmed loss holds as page-changed (backlog key included)
        bkey = self.key.replace("claude/ds:docs/ds.md", "claude/host/2026-12-24-backlog:docs/backlog/backlog.md")
        self.k.update_pin(bkey, lambda q: dict(self.pin(), sha="0" * 40))
        def moved_meanwhile(*a):
            self.k.update_pin(bkey, lambda q: dict(q, space="sp-other"))
            return True
        with patch.object(self.k, "team_gone_read", moved_meanwhile), \
                self.assertRaisesRegex(self.k.DeployHeld, "page changed while this one was made"):
            self.k.deploy_guard(bkey, lost, None, None, self.k.COURSE_REL, self.doc.read_text(), git("rev-parse", "HEAD", at=self.top))
        # with waiting Saves on a Team page: off/unread keeps space, on-Team binds, drops space and passes repo root to hold_lost
        self.save(D1="B")
        self.pin(saves=[dict(Room.events[0], space=lost)])
        seen_top, real_hold_lost = [], self.k.hold_lost
        def spy_hold_lost(key_, pin_, p_, src_, sha_, text_, top_):
            seen_top.append(top_)
            return real_hold_lost(key_, pin_, p_, src_, sha_, text_, top_)
        for on, kept in ((False, lost), (None, lost), (True, None)):
            with self.subTest(on), patch.object(self.k, "team_on", return_value=on), \
                    patch.object(self.k, "hold_lost", spy_hold_lost), \
                    self.assertRaisesRegex(self.k.DeployHeld, "no new page goes up" if on else "list_teams"):
                self.k.deploy_guard(self.key, lost, self.pin().get("receipt"), self.doc, "docs/ds.md",
                                    self.doc.read_text(), git("rev-parse", "HEAD", at=self.top), team="t-crew")
            self.assertEqual(self.pin().get("space"), kept)
        self.assertEqual(seen_top, [self.top])

    def test_a_hold_on_the_retry_forgets_the_refused_base(self):
        """A hold on either retry (refused base or live_parent) sends nothing and drops the refused base first."""
        self.commit("typo", "Typo here.", "Fixed here.")
        self.pin(version={"space": self.pin()["space"], "id": "stale"})
        stops, real, lib = self.k.load_lib("stop_docs"), subprocess.run, self.k.load_lib
        def run(cmd, *a, **kw):
            if "stale" not in cmd:
                return real(cmd, *a, **kw)
            self.save(D1="B")
            return subprocess.CompletedProcess(cmd, 1, "", "refused")
        with patch.object(self.k, "load_lib", lambda m: stops if m == "stop_docs" else lib(m)), contextlib.redirect_stderr(io.StringIO()), \
                patch.object(stops, "newest_own", lambda *a: "newest"), patch.object(stops, "base_refused", lambda r, res: r.stderr == "refused"), \
                patch.object(self.k.subprocess, "run", run), self.assertRaisesRegex(self.k.DeployHeld, "1 Save from the page"):
            self.k.sheep(self.doc)
        self.assertNotIn("version", self.pin())
        # a concurrent space move during the refused first deploy keeps the new space's version and holds on retry
        Room.events = []
        was_space, was_url = self.pin()["space"], self.pin()["url"]
        self.pin(saves=[], events_after=0, version={"space": was_space, "id": "stale"})
        asked_spaces, retried = [], []
        def run_moved(cmd, *a, **kw):
            if "stale" not in cmd:
                if cmd[0] == str(T / "spacesheep"):
                    retried.append(cmd)
                return real(cmd, *a, **kw)
            self.pin(space="sp-moved", url="https://spacesheep.dev/@sam/sp-moved", version={"space": "sp-moved", "id": "v-moved"})
            return subprocess.CompletedProcess(cmd, 1, "", "refused")
        with patch.object(self.k, "load_lib", lambda m: stops if m == "stop_docs" else lib(m)), contextlib.redirect_stderr(io.StringIO()), \
                patch.object(stops, "newest_own", lambda _k, _c, _e, sp, *a: asked_spaces.append(sp) or "newest"), \
                patch.object(stops, "base_refused", lambda r, res: r.stderr == "refused"), \
                patch.object(self.k.subprocess, "run", run_moved), \
                self.assertRaisesRegex(self.k.DeployHeld, "page changed while this one was made"):
            self.k.sheep(self.doc)
        self.assertEqual((asked_spaces, retried, self.pin()["space"], self.pin()["version"]),
                         ([was_space], [], "sp-moved", {"space": "sp-moved", "id": "v-moved"}))
        # a concurrent newer version on the same space survives a refused stale base when the retry holds
        self.pin(space=was_space, url=was_url, version={"space": was_space, "id": "stale"}, receipt=None)
        def run_newer(cmd, *a, **kw):
            if "stale" not in cmd:
                return real(cmd, *a, **kw)
            self.pin(version={"space": was_space, "id": "v-newer"}, receipt={"at": "now"})
            return subprocess.CompletedProcess(cmd, 1, "", "refused")
        with patch.object(self.k, "load_lib", lambda m: stops if m == "stop_docs" else lib(m)), contextlib.redirect_stderr(io.StringIO()), \
                patch.object(stops, "newest_own", lambda *a: "newest"), patch.object(stops, "base_refused", lambda r, res: r.stderr == "refused"), \
                patch.object(self.k.subprocess, "run", run_newer), self.assertRaisesRegex(self.k.DeployHeld, "pull answered the page"):
            self.k.sheep(self.doc)
        self.assertEqual(self.pin()["version"], {"space": was_space, "id": "v-newer"})
        self.pin(receipt=None, version=None)
        # live_parent retry is guarded too
        Room.events = []
        self.pin(saves=[], events_after=0)
        def run_parent(cmd, *a, **kw):
            if cmd[0] != str(T / "spacesheep"):
                return real(cmd, *a, **kw)
            if "deploy" in cmd:
                self.save(seq=2, D2="A")
                return subprocess.CompletedProcess(cmd, 1, "", "conflict live_parent")
            if "create_version" in cmd:
                raise AssertionError("retry ran past guard")
            return real(cmd, *a, **kw)
        with patch.object(self.k, "load_lib", lambda m: stops if m == "stop_docs" else lib(m)), contextlib.redirect_stderr(io.StringIO()), \
                patch.object(stops, "live_parent", lambda r, res: "p1" if "live_parent" in r.stderr else None), \
                patch.object(stops, "live_is_older", lambda *a: True), \
                patch.object(self.k.subprocess, "run", run_parent), self.assertRaisesRegex(self.k.DeployHeld, "1 Save from the page"):
            self.k.sheep(self.doc)

    def test_changed_while_made(self):
        self.commit("typo", "Typo here.", "Fixed here.")
        real = self.k.drain_saves
        def during(what):
            def drain(*a, **kw):
                got = real(*a, **kw)
                what()
                return got
            return patch.object(self.k, "drain_saves", drain)
        for what in (lambda: self.pin(receipt={"at": "now"}), lambda: self.doc.write_text(DOC + "\nmine\n")):
            with self.held(), during(what), self.assertRaises(self.k.DeployHeld) as e:
                self.k.sheep(self.doc)
            self.assertIn("retry `keel sheep <doc>`", str(e.exception)[:120])
            self.pin(receipt=None)
            git("checkout", "--", ".", at=self.top)
        # space changed during drain
        was_space = self.pin()["space"]
        with during(lambda: self.pin(space="sp-other")), self.assertRaises(self.k.DeployHeld) as e:
            self.k.sheep(self.doc)
        self.assertIn("retry `keel sheep <doc>`", str(e.exception)[:120])
        self.pin(space=was_space)
        # blob ref moving during drain holds too (HEAD moves on purpose; page, sent and pin stay)
        before = ((T / "sent").read_text(), (T / "page.html").read_text(), self.pin()["sha"])
        with during(lambda: self.commit("moved", "Fixed here.", "Moved ref.")), \
                self.assertRaisesRegex(self.k.DeployHeld, "doc changed while its page was made"):
            self.k.sheep_blob(self.key)
        self.assertEqual(((T / "sent").read_text(), (T / "page.html").read_text(), self.pin()["sha"]), before)
        # colon-prefixed docs under a subdir use --literal-pathspecs in deploy_guard and doc_commit
        (self.top / "docs" / "a.md").write_text(DOC)
        self.commit("plain a")
        colon = self.top / "docs" / ":a.md"
        colon.write_text(DOC + "\nColon note.\n")
        (self.top / "docs" / ":a").mkdir()
        fig = self.top / "docs" / ":a" / "fig.svg"
        fig.write_text("<svg/>\n")
        self.commit("colon doc")
        sha_colon = git("rev-parse", "HEAD", at=self.top)
        magic = self.top / "docs" / ":(bad)a.md"
        magic.write_text(DOC)
        self.commit("magic doc")
        sha_magic = git("rev-parse", "HEAD", at=self.top)
        (self.top / "README.md").write_text("unrelated\n")
        self.commit("unrelated")
        self.assertEqual(self.k.doc_commit(colon.parent, colon.name), sha_colon)
        self.k.deploy_guard("%s@claude/ds:docs/:a.md" % self.name, None, None, colon, "docs/:a.md", colon.read_text(), sha_colon)
        self.k.deploy_guard("%s@claude/ds:docs/:(bad)a.md" % self.name, None, None, magic, "docs/:(bad)a.md", magic.read_text(), sha_magic)
        fig.write_text("<svg> </svg>\n")
        with self.assertRaisesRegex(self.k.DeployHeld, "doc changed while its page was made"):
            self.k.deploy_guard("%s@claude/ds:docs/:a.md" % self.name, None, None, colon, "docs/:a.md", colon.read_text(), sha_colon)
        git("checkout", "--", ".", at=self.top)

    def test_team_let_go_and_pageless_guard_record_held_sha(self):
        """Holding a pageless deploy after team_let_go or directly in deploy_guard records held_sha and fork for landing."""
        self.save(D1="B")
        base_main = git("rev-parse", "main", at=self.top)
        self.k.update_pin(self.key, lambda q: {k: v for k, v in q.items() if k != "fork"})
        with patch.object(self.k, "mirror_target", return_value=({"team": "t-crew"}, None)), \
                patch.object(self.k, "team_cli_check", lambda *a, **kw: None), \
                patch.object(self.k, "owner_email", return_value="sam@example"), \
                contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaisesRegex(self.k.DeployHeld, "Saves from the lost page wait"):
            self.k.sheep(self.doc)
        p_br = self.pin()
        self.assertEqual((p_br.get("space"), p_br.get("held_sha"), p_br.get("fork"), len(p_br.get("saves") or [])),
                         (None, self.shown, base_main, 1))
        # Fast-forward onto main: main adopts the carried Save instead of deploying a blank Team page
        git("checkout", "-q", "main", at=self.top)
        git("merge", "-q", "--ff-only", "claude/ds", at=self.top)
        main_key = "%s@main:docs/ds.md" % self.name
        with patch.object(self.k, "mirror_target", return_value=({"team": "t-crew"}, None)), \
                patch.object(self.k, "team_cli_check", lambda *a, **kw: None), \
                contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaisesRegex(self.k.DeployHeld, "Saves from the lost page wait"):
            self.k.sheep(self.doc)
        pins = self.k.pins()
        self.assertEqual((pins[main_key].get("space"), len(pins[main_key].get("saves") or []),
                          pins[self.key].get("moved_to"), pins[self.key].get("saves") or []),
                         (None, 1, main_key, []))
        # Direct pageless entry into deploy_guard also records held_sha and fork
        git("checkout", "-q", "claude/ds", at=self.top)
        dkey = "%s@claude/ds:docs/direct.md" % self.name
        direct = self.top / "docs" / "direct.md"
        direct.write_text(DOC)
        self.commit("direct")
        dsha = git("rev-parse", "HEAD", at=self.top)
        sv = {"seq": 1, "at": self.at(1), "from": {"name": "sam"}, "data": {"items": {"D1": "B"}, "savedAt": self.at(1), "sha": dsha}}
        self.k.update_pin(dkey, lambda _: {"repo_path": str(self.top), "old_space": "sp-pre", "saves": [sv]})
        with self.assertRaisesRegex(self.k.DeployHeld, "1 Save from the page"):
            self.k.deploy_guard(dkey, None, None, direct, "docs/direct.md", direct.read_text(), dsha)
        p_dir = self.k.pins()[dkey]
        self.assertEqual((p_dir.get("held_sha"), p_dir.get("fork")), (dsha, git("rev-parse", "main", at=self.top)))

    def test_blob_and_backlog_sources(self):
        """The lookout's redeploy and helm's own source both hold, each naming the right recovery command."""
        self.save(D1="B")
        self.commit("typo", "Typo here.", "Fixed here.")
        with self.held(), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(self.k.DeployHeld, "docs/ds.md' --write"):
                self.k.sheep_blob(self.key)
            out = self.k.lookout_redeploy({self.key: {}}, self.k.pins(), False)
            self.assertIn(self.command() + "`, then deploy again)", out[0])
            git("checkout", "-q", "--detach", at=self.top)
            with self.assertRaisesRegex(self.k.DeployHeld, "sheep pull %s --write --plumb" % self.key):
                self.k.sheep(None, plain=True, src={"top": self.top, "branch": "claude/ds", "rel": "docs/ds.md", "slug": None, "figs": {},
                                                   "key": self.key, "repo": self.name, "text": self.doc.read_text(),
                                                   "sha": git("rev-parse", "HEAD", at=self.top)})
        # Helm backlog key names `regatta helm backlog publish`, never `sheep pull`
        bkey = self.key.replace("claude/ds:docs/ds.md", "claude/host/2026-12-24-backlog:docs/backlog/backlog.md")
        self.k.update_pin(bkey, lambda q: dict(self.pin(), sha="0" * 40))
        bsrc = {"top": self.top, "branch": "claude/host/2026-12-24-backlog", "rel": self.k.COURSE_REL, "slug": None, "figs": {},
                "key": bkey, "repo": self.name, "text": self.doc.read_text(), "sha": git("rev-parse", "HEAD", at=self.top)}
        with self.assertRaises(self.k.DeployHeld) as e:
            self.k.sheep(None, plain=True, src=bsrc)
        self.assertIn("`regatta helm backlog publish`", str(e.exception))
        self.assertNotIn("sheep pull", str(e.exception))
        # a hold with nothing to pull names the backlog's own retry too: `keel sheep` cannot publish that page
        with self.assertRaisesRegex(self.k.DeployHeld, "page changed .*retry `regatta helm backlog publish`"):
            self.k.deploy_guard(bkey, "sp-other", None, None, self.k.COURSE_REL, bsrc["text"], bsrc["sha"], src=bsrc)
        self.keel("sheep", "pull", self.key, "--write", "--plumb")
        with contextlib.redirect_stderr(io.StringIO()):
            self.k.sheep_blob(self.key)
        self.assertIn("Fixed here.", (T / "page.html").read_text())
        self.assertIn(">B</textarea>", (T / "page.html").read_text())

    def test_a_routed_doc_and_a_torn_map_give_no_blank_form(self):
        """Neither a fresh Routed: page with a waiting Save nor a torn pin map falls back to a blank local form."""
        self.route(self.pin()["space"])
        self.save(D1="B")
        f = T / "sheep" / "sheep.json"
        whole = f.read_text()
        f.write_text("{}")   # fresh host seeing only the doc's Routed: line
        r = self.keel("line", self.doc, rc=1)
        self.assertIn(self.command(), r.stderr)
        self.assertNotIn("http", r.stdout)
        self.assertEqual(list((T / "state" / "serve").glob("*.json")), [])
        # torn map before line_plan AND torn between line_plan and sheep (pins_or_hold)
        torn = whole[:-20]
        f.write_text(torn)
        r = self.keel("line", self.doc, rc=1)
        self.assertNotIn("http", r.stdout)
        self.assertEqual(list((T / "state" / "serve").glob("*.json")), [])
        self.assertEqual(f.read_text(), torn)
        f.write_text(whole)
        plan = self.k.line_plan(self.doc)
        f.write_text(whole[:-20])
        with patch.object(self.k, "line_plan", return_value=plan), patch.object(self.k, "form_url") as form, \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.k.line_one(self.doc), 1)
        form.assert_not_called()
        self.assertNotIn("[course]", out.getvalue())
        self.assertIn("pins unreadable", err.getvalue())

    def test_no_key_and_no_page_is_silent(self):
        """The hook says nothing of a doc with no page, reports a pinned stale page, and keeps a current page quiet."""
        self.keel("sheep", self.doc)   # second deploy sets link_shown so page_current is True
        def hook(doc):
            return self.keel("sheep", "--hook", doc, env={"SPACESHEEP_KEY": ""}).stdout
        self.assertIn("https://spacesheep.dev", hook(self.doc))   # current page needs no key or room read
        self.commit("typo", "Typo here.", "Fixed here.")
        self.assertIn("no SPACESHEEP_KEY", hook(self.doc))
        fresh = self.top / "docs" / "fresh.md"
        fresh.write_text(DOC)
        self.commit("fresh")
        self.assertEqual(hook(fresh), "")
        self.assertEqual(hook(self.top / "docs" / "gone.md"), "")
        # an unpinned doc with duplicate D-ids skips silently on a keyless host; a pinned one still reports the error
        dup = self.top / "docs" / "dup.md"
        dup.write_text("# Dup\n\n- **D1 — First?**\n  - A) One\n  ➤ Answer:\n\n- **D1 — Second?**\n  - A) Two\n  ➤ Answer:\n")
        self.commit("dup")
        self.assertEqual(hook(dup), "")
        dkey = self.k.sheep_where(dup)[5]
        self.k.update_pin(dkey, lambda _: {"repo_path": str(self.top), "space": "sp-dup", "url": "https://spacesheep.dev/@sam/sp-dup"})
        self.assertIn("D1 appears twice", json.loads(hook(dup))["error"])
        # a registry that does not read is reported for a pinned doc alone
        torn = T / "torn-repos.json"
        torn.write_text("{")
        def torn_hook(doc):
            return self.keel("sheep", "--hook", doc, env={"SPACESHEEP_KEY": "", "CLAUDE_REPOS_JSON": str(torn)}).stdout
        self.assertEqual(torn_hook(fresh), "")
        self.assertIn("do not read", json.loads(torn_hook(self.doc))["error"])
        # a pageless pin whose Saves are Approve-alone or settled stays silent and never invokes deploy; a waiting Save holds
        fkey = self.k.sheep_where(fresh)[5]
        plain = self.top / "docs" / "plain.md"
        plain.write_text("# Notes\n\nNo decisions here.\n")
        self.commit("plain")
        for label, saves, settle in (("approve", [{"seq": 1, "at": self.at(1), "from": {"name": "sam"},
                                                   "data": {"approve": True, "sha": self.shown}}], False),
                                     ("settled", [{"seq": 2, "at": self.at(2), "from": {"name": "sam"},
                                                   "data": {"items": {"D1": "B"}, "savedAt": self.at(2), "sha": self.shown}}], True)):
            with self.subTest(label):
                if settle:   # the line names the whole event: a bare timestamp line counts only where git proves its page
                    fresh.write_text(DOC + "\n> **Settled.** Save %s: [event %s] answered in review.\n"
                                     % (self.at(2), self.k.source_save_id(saves[0], "sp-old")))
                    self.commit("settle fresh")
                self.k.update_pin(fkey, lambda _: {"repo_path": str(self.top), "old_space": "sp-old", "saves": saves})
                with self.held():
                    self.assertEqual(hook(fresh), "")
        self.k.update_pin(fkey, lambda _: {"repo_path": str(self.top), "old_space": "sp-old",
                                           "saves": [{"seq": 3, "at": self.at(3), "from": {"name": "sam"},
                                                      "data": {"items": {"D1": "B"}, "savedAt": self.at(3), "sha": self.shown}}]})
        with self.held():
            self.assertIn("sheep pull", json.loads(hook(fresh))["error"])
        # denied-scope and decision-less docs skip before reading sheep.json, even when the map is torn
        pf = self.k.SHEEP_STATE / "sheep.json"
        whole = pf.read_text()
        pf.write_text(whole[:-20])
        try:
            self.assertEqual(hook(plain), "")
            with patch.dict(os.environ, {"SPACESHEEP_KEY": ""}), \
                    patch.object(self.k, "mirror_target", return_value=(None, "docs/fresh.md is never mirrored")), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(self.k.sheep_main(["--hook", str(fresh)]), 0)
            self.assertEqual(out.getvalue(), "")
        finally:
            pf.write_text(whole)
        git("checkout", "-q", "--detach", at=self.top)
        self.assertEqual(hook(self.doc), "")

    def test_current_page_reads_no_room(self):
        """A current page reads no room and sends nothing; a genuinely new page has no room to read."""
        self.keel("sheep", self.doc)   # second deploy sets link_shown so page_current is True
        self.save(D1="B")
        Room.posts.clear()
        with self.held():
            self.keel("sheep", self.doc)
        self.assertEqual(Room.posts, [])
        fresh = self.top / "docs" / "brandnew.md"
        fresh.write_text(DOC)
        self.commit("brandnew")
        Room.posts.clear()
        self.keel("sheep", fresh)
        self.assertNotIn("live_events", Room.posts)

    def test_first_drain_counts_as_the_owners_touch(self):
        self.save(D1="B")
        self.commit("typo", "Typo here.", "Fixed here.")
        self.keel("sheep", self.doc, rc=1)
        rows = [json.loads(x) for x in (T / "state" / "touches.jsonl").read_text().splitlines()]
        self.assertEqual([r["event"] for r in rows if r["repo"].endswith(self.name) or self.name in r["path"]], ["save"])

    def test_a_drained_priority_alone_is_no_touch(self):
        """ship-priority S4: a Save that holds only a priority is no answer: it holds the deploy, as any waiting Save, and the doc still stands."""
        self.save()
        Room.events[-1]["data"]["priority"] = "high"
        self.commit("typo", "Typo here.", "Fixed here.")
        self.keel("sheep", self.doc, rc=1)
        f = T / "state" / "touches.jsonl"
        rows = [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []
        self.assertEqual([r["event"] for r in rows if r["repo"].endswith(self.name) or self.name in r["path"]], [])
        self.assertEqual([sv["data"]["priority"] for sv in self.pin()["saves"]], ["high"])

    def test_a_team_guest_overrules_no_answer(self):
        """Team guest orderings and absent owner-viewers hold deploy; pull keeps owner answers and refuses guests."""
        with patch.object(self.k, "team_read", return_value=True):
            # owner first, guest second
            self.save(seq=1, who="sam", D1="B")
            self.save(seq=2, who="guest", D1="A")
            self.commit("typo1", "Typo here.", "Fixed 1.")
            with self.held(), self.assertRaises(self.k.DeployHeld):
                self.k.sheep(self.doc)
            with self.held():
                self.assertIn(self.command(), self.look()[0])
            with contextlib.redirect_stdout(io.StringIO()):
                self.k.sheep_pull(self.doc, write=True)
            self.assertEqual((self.answers()["D1"], [r["seq"] for r in self.pin()["refused_saves"]],
                              [r["saved"] for r in self.pin()["receipt"]["refused"]]), ("B", [2], [self.at(2)]))
            # guest first, owner second: guest stays in refused_saves and receipt, never hidden behind later owner answer
            self.save(seq=3, who="guest", D2="A")
            self.save(seq=4, who="sam", D2="B")
            self.commit("typo2", "Fixed 1.", "Fixed 2.")
            with self.held(), self.assertRaises(self.k.DeployHeld):
                self.k.sheep(self.doc)
            with contextlib.redirect_stdout(io.StringIO()):
                self.k.sheep_pull(self.doc, write=True)
            self.assertEqual((self.answers()["D2"], 3 in [r["seq"] for r in self.pin()["refused_saves"]],
                              self.at(3) in [r["saved"] for r in self.pin()["receipt"]["refused"]]), ("B", True, True))
            # owner-viewers absent with conflicting priorities: both refused, priority unchanged
            ov = Path(os.environ["REGATTA_CONFIG"]) / "keel" / "owner-viewers"
            ov.unlink()
            self.save(seq=5, who="sam")
            Room.events[-1]["data"]["priority"] = "high"
            self.save(seq=6, who="guest")
            Room.events[-1]["data"]["priority"] = "low"
            self.commit("typo3", "Fixed 2.", "Fixed 3.")
            with self.held(), self.assertRaises(self.k.DeployHeld):
                self.k.sheep(self.doc)
            with contextlib.redirect_stdout(io.StringIO()):
                self.k.sheep_pull(self.doc, write=True)
            self.assertEqual((self.k.doc_priority(self.doc.read_text().split("\n")),
                              [r["saved"] for r in self.pin()["receipt"]["refused"]]), ("normal", [self.at(5), self.at(6)]))
            self.assertTrue({5, 6} <= {r["seq"] for r in self.pin()["refused_saves"]})

    def test_lookout_cases_and_coverage(self):
        """Late Save/comment after discovery, dark/rerouted/deleted branches, recent rows, subs and Team coverage."""
        # 1a, 1b: late Save and late comment injected after event discovery; no hidden intake; next pass reports each
        mcp, prev = self.k.Mcp("k1", timeout=10), collections.defaultdict(dict, pending=[])
        evs0, st0 = self.k.lookout_events({self.key: ["D1", "D2", "D3"]}, prev, self.k.pins(), {}, [mcp, 0], False, [], only={self.key})
        self.assertEqual(evs0, [])
        self.commit("typo", "Typo here.", "Fixed here.")
        self.save(seq=1, D1="B")
        with self.held():
            self.assertIn(self.command(), self.look()[0])
        evs1, st1 = self.k.lookout_events({self.key: ["D1", "D2", "D3"]}, st0, self.k.pins(), {}, [mcp, 0], False, [], only={self.key})
        self.assertEqual([e["kind"] for e in evs1], ["save"])
        self.pin(saves=[])
        Room.events = []
        self.commit("typo2", "Fixed here.", "Fixed twice.")
        Room.threads = [{"id": "c-late", "body": "a late comment", "anchor": "D1", "created_at": "2099-12-24T10:15:00Z"}]
        head = git("rev-parse", "HEAD", at=self.top)
        self.assertIn("redeployed at", self.look()[0])
        self.assertEqual(git("rev-parse", "HEAD", at=self.top), head)   # no hidden comment intake
        evs2, _ = self.k.lookout_events({self.key: ["D1", "D2", "D3"]}, st1, self.k.pins(), {}, [mcp, 0], False, [], only={self.key})
        self.assertEqual([e["kind"] for e in evs2], ["comment"])
        Room.threads = []
        # 1c, 2, 3: dark/absent run, X rerouted to Y, and deleted origin (kept then pruned ref) never write or recreate
        self.save(seq=2, D2="A")
        self.drain()
        self.doc.write_text(self.k.with_routed(self.doc.read_text(), "2026-12-24T09:00:00Z", self.pin()["space"], "claude/y"))
        self.commit("rerouted", "Fixed twice.", "Fixed thrice.")
        head_x = git("rev-parse", "HEAD", at=self.top)
        with self.held():
            self.assertIn(self.command(), self.look_rows())   # 5a: closed doc in recent rows is attempted and gives command
        self.assertEqual(git("rev-parse", "HEAD", at=self.top), head_x)
        git("push", "-q", "origin", ":claude/ds", at=self.top)
        git("update-ref", "refs/remotes/origin/claude/ds", "HEAD", at=self.top)   # kept stale tracking ref
        with self.held():
            self.assertIn(self.command(), self.look_rows())
        self.assertNotIn("claude/ds", git("ls-remote", "origin", at=self.top))
        git("update-ref", "-d", "refs/remotes/origin/claude/ds", at=self.top)   # pruned tracking ref
        self.assertEqual(self.look_rows(), "")
        self.assertNotIn("claude/ds", git("ls-remote", "origin", at=self.top))
        # 5b: subscription alone and Team alone are outside redeploy coverage; next explicit deploy gives the command
        git("push", "-q", "origin", "claude/ds", at=self.top)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.k.lookout_redeploy({}, self.k.pins(), False), [])
        with self.held():
            self.assertIn(self.command(), self.keel("sheep", self.doc, rc=1).stderr)

    def waits(self, taken, note, **odd):
        """A pull takes note TAKEN in; then NOTE waits on the pin and holds redeploy without being cleared."""
        def on(words, line, row=""):
            at = next(i for i, l in enumerate(self.doc.read_text().split("\n")) if l.endswith(line))
            return {"text": words, "at": at, "row": row, "quote": self.doc.read_text().split("\n")[at].strip()}
        with self.subTest(note, **odd):
            self.save(seq=len(Room.events) + 1)
            Room.events[-1]["data"]["comments"] = [on(*taken)]
            self.drain()
            self.keel("sheep", "pull", self.doc, "--write")
            self.commit("later", "Between.", "Between. More.")
            sv = {"seq": 99, "at": "2099-12-24T10:00:00Z", "space": self.pin()["space"], "from": "sam",
                  "data": {"sha": self.shown, "items": {}, "comments": [dict(on(*note), **odd)], "feedback": ""}}
            self.pin(saves=[sv])
            with self.held():
                self.assertIn("1 Save from the page not taken in yet", self.look_rows())
            self.assertEqual(self.pin()["saves"], [sv])
            self.pin(saves=[])

    def test_a_note_is_judged_whole_and_at_its_own_line(self):
        table = "| | Gets |\n| --- | --- |\n| A | %s |\n"
        self.commit("lines", "Typo here.\n", "Typo here.\n\n> Quoted.\n\nOther line.\n\n%s\nBetween.\n\n%s" % (table % "one", table % "two"))
        self.keel("sheep", self.doc)
        self.shown = self.pin()["sha"]
        for pair in ((("Why?", "Typo here."), ("Why?\nIt doubles the cost, take B instead.", "Typo here.")),
                     (("So?", "** Why?"), ("So?", "Typo here.")), (("Drop it.", "> Quoted."), ("Drop it.", "Typo here.")),
                     (("how?", "| A | two |", "A"), ("how?", "| A | one |", "A")), (("No.", "Other line."), ("No.", "Typo here."))):
            self.waits(*pair)
        for quote in ("", "  "):
            self.waits(("Here%s?" % quote, "Other line."), ("Here%s?" % quote, "Typo here."), quote=quote)
        self.commit("twice", "Between.", "- tbd\n- tbd\n\nBetween.")
        self.waits(("Whose?", "Other line."), ("Whose?", "- tbd"), at=0)
        self.commit("reply", "** No.\n", "** No.\n> Dropped.\n")
        self.waits(("Sure?", "> Dropped."), ("Sure?", "Other line."))

    def test_the_same_note_on_a_row_of_the_same_name(self):
        """Two tables within 40 lines with row A in each: the second note holds redeploy and pulls cleanly."""
        table = "%s\n\n| | Gets |\n| --- | --- |\n| A | %s |\n\n"
        self.commit("tables", "Typo here.\n", table % ("Typo here.", "one") + "Between.\n" * 20 + table % ("", "two"))
        self.keel("sheep", self.doc)
        self.shown = self.pin()["sha"]
        for seq, label in ((1, "two"), (2, "one")):   # lower table first, within 40 lines
            at = [i for i, l in enumerate(self.doc.read_text().split("\n")) if l == "| A | %s |" % label][0]
            self.save(seq=seq)
            Room.events[-1]["data"]["comments"] = [{"text": "why?", "quote": "| A | %s |" % label, "row": "A", "at": at}]
            self.drain()
            if seq == 2:
                self.commit("later", "Between.\n", "Betwixt.\n")
                with self.held():
                    self.assertIn("1 Save from the page not taken in yet", self.look_rows())
            self.keel("sheep", "pull", self.doc, "--write")
            self.assertEqual(self.doc.read_text().count("(row “A”) why?"), seq)

    def test_words_another_pull_wrote_hold_without_proof(self):
        """Multi-paragraph, missing-anchor, nested, replied-to notes and quote-first answers all hold without proof."""
        self.commit("table", "Typo here.\n", "Typo here.\n\n| Row | Say |\n| --- | --- |\n| Row X | yes |\n")
        self.keel("sheep", self.doc)
        self.shown = self.pin()["sha"]
        self.save(D1="A")
        self.save(seq=2, D1="B", D2="A\n> as the table says", D3="> as the table says\nB")
        Room.events[1]["data"].update(feedback="all good", comments=[
            {"text": "why us\n\nand them", "quote": "Typo here."}, {"text": "No.", "quote": "Typo here."},
            {"text": "why that\n\ntwice", "quote": "Gone " * 20}])
        self.drain()
        waiting = self.pin()
        self.keel("sheep", "pull", self.doc, "--write")
        self.commit("reply", "** No.\n", "** No.\n\n> Yes.\n")
        self.pin(**{x: waiting.get(x) for x in ("saves", "sha", "receipt", "applied")})
        with self.held():
            self.assertIn("2 Saves from the page not taken in yet", self.look_rows())
        self.assertEqual(len(self.pin()["saves"]), 2)

    def test_an_answer_keel_reads_as_none_is_no_answer(self):
        self.commit("old shape", "---\n", "- **D4 — Fourth?** Body. A or B.\n  ➤ Answer:\n\n  B\n\n---\n")
        self.save(D4="B")
        self.drain()
        with self.held():
            self.assertIn("1 Save from the page not taken in yet", self.look_rows())
        self.keel("sheep", "pull", self.doc, "--write")
        self.assertEqual(self.k.answers_of(self.doc.read_text())[0]["D4"], "B")

    def test_only_what_the_doc_holds_is_let_go(self):
        """Old-shape answers, suffixes, priority, feedback and arrivals during the check all hold pending."""
        self.save(D1="B")
        self.drain()
        self.commit("taken elsewhere", *self.PICK)
        sv = self.pin()["saves"][0]
        for more in ({"items": {"D3": "B"}}, {"comments": [{"text": "a note"}]}, {"feedback": "words"},
                     {"approve": True, "items": {"D1": "B"}}, {"priority": "high"}, {"items": {"D1": "A"}},
                     {"items": {"D1": "B\n> but only then"}}, {"items": {"D1": "B, later"}}):
            with self.subTest(more), self.held():
                saves = [sv, dict(sv, seq=2, at="2099-12-24T10:02:00Z", data={"sha": self.shown, **more})]
                self.pin(saves=saves)
                self.assertIn("2 Saves from the page not taken in yet", self.look_rows())
                self.assertEqual(self.pin()["saves"], saves)
        # arrival during the guard's own drain holds too
        self.pin(saves=[])
        Room.events = []
        self.save(seq=3, D3="B")
        with self.held():
            self.assertIn("1 Save from the page not taken in yet", self.look_rows())
        self.assertEqual([x["seq"] for x in self.pin()["saves"]], [3])

    def test_a_records_closed_question_holds_no_page(self):
        """A Save on a Record's closed question stays on the pin and the page is redrawn; one with a note still holds."""
        self.commit("record", "Typo here.", "> **Record.** History: an open item here is stale.\n\nTypo here.")
        git("push", "-q", "origin", "claude/ds:main", at=self.top)
        git("fetch", "-q", "origin", at=self.top)
        self.commit("after", "Typo here.", "Fixed here.")
        self.save(D1="B")
        with contextlib.redirect_stderr(io.StringIO()):
            self.k.sheep(self.doc)
        self.assertIn("Fixed here.", (T / "page.html").read_text())
        self.assertEqual([sv["seq"] for sv in self.pin()["saves"]], [1])
        self.save(seq=2)
        Room.events[-1]["data"]["feedback"] = "One more thought."
        self.commit("again", "Fixed here.", "Fixed twice.")
        with self.held(), self.assertRaisesRegex(self.k.DeployHeld, "1 Save from the page"):
            self.k.sheep(self.doc)

    def test_a_hold_on_a_renewal_reaches_the_hooks_row(self):
        """A current page whose Approve button is due again: the hook's row keeps the link and names the pull."""
        self.keel("sheep", self.doc)
        self.save(D1="B")
        with patch.object(self.k, "approve_gone", return_value=True), self.held(), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            self.k.sheep_main(["--hook", str(self.doc)])
        row = json.loads(out.getvalue())
        self.assertEqual((row["url"], row["deployed"], "error" in row), (self.pin()["url"], False, False))
        self.assertIn(self.command(), row["note"])

    def test_an_adopted_pin_names_the_primary_checkout(self):
        """Adoption in a linked worktree records the repo's primary checkout, which stands for the whole repo."""
        wt = T / "work trees" / (self.name + "-linked")
        git("worktree", "add", "-q", "-b", "claude/linked", str(wt), at=self.top)
        new = "%s@claude/linked:docs/ds.md" % self.name
        self.k.update_pin(self.key, lambda q: {k: v for k, v in q.items() if k != "repo_path"})
        with contextlib.redirect_stderr(io.StringIO()):
            self.k.adopt_pins(wt, new, self.key, self.k.pins(), "moved")
        self.assertEqual((self.k.pins()[new]["space"], self.k.pins()[new]["repo_path"]), ("sp-1", str(self.top)))

    def test_deploy_guard_rechecks_space_before_drain_and_reads_mirror_store(self):
        """A moved space or torn map stops before draining, and mirror-only legacy settlements read src['gd']."""
        # 1. Pin moved from sp-a to sp-b before deploy_guard: never drains sp-a onto sp-b
        sp_a = self.pin()["space"]
        self.save(seq=5, D1="B")
        Room.events.append({"seq": 10, "at": "2026-12-20T10:10:00Z", "name": "memo-open", "from": {"name": "sam"}, "data": {}})
        self.pin(space="sp-b", url="https://spacesheep.dev/@sam/sp-b", events_after=0, events_at="", saves=[])
        Room.posts.clear()
        with self.assertRaisesRegex(self.k.DeployHeld, "page changed while this one was made"):
            self.k.deploy_guard(self.key, sp_a, self.pin().get("receipt"), self.doc, "docs/ds.md",
                                self.doc.read_text(), self.shown)
        self.assertEqual((Room.posts, self.pin()["space"], self.pin()["events_after"], self.pin()["saves"]),
                         ([], "sp-b", 0, []))
        # 2. Pin moved during drain while sp-b holds a Save: reports page changed, not waiting Saves
        real = self.k.drain_saves
        def move_during(*a, **kw):
            got = real(*a, **kw)
            self.pin(space="sp-c", saves=[dict(Room.events[0], space="sp-c")])
            return got
        self.pin(space=sp_a, url="https://spacesheep.dev/@sam/" + sp_a, saves=[], events_after=0)
        Room.events = Room.events[:1]
        with patch.object(self.k, "drain_saves", move_during), \
                self.assertRaisesRegex(self.k.DeployHeld, "page changed while this one was made"):
            self.k.deploy_guard(self.key, sp_a, self.pin().get("receipt"), self.doc, "docs/ds.md",
                                self.doc.read_text(), self.shown)
        # 3. Torn sheep.json before deploy_guard fails as pins unreadable without calling live_events
        pf = self.k.SHEEP_STATE / "sheep.json"
        whole = pf.read_text()
        pf.write_text(whole[:-20])
        Room.posts.clear()
        try:
            with self.assertRaisesRegex(self.k.DeployHeld, "pins unreadable"):
                self.k.deploy_guard(self.key, sp_a, None, self.doc, "docs/ds.md", self.doc.read_text(), self.shown)
            self.assertEqual(Room.posts, [])
        finally:
            pf.write_text(whole)
        # 4. Mirror-only commit with a legacy timestamp-only settlement line redeploys cleanly via src["gd"]
        self.pin(space=sp_a, url="https://spacesheep.dev/@sam/" + sp_a, saves=[], events_after=0, events_at="")
        Room.events = []
        self.route(sp_a)
        sha0 = git("rev-parse", "HEAD", at=self.top)
        self.keel("sheep", self.doc)
        self.pin(sha=sha0)
        self.save(seq=1, D1="B")
        self.drain()
        late = dict(self.pin()["saves"][0], space=sp_a)
        # Push a commit settling save 1 from a sibling clone into origin so self.top lacks it while the mirror holds it
        peer = T / ("peer-" + self.name)
        subprocess.run(["git", "clone", "-q", "-b", "claude/ds", str(T / (self.name + ".git")), str(peer)], check=True)
        pdoc = peer / "docs" / "ds.md"
        pdoc.write_text(pdoc.read_text() + "\n> **Settled.** Save %s: answered in review.\n" % self.at(1))
        git("add", "-A", at=peer)
        git("commit", "-qm", "legacy settle on peer", at=peer)
        git("push", "-q", "origin", "claude/ds", at=peer)
        c2 = git("rev-parse", "HEAD", at=peer)
        mirror = T / ("mirror-" + self.name + ".git")
        subprocess.run(["git", "clone", "-q", "--bare", str(T / (self.name + ".git")), str(mirror)], check=True)
        with patch.object(self.k, "origin_view", return_value=(mirror, "refs/heads/claude/ds")):
            out = self.look()
        self.assertEqual(out, ["%s: redeployed at %s" % (self.key, c2[:7])])
        self.assertEqual(self.pin()["sha"], c2)
        # the same Save on a lost page's pin holds no new page either: each earlier check reads src["gd"] too
        self.pin(space=None, old_space=sp_a, fork=None, held_sha=None, sha=sha0, saves=[late])
        with patch.object(self.k, "adopt_page", return_value=None), contextlib.redirect_stderr(io.StringIO()):
            self.k.sheep_blob(self.key, "refs/heads/claude/ds", gd=mirror)
        self.assertEqual((self.pin()["sha"], bool(self.pin()["space"])), (c2, True))
        # Unsettled mirror-only pageless Save still resolves page_fork from src["gd"] when holding
        self.pin(space=None, old_space=sp_a, fork=None, held_sha=None,
                 saves=[{"seq": 2, "at": self.at(2), "space": sp_a, "from": {"name": "sam"},
                         "data": {"items": {"D2": "A"}, "savedAt": self.at(2), "sha": sha0}}])
        src = {"top": self.top, "gd": mirror, "ref": "refs/heads/claude/ds", "branch": "claude/ds", "rel": "docs/ds.md",
               "slug": None, "figs": {}, "key": self.key, "repo": self.name, "text": pdoc.read_text(), "sha": c2}
        with self.assertRaisesRegex(self.k.DeployHeld, "1 Save from the page"):
            self.k.deploy_guard(self.key, None, self.pin().get("receipt"), None, "docs/ds.md", pdoc.read_text(), c2, src=src)
        self.assertEqual((self.pin().get("held_sha"), self.pin().get("fork")), (c2, git("rev-parse", "main", at=mirror)))


if __name__ == "__main__":
    unittest.main()
