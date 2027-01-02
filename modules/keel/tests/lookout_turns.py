"""lookout_turns.sh's cases (lookout-pass-faster). Every stand-in writes one line into one trace, so a case reads the order
the pass asked things in, never a wall clock; `--bench` gives the same stand-ins the delays the real ones have."""
import fcntl
import json
import os
import re
import shutil
import signal
import statistics
import subprocess
import sys
import threading
import time
import unittest
import unittest.mock as mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

T = Path(os.environ["TURNS_T"])
KEEL = str(Path(__file__).resolve().parents[1] / "bin/keel")
SLOW = {}   # stand-in → seconds a call of it takes
# what the bench's stand-ins take: git and harness here as read on a fleet node 2026-12-29, the queue as keel's own
# queue_prefetch records it on a Mac; the page, every host's harness, hail and the deploy are assumed
REAL = {"git": 0.7, "harness-here": 1.0, "harness-all": 4.0, "queue": 17.8, "page": 0.5, "hail": 1.0, "deploy": 3.0}
DOC = """# A doc (design, 2026-10-21)

Status: proposed — 0 of 2 decisions answered · action plan: 0 of 0 steps done · handed over 2026-10-21

- **D1 — Which way?** Body.
  - A — one way
  - B — the other way

  ➤ Recommended: A

  ➤ Answer:

- **D2 — Ship it?** Body.

  ➤ Recommended: yes

  ➤ Answer:

---

## Open feedback
"""
PEER = """#!%s
import json, os, sys, time
root, name, args = %r, os.path.basename(sys.argv[0]), sys.argv[1:]
kind = {"dispatch-queue": "queue", "spacesheep": "deploy"}.get(name, name)
if name == "harness":
    kind += "-all" if "all" in args else "-here"
if name == "dispatch-queue" and args[:1] == ["hosts"]:
    print('{"rows": {}}'); sys.exit(0)
with open(root + "/trace", "a") as f:
    f.write("%%s %%s\\n" %% (kind, " ".join(args)))
time.sleep(float(json.load(open(root + "/slow")).get(kind, 0)))
if name == "harness":
    recs = json.load(open(root + "/sessions"))
    if args[0] == "list":
        print(json.dumps(recs)); sys.exit(0)
    hit = [r for r in recs if r["session_id"].startswith(args[1]) or args[1].startswith(r["session_id"])]
    print(json.dumps(hit[0]) if hit else ""); sys.exit(0 if hit else 1)
if name == "hail" and os.path.exists(root + "/busy"):
    print(json.dumps({"verdict": "refused", "why": "busy", "target": args[0]})); sys.exit(2)
if name == "hail":
    print(json.dumps({"road": "socket", "verdict": "delivered", "target": args[0], "at": 0}))
if name == "dispatch-queue" and "--each" in args:
    for b in sys.stdin.read().split():
        print(json.dumps({"branch": b, "rc": 0, "line": ""}))
if name == "spacesheep":
    print(json.dumps({"uuid": args[args.index("--space") + 1] if "--space" in args else "x", "url": "https://spacesheep.dev/@o/p"}))
"""
NET = """#!%s
import json, os, sys, time
with open(%r, "a") as f:
    f.write("git %s\\n")
time.sleep(float(json.load(open(%r)).get("git", 0)))
os.execvp("git", ["git", "%s-pack"] + sys.argv[1:])
"""


def trace(line):
    with open(T / "trace", "a") as f:
        f.write(line + "\n")


class Page(BaseHTTPRequestHandler):
    rooms, gates = {}, {}   # gates: {page: [None or (reached, go), …]}: the page's comments reads in turn, one that waits until told

    def log_message(self, *a):
        pass

    def say(self, code, body, kind="application/json", **head):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        for k, v in head.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self):
        self.say(401, '{"error": "unauthorized"}')

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if self.path.startswith("/api/"):
            return self.say(404, '{"error": "not found"}')
        msg = json.loads(raw)
        if "id" not in msg:
            return self.say(202, "")
        if msg["method"] == "initialize":
            return self.say(200, json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {}}), Mcp_Session_Id="s-1")
        name, args = msg["params"]["name"], msg["params"]["arguments"]
        uid, out = args.get("uuid"), {"ok": True}
        trace("page %s %s" % (name, uid))
        time.sleep(SLOW.get("page", 0))
        if name == "list_comments":
            gate = self.gates[uid].pop(0) if self.gates.get(uid) else None
            if gate:
                gate[0].set()
                gate[1].wait(60)
            out = {"comments": []}
        if name == "live_events":
            evs = [e for e in self.rooms.get(uid, []) if e["seq"] > args.get("after", 0)]
            out = {"events": evs, "next_after": max([args.get("after", 0)] + [e["seq"] for e in evs]), "tabs_open": 1}
        if name == "live_push":
            (T / "receipt-at").write_text(repr(time.time()))
        res = {"jsonrpc": "2.0", "id": msg["id"], "result": {"content": [{"type": "text", "text": json.dumps(out)}]}}
        self.say(200, "event: message\ndata: %s\n\n" % json.dumps(res), "text/event-stream")


def git(where, *args):
    return subprocess.run(["git", "-C", str(where)] + list(args), capture_output=True, text=True, check=True).stdout.strip()


BY_HAND = "a pull by hand took it in while this pass was at it"
TRAILER = "Claude-" + "Session"   # in two parts: the publish gate reads the whole as a real session's link


class Turns(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(T / "c", ignore_errors=True)
        self.c = T / "c"
        for d in ("bin", "state", "sheep", "ask", "runs"):
            (self.c / d).mkdir(parents=True)
        SLOW.clear()
        self.slow()
        (T / "trace").write_text("")
        (T / "sessions").write_text("[]")
        (T / "busy").unlink(missing_ok=True)
        for name in ("harness", "hail", "dispatch-queue", "spacesheep"):
            self.tool(name, PEER % (sys.executable, str(T)))
        for verb in ("upload", "receive"):   # git's own network: each fetch, ls-remote and publish goes through one of these
            self.tool("git-" + verb, NET % (sys.executable, str(T / "trace"), verb, str(T / "slow"), verb))
        self.origin, self.repo = self.c / "origin.git", self.c / "demo"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        subprocess.run(["git", "clone", "-q", str(self.origin), str(self.repo)], check=True, capture_output=True)
        for k, v in (("maintenance.auto", "false"), ("gc.auto", "0"), ("remote.origin.uploadpack", str(self.c / "bin/git-upload")),
                     ("remote.origin.receivepack", str(self.c / "bin/git-receive"))):
            git(self.repo, "config", k, v)
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "init")
        git(self.repo, "push", "-q", "origin", "main")
        Page.rooms, Page.gates = {}, {}
        server = ThreadingHTTPServer(("127.0.0.1", 0), Page)
        server.daemon_threads = True
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        at = "http://127.0.0.1:%d" % server.server_address[1]
        self.env = dict(os.environ, MEMO_STATE_DIR=str(self.c / "state"), MEMO_SHEEP_STATE=str(self.c / "sheep"),
                        ASK_CACHE_DIR=str(self.c / "ask"), LOOKOUT_RUNS_DIR=str(self.c / "runs"), SPACESHEEP_KEY="ss_test",
                        MEMO_SHEEP_MCP=at + "/mcp", MEMO_SHEEP_APP=at, MEMO_SHEEP_BIN=str(self.c / "bin/spacesheep"),
                        LOOKOUT_HARNESS=str(self.c / "bin/harness"), LOOKOUT_HAIL=str(self.c / "bin/hail"),
                        LOOKOUT_DISPATCH_QUEUE=str(self.c / "bin/dispatch-queue"))
        self.live, self.keys = [], []
        (self.c / "state/lookout-armed").write_text('{"ts": 0, "by": "a fixture"}\n')

    def tool(self, name, text):
        f = self.c / "bin" / name
        f.write_text(text)
        f.chmod(0o755)

    def slow(self, **secs):
        SLOW.update({k.replace("_", "-"): v for k, v in secs.items()})
        (T / "slow").write_text(json.dumps(SLOW))

    def keel(self, *args, rc=0):
        r = subprocess.run([sys.executable, KEEL] + list(args), env=self.env, capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, rc, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def start(self, *args):
        p = subprocess.Popen([sys.executable, KEEL] + list(args), env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))   # a background caller hands on an ignored one
        self.addCleanup(lambda: (p.poll() is None and p.kill(), p.wait(), p.stdout.close()))
        return p

    def doc(self, name, live=True, rel=None, on=None):
        """A doc with D1 and D2 open on a branch of its own (ON: a doc's whose branch it shares), its page pinned here, its
        session idle here; its key."""
        branch, space, rel = "claude/laptop/2026-10-21-" + (on or name), "sp-" + name, rel or "docs/%s.md" % name
        git(self.repo, "checkout", "-q", *(() if on else ("-b",)), branch, *(() if on else ("main",)))
        (self.repo / "docs").mkdir(exist_ok=True)
        (self.repo / rel).write_text(DOC)
        git(self.repo, "add", rel)
        git(self.repo, "commit", "-q", "-m", "a doc", "-m", "%s: sess%s" % (TRAILER, name))
        git(self.repo, "push", "-q", "-u", "origin", branch)
        key = "demo@%s:%s" % (branch, rel)
        pins = self.pins()
        pins[key] = {"space": space, "url": "https://spacesheep.dev/@o/" + space, "sha": git(self.repo, "rev-parse", "HEAD"),
                     "fmt": 6, "repo_path": str(self.repo), "branch": branch}
        (self.c / "sheep/sheep.json").write_text(json.dumps(pins))
        git(self.repo, "checkout", "-q", "main")
        if live:
            self.live.append({"session_id": "sess%s-0000-full" % name, "state": "idle", "machine": "laptop", "branch": branch})
        (T / "sessions").write_text(json.dumps(self.live))
        self.keys.append(key)
        rows = [{"repo": "demo", "branch": k.partition("@")[2].partition(":")[0], "rel": k.partition(":")[2], "item": i, "title": "x",
                 "key": k + "#" + i} for k in self.keys for i in ("D1", "D2")]
        (self.c / "ask/asks.json").write_text(json.dumps({"t": 0, "asks": rows}))
        return key

    def pins(self):
        f = self.c / "sheep/sheep.json"
        return json.loads(f.read_text()) if f.exists() else {}

    def save(self, name, answer="B", seq=1):
        Page.rooms.setdefault("sp-" + name, []).append(
            {"seq": seq, "at": "2026-10-21T09:00:%02dZ" % seq, "name": "memo-save", "from": {"name": "owner"},
             "data": {"items": {"D1": answer}, "comments": [], "feedback": "", "savedAt": "2026-10-21T09:00:%02dZ" % seq}})

    def answer(self, name):
        key = next(k for k in self.keys if self.pins()[k]["space"] == "sp-" + name)
        text = git(self.origin, "show", key.partition("@")[2])
        return re.search(r"D1 —.*?➤ Answer:(.*?)\n- \*\*D2", text, re.S).group(1).strip()

    def rows(self, key, event="save"):
        f = self.c / "state/lookout.jsonl"
        rows = [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []
        return [r for r in rows if r.get("doc") == key and r.get("event") == event]

    def traced(self):
        return (T / "trace").read_text().splitlines()

    def place(self, word):
        """Where the first line that starts with WORD stands in the trace; past its end where none does."""
        return next((i for i, x in enumerate(self.traced()) if x.startswith(word)), len(self.traced()))

    def gate(self, name, nth=1):
        """The page's NTH comments read from now on held: (reached, go)."""
        got = threading.Event(), threading.Event()
        Page.gates["sp-" + name] = [None] * (nth - 1) + [got]
        return got

    def waits(self, secs=60):
        """Until a pass waits for its turn at lookout.lock; SECS at most (a lookout that shows no wait has none to show)."""
        end = time.time() + secs
        while time.time() < end:
            with open(self.c / "state/lookout-next.lock", "a") as f:
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    return
            time.sleep(0.05)

    def hails(self):
        return [x for x in self.traced() if x.startswith("hail ")]

    def state(self):
        return json.loads((self.c / "state/lookout-state.json").read_text())

    # 1. a pass's line says where its time went
    def test_the_line_names_each_stage_and_its_seconds(self):
        key = self.doc("a")
        self.keel("lookout")
        self.save("a")
        self.slow(git=0.2, page=0.2, hail=0.2, harness_here=0.2, harness_all=0.2)
        lock = open(self.c / "state/lookout.lock", "a")
        fcntl.flock(lock, fcntl.LOCK_EX)
        p = self.start("lookout", "--only", key)
        self.waits()
        time.sleep(0.5)
        lock.close()
        line = p.communicate(timeout=120)[0].strip().splitlines()[-1]
        self.assertRegex(line, r", \d+\.\ds · [a-z ]+ \d+\.\ds(, [a-z ]+ \d+\.\ds)+$")   # the stages' names alone, no doc's
        got = {m[0]: float(m[1]) for m in re.findall(r"([a-z ]+) (\d+\.\d)s", line.partition(" · ")[2])}
        got = {k.strip(): v for k, v in got.items()}
        for name in ("lock wait", "git fetch", "page reads", "commit and push", "hail", "run lookup"):
            self.assertGreaterEqual(got.get(name, 0), 0.2, "%s in %s" % (name, line))
        whole = float(re.search(r"calls?, (\d+\.\d)s", line).group(1))
        self.assertAlmostEqual(sum(got.values()) - got["lock wait"], whole, delta=1.0)

    # 2. a full pass gives the lock up between docs
    def test_a_full_pass_lets_a_save_through_between_two_docs(self):
        keys = [self.doc(x) for x in "abc"]
        self.keel("lookout")
        reached, go = self.gate("a")
        (T / "trace").write_text("")
        full = self.start("lookout")
        self.assertTrue(reached.wait(60))
        self.save("c")
        one = self.start("lookout", "--only", keys[2])
        self.waits()
        go.set()
        said, whole = one.communicate(timeout=120)[0], full.communicate(timeout=120)[0]
        self.assertEqual((one.returncode, full.returncode), (0, 0), said + whole)
        self.assertLess(self.place("page live_push sp-c"), self.place("page list_comments sp-b"), "\n".join(self.traced()))
        self.assertLess(self.place("page list_comments sp-b"), len(self.traced()))   # the turn over, the pass goes on
        self.assertEqual(self.answer("c"), "B")
        self.assertEqual([r["action"] for r in self.rows(keys[2])], ["hailed"])
        self.assertEqual(len(self.hails()), 1)
        self.assertEqual(sorted(self.state()["open"]), sorted(keys))
        self.keel("lookout")
        self.assertEqual(len(self.hails()), 1, "\n".join(self.traced()))

    def test_the_state_of_a_doc_read_meanwhile_is_the_other_passs(self):
        keys = [self.doc(x) for x in "ab"]
        self.keel("lookout")
        reached, go = self.gate("a")   # the full pass has read both docs at their first tips by then
        full = self.start("lookout")
        self.assertTrue(reached.wait(60))
        tree = self.c / "tree"
        git(self.repo, "worktree", "add", "-q", str(tree), "claude/laptop/2026-10-21-b")
        self.write_answer(tree, keys[1], "B")
        git(tree, "push", "-q", "origin", "HEAD")
        one = self.start("lookout", "--only", keys[1])
        self.waits()
        go.set()
        one.communicate(timeout=120), full.communicate(timeout=120)
        self.assertEqual(self.state()["open"][keys[1]]["items"], ["D2"])   # the full pass alone would put D1 back
        self.assertEqual(self.state()["open"][keys[0]]["items"], ["D1", "D2"])

    def write_answer(self, tree, key, words):
        """D1 answered in KEY's doc in the checkout TREE and committed there, as a pull by hand writes it."""
        f = tree / key.partition(":")[2]
        f.write_text(f.read_text().replace("Recommended: A\n\n  ➤ Answer:", "Recommended: A\n\n  ➤ Answer: " + words))
        git(tree, "commit", "-q", "-am", "an answer")

    def turn(self, key, meanwhile=lambda: None):
        """A full pass held at the first doc's page, MEANWHILE() run, then a one-doc pass on KEY let through; both ended."""
        reached, go = self.gate("a")
        full = self.start("lookout")
        self.assertTrue(reached.wait(60))
        meanwhile()
        one = self.start("lookout", "--only", key)
        self.waits()
        go.set()
        said = one.communicate(timeout=120)[0] + full.communicate(timeout=120)[0]
        self.assertEqual((one.returncode, full.returncode), (0, 0), said)
        return said

    def test_the_same_path_on_another_branch_is_another_doc(self):
        keys = [self.doc(x, rel="docs/d.md") for x in "abc"]
        self.keel("lookout")
        self.save("b")
        self.save("c")
        self.turn(keys[2])
        self.assertEqual([[r["action"] for r in self.rows(k)] for k in keys], [[], ["hailed"], ["hailed"]])
        self.assertEqual((self.answer("b"), self.answer("c")), ("B", "B"))

    def gated_start(self, key):
        """The result of a run's start for KEY's answer, put off: what the next pass collects and carries as pending."""
        ev = {"doc": key, "id": "answer:0", "event": "answer", "items": ["D1"]}
        d = self.c / "state/lookout-starts"
        d.mkdir(exist_ok=True)
        (d / "x.out.json").write_text(json.dumps({
            "row": dict(ev, action="dispatching", ts=time.time()), "result": {"action": "gated", "card": "no room"},
            "pending": self.event(key)}))

    def event(self, key):
        """KEY's answer as a pass carries it to the next one."""
        return {"doc": key, "id": "answer:0", "kind": "answer", "items": ["D1"], "branch": key.partition("@")[2].partition(":")[0],
                "rel": key.partition(":")[2], "skip": None}

    def carry(self, *events):
        self.keel("lookout")
        (self.c / "state/lookout-state.json").write_text(json.dumps(dict(self.state(), pending=list(events))))

    def pending(self):
        return [(q["doc"], q["id"]) for q in self.state()["pending"]]

    def test_a_siblings_start_collected_in_a_turn_stays_pending(self):
        a, b, c = self.doc("a"), self.doc("b"), self.doc("c", on="b")
        self.keel("lookout")
        self.turn(b, lambda: self.gated_start(c))
        self.assertEqual(self.pending(), [(c, "answer:0")])
        self.assertEqual(sorted(self.state()["open"]), sorted([a, b, c]))

    def test_a_start_the_full_pass_collected_stays_pending_past_a_turn(self):
        _, b, c = [self.doc(x) for x in "abc"]
        self.keel("lookout")
        self.gated_start(b)
        self.turn(c)
        self.assertEqual(self.pending(), [(b, "answer:0")])

    def test_a_start_the_full_pass_collected_is_the_other_passs_to_act_on(self):
        _, b = [self.doc(x) for x in "ab"]
        self.keel("lookout")
        self.gated_start(b)
        self.turn(b)
        self.assertEqual([r["action"] for r in self.rows(b, "answer")], ["gated", "hailed"])
        self.assertEqual(self.pending(), [])

    def test_a_start_collected_is_kept_when_the_full_pass_is_ended_in_a_turn(self):
        for sig in (signal.SIGKILL, signal.SIGINT):
            with self.subTest(sig=sig):
                self.setUp()
                _, b, c = [self.doc(x) for x in "abc"]
                self.keel("lookout")
                self.gated_start(b)
                (first, go_first), (mid, go_mid) = self.gate("a"), self.gate("c")
                full = self.start("lookout")
                self.assertTrue(first.wait(60))
                one = self.start("lookout", "--only", c)
                self.waits()
                go_first.set()
                self.assertTrue(mid.wait(60))   # the one-doc pass's turn
                full.send_signal(sig)
                time.sleep(0.5)
                go_mid.set()
                one.communicate(timeout=120), full.communicate(timeout=120)
                self.assertEqual((one.returncode, full.returncode != 0), (0, True))
                self.assertEqual(self.pending(), [(b, "answer:0")])

    def test_a_start_collected_by_a_pass_that_fails_in_its_turn_stays_pending(self):
        _, b = [self.doc(x) for x in "ab"]
        self.keel("lookout")
        (first, go_first), (mid, go_mid) = self.gate("a"), self.gate("b")
        full = self.start("lookout")
        self.assertTrue(first.wait(60))
        self.gated_start(b)
        one = self.start("lookout", "--only", b)
        self.waits()
        go_first.set()
        self.assertTrue(mid.wait(60))
        one.send_signal(signal.SIGINT)
        one.communicate(timeout=120)
        go_mid.set()
        said = full.communicate(timeout=120)[0]
        self.assertEqual((one.returncode != 0, full.returncode), (True, 0), said)
        self.assertEqual(self.pending(), [(b, "answer:0")])

    def at_the_acts(self, key, meanwhile=lambda: None):
        """A full pass held as it pulls a's Save, after its earlier acts, then a one-doc pass on KEY let through."""
        reached, go = self.gate("a", nth=2)
        full = self.start("lookout")
        self.assertTrue(reached.wait(60))
        meanwhile()
        one = self.start("lookout", "--only", key)
        self.waits()
        go.set()
        said = one.communicate(timeout=120)[0] + full.communicate(timeout=120)[0]
        self.assertEqual((one.returncode, full.returncode), (0, 0), said)
        return said

    def test_a_start_put_off_in_a_turn_after_the_full_pass_acted_stays_pending(self):
        self.doc("a")
        b, c = self.doc("b"), self.doc("c", on="b")
        self.carry(self.event(c))
        self.save("a")
        said = self.at_the_acts(b, lambda: self.gated_start(c))
        self.assertEqual([r["action"] for r in self.rows(c, "answer")], ["hailed", "gated"], said)
        self.assertEqual(self.pending(), [(c, "answer:0")], said)

    def test_a_save_taken_in_before_a_turn_on_its_doc_is_still_told(self):
        a = self.doc("a")
        self.keel("lookout")
        self.save("a")
        (T / "busy").write_text("")
        said = self.at_the_acts(a)
        self.assertEqual((self.answer("a"), self.pending()), ("B", [(a, "save:sp-a:1")]), said)
        (T / "busy").unlink()
        self.keel("lookout", "--only", a)
        self.assertEqual([r["action"] for r in self.rows(a)][-1], "hailed")
        self.assertIn("a Save from the doc's page is on its branch", self.hails()[-1])

    def test_a_pass_on_mains_key_is_no_read_of_an_unlanded_branchs_doc(self):
        keys = [self.doc(x, rel="docs/d.md") for x in "abc"]
        self.keel("lookout")
        self.save("b")
        self.turn("demo@main:docs/d.md")
        self.assertEqual(([r["action"] for r in self.rows(keys[1])], self.answer("b")), (["hailed"], "B"))

    def test_a_pass_that_dies_in_its_turn_leaves_its_doc_to_the_full_one(self):
        keys = [self.doc(x) for x in "ab"]
        self.keel("lookout")
        self.save("b")
        (first, go_first), (mid, go_mid) = self.gate("a"), self.gate("b")
        full = self.start("lookout")
        self.assertTrue(first.wait(60))
        one = self.start("lookout", "--only", keys[1])
        self.waits()
        go_first.set()
        self.assertTrue(mid.wait(60))
        one.kill()
        go_mid.set()
        said = full.communicate(timeout=120)[0]
        self.assertEqual(([r["action"] for r in self.rows(keys[1])], self.answer("b")), (["hailed"], "B"), said)

    def test_a_save_both_passes_read_is_acted_on_once(self):
        keys = [self.doc(x) for x in "ab"]
        self.keel("lookout")
        self.save("a")
        reached, go = self.gate("b")   # the full pass has read a's Save by then, and acts on it after the last page
        full = self.start("lookout")
        self.assertTrue(reached.wait(60))
        one = self.start("lookout", "--only", keys[0])
        self.waits()
        go.set()
        said, whole = one.communicate(timeout=120)[0], full.communicate(timeout=120)[0]
        self.assertIn("— hailed", said + whole)
        self.assertEqual([r["action"] for r in self.rows(keys[0])], ["hailed"])
        self.assertEqual(len(self.hails()), 1)
        self.assertEqual(git(self.origin, "rev-list", "--count", "main..claude/laptop/2026-10-21-a"), "2")
        self.assertEqual(self.state()["pending"], [])

    def test_a_second_full_pass_never_starts_in_the_turn_given_up(self):
        keys = [self.doc(x) for x in "ab"]
        self.keel("lookout")
        first, go_first = self.gate("a")
        full = self.start("lookout")
        self.assertTrue(first.wait(60))
        self.save("b")
        held, go_held = self.gate("b")
        one = self.start("lookout", "--only", keys[1])
        self.waits()
        go_first.set()
        self.assertTrue(held.wait(60))   # the one-doc pass has the lock, or, before it could, the full one still has
        self.assertIn("another pass is running", self.keel("lookout"))
        go_held.set()
        one.communicate(timeout=120), full.communicate(timeout=120)
        self.assertEqual((one.returncode, full.returncode), (0, 0))

    # 3. a Save's own doc first
    def test_the_save_is_taken_in_before_any_other_doc_or_peer_is_read(self):
        keys = [self.doc(x) for x in "az"]
        self.keel("lookout")
        (T / "trace").write_text("")
        self.save("a")
        self.keel("lookout", "--only", keys[0], "--only", keys[1])
        done = self.place("page live_push sp-a")
        self.assertLess(done, len(self.traced()))
        for later in ("harness-all", "queue", "page live_events sp-z", "page list_comments sp-z", "hail"):
            self.assertLess(done, self.place(later), later + "\n" + "\n".join(self.traced()))
        self.assertEqual([r["action"] for r in self.rows(keys[0])], ["hailed"])
        self.assertLessEqual(sum(x.startswith("git ") for x in self.traced()[:done]), 7, "\n".join(self.traced()))

    def test_a_save_whose_commit_owes_its_run_is_left_to_that_event(self):
        key, tree = self.doc("a"), self.c / "tree"
        self.keel("lookout")
        git(self.repo, "worktree", "add", "-q", str(tree), "claude/laptop/2026-10-21-a")
        self.write_answer(tree, key, "B")
        git(tree, "push", "-q", "origin", "HEAD")
        state = self.state()
        state["pending"].append({"doc": key, "id": "save:sp-a:1", "kind": "answer", "items": ["D1"], "owed": git(tree, "rev-parse", "HEAD"),
                                 "space": "sp-a", "branch": "claude/laptop/2026-10-21-a", "rel": "docs/a.md", "skip": None})
        (self.c / "state/lookout-state.json").write_text(json.dumps(state))
        self.save("a", "A")
        self.keel("lookout", "--only", key)
        self.assertEqual([(r["event"], r["action"]) for e in ("save", "answer") for r in self.rows(key, e) if r["id"] == "save:sp-a:1"],
                         [("answer", "hailed")])

    def test_the_watch_hands_a_saves_doc_on_alone_and_first(self):
        keys = [self.doc(x) for x in "abz"]
        w = watch(self.env)
        w.hand(keys[:2], "a branch moved on origin")
        w.hand(keys[2:], "a Save, seq 1, on page sp-z (held)")
        handed = []
        while w.dirty or w.proc:
            w.pass_tick(time.time())
            if w.proc:
                handed.append([x for x in w.proc.args if x in keys])
                w.proc.wait()
        self.assertEqual(handed, [keys[2:], keys[:2]])

    def test_a_branch_gone_from_origin_still_says_so(self):
        key = self.doc("a")
        self.keel("lookout")
        self.save("a")
        git(self.origin, "update-ref", "-d", "refs/heads/claude/laptop/2026-10-21-a")
        self.keel("lookout", "--only", key)
        row = self.rows(key)[-1]
        self.assertIn("the branch is absent from origin", row.get("card") or "")
        self.assertEqual((row["action"], self.hails(), len(self.pins()[key]["saves"])), ("gated", [], 1))

    def test_a_gone_branch_says_so_under_a_sheep_wait_too(self):
        key = self.doc("a")
        self.keel("lookout")
        self.save("a")
        git(self.origin, "update-ref", "-d", "refs/heads/claude/laptop/2026-10-21-a")
        with mock.patch.dict(os.environ):
            lock = load(self.env).wait_lock(key)
        lock.parent.mkdir(parents=True, exist_ok=True)
        with open(lock, "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.keel("lookout", "--only", key)
        self.assertEqual([r["action"] for r in self.rows(key)], ["gated"])

    # 4. a pull by hand under the pass
    def under_the_pass(self, meanwhile, plumb=BY_HAND, outcome=("taken",), told="a Save from the doc's page is on its branch"):
        """A one-doc pass on a Save, MEANWHILE(key, its branch's checkout) run after the pass's own pull has read the branch's
        tip and before it writes: its row's PLUMB, the board's OUTCOME and what the session is TOLD."""
        key, tree = self.doc("a"), self.c / "tree"
        git(self.repo, "worktree", "add", "-q", str(tree), "claude/laptop/2026-10-21-a")
        self.keel("lookout")
        self.save("a")
        reached, go = self.gate("a", nth=2)
        one = self.start("lookout", "--only", key)
        self.assertTrue(reached.wait(60))
        meanwhile(key, tree)
        go.set()
        said = one.communicate(timeout=120)[0]
        self.assertEqual(one.returncode, 0, said)
        row = self.rows(key)[-1]
        self.assertEqual((row["action"], row.get("plumb")), ("hailed", plumb), said)
        self.assertNotIn("refused", said)
        self.assertEqual(len(self.hails()), 1)
        self.assertIn(told, self.hails()[0])
        f = self.c / "state/page-saves.jsonl"
        notes = [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []
        self.assertEqual([x["outcome"] for x in notes if x.get("outcome")], list(outcome))

    def test_a_pull_by_hand_under_the_pass_ends_it_well(self):
        self.under_the_pass(lambda key, tree: self.keel("sheep", "pull", key, "--write", "--plumb"))
        self.assertEqual(self.answer("a"), "B")
        self.assertEqual(git(self.origin, "rev-list", "--count", "main..claude/laptop/2026-10-21-a"), "2")

    def test_a_pull_by_hand_not_on_origin_yet_is_no_diverging_refusal(self):
        def by_hand(key, tree):   # committed and off its pin, not pushed
            self.write_answer(tree, key, "B")
            pins = self.pins()
            pins[key]["saves"] = []
            (self.c / "sheep/sheep.json").write_text(json.dumps(pins))
        self.under_the_pass(by_hand, BY_HAND + ", its commit not on origin yet",
                            ("held",), "a Save waits on the doc's page")

    def test_a_save_a_pull_by_hand_refused_is_not_said_to_be_taken(self):
        def refuse(key, tree):
            pins = self.pins()
            pins[key]["refused_saves"] = pins[key].pop("saves")
            pins[key]["saves"] = []
            (self.c / "sheep/sheep.json").write_text(json.dumps(pins))
        self.under_the_pass(refuse, "nothing new", (), "a Save waits on the doc's page")
        self.assertEqual(self.answer("a"), "")


def load(env):
    """keel's module, on a case's scratch state: the watch, driven a tick at a time."""
    import importlib.machinery
    import importlib.util
    os.environ.update(env)
    loader = importlib.machinery.SourceFileLoader("keel_turns", KEEL)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("keel_turns", loader))
    loader.exec_module(mod)
    return mod


def watch(env):
    w = load(env).Watch(None)
    w.say = lambda msg: None
    return w


def bench(n):
    """N Saves the watch has just seen, each doc's session idle here and seven more docs' branches moved in the same breath:
    seconds from the watch's hand-over to the receipt on the page; then the same beside a full pass at a random point."""
    case = Turns()
    for word, full in (("the watch alone", False), ("beside a full pass of 8 docs", True)):
        took, line = [], ""
        for i in range(n):
            case.setUp()
            keys = [case.doc(x) for x in ["m"] + ["c%d" % j for j in range(7)]]
            case.keel("lookout")
            case.slow(**REAL)
            p = case.start("lookout") if full else None
            if p:
                time.sleep(2 + 7 * i % 23)
            case.save("m")
            (T / "receipt-at").unlink(missing_ok=True)
            w, t0 = watch(case.env), time.time()
            w.hand(keys[1:], "a branch moved on origin")
            w.hand(keys[:1], "a Save, seq 1, on page sp-m (held)")
            while w.dirty or w.proc:
                w.pass_tick(time.time())
                if w.proc and keys[0] in w.proc.args:
                    w.proc.wait()
                    line = (case.c / "state/lookout-watch-pass.log").read_text().strip().splitlines()[-1].partition(" event")[2]
                time.sleep(0.2)
            took.append(float((T / "receipt-at").read_text()) - t0)
            if p:
                p.communicate(timeout=300)
            case.doCleanups()
        took.sort()
        print("%s: %d Saves, median %.1f s, p90 %.1f s, worst %.1f s\n  the last one's pass: %s" % (
            word, len(took), statistics.median(took), took[min(len(took) - 1, int(0.9 * len(took)))], took[-1], line), flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--bench"]:
        bench(int((sys.argv[2:] or ["10"])[0]))
    else:
        unittest.main(verbosity=2)
