#!/usr/bin/env python3
"""Offline suite for tailscale-rig (S1): loopback API stub on 127.0.0.1 and a stand-in `tailscale` CLI.

The stub holds to its three contract rules:
  1. Answers only the schema fields the rig reads (no extra keys unless a case injects one to prove it is dropped).
  2. Refuses what the real API refuses (bad/missing bearer, wrong role's token, policy routes, unknown ids).
  3. Issues a distinct token per OAuth client (removals vs joins).

No real network, no host credential; every name and id is synthetic and every credential is under 8 characters.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import errno
import http.client
import http.server
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.parse

DROP = (
    "CLAUDE_UNATTENDED",
    "REGATTA_UNATTENDED",
    "AUTOFINISH_CALLER_UNATTENDED",
    "CLAUDE_CODE_SESSION_ID",
    "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS",
)
PROXIES = ("http_proxy", "https_proxy", "all_proxy", "no_proxy")

# Under 8 characters each (publish gate credential scan).
CID_DEV, SEC_DEV, TOK_DEV = "cid-1", "sec-1", "tk-d1"
CID_JOIN, SEC_JOIN, TOK_JOIN = "cid-2", "sec-2", "tk-j1"

DEVICE_FIELDS = (
    "nodeId",
    "hostname",
    "name",
    "os",
    "connectedToControl",
    "lastSeen",
    "keyExpiryDisabled",
    "expires",
    "isExternal",
    "tags",
    "nodeKey",
)

FIXTURE_DEVICES = [
    {"nodeId": "nSELF01CNTRL", "hostname": "Laptop", "name": "laptop.tail-x.example", "os": "macOS",
     "connectedToControl": True, "keyExpiryDisabled": False, "expires": "2027-05-17T08:00:00Z",
     "isExternal": False, "nodeKey": "nodekey:00"},
    {"nodeId": "nBOXA01CNTRL", "hostname": "box-a", "name": "box-a.tail-x.example", "os": "linux",
     "connectedToControl": True, "keyExpiryDisabled": False, "expires": "2027-05-15T08:00:00Z",
     "isExternal": False, "nodeKey": "nodekey:01"},
    {"nodeId": "nBOXB01CNTRL", "hostname": "box-b", "name": "box-b.tail-x.example", "os": "linux",
     "connectedToControl": False, "lastSeen": "2026-11-09T10:00:00Z", "keyExpiryDisabled": False,
     "expires": "2027-01-10T08:00:00Z", "isExternal": False, "nodeKey": "nodekey:02"},
    {"nodeId": "nBOXB02CNTRL", "hostname": "box-b", "name": "box-b-1.tail-x.example", "os": "linux",
     "connectedToControl": False, "lastSeen": "2026-11-12T10:00:00Z", "keyExpiryDisabled": False,
     "expires": "2027-01-12T08:00:00Z", "isExternal": False, "nodeKey": "nodekey:03"},
    {"nodeId": "nBOXC01CNTRL", "hostname": "box-c-agent", "name": "box-c-agent.tail-x.example", "os": "linux",
     "connectedToControl": True, "keyExpiryDisabled": True, "expires": "0001-01-01T00:00:00Z",
     "isExternal": False, "nodeKey": "nodekey:04", "tags": ["tag:fleet"]},
    {"nodeId": "nGUEST1CNTRL", "hostname": "guest", "name": "guest.tail-y.example", "os": "linux",
     "connectedToControl": False, "lastSeen": "2026-10-01T10:00:00Z", "keyExpiryDisabled": False,
     "expires": "2027-02-01T08:00:00Z", "isExternal": True, "nodeKey": "nodekey:05"},
]

FIXTURE_STATUS = {
    "Self": {
        "ID": "nSELF01CNTRL",
        "HostName": "Laptop",
        "DNSName": "laptop.tail-x.example.",
        "OS": "macOS",
        "Online": True,
        "KeyExpiry": "2027-05-17T08:00:00Z",
        "PublicKey": "nodekey:00",
    },
    "Peer": {
        "nodekey:01": {"ID": "nBOXA01CNTRL", "HostName": "box-a", "DNSName": "box-a.tail-x.example.",
                       "OS": "linux", "Online": True, "KeyExpiry": "2027-05-15T08:00:00Z",
                       "LastSeen": "0001-01-01T00:00:00Z"},
        "nodekey:02": {"ID": "nBOXB01CNTRL", "HostName": "box-b", "DNSName": "box-b.tail-x.example.",
                       "OS": "linux", "Online": False, "KeyExpiry": "2027-01-10T08:00:00Z",
                       "LastSeen": "2026-11-09T10:00:00Z"},
        "nodekey:03": {"ID": "nBOXB02CNTRL", "HostName": "box-b", "DNSName": "box-b-1.tail-x.example.",
                       "OS": "linux", "Online": False, "KeyExpiry": "2027-01-12T08:00:00Z",
                       "LastSeen": "2026-11-12T10:00:00Z"},
        "nodekey:04": {"ID": "nBOXC01CNTRL", "HostName": "box-c-agent", "DNSName": "box-c-agent.tail-x.example.",
                       "OS": "linux", "Online": True, "KeyExpiry": "2027-04-25T08:00:00Z",
                       "LastSeen": "0001-01-01T00:00:00Z"},
        "nodekey:05": {"ID": "nSTUD01CNTRL", "HostName": "Studio", "DNSName": "studio.tail-x.example.",
                       "OS": "macOS", "Online": True, "KeyExpiry": "2027-03-19T08:00:00Z",
                       "LastSeen": "0001-01-01T00:00:00Z"},
        "nodekey:06": {"ID": "nNAS001CNTRL", "HostName": "nas", "DNSName": "nas.tail-x.example.",
                       "OS": "linux", "Online": True, "LastSeen": "0001-01-01T00:00:00Z"},
        "nodekey:07": {"ID": "nPHON01CNTRL", "HostName": "localhost", "DNSName": "phone.tail-x.example.",
                       "OS": "iOS", "Online": False, "KeyExpiry": "2027-03-23T08:00:00Z",
                       "LastSeen": "2026-10-13T10:00:00Z"},
    },
}

FIXTURE_HOSTS_NO_IDS = {
    "rows": {
        "laptop": {"host": "laptop", "at": 1795824000},
        "laptop-codex": {"host": "laptop-codex", "at": 1795824000, "builder": True},
        "studio": {"host": "studio", "at": 1795824000},
        "box-a-agent": {"host": "box-a-agent", "at": 1795824000},
        "box-a-agent-codex": {"host": "box-a-agent-codex", "at": 1795824000, "builder": True},
        "box-c-agent": {"host": "box-c-agent", "at": 1795824000},
    },
    "retired": {
        "box-a": {"at": 1795500000, "why": "renamed box-a-agent; that row samples live"},
        "box-b": {"at": 1795000000, "why": "trial reclaimed"},
    },
    "offline": False,
    "torn": [],
    "unreadable": [],
}

FIXTURE_HOSTS_WITH_IDS = {
    "rows": {
        "laptop": {"host": "laptop", "at": 1795824000, "tailnet": {"id": "nSELF01CNTRL", "name": "laptop"}},
        "laptop-codex": {"host": "laptop-codex", "at": 1795824000, "builder": True,
                         "tailnet": {"id": "nSELF01CNTRL", "name": "laptop"}},
        "studio": {"host": "studio", "at": 1795824000, "tailnet": {"id": "nSTUD01CNTRL", "name": "studio"}},
        "box-a-agent": {"host": "box-a-agent", "at": 1795824000, "tailnet": {"id": "nBOXA01CNTRL", "name": "box-a"}},
        "box-a-agent-codex": {"host": "box-a-agent-codex", "at": 1795824000, "builder": True,
                              "tailnet": {"id": "nBOXA01CNTRL", "name": "box-a"}},
        "box-c-agent": {"host": "box-c-agent", "at": 1795824000,
                        "tailnet": {"id": "nBOXC01CNTRL", "name": "box-c-agent"}},
    },
    "retired": {
        "box-a": {"at": 1795500000, "why": "renamed box-a-agent; that row samples live"},
        "box-b": {"at": 1795000000, "why": "trial reclaimed", "tailnet": {"id": "nBOXB01CNTRL", "name": "box-b"}},
    },
    "offline": False,
    "torn": [],
    "unreadable": [],
}

WANT_DRIFT_NO_IDS = """\
fleet rows, unretired                      6  box-a-agent, box-a-agent-codex, box-c-agent, laptop, laptop-codex, studio
fleet machines (rows less builder rows)    4  box-a-agent, box-c-agent, laptop, studio
fleet rows that carry a node id            0
retired rows                               2  box-a, box-b
tailnet machines                           8  box-a, box-b, box-b-1, box-c-agent, laptop, nas, phone, studio
retired, machine live                      1  box-a
retired, renamed away                      1  box-a (row box-a-agent has no machine of its own)
retired, machine offline                   2  box-b, box-b-1
retired, a fleet row still aboard          0
fleet, no machine                          1  box-a-agent
machine, no fleet row (linux)              1  nas
machine, no fleet row (other OS)           1  phone
second registration                        1  box-b-1
key expires                                7  box-a, box-b, box-b-1, box-c-agent, laptop, phone, studio
key expires, fleet machines                4  box-a, box-c-agent, laptop, studio
key expires within 14 days                 0
days to the nearest key expiry             42
drift: yes
"""

WANT_DRIFT_WITH_IDS = """\
fleet rows, unretired                      6  box-a-agent, box-a-agent-codex, box-c-agent, laptop, laptop-codex, studio
fleet machines (rows less builder rows)    4  box-a-agent, box-c-agent, laptop, studio
fleet rows that carry a node id            6  box-a-agent, box-a-agent-codex, box-c-agent, laptop, laptop-codex, studio
retired rows                               2  box-a, box-b
tailnet machines                           8  box-a, box-b, box-b-1, box-c-agent, laptop, nas, phone, studio
retired, machine live                      1  box-a
retired, renamed away                      1  box-a (an unretired row reports its id)
retired, machine offline                   2  box-b, box-b-1
retired, a fleet row still aboard          0
fleet, no machine                          0
machine, no fleet row (linux)              1  nas
machine, no fleet row (other OS)           1  phone
second registration                        1  box-b-1
key expires                                7  box-a, box-b, box-b-1, box-c-agent, laptop, phone, studio
key expires, fleet machines                4  box-a, box-c-agent, laptop, studio
key expires within 14 days                 0
days to the nearest key expiry             42
drift: yes
"""

# Stand-in CLI: direct #!/bin/sh (no env hop, no $SECONDS, printf '%s\n'), validates arguments.
CLI_SCRIPT = """\
#!/bin/sh
if [ "$#" -ne 2 ] || [ "$1" != "status" ] || [ "$2" != "--json" ]; then
  printf '%s\\n' "unexpected tailscale args: $*" >&2
  exit 2
fi
mode="${TS_STUB_MODE:-ok}"
if [ "$mode" = "fail" ]; then
  printf '%s\\n' "tailscaled is not running" >&2
  exit 1
fi
if [ "$mode" = "badjson" ]; then
  printf '%s\\n' "{not-json"
  exit 0
fi
if [ "$mode" = "macprefs" ]; then
  printf '%s\\n' "The Tailscale CLI failed to start: Failed to load preferences."
  exit 0
fi
if [ "$mode" = "hang" ]; then
  sleep 5
  exit 0
fi
cat "$TS_STUB_STATUS"
"""


def dt_utc(y: int, m: int, d: int) -> dt.datetime:
    return dt.datetime(y, m, d, tzinfo=dt.timezone.utc)


class StubApi(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass

    def answer(self, code: int, body: dict[str, object] | None = None, headers: dict[str, str] | None = None) -> None:
        data = json.dumps(body).encode("utf-8") if body is not None else b""
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def token_role(self) -> str | None:
        auth = self.headers.get("Authorization") or ""
        if auth == "Bearer " + TOK_DEV:
            return "removals"
        if auth == "Bearer " + TOK_JOIN:
            return "joins"
        return None

    def do_POST(self) -> None:
        st = self.server.st  # type: ignore[attr-defined]
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n).decode("utf-8", "replace")
        st["calls"].append(("POST", self.path))
        if "/acl" in self.path:
            self.answer(403, {"message": "policy scope not held"})
            return
        if self.path != "/api/v2/oauth/token":
            self.answer(404, {"message": "not found"})
            return
        if st.get("code_override"):
            self.answer(int(st["code_override"]), {"message": "synthetic status"})
            return
        form = urllib.parse.parse_qs(raw)
        cid = (form.get("client_id") or ["?"])[0]
        sec = (form.get("client_secret") or ["?"])[0]
        if st.get("refuse_token"):
            self.answer(401, {"message": "%sinvalid client %s %s" % (st.get("pad", ""), cid, sec)})
            return
        if st.get("no_access_token"):
            self.answer(200, {"scope": "devices:core"})
            return
        clients: dict[tuple[str, str], tuple[str, str]] = st["clients"]
        if (cid, sec) not in clients:
            self.answer(401, {"message": "%sinvalid client %s %s" % (st.get("pad", ""), cid, sec)})
            return
        tok, scope = clients[(cid, sec)]
        self.answer(200, {"access_token": tok, "scope": scope})

    def do_GET(self) -> None:
        st = self.server.st  # type: ignore[attr-defined]
        st["calls"].append(("GET", self.path))
        if "/acl" in self.path:
            self.answer(403, {"message": "policy scope not held"})
            return
        if st.get("redirect"):
            self.answer(302, {"message": "redirect"}, headers={"Location": str(st["redirect"])})
            return
        if st.get("code_override"):
            self.answer(int(st["code_override"]), {"message": "synthetic status"})
            return
        role = self.token_role()
        if role is None:
            self.answer(401, {"message": "unauthorized"})
            return
        if self.path == "/api/v2/tailnet/-/keys":
            if role != "joins":
                self.answer(403, {"message": "forbidden: requires auth_keys"})
                return
            self.answer(200, {"keys": []})
            return
        if role != "removals":
            self.answer(403, {"message": "forbidden: requires devices:core:read"})
            return
        if st.get("short_body"):
            self.send_response(200)
            self.send_header("Content-Length", "500")
            self.end_headers()
            self.wfile.write(b'{"devices": [')
            self.close_connection = True
            return
        if self.path == "/api/v2/tailnet/-/devices":
            items = []
            for d in st["devices"]:
                clean = {k: d[k] for k in DEVICE_FIELDS if k in d}
                if st.get("inject_extra"):
                    clean.update(st["inject_extra"])
                items.append(clean)
            self.answer(200, {"devices": items})
            return
        if self.path.startswith("/api/v2/device/"):
            dev_id = urllib.parse.unquote(self.path[len("/api/v2/device/"):])
            for d in st["devices"]:
                if d.get("nodeId") == dev_id:
                    self.answer(200, {k: d[k] for k in DEVICE_FIELDS if k in d})
                    return
            self.answer(404, {"message": "device not found"})
            return
        self.answer(404, {"message": "not found"})


class TailscaleRigTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        for k in list(os.environ):
            if k in DROP or k.startswith(("DISPATCH_", "TAILSCALE_")) or k.lower() in PROXIES:
                os.environ.pop(k)
        os.environ["no_proxy"] = "127.0.0.1,localhost"
        cls.top = tempfile.TemporaryDirectory()
        cls.root = Path(__file__).resolve().parents[3]
        cls.tool = cls.root / "modules/tailscale-rig/bin/tailscale-rig"
        sys.path.insert(0, str(cls.root / "modules/regatta/tests"))
        gc = Path(cls.top.name) / "gitconfig"
        gc.write_text("[user]\n\tname = t\n\temail = t@t\n[init]\n\tdefaultBranch = main\n", encoding="utf-8")
        os.environ["GIT_CONFIG_GLOBAL"] = str(gc)
        config = Path(cls.top.name) / "config"
        config.mkdir()
        (config / "home").write_text(str(cls.root) + "\n", encoding="utf-8")
        os.environ.update(REGATTA_CONFIG=str(config), HOME=cls.top.name)
        import own_config
        own_config.own(cls.top.name, "tailscale.py")
        loader = importlib.machinery.SourceFileLoader("tailscale_rig_mod", str(cls.tool))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        assert spec is not None
        cls.rig = importlib.util.module_from_spec(spec)
        loader.exec_module(cls.rig)
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), StubApi)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        port = cls.srv.server_address[1]
        cls.api_url = "http://127.0.0.1:%d/api/v2" % port
        cls.servers: dict[int, http.server.ThreadingHTTPServer] = {port: cls.srv}
        cls._orig_http_connect = http.client.HTTPConnection.connect
        try:
            probe = socket.create_connection(("127.0.0.1", port), timeout=1.0)
            probe.close()
            cls.tcp_ok = True
        except OSError as e:
            if e.errno not in (errno.EPERM, errno.EACCES):
                raise
            cls.tcp_ok = False

            def _pair_http_connect(conn: http.client.HTTPConnection) -> None:
                srv = cls.servers.get(int(conn.port)) if conn.host == "127.0.0.1" else None
                if srv is None:
                    cls._orig_http_connect(conn)
                    return
                client_sock, server_sock = socket.socketpair()
                if conn.timeout is not None and conn.timeout is not socket._GLOBAL_DEFAULT_TIMEOUT:  # type: ignore[attr-defined]
                    client_sock.settimeout(conn.timeout)
                conn.sock = client_sock
                threading.Thread(
                    target=srv.process_request_thread,
                    args=(server_sock, ("127.0.0.1", 0)),
                    daemon=True,
                ).start()

            http.client.HTTPConnection.connect = _pair_http_connect  # type: ignore[assignment]

    @classmethod
    def tearDownClass(cls) -> None:
        http.client.HTTPConnection.connect = cls._orig_http_connect  # type: ignore[assignment]
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.top.cleanup()

    def setUp(self) -> None:
        self.scratch = tempfile.TemporaryDirectory(dir=self.top.name)
        self.addCleanup(self.scratch.cleanup)
        self.dir = Path(self.scratch.name)
        self.config = self.dir / "config"
        self.config.mkdir()
        (self.config / "home").write_text(str(self.root) + "\n", encoding="utf-8")
        self.bin_dir = self.dir / "bin"
        self.bin_dir.mkdir()
        self.cli_stub = self.bin_dir / "tailscale"
        self.cli_stub.write_text(CLI_SCRIPT, encoding="utf-8")
        self.cli_stub.chmod(0o755)
        self.status_path = self.dir / "status.json"
        self.status_path.write_text(json.dumps(FIXTURE_STATUS), encoding="utf-8")
        os.environ.update(REGATTA_CONFIG=str(self.config), HOME=str(self.dir))
        self.rig.CONFIG = self.config
        self.rig.API_BASE = self.api_url
        self.rig.API_TIMEOUT = 5.0
        self.srv.st = {  # type: ignore[attr-defined]
            "calls": [],
            "devices": [dict(d) for d in FIXTURE_DEVICES],
            "clients": {
                (CID_DEV, SEC_DEV): (TOK_DEV, "devices:core"),
                (CID_JOIN, SEC_JOIN): (TOK_JOIN, "auth_keys"),
            },
        }

    def assertAbsent(self, needle: str, text: str) -> None:
        """assertNotIn on text with the suite's temp paths cut out: a fixture string the runner's
        temp path happens to hold (a random tempfile name holds "qq" about once in 100) is no leak
        (AGENTS.md's fixture-fence-word trap)."""
        roots = {self.top.name, self.scratch.name}
        roots |= {os.path.realpath(r) for r in roots}
        # The per-test scratch folder first (longest first): its own random name sits under the
        # suite's root and can hold the needle too, which cutting the root alone left behind.
        for root in sorted(roots, key=len, reverse=True):
            text = text.replace(root, "<tmp>")
        self.assertNotIn(needle, text)

    def write_secrets(
        self,
        *,
        dev: tuple[str | None, str | None] | None = (CID_DEV, SEC_DEV),
        join: tuple[str | None, str | None] | None = None,
        path: Path | None = None,
    ) -> Path:
        target = path or (self.config / "regatta/secrets/regatta.env")
        target.parent.mkdir(parents=True, exist_ok=True)
        lines: list[str] = []
        if dev is not None:
            if dev[0] is not None:
                lines.append("TAILSCALE_OAUTH_CLIENT_ID=%s" % dev[0])
            if dev[1] is not None:
                lines.append('TAILSCALE_OAUTH_CLIENT_SECRET="%s"' % dev[1])
        if join is not None:
            if join[0] is not None:
                lines.append("TAILSCALE_JOIN_CLIENT_ID=%s" % join[0])
            if join[1] is not None:
                lines.append("TAILSCALE_JOIN_CLIENT_SECRET='%s'" % join[1])
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return target

    def run_cli(self, *args: str, env_extra: dict[str, str | None] | None = None) -> subprocess.CompletedProcess[str]:
        env = dict(os.environ)
        env["PATH"] = str(self.bin_dir) + os.pathsep + env.get("PATH", "")
        env["TS_STUB_STATUS"] = str(self.status_path)
        env["TAILSCALE_RIG_API"] = self.api_url
        env["TAILSCALE_RIG_MACOS_CLI"] = str(self.dir / "no-macos-app")
        for k, v in (env_extra or {}).items():
            if v is None:
                env.pop(k, None)
            else:
                env[k] = v
        if not self.tcp_ok and env.get("TAILSCALE_RIG_API") == self.api_url and (
            (args and args[0] == "devices") or "--api" in args
        ):
            out_buf, err_buf = io.StringIO(), io.StringIO()
            old_cfg = self.rig.CONFIG
            self.rig.CONFIG = Path(env["REGATTA_CONFIG"])
            try:
                with patch.dict(os.environ, env, clear=True), contextlib.redirect_stdout(out_buf), contextlib.redirect_stderr(err_buf):
                    try:
                        rc = self.rig.main(list(args))
                    except SystemExit as sx:
                        rc = int(sx.code) if isinstance(sx.code, int) else 2
            finally:
                self.rig.CONFIG = old_cfg
            return subprocess.CompletedProcess([sys.executable, str(self.tool), *args], rc, out_buf.getvalue(), err_buf.getvalue())
        return subprocess.run(
            [sys.executable, str(self.tool), *args],
            capture_output=True,
            text=True,
            env=env,
            timeout=15,
        )

    def lock_secrets(self) -> Path:
        p = self.write_secrets()
        p.chmod(0o000)
        self.addCleanup(lambda: p.chmod(0o600) if p.exists() else None)
        return p

    def test_self_reads_local_cli_and_never_opens_secrets_or_calls_api(self) -> None:
        self.lock_secrets()
        r = self.run_cli("self", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        got = json.loads(r.stdout)
        self.assertEqual(got["id"], "nSELF01CNTRL")
        self.assertEqual(got["name"], "laptop")
        self.assertEqual(got["hostname"], "laptop")
        self.assertEqual(got["dns_name"], "laptop.tail-x.example")
        self.assertEqual(got["key_expiry"], "2027-05-17T08:00:00Z")
        self.assertFalse(got["key_expiry_disabled"])
        self.assertTrue(got["online"])
        self.assertEqual(self.srv.st["calls"], [])  # type: ignore[attr-defined]

        plain = self.run_cli("self")
        self.assertEqual(plain.returncode, 0, plain.stderr)
        self.assertIn("id: nSELF01CNTRL", plain.stdout)
        self.assertIn("name: laptop", plain.stdout)

    def test_cli_falls_back_to_macos_app_and_refuses_when_absent_or_unready(self) -> None:
        mac_cli = self.dir / "MacTailscale"
        mac_cli.write_text(CLI_SCRIPT, encoding="utf-8")
        mac_cli.chmod(0o755)
        # A host with a real tailscale in /usr/bin (a Linux node) loses that whole folder here, cat
        # and sleep with it, so the stub's own tools are linked into a folder of the case's own.
        tools = self.dir / "stub-tools"
        tools.mkdir(exist_ok=True)
        for name in ("cat", "sleep"):
            found = shutil.which(name)
            if found and not (tools / name).exists():
                (tools / name).symlink_to(found)
        sys_path = os.pathsep.join([str(tools)] + [
            p for p in os.environ.get("PATH", "").split(os.pathsep)
            if p and not (Path(p) / "tailscale").exists()
        ])
        r = self.run_cli("self", "--json", env_extra={"PATH": sys_path, "TAILSCALE_RIG_MACOS_CLI": str(mac_cli)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout)["id"], "nSELF01CNTRL")

        absent = self.run_cli("self", env_extra={"PATH": sys_path, "TAILSCALE_RIG_MACOS_CLI": str(self.dir / "gone")})
        self.assertEqual(absent.returncode, 2)
        self.assertIn("not found", absent.stderr)

        failed = self.run_cli("self", env_extra={"TS_STUB_MODE": "fail"})
        self.assertEqual(failed.returncode, 2)
        self.assertIn("exited 1", failed.stderr)

        bad_json = self.run_cli("self", env_extra={"TS_STUB_MODE": "badjson"})
        self.assertEqual(bad_json.returncode, 2)
        self.assertIn("did not parse", bad_json.stderr)

        mac_prefs = self.run_cli("self", env_extra={"TS_STUB_MODE": "macprefs"})
        self.assertEqual(mac_prefs.returncode, 2)
        self.assertIn("Failed to load preferences", mac_prefs.stderr)

        stalled = self.run_cli("self", env_extra={"TS_STUB_MODE": "hang", "TAILSCALE_RIG_CLI_TIMEOUT": "0.2"})
        self.assertEqual(stalled.returncode, 2)
        self.assertIn("did not finish", stalled.stderr)

        no_login = dict(FIXTURE_STATUS, BackendState="NeedsLogin")
        self.status_path.write_text(json.dumps(no_login), encoding="utf-8")
        r_login = self.run_cli("check")
        self.assertEqual(r_login.returncode, 2)
        self.assertIn("BackendState=NeedsLogin", r_login.stderr)

        no_id = {"Self": {"HostName": "Laptop", "Online": True}, "Peer": {}}
        self.status_path.write_text(json.dumps(no_id), encoding="utf-8")
        r_id = self.run_cli("check")
        self.assertEqual(r_id.returncode, 2)
        self.assertIn("Self.ID", r_id.stderr)

    def test_plain_check_opens_no_secrets_and_check_api_verifies_keys_and_scopes(self) -> None:
        sec_path = self.lock_secrets()
        if os.geteuid() != 0:
            plain = self.run_cli("check", "--json")
            self.assertEqual(plain.returncode, 0, plain.stderr)
            doc = json.loads(plain.stdout)
            self.assertTrue(doc["ok"])
            self.assertTrue(doc["config"]["env_file_exists"])
            self.assertNotIn("jobs", doc)
            self.assertEqual(self.srv.st["calls"], [])  # type: ignore[attr-defined]
        sec_path.chmod(0o600)

        # Removals configured, joins absent (D1=C's live state): passes with 1 token call.
        self.write_secrets(dev=(CID_DEV, SEC_DEV), join=None)
        api_ok = self.run_cli("check", "--api", "--json")
        self.assertEqual(api_ok.returncode, 0, api_ok.stderr)
        jobs = {j["job"]: j for j in json.loads(api_ok.stdout)["jobs"]}
        self.assertTrue(jobs["removals"]["configured"])
        self.assertEqual(jobs["removals"]["scopes"], ["devices:core"])
        self.assertFalse(jobs["joins"]["configured"])
        for secret in (CID_DEV, SEC_DEV, TOK_DEV):
            self.assertAbsent(secret, api_ok.stdout)

        # Both configured: exchanges each job's own token and checks both scopes.
        self.write_secrets(dev=(CID_DEV, SEC_DEV), join=(CID_JOIN, SEC_JOIN))
        both = self.run_cli("check", "--api")
        self.assertEqual(both.returncode, 0, both.stderr)
        self.assertIn("job removals: ok", both.stdout)
        self.assertIn("job joins: ok", both.stdout)
        for secret in (CID_DEV, SEC_DEV, TOK_DEV, CID_JOIN, SEC_JOIN, TOK_JOIN):
            self.assertAbsent(secret, both.stdout)

        # Half-configured joins refuses and names job, missing key and scope.
        self.write_secrets(dev=(CID_DEV, SEC_DEV), join=(CID_JOIN, None))
        half = self.run_cli("check", "--api")
        self.assertEqual(half.returncode, 2)
        for word in ("joins", "TAILSCALE_JOIN_CLIENT_SECRET", "auth_keys"):
            self.assertIn(word, half.stderr)
        self.assertAbsent(CID_JOIN, half.stderr)

        # Wrong scope granted to removals client refuses.
        self.srv.st["clients"][(CID_DEV, SEC_DEV)] = (TOK_DEV, "auth_keys")  # type: ignore[attr-defined]
        self.write_secrets(dev=(CID_DEV, SEC_DEV), join=None)
        bad_scope = self.run_cli("check", "--api")
        self.assertEqual(bad_scope.returncode, 2)
        for word in ("removals", "TAILSCALE_OAUTH_CLIENT_ID", "devices:core"):
            self.assertIn(word, bad_scope.stderr)

    def test_config_files_fail_closed_when_unreadable_or_invalid(self) -> None:
        cfg_dir = self.config / "tailscale-rig"
        cfg_dir.mkdir()
        (cfg_dir / "secrets").write_text("relative/regatta.env\n", encoding="utf-8")
        r = self.run_cli("check")
        self.assertEqual(r.returncode, 2)
        self.assertIn("absolute path", r.stderr)
        (cfg_dir / "secrets").unlink()

        (cfg_dir / "tag").write_text("fleet\n", encoding="utf-8")
        r_tag = self.run_cli("check")
        self.assertEqual(r_tag.returncode, 2)
        self.assertIn("tag:<name>", r_tag.stderr)
        (cfg_dir / "tag").write_text("tag:fleet # comment\n", encoding="utf-8")
        self.assertEqual(self.run_cli("check").returncode, 0)

        # Dangling link on protected narrowing file fails closed.
        (cfg_dir / "protected").symlink_to(self.dir / "missing-target")
        r_prot = self.run_cli("check")
        self.assertEqual(r_prot.returncode, 2)
        self.assertIn("protected", r_prot.stderr)

    def test_drift_matches_both_design_fixtures_and_flags_expiring_fleet_keys(self) -> None:
        self.lock_secrets()
        hosts_no_ids = self.dir / "hosts.json"
        hosts_ids = self.dir / "hosts-ids.json"
        hosts_no_ids.write_text(json.dumps(FIXTURE_HOSTS_NO_IDS), encoding="utf-8")
        hosts_ids.write_text(json.dumps(FIXTURE_HOSTS_WITH_IDS), encoding="utf-8")
        pinned_now = "2026-11-28T08:30:00Z"

        r1 = self.run_cli("drift", "--fleet", str(hosts_no_ids), "--now", pinned_now)
        self.assertEqual(r1.returncode, 5, r1.stderr)
        self.assertEqual(r1.stdout, WANT_DRIFT_NO_IDS)

        r2 = self.run_cli("drift", "--fleet", str(hosts_ids), "--now", pinned_now)
        self.assertEqual(r2.returncode, 5, r2.stderr)
        self.assertEqual(r2.stdout, WANT_DRIFT_WITH_IDS)
        self.assertEqual(self.srv.st["calls"], [])  # type: ignore[attr-defined]

        # Clean fleet: box-b already deleted from tailnet, box-a claimed by box-a-agent's node id -> exit 0.
        clean_status = {
            "Self": FIXTURE_STATUS["Self"],
            "Peer": {k: v for k, v in FIXTURE_STATUS["Peer"].items() if k not in ("nodekey:02", "nodekey:03")},
        }
        clean_status_file = self.dir / "clean-status.json"
        clean_status_file.write_text(json.dumps(clean_status), encoding="utf-8")
        r_clean = self.run_cli(
            "drift", "--fleet", str(hosts_ids), "--status", str(clean_status_file), "--now", pinned_now
        )
        self.assertEqual(r_clean.returncode, 0, r_clean.stdout + r_clean.stderr)
        self.assertIn("drift: no", r_clean.stdout)

        # Non-fleet machine (phone) expiring in 5 days does NOT trigger fleet key-expiry drift...
        phone_soon = json.loads(json.dumps(clean_status))
        phone_soon["Peer"]["nodekey:07"]["KeyExpiry"] = "2026-12-03T08:00:00Z"
        phone_file = self.dir / "phone-soon.json"
        phone_file.write_text(json.dumps(phone_soon), encoding="utf-8")
        r_phone = self.run_cli("drift", "--fleet", str(hosts_ids), "--status", str(phone_file), "--now", pinned_now)
        self.assertEqual(r_phone.returncode, 0, r_phone.stdout)

        # ...while a fleet machine (laptop) expiring in 10 days IS named (even with --counts) and exits 5 (R14).
        laptop_soon = json.loads(json.dumps(clean_status))
        laptop_soon["Self"]["KeyExpiry"] = "2026-12-08T08:00:00Z"
        laptop_file = self.dir / "laptop-soon.json"
        laptop_file.write_text(json.dumps(laptop_soon), encoding="utf-8")
        r_soon = self.run_cli(
            "drift", "--fleet", str(hosts_ids), "--status", str(laptop_file), "--counts", "--now", pinned_now
        )
        self.assertEqual(r_soon.returncode, 5, r_soon.stdout)
        self.assertIn("key expires within 14 days                 1  laptop", r_soon.stdout)
        self.assertAbsent("nas", r_soon.stdout)

        # Unclaimed retired VM still online is drift (exit 5).
        unclaimed_hosts = dict(FIXTURE_HOSTS_WITH_IDS, retired={"nas": {"at": 1795000000, "why": "forgotten vm"}})
        unclaimed_file = self.dir / "unclaimed.json"
        unclaimed_file.write_text(json.dumps(unclaimed_hosts), encoding="utf-8")
        r_vm = self.run_cli("drift", "--fleet", str(unclaimed_file), "--status", str(clean_status_file), "--now", pinned_now)
        self.assertEqual(r_vm.returncode, 5, r_vm.stdout)

        # Torn fleet file refuses (exit 2) rather than misreporting.
        torn_file = self.dir / "torn.json"
        torn_file.write_text(json.dumps(dict(FIXTURE_HOSTS_NO_IDS, torn=["studio"])), encoding="utf-8")
        r_torn = self.run_cli("drift", "--fleet", str(torn_file), "--now", pinned_now)
        self.assertEqual(r_torn.returncode, 2)
        self.assertIn("torn", r_torn.stderr)

    def test_devices_lists_normalized_devices_and_reuses_one_token_per_run(self) -> None:
        sec_path = self.write_secrets()
        r = self.run_cli("devices", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        items = json.loads(r.stdout)
        self.assertEqual([d["name"] for d in items], ["box-a", "box-b", "box-b-1", "box-c-agent", "guest", "laptop"])
        box_c = next(d for d in items if d["name"] == "box-c-agent")
        self.assertTrue(box_c["key_expiry_disabled"])
        self.assertIsNone(box_c["key_expiry"])
        self.assertEqual(box_c["tags"], ["tag:fleet"])
        guest = next(d for d in items if d["name"] == "guest")
        self.assertTrue(guest["external"])

        plain = self.run_cli("devices")
        self.assertEqual(plain.returncode, 0, plain.stderr)
        self.assertIn("box-c-agent  nBOXC01CNTRL  online  linux  expiry=disabled  tag:fleet", plain.stdout)
        self.assertIn("guest  nGUEST1CNTRL  offline  linux  expiry=2027-02-01  untagged  external", plain.stdout)

        # In-process Client reuses one token across multiple API calls in a run.
        self.srv.st["calls"] = []  # type: ignore[attr-defined]
        c = self.rig.Client("removals", scope="devices:core:read", base_url=self.api_url, env_file=sec_path)
        self.assertEqual(len(c.list_devices()), 6)
        one = c.get_device("nSELF01CNTRL")
        self.assertEqual(one["hostname"], "Laptop")
        self.assertEqual(
            self.srv.st["calls"],  # type: ignore[attr-defined]
            [
                ("POST", "/api/v2/oauth/token"),
                ("GET", "/api/v2/tailnet/-/devices"),
                ("GET", "/api/v2/device/nSELF01CNTRL"),
            ],
        )

    def test_list_answer_carrying_key_is_ignored_and_never_printed(self) -> None:
        self.write_secrets()
        leaked = "tskey-auth-k1"
        self.srv.st["inject_extra"] = {"key": leaked, "addresses": ["198.51.100.7"]}  # type: ignore[attr-defined]
        for extra_args in ((), ("--json",)):
            r = self.run_cli("devices", *extra_args)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertAbsent(leaked, r.stdout)
            self.assertAbsent("198.51.100.7", r.stdout)
            self.assertAbsent('"key"', r.stdout)

    def test_role_tokens_cannot_cross_jobs_and_policy_is_refused(self) -> None:
        # Putting the joins client under removals' keys issues TOK_JOIN, which /devices refuses with 403 -> exit 2.
        sec_path = self.write_secrets(dev=(CID_JOIN, SEC_JOIN))
        r = self.run_cli("devices")
        self.assertEqual(r.returncode, 2)
        for word in ("HTTP 403", "job removals", "TAILSCALE_OAUTH_CLIENT_ID", "devices:core:read"):
            self.assertIn(word, r.stderr)
        for secret in (CID_JOIN, SEC_JOIN, TOK_JOIN):
            self.assertAbsent(secret, r.stderr)

        # And the removals client cannot list auth keys (403 -> Refused).
        self.write_secrets(dev=(CID_DEV, SEC_DEV), path=sec_path)
        dev_client = self.rig.Client("removals", base_url=self.api_url, env_file=sec_path)
        with self.assertRaises(self.rig.Refused) as ctx:
            dev_client.request("GET", "/tailnet/-/keys", scope="auth_keys:read")
        self.assertIn("HTTP 403", str(ctx.exception))

        # R19: policy scopes and /acl endpoints are refused outright with 0 network calls.
        self.srv.st["calls"] = []  # type: ignore[attr-defined]
        with self.assertRaises(self.rig.Refused):
            self.rig.Client("removals", scope="policy_file", base_url=self.api_url, env_file=sec_path)
        with self.assertRaises(self.rig.Refused):
            dev_client.request("GET", "/tailnet/-/acl")
        self.assertEqual(self.srv.st["calls"], [])  # type: ignore[attr-defined]

    def test_refusals_mask_credentials_including_compound_and_truncated_messages(self) -> None:
        # Missing secrets file names job, both key names, path and scope.
        r_missing = self.run_cli("devices")
        self.assertEqual(r_missing.returncode, 2)
        for word in ("job removals", "TAILSCALE_OAUTH_CLIENT_ID", "TAILSCALE_OAUTH_CLIENT_SECRET", "devices:core:read"):
            self.assertIn(word, r_missing.stderr)

        # Secret containing client_id is masked whole, never leaving its suffix exposed.
        compound = CID_DEV + "-zz"
        sec_path = self.write_secrets(dev=(CID_DEV, compound))
        r_comp = self.run_cli("devices")
        self.assertEqual(r_comp.returncode, 2)
        self.assertIn("HTTP 401", r_comp.stderr)
        self.assertAbsent(CID_DEV, r_comp.stderr)
        self.assertAbsent("-zz", r_comp.stderr)

        # Error message cut at 200 chars masks the secret BEFORE slicing.
        self.srv.st["pad"] = "x" * 175  # type: ignore[attr-defined]
        long_sec = "q" * 40
        self.write_secrets(dev=(CID_DEV, long_sec), path=sec_path)
        c = self.rig.Client("removals", base_url=self.api_url, env_file=sec_path)
        with self.assertRaises(self.rig.Refused) as ctx:
            c.token()
        self.assertIn("HTTP 401", str(ctx.exception))
        self.assertAbsent("qq", str(ctx.exception))
        self.assertAbsent(CID_DEV, str(ctx.exception))

    def test_no_api_answer_on_429_5xx_short_body_and_redirect_refused(self) -> None:
        self.write_secrets()

        # 429 Too Many Requests: exit 4, single attempt (never loops).
        self.srv.st["code_override"] = 429  # type: ignore[attr-defined]
        r_429 = self.run_cli("devices")
        self.assertEqual(r_429.returncode, 4)
        self.assertEqual(len(self.srv.st["calls"]), 1)  # type: ignore[attr-defined]

        # 500 Server Error: exit 4.
        self.srv.st["calls"] = []  # type: ignore[attr-defined]
        self.srv.st["code_override"] = 500  # type: ignore[attr-defined]
        self.assertEqual(self.run_cli("devices").returncode, 4)
        self.srv.st.pop("code_override")  # type: ignore[attr-defined]

        # Truncated response body (IncompleteRead): exit 4.
        self.srv.st["short_body"] = True  # type: ignore[attr-defined]
        self.assertEqual(self.run_cli("devices").returncode, 4)
        self.srv.st.pop("short_body")  # type: ignore[attr-defined]

        # 200 without access_token: exit 4.
        self.srv.st["no_access_token"] = True  # type: ignore[attr-defined]
        self.assertEqual(self.run_cli("devices").returncode, 4)
        self.srv.st.pop("no_access_token")  # type: ignore[attr-defined]

        # 302 redirect to another server is refused and never followed.
        trap_hits: list[str] = []

        class TrapHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args: object) -> None:
                pass

            def do_GET(self) -> None:
                trap_hits.append(self.headers.get("Authorization") or "hit")
                self.send_response(200)
                self.end_headers()

        trap = http.server.ThreadingHTTPServer(("127.0.0.1", 0), TrapHandler)
        threading.Thread(target=trap.serve_forever, daemon=True).start()
        trap_port = trap.server_address[1]
        self.servers[trap_port] = trap
        self.addCleanup(lambda: self.servers.pop(trap_port, None))
        self.addCleanup(trap.server_close)
        self.addCleanup(trap.shutdown)
        self.srv.st["redirect"] = "http://127.0.0.1:%d/steal" % trap_port  # type: ignore[attr-defined]
        r_redir = self.run_cli("devices")
        self.assertEqual(r_redir.returncode, 2)
        self.assertEqual(trap_hits, [])

    def test_api_base_override_allows_only_loopback_addresses(self) -> None:
        self.write_secrets()
        self.assertEqual(self.rig.validate_api_base("https://api.tailscale.com/api/v2"),
                         ("https://api.tailscale.com/api/v2", False))
        self.assertEqual(self.rig.validate_api_base("http://127.0.0.1:8123/api/v2/"),
                         ("http://127.0.0.1:8123/api/v2", True))
        self.assertEqual(self.rig.validate_api_base("http://[::1]:8123/api/v2"),
                         ("http://[::1]:8123/api/v2", True))

        at = "@"
        for bad in (
            "https://evil.example/api/v2",
            "http://api.tailscale.com/api/v2",
            "http://localhost:8123/api/v2",
            "http://127.0.0.1" + at + "evil.example/api/v2",
            "http://user:sec" + at + "127.0.0.1:8123/api/v2",
            "ftp://127.0.0.1:8123/api/v2",
            "http://127.0.0.1:8123/api/v2?leak=1",
        ):
            r = self.run_cli("devices", env_extra={"TAILSCALE_RIG_API": bad})
            self.assertEqual(r.returncode, 2, bad)
            self.assertIn("loopback", r.stderr, bad)
            self.assertNotIn("sec" + at, r.stderr, bad)
        self.assertEqual(self.srv.st["calls"], [])  # type: ignore[attr-defined]

    def test_drift_keeps_owned_offline_machines_counts_machines_and_warns_heirs(self) -> None:
        rig = self.rig
        now = dt_utc(2026, 11, 28)

        def machine(mid: str, host: str, online: bool, expiry: object = None) -> dict[str, object]:
            return {"id": mid, "host": host, "label": host, "online": online, "os": "linux", "expiry": expiry}

        def classes(fleet: dict[str, object], retired: dict[str, object], machines: list[dict[str, object]]):
            rows, _, has_drift = rig.compute_drift(fleet, retired, machines, now)
            return dict(rows), has_drift

        # an asleep machine an unretired row reports by id is renamed away, never owed a delete
        got, drift = classes({"box-a-agent": {"tailnet": {"id": "nA"}}}, {"box-a": {}}, [machine("nA", "box-a", False)])
        self.assertEqual(got["retired, machine offline"], [])
        self.assertEqual(got["retired, renamed away"], ["box-a (an unretired row reports its id; offline)"])
        self.assertFalse(drift)
        # the same machine kept by name: an heir row with no machine of its own
        got, _ = classes({"h-agent": {}}, {"h": {}}, [machine("nH", "h", False)])
        self.assertEqual(got["retired, machine offline"], [])
        self.assertEqual(got["retired, renamed away"], ["h (row h-agent has no machine of its own; offline)"])
        # a builder row still aboard holds it, online or not: kept from delete, and the retire step owed
        for online in (False, True):
            got, drift = classes({"h-codex": {}}, {"h": {}}, [machine("nH", "h", online)])
            self.assertEqual(got["retired, machine offline"], [])
            self.assertEqual(got["retired, a fleet row still aboard"],
                             ["h (row h-codex%s)" % ("" if online else "; offline")])
            self.assertTrue(drift)
        # an online machine an unretired row reports by id is no unclaimed live one
        got, drift = classes({"box-a-agent": {"tailnet": {"id": "nA"}}}, {"box-a": {}}, [machine("nA", "box-a", True)])
        self.assertEqual(got["retired, machine live"], ["box-a"])
        self.assertFalse(drift)
        # a machine two retired rows reach (one by id, one by hostname) is judged once
        got, _ = classes({"x": {}}, {"a": {"tailnet": {"id": "nB"}}, "b": {}},
                         [machine("nX", "x", True), machine("nB", "b", False)])
        self.assertEqual(got["retired, machine offline"], ["b"])
        # an unowned offline machine is still owed its delete
        got, drift = classes({"x": {}}, {"h": {}}, [machine("nX", "x", True), machine("nH", "h", False)])
        self.assertEqual(got["retired, machine offline"], ["h"])
        self.assertTrue(drift)

        # machines, not rows: two rows of one missing machine count once, a lone builder row counts
        got, _ = classes({"laptop": {"tailnet": {"id": "nL"}}, "laptop-codex": {"tailnet": {"id": "nL"}}}, {}, [])
        self.assertEqual(got["fleet, no machine"], ["laptop"])
        got, drift = classes({"x-codex": {}}, {}, [])
        self.assertEqual(got["fleet, no machine"], ["x"])
        self.assertTrue(drift)

        # R14: a fleet machine matched only as a renamed heir still warns of its key
        soon = now + dt.timedelta(days=5)
        got, drift = classes({"box-r-agent": {}}, {"box-r": {}}, [machine("nR", "box-r", True, soon)])
        self.assertEqual(got["key expires within 14 days"], ["box-r"])
        self.assertTrue(drift)

        # a builder row aboard that reports the machine's id is still aboard, never "renamed away"
        got, drift = classes({"h-codex": {"tailnet": {"id": "nH"}}}, {"h": {}}, [machine("nH", "h", True)])
        self.assertEqual(got["retired, renamed away"], [])
        self.assertEqual(got["retired, a fleet row still aboard"], ["h (row h-codex)"])
        self.assertTrue(drift)
        # R6: a builder row with no id takes its base row's, so a renamed base row's builder finds its machine
        got, drift = classes({"box-a-agent": {"tailnet": {"id": "nA"}}, "box-a-agent-codex": {}}, {},
                             [machine("nA", "box-a", True)])
        self.assertEqual(got["fleet, no machine"], [])
        self.assertFalse(drift)

    def test_bad_inputs_and_unreadable_paths_refuse_with_exit_2(self) -> None:
        rig = self.rig
        # R19: a policy path with a query, a fragment or another case is refused before any call
        client = rig.Client("removals", env_file=self.dir / "no-env")
        for path in ("/tailnet/-/acl?details=1", "/tailnet/-/acl#x", "/tailnet/-/ACL"):
            with self.assertRaises(rig.Refused):
                client.request("GET", path, auth=False)
        # an undecodable status file and an out-of-range --now refuse, never a traceback
        bad = self.dir / "bad-status.json"
        bad.write_bytes(b"\xff{}")
        fleet = self.dir / "fleet-min.json"
        fleet.write_text(json.dumps({"rows": {"x": {}}}), encoding="utf-8")
        r = self.run_cli("drift", "--fleet", str(fleet), "--status", str(bad))
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("not UTF-8", r.stderr)
        r = self.run_cli("drift", "--fleet", str(fleet), "--now", "99999999999999999999")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("out of range", r.stderr)
        # a stamp whose offset shifts it past the date range refuses too (exit 2), never a traceback
        r = self.run_cli("drift", "--fleet", str(fleet), "--now", "0001-01-01T00:30:00+01:00")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("out of range", r.stderr)
        edge = json.loads(json.dumps(FIXTURE_STATUS))
        edge["Self"]["KeyExpiry"] = "9999-12-31T23:30:00-01:00"
        hi = self.dir / "edge-status.json"
        hi.write_text(json.dumps(edge), encoding="utf-8")
        r = self.run_cli("drift", "--fleet", str(fleet), "--status", str(hi))
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        # the umbrella scope all is no narrow client: refused, and the refusal says so
        self.assertFalse(rig.scope_covers(("all",), "devices:core"))
        with self.assertRaises(rig.Refused) as ctx:
            rig.require_scope(("all",), "devices:core", "job removals")
        self.assertIn("umbrella scope all", str(ctx.exception))

    def test_dangling_config_folder_link_refuses_never_reads_absent(self) -> None:
        cfg = self.dir / "cfg-dangle"
        cfg.mkdir()
        (cfg / "tailscale-rig").symlink_to(self.dir / "no-such-target")
        r = self.run_cli("check", env_extra={"REGATTA_CONFIG": str(cfg)})
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("dangling link", r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        # a secrets folder that cannot be stat'ed refuses a plain check too (exit 2, no traceback)
        if os.geteuid() != 0:
            cfg2 = self.dir / "cfg-locked"
            sec = cfg2 / "regatta" / "secrets"
            sec.mkdir(parents=True)
            sec.chmod(0o000)
            self.addCleanup(lambda: sec.chmod(0o700))
            r = self.run_cli("check", env_extra={"REGATTA_CONFIG": str(cfg2)})
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertNotIn("Traceback", r.stderr)
        # a secrets path that is a folder refuses a plain check, never reads as absent
        cfg3 = self.dir / "cfg-dirsec"
        (cfg3 / "regatta" / "secrets" / "regatta.env").mkdir(parents=True)
        r = self.run_cli("check", env_extra={"REGATTA_CONFIG": str(cfg3)})
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("not a regular file", r.stderr)
        # a CLI timeout of inf or nan refuses (exit 2), never a traceback
        for bad in ("inf", "nan"):
            r = self.run_cli("self", env_extra={"TAILSCALE_RIG_CLI_TIMEOUT": bad})
            self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
            self.assertIn("positive finite", r.stderr)

    def test_empty_fleet_and_unreadable_config_folder_refuse(self) -> None:
        empty = self.dir / "empty-hosts.json"
        empty.write_text(json.dumps({"rows": {}, "retired": {}, "offline": None}), encoding="utf-8")
        r = self.run_cli("drift", "--fleet", str(empty), "--now", "2026-11-28T08:30:00Z")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("no unretired host row", r.stderr)

        cfg_dir = self.config / "tailscale-rig"
        cfg_dir.mkdir(exist_ok=True)
        (cfg_dir / "protected").write_text("laptop\n", encoding="utf-8")
        self.addCleanup(lambda: (cfg_dir / "protected").unlink() if (cfg_dir / "protected").exists() else None)
        if os.geteuid() != 0:
            cfg_dir.chmod(0o000)
            self.addCleanup(lambda: cfg_dir.chmod(0o700))
            r_dir = self.run_cli("check")
            self.assertEqual(r_dir.returncode, 2, r_dir.stdout)
            self.assertIn("does not read", r_dir.stderr)

    def test_config_dir_follows_common_and_handles_percent_paths(self) -> None:
        pct_cfg = self.dir / "cfg%1"
        pct_cfg.mkdir()
        r = self.run_cli("devices", env_extra={"REGATTA_CONFIG": str(pct_cfg)})
        self.assertEqual(r.returncode, 2)
        self.assertIn(str(pct_cfg / "regatta/secrets/regatta.env"), r.stderr)

        # Go zero-time on Self.KeyExpiry reads as disabled.
        zero_exp = json.loads(json.dumps(FIXTURE_STATUS))
        zero_exp["Self"]["KeyExpiry"] = "0001-01-01T00:00:00Z"
        self.status_path.write_text(json.dumps(zero_exp), encoding="utf-8")
        r_self = self.run_cli("self", "--json")
        self.assertEqual(r_self.returncode, 0, r_self.stderr)
        doc = json.loads(r_self.stdout)
        self.assertIsNone(doc["key_expiry"])
        self.assertTrue(doc["key_expiry_disabled"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
