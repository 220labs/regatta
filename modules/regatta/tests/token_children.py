#!/usr/bin/env python3
"""A token login's children get its token (token-children, 2026-11-29). tests/check.sh runs it.

    python3 -I token_children.py <core dir> <repo root>

A `claude setup-token` login (lighthouse's token_secret rows) signs in by CLAUDE_CODE_OAUTH_TOKEN alone, read from its
home's `.oauth-token`; Claude Code hands that variable to no child (absent from Bash and from hooks on CLI 2.1.332), so a
`claude -p` a run starts would sign in from a home with no credential. The core's token_login_env is the one rule;
these cases hold it and each road to it:
  - token_login_env: a token row's home gives its token; an OAuth home with a stray `.oauth-token` gives nothing; a
    caller's own credential stands; a file of the wrong shape, an unnamed dir and a registry that does not read give
    nothing; the default dir counts when CLAUDE_CONFIG_DIR is unset.
  - the gate's `_classify_claude` (every classify site the tables route to Claude) and `claude_env` (the scripts that
    start `claude -p` on a gate row themselves): a child started with CLAUDE_CONFIG_DIR alone reaches a stub Messages
    API with the token as its bearer (the real CLI where one is installed, else a stand-in that sends what it was
    given), and the stray file never leaves.
  - the login walk (evolve-gate-login): with no login named, claude_env takes the login `account pick --cached
    --repo` picks for the call's routes (a key, an issue's owner/name, a bare name, the logbook, a path), only where
    every route agrees; no route, a failed pick or a caller's own login: the env as it was. claude_bin's order.
  - the fence's Claude arm (the council's): a token home's token on the arm's pipe, a stray file never.
  - every `claude -p` a module builds from a gate row's flags takes `claude_env()`, by an AST walk.
Fake tokens only, in a temp root; the suite moves HOME, the config dir and the registry there first.
"""
import ast
import atexit
import hashlib
import http.server
import json
import os
import shutil
import sys
import tempfile
import threading
from pathlib import Path

sys.dont_write_bytecode = True   # loading the core must leave no __pycache__ in the checkout

CORE = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
ROOT = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else CORE.parents[1]
T = Path(tempfile.mkdtemp(prefix="token-children-")).resolve()
atexit.register(shutil.rmtree, str(T), True)
HOME = T / "hm"
for k in [k for k in os.environ if k.startswith(("CLAUDE", "ANTHROPIC_"))]:
    os.environ.pop(k)   # the session's own login and nesting mark: each case sets what it judges
os.environ.update(HOME=str(HOME), REGATTA_CONFIG=str(T / "cfg"), ACCOUNTS_FILE=str(T / "accounts.json"),
                  CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", DISABLE_AUTOUPDATER="1")
for k in ("REGATTA_HOME", "GATE_TABLE"):
    os.environ.pop(k, None)
os.environ["GATE_LOG"] = str(T / "gate.jsonl")
sys.path.insert(0, str(CORE / "tests"))
import own_config  # noqa: E402
own_config.own(str(T), "token_children.py")
sys.path.insert(0, str(CORE / "hooks"))
import common  # noqa: E402
import fence  # noqa: E402

FAILS = []


def check(got, want, what):
    if got == want:
        print("ok   %s" % what)
    else:
        FAILS.append(what)
        print("FAIL %s\n     expected %r\n     got      %r" % (what, want, got))


def fake(n):
    # a stand-in of 16 characters or more (F7 scans for it); built in parts, so no line holds a key-like assignment
    return "sk-ant-" + "oat01-" + "standin-%02d-" % n + "x" * 8


def home(name, token=None, mode=0o600):
    d = HOME / name
    d.mkdir(parents=True, exist_ok=True)
    if token is not None:
        p = d / ".oauth-token"
        p.write_text(token + "\n")
        os.chmod(p, mode)
    return d


TOK, STRAY = fake(1), fake(2)
TILDE = "~" + "/"   # a home-relative row, written in parts (the publish gate reads a home path)
TOKEN_HOME, OAUTH_HOME = home(".acct-tk", TOK), home(".acct-oa", STRAY)
LOOSE_HOME = home(".acct-loose", fake(3), mode=0o644)
DEFAULT_HOME = home(".claude", fake(4))
(T / "accounts.json").write_text(json.dumps({"accounts": [
    {"label": "acct-tk", "provider": "claude", "home": TILDE + ".acct-tk", "token_secret": "TK_S", "enabled": False},
    {"label": "acct-oa", "provider": "claude", "home": TILDE + ".acct-oa"},
    {"label": "acct-loose", "provider": "claude", "home": TILDE + ".acct-loose", "token_secret": "LO_S"},
    {"label": "acct-x", "provider": "codex", "home": TILDE + ".acct-tk-codex", "token_secret": "X"},
]}))

# --- the rule ---------------------------------------------------------------------------------------------------
E = common.token_login_env
check(E({"CLAUDE_CONFIG_DIR": str(TOKEN_HOME)}), {"CLAUDE_CODE_OAUTH_TOKEN": TOK},
      "a token row's home (a parked row too): its token")
check(E({"CLAUDE_CONFIG_DIR": TILDE + ".acct-tk/"}), {"CLAUDE_CODE_OAUTH_TOKEN": TOK}, "  named with ~ and a trailing slash")
check(E({"CLAUDE_CONFIG_DIR": str(OAUTH_HOME)}), {}, "an OAuth home with a stray .oauth-token: nothing")
check(E({"CLAUDE_CONFIG_DIR": str(TOKEN_HOME), "CLAUDE_CODE_OAUTH_TOKEN": fake(5)}), {},
      "a caller's own token stands: nothing added")
check(E({"CLAUDE_CONFIG_DIR": str(TOKEN_HOME), "ANTHROPIC_API_KEY": "k"}), {}, "  an API key the caller set, the same")
check(E({"CLAUDE_CONFIG_DIR": str(LOOSE_HOME)}), {}, "a token file readable by others (0644): nothing")
check(common.oauth_token_state(LOOSE_HOME)[2], "%s/.oauth-token has mode 0o644, expected 0600" % LOOSE_HOME,
      "  oauth_token_state says why")
check(E({"CLAUDE_CONFIG_DIR": str(home(".acct-none"))}), {}, "a dir no row names: nothing")
check(E({}), {}, "no CLAUDE_CONFIG_DIR, and the default dir is no token row: nothing")
os.symlink(TOKEN_HOME, HOME / ".acct-link")
check(E({"CLAUDE_CONFIG_DIR": str(HOME / ".acct-link")}), {}, "a link to a token home: nothing (the file's rule)")
os.environ["ACCOUNTS_FILE"] = str(T / "torn.json")
(T / "torn.json").write_text('{"accounts": [')
check(E({"CLAUDE_CONFIG_DIR": str(TOKEN_HOME)}), {}, "a registry that does not read: nothing")
(T / "torn.json").write_text('{"accounts": 5}')
check(E({"CLAUDE_CONFIG_DIR": str(TOKEN_HOME)}), {}, "  a registry whose accounts is no list: nothing, never a TypeError")
(T / "torn.json").write_text(json.dumps({"accounts": [{"label": ["odd"], "provider": "claude"},
    {"label": "acct-tk", "provider": "claude", "home": TILDE + ".acct-tk", "token_secret": "T_S"}]}))
check(E({"CLAUDE_CONFIG_DIR": str(TOKEN_HOME)}), {}, "  a row whose label does not hash: nothing, never a TypeError")
(T / "torn.json").write_text(json.dumps({"accounts": [{"label": "acct-nul", "provider": "claude", "home": "/x\u0000y"},
    {"label": "acct-tk", "provider": "claude", "home": TILDE + ".acct-tk", "token_secret": "T_S"}]}))
check(E({"CLAUDE_CONFIG_DIR": str(TOKEN_HOME)}), {"CLAUDE_CODE_OAUTH_TOKEN": TOK},
      "  a row whose home holds a NUL is skipped, never a ValueError: the token row after it still reads")
(T / "default.json").write_text(json.dumps({"accounts": [
    {"label": "acct-d", "provider": "claude", "home": TILDE + ".claude", "token_secret": "D_S"}]}))
os.environ["ACCOUNTS_FILE"] = str(T / "default.json")
check(E({}), {"CLAUDE_CODE_OAUTH_TOKEN": fake(4)}, "no CLAUDE_CONFIG_DIR on a default dir that is a token row: its token")
os.environ["ACCOUNTS_FILE"] = str(T / "accounts.json")
bad = home(".acct-bad")
(bad / ".oauth-token").write_text("two words\n")
os.chmod(bad / ".oauth-token", 0o600)
check(common.oauth_token_state(bad)[0], None, "a file holding a space is no token")

# --- the stub Messages API --------------------------------------------------------------------------------------
SEEN = []


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()[:12]


class Stub(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers.get("content-length") or 0))
        auth = self.headers.get("authorization") or ""
        SEEN.append(digest(auth) if auth else "")   # never the token itself, even in a temp file
        b = json.dumps({"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-haiku-4-5",
                        "content": [{"type": "text", "text": "{}"}], "stop_reason": "end_turn", "stop_sequence": None,
                        "usage": {"input_tokens": 1, "output_tokens": 1}}).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        self.send_response(404)
        self.end_headers()

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Stub)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["ANTHROPIC_BASE_URL"] = "http://127.0.0.1:%d" % srv.server_address[1]

# a stand-in where no CLI is installed: sends its CLAUDE_CODE_OAUTH_TOKEN as the real CLI does, then answers
STAND_IN = T / "bin" / "claude"
STAND_IN.parent.mkdir()
STAND_IN.write_text('''#!/usr/bin/env python3
import json, os, sys, urllib.request
sys.stdin.read()
t = os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")
if not t:
    print(json.dumps({"type": "result", "is_error": True, "result": "Not logged in"})); sys.exit(1)
r = urllib.request.Request(os.environ["ANTHROPIC_BASE_URL"] + "/v1/messages", data=b"{}",
                           headers={"authorization": "Bearer " + t, "content-type": "application/json"})
urllib.request.urlopen(r, timeout=20).read()
print(json.dumps({"type": "result", "is_error": False, "result": "{}", "total_cost_usd": 0}))
''')
os.chmod(STAND_IN, 0o755)
real = shutil.which("claude")
CLIS = [("the stand-in", str(STAND_IN))] + ([("the real CLI", real)] if real else [])
if not real:
    print("SKIP the real CLI's cases: no claude on PATH")

sys.path.insert(0, str(CORE / "bin"))
gate = common.load_source("gate", CORE / "bin" / "gate")
ROW = {"site": "test.token-children", "provider": "claude", "model": "claude-haiku-4-5", "kind": "classify"}


def classify_under(cfg, cli):
    """The gate's Claude classifier started with CLAUDE_CONFIG_DIR alone; what the stub saw."""
    SEEN.clear()
    os.environ["CLAUDE_CONFIG_DIR"], os.environ["CLAUDE_BIN"] = str(cfg), cli
    try:
        gate._classify_claude(ROW, {"i1": "the sky"}, "Is it blue?", {"yes": "it is", "no": "it is not"}, None, 30)
    except gate.GateError:
        pass   # the stub's answer carries no label: only the request's bearer is judged
    finally:
        os.environ.pop("CLAUDE_CONFIG_DIR")
        os.environ.pop("CLAUDE_BIN")
    return sorted(set(SEEN))


for name, cli in CLIS:
    check(classify_under(TOKEN_HOME, cli), [digest("Bearer " + TOK)],
          "gate classify on a token home, %s: the stub Messages API sees the home's token" % name)
    check(digest("Bearer " + STRAY) in classify_under(OAUTH_HOME, cli), False,
          "  an OAuth home with a stray .oauth-token, %s: the stray token never leaves" % name)

os.environ["CLAUDE_CONFIG_DIR"], os.environ["CLAUDECODE"] = str(TOKEN_HOME), "1"
e = gate.claude_env()
check((e.get("CLAUDE_CODE_OAUTH_TOKEN") == TOK, "CLAUDECODE" in e, e["CLAUDE_CONFIG_DIR"]), (True, False, str(TOKEN_HOME)),
      "gate.claude_env (the scripts' own claude -p): the token added, the nesting mark dropped")
check(gate.claude_env({"CLAUDE_CONFIG_DIR": str(OAUTH_HOME)}), {"CLAUDE_CONFIG_DIR": str(OAUTH_HOME)},
      "  an OAuth home: nothing added")
check("CLAUDE_CODE_OAUTH_TOKEN" in os.environ, False, "  this process's environment is left as it was")
os.environ.pop("CLAUDE_CONFIG_DIR")
os.environ.pop("CLAUDECODE")

# --- the login walk: with no login named, claude_env takes the one `account pick --cached --repo` picks for the
# call's routes, and only where every route agrees (evolve-gate-login); no route, no pick ---------------------------
PICK_LOG = T / "pick-args.jsonl"
REG = T / "repos.json"
REG.write_text(json.dumps({"repos": {
    "alpha": {"github": "owner/alpha"}, "grp/beta": {"github": "owner/beta"},
    "one/twin": {}, "two/twin": {}, "solo": {}, "grp/solo": {}}}))
os.environ["CLAUDE_REPOS_JSON"] = str(REG)
(T / "cfg" / "helm").mkdir(parents=True, exist_ok=True)
(T / "cfg" / "helm" / "logbook-repo").write_text("owner/the-logbook\n")


def pick_stub(name, rc, answers):
    """A stand-in `account`: logs its argv; answers ANSWERS[<--repo>] (else ANSWERS["*"]) as JSON with exit RC."""
    p = T / "bin" / name
    p.write_text("#!/usr/bin/env python3\nimport json, sys\n"
                 "open(%r, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
                 "a = json.loads(%r)\nr = sys.argv[sys.argv.index('--repo') + 1] if '--repo' in sys.argv else ''\n"
                 "print(json.dumps(a.get(r, a.get('*'))))\nsys.exit(%d)\n" % (str(PICK_LOG), json.dumps(answers), rc))
    os.chmod(p, 0o755)
    return str(p)


def to(home):
    return {"account": "acct-x", "provider": "claude", "env": {"CLAUDE_CONFIG_DIR": str(home)} if home else {}}


def picked_env(stub, repo=None, env=None):
    gate._PICKS.clear()
    if PICK_LOG.exists():
        PICK_LOG.unlink()
    os.environ["GATE_ACCOUNT"] = stub
    try:
        return gate.claude_env(env if env is not None else {"PATH": os.environ.get("PATH", "")}, repo=repo)
    finally:
        os.environ.pop("GATE_ACCOUNT")


def routes():
    """The --repo each pick was asked for, in order."""
    calls = [json.loads(x) for x in PICK_LOG.read_text().splitlines()] if PICK_LOG.exists() else []
    for c in calls:
        assert c[:5] == ["pick", "--cached", "--provider", "claude", "--json"], c
    return [c[c.index("--repo") + 1] for c in calls]


ok_stub = pick_stub("account-ok", 0, {"*": to(TOKEN_HOME)})
e = picked_env(ok_stub, repo="alpha")
check((e.get("CLAUDE_CONFIG_DIR"), e.get("CLAUDE_CODE_OAUTH_TOKEN") == TOK, routes()), (str(TOKEN_HOME), True, ["alpha"]),
      "claude_env, no CLAUDE_CONFIG_DIR, a registry key: the login picked for it reaches the child, and its token")
e = picked_env(ok_stub)
check(("CLAUDE_CONFIG_DIR" in e, routes()), (False, []),
      "  no repo named: no pick (an unrouted pick would skip the tenants' rules), the env as it was")
e = picked_env(ok_stub, repo="owner/unknown")
check(("CLAUDE_CONFIG_DIR" in e, routes()), (False, []), "  a source no repo answers to: no pick")
e = picked_env(ok_stub, repo="owner/beta")
check((e.get("CLAUDE_CONFIG_DIR"), routes()), (str(TOKEN_HOME), ["grp/beta"]), "  an issue's owner/name: the key whose github it is")
e = picked_env(ok_stub, repo="OWNER/Beta")
check(routes(), ["grp/beta"], "  …matched as GitHub matches it, case aside")
e = picked_env(ok_stub, repo="stranger/alpha")
check(("CLAUDE_CONFIG_DIR" in e, routes()), (False, []),
      "  another owner's same-named repo (no key's github): no route to that key, no pick")
e = picked_env(ok_stub, repo="beta")
check(routes(), ["grp/beta"], "  a bare name (jev.repo_of's): the nested key whose last part it is")
e = picked_env(ok_stub, repo="owner/the-logbook")
check(routes(), [str(ROOT)], "  the project's logbook (helm/logbook-repo): the framework's own checkout")
e = picked_env(ok_stub, repo=str(T / "some-repo"))
check(routes(), [str(T / "some-repo")], "  a path: itself")
e = picked_env(pick_stub("account-split", 0, {"one/twin": to(TOKEN_HOME), "two/twin": to(OAUTH_HOME)}), repo="twin")
check(("CLAUDE_CONFIG_DIR" in e, routes()), (False, ["one/twin", "two/twin"]),
      "  a name two keys share, whose picks differ: no login taken")
e = picked_env(pick_stub("account-solo", 0, {"solo": to(TOKEN_HOME), "grp/solo": to(OAUTH_HOME)}), repo="solo")
check(("CLAUDE_CONFIG_DIR" in e, routes()), (False, ["grp/solo", "solo"]),
      "  a bare name that is a key and ends a nested one: both asked, and their picks differ: no login taken")
e = picked_env(ok_stub, repo="solo")
check((e.get("CLAUDE_CONFIG_DIR"), routes()), (str(TOKEN_HOME), ["grp/solo", "solo"]), "  …and where they agree: taken")
e = picked_env(ok_stub, repo="grp/solo")
check(routes(), ["grp/solo"], "  a nested key named whole: itself alone")
e = picked_env(pick_stub("account-none-early", 3, {"*": {"account": None}}), repo=["alpha", "grp/beta"])
check(("CLAUDE_CONFIG_DIR" in e, routes()), (False, ["alpha"]), "  the first route with no answer ends the walk: no more picks")
slow = T / "bin" / "account-slow"
slow.write_text("#!/usr/bin/env python3\nimport json, sys, time\n"
                "open(%r, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\ntime.sleep(0.6)\n"
                "print(json.dumps(%r))\n" % (str(PICK_LOG), to(TOKEN_HOME)))
os.chmod(slow, 0o755)
saved_timeout, gate.PICK_TIMEOUT = gate.PICK_TIMEOUT, 1
e = picked_env(str(slow), repo=["alpha", "grp/beta", "solo"])
gate.PICK_TIMEOUT = saved_timeout
check(("CLAUDE_CONFIG_DIR" in e, len(routes()) < 3), (False, True),
      "  one deadline for every route (PICK_TIMEOUT in all): the walk past it takes no login")
e = picked_env(ok_stub, repo=["alpha", "grp/beta"])
check((e.get("CLAUDE_CONFIG_DIR"), routes()), (str(TOKEN_HOME), ["alpha", "grp/beta"]), "  a list of sources (a scope's members) that agree: taken")
e = picked_env(pick_stub("account-none", 3, {"*": {"account": None, "skipped": [["acct-tk", "week 99%"]]}}), repo="alpha")
check(("CLAUDE_CONFIG_DIR" in e, "CLAUDE_CODE_OAUTH_TOKEN" in e), (False, False), "  no login with room (exit 3): the env as it was")
e = picked_env(pick_stub("account-torn", 0, {"*": "not an answer"}), repo="alpha")
check("CLAUDE_CONFIG_DIR" in e, False, "  an answer that does not read: the env as it was")
e = picked_env(pick_stub("account-default", 0, {"*": to(None)}), repo="alpha")
check("CLAUDE_CONFIG_DIR" in e, False, "  the default dir picked (env {}): CLAUDE_CONFIG_DIR stays unset")
e = picked_env(ok_stub, repo="alpha", env={"CLAUDE_CONFIG_DIR": str(OAUTH_HOME)})
check((e.get("CLAUDE_CONFIG_DIR"), routes()), (str(OAUTH_HOME), []), "  a caller's own CLAUDE_CONFIG_DIR stands: no pick")
e = picked_env(ok_stub, repo="alpha", env={"CLAUDE_CODE_OAUTH_TOKEN": fake(6)})
check(("CLAUDE_CONFIG_DIR" in e, routes()), (False, []), "  a caller's own login token stands: no pick")
REG.write_text('{"repos": ')
e = picked_env(ok_stub, repo="alpha")
check(("CLAUDE_CONFIG_DIR" in e, routes()), (False, []), "  a registry that does not read: no pick")
REG.write_text(json.dumps({"repos": {"alpha": {}}}))
gate._PICKS.clear()
os.environ["GATE_ACCOUNT"] = ok_stub
if PICK_LOG.exists():
    PICK_LOG.unlink()
gate.claude_env({}, repo="alpha"), gate.claude_env({}, repo="alpha")
check(len(routes()), 1, "  two children in a row: one pick serves both (PICK_TTL)")
# S20: OLD findings 3/6 came from scope iteration absent on main. Keep that absence and the valid route.
mal_reg = {"repos": {"alpha": {}, "grp/beta": {}}, "scopes": {
    "note": "comment", "integer": {"repos": 5}, "string": {"repos": "client/*"},
    "range": {"repos": ["client/[b-a]"]}, "wild": {"repos": ["*/*", "**"]},
    "valid": {"login": "acct-x", "repos": ["alpha"]}}}
REG.write_text(json.dumps(mal_reg))
check([gate._routes(s, mal_reg, common) for s in ("stranger/alpha", "owner/unknown", "c")], [[], [], []],
      "  malformed scopes and globs never infer a route for an unknown owner/name")
e = picked_env(ok_stub, repo=["alpha", "owner/unknown"])
check((e.get("CLAUDE_CONFIG_DIR"), routes()), (str(TOKEN_HOME), ["alpha"]),
      "  the registered companion still routes beside malformed scopes")
# a landing's bars are read by _finish_dir alone, and only after a pick that said no login has room
late_stub = T / "bin" / "account-late"
late_stub.write_text("#!/usr/bin/env python3\nimport importlib.util, json, os, sys\n"
                     "s = importlib.util.spec_from_file_location('common', %r)\nc = importlib.util.module_from_spec(s)\ns.loader.exec_module(c)\n"
                     "ok = 'finish' in sys.argv and c.consume_finish_pick()\n"
                     "print(json.dumps(dict(%r, reason=os.environ['LATE_WHY']) if ok else {'account': None}))\n"
                     "sys.exit(0 if ok else int(os.environ['LATE_RC']))\n"
                     % (str(Path(gate._jev_module().common.__file__)), to(TOKEN_HOME)))
os.chmod(late_stub, 0o755)
os.environ.update(GATE_ACCOUNT=str(late_stub), LATE_RC="3", LATE_WHY="week 72% < 90% (finish ceiling)")
gate._PICKS.clear()
check([gate._picked_dir("alpha"), gate._finish_dir("alpha"), gate._picked_dir("alpha"), "CLAUDE_CONFIG_DIR" in gate.claude_env({}, repo="alpha")],
      [None, str(TOKEN_HOME), None, False], "  no login with room: _finish_dir asks as a landing; a plain pick and claude_env never do")
gate._PICKS.clear()
os.environ["LATE_RC"] = "1"
check(gate._finish_dir("alpha"), None, "  a pick that broke is no word on room: the landing's bars are not read")
gate._PICKS.clear()
os.environ.update(LATE_RC="3", LATE_WHY="week 95% < 97.5% (drain line 97.5%: 1.0 h to its reset, over the static 90% finish ceiling)")
check(gate._finish_dir("alpha"), None, "  a login let past a landing's ceiling in its last hours is not taken")
os.environ.pop("LATE_RC"), os.environ.pop("LATE_WHY")
os.environ["GATE_ACCOUNT"] = ""
gate._PICKS.clear()
check("CLAUDE_CONFIG_DIR" in gate.claude_env({}, repo="alpha"), False, "  GATE_ACCOUNT empty: no pick")
os.environ.pop("GATE_ACCOUNT")
os.environ.pop("CLAUDE_REPOS_JSON")
gate._PICKS.clear()

# --- the binary: CLAUDE_BIN, then PATH, then the installer's ~/.local/bin/claude ---------------------------------
saved_path = os.environ.get("PATH", "")
os.environ["PATH"] = str(T / "empty-path")
check(gate.claude_bin(), None, "claude_bin: no CLAUDE_BIN, none on PATH, none in ~/.local/bin: None")
local_bin = HOME / ".local" / "bin"
local_bin.mkdir(parents=True, exist_ok=True)
shutil.copy(str(STAND_IN), str(local_bin / "claude"))
os.chmod(local_bin / "claude", 0o755)
check(gate.claude_bin(), str(local_bin / "claude"), "  absent from PATH, present at ~/.local/bin/claude: found")
os.environ["CLAUDE_BIN"] = str(STAND_IN)
check(gate.claude_bin(), str(STAND_IN), "  CLAUDE_BIN first")
os.environ["CLAUDE_BIN"] = ""
check(gate.claude_bin(), "", "  an empty CLAUDE_BIN stays empty (runs nothing, as lighthouse's ops judges it), never the fallback")
os.environ.pop("CLAUDE_BIN")
os.environ["PATH"] = str(T / "bin")
check(gate.claude_bin(), str(STAND_IN), "  PATH before ~/.local/bin")
os.environ["PATH"] = saved_path
(local_bin / "claude").unlink()

# --- the fence's Claude arm (the council's) ---------------------------------------------------------------------


def no_keychain(*a, **k):
    raise fence.FenceError("no keychain in this suite")


fence._keychain_read = no_keychain


def arm_token(cfg=None):
    env, ro, cred = fence.arm_home("claude", str(T / ("box-%d" % len(os.listdir(T)))), cfg=cfg and str(cfg))
    var, fd = cred.open_pipe()
    return var, os.read(fd, 200).decode()


check(arm_token(TOKEN_HOME), ("CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR", TOK),
      "the council's Claude arm, --claude-config a token home: the token on the arm's pipe")
os.environ["CLAUDE_CONFIG_DIR"] = str(TOKEN_HOME)
check(arm_token(), ("CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR", TOK),
      "  no --claude-config, run under a token home (CLAUDE_CONFIG_DIR alone): the same")
os.environ.pop("CLAUDE_CONFIG_DIR")
oauth_access, refresh = "standin-oauth-" + "access-0001", "standin-" + "refresh-001"
(OAUTH_HOME / ".credentials.json").write_text(json.dumps({"claudeAiOauth": dict(zip(
    ("accessToken", "refreshToken", "expiresAt"), (oauth_access, refresh, None)))}))
check(arm_token(OAUTH_HOME), ("CLAUDE_CODE_OAUTH_TOKEN_FILE_DESCRIPTOR", oauth_access),
      "  an OAuth home with a stray .oauth-token: its own sign-in, never the stray")

# --- every claude -p built on a gate row takes claude_env -------------------------------------------------------
# A function that builds a `claude -p` list with a gate row's flags (claude_flags, or a `flags` sparks resolves through
# model_flags) must pass claude_env() in the same function. The council's arm is fenced: its login comes from
# fence.arm_home (the cases above), never from its environment. navigate's fast_command builds the list alone, as
# its oneshot_command does (two lists, which this scan does not see): the environment of every claude navigate starts is
# login_run_env's, which calls claude_env (sextant's tests/navigate.sh holds it for the fast loop and the brief).
FENCED = {("modules/wharf/bin/council", "run_claude"), ("modules/sextant/bin/navigate", "fast_command")}


def python_files():
    for base in sorted((ROOT / "modules").iterdir()):
        for sub in ("bin", "gate", "libexec", "lib", "hooks"):
            d = base / sub
            if not d.is_dir():
                continue
            for p in sorted(d.rglob("*")):
                if "__pycache__" in p.parts or not p.is_file() or p.suffix not in ("", ".py"):
                    continue
                try:
                    first = p.open(encoding="utf-8").readline()
                except (OSError, UnicodeDecodeError):
                    continue
                if p.suffix == ".py" or "python" in first:
                    yield p


def names(node):
    for n in ast.walk(node):
        if isinstance(n, ast.Call):
            f = n.func
            yield f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)


def builds_claude_p(fn):
    for n in ast.walk(fn):
        # `claude -p …` or a bare `["-p", …]` args list: "-p" first or right after the binary (screen's `-p 0` is not)
        if isinstance(n, ast.List) and any(isinstance(x, ast.Constant) and x.value == "-p" for x in n.elts[:2]):
            starred = [x.value for x in n.elts if isinstance(x, ast.Starred)]
            if any(isinstance(s, ast.Name) and s.id == "flags" for s in starred) or \
               any("claude_flags" in set(names(s)) for s in starred):
                return True
    return False


found, missing = [], []
for p in python_files():
    rel = str(p.relative_to(ROOT))
    try:
        tree = ast.parse(p.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError) as e:
        missing.append("%s: does not parse (%s)" % (rel, e))
        continue
    for fn in ast.walk(tree):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and builds_claude_p(fn):
            found.append("%s:%s" % (rel, fn.name))
            if (rel, fn.name) not in FENCED and "claude_env" not in set(names(fn)):
                missing.append("%s:%d %s" % (rel, fn.lineno, fn.name))
print("     claude -p sites on a gate row: %s" % ", ".join(found))

# --- an older core (installed plugins are unpinned) -------------------------------------------------------------
# a module's call of the gate's claude_env keeps the environment as before where the core has none: every
# `<gate>.claude_env()` outside the core sits in a function that asks hasattr(<gate>, "claude_env") first
unguarded = []
for p in python_files():
    rel = str(p.relative_to(ROOT))
    if rel.startswith("modules/regatta/"):
        continue
    try:
        tree = ast.parse(p.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError):
        continue
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and n.func.attr == "claude_env"]
        asks = any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "hasattr"
                   and len(n.args) == 2 and isinstance(n.args[1], ast.Constant) and n.args[1].value == "claude_env"
                   for n in ast.walk(fn))
        if calls and not asks:
            unguarded.append("%s:%d %s" % (rel, fn.lineno, fn.name))
check(unguarded, [], "every module's call of the gate's claude_env falls back on a core without it")
account = common.load_source("account_under_test", str(ROOT / "modules" / "lighthouse" / "bin" / "account"))
for h in (TOKEN_HOME, LOOSE_HOME, bad, HOME / ".acct-link", HOME / ".acct-gone"):
    check(account._older_core_token_state(h), common.oauth_token_state(h),
          "account's reader for an older core matches the core's: %s" % h.name)
account.core = lambda: object()   # a core from before oauth_token_state
account._oauth_token_state.cache_clear()
check(account.read_oauth_token_state(TOKEN_HOME)[0] == TOK, True, "  account on such a core still reads the token")
account._oauth_token_state.cache_clear()
seen = []
real_lstat = account.Path.lstat
def spy_lstat(self, *a, **k):
    seen.append(str(self))
    return real_lstat(self, *a, **k)
account.Path.lstat = spy_lstat
got = account.read_oauth_token_state(HOME / ".acct-link")
account.Path.lstat = real_lstat
check((got[0], [x for x in seen if x.startswith(str(HOME / ".acct-link") + "/")]), (None, []),
      "account refuses a linked home before any stat through its link")
check(missing, [], "every claude -p a module builds on a gate row's flags passes claude_env()")
check(len(found) >= 7, True, "  the walk finds the sites it guards (the gate, plumb, review-gate, evolve, sparks twice, council)")

srv.shutdown()
print("%d failed" % len(FAILS) if FAILS else "all passed")
sys.exit(1 if FAILS else 0)
