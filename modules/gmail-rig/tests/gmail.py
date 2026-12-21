#!/usr/bin/env python3
"""gmail-rig suite against a local loopback stand-in Google OAuth2 + Gmail API."""
from __future__ import annotations

import base64
import errno
import hashlib
import http.client
import importlib.machinery
import importlib.util
import io
import json
import os
import pty
import select
import shutil
import socket
import stat
import subprocess
import sys
import threading
import time
import unittest.mock
import urllib.error
import urllib.parse
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from reading import ReadMailbox

HERE = Path(__file__).resolve().parent
MOD = HERE.parent
REPO = MOD.parent.parent
BIN = MOD / "bin" / "gmail-rig"
LIB = MOD / "lib"
AT = "@"

_GMAIL_LIB_SPEC = importlib.util.spec_from_file_location("gmaillib", str(LIB / "gmaillib.py"))
assert _GMAIL_LIB_SPEC and _GMAIL_LIB_SPEC.loader
sys.path.insert(0, str(LIB))
gmaillib = importlib.util.module_from_spec(_GMAIL_LIB_SPEC)
_GMAIL_LIB_SPEC.loader.exec_module(gmaillib)


def em(local: str, domain: str) -> str:
    return f"{local}{AT}{domain}"


OPEN_ADDR = em("acct-open", "example.com")
OTHER_ADDR = em("other-box", "example.com")
SEC_ADDR = em("acct-sec", "example.com")
CID = "cid0"
CSEC = "sec0"


class StubGoogle:
    """Thread-backed stand-in Google OAuth2 + users.getProfile HTTP server on 127.0.0.1."""

    def __init__(self) -> None:
        self.reset()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                parsed = urllib.parse.urlsplit(self.path)
                if parsed.path == "/o/oauth2/v2/auth":
                    qs = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
                    outer.auth_requests.append({k: v[0] for k, v in qs.items()})
                    st = (qs.get("state") or [""])[0]
                    redir = (qs.get("redirect_uri") or [""])[0]
                    if outer.auth_error:
                        loc = f"{redir}?{urllib.parse.urlencode({'error': outer.auth_error, 'state': st})}"
                    else:
                        code = f"c{len(outer.codes) + 1}"
                        outer.codes[code] = {
                            "challenge": (qs.get("code_challenge") or [""])[0],
                            "method": (qs.get("code_challenge_method") or [""])[0],
                            "client_id": (qs.get("client_id") or [""])[0],
                            "redirect_uri": redir,
                            "email": outer.profile_email,
                            "scope": (qs.get("scope") or [""])[0],
                        }
                        loc = f"{redir}?{urllib.parse.urlencode({'code': code, 'state': st})}"
                    self.send_response(302)
                    self.send_header("Location", loc)
                    self.end_headers()
                    return
                if parsed.path == "/gmail/v1/users/me/profile":
                    auth = self.headers.get("Authorization") or ""
                    tok = auth.removeprefix("Bearer ") if auth.startswith("Bearer ") else ""
                    if tok not in outer.access_tokens:
                        self._json(401, {"error": {"code": 401, "message": "invalid token"}})
                        return
                    query = urllib.parse.parse_qs(parsed.query)
                    self._json(200, {"historyId": outer.mail.history_id} if query == {"fields": ["historyId"]}
                               else {"emailAddress": outer.access_tokens[tok]})
                    return
                if parsed.path.startswith("/gmail/v1/users/me/"):
                    auth = self.headers.get("Authorization") or ""
                    tok = auth.removeprefix("Bearer ") if auth.startswith("Bearer ") else ""
                    status, doc = outer.mail.request(parsed.path, urllib.parse.parse_qs(parsed.query),
                                                     outer.access_grants.get(tok) if tok in outer.access_tokens else None)
                    self._json(status, doc)
                    return
                self._json(404, {"error": "unknown"})

            def do_POST(self) -> None:  # noqa: N802
                ln = int(self.headers.get("Content-Length") or "0")
                raw = self.rfile.read(ln).decode("utf-8")
                form = {k: v[0] for k, v in urllib.parse.parse_qs(raw, keep_blank_values=True).items()}
                parsed = urllib.parse.urlsplit(self.path)
                if parsed.path == "/token":
                    self._handle_token(form)
                    return
                if parsed.path == "/revoke":
                    outer.revoked.append(form.get("token") or "")
                    self._json(400 if outer.revoke_400 else 200, {"error": "invalid_token"} if outer.revoke_400 else {})
                    return
                if parsed.path.startswith("/gmail/v1/users/me/"):
                    auth = self.headers.get("Authorization") or ""
                    tok = auth.removeprefix("Bearer ") if auth.startswith("Bearer ") else ""
                    status, doc = outer.mail.request(
                        parsed.path, urllib.parse.parse_qs(parsed.query),
                        outer.access_grants.get(tok) if tok in outer.access_tokens else None,
                        method="POST",
                        body=raw.encode("utf-8"),
                    )
                    self._json(status, doc)
                    return
                self._json(404, {"error": "unknown"})

            def _handle_token(self, form: dict[str, str]) -> None:
                gt = form.get("grant_type")
                if gt == "authorization_code":
                    info = outer.codes.pop(form.get("code") or "", None)
                    if not info or form.get("client_id") != info["client_id"] or form.get("redirect_uri") != info["redirect_uri"]:
                        self._json(400, {"error": "invalid_request"})
                        return
                    expected_sec = outer.clients.get(info["client_id"])
                    if expected_sec is not None and (form.get("client_secret") or "") != expected_sec:
                        self._json(401, {"error": "invalid_client"})
                        return
                    ver = form.get("code_verifier") or ""
                    comp = base64.urlsafe_b64encode(hashlib.sha256(ver.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
                    if outer.force_bad_verifier or comp != info["challenge"]:
                        self._json(400, {"error": "invalid_grant"})
                        return
                    at = f"at.stub.{len(outer.access_tokens) + 1}"   # a dot: no base64url or query text holds it by chance
                    rt = f"rt.stub.{len(outer.refresh_tokens) + 1}"
                    outer.access_tokens[at] = info["email"]
                    outer.refresh_tokens[rt] = info["email"]
                    outer.access_grants[at] = set(info["scope"].split())
                    outer.refresh_grants[rt] = set(info["scope"].split())
                    self._json(200, {"access_token": at, "refresh_token": rt, "expires_in": 3600, "token_type": "Bearer"})
                    return
                if gt == "refresh_token":
                    rt = form.get("refresh_token") or ""
                    cid = form.get("client_id") or ""
                    expected_sec = outer.clients.get(cid)
                    if expected_sec is None or (form.get("client_secret") or "") != expected_sec:
                        self._json(401, {"error": "invalid_client"})
                        return
                    if outer.invalid_grant_refresh or rt not in outer.refresh_tokens:
                        self._json(400, {"error": "invalid_grant"})
                        return
                    outer.refresh_calls += 1
                    at = f"at.stub.{len(outer.access_tokens) + 1}"   # a dot: no base64url or query text holds it by chance
                    outer.access_tokens[at] = outer.refresh_tokens[rt]
                    outer.access_grants[at] = set(outer.refresh_grants.get(rt, ()))
                    body: dict[str, Any] = {"access_token": at, "expires_in": 3600, "token_type": "Bearer"}
                    if outer.rotate_refresh_to:
                        new_rt = outer.rotate_refresh_to
                        outer.refresh_tokens[new_rt] = outer.refresh_tokens[rt]
                        outer.refresh_grants[new_rt] = set(outer.access_grants[at])
                        body["refresh_token"] = new_rt
                    self._json(200, body)
                    return
                self._json(400, {"error": "unsupported_grant_type"})

            def _json(self, code: int, obj: dict[str, Any]) -> None:
                data = json.dumps(obj).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, fmt: str, *args: object) -> None:
                return

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.srv.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def reset(self) -> None:
        self.mail = ReadMailbox()
        self.clients: dict[str, str] = {CID: CSEC}
        self.auth_requests: list[dict[str, str]] = []
        self.codes: dict[str, dict[str, str]] = {}
        self.access_tokens: dict[str, str] = {}
        self.refresh_tokens: dict[str, str] = {}
        self.access_grants: dict[str, set[str]] = {}
        self.refresh_grants: dict[str, set[str]] = {}
        self.revoked: list[str] = []
        self.profile_email = OPEN_ADDR
        self.auth_error: str | None = None
        self.force_bad_verifier = False
        self.invalid_grant_refresh = False
        self.rotate_refresh_to: str | None = None
        self.revoke_400 = False
        self.refresh_calls = 0

    def close(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()


def _base_env(cfg: Path, st: Path, home: Path, reg: Path, host: str = "mac-a",
              stub: StubGoogle | None = None, extra: dict[str, str] | None = None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("REGATTA", "CLAUDE", "DISPATCH", "GMAIL_RIG", "AUTOFINISH_"))}
    env.update({
        "HOME": str(home),
        "REGATTA_HOME": str(REPO),
        "REGATTA_CONFIG": str(cfg),
        "REGATTA_STATE": str(st),
        "CLAUDE_REPOS_JSON": str(reg),
        "GMAIL_RIG_NO_BROWSER": "1",
        "GMAIL_RIG_LOGIN_WAIT": "5",
        "GMAIL_RIG_TIMEOUT": "5",
    })
    if stub is not None:
        env["GMAIL_RIG_OAUTH"] = stub.base
        env["GMAIL_RIG_API"] = stub.base
    if extra:
        env.update(extra)
    return env


def run_cli(args: list[str], env: dict[str, str], *, cwd: Path | None = None,
            stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(BIN), *args],
        cwd=str(cwd or REPO), env=env, input=stdin, text=True, capture_output=True, timeout=30,
    )


def run_pty(args: list[str], env: dict[str, str], lines: list[str], *, cwd: Path | None = None) -> tuple[int, str, str]:
    """Run gmail-rig attached to a pseudo-terminal so ECHO-off prompts receive lines."""
    master, slave = pty.openpty()
    err_r, err_w = os.pipe()
    proc = subprocess.Popen(
        [sys.executable, str(BIN), *args],
        cwd=str(cwd or REPO), env=env, stdin=slave, stdout=slave, stderr=err_w, close_fds=True,
    )
    os.close(slave)
    os.close(err_w)
    out_chunks: list[bytes] = []
    err_chunks: list[bytes] = []
    idx = 0
    buf = b""
    deadline = time.monotonic() + 10.0
    while proc.poll() is None and time.monotonic() < deadline:
        rlist, _, _ = select.select([master, err_r], [], [], 0.1)
        for fd in rlist:
            try:
                chunk = os.read(fd, 4096)
            except OSError:
                chunk = b""
            if not chunk:
                continue
            if fd == master:
                out_chunks.append(chunk)
            else:
                err_chunks.append(chunk)
                buf += chunk
                if idx < len(lines) and b"OAuth client" in buf and b":" in buf:
                    os.write(master, (lines[idx] + "\n").encode("utf-8"))
                    idx += 1
                    buf = b""
    if proc.poll() is None:
        proc.kill()
    for _ in range(2):
        for fd, sink in ((master, out_chunks), (err_r, err_chunks)):
            while select.select([fd], [], [], 0.05)[0]:
                try:
                    c = os.read(fd, 4096)
                    if not c:
                        break
                    sink.append(c)
                except OSError:
                    break
    os.close(master)
    os.close(err_r)
    rc = proc.wait(timeout=5)
    return rc, b"".join(out_chunks).decode("utf-8", "replace"), b"".join(err_chunks).decode("utf-8", "replace")


def simulate_browser(auth_url: str, mode: str) -> None:
    """Drive one browser sign-in callback (in-thread when Seatbelt blocks loopback TCP)."""
    u = urllib.parse.urlsplit(auth_url)
    qs = urllib.parse.parse_qs(u.query)
    redir = qs["redirect_uri"][0]
    state = qs["state"][0]
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPRedirectHandler())

    def get(target: str) -> tuple[int, str]:
        try:
            with opener.open(target, timeout=5) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")

    if mode == "timeout":
        return
    if mode == "normal":
        st_bad, _ = get(f"{redir}wrong-path?code=c0&state={state}")
        assert st_bad == 404, st_bad
        st_state, _ = get(f"{redir}?code=c0&state=wrong-state")
        assert st_state == 404, st_state

    class NoFollow(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
            return None

    op2 = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoFollow())
    try:
        op2.open(auth_url, timeout=5)
    except urllib.error.HTTPError as e:
        loc = e.headers.get("Location")
        assert loc, f"expected 302 Location, got {e.code}"
        st_ok, _ = get(loc)
        assert st_ok == 200, st_ok


def write_browser_script(path: Path) -> None:
    """Executable helper run via GMAIL_RIG_BROWSER when real loopback TCP is allowed."""
    script = """#!/usr/bin/env python3
import os, sys
sys.path.insert(0, %r)
from gmail import simulate_browser
simulate_browser(sys.argv[1], os.environ.get("GMAIL_TEST_BROWSER_MODE", "normal"))
""" % str(HERE)
    path.write_text(script, encoding="utf-8")
    os.chmod(path, 0o755)


class BridgeRunner:
    """Run gmail-rig either as a subprocess (real TCP) or in-process via socketpair() inside Seatbelt."""

    def __init__(self, stub: StubGoogle) -> None:
        self.stub = stub
        self.servers: dict[int, Any] = {stub.port: stub.srv}
        self.tcp_ok = self._probe_tcp(stub.port)
        self._orig_connect = http.client.HTTPConnection.connect
        if not self.tcp_ok:
            servers = self.servers
            orig = self._orig_connect

            def pair_connect(conn: http.client.HTTPConnection) -> None:
                srv = servers.get(int(conn.port)) if conn.host == "127.0.0.1" else None
                if srv is None:
                    orig(conn)
                    return
                c_sock, s_sock = socket.socketpair()
                if conn.timeout is not None and conn.timeout is not socket._GLOBAL_DEFAULT_TIMEOUT:
                    c_sock.settimeout(conn.timeout)
                conn.sock = c_sock
                threading.Thread(
                    target=srv.process_request, args=(s_sock, ("127.0.0.1", 0)), daemon=True
                ).start()

            http.client.HTTPConnection.connect = pair_connect  # type: ignore[method-assign]

    @staticmethod
    def _probe_tcp(port: int) -> bool:
        try:
            p = socket.create_connection(("127.0.0.1", port), timeout=1.0)
            p.close()
            return True
        except OSError as e:
            if e.errno in (errno.EPERM, errno.EACCES):
                return False
            raise

    def restore(self) -> None:
        http.client.HTTPConnection.connect = self._orig_connect  # type: ignore[method-assign]

    def run_cli_net(self, args: list[str], env: dict[str, str], cwd: Path) -> tuple[int, str, str]:
        if self.tcp_ok:
            r = run_cli(args, env, cwd=cwd)
            return r.returncode, r.stdout, r.stderr
        old_cwd = os.getcwd()
        buf_out, buf_err = io.StringIO(), io.StringIO()
        loader = importlib.machinery.SourceFileLoader("gmail_cli_bridge", str(BIN))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        assert spec is not None
        cli_mod = importlib.util.module_from_spec(spec)
        loader.exec_module(cli_mod)
        try:
            os.chdir(cwd)
            with unittest.mock.patch.dict(os.environ, env, clear=True), \
                 unittest.mock.patch.object(sys, "stdin", io.StringIO("")), \
                 redirect_stdout(buf_out), redirect_stderr(buf_err):
                _, common_mod, _ = gmaillib.load_comms()
                old_cfg = getattr(common_mod, "CONFIG", None) if common_mod is not None else None
                if common_mod is not None:
                    if hasattr(common_mod, "_host"):
                        common_mod._host = None
                    if "REGATTA_CONFIG" in env and hasattr(common_mod, "CONFIG"):
                        common_mod.CONFIG = Path(env["REGATTA_CONFIG"])
                try:
                    rc = cli_mod.main(list(args))
                except SystemExit as exc:
                    rc = int(exc.code or 0)
                finally:
                    if common_mod is not None and old_cfg is not None:
                        common_mod.CONFIG = old_cfg
                    if common_mod is not None and hasattr(common_mod, "_host"):
                        common_mod._host = None
        finally:
            os.chdir(old_cwd)
        return rc, buf_out.getvalue(), buf_err.getvalue()

    def run_net_cmd(
        self, verb: str, account: str, env: dict[str, str], cwd: Path,
        *, port: int = 0, wait_s: float | None = None, browser_mode: str = "normal", json_out: bool = False,
        chat: str = "",
    ) -> tuple[int, str, str]:
        if self.tcp_ok:
            e = dict(env)
            e["GMAIL_TEST_BROWSER_MODE"] = browser_mode
            args = ["--account", account, verb] if account else [verb]
            if verb == "login":
                if port:
                    args += ["--port", str(port)]
                if wait_s is not None:
                    args += ["--wait", str(wait_s)]
            if verb in ("check", "chats", "read"):
                if verb == "read" and chat:
                    args += ["--chat", chat]
                if json_out:
                    args += ["--json"]
                r = run_cli(args, e, cwd=cwd)
                return r.returncode, r.stdout, r.stderr
            return run_pty(args, e, [], cwd=cwd)

        servers = self.servers
        orig_srv_init = gmaillib._LoopbackServer.__init__

        def tracked_init(srv_self: Any, p: int, st: str) -> None:
            orig_srv_init(srv_self, p, st)
            servers[srv_self.server_address[1]] = srv_self

        class _FakeProc:
            def __init__(self, t: threading.Thread) -> None:
                self._t = t

            def poll(self) -> int | None:
                return None if self._t.is_alive() else 0

            def wait(self, timeout: float | None = None) -> int:
                self._t.join(timeout=timeout)
                return 0

            def kill(self) -> None:
                return None

        def fake_browser(url: str, _env: Any) -> _FakeProc:
            t = threading.Thread(target=simulate_browser, args=(url, browser_mode), daemon=True)
            t.start()
            return _FakeProc(t)

        old_cwd = os.getcwd()
        old_env = dict(os.environ)
        out_buf, err_buf = io.StringIO(), io.StringIO()
        os.chdir(str(cwd))
        os.environ.clear()
        os.environ.update(env)
        try:
            with unittest.mock.patch.object(gmaillib._LoopbackServer, "__init__", tracked_init), \
                 unittest.mock.patch.object(gmaillib, "_launch_browser", fake_browser), \
                 unittest.mock.patch.object(sys, "stdin", io.StringIO()), \
                 unittest.mock.patch("sys.stdin.isatty", return_value=True), \
                 redirect_stdout(out_buf), redirect_stderr(err_buf):
                commslib, common_mod, comms_err = gmaillib.load_comms()
                if common_mod is not None and hasattr(common_mod, "_host"):
                    common_mod._host = None
                if verb == "check":
                    rc = gmaillib.cmd_check(commslib, comms_err, account, json_out=json_out, env=env)
                elif commslib is None:
                    print(f"gmail-rig: {comms_err}", file=sys.stderr)
                    rc = 2
                else:
                    try:
                        if verb == "login":
                            rc = gmaillib.cmd_login(commslib, account, port=port, wait_s=wait_s, env=env)
                        elif verb == "logout":
                            rc = gmaillib.cmd_logout(commslib, account, env=env)
                        elif verb == "chats":
                            rc = gmaillib.cmd_chats(commslib, account, json_out=json_out, env=env)
                        elif verb == "read":
                            rc = gmaillib.cmd_read(commslib, account, chat=chat, json_out=json_out, env=env)
                        else:
                            rc = 2
                    except gmaillib.Refused as ex:
                        print(f"gmail-rig: {ex}", file=sys.stderr)
                        rc = ex.code
        finally:
            os.chdir(old_cwd)
            os.environ.clear()
            os.environ.update(old_env)
        return rc, out_buf.getvalue(), err_buf.getvalue()


def make_fixture(root: Path) -> dict[str, Any]:
    cfg, st, home, proj = root / "cfg", root / "st", root / "usr", root / "projects"
    anc, open_repo = proj / "sec-repo", proj / "open-repo"
    for p in (cfg / "regatta", cfg / "comms", cfg / "wharf-runs", st, home, anc, open_repo):
        p.mkdir(parents=True, exist_ok=True)
    (cfg / "wharf-runs" / "host").write_text("mac-a\n", encoding="utf-8")
    (cfg / "regatta" / "projects").write_text(f"{proj}\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(anc)], check=True, timeout=10)
    subprocess.run(["git", "-C", str(anc), "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-q", "--allow-empty", "-m", "init"], check=True, timeout=10)
    reg = root / "repos.json"
    reg.write_text(json.dumps({
        "repos": {"sec-repo": {"berths": ["mac-a"]}, "open-repo": {}},
        "scopes": {"sc-sec": {"repos": ["sec-repo"], "confidential": True, "berths": ["mac-a"]}},
    }), encoding="utf-8")
    (cfg / "comms" / "book.json").write_text(json.dumps({
        "v": 1,
        "accounts": [{"id": "acct-open", "rig": "gmail", "address": OPEN_ADDR, "scopes": ["public"]}],
        "contacts": [],
    }), encoding="utf-8")
    sec_dir = anc / ".regatta"
    sec_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(sec_dir, 0o700)
    (anc / ".git" / "info").mkdir(parents=True, exist_ok=True)
    (anc / ".git" / "info" / "exclude").write_text("/.regatta/comms.json\n", encoding="utf-8")
    (sec_dir / "comms.json").write_text(json.dumps({
        "v": 1, "scope": "sc-sec",
        "accounts": [{"id": "acct-sec", "rig": "gmail", "address": SEC_ADDR, "scopes": ["sc-sec"]}],
        "contacts": [],
    }), encoding="utf-8")
    os.chmod(sec_dir / "comms.json", 0o600)
    return {"cfg": cfg, "st": st, "home": home, "proj": proj, "anc": anc, "open": open_repo, "reg": reg}


def assert_clean_text(out: str, err: str, extra: tuple[str, ...] = (), *, allow_cid: bool = False) -> None:
    toks = [CSEC, "rt.stub.1", "rt.stub.2", "at.stub.1", "at.stub.2", *extra] + ([] if allow_cid else [CID])
    for blob in (out, err):
        assert AT not in blob, f"unexpected address marker in output: {blob!r}"
        for tok in toks:
            assert tok not in blob, f"leaked secret {tok!r} in output: {blob!r}"


def _stub_oauth_req(stub: StubGoogle, path: str, form: dict[str, str] | None = None) -> tuple[int, dict[str, Any]]:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    if form is None:
        class _NoFollow(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
                return None

        op = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoFollow())
        try:
            op.open(f"{stub.base}{path}", timeout=5)
            return 200, {}
        except urllib.error.HTTPError as e:
            return e.code, {"Location": e.headers.get("Location") or ""}
    req = urllib.request.Request(f"{stub.base}{path}", data=urllib.parse.urlencode(form).encode("utf-8"), method="POST")
    try:
        with opener.open(req, timeout=5) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def _issue_stub_code(stub: StubGoogle, verifier: str, redir: str = "http://127.0.0.1:9999/") -> str:
    chal = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    qs = urllib.parse.urlencode({
        "client_id": CID, "redirect_uri": redir, "response_type": "code",
        "code_challenge": chal, "code_challenge_method": "S256", "state": "s1",
    })
    st, hdrs = _stub_oauth_req(stub, f"/o/oauth2/v2/auth?{qs}")
    assert st == 302, (st, hdrs)
    loc = urllib.parse.urlsplit(hdrs["Location"])
    return urllib.parse.parse_qs(loc.query)["code"][0]


def run_tests(root_str: str) -> None:
    root = Path(root_str)
    sys.path.insert(0, str(REPO / "modules" / "regatta" / "tests"))
    import own_config
    own_config.own(root, "modules/gmail-rig/tests/check.sh")
    stub = StubGoogle()
    bridge = BridgeRunner(stub)
    try:
        fix = make_fixture(root)
        browser = root / "browser.py"
        write_browser_script(browser)
        env = _base_env(fix["cfg"], fix["st"], fix["home"], fix["reg"], host="mac-a", stub=stub,
                        extra={"GMAIL_RIG_BROWSER": f"{sys.executable} {browser}"})

        # T1: non-TTY refused ("terminal" when attended, "unattended" without flag), PTY client set keeps ECHO off
        r_notty_sess = run_cli(["--account", "acct-open", "client", "set"],
                               dict(env, CLAUDE_CODE_SESSION_ATTENDED="1"), cwd=fix["open"], stdin="x\ny\n")
        assert r_notty_sess.returncode == 2 and "terminal" in r_notty_sess.stderr.lower(), r_notty_sess
        r_notty = run_cli(["--account", "acct-open", "client", "set"], env, cwd=fix["open"], stdin="x\ny\n")
        assert r_notty.returncode == 2 and "unattended" in r_notty.stderr.lower(), r_notty
        rc_u, _, err_u = run_pty(["--account", "acct-open", "client", "set"],
                                 dict(env, CLAUDE_CODE_SESSION_ATTENDED="0"), [CID, CSEC], cwd=fix["open"])
        assert rc_u == 2 and "unattended" in err_u.lower(), (rc_u, err_u)

        rc, out, err = run_pty(["--account", "acct-open", "client", "set"], env, [CID, CSEC], cwd=fix["open"])
        assert rc == 0, (rc, out, err)
        assert_clean_text(out, err)
        salt_p = fix["st"] / "comms" / "salt"
        assert stat.S_IMODE(os.lstat(salt_p).st_mode) == 0o600
        cl_x, _, _ = gmaillib.load_comms()
        assert cl_x is not None
        # comms is the salt's one writer and reader: its hex salt reads after gmail-rig's first `client set`,
        # and both modules name the same folder (comms-s5's landing review)
        assert cl_x.read_salt(env=env) is not None
        key = cl_x.account_key({"id": "acct-open"}, env=env)
        assert key == gmaillib.account_key(cl_x, {"id": "acct-open"}, env)
        cpath = fix["cfg"] / "gmail-rig" / key / "client.json"
        tpath = fix["st"] / "gmail-rig" / key / "token.json"
        assert stat.S_IMODE(os.lstat(cpath).st_mode) == 0o600 and stat.S_IMODE(os.lstat(cpath.parent).st_mode) == 0o700

        # A loose state folder is refused before consent: no grant is asked for, so none is left live
        # (comms-s5's landing review)
        loose_st = fix["st"] / "gmail-rig"
        loose_st.mkdir(mode=0o755, parents=True, exist_ok=True)
        os.chmod(loose_st, 0o755)
        auth_before = len(stub.auth_requests)
        rc_ls, out_ls, err_ls = bridge.run_net_cmd("login", "acct-open", env, fix["open"])
        assert rc_ls == 2 and "0700" in (out_ls + err_ls) and len(stub.auth_requests) == auth_before, (rc_ls, out_ls, err_ls)
        loose_st.rmdir()

        # T3: wrong PKCE verifier refused, writes nothing
        stub.force_bad_verifier = True
        rc_v, out_v, err_v = bridge.run_net_cmd("login", "acct-open", env, fix["open"])
        assert rc_v == 2 and not tpath.exists(), (rc_v, out_v, err_v)
        assert stub.auth_requests and "login_hint" not in stub.auth_requests[-1]
        assert_clean_text(out_v, err_v, allow_cid=True)
        stub.force_bad_verifier = False

        # T4: declined consent refused, writes nothing
        stub.auth_error = "access_denied"
        rc_d, out_d, err_d = bridge.run_net_cmd("login", "acct-open", env, fix["open"])
        assert rc_d == 2 and "declined" in err_d.lower() and not tpath.exists(), (rc_d, out_d, err_d)
        assert_clean_text(out_d, err_d, allow_cid=True)
        stub.auth_error = None

        # T5: listener timeout exits 2
        rc_t, _, err_t = bridge.run_net_cmd("login", "acct-open", env, fix["open"], wait_s=0.35, browser_mode="timeout")
        assert rc_t == 2 and "timed out" in err_t.lower() and not tpath.exists(), (rc_t, err_t)

        # T6: another mailbox rejected cleanly, revokes token, writes nothing, never prints addresses
        stub.profile_email = OTHER_ADDR
        rev_before = len(stub.revoked)
        rc_m, out_m, err_m = bridge.run_net_cmd("login", "acct-open", env, fix["open"])
        assert rc_m == 2 and "another mailbox" in err_m.lower() and not tpath.exists(), (rc_m, out_m, err_m)
        assert len(stub.revoked) == rev_before + 1
        assert_clean_text(out_m, err_m, allow_cid=True)

        # T2: normal happy login (ASCII case-insensitive match via users.getProfile + proxy env ignored + 127.0.0.1 bind)
        with gmaillib._LoopbackServer(0, "s") as probe_srv:
            assert probe_srv.server_address[0] == "127.0.0.1"
        stub.profile_email = em("ACCT-OPEN", "EXAMPLE.COM")
        env_proxy = dict(env, HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9")
        rc_ok, out_ok, err_ok = bridge.run_net_cmd("login", "", env_proxy, fix["open"])
        assert rc_ok == 0 and tpath.is_file(), (rc_ok, out_ok, err_ok)
        assert stat.S_IMODE(os.lstat(tpath).st_mode) == 0o600
        assert_clean_text(out_ok, err_ok, allow_cid=True)
        rc_ck, out_ck, err_ck = bridge.run_net_cmd("check", "", env, fix["open"])
        assert rc_ck == 0, (rc_ck, out_ck, err_ck)
        assert_clean_text(out_ck, err_ck, extra=(key,))
        rc_ch, out_ch, err_ch = bridge.run_net_cmd("chats", "", env, fix["open"], json_out=True)
        assert rc_ch == 0 and json.loads(out_ch)["data"][0]["sender"] == "self", (rc_ch, out_ch, err_ch)
        assert_clean_text(out_ch, err_ch, extra=(key,))
        rc_rd, out_rd, err_rd = bridge.run_net_cmd("read", "", env, fix["open"], chat="self", json_out=True)
        assert rc_rd == 0 and json.loads(out_rd)["data"][0]["sender"] == "self", (rc_rd, out_rd, err_rd)
        assert_clean_text(out_rd, err_rd, extra=(key,))

        # StubGoogle OAuth checks: reused code, wrong client_id / redirect_uri / client_secret, real mismatched verifier
        stub.force_bad_verifier = False
        redir = "http://127.0.0.1:9999/"
        c_reuse = _issue_stub_code(stub, "ver-ok-1", redir)
        st_u1, b_u1 = _stub_oauth_req(stub, "/token", {
            "grant_type": "authorization_code", "code": c_reuse, "redirect_uri": redir,
            "client_id": CID, "client_secret": CSEC, "code_verifier": "ver-ok-1",
        })
        assert st_u1 == 200 and b_u1.get("access_token"), (st_u1, b_u1)
        st_u2, b_u2 = _stub_oauth_req(stub, "/token", {
            "grant_type": "authorization_code", "code": c_reuse, "redirect_uri": redir,
            "client_id": CID, "client_secret": CSEC, "code_verifier": "ver-ok-1",
        })
        assert st_u2 == 400 and b_u2.get("error") == "invalid_request", (st_u2, b_u2)
        c_cid = _issue_stub_code(stub, "ver-ok-2", redir)
        st_ci, b_ci = _stub_oauth_req(stub, "/token", {
            "grant_type": "authorization_code", "code": c_cid, "redirect_uri": redir,
            "client_id": "badcid", "client_secret": CSEC, "code_verifier": "ver-ok-2",
        })
        assert st_ci == 400 and b_ci.get("error") == "invalid_request", (st_ci, b_ci)
        c_rd = _issue_stub_code(stub, "ver-ok-3", redir)
        st_rd, b_rd = _stub_oauth_req(stub, "/token", {
            "grant_type": "authorization_code", "code": c_rd, "redirect_uri": "http://127.0.0.1:1111/",
            "client_id": CID, "client_secret": CSEC, "code_verifier": "ver-ok-3",
        })
        assert st_rd == 400 and b_rd.get("error") == "invalid_request", (st_rd, b_rd)
        c_cs = _issue_stub_code(stub, "ver-ok-4", redir)
        st_cs, b_cs = _stub_oauth_req(stub, "/token", {
            "grant_type": "authorization_code", "code": c_cs, "redirect_uri": redir,
            "client_id": CID, "client_secret": "badsec", "code_verifier": "ver-ok-4",
        })
        assert st_cs == 401 and b_cs.get("error") == "invalid_client", (st_cs, b_cs)
        c_cv = _issue_stub_code(stub, "ver-ok-5", redir)
        st_cv, b_cv = _stub_oauth_req(stub, "/token", {
            "grant_type": "authorization_code", "code": c_cv, "redirect_uri": redir,
            "client_id": CID, "client_secret": CSEC, "code_verifier": "wrongver",
        })
        assert st_cv == 400 and b_cv.get("error") == "invalid_grant", (st_cv, b_cv)

        # check with unexpired token queries users.getProfile, refreshes once on 401, rejects mismatch/revoked/copied host
        saved_at = dict(stub.access_tokens)
        tok_live = json.loads(tpath.read_text(encoding="utf-8"))
        stub.access_tokens[tok_live["access_token"]] = OTHER_ADDR
        rc_mm, out_mm, _ = bridge.run_net_cmd("check", "", env, fix["open"])
        assert rc_mm == 1 and "does not match" in out_mm.lower(), (rc_mm, out_mm)
        assert_clean_text(out_mm, "", extra=(key,))

        stub.access_tokens.clear()
        stub.invalid_grant_refresh = True
        rc_rv, out_rv, _ = bridge.run_net_cmd("check", "", env, fix["open"])
        assert rc_rv == 1 and "sign in again" in out_rv.lower(), (rc_rv, out_rv)
        stub.invalid_grant_refresh = False

        # Re-login to clear dead error state, then test 401 -> single force_refresh recovery and wrong tok["host"]
        stub.profile_email = OPEN_ADDR
        assert bridge.run_net_cmd("login", "acct-open", env, fix["open"])[0] == 0
        ref_before = stub.refresh_calls
        stub.access_tokens.clear()
        rc_401, out_401, err_401 = bridge.run_net_cmd("check", "", env, fix["open"])
        assert rc_401 == 0 and stub.refresh_calls == ref_before + 1, (rc_401, out_401, err_401, stub.refresh_calls)

        tok_h = json.loads(tpath.read_text(encoding="utf-8"))
        tok_h["host"] = "other-host"
        tpath.write_text(json.dumps(tok_h), encoding="utf-8")
        os.chmod(tpath, 0o600)
        rc_hst, out_hst, _ = bridge.run_net_cmd("check", "", env, fix["open"])
        assert rc_hst == 1 and "another host" in out_hst.lower(), (rc_hst, out_hst)
        assert bridge.run_net_cmd("login", "acct-open", env, fix["open"])[0] == 0
        _ = saved_at

        # T7: refresh when access token expires (preserves old refresh_token when omitted, updates when rotated)
        ref_t7 = stub.refresh_calls
        tok = json.loads(tpath.read_text(encoding="utf-8"))
        tok["expires_at"] = 1
        tpath.write_text(json.dumps(tok), encoding="utf-8")
        os.chmod(tpath, 0o600)
        rc_r1, out_r1, err_r1 = bridge.run_net_cmd("check", "", env, fix["open"])
        assert rc_r1 == 0 and stub.refresh_calls == ref_t7 + 1, (rc_r1, out_r1, err_r1, stub.refresh_calls)
        tok2 = json.loads(tpath.read_text(encoding="utf-8"))
        assert tok2["refresh_token"] == tok["refresh_token"] and tok2["access_token"] != tok["access_token"]

        stub.rotate_refresh_to = "rt_new"
        tok2["expires_at"] = 1
        tpath.write_text(json.dumps(tok2), encoding="utf-8")
        os.chmod(tpath, 0o600)
        assert bridge.run_net_cmd("check", "", env, fix["open"])[0] == 0
        tok3 = json.loads(tpath.read_text(encoding="utf-8"))
        assert tok3["refresh_token"] == "rt_new", tok3
        stub.rotate_refresh_to = None

        # invalid_grant: ensure_token exits 2 with "sign in again", check exits 1, dead file stays until re-login
        stub.invalid_grant_refresh = True
        tok3["expires_at"] = 1
        tpath.write_text(json.dumps(tok3), encoding="utf-8")
        os.chmod(tpath, 0o600)
        commslib, _, _ = gmaillib.load_comms()
        assert commslib is not None
        caller_open = commslib.caller_scope(cwd=fix["open"], env=env)
        acct_open = {"id": "acct-open", "rig": "gmail", "address": OPEN_ADDR, "scopes": ["public"], "_file": None}
        raised_ig: gmaillib.Refused | None = None
        try:
            gmaillib.ensure_token(commslib, caller_open, acct_open, env=env)
        except gmaillib.Refused as e:
            raised_ig = e
        assert raised_ig is not None and raised_ig.code == 2 and "sign in again" in str(raised_ig).lower(), raised_ig
        # Subsequent offline check reads recorded invalid_grant and exits 1 too
        ck_off = run_cli(["check"], env, cwd=fix["open"])
        assert ck_off.returncode == 1 and "sign in again" in ck_off.stdout.lower() and tpath.is_file()
        stub.invalid_grant_refresh = False

        # Re-login overwrites dead file cleanly, then T8 logout revokes & deletes token
        stub.profile_email = OPEN_ADDR
        assert bridge.run_net_cmd("login", "acct-open", env, fix["open"])[0] == 0
        rc_lo, out_lo, err_lo = bridge.run_net_cmd("logout", "acct-open", env, fix["open"])
        assert rc_lo == 0 and not tpath.exists() and len(stub.revoked) >= 2, (rc_lo, out_lo, err_lo)
        assert run_cli(["check"], env, cwd=fix["open"]).returncode == 1

        # T9: custody faults — looser mode, symlink, hardlink, torn JSON
        assert bridge.run_net_cmd("login", "acct-open", env, fix["open"])[0] == 0
        os.chmod(tpath, 0o644)
        assert run_cli(["check"], env, cwd=fix["open"]).returncode == 1
        os.chmod(tpath, 0o600)
        hl = root / "tok-hardlink"
        os.link(tpath, hl)
        assert run_cli(["check"], env, cwd=fix["open"]).returncode == 1
        hl.unlink()
        os.chmod(cpath, 0o644)
        assert run_cli(["check"], env, cwd=fix["open"]).returncode == 1
        os.chmod(cpath, 0o600)
        real_tok = root / "real-tok"
        real_tok.write_text(tpath.read_text())
        tpath.unlink()
        tpath.symlink_to(real_tok)
        assert run_cli(["check"], env, cwd=fix["open"]).returncode == 1
        tpath.unlink()
        tpath.write_text("{torn")
        os.chmod(tpath, 0o600)
        assert run_cli(["check"], env, cwd=fix["open"]).returncode == 1
        tpath.unlink()

        # Orphan folder in shared state fails check with count only (never names folder key)
        orphan = fix["st"] / "gmail-rig" / "deadbeefcafef00d"
        orphan.mkdir(mode=0o700, parents=True)
        ck_o = run_cli(["check"], env, cwd=fix["open"])
        assert ck_o.returncode == 1 and "1 folder" in ck_o.stdout and "deadbeefcafef00d" not in ck_o.stdout, ck_o.stdout
        orphan.rmdir()

        # T10: confidential scope anchor custody + git info/exclude + berths (R10)
        rc_sc, out_sc, err_sc = run_pty(["--account", "acct-sec", "client", "set"], env, [CID, CSEC], cwd=fix["anc"])
        assert rc_sc == 0, (rc_sc, out_sc, err_sc)
        # a confidential account is keyed from the shared salt, as comms keys it: no salt in the anchor
        assert not os.path.lexists(fix["anc"] / ".regatta/comms-state/comms/salt")
        excl_text = (fix["anc"] / ".git/info/exclude").read_text(encoding="utf-8")
        assert "/.regatta/comms-state/" in excl_text
        stub.profile_email = SEC_ADDR
        rc_sl, out_sl, err_sl = bridge.run_net_cmd("login", "acct-sec", env, fix["anc"])
        assert rc_sl == 0, (rc_sl, out_sl, err_sl)
        sec_key = cl_x.account_key({"_file": "sc-sec", "id": "acct-sec"}, env=env)
        sec_tok = fix["anc"] / ".regatta/comms-state/gmail-rig" / sec_key / "token.json"
        assert stat.S_IMODE(os.lstat(sec_tok).st_mode) == 0o600
        assert json.loads(sec_tok.read_text(encoding="utf-8"))["scopes"] == gmaillib.GMAIL_SCOPES.split()
        # Clear .git/info/exclude fails confidential custody check, restoring recovers
        excl_p = fix["anc"] / ".git/info/exclude"
        orig_excl = excl_p.read_text(encoding="utf-8")
        excl_p.write_text("/.regatta/comms.json\n", encoding="utf-8")
        assert bridge.run_net_cmd("check", "", env, fix["anc"])[0] == 1
        excl_p.write_text(orig_excl, encoding="utf-8")
        # Re-login open account so check is clean on berth host (and verify --json)
        stub.profile_email = OPEN_ADDR
        assert bridge.run_net_cmd("login", "acct-open", env, fix["open"])[0] == 0
        rc_js, out_js, err_js = bridge.run_net_cmd("check", "", env, fix["anc"], json_out=True)
        assert rc_js == 0 and json.loads(out_js)["ok"] is True, (rc_js, out_js, err_js)
        # An unreadable rig folder is a counted fault, and --json still prints its report
        unread = fix["cfg"] / "gmail-rig"
        os.chmod(unread, 0o000)
        try:
            ck_ur = run_cli(["check", "--json"], env, cwd=fix["open"])
        finally:
            os.chmod(unread, 0o700)
        assert ck_ur.returncode == 1 and json.loads(ck_ur.stdout)["ok"] is False, ck_ur
        book_x = cl_x.load_book(reg=json.loads(Path(env["CLAUDE_REPOS_JSON"]).read_text(encoding="utf-8")), env=env)
        perm_x = book_x.get("send_permission")
        if not isinstance(perm_x, dict):
            perm_x = (book_x.get("state") or {}).get("send_permission") or {}
        assert any(v is True for v in perm_x.values()), perm_x

        # Torn confidential .regatta/comms.json hides scope details from outside caller, still checks open accounts/placement
        sec_book_p = fix["anc"] / ".regatta" / "comms.json"
        orig_sec_book = sec_book_p.read_text(encoding="utf-8")
        sec_book_p.write_text("{torn", encoding="utf-8")
        os.chmod(sec_book_p, 0o600)
        try:
            rc_tb_out, out_tb_out, _ = bridge.run_net_cmd("check", "", env, fix["open"])
            assert rc_tb_out == 1 and "sc-sec" not in out_tb_out, out_tb_out
            assert "1 confidential scope book(s) do not read" in out_tb_out, out_tb_out
            assert "OK    acct-open" in out_tb_out and "FAIL  placement:" not in out_tb_out, out_tb_out
            rc_tb_in, out_tb_in, _ = bridge.run_net_cmd("check", "", env, fix["anc"])
            assert rc_tb_in == 1 and ".regatta/comms.json:" in out_tb_in and "OK    acct-open" in out_tb_in, out_tb_in
        finally:
            sec_book_p.write_text(orig_sec_book, encoding="utf-8")
            os.chmod(sec_book_p, 0o600)

        # Torn shared comms/book.json fails check without falsely reporting confidential folders as placement orphans
        sh_book_p = fix["cfg"] / "comms" / "book.json"
        orig_sh_book = sh_book_p.read_text(encoding="utf-8")
        sh_book_p.write_text("{torn", encoding="utf-8")
        try:
            rc_sb, out_sb, _ = bridge.run_net_cmd("check", "", env, fix["anc"])
            assert rc_sb == 1 and "FAIL  book (shared):" in out_sb and "FAIL  placement:" not in out_sb, out_sb
            assert "OK    acct-sec" in out_sb, out_sb
        finally:
            sh_book_p.write_text(orig_sh_book, encoding="utf-8")

        # Host that is NO berth refuses client set / login and fails check placement (count only; hides conf id outside scope)
        (fix["cfg"] / "wharf-runs" / "host").write_text("mac-off\n", encoding="utf-8")
        try:
            rc_nb, _, err_nb = run_pty(["--account", "acct-sec", "login"], env, [], cwd=fix["anc"])
            assert rc_nb == 2 and "berth" in err_nb.lower(), (rc_nb, err_nb)
            rc_nb_o, out_nb_o, _ = bridge.run_net_cmd("check", "", env, fix["open"])
            assert rc_nb_o == 1 and "1 folder" in out_nb_o, (rc_nb_o, out_nb_o)
            assert sec_key not in out_nb_o and "acct-sec" not in out_nb_o, out_nb_o
            rc_nb_a, out_nb_a, _ = bridge.run_net_cmd("check", "", env, fix["anc"])
            assert rc_nb_a == 1 and "1 folder" in out_nb_a and sec_key not in out_nb_a, out_nb_a
        finally:
            (fix["cfg"] / "wharf-runs" / "host").write_text("mac-a\n", encoding="utf-8")

        # T12: seam URLs off Google, loopback, and malformed IPv6 refused before reading custody files
        env_bad_oauth = dict(env, GMAIL_RIG_OAUTH="https://evil.example.com")
        assert run_pty(["--account", "acct-open", "login"], env_bad_oauth, [], cwd=fix["open"])[0] == 2
        assert run_cli(["check"], env_bad_oauth, cwd=fix["open"]).returncode == 1
        env_bad_api = dict(env, GMAIL_RIG_API="http://evil.example.com")
        assert run_cli(["check"], env_bad_api, cwd=fix["open"]).returncode == 1
        env_bad_v6 = dict(env, GMAIL_RIG_API="http://[::1")
        ck_v6 = run_cli(["check", "--json"], env_bad_v6, cwd=fix["open"])
        assert ck_v6.returncode == 1 and "Traceback" not in ck_v6.stderr and json.loads(ck_v6.stdout)["ok"] is False, ck_v6
        lg_v6 = run_cli(["--account", "acct-open", "login"], env_bad_v6, cwd=fix["open"])
        assert lg_v6.returncode == 2 and "Traceback" not in lg_v6.stderr, lg_v6
        # Userinfo address in GMAIL_RIG_API/OAUTH is scrubbed from check stdout and check --json (#1187)
        bad_ui_addr = em("bob", "evil.com")
        env_bad_ui = dict(env, GMAIL_RIG_API=f"http://{bad_ui_addr}")
        ck_ui = run_cli(["check"], env_bad_ui, cwd=fix["open"])
        assert ck_ui.returncode == 1 and bad_ui_addr not in ck_ui.stdout and "bob" not in ck_ui.stdout, ck_ui.stdout
        ck_uij = run_cli(["check", "--json"], env_bad_ui, cwd=fix["open"])
        assert ck_uij.returncode == 1 and bad_ui_addr not in ck_uij.stdout and "bob" not in ck_uij.stdout, ck_uij.stdout

        # T11: R22 & C2 — sibling checkout precedes REGATTA_HOME; comms absent or API != 1 refuses except check
        sys.path.insert(0, str(REPO / "modules" / "gmail-rig" / "lib"))
        import find_core as fc_mod
        old_rh = os.environ.get("REGATTA_HOME")
        os.environ["REGATTA_HOME"] = str(root / "unused-home")
        try:
            assert fc_mod.candidates()[0] == REPO / "modules" / "regatta" / "hooks"
        finally:
            if old_rh is None:
                os.environ.pop("REGATTA_HOME", None)
            else:
                os.environ["REGATTA_HOME"] = old_rh

        fake_repo = root / "fake-regatta"
        (fake_repo / "modules" / "regatta" / "hooks").mkdir(parents=True)
        for core_file in ("common.py", "login_road.py"):   # common loads login_road, beside it, at import
            shutil.copy2(REPO / "modules" / "regatta" / "hooks" / core_file, fake_repo / "modules" / "regatta" / "hooks" / core_file)
        shutil.copytree(REPO / "modules" / "gmail-rig" / "bin", fake_repo / "modules" / "gmail-rig" / "bin")
        shutil.copytree(REPO / "modules" / "gmail-rig" / "lib", fake_repo / "modules" / "gmail-rig" / "lib")
        fake_bin = fake_repo / "modules" / "gmail-rig" / "bin" / "gmail-rig"
        env_no_comms = dict(env, REGATTA_HOME=str(fake_repo))

        def run_fake(args: list[str]) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [sys.executable, str(fake_bin), *args],
                cwd=str(fix["open"]), env=env_no_comms, text=True, capture_output=True, timeout=30,
            )

        assert run_fake(["--account", "acct-open", "login"]).returncode == 2
        assert run_fake(["--account", "acct-open", "client", "set"]).returncode == 2
        assert run_fake(["--account", "acct-open", "logout"]).returncode == 2
        assert run_fake(["chats"]).returncode == 2
        assert run_fake(["read", "--chat", "self"]).returncode == 2
        ck_nc = run_fake(["check"])
        assert ck_nc.returncode == 1 and "comms" in ck_nc.stdout.lower(), ck_nc.stdout

        (fake_repo / "modules" / "comms" / "lib").mkdir(parents=True)
        (fake_repo / "modules" / "comms" / ".claude-plugin").mkdir(parents=True)
        (fake_repo / "modules" / "comms" / ".claude-plugin" / "plugin.json").write_text('{"name":"comms"}\n', encoding="utf-8")
        (fake_repo / "modules" / "comms" / "lib" / "commslib.py").write_text("API = 2\n", encoding="utf-8")
        assert run_fake(["--account", "acct-open", "login"]).returncode == 2
        ck_v2 = run_fake(["check"])
        assert ck_v2.returncode == 1 and "api" in ck_v2.stdout.lower(), ck_v2.stdout
        (fake_repo / "modules" / "comms" / "lib" / "commslib.py").write_text("API = True\n", encoding="utf-8")
        assert run_fake(["--account", "acct-open", "login"]).returncode == 2
        ck_tb = run_fake(["check"])
        assert ck_tb.returncode == 1 and "api" in ck_tb.stdout.lower(), ck_tb.stdout

        _test_review_regressions(root, fix, env, stub, bridge, commslib, tpath, run_cli, run_pty)
        print("gmail-rig: all tests passed")
    finally:
        bridge.restore()
        stub.close()


def _test_review_regressions(
    root: Path, fix: dict[str, Any], env: dict[str, str], stub: StubGoogle, bridge: Any,
    commslib: Any, tpath: Path, run_cli: Any, run_pty: Any,
) -> None:
    # Ensure acct-open token is fresh and on-host first
    stub.profile_email = OPEN_ADDR
    assert bridge.run_net_cmd("login", "acct-open", env, fix["open"])[0] == 0
    orig_tok_text = tpath.read_text(encoding="utf-8")
    caller_open = commslib.caller_scope(cwd=fix["open"], env=env)
    acct_open = {"id": "acct-open", "rig": "gmail", "address": OPEN_ADDR, "scopes": ["public"], "_file": None}

    # (#1/#14) Expired token from other host or missing host rejected BEFORE refresh, check, or logout
    for bad_host in ("other-host", ""):
        bad_tok = json.loads(orig_tok_text)
        bad_tok["host"] = bad_host
        bad_tok["expires_at"] = 1
        tpath.write_text(json.dumps(bad_tok), encoding="utf-8")
        os.chmod(tpath, 0o600)
        ref_before = stub.refresh_calls
        rev_before = len(stub.revoked)
        got_err: gmaillib.Refused | None = None
        try:
            gmaillib.ensure_token(commslib, caller_open, acct_open, env=env)
        except gmaillib.Refused as exc:
            got_err = exc
        assert got_err is not None and got_err.code == 2
        assert stub.refresh_calls == ref_before
        assert json.loads(tpath.read_text(encoding="utf-8"))["access_token"] == bad_tok["access_token"]
        rc_c, out_c, _ = bridge.run_net_cmd("check", "", env, fix["open"])
        assert rc_c == 1 and stub.refresh_calls == ref_before, (rc_c, out_c, stub.refresh_calls)
        rc_l, _, err_l = bridge.run_net_cmd("logout", "acct-open", env, fix["open"])
        assert rc_l == 2 and len(stub.revoked) == rev_before and tpath.is_file(), (rc_l, err_l)

    # (#13) Invalid expires_at / timeout / wait seams rejected cleanly without tracebacks
    for bad_exp in ("abc", "nan", float("inf"), True):
        bad_tok = json.loads(orig_tok_text)
        bad_tok["expires_at"] = bad_exp
        tpath.write_text(json.dumps(bad_tok), encoding="utf-8")
        os.chmod(tpath, 0o600)
        got_exp_err: gmaillib.Refused | None = None
        try:
            gmaillib.ensure_token(commslib, caller_open, acct_open, env=env)
        except gmaillib.Refused as exc:
            got_exp_err = exc
        assert got_exp_err is not None and got_exp_err.code == 2
        ck_exp = run_cli(["check"], env, cwd=fix["open"])
        assert ck_exp.returncode == 1 and "Traceback" not in ck_exp.stderr and "expires_at" in ck_exp.stdout
    tpath.write_text(orig_tok_text, encoding="utf-8")
    os.chmod(tpath, 0o600)

    for bad_to in ("abc", "nan", "0", "-5", "inf"):
        ck_to = run_cli(["check"], dict(env, GMAIL_RIG_TIMEOUT=bad_to), cwd=fix["open"])
        assert ck_to.returncode == 1 and "Traceback" not in ck_to.stderr
    for bad_wt in ("abc", "nan", "0", "-1"):
        lg_wt = run_cli(["--account", "acct-open", "login"], dict(env, GMAIL_RIG_LOGIN_WAIT=bad_wt), cwd=fix["open"])
        assert lg_wt.returncode == 2 and "Traceback" not in lg_wt.stderr
    got_nan_w: gmaillib.Refused | None = None
    try:
        gmaillib.cmd_login(commslib, "acct-open", wait_s=float("nan"), env=env)
    except gmaillib.Refused as exc:
        got_nan_w = exc
    assert got_nan_w is not None and got_nan_w.code == 2

    # (#3/#15) Scrub PII on unknown --account / argparse errors, and catch commslib.Refused (deleted cwd)
    bad_mail = em("bad_user", "example.com")
    ck_u = run_cli(["--account", bad_mail, "check"], env, cwd=fix["open"])
    assert ck_u.returncode == 1 and bad_mail not in ck_u.stdout and "unknown gmail account" in ck_u.stdout, ck_u.stdout
    ck_uj = run_cli(["--account", bad_mail, "check", "--json"], env, cwd=fix["open"])
    assert ck_uj.returncode == 1 and bad_mail not in ck_uj.stdout and json.loads(ck_uj.stdout)["ok"] is False
    lg_p = run_cli(["login", "--wait", bad_mail], env, cwd=fix["open"])
    assert lg_p.returncode == 2 and bad_mail not in lg_p.stderr and "error:" in lg_p.stderr, lg_p.stderr

    for subcmd in ("['check']", "['login']"):
        gone = root / "gone-cwd"
        gone.mkdir(exist_ok=True)
        prog = (
            f"import os, shutil, importlib.util, importlib.machinery, sys; d = {str(gone)!r}; os.chdir(d); shutil.rmtree(d); "
            f"loader = importlib.machinery.SourceFileLoader('gbin', {str(BIN)!r}); "
            f"spec = importlib.util.spec_from_loader('gbin', loader); "
            f"mod = importlib.util.module_from_spec(spec); loader.exec_module(mod); "
            f"raise SystemExit(mod.main({subcmd}))"
        )
        res_g = subprocess.run([sys.executable, "-c", prog], capture_output=True, text=True, env=env, timeout=20)
        want_rc = 1 if subcmd == "['check']" else 2
        assert res_g.returncode == want_rc and "Traceback" not in res_g.stderr, (res_g.returncode, res_g.stdout, res_g.stderr)
    # SSH session suppresses macOS `open` fallback even when TERM_PROGRAM is set
    orig_plat = gmaillib.sys.platform
    try:
        gmaillib.sys.platform = "darwin"
        assert gmaillib._launch_browser("http://127.0.0.1:1/", {"TERM_PROGRAM": "iTerm.app", "SSH_TTY": "/dev/pts/0"}) is None
        assert gmaillib._launch_browser("http://127.0.0.1:1/", {"TERM_PROGRAM": "iTerm.app", "SSH_CONNECTION": "1 2 3 4"}) is None
    finally:
        gmaillib.sys.platform = orig_plat

    # (#2) Symlinked gmail-rig directory counted as bad placement in state and anchor
    st_rig = fix["st"] / "gmail-rig"
    st_bak = root / "st-rig-bak"
    dummy_tgt = root / "dummy-rig-target"
    dummy_tgt.mkdir(exist_ok=True)
    shutil.move(str(st_rig), str(st_bak))
    try:
        st_rig.symlink_to(dummy_tgt)
        ck_sl = run_cli(["check"], env, cwd=fix["open"])
        assert ck_sl.returncode == 1 and "FAIL  placement:" in ck_sl.stdout, ck_sl.stdout
    finally:
        if os.path.islink(st_rig):
            st_rig.unlink()
        shutil.move(str(st_bak), str(st_rig))

    anc_rig = fix["anc"] / ".regatta" / "comms-state" / "gmail-rig"
    anc_bak = root / "anc-rig-bak"
    shutil.move(str(anc_rig), str(anc_bak))
    try:
        anc_rig.symlink_to(dummy_tgt)
        ck_al = run_cli(["check"], env, cwd=fix["open"])
        assert ck_al.returncode == 1 and "FAIL  placement:" in ck_al.stdout, ck_al.stdout
    finally:
        if os.path.islink(anc_rig):
            anc_rig.unlink()
        shutil.move(str(anc_bak), str(anc_rig))

    # (#12) _ensure_anchor_exclude refuses dotfile-only .gitignore trick and writes /.regatta/comms-state/
    anc_cs = fix["anc"] / ".regatta" / "comms-state"
    anc_cs_bak = root / "anc-cs-bak"
    excl_p = fix["anc"] / ".git" / "info" / "exclude"
    gi_p = fix["anc"] / ".gitignore"
    orig_excl = excl_p.read_text(encoding="utf-8")
    had_gi = gi_p.exists()
    orig_gi = gi_p.read_text(encoding="utf-8") if had_gi else ""
    shutil.move(str(anc_cs), str(anc_cs_bak))
    try:
        excl_p.write_text("/.regatta/comms.json\n", encoding="utf-8")
        gi_p.write_text(".*\n!.regatta/\n!.gitignore\n", encoding="utf-8")
        rc_ig, out_ig, err_ig = run_pty(["--account", "acct-sec", "client", "set"], env, [CID, CSEC], cwd=fix["anc"])
        assert rc_ig == 0, (rc_ig, out_ig, err_ig)
        assert "/.regatta/comms-state/" in excl_p.read_text(encoding="utf-8")
    finally:
        if anc_cs.exists():
            shutil.rmtree(anc_cs)
        shutil.move(str(anc_cs_bak), str(anc_cs))
        excl_p.write_text(orig_excl, encoding="utf-8")
        if had_gi:
            gi_p.write_text(orig_gi, encoding="utf-8")
        elif gi_p.exists():
            gi_p.unlink()

    # (#7) Case-insensitive tracked check on Darwin (.regatta/COMMS-STATE/...)
    if sys.platform == "darwin":
        sec_key_d = commslib.account_key({"_file": "sc-sec", "id": "acct-sec"}, env=env)
        tracked_upper = f".regatta/COMMS-STATE/GMAIL-RIG/{sec_key_d.upper()}/CLIENT.JSON"
        bh = subprocess.run(["git", "-C", str(fix["anc"]), "hash-object", "-w", "--stdin"],
                            input="x\n", capture_output=True, text=True, check=True).stdout.strip()
        subprocess.run(["git", "-C", str(fix["anc"]), "update-index", "--add", "--cacheinfo",
                        f"100644,{bh},{tracked_upper}"], check=True)
        try:
            rc_gt, _, err_gt = run_pty(["--account", "acct-sec", "client", "set"], env, [CID, CSEC], cwd=fix["anc"])
            assert rc_gt == 2 and "tracked in git" in err_gt.lower(), (rc_gt, err_gt)
            rc_gc, out_gc, _ = bridge.run_net_cmd("check", "", env, fix["anc"])
            assert rc_gc == 1 and "tracked by git" in out_gc.lower(), (rc_gc, out_gc)
        finally:
            subprocess.run(["git", "-C", str(fix["anc"]), "rm", "-f", "--cached", "--ignore-unmatch",
                            tracked_upper], capture_output=True, check=False)
        shutil.move(str(anc_cs), str(anc_cs_bak))
        subprocess.run(["git", "-C", str(fix["anc"]), "update-index", "--add", "--cacheinfo",
                        f"100644,{bh},.regatta/COMMS-STATE/probe.txt"], check=True)
        try:
            rc_p, _, err_p = run_pty(["--account", "acct-sec", "client", "set"], env, [CID, CSEC], cwd=fix["anc"])
            assert rc_p == 2 and "tracked in git" in err_p.lower(), (rc_p, err_p)
        finally:
            subprocess.run(["git", "-C", str(fix["anc"]), "rm", "-f", "--cached", "--ignore-unmatch",
                            ".regatta/COMMS-STATE/probe.txt"], capture_output=True, check=False)
            if anc_cs.exists():
                shutil.rmtree(anc_cs)
            shutil.move(str(anc_cs_bak), str(anc_cs))

    # (#2 round 2) Custody audits from outside confidential scope: loose salt/client/token, extra.txt,
    # missing client + loose token, and _ensure_anchor_exclude checking actual rel path
    sec_salt = fix["anc"] / ".regatta" / "comms-state" / "comms" / "salt"
    sec_key = commslib.account_key({"_file": "sc-sec", "id": "acct-sec"}, env=env)   # sec_salt: a stray file made below
    sec_rig = fix["anc"] / ".regatta" / "comms-state" / "gmail-rig"
    sec_cli = sec_rig / sec_key / "client.json"
    sec_tok = sec_rig / sec_key / "token.json"
    sec_rig_bak = root / "sec-rig-bak"
    excl_p = fix["anc"] / ".git" / "info" / "exclude"
    orig_excl = excl_p.read_text(encoding="utf-8")
    # (a) 0644 unignored salt without gmail-rig/ caught from open cwd
    shutil.move(str(sec_rig), str(sec_rig_bak))
    sec_salt.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    sec_salt.write_text("00" * 32 + "\n", encoding="utf-8")
    try:
        os.chmod(sec_salt, 0o644)
        excl_p.write_text("/.regatta/comms.json\n", encoding="utf-8")
        ck_a = run_cli(["check"], env, cwd=fix["open"])
        assert ck_a.returncode == 1 and "FAIL  custody:" in ck_a.stdout and sec_key not in ck_a.stdout and "acct-sec" not in ck_a.stdout, ck_a.stdout
    finally:
        sec_salt.unlink()
        sec_salt.parent.rmdir()
        excl_p.write_text(orig_excl, encoding="utf-8")
        shutil.move(str(sec_rig_bak), str(sec_rig))

    # (b) 0644 client.json + token.json on valid berth caught from open cwd
    os.chmod(sec_cli, 0o644)
    os.chmod(sec_tok, 0o644)
    try:
        ck_b = run_cli(["check"], env, cwd=fix["open"])
        assert ck_b.returncode == 1 and "FAIL  custody:" in ck_b.stdout and sec_key not in ck_b.stdout and "acct-sec" not in ck_b.stdout, ck_b.stdout
    finally:
        os.chmod(sec_cli, 0o600)
        os.chmod(sec_tok, 0o600)

    # (c) unignored extra.txt directly under .regatta/comms-state/ caught from open cwd
    extra_p = fix["anc"] / ".regatta" / "comms-state" / "extra.txt"
    extra_p.write_text("x\n", encoding="utf-8")
    os.chmod(extra_p, 0o600)
    excl_p.write_text("/.regatta/comms.json\n/.regatta/comms-state/comms/\n/.regatta/comms-state/gmail-rig/\n", encoding="utf-8")
    try:
        ck_c = run_cli(["check"], env, cwd=fix["open"])
        assert ck_c.returncode == 1 and "FAIL  custody:" in ck_c.stdout and "extra.txt" not in ck_c.stdout, ck_c.stdout
    finally:
        excl_p.write_text(orig_excl, encoding="utf-8")
        extra_p.unlink()

    # (d) _ensure_anchor_exclude heals when _EXCLUDE_PROBES match but exact rel_token is unignored
    rel_tok = f".regatta/comms-state/gmail-rig/{sec_key}/token.json"
    excl_p.write_text(
        "/.regatta/comms.json\n/.regatta/comms-state/comms/salt\n/.regatta/comms-state/gmail-rig/probe/client.json\n",
        encoding="utf-8",
    )
    try:
        gmaillib._ensure_anchor_exclude(fix["anc"], rels=(rel_tok,))
        assert "/.regatta/comms-state/" in excl_p.read_text(encoding="utf-8")
        ig_tok = gmaillib._run_git(fix["anc"], "check-ignore", "-q", "--", rel_tok)
        assert ig_tok is not None and ig_tok.returncode == 0
    finally:
        excl_p.write_text(orig_excl, encoding="utf-8")

    # (e) _check_one_account still audits token.json custody when client.json is missing
    cpath_open = fix["cfg"] / "gmail-rig" / tpath.parent.name / "client.json"
    bak_c = root / "cli-bak.json"
    shutil.move(str(cpath_open), str(bak_c))
    os.chmod(tpath, 0o644)
    try:
        caller_open = commslib.caller_scope(cwd=fix["open"], env=env)
        acct_open = {"id": "acct-open", "rig": "gmail", "address": OPEN_ADDR, "scopes": ["public"], "_file": None}
        ok_one, msg_one = gmaillib._check_one_account(commslib, caller_open, acct_open, env)
        assert not ok_one and "client.json" in msg_one and "token.json" in msg_one and "0644" in msg_one, msg_one
    finally:
        os.chmod(tpath, 0o600)
        shutil.move(str(bak_c), str(cpath_open))

    # Real HTTP stand-in end-to-end sending, drafting, reply, drafts and attended send --draft (S6).
    book_p = fix["cfg"] / "comms" / "book.json"
    orig_book_txt = book_p.read_text(encoding="utf-8")
    bdoc = json.loads(orig_book_txt)
    bdoc["contacts"] = [
        {"name": "Loop Auto", "scopes": ["public"], "send": "auto", "handles": {"mail": em("loop-auto", "example.com")}},
        {"name": "Loop Confirm", "scopes": ["public"], "send": "confirm", "handles": {"mail": em("loop-conf", "example.com")}},
    ]
    book_p.write_text(json.dumps(bdoc, indent=2), encoding="utf-8")
    try:
        stub.mail.send_mode = "immediate"
        env_att = {**env, "CLAUDE_CODE_SESSION_ATTENDED": "1", "GMAIL_RIG_SEND_WAIT": "2"}
        rc_s, out_s, err_s = bridge.run_cli_net(
            ["--account", "acct-open", "send", "--to", "Loop Auto", "--subject", "Hi", "Loop body"],
            env_att, fix["open"],
        )
        assert rc_s == 0 and AT not in out_s and AT not in err_s, (rc_s, out_s, err_s)
        rc_d, out_d, err_d = bridge.run_cli_net(
            ["--account", "acct-open", "send", "--to", "Loop Confirm", "--subject", "Draft Hi", "Confirm body"],
            env_att, fix["open"],
        )
        assert rc_d == 4 and "drafted #1" in out_d and AT not in out_d and AT not in err_d, (rc_d, out_d, err_d)
        rc_l, out_l, err_l = bridge.run_cli_net(["--account", "acct-open", "drafts", "--json"], env_att, fix["open"])
        assert rc_l == 0 and len(json.loads(out_l)) == 1 and "Confirm body" not in out_l, (rc_l, out_l, err_l)
        rc_sd, out_sd, err_sd = bridge.run_cli_net(
            ["--account", "acct-open", "send", "--draft", "#1"], env_att, fix["open"],
        )
        assert rc_sd == 0 and "sent draft #1" in out_sd and AT not in out_sd and AT not in err_sd, (rc_sd, out_sd, err_sd)
    finally:
        book_p.write_text(orig_book_txt, encoding="utf-8")

    # (#9 round 2) _LoopbackServer Handler times out stalled TCP connections cleanly without blocking past deadline
    with gmaillib._LoopbackServer(0, "st-wait") as lsrv:
        lsrv.deadline = time.monotonic() + 0.25
        if bridge.tcp_ok:
            idle = socket.create_connection(("127.0.0.1", lsrv.server_address[1]), timeout=2.0)
            try:
                t_start = time.monotonic()
                lsrv.handle_request()
                dt = time.monotonic() - t_start
                assert dt < 1.2 and lsrv.result is None, (dt, lsrv.result)
            finally:
                idle.close()
        else:
            c_sock, s_sock = socket.socketpair()
            try:
                t_start = time.monotonic()
                lsrv.finish_request(s_sock, ("127.0.0.1", 0))
                dt = time.monotonic() - t_start
                assert dt < 1.2 and lsrv.result is None, (dt, lsrv.result)
            finally:
                c_sock.close()
                s_sock.close()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: gmail.py <scratch-dir>")
    run_tests(sys.argv[1])
