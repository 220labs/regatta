"""The pools file and GARM's verbs (docs/ci-solid-2026-12-04.md S5): lib/garm.py's rules, and ci-provider's
--garm render, plan, apply, drift and drain against a stub GARM API that keeps GARM v0.2.2's own rules (max 0 and
min-idle above max refused, a pool known by id, tags as objects). GitHub's reads are stand-ins: no gh is run."""
import contextlib
import copy
import http.client
import http.server
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.parse

MOD = Path(__file__).resolve().parents[1]
JWT = "stub-jwt"  # a stand-in


class HttpStream:
    """The socket interface used by the stdlib's HTTP handler and response parser, backed by bytes."""

    def __init__(self, raw):
        self.input = io.BytesIO(raw)
        self.output = io.BytesIO()

    def makefile(self, *args):
        return self.input

    def sendall(self, raw):
        self.output.write(raw)


def http_response(raw):
    response = http.client.HTTPResponse(HttpStream(raw))
    response.begin()
    return response


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def fixture():
    """A whole pools file: synthetic names, the doc's counts (pools.example.json's, with the keys S5 added)."""
    sec = lambda n: {"secret": n}  # noqa: E731
    share = ["self-hosted", "Linux", "linux-share"]
    rented_specs = {"disksize": 50, "disktype": "hyperdisk-balanced", "nic_type": "GVNIC"}
    return {
        "repository": "acct-o/repo-x",
        "share_labels": share,
        "controller": {"url": "http://127.0.0.1:1", "username": "admin", "password": sec("garm/admin"),
                       "jwt_secret": sec("garm/jwt"), "db_passphrase": sec("garm/db"),
                       "job_age_backoff_s": 30, "balancer": "pack", "garm": "v0.2.2"},
        "providers": {
            "incus-fixed": {"kind": "incus", "url": "https://fixed-host.example:8443", "project_name": "ci",
                            "client_certificate": sec("incus/fixed.crt"), "client_key": sec("incus/fixed.key")},
            "incus-slow": {"kind": "incus", "unix_socket_path": "/var/lib/incus/unix.socket", "project_name": "ci"},
            "gcp-a": {"kind": "gcp", "project_id": "proj-a", "zone": "zone-a", "network_id": "net-a",
                      "subnetwork_id": "sub-a", "credentials_file": sec("gcp/a.json"), "external_ip_access": True},
        },
        "flavors": {"ci-3cpu-12g": {"cpus": 3, "ram_gb": 12}, "n4a-standard-2": {"cpus": 2, "ram_gb": 8}},
        "hosts": {
            "fixed-host": {"class": "fixed", "cores": 14, "ram_gb": 24, "runner_need_gb_p90": 0.6,
                           "provider": "incus-fixed"},
            "slow-node": {"class": "slow", "cores": 26, "ram_gb": 64, "provider": "incus-slow"},
            "rent-a": {"class": "rented", "provider": "gcp-a", "quota": {"cpus": 28, "addresses": 7, "instances": 22}},
        },
        "pools": [
            {"name": "fixed", "host": "fixed-host", "priority": 100, "max": 12, "min_idle": 12,
             "flavor": "ci-3cpu-12g", "image": "ci-runner-arm64", "os_arch": "arm64",
             "tags": share + ["linux-heavy"], "arch_tags": ["ARM64"]},
            {"name": "slow", "host": "slow-node", "priority": 50, "max": 3, "min_idle": 0,
             "flavor": "ci-3cpu-12g", "image": "ci-runner-amd64", "os_arch": "amd64",
             "tags": list(share), "arch_tags": ["X64"]},
            {"name": "rent-a", "host": "rent-a", "priority": 10, "max": 7, "min_idle": 0,
             "flavor": "n4a-standard-2", "image": "family/ci-runner-arm64", "os_arch": "arm64",
             "tags": share + ["linux-heavy"], "arch_tags": ["ARM64"], "extra_specs": rented_specs},
        ],
        "outside_garm": [{"prefix": "floor-", "pool": "fixed"}],
    }


class StubGarm:
    """GARM v0.2.2's admin API as far as the verbs use it, its own validation kept."""

    def __init__(self):
        self.pools, self.writes, self.next = {}, [], 1
        self.instances = {}   # explicitly resident allocations: a lowered max or disable does not remove them
        self.repo = {"id": "repo-1", "owner": "acct-o", "name": "repo-x", "pool_balancing_type": "roundrobin"}
        self.controller = {"controller_id": "ctl-1", "minimum_job_age_backoff": 30}
        self.pw = "pw"
        self.providers = None    # {name: kind}: GARM's provider list, as render() described it; None: it does not read
        self.unknown_providers = set()   # providers GARM's running config lacks: a create naming one is refused
        stub = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def answer(self, code, body):
                raw = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def body(self):
                n = int(self.headers.get("Content-Length") or 0)
                return json.loads(self.rfile.read(n) or b"null")

            def route(self, method):
                path = self.path.rstrip("/")
                if path == "/api/v1/auth/login" and method == "POST":
                    b = self.body()
                    if b == {"username": "admin", "password": stub.pw}:
                        return self.answer(200, {"token": JWT})
                    return self.answer(401, {"error": "bad login"})
                if self.headers.get("Authorization") != "Bearer " + JWT:
                    return self.answer(401, {"error": "no token"})
                if path == "/api/v1/repositories" and method == "GET":
                    return self.answer(200, [stub.repo])
                if path == "/api/v1/providers" and stub.providers is not None:   # v0.2.2: params.Provider
                    return self.answer(200, [{"name": n, "type": "external",
                                              "description": kind and "%s provider, from the pools file" % kind}
                                             for n, kind in stub.providers.items()])
                if path == "/api/v1/controller":
                    if method == "PUT":
                        b = self.body()
                        stub.writes.append(("PUT", path, b))
                        stub.controller.update(b)
                    return self.answer(200, stub.controller)
                if path == "/api/v1/repositories/repo-1":
                    b = self.body()
                    stub.writes.append(("PUT", path, b))
                    stub.repo["pool_balancing_type"] = b["pool_balancer_type"]
                    return self.answer(200, stub.repo)
                if path == "/api/v1/repositories/repo-1/pools":
                    if method == "GET":
                        # v0.2.2's list query omits extra_specs (database/sql/pools.go, Omit); only a pool by id has them
                        return self.answer(200, [{k: v for k, v in stub.shown(p).items() if k != "extra_specs"}
                                                 for p in stub.pools.values()])
                    b = self.body()
                    err = stub.refuse(b, create=True)
                    if err:
                        return self.answer(400, {"error": err})
                    stub.writes.append(("POST", path, b))
                    pid = "pool-%d" % stub.next
                    stub.next += 1
                    stub.pools[pid] = dict(b, id=pid)
                    return self.answer(200, stub.shown(stub.pools[pid]))
                m = re.fullmatch(r"/api/v1/pools/([\w-]+)/instances", path)
                if m and method == "GET" and m.group(1) in stub.pools:
                    return self.answer(200, stub.instances.get(m.group(1), []))
                m = re.fullmatch(r"/api/v1/pools/([\w-]+)", path)
                if m and method == "GET" and m.group(1) == getattr(stub, "unreadable", None):
                    return self.answer(404, {"error": "not found"})
                if m and method == "GET" and m.group(1) in stub.pools:
                    return self.answer(200, stub.shown(stub.pools[m.group(1)]))
                if m and method == "PUT" and m.group(1) in stub.pools:
                    b = self.body()
                    merged = dict(stub.pools[m.group(1)], **b)
                    err = stub.refuse(merged, create=False)
                    if err:
                        return self.answer(400, {"error": err})
                    stub.writes.append(("PUT", path, b))
                    stub.pools[m.group(1)] = merged
                    return self.answer(200, stub.shown(merged))
                return self.answer(404, {"error": "no route %s %s" % (method, path)})

            def do_GET(self):
                self.route("GET")

            def do_POST(self):
                self.route("POST")

            def do_PUT(self):
                self.route("PUT")

        self.handler = H
        self.url = "http://garm.example.invalid"

    def urlopen(self, request, timeout=None):
        """Exercise the same HTTP handler over byte streams, without a listening socket or an outside request."""
        if not request.full_url.startswith(self.url + "/"):
            raise AssertionError("unexpected GARM request: %s" % request.full_url)
        body = request.data or b""
        headers = dict(request.header_items())
        headers.update({"Content-Length": str(len(body)), "Connection": "close"})
        head = "%s %s HTTP/1.1\r\n%s\r\n\r\n" % (
            request.get_method(), urllib.parse.urlsplit(request.full_url).path,
            "\r\n".join("%s: %s" % item for item in headers.items()))
        stream = HttpStream(head.encode() + body)
        self.handler(stream, ("127.0.0.1", 0), None)
        response = http_response(stream.output.getvalue())
        if response.status >= 400:
            raise urllib.error.HTTPError(request.full_url, response.status, response.reason, response.headers, response)
        return response

    def refuse(self, b, create):
        if create and b.get("provider_name") in self.unknown_providers:
            return "no such provider %s" % b["provider_name"]
        if create and not b.get("max_runners"):
            return "max_runners cannot be 0"
        if (b.get("min_idle_runners") or 0) > (b.get("max_runners") or 0):
            return "min_idle_runners cannot be larger than max_runners"
        if create and not (b.get("tags") and b.get("flavor") and b.get("image") and b.get("provider_name")):
            return "missing tags, flavor, image or provider"
        return None

    def shown(self, p):
        """A pool as GARM answers it: tags as objects, omitempty fields dropped (enabled false among them)."""
        out = {k: v for k, v in p.items() if v not in (None, "", 0, False, [], {})}
        out["tags"] = [{"id": "t%d" % i, "name": t} for i, t in enumerate(p.get("tags") or ())]
        if "extra_specs" in out:
            out["extra_specs"] = json.loads(json.dumps(out["extra_specs"]))
        return out


class Garm(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory(prefix="garm-")
        cls.T = Path(cls.scratch.name)
        cls.environment = patch.dict(os.environ, {
            "HOME": str(cls.T / "client"), "REGATTA_CONFIG": str(cls.T / "config"),
            "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
        })
        cls.environment.start()
        for marker in ("CLAUDE_UNATTENDED", "REGATTA_UNATTENDED", "AUTOFINISH_CALLER_UNATTENDED", "GARM_JWT"):
            os.environ.pop(marker, None)
        Path(os.environ["HOME"]).mkdir()
        Path(os.environ["REGATTA_CONFIG"]).mkdir()
        sys.path.insert(0, str(MOD.parent / "regatta/tests"))
        import own_config
        own_config.own(str(cls.T), "test_garm.py")
        cls.cp = load("garm_cases", MOD / "bin/ci-provider")
        cls.g = cls.cp.garm

    @classmethod
    def tearDownClass(cls):
        cls.environment.stop()
        cls.scratch.cleanup()

    def setUp(self):
        self.stub = StubGarm()
        transport = patch.object(self.g.urllib.request, "urlopen", self.stub.urlopen)
        transport.start()
        self.addCleanup(transport.stop)
        self.case = Path(tempfile.mkdtemp(dir=self.T))
        self.doc = fixture()
        self.doc["controller"]["url"] = self.stub.url
        self.path = self.case / "ci-pools.json"
        self.save()
        secrets = Path(os.environ["REGATTA_CONFIG"]) / "wharf" / "garm-secrets" / "garm"
        secrets.mkdir(parents=True, exist_ok=True)
        (secrets / "admin").write_text("pw\n", encoding="utf-8")
        self.lane = ["self-hosted", "Linux", "linux-share"]
        self.routing = (["linux-heavy"], [])
        self.queue = []
        self.runners = []
        cp = self.cp
        self.read_ci_blob = cp._read_ci_blob
        self.load_linux_routing = cp.load_linux_routing
        self.garm_main_ref = cp.garm_main_ref
        for name, fn in (("slug", lambda repo: "acct-o/repo-x"),
                         ("garm_main_ref", lambda repo: "origin/main"),   # no fetch; its own cases run it
                         ("overflow_share", lambda s: (list(self.lane), None)),
                         ("variable", lambda s, name, timeout=None: (None, None)),
                         ("load_linux_routing", lambda repo, ref=None, strict=False: self.routing),
                         ("_read_ci_blob", lambda repo, name, ref=None, strict=False, tree_names=None:
                          ("linux-heavy\n", True) if name == "linux-capabilities" else (None, False)),
                         ("overflow_jobs", lambda s: (self.queue, None) if self.queue is not None else (None, "unread")),
                         ("runners_of", lambda s, complete=False: (self.runners, None))):
            p = patch.object(cp, name, fn)
            p.start()
            self.addCleanup(p.stop)

    def save(self, doc=None):
        self.path.write_text(json.dumps(doc or self.doc), encoding="utf-8")

    def run_cp(self, verb, pool=None, dry=False, repo=None):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = self.cp.garm_cmd(str(repo or MOD), verb, str(self.path), str(self.case / "render"), pool, dry)
            except self.cp.Unreadable as e:
                rc, _ = 3, err.write(str(e))
            except self.cp.Refusal as e:
                rc, _ = 2, err.write(str(e))
        return rc, out.getvalue(), err.getvalue()

    # ---- the file and its checks ----

    def test_fixture_reads_and_passes(self):
        self.assertEqual(self.g.validate(self.doc), [])
        self.assertEqual(self.g.checks(self.doc, routed=[self.lane + ["linux-heavy"], self.lane], caps=["linux-heavy"],
                                       pins={"garm": {"version": "v0.2.2"}}), [])

    def test_a_secret_written_as_a_value_is_refused(self):
        self.doc["providers"]["gcp-a"]["credentials_file"] = "/a/key.json"
        self.doc["controller"]["password"] = "plain"
        got = self.g.validate(self.doc)
        self.assertTrue(any("gcp-a.credentials_file" in x for x in got), got)
        self.assertTrue(any("controller.password" in x for x in got), got)

    def test_unknown_or_missing_keys(self):
        del self.doc["pools"][0]["os_arch"]
        self.doc["pools"][1]["max"] = 0
        self.doc["providers"]["incus-slow"]["image_remotes"] = {}
        got = "\n".join(self.g.validate(self.doc))
        self.assertIn("pool fixed.os_arch", got)
        self.assertIn("max: 1 or more", got)
        self.assertIn("incus-slow.image_remotes: not a field", got)

    def test_r6_cores(self):
        self.doc["pools"][0]["max"] = 15
        got = self.g.checks(self.doc)
        self.assertTrue(any("15 runner units exceed its 14 physical core" in x for x in got), got)

    def test_r6_memory_measured_then_limits(self):
        self.assertEqual(self.g.checks(self.doc), [])
        del self.doc["hosts"]["fixed-host"]["runner_need_gb_p90"]   # unmeasured: 12 × 12 GiB limits against 22
        got = self.g.checks(self.doc)
        self.assertTrue(any("R6 limit on fixed-host" in x and "exceeds RAM less 2 GB" in x and "(limit)" in x
                            for x in got), got)

    def test_r6_unread_ram_refuses(self):
        self.doc["hosts"]["slow-node"]["ram_gb"] = None
        got = self.g.checks(self.doc)
        self.assertTrue(any("RAM size unreadable" in x for x in got), got)

    def test_r6_sums_the_pools_of_one_host(self):
        extra = copy.deepcopy(self.doc["pools"][0])
        extra.update(name="fixed-b", max=3, min_idle=0)
        self.doc["pools"].append(extra)
        got = self.g.checks(self.doc)
        self.assertTrue(any("15 runner units exceed its 14" in x for x in got), got)

    def test_quota_rows(self):
        self.doc["pools"][2]["max"] = 8
        got = "\n".join(self.g.checks(self.doc))
        self.assertIn("8 VMs at max, each an external address, past its quota row of 7", got)
        self.doc["pools"][2]["flavor"] = "ci-3cpu-12g"
        self.doc["pools"][2]["max"] = 10
        self.doc["hosts"]["rent-a"]["quota"]["addresses"] = 30
        got = "\n".join(self.g.checks(self.doc))
        self.assertIn("30 vCPUs at max, past its quota row of 28", got)
        self.doc["hosts"]["rent-a"]["quota"]["instances"] = 9
        self.assertIn("past its quota row of 9 instances", "\n".join(self.g.checks(self.doc)))

    def test_min_idle_off_a_fixed_host(self):
        self.doc["pools"][2]["min_idle"] = 1
        self.doc["pools"][1]["min_idle"] = 2
        got = self.g.checks(self.doc)
        self.assertEqual(sum("off a fixed host" in x for x in got), 2, got)

    def test_tags_name_a_host_or_lack_the_share(self):
        self.doc["pools"][1]["tags"] = ["self-hosted", "Linux", "slow-node"]
        got = "\n".join(self.g.checks(self.doc))
        self.assertIn("lack the share's linux-share", got)
        self.assertIn("a tag names a host (slow-node)", got)

    def test_r2_a_routed_capability_needs_a_fixed_carrier(self):
        routed = [self.lane + ["linux-heavy"], self.lane]
        self.doc["pools"][0]["tags"] = list(self.lane)   # the fixed pool drops linux-heavy; rent-a still has it
        got = self.g.checks(self.doc, routed=routed, caps=["linux-heavy"])
        self.assertTrue(any("has no fixed carrier: only rent-a" in x for x in got), got)
        self.doc["pools"][2]["enabled"] = False
        got = self.g.checks(self.doc, routed=routed, caps=["linux-heavy"])
        self.assertTrue(any("R2: no enabled pool carries" in x for x in got), got)

    def test_r2_not_judged_with_every_pool_disabled(self):
        for pl in self.doc["pools"]:
            pl["enabled"] = False
        self.assertEqual(self.g.checks(self.doc, routed=[["x-none"]], caps=["linux-heavy"]), [])

    def test_controller_version_held_to_the_pin(self):
        got = self.g.checks(self.doc, pins={"garm": {"version": "v0.2.3"}})
        self.assertTrue(any("tools.json pins v0.2.3" in x for x in got), got)

    def test_tools_json_pins(self):
        pins = json.loads((MOD / "settings/tools.json").read_text())["garm"]
        self.assertEqual(pins["garm"]["version"], fixture()["controller"]["garm"])
        for tool in ("garm", "garm-provider-incus", "garm-provider-gcp"):
            t = pins[tool]
            self.assertEqual(sorted(t["assets"]), ["linux-arm64", "linux-x86_64"])
            for a in t["assets"].values():
                self.assertRegex(a["sha256"], r"^[0-9a-f]{64}$")
                self.assertTrue(a["url"].startswith("https://github.com/cloudbase/%s/releases/download/%s/"
                                                    % (tool, t["version"])), a["url"])
        tools = json.loads((MOD / "settings/tools.json").read_text())["tools"]
        self.assertNotIn("garm", tools)   # never a quality fetch

    # ---- render ----

    def test_render_writes_references_never_values(self):
        rc, out, err = self.run_cp("render")
        self.assertEqual(rc, 0, err)
        root = self.case / "render" / "garm"
        conf = (root / "config.toml").read_text()
        for name in ("garm/jwt", "garm/db"):
            self.assertIn(" = %s\n" % json.dumps(self.g.secret_mark(name)), conf)
        self.assertIn('provider_executable = "/opt/garm/providers.d/garm-provider-gcp"', conf)
        gcp = (root / "providers.d" / "gcp-a.toml").read_text()
        self.assertIn('credentials_file = "/etc/garm/secrets/gcp/a.json"', gcp)
        self.assertIn('project_id = "proj-a"', gcp)
        rows = (root / "secrets.txt").read_text().splitlines()
        self.assertEqual(sorted(r.split("\t")[0] for r in rows),
                         ["garm/db", "garm/jwt", "gcp/a.json", "incus/fixed.crt", "incus/fixed.key"])
        self.assertNotIn("pw", conf + gcp)
        self.assertIn("secrets by reference", out)

    # ---- plan and apply against the stub ----

    def test_apply_creates_then_a_plan_changes_nothing(self):
        rc, out, err = self.run_cp("plan")
        self.assertEqual(rc, 0, err)
        self.assertEqual(out.count("create "), 3, out)
        self.assertIn("balancer acct-o/repo-x", out)
        self.assertEqual(self.stub.writes, [])
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 0, err + out)
        self.assertIn("GARM's pools are the file's", out)
        self.assertEqual(sum(1 for w in self.stub.writes if w[0] == "POST"), 3)
        fixed = next(p for p in self.stub.pools.values() if p["runner_prefix"] == "fixed")
        self.assertEqual((fixed["max_runners"], fixed["min_idle_runners"], fixed["priority"]), (12, 12, 100))
        self.assertEqual(fixed["tags"], ["self-hosted", "Linux", "linux-share", "linux-heavy", "ARM64"])
        self.assertEqual(self.stub.repo["pool_balancing_type"], "pack")
        n = len(self.stub.writes)
        rc, out, err = self.run_cp("plan")
        self.assertEqual(rc, 0, err)
        self.assertIn("nothing to write", out)
        rc, out, err = self.run_cp("apply")
        self.assertEqual((rc, len(self.stub.writes)), (0, n), out + err)

    def test_a_pool_unreadable_by_id_writes_nothing(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        n = len(self.stub.writes)
        self.stub.unreadable = next(p["id"] for p in self.stub.pools.values() if p.get("extra_specs"))
        for verb in ("plan", "apply"):
            rc, out, err = self.run_cp(verb)
            self.assertEqual(rc, 3, verb + out + err)
            self.assertIn(self.stub.unreadable, err)
        self.assertEqual(len(self.stub.writes), n)

    def test_an_edit_is_one_update_and_an_extra_pool_disabled(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.stub.pools["pool-99"] = {"id": "pool-99", "runner_prefix": "old", "provider_name": "incus-fixed",
                                      "max_runners": 2, "enabled": True, "tags": ["self-hosted"]}
        self.doc["pools"][1]["priority"] = 60
        self.doc["pools"][1]["tags"] = ["Self-Hosted", "linux", "LINUX-SHARE"]   # case alone: no change
        self.save()
        rc, out, err = self.run_cp("plan")
        self.assertIn("update   slow", out)
        self.assertIn('priority 50 → 60', out)
        self.assertNotIn("tags", out.split("update   slow")[1].splitlines()[0])
        self.assertIn("disable  old (pool-99)", out)
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 0, err + out)
        self.assertFalse(self.stub.pools["pool-99"].get("enabled"))
        self.assertIn("pool-99", self.stub.pools)   # disabled, never deleted

    def test_apply_refuses_before_any_write(self):
        self.doc["pools"][0]["max"] = 15
        self.save()
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 2, out)
        self.assertIn("refused, nothing written", out)
        self.assertEqual(self.stub.writes, [])

    def test_apply_refuses_r2_from_the_share_routing(self):
        self.doc["pools"][0]["tags"] = list(self.lane)
        self.doc["pools"][2]["enabled"] = False
        self.save()
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 2)
        self.assertIn("R2: no enabled pool carries", out)
        self.routing = None   # linux-fast.json off: the bare lane alone, which the slow pool carries
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 0, out + err)

    def test_apply_with_every_pool_disabled(self):
        for pl in self.doc["pools"]:
            pl["enabled"] = False
        self.save()
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("every pool is disabled", out)
        self.assertTrue(all(not p.get("enabled") for p in self.stub.pools.values()))

    def test_apply_refuses_an_unattended_caller_and_a_moved_provider(self):
        with patch.dict(os.environ, {"CLAUDE_UNATTENDED": "1"}):
            rc, out, err = self.run_cp("apply")
            self.assertEqual(rc, 2)
            self.assertIn("unattended caller", err)
            self.assertEqual(self.run_cp("apply", dry=True)[0], 0)
        self.assertEqual(self.stub.writes, [])
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.doc["providers"]["incus-next"] = dict(self.doc["providers"]["incus-slow"])
        self.doc["hosts"]["slow-node"]["provider"] = "incus-next"
        self.save()
        self.assertEqual(self.g.validate(self.doc), [])   # isolate provider movement from duplicate-host refusal
        n = len(self.stub.writes)
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 2)
        self.assertIn("its provider moves incus-slow → incus-next", out)
        self.assertEqual(self.stub.writes[n:], [])

    def test_a_login_that_fails_is_unread(self):
        self.stub.pw = "other"
        rc, out, err = self.run_cp("plan")
        self.assertEqual(rc, 3)
        self.assertIn("HTTP 401", err)

    # ---- drift ----

    def runner(self, name, labels, status="online"):
        return {"name": name, "status": status, "labels": [{"name": x, "type": "custom"} for x in labels]}

    def test_drift(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        fixed = next(p for p in self.stub.pools.values() if p["runner_prefix"] == "fixed")
        tags = fixed["tags"]
        self.runners = [self.runner("fixed-a1", tags + ["runner-pool-id=%s" % fixed["id"], "runner-controller-id=ctl-1"]),
                        self.runner("floor-1", tags, status="offline"),
                        self.runner("ctl-runner", ["self-hosted", "Linux", "control"])]
        rc, out, err = self.run_cp("drift")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("none", out)
        self.runners += [self.runner("fixed-a2", ["self-hosted", "Linux", "linux-share", "runner-pool-id=%s" % fixed["id"]]),
                         self.runner("stray-1", ["self-hosted", "Linux", "linux-share", "X64"]),
                         self.runner("floor-2", ["self-hosted", "Linux"]),
                         self.runner("gone-1", ["runner-pool-id=pool-77"])]
        rc, out, err = self.run_cp("drift")
        self.assertEqual(rc, 4)
        self.assertIn("runner fixed-a2 (pool fixed): labels", out)
        self.assertIn("runner stray-1: carries the share's labels outside GARM", out)
        self.assertIn("runner floor-2 (kept outside GARM, as pool fixed)", out)
        self.assertIn("GARM's pool pool-77, which GARM no longer lists", out)

    def test_drift_reads_garm_against_the_file(self):
        rc, out, err = self.run_cp("drift")
        self.assertEqual(rc, 4)
        self.assertIn("create   fixed", out)

    def test_drift_uses_actual_routing_despite_extra_declared_share_labels(self):
        for extra in ([], ["garm"]):
            self.doc["share_labels"] = self.lane + extra
            for pl in self.doc["pools"]:
                pl["tags"] = [tag for tag in pl["tags"] if tag != "garm"] + extra
            self.save()
            routed, caps = self.cp.garm_routed(str(MOD), self.doc["repository"])
            self.assertEqual(routed, [self.lane + ["linux-heavy"], self.lane])
            self.assertEqual(self.g.validate(self.doc), [])
            self.assertEqual(self.g.checks(self.doc, routed=routed, caps=caps), [])
            self.assertEqual(self.run_cp("apply")[0], 0)
            pools = list(self.stub.pools.values())
            for labels in (self.lane, self.lane + ["linux-heavy"]):
                with self.subTest(extra=extra, labels=labels):
                    self.runners = [self.runner("stray-1", labels)]
                    drift = self.g.runner_drift(self.doc, pools, self.runners, routed=routed)
                    self.assertEqual(len(drift), 1)
                    self.assertIn("runner stray-1: carries the share's labels outside GARM", drift[0])
                    rc, out, err = self.run_cp("drift")
                    self.assertEqual(rc, 4, out + err)
                    self.assertIn(drift[0], out)
            self.runners = [self.runner("ctl-runner", ["self-hosted", "Linux", "control"])]
            self.assertEqual(self.run_cp("drift")[0], 0)
            # A hosted share asks no self-hosted runner; declared labels alone do not imply drift.
            self.assertEqual(self.g.runner_drift(self.doc, pools, [self.runner("stray-1", self.lane)],
                                                 routed=[]), [])

    def test_drift_refuses_unread_routing_instead_of_reporting_none(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        with patch.object(self.cp, "overflow_share", return_value=(None, "lane unread")):
            rc, out, err = self.run_cp("drift")
        self.assertEqual(rc, 3, out + err)
        self.assertIn("lane unread", err)
        self.assertNotIn("none", out)

    def routing_repo(self):
        """A real base with routing off, and a checkout that enables linux-heavy."""
        repo = self.case / "routing"
        ci = repo / ".github" / "ci"
        ci.mkdir(parents=True)
        policy = {"enabled": False, "suites": ["wharf"], "labels": ["linux-heavy"], "rest_labels": []}
        (ci / "linux-fast.json").write_text(json.dumps(policy))
        (ci / "linux-capabilities").write_text("linux-heavy\n")
        (ci / "linux-ids").write_text("wharf\n")
        for args in (["init", "-q", "-b", "main"], ["add", "."],
                     ["-c", "user.name=Suite", "-c", "user.email=suite@example.invalid", "-c",
                      "core.hooksPath=/dev/null", "commit", "-qm", "base routing"],
                     ["update-ref", "refs/remotes/origin/main", "HEAD"]):
            self.cp.subprocess.run(["git", "-C", str(repo)] + args, check=True,
                                   stdin=self.cp.subprocess.DEVNULL, capture_output=True)
        policy["enabled"] = True
        (ci / "linux-fast.json").write_text(json.dumps(policy))
        return repo

    def test_unread_checkout_routing_stops_apply_and_drift(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.doc["pools"][0]["tags"] = list(self.lane)   # rent alone carries linux-heavy
        self.pool("fixed")["tags"] = self.g.tags_of(self.doc["pools"][0])
        self.save()
        repo = self.routing_repo()
        reader = open
        n = len(self.stub.writes)
        with patch.object(self.cp, "_read_ci_blob", self.read_ci_blob), \
                patch.object(self.cp, "load_linux_routing", self.load_linux_routing):
            rc, out, err = self.run_cp("apply", dry=True, repo=repo)
            self.assertEqual(rc, 2, out + err)
            self.assertIn("has no fixed carrier", out)
            self.assertEqual(self.run_cp("drift", repo=repo)[0], 0)   # matching API state
            for name in ("linux-fast.json", "linux-capabilities"):
                target = repo / ".github" / "ci" / name

                def denied(path, *args, _target=target, **kwargs):
                    if str(path) == str(_target):
                        raise PermissionError(13, "fixture unread", str(path))
                    return reader(path, *args, **kwargs)

                with patch("builtins.open", side_effect=denied):
                    for verb, dry in (("apply", True), ("apply", False), ("drift", False)):
                        with self.subTest(name=name, verb=verb, dry=dry):
                            rc, out, err = self.run_cp(verb, dry=dry, repo=repo)
                            self.assertEqual(rc, 3, out + err)
                            self.assertIn(name, err)
                            self.assertNotIn("GARM drift", out)
                            self.assertEqual(self.stub.writes[n:], [])

    def test_undecodable_checkout_capabilities_stop_apply_and_drift(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        repo = self.routing_repo()
        (repo / ".github" / "ci" / "linux-capabilities").write_bytes(b"linux-heavy\xff\n")
        n = len(self.stub.writes)
        with patch.object(self.cp, "_read_ci_blob", self.read_ci_blob), \
                patch.object(self.cp, "load_linux_routing", self.load_linux_routing):
            for verb, dry in (("apply", True), ("apply", False), ("drift", False)):
                with self.subTest(verb=verb, dry=dry):
                    rc, out, err = self.run_cp(verb, dry=dry, repo=repo)
                    self.assertEqual(rc, 3, out + err)
                    self.assertIn("linux-capabilities", err)
                    self.assertEqual(self.stub.writes[n:], [])

    def test_a_misspelled_pool_key_is_refused_a_note_is_not(self):
        self.doc["pools"][0]["enable"] = False   # pools[0] is the fixed pool
        self.doc["pools"][0]["_why"] = "the owner's note"
        problems = self.g.validate(self.doc)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("pool fixed.enable: not a pool field", problems[0])

    # ---- drain ----

    def test_drain_is_not_blocked_by_a_refusal_elsewhere_in_the_file(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.doc["controller"]["garm"] = "v0.2.1"   # apply refuses this pin; a drain's lowered max cannot cause it
        self.save()
        self.assertEqual(self.run_cp("apply", dry=True)[0], 2)
        with patch.object(self.cp, "garm_main_ref", side_effect=self.cp.Unreadable("origin unreached")):
            rc, out, err = self.run_cp("drain", "fixed")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(json.loads(self.path.read_text())["pools"][0]["max"], 6)
        fixed = next(p for p in self.stub.pools.values() if p["runner_prefix"] == "fixed")
        self.assertEqual(fixed["max_runners"], 6)

    def test_drain_halves_and_r20_holds_beside_a_queue(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.queue = [{"id": 1, "labels": self.lane + ["linux-heavy"]}]
        rc, out, err = self.run_cp("drain", "fixed")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("max 12 → 6, min_idle 12 → 6", out)
        doc = json.loads(self.path.read_text())
        self.assertEqual((doc["pools"][0]["max"], doc["pools"][0]["drained_from"]), (6, 12))
        self.assertEqual(len(list(self.case.glob("ci-pools.json.bak-*"))), 1)
        fixed = next(p for p in self.stub.pools.values() if p["runner_prefix"] == "fixed")
        self.assertEqual((fixed["max_runners"], fixed["min_idle_runners"]), (6, 6))
        self.assertEqual(self.stub.writes[-1][2], {"max_runners": 6, "min_idle_runners": 6})   # no label taken off
        n = len(self.stub.writes)
        rc, out, err = self.run_cp("drain", "fixed")
        self.assertEqual(rc, 2)
        self.assertIn("R20: pool fixed is fixed and 1 share job is queued: max 6 → 3", err)
        self.assertEqual(len(self.stub.writes), n)
        self.queue = None
        rc, out, err = self.run_cp("drain", "fixed")
        self.assertEqual(rc, 2)
        self.assertIn("could not be read", err)
        self.queue = [{"id": 2, "labels": ["self-hosted", "macOS"]}]   # not the share's
        rc, out, err = self.run_cp("drain", "fixed")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(json.loads(self.path.read_text())["pools"][0]["max"], 3)

    def test_drain_off_a_fixed_host_and_at_one(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.queue = [{"id": 1, "labels": list(self.lane)}]
        self.assertEqual(self.run_cp("drain", "slow")[0], 0)
        rc, out, err = self.run_cp("drain", "slow")
        self.assertEqual(rc, 2)
        self.assertIn("at max 1, GARM's least", err)
        self.assertEqual(self.run_cp("drain", "nope")[0], 2)
        rc, out, err = self.run_cp("drain", "rent-a", dry=True)
        self.assertEqual(rc, 0)
        self.assertIn("max 7 → 3", out)
        self.assertEqual(json.loads(self.path.read_text())["pools"][2]["max"], 7)


    # ---- the build review's cases (round 1) ----

    def test_drain_starts_again_from_a_max_raised_by_hand(self):
        self.doc["pools"][0].update(max=12, min_idle=12, drained_from=6)   # drained, then raised by a file edit
        row, why = self.g.drain_target(self.doc, "fixed", 5)
        self.assertEqual((row["max"], row["drained_from"]), (6, 12), why)
        self.doc["pools"][0].update(max=6, drained_from=12)
        row, why = self.g.drain_target(self.doc, "fixed", 5)
        self.assertIsNone(row)
        self.assertIn("more than half its 12", why)
        self.doc["pools"][0].update(max=24, min_idle=12, drained_from=12)
        self.assertEqual(self.g.drain_target(self.doc, "fixed", 5)[0]["max"], 12)
        self.doc["pools"][0].update(max=12, drained_from=24)
        self.assertIsNone(self.g.drain_target(self.doc, "fixed", 5)[0])

    def test_two_drains_in_one_second_keep_both_backups(self):
        now = __import__("datetime").datetime(2026, 12, 8, 10, 0, 0)
        row = dict(self.doc["pools"][0], max=6, min_idle=6, drained_from=12)
        first = self.g.write_pool(str(self.path), self.doc, row, now=now)
        second = self.g.write_pool(str(self.path), json.loads(self.path.read_text()), dict(row, max=3), now=now)
        self.assertNotEqual(first, second)
        self.assertEqual(json.loads(Path(first).read_text())["pools"][0]["max"], 12)
        self.assertEqual(json.loads(Path(second).read_text())["pools"][0]["max"], 6)

    def test_drift_refuses_another_repository(self):
        self.doc["repository"] = "acct-o/repo-y"
        self.save()
        self.stub.pw = "other"
        rc, out, err = self.run_cp("drift")
        self.assertEqual(rc, 2)
        self.assertIn("nothing judged", err)

    def test_main_says_unread_as_3(self):
        self.stub.pw = "other"
        for argv in (["--garm", "drift"], ["--garm", "plan"]):
            err = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                rc = self.cp.main([str(MOD)] + argv + ["--pools", str(self.path)])
            self.assertEqual(rc, 3, argv)
            self.assertIn("HTTP 401", err.getvalue())
        before = self.path.read_bytes()
        rc, out, err = self.run_cp("drain", "slow")   # preflight unread: no file change
        self.assertEqual(rc, 3, out + err)
        self.assertEqual(self.path.read_bytes(), before)

    def test_r2_unread_when_git_fails(self):
        def boom(*a, **k):
            raise self.cp.subprocess.TimeoutExpired("git", 15)
        with patch.object(self.cp.subprocess, "run", boom), \
                patch.object(self.cp, "garm_main_ref", self.garm_main_ref):
            rc, out, err = self.run_cp("plan")
        self.assertEqual(rc, 3)
        self.assertIn("R2 needs origin's main", err)

    def test_incus_renders_containers_unless_told(self):
        self.assertEqual(self.run_cp("render")[0], 0)
        fixed = (self.case / "render" / "garm" / "providers.d" / "incus-fixed.toml").read_text()
        self.assertIn('instance_type = "container"', fixed)
        self.doc["providers"]["incus-slow"]["instance_type"] = "vm"
        self.assertTrue(any("incus-slow.instance_type" in x for x in self.g.validate(self.doc)))

    def test_a_canary_pool_carries_no_share_job(self):
        for pl in self.doc["pools"]:
            pl["enabled"] = False
        self.doc["pools"].append({"name": "canary", "host": "fixed-host", "priority": 1, "max": 2, "min_idle": 0,
                                  "flavor": "ci-3cpu-12g", "image": "ci-runner-arm64", "os_arch": "arm64",
                                  "tags": ["self-hosted", "Linux", "garm-canary"], "canary": True})
        self.assertEqual(self.g.validate(self.doc), [])
        routed = [self.lane + ["linux-heavy"], self.lane]
        self.assertEqual(self.g.checks(self.doc, routed=routed, caps=["linux-heavy"]), [])
        self.doc["pools"][-1]["tags"] = list(self.lane)
        got = self.g.checks(self.doc, routed=routed, caps=["linux-heavy"])
        self.assertTrue(any("a canary carrying the share's labels" in x for x in got), got)
        self.doc["pools"][-1]["canary"] = "yes"
        self.assertTrue(any("canary: true or false" in x for x in self.g.validate(self.doc)))

    def test_an_absent_backoff_reads_as_0(self):
        del self.stub.controller["minimum_job_age_backoff"]
        rc, out, err = self.run_cp("plan")
        self.assertEqual(rc, 0, err)
        self.assertIn("minimum_job_age_backoff 0 → 30", out)

    def test_drift_leaves_githubs_own_labels_aside(self):
        self.doc["pools"][0]["arch_tags"] = []   # S9 move 7: no architecture tag
        self.save()
        self.assertEqual(self.run_cp("apply")[0], 0)
        floor = [{"name": x, "type": "read-only"} for x in ("self-hosted", "Linux", "ARM64")] + \
                [{"name": x, "type": "custom"} for x in ("linux-share", "linux-heavy")]
        self.runners = [{"name": "floor-1", "status": "online", "labels": floor}]
        rc, out, err = self.run_cp("drift")
        self.assertEqual(rc, 0, out + err)

    def test_controller_and_provider_types(self):
        rel = "etc/garm"   # a relative folder (a short name: the publish gate reads a long value as a key's)
        self.doc["controller"].update(port="9997", secrets_dir=rel, bind=7)
        self.doc["providers"]["gcp-a"]["external_ip_access"] = "false"
        got = self.g.validate(self.doc)
        for want in ("controller.port", "controller.secrets_dir", "controller.bind", "gcp-a.external_ip_access"):
            self.assertTrue(any(want in x for x in got), (want, got))


    # ---- the build review's cases (round 2) ----

    def test_a_drain_of_a_pool_named_controller_writes_no_setting(self):
        self.doc["pools"][1]["name"] = "controller"
        self.save()
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.stub.writes.clear()
        self.stub.controller["minimum_job_age_backoff"] = 10
        rc, out, err = self.run_cp("drain", "controller")
        self.assertEqual(rc, 0, out + err)
        self.assertFalse([w for w in self.stub.writes if w[1] == "/api/v1/controller"], self.stub.writes)

    def test_apply_writes_what_adds_carriage_first(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.doc["providers"]["incus-new"] = dict(self.doc["providers"]["incus-fixed"],
                                                   url="https://fixed-new.example:8443")
        self.doc["hosts"]["fixed-2"] = dict(self.doc["hosts"]["fixed-host"], provider="incus-new")
        self.doc["pools"][0]["enabled"] = False
        self.doc["pools"].append(dict(self.doc["pools"][0], name="fixed-b", host="fixed-2", enabled=True))
        self.save()
        self.stub.unknown_providers.add("incus-new")
        n = len(self.stub.writes)
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 2)
        self.assertIn("no such provider", err)
        self.assertEqual(self.stub.writes[n:], [])   # the old pool still carries: its disable never went out
        self.assertTrue(next(p for p in self.stub.pools.values() if p["runner_prefix"] == "fixed")["enabled"])

    def test_a_drain_refuses_a_file_changed_since_it_was_read(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        path = self.path

        def edit_meanwhile(s):
            doc = json.loads(path.read_text())
            doc["pools"][1]["max"] = 1
            path.write_text(json.dumps(doc))
            return [], None
        with patch.object(self.cp, "overflow_jobs", edit_meanwhile):
            rc, out, err = self.run_cp("drain", "fixed")
        self.assertEqual(rc, 2)
        self.assertIn("changed since it was read", err)
        doc = json.loads(path.read_text())
        self.assertEqual((doc["pools"][0]["max"], doc["pools"][1]["max"]), (12, 1))
        self.assertEqual(list(self.case.glob("ci-pools.json.*")), [])

    def test_r2_unread_when_mains_files_do_not_read(self):
        def failed(repo, name, ref=None, strict=False, tree_names=None):
            if ref is not None:
                raise self.cp.Refusal("could not read %s's .github/ci/ (simulated): nothing written" % ref)
            return ("linux-heavy\n", True) if name == "linux-capabilities" else (None, False)
        with patch.object(self.cp, "_read_ci_blob", failed), \
                patch.object(self.cp.subprocess, "run", lambda *a, **k: type("R", (), {"returncode": 0})()):
            rc, out, err = self.run_cp("plan")
        self.assertEqual(rc, 3, out + err)
        self.assertIn("R2: could not read", err)

    def test_an_answer_cut_short_is_an_api_error(self):
        raw = b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\n[1,2,3]"
        api = self.g.Api(self.stub.url, JWT)
        with patch.object(self.g.urllib.request, "urlopen", lambda *a, **k: http_response(raw)), \
                self.assertRaises(self.g.ApiError):
            api.call("GET", "/controller")

    def test_r20_counts_the_jobs_the_pool_would_take(self):
        self.doc["share_labels"] = self.doc["share_labels"] + ["garm"]
        for pl in self.doc["pools"]:
            pl["tags"] = pl["tags"] + ["garm"]
        self.doc["pools"][0].update(max=6, min_idle=6, drained_from=12)
        self.save()
        self.queue = [{"id": 1, "labels": self.lane + ["linux-heavy"]}]   # the lane asks no "garm"
        rc, out, err = self.run_cp("drain", "fixed")
        self.assertEqual(rc, 2)
        self.assertIn("R20: pool fixed is fixed and 1 share job is queued", err)

    def test_r6_sums_each_pools_own_size(self):
        h = self.doc["hosts"]["slow-node"]
        h["ram_gb"] = 40
        self.doc["flavors"]["small-1g"] = {"cpus": 1, "ram_gb": 1}
        self.doc["pools"][1].update(max=2)
        self.doc["pools"].append(dict(self.doc["pools"][1], name="slow-small", flavor="small-1g", max=10))
        self.assertEqual([x for x in self.g.checks(self.doc) if "R6" in x], [])   # 24 + 10 of 38 GB
        self.doc["pools"][-1]["max"] = 15   # 24 + 15 > 38
        self.assertTrue(any("R6 limit on slow-node" in x for x in self.g.checks(self.doc)))

    def test_a_number_that_is_not_finite_is_refused(self):
        self.doc["flavors"]["ci-3cpu-12g"]["ram_gb"] = float("inf")
        self.assertTrue(self.g.validate(self.doc))

    # ---- confirmed landing findings: transitions, drains and label types ----

    def pool(self, name):
        return next(p for p in self.stub.pools.values() if p["runner_prefix"] == name)

    def rename(self, index):
        name = self.doc["pools"][index]["name"]
        self.doc["pools"][index]["name"] = name + "-new"
        for kept in self.doc.get("outside_garm", []):
            if kept["pool"] == name:
                kept["pool"] = name + "-new"
        self.save()

    def residents(self, pool, count):
        self.stub.instances[pool["id"]] = [{"id": "resident-%d" % i, "status": "running"} for i in range(count)]

    def test_rename_cannot_allocate_beside_an_enabled_old_pool(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.rename(0)
        self.assertEqual(self.g.validate(self.doc), [])
        self.assertEqual(self.g.checks(self.doc, routed=[self.lane + ["linux-heavy"]], caps=["linux-heavy"]), [])
        before = list(self.stub.writes)
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("transition: R6 limit on fixed-host", out)
        self.assertIn("24 runner units exceed its 14", out)
        self.assertEqual(self.stub.writes, before)
        self.assertTrue(self.pool("fixed")["enabled"])

    def test_disabled_old_pool_counts_residents_until_they_leave(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        old = self.pool("fixed")
        old["enabled"] = False
        self.residents(old, 12)
        self.rename(0)
        before = list(self.stub.writes)
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("wait for sufficient runners to leave", out)
        self.assertEqual(self.stub.writes, before)
        self.residents(old, 2)   # 2 residents + 12 new on 14 cores: now room
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.pool("fixed-new")["max_runners"], 12)
        self.assertFalse(old["enabled"])

    def test_lowered_max_does_not_release_resident_capacity(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        old = self.pool("fixed")
        old.update(max_runners=6, min_idle_runners=6)
        self.residents(old, 12)
        self.doc["pools"][0].update(max=6, min_idle=6)
        self.doc["pools"].append(dict(self.doc["pools"][0], name="fixed-new"))
        self.save()
        before = list(self.stub.writes)
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("18 runner units exceed its 14", out)
        self.assertEqual(self.stub.writes, before)
        self.residents(old, 8)
        self.assertEqual(self.run_cp("apply")[0], 0)

    def test_transition_counts_old_memory_limits_and_rented_quotas(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.rename(1)
        before = list(self.stub.writes)
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("exceeds RAM less 2 GB", out)
        self.assertEqual(self.stub.writes, before)
        self.pool("slow")["enabled"] = False
        self.residents(self.pool("slow"), 2)   # 2 old + 3 new, 12 GB each, within 62 GB
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.rename(2)
        before = list(self.stub.writes)
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("past its quota row of 7", out)
        self.assertEqual(self.stub.writes, before)
        self.pool("rent-a")["enabled"] = False
        self.residents(self.pool("rent-a"), 1)
        self.assertEqual(self.run_cp("apply")[0], 2)
        self.residents(self.pool("rent-a"), 0)
        self.assertEqual(self.run_cp("apply")[0], 0)

    def test_unread_instance_list_never_counts_as_empty(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.doc["pools"][0].update(max=13)
        self.save()
        before = list(self.stub.writes)
        self.stub.instances[self.pool("fixed")["id"]] = None
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 3, out + err)
        self.assertIn("instances for pool", err)
        self.assertEqual(self.stub.writes, before)

    def test_tag_removal_waits_for_replacement_even_in_a_mixed_update(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.doc["providers"]["incus-new"] = dict(self.doc["providers"]["incus-fixed"],
                                                   url="https://fixed-new.example:8443")
        self.doc["hosts"]["fixed-2"] = dict(self.doc["hosts"]["fixed-host"], provider="incus-new")
        self.doc["pools"].append(dict(self.doc["pools"][0], name="fixed-new", host="fixed-2"))
        fixed = self.doc["pools"][0]
        fixed["tags"] = self.lane + ["new-route"]
        fixed.update(max=13, min_idle=13)
        self.save()
        self.stub.unknown_providers.add("incus-new")
        n = len(self.stub.writes)
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("no such provider", err)
        writes = self.stub.writes[n:]
        self.assertEqual(len(writes), 1, writes)
        self.assertEqual(writes[0][2]["max_runners"], 13)
        self.assertIn("new-route", writes[0][2]["tags"])
        self.assertIn("linux-heavy", self.pool("fixed")["tags"])
        self.stub.unknown_providers.clear()
        n = len(self.stub.writes)
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.stub.writes[n][0], "POST")
        self.assertEqual(self.stub.writes[-1][2], {"tags": self.g.tags_of(fixed)})

    def test_drain_refuses_pending_non_capacity_edits_before_writing(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        initial = copy.deepcopy(self.doc["pools"][0])
        for field, value in (("tags", self.lane + ["linux-heavy", "new-route"]),
                             ("priority", 101), ("image", "ci-runner-new"), ("enabled", False)):
            with self.subTest(field=field):
                self.pool("fixed")["tags"] = self.g.tags_of(initial) + (["old-route"] if field == "tags" else [])
                self.doc["pools"][0] = dict(initial, **{field: value})
                self.save()
                before = self.path.read_bytes()
                n = len(self.stub.writes)
                rc, out, err = self.run_cp("drain", "fixed")
                self.assertEqual(rc, 2, out + err)
                self.assertIn("R10: drain fixed has pending non-capacity changes", out)
                self.assertEqual(self.path.read_bytes(), before)
                self.assertEqual(self.stub.writes[n:], [])
                self.assertEqual(list(self.case.glob("ci-pools.json.bak-*")), [])

    def test_drain_never_raises_garms_current_capacity(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.pool("fixed").update(max_runners=3, min_idle_runners=3)
        before = self.path.read_bytes()
        rc, out, err = self.run_cp("drain", "fixed")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("would raise capacity", out)
        self.assertEqual(self.path.read_bytes(), before)

    def test_drain_requires_an_existing_pool(self):
        before = self.path.read_bytes()
        rc, out, err = self.run_cp("drain", "fixed")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("pending non-capacity changes", out)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.stub.writes, [])

    def test_drain_refuses_a_symlink_without_replacing_it(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        target = self.path
        before = target.read_bytes()
        self.path = self.case / "pools-link.json"
        self.path.symlink_to(target.name)
        n = len(self.stub.writes)
        rc, out, err = self.run_cp("drain", "fixed")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("is a symlink", err)
        self.assertTrue(self.path.is_symlink())
        self.assertEqual(target.read_bytes(), before)
        self.assertEqual(self.stub.writes[n:], [])
        self.assertEqual(list(self.case.glob("*.bak-*")), [])

    def test_drain_unread_after_file_write_still_reports_the_lowered_file(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        write_pool = self.g.write_pool
        def lose_login(*a, **kw):
            bak = write_pool(*a, **kw)
            self.stub.pw = "other"
            return bak
        with patch.object(self.g, "write_pool", lose_login):
            rc, out, err = self.run_cp("drain", "fixed")
        self.assertEqual(rc, 3, out + err)
        self.assertIn("the file is lowered", err)
        self.assertEqual(json.loads(self.path.read_text())["pools"][0]["max"], 6)
        self.assertEqual(self.pool("fixed")["max_runners"], 12)

    # ---- confirmed follow-up findings: sequential allocation and safe carriage ----

    def test_flavor_shrink_then_growth_keeps_resident_memory_charged(self):
        self.doc["hosts"]["slow-node"]["ram_gb"] = 40   # 38 GiB usable, three 12-GiB residents
        self.doc["flavors"]["small-1g"] = {"cpus": 1, "ram_gb": 1}
        self.save()
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.residents(self.pool("slow"), 3)
        self.doc["pools"][1]["flavor"] = "small-1g"
        self.save()
        n = len(self.stub.writes)
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("cannot change flavor while 3 resident runners remain", out)
        self.assertEqual(self.pool("slow")["flavor"], "ci-3cpu-12g")
        self.doc["pools"][1]["max"] = 10   # 3 * 12 + 7 * 1 = 43, past the usable 38
        self.save()
        self.assertEqual(self.run_cp("apply")[0], 2)
        self.assertEqual(self.stub.writes[n:], [])
        self.residents(self.pool("slow"), 0)
        self.doc["pools"][1]["max"] = 3
        self.save()
        self.assertEqual(self.run_cp("apply")[0], 0)   # flavor can change once the old runners leave
        self.doc["pools"][1]["max"] = 10
        self.save()
        self.assertEqual(self.run_cp("apply")[0], 0)

    def test_flavor_shrink_cannot_fund_a_second_pool_beside_old_residents(self):
        self.doc["hosts"]["slow-node"]["ram_gb"] = 80   # 78 GiB usable
        self.doc["flavors"]["small-1g"] = {"cpus": 1, "ram_gb": 1}
        slow = self.doc["pools"][1]
        slow["max"] = 6
        self.save()
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.residents(self.pool("slow"), 6)
        slow["flavor"] = "small-1g"
        self.save()
        n = len(self.stub.writes)
        self.assertEqual(self.run_cp("apply")[0], 2)
        self.doc["pools"].append(dict(slow, name="slow-new", flavor="ci-3cpu-12g"))
        self.save()   # the file says 78 GiB, but the old and new allocations would total 144
        self.assertEqual(self.g.checks(self.doc), [])
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("cannot change flavor while 6 resident runners remain", out)
        self.assertEqual(self.stub.writes[n:], [])

    def test_capability_addition_precedes_its_capacity_reduction_and_old_carrier_removal(self):
        self.doc["providers"]["incus-next"] = dict(self.doc["providers"]["incus-fixed"],
                                                    url="https://fixed-next.example:8443")
        self.doc["hosts"]["fixed-next"] = dict(self.doc["hosts"]["fixed-host"], provider="incus-next")
        replacement = dict(self.doc["pools"][0], name="fixed-next", host="fixed-next", tags=list(self.lane))
        self.doc["pools"].append(replacement)
        self.save()
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.doc["pools"][0]["tags"] = list(self.lane)
        replacement.update(tags=self.lane + ["linux-heavy"], max=6, min_idle=6)
        self.save()
        pool_path = "/api/v1/pools/" + self.pool("fixed-next")["id"]

        def fail_replacement(request, timeout=None):
            if request.get_method() == "PUT" and request.full_url.endswith(pool_path):
                response = http_response(b"HTTP/1.1 500 Error\r\nContent-Length: 4\r\n\r\nfail")
                raise urllib.error.HTTPError(request.full_url, 500, "Error", response.headers, response)
            return self.stub.urlopen(request, timeout)

        n = len(self.stub.writes)
        with patch.object(self.g.urllib.request, "urlopen", fail_replacement):
            rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("HTTP 500", err)
        self.assertEqual(self.stub.writes[n:], [])
        self.assertIn("linux-heavy", self.pool("fixed")["tags"])
        self.assertEqual(self.pool("fixed-next")["max_runners"], 12)
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.stub.writes[n][1], pool_path)
        self.assertEqual(set(self.stub.writes[n][2]), {"tags"})
        self.assertNotIn("linux-heavy", self.pool("fixed")["tags"])
        self.assertIn("linux-heavy", self.pool("fixed-next")["tags"])
        self.assertEqual(self.pool("fixed-next")["max_runners"], 6)

    def test_drain_uses_live_max_for_an_unapplied_file_reduction(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.doc["pools"][0].update(max=6, min_idle=6)   # live max is still 12, with no drained_from
        self.save()
        before, n = self.path.read_bytes(), len(self.stub.writes)
        for queue in ([{"id": 1, "labels": self.lane + ["linux-heavy"]}], None):
            self.queue = queue
            for dry in (True, False):
                with self.subTest(queue=queue, dry=dry):
                    rc, out, err = self.run_cp("drain", "fixed", dry=dry)
                    self.assertEqual(rc, 2, out + err)
                    self.assertIn("would drain more than half its 12", err)
                    self.assertEqual(self.path.read_bytes(), before)
                    self.assertEqual(self.stub.writes[n:], [])
                    self.assertEqual(list(self.case.glob("ci-pools.json.bak-*")), [])

    def test_drain_remembers_the_live_baseline_with_an_empty_queue(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.doc["pools"][0].update(max=6, min_idle=6)
        self.save()
        rc, out, err = self.run_cp("drain", "fixed")
        self.assertEqual(rc, 0, out + err)
        fixed = json.loads(self.path.read_text())["pools"][0]
        self.assertEqual((fixed["max"], fixed["drained_from"]), (3, 12))
        self.queue = [{"id": 1, "labels": list(self.lane)}]
        rc, out, err = self.run_cp("drain", "fixed")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("would drain more than half its 12", err)

    def test_drain_unread_live_max_never_lowers_the_file(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.pool("fixed")["max_runners"] = "unread"
        before, n = self.path.read_bytes(), len(self.stub.writes)
        rc, out, err = self.run_cp("drain", "fixed")
        self.assertEqual(rc, 3, out + err)
        self.assertIn("live maximum is unreadable", err)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.stub.writes[n:], [])

    def test_declared_share_labels_cannot_hide_a_production_carrying_canary(self):
        self.doc["share_labels"].append("declared-only")
        for pl in self.doc["pools"]:
            pl["enabled"] = False
            pl["tags"] = self.lane + ["declared-only", "linux-heavy"]
        candidate = dict(self.doc["pools"][1], name="canary", tags=self.lane + ["linux-heavy"],
                         arch_tags=[], canary=True, enabled=True, max=1)
        self.doc["pools"].append(candidate)
        self.save()
        self.assertEqual(self.g.validate(self.doc), [])
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("a canary matches routed share labels", out)
        self.assertEqual(self.stub.writes, [])
        candidate["tags"] = ["self-hosted", "Linux", "garm-canary"]
        self.save()
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 0, out + err)   # a canary that matches no routed job remains usable

    def test_provider_cannot_grant_capacity_through_two_host_rows(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        initial = copy.deepcopy(self.doc)
        n = len(self.stub.writes)
        for index in (0, 2):   # fixed physical host and rented quota boundary
            with self.subTest(index=index):
                self.doc = copy.deepcopy(initial)
                pool = self.doc["pools"][index]
                alias = pool["host"] + "-alias"
                self.doc["hosts"][alias] = dict(self.doc["hosts"][pool["host"]])
                self.doc["pools"].append(dict(pool, name=pool["name"] + "-copy", host=alias))
                self.save()
                for problems in (self.g.validate(self.doc), self.g.checks(self.doc),
                                 self.g.transition_refusals(self.doc, [], {})):
                    self.assertTrue(any("one provider must name one host" in p for p in problems), problems)
                rc, out, err = self.run_cp("apply")
                self.assertEqual(rc, 2, out + err)
                self.assertIn("one provider must name one host", err)
                self.assertEqual(self.stub.writes[n:], [])

    def test_provider_aliases_cannot_grant_a_second_capacity_allowance(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        initial = copy.deepcopy(self.doc)
        n = len(self.stub.writes)
        for index in (0, 2):   # fixed host's 14 cores; rented project's seven addresses
            for changed_settings in (False, True):
                with self.subTest(index=index, changed_settings=changed_settings):
                    self.doc = copy.deepcopy(initial)
                    pool = self.doc["pools"][index]
                    host = pool["host"] + "-alias"
                    provider = self.doc["hosts"][pool["host"]]["provider"] + "-alias"
                    pv = dict(self.doc["providers"][self.doc["hosts"][pool["host"]]["provider"]])
                    if changed_settings:
                        pv.update({"project_name": "other-ci"} if index == 0 else {"zone": "zone-b"})
                    self.doc["providers"][provider] = pv
                    self.doc["hosts"][host] = dict(self.doc["hosts"][pool["host"]], provider=provider)
                    self.doc["pools"].append(dict(pool, name=pool["name"] + "-alias", host=host))
                    self.save()
                    for problems in (self.g.validate(self.doc), self.g.checks(self.doc),
                                     self.g.transition_refusals(self.doc, [], {})):
                        self.assertTrue(any("same capacity boundary" in p for p in problems), problems)
                    for dry in (True, False):
                        rc, out, err = self.run_cp("apply", dry=dry)
                        self.assertEqual(rc, 2, out + err)
                        self.assertIn("same capacity boundary", err)
                        self.assertEqual(self.stub.writes[n:], [])
                    if index == 0:   # another spelling of the same host is the same boundary
                        for spelling in ("https://FIXED-HOST.example:8443", "https://Fixed-Host.Example.:8443/",
                                         "https://fixed-host.example:9443"):
                            pv["url"] = spelling
                            self.save()
                            for problems in (self.g.validate(self.doc), self.g.checks(self.doc),
                                             self.g.transition_refusals(self.doc, [], {})):
                                self.assertTrue(any("same capacity boundary" in p for p in problems),
                                                (spelling, problems))
                            for dry in (True, False):
                                rc, out, err = self.run_cp("apply", dry=dry)
                                self.assertEqual(rc, 2, spelling + out + err)
                                self.assertIn("same capacity boundary", err)
                                self.assertEqual(self.stub.writes[n:], [])
                    # Distinct hosts and projects still receive their own capacity allowances.
                    pv["url" if index == 0 else "project_id"] = (
                        "https://fixed-alias.example:8443" if index == 0 else "proj-b")
                    self.save()
                    self.assertEqual(self.g.validate(self.doc), [])
                    self.assertEqual(self.g.checks(self.doc), [])
                    self.assertEqual(self.g.transition_refusals(self.doc, [], {}), [])
                    rc, out, err = self.run_cp("apply", dry=True)
                    self.assertEqual(rc, 0, out + err)
                    self.assertEqual(self.stub.writes[n:], [])

    # ---- confirmed follow-up: a disabled replacement, every routing row, and the OS ----

    def test_failed_enable_cannot_remove_the_old_carriers_capability(self):
        self.doc["providers"]["incus-next"] = dict(self.doc["providers"]["incus-fixed"],
                                                    url="https://fixed-next.example:8443")
        self.doc["hosts"]["fixed-next"] = dict(self.doc["hosts"]["fixed-host"], provider="incus-next")
        replacement = dict(self.doc["pools"][0], name="fixed-next", host="fixed-next",
                           tags=list(self.lane), enabled=False)
        self.doc["pools"].append(replacement)
        self.save()
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.doc["pools"][0]["tags"] = list(self.lane)
        replacement.update(tags=self.lane + ["linux-heavy"], enabled=True, max=6, min_idle=6)
        self.save()
        pool_path = "/api/v1/pools/" + self.pool("fixed-next")["id"]

        def fail_enable(request, timeout=None):
            if request.get_method() == "PUT" and request.full_url.endswith(pool_path) \
                    and json.loads(request.data).get("enabled") is True:
                response = http_response(b"HTTP/1.1 500 Error\r\nContent-Length: 4\r\n\r\nfail")
                raise urllib.error.HTTPError(request.full_url, 500, "Error", response.headers, response)
            return self.stub.urlopen(request, timeout)

        n = len(self.stub.writes)
        with patch.object(self.g.urllib.request, "urlopen", fail_enable):
            rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("HTTP 500", err)
        self.assertTrue(self.pool("fixed")["enabled"])
        self.assertIn("linux-heavy", self.pool("fixed")["tags"])
        self.assertFalse(self.pool("fixed-next")["enabled"])
        self.assertFalse([w for w in self.stub.writes[n:] if w[1].endswith(self.pool("fixed")["id"])])
        n = len(self.stub.writes)
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.stub.writes[n][1], pool_path)
        self.assertEqual(self.stub.writes[n][2]["enabled"], True)
        self.assertEqual(self.stub.writes[n][2]["max_runners"], 6)
        self.assertTrue(self.pool("fixed-next")["enabled"])
        self.assertIn("linux-heavy", self.pool("fixed-next")["tags"])
        self.assertNotIn("linux-heavy", self.pool("fixed")["tags"])

    def test_bare_lane_canary_is_judged_through_the_real_routing_helpers(self):
        routing = load("garm_matrix_rows", MOD.parent.parent / ".github/ci/linux-routing.py")
        policy = {"enabled": True, "suites": ["wharf"], "labels": ["linux-heavy"], "rest_labels": []}
        rows, warning = routing.plan_rows(["wharf", "atlas"], json.dumps(self.lane), policy,
                                          {"wharf", "atlas"}, capabilities={"linux-heavy"})
        self.assertIsNone(warning)
        actual = [json.loads(row["runs_on"]) for row in rows]
        routed, caps = self.cp.garm_routed(str(MOD), self.doc["repository"])
        self.assertEqual(routed, actual)
        self.assertEqual(routed, [self.lane + ["linux-heavy"], self.lane])
        # Eligibility callers retain the maximal-set behavior; only isolation asks for all effective rows.
        self.assertEqual(self.cp.routed_label_sets(self.lane, self.routing), [self.lane + ["linux-heavy"]])
        self.doc["share_labels"].append("declared-only")
        for pl in self.doc["pools"]:
            pl["enabled"] = False
            pl["tags"] = self.lane + ["declared-only", "linux-heavy"]
        candidate = dict(self.doc["pools"][1], name="canary", tags=list(self.lane), arch_tags=[],
                         canary=True, enabled=True, max=1)
        self.doc["pools"].append(candidate)
        self.save()
        self.assertEqual(self.g.validate(self.doc), [])
        self.assertTrue(self.g.pool_job({"labels": actual[1]}, candidate))
        self.assertFalse(self.g.pool_job({"labels": actual[0]}, candidate))
        self.assertTrue(any("a canary matches routed share labels" in p
                            for p in self.g.checks(self.doc, routed=routed, caps=caps)))
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("a canary matches routed share labels", out)
        self.assertEqual(self.stub.writes, [])

    def test_windows_pool_is_drift_and_reconciled_to_linux(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.pool("fixed")["os_type"] = "windows"
        rc, out, err = self.run_cp("plan")
        self.assertEqual(rc, 0, out + err)
        self.assertIn('os_type "windows" → "linux"', out)
        rc, out, err = self.run_cp("drift")
        self.assertEqual(rc, 4, out + err)
        self.assertIn('os_type "windows" → "linux"', out)
        n = len(self.stub.writes)
        rc, out, err = self.run_cp("apply")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.stub.writes[n:], [("PUT", "/api/v1/pools/" + self.pool("fixed")["id"],
                                                {"os_type": "linux"})])
        self.assertEqual(self.pool("fixed")["os_type"], "linux")
        self.assertEqual(self.run_cp("drift")[0], 0)
        rc, out, err = self.run_cp("plan")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("nothing to write", out)

    def test_drift_requires_default_named_tags_and_rejects_extra_custom_tags(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        fixed = self.pool("fixed")
        for prefix in ("fixed-1", "floor-1"):
            identity = [] if prefix.startswith("floor") else ["runner-pool-id=" + fixed["id"]]
            for missing in ("self-hosted", "Linux", "ARM64"):
                with self.subTest(prefix=prefix, missing=missing):
                    self.runners = [self.runner(prefix, [t for t in fixed["tags"] if t != missing] + identity)]
                    rc, out, err = self.run_cp("drift")
                    self.assertEqual(rc, 4, out + err)
            self.runners = [self.runner(prefix, ["linux-share", "linux-heavy", "X64"] + identity)]
            self.assertEqual(self.run_cp("drift")[0], 4)
            self.runners = [self.runner(prefix, fixed["tags"] + ["X64"] + identity)]
            self.assertEqual(self.run_cp("drift")[0], 4)   # same name as a default, but custom
            self.runners[0]["labels"][-1 - len(identity)]["type"] = "read-only"
            self.assertEqual(self.run_cp("drift")[0], 0)


    # ---- the fix round's confirmed findings (2026-12-11) ----

    def test_gcp_renders_one_external_address_a_vm_unless_told(self):
        del self.doc["providers"]["gcp-a"]["external_ip_access"]
        self.save()
        self.assertEqual(self.g.validate(self.doc), [])
        self.assertEqual(self.run_cp("render")[0], 0)
        gcp = (self.case / "render" / "garm" / "providers.d" / "gcp-a.toml").read_text()
        self.assertIn("external_ip_access = true", gcp)   # what the quota rows counted
        self.doc["pools"][2]["max"] = 8
        self.assertTrue(any("each an external address" in x for x in self.g.checks(self.doc)))
        self.doc["providers"]["gcp-a"]["external_ip_access"] = False
        self.save()
        self.assertFalse(any("each an external address" in x for x in self.g.checks(self.doc)))
        self.assertEqual(self.run_cp("render")[0], 0)
        gcp = (self.case / "render" / "garm" / "providers.d" / "gcp-a.toml").read_text()
        self.assertIn("external_ip_access = false", gcp)

    def test_a_hosts_class_matches_its_providers_kind(self):
        initial = copy.deepcopy(self.doc)
        for host, row in (("rent-a", {"class": "fixed", "provider": "gcp-a", "cores": 64, "ram_gb": 256}),
                          ("slow-node", {"class": "rented", "provider": "incus-slow",
                                         "quota": {"cpus": 99, "addresses": 99, "instances": 99}})):
            with self.subTest(host=host):
                self.doc = copy.deepcopy(initial)
                self.doc["hosts"][host] = row
                self.save()
                self.assertTrue(any(x.startswith("hosts.%s.class:" % host) for x in self.g.validate(self.doc)),
                                self.g.validate(self.doc))
                rc, out, err = self.run_cp("apply", dry=True)
                self.assertEqual(rc, 2, out + err)
                self.assertEqual(self.stub.writes, [])

    def test_a_disabled_pool_holds_no_static_capacity(self):
        self.doc["pools"][0]["min_idle"] = 0
        old = dict(self.doc["pools"][1], name="old", host="fixed-host", max=3, min_idle=0, enabled=False)
        self.doc["pools"].append(old)
        warm = dict(self.doc["pools"][2], name="warm", max=1, min_idle=1, enabled=False)
        self.doc["pools"].append(warm)
        self.doc["hosts"]["rent-a"]["quota"]["instances"] = 7
        self.save()
        self.assertEqual(self.g.validate(self.doc), [])
        self.assertEqual(self.g.checks(self.doc), [])
        self.assertEqual(self.run_cp("apply")[0], 0)
        old["enabled"] = True   # enabled, it counts again
        self.assertTrue(any("R6" in x and "15" in x for x in self.g.checks(self.doc)), self.g.checks(self.doc))
        warm["enabled"] = True
        self.assertTrue(any("min_idle 1 off a fixed host" in x for x in self.g.checks(self.doc)))

    def test_wrongly_typed_values_are_problem_lines_not_tracebacks(self):
        initial = copy.deepcopy(self.doc)
        for where, value in ((("outside_garm", 0, "pool"), ["fixed"]), (("pools", 0, "host"), ["fixed-host"]),
                             (("pools", 0, "flavor"), {}), (("hosts", "slow-node", "provider"), ["incus-slow"])):
            with self.subTest(where=where):
                self.doc = copy.deepcopy(initial)
                self.doc[where[0]][where[1]][where[2]] = value
                self.save()
                self.assertNotEqual(self.g.validate(self.doc), [])
                rc, out, err = self.run_cp("apply", dry=True)
                self.assertEqual(rc, 2, out + err)

    def test_an_odd_fixed_max_drains_to_its_half_beside_a_queue(self):
        self.doc["pools"][0].update(max=7, min_idle=7)
        self.save()
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.queue = [{"id": 1, "labels": self.lane + ["linux-heavy"]}]
        rc, out, err = self.run_cp("drain", "fixed")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("max 7 → 4", out)
        self.assertEqual(json.loads(self.path.read_text())["pools"][0]["max"], 4)
        rc, out, err = self.run_cp("drain", "fixed")
        self.assertEqual(rc, 2)
        self.assertIn("max 4 → 2 would drain more than half its 7", err)

    def test_a_drain_keeps_the_pools_files_mode(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        os.chmod(self.path, 0o600)
        old = os.umask(0o002)
        try:
            self.assertEqual(self.run_cp("drain", "slow")[0], 0)
        finally:
            os.umask(old)
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        for bak in self.case.glob("ci-pools.json.bak-*"):
            self.assertEqual(stat.S_IMODE(os.stat(bak).st_mode), 0o600)

    # ---- the fix round's second review (2026-12-11) ----

    def git(self, repo, *args):
        return self.cp.subprocess.run(["git", "-C", str(repo), "-c", "user.name=Suite", "-c",
                                       "user.email=suite@example.invalid", "-c", "core.hooksPath=/dev/null", *args],
                                      check=True, stdin=self.cp.subprocess.DEVNULL, capture_output=True,
                                      encoding="utf-8").stdout.strip()

    def test_r2_fetches_origins_main_before_judging_it(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.doc["pools"][0]["tags"] = list(self.lane)   # rent alone carries linux-heavy
        self.pool("fixed")["tags"] = self.g.tags_of(self.doc["pools"][0])
        self.save()
        origin, repo = self.case / "origin.git", self.case / "stale"
        self.cp.subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True,
                               capture_output=True)
        ci = repo / ".github" / "ci"
        ci.mkdir(parents=True)
        policy = {"enabled": False, "suites": ["wharf"], "labels": ["linux-heavy"], "rest_labels": []}
        (ci / "linux-fast.json").write_text(json.dumps(policy))
        (ci / "linux-capabilities").write_text("linux-heavy\n")
        (ci / "linux-ids").write_text("wharf\n")
        self.git(repo.parent, "init", "-q", "-b", "main", str(repo))
        self.git(repo, "add", ".")
        self.git(repo, "commit", "-qm", "routing off")
        self.git(repo, "remote", "add", "origin", str(origin))
        self.git(repo, "push", "-q", "origin", "main")
        self.git(repo, "fetch", "-q", "origin")
        stale = self.git(repo, "rev-parse", "HEAD")
        policy["enabled"] = True   # main moves on: it routes linux-heavy now
        (ci / "linux-fast.json").write_text(json.dumps(policy))
        self.git(repo, "commit", "-qam", "routing on")
        self.git(repo, "push", "-q", "origin", "main")
        self.git(repo, "reset", "-q", "--hard", stale)
        self.git(repo, "update-ref", "refs/remotes/origin/main", stale)   # this host fetched before the move
        n = len(self.stub.writes)
        with patch.object(self.cp, "_read_ci_blob", self.read_ci_blob), \
                patch.object(self.cp, "load_linux_routing", self.load_linux_routing), \
                patch.object(self.cp, "garm_main_ref", self.garm_main_ref):
            rc, out, err = self.run_cp("apply", dry=True, repo=repo)
            self.assertEqual(rc, 2, out + err)
            self.assertIn("has no fixed carrier", out)
            self.git(repo, "remote", "set-url", "origin", str(self.case / "gone.git"))
            for verb, dry in (("apply", True), ("apply", False), ("drift", False)):
                with self.subTest(verb=verb, dry=dry):
                    rc, out, err = self.run_cp(verb, dry=dry, repo=repo)
                    self.assertEqual(rc, 3, out + err)
                    self.assertIn("could not reach origin", err)
        self.assertEqual(self.stub.writes[n:], [])

    def test_the_bare_lane_stays_routed_beside_rest_labels(self):
        self.routing = (["linux-heavy"], ["X64"])
        self.doc["share_labels"] = self.lane + ["garm"]
        for pl in self.doc["pools"]:
            pl["tags"] = pl["tags"] + ["garm"]
        self.doc["pools"].append(dict(self.doc["pools"][1], name="canary", tags=self.lane + ["canary"],
                                      arch_tags=[], max=1, canary=True))
        self.save()
        rc, out, err = self.run_cp("apply", dry=True)
        self.assertEqual(rc, 2, out + err)
        self.assertIn("a canary matches routed share labels", out + err)

    def test_a_live_max_of_0_is_read_not_unread(self):
        self.assertEqual(self.run_cp("apply")[0], 0)
        self.pool("fixed").pop("max_runners")   # GARM's omitempty
        rc, out, err = self.run_cp("drain", "fixed", dry=True)
        self.assertNotEqual(rc, 3, out + err)
        self.assertNotIn("unreadable", err)

    def test_a_drain_without_its_pool_says_so(self):
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as got:
                self.cp.main([str(MOD), "--garm", "drain", "--pools", str(self.path)])
        self.assertEqual(got.exception.code, 2)
        self.assertIn("needs the pool's name", err.getvalue())

    def test_an_incus_provider_the_provider_refuses_is_refused(self):
        for pv in ({"kind": "incus", "url": "http://fixed-host.example:8443", "project_name": "ci"},
                   {"kind": "incus", "url": "https://fixed-host.example:8443", "project_name": "ci"},
                   {"kind": "incus", "project_name": "ci"}):
            with self.subTest(pv=pv):
                self.doc["providers"]["incus-fixed"] = pv
                self.assertNotEqual(self.g.validate(self.doc), [])
        self.doc = fixture()
        self.assertEqual(self.g.validate(self.doc), [])

    def test_an_error_body_cut_short_is_an_api_error(self):
        class Short(io.BytesIO):
            def read(self, *a):
                raise http.client.IncompleteRead(b"partial", 91)

        def fail(request, timeout=None):
            raise urllib.error.HTTPError(request.full_url, 500, "boom", {}, Short())
        with patch.object(self.g.urllib.request, "urlopen", fail):
            with self.assertRaises(self.g.ApiError) as got:
                self.g.Api("http://127.0.0.1:1").call("GET", "/controller")
        self.assertIn("HTTP 500", str(got.exception))

    def test_render_writes_characters_toml_reads(self):
        self.doc["providers"]["incus-fixed"]["project_name"] = "ci-\U0001f680"
        self.save()
        self.assertEqual(self.run_cp("render")[0], 0)
        text = (self.case / "render" / "garm" / "providers.d" / "incus-fixed.toml").read_text(encoding="utf-8")
        self.assertIn('project_name = "ci-\U0001f680"', text)
        self.assertNotIn("\\ud83d", text)

    def test_a_drain_waits_for_another_drains_lock(self):
        lock = self.case / ".ci-pools.json.lock"
        done = []
        with open(lock, "a") as held:
            self.g.fcntl.flock(held.fileno(), self.g.fcntl.LOCK_EX)
            row = dict(self.doc["pools"][1], max=1)
            t = threading.Thread(target=lambda: done.append(self.g.write_pool(str(self.path), self.doc, row)))
            t.start()
            t.join(0.5)
            self.assertEqual(done, [])   # still waiting on the held lock
            self.assertEqual(json.loads(self.path.read_text())["pools"][1]["max"], 3)
        t.join(60)
        self.assertEqual(len(done), 1)
        self.assertEqual(json.loads(self.path.read_text())["pools"][1]["max"], 1)

if __name__ == "__main__":
    unittest.main(verbosity=1)
