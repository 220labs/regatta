"""common.api's machine voice (2026-12-14), against a local stand-in for GitHub.

A POST that speaks on GitHub (a new issue, an issue or pull-request comment, a review, a review comment) goes out
as the registry's `machine_account` where this host holds its login: from git's credential file, else from
`gh auth token --user`, in a repo the machine may push to. This proves such a POST sent with no token or with
token()'s own carries the machine's,
that a token the caller chose, every other request (a pull request opened, an issue edited, a GET) and a
GH_TOKEN in the environment keep theirs, that a POST the machine is refused (401, 403, 404, 429) goes out once more
as before (and only once where the machine is token()'s own) while a 422 or 5xx goes out once, that a repo the machine may not push to keeps token(),
that a credential line of another host is never the machine's, and that no `machine_account`, or none of its
login here, changes nothing. Prints `ok`, else each failure.

    python3 -I machine_voice.py <the core's hooks dir>
"""
import http.server
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import urllib.request

T = os.path.realpath(tempfile.mkdtemp(prefix="machine-voice-"))
os.environ.update({"HOME": os.path.join(T, "h"), "REGATTA_CONFIG": os.path.join(T, "cfg")})
os.makedirs(os.path.join(T, "h"))
os.makedirs(os.path.join(T, "cfg", "regatta"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])), "tests"))
import own_config  # noqa: E402

own_config.own(T, "check.sh")
for k in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy", "GH_TOKEN",
          "GITHUB_TOKEN"):
    os.environ.pop(k, None)
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1"
os.environ["REGATTA_GH_ETAG"] = "0"
REG = os.path.join(T, "repos.json")
os.environ["CLAUDE_REPOS_JSON"] = REG
CREDS = os.path.join(T, "h", ".git-credentials")
BIN = os.path.join(T, "bin")
os.makedirs(BIN)
with open(os.path.join(BIN, "gh"), "w") as fh:   # the gh road: a login named acct-g holds the token gtok
    fh.write('#!/bin/sh\ncase "$*" in *"--user acct-g"*) printf "gtok\\n"; exit 0;; esac\nexit 1\n')
os.chmod(os.path.join(BIN, "gh"), 0o755)
os.environ["PATH"] = BIN + os.pathsep + os.environ.get("PATH", "")

sys.path.insert(0, sys.argv[1])
import common  # noqa: E402

urllib.request._opener = None   # a proxy read by an earlier opener must not carry over (traps-portable)

STATE = {"seen": [], "refuse": set(), "refuse_code": 403, "readonly": set(), "perm_reads": []}
REPO = re.compile(r"/repos/[^/]+/[^/]+$")


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _answer(self):
        tok = (self.headers.get("Authorization") or "").replace("Bearer ", "")
        if self.command == "GET" and REPO.match(self.path):   # the machine's push read
            STATE["perm_reads"].append(tok)
            code, got = 200, {"permissions": {"pull": True, "push": tok not in STATE["readonly"]}}
        else:
            STATE["seen"].append((self.command, self.path, tok))
            code = STATE["refuse_code"] if tok in STATE["refuse"] and self.command == "POST" else 201 if self.command == "POST" else 200
            got = {"by": tok}
        raw = json.dumps(got).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self._answer()

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self._answer()

    def do_PATCH(self):
        self.do_POST()


srv = http.server.HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
common.API = "http://127.0.0.1:%d" % srv.server_address[1]

fails = []


def check(got, want, what):
    if got != want:
        fails.append("%s: expected %r got %r" % (what, want, got))


def setup(machine="acct-m", creds=(("acct-o", "otok"), ("acct-m", "mtok")), refuse=(), readonly=(), refuse_code=403):
    with open(REG, "w", encoding="utf-8") as fh:
        json.dump(dict({"repos": {}, "scopes": {}}, **({"machine_account": machine} if machine else {})), fh)
    with open(CREDS, "w", encoding="utf-8") as fh:
        fh.write("".join("https://%s:%s@%s\n" % (u, t, h) for u, t, h in
                         ((c + ("github.com",))[:3] for c in creds)))
    common._VOICE.clear()
    STATE["seen"][:], STATE["perm_reads"][:] = [], []
    STATE["refuse"], STATE["readonly"] = set(refuse), set(readonly)
    STATE["refuse_code"] = refuse_code


def who(method, path, body=None, tok=None):
    """The token each request carried, in order, for one api() call."""
    STATE["seen"][:] = []
    common.api(method, path, body, tok=tok)
    return [s[2] for s in STATE["seen"]]


def main():
    setup()
    check(common.token(), "otok", "the fixture: token() answers the owner's login")
    for path in ("/repos/o/r/issues/7/comments", "/repos/o/r/issues", "/repos/o/r/pulls/7/reviews",
                 "/repos/o/r/pulls/7/comments"):
        check(who("POST", path, {"body": "x"}), ["mtok"], "a POST to %s speaks as the machine" % path)
    check(who("POST", "/repos/o/r/issues/7/comments", {"body": "x"}, tok="otok"), ["mtok"],
          "token()'s own token handed in still speaks as the machine")
    check(who("POST", "/repos/o/r/issues/7/comments", {"body": "x"}, tok="ctok"), ["ctok"],
          "a token the caller chose is kept")
    check(who("POST", "/repos/o/r/pulls", {"title": "x"}), ["otok"], "opening a pull request keeps token()")
    check(who("POST", "/repos/o/r/pulls/7/merge", {}), ["otok"], "a merge keeps token()")
    check(who("PATCH", "/repos/o/r/issues/7", {"state": "closed"}), ["otok"], "an edit keeps token()")
    check(who("GET", "/repos/o/r/issues/7/comments"), ["otok"], "a read keeps token()")
    check(who("POST", "/repos/o/r/issues/7/comments?x=1", {"body": "x"}), ["mtok"], "a query string is no escape")

    setup(refuse={"mtok"})
    check(who("POST", "/repos/o/r/issues/7/comments", {"body": "x"}), ["mtok", "otok"],
          "a POST the machine is refused goes out once more as before")
    check(common.api("POST", "/repos/o/r/issues/7/comments", {"body": "x"}), (201, {"by": "otok"}),
          "…and its answer is the second one")

    for code in (401, 404, 429):
        setup(refuse={"mtok"}, refuse_code=code)
        check(who("POST", "/repos/o/r/issues/7/comments", {"body": "x"}), ["mtok", "otok"],
              "a POST the machine is refused with %d goes out once more as before" % code)
    for code in (422, 502):   # an answer that may have posted, or says the post is wrong: never sent twice
        setup(refuse={"mtok"}, refuse_code=code)
        check(who("POST", "/repos/o/r/issues/7/comments", {"body": "x"}), ["mtok"],
              "a POST the machine is answered %d goes out once" % code)

    setup(machine="acct-m", creds=(("acct-m", "mtok"),), refuse={"mtok"})
    check(who("POST", "/repos/o/r/issues/7/comments", {"body": "x"}), ["mtok"],
          "where the machine is token()'s own, a refused POST goes out once")

    setup(readonly={"mtok"})
    check(who("POST", "/repos/o/r/issues", {"title": "x", "labels": ["bug"]}), ["otok"],
          "a repo the machine may not push to keeps token() (its labels would be dropped)")
    who("POST", "/repos/o/r/issues/8/comments", {"body": "x"})
    check(STATE["perm_reads"], ["mtok"], "the machine's push is read once per repo, with its own token")

    setup(creds=(("acct-o", "otok"), ("acct-m", "etok", "github.example.com")))
    check(who("POST", "/repos/o/r/issues/7/comments", {"body": "x"}), ["otok"],
          "a credential line of another host is never the machine's")

    setup()
    os.environ["GH_TOKEN"] = "envtok"
    check(who("POST", "/repos/o/r/issues/7/comments", {"body": "x"}), ["envtok"], "GH_TOKEN is the caller's choice")
    del os.environ["GH_TOKEN"]

    setup(machine=None)
    check(who("POST", "/repos/o/r/issues/7/comments", {"body": "x"}), ["otok"], "no machine_account: as before")

    setup(machine="acct-g", creds=(("acct-o", "otok"),))
    check(who("POST", "/repos/o/r/issues/7/comments", {"body": "x"}), ["gtok"],
          "a machine login gh holds beside the owner's speaks")

    setup(machine="acct-x", creds=(("acct-o", "otok"),))
    check(who("POST", "/repos/o/r/issues/7/comments", {"body": "x"}), ["otok"],
          "no login of the machine on this host: as before")

    setup(machine="acct-M")   # the owner's line first, so a match that heeds case would answer otok
    check(who("POST", "/repos/o/r/issues/7/comments", {"body": "x"}), ["mtok"],
          "the credential's login matches without regard to case")

    srv.shutdown()
    shutil.rmtree(T, ignore_errors=True)
    print("\n".join(fails) if fails else "ok")


main()
