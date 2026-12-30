"""common.api's conditional GETs (gh-etag, 2026-12-10), against a local stand-in for GitHub.

GitHub answers a GET whose resource is unchanged with 304 when the request names the last answer's ETag, and a
304 costs nothing of the REST limit. This proves api() keeps a 200's body and ETag for an open registry repo, sends
If-None-Match the next time, turns a 304 into (200, the kept body), takes a changed answer, drops a kept file when an
answer comes with no ETag, never makes a POST conditional, keys by token, asks once plainly when its kept body does
not parse or is no string (once, even where the file cannot be dropped), keeps the cache folder its user's alone and
leaves no temp file, narrows a wider folder, never sends a kept ETag a header cannot carry, never caches a repo no
open scope names (a confidential one, a slug an open and a confidential key share, any under a torn registry) or a
path off `/repos/`, reads the registry again when it changes and drops what a sealed repo kept, keeps a stand-in's
GETs plain unless REGATTA_GH_ETAG=1, and that REGATTA_GH_ETAG=0 and the config key `regatta/gh-etag` reading `off`
turn it off. Prints `ok`, else each failure.

    python3 -I gh_etag.py <the core's hooks dir>
"""
import http.server
import json
import os
import shutil
import stat
import sys
import tempfile
import threading
import time
import types
import urllib.request

T = os.path.realpath(tempfile.mkdtemp(prefix="gh-etag-"))
os.environ.update({"HOME": os.path.join(T, "h"), "REGATTA_CONFIG": os.path.join(T, "cfg")})
os.makedirs(os.path.join(T, "h"))
os.makedirs(os.path.join(T, "cfg", "regatta"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(sys.argv[1])), "tests"))
import own_config  # noqa: E402

own_config.own(T, "check.sh")
os.environ.pop("XDG_CACHE_HOME", None)
os.environ["REGATTA_GH_ETAG"] = "1"   # the stand-in is no GitHub: caching it is asked for
for k in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
    os.environ.pop(k, None)
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1"
REG = os.path.join(T, "repos.json")
os.environ["CLAUDE_REPOS_JSON"] = REG


def registry(sealed=("sealed", "shared2"), text=None):
    with open(REG, "w", encoding="utf-8") as fh:
        fh.write(text if text is not None else json.dumps({
            "repos": {"r": {"github": "o/r"}, "sealed": {"github": "sealed/x"},
                      "shared": {"github": "o/shared"}, "shared2": {"github": "o/shared"}},
            "scopes": {"sec": {"confidential": True, "repos": list(sealed)}}}))
    os.utime(REG, ns=(time.time_ns() + 10**9 * len(sealed), time.time_ns() + 10**9 * len(sealed)))


registry()
sys.path.insert(0, sys.argv[1])
import common  # noqa: E402

urllib.request._opener = None   # a proxy read by an earlier opener must not carry over (traps-portable)

STATE = {"body": {"n": 1}, "etag": '"v1"', "seen": [], "noetag": False}
A, B = "/repos/o/r/pulls/1", "/repos/o/r/pulls/2"


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _answer(self):
        STATE["seen"].append((self.command, self.path, self.headers.get("If-None-Match")))
        if self.path.startswith("/repos/o/r/moved"):
            self.send_response(301)
            self.send_header("Location", common.API + B)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.command == "GET" and not STATE["noetag"] and self.headers.get("If-None-Match") == STATE["etag"]:
            self.send_response(304)
            self.send_header("ETag", STATE["etag"])
            self.end_headers()
            return
        raw = json.dumps(STATE["body"]).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        if not STATE["noetag"]:
            self.send_header("ETag", STATE["etag"])
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self._answer()

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self._answer()


srv = http.server.HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
common.API = "http://127.0.0.1:%d" % srv.server_address[1]

fails = []


def check(got, want, what):
    if got != want:
        fails.append("%s: expected %r got %r" % (what, want, got))


def last():
    return STATE["seen"][-1]


def folder():
    return common._etag_dir()


def files(suffix=".json"):
    d = folder()
    return sorted(f for f in os.listdir(d) if f.endswith(suffix)) if d and os.path.isdir(d) else []


def _kept_body(path):
    with open(common._etag_file(path, "t1"), encoding="utf-8") as fh:
        return json.load(fh)["body"]


def spoil(path, body):
    f = common._etag_file(path, "t1")
    with open(f, encoding="utf-8") as fh:
        d = json.load(fh)
    d["body"] = body
    with open(f, "w", encoding="utf-8") as fh:
        json.dump(d, fh)


def main():
    check(common.api("GET", A, tok="t1"), (200, {"n": 1}), "a first GET reads the body")
    check(last()[2], None, "a first GET is plain")
    check(len(files()), 1, "a 200 with an ETag keeps one file")
    check(stat.S_IMODE(os.stat(folder()).st_mode) & 0o077, 0, "the cache folder is its user's alone")

    check(common.api("GET", A, tok="t1"), (200, {"n": 1}), "a 304 reads as 200 with the kept body")
    check(last()[2], '"v1"', "the second GET names the kept ETag")

    STATE["body"], STATE["etag"] = {"n": 2}, '"v2"'
    check(common.api("GET", A, tok="t1"), (200, {"n": 2}), "a changed resource reads its new body")
    check(common.api("GET", A, tok="t1"), (200, {"n": 2}), "and keeps it for the next 304")
    check(last()[2], '"v2"', "the next GET names the new ETag")

    check(common.api("GET", A, tok="t2"), (200, {"n": 2}), "another token reads for itself")
    check(last()[2], None, "another token's first GET is plain: the cache is keyed by token")

    common.api("POST", A, {"x": 1}, tok="t1")
    check(last()[2], None, "a POST is never conditional")

    n = len(files())
    common.api("GET", "/repos/sealed/x/pulls/1", tok="t1")
    common.api("GET", "/repos/sealed/x/pulls/1", tok="t1")
    check((last()[2], len(files())), (None, n), "a repo no open scope names (a confidential one): never cached")
    common.api("GET", "/user", tok="t1")
    common.api("GET", "/user", tok="t1")
    check((last()[2], len(files())), (None, n), "a path off /repos/: never cached")

    for _ in range(2):
        check(common.api("GET", "/repos/o/r/moved/1", tok="t1"), (200, {"n": 2}), "a redirected GET reads the answer")
    check((last()[2], len(files())), (None, n), "  and it is never kept under the path that was asked")

    spoil(A, "{not json")
    k = len(STATE["seen"])
    check(common.api("GET", A, tok="t1"), (200, {"n": 2}), "a kept body that does not parse: asked again plainly")
    check([s[2] for s in STATE["seen"][k:]], ['"v2"', None], "  once with the ETag, once plain")
    check(_kept_body(A), '{"n": 2}', "  and the plain answer is kept in its place")

    common.api("GET", A, tok="t1")
    spoil(A, 5)
    k = len(STATE["seen"])
    check(common.api("GET", A, tok="t1"), (200, {"n": 2}), "a kept body that is no string reads as no file")
    check([s[2] for s in STATE["seen"][k:]], [None], "  one plain GET")

    common.api("GET", A, tok="t1")
    spoil(A, "{not json")
    os.chmod(folder(), 0o500)   # the file cannot be dropped: still one retry, never a loop
    k = len(STATE["seen"])
    got = common.api("GET", A, tok="t1")
    os.chmod(folder(), 0o700)
    check((got, len(STATE["seen"]) - k), ((200, {"n": 2}), 2), "a spoilt file in a folder it cannot write: two asks, no more")

    common.api("GET", A, tok="t1")   # the spoilt file left above: dropped, and the plain retry keeps the fresh 200
    f = common._etag_file(A, "t1")
    with open(f, encoding="utf-8") as fh:
        d = json.load(fh)
    d["etag"] = '"v2"\r\nX-Injected: 1'
    with open(f, "w", encoding="utf-8") as fh:
        json.dump(d, fh)
    k = len(STATE["seen"])
    check(common.api("GET", A, tok="t1"), (200, {"n": 2}), "a kept ETag no header can carry reads as no file")
    check([s[2] for s in STATE["seen"][k:]], [None], "  one plain GET")

    os.chmod(folder(), 0o755)
    common.api("GET", B, tok="t1")
    check(stat.S_IMODE(os.stat(folder()).st_mode), 0o700, "a cache folder made wider is narrowed at the next write")
    os.makedirs(common._etag_file("/repos/o/r/pulls/3", "t1"))
    common.api("GET", "/repos/o/r/pulls/3", tok="t1")
    check(files(".tmp"), [], "a write that fails (its target a folder) leaves no temp file")

    check([common._etag_open(x) for x in ("/repos/o/r/x", "/repos/sealed/x/y", "/repos/o/shared/z", "/repos/O/R")],
          [True, False, False, True], "open: the open repo (any case); not a sealed one, nor a slug a sealed key shares")
    common.api("GET", A, tok="t1")
    fa = common._etag_file(A, "t1")
    check(os.path.isfile(fa), True, "  (the open repo's file is kept)")
    registry(sealed=("sealed", "shared2", "r"))
    check(common._etag_file(A, "t1"), None, "the registry changed and seals the repo: no cache file is named")
    check(os.path.exists(fa), False, "  and what it kept while open is dropped")
    registry(text="{torn")
    check(common._etag_open("/repos/o/r/x"), False, "a torn registry: nothing is open")
    registry()
    check(common._etag_open("/repos/o/r/x"), True, "the registry mended: open again")

    common.api("GET", A, tok="t1")
    check(os.path.isfile(common._etag_file(A, "t1")), True, "  (a kept file for the no-ETag answer to drop)")
    STATE["noetag"] = True
    common.api("GET", A, tok="t1")
    check(os.path.exists(common._etag_file(A, "t1")), False, "a 200 with no ETag drops the kept file")
    common.api("GET", A, tok="t1")
    check(last()[2], None, "  and the next GET is plain")
    n = len(files())
    common.api("GET", "/repos/o/r/pulls/4", tok="t1")   # a path never kept
    check(len(files()), n, "an answer with no ETag keeps no file")
    STATE["noetag"] = False
    check(files(".tmp"), [], "no temp file is left behind")

    with open(os.path.join(T, "cfg", "regatta", "gh-etag"), "w") as fh:
        fh.write("off\n")
    check(common._etag_file(A, "t1"), None, "the config key regatta/gh-etag reading off: no cache file is named")
    os.remove(os.path.join(T, "cfg", "regatta", "gh-etag"))

    real_uname, home = os.uname, os.environ["HOME"]
    try:
        os.uname = lambda: types.SimpleNamespace(sysname="Linux")
        os.environ["XDG_CACHE_HOME"] = "rel/x"
        check(common._etag_dir(), os.path.join(home, ".cache", "regatta", "gh-etag"),
              "off a Mac, a relative XDG_CACHE_HOME is ignored")
        os.environ["XDG_CACHE_HOME"] = os.path.join(T, "xdg")
        check(common._etag_dir(), os.path.join(T, "xdg", "regatta", "gh-etag"), "  an absolute one is used")
    finally:
        os.uname = real_uname
        os.environ.pop("XDG_CACHE_HOME", None)

    os.environ["REGATTA_GH_ETAG"] = "0"
    common.api("GET", A, tok="t1")
    common.api("GET", A, tok="t1")
    check(last()[2], None, "REGATTA_GH_ETAG=0: every GET is plain")
    os.environ.pop("REGATTA_GH_ETAG")
    check(common._etag_file(A, "t1"), None, "unset, a stand-in at another API base is never cached")

try:
    main()
finally:
    srv.shutdown()
    for top, dirs, _ in os.walk(T):   # a case that failed with a folder made unwritable leaves none rmtree cannot empty
        for x in dirs:
            os.chmod(os.path.join(top, x), 0o700)
    shutil.rmtree(T, ignore_errors=True)
print("\n".join(fails) if fails else "ok")
