"""Where the server says a pin's page lives (repo-sheep-team S2; lib/scope_publish.py's page_evidence), run by
scope_pages.sh: one table of server answers, each read through both adapters, the CLI's `call` door (a stand-in CLI) and
keel's own MCP client (a loopback server).    page_evidence.py <keel> <scratch dir>"""
import importlib.machinery
import importlib.util
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

KEEL, T = Path(sys.argv.pop(1)).resolve(), Path(sys.argv.pop(1)).resolve()
SAY = T / "say.json"   # {tool: [the tool's text, whether it is an error]}, or {tool: {"rpc": message}}


class Server(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        msg = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        said = json.loads(SAY.read_text()).get((msg.get("params") or {}).get("name"), ["{}", False])
        res = {"error": {"code": -32000, "message": said["rpc"]}} if isinstance(said, dict) else {
            "result": {"content": [{"type": "text", "text": said[0]}], "isError": said[1]}}
        body = json.dumps(dict(res, jsonrpc="2.0", id=msg.get("id"))).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


SERVER = HTTPServer(("127.0.0.1", 0), Server)
threading.Thread(target=SERVER.serve_forever, daemon=True).start()
URL = "http://127.0.0.1:%d" % SERVER.server_address[1]
os.environ.update(MEMO_SHEEP_STATE=str(T / "sheep"), MEMO_STATE_DIR=str(T / "state"), MEMO_SHEEP_MCP=URL + "/mcp", MEMO_SHEEP_APP=URL)
loader = importlib.machinery.SourceFileLoader("page_evidence_keel", str(KEEL))
k = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
sys.modules[loader.name] = k
loader.exec_module(k)
sp = k.load_lib("scope_publish")
# the CLI, bent by FORM: `plain` prints the tool's JSON, or `✗ ` and its refusal at exit 1; `envelope` the MCP result whole
# at exit 0; `envelope-1` the same at exit 1 for an error
CLI = T / "spacesheep"
CLI.write_text("#!%s\n" % sys.executable + """import json, os, sys
said = json.load(open(os.environ["SAY"]))[sys.argv[2]]
form = os.environ["FORM"]
if isinstance(said, dict): sys.exit("spacesheep: " + said["rpc"])
if form == "plain" and said[1]: sys.exit("  \\u2191 spacesheep 9.9.9 is available\\n\\n  \\u2717 " + said[0])
print(said[0] if form == "plain" else json.dumps({"content": [{"type": "text", "text": said[0]}], "isError": said[1]}, ensure_ascii=False))
sys.exit(1 if form == "envelope-1" and said[1] else 0)
""")
CLI.chmod(0o755)

OLD, NEW = {"id": "id-old", "name": "old", "title": "New"}, {"id": "id-new", "name": "new", "title": "Old"}
PIN = {"space": "P", "team": "old", "team_id": "id-old", "team_space": "P"}
GONE = ({"code": "not_found", "message": "Space not found."}, True)


def page(*team, **top):
    """get_space's answer: page P, its team under `space` where TEAM gives one."""
    return dict({"space": dict({"id": "P"}, **({"team": team[0]} if team else {}))}, **top)


def adapters():
    for form in ("plain", "envelope", "envelope-1"):
        env = dict(os.environ, SAY=str(SAY), FORM=form, PYTHONIOENCODING="utf-8")
        yield form, lambda tool, args, env=env: sp.cli_call(str(CLI), env, tool, args)
    yield "mcp", sp.mcp_call(k.LazyMcp("key", timeout=10))


class PageEvidence(unittest.TestCase):
    def read(self, got, teams=None, pin=PIN, team="new"):
        """page_evidence's answer, the same through every adapter; GOT and TEAMS: a body, (body, is an error) or {"rpc": …}."""
        def said(v):
            v = v if isinstance(v, tuple) else (v, False)
            return v[0] if isinstance(v[0], dict) and "rpc" in v[0] else [v[0] if isinstance(v[0], str) else json.dumps(v[0]), v[1]]
        SAY.write_text(json.dumps({"get_space": said(got), "list_teams": said({"teams": [OLD, NEW]} if teams is None else teams)}))
        seen = [(name, sp.page_evidence(pin, team, sp.Reads(call))) for name, call in adapters()]
        for name, e in seen:
            self.assertEqual((e[:2], e[3:]), (seen[0][1][:2], seen[0][1][3:]), name)
        return seen[-1][1]

    def kinds(self, rows):
        for name, kind, cause, kw in rows:
            with self.subTest(name):
                e = self.read(**kw)
                self.assertEqual((e.kind, e.cause), (kind, cause), e)
                self.assertEqual(bool(e.why), kind == "unread")

    def test_where_a_page_lives(self):
        top = {"id": "P", "team": {"id": "id-new", "name": "New"}}
        self.kinds([
            ("nested team", "in", "", dict(got=page({"id": "id-new"}))),
            ("top-level team", "in", "", dict(got=top)),
            ("both, agreeing", "in", "", dict(got=page({"id": "id-new"}, team={"id": "id-new"}))),
            ("the registry names the Team by id", "in", "", dict(got=top, team="id-new")),
            ("by slug", "in", "", dict(got=top, teams=[OLD, {"id": "id-new", "slug": "new"}])),
            ("the former Team", "out", "", dict(got=page({"id": "id-old", "name": "New"}))),
            ("a third Team", "out", "", dict(got=page({"id": "id-3"}))),
            ("explicit null", "out", "", dict(got=page(None))),
            ("no team field", "unread", "no_field", dict(got=page())),
            ("team with no id", "unread", "answer", dict(got=page({"name": "new", "slug": "new"}))),
            ("team no object", "unread", "answer", dict(got=page("id-new"))),
            ("two teams", "unread", "answer", dict(got=page({"id": "id-new"}, team={"id": "id-old"}))),
            ("a team and null", "unread", "answer", dict(got=page({"id": "id-new"}, team=None))),
            ("another page", "unread", "other_page", dict(got={"id": "Q", "team": {"id": "id-new"}})),
            ("no page id", "unread", "other_page", dict(got={"team": {"id": "id-new"}})),
            ("two page ids", "unread", "other_page", dict(got=page({"id": "id-new"}, uuid="Q"))),
            ("a pin with no page", "unread", "no_page", dict(got=GONE, pin={"team": "old", "team_id": "id-old"})),
            ("space no object", "unread", "answer", dict(got={"id": "P", "space": None, "team": {"id": "id-new"}})),
        ])
        e = self.read(page({"id": "id-old", "name": "Shared"}, visibility="public"))
        self.assertEqual((e.want, e.live, e.live_name, e.was, e.claims), ("id-new", "id-old", "Shared", "id-old", True))
        self.assertEqual(sp.audience_wide(e.answer), ["public"])
        e = self.read(page({"id": "id-old", "name": "Shared"}, team={"id": "id-old"}))
        self.assertEqual(e.live_name, "Shared")
        for other in ({"id": "Q"}, {"id": "Q", "space": None}):   # another page's audience is not this one's
            self.assertIsNone(self.read(dict(other, visibility="public")).answer)
        e = self.read(page(visibility="public"))   # placement unread, the audience still there to read
        self.assertEqual((e.kind, sp.audience_wide(e.answer)), ("unread", ["public"]))
        e = self.read(page(None), pin={"space": "P"})
        self.assertEqual((e.kind, e.live, e.claims), ("out", "", False))

    def test_teams_are_told_apart_by_id(self):
        reused = [{"id": "id-old", "name": "renamed"}, {"id": "id-9", "name": "old"}, NEW]
        self.kinds([
            ("the former handle reused", "gone", "", dict(got=GONE, teams=reused)),
            ("a page in the Team that took the handle", "out", "", dict(got=page({"id": "id-9"}), teams=reused)),
            ("the requested handle reused", "out", "", dict(got=page({"id": "id-old"}), teams=reused, team="old")),
            ("another Team named as the requested one", "out", "", dict(got=page({"id": "id-9", "name": "new", "slug": "new"}))),
            ("one Team renamed", "in", "", dict(got=page({"id": "id-old"}), teams=reused, team="renamed")),
            ("a title is no handle", "unread", "target", dict(got=page({"id": "id-new"}), team="Old")),
            ("two Teams on one handle", "unread", "ambiguous", dict(got=page({"id": "id-new"}), teams=[NEW, {"id": "id-9", "slug": "new"}])),
            ("a handle that is another's id", "unread", "ambiguous", dict(got=page({"id": "id-new"}), teams=[NEW, {"id": "new"}])),
            ("the requested Team not listed", "unread", "target", dict(got=page({"id": "id-new"}), teams=[OLD])),
        ])

    def test_loss_is_proved_or_unread(self):
        text = "upstream said not_found"
        self.kinds([
            ("proved", "gone", "", dict(got=GONE)),
            ("a cross in its words", "gone", "", dict(got=('{"code": "not_found", "message": "no \u2717 page"}', True))),
            ("an error that is the code", "gone", "", dict(got=({"error": "not_found"}, True))),
            ("a pin with no Team", "gone", "", dict(got=GONE, pin={"space": "P"})),
            ("…its destination not listed", "unread", "target", dict(got=GONE, pin={"space": "P"}, teams=[OLD])),
            ("the former Team deleted, or this key off it", "unread", "former", dict(got=GONE, teams=[NEW])),
            ("the former handle on another Team, its id gone", "unread", "former", dict(got=GONE, teams=[{"id": "id-9", "name": "old"}, NEW])),
            ("no id on the pin", "unread", "no_id", dict(got=GONE, pin={"space": "P", "team": "old", "team_space": "P"})),
            ("an id proved for another page", "unread", "no_id", dict(got=GONE, pin=dict(PIN, team_space="Q"))),
            ("only the checked page left on the pin", "unread", "no_id", dict(got=GONE, pin={"space": "P", "team_space": "P"})),
            ("an id left with no Team", "unread", "no_id", dict(got=GONE, pin={"space": "P", "team_id": "id-old"})),
            ("denied", "unread", "server", dict(got=({"code": "forbidden", "message": text}, True))),
            ("denied, over an error of not_found", "unread", "server", dict(got=({"code": "forbidden", "error": "not_found"}, True))),
            ("words alone", "unread", "server", dict(got=(text, True))),
            ("not_found in an answer", "unread", "other_page", dict(got=GONE[0])),
            ("a JSON-RPC error", "unread", "server", dict(got={"rpc": "Session not_found"})),
            ("list_teams fails", "unread", "server", dict(got=GONE, teams={"rpc": "down"})),
            ("list_teams not_found", "unread", "server", dict(got=GONE, teams=GONE)),
            ("list_teams with no list", "unread", "answer", dict(got=GONE, teams={"teams": None})),
            ("more Teams than one page", "unread", "answer", dict(got=GONE, teams={"teams": [OLD, NEW], "page": {"next": "c1"}})),
            ("…its cursor at the top", "unread", "answer", dict(got=GONE, teams={"teams": [OLD, NEW], "next": "c1"})),
            ("the last page", "gone", "", dict(got=GONE, teams={"teams": [OLD, NEW], "page": {"next": ""}})),
            ("a listed Team with no id", "unread", "answer", dict(got=GONE, teams=[OLD, NEW, {"name": "x"}])),
        ])

    def test_a_refusal_keeps_its_code_past_the_cut_message(self):
        long = {"message": "x" * 400, "code": "not_found"}   # the code after the 200 characters keel's Stop shows
        self.assertEqual(self.read((long, True)).kind, "gone")
        with self.assertRaises(k.Stop) as stop:
            k.Mcp("key").call("get_space", {"uuid": "P"})
        self.assertEqual(str(stop.exception), "spacesheep get_space refused: " + json.dumps(long)[:200])

    def test_what_is_not_json_or_does_not_answer_is_unread(self):
        self.assertEqual((self.read("<html>").kind, self.read("7").kind), ("unread", "unread"))
        self.assertEqual(self.read(page({"id": "id-new"}), teams="[").cause, "server")
        self.assertEqual(sp.refusal_of('{"level": "warn"}\n  \u2717 {"code": "not_found"}'), {"code": "not_found"})
        down = sp.cli_call(str(T / "none"), {}, "get_space", [])
        self.assertEqual(down[0], "unread")
        late = sp.mcp_call(type("Late", (), {"call": lambda *a: (_ for _ in ()).throw(TimeoutError())})())
        self.assertEqual(late("get_space", []), ("unread", "TimeoutError"))

    def test_one_list_an_account_one_get_a_page_and_nothing_shared(self):
        def account(teams, pages):
            asked = []

            def call(tool, args):
                asked.append((tool,) + tuple(v for _, v in args))
                return ("ok", {"teams": teams}) if tool == "list_teams" else pages.get(args[0][1], ("gone", None))
            return asked, sp.Reads(call)
        on, a = account([OLD, NEW], {"P": ("ok", page({"id": "id-new"})), "D": ("unread", "down")})
        off, b = account([NEW], {})
        for _ in range(2):   # twins on one page, a failure too
            self.assertEqual([sp.page_evidence(dict(PIN, space=s, team_space=s), "new", a).kind for s in "PGD"], ["in", "gone", "unread"])
            self.assertEqual(sp.page_evidence(PIN, "new", b).cause, "former")
        self.assertEqual(sorted(on), [("get_space", "D"), ("get_space", "G"), ("get_space", "P"), ("list_teams",)])
        self.assertEqual(sorted(off), [("get_space", "P"), ("list_teams",)])


if __name__ == "__main__":
    unittest.main()
